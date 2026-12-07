"""CHG-4 rule-based checks (no AI needed: the NOC is short and its facts are dates, names and amounts)."""
from __future__ import annotations

from core import crosscheck as X
from core.fees import estimate
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr, parse_date, words_to_amount
from core.ocr import DocText

from .parser import parse

NAME_OK = 85.0
DOC_NAMES = {"noc": "Satisfaction letter (NOC)", "original": "Original charge record", "resolution": "Board resolution"}


def run(form_src, docs: dict[str, DocText] | None = None, settings: dict | None = None) -> CheckResult:
    docs = {k: v for k, v in (docs or {}).items() if v is not None}
    settings = settings or {}
    f = parse(form_src)
    r = CheckResult("CHG-4", company=f["company_name"], cin=f["cin"], srn=f["srn"], fields=f)
    _internal(r, f)
    _timeline(r, f, settings)
    for k, doc in docs.items():
        _against(r, f, k, doc)
    if "noc" not in docs:
        r.add("Satisfaction letter uploaded", "Not checked",
              remark="Upload the charge holder's NOC to confirm the date and parties.")
    return r


def _internal(r, f):
    cin = X.decode_cin(f["cin"])
    r.add("CIN format", "Pass" if cin else "Error", f["cin"],
          f"{cin['type']}, {cin['state']}" if cin else "21-character CIN", reference="Field 1")
    if not f["charge_id"] or not f["charge_id"].strip().isdigit():
        r.add("Charge ID", "Error", f["charge_id"] or "(blank)", "Numeric charge ID from the index of charges",
              reference="Field 5(b)")
    amt, words = f["_amount_secured"], words_to_amount(f["amount_words"])
    if amt is None:
        r.add("Amount secured present", "Error", f["amount_secured"] or "(blank)", reference="Field 6(b)(iii)")
    elif words is not None and abs(words - amt) >= 1:
        r.add("Amount in figures matches amount in words", "Error", fmt_inr(amt), f"Words say {fmt_inr(words)}",
              reference="Field 6(b)(iii)/(iv)", method="Calculation",
              remark="The portal fills in the words from the figures; regenerate the form if they differ.")
    elif words is not None:
        r.add("Amount in figures matches amount in words", "Pass", fmt_inr(amt), f["amount_words"],
              reference="Field 6(b)(iii)/(iv)", method="Calculation")
    s, c, m = f["_satisfaction_date"], f["_creation_date"], f["_modified_date"]
    if not s:
        r.add("Date of satisfaction", "Error", "(blank)", reference="Field 3")
    if s and c and c > s:
        r.add("Creation date before satisfaction date", "Error", f["creation_date"], f["satisfaction_date"],
              reference="Field 6(b)(i) vs 3")
    if m and c and m < c:
        r.add("Last modification after creation", "Error", f["last_modified_date"], f["creation_date"],
              reference="Field 6(b)(ii)")
    if s and m and m > s:
        r.add("Last modification before satisfaction", "Error", f["last_modified_date"], f["satisfaction_date"],
              reference="Field 6(b)(ii) vs 3")


def _timeline(r, f, settings):
    filing = f["_filing_date"] or settings.get("check_date")
    est = estimate("CHG-4", f["_satisfaction_date"], filing, nominal_capital=settings.get("nominal_capital"))
    r.fee = est
    if not est.due_date:
        return
    days = (est.filing_date - f["_satisfaction_date"]).days
    basis = "SRN filing date" if f["_filing_date"] else "today's date"
    exp30 = "Yes" if 30 < days <= 300 else "No"
    exp300 = "Yes" if days > 300 else "No"
    sev = "Pass" if est.status == "on time" else "Warning"
    r.add("Filing within 30 days of satisfaction (Sec 82)", sev, f"Satisfied {f['satisfaction_date']}",
          f"{days} days to {basis} {fmt_date(est.filing_date)}; due {fmt_date(est.due_date)}",
          source="rules/fees.yaml", reference="Sec 82(1)", method="Calculation",
          remark=(f"Estimated fee {fmt_inr(est.total)} (normal {fmt_inr(est.normal_fee)} + additional "
                  f"{fmt_inr(est.additional_fee)})." if sev == "Warning" else ""))
    if f["beyond_30"] and f["beyond_30"] != exp30:
        r.add("Item 4(a)(i) 'beyond 30 days' answered correctly", "Error", f["beyond_30"], f"Should be {exp30} ({days} days)",
              reference="Field 4(a)(i)", method="Calculation")
    elif f["beyond_30"]:
        r.add("Item 4(a)(i) 'beyond 30 days' answered correctly", "Pass", f["beyond_30"], f"{days} days",
              reference="Field 4(a)(i)", method="Calculation")
    if f["beyond_30"] == "Yes" and not f["delay_reason"]:
        r.add("Reason for delay given", "Error", "(blank)", reference="Field 4(a)(i)")
    if f["beyond_300"] and f["beyond_300"] != exp300:
        r.add("Item 4(a)(ii) 'beyond 300 days' answered correctly", "Error", f["beyond_300"], f"Should be {exp300}",
              reference="Field 4(a)(ii)", method="Calculation")
    if days > 300:
        r.add("Central Government application", "Error", f"{days} days",
              "Beyond 300 days needs an application to the Central Government", reference="Sec 87 / Rule 12")


def _against(r, f, key, doc):
    name = DOC_NAMES.get(key, key)
    method = "OCR + Rule" if doc.scanned_pages else "Rule"
    r.documents.append({"key": key, "name": doc.name, "label": name, "pages": len(doc.pages),
                        "ocr_pages": doc.scanned_pages, "review_pages": doc.review_pages})
    text = doc.text
    if doc.review_pages:
        r.add(f"{name}: readable", "Warning", doc.name, f"Low OCR confidence on page(s) {doc.review_pages}",
              source=doc.name, method=method)
    if len(text.strip()) < 50:
        r.add(f"{name}: text available", "Not checked", doc.name, "No readable text", source=doc.name)
        return
    sc, hit = X.best_name_match(f["company_name"], text)
    r.add(f"Company name in {name}", "Pass" if sc >= NAME_OK else "Warning", f["company_name"],
          hit or "(not found)", source=doc.name, method=method)
    if key in ("noc", "original") and f["holder_name"]:
        sc, hit = X.best_name_match(f["holder_name"], text)
        r.add(f"Charge holder in {name}", "Pass" if sc >= NAME_OK else "Warning", f["holder_name"],
              hit or "(not found)", source=doc.name, method=method)
    ds = X.dates_in(text)
    if key == "noc" and f["_satisfaction_date"]:
        ok = f["_satisfaction_date"] in ds
        later = [d for d in ds if d > f["_satisfaction_date"]]
        r.add("Date of satisfaction vs NOC", "Pass" if ok else "Warning", f["satisfaction_date"],
              "Found" if ok else (", ".join(fmt_date(d) for d in ds[-4:]) or "(no date found)"),
              source=doc.name, method=method, reference="Field 3",
              remark="" if ok else "The date of full repayment / closure in the NOC should be the date in item 3. "
                                   "The letter date itself may be later.")
    if key == "noc" and f["_amount_secured"]:
        if X.amount_present(f["_amount_secured"], text):
            r.add("Amount secured mentioned in NOC", "Pass", fmt_inr(f["_amount_secured"]), "Found",
                  source=doc.name, method=method)
        else:
            r.add("Amount secured mentioned in NOC", "Info", fmt_inr(f["_amount_secured"]),
                  ", ".join(fmt_inr(a) for a in X.amounts_in_context(text)[:3]) or "(no amount)",
                  source=doc.name, method=method,
                  remark="NOCs often state only the loan account; confirm the facility matches this charge.")
    if key == "original":
        if f["charge_id"]:
            ok = f["charge_id"].strip() in text.replace(" ", "")
            r.add("Charge ID vs original charge record", "Pass" if ok else "Info", f["charge_id"],
                  "Found" if ok else "Not in this document", source=doc.name, method=method, reference="Field 5(b)",
                  remark="" if ok else "A filed CHG-1 does not carry the charge ID (MCA assigns it on registration). "
                                       "Verify it from the certificate of registration or the index of charges.")
        if f["_creation_date"]:
            ok = f["_creation_date"] in ds
            r.add("Creation date vs original charge record", "Pass" if ok else "Warning", f["creation_date"],
                  "Found" if ok else "Not found", source=doc.name, method=method, reference="Field 6(b)(i)")
        if f["_amount_secured"]:
            ok = X.amount_present(f["_amount_secured"], text)
            r.add("Amount secured vs original charge record", "Pass" if ok else "Error",
                  fmt_inr(f["_amount_secured"]), "Found" if ok else ", ".join(fmt_inr(a) for a in X.amounts_in_context(text)[:3]),
                  source=doc.name, method=method, reference="Field 6(b)(iii)",
                  remark="" if ok else "Use the final amount after the last modification.")
    if key == "resolution" and f["board_resolution_date"]:
        ok = parse_date(f["board_resolution_date"]) in ds
        r.add("Board resolution date", "Pass" if ok else "Warning", f["board_resolution_date"],
              "Found" if ok else "Not found", source=doc.name, method=method)
