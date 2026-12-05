"""PAS-6 rule-based checks: the form is mostly arithmetic, so no AI is needed."""
from __future__ import annotations

import re

from core import crosscheck as X
from core.fees import estimate
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr
from core.ocr import DocText

from .parser import CHANGES, REDUCTIONS, num, parse

DOC_NAMES = {"rta": "RTA certificate", "previous": "Previous PAS-6"}


def _n(x):
    v = num(x)
    return fmt_inr(v).replace("₹", "") if v is not None and v == int(v) else (x or "(blank)")


def run(form_src, docs: dict[str, DocText] | None = None, settings: dict | None = None) -> CheckResult:
    docs = {k: v for k, v in (docs or {}).items() if v is not None}
    settings = settings or {}
    f = parse(form_src)
    r = CheckResult("PAS-6", company=f["company_name"], cin=f["cin"], srn=f["srn"], fields=f)
    _internal(r, f)
    _period(r, f, settings)
    for k, doc in docs.items():
        _against(r, f, k, doc)
    if "rta" not in docs:
        r.add("RTA certificate uploaded", "Not checked", remark="Upload the RTA certificate to verify the holdings.")
    return r


def _internal(r, f):
    M = "Calculation"
    cin = X.decode_cin(f["cin"])
    r.add("CIN format", "Pass" if cin else "Error", f["cin"], f"{cin['type']}, {cin['state']}" if cin else "", reference="Field 1")
    try:
        if int(f["classes"] or 1) > 1:
            r.add("Number of classes", "Info", f["classes"], "Only the first class is checked in detail", reference="Field 4")
    except ValueError:
        pass
    isin = (f["isin"] or "").strip().upper()
    r.add("ISIN format", "Pass" if re.fullmatch(r"INE[A-Z0-9]{9}", isin) else "Error", isin or "(blank)",
          "INE + 9 characters (12 in all)", reference="Field 5(c)")

    cdsl, nsdl, phy, tot = (num(f[k]) for k in ("cdsl_shares", "nsdl_shares", "physical_shares", "total_shares"))
    if None in (cdsl, nsdl, phy, tot):
        r.add("Holding figures readable", "Error", "One or more of 5(d)(i)-(iv) blank", reference="Field 5(d)")
    else:
        ok = abs(cdsl + nsdl + phy - tot) < 0.5
        r.add("CDSL + NSDL + physical = total issued shares", "Pass" if ok else "Error",
              f"{_n(f['cdsl_shares'])} + {_n(f['nsdl_shares'])} + {_n(f['physical_shares'])}", f"Total {_n(f['total_shares'])}",
              reference="Field 5(d)", method=M)
        for key, lab in (("cdsl", "CDSL"), ("nsdl", "NSDL"), ("physical", "Physical")):
            p = num(f[f"{key}_pct"])
            exp = (num(f[f"{key}_shares"]) or 0) / tot * 100 if tot else 0
            if p is not None and abs(p - exp) > 0.01:
                r.add(f"{lab} percentage", "Error", f"{p:g}%", f"Should be {exp:.2f}%", reference="Field 5(d)", method=M)
        pt = num(f["total_pct"])
        if pt is not None and abs(pt - 100) > 0.01:
            r.add("Total percentage is 100", "Error", f"{pt:g}%", "100%", reference="Field 5(d)(iv)", method=M)
        if phy and phy > 0:
            if not f["physical_reasons"] or f["physical_reasons"].lower().startswith("not applicable"):
                r.add("Reasons for physical holding", "Error", f"{_n(f['physical_shares'])} physical shares",
                      f"5(e): {f['physical_reasons'] or '(blank)'}", reference="Field 5(e)")
            if cin and cin["type_code"] == "PTC":
                r.add("Physical shares in a private company", "Warning", _n(f["physical_shares"]),
                      "Rule 9B requires private companies (other than small companies) to dematerialise securities",
                      reference="Rule 9B", remark="Confirm whether the company is a small company.")

    op, cl = num(f["opening_shares"]), num(f["closing_shares"])
    if op is not None and cl is not None:
        adds = sum(num(f[f"chg_{k}"]) or 0 for k, _ in CHANGES if k not in REDUCTIONS and k != "any_other")
        subs = sum(num(f[f"chg_{k}"]) or 0 for k in REDUCTIONS)
        other = num(f["chg_any_other"]) or 0
        expected = op + adds - subs
        ok = abs(expected - cl) < 0.5 or abs(expected + other - cl) < 0.5 or abs(expected - other - cl) < 0.5
        r.add("Opening + additions - reductions = closing", "Pass" if ok else "Error",
              f"Opening {_n(f['opening_shares'])}, additions {_n(adds)}, reductions {_n(subs)}"
              + (f", other {_n(other)}" if other else ""),
              f"Closing {_n(f['closing_shares'])}", reference="Field 5(f)", method=M)
        if tot is not None:
            ok = abs(cl - tot) < 0.5
            r.add("Closing shares = total issued shares", "Pass" if ok else "Error", f"Closing {_n(f['closing_shares'])}",
                  f"Total issued {_n(f['total_shares'])}", reference="Field 5(f)(xii) vs 5(d)(iv)", method=M)

    for key, lab in (("promoters", "Promoters"), ("directors", "Directors"), ("kmp", "KMP")):
        dm, ph, tt = (num(f[f"{key}_{c}"]) for c in ("demat", "physical", "total"))
        if None not in (dm, ph, tt):
            ok = abs(dm + ph - tt) < 0.5
            r.add(f"{lab}: demat + physical = total", "Pass" if ok else "Error",
                  f"{_n(f[f'{key}_demat'])} + {_n(f[f'{key}_physical'])}", f"Total {_n(f[f'{key}_total'])}",
                  reference="Field 5(g)", method=M)
            if tot is not None and tt > tot:
                r.add(f"{lab} holding within issued shares", "Error", _n(f[f"{key}_total"]), f"Issued {_n(f['total_shares'])}",
                      reference="Field 5(g)", method=M)

    if f["rom_updated"] == "No" and not f["rom_date"]:
        r.add("Register of members: updated-up-to date", "Error", "RoM not updated", "6(b) blank", reference="Field 6(b)")
    pend = num(f["demat_pending_requests"]) or 0
    late = num(f["demat_confirmed_late_requests"]) or 0
    if pend or late:
        r.add("Demat requests beyond 21 days", "Warning", f"Confirmed late {int(late)}, pending {int(pend)}",
              "Reasons for delay must be given", reference="Field 7")
    if f["common_agency"] == "Yes" and not f["agency_name"]:
        r.add("Name of common agency (RTA)", "Error", "Common agency = Yes", "8(b) blank", reference="Field 8(b)")


def _period(r, f, settings):
    fr, to = f["_from"], f["_to"]
    ok = fr and to and ((fr.month, fr.day, to.month, to.day) in ((4, 1, 9, 30), (10, 1, 3, 31))) and \
        (to - fr).days in range(180, 184)
    r.add("Reporting period is a half-year (Apr-Sep / Oct-Mar)", "Pass" if ok else "Error",
          f"{f['period_from']} to {f['period_to']}", "01/04 - 30/09 or 01/10 - 31/03", reference="Field 3")
    est = estimate("PAS-6", to, f["_filing_date"] or settings.get("check_date"), nominal_capital=settings.get("nominal_capital"))
    r.fee = est
    if est.due_date:
        basis = "SRN filing date" if f["_filing_date"] else "today's date"
        late = est.status == "delayed"
        r.add("Filed within 60 days of half-year end", "Warning" if late else "Pass", f"Half-year ended {f['period_to']}",
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)}" + (f" - {est.delay_days} day(s) late" if late else ""),
              source="rules/fees.yaml", reference="Rule 9A(8)", method="Calculation",
              remark=f"Estimated fee {fmt_inr(est.total)}." if late else "")


def _against(r, f, key, doc):
    name = DOC_NAMES.get(key, key)
    method = "OCR + Rule" if doc.scanned_pages else "Rule"
    r.documents.append({"key": key, "name": doc.name, "label": name, "pages": len(doc.pages),
                        "ocr_pages": doc.scanned_pages, "review_pages": doc.review_pages})
    text = doc.text
    if len(text.strip()) < 50:
        r.add(f"{name}: text available", "Not checked", doc.name, "No readable text", source=doc.name)
        return
    numbers = {int(x.replace(",", "")) for x in re.findall(r"\b\d{1,3}(?:,\d{2,3})+\b|\b\d+\b", text)}
    sc, hit = X.best_name_match(f["company_name"], text)
    r.add(f"Company name in {name}", "Pass" if sc >= 85 else "Warning", f["company_name"], hit or "(not found)",
          source=doc.name, method=method)
    if key == "rta":
        if f["isin"]:
            ok = f["isin"].upper() in text.upper().replace(" ", "")
            r.add("ISIN in RTA certificate", "Pass" if ok else "Warning", f["isin"], "Found" if ok else "Not found",
                  source=doc.name, method=method, reference="Field 5(c)")
        for k, lab in (("nsdl", "NSDL"), ("cdsl", "CDSL"), ("physical", "Physical"), ("total", "Total issued")):
            v = num(f[f"{k}_shares"])
            if v is None or (v == 0 and k != "total"):
                continue
            ok = int(v) in numbers
            r.add(f"{lab} shares vs RTA certificate", "Pass" if ok else "Error", _n(f[f"{k}_shares"]),
                  "Found" if ok else "Not found in certificate", source=doc.name, method=method, reference="Field 5(d)")
        if f["_to"]:
            ok = f["_to"] in X.dates_in(text)
            r.add("Half-year end date in RTA certificate", "Pass" if ok else "Warning", f["period_to"],
                  "Found" if ok else "Not found - certificate may relate to another date", source=doc.name, method=method)
    if key == "previous":
        op = num(f["opening_shares"])
        if op is not None:
            ok = int(op) in numbers
            r.add("Opening shares = previous half-year closing", "Pass" if ok else "Error", _n(f["opening_shares"]),
                  "Found in previous PAS-6" if ok else "Not found in previous PAS-6", source=doc.name, method=method,
                  reference="Field 5(f)(i)")
