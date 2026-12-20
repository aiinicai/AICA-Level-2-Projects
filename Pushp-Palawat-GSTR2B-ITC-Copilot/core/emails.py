"""Vendor follow-up emails and audit notes. Figures come from code; Gemini writes only prose."""
import json
import re

from .reconcile import MISMATCH, MISSING_2B, MISSING_BOOKS

DEFAULT_INTRO = ("While reconciling our purchase register with our GSTR-2B, we found the documents "
                 "below that are either not reflected or do not agree with our records.")
DEFAULT_CLOSING = ("Please report the missing documents in your GSTR-1 / IFF, or amend the ones that differ, "
                   "and confirm once done. If our records are wrong, please share a copy of the document.")


def inr(value: float) -> str:
    """Indian digit grouping: 1234567.5 -> 12,34,567.50"""
    sign = "-" if value < 0 else ""
    whole, fraction = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        whole = f"{head},{tail}"
    return f"{sign}{whole}.{fraction}"


def _date(value):
    return value.strftime("%d-%m-%Y") if value is not None and value == value else "-"


def _needs_vendor_action(row) -> bool:
    if row["duplicate"] or row["needs_review"]:
        return False
    if row["bucket"] == MISSING_2B:
        return True
    # Where the vendor reported more tax than we booked, the books need checking, not the vendor.
    return row["bucket"] == MISMATCH


def _line(row) -> str:
    head = f"- {row['doc_type']} {row['books_invoice_no']} dated {_date(row['books_date'])}"
    ours = f"our records: taxable {inr(row['books_taxable'])}, tax {inr(row['books_tax'])}"
    if row["bucket"] == MISSING_2B:
        return f"{head}: NOT IN GSTR-2B ({ours})"
    theirs = (f"GSTR-2B: dated {_date(row['b2b_date'])}, taxable {inr(row['b2b_taxable'])}, "
              f"tax {inr(row['b2b_tax'])}")
    return f"{head}: {row['reasons']} ({ours}; {theirs})"


def build_emails(results, company: str = "Accounts Team") -> list[dict]:
    """One email per vendor GSTIN covering every document that needs the vendor to act."""
    if not len(results):
        return []
    emails = []
    pending = results[results.apply(_needs_vendor_action, axis=1)]
    for gstin, group in pending.groupby("gstin", sort=True):
        rows = group.to_dict("records")
        vendor = next((r["vendor_name"] for r in rows if r["vendor_name"]), gstin)
        emails.append({
            "gstin": gstin,
            "vendor": vendor,
            "to": next((r["vendor_email"] for r in rows if r["vendor_email"]), ""),
            "subject": f"GSTR-2B reconciliation: {len(rows)} document(s) need your action ({gstin})",
            "lines": [_line(r) for r in rows],
            "itc_at_risk": round(sum(r["itc_at_risk"] for r in rows), 2),
            "company": company,
            "intro": DEFAULT_INTRO,
            "closing": DEFAULT_CLOSING,
        })
    return emails


def render(email: dict) -> str:
    return "\n".join([
        f"Dear {email['vendor']} team,", "", email["intro"], "", *email["lines"], "",
        f"Input tax credit held up on these documents: Rs {inr(email['itc_at_risk'])}", "",
        email["closing"], "", "Regards,", email["company"],
    ])


def _numbers(value: str) -> set:
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*\.?\d*", value)}


def _object(*names):
    return {"type": "object", "properties": {n: {"type": "string"} for n in names}, "required": list(names)}


def polish_email(email: dict, llm) -> dict:
    """Ask Gemini for the covering text. Vendor identity and amounts are not sent."""
    missing = sum("NOT IN GSTR-2B" in line for line in email["lines"])
    if missing == len(email["lines"]):
        situation = "All the listed documents are missing from GSTR-2B."
    elif missing:
        situation = "Some listed documents are missing from GSTR-2B and others differ from the buyer's records."
    else:
        situation = "The listed documents appear in GSTR-2B but differ from the buyer's records."
    prompt = (
        "Write the covering text of a polite, firm email from a buyer's accounts team to a supplier in India, "
        "asking them to fix GST reporting so the buyer can claim input tax credit. " + situation +
        " Return 'intro' (2 sentences, introducing a list that follows) and 'closing' (2 to 3 sentences with "
        "the action needed). No greeting, sign-off, numbers, dates, deadlines or legal threats."
    )
    reply = json.loads(llm(prompt, _object("intro", "closing")))
    intro, closing = str(reply["intro"]).strip(), str(reply["closing"]).strip()
    # Reject text that brings in figures of its own (form names like GSTR-1 are fine).
    plain = re.sub(r"GSTR[- ]?(1A|1|2B|3B)", "", intro + " " + closing)
    if not intro or not closing or _numbers(plain):
        return email
    return {**email, "intro": intro, "closing": closing}


def audit_note(row: dict) -> str:
    """Deterministic working-paper note for one exception."""
    number = row["books_invoice_no"] or row["b2b_invoice_no"]
    head = f"{row['doc_type']} {number} ({row['gstin']})"
    if row["duplicate"]:
        return f"{head}: {row['reasons']}. Verify and remove the extra entry so ITC is not claimed twice."
    if row["bucket"] == MISSING_2B:
        return (f"{head}: recorded in books with tax of Rs {inr(row['books_tax'])} but not in GSTR-2B. "
                "Do not claim until it appears (Section 16(2)(aa)); follow up with the vendor.")
    if row["bucket"] == MISSING_BOOKS:
        return (f"{head}: in GSTR-2B with tax of Rs {inr(row['b2b_tax'])} but not in the purchase register. "
                "Confirm receipt of goods or services and the invoice before booking.")
    if row["needs_review"]:
        return (f"{head}: matched on amount and date to GSTR-2B number {row['b2b_invoice_no']}. "
                "Confirm it is the same document and correct the number.")
    return (f"{head}: {row['reasons']}. Books tax Rs {inr(row['books_tax'])} vs GSTR-2B tax "
            f"Rs {inr(row['b2b_tax'])}; ITC at risk Rs {inr(row['itc_at_risk'])}.")


def default_memo(summary_rows: list[dict]) -> str:
    return "\n".join(
        f"{r['Category']}: {r['Documents']} document(s), books tax Rs {inr(r['Books tax'])}, "
        f"GSTR-2B tax Rs {inr(r['GSTR-2B tax'])}, ITC at risk Rs {inr(r['ITC at risk'])}."
        for r in summary_rows)


def write_memo(summary_rows: list[dict], llm):
    """Gemini narrative over category totals only. Returns (memo, warning)."""
    facts = default_memo(summary_rows)
    if llm is None:
        return facts, ""
    try:
        reply = json.loads(llm(
            "Write a short audit memo (under 150 words) on this GSTR-2B vs purchase register reconciliation: "
            "findings, then next actions. Quote figures exactly as given, do not calculate new ones, and do "
            "not number the points.\n\n" + facts, _object("memo")))
        memo = str(reply["memo"]).strip()
        plain = re.sub(r"GSTR[- ]?(1A|1|2B|3B)|16\(2\)\(aa\)|17\(5\)|Section (16|17)", "", memo)
        if not memo or _numbers(plain) - _numbers(facts):
            return facts, "Gemini's memo contained figures not in the data, so the standard summary is shown."
        return memo, ""
    except Exception as exc:
        return facts, f"Gemini was unavailable ({type(exc).__name__}), so the standard summary is shown."
