"""
jsongen.py - write the JSON that the Income Tax Department's Form 145/146 offline utility (v1.1, Apr 2026)
produces for Form 146, so it can be imported into the utility or uploaded on the portal.

Format, as found inside the utility (form "T146", model TyForm19BF8, schema version 1):
  * one flat JSON object of field name -> value, empty values left out (the utility's removeEmpty());
  * dates as yyyy-MM-dd; list fields carry the list CODE (e.g. purpose code 10, nature of remittance 31);
  * country, purpose code and AD-name codes are numbers; amounts are numbers;
  * file name  <login id>_146_<tax year>_<timestamp>.json
Field rules and code lists are in portal_fields.json (extracted from the utility).

Items 1 to 8 (remitter) are normally pre-filled by the portal from the client's profile; they are written
anyway so the file is complete when imported in the utility.
"""
import datetime as _dt
import json
import os
import re

PORTAL_SCHEMA_READY = True
FORM_CODE = "146"

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "portal_fields.json"), encoding="utf-8") as _fh:
    FIELDS = json.load(_fh)


def values(field):
    """[(code, label)] for a list field, e.g. values('form19bf8RemittanceName')."""
    return [tuple(v) for v in FIELDS[field].get("values", [])]


def labels(field):
    return [lab for _, lab in values(field)]


def code_for(field, value):
    """Accept a code or a label (case-insensitive); return the code, or None if not in the list."""
    if value in (None, ""):
        return None
    v = str(value).strip()
    for code, lab in values(field):
        if v == code or v.lower() == lab.lower():
            return code
    head = re.split(r"\s+-\s+", v, maxsplit=1)[0]     # "10 - Other Business Services"
    for code, lab in values(field):
        if head == code:
            return code
    v = ALIASES.get(v.lower(), v)
    hits = [code for code, lab in values(field) if lab.lower().startswith(v.lower())]
    return hits[0] if len(hits) == 1 else None


ALIASES = {"uk": "United Kingdom", "u.k.": "United Kingdom", "usa": "United States Of America",
           "us": "United States Of America", "u.s.a.": "United States Of America", "united states": "United States Of America",
           "uae": "United Arab Emirates", "fts": "Fees for Technical Services", "fees for technical services": "Fees for Technical Services"}


def _yn(v):
    s = str(v or "").strip().lower()
    return "Y" if s in ("yes", "y", "true") else "N" if s in ("no", "n", "false") else None


def _num(v):
    if v in (None, ""):
        return None
    try:
        n = float(str(v).replace(",", ""))
    except ValueError:
        return None
    return int(n) if n == int(n) else round(n, 2)


def _date(v):
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y"):
        try:
            return _dt.datetime.strptime(str(v).strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


RES_STATUS = {"resident": "RES", "res": "RES", "non-resident": "NRI", "non resident": "NRI", "nri": "NRI",
              "nor": "NOR", "resident but not ordinarily resident": "NOR"}


def to_portal(record, tax_year="2026-27"):
    """Map the app's Form 146 record to the utility's flat JSON. Returns (data, problems)."""
    R, E = record["remitter"], record["remittee"]
    M, T = record["remittance"], record["taxability_act"]
    D, X, S, A = record["dtaa_relief"], record["dtaa"], record["tds"], record["accountant"]
    out, problems = {}, []

    def put(field, value, kind="text"):
        if kind == "yn":
            value = _yn(value)
        elif kind == "num":
            value = _num(value)
        elif kind == "date":
            value = _date(value)
        elif kind == "list":
            raw = value
            value = code_for(field, value)
            if raw not in (None, "") and value is None:
                problems.append(f"{field}: '{raw}' is not in the portal list")
            if value is not None and FIELDS[field].get("type") == 1:
                value = int(value)
        elif value is not None:
            value = str(value).strip()
        if value in (None, ""):
            return
        ml = FIELDS.get(field, {}).get("maxLength")
        if isinstance(value, str) and isinstance(ml, int) and len(value) > ml:
            problems.append(f"{field}: longer than {ml} characters")
        out[field] = value

    put("formVersion", "1")
    put("schemaVersion", "1")
    put("form19bf8TaxYear", tax_year)
    # 1-8 remitter
    put("form19bf8RemitterName", R.get("name"))
    put("form19bf8Address", R.get("address"))
    put("form19bf8PAN", (R.get("pan") or "").upper())
    put("form19bf8TAN", (R.get("tan") or "").upper())
    put("form19bf8Status", R.get("status"))
    put("form19bf8ResStatus", RES_STATUS.get(str(R.get("residential_status", "")).strip().lower()))
    put("form19bf8Email", R.get("email"))
    put("form19bf8CountryCode1", "91")
    put("form19bf8MobileNumber", re.sub(r"\D", "", str(R.get("phone") or ""))[-10:] or None)
    # 9-16 remittee
    put("form19bf8RemiteeName", E.get("name"))
    put("form19bf8RemiteePAN", (E.get("pan") or "").upper())
    put("form19bf8RemiteeTIN", E.get("tin"))
    put("form19bf8RemiteeCountry", E.get("country"), "list")
    put("form19bf8RemiteeFullAddr", E.get("address"))
    put("form19bf8BusinPlace", E.get("principal_place_of_business"))
    put("form19bf8RemiteeEmail", E.get("email"))
    put("form19bf8RemiteeMob", E.get("phone"))
    # 17-26 remittance
    put("form19bf8RemittaceCntry", M.get("country"), "list")
    put("form19bf8Currency", M.get("currency"), "list")
    put("form19bf8AmtPayableFore", M.get("amount_foreign"), "num")
    put("form19bf8AmtPayableInd", M.get("amount_inr"), "num")
    b = M.get("bank", {}) or {}
    put("form19bf8IFSCcode", (b.get("ifsc") or "").upper())
    put("form19bf8NameBank", b.get("name"))
    put("form19bf8Branch", b.get("branch"))
    put("form19bf8BSRcode", b.get("bsr"))
    ad = M.get("authorised_dealer", {}) or {}
    put("form19bf8Dealer", ad.get("same_as_bank"), "yn")
    if _yn(ad.get("same_as_bank")) == "N":
        put("form19bf8NameDealer", ad.get("name"), "list")
    put("form19bf8Itdrein", ad.get("itdrein"))
    put("form19bf8ProposedDate", M.get("proposed_date"), "date")
    nat = code_for("form19bf8RemittanceName", M.get("nature"))
    if nat is None and M.get("nature"):
        other = code_for("form19bf8RemittanceName", "Other Income / Other")
        if other:
            put("form19bf8RemittanceName", other)
            put("form19bf8remittanceNatureOthTxt", M.get("nature"))
        else:
            problems.append(f"form19bf8RemittanceName: '{M.get('nature')}' is not in the portal list")
    else:
        put("form19bf8RemittanceName", nat)
    put("form19bf8Purposecode", M.get("purpose_code"), "list")
    # 19-12-2026: the portal refused "S0803 - Data base, ..." (fieldName form19bf8Subcode); it takes the code only
    sc = str(M.get("sub_code") or "").strip()
    m_sc = re.match(r"(S\d{4})\b", sc, re.I)
    put("form19bf8Subcode", m_sc.group(1).upper() if m_sc else sc)
    put("form19bf8GrossedTax", M.get("grossed_up"), "yn")
    # 27 taxability under the Act
    put("form19bf8RemittanceTax", T.get("chargeable"), "yn")
    put("form19bf8Reasons", T.get("reasons"))
    put("form19bf8Taxable", T.get("section"))
    put("form19bf8TaxableInc", T.get("taxable_income"), "num")
    put("form19bf8TaxLiability", T.get("tax_liability"), "num")
    put("form19bf8Taxdetermine", T.get("basis"))
    put("form19bf8Ratededctax", T.get("rate"))
    # 28 DTAA relief
    put("form19bf8ReliefClaimed", D.get("claimed"), "yn")
    put("form19bf8TaxResidency", D.get("trc_obtained"), "yn")
    put("form19bf8TaxResidNum", D.get("trc_number"))
    put("form19bf8Relevant", D.get("dtaa"))
    put("form19bf8Article", D.get("article"))
    put("form19bf8NaturePayment", D.get("nature"))
    put("form19bf8TaxbleIncome", D.get("taxable_income"), "num")
    put("form19bf8TaxbleLiablity", D.get("tax_liability"), "num")
    # 29 A-D
    a, bb, c, d = X.get("A", {}), X.get("B", {}), X.get("C", {}), X.get("D", {})
    put("form19bf8RemitanceAcc", a.get("taxable"), "yn")
    put("form19bf8ArticleDTAA", a.get("article"))
    put("form19bf8AmtTaxInd", a.get("amount"), "num")
    put("form19bf8RateDTAA", a.get("rate"), "num")
    put("form19bf8CertAdd", a.get("reasons"))
    put("form19bf8RemittanceDrp", bb.get("taxable"), "yn")
    put("form19bf8DedTax", bb.get("article"))
    put("form19bf8AmtPay", bb.get("amount"), "num")
    put("form19bf8SubItems", bb.get("rate"))
    put("form19bf8ArticleReasons", bb.get("reasons"))
    put("form19bf8CaptialGains", c.get("taxable"), "yn")
    put("form19bf8articleDt", c.get("article"))
    put("form19bf8LongTerm", c.get("rate"))
    put("form19bf8Basis", c.get("reasons"))
    if _yn(c.get("taxable")) == "Y":
        problems.append("29C capital gains tables (long-term / short-term rows) are not generated yet: "
                        "complete them in the utility or on the portal.")
    put("form19bf8NatureRemittance", d.get("nature"))
    put("form19bf8TaxableIncDTAA", d.get("taxable"), "yn")
    put("form19bf8FurnishReasons", d.get("article"))
    put("form19bf8ShortTerm", d.get("amount"), "num")
    put("form19bf8AmountTDS", d.get("rate"), "num")
    put("form19bf8Taxdetermine1", d.get("reasons"))
    # 30-34 TDS
    put("form19bf8AmtPayableFore1", S.get("amount"), "num")
    put("form19bf8RateTDS", {"Y": "1", "N": "2"}.get(_yn(S.get("deducted_per_act"))))
    put("form19bf8OthersTDS", S.get("rate"), "num")
    put("form19bf8CurrencyTDS", M.get("currency"), "list")
    put("form19bf8TDSforeign", S.get("net_foreign"), "num")
    put("form19bf8TDSIndian", S.get("net_inr"), "num")
    put("form19bf8DateAmtTDS", S.get("date"), "date")
    # Verification
    put("form19bf8CertName", "I")
    put("form19bf8CertSalutation", "Mr." if R.get("status") == "Individual" else "M/s.")
    put("form19bf8CerfVerSalutation", "M/s.")
    put("form19bf8RemiteeName1", R.get("name"))      # "...examined ... <remitter> (Remitters)"
    put("form19bf8Subcode2", E.get("name"))          # "... and <remittee> (Beneficiary)"
    put("form19bf8NameAcc", A.get("name"))
    put("form19bf8CAMemberNo", A.get("mrn"))
    put("form19f8Namefirm", A.get("firm"))
    put("form19bf8FirmRegNo", A.get("frn"))
    put("form19bf8CertAddress", ca_full_address(A))
    put("form19bf8CertPlace", A.get("place"))
    put("form19bf8CertDate", A.get("date"), "date")
    put("form19bf8BSCcodeTDS", (A.get("udin") or "").upper())   # the utility stores the UDIN here
    return _portal_extras(out, record, problems), problems


def local_ip():
    """An IPv4 address of this PC, for form19bf8CertIPAddress (the utility fills it the same way)."""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))      # no packet is sent; this only picks the local interface
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        ip = ""
    if not re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}", ip or "") or ip.startswith("0."):
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "127.0.0.1"
    return ip


def ca_full_address(A):
    """The CA address the way the portal writes it from its boxes:
    'line1, line2, locality, post office, district, state, India - PIN'. Falls back to the one-line address."""
    if A.get("addr_line1") and A.get("pin"):
        first = ", ".join(x for x in (A.get("addr_line1"), A.get("addr_line2")) if str(x or "").strip())
        rest = [A.get(k) or "" for k in ("locality", "post_office", "district", "state")]
        return f"{first}, {', '.join(rest)}, India - {str(A.get('pin')).strip()}"
    return str(A.get("address") or "").strip()


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def ca_address_block(A, problems):
    """tyForm19BF8AddressP3: the CA's address as the portal's boxes (section 7). Without it the portal
    refuses the submission with 'wrongAddressDetails'; with names instead of codes, 'invalidPostOffice'."""
    blk = {"country": 91, "addrLine1": str(A.get("addr_line1") or "").strip(),
           "addrLine2": str(A.get("addr_line2") or "").strip(), "pincode": _int(A.get("pin"))}
    for key, fld in (("postOffice", "post_office_cd"), ("locality", "locality_cd"), ("district", "district_cd"),
                     ("state", "state_cd")):
        blk[key] = _int(A.get(fld))
    missing = [k for k, v in blk.items() if v in (None, "") and k != "addrLine2"]
    if missing:
        problems.append("CA address boxes are incomplete in Settings (" + ", ".join(missing) + "). Enter the flat/"
                        "building and PIN, then press 'Look up PIN' (or type the codes): the portal refuses the "
                        "submission with 'wrongAddressDetails' or 'invalidPostOffice' otherwise.")
    if not blk["addrLine2"]:
        blk.pop("addrLine2")
    return {k: v for k, v in blk.items() if v not in (None, "")}


def remittee_address_block(E, country_code, problems):
    """tyForm19BF8AddressP2: the remittee's address as the portal's boxes (section 2). The app keeps the
    address as the portal's full line: 'line1, line2, locality, post office, district, Foreign, Country - ZIP'."""
    addr = str(E.get("address") or "").strip()
    if country_code is not None and str(country_code) == "91":
        problems.append("Remittee address in India: enter it in the utility or on the portal (the app writes "
                        "foreign addresses only).")
        return None
    parts = [p.strip() for p in addr.split(",") if p.strip()]
    m = re.match(r"(.+?)\s+-\s*(\S+)\s*$", parts[-1]) if parts else None
    if len(parts) < 6 or not m:
        problems.append("Remittee address must be in the portal's order, comma-separated: 'Flat/Building, Road, "
                        "Area/Locality, Post office, District, Foreign, Country - ZIP' (repeat a word where a box "
                        "has nothing, as on the portal).")
        return None
    lines = parts[:-5]
    blk = {"country": _int(country_code) if _int(country_code) is not None else country_code,
           "addrLine1": lines[0], "addrLine2": ", ".join(lines[1:]), "zipcode": m.group(2),
           "foreignPostOffice": parts[-4], "foreignLocality": parts[-5], "foreignDistrict": parts[-3],
           "foreignState": "Foreign"}
    if not blk["addrLine2"]:
        blk.pop("addrLine2")
    return blk


def _portal_extras(out, record, problems, ip=None):
    """Fields the official utility writes behind the scenes. Without them the portal refused the file
    ('T146 form requires CA user role', then 'Mandatory fields are missing'). With them it was accepted on
    19-12-2026 (see '19122026 What the portal needed - JSON fixes for v2.md')."""
    A, R = record["accountant"], record["remitter"]
    head = {k: out.pop(k) for k in ("formVersion", "schemaVersion") if k in out}
    names = str(A.get("name") or "").split()
    user = {"userId": (A.get("portal_login") or "").strip().upper(),
            "userFirstName": names[0] if names else "",
            "userMidName": " ".join(names[1:-1]) if len(names) > 2 else "",
            "userLastName": names[-1] if len(names) > 1 else "",
            "userRoleCd": "CA",
            "userPan": (A.get("pan") or "").strip().upper(),
            "loginUserAddress": ca_full_address(A)[:478]}
    if not user["userId"]:
        problems.append("CA e-filing login id (ARCA...) is missing in Settings: the portal needs it.")
    # 19-12-2026: the portal wants both addresses as their boxes (child blocks) and the CA's full address in
    # form19bf8RemittanceAddr. A form built this way was accepted and filed on 19-12-2026.
    full = ca_full_address(A)
    if full:
        out["form19bf8RemittanceAddr"] = full[:400]
    p2 = remittee_address_block(record["remittee"], out.get("form19bf8RemiteeCountry"), problems)
    p3 = ca_address_block(A, problems)
    res = dict(head)
    res.update({k: v for k, v in user.items() if v})
    if (R.get("pan") or "").strip():
        res["entityNumber"] = R["pan"].strip().upper()
    res.update(out)
    if res.get("form19bf8NameBank"):
        res["form19bf8Subcode1"] = res["form19bf8NameBank"]
    res["form19bf8CertIPAddress"] = ip or local_ip()
    for n in range(1, 8):          # every section of the form marked as saved
        res[f"panel{n}flag"], res[f"panel{n}Fl"], res[f"panel{n}Save"] = False, True, True
    if p2:
        res["tyForm19BF8AddressP2"] = p2
    if p3:
        res["tyForm19BF8AddressP3"] = p3
    return res


def file_name(login_id, tax_year="2026-27", when=None):
    ts = (when or _dt.datetime.utcnow()).strftime("%Y-%m-%dT%H-%M-%S")
    return f"{login_id or 'user'}_{FORM_CODE}_{tax_year}_{ts}.json"


def write(record, path, tax_year="2026-27"):
    data, problems = to_portal(record, tax_year)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    return path, problems
