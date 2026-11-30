"""Multi-client logic: client accounts, stored employee master, monthly attendance -> payroll.

Layout under the data folder (default ~/PayrollData):
    clients/<CODE>/profile.json        company name, address, output folder, options
    clients/<CODE>/master.csv          the stored employee master (salary structure included)
    clients/<CODE>/master_meta.json    column labels, import date
    clients/<CODE>/monthly_mapping.json  confirmed attendance-file columns
Payroll runs, ledger and audit log go in <output folder>/<CODE>/ as before.
"""
import csv
import json
import os
import re
import shutil
from datetime import date, datetime
from pathlib import Path

from .engine import DED_HEADS, EARN_HEADS
from .excel_io import FileError, norm_code, read_table
from .mapping import (MASTER_REQUIRED, SALARY_HEADS, REQUIRED as _REQ, suggest_mapping, suggest_master_mapping)
from .money import ZERO, to_dec
from .pipeline import parse_month, run_payroll
from .validation import E, W, parse_master

CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
MASTER_COLS = ["employee_code", "name", "designation", "dob", "sex", "nationality", "pan", "doj", "dol", "uan", "esic_ip", "bank_account", "ifsc",
               "account_holder", "regime", "pf_applicable", "pf_option", "eps_member", "disability", "prev_income",
               "prev_tds", "ytd_gross", "ytd_tds", "ded_80c", "ded_other"] + SALARY_HEADS
AMOUNT_COLS = set(SALARY_HEADS) | {"prev_income", "prev_tds", "ytd_gross", "ytd_tds", "ded_80c", "ded_other"}
PRETTY = {"incentive": "Incentive", "bonus": "Bonus", "basic": "Basic Pay", "da": "Dearness Allowance", "hra": "HRA", "special_allowance": "Special Pay",
          "conveyance": "Conveyance"}


def data_dir():
    return Path(os.environ.get("PAYROLL_DATA") or Path.home() / "PayrollData")


def _cdir(code, dd=None):
    if not CODE_RE.match(code or ""):
        raise ValueError("Client code may use letters, digits, - and _ only (max 20 characters).")
    return (dd or data_dir()) / "clients" / code.upper()


def list_clients(dd=None):
    base = (dd or data_dir()) / "clients"
    if not base.exists():
        return []
    return sorted(p.name for p in base.iterdir() if (p / "profile.json").exists())


def new_profile(code, dd=None):
    return {"code": code.upper(), "company": "", "address": "",
            "output_root": str((dd or data_dir()) / "output"), "out_format": "xlsx", "labour_code_pf": "0"}


def load_profile(code, dd=None):
    p = _cdir(code, dd) / "profile.json"
    if not p.exists():
        raise ValueError(f"No client {code!r}")
    return {**new_profile(code, dd), **json.loads(p.read_text(encoding="utf-8"))}


def save_profile(profile, dd=None):
    d = _cdir(profile["code"], dd)
    d.mkdir(parents=True, exist_ok=True)
    profile = {**profile, "code": profile["code"].upper()}
    (d / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")


def delete_client(code, delete_output=False, dd=None):
    """Permanently delete a client account (profile + stored employee master).
    With delete_output=True also delete its payroll runs, ledger and audit history
    in the output folder. Returns the list of folders removed."""
    d = _cdir(code, dd)
    if not (d / "profile.json").exists():
        raise ValueError(f"No client {code!r}")
    profile = load_profile(code, dd)
    removed = []
    if delete_output:
        out = Path(profile["output_root"]) / profile["code"]
        if out.name == profile["code"] and out.is_dir():
            shutil.rmtree(out)
            removed.append(str(out))
    shutil.rmtree(d)
    removed.append(str(d))
    return removed


# ------------------------------------------------------------------ master
def master_path(code, dd=None):
    return _cdir(code, dd) / "master.csv"


def master_meta(code, dd=None):
    p = _cdir(code, dd) / "master_meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def load_master_rows(code, dd=None):
    p = master_path(code, dd)
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return str(v).strip()


def import_master(code, path, confirm_cb, dd=None):
    """Read an employee master (xls/xlsx/csv), confirm the columns, validate, store.
    Returns {"status": OK|CANCELLED|MAPPING_INCOMPLETE|ERRORS|FILE_ERROR, ...}."""
    try:
        headers, rows = read_table(path)
    except FileError as e:
        return {"status": "FILE_ERROR", "error": str(e)}
    sug = suggest_master_mapping(headers)
    mapping = {x["canonical"]: x["header"] for x in sug if x["canonical"]}
    missing = [c for c in MASTER_REQUIRED if c not in mapping]
    if missing:
        return {"status": "MAPPING_INCOMPLETE", "missing": missing, "headers": headers}
    if not confirm_cb([(x["header"], x["canonical"]) for x in sug if x["canonical"]],
                      [x["header"] for x in sug if not x["canonical"]]):
        return {"status": "CANCELLED"}
    out, msgs = [], []
    for raw in rows:
        r = {c: _txt(raw.get(mapping[c])) for c in mapping}
        r["employee_code"] = norm_code(r.get("employee_code"))
        if not r["employee_code"]:
            continue
        for c in AMOUNT_COLS & set(r):
            try:
                v = to_dec(r[c])
            except ValueError as ex:
                msgs.append(E("E-04", r["employee_code"], c, str(ex)))
                continue
            if v < 0:
                msgs.append(E("E-04", r["employee_code"], c, f"negative amount {v}"))
            r[c] = str(v) if r[c] != "" else ""
        if r.get("basic", "") in ("", "0") or to_dec(r.get("basic") or "0", ZERO) == 0:
            msgs.append(W("W-13", r["employee_code"], "basic", "Basic pay is zero or blank"))
        out.append(r)
    if not out:
        return {"status": "ERRORS", "messages": [E("E-04", "", "file", "No employee rows found")]}
    _, pm = parse_master(out)
    msgs += pm
    if any(m.sev == "ERROR" for m in msgs):
        return {"status": "ERRORS", "messages": msgs}
    d = _cdir(code, dd)
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "master.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=MASTER_COLS, lineterminator="\r\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    labels = {c: mapping[c] for c in SALARY_HEADS if c in mapping}
    (d / "master_meta.json").write_text(json.dumps({
        "labels": labels, "imported_on": date.today().isoformat(), "source": Path(path).name,
        "count": len(out)}, indent=2), encoding="utf-8")
    return {"status": "OK", "count": len(out), "messages": msgs}


def write_master_template(path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Employees"
    head = ["Employee ID", "Employee Name", "Designation", "Date of Birth", "Sex (Male/Female)", "Nationality", "PAN", "Date of Joining", "Date of Leaving", "UAN", "ESIC IP Number",
            "Bank Account No", "IFSC", "Basic Salary", "DA", "HRA", "Special Pay", "Conveyance", "Tax Regime"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    for i, h in enumerate(head, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 18
        if h in ("Employee ID", "PAN", "UAN", "ESIC IP Number", "Bank Account No", "IFSC", "Date of Joining",
                 "Date of Leaving", "Date of Birth"):
            for r in range(2, 502):
                ws.cell(r, i).number_format = "@"
    ins = wb.create_sheet("Instructions")
    for line in ("Fill one row per employee on the 'Employees' sheet. Keep the headings.",
                 "Employee ID: any code, for example APFT001. It must match the attendance files.",
                 "Date of Joining / Leaving: dd-mm-yyyy. Leave 'Date of Leaving' blank for current employees.",
                 "Basic Salary, HRA, Special Pay, DA, Conveyance: the full-month amounts.",
                 "UAN (12 digits), ESIC IP Number (10 digits), Bank Account No and IFSC are stored as text.",
                 "Date of Birth: dd-mm-yyyy.   Sex: Male or Female (M / F also accepted).",
                 "Nationality: for example Indian.",
                 "Tax Regime: NEW or OLD (blank means NEW).",
                 "You may add more columns with other fixed allowances (for example 'Night Allowance')."):
        ins.append([line])
    ins.column_dimensions["A"].width = 110
    wb.save(path)


# ------------------------------------------------------------------ monthly
def write_attendance_template(code, month, path, dd=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    import calendar
    y, mo = parse_month(month)
    dim = calendar.monthrange(y, mo)[1]
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    ws.append(["Employee ID", "Employee Name", "Days Worked", "TDS", "Staff Advance / Recovery", "Incentive", "Bonus"])
    for c in ws[1]:
        c.font = Font(bold=True)
    first = date(y, mo, 1)
    for r in load_master_rows(code, dd):
        if r.get("dol"):
            try:
                if datetime.strptime(r["dol"], "%Y-%m-%d").date() < first:
                    continue
            except ValueError:
                pass
        ws.append([r["employee_code"], r["name"], dim, None, None, None, None])
    for col, w in zip("ABCDEFG", (16, 28, 14, 12, 26, 14, 14)):
        ws.column_dimensions[col].width = w
    ins = wb.create_sheet("Instructions")
    for line in ("Days Worked is pre-filled with the full month. Change it for absent employees.",
                 "TDS: the amount is used exactly as typed (blank = nil). Delete the TDS column to let the app calculate TDS.",
                 "Staff Advance / Recovery: amount deducted from salary this month.",
                 "Incentive, Bonus: paid exactly as typed for this month (not reduced for days worked); included in gross.",
                 "Delete any column you do not need. Do not rename Employee ID or Days Worked."):
        ins.append([line])
    ins.column_dimensions["A"].width = 110
    wb.save(path)


def _confirmed_monthly_mapping(code, headers, confirm_cb, dd):
    p = _cdir(code, dd) / "monthly_mapping.json"
    if p.exists():
        saved = json.loads(p.read_text(encoding="utf-8"))
        if saved.get("headers") == headers:
            return saved["mapping"], None
    sug = suggest_mapping(headers)
    mp = {x["canonical"]: x["header"] for x in sug if x["canonical"]}
    missing = [c for c in ("employee_code", "days_worked") if c not in mp]
    if missing:
        return None, {"status": "MAPPING_INCOMPLETE", "missing": missing, "headers": headers}
    if not confirm_cb([(x["header"], x["canonical"]) for x in sug if x["canonical"]],
                      [x["header"] for x in sug if not x["canonical"]]):
        return None, {"status": "CANCELLED"}
    p.write_text(json.dumps({"headers": headers, "mapping": mp}, indent=2), encoding="utf-8")
    return mp, None


def build_monthly_input(code, month, monthly_file, mapping, headers, rows, dd=None):
    """Merge stored master salary structure with the attendance file into a standard
    salary sheet. Returns (csv_path, identity_mapping, extra_messages)."""
    y, mo = parse_month(month)
    first = date(y, mo, 1)
    master = {norm_code(r["employee_code"]): r for r in load_master_rows(code, dd)}
    labels = master_meta(code, dd).get("labels", {})
    msgs, order, att = [], [], {}
    for row in rows:
        c = norm_code(row.get(mapping["employee_code"]))
        if not c:
            continue
        if c in att:
            msgs.append(E("E-02", c, "employee_code", "duplicate employee in the attendance file"))
            continue
        att[c] = row
        order.append(c)
    for c, m in master.items():
        if c in att:
            continue
        dol = m.get("dol")
        if dol:
            try:
                if datetime.strptime(dol, "%Y-%m-%d").date() < first:
                    continue
            except ValueError:
                pass
        att[c] = None
        order.append(c)
        msgs.append(W("W-12", c, "days_worked", "not in the attendance file; paid 0 days"))
    earn_cols, used = [], set()

    def uniq(label):
        base, n = label, 2
        while label in used:
            label, n = f"{base} ({n})", n + 1
        used.add(label)
        return label

    ident = {"employee_code": uniq("Employee Code"), "employee_name": uniq("Employee Name")}
    for h in EARN_HEADS:
        in_master = any(to_dec(m.get(h) or "0", ZERO) != 0 for m in master.values())
        if in_master or h in mapping:
            label = mapping[h] if h in mapping else labels.get(h) or PRETTY.get(h, h)
            ident[h] = uniq(label)
            earn_cols.append(h)
    ident["days_worked"] = uniq("Days Worked")
    extra = [h for h in DED_HEADS + ["tds"] if h in mapping]
    for h in extra:
        ident[h] = uniq(mapping[h])
    out_dir = _cdir(code, dd) / "_work"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"monthly_input_{month}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\r\n")
        cols = ["employee_code", "employee_name"] + earn_cols + ["days_worked"] + extra
        w.writerow([ident[c] for c in cols])
        for c in order:
            m, a = master.get(c), att[c]
            line = []
            for col in cols:
                if col == "employee_code":
                    v = c
                elif col == "employee_name":
                    v = (a.get(mapping["employee_name"]) if a is not None and "employee_name" in mapping else None) \
                        or (m["name"] if m else "")
                elif col == "days_worked":
                    v = a.get(mapping["days_worked"]) if a is not None else 0
                elif col in earn_cols:
                    mv = a.get(mapping[col]) if a is not None and col in mapping else None
                    v = mv if mv not in (None, "") else (m.get(col) if m else "")
                else:  # tds / other deductions come from the attendance file only
                    v = a.get(mapping[col]) if a is not None else None
                line.append("" if v is None else v)
            w.writerow(line)
    return path, ident, msgs


def run_settings(profile, month, user):
    """The settings dict used by app.approve / app.generate_payslips etc."""
    return {"root": profile["output_root"], "client": profile["code"], "month": month, "user": user,
            "company": profile.get("company", ""), "address": profile.get("address", ""),
            "out_format": profile.get("out_format", "xlsx"), "labour_code_pf": profile.get("labour_code_pf", "0")}


def prepare(code, month, monthly_file, user, confirm_cb, today=None, dd=None):
    profile = load_profile(code, dd)
    if not master_path(code, dd).exists():
        return {"status": "NO_MASTER"}
    try:
        headers, rows = read_table(monthly_file)
    except FileError as e:
        return {"status": "FILE_ERROR", "error": str(e)}
    mapping, stop = _confirmed_monthly_mapping(code, headers, confirm_cb, dd)
    if stop:
        return stop
    path, ident, extra = build_monthly_input(code, month, monthly_file, mapping, headers, rows, dd)
    import tempfile
    fd, mp_file = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"confirmed": True, "mapping": ident}, f)
    try:
        r = run_payroll(profile["output_root"], profile["code"], month, str(path), str(master_path(code, dd)), user,
                        mapping_path=mp_file,
                        config={"pf_wage_mode": "labour_code" if profile.get("labour_code_pf") == "1" else "basic_da"},
                        today=today, out_format=profile.get("out_format", "xlsx"), extra_messages=extra)
    finally:
        os.remove(mp_file)
    if r["status"] == "DRAFT":
        try:
            shutil.copy2(monthly_file, Path(r["folder"]) / f"source_attendance_{Path(monthly_file).name}")
        except OSError:
            pass
    return r
