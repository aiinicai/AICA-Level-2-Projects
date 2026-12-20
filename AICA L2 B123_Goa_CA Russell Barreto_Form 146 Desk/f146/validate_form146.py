#!/usr/bin/env python3
"""
validate_form146.py - sanity-check Form 146 data before building the PDF.

Usage:  python3 validate_form146.py data.json
Exit code 1 if any "error" is found (warnings and info never fail the run).

The same checks run automatically inside build_form146_pdf.py and are printed on
the last page of the PDF, so the CA sees them next to the data.
"""
import datetime
import json
import re
import sys

PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
TAN = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
BSR = re.compile(r"^[0-9]{7}$")
CCY = re.compile(r"^[A-Z]{3}$")
UDIN = re.compile(r"^[A-Z0-9]{18}$")
MRN = re.compile(r"^[0-9]{5,6}$")
FRN = re.compile(r"^[0-9]{5,6}[A-Z]$")

NEW_ACT_START = datetime.date(2026, 4, 1)


def blank(v):
    return v is None or (isinstance(v, str) and not v.strip()) or v == "-"


def get(d, path, default=None):
    cur = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def yn(v):
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("yes", "y", "true"):
            return "Yes"
        if s in ("no", "n", "false"):
            return "No"
    return None


def to_num(v):
    if blank(v):
        return None
    try:
        return float(str(v).replace(",", "").replace("₹", "").strip())
    except ValueError:
        return None


def parse_date(v):
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v if isinstance(v, datetime.date) else v.date()
    if blank(v):
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y", "%d %B %Y"):
        try:
            return datetime.datetime.strptime(str(v).strip(), fmt).date()
        except ValueError:
            continue
    return None


def validate(form, prepared_on=None):
    """Return a list of {level, field, msg}. level in error | warn | info."""
    out = []

    def add(level, field, msg):
        out.append({"level": level, "field": field, "msg": msg})

    def need(path, field, label, level="error"):
        if blank(get(form, path)):
            add(level, field, f"{label} is missing.")
            return False
        return True

    def fmt(path, field, label, rx, hint, level="error", upper=True):
        v = get(form, path)
        if blank(v):
            return
        s = str(v).strip().upper() if upper else str(v).strip()
        if not rx.match(s):
            add(level, field, f"{label} '{v}' does not look right ({hint}).")

    today = parse_date(prepared_on) or datetime.date.today()

    # ---- Remitter -------------------------------------------------------
    for path, f, lab in [("remitter.name", "1", "Remitter name"),
                         ("remitter.address", "2", "Remitter address"),
                         ("remitter.pan", "3", "Remitter PAN"),
                         ("remitter.status", "4", "Remitter status"),
                         ("remitter.residential_status", "5", "Remitter residential status")]:
        need(path, f, lab)
    fmt("remitter.pan", "3", "Remitter PAN", PAN, "10 characters, e.g. ABCDE1234F")
    fmt("remitter.tan", "6", "Remitter TAN", TAN, "10 characters, e.g. ABCD12345E")
    need("remitter.email", "7", "Remitter email", "warn")
    need("remitter.phone", "8", "Remitter contact number", "warn")

    # ---- Remittee -------------------------------------------------------
    need("remittee.name", "9", "Remittee name")
    if blank(get(form, "remittee.pan")) and blank(get(form, "remittee.tin")):
        add("error", "10/11", "Remittee has neither PAN nor TIN. TIN in the country of residence is "
                              "mandatory when there is no PAN (Rule 217).")
    fmt("remittee.pan", "10", "Remittee PAN", PAN, "10 characters")
    need("remittee.country", "12", "Remittee country of residence")
    need("remittee.address", "13", "Remittee address in country of residence")
    need("remittee.principal_place_of_business", "14", "Principal place of business", "warn")

    # ---- Remittance -----------------------------------------------------
    need("remittance.country", "17", "Country to which remittance is made")
    if need("remittance.currency", "18", "Currency"):
        fmt("remittance.currency", "18", "Currency", CCY, "3-letter code such as USD")
    af = to_num(get(form, "remittance.amount_foreign"))
    ai = to_num(get(form, "remittance.amount_inr"))
    if af is None or af <= 0:
        add("error", "19", "Amount in foreign currency is missing or not a positive number.")
    if ai is None or ai <= 0:
        add("error", "19", "Amount in INR is missing or not a positive number.")
    need("remittance.bank.ifsc", "20(a)", "Bank IFSC")
    fmt("remittance.bank.ifsc", "20(a)", "IFSC", IFSC, "11 characters, 5th is zero")
    need("remittance.bank.name", "20(b)", "Bank name")
    need("remittance.bank.bsr", "20(d)", "BSR code")
    fmt("remittance.bank.bsr", "20(d)", "BSR code", BSR, "7 digits", upper=False)
    same = yn(get(form, "remittance.authorised_dealer.same_as_bank"))
    if same is None:
        add("error", "21(a)", "State whether the bank and the authorised dealer are the same (Yes/No).")
    elif same == "No":
        need("remittance.authorised_dealer.name", "21(b)", "Authorised dealer name")
    pd = parse_date(get(form, "remittance.proposed_date"))
    if pd is None:
        add("error", "22", "Proposed date of remittance is missing or not a recognisable date.")
    else:
        if pd < NEW_ACT_START:
            add("error", "22", "Remittance dated before 1 Apr 2026 falls under the Income-tax Act 1961: "
                               "use the old Form 15CB, not Form 146.")
        elif pd < today:
            add("warn", "22", "Proposed date is already past. Form 146 must be filed before the remittance is made.")
    need("remittance.nature", "23", "Nature of remittance")
    need("remittance.purpose_code", "24", "RBI purpose code (group)")
    need("remittance.sub_code", "25", "RBI purpose sub-code")
    if yn(get(form, "remittance.grossed_up")) is None:
        add("error", "26", "State whether tax is grossed up under section 393(10) (Yes/No).")

    # ---- Taxability under the Act --------------------------------------
    chargeable = yn(get(form, "taxability_act.chargeable"))
    if chargeable is None:
        add("error", "27(a)", "State whether the remittance is chargeable to tax in India (Yes/No).")
    elif chargeable == "No":
        need("taxability_act.reasons", "27(b)", "Reasons for non-chargeability")
        add("info", "27(a)", "Form 146 is mandatory only where the remittance is taxable and exceeds Rs 5 lakh "
                             "in the tax year. For a non-chargeable remittance, confirm the bank/AD actually asked for it.")
    else:
        for path, f, lab in [("taxability_act.section", "27(c)(i)", "Section under which chargeable"),
                             ("taxability_act.taxable_income", "27(c)(ii)", "Amount of income chargeable"),
                             ("taxability_act.tax_liability", "27(c)(iii)", "Tax liability"),
                             ("taxability_act.basis", "27(c)(iv)", "Basis of determining income and tax"),
                             ("taxability_act.rate", "27(c)(v)", "Rate of deduction (%)")]:
            need(path, f, lab)

    # ---- DTAA relief ----------------------------------------------------
    claimed = yn(get(form, "dtaa_relief.claimed"))
    if claimed is None:
        add("error", "28", "State whether relief is claimed under DTAA (Yes/No).")
    elif claimed == "Yes":
        for path, f, lab in [("dtaa_relief.trc_obtained", "28(a)", "TRC obtained (Yes/No)"),
                             ("dtaa_relief.trc_number", "28(b)", "TRC number"),
                             ("dtaa_relief.dtaa", "28(c)", "Relevant DTAA"),
                             ("dtaa_relief.article", "28(d)", "DTAA article"),
                             ("dtaa_relief.nature", "28(e)", "Nature of payment as per DTAA"),
                             ("dtaa_relief.taxable_income", "28(f)", "Taxable income as per DTAA"),
                             ("dtaa_relief.tax_liability", "28(g)", "Tax liability as per DTAA")]:
            need(path, f, lab)
        if yn(get(form, "dtaa_relief.trc_obtained")) == "No":
            add("warn", "28(a)", "DTAA relief claimed without a TRC. Check Form 41 / Rule 217 alternatives.")
    # ---- DTAA heads A-D -------------------------------------------------
    any_head = False
    any_taxable = False
    for head, f in [("A", "29A"), ("B", "29B"), ("C", "29C"), ("D", "29D")]:
        h = get(form, f"dtaa.{head}") or {}
        t = yn(h.get("taxable"))
        if t is not None:
            any_head = True
        if t == "Yes":
            any_taxable = True
            for k, lab in [("article", "article of DTAA"), ("amount", "amount taxable in India"),
                           ("rate", "rate of TDS as per DTAA")]:
                if blank(h.get(k)) and not (head == "C" and k == "amount"):
                    add("error", f, f"'{lab}' is missing although taxable is Yes.")
            if head == "C" and blank(h.get("ltcg")) and blank(h.get("stcg")):
                add("error", f, "29C: enter long-term and/or short-term capital gains.")
        elif t == "No" and blank(h.get("reasons")):
            add("warn", f, "Give brief reasons (with the DTAA article) for non-taxability.")
    if not any_head:
        add("error", "29", "None of the heads A/B/C/D has a Yes/No conclusion.")
    if claimed == "No" and any_taxable:
        add("warn", "28/29", "DTAA conclusion shows taxable income but relief under DTAA is marked No. Check consistency.")

    # ---- TDS ------------------------------------------------------------
    tds = to_num(get(form, "tds.amount"))
    if tds is None:
        add("error", "30", "Amount of tax deducted at source is missing (enter 0 if nil).")
    rate = to_num(get(form, "tds.rate"))
    if rate is None:
        add("error", "32", "Rate of deduction is missing (enter 0 if nil).")
    if tds is not None and tds > 0:
        if blank(get(form, "tds.date")):
            add("error", "34", "Date of deduction of tax at source is missing.")
        if rate == 0:
            add("warn", "32", "TDS amount is above zero but the rate is 0.")
    if (chargeable == "Yes" or any_taxable) and tds == 0:
        add("warn", "30", "Remittance is shown as taxable but TDS is nil. Confirm.")
    if tds is not None and ai is not None and yn(get(form, "remittance.grossed_up")) != "Yes":
        net_inr = to_num(get(form, "tds.net_inr"))
        if net_inr is not None and abs((ai - tds) - net_inr) > 1:
            add("warn", "33", f"Net INR {net_inr:,.2f} does not equal remittance less TDS ({ai - tds:,.2f}).")
        if tds == 0:
            nf = to_num(get(form, "tds.net_foreign"))
            if nf is not None and af is not None and abs(nf - af) > 0.005:
                add("warn", "33", "With nil TDS the net foreign amount should equal the gross foreign amount.")

    # ---- Accountant -----------------------------------------------------
    for path, f, lab in [("accountant.name", "Verification", "Accountant name"),
                         ("accountant.pan", "Verification", "Accountant PAN"),
                         ("accountant.mrn", "Verification", "Membership number"),
                         ("accountant.firm", "Verification", "Firm name"),
                         ("accountant.frn", "Verification", "Firm registration number"),
                         ("accountant.place", "Verification", "Place"),
                         ("accountant.date", "Verification", "Date")]:
        need(path, f, lab)
    fmt("accountant.pan", "Verification", "Accountant PAN", PAN, "10 characters")
    fmt("accountant.mrn", "Verification", "Membership number", MRN, "5-6 digits", upper=False)
    fmt("accountant.frn", "Verification", "FRN", FRN, "digits followed by a letter, e.g. 123456W", level="warn")
    u = get(form, "accountant.udin")
    if blank(u):
        add("info", "Verification", "UDIN not yet generated. Generate it on the ICAI UDIN portal, or choose "
                                    "'I do not have UDIN / I will update UDIN later' at e-verify.")
    elif not UDIN.match(str(u).strip().upper()):
        add("error", "Verification", f"UDIN '{u}' must be 18 letters/digits.")

    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    forms = data.get("forms", [])
    prepared_on = get(data, "meta.prepared_on")
    errors = 0
    for i, form in enumerate(forms, 1):
        label = form.get("label") or f"form {i}"
        issues = validate(form, prepared_on)
        print(f"\n== {label}: {len(issues)} finding(s)")
        for it in issues:
            print(f"  [{it['level'].upper():5}] {it['field']}: {it['msg']}")
            errors += it["level"] == "error"
    print(f"\n{errors} error(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
