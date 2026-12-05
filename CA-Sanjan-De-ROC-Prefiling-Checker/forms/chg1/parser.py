"""Field extraction for Form CHG-1 (MCA V3 PDF). Deterministic, no AI."""
from __future__ import annotations

import re

from core.formdoc import FormDoc, load_form
from core.normalise import parse_amount, parse_date


def parse(src) -> dict:
    d: FormDoc = load_form(src) if not isinstance(src, FormDoc) else src
    v = d.value
    f: dict = {}
    f["cin"] = v(r"Corporate Identity Number")
    f["company_name"] = v(r"\*?Name of the Company")
    f["registered_office"] = v(r"Address of the registered office", tol=40)
    purpose = d.choices(r"This form is for registration of")
    f["purpose"] = "Modification" if any("Modification" in p for p in purpose) else (
        "Creation" if any("Creation" in p for p in purpose) else "")
    f["charge_id_modified"] = v(r"Charge ID of the charge to be modified")
    app = d.choices(r"Whether the applicant is")
    f["applicant"] = app[0] if app else ""
    f["instrument_date"] = v(r"Date of the instrument creating or modifying")
    f["instrument_description"] = v(r"Nature, description and brief particulars of the instrument", tol=30)
    f["created_outside_india"] = d.yes_no(r"Whether charge is created or modified outside India")
    f["property_types"] = d.choices(r"Description of the property charged indicating",
                                    until=r"If others, please specify")
    f["property_others"] = v(r"If others, please specify", tol=20)
    f["consortium"] = d.yes_no(r"Whether consortium finance is involved")
    f["lead_banker"] = v(r"Lead Banker's Name")
    f["joint_charge"] = d.yes_no(r"Whether joint charge involved")
    f["num_charge_holders"] = v(r"Number of charge holder")
    f["pari_passu"] = d.yes_no(r"Whether Charges rank pari passu")
    f["holder_category"] = v(r"Nationalised bank/Scheduled bank", tol=20) or v(r"^\*?Category")
    hname_anchor = d.find(r"^\*Name$|^\*Name\b(?! of)")
    f["holder_name"] = d.value(r"^\*Name\s*$") or d.value(r"^\*Name\b(?! of)")
    f["holder_cin"] = v(r"CIN \(if applicable\)")
    f["holder_address"] = " ".join(x for x in [v(r"Address Line 1"), v(r"Address Line 2")] if x)
    f["holder_city"] = v(r"^\*City")
    f["holder_state"] = v(r"State/UT")
    f["holder_pin"] = v(r"Pin code/Zip Code")
    f["holder_pan"] = v(r"Income Tax- Permanent Account Number")
    f["amount_secured"] = v(r"Maximum Amount secured by the charge\b(?! in words)")
    f["amount_words"] = v(r"Maximum Amount secured by the charge in words")
    f["foreign_currency_details"] = v(r"amount secured by the charge is in foreign currency")
    f["title_deed_deposit_date"] = v(r"Date of Creating Security Interest by actual")
    f["borrower_account_no"] = v(r"Borrower.s customer/account number")
    f["rate_of_interest"] = v(r"Rate of interest")
    f["repayment_months"] = v(r"Repayment term \(in months\)")
    f["repayment_terms"] = v(r"Terms of Repayment")
    f["nature_of_facility"] = v(r"Nature of facility", tol=40)
    f["disbursement_date"] = v(r"Date of Disbursement")
    f["misc_info"] = v(r"Miscellaneous narrative information")
    f["margin"] = v(r"\*Margin", tol=50)
    f["extent_operation"] = v(r"Extent and operation of the charge", tol=40)
    f["others"] = v(r"^\(k\) Others")
    f["property_particulars"] = v(r"Short particulars of the property or asset", mode="below")
    f["not_in_company_name"] = d.yes_no(r"Whether any of the property or interest therein")
    f["prior_creation_date"] = v(r"Date of creation/last modification prior")
    f["modification_particulars"] = v(r"Particulars of the present modification", tol=30)
    f["attachments"] = _attachments(d)
    f["board_resolution_date"] = _resolution_date(d.full_text)
    f["srn"] = _after(d.full_text, r"eForm Service request number \(SRN\)\s*\n?\s*([A-Z]{1,2}\d{6,10})")
    f["filing_date"] = _after(d.full_text, r"eForm filing date \(DD/MM/YYYY\)\s*\n?\s*(\d{2}/\d{2}/\d{4})")
    f["signatory_din"] = _after(d.full_text, r"DIN1\s+(\d{8})")
    f["signatory_designation"] = _after(d.full_text, r"Designation\s+(Director|Manager|Company Secretary|CFO|CEO)")
    f["professional_membership"] = _after(d.full_text, r"DIN3\s+(\d{4,7})")

    # typed values
    f["_amount_secured"] = parse_amount(f["amount_secured"])
    f["_instrument_date"] = parse_date(f["instrument_date"])
    f["_prior_date"] = parse_date(f["prior_creation_date"])
    f["_filing_date"] = parse_date(f["filing_date"])
    f["_rate"] = _pct(f["rate_of_interest"])
    return f


def _after(text: str, rx: str) -> str:
    m = re.search(rx, text)
    return m.group(1) if m else ""


def _pct(s: str):
    m = re.search(r"(\d+(?:\.\d+)?)\s*%?", s or "")
    return float(m.group(1)) if m else None


def _resolution_date(text: str) -> str:
    m = re.search(r"resolution no\.?.{0,40}?(\d{2}/\d{2}/\d{4})", text, re.S | re.I)
    return m.group(1) if m else ""


def _attachments(d: FormDoc) -> dict:
    """Names of files attached in the form (they appear as text near the labels)."""
    t = d.full_text
    i = t.find("Attachments")
    j = t.find("Declaration", i)
    block = t[i:j] if i >= 0 else ""
    files = re.findall(r"[\w\-. ()&,]+?\.pdf", block.replace("\n", " "), re.I)
    files = [re.sub(r"^.*?(?:charge|attachment\(s\)- if any|acquisitions;)\s*", "", x, flags=re.I).strip()
             for x in files]
    return {"files": [x for x in files if x], "raw": block}


FIELD_LABELS = {
    "cin": "1 CIN", "company_name": "2(a) Name of the company", "purpose": "3(a) Creation / Modification",
    "charge_id_modified": "3(b) Charge ID", "applicant": "4 Applicant",
    "instrument_date": "5(a) Date of instrument", "instrument_description": "5(b) Instrument description",
    "property_types": "7(a) Type of charge", "property_others": "7(b) Others specified",
    "consortium": "8(a) Consortium", "joint_charge": "8(b) Joint charge",
    "num_charge_holders": "8(c) No. of charge holders", "pari_passu": "8(d) Pari passu",
    "holder_category": "9 Category", "holder_name": "9 Charge holder", "holder_cin": "9 Charge holder CIN",
    "holder_city": "9 City", "holder_state": "9 State", "amount_secured": "10(a) Amount secured",
    "amount_words": "10(b) Amount in words", "rate_of_interest": "11(c) Rate of interest",
    "repayment_months": "11(d) Repayment term (months)", "repayment_terms": "11(e) Terms of repayment",
    "nature_of_facility": "11(f) Nature of facility", "margin": "11(i) Margin",
    "extent_operation": "11(j) Extent and operation", "property_particulars": "13(a) Property charged",
    "prior_creation_date": "16 Prior creation / modification date",
    "modification_particulars": "17 Particulars of modification",
    "board_resolution_date": "Board resolution date", "srn": "SRN", "filing_date": "Filing date",
    "registered_office": "2(b) Registered office", "created_outside_india": "5(c) Created outside India",
    "lead_banker": "8(a) Lead banker", "holder_address": "9 Charge holder address", "holder_pin": "9 PIN code",
    "holder_pan": "9 Charge holder PAN (masked on MCA)", "foreign_currency_details": "10(c) Foreign currency",
    "title_deed_deposit_date": "11(a) Date of deposit of title deeds", "borrower_account_no": "11(b) Borrower account no.",
    "disbursement_date": "11(g) Date of disbursement", "misc_info": "11(h) Miscellaneous information",
    "others": "11(k) Others", "not_in_company_name": "15 Property not in company's name",
    "signatory_din": "Declaration: signatory DIN", "signatory_designation": "Declaration: designation",
    "professional_membership": "Certificate: professional membership no.",
}
