"""Field extraction for Form CHG-4 (MCA V3 PDF). Deterministic, no AI."""
from __future__ import annotations

import re

from core.formdoc import FormDoc, load_form
from core.normalise import parse_amount, parse_date


def parse(src) -> dict:
    d: FormDoc = load_form(src) if not isinstance(src, FormDoc) else src
    v = d.value
    t = d.full_text
    f: dict = {}
    f["cin"] = v(r"Corporate Identity Number")
    f["company_name"] = v(r"\*?Name of the Company")
    f["registered_office"] = v(r"Address of the registered office", tol=40)
    f["satisfaction_date"] = v(r"Date of satisfaction of charge in full")
    f["beyond_30"] = d.yes_no(r"Beyond 30 days but within 300 days")
    f["delay_reason"] = v(r"give reasons for the delay", tol=20)
    f["beyond_300"] = d.yes_no(r"Beyond 300 days", span=26)
    app = d.choices(r"Whether the applicant is")
    f["applicant"] = app[0] if app else ""
    f["arc_assignee"] = d.yes_no(r"satisfied in favour of asset reconstruction", span=26)
    f["charge_id"] = v(r"Charge creation identification \(ID\) number")
    f["holder_name"] = v(r"\*Name of the charge holder")
    if f["holder_name"].strip().lower() in ("others", "other", ""):
        # category 'Others' in 6(a): the actual name is in the '*Name' field below it
        anchor = d.find(r"\*Name of the charge holder")
        nm = d.value(r"^\*Name$", after=anchor) if anchor else ""
        if nm:
            f["holder_name"] = nm
    f["creation_date"] = v(r"Charge creation date")
    f["last_modified_date"] = v(r"Charge last modified date")
    f["amount_secured"] = v(r"Final amount secured", tol=20)
    f["amount_words"] = v(r"Amount secured by the charge in words")
    f["attachments"] = {"files": re.findall(r"([\w\- ().&,]+?\.pdf)", (v(r"Optional attachment") or "").replace("\n", " "))}
    m = re.search(r"resolution no\.?.{0,40}?(\d{2}/\d{2}/\d{4})", t, re.S | re.I)
    f["board_resolution_date"] = m.group(1) if m else ""
    m = re.search(r"eForm Service request number \(SRN\)\s*\n?\s*([A-Z]{1,2}\d{6,10})", t)
    f["srn"] = m.group(1) if m else ""
    m = re.search(r"eForm filing date \(DD/MM/YYYY\)\s*\n?\s*(\d{2}/\d{2}/\d{4})", t)
    f["filing_date"] = m.group(1) if m else ""
    f["_satisfaction_date"] = parse_date(f["satisfaction_date"])
    f["_creation_date"] = parse_date(f["creation_date"])
    f["_modified_date"] = parse_date(f["last_modified_date"])
    f["_filing_date"] = parse_date(f["filing_date"])
    f["_amount_secured"] = parse_amount(f["amount_secured"])
    return f


FIELD_LABELS = {
    "cin": "1 CIN", "company_name": "2(a) Name of the company", "registered_office": "2(b) Registered office",
    "satisfaction_date": "3 Date of satisfaction", "beyond_30": "4(a)(i) Beyond 30 days",
    "delay_reason": "4(a)(i) Reason for delay", "beyond_300": "4(a)(ii) Beyond 300 days",
    "applicant": "4(b) Applicant", "arc_assignee": "5(a) Satisfied in favour of ARC / assignee",
    "charge_id": "5(b) Charge ID", "holder_name": "6(a) Charge holder", "creation_date": "6(b)(i) Charge creation date",
    "last_modified_date": "6(b)(ii) Last modified date", "amount_secured": "6(b)(iii) Amount secured",
    "amount_words": "6(b)(iv) Amount in words", "board_resolution_date": "Board resolution date",
    "srn": "SRN", "filing_date": "Filing date",
}
