#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ECR Generator v4.0  -  EPFO Unified Portal ECR 2.0 text-file builder (multi-client)
===================================================================================
* One data folder holds every client:      <data>/Clients/<Client>/<YYYY-MM Mon>/ ...
* Load a client's wage register (any layout: .xls/.xlsx/.xlsm/.csv), map the columns once
  per client - the mapping is remembered for the following months.
* UANs missing in a register are filled from the client's employee master (matched by name).
* Generates the ECR text file (11 fields separated by  #~#), an Excel copy in the standard
  "ECRSheet_1" layout and a validation report - all saved in the client's month folder.
* NCP days = working days (26 by default) - present days.
* Contributions strictly on the wage ceiling (Rs 25,000 from Oct-2026).
* From the same upload it also writes the wage register, the attendance register and the salary slips
  (PDF) - the PF deducted on the slip is exactly the amount that went into the ECR.
* PF payment dates are kept per month; a year-end Excel report (tax audit, Form 3CD) checks them against
  the due dates.
* On closing the program the whole data folder is zipped into <data>/Backups automatically.

Dependencies (openpyxl, xlrd) are installed automatically on the first run of the .py script.
When packaged with PyInstaller (sys.frozen) the install step is skipped.

Build the .exe:
    pip install pyinstaller openpyxl xlrd
    pyinstaller --onefile --windowed --name ECR_Generator ecr_generator.py
"""
import sys
import os
import subprocess
import importlib
import importlib.util

APP_NAME = "ECR Generator"
APP_VERSION = "4.0"

# --------------------------------------------------------------------------------------
# 1. AUTO-INSTALL OF DEPENDENCIES  (script mode only; skipped inside a PyInstaller exe)
# --------------------------------------------------------------------------------------
REQUIRED = [("openpyxl", "openpyxl"), ("xlrd", "xlrd"), ("reportlab", "reportlab")]   # (import name, pip name)


def ensure_dependencies():
    """Install missing libraries once. In a frozen (.exe) build everything is bundled."""
    if getattr(sys, "frozen", False):
        return
    missing = [pip for mod, pip in REQUIRED if importlib.util.find_spec(mod) is None]
    if not missing:
        return

    splash = None
    try:
        import tkinter as _tk
        splash = _tk.Tk()
        splash.title(APP_NAME)
        splash.geometry("430x90")
        splash.resizable(False, False)
        _tk.Label(splash, text="First run: installing required libraries\n(%s) ...\n"
                               "Please wait, this happens only once." % ", ".join(missing),
                  justify="center").pack(expand=True, fill="both", padx=10, pady=10)
        splash.update()
    except Exception:
        splash = None
        print("First run: installing required libraries: %s ..." % ", ".join(missing))

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    attempts = [[], ["--user"], ["--user", "--break-system-packages"], ["--break-system-packages"]]
    ok, last_err = False, ""
    for extra in attempts:
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"] + extra + missing
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
            if res.returncode == 0:
                ok = True
                break
            last_err = (res.stderr or res.stdout or "")[-600:]
        except Exception as exc:                                   # pragma: no cover
            last_err = str(exc)
    importlib.invalidate_caches()
    if splash is not None:
        try:
            splash.destroy()
        except Exception:
            pass
    still = [pip for mod, pip in REQUIRED if importlib.util.find_spec(mod) is None]
    if not ok or still:
        msg = ("Could not install: %s\n\nPlease run this command in a terminal and start the "
               "program again:\n\n    %s -m pip install %s\n\n%s"
               % (", ".join(still or missing), sys.executable, " ".join(missing), last_err))
        try:
            import tkinter as _tk
            from tkinter import messagebox as _mb
            r = _tk.Tk()
            r.withdraw()
            _mb.showerror(APP_NAME, msg)
        except Exception:
            print(msg)
        sys.exit(1)


ensure_dependencies()

# plain import statements so that PyInstaller bundles these libraries
import openpyxl                      # noqa: E402
import openpyxl.styles               # noqa: E402
import xlrd                          # noqa: E402
import openpyxl.utils                # noqa: E402
import openpyxl.worksheet.properties  # noqa: E402
import reportlab                     # noqa: E402
from reportlab.lib.pagesizes import A4, landscape                                     # noqa: E402
from reportlab.lib import colors as rl_colors                                         # noqa: E402
from reportlab.lib.units import cm                                                    # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet                  # noqa: E402
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable  # noqa: E402

import calendar                      # noqa: E402
import csv                           # noqa: E402
import datetime                      # noqa: E402
import difflib                       # noqa: E402
import json                          # noqa: E402
import re                            # noqa: E402
import shutil                        # noqa: E402
import unicodedata                   # noqa: E402
import zipfile                       # noqa: E402
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR, InvalidOperation  # noqa: E402
from html.parser import HTMLParser   # noqa: E402
from pathlib import Path             # noqa: E402

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog
    import tkinter.font as tkfont
except ImportError:                  # lets the calculation core be imported/tested headless
    tk = ttk = filedialog = messagebox = simpledialog = tkfont = None

# --------------------------------------------------------------------------------------
# 2. STATUTORY PARAMETERS
# --------------------------------------------------------------------------------------
EE_RATE = Decimal("0.12")            # employee share, on EPF wages
ER_TOTAL_RATE = Decimal("0.12")      # employer share (EPS + EPF difference), on EPF wages
EPS_RATE = Decimal("0.0833")         # pension share, on EPS wages (rounded to nearest rupee)
EDLI_RATE = Decimal("0.005")         # A/c 21 on EDLI wages
ADMIN_RATE = Decimal("0.005")        # A/c 02 on EPF wages, min Rs 500 (Rs 75 if no contributory member)
ADMIN_MIN = 500
ADMIN_MIN_NIL = 75
FIRST_SUPPORTED = "2026-10"          # wage months from Oct-2026 (ceiling Rs 25,000)

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def rnd(x):
    """Round half-up to a whole rupee (what the EPFO portal / sample file does)."""
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ym_key(year, month):
    return "%04d-%02d" % (year, month)


def ceiling_for(year, month):
    """EPF/EPS/EDLI wage ceiling: Rs 25,000 from Oct-2026 (S.O. 5109(E), effective 17-Sep-2026)."""
    return 25000 if ym_key(year, month) >= FIRST_SUPPORTED else 15000


# --------------------------------------------------------------------------------------
# 3. FIELD DEFINITIONS AND HEADER GUESSING
# --------------------------------------------------------------------------------------
# key, label, required?, exact synonyms (normalised), "contains" tokens, disqualifying tokens
FIELDS = [
    ("uan", "UAN", False,
     ["uan", "uanno", "uannumber", "pfuan", "uanpf", "uannos", "universalaccountnumber", "pfno", "pfnumber"],
     ["uan"], []),
    ("name", "Member name", True,
     ["name", "membername", "employeename", "nameofemployee", "nameofworker", "workername",
      "empname", "nameofthemember", "employee", "nameofemp", "nameofworkman"],
     ["employeename", "nameofemployee", "membername", "nameofworker", "workername", "empname",
      "nameofworkman"],
     ["father", "husband", "spouse", "guardian", "nominee", "relation", "mother", "contractor", "principal"]),
    ("present", "Present days", False,
     ["presentdays", "dayspresent", "daysworked", "workeddays", "totalpresent", "presentday",
      "paiddays", "dayspaid", "noofdayspresent", "noofdaysworked", "attendance",
      "totaldayspresent", "daysattended", "totaldaysworked", "noofdaysunitsworked", "totalpaiddays"],
     ["presentdays", "dayspresent", "daysworked", "dayspaid", "paiddays", "workeddays",
      "attendance", "unitsworked"], ["absent", "weekoff", "holiday", "overtime"]),
    ("ncp", "NCP days (if register has it)", False,
     ["ncpdays", "ncp", "lopdays", "lop", "lossofpaydays", "lossofpay", "unpaiddays",
      "nonpaiddays", "noofncpdays"],
     ["ncpdays", "lossofpay"], []),
    ("gross", "Gross wages (if not given = Basic + Overtime)", False,
     ["grosswages", "grosssalary", "gross", "grosspay", "grossearnings", "totalearnings",
      "totalwages", "grossamount", "earnedgross", "grossearned", "totalsalary", "grosstotal",
      "totalearning", "grosswage", "totalgross", "totalpayamount", "totalpay", "totalamount"],
     ["gross"], ["deduction", "fixed", "ctc"]),
    ("epf", "EPF wages (Basic / Basic+DA)", False,
     ["epfwages", "pfwages", "pfwage", "epfwage", "pfsalary", "pfbasic", "wagesforpf",
      "pfwagesearned", "basicda", "basicplusda", "pfgross", "pfapplicablewages", "pfwagesamount",
      "basicanddearnessallowance", "epfsalary", "pfearnings", "basicwages", "basicpay",
      "basicsalary", "basicpayable", "basic", "basicwage", "basicearned"],
     ["epfwage", "pfwage", "wagesforpf", "pfapplicable"], []),
    ("da", "DA (added to EPF wages)", False,
     ["da", "dearnessallowance", "dearnessallowances", "dearness", "dapayable"],
     ["dearness"], []),
    ("rate", "Daily wage rate (if given)", False,
     ["rate", "dailyrate", "perdayrate", "wagerate", "rateperday", "dailywagerate", "dailywages", "perdaywage"],
     ["dailyrate", "perdayrate", "rateperday", "wagerate"], ["epf", "pf", "esi", "total", "ot", "overtime"]),
    ("ot", "Overtime wages (added to gross)", False,
     ["overtime", "overtimewages", "otwages", "otamount", "overtimeamount", "ot", "otpay", "overtimepay", "overtimeearning",
      "overtimeearnings", "overtimewage", "otearnings", "otearning", "overtimepayment"],
     ["overtime", "otwage", "otamount"], ["hours", "hrs", "rate", "days"]),
    ("ee", "PF deducted in register (cross-check)", False,
     ["epfcontriremitted", "employeepf", "eeshare", "pfemployee", "employeeshare",
      "employeepfcontribution", "epfcontribution", "epfemployee", "pfemployeeshare", "eepf",
      "employeepfshare", "pf12", "epf12onbasic", "pfdeduction", "pf", "epf", "deductionpf", "epf12", "pfdeducted",
      "providentfund"],
     ["employeepf", "employeeshare", "eeshare", "pfemployee", "epfcontri", "pfdeduction", "epf12onbasic", "epf12on"],
     ["employer", "eps", "diff", "wage", "no"]),
    ("refund", "Refund of advances", False,
     ["refundofadvances", "refundofadvance", "refund", "advancerefund", "refundadvance"],
     ["refundofadvance"], []),
]
FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABEL = {f[0]: f[1] for f in FIELDS}
NOT_MAPPED = "-- not in register --"


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s if s is not None else "").lower())


def col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def score_header_cell(text):
    n = norm(text)
    if not n:
        return 0
    for key, _l, _r, exact, contains, neg in FIELDS:
        if n in exact:
            return 2
    for key, _l, _r, exact, contains, neg in FIELDS:
        if any(t in n for t in contains) and not any(x in n for x in neg):
            return 1
    return 0


def detect_header_row(rows, scan=40):
    best, best_i = 0, 0
    for i, row in enumerate(rows[:scan]):
        sc = sum(score_header_cell(c) for c in row if isinstance(c, str) and c.strip())
        if sc > best:
            best, best_i = sc, i
    return best_i if best >= 3 else 0


def detect_header_span(rows, h):
    """2 when the row under the header is a sub-heading row (text only), else 1."""
    if h + 1 >= len(rows):
        return 1
    nxt = [c for c in rows[h + 1] if c is not None and str(c).strip() != ""]
    if len(nxt) >= 2 and all(isinstance(c, str) and not re.fullmatch(r"[\d.,\s-]+", c) for c in nxt):
        return 2
    return 1


def build_headers(rows, h, span):
    """Header text per column; a second header row is appended to the first."""
    if not rows or h >= len(rows):
        return []
    width = len(rows[h])
    out = []
    for i in range(width):
        parts = []
        for r in range(h, min(h + span, len(rows))):
            c = rows[r][i] if i < len(rows[r]) else None
            if c is not None and str(c).strip() != "":
                parts.append(str(c).strip().replace("\n", " "))
        out.append(" ".join(parts) if parts else "(col %s)" % col_letter(i))
    return out


def trim_to_data(rows, h):
    """Drop empty columns on the right (sheets padded to 16,383 columns, stray cells above the header)."""
    last = 0
    for k, r in enumerate(rows[h:]):
        for i in range(len(r) - 1, last, -1):
            v = r[i]
            if v is None or (k == 0 and not isinstance(v, str)):   # stray number on the header row (e.g. cell XFC3)
                continue
            if v is not None:
                last = max(last, i)
                break
    return [r[:last + 1] for r in rows]


HEADER_VOCAB = sorted(set("""
present days day paid worked working attendance attended name member employee employees worker workman gross wages wage
salary pay payable earnings earned earning total basic dearness allowance allowances deduction deductions provident fund
contribution employer employee share remitted refund advances advance overtime net payment amount number account universal
leave absent unpaid loss weekly holiday sl serial code designation department father husband
""".split()))


KNOWN_SHORT = {"net", "pay", "uan", "ncp", "epf", "eps", "edli", "esi", "esic", "da", "pf", "ee", "er", "lop", "no", "of", "the",
               "for", "and", "sr", "ot", "hra", "rs", "wk", "off", "the", "sal", "emp", "ctc", "bank", "date", "week", "rate"}
KNOWN_WORDS = set(HEADER_VOCAB) | KNOWN_SHORT | {"employer", "employers"}
CORRECT_TO = [w for w in HEADER_VOCAB if len(w) >= 3 and w not in ("employer", "employers")]


def fix_header(h):
    """Correct spelling / typing slips in a column heading ('Prensent Days' -> 'Present Days')."""
    s = str(h if h is not None else "")
    def one(m):
        w = m.group(0)
        lw = w.lower()
        if len(w) < 3 or lw in KNOWN_WORDS:
            return w
        hit = difflib.get_close_matches(lw, CORRECT_TO, n=1, cutoff=0.8 if len(w) <= 4 else 0.76)
        return hit[0] if hit else w
    return re.sub(r"[A-Za-z]+", one, s)


def guess_mapping(headers):
    """headers: list of header strings -> {field_key: column index}"""
    normed = [norm(fix_header(h)) for h in headers]
    used, mapping = set(), {}
    for key, _label, _req, exact, contains, neg in FIELDS:
        best, best_i = 0, None
        for i, n in enumerate(normed):
            if i in used or not n or n.startswith("col") and n[3:].isalpha() and len(n) <= 6:
                continue
            if any(x in n for x in neg) and n not in exact:
                continue
            sc = 0
            if n in exact:
                sc = 3
            elif len(n) >= 4 and any(t in n for t in contains):
                sc = 1
                if key == "gross" and "earn" in n:
                    sc += 1
            elif len(n) >= 6 and any(len(x) >= 6 and difflib.SequenceMatcher(None, n, x).ratio() >= 0.86 for x in exact):
                sc = 2                              # near-miss spelling of a known heading
            if sc > best:
                best, best_i = sc, i
        if best_i is not None:
            mapping[key] = best_i
            used.add(best_i)
    return mapping


# --------------------------------------------------------------------------------------
# 4. READING THE WAGE REGISTER
# --------------------------------------------------------------------------------------
class _HTMLTables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell, self._in = [], None, None, False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell, self._in = [], True

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._in:
            if self._row is not None:
                self._row.append("".join(self._cell).strip() or None)
            self._in = False
        elif tag == "tr" and self._row is not None:
            if any(c is not None for c in self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._in:
            self._cell.append(data)


def _sniff(path):
    with open(path, "rb") as fh:
        head = fh.read(2048)
    if head[:2] == b"PK":
        return "xlsx"
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "xls"
    low = head.lstrip().lower()
    if low.startswith(b"<") and (b"<table" in low or b"<html" in low or b"<!doctype" in low or b"<?xml" in low):
        return "html"
    return "csv"


def _read_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "ignore")


def list_sheets(path):
    kind = _sniff(path)
    if kind == "xls":
        return xlrd.open_workbook(path, on_demand=True).sheet_names()
    if kind == "xlsx":
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        names = wb.sheetnames
        wb.close()
        return names
    return ["Sheet1"]


def _clean_cell(v):
    if isinstance(v, str):
        v = v.strip()
        return v if v != "" else None
    return v


def read_rows(path, sheet=None):
    """Sheet as a list of rows (python values, None for blanks), trailing empty rows/columns trimmed."""
    kind = _sniff(path)
    rows = []
    if kind == "xls":
        wb = xlrd.open_workbook(path)
        sh = wb.sheet_by_name(sheet) if sheet else wb.sheet_by_index(0)
        for r in range(sh.nrows):
            out = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                    out.append(None)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        out.append(xlrd.xldate_as_datetime(cell.value, wb.datemode).strftime("%d-%m-%Y"))
                    except Exception:
                        out.append(cell.value)
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    out.append(bool(cell.value))
                else:
                    out.append(_clean_cell(cell.value))
            rows.append(out)
    elif kind == "xlsx":
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        for row in ws.iter_rows(values_only=True):
            r = [_clean_cell(v) for v in row]
            while r and r[-1] is None:             # sheets padded to 16,383 columns
                r.pop()
            rows.append(r)
        wb.close()
    elif kind == "html":
        p = _HTMLTables()
        p.feed(_read_text(path))
        rows = p.rows
    else:
        text = _read_text(path)
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        for r in csv.reader(text.splitlines(), dialect):
            rows.append([_clean_cell(c) for c in r])
    while rows and all(c is None for c in rows[-1]):
        rows.pop()
    width = max((len(r) for r in rows), default=0)
    return [r + [None] * (width - len(r)) for r in rows]


# --------------------------------------------------------------------------------------
# 5. VALUE CLEAN-UP HELPERS
# --------------------------------------------------------------------------------------
def to_dec(v):
    """Blank -> None; number/text -> Decimal; junk -> ValueError."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    s = str(v).strip().replace(",", "").replace("\u20b9", "").replace("Rs.", "").replace("Rs", "").strip()
    if s in ("", "-", "--", "NA", "N/A", "NIL", "Nil", "nil", "na", "n/a"):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(s)


def clean_uan(v):
    """-> (uan string or '', problem text or '')"""
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return "", "UAN missing"
    if isinstance(v, float):
        v = int(v)
    s = str(v).strip().replace("'", "").replace(" ", "").replace("-", "")
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    if re.fullmatch(r"\d+(\.\d+)?[eE]\+?\d+", s):
        try:
            s = str(int(Decimal(s)))
        except Exception:
            pass
    if not s or s in ("0", "NA", "na", "N/A"):
        return "", "UAN missing"
    if not re.fullmatch(r"\d{12}", s):
        return s, "UAN '%s' is not a 12-digit number" % s
    return s, ""


def clean_name(v):
    s = unicodedata.normalize("NFKD", str(v if v is not None else "")).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z .]", " ", s).upper()
    s = re.sub(r"\s+", " ", s).strip()
    return s[:85]


def name_key(v):
    """Order-insensitive key used to match a register name with the employee master."""
    s = unicodedata.normalize("NFKD", str(v if v is not None else "")).encode("ascii", "ignore").decode().upper()
    return " ".join(sorted(re.sub(r"[^A-Z ]", " ", s).split()))


# --------------------------------------------------------------------------------------
# 6. BUILDING AND VALIDATING ECR ROWS
# --------------------------------------------------------------------------------------
def extract_records(rows, data_start, mapping, file_no=1, multi=False):
    """Member records from the sheet rows below the header. Returns (records, skipped_count)."""
    recs, skipped = [], 0
    for ridx in range(data_start, len(rows)):
        row = rows[ridx]

        def cell(key):
            i = mapping.get(key)
            return row[i] if i is not None and i < len(row) else None

        if all(c is None for c in row):
            skipped += 1
            continue
        uan_raw, name_raw = cell("uan"), cell("name")
        nm = norm(name_raw)
        if nm == "" or nm.startswith(("total", "grandtotal", "subtotal", "noofperson", "noofemployee", "noofworker", "numberof", "grandtot")):
            skipped += 1                         # blank-name rows, totals, rate rows, notes
            continue
        if uan_raw is not None and norm(uan_raw).startswith("total"):
            skipped += 1
            continue
        rec = {"src_row": ridx + 1, "ovr": {}, "uan": uan_raw, "name": name_raw, "parse_errors": [],
               "key": "%d:%d" % (file_no, ridx + 1),
               "src_label": ("File %d row %d" if multi else "row %d") % ((file_no, ridx + 1) if multi else (ridx + 1,))}
        for key in ("gross", "epf", "da", "ot", "rate", "ee", "present", "ncp", "refund"):
            try:
                rec[key] = to_dec(cell(key))
            except ValueError as bad:
                rec[key] = None
                rec["parse_errors"].append("Invalid number '%s' in %s" % (bad, FIELD_LABEL[key]))
        rec["ee_mapped"] = "ee" in mapping
        rec["gross_mapped"] = "gross" in mapping
        no_numbers = all(rec[k] is None for k in ("gross", "epf", "present", "ncp"))
        if no_numbers and not rec["parse_errors"] and clean_uan(uan_raw)[0] == "":
            skipped += 1                         # notes such as "NEW JOINING ... UAN NO ..."
            continue
        recs.append(rec)
    return recs, skipped


def compute_row(rec, cfg):
    """Apply EPFO rules to one record. Returns the ECR row dict (with issues)."""
    year, month = cfg["year"], cfg["month"]
    dim = calendar.monthrange(year, month)[1]
    ceiling = ceiling_for(year, month)
    ov = rec["ovr"]
    issues = []

    def get(k):
        return ov[k] if k in ov else rec.get(k)

    def err(t): issues.append(("E", t))
    def warn(t): issues.append(("W", t))
    def info(t): issues.append(("I", t))

    for t in rec.get("parse_errors", []):
        err(t)

    name = clean_name(get("name"))
    if not name:
        err("Member name missing")
    elif name != str(get("name") or "").strip().upper():
        info("Name cleaned of special characters")

    # ---- UAN (register -> employee master by name)
    uan, problem = clean_uan(get("uan"))
    nonmember = False
    master_hits = cfg["master_by_name"].get(name_key(get("name")), set())
    if problem == "UAN missing":
        if len(master_hits) == 1:
            uan, problem = next(iter(master_hits)), ""
            info("UAN taken from employee master")
        elif len(master_hits) > 1:
            err("Several UANs in master for this name - type the right UAN")
            problem = ""
        else:
            ee_reg = get("ee")
            if rec.get("ee_mapped") and (ee_reg is None or ee_reg == 0) and "uan" not in ov:
                nonmember = True
                problem = ""
                info("No UAN and no PF deducted in register - treated as non-member, left out")
            else:
                err("UAN missing and not found in employee master - type the UAN in the UAN cell")
                problem = ""
    elif problem == "" and master_hits and uan not in master_hits and len(master_hits) == 1:
        warn("Employee master has a different UAN (%s) for this name" % next(iter(master_hits)))
    if problem:
        err(problem)
    mname = cfg.get("master_names", {}).get(uan) if uan else None
    if mname and name and name_key(mname) != name_key(name):
        close = difflib.SequenceMatcher(None, name_key(mname), name_key(name)).ratio()
        if close >= 0.8:
            info("Name corrected to match earlier ECR (%s -> %s)" % (name, clean_name(mname)))
            name = clean_name(mname)
        else:
            warn("Name differs from earlier ECR for this UAN (%s)" % clean_name(mname))

    gross = get("gross")
    epf_in = get("epf")
    if epf_in is not None:
        epf_in = epf_in + (get("da") or Decimal(0))
    if gross is None and epf_in is None:
        err("Gross wages missing")
        gross = Decimal(0)
    elif gross is None:
        gross = epf_in + (get("ot") or Decimal(0))
        if rec.get("gross_mapped"):
            warn("Gross wages blank - taken as Basic + Overtime")
    gross = rnd(gross)
    if gross < 0:
        err("Negative gross wages")
        gross = 0
    epf_base = rnd(epf_in) if epf_in is not None else gross
    if epf_base > gross:
        err("EPF wages (%d) exceed gross wages (%d)" % (epf_base, gross))

    # ---- wages restricted to the ceiling (strictly on ceiling, never on actual wages)
    if gross == 0 or epf_base <= 0:
        epf = 0
    else:
        epf = min(epf_base, ceiling)
        if epf < epf_base:
            info("Wages restricted to ceiling (%d -> %d)" % (epf_base, epf))
    if gross > 0 and epf == 0:
        warn("EPF wages are zero although gross wages are paid")

    exempt = (ov["eps_exempt"] if "eps_exempt" in ov else (uan in cfg["exempt"] if uan else False))
    eps_w = 0 if (epf == 0 or exempt) else epf
    edli = epf

    # ---- contributions
    ee = rnd(Decimal(epf) * EE_RATE)
    eps_amt = rnd(Decimal(eps_w) * EPS_RATE)
    er = rnd(Decimal(epf) * ER_TOTAL_RATE) - eps_amt
    ee_reg = get("ee")
    if ee_reg is not None and ee_reg != 0 and abs(rnd(ee_reg) - ee) > 1:
        warn("PF in register %d differs from calculated %d (on wages restricted to ceiling)" % (rnd(ee_reg), ee))

    # ---- NCP days
    present, ncp_in = get("present"), get("ncp")
    if gross == 0:
        ncp = dim
        info("Zero wages - NCP set to %d (days in month)" % dim)
    elif ncp_in is not None:
        ncp = rnd(ncp_in)
        if ncp != ncp_in:
            warn("NCP days had decimals - rounded")
    elif present is not None:
        raw = Decimal(cfg["working_days"]) - present
        if present > dim:
            warn("Present days (%s) exceed days in month" % present)
        if raw < 0:
            raw = Decimal(0)
        mode = {"up": ROUND_CEILING, "down": ROUND_FLOOR}.get(cfg["ncp_round"], ROUND_HALF_UP)
        ncp = int(raw.quantize(Decimal("1"), rounding=mode))
        if raw != ncp:
            warn("Part-day attendance (%s present) - NCP rounded to %d" % (present, ncp))
        if present == 0:
            warn("Present days is 0 but wages are paid")
    else:
        ncp = 0
        err("Present days / NCP days not available")
    if gross > 0 and ncp >= dim:
        err("NCP days (%d) must be less than days in month (%d) when wages are paid" % (ncp, dim))
    if ncp < 0:
        err("NCP days negative")

    refund = get("refund")
    refund = rnd(refund) if refund is not None else 0

    return {
        "src_row": rec["src_row"], "src": rec.get("src_label", "row %d" % rec["src_row"]),
        "uan": uan, "name": name, "present": present,
        "gross": gross, "epf": epf, "eps_w": eps_w, "edli": edli, "ee": ee, "eps": eps_amt,
        "rate": get("rate"), "basic": int(min(epf_base, gross)) if gross > 0 else 0, "other": int(max(gross - epf_base, 0)) if gross > 0 else 0,
        "er": er, "ncp": ncp, "refund": refund, "issues": issues, "exempt": bool(exempt),
        "excluded": bool(ov.get("excluded")) or nonmember, "nonmember": nonmember,
    }


def build_rows(recs, cfg):
    rows = [compute_row(r, cfg) for r in recs]
    seen = {}
    for r in rows:
        if r["excluded"] or not r["uan"]:
            continue
        if r["uan"] in seen:
            r["issues"].append(("E", "Duplicate UAN (also at %s)" % seen[r["uan"]]))
        else:
            seen[r["uan"]] = r["src"]
    if cfg.get("skip_zero"):
        for r in rows:
            if r["gross"] == 0 and not r["excluded"]:
                r["excluded"] = True
                r["issues"].append(("I", "Zero-wage member left out"))
    for r in rows:
        r["level"] = "E" if any(l == "E" for l, _ in r["issues"]) else \
                     "W" if any(l == "W" for l, _ in r["issues"]) else ""
        if r["excluded"]:
            r["level"] = ""
    return rows


def summarize(rows):
    live = [r for r in rows if not r["excluded"]]
    s = {k: sum(r[k] for r in live) for k in ("gross", "epf", "eps_w", "edli", "ee", "eps", "er", "refund")}
    s["members"] = len(live)
    s["errors"] = sum(1 for r in live if r["level"] == "E")
    s["warnings"] = sum(1 for r in live if r["level"] == "W")
    s["left_out"] = len(rows) - len(live)
    contributory = sum(1 for r in live if r["epf"] > 0)
    admin = rnd(Decimal(s["epf"]) * ADMIN_RATE)
    admin = max(admin, ADMIN_MIN if contributory else ADMIN_MIN_NIL)
    s["ac01_ee"], s["ac01_er"] = s["ee"], s["er"]
    s["ac01"] = s["ee"] + s["er"]
    s["ac10"] = s["eps"]
    s["ac02"] = admin
    s["ac21"] = rnd(Decimal(s["edli"]) * EDLI_RATE)
    s["ac22"] = 0
    s["total"] = s["ac01"] + s["ac10"] + s["ac02"] + s["ac21"] + s["ac22"]
    return s


ECR_HEADERS = ["UAN", "MEMBER NAME", "GROSS WAGES", "EPF WAGES", "EPS WAGES", "EDLI WAGES",
               "EPF CONTRI REMITTED", "EPS CONTRI REMITTED", "EPF EPS DIFF REMITTED", "NCP DAYS",
               "REFUND OF ADVANCES"]


def ecr_values(r):
    return [r["uan"], r["name"], r["gross"], r["epf"], r["eps_w"], r["edli"],
            r["ee"], r["eps"], r["er"], r["ncp"], r["refund"]]


def ecr_text(rows):
    """Exact EPFO layout: 11 fields joined by #~#, CRLF between lines, no trailing line break."""
    return "\r\n".join("#~#".join(str(v) for v in ecr_values(r)) for r in rows)


def write_ecr_file(path, rows):
    data = ecr_text(rows).encode("utf-8")
    Path(path).write_bytes(data)
    zip_path = None
    if len(data) > 2 * 1024 * 1024:                       # portal limit 2 MB, else single-file ZIP
        zip_path = str(Path(path).with_suffix(".zip"))
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(path, arcname=Path(path).name)
    return len(data), zip_path


def write_excel(path, rows, all_rows, summary, meta):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ECRSheet_1"
    ws.append(ECR_HEADERS)
    for r in rows:
        ws.append(ecr_values(r))
    for c in ws[1]:
        c.font = openpyxl.styles.Font(bold=True)
    for col, w in zip("ABCDEFGHIJK", (16, 34, 13, 12, 12, 12, 20, 20, 22, 10, 18)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2, min_col=1, max_col=1):
        row[0].number_format = "@"
    ws.freeze_panes = "A2"

    wv = wb.create_sheet("Validation")
    wv.append(["Source", "UAN", "Member name", "In ECR file", "Level", "Remark"])
    for r in all_rows:
        for lvl, txt in r["issues"]:
            wv.append([r["src"], r["uan"], r["name"], "No" if r["excluded"] else "Yes",
                       {"E": "Error", "W": "Warning", "I": "Info"}[lvl], txt])
    for c in wv[1]:
        c.font = openpyxl.styles.Font(bold=True)
    for col, w in zip("ABCDEF", (18, 16, 32, 12, 9, 95)):
        wv.column_dimensions[col].width = w

    wsu = wb.create_sheet("Summary")
    lines = [("Client", meta.get("client", "")), ("Establishment code", meta.get("est", "")),
             ("Wage month", meta.get("period", "")), ("Members in file", summary["members"]),
             ("Gross wages", summary["gross"]), ("EPF wages", summary["epf"]),
             ("EPS wages", summary["eps_w"]), ("EDLI wages", summary["edli"]),
             ("", ""), ("Indicative challan (the portal computes the final amount)", ""),
             ("A/c 01 - Employee share (12%)", summary["ac01_ee"]),
             ("A/c 01 - Employer share (3.67%)", summary["ac01_er"]),
             ("A/c 10 - Pension (8.33%)", summary["ac10"]),
             ("A/c 02 - Admin charges (0.5%, min Rs 500)", summary["ac02"]),
             ("A/c 21 - EDLI (0.5%)", summary["ac21"]), ("A/c 22 - EDLI admin (nil)", summary["ac22"]),
             ("TOTAL", summary["total"])]
    for a, b in lines:
        wsu.append([a, b])
    wsu.column_dimensions["A"].width = 56
    wsu.column_dimensions["B"].width = 20
    wb.save(path)


# --------------------------------------------------------------------------------------
# 7. DATA FOLDER: clients, month folders, employee master, month state, backups
# --------------------------------------------------------------------------------------
DEFAULT_OPTIONS = {"working_days": 26, "ncp_round": "nearest", "skip_zero": False}


def app_settings_path():
    base = Path.home() / ".ecr_generator"
    try:
        base.mkdir(parents=True, exist_ok=True)
    except Exception:
        base = Path.cwd()
    return base / "settings.json"


def load_app_settings():
    try:
        return json.loads(app_settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_app_settings(d):
    try:
        app_settings_path().write_text(json.dumps(d, indent=2), encoding="utf-8")
    except Exception:
        pass


def default_data_root():
    """D:\\ECR_Generator_Data when a D: drive exists (keeps the C: drive free); otherwise Documents."""
    if os.name == "nt":
        for letter in ("D",):
            if os.path.exists(letter + ":\\"):
                return Path(letter + ":\\") / "ECR_Generator_Data"
    docs = Path.home() / "Documents"
    return (docs if docs.exists() else Path.home()) / "ECR_Generator_Data"


def on_system_drive(path):
    """True when `path` is on the Windows system drive (normally C:)."""
    if os.name != "nt":
        return False
    sysdrive = os.environ.get("SystemDrive", "C:").upper()
    return os.path.splitdrive(str(path))[0].upper() == sysdrive


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', "_", str(s)).strip(" .") or "Client"


class Store:
    """All files of the application live under one data folder."""

    def __init__(self, root):
        self.root = Path(root)
        self.clients_dir = self.root / "Clients"
        self.backups_dir = self.root / "Backups"
        for d in (self.clients_dir, self.backups_dir):
            d.mkdir(parents=True, exist_ok=True)

    def list_clients(self, active_only=False):
        names = sorted(p.name for p in self.clients_dir.iterdir() if p.is_dir())
        if active_only:
            names = [n for n in names if self.load_client(n).get("active", True)]
        return names

    def client_dir(self, name):
        return self.clients_dir / safe_name(name)

    def create_client(self, name):
        d = self.client_dir(name)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def month_dir(self, client, year, month, create=True):
        d = self.client_dir(client) / ("%04d-%02d %s" % (year, month, MONTHS[month - 1][:3]))
        if create:
            d.mkdir(parents=True, exist_ok=True)
        return d

    # ---- holiday calendar (shared by all employers)
    def load_calendar(self):
        try:
            c = json.loads((Path(self.root) / "calendar.json").read_text(encoding="utf-8"))
        except Exception:
            c = {}
        c.setdefault("weekly_off", 6)
        c.setdefault("holidays", {})
        c.setdefault("init", [])
        return c

    def save_calendar(self, cal):
        (Path(self.root) / "calendar.json").write_text(json.dumps(cal, indent=1, sort_keys=True), encoding="utf-8")

    # ---- client settings
    def load_client(self, name):
        try:
            return json.loads((self.client_dir(name) / "client.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_client(self, name, data):
        d = self.create_client(name)
        (d / "client.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    # ---- employee master  {uan: {"name":..., "non_eps": bool}}
    def load_master(self, name):
        try:
            return json.loads((self.client_dir(name) / "employee_master.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_master(self, name, master):
        d = self.create_client(name)
        (d / "employee_master.json").write_text(json.dumps(master, indent=1, sort_keys=True), encoding="utf-8")

    # ---- backup
    def make_backup(self, keep=30):
        """Zip the Clients folder (and app settings) into Backups/. Returns the zip path or None."""
        # PDFs (registers / slips) can be regenerated from the saved data, so they are left out - this keeps the backup fast and small
        files = [p for p in self.clients_dir.rglob("*") if p.is_file() and p.suffix.lower() != ".pdf"]
        if not files:
            return None
        olds = sorted(self.backups_dir.glob("ECR_Backup_*.zip"))
        if olds:                                         # nothing changed since the last backup -> no new zip
            try:
                newest = max(p.stat().st_mtime for p in files)
                sp0 = app_settings_path()
                if sp0.exists():
                    newest = max(newest, sp0.stat().st_mtime)
                if newest <= olds[-1].stat().st_mtime:
                    return olds[-1]
            except Exception:
                pass
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = self.backups_dir / ("ECR_Backup_%s.zip" % ts)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p, arcname=str(Path("Clients") / p.relative_to(self.clients_dir)))
            sp = app_settings_path()
            if sp.exists():
                z.write(sp, arcname="app_settings.json")
        old = sorted(self.backups_dir.glob("ECR_Backup_*.zip"))
        for p in old[:-keep]:
            try:
                p.unlink()
            except Exception:
                pass
        return target


# --------------------------------------------------------------------------------------
# 7b. EMPLOYER MASTER, PF-FORMAT EXCEL, FILE CHECK, MONTH COMPARISON, FILING STATUS
# --------------------------------------------------------------------------------------
EMPLOYER_FIELDS = ("est_code", "esic_code", "address", "owner", "employer", "pan", "lin", "contact", "phone", "email", "notes")


def est_code_problem(code):
    """PF establishment ID: 5 letters + 7 digits + 3 digits, e.g. GJVPR0012345000. Returns a message or ''."""
    c = re.sub(r"\s", "", str(code or "")).upper()
    if not c:
        return ""
    if not re.fullmatch(r"[A-Z]{5}\d{10}", c):
        return "Establishment ID normally has 15 characters: 5 letters + 10 digits (e.g. GJVPR0012345000)."
    return ""


def write_pf_excel(path, rows):
    """The standard PF layout - exactly the sheet the portal's sample uses: one sheet 'ECRSheet_1', 11 columns."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ECRSheet_1"
    ws.append(ECR_HEADERS)
    for r in rows:
        vals = ecr_values(r)
        ws.append([vals[0], vals[1]] + [float(v) if isinstance(v, Decimal) else v for v in vals[2:]])
    for c in ws[1]:
        c.font = openpyxl.styles.Font(bold=True)
    for col, w in zip("ABCDEFGHIJK", (16, 34, 13, 12, 12, 12, 20, 20, 22, 10, 18)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2, min_col=1, max_col=1):
        row[0].number_format = "@"
    ws.freeze_panes = "A2"
    wb.save(path)


def verify_ecr_file(path, expected_rows):
    """Read the saved text file back and re-check it. Returns (ok, message)."""
    try:
        raw = Path(path).read_bytes()
        text = raw.decode("utf-8")
    except Exception as exc:
        return False, "cannot read file back: %s" % exc
    if text.endswith("\n") or text.endswith("\r"):
        return False, "file ends with an extra line break"
    lines = text.split("\r\n")
    if len(lines) != len(expected_rows):
        return False, "%d lines found, %d expected" % (len(lines), len(expected_rows))
    seen = set()
    for i, ln in enumerate(lines, 1):
        f = ln.split("#~#")
        if len(f) != 11:
            return False, "line %d has %d fields (11 needed)" % (i, len(f))
        if not re.fullmatch(r"\d{12}", f[0]) or f[0] in seen:
            return False, "line %d: UAN invalid or duplicate" % i
        seen.add(f[0])
        if not all(re.fullmatch(r"\d+", x) for x in f[2:]):
            return False, "line %d: a wage / contribution field is not a whole number" % i
        if int(f[3]) > int(f[2]):
            return False, "line %d: EPF wages exceed gross wages" % i
    tot = sum(int(l.split("#~#")[6]) for l in lines)
    if tot != sum(int(r["ee"]) for r in expected_rows):
        return False, "employee-share total does not match the review grid"
    return True, "%d lines, 11 fields each, UANs unique, totals match" % len(lines)


def due_date_for(year, month):
    """PF dues and the ECR are due by the 15th of the following month."""
    y, m = (year + 1, 1) if month == 12 else (year, month + 1)
    return datetime.date(y, m, 15)


def write_month_summary(month_dir, rows, summary, extra=None):
    snap = {r["uan"]: [r["name"], int(r["epf"]), int(r["ncp"]), int(r["ee"])] for r in rows}
    data = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "members": summary["members"],
            "total": int(summary["total"]), "epf": int(summary["epf"]), "epf_wages": int(summary["epf"]),
            "ee": int(summary["ee"]), "er": int(summary["er"]), "eps": int(summary["eps"]),
            "ac02": int(summary["ac02"]), "ac21": int(summary["ac21"]), "members_snapshot": snap}
    data.update(extra or {})
    (Path(month_dir) / "ecr_summary.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


def read_month_summary(month_dir):
    try:
        return json.loads((Path(month_dir) / "ecr_summary.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def previous_summary(store, client, year, month):
    """Summary of the most recent EARLIER month of this client that has a generated ECR -> (label, data) or None."""
    best = None
    for p in store.client_dir(client).glob("[0-9][0-9][0-9][0-9]-[0-9][0-9] *"):
        try:
            y, m = int(p.name[:4]), int(p.name[5:7])
        except ValueError:
            continue
        if (y, m) < (year, month) and (best is None or (y, m) > best[0]):
            d = read_month_summary(p)
            if d:
                best = ((y, m), d)
    if best is None:
        return None
    return "%s %d" % (MONTHS[best[0][1] - 1], best[0][0]), best[1]


def compare_with_previous(rows, prev_data):
    cur = {r["uan"]: r for r in rows}
    old = prev_data.get("members_snapshot", {})
    joined = [(u, cur[u]["name"]) for u in cur if u not in old]
    left = [(u, old[u][0]) for u in old if u not in cur]
    changed = []
    for u in cur:
        if u in old and int(cur[u]["epf"]) != int(old[u][1]):
            changed.append((u, cur[u]["name"], old[u][1], int(cur[u]["epf"])))
    return {"joined": joined, "left": left, "changed": changed}


def filing_overview(store, year, month):
    """One line per active employer for the wage month: done / pending / overdue."""
    out, today = [], datetime.date.today()
    due = due_date_for(year, month)
    for name in store.list_clients(active_only=True):
        cd = store.load_client(name)
        d = read_month_summary(store.month_dir(name, year, month, create=False)) if store.month_dir(name, year, month, create=False).exists() else None
        if d:
            status = "Done"
        else:
            status = "OVERDUE" if today > due else "Pending"
        out.append({"client": name, "est": cd.get("est_code", ""), "status": status,
                    "members": d["members"] if d else "", "total": d["total"] if d else "",
                    "generated": d["generated"][:16].replace("T", " ") if d else "", "due": due})
    return out


# --------------------------------------------------------------------------------------
# 7c. v4: PF PAYMENT DATES, YEAR-END (3CD) REPORT, WAGE REGISTER / ATTENDANCE / SALARY SLIPS
# --------------------------------------------------------------------------------------
def parse_date_text(s):
    """DD-MM-YYYY / DD/MM/YYYY / DD.MM.YYYY / YYYY-MM-DD (also 2-digit years) -> datetime.date or None."""
    s = str(s or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2}|\d{4})", s)
        if not m:
            return None
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
    try:
        return datetime.date(y, mo, d)
    except ValueError:
        return None


def fmt_date(d):
    if isinstance(d, str):
        d = parse_date_text(d)
    return d.strftime("%d-%m-%Y") if d else ""


def fy_months(fy_start):
    """April of fy_start .. March of fy_start+1 as [(year, month), ...]."""
    return [(fy_start, m) for m in range(4, 13)] + [(fy_start + 1, m) for m in (1, 2, 3)]


def fy_of(year, month):
    return year if month >= 4 else year - 1


def fy_label(fy_start):
    return "%d-%02d" % (fy_start, (fy_start + 1) % 100)


def get_payment(client_data, year, month):
    return (client_data.get("payments") or {}).get(ym_key(year, month), {})


def set_payment(client_data, year, month, **kw):
    pay = client_data.setdefault("payments", {})
    rec = pay.setdefault(ym_key(year, month), {})
    for k, v in kw.items():
        if v in (None, ""):
            rec.pop(k, None)
        else:
            rec[k] = v
    if not rec:
        pay.pop(ym_key(year, month), None)


def month_figures(store, client, year, month):
    """What is known about one wage month of a client: from the ECR made in this program, else manual entries.
    -> dict(source, members, epf, ee, er_total, eps, er_diff, admin, edli, total, paid(date|None), members_ee{uan:(name, ee)})"""
    cd = store.load_client(client)
    pay = get_payment(cd, year, month)
    paid = parse_date_text(pay.get("paid"))
    mdir = store.month_dir(client, year, month, create=False)
    d = read_month_summary(mdir) if mdir.exists() else None
    out = {"paid": paid, "source": "none", "members": None, "epf": None, "ee": None, "er_total": None, "eps": None,
           "er_diff": None, "admin": None, "edli": None, "total": None, "members_ee": {}}
    if d:
        snap = d.get("members_snapshot", {})
        if "ee" in d and "er" in d and "eps" in d:
            out.update(source="ECR (this program)", members=d["members"], epf=d.get("epf_wages", d.get("epf")), ee=d["ee"],
                       eps=d["eps"], er_diff=d["er"], er_total=d["eps"] + d["er"], admin=d.get("ac02"),
                       edli=d.get("ac21"), total=d.get("total"))
        else:                                                    # older summary: derive from the member snapshot
            ee = sum(rnd(Decimal(int(v[1])) * EE_RATE) for v in snap.values())
            out.update(source="ECR (derived)", members=d["members"], epf=d.get("epf"), ee=ee, er_total=ee, total=d.get("total"))
        for u, v in snap.items():
            out["members_ee"][u] = (v[0], int(v[3]) if len(v) > 3 else rnd(Decimal(int(v[1])) * EE_RATE))
    elif pay.get("ee") is not None or pay.get("er") is not None:
        out.update(source="Manual entry", ee=pay.get("ee"), er_total=pay.get("er"))
    return out


def payment_verdict(due, paid, today=None):
    """-> (text, level)  level: ok / bad / warn"""
    today = today or datetime.date.today()
    if paid is None:
        return ("Payment date not entered" + (" (due date over)" if today > due else ""), "warn")
    if paid <= due:
        return ("Within due date", "ok")
    return ("LATE by %d day(s)" % (paid - due).days, "bad")


def year_end_data(store, client, fy_start, itr_due):
    rows, matrix = [], {}
    today = datetime.date.today()
    for (y, m) in fy_months(fy_start):
        f = month_figures(store, client, y, m)
        due = due_date_for(y, m)
        emp_txt, emp_lvl = payment_verdict(due, f["paid"], today)
        if f["paid"] is None:
            er_txt, er_lvl = emp_txt, "warn"
        else:
            er_txt, er_lvl = (("Paid on/before ITR due date", "ok") if f["paid"] <= itr_due else ("Paid after ITR due date", "bad"))
        if f["source"] == "none":
            note = "No ECR in this program and no manual entry"
        else:
            note = ""
        rows.append(dict(f, year=y, month=m, label="%s %d" % (MONTHS[m - 1][:3], y), due=due, emp_txt=emp_txt, emp_lvl=emp_lvl,
                         er_txt=er_txt, er_lvl=er_lvl, delay=((f["paid"] - due).days if f["paid"] else None), note=note))
        for u, (nm, ee) in f["members_ee"].items():
            e = matrix.setdefault(u, {"name": nm, "m": {}})
            e["name"] = nm
            e["m"][(y, m)] = ee
    return rows, matrix


def write_year_end_report(path, client, est, fy_start, rows, matrix, itr_due, address=""):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PF summary FY " + fy_label(fy_start)
    B = openpyxl.styles.Font(bold=True)
    fill = lambda c: openpyxl.styles.PatternFill("solid", start_color=c, end_color=c)
    G, R, Y, H = fill("D9F2E0"), fill("FAD4D8"), fill("FFF2C2"), fill("1B2A49")
    thin = openpyxl.styles.Side(style="thin", color="BBBBBB")
    box = openpyxl.styles.Border(left=thin, right=thin, top=thin, bottom=thin)
    ws["A1"] = "PROVIDENT FUND - YEAR-END REPORT FOR TAX AUDIT (Form 3CD clause 20(b) / 26)"
    ws["A1"].font = openpyxl.styles.Font(bold=True, size=14)
    ws["A2"], ws["B2"] = "Employer", client
    ws["A3"], ws["B3"] = "PF Establishment ID", est
    ws["A4"], ws["B4"] = "Financial year", "%s  (April %d to March %d)" % (fy_label(fy_start), fy_start, fy_start + 1)
    ws["A5"], ws["B5"] = "ITR due date used for employer share", fmt_date(itr_due)
    for r in range(2, 6):
        ws.cell(r, 1).font = B
    heads = ["Wage month", "Source of figures", "Members", "EPF wages", "Employee contribution (PF deducted)",
             "Employer contribution (EPF 3.67% + EPS 8.33%)", "of which EPS (A/c 10)", "Admin A/c 02 (employer)", "EDLI A/c 21 (employer)",
             "Due date (15th of next month)", "Date of payment", "Delay (days)",
             "Employee share - paid within due date? [s.36(1)(va)]", "Employer share - paid by ITR due date? [s.43B(b)]", "Remark"]
    hr = 7
    for j, h in enumerate(heads, 1):
        c = ws.cell(hr, j, h)
        c.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
        c.fill = H
        c.alignment = openpyxl.styles.Alignment(wrap_text=True, vertical="center", horizontal="center")
        c.border = box
    ws.row_dimensions[hr].height = 62
    tot = dict(ee=0, er=0, eps=0, ee_ok=0, ee_bad=0, ee_unk=0, er_ok=0, er_bad=0, er_unk=0)
    lvlfill = {"ok": G, "bad": R, "warn": Y}
    r = hr
    for x in rows:
        r += 1
        vals = [x["label"], x["source"] if x["source"] != "none" else "-", x["members"], x["epf"], x["ee"], x["er_total"], x["eps"],
                x["admin"], x["edli"], fmt_date(x["due"]), fmt_date(x["paid"]) if x["paid"] else "", x["delay"],
                x["emp_txt"], x["er_txt"], x["note"]]
        for j, v in enumerate(vals, 1):
            c = ws.cell(r, j, v)
            c.border = box
            if j in (4, 5, 6, 7, 8, 9) and v is not None:
                c.number_format = "#,##0"
        ws.cell(r, 13).fill = lvlfill[x["emp_lvl"]]
        ws.cell(r, 14).fill = lvlfill[x["er_lvl"]]
        if x["ee"] is not None:
            tot["ee"] += x["ee"]
            tot[{"ok": "ee_ok", "bad": "ee_bad", "warn": "ee_unk"}[x["emp_lvl"]]] += x["ee"]
        if x["er_total"] is not None:
            tot["er"] += x["er_total"]
            tot[{"ok": "er_ok", "bad": "er_bad", "warn": "er_unk"}[x["er_lvl"]]] += x["er_total"]
        tot["eps"] += x["eps"] or 0
    r += 1
    ws.cell(r, 1, "TOTAL").font = B
    for j, k in ((5, "ee"), (6, "er"), (7, "eps")):
        c = ws.cell(r, j, tot[k])
        c.font = B
        c.number_format = "#,##0"
    r += 2
    notes = [
        ("Employee contribution paid within due date", tot["ee_ok"]),
        ("Employee contribution paid AFTER due date (examine for disallowance)", tot["ee_bad"]),
        ("Employee contribution - payment date not entered / unknown", tot["ee_unk"]),
        ("Employer contribution paid by ITR due date", tot["er_ok"]),
        ("Employer contribution paid AFTER ITR due date (examine)", tot["er_bad"]),
        ("Employer contribution - payment date not entered / unknown", tot["er_unk"]),
    ]
    ws.cell(r, 1, "Summary for the tax auditor").font = openpyxl.styles.Font(bold=True, size=12)
    for a, b in notes:
        r += 1
        ws.cell(r, 1, a)
        c = ws.cell(r, 5, b)
        c.number_format = "#,##0"
    r += 2
    for t in ("Employee contribution: allowed only if credited to the PF account on or before the due date under the PF Act (the 15th of the following month) - s.36(1)(va).",
              "Employer contribution: allowed if paid on or before the due date of filing the return of income - s.43B(b). Admin / EDLI charges are shown for information.",
              "Employer contribution = EPF share (3.67%) + EPS share (8.33%) as in the ECR. Payment dates are the dates entered by the user; verify against the PF challans.",
              "Check the due-date treatment (for example a 15th falling on a holiday) before relying on the status column."):
        ws.cell(r, 1, t).font = openpyxl.styles.Font(italic=True, color="555555")
        r += 1
    for col, w in zip("ABCDEFGHIJKLMNO", (12, 20, 9, 12, 18, 20, 13, 13, 13, 14, 14, 9, 26, 28, 34)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(hr + 1, 3)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)

    w2 = wb.create_sheet("Employee-wise PF deduction")
    months = fy_months(fy_start)
    w2.append(["UAN", "Member name"] + ["%s %d" % (MONTHS[m - 1][:3], y) for (y, m) in months] + ["Total"])
    for c in w2[1]:
        c.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
        c.fill = H
        c.alignment = openpyxl.styles.Alignment(horizontal="center", wrap_text=True)
    colsum = [0] * len(months)
    for u in sorted(matrix, key=lambda k: matrix[k]["name"]):
        e = matrix[u]
        vals = [e["m"].get(ym) for ym in months]
        w2.append([u, e["name"]] + vals + [sum(v for v in vals if v)])
        for i, v in enumerate(vals):
            colsum[i] += v or 0
    w2.append(["", "TOTAL"] + colsum + [sum(colsum)])
    for c in w2[w2.max_row]:
        c.font = B
    for row in w2.iter_rows(min_row=2, min_col=3):
        for c in row:
            c.number_format = "#,##0"
    for row in w2.iter_rows(min_row=2, max_col=1):
        row[0].number_format = "@"
    w2.column_dimensions["A"].width = 16
    w2.column_dimensions["B"].width = 34
    for i in range(3, 3 + len(months) + 1):
        w2.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 11
    w2.freeze_panes = "C2"
    wb.save(path)


# ---------------------------------------------------------------- documents: wage register, attendance register, salary slips
_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen",
         "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def amount_words(n):
    """Whole rupees in words, Indian system ('Twenty Three Thousand ... Only')."""
    n = int(n)
    if n == 0:
        return "Zero Rupees Only"

    def below1000(x):
        s = ""
        if x >= 100:
            s += _ONES[x // 100] + " Hundred "
            x %= 100
        if x >= 20:
            s += _TENS[x // 10] + " " + _ONES[x % 10]
        else:
            s += _ONES[x]
        return s.strip()
    parts = []
    for div, name in ((10 ** 7, "Crore"), (10 ** 5, "Lakh"), (1000, "Thousand")):
        if n >= div:
            parts.append(below1000(n // div) + " " + name)
            n %= div
    if n:
        parts.append(below1000(n))
    return "Rupees " + " ".join(parts) + " Only"


def present_shown(r, working_days):
    if r.get("present") is not None:
        return Decimal(r["present"])
    return max(Decimal(working_days) - Decimal(r["ncp"]), Decimal(0))


def _pd(x):
    return format(Decimal(x).normalize(), "f")


def doc_meta(client, est, address, year, month, working_days, ceiling, cd=None):
    cd = cd or {}
    return {"client": client, "est": est, "address": address, "year": year, "month": month, "period": "%s %d" % (MONTHS[month - 1], year),
            "dim": calendar.monthrange(year, month)[1], "wd": working_days, "ceiling": ceiling,
            "owner": cd.get("owner", ""), "employer": cd.get("employer", ""), "pan": cd.get("pan", ""), "lin": cd.get("lin", "")}


# ---------------------------------------------------------------- statutory registers (Form 13, Form 14, Form V)
import random as _random

NATIONAL_HOLIDAYS = {(1, 26): "Republic Day", (8, 15): "Independence Day", (10, 2): "Gandhi Jayanti"}
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DEFAULT_CAL = {"weekly_off": 6, "holidays": {}, "init": []}


def cal_ensure_year(cal, year):
    """Every year starts with the three national holidays; the rest is added by the user."""
    cal.setdefault("holidays", {})
    cal.setdefault("init", [])
    cal.setdefault("weekly_off", 6)
    if year not in cal["init"]:
        for (m, d), nm in NATIONAL_HOLIDAYS.items():
            cal["holidays"].setdefault(datetime.date(year, m, d).isoformat(), nm)
        cal["init"].append(year)
        return True
    return False


def month_calendar(cal, year, month):
    """-> list of day types for every day of the month: 'W' working, 'WO' weekly off, 'H' public holiday."""
    cal_ensure_year(cal, year)
    out = []
    for d in range(1, calendar.monthrange(year, month)[1] + 1):
        dt = datetime.date(year, month, d)
        if dt.weekday() == int(cal.get("weekly_off", 6)):
            out.append("WO")
        elif dt.isoformat() in cal["holidays"]:
            out.append("H")
        else:
            out.append("W")
    return out


def calendar_summary(cal, year, month):
    t = month_calendar(cal, year, month)
    return {"dim": len(t), "wo": t.count("WO"), "h": t.count("H"), "wd": t.count("W")}


def suggest_festival_holidays(year):
    """Optional help: Gujarat holidays from the 'holidays' package if it is installed. -> [(iso, name)]"""
    try:
        import holidays as _hol
        h = _hol.India(subdiv="GJ", years=year)
        skip = {datetime.date(year, m, d) for (m, d) in NATIONAL_HOLIDAYS}
        return [(d.isoformat(), n) for d, n in sorted(h.items()) if d not in skip]
    except Exception:
        return []


def attendance_codes(key, cal_days, present, year, month, pattern=1):
    """Spread the client's present days at random over the working days (Sundays / holidays stay WO / H).
    The same employee, month and pattern number always give the same sheet. Half day = 'HD'."""
    rng = _random.Random("%s|%d-%d|%d" % (key, year, month, pattern))
    dim = len(cal_days)
    codes = ["WO" if t == "WO" else "H" if t == "H" else "A" for t in cal_days]
    present = max(Decimal(0), min(Decimal(present), Decimal(dim)))
    full = int(present)
    half = (present - full) > 0
    work = [i for i, t in enumerate(cal_days) if t == "W"]
    rng.shuffle(work)
    for i in work[:full]:
        codes[i] = "P"
    left = full - min(full, len(work))
    others = [i for i, t in enumerate(cal_days) if t != "W"]
    rng.shuffle(others)                                  # more days than working days: worked on a Sunday / holiday
    for i in others[:left]:
        codes[i] = "P"
    if half:
        pool = work[full:] + others[left:]
        if pool:
            codes[pool[0]] = "HD"
    return codes


def build_doc_rows(rows, meta, details, cal, pattern=1, paid_holiday=True):
    """One dict per employee with everything the three registers need - the same numbers go to PDF and Excel."""
    cal_days = month_calendar(cal, meta["year"], meta["month"])
    dim = len(cal_days)
    n_w, n_wo, n_h = cal_days.count("W"), cal_days.count("WO"), cal_days.count("H")
    out = []
    for i, r in enumerate(rows, 1):
        det = details.get(r["uan"], {}) if r["uan"] else {}
        pres = min(present_shown(r, meta["wd"]), Decimal(dim))
        codes = attendance_codes(r["uan"] or r["name"], cal_days, pres, meta["year"], meta["month"], pattern)
        worked = Decimal(codes.count("P")) + Decimal("0.5") * codes.count("HD")
        a_days = Decimal(codes.count("A")) + Decimal("0.5") * codes.count("HD")
        wo_left, h_left = codes.count("WO"), codes.count("H")
        phd_paid = h_left if (paid_holiday and worked > 0) else 0
        paid_days = worked + phd_paid
        basic = int(r["basic"])
        rate = Decimal(str(r["rate"])) if r.get("rate") else (Decimal(basic) / paid_days if paid_days > 0 else Decimal(0))
        epf = int(r["epf"])
        er13 = int(rnd(Decimal(epf) * Decimal("0.13")))
        out.append({
            "sr": i, "uan": r["uan"], "name": r["name"], "det": det, "codes": codes, "worked": worked, "lwp": a_days,
            "wod": n_w, "wof": wo_left, "phd": h_left, "prd": worked, "paid_days": paid_days, "phd_paid": phd_paid,
            "ncp": a_days, "dim": dim, "rate": rate.quantize(Decimal("0.01")), "basic": basic, "other": int(r["other"]),
            "gross": int(r["gross"]), "pf": int(r["ee"]), "net": int(r["gross"]) - int(r["ee"]), "epf": epf, "er13": er13,
            "ctc": int(r["gross"]) + er13, "festival": h_left, "weekly": wo_left,
            "man_paid": worked + h_left + wo_left})
    return out


def _f2(x):
    return "%.2f" % float(x)


def _dt(d):
    return datetime.date(d.year, d.month, 1)


def _period_texts(meta):
    y, m = meta["year"], meta["month"]
    a, b = datetime.date(y, m, 1), datetime.date(y, m, meta["dim"])
    return a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y")


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _rl_st():
    ss = getSampleStyleSheet()
    mk = lambda n, sz, **k: ParagraphStyle(n, parent=ss["Normal"], fontSize=sz, **{"leading": sz + 1.8, **k})
    return {"t": mk("t", 11.5, alignment=1, fontName="Helvetica-Bold"), "s": mk("s", 7.5, alignment=1),
            "n": mk("n", 7.5), "b": mk("b", 8, fontName="Helvetica-Bold"), "h": mk("h", 6.3, alignment=1, leading=7.4),
            "r": mk("r", 7, alignment=2), "c": mk("c", 7, alignment=1), "sm": mk("sm", 6.5), "big": mk("big", 10, fontName="Helvetica-Bold", alignment=1)}


def _kv(rows, widths, font=7, align_last="RIGHT", bold_last=False):
    t = Table(rows, colWidths=[w * cm for w in widths], rowHeights=None)
    sty = [("FONTSIZE", (0, 0), (-1, -1), font), ("TOPPADDING", (0, 0), (-1, -1), 0.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6),
           ("LEFTPADDING", (0, 0), (-1, -1), 1.5), ("RIGHTPADDING", (0, 0), (-1, -1), 1.5),
           ("ALIGN", (1, 0), (-1, -1), align_last), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    if bold_last:
        sty += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("LINEABOVE", (0, -1), (-1, -1), 0.4, rl_colors.black)]
    t.setStyle(TableStyle(sty))
    return t


def _pf_no(meta, det):
    return (meta["est"] + ("/" + det["pf_no"] if det.get("pf_no") else "")) if meta["est"] else det.get("pf_no", "")


def _doc_page(doc_obj, title_flow, landscape_=True):
    pass


def write_form13_pdf(path, docrows, meta, top_gap_cm=0):
    """Form 13 - Register of Wages, Overtime, Fine, Deduction for damage and Loss (Rule 29(1)(a) / 38(3))."""
    st = _rl_st()
    a, b = _period_texts(meta)
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=0.9 * cm, rightMargin=0.9 * cm,
                            topMargin=(top_gap_cm + 0.8) * cm, bottomMargin=1.1 * cm, title="Form 13 wage register " + meta["period"])
    flow = [Paragraph("Register of Wages, Overtime, Fine, Deduction for damage and Loss", st["t"]),
            Paragraph("Form 13 (see rules 29(1)(a) and 38(3)) / Form 1 (see rule 17 and 42(1), (2) and (3))", st["s"]), Spacer(1, 4)]
    hdr = Table([[Paragraph("Name of the Establishment: <b>%s</b>" % _esc(meta["client"]), st["n"]),
                  Paragraph("Name of the Employer: <b>%s</b>" % _esc(meta.get("employer", "")), st["n"])],
                 [Paragraph("Name of the Owner: <b>%s</b>" % _esc(meta.get("owner", "")), st["n"]),
                  Paragraph("PAN/TAN of the Employer: <b>%s</b>" % _esc(meta.get("pan", "")), st["n"])],
                 [Paragraph("Labour Identification Number (LIN): <b>%s</b>" % _esc(meta.get("lin", "")), st["n"]),
                  Paragraph("<b>Wage Period From : %s To : %s</b>" % (a, b), st["n"])]],
                colWidths=[14 * cm, 12.8 * cm])
    hdr.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    flow += [hdr, Spacer(1, 4)]
    H = lambda t: Paragraph(t, st["h"])
    heads = [H("Sr. No."), H("Employee Name / Emp. Id / Designation / Department"), H("Duration of Payment of Wages (Monthly / Fortnightly / Weekly / Daily)"),
             H("Wage Period From - To"), H("Total no. of days worked during the month"), H("Total OT (hours or piece)"), H("Rate of wages"),
             H("Nature of acts and omissions for which fine imposed with date"), H("Amt. of fine imposed"),
             H("Damage or loss caused to the employer by neglect or default of the employee"), H("Amount of deduction from wages"),
             H("Total amount of wages paid"), H("Date of Payment"), H("Attendance Date / Signature / Transfer")]
    nums = [H(x) for x in ("1", "2+3", "4", "5", "6", "7", "8+9+10+11", "12", "13", "14", "15", "16", "17", "18+19")]
    data = [heads, nums]
    widths = [0.8, 3.8, 1.5, 1.5, 2.4, 1.1, 3.9, 1.3, 1.1, 1.7, 3.0, 1.7, 1.4, 2.0]
    for d in docrows:
        det = d["det"]
        emp = Paragraph("<b>%s</b><br/>%s<br/>%s<br/>%s<br/>PF NO:- %s<br/>UAN NO :- %s" % (
            _esc(d["name"]), _esc(det.get("emp_id", "")), _esc(det.get("desig", "")), _esc(det.get("dept", "")),
            _esc(_pf_no(meta, det)), d["uan"]), st["sm"])
        days = _kv([["WOD", _f2(d["wod"])], ["WOF", _f2(d["wof"])], ["PHD", _f2(d["phd"])], ["PRD", _f2(d["prd"])], ["PL", ""], ["CL", ""],
                    ["SL", ""], ["NCP", _f2(d["ncp"])], ["Total", _f2(d["paid_days"])]], [1.0, 1.3], 7, bold_last=True)
        rate = _kv([["Basic+DA", _f2(d["rate"]), "{:,}".format(d["basic"])], ["HRA", "", ""], ["CONV", "", ""], ["EDU", "", ""], ["PERFO", "", ""],
                    ["OTHER", "", ""], ["BONUS", "", ""], ["LEAVE", "", ""], ["OT Earning", "", "{:,}".format(d["other"]) if d["other"] else ""],
                    ["Total", _f2(d["rate"]), "{:,}".format(d["gross"])]], [1.4, 1.1, 1.3], 7, bold_last=True)
        ded = _kv([["PF", "{:,}".format(d["pf"])], ["ESI", ""], ["PT", ""], ["LWF", ""], ["Tds", ""], ["Loan", ""], ["Adv.", ""], ["Oth.Ded", ""],
                   ["Canteen", ""], ["Total", "{:,}".format(d["pf"])]], [1.6, 1.3], 7, bold_last=True)
        data.append([str(d["sr"]), emp, "Daily", Paragraph("%s To %s" % (a, b), st["sm"]), days, "", rate, "", "", "", ded,
                     Paragraph("<b>{:,}</b>".format(d["net"]), st["big"]), "", ""])
    tot = lambda k: sum(x[k] for x in docrows)
    data.append(["", Paragraph("<b>TOTAL (%d employees)</b>" % len(docrows), st["n"]), "", "", "", "",
                 Paragraph("<b>Gross {:,}</b>".format(tot("gross")), st["r"]), "", "", "", Paragraph("<b>PF {:,}</b>".format(tot("pf")), st["r"]),
                 Paragraph("<b>{:,}</b>".format(tot("net")), st["big"]), "", ""])
    sc = 27.9 / sum(widths)
    t = Table(data, colWidths=[w * sc * cm for w in widths], repeatRows=2)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, rl_colors.HexColor("#666666")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 1), rl_colors.HexColor("#EEF2FA")), ("VALIGN", (0, 0), (-1, 1), "MIDDLE"),
                           ("FONTSIZE", (0, 0), (-1, -1), 7), ("FONTNAME", (0, 0), (-1, 1), "Helvetica"), ("ALIGN", (0, 2), (0, -1), "CENTER"),
                           ("ALIGN", (2, 2), (2, -1), "CENTER"), ("VALIGN", (11, 2), (11, -1), "MIDDLE"),
                           ("BACKGROUND", (0, -1), (-1, -1), rl_colors.HexColor("#F3F6FB"))]))
    flow.append(t)
    flow.append(Spacer(1, 8))
    ps = Table([[Paragraph("<b>PF Summary</b>", st["n"]), Paragraph("PF wages: <b>{:,}</b>".format(tot("epf")), st["n"]),
                 Paragraph("Employee 12%%: <b>{:,}</b>".format(tot("pf")), st["n"]),
                 Paragraph("Employer 13%% (incl. admin/EDLI): <b>{:,}</b>".format(tot("er13")), st["n"]),
                 Paragraph("No. of employees: <b>%d</b>" % len(docrows), st["n"]), Paragraph("For <b>%s</b>" % _esc(meta["client"]), st["r"])]],
               colWidths=[2.5 * cm, 5 * cm, 4.2 * cm, 6.2 * cm, 4 * cm, 5.9 * cm])
    ps.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, rl_colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    flow.append(KeepTogether([ps]))
    doc.build(flow, onFirstPage=_pg_footer("Form 13 - " + meta["period"]), onLaterPages=_pg_footer("Form 13 - " + meta["period"]))


def _pg_footer(txt):
    def f(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(rl_colors.HexColor("#555555"))
        canvas.drawString(doc.leftMargin, 0.5 * cm, txt)
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 0.5 * cm, "Page %d" % doc.page)
        canvas.restoreState()
    return f


def write_form14_pdf(path, docrows, meta, top_gap_cm=0):
    """Form 14 - Attendance Register (Muster Roll), rule 29(1)(b)."""
    st = _rl_st()
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=0.8 * cm, rightMargin=0.8 * cm,
                            topMargin=(top_gap_cm + 0.8) * cm, bottomMargin=1.1 * cm, title="Form 14 muster roll " + meta["period"])
    flow = [Paragraph("Form - 14", st["t"]), Paragraph("(see rule 29(1)(b))", st["s"]),
            Paragraph("<b>Attendance Register (Muster Roll)</b>", st["t"]), Spacer(1, 3)]
    top = Table([[Paragraph("Name And Address of Establishment: <b>%s</b>" % _esc(meta["client"]), st["n"]),
                  Paragraph("<b>Month :- %s</b>" % meta["period"], st["r"])],
                 [Paragraph(_esc(meta["address"]), st["n"]), ""]], colWidths=[20 * cm, 7.8 * cm])
    top.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    flow += [top, Spacer(1, 3)]
    H = lambda t: Paragraph(t, st["h"])
    # columns: 0 sr, 1 name block, 2 adolescent, 3 token, 4 period, 5..20 days (16), 21 worked, 22 lost, 23 other, 24 total1, 25 festival, 26 weekly, 27 paid, 28 rmks
    ND = 16
    widths = [0.7, 4.0, 1.5, 1.2, 1.2] + [0.56] * ND + [1.1, 1.6, 0.9, 1.1, 1.1, 1.1, 1.1, 1.0]
    ncol = len(widths)
    hdr1 = [H("Sr. No"), Paragraph("Name of worker<br/>Father/Husbands Name<br/>Date of appointment<br/>Occupation<br/>Alphabet Assigned", st["sm"]),
            H("Adolescent if certified as adult<br/>No. &amp; Date of certificate"), H("Token No. under Section 68"), H("Period of work")]
    hdr1 += [H("Daily attendance for the month of")] + [""] * (ND - 1)
    hdr1 += [H("Total no. of man day worked / Layoff"), H("Man days lost due to Strike / Layoff / Lockout / Leave with pay / LWP"), H("Any other person"),
             H("Total of 1,15 to Col.20"), H("No.of festival / National holiday paid for"), H("No. of weekly holidays (off) paid for"),
             H("Total Man days paid for*"), H("Rmks")]
    hdr2 = [""] * 5 + [H(str(i)) for i in range(1, 16)] + [""] + [""] * 8
    hdr3 = [""] * 5 + [H(str(i)) for i in range(16, 17 + 15)] + [""] * 8
    data = [hdr1, hdr2, hdr3]
    cmds = [("GRID", (0, 0), (-1, -1), 0.35, rl_colors.HexColor("#666666")), ("BACKGROUND", (0, 0), (-1, 2), rl_colors.HexColor("#EEF2FA")),
            ("SPAN", (5, 0), (5 + ND - 1, 0))]
    for c in list(range(0, 5)) + list(range(5 + ND, ncol)):
        cmds.append(("SPAN", (c, 0), (c, 2)))
    cmds += [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONTSIZE", (0, 0), (-1, -1), 6.5), ("ALIGN", (5, 1), (5 + ND - 1, -1), "CENTER"),
             ("LEFTPADDING", (0, 0), (-1, -1), 1.2), ("RIGHTPADDING", (0, 0), (-1, -1), 1.2), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]
    r0 = 3
    for d in docrows:
        det = d["det"]
        nm = Paragraph("<b>%s</b><br/>%s<br/>%s<br/>%s" % (_esc(d["name"]), _esc(det.get("father", "")),
                                                          _esc(det.get("emp_id", "")) + ("&nbsp;&nbsp;" if det.get("emp_id") else "") + _esc(det.get("doj", "")),
                                                          _esc(det.get("desig", ""))), st["sm"])
        lost = Paragraph("0.00<br/>0.00<br/>0.00<br/>0.00<br/><b>%s</b>" % _f2(d["lwp"]), ParagraphStyle("lost", parent=st["r"], fontSize=6, leading=6.9))
        cd = d["codes"]
        top_c = [_cell(cd[i]) if i < len(cd) else "" for i in range(0, 15)] + [""]
        bot_c = [_cell(cd[i]) if i < len(cd) else "" for i in range(15, 31)]
        data.append([str(d["sr"]), nm, "", "", ""] + top_c + [_f2(d["worked"]), lost, "", _f2(d["worked"]), _f2(d["festival"]), _f2(d["weekly"]),
                                                                _f2(d["man_paid"]), ""])
        data.append([""] * 5 + bot_c + [""] * 8)
        for c in list(range(0, 5)) + list(range(5 + ND, ncol)):
            cmds.append(("SPAN", (c, r0), (c, r0 + 1)))
        for half, row in ((cd[:15], r0), (cd[15:], r0 + 1)):
            for j, code in enumerate(half):
                col = 5 + j
                if code in ("WO", "H"):
                    cmds.append(("BACKGROUND", (col, row), (col, row), rl_colors.HexColor("#E6E6E6")))
                elif code == "P":
                    cmds.append(("BACKGROUND", (col, row), (col, row), rl_colors.HexColor("#F2FAF3")))
        cmds.append(("LINEBELOW", (0, r0 + 1), (-1, r0 + 1), 0.8, rl_colors.HexColor("#444444")))
        r0 += 2
    sc = 28.0 / sum(widths)
    rh = [None] * 3 + [0.72 * cm] * (len(data) - 3)
    t = Table(data, colWidths=[w * sc * cm for w in widths], repeatRows=3, rowHeights=rh)
    t.setStyle(TableStyle(cmds))
    flow.append(t)
    flow += [Spacer(1, 6), Paragraph("P = Present &nbsp; A = Absent &nbsp; WO = Weekly off &nbsp; H = Festival / National holiday &nbsp; 1/2 = Half day &nbsp;&nbsp;&nbsp;&nbsp; "
                                     "<b>For %s</b>" % _esc(meta["client"]), st["n"])]
    doc.build(flow, onFirstPage=_pg_footer("Form 14 - " + meta["period"]), onLaterPages=_pg_footer("Form 14 - " + meta["period"]))


def _cell(code):
    return {"HD": "1/2"}.get(code, code)


def _slip_block(d, meta, st):
    det = d["det"]
    mm = lambda v: "{:,}".format(int(v))
    box = Table([[Paragraph("<b>FORM V</b><br/>(See rule 43)<br/>WAGES SLIP", st["s"])]], colWidths=[18 * cm])
    out = [box, Paragraph("<b>%s</b>" % _esc(meta["client"]), st["n"])]
    if meta["address"]:
        out.append(Paragraph(_esc(meta["address"]), st["sm"]))
    out.append(Paragraph("<b>Salary Slip For The Month Of &nbsp; %s - %d</b>" % (MONTHS[meta["month"] - 1], meta["year"]), st["n"]))
    out.append(Spacer(1, 3))
    info = Table([[Paragraph("Emp.No.", st["n"]), ":-  " + det.get("emp_id", ""), Paragraph("PF No.", st["n"]), ":-  " + _pf_no(meta, det)],
                  [Paragraph("Emp. Name", st["n"]), Paragraph(":-  <b>%s</b>" % _esc(d["name"]), st["n"]), Paragraph("PF UAN", st["n"]), ":-  " + d["uan"]],
                  [Paragraph("Designation", st["n"]), ":-  " + det.get("desig", ""), Paragraph("ESI No.", st["n"]), ":-  " + det.get("esi_no", "")],
                  [Paragraph("Department", st["n"]), ":-  " + det.get("dept", ""), Paragraph("Bank Name", st["n"]), ":-  " + det.get("bank", "")],
                  [Paragraph("Date of Join", st["n"]), ":-  " + det.get("doj", ""), Paragraph("A/c No", st["n"]), ":-  " + det.get("acno", "")]],
                 colWidths=[2.2 * cm, 6.8 * cm, 2.2 * cm, 6.8 * cm])
    info.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, rl_colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 2),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    out.append(info)
    wk = _kv([["WAD", _f2(d["wod"])], ["WOD", _f2(d["wof"])], ["PHD", _f2(d["phd"])], ["PRD", _f2(d["prd"])], ["CL", "0.00"], ["PL", "0.00"],
              ["SL", "0.00"], ["LOP", _f2(d["lwp"])]], [1.1, 1.4], 8)
    earn = _kv([["Earnings", "Rate", "Payable"], ["BASIC", _f2(d["rate"]), mm(d["basic"])], ["DA", "0.00", "0"], ["HRA", "", ""], ["CONV", "", ""],
                ["EDU", "", ""], ["PERFOR", "", ""], ["OTHER", "", mm(d["other"]) if d["other"] else ""], ["BONUS", "", ""], ["LEAVE", "", ""]],
               [2.0, 1.8, 1.8], 8)
    ded = _kv([["Deduction", "Amount", "Employer Side"], ["P.F.", mm(d["pf"]), mm(d["er13"])], ["ESIC", "0", "0"], ["P.T.", "0", ""], ["I.T./TDS", "", ""],
               ["L.W.F", "", ""], ["Advance", "", ""], ["Loan Inst.", "", ""], ["Oth.Ded", "", ""]], [1.7, 1.6, 2.5], 8)
    for tb in (earn, ded):
        tb.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("LINEBELOW", (0, 0), (-1, 0), 0.4, rl_colors.black)]))
    body = Table([[Paragraph("<b>Working<br/>Details</b>", st["c"]), Paragraph("<b>EARNNING DETAILS</b>", st["c"]), Paragraph("<b>DEDUCTION DETAILS</b>", st["c"])],
                  [wk, earn, ded]], colWidths=[3.0 * cm, 7.0 * cm, 8.0 * cm])
    body.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, rl_colors.black), ("LINEAFTER", (0, 0), (1, -1), 0.4, rl_colors.black),
                              ("LINEBELOW", (0, 0), (-1, 0), 0.4, rl_colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out.append(body)
    tot = Table([[Paragraph("<b>TOTAL</b>", st["n"]), mm(d["dim"]) if False else "%.2f" % d["dim"], "Gross Income", _f2(d["rate"]), _f2(d["gross"]),
                  "Gross Ded.", _f2(d["pf"]), ""],
                 [Paragraph("Rupees", st["n"]), Paragraph("<i>%s</i>" % amount_words(d["net"]).replace("Rupees ", ""), st["sm"]), "", "", "", "Net Amount",
                  mm(d["net"]), mm(d["er13"])],
                 ["", "", "", "", "", "", "Monthly CTC", mm(d["ctc"])]],
                colWidths=[1.6 * cm, 1.4 * cm, 2.4 * cm, 2.2 * cm, 2.2 * cm, 2.6 * cm, 2.6 * cm, 3.0 * cm])
    tot.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, rl_colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8), ("SPAN", (1, 1), (4, 1)),
                             ("FONTNAME", (2, 0), (-1, 0), "Helvetica-Bold"), ("FONTNAME", (5, 1), (-1, 2), "Helvetica-Bold"),
                             ("LINEABOVE", (0, 1), (-1, 1), 0.4, rl_colors.black), ("ALIGN", (3, 0), (-1, -1), "RIGHT"), ("ALIGN", (5, 0), (5, -1), "LEFT"),
                             ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    out.append(tot)
    out.append(Paragraph("This is computer generated salary slip hence does not require a signature .", st["s"]))
    return out


def write_form5_pdf(path, docrows, meta, top_gap_cm=0, per_page=2):
    """Form V - Wages slip. Two slips on one A4 page (a single slip when one employee is given)."""
    st = _rl_st()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=(top_gap_cm + 1.0) * cm,
                            bottomMargin=1.0 * cm, title="Form V wage slips " + meta["period"])
    flow = []
    for i, d in enumerate(docrows):
        if i and i % per_page == 0:
            flow.append(PageBreak())
        elif i:
            flow += [Spacer(1, 8), HRFlowable(width="100%", thickness=0.8, dash=(6, 4), color=rl_colors.HexColor("#555555")), Spacer(1, 10)]
        flow.append(KeepTogether(_slip_block(d, meta, st)))
    doc.build(flow)


def _xl_head(ws, title, meta, ncols):
    ws.append([title])
    ws["A1"].font = openpyxl.styles.Font(bold=True, size=14)
    ws.append(["Establishment: %s   |   PF Establishment ID: %s   |   Month: %s" % (meta["client"], meta["est"], meta["period"])])
    ws.append([meta["address"]])
    ws.append([])


def _xl_finish(ws, hr, top_gap_cm, landscape_=True):
    thin = openpyxl.styles.Side(style="thin", color="999999")
    for row in ws.iter_rows(min_row=hr, max_row=ws.max_row):
        for c in row:
            c.border = openpyxl.styles.Border(left=thin, right=thin, top=thin, bottom=thin)
    for c in ws[hr]:
        c.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
        c.fill = openpyxl.styles.PatternFill("solid", start_color="1B2A49", end_color="1B2A49")
        c.alignment = openpyxl.styles.Alignment(wrap_text=True, horizontal="center", vertical="center")
    ws.row_dimensions[hr].height = 45
    ws.freeze_panes = ws.cell(hr + 1, 4)
    ws.page_setup.orientation = "landscape" if landscape_ else "portrait"
    ws.page_setup.paperSize = 9
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    ws.page_margins.top = (top_gap_cm + 1.2) / 2.54
    ws.print_title_rows = "%d:%d" % (hr, hr)


def write_form13_xlsx(path, docrows, meta, top_gap_cm=0):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Form 13 Wage register"
    _xl_head(ws, "FORM 13 - REGISTER OF WAGES, OVERTIME, FINE, DEDUCTION FOR DAMAGE AND LOSS", meta, 20)
    head = ["Sr", "UAN", "Employee name", "Emp. Id", "Designation", "Department", "PF No", "Duration of payment", "WOD (working days)", "WOF (weekly off)",
            "PHD (paid holiday)", "PRD (days present)", "NCP", "Total paid days", "Rate per day", "Basic + DA", "OT / other earning", "Gross wages",
            "EPF wages (ceiling)", "PF deducted (12%)", "Other deductions", "Total wages paid (net)", "Employer share 13%", "Date of payment", "Signature"]
    ws.append(head)
    hr = ws.max_row
    for d in docrows:
        det = d["det"]
        ws.append([d["sr"], d["uan"], d["name"], det.get("emp_id", ""), det.get("desig", ""), det.get("dept", ""), _pf_no(meta, det), "Daily", d["wod"],
                   d["wof"], d["phd"], float(d["prd"]), float(d["ncp"]), float(d["paid_days"]), float(d["rate"]), d["basic"], d["other"], d["gross"], d["epf"],
                   d["pf"], 0, d["net"], d["er13"], "", ""])
    ws.append(["", "", "TOTAL"] + [""] * 12 + [sum(x["basic"] for x in docrows), sum(x["other"] for x in docrows), sum(x["gross"] for x in docrows),
                                                sum(x["epf"] for x in docrows), sum(x["pf"] for x in docrows), 0, sum(x["net"] for x in docrows),
                                                sum(x["er13"] for x in docrows), "", ""])
    for c in ws[ws.max_row]:
        c.font = openpyxl.styles.Font(bold=True)
    _xl_finish(ws, hr, top_gap_cm)
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=16, max_col=23):
        for c in row:
            c.number_format = "#,##0"
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=2, max_col=2):
        row[0].number_format = "@"
    for i, w in enumerate((5, 15, 30, 8, 14, 14, 20, 10, 9, 9, 9, 9, 8, 9, 10, 11, 11, 11, 11, 11, 10, 13, 11, 13, 14), 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    wb.save(path)


def write_form14_xlsx(path, docrows, meta, top_gap_cm=0):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Form 14 Muster roll"
    _xl_head(ws, "FORM 14 - ATTENDANCE REGISTER (MUSTER ROLL)", meta, 40)
    head = ["Sr", "UAN", "Name of worker", "Father / Husband"] + [str(i) for i in range(1, 32)] + [
        "Man days worked", "LWP (absent)", "Festival / national holiday paid", "Weekly holidays paid", "Total man days paid", "Remarks"]
    ws.append(head)
    hr = ws.max_row
    for d in docrows:
        row = [d["sr"], d["uan"], d["name"], d["det"].get("father", "")] + [_cell(c) for c in d["codes"]] + [""] * (31 - len(d["codes"]))
        row += [float(d["worked"]), float(d["lwp"]), d["festival"], d["weekly"], float(d["man_paid"]), ""]
        ws.append(row)
    _xl_finish(ws, hr, top_gap_cm)
    grey = openpyxl.styles.PatternFill("solid", start_color="E6E6E6", end_color="E6E6E6")
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=5, max_col=35):
        for c in row:
            c.alignment = openpyxl.styles.Alignment(horizontal="center")
            if c.value in ("WO", "H"):
                c.fill = grey
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=2, max_col=2):
        row[0].number_format = "@"
    for i in range(1, 42):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 4.2 if 5 <= i <= 35 else 12
    ws.column_dimensions["B"].width, ws.column_dimensions["C"].width, ws.column_dimensions["D"].width = 15, 30, 18
    wb.save(path)



def slip_file_name(i, r):
    return "%03d_%s.pdf" % (i, re.sub(r"[^A-Za-z0-9]+", "_", r["name"]).strip("_")[:40] or r["uan"])


def encode_ovr(ovr):
    out = {}
    for k, v in ovr.items():
        out[k] = {"__d": str(v)} if isinstance(v, Decimal) else v
    return out


def decode_ovr(d):
    out = {}
    for k, v in d.items():
        out[k] = Decimal(v["__d"]) if isinstance(v, dict) and "__d" in v else v
    return out



def default_mapping(headers, saved):
    """This client's saved mapping where the saved headers still exist, otherwise an automatic guess."""
    guess = guess_mapping(headers)
    normed = [norm(h) for h in headers]
    found = {k: normed.index(norm(v)) for k, v in (saved or {}).items() if norm(v) in normed}
    out = {}
    for key in FIELD_KEYS:
        if key in found:
            out[key] = found[key]
        elif not found or key in (saved or {}):
            if key in guess:
                out[key] = guess[key]
    return out


def infer_missing(rows, data_start, mapping, headers=None):
    """Find required columns from the DATA when the heading is missing or unrecognisable.
    Returns {field: column index} for fields that were not mapped (UAN, member name, present days)."""
    body = [r for r in rows[data_start:data_start + 400] if any(c is not None for c in r)]
    if not body:
        return {}
    ncols = max(len(r) for r in body)
    used = set(mapping.values())
    found = {}

    def col(i):
        return [r[i] for r in body if i < len(r) and r[i] is not None and str(r[i]).strip() != ""]

    def numeric(vals):
        out = []
        for v in vals:
            try:
                d = to_dec(v)
            except ValueError:
                return None
            if d is not None:
                out.append(d)
        return out

    if "uan" not in mapping:
        for i in range(ncols):
            vals = col(i)
            if i in used or len(vals) < 2:
                continue
            ok = sum(1 for v in vals if re.fullmatch(r"\d{11,12}", clean_uan(v)[0] or ""))
            if ok >= 0.6 * len(vals):
                found["uan"] = i
                used.add(i)
                break
    if "name" not in mapping:
        for i in range(ncols):
            vals = col(i)
            if i in used or len(vals) < 2:
                continue
            txt = [v for v in vals if isinstance(v, str) and re.search(r"[A-Za-z]{3}", v) and not re.search(r"\d", v)]
            if len(txt) >= 0.7 * len(vals) and sum(len(v) for v in txt) / len(txt) >= 5:
                found["name"] = i
                used.add(i)
                break
    if "present" not in mapping and "ncp" not in mapping:
        cands = []
        for i in range(ncols):
            vals = col(i)
            if i in used or len(vals) < 2:
                continue
            nums = numeric(vals)
            if nums and all(0 <= d <= 31 and (d * 2) == int(d * 2) for d in nums) and sum(1 for d in nums if d > 0) >= 0.6 * len(nums):
                cands.append(i)
        if len(cands) == 1:
            found["present"] = cands[0]
    # EPF-wage column found from the PF deducted in the register (deduction = 12% of that column)
    if "ee" in mapping and "epf" not in mapping:
        ei = mapping["ee"]
        skip = {mapping[k] for k in ("uan", "name", "present", "ncp", "ee") if k in mapping} | set(found.values())
        best = None
        for i in range(ncols):
            if i in skip:
                continue
            hit = tot = 0
            for r in body:
                try:
                    v, e = to_dec(r[i] if i < len(r) else None), to_dec(r[ei] if ei < len(r) else None)
                except ValueError:
                    v = e = None
                if v is None or e is None or e <= 0:
                    continue
                tot += 1
                hit += abs(rnd(v * EE_RATE) - rnd(e)) <= 1
            if tot >= 2 and hit >= 0.8 * tot and (best is None or hit > best[1]):
                best = (i, hit)
        if best is not None:
            i = best[0]
            if i == mapping.get("gross"):
                alt = None
                for j in range(ncols):
                    hdr = norm(fix_header(headers[j])) if headers and j < len(headers) else ""
                    if j in skip or j == i or not ("total" in hdr or "gross" in hdr) or "deduct" in hdr or "net" in hdr:
                        continue
                    vals = []
                    for r in body:
                        try:
                            a, b = to_dec(r[j] if j < len(r) else None), to_dec(r[i] if i < len(r) else None)
                        except ValueError:
                            a = b = None
                        if a is not None and b is not None:
                            vals.append((a, b))
                    if len(vals) >= 2 and all(a >= b for a, b in vals) and any(a > b for a, b in vals):
                        alt = j
                        break
                if alt is not None:
                    found["gross"], found["epf"] = alt, i
            else:
                found["epf"] = i
    return found


def load_source(path, sheet=None, saved_headers=None, header=None):
    """Read one wage register: rows, header position and column mapping."""
    sheets = list_sheets(path)
    if sheet not in sheets:
        sheet = sheets[0]
    rows = read_rows(path, sheet)
    if not rows:
        raise ValueError("The sheet '%s' is empty." % sheet)
    if header:
        h, span = header
    else:
        h = detect_header_row(rows)
        span = detect_header_span(rows, h)
    rows = trim_to_data(rows, h)
    headers = build_headers(rows, h, span)
    mapping = default_mapping(headers, saved_headers)
    inferred = infer_missing(rows, h + span, mapping, headers)
    mapping.update(inferred)
    return {"path": str(path), "name": Path(path).name, "sheets": sheets, "sheet": sheet, "rows": rows,
            "header_row": h, "header_span": span, "mapping": mapping, "inferred": sorted(inferred)}


def missing_columns(mapping):
    miss = [FIELD_LABEL["name"]] if "name" not in mapping else []
    if "gross" not in mapping and "epf" not in mapping:
        miss.append("Basic wages (or Gross wages)")
    if "present" not in mapping and "ncp" not in mapping:
        miss.append("Present days (or NCP days)")
    return miss


def collect_records(sources):
    recs, skipped = [], 0
    for fi, src in enumerate(sources, 1):
        r, sk = extract_records(src["rows"], src["header_row"] + src["header_span"], src["mapping"],
                                file_no=fi, multi=len(sources) > 1)
        recs += r
        skipped += sk
    return recs, skipped


def suggest_uan(name, master):
    """Closest employee in the master by name -> (uan, master name) or None."""
    keys = {}
    for u, d in master.items():
        keys[name_key(d.get("name", ""))] = u
    m = difflib.get_close_matches(name_key(name), list(keys), n=1, cutoff=0.82)
    return (keys[m[0]], master[keys[m[0]]].get("name", "")) if m else None


def uan_problem(row):
    return any(l == "E" and "UAN" in m for l, m in row["issues"])


def import_master_file(path):
    """Read UAN + name pairs from an ECR text file or an Excel/CSV list. -> {uan: name}"""
    found = {}
    if str(path).lower().endswith(".txt"):
        for line in _read_text(path).splitlines():
            parts = line.split("#~#")
            if len(parts) >= 2:
                u, _ = clean_uan(parts[0])
                if u and not _:
                    found[u] = clean_name(parts[1])
        if found:
            return found
    rows = read_rows(path)
    if not rows:
        return found
    h = detect_header_row(rows)
    hdr = build_headers(rows, h, 1)
    m = guess_mapping(hdr)
    if "uan" not in m or "name" not in m:
        return found
    for r in rows[h + 1:]:
        u, prob = clean_uan(r[m["uan"]] if m["uan"] < len(r) else None)
        nm = clean_name(r[m["name"]] if m["name"] < len(r) else None)
        if u and not prob and nm:
            found[u] = nm
    return found


def open_folder(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))                      # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


# --------------------------------------------------------------------------------------
# 8. GUI
# --------------------------------------------------------------------------------------
NAVY, BLUE, GREEN, ORANGE, RED, TEAL, PURPLE = "#1B2A49", "#2563EB", "#16A34A", "#F59E0B", "#DC2626", "#0D9488", "#7C3AED"
LIGHT, GREY = "#F3F6FB", "#6B7280"

REVIEW_COLS = [
    ("sr", "Sr", 38, "e"), ("src", "Source", 110, "w"), ("uan", "UAN", 115, "w"), ("name", "Member name", 210, "w"), ("neps", "58+ / No EPS", 78, "center"),
    ("present", "Present", 62, "e"), ("gross", "Gross", 75, "e"), ("epf", "EPF wages", 85, "e"),
    ("eps_w", "EPS wages", 85, "e"), ("edli", "EDLI wages", 90, "e"), ("ee", "EE 12%", 65, "e"),
    ("eps", "EPS 8.33%", 80, "e"), ("er", "ER 3.67%", 70, "e"), ("ncp", "NCP", 45, "e"),
    ("refund", "Refund", 60, "e"), ("remarks", "Remarks", 600, "w"),
]
EDITABLE = {"uan": "uan", "name": "name", "present": "present", "gross": "gross",
            "epf": "epf", "ncp": "ncp", "refund": "refund"}
FIELD_HINT = {"uan": "optional - master / manual entry", "present": "need Present OR NCP", "ncp": "need Present OR NCP"}


def money(n):
    return "{:,}".format(int(n))


UI = {"size": 12}                    # base font size (the original program used 10)
_FONTS, _TREES = {}, []


def FNT(delta=0, bold=False, mono=False):
    """Named font that follows the 'font size' setting live."""
    key = (delta, bold, mono)
    f = _FONTS.get(key)
    if f is None:
        f = tkfont.Font(family="Consolas" if mono else "Segoe UI", size=UI["size"] + delta, weight="bold" if bold else "normal")
        _FONTS[key] = f
    return f


def SC(n):
    """Scale a pixel size (designed for font 10) to the current font size."""
    return int(n * UI["size"] / 10.0)


WL = SC


def GEO(w, h):
    r = tk._default_root
    W, H = SC(w), SC(h)
    if r is not None:
        W, H = min(W, r.winfo_screenwidth() - 40), min(H, r.winfo_screenheight() - 90)
    return "%dx%d" % (W, H)


class Tree(ttk.Treeview if ttk else object):
    """Treeview whose column widths follow the font size."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._base = {}
        _TREES.append(self)

    def column(self, c, option=None, **kw):
        if "width" in kw:
            self._base[c] = kw["width"]
            kw["width"] = SC(kw["width"])
        return super().column(c, option, **kw)

    def rescale(self):
        for c, w in self._base.items():
            try:
                super().column(c, option=None, width=SC(w))
            except Exception:
                pass


def set_font_size(root, size):
    UI["size"] = max(10, min(20, int(size)))
    for nm in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkFixedFont", "TkCaptionFont", "TkSmallCaptionFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(nm).configure(size=UI["size"])
        except Exception:
            pass
    for (delta, _b, _m), f in _FONTS.items():
        f.configure(size=UI["size"] + delta)
    apply_style(root)
    alive = []
    for t in _TREES:
        try:
            if t.winfo_exists():
                t.rescale()
                alive.append(t)
        except Exception:
            pass
    _TREES[:] = alive


def apply_style(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    S = UI["size"]
    root.configure(bg=LIGHT)
    root.option_add("*TCombobox*Listbox.font", FNT(0))
    st.configure(".", background=LIGHT, font=FNT(0))
    st.configure("TFrame", background=LIGHT)
    st.configure("TLabel", background=LIGHT)
    st.configure("TCheckbutton", background=LIGHT)
    st.configure("TNotebook", background=NAVY, borderwidth=0, tabmargins=(8, 6, 0, 0))
    st.configure("TNotebook.Tab", padding=(SC(20), SC(9)), font=FNT(1, True), background="#C7D6F0", foreground=NAVY)
    st.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", "white")])
    for name, color in (("Blue", BLUE), ("Green", GREEN), ("Orange", ORANGE), ("Purple", PURPLE), ("Teal", TEAL), ("Red", RED)):
        st.configure("%s.TLabelframe" % name, background=LIGHT, bordercolor=color, borderwidth=2, relief="groove")
        st.configure("%s.TLabelframe.Label" % name, background=LIGHT, foreground=color, font=FNT(1, True))
        dark = {"Blue": "#1D4ED8", "Green": "#15803D", "Orange": "#D97706", "Purple": "#6D28D9", "Teal": "#0F766E", "Red": "#B91C1C"}[name]
        st.configure("%s.TButton" % name, background=color, foreground="white", font=FNT(0, True),
                     padding=(SC(14), SC(8)), borderwidth=0, focuscolor=color)
        st.map("%s.TButton" % name, background=[("active", dark), ("disabled", "#B6BDC9")], foreground=[("disabled", "white")])
    st.configure("TButton", padding=(SC(10), SC(6)), background="#DCE4F2", borderwidth=0)
    st.map("TButton", background=[("active", "#C3D0EA")])
    st.configure("Treeview", rowheight=int(S * 2.5), background="white", fieldbackground="white", bordercolor="#C9D6EA")
    st.configure("Treeview.Heading", background=NAVY, foreground="white", font=FNT(0, True), relief="flat", padding=(2, SC(5)))
    st.map("Treeview.Heading", background=[("active", BLUE)])
    st.map("Treeview", background=[("selected", "#BFD4FF")], foreground=[("selected", "black")])
    st.configure("TCombobox", fieldbackground="white")
    st.configure("TSpinbox", fieldbackground="white")
    return st


class Badge(tk.Label if tk else object):
    """Coloured counter chip."""

    def __init__(self, parent, text, color):
        super().__init__(parent, text=text, bg=color, fg="white", font=FNT(0, True), padx=12, pady=5)

    def set(self, text, color):
        self.config(text=text, bg=color)


class Card(tk.Frame if tk else object):
    """Big-number summary card."""

    def __init__(self, parent, title, color):
        super().__init__(parent, bg=color, padx=12, pady=6)
        tk.Label(self, text=title, bg=color, fg="white", font=FNT(-1)).pack(anchor="w")
        self.val = tk.Label(self, text="-", bg=color, fg="white", font=FNT(6, True))
        self.val.pack(anchor="w")

    def set(self, v):
        self.val.config(text=v)


class MasterDialog(tk.Toplevel if tk else object):
    """Employee master of one client: UAN, name, non-EPS flag."""

    def __init__(self, app, client):
        super().__init__(app)
        self.app, self.client = app, client
        self.emp = dict(app.emp_master)
        self.title("Employee master - %s" % client)
        self.geometry(GEO(740, 540))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, bg="#FEF3C7", fg="#78350F", justify="left", wraplength=WL(700), padx=10, pady=8, text=(
            "UAN list of this client. When a wage register has no UAN (or a blank UAN) the program finds it here "
            "by the member's name. It is filled automatically from every ECR you export and from the earlier ECR "
            "text files you import. 'Non-EPS' = not a member of the Pension Scheme (e.g. age 58+): EPS wages and "
            "EPS share become 0.")).pack(fill="x", padx=8, pady=8)
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=8)
        self.tree = Tree(fr, columns=("uan", "name", "emp_id", "desig", "neps"), show="headings", selectmode="extended")
        for k, t, w in (("uan", "UAN", 130), ("name", "Member name", 300), ("emp_id", "Emp. Id", 70), ("desig", "Designation", 130), ("neps", "Non-EPS", 80)):
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w")
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.edit())
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=8)
        ttk.Button(bt, text="Add", style="Green.TButton", command=self.add).pack(side="left", padx=3)
        ttk.Button(bt, text="Edit", style="Blue.TButton", command=self.edit).pack(side="left", padx=3)
        ttk.Button(bt, text="Delete", style="Red.TButton", command=self.delete).pack(side="left", padx=3)
        ttk.Button(bt, text="Import from ECR text / Excel...", style="Purple.TButton", command=self.import_file).pack(side="left", padx=8)
        ttk.Button(bt, text="Save & close", style="Green.TButton", command=self.save).pack(side="right")
        self.refill()

    def refill(self):
        self.tree.delete(*self.tree.get_children())
        for u, d in sorted(self.emp.items(), key=lambda kv: kv[1].get("name", "")):
            self.tree.insert("", "end", iid=u, values=(u, d.get("name", ""), d.get("emp_id", ""), d.get("desig", ""), "Yes" if d.get("non_eps") else ""))

    DETAIL_FIELDS = (("father", "Father / Husband name"), ("emp_id", "Emp. Id / token no."), ("desig", "Designation / occupation"),
                     ("dept", "Department"), ("doj", "Date of joining"), ("pf_no", "PF member no. (suffix of PF No.)"),
                     ("esi_no", "ESI No."), ("bank", "Bank name"), ("acno", "Bank A/c No."))

    def _entry(self, uan="", name="", neps=False, extra=None):
        extra = extra or {}
        win = tk.Toplevel(self)
        win.title("Employee")
        win.configure(bg=LIGHT)
        win.transient(self)
        win.grab_set()
        v_u, v_n, v_e = tk.StringVar(value=uan), tk.StringVar(value=name), tk.BooleanVar(value=neps)
        ttk.Label(win, text="UAN (12 digits):").grid(row=0, column=0, padx=8, pady=6, sticky="e")
        ttk.Entry(win, textvariable=v_u, width=22).grid(row=0, column=1, padx=8)
        ttk.Label(win, text="Member name:").grid(row=1, column=0, padx=8, pady=6, sticky="e")
        ttk.Entry(win, textvariable=v_n, width=40).grid(row=1, column=1, padx=8)
        ttk.Checkbutton(win, text="Non-EPS member (no pension share)", variable=v_e).grid(row=2, column=1, sticky="w", padx=8)
        ttk.Label(win, text="Optional details for the registers and salary slips:", foreground=GREY).grid(row=3, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        dv = {}
        for i, (k, lab) in enumerate(self.DETAIL_FIELDS):
            ttk.Label(win, text=lab + ":").grid(row=4 + i, column=0, padx=8, pady=3, sticky="e")
            dv[k] = tk.StringVar(value=extra.get(k, ""))
            ttk.Entry(win, textvariable=dv[k], width=40).grid(row=4 + i, column=1, padx=8)
        res = {}

        def ok():
            u, prob = clean_uan(v_u.get())
            if prob or not clean_name(v_n.get()):
                messagebox.showwarning(APP_NAME, "Enter a valid 12-digit UAN and a name.", parent=win)
                return
            res.update(uan=u, name=clean_name(v_n.get()), neps=v_e.get(), extra={k: v.get().strip() for k, v in dv.items() if v.get().strip()})
            win.destroy()
        ttk.Button(win, text="OK", style="Green.TButton", command=ok).grid(row=4 + len(self.DETAIL_FIELDS), column=1, sticky="e", padx=8, pady=8)
        self.wait_window(win)
        return res or None

    def add(self):
        r = self._entry()
        if r:
            self.emp[r["uan"]] = {**r["extra"], "name": r["name"], "non_eps": r["neps"]}
            self.refill()

    def edit(self):
        sel = self.tree.selection()
        if not sel:
            return
        u = sel[0]
        d = self.emp[u]
        r = self._entry(u, d.get("name", ""), d.get("non_eps", False), d)
        if r:
            if r["uan"] != u:
                del self.emp[u]
            self.emp[r["uan"]] = {**r["extra"], "name": r["name"], "non_eps": r["neps"]}
            self.refill()

    def delete(self):
        for u in self.tree.selection():
            self.emp.pop(u, None)
        self.refill()

    def import_file(self):
        new = self.app.import_uan_files(self, self.emp)
        if new is not None:
            self.refill()

    def save(self):
        self.app.store.save_master(self.client, self.emp)
        self.app.emp_master = self.emp
        self.app.status.set("Employee master saved (%d members)." % len(self.emp))
        self.app._update_master_label()
        self.destroy()
        if self.app.records:
            self.app._recompute()


class FixUanDialog(tk.Toplevel if tk else object):
    """Type the missing / wrong UANs of the listed members in one place."""

    def __init__(self, app, items):
        super().__init__(app)
        self.app, self.items, self.vars = app, items, {}
        self.title("Enter missing UANs")
        self.geometry(GEO(900, 560))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, bg="#EDE9FE", fg="#4C1D95", justify="left", wraplength=WL(860), padx=10, pady=8, text=(
            "%d member(s) have no valid UAN. Type the 12-digit UAN against each name (a suggestion from the employee "
            "master is filled in where the name is close - please verify it). Leave a row blank to fix it later. "
            "The UANs are remembered for the next months." % len(items))).pack(fill="x", padx=8, pady=8)
        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True, padx=8)
        cv = tk.Canvas(wrap, bg=LIGHT, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        cv.bind_all("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        for j, h in enumerate(("Source", "Member name", "Gross", "Present", "UAN to use", "Note")):
            tk.Label(inner, text=h, bg=NAVY, fg="white", font=FNT(-1, True), padx=6, pady=4).grid(row=0, column=j, sticky="we")
        first = None
        for i, (idx, r) in enumerate(items, 1):
            sug = suggest_uan(r["name"], app.emp_master)
            cur = clean_uan(app.records[idx]["ovr"].get("uan", app.records[idx]["uan"]))[0]
            v = tk.StringVar(value=cur or (sug[0] if sug else ""))
            self.vars[idx] = v
            bg = "white" if i % 2 else "#EEF3FB"
            tk.Label(inner, text=r["src"], bg=bg, padx=6).grid(row=i, column=0, sticky="we")
            tk.Label(inner, text=r["name"], bg=bg, anchor="w", padx=6).grid(row=i, column=1, sticky="we")
            tk.Label(inner, text=money(r["gross"]), bg=bg, anchor="e", padx=6).grid(row=i, column=2, sticky="we")
            tk.Label(inner, text="" if r["present"] is None else format(Decimal(r["present"]).normalize(), "f"), bg=bg, padx=6).grid(row=i, column=3, sticky="we")
            e = ttk.Entry(inner, textvariable=v, width=18)
            e.grid(row=i, column=4, padx=6, pady=2)
            first = first or e
            note = ("suggested: %s" % sug[1]) if (sug and not cur) else ("; ".join(m for l, m in r["issues"] if l == "E" and "UAN" in m))
            tk.Label(inner, text=note, bg=bg, fg=ORANGE if sug and not cur else RED, anchor="w", padx=6).grid(row=i, column=5, sticky="we")
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=8)
        ttk.Button(bt, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(bt, text="Save UANs", style="Green.TButton", command=self.save).pack(side="right", padx=4)
        if first:
            first.focus_set()

    def save(self):
        pairs, bad = [], []
        for idx, v in self.vars.items():
            txt = v.get().strip()
            if not txt:
                continue
            u, prob = clean_uan(txt)
            if prob:
                bad.append(self.app.records[idx]["name"])
            else:
                pairs.append((idx, u))
        if bad:
            messagebox.showwarning(APP_NAME, "These UANs are not 12-digit numbers:\n\n  " + "\n  ".join(str(b) for b in bad[:12]), parent=self)
            return
        self.app.apply_uan_fixes(pairs)
        self.destroy()


class EmployerForm(tk.Toplevel if tk else object):
    """Add / edit one employer (establishment)."""

    def __init__(self, parent, store, name=None):
        super().__init__(parent)
        self.store, self.old, self.result = store, name, None
        self.title("Edit employer" if name else "Add employer")
        self.configure(bg=LIGHT)
        self.transient(parent)
        self.grab_set()
        data = store.load_client(name) if name else {}
        self.vars = {}
        rows = [("name", "Employer name *", name or ""), ("est_code", "PF Establishment ID", data.get("est_code", "")),
                ("esic_code", "ESIC code (optional)", data.get("esic_code", "")),
                ("address", "Address (shown on registers / slips)", data.get("address", "")),
                ("owner", "Name of the owner (Form 13)", data.get("owner", "")), ("employer", "Name of the employer (Form 13)", data.get("employer", "")),
                ("pan", "PAN / TAN of the employer", data.get("pan", "")), ("lin", "Labour Identification Number (LIN)", data.get("lin", "")),
                ("contact", "Contact person", data.get("contact", "")), ("phone", "Mobile / phone", data.get("phone", "")),
                ("email", "E-mail", data.get("email", "")), ("notes", "Notes", data.get("notes", ""))]
        tk.Label(self, text="  Employer details", bg=BLUE, fg="white", font=FNT(2, True), anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="we", ipady=6)
        for i, (k, lab, val) in enumerate(rows, 1):
            ttk.Label(self, text=lab).grid(row=i, column=0, sticky="e", padx=8, pady=5)
            v = tk.StringVar(value=val)
            self.vars[k] = v
            e = ttk.Entry(self, textvariable=v, width=46, state="disabled" if (k == "name" and name) else "normal")
            e.grid(row=i, column=1, sticky="w", padx=8)
        tk.Label(self, bg=LIGHT, fg=GREY, justify="left", text=(
            "The employer name becomes its folder name, so it cannot be changed later.\n"
            "PF Establishment ID looks like  GJVPR0012345000  (15 characters).")).grid(
            row=len(rows) + 1, column=0, columnspan=2, sticky="w", padx=10, pady=6)
        bt = ttk.Frame(self)
        bt.grid(row=len(rows) + 2, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(bt, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(bt, text="Save employer", style="Green.TButton", command=self.save).pack(side="right", padx=4)
        self.wait_visibility()

    def save(self):
        name = safe_name(self.vars["name"].get()) if not self.old else self.old
        if not self.vars["name"].get().strip():
            messagebox.showwarning(APP_NAME, "Employer name is required.", parent=self)
            return
        if not self.old and name in self.store.list_clients():
            messagebox.showwarning(APP_NAME, "An employer with this name already exists.", parent=self)
            return
        est = re.sub(r"\s", "", self.vars["est_code"].get()).upper()
        prob = est_code_problem(est)
        if prob and not messagebox.askyesno(APP_NAME, prob + "\n\nSave anyway?", parent=self):
            return
        data = self.store.load_client(name) if self.old else {}
        for k in EMPLOYER_FIELDS:
            data[k] = est if k == "est_code" else self.vars[k].get().strip()
        data.setdefault("active", True)
        self.store.save_client(name, data)
        self.result = name
        self.destroy()


class EmployerDialog(tk.Toplevel if tk else object):
    """Employer master: all establishments the firm files for."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Employer master")
        self.geometry(GEO(1020, 520))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, text="  EMPLOYER MASTER", bg=NAVY, fg="white", font=FNT(4, True), anchor="w").pack(fill="x", ipady=7)
        tk.Label(self, bg="#E0ECFF", fg=NAVY, justify="left", anchor="w", padx=10, pady=6, text=(
            "Create every employer once here. Afterwards just pick the employer from the drop-down on the first page. "
            "Archive an employer that is no longer served - its data stays safe in its folder.")).pack(fill="x")
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=8, pady=6)
        cols = (("name", "Employer", 250), ("est", "PF Establishment ID", 150), ("esic", "ESIC code", 110),
                ("contact", "Contact", 150), ("phone", "Phone", 110), ("emp", "Employees", 70), ("state", "Status", 70))
        self.tree = Tree(fr, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for k, t, w in cols:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="w")
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.tag_configure("off", foreground="#9CA3AF")
        self.tree.bind("<Double-1>", lambda e: self.edit())
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=8)
        ttk.Button(bt, text="+ Add employer", style="Green.TButton", command=self.add).pack(side="left", padx=3)
        ttk.Button(bt, text="Edit", style="Blue.TButton", command=self.edit).pack(side="left", padx=3)
        ttk.Button(bt, text="Archive / Restore", style="Orange.TButton", command=self.toggle).pack(side="left", padx=3)
        ttk.Button(bt, text="Open folder", command=self.open_folder).pack(side="left", padx=3)
        ttk.Button(bt, text="Work on selected employer", style="Purple.TButton", command=self.use).pack(side="right", padx=3)
        ttk.Button(bt, text="Close", command=self.close).pack(side="right", padx=3)
        self.fill()

    def fill(self, keep=None):
        self.tree.delete(*self.tree.get_children())
        st = self.app.store
        for n in st.list_clients():
            d = st.load_client(n)
            on = d.get("active", True)
            members = len(st.load_master(n))
            self.tree.insert("", "end", iid=n, tags=("" if on else "off",), values=(
                n, d.get("est_code", ""), d.get("esic_code", ""), d.get("contact", ""), d.get("phone", ""),
                members, "Active" if on else "Archived"))
        if keep and self.tree.exists(keep):
            self.tree.selection_set(keep)

    def sel(self):
        s = self.tree.selection()
        if not s:
            messagebox.showinfo(APP_NAME, "Select an employer in the list first.", parent=self)
            return None
        return s[0]

    def add(self):
        f = EmployerForm(self, self.app.store)
        self.wait_window(f)
        if f.result:
            self.fill(f.result)
            self.app._refresh_clients()

    def edit(self):
        n = self.sel()
        if n:
            f = EmployerForm(self, self.app.store, n)
            self.wait_window(f)
            self.fill(n)

    def toggle(self):
        n = self.sel()
        if n:
            d = self.app.store.load_client(n)
            d["active"] = not d.get("active", True)
            self.app.store.save_client(n, d)
            self.fill(n)
            self.app._refresh_clients()

    def open_folder(self):
        n = self.sel()
        if n:
            open_folder(self.app.store.client_dir(n))

    def use(self):
        n = self.sel()
        if n:
            self.close()
            self.app.choose_client(n)

    def close(self):
        self.app._refresh_clients()
        self.app._reload_employer()
        self.destroy()


class StatusDialog(tk.Toplevel if tk else object):
    """Filing status of all employers for the selected wage month."""

    def __init__(self, app, year, month):
        super().__init__(app)
        self.app = app
        self.title("Filing status")
        self.geometry(GEO(960, 480))
        self.configure(bg=LIGHT)
        self.transient(app)
        rows = filing_overview(app.store, year, month)
        done = sum(1 for r in rows if r["status"] == "Done")
        due = due_date_for(year, month)
        tk.Label(self, text="  FILING STATUS  -  wage month %s %d   |   due by %s" % (MONTHS[month - 1], year, due.strftime("%d-%b-%Y")),
                 bg=NAVY, fg="white", font=FNT(3, True), anchor="w").pack(fill="x", ipady=7)
        bar = tk.Frame(self, bg=LIGHT)
        bar.pack(fill="x", padx=10, pady=8)
        Badge(bar, "ECR ready: %d" % done, GREEN).pack(side="left", padx=4)
        pend = len(rows) - done
        Badge(bar, "Still to do: %d" % pend, RED if any(r["status"] == "OVERDUE" for r in rows) else ORANGE if pend else GREEN).pack(side="left", padx=4)
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=10)
        cols = (("client", "Employer", 280), ("est", "PF Establishment ID", 150), ("status", "Status", 80), ("members", "Members", 70),
                ("total", "Indicative total Rs", 120), ("generated", "ECR generated on", 140))
        self.tree = Tree(fr, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for k, t, w in cols:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor="e" if k in ("members", "total") else "w")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("Done", background="#E3F6E8")
        self.tree.tag_configure("Pending", background="#FFF1C2")
        self.tree.tag_configure("OVERDUE", background="#FCD5D8")
        for r in rows:
            tot = "{:,}".format(r["total"]) if r["total"] != "" else ""
            self.tree.insert("", "end", iid=r["client"], tags=(r["status"],),
                             values=(r["client"], r["est"], r["status"], r["members"], tot, r["generated"]))
        self.tree.bind("<Double-1>", lambda e: self.pick())
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=10, pady=8)
        tk.Label(bt, text="Double-click an employer to start work on it.", bg=LIGHT, fg=GREY).pack(side="left")
        ttk.Button(bt, text="Close", command=self.destroy).pack(side="right")

    def pick(self):
        s = self.tree.selection()
        if s:
            self.destroy()
            self.app.choose_client(s[0])


class CompareDialog(tk.Toplevel if tk else object):
    def __init__(self, app, label, diff, prev):
        super().__init__(app)
        self.title("Comparison with %s" % label)
        self.geometry(GEO(760, 470))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, text="  This month compared with %s  (%d members then)" % (label, prev.get("members", 0)),
                 bg=NAVY, fg="white", font=FNT(2, True), anchor="w").pack(fill="x", ipady=7)
        tk.Label(self, bg="#FEF3C7", fg="#78350F", justify="left", anchor="w", padx=10, pady=6, wraplength=WL(720), text=(
            "'Not in this month' = possible leavers: remember to mark their Date of Exit on the portal. "
            "'New this month' = joiners: check their UAN / Aadhaar seeding. Nothing here blocks the export.")).pack(fill="x")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        def tab(title, cols, rows):
            f = ttk.Frame(nb)
            nb.add(f, text="  %s (%d)  " % (title, len(rows)))
            t = Tree(f, columns=[c[0] for c in cols], show="headings")
            for k, h, w in cols:
                t.heading(k, text=h)
                t.column(k, width=w, anchor="w")
            for r in rows:
                t.insert("", "end", values=r)
            t.pack(fill="both", expand=True)
        tab("New this month", (("u", "UAN", 130), ("n", "Member name", 400)), diff["joined"])
        tab("Not in this month", (("u", "UAN", 130), ("n", "Member name", 400)), diff["left"])
        tab("EPF wages changed", (("u", "UAN", 120), ("n", "Member name", 300), ("o", "Earlier", 90), ("c", "Now", 90)), diff["changed"])
        ttk.Button(self, text="Close", command=self.destroy).pack(pady=(0, 8))


class DateDialog(tk.Toplevel if tk else object):
    """Ask for one date (PF payment date)."""

    def __init__(self, parent, title, text, initial=None):
        super().__init__(parent)
        self.result = None
        self.title(title)
        self.configure(bg=LIGHT)
        self.transient(parent)
        self.grab_set()
        tk.Label(self, text="  " + title, bg=BLUE, fg="white", font=FNT(2, True), anchor="w").pack(fill="x", ipady=6)
        tk.Label(self, text=text, bg=LIGHT, justify="left", wraplength=WL(480), padx=14, pady=10).pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(padx=14, pady=4, anchor="w")
        ttk.Label(row, text="Date of payment (DD-MM-YYYY):").pack(side="left")
        self.v = tk.StringVar(value=fmt_date(initial) if initial else datetime.date.today().strftime("%d-%m-%Y"))
        e = ttk.Entry(row, textvariable=self.v, width=14)
        e.pack(side="left", padx=8)
        e.focus_set()
        e.select_range(0, "end")
        tk.Label(self, text="Only the date is needed - no challan number / TRRN.", bg=LIGHT, fg=GREY, padx=14).pack(anchor="w")
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=14, pady=12)
        ttk.Button(bt, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(bt, text="Save date", style="Green.TButton", command=self._ok).pack(side="right", padx=4)
        self.bind("<Return>", lambda e: self._ok())
        self.wait_visibility()
        self.wait_window()

    def _ok(self):
        d = parse_date_text(self.v.get())
        if not d:
            messagebox.showwarning(APP_NAME, "Please type a valid date, e.g. 14-11-2026.", parent=self)
            return
        self.result = d.isoformat()
        self.destroy()


class PaymentsDialog(tk.Toplevel if tk else object):
    """PF payment dates and amounts of the 12 months of a financial year."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("PF payment dates - " + app.client)
        self.geometry(GEO(1100, 600))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, text="  PF PAYMENT DATES  -  " + app.client, bg=NAVY, fg="white", font=FNT(4, True), anchor="w").pack(fill="x", ipady=7)
        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Financial year starting April:").pack(side="left")
        today = datetime.date.today()
        self.fy = tk.IntVar(value=fy_of(today.year, today.month))
        sp = ttk.Spinbox(top, from_=2015, to=2060, textvariable=self.fy, width=7, command=self.load)
        sp.pack(side="left", padx=6)
        sp.bind("<Return>", lambda e: self.load())
        tk.Label(top, text="Select a month and click 'Set payment date'. Months not filed in this program can be given amounts manually.",
                 bg=LIGHT, fg=GREY).pack(side="left", padx=14)
        cols = (("m", "Wage month", 110, "w"), ("src", "Figures from", 140, "w"), ("mem", "Members", 80, "center"),
                ("ee", "Employee share", 110, "e"), ("er", "Employer share", 110, "e"), ("due", "Due date", 100, "center"),
                ("paid", "Date of payment", 120, "center"), ("st", "Status", 230, "w"))
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=10)
        self.tree = Tree(fr, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for k, h, w, a in cols:
            self.tree.heading(k, text=h)
            self.tree.column(k, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True, side="left")
        ys = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        ys.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=ys.set)
        for t, c in (("ok", "#E3F6E8"), ("bad", "#FCD5D8"), ("warn", "#FFF1C2")):
            self.tree.tag_configure(t, background=c)
        self.tree.bind("<Double-1>", lambda e: self.set_date())
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=10, pady=10)
        ttk.Button(bt, text="Set payment date...", style="Green.TButton", command=self.set_date).pack(side="left")
        ttk.Button(bt, text="Clear date", command=self.clear_date).pack(side="left", padx=8)
        ttk.Button(bt, text="Enter amounts manually...", style="Purple.TButton", command=self.set_amounts).pack(side="left")
        ttk.Button(bt, text="Close", command=self.destroy).pack(side="right")
        self.load()

    def load(self):
        t = self.tree
        t.delete(*t.get_children())
        self.cd = self.app.store.load_client(self.app.client)
        today = datetime.date.today()
        try:
            fy = int(self.fy.get())
        except Exception:
            return
        for (y, m) in fy_months(fy):
            f = month_figures(self.app.store, self.app.client, y, m)
            due = due_date_for(y, m)
            txt, lvl = payment_verdict(due, f["paid"], today)
            if f["source"] == "none" and f["paid"] is None:
                lvl = "warn"
            t.insert("", "end", iid="%d-%d" % (y, m), tags=(lvl,), values=(
                "%s %d" % (MONTHS[m - 1][:3], y), f["source"] if f["source"] != "none" else "-",
                f["members"] if f["members"] is not None else "", money(f["ee"]) if f["ee"] is not None else "",
                money(f["er_total"]) if f["er_total"] is not None else "", fmt_date(due), fmt_date(f["paid"]), txt))

    def _sel(self):
        s = self.tree.selection()
        if not s:
            messagebox.showinfo(APP_NAME, "Select a month first.", parent=self)
            return None
        y, m = s[0].split("-")
        return int(y), int(m)

    def _save(self):
        self.app.store.save_client(self.app.client, self.cd)
        if self.app.client_data is not None:
            self.app.client_data["payments"] = self.cd.get("payments", {})
        self.load()

    def set_date(self):
        ym = self._sel()
        if not ym:
            return
        cur = parse_date_text(get_payment(self.cd, *ym).get("paid"))
        dlg = DateDialog(self, "PF payment date", "Date on which the PF of %s %d was deposited:" % (MONTHS[ym[1] - 1], ym[0]), cur)
        if dlg.result:
            set_payment(self.cd, ym[0], ym[1], paid=dlg.result)
            self._save()

    def clear_date(self):
        ym = self._sel()
        if ym:
            set_payment(self.cd, ym[0], ym[1], paid=None)
            self._save()

    def set_amounts(self):
        ym = self._sel()
        if not ym:
            return
        p = get_payment(self.cd, *ym)
        ee = simpledialog.askinteger(APP_NAME, "Employee contribution (PF deducted from employees) for %s %d, Rs:" % (MONTHS[ym[1] - 1], ym[0]),
                                     initialvalue=p.get("ee"), parent=self, minvalue=0)
        if ee is None:
            return
        er = simpledialog.askinteger(APP_NAME, "Employer contribution (EPF 3.67% + EPS 8.33%) for %s %d, Rs:" % (MONTHS[ym[1] - 1], ym[0]),
                                     initialvalue=p.get("er", ee), parent=self, minvalue=0)
        if er is None:
            return
        set_payment(self.cd, ym[0], ym[1], ee=ee, er=er)
        self._save()


class YearEndDialog(tk.Toplevel if tk else object):
    """Year-end PF report for the tax audit (Form 3CD)."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Year-end PF report for tax audit")
        self.geometry(GEO(640, 400))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, text="  YEAR-END PF REPORT  (Tax audit - Form 3CD)", bg=NAVY, fg="white", font=FNT(3, True), anchor="w").pack(fill="x", ipady=7)
        tk.Label(self, bg="#E0ECFF", fg=NAVY, justify="left", anchor="w", padx=10, pady=8, wraplength=WL(600), text=(
            "One Excel per employer for the financial year: month-wise PF deducted from employees, employer contribution, "
            "date of payment and whether it was within the due date. Missing payment dates are shown in yellow - enter them first "
            "under 'PF payment dates'.")).pack(fill="x")
        f = ttk.Frame(self)
        f.pack(fill="x", padx=14, pady=12)
        today = datetime.date.today()
        self.fy = tk.IntVar(value=fy_of(today.year, today.month))
        ttk.Label(f, text="Financial year starting April:").grid(row=0, column=0, sticky="e", pady=6)
        ttk.Spinbox(f, from_=2015, to=2060, textvariable=self.fy, width=8).grid(row=0, column=1, sticky="w", padx=8)
        ttk.Label(f, text="ITR due date for employer share:").grid(row=1, column=0, sticky="e", pady=6)
        self.itr = tk.StringVar(value="31-10-%d" % (self.fy.get() + 1))
        ttk.Entry(f, textvariable=self.itr, width=14).grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(f, text="(audit cases: usually 31-10 of the assessment year - change if extended)", foreground=GREY).grid(row=1, column=2, sticky="w")
        self.all_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, variable=self.all_var, text="Make the report for ALL active employers").grid(row=2, column=0, columnspan=3, sticky="w", pady=8)
        self.msg = tk.Label(self, text="", bg=LIGHT, fg=TEAL, justify="left", wraplength=WL(600))
        self.msg.pack(anchor="w", padx=14)
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=14, pady=12, side="bottom")
        ttk.Button(bt, text="Close", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(bt, text="Create report", style="Green.TButton", command=self.make).pack(side="right", padx=4)

    def make(self):
        itr = parse_date_text(self.itr.get())
        if not itr:
            messagebox.showwarning(APP_NAME, "Type the ITR due date as DD-MM-YYYY.", parent=self)
            return
        st = self.app.store
        names = st.list_clients(active_only=True) if self.all_var.get() else ([self.app.client] if self.app.client else [])
        if not names:
            messagebox.showinfo(APP_NAME, "Select an employer first.", parent=self)
            return
        fy = int(self.fy.get())
        done, lines = [], []
        for nm in names:
            try:
                cd = st.load_client(nm)
                rows, matrix = year_end_data(st, nm, fy, itr)
                rdir = st.client_dir(nm) / "Reports"
                rdir.mkdir(parents=True, exist_ok=True)
                p = rdir / ("PF_3CD_FY_%s.xlsx" % fy_label(fy))
                write_year_end_report(str(p), nm, cd.get("est_code", ""), fy, rows, matrix, itr)
                unk = sum(1 for r in rows if r["paid"] is None and r["source"] != "none")
                lines.append("%s  -  %d month(s) without payment date" % (nm, unk))
                done.append(p)
            except PermissionError:
                lines.append("%s  -  NOT saved (file is open in Excel)" % nm)
            except Exception as exc:
                lines.append("%s  -  error: %s" % (nm, exc))
        self.msg.config(text="Saved in each employer's 'Reports' folder:\n" + "\n".join(lines))
        if done and len(done) == 1 and messagebox.askyesno(APP_NAME, "Report saved:\n%s\n\nOpen the folder?" % done[0], parent=self):
            open_folder(done[0].parent)


class HolidayDialog(tk.Toplevel if tk else object):
    """Weekly off day and public holidays (used by the muster roll / wage register / slips)."""

    def __init__(self, app, year=None):
        super().__init__(app)
        self.app = app
        self.cal = app.calendar
        self.title("Calendar - weekly off and public holidays")
        self.geometry(GEO(760, 600))
        self.configure(bg=LIGHT)
        self.transient(app)
        tk.Label(self, text="  CALENDAR  -  weekly off & public holidays", bg=NAVY, fg="white", font=FNT(4, True), anchor="w").pack(fill="x", ipady=7)
        tk.Label(self, bg="#E0ECFF", fg=NAVY, justify="left", anchor="w", padx=10, pady=8, wraplength=WL(720), text=(
            "These days are marked WO (weekly off) and H (holiday) in the muster roll; the client's present days are spread at random over the "
            "remaining working days. The three national holidays are added automatically for every year - add the festival holidays your "
            "clients actually give. The list is common to all employers.")).pack(fill="x")
        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=8)
        ttk.Label(top, text="Year:").pack(side="left")
        self.year = tk.IntVar(value=year or datetime.date.today().year)
        sp = ttk.Spinbox(top, from_=2020, to=2060, textvariable=self.year, width=7, command=self.load)
        sp.pack(side="left", padx=6)
        sp.bind("<Return>", lambda e: self.load())
        ttk.Label(top, text="     Weekly off day:").pack(side="left")
        self.wo = tk.StringVar(value=WEEKDAY_NAMES[int(self.cal.get("weekly_off", 6))])
        cb = ttk.Combobox(top, textvariable=self.wo, values=WEEKDAY_NAMES, width=11, state="readonly")
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self._set_wo())
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=12)
        self.tree = Tree(fr, columns=("date", "day", "name"), show="headings", selectmode="extended")
        for k, t, w, a in (("date", "Date", 110, "center"), ("day", "Day", 110, "w"), ("name", "Holiday", 420, "w")):
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor=a)
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        sb.pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=sb.set)
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=12, pady=10)
        ttk.Button(bt, text="+ Add holiday...", style="Green.TButton", command=self.add).pack(side="left")
        ttk.Button(bt, text="Remove selected", style="Red.TButton", command=self.remove).pack(side="left", padx=8)
        ttk.Button(bt, text="Add suggested Gujarat holidays...", style="Purple.TButton", command=self.suggest).pack(side="left")
        ttk.Button(bt, text="Save & close", style="Blue.TButton", command=self.done).pack(side="right")
        self.load()

    def load(self):
        t = self.tree
        t.delete(*t.get_children())
        try:
            y = int(self.year.get())
        except Exception:
            return
        if cal_ensure_year(self.cal, y):
            self.app.store.save_calendar(self.cal)
        for iso, nm in sorted(self.cal["holidays"].items()):
            if iso.startswith("%d-" % y):
                d = datetime.date.fromisoformat(iso)
                t.insert("", "end", iid=iso, values=(fmt_date(d), WEEKDAY_NAMES[d.weekday()], nm))

    def _set_wo(self):
        self.cal["weekly_off"] = WEEKDAY_NAMES.index(self.wo.get())

    def add(self):
        s = simpledialog.askstring(APP_NAME, "Holiday date (DD-MM-YYYY):", parent=self)
        d = parse_date_text(s) if s else None
        if not d:
            if s:
                messagebox.showwarning(APP_NAME, "Type the date like 14-11-2026.", parent=self)
            return
        nm = simpledialog.askstring(APP_NAME, "Name of the holiday (e.g. Diwali):", parent=self) or "Holiday"
        self.cal["holidays"][d.isoformat()] = nm.strip() or "Holiday"
        self.year.set(d.year)
        self.load()

    def remove(self):
        for iso in self.tree.selection():
            self.cal["holidays"].pop(iso, None)
        self.load()

    def suggest(self):
        y = int(self.year.get())
        sug = suggest_festival_holidays(y)
        if not sug:
            messagebox.showinfo(APP_NAME, "No suggestion list is available (the optional 'holidays' package is not installed). "
                                          "Use '+ Add holiday...' to type the dates.", parent=self)
            return
        win = tk.Toplevel(self)
        win.title("Suggested holidays %d" % y)
        win.geometry(GEO(520, 520))
        win.configure(bg=LIGHT)
        win.transient(self)
        win.grab_set()
        tk.Label(win, text="Select the holidays your clients give (Ctrl+click for many), then 'Add selected'.", bg=LIGHT, wraplength=WL(480),
                 justify="left").pack(anchor="w", padx=10, pady=8)
        lb = tk.Listbox(win, selectmode="extended", font=FNT(0), activestyle="none")
        lb.pack(fill="both", expand=True, padx=10)
        for iso, nm in sug:
            lb.insert("end", "%s   %s   %s" % (fmt_date(iso), WEEKDAY_NAMES[datetime.date.fromisoformat(iso).weekday()][:3], nm))

        def go():
            for i in lb.curselection():
                self.cal["holidays"][sug[i][0]] = sug[i][1]
            win.destroy()
            self.load()
        ttk.Button(win, text="Add selected", style="Green.TButton", command=go).pack(pady=10)

    def done(self):
        self.app.store.save_calendar(self.cal)
        self.app._refresh_month_info()
        self.destroy()


class App(tk.Tk if tk else object):
    def __init__(self):
        super().__init__()
        self.title("%s  v%s  -  EPFO ECR 2.0 text file builder" % (APP_NAME, APP_VERSION))
        self.geometry(GEO(1320, 860))
        self.minsize(1000, 680)
        try:
            if os.name == "nt":
                self.state("zoomed")
        except Exception:
            pass
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.app_settings = load_app_settings()
        UI["size"] = max(10, min(20, int(self.app_settings.get("font_size", 12) or 12)))
        set_font_size(self, UI["size"])
        self.store = self._init_store()
        self.calendar = self.store.load_calendar()
        self.client, self.client_data = "", {}
        self.emp_master = {}
        self.sources, self.cur = [], None
        self.copies = []
        self.records, self.results = [], []
        self.map_vars, self.map_boxes, self.map_marks = {}, {}, {}
        self._edit_entry = None
        self._skipped = 0
        self._loading = False
        self._build_ui()
        self._build_menu()
        self._refresh_clients()
        last = self.app_settings.get("last_client", "")
        if last in self.store.list_clients():
            self.client_var.set(last)
            self._select_client()
        self._update_ceiling_label()
        self._refresh_month_info()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if not self.store.list_clients(active_only=True):
            self.status.set("First create your employers:  click 'Employer master...'  >  '+ Add employer'.")
            self.after(400, self._open_employers)

    # ---------------------------------------------------------------- data folder
    def _init_store(self):
        root = self.app_settings.get("data_root")
        if not root:
            root = str(default_data_root())
            ok = messagebox.askyesno(
                APP_NAME, "All employer data, month folders and backups will be kept in:\n\n%s\n\n"
                          "Use this folder?  (No = choose another folder)" % root)
            if not ok:
                chosen = filedialog.askdirectory(title="Choose the folder for ECR Generator data")
                if chosen:
                    root = str(Path(chosen) / "ECR_Generator_Data")
            self.app_settings["data_root"] = root
            save_app_settings(self.app_settings)
        better = default_data_root()
        if on_system_drive(root) and not on_system_drive(better) and Path(root).exists() and not self.app_settings.get("d_drive_declined"):
            if messagebox.askyesno(APP_NAME, "Your data is on the C: drive:\n%s\n\nMove it to the D: drive?\n%s\n\n"
                                   "(The old folder is left untouched; you can delete it after checking.)" % (root, better)):
                try:
                    shutil.copytree(root, better, dirs_exist_ok=True)
                    root = str(better)
                    self.app_settings["data_root"] = root
                except Exception as exc:
                    messagebox.showerror(APP_NAME, "Could not copy to D: drive:\n%s\n\nContinuing with the old folder." % exc)
            else:
                self.app_settings["d_drive_declined"] = True
            save_app_settings(self.app_settings)
        try:
            return Store(root)
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Cannot use data folder %s:\n%s\n\nUsing a folder next to the program instead." % (root, exc))
            root = str(Path.cwd() / "ECR_Generator_Data")
            self.app_settings["data_root"] = root
            save_app_settings(self.app_settings)
            return Store(root)

    def _change_root(self):
        chosen = filedialog.askdirectory(title="Choose the folder for ECR Generator data")
        if not chosen:
            return
        new_root = Path(chosen) / "ECR_Generator_Data"
        if new_root.resolve() != self.store.root.resolve() and self.store.clients_dir.exists():
            if messagebox.askyesno(APP_NAME, "Copy the existing employer data to the new folder?"):
                try:
                    shutil.copytree(self.store.clients_dir, new_root / "Clients", dirs_exist_ok=True)
                except Exception as exc:
                    messagebox.showerror(APP_NAME, "Copy failed:\n%s" % exc)
                    return
        self.app_settings["data_root"] = str(new_root)
        save_app_settings(self.app_settings)
        self.store = Store(new_root)
        self._refresh_clients()
        self.client_var.set("")
        self.client = ""
        self.status.set("Data folder changed to %s" % new_root)

    # ---------------------------------------------------------------- layout
    def _build_menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="Backup now", command=lambda: self._do_backup(show_result=True))
        f.add_command(label="Open data folder", command=lambda: open_folder(self.store.root))
        f.add_command(label="Open backup folder", command=lambda: open_folder(self.store.backups_dir))
        f.add_command(label="Change data folder...", command=self._change_root)
        f.add_command(label="Delete selected month's data...", command=self._delete_month)
        f.add_command(label="Employer master...", command=self._open_employers)
        f.add_command(label="Filing status of all employers...", command=self._open_status)
        f.add_separator()
        f.add_command(label="Exit (backup is taken automatically)", command=self._on_close)
        m.add_cascade(label="File", menu=f)
        r = tk.Menu(m, tearoff=0)
        r.add_command(label="PF payment dates...", command=self._open_payments)
        r.add_command(label="Year-end PF report for tax audit (3CD)...", command=self._open_year_end)
        m.add_cascade(label="Reports", menu=r)
        v = tk.Menu(m, tearoff=0)
        v.add_command(label="Bigger text  (A+)", command=lambda: self._font_step(1))
        v.add_command(label="Smaller text  (A-)", command=lambda: self._font_step(-1))
        v.add_command(label="Normal text size", command=lambda: self._font_step(0))
        m.add_cascade(label="View", menu=v)
        self.config(menu=m)

    def _build_ui(self):
        banner = tk.Frame(self, bg=NAVY)
        banner.pack(fill="x")
        tk.Label(banner, text="  ECR GENERATOR", bg=NAVY, fg="white", font=FNT(10, True)).pack(side="left", pady=8)
        tk.Label(banner, text="EPFO ECR 2.0 text file builder  |  multi-client  |  wage ceiling Rs 25,000",
                 bg=NAVY, fg="#9DB7E8", font=FNT(0)).pack(side="left", padx=14, pady=(14, 0))
        for txt, d in (("A+", 1), ("A-", -1)):
            tk.Button(banner, text=txt, font=FNT(0, True), bg=BLUE, fg="white", activebackground="#1D4ED8", activeforeground="white",
                      relief="flat", width=3, command=lambda d=d: self._font_step(d)).pack(side="right", padx=(0, 4), pady=8)
        tk.Label(banner, text="Text size", bg=NAVY, fg="#9DB7E8").pack(side="right", padx=(10, 4))
        self.chip = tk.Label(banner, text="No employer selected", bg=BLUE, fg="white", font=FNT(0, True), padx=14, pady=6)
        self.chip.pack(side="right", padx=14)
        tk.Frame(self, bg=ORANGE, height=4).pack(fill="x")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.tab1, self.tab2, self.tab3 = ttk.Frame(self.nb), ttk.Frame(self.nb), ttk.Frame(self.nb)
        self.nb.add(self.tab1, text="  1  Client, month & files  ")
        self.nb.add(self.tab2, text="  2  Map columns  ")
        self.nb.add(self.tab3, text="  3  Review & export  ")
        self._build_tab1(self.tab1)
        self._build_tab2(self.tab2)
        self._build_tab3(self.tab3)
        self.status = tk.StringVar(value="Select the employer, choose the wage month and add the wage register file(s).")
        tk.Label(self, textvariable=self.status, bg="#DCE4F2", fg=NAVY, anchor="w", padx=10, pady=4).pack(fill="x", side="bottom")

    def _build_tab1(self, p):
        f1 = ttk.LabelFrame(p, text=" 1.  Client & wage month ", style="Blue.TLabelframe")
        f1.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(f1, text="Employer:").grid(row=0, column=0, sticky="e", padx=4, pady=6)
        self.client_var = tk.StringVar()
        self.client_cb = ttk.Combobox(f1, textvariable=self.client_var, width=36, state="readonly")
        self.client_cb.grid(row=0, column=1, sticky="w", padx=4)
        self.client_cb.bind("<<ComboboxSelected>>", lambda e: self._select_client())
        ttk.Button(f1, text="Employer master...", style="Green.TButton", command=self._open_employers).grid(row=0, column=2, padx=4)
        ttk.Button(f1, text="Filing status", style="Orange.TButton", command=self._open_status).grid(row=0, column=3, padx=4)
        ttk.Label(f1, text="PF Establishment ID:").grid(row=0, column=4, sticky="e", padx=(18, 4))
        self.est_var = tk.StringVar()
        tk.Label(f1, textvariable=self.est_var, bg="white", fg=NAVY, width=22, anchor="w", relief="sunken",
                 font=FNT(0, True, True)).grid(row=0, column=5, sticky="w")
        ttk.Button(f1, text="Employer folder", command=self._open_client_folder).grid(row=0, column=6, padx=6)

        today = datetime.date.today()
        prev = today.replace(day=1) - datetime.timedelta(days=1)
        ttk.Label(f1, text="Wage month:").grid(row=1, column=0, sticky="e", padx=4, pady=6)
        self.month_var = tk.StringVar(value=MONTHS[prev.month - 1])
        ttk.Combobox(f1, textvariable=self.month_var, values=MONTHS, width=12, state="readonly").grid(row=1, column=1, sticky="w", padx=4)
        self.year_var = tk.IntVar(value=prev.year)
        ttk.Spinbox(f1, from_=2014, to=2060, textvariable=self.year_var, width=7).grid(row=1, column=1, sticky="e", padx=4)
        ttk.Label(f1, text="Working days:").grid(row=1, column=2, sticky="e", padx=4)
        self.wd_var = tk.IntVar(value=26)
        self.wd_var.trace_add("write", lambda *a: self._refresh_cal_hint())
        ttk.Spinbox(f1, from_=20, to=31, textvariable=self.wd_var, width=5).grid(row=1, column=3, sticky="w", padx=4)
        self.ceiling_lbl = tk.Label(f1, text="", bg=BLUE, fg="white", font=FNT(-1, True), padx=10, pady=3)
        self.ceiling_lbl.grid(row=1, column=4, columnspan=2, sticky="w", padx=(18, 4))
        self.month_var.trace_add("write", lambda *a: (self._update_ceiling_label(), self._refresh_month_info(), self._update_chip()))
        self.year_var.trace_add("write", lambda *a: (self._update_ceiling_label(), self._refresh_month_info(), self._update_chip()))
        self.month_lbl = ttk.Label(f1, text="", foreground=GREY)
        self.month_lbl.grid(row=2, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 6))
        self.cal_lbl = tk.Label(f1, text="", bg=LIGHT, fg=NAVY, anchor="w")
        self.cal_lbl.grid(row=4, column=0, columnspan=5, sticky="w", padx=8, pady=(0, 6))
        ttk.Button(f1, text="Holidays / weekly off...", style="Teal.TButton", command=lambda: HolidayDialog(self, int(self.year_var.get()))).grid(
            row=4, column=5, columnspan=2, sticky="w", padx=4, pady=(0, 6))
        self.pay_lbl = tk.Label(f1, text="", bg=LIGHT, fg="#B45309", font=FNT(0, True), anchor="w")
        self.pay_lbl.grid(row=3, column=0, columnspan=5, sticky="w", padx=8, pady=(0, 6))
        self.pay_btn = ttk.Button(f1, text="Enter payment date", style="Orange.TButton", command=self._pay_now)
        self.pay_btn.grid(row=3, column=5, columnspan=2, sticky="w", padx=4)
        self.reopen_btn = ttk.Button(f1, text="Reopen saved work of this month", style="Orange.TButton", command=self._reopen_month)
        self.reopen_btn.grid(row=2, column=4, columnspan=2, sticky="w", padx=8, pady=(0, 6))

        f2 = ttk.LabelFrame(p, text=" 2.  Wage register file(s) of this month - add one or many ", style="Green.TLabelframe")
        f2.pack(fill="both", expand=True, padx=10, pady=4)
        bt = ttk.Frame(f2)
        bt.pack(fill="x", padx=6, pady=6)
        ttk.Button(bt, text="+ Add wage register file(s)...", style="Green.TButton", command=self._add_files).pack(side="left")
        ttk.Button(bt, text="Remove selected", style="Red.TButton", command=self._remove_file).pack(side="left", padx=8)
        tk.Label(bt, text="Every file may have its own layout; all members are combined into one ECR.",
                 bg=LIGHT, fg=GREY).pack(side="left", padx=10)
        self.files_tree = Tree(f2, columns=("n", "file", "sheet", "rows", "state"), show="headings", height=3, selectmode="browse")
        for k, t, w, a in (("n", "#", 40, "center"), ("file", "File", 520, "w"), ("sheet", "Sheet", 140, "w"),
                           ("rows", "Rows below header", 130, "center"), ("state", "Column mapping", 220, "w")):
            self.files_tree.heading(k, text=t)
            self.files_tree.column(k, width=w, anchor=a)
        self.files_tree.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.files_tree.tag_configure("ok", background="#E7F6EC")
        self.files_tree.tag_configure("bad", background="#FDE2E2")
        self.files_tree.bind("<Double-1>", lambda e: self._goto_mapping())

        f3 = ttk.LabelFrame(p, text=" 3.  UAN source - earlier months' ECR text files ", style="Purple.TLabelframe")
        f3.pack(fill="x", padx=10, pady=4)
        ttk.Button(f3, text="+ Add earlier ECR text / Excel file(s)...", style="Purple.TButton",
                   command=lambda: self.import_uan_files(self, self.emp_master, save=True)).grid(row=0, column=0, padx=6, pady=6)
        ttk.Button(f3, text="Employee master (view / edit)...", style="Blue.TButton", command=self._open_master).grid(row=0, column=1, padx=6)
        self.master_lbl = tk.Label(f3, text="", bg=LIGHT, fg=PURPLE, font=FNT(0, True))
        self.master_lbl.grid(row=0, column=2, padx=14)
        tk.Label(f3, bg=LIGHT, fg=GREY, justify="left", text=(
            "Members whose UAN is blank / missing in the register are matched by NAME with this list. "
            "Anything still missing can be typed in on the review page.")).grid(row=1, column=0, columnspan=3, sticky="w", padx=8, pady=(0, 6))

        f4 = ttk.LabelFrame(p, text=" 4.  Options ", style="Orange.TLabelframe")
        f4.pack(fill="x", padx=10, pady=4)
        self.opt_skip0 = tk.BooleanVar(value=False)
        self.opt_round = tk.StringVar(value="nearest")
        ttk.Checkbutton(f4, variable=self.opt_skip0, text="Leave out members with zero wages").grid(row=0, column=0, padx=8, pady=6, sticky="w")
        ttk.Label(f4, text="Half-day NCP rounding:").grid(row=0, column=1, padx=(30, 4))
        ttk.Combobox(f4, textvariable=self.opt_round, values=["nearest", "up", "down"], width=9, state="readonly").grid(row=0, column=2)
        tk.Label(f4, text="NCP days = working days - present days.   Contributions are always on the wage ceiling.",
                 bg=LIGHT, fg=GREY).grid(row=0, column=3, padx=30)

        nav = ttk.Frame(p)
        nav.pack(fill="x", padx=10, pady=8)
        ttk.Button(nav, text="Next:  map columns  >>", style="Blue.TButton", command=self._goto_mapping).pack(side="right")
        self.del_btn = ttk.Button(nav, text="Delete this month's data...", style="Red.TButton", command=self._delete_month)
        self.del_btn.pack(side="left")
        # keep the Next button visible even when the text size is large
        kids = [(w, w.pack_info()) for w in p.pack_slaves() if w is not nav]
        nav.pack_forget()
        nav.pack(side="bottom", fill="x", padx=10, pady=8)
        for w, info in kids:
            w.pack_forget()
            w.pack(**info)

    def _build_tab2(self, p):
        top = ttk.LabelFrame(p, text=" File being mapped ", style="Blue.TLabelframe")
        top.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(top, text="File:").grid(row=0, column=0, sticky="e", padx=4, pady=6)
        self.file_var = tk.StringVar()
        self.file_cb = ttk.Combobox(top, textvariable=self.file_var, width=60, state="readonly")
        self.file_cb.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
        self.file_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_file())
        ttk.Label(top, text="Sheet:").grid(row=0, column=4, sticky="e", padx=(14, 4))
        self.sheet_var = tk.StringVar()
        self.sheet_cb = ttk.Combobox(top, textvariable=self.sheet_var, width=22, state="readonly")
        self.sheet_cb.grid(row=0, column=5, sticky="w")
        self.sheet_cb.bind("<<ComboboxSelected>>", lambda e: self._change_sheet())
        ttk.Label(top, text="Header row no.:").grid(row=1, column=0, sticky="e", padx=4, pady=6)
        self.hdr_var = tk.IntVar(value=1)
        ttk.Spinbox(top, from_=1, to=300, textvariable=self.hdr_var, width=5).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(top, text="Header rows:").grid(row=1, column=2, sticky="e", padx=4)
        self.span_var = tk.IntVar(value=1)
        ttk.Spinbox(top, from_=1, to=3, textvariable=self.span_var, width=4).grid(row=1, column=3, sticky="w")
        ttk.Button(top, text="Reload with these header settings", style="Teal.TButton", command=self._reload_header).grid(row=1, column=4, columnspan=2, sticky="w", padx=14)

        mid = ttk.Frame(p)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        f3 = ttk.LabelFrame(mid, text=" Column mapping ", style="Green.TLabelframe")
        f3.pack(side="left", fill="y", padx=(0, 8))
        for i, (key, label, req, *_r) in enumerate(FIELDS):
            ttk.Label(f3, text=label + (" *" if req else "")).grid(row=i, column=0, sticky="e", padx=4, pady=3)
            var = tk.StringVar(value=NOT_MAPPED)
            cb = ttk.Combobox(f3, textvariable=var, width=30, state="readonly", values=[NOT_MAPPED])
            cb.grid(row=i, column=1, padx=4, pady=3)
            mark = tk.Label(f3, text="", width=26, anchor="w", font=FNT(-1, True), bg=LIGHT)
            mark.grid(row=i, column=2, padx=4)
            self.map_vars[key], self.map_boxes[key], self.map_marks[key] = var, cb, mark
            var.trace_add("write", lambda *a: self._update_marks())
        f4 = ttk.LabelFrame(mid, text=" Register preview ", style="Teal.TLabelframe")
        f4.pack(side="left", fill="both", expand=True)
        self.prev_tree = Tree(f4, show="headings", height=12)
        xs = ttk.Scrollbar(f4, orient="horizontal", command=self.prev_tree.xview)
        ys = ttk.Scrollbar(f4, orient="vertical", command=self.prev_tree.yview)
        self.prev_tree.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.prev_tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="we")
        f4.rowconfigure(0, weight=1)
        f4.columnconfigure(0, weight=1)
        nav = ttk.Frame(p)
        nav.pack(fill="x", padx=10, pady=8)
        ttk.Button(nav, text="<<  Back", command=lambda: self.nb.select(0)).pack(side="left")
        ttk.Button(nav, text="Generate & review  >>", style="Green.TButton", command=self._generate).pack(side="right")

    def _build_tab3(self, p):
        top = ttk.Frame(p)
        top.pack(fill="x", padx=10, pady=(10, 4))
        self.b_members = Badge(top, "Members: 0", BLUE)
        self.b_err = Badge(top, "Errors: 0", GREEN)
        self.b_warn = Badge(top, "Warnings: 0", ORANGE)
        self.b_uan = Badge(top, "Missing UAN: 0", GREEN)
        self.b_out = Badge(top, "Left out: 0", GREY)
        for b in (self.b_members, self.b_err, self.b_warn, self.b_uan, self.b_out):
            b.pack(side="left", padx=4)
        tk.Label(top, text="Double-click a cell to edit (e.g. type a UAN)  |  tick the 58+ box for members aged 58 or more  |  right-click for more",
                 bg=LIGHT, fg=GREY).pack(side="left", padx=14)
        rowc = ttk.Frame(p)
        rowc.pack(fill="x", padx=14)
        self.cmp_lbl = tk.Label(rowc, text="", bg=LIGHT, fg=TEAL, font=FNT(0, True))
        self.cmp_lbl.pack(side="left")

        fr = ttk.Frame(p)
        fr.pack(fill="both", expand=True, padx=10)
        self.tree = Tree(fr, columns=[c[0] for c in REVIEW_COLS], show="headings", selectmode="extended")
        for key, title, w, anchor in REVIEW_COLS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=w, anchor=anchor, stretch=(key == "remarks"))
        ys = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(fr, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="we")
        fr.rowconfigure(0, weight=1)
        fr.columnconfigure(0, weight=1)
        self.tree.tag_configure("E", background="#FCD5D8")
        self.tree.tag_configure("W", background="#FFF1C2")
        self.tree.tag_configure("OK", background="#E3F6E8")
        self.tree.tag_configure("X", background="#ECECEC", foreground="#8A8A8A")
        self.tree.tag_configure("N", background="#DCE8FB")
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<Button-1>", self._on_click, add="+")
        self.tree.bind("<Button-3>", self._on_right)
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Mark as NON-EPS member (age 58+ / not eligible)", command=lambda: self._set_exempt(True))
        self.menu.add_command(label="Mark as EPS member", command=lambda: self._set_exempt(False))
        self.menu.add_separator()
        self.menu.add_command(label="Leave this row out of the file", command=lambda: self._set_excluded(True))
        self.menu.add_command(label="Include this row", command=lambda: self._set_excluded(False))
        self.menu.add_separator()
        self.menu.add_command(label="Revert my edits on this row", command=self._revert)

        cards = ttk.Frame(p)
        cards.pack(fill="x", padx=10, pady=8)
        self.cards = {}
        for key, title, color in (("members", "Members in ECR", BLUE), ("epf", "EPF wages", TEAL),
                                  ("ac01", "A/c 01  (EE + ER)", GREEN), ("ac10", "A/c 10  (EPS)", PURPLE),
                                  ("admin", "A/c 02 + 21  (admin + EDLI)", ORANGE), ("total", "TOTAL PAYABLE (indicative)", NAVY)):
            c = Card(cards, title, color)
            c.pack(side="left", fill="x", expand=True, padx=4)
            self.cards[key] = c

        ds = self.app_settings.get("docs", {})
        df = ttk.LabelFrame(p, text=" Other documents made from the same file ", style="Teal.TLabelframe")
        df.pack(fill="x", padx=10, pady=(0, 6))
        self.d_wage = tk.BooleanVar(value=ds.get("wage", True))
        self.d_att = tk.BooleanVar(value=ds.get("att", True))
        self.d_slip = tk.BooleanVar(value=ds.get("slip", True))
        self.d_slip1 = tk.BooleanVar(value=ds.get("slip1", False))
        self.d_gap = tk.DoubleVar(value=ds.get("gap", 0.0))
        self.d_hol = tk.BooleanVar(value=ds.get("hol", True))
        self.d_pat = tk.IntVar(value=ds.get("pat", 1))
        for i, (var, txt) in enumerate(((self.d_wage, "Form 13  Wage register (PDF + Excel)"), (self.d_att, "Form 14  Muster roll / attendance (PDF + Excel)"),
                                        (self.d_slip, "Form V  Salary slips - one combined PDF"), (self.d_slip1, "Form V  Salary slips - separate PDF per employee"))):
            ttk.Checkbutton(df, variable=var, text=txt).grid(row=i // 2, column=i % 2, sticky="w", padx=10, pady=3)
        gf = ttk.Frame(df)
        gf.grid(row=0, column=2, rowspan=2, padx=20)
        ttk.Label(gf, text="Blank space at top\nfor letterhead (cm):").pack(side="left", padx=(0, 6))
        ttk.Spinbox(gf, from_=0, to=8, increment=0.5, textvariable=self.d_gap, width=5).pack(side="left")
        gf2 = ttk.Frame(df)
        gf2.grid(row=0, column=3, rowspan=2, padx=10)
        ttk.Checkbutton(gf2, variable=self.d_hol, text="Public holidays are paid").pack(anchor="w")
        pf_ = ttk.Frame(gf2)
        pf_.pack(anchor="w")
        ttk.Label(pf_, text="Attendance pattern no.:").pack(side="left")
        ttk.Spinbox(pf_, from_=1, to=99, textvariable=self.d_pat, width=4).pack(side="left", padx=4)
        bt = ttk.Frame(p)
        bt.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bt, text="<<  Back", command=lambda: self.nb.select(1)).pack(side="left")
        self.fix_btn = ttk.Button(bt, text="Missing UANs...", style="Purple.TButton", command=self._fix_uans)
        self.fix_btn.pack(side="left", padx=10)
        ttk.Button(bt, text="Month folder", command=self._open_month_folder).pack(side="left")
        ttk.Button(bt, text="Compare with last month", style="Teal.TButton", command=self._compare).pack(side="left", padx=10)
        ttk.Button(bt, text="SAVE EVERYTHING", style="Orange.TButton",
                   command=lambda: self._export_txt(True)).pack(side="right")
        ttk.Button(bt, text="Save ECR + PF Excel", style="Green.TButton", command=self._export_txt).pack(side="right", padx=8)
        self.pf_xlsx = tk.BooleanVar(value=True)
        ttk.Checkbutton(bt, variable=self.pf_xlsx, text="also save PF-format Excel").pack(side="right", padx=8)
        ttk.Button(bt, text="Audit report", style="Blue.TButton", command=self._export_xlsx).pack(side="right", padx=4)
        # bottom blocks are packed first so they never get clipped when the text size is large
        fr.pack_forget()
        for w, pad in ((bt, (0, 10)), (df, (0, 6)), (cards, 8)):
            w.pack_forget()
            w.pack(side="bottom", fill="x", padx=10, pady=pad)
        fr.pack(fill="both", expand=True, padx=10)

    # ---------------------------------------------------------------- small UI helpers
    def _update_chip(self):
        if hasattr(self, "chip"):
            self.chip.config(text=("%s   |   %s %s" % (self.client, self.month_var.get(), self.year_var.get())) if self.client else "No employer selected")

    def _update_master_label(self):
        self.master_lbl.config(text="Employees in master: %d" % len(self.emp_master))

    def _update_ceiling_label(self):
        try:
            y, m = int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1
        except Exception:
            return
        if ym_key(y, m) >= FIRST_SUPPORTED:
            self.ceiling_lbl.config(text="PF wage ceiling: Rs %s" % money(ceiling_for(y, m)), bg=BLUE)
        else:
            self.ceiling_lbl.config(text="Before Oct-2026: ceiling Rs 15,000 (outside scope)", bg=ORANGE)

    def _update_marks(self):
        both_missing = all(self.map_vars[k].get() == NOT_MAPPED for k in ("present", "ncp"))
        for key, _l, req, *_r in FIELDS:
            mapped = self.map_vars[key].get() != NOT_MAPPED
            if mapped:
                txt, col = "OK", GREEN
            elif req:
                txt, col = "REQUIRED", RED
            elif key in ("present", "ncp") and both_missing:
                txt, col = "need Present OR NCP", RED
            else:
                txt, col = FIELD_HINT.get(key, "optional"), GREY
            self.map_marks[key].config(text=("✔ " if mapped else "") + txt, fg=col)

    # ---------------------------------------------------------------- clients
    def _refresh_clients(self):
        self.client_cb["values"] = self.store.list_clients(active_only=True)

    def _open_employers(self):
        self._save_client()
        EmployerDialog(self)

    def _open_status(self):
        StatusDialog(self, int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1)

    def choose_client(self, name):
        self._refresh_clients()
        if name not in self.store.list_clients(active_only=True):
            messagebox.showinfo(APP_NAME, "'%s' is archived. Restore it in the Employer master first." % name)
            return
        self.client_var.set(name)
        self._select_client()
        self.nb.select(0)

    def _reload_employer(self):
        """Re-read the current employer's details after the Employer master was edited."""
        if not self.client:
            return
        if self.client not in self.store.list_clients(active_only=True):
            self.client_var.set("")
            self.client = ""
            self.est_var.set("")
            self._update_chip()
            return
        self.client_data = self.store.load_client(self.client)
        self.est_var.set(self.client_data.get("est_code", ""))

    def _select_client(self):
        self._save_client()
        self.client = self.client_var.get().strip()
        if not self.client:
            return
        data = self.store.load_client(self.client)
        self.client_data = data
        self.est_var.set(data.get("est_code", ""))
        o = {**DEFAULT_OPTIONS, **data.get("options", {})}
        self.wd_var.set(o["working_days"])
        self.opt_round.set(o["ncp_round"])
        self.opt_skip0.set(o["skip_zero"])
        self.emp_master = self.store.load_master(self.client)
        self.app_settings["last_client"] = self.client
        save_app_settings(self.app_settings)
        self.sources, self.cur, self.records, self.results, self.copies = [], None, [], [], []
        self._refresh_files()
        self._show_source(None)
        self._update_master_label()
        self._update_chip()
        self._refresh_month_info()
        self.status.set("Client '%s' selected (%d members in employee master)." % (self.client, len(self.emp_master)))

    def _current_options(self):
        return {"working_days": self.wd_var.get(), "ncp_round": self.opt_round.get(), "skip_zero": self.opt_skip0.get()}

    def _save_client(self):
        if not self.client:
            return
        self._commit_mapping()
        data = dict(self.client_data)
        data["options"] = self._current_options()
        if self.cur is not None and self.cur < len(self.sources):
            src = self.sources[self.cur]
            hdr = build_headers(src["rows"], src["header_row"], src["header_span"])
            data["headers"] = {k: hdr[i] for k, i in src["mapping"].items() if i < len(hdr)}
            data["sheet"] = src["sheet"]
        self.client_data = data
        try:
            self.store.save_client(self.client, data)
        except Exception:
            pass

    def _open_master(self):
        if not self.client:
            messagebox.showinfo(APP_NAME, "Select an employer first (create it in the Employer master).")
            return
        MasterDialog(self, self.client)

    def import_uan_files(self, parent, master, save=False):
        """Read UAN + name pairs from earlier ECR text files / Excel lists into `master`."""
        if not self.client:
            messagebox.showinfo(APP_NAME, "Select an employer first (create it in the Employer master).", parent=parent)
            return None
        paths = filedialog.askopenfilenames(parent=parent, title="Earlier ECR text file(s) or Excel/CSV list(s) with UAN and name",
                                            initialdir=self.app_settings.get("last_dir") or None,
                                            filetypes=[("ECR text / Excel / CSV", "*.txt *.xls *.xlsx *.xlsm *.csv"), ("All", "*.*")])
        if not paths:
            return None
        read = new = 0
        problems = []
        for p in paths:
            try:
                found = import_master_file(p)
            except Exception as exc:
                problems.append("%s: %s" % (Path(p).name, exc))
                continue
            if not found:
                problems.append("%s: no UAN / name pairs found" % Path(p).name)
            for u, n in found.items():
                read += 1
                if u not in master:
                    new += 1
                    master[u] = {"name": n, "non_eps": False}
                else:
                    master[u]["name"] = n
        if save:
            self.store.save_master(self.client, master)
            self._update_master_label()
            if self.records:
                self._recompute()
        msg = "%d employee entries read from %d file(s); %d new." % (read, len(paths), new)
        if problems:
            msg += "\n\nProblems:\n" + "\n".join(problems)
        messagebox.showinfo(APP_NAME, msg, parent=parent)
        return new

    def _open_client_folder(self):
        if self.client:
            open_folder(self.store.client_dir(self.client))

    def _month_dir(self, create=True):
        return self.store.month_dir(self.client, int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1, create)

    def _open_month_folder(self):
        if self.client:
            open_folder(self._month_dir())

    def _refresh_month_info(self):
        self._refresh_pay_hint()
        self._refresh_cal_hint()
        if not hasattr(self, "month_lbl"):
            return
        if not self.client:
            self.month_lbl.config(text="")
            self.reopen_btn.state(["disabled"])
            self.del_btn.state(["disabled"])
            return
        try:
            d = self._month_dir(create=False)
        except Exception:
            return
        has = (d / "month_state.json").exists()
        self.month_lbl.config(text="Month folder: %s%s" % (d, "    (saved work found)" if has else ""))
        self.reopen_btn.state(["!disabled"] if has else ["disabled"])
        self.del_btn.state(["!disabled"] if d.exists() and any(d.iterdir()) else ["disabled"])

    # ---------------------------------------------------------------- wage register files
    def _saved_headers(self):
        return self.client_data.get("headers")

    def _add_files(self):
        if not self.client:
            messagebox.showinfo(APP_NAME, "Select an employer first (create it in the Employer master).")
            return
        paths = filedialog.askopenfilenames(title="Select the client's wage register file(s) - you may select several",
                                            initialdir=self.app_settings.get("last_dir") or None,
                                            filetypes=[("Excel / CSV", "*.xls *.xlsx *.xlsm *.csv *.htm *.html"), ("All files", "*.*")])
        for p in paths:
            self.add_source(p)
        if paths:
            self.app_settings["last_dir"] = str(Path(paths[0]).parent)
            save_app_settings(self.app_settings)

    def add_source(self, path, sheet=None):
        if any(s["path"] == str(path) and s["sheet"] == (sheet or s["sheet"]) for s in self.sources):
            return None
        try:
            src = load_source(path, sheet or self.client_data.get("sheet"), self._saved_headers())
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Cannot read %s:\n%s" % (Path(path).name, exc))
            return None
        first = not self.sources
        self.sources.append(src)
        if first:
            self.after(300, self._ask_previous_payment)
        self._refresh_files()
        self._show_source(len(self.sources) - 1)
        self.status.set("%d wage register file(s) added. Check the column mapping on the next page." % len(self.sources))
        return src

    def _remove_file(self):
        sel = self.files_tree.selection()
        if not sel:
            return
        i = int(sel[0])
        del self.sources[i]
        self._refresh_files()
        self._show_source(0 if self.sources else None)

    def _refresh_files(self):
        t = self.files_tree
        t.delete(*t.get_children())
        for i, s in enumerate(self.sources):
            miss = missing_columns(s["mapping"])
            n = max(0, len(s["rows"]) - s["header_row"] - s["header_span"])
            t.insert("", "end", iid=str(i), tags=("bad" if miss else "ok",),
                     values=(i + 1, s["name"], s["sheet"], n, "Check: " + ", ".join(miss) if miss else ("OK - mapped (" + ", ".join(FIELD_LABEL[k] for k in s["inferred"]) + " found from data - please verify)" if s.get("inferred") else "OK - all required columns mapped")))
        self.file_cb["values"] = ["%d.  %s" % (i + 1, s["name"]) for i, s in enumerate(self.sources)]

    def _goto_mapping(self):
        if not self.sources:
            messagebox.showinfo(APP_NAME, "Add at least one wage register file first.")
            return
        self.nb.select(1)

    # ---------------------------------------------------------------- column mapping (tab 2)
    def _commit_mapping(self):
        if self._loading or self.cur is None or self.cur >= len(self.sources):
            return
        m = {}
        for key in FIELD_KEYS:
            i = self._mapped_index(key)
            if i is not None:
                m[key] = i
        self.sources[self.cur]["mapping"] = m

    def _show_source(self, i):
        """Load source #i into the mapping page."""
        self._loading = True
        try:
            self.cur = i
            if i is None or i >= len(self.sources):
                self.cur = None
                self.file_var.set("")
                self.sheet_var.set("")
                self.sheet_cb["values"] = []
                self.prev_tree.delete(*self.prev_tree.get_children())
                for key in FIELD_KEYS:
                    self.map_boxes[key]["values"] = [NOT_MAPPED]
                    self.map_vars[key].set(NOT_MAPPED)
                self._update_marks()
                return
            s = self.sources[i]
            self.file_var.set("%d.  %s" % (i + 1, s["name"]))
            self.sheet_cb["values"] = s["sheets"]
            self.sheet_var.set(s["sheet"])
            self.hdr_var.set(s["header_row"] + 1)
            self.span_var.set(s["header_span"])
            hdr = build_headers(s["rows"], s["header_row"], s["header_span"])
            labels = [NOT_MAPPED] + ["%s: %s" % (col_letter(j), h) for j, h in enumerate(hdr)]
            for key in FIELD_KEYS:
                self.map_boxes[key]["values"] = labels
                j = s["mapping"].get(key)
                self.map_vars[key].set(NOT_MAPPED if j is None or j >= len(hdr) else "%s: %s" % (col_letter(j), hdr[j]))
            self._fill_preview(s, hdr)
        finally:
            self._loading = False
        self._update_marks()

    def _pick_file(self):
        self._commit_mapping()
        try:
            self._show_source(int(self.file_var.get().split(".")[0]) - 1)
        except Exception:
            pass
        self._refresh_files()

    def _replace_current(self, **kw):
        self._commit_mapping()
        s = self.sources[self.cur]
        try:
            new = load_source(s["path"], kw.get("sheet", s["sheet"]), self._saved_headers(), kw.get("header"))
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Cannot reload:\n%s" % exc)
            return
        self.sources[self.cur] = new
        self._show_source(self.cur)
        self._refresh_files()

    def _change_sheet(self):
        if self.cur is not None:
            self._replace_current(sheet=self.sheet_var.get())

    def _reload_header(self):
        if self.cur is not None:
            self._replace_current(header=(max(0, self.hdr_var.get() - 1), max(1, self.span_var.get())))

    def _mapped_index(self, key):
        v = self.map_vars[key].get()
        if v == NOT_MAPPED or ":" not in v:
            return None
        n = 0
        for ch in v.split(":", 1)[0]:
            n = n * 26 + (ord(ch) - 64)
        return n - 1

    def _fill_preview(self, s, hdr):
        t = self.prev_tree
        t.delete(*t.get_children())
        cols = ["c%d" % i for i in range(len(hdr))]
        t["columns"] = cols
        for i, h in enumerate(hdr):
            t.heading(cols[i], text="%s: %s" % (col_letter(i), h))
            t.column(cols[i], width=110, stretch=False)
        shown = 0
        for r in s["rows"][s["header_row"] + s["header_span"]:]:
            if all(c is None for c in r):
                continue
            t.insert("", "end", values=["" if c is None else c for c in r])
            shown += 1
            if shown >= 14:
                break

    # ---------------------------------------------------------------- generate
    def _cfg(self):
        by_name = {}
        for u, d in self.emp_master.items():
            by_name.setdefault(name_key(d.get("name", "")), set()).add(u)
        o = self._current_options()
        return {"year": int(self.year_var.get()), "month": MONTHS.index(self.month_var.get()) + 1,
                "working_days": o["working_days"], "ncp_round": o["ncp_round"], "skip_zero": o["skip_zero"],
                "exempt": {u for u, d in self.emp_master.items() if d.get("non_eps")}, "master_by_name": by_name,
                "master_names": {u: d.get("name", "") for u, d in self.emp_master.items()}}

    def _generate(self):
        if not self.client:
            messagebox.showwarning(APP_NAME, "Select an employer first (create it in the Employer master).")
            return
        self._ask_previous_payment()
        if not self.sources:
            messagebox.showwarning(APP_NAME, "Add a wage register file first.")
            return
        self._commit_mapping()
        problems = ["%s: %s" % (s["name"], ", ".join(missing_columns(s["mapping"]))) for s in self.sources if missing_columns(s["mapping"])]
        if problems:
            self._refresh_files()
            messagebox.showwarning(APP_NAME, "Please map the required columns first:\n\n  " + "\n  ".join(problems))
            return
        cfg = self._cfg()
        if ym_key(cfg["year"], cfg["month"]) < FIRST_SUPPORTED:
            if not messagebox.askyesno(APP_NAME,
                    "This program is meant for wage months from October 2026 (ceiling Rs 25,000).\n"
                    "For earlier months the ceiling of Rs 15,000 is used and September 2026 (a split month) "
                    "is NOT handled.\n\nContinue anyway?"):
                return
        self.records, self._skipped = collect_records(self.sources)
        if not self.records:
            messagebox.showwarning(APP_NAME, "No member rows found below the header row.")
            return
        self._copy_registers_to_month()
        self._recompute()
        self.nb.select(2)
        self._save_client()
        self._refresh_month_info()
        n = self._uan_problem_items()
        if n:
            if messagebox.askyesno(APP_NAME, "%d member(s) have no valid UAN.\n\nEnter the missing UANs now?" % len(n)):
                self._fix_uans()

    def _copy_registers_to_month(self):
        d = self._month_dir()
        self.copies = []
        for i, s in enumerate(self.sources, 1):
            src = Path(s["path"])
            dest = src if src.parent.resolve() == d.resolve() else d / ("Register_%d_%s" % (i, src.name))
            try:
                if src.resolve() != dest.resolve():
                    shutil.copy2(src, dest)
                self.copies.append(dest.name)
            except Exception:
                self.copies.append("")

    def _save_month_state(self):
        if not self.client or not self.records or not self.copies or not all(self.copies):
            return
        state = {
            "sources": [{"register": self.copies[i], "sheet": s["sheet"], "header_row": s["header_row"],
                         "header_span": s["header_span"], "mapping": s["mapping"]} for i, s in enumerate(self.sources)],
            "ovr": {r["key"]: encode_ovr(r["ovr"]) for r in self.records if r["ovr"]},
            "options": self._current_options(), "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        try:
            (self._month_dir() / "month_state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")
        except Exception:
            pass

    def _delete_month(self):
        """Remove everything saved for the selected employer + month (ECR, Excel, registers, slips, saved work)."""
        if not self.client:
            return
        d = self._month_dir(create=False)
        if not d.exists() or not any(d.iterdir()):
            messagebox.showinfo(APP_NAME, "There is no saved data for this month.")
            return
        names = sorted(p.name for p in d.iterdir())
        label = "%s %s - %s" % (self.month_var.get(), self.year_var.get(), self.client)
        if not messagebox.askyesno(APP_NAME, "Delete ALL data of %s ?\n\nFolder: %s\n\nFiles: %s%s\n\n"
                                              "You can then upload the corrected wage register again.\n"
                                              "(The folder is moved to the 'Deleted' folder inside your data folder, so it can still be recovered by hand.)"
                                   % (label, d, ", ".join(names[:8]), " ..." if len(names) > 8 else "")):
            return
        if not messagebox.askyesno(APP_NAME, "Are you sure?  Delete the data of %s." % label):
            return
        try:
            trash = Path(self.store.root) / "Deleted"
            trash.mkdir(parents=True, exist_ok=True)
            target = trash / ("%s__%s__%s" % (safe_name(self.client), d.name, datetime.datetime.now().strftime("%Y%m%d_%H%M%S")))
            shutil.move(str(d), str(target))
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Could not delete (is a file of that folder open in Excel / PDF viewer?):\n%s" % exc)
            return
        self.sources, self.cur, self.records, self.results, self.copies = [], None, [], [], []
        self._refresh_files()
        self._show_source(None)
        try:
            self._refresh_tree()
        except Exception:
            pass
        self._refresh_month_info()
        self.nb.select(0)
        self.status.set("Data of %s deleted. Add the corrected wage register file(s) to start again." % label)
        messagebox.showinfo(APP_NAME, "Data of %s deleted.\n\nAdd the corrected wage register again to prepare a fresh ECR.\n"
                                      "(PF payment dates you entered are kept.)" % label)

    def _reopen_month(self):
        d = self._month_dir(create=False)
        try:
            st = json.loads((d / "month_state.json").read_text(encoding="utf-8"))
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Saved work could not be read:\n%s" % exc)
            return
        o = {**DEFAULT_OPTIONS, **st.get("options", {})}
        self.wd_var.set(o["working_days"]); self.opt_round.set(o["ncp_round"]); self.opt_skip0.set(o["skip_zero"])
        sources, copies = [], []
        for e in st["sources"]:
            reg = d / e["register"]
            if not reg.exists():
                messagebox.showerror(APP_NAME, "The saved register copy is missing:\n%s" % reg)
                return
            try:
                src = load_source(str(reg), e["sheet"], None, (e["header_row"], e["header_span"]))
            except Exception as exc:
                messagebox.showerror(APP_NAME, "Cannot read %s:\n%s" % (reg.name, exc))
                return
            src["mapping"] = {k: v for k, v in e["mapping"].items()}
            sources.append(src)
            copies.append(e["register"])
        self.sources, self.copies = sources, copies
        self._refresh_files()
        self._show_source(0)
        self.records, self._skipped = collect_records(self.sources)
        for rec in self.records:
            rec["ovr"] = decode_ovr(st.get("ovr", {}).get(rec["key"], {}))
        self._recompute()
        self.nb.select(2)
        self.status.set("Reopened saved work of this month (saved %s)." % st.get("saved_at", ""))

    def _recompute(self):
        self.results = build_rows(self.records, self._cfg())
        self._refresh_tree()
        self._save_month_state()

    def _uan_problem_items(self):
        return [(i, r) for i, r in enumerate(self.results) if not r["excluded"] and uan_problem(r)]

    def _refresh_tree(self):
        t = self.tree
        sel = t.selection()
        t.delete(*t.get_children())
        for i, r in enumerate(self.results):
            remarks = " | ".join("[%s] %s" % ("ERR" if l == "E" else "warn" if l == "W" else "info", m) for l, m in r["issues"])
            if r["exempt"]:
                remarks = "[non-EPS] " + remarks
            pres = "" if r["present"] is None else format(Decimal(r["present"]).normalize(), "f")
            vals = [i + 1, r["src"], r["uan"], r["name"], "\u2611" if r["exempt"] else "\u2610", pres, r["gross"], r["epf"], r["eps_w"], r["edli"],
                    r["ee"], r["eps"], r["er"], r["ncp"], r["refund"], remarks]
            if r["excluded"]:
                tag = "X"
            elif r["level"] == "E":
                tag = "E"
            elif r["level"] == "W":
                tag = "W"
            elif r["exempt"]:
                tag = "N"
            else:
                tag = "OK"
            t.insert("", "end", iid=str(i), values=vals, tags=(tag,))
        for s in sel:
            if t.exists(s):
                t.selection_add(s)
        s = summarize(self.results)
        self.summary = s
        nmiss = len(self._uan_problem_items())
        self.b_members.set("Members in ECR: %d" % s["members"], BLUE)
        self.b_err.set("Errors: %d" % s["errors"], RED if s["errors"] else GREEN)
        self.b_warn.set("Warnings: %d" % s["warnings"], ORANGE if s["warnings"] else GREEN)
        self.b_uan.set("Missing / wrong UAN: %d" % nmiss, PURPLE if nmiss else GREEN)
        self.b_out.set("Left out: %d" % s["left_out"], GREY)
        self.fix_btn.config(text="Missing UANs (%d)..." % nmiss)
        self.cards["members"].set(str(s["members"]))
        self.cards["epf"].set("Rs " + money(s["epf"]))
        self.cards["ac01"].set("Rs " + money(s["ac01"]))
        self.cards["ac10"].set("Rs " + money(s["ac10"]))
        self.cards["admin"].set("Rs " + money(s["ac02"] + s["ac21"]))
        self.cards["total"].set("Rs " + money(s["total"]))
        self._update_compare_hint()

    # ---------------------------------------------------------------- missing UANs

    def _fix_uans(self):
        items = self._uan_problem_items()
        if not items:
            messagebox.showinfo(APP_NAME, "All members in the file have a valid UAN.")
            return
        FixUanDialog(self, items)

    def apply_uan_fixes(self, pairs):
        """pairs: [(record index, uan)] - set on the records and remember them in the employee master."""
        for idx, uan in pairs:
            rec = self.records[idx]
            rec["ovr"]["uan"] = uan
            nm = clean_name(rec["ovr"].get("name", rec["name"]))
            if nm:
                old = self.emp_master.get(uan, {})
                self.emp_master[uan] = {**old, "name": nm, "non_eps": old.get("non_eps", False)}
        try:
            self.store.save_master(self.client, self.emp_master)
        except Exception:
            pass
        self._update_master_label()
        self._recompute()
        self.status.set("%d UAN(s) saved and remembered in the employee master." % len(pairs))

    # ---------------------------------------------------------------- grid editing
    def _on_dbl(self, ev):
        if self.tree.identify_region(ev.x, ev.y) != "cell":
            return
        iid = self.tree.identify_row(ev.y)
        col = self.tree.identify_column(ev.x)
        key = REVIEW_COLS[int(col[1:]) - 1][0]
        if key not in EDITABLE or not iid:
            return
        x, y, w, h = self.tree.bbox(iid, col)
        if self._edit_entry:
            self._edit_entry.destroy()
        e = ttk.Entry(self.tree)
        e.place(x=x, y=y, width=w, height=h)
        e.insert(0, self.tree.set(iid, key))
        e.select_range(0, "end")
        e.focus_set()
        self._edit_entry = e

        def commit(_=None):
            if self._edit_entry is None:
                return
            val = e.get().strip()
            e.destroy()
            self._edit_entry = None
            rec = self.records[int(iid)]
            fld = EDITABLE[key]
            if fld in ("uan", "name"):
                rec["ovr"][fld] = val
                if fld == "uan" and clean_uan(val)[1] == "":
                    nm = clean_name(rec["ovr"].get("name", rec["name"]))
                    if nm:
                        old = self.emp_master.get(clean_uan(val)[0], {})
                        self.emp_master[clean_uan(val)[0]] = {**old, "name": nm, "non_eps": old.get("non_eps", False)}
            else:
                try:
                    rec["ovr"][fld] = to_dec(val)
                except ValueError:
                    messagebox.showwarning(APP_NAME, "'%s' is not a valid number." % val)
                    return
            self._recompute()

        e.bind("<Return>", commit)
        e.bind("<FocusOut>", commit)
        e.bind("<Escape>", lambda _e: (e.destroy(), setattr(self, "_edit_entry", None)))

    def _on_click(self, ev):
        """One click on the '58+ / No EPS' tick box toggles that member."""
        if self.tree.identify_region(ev.x, ev.y) != "cell":
            return
        iid = self.tree.identify_row(ev.y)
        if not iid or REVIEW_COLS[int(self.tree.identify_column(ev.x)[1:]) - 1][0] != "neps":
            return
        rec_row = self.results[int(iid)]
        self.records[int(iid)]["ovr"]["eps_exempt"] = not rec_row["exempt"]
        self._recompute()
        return "break"

    def _on_right(self, ev):
        iid = self.tree.identify_row(ev.y)
        if iid:
            if iid not in self.tree.selection():
                self.tree.selection_set(iid)
            self.menu.tk_popup(ev.x_root, ev.y_root)

    def _set_exempt(self, flag):
        for iid in self.tree.selection():
            self.records[int(iid)]["ovr"]["eps_exempt"] = flag
        self._recompute()

    def _set_excluded(self, flag):
        for iid in self.tree.selection():
            self.records[int(iid)]["ovr"]["excluded"] = flag
        self._recompute()

    def _revert(self):
        for iid in self.tree.selection():
            self.records[int(iid)]["ovr"] = {}
        self._recompute()

    # ---------------------------------------------------------------- export
    def _font_step(self, d):
        new = 12 if d == 0 else UI["size"] + d
        set_font_size(self, new)
        self.app_settings["font_size"] = UI["size"]
        save_app_settings(self.app_settings)
        self.update_idletasks()

    def _open_payments(self):
        if not self.client:
            messagebox.showinfo(APP_NAME, "Select an employer first.")
            return
        PaymentsDialog(self)

    def _open_year_end(self):
        YearEndDialog(self)

    def _refresh_cal_hint(self):
        if not hasattr(self, "cal_lbl") or not hasattr(self, "calendar"):
            return
        try:
            y, m = int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1
            c = calendar_summary(self.calendar, y, m)
        except Exception:
            return
        wo = WEEKDAY_NAMES[int(self.calendar.get("weekly_off", 6))]
        self.cal_lbl.config(text="Calendar %s %d:  %d days = %d working + %d weekly off (%s) + %d holiday(s)      "
                                 "[muster roll / wage register use this;  ECR uses 'Working days' above = %s]" % (
                                     MONTHS[m - 1][:3], y, c["dim"], c["wd"], c["wo"], wo[:3], c["h"], self.wd_var.get()),
                            fg=NAVY if str(c["wd"]) == str(self.wd_var.get()) else "#B45309")

    def _prev_month(self):
        y, m = int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1
        return (y, m - 1) if m > 1 else (y - 1, 12)

    def _refresh_pay_hint(self):
        if not hasattr(self, "pay_lbl"):
            return
        if not self.client:
            self.pay_lbl.config(text="")
            self.pay_btn.grid_remove()
            return
        py, pm = self._prev_month()
        paid = get_payment(self.store.load_client(self.client), py, pm).get("paid")
        if paid:
            self.pay_lbl.config(text="PF of %s %d deposited on %s" % (MONTHS[pm - 1], py, fmt_date(paid)), fg=GREEN)
            self.pay_btn.config(text="Change date")
        else:
            self.pay_lbl.config(text="!  PF payment date of %s %d (previous month) is not entered" % (MONTHS[pm - 1], py), fg="#B45309")
            self.pay_btn.config(text="Enter payment date")
        self.pay_btn.grid()

    def _pay_now(self):
        if not self.client:
            return
        py, pm = self._prev_month()
        cd = self.store.load_client(self.client)
        dlg = DateDialog(self, "PF payment date", "Date on which the PF of %s %d was deposited:" % (MONTHS[pm - 1], py),
                         parse_date_text(get_payment(cd, py, pm).get("paid")))
        if dlg.result:
            set_payment(cd, py, pm, paid=dlg.result)
            self.store.save_client(self.client, cd)
            self.client_data["payments"] = cd.get("payments", {})
        self._refresh_pay_hint()

    def _ask_previous_payment(self):
        """When a new month's work starts: has last month's PF been deposited? (date only)"""
        if not self.client:
            return
        y, m = int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1
        py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
        key = (self.client, py, pm)
        asked = self.__dict__.setdefault("_pay_asked", set())
        if key in asked:
            return
        cd = self.store.load_client(self.client)
        if get_payment(cd, py, pm).get("paid"):
            return
        asked.add(key)
        ans = messagebox.askyesnocancel(
            APP_NAME, "Has the PF of %s %d (last month) been deposited?\n\n"
                      "Yes = enter the date of payment now (needed for the year-end tax-audit report)\n"
                      "No = not yet paid\nCancel = ask me later" % (MONTHS[pm - 1], py))
        if ans:
            dlg = DateDialog(self, "PF payment date", "Date on which the PF of %s %d was deposited:" % (MONTHS[pm - 1], py))
            if dlg.result:
                set_payment(cd, py, pm, paid=dlg.result)
                self.store.save_client(self.client, cd)
                self.client_data["payments"] = cd.get("payments", {})
                self.status.set("PF payment date of %s %d saved." % (MONTHS[pm - 1], py))
        elif ans is None:
            asked.discard(key)
        self._refresh_pay_hint()

    def _file_stub(self):
        est = re.sub(r"[^A-Za-z0-9]", "", self.est_var.get()) or re.sub(r"[^A-Za-z0-9]", "", self.client)[:20] or "ECR"
        mi = MONTHS.index(self.month_var.get()) + 1
        return "ECR_%s_%02d%d" % (est, mi, int(self.year_var.get()))

    def _export_rows(self):
        live = [r for r in self.results if not r["excluded"]]
        bad = [r for r in live if r["level"] == "E"]
        if bad:
            ans = messagebox.askyesno(
                APP_NAME, "%d row(s) still have ERRORS (red) and would be rejected by the portal.\n\n"
                          "Yes = export only the %d error-free rows\nNo   = go back and fix them" % (len(bad), len(live) - len(bad)))
            if not ans:
                return None
            live = [r for r in live if r["level"] != "E"]
        if not live:
            messagebox.showwarning(APP_NAME, "Nothing to export.")
            return None
        return live

    def _learn_master(self, rows):
        for r in rows:
            if r["uan"]:
                self.emp_master[r["uan"]] = {**self.emp_master.get(r["uan"], {}), "name": r["name"], "non_eps": bool(r["exempt"])}
        try:
            self.store.save_master(self.client, self.emp_master)
        except Exception:
            pass
        self._update_master_label()

    def _live_rows(self):
        return [r for r in self.results if not r["excluded"] and r["level"] != "E"]

    def _update_compare_hint(self):
        self.cmp_lbl.config(text="")
        if not self.client or not self.results:
            return
        try:
            prev = previous_summary(self.store, self.client, int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1)
        except Exception:
            prev = None
        if not prev:
            return
        d = compare_with_previous(self._live_rows(), prev[1])
        self.cmp_lbl.config(text="vs %s:  %d new,  %d not in this month,  %d wage changes" % (prev[0], len(d["joined"]), len(d["left"]), len(d["changed"])))

    def _compare(self):
        if not self.results:
            messagebox.showinfo(APP_NAME, "Generate the review first.")
            return
        prev = previous_summary(self.store, self.client, int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1)
        if not prev:
            messagebox.showinfo(APP_NAME, "No earlier month with a saved ECR was found for this employer yet.\n"
                                          "The comparison works after you have saved the ECR of at least one earlier month in this program.")
            return
        CompareDialog(self, prev[0], compare_with_previous(self._live_rows(), prev[1]), prev[1])

    def _make_docs(self, rows, mdir, on_done):
        """Form 13 wage register, Form 14 muster roll and Form V salary slips from the same rows as the ECR."""
        self.app_settings["docs"] = {"wage": bool(self.d_wage.get()), "att": bool(self.d_att.get()), "slip": bool(self.d_slip.get()),
                                     "slip1": bool(self.d_slip1.get()), "gap": float(self.d_gap.get() or 0),
                                     "hol": bool(self.d_hol.get()), "pat": int(self.d_pat.get() or 1)}
        save_app_settings(self.app_settings)
        y, m = int(self.year_var.get()), MONTHS.index(self.month_var.get()) + 1
        gap = max(0.0, min(8.0, float(self.d_gap.get() or 0)))
        if cal_ensure_year(self.calendar, y):
            self.store.save_calendar(self.calendar)
        meta = doc_meta(self.client, self.est_var.get(), self.client_data.get("address", ""), y, m, int(self.wd_var.get()),
                        ceiling_for(y, m), self.client_data)
        drows = build_doc_rows(rows, meta, self.emp_master, self.calendar, int(self.d_pat.get() or 1), bool(self.d_hol.get()))
        tag = "%02d_%d" % (m, y)
        jobs = []

        def run(name, fn, *a):
            jobs.append((name, fn, a))
        if self.d_wage.get():
            run("Form13_Wage_Register_%s.pdf" % tag, write_form13_pdf, mdir / ("Form13_Wage_Register_%s.pdf" % tag), drows, meta, gap)
            run("Form13_Wage_Register_%s.xlsx" % tag, write_form13_xlsx, mdir / ("Form13_Wage_Register_%s.xlsx" % tag), drows, meta, gap)
        if self.d_att.get():
            run("Form14_Muster_Roll_%s.pdf" % tag, write_form14_pdf, mdir / ("Form14_Muster_Roll_%s.pdf" % tag), drows, meta, gap)
            run("Form14_Muster_Roll_%s.xlsx" % tag, write_form14_xlsx, mdir / ("Form14_Muster_Roll_%s.xlsx" % tag), drows, meta, gap)
        if self.d_slip.get():
            run("FormV_Salary_Slips_%s.pdf" % tag, write_form5_pdf, mdir / ("FormV_Salary_Slips_%s.pdf" % tag), drows, meta, gap)
        if self.d_slip1.get():
            sd = mdir / "Salary Slips"
            sd.mkdir(exist_ok=True)
            for d in drows:
                fn = slip_file_name(d["sr"], {"name": d["name"], "uan": d["uan"]})
                run("Salary Slips/" + fn, write_form5_pdf, sd / fn, [d], meta, gap, 1)
        extra = ""
        cs = calendar_summary(self.calendar, y, m)
        if cs["wd"] != int(self.wd_var.get()):
            extra = ("\n\nNote: the calendar of this month has %d working days but the ECR uses %s working days. "
                     "Present days / NCP in the ECR follow the 'Working days' box; the registers follow the calendar." % (cs["wd"], self.wd_var.get()))

        def finished(made, failed):
            txt = ""
            if made:
                txt += "\nRegisters saved: %d file(s) (%s)" % (len(made), ", ".join(n for n in made[:4]) + (" ..." if len(made) > 4 else ""))
            txt += extra
            if failed:
                txt += "\n\n!! Not saved: " + "; ".join(failed[:4])
            on_done(txt)
        self._run_jobs(jobs, finished)

    def _run_jobs(self, jobs, finished):
        """Make the PDFs / Excel files in a background thread so the window never freezes; show a progress box."""
        import threading
        import queue
        if not jobs:
            finished([], [])
            return
        q = queue.Queue()
        total = len(jobs)
        win = tk.Toplevel(self)
        win.title(APP_NAME)
        win.geometry(GEO(460, 150))
        win.configure(bg=LIGHT)
        win.transient(self)
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(win, text="Preparing registers and salary slips ...", bg=LIGHT, fg=NAVY, font=FNT(2, True)).pack(pady=(14, 4))
        lab = tk.Label(win, text="", bg=LIGHT, fg=GREY)
        lab.pack()
        bar = ttk.Progressbar(win, maximum=total, length=SC(380))
        bar.pack(pady=10)
        tk.Label(win, text="Please wait - the program is working, do not close it.", bg=LIGHT, fg=GREY).pack()
        try:
            win.grab_set()
        except Exception:
            pass
        made, failed = [], []

        def worker():
            for name, fn, a in jobs:
                try:
                    q.put(("start", name))
                    fn(*a)
                    q.put(("ok", name))
                except PermissionError:
                    q.put(("fail", "%s (open in another program - close it)" % name))
                except Exception as exc:
                    q.put(("fail", "%s (%s)" % (name, exc)))
            q.put(("end", None))
        threading.Thread(target=worker, daemon=True).start()

        def poll():
            end = False
            try:
                while True:
                    k, n = q.get_nowait()
                    if k == "start":
                        lab.config(text=n)
                    elif k == "ok":
                        made.append(n)
                        bar["value"] = len(made) + len(failed)
                    elif k == "fail":
                        failed.append(n)
                        bar["value"] = len(made) + len(failed)
                    else:
                        end = True
            except queue.Empty:
                pass
            if end:
                try:
                    win.grab_release()
                except Exception:
                    pass
                win.destroy()
                finished(made, failed)
            else:
                self.after(80, poll)
        self.after(80, poll)

    def _export_txt(self, all_docs=False):
        if not self.results:
            return
        rows = self._export_rows()
        if rows is None:
            return
        mdir = self._month_dir()
        path = mdir / (self._file_stub() + ".txt")
        xpath = mdir / (self._file_stub() + ".xlsx")
        want_x = bool(self.pf_xlsx.get())
        exists = [p.name for p in ((path, xpath) if want_x else (path,)) if p.exists()]
        if exists and not messagebox.askyesno(APP_NAME, "These files already exist for this month:\n  %s\n\nOverwrite them?" % "\n  ".join(exists)):
            return
        size, zp = write_ecr_file(str(path), rows)
        ok, vmsg = verify_ecr_file(path, rows)
        xmsg = ""
        if want_x:
            try:
                write_pf_excel(str(xpath), rows)
                xmsg = "\nPF-format Excel:  %s" % xpath.name
            except PermissionError:
                xmsg = "\n\n!! PF-format Excel NOT saved - %s is open in Excel. Close it and save again." % xpath.name
            except Exception as exc:
                xmsg = "\n\n!! PF-format Excel not saved: %s" % exc
        if all_docs:
            self._make_docs(rows, mdir, lambda dmsg: self._finish_export(rows, mdir, path, xmsg, ok, vmsg, zp, dmsg))
        else:
            self._finish_export(rows, mdir, path, xmsg, ok, vmsg, zp, "")

    def _finish_export(self, rows, mdir, path, xmsg, ok, vmsg, zp, dmsg):
        summ = summarize(rows)
        try:
            write_month_summary(mdir, rows, summ, {"txt": path.name})
        except Exception:
            pass
        self._learn_master(rows)
        self._save_client()
        self._save_month_state()
        self._update_compare_hint()
        msg = "ECR text file saved with %d members:\n%s%s\n\nFile check: %s%s" % (
            len(rows), path.name, xmsg, "PASSED - " + vmsg if ok else "PROBLEM - " + vmsg, dmsg)
        if zp:
            msg += "\n\nFile is larger than 2 MB - a ZIP was also created:\n%s" % Path(zp).name
        msg += "\n\nIndicative total payable: Rs %s\nSaved in: %s\n\nUpload on the Unified Portal: Payment > ECR / Returns Filing.\n\nOpen the month folder now?" % (
            money(summ["total"]), mdir)
        self.status.set("Saved %s (%d members)%s" % (path.name, len(rows), "" if ok else "  - FILE CHECK FAILED"))
        if messagebox.askyesno(APP_NAME, msg):
            open_folder(mdir)

    def _export_xlsx(self):
        if not self.results:
            return
        rows = self._export_rows()
        if rows is None:
            return
        path = self._month_dir() / (self._file_stub() + "_Audit_Report.xlsx")
        meta = {"client": self.client, "est": self.est_var.get(), "period": "%s %s" % (self.month_var.get(), self.year_var.get())}
        try:
            write_excel(str(path), rows, self.results, summarize(rows), meta)
        except PermissionError:
            messagebox.showerror(APP_NAME, "Cannot write %s - close it in Excel and try again." % path.name)
            return
        self.status.set("Saved %s" % path)
        messagebox.showinfo(APP_NAME, "Audit report (ECR sheet + validation remarks + challan summary) saved:\n%s" % path)

    # ---------------------------------------------------------------- backup & close
    def _do_backup(self, show_result=False):
        win = None
        try:
            win = tk.Toplevel(self)
            win.title(APP_NAME)
            win.geometry(GEO(340, 70))
            win.configure(bg=LIGHT)
            win.transient(self)
            tk.Label(win, text="Saving work and taking backup ...", bg=LIGHT, fg=NAVY, font=FNT(0, True)).pack(expand=True)
            win.update()
        except Exception:
            win = None
        target, error = None, ""
        try:
            self._save_client()
            self._save_month_state()
            target = self.store.make_backup()
        except Exception as exc:
            error = str(exc)
        if win is not None:
            win.destroy()
        if show_result:
            if error:
                messagebox.showerror(APP_NAME, "Backup failed:\n%s" % error)
            elif target:
                messagebox.showinfo(APP_NAME, "Backup saved:\n%s" % target)
            else:
                messagebox.showinfo(APP_NAME, "Nothing to back up yet.")
        elif error:
            messagebox.showwarning(APP_NAME, "Automatic backup failed:\n%s" % error)

    def _on_close(self):
        self._do_backup(show_result=False)
        self.destroy()


def main():
    if tk is None:
        print("tkinter is not available in this Python installation.")
        sys.exit(1)
    App().mainloop()


if __name__ == "__main__":
    main()
