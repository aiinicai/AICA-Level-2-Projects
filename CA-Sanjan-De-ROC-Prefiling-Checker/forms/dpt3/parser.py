"""Field extraction for Form DPT-3 (MCA V3 PDF). Deterministic, no AI."""
from __future__ import annotations

import re

from core.formdoc import FormDoc, clean, load_form
from core.normalise import parse_date

PURPOSES = ["Return of Deposit and particulars", "Return of Deposit", "Particulars of transactions",
            "Onetime Return"]


def num(s):
    s = re.sub(r"\s+", "", s or "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse(src) -> dict:
    d: FormDoc = load_form(src) if not isinstance(src, FormDoc) else src
    v = d.value
    t = d.full_text
    f: dict = {}
    f["cin"] = v(r"Corporate identity number")
    f["company_name"] = v(r"\*Name of the Company")
    f["registered_office"] = v(r"Registered office address", tol=30)
    purpose = [m.label for m in d.marks if m.page == 0 and any(p.lower() in m.label.lower() for p in PURPOSES)]
    f["purpose"] = purpose[0] if purpose else ""
    f["company_type"] = next((c for c in d.choices(r"Whether the company is\s+Public") if "Company" in c), "")
    f["government_company"] = d.yes_no(r"Whether the company is a government company")
    f["objects"] = v(r"\*Objects of the company", tol=20)
    f["deposits_from_public"] = d.yes_no(r"Whether deposits have been accepted from public")
    f["period"] = v(r"Period for which return is being filed")
    nw = d.row(r"^Net worth \(a\)")
    f["net_worth"] = nw[0] if nw else ""
    f["outstanding_deposits"] = v(r"Balance of deposits outstanding at the end")
    f["item18_total"] = v(r"Total amounts of outstanding money or loan", tol=30)
    rows = []
    for lab in d.boxes:
        if not lab.text or lab.x0 > 45 or not (60 < lab.x1 - lab.x0 < 130):
            continue
        cells = sorted([c for c in d.boxes if c.page == lab.page and abs(c.top - lab.top) < 3
                        and c.x0 >= lab.x1 - 3 and (c.x1 - c.x0) < 120], key=lambda c: c.x0)
        vals = [num(c.text) for c in cells]
        if len(vals) >= 8 and all(x is not None for x in vals[:8]):
            label = re.sub(r"\s+", " ", clean(lab.text))
            rows.append({"page": lab.page + 1, "label": label, "opening": vals[0], "received": vals[1],
                         "repaid": vals[2], "adjustment": vals[3], "closing": vals[4],
                         "upto1": vals[5], "y1to3": vals[6], "over3": vals[7]})
    f["item15_rows"] = rows
    m = re.search(r"resolution no\s*\*?\s*Dated\s*\*?\s*\n?\s*(\d+)?\s*\n?.*?(\d{2}/\d{2}/\d{4})", t, re.S)
    f["board_resolution_date"] = m.group(2) if m else ""
    m = re.search(r"eForm Service request number \(SRN\)\s*\n?\s*([A-Z]{1,2}\d{6,10})", t)
    f["srn"] = m.group(1) if m else ""
    m = re.search(r"eForm filing date \(DD/MM/YYYY\)\s*\n?\s*(\d{2}/\d{2}/\d{4})", t)
    f["filing_date"] = m.group(1) if m else ""
    f["auditor_name"] = v(r"^\*Name$", occurrence=0)
    f["_period"], f["_filing_date"] = parse_date(f["period"]), parse_date(f["filing_date"])
    return f


FIELD_LABELS = {
    "cin": "1 CIN", "company_name": "2(a) Name of the company", "registered_office": "2(b) Registered office",
    "purpose": "3 Purpose of the form", "company_type": "4 Public / private", "government_company": "5 Government company",
    "objects": "6 Objects", "deposits_from_public": "7 Deposits accepted from public", "period": "8(a) Return as on",
    "net_worth": "9 Net worth", "outstanding_deposits": "11(e) Deposits outstanding", "item18_total": "18 Total not considered as deposits",
    "item15_rows": "15 Rows with amounts", "board_resolution_date": "Board resolution date", "srn": "SRN",
    "filing_date": "Filing date", "auditor_name": "Auditor",
}
