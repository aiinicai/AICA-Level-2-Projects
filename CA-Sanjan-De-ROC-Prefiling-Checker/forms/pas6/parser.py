"""Field extraction for Form PAS-6 (MCA V3 PDF). Deterministic, no AI."""
from __future__ import annotations

import re

from core.formdoc import FormDoc, load_form
from core.normalise import parse_date

CHANGES = [("rights", r"^\(ii\) Rights"), ("bonus", r"^\(iii\) Bonus"), ("private_placement", r"^\(iv\) Private Placement"),
           ("esop", r"^\(v\) ESOPs"), ("amalgamation", r"^\(vi\) Amalgamation"), ("conversion", r"^\(vii\) Conversion"),
           ("buy_back", r"^\(viii\) Buy back"), ("capital_reduction", r"^\(ix\) Capital Reduction"),
           ("forfeiture", r"^\(x\) Forfeiture"), ("any_other", r"^\(xi\) Any Other")]
REDUCTIONS = {"buy_back", "capital_reduction", "forfeiture"}


def num(s) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    s = (s or "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse(src) -> dict:
    d: FormDoc = load_form(src) if not isinstance(src, FormDoc) else src
    v = d.value
    t = d.full_text
    f: dict = {}
    f["cin"] = v(r"Corporate Identity Number")
    f["company_name"] = v(r"\*?Name of the company")
    f["registered_office"] = v(r"Address of Registered office", tol=40)
    f["period_from"] = v(r"\*From \(DD/MM/YYYY\)")
    f["period_to"] = v(r"\*To \(DD/MM/YYYY\)")
    f["classes"] = v(r"Number of classes of shares")
    f["security_type"] = v(r"\*Type of security")
    f["class_of_shares"] = v(r"\*Class of shares")
    f["isin"] = v(r"\*ISIN")
    for key, rx in (("cdsl", r"dematerialized form in CDSL"), ("nsdl", r"dematerialized form in NSDL"),
                    ("physical", r"^\*?Held in physical form"), ("total", r"Total no\. of issued shares")):
        cells = d.row(rx)
        f[f"{key}_shares"] = cells[0] if cells else ""
        f[f"{key}_pct"] = cells[1] if len(cells) > 1 else ""
    f["physical_reasons"] = v(r"Reasons for shares held in physical form", tol=20)
    op = d.row(r"Number of shares at the\s*beginning")
    f["opening_shares"] = op[0] if op else ""
    for key, rx in CHANGES:
        c = d.row(rx)
        f[f"chg_{key}"] = c[0] if c else ""
    cl = d.row(r"Number of shares at the\s*end of the reporting")
    f["closing_shares"] = cl[0] if cl else ""
    for key, rx in (("promoters", r"^\(i\)\s*\*Promoters"), ("directors", r"^\(ii\)\s*\*Directors"), ("kmp", r"^\(iii\)\s*\*KMPs")):
        c = d.row(rx)
        f[f"{key}_demat"], f[f"{key}_physical"], f[f"{key}_total"] = (c + ["", "", ""])[:3]
    f["rom_updated"] = d.yes_no(r"Whether the Register of Members is updated")
    f["rom_date"] = v(r"date upto which it has been updated")
    a = d.row(r"^\(a\) Confirmed after 21 Days")
    b = d.row(r"^\(b\) Pending for more than")
    f["demat_confirmed_late_requests"], f["demat_confirmed_late_shares"] = (a + ["", ""])[:2]
    f["demat_pending_requests"], f["demat_pending_shares"] = (b + ["", ""])[:2]
    f["common_agency"] = d.yes_no(r"appointment of common agency")
    f["agency_name"] = v(r"provide the name of the said agency")
    f["professional"] = (re.search(r"Professional\s*\*\s*([A-Z][A-Z .]+?)\s*,", t) or [None, ""])[1]
    m = re.search(r"eForm Service request number \(SRN\)\s*\n?\s*([A-Z]{1,2}\d{6,10})", t)
    f["srn"] = m.group(1) if m else ""
    m = re.search(r"eForm filing date \(DD/MM/YYYY\)\s*\n?\s*(\d{2}/\d{2}/\d{4})", t)
    f["filing_date"] = m.group(1) if m else ""
    f["_from"], f["_to"], f["_filing_date"] = parse_date(f["period_from"]), parse_date(f["period_to"]), parse_date(f["filing_date"])
    return f


FIELD_LABELS = {
    "cin": "1 CIN", "company_name": "2(a) Name of the company", "registered_office": "2(b) Registered office",
    "period_from": "3 Period from", "period_to": "3 Period to", "classes": "4 Number of classes",
    "security_type": "5(a) Type of security", "class_of_shares": "5(b) Class of shares", "isin": "5(c) ISIN",
    "cdsl_shares": "5(d)(i) CDSL shares", "cdsl_pct": "5(d)(i) CDSL %", "nsdl_shares": "5(d)(ii) NSDL shares",
    "nsdl_pct": "5(d)(ii) NSDL %", "physical_shares": "5(d)(iii) Physical shares", "physical_pct": "5(d)(iii) Physical %",
    "total_shares": "5(d)(iv) Total issued shares", "total_pct": "5(d)(iv) Total %",
    "physical_reasons": "5(e) Reasons for physical holding", "opening_shares": "5(f)(i) Opening shares",
    "closing_shares": "5(f)(xii) Closing shares", "promoters_total": "5(g)(i) Promoters total",
    "directors_total": "5(g)(ii) Directors total", "kmp_total": "5(g)(iii) KMP total",
    "rom_updated": "6(a) Register of members updated", "rom_date": "6(b) Updated up to",
    "demat_pending_requests": "7(b) Demat requests pending > 21 days", "common_agency": "8(a) Common agency",
    "agency_name": "8(b) Agency name", "professional": "Certifying professional", "srn": "SRN", "filing_date": "Filing date",
}
