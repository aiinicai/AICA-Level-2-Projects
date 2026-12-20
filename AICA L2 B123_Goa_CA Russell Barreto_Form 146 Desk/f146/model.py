"""
model.py - turn database rows into one complete Form 146 record (items 1 to 34 + verification),
validate it, and name the filing folder.

The record shape is the one the office's form146 workings use (see validate_form146.py):
remitter / remittee / remittance / taxability_act / dtaa_relief / dtaa / tds / accountant.
The app never decides section, rate, DTAA or taxability: those come from the CA's entries.
"""
import copy
import datetime as _dt
import re

from .validate_form146 import validate as _validate

# CA-entered part of a form, as stored in forms.data
EMPTY_FORM_DATA = {
    "remittance": {
        "country": "", "currency": "", "amount_foreign": "", "amount_inr": "",
        "bank": {"ifsc": "", "name": "", "branch": "", "bsr": ""},
        "authorised_dealer": {"same_as_bank": "", "name": "", "itdrein": ""},
        "proposed_date": "", "nature": "", "purpose_code": "", "sub_code": "", "grossed_up": "",
    },
    "taxability_act": {"chargeable": "", "reasons": "", "section": "", "taxable_income": "",
                       "tax_liability": "", "basis": "", "rate": ""},
    "dtaa_relief": {"claimed": "", "trc_obtained": "", "trc_number": "", "dtaa": "", "article": "",
                    "nature": "", "taxable_income": "", "tax_liability": ""},
    "dtaa": {
        "A": {"taxable": "", "article": "", "amount": "", "rate": "", "reasons": ""},
        "B": {"taxable": "", "article": "", "amount": "", "rate": "", "reasons": ""},
        "C": {"taxable": "", "article": "", "ltcg": "", "stcg": "", "rate": "", "reasons": "",
              "cg_details": {"date_of_sale": "", "total_consideration": "", "full_value_consideration": "",
                             "date_of_acquisition": ""}},
        "D": {"nature": "", "taxable": "", "article": "", "amount": "", "rate": "", "reasons": ""},
    },
    "tds": {"amount": "", "deducted_per_act": "", "rate": "", "net_foreign": "", "net_inr": "", "date": ""},
    "invoice": {"number": "", "date": ""},   # v1-v4: one invoice for the UDIN description (read if "against" is empty)
    # v5: what the remittance is against: invoices (number + date, any number) or Other (free text). Office use only,
    # never in the portal JSON. Feeds the UDIN document description and the billing particulars.
    "against": {"kind": "Invoices", "invoices": [], "other": ""},
    "udin": "",
    "cert_date": "",
    "notes": "",
}

# Fields that change with every remittance. "New from last filing" blanks these and keeps the rest
# (nature, purpose code, taxability wording, DTAA article and reasons), which is what repeats for a vendor.
PER_REMITTANCE = [
    ("remittance", "amount_foreign"), ("remittance", "amount_inr"), ("remittance", "proposed_date"),
    ("taxability_act", "taxable_income"), ("taxability_act", "tax_liability"),
    ("dtaa_relief", "taxable_income"), ("dtaa_relief", "tax_liability"),
    ("dtaa", "A", "amount"), ("dtaa", "B", "amount"), ("dtaa", "D", "amount"),
    ("dtaa", "C", "ltcg"), ("dtaa", "C", "stcg"),
    ("tds", "amount"), ("tds", "net_foreign"), ("tds", "net_inr"), ("tds", "date"),
    ("invoice", "number"), ("invoice", "date"), ("against", "invoices"), ("against", "other"), ("udin",), ("cert_date",),
]


def merge_defaults(data):
    """Fill any missing keys of a stored form from EMPTY_FORM_DATA (older or imported records)."""
    def rec(base, over):
        out = copy.deepcopy(base)
        for k, v in (over or {}).items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = rec(out[k], v)
            else:
                out[k] = v
        return out
    return rec(EMPTY_FORM_DATA, data)


def new_from_last(last_data):
    d = merge_defaults(copy.deepcopy(last_data))
    for path in PER_REMITTANCE:
        cur = d
        for p in path[:-1]:
            cur = cur[p]
        cur[path[-1]] = ""
    d.pop("flags", None)
    return d


def defaults_for(client, remittee):
    """A fresh form for this client and remittee, with bank, AD and TRC carried from the masters."""
    d = merge_defaults({})
    d["remittance"]["country"] = remittee.get("country", "")
    d["remittance"]["bank"] = {"ifsc": client.get("bank_ifsc", ""), "name": client.get("bank_name", ""),
                               "branch": client.get("bank_branch", ""), "bsr": client.get("bank_bsr", "")}
    d["remittance"]["authorised_dealer"] = {"same_as_bank": client.get("ad_same", "") or "Yes",
                                            "name": client.get("ad_name", "") or client.get("bank_name", ""),
                                            "itdrein": client.get("itdrein", "")}
    if remittee.get("trc_no"):
        d["dtaa_relief"]["trc_obtained"] = "Yes"
        d["dtaa_relief"]["trc_number"] = remittee["trc_no"]
    if remittee.get("dtaa"):
        d["dtaa_relief"]["dtaa"] = remittee["dtaa"]
    return d


def assemble(client, remittee, data, ca, label=""):
    """Full Form 146 record for validation, JSON generation and preview."""
    d = merge_defaults(data)
    return {
        "label": label,
        "remitter": {k: client.get(k, "") for k in ("name", "address", "pan", "status", "residential_status",
                                                    "tan", "email", "phone")},
        "remittee": {k: remittee.get(k, "") for k in ("name", "pan", "tin", "country", "address",
                                                      "principal_place_of_business", "email", "phone")},
        # v2: TRC and Form 41 details, for expiry warnings only (never filed from here)
        "remittee_docs": {k: remittee.get(k, "") or "" for k in ("trc_no", "trc_date", "trc_from", "trc_to",
                                                                 "form41_date", "form41_no", "form41_file", "trc_file")},
        "remittance": d["remittance"],
        "taxability_act": d["taxability_act"],
        "dtaa_relief": d["dtaa_relief"],
        "dtaa": d["dtaa"],
        "tds": d["tds"],
        "accountant": {**{k: ca.get(k, "") for k in ("name", "pan", "mrn", "firm", "frn", "address", "place",
                                                      "portal_login", "addr_line1", "addr_line2", "pin",
                                                      "post_office", "post_office_cd", "locality", "locality_cd",
                                                      "district", "district_cd", "state", "state_cd")},
                       "udin": d.get("udin", ""), "date": d.get("cert_date", "") or _dt.date.today().isoformat()},
    }


def validate(record):
    return _validate(record, _dt.date.today().isoformat())


def check_arithmetic(record):
    """Extra ties the office checks on the face of the form. Returns list of {level, field, msg}."""
    out = []

    def num(v):
        try:
            return float(str(v).replace(",", ""))
        except (TypeError, ValueError):
            return None
    r, t, tx = record["remittance"], record["tds"], record["taxability_act"]
    for f, v in (("19(b)", r.get("amount_inr")), ("30", t.get("amount")), ("33(b)", t.get("net_inr"))):
        n = num(v)
        if n is not None and n != round(n):
            out.append({"level": "error", "field": f, "msg": "Rupee amounts must be whole numbers on the portal."})
    inc, liab, rate = num(tx.get("taxable_income")), num(tx.get("tax_liability")), num(tx.get("rate"))
    # v2: the rate is shown to 2 decimals, so allow the rounding that hides (half of 0.01 % of the income)
    if None not in (inc, liab, rate) and abs(round(inc * rate / 100) - liab) > 1 + inc * 0.00005:
        out.append({"level": "warn", "field": "27(c)(iii)",
                    "msg": f"Tax liability {liab:,.0f} is not income x rate ({inc * rate / 100:,.0f})."})
    return out


def all_issues(record, filed=False):
    """filed: the form is already uploaded or filed. Dates are then judged on the certificate date, not today,
    and the TRC / Form 41 master reminders are left out (they are for forms still to be filed)."""
    if not filed:
        found = (validate(record) + check_arithmetic(record) + check_format(record) + check_documents(record)
                 + check_relief(record))
    else:
        on = str(record["accountant"].get("date") or "")[:10] or _dt.date.today().isoformat()
        found = _validate(record, on) + check_arithmetic(record) + check_format(record)
    return sort_issues(found)


_LEVEL_ORDER = {"error": 0, "warn": 1, "warning": 1, "info": 2}


def sort_issues(issues):
    """v5.1: errors first, then warnings, then notes; the order within each level is kept."""
    return sorted(issues, key=lambda x: _LEVEL_ORDER.get(x.get("level"), 3))


def issue_count_line(issues):
    """v5.1: e.g. "6 errors · 1 warning · 1 note" for the top of the Checks list."""
    n = {"error": 0, "warn": 0, "info": 0}
    for x in issues:
        lv = "warn" if x.get("level") == "warning" else x.get("level")
        if lv in n:
            n[lv] += 1
    parts = [f"{n['error']} error{'s' if n['error'] != 1 else ''}",
             f"{n['warn']} warning{'s' if n['warn'] != 1 else ''}",
             f"{n['info']} note{'s' if n['info'] != 1 else ''}"]
    return " · ".join(parts)


RELIEF_DETAIL = ("trc_obtained", "trc_number", "dtaa", "article", "nature", "taxable_income", "tax_liability")


def relief_claimed(data_or_record):
    return str((data_or_record.get("dtaa_relief") or {}).get("claimed", "")).strip().lower() in ("yes", "y")


def check_relief(record):
    """v5.1: item 28 = No with 28a-28g still filled. A warning only: nothing is cleared and the JSON is unchanged."""
    rel = record.get("dtaa_relief") or {}
    if str(rel.get("claimed", "")).strip().lower() in ("no", "n") and any(
            str(rel.get(k) or "").strip() for k in RELIEF_DETAIL):
        return [{"level": "warn", "field": "28",
                 "msg": "28a–28g are filled but relief is not claimed (28 is No). Check them or clear them."}]
    return []


# ---------------- v2: format checks (shape of the value only, never tax) -------------------------
_FORMATS = {
    "pan": (re.compile(r"^[A-Z]{3}[ABCFGHLJPTE][A-Z]\d{4}[A-Z]$"), "PAN should look like AAAAA9999A"),
    "tan": (re.compile(r"^[A-Z]{4}\d{5}[A-Z]$"), "TAN should look like AAAA99999A"),
    "email": (re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"), "email address is not valid"),
    "mobile": (re.compile(r"^(\+?91[\s-]?)?[6-9]\d{9}$"), "Indian mobile number should have 10 digits"),
    "ifsc": (re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$"), "IFSC should be 11 characters, like HDFC0000123"),
    "bsr": (re.compile(r"^\d{7}$"), "BSR code should be 7 digits"),
    "udin": (re.compile(r"^\d{8}[A-Z]{6}\d{4}$"), "UDIN should be 18 characters, like 26123456ABCDEF1234"),
    "mrn": (re.compile(r"^\d{6}$"), "membership number should be 6 digits"),
    "frn": (re.compile(r"^\d{6}[A-Z]$|^[A-Z]\d{6}$"), "FRN should look like 123456W"),
}


def _fmt(out, field, kind, value, level="error"):
    v = str(value or "").strip()
    if not v or v == "-":
        return
    rx, msg = _FORMATS[kind]
    if not rx.match(v.upper() if kind not in ("email",) else v):
        out.append({"level": level, "field": field, "msg": f"'{v}': {msg}."})


def check_format(record):
    """Adds what validate_form146 does not already check (PAN, TAN, IFSC, BSR, MRN, FRN are checked there)."""
    out = []
    R, E, A = record["remitter"], record["remittee"], record["accountant"]
    _fmt(out, "7", "email", R.get("email"))
    _fmt(out, "8", "mobile", re.sub(r"[\s-]", "", str(R.get("phone") or "")), level="warn")   # may be a landline
    _fmt(out, "15", "email", E.get("email"))
    _fmt(out, "UDIN", "udin", A.get("udin"))
    return out


# ---------------- v2: TRC / Form 41 warnings (they warn, never block) --------------------------------
def _d(v):
    try:
        return _dt.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def check_documents(record):
    out = []
    docs = record.get("remittee_docs") or {}
    relief = str(record["dtaa_relief"].get("claimed", "")).lower() in ("yes", "y")
    when = _d(record["remittance"].get("proposed_date"))
    if not relief or not when:
        return out
    frm, to = _d(docs.get("trc_from") or docs.get("trc_date")), _d(docs.get("trc_to"))
    if not (docs.get("trc_no") or docs.get("trc_date") or docs.get("trc_file")):
        out.append({"level": "warn", "field": "TRC", "msg": "DTAA relief claimed but no TRC is on the remittee master."})
    else:
        if to and when > to:
            out.append({"level": "warn", "field": "TRC",
                        "msg": f"TRC expired on {to:%d %b %Y}, before the remittance date {when:%d %b %Y}."})
        elif to and (to - when).days <= 30:
            out.append({"level": "warn", "field": "TRC", "msg": f"TRC expires on {to:%d %b %Y}, soon after this remittance."})
        if frm and when < frm:
            out.append({"level": "warn", "field": "TRC",
                        "msg": f"TRC is valid only from {frm:%d %b %Y}, after the remittance date."})
    if not (docs.get("form41_date") or docs.get("form41_no") or docs.get("form41_file")):
        out.append({"level": "warn", "field": "Form 41", "msg": "DTAA relief claimed but no Form 41 is on the remittee master."})
    return out


def implied_rate(data):
    """Rs per unit of foreign currency implied by items 19(a) and 19(b), or None."""
    r = (data or {}).get("remittance", {})
    try:
        fx, inr = float(str(r.get("amount_foreign")).replace(",", "")), float(str(r.get("amount_inr")).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return round(inr / fx, 4) if fx else None


# ---------------- v2: done = UDIN, filed form, acks and ARNs all captured -----------------------------
def done_parts(form, checks):
    """checks: pipeline.checks(). Returns {part: bool} for the tracker."""
    return {"UDIN": bool(form.get("udin") or (form.get("data") or {}).get("udin")) and checks.get("udin", False),
            "146 ack": bool(form.get("ack_no")), "146 form": checks.get("f146", False),
            "146 ARN": checks.get("a146", False), "145 ack": bool(form.get("form145_ack")),
            "145 form": checks.get("f145pdf", False), "145 ARN": checks.get("a145", False)}


# ---------------- folder naming ----------------------------------------------
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _clean(s, limit=60):
    s = _BAD.sub(" ", str(s or "")).strip().rstrip(".")
    s = re.sub(r"\s+", " ", s)
    return s[:limit].strip()


def folder_name(record):
    """'2026-12-13 Client - Remittee - USD 12,500.00'. Date first (yyyy-mm-dd) so Windows sorts by date."""
    r = record["remittance"]
    date = r.get("proposed_date") or record["accountant"].get("date") or ""
    try:
        amt = f"{float(str(r.get('amount_foreign')).replace(',', '')):,.2f}"
    except (TypeError, ValueError):
        amt = str(r.get("amount_foreign") or "")
    name = (f"{_clean(date, 10)} {_clean(record['remitter']['name'], 40)} - "
            f"{_clean(record['remittee']['name'], 40)} - {_clean(r.get('currency'), 3)} {amt}")
    return _clean(name, 150)


def _dmy(iso_date):
    try:
        return _dt.date.fromisoformat(str(iso_date)[:10]).strftime("%d-%m-%Y")
    except ValueError:
        return str(iso_date or "")


def against_of(data):
    """v5: (kind, [(invoice no, iso date)], other text). Falls back to the single v1-v4 invoice field."""
    a = (data or {}).get("against") or {}
    kind = a.get("kind") or "Invoices"
    invs = [(str(i.get("number", "")).strip(), str(i.get("date", "")).strip())
            for i in (a.get("invoices") if isinstance(a.get("invoices"), list) else []) if str(i.get("number", "")).strip()]
    if kind == "Invoices" and not invs:
        old = (data or {}).get("invoice") or {}
        if str(old.get("number", "")).strip():
            invs = [(str(old["number"]).strip(), str(old.get("date", "")).strip())]
    return kind, invs, str(a.get("other") or "").strip()


def against_text(data):
    """'INV-1 dt 01-12-2026, INV-2 dt 05-12-2026' or the Other text ('' if nothing entered)."""
    kind, invs, other = against_of(data)
    if kind == "Other":
        return other
    return ", ".join(f"{n} dt {_dmy(d)}" if d else n for n, d in invs)


def _digits(v):
    try:
        return str(int(round(float(str(v).replace(",", "")))))
    except (TypeError, ValueError):
        return ""


def udin_amounts(record):
    """v5 (Russ): INR only, from the 146. (TDS, amount remitted after TDS) as plain digits. Nil TDS is certified
    as 0, and the amount remitted is then the whole 146 amount."""
    tds = _digits(record["tds"].get("amount"))
    net = _digits(record["tds"].get("net_inr"))
    if not tds:                  # v5.1: TDS not entered is not nil TDS; nil TDS is keyed as 0
        return "", net
    if not net or tds == "0":
        gross = _digits(record["remittance"].get("amount_inr"))
        net = str(int(gross) - int(tds)) if gross else net
    return tds, net


TDS_NOT_ENTERED = "TDS not entered (item 30)"


def udin_fields(record, data, client_name=""):
    """v5: the ICAI UDIN page, field by field in the page's order: (label, value shown, value copied).
    The client's name goes only in Remarks (not shown to the Authority), never in the description."""
    tds, net = udin_amounts(record)
    signed = record["accountant"].get("date") or (data or {}).get("cert_date") or _dt.date.today().isoformat()
    what = against_text(data)
    desc = record["remittee"]["name"] + (f" - {what}" if what else "")
    desc = desc[:250]
    return [
        ("Tax Year", record.get("tax_year") or "2026-27", record.get("tax_year") or "2026-27"),
        ("PAN/TAN of the Assessee", record["remitter"]["pan"], record["remitter"]["pan"]),
        ("Date of Signing of Document (DD-MM-YYYY)", _dmy(signed), _dmy(signed)),
        ("Figures/Values to be entered in", "Numeric", "Numeric"),
        # v5.1: an empty item 30 shows as "TDS not entered" and has nothing to copy (nil TDS is keyed as 0)
        ("1. Tax deducted at source (INR)", tds or TDS_NOT_ENTERED, tds),
        ("2. Amount remitted after TDS (INR)", net or ("Not worked out: " + TDS_NOT_ENTERED if not tds else "Not entered"),
         net if tds else ""),
        ("Document Description", desc, desc),
        ("Remarks", client_name, client_name),
    ]


def billing_text(form):
    """v5: the particulars Russ puts on his bill: Form 146 ARN, UDIN and the invoices (or the Other text)."""
    data = form.get("data") or {}
    kind, invs, other = against_of(data)
    lines = [f"Form 146 ARN: {form.get('ack_no') or '-'}", f"UDIN: {form.get('udin') or data.get('udin') or '-'}"]
    if kind == "Other":
        lines.append(f"Remittance: {other or '-'}")
    else:
        lines.append("Invoice: " + (", ".join(f"{n} dt {_dmy(d)}" if d else n for n, d in invs) or "-"))
    return " / ".join(lines)          # one line, as Russ puts it on the bill


def udin_particulars(record, data, client_name=""):
    """{label: value} of udin_fields (for display and the UDIN page check)."""
    return {k: v for k, v, _ in udin_fields(record, data, client_name)}
