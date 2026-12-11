"""Workforce One native desktop payroll workspace."""
import os
import sys


# Explorer may already have opened a console. Hand off before loading the app.
if __name__ == "__main__" and os.name == "nt" and os.path.basename(sys.executable).lower() == "python.exe":
    windowed_python = os.path.join(os.path.dirname(sys.executable),"pythonw.exe")
    if os.path.isfile(windowed_python):
        import subprocess
        try:
            subprocess.Popen(
                [windowed_python,os.path.realpath(__file__),*sys.argv[1:]],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            pass  # Use the current interpreter if the windowed launch fails.
        else:
            raise SystemExit(0)

import calendar
import csv
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import struct
import subprocess
import threading
from contextlib import closing, contextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import urlopen, Request, build_opener, HTTPRedirectHandler
from zipfile import ZipFile
from html import escape
from html.parser import HTMLParser

APP = "Workforce One"
HOME = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Workforce One"
DEPS = ("PySide6>=6.10,<7", "openpyxl>=3.1,<4", "xlrd>=2,<3", "python-docx>=1.2,<2", "pypdf>=5,<7")

def bootstrap():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title(APP + " setup")
    root.geometry("565x210")
    status = tk.StringVar(value="Preparing the isolated application environment…")
    ttk.Label(root, textvariable=status, wraplength=520).pack(padx=20, pady=25)
    bar = ttk.Progressbar(root, mode="indeterminate", length=505)
    bar.pack()
    environment = HOME / "runtime" / f"{sys.version_info.major}.{sys.version_info.minor}"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    outcome = []
    def worker():
        try:
            if not python.exists():
                executable = sys.executable
                if executable.lower().endswith("pythonw.exe"):
                    executable = str(Path(executable).with_name("python.exe"))
                subprocess.run([executable, "-m", "venv", str(environment)], check=True,
                               creationflags=flags, capture_output=True)
            subprocess.run([str(python), "-m", "pip", "install", *DEPS], check=True,
                           creationflags=flags, capture_output=True)
            launcher = python.with_name("pythonw.exe") if os.name == "nt" else python
            subprocess.Popen([str(launcher), str(Path(__file__).resolve()), *sys.argv[1:]],
                             creationflags=flags)
            outcome.append(None)
        except (OSError, subprocess.CalledProcessError) as exc:
            detail = getattr(exc, "stderr", None)
            outcome.append(detail.decode(errors="replace").strip().splitlines()[-1]
                           if detail and detail.strip() else str(exc))
    def poll():
        if not outcome:
            root.after(150, poll)
            return
        result = outcome.pop()
        if result is None:
            root.destroy()
        else:
            bar.stop()
            status.set("Setup failed. Check your connection and Python compatibility.\n" + result)
            retry.configure(state="normal")
    def start():
        retry.configure(state="disabled")
        status.set("Installing desktop and reporting libraries. An internet connection is required.")
        bar.start()
        threading.Thread(target=worker, daemon=True).start()
        poll()
    retry = ttk.Button(root, text="Retry setup", command=start)
    retry.pack(pady=18)
    start()
    root.mainloop()

STAT_FIELDS = (
    ("pf_employee","Employee PF"), ("pf_employer","Employer EPF"),
    ("eps","Employer EPS"), ("edli","Employer EDLI"),
    ("esi_employee","Employee ESI"), ("esi_employer","Employer ESI"),
    ("lwf_employee","Employee LWF"), ("lwf_employer","Employer LWF"),
    ("psdt","Punjab State Development Tax"), ("tds","Salary TDS (reviewed input)"),
)
EMPLOYEE_STAT = ("pf_employee","esi_employee","lwf_employee","psdt","tds")
EMPLOYER_STAT = ("pf_employer","eps","edli","esi_employer","lwf_employer")
ECR_SPEC = "https://www.epfindia.nic.in/site_docs/PDFs/EPFOUnifiedPortal/Introduction_ECR2.0.pdf"
ESI_SPEC = "https://esic.gov.in/attachments/publicationfile/6f673bcd3d6110170f790d2909767b4f.pdf"
LWF_ACT = "https://www.indiacode.nic.in/bitstream/123456789/9153/1/punjab_labour_welfare_fund_act_1965.pdf"

def contribution(wages, rate, rounding=ROUND_HALF_UP):
    return int((Decimal(wages) * Decimal(rate) / 100).quantize(Decimal(1),rounding=rounding))*100

PF_CEILING_CHANGE = "2026-09-17"
STALE_PAYROLL = "Payroll inputs changed. Recalculate the draft before review or export."
LEGACY_LIVE_APPROVAL = "Live Accounts approval is unavailable while statutory rules and rates require verification."
ASSUMED_PAYROLL_COVERAGE = ("Automatic PF and ESI estimates assume a covered establishment. "
                            "Confirm applicability in Payroll coverage.")


def pf_ceiling(day):
    return 1500000 if day < PF_CEILING_CHANGE else 2500000


def automatic_statutory(person, versions, days, month, basic, allowance, overtime, paid_days,
                        coverage, overrides):
    first, last = month_bounds(month)
    first_day, last_day = first.isoformat(), last.isoformat()
    # Salary history is descending. Prior eligibility and an explicit membership declaration
    # survive an increase in pay. Registration numbers alone do not establish membership.
    pf_member = overrides.get("existing_pf", False)
    eps_member = overrides.get("eps_member",False)
    periods = {}
    eps_periods = {}
    contributing_days = 0
    for index, version in enumerate(versions):
        end = min(first_day, versions[index-1]["effective"]) if index else first_day
        effective = max(person["joined"], version["effective"])
        if effective < end <= first_day and (
                version["basic"] <= pf_ceiling(effective)
                or (effective <= PF_CEILING_CHANGE < end and version["basic"] <= 2500000)):
            pf_member = True
            if "eps_member" not in overrides:
                eps_member = True
    for day, version, factor, _ in days:
        ceiling = pf_ceiling(day)
        eligible = version["basic"] <= ceiling
        pf_member = pf_member or eligible
        if "eps_member" not in overrides:
            eps_member = eps_member or eligible
        if pf_member:
            earned = Decimal(version["basic"]) * factor / last.day
            periods[ceiling] = periods.get(ceiling, Decimal(0)) + earned
            contributing_days += int(factor > 0)
            if eps_member:
                eps_periods[ceiling] = eps_periods.get(ceiling, Decimal(0)) + earned
    split = first_day < PF_CEILING_CHANGE <= last_day
    caps = {ceiling: Decimal(ceiling) for ceiling in periods}
    if split:
        before = date.fromisoformat(PF_CEILING_CHANGE).day - 1
        caps = {1500000: Decimal(1500000)*before/last.day,
                2500000: Decimal(2500000)*(last.day-before)/last.day}
    def capped_wages(wages):
        total = sum((min(wage,caps[ceiling]) for ceiling,wage in wages.items()),Decimal(0))
        return int(total.quantize(Decimal(1),rounding=ROUND_HALF_UP))

    pf_wages, eps_wages = capped_wages(periods), capped_wages(eps_periods)
    # Use contractual wages for entry/continuation, and payable wages for contribution.
    start = max(person["joined"], first.replace(month=4 if 4 <= first.month <= 9 else 10,
                year=first.year - int(first.month <= 3)).isoformat())
    esi_limit = 2500000 if overrides.get("esi_disability") else 2100000
    first_covered = start if overrides.get("existing_esi") else None
    for index, version in enumerate(versions):
        end = versions[index-1]["effective"] if index else "9999-12-31"
        if end > start and version["basic"] + version["allowance"] <= esi_limit:
            entry = max(start,version["effective"])
            first_covered = min(first_covered,entry) if first_covered else entry
    pf_on = pf_member and coverage.get("pf", "Covered") == "Covered"
    esi_on = bool(first_covered) and coverage.get("esi", "Covered") == "Covered"
    if esi_on and first_covered > days[0][0]:
        # ESI entry within the month applies to wages earned from the entry date.
        covered_days = [(version,factor,ot) for day,version,factor,ot in days if day >= first_covered]
        paid_days = sum((factor for _,factor,_ in covered_days),Decimal(0))
        covered_pay = sum(((version["basic"]+version["allowance"])*factor/last.day+ot
                           for version,factor,ot in covered_days),Decimal(0))
        esi_wages = min(basic + allowance + overtime,int(covered_pay.quantize(Decimal(1),rounding=ROUND_HALF_UP)))
    else:
        esi_wages = basic + allowance + overtime if esi_on else 0
    return dict(overrides, pf_rate=coverage.get("pf_rate","0.12") if pf_on else "Off",
                pf_wages=pf_wages if pf_on else 0, pf_capped=False,
                eps_member=pf_on and eps_member, eps_wages=eps_wages,
                esi_mode="Covered" if esi_on else "Off",
                esi_wages=esi_wages,
                esi_days=int(paid_days.to_integral_value(rounding=ROUND_CEILING)) if esi_on else 0,
                ncp=last.day - contributing_days, esi_paid_days=str(paid_days),
                reason="Automatic estimate using salary and payable attendance. "
                       "PF uses basic pay. ESI uses basic, allowance and overtime. "
                       "Review wage classification, membership and exceptions.")


def statutory_amounts(inputs, gross, month):
    result = {key:0 for key,_ in STAT_FIELDS}
    bases = {key: int(inputs.get(key,0)) for key in ("pf_wages","esi_wages","ncp","esi_days","vpf","refund")}
    if min(bases.values()) < 0 or max(bases["pf_wages"],bases["esi_wages"]) > gross:
        raise ValueError("Reviewed PF and ESI wages must be between zero and monthly gross.")
    result.update(bases)
    result["pf_rate"] = inputs.get("pf_rate","Off")
    result["esi_mode"] = inputs.get("esi_mode","Off")
    result["eps_member"] = inputs.get("eps_member",False)
    ceiling = pf_ceiling(month + "-01")
    if month == "2026-09":
        ceiling = (1500000 * 16 + 2500000 * 14 + 15) // 30
    if result["pf_rate"] != "Off":
        wage = bases["pf_wages"]
        if inputs.get("pf_capped",True):
            wage = min(wage,ceiling)
        result["pf_wages"] = wage
        result["eps_wages"] = min(wage,ceiling,inputs.get("eps_wages",wage)) if result["eps_member"] else 0
        result["edli_wages"] = min(wage,ceiling)
        result["eps"] = contribution(result["eps_wages"],"0.0833")
        result["edli"] = contribution(result["edli_wages"],"0.005")
        standard = contribution(wage, result["pf_rate"])
        result["pf_employee"] = standard + bases["vpf"]
        result["pf_employer"] = standard - result["eps"]
    if result["esi_mode"] != "Off":
        wage, days = bases["esi_wages"], bases["esi_days"]
        if wage and not days:
            raise ValueError("Enter ESI paid/payable days to determine the daily-wage exemption.")
        daily_wage_days = Decimal(inputs.get("esi_paid_days",days))
        if daily_wage_days and wage > daily_wage_days * 17600:
            result["esi_employee"] = contribution(wage,"0.0075",ROUND_CEILING)
        result["esi_employer"] = contribution(wage,"0.0325",ROUND_CEILING)
    if inputs.get("lwf"):
        result["lwf_employee"],result["lwf_employer"] = 500,2000
    if inputs.get("psdt"):
        result["psdt"] = 20000
    result["tds"] = int(inputs.get("tds",0))
    result["employee_total"] = sum(result[key] for key in EMPLOYEE_STAT)
    result["employer_total"] = sum(result[key] for key in EMPLOYER_STAT)
    if result["tds"] < 0 or result["employee_total"] > gross:
        raise ValueError("Check statutory deductions against payable gross.")
    return result

def ecr_lines(rows, month):
    _,last = month_bounds(month)
    lines, seen = [], set()
    for row in rows:
        detail = row.get("statutory",{})
        if detail.get("pf_rate","Off") == "Off":
            continue
        uan = row.get("uan","")
        name = row["name"].strip()
        if not re.fullmatch(r"[0-9]{12}",uan) or uan in seen:
            raise ValueError(f"{row['code']}: enter a unique 12-digit UAN and recalculate.")
        if not re.fullmatch(r"[A-Za-z .'-]+",name):
            raise ValueError(f"{row['code']}: verify the member name for the regular ECR.")
        seen.add(uan)
        amounts = [row["gross"], *(detail[key] for key in (
            "pf_wages","eps_wages","edli_wages","pf_employee","eps","pf_employer"))]
        if not 0 <= detail["ncp"] <= last.day or (not row["gross"] and detail["ncp"] != last.day):
            raise ValueError(f"{row['code']}: review ECR non-contributory days.")
        whole = lambda value: (value + 50)//100
        fields = (uan,name,*(whole(value) for value in amounts),detail["ncp"],whole(detail["refund"]))
        lines.append("#~#".join(map(str,fields)))
    if not lines:
        raise ValueError("The payroll snapshot has no covered PF members.")
    return lines

def now():
    return datetime.now().isoformat(timespec="seconds")

def paise(value):
    amount = Decimal(str(value))
    if not amount.is_finite():
        raise ValueError("Enter a finite amount.")
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))

def rupees(value):
    return f"{Decimal(value) / 100:.2f}"

def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()

def month_bounds(month):
    first = date.fromisoformat(month + "-01")
    if first.strftime("%Y-%m") != month:
        raise ValueError("Use YYYY-MM for the payroll period.")
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])

SCHEMA = """
CREATE TABLE users (name TEXT PRIMARY KEY, role TEXT NOT NULL, salt TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, demo INTEGER NOT NULL);
CREATE TABLE sites (id INTEGER PRIMARY KEY, company INTEGER NOT NULL REFERENCES companies, name TEXT NOT NULL,
 profile TEXT NOT NULL, location TEXT NOT NULL, workforce TEXT NOT NULL, contractors TEXT NOT NULL,
 UNIQUE(company,name));
CREATE TABLE employees (id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES sites, code TEXT NOT NULL,
 name TEXT NOT NULL, joined TEXT NOT NULL, exited TEXT NOT NULL, designation TEXT NOT NULL,
 category TEXT NOT NULL, employment TEXT NOT NULL, branch TEXT NOT NULL, department TEXT NOT NULL,
 centre TEXT NOT NULL, account TEXT NOT NULL, ifsc TEXT NOT NULL, pan TEXT NOT NULL, uan TEXT NOT NULL,
 esi TEXT NOT NULL, device TEXT NOT NULL, shift_start TEXT NOT NULL, shift_end TEXT NOT NULL,
 UNIQUE(site,code), UNIQUE(site,device));
CREATE TABLE salary (employee INTEGER REFERENCES employees, effective TEXT, basic INTEGER, allowance INTEGER,
 PRIMARY KEY(employee,effective));
CREATE TABLE imports (id INTEGER PRIMARY KEY, site INTEGER REFERENCES sites, fingerprint TEXT, file TEXT,
 original BLOB, UNIQUE(site,fingerprint));
CREATE TABLE punches (site INTEGER REFERENCES sites, device TEXT, stamped TEXT, batch INTEGER REFERENCES imports,
 PRIMARY KEY(site,device,stamped));
CREATE TABLE daily (employee INTEGER REFERENCES employees, day TEXT, status TEXT, overtime INTEGER, reason TEXT,
 reviewer TEXT, PRIMARY KEY(employee,day));
CREATE TABLE adjustments (employee INTEGER REFERENCES employees, month TEXT, label TEXT, amount INTEGER,
 PRIMARY KEY(employee,month,label));
CREATE TABLE runs (id INTEGER PRIMARY KEY, site INTEGER REFERENCES sites, month TEXT, revision INTEGER,
 state TEXT, snapshot TEXT, UNIQUE(site,month,revision));
CREATE TABLE bank (id INTEGER PRIMARY KEY, run INTEGER REFERENCES runs, created TEXT, reference TEXT);
CREATE TABLE payments (batch INTEGER REFERENCES bank, code TEXT, amount INTEGER, state TEXT, reference TEXT,
 PRIMARY KEY(batch,code));
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE letters (id INTEGER PRIMARY KEY, employee INTEGER REFERENCES employees, kind TEXT, issued TEXT,
 body TEXT, author TEXT);
CREATE TABLE notices (url TEXT PRIMARY KEY, authority TEXT, title TEXT, seen INTEGER DEFAULT 0);
CREATE TABLE audit (at TEXT, actor TEXT, action TEXT, detail TEXT);
PRAGMA user_version=1;
"""

EMPLOYEE_FIELDS = (
    ("code","Employee code"), ("name","Employee name"), ("joined","Joining date"),
    ("exited","Exit date"), ("designation","Designation"), ("category","Worker category"),
    ("employment","Employment type"), ("branch","Branch"), ("department","Department"),
    ("centre","Cost centre"), ("account","Bank account"), ("ifsc","IFSC"), ("pan","PAN"),
    ("uan","UAN"), ("esi","ESI number"), ("device","Device ID"),
    ("shift_start","Shift start"), ("shift_end","Shift end"),
)

SALARY_IMPORT_COLUMNS = ("Salary effective date","Monthly basic (₹)","Monthly allowance (₹)")

LWF_IMPORT_COLUMN = "LWF applicability"

STATUTORY_EMPLOYEE_FIELDS = (
    ("family_name","Father, mother or spouse name"),("lwf_family_name","Father or husband name for LWF"),
    ("surname","Surname"),("gender","Gender"),("birth_date","Date of birth (YYYY-MM-DD)"),
    ("birth_place","Place of birth"),("nationality","Nationality"),
    ("lwf_nationality","LWF nationality code (0 Punjab, 1 India, 2 Non-India)"),
    ("education","Education level"),("mobile","Mobile number"),("bank_name","Bank name"),
    ("pf_number","PF number for LWF"),("lwf_location","Work location for LWF"),
    ("present_address","Present address"),("permanent_address","Permanent address"),
    ("nominee","Nominee"),("family_details","Family details"),("pension","EPS / NPS reference"),
    ("posting","Posting details"),("promotion","Promotion details"),("service_book","Service book number"),
    ("exit_reason","Reason for exit"),("identification_mark","Identification mark"),("remarks","Remarks"),
)

def protect_employee_id(data, decrypt=False):
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        raise ValueError("Identity-number storage requires Windows data protection.")
    class Blob(ctypes.Structure):
        _fields_ = [("length",wintypes.DWORD),("data",ctypes.c_void_p)]
    buffer = ctypes.create_string_buffer(data)
    original = Blob(len(data),ctypes.cast(buffer,ctypes.c_void_p))
    result = Blob()
    crypt = ctypes.WinDLL("crypt32",use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = (ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,
                         ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob))
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(original),None,None,None,None,1,ctypes.byref(result)):
        raise ValueError("Windows could not access the saved identity number under this Windows account.")
    try:
        return ctypes.string_at(result.data,result.length)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = ctypes.c_void_p
        free(result.data)


DEMO_ROWS = [
    ("E001","Meher Sandhu","HR Associate","Administration","CC-10","001000012345","DEMO0000001","101",32000,4000),
    ("E002","Arjun Gill","Accounts Assistant","Finance","CC-20","001000012346","DEMO0000001","102",25000,3000),
    ("E003","Ishaan Brar","Shift Coordinator","Operations","CC-30","001000012347","DEMO0000001","103",28000,2500),
]

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.user = "setup"
        self.role = "Admin"
        with self.tx() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript("BEGIN IMMEDIATE;" + SCHEMA + "COMMIT;")
            elif version != 1:
                raise ValueError("Unsupported database version.")

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def query(self, sql, args=()):
        with self.tx() as db:
            return [dict(row) for row in db.execute(sql, args)]

    def require(self, *roles):
        if self.role not in roles:
            raise ValueError("Your role does not allow this action.")

    def audit(self, db, action, detail):
        db.execute("INSERT INTO audit VALUES (?,?,?,?)", (now(), self.user, action, str(detail)))

    def add_user(self, name, role, password):
        self.require("Admin")
        if not name.strip() or role not in ("Admin", "HR", "Accounts") or len(password) < 10:
            raise ValueError("Provide a username, a valid role and a password of at least 10 characters.")
        salt = secrets.token_hex(16)
        with self.tx() as db:
            db.execute("INSERT INTO users VALUES (?,?,?,?)", (name.strip(), role, salt, digest(password, salt)))
            self.audit(db, "User created", name)

    def login(self, name, password):
        users = self.query("SELECT * FROM users WHERE name=?", (name,))
        if not users or not hmac.compare_digest(users[0]["hash"], digest(password, users[0]["salt"])):
            return False
        self.user, self.role = name, users[0]["role"]
        return True

    def company(self, name, demo=False):
        self.require("Admin")
        if not name.strip():
            raise ValueError("Enter a company name.")
        with self.tx() as db:
            return db.execute("INSERT INTO companies(name,demo) VALUES (?,?)",
                              (name.strip(), int(demo))).lastrowid

    def update_company(self, company, name, site=None, details=None):
        self.require("Admin")
        name = name.strip()
        if not name:
            raise ValueError("Enter a company name.")
        if site is not None:
            site_name,profile,location,workforce,contractors = self.validated_site(
                details["site_name"],details["profile"],details["location"],details["workers"],details["contractors"])
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT name,demo FROM companies WHERE id=?",(company,)).fetchone()
            if old is None:
                raise ValueError("This company no longer exists.")
            if db.execute("SELECT id FROM companies WHERE name=? COLLATE NOCASE AND id<>?",
                          (name,company)).fetchone():
                raise ValueError("A company with this name already exists.")
            if name != old["name"]:
                if old["demo"] and old["name"] in ("Cedar Bridge Services - Demo","Cedar Bridge Services — Demo"):
                    db.execute("INSERT OR IGNORE INTO settings VALUES ('seeded-demo-company',?)",(json.dumps(company),))
                db.execute("UPDATE companies SET name=? WHERE id=?",(name,company))
                self.audit(db,"Company renamed",f"{company}: {old['name']} → {name}")
            if site is not None:
                if not db.execute("SELECT id FROM sites WHERE id=? AND company=?",(site,company)).fetchone():
                    raise ValueError("The selected establishment no longer belongs to this company.")
                if db.execute("SELECT id FROM sites WHERE company=? AND name=? COLLATE NOCASE AND id<>?",
                              (company,site_name,site)).fetchone():
                    raise ValueError("This company already has an establishment with that name.")
                db.execute("""UPDATE sites SET name=?,profile=?,location=?,workforce=?,contractors=?
                              WHERE id=? AND company=?""",(site_name,profile,location,workforce,contractors,site,company))
                self.audit(db,"Establishment details updated",f"{company}/{site}")

    def archive_company(self, company, archive):
        self.require("Admin")
        key = f"archived-company:{company}"
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT id FROM companies WHERE id=?",(company,)).fetchone():
                raise ValueError("This company no longer exists.")
            if archive:
                db.execute("INSERT OR REPLACE INTO settings VALUES (?,'true')",(key,))
            else:
                db.execute("DELETE FROM settings WHERE key=?",(key,))
            self.audit(db,"Company archived" if archive else "Company restored",company)

    def company_deletion_summary(self, company, db=None):
        self.require("Admin")
        if db is None:
            with self.tx() as connection:
                return self.company_deletion_summary(company,connection)
        record = db.execute("""SELECT c.name,
            (SELECT COUNT(*) FROM sites WHERE company=c.id) AS sites,
            (SELECT COUNT(*) FROM employees e JOIN sites s ON s.id=e.site WHERE s.company=c.id) AS employees,
            (SELECT COUNT(*) FROM punches p JOIN sites s ON s.id=p.site WHERE s.company=c.id) AS punches,
            (SELECT COUNT(*) FROM letters l JOIN employees e ON e.id=l.employee JOIN sites s ON s.id=e.site
             WHERE s.company=c.id) AS letters,
            (SELECT COUNT(*) FROM runs r JOIN sites s ON s.id=r.site WHERE s.company=c.id) AS runs,
            (SELECT COUNT(*) FROM runs r JOIN sites s ON s.id=r.site
             WHERE s.company=c.id AND r.state='Locked') AS locked,
            (SELECT COUNT(*) FROM bank b JOIN runs r ON r.id=b.run JOIN sites s ON s.id=r.site
             WHERE s.company=c.id) AS batches
            FROM companies c WHERE c.id=?""",(company,)).fetchone()
        if record is None:
            raise ValueError("This company no longer exists.")
        return dict(record)

    def delete_company(self, company, confirmed):
        self.require("Admin")
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            current = self.company_deletion_summary(company,db)
            if current != confirmed:
                raise ValueError("This company's records changed. Reopen Delete company and review the updated totals.")
            directory = self.path.parent / "backups"
            directory.mkdir(exist_ok=True)
            filename = f"before-company-{company}-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}.sqlite3"
            backup = directory / filename
            with backup.open("xb"):
                pass
            try:
                source = self.path.resolve().as_uri() + "?mode=ro"
                with closing(sqlite3.connect(source,uri=True)) as original, closing(sqlite3.connect(backup)) as saved:
                    original.backup(saved)
                    if saved.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("The database backup could not be verified.")
            except Exception:
                backup.unlink()
                raise

            sites = "SELECT id FROM sites WHERE company=?"
            employees = f"SELECT id FROM employees WHERE site IN ({sites})"
            runs = f"SELECT id FROM runs WHERE site IN ({sites})"
            batches = f"SELECT id FROM bank WHERE run IN ({runs})"
            for table,field,ids in (
                ("payments","batch",batches),("bank","run",runs),("runs","site",sites),
                ("adjustments","employee",employees),("daily","employee",employees),
                ("salary","employee",employees),("letters","employee",employees),
                ("punches","site",sites),("imports","site",sites),
            ):
                db.execute(f"DELETE FROM {table} WHERE {field} IN ({ids})",(company,))
            db.execute(f"DELETE FROM settings WHERE key IN (SELECT 'employee-statutory:'||id "
                       f"FROM employees WHERE site IN ({sites}))",(company,))
            for site, in db.execute(sites,(company,)):
                db.execute("DELETE FROM settings WHERE key=? OR key LIKE ? OR key LIKE ?",
                           (f"mapping:{site}",f"payroll-coverage:{site}:%",f"statutory:{site}:%"))
            db.execute(f"DELETE FROM employees WHERE site IN ({sites})",(company,))
            db.execute("DELETE FROM sites WHERE company=?",(company,))
            db.execute("DELETE FROM settings WHERE key=?",(f"archived-company:{company}",))
            db.execute("UPDATE settings SET value='0' WHERE key='seeded-demo-company' AND value=?",
                       (json.dumps(company),))
            db.execute("DELETE FROM companies WHERE id=?",(company,))
            self.audit(db,"Company deleted",f"{company}: {current['name']}")
        return backup

    @staticmethod
    def validated_site(name, profile, location, workforce, contractors):
        name, location = name.strip(), location.strip()
        workforce = "" if workforce is None else str(workforce).strip()
        if not name:
            raise ValueError("Enter an establishment name.")
        if workforce:
            try:
                workers = int(workforce)
            except ValueError as exc:
                raise ValueError("Enter a whole number for worker count or leave it blank.") from exc
            if workers < 0:
                raise ValueError("Worker count must be zero or more.")
            workforce = str(workers)
        return name,profile,location,workforce,contractors

    def add_site(self, company, name, profile, location, workforce, contractors):
        self.require("Admin")
        details = self.validated_site(name,profile,location,workforce,contractors)
        with self.tx() as db:
            return db.execute("INSERT INTO sites VALUES (NULL,?,?,?,?,?,?)",
                              (company,*details)).lastrowid

    def validated_employee(self, record):
        data = {key: str(record.get(key, "") or "").strip() for key, _ in EMPLOYEE_FIELDS}
        if not data["code"] or not data["name"]:
            raise ValueError("Employee code and name are required.")
        joined = date.fromisoformat(data["joined"])
        if data["exited"] and date.fromisoformat(data["exited"]) < joined:
            raise ValueError("Exit date precedes the joining date.")
        data["device"] = data["device"] or data["code"]
        data["shift_start"] = time.fromisoformat(data["shift_start"] or "09:00").isoformat()
        data["shift_end"] = time.fromisoformat(data["shift_end"] or "17:00").isoformat()
        if data["shift_start"] == data["shift_end"]:
            raise ValueError("Shift start and end must differ.")
        if data["account"] and not data["account"].isdigit():
            raise ValueError("Bank account must be stored as digits.")
        data["ifsc"] = data["ifsc"].upper()
        if data["ifsc"] and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", data["ifsc"]):
            raise ValueError("Check the IFSC format.")
        return data

    def save_employee(self, site, record, employee=None, db=None):
        self.require("Admin", "HR")
        data = self.validated_employee(record)
        fields = list(data)
        values = list(data.values())
        if db is None:
            with self.tx() as transaction:
                return self.save_employee(site, data, employee, transaction)
        if employee is None:
            columns = ", ".join(fields)
            slots = ", ".join("?" for _ in fields)
            employee = db.execute(f"INSERT INTO employees(site,{columns}) VALUES (?,{slots})",
                                  (site, *values)).lastrowid
        else:
            assignments = ", ".join(key + "=?" for key in fields)
            db.execute(f"UPDATE employees SET {assignments} WHERE id=? AND site=?",
                       (*values, employee, site))
        self.invalidate_payroll(db,site)
        self.audit(db, "Employee saved", f"{site}/{employee}")
        return employee

    @staticmethod
    def validated_salary(effective, basic, allowance):
        effective = date.fromisoformat(effective.removesuffix(" 00:00:00")).isoformat()
        basic, allowance = paise(basic), paise(allowance)
        if min(basic, allowance) < 0:
            raise ValueError("Salary components must be nonnegative.")
        return effective,basic,allowance

    def set_salary(self, employee, effective, basic, allowance):
        self.require("Admin", "HR")
        salary = self.validated_salary(effective,basic,allowance)
        with self.tx() as db:
            self.save_salary(db,employee,salary)

    def save_salary(self, db, employee, salary):
        self.require("Admin", "HR")
        effective, basic, allowance = salary
        db.execute("INSERT OR REPLACE INTO salary VALUES (?,?,?,?)", (employee,effective,basic,allowance))
        site = db.execute("SELECT site FROM employees WHERE id=?", (employee,)).fetchone()[0]
        self.invalidate_payroll(db,site,effective[:7])
        self.audit(db,"Salary version saved",f"{employee}/{effective}")

    def salary_at(self, employee, day):
        versions = self.query("SELECT * FROM salary WHERE employee=? AND effective<=? "
                              "ORDER BY effective DESC LIMIT 1", (employee, day))
        return versions[0] if versions else None

    def invalidate_payroll(self, db, site, from_month="", to_month="9999-12"):
        for run in db.execute("SELECT id,snapshot FROM runs WHERE site=? AND month BETWEEN ? AND ? "
                              "AND state IN ('Draft','HR Reviewed')", (site, from_month,to_month)):
            snapshot = json.loads(run["snapshot"])
            if STALE_PAYROLL not in snapshot["blockers"]:
                snapshot["blockers"].append(STALE_PAYROLL)
                db.execute("UPDATE runs SET snapshot=? WHERE id=?", (json.dumps(snapshot),run["id"]))

    def set_payroll_coverage(self, site, month, values):
        self.require("Admin","Accounts")
        month_bounds(month)
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            run = db.execute("SELECT state FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",
                             (site,month)).fetchone()
            if run and run["state"] != "Draft":
                raise ValueError("Coverage changes require a draft payroll period.")
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                       (f"payroll-coverage:{site}:{month}",json.dumps(values)))
            self.invalidate_payroll(db,site,month,month)
            self.audit(db,"Payroll coverage set",f"{site}/{month}")

    def setting(self, key, default=None):
        rows = self.query("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key, value):
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))

    @staticmethod
    def validated_statutory_details(values):
        details = {key:values[key].strip() for key,_ in STATUTORY_EMPLOYEE_FIELDS if key in values}
        if details.get("birth_date",""):
            details["birth_date"] = date.fromisoformat(details["birth_date"].removesuffix(" 00:00:00")).isoformat()
        if details.get("lwf_nationality","") not in ("","0","1","2"):
            raise ValueError("Enter LWF nationality code 0, 1 or 2.")
        if details.get("mobile","") and not re.fullmatch(r"[0-9]{10}",details["mobile"]):
            raise ValueError("Enter a 10-digit mobile number.")
        mask = re.sub(r"[ -]","",values.get("aadhaar_masked","")).upper()
        if mask:
            if mask != "XXXXXXXXXXXX":
                raise ValueError("The masked Aadhaar column accepts only XXXX XXXX XXXX.")
            details["aadhaar_masked"] = mask
        return details

    def save_employee_statutory(self, employee, values, db=None):
        self.require("Admin","HR")
        if db is None:
            with self.tx() as transaction:
                return self.save_employee_statutory(employee,values,transaction)
        details = self.validated_statutory_details(values)
        identity = re.sub(r"[ -]","",values.get("aadhaar","")).strip()
        remove_aadhaar = values.get("remove_aadhaar") == "Yes"
        if identity and not re.fullmatch(r"[2-9][0-9]{11}",identity):
            raise ValueError("Enter a 12-digit Aadhaar number starting with 2–9.")
        if identity and remove_aadhaar:
            raise ValueError("Choose either to replace or clear the saved Aadhaar.")
        key = f"employee-statutory:{employee}"
        current = db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        saved = json.loads(current["value"]) if current else {}
        saved.update(details)
        if remove_aadhaar:
            for field in ("protected_aadhaar","aadhaar_last4","aadhaar_masked"):
                saved.pop(field,None)
        elif identity:
            saved["protected_aadhaar"] = protect_employee_id(identity.encode("ascii")).hex()
            saved["aadhaar_last4"] = identity[-4:]
            saved.pop("aadhaar_masked",None)
        db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(key,json.dumps(saved)))
        site = db.execute("SELECT site FROM employees WHERE id=?",(employee,)).fetchone()[0]
        self.invalidate_payroll(db,site)
        self.audit(db,"Employee statutory details updated",employee)

    def employee_statutory_rows(self, site, include_aadhaar=False):
        self.require("Admin","Accounts")
        employees = self.query("SELECT * FROM employees WHERE site=? ORDER BY code",(site,))
        for employee in employees:
            details = self.setting(f"employee-statutory:{employee['id']}",{})
            protected = details.pop("protected_aadhaar",None)
            if include_aadhaar and protected:
                details["aadhaar"] = protect_employee_id(bytes.fromhex(protected),decrypt=True).decode("ascii")
            employee.update(details)
        return employees

    def import_punches(self, site, path, records):
        self.require("Admin", "HR")
        original = Path(path).read_bytes()
        fingerprint = hashlib.sha256(original + json.dumps(records).encode()).hexdigest()
        with self.tx() as db:
            existing = db.execute("SELECT id FROM imports WHERE site=? AND fingerprint=?",
                                  (site, fingerprint)).fetchone()
            if existing:
                return 0
            batch = db.execute("INSERT INTO imports VALUES (NULL,?,?,?,?)",
                               (site, fingerprint, Path(path).name, original)).lastrowid
            inserted = 0
            for device, stamp in records:
                inserted += db.execute("INSERT OR IGNORE INTO punches VALUES (?,?,?,?)",
                                       (site, device, stamp, batch)).rowcount
            if inserted:
                dates = [date.fromisoformat(stamp[:10]) for _, stamp in records]
                self.invalidate_payroll(db,site,(min(dates)-timedelta(days=1)).isoformat()[:7],
                                        (max(dates)+timedelta(days=1)).isoformat()[:7])
            self.audit(db, "Punches imported", f"{site}/{batch}, {inserted} new punches")
            return inserted

    def regularise(self, employee, day, status, minutes, reason):
        self.require("Admin", "HR")
        day = date.fromisoformat(day).isoformat()
        minutes = int(minutes)
        if not reason.strip() or not 0 <= minutes <= 1440:
            raise ValueError("Provide a reason and approved overtime between 0 and 1440 minutes.")
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO daily VALUES (?,?,?,?,?,?)",
                       (employee, day, status, minutes, reason, self.user))
            site = db.execute("SELECT site FROM employees WHERE id=?", (employee,)).fetchone()[0]
            self.invalidate_payroll(db,site,day[:7],day[:7])
            self.audit(db, "Attendance regularised", f"{employee}/{day}")

    def attendance(self, site, month):
        first, last = month_bounds(month)
        records = self.query("SELECT device, stamped FROM punches WHERE site=? AND stamped>=? AND stamped<?",
                             (site, (first - timedelta(days=1)).isoformat(), (last + timedelta(days=2)).isoformat()))
        people = self.query("SELECT * FROM employees WHERE site=? ORDER BY code", (site,))
        overrides = {(row["employee"],row["day"]): row for row in self.query(
            "SELECT d.* FROM daily d JOIN employees e ON e.id=d.employee WHERE e.site=? AND d.day BETWEEN ? AND ?",
            (site, first.isoformat(), last.isoformat()))}
        by_device = {}
        for row in records:
            by_device.setdefault(row["device"], []).append(datetime.fromisoformat(row["stamped"]))
        results = []
        for employee in people:
            start = time.fromisoformat(employee["shift_start"])
            end = time.fromisoformat(employee["shift_end"])
            stamps = sorted(by_device.pop(employee["device"], []))
            spans = {}
            for stamp in stamps:
                workday = stamp.date()
                if end <= start and stamp.time() <= end:
                    workday -= timedelta(days=1)
                spans.setdefault(workday, []).append(stamp)
            for offset in range((last - first).days + 1):
                day = first + timedelta(days=offset)
                if day.isoformat() < employee["joined"] or (employee["exited"] and day.isoformat() > employee["exited"]):
                    continue
                punches = spans.get(day, [])
                scheduled_start = datetime.combine(day, start)
                scheduled_end = datetime.combine(day + timedelta(days=end <= start), end)
                actual = int((punches[-1] - punches[0]).total_seconds() // 60) if len(punches) > 1 else 0
                late = max(0, int((punches[0] - scheduled_start).total_seconds() // 60)) if punches else 0
                early = max(0, int((scheduled_end - punches[-1]).total_seconds() // 60)) if len(punches) > 1 else 0
                scheduled = int((scheduled_end - scheduled_start).total_seconds() // 60)
                status = "Present" if len(punches) > 1 else "Missed punch" if punches else (
                    "Weekly off" if day.weekday() == 6 else "Absent")
                override = overrides.get((employee["id"], day.isoformat()))
                results.append(dict(employee=employee["id"], code=employee["code"], day=day.isoformat(),
                                    status=override["status"] if override else status, punches=len(punches),
                                    first=punches[0].isoformat(" ",timespec="minutes") if punches else "",
                                    last=punches[-1].isoformat(" ",timespec="minutes") if len(punches)>1 else "",
                                    actual=actual, late=late, early=early,
                                    undertime=max(0, scheduled-actual) if len(punches)>1 else 0,
                                    extra=max(0, actual-scheduled), approved=override["overtime"] if override else 0,
                                    reason=override["reason"] if override else ""))
        unknown = [(device, stamp.isoformat(" ", timespec="seconds")) for device, stamps in by_device.items()
                   for stamp in stamps if first <= stamp.date() <= last]
        return results, unknown

    def save_statutory_inputs(self, site, employee, month, values):
        self.require("Admin","Accounts")
        _,last = month_bounds(month)
        if not self.query("SELECT id FROM employees WHERE id=? AND site=?",(employee,site)):
            raise ValueError("Select an employee in this establishment.")
        if values["pf_rate"] not in ("Auto","Off","0.12","0.10") or values["esi_mode"] not in ("Auto","Off","Covered"):
            raise ValueError("Select valid contribution modes.")
        if not values["reason"].strip():
            raise ValueError("Record how coverage and wage bases were reviewed.")
        if not (0 <= values["ncp"] <= last.day and 0 <= values["esi_days"] <= last.day):
            raise ValueError("Paid days and NCP days must be within the selected month.")
        for key in ("pf_wages","esi_wages","tds","refund","vpf"):
            if values[key] < 0:
                raise ValueError("Statutory inputs must be nonnegative.")
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            run = db.execute("SELECT id,state,snapshot FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",
                             (site,month)).fetchone()
            if run and run["state"] != "Draft":
                raise ValueError("Statutory inputs can be changed only before payroll review.")
            key = f"statutory:{site}:{month}:{employee}"
            current = db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            previous = json.loads(current["value"]) if current else {}
            inputs = dict(values)
            if "lwf" not in inputs and "lwf" in previous:
                inputs["lwf"] = previous["lwf"]
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(key,json.dumps(inputs)))
            self.invalidate_payroll(db,site,month,month)
            self.audit(db,"Statutory payroll inputs reviewed",f"{site}/{month}/{employee}")

    def save_lwf_coverage(self, db, site, month, coverage):
        self.require("Admin","HR")
        if not coverage:
            return
        first,last = month_bounds(month)
        employees = {row[0] for row in db.execute(
            "SELECT id FROM employees WHERE site=? AND joined<=? AND (exited='' OR exited>=?)",
            (site,last.isoformat(),first.isoformat()))}
        if not employees.issuperset(coverage):
            raise ValueError("LWF applicability can only be imported for employees active in the selected payroll month.")
        changes = []
        for employee,applies in coverage.items():
            key = f"statutory:{site}:{month}:{employee}"
            current = db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            values = json.loads(current["value"]) if current else {}
            if values.get("lwf") is not applies:
                values["lwf"] = applies
                changes.append((key,json.dumps(values)))
        if not changes:
            return
        run = db.execute("SELECT state FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",
                         (site,month)).fetchone()
        if run and run["state"] != "Draft":
            raise ValueError(f"LWF applicability for {month} can only change in Draft payroll.")
        db.executemany("INSERT OR REPLACE INTO settings VALUES (?,?)",changes)
        self.invalidate_payroll(db,site,month,month)
        self.audit(db,"LWF applicability imported",f"{site}/{month}: {len(changes)} employees")

    def calculate(self, site, month):
        self.require("Admin", "HR", "Accounts")
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            return self.calculate_draft(db,site,month)

    def calculate_draft(self, db, site, month):
        _, last = month_bounds(month)
        profile = self.query("SELECT c.demo FROM sites s JOIN companies c ON c.id=s.company WHERE s.id=?", (site,))[0]
        attendance, unknown = self.attendance(site, month)
        people = self.query("SELECT * FROM employees WHERE site=? ORDER BY code", (site,))
        rows, warnings, blockers = [], [], []
        coverage = self.setting(f"payroll-coverage:{site}:{month}",{})
        if not coverage:
            warnings.append(ASSUMED_PAYROLL_COVERAGE)
        if unknown:
            warnings.append(f"{len(unknown)} punches have unmapped device IDs.")
        for person in people:
            days = [row for row in attendance if row["employee"] == person["id"]]
            if not days:
                continue
            versions = self.query("SELECT * FROM salary WHERE employee=? AND effective<=? ORDER BY effective DESC",
                                  (person["id"], last.isoformat()))
            if not versions:
                blockers.append(f"{person['code']}: missing salary history.")
                continue
            basic = allowance = overtime = Decimal(0)
            paid_days = Decimal(0)
            salary_days = []
            for day in days:
                version = next((item for item in versions if item["effective"] <= day["day"]), None)
                if version is None:
                    blockers.append(f"{person['code']}: no salary effective on {day['day']}.")
                    break
                factor = Decimal("0.5") if day["status"] == "Half-day" else Decimal(
                    day["status"] not in ("Unpaid leave", "Absent", "Missed punch"))
                day_overtime = (Decimal(version["basic"]) * day["approved"] * 2 / (last.day * 480)
                                if day["approved"] and profile["demo"] else Decimal(0))
                salary_days.append((day["day"],version,factor,day_overtime))
                paid_days += factor
                basic += Decimal(version["basic"]) * factor / last.day
                allowance += Decimal(version["allowance"]) * factor / last.day
                overtime += day_overtime
            if len(salary_days) != len(days):
                continue
            adjustments = self.query("SELECT label, amount FROM adjustments WHERE employee=? AND month=? ORDER BY label",
                                     (person["id"], month))
            extra = sum(item["amount"] for item in adjustments if item["amount"] > 0)
            deductions = -sum(item["amount"] for item in adjustments if item["amount"] < 0)
            basic, allowance, overtime = [int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))
                                          for x in (basic, allowance, overtime)]
            gross = basic + allowance + overtime + extra
            saved = self.setting(f"statutory:{site}:{month}:{person['id']}",{})
            inputs = automatic_statutory(person,versions,salary_days,month,basic,allowance,overtime,
                                         paid_days,coverage,saved)
            for mode, fields in (
                ("pf_rate",("pf_wages","pf_capped","ncp")),
                ("esi_mode",("esi_wages","esi_days")),
            ):
                if saved.get(mode,"Auto") != "Auto":
                    inputs.update({key:saved[key] for key in (mode,*fields) if key in saved})
                    inputs.pop("eps_wages" if mode == "pf_rate" else "esi_paid_days",None)
                    if saved[mode] == "Off":
                        inputs[fields[0]] = 0
                    if mode == "pf_rate":
                        inputs["eps_member"] = saved.get("eps_member",inputs["eps_member"])
            statutory = {}
            try:
                statutory = statutory_amounts(inputs,gross,month)
                reviewed_note = saved.get("reason","")
                if saved.get("pf_rate","Auto") == "Auto" or saved.get("esi_mode","Auto") == "Auto":
                    reviewed_note = " ".join(filter(None,(reviewed_note,inputs["reason"])))
                statutory["review_note"] = reviewed_note
                statutory["esi_reason"] = inputs.get("esi_reason",0)
                statutory["esi_last_day"] = inputs.get("esi_last_day","")
                statutory["esi_days_need_review"] = ("esi_paid_days" in inputs and statutory["esi_mode"] == "Covered"
                                                     and Decimal(inputs["esi_paid_days"]) % 1 != 0)
                statutory["reviewed_by"] = inputs.get("reviewer","")
                deductions += statutory["employee_total"] + statutory["refund"]
                if statutory["pf_rate"] != "Off" and not re.fullmatch(r"[0-9]{12}",person["uan"]):
                    warnings.append(f"{person['code']}: PF ECR requires a 12-digit UAN.")
                if statutory["esi_mode"] == "Covered":
                    if not re.fullmatch(r"[0-9]{10}",person["esi"]):
                        warnings.append(f"{person['code']}: ESIC export requires a 10-digit insurance number.")
                    if statutory["esi_days_need_review"]:
                        warnings.append(f"{person['code']}: review fractional attendance before preparing ESIC days.")
            except ValueError as exc:
                blockers.append(f"{person['code']}: {exc}")
            net = gross - deductions
            if any(day["status"] == "Missed punch" for day in days):
                blockers.append(f"{person['code']}: resolve missed punches.")
            if not person["account"] or not person["ifsc"]:
                warnings.append(f"{person['code']}: missing bank details.")
            if net < 0:
                blockers.append(f"{person['code']}: negative net pay.")
            personal = self.setting(f"employee-statutory:{person['id']}",{})
            rows.append({key: person[key] for key in ("code","name","account","ifsc","centre","department","uan","esi","designation")} |
                        dict(basic=basic, allowance=allowance, overtime=overtime, extra=extra,
                             deductions=deductions, gross=gross, net=net, paid_days=str(paid_days),
                             adjustments=adjustments, statutory=statutory,
                             salary_rates=[list(rate) for rate in sorted({(version["basic"],version["allowance"])
                                           for _,version,_,_ in salary_days})],
                             present_address=personal.get("present_address",""),
                             permanent_address=personal.get("permanent_address","")))
        if not rows:
            blockers.append("No employees could be calculated.")
        snapshot = dict(rows=rows, warnings=warnings, blockers=blockers, demo=bool(profile["demo"]),
                        attendance=attendance, calculated=now(), month=month, payroll_rules=1)
        previous = db.execute("SELECT * FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",
                              (site, month)).fetchone()
        if previous and previous["state"] == "Draft":
            db.execute("UPDATE runs SET snapshot=? WHERE id=?", (json.dumps(snapshot), previous["id"]))
            run = previous["id"]
        elif previous:
            raise ValueError("This payroll period already has a reviewed run. Return it to draft if allowed.")
        else:
            run = db.execute("INSERT INTO runs VALUES (NULL,?,?,1,'Draft',?)",
                             (site, month, json.dumps(snapshot))).lastrowid
        self.audit(db, "Payroll calculated", run)
        return run

    def change_state(self, run, target):
        transitions = {
            ("Draft","HR Reviewed"): ("Admin","HR"),
            ("HR Reviewed","Draft"): ("Admin","HR","Accounts"),
            ("HR Reviewed","Accounts Approved"): ("Admin","Accounts"),
            ("Accounts Approved","Locked"): ("Admin","Accounts"),
        }
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
            roles = transitions.get((current["state"], target))
            if not roles:
                raise ValueError(f"{current['state']} cannot move to {target}.")
            self.require(*roles)
            snapshot = json.loads(current["snapshot"])
            blockers = [message for message in snapshot["blockers"] if message != LEGACY_LIVE_APPROVAL]
            stale = current["state"] in ("Draft","HR Reviewed") and not snapshot.get("payroll_rules")
            if target != "Draft" and (blockers or stale):
                raise ValueError("\n".join([*blockers,*([STALE_PAYROLL] if stale else [])]))
            raw = current["snapshot"]
            if blockers != snapshot["blockers"]:
                snapshot["blockers"] = blockers
                raw = json.dumps(snapshot)
            db.execute("UPDATE runs SET state=?,snapshot=? WHERE id=?",(target,raw,run))
            self.audit(db, "Payroll state changed", f"{run}/{target}")

    def create_batch(self, run):
        self.require("Admin","Accounts")
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
            if current["state"] not in ("Accounts Approved","Locked"):
                raise ValueError("Accounts approval is required.")
            recent = dict(db.execute("""SELECT p.code, p.state FROM payments p JOIN bank b ON p.batch=b.id
                WHERE b.run=? ORDER BY b.id""", (run,)).fetchall())
            rows = [row for row in json.loads(current["snapshot"])["rows"] if row["net"] > 0 and
                    (row["code"] not in recent or recent[row["code"]] in ("Rejected","Returned"))]
            if not rows:
                raise ValueError("No unpaid or rejected beneficiaries eligible for a batch.")
            if any(not row["account"] or not row["ifsc"] for row in rows):
                raise ValueError("Bank details are missing in the approved snapshot.")
            batch = db.execute("INSERT INTO bank VALUES (NULL,?,?,?)", (run, now(), "")).lastrowid
            db.executemany("INSERT INTO payments VALUES (?,?,?,'Pending','')",
                           [(batch, row["code"], row["net"]) for row in rows])
            self.audit(db, "Bank batch created", batch)
            return batch

    def record_payment(self, batch, code, state, reference):
        self.require("Admin","Accounts")
        with self.tx() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT state FROM payments WHERE batch=? AND code=?", (batch,code)).fetchone()
            allowed = {"Pending": {"Paid","Rejected","Returned"}, "Paid": {"Returned"}}
            if not old or state not in allowed.get(old["state"], set()) or not reference.strip():
                raise ValueError("Select an eligible payment and enter the bank reference.")
            db.execute("UPDATE payments SET state=?, reference=? WHERE batch=? AND code=?",
                       (state,reference,batch,code))
            self.audit(db, "Bank result recorded", f"{batch}/{code}/{state}")

    def seed_demo(self):
        company = self.setting("seeded-demo-company")
        if company is None:
            companies = self.query("SELECT id FROM companies WHERE demo=1 AND name IN "
                                   "('Cedar Bridge Services - Demo','Cedar Bridge Services — Demo') ORDER BY id LIMIT 1")
            company = companies[0]["id"] if companies else self.company("Cedar Bridge Services - Demo", True)
            self.set_setting("seeded-demo-company",company)
        if not self.query("SELECT id FROM companies WHERE id=? AND demo=1",(company,)):
            return
        if self.setting(f"archived-company:{company}",False):
            return
        sites = self.query("SELECT id FROM sites WHERE company=? AND name='Demo Payroll Lab'",(company,))
        site = sites[0]["id"] if sites else self.add_site(
            company,"Demo Payroll Lab","Office / Shop","Ludhiana, Punjab","24","No")
        if self.query("SELECT id FROM runs WHERE site=? AND month='2026-11' AND state<>'Draft'",(site,)):
            return
        for index, (code,name,title,department,centre,account,ifsc,device,basic,allowance) in enumerate(DEMO_ROWS,1):
            existing = self.query("SELECT id FROM employees WHERE site=? AND code=?",(site,code))
            basic, allowance = ((15000,3000),(16000,3500),(17000,3500))[index-1]
            employee = self.save_employee(site, dict(code=code,name=name,joined="2026-10-01",designation=title,
                category="Skilled",employment="Permanent",department=department,centre=centre,account=account,
                ifsc=ifsc,device=device,uan=f"{index:012d}",esi=f"{index:010d}",shift_start="22:00" if code=="E003" else "09:00",
                shift_end="06:00" if code=="E003" else "17:00"),existing[0]["id"] if existing else None)
            self.set_salary(employee,"2026-10-01",basic,allowance)
            with self.tx() as db:
                if not existing:
                    db.execute("INSERT INTO letters VALUES (NULL,?,?,?,?,?)",
                           (employee,"Appointment","2026-10-01",f"Dear {name},\nYou are appointed as {title}.","Demo"))
                for day in range(1,31):
                    workday = date(2026,11,day)
                    if workday.weekday() != 6 and (index != 2 or day != 10):
                        if code == "E003":
                            punches = [(workday,"22:00:00"),(workday+timedelta(days=1),"06:00:00")]
                        else:
                            punches = [(workday,"09:00:00"),(workday,"17:00:00")]
                        db.executemany("INSERT OR IGNORE INTO punches VALUES (?,?,?,NULL)",
                                       [(site,device,f"{punch_day}T{clock}") for punch_day,clock in punches])
            if index == 2:
                self.regularise(employee,"2026-11-10","Unpaid leave",0,"Fictional leave example")
            paid_days = 29 if index == 2 else 30
            wages = sum(int((Decimal(amount)*100*paid_days/30).quantize(
                Decimal(1),rounding=ROUND_HALF_UP)) for amount in (basic,allowance))
            self.save_statutory_inputs(site,employee,"2026-11",dict(
                pf_rate="0.12",pf_wages=wages,pf_capped=True,eps_member=True,
                esi_mode="Covered",esi_wages=wages,esi_days=paid_days,ncp=30-paid_days,
                lwf=True,psdt=True,tds=0,refund=0,vpf=0,reviewer="Demo setup",
                reason="Fictional PF, ESI, LWF and PSDT coverage assumptions."))
        run = self.calculate(site, "2026-11")
        for target in ("HR Reviewed", "Accounts Approved", "Locked"):
            self.change_state(run, target)


WAGES = "https://egazette.servantsofknowledge.in/details/in.gazette.punjabdsa.2026-11-05.92875/"
OSH = "https://egazette.servantsofknowledge.in/details/in.gazette.punjabdsa.2026-11-03.92868/"
SOCIAL = "https://lexplosion.in/wp-content/uploads/2026/11/Punjab-social-security-rule-2026.pdf"
EPFO = "https://www.epfindia.gov.in/"
ESIC = "https://www.esic.gov.in/"
PBL = "https://pblabour.gov.in/"
TAX = "https://www.incometax.gov.in/iec/foportal/newformpage/forms/form138-um"
PSDT = "https://psdt.punjab.gov.in/"
LABOUR = "https://labour.gov.in/"

PUNJAB_NOTICE_SUMMARIES = (
    ("Code on Wages (Punjab) Rules, 2026", "5 November 2026", WAGES, f"""
                <p><b>5 November 2026 · G.S.R. 61</b></p>
                <ul>
                  <li><b>Form I:</b> Employee Register.</li>
                  <li><b>Form IV:</b> Register of wages, overtime, advances, fines and deductions
                  for damage or loss. Record actual payment dates and receipts or bank transaction IDs.</li>
                  <li><b>Form IX:</b> Attendance Register-cum-Muster Roll.</li>
                  <li><b>Form V:</b> Issue the statutory wage slip on or before payment of wages.</li>
                </ul>
                <p>Keep the prescribed registers electronically or on paper for five years
                from the last entry. The Form IV Excel export in Reports is a working copy.
                Complete the missing employer, wage-rate and actual payment details before statutory use.</p>
                <p><a href="{WAGES}">Punjab Gazette, 5 November 2026</a></p>
    """),
    ("Punjab Social Security Rules, 2026", "5 November 2026", WAGES, f"""
                <p><b>5 November 2026 · G.S.R. 62</b></p>
                <p>Covers state-level procedures including gratuity claims, notices and related employer
                obligations.</p>
                <p><a href="{WAGES}">Punjab Gazette, 5 November 2026</a></p>
    """),
    ("Punjab Occupational Safety, Health and Working Conditions Rules, 2026", "3 November 2026", OSH, f"""
                <p><b>3 November 2026 · G.S.R. 58</b></p>
                <p>Includes prescribed appointment-letter particulars and requirements for working
                conditions. Check the provisions applicable to the establishment.</p>
                <p><a href="{OSH}">Punjab Gazette, 3 November 2026</a></p>
    """),
)
COVERAGE = (
    ("Punjab wages","Form I — Employee Register", WAGES,"G.S.R.61/C.A.29/2019/S.67/2026","2026-11-05","Form I working export in Reports. Complete fields missing from employee records."),
    ("Punjab wages","Form IV — Wages, overtime, advances, fines and damage/loss deductions", WAGES,"G.S.R.61/C.A.29/2019/S.67/2026","2026-11-05","Form IV working export in Reports. Complete wage rates, payment evidence and event details."),
    ("Punjab wages","Form IX — Attendance Register-cum-Muster Roll", WAGES,"G.S.R.61/C.A.29/2019/S.67/2026","2026-11-05","Form IX working export in Reports. Confirm overtime, assignments and signatures."),
    ("Punjab wages","Form V — Wage Slip", WAGES,"G.S.R.61/C.A.29/2019/S.67/2026","2026-11-05","Form V working export in Reports. Complete issue and payment particulars."),
    ("Punjab wages","Minimum wage and VDA verification", PBL,"","", "Verify operative notifications by category, location and period."),
    ("Punjab wages","Wage notices, bonus and wage-payment records", WAGES,"G.S.R.61/C.A.29/2019/S.67/2026","2026-11-05","Identify each required notice and bonus record with rule and appendix."),
    ("Punjab OSH","Appointment letter", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Editable Rule 10 appointment template in Employees > Issue letter. Confirm applicable particulars before issue."),
    ("Punjab OSH","Annual return including wage-return cross-reference", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Verify operative return, field mapping and submission route."),
    ("Punjab OSH","Work hours, shift notices, weekly rest and compensatory holidays", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Trace affected establishment classes and prescribed displays."),
    ("Punjab OSH","Leave and leave encashment records", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Verify required field order and retention."),
    ("Punjab OSH","Accident, dangerous occurrence and occupational disease", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Inventory event forms, deadlines, authority and notification route."),
    ("Punjab OSH","Contract labour, migrant workers and construction registers", OSH,"G.S.R.58/C.A.37/2020/Ss.133and135/2026","2026-11-03","Determine thresholds, licences, registers and contribution evidence."),
    ("Social security","Gratuity Form IV nominations and Form VI modifications", SOCIAL,"G.S.R.62/C.A.36/2020/Ss.154 and 156/2026","2026-11-05","Gazette originals linked from Reports; complete from claim and nomination records."),
    ("Social security","Other gratuity notices, claims, determination and payment", SOCIAL,"G.S.R.62/C.A.36/2020/Ss.154 and 156/2026","2026-11-05","Verify every operative form and historic transition."),
    ("Social security","Maternity claims, records and Punjab Form XXIII", SOCIAL,"G.S.R.62/C.A.36/2020/Ss.154 and 156/2026","2026-11-05","Blank Form XXIII working template in Reports; complete case and payment history."),
    ("Social security","Employees’ compensation and construction cess", SOCIAL,"G.S.R.62/C.A.36/2020/Ss.154 and 156/2026","2026-11-05","Identify report templates, applicability and payment procedures."),
    ("EPFO","PF, EPS, EDLI and regular ECR review export", ECR_SPEC,"","","Ordinary capped EPS, EPF and EDLI calculations implemented. Verify portal acceptance, special classes, charges, arrears and revised ECR."),
    ("ESIC","ESI contributions, upload, accident reports and challans", ESI_SPEC,"","","Contribution working implemented for reviewed coverage and wages. Verify current upload template, special exemptions and event forms."),
    ("Punjab welfare","Labour Welfare Fund", LWF_ACT,"Section 9-A","","Monthly contributions implemented for confirmed applicability. Portal template workbook in Reports. Complete employee details and leave indicators before uploading."),
    ("Punjab tax","Punjab State Development Tax", PSDT,"","","Monthly contribution implemented for confirmed liability. Verify exemptions, adjustments and official return workflow."),
    ("Salary TDS","Form 138 / legacy Form 24Q, declarations and salary TDS certificates", TAX,"","","Successor identified in official manual. Verify period transition, utility, certificates and corrections."),
    ("Shops and establishments","Punjab registration, registers and displays", PBL,"","","Verify continuing obligations, exemptions and interaction with Labour Codes."),
    ("Industrial relations","Standing orders, committees, notices and employer returns", LABOUR,"","","Verify Punjab final/draft status and proceedings applicable to each profile."),
    ("Central jurisdiction","Central wage, OSH and social security formats", LABOUR,"","","Verify appropriate government, operative versions and prescribed formats separately."),
    ("Other employer records","POSH, apprentices, child labour and regulated sectors", LABOUR,"","","Identify applicable records, confidentiality and any separate sector filings."),
)

LEGAL_HEADERS = ("Area", "Requirement", "Notification / reference", "Source", "Gazette publication",
                 "Effective date", "Research date", "Establishment profile", "Worker count",
                 "Contract labour", "Applicability", "Status", "Next verification", "App output",
                 "Fields / language / signature", "Frequency / due date / trigger", "Recipient / channel / retention")

def coverage_rows(profile):
    rows = []
    for area, requirement, reference_url, reference, published, note in COVERAGE:
        status, location = "Pending", "Legal Coverage Register"
        if note.startswith(("Form I working","Form IV working","Form V working","Form IX working","Blank Form XXIII")):
            status, location = "Working export", "Reports > Punjab statutory forms"
        elif note.startswith("Gazette originals linked"):
            status, location = "Source forms linked", "Reports > Punjab statutory forms"
        rows.append((area, requirement, reference, reference_url, published, "", "2026-12-10",
                     profile.get("profile",""), profile.get("workforce",""), profile.get("contractors",""),
                     "Applicability needs review", status, note, location, "Pending","Pending","Pending"))
    return rows


def cell_text(value):
    if isinstance(value, datetime):
        return value.isoformat(" ",timespec="seconds")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value).strip()

def read_grid(path):
    suffix = Path(path).suffix.lower()
    if suffix in (".csv",".txt"):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(8192)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel_tab if suffix == ".txt" else csv.excel
            return [[cell_text(v) for v in row] for row in csv.reader(handle, dialect)]
    if suffix == ".xls":
        import xlrd
        book = xlrd.open_workbook(path)
        try:
            sheet = book.sheet_by_index(0)
            return [[cell_text(xlrd.xldate_as_datetime(cell.value,book.datemode)
                               if cell.ctype==xlrd.XL_CELL_DATE else cell.value)
                     for cell in sheet.row(index)] for index in range(sheet.nrows)]
        finally:
            book.release_resources()
    if suffix != ".xlsx":
        raise ValueError("Use CSV, delimited TXT, XLS or XLSX.")
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        return [[cell_text(cell) for cell in row] for row in book.active.values]
    finally:
        book.close()

def punch_rows(grid, skip, id_col, date_col, time_col, stamp_format):
    records, errors = [], []
    for row_number, row in enumerate(grid[skip:], skip+1):
        if not any(row):
            continue
        try:
            device = row[id_col].strip()
            value = row[date_col].strip()
            if time_col is not None:
                value = value.split(" ")[0] + " " + row[time_col].strip()
            if not device:
                raise ValueError("Missing device ID")
            stamp = datetime.strptime(value, stamp_format) if stamp_format else datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                raise ValueError("Use local device time without a timezone")
            records.append((device, stamp.isoformat(timespec="seconds")))
        except (IndexError, ValueError) as exc:
            errors.append((row_number,str(exc)))
    return records, errors

def write_grid(path, title, columns, rows):
    if Path(path).suffix.lower() == ".csv":
        with open(path,"w",encoding="utf-8-sig",newline="") as handle:
            out = csv.writer(handle)
            out.writerow(columns)
            for row in rows:
                out.writerow([("'" + x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x)
                              for x in row])
        return
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    book = Workbook()
    sheet = book.active
    sheet.title = title[:31]
    sheet.append(list(columns))
    for row in rows:
        sheet.append(list(row))
    for cell in sheet[1]:
        cell.font = Font(bold=True,color="FFFFFF")
        cell.fill = PatternFill("solid",fgColor="302C28")
    for column in sheet.columns:
        for cell in column[1:]:
            if cell.data_type == "f":
                cell.data_type = "s"
        sheet.column_dimensions[column[0].column_letter].width = min(64,max(
            15,max(len(str(cell.value or "")) for cell in column)+3))
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    book.save(path)

def money(value):
    return Decimal(value) / 100

EARNINGS = (("basic","Basic pay"),("allowance","Allowance"),("overtime","Overtime"),("extra","Other earnings"))
DEDUCTIONS = (("pf_employee","Employee PF"),("esi_employee","Employee ESI"),
              ("psdt","Punjab State Development Tax"),("lwf_employee","Employee LWF"),
              ("tds","Salary TDS"),("refund","EPF advance refund"))
PAY_COLUMNS = ("Employee code","Employee name","Cost centre","Paid days",
               *(label for _,label in EARNINGS),"Gross pay",*(label for _,label in DEDUCTIONS),
               "Other deductions","Total deductions","Net pay")

def deduction_values(row):
    statutory = row.get("statutory",{})
    amounts = [statutory.get(key,0) for key,_ in DEDUCTIONS]
    return (*amounts,row["deductions"]-sum(amounts))

def payroll_grid(rows):
    return [(row["code"],row["name"],row["centre"],Decimal(row["paid_days"]),
             *(money(row[key]) for key,_ in EARNINGS),money(row["gross"]),
             *(money(value) for value in deduction_values(row)),
             money(row["deductions"]),money(row["net"])) for row in rows]


PUNJAB_WAGE_FORMS = (
    "Form I - Employee Register",
    "Form IV - Wage Register",
    "Form V - Wage Slip",
    "Form IX - Attendance and Muster Roll",
    "Form XXIII - Maternity Benefit Register",
    "Gratuity Forms IV-VIII - Gazette originals",
)

FORM_I_FIELDS = (
    "Employee code","Name","Surname","Gender","Parent or spouse name","Date of birth","Place of birth",
    "Nationality","Education level","Joining date","Designation","Skill category","Employment type",
    "Posting details","Pay","Promotion","Mobile number","UAN","PAN","Nominee","Family details","EPS / NPS",
    "ESIC IP number","Aadhaar","Bank account number","Bank","Branch (IFSC)","Present address",
    "Permanent address","Service book number","Exit date","Exit reason","Identification mark","Photo",
    "Specimen signature / thumb impression","Remarks",
)

MATERNITY_FIELDS = (
    "Serial number","Employee name and required family particulars","Appointment date","Nature of work",
    "Employment, layoff and non-employment history (monthly table below)","Section 62 notice date",
    "Discharge or dismissal date","Date proof of pregnancy was produced","Child's birth date",
    "Date proof of delivery or other applicable event was produced","Date proof of illness was produced",
    "Advance benefit date and amount","Subsequent benefit payment date and amount",
    "Section 64 bonus date and amount","Section 65(1) or (3) leave wages date and amount",
    "Section 65(2) leave period, payment date and amount","Section 62 nominee",
    "Death date, recipient, amount and payment date, if applicable",
    "Surviving child's beneficiary and payment period, if applicable","Employer signature",
)

def punjab_form_workbook(path, form, company, site, month, employees, snapshot=None, demo=False):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    month_bounds(month)
    book = Workbook()
    book.remove(book.active)
    def sheet_for(title, heading):
        sheet = book.create_sheet(title)
        sheet.append((heading,))
        sheet.append(("Establishment",site,"Employer",company))
        sheet.append(("Owner",None,"Registration / LIN",None))
        sheet.append(("Period",month,"Status","Demo working copy" if demo else "Working copy"))
        return sheet

    if form == "I":
        sheet = sheet_for("Form I","FORM I - EMPLOYEE REGISTER")
        sheet.append(("Employer PAN/TAN",None))
        sheet.append(tuple(f"{number}. {label}" for number,label in enumerate(FORM_I_FIELDS,1)))
        for employee in employees:
            get = employee.get
            surname = get("surname")
            name = employee["name"]
            if surname and name.casefold().endswith(" "+surname.casefold()):
                name = name[:-(len(surname)+1)]
            aadhaar = get("aadhaar_last4")
            sheet.append((employee["code"],name,surname,get("gender"),get("family_name"),get("birth_date"),
                          get("birth_place"),get("nationality"),get("education"),employee["joined"],
                          employee["designation"],employee["category"],employee["employment"],
                          get("posting") or employee["branch"] or employee["department"],get("monthly_pay"),
                          get("promotion"),get("mobile"),employee["uan"],employee["pan"],get("nominee"),
                          get("family_details"),get("pension"),employee["esi"],"XXXXXXXX"+aadhaar if aadhaar else get("aadhaar_masked"),
                          employee["account"],get("bank_name"),employee["ifsc"],get("present_address"),
                          get("permanent_address"),get("service_book"),employee["exited"],get("exit_reason"),
                          get("identification_mark"),None,None,get("remarks")))
        sheet.freeze_panes = "C7"
        sheet.auto_filter.ref = f"A6:AJ{sheet.max_row}"
    elif form == "IX":
        sheet = sheet_for("Form IX","FORM IX - ATTENDANCE REGISTER CUM MUSTER ROLL")
        columns = tuple(label for day in range(1,32) for label in (f"{day} In",f"{day} Out"))
        sheet.append(("Serial","Employee code","Name","Designation","Shift","Place / section / department",
                      *columns,"Days worked","Overtime hours worked","Tour / outside assignment","Register keeper signature"))
        people = {employee["code"]:employee for employee in employees}
        days_by_code = {}
        for entry in snapshot["attendance"]:
            days_by_code.setdefault(entry["code"],{})[int(entry["day"][-2:])] = entry
        if not days_by_code:
            raise ValueError("No attendance is recorded for this period.")
        for serial,(code,days) in enumerate(sorted(days_by_code.items()),1):
            employee = people.get(code,{})
            shift = "–".join(filter(None,(employee.get("shift_start"),employee.get("shift_end"))))
            times = tuple(days.get(day,{}).get(key) or None for day in range(1,32) for key in ("first","last"))
            worked = sum((Decimal("0.5") if entry["status"]=="Half-day" else
                          Decimal(entry["status"]=="Present") for entry in days.values()),Decimal(0))
            sheet.append((serial,code,employee.get("name"),employee.get("designation"),shift,
                          employee.get("department"),*times,worked,None,None,None))
            sheet.append((None,code,"In / out signatures"))
        sheet.freeze_panes = "G6"
    elif form == "V":
        staff = {employee["code"]:employee for employee in employees}
        for index,row in enumerate(snapshot["rows"],1):
            employee = staff.get(row["code"],{})
            detail = row.get("statutory",{})
            pf,esi = (detail.get(key) for key in ("pf_employee","esi_employee"))
            sheet = sheet_for(f"Form V {index}","FORM V - WAGE SLIP")
            for label,value in (
                ("Date of issue",None),("Establishment address",None),
                ("1. Employee name",row["name"]),("2. Parent or spouse name",employee.get("family_name")),
                ("3. Designation",row.get("designation") or employee.get("designation")),
                ("4. UAN",row.get("uan")),("5. Bank account number",row.get("account")),
                ("6. Wage period",month),("7(a). Basic rate",None),("7(b). DA rate",None),
                ("7(c). Other allowance rate",None),("8. Attendance / units of work",None),
                ("9. Overtime wages",money(row["overtime"])),("10. Gross wages payable",money(row["gross"])),
                ("11. Total deductions",money(row["deductions"])),
                ("11(a). PF",money(pf) if pf is not None else None),
                ("11(b). ESI",money(esi) if esi is not None else None),
                ("11(c). Other deductions",money(row["deductions"]-pf-esi) if pf is not None and esi is not None else None),
                ("12. Net wages paid",None),("Employer / pay-in-charge signature",None),
                ("Payroll net payable for reconciliation",money(row["net"])),
            ):
                sheet.append((label,value))
        if not book.worksheets:
            raise ValueError("No employee payroll records are available for this period.")
    elif form == "XXIII":
        sheet = sheet_for("Form XXIII","FORM XXIII - MATERNITY BENEFIT CLAIM AND PAYMENT REGISTER")
        for number,label in enumerate(MATERNITY_FIELDS,1):
            sheet.append((f"{number}. {label}",None))
        sheet.append(("Month","Days employed","Days laid off","Days not employed","Remarks"))
        for _ in range(12):
            sheet.append((None,None,None,None,None))
    else:
        raise ValueError("Unknown Punjab statutory form.")
    review = book.create_sheet("Review before use")
    review.append(("Source", "Punjab Gazette (Extraordinary), 5 November 2026"))
    review.append(("Gazette copy",SOCIAL if form=="XXIII" else WAGES))
    review["B2"].hyperlink = review["B2"].value
    review["B2"].style = "Hyperlink"
    review.append(("Completion","Complete blank fields from verified establishment, employee and payment records."))
    if form == "I":
        review.append(("Employee name","Surname is separated when it matches the end of the name. Aadhaar is masked; complete required identity and supporting particulars using authorised records."))
    if form == "IX":
        review.append(("Attendance","In and out are saved punch timestamps. Confirm worked days, overtime, tours and signatures."))
    if form == "V":
        review.append(("Payment","Complete issue date, address, wage rates, attendance, actual payment and signature. Net payable is shown for reconciliation."))
    if form == "XXIII":
        review.append(("Template","Duplicate the Form XXIII tab for each applicable employee and enter the verified claim and payment history."))
    for sheet in book.worksheets:
        sheet.sheet_view.showGridLines = False
        heading_row = 6 if sheet.title=="Form I" else 5 if sheet.title=="Form IX" else 1
        for cell in sheet[heading_row]:
            cell.fill = PatternFill("solid",fgColor="173742")
            cell.font = Font(bold=True,color="FFFFFF")
            cell.alignment = Alignment(wrap_text=True,vertical="center")
        sheet.row_dimensions[heading_row].height = 36
        for column in sheet.columns:
            letter = get_column_letter(column[0].column)
            width = max((len(str(cell.value or "")) for cell in column),default=14)+2
            sheet.column_dimensions[letter].width = min(max(width,15),65 if sheet.max_column<=5 else 28)
            for cell in column:
                if cell.data_type=="f":
                    cell.data_type="s"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape" if sheet.max_column>8 else "portrait"
        sheet.page_setup.fitToWidth = 1 if sheet.max_column<=8 else 0
        sheet.page_setup.fitToHeight = 0
    book.save(path)
    book.close()

LWF_UPLOAD_HEADERS = (
    "Employee_Name","Father_Or_Husband_Name","Gender",
    "Aadhar_Or_Passport_No(Write_'A'_Before_Aadhar_Write_'P'_Before_PassportNo)",
    "Mobile","Bank_Account_No(Write_'A'_Before_AccNo)","Bank_Name","IFSCCode","ESIC_No","PF_No",
    "Date_of_Birth","Date_of_Joining","Date_of_Relieving","Location",
    "Nationality(0_Punjab_1_India_2_Non-India)","No_Of_Months_Employee_On_Leave(IfAny)",
    "Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar",
)

def lwf_financial_year(month):
    first,_ = month_bounds(month)
    year = first.year if first.month>=4 else first.year-1
    return f"{year}-04",f"{year+1}-03"

def write_lwf_upload(path, snapshots, employees, location):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    people = {employee["code"]:employee for employee in employees}
    covered = {}
    for snapshot in snapshots:
        for row in snapshot["rows"]:
            detail = row.get("statutory",{})
            if detail.get("lwf_employee") or detail.get("lwf_employer"):
                covered[row["code"]] = row
    if not covered:
        raise ValueError("No LWF contributions found in the approved payroll months for this financial year.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Sheet1"
    sheet.append(LWF_UPLOAD_HEADERS)
    for code,row in sorted(covered.items()):
        employee = people.get(code,{})
        bank = row.get("account") or ""
        joined,exited = (date.fromisoformat(employee[key]) if employee.get(key) else None
                         for key in ("joined","exited"))
        aadhaar = employee.get("aadhaar")
        nationality = employee.get("lwf_nationality","")
        birth = employee.get("birth_date")
        sheet.append((row["name"],employee.get("lwf_family_name"),employee.get("gender"),
                      "A"+aadhaar if aadhaar else None,employee.get("mobile"),"A"+bank if bank else None,
                      employee.get("bank_name"),row.get("ifsc"),row.get("esi"),employee.get("pf_number"),
                      date.fromisoformat(birth) if birth else None,joined,exited,
                      employee.get("lwf_location") or location or None,
                      int(nationality) if nationality else None,None,*([None]*12)))
        for column in (1,2,3,4,5,6,7,8,9,10,14):
            cell = sheet.cell(sheet.max_row,column)
            if cell.value is not None:
                cell.data_type = "s"
        for column in (11,12,13):
            sheet.cell(sheet.max_row,column).number_format = "d-mmm-yyyy"
    for column,heading in enumerate(LWF_UPLOAD_HEADERS,1):
        sheet.column_dimensions[get_column_letter(column)].width = min(40,max(9,len(heading)+2))
    book.save(path)
    book.close()

FORM_IV_COLUMNS = (
    "Sl. No.","Employee register serial / employee code","Employee name","Designation","Department",
    "Payment frequency","Wage period from–to","Total days worked","Overtime hours / piece output",
    "Basic rate","DA rate","Allowance rate","Basic earned","DA earned","Allowances earned","Overtime earned",
    "Total wages earned","EPF","ESIC","Society","Income tax","Insurance","Others","Fine recovery",
    "Damage or loss recovery","Total deductions","Net payment","Date of payment","Employee receipt / bank transaction ID",
    "Act or omission and date","Fine imposed","Description of damage or loss","Employer / representative signature",
)

def write_form_iv(path, company, establishment, snapshot):
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    first,last = month_bounds(snapshot["month"])
    attendance = {}
    for day in snapshot.get("attendance",[]):
        attendance.setdefault(day["code"],[]).append(day)
    rows = []
    for index,row in enumerate(snapshot["rows"],1):
        days = attendance.get(row["code"])
        worked = sum((Decimal("0.5") if day["status"]=="Half-day" else
                      Decimal(day["status"]=="Present") for day in days),Decimal(0)) if days else None
        detail = row.get("statutory",{})
        epf,esi,tds = (detail.get(key) for key in ("pf_employee","esi_employee","tds"))
        known = sum(amount or 0 for amount in (epf,esi,tds))
        rates = row.get("salary_rates",[])
        basic_rate, allowance_rate = map(money,rates[0]) if len(rates) == 1 else (None,None)
        rows.append((index,row["code"],row["name"],row.get("designation"),row["department"],"Monthly",
                     f"{first:%d/%m/%Y} – {last:%d/%m/%Y}",worked,None,basic_rate,None,allowance_rate,
                     money(row["basic"]),None,money(row["allowance"]+row["extra"]),money(row["overtime"]),
                     money(row["gross"]),*(money(value) if value is not None else None for value in (epf,esi)),
                     None,money(tds) if tds is not None else None,None,money(row["deductions"]-known),
                     None,None,money(row["deductions"]),money(row["net"]),None,None,None,None,None,None))
    if not rows:
        raise ValueError("The payroll snapshot contains no employee rows.")
    write_grid(path,"Form IV",FORM_IV_COLUMNS,rows)
    book = load_workbook(path)
    sheet = book["Form IV"]
    sheet.insert_rows(1,9)
    metadata = (
        ("Punjab Form IV — Wage Register Working Copy",None),
        ("Wages, overtime, advances, fines and deductions for damage and loss",None),
        ("Establishment",establishment),("Employer",company),("Owner",None),
        ("Employer PAN/TAN",None),("Establishment registration / LIN",None),
        ("Wage period",snapshot["month"]),
        ("DEMO ONLY — fictional payroll" if snapshot["demo"] else "WORKING COPY — review before statutory use",None),
    )
    for number,(label,value) in enumerate(metadata,1):
        sheet.cell(number,1,label)
        if value is not None:
            sheet.cell(number,7,str(value)).data_type="s"
    for line in (1,2,9):
        sheet.merge_cells(start_row=line,start_column=1,end_row=line,end_column=13)
        sheet.cell(line,1).font = Font(bold=True,color="173742",size=14 if line==1 else 10)
    sheet.row_dimensions[10].height = 44
    for col in range(1,34):
        header = sheet.cell(10,col)
        header.value = f"({col}) {header.value}"
        header.alignment = Alignment(wrap_text=True,vertical="center")
        sheet.column_dimensions[header.column_letter].width = min(max(len(FORM_IV_COLUMNS[col-1])+2,13),32)
    sheet.freeze_panes = "D11"
    sheet.auto_filter.ref = f"A10:AG{sheet.max_row}"
    for cells in sheet.iter_rows(min_row=11,min_col=10,max_col=27):
        for cell in cells:
            if isinstance(cell.value,(int,float)):
                cell.number_format = '#,##0.00'
    notes = book.create_sheet("Review before use")
    notes.append(("Item","Review or complete"))
    for label,note in (
        ("Source","Punjab Gazette (Extraordinary), 5 November 2026, Form IV, pages 1032–1033"),
        ("Employer details","Complete owner, employer PAN/TAN and establishment registration/LIN."),
        ("Employee and working time","Confirm designation, worked days, and actual reportable overtime. Covered leave and weekly off are excluded from the worked-day estimate."),
        ("Wage rates and DA","Complete wage rates and DA breakdown from source payroll records. Review the treatment of additional earnings within allowances."),
        ("Deductions","Others shows the balance after recorded EPF, ESIC and TDS. Reclassify society, insurance, fines or damage recoveries where applicable and reconcile to total deductions."),
        ("Payment evidence","Enter actual payment dates and employee receipts or bank transaction IDs. Approved payroll alone gives no evidence of disbursement."),
        ("Fine and damage particulars","Complete applicable disciplinary, loss and recovery details, and signature where required."),
    ):
        notes.append((label,note))
    notes.column_dimensions["A"].width=30
    notes.column_dimensions["B"].width=105
    for cells in notes.iter_rows(min_row=2):
        cells[1].alignment=Alignment(wrap_text=True,vertical="top")
        notes.row_dimensions[cells[1].row].height=34
    for cell in notes[1]:
        cell.fill=PatternFill("solid",fgColor="173742")
        cell.font=Font(color="FFFFFF",bold=True)
    book.save(path)
    book.close()

ESI_COLUMNS = ("IP Number (10 Digits)","IP Name (Only alphabets and space)",
               "No of Days for which wages paid/payable during the month","Total Monthly Wages",
               "Reason Code for Zero workings days","Last Working Day")

def esi_grid(rows, month):
    first,last = month_bounds(month)
    result,seen = [],set()
    for row in rows:
        detail = row.get("statutory",{})
        if detail.get("esi_mode") != "Covered":
            continue
        number,name = row.get("esi",""),row["name"].strip()
        if not re.fullmatch(r"[0-9]{10}",number) or number in seen:
            raise ValueError(f"{row['code']}: enter a unique 10-digit insurance number and recalculate.")
        if not re.fullmatch(r"[A-Za-z ]+",name):
            raise ValueError(f"{row['code']}: verify the ESIC name. Use letters and spaces.")
        seen.add(number)
        if detail.get("esi_days_need_review"):
            raise ValueError(f"{row['code']}: enter reviewed whole ESI days and wages in Statutory inputs.")
        days,wages = detail["esi_days"],detail["esi_wages"]
        reason,last_day = detail.get("esi_reason",0),detail.get("esi_last_day","")
        if not 0 <= days <= last.day or (days == 0) != (wages == 0):
            raise ValueError(f"{row['code']}: reconcile paid days and wages.")
        if days and (reason or last_day):
            raise ValueError(f"{row['code']}: enter reason 0 and leave last working day blank for paid days.")
        if not days and not 1 <= reason <= 13:
            raise ValueError(f"{row['code']}: enter the ESIC zero-day reason code.")
        if reason == 4 and first.month not in (4,10):
            raise ValueError(f"{row['code']}: reason 4 applies in April or October.")
        if bool(last_day) != (reason in (2,3,4,5,6,10)):
            raise ValueError(f"{row['code']}: review the last working day required for this reason.")
        last_day = date.fromisoformat(last_day).strftime("%d/%m/%Y") if last_day else ""
        result.append((number,name,str(days),rupees(wages),str(reason),last_day))
    if not result:
        raise ValueError("This payroll snapshot has no covered ESI employees.")
    return result

def write_esi_xls(path, rows):
    """Write a text-only Excel 97-2003 sheet using BIFF8 in an OLE container."""
    def record(kind, data=b""):
        return struct.pack("<HH",kind,len(data))+data
    def bof(kind):
        return record(0x0809,struct.pack("<HHHHII",0x0600,kind,0x0DBB,0x07CC,0x41,6))
    def cell(row,column,value):
        raw = value.encode("utf-16le")
        return record(0x0204,struct.pack("<HHHHB",row,column,1,len(raw)//2,1)+raw)
    def tab(offset):
        return record(0x0085,struct.pack("<IBBBB",offset,0,0,6,0)+b"Sheet1")
    grid = [ESI_COLUMNS,*rows]
    if len(grid)>65536:
        raise ValueError("The ESIC file exceeds the Excel 97-2003 row limit.")
    eof = record(0x000A)
    prefix = bof(5)+record(0x0042,struct.pack("<H",1200))
    prefix += record(0x003D,struct.pack("<9H",0,0,16000,9000,0x38,0,0,1,600))
    font_name = b"Arial"
    prefix += record(0x0031,struct.pack("<5H6B",200,0,0x7fff,400,0,0,0,0,0,len(font_name),0)+font_name)
    prefix += record(0x00E0,struct.pack("<HHHBBBBIIH",0,0,0xfff5,0,0,0,0,0,0,0))
    prefix += record(0x00E0,struct.pack("<HHHBBBBIIH",0,49,0,0,0,0,0,0,0,0))
    prefix += record(0x0293,struct.pack("<HBB",0x8000,0,0xff))
    sheet = bof(0x10)+record(0x0200,struct.pack("<IIHHH",0,len(grid),0,6,0))
    for column,width in enumerate((24,32,62,25,38,23)):
        sheet += record(0x007D,struct.pack("<6H",column,column,width*256,1,0,0))
    sheet += b"".join(cell(r,c,v) for r,line in enumerate(grid) for c,v in enumerate(line) if v)
    sheet += record(0x023E,struct.pack("<HHHIHHI",0x06B6,0,0,0x40,0,0,0))+eof
    stream = prefix+tab(len(prefix)+len(tab(0))+len(eof))+eof+sheet
    size = max(4096,len(stream))
    sectors = (size+511)//512
    fat_count = (sectors+128)//127
    if fat_count>109:
        raise ValueError("The ESIC file exceeds the supported workbook size.")
    free,eoc,fat_marker = 0xffffffff,0xfffffffe,0xfffffffd
    header = bytearray(512)
    header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<HHHHH",header,24,0x3e,3,0xfffe,9,6)
    struct.pack_into("<IIIIIIIII",header,40,0,fat_count,sectors,0,4096,eoc,0,eoc,0)
    struct.pack_into("<109I",header,76,*range(sectors+1,sectors+1+fat_count),*([free]*(109-fat_count)))
    def directory(name,kind,child,start,length):
        entry = bytearray(128)
        label = (name+chr(0)).encode("utf-16le")
        entry[:len(label)] = label
        struct.pack_into("<HBBIII",entry,64,len(label),kind,1,free,free,child)
        struct.pack_into("<IQ",entry,116,start,length)
        return entry
    directories = directory("Root Entry",5,1,eoc,0)+directory("Workbook",2,free,0,size)
    fat = [*range(1,sectors),eoc,eoc]+[fat_marker]*fat_count
    fat.extend([free]*(128*fat_count-len(fat)))
    padding = bytes(1)
    Path(path).write_bytes(header+stream.ljust(512*sectors,padding)+directories.ljust(512,padding)
                           +struct.pack(f"<{len(fat)}I",*fat))

def appointment_letter_text(employee, details, employer, site, wage=None):
    identifier = next((f"{label}: {employee[key]}" for key,label in
                       (("uan","UAN"),("esi","ESI"),("pan","PAN")) if employee.get(key)),
                      "[Insert an applicable employee identification number]")
    employment = {"permanent":"Regular","fixed term":"Fixed Term","contract":"Contractual"}.get(
        employee.get("employment","").strip().lower(),employee.get("employment"))
    basic = f"INR {rupees(wage['basic'])} per month" if wage else "[Enter basic pay and wage period]"
    allowance = f"INR {rupees(wage['allowance'])} per month; [confirm components and accommodation]" if wage else (
        "[Enter applicable allowances and accommodation arrangements, or state not applicable]")
    rows = (
        ("Employee name",employee["name"]),
        ("Father's, husband's or mother's name",details.get("family_name") or "[Enter applicable name]"),
        ("Date of birth",details.get("birth_date") or "[Enter date of birth]"),
        ("Employee identification",identifier),
        ("Establishment and address",f"{site['name']}, {site.get('location') or ''} [confirm full address]"),
        ("Registration number / LIN","[Enter establishment registration number or LIN]"),
        ("Employment type",employment or "[Confirm Regular, Fixed Term or Contractual]"),
        ("Designation",employee.get("designation") or "[Enter designation]"),
        ("Skill category",employee.get("category") or "[Enter skill category]"),
        ("Joining date",employee.get("joined") or "[Enter joining date]"),
        ("Wages, basic pay and DA",f"Basic pay: {basic}; DA: [enter separately or confirm not applicable]; gross wages: [confirm]"),
        ("Other allowances and accommodation",allowance),
        ("EPFO and ESIC applicability","EPFO: [Yes/No and reason if No]. ESIC: [Yes/No and reason if No]."),
        ("Main duties","[Describe responsibilities, department and reporting manager]"),
        ("Maternity benefits","[State applicable maternity benefits or mark not applicable]"),
        ("Other particulars","[Record applicable special terms, policies or benefits]"),
    )
    particulars = "\n".join(f"{index}. {label}: {value}" for index,(label,value) in enumerate(rows,1))
    return f"""Date of issue: {date.today():%d %B %Y}

To: {employee['name']}
Employee code: {employee['code']}
Correspondence address: {details.get('present_address') or details.get('permanent_address') or '[Enter address]'}

Subject: Appointment as {employee.get('designation') or '[Designation]'}

Dear {employee['name']},

On behalf of {employer}, we confirm your appointment on the terms set out below.

EMPLOYMENT PARTICULARS
{particulars}

TERMS OF APPOINTMENT
1. Workplace and schedule: [Enter work location, shift or ordinary hours, rest breaks and weekly rest day]. Overtime will be recorded and compensated in accordance with applicable law.
2. Wage payment: [Confirm payment frequency, mode and applicable pay date]. The employer will make deductions only as permitted by applicable law and provide a wage slip.
3. Leave and benefits: [Confirm leave, holidays and applicable benefits]. Statutory entitlements apply in accordance with the law and applicable eligibility conditions.
4. Probation or fixed term: [State the probation period or fixed-term end date, if applicable, and any written confirmation terms].
5. Conduct and safety: Follow lawful instructions and applicable workplace, safety, confidentiality and grievance procedures.
6. Separation: [State the applicable notice terms]. Separation, final settlement and statutory dues are subject to applicable law and binding service conditions.

For {employer}

Authorised employer representative: _______________________
Name and designation: ___________________________________
Signature and establishment seal: _________________________

EMPLOYEE ACKNOWLEDGEMENT
I acknowledge receipt of this appointment letter and accept the terms stated above.

Employee signature: _____________________  Date: __________
"""


APPOINTMENT_SECTIONS = {"EMPLOYMENT PARTICULARS","TERMS OF APPOINTMENT","EMPLOYEE ACKNOWLEDGEMENT"}
APPOINTMENT_SPACING = {"section":(12,5),"subject":(8,7),"item":(0,3),"field":(0,2),"body":(5,4)}


def appointment_blocks(body):
    # Older issued letters may contain literal separators between numbered particulars.
    body = re.sub(r"\\n(?=\d+\.\s)","\n",body)
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line in APPOINTMENT_SECTIONS:
            yield "section",line,""
            continue
        match = re.match(r"^((?:\d+\.\s+)?[^:]+:)(.*)$",line)
        if match and (line[0].isdigit() or match[1] in (
                "Date of issue:","To:","Employee code:","Correspondence address:","Subject:",
                "Authorised employer representative:","Name and designation:",
                "Signature and establishment seal:","Employee signature:")):
            label,value = match.groups()
            kind = "subject" if label == "Subject:" else "item" if label[0].isdigit() else "field"
            yield kind,label,value
        else:
            yield "body",line,""


def appointment_html(employer, body):
    paragraphs = [
        f"<p style='font-size:11pt; font-weight:bold; margin-top:0pt; margin-bottom:4pt'>{escape(employer)}</p>",
        "<p style='font-size:21pt; font-weight:bold; margin-top:0pt; margin-bottom:14pt'>Appointment Letter</p>",
    ]
    for kind,label,value in appointment_blocks(body):
        label = escape(label)
        if kind != "body":
            label = f"<b>{label}</b>"
        paragraphs.append(f"<p>{label}{escape(value)}</p>")
    return "<html><body style='font-family:Arial; font-size:10pt; color:#222222'>" + "".join(paragraphs) + "</body></html>"


def write_appointment_docx(path, employer, body):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210),Mm(297)
    section.top_margin = section.bottom_margin = Mm(18)
    section.left_margin = section.right_margin = Mm(20)
    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10)
    normal.font.color.rgb = RGBColor.from_string("222222")
    normal.paragraph_format.line_spacing = 1.0
    normal.paragraph_format.widow_control = True

    company = document.add_paragraph()
    company.paragraph_format.space_after = Pt(4)
    company.paragraph_format.keep_with_next = True
    company.add_run(employer).bold = True
    title_style = document.styles["Title"]
    title_style.font.name = "Arial"
    border = title_style.element.find(".//" + qn("w:pBdr"))
    if border is not None:
        border.getparent().remove(border)
    title = document.add_paragraph("Appointment Letter",style="Title")
    title.paragraph_format.space_before = Pt(0)
    title.runs[0].font.name = "Arial"
    title.runs[0].font.size = Pt(21)
    title.runs[0].font.color.rgb = RGBColor(0,0,0)
    title.runs[0].bold = True
    title.paragraph_format.space_after = Pt(14)
    title.paragraph_format.keep_with_next = True

    for kind,label,value in appointment_blocks(body):
        paragraph = document.add_paragraph(style="Heading 1" if kind == "section" else "Normal")
        layout = paragraph.paragraph_format
        before,after = APPOINTMENT_SPACING[kind]
        layout.space_before = Pt(before)
        layout.space_after = Pt(after)
        layout.keep_with_next = kind in ("section","subject") or label in (
            "Authorised employer representative:","Name and designation:")
        if kind in ("section","field","subject"):
            layout.keep_together = True
        run = paragraph.add_run(label)
        if kind != "body":
            run.bold = True
        if kind == "section":
            run.font.name = "Arial"
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor.from_string("222222")
            layout.line_spacing = 1.0
        if value:
            paragraph.add_run(value)
    document.save(path)


def payslip_html(rows, company, site, month, demo, draft=False):
    period = month_bounds(month)[0].strftime("%B %Y")
    slips = []
    for index,row in enumerate(rows):
        earnings = [(label,row[key]) for key,label in EARNINGS]
        deductions = list(zip([label for _,label in DEDUCTIONS]+["Other deductions"],deduction_values(row)))
        deductions = [(label,value) for label,value in deductions if value]
        if not deductions:
            deductions = [("No deductions",0)]
        lines = []
        for line in range(max(len(earnings),len(deductions))):
            cells = []
            for group in (earnings,deductions):
                label,value = group[line] if line < len(group) else ("",None)
                amount = format(money(value),",.2f") if value is not None else ""
                cells.append(f"<td width='33%'>{escape(label)}</td><td width='17%' align='right'>{amount}</td>")
            shade = "#f5faf8" if line % 2 == 0 else "#ffffff"
            lines.append(f"<tr bgcolor='{shade}'>{''.join(cells)}</tr>")
        page_break = "<p style='page-break-before:always; margin:0'></p>" if index else ""
        demo_note = "<p style='color:#526c64;font-size:8pt'>Fictional demo payroll</p>" if demo else ""
        caption = "Draft payslip" if draft else "Payslip"
        draft_note = "<p style='color:#8b3527'><b>Draft for review · Payroll approval pending</b></p>" if draft else ""
        gross,deducted,net = [format(money(row[key]),",.2f") for key in ("gross","deductions","net")]
        statutory = row.get("statutory", {})
        employer_pf = statutory.get("pf_employer", 0) + statutory.get("eps", 0)
        employer_esi = statutory.get("esi_employer", 0)
        employer_lwf = statutory.get("lwf_employer",0)
        employer_section = ""
        if employer_pf or employer_esi or employer_lwf:
            contributions = [f"PF (EPF + EPS) INR {money(employer_pf):,.2f}",
                             f"ESI INR {money(employer_esi):,.2f}"]
            if employer_lwf:
                contributions.append(f"LWF INR {money(employer_lwf):,.2f}")
            employer_section = (
                "<p style='font-size:8pt;color:#415a54;margin-top:12px;margin-bottom:4px'>"
                "<b>Employer-paid contributions</b> &nbsp; " +
                " &nbsp; | &nbsp; ".join(contributions) + "</p>"
            )
        def detail_cell(label,value,width):
            safe = "<br>".join(escape(line) for line in str(value or "—").splitlines())
            return (f"<td width='{width}%'><span style='font-size:8pt;color:#415a54'>{label}</span>"
                    f"<br><b>{safe}</b></td>")
        details = [
            (("Employee code",row["code"],30),("Department",row.get("department"),40),
             ("Paid days",row["paid_days"],30)),
            (("UAN",row.get("uan"),30),("ESI number",row.get("esi"),40),
             ("Bank account",row.get("account"),30)),
        ]
        detail_rows = "".join("<tr bgcolor='#edf7f3'>"+"".join(detail_cell(*cell) for cell in group)+"</tr>"
                              for group in details)
        present = row.get("present_address")
        permanent = row.get("permanent_address")
        addresses = [("Address",present or permanent,100)]
        if present and permanent and present != permanent:
            addresses = [("Present address",present,50),("Permanent address",permanent,50)]
        address_cells = "".join(detail_cell(*cell) for cell in addresses)
        slips.append(f"""
        {page_break}<table width='100%' cellspacing='0' cellpadding='12'>
          <tr bgcolor='#123d3a'><td width='68%'>
            <span style='font-size:16pt;color:#ffffff'><b>{escape(company)}</b></span>
            <br><span style='font-size:9pt;color:#dcf3eb'>{escape(site)}</span></td>
          <td width='32%' align='right'>
            <span style='color:#bcebd9;font-size:13pt'><b>{caption}</b></span>
            <br><span style='color:#ffffff;font-size:9pt'>{period}</span></td></tr>
        </table>{draft_note}
        <p style='font-size:17pt;margin-top:16px;margin-bottom:6px'><b>{escape(row["name"])}</b></p>
        <table width='100%' cellspacing='0' cellpadding='6'>{detail_rows}</table>
        <table width='100%' cellspacing='0' cellpadding='6'><tr bgcolor='#edf7f3'>{address_cells}</tr></table>
        <p style='font-size:8pt;color:#415a54;margin-top:16px;margin-bottom:5px'>Amounts in INR</p>
        <table width='100%' cellspacing='0' cellpadding='7'>
          <tr bgcolor='#d5eee3'><td colspan='2'><b>Earnings</b></td>
          <td colspan='2'><b>Employee deductions</b></td></tr>
          {''.join(lines)}
          <tr bgcolor='#edf7f3'><td><b>Gross pay</b></td><td align='right'><b>{gross}</b></td>
          <td><b>Total deductions</b></td><td align='right'><b>{deducted}</b></td></tr>
        </table>
        <p style='font-size:5pt;margin:0'>&nbsp;</p>
        <table width='100%' cellspacing='0' cellpadding='12'>
          <tr bgcolor='#123d3a'><td><span style='color:#ffffff'><b>Net pay</b></span></td>
          <td align='right'><span style='font-size:17pt;color:#ffffff'><b>{net}</b></span></td></tr>
        </table>{employer_section}{demo_note}""")
    return "<html><body style='font-family:Segoe UI,Arial;font-size:10pt;color:#123d3a'>"+"".join(slips)+"</body></html>"

NOTICE_SOURCES = {
    "EPFO": ("https://www.epfindia.gov.in/site_en/Circulars.php", "epfindia.gov.in"),
    "ESIC": ("https://www.esic.gov.in/circulars", "esic.gov.in"),
    "Ministry of Labour": ("https://labour.gov.in/whats-new", "labour.gov.in"),
    "Punjab Labour": (PBL,"pblabour.gov.in"),
    "Income Tax": ("https://www.incometax.gov.in/iec/foportal/latest-news", "incometax.gov.in"),
}

class NoticeParser(HTMLParser):
    def __init__(self, page, domain):
        super().__init__(convert_charrefs=True)
        self.page, self.domain = page, domain
        self.active = None
        self.title = []
        self.results = {}

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            url = urljoin(self.page,dict(attrs).get("href",""))
            host = urlparse(url).hostname or ""
            self.active = url if url.startswith("https://") and (
                host==self.domain or host.endswith("."+self.domain)) else None
            self.title = []

    def handle_data(self, data):
        if self.active:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.active:
            label = " ".join(" ".join(self.title).split())
            if len(label) >= 15 and (".pdf" in self.active.lower() or re.search(
                r"notification|circular|order|amendment|scheme|draft|advisory",label,re.I)):
                self.results[self.active] = label
            self.active = None

class NoticeTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skipped = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","nav","header","footer","aside"):
            self.skipped.append(tag)
        elif not self.skipped and tag in ("article","section","p","li","div","h1","h2","h3","br","tr"):
            self.parts.append("\\n")

    def handle_endtag(self, tag):
        if self.skipped and self.skipped[-1] == tag:
            self.skipped.pop()
        elif not self.skipped and tag in ("p","li","div","tr"):
            self.parts.append("\\n")

    def handle_data(self, data):
        if not self.skipped:
            self.parts.append(data)

def notice_key_passages(text, title):
    terms = set(re.findall(r"[a-z]{5,}",title.lower()))
    markers = re.compile(r"shall|must|effective|applicab|deadline|due date|require|amend|extend|exempt",re.I)
    candidates = []
    for paragraph in text.split("\\n"):
        for passage in re.split(r"(?<=[.!?।])\\s+"," ".join(paragraph.split())):
            if not 12 <= len(passage.split()) <= 95 or passage in candidates:
                continue
            candidates.append(passage)
    ranked = []
    for index,passage in enumerate(candidates):
        overlap = terms & set(re.findall(r"[a-z]{5,}",passage.lower()))
        score = len(overlap)*2 + bool(markers.search(passage))
        if score:
            ranked.append((score,index))
    if not ranked:
        raise ValueError("The notice did not contain enough readable text to summarize.")
    return [candidates[i] for i in sorted(i for _,i in sorted(ranked,key=lambda pair:(-pair[0],pair[1]))[:4])]

def fetch_notice_passages(url, authority, title):
    domain = NOTICE_SOURCES.get(authority,("", ""))[1]
    def allowed(value):
        parsed = urlparse(value)
        host = parsed.hostname or ""
        return bool(domain and parsed.scheme == "https" and
                    (host == domain or host.endswith("."+domain)))
    class OfficialRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed(newurl):
                raise ValueError("The official source redirects to another website.")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    if not allowed(url):
        raise ValueError("The source is outside the official notice domain.")
    request = Request(url,headers={"User-Agent":"WorkforceOne/1.0"})
    limit = 8_000_000
    with build_opener(OfficialRedirect()).open(request,timeout=8) as response:
        data = response.read(limit+1)
        charset = response.headers.get_content_charset() or "utf-8"
        kind = response.headers.get_content_type()
    if len(data)>limit:
        raise ValueError("The source document exceeds the automatic summary size limit.")
    if data.startswith(b"%PDF-"):
        from io import BytesIO
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data))
        source = "\\n\\n".join(" ".join((page.extract_text() or "").split()) for page in reader.pages[:30])
    elif kind == "text/html":
        parser = NoticeTextParser()
        parser.feed(data.decode(charset,errors="replace"))
        source = "".join(parser.parts)
    elif kind == "text/plain":
        source = data.decode(charset,errors="replace")
    else:
        raise ValueError("This source format has no readable text extractor.")
    return notice_key_passages(source,title)


def refresh_notices(store):
    messages = []
    for authority, (page, domain) in NOTICE_SOURCES.items():
        try:
            request = Request(page,headers={"User-Agent":"WorkforceOne/1.0"})
            with urlopen(request, timeout=8) as response:
                parser = NoticeParser(response.geturl(),domain)
                parser.feed(response.read(2_000_000).decode(response.headers.get_content_charset() or "utf-8",
                                                             errors="replace"))
            if not parser.results:
                raise ValueError("No usable notice entries found on the source page")
            with store.tx() as db:
                db.executemany("INSERT OR IGNORE INTO notices(url,authority,title) VALUES (?,?,?)",
                               [(url,authority,title) for url,title in parser.results.items()])
            store.set_setting("fetch:"+authority,now())
            messages.append(f"{authority}: {len(parser.results)} links")
        except Exception as exc:
            messages.append(f"{authority}: {exc}")
    return "\n".join(messages)


def monthly_punch_rows(grid, month):
    first, last = month_bounds(month)
    records, errors = [], []
    device = ""
    days = []
    clocks_in = {}
    for number, row in enumerate(grid, 1):
        if not row:
            continue
        label = row[0].strip().casefold()
        if label == "empcode":
            device = row[2]
            days = []
            clocks_in = {}
        elif device and len(row) > 2 and row[1:3] == ["1","2"]:
            days = [(i,int(value)) for i,value in enumerate(row) if 0 < i and value.isdigit()]
        elif device and days and label in ("in","out"):
            for column, day in days:
                value = row[column] if column < len(row) else ""
                if not value or value == "--:--":
                    continue
                try:
                    workday = first.replace(day=day)
                    clock = time.fromisoformat(value)
                    if label == "in":
                        clocks_in[day] = clock
                    elif day in clocks_in and clock < clocks_in[day]:
                        workday += timedelta(days=1)
                    records.append((device,datetime.combine(workday,clock).isoformat(timespec="seconds")))
                except ValueError as exc:
                    errors.append((number,f"Day {day}: {exc}"))
    return records, errors

def bank_template(template, destination, rows, month):
    from copy import copy
    from openpyxl import load_workbook
    book = load_workbook(template)
    sheet = book.worksheets[0]
    expected = ["S.NO","NAME","BANK NAME","ACCOUNT NO.","IFSC CODE","BRANCH","AMOUNT"]
    if [str(sheet.cell(2,i).value or "").strip().upper() for i in range(1,8)] != expected:
        raise ValueError("The supplied workbook does not match the original bank columns.")
    sheet["A1"] = f"Salary transfer schedule — {month}"
    for index, row in enumerate(rows,3):
        values = (index-2,row["name"]," ",row["account"],row["ifsc"]," ",money(row["amount"]))
        for column,value in enumerate(values,1):
            cell = sheet.cell(index,column)
            if index > 3:
                cell._style = copy(sheet.cell(3,column)._style)
            cell.value = value
            if column in (2,3,4,5,6):
                cell.data_type = "s"
        sheet.cell(index,4).number_format = "@"
    for index in range(3+len(rows),sheet.max_row+1):
        for column in range(1,8):
            sheet.cell(index,column).value = None
    total_row = 3 + len(rows)
    sheet.cell(total_row,6,"Total")
    sheet.cell(total_row,7,sum((money(row["amount"]) for row in rows),Decimal(0)))
    sheet.print_area = f"A1:G{total_row}"
    book.save(destination)
    book.close()

def launch():
    try:
        from PySide6 import QtCore, QtGui, QtWidgets, QtPrintSupport
        Signal = QtCore.Signal
    except ImportError:
        try:
            from PyQt6 import QtCore, QtGui, QtWidgets, QtPrintSupport
        except ImportError:
            bootstrap()
            return
        Signal = QtCore.pyqtSignal

    W = QtWidgets
    app = W.QApplication(sys.argv[:1])
    app.setApplicationName(APP)
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget { background: #faf7ef; color: #272522; font-family: 'Segoe UI'; font-size: 14px; }
        QMainWindow { background: #faf7ef; }
        QFrame#sidebar { background: #282622; min-width: 192px; max-width: 192px; }
        QFrame#sidebar QLabel { background: transparent; color: #f9eed5; font-size: 19px; font-weight: 700; }
        QPushButton[nav="true"] { text-align: left; background: #282622; color: #fff7e5; border: 0;
          padding: 11px 14px; margin: 1px 0; border-radius: 6px; }
        QPushButton[nav="true"]:checked, QPushButton[nav="true"]:hover { background: #504633; }
        QLabel#heading { font-size: 29px; font-weight: 700; color: #282622; }
        QLabel#subtitle { color: #645c50; padding-bottom: 7px; }
        QLabel#context { color: #615641; font-weight: 600; }
        QPushButton { background: #ede2c7; border: 1px solid #d8c6a0; border-radius: 6px; padding: 7px 12px; }
        QPushButton:hover { background: #e6d4aa; }
        QPushButton:disabled { color: #8a8276; background: #f1ece1; }
        QLineEdit, QComboBox, QPlainTextEdit, QTextBrowser { background: #fffdf8; padding: 5px;
            border: 1px solid #d8cfbf; border-radius: 5px; }
        QTableWidget { background: #fffdf8; alternate-background-color: #f7f1e3;
            border: 1px solid #d8cfbf; gridline-color: #ede5d5; selection-background-color: #806633;
            selection-color: white; }
        QHeaderView::section { background: #38332b; color: #fff7e5; padding: 7px; border: 0;
            border-right: 1px solid #5e5140; font-weight: 600; }
        QToolBar { spacing: 8px; }
    """)
    store = Store(HOME / "workforce.sqlite3")
    password_mode = W.QLineEdit.EchoMode.Password

    def ask_form(parent,title,fields,summary=""):
        dialog = W.QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.resize(560,420)
        outer = W.QVBoxLayout(dialog)
        if summary:
            explanation = W.QLabel(summary)
            explanation.setWordWrap(True)
            outer.addWidget(explanation)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        holder = W.QWidget()
        form = W.QFormLayout(holder)
        controls = {}
        for key,label,value in fields:
            if isinstance(value,(tuple,list)):
                control = W.QComboBox()
                control.addItems(value)
            elif key in ("body","reason","present_address","permanent_address"):
                control = W.QPlainTextEdit(value)
                control.setMinimumHeight(220 if key=="body" and title.startswith("Appointment letter") else 85)
            else:
                control = W.QLineEdit(value)
                if key in ("password","aadhaar"):
                    control.setEchoMode(password_mode)
            form.addRow(label,control)
            controls[key] = control
        scroll.setWidget(holder)
        outer.addWidget(scroll)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        outer.addWidget(buttons)
        if not dialog.exec():
            return None
        return {key: (control.currentText() if isinstance(control,W.QComboBox) else
                      control.toPlainText() if isinstance(control,W.QPlainTextEdit) else control.text())
                for key,control in controls.items()}

    if not store.query("SELECT name FROM users LIMIT 1"):
        while True:
            setup = ask_form(None, "Create the administrator", [
                ("name","Administrator username","admin"),("password","Password (minimum 10 characters)","")])
            if setup is None:
                return
            try:
                store.add_user(setup["name"],"Admin",setup["password"])
                break
            except ValueError as exc:
                W.QMessageBox.warning(None,APP,str(exc))
    def sign_in():
        dialog = W.QDialog()
        dialog.setWindowTitle("Sign in to Workforce One")
        dialog.setObjectName("signIn")
        dialog.setWindowFlag(QtCore.Qt.WindowType.WindowMaximizeButtonHint,True)
        dialog.setMinimumSize(720,460)
        dialog.resize(1080,680)
        dialog.setStyleSheet("""
            QDialog#signIn, QWidget#signInBody { background: #faf7ef; }
            QFrame#signInHeader { background: #203c35; }
            QFrame#signInHeader QLabel { background: transparent; color: #fffdf6; }
            QLabel#signInBrand { font-size: 43px; font-weight: 700; }
            QLabel#signInCaption { color: #dbe7de; font-size: 17px; }
            QWidget#signInBody QLabel { font-weight: 600; }
            QWidget#signInBody QLabel#signInTitle { color: #203c35; font-size: 32px; font-weight: 700; }
            QWidget#signInBody QLineEdit {
                background: #fffdf8; color: #272522; padding: 11px 12px;
                border: 1px solid #beb7ab; border-radius: 6px;
            }
            QWidget#signInBody QLineEdit:focus { border: 2px solid #386858; padding: 10px 11px; }
            QPushButton#signInReveal {
                background: transparent; color: #275343; border: 1px solid transparent;
                border-radius: 4px; padding: 2px 5px; font-size: 13px; font-weight: 600;
            }
            QPushButton#signInReveal:hover { background: #e3ebe1; }
            QPushButton#signInReveal:focus { border-color: #386858; }
            QWidget#signInBody QLabel#signInError { color: #922c26; font-weight: 500; }
            QPushButton#signInSubmit {
                background: #275343; color: white; border: 1px solid #275343;
                border-radius: 6px; font-weight: 700; padding: 9px 20px;
            }
            QPushButton#signInSubmit:hover { background: #346957; }
            QPushButton#signInSubmit:focus, QPushButton#signInCancel:focus {
                border: 2px solid #8a6b35; padding: 8px 19px;
            }
            QPushButton#signInCancel {
                background: transparent; color: #423e36; border: 1px solid #c8bead;
                border-radius: 6px; padding: 9px 20px;
            }
            QPushButton#signInCancel:hover { background: #eee7d8; }
        """)
        outer = W.QHBoxLayout(dialog)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)

        header = W.QFrame(objectName="signInHeader")
        heading = W.QVBoxLayout(header)
        heading.setContentsMargins(44,36,36,36)
        heading.setSpacing(14)
        heading.addStretch()
        brand = W.QLabel(APP,objectName="signInBrand")
        brand.setWordWrap(True)
        heading.addWidget(brand)
        caption = W.QLabel("Attendance, payroll and labour compliance",objectName="signInCaption")
        caption.setWordWrap(True)
        heading.addWidget(caption)
        heading.addStretch()
        outer.addWidget(header,4)

        main = W.QWidget()
        main_layout = W.QVBoxLayout(main)
        main_layout.setContentsMargins(32,28,32,28)
        body = W.QWidget(objectName="signInBody")
        body.setMaximumWidth(440)
        body.setSizePolicy(W.QSizePolicy.Policy.Expanding,W.QSizePolicy.Policy.Preferred)
        form = W.QVBoxLayout(body)
        form.setContentsMargins(0,0,0,0)
        form.setSpacing(8)
        form.addWidget(W.QLabel("Sign in",objectName="signInTitle"))
        form.addSpacing(14)
        username = W.QLineEdit("admin")
        password = W.QLineEdit()
        password.setEchoMode(password_mode)
        username_label = W.QLabel("&Username")
        username_label.setBuddy(username)
        form.addWidget(username_label)
        form.addWidget(username)
        form.addSpacing(8)

        password_label = W.QLabel("&Password")
        password_label.setBuddy(password)
        reveal = W.QPushButton("Show password",objectName="signInReveal")
        reveal.setAutoDefault(False)
        reveal.setCheckable(True)

        def show_password(shown):
            password.setEchoMode(W.QLineEdit.EchoMode.Normal if shown else password_mode)
            reveal.setText("Hide password" if shown else "Show password")

        reveal.toggled.connect(show_password)
        password_heading = W.QHBoxLayout()
        password_heading.addWidget(password_label,1)
        password_heading.addWidget(reveal)
        form.addLayout(password_heading)
        form.addWidget(password)
        dialog.setTabOrder(password,reveal)
        form.addSpacing(5)
        error = W.QLabel(objectName="signInError")
        error.setWordWrap(True)
        error.hide()
        form.addWidget(error)
        form.addSpacing(10)

        actions = W.QHBoxLayout()
        actions.setSpacing(10)
        cancel = W.QPushButton("Cancel",objectName="signInCancel")
        cancel.setAutoDefault(False)
        submit = W.QPushButton("Sign in",objectName="signInSubmit")
        submit.setDefault(True)
        actions.addWidget(cancel)
        actions.addWidget(submit,1)
        form.addLayout(actions)
        main_layout.addStretch()
        form_row = W.QHBoxLayout()
        form_row.setContentsMargins(0,0,0,0)
        form_row.addStretch(1)
        form_row.addWidget(body,4)
        form_row.addStretch(1)
        main_layout.addLayout(form_row)
        main_layout.addStretch()
        outer.addWidget(main,6)
        cancel.clicked.connect(dialog.reject)

        def authenticate():
            name = username.text().strip()
            secret = password.text()
            if name and secret and store.login(name,secret):
                dialog.accept()
                return
            if name and secret:
                error.setText("Username or password is incorrect.")
                password.clear()
            else:
                error.setText("Enter your username and password.")
            error.show()
            (password if name else username).setFocus()

        submit.clicked.connect(authenticate)
        password.setFocus()
        dialog.showMaximized()
        return bool(dialog.exec())

    if not sign_in():
        return
    if store.role == "Admin":
        store.seed_demo()

    class Worker(QtCore.QObject):
        done = Signal(str)
        def run(self):
            self.done.emit(refresh_notices(store))

    class NoticeSummaryWorker(QtCore.QObject):
        done = Signal(object)

        def __init__(self,row):
            super().__init__()
            self.row = row

        def run(self):
            try:
                row = self.row
                passages = fetch_notice_passages(row["url"],row["authority"],row["title"])
                store.set_setting("notice-summary:"+row["url"],passages)
                self.done.emit((row,passages,""))
            except ImportError:
                self.done.emit((self.row,[],"The optional pypdf reader is required for this PDF."))
            except Exception as exc:
                self.done.emit((self.row,[],str(exc)))

    class Main(W.QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(APP + " | Attendance, Payroll & Labour Compliance")
            self.resize(1320,830)
            self.page = "Dashboard"
            self.active_thread = None
            self.current_rows = []
            container = W.QWidget()
            self.setCentralWidget(container)
            shell = W.QHBoxLayout(container)
            shell.setContentsMargins(0,0,0,0)
            sidebar = W.QFrame(objectName="sidebar")
            nav = W.QVBoxLayout(sidebar)
            nav.setContentsMargins(13,25,13,16)
            nav.addWidget(W.QLabel(APP))
            nav.addSpacing(17)
            self.nav = {}
            for page in ("Dashboard","Employees","Attendance","Payroll","Compliance","Reports","Updates","Settings"):
                button = W.QPushButton(page)
                button.setProperty("nav",True)
                button.setCheckable(True)
                button.clicked.connect(lambda checked=False, name=page: self.show_page(name))
                self.nav[page] = button
                nav.addWidget(button)
            nav.addStretch()
            shell.addWidget(sidebar)
            workspace = W.QWidget()
            self.layout = W.QVBoxLayout(workspace)
            self.layout.setContentsMargins(22,16,22,18)
            shell.addWidget(workspace,1)
            context = W.QHBoxLayout()
            self.company = W.QComboBox()
            self.site = W.QComboBox()
            self.period = W.QLineEdit("2026-11")
            self.period.setMaximumWidth(100)
            for label,control in (("Company",self.company),("Establishment",self.site),("Payroll month",self.period)):
                context.addWidget(W.QLabel(label,objectName="context"))
                context.addWidget(control, int(control is not self.period))
            context.addWidget(W.QLabel(store.user + " · " + store.role,objectName="context"))
            self.layout.addLayout(context)
            self.heading = W.QLabel(objectName="heading")
            self.detail = W.QLabel(objectName="subtitle")
            self.detail.setWordWrap(True)
            self.layout.addWidget(self.heading)
            self.layout.addWidget(self.detail)
            self.actions = W.QGridLayout()
            for column in range(5):
                self.actions.setColumnStretch(column,1)
            self.layout.addLayout(self.actions)
            self.search = W.QLineEdit()
            self.search.setPlaceholderText("Search the table")
            self.search.textChanged.connect(self.filter_rows)
            self.layout.addWidget(self.search)
            self.table = W.QTableWidget()
            self.table.cellDoubleClicked.connect(self.open_notice_row)
            self.table.setAlternatingRowColors(True)
            self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
            self.table.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows)
            self.table.setSelectionMode(W.QAbstractItemView.SelectionMode.SingleSelection)
            self.table.verticalHeader().setVisible(False)
            self.layout.addWidget(self.table,1)
            self.dashboard = W.QScrollArea()
            self.dashboard.setWidgetResizable(True)
            self.dashboard.setFrameShape(W.QFrame.Shape.NoFrame)
            self.layout.addWidget(self.dashboard,1)
            self.company.currentIndexChanged.connect(self.load_sites)
            self.site.currentIndexChanged.connect(self.reload)
            self.period.editingFinished.connect(self.reload)
            self.load_companies()

        def load_companies(self):
            current = self.company.currentData()
            self.company.blockSignals(True)
            self.company.clear()
            for row in store.query("""SELECT c.* FROM companies c LEFT JOIN settings a
                                      ON a.key='archived-company:'||c.id
                                      WHERE a.key IS NULL ORDER BY c.demo DESC,c.name"""):
                self.company.addItem(row["name"],row["id"])
            index = self.company.findData(current)
            if index >= 0:
                self.company.setCurrentIndex(index)
            self.company.blockSignals(False)
            self.load_sites()

        def load_sites(self):
            current = self.site.currentData()
            self.site.blockSignals(True)
            self.site.clear()
            for row in store.query("SELECT id,name FROM sites WHERE company=? ORDER BY name",(self.company.currentData(),)):
                self.site.addItem(row["name"],row["id"])
            index = self.site.findData(current)
            if index >= 0:
                self.site.setCurrentIndex(index)
            self.site.blockSignals(False)
            self.reload()

        def guarded(self, action):
            try:
                action()
            except (ValueError, ArithmeticError, OSError, sqlite3.Error, ImportError, KeyError, IndexError) as exc:
                W.QMessageBox.warning(self,APP,str(exc))

        def button(self,text,fn,*roles):
            button = W.QPushButton(text)
            if roles:
                button.setEnabled(store.role in roles)
            button.clicked.connect(lambda checked=False: self.guarded(fn))
            row, column = divmod(self.actions.count(),5)
            self.actions.addWidget(button,row,column)
            return button

        def table_data(self, columns, rows, payloads=None):
            rows = list(rows)
            self.current_rows = rows if payloads is None else list(payloads)
            self.table.clear()
            self.table.setColumnCount(len(columns))
            self.table.setRowCount(len(rows))
            self.table.setHorizontalHeaderLabels(columns)
            for i,row in enumerate(rows):
                for j,value in enumerate(row):
                    item = W.QTableWidgetItem(str(value if value is not None else ""))
                    self.table.setItem(i,j,item)
            self.table.resizeColumnsToContents()
            for column in range(len(columns)):
                self.table.setColumnWidth(column,min(385,self.table.columnWidth(column)))
            self.table.horizontalHeader().setStretchLastSection(True)
            self.filter_rows(self.search.text())

        def filter_rows(self, text):
            needle = text.casefold()
            for row in range(self.table.rowCount()):
                self.table.setRowHidden(row,not any(needle in self.table.item(row,col).text().casefold()
                                                   for col in range(self.table.columnCount())))

        def selected(self):
            index = self.table.currentRow()
            if index < 0:
                raise ValueError("Select a row first.")
            return self.current_rows[index]

        def scope(self):
            site = self.site.currentData()
            if site is None:
                raise ValueError("Create or select an establishment in Settings.")
            month = self.period.text().strip()
            month_bounds(month)
            return site,month

        def get_run(self, required=True):
            site,month = self.scope()
            rows = store.query("SELECT * FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",(site,month))
            if not rows:
                if required:
                    raise ValueError("Calculate payroll for the selected month first.")
                return None
            run = rows[0]
            run["data"] = json.loads(run["snapshot"])
            run["data"]["blockers"] = [message for message in run["data"]["blockers"]
                                       if message != LEGACY_LIVE_APPROVAL]
            if run["state"] in ("Draft","HR Reviewed") and not run["data"].get("payroll_rules"):
                run["data"]["blockers"].append(STALE_PAYROLL)
            return run

        def current_payroll(self):
            site,month = self.scope()
            run = self.get_run(required=False)
            if run is None or (run["state"] == "Draft" and STALE_PAYROLL in run["data"]["blockers"]):
                store.calculate(site,month)
                run = self.get_run()
            return run

        def show_page(self,page):
            self.page = page
            self.search.clear()
            self.reload()

        def reload(self):
            self.guarded(self.draw)

        def draw(self):
            while self.actions.count():
                item = self.actions.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            dashboard = self.page == "Dashboard"
            self.dashboard.setVisible(dashboard)
            self.table.setVisible(not dashboard)
            self.search.setVisible(not dashboard)
            self.table_data(["Activity"],[])
            self.heading.setText("Legal Coverage Register" if self.page=="Compliance" else self.page)
            self.detail.clear()
            for page,button in self.nav.items():
                button.setChecked(page==self.page)
            getattr(self,"page_"+self.page.lower())()

        def save_path(self, name, file_filter="Excel workbook (*.xlsx)"):
            path,_ = W.QFileDialog.getSaveFileName(self,"Save output",name,file_filter)
            return path

        def open_path(self, file_filter):
            path,_ = W.QFileDialog.getOpenFileName(self,"Select a file","",file_filter)
            return path

        def confirm(self,title,message):
            return W.QMessageBox.question(self,title,message) == W.QMessageBox.StandardButton.Yes

        def page_dashboard(self):
            old = self.dashboard.takeWidget()
            if old:
                old.deleteLater()
            content = W.QWidget()
            content.setObjectName("dashboardContent")
            content.setStyleSheet("""
                QWidget#dashboardContent { background:#f7f4ed; }
                QFrame#dashboardPanel { background:#fffdfa; border:1px solid #e2d9c9; border-radius:12px; }
                QFrame#dashboardBanner { background:#123d3a; border-radius:12px; }
                QFrame#dashboardBanner QLabel { background:transparent; color:#fffaf0; }
                QLabel#dashboardValue { background:transparent; color:#123d3a; font-size:23px; font-weight:700; }
                QLabel#dashboardTitle { background:transparent; color:#123d3a; font-size:15px; font-weight:700; }
                QLabel#dashboardMeta { background:transparent; color:#526c64; }
                QLabel { background:transparent; }
            """)
            layout = W.QVBoxLayout(content)
            layout.setContentsMargins(4,4,8,10)
            layout.setSpacing(14)
            self.dashboard.setWidget(content)
            self.detail.setText("Attendance, payroll and labour compliance")
            self.button("Employees",lambda:self.show_page("Employees"))
            self.button("Attendance",lambda:self.show_page("Attendance"))
            self.button("Payroll",lambda:self.show_page("Payroll"))
            self.button("Reports",lambda:self.show_page("Reports"))
            self.button("Compliance",lambda:self.show_page("Compliance"))
            self.button("Settings",lambda:self.show_page("Settings"))

            def panel(title="",banner=False):
                frame = W.QFrame()
                frame.setObjectName("dashboardBanner" if banner else "dashboardPanel")
                box = W.QVBoxLayout(frame)
                box.setContentsMargins(17,14,17,14)
                box.setSpacing(7)
                if title:
                    label = W.QLabel(title)
                    label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
                    label.setObjectName("dashboardTitle")
                    label.setWordWrap(True)
                    box.addWidget(label)
                return frame,box

            def line(box,text,kind="dashboardMeta"):
                label = W.QLabel(text)
                label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
                label.setObjectName(kind)
                label.setWordWrap(True)
                box.addWidget(label)

            def shortcut(box,label,page):
                button = W.QPushButton(label)
                button.clicked.connect(lambda checked=False:self.show_page(page))
                box.addWidget(button,alignment=QtCore.Qt.AlignmentFlag.AlignLeft)

            banner,hero = panel(banner=True)
            layout.addWidget(banner)
            if self.site.currentData() is None:
                line(hero,"Set up your first establishment","dashboardTitle")
                line(hero,"Add an establishment in Settings to begin tracking attendance and payroll.")
                shortcut(hero,"Open settings","Settings")
                layout.addStretch()
                return
            site,month = self.scope()
            first,last = month_bounds(month)
            profile = store.query("SELECT c.demo FROM companies c JOIN sites s ON s.company=c.id WHERE s.id=?",(site,))[0]
            line(hero,self.site.currentText(),"dashboardTitle")
            line(hero,f"{self.company.currentText()}  ·  {first:%B %Y}" + ("  ·  Demo data" if profile["demo"] else ""))
            if profile["demo"]:
                self.button("Demo biometric CSV",self.demo_csv)

            headcount = store.query("""SELECT COUNT(*) AS n FROM employees WHERE site=? AND joined<=?
                                     AND (exited IS NULL OR exited='' OR exited>=?)""",
                                    (site,last.isoformat(),first.isoformat()))[0]["n"]
            runs = store.query("SELECT month,state,snapshot FROM runs WHERE site=? ORDER BY month DESC,revision DESC",
                               (site,))
            latest = {}
            for run in runs:
                latest.setdefault(run["month"],run)
            run = latest.get(month)
            snapshot = json.loads(run["snapshot"]) if run else {}
            rows = snapshot.get("rows",[])
            net = sum(row["net"] for row in rows)
            gross = sum(row["gross"] for row in rows)
            deductions = sum(row["deductions"] for row in rows)
            attendance,unmatched = store.attendance(site,month)
            missing = sum(row["status"]=="Missed punch" for row in attendance)
            punches = sum(bool(row["punches"]) for row in attendance)

            cards = W.QGridLayout()
            cards.setSpacing(12)
            metrics = (
                ("Employees",str(headcount),"On roster during this month"),
                ("Payroll status",run["state"] if run else "Not started",f"{len(rows)} employee payroll records"),
                ("Net pay",f"₹{money(net):,.2f}" if run else "—","Selected payroll run"),
                ("Missed punches",str(missing),"Employee days flagged for review"),
            )
            for index,(title,value,description) in enumerate(metrics):
                frame,box = panel(title)
                line(box,value,"dashboardValue")
                line(box,description)
                cards.addWidget(frame,index//2,index%2)
                cards.setColumnStretch(index%2,1)
            layout.addLayout(cards)

            breakdown,box = panel("Payroll breakdown")
            if run:
                for title,value in (("Gross wages",gross),("Employee deductions",deductions),("Net pay",net)):
                    line(box,f"{title}  ·  ₹{money(value):,.2f}")
            else:
                line(box,"Calculate a payroll run to see gross wages, deductions and net pay.")
            shortcut(box,"Open payroll","Payroll")

            checks,check_box = panel("Attendance and payroll checks")
            line(check_box,f"Employee days with punches: {punches}")
            line(check_box,f"Unmatched punches: {len(unmatched)}")
            if run:
                line(check_box,f"Payroll blockers: {len(snapshot.get('blockers',[]))}  ·  Warnings: {len(snapshot.get('warnings',[]))}")
            if not punches:
                line(check_box,"Import biometric punches or record attendance for this month.")
            shortcut(check_box,"Review attendance","Attendance")
            panels = W.QGridLayout()
            panels.setSpacing(12)
            panels.addWidget(breakdown,0,0)
            panels.addWidget(checks,0,1)
            panels.setColumnStretch(0,1)
            panels.setColumnStretch(1,1)
            layout.addLayout(panels)

            recent,history = panel("Recent payroll runs")
            for record in list(latest.values())[:5]:
                date_label = month_bounds(record["month"])[0].strftime("%B %Y")
                net_total = sum(row["net"] for row in json.loads(record["snapshot"])["rows"])
                line(history,f"{date_label}  ·  {record['state']}  ·  Net pay ₹{money(net_total):,.2f}")
            if not latest:
                line(history,"Payroll runs will appear here once calculated.")
            layout.addWidget(recent)
            layout.addStretch()

        def demo_csv(self):
            path = self.save_path("Demo_Punches.csv","CSV (*.csv)")
            if path:
                write_grid(path,"Demo",("Device ID","Timestamp"),
                           [("101","2026-12-01 09:00:00"),("101","2026-12-01 17:00:00"),
                            ("103","2026-12-01 22:00:00"),("103","2026-12-02 06:00:00")])

        def page_employees(self):
            self.detail.setText("Employee master, effective-dated salaries and issued letters.")
            site,_ = self.scope()
            employees = store.query("SELECT * FROM employees WHERE site=? ORDER BY code",(site,))
            self.table_data(("Code","Name","Designation","Department","Cost centre","Joined","Device","Bank account"),
                            [(r["code"],r["name"],r["designation"],r["department"],r["centre"],r["joined"],r["device"],
                              "••••"+r["account"][-4:] if r["account"] else "") for r in employees],employees)
            self.button("Add employee",lambda:self.employee_form(None),"Admin","HR")
            self.button("Edit",lambda:self.employee_form(self.selected()),"Admin","HR")
            self.button("Statutory details",self.employee_statutory_form,"Admin","HR")
            self.button("Salary version",self.edit_salary,"Admin","HR")
            self.button("Template",self.employee_template,"Admin","HR")
            self.button("Import",self.employee_import,"Admin","HR")
            self.button("Issue letter",self.issue_letter,"Admin","HR")
            self.button("Letter history",self.letter_history,"Admin","HR")

        def employee_form(self, employee):
            site,_ = self.scope()
            defaults = employee or {"joined":date.today().isoformat(),"shift_start":"09:00","shift_end":"17:00"}
            info = ask_form(self,"Employee details",[(key,label,defaults.get(key,"")) for key,label in EMPLOYEE_FIELDS])
            if info:
                store.save_employee(site,info,employee["id"] if employee else None)
                self.reload()

        def employee_statutory_form(self):
            store.require("Admin","HR")
            employee = self.selected()
            details = store.setting(f"employee-statutory:{employee['id']}",{})
            last4 = details.get("aadhaar_last4")
            label = f"Aadhaar (saved ending {last4}; blank keeps it)" if last4 else "Aadhaar (12 digits)"
            fields = [("aadhaar",label,"")]
            if last4:
                fields.append(("remove_aadhaar","Clear saved Aadhaar",("No","Yes")))
            fields.extend((key,label,details.get(key,"")) for key,label in STATUTORY_EMPLOYEE_FIELDS)
            info = ask_form(self,f"Statutory details - {employee['name']}",fields)
            if info:
                info.setdefault("remove_aadhaar","No")
                store.save_employee_statutory(employee["id"],info)
                self.statusBar().showMessage("Employee statutory details saved",5000)

        def edit_salary(self):
            employee = self.selected()
            _,month = self.scope()
            _,last = month_bounds(month)
            version = store.salary_at(employee["id"], last.isoformat())
            info = ask_form(self,"Effective-dated salary",[
                ("date","Effective date",version["effective"] if version else employee["joined"]),
                ("basic","Monthly basic (₹)",rupees(version["basic"]) if version else "0"),
                ("allowance","Monthly allowance (₹)",rupees(version["allowance"]) if version else "0")])
            if info:
                store.set_salary(employee["id"],info["date"],info["basic"],info["allowance"])
                self.reload()
                self.statusBar().showMessage("Salary version saved",5000)

        def employee_template(self):
            path = self.save_path("Employee_Import.xlsx")
            if path:
                columns = (*(label for _,label in EMPLOYEE_FIELDS),*SALARY_IMPORT_COLUMNS,
                           *(label for _,label in STATUTORY_EMPLOYEE_FIELDS),"Aadhaar masked",LWF_IMPORT_COLUMN)
                write_grid(path,"Employees",columns,[])

        def employee_import(self):
            site,month = self.scope()
            path = self.open_path("Spreadsheet (*.xlsx *.csv)")
            if not path:
                return
            grid = read_grid(path)
            if not grid or grid[0][:len(EMPLOYEE_FIELDS)] != [label for _,label in EMPLOYEE_FIELDS]:
                raise ValueError("Use the employee import template with the original column order.")
            offset = len(EMPLOYEE_FIELDS)
            salary_headers = grid[0][offset:]
            has_salary = tuple(salary_headers[:3]) == SALARY_IMPORT_COLUMNS
            if not has_salary and any(label in SALARY_IMPORT_COLUMNS for label in salary_headers):
                raise ValueError("Use the three salary columns from the employee import template in order.")
            fields = {label:key for key,label in STATUTORY_EMPLOYEE_FIELDS}
            fields["Aadhaar masked"] = "aadhaar_masked"
            statutory_columns = [(index,fields[label]) for index,label in enumerate(grid[0])
                                 if index >= offset and label in fields]
            if len({key for _,key in statutory_columns}) != len(statutory_columns):
                raise ValueError("Remove duplicate statutory columns from the employee import.")
            lwf_columns = [index for index,label in enumerate(grid[0]) if label == LWF_IMPORT_COLUMN]
            if len(lwf_columns) > 1:
                raise ValueError("Use one LWF applicability column.")
            lwf_column = lwf_columns[0] if lwf_columns else None
            valid, errors = [], []
            existing = {row["code"]:row for row in store.query(
                "SELECT id,code,device FROM employees WHERE site=?",(site,))}
            devices = {row["device"] for row in existing.values()}
            sheet_codes, sheet_devices = set(), set()
            for number,row in enumerate(grid[1:],2):
                if not any(row):
                    continue
                try:
                    prepared = store.validated_employee(dict(zip((key for key,_ in EMPLOYEE_FIELDS),row)))
                    code, device = prepared["code"], prepared["device"]
                    salary_cells = (row[offset:offset+3] + ["","",""])[:3] if has_salary else []
                    salary = None
                    if any(salary_cells):
                        effective,basic,allowance = salary_cells
                        if not basic:
                            raise ValueError("Enter monthly basic when supplying a salary.")
                        salary = store.validated_salary(effective or prepared["joined"],basic,allowance or "0")
                    details = {key:row[index] for index,key in statutory_columns if index < len(row) and row[index]}
                    store.validated_statutory_details(details)
                    value = row[lwf_column].casefold() if lwf_column is not None and lwf_column < len(row) else ""
                    if value not in ("","yes","no"):
                        raise ValueError("Enter Yes, No or leave LWF applicability blank.")
                    applies = value == "yes" if value else None
                    match = existing.get(code)
                    if (code in sheet_codes or device in sheet_devices
                            or (match and (not (salary or details or applies is not None) or match["device"] != device))
                            or (not match and device in devices)):
                        raise ValueError("Duplicate employee code or device ID.")
                    sheet_codes.add(code)
                    sheet_devices.add(device)
                    valid.append((prepared,match["id"] if match else None,salary,details,applies))
                except (ValueError,ArithmeticError) as exc:
                    errors.append((number,str(exc)))
            if errors:
                output = self.save_path("Employee_Import_Errors.xlsx")
                if output:
                    write_grid(output,"Errors",("Row","Error"),errors)
            preview = "\n".join(f"{r['code']}  {r['name']}" for r,_,_,_,_ in valid[:12])
            new_count = sum(employee is None for _,employee,_,_,_ in valid)
            update_count = len(valid) - new_count
            salary_count = sum(salary is not None for _,_,salary,_,_ in valid)
            statutory_count = sum(bool(details) for _,_,_,details,_ in valid)
            message = (f"{new_count} new employees, {salary_count} salary versions, "
                       f"{statutory_count} statutory records and {len(errors)} rejected rows."
                       f"\n\n{preview}")
            if update_count:
                message += (f"\n\nUpdate supplied salary and statutory details for {update_count} existing employees. "
                            "A matching effective date will replace that salary version.")
            lwf_count = sum(applies is not None for *_,applies in valid)
            if lwf_count:
                message += f"\n\nImport LWF applicability for {lwf_count} employees in {month}."
            if valid and self.confirm("Employee import",message + "\n\nImport valid rows?"):
                with store.tx() as db:
                    db.execute("BEGIN IMMEDIATE")
                    coverage = {}
                    for row,employee,salary,details,applies in valid:
                        if employee is None:
                            employee = store.save_employee(site,row,db=db)
                        if details:
                            for field,pattern in (("pan",r"[A-Z0-9]{10}"),("uan",r"[0-9]{12}"),("esi",r"[0-9]{10}")):
                                if re.fullmatch(pattern,row[field]):
                                    db.execute(f"UPDATE employees SET {field}=? WHERE id=?",(row[field],employee))
                            store.save_employee_statutory(employee,details,db)
                        if salary:
                            store.save_salary(db,employee,salary)
                        if applies is not None:
                            coverage[employee] = applies
                    store.save_lwf_coverage(db,site,month,coverage)
                self.reload()
                self.statusBar().showMessage(f"Imported {new_count} employees, {salary_count} salary versions "
                                             f"and {statutory_count} statutory records.",6000)

        def issue_letter(self):
            store.require("Admin","HR")
            employee = self.selected()
            kind, ok = W.QInputDialog.getItem(self,"Issue letter","Internal letter type",
                ["Appointment","Confirmation","Salary revision","Transfer","Relieving","Experience"],0,False)
            if not ok:
                return
            default = f"Dear {employee['name']},\n\nThis letter records your {kind.lower()} as {employee['designation']}.\n\nAuthorised signatory"
            if kind == "Appointment":
                site_id,_ = self.scope()
                site = store.query("SELECT name,location FROM sites WHERE id=?",(site_id,))[0]
                details = store.setting(f"employee-statutory:{employee['id']}",{})
                wages = store.salary_at(employee["id"],employee["joined"])
                default = appointment_letter_text(employee,details,self.company.currentText(),site,wages)
            title = "Appointment letter - complete bracketed fields" if kind=="Appointment" else "Internal letter"
            info = ask_form(self,title,[("body","Editable letter",default)])
            if info:
                with store.tx() as db:
                    db.execute("INSERT INTO letters VALUES (NULL,?,?,?,?,?)",
                               (employee["id"],kind,now(),info["body"],store.user))
                    store.audit(db,"Letter issued",employee["id"])
                self.letter_history()

        def letter_history(self):
            store.require("Admin","HR")
            employee = self.selected()
            records = store.query("SELECT * FROM letters WHERE employee=? ORDER BY id DESC",(employee["id"],))
            if not records:
                raise ValueError("This employee has no issued letters.")
            labels = [f"{r['id']} · {r['kind']} · {r['issued']}" for r in records]
            choice,ok = W.QInputDialog.getItem(self,"Issued letters","Select a letter",labels,0,False)
            if not ok:
                return
            letter = records[labels.index(choice)]
            appointment = letter["kind"] == "Appointment"
            default_name = "Appointment_Letter.docx" if appointment else "Employee_Letter.docx"
            path = self.save_path(default_name,"Word or PDF (*.docx *.pdf)")
            employer = self.company.currentText()
            if path and appointment:
                if path.lower().endswith(".pdf"):
                    printer = QtPrintSupport.QPrinter()
                    printer.setOutputFormat(QtPrintSupport.QPrinter.OutputFormat.PdfFormat)
                    printer.setOutputFileName(path)
                    printer.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
                    printer.setPageMargins(QtCore.QMarginsF(20,18,20,18),QtGui.QPageLayout.Unit.Millimeter)
                    document = QtGui.QTextDocument()
                    document.setDocumentMargin(0)
                    document.setPageSize(QtCore.QSizeF(printer.pageLayout().paintRectPixels(printer.resolution()).size()))
                    document.setHtml(appointment_html(employer,letter["body"]))
                    spacing = [(0,4),(0,14),*(APPOINTMENT_SPACING[kind]
                                              for kind,_,_ in appointment_blocks(letter["body"]))]
                    block = document.firstBlock()
                    scale = printer.resolution() / 72
                    for before,after in spacing:
                        cursor = QtGui.QTextCursor(block)
                        layout = block.blockFormat()
                        layout.setTopMargin(before * scale)
                        layout.setBottomMargin(after * scale)
                        cursor.setBlockFormat(layout)
                        block = block.next()
                    self.print_document(document,printer)
                else:
                    write_appointment_docx(path,employer,letter["body"])
            elif path.lower().endswith(".pdf"):
                self.pdf(path,employer,letter["kind"] + "\n" + letter["body"])
            elif path:
                from docx import Document
                document = Document()
                document.add_heading(self.company.currentText(),0)
                document.add_heading(letter["kind"],1)
                for line in letter["body"].splitlines():
                    document.add_paragraph(line)
                document.save(path)

        def page_attendance(self):
            site,month = self.scope()
            rows,unknown = store.attendance(site,month)
            self.detail.setText(f"{len(unknown)} unmapped punches · Actual minutes are the first-to-last span. Approved overtime is entered separately.")
            fields = ("code","day","status","punches","first","last","actual","late","early","undertime","extra","approved","reason")
            self.table_data(("Employee","Date","Status","Punches","First in","Last out","Actual min","Late min","Early min",
                             "Undertime min","Extra min","Approved OT min","Reason"),
                            [tuple(row[k] for k in fields) for row in rows],rows)
            self.button("Import punches",self.import_punches,"Admin","HR")
            self.button("Regularise selected",self.regularise,"Admin","HR")
            self.button("Unmapped IDs",lambda: self.preview("Unmapped device IDs",("Device","Punch"),unknown))

        def preview(self,title,columns,rows):
            dialog = W.QDialog(self)
            dialog.setWindowTitle(title)
            dialog.resize(760,460)
            layout = W.QVBoxLayout(dialog)
            grid = W.QTableWidget(len(rows),len(columns))
            grid.setHorizontalHeaderLabels(columns)
            grid.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
            for i,row in enumerate(rows):
                for j,value in enumerate(row):
                    grid.setItem(i,j,W.QTableWidgetItem(str(value)))
            grid.resizeColumnsToContents()
            if title == "Payroll checks":
                grid.setWordWrap(True)
                grid.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.ResizeMode.Stretch)
                grid.horizontalHeader().setStretchLastSection(True)
                grid.resizeRowsToContents()
                grid.horizontalHeader().sectionResized.connect(grid.resizeRowsToContents)
            layout.addWidget(grid)
            buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            return bool(dialog.exec())

        def import_punches(self):
            site,month = self.scope()
            path = self.open_path("Device export (*.csv *.txt *.xlsx *.xls)")
            if not path:
                return
            grid = read_grid(path)
            if not grid:
                raise ValueError("The file contains no rows.")
            if any(row and row[0].casefold()=="empcode" for row in grid[:20]):
                if not self.confirm("Monthly biometric report",f"Treat day columns as dates in {month}?"):
                    return
                records,errors = monthly_punch_rows(grid,month)
            else:
                saved = store.setting(f"mapping:{site}",{})
                info = ask_form(self,"Device column mapping",[
                    ("skip","Header rows to skip",saved.get("skip","1")),
                    ("id","Device ID column (1-based)",saved.get("id","1")),
                    ("date","Timestamp or date column (1-based)",saved.get("date","2")),
                    ("time","Separate time column (optional)",saved.get("time","")),
                    ("format","Timestamp format (empty for ISO)",saved.get("format",""))])
                if not info:
                    return
                skip, id_col, date_col = int(info["skip"]), int(info["id"])-1, int(info["date"])-1
                time_col = int(info["time"])-1 if info["time"] else None
                if min(skip,id_col,date_col,time_col if time_col is not None else 0)<0:
                    raise ValueError("Check the headers and column numbers.")
                records,errors = punch_rows(grid,skip,id_col,date_col,time_col,info["format"])
                store.set_setting(f"mapping:{site}",info)
            if errors:
                output = self.save_path("Punch_Import_Errors.xlsx")
                if output:
                    write_grid(output,"Errors",("Row","Error"),errors)
            if not records:
                raise ValueError("No valid punches were found. Check the column mapping or date format.")
            if self.preview(f"Import {len(records)} valid punches · {len(errors)} errors",("Device ID","Timestamp"),records[:100]):
                count = store.import_punches(site,path,records)
                self.statusBar().showMessage(f"{count} new punches imported",6000)
                self.reload()

        def regularise(self):
            record = self.selected()
            info = ask_form(self,"Attendance regularisation",[("status","Attendance status",
                ("Present","Paid leave","Unpaid leave","Half-day","Holiday","Weekly off","Compensatory off","Absent")),
                ("overtime","Approved overtime minutes",str(record["approved"])),("reason","Reason","")])
            if info:
                store.regularise(record["employee"],record["day"],info["status"],info["overtime"],info["reason"])
                self.reload()


        def payroll_coverage(self):
            site,month = self.scope()
            current = store.setting(f"payroll-coverage:{site}:{month}",{})
            options = ("Covered","Off")
            fields = [(key,label,(current.get(key,options[0]),
                                  *(option for option in options if option != current.get(key,options[0]))))
                      for key,label in (("pf","Establishment PF coverage"),("esi","Establishment ESI coverage"))]
            rate = current.get("pf_rate","0.12")
            fields.append(("pf_rate","PF rate (0.12 = 12%, 0.10 = 10%)",(rate,"0.10" if rate == "0.12" else "0.12")))
            info = ask_form(self,f"Payroll coverage · {month}",fields)
            if info:
                store.set_payroll_coverage(site,month,info)
                self.calculate(site,month)

        def page_payroll(self):
            site,month = self.scope()
            calculate_button = self.button("Calculate draft",lambda:self.calculate(site,month),"Admin","HR","Accounts")
            self.button("Statutory inputs",self.edit_statutory,"Admin","Accounts")
            coverage_button = self.button("Payroll coverage",self.payroll_coverage,"Admin","Accounts")
            self.button("Review checks",self.payroll_checks)
            self.button("LWF contributions",self.lwf_contributions)
            adjustment_button = self.button("Adjustment",self.adjustment,"Admin","HR","Accounts")
            run = self.current_payroll()
            data = run["data"]
            if run["state"] != "Draft":
                for button in (coverage_button,calculate_button,adjustment_button):
                    button.setEnabled(False)
            self.detail.setText(" · ".join([run["state"],"Demo payroll" if data["demo"] else "Internal draft",
                f"Net pay ₹{rupees(sum(row['net'] for row in data['rows']))}",
                f"LWF ₹{rupees(sum(row.get('statutory',{}).get('lwf_employee',0) for row in data['rows']))} employee / "
                f"₹{rupees(sum(row.get('statutory',{}).get('lwf_employer',0) for row in data['rows']))} employer",
                f"{len(data['blockers'])} blockers, {len(data['warnings'])} warnings"]))
            self.table_data(PAY_COLUMNS,payroll_grid(data["rows"]),data["rows"])
            next_state = {"Draft":("HR Reviewed","Admin","HR"),"HR Reviewed":("Accounts Approved","Admin","Accounts"),
                          "Accounts Approved":("Locked","Admin","Accounts")}.get(run["state"])
            if next_state:
                target,*roles = next_state
                self.button(target,lambda:self.transition(run,target),*roles)
            if run["state"] == "HR Reviewed":
                self.button("Return to draft",lambda:self.transition(run,"Draft"),"Admin","HR","Accounts")

        def lwf_contributions(self):
            run = self.get_run()
            rows = []
            for person in run["data"]["rows"]:
                detail = person.get("statutory",{})
                rows.append((person["code"],person["name"],rupees(detail.get("lwf_employee",0)),
                             rupees(detail.get("lwf_employer",0))))
            if not rows:
                raise ValueError("Calculate payroll for this month to see LWF contributions.")
            self.preview(f"LWF contributions · {run['month']}",
                         ("Employee code","Employee","Employee LWF (₹)","Employer LWF (₹)"),rows)

        def payroll_checks(self):
            data = self.current_payroll()["data"]
            rows = ([("Blocker",message) for message in data["blockers"]]
                    + [("Warning",message) for message in data["warnings"]])
            self.preview("Payroll checks",("Type","Detail"),rows or [("Ready","No blockers or warnings.")])

        def edit_statutory(self):
            site,month = self.scope()
            run = self.current_payroll()
            if run["state"] != "Draft":
                fields = ("pf_wages","pf_employee","esi_wages","esi_employee")
                rows = []
                for person in run["data"]["rows"]:
                    detail = person.get("statutory",{})
                    rows.append((person["code"],person["name"],*(rupees(detail[key]) if key in detail else ""
                                 for key in fields)))
                self.preview(f"Statutory inputs · {month} · {run['state']}",
                             ("Code","Employee","PF wage base (₹)","Employee PF (₹)",
                              "ESI wage base (₹)","Employee ESI (₹)"),rows)
                return
            people = store.query("SELECT id,code,name FROM employees WHERE site=? ORDER BY code",(site,))
            if not people:
                raise ValueError("Add an employee before reviewing contributions.")
            labels = [p["code"]+" · "+p["name"] for p in people]
            chosen,ok = W.QInputDialog.getItem(self,"Statutory inputs","Employee",labels,0,False)
            if not ok:
                return
            person = people[labels.index(chosen)]
            employee = person["id"]
            previous = store.setting(f"statutory:{site}:{month}:{employee}",{})
            snapshot = next((row.get("statutory",{}) for row in run["data"]["rows"]
                             if row["code"] == person["code"]),{})
            summary = (f"Calculated employee PF ₹{rupees(snapshot['pf_employee'])} and "
                       f"ESI ₹{rupees(snapshot['esi_employee'])} for this draft."
                       if "pf_employee" in snapshot and "esi_employee" in snapshot
                       else "This employee has no calculated PF or ESI in the draft. See Review checks.")
            defaults = snapshot | previous
            def amount(key,label):
                return (key,label,rupees(defaults.get(key,0)))
            def choices(key,label,options):
                current = previous.get(key, options[0])
                return key,label,(current,*(option for option in options if option != current))
            def toggle(key,label,default=False):
                current = "Yes" if previous.get(key,default) else "No"
                return key,label,(current,"No" if current=="Yes" else "Yes")
            eps = "Auto" if "eps_member" not in previous else "Yes" if previous["eps_member"] else "No"
            info = ask_form(self,f"{chosen} · {month}",[
                choices("pf_rate","PF rate (Off, 0.12 = 12%, 0.10 = 10%)",("Auto","Off","0.12","0.10")),
                amount("pf_wages","Reviewed PF wage base (₹)"),
                toggle("pf_capped","Apply the period's PF wage ceiling to manual wages",True),
                toggle("existing_pf","Existing PF member (continue above ceiling)"),
                ("eps_member","Ordinary EPS membership",(eps,*(mode for mode in ("Auto","Yes","No") if mode != eps))),
                toggle("existing_esi","ESI continuation confirmed for this contribution period"),
                toggle("esi_disability","ESI disability wage ceiling applies"),
                amount("vpf","Extra employee PF / VPF (₹)"),
                ("ncp","EPFO non-contributory days",str(defaults.get("ncp",0))),
                amount("refund","EPFO advance refund withheld (₹)"),
                choices("esi_mode","Reviewed ESI coverage",("Auto","Off","Covered")),
                amount("esi_wages","Reviewed ESI contribution wages (₹)"),
                ("esi_days","ESI days for which wages are payable",str(defaults.get("esi_days",0))),
                ("esi_reason","ESIC zero-day reason code (0 for paid days)",str(previous.get("esi_reason",0))),
                ("esi_last_day","ESIC last working day (YYYY-MM-DD if required)",previous.get("esi_last_day","")),
                toggle("psdt","Punjab State Development Tax applies"),
                amount("tds","Externally reviewed salary TDS (₹)"),
                ("reason","Coverage and wage-base review note",previous.get("reason","")),
            ],summary)
            if not info:
                return
            for key in ("pf_wages","vpf","refund","esi_wages","tds"):
                info[key] = paise(info[key])
            for key in ("ncp","esi_days","esi_reason"):
                info[key] = int(info[key])
            for key in ("pf_capped","existing_pf","existing_esi","esi_disability","psdt"):
                info[key] = info[key]=="Yes"
            eps = info.pop("eps_member")
            if eps != "Auto":
                info["eps_member"] = eps == "Yes"
            info["reviewer"] = store.user
            store.save_statutory_inputs(site,employee,month,info)
            self.calculate(site,month)
            self.statusBar().showMessage("Statutory inputs saved and payroll recalculated.",6500)

        def calculate(self,site,month):
            store.calculate(site,month)
            self.reload()

        def transition(self,run,state):
            message = f"Move {self.site.currentText()} · {run['month']} to {state}?"
            if state == "Accounts Approved" and not run["data"]["demo"]:
                message += "\n\nConfirm that payroll inputs, contributions and net pay have been reviewed."
                if ASSUMED_PAYROLL_COVERAGE in run["data"]["warnings"]:
                    message += "\n\n" + ASSUMED_PAYROLL_COVERAGE
            if self.confirm("Payroll approval",message):
                store.change_state(run["id"],state)
                self.reload()

        def adjustment(self):
            store.require("Admin","HR","Accounts")
            site,month = self.scope()
            employees = store.query("SELECT id,code,name FROM employees WHERE site=? ORDER BY code",(site,))
            if not employees:
                raise ValueError("Add employees before entering adjustments.")
            labels = [row["code"]+" · "+row["name"] for row in employees]
            info = ask_form(self,"Payroll adjustment",[("employee","Employee",labels),
                ("label","Ledger description",""),("amount","Amount (negative for deduction)","0")])
            if info:
                if not info["label"].strip():
                    raise ValueError("Enter a description.")
                employee = employees[labels.index(info["employee"])]["id"]
                with store.tx() as db:
                    db.execute("BEGIN IMMEDIATE")
                    current = db.execute("SELECT state FROM runs WHERE site=? AND month=? "
                                         "ORDER BY revision DESC LIMIT 1",(site,month)).fetchone()
                    if current and current["state"] != "Draft":
                        raise ValueError("Adjustments require a draft payroll period.")
                    db.execute("INSERT OR REPLACE INTO adjustments VALUES (?,?,?,?)",
                               (employee,month,info["label"],paise(info["amount"])))
                    store.invalidate_payroll(db,site,month,month)
                    store.audit(db,"Adjustment saved",f"{employee}/{month}")
                self.calculate(site,month)

        def page_compliance(self):
            site,_ = self.scope()
            profile = store.query("SELECT * FROM sites WHERE id=?",(site,))[0]
            rows = coverage_rows(profile)
            self.detail.setText("Research inventory · All listed items require verification before statutory use.")
            self.table_data(LEGAL_HEADERS,rows)
            self.button("Export register",lambda:self.export_grid("Legal_Coverage_Register",LEGAL_HEADERS,rows))
            self.button("Open source",lambda:QtGui.QDesktopServices.openUrl(QtCore.QUrl(self.selected()[3])))
            self.button("Inspection working package",lambda:self.inspection(rows))

        def inspection(self,legal):
            import tempfile
            site,month = self.scope()
            path = self.save_path(f"Inspection_Working_Package_{month}.zip","ZIP archive (*.zip)")
            if not path:
                return
            with tempfile.TemporaryDirectory() as temporary, ZipFile(path,"w") as archive:
                root = Path(temporary)
                register = root/"Legal_Coverage_Register.xlsx"
                write_grid(register,"Coverage",LEGAL_HEADERS,legal)
                archive.write(register,register.name)
                archive.writestr("Readme.txt","Internal working package. Prescribed inspection formats are pending. Bank and personal identifiers are excluded.")
                available = store.query("SELECT state,snapshot FROM runs WHERE site=? AND month=? ORDER BY revision DESC LIMIT 1",
                                        (site,month))
                if available and available[0]["state"] in ("Locked","Accounts Approved"):
                    data = json.loads(available[0]["snapshot"])
                    salary = root/"Internal_Salary_Register.xlsx"
                    write_grid(salary,"Salary",PAY_COLUMNS,payroll_grid(data["rows"]))
                    archive.write(salary,salary.name)

        def export_grid(self,name,columns,rows):
            path = self.save_path(name+".xlsx")
            if path:
                write_grid(path,name,columns,rows)
                self.statusBar().showMessage("Export saved",5000)

        def approved(self):
            run = self.get_run()
            if run["state"] not in ("Accounts Approved","Locked"):
                raise ValueError("An Accounts Approved or Locked snapshot is required.")
            return run

        def page_reports(self):
            self.detail.setText("Salary registers, payslips and statutory workings can use a current draft. Payment reports require approval.")
            self.button("Punjab statutory forms",self.punjab_forms,"Admin","Accounts")
            self.button("Salary register",self.salary_export)
            self.button("Payslip preview",lambda:self.payslips(preview_only=True))
            self.button("Payslip PDF / Print",self.payslips)
            self.button("Journal",self.journal)
            self.button("Statutory working",self.statutory_export,"Admin","Accounts")
            self.button("Punjab LWF upload sheet",self.lwf_upload,"Admin","Accounts")
            self.button("PF ECR download",self.ecr_export,"Admin","Accounts")
            self.button("ESIC MC (.xls)",self.esi_export,"Admin","Accounts")
            self.button("ESI Excel preview",self.esi_preview,"Admin","Accounts")
            self.button("Cost centres",self.cost_centres)
            self.button("Bank reconciliation",self.bank_window,"Admin","Accounts")
            site,month = self.scope()
            runs = store.query("SELECT id,state FROM runs WHERE site=? AND month=?",(site,month))
            self.table_data(("Run","Month","Status"),[(r["id"],month,r["state"]) for r in runs])

        def lwf_upload(self):
            store.require("Admin","Accounts")
            site,month = self.scope()
            start,end = lwf_financial_year(month)
            runs = store.query("""SELECT month,snapshot FROM runs WHERE site=? AND month BETWEEN ? AND ?
                                 AND state IN ('Accounts Approved','Locked') ORDER BY month,revision""",
                               (site,start,end))
            latest = {run["month"]:json.loads(run["snapshot"]) for run in runs}
            if not latest:
                raise ValueError("No approved or locked payroll months found for this financial year.")
            employees = store.employee_statutory_rows(site,include_aadhaar=True)
            establishment = store.query("SELECT location FROM sites WHERE id=?",(site,))
            location = establishment[0]["location"] if establishment else ""
            prefix = "DEMO_" if next(iter(latest.values()))["demo"] else ""
            path = self.save_path(f"{prefix}Punjab_LWF_{start[:4]}-{end[:4]}.xlsx")
            if path:
                write_lwf_upload(path,latest.values(),employees,location)
                months = ", ".join(latest)
                W.QMessageBox.information(self,"Punjab LWF workbook saved",
                    f"Approved months used: {months}. Review employee coverage for the filing period. "
                    "Complete missing details and monthly leave indicators before uploading. The workbook can contain full Aadhaar numbers; keep it restricted.")

        def statutory_export(self):
            run = self.statutory_run()
            rows = [row for row in run["data"]["rows"] if row.get("statutory")]
            if not rows:
                raise ValueError("Review statutory inputs and recalculate the payroll draft.")
            columns = ("Employee","Name","UAN","ESI IP number","PF wages","ESI wages","ESI paid days",
                       *(label for _,label in STAT_FIELDS),"EPF refund","Employer statutory cost",
                       "Total employer cost","Reviewed by","Review note")
            results = []
            for row in rows:
                detail = row["statutory"]
                results.append((row["code"],row["name"],row.get("uan",""),row.get("esi",""),
                    money(detail["pf_wages"]),money(detail["esi_wages"]),detail["esi_days"],
                    *(money(detail[key]) for key,_ in STAT_FIELDS),money(detail["refund"]),
                    money(detail["employer_total"]),money(row["gross"]+detail["employer_total"]),
                    detail["reviewed_by"],detail["review_note"]))
            self.export_grid(f"Internal_Statutory_Working_{run['month']}",columns,results)

        def statutory_run(self):
            run = self.get_run()
            if run["state"] in ("Draft","HR Reviewed"):
                blockers = run["data"]["blockers"]
                if (not run["data"].get("payroll_rules") or STALE_PAYROLL in blockers
                        or any("Statutory inputs changed." in error for error in blockers)):
                    raise ValueError("Recalculate payroll before exporting this report.")
                if blockers:
                    raise ValueError("\n".join(blockers))
            return run

        def ecr_export(self):
            run = self.statutory_run()
            lines = ecr_lines(run["data"]["rows"],run["month"])
            name = "PF_ECR_DEMO" if run["data"]["demo"] else "PF_ECR_REVIEW"
            path = self.save_path(f"{name}_{run['month']}.txt","Text (*.txt)")
            if path:
                Path(path).write_text("\n".join(lines)+"\n",encoding="ascii")

        def esi_export(self):
            run = self.statutory_run()
            rows = esi_grid(run["data"]["rows"],run["month"])
            name = "ESIC_MC_DEMO" if run["data"]["demo"] else "ESIC_MC_REVIEW"
            path = self.save_path(f"{name}_{run['month']}.xls","Excel 97-2003 (*.xls)")
            if path:
                write_esi_xls(Path(path).with_suffix(".xls"),rows)
                self.statusBar().showMessage("ESIC Monthly Contribution file saved",5000)

        def esi_preview(self):
            run = self.statutory_run()
            rows = esi_grid(run["data"]["rows"],run["month"])
            self.export_grid(f"ESIC_MC_PREVIEW_{run['month']}",ESI_COLUMNS,rows)

        def punjab_forms(self):
            store.require("Admin","Accounts")
            selected,ok = W.QInputDialog.getItem(self,"Punjab statutory forms","Choose a form",
                                                list(PUNJAB_WAGE_FORMS),0,False)
            if not ok:
                return
            index = PUNJAB_WAGE_FORMS.index(selected)
            if index == 1:
                self.form_iv_export()
                return
            if index == 5:
                self.notice_summary_dialog("Punjab gratuity forms",f"""
                    <h2>Punjab gratuity forms</h2>
                    <p>Open the original Gazette to download or print the prescribed forms.</p>
                    <ul><li>Form IV — Nomination</li><li>Form V — Fresh nomination</li>
                    <li>Form VI — Modification of nomination</li>
                    <li>Form VII — Gratuity application</li><li>Form VIII — Employer notice</li></ul>
                    <p><a href="{SOCIAL}">Open Punjab Social Security Rules, 2026 (Gazette PDF)</a></p>
                """)
                return
            site,month = self.scope()
            form = ("I","IV","V","IX","XXIII")[index]
            employees = store.employee_statutory_rows(site)
            demo = bool(store.query("SELECT demo FROM companies WHERE id=?",(self.company.currentData(),))[0]["demo"])
            snapshot = self.statutory_run()["data"] if form=="V" else None
            if form=="IX":
                attendance,_ = store.attendance(site,month)
                snapshot = {"attendance":attendance}
            if form=="I":
                _,last = month_bounds(month)
                employees = [employee for employee in employees if employee["joined"]<=last.isoformat()]
                for employee in employees:
                    as_of = min(last.isoformat(),employee["exited"] or last.isoformat())
                    version = store.salary_at(employee["id"],as_of)
                    if version:
                        employee["monthly_pay"] = money(version["basic"] + version["allowance"])
            path = self.save_path(f"Punjab_Form_{form}_Working_{month}.xlsx")
            if path:
                punjab_form_workbook(path,form,self.company.currentText(),self.site.currentText(),
                                     month,employees,snapshot,demo)
                self.statusBar().showMessage(f"Punjab Form {form} workbook saved",5000)

        def form_iv_export(self):
            store.require("Admin","Accounts")
            run = self.statutory_run()
            path = self.save_path(f"Punjab_Form_IV_Working_{run['month']}.xlsx")
            if path:
                write_form_iv(path,self.company.currentText(),self.site.currentText(),run["data"])
                self.statusBar().showMessage("Form IV workbook saved",5000)

        def salary_export(self):
            run = self.statutory_run()
            grid = payroll_grid(run["data"]["rows"])
            if not grid:
                raise ValueError("This payroll run has no employee rows. Calculate payroll before exporting.")
            totals = ("","TOTAL","",*(sum(values) for values in list(zip(*grid))[3:]))
            prefix = "Draft" if run["state"] in ("Draft","HR Reviewed") else "Internal"
            self.export_grid(f"{prefix}_Salary_Register_{run['month']}",PAY_COLUMNS,[*grid,totals])

        def document(self,title,body):
            document = QtGui.QTextDocument()
            pieces = escape(body).replace("\n","<br>")
            document.setHtml(f"<h1>{escape(title)}</h1><p>{pieces}</p>")
            return document

        def pdf(self,path,title,body):
            printer = QtPrintSupport.QPrinter()
            printer.setOutputFormat(QtPrintSupport.QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(path)
            self.print_document(self.document(title,body),printer)

        @staticmethod
        def print_document(document,printer):
            render = getattr(document,"print_",None) or document.print
            render(printer)

        def payslips(self, preview_only=False):
            run = self.statutory_run()
            rows = run["data"]["rows"]
            if not rows:
                raise ValueError("This payroll run has no employee rows. Calculate payroll before exporting.")
            draft = run["state"] in ("Draft","HR Reviewed")
            prefix = "Draft" if draft else "Internal"
            labels = ["All employees",*[row["code"]+" · "+row["name"] for row in rows]]
            item,ok = W.QInputDialog.getItem(self,f"{prefix} payslips","Employee",labels,0,False)
            if not ok:
                return
            chosen = rows if item==labels[0] else [rows[labels.index(item)-1]]
            printer = QtPrintSupport.QPrinter()
            path = "" if preview_only else self.save_path(f"{prefix}_Payslips_{run['month']}.pdf","PDF (*.pdf)")
            if path:
                printer.setOutputFormat(QtPrintSupport.QPrinter.OutputFormat.PdfFormat)
                printer.setOutputFileName(path)
            document = QtGui.QTextDocument()
            site,_ = self.scope()
            employee_ids = {row["code"]:row["id"] for row in store.query(
                "SELECT id,code FROM employees WHERE site=?",(site,))}
            enriched = []
            for row in chosen:
                employee_id = employee_ids.get(row["code"])
                details = store.setting(f"employee-statutory:{employee_id}",{}) if employee_id else {}
                enriched.append({
                    **row,
                    "present_address": row.get("present_address") or details.get("present_address"),
                    "permanent_address": row.get("permanent_address") or details.get("permanent_address"),
                })
            document.setHtml(payslip_html(enriched,self.company.currentText(),self.site.currentText(),
                                          run["month"],run["data"]["demo"],draft=draft))
            if path:
                self.print_document(document,printer)
            else:
                preview = QtPrintSupport.QPrintPreviewDialog(printer,self)
                preview.setWindowTitle(f"{prefix} payslip preview")
                preview.paintRequested.connect(lambda active: self.print_document(document,active))
                preview.exec()

        def journal(self):
            run = self.approved()
            mapping = store.setting("ledger",["Salary expense","Payroll deductions payable","Net salary payable"])
            entries = []
            for row in run["data"]["rows"]:
                detail = row.get("statutory",{})
                statutory_employee = detail.get("employee_total",0) + detail.get("refund",0)
                entries += [(row["code"],row["centre"],mapping[0],money(row["gross"]),0),
                            (row["code"],row["centre"],mapping[1],0,money(row["deductions"]-statutory_employee)),
                            (row["code"],row["centre"],mapping[2],0,money(row["net"]))]
                for key,label in (*STAT_FIELDS,("refund","EPF advance refund")):
                    amount = detail.get(key,0)
                    if amount:
                        if key in EMPLOYER_STAT:
                            entries.append((row["code"],row["centre"],label+" expense",money(amount),0))
                        entries.append((row["code"],row["centre"],label+" payable",0,money(amount)))
            self.export_grid("Payroll_Journal_"+run["month"],("Employee","Cost centre","Ledger","Debit","Credit"),entries)

        def cost_centres(self):
            run = self.approved()
            groups = {}
            for row in run["data"]["rows"]:
                amounts = groups.setdefault(row["centre"] or "Unassigned",[0,0,0])
                for index,key in enumerate(("gross","deductions","net")):
                    amounts[index] += row[key]
            self.export_grid("Payroll_Cost_Centres",("Cost centre","Gross","Deductions","Net"),
                             [(centre,*(money(n) for n in nums)) for centre,nums in sorted(groups.items())])

        def bank_window(self):
            store.require("Admin","Accounts")
            run = self.approved()
            dialog = W.QDialog(self)
            dialog.setWindowTitle("Bank batches and payment results")
            dialog.resize(930,500)
            layout = W.QVBoxLayout(dialog)
            grid = W.QTableWidget()
            grid.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows)
            grid.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
            layout.addWidget(grid)
            rows = []
            def refresh():
                rows[:] = store.query("""SELECT p.* FROM payments p JOIN bank b ON p.batch=b.id
                    WHERE b.run=? ORDER BY b.id DESC,p.code""",(run["id"],))
                grid.setColumnCount(5)
                grid.setRowCount(len(rows))
                grid.setHorizontalHeaderLabels(("Batch","Employee","Amount (₹)","Status","Bank reference"))
                for i,row in enumerate(rows):
                    for j,value in enumerate((row["batch"],row["code"],rupees(row["amount"]),row["state"],row["reference"])):
                        grid.setItem(i,j,W.QTableWidgetItem(str(value)))
                grid.resizeColumnsToContents()
            def selection():
                if grid.currentRow()<0:
                    raise ValueError("Select a payment row to identify the batch.")
                return rows[grid.currentRow()]
            def batch_export():
                batch = selection()["batch"]
                people = {row["code"]:row for row in run["data"]["rows"]}
                selected = [people[row["code"]] | row for row in rows if row["batch"]==batch]
                path = self.save_path(f"Bank_Batch_{batch}.xlsx","Bank file (*.xlsx *.csv *.pdf)")
                if not path:
                    return
                ext = Path(path).suffix.lower()
                if ext == ".pdf":
                    body = [f"Period {run['month']} · Batch {batch}",f"Beneficiaries: {len(selected)}",
                            f"Total INR {rupees(sum(row['amount'] for row in selected))}",""]
                    body += [f"{row['name']} | {row['account']} | {row['ifsc']} | INR {rupees(row['amount'])}" for row in selected]
                    body += ["","Authorised signatory __________________"]
                    self.pdf(path,self.company.currentText()+" | Salary transfer instruction","\n".join(body))
                elif ext == ".xlsx" and (Path(__file__).parent/"bank salary format.xlsx").is_file():
                    if self.confirm("Bank format","Use the supplied workbook? Bank name and branch require manual completion."):
                        bank_template(Path(__file__).parent/"bank salary format.xlsx",path,selected,run["month"])
                    else:
                        generic_bank(path,selected)
                else:
                    generic_bank(path,selected)
            def generic_bank(path,selected):
                write_grid(path,"Beneficiaries",("Employee code","Beneficiary","Account number","IFSC","Amount"),
                           [(row["code"],row["name"],row["account"],row["ifsc"],money(row["amount"])) for row in selected])
            def record():
                current = selection()
                data = ask_form(dialog,"Payment result",[("state","Result",("Paid","Rejected","Returned")),
                                                        ("reference","Bank reference","")])
                if data:
                    store.record_payment(current["batch"],current["code"],data["state"],data["reference"])
                    refresh()
            def create():
                store.create_batch(run["id"])
                refresh()
            controls = W.QHBoxLayout()
            for label,action in (("Create or reissue batch",create),("Export selected batch",batch_export),("Record result",record)):
                button = W.QPushButton(label)
                button.clicked.connect(lambda checked=False,c=action:self.guarded(c))
                controls.addWidget(button)
            layout.addLayout(controls)
            refresh()
            dialog.exec()

        def page_updates(self):
            fetched = store.query("SELECT * FROM notices ORDER BY seen,authority,title")
            verified = [{"authority":"Punjab Gazette","title":title,"issued":issued,"url":url,"summary":summary}
                        for title,issued,url,summary in PUNJAB_NOTICE_SUMMARIES]
            for row in fetched:
                row["passages"] = store.setting("notice-summary:"+row["url"],[])
            entries = verified + fetched
            self.detail.setText("Double-click a notification to read its summary or open the source.")
            self.table_data(("Authority","Notice title","Read status","Publication date","Summary","Source"),
                            [(row["authority"],row["title"],
                              "—" if "summary" in row else ("Read" if row["seen"] else "Unread"),
                              row.get("issued","Unverified"),
                              "Available offline" if "summary" in row or row.get("passages") else "Summarize on open",row["url"])
                             for row in entries],entries)
            self.button("Read selected notification",self.open_notice)
            self.button("Punjab notifications summary",self.punjab_notifications_summary)
            self.button("Refresh official sources",self.fetch_updates)

        def notice_summary_dialog(self,title,html):
            dialog = W.QDialog(self)
            dialog.setWindowTitle(title)
            dialog.resize(790,590)
            layout = W.QVBoxLayout(dialog)
            summary = W.QTextBrowser(dialog)
            summary.setOpenExternalLinks(True)
            summary.setHtml(html)
            layout.addWidget(summary)
            buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Close)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            dialog.exec()

        def punjab_notifications_summary(self):
            sections = "".join(f"<h3>{escape(title)}</h3>{summary}"
                               for title,_,_,summary in PUNJAB_NOTICE_SUMMARIES)
            self.notice_summary_dialog("Punjab labour notifications",
                                       "<h2>Punjab labour notifications</h2>"+sections)

        def open_notice_row(self,row,column):
            if self.page == "Updates":
                self.guarded(lambda: self.open_notice(self.current_rows[row]))

        def fetch_updates(self):
            if self.active_thread and self.active_thread.isRunning():
                return
            self.worker = Worker()
            self.active_thread = QtCore.QThread(self)
            self.worker.moveToThread(self.active_thread)
            self.active_thread.started.connect(self.worker.run)
            self.worker.done.connect(self.active_thread.quit)
            self.worker.done.connect(self.updates_done)
            self.active_thread.finished.connect(self.worker.deleteLater)
            self.active_thread.start()
            self.statusBar().showMessage("Fetching public labour and payroll notices…")

        def closeEvent(self,event):
            if self.active_thread and self.active_thread.isRunning():
                self.statusBar().showMessage("Wait for the notice refresh to finish before closing.",6000)
                event.ignore()
                return
            super().closeEvent(event)

        def updates_done(self,message):
            if self.page=="Updates":
                self.reload()
            self.statusBar().showMessage("Official notice refresh finished",5000)
            W.QMessageBox.information(self,"Official source results",message)

        def open_notice(self,row=None):
            row = self.selected() if row is None else row
            if row.get("summary"):
                title = row["title"]
                self.notice_summary_dialog(title,f"<h2>{escape(title)}</h2>{row['summary']}")
                return
            cached = store.setting("notice-summary:"+row["url"],[])
            if cached:
                self.notice_passages_done((row,cached,""))
                return
            if self.active_thread and self.active_thread.isRunning():
                self.statusBar().showMessage("Wait for the current update to finish.",5000)
                return
            self.worker = NoticeSummaryWorker(row)
            self.active_thread = QtCore.QThread(self)
            self.worker.moveToThread(self.active_thread)
            self.active_thread.started.connect(self.worker.run)
            self.worker.done.connect(self.active_thread.quit)
            self.worker.done.connect(self.notice_passages_done)
            self.active_thread.finished.connect(self.worker.deleteLater)
            self.active_thread.start()
            self.statusBar().showMessage("Reading the official notice…")

        def notice_passages_done(self,result):
            row,passages,error = result
            if passages:
                with store.tx() as db:
                    db.execute("UPDATE notices SET seen=1 WHERE url=?",(row["url"],))
                content = "<p>Key passages selected automatically from the source.</p><ul>"
                content += "".join(f"<li>{escape(passage)}</li>" for passage in passages)+"</ul>"
            else:
                content = f"<p>Summary unavailable. {escape(error)}</p>"
            self.statusBar().clearMessage()
            if self.page == "Updates":
                self.reload()
            url = escape(row["url"],quote=True)
            self.notice_summary_dialog(row["title"],
                f'<h2>{escape(row["title"])}</h2>{content}<p><a href="{url}">Open official notice</a></p>')

        def page_settings(self):
            self.detail.setText("Select the row for the company and establishment you want to edit.")
            companies = store.query("""SELECT c.id,c.name,c.demo,s.id AS site_id,s.name AS site,s.profile,s.location,s.workforce,
                    s.contractors,a.key IS NOT NULL AS archived
                FROM companies c LEFT JOIN sites s ON s.company=c.id
                LEFT JOIN settings a ON a.key='archived-company:'||c.id
                ORDER BY a.key IS NOT NULL,c.name,s.name""")
            self.table_data(("Company","Environment","Status","Establishment","Profile","Location","Workers","Contract labour"),
                            [(r["name"],"Demo" if r["demo"] else "Live","Archived" if r["archived"] else "Active",
                              r["site"],r["profile"],r["location"],r["workforce"],r["contractors"]) for r in companies],
                            companies)
            self.button("New company",self.add_company,"Admin")
            self.button("Edit company",self.edit_company,"Admin")
            self.button("Archive / restore company",self.archive_company,"Admin")
            self.button("Delete company",self.delete_company,"Admin")
            self.button("New establishment",self.new_site,"Admin")
            self.button("New user",self.new_user,"Admin")
            self.button("Ledger mapping",self.ledger,"Admin","Accounts")
            self.button("Backup",self.backup,"Admin")
            self.button("Restore",self.restore,"Admin")

        def add_company(self):
            info = ask_form(self,"New company",[("name","Legal entity name",""),
                ("environment","Company type",("Live","Demo (fictional payroll)"))])
            if info:
                company = store.company(info["name"],demo=info["environment"]=="Demo (fictional payroll)")
                self.load_companies()
                self.company.setCurrentIndex(self.company.findData(company))
                self.new_site()

        @staticmethod
        def establishment_fields(record=None):
            record = record or {}
            def choices(current, options):
                return (current,*(value for value in options if value != current))
            activities = ("Office / Shop","School / Educational society","Hospital","Factory","Construction","Other")
            return [
                ("site_name","Establishment name",record.get("site","")),
                ("profile","Establishment activity",choices(record.get("profile",activities[0]),activities)),
                ("location","City, district and state",record.get("location","Punjab")),
                ("workers","Worker count (leave blank if unknown)",record.get("workforce","")),
                ("contractors","Contract labour",choices(record.get("contractors","Unknown") or "Unknown",
                                                        ("Unknown","Yes","No"))),
            ]

        def edit_company(self):
            company = self.selected()
            site = company["site_id"]
            fields = [("name","Legal entity name",company["name"])]
            if site is not None:
                fields.extend(self.establishment_fields(company))
            info = ask_form(self,"Edit company and establishment" if site is not None else "Edit company",fields)
            if info:
                store.update_company(company["id"],info["name"],site,info)
                self.load_companies()
                self.statusBar().showMessage("Company and establishment details saved." if site is not None
                                             else "Company name saved.",5000)

        def archive_company(self):
            company = self.selected()
            archive = not company["archived"]
            action = "Archive" if archive else "Restore"
            message = (f"Archive {company['name']}? Its records stay saved and you can restore it from Settings."
                       if archive else f"Restore {company['name']} to the company selector?")
            if self.confirm(f"{action} company",message):
                store.archive_company(company["id"],archive)
                self.load_companies()
                self.statusBar().showMessage("Company archived." if archive else "Company restored.",5000)

        def delete_company(self):
            company = self.selected()
            records = store.company_deletion_summary(company["id"])
            message = (
                f"Permanently delete {records['name']} from Workforce One?\n\n"
                f"Establishments: {records['sites']}\nEmployees: {records['employees']}\n"
                f"Biometric punches: {records['punches']}\nIssued letters: {records['letters']}\n"
                f"Payroll runs: {records['runs']} ({records['locked']} locked)\nBank batches: {records['batches']}\n\n"
                "The app will save a database backup before deleting these records."
            )
            if records["batches"]:
                message += "\n\nAny bank transfers already submitted must be handled with the bank."
            if self.confirm("Permanently delete company",message):
                backup = store.delete_company(company["id"],records)
                self.load_companies()
                W.QMessageBox.information(self,"Company deleted",f"{records['name']} was deleted.\n\nBackup saved in:\n{backup}")

        def new_site(self):
            company = self.company.currentData()
            if company is None:
                raise ValueError("Create a company first.")
            info = ask_form(self,"Establishment facts",self.establishment_fields())
            if info:
                site = store.add_site(company,info["site_name"],info["profile"],info["location"],
                                      info["workers"],info["contractors"])
                self.load_sites()
                self.site.setCurrentIndex(self.site.findData(site))

        def new_user(self):
            info = ask_form(self,"Add user",[("name","Username",""),("role","Role",("HR","Accounts","Admin")),
                                            ("password","Password (minimum 10 characters)","")])
            if info:
                store.add_user(info["name"],info["role"],info["password"])

        def ledger(self):
            store.require("Admin","Accounts")
            values = store.setting("ledger",["Salary expense","Payroll deductions payable","Net salary payable"])
            keys = ("expense","deduction","payable")
            info = ask_form(self,"Payroll ledger mapping",[(key,key.title(),value) for key,value in zip(keys,values)])
            if info:
                if not all(value.strip() for value in info.values()):
                    raise ValueError("Enter all three ledger names.")
                store.set_setting("ledger",[info[key] for key in keys])

        def backup(self):
            store.require("Admin")
            path = self.save_path("Workforce_Backup.sqlite3","SQLite backup (*.sqlite3)")
            if path:
                if Path(path).resolve()==store.path.resolve():
                    raise ValueError("Choose a location other than the active database.")
                with store.tx() as source, closing(sqlite3.connect(path)) as target:
                    source.backup(target)
                self.statusBar().showMessage("Backup saved",6000)

        def restore(self):
            store.require("Admin")
            if self.active_thread and self.active_thread.isRunning():
                raise ValueError("Wait for the notice refresh to finish.")
            path = self.open_path("SQLite backup (*.sqlite3)")
            if not path:
                return
            if Path(path).resolve()==store.path.resolve():
                raise ValueError("Select a backup file instead of the active database.")
            with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as backup:
                if backup.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or backup.execute(
                        "PRAGMA user_version").fetchone()[0]!=1:
                    raise ValueError("The backup is damaged or uses an unsupported schema.")
                companies = ", ".join(row[0] for row in backup.execute("SELECT name FROM companies LIMIT 10"))
                if self.confirm("Replace active workspace",f"Backup contains: {companies}\n\nRestore replaces all current records and logins. Continue?"):
                    with store.tx() as current:
                        backup.backup(current)
                    W.QMessageBox.information(self,APP,"Restore complete. Restart and sign in with a restored account.")
                    self.close()

    window = Main()
    window.show()
    return app.exec()

if __name__ == "__main__":
    try:
        raise SystemExit(launch())
    except Exception as error:
        import traceback
        HOME.mkdir(parents=True,exist_ok=True)
        with (HOME/"startup-error.log").open("a",encoding="utf-8") as handle:
            handle.write(now()+" "+traceback.format_exc())
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(APP,f"Unable to open Workforce One.\n{error}\nDetails: {HOME / 'startup-error.log'}")
            root.destroy()
        except Exception:
            raise error
        raise SystemExit(1)

