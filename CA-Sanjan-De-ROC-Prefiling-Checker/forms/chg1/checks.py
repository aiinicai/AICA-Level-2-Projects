"""
CHG-1 checks.

Rule-based checks run without AI and use real values locally.
AI checks (type of charge, property described, borrower vs company) are added by
forms/chg1/ai_checks.py only when the user switches AI on and consents.
"""
from __future__ import annotations

from core import crosscheck as X
from core.fees import estimate
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr, similarity, words_to_amount
from core.ocr import DocText

from .parser import parse

NAME_OK = 85.0


def run(form_src, docs: dict[str, DocText] | None = None, settings: dict | None = None) -> CheckResult:
    docs = {k: v for k, v in (docs or {}).items() if v is not None}
    settings = settings or {}
    f = parse(form_src)
    r = CheckResult("CHG-1", company=f["company_name"], cin=f["cin"], srn=f["srn"], fields=f)
    _form_internal(r, f)
    _timeline_and_fee(r, f, settings)
    for key, doc in docs.items():
        _against_document(r, f, key, doc)
    if "instrument" not in docs:
        r.add("Charge instrument uploaded", "Not checked",
              remark="Upload the deed / agreement to verify names, amount and date against it.")
    _attachment_list(r, f)
    return r


# ------------------------------------------------------------------ internal
def _form_internal(r: CheckResult, f: dict):
    cin = X.decode_cin(f["cin"])
    if not cin:
        r.add("CIN format", "Error", f["cin"], "21-character CIN", reference="Field 1")
    else:
        r.add("CIN format", "Pass", f["cin"], f"{cin['type']}, {cin['state']}, incorporated {cin['year']}",
              reference="Field 1")
        if cin["state"].lower() not in (f["registered_office"] or "").lower():
            r.add("Registered office state vs CIN state code", "Warning", f["registered_office"],
                  f"CIN state code {cin['state_code']} = {cin['state']}", reference="Field 1 / 2(b)",
                  remark="If the office moved state, the CIN would normally change too.")

    # amount in figures vs words
    amt, words = f["_amount_secured"], words_to_amount(f["amount_words"])
    if amt is None:
        r.add("Amount secured present", "Error", f["amount_secured"], reference="Field 10(a)")
    elif words is None:
        r.add("Amount in words", "Warning", f["amount_words"], fmt_inr(amt), reference="Field 10(b)",
              remark="Could not read the amount in words.")
    elif abs(words - amt) >= 1:
        r.add("Amount in figures matches amount in words", "Error", fmt_inr(amt),
              f"Words say {fmt_inr(words)}", reference="Field 10(a) vs 10(b)", method="Calculation",
              remark="The MCA form fills in the words from the figures, so a mismatch suggests the PDF was "
                     "altered or is not the final portal version. Regenerate the form on the MCA portal.")
    else:
        r.add("Amount in figures matches amount in words", "Pass", fmt_inr(amt), f["amount_words"],
              reference="Field 10(a) vs 10(b)", method="Calculation")

    if f["purpose"] == "Modification":
        if not f["charge_id_modified"]:
            r.add("Charge ID for modification", "Error", "(blank)", reference="Field 3(b)")
        if not f["_prior_date"]:
            r.add("Date of prior creation / modification", "Error", "(blank)", reference="Field 16")
        elif f["_instrument_date"] and f["_prior_date"] > f["_instrument_date"]:
            r.add("Prior date is before present modification", "Error", f["prior_creation_date"],
                  f["instrument_date"], reference="Field 16 vs 5(a)")
        if not f["modification_particulars"]:
            r.add("Particulars of modification", "Error", "(blank)", reference="Field 17",
                  remark="This text is printed on the certificate of modification.")
    elif not f["purpose"]:
        r.add("Creation / Modification selected", "Warning", "(not detected)", reference="Field 3(a)")

    if any("Others" == p.strip() for p in f["property_types"]) and not f["property_others"]:
        r.add("'Others' type of charge specified", "Error", "Others ticked", "7(b) blank", reference="Field 7(b)")
    if not f["property_types"]:
        r.add("Type of charge selected", "Error", "(none ticked)", reference="Field 7(a)")
    if any("Immovable" in p for p in f["property_types"]):
        r.add("Immovable property details", "Info", ", ".join(f["property_types"]),
              reference="Fields 13(b), 14", remark="Check plot / dwelling details and title documents against the mortgage deed.")
    if f["consortium"] == "Yes" and not f["lead_banker"]:
        r.add("Lead banker for consortium", "Error", "Consortium = Yes", "Lead banker blank", reference="Field 8(a)")
    try:
        n = int(f["num_charge_holders"] or 0)
    except ValueError:
        n = 0
    if n > 1 and f["joint_charge"] != "Yes":
        r.add("Joint charge for multiple charge holders", "Warning", f"{n} charge holders",
              f"Joint charge = {f['joint_charge']}", reference="Field 8(b)/(c)")

    hc = X.decode_cin(f["holder_cin"]) if f["holder_cin"] else None
    if f["holder_cin"] and not hc:
        r.add("Charge holder CIN format", "Warning", f["holder_cin"], reference="Field 9")
    if f["holder_cin"] and f["holder_cin"] == f["cin"]:
        r.add("Charge holder CIN differs from company CIN", "Error", f["holder_cin"], reference="Field 9")

    rate = f["_rate"]
    if rate is None:
        r.add("Rate of interest", "Error", f["rate_of_interest"] or "(blank)", reference="Field 11(c)")
    elif not 0 < rate < 36:
        r.add("Rate of interest plausible", "Warning", f["rate_of_interest"], reference="Field 11(c)")
    if f["repayment_months"] and not f["repayment_months"].strip().isdigit():
        r.add("Repayment term in months", "Warning", f["repayment_months"], "Whole number of months",
              reference="Field 11(d)")
    if f["_instrument_date"] and f["_filing_date"] and f["_instrument_date"] > f["_filing_date"]:
        r.add("Instrument date not after filing date", "Error", f["instrument_date"], f["filing_date"],
              reference="Field 5(a)")


def _timeline_and_fee(r: CheckResult, f: dict, settings: dict):
    filing = f["_filing_date"] or settings.get("check_date")
    est = estimate("CHG-1", f["_instrument_date"], filing,
                   nominal_capital=settings.get("nominal_capital"),
                   small_or_opc=bool(settings.get("small_or_opc")),
                   amount_secured=f["_amount_secured"])
    r.fee = est
    basis = "SRN filing date" if f["_filing_date"] else "today's date (form not yet filed)"
    if est.status == "not allowed":
        r.add("Filing within time limit (Sec 77)", "Error", f["instrument_date"],
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)}",
              source="rules/fees.yaml", reference="Sec 77 / Rule 3", method="Calculation",
              remark=" ".join(est.notes))
    elif est.status == "delayed":
        r.add("Filing within 30 days (Sec 77)", "Warning", f"Instrument dated {f['instrument_date']}",
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)} - {est.delay_days} day(s) late",
              source="rules/fees.yaml", reference="Sec 77 / Rule 3", method="Calculation",
              remark=f"Estimated fee {fmt_inr(est.total)} (normal {fmt_inr(est.normal_fee)} + additional "
                     f"{fmt_inr(est.additional_fee)}" + (f" + ad valorem {fmt_inr(est.ad_valorem_fee)}" if est.ad_valorem_fee else "")
                     + "). The declaration on delay in the form must be appropriate.")
    elif est.due_date:
        r.add("Filing within 30 days (Sec 77)", "Pass", f"Instrument dated {f['instrument_date']}",
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)}",
              source="rules/fees.yaml", reference="Sec 77", method="Calculation")


# --------------------------------------------------------------- documents
DOC_NAMES = {"instrument": "Charge instrument", "sanction": "Sanction letter",
             "resolution": "Board resolution", "previous": "Previous CHG-1", "master": "Master data"}


def _against_document(r: CheckResult, f: dict, key: str, doc: DocText):
    name = DOC_NAMES.get(key, key)
    text = doc.text
    method = "OCR + Rule" if doc.scanned_pages else "Rule"
    r.documents.append({"key": key, "name": doc.name, "label": name, "pages": len(doc.pages),
                        "ocr_pages": doc.scanned_pages, "review_pages": doc.review_pages})
    if doc.review_pages:
        r.add(f"{name}: readable", "Warning", doc.name, f"Low OCR confidence on page(s) {doc.review_pages}",
              source=doc.name, method=method, remark="Verify these pages manually.")
    if len(text.strip()) < 50:
        r.add(f"{name}: text available", "Not checked", doc.name, "No readable text",
              source=doc.name, remark="Install an OCR engine or upload a clearer copy.")
        return

    # company name
    sc, hit = X.best_name_match(f["company_name"], text)
    r.add(f"Company name in {name}", "Pass" if sc >= NAME_OK else "Warning",
          f["company_name"], hit or "(not found)", source=doc.name, method=method,
          remark="" if sc >= NAME_OK else f"Best match {sc:.0f}% - check if the borrower is a different entity "
                                          "(third-party security) or the name is written differently.")
    if key in ("instrument", "sanction", "previous") and f["holder_name"]:
        sc, hit = X.best_name_match(f["holder_name"], text)
        r.add(f"Charge holder in {name}", "Pass" if sc >= NAME_OK else "Warning",
              f["holder_name"], hit or "(not found)", source=doc.name, method=method)

    # amount
    amt = f["_amount_secured"]
    if amt and key in ("instrument", "sanction"):
        if X.amount_present(amt, text):
            r.add(f"Amount secured in {name}", "Pass", fmt_inr(amt), "Found", source=doc.name, method=method)
        else:
            found = X.amounts_in_context(text)[:4]
            total = sum(found) if found else 0
            sev = "Warning" if found and (abs(total - amt) < 1) else "Error" if found else "Warning"
            r.add(f"Amount secured in {name}", sev, fmt_inr(amt),
                  ", ".join(fmt_inr(a) for a in found) or "(no amount found)", source=doc.name, method=method,
                  reference="Field 10(a)",
                  remark="Amount secured should equal the limit(s) covered by this charge. "
                         "If several facilities are covered, confirm the total.")

    # instrument date (only meaningful in the deed itself)
    if key == "instrument" and f["_instrument_date"]:
        ds = X.dates_in(text)
        ok = f["_instrument_date"] in ds
        r.add("Instrument date in deed", "Pass" if ok else "Warning", f["instrument_date"],
              "Found" if ok else (", ".join(fmt_date(d) for d in ds[:5]) or "(no date found)"),
              source=doc.name, method=method, reference="Field 5(a)",
              remark="" if ok else "Execution date could not be confirmed; check the stamp / execution page.")

    # rate and tenor (sanction letter usually carries them)
    if key in ("sanction", "instrument") and f["_rate"] is not None:
        rates = X.rates_in(text)
        if rates:
            ok = any(abs(x - f["_rate"]) < 0.001 for x in rates)
            r.add(f"Rate of interest vs {name}", "Pass" if ok else "Warning", f["rate_of_interest"],
                  ", ".join(f"{x:g}%" for x in rates), source=doc.name, method=method, reference="Field 11(c)",
                  remark="" if ok else "Rate differs. If the rate is floating (e.g. MCLR + spread) the form "
                                       "may show the effective rate - confirm which is intended.")
    if key == "sanction" and (f["repayment_months"] or "").strip().isdigit():
        tenors = X.tenors_in_months(text)
        if tenors:
            m = int(f["repayment_months"])
            ok = m in tenors
            r.add("Repayment term vs sanction letter", "Pass" if ok else "Info", f"{m} months",
                  ", ".join(f"{t} months" for t in tenors), source=doc.name, method=method,
                  reference="Field 11(d)",
                  remark="" if ok else "Tenor may include a moratorium; confirm the period entered.")

    if key == "resolution" and f["board_resolution_date"]:
        from core.normalise import parse_date
        d = parse_date(f["board_resolution_date"])
        ok = d in X.dates_in(text)
        r.add("Board resolution date", "Pass" if ok else "Warning", f["board_resolution_date"],
              "Found" if ok else "Not found in resolution copy", source=doc.name, method=method,
              reference="Declaration")

    if key == "previous":
        sc = similarity(f["holder_name"], X.best_name_match(f["holder_name"], text)[1])
        if f["purpose"] == "Modification" and f["_prior_date"]:
            ok = f["_prior_date"] in X.dates_in(text)
            r.add("Prior creation / modification date vs previous filing", "Pass" if ok else "Warning",
                  f["prior_creation_date"], "Found" if ok else "Not found", source=doc.name, method=method,
                  reference="Field 16")


def _attachment_list(r: CheckResult, f: dict):
    files = f["attachments"]["files"]
    if not files:
        r.add("Instrument attached in form", "Error", "(no attachment found)", reference="Attachment (a)",
              remark="The instrument of creation / modification is a mandatory attachment.")
    else:
        r.add("Attachments listed in form", "Info", ", ".join(files), reference="Attachments")
