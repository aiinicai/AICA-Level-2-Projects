"""Import pipeline: classify, de-duplicate, suggest tags, insert, and match UPI screenshots.

De-duplication key = source + date + amount + direction + (reference, else normalised narration).
Identical rows *within one file* are genuine separate transactions (e.g. two equal tolls at
one plaza on one day), so each gets an occurrence number (#1, #2 ...). The same row in an
overlapping statement then produces the same key and is skipped.
"""
import re
from collections import Counter

from ..util import norm_text, now_iso
from .. import tagging

UPI_REF_RE = re.compile(r"(?<!\d)(\d{12})(?!\d)")
CARD_PAYMENT_RE = re.compile(r"CREDIT\s*CARD|CC\s*PAY|CARD\s*PAYMENT|CARD\s*BILL|CCPAY|CRED\s*CLUB|BILLDESK.*CARD", re.I)
FASTAG_RECHARGE_RE = re.compile(r"FASTAG.*(RECHARGE|TOP\s*-?UP|LOAD|WALLET)|(RECHARGE|TOPUP|TOP-UP).*FASTAG|NETC.*RECHARGE", re.I)
CARD_CREDIT_PAYMENT_RE = re.compile(r"PAYMENT\s*(RECEIVED|THANK|RECD|-\s)|AUTOPAY|AUTO\s*DEBIT|BBPS\s*PAYMENT", re.I)
TOLL_RE = re.compile(r"TOLL|PLAZA|NETC", re.I)


def parse_upi(narration: str) -> tuple[str | None, str | None]:
    """Return (upi_ref, payee) from a bank narration such as
    'UPI/412345678901/RAJ FUELS/rajfuels@okaxis/Payment' or 'UPI-RAJ FUELS-rajfuels@okaxis-HDFC0000001-412345678901-NOTE'."""
    n = narration or ""
    if "UPI" not in n.upper():
        return None, None
    m = UPI_REF_RE.search(n)
    ref = m.group(1) if m else None
    parts = [p.strip() for p in re.split(r"[/-]", n) if p.strip()]
    payee = None
    for p in parts:
        if p.upper() in ("UPI", "DR", "CR", "P2M", "P2A") or UPI_REF_RE.fullmatch(p) or "@" in p:
            continue
        if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", p.upper()):        # IFSC
            continue
        payee = p
        break
    return ref, payee


def classify(source_type: str, direction: str, narration: str) -> str:
    n = narration or ""
    if source_type == "fastag":
        return "transfer" if direction == "credit" else "expense"
    if direction == "debit":
        if source_type == "bank" and CARD_PAYMENT_RE.search(n):
            return "transfer"
        if FASTAG_RECHARGE_RE.search(n):
            return "transfer"
        return "expense"
    if source_type == "card":
        return "transfer" if CARD_CREDIT_PAYMENT_RE.search(n) else "refund"
    return "income"


def dedupe_keys(source_type: str, source_id: int, rows: list[dict]) -> list[str]:
    seen = Counter()
    keys = []
    for r in rows:
        basis = norm_text(r["reference"]) or norm_text(r["narration"])[:80]
        base = f"{source_type}|{source_id}|{r['date']}|{r['amount']}|{r['direction']}|{basis}"
        seen[base] += 1
        keys.append(f"{base}#{seen[base]}")
    return keys


def import_rows(con, source_type: str, source_id: int, rows: list[dict], attachment_id=None,
                original_name=None, period_from=None, period_to=None) -> dict:
    """Insert new rows, skip ones already present. Returns a summary dict."""
    if not rows:
        raise ValueError("No transactions found in the file.")
    dates = sorted(r["date"] for r in rows)
    period_from = period_from or dates[0]
    period_to = period_to or dates[-1]
    cur = con.execute(
        "INSERT INTO imports (source_type, source_id, attachment_id, original_name, period_from, period_to, "
        "rows_read, imported_at) VALUES (?,?,?,?,?,?,?,?)",
        (source_type, source_id, attachment_id, original_name, period_from, period_to, len(rows), now_iso()))
    import_id = cur.lastrowid
    toll_cat = con.execute("SELECT id FROM categories WHERE is_toll=1 AND active=1 LIMIT 1").fetchone()
    added = skipped = 0
    for r, key in zip(rows, dedupe_keys(source_type, source_id, rows)):
        if con.execute("SELECT 1 FROM transactions WHERE dedupe_key=?", (key,)).fetchone():
            skipped += 1
            continue
        upi_ref, payee = parse_upi(r["narration"])
        if not payee:
            payee = re.sub(r"\s+", " ", r["narration"])[:60]
        kind = classify(source_type, r["direction"], r["narration"])
        fields = {"firm_personal": None, "category_id": None, "client_id": None}
        if kind == "expense":
            if source_type == "fastag" and toll_cat and TOLL_RE.search(r["narration"] or "toll"):
                fields.update(firm_personal=None, category_id=toll_cat["id"])
            s = tagging.suggest(con, payee)
            if s:
                fields.update({k: v for k, v in s.items() if k in fields and v is not None})
        con.execute(
            "INSERT INTO transactions (source_type, source_id, import_id, txn_date, narration, reference, upi_ref, "
            "payee, amount, direction, kind, dedupe_key, firm_personal, category_id, client_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (source_type, source_id, import_id, r["date"], r["narration"], r["reference"] or None,
             upi_ref or (r["reference"] if UPI_REF_RE.fullmatch(r["reference"] or "") else None),
             payee, r["amount"], r["direction"], kind, key,
             fields["firm_personal"], fields["category_id"], fields["client_id"], now_iso()))
        added += 1
    con.execute("UPDATE imports SET rows_added=?, rows_skipped=? WHERE id=?", (added, skipped, import_id))
    con.commit()
    matched = rematch_upi_captures(con)
    return {"import_id": import_id, "read": len(rows), "added": added, "skipped": skipped,
            "period_from": period_from, "period_to": period_to, "upi_matched": matched}


# ---------- UPI screenshots ----------
def match_capture(con, capture_id: int) -> int | None:
    """Attach a UPI screenshot to the bank/card line with the same UPI reference and amount."""
    cap = con.execute("SELECT * FROM upi_captures WHERE id=?", (capture_id,)).fetchone()
    if not cap or not cap["upi_ref"] or cap["amount"] is None:
        return None
    txn = con.execute("SELECT id FROM transactions WHERE upi_ref=? AND amount=? AND direction='debit' "
                      "ORDER BY id LIMIT 1", (cap["upi_ref"], cap["amount"])).fetchone()
    if not txn and cap["ocr_text"]:
        corrected = rupee_misread_amount(cap["amount"])
        if corrected is not None:
            txn = con.execute("SELECT id FROM transactions WHERE upi_ref=? AND amount=? AND direction='debit' "
                              "ORDER BY id LIMIT 1", (cap["upi_ref"], corrected)).fetchone()
            if txn:
                con.execute("UPDATE upi_captures SET amount=?, ocr_note=? WHERE id=?",
                            (corrected, f"OCR read {cap['amount'] / 100:,.2f}; leading digit taken as a misread "
                                        f"Rupee sign (UPI reference matched exactly). Please verify.", capture_id))
    if not txn:
        return None
    con.execute("UPDATE upi_captures SET matched_txn_id=? WHERE id=?", (txn["id"], capture_id))
    con.execute("INSERT OR IGNORE INTO txn_attachments (txn_id, attachment_id) VALUES (?,?)",
                (txn["id"], cap["attachment_id"]))
    con.commit()
    return txn["id"]


def rupee_misread_amount(paise: int | None) -> int | None:
    """OCR often reads the Rupee sign as a digit (Rs 295.00 -> 4295.00). Return the amount without its
    first rupee digit, or None. Used only together with an exact 12-digit UPI reference match."""
    if paise is None:
        return None
    rupees, ps = divmod(paise, 100)
    digits = str(rupees)
    if len(digits) < 2 or digits[1] == "0":
        return None
    return int(digits[1:]) * 100 + ps


def rematch_upi_captures(con) -> int:
    ids = [r["id"] for r in con.execute("SELECT id FROM upi_captures WHERE matched_txn_id IS NULL")]
    return sum(1 for i in ids if match_capture(con, i))
