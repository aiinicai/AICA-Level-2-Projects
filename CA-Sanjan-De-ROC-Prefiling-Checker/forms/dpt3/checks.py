"""DPT-3 rule-based checks: arithmetic of item 15, totals, period, answers; schedule comparison."""
from __future__ import annotations

import re

from core import crosscheck as X
from core.fees import estimate
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr

from .parser import num, parse

DOC_NAMES = {"schedule": "Borrowings schedule", "auditor": "Auditor's certificate", "declarations": "Directors' declarations"}


def run(form_src, docs=None, settings=None) -> CheckResult:
    docs = {k: v for k, v in (docs or {}).items() if v is not None}
    settings = settings or {}
    f = parse(form_src)
    r = CheckResult("DPT-3", company=f["company_name"], cin=f["cin"], srn=f["srn"], fields=f)
    _answers(r, f)
    _rows(r, f)
    _period(r, f, settings)
    for k, doc in docs.items():
        _against(r, f, k, doc)
    if "schedule" not in docs:
        r.add("Closing balances vs borrowings schedule", "Not checked",
              remark="Upload the borrowings note / loan schedule to verify each closing balance.")
    return r


def _answers(r, f):
    cin = X.decode_cin(f["cin"])
    r.add("CIN format", "Pass" if cin else "Error", f["cin"], f"{cin['type']}, {cin['state']}" if cin else "", reference="Field 1")
    if cin and f["company_type"]:
        is_pvt = cin["type_code"] in ("PTC", "OPC", "GAT", "ULT")
        ok = ("Private" in f["company_type"]) == is_pvt
        r.add("Public / private answer matches CIN", "Pass" if ok else "Error", f["company_type"], cin["type"],
              reference="Field 4")
    if f["deposits_from_public"] == "Yes" and "Private" in (f["company_type"] or ""):
        r.add("Deposits from public by a private company", "Error", "Item 7 = Yes", "Private companies cannot accept "
              "deposits from the public (Sec 73(2))", reference="Field 7")
    if not f["purpose"]:
        r.add("Purpose of the form selected", "Warning", "(not detected)", reference="Field 3")
    if "Return of Deposit" in (f["purpose"] or "") and not f["auditor_name"]:
        r.add("Auditor details for return of deposits", "Error", f["purpose"], "Auditor's declaration blank",
              reference="Declaration by statutory auditor")


def _rows(r, f):
    rows = [x for x in f["item15_rows"] if any(x[k] for k in ("opening", "received", "repaid", "adjustment", "closing"))]
    r.add("Item 15 rows with amounts", "Info", f"{len(rows)} of {len(f['item15_rows'])} rows", reference="Item 15")
    bad_flow, bad_age = [], []
    for x in rows:
        base = x["opening"] + x["received"] - x["repaid"]
        if min(abs(base + x["adjustment"] - x["closing"]), abs(base - x["adjustment"] - x["closing"])) > 0.5:
            bad_flow.append(f"p.{x['page']} {x['label'][:45]}: {fmt_inr(x['opening'])} + {fmt_inr(x['received'])} - "
                            f"{fmt_inr(x['repaid'])} ± {fmt_inr(x['adjustment'])} ≠ {fmt_inr(x['closing'])}")
        if abs(x["upto1"] + x["y1to3"] + x["over3"] - x["closing"]) > 0.5:
            bad_age.append(f"p.{x['page']} {x['label'][:45]}: ageing {fmt_inr(x['upto1'] + x['y1to3'] + x['over3'])} "
                           f"vs closing {fmt_inr(x['closing'])}")
    r.add("Opening + received - repaid ± adjustment = closing", "Error" if bad_flow else "Pass",
          f"{len(rows)} row(s) checked", "; ".join(bad_flow[:4]) or "All rows balance", reference="Item 15 (I)-(V)",
          method="Calculation")
    r.add("Ageing buckets add up to closing balance", "Error" if bad_age else "Pass", f"{len(rows)} row(s) checked",
          "; ".join(bad_age[:4]) or "All rows agree", reference="Item 15 (VI)-(VIII)", method="Calculation")
    total = sum(x["closing"] for x in rows)
    t18 = num(f["item18_total"])
    if t18 is not None:
        ok = abs(t18 - total) < 1
        r.add("Item 18 total = sum of closing balances in item 15", "Pass" if ok else "Error", fmt_inr(t18),
              fmt_inr(total), reference="Item 18", method="Calculation")
    r.add("Total of amounts not considered as deposits", "Info", fmt_inr(total), "Sum of item 15 closing balances",
          reference="Item 15", method="Calculation")
    for x in rows:
        lab = x["label"].lower()
        if "director" in lab and x["closing"]:
            r.add("Loan from directors: written declaration", "Info", fmt_inr(x["closing"]),
                  "Declaration that the amount is not out of borrowed funds is required", reference="Rule 2(1)(c)(viii)",
                  remark="Keep the declaration on record and disclose in the Board's report.")
        if "advance for supply of goods" in lab and (x["y1to3"] or x["over3"]):
            r.add("Advances for goods / services older than one year", "Warning",
                  f"{fmt_inr(x['y1to3'] + x['over3'])} outstanding for more than 1 year",
                  "Advances not appropriated within 365 days are deposits", reference="Rule 2(1)(c)(xii)(a)",
                  remark="Check whether these were appropriated against supply within 365 days of acceptance; "
                         "if not, they must be refunded or treated as deposits.")
        if "towards subscription" in lab and x["closing"]:
            r.add("Share application money pending allotment", "Warning", fmt_inr(x["closing"]),
                  "Allot within 60 days of receipt or refund within 15 days thereafter", reference="Sec 42(6); Rule 2(1)(c)(x)",
                  remark="Amounts not allotted or refunded in time are treated as deposits.")
        if "brought in by promoters" in lab and x["closing"]:
            r.add("Promoters' loans under lender stipulation", "Info", fmt_inr(x["closing"]),
                  "Exempt only while the lending institution's stipulation applies", reference="Rule 2(1)(c)(xviii)")


def _period(r, f, settings):
    p = f["_period"]
    ok = p is not None and p.month == 3 and p.day == 31
    r.add("Return as on 31 March", "Pass" if ok else "Error", f["period"] or "(blank)", "31/03/YYYY", reference="Field 8(a)")
    est = estimate("DPT-3", p, f["_filing_date"] or settings.get("check_date"), nominal_capital=settings.get("nominal_capital"))
    r.fee = est
    if est.due_date:
        late = est.status == "delayed"
        basis = "SRN filing date" if f["_filing_date"] else "today's date"
        r.add("Filed by 30 June", "Warning" if late else "Pass", f"Return as on {f['period']}",
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)}" + (f" - {est.delay_days} day(s) late" if late else ""),
              source="rules/fees.yaml", reference="Rule 16 / 16A", method="Calculation",
              remark=f"Estimated fee {fmt_inr(est.total)}." if late else "")


def _against(r, f, key, doc):
    name = DOC_NAMES.get(key, key)
    method = "OCR + Rule" if doc.scanned_pages else "Rule"
    r.documents.append({"key": key, "name": doc.name, "label": name, "pages": len(doc.pages),
                        "ocr_pages": doc.scanned_pages, "review_pages": doc.review_pages})
    text = doc.text
    if len(text.strip()) < 30:
        r.add(f"{name}: text available", "Not checked", doc.name, "No readable text", source=doc.name)
        return
    present = _numbers(text)
    rows = [x for x in f["item15_rows"] if x["closing"]]
    if key in ("schedule", "auditor"):
        missing = [f"{x['label'][:40]} {fmt_inr(x['closing'])}" for x in rows if not _has(present, x["closing"])]
        r.add(f"Closing balances found in {name}", "Warning" if missing else "Pass",
              f"{len(rows)} closing balance(s)", "; ".join(missing[:4]) or "All found", source=doc.name, method=method,
              reference="Item 15 (V)",
              remark="Amounts may be grouped differently in the schedule; confirm the classification." if missing else "")
        if not hasattr(doc, "df"):              # spreadsheets rarely carry the company name
            sc, hit = X.best_name_match(f["company_name"], text)
            r.add(f"Company name in {name}", "Pass" if sc >= 85 else "Warning", f["company_name"], hit or "(not found)",
                  source=doc.name, method=method)
    if key == "auditor" and f["_period"]:
        ok = f["_period"] in X.dates_in(text)
        r.add("Auditor's certificate relates to the same date", "Pass" if ok else "Warning", f["period"],
              "Found" if ok else "Date not found", source=doc.name, method=method)
    if key == "declarations":
        dir_rows = [x for x in rows if "director" in x["label"].lower()]
        if dir_rows:
            ok = re.search(r"(?i)not\s+(?:being\s+|been\s+)?(?:given\s+)?out\s+of\s+(?:the\s+)?(?:funds\s+)?(?:acquired\s+by\s+\w+\s+by\s+)?borrow", text)
            r.add("Directors' declaration wording", "Pass" if ok else "Warning", "Loan from directors",
                  "Declaration found" if ok else "Wording 'not out of borrowed funds' not found", source=doc.name,
                  method=method, reference="Rule 2(1)(c)(viii)")


def _numbers(text: str) -> set[float]:
    out = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text or ""):
        try:
            out.add(round(float(m.group(0).replace(",", "")), 2))
        except ValueError:
            pass
    return out


def _has(present: set[float], v: float) -> bool:
    """Is `v` (in rupees) shown in the schedule in rupees, thousands, lakhs, millions or crores?
    The tolerance allows only for rounding to two decimals in the scaled unit."""
    if not v:
        return False
    for unit in (1, 1e3, 1e5, 1e6, 1e7):
        x = v / unit
        if x < 0.01:
            continue
        tol = 1.0 if unit == 1 else 0.0051
        if any(abs(p - x) <= tol for p in present):
            return True
    return False
