# -*- coding: utf-8 -*-
"""
ManpowerIQ 360  (app.py)
====================================
A Streamlit dashboard for manpower due-diligence audits of RWAs, condominium
associations and facility-management contracts.

Audit chain:  Client -> Vendor/Service -> Employees -> Input (attendance and other
documents) -> Agreement pay scale -> Wage sheet "as per audit" -> Comparison with the
vendor's wage sheet and the bank -> Billing check -> Variance report.

Run on ONE shared office machine; staff open it in a browser:
    streamlit run app.py --server.address 0.0.0.0 --server.port 8501

Sections of this file (search for the banners):
    1. SETTINGS, DATABASE, COMPLIANCE MASTER, AUTH
    2. ENGINE: attendance, break-up, wage sheet, comparison, flags
    3. FILE READERS (Excel / CSV / Word / PDF / OCR) and EXPORTS (Excel, PDF)
    4. STREAMLIT UI: pages
    5. STREAMLIT UI: Audit Workspace task tabs

All statutory rates live in the Compliance Master table (editable, effective-dated).
Defaults are loaded for Haryana as on 6 Dec 2026 and MUST be verified before reliance.
"""
from __future__ import annotations

import calendar
from html import escape as html_escape
import datetime as dt
import difflib
import hashlib
import hmac
import io
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import zipfile
from contextlib import contextmanager

import pandas as pd

try:                                   # the UI needs Streamlit; the engine does not
    import streamlit as st
except ImportError:                    # pragma: no cover
    st = None

# ----- optional libraries: every one degrades gracefully ---------------------------
try:
    import pdfplumber
except ImportError:
    pdfplumber = None
try:
    import docx as python_docx
except ImportError:
    python_docx = None
try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None
try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:
    _rf_fuzz = None
try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None
try:
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:
    SimpleDocTemplate = None
try:
    import plotly.express as px
except ImportError:
    px = None

APP_NAME = "ManpowerIQ 360"
APP_VERSION = "1.4"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("AUDIT360_DATA", os.path.join(HERE, "audit360_data"))
DOC_DIR = os.path.join(DATA_DIR, "documents")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
DB_PATH = os.path.join(DATA_DIR, "audit360.db")
for _d in (DATA_DIR, DOC_DIR, BACKUP_DIR):
    os.makedirs(_d, exist_ok=True)

SERVICES = ["Security", "Housekeeping", "Horticulture", "Technical", "Management",
            "Garbage / Waste", "Lift Operators", "Other"]
PERIOD_TYPES = ["Monthly", "Quarterly", "Half-yearly", "Yearly"]
DOC_TYPES = ["Attendance", "Agreement", "Vendor wage sheet", "Pay slips", "Bank payment sheet",
             "PF ECR", "PF challan", "ESI challan", "Invoice", "Other"]
ROLES = ["Admin", "Auditor", "Viewer"]
SKILLS = ["Unskilled", "Semi-skilled", "Skilled", "Highly skilled"]
DEFAULT_CODE_MAP = {"P": 1, "PP": 2, "P/2": 0.5, "PP/2": 1.5, "H": 1, "OFF": 1, "L": 1, "A": 0}
STEPS = ["Vendor & Service", "Employees", "Input", "Attendance", "Agreement & Pay Scale",
         "Wage Sheet", "Bank Payment", "Comparison", "PF / ESIC", "Billing", "Variance & Report", "Recovery & Final Report", "Issues"]

CUR = {"user": "system"}               # current user name, set by the UI for the audit trail


# =====================================================================================
# 1. DATABASE
# =====================================================================================
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, full_name TEXT,
    pw_hash TEXT, role TEXT, active INTEGER DEFAULT 1, failed INTEGER DEFAULT 0, locked_until TEXT,
    must_change INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS user_clients(user_id INTEGER, client_id INTEGER, PRIMARY KEY(user_id, client_id));
CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY, name TEXT, address TEXT, city TEXT, state TEXT DEFAULT 'Haryana',
    pin TEXT, gstin TEXT, contact TEXT, phone TEXT, firm TEXT, engagement_ref TEXT, remarks TEXT,
    default_period TEXT DEFAULT 'Monthly', created_at TEXT);
CREATE TABLE IF NOT EXISTS vendors(id INTEGER PRIMARY KEY, client_id INTEGER, name TEXT, address TEXT, gstin TEXT, pan TEXT,
    pf_code TEXT, esic_code TEXT, contact TEXT, agreement_no TEXT, agreement_date TEXT, effective_date TEXT,
    agency_type TEXT DEFAULT 'percent', agency_value REAL DEFAULT 6, gst_rate REAL DEFAULT 18);
CREATE TABLE IF NOT EXISTS units(id INTEGER PRIMARY KEY, vendor_id INTEGER, service TEXT, UNIQUE(vendor_id, service));
CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY, client_id INTEGER, period_type TEXT, period_from TEXT, period_to TEXT,
    fy TEXT, status TEXT DEFAULT 'Draft', version INTEGER DEFAULT 1, created_by TEXT, created_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, unit_id INTEGER, emp_code TEXT, name TEXT, father TEXT, designation TEXT,
    skill TEXT DEFAULT 'Skilled', doj TEXT, dol TEXT, uan TEXT, esic_no TEXT, weekly_off TEXT, shift TEXT, bank TEXT,
    account TEXT, ifsc TEXT, mobile TEXT, pf_applicable INTEGER DEFAULT 1, esi_applicable INTEGER DEFAULT 1,
    status TEXT DEFAULT 'Active', salary_json TEXT, salary_from TEXT);
CREATE TABLE IF NOT EXISTS agreement(id INTEGER PRIMARY KEY, unit_id INTEGER, designation TEXT, skill TEXT DEFAULT 'Skilled',
    sanctioned REAL DEFAULT 1, basic REAL DEFAULT 0, hra REAL DEFAULT 0, leave_enc REAL DEFAULT 0, bonus REAL DEFAULT 0,
    other REAL DEFAULT 0, auto_lb INTEGER DEFAULT 1, extras TEXT, effective_from TEXT, pf_applicable INTEGER DEFAULT 1,
    esi_applicable INTEGER DEFAULT 1, uniform REAL DEFAULT 300, insurance_on INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, emp_code TEXT, name TEXT,
    designation TEXT, codes TEXT, ot_days REAL DEFAULT 0, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS vendor_wages(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, emp_code TEXT, name TEXT,
    paid_days REAL, gross REAL, deductions REAL, net REAL, ot_paid REAL, pf_deposited REAL, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS bank_payments(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, emp_code TEXT, name TEXT,
    account TEXT, ifsc TEXT, amount REAL, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS invoice_lines(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, invoice_no TEXT, name TEXT,
    designation TEXT, rate REAL, days REAL, amount REAL, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, client_id INTEGER, unit_id INTEGER, audit_id INTEGER, month TEXT, doc_type TEXT,
    filename TEXT, path TEXT, version INTEGER DEFAULT 1, uploaded_by TEXT, uploaded_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS issues(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, issue TEXT, answer TEXT, resolved_by TEXT,
    action_by TEXT, status TEXT DEFAULT 'Open', created_at TEXT);
CREATE TABLE IF NOT EXISTS compliance(id INTEGER PRIMARY KEY, key TEXT, head TEXT, value REAL, effective_from TEXT, basis TEXT, verified_on TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, ts TEXT, username TEXT, action TEXT, entity TEXT, entity_id TEXT, old TEXT, new TEXT);
CREATE TABLE IF NOT EXISTS ecr_lines(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, uan TEXT, name TEXT,
    gross REAL, epf_wages REAL, eps_wages REAL, edli_wages REAL, epf_ee REAL, eps_er REAL, diff_er REAL, ncp_days REAL, refund REAL, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS challans(id INTEGER PRIMARY KEY, unit_id INTEGER, audit_id INTEGER, month TEXT, kind TEXT, trrn TEXT, paid_on TEXT,
    ee_share REAL DEFAULT 0, er_share REAL DEFAULT 0, admin_edli REAL DEFAULT 0, total REAL DEFAULT 0, members INTEGER, note TEXT, source_doc INTEGER);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, username TEXT, page TEXT, message TEXT, reply TEXT, status TEXT DEFAULT 'Open',
    file_path TEXT, created_at TEXT, replied_at TEXT);
CREATE TABLE IF NOT EXISTS locks(unit_id INTEGER, audit_id INTEGER, username TEXT, ts TEXT, PRIMARY KEY(unit_id, audit_id));
"""


@contextmanager
def _conn():
    c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def q(sql, params=()):
    """Run a SELECT, return a list of dicts."""
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def q1(sql, params=()):
    r = q(sql, params)
    return r[0] if r else None


def x(sql, params=()):
    """Run INSERT/UPDATE/DELETE, return lastrowid."""
    with _conn() as c:
        return c.execute(sql, params).lastrowid


def dfq(sql, params=()):
    return pd.DataFrame(q(sql, params))


def now_s():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(action, entity="", entity_id="", old="", new=""):
    x("INSERT INTO audit_log(ts,username,action,entity,entity_id,old,new) VALUES(?,?,?,?,?,?,?)",
      (now_s(), CUR["user"], action, entity, str(entity_id), str(old)[:2000], str(new)[:2000]))


def insert_row(table, data):
    cols = list(data.keys())
    return x(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
             [data[c] for c in cols])


def update_row(table, row_id, data):
    cols = list(data.keys())
    x(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE id=?", [data[c] for c in cols] + [row_id])


# ----- Compliance Master defaults (Haryana, as on 6 Dec 2026). EDITABLE in the app. -----
COMPLIANCE_DEFAULTS = [
    # key, head, value, effective_from, basis
    ("pf_emp_rate", "EPF employee rate %", 12, "2000-01-01", "EPF Scheme"),
    ("pf_er_total_rate", "EPF employer cost %, incl. EDLI 0.5 and admin 0.5 (sheet uses 13)", 13, "2000-01-01", "EPFO rates of contribution"),
    ("pf_ceiling", "EPF/EPS/EDLI wage ceiling Rs per month", 15000, "2014-09-01", "EPF Scheme"),
    ("pf_ceiling", "EPF/EPS/EDLI wage ceiling Rs per month", 25000, "2026-09-17", "S.O. 5109(E): verify the notification"),
    ("esi_emp_rate", "ESI employee rate %", 0.75, "2019-07-01", "ESIC"),
    ("esi_er_rate", "ESI employer rate %", 3.25, "2019-07-01", "ESIC"),
    ("esi_ceiling", "ESI wage ceiling Rs per month", 21000, "2017-01-01", "ESIC (Rs 25,000 for persons with disability)"),
    ("esi_exempt_daily", "ESI: employee share exempt up to average daily wage Rs", 176, "2019-07-01", "ESIC"),
    ("lwf_emp_pct", "Haryana LWF employee % of wages", 0.2, "2002-01-01", "Haryana Labour Welfare Board"),
    ("lwf_emp_cap", "Haryana LWF employee cap Rs per month", 34, "2025-01-01", "Haryana LWB notification"),
    ("lwf_emp_cap", "Haryana LWF employee cap Rs per month", 35, "2026-01-01", "HLWB/REV/2026/3436 dated 8 May 2026"),
    ("lwf_er_multiple", "Haryana LWF employer = multiple of employee share", 2, "2002-01-01", "Haryana LWB"),
    ("min_wage_unskilled", "Haryana minimum wage, unskilled, Rs per month", 15220.71, "2026-04-01", "Haryana Labour Dept, 9 Apr 2026"),
    ("min_wage_semi-skilled", "Haryana minimum wage, semi-skilled, Rs per month", 16780.74, "2026-04-01", "Haryana Labour Dept, 9 Apr 2026"),
    ("min_wage_skilled", "Haryana minimum wage, skilled, Rs per month", 18500.81, "2026-04-01", "Haryana Labour Dept, 9 Apr 2026"),
    ("min_wage_highly skilled", "Haryana minimum wage, highly skilled, Rs per month", 19425.85, "2026-04-01", "Haryana Labour Dept, 9 Apr 2026"),
    ("min_wage_divisor", "Minimum wage per-day divisor", 26, "2026-04-01", "Haryana notification"),
    ("bonus_min_pct", "Bonus minimum %", 8.33, "2000-01-01", "Code on Wages: verify"),
    ("bonus_max_pct", "Bonus maximum %", 20, "2000-01-01", "Code on Wages: verify"),
    ("bonus_calc_floor", "Bonus calculation ceiling: higher of Rs or minimum wage", 7000, "2000-01-01", "Code on Wages: verify"),
    ("gratuity_provision_pct", "Gratuity provision % of basic (sheet)", 4.81, "2000-01-01", "Used in my Sep-Mgmt sheet"),
    ("wage_floor_pct", "Wages definition: basic+DA at least % of remuneration", 50, "2025-11-21", "Code on Social Security s.2(88)"),
    ("ot_multiple_law", "Overtime multiple of ordinary rate", 2, "2025-11-21", "Code on Wages: verify"),
    ("pay_due_day", "Wages to be paid by day of next month", 7, "2025-11-21", "Code on Wages: verify"),
    ("ecr_due_day", "PF ECR / ESI due day of next month", 15, "2000-01-01", "EPFO, ESIC"),
    ("insurance_pct", "Employer insurance % of ESI-ceiling wage (sheet rule)", 4, "2000-01-01", "My Technical Staff sheet"),
    ("uniform_cost", "Uniform cost per employee per month Rs (sheet)", 300, "2000-01-01", "My Technical Staff sheet"),
]

DEFAULT_SETTINGS = {
    "calc_profile": "sheet",          # 'sheet' replicates my workbook; 'law' applies the Code-based rules
    "divisor": "30",
    "sheet_pf_ceiling": "15000",
    "leave_enc_params": "26,18,12",   # basic / 26 * 18 / 12
    "sheet_ot_multiple": "1",
    "esi_exclude_heads": "Leave Encashment,Bonus",
    "code_map": json.dumps(DEFAULT_CODE_MAP),
    "firm_name": "",
    "brand_name": "",
    "firm_frn": "",
    "firm_signatory": "",
    "firm_udin": "",
    "firm_place": "Gurugram",
    "session_minutes": "60",
}


NEW_COLUMNS = [("agreement", "ctc", "REAL DEFAULT 0"), ("vendors", "mgmt_fee", "REAL DEFAULT 0"), ("vendors", "term_from", "TEXT"),
               ("vendors", "term_to", "TEXT"), ("vendors", "pay_days", "INTEGER DEFAULT 45"), ("bank_payments", "paid_on", "TEXT"), ("bank_payments", "utr", "TEXT")]


def init_db():
    with _conn() as c:
        c.executescript(SCHEMA)
        for tbl, col, typ in NEW_COLUMNS:                       # upgrade databases created by an earlier version
            have = [r[1] for r in c.execute(f"PRAGMA table_info({tbl})").fetchall()]
            if col not in have:
                c.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {typ}")
    if not q("SELECT 1 FROM compliance LIMIT 1"):
        for key, head, val, eff, basis in COMPLIANCE_DEFAULTS:
            x("INSERT INTO compliance(key,head,value,effective_from,basis,verified_on) VALUES(?,?,?,?,?,?)",
              (key, head, val, eff, basis, "2026-12-06"))
    for k, v in DEFAULT_SETTINGS.items():
        if q1("SELECT 1 FROM settings WHERE key=?", (k,)) is None:
            x("INSERT INTO settings(key,value) VALUES(?,?)", (k, v))


def get_setting(key, default=None):
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def set_setting(key, value):
    x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def code_map():
    try:
        return {k.upper(): float(v) for k, v in json.loads(get_setting("code_map", "{}")).items()}
    except Exception:
        return dict(DEFAULT_CODE_MAP)


def param_series(key):
    rows = q("SELECT value, effective_from FROM compliance WHERE key=? ORDER BY effective_from", (key,))
    return [(dt.date.fromisoformat(r["effective_from"]), r["value"]) for r in rows if r["value"] is not None]


def get_param(key, on, default=None):
    """Value of a Compliance Master parameter in force on date `on`."""
    if isinstance(on, str):
        on = dt.date.fromisoformat(on[:10])
    val = default
    for eff, v in param_series(key):
        if eff <= on:
            val = v
    return val


# =====================================================================================
# 1b. AUTH  (scrypt hashing from the standard library; roles; lockout)
# =====================================================================================
def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + h.hex()


def check_pw(pw, stored):
    try:
        salt_hex, h_hex = stored.split("$")
        calc = hash_pw(pw, bytes.fromhex(salt_hex)).split("$")[1]
        return hmac.compare_digest(calc, h_hex)
    except Exception:
        return False


def create_user(username, password, role="Auditor", full_name="", must_change=1):
    if role not in ROLES:
        raise ValueError("Unknown role")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    uid = insert_row("users", {"username": username.strip().lower(), "full_name": full_name, "pw_hash": hash_pw(password),
                               "role": role, "must_change": must_change, "created_at": now_s()})
    log("create_user", "user", uid, "", f"{username} ({role})")
    return uid


def authenticate(username, password):
    """Return (user_dict, error_message)."""
    u = q1("SELECT * FROM users WHERE username=?", (username.strip().lower(),))
    if not u or not u["active"]:
        return None, "Invalid username or password."
    if u["locked_until"] and u["locked_until"] > now_s():
        return None, "Account locked after repeated failures. Try again later or ask the Admin."
    if not check_pw(password, u["pw_hash"]):
        failed = (u["failed"] or 0) + 1
        locked = (dt.datetime.now() + dt.timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S") if failed >= 5 else None
        x("UPDATE users SET failed=?, locked_until=? WHERE id=?", (0 if locked else failed, locked, u["id"]))
        CUR["user"] = username
        log("login_failed", "user", u["id"])
        return None, "Invalid username or password."
    x("UPDATE users SET failed=0, locked_until=NULL WHERE id=?", (u["id"],))
    CUR["user"] = u["username"]
    log("login", "user", u["id"])
    return u, ""


def visible_clients(user):
    if user["role"] == "Admin":
        return q("SELECT * FROM clients ORDER BY name")
    return q("SELECT c.* FROM clients c JOIN user_clients uc ON uc.client_id=c.id WHERE uc.user_id=? ORDER BY c.name", (user["id"],))


def can_edit(user):
    return user["role"] in ("Admin", "Auditor")


# ----- edit locks: "being edited by <name>" ------------------------------------------
def acquire_lock(unit_id, audit_id, username, minutes=10):
    r = q1("SELECT * FROM locks WHERE unit_id=? AND audit_id=?", (unit_id, audit_id))
    limit = (dt.datetime.now() - dt.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    if r and r["username"] != username and r["ts"] > limit:
        return r["username"]
    x("INSERT INTO locks(unit_id,audit_id,username,ts) VALUES(?,?,?,?) ON CONFLICT(unit_id,audit_id) DO UPDATE SET username=excluded.username, ts=excluded.ts",
      (unit_id, audit_id, username, now_s()))
    return None


# ----- backups ----------------------------------------------------------------------
def make_backup(keep=30):
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(BACKUP_DIR, f"backup_{stamp}.zip")
    tmp = os.path.join(BACKUP_DIR, f"_snap_{stamp}.db")
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(tmp)
    src.backup(dst)
    dst.close()
    src.close()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmp, "audit360.db")
        for root, _, files in os.walk(DOC_DIR):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.join("documents", os.path.relpath(full, DOC_DIR)))
    os.remove(tmp)
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith("backup_") and f.endswith(".zip"))
    for old in files[:-keep]:
        os.remove(os.path.join(BACKUP_DIR, old))
    log("backup", "system", "", "", path)
    return path


def auto_backup_if_due():
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith("backup_") and f.endswith(".zip"))
    if not files or (dt.datetime.now() - dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(BACKUP_DIR, files[-1])))).days >= 1:
        try:
            make_backup()
        except Exception:
            pass


def restore_backup(zip_bytes):
    """Replace the database and documents with the contents of a backup zip."""
    make_backup()                                         # safety copy first
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        if "audit360.db" not in z.namelist():
            raise ValueError("Not a valid backup: audit360.db missing")
        z.extract("audit360.db", DATA_DIR + "_restore")
        shutil.copyfile(os.path.join(DATA_DIR + "_restore", "audit360.db"), DB_PATH)
        shutil.rmtree(DATA_DIR + "_restore", ignore_errors=True)
        for n in z.namelist():
            if n.startswith("documents/") and not n.endswith("/"):
                target = os.path.normpath(os.path.join(DATA_DIR, n))
                if not target.startswith(os.path.normpath(DOC_DIR)):
                    continue                              # block path traversal
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(n) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    log("restore", "system")


# =====================================================================================
# 2. ENGINE  (pure Python: no Streamlit needed; this is what the tests exercise)
# =====================================================================================
HEAD_BASIC, HEAD_HRA, HEAD_LEAVE, HEAD_BONUS, HEAD_OTHER = (
    "Basic + DA", "HRA", "Leave Encashment", "Bonus", "Other Allow.")
CODE_ALIASES = {"W/O": "OFF", "WO": "OFF", "W/OFF": "OFF", "WOFF": "OFF", "WEEKOFF": "OFF", "PRESENT": "P", "ABSENT": "A",
                "HD": "P/2", "HALFDAY": "P/2", "1": "P", "0": "A", "LEAVE": "L", "HOLIDAY": "H", "PH": "H", "PL": "L",
                "CL": "L", "-": "", "AB": "A", "ABS": "A"}


def num(v, default=0.0):
    try:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return default
        if isinstance(v, str):
            v = v.replace(",", "").replace("₹", "").replace("Rs", "").strip()
            if v in ("", "-", "nan", "None"):
                return default
        return float(v)
    except (TypeError, ValueError):
        return default


def rnd(v):
    """Excel-style ROUND to the nearest rupee (half away from zero)."""
    return math.floor(abs(v) + 0.5) * (1 if v >= 0 else -1)


def month_bounds(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    n = calendar.monthrange(y, m)[1]
    return dt.date(y, m, 1), dt.date(y, m, n), n


def months_between(d1, d2):
    d1, d2 = (dt.date.fromisoformat(d1[:10]) if isinstance(d1, str) else d1), (dt.date.fromisoformat(d2[:10]) if isinstance(d2, str) else d2)
    out, y, m = [], d1.year, d1.month
    while (y, m) <= (d2.year, d2.month):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def norm_code(c):
    s = str(c if c is not None else "").strip().upper().replace(" ", "")
    if s.endswith(".0"):
        s = s[:-2]
    return CODE_ALIASES.get(s, s)


def norm_name(s):
    return re.sub(r"[^a-z0-9 ]", "", str(s or "").lower()).strip()


def name_sim(a, b):
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    if _rf_fuzz is not None:
        return _rf_fuzz.token_sort_ratio(a, b) / 100.0
    ta, tb = " ".join(sorted(a.split())), " ".join(sorted(b.split()))
    return difflib.SequenceMatcher(None, ta, tb).ratio()


def norm_id(v):
    s = str(v if v is not None else "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s.lower()


def attendance_totals(codes, cmap=None):
    """codes: list of day codes. Returns dict with P, H, OFF, A, TPD, days_entered."""
    cmap = cmap or DEFAULT_CODE_MAP
    cnt = {}
    tpd = 0.0
    for c in codes:
        c = norm_code(c)
        if not c:
            continue
        cnt[c] = cnt.get(c, 0) + 1
        tpd += cmap.get(c, 0)
    present = cnt.get("P", 0) + 0.5 * cnt.get("P/2", 0) + 2 * cnt.get("PP", 0) + 1.5 * cnt.get("PP/2", 0)
    return {"P": present, "H": cnt.get("H", 0), "OFF": cnt.get("OFF", 0), "L": cnt.get("L", 0),
            "A": cnt.get("A", 0), "TPD": tpd, "entered": sum(cnt.values())}


class Cfg:
    """All rates in force for one month, read from the Compliance Master and Settings."""

    def __init__(self, ym):
        self.ym = ym
        self.start, self.end, self.days = month_bounds(ym)
        on = self.end
        self.profile = get_setting("calc_profile", "sheet")
        self.divisor = float(get_setting("divisor", "30"))
        self.sheet_pf_ceiling = float(get_setting("sheet_pf_ceiling", "15000"))
        a, b, c = [float(v) for v in get_setting("leave_enc_params", "26,18,12").split(",")]
        self.leave_params = (a, b, c)
        self.esi_exclude = [s.strip() for s in get_setting("esi_exclude_heads", "").split(",") if s.strip()]
        p = lambda k, d=0.0: float(get_param(k, on, d))
        self.pf_emp = p("pf_emp_rate", 12)
        self.pf_er = p("pf_er_total_rate", 13)
        self.esi_emp = p("esi_emp_rate", 0.75)
        self.esi_er = p("esi_er_rate", 3.25)
        self.esi_ceiling = p("esi_ceiling", 21000)
        self.lwf_pct = p("lwf_emp_pct", 0.2)
        self.lwf_cap = p("lwf_emp_cap", 35)
        self.lwf_mult = p("lwf_er_multiple", 2)
        self.ins_pct = p("insurance_pct", 4)
        self.bonus_pct = p("bonus_min_pct", 8.33)
        self.floor_pct = p("wage_floor_pct", 50)
        self.ot_mult = float(get_setting("sheet_ot_multiple", "1")) if self.profile == "sheet" else p("ot_multiple_law", 2)
        self.pf_series = param_series("pf_ceiling") or [(dt.date(2000, 1, 1), 15000.0)]

    def pf_capped(self, wage):
        """PF wage after the ceiling. 'law' profile prorates a month that straddles a ceiling change."""
        if self.profile == "sheet":
            return min(wage, self.sheet_pf_ceiling)
        total = 0.0
        for i in range(self.days):
            d = self.start + dt.timedelta(days=i)
            ceil = self.pf_series[0][1]
            for eff, v in self.pf_series:
                if eff <= d:
                    ceil = v
            total += min(wage, ceil)
        return total / self.days

    def esi_round(self, v):
        return rnd(v) if self.profile == "sheet" else math.ceil(v - 1e-9)


def parse_extras(text):
    """'Special Allowance=45000; LTA=1750; Ded:Income tax=1000' -> (earnings dict, deductions dict)."""
    earn, ded = {}, {}
    if not text:
        return earn, ded
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            text = ";".join(f"{k}={v}" for k, v in obj.items())
    except Exception:
        pass
    for part in re.split(r"[;\n]", str(text)):
        if "=" in part:
            k, v = part.split("=", 1)
            k = k.strip()
            if k.lower().startswith("ded:"):
                ded[k[4:].strip()] = num(v)
            elif k:
                earn[k] = num(v)
    return earn, ded


def resolve_earnings(row, cfg):
    """Monthly earning heads for one agreement/employee row (dict). Auto-fills leave and bonus."""
    basic = num(row.get("basic"))
    e = {HEAD_BASIC: basic, HEAD_HRA: num(row.get("hra"))}
    if int(num(row.get("auto_lb"), 1)):
        a, b, c = cfg.leave_params
        e[HEAD_LEAVE] = rnd(basic / a * b / c)
        e[HEAD_BONUS] = rnd(basic * cfg.bonus_pct / 100)
    else:
        e[HEAD_LEAVE], e[HEAD_BONUS] = num(row.get("leave_enc")), num(row.get("bonus"))
    e[HEAD_OTHER] = num(row.get("other"))
    ex, ded = parse_extras(row.get("extras"))
    e.update(ex)
    return e, ded


def stat_wages(earn, cfg):
    """(PF wage, ESI wage) for a set of earning heads."""
    basic = earn.get(HEAD_BASIC, 0.0)
    if cfg.profile == "sheet":
        return basic, basic
    rem = sum(earn.values())
    pf_w = max(basic, rem * cfg.floor_pct / 100.0)
    esi_w = sum(v for k, v in earn.items() if k not in cfg.esi_exclude)
    return pf_w, esi_w


def agreement_breakup(row, ym, agency_pct=6.0):
    """Salary break-up per head per month, as in the 'Technical Staff' sheet."""
    cfg = Cfg(ym)
    earn, ded = resolve_earnings(row, cfg)
    gross = sum(earn.values())
    pf_w, esi_w = stat_wages(earn, cfg)
    pf_on, esi_on = int(num(row.get("pf_applicable"), 1)), int(num(row.get("esi_applicable"), 1))
    emp_pf = cfg.pf_emp / 100 * cfg.pf_capped(pf_w) if pf_on else 0.0
    esi_ok = bool(esi_on and esi_w <= cfg.esi_ceiling)
    emp_esic = cfg.esi_round(esi_w * cfg.esi_emp / 100) if esi_ok else 0
    lwf = min(gross * cfg.lwf_pct / 100, cfg.lwf_cap)
    other_ded = sum(ded.values())
    cash = gross - emp_pf - emp_esic - lwf - other_ded
    er_esic = cfg.esi_round(esi_w * cfg.esi_er / 100) if esi_ok else 0
    er_pf = cfg.pf_er / 100 * cfg.pf_capped(pf_w) if pf_on else 0.0
    er_lwf = lwf * cfg.lwf_mult
    insurance = cfg.esi_ceiling * cfg.ins_pct / 100 if (int(num(row.get("insurance_on"), 1)) and not esi_ok) else 0.0
    uniform = num(row.get("uniform"), 300)
    grand = gross + er_esic + er_pf + er_lwf + insurance + uniform
    agency = rnd(grand * agency_pct / 100)
    out = dict(earn)
    out.update({"Gross": gross, "Employee PF": emp_pf, "Employee ESIC": emp_esic, "Employee LWF": lwf, "Other deductions": other_ded,
                "Cash in hand": cash, "Employer ESIC": er_esic, "Employer PF": er_pf, "Employer LWF": er_lwf,
                "Insurance": insurance, "Uniform": uniform, "Grand total": grand, "Agency charge": agency, "CTC": grand + agency})
    return out


def tpd_for(codes, cmap=None):
    return attendance_totals(codes, cmap)["TPD"]


def wage_for_employee(rate_row, tpd, ot_days, ym):
    """Wage sheet 'as per audit' for one employee. rate_row = agreement-style dict of MONTHLY rates."""
    cfg = Cfg(ym)
    full, ded_fixed = resolve_earnings(rate_row, cfg)
    div = cfg.divisor
    earned = {k: v / div * tpd for k, v in full.items()}
    gross = sum(earned.values())
    pf_w, esi_w_e = stat_wages(earned, cfg)
    _, esi_w_full = stat_wages(full, cfg)
    pf_on, esi_on = int(num(rate_row.get("pf_applicable"), 1)), int(num(rate_row.get("esi_applicable"), 1))
    emp_pf = cfg.pf_emp / 100 * cfg.pf_capped(pf_w) if pf_on else 0.0
    esi_ok = bool(esi_on and esi_w_full <= cfg.esi_ceiling)
    emp_esic = (esi_w_e * cfg.esi_emp / 100 if cfg.profile == "sheet" else cfg.esi_round(esi_w_e * cfg.esi_emp / 100)) if esi_ok else 0.0
    if gross <= 0:
        lwf = 0.0
    else:
        lwf = cfg.lwf_cap if cfg.profile == "sheet" else min(gross * cfg.lwf_pct / 100, cfg.lwf_cap)
    other = sum(ded_fixed.values())
    ded = emp_pf + emp_esic + lwf + other
    net = gross - ded
    ot_amt = gross / div * num(ot_days) * cfg.ot_mult if gross else 0.0
    return {"earned": earned, "rates": full, "gross_earned": gross, "emp_pf": emp_pf, "emp_esic": emp_esic, "emp_lwf": lwf,
            "other_ded": other, "deductions": ded, "net": net, "ot_amount": ot_amt, "payable": net + ot_amt,
            "pf_expected": emp_pf * 2, "esi_ok": esi_ok, "pf_wage": pf_w}


# ----- lookups used by the wage sheet ---------------------------------------------
def agreement_rows(unit_id, ym):
    """Latest agreement row per designation in force at the end of the month."""
    end = month_bounds(ym)[1].isoformat()
    rows = q("SELECT * FROM agreement WHERE unit_id=? ORDER BY effective_from", (unit_id,))
    best = {}
    for r in rows:
        key = norm_name(r["designation"])
        if (r["effective_from"] or "0000") <= end or key not in best:
            if key not in best or (r["effective_from"] or "0000") <= end:
                best[key] = r
    return best


def find_agreement(designation, best):
    key = norm_name(designation)
    if key in best:
        return best[key]
    scored = sorted(((name_sim(key, k), k) for k in best), reverse=True)
    if scored and scored[0][0] >= 0.75:
        return best[scored[0][1]]
    return None


def match_employee(code, name, emps):
    """emps: list of employee dicts. Match by ID first, then fuzzy name."""
    cid = norm_id(code)
    if cid:
        for e in emps:
            if norm_id(e.get("emp_code")) == cid:
                return e
    best, score = None, 0.0
    for e in emps:
        s = name_sim(name, e.get("name"))
        if s > score:
            best, score = e, s
    return best if score >= 0.85 else None


def month_attendance(unit_id, audit_id, month):
    rows = q("SELECT * FROM attendance WHERE unit_id=? AND audit_id=? AND month=? ORDER BY id", (unit_id, audit_id, month))
    for r in rows:
        r["codes_list"] = json.loads(r["codes"] or "[]")
    return rows


def build_wage_sheet(unit_id, audit_id, month):
    """Wage sheet as per audit for one month. Returns a DataFrame (one row per attendance row)."""
    att = month_attendance(unit_id, audit_id, month)
    emps = q("SELECT * FROM employees WHERE unit_id=?", (unit_id,))
    best = agreement_rows(unit_id, month)
    cmap = code_map()
    out = []
    for a in att:
        e = match_employee(a["emp_code"], a["name"], emps)
        desig = a["designation"] or (e or {}).get("designation") or ""
        ag = find_agreement(desig, best) or (find_agreement(e["designation"], best) if e else None)
        rate = None
        if e and e.get("salary_json"):
            try:
                sj = json.loads(e["salary_json"])
                rate = {"basic": sj.get(HEAD_BASIC, 0), "hra": sj.get(HEAD_HRA, 0), "auto_lb": 0,
                        "leave_enc": sj.get(HEAD_LEAVE, 0), "bonus": sj.get(HEAD_BONUS, 0), "other": sj.get(HEAD_OTHER, 0),
                        "extras": ";".join(f"{k}={v}" for k, v in sj.items() if k not in (HEAD_BASIC, HEAD_HRA, HEAD_LEAVE, HEAD_BONUS, HEAD_OTHER)),
                        "pf_applicable": e.get("pf_applicable", 1), "esi_applicable": e.get("esi_applicable", 1),
                        "uniform": (ag or {}).get("uniform", 300), "insurance_on": (ag or {}).get("insurance_on", 1)}
            except Exception:
                rate = None
        if rate is None and ag:
            rate = dict(ag)
            if e:
                rate["pf_applicable"] = e.get("pf_applicable", 1)
                rate["esi_applicable"] = e.get("esi_applicable", 1)
        t = attendance_totals(a["codes_list"], cmap)
        row = {"emp_code": a["emp_code"], "name": a["name"], "designation": desig, "P": t["P"], "H": t["H"], "W/O": t["OFF"],
               "A": t["A"], "TPD": t["TPD"], "OT days": num(a["ot_days"]), "rate_found": rate is not None,
               "in_master": e is not None}
        if rate is not None:
            w = wage_for_employee(rate, t["TPD"], a["ot_days"], month)
            row.update({"Monthly rate": sum(w["rates"].values()), "Basic rate": w["rates"].get(HEAD_BASIC, 0),
                        "Earned gross": w["gross_earned"], "Employee PF": w["emp_pf"], "Employee ESIC": w["emp_esic"],
                        "Employee LWF": w["emp_lwf"], "Other deductions": w["other_ded"], "Deductions": w["deductions"],
                        "Net salary": w["net"], "OT amount": w["ot_amount"], "Payable": w["payable"],
                        "PF expected (challan)": w["pf_expected"], "rates_json": json.dumps(w["rates"]),
                        "earned_json": json.dumps(w["earned"]), "skill": rate.get("skill") or (e or {}).get("skill") or "Skilled",
                        "pf_wage": w["pf_wage"], "esi_ok": w["esi_ok"]})
        out.append(row)
    cols = ["emp_code", "name", "designation", "P", "H", "W/O", "A", "TPD", "OT days", "Monthly rate", "Basic rate", "Earned gross",
            "Employee PF", "Employee ESIC", "Employee LWF", "Other deductions", "Deductions", "Net salary", "OT amount", "Payable",
            "PF expected (challan)", "rate_found", "in_master", "rates_json", "earned_json", "skill", "pf_wage", "esi_ok"]
    df = pd.DataFrame(out)
    for c in cols:
        if c not in df.columns:
            df[c] = 0 if c not in ("emp_code", "name", "designation", "rates_json", "earned_json", "skill") else ""
    return df[cols]


# ----- comparison: audit vs vendor wage sheet vs bank ------------------------------
def _match_rows(ws, other_rows, tol=0.85):
    """For each other-row return the index of the matching ws row (by ID then name) or None."""
    idx_by_id = {}
    for i, r in ws.iterrows():
        k = norm_id(r["emp_code"])
        if k:
            idx_by_id.setdefault(k, i)
    res = []
    for o in other_rows:
        k = norm_id(o.get("emp_code"))
        m = idx_by_id.get(k) if k else None
        if m is None:
            best, sc = None, 0.0
            for i, r in ws.iterrows():
                s = name_sim(o.get("name"), r["name"])
                if s > sc:
                    best, sc = i, s
            m = best if sc >= tol else None
        res.append(m)
    return res


def build_comparison(unit_id, audit_id, month, ws):
    vw = q("SELECT * FROM vendor_wages WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    bk = q("SELECT * FROM bank_payments WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    df = ws[["emp_code", "name", "designation", "TPD", "OT days", "Net salary", "OT amount", "Payable", "PF expected (challan)"]].copy()
    df = df.rename(columns={"TPD": "Audit days", "Net salary": "Audit net", "OT amount": "Audit OT", "Payable": "Audit payable",
                            "PF expected (challan)": "PF expected"})
    for c in ("Vendor days", "Vendor net", "Vendor OT", "Vendor total", "PF deposited", "Bank paid"):
        df[c] = float("nan")
    for o, m in zip(vw, _match_rows(ws, vw)):
        if m is not None:
            df.loc[m, "Vendor days"] = num(o["paid_days"])
            df.loc[m, "Vendor net"] = num(o["net"])
            df.loc[m, "Vendor OT"] = num(o["ot_paid"])
            df.loc[m, "Vendor total"] = num(o["net"]) + num(o["ot_paid"])
            df.loc[m, "PF deposited"] = num(o["pf_deposited"])
    unmatched_bank = []
    for o, m in zip(bk, _match_rows(ws, bk)):
        if m is None:
            unmatched_bank.append(o)
        else:
            cur = df.loc[m, "Bank paid"]
            df.loc[m, "Bank paid"] = (0 if pd.isna(cur) else cur) + num(o["amount"])
    df["Vendor - Audit"] = df["Vendor total"] - df["Audit payable"]
    df["Bank - Audit"] = df["Bank paid"] - df["Audit payable"]
    df["PF deposited - expected"] = df["PF deposited"] - df["PF expected"]
    return df, unmatched_bank, vw, bk


# ----- audit flags ------------------------------------------------------------------
def build_flags(unit_id, audit_id, month, ws, cmp_df, unmatched_bank, bank_rows, tol=1.0):
    """Return a DataFrame of audit flags: Severity, Category, Employee, Detail, Amount."""
    fl = []

    def add(sev, cat, emp, detail, amt=0.0):
        fl.append({"Severity": sev, "Category": cat, "Employee": emp, "Detail": detail, "Amount": round(float(amt), 2)})

    cfg = Cfg(month)
    att = month_attendance(unit_id, audit_id, month)
    emps = q("SELECT * FROM employees WHERE unit_id=?", (unit_id,))
    # duplicates
    seen = {}
    for e in emps:
        k = norm_id(e["emp_code"])
        if k:
            seen.setdefault(k, []).append(e)
    for k, lst in seen.items():
        if len(lst) > 1:
            add("High", "Duplicate employee ID", lst[0]["name"], f"ID {k} appears {len(lst)} times (" + ", ".join(str(x_['designation']) for x_ in lst) + ")")
    codes_seen = {}
    for a in att:
        k = norm_id(a["emp_code"])
        if k:
            codes_seen[k] = codes_seen.get(k, 0) + 1
    for k, n in codes_seen.items():
        if n > 1:
            add("High", "Duplicate attendance row", k, f"Employee ID {k} has {n} attendance rows in {month}")
    # rate / master / strength
    for _, r in ws.iterrows():
        if not r["rate_found"]:
            add("High", "No agreement rate", r["name"], f"No agreement pay scale found for designation '{r['designation']}'")
        if not r["in_master"]:
            add("Medium", "Not in employee master", r["name"], "Attendance row has no employee record")
        if r["TPD"] > cfg.days:
            add("High", "Paid days above calendar", r["name"], f"{r['TPD']:.1f} paid days in a month of {cfg.days} days")
        if r["rate_found"]:
            mw = get_param(f"min_wage_{str(r['skill']).lower()}", cfg.end)
            if mw and r["Basic rate"] and r["Basic rate"] < mw - 0.5:
                add("High", "Below minimum wage", r["name"], f"Basic Rs {r['Basic rate']:,.0f} is below the {r['skill']} minimum wage Rs {mw:,.2f}", mw - r["Basic rate"])
            if cfg.profile == "law" and r["Monthly rate"]:
                if r["Basic rate"] < r["Monthly rate"] * cfg.floor_pct / 100 - 0.5:
                    add("Medium", "Wage definition 50% rule", r["name"], f"Basic+DA is below {cfg.floor_pct:.0f}% of remuneration; wages are taken as {cfg.floor_pct:.0f}% for PF and bonus")
    agr = agreement_rows(unit_id, month)
    day_count = max((len(a["codes_list"]) for a in att), default=0)
    for d in range(day_count):
        per = {}
        for a in att:
            if d < len(a["codes_list"]) and norm_code(a["codes_list"][d]) in ("P", "PP", "P/2"):
                per[norm_name(a["designation"])] = per.get(norm_name(a["designation"]), 0) + 1
        for des, n in per.items():
            ag = agr.get(des) or find_agreement(des, agr)
            if ag and n > num(ag["sanctioned"]) + 1e-9:
                add("Medium", "Present above sanctioned strength", des, f"Day {d + 1}: {n} present against {num(ag['sanctioned']):.0f} sanctioned")
    # copy-pasted attendance
    pats = {}
    for a in att:
        s = "|".join(norm_code(c) for c in a["codes_list"])
        if s.count("P") >= 10:
            pats.setdefault(s, []).append(a["name"])
    for s, names in pats.items():
        if len(names) >= 3:
            add("Medium", "Identical attendance pattern", ", ".join(names[:4]), f"{len(names)} employees have exactly the same attendance")
    # comparison flags
    for _, r in cmp_df.iterrows():
        nm = r["name"]
        if not pd.isna(r["Vendor days"]):
            if r["Vendor days"] > r["Audit days"] + 0.01:
                add("High", "Paid for absent days", nm, f"Vendor wage sheet shows {r['Vendor days']:.1f} days against {r['Audit days']:.1f} on attendance",
                    (r["Vendor days"] - r["Audit days"]) * (r["Audit payable"] / max(r["Audit days"], 1)))
            elif r["Vendor days"] < r["Audit days"] - 0.01:
                add("Medium", "Short days paid", nm, f"Vendor wage sheet shows {r['Vendor days']:.1f} days against {r['Audit days']:.1f} on attendance")
        if not pd.isna(r["Vendor total"]) and abs(r["Vendor - Audit"]) > tol:
            add("High" if r["Vendor - Audit"] < 0 else "Medium", "Vendor wage differs from audit", nm,
                f"Vendor total Rs {r['Vendor total']:,.0f} vs audit Rs {r['Audit payable']:,.0f}", abs(r["Vendor - Audit"]))
        if not pd.isna(r["Bank paid"]) and abs(r["Bank - Audit"]) > tol:
            add("High" if r["Bank - Audit"] < 0 else "Medium", "Bank payment differs from payable", nm,
                f"Bank Rs {r['Bank paid']:,.0f} vs payable Rs {r['Audit payable']:,.0f}", abs(r["Bank - Audit"]))
        elif pd.isna(r["Bank paid"]) and len(bank_rows) > 0:
            add("High", "No bank payment found", nm, f"No bank transfer matched; payable Rs {r['Audit payable']:,.0f}", r["Audit payable"])
        if not pd.isna(r["PF deposited"]) and r["PF deposited"] < r["PF expected"] - tol:
            add("High", "PF short deposited", nm, f"PF deposited Rs {r['PF deposited']:,.0f} vs expected Rs {r['PF expected']:,.0f}", r["PF expected"] - r["PF deposited"])
        if not pd.isna(r["Vendor OT"]) and abs(r["Vendor OT"] - r["Audit OT"]) > tol:
            add("Medium", "Overtime differs", nm, f"OT paid Rs {r['Vendor OT']:,.0f} vs audit Rs {r['Audit OT']:,.0f}", abs(r["Vendor OT"] - r["Audit OT"]))
    for o in unmatched_bank:
        add("High", "Bank payee not on muster", o["name"], f"Payment Rs {num(o['amount']):,.0f} to a name or ID not in the attendance", num(o["amount"]))
    accts = {}
    for o in bank_rows:
        k = str(o.get("account") or "").strip()
        if k:
            accts.setdefault(k, []).append(o["name"])
    for k, names in accts.items():
        if len(names) > 1 and len(set(norm_name(n) for n in names)) > 1:
            add("High", "Same account for two employees", ", ".join(names[:3]), f"Account {k} appears against different names")
    out = pd.DataFrame(fl, columns=["Severity", "Category", "Employee", "Detail", "Amount"])
    order = {"High": 0, "Medium": 1, "Low": 2}
    return out.sort_values("Severity", key=lambda s: s.map(order)).reset_index(drop=True) if len(out) else out


def build_billing(unit_id, audit_id, month, ws, agency_pct, gst_pct):
    """Compare invoice lines with the correct billing built from attendance x agreement CTC."""
    inv = q("SELECT * FROM invoice_lines WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    best = agreement_rows(unit_id, month)
    div = float(get_setting("divisor", "30"))
    exp = ws[["emp_code", "name", "designation", "TPD"]].copy()
    exp["Expected (ex-GST)"] = 0.0
    for i, r in ws.iterrows():
        ag = find_agreement(r["designation"], best)
        if ag is not None:
            b = agreement_breakup(ag, month, agency_pct)
            ctc = num(ag.get("ctc")) or b["CTC"]                 # agreed price schedule (Annexure B) wins over the computed CTC
            exp.loc[i, "Expected (ex-GST)"] = ctc / div * r["TPD"]
    exp["Billed"] = 0.0
    exp["Billed days"] = 0.0
    extra = []
    matches = _match_rows(exp, inv) if inv else []
    named = any(norm_name(o.get("name")) for o in inv)
    for o, m in zip(inv, matches):
        if named and m is not None:
            exp.loc[m, "Billed"] += num(o["amount"])
            exp.loc[m, "Billed days"] += num(o["days"])
        else:
            extra.append(o)
    exp["Excess billed"] = exp["Billed"] - exp["Expected (ex-GST)"]
    unmatched = pd.DataFrame([{"Line": (o.get("name") or o.get("designation")), "Designation": o.get("designation"), "Rate": o.get("rate"),
                               "Days": o.get("days"), "Amount": o.get("amount")} for o in extra])
    tot_exp, tot_bill = exp["Expected (ex-GST)"].sum(), exp["Billed"].sum() + (unmatched["Amount"].sum() if len(unmatched) else 0)
    summ = {"Expected billing (ex-GST)": tot_exp, "Billed (ex-GST)": tot_bill, "Excess billed": tot_bill - tot_exp,
            "Expected GST": tot_exp * gst_pct / 100, "GST on billed": tot_bill * gst_pct / 100}
    return exp, unmatched, summ


def risk_rating(pct):
    return "High" if pct >= 5 else ("Medium" if pct >= 2 else "Low")


def build_summary(ws, cmp_df, flags, billing_summ):
    audit_total = float(ws["Payable"].sum()) if len(ws) else 0.0
    short = float((-cmp_df["Bank - Audit"]).clip(lower=0).sum()) if "Bank - Audit" in cmp_df and len(cmp_df) else 0.0
    vshort = float((-cmp_df["Vendor - Audit"]).clip(lower=0).sum()) if "Vendor - Audit" in cmp_df and len(cmp_df) else 0.0
    pfs = float((-cmp_df["PF deposited - expected"]).clip(lower=0).sum()) if "PF deposited - expected" in cmp_df and len(cmp_df) else 0.0
    excess = max(float(billing_summ.get("Excess billed", 0.0)), 0.0)
    base = max(billing_summ.get("Billed (ex-GST)", 0.0), audit_total, 1.0)
    pct = (max(short, vshort) + pfs + excess) / base * 100
    return {"Audit payable (net + OT)": audit_total, "Short paid to workers (bank vs audit)": short,
            "Vendor wage sheet below audit": vshort, "Statutory shortfall (PF)": pfs, "Excess billed": excess,
            "Total variance": max(short, vshort) + pfs + excess, "Variance % of billing": pct, "Risk rating": risk_rating(pct),
            "Flags (High)": int((flags["Severity"] == "High").sum()) if len(flags) else 0,
            "Flags (all)": int(len(flags))}


# ----- agreed CTC (price schedule) helpers ---------------------------------------------
def solve_basic_for_ctc(row, ym, agency_pct, target_ctc, lo=0.0, hi=200000.0):
    """Find the Basic + DA that makes the break-up CTC equal the agreed CTC (all other heads of `row` kept)."""
    r = dict(row)
    for _ in range(60):
        mid = (lo + hi) / 2
        r["basic"] = mid
        if agreement_breakup(r, ym, agency_pct)["CTC"] < target_ctc:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 2)


def parse_price_text(text):
    """Lines like 'Technical Supervisor  3  28,213  84,639' or 'Electrician, 5, 23863' -> DataFrame(designation, nos, ctc)."""
    rows = []
    for ln in text.splitlines():
        ln = ln.strip()
        if "|" in ln:                                                       # OCR often adds cell borders and stray marks
            parts = [t.strip() for t in ln.split("|") if t.strip()]
            parts = [t for t in parts if len(t) > 3 or re.search(r"\d", t)]
            ln = " ".join(parts)
        ln = re.sub(r"^[\[\]{}()_~`'\" ]+|(?<=^)\d?\s*[\[\]{}_](?=\s*[A-Za-z])", "", ln).strip()
        if not ln or re.match(r"^(sub\s*total|total|grand|s\.?\s*no|category|man\s*power|management)", ln, re.I):
            continue
        ln = re.sub(r"^\d{1,2}[.)]?\s+(?=[A-Za-z])", "", ln)             # drop a leading serial number
        ln = re.sub(r"\b(each|nos?\.?|unit)\b", " ", ln, flags=re.I).strip()
        m = re.match(r"^([A-Za-z][A-Za-z0-9 /&.\-]*?)[\s,;|\t]+([\d][\d,\s.]*)$", ln)
        if not m:
            continue
        name = m.group(1).strip(" -,:")
        nums = [float(v.replace(",", "")) for v in re.findall(r"\d[\d,]*\.?\d*", m.group(2))]
        nums = [n for n in nums if n > 0]
        if not name or not nums or re.fullmatch(r"(each|nos|unit)", name, re.I):
            continue
        nos, ctc = 1.0, nums[0]
        if len(nums) >= 3 and abs(nums[0] * nums[1] - nums[2]) <= 1:      # nos x cost = total per month
            nos, ctc = nums[0], nums[1]
        elif len(nums) >= 2 and nums[0] >= 1000 and abs(nums[1] / nums[0] - round(nums[1] / nums[0])) < 0.002 and 1 <= round(nums[1] / nums[0]) <= 500:
            nos, ctc = float(round(nums[1] / nums[0])), nums[0]         # cost, total (OCR dropped the Nos column)
        elif len(nums) >= 2 and nums[0] < 100:
            nos, ctc = nums[0], nums[1]
        rows.append({"designation": name, "nos": nos, "ctc": ctc})
    out, seen = [], []
    for r in rows:                                    # several OCR passes repeat lines: keep the first of each designation
        key = norm_name(r["designation"])
        if any(name_sim(key, k) >= 0.85 for k in seen):
            continue
        seen.append(key)
        out.append(r)
    return pd.DataFrame(out, columns=["designation", "nos", "ctc"])


# ----- final calculation: short / excess payment and recovery -----------------------------
def build_recovery(ws, cmp_df, stat_df, bsum, basis="auto", tol=1.0):
    """Per-employee final calculation. Returns (detail DataFrame, summary dict).
    basis: 'bank' | 'vendor' | 'auto' (bank when any bank payment matched, else the vendor wage sheet)."""
    df = cmp_df.copy()
    has_bank = bool(df["Bank paid"].notna().any()) if "Bank paid" in df else False
    use = ("bank" if has_bank else "vendor") if basis == "auto" else basis
    paid = df["Bank paid"] if use == "bank" else df["Vendor total"]
    have = paid.notna()
    out = pd.DataFrame({"Emp code": df["emp_code"], "Name": df["name"], "Designation": df["designation"],
                        "Audit days": df["Audit days"], "Vendor days": df["Vendor days"],
                        "Payable as per audit": df["Audit payable"].round(0),
                        "Vendor wage sheet": df["Vendor total"], "Bank paid": df["Bank paid"],
                        "Actually paid": paid})
    diff = (out["Actually paid"] - out["Payable as per audit"]).where(have)
    out["Short paid"] = (-diff).clip(lower=0).where(have, 0.0).round(0)
    out["Excess paid"] = diff.clip(lower=0).where(have, 0.0).round(0)
    out.loc[out["Short paid"] < tol, "Short paid"] = 0.0
    out.loc[out["Excess paid"] < tol, "Excess paid"] = 0.0
    out["No payment evidence"] = ~have
    out.loc[~have, "Short paid"] = out.loc[~have, "Payable as per audit"]
    out["PF as per audit"] = df["PF expected"].round(0)
    out["PF deposited"] = df["PF deposited"]
    pfd = (df["PF expected"] - df["PF deposited"]).where(df["PF deposited"].notna())
    out["PF short"] = pfd.clip(lower=0).fillna(0.0).round(0)
    out.loc[out["PF short"] < tol, "PF short"] = 0.0
    rem = []
    for _, r in out.iterrows():
        t = []
        if r["No payment evidence"]:
            t.append("payment proof not available")
        if r["Short paid"] and not r["No payment evidence"]:
            t.append("short paid")
        if r["Excess paid"]:
            t.append("paid in excess")
        if r["PF short"]:
            t.append("PF short deposited")
        rem.append("; ".join(t))
    out["Remark"] = rem
    s = {"Employees audited": int(len(out)),
         "Net payable as per audit": float(out["Payable as per audit"].sum()),
         "Amount actually paid (" + use + ")": float(out.loc[have.values, "Actually paid"].sum()) if len(out) else 0.0,
         "Short paid (positive figures only)": float(out["Short paid"].sum()),
         "Excess paid (positive figures only)": float(out["Excess paid"].sum()),
         "Net difference": float(out["Short paid"].sum() - out["Excess paid"].sum()),
         "Employees short paid": int((out["Short paid"] > 0).sum()),
         "Employees without payment proof": int(out["No payment evidence"].sum()),
         "PF as per audit": float(out["PF as per audit"].sum()),
         "PF as per vendor / ECR": float(out["PF deposited"].sum(skipna=True)),
         "PF short deposited": float(out["PF short"].sum()),
         "Excess billing": max(float(bsum.get("Excess billed", 0.0)), 0.0),
         "basis": use}
    s["Recoverable from vendor"] = s["Short paid (positive figures only)"] + s["PF short deposited"] + s["Excess billing"]
    return out, s


# =====================================================================================
# 3. FILE READERS  (Excel / CSV / Word / PDF / scanned image) and EXPORTS
# =====================================================================================
WEEKDAYS = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"}
def is_name_header(c):
    t = str(c).strip().lower()
    if not t or re.search(r"father|husband|guardian|bank|account|company|vendor|designation|nominee", t):
        return False
    return bool(re.search(r"\bname\b|^employees?$|^staff$|^workers?$|^emp\.?$|^names?$", t))


class _NameMatcher:
    @staticmethod
    def search(c):
        return is_name_header(c)


NAME_RE = _NameMatcher()
ID_RE = re.compile(r"emp(loyee)?\.?\s*(id|code|no\.?|number)|^code$|^ecode$|^emp\s*id", re.I)
DESIG_RE = re.compile(r"designation|^post$|category", re.I)
VALID_CODES = {"P", "A", "OFF", "H", "L", "P/2", "PP", "PP/2"}
FIELD_SYNONYMS = {
    "emp_code": r"emp(loyee)?\.?\s*(id|code|no)|^code$|^ecode$|^id$",
    "name": r"^(?!.*(father|husband|guardian|bank|nominee|company)).*(name|beneficiary|payee|narration|particulars)",
    "designation": r"designation|^post$",
    "father": r"father|husband|guardian",
    "skill": r"skill",
    "doj": r"joining|doj",
    "dol": r"leaving|dol|exit",
    "uan": r"uan",
    "esic_no": r"esi.*(no|ip)|ip no",
    "weekly_off": r"weekly|week off|w/off",
    "shift": r"shift",
    "bank": r"bank name|^bank$",
    "account": r"account|a/c",
    "ifsc": r"ifsc",
    "mobile": r"mobile|phone|contact",
    "paid_days": r"paid days|^days|tpd|worked|total days",
    "gross": r"gross",
    "deductions": r"deduct",
    "net": r"^net|take home|cash in hand|net pay",
    "ot_paid": r"o/?t|overtime",
    "pf_deposited": r"\bpf\b|epf|provident",
    "amount": r"amount|paid|net|salary|debit|withdrawal|\bdr\b",
    "rate": r"rate",
    "days": r"days",
    "invoice_no": r"invoice",
    "utr": r"utr|ref(erence)?\s*(no|number)?|txn|transaction",
    "paid_on": r"date|paid on|value date",
    "basic": r"basic",
    "hra": r"hra",
}


def clean_cell(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


def clean_df(df):
    df = df.copy()
    for c in df.columns:
        df[c] = df[c].map(clean_cell)
    df.columns = range(df.shape[1])
    df = df.loc[~(df == "").all(axis=1)].reset_index(drop=True)
    return df


def ocr_image_text(data):
    if pytesseract is None or Image is None:
        raise RuntimeError("OCR needs pytesseract, Pillow and the Tesseract program. Install them, or upload Excel/PDF/Word instead.")
    try:
        return pytesseract.image_to_string(Image.open(io.BytesIO(data)), config="--psm 6")
    except Exception as ex:                                                  # Tesseract binary missing
        raise RuntimeError(f"OCR failed: {ex}. Is Tesseract installed?")


def ocr_available():
    if pytesseract is None or Image is None:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def ocr_pdf_page(page, resolution=200, table=False):
    """Normal OCR of one page. table=True runs several OCR passes (different resolution / layout modes), because dense tables
    are read differently by each pass; the caller merges the lines and removes duplicates."""
    if not table:
        return pytesseract.image_to_string(page.to_image(resolution=resolution).original, config="--psm 6")
    out = []
    for res, cfg in ((200, "--psm 6"), (300, "--psm 6"), (400, "--psm 6"), (300, "--psm 3")):
        out.append(pytesseract.image_to_string(page.to_image(resolution=res).original, config=cfg))
    return "\n".join(out)


def text_to_df(text):
    rows = [re.split(r"\s{2,}|\t|\|", ln.strip()) for ln in text.splitlines() if ln.strip()]
    w = max((len(r) for r in rows), default=1)
    return pd.DataFrame([r + [""] * (w - len(r)) for r in rows])


def read_tables(name, data):
    """Return a list of (label, DataFrame of strings) for any supported file."""
    ext = os.path.splitext(name)[1].lower()
    out = []
    if ext in (".xlsx", ".xlsm", ".xls"):
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
        out = [(str(k), clean_df(v)) for k, v in sheets.items() if v.shape[0] > 0]
    elif ext in (".csv", ".txt"):
        for enc in ("utf-8-sig", "latin-1"):
            try:
                txt = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        df = pd.read_csv(io.StringIO(txt), header=None, dtype=str, keep_default_na=False, engine="python", on_bad_lines="skip")
        out = [("csv", clean_df(df))]
    elif ext == ".docx":
        if python_docx is None:
            raise RuntimeError("python-docx is not installed.")
        d = python_docx.Document(io.BytesIO(data))
        for i, t in enumerate(d.tables, 1):
            rows = [[c.text.strip() for c in r.cells] for r in t.rows]
            w = max((len(r) for r in rows), default=0)
            if rows:
                out.append((f"table {i}", clean_df(pd.DataFrame([r + [""] * (w - len(r)) for r in rows]))))
    elif ext == ".pdf":
        if pdfplumber is None:
            raise RuntimeError("pdfplumber is not installed.")
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for pno, page in enumerate(pdf.pages, 1):
                tabs = page.extract_tables()
                for ti, t in enumerate(tabs, 1):
                    w = max((len(r) for r in t), default=0)
                    if t:
                        out.append((f"page {pno} table {ti}", clean_df(pd.DataFrame([[c or "" for c in r] + [""] * (w - len(r)) for r in t]))))
                if not tabs:                                                 # no table found: use text, or OCR for a scanned page
                    txt = page.extract_text() or ""
                    if len(txt.strip()) < 30 and pno <= 60 and ocr_available():
                        try:
                            txt = ocr_pdf_page(page)
                        except Exception:
                            pass
                    if txt.strip():
                        out.append((f"page {pno} text", clean_df(text_to_df(txt))))
    elif ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"):
        out = [("scan (OCR)", clean_df(text_to_df(ocr_image_text(data))))]
    else:
        raise RuntimeError(f"File type {ext} is not supported.")
    return out


def extract_text_pages(name, data, table_mode=False):
    ext = os.path.splitext(name)[1].lower()
    pages = []
    if ext == ".pdf" and pdfplumber:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, p in enumerate(pdf.pages, 1):
                t = p.extract_text() or ""
                if len(t.strip()) < 30 and i <= 60 and ocr_available():         # scanned page: read it with OCR
                    try:
                        t = ocr_pdf_page(p)
                    except Exception:
                        pass
                if table_mode and ocr_available():                         # second pass that keeps table rows together
                    try:
                        t += "\n" + ocr_pdf_page(p, table=True)
                    except Exception:
                        pass
                pages.append((i, t))
    elif ext == ".docx" and python_docx:
        d = python_docx.Document(io.BytesIO(data))
        pages.append((1, "\n".join(p.text for p in d.paragraphs)))
    elif ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        pages.append((1, ocr_image_text(data)))
    elif ext in (".txt", ".csv"):
        pages.append((1, data.decode("utf-8", "ignore")))
    return pages


CLAUSES = {
    "Manpower strength": r"strength|manpower|number of (staff|personnel|workers)|nos\.",
    "Wage / salary": r"wage|salary|remuneration|minimum wage",
    "Working hours / shift": r"working hours|shift|duty hours|hours of work",
    "Overtime": r"overtime|\bO\.?T\.?\b",
    "Bonus": r"bonus",
    "PF / ESI": r"provident fund|\bEPF\b|\bPF\b|\bESI\b|\bESIC\b",
    "Penalty / deduction": r"penalt|liquidated|deduction for|deficiency",
    "Termination": r"terminat",
    "Payment terms / interest": r"payment terms|invoice|within (forty|\d+)|interest @|per annum|\bp\.?a\b",
    "Management fee / agency mark-up": r"management fee|mark-?up|agency (fee|charge)",
    "Leave / holidays": r"privilege leave|casual leave|festival holiday|\bPL\b|\bCL\b",
    "Statutory compliance / labour law": r"statutory|labour law|minimum wage|gratuity|labour code",
}


def find_clauses(pages, per_topic=4):
    rows = []
    for topic, pat in CLAUSES.items():
        n = 0
        for pno, txt in pages:
            for para in re.split(r"\n\s*\n|(?<=\.)\s*\n", txt):
                if re.search(pat, para, re.I) and len(para.strip()) > 25:
                    rows.append({"Topic": topic, "Page": pno, "Text": " ".join(para.split())[:400]})
                    n += 1
                    if n >= per_topic:
                        break
            if n >= per_topic:
                break
    return pd.DataFrame(rows, columns=["Topic", "Page", "Text"])


def _is_day_header(h):
    s = str(h).strip().upper()
    if s in WEEKDAYS:
        return True
    if re.fullmatch(r"\d{1,2}", s) and 1 <= int(s) <= 31:
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) or re.fullmatch(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}", s):
        return True
    if re.fullmatch(r"[A-Z]{3}[ -]?\d{1,2}", s):
        return True
    return bool(re.fullmatch(r"\d{1,2}[-/ ]?[A-Z]{3}", s))


def parse_attendance(df):
    """Standardise any attendance grid. Returns (DataFrame, notes)."""
    notes = []
    g = df.reset_index(drop=True)
    hdr = None
    for i in range(min(len(g), 40)):                                # prefer a row that has a name column AND day columns
        row = list(g.iloc[i])
        if any(NAME_RE.search(str(c)) for c in row) and sum(_is_day_header(c) for c in row) >= 20:
            hdr = i
            break
    if hdr is None:                                                 # header may have an unreadable name cell: use the day columns
        for i in range(min(len(g), 40)):
            if sum(_is_day_header(c) for c in g.iloc[i]) >= 20:
                hdr = i
                break
    if hdr is None:
        for i in range(min(len(g), 40)):
            if any(NAME_RE.search(str(c)) for c in g.iloc[i]):
                hdr = i
                break
    if hdr is None:
        raise ValueError("Could not find a header row with an employee name column.")
    head = [str(c).strip() for c in g.iloc[hdr]]
    name_c = next((j for j, c in enumerate(head) if NAME_RE.search(c)), None)
    id_c = next((j for j, c in enumerate(head) if ID_RE.search(c)), None)
    des_c = next((j for j, c in enumerate(head) if DESIG_RE.search(c)), None)
    if name_c is None:                                              # name header unreadable: pick the column that holds many different names
        first_day = next((j for j, c in enumerate(head) if _is_day_header(c)), None)
        if first_day is None:
            raise ValueError("Could not find the employee-name column.")
        body = g.iloc[hdr + 1: hdr + 60]
        cand = []
        for j in range(first_day):
            vals = {str(v).strip() for v in body[j] if re.search(r"[A-Za-z]{3}", str(v)) and not re.search(r"(?i)^total", str(v).strip())}
            if j not in (id_c, des_c):
                cand.append((len(vals), -j, j))
        if not cand or max(cand)[0] < 3:
            raise ValueError("Could not find the employee-name column.")
        name_c = max(cand)[2]
        notes.append("The 'Name' header was not readable; the name column was picked from its contents. Please check it.")
    start = max([c for c in (name_c, id_c, des_c) if c is not None]) + 1
    day_cols = []
    j = start
    while j < len(head) and (_is_day_header(head[j]) or head[j] == ""):
        if head[j] != "":
            day_cols.append(j)
        j += 1
        if len(day_cols) >= 31:
            break
    if len(day_cols) < 20:                                          # fall back: detect by content
        body = g.iloc[hdr + 1: hdr + 40]
        cand = []
        for j in range(start, g.shape[1]):
            vals = [norm_code(v) for v in body[j] if str(v).strip()]
            if vals and sum(v in VALID_CODES for v in vals) / len(vals) >= 0.7 and not all(v in ("A", "P") and False for v in vals):
                cand.append(j)
        if len(cand) >= 20:
            day_cols = cand[:31]
            notes.append("Day columns were detected from the cell contents, not from the header.")
    if len(day_cols) < 20:
        raise ValueError(f"Found only {len(day_cols)} day columns; expected 28 to 31.")
    ot_c = None
    for j in range(day_cols[-1] + 1, len(head)):
        if head[j].strip().upper() in ("OT", "O/T", "OVERTIME", "OT DAYS"):
            ot_c = j
    rows = []
    for i in range(hdr + 1, len(g)):
        name = str(g.iloc[i, name_c]).strip()
        if not name or re.search(r"^(grand\s*)?total|^sub\s*total", name, re.I):
            if rows and not name:
                continue
            if name:
                break
            continue
        if re.fullmatch(r"[\d.]+", name):
            continue
        codes = [norm_code(g.iloc[i, j]) for j in day_cols]
        rows.append({"emp_code": norm_id(g.iloc[i, id_c]) if id_c is not None else "", "name": name,
                     "designation": str(g.iloc[i, des_c]).strip() if des_c is not None else "",
                     "codes": codes + [""] * (31 - len(codes)), "ot_days": num(g.iloc[i, ot_c]) if ot_c is not None else 0.0})
    out = pd.DataFrame([{"emp_code": r["emp_code"], "name": r["name"], "designation": r["designation"],
                         **{f"d{k + 1}": r["codes"][k] for k in range(31)}, "ot_days": r["ot_days"]} for r in rows])
    unknown = sorted({c for r in rows for c in r["codes"] if c and c not in VALID_CODES})
    if unknown:
        notes.append("Unrecognised codes (counted as absent unless you map them in Settings): " + ", ".join(unknown[:15]))
    return out, notes


def parse_ocr_attendance(text):
    """Best-effort: lines like '853341 Rajveer Singh P P OFF P ...' from OCR text."""
    rows = []
    for ln in text.splitlines():
        toks = [t for t in re.split(r"[\s|]+", ln.strip()) if t]
        codes = [norm_code(t) for t in toks if norm_code(t) in VALID_CODES]
        if len(codes) < 20:
            continue
        first_code = next(i for i, t in enumerate(toks) if norm_code(t) in VALID_CODES)
        head = toks[:first_code]
        emp = next((t for t in head if re.fullmatch(r"\d{3,}", t)), "")
        name = " ".join(t for t in head if not re.fullmatch(r"[\d.]+", t))
        rows.append({"emp_code": emp, "name": name, "designation": "", **{f"d{k + 1}": (codes[k] if k < len(codes) else "") for k in range(31)}, "ot_days": 0.0})
    return pd.DataFrame(rows), ["OCR is best-effort. Check every row in the review grid before accepting."]


def detect_header_row(df, must=("name",)):
    for i in range(min(len(df), 30)):
        row = " ".join(str(c).lower() for c in df.iloc[i])
        if all(m in row for m in must):
            return i
    return 0


def guess_mapping(headers, fields):
    used, mp = set(), {}
    for f in fields:
        pat = FIELD_SYNONYMS.get(f)
        mp[f] = None
        if not pat:
            continue
        for j, h in enumerate(headers):
            if j not in used and re.search(pat, str(h), re.I):
                mp[f] = j
                used.add(j)
                break
    return mp


def apply_mapping(df, header_row, mapping):
    body = df.iloc[header_row + 1:].reset_index(drop=True)
    out = pd.DataFrame({f: (body[j] if j is not None else "") for f, j in mapping.items()})
    return out.loc[~(out.astype(str).apply(lambda s: s.str.strip()) == "").all(axis=1)].reset_index(drop=True)


def save_document(client_id, unit_id, audit_id, month, doc_type, filename, data, note=""):
    """Store an uploaded file under client/vendor-service/period/type and log it. Returns the document id."""
    c = q1("SELECT name FROM clients WHERE id=?", (client_id,))
    u = q1("SELECT v.name vn, u.service FROM units u JOIN vendors v ON v.id=u.vendor_id WHERE u.id=?", (unit_id,)) if unit_id else None
    safe = lambda s: re.sub(r"[^A-Za-z0-9._ -]", "_", str(s))[:60].strip() or "x"
    folder = os.path.join(DOC_DIR, safe(c["name"] if c else "client"), safe(f"{u['vn']} - {u['service']}") if u else "general",
                          safe(month or "period"), safe(doc_type))
    os.makedirs(folder, exist_ok=True)
    base = safe(os.path.basename(filename))
    prev = q("SELECT COUNT(*) n FROM documents WHERE client_id=? AND filename=? AND IFNULL(unit_id,0)=IFNULL(?,0)", (client_id, base, unit_id))[0]["n"]
    path = os.path.join(folder, base if prev == 0 else f"v{prev + 1}_{base}")
    with open(path, "wb") as f:
        f.write(data)
    did = insert_row("documents", {"client_id": client_id, "unit_id": unit_id, "audit_id": audit_id, "month": month, "doc_type": doc_type,
                                   "filename": base, "path": path, "version": prev + 1, "uploaded_by": CUR["user"], "uploaded_at": now_s(), "note": note})
    log("upload", "document", did, "", f"{doc_type}: {base}")
    return did


# ----- saving parsed data -----------------------------------------------------------
def save_attendance(unit_id, audit_id, month, df, source_doc=None):
    x("DELETE FROM attendance WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    for _, r in df.iterrows():
        codes = [norm_code(r.get(f"d{k + 1}", "")) for k in range(31)]
        n = month_bounds(month)[2]
        codes = codes[:n]
        insert_row("attendance", {"unit_id": unit_id, "audit_id": audit_id, "month": month, "emp_code": norm_id(r["emp_code"]),
                                  "name": r["name"], "designation": r["designation"], "codes": json.dumps(codes),
                                  "ot_days": num(r.get("ot_days")), "source_doc": source_doc})
    log("save_attendance", "attendance", f"{unit_id}/{audit_id}/{month}", "", f"{len(df)} rows")


def save_mapped(table, unit_id, audit_id, month, df, source_doc=None):
    x(f"DELETE FROM {table} WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    for _, r in df.iterrows():
        d = {"unit_id": unit_id, "audit_id": audit_id, "month": month, "source_doc": source_doc}
        if table == "vendor_wages":
            d.update({"emp_code": norm_id(r.get("emp_code")), "name": r.get("name", ""), "paid_days": num(r.get("paid_days")), "gross": num(r.get("gross")),
                      "deductions": num(r.get("deductions")), "net": num(r.get("net")), "ot_paid": num(r.get("ot_paid")), "pf_deposited": num(r.get("pf_deposited"))})
        elif table == "bank_payments":
            d.update({"emp_code": norm_id(r.get("emp_code")), "name": r.get("name", ""), "account": str(r.get("account", "")).strip(),
                      "ifsc": str(r.get("ifsc", "")).strip(), "amount": num(r.get("amount")), "utr": str(r.get("utr", "")).strip(),
                      "paid_on": str(r.get("paid_on", "")).strip()})
        elif table == "invoice_lines":
            d.update({"invoice_no": r.get("invoice_no", ""), "name": r.get("name", ""), "designation": r.get("designation", ""),
                      "rate": num(r.get("rate")), "days": num(r.get("days")), "amount": num(r.get("amount"))})
        insert_row(table, d)
    log(f"save_{table}", table, f"{unit_id}/{audit_id}/{month}", "", f"{len(df)} rows")


def import_employees(unit_id, df, head_cols):
    """df: mapped employee fields. head_cols: {head name: column in df} for salary heads. Upsert by emp_code, else name+designation."""
    added = updated = 0
    for _, r in df.iterrows():
        name = str(r.get("name", "")).strip()
        if not name:
            continue
        code = norm_id(r.get("emp_code"))
        ex = q1("SELECT id FROM employees WHERE unit_id=? AND emp_code=?", (unit_id, code)) if code else \
            q1("SELECT id FROM employees WHERE unit_id=? AND lower(name)=? AND lower(IFNULL(designation,''))=?", (unit_id, name.lower(), str(r.get("designation", "")).strip().lower()))
        data = {"unit_id": unit_id, "emp_code": code, "name": name}
        for f in ("father", "designation", "doj", "dol", "uan", "esic_no", "weekly_off", "shift", "bank", "account", "ifsc", "mobile"):
            if f in df.columns and str(r.get(f, "")).strip():
                data[f] = str(r.get(f)).strip()
        sk = str(r.get("skill", "")).strip().capitalize() if "skill" in df.columns else ""
        if sk:
            data["skill"] = sk
        heads = {h: num(r.get(col)) for h, col in head_cols.items() if col in df.columns}
        if heads:
            data["salary_json"] = json.dumps(heads)
            data["salary_from"] = dt.date.today().isoformat()
        if ex:
            update_row("employees", ex["id"], {k: v for k, v in data.items() if k != "unit_id"})
            updated += 1
        else:
            insert_row("employees", data)
            added += 1
    log("import_employees", "employees", unit_id, "", f"{added} added, {updated} updated")
    return added, updated


# ----- Excel export (live formulas on the wage sheet) --------------------------------
def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def export_workbook(meta, ws, att_rows, agr_df, cmp_df, flags, bill_exp, bill_unm, summary, month, stat_df=None):
    if xlsxwriter is None:
        raise RuntimeError("xlsxwriter is not installed.")
    cfg = Cfg(month)
    bio = io.BytesIO()
    wb = xlsxwriter.Workbook(bio, {"in_memory": True, "nan_inf_to_errors": True})
    H = wb.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "white", "border": 1, "text_wrap": True, "valign": "vcenter"})
    N = wb.add_format({"num_format": "#,##0.00", "border": 1})
    T = wb.add_format({"border": 1})
    B = wb.add_format({"bold": True})
    TB = wb.add_format({"bold": True, "num_format": "#,##0.00", "border": 1, "top": 2})
    P = wb.add_format({"font_color": "#0000FF", "num_format": "#,##0.00", "border": 1})

    sh = wb.add_worksheet("Summary")
    sh.set_column(0, 0, 38)
    sh.set_column(1, 1, 30)
    r = 0
    for k, v in meta.items():
        sh.write(r, 0, k, B)
        sh.write(r, 1, v)
        r += 1
    r += 1
    sh.write(r, 0, "Result", B)
    r += 1
    for k, v in summary.items():
        sh.write(r, 0, k)
        sh.write(r, 1, v, N if isinstance(v, (int, float)) else T)
        r += 1

    def dump(name, df, widths=14, money=()):
        w = wb.add_worksheet(name)
        for j, c in enumerate(df.columns):
            w.write(0, j, str(c), H)
        for i, row in enumerate(df.itertuples(index=False), 1):
            for j, v in enumerate(row):
                if isinstance(v, float) and math.isnan(v):
                    w.write_blank(i, j, None, T)
                elif isinstance(v, (int, float)) and not isinstance(v, bool):
                    w.write_number(i, j, v, N)
                else:
                    w.write(i, j, str(v), T)
        w.set_column(0, len(df.columns), widths)
        w.freeze_panes(1, 2)
        return w

    dump("Agreement break-up", agr_df, 16)
    # attendance with live TPD formulas
    wa = wb.add_worksheet("Attendance")
    ndays = month_bounds(month)[2]
    heads_a = ["Emp ID", "Name", "Designation"] + [str(d) for d in range(1, ndays + 1)] + ["TPD (formula)", "OT days"]
    for j, c in enumerate(heads_a):
        wa.write(0, j, c, H)
    f0, f1 = _col(3), _col(2 + ndays)
    for i, a in enumerate(att_rows, 1):
        wa.write(i, 0, a["emp_code"], T)
        wa.write(i, 1, a["name"], T)
        wa.write(i, 2, a["designation"], T)
        for d in range(ndays):
            wa.write(i, 3 + d, norm_code(a["codes_list"][d]) if d < len(a["codes_list"]) else "", T)
        rng = f"{f0}{i + 1}:{f1}{i + 1}"
        fml = (f'=COUNTIF({rng},"P")+COUNTIF({rng},"H")+COUNTIF({rng},"OFF")+COUNTIF({rng},"L")'
               f'+0.5*COUNTIF({rng},"P/2")+2*COUNTIF({rng},"PP")+1.5*COUNTIF({rng},"PP/2")')
        wa.write_formula(i, 3 + ndays, fml, N)
        wa.write(i, 4 + ndays, num(a["ot_days"]), N)
    wa.set_column(0, 2, 18)
    wa.set_column(3, 4 + ndays, 5)
    wa.freeze_panes(1, 3)

    # wage sheet: live formulas under the 'sheet' profile
    ww = wb.add_worksheet("Wage Sheet (as per audit)")
    heads = []
    for rj in ws["rates_json"]:
        if rj:
            for k in json.loads(rj):
                if k not in heads:
                    heads.append(k)
    if HEAD_BASIC in heads:
        heads.remove(HEAD_BASIC)
        heads.insert(0, HEAD_BASIC)
    params = [("Divisor (days)", cfg.divisor), ("PF wage ceiling (Rs)", cfg.sheet_pf_ceiling), ("Employee PF %", cfg.pf_emp),
              ("Employee ESIC %", cfg.esi_emp), ("LWF flat Rs", cfg.lwf_cap), ("OT multiple", cfg.ot_mult)]
    for i, (k, v) in enumerate(params):
        ww.write(i, 0, k, B)
        ww.write_number(i, 1, v, P)
    ww.write(7, 0, "Blue cells are the rates applied. " + ("Earned amounts, PF, ESIC, LWF, net, OT and payable are live formulas."
                                                             if cfg.profile == "sheet" else "Calculation profile is 'law': values are shown, not formulas."), B)
    hdr = ["Emp ID", "Name", "Designation", "TPD", "OT days"] + [f"Rate: {h}" for h in heads] + [f"Earned: {h}" for h in heads] + \
          ["Gross earned", "Employee PF", "Employee ESIC", "LWF", "Other ded.", "Net salary", "OT amount", "Payable", "ESI applies (1/0)"]
    for j, c in enumerate(hdr):
        ww.write(9, j, c, H)
    nh = len(heads)
    c_rate0, c_earn0 = 5, 5 + nh
    c_gross = c_earn0 + nh
    for i, (_, r) in enumerate(ws.iterrows(), 10):
        rates = json.loads(r["rates_json"]) if r["rates_json"] else {}
        ww.write(i, 0, r["emp_code"], T)
        ww.write(i, 1, r["name"], T)
        ww.write(i, 2, r["designation"], T)
        ww.write_number(i, 3, r["TPD"], N)
        ww.write_number(i, 4, r["OT days"], N)
        er = i + 1
        for k, h in enumerate(heads):
            ww.write_number(i, c_rate0 + k, rates.get(h, 0), P)
            if cfg.profile == "sheet":
                ww.write_formula(i, c_earn0 + k, f"={_col(c_rate0 + k)}{er}/$B$1*$D{er}", N)
            else:
                ww.write_number(i, c_earn0 + k, num(json.loads(r["earned_json"]).get(h, 0)) if r["earned_json"] else 0, N)
        gs, ge = _col(c_earn0), _col(c_earn0 + nh - 1)
        basic_e = f"{_col(c_earn0)}{er}"
        esi_flag = f"{_col(c_gross + 8)}{er}"
        if cfg.profile == "sheet":
            ww.write_formula(i, c_gross, f"=SUM({gs}{er}:{ge}{er})", N)
            ww.write_formula(i, c_gross + 1, f"=$B$3/100*MIN({basic_e},$B$2)", N)
            ww.write_formula(i, c_gross + 2, f"=IF({esi_flag}=1,{basic_e}*$B$4/100,0)", N)
            ww.write_formula(i, c_gross + 3, f"=IF({_col(c_gross)}{er}>0,$B$5,0)", N)
            ww.write_number(i, c_gross + 4, num(r["Other deductions"]), N)
            ww.write_formula(i, c_gross + 5, f"={_col(c_gross)}{er}-SUM({_col(c_gross + 1)}{er}:{_col(c_gross + 4)}{er})", N)
            ww.write_formula(i, c_gross + 6, f"={_col(c_gross)}{er}/$B$1*$E{er}*$B$6", N)
            ww.write_formula(i, c_gross + 7, f"={_col(c_gross + 5)}{er}+{_col(c_gross + 6)}{er}", N)
        else:
            for k, key in enumerate(["Earned gross", "Employee PF", "Employee ESIC", "Employee LWF", "Other deductions", "Net salary", "OT amount", "Payable"]):
                ww.write_number(i, c_gross + k, num(r[key]), N)
        ww.write_number(i, c_gross + 8, 1 if r["esi_ok"] else 0, T)
    last = 10 + len(ws)
    ww.write(last, 1, "Total", B)
    for j in range(c_earn0, c_gross + 8):
        ww.write_formula(last, j, f"=SUM({_col(j)}11:{_col(j)}{last})", TB)
    ww.set_column(0, 2, 20)
    ww.set_column(3, c_gross + 8, 13)
    ww.freeze_panes(10, 2)

    cm = dump("Comparison", cmp_df, 14)
    n0 = len(cmp_df.columns)
    cols = list(cmp_df.columns)
    ai, vi, bi = cols.index("Audit payable"), cols.index("Vendor total"), cols.index("Bank paid")
    cm.write(0, n0, "Vendor - Audit (formula)", H)
    cm.write(0, n0 + 1, "Bank - Audit (formula)", H)
    for i in range(1, len(cmp_df) + 1):
        a, v, b = f"{_col(ai)}{i + 1}", f"{_col(vi)}{i + 1}", f"{_col(bi)}{i + 1}"
        cm.write_formula(i, n0, f'=IF(ISNUMBER({v}),{v}-{a},"")', N)
        cm.write_formula(i, n0 + 1, f'=IF(ISNUMBER({b}),{b}-{a},"")', N)
    dump("Flags", flags if len(flags) else pd.DataFrame(columns=["Severity", "Category", "Employee", "Detail", "Amount"]), 30)
    if stat_df is not None and len(stat_df):
        dump("PF-ECR check", stat_df, 15)
    dump("Billing check", bill_exp, 16)
    if len(bill_unm):
        dump("Unmatched invoice lines", bill_unm, 18)
    rates = dfq("SELECT key, head, value, effective_from, basis, verified_on FROM compliance ORDER BY key, effective_from")
    rates.columns = ["Key", "Head", "Value", "Effective from", "Basis", "Verified on"]
    dump("Rates applied", rates, 28)
    wb.close()
    return bio.getvalue()


def export_pdf(meta, summary, flags, cmp_df, bill_summ, docs, firm=""):
    if SimpleDocTemplate is None:
        raise RuntimeError("reportlab is not installed.")
    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title="Manpower audit report")
    S = getSampleStyleSheet()
    el = []

    def tbl(data, widths=None, hdr=True, font=8):
        t = Table(data, colWidths=widths, repeatRows=1 if hdr else 0)
        st_ = [("FONTSIZE", (0, 0), (-1, -1), font), ("GRID", (0, 0), (-1, -1), 0.25, rl_colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if hdr:
            st_ += [("BACKGROUND", (0, 0), (-1, 0), rl_colors.HexColor("#1F3A5F")), ("TEXTCOLOR", (0, 0), (-1, 0), rl_colors.white)]
        t.setStyle(TableStyle(st_))
        return t

    money = lambda v: f"{v:,.0f}" if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)) else ""
    if firm:
        el.append(Paragraph(f"<b>{firm}</b>", S["Title"]))
    el.append(Paragraph(f"<b>{brand()}: Audit Report</b>", S["Heading1"]))
    el.append(tbl([[k, str(v)] for k, v in meta.items()], [60 * mm, 180 * mm], hdr=False, font=9))
    el.append(Spacer(1, 6))
    el.append(Paragraph("<b>Scope and methodology</b>", S["Heading2"]))
    el.append(Paragraph("Attendance was taken as the base. Wages were recomputed from the agreement pay scale and the statutory rates in force for the period "
                        "(shown in the annexure of the Excel workbook), and compared with the vendor's wage sheet, pay slips, bank payments and invoice.", S["BodyText"]))
    el.append(Spacer(1, 6))
    el.append(Paragraph("<b>Summary of variance</b>", S["Heading2"]))
    el.append(tbl([["Item", "Amount (Rs) / result"]] + [[k, (money(v) if isinstance(v, (int, float)) and k != "Variance % of billing" else (f"{v:.2f}%" if k == "Variance % of billing" else str(v)))] for k, v in summary.items()],
                  [110 * mm, 60 * mm], font=9))
    el.append(Spacer(1, 6))
    if bill_summ:
        el.append(Paragraph("<b>Billing check</b>", S["Heading2"]))
        el.append(tbl([["Item", "Rs"]] + [[k, money(v)] for k, v in bill_summ.items()], [110 * mm, 40 * mm], font=9))
    if len(flags):
        el.append(Paragraph("<b>Observations (flags)</b>", S["Heading2"]))
        rows = [["Severity", "Category", "Employee", "Detail", "Rs"]] + [[r.Severity, r.Category, r.Employee, Paragraph(str(r.Detail), S["BodyText"]), money(r.Amount)] for r in flags.head(60).itertuples()]
        el.append(tbl(rows, [20 * mm, 50 * mm, 45 * mm, 120 * mm, 22 * mm], font=7))
    var = cmp_df[(cmp_df["Vendor - Audit"].abs() > 1) | (cmp_df["Bank - Audit"].abs() > 1)] if len(cmp_df) else cmp_df
    if len(var):
        el.append(Paragraph("<b>Employees with variance</b>", S["Heading2"]))
        rows = [["Emp ID", "Name", "Audit payable", "Vendor total", "Bank paid", "Vendor - Audit", "Bank - Audit"]] + \
               [[r["emp_code"], r["name"], money(r["Audit payable"]), money(r["Vendor total"]), money(r["Bank paid"]), money(r["Vendor - Audit"]), money(r["Bank - Audit"])] for _, r in var.head(80).iterrows()]
        el.append(tbl(rows, [25 * mm, 55 * mm, 30 * mm, 30 * mm, 30 * mm, 32 * mm, 32 * mm], font=7))
    el.append(Paragraph("<b>Annexure: source documents</b>", S["Heading2"]))
    el.append(tbl([["Type", "File", "Uploaded by", "Uploaded at"]] + [[d["doc_type"], d["filename"], d["uploaded_by"], d["uploaded_at"]] for d in docs] if docs else [["No documents attached"]], hdr=bool(docs), font=7))
    doc.build(el)
    return bio.getvalue()


# ----- demo data (invented sample, so the full flow can be tested end to end) ----------
def seed_demo():
    cid = insert_row("clients", {"name": "Demo RWA (sample data)", "address": "Sector 00", "city": "Gurugram", "state": "Haryana", "pin": "122000",
                                 "firm": "Demo Audit Firm", "created_at": now_s()})
    vid = insert_row("vendors", {"client_id": cid, "name": "Demo Technical Services Pvt Ltd", "agency_type": "percent", "agency_value": 6, "gst_rate": 18,
                                 "agreement_no": "DEMO/01", "effective_date": "2025-12-01"})
    uid = insert_row("units", {"vendor_id": vid, "service": "Technical"})
    aid = insert_row("audits", {"client_id": cid, "period_type": "Monthly", "period_from": "2026-09-01", "period_to": "2026-09-30", "fy": "2026-27",
                                "created_by": CUR["user"], "created_at": now_s(), "note": "Demo"})
    for des, sk, n, basic, other in [("Technical Supervisor", "Highly skilled", 1, 19426, 1500), ("Electrician", "Semi-skilled", 3, 16781, 500),
                                     ("Plumber", "Semi-skilled", 2, 16781, 1000)]:
        insert_row("agreement", {"unit_id": uid, "designation": des, "skill": sk, "sanctioned": n, "basic": basic, "other": other, "auto_lb": 1,
                                 "effective_from": "2025-12-01"})
    people = [("1001", "Asha Verma", "Technical Supervisor"), ("1002", "Bharat Singh", "Electrician"), ("1003", "Chandan Das", "Electrician"),
              ("1004", "Deepak Rana", "Electrician"), ("1005", "Esha Gupta", "Plumber"), ("1006", "Farhan Ali", "Plumber")]
    import random
    rnd_ = random.Random(7)
    att_codes = {}
    for code, name, des in people:
        insert_row("employees", {"unit_id": uid, "emp_code": code, "name": name, "designation": des,
                                 "skill": "Highly skilled" if "Supervisor" in des else "Semi-skilled", "weekly_off": "Sunday", "doj": "2024-04-01"})
        codes = []
        for d in range(30):
            wd = dt.date(2026, 9, d + 1).weekday()
            codes.append("OFF" if wd == 6 else ("A" if rnd_.random() < 0.08 else "P"))
        att_codes[code] = codes
        insert_row("attendance", {"unit_id": uid, "audit_id": aid, "month": "2026-09", "emp_code": code, "name": name, "designation": des,
                                  "codes": json.dumps(codes), "ot_days": 2 if code in ("1002", "1005") else 0})
    ws = build_wage_sheet(uid, aid, "2026-09")
    bexp, _, _ = build_billing(uid, aid, "2026-09", ws, 6, 18)
    for i, r in ws.iterrows():
        short = 1500 if r["emp_code"] in ("1003", "1006") else 0        # deliberate variances for the demo
        pf_dep = r["PF expected (challan)"] - (300 if r["emp_code"] == "1004" else 0)
        insert_row("vendor_wages", {"unit_id": uid, "audit_id": aid, "month": "2026-09", "emp_code": r["emp_code"], "name": r["name"],
                                    "paid_days": r["TPD"] + (1 if r["emp_code"] == "1005" else 0), "gross": r["Earned gross"], "deductions": r["Deductions"],
                                    "net": round(r["Net salary"] - short), "ot_paid": round(r["OT amount"]), "pf_deposited": round(pf_dep)})
        insert_row("bank_payments", {"unit_id": uid, "audit_id": aid, "month": "2026-09", "emp_code": r["emp_code"], "name": r["name"].upper(),
                                     "account": f"5010{1000 + i}", "ifsc": "HDFC0000001", "amount": round(r["Net salary"] - short + r["OT amount"])})
        insert_row("invoice_lines", {"unit_id": uid, "audit_id": aid, "month": "2026-09", "invoice_no": "DEMO/660", "name": r["name"],
                                     "designation": r["designation"], "rate": 0, "days": r["TPD"], "amount": round(bexp.loc[i, "Expected (ex-GST)"] + (2500 if i == 0 else 0))})
    log("seed_demo", "client", cid)
    return cid


# =====================================================================================
# 3b. ECR / PF challan, vendor import, deletions
# =====================================================================================
ECR_COLS = ["uan", "name", "gross", "epf_wages", "eps_wages", "edli_wages", "epf_ee", "eps_er", "diff_er", "ncp_days", "refund"]
ECR_PATTERNS = [("uan", r"uan"), ("name", r"name"), ("gross", r"gross"), ("epf_wages", r"epf\s*wages"), ("eps_wages", r"eps\s*wages"),
                ("edli_wages", r"edli"), ("epf_ee", r"epf.*(contri|remit)|ee\s*share|employee\s*share"), ("eps_er", r"eps.*(contri|remit)"),
                ("diff_er", r"diff|er\s*share|employer\s*share"), ("ncp_days", r"ncp"), ("refund", r"refund")]


def parse_ecr(name, data):
    """EPFO ECR file (.txt with '#~#', or Excel/CSV/PDF table) -> DataFrame with ECR_COLS."""
    ext = os.path.splitext(name)[1].lower()
    if ext in (".txt", ".ecr", ".csv"):
        txt = data.decode("utf-8-sig", "ignore")
        if "#~#" in txt:
            rows = []
            for ln in txt.splitlines():
                p = [v.strip() for v in ln.split("#~#")]
                if len(p) >= 10 and re.fullmatch(r"\d{6,}", p[0] or ""):
                    p += [""] * (11 - len(p))
                    rows.append({"uan": p[0], "name": p[1], "gross": num(p[2]), "epf_wages": num(p[3]), "eps_wages": num(p[4]), "edli_wages": num(p[5]),
                                 "epf_ee": num(p[6]), "eps_er": num(p[7]), "diff_er": num(p[8]), "ncp_days": num(p[9]), "refund": num(p[10])})
            if rows:
                return pd.DataFrame(rows, columns=ECR_COLS)
    tabs = read_tables(name, data)
    for label, raw in tabs:
        hr = None
        for i in range(min(len(raw), 30)):
            line = " ".join(str(c).lower() for c in raw.iloc[i])
            if "uan" in line and ("epf" in line or "wages" in line or "contri" in line):
                hr = i
                break
        if hr is None:
            continue
        headers = [str(h) for h in raw.iloc[hr]]
        used, mp = set(), {}
        for f, pat in ECR_PATTERNS:
            for j, h in enumerate(headers):
                if j not in used and re.search(pat, h, re.I):
                    mp[f] = j
                    used.add(j)
                    break
        body = raw.iloc[hr + 1:]
        out = []
        for _, r in body.iterrows():
            uan = re.sub(r"\D", "", str(r.iloc[mp["uan"]])) if "uan" in mp else ""
            if not re.fullmatch(r"\d{6,}", uan):
                continue
            out.append({c: (str(r.iloc[mp[c]]).strip() if c in ("uan", "name") and c in mp else (num(r.iloc[mp[c]]) if c in mp else 0.0)) for c in ECR_COLS} | {"uan": uan})
        if out:
            return pd.DataFrame(out, columns=ECR_COLS)
    raise ValueError("No ECR rows found. Upload the ECR text file downloaded from the EPFO portal, or an Excel/CSV with UAN, wages and contribution columns.")


def save_ecr(unit_id, audit_id, month, df, source_doc=None):
    x("DELETE FROM ecr_lines WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    for _, r in df.iterrows():
        insert_row("ecr_lines", {"unit_id": unit_id, "audit_id": audit_id, "month": month, "source_doc": source_doc,
                                 **{c: (str(r[c]) if c in ("uan", "name") else num(r[c])) for c in ECR_COLS}})
    log("save_ecr", "ecr_lines", f"{unit_id}/{audit_id}/{month}", "", f"{len(df)} rows")


def build_statutory(unit_id, audit_id, month, ws):
    """Compare the ECR / challan with the PF the audit says should be paid. Returns (DataFrame, flags DataFrame, info dict)."""
    ecr = q("SELECT * FROM ecr_lines WHERE unit_id=? AND audit_id=? AND month=?", (unit_id, audit_id, month))
    ch = q("SELECT * FROM challans WHERE unit_id=? AND audit_id=? AND month=? AND kind='PF'", (unit_id, audit_id, month))
    flags, info = [], {"ecr_rows": len(ecr), "challans": len(ch)}

    def add(sev, cat, emp, detail, amt=0.0):
        flags.append({"Severity": sev, "Category": cat, "Employee": emp, "Detail": detail, "Amount": round(float(amt), 2)})

    cols = ["emp_code", "name", "UAN", "Audit EPF wage", "ECR EPF wage", "Audit EE PF", "ECR EE PF", "ECR ER (EPS+diff)", "ECR total", "PF expected",
            "ECR - expected", "Audit NCP days", "ECR NCP days"]
    if ws.empty or not ecr:
        if ch and not ecr:
            info["note"] = "Challan entered but no ECR uploaded."
        return pd.DataFrame(columns=cols), pd.DataFrame(flags, columns=["Severity", "Category", "Employee", "Detail", "Amount"]), info
    cfg = Cfg(month)
    emps = q("SELECT * FROM employees WHERE unit_id=?", (unit_id,))
    by_uan = {re.sub(r"\D", "", e.get("uan") or ""): e for e in emps if re.sub(r"\D", "", e.get("uan") or "")}
    ws_idx_by_empid = {}
    for i, r in ws.iterrows():
        e = match_employee(r["emp_code"], r["name"], emps)
        if e:
            ws_idx_by_empid.setdefault(e["id"], i)
    match = {}
    rest = []
    for o in ecr:
        e = by_uan.get(re.sub(r"\D", "", o["uan"] or ""))
        i = ws_idx_by_empid.get(e["id"]) if e else None
        if i is not None and i not in match:
            match[i] = o
        else:
            rest.append(o)
    for o, i in zip(rest, _match_rows(ws, [{"emp_code": "", "name": o["name"]} for o in rest])):
        if i is not None and i not in match:
            match[i] = o
        else:
            add("Medium", "ECR member not on audit list", o["name"], f"UAN {o['uan']} appears in the ECR but not in the audit wage sheet. EPF contribution Rs {o['epf_ee'] + o['eps_er'] + o['diff_er']:,.0f}.", 0)
    rows = []
    for i, r in ws.iterrows():
        o = match.get(i)
        pf_wage_audit = cfg.pf_capped(num(r["pf_wage"]))
        expected = num(r["PF expected (challan)"])
        base = {"emp_code": r["emp_code"], "name": r["name"], "UAN": (o or {}).get("uan", ""), "Audit EPF wage": pf_wage_audit, "Audit EE PF": num(r["Employee PF"]),
                "PF expected": expected, "Audit NCP days": max(cfg.days - num(r["TPD"]), 0)}
        if o is None:
            rows.append({**base, "ECR EPF wage": float("nan"), "ECR EE PF": float("nan"), "ECR ER (EPS+diff)": float("nan"), "ECR total": float("nan"),
                         "ECR - expected": float("nan"), "ECR NCP days": float("nan")})
            if expected > 0:
                add("High", "Not in ECR", r["name"], f"Audit PF of Rs {expected:,.0f} expected, but the employee is not in the ECR.", expected)
            continue
        tot = num(o["epf_ee"]) + num(o["eps_er"]) + num(o["diff_er"])
        rows.append({**base, "ECR EPF wage": num(o["epf_wages"]), "ECR EE PF": num(o["epf_ee"]), "ECR ER (EPS+diff)": num(o["eps_er"]) + num(o["diff_er"]),
                     "ECR total": tot, "ECR - expected": tot - expected, "ECR NCP days": num(o["ncp_days"])})
        if tot < expected - 1:
            add("High", "PF short remitted (ECR)", r["name"], f"ECR contribution Rs {tot:,.0f} vs audit Rs {expected:,.0f}.", expected - tot)
        if num(o["epf_wages"]) < pf_wage_audit - 1:
            add("Medium", "EPF wages understated in ECR", r["name"], f"ECR EPF wage Rs {num(o['epf_wages']):,.0f} vs audit Rs {pf_wage_audit:,.0f}.", 0)
        if abs(num(o["ncp_days"]) - max(cfg.days - num(r["TPD"]), 0)) > 1:
            add("Medium", "NCP days differ", r["name"], f"ECR NCP {num(o['ncp_days']):g} days vs {max(cfg.days - num(r['TPD']), 0):g} from attendance.", 0)
    df = pd.DataFrame(rows, columns=cols)
    ecr_total = sum(num(o["epf_ee"]) + num(o["eps_er"]) + num(o["diff_er"]) for o in ecr)
    info["ecr_total"] = ecr_total
    for c in ch:
        paid = c.get("total") or (num(c["ee_share"]) + num(c["er_share"]) + num(c["admin_edli"]))
        if abs(paid - ecr_total) > 1:
            add("High", "Challan differs from ECR", "All", f"Challan total Rs {paid:,.0f} vs ECR contributions Rs {ecr_total:,.0f} (admin/EDLI included in challan; compare after allowing for them).", abs(paid - ecr_total))
        if c.get("paid_on"):
            try:
                y, m = int(month[:4]), int(month[5:7])
                due = dt.date(y + (m == 12), m % 12 + 1, 15)
                late = (dt.date.fromisoformat(str(c["paid_on"])[:10]) - due).days
                if late > 0:
                    add("Medium", "PF deposited late", "All", f"Challan paid on {c['paid_on']}, {late} day(s) after the due date {due.isoformat()}. Interest/damages may apply.", 0)
            except Exception:
                pass
    return df, pd.DataFrame(flags, columns=["Severity", "Category", "Employee", "Detail", "Amount"]), info


# ----- vendor import (Excel / CSV) ---------------------------------------------------
VENDOR_FIELDS = ["name", "services", "gstin", "pan", "pf_code", "esic_code", "contact", "agreement_no", "agreement_date", "effective_date",
                 "agency_value", "gst_rate", "mgmt_fee", "address"]
VENDOR_PATTERNS = {"name": r"vendor|agency|name|contractor", "services": r"service|activity|department|category", "gstin": r"gst", "pan": r"\bpan\b",
                   "pf_code": r"pf\s*(code|no)|epf", "esic_code": r"esi", "contact": r"contact|phone|mobile", "agreement_no": r"agreement\s*(no|number)",
                   "agreement_date": r"agreement\s*date", "effective_date": r"effective|start", "agency_value": r"agency|mark-?up|service charge|%",
                   "gst_rate": r"gst\s*(rate|%)", "mgmt_fee": r"management\s*fee", "address": r"address"}


def guess_vendor_mapping(headers):
    used, mp = set(), {}
    for f in VENDOR_FIELDS:
        mp[f] = None
        for j, h in enumerate(headers):
            if j not in used and re.search(VENDOR_PATTERNS[f], str(h), re.I):
                mp[f] = j
                used.add(j)
                break
    return mp


def import_vendors(client_id, df):
    """df has VENDOR_FIELDS columns. Upsert by vendor name inside the client; services split on , ; / | newline."""
    added = updated = svc = 0
    for _, r in df.iterrows():
        name = str(r.get("name", "")).strip()
        if not name:
            continue
        data = {}
        for f in ("gstin", "pan", "pf_code", "esic_code", "contact", "agreement_no", "agreement_date", "effective_date", "address"):
            v = str(r.get(f, "")).strip()
            if v:
                data[f] = v
        for f in ("agency_value", "gst_rate", "mgmt_fee"):
            v = num(r.get(f), None) if str(r.get(f, "")).strip() else None
            if v is not None:
                data[f] = v
        ex = q1("SELECT id FROM vendors WHERE client_id=? AND lower(name)=?", (client_id, name.lower()))
        if ex:
            if data:
                update_row("vendors", ex["id"], data)
            vid = ex["id"]
            updated += 1
        else:
            vid = insert_row("vendors", {"client_id": client_id, "name": name, **data})
            added += 1
        for s in re.split(r"[,;/|\n]+", str(r.get("services", ""))):
            s = s.strip().title() if s.strip().islower() else s.strip()
            if s and q1("SELECT 1 FROM units WHERE vendor_id=? AND lower(service)=?", (vid, s.lower())) is None:
                x("INSERT INTO units(vendor_id,service) VALUES(?,?)", (vid, s))
                svc += 1
    log("import_vendors", "vendors", client_id, "", f"{added} added, {updated} updated, {svc} services")
    return added, updated, svc


# ----- deletions (always back up first; files on disk are removed too) -------------------
def _rm_docs(where, params):
    for d in q(f"SELECT id, path FROM documents WHERE {where}", params):
        try:
            if d["path"] and os.path.exists(d["path"]):
                os.remove(d["path"])
        except OSError:
            pass
    x(f"DELETE FROM documents WHERE {where}", params)


AUDIT_TABLES = ["attendance", "vendor_wages", "bank_payments", "invoice_lines", "ecr_lines", "challans", "issues"]


def delete_audit(audit_id, backup=True):
    if backup:
        make_backup()
    for t in AUDIT_TABLES:
        x(f"DELETE FROM {t} WHERE audit_id=?", (audit_id,))
    x("DELETE FROM locks WHERE audit_id=?", (audit_id,))
    _rm_docs("audit_id=?", (audit_id,))
    x("DELETE FROM audits WHERE id=?", (audit_id,))
    log("delete_audit", "audit", audit_id)


def delete_unit(unit_id):
    for t in AUDIT_TABLES + ["employees", "agreement"]:
        x(f"DELETE FROM {t} WHERE unit_id=?", (unit_id,))
    x("DELETE FROM locks WHERE unit_id=?", (unit_id,))
    _rm_docs("unit_id=?", (unit_id,))
    x("DELETE FROM units WHERE id=?", (unit_id,))


def delete_vendor(vendor_id, backup=True):
    if backup:
        make_backup()
    for u in q("SELECT id FROM units WHERE vendor_id=?", (vendor_id,)):
        delete_unit(u["id"])
    x("DELETE FROM vendors WHERE id=?", (vendor_id,))
    log("delete_vendor", "vendor", vendor_id)


def delete_client(client_id):
    """Remove a client with everything under it. A backup zip is taken first so it can be restored from Admin."""
    c = q1("SELECT name FROM clients WHERE id=?", (client_id,))
    path = make_backup()
    for v in q("SELECT id FROM vendors WHERE client_id=?", (client_id,)):
        delete_vendor(v["id"], backup=False)
    for a in q("SELECT id FROM audits WHERE client_id=?", (client_id,)):
        delete_audit(a["id"], backup=False)
    _rm_docs("client_id=?", (client_id,))
    x("DELETE FROM user_clients WHERE client_id=?", (client_id,))
    x("DELETE FROM clients WHERE id=?", (client_id,))
    log("delete_client", "client", client_id, c["name"] if c else "", f"backup {path}")
    return path


# =====================================================================================
# 3c. MORE FORGIVING ATTENDANCE READING
# =====================================================================================
def _rows_from_block(g, first_row, name_c, id_c, des_c, day_cols, ot_c):
    rows = []
    for i in range(first_row, len(g)):
        name = str(g.iloc[i, name_c]).strip()
        if re.search(r"^(grand\s*)?total|^sub\s*total", name, re.I):
            break
        if not name or re.fullmatch(r"[\d.]+", name) or len(name) < 2:
            continue
        codes = [norm_code(g.iloc[i, j]) for j in day_cols]
        if not any(codes):
            continue
        rows.append({"emp_code": norm_id(g.iloc[i, id_c]) if id_c is not None else "", "name": name,
                     "designation": str(g.iloc[i, des_c]).strip() if des_c is not None else "",
                     **{f"d{k + 1}": (codes[k] if k < len(codes) else "") for k in range(31)},
                     "ot_days": num(g.iloc[i, ot_c]) if ot_c is not None else 0.0})
    return pd.DataFrame(rows)


def parse_attendance_manual(df, header_row, name_c, id_c, des_c, first_day_c, n_days, ot_c):
    """User-chosen columns. header_row is the row ABOVE the first employee; day columns are first_day_c .. first_day_c+n_days-1."""
    g = df.reset_index(drop=True)
    day_cols = list(range(first_day_c, min(first_day_c + n_days, g.shape[1])))
    out = _rows_from_block(g, header_row + 1, name_c, id_c, des_c, day_cols, ot_c)
    if out.empty:
        raise ValueError("No employee rows were found with these columns.")
    return out, [f"Read with the columns you chose: {len(day_cols)} day columns."]


def parse_attendance_by_content(df):
    """No usable header: find the longest block of columns that look like attendance codes, then the name column left of it."""
    g = df.reset_index(drop=True)
    ncol = g.shape[1]
    sample = g.iloc[: min(len(g), 80)]

    def codey(j):
        vals = [norm_code(v) for v in sample[j] if str(v).strip()]
        return len(vals) >= 3 and sum(v in VALID_CODES for v in vals) / len(vals) >= 0.6
    flags = [codey(j) for j in range(ncol)]
    best, cur = (0, 0), None
    for j, f in enumerate(flags + [False]):
        if f and cur is None:
            cur = j
        if not f and cur is not None:
            if j - cur > best[1] - best[0]:
                best = (cur, j)
            cur = None
    first, last = best
    if last - first < 20:
        raise ValueError("Could not find 28-31 consecutive columns of attendance codes (P, A, OFF...).")
    day_cols = list(range(first, min(last, first + 31)))
    txt = []
    for j in range(first):
        vals = [str(v).strip() for v in sample[j] if str(v).strip()]
        alpha = [v for v in vals if re.search(r"[A-Za-z]{3}", v) and not re.fullmatch(r"(?i)(P|A|OFF|WO)", v)]
        txt.append((len(alpha), j))
    cands = [j for n, j in sorted(txt, reverse=True) if n >= 3]
    if not cands:
        raise ValueError("Found the attendance block but no employee-name column to its left.")
    name_c = max(cands[:2], key=lambda j: sum(len(str(v)) for v in sample[j]) / max(len(sample), 1)) if len(cands) > 1 else cands[0]
    id_c = next((j for j in range(first) if j != name_c and sum(bool(re.fullmatch(r"[A-Za-z]*\d{3,}", str(v).strip())) for v in sample[j]) >= 3), None)
    des_c = next((j for j in cands if j != name_c), None)
    # first data row = first row whose day block has a code
    first_row = next((i for i in range(len(g)) if any(norm_code(g.iloc[i, j]) in VALID_CODES for j in day_cols) and str(g.iloc[i, name_c]).strip()), 0)
    out = _rows_from_block(g, first_row, name_c, id_c, des_c, day_cols, None)
    if out.empty:
        raise ValueError("No employee rows found.")
    return out, ["Header row not recognised; columns were found from the cell contents. Check names, IDs and designations carefully."]


def best_attendance(tabs):
    """Try every sheet/table with both readers. Returns (label, DataFrame, notes, errors)."""
    best, errors = None, []
    for label, raw in tabs:
        for fn in (parse_attendance, parse_attendance_by_content):
            try:
                att, notes = fn(raw)
            except Exception as ex:
                errors.append(f"{label}: {ex}")
                continue
            filled = int(sum(bool(c) for k in range(1, 32) for c in att.get(f"d{k}", [])))
            score = (filled, len(att))
            if best is None or score > best[0]:
                best = (score, label, att, notes)
            break
    if best:
        return best[1], best[2], best[3], errors
    return None, None, [], errors


def all_attendance(tabs):
    """Every sheet/table that can be read as attendance: list of (label, DataFrame, notes), best first. Plus a list of failures."""
    ok, errors = [], []
    for label, raw in tabs:
        for fn in (parse_attendance, parse_attendance_by_content):
            try:
                att, notes = fn(raw)
            except Exception as ex:
                errors.append(f"{label}: {ex}")
                continue
            filled = int(sum(bool(c) for k in range(1, 32) for c in att.get(f"d{k}", [])))
            ok.append((filled, len(att), label, att, notes))
            break
    ok.sort(key=lambda t: (-t[0], -t[1]))
    return [(l, a, n) for _, _, l, a, n in ok], errors


# ----- recovery exports: corrected wage workbook and Word audit report --------------------------
REPORT_TEXT = {
    "intro": "We have been engaged to verify the manpower service bills and the wages and statutory payments made by the service providers "
             "to their employees deployed at the premises. This report sets out the observations arising from our verification.",
    "objective": "To verify that (a) the wages payable to the deployed manpower, as per the agreement, attendance and applicable law, have been "
                 "correctly calculated and actually paid, (b) statutory deductions (PF, ESIC, LWF) have been correctly deducted and deposited, "
                 "and (c) the bills raised by the service providers are in accordance with the agreed rates.",
    "scope": "Verification of attendance records, wage registers, pay slips, bank payment proof, ECR / PF challans, ESIC and LWF challans and the "
             "service provider bills for the period covered, on a test-check basis, against the agreement and the Compliance Master.",
    "method": "Attendance was taken as the base. The wage sheet was recomputed from the agreed salary structure and compared with the wage "
              "register of the vendor and the bank payments. Positive differences (short payments) were totalled employee-wise.",
    "disclaimer": "This report is based on the documents and information made available to us. We have not carried out an audit in accordance "
                  "with the Standards on Auditing. Figures marked as short paid are subject to the vendor's reply and to the documents that "
                  "may be furnished later.",
}


def _inr(v):
    try:
        return f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return str(v)


def export_recovery_xlsx(meta, detail, summ, corrected, flags):
    """Workbook: Summary, Employee-wise variance, Corrected wage sheet, Flags."""
    import io
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="xlsxwriter") as xw:
        wb = xw.book
        hdr = wb.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "white", "border": 1, "text_wrap": True, "valign": "top"})
        money = wb.add_format({"num_format": "#,##0", "border": 1})
        bold = wb.add_format({"bold": True})
        rows = [(k, v) for k, v in meta.items()] + [("", "")] + [(k, v) for k, v in summ.items() if k != "basis"]
        sh = wb.add_worksheet("Summary")
        xw.sheets["Summary"] = sh
        sh.set_column(0, 0, 46)
        sh.set_column(1, 1, 30)
        for i, (k, v) in enumerate(rows):
            sh.write(i, 0, k, bold if k in ("Recoverable from vendor",) else None)
            sh.write(i, 1, v, money if isinstance(v, (int, float)) else None)
        for name, d in (("Employee variance", detail), ("Corrected wage sheet", corrected), ("Flags", flags)):
            d = d.copy() if d is not None else pd.DataFrame()
            d = d.drop(columns=[c for c in d.columns if c in ("rates_json", "earned_json")], errors="ignore")
            d.to_excel(xw, sheet_name=name, index=False, startrow=0)
            w = xw.sheets[name]
            for j, c in enumerate(d.columns):
                w.write(0, j, c, hdr)
                w.set_column(j, j, max(11, min(34, len(str(c)) + 3)), money if pd.api.types.is_numeric_dtype(d[c]) else None)
            w.freeze_panes(1, 3 if name != "Flags" else 0)
            if len(d):
                w.autofilter(0, 0, len(d), len(d.columns) - 1)
    return bio.getvalue()


def export_report_docx(client, period, vendors, firm, other_matters=None, texts=None):
    """Bill-verification style Word report.
    vendors: list of dicts {vendor, service, month, detail (DataFrame), summ (dict), flags (DataFrame)}."""
    import io
    if python_docx is None:
        raise RuntimeError("python-docx is not installed")
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    texts = {**REPORT_TEXT, **(texts or {})}
    d = python_docx.Document()
    for s in d.sections:
        s.left_margin = s.right_margin = Cm(2)
        s.top_margin = s.bottom_margin = Cm(2)
    st_ = d.styles["Normal"]
    st_.font.name = "Calibri"
    st_.font.size = Pt(10.5)

    def para(text, bold=False, size=None, align=None, color=None, space=6):
        p = d.add_paragraph()
        r = p.add_run(text)
        r.bold = bold
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = RGBColor(*color)
        if align == "c":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(space)
        return p

    def table(headers, rows, widths=None, total=None):
        t = d.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        for i, h in enumerate(headers):
            c = t.rows[0].cells[i]
            c.text = ""
            run = c.paragraphs[0].add_run(str(h))
            run.bold = True
            run.font.size = Pt(9)
        for r in rows:
            cells = t.add_row().cells
            for i, v in enumerate(r):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run(str(v))
                run.font.size = Pt(9)
                if isinstance(v, str) and v.replace(",", "").replace("-", "").replace(".", "").isdigit() and i > 0:
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if total:
            cells = t.add_row().cells
            for i, v in enumerate(total):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run(str(v))
                run.bold = True
                run.font.size = Pt(9)
        if widths:
            for row in t.rows:
                for i, w_ in enumerate(widths):
                    row.cells[i].width = Cm(w_)
        d.add_paragraph()
        return t

    para(firm or "Audit firm", True, 16, "c", (31, 58, 95))
    para("BILL AND MANPOWER VERIFICATION REPORT", True, 14, "c", space=2)
    para(f"{client}", True, 12, "c", space=2)
    para(f"For the period {period}", False, 11, "c", space=14)
    para("To,\nThe Board / Managing Committee,\n" + client)
    for key, title in (("intro", "1. Introduction"), ("objective", "2. Objective"), ("scope", "3. Scope"), ("method", "4. Methodology")):
        para(title, True, 11.5, color=(31, 58, 95), space=2)
        para(texts[key])
    para("5. Summary of recovery", True, 11.5, color=(31, 58, 95), space=2)
    tot = {"short": 0, "excess": 0, "pf": 0, "bill": 0, "rec": 0, "pay": 0, "paid": 0}
    rows = []
    for i, v in enumerate(vendors, 1):
        s = v["summ"]
        paid = [x for k, x in s.items() if k.startswith("Amount actually paid")][0]
        rows.append([i, v["vendor"], v["service"], _inr(s["Net payable as per audit"]), _inr(paid), _inr(s["Short paid (positive figures only)"]),
                     _inr(s["Excess paid (positive figures only)"]), _inr(s["PF short deposited"]), _inr(s["Excess billing"]), _inr(s["Recoverable from vendor"])])
        tot["pay"] += s["Net payable as per audit"]
        tot["paid"] += paid
        tot["short"] += s["Short paid (positive figures only)"]
        tot["excess"] += s["Excess paid (positive figures only)"]
        tot["pf"] += s["PF short deposited"]
        tot["bill"] += s["Excess billing"]
        tot["rec"] += s["Recoverable from vendor"]
    table(["Sr", "Vendor", "Service", "Net payable (audit)", "Paid", "Short paid", "Excess paid", "PF short", "Excess billing", "Recoverable"], rows,
          total=["", "TOTAL", "", _inr(tot["pay"]), _inr(tot["paid"]), _inr(tot["short"]), _inr(tot["excess"]), _inr(tot["pf"]), _inr(tot["bill"]), _inr(tot["rec"])])
    para("6. Vendor-wise observations", True, 11.5, color=(31, 58, 95), space=2)
    for i, v in enumerate(vendors, 1):
        s, det, fl = v["summ"], v["detail"], v.get("flags")
        paid = [x for k, x in s.items() if k.startswith("Amount actually paid")][0]
        para(f"{i}. {v['vendor']} – {v['service']} ({v.get('month', '')})", True, 10.5, space=2)
        para(f"The net payable to the staff as per our working sheet is Rs. {_inr(s['Net payable as per audit'])}, while the amount paid is Rs. {_inr(paid)} "
             f"(evidence: {s['basis']} payment). ")
        if s["Short paid (positive figures only)"] > 0:
            para(f"Some of the employees ({s['Employees short paid']}) were paid less by Rs. {_inr(s['Short paid (positive figures only)'])}. "
                 "Refer to the monthly working sheet (considering positive figures only).")
            sh = det[det["Short paid"] > 0]
            table(["Sr", "Emp code", "Name", "Designation", "Payable", "Paid", "Short paid"],
                  [[j, r["Emp code"], r["Name"], r["Designation"], _inr(r["Payable as per audit"]),
                    "NA" if r["No payment evidence"] else _inr(r["Actually paid"]), _inr(r["Short paid"])] for j, (_, r) in enumerate(sh.iterrows(), 1)],
                  total=["", "", "Total", "", "", "", _inr(sh["Short paid"].sum())])
        if s["Excess paid (positive figures only)"] > 0:
            para(f"Certain employees were paid in excess of the audited figure by Rs. {_inr(s['Excess paid (positive figures only)'])}; the vendor may be asked to explain the basis.")
        if s["Employees without payment proof"]:
            para(f"Salary payment proof was not provided for {s['Employees without payment proof']} employee(s); the full payable amount is shown as short paid for them.")
        if s["PF short deposited"] > 0:
            para(f"PF as per audit is Rs. {_inr(s['PF as per audit'])} against Rs. {_inr(s['PF as per vendor / ECR'])} per the vendor / ECR; the shortfall of Rs. {_inr(s['PF short deposited'])} is to be deposited.")
        if s["Excess billing"] > 0:
            para(f"The bill is higher than the amount worked out on attendance and agreed rates by Rs. {_inr(s['Excess billing'])}.")
        if fl is not None and len(fl):
            hi = fl[fl["Severity"] == "High"]
            cats = hi.groupby("Category").size().sort_values(ascending=False).head(6)
            if len(cats):
                para("Other high-priority observations: " + "; ".join(f"{c} ({n})" for c, n in cats.items()) + ".")
        para(f"Amount recoverable / to be withheld from the vendor: Rs. {_inr(s['Recoverable from vendor'])}.", True)
    para("7. Other matters", True, 11.5, color=(31, 58, 95), space=2)
    if other_matters:
        table(["Sr", "Matter", "Observation"], [[i, m[0], m[1]] for i, m in enumerate(other_matters, 1)], widths=[1, 5, 11])
    else:
        para("No other matters have been noted.")
    para("8. Qualifiers and disclaimer", True, 11.5, color=(31, 58, 95), space=2)
    para(texts["disclaimer"])
    para("\n\nFor " + (firm or "the audit firm") + "\n" + (get_setting("firm_signatory", "") or "") + "\nFRN: " + (get_setting("firm_frn", "") or "____") +
         "\nUDIN: " + (get_setting("firm_udin", "") or "____") + "\nPlace: " + (get_setting("firm_place", "Gurugram") or "") + "\nDate: " + dt.date.today().strftime("%d.%m.%Y"))
    bio = io.BytesIO()
    d.save(bio)
    return bio.getvalue()


# ----- ONE workbook per vendor: every activity is read from its own sheet ---------------------------
MASTER_TEMPLATE = {
    "Vendor & Service": ["Vendor name", "Services", "GSTIN", "PAN", "PF code", "ESIC code", "Contact", "Agreement no", "Agency %", "GST %", "Management fee", "Address"],
    "Employees": ["Emp ID", "Employee Name", "Father / Husband Name", "Designation", "Service", "Date of Joining", "UAN", "ESIC IP No", "Mobile", "Bank Name", "Bank A/c No", "IFSC"],
    "Agreement & Pay Scale": ["Agreement No", "Agreement From", "Agreement To", "Service", "Designation", "Basic", "DA", "HRA", "Other Allowance", "Gross Monthly",
                              "PF Applicable", "ESIC Applicable", "Weekly Off", "Days Basis", "Agency %", "GST %", "Management Fee"],
    "Attendance": ["Emp ID", "Employee Name", "Designation"] + [str(i) for i in range(1, 32)] + ["Present", "Absent", "Weekly Off", "Leave", "Paid Days"],
    "Wage Sheet": ["Emp ID", "Employee Name", "Designation", "Paid Days", "Basic", "DA", "HRA", "Other Allowance", "Gross Earned", "PF (Employee)", "ESIC (Employee)", "Total Deductions", "Net Pay"],
    "Bank Payment": ["Emp ID", "Employee Name", "Bank A/c No", "IFSC", "Amount Paid", "Payment Date", "UTR / Ref No", "Mode"],
    "PF-ESIC": ["Emp ID", "Employee Name", "UAN", "ESIC IP No", "PF Wages", "EPF (Employee 12%)", "EPS (ER 8.33%)", "EPF Diff (ER 3.67%)", "ESIC Wages", "ESIC (Employee 0.75%)", "ESIC (Employer 3.25%)"],
    "PF-ESIC Challan": ["Type", "Wage Month", "Challan / TRRN No", "Payment Date", "Amount Paid"],
    "Billing": ["Invoice No", "Invoice Date", "Billing Month", "Service", "Manpower Count", "Wages Billed", "Employer PF (13%)", "Employer ESIC (3.25%)", "Agency Fee",
                "Management Fee", "Taxable Value", "GST", "Invoice Total"],
}
_SHEET_KEYS = [("challan", r"challan"), ("vendor", r"vendor"), ("employees", r"employee|emp\s*master|staff"), ("attendance", r"attend|muster"),
               ("agreement", r"agree|pay\s*scale|rate"), ("wage", r"wage|salary|payroll"), ("bank", r"bank"), ("pfesic", r"pf|esic|ecr"), ("billing", r"bill|invoice")]


def master_template_xlsx():
    import io
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="xlsxwriter") as xw:
        wb = xw.book
        hdr = wb.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "white", "border": 1, "text_wrap": True})
        info = pd.DataFrame({"How to use": [
            "One workbook per vendor. Keep the sheet names as they are (the app finds each sheet by its name).",
            "Vendor & Service: one vendor; list every service (Security, House Keeping ...) one per row in the Services column.",
            "Employees, Agreement & Pay Scale and Billing carry a Service column. Attendance, Wage Sheet, Bank Payment and PF-ESIC are matched to the service through Emp ID.",
            "Attendance: day columns 1 to 31 with P, A, WO, L, H, C/O, PP, P/2 and so on.",
            "Basic in the pay scale means Basic + DA together if you enter DA separately (the app adds them).",
            "The workbook is for ONE month. Choose that month in the workspace before importing.",
            "Sheets you do not have can be left out; the rest still import."]})
        info.to_excel(xw, sheet_name="Read me", index=False)
        xw.sheets["Read me"].set_column(0, 0, 130)
        for name, cols in MASTER_TEMPLATE.items():
            pd.DataFrame(columns=cols).to_excel(xw, sheet_name=name[:31], index=False)
            w = xw.sheets[name[:31]]
            for j, c in enumerate(cols):
                w.write(0, j, c, hdr)
                w.set_column(j, j, 5 if c.isdigit() else max(12, len(c) + 3))
            w.freeze_panes(1, 0)
    return bio.getvalue()


def _cell(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _sheet_grid(df, fields, extra=None):
    """Find the header row, map columns with the shared synonym table and return (DataFrame of the fields, headers)."""
    spec = dict(FIELD_SYNONYMS)
    spec.update(extra or {})
    best, best_i = -1, 0
    for i in range(min(len(df), 12)):
        hs = [_cell(c) for c in df.iloc[i]]
        score = sum(any(re.search(spec[f], h, re.I) for h in hs if h) for f in fields if f in spec)
        if score > best:
            best, best_i = score, i
    headers = [_cell(c) for c in df.iloc[best_i]]
    used, mp = set(), {}
    for f in fields:
        mp[f] = None
        pat = spec.get(f)
        for j, h in enumerate(headers):
            if pat and j not in used and h and re.search(pat, h, re.I):
                mp[f] = j
                used.add(j)
                break
    body = df.iloc[best_i + 1:].reset_index(drop=True)
    out = pd.DataFrame({f: ([_cell(v) for v in body[j]] if j is not None else [""] * len(body)) for f, j in mp.items()})
    out = out[~(out == "").all(axis=1)].reset_index(drop=True)
    return out


def _yes(v, default=1):
    s = str(v).strip().lower()
    return default if not s else (1 if re.match(r"^(y|yes|1|true|applicable)", s) else 0)


def _svc_key(s):
    return norm_name(s)


def parse_master(data, name="vendor.xlsx"):
    """Read the one-workbook file. Returns dict with per-sheet DataFrames and a list of warnings (nothing is saved)."""
    import io
    xl = pd.ExcelFile(io.BytesIO(data))
    sheets = {}
    for sn in xl.sheet_names:
        low = sn.lower()
        for key, pat in _SHEET_KEYS:
            if re.search(pat, low) and key not in sheets:
                sheets[key] = xl.parse(sn, header=None, dtype=object)
                break
    warn, P = [], {}
    # vendor + services
    if "vendor" in sheets:
        g = _sheet_grid(sheets["vendor"], ["name", "services", "gstin", "pan", "pf_code", "esic_code", "contact", "agreement_no", "agency_value", "gst_rate", "mgmt_fee", "address"],
                        {"name": r"vendor|contractor|agency\s*name", "services": r"service|activity", "gstin": r"gst(in)?$|gstin", "pf_code": r"pf\s*code", "esic_code": r"esic?\s*code",
                         "agreement_no": r"agreement\s*(no|number)", "agency_value": r"agency\s*(%|fee|charge)", "gst_rate": r"gst\s*%|gst\s*rate", "mgmt_fee": r"management", "address": r"address"})
        names = [n for n in g["name"] if n]
        if names:
            first = names[0]
            if len(set(n.lower() for n in names)) > 1:
                warn.append("The Vendor sheet has more than one vendor; only the first (" + first + ") is imported. Use one workbook per vendor.")
            row = g[g["name"] != ""].iloc[0].to_dict()
            row["services"] = ", ".join(dict.fromkeys(s for s in g["services"] if s))
            P["vendor"] = row
        else:
            warn.append("Vendor sheet found, but no vendor name in it.")
    else:
        warn.append("No 'Vendor & Service' sheet: the vendor selected in the workspace is used.")
    # employees
    emp = None
    if "employees" in sheets:
        emp = _sheet_grid(sheets["employees"], ["emp_code", "name", "father", "designation", "skill", "doj", "uan", "esic_no", "mobile", "bank", "account", "ifsc", "weekly_off", "service"],
                          {"service": r"service|department|activity", "name": r"^(employee\s*)?name$|^name of (the )?employee",
                           "account": r"a/?c|account", "esic_no": r"esi.*(no|ip)|ip\s*no"})
        emp = emp[emp["name"] != ""].reset_index(drop=True)
        P["employees"] = emp
    # agreement
    if "agreement" in sheets:
        a = _sheet_grid(sheets["agreement"], ["service", "designation", "basic", "da", "hra", "other", "sanctioned", "from", "pf", "esi", "skill", "agreement_no", "agency_value", "gst_rate", "mgmt_fee", "uniform"],
                        {"service": r"service|activity", "designation": r"designation|category|post", "basic": r"^basic", "da": r"^da\b|dearness", "hra": r"hra|house", "other": r"other",
                         "sanctioned": r"sanction|strength|nos\b|no\. of|manpower", "from": r"agreement\s*from|effective|from", "pf": r"pf\s*app", "esi": r"esi\w*\s*app",
                         "skill": r"skill", "agreement_no": r"agreement\s*no", "agency_value": r"agency", "gst_rate": r"gst", "mgmt_fee": r"management", "uniform": r"uniform"})
        P["agreement"] = a[a["designation"] != ""].reset_index(drop=True)
    # routing tables (emp id / name / designation -> service)
    svc_by_id, svc_by_name, svc_by_des = {}, {}, {}
    if emp is not None and len(emp):
        for _, r in emp.iterrows():
            if r["service"]:
                if r["emp_code"]:
                    svc_by_id[norm_id(r["emp_code"])] = r["service"]
                svc_by_name[norm_name(r["name"])] = r["service"]
                if r["designation"]:
                    svc_by_des.setdefault(norm_name(r["designation"]), r["service"])
    if "agreement" in P:
        for _, r in P["agreement"].iterrows():
            if r["service"]:
                svc_by_des.setdefault(norm_name(r["designation"]), r["service"])
    services = list(dict.fromkeys(
        [s.strip() for s in re.split(r"[,;/|\n]+", (P.get("vendor") or {}).get("services", "")) if s.strip()] +
        ([s for s in P["employees"]["service"] if s] if "employees" in P else []) + ([s for s in P["agreement"]["service"] if s] if "agreement" in P else [])))
    only = services[0] if len(services) == 1 else None
    P["services"] = services

    def route(code="", nm="", des=""):
        return (svc_by_id.get(norm_id(code)) if code else None) or svc_by_name.get(norm_name(nm)) or svc_by_des.get(norm_name(des)) or only or ""

    P["route"] = route
    # attendance
    if "attendance" in sheets:
        try:
            att, notes = parse_attendance(sheets["attendance"])
            att["service"] = [route(r["emp_code"], r["name"], r["designation"]) for _, r in att.iterrows()]
            P["attendance"] = att
            warn += notes
        except Exception as ex:
            warn.append(f"Attendance sheet could not be read: {ex}")
    if "wage" in sheets:
        w = _sheet_grid(sheets["wage"], ["emp_code", "name", "designation", "paid_days", "gross", "deductions", "net", "ot_paid", "pf_emp"],
                        {"paid_days": r"paid\s*days|days\s*paid|^days", "gross": r"gross", "deductions": r"total\s*ded|deduction", "net": r"net", "ot_paid": r"^ot|overtime", "pf_emp": r"pf.*employee|epf|^pf"})
        w = w[w["name"] != ""].reset_index(drop=True)
        w["service"] = [route(r["emp_code"], r["name"], r["designation"]) for _, r in w.iterrows()]
        P["wage"] = w
    if "bank" in sheets:
        b = _sheet_grid(sheets["bank"], ["emp_code", "name", "account", "ifsc", "amount", "utr", "paid_on"],
                        {"amount": r"amount|paid|credit", "utr": r"utr|ref", "paid_on": r"date", "account": r"a/?c|account"})
        b = b[b["name"] != ""].reset_index(drop=True)
        b = b[~b["name"].str.contains(r"^\s*(?:total|grand total|opening|closing|balance)", case=False, regex=True)]
        b["service"] = [route(r["emp_code"], r["name"], "") for _, r in b.iterrows()]
        P["bank"] = b.reset_index(drop=True)
    if "pfesic" in sheets:
        e = _sheet_grid(sheets["pfesic"], ["emp_code", "name", "uan", "epf_wages", "eps_wages", "epf_ee", "eps_er", "diff_er", "gross"],
                        {"epf_wages": r"pf\s*wages|epf\s*wages", "eps_wages": r"eps\s*wages", "epf_ee": r"epf.*employee|^epf\s*\(?emp|pf.*employee", "eps_er": r"eps", "diff_er": r"diff",
                         "gross": r"esic?\s*wages|gross"})
        e = e[(e["name"] != "") | (e["uan"] != "")].reset_index(drop=True)
        e["service"] = [route(r["emp_code"], r["name"], "") for _, r in e.iterrows()]
        P["ecr"] = e
    if "challan" in sheets:
        c = _sheet_grid(sheets["challan"], ["kind", "wmonth", "trrn", "paid_on", "total"],
                        {"kind": r"type|kind", "wmonth": r"wage\s*month|month", "trrn": r"challan|trrn|ref", "paid_on": r"date", "total": r"amount|total"})
        P["challan"] = c[c["total"] != ""].reset_index(drop=True)
    if "billing" in sheets:
        bl = _sheet_grid(sheets["billing"], ["invoice_no", "service", "count", "wages", "taxable", "total", "date"],
                         {"invoice_no": r"invoice\s*no|bill\s*no", "service": r"service", "count": r"count|nos|manpower", "wages": r"wages", "taxable": r"taxable", "total": r"invoice\s*total|total", "date": r"invoice\s*date|date"})
        P["billing"] = bl[bl["invoice_no"] != ""].reset_index(drop=True)
    P["missing"] = [lbl for key, lbl in (("employees", "Employees"), ("agreement", "Agreement & Pay Scale"), ("attendance", "Attendance"), ("wage", "Wage Sheet"),
                                         ("bank", "Bank Payment"), ("pfesic", "PF-ESIC"), ("challan", "PF-ESIC Challan"), ("billing", "Billing")) if key not in sheets]
    P["warnings"] = warn
    return P


def master_preview(P):
    rows = []
    for key, lbl in (("employees", "Employees"), ("agreement", "Agreement & Pay Scale"), ("attendance", "Attendance"), ("wage", "Wage Sheet (vendor)"), ("bank", "Bank Payment"),
                     ("ecr", "PF-ESIC (ECR)"), ("challan", "Challans"), ("billing", "Billing")):
        d = P.get(key)
        if d is None:
            continue
        unrouted = int((d["service"] == "").sum()) if "service" in d and key not in ("challan",) else 0
        rows.append({"Sheet": lbl, "Rows": len(d), "Services found": ", ".join(sorted({s for s in d["service"] if s})) if "service" in d else "all", "Rows with no service": unrouted})
    return pd.DataFrame(rows)


def apply_master(client_id, audit_id, month, P, fallback_vendor=None):
    """Write everything from parse_master() into the database. Returns (vendor_id, report DataFrame)."""
    rep = []
    v = P.get("vendor")
    if v and v.get("name"):
        df = pd.DataFrame([{**{k: v.get(k, "") for k in VENDOR_FIELDS}}])
        import_vendors(client_id, df)
        vend = q1("SELECT * FROM vendors WHERE client_id=? AND lower(name)=?", (client_id, v["name"].lower()))
    else:
        vend = fallback_vendor
    if not vend:
        raise ValueError("No vendor: add a 'Vendor & Service' sheet, or select a vendor in the workspace first.")
    vid = vend["id"]
    for s in P["services"]:
        if s and q1("SELECT 1 FROM units WHERE vendor_id=? AND lower(service)=?", (vid, s.lower())) is None:
            x("INSERT INTO units(vendor_id,service) VALUES(?,?)", (vid, s))
    units = {norm_name(r["service"]): r["id"] for r in q("SELECT id, service FROM units WHERE vendor_id=?", (vid,))}

    def uid_of(svc):
        k = norm_name(svc)
        if k in units:
            return units[k]
        best = max(((name_sim(k, kk), kk) for kk in units), default=(0, ""))
        return units[best[1]] if best[0] >= 0.8 else None

    def skipped(sheet, n, svc):
        rep.append({"Sheet": sheet, "Service": svc or "(not found)", "Rows saved": 0, "Note": f"{n} row(s) could not be matched to a service and were skipped"})

    def per_service(df, sheet, fn):
        if df is None or not len(df):
            return
        for svc, g in df.groupby("service", dropna=False):
            u = uid_of(svc) if svc else None
            if u is None:
                skipped(sheet, len(g), svc)
                continue
            n = fn(u, g.reset_index(drop=True))
            rep.append({"Sheet": sheet, "Service": next((r["service"] for r in q("SELECT service FROM units WHERE id=?", (u,))), svc), "Rows saved": n, "Note": ""})

    if "employees" in P:
        def f(u, g):
            import_employees(u, g, {})
            return len(g)
        per_service(P["employees"], "Employees", f)
    if "agreement" in P:
        ag = P["agreement"]
        cnt = {}
        if "employees" in P:
            for _, r in P["employees"].iterrows():
                cnt[(norm_name(r["service"]), norm_name(r["designation"]))] = cnt.get((norm_name(r["service"]), norm_name(r["designation"])), 0) + 1

        def f(u, g):
            svc = q1("SELECT service FROM units WHERE id=?", (u,))["service"]
            for _, r in g.iterrows():
                eff = r["from"] or f"{month}-01"
                x("DELETE FROM agreement WHERE unit_id=? AND lower(designation)=? AND IFNULL(effective_from,'')=?", (u, r["designation"].lower(), eff))
                sanc = num(r["sanctioned"]) or cnt.get((norm_name(svc), norm_name(r["designation"])), 1)
                insert_row("agreement", {"unit_id": u, "designation": r["designation"], "skill": (r["skill"] or "Skilled").capitalize(), "sanctioned": sanc,
                                         "basic": num(r["basic"]) + num(r["da"]), "hra": num(r["hra"]), "other": num(r["other"]), "auto_lb": 0, "leave_enc": 0, "bonus": 0,
                                         "effective_from": eff, "pf_applicable": _yes(r["pf"]), "esi_applicable": _yes(r["esi"]),
                                         "uniform": num(r["uniform"]) if r["uniform"] != "" else 0, "insurance_on": 0})
            return len(g)
        ag = ag.assign(service=[s or (P["services"][0] if len(P["services"]) == 1 else "") for s in ag["service"]])
        per_service(ag, "Agreement & Pay Scale", f)
        first = ag[ag["agency_value"] != ""]
        if len(first):
            upd = {}
            if num(first.iloc[0]["agency_value"]):
                upd["agency_value"] = num(first.iloc[0]["agency_value"])
            if first.iloc[0]["gst_rate"] != "":
                upd["gst_rate"] = num(first.iloc[0]["gst_rate"])
            if upd:
                update_row("vendors", vid, upd)
    if "attendance" in P:
        per_service(P["attendance"], "Attendance", lambda u, g: (save_attendance(u, audit_id, month, g), len(g))[1])
    if "wage" in P:
        def f(u, g):
            if "pf_emp" in g:
                g = g.assign(pf_deposited=[num(v) * 2 for v in g["pf_emp"]])
            save_mapped("vendor_wages", u, audit_id, month, g)
            return len(g)
        per_service(P["wage"], "Vendor wage sheet", f)
    if "bank" in P:
        per_service(P["bank"], "Bank payment", lambda u, g: (save_mapped("bank_payments", u, audit_id, month, g), len(g))[1])
    if "ecr" in P:
        def f(u, g):
            for c in ECR_COLS:
                if c not in g:
                    g[c] = 0
            g = g.assign(gross=[num(a) for a in g["gross"]], edli_wages=[num(a) for a in g["epf_wages"]], eps_wages=[num(a) or num(b) for a, b in zip(g["eps_wages"], g["epf_wages"])])
            save_ecr(u, audit_id, month, g)
            return len(g)
        per_service(P["ecr"], "PF ECR", f)
    if "challan" in P and len(P["challan"]):
        unit_rows = q("SELECT id, service FROM units WHERE vendor_id=?", (vid,))
        share = {}
        for u in unit_rows:
            share[u["id"]] = sum(num(r["epf_ee"]) + num(r["eps_er"]) + num(r["diff_er"]) for r in q("SELECT epf_ee, eps_er, diff_er FROM ecr_lines WHERE unit_id=? AND audit_id=? AND month=?", (u["id"], audit_id, month)))
        tot = sum(share.values())
        for u in unit_rows:
            x("DELETE FROM challans WHERE unit_id=? AND audit_id=? AND month=?", (u["id"], audit_id, month))
        n = 0
        for _, r in P["challan"].iterrows():
            kind = "PF" if re.search(r"pf|epf|provident", r["kind"], re.I) else "ESIC"
            for u in unit_rows:
                frac = (share[u["id"]] / tot) if tot else 1.0 / len(unit_rows)
                if kind == "PF" and len(unit_rows) > 1 and tot == 0:
                    frac = 1.0 / len(unit_rows)
                insert_row("challans", {"unit_id": u["id"], "audit_id": audit_id, "month": month, "kind": kind, "trrn": r["trrn"], "paid_on": r["paid_on"],
                                        "total": num(r["total"]) * (frac if len(unit_rows) > 1 else 1), "note": f"Wage month {r['wmonth']}" + (f"; vendor challan Rs {num(r['total']):,.0f} shared by ECR" if len(unit_rows) > 1 else "")})
            n += 1
        rep.append({"Sheet": "Challans", "Service": "all", "Rows saved": n, "Note": "split across services in proportion to ECR contributions" if len(unit_rows) > 1 else ""})
    if "billing" in P:
        def f(u, g):
            x("DELETE FROM invoice_lines WHERE unit_id=? AND audit_id=? AND month=?", (u, audit_id, month))
            for _, r in g.iterrows():
                insert_row("invoice_lines", {"unit_id": u, "audit_id": audit_id, "month": month, "invoice_no": r["invoice_no"], "name": "", "designation": f"Invoice {r['invoice_no']}",
                                             "rate": 0, "days": num(r["count"]), "amount": num(r["taxable"]) or num(r["total"])})
            return len(g)
        per_service(P["billing"], "Billing (invoice, taxable value)", f)
    log("import_master", "vendors", vid, "", f"{len(rep)} blocks for {month}")
    return vid, pd.DataFrame(rep)


def one_file_import_ui(W, key="one"):
    """Single-workbook import: shown on the Input tab."""
    st.markdown("### Import everything for this vendor from ONE Excel file")
    st.caption("One workbook, one sheet per activity (vendor, employees, agreement, attendance, wage sheet, bank, PF-ESIC, challan, billing). "
               "Each sheet is read separately and routed to the right service. The month is the one selected above: " + W["month"])
    st.download_button("Download the blank workbook format", master_template_xlsx(), file_name="Vendor_Input_Template.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"{key}_tpl")
    up = st.file_uploader("Vendor workbook (.xlsx)", type=["xlsx", "xlsm"], key=f"{key}_file")
    if not up:
        return
    data = up.getvalue()
    try:
        P = parse_master(data, up.name)
    except Exception as ex:
        st.error(f"This file could not be read: {ex}")
        return
    v = P.get("vendor")
    st.write(f"**Vendor:** {v['name'] if v else W['vendor'].get('name')}   |   **Services:** {', '.join(P['services']) or '(none found)'}   |   **Month:** {W['month']}")
    for w_ in P["warnings"]:
        st.warning(w_)
    pv = master_preview(P)
    st.dataframe(pv, hide_index=True, width="stretch")
    if P["missing"]:
        st.caption("Sheets not found (skipped): " + ", ".join(P["missing"]))
    if len(pv) and int(pv["Rows with no service"].sum()):
        st.warning("Some rows could not be tied to a service (their Emp ID is not in the Employees sheet). Add the Service column in Employees, or fix the ID.")
    with st.expander("Preview each sheet"):
        for k_ in ("employees", "agreement", "attendance", "wage", "bank", "ecr", "challan", "billing"):
            if k_ in P:
                st.markdown(f"**{k_}**")
                st.dataframe(P[k_].head(15), hide_index=True, width="stretch")
    if st.button("Import all sheets now", type="primary", disabled=ro(), key=f"{key}_go"):
        try:
            vid, rep = apply_master(W["client"]["id"], W["audit"]["id"], W["month"], P, W["vendor"] if W["vendor"].get("id") else None)
        except Exception as ex:
            st.error(str(ex))
            return
        did = save_document(W["client"]["id"], W["unit"].get("id"), W["audit"]["id"], W["month"], "Other", up.name, data, "One-file import")
        st.success("Imported. Each activity tab now shows its own data; open Wage Sheet, Comparison and Recovery & Final Report to see the results.")
        st.dataframe(rep, hide_index=True, width="stretch")


# =====================================================================================
# 4. STREAMLIT UI: shared helpers and pages
# =====================================================================================
CSS = """
<style>
.stApp {background:linear-gradient(180deg,#f3f6fd 0%,#fbf7ff 60%,#f1fbf8 100%);}
.block-container {padding-top: 1.2rem; max-width: 1600px;}
html, body, [class*="css"] {font-family:"Segoe UI","Trebuchet MS",Roboto,Arial,sans-serif;}
h1 {font-weight:900 !important; letter-spacing:-.5px; background:linear-gradient(90deg,#1F3A8A,#7C3AED,#0EA5A4); -webkit-background-clip:text; background-clip:text; color:transparent !important; font-size:2.4rem !important;}
h2, h3 {color:#1F3A8A; font-weight:800 !important;}
h3 {border-left:6px solid #7C3AED; padding-left:10px;}
/* ---------- hero banner ---------- */
.a360-head {position:relative; overflow:hidden; background:linear-gradient(115deg,#0B1F5C 0%,#3B1E8F 45%,#0EA5A4 100%); color:white; padding:26px 32px; border-radius:18px; margin-bottom:18px; box-shadow:0 10px 28px rgba(59,30,143,.28);}
.a360-head:before {content:""; position:absolute; right:-60px; top:-70px; width:260px; height:260px; border-radius:50%; background:rgba(255,255,255,.10);}
.a360-head:after {content:""; position:absolute; right:150px; bottom:-90px; width:200px; height:200px; border-radius:50%; background:rgba(255,193,7,.18);}
.a360-head h2 {color:#fff !important; margin:0; font-size:2.5rem; font-weight:900; letter-spacing:-.5px; border:none !important; padding:0 !important; text-shadow:0 2px 8px rgba(0,0,0,.25);}
.a360-head h2 b {color:#FFD166;}
.a360-head span {display:block; margin-top:6px; opacity:.95; font-size:1.02rem; font-weight:500;}
.a360-head.sm {padding:14px 24px;}
.a360-head.sm h2 {font-size:1.7rem;}
.a360-head .badge {display:inline-block; margin:10px 8px 0 0; padding:3px 12px; border-radius:20px; background:rgba(255,255,255,.18); font-size:.78rem; font-weight:600;}
/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {background:linear-gradient(180deg,#0B1F5C 0%,#2B1B7A 55%,#0b6e76 100%);}
[data-testid="stSidebar"] * {color:#EEF2FF;}
[data-testid="stSidebar"] h3 {color:#FFD166 !important; font-size:1.55rem; font-weight:900; border:none; padding:0; line-height:1.15;}
[data-testid="stSidebar"] [role="radiogroup"] label {background:rgba(255,255,255,.07); border-radius:10px; padding:7px 12px; margin-bottom:5px; transition:all .15s;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background:rgba(255,255,255,.18); transform:translateX(3px);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:linear-gradient(90deg,#FFB703,#FB8500); box-shadow:0 3px 10px rgba(0,0,0,.25);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) * {color:#1b1b1b !important; font-weight:800;}
[data-testid="stSidebar"] button {background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.35); border-radius:10px;}
/* ---------- KPI cards ---------- */
.kpi {border-radius:16px; padding:16px 18px; color:#fff; box-shadow:0 6px 18px rgba(0,0,0,.12); position:relative; overflow:hidden; min-height:92px; font-weight:600; font-size:.92rem;}
.kpi:after {content:""; position:absolute; right:-25px; bottom:-35px; width:110px; height:110px; border-radius:50%; background:rgba(255,255,255,.17);}
.kpi b {display:block; font-size:2.0rem; font-weight:900; margin-top:2px; color:#fff;}
.kpi.c0 {background:linear-gradient(135deg,#2563EB,#1E3A8A);}
.kpi.c1 {background:linear-gradient(135deg,#9333EA,#5B21B6);}
.kpi.c2 {background:linear-gradient(135deg,#F59E0B,#D97706);}
.kpi.c3 {background:linear-gradient(135deg,#10B981,#047857);}
.kpi.c4 {background:linear-gradient(135deg,#EF4444,#B91C1C);}
.chip {display:inline-block; padding:3px 12px; border-radius:14px; font-size:.8rem; margin:0 4px 4px 0; border:1px solid #c8d3e0; font-weight:600;}
.chip.ok {background:#dcfce7; color:#166534; border-color:#86efac;}
.chip.todo {background:#eef2ff; color:#4338ca; border-color:#c7d2fe;}
.chip.warn {background:#fff4e0; color:#9a5b00; border-color:#fcd34d;}
/* ---------- workspace task buttons (segmented control) ---------- */
[data-testid="stButtonGroup"] button {border-radius:12px !important; font-weight:700 !important; border:none !important; color:#fff !important; margin:3px !important; padding:8px 14px !important; box-shadow:0 3px 8px rgba(0,0,0,.14); opacity:.92;}
[data-testid="stButtonGroup"] button:hover {opacity:1; transform:translateY(-2px);}
[data-testid="stButtonGroup"] button:nth-of-type(6n+1) {background:linear-gradient(135deg,#2563EB,#1D4ED8) !important;}
[data-testid="stButtonGroup"] button:nth-of-type(6n+2) {background:linear-gradient(135deg,#7C3AED,#6D28D9) !important;}
[data-testid="stButtonGroup"] button:nth-of-type(6n+3) {background:linear-gradient(135deg,#0891B2,#0E7490) !important;}
[data-testid="stButtonGroup"] button:nth-of-type(6n+4) {background:linear-gradient(135deg,#059669,#047857) !important;}
[data-testid="stButtonGroup"] button:nth-of-type(6n+5) {background:linear-gradient(135deg,#D97706,#B45309) !important;}
[data-testid="stButtonGroup"] button:nth-of-type(6n+6) {background:linear-gradient(135deg,#DB2777,#BE185D) !important;}
[data-testid="stButtonGroup"] button[data-testid*="Active"] {outline:4px solid #FFD166 !important; opacity:1; transform:scale(1.05); box-shadow:0 6px 16px rgba(0,0,0,.3);}
/* ---------- inner tabs ---------- */
button[data-baseweb="tab"] {font-weight:700; font-size:1rem; border-radius:10px 10px 0 0; margin-right:4px; background:#eef2ff; color:#3730A3; padding:8px 16px;}
button[data-baseweb="tab"][aria-selected="true"] {background:linear-gradient(135deg,#4F46E5,#7C3AED); color:#fff;}
[data-baseweb="tab-highlight"] {background:#FFB703 !important; height:4px !important;}
/* ---------- buttons, inputs, expanders ---------- */
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {background:linear-gradient(135deg,#F97316,#EA580C); border:none; color:#fff; font-weight:800; border-radius:12px; box-shadow:0 4px 12px rgba(234,88,12,.35);}
.stButton > button, .stDownloadButton > button {border-radius:12px; font-weight:700; border:1.5px solid #6366F1; color:#3730A3;}
.stButton > button[kind="primary"]:hover {filter:brightness(1.08);}
[data-testid="stExpander"] {border:1.5px solid #C7D2FE; border-radius:14px; background:#ffffffcc;}
[data-testid="stExpander"] summary {font-weight:800; color:#3730A3; background:#EEF2FF; border-radius:12px;}
[data-baseweb="select"] > div, [data-baseweb="input"] > div {border-radius:10px; border-color:#A5B4FC;}
[data-testid="stDataFrame"] {border:2px solid #C7D2FE; border-radius:12px; overflow:hidden; box-shadow:0 4px 14px rgba(99,102,241,.12);}
hr {border-color:#C7D2FE;}
[data-testid="stAlert"] {border-radius:12px;}
</style>
"""
MONEY = "{:,.0f}".format


def ss():
    return st.session_state


def ro():
    return not can_edit(ss().user)


def money_cfg(*names):
    return {n: st.column_config.NumberColumn(n, format="%.0f") for n in names}


def kpi(col, label, value):
    idx = sum(ord(ch) for ch in str(label)) % 5
    col.markdown(f'<div class="kpi c{idx}">{label}<b>{value}</b></div>', unsafe_allow_html=True)


def editor_save(table, orig, edited, fixed, label="Save changes"):
    """Persist a data_editor result: inserts, updates and deletes by 'id'. `fixed` = columns added to every new row."""
    if ro():
        st.caption("View-only role: changes cannot be saved.")
        return False
    if st.button(label, type="primary", key=f"save_{table}_{label}"):
        keep = set()
        for _, r in edited.iterrows():
            data = {c: (None if (isinstance(r[c], float) and math.isnan(r[c])) else r[c]) for c in edited.columns if c != "id"}
            data = {k: (v.item() if hasattr(v, "item") else v) for k, v in data.items()}
            if pd.isna(r.get("id")):
                if not any(str(v).strip() for k, v in data.items() if v not in (None, 0, 0.0, 1, True)):
                    continue
                keep.add(insert_row(table, {**data, **fixed}))
            else:
                rid = int(r["id"])
                keep.add(rid)
                update_row(table, rid, data)
        old = set(int(i) for i in orig["id"]) if len(orig) else set()
        for rid in old - keep:
            x(f"DELETE FROM {table} WHERE id=?", (rid,))
        log("edit_table", table, "", "", f"{len(keep)} rows")
        st.success("Saved.")
        st.rerun()
    return False


def period_months(a):
    try:
        return months_between(dt.date.fromisoformat(a["period_from"]), dt.date.fromisoformat(a["period_to"]))
    except Exception:
        return []


def df_download(label, df, name):
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=name, mime="text/csv")


BRAND_SUGGESTIONS = ["ManpowerIQ 360", "360 Audit of the Manpower", "WageGuard 360", "Workforce Assurance 360", "SahiVetan 360 (सही वेतन)",
                     "Shramik Audit Pro", "PayVerify 360", "TrueWage Audit Suite", "ManPower Audit Pro 360"]


def brand():
    b = get_setting("brand_name", "")
    return APP_NAME if (not b or b == "360 Audit of the Manpower") else b


def brand_html(name):
    """Big bold title; a trailing '360' is highlighted."""
    n = html_escape(name)
    return re.sub(r"(360)", r"<b>\1</b>", n)


def hero(title=None, sub="Manpower due-diligence audit for RWAs, condominiums and facility contracts", small=False, badges=()):
    t = brand_html(title or brand())
    bd = "".join(f'<span class="badge">{b}</span>' for b in badges)
    st.markdown(f'<div class="a360-head{" sm" if small else ""}"><h2>{t}</h2><span>{sub}</span>{bd}</div>', unsafe_allow_html=True)


def chip(text, state="todo"):
    return f'<span class="chip {state}">{text}</span>'


# ----- login -------------------------------------------------------------------------
def page_login():
    hero(badges=("Attendance", "Wages", "Bank", "PF / ESIC", "Billing", "Recovery"))
    if not q("SELECT 1 FROM users LIMIT 1"):
        st.subheader("First-time setup: create the Admin account")
        with st.form("first"):
            u = st.text_input("Admin username", "admin")
            n = st.text_input("Full name")
            p1 = st.text_input("Password (min 8 characters)", type="password")
            p2 = st.text_input("Repeat password", type="password")
            if st.form_submit_button("Create Admin", type="primary"):
                if p1 != p2:
                    st.error("Passwords do not match.")
                else:
                    try:
                        create_user(u, p1, "Admin", n, must_change=0)
                        st.success("Admin created. Please sign in.")
                        st.rerun()
                    except Exception as ex:
                        st.error(str(ex))
        return
    c1, c2, c3 = st.columns([1, 1.2, 1])
    with c2, st.form("login"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary", width="stretch"):
            user, err = authenticate(u, p)
            if user:
                ss().user = user
                ss().last_active = dt.datetime.now()
                st.rerun()
            else:
                st.error(err)


def page_force_password():
    st.subheader("Set a new password")
    with st.form("pw"):
        p1 = st.text_input("New password (min 8 characters)", type="password")
        p2 = st.text_input("Repeat", type="password")
        if st.form_submit_button("Save", type="primary"):
            if p1 != p2 or len(p1) < 8:
                st.error("Passwords must match and be at least 8 characters.")
            else:
                x("UPDATE users SET pw_hash=?, must_change=0 WHERE id=?", (hash_pw(p1), ss().user["id"]))
                ss().user["must_change"] = 0
                log("change_password", "user", ss().user["id"])
                st.rerun()


# ----- home --------------------------------------------------------------------------
def page_home():
    hero(badges=("Attendance", "Wage sheet", "Bank payment", "PF / ESIC", "Billing", "Recovery from vendor"))
    st.title("Dashboard")
    cl = visible_clients(ss().user)
    ids = [c["id"] for c in cl] or [0]
    ph = ",".join("?" * len(ids))
    audits = q(f"SELECT a.*, c.name cname FROM audits a JOIN clients c ON c.id=a.client_id WHERE a.client_id IN ({ph}) ORDER BY a.id DESC", ids)
    c = st.columns(4)
    kpi(c[0], "Clients", len(cl))
    kpi(c[1], "Audits", len(audits))
    kpi(c[2], "Open (draft / in progress)", sum(1 for a in audits if a["status"] != "Final"))
    kpi(c[3], "Documents stored", q(f"SELECT COUNT(*) n FROM documents WHERE client_id IN ({ph})", ids)[0]["n"])
    with st.expander("Start here: how to use this software and share it with staff"):
        st.markdown(GUIDE)
        st.write("Staff on the office network open:")
        st.code(lan_url())
    st.subheader("Recent audits")
    if audits:
        st.dataframe(pd.DataFrame(audits)[["cname", "period_type", "period_from", "period_to", "status", "created_by", "created_at"]]
                     .rename(columns={"cname": "Client", "period_type": "Type", "period_from": "From", "period_to": "To", "status": "Status",
                                      "created_by": "By", "created_at": "Created"}).head(15), width="stretch", hide_index=True)
    else:
        st.info("No audits yet. Create a client under Clients, then start an audit in Audit Workspace.")
    if not cl and ss().user["role"] == "Admin":
        if st.button("Load a demo client with sample data (to try the flow)"):
            cid = seed_demo()
            st.success("Demo client created (invented data).")
            st.rerun()


# ----- clients -----------------------------------------------------------------------
def page_clients():
    st.title("Client Master")
    cl = visible_clients(ss().user)
    names = ["+ New client"] + [c["name"] for c in cl]
    sel = st.selectbox("Client", names)
    cur = next((c for c in cl if c["name"] == sel), {})
    if ro():
        st.info("View-only role.")
    with st.form("client_form"):
        a, b = st.columns(2)
        name = a.text_input("Client name *", cur.get("name", ""))
        firm = b.text_input("Our firm / engagement name", cur.get("firm", "") or get_setting("firm_name", ""))
        addr = st.text_area("Address", cur.get("address", "") or "", height=70)
        c1, c2, c3, c4 = st.columns(4)
        city = c1.text_input("City", cur.get("city", "") or "")
        state = c2.text_input("State", cur.get("state", "Haryana") or "Haryana")
        pin = c3.text_input("PIN", cur.get("pin", "") or "")
        gstin = c4.text_input("GSTIN", cur.get("gstin", "") or "")
        d1, d2, d3, d4 = st.columns(4)
        contact = d1.text_input("Contact person", cur.get("contact", "") or "")
        phone = d2.text_input("Phone", cur.get("phone", "") or "")
        ref = d3.text_input("Engagement reference", cur.get("engagement_ref", "") or "")
        dp = d4.selectbox("Default audit period", PERIOD_TYPES, index=PERIOD_TYPES.index(cur.get("default_period") or "Monthly"))
        rem = st.text_area("Remarks", cur.get("remarks", "") or "", height=60)
        if st.form_submit_button("Save client", type="primary", disabled=ro()):
            if not name.strip():
                st.error("Client name is required.")
            else:
                data = {"name": name.strip(), "firm": firm, "address": addr, "city": city, "state": state, "pin": pin, "gstin": gstin,
                        "contact": contact, "phone": phone, "engagement_ref": ref, "default_period": dp, "remarks": rem}
                if cur:
                    update_row("clients", cur["id"], data)
                    log("update_client", "client", cur["id"])
                else:
                    cid = insert_row("clients", {**data, "created_at": now_s()})
                    log("create_client", "client", cid)
                    if ss().user["role"] != "Admin":
                        x("INSERT OR IGNORE INTO user_clients(user_id,client_id) VALUES(?,?)", (ss().user["id"], cid))
                st.success("Saved.")
                st.rerun()
    if cur:
        st.subheader("Vendors under this client")
        v = dfq("SELECT v.name Vendor, GROUP_CONCAT(u.service, ', ') Services, v.agency_type, v.agency_value, v.gst_rate FROM vendors v "
                "LEFT JOIN units u ON u.vendor_id=v.id WHERE v.client_id=? GROUP BY v.id", (cur["id"],))
        st.dataframe(v, width="stretch", hide_index=True) if len(v) else st.caption("No vendors yet. Add them in Audit Workspace > Vendor & Service, or import an Excel list below.")
        with st.expander("Import vendors from Excel / CSV"):
            vendor_import_ui(cur["id"], "cl")
        st.subheader("Delete this client")
        if ss().user["role"] != "Admin":
            st.caption("Only the Admin can delete a client.")
        else:
            st.warning("Deleting removes the client with all its vendors, employees, audits, uploaded documents and results. "
                       "A backup zip is taken first (Admin > Backup and restore) so it can be restored.")
            typed = st.text_input("Type the client name exactly to confirm", key="del_client_txt")
            if st.button("Delete client permanently", type="primary", disabled=(typed.strip() != cur["name"])):
                p = delete_client(cur["id"])
                for k in ("ws_client", "ws_audit"):
                    ss()[k] = None
                st.success(f"Deleted. Backup saved: {os.path.basename(p)}")
                st.rerun()


def vendor_import_ui(client_id, key):
    """Upload an Excel/CSV list of vendors, map the columns, import (adds new, updates existing by vendor name)."""
    up = st.file_uploader("Vendor list (xlsx, xls, csv)", type=["xlsx", "xls", "csv"], key=f"vi_up_{key}")
    st.caption("Columns it understands: vendor name, services (several allowed, separated by comma), GSTIN, PAN, PF code, ESIC code, contact, "
               "agreement no/date, effective date, agency %, GST %, management fee, address.")
    tmpl = pd.DataFrame([{"Vendor name": "ABC Security Services", "Services": "Security, Housekeeping", "GSTIN": "", "PAN": "", "PF code": "", "ESIC code": "",
                          "Contact": "", "Agreement no": "", "Agency %": 6, "GST %": 18, "Management fee": 0, "Address": ""}])
    st.download_button("Download blank template", tmpl.to_csv(index=False).encode("utf-8-sig"), file_name="vendor_import_template.csv", key=f"vi_t_{key}")
    if not up:
        return
    try:
        tabs = read_tables(up.name, up.getvalue())
    except Exception as ex:
        st.error(str(ex))
        return
    if not tabs:
        st.warning("No table found.")
        return
    label = st.selectbox("Sheet", [t[0] for t in tabs], key=f"vi_tab_{key}")
    raw = dict(tabs)[label]
    hr = st.number_input("Header row (0 = first row)", 0, max(len(raw) - 1, 0), detect_header_row(raw, ("name",)), key=f"vi_hr_{key}")
    headers = [str(h) for h in raw.iloc[hr]]
    opts = ["(none)"] + [f"{j}: {h}" for j, h in enumerate(headers)]
    guess = guess_vendor_mapping(headers)
    cols = st.columns(4)
    mp = {}
    for i, f in enumerate(VENDOR_FIELDS):
        g = guess.get(f)
        sel = cols[i % 4].selectbox(f, opts, index=(g + 1) if g is not None else 0, key=f"vi_{key}_{f}")
        mp[f] = None if sel == "(none)" else int(sel.split(":")[0])
    prev = apply_mapping(raw, hr, mp)
    st.dataframe(prev.head(20), width="stretch", hide_index=True)
    if st.button(f"Import {len(prev)} vendor row(s)", type="primary", disabled=ro(), key=f"vi_go_{key}"):
        a, u, sv = import_vendors(client_id, prev)
        st.success(f"{a} vendor(s) added, {u} updated, {sv} service(s) added.")
        st.rerun()


# ----- history -----------------------------------------------------------------------
def page_history():
    st.title("History of audits")
    cl = visible_clients(ss().user)
    if not cl:
        st.info("No clients.")
        return
    ids = [c["id"] for c in cl]
    ph = ",".join("?" * len(ids))
    a = dfq(f"SELECT a.id, c.name Client, a.period_type Type, a.period_from 'From', a.period_to 'To', a.status Status, a.version Version, "
            f"a.created_by 'By', a.created_at Created, a.note Note FROM audits a JOIN clients c ON c.id=a.client_id WHERE a.client_id IN ({ph}) ORDER BY a.id DESC", ids)
    f1, f2 = st.columns(2)
    fc = f1.multiselect("Client", [c["name"] for c in cl])
    fs = f2.multiselect("Status", ["Draft", "In progress", "Final"])
    if fc:
        a = a[a["Client"].isin(fc)]
    if fs:
        a = a[a["Status"].isin(fs)]
    st.dataframe(a, width="stretch", hide_index=True)
    if len(a):
        pick = st.selectbox("Open an audit", a["id"], format_func=lambda i: f"#{i}  {a[a['id'] == i]['Client'].iloc[0]}  {a[a['id'] == i]['From'].iloc[0]}")
        c1, c2 = st.columns(2)
        if c1.button("Open in Audit Workspace"):
            row = q1("SELECT * FROM audits WHERE id=?", (int(pick),))
            ss().ws_client, ss().ws_audit = row["client_id"], row["id"]
            ss().page = "Audit Workspace"
            st.rerun()
        if c2.button("Copy as a new audit (carry agreement and employees forward)", disabled=ro()):
            row = q1("SELECT * FROM audits WHERE id=?", (int(pick),))
            nid = insert_row("audits", {"client_id": row["client_id"], "period_type": row["period_type"], "period_from": row["period_from"],
                                        "period_to": row["period_to"], "fy": row["fy"], "created_by": ss().user["username"], "created_at": now_s(),
                                        "version": (row["version"] or 1) + 1, "note": f"Copy of #{row['id']}"})
            log("copy_audit", "audit", nid, row["id"], "")
            st.success(f"Audit #{nid} created. Agreement and employees belong to the vendor, so they are already shared. Edit its dates in the workspace.")


# ----- documents ---------------------------------------------------------------------
def doc_upload_ui(cl, key="du", fixed=None):
    """Upload one or more files to the document store, filed by client / vendor-service / period / type."""
    fixed = fixed or {}
    c1, c2, c3, c4 = st.columns([1.3, 1.6, 0.9, 1.2])
    cid = c1.selectbox("Client", [c["id"] for c in cl], format_func=lambda i: next(c["name"] for c in cl if c["id"] == i), key=f"{key}_c")
    units = q("SELECT u.id, v.name vn, u.service FROM units u JOIN vendors v ON v.id=u.vendor_id WHERE v.client_id=? ORDER BY v.name, u.service", (cid,))
    uid = c2.selectbox("Vendor / service (optional)", [0] + [u["id"] for u in units], key=f"{key}_u",
                       format_func=lambda i: "General (not linked to a vendor)" if i == 0 else next(f"{u['vn']} / {u['service']}" for u in units if u["id"] == i))
    month = c3.text_input("Period (YYYY-MM)", dt.date.today().strftime("%Y-%m"), key=f"{key}_m")
    dtype = c4.selectbox("Document type", DOC_TYPES, key=f"{key}_t")
    files = st.file_uploader("Files (you can select several)", accept_multiple_files=True, key=f"{key}_f")
    note = st.text_input("Note (optional)", key=f"{key}_n")
    if files and st.button(f"Save {len(files)} file(s)", type="primary", disabled=ro(), key=f"{key}_go"):
        if month and not re.fullmatch(r"\d{4}-\d{2}", month.strip()):
            st.error("Period must look like 2026-09.")
            return
        aud = q1("SELECT id FROM audits WHERE client_id=? AND substr(period_from,1,7)<=? AND substr(period_to,1,7)>=? ORDER BY id DESC", (cid, month.strip(), month.strip()))
        for f in files:
            save_document(cid, uid or None, aud["id"] if aud else None, month.strip(), dtype, f.name, f.getvalue(), note)
        st.success(f"{len(files)} file(s) saved.")
        st.rerun()


def page_documents():
    st.title("Document browser")
    cl = visible_clients(ss().user)
    if not cl:
        st.info("Create a client first (Clients).")
        return
    with st.expander("Upload documents (agreement, attendance, pay slips, PF challan, ECR, bank sheet, invoice...)", expanded=True):
        doc_upload_ui(cl)
    st.caption("Files uploaded here are only stored. To make the app read attendance, wage sheets, ECR, bank or invoice data, upload them in Audit Workspace > Input.")
    ids = [c["id"] for c in cl]
    ph = ",".join("?" * len(ids))
    d = dfq(f"SELECT d.id, c.name Client, IFNULL(v.name || ' - ' || u.service, '') Vendor, d.month Period, d.doc_type Type, d.filename File, "
            f"d.version Ver, d.uploaded_by 'Uploaded by', d.uploaded_at 'Uploaded at', d.note Note, d.path FROM documents d "
            f"JOIN clients c ON c.id=d.client_id LEFT JOIN units u ON u.id=d.unit_id LEFT JOIN vendors v ON v.id=u.vendor_id "
            f"WHERE d.client_id IN ({ph}) ORDER BY d.id DESC", ids)
    if d.empty:
        st.info("No documents uploaded yet.")
        return
    c1, c2, c3, c4 = st.columns(4)
    fc = c1.multiselect("Client", sorted(d["Client"].unique()))
    ft = c2.multiselect("Type", sorted(d["Type"].unique()))
    fp = c3.multiselect("Period", sorted(d["Period"].dropna().unique()))
    fx = c4.text_input("File name contains")
    for col, vals in (("Client", fc), ("Type", ft), ("Period", fp)):
        if vals:
            d = d[d[col].isin(vals)]
    if fx:
        d = d[d["File"].str.contains(fx, case=False, na=False)]
    st.dataframe(d.drop(columns=["path"]), width="stretch", hide_index=True)
    if len(d):
        pick = st.selectbox("Select a document", d["id"], format_func=lambda i: f"#{i}  {d[d['id'] == i]['File'].iloc[0]}")
        row = d[d["id"] == pick].iloc[0]
        if os.path.exists(row["path"]):
            with open(row["path"], "rb") as f:
                st.download_button("Download", f.read(), file_name=row["File"])
            if row["File"].lower().endswith((".png", ".jpg", ".jpeg")):
                st.image(row["path"])
        else:
            st.error("File is missing on disk.")
        if not ro() and st.button("Delete this document"):
            _rm_docs("id=?", (int(pick),))
            log("delete_document", "document", int(pick))
            st.rerun()


# ----- compliance master -------------------------------------------------------------
def page_compliance():
    st.title("Compliance Master")
    st.warning("These defaults were loaded for Haryana as on 6 Dec 2026 from sources available at the time. "
               "Verify each rate against the current notification before relying on it, and record the date in 'Verified on'. "
               "A rate with a later 'Effective from' takes over from that date; older rows stay for earlier periods.")
    df = dfq("SELECT id, key, head, value, effective_from, basis, verified_on FROM compliance ORDER BY key, effective_from")
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=["id"] if ro() else ["id"],
                        column_config={"id": None, "key": st.column_config.TextColumn("Key (do not rename)"), "head": "Head",
                                       "value": st.column_config.NumberColumn("Value", format="%.4f"),
                                       "effective_from": st.column_config.TextColumn("Effective from (YYYY-MM-DD)"),
                                       "basis": "Legal basis / notification", "verified_on": "Verified on"}, key="comp_ed")
    bad = [r for _, r in ed.iterrows() if str(r["effective_from"]).strip() and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(r["effective_from"]).strip())]
    if bad:
        st.error("Effective-from dates must look like 2026-09-17.")
    elif editor_save("compliance", df, ed, {}):
        pass
    st.subheader("Calculation profile")
    prof = get_setting("calc_profile", "sheet")
    new = st.radio("Method used for wage sheets", ["sheet", "law"], index=0 if prof == "sheet" else 1, horizontal=True,
                   format_func=lambda s: {"sheet": "Sheet method (same as my Wages Register workbook)", "law": "Law method (wage floor, ESI wage heads, prorated PF ceiling)"}[s],
                   disabled=ro())
    if new != prof:
        set_setting("calc_profile", new)
        log("set_profile", "settings", "calc_profile", prof, new)
        st.rerun()
    st.caption("Sheet method: PF on basic capped at the sheet ceiling below; LWF flat each month; OT at the sheet multiple. "
               "Law method: PF ceiling follows the dated rows above (a month with a ceiling change is prorated by days).")
    c = st.columns(4)
    vals = {}
    for col, (k, lab) in zip(c, [("divisor", "Day divisor"), ("sheet_pf_ceiling", "Sheet PF ceiling (Rs)"), ("sheet_ot_multiple", "Sheet OT multiple"),
                                 ("leave_enc_params", "Leave encashment: basic/a*b/c")]):
        vals[k] = col.text_input(lab, get_setting(k), disabled=ro())
    st.text_input("ESI wage excludes these heads (comma separated)", get_setting("esi_exclude_heads", ""), key="esi_ex", disabled=ro())
    if st.button("Save parameters", disabled=ro()):
        for k, v in vals.items():
            set_setting(k, v)
        set_setting("esi_exclude_heads", ss().esi_ex)
        log("set_params", "settings", "", "", json.dumps(vals))
        st.success("Saved.")


# ----- admin -------------------------------------------------------------------------
def page_admin():
    st.title("Administration")
    if ss().user["role"] != "Admin":
        st.error("Admin only.")
        return
    t1, t2, t3, t4 = st.tabs(["Users", "Backup and restore", "Audit trail", "Firm settings"])
    with t1:
        u = dfq("SELECT id, username, full_name, role, active, locked_until, created_at FROM users ORDER BY id")
        st.dataframe(u, width="stretch", hide_index=True)
        with st.form("newuser"):
            c = st.columns(4)
            un, fn = c[0].text_input("Username"), c[1].text_input("Full name")
            rl, pw = c[2].selectbox("Role", ROLES, index=1), c[3].text_input("Temporary password", type="password")
            if st.form_submit_button("Create user", type="primary"):
                try:
                    create_user(un, pw, rl, fn)
                    st.success("User created; they must change the password at first login.")
                    st.rerun()
                except Exception as ex:
                    st.error(str(ex))
        users = q("SELECT * FROM users ORDER BY username")
        if users:
            pick = st.selectbox("Manage user", users, format_func=lambda r: f"{r['username']} ({r['role']})")
            cls = q("SELECT * FROM clients ORDER BY name")
            have = [r["client_id"] for r in q("SELECT client_id FROM user_clients WHERE user_id=?", (pick["id"],))]
            sel = st.multiselect("Clients this user can see (Admin sees all)", [c["id"] for c in cls], default=have,
                                 format_func=lambda i: next(c["name"] for c in cls if c["id"] == i))
            c1, c2, c3 = st.columns(3)
            if c1.button("Save client access"):
                x("DELETE FROM user_clients WHERE user_id=?", (pick["id"],))
                for i in sel:
                    x("INSERT INTO user_clients(user_id,client_id) VALUES(?,?)", (pick["id"], i))
                log("assign_clients", "user", pick["id"], "", str(sel))
                st.success("Saved.")
            newrole = c2.selectbox("Role", ROLES, index=ROLES.index(pick["role"]), key="nr")
            if c2.button("Change role"):
                update_row("users", pick["id"], {"role": newrole})
                log("change_role", "user", pick["id"], pick["role"], newrole)
                st.rerun()
            tmp = c3.text_input("Reset password to", type="password", key="rp")
            if c3.button("Reset password"):
                if len(tmp) >= 8:
                    update_row("users", pick["id"], {"pw_hash": hash_pw(tmp), "must_change": 1, "failed": 0, "locked_until": None})
                    log("reset_password", "user", pick["id"])
                    st.success("Reset.")
                else:
                    st.error("Minimum 8 characters.")
            if pick["id"] != ss().user["id"]:
                if st.button("Deactivate" if pick["active"] else "Re-activate"):
                    update_row("users", pick["id"], {"active": 0 if pick["active"] else 1})
                    st.rerun()
    with t2:
        st.caption(f"Data folder: {DATA_DIR}. A backup is taken automatically once a day and the last 30 are kept.")
        if st.button("Take a backup now"):
            st.success(f"Saved {make_backup()}")
        files = sorted([f for f in os.listdir(BACKUP_DIR) if f.endswith(".zip")], reverse=True)
        if files:
            pick = st.selectbox("Download a backup", files)
            with open(os.path.join(BACKUP_DIR, pick), "rb") as f:
                st.download_button("Download", f.read(), file_name=pick)
        up = st.file_uploader("Restore from a backup zip (replaces ALL current data after taking a safety backup)", type=["zip"])
        if up and st.checkbox("I understand this overwrites current data") and st.button("Restore now", type="primary"):
            try:
                restore_backup(up.getvalue())
                st.success("Restored. Please sign in again.")
                ss().user = None
            except Exception as ex:
                st.error(str(ex))
    with t3:
        lg = dfq("SELECT ts, username, action, entity, entity_id, old, new FROM audit_log ORDER BY id DESC LIMIT 2000")
        st.dataframe(lg, width="stretch", hide_index=True)
        df_download("Download log", lg, "audit_trail.csv")
    with t4:
        fn = st.text_input("Firm name (printed on reports)", get_setting("firm_name", ""))
        cur_b = get_setting("brand_name", "") or APP_NAME
        b1, b2 = st.columns(2)
        pick_b = b1.selectbox("Software name (suggestions)", BRAND_SUGGESTIONS + ["(type my own)"], index=BRAND_SUGGESTIONS.index(cur_b) if cur_b in BRAND_SUGGESTIONS else len(BRAND_SUGGESTIONS))
        own_b = b2.text_input("Own name (used if 'type my own' is chosen)", cur_b if cur_b not in BRAND_SUGGESTIONS else "")
        new_brand = own_b.strip() if pick_b == "(type my own)" else pick_b
        f1, f2, f3, f4 = st.columns(4)
        frn = f1.text_input("FRN", get_setting("firm_frn", ""))
        sig = f2.text_input("Signatory (name, designation)", get_setting("firm_signatory", ""))
        udin = f3.text_input("UDIN", get_setting("firm_udin", ""))
        plc = f4.text_input("Place", get_setting("firm_place", "Gurugram"))
        sm = st.number_input("Auto sign-out after (minutes of inactivity)", 5, 600, int(get_setting("session_minutes", "60")))
        cm = st.text_area("Attendance code values (JSON): how many paid days each code counts", get_setting("code_map"), height=100)
        if st.button("Save settings"):
            try:
                json.loads(cm)
            except Exception:
                st.error("Code map is not valid JSON.")
            else:
                set_setting("firm_name", fn)
                set_setting("brand_name", new_brand or APP_NAME)
                set_setting("firm_frn", frn)
                set_setting("firm_signatory", sig)
                set_setting("firm_udin", udin)
                set_setting("firm_place", plc)
                set_setting("session_minutes", sm)
                set_setting("code_map", cm)
                log("set_firm_settings", "settings")
                st.success("Saved.")


# ----- help & support ----------------------------------------------------------------
def lan_url():
    import socket
    ip = ""
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.connect(("10.255.255.255", 1))
        ip = sk.getsockname()[0]
        sk.close()
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "<this-PC-name>"
    try:
        port = st.get_option("server.port")
    except Exception:
        port = 8501
    return f"http://{ip}:{port}"


GUIDE = """
**Order of work (left to right in Audit Workspace)**
1. **Clients**: create the client (name, address, default period). Admin can also delete a client.
2. **Vendor & Service**: add the vendor and tick the services it supplies (Security, Housekeeping, Technical...). You can also import a vendor list from Excel.
3. **Employees**: type or import the employee list and salary heads.
4. **Input**: upload attendance (Excel, Word, PDF or scan). The app builds the attendance sheet; check it and save. Also upload vendor wage sheet, pay slips, bank sheet, invoice, PF ECR, PF/ESI challan.
5. **Agreement & Pay Scale**: enter the agreed rates, or paste the price schedule (Annexure B) from the agreement.
6. **Wage Sheet**: wages as per audit, built from attendance and the agreement.
7. **Comparison**, **PF / ESIC**, **Billing**: audit versus vendor wage sheet, bank, ECR/challan and invoice.
8. **Variance & Report**: summary, flags, Excel and PDF report. **Issues**: queries sent to the vendor.

**Tips**: the colour chips under the selectors show what is already uploaded. Statutory rates sit in Compliance Master and can be edited. Documents uploaded anywhere appear in the Document browser.
"""


def page_help():
    st.title("Help and support")
    t1, t2, t3 = st.tabs(["How to use", "Report a problem or ask for a change", "Tickets"])
    with t1:
        st.markdown(GUIDE)
        st.subheader("Share with office staff")
        st.write("Staff on the same office network open this address in a browser (the PC running the app must stay on):")
        st.code(lan_url())
        st.caption("The Admin creates a login for each person under Admin > Users. If the page does not open from another PC, allow port 8501 in Windows Firewall on this PC.")
    with t2:
        st.caption("Describe what happened and what you expected. Attach a screenshot if you can. The Admin sees every ticket, and can paste it to Claude to get the fix.")
        pages = PAGES + ["Audit Workspace: " + s_ for s_ in STEPS]
        with st.form("ticket_form", clear_on_submit=True):
            pg = st.selectbox("Where were you?", pages)
            msg = st.text_area("What went wrong, or what would you like added?", height=140)
            shot = st.file_uploader("Screenshot or file (optional)", type=["png", "jpg", "jpeg", "pdf", "xlsx", "docx"])
            if st.form_submit_button("Send", type="primary"):
                if not msg.strip():
                    st.error("Please write a message.")
                else:
                    tid = insert_row("tickets", {"username": ss().user["username"], "page": pg, "message": msg.strip(), "status": "Open", "created_at": now_s()})
                    if shot:
                        tdir = os.path.join(DATA_DIR, "tickets")
                        os.makedirs(tdir, exist_ok=True)
                        path = os.path.join(tdir, f"{tid}_" + re.sub(r"[^A-Za-z0-9._-]", "_", shot.name))
                        with open(path, "wb") as f:
                            f.write(shot.getvalue())
                        update_row("tickets", tid, {"file_path": path})
                    log("ticket", "ticket", tid, "", pg)
                    st.success(f"Ticket #{tid} sent.")
    with t3:
        admin = ss().user["role"] == "Admin"
        rows = q("SELECT * FROM tickets ORDER BY id DESC") if admin else q("SELECT * FROM tickets WHERE username=? ORDER BY id DESC", (ss().user["username"],))
        if not rows:
            st.info("No tickets yet.")
        for r in rows[:100]:
            with st.expander(f"#{r['id']}  {r['status']}  |  {r['username']}  |  {r['page']}  |  {r['created_at']}"):
                st.write(r["message"])
                if r["file_path"] and os.path.exists(r["file_path"]):
                    if r["file_path"].lower().endswith((".png", ".jpg", ".jpeg")):
                        st.image(r["file_path"])
                    else:
                        with open(r["file_path"], "rb") as f:
                            st.download_button("Download attachment", f.read(), file_name=os.path.basename(r["file_path"]), key=f"tf_{r['id']}")
                if r["reply"]:
                    st.info(f"Reply: {r['reply']}")
                if admin:
                    rep = st.text_area("Reply / note", r["reply"] or "", key=f"tr_{r['id']}")
                    stt = st.selectbox("Status", ["Open", "In progress", "Done"], index=["Open", "In progress", "Done"].index(r["status"] or "Open"), key=f"ts_{r['id']}")
                    if st.button("Save", key=f"tb_{r['id']}"):
                        update_row("tickets", r["id"], {"reply": rep, "status": stt, "replied_at": now_s()})
                        st.rerun()


# ----- tab: final calculation, recovery and report ---------------------------------------------
def recovery_for(W, basis="auto"):
    R = compute(W)
    det, s = build_recovery(R["ws"], R["cmp"], R["stat"], R["bsum"], basis)
    return R, det, s


def tab_recovery(W, R):
    st.subheader("Final calculation, recovery from vendor and corrected wages")
    st.caption("Payable as per audit is compared with what was actually paid. Short payments and excess payments are shown employee-wise "
               "(positive figures only, as in the verification report). PF short deposit and excess billing are added to get the amount to be recovered from the vendor.")
    c1, c2 = st.columns([1.2, 3])
    basis = c1.radio("Payment evidence", ["auto", "bank", "vendor"], horizontal=True, format_func=lambda x: {"auto": "Auto", "bank": "Bank statement", "vendor": "Vendor wage sheet"}[x],
                     help="Auto uses the bank payments when any are uploaded, otherwise the vendor wage sheet.")
    tol = c2.number_input("Ignore differences up to (Rs)", 0.0, 100.0, 1.0)
    det, s = build_recovery(R["ws"], R["cmp"], R["stat"], R["bsum"], basis, tol)
    if not len(det):
        st.info("No attendance yet for this month. Upload attendance first (Input tab).")
        return
    paid_k = [k for k in s if k.startswith("Amount actually paid")][0]
    k = st.columns(5)
    kpi(k[0], "Net payable (audit)", MONEY(s["Net payable as per audit"]))
    kpi(k[1], "Actually paid", MONEY(s[paid_k]))
    kpi(k[2], "Short paid", MONEY(s["Short paid (positive figures only)"]))
    kpi(k[3], "Excess paid", MONEY(s["Excess paid (positive figures only)"]))
    kpi(k[4], "Recoverable from vendor", MONEY(s["Recoverable from vendor"]))
    stmt = pd.DataFrame([
        ["Net payable to staff as per audit", s["Net payable as per audit"]],
        [f"Amount paid ({s['basis']} evidence)", s[paid_k]],
        ["A. Short paid to employees", s["Short paid (positive figures only)"]],
        ["B. PF short deposited", s["PF short deposited"]],
        ["C. Excess billing in vendor invoice", s["Excess billing"]],
        ["Amount to be recovered / withheld from vendor (A+B+C)", s["Recoverable from vendor"]],
        ["Memo: excess paid to employees (not recoverable, shown for information)", s["Excess paid (positive figures only)"]],
    ], columns=["Particulars", "Rs"])
    stmt["Rs"] = stmt["Rs"].map(MONEY)
    st.dataframe(stmt, hide_index=True, width="stretch")
    if s["Employees without payment proof"]:
        st.warning(f"{s['Employees without payment proof']} employee(s) have no matching payment proof. Their full payable amount is counted as short paid until proof is uploaded (Bank Payment tab).")
    tabs = st.tabs(["Short paid", "Excess paid", "All employees", "Corrected wage sheet"])
    with tabs[0]:
        d = det[det["Short paid"] > 0][["Emp code", "Name", "Designation", "Payable as per audit", "Actually paid", "Short paid", "Remark"]]
        st.dataframe(d, hide_index=True, width="stretch")
    with tabs[1]:
        d = det[det["Excess paid"] > 0][["Emp code", "Name", "Designation", "Payable as per audit", "Actually paid", "Excess paid", "Remark"]]
        st.dataframe(d, hide_index=True, width="stretch")
    with tabs[2]:
        st.dataframe(det, hide_index=True, width="stretch")
    corrected = R["ws"].drop(columns=["rates_json", "earned_json", "rate_found", "in_master", "pf_wage", "esi_ok"], errors="ignore").copy()
    corrected = corrected.merge(det[["Emp code", "Name", "Actually paid", "Short paid", "Excess paid"]].rename(columns={"Emp code": "emp_code", "Name": "name"}),
                                on=["emp_code", "name"], how="left")
    corrected["Corrected net payable"] = corrected["Payable"].round(0)
    with tabs[3]:
        st.caption("Correct wages: days from attendance, rates from the agreement, statutory deductions per the Compliance Master. 'Corrected net payable' is what each employee should have received.")
        st.dataframe(corrected, hide_index=True, width="stretch")
    st.markdown("---")
    meta = {"Client": W["client"]["name"], "Vendor": W["vendor"]["name"], "Service": W["unit"]["service"], "Month": W["month"],
            "Prepared by": ss().user["username"], "Prepared on": now_s()}
    firm = get_setting("firm_name", "") or W["client"].get("firm") or ""
    d1, d2, d3 = st.columns(3)
    try:
        d1.download_button("Download recovery workbook (Excel)", export_recovery_xlsx(meta, det, s, corrected, R["flags"]),
                           file_name=f"Recovery_{W['vendor']['name']}_{W['unit']['service']}_{W['month']}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    except Exception as ex:
        d1.error(f"Excel unavailable: {ex}")
    try:
        item = [dict(vendor=W["vendor"]["name"], service=W["unit"]["service"], month=W["month"], detail=det, summ=s, flags=R["flags"])]
        d2.download_button("Download report (Word) - this vendor", export_report_docx(W["client"]["name"], W["month"], item, firm),
                           file_name=f"Verification_Report_{W['vendor']['name']}_{W['month']}.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    except Exception as ex:
        d2.error(f"Word report unavailable: {ex}")
    with d3:
        if st.button("Build consolidated report for ALL vendors of this client"):
            ss()["cons_report"] = True
    if ss().get("cons_report"):
        build_consolidated_report(W, basis, tol)


def build_consolidated_report(W, basis, tol):
    rows = q("SELECT v.*, u.id uid, u.service FROM vendors v JOIN units u ON u.vendor_id=v.id WHERE v.client_id=? ORDER BY v.name, u.service", (W["client"]["id"],))
    items, summ_rows, skipped = [], [], []
    months = [W["month"]]
    for v in rows:
        for m in months:
            W2 = {"client": W["client"], "audit": W["audit"], "vendor": v, "unit": {"id": v["uid"], "service": v["service"]}, "month": m, "pct_agency": 6.0}
            try:
                R2 = compute(W2)
                if not len(R2["ws"]):
                    skipped.append(f"{v['name']} / {v['service']}")
                    continue
                det, s = build_recovery(R2["ws"], R2["cmp"], R2["stat"], R2["bsum"], basis, tol)
                items.append(dict(vendor=v["name"], service=v["service"], month=m, detail=det, summ=s, flags=R2["flags"]))
            except Exception as ex:
                skipped.append(f"{v['name']} / {v['service']} ({ex})")
    if not items:
        st.warning("No vendor has attendance for this month.")
        return
    tot = pd.DataFrame([{"Vendor": i["vendor"], "Service": i["service"], "Net payable (audit)": i["summ"]["Net payable as per audit"],
                         "Short paid": i["summ"]["Short paid (positive figures only)"], "Excess paid": i["summ"]["Excess paid (positive figures only)"],
                         "PF short": i["summ"]["PF short deposited"], "Excess billing": i["summ"]["Excess billing"],
                         "Recoverable": i["summ"]["Recoverable from vendor"]} for i in items])
    st.dataframe(pd.concat([tot, pd.DataFrame([{"Vendor": "TOTAL", **tot.select_dtypes("number").sum().to_dict()}])]), hide_index=True, width="stretch")
    if skipped:
        st.caption("Skipped (no attendance): " + ", ".join(skipped))
    firm = get_setting("firm_name", "") or W["client"].get("firm") or ""
    try:
        st.download_button("Download consolidated report (Word)", export_report_docx(W["client"]["name"], W["month"], items, firm),
                           file_name=f"Verification_Report_{W['client']['name']}_{W['month']}.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", type="primary", key="cons_dl")
    except Exception as ex:
        st.error(f"Word report unavailable: {ex}")


# =====================================================================================
# 5. STREAMLIT UI: Audit Workspace (one tab per task) and main()
# =====================================================================================
def compute(W):
    """Run the whole engine for the selected unit/audit/month."""
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    v = W["vendor"]
    pct = v["agency_value"] if (v.get("agency_type") or "percent") == "percent" else 0.0
    gst = v.get("gst_rate") or 18.0
    ws = build_wage_sheet(uid, aid, m)
    cmp_df, unm, vw, bk = build_comparison(uid, aid, m, ws)
    flags = build_flags(uid, aid, m, ws, cmp_df, unm, bk)
    stat_df, stat_flags, stat_info = build_statutory(uid, aid, m, ws)
    if stat_info.get("ecr_rows") and len(stat_df) == len(cmp_df):          # the ECR is better evidence than the vendor's own PF column
        cmp_df["PF deposited"] = stat_df["ECR total"].values
        cmp_df["PF deposited - expected"] = cmp_df["PF deposited"] - cmp_df["PF expected"]
        flags = flags[flags["Category"] != "PF short deposited"]
    if len(stat_flags):
        flags = pd.concat([flags, stat_flags], ignore_index=True)
    if len(flags):
        flags = flags.assign(_o=flags["Severity"].map({"High": 0, "Medium": 1, "Low": 2}).fillna(3)).sort_values(["_o", "Category"]).drop(columns="_o").reset_index(drop=True)
    bexp, bunm, bsum = build_billing(uid, aid, m, ws, pct, gst)
    summ = build_summary(ws, cmp_df, flags, bsum)
    return dict(ws=ws, cmp=cmp_df, unm=unm, flags=flags, bexp=bexp, bunm=bunm, bsum=bsum, summ=summ, pct=pct, gst=gst, stat=stat_df, stat_info=stat_info)


def status_chips(W):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    c1 = lambda t: q1(f"SELECT COUNT(*) n FROM {t} WHERE unit_id=?", (uid,))["n"]
    c3 = lambda t, extra="": q1(f"SELECT COUNT(*) n FROM {t} WHERE unit_id=? AND audit_id=? AND month=? {extra}", (uid, aid, m))["n"]
    cnt = {"Employees": c1("employees"), "Agreement": c1("agreement"), "Attendance": c3("attendance"), "Vendor wage sheet": c3("vendor_wages"),
           "Bank": c3("bank_payments"), "ECR": c3("ecr_lines"), "Challan": c3("challans"), "Invoice": c3("invoice_lines")}
    st.markdown("".join(chip(f"{'✓' if v else '○'} {k}: {v}", "ok" if v else "todo") for k, v in cnt.items()), unsafe_allow_html=True)
    return cnt


# ----- tab 1: vendor & service -------------------------------------------------------
def tab_vendor(W):
    st.subheader("Vendor and service")
    cid = W["client"]["id"]
    cur = W.get("vendor") or {}
    st.caption("A vendor can supply several services (for example Security and Housekeeping); each service is audited separately. "
               "Tick the services below when you add a vendor, or add more later.")
    with st.form("vendor_form"):
        a, b = st.columns(2)
        name = a.text_input("Vendor name *", cur.get("name", "") or "")
        gstin = b.text_input("GSTIN", cur.get("gstin", "") or "")
        c = st.columns(4)
        pan = c[0].text_input("PAN", cur.get("pan", "") or "")
        pf = c[1].text_input("PF code", cur.get("pf_code", "") or "")
        esic = c[2].text_input("ESIC code", cur.get("esic_code", "") or "")
        ct = c[3].text_input("Contact", cur.get("contact", "") or "")
        d = st.columns(5)
        ano = d[0].text_input("Agreement no.", cur.get("agreement_no", "") or "")
        ad = d[1].text_input("Agreement date", cur.get("agreement_date", "") or "")
        ae = d[2].text_input("Effective from", cur.get("effective_date", "") or "")
        at = d[3].selectbox("Agency charge", ["percent", "fixed"], index=0 if (cur.get("agency_type") or "percent") == "percent" else 1)
        av = d[4].number_input("Agency % (or Rs fixed)", value=float(cur.get("agency_value") or 6))
        e = st.columns(4)
        gr = e[0].number_input("GST rate % on invoice", value=float(cur.get("gst_rate") or 18))
        mf = e[1].number_input("Management fee per month (Rs)", value=float(cur.get("mgmt_fee") or 0))
        tf = e[2].text_input("Term from", cur.get("term_from", "") or "")
        tt = e[3].text_input("Term to", cur.get("term_to", "") or "")
        pdays = st.number_input("Payment due within (days from month end)", value=int(cur.get("pay_days") or 45))
        addr = st.text_area("Address", cur.get("address", "") or "", height=60)
        svc_new = []
        if not cur:
            svc_new = st.multiselect("Services supplied by this vendor", SERVICES, default=[])
            extra = st.text_input("Other service names (comma separated)")
        mode = st.radio("Action", ["Update this vendor", "Add as new vendor"] if cur else ["Add as new vendor"], horizontal=True)
        if st.form_submit_button("Save vendor", type="primary", disabled=ro()):
            if not name.strip():
                st.error("Vendor name is required.")
            else:
                data = {"name": name.strip(), "gstin": gstin, "pan": pan, "pf_code": pf, "esic_code": esic, "contact": ct, "agreement_no": ano,
                        "agreement_date": ad, "effective_date": ae, "agency_type": at, "agency_value": av, "gst_rate": gr, "address": addr,
                        "mgmt_fee": mf, "term_from": tf, "term_to": tt, "pay_days": int(pdays)}
                if cur and mode.startswith("Update"):
                    update_row("vendors", cur["id"], data)
                    vid = cur["id"]
                else:
                    vid = insert_row("vendors", {**data, "client_id": cid})
                    svcs = svc_new + [t.strip() for t in re.split(r"[,;]", extra) if t.strip()]
                    first = None
                    for sv in svcs:
                        uid_ = x("INSERT OR IGNORE INTO units(vendor_id,service) VALUES(?,?)", (vid, sv))
                        first = first or q1("SELECT id FROM units WHERE vendor_id=? AND service=?", (vid, sv))["id"]
                    ss()["ws_key"] = (vid, first or 0)
                log("save_vendor", "vendor", vid, "", name)
                st.success("Saved.")
                st.rerun()
    if cur:
        st.markdown("**Services supplied by this vendor**")
        units = q("SELECT * FROM units WHERE vendor_id=?", (cur["id"],))
        st.write(", ".join(u["service"] for u in units) or "None yet: add at least one service to continue with this vendor.")
        c1, c2 = st.columns([3, 1])
        svc = c1.selectbox("Add a service", [s_ for s_ in SERVICES if s_ not in [u["service"] for u in units]] + ["Other"], key="addsvc")
        other = c1.text_input("If Other, name it", key="othsvc") if svc == "Other" else ""
        if c2.button("Add service", disabled=ro()):
            sv = other.strip() if svc == "Other" else svc
            if sv:
                x("INSERT OR IGNORE INTO units(vendor_id,service) VALUES(?,?)", (cur["id"], sv))
                nu = q1("SELECT id FROM units WHERE vendor_id=? AND service=?", (cur["id"], sv))
                ss()["ws_key"] = (cur["id"], nu["id"])
                log("add_service", "unit", "", "", sv)
                st.rerun()
        if ss().user["role"] == "Admin":
            with st.expander("Delete this vendor"):
                st.warning("Removes the vendor, its services, employees, agreement rates, attendance, wage data and uploaded documents. A backup is taken first.")
                if st.checkbox("I understand", key="delv_ok") and st.button("Delete vendor permanently"):
                    delete_vendor(cur["id"])
                    ss()["ws_key"] = None
                    st.rerun()
    with st.expander("Import vendors from Excel / CSV"):
        vendor_import_ui(cid, "ws")


# ----- tab 2: employees --------------------------------------------------------------
def sheet_guess(names, pat):
    """Index of the first sheet whose name matches; lets one multi-sheet workbook feed every upload box."""
    for i, n in enumerate(names):
        if re.search(pat, str(n), re.I):
            return i
    return 0


def tab_employees(W):
    uid = W["unit"]["id"]
    st.subheader("Employee master and salary break-up")
    sub = st.tabs(["Employee list", "Import employees (Excel / CSV / Word / PDF)"])
    emps = q("SELECT * FROM employees WHERE unit_id=? ORDER BY emp_code, name", (uid,))
    with sub[0]:
        df = pd.DataFrame(emps) if emps else pd.DataFrame(columns=["id", "unit_id", "emp_code", "name", "father", "designation", "skill", "doj", "dol", "uan", "esic_no",
                                                                    "weekly_off", "shift", "bank", "account", "ifsc", "mobile", "pf_applicable", "esi_applicable", "status",
                                                                    "salary_json", "salary_from"])
        show = df.drop(columns=["unit_id", "salary_from"])
        ed = st.data_editor(show, num_rows="dynamic", width="stretch", hide_index=True, key="emp_ed", disabled=ro(),
                            column_config={"id": None, "pf_applicable": st.column_config.CheckboxColumn("PF"), "esi_applicable": st.column_config.CheckboxColumn("ESI"),
                                           "skill": st.column_config.SelectboxColumn("Skill", options=SKILLS),
                                           "salary_json": st.column_config.TextColumn("Salary heads (JSON, optional)", help='e.g. {"Basic + DA": 18000, "HRA": 2000}'),
                                           "status": st.column_config.SelectboxColumn("Status", options=["Active", "Left"])})
        for c in ("pf_applicable", "esi_applicable"):
            ed[c] = ed[c].fillna(1).astype(int)
        editor_save("employees", show, ed, {"unit_id": uid})
        st.caption("If an employee has salary heads here, the wage sheet uses them; otherwise it uses the agreement rate for the designation.")
    with sub[1]:
        up = st.file_uploader("Employee list", type=["xlsx", "xls", "csv", "docx", "pdf"], key="emp_up")
        if up:
            try:
                tabs = read_tables(up.name, up.getvalue())
            except Exception as ex:
                st.error(str(ex))
                return
            if not tabs:
                st.warning("No table found.")
                return
            label = st.selectbox("Table / sheet", [t[0] for t in tabs], index=sheet_guess([t[0] for t in tabs], r"employee|staff"), key="emp_tab")
            raw = dict(tabs)[label]
            hr = st.number_input("Header row (0 = first row)", 0, max(len(raw) - 1, 0), detect_header_row(raw), key="emp_hr")
            headers = [str(h) for h in raw.iloc[hr]]
            opts = ["(none)"] + [f"{j}: {h}" for j, h in enumerate(headers)]
            fields = ["emp_code", "name", "designation", "father", "skill", "doj", "dol", "uan", "esic_no", "weekly_off", "shift", "bank", "account", "ifsc", "mobile"]
            guess = guess_mapping(headers, fields)
            st.markdown("**Map your columns to the standard fields**")
            mp = {}
            cols = st.columns(4)
            for i, f in enumerate(fields):
                g = guess.get(f)
                sel = cols[i % 4].selectbox(f, opts, index=(g + 1) if g is not None else 0, key=f"mp_{f}")
                mp[f] = None if sel == "(none)" else int(sel.split(":")[0])
            heads = st.multiselect("Columns that are salary heads (monthly amounts)", opts[1:], key="emp_heads",
                                   default=[o for o in opts[1:] if re.search(r"basic|hra|allow|bonus|leave|da\b|special", o, re.I)])
            hcols = {}
            for h in heads:
                j = int(h.split(":")[0])
                hn = st.text_input(f"Name of head for column {h}", value={"basic": HEAD_BASIC, "hra": HEAD_HRA, "leave": HEAD_LEAVE, "bonus": HEAD_BONUS}.get(
                    next((k for k in ("basic", "hra", "leave", "bonus") if k in h.lower()), ""), re.sub(r"^\d+:\s*", "", h)), key=f"hn_{j}")
                hcols[hn] = j
            allmap = {**mp, **{f"__h{j}": j for j in hcols.values()}}
            prev = apply_mapping(raw, hr, allmap)
            st.dataframe(prev.head(15), width="stretch", hide_index=True)
            if st.button("Import (adds new, updates existing by Emp ID or name)", type="primary", disabled=ro()):
                a, u = import_employees(uid, prev, {hn: f"__h{j}" for hn, j in hcols.items()})
                st.success(f"{a} added, {u} updated.")
                st.rerun()


# ----- tab 3: input ------------------------------------------------------------------
def mapped_upload_ui(W, dtype, name, data, did, key):
    """Read a vendor wage sheet / pay slips / bank sheet / invoice, let the user map columns, then save."""
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    try:
        tabs = read_tables(name, data)
    except Exception as ex:
        st.error(str(ex))
        return
    if not tabs:
        st.warning("No table could be read from this file. For a scanned page, install Tesseract; otherwise upload the Excel/PDF version.")
        return
    label = st.selectbox("Table / sheet to use", [t[0] for t in tabs], index=sheet_guess([t[0] for t in tabs], {"Vendor wage sheet": r"wage|salary", "Pay slips": r"slip|salary", "Bank payment sheet": r"bank", "Invoice": r"bill|invoice"}.get(dtype, r"zzz")), key=f"{key}_tab")
    raw = dict(tabs)[label]
    with st.expander("Preview raw data"):
        st.dataframe(raw.head(40), width="stretch")
    hr = st.number_input("Header row (0 = first row)", 0, max(len(raw) - 1, 0), detect_header_row(raw), key=f"{key}_hr")
    headers = [str(h) for h in raw.iloc[hr]]
    opts = ["(none)"] + [f"{j}: {h}" for j, h in enumerate(headers)]
    if dtype in ("Vendor wage sheet", "Pay slips"):
        fields, table = ["emp_code", "name", "paid_days", "gross", "deductions", "net", "ot_paid", "pf_deposited"], "vendor_wages"
    elif dtype == "Bank payment sheet":
        fields, table = ["emp_code", "name", "account", "ifsc", "amount", "utr", "paid_on"], "bank_payments"
    else:
        fields, table = ["invoice_no", "name", "designation", "rate", "days", "amount"], "invoice_lines"
    guess = guess_mapping(headers, fields)
    cols = st.columns(4)
    mp = {}
    for i_, f in enumerate(fields):
        g = guess.get(f)
        sel = cols[i_ % 4].selectbox(f, opts, index=(g + 1) if g is not None else 0, key=f"{key}_{table}_{f}")
        mp[f] = None if sel == "(none)" else int(sel.split(":")[0])
    prev = apply_mapping(raw, hr, mp)
    if table == "bank_payments" and "name" in prev:                     # drop total / opening-balance lines
        prev = prev[~prev["name"].astype(str).str.contains(r"^\s*(?:total|grand total|opening|closing|balance)", case=False, regex=True)]
    st.dataframe(prev.head(40), width="stretch", hide_index=True)
    st.caption(f"{len(prev)} row(s) will be saved for {m}. Existing {dtype.lower()} rows for this month are replaced.")
    if st.button(f"Save {len(prev)} rows", type="primary", disabled=ro(), key=f"{key}_save"):
        save_mapped(table, uid, aid, m, prev, did)
        st.success("Saved.")
        st.rerun()


def attendance_upload_ui(W, name, data, did, key="att"):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    is_img = name.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"))
    try:
        tabs = read_tables(name, data)
    except Exception as ex:
        st.error(str(ex))
        return
    att = None
    if is_img:
        try:
            att, notes = parse_ocr_attendance(ocr_image_text(data))
        except Exception as ex:
            st.error(str(ex))
            return
        label = "scan"
    else:
        ok, errors = all_attendance(tabs)
        if ok:
            label = st.selectbox("Sheets / tables that look like attendance (best first)", [f"{l}  ({len(a)} employees)" for l, a, n in ok], key=f"{key}_pick")
            l_idx = [f"{l}  ({len(a)} employees)" for l, a, n in ok].index(label)
            label, att, notes = ok[l_idx]
        else:
            notes = []
            st.error("The app could not find an attendance grid automatically. Choose the columns yourself below.")
            with st.expander("Why each sheet failed"):
                st.write("\n".join(errors) or "No tables found in the file.")
    if att is not None:
        for n_ in notes:
            st.warning(n_)
        n = month_bounds(m)[2]
        st.markdown(f"**{len(att)} employees read from '{label}'.** Review the grid, correct anything wrong, then save.")
        keep = ["emp_code", "name", "designation"] + [f"d{k}" for k in range(1, n + 1)] + ["ot_days"]
        ed = st.data_editor(att[keep], width="stretch", hide_index=True, num_rows="dynamic", key=f"{key}_review")
        if st.button("Save as attendance for " + m, type="primary", disabled=ro(), key=f"{key}_save"):
            save_attendance(uid, aid, m, ed, did)
            st.success("Attendance saved. Open the Attendance tab.")
            st.rerun()
    with st.expander("Attendance not read correctly? Choose the columns yourself", expanded=att is None):
        if not tabs:
            st.info("No table to choose from.")
            return
        lab = st.selectbox("Sheet / table", [t[0] for t in tabs], key=f"{key}_mtab")
        raw = dict(tabs)[lab]
        st.dataframe(raw.head(30), width="stretch")
        st.caption("Row and column numbers start at 0, as in the preview above.")
        c = st.columns(6)
        hr = c[0].number_input("Header row", 0, max(len(raw) - 1, 0), 0, key=f"{key}_mh")
        nc = c[1].number_input("Name column", 0, max(raw.shape[1] - 1, 0), min(1, raw.shape[1] - 1), key=f"{key}_mn")
        ic = c[2].number_input("Emp ID column (-1 none)", -1, max(raw.shape[1] - 1, 0), -1, key=f"{key}_mi")
        dc = c[3].number_input("Designation column (-1 none)", -1, max(raw.shape[1] - 1, 0), -1, key=f"{key}_md")
        fc = c[4].number_input("First day column", 0, max(raw.shape[1] - 1, 0), min(4, raw.shape[1] - 1), key=f"{key}_mf")
        nd = c[5].number_input("Days in month", 28, 31, month_bounds(m)[2], key=f"{key}_mdays")
        oc = st.number_input("OT days column (-1 none)", -1, max(raw.shape[1] - 1, 0), -1, key=f"{key}_mo")
        if st.button("Read with these columns", key=f"{key}_mgo"):
            try:
                a2, n2 = parse_attendance_manual(raw, int(hr), int(nc), None if ic < 0 else int(ic), None if dc < 0 else int(dc), int(fc), int(nd), None if oc < 0 else int(oc))
                ss()[f"{key}_manual"] = a2
            except Exception as ex:
                st.error(str(ex))
        a2 = ss().get(f"{key}_manual")
        if a2 is not None:
            n = month_bounds(m)[2]
            keep = ["emp_code", "name", "designation"] + [f"d{k}" for k in range(1, n + 1)] + ["ot_days"]
            ed2 = st.data_editor(a2[keep], width="stretch", hide_index=True, num_rows="dynamic", key=f"{key}_mreview")
            if st.button("Save this as attendance for " + m, type="primary", disabled=ro(), key=f"{key}_msave"):
                save_attendance(uid, aid, m, ed2, did)
                ss()[f"{key}_manual"] = None
                st.success("Attendance saved.")
                st.rerun()


def ecr_upload_ui(W, name, data, did, key="ecr"):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    try:
        e = parse_ecr(name, data)
    except Exception as ex:
        st.error(str(ex))
        return
    st.markdown(f"**{len(e)} members read.** EPF contribution total: Rs {(e['epf_ee'] + e['eps_er'] + e['diff_er']).sum():,.0f}")
    ed = st.data_editor(e, width="stretch", hide_index=True, num_rows="dynamic", key=f"{key}_ed")
    if st.button(f"Save ECR for {m}", type="primary", disabled=ro(), key=f"{key}_save"):
        save_ecr(uid, aid, m, ed, did)
        st.success("Saved. See the PF / ESIC tab.")
        st.rerun()


def tab_input(W):
    st.subheader("Input: upload source documents")
    t_one, t_single = st.tabs(["One workbook for all activities (recommended)", "Single document"])
    with t_one:
        one_file_import_ui(W)
    with t_single:
        tab_input_single(W)


def tab_input_single(W):
    uid, aid, m, cid = W["unit"]["id"], W["audit"]["id"], W["month"], W["client"]["id"]
    st.caption("Pick what you are uploading. The app stores the file and reads it where it can: attendance, vendor wage sheet, pay slips, "
               "bank sheet, invoice, PF ECR. PF/ESI challans are stored, and their amounts are entered in the PF / ESIC tab.")
    dtype = st.selectbox("What are you uploading?", DOC_TYPES)
    up = st.file_uploader("File (Excel, CSV, Word, PDF, or a scanned image)", type=["xlsx", "xls", "csv", "txt", "ecr", "docx", "pdf", "png", "jpg", "jpeg", "tif", "tiff"], key="in_up")
    if not up:
        docs = dfq("SELECT doc_type Type, filename File, version Ver, uploaded_by 'By', uploaded_at 'At' FROM documents WHERE unit_id=? AND (month=? OR month IS NULL) ORDER BY id DESC", (uid, m))
        st.markdown("**Already uploaded for this vendor and month**")
        st.dataframe(docs, width="stretch", hide_index=True) if len(docs) else st.caption("Nothing yet.")
        return
    data = up.getvalue()
    note = st.text_input("Note (optional)")
    skey = f"stored_{up.name}_{len(data)}_{dtype}_{m}"
    if skey in ss():
        st.success(f"Stored as document #{ss()[skey]}.")
    elif st.button("Save file to the document store", disabled=ro()):
        ss()[skey] = save_document(cid, uid, aid, m, dtype, up.name, data, note)
        st.rerun()
    did = ss().get(skey)
    key = f"in_{dtype}"
    if dtype == "Agreement":
        with st.spinner("Reading the agreement (scanned pages are read with OCR, which can take a minute)..."):
            try:
                pages = extract_text_pages(up.name, data, table_mode=True)
            except Exception as ex:
                st.error(str(ex))
                return
        cl = find_clauses(pages)
        st.markdown("**Clauses found (check against the original, then enter the rates in Agreement and Pay Scale)**")
        if len(cl):
            st.dataframe(cl, width="stretch", hide_index=True)
        else:
            st.info("No text could be read. This looks like a scanned agreement: install Tesseract OCR on the server, or type the rates in Agreement and Pay Scale (you can paste the price schedule there).")
        price = parse_price_text("\n".join(t for _, t in pages))
        if len(price):
            st.markdown("**Price schedule lines detected (agreed cost per person per month):**")
            st.dataframe(price, width="stretch", hide_index=True)
            st.caption("Open Agreement and Pay Scale > Paste price schedule to load these as pay-scale rows.")
        return
    if dtype == "Attendance":
        attendance_upload_ui(W, up.name, data, did)
    elif dtype == "PF ECR":
        ecr_upload_ui(W, up.name, data, did)
    elif dtype in ("Vendor wage sheet", "Pay slips", "Bank payment sheet", "Invoice"):
        mapped_upload_ui(W, dtype, up.name, data, did, key)
    elif dtype in ("PF challan", "ESI challan"):
        st.info("Stored. Enter the challan amounts and payment date in the PF / ESIC tab; the app then checks them against the ECR and the due date.")
    else:
        st.caption("This document type is stored for reference; nothing is extracted from it.")


# ----- tab 4: attendance -------------------------------------------------------------
def tab_attendance(W):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    st.subheader(f"Attendance sheet: {m}")
    rows = month_attendance(uid, aid, m)
    n = month_bounds(m)[2]
    if not rows:
        st.info("No attendance yet. Upload a file in the Input tab, or add rows below.")
    recs = []
    for r in rows:
        d = {"id": r["id"], "emp_code": r["emp_code"], "name": r["name"], "designation": r["designation"]}
        d.update({f"d{k + 1}": (r["codes_list"][k] if k < len(r["codes_list"]) else "") for k in range(n)})
        d["ot_days"] = r["ot_days"]
        recs.append(d)
    cols = ["id", "emp_code", "name", "designation"] + [f"d{k}" for k in range(1, n + 1)] + ["ot_days"]
    df = pd.DataFrame(recs, columns=cols)
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=ro(), key="att_ed", column_config={"id": None})
    if not ro() and st.button("Save attendance", type="primary"):
        x("DELETE FROM attendance WHERE unit_id=? AND audit_id=? AND month=?", (uid, aid, m))
        for _, r in ed.iterrows():
            if str(r["name"]).strip():
                insert_row("attendance", {"unit_id": uid, "audit_id": aid, "month": m, "emp_code": norm_id(r["emp_code"]), "name": r["name"],
                                          "designation": r["designation"], "codes": json.dumps([norm_code(r[f"d{k}"]) for k in range(1, n + 1)]),
                                          "ot_days": num(r["ot_days"])})
        log("edit_attendance", "attendance", f"{uid}/{aid}/{m}")
        st.success("Saved.")
        st.rerun()
    if rows:
        cm = code_map()
        t = pd.DataFrame([{"Emp ID": r["emp_code"], "Name": r["name"], "Designation": r["designation"], **{k: v for k, v in attendance_totals(r["codes_list"], cm).items() if k in ("P", "H", "OFF", "A", "TPD")},
                           "OT days": r["ot_days"]} for r in rows])
        st.markdown("**Totals (paid days use the code values in Settings)**")
        st.dataframe(t, width="stretch", hide_index=True)
        bad = [r["name"] for r in rows if any(norm_code(c) and norm_code(c) not in cm for c in r["codes_list"])]
        if bad:
            st.warning("Unrecognised attendance codes (counted as zero) for: " + ", ".join(bad[:10]))


# ----- tab 5: agreement --------------------------------------------------------------
def tab_agreement(W):
    uid, m = W["unit"]["id"], W["month"]
    st.subheader("Agreement pay scale and salary break-up")
    st.caption("Enter the monthly rates per designation as the agreement gives them. 'Agreed CTC' is the cost per person per month in the price schedule (Annexure B); "
               "the Billing tab uses it. 'Auto L&B' lets the app compute leave encashment and bonus the way your sheet does. "
               "Extras accepts: Special Allowance=45000; Ded:Income tax=1000")
    rows = q("SELECT * FROM agreement WHERE unit_id=? ORDER BY designation, effective_from", (uid,))
    cols = ["id", "designation", "skill", "sanctioned", "ctc", "basic", "hra", "leave_enc", "bonus", "other", "auto_lb", "extras", "effective_from", "pf_applicable", "esi_applicable", "uniform", "insurance_on"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    for c in ("auto_lb", "pf_applicable", "esi_applicable", "insurance_on"):
        df[c] = df[c].astype(bool) if len(df) else df[c]
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=ro(), key="agr_ed",
                        column_config={"id": None, "skill": st.column_config.SelectboxColumn("Skill", options=SKILLS),
                                       "sanctioned": "Nos.", "ctc": st.column_config.NumberColumn("Agreed CTC / month", format="%.0f"),
                                       "basic": st.column_config.NumberColumn("Basic + DA", format="%.2f"),
                                       "auto_lb": st.column_config.CheckboxColumn("Auto L&B"), "pf_applicable": st.column_config.CheckboxColumn("PF"),
                                       "esi_applicable": st.column_config.CheckboxColumn("ESI"), "insurance_on": st.column_config.CheckboxColumn("Insurance"),
                                       "effective_from": st.column_config.TextColumn("Effective from (YYYY-MM-DD)")})
    e2 = ed.copy()
    for c in ("auto_lb", "pf_applicable", "esi_applicable", "insurance_on"):
        e2[c] = e2[c].fillna(True).astype(int)
    editor_save("agreement", df.assign(**{c: df[c].astype(int) for c in ("auto_lb", "pf_applicable", "esi_applicable", "insurance_on")}) if len(df) else df, e2, {"unit_id": uid})

    with st.expander("Paste or upload the price schedule (Annexure B) to load the pay scale"):
        st.caption("Paste lines such as:  Technical Supervisor  3  28,213   (designation, nos, cost per unit per month). Totals and headings are ignored.")
        txt = st.text_area("Price schedule text", height=140, key="price_txt")
        upl = st.file_uploader("Or upload the agreement / annexure (PDF, Word or image; scanned pages need OCR)", type=["pdf", "docx", "png", "jpg", "jpeg", "txt"], key="price_up")
        if upl:
            with st.spinner("Reading the file..."):
                try:
                    pages = extract_text_pages(upl.name, upl.getvalue(), table_mode=True)
                    txt = (txt + "\n" if txt else "") + "\n".join(t for _, t in pages)
                except Exception as ex:
                    st.error(str(ex))
        pr = parse_price_text(txt) if txt else pd.DataFrame(columns=["designation", "nos", "ctc"])
        if len(pr):
            pr = st.data_editor(pr, num_rows="dynamic", width="stretch", hide_index=True, key="price_ed")
            eff = st.text_input("Effective from", (W["vendor"].get("effective_date") or W["audit"]["period_from"]) or "", key="price_eff")
            sk = st.selectbox("Skill category for these rows (edit later per row)", SKILLS, index=2, key="price_skill")
            if st.button(f"Add {len(pr)} rows to the pay scale", type="primary", disabled=ro()):
                for _, r in pr.iterrows():
                    if str(r["designation"]).strip():
                        insert_row("agreement", {"unit_id": uid, "designation": str(r["designation"]).strip(), "skill": sk, "sanctioned": num(r["nos"]), "ctc": num(r["ctc"]),
                                                 "auto_lb": 1, "effective_from": eff})
                log("price_schedule", "agreement", uid, "", f"{len(pr)} rows")
                st.success("Added. Now use 'Fill Basic from agreed CTC' below, or type the basic and allowances.")
                st.rerun()
        elif txt:
            st.warning("No price lines recognised. Each line needs a designation followed by numbers.")

    best = agreement_rows(uid, m)
    todo = [r for r in best.values() if num(r.get("ctc")) > 0 and num(r.get("basic")) == 0]
    if todo and not ro():
        st.info(f"{len(todo)} designation(s) have an agreed CTC but no Basic. The app can work backwards from the CTC (keeping any 'Other' amount you entered, "
                f"and the PF / ESIC / LWF / insurance / uniform / agency {W['pct_agency']:g}% rules of the break-up).")
        if st.button("Fill Basic + DA from agreed CTC"):
            for r in todo:
                b = solve_basic_for_ctc(r, m, W["pct_agency"], num(r["ctc"]))
                update_row("agreement", r["id"], {"basic": b})
            log("solve_basic", "agreement", uid, "", f"{len(todo)} rows")
            st.rerun()
    if best:
        st.markdown(f"**Break-up per employee per month, rates in force for {m}**")
        out = []
        for k, r in best.items():
            b = agreement_breakup(r, m, W["pct_agency"])
            row = {"Designation": r["designation"], **b}
            if num(r.get("ctc")) > 0:
                row["Agreed CTC"] = num(r["ctc"])
                row["CTC difference"] = b["CTC"] - num(r["ctc"])
            out.append(row)
        bdf = pd.DataFrame(out)
        st.dataframe(bdf.style.format({c: "{:,.2f}" for c in bdf.columns if c != "Designation"}), width="stretch", hide_index=True)
        low = [r["designation"] for r in best.values() if r["basic"] and num(r["basic"]) + num(r["hra"]) + num(r["other"]) < (get_param("min_wage_" + str(r["skill"]).lower(), month_bounds(m)[1]) or 0)]
        if low:
            st.warning("Agreement gross is below the minimum wage in the Compliance Master for: " + ", ".join(low))
        df_download("Download break-up", bdf, f"agreement_breakup_{m}.csv")


# ----- tab 6: wage sheet -------------------------------------------------------------
def tab_wage(W, R):
    st.subheader(f"Wage sheet as per audit: {W['month']}")
    cfg = Cfg(W["month"])
    st.caption(f"Method: {'sheet (as in your workbook)' if cfg.profile == 'sheet' else 'law'}.  Divisor {cfg.divisor:g}, PF ceiling "
               f"{cfg.sheet_pf_ceiling if cfg.profile == 'sheet' else 'per Compliance Master'}, employee PF {cfg.pf_emp:g}%, ESIC {cfg.esi_emp:g}%, LWF cap Rs {cfg.lwf_cap:g}.")
    ws = R["ws"]
    if ws.empty:
        st.info("Attendance is needed first.")
        return
    miss = ws[~ws["rate_found"]]
    if len(miss):
        st.error("No agreement rate or salary for: " + ", ".join(f"{r['name']} ({r['designation'] or 'no designation'})" for _, r in miss.iterrows()))
    show = ws.drop(columns=["rates_json", "earned_json", "rate_found", "in_master", "skill", "pf_wage", "esi_ok"])
    st.dataframe(show.style.format({c: "{:,.2f}" for c in show.columns if show[c].dtype.kind == "f"}), width="stretch", hide_index=True)
    c = st.columns(4)
    kpi(c[0], "Employees", len(ws))
    kpi(c[1], "Net salary", MONEY(ws["Net salary"].sum()))
    kpi(c[2], "OT", MONEY(ws["OT amount"].sum()))
    kpi(c[3], "Payable", MONEY(ws["Payable"].sum()))
    if cfg.profile == "sheet" and cfg.days and get_param("pf_ceiling", cfg.end, 15000) != cfg.sheet_pf_ceiling:
        st.warning(f"Audit point: the PF ceiling in force during {W['month']} differs from the sheet ceiling of Rs {cfg.sheet_pf_ceiling:,.0f}. "
                   "Switch to the 'law' profile in Compliance Master to see the prorated effect.")
    df_download("Download wage sheet (CSV)", show, f"wage_sheet_{W['month']}.csv")


# ----- tab: bank payment -------------------------------------------------------------
def tab_bank(W):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    st.subheader(f"Bank payment details: {m}")
    st.caption("Upload the salary payment sheet or bank statement (Excel, CSV, Word, PDF or scan). Map the columns once, save, and the Comparison tab "
               "matches each payment with the wage sheet by Emp ID, then by name. You can also type or correct rows in the table below.")
    up = st.file_uploader("Bank payment file", type=["xlsx", "xls", "csv", "txt", "docx", "pdf", "png", "jpg", "jpeg", "tif", "tiff"], key="bank_up")
    if up:
        data = up.getvalue()
        skey = f"bankstored_{up.name}_{len(data)}_{m}"
        if skey in ss():
            st.success(f"Stored as document #{ss()[skey]}.")
        elif st.button("Also keep this file in the document store", disabled=ro()):
            ss()[skey] = save_document(W["client"]["id"], uid, aid, m, "Bank payment sheet", up.name, data, "")
            st.rerun()
        mapped_upload_ui(W, "Bank payment sheet", up.name, data, ss().get(skey), "bank")
        st.markdown("---")
    rows = q("SELECT id, emp_code, name, account, ifsc, amount, utr, paid_on FROM bank_payments WHERE unit_id=? AND audit_id=? AND month=? ORDER BY id", (uid, aid, m))
    cols = ["id", "emp_code", "name", "account", "ifsc", "amount", "utr", "paid_on"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    st.markdown(f"**Saved bank payments ({len(df)} rows)**")
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=ro(), key="bank_ed",
                        column_config={"id": None, "amount": st.column_config.NumberColumn("Amount", format="%.2f"), "emp_code": "Emp ID", "utr": "UTR / ref", "paid_on": "Paid on"})
    editor_save("bank_payments", df, ed, {"unit_id": uid, "audit_id": aid, "month": m}, label="Save bank rows")
    if len(df):
        ws = build_wage_sheet(uid, aid, m)
        c = st.columns(3)
        kpi(c[0], "Bank total", MONEY(df["amount"].sum()))
        kpi(c[1], "Audit payable", MONEY(ws["Payable"].sum()) if len(ws) else "n/a")
        if len(ws):
            idx = _match_rows(ws, [{"emp_code": r["emp_code"], "name": r["name"]} for _, r in df.iterrows()])
            miss = [df.iloc[k]["name"] for k, i_ in enumerate(idx) if i_ is None]
            kpi(c[2], "Payments not matched to an employee", len(miss))
            if miss:
                st.warning("Could not match: " + ", ".join(str(n_) for n_ in miss[:15]) + (" ..." if len(miss) > 15 else ""))
            nopay = [r["name"] for i_, r in ws.iterrows() if i_ not in set(idx)]
            if nopay:
                st.info("Employees on the wage sheet with no bank payment: " + ", ".join(nopay[:15]) + (" ..." if len(nopay) > 15 else ""))


# ----- tab 7: comparison -------------------------------------------------------------
def tab_compare(W, R):
    st.subheader("Comparison: audit vs vendor wage sheet vs bank")
    cmp_df = R["cmp"]
    if cmp_df.empty:
        st.info("Build the wage sheet first.")
        return
    tol = st.number_input("Ignore differences up to Rs", 0.0, 1000.0, 1.0)
    f = st.radio("Show", ["All", "Only differences", "Missing from vendor sheet", "Missing from bank"], horizontal=True)
    d = cmp_df.copy()
    if f == "Only differences":
        d = d[(d["Vendor - Audit"].abs() > tol) | (d["Bank - Audit"].abs() > tol)]
    elif f == "Missing from vendor sheet":
        d = d[d["Vendor total"].isna()]
    elif f == "Missing from bank":
        d = d[d["Bank paid"].isna()]

    def hl(v):
        return "background-color:#fde2e2" if isinstance(v, (int, float)) and not math.isnan(v) and abs(v) > tol else ""
    st.dataframe(d.style.format({c: "{:,.0f}" for c in d.columns if d[c].dtype.kind == "f" and c not in ("Audit days", "Vendor days", "OT days")}, na_rep="-")
                 .map(hl, subset=["Vendor - Audit", "Bank - Audit", "PF deposited - expected"]), width="stretch", hide_index=True)
    if R["unm"]:
        st.warning(f"{len(R['unm'])} bank payments could not be matched to any employee (possible ghost payees):")
        st.dataframe(pd.DataFrame(R["unm"])[["emp_code", "name", "account", "ifsc", "amount"]], width="stretch", hide_index=True)
    c = st.columns(3)
    kpi(c[0], "Audit payable", MONEY(cmp_df["Audit payable"].sum()))
    kpi(c[1], "Vendor sheet total", MONEY(cmp_df["Vendor total"].sum()))
    kpi(c[2], "Bank paid (matched)", MONEY(cmp_df["Bank paid"].sum()))
    df_download("Download comparison", d, f"comparison_{W['month']}.csv")


# ----- tab: PF / ESIC ----------------------------------------------------------------
def tab_statutory(W, R):
    uid, aid, m = W["unit"]["id"], W["audit"]["id"], W["month"]
    st.subheader(f"PF and ESIC evidence: {m}")
    st.caption("Upload the ECR (the text file from the EPFO portal, or an Excel copy). Enter the PF and ESIC challan details below. "
               "The audit then checks each employee's PF, the wages shown, NCP days, the challan total and the date of payment.")
    up = st.file_uploader("PF ECR file (.txt / .xlsx / .csv / .pdf)", type=["txt", "ecr", "csv", "xlsx", "xls", "pdf", "docx"], key="ecr_up")
    if up:
        data = up.getvalue()
        skey = f"ecrstored_{up.name}_{len(data)}_{m}"
        if skey not in ss() and st.button("Also keep this file in the document store", disabled=ro()):
            ss()[skey] = save_document(W["client"]["id"], uid, aid, m, "PF ECR", up.name, data, "")
            st.rerun()
        ecr_upload_ui(W, up.name, data, ss().get(skey), "ecr_tab")
    st.markdown("**Challan details** (one row per challan: PF or ESIC)")
    rows = q("SELECT id, kind, trrn, paid_on, ee_share, er_share, admin_edli, total, members, note FROM challans WHERE unit_id=? AND audit_id=? AND month=? ORDER BY id", (uid, aid, m))
    cols = ["id", "kind", "trrn", "paid_on", "ee_share", "er_share", "admin_edli", "total", "members", "note"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=ro(), key="chal_ed",
                        column_config={"id": None, "kind": st.column_config.SelectboxColumn("Type", options=["PF", "ESIC"]), "trrn": "TRRN / challan no.",
                                       "paid_on": st.column_config.TextColumn("Paid on (YYYY-MM-DD)"), "ee_share": "Employee share", "er_share": "Employer share",
                                       "admin_edli": "Admin + EDLI", "total": "Total paid"})
    editor_save("challans", df, ed, {"unit_id": uid, "audit_id": aid, "month": m}, label="Save challans")
    info = R["stat_info"]
    if not info.get("ecr_rows"):
        st.info("No ECR saved for this month yet.")
        return
    c = st.columns(3)
    kpi(c[0], "ECR members", info["ecr_rows"])
    kpi(c[1], "ECR contributions (EE+ER)", MONEY(info.get("ecr_total", 0)))
    kpi(c[2], "Audit PF expected", MONEY(R["ws"]["PF expected (challan)"].sum()))
    st.dataframe(R["stat"].style.format({c_: "{:,.0f}" for c_ in R["stat"].columns if R["stat"][c_].dtype.kind == "f"}, na_rep="-"), width="stretch", hide_index=True)
    sf = R["flags"][R["flags"]["Category"].isin(["Not in ECR", "PF short remitted (ECR)", "EPF wages understated in ECR", "NCP days differ", "ECR member not on audit list",
                                                 "Challan differs from ECR", "PF deposited late"])] if len(R["flags"]) else R["flags"]
    if len(sf):
        st.markdown("**Statutory flags**")
        st.dataframe(sf, width="stretch", hide_index=True)
    else:
        st.success("No statutory flags.")


# ----- tab 8: billing ----------------------------------------------------------------
def tab_billing(W, R):
    st.subheader("Billing check: invoice vs attendance x agreement CTC")
    st.caption(f"Agency charge {R['pct']:g}%, GST {R['gst']:g}% (from the vendor record). Upload the invoice in Input as 'Invoice'.")
    b = R["bexp"]
    if b.empty:
        st.info("Build the wage sheet first.")
        return
    st.dataframe(b.style.format({c: "{:,.0f}" for c in b.columns if b[c].dtype.kind == "f"}), width="stretch", hide_index=True)
    if len(R["bunm"]):
        st.warning("Invoice lines not tied to a person (for example summary lines by designation):")
        st.dataframe(R["bunm"], width="stretch", hide_index=True)
    c = st.columns(len(R["bsum"]))
    for col, (k, v) in zip(c, R["bsum"].items()):
        kpi(col, k, MONEY(v))


# ----- tab 9: variance & report ------------------------------------------------------
def tab_report(W, R):
    st.subheader("Variance summary and report")
    s = R["summ"]
    c = st.columns(5)
    kpi(c[0], "Total variance (Rs)", MONEY(s["Total variance"]))
    kpi(c[1], "Variance % of billing", f"{s['Variance % of billing']:.2f}%")
    kpi(c[2], "Risk rating", s["Risk rating"])
    kpi(c[3], "High flags", s["Flags (High)"])
    kpi(c[4], "All flags", s["Flags (all)"])
    st.dataframe(pd.DataFrame({"Item": list(s.keys()), "Value": [MONEY(v) if isinstance(v, (int, float)) and "%" not in k and "Flags" not in k else (f"{v:.2f}" if isinstance(v, float) else v) for k, v in s.items()]}),
                 hide_index=True, width="stretch")
    fl = R["flags"]
    if len(fl):
        sev = st.multiselect("Severity", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
        st.dataframe(fl[fl["Severity"].isin(sev)], width="stretch", hide_index=True)
        if px is not None and len(fl):
            g = fl.groupby(["Category", "Severity"]).size().reset_index(name="Count")
            st.plotly_chart(px.bar(g, x="Category", y="Count", color="Severity", color_discrete_map={"High": "#C0392B", "Medium": "#E39B1B", "Low": "#7F8C8D"}), width="stretch")
    else:
        st.success("No flags raised.")
    st.markdown("---")
    meta = {"Client": W["client"]["name"], "Vendor / service": f"{W['vendor']['name']} / {W['unit']['service']}", "Month": W["month"],
            "Audit period": f"{W['audit']['period_from']} to {W['audit']['period_to']}", "Calculation method": Cfg(W["month"]).profile,
            "Prepared by": ss().user["username"], "Prepared on": now_s()}
    docs = q("SELECT doc_type, filename, uploaded_by, uploaded_at FROM documents WHERE unit_id=? AND month=?", (W["unit"]["id"], W["month"]))
    c1, c2, c3 = st.columns(3)
    try:
        agr = []
        for k, r in agreement_rows(W["unit"]["id"], W["month"]).items():
            agr.append({"Designation": r["designation"], **agreement_breakup(r, W["month"], R["pct"])})
        xl = export_workbook(meta, R["ws"], month_attendance(W["unit"]["id"], W["audit"]["id"], W["month"]), pd.DataFrame(agr), R["cmp"], fl, R["bexp"], R["bunm"], s, W["month"], R["stat"])
        c1.download_button("Download Excel workbook", xl, file_name=f"Audit_{W['client']['name']}_{W['unit']['service']}_{W['month']}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    except Exception as ex:
        c1.error(f"Excel export unavailable: {ex}")
    try:
        pdf = export_pdf(meta, s, fl, R["cmp"], R["bsum"], docs, get_setting("firm_name", "") or W["client"].get("firm") or "")
        c2.download_button("Download PDF report", pdf, file_name=f"Audit_{W['client']['name']}_{W['month']}.pdf", mime="application/pdf")
    except Exception as ex:
        c2.error(f"PDF export unavailable: {ex}")
    with c3:
        stt = st.selectbox("Audit status", ["Draft", "In progress", "Final"], index=["Draft", "In progress", "Final"].index(W["audit"]["status"] or "Draft"), disabled=ro())
        if stt != W["audit"]["status"]:
            update_row("audits", W["audit"]["id"], {"status": stt})
            log("audit_status", "audit", W["audit"]["id"], W["audit"]["status"], stt)
            st.rerun()
    st.caption("Auto-generated figures must be reviewed by the responsible partner before the report is issued.")


# ----- tab 10: issues ----------------------------------------------------------------
def tab_issues(W, R):
    st.subheader("Issues and queries to the vendor")
    uid, aid = W["unit"]["id"], W["audit"]["id"]
    rows = q("SELECT * FROM issues WHERE unit_id=? AND audit_id=? ORDER BY id", (uid, aid))
    cols = ["id", "issue", "answer", "resolved_by", "action_by", "status"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, disabled=ro(), key="iss_ed",
                        column_config={"id": None, "status": st.column_config.SelectboxColumn("Status", options=["Open", "Clarified", "Closed"]),
                                       "issue": st.column_config.TextColumn("Issue / query", width="large"), "answer": st.column_config.TextColumn("Vendor's answer", width="large")})
    ed["status"] = ed["status"].fillna("Open")
    editor_save("issues", df, ed, {"unit_id": uid, "audit_id": aid, "created_at": now_s()})
    if len(R["flags"]) and not ro() and st.button("Add all High flags as issues"):
        have = {r["issue"] for r in rows}
        n = 0
        for _, f in R["flags"][R["flags"]["Severity"] == "High"].iterrows():
            t = f"{f['Category']}: {f['Employee']}: {f['Detail']}"
            if t not in have:
                insert_row("issues", {"unit_id": uid, "audit_id": aid, "issue": t, "status": "Open", "created_at": now_s()})
                n += 1
        st.success(f"{n} added.")
        st.rerun()
    if len(df):
        df_download("Download issue list", df.drop(columns=["id"]), "issues.csv")


# ----- workspace ---------------------------------------------------------------------
def page_workspace():
    user = ss().user
    cl = visible_clients(user)
    if not cl:
        st.info("Create a client first (Clients).")
        return
    hero("Audit Workspace", "Choose client, audit period, vendor and month; then work through the coloured task buttons from left to right.", small=True)
    c1, c2, c3, c4, c5 = st.columns([1.3, 2.0, 1.7, 0.9, 0.8])
    ids = [c["id"] for c in cl]
    cid = c1.selectbox("Client", ids, index=ids.index(ss().get("ws_client")) if ss().get("ws_client") in ids else 0, format_func=lambda i: next(c["name"] for c in cl if c["id"] == i))
    client = next(c for c in cl if c["id"] == cid)
    audits = q("SELECT * FROM audits WHERE client_id=? ORDER BY period_from DESC, id DESC", (cid,))
    aopts = [a["id"] for a in audits] + [0]
    aid = c2.selectbox("Audit period", aopts, index=aopts.index(ss().get("ws_audit")) if ss().get("ws_audit") in aopts else 0,
                       format_func=lambda i: "+ New audit period" if i == 0 else (lambda a: f"{a['period_type']}  {a['period_from']} to {a['period_to']}  ({a['status']})")(next(a for a in audits if a["id"] == i)))
    if aid == 0:
        with st.form("new_audit"):
            pt = st.selectbox("Period type", PERIOD_TYPES, index=PERIOD_TYPES.index(client.get("default_period") or "Monthly"))
            d1 = st.date_input("From", dt.date.today().replace(day=1))
            d2 = st.date_input("To", dt.date.today())
            note = st.text_input("Note")
            if st.form_submit_button("Create audit period", type="primary", disabled=ro()):
                fy = f"{d1.year}-{str(d1.year + 1)[2:]}" if d1.month >= 4 else f"{d1.year - 1}-{str(d1.year)[2:]}"
                new = insert_row("audits", {"client_id": cid, "period_type": pt, "period_from": d1.isoformat(), "period_to": d2.isoformat(), "fy": fy,
                                            "created_by": user["username"], "created_at": now_s(), "note": note})
                log("create_audit", "audit", new)
                ss().ws_client, ss().ws_audit = cid, new
                st.rerun()
        return
    audit = next(a for a in audits if a["id"] == aid)
    ss().ws_client, ss().ws_audit = cid, aid
    # every vendor is listed, even one that has no service yet (it could not be reached before)
    vendors = q("SELECT v.*, u.id uid, u.service FROM vendors v LEFT JOIN units u ON u.vendor_id=v.id WHERE v.client_id=? ORDER BY v.name, u.service", (cid,))
    keys = [(v["id"], v["uid"] or 0) for v in vendors] + [(0, 0)]
    want = ss().get("ws_key")
    cur_key = want if want in keys else keys[0]
    vk = c3.selectbox("Vendor / service", keys, index=keys.index(cur_key),
                      format_func=lambda k: "+ New vendor" if k == (0, 0) else (lambda v: f"{v['name']} / {v['service'] or '(no service yet)'}")(next(v for v in vendors if (v["id"], v["uid"] or 0) == k)))
    ss()["ws_key"] = vk
    months = period_months(audit) or [audit["period_from"][:7]]
    month = c4.selectbox("Month", months)
    c5.markdown("<br>", unsafe_allow_html=True)
    if c5.button("Edit period", disabled=ro()):
        ss()["edit_audit"] = not ss().get("edit_audit")
    if ss().get("edit_audit"):
        with st.form("edit_audit_form"):
            e = st.columns(4)
            pt = e[0].selectbox("Type", PERIOD_TYPES, index=PERIOD_TYPES.index(audit["period_type"]))
            d1 = e[1].date_input("From", dt.date.fromisoformat(audit["period_from"]))
            d2 = e[2].date_input("To", dt.date.fromisoformat(audit["period_to"]))
            if e[3].form_submit_button("Update"):
                update_row("audits", aid, {"period_type": pt, "period_from": d1.isoformat(), "period_to": d2.isoformat()})
                ss()["edit_audit"] = False
                st.rerun()
        if user["role"] == "Admin":
            with st.expander("Delete this audit period"):
                st.warning("Removes this period's attendance, wage data, bank, ECR, issues and documents. A backup is taken first.")
                if st.checkbox("I understand", key="dela_ok") and st.button("Delete audit period permanently"):
                    delete_audit(aid)
                    ss()["ws_audit"] = None
                    ss()["edit_audit"] = False
                    st.rerun()
    vend = next((v for v in vendors if (v["id"], v["uid"] or 0) == vk), None)
    if vend is None:
        st.info("Add the vendor below and tick the services it supplies (security, housekeeping and so on), or import everything from one workbook.")
        with st.expander("Import a vendor from ONE Excel workbook (vendor, employees, agreement, attendance, wages, bank, PF, billing)"):
            one_file_import_ui({"client": client, "audit": audit, "vendor": {}, "unit": {}, "month": month, "pct_agency": 6.0}, key="one_new")
        tab_vendor({"client": client, "audit": audit, "vendor": {}, "unit": {}, "month": month, "pct_agency": 6.0})
        return
    if not vend["uid"]:
        st.warning("This vendor has no service yet. Add a service below to start the audit.")
        with st.expander("Or import everything from ONE Excel workbook"):
            one_file_import_ui({"client": client, "audit": audit, "vendor": vend, "unit": {}, "month": month, "pct_agency": 6.0}, key="one_nosvc")
        tab_vendor({"client": client, "audit": audit, "vendor": vend, "unit": {}, "month": month, "pct_agency": 6.0})
        return
    unit = {"id": vend["uid"], "service": vend["service"]}
    uid = unit["id"]
    W = {"client": client, "audit": audit, "vendor": vend, "unit": unit, "month": month,
         "pct_agency": vend["agency_value"] if (vend.get("agency_type") or "percent") == "percent" else 0.0}
    if not ro():
        holder = acquire_lock(uid, aid, user["username"])
        if holder:
            st.warning(f"{holder} is editing this vendor and audit right now. Your changes could overwrite each other; coordinate before saving.")
    status_chips(W)
    step = ss().get("step", STEPS[0])
    if step not in STEPS:
        step = STEPS[0]
    seg = getattr(st, "segmented_control", None)
    pick = seg("Task", STEPS, default=step, key="step_seg", label_visibility="collapsed") if seg else st.radio("Task", STEPS, index=STEPS.index(step), horizontal=True, label_visibility="collapsed")
    step = pick or step
    ss().step = step
    st.markdown("---")
    try:
        if step == "Vendor & Service":
            tab_vendor(W)
        elif step == "Employees":
            tab_employees(W)
        elif step == "Input":
            tab_input(W)
        elif step == "Attendance":
            tab_attendance(W)
        elif step == "Agreement & Pay Scale":
            tab_agreement(W)
        elif step == "Bank Payment":
            tab_bank(W)
        else:
            R = compute(W)
            {"Wage Sheet": tab_wage, "Comparison": tab_compare, "PF / ESIC": tab_statutory, "Billing": tab_billing,
             "Variance & Report": tab_report, "Recovery & Final Report": tab_recovery, "Issues": tab_issues}[step](W, R)
    except Exception as ex:                                                  # never show a raw traceback to staff
        st.error(f"This tab hit a problem: {ex}. Use Help and support > Report a problem and attach a screenshot.")
        log("error", "ui", step, "", repr(ex))


# ----- main --------------------------------------------------------------------------
PAGES = ["Home", "Clients", "Audit Workspace", "History", "Documents", "Compliance Master", "Help & Support", "Admin"]


def ensure_dirs():
    for d in (DATA_DIR, DOC_DIR, BACKUP_DIR):
        os.makedirs(d, exist_ok=True)


def main():
    if st is None:
        raise SystemExit("Streamlit is not installed. Run: pip install -r requirements.txt")
    st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    ensure_dirs()
    init_db()
    user = ss().get("user")
    if user:
        mins = int(get_setting("session_minutes", "60"))
        la = ss().get("last_active")
        if la and (dt.datetime.now() - la).total_seconds() > mins * 60:
            ss().user = None
            st.warning("Signed out after inactivity.")
            user = None
        else:
            ss().last_active = dt.datetime.now()
    if not user:
        page_login()
        return
    CUR["user"] = user["username"]
    if user.get("must_change"):
        page_force_password()
        return
    auto_backup_if_due()
    with st.sidebar:
        st.markdown(f"### {brand_html(brand())}", unsafe_allow_html=True)
        st.caption(f"{user.get('full_name') or user['username']}  ·  {user['role']}")
        pages = [p for p in PAGES if p != "Admin" or user["role"] == "Admin"]
        if ss().get("page") not in pages:
            ss().page = "Home"
        ss().page = st.radio("Go to", pages, index=pages.index(ss().page), label_visibility="collapsed")
        if st.button("Sign out"):
            log("logout", "user", user["id"])
            ss().user = None
            st.rerun()
        st.caption(f"v{APP_VERSION}  ·  figures need partner review")
    {"Home": page_home, "Clients": page_clients, "Audit Workspace": page_workspace, "History": page_history,
     "Documents": page_documents, "Compliance Master": page_compliance, "Help & Support": page_help, "Admin": page_admin}[ss().page]()


if __name__ == "__main__" or (st is not None and getattr(st, "runtime", None) and st.runtime.exists()):
    main()
