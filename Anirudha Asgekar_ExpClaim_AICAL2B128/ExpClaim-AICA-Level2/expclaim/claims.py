"""Claim generation, addendum numbering and the data behind every report."""
from . import months, tagging
from .util import month_bounds, now_iso, ym

SOURCE_LABEL = {"bank": "Bank", "card": "Card", "fastag": "FASTag"}


class ClaimError(ValueError):
    pass


def claim_number(y, m, addendum_no=0) -> str:
    base = f"CLM-{y:04d}-{m:02d}"
    return f"{base}-A{addendum_no}" if addendum_no else base


def _source_name(con, t) -> str:
    if t["source_type"] == "bank":
        r = con.execute("SELECT bank, account_no FROM bank_accounts WHERE id=?", (t["source_id"],)).fetchone()
        return f"{r['bank']} XX{r['account_no'][-4:]}" if r else "Bank"
    if t["source_type"] == "card":
        r = con.execute("SELECT issuer, last4 FROM cards WHERE id=?", (t["source_id"],)).fetchone()
        return f"{r['issuer']} card XX{r['last4']}" if r else "Card"
    r = con.execute("SELECT issuer, vehicle_no FROM fastags WHERE id=?", (t["source_id"],)).fetchone()
    return f"FASTag {r['vehicle_no']}" if r else "FASTag"


def payment_mode(t) -> str:
    if t["upi_ref"]:
        return "UPI"
    return SOURCE_LABEL[t["source_type"]]


def line_view(con, t, serial=None, firm_gstin=None) -> dict:
    """Everything a report needs for one transaction."""
    cat = con.execute("SELECT * FROM categories WHERE id=?", (t["category_id"],)).fetchone() if t["category_id"] else None
    client = con.execute("SELECT * FROM clients WHERE id=?", (t["client_id"],)).fetchone() if t["client_id"] else None
    code, note = tagging.gst_flag(t, cat, firm_gstin)
    atts = con.execute("SELECT a.* FROM txn_attachments ta JOIN attachments a ON a.id=ta.attachment_id "
                       "WHERE ta.txn_id=? ORDER BY a.kind='receipt' DESC, a.id", (t["id"],)).fetchall()
    return {
        "serial": serial, "id": t["id"], "date": t["txn_date"], "payee": t["payee"] or "",
        "narration": t["narration"] or "", "category": cat["name"] if cat else "",
        "client": client["name"] if client else "", "purpose": t["purpose"] or "",
        "amount": t["amount"], "gst": t["gst_amount"] or 0, "mode": payment_mode(t),
        "source": _source_name(con, t), "reference": t["upi_ref"] or t["reference"] or "",
        "receipt_ref": ", ".join(f"{a['kind'][:3].upper()}-{a['sha256'][:8]}" for a in atts) or "None",
        "support": tagging.support_status(con, t["id"]), "itc": code, "itc_note": note,
        "rechargeable": bool(t["rechargeable"] and t["client_id"]), "pure_agent": t["pure_agent"],
        "limit": cat["line_limit"] if cat else None, "attachments": atts, "invoice_gstin": t["invoice_gstin"] or "",
    }


def exceptions_for(con, lines: list[dict]) -> list[dict]:
    """No receipt, possible duplicates, over-limit lines, undecided Rule 33 items."""
    out = []
    by_sig = {}
    for ln in lines:
        if ln["support"] != "Receipt":
            out.append({"serial": ln["serial"], "type": "No receipt", "detail": f"Support: {ln['support']}"})
        if ln["limit"] and ln["amount"] > ln["limit"]:
            out.append({"serial": ln["serial"], "type": "Over limit",
                        "detail": f"Category limit {ln['limit'] / 100:,.2f}"})
        if ln["rechargeable"] and ln["pure_agent"] is None:
            out.append({"serial": ln["serial"], "type": "Rule 33 decision pending",
                        "detail": "Decide whether recovery from client is as pure agent"})
        sig = (ln["date"], ln["amount"], ln["payee"].upper())
        by_sig.setdefault(sig, []).append(ln["serial"])
        for a in ln["attachments"]:
            others = con.execute("SELECT COUNT(DISTINCT txn_id) FROM txn_attachments WHERE attachment_id=?",
                                 (a["id"],)).fetchone()[0]
            if others > 1:
                out.append({"serial": ln["serial"], "type": "Duplicate receipt",
                            "detail": f"File {a['original_name']} is attached to {others} lines"})
    for sig, serials in by_sig.items():
        if len(serials) > 1:
            for s in serials:
                out.append({"serial": s, "type": "Possible duplicate",
                            "detail": f"Same date, amount and payee as S.No. {', '.join(map(str, (x for x in serials if x != s)))}"})
    return sorted(out, key=lambda e: (e["serial"] or 0, e["type"]))


def create_claim(con, y, m, advance_paise: int = 0) -> int:
    """Create the original claim or the next addendum for the month. Returns claim id.

    Lines are locked by the UNIQUE(txn_id) constraint on claim_lines: no line can be claimed twice.
    """
    if months.is_locked(con, y, m):
        raise ClaimError(f"{ym(y, m)} is locked: no fresh claim or addendum is allowed.")
    lines = months.eligible_lines(con, y, m)
    if not lines:
        raise ClaimError("No reviewed, unclaimed firm expense lines in this month.")
    original = con.execute("SELECT * FROM claims WHERE ym=? AND parent_claim_id IS NULL", (ym(y, m),)).fetchone()
    if original:
        n = con.execute("SELECT COALESCE(MAX(addendum_no),0)+1 FROM claims WHERE parent_claim_id=?",
                        (original["id"],)).fetchone()[0]
        number, parent = claim_number(y, m, n), original["id"]
    else:
        n, number, parent = 0, claim_number(y, m), None
    total = sum(t["amount"] for t in lines)
    client = sum(t["amount"] for t in lines if t["client_id"] and t["rechargeable"])
    if advance_paise < 0 or advance_paise > total:
        raise ClaimError("Advance must be between zero and the claim total.")
    try:
        cur = con.execute(
            "INSERT INTO claims (claim_no, ym, parent_claim_id, addendum_no, total, firm_cost, client_recharge, "
            "advance, net, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (number, ym(y, m), parent, n, total, total - client, client, advance_paise, total - advance_paise, now_iso()))
        cid = cur.lastrowid
        con.executemany("INSERT INTO claim_lines (claim_id, txn_id, serial_no) VALUES (?,?,?)",
                        [(cid, t["id"], i) for i, t in enumerate(lines, 1)])
        con.commit()
    except Exception:
        con.rollback()
        raise
    return cid


def claim_data(con, claim_id: int) -> dict:
    claim = con.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
    firm = con.execute("SELECT * FROM firm WHERE id=1").fetchone()
    rows = con.execute("SELECT t.*, cl.serial_no FROM claim_lines cl JOIN transactions t ON t.id=cl.txn_id "
                       "WHERE cl.claim_id=? ORDER BY cl.serial_no", (claim_id,)).fetchall()
    lines = [line_view(con, r, r["serial_no"], firm["gstin"]) for r in rows]
    cats = {}
    for ln in lines:
        c = cats.setdefault(ln["category"] or "Uncategorised", {"firm": 0, "client": 0})
        c["client" if ln["rechargeable"] else "firm"] += ln["amount"]
    parent = con.execute("SELECT claim_no, created_at FROM claims WHERE id=?",
                         (claim["parent_claim_id"],)).fetchone() if claim["parent_claim_id"] else None
    from .db import get_setting
    payout = con.execute("SELECT * FROM bank_accounts WHERE id=?",
                         (get_setting(con, "payout_account_id") or 0,)).fetchone()
    return {"claim": claim, "firm": firm, "lines": lines, "categories": cats, "parent": parent,
            "exceptions": exceptions_for(con, lines), "payout": payout,
            "claimant": get_setting(con, "claimant_name", ""),
            "designation": get_setting(con, "claimant_designation", ""),
            "itc_total": sum(ln["gst"] for ln in lines if ln["itc"] == "ITC")}


def client_lines(con, client_id: int, date_from: str, date_to: str) -> list[dict]:
    firm = con.execute("SELECT gstin FROM firm WHERE id=1").fetchone()
    rows = con.execute("SELECT t.*, (SELECT c.claim_no FROM claim_lines cl JOIN claims c ON c.id=cl.claim_id "
                       "WHERE cl.txn_id=t.id) AS claim_no FROM transactions t WHERE t.client_id=? "
                       "AND t.rechargeable=1 AND t.kind='expense' AND t.review_status='reviewed' "
                       "AND t.firm_personal='Firm' AND t.txn_date BETWEEN ? AND ? ORDER BY t.txn_date, t.id",
                       (client_id, date_from, date_to)).fetchall()
    out = []
    for i, r in enumerate(rows, 1):
        v = line_view(con, r, i, firm["gstin"])
        v["claim_no"] = r["claim_no"] or "Not yet claimed"
        out.append(v)
    return out


def personal_lines(con, y, m) -> list[dict]:
    lo, hi = month_bounds(y, m)
    rows = con.execute("SELECT * FROM transactions WHERE firm_personal='Personal' AND kind='expense' "
                       "AND review_status='reviewed' AND txn_date BETWEEN ? AND ? ORDER BY txn_date, id",
                       (lo, hi)).fetchall()
    return [line_view(con, r, i) for i, r in enumerate(rows, 1)]


def firm_lines(con, date_from: str, date_to: str) -> dict:
    """Reviewed Firm expense lines for the period, claimed or not, split into two sections:
    'recoverable' (a client is named and the line is marked rechargeable) and 'admin' (all other Firm lines). Serials are A-1, A-2 ... and B-1, B-2 ..."""
    firm = con.execute("SELECT gstin FROM firm WHERE id=1").fetchone()
    rows = con.execute("SELECT t.*, (SELECT c.claim_no FROM claim_lines cl JOIN claims c ON c.id=cl.claim_id "
                       "WHERE cl.txn_id=t.id) AS claim_no FROM transactions t WHERE t.firm_personal='Firm' "
                       "AND t.kind='expense' AND t.review_status='reviewed' AND t.txn_date BETWEEN ? AND ? "
                       "ORDER BY t.txn_date, t.id", (date_from, date_to)).fetchall()
    out = {"recoverable": [], "admin": []}
    for r in rows:
        key = "recoverable" if r["client_id"] and r["rechargeable"] else "admin"
        v = line_view(con, r, f"{'A' if key == 'recoverable' else 'B'}-{len(out[key]) + 1}",
                      firm["gstin"] if firm else None)
        v["claim_no"] = r["claim_no"] or "Not yet claimed"
        out[key].append(v)
    return out
