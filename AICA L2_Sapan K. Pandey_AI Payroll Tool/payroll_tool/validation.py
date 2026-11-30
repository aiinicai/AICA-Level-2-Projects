"""Master-data parsing and validation. Message = (severity, code, employee, field, text).

Error codes (block the run)            Warning codes (run allowed)
E-01 required column unmapped          W-01 PAN missing/invalid
E-02 duplicate employee code           W-02 UAN missing for PF member
E-03 employee not in master            W-03 ESIC IP number missing
E-04 invalid / negative amount         W-04 gross varies > threshold vs prior month
E-05 invalid days worked               W-05 zero paid days
E-06 invalid master field              W-06 days worked clamped to employment window
E-07 not employed in pay month         W-07 ESIC cover kept by period lock
E-08 bank details missing/invalid      W-08 (retired)
E-09 file unreadable                   W-09 PF wage raised to 50% of gross
E-10 negative net pay                  W-11 VERIFY rate item unchecked
E-11 mapping missing / unconfirmed
(Numbering is this tool's own; align it with the BRD's E-/W- table during review.)
"""
import re
from dataclasses import dataclass
from decimal import Decimal

from datetime import date

from .excel_io import norm_code, parse_date
from .money import ZERO, to_dec

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
UAN_RE = re.compile(r"^\d{12}$")
IP_RE = re.compile(r"^\d{10}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


@dataclass
class Msg:
    sev: str  # ERROR | WARNING
    code: str
    emp: str
    field: str
    text: str


def E(code, emp, field, text):
    return Msg("ERROR", code, emp, field, text)


def W(code, emp, field, text):
    return Msg("WARNING", code, emp, field, text)


def _key(k):
    return str(k).strip().lower().replace(" ", "_")


def _yn(v, default):
    s = str(v).strip().upper() if v is not None else ""
    if s == "":
        return default
    if s in ("Y", "YES", "TRUE", "1"):
        return "Y"
    if s in ("N", "NO", "FALSE", "0"):
        return "N"
    raise ValueError(f"expected Y or N, got {v!r}")


def parse_master(rows):
    """Return ({code: master_dict}, [Msg])."""
    out, msgs = {}, []
    for raw in rows:
        r = {_key(k): v for k, v in raw.items()}
        code = norm_code(r.get("employee_code"))
        if not code:
            continue
        if code in out:
            msgs.append(E("E-02", code, "employee_code", "duplicate employee in master file"))
            continue
        m = {"employee_code": code}
        try:
            m["name"] = str(r.get("name") or r.get("employee_name") or "").strip()
            m["pan"] = str(r.get("pan") or "").strip().upper()
            m["uan"] = re.sub(r"\.0$", "", str(r.get("uan") or "").strip())
            m["esic_ip"] = re.sub(r"\.0$", "", str(r.get("esic_ip") or "").strip())
            m["bank_account"] = re.sub(r"\.0$", "", str(r.get("bank_account") or "").strip())
            m["ifsc"] = str(r.get("ifsc") or "").strip().upper()
            m["account_holder"] = str(r.get("account_holder") or m["name"]).strip()
            m["designation"] = str(r.get("designation") or "").strip()
            m["nationality"] = str(r.get("nationality") or "").strip()
            m["dob"] = parse_date(r.get("dob"))
            sx = str(r.get("sex") or "").strip().upper()
            if sx in ("M", "MALE"):
                m["sex"] = "Male"
            elif sx in ("F", "FEMALE"):
                m["sex"] = "Female"
            elif sx == "":
                m["sex"] = ""
            else:
                raise ValueError(f"sex must be Male or Female, got {sx!r}")
            m["doj"] = parse_date(r.get("doj"))
            m["dol"] = parse_date(r.get("dol"))
            reg = str(r.get("regime") or "NEW").strip().upper()
            if reg not in ("NEW", "OLD"):
                raise ValueError(f"regime must be NEW or OLD, got {reg!r}")
            m["regime"] = reg
            m["pf_applicable"] = _yn(r.get("pf_applicable"), "Y")
            m["eps_member"] = _yn(r.get("eps_member"), "Y")
            m["disability"] = _yn(r.get("disability"), "N")
            opt = str(r.get("pf_option") or "ACTUAL").strip().upper()
            if opt not in ("CEILING", "ACTUAL"):
                raise ValueError(f"pf_option must be CEILING or ACTUAL, got {opt!r}")
            m["pf_option"] = opt
            for f in ("prev_income", "prev_tds", "ytd_gross", "ytd_tds", "ded_80c", "ded_other"):
                v = to_dec(r.get(f))
                if v < 0:
                    raise ValueError(f"{f} cannot be negative")
                m[f] = v
        except ValueError as e:
            msgs.append(E("E-06", code, "master", str(e)))
            continue
        if m["pan"] and not PAN_RE.match(m["pan"]):
            msgs.append(W("W-01", code, "pan", f"PAN {m['pan']!r} is not a valid format"))
        if m["uan"] and not UAN_RE.match(m["uan"]):
            msgs.append(E("E-06", code, "uan", "UAN must be 12 digits"))
        if m["esic_ip"] and not IP_RE.match(m["esic_ip"]):
            msgs.append(E("E-06", code, "esic_ip", "ESIC IP number must be 10 digits"))
        if m["ifsc"] and not IFSC_RE.match(m["ifsc"]):
            msgs.append(E("E-06", code, "ifsc", f"IFSC {m['ifsc']!r} is not valid"))
        if m["dob"]:
            if m["dob"] > date.today():
                msgs.append(E("E-06", code, "dob", "date of birth is in the future"))
            elif m["doj"] and m["dob"] >= m["doj"]:
                msgs.append(W("W-14", code, "dob", "date of birth is on or after the date of joining"))
        out[code] = m
    return out, msgs


def parse_input_rows(rows, mapping, headers):
    """Apply confirmed mapping. Returns ([emp dicts], [Msg])."""
    msgs, emps, seen = [], [], set()
    for canon in ("employee_code", "employee_name", "basic", "days_worked"):
        h = mapping.get(canon)
        if not h or h not in headers:
            msgs.append(E("E-01", "", canon, f"required column {canon!r} is not mapped to a file column"))
    for canon, h in mapping.items():
        if h and h not in headers:
            msgs.append(E("E-01", "", canon, f"mapped column {h!r} not found in the file"))
    if msgs:
        return [], msgs
    from .engine import EARN_HEADS, DED_HEADS
    for row in rows:
        code = norm_code(row.get(mapping["employee_code"]))
        if not code:
            continue
        if code in seen:
            msgs.append(E("E-02", code, "employee_code", "duplicate employee code in input file"))
            continue
        seen.add(code)
        e = {"code": code, "name": str(row.get(mapping["employee_name"]) or "").strip(),
             "earn": {}, "ded": {}}
        for canon in EARN_HEADS + DED_HEADS:
            h = mapping.get(canon)
            if not h:
                continue
            try:
                v = to_dec(row.get(h))
            except ValueError as ex:
                msgs.append(E("E-04", code, canon, str(ex)))
                continue
            if v < 0:
                msgs.append(E("E-04", code, canon, f"negative amount {v}"))
                continue
            (e["earn"] if canon in EARN_HEADS else e["ded"])[canon] = v
        th = mapping.get("tds")
        if th:
            try:
                tv = to_dec(row.get(th))
                if tv < 0:
                    msgs.append(E("E-04", code, "tds", f"negative TDS {tv}"))
                else:
                    e["tds_input"] = tv
            except ValueError as ex:
                msgs.append(E("E-04", code, "tds", str(ex)))
        try:
            e["days"] = to_dec(row.get(mapping["days_worked"]))
        except ValueError as ex:
            msgs.append(E("E-05", code, "days_worked", str(ex)))
            continue
        if e["days"] < 0 or (e["days"] * 2) % 1 != 0:
            msgs.append(E("E-05", code, "days_worked", f"invalid days {e['days']} (whole or half days only)"))
            continue
        emps.append(e)
    return emps, msgs
