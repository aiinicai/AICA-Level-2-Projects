"""
importers.py - seed the client, remittee and form databases from earlier filings.

  * Form 146 JSON written by the IT Department's utility (or by this app): from_portal_json()
  * Filed Form 146 PDFs downloaded from the portal: from_pdf()  (format to be confirmed on real samples)
Import creates the client (matched on PAN) and the remittee (matched on name within the client) if they
are new, and adds the form as an earlier filing that can be used as a template.
"""
import json
import re

from . import jsongen, model

_YN = {"Y": "Yes", "N": "No"}
_RES = {"RES": "Resident", "NRI": "Non-resident", "NOR": "Resident but not ordinarily resident"}


def _label(field, code):
    if code in (None, ""):
        return ""
    for c, lab in jsongen.values(field):
        if str(c) == str(code):
            return lab
    return str(code)


def from_portal_json(d):
    """Return (client, remittee, form_data) dicts from one utility JSON object."""
    g = lambda k: d.get(k, "")  # noqa: E731
    yn = lambda k: _YN.get(d.get(k), "")  # noqa: E731
    client = {"name": g("form19bf8RemitterName"), "address": g("form19bf8Address"), "pan": g("form19bf8PAN"),
              "status": g("form19bf8Status"), "residential_status": _RES.get(g("form19bf8ResStatus"), ""),
              "tan": g("form19bf8TAN"), "email": g("form19bf8Email"), "phone": str(g("form19bf8MobileNumber")),
              "bank_ifsc": g("form19bf8IFSCcode"), "bank_name": g("form19bf8NameBank"), "bank_branch": g("form19bf8Branch"),
              "bank_bsr": g("form19bf8BSRcode"), "ad_same": yn("form19bf8Dealer"),
              "ad_name": _label("form19bf8NameDealer", g("form19bf8NameDealer")), "itdrein": g("form19bf8Itdrein")}
    remittee = {"name": g("form19bf8RemiteeName"), "pan": g("form19bf8RemiteePAN"), "tin": g("form19bf8RemiteeTIN"),
                "country": _label("form19bf8RemiteeCountry", g("form19bf8RemiteeCountry")),
                "address": g("form19bf8RemiteeFullAddr"), "principal_place_of_business": g("form19bf8BusinPlace"),
                "email": g("form19bf8RemiteeEmail"), "phone": str(g("form19bf8RemiteeMob")),
                "trc_no": g("form19bf8TaxResidNum"), "dtaa": g("form19bf8Relevant")}
    nature = _label("form19bf8RemittanceName", g("form19bf8RemittanceName"))
    if g("form19bf8remittanceNatureOthTxt"):
        nature = g("form19bf8remittanceNatureOthTxt")
    data = model.merge_defaults({
        "remittance": {"country": _label("form19bf8RemittaceCntry", g("form19bf8RemittaceCntry")),
                       "currency": g("form19bf8Currency"), "amount_foreign": g("form19bf8AmtPayableFore"),
                       "amount_inr": g("form19bf8AmtPayableInd"),
                       "bank": {"ifsc": g("form19bf8IFSCcode"), "name": g("form19bf8NameBank"),
                                "branch": g("form19bf8Branch"), "bsr": g("form19bf8BSRcode")},
                       "authorised_dealer": {"same_as_bank": yn("form19bf8Dealer"),
                                             "name": client["ad_name"] or g("form19bf8NameBank"), "itdrein": g("form19bf8Itdrein")},
                       "proposed_date": g("form19bf8ProposedDate"), "nature": nature,
                       "purpose_code": _label("form19bf8Purposecode", g("form19bf8Purposecode")),
                       "sub_code": g("form19bf8Subcode"), "grossed_up": yn("form19bf8GrossedTax")},
        "taxability_act": {"chargeable": yn("form19bf8RemittanceTax"), "reasons": g("form19bf8Reasons"),
                           "section": g("form19bf8Taxable"), "taxable_income": g("form19bf8TaxableInc"),
                           "tax_liability": g("form19bf8TaxLiability"), "basis": g("form19bf8Taxdetermine"),
                           "rate": g("form19bf8Ratededctax")},
        "dtaa_relief": {"claimed": yn("form19bf8ReliefClaimed"), "trc_obtained": yn("form19bf8TaxResidency"),
                        "trc_number": g("form19bf8TaxResidNum"), "dtaa": g("form19bf8Relevant"),
                        "article": g("form19bf8Article"), "nature": g("form19bf8NaturePayment"),
                        "taxable_income": g("form19bf8TaxbleIncome"), "tax_liability": g("form19bf8TaxbleLiablity")},
        "dtaa": {"A": {"taxable": yn("form19bf8RemitanceAcc"), "article": g("form19bf8ArticleDTAA"),
                       "amount": g("form19bf8AmtTaxInd"), "rate": g("form19bf8RateDTAA"), "reasons": g("form19bf8CertAdd")},
                 "B": {"taxable": yn("form19bf8RemittanceDrp"), "article": g("form19bf8DedTax"),
                       "amount": g("form19bf8AmtPay"), "rate": g("form19bf8SubItems"), "reasons": g("form19bf8ArticleReasons")},
                 "C": {"taxable": yn("form19bf8CaptialGains"), "article": g("form19bf8articleDt"),
                       "rate": g("form19bf8LongTerm"), "reasons": g("form19bf8Basis")},
                 "D": {"nature": g("form19bf8NatureRemittance"), "taxable": yn("form19bf8TaxableIncDTAA"),
                       "article": g("form19bf8FurnishReasons"), "amount": g("form19bf8ShortTerm"),
                       "rate": g("form19bf8AmountTDS"), "reasons": g("form19bf8Taxdetermine1")}},
        "tds": {"amount": g("form19bf8AmtPayableFore1"),
                "deducted_per_act": {"1": "Yes", "2": "No"}.get(str(g("form19bf8RateTDS")), ""),
                "rate": g("form19bf8OthersTDS"), "net_foreign": g("form19bf8TDSforeign"),
                "net_inr": g("form19bf8TDSIndian"), "date": g("form19bf8DateAmtTDS")},
        "udin": g("form19bf8BSCcodeTDS"), "cert_date": g("form19bf8CertDate"),
    })
    for sect in data.values():          # numbers back to strings for the editor
        if isinstance(sect, dict):
            for k, v in list(sect.items()):
                if isinstance(v, (int, float)):
                    sect[k] = str(v)
    return client, remittee, data


def _same_filing(data):
    """What makes two filings the same remittance: currency, foreign amount and proposed date."""
    m = data.get("remittance") or {}
    try:
        amt = round(float(str(m.get("amount_foreign") or 0).replace(",", "")), 2)
    except ValueError:
        amt = str(m.get("amount_foreign"))
    return (str(m.get("currency") or "").strip().upper(), amt, str(m.get("proposed_date") or "")[:10])


def _need_data(items):
    """v2: never import from a file that could not be read (it once made a blank 'Filed' row)."""
    for client, remittee, data, _ in items:
        missing = [n for n, v in (("remitter name", client.get("name")), ("remitter PAN", client.get("pan")),
                                  ("remittee name", remittee.get("name")),
                                  ("amount", (data.get("remittance") or {}).get("amount_foreign"))) if not str(v or "").strip()]
        if missing:
            raise ValueError("Nothing was imported: this file has no " + ", ".join(missing) + ". It does not read as a "
                             "complete filed form; use the PDF or JSON downloaded from the portal.")


def seed_masters(db, items):
    """v4 (Russ, 20 Dec 2026): an earlier filing only seeds the client and remittee masters. No form record is
    stored, so only forms filed through the app reach Done. Known client (by PAN) / remittee (by name under that
    client) are left as they are. Each result keeps the filing's data so the next form can start from it."""
    _need_data(items)
    out = []
    for client, remittee, data, _ in items:
        for rec in (client, remittee):      # PDF text can break an e-mail across a line ("co.u k")
            if rec.get("email"):
                rec["email"] = re.sub(r"\s+", "", str(rec["email"]))
        c = db.client_by_pan(client.get("pan"))
        cid = c["id"] if c else db.save_client(client)
        r = db.find_remittee(cid, remittee.get("name"))
        rid = r["id"] if r else db.save_remittee(cid, remittee)
        out.append({"form_id": None, "client_id": cid, "remittee_id": rid, "data": data,
                    "client": client.get("name"), "remittee": remittee.get("name"),
                    "new_client": not c, "new_remittee": not r, "existing": bool(c and r)})
    return out


def import_records(db, items, status="Filed"):
    """items: list of (client, remittee, data, source). Returns a summary list. Stores form records: used by the
    tests' round trips only; the Import tab uses seed_masters."""
    out = []
    _need_data(items)
    for client, remittee, data, source in items:
        for rec in (client, remittee):      # v2: PDF text can break an e-mail across a line ("co.u k")
            if rec.get("email"):
                rec["email"] = re.sub(r"\s+", "", str(rec["email"]))
        c = db.client_by_pan(client.get("pan"))
        cid = c["id"] if c else db.save_client(client)
        r = db.find_remittee(cid, remittee.get("name"))
        rid = r["id"] if r else db.save_remittee(cid, remittee)
        key = _same_filing(data)
        twin = next((f for f in (db.forms(client_id=cid) if r else []) if f["remittee_id"] == rid
                     and _same_filing(f["data"]) == key), None)
        if twin:                                    # v2: the same filing dropped twice is not imported again
            out.append({"form_id": twin["id"], "client": client.get("name"), "remittee": remittee.get("name"),
                        "new_client": False, "new_remittee": False, "existing": True})
            continue
        fid = db.save_form(cid, rid, data, source=source, status=status)
        out.append({"form_id": fid, "client": client.get("name"), "remittee": remittee.get("name"),
                    "new_client": not c, "new_remittee": not r})
    return out


def load_json_file(path):
    with open(path, encoding="utf-8-sig") as fh:
        d = json.load(fh)
    rows = d if isinstance(d, list) else [d]
    return [(*from_portal_json(x), "import:json") for x in rows]


# ---------------- filed Form 146 PDF (portal download) ------------------------------------------
# Ordered labels as printed on the portal's filed-form PDF (Dec 2026 layout). Each value is the text
# between its label and the next label found.
_PDF_LABELS = [
    ("ack", r"Acknowledgement Number\s*-"), ("tax_year", r"Tax Year"),
    ("r_name", r"1\. Name"), ("r_address", r"2\. Address"), ("r_pan", r"3\. Permanent Account Number"),
    ("r_status", r"4\. Status"), ("r_res", r"5\. Residential Status"),
    ("r_tan", r"6\. Tax Deduction and Collection Account Number \( if available \)"),
    ("r_email", r"7\. Email id"), ("r_phone", r"8\. Contact number"), ("_h1", r"Particulars of the Remittee"),
    ("e_name", r"9\. Name"), ("e_pan", r"10\. Permanent Account Number, if available"),
    ("e_tin", r"11\. Tax Identification Number \(TIN\) in country of residence"),
    ("e_country", r"12\. Country/Region of residence"), ("e_address", r"13\. Complete address in country of residence"),
    ("e_ppob", r"14\. Principal place of business"), ("e_email", r"15\. Email ID"), ("e_phone", r"16\. Contact number"),
    ("_h2", r"Particulars of the Remittance"),
    ("m_country", r"17\. Country/Region to which remittance is made"), ("m_ccy", r"18\. Currency"),
    ("_19", r"19\. Amount to be remitted \(before deduction of tax at source\)"),
    ("m_fx", r"In foreign currency"), ("m_inr", r"In ₹"), ("_20", r"20\. Particulars of bank"),
    ("b_ifsc", r"\(a\)\. IFSC Code"), ("b_name", r"\(b\)\. Name"), ("b_branch", r"\(c\)\. Branch"),
    ("b_bsr", r"\(d\) BSR Code of the branch \(7 digit\)"), ("_21", r"21\. Particulars of authorized Dealer"),
    ("ad_same", r"\(a\)\. Is the bank and authorized dealer the same"), ("ad_name", r"\(b\)\. Name of the authorized dealer"),
    ("ad_itdrein", r"\(c\)\. ITDREIN"), ("m_date", r"22\. Proposed date of remittance"),
    ("m_nature", r"23\. Nature of remittance"), ("m_purpose", r"24\. Purpose code as per Reserve Bank of India"),
    ("m_sub", r"25\. Sub-code as per Reserve Bank of India"),
    ("m_gross", r"26\. Whether tax payable has been grossed up as per section 393\(10\)\s+of\s+the\s+Act"),
    ("_h27", r"Taxability under the provisions of Income-tax Act"),
    ("_27", r"a\) is remittance chargeable to tax in India"),
    ("t_reasons", r"b\) if no, give reasons"), ("_27c", r"\(c\) if yes"),
    ("t_section", r"\(i\)\s+section under which\s+remittance is chargeable to tax"),
    ("t_income", r"\(ii\)\s+amount of income chargeable to tax"), ("t_liab", r"\(iii\)\s+tax liability"),
    ("t_basis", r"\(iv\)\s+basis of determining taxable income and tax liability"),
    ("t_rate", r"\(v\)\s+rate of deduction of tax at source \(%\)"),
    ("d_claimed", r"28\.\s+If relief is claimed under DTAA"),
    ("d_trc", r"\(a\)\.\s+has Tax Residency Certificate is obtained from the remittee"),
    ("d_trcno", r"\(b\)\.\s+Tax Residency Certificate number"), ("d_dtaa", r"\(c\)\.\s+relevant DTAA"),
    ("d_article", r"\(d\)\.\s+article of DTAA"), ("d_nature", r"\(e\)\.\s+nature of payment as per DTAA"),
    ("d_income", r"\(f\)\.\s+taxable income as per DTAA"), ("d_liab", r"\(g\)\.\s+tax liability as per DTAA"),
    ("_29", r"Taxability under the Double Taxation Avoidance Agreement \(“DTAA”\)"),
    ("_A", r"A\) If the remittance is on account of royalties.*?please\s+indicate-"),
    ("A_tax", r"\(a\)\. is such remittance taxable in india as per DTAA"), ("A_art", r"\(i\) article of DTAA"),
    ("A_amt", r"\(ii\) amount taxable in India as per DTAA"),
    ("A_rate", r"\(iii\) rate of\s+deduction of tax at source as per DTAA \(%\)"),
    ("A_rsn", r"\(c\) if no, furnish brief reasons, specifying article of DTAA"),
    ("_B", r"B\) If remittance is on account of business income.*?establishment\),"),
    ("B_tax", r"\(a\) is such remittance taxable in India as per DTAA"), ("B_art", r"\(i\) article of DTAA"),
    ("B_amt", r"\(ii\) amount taxable in India as per DTAA"),
    ("B_rate", r"\(iii\) rate of deduction of tax at source as per DTAA \(%\)"),
    ("B_rsn", r"\(c\) if no, furnish brief reasons, specifying article of DTAA"),
    ("_C", r"C\) If remittance is on account of capital gains, please indicate: -"),
    ("C_tax", r"\(a\) is such remittance taxable in India as per DTAA"), ("C_art", r"\(i\) article of DTAA"),
    ("C_lt", r"\(ii\) long-term capital gains"), ("C_st", r"\(iii\) short-term capital gains"),
    ("C_rate", r"\(iv\) rate of deduction of tax at source as per DTAA \(%\)"),
    ("C_rsn", r"\(c\) if no, furnish brief reasons, specifying article of DTAA"),
    ("_D", r"D\. If remittance not covered by sub-items A, B and C"), ("D_nat", r"\(a\) nature of remittance"),
    ("D_tax", r"\(b\) is such remittance taxable in india as per DTAA"), ("D_art", r"\(i\) article of DTAA"),
    ("D_amt", r"\(ii\) amount taxable in India as per DTAA"),
    ("D_rate", r"\(iii\) rate of deduction of tax at source as per DTAA \(%\)"),
    ("D_rsn", r"\(c\) if no, furnish brief reasons, specifying article of DTAA"),
    ("_tds", r"Details of Tax Deducted at Source"),
    ("s_amt", r"30\. Amount of\s+Tax deducted at source"), ("s_basis", r"31\. Whether tax is deducted at source-"),
    ("s_rate", r"32\.\s+Rate at which tax is deducted"), ("_33", r"33\. Actual amount of remittance after Tax deduction at source"),
    ("s_fx", r"In foreign currency"), ("s_inr", r"In ₹"), ("s_date", r"34\. Date of deduction of tax at source, if any"),
    ("_ver", r"Verification"), ("_acc", r"Details of Accountant"), ("a_name", r"Name"),
    ("a_pan", r"Permanent Account Number"), ("a_mrn", r"Member Registration Number"),
    ("a_udin", r"Unique document\s+identification Number \(UDIN\)"), ("a_firm", r"Name of the proprietorship/firm"),
    ("a_frn", r"Firm Registration Number"), ("a_addr", r"Address"), ("a_place", r"Place"), ("a_date", r"Date"),
    ("_ip", r"IP Address"),
]


_YN_KEYS = {"m_gross", "ad_same", "d_trc", "A_tax", "B_tax", "C_tax", "D_tax"}


def parse_filed_pdf_text(text):
    import re
    text = re.sub(r"(?m)^\s*Preview\s*$", "", text)     # v2: page footer word, not part of any value
    vals, pos = {}, 0
    found = []
    for key, rx in _PDF_LABELS:
        m = re.compile(rx, re.S).search(text, pos)
        if not m:
            continue
        found.append((key, m.start(), m.end()))
        pos = m.end()
    for i, (key, s, e) in enumerate(found):
        end = found[i + 1][1] if i + 1 < len(found) else len(text)
        v = re.sub(r"\s+", " ", text[e:end]).strip()
        if v in ("-",):
            v = ""
        if v.split(" ", 1)[0] in ("Yes", "No") and key in _YN_KEYS:
            v = v.split(" ", 1)[0]
        if not key.startswith("_"):
            vals[key] = v
    return vals


def _amt(s):
    import re
    s = (s or "").replace("₹", "").replace(",", "").strip()
    return s if re.fullmatch(r"-?\d+(\.\d+)?", s) else ""


def _dt(s):
    import datetime as _d
    try:
        return _d.datetime.strptime((s or "").strip(), "%d-%b-%Y").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def from_pdf(path):
    from pypdf import PdfReader
    text = "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    if "Form No. 146" not in text:
        raise ValueError("not a filed Form 146")
    v = parse_filed_pdf_text(text)
    g = v.get
    client = {"name": g("r_name", ""), "address": g("r_address", ""), "pan": g("r_pan", ""), "status": g("r_status", ""),
              "residential_status": g("r_res", ""), "tan": g("r_tan", ""), "email": g("r_email", ""), "phone": g("r_phone", ""),
              "bank_ifsc": g("b_ifsc", ""), "bank_name": g("b_name", ""), "bank_branch": g("b_branch", ""),
              "bank_bsr": g("b_bsr", ""), "ad_same": g("ad_same", ""), "ad_name": g("ad_name", ""), "itdrein": g("ad_itdrein", "")}
    remittee = {"name": g("e_name", ""), "pan": g("e_pan", ""), "tin": g("e_tin", ""), "country": g("e_country", ""),
                "address": g("e_address", ""), "principal_place_of_business": g("e_ppob", ""), "email": g("e_email", ""),
                "phone": g("e_phone", ""), "trc_no": g("d_trcno", ""), "dtaa": g("d_dtaa", "")}
    ack = g("ack", "").split()[0] if g("ack") else ""
    data = model.merge_defaults({
        "remittance": {"country": g("m_country", ""), "currency": g("m_ccy", ""), "amount_foreign": _amt(g("m_fx")),
                       "amount_inr": _amt(g("m_inr")),
                       "bank": {"ifsc": g("b_ifsc", ""), "name": g("b_name", ""), "branch": g("b_branch", ""), "bsr": g("b_bsr", "")},
                       "authorised_dealer": {"same_as_bank": g("ad_same", ""), "name": g("ad_name", ""), "itdrein": g("ad_itdrein", "")},
                       "proposed_date": _dt(g("m_date")), "nature": g("m_nature", ""), "purpose_code": g("m_purpose", ""),
                       "sub_code": g("m_sub", ""), "grossed_up": g("m_gross", "")},
        "taxability_act": {"chargeable": "Yes" if g("t_section") else "No", "reasons": g("t_reasons", ""),
                           "section": g("t_section", ""), "taxable_income": _amt(g("t_income")),
                           "tax_liability": _amt(g("t_liab")), "basis": g("t_basis", ""), "rate": g("t_rate", "")},
        "dtaa_relief": {"claimed": g("d_claimed", ""), "trc_obtained": g("d_trc", ""), "trc_number": g("d_trcno", ""),
                        "dtaa": g("d_dtaa", ""), "article": g("d_article", ""), "nature": g("d_nature", ""),
                        "taxable_income": _amt(g("d_income")), "tax_liability": _amt(g("d_liab"))},
        "dtaa": {h: {"taxable": g(f"{h}_tax", ""), "article": g(f"{h}_art", ""), "amount": _amt(g(f"{h}_amt")),
                     "rate": g(f"{h}_rate", ""), "reasons": g(f"{h}_rsn", "")} for h in "ABD"},
        "tds": {"amount": _amt(g("s_amt")), "deducted_per_act": "Yes" if "Act" in g("s_basis", "") else "No",
                "rate": g("s_rate", ""), "net_foreign": _amt(g("s_fx")), "net_inr": _amt(g("s_inr")), "date": _dt(g("s_date"))},
        "udin": g("a_udin", "") if g("a_udin", "") not in ("Not Updated",) else "", "cert_date": _dt(g("a_date")),
    })
    data["dtaa"]["C"].update({"taxable": g("C_tax", ""), "article": g("C_art", ""), "rate": g("C_rate", ""),
                              "reasons": g("C_rsn", "")})
    data["dtaa"]["D"]["nature"] = g("D_nat", "")
    data["ack_no"] = ack
    return client, remittee, data


# ---------------- v2: filed Form 145 (Part C) PDF ------------------------------------------------
# The filed 145 repeats every Form 146 item (renumbered 26 to 43) plus the 146 ack, the UDIN and the
# client's signatory. Only the accountant's place is missing, and that comes from Settings anyway.
_PDF145_LABELS = [
    ("ack", r"Acknowledgement Number\s*-"), ("tax_year", r"Tax Year"),
    ("r_name", r"1\. Name"), ("r_address", r"2\. Address"), ("r_pan", r"3\. Permanent Account Number"),
    ("r_status", r"4\. Status"), ("r_res", r"5\. Residential status"),
    ("r_tan", r"6\. Tax Deduction and Collection Account Number \(if available\)"),
    ("r_email", r"7\. Email Id"), ("r_phone", r"8\. Contact Number"), ("_h1", r"Particulars of the Remittee"),
    ("e_name", r"9\. Name"), ("e_pan", r"10\. Permanent Account Number, if available"),
    ("e_tin", r"11\. Tax Identification Number \(TIN\) in country of residence"),
    ("e_country", r"12\. Country/Region of residence"), ("e_address", r"13\. Complete address in the country of residence"),
    ("e_ppob", r"14\. Princ\w* *(?:place of business)?"), ("e_email", r"15\. Email id"), ("e_phone", r"16\. Contact number"),
    ("_acc", r"Details of Accountant"), ("a_name", r"17\. Name"), ("a_pan", r"18\. Permanent Account Number"),
    ("a_addr", r"19\. Address"), ("a_mrn", r"20\. Member Registration Number"), ("a_date", r"21\. Date of certificate"),
    ("a_udin", r"22\. Unique Document Identification Number \(UDIN\)"),
    ("ack146", r"23\. Form 146 Acknowledgement Receipt Number"), ("a_firm", r"24\. Name of the proprietorship/firm"),
    ("a_frn", r"25\. Firm Registration Number\s*\(FRN\)"), ("_h2", r"Particulars of the Remittance"),
    ("m_country", r"26\. Country/Region of residence"), ("m_ccy", r"27\. Currency"),
    ("_28", r"28\. Amount to be remitted \(before deduction of tax at source\)"),
    ("m_fx", r"a\. In foreign currency"), ("m_inr", r"b\. In Indian \(₹\)"), ("_29", r"29\. Particulars of Bank"),
    ("b_ifsc", r"a\. IFSC Code"), ("b_name", r"b\. Name of Bank"), ("b_branch", r"c\. Branch of the bank"),
    ("b_bsr", r"d\. BSR Code of the bank branch \(7 digit\)"), ("_30", r"30\. Particulars of authorized dealer"),
    ("ad_same", r"a\. Is the bank and authorized dealer the same"), ("ad_name", r"\(b\) Name of the Authorized Dealer"),
    ("ad_itdrein", r"c\. ITDREIN"), ("m_date", r"31\. Proposed date of remittance"),
    ("m_nature", r"32\. Nature of remittance as per agreement/document"),
    ("m_purpose", r"33\. Purpose code as per Reserve Bank of India"), ("m_sub", r"34\. Sub-code as per Reserve Bank of India"),
    ("m_gross", r"35\. Whether tax payable has been grossed up as per section 393\(10\)\s+of\s+the\s+Act"),
    ("_36", r"36\. Taxability under the provisions of the Act"),
    ("_36a", r"a\. is remittance chargeable to tax in India"), ("t_reasons", r"b\. if no, give reasons"),
    ("_36c", r"c\. If yes,"), ("t_section", r"i\. section under which remittance is chargeable to tax"),
    ("t_income", r"ii\. amount of income chargeable to tax"), ("t_liab", r"iii\. Tax liability"),
    ("t_basis", r"iv\. Basis of determining taxable income and tax liability"),
    ("t_rate", r"v\. rate of deduction of tax at source \(%\)"),
    ("d_claimed", r"37\. If relief is claimed under DTAA"),
    ("d_trc", r"a\. has Tax Residency Certificate is obtained from the remittee"),
    ("d_trcno", r"b\. if yes, Tax Residency Certificate number"), ("d_dtaa", r"c\. relevant DTAA"),
    ("d_article", r"d\. article of DTAA"), ("d_nature", r"e\. nature of payment as per DTAA"),
    ("d_income", r"f\. taxable income as per DTAA"), ("d_liab", r"g\. tax liability as per DTAA"),
    ("_38", r"38\. Taxability under the Double Taxation Avoidance Agreement"),
    ("_A", r"38\(A\)\. If the remittance is on account of royalties.*?please indicate: -"),
    ("A_tax", r"38\(A\)\(a\)\. is such remittance taxable in India as per DTAA"), ("_Ab", r"38\(A\)\(b\)\. If yes,"),
    ("A_art", r"i\. article of DTAA"), ("A_amt", r"ii\. amount taxable in India as per DTAA"),
    ("A_rate", r"iii\. rate of deduction of tax at source as per DTAA \(%\)"),
    ("A_rsn", r"38\(A\)\(c\)\. if no, furnish brief reasons, specifying article of DTAA"),
    ("_B", r"38\(B\)\. If remittance is on account of business income.*?indicate-"),
    ("B_tax", r"38\(B\)\(a\)\. is such remittance taxable in India as per DTAA"), ("_Bb", r"38\(B\)\(b\)\. If yes"),
    ("B_art", r"i\. article of DTAA"), ("B_amt", r"ii\. amount taxable in India as per DTAA"),
    ("B_rate", r"iii\. rate of deduction of tax at source as per DTAA \(%\)"),
    ("B_rsn", r"38\(B\)\(c\)\. if no, furnish brief reasons, specifying article of DTAA"),
    ("_C", r"38\(C\)\. If remittance is on account of capital gains, please indicate: -"),
    ("C_tax", r"38\(C\)\(a\)\. is such remittance taxable in India as per DTAA"), ("_Cb", r"38\(C\)\(b\)\. If yes,"),
    ("C_art", r"i\. article of DTAA"), ("C_lt", r"ii\. long-term capital gain"), ("C_st", r"iii\. short-term capital gains"),
    ("C_rate", r"iv\. rate of deduction of tax at source as per DTAA \(%\)"),
    ("C_rsn", r"38\(C\)\(c\)\. if no, furnish brief reasons, specifying article of DTAA"),
    ("_D", r"38\(D\)\. If remittance not covered by sub-items A, B and C"),
    ("D_nat", r"38\(D\)\(a\)\. nature of remittance"),
    ("D_tax", r"38\(D\)\(b\)\. is such remittance taxable in India as per DTAA"), ("_Dc", r"38\(D\)\(c\)\. If yes,"),
    ("D_art", r"i\. article of DTAA"), ("D_amt", r"ii\. amount taxable in India as per DTAA"),
    ("D_rate", r"iii\. rate of deduction of tax at source as per DTAA \(%\)"),
    ("D_rsn", r"38\(D\)\(d\)\. if no, furnish brief reasons, specifying article of DTAA"),
    ("_tds", r"Details of Tax deducted at source"),
    ("s_amt", r"39\. Amount of tax deducted at source"), ("s_basis", r"40\. Whether tax is deducted at source-"),
    ("s_rate", r"41\. Rate at which tax is deducted"), ("_42", r"42\. Actual amount of remittance after Tax deduction at source"),
    ("s_fx", r"In foreign currency"), ("s_inr", r"In ₹"), ("s_date", r"43\. Date of deduction of tax at source, if any"),
    ("_decl", r"Declaration"), ("sig_name", r"I,"), ("_sig1", r"\(name of the person responsible for paying to non-\s*resident\), having Permanent Account Number"),
    ("sig_pan", r""), ("_sig2", r"in the capacity of"), ("sig_cap", r""), ("_sig3", r"declare that"),
]


def parse_filed_145_text(text):
    import re
    text = re.sub(r"(?m)^\s*Preview\s*$", "", text)     # v2: page footer word, not part of any value
    vals, pos, found = {}, 0, []
    for key, rx in _PDF145_LABELS:
        if not rx:
            continue
        m = re.compile(rx, re.S).search(text, pos)
        if not m:
            continue
        found.append((key, m.start(), m.end()))
        pos = m.end()
    for i, (key, s, e) in enumerate(found):
        end = found[i + 1][1] if i + 1 < len(found) else len(text)
        v = re.sub(r"\s+", " ", text[e:end]).strip()
        if v == "-":
            v = ""
        if key.startswith("_sig1"):
            vals["sig_pan"] = v.split()[0] if v else ""
        elif key.startswith("_sig2"):
            vals["sig_cap"] = v
        elif not key.startswith("_"):
            if key in _YN_KEYS | {"d_claimed", "m_gross", "A_tax", "B_tax", "C_tax", "D_tax"} and v.split(" ", 1)[0] in ("Yes", "No"):
                v = v.split(" ", 1)[0]
            vals[key] = v
    # numbers split across lines (e.g. "24-\nMar-202\n6") come back with spaces: close them up
    for k in ("m_date", "s_date", "a_date"):
        if vals.get(k):
            vals[k] = vals[k].replace(" ", "")
    for k in ("t_section", "d_dtaa", "d_article", "A_art", "B_art", "C_art", "D_art"):
        if vals.get(k):
            vals[k] = re.sub(r"\s+", " ", vals[k])
    return vals


def from_145_pdf_text(text):
    """(client, remittee, data, extra) from the text of a filed Form 145 Part C."""
    v = parse_filed_145_text(text)
    g = v.get
    client = {"name": g("r_name", ""), "address": g("r_address", ""), "pan": g("r_pan", ""), "status": g("r_status", ""),
              "residential_status": g("r_res", ""), "tan": g("r_tan", ""), "email": g("r_email", ""), "phone": g("r_phone", ""),
              "bank_ifsc": g("b_ifsc", ""), "bank_name": g("b_name", ""), "bank_branch": g("b_branch", ""),
              "bank_bsr": g("b_bsr", ""), "ad_same": g("ad_same", ""), "ad_name": g("ad_name", ""), "itdrein": g("ad_itdrein", ""),
              "signatory_name": g("sig_name", ""), "signatory_pan": g("sig_pan", ""), "signatory_capacity": g("sig_cap", "")}
    remittee = {"name": g("e_name", ""), "pan": g("e_pan", ""), "tin": g("e_tin", ""), "country": g("e_country", ""),
                "address": g("e_address", ""), "principal_place_of_business": g("e_ppob", ""), "email": g("e_email", ""),
                "phone": g("e_phone", ""), "trc_no": g("d_trcno", ""), "dtaa": g("d_dtaa", "")}
    basis = g("s_basis", "")
    data = model.merge_defaults({
        "remittance": {"country": g("m_country", ""), "currency": g("m_ccy", ""), "amount_foreign": _amt(g("m_fx")),
                       "amount_inr": _amt(g("m_inr")),
                       "bank": {"ifsc": g("b_ifsc", ""), "name": g("b_name", ""), "branch": g("b_branch", ""), "bsr": g("b_bsr", "")},
                       "authorised_dealer": {"same_as_bank": g("ad_same", ""), "name": g("ad_name", ""), "itdrein": g("ad_itdrein", "")},
                       "proposed_date": _dt(g("m_date")), "nature": g("m_nature", ""), "purpose_code": g("m_purpose", ""),
                       "sub_code": g("m_sub", ""), "grossed_up": g("m_gross", "")},
        "taxability_act": {"chargeable": "Yes" if g("t_section") else "No", "reasons": g("t_reasons", ""),
                           "section": g("t_section", ""), "taxable_income": _amt(g("t_income")),
                           "tax_liability": _amt(g("t_liab")), "basis": g("t_basis", ""), "rate": g("t_rate", "")},
        "dtaa_relief": {"claimed": g("d_claimed", ""), "trc_obtained": g("d_trc", ""), "trc_number": g("d_trcno", ""),
                        "dtaa": g("d_dtaa", ""), "article": g("d_article", ""), "nature": g("d_nature", ""),
                        "taxable_income": _amt(g("d_income")), "tax_liability": _amt(g("d_liab"))},
        "dtaa": {h: {"taxable": g(f"{h}_tax", ""), "article": g(f"{h}_art", ""), "amount": _amt(g(f"{h}_amt")),
                     "rate": g(f"{h}_rate", ""), "reasons": g(f"{h}_rsn", "")} for h in "ABD"},
        "tds": {"amount": _amt(g("s_amt")), "deducted_per_act": "No" if "DTAA" in basis.upper() else ("Yes" if basis else ""),
                "rate": g("s_rate", ""), "net_foreign": _amt(g("s_fx")), "net_inr": _amt(g("s_inr")), "date": _dt(g("s_date"))},
        "udin": g("a_udin", ""), "cert_date": _dt(g("a_date")),
    })
    data["dtaa"]["C"].update({"taxable": g("C_tax", ""), "article": g("C_art", ""), "rate": g("C_rate", ""),
                              "reasons": g("C_rsn", "")})
    data["dtaa"]["D"]["nature"] = g("D_nat", "")
    ack145 = (g("ack", "") or "").split()[0] if g("ack") else ""
    extra = {"form145_ack": ack145, "ack146": (g("ack146", "") or "").split()[0] if g("ack146") else "",
             "udin": g("a_udin", ""), "ca_name": g("a_name", ""), "ca_frn": g("a_frn", "")}
    return client, remittee, data, extra


def _pdf_all_text(path):
    from pypdf import PdfReader
    return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)


def from_145_pdf(path):
    text = _pdf_all_text(path)
    if detect_text(text) != "145":
        raise ValueError("not a filed Form 145")
    return from_145_pdf_text(text)


# ---------------- v2: what kind of file is this? -------------------------------------------------
KIND_LABELS = {"146": "filed Form 146 (PDF)", "145": "filed Form 145 (PDF)", "146 ARN": "Form 146 acknowledgement receipt",
               "145 ARN": "Form 145 acknowledgement receipt", "UDIN": "UDIN page", "146 JSON": "Form 146 JSON",
               "145 JSON": "Form 145 JSON", None: "file of an unknown kind"}


def detect_text(text):
    from . import sorter
    return sorter.kind_of(text)


def detect(path):
    """Kind of a dropped file: '146', '145', '146 ARN', '145 ARN', 'UDIN', '146 JSON', '145 JSON' or None."""
    low = path.lower()
    if low.endswith(".json"):
        try:
            with open(path, encoding="utf-8-sig") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        row = d[0] if isinstance(d, list) and d else d
        if not isinstance(row, dict):
            return None
        keys = " ".join(row.keys())
        if "form19bf8" in keys:
            return "146 JSON"
        if "15ca" in keys.lower() or "form145" in keys.lower() or "f145" in keys.lower():
            return "145 JSON"
        return None
    if low.endswith(".pdf"):
        try:
            return detect_text(_pdf_all_text(path))
        except Exception:  # noqa: BLE001 - unreadable PDF
            return None
    return None


SEEDABLE = {"146", "145", "146 JSON"}


def seed_from_file(db, path, status="Filed"):
    """Create or update the masters (and an earlier-filing form) from one filed 146 / 145 PDF or a 146 JSON.
    Returns (kind, list of result dicts). Raises ValueError with a plain message for anything else."""
    kind = detect(path)
    if kind not in SEEDABLE:
        if kind == "145 JSON":
            raise ValueError("This is a Form 145 JSON. Masters are seeded from a filed 145 or 146 PDF, or a 146 JSON.")
        raise ValueError(f"This is a {KIND_LABELS.get(kind, 'file of an unknown kind')}, not a filed Form 145 or 146. "
                         "Drop it under Filing instead." if kind else
                         "This is not a filed Form 145 or 146 (PDF) or a Form 146 JSON.")
    if kind == "146 JSON":
        return kind, seed_masters(db, load_json_file(path))
    if kind == "146":
        client, remittee, data = from_pdf(path)
        data.pop("ack_no", "")
        return kind, seed_masters(db, [(client, remittee, data, "import:pdf")])
    # 145: fills the 146 too. If the 146 is already in the app (by its ack), only the 145 ack is added.
    client, remittee, data, extra = from_145_pdf(path)
    existing = db.form_by_ack(extra["ack146"]) if extra["ack146"] else None
    if existing:
        if db.is_ca():
            db.record_filing(existing["id"], form145_ack=extra["form145_ack"] or None)
        c = db.client(existing["client_id"])
        if c and not c.get("signatory_name") and client.get("signatory_name"):
            db.save_client({k: client[k] for k in ("signatory_name", "signatory_pan", "signatory_capacity")}, c["id"])
        return kind, [{"form_id": existing["id"], "client_id": existing["client_id"],
                       "remittee_id": existing["remittee_id"], "data": existing["data"], "client": client.get("name"),
                       "remittee": remittee.get("name"), "new_client": False, "new_remittee": False, "existing": True}]
    res = seed_masters(db, [(client, remittee, data, "import:145pdf")])
    c = db.client(res[0]["client_id"])
    if c and not c.get("signatory_name") and client.get("signatory_name"):
        db.save_client({k: client[k] for k in ("signatory_name", "signatory_pan", "signatory_capacity")}, c["id"])
    return kind, res
