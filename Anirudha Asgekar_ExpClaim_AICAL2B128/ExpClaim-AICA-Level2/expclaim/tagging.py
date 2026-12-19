"""Tag suggestions learned from past tagging, support status and GST flags for a line."""
from .util import norm_text, gstin_valid


def suggest(con, payee: str) -> dict | None:
    """Most frequent confirmed tagging for the same payee (normalised). User confirms on review."""
    key = norm_text(payee)
    if not key:
        return None
    rows = con.execute(
        "SELECT payee, firm_personal, category_id, client_id FROM transactions "
        "WHERE review_status='reviewed' AND kind='expense' AND category_id IS NOT NULL").fetchall()
    tally = {}
    for r in rows:
        if norm_text(r["payee"]) == key:
            k = (r["firm_personal"], r["category_id"], r["client_id"])
            tally[k] = tally.get(k, 0) + 1
    if not tally:
        return None
    (fp, cat, client), n = max(tally.items(), key=lambda kv: kv[1])
    return {"firm_personal": fp, "category_id": cat, "client_id": client, "times": n}


def support_status(con, txn_id: int) -> str:
    """'Receipt', 'UPI screenshot', or the fallback support where no screenshot exists."""
    kinds = {r["kind"] for r in con.execute(
        "SELECT a.kind FROM txn_attachments ta JOIN attachments a ON a.id=ta.attachment_id WHERE ta.txn_id=?",
        (txn_id,))}
    if "receipt" in kinds:
        return "Receipt"
    if "upi_screenshot" in kinds:
        return "UPI screenshot"
    t = con.execute("SELECT upi_ref, source_type FROM transactions WHERE id=?", (txn_id,)).fetchone()
    if t["upi_ref"]:
        return "UPI bank line - no screenshot"
    return {"bank": "Bank statement line", "card": "Card statement line",
            "fastag": "FASTag statement line"}[t["source_type"]]


def gst_flag(txn, category, firm_gstin: str | None) -> tuple[str, str]:
    """Return (code, explanation) for the ITC column.

    Codes: ITC (potential input credit), BLOCKED (s.17(5)), NOGST, NA.
    A firm GSTIN on the invoice is necessary but not sufficient: blocked and non-GST
    categories are never highlighted. Toll is exempt and never highlighted.
    """
    if txn["kind"] != "expense" or txn["firm_personal"] != "Firm":
        return "NA", ""
    if category is None:
        return "NA", "Category not set"
    if category["is_toll"] or category["gst_treatment"] == "non_gst":
        return "NOGST", category["block_note"] or "Outside GST / exempt"
    inv = (txn["invoice_gstin"] or "").strip().upper()
    firm = (firm_gstin or "").strip().upper()
    if not inv or not firm or inv != firm:
        return "NA", "Invoice not in firm's GSTIN" if inv else "No GSTIN on invoice"
    if category["gst_treatment"] == "blocked_17_5":
        return "BLOCKED", f"Blocked: {category['block_note'] or 'section 17(5) CGST Act'}"
    if not txn["gst_amount"]:
        return "NA", "Firm GSTIN but GST amount not entered"
    if not gstin_valid(inv):
        return "NA", "GSTIN fails check-digit validation"
    return "ITC", "Potential ITC: verify invoice, GSTR-2B and s.16 conditions"
