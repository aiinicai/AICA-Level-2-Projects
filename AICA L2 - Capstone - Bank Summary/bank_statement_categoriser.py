# -*- coding: utf-8 -*-
"""
===============================================================================
 Bank Statement Categoriser & Summary
 Author: Deven Sheth
===============================================================================

MAIN FEATURES
    * PDFs are first converted to a full table ("PDF -> Excel") by four
      independent readers (table extraction, column positions, line by line,
      row bands). The reader that gives the most rows with the fewest
      running-balance breaks wins, so no entries are left out.
    * Scanned (image) PDFs are read with OCR — the Windows built-in OCR engine
      (pip packages winrt-*, installed automatically; no Tesseract / Java).
      Misread figures are repaired from the running balance and flagged.
    * A PDF that holds several statements (other accounts, FD ledgers) is
      split, and each statement becomes its own bank sheet.
    * Categories are built per client from the client's own transactions
      ("Auto" mode, default): only heads that actually occur are created,
      plus a category for each regular counterparty (rent payer, employer,
      broker…). Each bank sheet only has the columns its own entries use.
      "My list" mode keeps a fixed list exactly as staff typed it.
    * Account numbers printed on the statements are added to the client's own
      accounts, so transfers between them go to Contra.

HOW TO RUN (for staff)
    Open this file in Python IDLE and press F5 (Run > Run Module).
    On the very first run the app installs the components it needs (internet
    required). After that it opens straight away.

WHAT IT DOES
    1. Reads bank statements (PDF incl. scanned PDFs / XLSX / XLS / CSV),
       auto-detecting the header row and the Date / Narration / Debit /
       Credit / Balance columns.
    2. Categorises every transaction using the Master Narration Guide
       (docs/categorisation_guide.md, 182 rules) + client-specific learned rules.
       Anything that cannot be identified goes to "Suspense" — zero rows are
       ever left uncategorised.
    3. Lets staff review / correct categories.
    4. Writes an Excel workbook: one sheet per bank account with RECEIPTS /
       PAYMENTS category columns, a Totals row, a live-formula Summary sheet and
       a Verification sheet.

CODE LAYOUT (single file, sections in this order)
    §0  Bootstrap: automatic installation of missing libraries
    §1  Constants, logging, helpers (dates, amounts, Indian number format)
    §2  Master Narration Guide (all 182 rows as keyword rules)
    §3  Client profile + categories (JSON save/load)
    §4  PDF converter (OCR for scanned pages; 4 readers, best one chosen;
        multi-statement PDFs split into parts)
    §5  Statement parser (header detection, column mapping, transactions)
    §6  Categorisation engine (§6B: auto-built categories per client)
    §7  Verification checks (Step 8)
    §8  Excel writer (bank sheets, Summary, Verification)
    §9  Pipeline helpers used by both the GUI and headless tests
    §10 Optional AI assist (Claude API, off by default)
    §11 GUI (customtkinter, falls back to tkinter/ttk)
    §12 Entry point

Maintainer notes are written as comments throughout.  The business rules live
in docs/categorisation_guide.md; section numbers like "Step 3" refer to that file.
"""

# =============================================================================
# §0  BOOTSTRAP — install missing libraries automatically
# =============================================================================
import os
import sys
import importlib
import importlib.util
import subprocess
import site
import threading

# Packaged as a single .exe (PyInstaller)? Then every library is already
# inside the exe: nothing is installed with pip, and the program's own
# folder is a temporary one that Windows deletes on exit - so client
# profiles, settings and the log are kept in a permanent folder instead:
#   %LOCALAPPDATA%\Bank Statement Categoriser
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Bank Statement Categoriser")
    try:
        os.makedirs(APP_DIR, exist_ok=True)
    except OSError:
        APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
APP_TITLE = "Bank Statement Categoriser — Deven Sheth"

# (import name, pip package name)
REQUIRED_PACKAGES = [
    ("pandas", "pandas"),
    ("openpyxl", "openpyxl"),
    ("xlrd", "xlrd"),
    ("pdfplumber", "pdfplumber"),
    ("pypdf", "pypdf"),
]
# Nice-to-have: the app still works without these.
OPTIONAL_PACKAGES = [
    ("customtkinter", "customtkinter"),
    ("tkinterdnd2", "tkinterdnd2"),
]
_OPTIONAL_FAIL_MARKER = os.path.join(APP_DIR, ".optional_install_failed")


def _find_missing(pkgs):
    return [(mod, pip) for mod, pip in pkgs if importlib.util.find_spec(mod) is None]


def _refresh_import_paths():
    """After a pip --user install the user site-packages folder may not have
    existed when Python started, so it is not on sys.path yet. Add it."""
    try:
        user_site = site.getusersitepackages()
        if user_site and os.path.isdir(user_site) and user_site not in sys.path:
            site.addsitedir(user_site)
    except Exception:
        pass
    importlib.invalidate_caches()


def _pip_install(packages):
    """Run 'python -m pip install <packages>'. Returns (ok, output)."""
    exe = sys.executable
    # Under IDLE sys.executable can be pythonw.exe; python.exe next to it is fine too.
    cand = os.path.join(os.path.dirname(exe), "python.exe")
    if os.path.basename(exe).lower() == "pythonw.exe" and os.path.exists(cand):
        exe = cand
    cmd = [exe, "-m", "pip", "install", "--disable-pip-version-check"] + list(packages)
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
        return res.returncode == 0, (res.stdout or "") + (res.stderr or "")
    except Exception as exc:  # pip missing etc.
        return False, repr(exc)


def ensure_dependencies(show_window=True):
    """Install any missing libraries. Shows a small 'please wait' window.
    Returns True when all REQUIRED packages are importable."""
    if FROZEN:
        return True          # the .exe already contains every library
    missing_req = _find_missing(REQUIRED_PACKAGES)
    missing_opt = [] if os.path.exists(_OPTIONAL_FAIL_MARKER) else _find_missing(OPTIONAL_PACKAGES)
    if not missing_req and not missing_opt:
        return True

    result = {"req_ok": True, "req_out": "", "done": False}

    def worker():
        if missing_req:
            ok, out = _pip_install([p for _, p in missing_req])
            result["req_ok"], result["req_out"] = ok, out
        if missing_opt:
            ok, _ = _pip_install([p for _, p in missing_opt])
            if not ok:
                # Don't retry optional packages on every start.
                try:
                    with open(_OPTIONAL_FAIL_MARKER, "w") as fh:
                        fh.write("optional install failed; delete this file to retry\n")
                except Exception:
                    pass
        result["done"] = True

    root = None
    if show_window:
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
            root.title("Bank Statement Categoriser — first-time setup")
            root.geometry("460x140")
            tk.Label(root, text="Installing required components, please wait…\n"
                                "(This happens only once and needs internet.)",
                     font=("Segoe UI", 11), pady=14).pack()
            bar = ttk.Progressbar(root, mode="indeterminate", length=380)
            bar.pack(pady=6)
            bar.start(12)
        except Exception:
            root = None

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    if root is not None:
        def poll():
            if result["done"]:
                root.destroy()
            else:
                root.after(300, poll)
        root.after(300, poll)
        root.mainloop()
    th.join()
    _refresh_import_paths()

    still_missing = _find_missing(REQUIRED_PACKAGES)
    if still_missing:
        pkgs = " ".join(p for _, p in still_missing)
        msg = ("Some required components could not be installed automatically.\n\n"
               "Please open Command Prompt and run this command, then start the app again:\n\n"
               f'"{sys.executable}" -m pip install {pkgs}\n\n'
               "If you are behind an office proxy, ask IT to allow pip / PyPI.")
        try:
            with open(os.path.join(APP_DIR, "bank_app_log.txt"), "a", encoding="utf-8") as fh:
                fh.write("\n[INSTALL FAILURE]\n" + result["req_out"] + "\n")
        except Exception:
            pass
        if show_window:
            try:
                import tkinter as tk
                from tkinter import messagebox
                r = tk.Tk()
                r.withdraw()
                messagebox.showerror("Setup could not finish", msg, parent=r)
                r.destroy()
            except Exception:
                print(msg)
        else:
            print(msg)
        return False
    return True


# Run the dependency check as soon as the file is loaded (no-op when installed).
_DEPS_OK = ensure_dependencies(show_window=(__name__ == "__main__"))
if not _DEPS_OK:
    raise SystemExit("Required components missing — see message above.")

# =============================================================================
# §1  CONSTANTS, LOGGING, HELPERS
# =============================================================================
import re
import io
import json
import copy
import math
import queue
import shutil
import difflib
import logging
import datetime as dt
import traceback
from collections import OrderedDict, defaultdict, Counter

import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment

LOG_PATH = os.path.join(APP_DIR, "bank_app_log.txt")
PROFILES_DIR = os.path.join(APP_DIR, "profiles")
SETTINGS_PATH = os.path.join(APP_DIR, "bank_app_settings.json")

logging.basicConfig(
    filename=LOG_PATH, level=logging.INFO, encoding="utf-8",
    format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger("bankapp")

SUSPENSE = "Suspense"
FY_CHOICES = ["FY 22-23", "FY 23-24", "FY 24-25", "FY 25-26", "FY 26-27", "FY 27-28"]

# Confidence labels used in the review screen
CONF_HIGH, CONF_MED, CONF_LOW, CONF_SUSP = "High", "Medium", "Low", "Suspense"


class FriendlyError(Exception):
    """An error whose message is safe to show to staff as-is."""


class PasswordRequired(FriendlyError):
    def __init__(self, path, wrong=False):
        self.path = path
        self.wrong = wrong
        super().__init__(("Wrong password for " if wrong else "Password needed for ")
                         + os.path.basename(path))


class ScannedPdfError(FriendlyError):
    pass


def log_exception(context):
    """Write the full traceback to the log file; return a short reference."""
    log.error("%s\n%s", context, traceback.format_exc())


# ---------- Indian number formatting ----------------------------------------
def fmt_inr(value, decimals=2):
    """12345678.9 -> '1,23,45,678.90' (Indian grouping)."""
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return str(value)
    neg = v < 0
    v = abs(v)
    s = f"{v:.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    out = whole + ("." + frac if decimals else "")
    return ("-" if neg else "") + out


# ---------- Amount parsing ----------------------------------------------------
_AMT_CLEAN = re.compile(r"(₹|INR|RS\.?|`)", re.I)


def parse_amount(value):
    """Return (amount: float|None, side: 'D'|'C'|None).
    Handles '1,23,456.00', '500.00 Cr', '(250.00)', '-75', '₹ 1,000', blanks."""
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None, None
        return float(value), None
    s = str(value).strip()
    if not s or s in {"-", "--", "—", "nan", "NaN", "None", "0.00 ", ""}:
        return None, None
    side = None
    up = s.upper()
    # 'CR' / 'DR' may be glued to the figure ('1,13,382.70CR') or in brackets ('(Cr)')
    m = re.search(r"(?<![A-Z])\(?(CR|DR)\)?\.?\s*$", up)
    if m:
        side = "C" if m.group(1) == "CR" else "D"
        s = s[:m.start()]
    elif re.match(r"^\s*(CR|DR)\b", up):
        side = "C" if up.strip().startswith("CR") else "D"
        s = re.sub(r"^\s*(CR|DR)\.?", "", s, flags=re.I)
    s = _AMT_CLEAN.sub("", s)
    s = s.replace(",", "").replace(" ", "").replace(" ", "")
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("-"):
        neg, s = True, s[1:]
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", s or "x"):
        return None, None
    v = float(s)
    return (-v if neg else v), side


def looks_like_amount(text):
    a, _ = parse_amount(text)
    return a is not None and bool(re.search(r"\d", str(text)))


# ---------- Date parsing (Indian, day-first) ---------------------------------
_MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
_MONTHS.update({"SEPT": 9, "JUNE": 6, "JULY": 7, "MARCH": 3, "APRIL": 4, "AUGUST": 8,
                "JANUARY": 1, "FEBRUARY": 2, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12,
                "SEPTEMBER": 9})
_DATE_NUM = re.compile(r"^\s*(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})(?:[\sT]+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?)?\s*$", re.I)
_DATE_ISO = re.compile(r"^\s*(\d{4})[\/\-\.](\d{1,2})[\/\-\.](\d{1,2})(?:[\sT]+\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?\s*$")
_DATE_MON = re.compile(r"^\s*(\d{1,2})[\s\-\/\.,]*([A-Za-z]{3,9})[\s\-\/\.,']*(\d{2,4})(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?)?\s*$")
_DATE_MON_FIRST = re.compile(r"^\s*([A-Za-z]{3,9})[\s\-\/\.]*(\d{1,2}),?[\s\-\/\.,]*(\d{2,4})\s*$")


def _mk_date(d, m, y):
    if y < 100:
        y += 2000 if y < 70 else 1900
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def parse_date(value):
    """Return datetime.date or None. Day-first (Indian) interpretation."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.date()
    if isinstance(value, (int, float)):
        # Excel serial date (only plausible range)
        if isinstance(value, float) and math.isnan(value):
            return None
        if 20000 < value < 80000:
            return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(value))).date()
        return None
    s = str(value).strip()
    if not s or len(s) > 40:
        return None
    m = _DATE_NUM.match(s)
    if m:
        return _mk_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _DATE_ISO.match(s)
    if m:
        return _mk_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = _DATE_MON.match(s)
    if m and m.group(2).upper() in _MONTHS:
        return _mk_date(int(m.group(1)), _MONTHS[m.group(2).upper()], int(m.group(3)))
    m = _DATE_MON_FIRST.match(s)
    if m and m.group(1).upper() in _MONTHS:
        return _mk_date(int(m.group(2)), _MONTHS[m.group(1).upper()], int(m.group(3)))
    return None


def clean_text(value):
    """Cell value -> single-line trimmed string ('' for blanks/NaN)."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    if isinstance(value, (dt.datetime, dt.date)):
        return value.strftime("%d-%m-%Y")
    s = str(value).replace("\r", " ").replace("\n", " ").replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return "" if s.lower() in ("nan", "none", "nat") else s


def safe_sheet_name(name, used):
    """Excel sheet names: max 31 chars, no []:*?/\\ and unique."""
    base = re.sub(r"[\[\]\:\*\?\/\\]", "-", str(name or "Bank")).strip("' ") or "Bank"
    base = base[:31]
    cand, i = base, 2
    while cand.lower() in {u.lower() for u in used} or cand.lower() in ("summary", "verification"):
        suffix = f" ({i})"
        cand = base[:31 - len(suffix)] + suffix
        i += 1
    used.add(cand)
    return cand


def safe_file_part(text):
    return re.sub(r"[^A-Za-z0-9\-]+", "", str(text or "").replace(" ", "")) or "Client"


def load_settings():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except Exception:
        log_exception("save_settings")


# =============================================================================
# §2  MASTER NARRATION GUIDE  (docs/categorisation_guide.md, Step 3A — all 182 rows)
# =============================================================================
# Each rule: (guide_no, nature, direction, keywords, priority, kind)
#   nature    : "Nature of Transaction" text, or {"D": payment nature, "C": receipt nature}
#   direction : "D" = applies to debits/payments only, "C" = credits/receipts only,
#               "B" = both directions.  (Expense rules only make sense on debits,
#               income rules only on credits — this prevents e.g. an Amazon REFUND
#               credit being treated as Online Shopping.)
#   keywords  : matched case-insensitively on WORD BOUNDARIES, so "SAL" never
#               matches inside "SALE", "RD" never inside "3RD" or "WORD".
#               Spaces in a keyword also match '-', '/', '.' or nothing
#               ("HOME LOAN" matches "HOME-LOAN" and "HOMELOAN").
#               A trailing '*' means "word starts with" ("NON-MAINT*" matches
#               "NON-MAINTENANCE").  A keyword may be a tuple (keyword, priority)
#               to override the rule priority for that keyword only.
#   priority  : conflict resolution. Highest (priority, keyword length) wins:
#               a LONGER / MORE SPECIFIC keyword beats a shorter one
#               ("OD INTEREST" beats "INTEREST", "CASHBACK" beats "PAYTM").
#               Priority -1 = generic words (MAINTENANCE, RECHARGE, FEE...)
#               that lose to anything more specific.
#   kind      : "specific" (normal), "channel" (only describes HOW money moved —
#               NACH, POS, wallet apps; used only when nothing else and no
#               counterparty name is found), "self" (own-account transfer),
#               "name" (152/155/179: person/beneficiary name — handled by the
#               name extractor in §6), "codes" (181: only codes -> Suspense).
#
# Rows marked X.. at the end are small supplementary rules (Step 3 "STEP D —
# use your own judgement") so that common narrations not literally in the
# guide still get a sensible nature.  They always lose to guide rules.

S, CH, SELF, NAME, CODES = "specific", "channel", "self", "name", "codes"

NARRATION_GUIDE = [
    (1, "Bank Interest Income", "C", ["INTEREST PAID", "INT.PD", "INT PD", "INT CREDIT", "CREDIT INTEREST", "INTEREST", "SB INT", "INT CR", "INT.CR", "INT COLL*"], 0, S),
    (2, "Loan/OD Interest Expense", "D", ["INT CHARGED", "INTEREST DEBITED", "OD INTEREST", "LOAN INTEREST", "INTEREST CHARGED", "INT DEBITED", ("INTEREST", -1)], 0, S),
    (3, "Bank Charges", "D", ["AMC", "ANNUAL MAINTENANCE", "YEARLY MAINT*", "AMC CHARGES"], 0, S),
    (4, "Bank Charges", "D", ["SMS", "MOBILE ALERT", "SMS ALERT", "SMS CHARGES", "SMS CHGS"], 0, S),
    (5, "Bank Penalty", "D", ["MIN BAL*", "MINIMUM BALANCE", "NON-MAINT*", "NON MAINT*", "PENAL", "PENAL CHARGES", "MAB CHARGES", "AMB CHARGES"], 1, S),
    (6, "Bank Charges", "D", ["LOCKER", "SAFE DEPOSIT", "LOCKER RENT"], 1, S),
    (7, "Bank Charges", "D", ["CHEQUE BOOK", "CHQ BOOK", "CHEQUEBOOK", "CHQBOOK"], 1, S),
    (8, "Bank Charges", "D", ["CARD CHARGES", "DEBIT CARD", "CARD REPLACE*", "CARD ISSUANCE", "DC ANNUAL FEE", "ATM CARD CHG*"], 1, S),
    (9, "Bank Charges", "D", ["NEFT CHG*", "RTGS CHG*", "IMPS CHG*", "NEFT CHARGES", "RTGS CHARGES", "IMPS CHARGES", "TRANSFER CHARGES"], 1, S),
    (10, "Bank Charges", "D", ["GST ON", "CGST", "SGST", "IGST"], 0, S),
    (11, "Bank Charges", "D", ["DD CHARGES", "DEMAND DRAFT", "DD ISSUE", "DD COMM*"], 1, S),
    (12, "Bank Penalty", "D", ["CHQ RETURN", "CHEQUE RETURN", "BOUNCE", "ECS RETURN", "NACH RETURN", "RETURN CHARGES", "CHQ RET", "ECS RTN", "NACH RTN"], 1, S),
    (13, "Bank Charges", "D", ["DUPLICATE", "STATEMENT CHARGES", "CERTIFICATE", "DUPLICATE STATEMENT"], 0, S),
    (14, "Bank Charges", "D", ["FOREX", "CURRENCY CONV*", "CROSS BORDER", "FOREX MARKUP", "MARKUP"], 0, S),
    (15, "Salary Income", "C", ["SALARY", "SAL", "WAGES", "MONTHLY SALARY", "SALARY CREDIT", "SAL CR"], 0, S),
    (16, "Salary Income (Bonus)", "C", ["BONUS", "INCENTIVE", "VARIABLE PAY", "PERFORMANCE BONUS"], 1, S),
    (17, "Salary Arrears", "C", ["ARREARS", "ARREAR"], 1, S),
    (18, "Commission Income", "C", ["COMMISSION", "COMM"], 0, S),
    (19, "Dividend Income", "C", ["DIVIDEND", "DIV", "INTERIM DIVIDEND", "FINAL DIVIDEND", "DIV CREDIT", "DIVIDEND CREDIT"], 1, S),
    (20, "Professional Income", "C", ["FREELANCE", "CONSULTING", "PROFESSIONAL FEE", "CONSULTANCY", "PROF FEE"], 0, S),
    (21, "Refund / Reversal", "C", ["REFUND", "CASHBACK", "REVERSAL", "TXN REVERSAL", "REFUNDED"], 0, S),
    (22, "FD Investment Maturity", "C", ["MATURITY", "FD MATURITY", "RD MATURITY", "MATURITY PROCEEDS", "FD CLOSURE", "FD CLOSED", "FD PREMAT*", ("FD", -1), ("FIXED DEPOSIT", -1), ("TERM DEPOSIT", -1)], 0, S),
    (23, "Pension Income", "C", ["PENSION", "PENSION CREDIT", "RETIREMENT BENEFIT"], 0, S),
    (24, "Retirement / Settlement Income", "C", ["GRATUITY", "LEAVE ENCASH*", "PF WITHDRAWAL", "EPFO", "PF FINAL", "PF SETTLEMENT"], 1, S),
    (25, "Rent Paid", "D", ["RENT", "HOUSE RENT", "MONTHLY RENT", "FLAT RENT"], 1, S),
    (26, "Rent Received", "C", ["RENT", "RENT RECEIVED", "RENT FROM TENANT", "RENTAL", "HOUSE RENT", "MONTHLY RENT"], 1, S),
    (27, {"D": "Rent Paid", "C": "Rent Received"}, "B", ["FLAT RENT", "RENT FOR"], 1, S),
    (28, "Society Maintenance", "D", [("MAINTENANCE", -1), "SOCIETY", "CHS", "SOC MAINT*", "SOCIETY MAINTENANCE", "MAINT CHARGES", "SOCIETY MAINT*"], 0, S),
    (29, {"D": "Deposit Given", "C": "Deposit Received"}, "B", ["DEPOSIT", "SECURITY DEPOSIT", "ADVANCE", "ADVANCE RENT"], 0, S),
    (30, "Brokerage Expense", "D", ["BROKERAGE", "BROKER FEE", "AGENT COMM*", "PROPERTY BROKER"], 1, S),
    (31, "Home Loan EMI", "D", ["HOME LOAN", "HL EMI", "HOUSING LOAN", "HOME LN", "HSG LOAN"], 0, S),
    (32, "Loan EMI", "D", ["CAR LOAN", "VEHICLE", "AUTO LOAN", "VEHICLE LOAN", "TWO WHEELER LOAN"], 0, S),
    (33, "Personal Loan EMI", "D", ["PERSONAL LOAN", "PL EMI", "CONSUMER LOAN", "CONSUMER DURABLE"], 0, S),
    (34, "Education Loan EMI", "D", ["EDUCATION LOAN", "EDU LOAN", "STUDENT", "STUDENT LOAN"], 0, S),
    (35, "Gold Loan EMI", "D", ["GOLD LOAN", "GL EMI", "MUTHOOT", "MANAPPURAM", "GOLD LOAN INT*"], 0, S),
    (36, "Loan Received", "C", ["LOAN DISB*", "LOAN CREDIT", "LOAN SANCTION", "DISBURSEMENT", "DISBURSAL"], 1, S),
    (37, "Loan Repayment", "D", ["LOAN REPAY*", "LOAN CLOSURE", "FORECLOSURE", "PRECLOSURE", "PART PREPAYMENT"], 1, S),
    (38, "Credit Card Payment", "D", ["CREDIT CARD", "CC PAYMENT", "CC BILL", "CARD PMT", "CC PMT", "CREDITCARD"], 1, S),
    (39, "NBFC Loan EMI", "D", ["BAJAJ FINANCE", "BAJAJ FINSERV", "BAJAJ FIN", "HDFC CREDILA", "CREDILA", "TATA CAPITAL", "HOME CREDIT", "FULLERTON", "HDB FINANCIAL", "L&T FINANCE", "MAHINDRA FINANCE", "SHRIRAM FINANCE"], 0, S),
    (40, "Auto-Debit (Loan/Insurance/SIP)", "D", ["NACH", "ECS", "SI-", "STANDING INSTRUCTION", "ACH DR", "ACH D-", "AUTO DEBIT", "MANDATE", "NACH DR"], 0, CH),
    (41, "Interest Expense", "D", ["OD INT*", "OVERDRAFT", "CC LIMIT", "INT ON OD", "OD INTEREST"], 1, S),
    (42, "Loan Charges", "D", ["PROCESSING FEE", "DOCUMENTATION FEE", "LOAN PROCESSING", "PROC FEE", "PROCESSING CHARGES"], 1, S),
    (43, "Electricity Bill", "D", ["ELECTRICITY", "TATA POWER", "MSEDCL", "BESCOM", "CESC", "BSES", "MAHAVITARAN", "ADANI ELECTRICITY", "TORRENT POWER", "MSEB", "ELECTRIC", "TNEB", "TSSPDCL", "UPPCL", "BEST UNDERTAKING"], 0, S),
    (44, "Gas Bill", "D", ["GAS", "MAHANAGAR GAS", "IGL", "ADANI GAS", "PNG", "LPG", "GUJARAT GAS", "MNGL", "MAHARASHTRA NATURAL GAS"], 0, S),
    (45, "LPG Gas Cylinder", "D", ["INDANE", "HP GAS", "BHARAT GAS", "LPG REFILL", "INDANE GAS"], 1, S),
    (46, "Water Bill", "D", ["WATER", "WATER SUPPLY", "MUNICIPAL WATER", "WATER TAX", "WATER BILL"], 0, S),
    (47, "Mobile / Telecom Bill", "D", ["AIRTEL", "BHARTI AIRTEL", "JIO", "RELIANCE JIO", "VI", "VODAFONE", "VODAFONE IDEA", "BSNL", "MTNL", ("RECHARGE", -1), "POSTPAID", "PREPAID", "MOBILE BILL"], 0, S),
    (48, "Internet Bill", "D", ["BROADBAND", "WIFI", "WI-FI", "FIBERNET", "ACT FIBERNET", "HATHWAY", "TATA PLAY FIBER", "EXCITEL", "AIRTEL XSTREAM FIBER", "FIBRE"], 0, S),
    (49, "DTH / Cable TV Bill", "D", ["DTH", "TATA PLAY", "TATA SKY", "DISH TV", "AIRTEL XSTREAM", "SUN DIRECT", "D2H", "CABLE TV", "VIDEOCON D2H"], 0, S),
    (50, "Property Tax", "D", ["PROPERTY TAX", "MUNICIPAL TAX", "HOUSE TAX", "PROP TAX", "PROPERTYTAX"], 1, S),
    (51, "Food Expenses", "D", ["SWIGGY", "BUNDL TECHNOLOGIES", "BUNDL"], 0, S),
    (52, "Food Expenses", "D", ["ZOMATO", "ZOMATO LTD", "ZOMATO ORDER"], 0, S),
    (53, "Food Expenses", "D", ["RESTAURANT", "HOTEL", "CAFE", "CAFÉ", "CANTEEN", "DHABA", "BARBEQUE NATION", "FOOD", "EATERY", "FOOD COURT", "BIRYANI", "KITCHEN"], 0, S),
    (54, "Food Expenses", "D", ["DOMINOS", "DOMINO", "PIZZA HUT", "PIZZA", "KFC", "MCDONALDS", "MCDONALD", "BURGER KING", "SUBWAY", "JUBILANT FOODWORKS"], 0, S),
    (55, "Food Expenses", "D", ["STARBUCKS", "CCD", "CAFE COFFEE DAY", "THIRD WAVE", "BLUE TOKAI", "CHAAYOS", "COFFEE"], 0, S),
    (56, "Food Expenses", "D", ["GROCERY", "GROCERIES", "BIGBASKET", "BIG BASKET", "DMART", "D MART", "AVENUE SUPERMARTS", "ZEPTO", "KIRANAKART", "BLINKIT", "GROFERS", "MORE RETAIL", ("MORE", -1), "KIRANA", "SUPERMARKET", "SUPER MARKET"], 0, S),
    (57, "Food Expenses", "D", ["DUNZO", "INSTAMART", "JIOMART", "SWIGGY INSTAMART", "BB DAILY", "MILKBASKET", "BBNOW"], 1, S),
    (58, "Food Expenses", "D", ["BAKERY", "BAKERS", "SWEET SHOP", "SWEETS", "HALDIRAMS", "HALDIRAM", "MONGINIS", "CHITALE"], 0, S),
    (59, "Food Expenses", "D", ["DAIRY", "MILK", "AMUL", "COUNTRY DELIGHT", "DOODH", "GOKUL"], 0, S),
    (60, "Food Expenses", "D", ["SABJI", "SABZI", "VEGETABLES", "VEGETABLE", "FRUITS", "FRUIT", "FISH", "MEAT", "CHICKEN", "MUTTON"], 0, S),
    (61, "Online Shopping", "D", ["AMAZON", "AMZN", "AMAZON PAY", "AMAZON SELLER SERVICES", "AMAZON INDIA"], 0, S),
    (62, "Online Shopping", "D", ["FLIPKART", "FLIPKART INTERNET", "FK INTERNET"], 0, S),
    (63, "Online Shopping", "D", ["MYNTRA", "AJIO", "NYKAA", "MEESHO", "TATA CLIQ", "TATACLIQ"], 0, S),
    (64, "Electronics Purchase", "D", ["CROMA", "RELIANCE DIGITAL", "VIJAY SALES", "POORVIKA", "INFINITI RETAIL"], 0, S),
    (65, "POS / Card Purchase", "D", ["POS", "ECOM PUR*", "ECOM", "CARD PURCHASE", "POS PRCH*", "PCD"], 0, CH),
    (66, "Online Shopping", "D", ["SNAPDEAL", "SHOPCLUES", "FIRSTCRY", "LENSKART"], 0, S),
    (67, "Online Shopping", "D", ["RELIANCE RETAIL", "BIG BAZAAR", "SPAR", "STAR BAZAAR", "RELIANCE SMART", "RELIANCE FRESH", "SHOPPERS STOP", "LIFESTYLE", "WESTSIDE", "PANTALOONS"], 0, S),
    (68, "Online Shopping", "D", ["DECATHLON", "SPORTS", "NIKE", "ADIDAS", "PUMA"], 0, S),
    (69, "Jewellery Purchase", "D", ["JEWELLERY", "JEWELLERS", "JEWELERS", "JEWELRY", "TANISHQ", "KALYAN", "KALYAN JEWELLERS", "MALABAR GOLD", "PNG JEWELLERS", "P N GADGIL", "PNG SONS"], 1, S),
    (70, "Travelling Expenses", "D", ["IRCTC", "TRAIN", "RAILWAY", "RAILWAYS", "RAIL", "RAIL BOOKING", "TRAIN TICKET"], 0, S),
    (71, "Travelling Expenses", "D", ["FLIGHT", "INDIGO", "INTERGLOBE", "SPICEJET", "AIR INDIA", "VISTARA", "AKASA", "AIRLINES", "AIRWAYS"], 0, S),
    (72, "Travelling Expenses", "D", ["MAKEMYTRIP", "MAKE MY TRIP", "GOIBIBO", "CLEARTRIP", "YATRA", "IXIGO", "EASEMYTRIP"], 0, S),
    (73, "Travelling Expenses", "D", ["OLA", "OLACABS", "OLA CABS", "ANI TECHNOLOGIES", "UBER", "RAPIDO", "ROPPEN", "MERU", "BLUESTAR", "BLUSMART", "BLU SMART", ("AUTO", -1)], 0, S),
    (74, "Travelling Expenses", "D", ["BUS TICKET", "REDBUS", "ABHIBUS", "APSRTC", "MSRTC", "KSRTC", "TSRTC", "BUS"], 0, S),
    (75, "Travelling Expenses", "D", ["METRO", "METRO RECHARGE", "DMRC", "MMRC", "BMRC", "MAHA METRO", "PUNE METRO"], 0, S),
    (76, "Fuel Expenses", "D", ["PETROL", "FUEL", "IOCL", "BPCL", "HPCL", "DIESEL", "CNG", "PETROLEUM", "FILLING STATION", "PETROL PUMP"], 0, S),
    (77, "Travelling Expenses", "D", ["FASTAG", "TOLL", "TOLL PLAZA", "NHAI", "HIGHWAY TOLL", "NETC"], 0, S),
    (78, "Parking Charges", "D", ["PARKING", "PARK PLUS", "PARK+", "GET MY PARKING", "PARKPLUS"], 1, S),
    (79, "Hotel / Accommodation", "D", ["HOTEL BOOKING", "OYO", "OYO ROOMS", "TREEBO", "BOOKING.COM", "AIRBNB", "AGODA", "FABHOTELS", "HOTEL STAY", "RESORT", "RESORTS"], 0, S),
    (80, "Travelling Expenses", "D", ["TICKET FOR", "TRAVEL", "TRAVELS", "TRIP", "TOUR", "TOURS"], 0, S),
    (81, "Travel Documentation", "D", ["VISA FEE", "VISA APPLICATION", "PASSPORT", "TRAVEL INSURANCE", "VFS", "BLS INTERNATIONAL"], 0, S),
    (82, "Travel Shopping", "D", ["LUGGAGE", "TRAVEL ACCESS*", "SAMSONITE", "VIP", "VIP INDUSTRIES", "AMERICAN TOURISTER", "SAFARI INDUSTRIES"], 0, S),
    (83, "Life Insurance Premium", "D", ["LIC", "LIFE INSURANCE", "LIC PREMIUM", "TERM PLAN", "LIC OF INDIA", "HDFC LIFE", "SBI LIFE", "ICICI PRU*", "MAX LIFE", "TATA AIA", "BAJAJ ALLIANZ LIFE", "KOTAK LIFE", "PMJJBY"], 0, S),
    (84, "Health Insurance Premium", "D", ["HEALTH INSURANCE", "STAR HEALTH", "ICICI LOMBARD", "NIVA BUPA", "MAX BUPA", "CARE HEALTH", "HDFC ERGO", "MEDICLAIM", "RELIGARE HEALTH", "ADITYA BIRLA HEALTH"], 0, S),
    (85, "Vehicle Insurance Premium", "D", ["VEHICLE INS*", "MOTOR INS*", "CAR INS*", "BIKE INS*", "TWO WHEELER INS*"], 1, S),
    (86, "Home Insurance Premium", "D", ["HOME INS*", "PROPERTY INS*", "FIRE INS*"], 1, S),
    (87, "Insurance Claim Received", "C", ["CLAIM", "SETTLEMENT", "TPA", "CLAIM SETTLEMENT"], 0, S),
    (88, "Accident Insurance Premium", "D", ["ACCIDENT INS*", "PA COVER", "PERSONAL ACCIDENT", "PMSBY"], 1, S),
    (89, "Mutual Fund Investment (SIP)", "D", ["SIP", "SYSTEMATIC", "MF PURCHASE", "MUTUAL FUND", "BSE STAR MF", "CAMS", "KFINTECH", "MF SIP"], 0, S),
    (90, "Mutual Fund Investment (Lump Sum)", "D", ["LUMP SUM", "LUMPSUM", "MF ADDITIONAL", "ONE TIME MF"], 1, S),
    (91, "Mutual Fund Redemption", "C", ["REDEMPTION", "SWP", "MF REDEEM", "REDEEM", "MF RED*", ("MUTUAL FUND", -1), ("CAMS", -1), ("KFINTECH", -1)], 0, S),
    (92, {"D": "Stock / Trading Investment", "C": "Stock / Trading Payout"}, "B", ["ZERODHA", "GROWW", "NEXTBILLION", "UPSTOX", "RKSV", "ANGEL ONE", "ANGEL BROKING", "KITE", "5PAISA", "ICICI SECURITIES", "HDFC SECURITIES", "KOTAK SECURITIES", "MOTILAL OSWAL", "SHAREKHAN", "DHAN"], 0, S),
    (93, "Fixed Deposit Booked", "D", ["FD", "FIXED DEPOSIT", "TERM DEPOSIT", "FD BOOKING", "FD BOOKED", "TD BOOKING", "TO FD"], 0, S),
    (94, "Recurring Deposit", "D", ["RD", "RECURRING DEPOSIT", "RD INSTALLMENT", "RD INSTALMENT"], 0, S),
    (95, "PPF Investment", "D", ["PPF", "PUBLIC PROVIDENT"], 1, S),
    (96, "NPS Investment", "D", ["NPS", "NATIONAL PENSION", "PENSION FUND", "PRAN", "NPS TRUST"], 1, S),
    (97, "Gold Investment", "D", ["GOLD", "SOVEREIGN GOLD", "SGB", "DIGITAL GOLD", "SAFEGOLD", "MMTC PAMP", "AUGMONT"], 0, S),
    (98, "Post Office Investment", "D", ["NSC", "KVP", "SCSS", "NATIONAL SAVINGS", "KISAN VIKAS", "POST OFFICE", "INDIA POST"], 0, S),
    (99, "Sukanya Samriddhi Investment", "D", ["SUKANYA", "SSY", "SSA", "SUKANYA SAMRIDDHI"], 1, S),
    (100, "Equity / Share Investment", "D", ["SHARE", "SHARES", "EQUITY", "IPO", "ASBA"], 1, S),
    (101, "Cryptocurrency Purchase", "D", ["CRYPTO", "WAZIRX", "ZANMAI", "COINSWITCH", "COINDCX", "BITBNS", "MUDREX"], 1, S),
    (102, "Income Tax Payment", "D", ["INCOME TAX", "IT PAYMENT", "TDS", "SELF ASSESSMENT TAX", "SELF ASSESSMENT", "CHALLAN 280", "OLTAS", "CBDT", "ITNS 280"], 1, S),
    (103, "Advance Tax Payment", "D", ["ADVANCE TAX", "ADVANCE IT PAYMENT", "ADV TAX"], 2, S),
    (104, "GST Payment", "D", ["GST PAYMENT", "GST CHALLAN", "GSTN", "GST PMT"], 1, S),
    (105, "Tax Refund Received", "C", ["TDS REFUND", "IT REFUND", "TAX REFUND", "INCOME TAX REFUND", "CPC REFUND"], 1, S),
    (106, "Professional Tax", "D", ["PROFESSIONAL TAX", "PT", "PTAX", "PTRC", "PTEC", "PROF TAX"], 1, S),
    (107, "Stamp Duty / Registration", "D", ["STAMP DUTY", "REGISTRATION FEE", "SUB-REGISTRAR", "SUB REGISTRAR", "IGR", "GRAS"], 1, S),
    (108, "Local Body Tax", "D", ["OCTROI", "LOCAL BODY TAX", "LBT", ("MUNICIPAL", -1), ("MUNICIPAL CORPORATION", -1)], 0, S),
    (109, "Education Fee", "D", ["SCHOOL", "TUITION", "COLLEGE", "UNIVERSITY", ("FEE", -1), ("FEES", -1), "SCHOOL FEE", "TUITION FEE", "COLLEGE FEE"], 0, S),
    (110, "Education Fee", "D", ["COACHING", "CLASSES", "INSTITUTE", "ACADEMY", "TUTORIALS", "TUTORIAL"], 0, S),
    (111, "Education Fee", "D", ["UDEMY", "COURSERA", "UNACADEMY", "BYJU", "BYJUS", "BYJU'S", "EDUREKA", "SIMPLILEARN", "UPGRAD", "VEDANTU", "PHYSICS WALLAH"], 0, S),
    (112, "Education Fee", "D", ["BOOK", "BOOKS", "STATIONERY", "EXAM FEE", "ADMISSION", "TEXTBOOK", "TEXTBOOKS", "CROSSWORD"], 0, S),
    (113, "Education Fee", "D", ["HOSTEL", "MESS FEE", "LIBRARY FEE", "HOSTEL FEE"], 0, S),
    (114, "Scholarship / Fellowship Income", "C", ["SCHOLARSHIP", "FELLOWSHIP", "STIPEND"], 1, S),
    (115, "Medical Expenses", "D", ["HOSPITAL", "CLINIC", "DIAGNOSTIC*", "PATHOLOGY", "LAB TEST", "LABORATORY", "SRL", "METROPOLIS", "THYROCARE", "LAL PATHLABS", "MEDICAL"], 0, S),
    (116, "Medical Expenses", "D", ["PHARMACY", "MEDICAL STORE", "1MG", "TATA 1MG", "PHARMEASY", "NETMEDS", "APOLLO PHARMACY", "MEDPLUS", "CHEMIST", "CHEMISTS", "MEDICOS", "MEDICALS", "WELLNESS FOREVER"], 0, S),
    (117, "Doctor Consultation", "D", ["DOCTOR", "DR.", "CONSULTATION", "OPD", "SPECIALIST FEE", "CONSULTATION FEE"], 0, S),
    (118, "Medical Expenses", "D", ["APOLLO", "FORTIS", "MAX HOSPITAL", "MAX HEALTHCARE", ("MAX", -1), "MANIPAL", "NARAYANA", "RUBY HALL", "JEHANGIR", "SAHYADRI", "DEENANATH", "KOKILABEN", "LILAVATI"], 0, S),
    (119, "Medical Expenses", "D", ["DENTAL", "DENTIST", "ORTHODONTIST", "DENTAL CLINIC"], 1, S),
    (120, "Medical Expenses", "D", ["EYE", "OPTICIAN", "OPTICIANS", "LENSKART", "TITAN EYE", "SPECTACLES", "OPTICALS"], 1, S),
    (121, "Health & Fitness", "D", ["GYM", "FITNESS", "CULT.FIT", "CULT FIT", "CULTFIT", "CUREFIT", "YOGA", "CROSSFIT", "GOLD'S GYM", "GOLDS GYM", "ANYTIME FITNESS"], 0, S),
    (122, "Emergency Medical", "D", ["AMBULANCE", "EMERGENCY", "ICU", "SURGERY", "SURGERY FEE", "ICU CHARGES"], 1, S),
    (123, "Vehicle/Appliance Maintenance", "D", ["SERVICING", "REPAIR", "REPAIRS", "SERVICE CENTER", "SERVICE CENTRE", "GARAGE"], 0, S),
    (124, "Personal Expenses", "D", ["SALON", "PARLOUR", "PARLOR", "SPA", "GROOMING", "BARBER", "HAIR CUT", "HAIRCUT", "JAWED HABIB", "LAKME SALON"], 0, S),
    (125, "Personal Expenses", "D", ["LAUNDRY", "DRY CLEAN*", "PRESSTO", "TUMBLEDRY", "UCLEAN", "IRONING"], 0, S),
    (126, "Personal Expenses", "D", ["TAILOR", "TAILORS", "STITCHING", "ALTERATION", "BOUTIQUE"], 0, S),
    (127, "Personal Expenses", "D", ["MAID", "DOMESTIC", "COOK", "DRIVER", "NANNY", "HOUSE HELP"], 1, S),
    (128, "Furniture Purchase", "D", ["FURNITURE", "PEPPERFRY", "URBAN LADDER", "IKEA", "GODREJ INTERIO", "HOME CENTRE", "WAKEFIT"], 0, S),
    (129, "Home Repair / Services", "D", ["PLUMBER", "ELECTRICIAN", "CARPENTER", "PEST CONTROL", "AC SERVICE", "AC REPAIR", "RO SERVICE"], 1, S),
    (130, "Home Improvement", "D", ["PAINT", "PAINTS", "HARDWARE", "HOME IMPROVEMENT", "ASIAN PAINTS", "BERGER", "PAINTER"], 0, S),
    (131, "Courier / Delivery Charges", "D", ["COURIER", "COURIERS", "DELHIVERY", "BLUE DART", "BLUEDART", "SPEED POST", "DTDC", "FEDEX", "DHL", "SHIPROCKET"], 1, S),
    (132, "Home Services", "D", ["URBAN COMPANY", "URBANCLAP", ("UC", -1), "HOME SERVICE", "CLEANING", "CLEANING SERVICE", "DEEP CLEANING"], 0, S),
    (133, "Pet Expenses", "D", ["PET", "PETS", "VETERINARY", "VET", "PET FOOD", "PET SHOP", "HEADS UP FOR TAILS", "SUPERTAILS"], 0, S),
    (134, "OTT Subscription", "D", ["NETFLIX", "HOTSTAR", "DISNEY", "PRIME VIDEO", "AMAZON PRIME", "SONY LIV", "SONYLIV", "ZEE5", "MUBI", "JIOCINEMA", "JIOHOTSTAR"], 1, S),
    (135, "OTT Subscription", "D", ["SPOTIFY", "APPLE MUSIC", "YOUTUBE PREMIUM", "YOUTUBE", "GAANA", "JIOSAAVN", "WYNK"], 1, S),
    (136, "OTT Subscription", "D", ["NEWSPAPER", "MAGAZINE", "KINDLE", "KINDLE UNLIMITED", "SCRIBD", "AUDIBLE"], 1, S),
    (137, "Personal Expenses", "D", ["MOVIE", "MOVIES", "PVR", "INOX", "BOOKMYSHOW", "BIGTREE", "CINEPOLIS", "CINEMA"], 0, S),
    (138, "Personal Expenses", "D", ["GAMING", "PLAYSTATION", "STEAM", "GOOGLE PLAY", "APPLE APP", "XBOX", "DREAM11"], 0, S),
    (139, "Software / Cloud Subscription", "D", ["ICLOUD", "GOOGLE ONE", "DROPBOX", "MICROSOFT 365", "MICROSOFT", "OFFICE 365", "CHATGPT", "OPENAI", "ANTHROPIC", "CLAUDE.AI", "ADOBE", "CANVA", "ZOOM"], 1, S),
    (140, "Personal Expenses", "D", ["AMUSEMENT PARK", "WATER PARK", "IMAGICA", "WONDERLA", "ESSEL WORLD", "ESSEL", "KIDZANIA", "SNOW WORLD"], 1, S),
    (141, "Personal Expenses", "D", ["EVENT", "EVENTS", "CONCERT", "SHOW", "INSIDER.IN", "PAYTM INSIDER"], 0, S),
    (142, "Donation / Charity", "D", ["DONATION", "CHARITY", "TRUST", "NGO", "FOUNDATION", "CHARITABLE"], 0, S),
    (143, "Religious Donation", "D", ["TEMPLE", "MANDIR", "CHURCH", "MOSQUE", "MASJID", "GURUDWARA", "DEVASTHAN", "DEVASTHANAM", "SANSTHAN", "TIRUMALA", "SIDDHIVINAYAK", "SHIRDI"], 1, S),
    (144, "Government Relief Fund", "D", ["PM CARES", "CM RELIEF", "RELIEF FUND", "DISASTER FUND", "PMNRF"], 2, S),
    (145, "Religious Offering", "D", ["TITHE", "ZAKAT", "DAAN", "DAKSHINA", "OFFERING"], 1, S),
    (146, "Cash Withdrawal", "D", ["ATM", "ATM WDL", "ATM WITHDRAWAL", "CASH WDL", "NFS WDL", "ATM-CASH", "NFS", "WDL", "CASH WITHDRAWAL", "CASH-WDL", "ATW", "NWD", "CASH PAID", ("CASH", -1)], 0, S),
    (147, "Cash Deposit", "C", ["CASH DEP*", "CDM", "CASH DEPOSIT", "BY CASH", "CASH-DEP*", "CDM DEPOSIT", "BNA", ("CASH", -1)], 1, S),
    (148, "Self Transfer (Inter-Account)", "B", ["SELF", "SELF TRANSFER", "TRANSFER TO SELF", "OWN A/C", "OWN AC", "OWN ACCOUNT", "TO SELF", "BY SELF"], 1, SELF),
    (149, "Auto Sweep FD", "B", ["SWEEP IN", "SWEEP OUT", "AUTO SWEEP", "SWEEP", "FLEXI", "FLEXI DEPOSIT"], 2, S),
    (150, "Inter-Bank Self Transfer", "B", ["OWN TRANSFER", "INTER-BANK", "INTER BANK", "INTERBANK", "OWN A/C TRANSFER"], 2, SELF),
    (151, {"D": "Deposit / Advance Given", "C": "Deposit / Advance Received"}, "B", ["SECURITY", "LENDING", "HAND LOAN", "LOAN TO", "LOAN FROM"], 0, S),
    (152, "[Beneficiary Name]", "B", [], 0, NAME),
    (153, "Gift", "B", ["BIRTHDAY", "GIFT", "GIFTS", "SHAGUN", "WEDDING", "ANNIVERSARY"], 0, S),
    (154, "Wallet Load / UPI Transfer", "B", ["GOOGLE PAY", "GPAY", "PHONEPE", "PAYTM", "MOBIKWIK", "FREECHARGE", "WALLET", "WALLET LOAD", "PAYTM WALLET"], 0, CH),
    (155, "[Person Name]", "B", [], 0, NAME),
    (156, "Cashback / Reward Income", "C", ["CASHBACK", "CASH BACK", "REWARD", "REWARDS", "SCRATCH CARD"], 1, S),
    (157, "Government Fee (Passport)", "D", ["PASSPORT", "PASSPORT SEVA", "MEA", "EMBASSY", "CONSULATE"], 1, S),
    (158, "Legal Expenses", "D", ["COURT", "LEGAL", "ADVOCATE", "LAWYER", "NOTARY", "ADV", "SOLICITOR"], 1, S),
    (159, "Government Services", "D", ["AADHAAR", "AADHAR", "PAN CARD", "DRIVING LICENSE", "DRIVING LICENCE", "RTO", "VOTER ID", "UIDAI", "PARIVAHAN", "UTIITSL"], 1, S),
    (160, "Traffic Fine / Penalty", "D", ["CHALLAN", "TRAFFIC", "E-CHALLAN", "ECHALLAN", "FINE", "TRAFFIC POLICE"], 0, S),
    (161, "Property Purchase / Booking", "D", ["RERA", "BUILDER", "BUILDERS", "FLAT BOOKING", "AGREEMENT", "DEVELOPERS", "REALTY"], 0, S),
    (162, "Government Subsidy Received", "C", ["SUBSIDY", "DBT", "DIRECT BENEFIT", "PM KISAN", "PMKISAN"], 1, S),
    (163, "Business Income", "C", ["INVOICE", "CLIENT", "PROJECT FEE"], 0, S),
    (164, "Office/Business Rent", "B", ["OFFICE RENT", "SHOP RENT", "COMMERCIAL RENT", ("COMMERCIAL", -1), "GODOWN RENT"], 1, S),
    (165, "Employee Salary Expense", "D", ["STAFF SALARY", "EMPLOYEE SALARY", "EMPLOYEE", "WAGES PAID", "EMP SALARY", "SALARY PAID", "PAYROLL", "SALARY", "WAGES"], 0, S),
    (166, "Business Purchase / Inventory", "D", ["RAW MATERIAL", "STOCK", "INVENTORY", "SUPPLIER", "SUPPLIERS", "STOCK PURCHASE"], 0, S),
    (167, "Marketing / Advertising Expense", "D", ["ADVERTISING", "MARKETING", "GOOGLE ADS", "META ADS", "FACEBOOK ADS", "ADS", "PROMO", "ADVERTISEMENT"], 0, S),
    (168, "IT / Hosting Expense", "D", ["DOMAIN", "HOSTING", "AWS", "AMAZON WEB SERVICES", "AZURE", "SERVER", "WEBSITE", "GODADDY", "HOSTINGER", "DIGITALOCEAN", "GOOGLE CLOUD"], 1, S),
    (169, "Business License / Registration", "D", ["REGISTRATION", "LICENSE", "LICENCE", "TRADE LICENSE", "FSSAI", "SHOP ACT", "GUMASTA", "UDYAM", "ROC FEE"], 0, S),
    (170, "Professional Fee (CA/Audit)", "D", ["CA FEE", "AUDIT", "AUDIT FEE", "ACCOUNTANT", "TAX FILING", "CHARTERED ACCOUNTANT", "ACCOUNTING", "ITR FILING"], 1, S),
    (171, "Printing / Stationery", "D", ["PRINTING", "XEROX", "PHOTOCOPY", "LAMINATION", "PRINTERS"], 0, S),
    (172, "Flowers / Gift Expenses", "D", ["FLOWERS", "FLOWER", "FLORIST", "FERNS N PETALS", "FNP", "BOUQUET"], 0, S),
    (173, "Photography / Event Expense", "D", ["PHOTOGRAPHY", "PHOTOGRAPHER", "STUDIO", "ALBUM", "PHOTO STUDIO", "VIDEOGRAPHY"], 1, S),
    (174, "Religious / Pooja Expenses", "D", ["ASTROLOGY", "ASTROLOGER", "PANDIT", "POOJA", "PUJA", "HAVAN", "PUJA SAMAGRI", "GRIHA PRAVESH"], 0, S),
    (175, "Child Care / Pre-School Fee", "D", ["CHILD CARE", "CHILDCARE", "CRECHE", "DAYCARE", "DAY CARE", "PLAYSCHOOL", "PLAY SCHOOL", "PRESCHOOL", "PRE SCHOOL", "KIDZEE", "EUROKIDS"], 1, S),
    (176, "Relocation / Moving Expenses", "D", ["MOVING", "PACKERS", "MOVERS", "RELOCATION", "SHIFTING", "AGARWAL PACKERS", "PACKERS AND MOVERS"], 1, S),
    (177, "Wedding / Celebration Expenses", "D", ["WEDDING", ("MARRIAGE", 1), ("BANQUET", 1), ("CATERING", 1), ("CATERERS", 1), ("MANDAP", 1), ("LAWNS", 1)], 0, S),
    (178, "Chit Fund / Informal Savings", "B", ["CHIT FUND", "CHIT", "KITTY", "KITTY PARTY", "BACHAT GAT", "MUTUAL AID", "BC COMMITTEE"], 1, S),
    (179, "[Person Name]", "B", [], 0, NAME),
    (180, "Transaction Reversal", "B", ["REVERSAL", ("REV", 1), ("FAILED TXN", 1), ("FAILED", 1), ("REVERSED", 1), "TRANSACTION REVERSAL"], 0, S),
    (181, "Suspense", "B", [], 0, CODES),
    (182, "Cred Payment", "D", ["CRED", "CRED CLUB", "CREDCLUB", "CRED.UTILITY", "DREAMPLUG"], 1, S),
    # ---- supplementary judgement rules (always lose to the guide) ----
    ("X1", "Insurance Premium", "D", ["INSURANCE", "INS PREMIUM", "PREMIUM", "POLICY"], -1, S),
    ("X2", "Loan EMI", "D", ["EMI", "LOAN", "LOAN EMI"], -1, S),
    ("X3", "Bank Charges", "D", ["CHARGES", "CHGS", "CHG", "SERVICE CHARGE", "SERVICE CHARGES", "DPCHG*"], -1, S),
    # ACH credits from a company ('ACH/VARUN BEVERAGES LIMI/...') are
    # dividend / InvIT distributions in practice.
    ("X4", "Dividend Income", "C", ["ACH C-", "ACH CR", "NACH CR", "ACH CREDIT", "APBS", "ACH", "INVIT DISTRIBUTION"], 0, CH),
    ("X5", "Utility Bill Payment", "D", ["BIL", "BILLPAY", "BILL PAY", "BBPS", "BILLDESK", "BILL PAYMENT"], 0, CH),
    ("X6", "Loan Received", "C", [("LOAN", -1)], -1, S),
    # ICICI Direct 3-in-1 account: 'EBA/F&O TRADE 12JUN/..', 'EBA/FNOUPSTRM..',
    # 'EBA/MCOMARGIN..', 'EBA/COMPEAKMG..' are share / F&O trading settlements
    # and margins; Sharekhan / CDSL credits are broker payouts.
    ("X7", {"D": "Stock / Trading Investment", "C": "Stock / Trading Payout"}, "B",
     ["EBA", "F&O TRADE", "FNOUPSTRM*", "MCOMARGIN*", "COMPEAKMG*", "SHARE KHAN", "SHAREKHAN",
      "CENTRAL DEPOSITORY", "CDSL"], 0, S),
    # ICICI 'GIB/<ref>/DTAX' = direct tax paid through Govt. i-banking.
    ("X8", "Income Tax Payment", "D", ["DTAX", "DIRECT TAX"], 1, S),
    # Axis 'BRN-PYMT-CARD-<card no>' = credit card bill paid at the branch.
    ("X9", "Credit Card Payment", "D", ["PYMT CARD", "CARD PYMT", "PYMT-CARD"], 1, S),
    ("X10", {"D": "Mutual Fund Investment (SIP)", "C": "Mutual Fund Redemption"}, "B",
     ["AXISMF", "AXIS MF", "SBIMF", "HDFCMF", "ICICIMF", "NIPPON MF", "AXIS MULTI ASSE*"], 0, S),
    # Union / SBI style interest lines: Senior Citizen Savings Scheme
    # ('01234SCSS01234 I-11100 T-0'), FD interest net of TDS
    # ('...Int:10000.00 and TAX:1000.00'), 'IO For <FD no>' (interest out),
    # Kotak 'TD Int:' (term-deposit interest).
    ("X11", "Bank Interest Income", "C", ["*SCSS*", "INT:", "INT.PD", "INT PD", "TD INT", "IO FOR", "INT.CR",
                                          "INTEREST PAID", "INT PAID"], 1, S),
    # 'Repayment credit [FD no]' = FD / RD maturity paid back to the account.
    ("X12", "FD Investment Maturity", "C", ["REPAYMENT CREDIT", "TD CLOSURE", "FD CLOSURE", "RD CLOSURE",
                                            "TRAN. FOR PRINCIPAL"], 1, S),
    # an ATM line on the CREDIT side is a failed / reversed withdrawal
    ("X13", "Transaction Reversal", "C", ["ATM:", "ATM REV*", "ATM WDL REV*"], 0, S),
    ("X14", "Mobile / Telecom Bill", "D", ["RECHARGE*", "MOBILE RECHARGE*"], 0, S),
    # '<name> & ASSOCIATES' on the debit side: CA / legal / consultants' fees
    ("X15", "Professional Fee (CA/Audit)", "D", ["ASSOCIATES", "CHARTERED ACCOUNTANT*", "ADVOCATE*"], 0, S),
    ("X16", "Donation / Charity", "D", ["SABHA", "SAMITI", "MANDAL", "SEVA SANGH", "DEVASTHAN*"], 0, S),
    # annuity / pension paid by an insurer every month
    ("X17", "Pension Income", "C", ["ANNUITY", "IPP CELL", "PENSION"], 0, S),
    # Kotak mobile banking: 'MB:SENT MONEY TO OWN <a/c>' / 'RECEIVED MONEY FROM OWN'
    ("X18", "Self Transfer (Inter-Account)", "B", ["SENT MONEY TO OWN", "RECEIVED MONEY FROM OWN",
                                                   "TO OWN ACCOUNT", "FROM OWN ACCOUNT", "OWN A/C TRF"], 2, SELF),
    # 'Int.Coll:<OD a/c>:05-10-2024 to 01-11-2024' = interest charged on OD / loan
    ("X19", "Loan/OD Interest Expense", "D", ["INT.COLL", "INT COLL", "OD INT*", "INTEREST COLLECTED"], 1, S),
    ("X20", "Health Insurance Premium", "D", ["HEALTH INS*", "GENERAL INS*", "MAHINDRA GENE*", "STAR HEALTH",
                                              "NIVA BUPA", "CARE HEALTH"], 1, S),
    ("X21", "Travelling Expenses", "D", ["TICKET*", "AIRWAYS", "AIRLINES", "OMAN AIR", "PURCHASE OF CURRENCY",
                                         "FOREX"], 0, S),
    ("X7B", {"D": "Stock / Trading Investment", "C": "Stock / Trading Payout"}, "B",
     ["ANGEL ONE", "ANGELONE*", "ANGEL BROKING", "UPSTOX", "GROWW", "5PAISA", "MOTILAL OSWAL"], 1, S),
]


class GuideRule:
    """Compiled form of one NARRATION_GUIDE row."""
    def __init__(self, order, no, nature, direction, keywords, priority, kind):
        self.order, self.no, self.direction, self.kind = order, no, direction, kind
        self.nature = nature
        self.patterns = []          # list of (regex, keyword, priority, length)
        for kw in keywords:
            prio = priority
            if isinstance(kw, tuple):
                kw, prio = kw
            self.patterns.append((self.compile_keyword(kw), kw.strip("*"), prio,
                                  len(re.sub(r"[^A-Z0-9]", "", kw.upper()))))

    @staticmethod
    def compile_keyword(kw):
        # 'WORD*' = word may continue ('RECHARGE*' -> RECHARGES);
        # '*WORD' = word may be glued to what is before it ('01234SCSS01234')
        prefix = kw.endswith("*")
        anywhere = kw.startswith("*")
        kw = kw.strip("*").upper().strip()
        parts = kw.split()
        body = r"[\s\-_/.,:]*".join(re.escape(p) for p in parts)
        lead = r"(?<![A-Z0-9])" if (kw[0].isalnum() and not anywhere) else ""
        tail = "" if (prefix or not kw[-1].isalnum()) else r"(?![A-Z0-9])"
        return re.compile(lead + body + tail)

    def nature_for(self, direction):
        if isinstance(self.nature, dict):
            return self.nature.get(direction) or list(self.nature.values())[0]
        return self.nature

    def applies_to(self, direction):
        return self.direction == "B" or self.direction == direction

    @property
    def label(self):
        return f"Guide #{self.no}" if isinstance(self.no, int) else f"Rule {self.no}"


GUIDE_RULES = [GuideRule(i, *row) for i, row in enumerate(NARRATION_GUIDE)]

# Natures that the guide can produce, with their keywords (used as "hints"
# when suggesting which client category a nature belongs to).
NATURE_HINTS = defaultdict(set)
for _r in GUIDE_RULES:
    natures = list(_r.nature.values()) if isinstance(_r.nature, dict) else [_r.nature]
    for _n in natures:
        for _p in _r.patterns:
            NATURE_HINTS[_n].add(_p[1])

# Guide rows whose narrations very often contain the client's OWN account
# number (interest, charges, FD, loans, tax).  For these the guide match wins
# over own-account (contra) detection.
BANK_INTERNAL_RULES = set(range(1, 15)) | {22, 31, 32, 33, 34, 35, 36, 37, 38, 41, 42, 93, 94,
                                            95, 99, 102, 103, 104, 105, 149}

# =============================================================================
# §3  CLIENT PROFILE & CATEGORIES
# =============================================================================
# Default template = the example category lists at the bottom of
# docs/categorisation_guide.md.  Staff edit these per client in "Client & Categories".
DEFAULT_RECEIPT_CATEGORIES = [
    ("Cash Deposit", "Physical cash deposited at bank branch or CDM machine"),
    ("SB Interest", "Savings bank interest credited by the bank"),
    ("Friends & Family", "Personal money received from friends or family members via UPI/NEFT/IMPS — individual person names, not companies"),
    ("Self Trf", "Transfer received from the client's own other bank account"),
    ("Navkiran", "Money received from Navkiran business entity"),
    ("Lotus Jewellers", "Receipts from Lotus Jewellers business"),
    ("Rent", "Rental income received"),
    ("Zerodha", "Payouts received from Zerodha trading/investment platform"),
    ("Misc", "Small identifiable credits that don't fit any other named category"),
    (SUSPENSE, "Credits that cannot be identified even after careful analysis"),
]
DEFAULT_PAYMENT_CATEGORIES = [
    ("Navkiran LLP", "Payments made to Navkiran LLP business entity"),
    ("Contra", "Transfer to the client's own other bank account (same person, different account)"),
    ("Cred Club", "Credit card bill payments made through the CRED app"),
    ("Online Delivery", "Food delivery, grocery delivery, quick commerce apps (Zomato, Swiggy, Zepto, Blinkit, etc.)"),
    ("Tata Power", "Electricity bill payment to Tata Power"),
    ("Insurance", "Insurance premium payments (LIC, HDFC Life, SBI Life, etc.)"),
    ("Zerodha", "Funds transferred to Zerodha trading account"),
    ("Friends/ Family", "Personal payments to friends or family members — individual persons not covered by any specific category above"),
    ("Misc", "Small identifiable expenses that don't fit any named category"),
    (SUSPENSE, "Debits that cannot be identified even after careful analysis"),
]


class ClientProfile:
    """Everything that belongs to one client: categories, own accounts,
    name variations, Nature->Category overrides and learned rules.
    Saved as JSON in the 'profiles' folder."""

    def __init__(self):
        self.client_name = ""
        self.fy = "FY 25-26"
        self.own_accounts = []          # list of account-number strings
        self.name_variations = []       # list of names ("ROHAN MEHTA", "R A MEHTA")
        # Auto mode (default): the list is built from the client's own
        # transactions when statements are processed; it starts almost empty.
        self.receipt_categories = [{"name": "Misc Receipts", "nature": "Small identifiable credits that don't fit any other head"}]
        self.payment_categories = [{"name": "Misc Expenses", "nature": "Small identifiable expenses that don't fit any other head"}]
        self.nature_map = {"C": {}, "D": {}}   # user-confirmed Nature -> Category
        self.auto_nature_map = {"C": {}, "D": {}}   # Nature -> auto-built head (Auto mode)
        self.learned_rules = []         # [{"key","dir","category"}]
        # 'auto' = categories are built from this client's own transactions
        # every time statements are processed (see §6B); 'manual' = use the
        # list on the Client & Categories page exactly as it is.
        self.category_mode = "auto"
        self.ensure_suspense()

    def use_example_template(self):
        """Switch to the fixed example list from docs/categorisation_guide.md
        (the v1 behaviour) in 'My list' mode."""
        self.receipt_categories = [{"name": n, "nature": d} for n, d in DEFAULT_RECEIPT_CATEGORIES]
        self.payment_categories = [{"name": n, "nature": d} for n, d in DEFAULT_PAYMENT_CATEGORIES]
        self.auto_nature_map = {"C": {}, "D": {}}
        self.category_mode = "manual"
        self.ensure_suspense()

    # ---- category helpers ----------------------------------------------
    def ensure_suspense(self):
        for lst in (self.receipt_categories, self.payment_categories):
            if not any(c["name"].strip().lower() == SUSPENSE.lower() for c in lst):
                lst.append({"name": SUSPENSE, "nature": "Transactions that cannot be identified"})
            for c in lst:
                if c["name"].strip().lower() == SUSPENSE.lower():
                    c["name"] = SUSPENSE

    def categories(self, direction):
        """direction 'C' -> receipt categories, 'D' -> payment categories."""
        return self.receipt_categories if direction == "C" else self.payment_categories

    def category_names(self, direction):
        return [c["name"] for c in self.categories(direction)]

    # ---- persistence -----------------------------------------------------
    def to_dict(self):
        return {
            "client_name": self.client_name, "fy": self.fy,
            "own_accounts": self.own_accounts, "name_variations": self.name_variations,
            "receipt_categories": self.receipt_categories,
            "payment_categories": self.payment_categories,
            "nature_map": self.nature_map, "learned_rules": self.learned_rules,
            "category_mode": self.category_mode, "auto_nature_map": self.auto_nature_map,
            "saved_on": dt.datetime.now().isoformat(timespec="seconds"),
            "app_version": 1,
        }

    @classmethod
    def from_dict(cls, d):
        p = cls()
        p.client_name = d.get("client_name", "")
        p.fy = d.get("fy", p.fy)
        p.own_accounts = [str(a) for a in d.get("own_accounts", [])]
        p.name_variations = list(d.get("name_variations", []))
        if d.get("receipt_categories"):
            p.receipt_categories = [{k: v for k, v in c.items() if k in ("name", "nature", "auto", "custom", "entity")}
                                    for c in d["receipt_categories"]]
        if d.get("payment_categories"):
            p.payment_categories = [{k: v for k, v in c.items() if k in ("name", "nature", "auto", "custom", "entity")}
                                    for c in d["payment_categories"]]
        nm = d.get("nature_map") or {}
        p.nature_map = {"C": dict(nm.get("C", {})), "D": dict(nm.get("D", {}))}
        p.learned_rules = list(d.get("learned_rules", []))
        p.category_mode = d.get("category_mode", "auto")
        am = d.get("auto_nature_map") or {}
        p.auto_nature_map = {"C": dict(am.get("C", {})), "D": dict(am.get("D", {}))}
        p.ensure_suspense()
        return p

    def save(self, path=None):
        os.makedirs(PROFILES_DIR, exist_ok=True)
        if not path:
            path = os.path.join(PROFILES_DIR, safe_file_part(self.client_name or "Client") + ".json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2, ensure_ascii=False)
        return path

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


# =============================================================================
# §4  PDF CONVERTER
# =============================================================================
# Strategy (in order):
#   1. pdfplumber table extraction on every page (works for ruled tables).
#   2. If that does not yield a usable transaction table, rebuild rows from
#      word x/y positions: find the header line, derive column boundaries from
#      header label positions, assign every word to a column.
# Both produce a "grid" (list of rows, each a list of cell strings) which the
# statement parser (§5) then turns into transactions — so multi-line
# narrations, repeated headers and footers are handled in one place.

import pdfplumber
try:
    from pdfminer.pdfdocument import PDFPasswordIncorrect
except Exception:  # pragma: no cover
    class PDFPasswordIncorrect(Exception):
        pass

# Junk lines that must never be treated as transaction continuation text.
JUNK_LINE_RE = re.compile(
    r"(page\s*\d+\s*(of|/)\s*\d+|^page\s*:?\s*\d+$|opening\s+balance|closing\s+balance|"
    r"computer\s+generated|does\s+not\s+require\s+(a\s+)?signature|this\s+is\s+a\s+system|"
    r"statement\s+of\s+account|account\s+statement|disclaimer|registered\s+office|"
    r"customer\s+care|toll\s+free|please\s+(note|check|contact)|unless\s+the\s+constituent|"
    r"brought\s+forward|carried\s+forward|^b/f$|^c/f$|^total\b|grand\s+total|end\s+of\s+statement|"
    r"\*{3,}|generated\s+(on|by)|www\.|https?://|gstin|cin\s*:|ifsc\s*:|micr\s*:|"
    r"abbreviations|legend\s*:|dr\s+count|cr\s+count|statement\s+summary)", re.I)


def _is_password_error(exc):
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    return isinstance(exc, PDFPasswordIncorrect) or "password" in name or "password" in text \
        or "encrypt" in text


def open_pdf(path, password=None):
    """Open a PDF with pdfplumber; raise PasswordRequired when needed."""
    try:
        pdf = pdfplumber.open(path, password=password or "")
        _ = len(pdf.pages)          # force parsing so password errors surface now
        if pdf.pages:
            pdf.pages[0].extract_words()
        return pdf
    except Exception as exc:
        if _is_password_error(exc) or (exc.__cause__ and _is_password_error(exc.__cause__)):
            raise PasswordRequired(path, wrong=bool(password))
        # pdfplumber wraps pdfminer errors; look inside
        try:
            from pypdf import PdfReader
            rdr = PdfReader(path)
            if rdr.is_encrypted and not rdr.decrypt(password or ""):
                raise PasswordRequired(path, wrong=bool(password))
        except PasswordRequired:
            raise
        except Exception:
            pass
        raise


def pdf_is_encrypted(path):
    """True when the PDF needs a user password (owner-only locks are fine)."""
    try:
        from pypdf import PdfReader
        rdr = PdfReader(path)
        if not rdr.is_encrypted:
            return False
        return not rdr.decrypt("")
    except Exception:
        return False


def _words_to_lines(words, tol=3.0):
    """Group pdfplumber words into text lines by their 'top' coordinate."""
    lines = []
    for w in sorted(words, key=lambda w: (round(w["top"], 1), w["x0"])):
        if lines and abs(lines[-1]["top"] - w["top"]) <= tol:
            lines[-1]["words"].append(w)
        else:
            lines.append({"top": w["top"], "bottom": w["bottom"], "words": [w]})
    for ln in lines:
        ln["words"].sort(key=lambda w: w["x0"])
        ln["text"] = " ".join(w["text"] for w in ln["words"])
        ln["bottom"] = max(w["bottom"] for w in ln["words"])
    return lines


def _merge_header_words(line_words, gap=4.0):
    """Join adjacent header words that belong to one label
    ('Value' 'Date' -> 'Value Date'; 'Withdrawal' 'Amt.' -> 'Withdrawal Amt.')."""
    groups = []
    for w in line_words:
        if groups and w["x0"] - groups[-1]["x1"] <= gap:
            g = groups[-1]
            g["text"] += " " + w["text"]
            g["x1"] = w["x1"]
        else:
            groups.append({"text": w["text"], "x0": w["x0"], "x1": w["x1"]})
    return groups


# ---- OCR for scanned pages (Windows' own built-in OCR engine) -----------------
# Scanned statements are pictures without a text layer. Windows 10/11 has an
# OCR engine built in (the one used by the Photos / Snipping Tool apps); the
# small 'winrt-*' pip packages let Python use it. No Tesseract, no Java, no
# admin rights. Each page is rendered at 300 dpi with pypdfium2 (already
# installed with pdfplumber) and the recognised WORDS, with their positions,
# go through exactly the same row/column logic as a normal text PDF.
OCR_PACKAGES = ["winrt-runtime", "winrt-Windows.Media.Ocr", "winrt-Windows.Graphics.Imaging",
                "winrt-Windows.Storage.Streams", "winrt-Windows.Globalization",
                "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections"]
OCR_DPI = 300


def ocr_available():
    """True when Windows OCR can be used (installs the bindings on first use)."""
    if os.name != "nt":
        return False
    if not FROZEN and (importlib.util.find_spec("winrt") is None
                       or importlib.util.find_spec("winrt.windows.media.ocr") is None):
        ok, out = _pip_install(OCR_PACKAGES)
        _refresh_import_paths()
        if not ok:
            log.error("OCR package install failed: %s", out[-2000:])
            return False
    try:
        from winrt.windows.media.ocr import OcrEngine  # noqa: F401
        return True
    except Exception:
        log_exception("import Windows OCR")
        return False


def _ocr_engine():
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    eng = None
    try:
        eng = OcrEngine.try_create_from_language(Language("en-US"))
    except Exception:
        eng = None
    if eng is None:
        eng = OcrEngine.try_create_from_user_profile_languages()
    if eng is None:
        raise FriendlyError("Windows OCR has no English language pack. Add 'English (United States)' in "
                            "Windows Settings > Time & language > Language, then try again.")
    return eng


def _ocr_image(pil, scale, x_offset_px=0):
    """Run Windows OCR on a PIL image -> word dicts in PDF points."""
    import asyncio
    from PIL import Image
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.storage.streams import DataWriter
    rgba = pil.convert("RGBA")
    r, g, b, a = rgba.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()

    async def run():
        eng = _ocr_engine()
        wr = DataWriter()
        wr.write_bytes(bgra)
        bmp = SoftwareBitmap.create_copy_from_buffer(wr.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                     rgba.width, rgba.height, BitmapAlphaMode.PREMULTIPLIED)
        return await eng.recognize_async(bmp)

    result = asyncio.run(run())
    lines = []
    for line in result.lines:
        ws = []
        for w in line.words:
            rc = w.bounding_rect
            ws.append({"text": w.text, "x0": (rc.x + x_offset_px) / scale,
                       "x1": (rc.x + rc.width + x_offset_px) / scale,
                       "top": rc.y / scale, "bottom": (rc.y + rc.height) / scale})
        lines.append(_merge_number_fragments(ws))
    return [w for ln in lines for w in ln]


# OCR often splits '1,13,382.70CR' into '1,' + '13,382.70CR', or reads the
# comma as 't' / 'j' ('1,13t382.70CR'). These helpers repair such tokens.
_OCR_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8"})


def _fix_ocr_number(text):
    t = text.strip()
    core = re.sub(r"(?i)\(?(cr|dr)\)?\.?$", "", t)
    if len(core) < 3 or sum(ch.isdigit() for ch in core) < max(2, len(core) * 0.6):
        return text                     # not a number
    suffix = t[len(core):]
    # dates: '2512-2025' -> '25-12-2025'
    m = re.fullmatch(r"(\d{2})(\d{2})[-/.](\d{4})", core)
    if m and _mk_date(int(m.group(1)), int(m.group(2)), int(m.group(3))):
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    core = core.translate(_OCR_DIGIT_FIX)
    core = re.sub(r"(?<=\d)-(?=\d{2}$)", ".", core) if suffix else core   # '15,457-70CR'
    # a letter or ';' between digits -> thousands comma
    core = re.sub(r"(?<=\d)[A-Za-z;:'`](?=\d{2,3}[,.])", ",", core)
    core = re.sub(r"^['`,.]+(?=\d)", "", core)
    return core + suffix


def _merge_number_fragments(ws):
    out = []
    for w in ws:
        w = dict(w, text=_fix_ocr_number(w["text"]))
        if out:
            p = out[-1]
            gap = w["x0"] - p["x1"]
            h = max(1.0, p["bottom"] - p["top"])
            if (gap < h * 0.9 and re.fullmatch(r"[\d,]*\d,?", p["text"])
                    and re.match(r"^[,\d]", w["text"]) and _AMT_TOKEN.match((p["text"] + w["text"]).replace(",,", ","))):
                p["text"] = (p["text"] + w["text"]).replace(",,", ",")
                p["x1"], p["bottom"] = w["x1"], max(p["bottom"], w["bottom"])
                continue
        out.append(w)
    return out


def ocr_pdf_page(path, page_index, password=None):
    """OCR one PDF page. Returns (page_width_pt, words) where every word is a
    dict like pdfplumber's: text, x0, x1, top, bottom (in PDF points).
    Two passes: the whole page, then the right-hand part again on its own
    (amount / balance columns), because figures inside table boxes are read
    much more reliably without the surrounding text. Figures from the second
    pass replace overlapping figures from the first."""
    import pypdfium2 as pdfium
    from PIL import ImageOps

    doc = pdfium.PdfDocument(path, password=password or None)
    try:
        page = doc[page_index]
        width_pt, _h = page.get_size()
        scale = OCR_DPI / 72.0
        img = ImageOps.autocontrast(ImageOps.grayscale(page.render(scale=scale).to_pil()), cutoff=1)
    finally:
        doc.close()
    words = _ocr_image(img, scale)
    # second pass over the amount columns (right 45 % of the page)
    x_cut = int(img.width * 0.55)
    nums = [w for w in _ocr_image(img.crop((x_cut, 0, img.width, img.height)), scale, x_cut)
            if _AMT_TOKEN.match(w["text"])]

    def overlaps(a, b):
        return min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) > 0 and min(a["bottom"], b["bottom"]) - max(a["top"], b["top"]) > 0

    kept = [w for w in words if not (re.search(r"\d", w["text"]) and any(overlaps(w, n) for n in nums))]
    for n in nums:
        # prefer the longer reading when both passes saw the same figure
        same = [w for w in words if overlaps(w, n) and re.search(r"\d", w["text"])]
        best = max(same + [n], key=lambda w: (bool(_AMT_TOKEN.match(w["text"])), len(w["text"])))
        kept.append(best if best is not n and _AMT_TOKEN.match(best["text"]) else n)
    return width_pt, kept


# ---- line-by-line reader helpers -------------------------------------------------
# A transaction line starts with a date; its right-most figures are the
# amount(s) and the running balance. Narration = everything in between, plus
# wrapped lines below it. Debit or credit is decided from the column the
# figure sits under and confirmed by the movement of the balance.
_AMT_TOKEN = re.compile(r"^\(?[-+]?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{1,2}\)?(?:\(?(?:CR|DR)\)?\.?)?$", re.I)
_SIDE_TOKEN = re.compile(r"^\(?(CR|DR)\)?\.?$", re.I)
_OPENING_RE = re.compile(r"opening\s*balance|brought\s*forward|balance\s*b/?f|^b/?f\b|balance\s+forward", re.I)
_DATE_PREFIXES = [
    re.compile(r"^(\d{1,2}[-/.]\d{1,2}[-/.]\d{4})"),
    re.compile(r"^(\d{1,2}[-/.]\d{1,2}[-/.]\d{2})(?!\d)"),
    re.compile(r"^(\d{4}-\d{2}-\d{2})"),
    re.compile(r"^(\d{1,2}[-/. ]?[A-Za-z]{3,9}[-/. ,']{0,2}\d{4})"),
    re.compile(r"^(\d{1,2}[-/. ]?[A-Za-z]{3,9}[-/. ,']{0,2}\d{2})(?!\d)"),
]


def _date_prefix(text):
    """('30-Sep-24', date) when text starts with a date, else (None, None)."""
    t = text.lstrip()
    for rx in _DATE_PREFIXES:
        m = rx.match(t)
        if m:
            d = parse_date(m.group(1))
            if d and 1990 <= d.year <= 2100:
                return m.group(1), d
    return None, None


def _amount_value(tok):
    v, side = parse_amount(tok)
    return v, side


class PdfConverter:
    """Turns a statement PDF into a grid (rows of cells) — i.e. converts the
    PDF to an Excel-like table FIRST, then the normal parser reads it.

    Three independent readers build that table, and the one that reads the
    MOST transactions with the FEWEST running-balance breaks wins:
      1. 'table extraction'      pdfplumber's ruled-table finder
      2. 'column positions'      words placed under the header labels
      3. 'line by line'          every line starting with a date is a
                                 transaction (most robust; catches rows the
                                 other two miss, e.g. dates glued to text)
    Scanned pages are read with Windows OCR first and then go through 2 + 3.
    """

    def __init__(self, path, password=None, progress=None):
        self.path = path
        self.password = password
        self.progress = progress or (lambda frac, msg: None)
        self.page_count = 0
        self.method = ""
        self.warnings = []
        self.ocr_pages = 0
        self.expected_rows = None       # dated lines with figures (line reader)
        self.report = []                # (method, rows, balance breaks) per reader
        self.seg_accounts = {}          # statement label -> account number printed on it
        self.seg_details = {}           # statement label -> text lines above its table (name, address…)

    # ---- public ------------------------------------------------------------
    def to_grid(self):
        """The main (first) account's table. See to_grids() for all parts."""
        return self.to_grids()[0]["grid"]

    def to_grids(self):
        """Convert the whole PDF. One PDF may hold SEVERAL statements (e.g. a
        Kotak download with the savings account, a second account and the
        fixed-deposit statements one after another). Each one is returned as
        its own part: [{'label', 'grid', 'method', 'report', 'expected',
        'pages'}], main account first. Parts without transactions are dropped."""
        pdf = open_pdf(self.path, self.password)
        try:
            self.page_count = n = len(pdf.pages)
            pages = []                  # [(page_width, words)]
            scanned = []
            for i, page in enumerate(pdf.pages):
                self.progress(0.03 + 0.3 * i / max(1, n), f"Reading text on page {i + 1} of {n}")
                try:
                    words = page.extract_words(keep_blank_chars=False, use_text_flow=False,
                                               x_tolerance=1.5, y_tolerance=2)
                except Exception:
                    log_exception(f"extract_words page {i + 1}")
                    words = []
                if len(page.chars) < 25 and (page.images or not words):
                    scanned.append(i)
                pages.append((page.width, words))
            if scanned:
                pages = self._ocr_pages(pages, scanned)
            segments = self._segment(pages)
            parts = []
            for si, (seg_label, idxs) in enumerate(segments):
                base = 0.45 + 0.5 * si / max(1, len(segments))
                cands = []
                if not any(i in scanned for i in idxs):
                    self.progress(base, "Reading ruled tables…")
                    cands.append(("table extraction", self._grid_from_tables(pdf, idxs)))
                sub = [pages[i] for i in idxs]
                self.progress(base + 0.1 / len(segments), "Rebuilding rows from word positions…")
                cands.append(("column positions", self._grid_from_words(sub)))
                self.progress(base + 0.2 / len(segments), "Reading line by line…")
                cands.append(("line by line", self._grid_from_lines(sub)))
                expected = self.expected_rows
                self._opening_text = None
                cands.append(("row bands", self._grid_from_bands(sub)))
                if self.ocr_pages:
                    # fill figures OCR missed, from the running balance
                    self.ocr_fixed = 0
                    # (each statement inside the grid separately, so a
                    # balance is never carried across two accounts)
                    fixed_by = {}
                    repaired = []
                    for n, g in cands:
                        self.ocr_fixed = 0
                        repaired.append((n, [row for k, piece in enumerate(self._split_on_date_reset(g))
                                             for row in self._repair_ocr_grid(piece, use_opening=(k == 0))]))
                        fixed_by[n] = self.ocr_fixed
                    cands = repaired
                picked = self._choose(cands)
                if picked is None:
                    continue
                name, grid, rows, report = picked
                if self.ocr_pages:
                    self.ocr_fixed = fixed_by.get(name, 0)
                # Scanned pages: account numbers can't be read reliably, so a
                # second statement is recognised by its dates starting over.
                pieces = self._split_on_date_reset(grid) if self.ocr_pages else [grid]
                for pn, g in enumerate(pieces):
                    try:
                        prow = len(parse_grid(g, name, preamble_rows=False).rows)
                    except FriendlyError:
                        continue
                    lab = seg_label if pn == 0 else (f"{seg_label} part {pn + 1}" if seg_label else f"Part {len(parts) + 1}")
                    parts.append({"label": lab, "grid": g, "rows": prow, "report": report,
                                  "acct": self.seg_accounts.get(seg_label) if pn == 0 else None,
                                  "details": self.seg_details.get(seg_label, []),
                                  "method": name + (" + OCR" if self.ocr_pages else ""),
                                  "expected": expected if len(pieces) == 1 else None,
                                  "pages": f"{idxs[0] + 1}-{idxs[-1] + 1}"})
                if self.ocr_pages and getattr(self, "ocr_fixed", 0):
                    self.warnings.append(
                        f"OCR could not read some figures cleanly; {self.ocr_fixed} amount/balance value(s) were "
                        f"worked out from the running balance (pages {idxs[0] + 1}-{idxs[-1] + 1}) — please tick "
                        "them against the PDF.")
        finally:
            pdf.close()
        if not parts:
            raise FriendlyError(
                f"No transactions could be read from '{os.path.basename(self.path)}'.\n"
                "The layout may be unusual; try the bank's Excel/CSV download instead.")
        main = parts[0]
        self.method, self.report = main["method"], main["report"]
        for p in parts:
            if p["expected"] and p["rows"] < p["expected"]:
                p.setdefault("warnings", []).append(
                    f"{p['expected']} dated lines with amounts were found in the PDF (pages {p['pages']}) but "
                    f"{p['rows']} transactions were read — please compare with the PDF (the balance check "
                    "highlights any gap).")
        self.warnings.extend(main.get("warnings", []))
        if len(parts) > 1:
            self.warnings.append(
                f"This PDF holds {len(parts)} separate statements (accounts / deposits); each one is shown "
                "as its own account: " + ", ".join(f"{p['label'] or 'main'} (pages {p['pages']})" for p in parts) + ".")
        self.parts = parts
        return parts

    @staticmethod
    def _split_on_date_reset(grid):
        """A second statement printed after the first (another account, or a
        scanned set with no readable account number) shows up as the dates
        starting over (e.g. ... 30-03-2026, then 25-06-2025 ...). Split the
        table there; each piece keeps the header row. Small steps back (same
        week, bank posting order) are not splits."""
        hdr = find_header_row(grid) if grid else None
        if hdr is None:
            return [grid] if grid else []
        cmap = map_columns(grid[hdr])
        dc = cmap.get("date")
        if dc is None:
            return [grid]
        dated = [(i, parse_date(r[dc])) for i, r in enumerate(grid) if i > hdr and dc < len(r)]
        dated = [(i, d) for i, d in dated if d]
        if len(dated) < 4:
            return [grid]
        ups = sum(1 for (_, a), (_, b) in zip(dated, dated[1:]) if b > a)
        downs = sum(1 for (_, a), (_, b) in zip(dated, dated[1:]) if b < a)
        sign = 1 if ups >= downs else -1           # newest-first statements run backwards
        cuts = []
        extreme = dated[0][1]
        for i, d in dated[1:]:
            if sign * (extreme - d).days > 45:     # went back > 45 days against the flow
                cuts.append(i)
                extreme = d
            elif sign * (d - extreme).days > 0:
                extreme = d
        # A piece with fewer than 3 transactions (e.g. one fixed deposit's
        # opening entry) is not worth its own sheet: keep it with the one before.
        idx = [i for i, _ in dated]
        bounds_ = [idx[0]] + cuts + [len(grid)]
        keep = []
        for k in range(1, len(bounds_) - 1):
            lo, hi = bounds_[k], bounds_[k + 1]
            lo_prev = keep[-1] if keep else bounds_[0]
            if sum(1 for i in idx if lo <= i < hi) >= 3 and sum(1 for i in idx if lo_prev <= i < lo) >= 3:
                keep.append(lo)
        cuts = keep
        if not cuts:
            return [grid]
        pieces, start = [], hdr + 1
        for c in cuts + [len(grid)]:
            body = grid[start:c]
            if any(dc < len(r) and parse_date(r[dc]) for r in body):
                pieces.append([grid[hdr]] + body)
            start = c
        return pieces

    # ---- split a PDF that contains more than one statement -------------------
    _ACCT_RE = re.compile(r"(?:account|a/c|acct)\.?\s*(?:no|number|num|#)\.?\s*[:\-]?\s*([0-9Xx*]{6,20})", re.I)

    def _segment(self, pages):
        """Group pages into statements. A new statement starts on a page that
        (a) shows a different account number ABOVE its transaction header, or
        (b) has a transaction header with a different set of columns.
        Account numbers inside narrations are ignored (only lines above the
        header / at the top of the page count)."""
        segs = []                       # [{'acct', 'sig', 'pages'}]
        for i, (pw, words) in enumerate(pages):
            lines = _words_to_lines(words, 4.0 if self.ocr_pages else 3.0)
            acct, sig, hdr_at = None, None, None
            for li, ln in enumerate(lines):
                cells = [g["text"] for g in _merge_header_words(ln["words"])]
                if header_row_score(cells) >= 3:
                    fields = map_columns(cells)
                    if fields.get("date") is None or all(fields.get(k) is None for k in ("debit", "credit", "amount")):
                        continue        # e.g. a 'Statement Summary' footer, not a transaction header
                    sig = tuple(sorted(k for k, v in fields.items() if v is not None))
                    hdr_at = li
                    break
            top_lines = lines[:hdr_at] if hdr_at is not None else lines[:max(6, len(lines) // 3)]
            details = [ln["text"].strip() for ln in top_lines
                       if ln["text"].strip() and _date_prefix(ln["text"])[1] is None][:30]
            for ln in top_lines:
                if _date_prefix(ln["text"])[1] is not None:
                    continue
                m = self._ACCT_RE.search(ln["text"].replace(" :", ":"))
                if m:
                    acct = m.group(1)
                    break
            cur = segs[-1] if segs else None
            new = cur is None
            if cur is not None:
                if acct and cur["acct"] and acct != cur["acct"]:
                    new = True
                elif sig and cur["sig"] and sig != cur["sig"]:
                    new = True
            if new:
                segs.append({"acct": acct, "sig": sig, "pages": [i], "details": details})
            else:
                cur["pages"].append(i)
                cur["acct"] = cur["acct"] or acct
                cur["sig"] = cur["sig"] or sig
        out = []
        for k, s in enumerate(segs):
            if k == 0:
                label = ""
            elif s["acct"] and s["acct"] != segs[0]["acct"] and not any(t["acct"] == s["acct"] for t in segs[1:k]):
                label = f"A/c {s['acct'][-4:]}"
            else:
                label = f"Part {k + 1}"
            out.append((label, s["pages"]))
            self.seg_accounts[label] = s["acct"]
            self.seg_details[label] = s.get("details") or []
        return out

    # ---- OCR --------------------------------------------------------------
    def _ocr_pages(self, pages, scanned):
        name = os.path.basename(self.path)
        if not ocr_available():
            raise ScannedPdfError(
                f"'{name}' is a SCANNED PDF (pictures, no text), and the OCR component could not be "
                "set up on this computer (needs Windows 10/11 and internet for the first-time install).\n\n"
                "Ask for the e-statement / Excel download, or OCR it first (e.g. Adobe Acrobat 'Recognize Text').")
        pages = list(pages)
        for k, i in enumerate(scanned):
            self.progress(0.05 + 0.4 * k / len(scanned), f"OCR (reading scanned image) page {i + 1} of {len(pages)}…")
            try:
                pages[i] = ocr_pdf_page(self.path, i, self.password)
            except FriendlyError:
                raise
            except Exception:
                log_exception(f"OCR page {i + 1}")
                raise FriendlyError(f"OCR failed on page {i + 1} of '{name}'. Details are in the log file.")
        self.ocr_pages = len(scanned)
        self.warnings.append(f"{len(scanned)} scanned page(s) were read with OCR — please check the "
                             "highlighted balance-check rows and amounts carefully.")
        return pages

    # ---- choose the best reader -----------------------------------------------
    def _choose(self, candidates):
        """Returns (reader name, grid, rows, report) of the reader that read
        the most transactions with the fewest balance breaks, or None."""
        best, best_key, report = None, None, []
        order = {"table extraction": 3, "column positions": 2, "row bands": 1, "line by line": 0}
        for name, grid in candidates:
            try:
                st = parse_grid(grid, name, preamble_rows=False)
                run_balance_check(st)
                rows = len(st.rows)
                breaks = sum(1 for r in st.rows if r["bal_ok"] is False)
                # narrations whose words ran together ('NEFTNREREMSUNITADESAI')
                # cannot be categorised — prefer a reader that kept the spaces
                glued = sum(1 for r in st.rows if re.search(r"[A-Za-z]{18,}", r["narration"]))
                # rows that lost their balance (columns shifted) can't be checked
                nobal = sum(1 for r in st.rows if r["balance"] is None) if st.has_balance else 0
            except Exception:
                rows, breaks, glued, nobal = 0, 0, 0, 0
            report.append((name, rows, breaks))
            key = (rows - 3 * breaks - nobal, -glued, -breaks, order.get(name, 0))
            if rows and (best_key is None or key > best_key):
                best, best_key = (name, grid, rows), key
        log.info("PDF %s readers: %s", os.path.basename(self.path), report)
        if best is None:
            return None
        return best + (report,)

    # ---- quality score (kept for the PDF-to-Excel tab) -------------------------
    @staticmethod
    def _grid_quality(grid):
        if not grid:
            return 0.0
        hdr = find_header_row(grid)
        if hdr is None:
            return 0.0
        cmap = map_columns(grid[hdr])
        if cmap.get("date") is None or (cmap.get("debit") is None and cmap.get("credit") is None
                                         and cmap.get("amount") is None):
            return 0.0
        rows = grid[hdr + 1:]
        dated = [r for r in rows if cmap["date"] < len(r) and parse_date(r[cmap["date"]])]
        if not dated:
            return 0.0
        amt_cols = [cmap.get(k) for k in ("debit", "credit", "amount") if cmap.get(k) is not None]
        good = sum(1 for r in dated if any(c < len(r) and looks_like_amount(r[c]) for c in amt_cols))
        nar = cmap.get("narration")
        nar_ok = sum(1 for r in dated if nar is not None and nar < len(r) and clean_text(r[nar])) / len(dated)
        return (good / len(dated)) * 0.8 + 0.2 * nar_ok

    # ---- 1) pdfplumber tables ---------------------------------------------
    def _grid_from_tables(self, pdf, page_idxs=None):
        grid = []
        for i, page in enumerate(pdf.pages):
            if page_idxs is not None and i not in page_idxs:
                continue
            try:
                # tighter text tolerance keeps the spaces between words that
                # some banks (Kotak) print very close together
                tables = page.extract_tables({"text_x_tolerance": 1.5, "text_y_tolerance": 2})
            except Exception:
                log_exception(f"extract_tables page {i + 1}")
                tables = []
            for t in tables:
                rows = [[clean_text(c) for c in row] for row in t]
                # Drop columns that are empty in the whole table: pdfplumber
                # sometimes adds a blank spacer column on one page but not on
                # the next, which would shift every amount one column left.
                width = max((len(r) for r in rows), default=0)
                keep = [j for j in range(width) if any(j < len(r) and r[j] for r in rows)]
                for r in rows:
                    cells = [r[j] if j < len(r) else "" for j in keep]
                    if any(cells):
                        grid.append(cells)
        return grid

    # ---- 2) word positions under the header labels ---------------------------
    def _grid_from_words(self, pages):
        grid = []
        columns = None
        header_cells = None
        tol = 4.0 if self.ocr_pages else 3.0
        for page_width, words in pages:
            lines = _words_to_lines(words, tol)
            start = 0
            for li, ln in enumerate(lines):
                cells = [g["text"] for g in _merge_header_words(ln["words"])]
                if header_row_score(cells) >= 3:
                    groups = _merge_header_words(ln["words"])
                    if li + 1 < len(lines):
                        nxt = lines[li + 1]
                        if (nxt["top"] - ln["bottom"] < 8 and not parse_date(nxt["words"][0]["text"])
                                and not any(looks_like_amount(w["text"]) for w in nxt["words"])):
                            for g2 in _merge_header_words(nxt["words"]):
                                best = min(groups, key=lambda g: abs((g["x0"] + g["x1"]) / 2 - (g2["x0"] + g2["x1"]) / 2))
                                if abs((best["x0"] + best["x1"]) / 2 - (g2["x0"] + g2["x1"]) / 2) < 40:
                                    best["text"] += " " + g2["text"]
                                    best["x0"], best["x1"] = min(best["x0"], g2["x0"]), max(best["x1"], g2["x1"])
                            start = li + 2
                        else:
                            start = li + 1
                    else:
                        start = li + 1
                    if columns is None:
                        columns = groups
                        header_cells = [g["text"] for g in groups]
                        grid.append(header_cells)
                    break
            if columns is None:
                continue
            hdr_map = map_columns(header_cells)
            numeric_cols = {hdr_map.get(k) for k in ("debit", "credit", "balance", "amount")} - {None}
            bounds = self._column_bounds(columns, page_width, numeric_cols)
            for ln in lines[start:]:
                if JUNK_LINE_RE.search(ln["text"]):
                    continue
                cells = [""] * len(columns)
                for w in ln["words"]:
                    ci = self._assign(w, bounds, columns, numeric_cols)
                    cells[ci] = (cells[ci] + " " + w["text"]).strip()
                if header_row_score(cells) >= 3:
                    continue
                grid.append(cells)
        return grid

    @staticmethod
    def _column_bounds(columns, page_width, numeric_cols=()):
        """Text columns are left-aligned (boundary = their header's left edge);
        in front of a right-aligned amount column the half-way point is used."""
        cuts = []
        for i in range(1, len(columns)):
            prev, c = columns[i - 1], columns[i]
            if i in numeric_cols:
                cuts.append((prev["x1"] + c["x0"]) / 2)
            else:
                cuts.append(max(prev["x1"], c["x0"] - 2))
        bounds = []
        for i in range(len(columns)):
            left = 0 if i == 0 else cuts[i - 1]
            right = page_width if i == len(columns) - 1 else cuts[i]
            bounds.append((left, right))
        return bounds

    @staticmethod
    def _assign(word, bounds, columns, numeric_cols):
        xc = (word["x0"] + word["x1"]) / 2
        if looks_like_amount(word["text"]) and numeric_cols:
            best = min(numeric_cols, key=lambda ci: abs(columns[ci]["x1"] - word["x1"]))
            if abs(columns[best]["x1"] - word["x1"]) < 45:
                return best
        for ci, (l, r) in enumerate(bounds):
            if l <= xc < r:
                return ci
        return len(bounds) - 1

    # ---- 4) row bands (best for scanned / boxed tables) ------------------------
    def _find_header_block(self, lines):
        """Header labels may sit on 2-3 lines ('Post Date' / 'Value Date',
        'Cheque' / 'No/Reference'). Look at windows of lines within ~22 pt and
        merge labels whose x-ranges overlap. Returns (columns, index after
        the header block) or (None, None)."""
        for li in range(len(lines)):
            block = [ln for ln in lines[li:li + 5] if ln["top"] - lines[li]["top"] < 22]
            groups = []
            for ln in block:
                groups.extend(_merge_header_words(ln["words"]))
            if len(groups) < 3:
                continue
            groups.sort(key=lambda g: g["x0"])
            cols = []
            for g in groups:
                hit = next((c for c in cols if min(c["x1"], g["x1"]) - max(c["x0"], g["x0"]) > -1), None)
                if hit:
                    hit["text"] += " " + g["text"]
                    hit["x0"], hit["x1"] = min(hit["x0"], g["x0"]), max(hit["x1"], g["x1"])
                else:
                    cols.append(dict(g))
            cols.sort(key=lambda c: c["x0"])
            cells = [c["text"] for c in cols]
            if header_row_score(cells) >= 3:
                cmap = map_columns(cells)
                if cmap.get("date") is not None and any(cmap.get(k) is not None for k in ("debit", "credit", "amount")):
                    return cols, li + len(block)
        return None, None

    def _grid_from_bands(self, pages):
        """Every date at the LEFT of the table (the transaction-date column)
        starts a band that runs down to the next such date; ALL words inside
        the band belong to that transaction, wherever their line breaks fall
        (scanned / boxed tables often print date, narration lines, amount and
        balance at slightly different heights). Figures go under the nearest
        amount column of the header (by right edge); every other word is
        narration. Output columns are fixed:
        Date | Narration | Chq/Ref No | Withdrawal | Deposit | Balance."""
        grid = [["Date", "Narration", "Chq/Ref No", "Withdrawal", "Deposit", "Balance"]]
        opening = None
        tol = 4.0 if self.ocr_pages else 3.0
        num_x = None                    # {'debit': x1, 'credit': x1, 'balance': x1, 'amount': x1, 'ref': (x0,x1)}
        for page_width, words in pages:
            lines = _words_to_lines(words, tol)
            cols, start = self._find_header_block(lines)
            if cols is not None:
                cmap = map_columns([c["text"] for c in cols])
                found = {k: cols[cmap[k]]["x1"] for k in ("debit", "credit", "balance", "amount")
                         if cmap.get(k) is not None}
                if cmap.get("ref") is not None:
                    found["ref"] = (cols[cmap["ref"]]["x0"], cols[cmap["ref"]]["x1"])
                # a misread header on a later page must not replace a good one
                if num_x is None or len([k for k in found if k != "ref"]) >= len([k for k in num_x if k != "ref"]):
                    num_x = found
            else:
                start = 0
            if num_x is None:
                continue
            body_all = lines[start:]
            body = [ln for ln in body_all if not JUNK_LINE_RE.search(ln["text"])]
            # anchors: date words at the left edge of the table
            date_words = [w for ln in body for w in ln["words"][:3] if _date_prefix(w["text"])[1] is not None]
            if not date_words:
                continue
            left = min(w["x0"] for w in date_words)
            anchors = sorted({round(w["top"], 1) for w in date_words if w["x0"] <= left + 20})
            merged = []
            for a in anchors:               # one anchor per row
                if not merged or a - merged[-1] > 4:
                    merged.append(a)
            anchors = merged
            if len(grid) == 1 and opening is None:
                for ln in body_all:
                    if ln["top"] < anchors[0] - 2 and _OPENING_RE.search(ln["text"]):
                        figs = [w for ln2 in body_all if abs(ln2["top"] - ln["top"]) < 12 for w in ln2["words"]
                                if _AMT_TOKEN.match(w["text"])]
                        if figs:
                            opening = figs[-1]["text"]
            heights = sorted(b - a for a, b in zip(anchors, anchors[1:]))
            last_h = heights[len(heights) // 2] * 1.6 if heights else 50
            page_words = [w for ln in body for w in ln["words"]]
            amt_keys = [k for k in ("debit", "credit", "balance", "amount") if k in num_x]
            for k, top in enumerate(anchors):
                end = anchors[k + 1] - 3 if k + 1 < len(anchors) else top + max(last_h, 30)
                band = sorted((w for w in page_words if top - 3 <= w["top"] < end),
                              key=lambda w: (round(w["top"] / 4), w["x0"]))
                date_txt, figs, ref, narr = "", {}, [], []
                for w in band:
                    t = w["text"]
                    if not date_txt and w["x0"] <= left + 20 and _date_prefix(t)[1] is not None:
                        date_txt = t
                        continue
                    if _AMT_TOKEN.match(t) and amt_keys:
                        key = min(amt_keys, key=lambda c: abs(num_x[c] - w["x1"]))
                        if abs(num_x[key] - w["x1"]) < 60:
                            figs.setdefault(key, t)
                            continue
                    if _date_prefix(t)[1] is not None and w["x0"] < left + 120 and not narr:
                        continue                # value date
                    if "ref" in num_x and num_x["ref"][0] - 15 <= (w["x0"] + w["x1"]) / 2 <= num_x["ref"][1] + 15 \
                            and re.fullmatch(r"[A-Za-z0-9/\-]{4,}", t) and re.search(r"\d", t):
                        ref.append(t)
                        continue
                    narr.append(t)
                if not date_txt:
                    continue
                debit = figs.get("debit", "")
                credit = figs.get("credit", "")
                if "amount" in figs and not (debit or credit):
                    v, side = parse_amount(figs["amount"])
                    debit, credit = (figs["amount"], "") if side != "C" else ("", figs["amount"])
                grid.append([date_txt, " ".join(narr), " ".join(ref), debit, credit, figs.get("balance", "")])
        self._opening_text = opening
        return grid if len(grid) > 1 else []

    def _repair_ocr_grid(self, grid, use_opening=True):
        """OCR can miss or garble one figure of a row. When the running balance
        before and after a row are known, the missing / garbled figure is
        worked out from them (and the reverse: a missing balance from the
        previous balance and the amount). Every value filled in this way is
        counted in a warning so staff can tick it against the PDF."""
        hdr = find_header_row(grid)
        if hdr is None:
            return grid
        cmap = map_columns(grid[hdr])
        dc, cc, bc = cmap.get("debit"), cmap.get("credit"), cmap.get("balance")
        if bc is None or (dc is None and cc is None):
            return grid
        if dc is None or cc is None or cmap.get("date") is None:
            return grid
        rows =[r for r in grid[hdr + 1:] if cmap["date"] < len(r) and parse_date(r[cmap["date"]])]

        def num(r, c):
            if c is None or c >= len(r):
                return None
            v, side = parse_amount(r[c])
            if v is None:
                return None
            return -abs(v) if side == "D" and c == bc else v

        prev = None
        op = getattr(self, "_opening_text", None) if use_opening else None
        if op:
            v, side = parse_amount(op)
            prev = -abs(v) if (v is not None and side == "D") else v
        fixed = 0
        for i, r in enumerate(rows):
            d, c, b = num(r, dc), num(r, cc), num(r, bc)
            d = abs(d) if d else None
            c = abs(c) if c else None
            nxt = None
            if prev is not None and b is not None and (d or c):
                if abs(prev + (c or 0) - (d or 0) - b) < 0.015:
                    prev = b
                    continue
            # amount missing / unreadable, both balances known
            if prev is not None and b is not None and not (d or c):
                diff = round(b - prev, 2)
                if diff:
                    r[cc if diff > 0 else dc] = f"{abs(diff):.2f}"
                    fixed += 1
                prev = b
                continue
            # balance missing or garbled: recompute from the amount
            if prev is not None and (d or c) and not (d and c):
                calc = round(prev + (c or 0) - (d or 0), 2)
                # garbled balance: OCR kept only the last digits ('840.70')
                tail = re.sub(r"[^\d.]", "", str(r[bc] or "")) if bc < len(r) else ""
                if b is None or (tail and f"{abs(calc):.2f}".endswith(tail)) or not tail:
                    r[bc] = f"{calc:.2f}"
                    fixed += 1
                    prev = calc
                    continue
                # amount garbled but balance fine: trust the balance movement,
                # but only when the OCR figure looks like a misreading of it
                # (most digits the same) — never invent an unrelated amount.
                diff = round(b - prev, 2)
                import difflib
                same = difflib.SequenceMatcher(None, f"{abs(diff):.2f}", f"{(c or d):.2f}").ratio()
                if diff and abs(abs(diff) - (c or d)) > 0.015 and same >= 0.7:
                    r[dc], r[cc] = ("", f"{diff:.2f}") if diff > 0 else (f"{-diff:.2f}", "")
                    fixed += 1
            prev = b if b is not None else prev
        if fixed:
            self.ocr_fixed = getattr(self, "ocr_fixed", 0) + fixed
        return grid

    # ---- 3) line by line ------------------------------------------------------------
    def _grid_from_lines(self, pages):
        tol = 4.0 if self.ocr_pages else 3.0
        cols = {}                       # 'debit'/'credit'/'balance'/'amount' -> right edge x
        txns = []
        cur = None
        opening = None
        dated_with_figures = 0
        for page_width, words in pages:
            for ln in _words_to_lines(words, tol):
                ws = ln["words"]
                text = ln["text"].strip()
                if not text:
                    continue
                groups = _merge_header_words(ws)
                if header_row_score([g["text"] for g in groups]) >= 3:
                    for g in groups:
                        f = _header_field(g["text"])
                        if f in ("debit", "credit", "balance", "amount"):
                            cols[f] = g["x1"]
                    cur = None
                    continue
                # trailing figures (amount / balance), right to left
                figs, k = [], len(ws) - 1
                while k >= 0:
                    t = ws[k]["text"]
                    if _SIDE_TOKEN.match(t) and k > 0 and _AMT_TOKEN.match(ws[k - 1]["text"]):
                        v, _ = _amount_value(ws[k - 1]["text"] + t.strip("()"))
                        figs.insert(0, {"v": v, "side": "C" if t.upper().strip("().") == "CR" else "D",
                                        "x1": ws[k]["x1"]})
                        k -= 2
                        continue
                    if _AMT_TOKEN.match(t):
                        v, side = _amount_value(t)
                        figs.insert(0, {"v": v, "side": side, "x1": ws[k]["x1"]})
                        k -= 1
                        continue
                    if t in ("-", "--", "—"):          # empty amount column placeholder
                        k -= 1
                        continue
                    break
                body_words = ws[:k + 1]
                body = " ".join(w["text"] for w in body_words)
                dtxt, d = _date_prefix(body)
                if d is not None:
                    rest = body.lstrip()[len(dtxt):].strip()
                    vtxt, vd = _date_prefix(rest)      # value date right after txn date
                    if vd is not None:
                        rest = rest[len(vtxt):].strip()
                    if _OPENING_RE.search(rest):
                        if figs:
                            opening = self._signed(figs[-1])
                        cur = None
                        continue
                    if figs:
                        dated_with_figures += 1
                    nar_x0 = None
                    for w in body_words:
                        if w["text"] and not _date_prefix(w["text"])[1] and w["text"] not in (dtxt, vtxt):
                            nar_x0 = w["x0"]
                            break
                    cur = {"date": d, "narr": rest, "figs": figs, "nar_x0": nar_x0, "cont": 0}
                    txns.append(cur)
                    continue
                if JUNK_LINE_RE.search(text):
                    if _OPENING_RE.search(text) and figs and not txns:
                        opening = self._signed(figs[-1])
                    continue
                if cur is None:
                    continue
                if figs and not body.strip():
                    # figures on the line below the date line (amounts wrapped)
                    if not cur["figs"]:
                        cur["figs"] = figs
                        dated_with_figures += 1
                    continue
                if figs:
                    if not cur["figs"]:
                        cur["figs"] = figs
                        dated_with_figures += 1
                        cur["narr"] = (cur["narr"] + " " + body).strip()
                    continue
                # wrapped narration line: must start near the narration column
                x0 = ws[0]["x0"]
                if cur["cont"] < 4 and (cur["nar_x0"] is None or abs(x0 - cur["nar_x0"]) < 60) and len(ws) <= 14:
                    sep = "" if cur["narr"].endswith(("-", "/")) else " "
                    cur["narr"] = (cur["narr"] + sep + body).strip()
                    cur["cont"] += 1
        self.expected_rows = dated_with_figures or None
        return self._lines_to_grid(txns, cols, opening)

    @staticmethod
    def _signed(fig):
        v = fig["v"]
        return -abs(v) if (fig.get("side") == "D" and v is not None) else v

    def _lines_to_grid(self, txns, cols, opening):
        grid = [["Date", "Narration", "Withdrawal", "Deposit", "Balance"]]
        prev_bal = opening
        for t in txns:
            figs = [f for f in t["figs"] if f["v"] is not None]
            if not figs:
                continue
            debit = credit = 0.0
            bal = None
            # place each figure under the nearest amount column header
            placed = {}
            if cols and len(figs) >= 1:
                for f in figs:
                    name = min(cols, key=lambda c: abs(cols[c] - f["x1"]))
                    if abs(cols[name] - f["x1"]) < 70 and name not in placed:
                        placed[name] = f
            if "balance" in placed:
                bal = self._signed(placed["balance"])
            elif len(figs) >= 2:
                bal = self._signed(figs[-1])
            amt_figs = [f for f in figs if not (bal is not None and f is (placed.get("balance") or figs[-1]))]
            if "debit" in placed or "credit" in placed:
                debit = abs(placed["debit"]["v"]) if "debit" in placed else 0.0
                credit = abs(placed["credit"]["v"]) if "credit" in placed else 0.0
            elif "amount" in placed or amt_figs:
                nonzero = [f for f in amt_figs if abs(f["v"]) > 0.0001]
                if "amount" not in placed and len(nonzero) >= 2:
                    # 'withdrawal deposit balance' with no usable header
                    debit, credit = abs(nonzero[-2]["v"]), abs(nonzero[-1]["v"])
                    nonzero = []
                f = placed.get("amount") or (nonzero[-1] if nonzero else None)
                if f is not None:
                    a = abs(f["v"])
                    if f.get("side") == "C":
                        credit = a
                    elif f.get("side") == "D":
                        debit = a
                    else:
                        debit = a                # decided below from the balance
            # The balance movement is the final judge of debit vs credit.
            amt = debit or credit
            if amt and prev_bal is not None and bal is not None and not (debit and credit):
                up = abs(prev_bal + amt - bal) < 0.015
                down = abs(prev_bal - amt - bal) < 0.015
                if up and not down:
                    debit, credit = 0.0, amt
                elif down and not up:
                    debit, credit = amt, 0.0
            if not (debit or credit):
                continue
            narr = re.sub(r"\s*[-_=*]{5,}\s*", " ", t["narr"]).strip()     # ruled separator lines
            grid.append([t["date"], narr, debit or "", credit or "", bal if bal is not None else ""])
            if bal is not None:
                prev_bal = bal
        return grid


def pdf_page_count(path, password=None):
    try:
        pdf = open_pdf(path, password)
        n = len(pdf.pages)
        pdf.close()
        return n
    except PasswordRequired:
        return None
    except Exception:
        return None


# =============================================================================
# §5  STATEMENT PARSER  (Step 1: header row, column map, transaction rows)
# =============================================================================
# Header keywords per field. Order inside each list matters (best first).
HEADER_KEYWORDS = {
    "date": ["txn date", "tran date", "transaction date", "trans date", "posting date", "post date",
             "date", "value date", "value dt", "txn dt", "dt"],
    "narration": ["narration", "particulars", "description", "transaction details", "details",
                  "transaction remarks", "remarks", "transaction description", "transaction particulars"],
    "drcr": ["dr/cr", "cr/dr", "dr / cr", "cr / dr", "d/c", "c/d", "dr cr", "type", "txn type",
             "transaction type", "debit/credit", "credit/debit", "indicator"],
    "debit": ["withdrawal amt", "withdrawal amount", "withdrawals", "withdrawal", "debit amount",
              "debit amt", "debits", "debit", "dr amount", "dr amt", "dr", "paid out", "money out"],
    "credit": ["deposit amt", "deposit amount", "deposits", "deposit", "credit amount", "credit amt",
               "credits", "credit", "cr amount", "cr amt", "cr", "paid in", "money in"],
    "balance": ["closing balance", "running balance", "available balance", "balance", "bal"],
    "amount": ["transaction amount", "txn amount", "amount (inr)", "amount(inr)", "amount", "amt"],
    "ref": ["chq/ref no", "chq./ref.no", "cheque no", "chq no", "ref no", "reference", "ref", "chq", "cheque",
            "utr", "instrument"],
}


def _norm_header(text):
    t = clean_text(text).lower()
    t = re.sub(r"[\.\(\)\[\]:#_]", " ", t)
    t = re.sub(r"(?<![a-z])(inr|rs|in rs)(?![a-z])|₹", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _header_field(cell):
    """Which field does a header cell describe? Returns field name or None."""
    t = _norm_header(cell)
    if not t or len(t) > 40:
        return None
    t2 = t.replace(" / ", "/").replace("/ ", "/").replace(" /", "/")
    for kw in HEADER_KEYWORDS["drcr"]:
        if t2 == kw or (("/" in kw) and kw in t2 and "amount" not in t2):
            return "drcr"
    if "value" in t and re.search(r"date|(?<![a-z])dt(?![a-z])", t):
        return "value_date"
    for field in ("date", "narration", "debit", "credit", "balance", "amount", "ref"):
        for kw in HEADER_KEYWORDS[field]:
            if len(kw) <= 3:
                if re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", t):
                    return field
            elif kw in t:
                return field
    return None


def header_row_score(cells):
    fields = {_header_field(c) for c in cells if clean_text(c)}
    fields.discard(None)
    score = 0
    if fields & {"date", "value_date"}:
        score += 1
    if "narration" in fields:
        score += 1
    if fields & {"debit", "credit", "amount"}:
        score += 1
    if "balance" in fields:
        score += 1
    if {"debit", "credit"} <= fields:
        score += 1
    return score


def find_header_row(grid, max_scan=80):
    """Step 1A: first row (within the top of the sheet) that looks like a
    transaction header. Returns index or None."""
    best, best_score = None, 2
    for i, row in enumerate(grid[:max_scan]):
        s = header_row_score(row)
        if s > best_score:
            best, best_score = i, s
            if s >= 4:
                break
    return best


def map_columns(header_cells):
    """Step 1B: map fields -> column index for one header row."""
    cmap = {}
    for idx, cell in enumerate(header_cells):
        f = _header_field(cell)
        if f is None:
            continue
        if f == "value_date":
            cmap.setdefault("value_date", idx)
            continue
        if f not in cmap:
            cmap[f] = idx
    if "date" not in cmap and "value_date" in cmap:
        cmap["date"] = cmap["value_date"]
    # Single "Amount" column with debit/credit inferred from a Dr/Cr column.
    if "amount" in cmap and ("debit" in cmap or "credit" in cmap) and not ("debit" in cmap and "credit" in cmap):
        # e.g. "Amount" + a lone "Cr" indicator column mis-read as credit
        lone = cmap.pop("debit", None) if "debit" in cmap else cmap.pop("credit", None)
        cmap.setdefault("drcr", lone)
    return cmap


DR_WORDS = {"DR", "D", "DEBIT", "W", "WDL", "WITHDRAWAL", "DR.", "DB"}
CR_WORDS = {"CR", "C", "CREDIT", "DEP", "DEPOSIT", "CR."}


class Statement:
    """One bank account's parsed data (possibly merged from several files)."""

    def __init__(self, label=""):
        self.label = label
        self.files = []
        self.header = []          # original column names
        self.colmap = {}
        self.preamble = []        # rows above the header (Excel/CSV), kept for output
        self.rows = []            # list of txn dicts (see parse_grid)
        self.single_amount = False
        self.dupes_removed = 0
        self.reversed_order = False
        self.method = ""
        self.warnings = []
        self.has_balance = False
        self.account_no = None    # account number printed on the statement (if found)

    @property
    def date_range(self):
        ds = [r["date"] for r in self.rows]
        return (min(ds), max(ds)) if ds else (None, None)


def parse_grid(grid, source_name="", preamble_rows=True):
    """Turn a grid (list of lists) into a Statement (not yet labelled)."""
    st = Statement()
    st.files = [source_name]
    hdr = find_header_row(grid)
    if hdr is None:
        raise FriendlyError(
            f"Could not find the transaction header row in '{source_name}'.\n"
            "Expected a row with column names like Date, Narration/Particulars, "
            "Debit/Withdrawal, Credit/Deposit, Balance.")
    header = [clean_text(c) for c in grid[hdr]]
    # Trim trailing empty header columns, keep at least columns that have data
    width = max(len(header), max((len(r) for r in grid[hdr + 1:hdr + 200]), default=0))
    header += [""] * (width - len(header))
    for i, h in enumerate(header):
        if not h:
            header[i] = f"Column {i + 1}"
    cmap = map_columns(header)
    if "date" not in cmap:
        raise FriendlyError(f"No Date column found in '{source_name}'.")
    if "narration" not in cmap:
        # Fall back to the widest text column
        cmap["narration"] = _guess_narration_col(grid[hdr + 1:hdr + 60], cmap, width)
    if not ({"debit", "credit"} & cmap.keys()) and "amount" not in cmap:
        raise FriendlyError(f"No Debit/Credit or Amount column found in '{source_name}'.")
    st.header, st.colmap = header, cmap
    st.single_amount = "amount" in cmap and not ({"debit", "credit"} <= cmap.keys())
    st.has_balance = "balance" in cmap
    if preamble_rows:
        st.preamble = [[clean_text(c) for c in r] for r in grid[:hdr] if any(clean_text(c) for c in r)]

    di, ni = cmap["date"], cmap["narration"]
    rows = []
    last = None
    for r in grid[hdr + 1:]:
        r = list(r) + [""] * (width - len(r))
        d = parse_date(r[di])
        if d is None:
            # Step 1C: rows without a valid date are not transactions.
            # But a wrapped narration line (text only in the narration
            # column) belongs to the previous transaction.
            # (The wrapped line may also carry the wrapped part of a text
            # column such as 'Chq/Ref No' — allowed, as long as no amount
            # or balance column has anything in it.)
            texts = [(i, clean_text(v)) for i, v in enumerate(r) if clean_text(v)]
            amount_cols = {cmap.get(k) for k in ("debit", "credit", "amount", "balance")} - {None}
            nar_text = clean_text(r[ni]) if ni < len(r) else ""
            if (last is not None and nar_text and not any(i in amount_cols for i, _ in texts)
                    and not JUNK_LINE_RE.search(" ".join(t for _, t in texts)) and header_row_score(r) < 3):
                for i, t in texts:
                    if i == ni:
                        # no space after a trailing '-' or '/' ('INV-' + '2025' -> 'INV-2025')
                        sep = "" if last["narration"].endswith(("-", "/")) or t.startswith(("-", "/")) else " "
                        last["narration"] = (last["narration"] + sep + t).strip()
                        last["orig"][ni] = last["narration"]
                    elif i < len(last["orig"]) and i != di:
                        last["orig"][i] = (clean_text(last["orig"][i]) + " " + t).strip()
                continue
            if texts and header_row_score(r) >= 3:
                continue            # repeated header (multi-page)
            if texts and JUNK_LINE_RE.search(" ".join(t for _, t in texts)):
                last = None if re.search(r"closing balance|total|end of statement", " ".join(t for _, t in texts), re.I) else last
            continue
        txn = _row_to_txn(r, d, cmap, st.single_amount)
        if txn is None:
            continue
        txn["src"] = source_name
        rows.append(txn)
        last = txn
    if not rows:
        raise FriendlyError(f"No transactions with a valid date were found in '{source_name}'.")
    # Footer blocks such as HDFC's "STATEMENT SUMMARY" (Opening Balance / Dr
    # Count / Cr Count / Debits / Credits / Closing Balance) can look like a
    # row whose 'date' is really a count (e.g. 30564 read as 14-05-1983).
    # A real statement covers a period of months, so a row dated more than
    # 400 days away from the middle of the statement is not a transaction.
    if len(rows) >= 5:
        ds = sorted(r["date"] for r in rows)
        mid = ds[len(ds) // 2]
        outliers = [r for r in rows if abs((r["date"] - mid).days) > 400]
        if outliers and len(outliers) <= max(2, len(rows) // 50):
            rows = [r for r in rows if r not in outliers]
            st.warnings.append(f"{len(outliers)} row(s) ignored as not transactions (e.g. statement-summary "
                               f"footer; date far outside the statement period).")
    # Newest-first statements are flipped into date order (needed for the
    # running-balance check and for merging).
    if len(rows) > 1 and rows[0]["date"] > rows[-1]["date"]:
        rows.reverse()
        st.reversed_order = True
        st.warnings.append("Statement was in newest-first order; rows were put in date order.")
    st.rows = rows
    return st


def _guess_narration_col(sample, cmap, width):
    used = set(cmap.values())
    best, best_len = 0, -1
    for c in range(width):
        if c in used:
            continue
        L = sum(len(clean_text(r[c])) for r in sample if c < len(r))
        if L > best_len:
            best, best_len = c, L
    return best


def _row_to_txn(r, d, cmap, single_amount):
    debit = credit = 0.0
    if single_amount:
        amt, side = parse_amount(r[cmap["amount"]])
        if amt is None:
            return None
        ind = clean_text(r[cmap["drcr"]]).upper().strip(". ") if cmap.get("drcr") is not None else ""
        if ind in DR_WORDS or ind.startswith("DR") or ind.startswith("DEBIT") or ind.startswith("WITHDRAW"):
            side = "D"
        elif ind in CR_WORDS or ind.startswith("CR") or ind.startswith("CREDIT") or ind.startswith("DEP"):
            side = "C"
        if side is None:
            side = "D" if amt < 0 else "C"
        if side == "D":
            debit = abs(amt)
        else:
            credit = abs(amt)
    else:
        dv, _ = parse_amount(r[cmap["debit"]]) if "debit" in cmap else (None, None)
        cv, _ = parse_amount(r[cmap["credit"]]) if "credit" in cmap else (None, None)
        if dv is None and cv is None:
            return None
        debit, credit = abs(dv or 0.0), abs(cv or 0.0)
        # a negative number in a debit-only layout etc.
        if dv is not None and dv < 0 and "credit" not in cmap:
            debit, credit = 0.0, abs(dv)
    bal = None
    if "balance" in cmap:
        b, side = parse_amount(r[cmap["balance"]])
        if b is not None:
            bal = -abs(b) if side == "D" else b
    orig = [r[i] for i in range(len(r))]
    return {
        "date": d, "narration": clean_text(r[cmap["narration"]]),
        "debit": round(debit, 2), "credit": round(credit, 2), "balance": bal,
        "orig": orig, "bal_ok": None,
        "category": None, "nature": "", "rule": "", "confidence": "", "manual": False,
        "ai": None, "name": "",
    }


# ---- file readers -------------------------------------------------------------
class SheetSkipped(FriendlyError):
    """A worksheet that holds no bank transactions (blank, or no transaction
    table such as a cover/summary sheet). Not an error: it is just left out
    and mentioned in the Notes on the Summary sheet."""


# A workbook with many sheets is read ONCE and kept here, so that reading its
# 8 sheets in parallel does not open the file 8 times. Keyed by (path, mtime).
_EXCEL_CACHE = {}
_EXCEL_LOCK = threading.Lock()


def read_excel_sheets(path):
    """All worksheets of an Excel file -> OrderedDict(sheet name -> grid)."""
    key = (os.path.abspath(path), os.path.getmtime(path))
    with _EXCEL_LOCK:
        if key in _EXCEL_CACHE:
            return _EXCEL_CACHE[key]
        ext = os.path.splitext(path)[1].lower()
        engine = "xlrd" if ext == ".xls" else "openpyxl"
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")      # pandas: "xlrd engine is deprecated" notice
            sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object, engine=engine)
        out = OrderedDict()
        for name, df in sheets.items():
            out[str(name)] = df.where(pd.notna(df), None).values.tolist()
        _EXCEL_CACHE.clear()          # keep only the latest workbook in memory
        _EXCEL_CACHE[key] = out
        return out


def excel_sheet_names(path):
    """Worksheet names, quickly (without reading the cells)."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".xls":
            import xlrd
            book = xlrd.open_workbook(path, on_demand=True)
            try:
                return list(book.sheet_names())
            finally:
                book.release_resources()
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    except Exception:
        log_exception("excel_sheet_names")
        return list(read_excel_sheets(path).keys())


def read_excel_grid(path, sheet=None):
    """One worksheet as a grid. sheet=None picks the sheet with the
    best-looking transaction header (used for single-sheet files)."""
    sheets = read_excel_sheets(path)
    if sheet is not None:
        if sheet not in sheets:
            raise FriendlyError(f"Worksheet '{sheet}' was not found in '{os.path.basename(path)}'.")
        return sheets[sheet]
    best, best_score = None, -1
    for name, grid in sheets.items():
        hdr = find_header_row(grid)
        score = header_row_score(grid[hdr]) if hdr is not None else 0
        if score > best_score:
            best, best_score = grid, score
    return best or []


def read_csv_grid(path):
    import csv
    raw = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as fh:
                raw = fh.read()
            break
        except UnicodeDecodeError:
            continue
    if raw is None:
        raise FriendlyError(f"Could not read '{os.path.basename(path)}' (unknown text encoding).")
    try:
        dialect = csv.Sniffer().sniff(raw[:5000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(raw), dialect)]


def load_statement_file(path, password=None, progress=None, sheet=None):
    """Read any supported file -> Statement. Raises FriendlyError subclasses.
    For Excel files 'sheet' names the worksheet to read (each worksheet of a
    multi-sheet workbook is a separate bank account)."""
    ext = os.path.splitext(path)[1].lower()
    name = os.path.basename(path)
    if sheet is not None and ext in (".xlsx", ".xlsm", ".xls"):
        grid = read_excel_grid(path, sheet)
        src = f"{name} [{sheet}]"
        if not any(clean_text(c) for row in grid for c in row):
            raise SheetSkipped(f"Worksheet '{sheet}' is blank — no transactions to summarise.")
        if find_header_row(grid) is None:
            raise SheetSkipped(f"Worksheet '{sheet}' has no transaction table (no Date / Narration / "
                               "Debit / Credit header row found).")
        st = parse_grid(grid, src)
        if not st.rows:
            raise SheetSkipped(f"Worksheet '{sheet}' has a header row but no dated transactions.")
        st.method = "Excel"
        st.page_count = None
        st.account_no = statement_identity(st).get("account")
        run_balance_check(st)
        return st
    method = ""
    pages = None
    if ext == ".pdf":
        # The PDF is first converted into a table (= what the PDF-to-Excel
        # tab saves); the same parser as for Excel files then reads it.
        conv = PdfConverter(path, password, progress)
        parts = conv.to_grids()
        method, pages = conv.method, conv.page_count
        st = parse_grid(parts[0]["grid"], name, preamble_rows=False)
        # The account holder's name, address, account number… printed above
        # the table are kept with the statement (bank sheet + PDF-to-Excel).
        st.preamble = [[t] for t in parts[0].get("details", [])] + [[f"Source: {name}"]]
        st.warnings.extend(w for w in conv.warnings if w not in st.warnings)
        st.pdf_grid = parts[0]["grid"]
        st.pdf_readers = conv.report
        st.account_no = parts[0].get("acct")
        # Further statements inside the same PDF become extra accounts.
        st.extra_parts = []
        for p in parts[1:]:
            try:
                xs = parse_grid(p["grid"], f"{name} [{p['label']}]", preamble_rows=False)
            except FriendlyError:
                continue
            xs.preamble = [[t] for t in p.get("details", [])] + [[f"Source: {name}, pages {p['pages']}"]]
            xs.method, xs.page_count = p["method"], None
            xs.warnings.extend(p.get("warnings", []))
            xs.pdf_grid, xs.pdf_readers = p["grid"], p["report"]
            xs.account_no = p.get("acct")
            run_balance_check(xs)
            st.extra_parts.append((p["label"], xs))
    elif ext in (".xlsx", ".xlsm", ".xls"):
        grid = read_excel_grid(path)
        st = parse_grid(grid, name)
        method = "Excel"
    elif ext in (".csv", ".txt"):
        grid = read_csv_grid(path)
        st = parse_grid(grid, name)
        method = "CSV"
    else:
        raise FriendlyError(f"Unsupported file type: {name}")
    st.method = method
    st.page_count = pages
    if not getattr(st, "account_no", None):
        st.account_no = statement_identity(st).get("account")
    run_balance_check(st)
    return st


def _fix_same_day_order(st):
    """Some banks print two entries of the SAME day in an order in which the
    running balance does not flow (e.g. ICICI: a Rs 11 debit listed before
    the Rs 11 credit it followed). When swapping two neighbouring same-date
    rows makes both balances reconcile, the rows are swapped. Nothing else
    is changed; the count is noted in the statement's warnings."""
    rows = st.rows
    swaps = 0

    def ok(prev_bal, r):
        return r["balance"] is not None and abs(round(prev_bal + r["credit"] - r["debit"], 2) - r["balance"]) < 0.015

    i = 1
    while i < len(rows) - 1:
        prev, a, b = rows[i - 1], rows[i], rows[i + 1]
        if (prev["balance"] is not None and a["balance"] is not None and b["balance"] is not None
                and a["date"] == b["date"] and not ok(prev["balance"], a)
                and ok(prev["balance"], b) and ok(b["balance"], a)):
            rows[i], rows[i + 1] = b, a
            swaps += 1
            i += 2
            continue
        i += 1
    if swaps:
        msg = (f"{swaps} pair(s) of same-day entries were listed by the bank in an order where the running "
               "balance does not flow; they were swapped so that it does.")
        if msg not in st.warnings:
            st.warnings.append(msg)
    return swaps


def run_balance_check(st):
    """previous balance + credit - debit must equal this row's balance.
    Marks each row's 'bal_ok' (None when not checkable). Returns mismatch count."""
    if not st.has_balance:
        for r in st.rows:
            r["bal_ok"] = None
        return 0
    _fix_same_day_order(st)
    bad = 0
    prev = None
    for r in st.rows:
        if r["balance"] is None:
            r["bal_ok"] = None
            continue
        if prev is None:
            r["bal_ok"] = None          # first row: opening balance unknown
        else:
            expected = round(prev + r["credit"] - r["debit"], 2)
            r["bal_ok"] = abs(expected - r["balance"]) < 0.015
            if not r["bal_ok"]:
                bad += 1
        prev = r["balance"]
    return bad


# ---- who / which account a statement belongs to -----------------------------
# Read from the lines printed above the transaction table (Excel preamble rows
# or, for PDFs, the text at the top of the statement's first page).
BANK_NAME_PATTERNS = [
    (r"STATE BANK OF INDIA|\bSBI\b", "SBI"), (r"\bHDFC\b", "HDFC"), (r"\bICICI\b", "ICICI"),
    (r"\bAXIS\b", "Axis"), (r"\bKOTAK\b", "Kotak"), (r"UNION BANK", "Union Bank"),
    (r"BANK OF BARODA", "Bank of Baroda"), (r"BANK OF MAHARASHTRA", "Bank of Maharashtra"),
    (r"BANK OF INDIA", "Bank of India"), (r"\bYES BANK\b", "Yes Bank"), (r"\bIDFC\b", "IDFC First"),
    (r"INDUSIND", "IndusInd"), (r"PUNJAB NATIONAL|\bPNB\b", "PNB"), (r"\bCANARA\b", "Canara"),
    (r"\bCOSMOS\b", "Cosmos"), (r"SARASWAT", "Saraswat"), (r"FEDERAL BANK", "Federal Bank"),
    (r"\bRBL\b", "RBL"), (r"\bIDBI\b", "IDBI"), (r"INDIAN OVERSEAS", "IOB"), (r"INDIAN BANK", "Indian Bank"),
    (r"CENTRAL BANK", "Central Bank"), (r"\bAU SMALL", "AU Bank"), (r"\bHSBC\b", "HSBC"),
    (r"STANDARD CHARTERED", "Standard Chartered"), (r"\bDBS\b", "DBS"), (r"\bCITI\s?BANK", "Citi"),
    (r"\bTJSB\b", "TJSB"), (r"JANATA SAHAKARI", "Janata Sahakari"), (r"BANDHAN", "Bandhan"),
]
_HONORIFIC = r"(?:MR|MRS|MS|MISS|M/S|MESSRS|SHRI|SHREE|SMT|SHRIMATI|DR|KUM|KUMARI|MASTER)"
_NAME_STOP_RE = re.compile(
    r"\s*(?:\b(?:ADDRESS|ACCOUNT|A/C|ACCT|BRANCH|CUST(?:OMER)?\s*(?:ID|NO|NUMBER)|CIF|IFSC|MICR|PHONE|MOBILE|"
    r"EMAIL|E-MAIL|STATEMENT|PERIOD|FROM|CITY|STATE|BALANCE|NOMINATION|NOMINEE|JOINT|CURRENCY|TYPE|"
    r"PAGE|PRODUCT|SCHEME|STATUS|OD\s*LIMIT|INTEREST|RATE|PAN|CKYC|S/O|D/O|W/O|C/O|DATE)\b|[:|]|\s{3,}).*$")
_NAME_FIELD_RE = re.compile(r"(?:\b([A-Z/']+)\s*)?\bNAME\s*[:\-]\s*(.*)")
_NOT_HOLDER = {"BRANCH", "NOMINEE", "BANK", "PRODUCT", "SCHEME", "FATHER", "FATHER'S", "MOTHER", "MOTHER'S",
               "SPOUSE", "COMPANY", "EMPLOYER", "BENEFICIARY", "SCHEME", "PLAN", "FUND"}


def _clean_person(s):
    """'MR. SIDDHARTH BANERJEE  Address :...' -> 'Siddharth Banerjee'."""
    s = _NAME_STOP_RE.sub("", str(s).upper()).strip()
    s = re.sub(rf"^{_HONORIFIC}\.?\s+", "", s)
    s = re.sub(r"[^A-Z .&']", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    if len(re.sub(r"[^A-Z]", "", s)) < 4 or len(s) > 60 or len(s.split()) > 6:
        return None
    if re.search(r"\b(?:BANK|BRANCH|ROAD|NAGAR|FLOOR|STATEMENT|LIMITED|LTD|SOCIETY|OFFICE)\b", s):
        return None
    return " ".join(w.capitalize() for w in s.split())


def statement_identity(st):
    """{'name', 'joint', 'account', 'bank'} found in the statement's header
    lines (any of them may be missing)."""
    items = []
    for row in getattr(st, "preamble", []) or []:
        for c in row:
            t = clean_text(c)
            if t and not t.startswith(("Source:", "Merged from:")):
                items.append(t)
    out = {"name": None, "joint": None, "account": None, "bank": None}
    for k, t in enumerate(items):
        u = t.upper()
        if not out["name"]:
            for m in _NAME_FIELD_RE.finditer(u):
                if (m.group(1) or "").strip() in _NOT_HOLDER:
                    continue
                val = m.group(2).strip() or (items[k + 1] if k + 1 < len(items) else "")
                nm = _clean_person(val)
                if nm:
                    out["name"] = nm
                    break
        if not out["name"] and re.match(rf"^\s*{_HONORIFIC}\.?\s+[A-Z]", u):
            out["name"] = _clean_person(u)
        if not out["joint"]:
            m = re.search(r"JOINT\s*HOLDERS?\s*(?:NAME)?\s*[:\-]?\s*(.+)", u)
            if m:
                out["joint"] = _clean_person(m.group(1))
        if not out["account"]:
            m = PdfConverter._ACCT_RE.search(t.replace(" :", ":"))
            if m:
                out["account"] = m.group(1)
    # No 'Name:' field and no 'Mr./Mrs.' line: Kotak & co. print just the
    # name on the first line ('Sunita Kishore Desai   Period 01-Apr-24 to …')
    if not out["name"]:
        for t in items[:4]:
            head = _NAME_STOP_RE.sub("", t.upper()).strip()
            if (re.fullmatch(r"[A-Z][A-Z .']+", head or "") and 2 <= len(head.split()) <= 5
                    and not re.search(r"\b(?:DETAILS?|TRANSACTIONS?|SUMMARY|CUSTOMER|REPORT|SAVINGS|CURRENT|"
                                      r"INDIAN|RUPEES|BANKING|ACCOUNTS?|STATEMENT)\b", head)):
                out["name"] = _clean_person(head)
                if out["name"]:
                    break
    text = " ".join(items).upper() + " " + " ".join(os.path.basename(f) for f in getattr(st, "files", [])).upper()
    hits = []
    for rx, nm in BANK_NAME_PATTERNS:
        m = re.search(rx, text)
        if m:
            hits.append((m.start(), nm))
    if hits:
        out["bank"] = min(hits)[1]
    if not out["account"] and getattr(st, "account_no", None):
        out["account"] = st.account_no
    return out


def suggest_label(st):
    """'HDFC - 1357' from the statement's own header, or None."""
    ident = statement_identity(st)
    digits = re.sub(r"\D", "", str(ident.get("account") or ""))
    if ident.get("bank") and len(digits) >= 4:
        return f"{ident['bank']} - {digits[-4:]}"
    return None


# Worksheet names that say nothing about the bank account ('Sheet1',
# 'Income', 'Expense', 'Bank Statement'…): replaced by 'HDFC - 1357' etc.
GENERIC_LABEL_RE = re.compile(
    r"^\s*(sheet\s*\d*|income|incomes|expenses?|expenditure|receipts?|payments?|bank\s*statements?|"
    r"statements?|transactions?|data|details|main|summary|credits?|debits?|deposits?|withdrawals?|bank|"
    r"account|a/?c|book\s*\d*|ledger|working|\d+)\s*$", re.I)


def _merge_key(r):
    """Same transaction = same date, amounts and narration (balance and any
    extra columns such as staff remarks may differ between copies)."""
    return (r["date"], round(r["debit"] or 0, 2), round(r["credit"] or 0, 2),
            re.sub(r"[^A-Z0-9]", "", str(r["narration"]).upper())[:80])


def _same_account_number(a, b):
    """True / False when both numbers are known, None when one is missing.
    Masked numbers ('XXXXXX4455') compare on the last 4 digits."""
    da, db = re.sub(r"\D", "", str(a or "")), re.sub(r"\D", "", str(b or ""))
    if len(da) < 4 or len(db) < 4:
        return None
    masked = bool(re.search(r"[X*]", str(a or "") + str(b or ""), re.I))
    if masked or len(da) < 9 or len(db) < 9:
        return da[-4:] == db[-4:]
    return da == db


def same_account(a, b):
    """Do two statements (worksheets / files) hold the SAME bank account?
    Yes when the printed account numbers agree, or - when a number is
    missing - when most entries of the smaller one also appear in the other
    (e.g. an 'Expense' worksheet that is a copy of the statement's debits)."""
    ia, ib = statement_identity(a), statement_identity(b)
    # the number found while reading, else the one printed in the header
    same_no = _same_account_number(a.account_no or ia.get("account"), b.account_no or ib.get("account"))
    if same_no is False:
        return False
    if ia.get("bank") and ib.get("bank") and ia["bank"] != ib["bank"]:
        return False
    ka, kb = Counter(_merge_key(r) for r in a.rows), Counter(_merge_key(r) for r in b.rows)
    small = min(sum(ka.values()), sum(kb.values()))
    if same_no:
        return True
    if small < 3:
        return False
    return sum((ka & kb).values()) >= 0.6 * small


def link_same_accounts(loaded):
    """loaded: [(label, Statement)]. Returns the labels to use, so that
    worksheets / files of ONE bank account share a label (and are merged into
    one sheet). Vague worksheet names are replaced by 'Bank - last 4 digits'."""
    n = len(loaded)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if find(i) != find(j) and same_account(loaded[i][1], loaded[j][1]):
                parent[find(j)] = find(i)
    labels = [lab for lab, _ in loaded]
    groups = OrderedDict()
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        names = [loaded[i][0].strip() for i in members]
        good = [x for x in names if x and not GENERIC_LABEL_RE.match(x)]
        if len(set(names)) == 1 and good:
            continue
        biggest = max(members, key=lambda i: len(loaded[i][1].rows))
        new = good[0] if good else (suggest_label(loaded[biggest][1]) or names[0] or "Bank")
        for i in members:
            labels[i] = new
        if len(members) > 1 and len(set(names)) > 1:
            msg = ("Worksheets / files " + ", ".join(f"'{x}'" for x in dict.fromkeys(names)) +
                   f" hold the same bank account; they are combined into one sheet '{new}' and an entry "
                   "that appears in more than one of them is counted once.")
            for i in members:
                if msg not in loaded[i][1].warnings:
                    loaded[i][1].warnings.append(msg)
    return labels


def merge_statements(statements, label):
    """Merge several files / worksheets of the SAME account (e.g. 12 monthly
    PDFs, or a workbook whose 'Income' and 'Expense' sheets repeat the
    statement): sort by date, count every transaction once, re-run the
    balance check. A transaction that legitimately occurs twice in one copy
    (same day, amount and narration) is kept twice."""
    if len(statements) == 1:
        st = statements[0]
        st.label = label
        return st
    # earliest first; for the same start date the fuller copy first
    statements = sorted(statements, key=lambda s: (s.date_range[0] or dt.date.min, -len(s.rows)))
    m = Statement(label)
    m.merged_from = list(statements)        # (their account numbers -> own accounts)
    kept = Counter()
    picked = []                             # (statement index, row)
    contrib = Counter()
    for si, s in enumerate(statements):
        m.files.extend(s.files)
        m.warnings.extend(w for w in s.warnings if w not in m.warnings)
        local = Counter()
        for r in s.rows:
            k = _merge_key(r)
            local[k] += 1
            if local[k] <= kept[k]:
                m.dupes_removed += 1        # already taken from another copy
                continue
            kept[k] += 1
            picked.append((si, r))
            contrib[si] += 1
    base_i = max(contrib, key=lambda i: contrib[i]) if contrib else 0
    base = statements[base_i]
    same_layout = all([h.lower() for h in statements[i].header] == [h.lower() for h in base.header]
                      for i in contrib)
    if same_layout:
        m.header, m.colmap = list(base.header), dict(base.colmap)
        m.single_amount = base.single_amount
    else:
        # Different layouts -> standard layout so the columns line up.
        m.header = ["Date", "Narration", "Debit", "Credit", "Balance"]
        m.colmap = {"date": 0, "narration": 1, "debit": 2, "credit": 3, "balance": 4}
        m.single_amount = False
        m.warnings.append("Files had different column layouts; a standard Date/Narration/Debit/Credit/Balance layout was used.")
        for _, r in picked:
            r["orig"] = [r["date"], r["narration"], r["debit"] or None, r["credit"] or None, r["balance"]]
    m.has_balance = all(statements[i].has_balance for i in contrib) if contrib else False
    # keep the account holder's details from the fullest copy
    order = [base] + [s for s in statements if s is not base]
    details = next(([list(r) for r in s.preamble if not (r and str(r[0]).startswith(("Source:", "Merged from:")))]
                    for s in order if any(r and not str(r[0]).startswith(("Source:", "Merged from:"))
                                          for r in s.preamble)), [])
    m.preamble = details + [["Merged from: " + ", ".join(f for s in statements for f in s.files)]]
    m.account_no = next((s.account_no for s in order if getattr(s, "account_no", None)), None)
    rows = [r for _, r in picked]
    rows.sort(key=lambda r: r["date"])       # stable: keeps file order within a day
    m.rows = rows
    m.method = ", ".join(sorted({s.method for s in statements if s.method}))
    if m.dupes_removed:
        m.warnings.append(f"{m.dupes_removed} entr(y/ies) appeared in more than one file / worksheet of this "
                          "account and were counted once.")
    run_balance_check(m)
    return m

# =============================================================================
# §6  CATEGORISATION ENGINE  (Step 3)
# =============================================================================
# Order applied to every row (most authoritative first):
#   0. Client-specific LEARNED rules (staff corrections remembered in the profile)
#   1. Direction: Debit -> Payment categories, Credit -> Receipt categories
#   2. Own account number / client name in narration -> Contra / Self Trf
#      (unless a bank-internal guide row matched, e.g. "INTEREST ... A/C 9723")
#   3. Guide "SELF / OWN A/C" rows -> Contra / Self Trf
#   4. Narration names one of the client's ENTITY categories
#      (e.g. "NAVKIRAN", "ZERODHA", "TATA POWER") -> that category
#   5. Master Narration Guide match -> Nature -> client category via the
#      Nature->Category mapping table (user-editable, fuzzy-suggested)
#   6. Person / beneficiary name only (Guide #152/#155/#179)
#        person -> "Friends & Family" type category if the client has one
#        company -> closest client category by name, else Suspense
#   7. Channel-only guide rows (NACH / POS / wallet apps)
#   8. Anything still unmatched -> Suspense (Guide #181 when only codes).
# Every row leaves with exactly one category — Suspense is the safety net.

# A UPI handle such as 'rahul.deshmukh@okaxis'. Hyphens are NOT part of a
# handle: in narrations they separate fields ('UPI-NAME-rahul@okaxis-REF').
UPI_HANDLE_RE = re.compile(r"([A-Z0-9][A-Z0-9._]*)@([A-Z][A-Z0-9]*)", re.I)
IFSC_RE = re.compile(r"(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])")
TRANSFER_CHANNEL_RE = re.compile(
    r"(?<![A-Z0-9])(UPI|NEFT|NEFTO|RTGS|IMPS|IMPSAR|IMPSAB|MMT|NFT|INB|IFT|TRF|TRANSFER|P2A|P2P|BIL/ONL|MOB|MOBFT|"
    r"ETXN|FT|TPT|IB|BY TRANSFER|TO TRANSFER)(?![A-Z0-9])")

# Words that are never part of a counterparty name
NAME_STOP = set("""
UPI NEFT RTGS IMPS MMT NFT INB IFT TRF TRANSFER TRANSFERRED P2A P2M P2P DR CR DEBIT CREDIT PAYMENT PAYMENTS PAY PAID
NEFTO MOBFT ETXN IMPSAR IMPSAB ETXN
SENT RECEIVED RECEIVE FROM TO BY FOR THE OF AND VIA ON AT IN WITH REF REFNO UTR TXN TRANSACTION RRN NO NUMBER ID
MOBILE BANKING NET NETBANKING INTERNET IB MB MOB APP REQUEST COLLECT REMARK REMARKS NA NULL NIL NONE OK DONE
OKICICI OKSBI OKAXIS OKHDFCBANK OKBIZAXIS YBL IBL AXL APL PAYTM PTYES PTSBI PTHDFC PTAXIS UPI ICICI HDFC SBI AXIS
YESB YES KOTAK KKBK BARB UTIB HDFC0 SBIN ICIC PUNB CNRB UBIN IDIB IOBA BKID MAHB CBIN UCBA IDFB INDB FDRL RATN
BANK LTD BRANCH INDIA ONLINE INSTANT SERVICE FUND FUNDS ACCOUNT AC A C ACC SAVINGS CURRENT SB CA
JAN FEB MAR APR MAY JUN JUL AUG SEP SEPT OCT NOV DEC PHONEPE GPAY GOOGLE PHONE PE PH PAYMENT FROM
MR MRS MS SHRI SMT KUM DR M S MESSRS SELF INTENT QR CODE QRCODE MERCHANT FT TPT RETAIL CHQ CHEQUE CLG CLEARING
""".split())
BANK_NAME_RE = re.compile(
    r"\b(BANK|STATE BANK|SBI|HDFC|ICICI|AXIS|KOTAK|KOTAK MAHINDRA|YES|PNB|BARODA|CANARA|UNION|IDBI|IDFC|"
    r"INDUSIND|FEDERAL|RBL|BANDHAN|CITI|HSBC|DBS|UCO|COSMOS|SARASWAT|JANATA|AIRTEL PAYMENTS|PAYTM PAYMENTS|FINO|"
    r"PAYMENTS BANK|SMALL FINANCE)\b")
COMPANY_WORDS = set("""
LTD LIMITED PVT PRIVATE LLP CORP CORPORATION INC CO COMPANY ENTERPRISES ENTERPRISE TRADERS TRADING SERVICES SERVICE
SOLUTIONS TECHNOLOGIES TECHNOLOGY TECH INDUSTRIES ASSOCIATES AGENCIES AGENCY STORE STORES MART SHOP HOSPITAL CLINIC
FINANCE FINANCIAL INTERNATIONAL GLOBAL SYSTEMS INFOTECH MOTORS JEWELLERS CENTER CENTRE SONS BROTHERS TRUST FOUNDATION
CHS SOCIETY HOTEL RESTAURANT PHARMA MEDICAL LABS LAB INFRA BUILDERS DEVELOPERS CONSULTANTS CONSULTANCY VENTURES
INSURANCE SECURITIES BROKING CAPITAL HOLDINGS GROUP EXPORTS IMPORTS DISTRIBUTORS AUTOMOBILES ELECTRICALS
LIC COLLEGE SCHOOL UNIVERSITY INSTITUTE ACADEMY EDUCATION ASSOCIATION GOVT GOVERNMENT MUNICIPAL COUNCIL
CREDITORS ESCROW PAYMENTS PAYMENT NODAL SETTLEMENT REFUND REFUNDS PAYU RAZORPAY CASHFREE BILLDESK ARCHITECTUR
ARCHITECTURE DESIGN DESIGNS PROJECTS STUDIO WORKS PRIVA PRIVATELIMITED LIMI
""".split())

# Generic accounting words: a category made only of these is NOT an "entity"
# category (so "Cash Deposit" or "Online Delivery" are not searched for in
# narrations, but "Navkiran" or "Zerodha" are).
GENERIC_WORDS = set("""
SB FD RD INTEREST RENT RENTAL CASH DEPOSIT DEPOSITS WITHDRAWAL WITHDRAWALS SELF TRF TRANSFER CONTRA FRIENDS FAMILY
MISC MISCELLANEOUS SUSPENSE ONLINE DELIVERY INSURANCE CLUB INCOME EXPENSES EXPENSE PAYMENT PAYMENTS RECEIPT RECEIPTS
CHARGES BANK LOAN LOANS EMI TAX TAXES SALARY FEES FEE OTHER OTHERS PERSONAL BUSINESS INVESTMENT INVESTMENTS SIP MF
MUTUAL FUND FUNDS SHARE SHARES TRADING DIVIDEND GIFT GIFTS LLP LTD PVT AND THE FOR POWER BILL BILLS CARD CREDIT
DEBIT PREMIUM FOOD GROCERY MEDICAL TRAVEL FUEL PETROL ELECTRICITY MOBILE PROFESSIONAL COMMISSION PENSION REFUND
MAINTENANCE SOCIETY HOUSE HOME OFFICE STAFF DRAWINGS CAPITAL ADVANCE ADVANCES TRADERS ENTERPRISES ASSOCIATES
SERVICES INDIA OWN ACCOUNT INTER REIMBURSEMENT REPAYMENT RECEIVED PAID PURCHASE PURCHASES SALES SALE STOCK
UTILITY UTILITIES PHONE INTERNET SUBSCRIPTION SUBSCRIPTIONS EDUCATION SCHOOL CHILDREN KIDS HOUSEHOLD DOMESTIC
SAVINGS GOLD PPF NPS LIC CREDITORS DEBTORS SUNDRY GST TDS DONATION DONATIONS CHARITY RELATIVES SHOPPING
""".split())
LEGAL_SUFFIX = {"LLP", "LTD", "PVT", "LIMITED", "PRIVATE", "CO", "INC", "THE", "AND", "&"}

# Synonyms so that guide natures and client category wording meet.
SYNONYMS = {
    "contra": "self", "own": "self", "trf": "transfer", "int": "interest", "sb": "savings", "saving": "savings",
    "sal": "salary", "wage": "salary", "wages": "salary", "emi": "loan", "premium": "insurance", "ins": "insurance",
    "lic": "insurance", "fixed": "deposit", "fd": "deposit", "rd": "deposit", "sip": "mutualfund", "mf": "mutualfund",
    "mutual": "mutualfund", "restaurant": "food", "dining": "food", "groceries": "grocery",
    "power": "electricity", "electric": "electricity", "telecom": "mobile", "phone": "mobile",
    "medicine": "medical", "health": "medical", "hospital": "medical", "doctor": "medical", "pharmacy": "medical",
    "travelling": "travel", "traveling": "travel", "conveyance": "travel", "transport": "travel", "petrol": "fuel",
    "atm": "withdrawal", "stock": "share", "equity": "share", "trading": "share", "broker": "share", "demat": "share",
    "tds": "tax", "rental": "rent", "charge": "charges", "fee": "fees", "school": "education", "tuition": "education",
    "friend": "personal", "family": "personal", "relative": "personal", "donation": "donation", "charity": "donation",
    "investment": "investment", "utilities": "utility", "bill": "bill", "cc": "creditcard", "payout": "payout",
    "payouts": "payout", "redemption": "payout", "dividends": "dividend",
}
TOKEN_STOP = set("""a an the of for to from by with and or any other that this these not made is are be as on in at
into via their client clients s nature transactions transaction amount money etc which who what all its it out""".split())


def _tokens(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", str(text).lower()):
        if w in TOKEN_STOP or len(w) < 2:
            continue
        w = SYNONYMS.get(w, w)
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(SYNONYMS.get(w, w))
    return out


def normalise_narration(narr):
    """Uppercase; UPI handles 'rahul@okaxis' -> 'RAHUL' (keeps 'ZOMATO@HDFC'
    -> 'ZOMATO' useful, drops the bank part so '@PAYTM' never fires the
    wallet rule); IFSC codes removed."""
    s = str(narr or "").upper()
    s = UPI_HANDLE_RE.sub(lambda m: " " + m.group(1).replace(".", " ").replace("_", " ") + " ", s)
    s = IFSC_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_counterparty(narr):
    """Return (name, is_person) for UPI/NEFT/RTGS/IMPS/transfer narrations
    whose only information is a counterparty name; else (None, None)."""
    up = str(narr or "").upper()
    if not TRANSFER_CHANNEL_RE.search(up):
        return None, None
    handles = UPI_HANDLE_RE.findall(up)
    body = UPI_HANDLE_RE.sub(" / ", up)
    body = IFSC_RE.sub(" / ", body)
    segments = re.split(r"[/\-:|\\,]+|\s{2,}", body)
    for seg in segments:
        seg = seg.strip(" .*#_")
        if seg and re.search(r"\d", seg):
            # 'PNB METLIFE INDIA INSURANCE CO LTD CITIN25547 UTR Number ...' ->
            # the words before the first code / 'UTR' / 'Sender' are the name
            m = re.match(r"^((?:[A-Z&.']+\s+){0,6}?[A-Z&.']+)\s+(?=\S*\d|UTR\b|SENDER\b|BENEFIC|REF\b)", seg)
            seg = m.group(1) if m and not re.match(r"^\d", seg) else ""
        if not seg:
            continue
        words = [w for w in re.findall(r"[A-Z&.']+", seg) if w.strip(".'")]
        if not words or len(words) > 6:
            continue
        if BANK_NAME_RE.search(seg) and not (set(w.strip(".") for w in words) & COMPANY_WORDS - {"BANK"}):
            continue
        meaningful = [w.strip(".'") for w in words if w.strip(".'") not in NAME_STOP]
        if not meaningful or sum(len(w) for w in meaningful) < 3:
            continue
        if len(meaningful) == 1 and len(meaningful[0]) < 3:
            continue
        name = " ".join(meaningful)
        is_person = not (set(meaningful) & COMPANY_WORDS)
        # paid through a payment gateway / merchant UPI handle = a business
        if re.search(r"\.?(?:PAYU|RAZORPAY|RZP|CASHFREE|BILLDESK|CCAVENUE|PAYTMQR|BHARATPE|MERCH)\w*@|@\w*(?:MERCH|RAZOR)|"
                     r"[A-Z]{4}0MERCH", up):
            is_person = False
        return name, is_person
    # Fallback: alphabetic UPI handle local part, e.g. rahul.deshmukh@okaxis
    for local, _bank in handles:
        parts = [p for p in re.split(r"[._\-]+", local) if p]
        if parts and all(p.isalpha() for p in parts) and sum(len(p) for p in parts) >= 4 \
                and not any(p in NAME_STOP for p in parts):
            return " ".join(parts), True
    return None, None


def has_readable_words(narr):
    """False when the narration is only codes / numbers (Guide #181)."""
    up = normalise_narration(narr)
    words = [w for w in re.findall(r"[A-Z]{3,}", up) if w not in NAME_STOP]
    return bool(words)


class GuideMatcher:
    """Finds the best Master Narration Guide rule for a narration."""

    def __init__(self):
        self.rule_rx = []
        for rule in GUIDE_RULES:
            if not rule.patterns:
                continue
            combined = re.compile("|".join(f"(?:{p[0].pattern})" for p in rule.patterns))
            self.rule_rx.append((rule, combined))
        self.cache = {}

    def match(self, text, direction):
        """Return dict(best=(rule, kw, prio) or None, channel=(...) or None)."""
        key = (text, direction)
        if key in self.cache:
            return self.cache[key]
        best = chan = None
        best_score = chan_score = None
        for rule, crx in self.rule_rx:
            if not rule.applies_to(direction) or not crx.search(text):
                continue
            for rx, kw, prio, L in rule.patterns:
                if rx.search(text):
                    score = (prio, L, -rule.order)
                    if rule.kind == CH:
                        if chan_score is None or score > chan_score:
                            chan, chan_score = (rule, kw, prio), score
                    elif best_score is None or score > best_score:
                        best, best_score = (rule, kw, prio), score
        res = {"best": best, "channel": chan}
        self.cache[key] = res
        return res


class SelfDetector:
    """Step 3B: Contra / Self transfer = own account number or own name."""

    TITLES = {"MR", "MRS", "MS", "SHRI", "SMT", "KUM", "DR", "M/S", "MISS"}

    def __init__(self, profile):
        self.accounts = []
        for a in profile.own_accounts:
            d = re.sub(r"\D", "", str(a))
            if len(d) >= 4:
                self.accounts.append(d)
        self.names = []
        for n in [profile.client_name] + list(profile.name_variations):
            toks = [t for t in re.findall(r"[A-Z]+", str(n).upper()) if t not in self.TITLES and len(t) >= 2]
            if len(toks) >= 2 or (len(toks) == 1 and len(toks[0]) >= 5):
                self.names.append(toks)

    def check(self, narr_upper, this_acct=""):
        """Return (reason, confidence) or None.
        this_acct: the account whose statement this is. Its own number in a
        narration only says where the money landed (e.g. 'UPI/P2M/…/
        900010012342468/…' on the Axis 2468 statement), so it is ignored;
        only ANOTHER of the client's accounts makes an entry Contra."""
        runs = re.findall(r"\d{6,}", narr_upper)
        for acct in self.accounts:
            if this_acct and (acct == this_acct or (len(acct) >= 8 and len(this_acct) >= 8
                                                     and (acct.endswith(this_acct) or this_acct.endswith(acct)))):
                continue
            last4 = acct[-4:]
            if len(acct) >= 6:
                for run in runs:
                    if run == acct or run.endswith(acct) or (len(run) >= 8 and acct.endswith(run)):
                        return f"Own account no. …{last4} in narration", CONF_HIGH
            if re.search(r"[X\*]{2,}\d*" + last4 + r"(?!\d)", narr_upper):
                return f"Own account (masked …{last4}) in narration", CONF_HIGH
            if re.search(r"(A/?C|ACCOUNT|ACCT|AC NO)\D{0,8}\d*" + last4 + r"(?!\d)", narr_upper):
                return f"Own account …{last4} in narration", CONF_MED
        for toks in self.names:
            if len(toks) == 1:
                continue      # a single word is too risky to treat as own name
            if all(re.search(rf"(?<![A-Z]){re.escape(t)}(?![A-Z])", narr_upper) for t in toks if len(t) >= 2):
                return f"Client name '{' '.join(toks)}' in narration", CONF_HIGH
        return None

    def name_is_self(self, name, extra=()):
        """Is this party name the client (or one of `extra` name lists, e.g.
        the joint holders of the account)? Banks cut and join names, so
        'ROHAN MEHT', 'ROHANANILMEHTA' and 'SIDDHARTH BANERJ' all
        count as the client."""
        if not name:
            return False
        nt = [t for t in re.findall(r"[A-Z]+", name.upper()) if t not in self.TITLES]
        if not nt:
            return False
        for toks in list(self.names) + [list(e) for e in extra]:
            a, b = " ".join(sorted(toks)), " ".join(sorted(nt))
            if difflib.SequenceMatcher(None, a, b).ratio() >= 0.88:
                return True
            # every word is the start of a different word of the own name
            long_nt = [t for t in nt if len(t) >= 3]
            if len(long_nt) >= 2 and len(long_nt) == len(nt):
                pool = list(toks)
                ok = True
                for t in long_nt:
                    hit = next((w for w in pool if w.startswith(t)), None)
                    if hit is None:
                        ok = False
                        break
                    pool.remove(hit)
                if ok:
                    return True
            # words run together: 'ROHANANILMEHTA'
            sq, own = "".join(nt), "".join(toks)
            if len(nt) == 1 and len(sq) >= 9 and own.startswith(sq):
                return True
        return False


def category_role(cat):
    """Special roles of client categories (by name/description wording)."""
    name = cat["name"].lower()
    desc = (cat.get("nature") or "").lower()
    if name.strip() == SUSPENSE.lower():
        return "suspense"
    if re.search(r"contra|\bself\b|own a/?c|own account|inter[- ]?account|own other", name) or \
            re.search(r"client'?s own|own other bank|own account|same person", desc):
        return "self"
    if re.search(r"friend|family|relative", name) or (re.search(r"friend|family", desc) and "person" in desc):
        return "family"
    if re.search(r"\bmisc|miscellaneous|sundry|\bothers?\b", name):
        return "misc"
    return ""


class CategoryMapper:
    """Maps a Nature of Transaction to one of the client's categories.
    User-confirmed choices (profile.nature_map) always win; otherwise a fuzzy
    score between the nature (+ its guide keywords) and each category's name
    and description suggests the best fit."""

    SELF_NATURES = {"Self Transfer (Inter-Account)", "Inter-Bank Self Transfer"}

    def __init__(self, profile):
        self.profile = profile
        self.roles = {}
        self.entity_tokens = {}
        for d in ("C", "D"):
            for c in profile.categories(d):
                self.roles[(d, c["name"])] = category_role(c)
                toks = [t for t in re.findall(r"[A-Z0-9&]+", c["name"].upper()) if t not in LEGAL_SUFFIX]
                distinct = [t for t in toks if t not in GENERIC_WORDS and len(t) >= 3]
                if distinct and not self.roles[(d, c["name"])]:
                    self.entity_tokens[(d, c["name"])] = [t for t in toks if len(t) >= 2]
        self.cache = {}

    def role_category(self, direction, role):
        for c in self.profile.categories(direction):
            if self.roles.get((direction, c["name"])) == role:
                return c["name"]
        return None

    # ---- entity categories named in the narration -----------------------
    def entity_hit(self, narr_norm, direction):
        words = set(re.findall(r"[A-Z0-9&]+", narr_norm))
        for (d, name), toks in self.entity_tokens.items():
            if d != direction:
                continue
            ok = True
            for t in toks:
                if t in words:
                    continue
                if len(t) >= 6 and any(difflib.SequenceMatcher(None, t, w).ratio() >= 0.85 for w in words if abs(len(w) - len(t)) <= 2):
                    continue
                ok = False
                break
            if ok:
                return name
        return None

    # ---- fuzzy suggestion -----------------------------------------------
    # Words too common to prove that a nature belongs to a category: "Advance
    # Tax Payment" must not land in "Navkiran LLP" just because that
    # category's description also says "payment", nor "Internet Bill" in
    # "Tata Power" because both mention a "bill".
    WEAK_TOKENS = {"payment", "bill", "expense", "online", "paid", "received", "receipt", "charges", "india",
                   "through", "app", "apps", "category", "any", "named", "specific", "small", "ltd", "llp",
                   "pvt", "service", "order", "entity", "business", "individual", "person", "covered", "above",
                   "member", "transfer", "account", "credit", "debit", "card", "big", "more", "day", "daily",
                   "super", "smart", "star", "max", "care", "pay", "transaction", "income", "fit", "don"}

    @staticmethod
    def _raw_words(text):
        return set(re.findall(r"[a-z0-9]+", str(text).lower()))

    def _entity_named(self, nature, direction, cat):
        """An entity category (e.g. 'Tata Power', 'Zerodha') may only be
        suggested for a nature whose own wording or guide keywords name ALL of
        the category's distinctive words ('tata' AND 'power'), so 'Internet
        Bill' (hint 'Tata Play Fiber') never lands in 'Tata Power'."""
        need = [t.lower() for t in re.findall(r"[A-Za-z0-9&]+", cat["name"])
                if t.upper() not in LEGAL_SUFFIX and t.lower() not in self.WEAK_TOKENS and len(t) >= 2]
        have = self._raw_words(nature)
        for kw in NATURE_HINTS.get(nature, ()):
            have |= self._raw_words(kw)
        return bool(need) and all(t in have for t in need)

    def score(self, nature, direction, cat):
        is_entity = (direction, cat["name"]) in self.entity_tokens
        if is_entity and not self._entity_named(nature, direction, cat):
            return 0.0
        nt = _tokens(nature) - self.WEAK_TOKENS
        hints = set()
        for kw in NATURE_HINTS.get(nature, ()):
            hints |= _tokens(kw)
        hints -= self.WEAK_TOKENS
        name_t = _tokens(cat["name"]) - self.WEAK_TOKENS
        desc_t = _tokens(cat.get("nature", "")) - self.WEAK_TOKENS
        hint_hits = len(hints & (name_t | desc_t))
        s = 3.0 * len(nt & name_t)
        if not is_entity or hint_hits:
            s += 1.5 * len(nt & desc_t - name_t)
        s += 2.0 * min(2, hint_hits)
        r = difflib.SequenceMatcher(None, nature.lower(), cat["name"].lower()).ratio()
        if r > 0.6:
            s += 2.0 * r
        return s

    def suggest(self, nature, direction):
        """Return (category or None, score)."""
        key = (nature, direction)
        if key in self.cache:
            return self.cache[key]
        if nature in self.SELF_NATURES:
            c = self.role_category(direction, "self")
            res = (c, 9.0) if c else (None, 0.0)
            self.cache[key] = res
            return res
        if nature == "Gift":
            c = self.role_category(direction, "family")
            if c:
                self.cache[key] = (c, 4.0)
                return self.cache[key]
        best, best_s = None, 0.0
        for c in self.profile.categories(direction):
            if self.roles.get((direction, c["name"])) in ("suspense", "misc", "family", "self"):
                continue
            s = self.score(nature, direction, c)
            if s > best_s:
                best, best_s = c["name"], s
        res = (best, best_s) if best_s >= 3.0 else (None, best_s)
        self.cache[key] = res
        return res

    def map(self, nature, direction):
        """Return (category, confidence, how)."""
        user = self.profile.nature_map.get(direction, {}).get(nature)
        if user and user in self.profile.category_names(direction):
            return user, CONF_HIGH, "mapping table (user)"
        auto = getattr(self.profile, "auto_nature_map", {}).get(direction, {}).get(nature)
        if auto and auto in self.profile.category_names(direction):
            return auto, CONF_HIGH, "auto head"
        cat, s = self.suggest(nature, direction)
        if cat:
            return cat, (CONF_HIGH if s >= 5 else CONF_MED), "mapping (auto)"
        misc = self.role_category(direction, "misc")
        if misc:
            return misc, CONF_LOW, "no matching category -> Misc"
        return SUSPENSE, CONF_SUSP, "no matching category -> Suspense"

    def best_by_name(self, name, direction):
        """Closest client category to a counterparty name (for companies)."""
        best, best_r = None, 0.0
        for c in self.profile.categories(direction):
            if self.roles.get((direction, c["name"])):
                continue
            a = " ".join(t for t in c["name"].upper().split() if t not in LEGAL_SUFFIX)
            b = " ".join(t for t in name.upper().split() if t not in LEGAL_SUFFIX)
            r = difflib.SequenceMatcher(None, a, b).ratio()
            if a and (a in b.split() or a == b):
                r = max(r, 0.95)
            if r > best_r:
                best, best_r = c["name"], r
        return best if best_r >= 0.82 else None


def learned_rule_key(narr):
    """Key used for 'apply to all similar narrations' and remembered rules:
    the counterparty name when there is one, otherwise the narration's
    words without numbers/codes (first 6 words)."""
    name, _ = extract_counterparty(narr)
    if name:
        return name
    words = [w for w in re.findall(r"[A-Z]{2,}", normalise_narration(narr)) if w not in NAME_STOP]
    return " ".join(words[:6])


# ---- interest split / ACH credits ------------------------------------------
INT_SB, INT_FD, INT_OTHER = "Savings Bank Interest", "FD / TD Interest", "Other Interest Income"
ACH_UNKNOWN = "ACH Credit (not identified)"
_INT_OTHER_RE = re.compile(r"SCSS|SENIOR\s*CITIZEN|\bBONDS?\b|\bNCD\b|DEBENTURE|\bNSC\b|\bKVP\b|\bSGB\b|\bPPF\b|"
                           r"POST\s*OFFICE|REFUND|INCOME\s*TAX|\bCPC\b|\bLOAN\b|\bPMVVY\b|\bPOMIS\b|\bMIS\b|\bITD\b")
_INT_FD_RE = re.compile(r"\bF\.?D\.?R?S?\b|\bT\.?D\.?R?\b|TERM\s*DEP|FIXED\s*DEP|\bR\.?D\.?\b|RECURRING|DEPOSIT|\bMOD\b|"
                        r"SWEEP|\bTDA\b|\bFFD\b|REINVEST|MATURITY|\bIO\b|\bQIP\b")
_DIV_RE = re.compile(r"DIVIDEND|\bDIVD?\b|INT\.?\s*DIV|INTDIV|FIN(?:AL)?\.?\s*DIV|FINDIV|INTERIM|SPL\.?\s*DIV|"
                     r"\bDIV[\s\-/.]*(?:\d|FY|20)|DIV(?=\d)|(?<=[A-Z])DIV\b|\bDV\b|INVIT|\bREIT\b|DISTRIBUTION")


_INT_SB_RE = re.compile(r"\bSB\s*INT|SBINT|SAVINGS|\bSB\b|\bS/B\b|\bSB\s*A/?C")
# 'Int:30000.00 and TAX:3000.00' - interest with tax deducted at source,
# credited from a deposit account (Union / Kotak style)
_INT_TDS_RE = re.compile(r"\bINT\s*:\s*[\d,.]+\s*AND\s*TAX")


def interest_kind(up):
    """Narration (upper case) of an interest credit -> which interest head."""
    if _INT_OTHER_RE.search(up):
        return INT_OTHER
    if _INT_SB_RE.search(up):
        return INT_SB
    if _INT_FD_RE.search(up) or _INT_TDS_RE.search(up):
        return INT_FD
    return INT_SB


MERCHANT_NATURE = "Shop / Merchant Payment (UPI QR / gateway)"
# A merchant on the other side: QR codes (Paytm, PhonePe 'Q…@ybl', BharatPe),
# payment gateways (PayU, Razorpay, Cashfree, BillDesk) or a P2M transfer.
_MERCHANT_PAY_RE = re.compile(r"PAYTMQR|(?<![A-Z0-9])Q\d{6,}@|BHARATPE|\.PAYU@|RAZORPAY|\bRZP|CASHFREE|BILLDESK|"
                              r"CCAVENUE|/P2M/|[A-Z]{4}0MER")


def refine_credit_nature(nature, up):
    """Make a guide nature more precise from the narration (credits only)."""
    n = str(nature or "")
    if re.search(r"interest", n, re.I) and not re.search(r"expense", n, re.I):
        return interest_kind(up)
    if n == "Dividend Income" and not _DIV_RE.search(up):
        # 'ACH C- …' / 'NACH CR …' credits are NOT always dividends
        if re.search(r"\bINT\b|INTEREST|\bINT\.", up):
            return interest_kind(up) if _INT_FD_RE.search(up) else INT_OTHER
        if re.search(r"REDEMP|REDEEM|\bMF\b|MUTUAL|\bAMC\b", up):
            return "Mutual Fund Redemption"
        if re.search(r"REFUND", up):
            return "Refund / Reversal"
        if re.search(r"SALARY|\bSAL\b", up):
            return "Salary Income"
        if re.search(r"PENSION|ANNUITY", up):
            return "Pension Income"
        if re.search(r"SUBSIDY|KISAN|\bDBT\b|SCHOLARSHIP", up):
            return "Government Subsidy Received"
        return ACH_UNKNOWN
    return nature


# ---- reversals: a payment that came back (or a receipt that was taken back) -----
REVERSALS = "Reversals"
_REV_WORDS = re.compile(r"\bREV\b|REVERSAL|REVERSED|\bREVERSE\b|\bRVSL\b|\bRET\b|\bRETURN(?:ED)?\b|\bRTN\b|\bRTRN\b|"
                        r"\bFAILED\b|\bFAILURE\b|CHARGEBACK|CHARGE\s+BACK|\bCHGBK\b|\bBOUNCED?\b|UNSUCCESSFUL|"
                        r"\bDECLINED\b|\bREJECT(?:ED)?\b|\bUNPAID\b")
_REV_STRONG = re.compile(r"\bREV\b|REVERSAL|REVERSED|\bRVSL\b|CHARGEBACK|CHARGE\s+BACK")
_REV_EXCLUDE = re.compile(r"\bCHGS?\b|\bCHARGES?\b(?!\s*BACK)|\bCHRGS?\b|\bFEES?\b|\bGST\b|PENALTY|COMMISSION|"
                          r"TAX\s*RETURN|\bITR\b|RETURN\s*GIFT|LOAN\s*RETURN|RETURN(?:ED)?\s*(?:BY|TO|OF\s*LOAN)\b|"
                          r"\bRETURN\s*B\b")
# wording the BANK uses for a reversal (a client's own remark such as
# 'return' on a UPI transfer is not enough on its own)
_REV_BANK = re.compile(r"\bREV\b|REVERSAL|REVERSED|\bRVSL|CHARGEBACK|CHARGE\s+BACK|\bCHGBK\b|\bFAILED\b|UNSUCCESSFUL|"
                       r"\bDECLINED\b|\bREJECT(?:ED)?\b|\bBOUNCED?\b|\bUPIRET\b|"
                       r"(?:NEFT|IMPS|RTGS|UPI|ACH|NACH|ECS|CHQ|CHEQUE|INW|OUTW)\W*(?:RET|RETURN|RTN|RTRN)\b")
# a business / payment gateway on the other side (a person paying back the
# same amount is a repayment, not a reversal)
_MERCHANT_RE = re.compile(r"\bLTD\b|LIMITED|LIMITE\b|\bPVT\b|PRIVATE|BILLDESK|RAZORPAY|\bPAYU\b|CCAVENUE|CASHFREE|"
                          r"SECURITIES|INSURANCE|SERVICES|TECHNOLOGIES|VENTURES|ENTERPRISES?|\bLLP\b|\bP2M\b|MERCHANT|"
                          r"TRADERS|INDUSTRIES|SOLUTIONS|\bCORP")
_REV_STOP = NAME_STOP | {"REV", "REVERSAL", "REVERSED", "RETURN", "RETURNED", "FAILED", "REFUND", "BANK", "LTD",
                         "LIMITED", "PVT", "PRIVATE", "INDIA", "FROM", "WITH", "FOR", "THE", "AND"}


def _ensure_category(profile, d, name, nature):
    if name not in profile.category_names(d):
        lst = profile.categories(d)
        pos = next((i for i, c in enumerate(lst) if c["name"] == SUSPENSE), len(lst))
        lst.insert(pos, {"name": name, "nature": nature, "auto": True})


def apply_statement_rules(statements, profile):
    """Rules that need the whole statement, run after every row has its
    category (manual choices are never touched):
      1. Interest in a deposit (FD/TD) ledger is FD / TD interest.
      2. Reversals: a credit that gives back an earlier payment (failed UPI,
         returned NEFT, vendor reversal, ATM reversal, refund of the same
         amount) goes to its own 'Reversals' column, and so does the original
         payment it cancels — the two offset, so neither inflates expenses
         or income. The same for a receipt that is taken back (cheque return).
    Returns the number of rows marked as reversals."""
    mapper = CategoryMapper(profile)
    marked = 0
    used_dirs = set()
    for st in statements:
        rows = st.rows
        if not rows:
            continue
        # 1. deposit ledger -> FD / TD interest
        dep = sum(1 for r in rows if re.search(r"\bFD\b|\bTD\b|\bTDR\b|FIXED\s*DEP|TERM\s*DEP|DEPOSIT|\bRD\b|"
                                               r"RECURRING|MATURITY|RENEW|PRINCIPAL", str(r["narration"]).upper()))
        if dep >= 0.4 * len(rows):
            for r in rows:
                if not r.get("manual") and r.get("dir") == "C" and r.get("nature") == INT_SB:
                    cat, conf, _ = mapper.map(INT_FD, "C")
                    if cat == SUSPENSE or cat not in profile.category_names("C"):
                        _ensure_category(profile, "C", "FD / TD Interest", "Interest on fixed / term / recurring deposits")
                        cat = "FD / TD Interest" if "FD / TD Interest" in profile.category_names("C") else cat
                    r.update(nature=INT_FD, category=cat, rule=r.get("rule", "") + " — deposit statement: FD / TD interest")
        # 2. reversals
        ups = [str(r["narration"]).upper() for r in rows]
        def ref_nums(u):
            """Transaction-reference numbers in a narration: 8+ digits, but not
            a UPI handle ('9876543210@ybl') or a 10-digit mobile number -
            those name the PERSON, not one transaction."""
            u = re.sub(r"[\w.\-]*@[\w.\-]+", " ", u)
            return {t for t in re.findall(r"\d{8,}", u) if not re.fullmatch(r"[6-9]\d{9}", t)}

        tok_count = Counter(t for u in ups for t in ref_nums(u))
        common = {t for t, c in tok_count.items() if c > 3}      # own account no. etc.
        # words on many lines (the client's UPI id, 'PUNE', 'PHONE'…) link nothing
        wcount = Counter(w for u in ups for w in set(re.findall(r"[A-Z]{4,}", u)))
        common_w = {w for w, c in wcount.items() if c > 5}
        paired = set()

        def amount(r):
            return r["credit"] if r.get("dir") == "C" else r["debit"]

        def words(u):
            return {w for w in re.findall(r"[A-Z]{4,}", u) if w not in _REV_STOP and w not in common_w}

        def cashlike(i):
            nat = str(rows[i].get("nature") or "").lower()
            return "cash" in nat or bool(re.search(r"\bATM\b|CASH", ups[i]))

        def own_money(i):
            """Own-account / sweep / deposit movements are Contra or FD, never
            'reversals' (unless the bank itself says REV / REVERSAL)."""
            r = rows[i]
            if _REV_STRONG.search(ups[i]):
                return False
            nat = str(r.get("nature") or "").lower()
            return (nat.startswith("self transfer") or bool(re.search(r"sweep|fixed deposit|recurring deposit", nat))
                    or bool(re.search(r"SWEEP|\bFD\b|TERM\s*DEP|FIXED\s*DEP", ups[i]))
                    or category_role({"name": r.get("category", "")}) == "self")

        def mark(i, why, conf):
            nonlocal marked
            r = rows[i]
            r.update(category=REVERSALS, nature="Transaction Reversal", rule=why, confidence=conf)
            paired.add(i)
            used_dirs.add(r["dir"])
            marked += 1
        for i, r in enumerate(rows):
            if r.get("manual") or i in paired or not r.get("dir") or own_money(i):
                continue
            u = ups[i]
            d = r["dir"]
            amt = amount(r)
            if amt <= 0:
                continue
            excluded = bool(_REV_EXCLUDE.search(u))
            word = (bool(_REV_WORDS.search(u)) or r.get("nature") == "Transaction Reversal") and not excluded
            # an 'ACH D-' / 'NACH DR' (= auto-DEBIT) line that is a CREDIT is
            # the bank returning a debit (e.g. a school-fee mandate reversed)
            if d == "C" and re.search(r"\bN?ACH\s*-?\s*D[R\-]|\bECS\s*-?\s*DR?\b|\bSI\s*-?\s*DR\b", u):
                word = True
            refund = "REFUND" in u and not re.search(r"TAX|\bITD\b|\bCPC\b|INCOME", u)
            refs = ref_nums(u) - common
            wds = words(u)
            best, best_key = None, None
            for j in range(i - 1, -1, -1):
                o = rows[j]
                days = (r["date"] - o["date"]).days
                if days > 90:
                    break
                if j in paired or o.get("manual") or o.get("dir") in (None, d) or abs(amount(o) - amt) > 0.005:
                    continue
                if own_money(j):
                    continue
                ref_hit = len(refs & ref_nums(ups[j]))
                # cash in / cash out of the same amount is not a reversal
                # unless the bank links them by the same transaction number
                if (cashlike(i) or cashlike(j)) and not ref_hit:
                    continue
                score = 3 * ref_hit + len(wds & words(ups[j]))
                key = (score, -days)
                if best_key is None or key > best_key:
                    best, best_key = j, key
            kind = "payment" if d == "C" else "receipt"
            if best is not None:
                o = rows[best]
                score, days = best_key[0], -best_key[1]
                shared_ref = bool(refs & ref_nums(ups[best]))
                # No reversal wording: only the SAME transaction reference
                # (failed UPI / IMPS returned), or a business / merchant
                # sending back exactly what it was paid. A person paying back
                # the same amount is a repayment, not a reversal.
                _pn, is_person = extract_counterparty(r["narration"])
                merchant = bool(_MERCHANT_RE.search(u) or _MERCHANT_RE.search(ups[best]))
                silent = d == "C" and days <= 30 and (shared_ref or (score >= 2 and merchant and not is_person))
                # with a PERSON on the other side, a remark like 'return' is
                # the client's own note on a repayment: need the bank's
                # reversal wording (REV / RVSL / FAILED / NEFT RETURN …)
                bank_word = word and (bool(_REV_BANK.search(u)) or not is_person or shared_ref)
                strong_pair = (bank_word and (score > 0 or days <= 30)) or (refund and score > 0) or silent
                if strong_pair:
                    why = (f"Reversal: gives back the {kind} of Rs {fmt_inr(amt)} dated "
                           f"{o['date'].strftime('%d-%m-%Y')} ({days} day(s) earlier)")
                    mark(i, why, CONF_HIGH)
                    mark(best, f"Reversed: this {'payment' if d == 'C' else 'receipt'} came back on "
                               f"{r['date'].strftime('%d-%m-%Y')} — it offsets the entry in the other Reversals column",
                         CONF_HIGH)
                    continue
            if word and _REV_BANK.search(u) and (d == "C" or _REV_STRONG.search(u)):
                mark(i, f"Reversal / return wording in the narration (the original {kind} is not in this "
                        "statement period)", CONF_MED)
    for d in used_dirs:
        _ensure_category(profile, d, REVERSALS,
                         "Reversed / returned / failed transactions and the original entry they cancel")
    match_own_transfers(statements, profile)
    return marked


def _txn_refs(u):
    """Transaction reference numbers (8+ digits) in a narration, leaving out
    UPI handles and 10-digit mobile numbers (those identify a person)."""
    u = re.sub(r"[\w.\-]*@[\w.\-]+", " ", u)
    return {t for t in re.findall(r"\d{8,}", u) if not re.fullmatch(r"[6-9]\d{9}", t)}


def match_own_transfers(statements, profile):
    """Contra by evidence: money that leaves one of the uploaded accounts and
    arrives in ANOTHER uploaded account is an own transfer, whatever the
    narration says. Pairs are matched on
      - the same transaction reference on both sides (IMPS / UPI / NEFT ref), or
      - the same amount (Rs 1,000 or more) within 2 days, when it is the only
        possible match both ways and neither side names an outside party
        (it is in Contra, Friends & Family or Suspense, or only a name).
    Both entries then go to Contra, so they cancel in the Summary. Manual
    choices and reversals are never touched. Returns the number of rows set."""
    if len(statements) < 2:
        return 0
    contra = {}
    for d in ("C", "D"):
        name = next((c["name"] for c in profile.categories(d) if category_role(c) == "self"), None)
        contra[d] = name or "Contra (Own A/c)"
    sd = SelfDetector(profile)

    def flex(r):
        """No outside party named: already Contra, or a Suspense line with no
        name, or a name that is the client's own."""
        if category_role({"name": r.get("category", "")}) == "self":
            return True
        nm = str(r.get("name") or "")
        if nm:
            return sd.name_is_self(nm)
        return r.get("category") == SUSPENSE
    items = []          # (stmt index, row)
    for si, st in enumerate(statements):
        for r in st.rows:
            if r.get("manual") or r.get("category") == REVERSALS or not r.get("dir"):
                continue
            items.append((si, r))
    credits = defaultdict(list)
    for si, r in items:
        if r["dir"] == "C" and r["credit"] > 0:
            credits[round(r["credit"], 2)].append((si, r))
    used, n = set(), 0
    plans = []
    for si, r in items:
        if r["dir"] != "D" or r["debit"] <= 0:
            continue
        refs = _txn_refs(str(r["narration"]).upper())
        cands = []
        for sj, c in credits.get(round(r["debit"], 2), []):
            if sj == si or id(c) in used:
                continue
            days = (c["date"] - r["date"]).days
            if not -1 <= days <= 3:
                continue
            shared = bool(refs & _txn_refs(str(c["narration"]).upper()))
            cands.append((not shared, abs(days), sj, c, shared))
        if not cands:
            continue
        cands.sort(key=lambda t: (t[0], t[1]))
        _ns, days, sj, c, shared = cands[0]
        if not shared:
            if r["debit"] < 1000 or days > 2 or len(cands) > 1 or not (flex(r) and flex(c)):
                continue
            # the credit must not have another equally good debit
            rivals = [x for sx, x in items if x is not r and x["dir"] == "D" and sx != sj
                      and abs(x["debit"] - c["credit"]) < 0.005 and abs((c["date"] - x["date"]).days) <= 2]
            if rivals:
                continue
        used.add(id(c))
        plans.append((si, r, sj, c, shared))
    for si, r, sj, c, shared in plans:
        how = "same transaction reference" if shared else "same amount within 2 days"
        for row, here, there, d in ((r, si, sj, "D"), (c, sj, si, "C")):
            if category_role({"name": row.get("category", "")}) == "self":
                continue
            _ensure_category(profile, d, contra[d], "Transfers between the client's own accounts")
            other = statements[there].label
            row.update(category=contra[d], nature="Self Transfer (Inter-Account)", confidence=CONF_HIGH,
                       rule=f"Own transfer: the other side is in '{other}' ({how})")
            n += 1
    return n


class CategorisationEngine:
    def __init__(self, profile):
        self.profile = profile
        self.matcher = GuideMatcher()
        self.selfdet = SelfDetector(profile)
        self.mapper = CategoryMapper(profile)
        self.cur_acct = ""         # account of the statement being read
        self.cur_joint = []        # its joint holders' names (word lists)
        self.learned = []
        for lr in profile.learned_rules:
            key = str(lr.get("key", "")).strip()
            if not key:
                continue
            try:
                self.learned.append((GuideRule.compile_keyword(key.upper()), lr))
            except re.error:
                continue

    @staticmethod
    def direction(row):
        if row["debit"] > 0 and row["debit"] >= row["credit"]:
            return "D"
        if row["credit"] > 0:
            return "C"
        return "D" if row.get("_dr_cell") else "C"

    def categorise_row(self, row):
        """Fill category / nature / rule / confidence / name for one row
        (unless staff already set it manually)."""
        if row.get("manual"):
            return row
        d = self.direction(row)
        narr = row["narration"]
        up = str(narr).upper()
        norm = normalise_narration(narr)
        names = self.profile.category_names(d)
        res = self._decide(d, narr, up, norm, names)
        cat, nature, rule, conf, pname = res
        # Interest split (SB / FD-TD / other) and ACH credits that are not
        # dividends: the guide gives one nature, the narration decides.
        if d == "C" and not rule.startswith(("Learned", "Category name")) and nature != "Self Transfer (Inter-Account)":
            new = refine_credit_nature(nature, up)
            if new != nature:
                nature = new
                if new == ACH_UNKNOWN:
                    cat, conf = SUSPENSE, CONF_SUSP
                    rule += (" — ACH/NACH credit without 'dividend' in the narration: it may be a dividend, "
                             "interest, refund, redemption or subsidy; please check")
                else:
                    cat, conf, _how = self.mapper.map(new, d)
        if cat not in names:                 # absolute safety net
            cat, conf = SUSPENSE, CONF_SUSP
        row.update(category=cat, nature=nature, rule=rule, confidence=conf, name=pname or "", dir=d)
        return row

    def _decide(self, d, narr, up, norm, names):
        # 0. learned client rules
        for rx, lr in self.learned:
            if lr.get("dir") in (d, "B", None) and lr.get("category") in names and rx.search(norm):
                return lr["category"], lr.get("nature") or "Learned rule", f"Learned rule: '{lr['key']}'", CONF_HIGH, ""
        m = self.matcher.match(norm, d)
        best = m["best"]
        guide_no = best[0].no if best else None
        # 2. own account / own name -> contra, but only when the money came
        #    FROM (credit) or went TO (debit) the client's own account. A
        #    salary / fee / refund paid TO the client also prints the
        #    client's name, as beneficiary: that is income, not contra.
        hit = self.selfdet.check(up, self.cur_acct)
        if hit and hit[0].startswith("Client name"):
            own, other = self.own_name_is_party(narr, up, d)
            if not own:
                hit = None
        # Many banks print the client's OWN account number on ATM, interest,
        # charges and FD lines ('ATM:4000…/520100011112222'). When a specific
        # guide rule explains the line, the account number does not make it a
        # contra entry.
        if hit and "account" in hit[0].lower() and best and best[0].kind == S and best[2] >= 0:
            hit = None
        if hit and not (guide_no in BANK_INTERNAL_RULES):
            reason, conf = hit
            cat = self.mapper.role_category(d, "self") or self._self_by_mapping(d)
            if cat:
                return cat, "Self Transfer (Inter-Account)", reason, conf, ""
            return SUSPENSE, "Self Transfer (Inter-Account)", reason + " (no Contra/Self category)", CONF_SUSP, ""
        # 3. guide SELF rows ('SELF', 'SELF TRANSFER', 'OWN A/C' …)
        if best and best[0].kind == SELF:
            # 'SELF 10000001' (a cheque made out to SELF, no transfer
            # channel) = cash withdrawn by the account holder
            if d == "D" and not TRANSFER_CHANNEL_RE.search(up) and \
                    re.match(r"\s*(?:BY\s+|TO\s+|CHQ\s*(?:PAID\s*)?(?:TO\s*)?|CHEQUE\s*(?:TO\s*)?)?SELF\b", up) and \
                    re.search(r"\d{5,}", up):
                cat, conf, how = self.mapper.map("Cash Withdrawal", d)
                return cat, "Cash Withdrawal", "Cheque to SELF = cash withdrawn by the account holder", conf, ""
            # 'credit card … /Self': paying one's own card bill
            if d == "D" and re.search(r"CREDIT\s*CAR|CREDITCARD|\bCC\s*(?:BILL|PAY|PMT)", up):
                cat, conf, how = self.mapper.map("Credit Card Payment", d)
                return cat, "Credit Card Payment", "Credit card bill (remark 'Self')", conf, ""
            other = self.other_party(narr, up, d)
            if other and not self.is_own_party(other):
                # remark says SELF but the money went to / came from
                # someone else (e.g. 'ORBIT WEB SERVICES LLP … SELF
                # TRANSFER'): treat it by that party, not as Contra
                res = self._decide_by_party(d, narr, up, norm, names, {"best": None, "channel": m["channel"]}, None, None)
                return (res[0], res[1], res[2] + f" — remark says '{best[1]}', but the other party is "
                        f"'{other}', so it is not treated as an own-account transfer", res[3], res[4])
            nature = best[0].nature_for(d)
            cat, conf, how = self.mapper.map(nature, d)
            return cat, nature, f"{best[0].label}: '{best[1]}'", conf, ""
        return self._decide_by_party(d, narr, up, norm, names, m, best, guide_no)

    def _decide_by_party(self, d, narr, up, norm, names, m, best, guide_no):
        """Steps 4-8: category name, guide keyword, counterparty, channel."""
        # 4. entity category named in narration
        if not (best and guide_no in BANK_INTERNAL_RULES):
            ent = self.mapper.entity_hit(norm, d)
            if ent:
                nature = best[0].nature_for(d) if best else ent
                return ent, nature, f"Category name '{ent}' found in narration", CONF_HIGH, ""
        # 5. guide match
        if best:
            rule, kw, prio = best
            nature = rule.nature_for(d)
            cat, conf, how = self.mapper.map(nature, d)
            if prio < 0 and conf == CONF_HIGH and "user" not in how:
                conf = CONF_MED
            # A generic keyword with a clear person name -> treat as person
            if not (prio < 0 and self._person_first(narr)):
                return cat, nature, f"{rule.label}: '{kw}' ({how})", conf, ""
        # 6. person / beneficiary name only
        pname, is_person = extract_counterparty(narr)
        other = self.other_party(narr, up, d)
        merchant = bool(_MERCHANT_PAY_RE.search(up))
        # The party that matters is the OTHER side: the sender of a credit,
        # the payee of a debit. The first name in a narration can be the
        # client (as beneficiary, 'NEFT CR-…-ACME DESIGN-SIDDHARTH…', or as
        # sender, 'From:rohan-1@…/To:paytmqr…@ptys').
        if other and not self.is_own_party(other) and (not pname or self.is_own_party(pname)
                                                       or other.upper() != pname.upper()):
            vpa = "@" in other or re.fullmatch(r"[A-Z0-9.\-_]+", other.replace(" ", "")) and re.search(r"\d", other)
            words = [w.strip(".'") for w in re.findall(r"[A-Z&.']+", other.upper()) if w.strip(".'") not in NAME_STOP]
            if vpa:
                merchant = merchant or bool(re.match(r"\s*(?:PAYTMQR|Q\d{6,}|BHARATPE|MAB\.|.*\.(?:PAYU|RZP|RAZORPAY))", other.upper()))
                if not pname or self.is_own_party(pname):
                    pname, is_person = re.sub(r"@.*$", "", other).strip(), not merchant
            elif words:
                pname = " ".join(words)
                is_person = not (set(words) & COMPANY_WORDS) and not merchant
        if pname and merchant:
            is_person = False
        if pname:
            if self.is_own_party(pname) and (not other or self.is_own_party(other)):
                cat = self.mapper.role_category(d, "self")
                if cat:
                    return cat, "Self Transfer (Inter-Account)", f"Counterparty '{pname}' = client name", CONF_HIGH, pname
            if is_person:
                fam = self.mapper.role_category(d, "family")
                byname = self.mapper.best_by_name(pname, d)
                if byname:
                    return byname, pname, f"Guide #155: name '{pname}' ~ category", CONF_MED, pname
                if fam:
                    return fam, pname, "Guide #155/#179: person name only -> Friends & Family", CONF_MED, pname
                return SUSPENSE, pname, "Guide #155/#179: person name only (no Friends & Family category)", CONF_SUSP, pname
            byname = self.mapper.best_by_name(pname, d)
            if byname:
                return byname, pname, f"Guide #152: beneficiary '{pname}' ~ category", CONF_MED, pname
            # a payment to a shop / merchant QR / payment gateway, with no
            # other clue: a small day-to-day expense (larger ones stay in
            # Suspense for staff to check)
            amt = 0.0
            if d == "D" and merchant:
                cat, conf, how = self.mapper.map(MERCHANT_NATURE, d)
                if cat != SUSPENSE:
                    return cat, MERCHANT_NATURE, (f"Payment to a shop / merchant ('{pname}') with no other "
                                                  "detail"), CONF_LOW, pname
            return SUSPENSE, pname, f"Guide #152: beneficiary '{pname}' not a client category", CONF_SUSP, pname
        # 7. channel-only rules
        chan = m["channel"]
        if chan:
            nature = chan[0].nature_for(d)
            cat, conf, how = self.mapper.map(nature, d)
            if conf in (CONF_HIGH, CONF_MED) and "user" not in how:
                conf = CONF_LOW
            return cat, nature, f"{chan[0].label}: '{chan[1]}' ({how})", conf, ""
        # 8. Suspense
        if not has_readable_words(narr):
            return SUSPENSE, "Suspense", "Guide #181: only codes / reference numbers", CONF_SUSP, ""
        return SUSPENSE, "Unidentified", "No rule matched", CONF_SUSP, ""

    def _person_first(self, narr):
        name, is_person = extract_counterparty(narr)
        return bool(name and is_person)

    def _self_by_mapping(self, d):
        cat, _ = self.mapper.suggest("Self Transfer (Inter-Account)", d)
        return cat

    def set_statement(self, st):
        """Tell the engine whose statement the next rows belong to: its own
        account number (not a contra sign by itself) and its joint holders
        (money to / from a joint holder of the same account is Contra)."""
        ident = statement_identity(st)
        self.cur_acct = re.sub(r"\D", "", str(getattr(st, "account_no", None) or ident.get("account") or ""))
        self.cur_joint = []
        for nm in re.split(r",|&|\bAND\b", str(ident.get("joint") or "").upper()):
            toks = [t for t in re.findall(r"[A-Z]+", nm) if t not in SelfDetector.TITLES and len(t) >= 2]
            if len(toks) >= 2:
                self.cur_joint.append(toks)

    # Formats that say WHO the other party is, by direction. HDFC:
    # 'NEFT CR-<IFSC>-<SENDER>-<BENEFICIARY>-<ref>' / 'NEFT DR-<IFSC>-<PAYEE>-…'
    _NEFT_PARTY_RE = re.compile(r"^\s*(?:NEFT|RTGS|IMPS)\s*(?:CR|DR)\s*-\s*[A-Z]{4}0[A-Z0-9]{6}\s*-\s*([^-]{3,})-")
    _UPI_FROM_TO_RE = re.compile(r"FROM:\s*([^/]+)/TO:\s*([^/]+)")

    def other_party(self, narr, up, d):
        """The OTHER side of the entry: the sender of a credit, the payee of
        a debit (None when the narration does not say)."""
        m = self._NEFT_PARTY_RE.search(up)
        if m:
            return m.group(1).strip(" .")
        m = self._UPI_FROM_TO_RE.search(up)
        if m:
            who = m.group(1) if d == "C" else m.group(2)
            return re.sub(r"[-.]?\d*@.*$", "", who).strip() or None
        # Axis: 'UPI/P2A/<ref>/<NAME>/<remark>/<bank>'
        m = re.match(r"\s*UPI/P2[AM]/\d+/([^/]+)/", up)
        if m and not re.fullmatch(r"[\d\s]+", m.group(1)):
            return m.group(1).strip()
        # ICICI: 'UPI/<NAME or VPA>/<VPA or account>/<remark>/<bank>/…'
        m = re.match(r"\s*UPI/([^/]+)/", up)
        if m and not re.fullmatch(r"[\d\s]+|P2[AM]", m.group(1).strip()):
            return m.group(1).strip()
        name, _p = extract_counterparty(narr)
        if name and re.search(r"\b(?:OWN|SELF|MONEY)\b", name):
            return None                   # 'RECEIVED MONEY FROM OWN A/C' is not a name
        return name

    def is_own_party(self, name):
        """The client him/herself. A joint holder or spouse is a separate
        person: money from / to them is not an own-account transfer (the
        workbook shows it under its own head, e.g. 'Wife')."""
        return self.selfdet.name_is_self(name)

    def own_name_is_party(self, narr, up, d):
        """The client's name is printed in the narration. Is the client the
        OTHER party too (own transfer), or just the receiver / payer of
        the entry (income from / payment to an outside party)?"""
        other = self.other_party(narr, up, d)
        if other and not self.is_own_party(other):
            return False, other
        # 'DONATION FRM SAVITRI IYER' on a debit: the client is the sender of
        # every debit, so the name after FROM / BY says nothing
        strip = r"\b(?:FRM|FROM|BY)\b[\s:]*[A-Z][A-Z .]{2,40}" if d == "D" else r"\b(?:TO|BENEFICIARY)\b[\s:]*[A-Z][A-Z .]{2,40}"
        stripped = re.sub(strip, " ", up)
        if stripped != up and not self.selfdet.check(stripped, self.cur_acct):
            return False, other
        return True, other

    def categorise_statement(self, st, progress=None):
        self.set_statement(st)
        n = len(st.rows)
        for i, r in enumerate(st.rows):
            self.categorise_row(r)
            if progress and i % 200 == 0:
                progress(i / max(1, n), f"Categorising {st.label}: {i}/{n}")
        return st


# =============================================================================
# §6B  AUTO CATEGORIES — built from the client's own transactions
# =============================================================================
# In "Auto" mode (the default for a new client) the app does NOT start from a
# fixed list. It reads every statement, works out the nature of each entry
# with the Master Narration Guide, and then builds the client's category
# list from what is actually there:
#   1. Natures are grouped into standard heads (the guide has ~150 natures;
#      a summary needs ~10-25 heads). Only heads that occur are created.
#   2. Counterparties that recur and carry real money (a business the client
#      deals with, a tenant, a family member paid every month…) get their OWN
#      category, named after them — like "Navkiran" / "Lotus Jewellers" in the
#      finished workbooks.
#   3. Categories the user created / renamed by hand, and those used by learned
#      rules or by the Nature->Category table, are always kept.
# The result is stored in the client profile (receipt/payment categories +
# auto nature map), so it can be edited on the Client & Categories page and
# is reused next year. Each bank sheet then shows only the categories that
# occur in THAT statement (see write_bank_sheet).

CATEGORY_MODE_AUTO = "auto"
CATEGORY_MODE_MANUAL = "manual"

# (head, description, regex on the guide nature). First match wins.
AUTO_RECEIPT_HEADS = [
    ("Contra (Own A/c)", "Transfers received from the client's own other bank account", r"self transfer"),
    ("Salary & Pension", "Salary, bonus, arrears, pension and retirement benefits", r"salary|pension|retirement"),
    ("Business / Professional Receipts", "Fees, business and commission income", r"business income|professional income|commission"),
    ("Rent Received", "Rent received from tenants", r"rent"),
    # Interest is NOT clubbed: savings-bank interest, deposit (FD / TD / RD)
    # interest and other interest (SCSS, bonds, NSC, IT-refund…) are separate.
    ("Savings Bank Interest", "Interest credited on the savings / current account", r"savings bank interest"),
    ("FD / TD Interest", "Interest on fixed / term / recurring deposits (incl. sweep FDs)", r"fd / td interest"),
    ("Other Interest", "Interest on SCSS, bonds, NSC, income-tax refund and other interest", r"interest"),
    ("Dividend Received", "Dividends from shares / mutual funds", r"dividend"),
    ("Share Trading / Broker Payout", "Payouts from stock broker / demat / trading account", r"stock|trading"),
    ("Mutual Fund Redemption", "Mutual fund redemptions", r"mutual fund"),
    ("FD / Sweep Redemption", "Fixed deposit / auto-sweep / chit maturity credited back", r"\bfd\b|sweep|fixed deposit|chit"),
    ("Income Tax Refund", "Income-tax refund", r"tax refund"),
    ("Refunds & Cashback", "Merchant refunds and cashback (reversed payments have their own 'Reversals' column)", r"refund|cashback"),
    ("Insurance Claim / Maturity", "Insurance claims and maturities", r"insurance"),
    ("Loan Received", "Loans received / disbursed", r"loan"),
    ("Deposits / Advances Received", "Security deposits / advances received", r"deposit received|advance received|deposit / advance"),
    ("Cash Deposit", "Cash deposited at branch / CDM", r"cash deposit"),
    ("Govt Subsidy / Scholarship", "Government subsidy, scholarship, fellowship", r"subsidy|scholarship"),
    ("Friends & Family", "Money received from individual persons (friends / relatives)", r"gift|person name"),
]
AUTO_PAYMENT_HEADS = [
    ("Contra (Own A/c)", "Transfers to the client's own other bank account", r"self transfer"),
    ("Share Trading / Investment", "Stock broker / demat / equity / crypto investments and brokerage", r"stock|equity|brokerage|crypto"),
    ("Mutual Fund / SIP", "Mutual fund lump-sum and SIP investments", r"mutual fund"),
    ("FD / RD / Savings Schemes", "Fixed / recurring deposits, sweep, PPF, NPS, Post Office, Sukanya, chit", r"fixed deposit|sweep|recurring deposit|ppf|nps|post office|sukanya|chit"),
    ("Gold / Jewellery", "Gold and jewellery purchases / investments", r"gold investment|jewellery"),
    ("Credit Card Payment", "Credit card bill payments (incl. CRED)", r"credit card|cred payment"),
    ("Loan EMI & Interest", "Loan EMIs, repayments, loan / OD interest and auto-debits", r"emi|loan repayment|interest expense|auto-debit|loan charges"),
    ("Insurance Premium", "Life / health / vehicle / home insurance premiums", r"insurance"),
    ("Rent Paid", "Rent paid for residence / office", r"rent"),
    ("Society Maintenance", "Housing society maintenance", r"society"),
    ("Electricity, Gas & Water", "Electricity, piped / LPG gas and water bills", r"electricity|gas|water|utility"),
    ("Mobile, Internet & DTH", "Mobile, broadband and DTH / cable bills", r"mobile|internet|dth|cable"),
    ("Subscriptions & Software", "OTT, software and cloud subscriptions", r"ott|software|subscription|hosting"),
    ("Income Tax & Other Taxes", "Advance / self-assessment tax, GST, professional / property tax", r"tax(?! refund)|gst"),
    ("Food & Grocery", "Food, restaurants, grocery and online delivery", r"food"),
    ("Business Expenses", "Business purchases, staff salary, marketing, courier, printing", r"business|marketing|printing|courier|employee|it / hosting"),
    ("Shopping", "Online / POS shopping, electronics, furniture", r"shopping|pos|electronics|furniture"),
    ("Travel & Fuel", "Travel, hotels, fuel, parking, relocation", r"travel|fuel|hotel|parking|relocation"),
    ("Medical & Health", "Doctor, hospital, pharmacy, fitness", r"medical|doctor|health"),
    ("Education", "School / college / coaching / child-care fees", r"education|child care"),
    ("Professional & Legal Fees", "CA / legal fees, stamp duty, government fees", r"professional fee|legal|stamp|government fee|government services|license"),
    ("Property Purchase", "Property booking / purchase payments", r"property purchase"),
    ("Home & Personal", "Home repair / services / improvement, vehicle upkeep, pets, personal", r"home|personal|pet|vehicle"),
    ("Donations & Religious", "Donations, charity, religious offerings", r"donation|religious|relief"),
    ("Celebrations & Gifts", "Wedding / celebration, flowers, photography", r"wedding|flowers|photography"),
    ("Cash Withdrawal", "Cash withdrawn at ATM / branch", r"cash withdrawal"),
    ("Bank Charges", "Bank charges, penalties and fines", r"bank charges|penalty|fine"),
    ("Deposits / Advances Given", "Security deposits / advances paid", r"deposit given|advance given|deposit / advance"),
    ("Friends & Family", "Money paid to individual persons (friends / relatives)", r"gift|person name"),
]
AUTO_MISC = {"C": ("Misc Receipts", "Small identifiable credits that don't fit any other head"),
             "D": ("Misc Expenses", "Small identifiable expenses that don't fit any other head")}


def auto_head_for(nature, direction):
    """Guide nature -> standard head (name, description)."""
    n = str(nature or "").lower()
    for name, desc, rx in (AUTO_RECEIPT_HEADS if direction == "C" else AUTO_PAYMENT_HEADS):
        if re.search(rx, n):
            return name, desc
    return AUTO_MISC[direction]


def _all_auto_categories(direction):
    heads = AUTO_RECEIPT_HEADS if direction == "C" else AUTO_PAYMENT_HEADS
    out = [{"name": n, "nature": d} for n, d, _ in heads]
    out.append({"name": AUTO_MISC[direction][0], "nature": AUTO_MISC[direction][1]})
    out.append({"name": SUSPENSE, "nature": "Entries that cannot be identified from the narration"})
    return out


# Natures the engine sets itself (not in the guide table): the interest split.
EXTRA_NATURES = {"C": ["Savings Bank Interest", "FD / TD Interest", "Other Interest Income"],
                 "D": ["Shop / Merchant Payment (UPI QR / gateway)"]}


def _all_guide_natures(direction):
    out = set(EXTRA_NATURES.get(direction, []))
    for r in GUIDE_RULES:
        if r.applies_to(direction):
            out.add(r.nature_for(direction))
    return out


def _entity_display_name(name):
    words = [w for w in name.split() if w not in NAME_STOP]
    txt = " ".join(words) or name
    return " ".join(w if (w in LEGAL_SUFFIX or len(w) <= 3 and w.isupper() and w in COMPANY_WORDS) else w.capitalize()
                    for w in txt.split())


def auto_build_categories(statements, profile, min_count=3, min_share=0.01, min_amount=25000, max_entities=10):
    """Build the client's categories from the transactions (Auto mode).
    Returns a short report dict (for the status bar / tests)."""
    # Pass 1: categorise against ALL standard heads to learn each entry's nature.
    probe = ClientProfile()
    probe.client_name, probe.fy = profile.client_name, profile.fy
    probe.own_accounts, probe.name_variations = list(profile.own_accounts), list(profile.name_variations)
    probe.learned_rules = []
    probe.receipt_categories = _all_auto_categories("C")
    probe.payment_categories = _all_auto_categories("D")
    for d in ("C", "D"):
        for nat in _all_guide_natures(d):
            probe.nature_map[d][nat] = auto_head_for(nat, d)[0]
    eng = CategorisationEngine(probe)
    used = {"C": defaultdict(int), "D": defaultdict(int)}
    parties = {"C": defaultdict(lambda: [0, 0.0, set()]), "D": defaultdict(lambda: [0, 0.0, set()])}
    side_total = {"C": 0.0, "D": 0.0}
    manual_cats = set()
    for st in statements:
        eng.set_statement(st)
        for r0 in st.rows:
            if r0.get("manual") and r0.get("category"):
                manual_cats.add(r0["category"])     # staff's own choice: keep that category
            r = eng.categorise_row(dict(r0, manual=False))
            d = r["dir"]
            amt = r["credit"] if d == "C" else r["debit"]
            side_total[d] += amt
            used[d][r["category"]] += 1
            # counterparty-only entries (persons / companies named in the narration)
            pname = r.get("name") or ""
            if pname and category_role({"name": r["category"]}) != "self":
                key = re.sub(r"\s+", " ", pname.upper()).strip()
                p = parties[d][key]
                p[0] += 1
                p[1] += amt
                p[2].add(r["category"])
    # Pass 2: assemble the list.
    report = {}
    keep_names = {lr.get("category") for lr in profile.learned_rules} | manual_cats
    for d in ("C", "D"):
        keep_names |= set(profile.nature_map.get(d, {}).values())
    for d in ("C", "D"):
        cats = []
        for c in _all_auto_categories(d):
            if c["name"] == SUSPENSE or used[d].get(c["name"]):
                cats.append(dict(c, auto=True))
        # significant recurring counterparties -> own category
        ents = []
        for key, (cnt, amt, _cats) in parties[d].items():
            # recurring AND material — or very regular (e.g. a monthly annuity)
            if (cnt >= min_count and amt >= max(min_amount, min_share * side_total[d])) or (cnt >= 6 and amt >= 5000):
                ents.append((amt, key))
        ents.sort(reverse=True)
        names_now = {c["name"].lower() for c in cats}
        added_ents = []
        head_words = {w.lower() for c in cats for w in re.findall(r"[A-Za-z]+", c["name"])} | {
            "contra", "self", "own", "transfer", "payment", "received", "money", "paying", "bil", "bill",
            "mandate", "nach", "ach", "autopay", "spay", "sent", "standing", "instruction"}
        # The client's own name words: 'Sai Rohan', 'Rohananil', 'Nemehta'
        # (client / same-surname family) stay in Contra or Friends & Family.
        own_words = {w.lower() for n in [profile.client_name] + list(profile.name_variations)
                     for w in re.findall(r"[A-Za-z]{4,}", str(n))}
        taken = []                      # squashed names already used (to merge near-duplicates)
        for amt, key in ents:
            if len(added_ents) >= max_entities:
                break
            nm = _entity_display_name(key)
            words = nm.split()
            squashed = re.sub(r"[^a-z]", "", nm.lower())
            # not a real name: too short, a glued phrase, or a head / channel word
            if len(squashed) < 4 or (len(words) == 1 and len(squashed) > 12):
                continue
            if all(w.lower() in head_words for w in words):
                continue
            # (also a cut-off surname: 'Meenakshi Banerje' ~ 'Banerjee')
            if any(o in squashed or (len(o) >= 8 and o[:8] in squashed) for o in own_words):
                continue
            # banks cut names at ~20 letters ('Sunrise Dairy Farms Pr'): drop
            # the broken last word
            if len(key) >= 19 and len(words) > 2 and len(words[-1]) <= 5:
                nm = " ".join(words[:-1])
                words = nm.split()
            if len(words) == 1 and len(squashed) < 5:
                continue
            # 'Example International Pri' -> drop a cut-off 'Pri'/'Pvt'/'Limi'
            if len(words) > 1 and any(s.startswith(words[-1].upper()) for s in ("PRIVATE", "PVT", "LIMITED", "LTD")):
                nm = " ".join(words[:-1])
            # 'Nehamehta' / 'Nemehta' next to 'Neha Mehta' -> one category
            if any(difflib.SequenceMatcher(None, squashed, t).ratio() >= 0.8 or squashed in t or t in squashed
                   for t in taken):
                continue
            if nm.lower() in names_now:
                continue
            taken.append(squashed)
            kind = "Receipts from" if d == "C" else "Payments to"
            cats.insert(max(0, len(cats) - 2), {"name": nm, "nature": f"{kind} {nm} (recurring counterparty)", "auto": True,
                                                "entity": True})
            names_now.add(nm.lower())
            added_ents.append(nm)
        # categories the user made by hand / that rules point to
        for c in profile.categories(d):
            if c["name"].lower() in names_now:
                continue
            if c.get("custom") or c["name"] in keep_names:
                cats.insert(max(0, len(cats) - 2), dict(c))
                names_now.add(c["name"].lower())
        if d == "C":
            profile.receipt_categories = cats
        else:
            profile.payment_categories = cats
        profile.auto_nature_map[d] = {nat: auto_head_for(nat, d)[0] for nat in _all_guide_natures(d)}
        report[d] = {"heads": [c["name"] for c in cats], "entities": added_ents}
    profile.ensure_suspense()
    return report


def nature_mapping_table(statements, profile, engine=None):
    """Rows for the editable Nature -> Category table: every guide nature that
    occurs in the data (plus any saved user choices)."""
    engine = engine or CategorisationEngine(profile)
    seen = OrderedDict()
    for st in statements:
        for r in st.rows:
            nat, d = r.get("nature"), r.get("dir")
            if not nat or not d:
                continue
            if nat in NATURE_HINTS or nat in profile.nature_map.get(d, {}):
                seen.setdefault((nat, d), 0)
                seen[(nat, d)] += 1
    for d in ("C", "D"):
        for nat in profile.nature_map.get(d, {}):
            seen.setdefault((nat, d), 0)
    out = []
    for (nat, d), cnt in seen.items():
        user = profile.nature_map.get(d, {}).get(nat)
        if user:
            out.append({"nature": nat, "dir": d, "category": user, "source": "user", "count": cnt})
        else:
            cat, conf, how = engine.mapper.map(nat, d)
            out.append({"nature": nat, "dir": d, "category": cat, "source": "auto", "count": cnt})
    return out


# =============================================================================
# §7  VERIFICATION  (Step 8, computed in Python on the real numbers)
# =============================================================================
def verify_statement(st, profile):
    """Return list of check dicts: name, ok, detail, diff, rows(list of idx)."""
    checks = []
    tot_cr = round(sum(r["credit"] for r in st.rows), 2)
    tot_dr = round(sum(r["debit"] for r in st.rows), 2)
    rcats = set(profile.category_names("C"))
    pcats = set(profile.category_names("D"))
    rec = round(sum(r["credit"] for r in st.rows if r.get("dir") == "C" and r.get("category") in rcats), 2)
    pay = round(sum(r["debit"] for r in st.rows if r.get("dir") == "D" and r.get("category") in pcats), 2)
    # rows whose amount did not land in a category of the right side
    bad_c = [i for i, r in enumerate(st.rows) if r["credit"] and not (r.get("dir") == "C" and r.get("category") in rcats)]
    bad_d = [i for i, r in enumerate(st.rows) if r["debit"] and not (r.get("dir") == "D" and r.get("category") in pcats)]
    checks.append(dict(name="Total Credits = Sum of Receipt categories", ok=abs(tot_cr - rec) < 0.005,
                       detail=f"Credits {fmt_inr(tot_cr)} vs Receipts {fmt_inr(rec)}", diff=round(tot_cr - rec, 2), rows=bad_c))
    checks.append(dict(name="Total Debits = Sum of Payment categories", ok=abs(tot_dr - pay) < 0.005,
                       detail=f"Debits {fmt_inr(tot_dr)} vs Payments {fmt_inr(pay)}", diff=round(tot_dr - pay, 2), rows=bad_d))
    unc = [i for i, r in enumerate(st.rows) if not r.get("category")]
    checks.append(dict(name="Every transaction categorised", ok=not unc,
                       detail=f"{len(unc)} uncategorised row(s)", diff=len(unc), rows=unc))
    if st.has_balance:
        mism = [i for i, r in enumerate(st.rows) if r.get("bal_ok") is False]
        checks.append(dict(name="Running balance check", ok=not mism,
                           detail=(f"{len(mism)} row(s) where previous balance + credit − debit ≠ balance"
                                   if mism else "All rows reconcile"), diff=len(mism), rows=mism))
    else:
        checks.append(dict(name="Running balance check", ok=True, detail="No balance column — not checked",
                           diff=0, rows=[]))
    susp = [i for i, r in enumerate(st.rows) if r.get("category") == SUSPENSE]
    checks.append(dict(name="Suspense entries (information)", ok=True, info=True,
                       detail=f"{len(susp)} row(s), {fmt_inr(sum(st.rows[i]['debit'] + st.rows[i]['credit'] for i in susp))}",
                       diff=len(susp), rows=susp))
    return checks


# =============================================================================
# §8  EXCEL WRITER  (Steps 2, 4, 5, 6, 7 + Verification sheet)
# =============================================================================
FILL = lambda hex_: PatternFill("solid", start_color=hex_, end_color=hex_)
# Colours follow the finished workbooks.
F_TOTAL = FILL("FFFF00")          # yellow totals row
F_HEADER = FILL("D9E1F2")         # light blue header row
F_REC_LABEL = FILL("63BE7B")      # green "RECEIPTS"
F_PAY_LABEL = FILL("F4B183")      # salmon "PAYMENTS"
F_REC_HDR = FILL("E2EFDA")        # light green receipt headers
F_PAY_HDR = FILL("FCE4D6")        # light salmon payment headers
F_MISMATCH = FILL("FFC000")       # orange: balance mismatch
F_SUSP = FILL("FFF2CC")           # pale yellow: Suspense amount
F_FAIL = FILL("FFC7CE")
F_SUSP_SUMMARY = FILL("FFC7CE")   # pink: Suspense rows on the Summary sheet
F_PASS = FILL("C6EFCE")
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
FONT_DATA = Font(name="Arial", size=10)
FONT_BOLD = Font(name="Arial", size=10, bold=True)
FONT_HEAD = Font(name="Arial", size=11, bold=True)
NUMFMT = "#,##0.00"


def _q(sheet):
    """Quote a sheet name for formulas."""
    return "'" + sheet.replace("'", "''") + "'"


class SheetLayout:
    """Remembers where things are on one bank sheet (for Summary formulas)."""
    def __init__(self):
        self.sheet = ""
        self.totals_row = self.header_row = self.first_row = self.last_row = 0
        self.debit_col = self.credit_col = self.balance_col = self.date_col = None
        self.rec_cols = OrderedDict()     # category -> column number
        self.pay_cols = OrderedDict()
        self.last_col = 0
        self.n_rows = 0


def statement_categories(st, profile):
    """Categories that occur in ONE statement, in the client's order (each
    bank account is analysed on its own: its sheet only gets the columns it
    needs). Suspense is always there, so that the sheet has a place for
    anything staff move there later."""
    used = {"C": set(), "D": set()}
    for r in st.rows:
        d = r.get("dir") or ("C" if r["credit"] > r["debit"] else "D")
        used[d].add(r.get("category") or SUSPENSE)
    out = []
    for d in ("C", "D"):
        names = [c for c in profile.category_names(d) if c in used[d] or c == SUSPENSE]
        names += sorted(used[d] - set(names))         # safety: a category not in the list
        if SUSPENSE in names:                          # Suspense last
            names = [c for c in names if c != SUSPENSE] + [SUSPENSE]
        out.append(names)
    return out[0], out[1]


def nature_text(r):
    """'Nature of Transaction' shown next to the bank columns: what the
    entry is, in words (e.g. 'Food Expenses', 'Savings Bank Interest',
    'Friends & Family - Ramesh Kumar', 'Reversal of payment')."""
    nat = str(r.get("nature") or "").strip()
    cat = str(r.get("category") or SUSPENSE)
    if not nat:
        return cat
    # a bare counterparty name (upper case) says who, not what: add the head
    if nat == nat.upper() and re.search(r"[A-Z]", nat) and not re.search(r"[a-z]", nat):
        return f"{cat} - {nat.title()}"
    return nat


def write_bank_sheet(wb, st, profile, sheet_name):
    ws = wb.create_sheet(sheet_name)
    L = SheetLayout()
    L.sheet = sheet_name
    rcats, pcats = statement_categories(st, profile)

    # ---- columns ----------------------------------------------------------
    # Layout of each bank sheet:
    #   statement columns (Date … Balance) | Nature of Transaction |
    #   RECEIPTS heads | gap | PAYMENTS heads | gap | audit columns
    # Only the bank statement's own columns are kept (up to the last column
    # the app recognised: date, narration, ref, value date, amounts,
    # balance). Extra columns found AFTER them in the client's file - e.g.
    # analysis columns staff added by hand - are left out; any text typed in
    # them (staff remarks) is kept in 'Remarks (from your file)' at the right.
    cm = dict(st.colmap)
    if "debit" in cm and "credit" in cm:
        # with separate Withdrawal / Deposit columns, an 'amount'-like
        # column is one the client added (e.g. 'Loan'), not the bank's
        cm.pop("amount", None)
    stmt_end = max(v for v in cm.values() if v is not None) + 1
    header = list(st.header)[:stmt_end]
    ncol = len(header)
    # a column with no heading in the file shows as 'Column 2': name it
    _names = {"date": "Date", "narration": "Narration", "ref": "Ref. No.", "value_date": "Value Date",
              "debit": "Withdrawal", "credit": "Deposit", "balance": "Balance", "amount": "Amount"}
    for key, j in cm.items():
        if j is not None and j < ncol and re.fullmatch(r"\s*(?:Column\s*\d+)?\s*", str(header[j] or "")):
            header[j] = _names.get(key, header[j])

    def _remark(r):
        bits = []
        for v in list(r["orig"])[stmt_end:]:
            if isinstance(v, str) and clean_text(v) and parse_amount(v)[0] is None and not parse_date(v):
                bits.append(clean_text(v))
        return " | ".join(dict.fromkeys(bits))
    remarks = [_remark(r) for r in st.rows]
    has_remarks = any(remarks)
    if st.single_amount:
        header += ["Debit", "Credit"]
        L.debit_col, L.credit_col = ncol + 1, ncol + 2
    else:
        L.debit_col = cm["debit"] + 1 if "debit" in cm else None
        L.credit_col = cm["credit"] + 1 if "credit" in cm else None
        if L.debit_col is None or L.credit_col is None:
            # only one of them existed: add the other so totals work
            if L.debit_col is None:
                header.append("Debit")
                L.debit_col = len(header)
            if L.credit_col is None:
                header.append("Credit")
                L.credit_col = len(header)
    base_end = len(header)
    L.date_col = cm["date"] + 1
    L.balance_col = cm["balance"] + 1 if "balance" in cm else None
    nature_col = base_end + 1                 # 'Nature of Transaction'
    rs = base_end + 2                         # receipts start right after it
    for i, c in enumerate(rcats):
        L.rec_cols[c] = rs + i
    ps = rs + len(rcats) + 1                  # one blank gap column
    for i, c in enumerate(pcats):
        L.pay_cols[c] = ps + i
    info = ps + len(pcats) + 1
    info_cols = {"Matched Rule": info, "Confidence": info + 1,
                 "Balance Check": info + 2, "Source File": info + 3}
    if has_remarks:
        info_cols["Remarks (from your file)"] = info + 4
    L.last_col = max(info_cols.values())

    # ---- rows ----------------------------------------------------------------
    row = 1
    for pre in st.preamble[:40]:
        for j, v in enumerate(pre[:base_end]):
            if v:
                c = ws.cell(row=row, column=j + 1, value=v)
                c.font = FONT_DATA
        row += 1
    if st.preamble:
        row += 1
    label_row = row
    L.totals_row = label_row + 1
    L.header_row = label_row + 2
    L.first_row = label_row + 3
    n = len(st.rows)
    L.n_rows = n
    L.last_row = L.first_row + n - 1
    sum_end = max(5000, L.last_row)

    # Section labels (Step 2) — merged across each block
    first_r, last_r = rs, rs + len(rcats) - 1
    ws.cell(row=label_row, column=first_r, value="RECEIPTS")
    if last_r > first_r:
        ws.merge_cells(start_row=label_row, start_column=first_r, end_row=label_row, end_column=last_r)
    first_p, last_p = ps, ps + len(pcats) - 1
    ws.cell(row=label_row, column=first_p, value="PAYMENTS")
    if last_p > first_p:
        ws.merge_cells(start_row=label_row, start_column=first_p, end_row=label_row, end_column=last_p)
    for col in range(first_r, last_r + 1):
        c = ws.cell(row=label_row, column=col)
        c.fill, c.font, c.alignment, c.border = F_REC_LABEL, FONT_HEAD, Alignment(horizontal="center"), BORDER
    for col in range(first_p, last_p + 1):
        c = ws.cell(row=label_row, column=col)
        c.fill, c.font, c.alignment, c.border = F_PAY_LABEL, FONT_HEAD, Alignment(horizontal="center"), BORDER

    # Totals row (Step 4)
    def colL(ci):
        return get_column_letter(ci)
    tr = L.totals_row
    ws.cell(row=tr, column=1, value="Total")
    sum_cols = [L.debit_col, L.credit_col] + list(L.rec_cols.values()) + list(L.pay_cols.values())
    for ci in sum_cols:
        ws.cell(row=tr, column=ci, value=f"=SUM({colL(ci)}{L.first_row}:{colL(ci)}{sum_end})")
    for ci in range(1, L.last_col + 1):
        if ci in (ps - 1, info - 1):
            continue
        c = ws.cell(row=tr, column=ci)
        c.fill, c.font = F_TOTAL, FONT_BOLD
        if ci in sum_cols:
            c.number_format = NUMFMT

    # Header row
    hr = L.header_row
    for j, h in enumerate(header):
        c = ws.cell(row=hr, column=j + 1, value=h)
        c.font, c.fill, c.border = FONT_HEAD, F_HEADER, BORDER
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for cat, ci in L.rec_cols.items():
        c = ws.cell(row=hr, column=ci, value=cat)
        c.font, c.fill, c.border = FONT_HEAD, F_REC_HDR, BORDER
        c.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    for cat, ci in L.pay_cols.items():
        c = ws.cell(row=hr, column=ci, value=cat)
        c.font, c.fill, c.border = FONT_HEAD, F_PAY_HDR, BORDER
        c.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    for name, ci in info_cols.items():
        c = ws.cell(row=hr, column=ci, value=name)
        c.font, c.fill, c.border = FONT_HEAD, F_HEADER, BORDER
    c = ws.cell(row=hr, column=nature_col, value="Nature of Transaction")
    c.font, c.fill, c.border = FONT_HEAD, F_HEADER, BORDER
    c.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")

    # Data rows
    amount_idx = {cm.get(k) for k in ("debit", "credit", "balance", "amount")} - {None}
    wrap = Alignment(wrap_text=True, vertical="top")
    for k, r in enumerate(st.rows):
        rr = L.first_row + k
        orig = list(r["orig"]) + [None] * (ncol - len(r["orig"]))
        for j in range(ncol):
            v = orig[j]
            if j == cm["date"]:
                v = r["date"]
            elif j == cm.get("narration"):
                v = r["narration"]
            elif j == cm.get("debit"):
                v = r["debit"] if (r["debit"] or parse_amount(orig[j])[0] is not None) else None
            elif j == cm.get("credit"):
                v = r["credit"] if (r["credit"] or parse_amount(orig[j])[0] is not None) else None
            elif j == cm.get("balance"):
                v = r["balance"]
            elif j == cm.get("amount"):
                v = r["debit"] or r["credit"]
            elif j == cm.get("value_date") and parse_date(v):
                v = parse_date(v)
            else:
                if isinstance(v, (dt.datetime, dt.date)):
                    pass
                elif isinstance(v, float) and math.isnan(v):
                    v = None
                elif v is not None and not isinstance(v, (int, float)):
                    v = clean_text(v) or None
            c = ws.cell(row=rr, column=j + 1, value=v)
            c.font = FONT_DATA
            if isinstance(v, (dt.date, dt.datetime)):
                c.number_format = "DD-MM-YYYY"
            elif j in amount_idx and isinstance(v, (int, float)):
                c.number_format = NUMFMT
        if st.single_amount or len(header) > ncol:
            if L.debit_col > ncol:
                c = ws.cell(row=rr, column=L.debit_col, value=r["debit"] or None)
                c.number_format, c.font = NUMFMT, FONT_DATA
            if L.credit_col > ncol:
                c = ws.cell(row=rr, column=L.credit_col, value=r["credit"] or None)
                c.number_format, c.font = NUMFMT, FONT_DATA
        ws.cell(row=rr, column=cm["narration"] + 1).alignment = wrap
        # category amount (Step 3) — value in exactly one column
        d = r.get("dir") or ("D" if r["debit"] else "C")
        cat = r.get("category") or SUSPENSE
        ci = (L.pay_cols if d == "D" else L.rec_cols).get(cat)
        if ci is None:
            ci = (L.pay_cols if d == "D" else L.rec_cols)[SUSPENSE]
        # Live link to the bank's own amount cell (e.g. =F25), as in the
        # finished workbooks: correcting an amount updates every total.
        amt_col = L.debit_col if d == "D" else L.credit_col
        c = ws.cell(row=rr, column=ci, value=f"={get_column_letter(amt_col)}{rr}")
        c.number_format, c.font = NUMFMT, FONT_DATA
        if cat == SUSPENSE:
            c.fill = F_SUSP
        # audit columns
        c = ws.cell(row=rr, column=nature_col, value=nature_text(r))
        c.font, c.border = FONT_DATA, BORDER
        if has_remarks and remarks[k]:
            ws.cell(row=rr, column=info_cols["Remarks (from your file)"], value=remarks[k]).font = FONT_DATA
        ws.cell(row=rr, column=info_cols["Matched Rule"], value=r.get("rule") or "").font = FONT_DATA
        ws.cell(row=rr, column=info_cols["Confidence"], value=r.get("confidence") or "").font = FONT_DATA
        ws.cell(row=rr, column=info_cols["Source File"], value=r.get("src") or "").font = FONT_DATA
        if r.get("bal_ok") is False:
            ws.cell(row=rr, column=info_cols["Balance Check"], value="MISMATCH").font = Font(name="Arial", size=10, bold=True, color="C00000")
            if L.balance_col:
                bc = ws.cell(row=rr, column=L.balance_col)
                bc.fill = F_MISMATCH
                bc.comment = Comment("Balance check: previous balance + credit − debit does not equal this balance. "
                                     "Possible extraction error or missing row.", "Bank App")
        elif r.get("bal_ok") is True:
            ws.cell(row=rr, column=info_cols["Balance Check"], value="OK").font = FONT_DATA

    # ---- formatting (Step 7) ----------------------------------------------------
    widths = {}
    for j in range(base_end):
        widths[j + 1] = 14
    widths[L.date_col] = 13
    widths[cm["narration"] + 1] = 45
    if cm.get("value_date") is not None:
        widths[cm["value_date"] + 1] = 13
    for ci in list(L.rec_cols.values()) + list(L.pay_cols.values()):
        widths[ci] = 14
    widths[nature_col] = 30
    widths[ps - 1] = 3
    widths[info - 1] = 3
    if has_remarks:
        widths[info_cols["Remarks (from your file)"]] = 35
    widths[info_cols["Matched Rule"]] = 45
    widths[info_cols["Confidence"]] = 12
    widths[info_cols["Balance Check"]] = 14
    widths[info_cols["Source File"]] = 28
    for ci, w in widths.items():
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.row_dimensions[hr].height = 30
    ws.freeze_panes = ws.cell(row=L.first_row, column=2)   # header + first column (Date)
    return L


def fy_period_text(fy):
    """'FY 25-26' -> 'FY 25-26  (01-Apr-2025 to 31-Mar-2026)'."""
    m = re.search(r"(\d{2,4})\s*-\s*(\d{2,4})", fy or "")
    if not m:
        return fy or ""
    y1 = int(m.group(1))
    y1 = y1 + 2000 if y1 < 100 else y1
    return f"{fy}  (01-Apr-{y1} to 31-Mar-{y1 + 1})"


def write_summary(wb, layouts, profile, multi, notes=None):
    """Master Summary in the standard format:

      A1  <Client> - Bank Statement Summary      A2  FY 25-26 (01-Apr-2025 to 31-Mar-2026)
      Row 4  CONSOLIDATED RECEIPTS TOTAL | =SUM      CONSOLIDATED PAYMENTS TOTAL | =SUM      VERIFICATION
      Row 5  Particulars | Amt                        Particulars | Amt                        Bank sheet | Txns | ...
      Rows   one line per category = sum of that category's Total on every bank sheet
             (Suspense highlighted pink)            columns I:P = per-bank verification table + status + notes
      Then, 2 blank rows below, one '<Bank> - Receipts' / '<Bank> - Payments' block per bank sheet.

    Every amount is a live formula pointing at the bank sheets' Totals row.
    With a single bank sheet the titles are 'Overall Receipts Summary' /
    'Overall Payment Summary' (Step 5) and no per-bank blocks are repeated."""
    ws = wb.create_sheet("Summary", 0)

    def union(attr, d):
        have = set()
        for L in layouts:
            have |= set(getattr(L, attr))
        names = [c for c in profile.category_names(d) if c in have and c != SUSPENSE]
        names += sorted(have - set(names) - {SUSPENSE})
        return names + [SUSPENSE]
    rcats = union("rec_cols", "C")
    pcats = union("pay_cols", "D")
    LC, LA, RC, RA = 1, 2, 5, 6        # A/B receipts, E/F payments (2 blank columns between)
    VC = 9                             # verification table starts in column I
    cl = get_column_letter
    F_TITLE_HDR = FILL("D9E1F2")
    thin = Side(style="thin", color="000000")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)

    title = (profile.client_name or "Client").strip()
    ws.cell(row=1, column=1, value=f"{title} - Bank Statement Summary").font = Font(name="Arial", size=12, bold=True)
    ws.cell(row=2, column=1, value=fy_period_text(profile.fy)).font = Font(name="Arial", size=10, bold=True)

    def ref(L, ci):
        return f"{_q(L.sheet)}!${cl(ci)}${L.totals_row}"

    def block(top, title_r, title_p, rec_formula, pay_formula, rcats=rcats, pcats=pcats):
        """One Receipts + Payments pair. Returns the last row used."""
        first = top + 2
        last_r = first + len(rcats) - 1
        last_p = first + len(pcats) - 1
        heads = ((LC, LA, title_r, F_REC_HDR, rcats, rec_formula, last_r),
                 (RC, RA, title_p, F_PAY_HDR, pcats, pay_formula, last_p))
        for cc, ca, ttl, fill, cats, formula, last in heads:
            c1 = ws.cell(row=top, column=cc, value=ttl)
            c2 = ws.cell(row=top, column=ca, value=f"=SUM({cl(ca)}{first}:{cl(ca)}{last})")
            for c in (c1, c2):
                c.fill, c.font, c.border = fill, FONT_BOLD, box
            c2.number_format = NUMFMT
            for col, txt in ((cc, "Particulars"), (ca, "Amt")):
                c = ws.cell(row=top + 1, column=col, value=txt)
                c.fill, c.font, c.border = F_TITLE_HDR, FONT_BOLD, box
            for i, cat in enumerate(cats):
                a = ws.cell(row=first + i, column=cc, value=cat)
                b = ws.cell(row=first + i, column=ca, value=formula(cat))
                a.font, b.font = FONT_DATA, FONT_DATA
                a.border, b.border = box, box
                b.number_format = NUMFMT
                if cat == SUSPENSE:
                    a.fill = b.fill = F_SUSP_SUMMARY
        return max(last_r, last_p)

    # ---- consolidated / overall table (rows 4 ..) ---------------------------
    if multi:
        # a category appears only on the sheets where it occurs
        last = block(4, "CONSOLIDATED RECEIPTS TOTAL", "CONSOLIDATED PAYMENTS TOTAL",
                     lambda cat: "=" + ("+".join(ref(L, L.rec_cols[cat]) for L in layouts if cat in L.rec_cols) or "0"),
                     lambda cat: "=" + ("+".join(ref(L, L.pay_cols[cat]) for L in layouts if cat in L.pay_cols) or "0"))
    else:
        L0 = layouts[0]
        last = block(4, "Overall Receipts Summary", "Overall Payment Summary",
                     lambda cat: "=" + ref(L0, L0.rec_cols[cat]),
                     lambda cat: "=" + ref(L0, L0.pay_cols[cat]))

    # ---- per-bank blocks (multi-bank only), 2 blank rows apart --------------
    block_top = {}
    if multi:
        top = last + 3
        for L in layouts:
            block_top[L.sheet] = top
            last = block(top, f"{L.sheet} - Receipts", f"{L.sheet} - Payments",
                         lambda cat, L=L: "=" + ref(L, L.rec_cols[cat]),
                         lambda cat, L=L: "=" + ref(L, L.pay_cols[cat]),
                         rcats=list(L.rec_cols), pcats=list(L.pay_cols))
            top = last + 3

    # ---- VERIFICATION table (columns I:P) ------------------------------------
    c = ws.cell(row=4, column=VC, value="VERIFICATION")
    c.font = FONT_BOLD
    vh = ["Bank sheet", "Txns", "Total Credits (bank col)", "Sum of Receipt categories", "Difference",
          "Total Debits (bank col)", "Sum of Payment categories", "Difference"]
    for j, h in enumerate(vh):
        c = ws.cell(row=5, column=VC + j, value=h)
        c.fill, c.font, c.border = F_TITLE_HDR, FONT_BOLD, box
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[5].height = 30
    r = 6
    for L in layouts:
        q = _q(L.sheet)
        if multi:
            rec_sum, pay_sum = f"=B{block_top[L.sheet]}", f"=F{block_top[L.sheet]}"
        else:
            rec_sum, pay_sum = "=B4", "=F4"
        dcol = cl(L.date_col)
        vals = [L.sheet,
                f"=COUNT({q}!${dcol}${L.first_row}:${dcol}${max(5000, L.last_row)})",
                f"={ref(L, L.credit_col)}", rec_sum, f"={cl(VC + 2)}{r}-{cl(VC + 3)}{r}",
                f"={ref(L, L.debit_col)}", pay_sum, f"={cl(VC + 5)}{r}-{cl(VC + 6)}{r}"]
        for j, v in enumerate(vals):
            c = ws.cell(row=r, column=VC + j, value=v)
            c.font, c.border = FONT_DATA, box
            if j >= 2:
                c.number_format = NUMFMT
        r += 1
    tot_row = r
    first_v, last_v = 6, r - 1
    c = ws.cell(row=tot_row, column=VC, value="All accounts")
    c.font, c.border = FONT_BOLD, box
    for j in range(1, 8):
        col = cl(VC + j)
        c = ws.cell(row=tot_row, column=VC + j, value=f"=SUM({col}{first_v}:{col}{last_v})")
        c.font, c.border = FONT_BOLD, box
        if j >= 2:
            c.number_format = NUMFMT
    # Step 8 status line (live): difference amount shown when not zero
    dr, dp = f"{cl(VC + 4)}{tot_row}", f"{cl(VC + 7)}{tot_row}"
    status = (f'=IF(AND(ROUND({dr},2)=0,ROUND({dp},2)=0),'
              f'"✅ All credits and debits fully categorised (difference = 0)",'
              f'"⚠️ Difference of "&TEXT(ABS({dr})+ABS({dp}),"#,##0.00")&" found - please review Suspense entries")')
    c = ws.cell(row=tot_row + 1, column=VC, value=status)
    c.font = Font(name="Arial", size=10, bold=True)

    # ---- Notes -----------------------------------------------------------------
    nr = tot_row + 3
    ws.cell(row=nr, column=VC, value="Notes:").font = FONT_BOLD
    note_lines = [f"• {n}" for n in (notes or [])]
    self_cats = [c for c in rcats + pcats if category_role({"name": c}) == "self"]
    if self_cats:
        note_lines.append(f"• {' / '.join(dict.fromkeys(self_cats))} = transfers between the client's own accounts"
                          + ("; consolidated contra receipts and payments largely offset." if multi else "."))
    note_lines.append("• Suspense (highlighted pink) = entries that could not be identified from the narration "
                      "— please review them.")
    note_lines.append('• On each bank sheet, "Nature of Transaction" (next to the balance) says what each entry '
                      'is; "Matched Rule" at the far right shows why.')
    note_lines.append("• All amounts are live formulas linked to the Totals row of each bank sheet.")
    for i, line in enumerate(note_lines, 1):
        ws.cell(row=nr + i, column=VC, value=line).font = FONT_DATA

    # ---- column widths (as in the standard workbook) -------------------------------
    for col, w in (("A", 34), ("B", 16), ("C", 3), ("D", 3), ("E", 34), ("F", 16), ("G", 3), ("H", 3),
                   ("I", 28), ("J", 16), ("K", 16), ("L", 16), ("M", 16), ("N", 16), ("O", 16), ("P", 16)):
        ws.column_dimensions[col].width = w
    return ws


def write_verification(wb, layouts, statements, profile, py_checks):
    ws = wb.create_sheet("Verification")
    ws.cell(row=1, column=1, value="Verification — Step 8 checks (live formulas)").font = Font(name="Arial", size=12, bold=True)
    ws.cell(row=2, column=1, value=f"{profile.client_name}  |  {profile.fy}  |  generated "
                                   f"{dt.datetime.now().strftime('%d-%m-%Y %H:%M')}").font = FONT_DATA
    hdr = ["Bank sheet", "Check", "Value A", "Value B", "Difference / Count", "Result", "Note"]
    for j, h in enumerate(hdr, 1):
        c = ws.cell(row=4, column=j, value=h)
        c.font, c.fill, c.border = FONT_HEAD, F_HEADER, BORDER
    r = 5
    for L, st in zip(layouts, statements):
        q = _q(L.sheet)
        tr = L.totals_row
        cl = get_column_letter
        rec_first, rec_last = cl(min(L.rec_cols.values())), cl(max(L.rec_cols.values()))
        pay_first, pay_last = cl(min(L.pay_cols.values())), cl(max(L.pay_cols.values()))
        f, l = L.first_row, L.last_row
        rows = []
        rows.append(("Total Credits = Sum of Receipt categories",
                     f"={q}!${cl(L.credit_col)}${tr}", f"=SUM({q}!${rec_first}${tr}:${rec_last}${tr})", "diff", ""))
        rows.append(("Total Debits = Sum of Payment categories",
                     f"={q}!${cl(L.debit_col)}${tr}", f"=SUM({q}!${pay_first}${tr}:${pay_last}${tr})", "diff", ""))
        rows.append(("Every transaction categorised (rows with no category)",
                     f"=COUNTA({q}!${cl(L.date_col)}${f}:${cl(L.date_col)}${l})",
                     f"=COUNT({q}!${rec_first}${f}:${pay_last}${l})", "diff", "Value A = transactions, Value B = category amounts"))
        if L.balance_col and l > f:
            b, crc, drc = cl(L.balance_col), cl(L.credit_col), cl(L.debit_col)
            formula =(f"=SUMPRODUCT(({q}!${b}${f + 1}:${b}${l}<>\"\")*({q}!${b}${f}:${b}${l - 1}<>\"\")*"
                       f"(ABS({q}!${b}${f + 1}:${b}${l}-{q}!${b}${f}:${b}${l - 1}-{q}!${crc}${f + 1}:${crc}${l}"
                       f"+{q}!${drc}${f + 1}:${drc}${l})>0.01))")
            rows.append(("Running balance check (mismatched rows)", "", "", formula,
                         "Previous balance + credit − debit = balance"))
        else:
            rows.append(("Running balance check (mismatched rows)", "", "", "N/A", "No balance column"))
        rows.append(("No formula errors on this sheet's Totals row", "", "",
                     f"=SUMPRODUCT(--ISERROR({q}!$A${tr}:${cl(L.last_col)}${tr}))", ""))
        for name, a, b, d, note in rows:
            ws.cell(row=r, column=1, value=L.sheet)
            ws.cell(row=r, column=2, value=name)
            if a:
                ws.cell(row=r, column=3, value=a).number_format = NUMFMT
            if b:
                ws.cell(row=r, column=4, value=b).number_format = NUMFMT
            if d == "diff":
                ws.cell(row=r, column=5, value=f"=C{r}-D{r}").number_format = NUMFMT
            elif d == "N/A":
                ws.cell(row=r, column=5, value="N/A")
            else:
                ws.cell(row=r, column=5, value=d)
            if d == "N/A":
                ws.cell(row=r, column=6, value="N/A")
            else:
                ws.cell(row=r, column=6, value=f'=IF(ABS(E{r})<0.005,"PASS","FAIL")')
            ws.cell(row=r, column=7, value=note)
            for j in range(1, 8):
                ws.cell(row=r, column=j).border = BORDER
                ws.cell(row=r, column=j).font = FONT_DATA
            r += 1
        r += 1
    # Whole Summary sheet error scan
    ws.cell(row=r, column=1, value="Summary")
    ws.cell(row=r, column=2, value="No formula errors on Summary sheet")
    ws.cell(row=r, column=5, value="=SUMPRODUCT(--ISERROR(Summary!$A$1:$P$3000))")
    ws.cell(row=r, column=6, value=f'=IF(E{r}=0,"PASS","FAIL")')
    for j in range(1, 8):
        ws.cell(row=r, column=j).border = BORDER
    r += 2
    ws.cell(row=r, column=1, value="App check at export time (values, not formulas):").font = FONT_BOLD
    r += 1
    for st, checks in py_checks:
        for ch in checks:
            ws.cell(row=r, column=1, value=st.label)
            ws.cell(row=r, column=2, value=ch["name"])
            ws.cell(row=r, column=5, value=ch["detail"])
            res = "INFO" if ch.get("info") else ("PASS" if ch["ok"] else "FAIL")
            c = ws.cell(row=r, column=6, value=res)
            c.fill = F_PASS if res == "PASS" else (F_FAIL if res == "FAIL" else FILL("FFFFFF"))
            r += 1
        if st.dupes_removed:
            ws.cell(row=r, column=1, value=st.label)
            ws.cell(row=r, column=2, value="Duplicate rows removed while merging files")
            ws.cell(row=r, column=5, value=st.dupes_removed)
            r += 1
    for col, w in ((1, 28), (2, 52), (3, 18), (4, 18), (5, 22), (6, 10), (7, 44)):
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.freeze_panes = "A5"
    return ws


def export_workbook(statements, profile, out_path, notes=None):
    """Write the final categorised workbook. Never touches input files.
    notes: extra lines for the Notes box on the Summary sheet (e.g. blank
    worksheets that were skipped)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    used = set()
    layouts = []
    for st in statements:
        name = safe_sheet_name(st.label or "Bank", used)
        layouts.append(write_bank_sheet(wb, st, profile, name))
    write_summary(wb, layouts, profile, multi=len(statements) > 1, notes=notes)
    py_checks = [(st, verify_statement(st, profile)) for st in statements]
    write_verification(wb, layouts, statements, profile, py_checks)
    # Summary first, then bank sheets, then Verification
    wb.active = 0
    tmp = out_path + ".tmp.xlsx"
    try:
        wb.save(tmp)
        os.replace(tmp, out_path)       # fails if the old file is open in Excel
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return out_path, layouts


def export_raw_conversion(st, out_path):
    """PDF-to-Excel tab: clean extracted rows only (no categorisation).
    A PDF that holds several statements gets one worksheet per statement."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    used = set()
    parts = [("Transactions", st)] + [(lab, xs) for lab, xs in getattr(st, "extra_parts", [])]
    for lab, s in parts:
        _write_raw_sheet(wb.create_sheet(safe_sheet_name(lab, used)), s)
    wb.save(out_path)
    return out_path


def _write_raw_sheet(ws, st):
    """Converted statement: WHOSE statement it is (account holder,
    bank, account number, period and the details printed on the statement),
    then the transactions."""
    ident = statement_identity(st)
    d0, d1 = st.date_range
    ws.cell(row=2, column=1, value="Bank statement converted to Excel").font = Font(name="Arial", size=12, bold=True)
    info = [("Account holder", ident.get("name") or "(not printed / not found)"),
            ("Joint holder(s)", ident.get("joint")),
            ("Bank", ident.get("bank")),
            ("Account number", ident.get("account")),
            ("Period", f"{d0.strftime('%d-%m-%Y')} to {d1.strftime('%d-%m-%Y')}" if d0 else None),
            ("Transactions", len(st.rows)),
            ("Source file", ", ".join(os.path.basename(f) for f in st.files)),
            ("Read using", st.method)]
    row = 3
    for k, v in info:
        if v in (None, ""):
            continue
        ws.cell(row=row, column=1, value=k).font = Font(name="Arial", size=10, bold=True)
        ws.cell(row=row, column=2, value=v).font = FONT_DATA
        row += 1
    printed =[" ".join(clean_text(c) for c in r if clean_text(c)) for r in st.preamble
               if any(clean_text(c) for c in r) and not str(r[0] or "").startswith(("Source:", "Merged from:"))]
    if printed:
        row += 1
        ws.cell(row=row, column=1, value="Details printed on the statement").font = Font(name="Arial", size=10, bold=True)
        row += 1
        for t in printed[:40]:
            ws.cell(row=row, column=2, value=t).font = FONT_DATA
            row += 1
    row += 1
    _write_raw_table(ws, st, row)


def _write_raw_table(ws, st, top):
    hdr = ["Date", "Narration", "Debit", "Credit", "Balance", "Balance Check"]
    extra = [h for i, h in enumerate(st.header) if i not in {st.colmap.get(k) for k in ("date", "narration", "debit", "credit", "balance", "amount", "drcr")}]
    hdr = hdr[:5] + extra + hdr[5:]
    for j, h in enumerate(hdr, 1):
        c = ws.cell(row=top, column=j, value=h)
        c.font, c.fill, c.border = FONT_HEAD, F_HEADER, BORDER
    extra_idx = [i for i, h in enumerate(st.header) if h in extra]
    for k, r in enumerate(st.rows, top + 1):
        vals = [r["date"], r["narration"], r["debit"] or None, r["credit"] or None, r["balance"]]
        vals += [clean_text(r["orig"][i]) if i < len(r["orig"]) else "" for i in extra_idx]
        vals.append({True: "OK", False: "MISMATCH", None: ""}[r.get("bal_ok")])
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=k, column=j, value=v)
            c.font = FONT_DATA
            if j == 1:
                c.number_format = "DD-MM-YYYY"
            elif j in (3, 4, 5):
                c.number_format = NUMFMT
        if r.get("bal_ok") is False:
            ws.cell(row=k, column=5).fill = F_MISMATCH
            ws.cell(row=k, column=len(vals)).font = Font(name="Arial", size=10, bold=True, color="C00000")
        ws.cell(row=k, column=2).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 13
    ws.column_dimensions["B"].width = 60
    for col in "CDE":
        ws.column_dimensions[col].width = 15
    ws.freeze_panes = f"B{top + 1}"


# =============================================================================
# §9  PIPELINE HELPERS (shared by GUI and headless tests)
# =============================================================================
def group_and_merge(loaded, merge_same_label=True):
    """loaded: list of (label, Statement). Returns list of Statements."""
    if not merge_same_label:
        out = []
        for label, st in loaded:
            st.label = label
            out.append(st)
        return out
    # Worksheets / files of ONE bank account (same account number, or one
    # repeating the other's entries, e.g. 'Income' + 'Expense' + 'Bank
    # Statement' sheets of one workbook) get one label -> ONE bank sheet.
    labels = link_same_accounts(loaded)
    groups = OrderedDict()
    for label, (_, st) in zip(labels, loaded):
        groups.setdefault(label.strip() or "Bank", []).append(st)
    return [merge_statements(sts, label) for label, sts in groups.items()]


def categorise_all(statements, profile, progress=None):
    """Categorise every statement. In Auto mode the client's category list
    is (re)built from these transactions first (§6B)."""
    # Account numbers printed on the statements are the client's OWN accounts:
    # money moving between them is Contra (Step 3B), not income / expense.
    for st in statements:
        for acct in [getattr(st, "account_no", None)] + [getattr(s, "account_no", None) for s in getattr(st, "merged_from", [])]:
            digits = re.sub(r"\D", "", str(acct or ""))
            if len(digits) >= 6 and digits not in [re.sub(r"\D", "", a) for a in profile.own_accounts]:
                profile.own_accounts.append(digits)
    if getattr(profile, "category_mode", "auto") == CATEGORY_MODE_AUTO:
        if progress:
            progress(0.02, "Building categories from this client's transactions…")
        auto_build_categories(statements, profile)
    engine = CategorisationEngine(profile)
    for i, st in enumerate(statements):
        engine.categorise_statement(st, progress)
    apply_statement_rules(statements, profile)
    if getattr(profile, "category_mode", "auto") == CATEGORY_MODE_AUTO:
        # drop auto heads that ended up with no entries (e.g. all refunds
        # turned out to be reversals)
        for d in ("C", "D"):
            used = {r.get("category") for st in statements for r in st.rows if r.get("dir") == d}
            lst = profile.categories(d)
            lst[:] = [c for c in lst if c["name"] == SUSPENSE or not c.get("auto") or c["name"] in used]
    return engine


def default_output_name(profile, statements):
    bank = safe_file_part(statements[0].label) if len(statements) == 1 else "MultiBank"
    fy = safe_file_part((profile.fy or "").replace(" ", ""))
    return f"{safe_file_part(profile.client_name)}_{bank}_{fy}_Categorised.xlsx"


def run_pipeline(file_specs, profile, out_path=None, merge=True, progress=None):
    """Headless: file_specs = [(path, label, password_or_None), ...].
    An Excel workbook with several worksheets is split into one account per
    worksheet (label = sheet name), exactly as the GUI does.
    Returns (out_path, statements)."""
    loaded, notes = [], []
    for path, label, pw in file_specs:
        ext = os.path.splitext(path)[1].lower()
        names = excel_sheet_names(path) if ext in (".xlsx", ".xlsm", ".xls") else []
        if len(names) > 1:
            for sh in names:
                try:
                    loaded.append((sh.strip(), load_statement_file(path, pw, progress, sheet=sh)))
                except SheetSkipped as exc:
                    notes.append(str(exc))
        else:
            st = load_statement_file(path, pw, progress)
            loaded.append((label, st))
            # a PDF holding several statements -> one account per statement
            for part_label, xs in getattr(st, "extra_parts", []):
                loaded.append((f"{label} - {part_label}", xs))
    statements = group_and_merge(loaded, merge)
    if not profile.client_name:
        # use the account holder's name printed on the statement
        profile.client_name = next((statement_identity(s)["name"] for s in statements
                                    if statement_identity(s)["name"]), "")
    categorise_all(statements, profile, progress)
    if out_path is None:
        out_path = os.path.join(os.path.dirname(os.path.abspath(file_specs[0][0])),
                                default_output_name(profile, statements))
    export_workbook(statements, profile, out_path, notes=notes)
    return out_path, statements


# =============================================================================
# §10 OPTIONAL AI ASSIST (Claude API) — off by default
# =============================================================================
# Sends ONLY Suspense narrations (digits masked; no balances, no amounts, no
# account numbers) plus the client's category list. Results are shown as
# suggestions that staff must accept or reject — never applied silently.
AI_MODEL = "claude-opus-5-5"


def mask_narration(narr, client_names=()):
    """What may leave the computer for AI suggestions: the narration with
    every digit masked (account / mobile / reference numbers), UPI handles
    cut to their name part, and the client's own name(s) replaced by
    'CLIENT'."""
    s = str(narr)
    for name in client_names:
        name = str(name or "").strip()
        if len(name) >= 3:
            s = re.sub(re.escape(name), "CLIENT", s, flags=re.I)
    s = UPI_HANDLE_RE.sub(lambda m: m.group(1) if re.fullmatch(r"[A-Za-z._]+", m.group(1)) else "handle", s)
    return re.sub(r"\d", "X", s)


def ensure_anthropic_sdk():
    if importlib.util.find_spec("anthropic") is None:
        ok, out = _pip_install(["anthropic"])
        _refresh_import_paths()
        if not ok or importlib.util.find_spec("anthropic") is None:
            log.error("anthropic install failed: %s", out)
            raise FriendlyError("Could not install the 'anthropic' component needed for AI suggestions.\n"
                                f'Run: "{sys.executable}" -m pip install anthropic')
    import anthropic
    return anthropic


def ai_suggest(items, profile, api_key, progress=None, batch_size=40):
    """items: list of (row_ref, narration, direction). Returns {id: (category, reason)}."""
    anthropic = ensure_anthropic_sdk()
    client = anthropic.Anthropic(api_key=api_key)
    cats_txt = ""
    for d, title in (("C", "RECEIPT categories (money IN)"), ("D", "PAYMENT categories (money OUT)")):
        cats_txt += f"\n{title}:\n" + "\n".join(
            f"- {c['name']}: {c.get('nature', '')}" for c in profile.categories(d))
    results = {}
    for start in range(0, len(items), batch_size):
        batch = items[start:start + batch_size]
        if progress:
            progress(start / max(1, len(items)), f"Asking Claude about {start + 1}-{start + len(batch)} of {len(items)}")
        own_names = [profile.client_name] + list(profile.name_variations)
        lines = "\n".join(f'{i}|{"RECEIPT" if d == "C" else "PAYMENT"}|{mask_narration(n, own_names)}'
                          for i, (_, n, d) in enumerate(batch, start))
        prompt = (
            "You help a Chartered Accountant in India categorise bank statement transactions.\n"
            "For each line (format: id|RECEIPT or PAYMENT|narration; digits are masked as X) choose the best "
            "category from the client's list for that direction. Use the category descriptions. If you cannot "
            "tell with reasonable confidence, answer \"Suspense\".\n"
            f"{cats_txt}\n\nTransactions:\n{lines}\n\n"
            "Reply with ONLY a JSON array, one object per transaction: "
            '[{"id": <id>, "category": "<exact category name>", "reason": "<max 12 words>"}]')
        try:
            resp = client.beta.messages.create(
                model=AI_MODEL, max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": prompt}])
        except anthropic.AuthenticationError:
            raise FriendlyError("The Anthropic API key was rejected. Please check it in Settings.")
        except anthropic.RateLimitError:
            raise FriendlyError("The AI service is busy (rate limit). Please try again in a minute.")
        except anthropic.APIConnectionError:
            raise FriendlyError("Could not reach the AI service. Check the internet connection.")
        except anthropic.APIStatusError as exc:
            log.error("AI API error: %s", exc)
            raise FriendlyError(f"The AI service returned an error ({exc.status_code}). Details are in the log file.")
        if resp.stop_reason == "refusal":
            continue
        text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\[.*\]", text, re.S)
        if not m:
            continue
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
        for obj in data:
            try:
                idx = int(obj.get("id"))
            except (TypeError, ValueError):
                continue
            if not (0 <= idx < len(items)):
                continue
            ref, _, d = items[idx]
            cat = str(obj.get("category", "")).strip()
            if cat in profile.category_names(d) and cat != SUSPENSE:
                results[ref] = (cat, str(obj.get("reason", ""))[:120])
    return results

# =============================================================================
# §11 GUI
# =============================================================================
# customtkinter gives the modern look; when it is not available the same
# screens are built with plain tkinter/ttk through the small mk_* helpers.
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import customtkinter as ctk
    HAS_CTK = True
except Exception:
    ctk = None
    HAS_CTK = False

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    TkinterDnD = None
    DND_FILES = None
    HAS_DND = False

GREEN, GREEN_HOVER = "#2E8B57", "#246E45"
SALMON, SALMON_HOVER = "#D9735B", "#B85C47"
BLUE, BLUE_HOVER = "#2F6DB5", "#255891"
GREY, GREY_HOVER = "#7A7F87", "#62666D"
SUPPORTED_EXT = (".pdf", ".xlsx", ".xlsm", ".xls", ".csv")


def ui_font(size=12, bold=False):
    if HAS_CTK:
        return ctk.CTkFont(family="Segoe UI", size=size, weight="bold" if bold else "normal")
    return ("Segoe UI", size, "bold" if bold else "normal")


def mk_frame(parent, transparent=False, **kw):
    if HAS_CTK:
        if transparent:
            kw.setdefault("fg_color", "transparent")
        return ctk.CTkFrame(parent, **kw)
    return ttk.Frame(parent)


def mk_label(parent, text="", size=12, bold=False, color=None, textvariable=None, wraplength=None, anchor="w"):
    if HAS_CTK:
        kw = dict(text=text, font=ui_font(size, bold), anchor=anchor, justify="left")
        if textvariable is not None:
            kw["textvariable"] = textvariable
        if color:
            kw["text_color"] = color
        if wraplength:
            kw["wraplength"] = wraplength
        return ctk.CTkLabel(parent, **kw)
    kw = dict(text=text, font=ui_font(size, bold), anchor=anchor, justify="left")
    if textvariable is not None:
        kw["textvariable"] = textvariable
    if color:
        kw["foreground"] = color
    if wraplength:
        kw["wraplength"] = wraplength
    return ttk.Label(parent, **kw)


def mk_button(parent, text, command, kind="normal", width=None):
    if HAS_CTK:
        colors = {"primary": (BLUE, BLUE_HOVER), "receipt": (GREEN, GREEN_HOVER),
                  "payment": (SALMON, SALMON_HOVER), "grey": (GREY, GREY_HOVER)}
        kw = dict(text=text, command=command, font=ui_font(12, kind == "primary"))
        if kind in colors:
            kw["fg_color"], kw["hover_color"] = colors[kind]
        if width:
            kw["width"] = width
        return ctk.CTkButton(parent, **kw)
    return ttk.Button(parent, text=text, command=command)


def mk_entry(parent, variable, width=220, show=None):
    if HAS_CTK:
        kw = dict(textvariable=variable, width=width)
        if show:
            kw["show"] = show
        return ctk.CTkEntry(parent, **kw)
    kw = dict(textvariable=variable, width=max(10, width // 8))
    if show:
        kw["show"] = show
    return ttk.Entry(parent, **kw)


def mk_check(parent, text, variable, command=None):
    if HAS_CTK:
        return ctk.CTkCheckBox(parent, text=text, variable=variable, command=command, font=ui_font(12))
    return ttk.Checkbutton(parent, text=text, variable=variable, command=command)


def mk_option(parent, values, variable, command=None, width=160):
    """Non-editable dropdown."""
    if HAS_CTK:
        return ctk.CTkOptionMenu(parent, values=values, variable=variable, width=width,
                                 command=(lambda v: command()) if command else None, font=ui_font(12),
                                 dynamic_resizing=False)
    cb = ttk.Combobox(parent, values=values, textvariable=variable, state="readonly", width=max(8, width // 8))
    if command:
        cb.bind("<<ComboboxSelected>>", lambda e: command())
    return cb


def set_option_values(widget, values):
    if HAS_CTK:
        widget.configure(values=values)
    else:
        widget["values"] = values


class Progress:
    def __init__(self, parent):
        if HAS_CTK:
            self.w = ctk.CTkProgressBar(parent, width=260)
            self.w.set(0)
        else:
            self.w = ttk.Progressbar(parent, length=260, maximum=1.0)

    def set(self, v):
        v = max(0.0, min(1.0, float(v)))
        if HAS_CTK:
            self.w.set(v)
        else:
            self.w["value"] = v


def make_tree(parent, columns, height=15, selectmode="extended"):
    """columns: list of (id, heading, width, anchor). Returns (frame, tree)."""
    fr = ttk.Frame(parent)
    tree = ttk.Treeview(fr, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode=selectmode)
    for cid, head, width, anchor in columns:
        tree.heading(cid, text=head)
        tree.column(cid, width=width, anchor=anchor, stretch=(cid in ("narration", "name", "nature", "rule", "file")))
    vs = ttk.Scrollbar(fr, orient="vertical", command=tree.yview)
    hs = ttk.Scrollbar(fr, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    fr.rowconfigure(0, weight=1)
    fr.columnconfigure(0, weight=1)
    return fr, tree


def guess_label(path):
    """'SBI_Statement_xx9723_Apr.pdf' -> 'SBI - 9723'."""
    stem = os.path.splitext(os.path.basename(path))[0]
    up = stem.upper().replace("_", " ").replace("-", " ")
    banks = ["SBI", "HDFC", "ICICI", "AXIS", "KOTAK", "YES", "PNB", "BOB", "BARODA", "CANARA", "UNION", "IDBI",
             "IDFC", "INDUSIND", "FEDERAL", "COSMOS", "SARASWAT", "BOM", "MAHARASHTRA", "RBL", "AU", "BANDHAN",
             "CITI", "HSBC", "DBS", "UCO", "JANATA", "CENTRAL", "INDIAN"]
    bank = next((b for b in banks if re.search(rf"(?<![A-Z]){b}(?![A-Z])", up)), "")
    nums = re.findall(r"\d{4,}", up)
    # keep masked/last-4 numbers and real account numbers; drop years and dates
    nums = [n for n in nums if (len(n) == 4 and not re.fullmatch(r"(19|20)\d{2}", n)) or len(n) >= 9]
    acct = max(nums, key=len)[-4:] if nums else ""
    if bank and acct:
        return f"{bank} - {acct}"
    if bank:
        return bank
    return stem[:28]


class TaskRunner:
    """Runs slow work in a background thread so the window never freezes.
    The worker only puts messages on a queue; the Tk thread reads them."""

    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        self._poll()

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "progress":
                    frac, msg = payload
                    self.root.set_progress(frac, msg)
                elif kind == "call":
                    fn, args = payload
                    try:
                        fn(*args)
                    except Exception:
                        log_exception("UI callback")
                        self.root.show_error("Something went wrong while updating the screen.")
        except queue.Empty:
            pass
        try:
            self.root.after(100, self._poll)
        except tk.TclError:
            pass

    def call_ui(self, fn, *args):
        self.q.put(("call", (fn, args)))

    def progress(self, frac, msg):
        self.q.put(("progress", (frac, msg)))

    def run(self, work, on_done=None, on_error=None, busy_msg="Working…"):
        self.busy = True
        self.root.set_progress(0, busy_msg)

        def target():
            try:
                res = work(self.progress)
            except FriendlyError as exc:
                self.q.put(("call", (self._finish_err, (exc, on_error))))
                return
            except Exception as exc:
                log_exception("background task")
                self.q.put(("call", (self._finish_err, (exc, on_error))))
                return
            self.q.put(("call", (self._finish_ok, (res, on_done))))
        threading.Thread(target=target, daemon=True).start()

    def _finish_ok(self, res, on_done):
        self.busy = False
        self.root.set_progress(1.0, "Done")
        if on_done:
            on_done(res)

    def _finish_err(self, exc, on_error):
        self.busy = False
        self.root.set_progress(0, "Stopped")
        if on_error:
            on_error(exc)
        elif isinstance(exc, FriendlyError):
            self.root.show_error(str(exc))
        else:
            self.root.show_error("An unexpected problem occurred. The technical details were written to "
                                 f"{os.path.basename(LOG_PATH)}.")


# ---- choose the root class (with drag & drop when available) ----------------
if HAS_CTK and HAS_DND:
    class _RootBase(ctk.CTk, TkinterDnD.DnDWrapper):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            try:
                self.TkdndVersion = TkinterDnD._require(self)
                self.dnd_ok = True
            except Exception:
                self.dnd_ok = False
elif HAS_CTK:
    class _RootBase(ctk.CTk):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.dnd_ok = False
elif HAS_DND:
    class _RootBase(TkinterDnD.Tk):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.dnd_ok = True
else:
    class _RootBase(tk.Tk):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.dnd_ok = False


class FileEntry:
    """One row of the Files list: a file, or ONE worksheet of a multi-sheet
    Excel workbook (each worksheet is a separate bank account)."""

    def __init__(self, path, sheet=None):
        self.path = path
        self.sheet = sheet
        self.name = os.path.basename(path) + (f"  ›  {sheet}" if sheet else "")
        self.ext = os.path.splitext(path)[1].lower()
        self.type = {".pdf": "PDF", ".xlsx": "Excel", ".xlsm": "Excel", ".xls": "Excel (xls)", ".csv": "CSV"}.get(self.ext, "?")
        if sheet:
            self.type += " sheet"
        self.label = sheet.strip() if sheet else guess_label(path)
        self.status = "Waiting"
        self.size_info = ""
        self.password = None
        self.statement = None       # parsed Statement (cached)
        self.error = None
        self.skipped = None         # reason text when the worksheet has no transactions


class App(_RootBase):
    STEPS = ["Step 1: Add files", "Step 2: Client details", "Step 3: Process", "Step 4: Review", "Step 5: Export"]
    PAGES = ["Files", "Client & Categories", "Review", "Export", "PDF to Excel", "Settings"]

    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1280x800")
        self.minsize(1050, 650)
        self.settings = load_settings()
        if HAS_CTK:
            ctk.set_appearance_mode(self.settings.get("appearance", "Light"))
            ctk.set_default_color_theme("green")
        self.report_callback_exception = self._tk_error
        self.profile = ClientProfile()
        self.profile_path = None
        self.files = []                 # list[FileEntry]
        self.skip_notes = []            # worksheets without transactions (Summary notes)
        self.session_passwords = []
        self.statements = []            # processed statements
        self.manual_overrides = {}      # key -> (category, rule)
        self.api_key = self.settings.get("api_key", "") if self.settings.get("remember_key") else ""
        self.tasks = TaskRunner(self)
        self.current_page = None
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_page("Files")
        log.info("App started (ctk=%s, dnd=%s)", HAS_CTK, getattr(self, "dnd_ok", False))

    # ------------------------------------------------------------------ basics
    def _tk_error(self, exc, val, tb):
        log.error("Tk callback error\n%s", "".join(traceback.format_exception(exc, val, tb)))
        self.show_error("Something went wrong. The technical details were written to "
                        f"{os.path.basename(LOG_PATH)}.")

    def show_error(self, msg, title="Problem"):
        messagebox.showerror(title, msg, parent=self)

    def show_info(self, msg, title="Information"):
        messagebox.showinfo(title, msg, parent=self)

    def _on_close(self):
        # Important when launched from IDLE: just destroy the window,
        # never sys.exit().
        try:
            save_settings(self.settings)
        finally:
            self.destroy()

    def set_progress(self, frac, msg):
        self.progress.set(frac)
        self.status_var.set(msg)

    # ------------------------------------------------------------------ layout
    def _build(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        # Top bar: title + step indicator + theme switch
        top = mk_frame(self)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        mk_label(top, "Bank Statement Categoriser", 18, True).pack(side="left", padx=10, pady=6)
        self.step_labels = []
        stepbar = mk_frame(top, transparent=True)
        stepbar.pack(side="left", padx=20)
        for i, s in enumerate(self.STEPS):
            lb = mk_label(stepbar, s, 12)
            lb.pack(side="left", padx=4)
            self.step_labels.append(lb)
            if i < len(self.STEPS) - 1:
                mk_label(stepbar, "→", 12).pack(side="left")
        self.theme_var = tk.StringVar(value=self.settings.get("appearance", "Light"))
        if HAS_CTK:
            mk_option(top, ["Light", "Dark", "System"], self.theme_var, self._change_theme, width=100).pack(side="right", padx=10)
            mk_label(top, "Theme:", 12).pack(side="right")
        # Sidebar
        side = mk_frame(self)
        side.grid(row=1, column=0, sticky="ns", padx=(8, 4), pady=4)
        mk_label(side, "Bank Statement Categoriser", 12, True).pack(padx=12, pady=(14, 0))
        mk_label(side, "by Deven Sheth", 11).pack(padx=12, pady=(0, 14))
        self.nav_buttons = {}
        for i, p in enumerate(self.PAGES, 1):
            b = mk_button(side, f"{i}. {p}", lambda p=p: self.show_page(p), kind="grey", width=190)
            b.pack(padx=10, pady=4, fill="x")
            self.nav_buttons[p] = b
        # Content
        self.content = mk_frame(self)
        self.content.grid(row=1, column=1, sticky="nsew", padx=(4, 8), pady=4)
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)
        self.pages = {}
        for p, builder in (("Files", self._build_files), ("Client & Categories", self._build_client),
                           ("Review", self._build_review), ("Export", self._build_export),
                           ("PDF to Excel", self._build_pdf), ("Settings", self._build_settings)):
            fr = mk_frame(self.content, transparent=True)
            fr.grid(row=0, column=0, sticky="nsew")
            builder(fr)
            self.pages[p] = fr
        # Bottom bar
        bottom = mk_frame(self)
        bottom.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 8))
        self.status_var = tk.StringVar(value="Ready.")
        mk_label(bottom, textvariable=self.status_var, size=12).pack(side="left", padx=10, pady=6)
        self.progress = Progress(bottom)
        self.progress.w.pack(side="left", padx=10)
        self.next_btn = mk_button(bottom, "Next ▶", self.go_next, kind="primary", width=120)
        self.next_btn.pack(side="right", padx=8, pady=6)
        self.back_btn = mk_button(bottom, "◀ Back", self.go_back, kind="grey", width=100)
        self.back_btn.pack(side="right", padx=4, pady=6)
        self._style_trees()

    def _change_theme(self):
        mode = self.theme_var.get()
        if HAS_CTK:
            ctk.set_appearance_mode(mode)
        self.settings["appearance"] = mode
        save_settings(self.settings)
        self._style_trees()

    def _is_dark(self):
        return HAS_CTK and ctk.get_appearance_mode() == "Dark"

    def _style_trees(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        if self._is_dark():
            bg, fg, head = "#2B2B2B", "#EAEAEA", "#3A3A3A"
        else:
            bg, fg, head = "#FFFFFF", "#1E1E1E", "#E4E9F0"
        st.configure("Treeview", background=bg, fieldbackground=bg, foreground=fg, rowheight=24,
                     font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background=head, foreground=fg, font=("Segoe UI", 10, "bold"))
        st.map("Treeview", background=[("selected", "#3B7DD8")], foreground=[("selected", "#FFFFFF")])
        for tree in getattr(self, "_trees", []):
            self._tag_colors(tree)

    def _tag_colors(self, tree):
        dark = self._is_dark()
        tree.tag_configure("suspense", background="#5A4D1E" if dark else "#FFF2CC")
        tree.tag_configure("low", background="#5A3A1E" if dark else "#FCE4D6")
        tree.tag_configure("mismatch", foreground="#FF6B6B" if dark else "#C00000")
        tree.tag_configure("error", foreground="#FF6B6B" if dark else "#C00000")
        tree.tag_configure("ok", foreground="#5FD38D" if dark else "#1E7B45")
        tree.tag_configure("ai", background="#1E3F5A" if dark else "#DDEBF7")

    def _register_tree(self, tree):
        self._trees = getattr(self, "_trees", []) + [tree]
        self._tag_colors(tree)

    # ------------------------------------------------------------------ navigation
    def show_page(self, name):
        self.pages[name].tkraise()
        self.current_page = name
        for p, b in self.nav_buttons.items():
            if HAS_CTK:
                b.configure(fg_color=BLUE if p == name else GREY)
        step = {"Files": 0, "Client & Categories": 1, "Review": 3, "Export": 4}.get(name)
        for i, lb in enumerate(self.step_labels):
            active = (i == step)
            if HAS_CTK:
                lb.configure(text_color=(BLUE if active else ("gray60" if not self._is_dark() else "gray70")),
                             font=ui_font(12, active))
            else:
                lb.configure(font=ui_font(12, active))
        if name == "Review":
            self.refresh_review()
        elif name == "Export":
            self.refresh_export()
        elif name == "Client & Categories":
            self.refresh_category_lists()

    def go_next(self):
        p = self.current_page
        if p == "Files":
            self.show_page("Client & Categories")
        elif p == "Client & Categories":
            self.process()
        elif p == "Review":
            self.show_page("Export")
        elif p == "Export":
            self.export()

    def go_back(self):
        order = ["Files", "Client & Categories", "Review", "Export"]
        if self.current_page in order:
            i = order.index(self.current_page)
            self.show_page(order[max(0, i - 1)])
        else:
            self.show_page("Files")

    # ================================================================== FILES
    def _build_files(self, fr):
        fr.columnconfigure(0, weight=1)
        fr.rowconfigure(2, weight=1)
        mk_label(fr, "Step 1 — Add bank statements (PDF / Excel / CSV)", 16, True).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        bar = mk_frame(fr, transparent=True)
        bar.grid(row=1, column=0, sticky="ew", padx=10, pady=6)
        mk_button(bar, "➕ Add Files", self.add_files_dialog, kind="primary", width=120).pack(side="left", padx=3)
        mk_button(bar, "Remove selected", self.remove_files, kind="grey", width=130).pack(side="left", padx=3)
        mk_button(bar, "Clear all", self.clear_files, kind="grey", width=90).pack(side="left", padx=3)
        mk_button(bar, "Move up", lambda: self.move_file(-1), kind="grey", width=90).pack(side="left", padx=3)
        mk_button(bar, "Move down", lambda: self.move_file(1), kind="grey", width=90).pack(side="left", padx=3)
        mk_button(bar, "Preview extracted rows", self.preview_selected, kind="receipt", width=170).pack(side="left", padx=3)
        tf, self.file_tree = make_tree(fr, [("file", "File name", 330, "w"), ("type", "Type", 80, "center"),
                                            ("size", "Pages/Rows", 110, "center"), ("status", "Status", 300, "w"),
                                            ("label", "Bank / Account Label (double-click to edit)", 260, "w")], height=14)
        tf.grid(row=2, column=0, sticky="nsew", padx=10, pady=4)
        self._register_tree(self.file_tree)
        self.file_tree.bind("<Double-1>", self._edit_label_cell)
        opts = mk_frame(fr, transparent=True)
        opts.grid(row=3, column=0, sticky="ew", padx=10, pady=6)
        self.merge_var = tk.BooleanVar(value=True)
        mk_check(opts, "Merge files with the same Account Label into one sheet (sorted by date, exact duplicates removed)",
                 self.merge_var).pack(side="left")
        hint = ("Tip: drag & drop files onto the list." if getattr(self, "dnd_ok", False)
                else "Tip: use 'Add Files' to select several files at once.")
        mk_label(fr, hint + "  Give monthly statements of the same account the same label to merge them.",
                 11, color="gray50").grid(row=4, column=0, sticky="w", padx=12, pady=(0, 8))
        if getattr(self, "dnd_ok", False):
            try:
                self.file_tree.drop_target_register(DND_FILES)
                self.file_tree.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                log_exception("dnd register")

    def _on_drop(self, event):
        paths = [p for p in self.tk.splitlist(event.data)]
        self.add_files(paths)

    def add_files_dialog(self):
        paths = filedialog.askopenfilenames(
            parent=self, title="Select bank statements",
            filetypes=[("Bank statements", "*.pdf *.xlsx *.xlsm *.xls *.csv"), ("PDF", "*.pdf"),
                       ("Excel", "*.xlsx *.xls *.xlsm"), ("CSV", "*.csv"), ("All files", "*.*")])
        if paths:
            self.add_files(paths)

    def add_files(self, paths):
        added = []
        known = {(f.path, f.sheet) for f in self.files}
        for p in paths:
            p = os.path.abspath(p)
            ext = os.path.splitext(p)[1].lower()
            if ext not in SUPPORTED_EXT:
                continue
            # A workbook with several worksheets: every worksheet is its own
            # bank account and gets its own row (and its own output sheet).
            sheets = [None]
            if ext in (".xlsx", ".xlsm", ".xls"):
                names = excel_sheet_names(p)
                if len(names) > 1:
                    sheets = names
            for sh in sheets:
                if (p, sh) in known:
                    continue
                fe = FileEntry(p, sh)
                self.files.append(fe)
                added.append(fe)
        # once these are read: one label per bank account + ask the client name
        self._name_batch = getattr(self, "_name_batch", []) + added
        if any(fe.sheet for fe in added):
            self.status_var.set(f"{len(added)} worksheet(s)/file(s) added — each worksheet is treated as a "
                                "separate bank account (sheet name = Account Label).")
        self.refresh_file_tree()
        for fe in added:
            self.load_file(fe)

    def load_file(self, fe):
        """Parse one file in the background (asks for a password if needed)."""
        if fe.ext == ".pdf" and fe.sheet:
            return                      # extra statement of a PDF: read together with its file
        fe.status = "Reading…"
        self.refresh_file_tree()
        if fe.ext == ".pdf" and fe.password is None and pdf_is_encrypted(fe.path):
            for pw in self.session_passwords:
                try:
                    open_pdf(fe.path, pw).close()
                    fe.password = pw
                    break
                except Exception:
                    continue
            if fe.password is None:
                self.ask_password(fe)
                return

        def work(progress):
            return load_statement_file(fe.path, fe.password, progress, sheet=fe.sheet)

        def mark(entry, st):
            entry.statement = st
            entry.error = None
            entry.skipped = None
            mism = sum(1 for r in st.rows if r["bal_ok"] is False)
            pages = getattr(st, "page_count", None)
            entry.size_info = f"{pages} pages" if pages else f"{len(st.rows)} rows"
            entry.status = f"✔ {len(st.rows)} transactions" + (f" — ⚠ {mism} balance mismatch(es)" if mism else "") \
                + (f" ({st.method})" if entry.ext == ".pdf" else "")

        def done(st):
            mark(fe, st)
            # A PDF that holds more than one statement (another account, the
            # fixed-deposit statements…): each extra statement gets its own
            # row right below the file, already read.
            known = {(f.path, f.sheet) for f in self.files}
            pos = self.files.index(fe) + 1 if fe in self.files else len(self.files)
            for part_label, xs in getattr(st, "extra_parts", []):
                if (fe.path, part_label) in known:
                    continue
                pe = FileEntry(fe.path, part_label)
                pe.type = "PDF part"
                pe.label = f"{fe.label} - {part_label}"
                pe.password = fe.password
                mark(pe, xs)
                self.files.insert(pos, pe)
                pos += 1
            self.refresh_file_tree()
            self.statements = []        # needs re-processing
            self.after(80, self._batch_finished)

        def err(exc):
            if isinstance(exc, PasswordRequired):
                fe.password = None
                self.ask_password(fe, wrong=exc.wrong)
                return
            if isinstance(exc, SheetSkipped):
                fe.skipped = str(exc)
                fe.statement = None
                fe.status = "— skipped: " + str(exc).split("—")[-1].strip()[:70]
                self.refresh_file_tree()
                self.after(80, self._batch_finished)
                return
            fe.error = str(exc) if isinstance(exc, FriendlyError) else "Could not read this file (see log)."
            fe.status = "✘ " + fe.error.split("\n")[0][:80]
            self.refresh_file_tree()
            self.after(80, self._batch_finished)
            if isinstance(exc, ScannedPdfError):
                self.show_error(str(exc), "Scanned PDF")
        self.tasks.run(work, done, err, f"Reading {fe.name}…")

    def ask_password(self, fe, wrong=False):
        dlg = PasswordDialog(self, fe.name, wrong)
        self.wait_window(dlg)
        if dlg.result is None:
            fe.status = "✘ Password needed (skipped)"
            fe.error = "Password not given"
            self.refresh_file_tree()
            self.after(80, self._batch_finished)
            return
        pw, remember = dlg.result
        fe.password = pw
        if remember and pw not in self.session_passwords:
            self.session_passwords.append(pw)
        self.load_file(fe)

    def _batch_finished(self):
        """Called after each file is read. When the whole batch of newly added
        files is done: give worksheets/files of one bank account one label
        (-> one sheet) and ask whose statements these are."""
        batch = getattr(self, "_name_batch", [])
        if not batch or any(fe.status in ("Waiting", "Reading…") for fe in batch if fe in self.files):
            return
        self._name_batch = []
        self._link_file_labels()
        sts = [fe.statement for fe in batch if fe.statement]
        if sts:
            self.ask_client_name(sts, [fe.name for fe in batch if fe.statement])

    def _link_file_labels(self):
        ents = [fe for fe in self.files if fe.statement]
        if not ents:
            return
        new = link_same_accounts([(fe.label, fe.statement) for fe in ents])
        changed = [(fe, lab) for fe, lab in zip(ents, new) if lab != fe.label]
        for fe, lab in changed:
            fe.label = lab
        if changed:
            self.refresh_file_tree()
            groups = sorted({lab for _, lab in changed})
            self.status_var.set("Same bank account found in more than one worksheet / file — they now share the label "
                                + ", ".join(f"'{g}'" for g in groups) + " and become ONE sheet "
                                "(entries that repeat are counted once).")

    def ask_client_name(self, statements, sources=()):
        """Ask whose statements these are (every time files are added),
        suggesting the account holder's name printed on the statement."""
        idents = [statement_identity(s) for s in statements]
        detected = next((i["name"] for i in idents if i.get("name")), "")
        current = self.client_var.get().strip()
        src = sources[0] if len(sources) == 1 else f"{len(sources)} statements"
        name = self.prompt_client_name(detected, current, src)
        if not name:
            return
        self.client_var.set(name)
        self.sync_profile_from_ui()
        # the name as printed helps spot transfers to the client's own accounts
        for nm in {name, detected}:
            if nm and nm.upper() not in [v.upper() for v in self.profile.name_variations]:
                self.profile.name_variations.append(nm.upper())
        self.names_var.set(", ".join(self.profile.name_variations))
        self.status_var.set(f"Client: {name}")

    def prompt_client_name(self, detected, current, source):
        dlg = ClientNameDialog(self, detected, current, source)
        self.wait_window(dlg)
        return dlg.result

    def refresh_file_tree(self):
        t = self.file_tree
        sel = t.selection()
        t.delete(*t.get_children())
        for i, fe in enumerate(self.files):
            tag = "error" if fe.status.startswith("✘") else ("ok" if fe.status.startswith("✔") else "")
            t.insert("", "end", iid=str(i), values=(fe.name, fe.type, fe.size_info, fe.status, fe.label), tags=(tag,))
        for s in sel:
            if t.exists(s):
                t.selection_add(s)

    def _selected_files(self):
        return [int(i) for i in self.file_tree.selection()]

    def remove_files(self):
        for i in sorted(self._selected_files(), reverse=True):
            del self.files[i]
        self.statements = []
        self.refresh_file_tree()

    def clear_files(self):
        if self.files and messagebox.askyesno("Clear all", "Remove all files from the list?", parent=self):
            self.files = []
            self.statements = []
            self.refresh_file_tree()

    def move_file(self, delta):
        sel = self._selected_files()
        if len(sel) != 1:
            return
        i = sel[0]
        j = i + delta
        if 0 <= j < len(self.files):
            self.files[i], self.files[j] = self.files[j], self.files[i]
            self.refresh_file_tree()
            self.file_tree.selection_set(str(j))

    def _edit_label_cell(self, event):
        t = self.file_tree
        item = t.identify_row(event.y)
        col = t.identify_column(event.x)
        if not item:
            return
        if col != "#5":
            self.preview_selected()
            return
        x, y, w, h = t.bbox(item, col)
        fe = self.files[int(item)]
        var = tk.StringVar(value=fe.label)
        ent = ttk.Entry(t, textvariable=var)
        ent.place(x=x, y=y, width=w, height=h)
        ent.focus_set()
        ent.select_range(0, "end")

        def commit(_e=None):
            fe.label = var.get().strip() or fe.label
            ent.destroy()
            self.statements = []
            self.refresh_file_tree()
        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", commit)
        ent.bind("<Escape>", lambda e: ent.destroy())

    def preview_selected(self):
        sel = self._selected_files()
        if not sel:
            self.show_info("Select a file in the list first.")
            return
        fe = self.files[sel[0]]
        if not fe.statement:
            self.show_info(fe.error or "This file has not been read yet.")
            return
        PreviewWindow(self, fe.statement, f"Preview — {fe.name}")

    # ================================================================== CLIENT
    def _build_client(self, fr):
        fr.columnconfigure(0, weight=1)
        fr.columnconfigure(1, weight=1)
        fr.rowconfigure(3, weight=1)
        mk_label(fr, "Step 2 — Client details & categories", 16, True).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 4))
        form = mk_frame(fr)
        form.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=4)
        self.client_var = tk.StringVar()
        self.fy_var = tk.StringVar(value=self.profile.fy)
        self.accts_var = tk.StringVar()
        self.names_var = tk.StringVar()
        mk_label(form, "Client Name:").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        mk_entry(form, self.client_var, 260).grid(row=0, column=1, sticky="w", padx=4)
        mk_label(form, "Financial Year:").grid(row=0, column=2, sticky="w", padx=8)
        mk_option(form, FY_CHOICES, self.fy_var, width=110).grid(row=0, column=3, sticky="w", padx=4)
        mk_label(form, "Own account numbers (comma separated):").grid(row=1, column=0, columnspan=1, sticky="w", padx=8, pady=4)
        mk_entry(form, self.accts_var, 420).grid(row=1, column=1, columnspan=3, sticky="w", padx=4)
        mk_label(form, "Client name variations (comma separated):").grid(row=2, column=0, sticky="w", padx=8, pady=4)
        mk_entry(form, self.names_var, 420).grid(row=2, column=1, columnspan=3, sticky="w", padx=4)
        # Category mode: Auto builds the list from the client's own entries
        # each time 'Process' runs (§6B); My list keeps the list as typed.
        self.catmode_var = tk.StringVar(value="Auto — build from this client's transactions")
        mk_label(form, "Categories:").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        mk_option(form, ["Auto — build from this client's transactions", "My list — use the categories below as they are"], self.catmode_var,
                  command=lambda _v=None: self.sync_profile_from_ui(), width=420).grid(row=3, column=1, columnspan=3, sticky="w", padx=4)
        pb = mk_frame(form, transparent=True)
        pb.grid(row=0, column=4, rowspan=4, sticky="e", padx=10)
        mk_button(pb, "Load profile…", self.load_profile, kind="grey", width=130).pack(pady=2)
        mk_button(pb, "Save profile", self.save_profile, kind="primary", width=130).pack(pady=2)
        mk_button(pb, "New client", self.new_profile, kind="grey", width=130).pack(pady=2)
        form.columnconfigure(4, weight=1)

        mk_label(fr, "Category Manager — in Auto mode this list is built from the transactions when you press Process "
                     "(categories you add or edit here are kept). 'Suspense' always exists.", 12, True).grid(
            row=2, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 2))
        self.cat_trees = {}
        for col, (d, title, kind) in enumerate((("C", "RECEIPT categories (money IN)", "receipt"),
                                                ("D", "PAYMENT categories (money OUT)", "payment"))):
            box = mk_frame(fr)
            box.grid(row=3, column=col, sticky="nsew", padx=10, pady=4)
            box.rowconfigure(1, weight=1)
            box.columnconfigure(0, weight=1)
            mk_label(box, title, 13, True, color=(GREEN if d == "C" else SALMON)).grid(row=0, column=0, sticky="w", padx=8, pady=4)
            tf, tree = make_tree(box, [("name", "Category", 170, "w"), ("nature", "Nature (description)", 330, "w")],
                                 height=10, selectmode="browse")
            tf.grid(row=1, column=0, sticky="nsew", padx=6)
            self._register_tree(tree)
            tree.bind("<Double-1>", lambda e, d=d: self.edit_category(d))
            self.cat_trees[d] = tree
            bb = mk_frame(box, transparent=True)
            bb.grid(row=2, column=0, sticky="w", padx=6, pady=6)
            mk_button(bb, "Add", lambda d=d: self.add_category(d), kind=kind, width=70).pack(side="left", padx=2)
            mk_button(bb, "Edit", lambda d=d: self.edit_category(d), kind="grey", width=70).pack(side="left", padx=2)
            mk_button(bb, "Delete", lambda d=d: self.delete_category(d), kind="grey", width=70).pack(side="left", padx=2)
            mk_button(bb, "Up", lambda d=d: self.move_category(d, -1), kind="grey", width=50).pack(side="left", padx=2)
            mk_button(bb, "Down", lambda d=d: self.move_category(d, 1), kind="grey", width=60).pack(side="left", padx=2)
        bottom = mk_frame(fr, transparent=True)
        bottom.grid(row=4, column=0, columnspan=2, sticky="ew", padx=10, pady=6)
        mk_button(bottom, "Learned rules…", self.open_learned_rules, kind="grey", width=140).pack(side="left", padx=3)
        mk_button(bottom, "Nature → Category mapping…", self.open_mapping, kind="grey", width=210).pack(side="left", padx=3)
        mk_button(bottom, "Step 3: Process ▶", self.process, kind="primary", width=170).pack(side="right", padx=3)
        self.refresh_client_fields()

    def refresh_client_fields(self):
        p = self.profile
        self.client_var.set(p.client_name)
        self.fy_var.set(p.fy)
        self.accts_var.set(", ".join(p.own_accounts))
        self.names_var.set(", ".join(p.name_variations))
        self.catmode_var.set("My list — use the categories below as they are" if p.category_mode == CATEGORY_MODE_MANUAL else "Auto — build from this client's transactions")
        self.refresh_category_lists()

    def sync_profile_from_ui(self):
        p = self.profile
        p.client_name = self.client_var.get().strip()
        p.fy = self.fy_var.get().strip() or p.fy
        p.own_accounts = [a.strip() for a in re.split(r"[,;\n]+", self.accts_var.get()) if a.strip()]
        p.name_variations = [a.strip() for a in re.split(r"[,;\n]+", self.names_var.get()) if a.strip()]
        if hasattr(self, "catmode_var"):
            p.category_mode = CATEGORY_MODE_MANUAL if self.catmode_var.get().startswith("My") else CATEGORY_MODE_AUTO
        p.ensure_suspense()

    def refresh_category_lists(self):
        if not hasattr(self, "cat_trees"):
            return
        for d, tree in self.cat_trees.items():
            sel = tree.selection()
            tree.delete(*tree.get_children())
            for i, c in enumerate(self.profile.categories(d)):
                tree.insert("", "end", iid=str(i), values=(c["name"], c.get("nature", "")),
                            tags=(("suspense",) if c["name"] == SUSPENSE else ()))
            for s in sel:
                if tree.exists(s):
                    tree.selection_set(s)

    def _sel_cat(self, d):
        sel = self.cat_trees[d].selection()
        return int(sel[0]) if sel else None

    def add_category(self, d):
        dlg = CategoryDialog(self, "Add category", "", "")
        self.wait_window(dlg)
        if dlg.result:
            name, nature = dlg.result
            if name.lower() in [n.lower() for n in self.profile.category_names(d)]:
                self.show_error(f"A category called '{name}' already exists.")
                return
            lst = self.profile.categories(d)
            # insert before Suspense so Suspense stays last
            pos = next((i for i, c in enumerate(lst) if c["name"] == SUSPENSE), len(lst))
            lst.insert(pos, {"name": name, "nature": nature, "custom": True})
            self._categories_changed()

    def edit_category(self, d):
        i = self._sel_cat(d)
        if i is None:
            return
        c = self.profile.categories(d)[i]
        dlg = CategoryDialog(self, "Edit category", c["name"], c.get("nature", ""), lock_name=(c["name"] == SUSPENSE))
        self.wait_window(dlg)
        if dlg.result:
            old = c["name"]
            name, nature = dlg.result
            if name != old and name.lower() in [n.lower() for n in self.profile.category_names(d)]:
                self.show_error(f"A category called '{name}' already exists.")
                return
            c["name"], c["nature"] = name, nature
            c["custom"] = True    # edited by staff: Auto mode keeps it
            if name != old:       # keep learned rules / mappings pointing at it
                for lr in self.profile.learned_rules:
                    if lr.get("dir") == d and lr.get("category") == old:
                        lr["category"] = name
                for k, v in list(self.profile.nature_map.get(d, {}).items()):
                    if v == old:
                        self.profile.nature_map[d][k] = name
                for st in self.statements:
                    for r in st.rows:
                        if r.get("dir") == d and r.get("category") == old:
                            r["category"] = name
            self._categories_changed()

    def delete_category(self, d):
        i = self._sel_cat(d)
        if i is None:
            return
        c = self.profile.categories(d)[i]
        if c["name"] == SUSPENSE:
            self.show_error("'Suspense' cannot be deleted — it is the safety net for unidentified transactions.")
            return
        if messagebox.askyesno("Delete category", f"Delete '{c['name']}'? Transactions in it will be re-categorised.", parent=self):
            del self.profile.categories(d)[i]
            for k, v in list(self.profile.nature_map.get(d, {}).items()):
                if v == c["name"]:
                    del self.profile.nature_map[d][k]
            for st in self.statements:
                for r in st.rows:
                    if r.get("dir") == d and r.get("category") == c["name"]:
                        r["manual"] = False
            self._categories_changed()

    def move_category(self, d, delta):
        i = self._sel_cat(d)
        if i is None:
            return
        lst = self.profile.categories(d)
        j = i + delta
        if 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            self.refresh_category_lists()
            self.cat_trees[d].selection_set(str(j))

    def _categories_changed(self):
        self.profile.ensure_suspense()
        self.refresh_category_lists()
        if self.statements:
            self.recategorise()

    def load_profile(self):
        os.makedirs(PROFILES_DIR, exist_ok=True)
        path = filedialog.askopenfilename(parent=self, initialdir=PROFILES_DIR, title="Load client profile",
                                          filetypes=[("Client profile", "*.json")])
        if not path:
            return
        try:
            self.profile = ClientProfile.load(path)
            self.profile_path = path
        except Exception:
            log_exception("load profile")
            self.show_error("That file is not a valid client profile.")
            return
        self.refresh_client_fields()
        if self.statements:
            self.recategorise()
        self.status_var.set(f"Loaded profile {os.path.basename(path)}")

    def save_profile(self, quiet=False):
        self.sync_profile_from_ui()
        if not self.profile.client_name:
            if not quiet:
                self.show_error("Please enter the Client Name first.")
            return None
        try:
            path = self.profile.save(self.profile_path if self.profile_path and
                                     os.path.basename(self.profile_path).startswith(safe_file_part(self.profile.client_name)) else None)
            self.profile_path = path
            if not quiet:
                self.status_var.set(f"Profile saved: {os.path.relpath(path, APP_DIR)}")
            return path
        except Exception:
            log_exception("save profile")
            if not quiet:
                self.show_error("Could not save the profile (see log).")
            return None

    def new_profile(self):
        if messagebox.askyesno("New client", "Start a new client? (Categories will be built from the new client's "
                               "own transactions when you press Process.)", parent=self):
            self.profile = ClientProfile()
            self.profile_path = None
            self.refresh_client_fields()

    def open_learned_rules(self):
        LearnedRulesWindow(self)

    def open_mapping(self):
        if not self.statements:
            self.show_info("Process the statements first (Step 3) — the mapping table lists the natures found in the data.")
            return
        MappingWindow(self)

    # ================================================================== PROCESS
    def process(self):
        if self.tasks.busy:
            self.show_info("Please wait — still reading files.")
            return
        self.sync_profile_from_ui()
        ready = [f for f in self.files if f.statement]
        if not ready:
            self.show_error("No readable statements yet. Add files in Step 1 (and wait until their status shows ✔).")
            return
        bad = [f.name for f in self.files if not f.statement and not f.skipped]
        # Worksheets with no transactions -> a note on the Summary sheet
        self.skip_notes = [f.skipped for f in self.files if f.skipped]
        if bad and not messagebox.askyesno("Some files skipped",
                                           "These files could not be read and will be skipped:\n\n" + "\n".join(bad) +
                                           "\n\nContinue with the others?", parent=self):
            return
        if not self.profile.client_name:
            if not messagebox.askyesno("Client name", "Client Name is empty. Continue anyway?", parent=self):
                return
        merge = self.merge_var.get()
        loaded = [(f.label, copy.deepcopy(f.statement)) for f in ready]
        profile = self.profile

        def work(progress):
            progress(0.05, "Merging statements…")
            sts = group_and_merge(loaded, merge)
            categorise_all(sts, profile, progress)
            return sts

        def done(sts):
            self.statements = sts
            self._reapply_manual()
            self.refresh_client_fields()        # auto-built categories / own accounts found
            dup = sum(s.dupes_removed for s in sts)
            n = sum(len(s.rows) for s in sts)
            msg = f"Processed {n} transactions in {len(sts)} account sheet(s)."
            if profile.category_mode == CATEGORY_MODE_AUTO:
                msg += (f" Categories built from the transactions: {len(profile.category_names('C'))} receipt / "
                        f"{len(profile.category_names('D'))} payment heads (see Client & Categories).")
            if dup:
                msg += f" {dup} exact duplicate row(s) removed while merging."
            self.status_var.set(msg)
            self.show_page("Review")
            if dup:
                self.show_info(msg, "Processing complete")
        self.tasks.run(work, done, busy_msg="Processing…")

    @staticmethod
    def _row_key(st, r):
        return (st.label, r["date"], r["narration"], r["debit"], r["credit"], r.get("balance"))

    def _remember_manual(self, st, r):
        self.manual_overrides[self._row_key(st, r)] = (r["category"], r["rule"])

    def _reapply_manual(self):
        for st in self.statements:
            for r in st.rows:
                k = self._row_key(st, r)
                if k in self.manual_overrides:
                    cat, rule = self.manual_overrides[k]
                    if cat not in self.profile.category_names(r["dir"]):
                        # staff's earlier choice: keep that category in the list
                        lst = self.profile.categories(r["dir"])
                        pos = next((i for i, c in enumerate(lst) if c["name"] == SUSPENSE), len(lst))
                        lst.insert(pos, {"name": cat, "nature": "Chosen by staff", "custom": True})
                    if cat in self.profile.category_names(r["dir"]):
                        r.update(category=cat, rule=rule, confidence=CONF_HIGH, manual=True)

    def recategorise(self):
        """Re-run the engine (keeps manual changes)."""
        if not self.statements:
            return
        eng = CategorisationEngine(self.profile)
        for st in self.statements:
            eng.set_statement(st)
            for r in st.rows:
                if r.get("manual") and r.get("category") not in self.profile.category_names(r.get("dir", "D")):
                    r["manual"] = False
                eng.categorise_row(r)
        apply_statement_rules(self.statements, self.profile)
        self.refresh_category_lists()
        self.refresh_review()

    # ================================================================== REVIEW
    def _build_review(self, fr):
        fr.columnconfigure(0, weight=1)
        fr.rowconfigure(3, weight=1)
        mk_label(fr, "Step 4 — Review categories", 16, True).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        self.counter_var = tk.StringVar(value="No data yet — process the statements first.")
        mk_label(fr, textvariable=self.counter_var, size=13, bold=True, color=BLUE).grid(row=1, column=0, sticky="w", padx=10, pady=2)
        flt = mk_frame(fr, transparent=True)
        flt.grid(row=2, column=0, sticky="ew", padx=10, pady=4)
        self.show_var = tk.StringVar(value="All")
        self.catf_var = tk.StringVar(value="All categories")
        self.bankf_var = tk.StringVar(value="All accounts")
        self.search_var = tk.StringVar()
        mk_label(flt, "Show:").pack(side="left")
        mk_option(flt, ["All", "Suspense only", "Low confidence", "Balance mismatches", "AI suggestions", "Changed by staff"],
                  self.show_var, self.refresh_review, width=160).pack(side="left", padx=4)
        self.catf_menu = mk_option(flt, ["All categories"], self.catf_var, self.refresh_review, width=180)
        self.catf_menu.pack(side="left", padx=4)
        self.bankf_menu = mk_option(flt, ["All accounts"], self.bankf_var, self.refresh_review, width=150)
        self.bankf_menu.pack(side="left", padx=4)
        mk_label(flt, "Search:").pack(side="left", padx=(10, 2))
        se = mk_entry(flt, self.search_var, 200)
        se.pack(side="left")
        se.bind("<Return>", lambda e: self.refresh_review())
        mk_button(flt, "Go", self.refresh_review, kind="grey", width=50).pack(side="left", padx=4)
        cols = [("bank", "Account", 110, "w"), ("date", "Date", 90, "center"), ("narration", "Narration", 380, "w"),
                ("debit", "Debit", 105, "e"), ("credit", "Credit", 105, "e"), ("category", "Assigned Category", 150, "w"),
                ("rule", "Matched Rule", 260, "w"), ("conf", "Confidence", 85, "center"), ("ai", "AI suggestion", 200, "w")]
        tf, self.rev_tree = make_tree(fr, cols, height=18)
        tf.grid(row=3, column=0, sticky="nsew", padx=10, pady=4)
        self._register_tree(self.rev_tree)
        self.rev_tree.bind("<Double-1>", lambda e: self.change_category())
        bb = mk_frame(fr, transparent=True)
        bb.grid(row=4, column=0, sticky="ew", padx=10, pady=6)
        mk_button(bb, "Change category…", self.change_category, kind="primary", width=150).pack(side="left", padx=3)
        mk_button(bb, "Nature → Category mapping…", self.open_mapping, kind="grey", width=210).pack(side="left", padx=3)
        mk_button(bb, "Re-run categorisation", self.recategorise, kind="grey", width=170).pack(side="left", padx=3)
        self.ai_btns = mk_frame(bb, transparent=True)
        self.ai_btns.pack(side="left", padx=10)
        mk_button(self.ai_btns, "🤖 AI suggestions for Suspense", self.run_ai, kind="receipt", width=220).pack(side="left", padx=3)
        mk_button(self.ai_btns, "Accept AI (selected)", lambda: self.accept_ai(False), kind="grey", width=150).pack(side="left", padx=3)
        mk_button(self.ai_btns, "Accept all AI", lambda: self.accept_ai(True), kind="grey", width=110).pack(side="left", padx=3)
        mk_button(self.ai_btns, "Reject AI (selected)", self.reject_ai, kind="grey", width=150).pack(side="left", padx=3)
        self.row_index = {}

    def _all_rows(self):
        for si, st in enumerate(self.statements):
            for ri, r in enumerate(st.rows):
                yield si, ri, st, r

    def update_counter(self):
        n = susp = 0
        rec = pay = 0.0
        for _, _, st, r in self._all_rows():
            n += 1
            susp += r.get("category") == SUSPENSE
            rec += r["credit"]
            pay += r["debit"]
        self.counter_var.set(f"{n:,} transactions  |  {susp:,} in Suspense  |  Receipts ₹{fmt_inr(rec)}  |  Payments ₹{fmt_inr(pay)}")

    def refresh_review(self):
        if not hasattr(self, "rev_tree"):
            return
        ai_on = bool(self.settings.get("ai_enabled") and self.api_key)
        if ai_on:
            self.ai_btns.pack(side="left", padx=10)
        else:
            self.ai_btns.pack_forget()
        t = self.rev_tree
        t.delete(*t.get_children())
        self.row_index = {}
        if not self.statements:
            self.counter_var.set("No data yet — process the statements first (Step 3).")
            return
        cats = sorted(set(self.profile.category_names("C")) | set(self.profile.category_names("D")))
        set_option_values(self.catf_menu, ["All categories"] + cats)
        set_option_values(self.bankf_menu, ["All accounts"] + [s.label for s in self.statements])
        show, catf, bankf = self.show_var.get(), self.catf_var.get(), self.bankf_var.get()
        q = self.search_var.get().strip().upper()
        for si, ri, st, r in self._all_rows():
            if bankf != "All accounts" and st.label != bankf:
                continue
            if catf != "All categories" and r.get("category") != catf:
                continue
            if show == "Suspense only" and r.get("category") != SUSPENSE:
                continue
            if show == "Low confidence" and r.get("confidence") not in (CONF_LOW, CONF_SUSP):
                continue
            if show == "Balance mismatches" and r.get("bal_ok") is not False:
                continue
            if show == "AI suggestions" and not r.get("ai"):
                continue
            if show == "Changed by staff" and not r.get("manual"):
                continue
            if q and q not in r["narration"].upper() and q not in str(r.get("category", "")).upper():
                continue
            tags = []
            if r.get("category") == SUSPENSE:
                tags.append("suspense")
            elif r.get("confidence") == CONF_LOW:
                tags.append("low")
            if r.get("ai"):
                tags.append("ai")
            if r.get("bal_ok") is False:
                tags.append("mismatch")
            iid = f"{si}:{ri}"
            ai_txt = f"→ {r['ai'][0]} ({r['ai'][1]})" if r.get("ai") else ""
            t.insert("", "end", iid=iid, tags=tags, values=(
                st.label, r["date"].strftime("%d-%m-%Y"), r["narration"],
                fmt_inr(r["debit"]) if r["debit"] else "", fmt_inr(r["credit"]) if r["credit"] else "",
                r.get("category", ""), r.get("rule", ""), r.get("confidence", ""), ai_txt))
            self.row_index[iid] = (st, r)
        self.update_counter()

    def _selected_rows(self):
        return [self.row_index[i] for i in self.rev_tree.selection() if i in self.row_index]

    def change_category(self):
        rows = self._selected_rows()
        if not rows:
            self.show_info("Select one or more transactions first.")
            return
        dirs = {r["dir"] for _, r in rows}
        if len(dirs) > 1:
            self.show_error("Your selection mixes receipts and payments. Select only one kind at a time "
                            "(receipts can only go to receipt categories, payments to payment categories).")
            return
        d = dirs.pop()
        st0, r0 = rows[0]
        dlg = ChangeCategoryDialog(self, self.profile.category_names(d), r0.get("category"),
                                   learned_rule_key(r0["narration"]), d, len(rows), r0["narration"])
        self.wait_window(dlg)
        if not dlg.result:
            return
        cat, apply_similar, remember, key = dlg.result
        targets = list(rows)
        if apply_similar and key:
            rx = GuideRule.compile_keyword(key.upper())
            for st, r in ((st, r) for _, _, st, r in self._all_rows()):
                if r.get("dir") == d and rx.search(normalise_narration(r["narration"])) and (st, r) not in targets:
                    targets.append((st, r))
        for st, r in targets:
            r.update(category=cat, manual=True, confidence=CONF_HIGH,
                     rule=("Changed by staff" + (f" (similar to '{key}')" if apply_similar and key else "")), ai=None)
            self._remember_manual(st, r)
        if remember and key:
            self.profile.learned_rules = [lr for lr in self.profile.learned_rules
                                          if not (lr.get("key", "").upper() == key.upper() and lr.get("dir") == d)]
            self.profile.learned_rules.append({"key": key, "dir": d, "category": cat,
                                               "added": dt.date.today().isoformat()})
            if self.profile.client_name:
                self.save_profile(quiet=True)
        self.status_var.set(f"{len(targets)} transaction(s) moved to '{cat}'.")
        self.refresh_review()

    # ---- AI assist -------------------------------------------------------------
    def run_ai(self):
        if not (self.settings.get("ai_enabled") and self.api_key):
            self.show_info("Turn on AI suggestions and enter an API key in Settings first.")
            return
        items = []
        for si, ri, st, r in self._all_rows():
            if r.get("category") == SUSPENSE and not r.get("manual"):
                items.append(((si, ri), r["narration"], r["dir"]))
        if not items:
            self.show_info("There are no Suspense transactions.")
            return
        if not messagebox.askyesno(
                "Send to Claude?",
                f"{len(items)} Suspense narration(s) will be sent to the Claude API with digits masked "
                "(no balances, amounts or account numbers), together with this client's category names.\n\n"
                "Suggestions are shown for you to accept or reject. Continue?", parent=self):
            return
        profile, key = self.profile, self.api_key

        def work(progress):
            return ai_suggest(items, profile, key, progress)

        def done(res):
            for (si, ri), (cat, reason) in res.items():
                self.statements[si].rows[ri]["ai"] = (cat, reason)
            self.show_var.set("AI suggestions")
            self.refresh_review()
            self.show_info(f"Claude suggested a category for {len(res)} of {len(items)} transaction(s). "
                           "Review them and click Accept or Reject.")
        self.tasks.run(work, done, busy_msg="Asking Claude…")

    def accept_ai(self, all_rows):
        rows = [(st, r) for _, _, st, r in self._all_rows()] if all_rows else self._selected_rows()
        n = 0
        for st, r in rows:
            if r.get("ai"):
                cat, reason = r["ai"]
                r.update(category=cat, manual=True, confidence=CONF_MED, rule=f"AI suggestion accepted: {reason}", ai=None)
                self._remember_manual(st, r)
                n += 1
        self.status_var.set(f"Accepted {n} AI suggestion(s).")
        self.refresh_review()

    def reject_ai(self):
        for st, r in self._selected_rows():
            r["ai"] = None
        self.refresh_review()

    # ================================================================== EXPORT
    def _build_export(self, fr):
        fr.columnconfigure(0, weight=1)
        fr.rowconfigure(2, weight=1)
        mk_label(fr, "Step 5 — Verify & export to Excel", 16, True).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        mk_label(fr, "Step 8 checks run on the actual numbers before export:", 12).grid(row=1, column=0, sticky="w", padx=10)
        tf, self.ver_tree = make_tree(fr, [("bank", "Account", 160, "w"), ("res", "", 40, "center"),
                                          ("name", "Check", 380, "w"), ("detail", "Result", 420, "w")],
                                      height=12, selectmode="browse")
        tf.grid(row=2, column=0, sticky="nsew", padx=10, pady=4)
        self._register_tree(self.ver_tree)
        self.ver_tree.bind("<Double-1>", self._show_check_rows)
        mk_label(fr, "Double-click a failed check to see the rows causing it.", 11, color="gray50").grid(row=3, column=0, sticky="w", padx=12)
        out = mk_frame(fr)
        out.grid(row=4, column=0, sticky="ew", padx=10, pady=8)
        out.columnconfigure(1, weight=1)
        self.out_var = tk.StringVar()
        mk_label(out, "Save as:").grid(row=0, column=0, padx=8, pady=8)
        mk_entry(out, self.out_var, 640).grid(row=0, column=1, sticky="ew", padx=4)
        mk_button(out, "Browse…", self.browse_output, kind="grey", width=90).grid(row=0, column=2, padx=4)
        mk_button(out, "📥 Export to Excel", self.export, kind="receipt", width=170).grid(row=0, column=3, padx=8)
        self.check_index = {}

    def refresh_export(self):
        t = self.ver_tree
        t.delete(*t.get_children())
        self.check_index = {}
        if not self.statements:
            return
        for si, st in enumerate(self.statements):
            for ci, ch in enumerate(verify_statement(st, self.profile)):
                mark = "ℹ" if ch.get("info") else ("✔" if ch["ok"] else "✘")
                detail = ch["detail"]
                if not ch["ok"] and isinstance(ch["diff"], float):
                    detail += f" — difference ₹{fmt_inr(ch['diff'])}"
                iid = f"{si}:{ci}"
                t.insert("", "end", iid=iid, values=(st.label, mark, ch["name"], detail),
                         tags=(("ok",) if ch["ok"] and not ch.get("info") else (("error",) if not ch["ok"] else ())))
                self.check_index[iid] = (st, ch)
            if st.dupes_removed:
                t.insert("", "end", values=(st.label, "ℹ", "Duplicate rows removed while merging", str(st.dupes_removed)))
        if not self.out_var.get() and self.files:
            folder = os.path.dirname(self.files[0].path)
            self.sync_profile_from_ui()
            self.out_var.set(os.path.join(folder, default_output_name(self.profile, self.statements)))

    def _show_check_rows(self, event):
        iid = self.ver_tree.identify_row(event.y)
        if iid not in self.check_index:
            return
        st, ch = self.check_index[iid]
        if not ch["rows"]:
            return
        RowsWindow(self, st, ch["rows"], f"{st.label} — {ch['name']}")

    def browse_output(self):
        cur = self.out_var.get()
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                            initialdir=os.path.dirname(cur) if cur else None,
                                            initialfile=os.path.basename(cur) if cur else None,
                                            filetypes=[("Excel workbook", "*.xlsx")])
        if path:
            self.out_var.set(path)

    def export(self):
        if not self.statements:
            self.show_error("Nothing to export yet — process the statements first.")
            return
        self.sync_profile_from_ui()
        self.refresh_export()
        out = self.out_var.get().strip()
        if not out:
            self.browse_output()
            out = self.out_var.get().strip()
            if not out:
                return
        if not out.lower().endswith(".xlsx"):
            out += ".xlsx"
        inputs = {os.path.abspath(f.path).lower() for f in self.files}
        if os.path.abspath(out).lower() in inputs:
            self.show_error("The output file cannot be one of the input statements. Choose another name.")
            return
        failed = [(st.label, ch) for st in self.statements for ch in verify_statement(st, self.profile)
                  if not ch["ok"]]
        if failed:
            lines = "\n".join(f"• {lbl}: {ch['name']} — {ch['detail']}" for lbl, ch in failed)
            if not messagebox.askyesno("Checks failed",
                                       "Some verification checks FAILED:\n\n" + lines +
                                       "\n\nYou can still export (the issues are flagged in the workbook). Export anyway?",
                                       icon="warning", parent=self):
                return
        if os.path.exists(out) and not messagebox.askyesno("Replace file?", f"{os.path.basename(out)} already exists. Replace it?", parent=self):
            return
        statements, profile = self.statements, self.profile
        notes = list(getattr(self, "skip_notes", []))

        def work(progress):
            progress(0.3, "Writing Excel workbook…")
            return export_workbook(statements, profile, out, notes=notes)[0]

        def done(path):
            if self.profile.client_name:
                self.save_profile(quiet=True)
            self.status_var.set(f"Saved {path}")
            SavedDialog(self, path)

        def err(exc):
            if isinstance(exc, PermissionError) or "Permission denied" in str(exc):
                self.show_error("Could not save — the file is probably open in Excel. Close it and try again.")
            elif isinstance(exc, FriendlyError):
                self.show_error(str(exc))
            else:
                self.show_error("Could not save the workbook (details in the log file).")
        self.tasks.run(work, done, err, "Exporting…")

    # ================================================================== PDF TO EXCEL
    def _build_pdf(self, fr):
        fr.columnconfigure(0, weight=1)
        fr.rowconfigure(3, weight=1)
        mk_label(fr, "PDF to Excel — convert only (no categorisation)", 16, True).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        bar = mk_frame(fr, transparent=True)
        bar.grid(row=1, column=0, sticky="ew", padx=10, pady=6)
        self.pdf_path_var = tk.StringVar()
        mk_button(bar, "Select PDF…", self.pdf_select, kind="primary", width=120).pack(side="left", padx=3)
        mk_entry(bar, self.pdf_path_var, 520).pack(side="left", padx=6)
        mk_button(bar, "Convert", self.pdf_convert, kind="receipt", width=100).pack(side="left", padx=3)
        mk_button(bar, "Save as Excel…", self.pdf_save, kind="grey", width=130).pack(side="left", padx=3)
        self.pdf_info_var = tk.StringVar(value="Select a statement PDF and click Convert. Password-protected PDFs will ask for the password.")
        mk_label(fr, textvariable=self.pdf_info_var, size=12, wraplength=1000).grid(row=2, column=0, sticky="w", padx=12, pady=2)
        tf, self.pdf_tree = make_tree(fr, [("date", "Date", 95, "center"), ("narration", "Narration", 480, "w"),
                                          ("debit", "Debit", 120, "e"), ("credit", "Credit", 120, "e"),
                                          ("balance", "Balance", 130, "e"), ("check", "Balance check", 110, "center")], height=18)
        tf.grid(row=3, column=0, sticky="nsew", padx=10, pady=4)
        self._register_tree(self.pdf_tree)
        self.pdf_statement = None
        self.pdf_password = None

    def pdf_select(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("PDF", "*.pdf")])
        if p:
            self.pdf_path_var.set(p)
            self.pdf_password = None

    def pdf_convert(self):
        path = self.pdf_path_var.get().strip()
        if not path or not os.path.exists(path):
            self.show_error("Please select a PDF file first.")
            return
        if self.pdf_password is None and pdf_is_encrypted(path):
            for pw in self.session_passwords:
                try:
                    open_pdf(path, pw).close()
                    self.pdf_password = pw
                    break
                except Exception:
                    continue
            if self.pdf_password is None:
                dlg = PasswordDialog(self, os.path.basename(path))
                self.wait_window(dlg)
                if not dlg.result:
                    return
                self.pdf_password, remember = dlg.result
                if remember:
                    self.session_passwords.append(self.pdf_password)
        pw = self.pdf_password

        def work(progress):
            return load_statement_file(path, pw, progress)

        def done(st):
            self.pdf_statement = st
            t = self.pdf_tree
            t.delete(*t.get_children())
            parts = [("", st)] + list(getattr(st, "extra_parts", []))
            for lab, s in parts:
                if lab:
                    t.insert("", "end", values=("", f"——— next statement in this PDF: {lab} ———", "", "", "", ""))
                for r in s.rows:
                    chk = {True: "OK", False: "MISMATCH", None: ""}[r["bal_ok"]]
                    t.insert("", "end", values=(r["date"].strftime("%d-%m-%Y"), r["narration"],
                                                fmt_inr(r["debit"]) if r["debit"] else "",
                                                fmt_inr(r["credit"]) if r["credit"] else "",
                                                fmt_inr(r["balance"]) if r["balance"] is not None else "", chk),
                             tags=(("mismatch",) if r["bal_ok"] is False else ()))
            mism = sum(1 for _l, s in parts for r in s.rows if r["bal_ok"] is False)
            total = sum(len(s.rows) for _l, s in parts)
            extra = (f" The PDF holds {len(parts)} statements (each is saved on its own sheet)." if len(parts) > 1 else "")
            warn = " ".join(w for w in st.warnings if "OCR" in w or "dated lines" in w)
            ident = statement_identity(st)
            who = "  ".join(x for x in (f"Account holder: {ident['name']}" if ident.get("name") else "",
                                        f"A/c: {ident['account']}" if ident.get("account") else "",
                                        ident.get("bank") or "") if x)
            self.pdf_info_var.set(
                (who + "\n" if who else "") +
                f"{total} transactions extracted from {st.page_count} page(s) using {st.method}.{extra} {warn} "
                + (f"⚠ {mism} row(s) fail the running-balance check (shown in red) — please compare with the PDF."
                   if mism else ("✔ Running balance reconciles on every row." if st.has_balance else "No balance column to check.")))

        def err(exc):
            if isinstance(exc, PasswordRequired):
                self.pdf_password = None
                self.show_error("The password was not accepted. Click Convert to try again.")
            else:
                self.show_error(str(exc) if isinstance(exc, FriendlyError) else "Could not convert this PDF (see log).")
        self.tasks.run(work, done, err, "Converting PDF…")

    def pdf_save(self):
        if not self.pdf_statement:
            self.show_error("Convert a PDF first.")
            return
        src = self.pdf_path_var.get()
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                            initialdir=os.path.dirname(src),
                                            initialfile=os.path.splitext(os.path.basename(src))[0] + "_converted.xlsx",
                                            filetypes=[("Excel workbook", "*.xlsx")])
        if not path:
            return
        if os.path.abspath(path).lower() == os.path.abspath(src).lower():
            self.show_error("Choose a different file name.")
            return
        try:
            export_raw_conversion(self.pdf_statement, path)
        except PermissionError:
            self.show_error("Could not save — the file is probably open in Excel.")
            return
        except Exception:
            log_exception("pdf_save")
            self.show_error("Could not save the Excel file (see log).")
            return
        SavedDialog(self, path)

    # ================================================================== SETTINGS
    def _build_settings(self, fr):
        mk_label(fr, "Settings", 16, True).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 8))
        box = mk_frame(fr)
        box.grid(row=1, column=0, sticky="ew", padx=10, pady=4)
        mk_label(box, "Optional AI assist (Claude) — OFF by default", 13, True).grid(row=0, column=0, columnspan=3, sticky="w", padx=8, pady=6)
        mk_label(box, "When on, only SUSPENSE narrations (digits masked; no balances, amounts or account numbers) are sent "
                      "to the Claude API with the client's category list. Suggestions must be accepted by you — "
                      "they are never applied automatically.", 11, wraplength=820).grid(row=1, column=0, columnspan=3, sticky="w", padx=8)
        self.ai_var = tk.BooleanVar(value=bool(self.settings.get("ai_enabled")))
        mk_check(box, "Enable AI suggestions", self.ai_var, self._save_ai_settings).grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.key_var = tk.StringVar(value=self.api_key)
        mk_label(box, "Anthropic API key:").grid(row=3, column=0, sticky="w", padx=8)
        self.key_entry = mk_entry(box, self.key_var, 420, show="•")
        self.key_entry.grid(row=3, column=1, sticky="w", padx=4)
        self.remember_key_var = tk.BooleanVar(value=bool(self.settings.get("remember_key")))
        mk_check(box, "Remember key on this computer", self.remember_key_var, self._save_ai_settings).grid(row=4, column=1, sticky="w", padx=4, pady=4)
        mk_button(box, "Save AI settings", self._save_ai_settings, kind="primary", width=150).grid(row=3, column=2, padx=8)
        box2 = mk_frame(fr)
        box2.grid(row=2, column=0, sticky="ew", padx=10, pady=10)
        mk_label(box2, "Files", 13, True).grid(row=0, column=0, sticky="w", padx=8, pady=6)
        mk_label(box2, f"Technical log: {LOG_PATH}", 11).grid(row=1, column=0, sticky="w", padx=8)
        mk_label(box2, f"Client profiles folder: {PROFILES_DIR}", 11).grid(row=2, column=0, sticky="w", padx=8)
        bb = mk_frame(box2, transparent=True)
        bb.grid(row=3, column=0, sticky="w", padx=8, pady=6)
        mk_button(bb, "Open log file", lambda: open_path(LOG_PATH), kind="grey", width=130).pack(side="left", padx=3)
        mk_button(bb, "Open profiles folder", lambda: (os.makedirs(PROFILES_DIR, exist_ok=True), open_path(PROFILES_DIR)),
                  kind="grey", width=170).pack(side="left", padx=3)
        mk_label(fr, f"Interface: {'customtkinter' if HAS_CTK else 'standard tkinter'};  drag & drop: "
                     f"{'on' if getattr(self, 'dnd_ok', False) else 'off'}", 11, color="gray50").grid(row=3, column=0, sticky="w", padx=12)

    def _save_ai_settings(self):
        self.api_key = self.key_var.get().strip()
        self.settings["ai_enabled"] = bool(self.ai_var.get())
        self.settings["remember_key"] = bool(self.remember_key_var.get())
        if self.settings["remember_key"]:
            self.settings["api_key"] = self.api_key
        else:
            self.settings.pop("api_key", None)
        save_settings(self.settings)
        self.status_var.set("AI settings saved" + (" (AI on)" if self.settings["ai_enabled"] and self.api_key else " (AI off)"))


# ---------------------------------------------------------------- dialogs
def open_path(path):
    try:
        if os.name == "nt":
            os.startfile(path)            # noqa: (Windows only)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        log_exception("open_path")


class _Dialog(tk.Toplevel):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.result = None
        self.resizable(False, False)
        self.body = mk_frame(self)
        self.body.pack(fill="both", expand=True, padx=0, pady=0)
        self.bind("<Escape>", lambda e: self.destroy())

    def _finish_layout(self):
        self.update_idletasks()
        p = self.master
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_width()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self.focus_set()


class PasswordDialog(_Dialog):
    def __init__(self, parent, filename, wrong=False):
        super().__init__(parent, "Password-protected PDF")
        b = self.body
        msg = ("That password did not work. " if wrong else "") + f"'{filename}' is password-protected.\nEnter the PDF password:"
        mk_label(b, msg, 12, wraplength=380).pack(padx=16, pady=(14, 6))
        mk_label(b, "(Bank statements usually use e.g. part of the name + date of birth, or customer ID.)", 10,
                 color="gray50", wraplength=380).pack(padx=16)
        self.pw = tk.StringVar()
        e = mk_entry(b, self.pw, 260, show="•")
        e.pack(padx=16, pady=8)
        e.bind("<Return>", lambda ev: self.ok())
        self.remember = tk.BooleanVar(value=True)
        mk_check(b, "Remember for this session", self.remember).pack(padx=16, pady=4)
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=10)
        mk_button(bb, "OK", self.ok, kind="primary", width=90).pack(side="left", padx=4)
        mk_button(bb, "Skip file", self.destroy, kind="grey", width=90).pack(side="left", padx=4)
        self._finish_layout()
        e.focus_set()

    def ok(self):
        if self.pw.get():
            self.result = (self.pw.get(), bool(self.remember.get()))
            self.destroy()


class ClientNameDialog(_Dialog):
    """Asked every time statements are added: whose statements are these?"""

    def __init__(self, parent, detected, current, source):
        super().__init__(parent, "Client name")
        b = self.body
        mk_label(b, "Whose bank statement is this?", 14, True).grid(row=0, column=0, columnspan=2, sticky="w",
                                                                     padx=14, pady=(14, 2))
        info = (f"Account holder printed on {source}:  {detected}" if detected
                else f"No account-holder name was found on {source}. Please type the client's name.")
        mk_label(b, info, 11, color="gray50", wraplength=500).grid(row=1, column=0, columnspan=2, sticky="w", padx=14)
        self.name = tk.StringVar(value=detected or current or "")
        mk_label(b, "Client Name:").grid(row=2, column=0, sticky="w", padx=14, pady=12)
        e = mk_entry(b, self.name, 340)
        e.grid(row=2, column=1, sticky="w", padx=14, pady=12)
        e.bind("<Return>", lambda _e: self.ok())
        if current and detected and current.strip().lower() != detected.strip().lower():
            mk_label(b, f"(The client entered so far is '{current}'. Change the name above if these statements "
                        "belong to that client.)", 10, color="gray50", wraplength=500).grid(
                row=3, column=0, columnspan=2, sticky="w", padx=14)
        bb = mk_frame(b, transparent=True)
        bb.grid(row=4, column=0, columnspan=2, pady=12)
        mk_button(bb, "OK", self.ok, kind="primary", width=90).pack(side="left", padx=4)
        mk_button(bb, "Skip", self.destroy, kind="grey", width=90).pack(side="left", padx=4)
        self._finish_layout()
        e.focus_set()

    def ok(self):
        n = self.name.get().strip()
        if not n:
            return
        self.result = n
        self.destroy()


class CategoryDialog(_Dialog):
    def __init__(self, parent, title, name, nature, lock_name=False):
        super().__init__(parent, title)
        b = self.body
        self.name = tk.StringVar(value=name)
        self.nature = tk.StringVar(value=nature)
        mk_label(b, "Category name:").grid(row=0, column=0, sticky="w", padx=12, pady=(14, 4))
        e = mk_entry(b, self.name, 320)
        e.grid(row=0, column=1, padx=12, pady=(14, 4))
        if lock_name:
            e.configure(state="disabled")
        mk_label(b, "Nature (who / what / why):").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        mk_entry(b, self.nature, 420).grid(row=1, column=1, padx=12, pady=4)
        mk_label(b, "The description helps the app suggest which transactions belong here.", 10,
                 color="gray50").grid(row=2, column=0, columnspan=2, sticky="w", padx=12)
        bb = mk_frame(b, transparent=True)
        bb.grid(row=3, column=0, columnspan=2, pady=12)
        mk_button(bb, "Save", self.ok, kind="primary", width=90).pack(side="left", padx=4)
        mk_button(bb, "Cancel", self.destroy, kind="grey", width=90).pack(side="left", padx=4)
        self._finish_layout()

    def ok(self):
        n = self.name.get().strip()
        if not n:
            return
        self.result = (n, self.nature.get().strip())
        self.destroy()


class ChangeCategoryDialog(_Dialog):
    def __init__(self, parent, categories, current, key, direction, count, narration):
        super().__init__(parent, "Change category")
        b = self.body
        kind = "RECEIPT" if direction == "C" else "PAYMENT"
        mk_label(b, f"{count} {kind.lower()} transaction(s) selected", 13, True).pack(anchor="w", padx=14, pady=(12, 2))
        mk_label(b, narration[:160], 11, color="gray50", wraplength=520).pack(anchor="w", padx=14)
        mk_label(b, f"New category ({kind.lower()} categories only):").pack(anchor="w", padx=14, pady=(10, 2))
        self.cat = tk.StringVar(value=current if current in categories else categories[0])
        mk_option(b, categories, self.cat, width=300).pack(anchor="w", padx=14)
        self.similar = tk.BooleanVar(value=False)
        self.remember = tk.BooleanVar(value=False)
        self.key = tk.StringVar(value=key)
        mk_check(b, "Apply to all similar narrations (containing the words below)", self.similar).pack(anchor="w", padx=14, pady=(12, 2))
        mk_entry(b, self.key, 420).pack(anchor="w", padx=36)
        mk_check(b, "Remember this rule for this client (saved in the client profile)", self.remember).pack(anchor="w", padx=14, pady=8)
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=10)
        mk_button(bb, "Apply", self.ok, kind="primary", width=90).pack(side="left", padx=4)
        mk_button(bb, "Cancel", self.destroy, kind="grey", width=90).pack(side="left", padx=4)
        self._finish_layout()

    def ok(self):
        self.result = (self.cat.get(), bool(self.similar.get()), bool(self.remember.get()), self.key.get().strip())
        self.destroy()


class SavedDialog(_Dialog):
    def __init__(self, parent, path):
        super().__init__(parent, "Saved")
        b = self.body
        mk_label(b, "✔ Workbook saved", 14, True, color=GREEN).pack(padx=16, pady=(14, 4))
        mk_label(b, path, 11, wraplength=520).pack(padx=16, pady=4)
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=12)
        mk_button(bb, "Open File", lambda: (open_path(path), self.destroy()), kind="receipt", width=110).pack(side="left", padx=4)
        mk_button(bb, "Open Folder", lambda: (open_path(os.path.dirname(path)), self.destroy()), kind="primary", width=110).pack(side="left", padx=4)
        mk_button(bb, "Close", self.destroy, kind="grey", width=80).pack(side="left", padx=4)
        self._finish_layout()


class _Window(tk.Toplevel):
    def __init__(self, parent, title, size="1100x600"):
        super().__init__(parent)
        self.title(title)
        self.geometry(size)
        self.app = parent
        self.body = mk_frame(self)
        self.body.pack(fill="both", expand=True)


class PreviewWindow(_Window):
    """Preview of extracted rows; balance mismatches highlighted."""
    def __init__(self, app, st, title):
        super().__init__(app, title)
        b = self.body
        mism = sum(1 for r in st.rows if r["bal_ok"] is False)
        info = (f"{len(st.rows)} rows  |  read using {st.method}  |  "
                + (f"⚠ {mism} balance mismatch(es) in red — compare these rows with the original" if mism
                   else ("✔ running balance reconciles" if st.has_balance else "no balance column")))
        if st.warnings:
            info += "  |  " + "; ".join(st.warnings)
        mk_label(b, info, 12, wraplength=1050).pack(anchor="w", padx=10, pady=8)
        tf, tree = make_tree(b, [("date", "Date", 95, "center"), ("narration", "Narration", 520, "w"),
                                 ("debit", "Debit", 110, "e"), ("credit", "Credit", 110, "e"),
                                 ("balance", "Balance", 120, "e"), ("check", "Balance check", 100, "center")], height=20)
        tf.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        app._tag_colors(tree)
        for r in st.rows:
            tree.insert("", "end", values=(r["date"].strftime("%d-%m-%Y"), r["narration"],
                                           fmt_inr(r["debit"]) if r["debit"] else "",
                                           fmt_inr(r["credit"]) if r["credit"] else "",
                                           fmt_inr(r["balance"]) if r["balance"] is not None else "",
                                           {True: "OK", False: "MISMATCH", None: ""}[r["bal_ok"]]),
                        tags=(("mismatch",) if r["bal_ok"] is False else ()))


class RowsWindow(_Window):
    def __init__(self, app, st, idxs, title):
        super().__init__(app, title, "1000x450")
        tf, tree = make_tree(self.body, [("date", "Date", 95, "center"), ("narration", "Narration", 480, "w"),
                                         ("debit", "Debit", 110, "e"), ("credit", "Credit", 110, "e"),
                                         ("category", "Category", 150, "w")], height=16)
        tf.pack(fill="both", expand=True, padx=10, pady=10)
        for i in idxs:
            r = st.rows[i]
            tree.insert("", "end", values=(r["date"].strftime("%d-%m-%Y"), r["narration"],
                                           fmt_inr(r["debit"]) if r["debit"] else "",
                                           fmt_inr(r["credit"]) if r["credit"] else "", r.get("category", "")))


class MappingWindow(_Window):
    """Editable Nature -> Client Category table."""
    def __init__(self, app):
        super().__init__(app, "Nature of Transaction → Client Category", "980x560")
        b = self.body
        mk_label(b, "Each Nature found by the Narration Guide is mapped to one of the client's categories. "
                    "Double-click a row to change it. Your choices are saved in the client profile and win over "
                    "the automatic suggestion.", 11, wraplength=940).pack(anchor="w", padx=10, pady=8)
        tf, self.tree = make_tree(b, [("dir", "Side", 80, "center"), ("nature", "Nature of Transaction", 320, "w"),
                                      ("category", "Client Category", 220, "w"), ("source", "Source", 90, "center"),
                                      ("count", "Rows", 70, "e")], height=18, selectmode="browse")
        tf.pack(fill="both", expand=True, padx=10)
        app._tag_colors(self.tree)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=8)
        mk_button(bb, "Change…", self.edit, kind="primary", width=100).pack(side="left", padx=4)
        mk_button(bb, "Reset to automatic", self.reset, kind="grey", width=150).pack(side="left", padx=4)
        mk_button(bb, "Close", self.destroy, kind="grey", width=80).pack(side="left", padx=4)
        self.refresh()

    def refresh(self):
        self.rows = nature_mapping_table(self.app.statements, self.app.profile)
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), values=("Receipt" if r["dir"] == "C" else "Payment", r["nature"],
                                                            r["category"], r["source"], r["count"]),
                             tags=(("suspense",) if r["category"] == SUSPENSE else ()))

    def _sel(self):
        s = self.tree.selection()
        return self.rows[int(s[0])] if s else None

    def edit(self):
        r = self._sel()
        if not r:
            return
        cats = self.app.profile.category_names(r["dir"])
        dlg = _PickDialog(self, f"Map '{r['nature']}' to:", cats, r["category"])
        self.wait_window(dlg)
        if dlg.result:
            self.app.profile.nature_map.setdefault(r["dir"], {})[r["nature"]] = dlg.result
            self.app.recategorise()
            self.refresh()

    def reset(self):
        r = self._sel()
        if r and r["nature"] in self.app.profile.nature_map.get(r["dir"], {}):
            del self.app.profile.nature_map[r["dir"]][r["nature"]]
            self.app.recategorise()
            self.refresh()


class _PickDialog(_Dialog):
    def __init__(self, parent, prompt, values, current):
        super().__init__(parent, "Choose category")
        b = self.body
        mk_label(b, prompt, 12, True, wraplength=400).pack(padx=14, pady=(12, 6))
        self.var = tk.StringVar(value=current if current in values else values[0])
        mk_option(b, values, self.var, width=300).pack(padx=14, pady=4)
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=10)
        mk_button(bb, "OK", self.ok, kind="primary", width=80).pack(side="left", padx=4)
        mk_button(bb, "Cancel", self.destroy, kind="grey", width=80).pack(side="left", padx=4)
        self._finish_layout()

    def ok(self):
        self.result = self.var.get()
        self.destroy()


class LearnedRulesWindow(_Window):
    def __init__(self, app):
        super().__init__(app, "Learned rules for this client", "820x420")
        b = self.body
        mk_label(b, "Rules remembered from your corrections. They are applied before the general Narration Guide.",
                 11).pack(anchor="w", padx=10, pady=8)
        tf, self.tree = make_tree(b, [("key", "Narration contains", 330, "w"), ("dir", "Side", 80, "center"),
                                      ("category", "Category", 200, "w"), ("added", "Added", 100, "center")], height=12)
        tf.pack(fill="both", expand=True, padx=10)
        bb = mk_frame(b, transparent=True)
        bb.pack(pady=8)
        mk_button(bb, "Delete selected", self.delete, kind="grey", width=130).pack(side="left", padx=4)
        mk_button(bb, "Close", self.destroy, kind="grey", width=80).pack(side="left", padx=4)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, lr in enumerate(self.app.profile.learned_rules):
            self.tree.insert("", "end", iid=str(i), values=(lr.get("key"), "Receipt" if lr.get("dir") == "C" else "Payment",
                                                            lr.get("category"), lr.get("added", "")))

    def delete(self):
        idx = sorted((int(i) for i in self.tree.selection()), reverse=True)
        for i in idx:
            del self.app.profile.learned_rules[i]
        self.refresh()
        if idx and self.app.statements:
            self.app.recategorise()


# =============================================================================
# §12 ENTRY POINT
# =============================================================================
def main():
    try:
        app = App()
    except Exception:
        log_exception("startup")
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("Could not start", "The app could not start. Details were written to:\n" + LOG_PATH, parent=r)
            r.destroy()
        except Exception:
            print("The app could not start. See", LOG_PATH)
        return
    app.mainloop()


def self_test(args):
    """Hidden check for the packaged .exe (not used in normal work):
        "Bank Statement Categoriser.exe" --selftest <report.txt> <statement> [<statement> …]
    Reads each statement, categorises it, writes the workbook next to the
    report and confirms every library inside the exe works (incl. OCR)."""
    report, files = args[0], args[1:]
    lines = [f"frozen={FROZEN} app_dir={APP_DIR}"]
    try:
        import customtkinter  # noqa: F401
        lines.append("customtkinter OK")
    except Exception as exc:
        lines.append(f"customtkinter FAILED {exc!r}")
    try:
        import tkinterdnd2  # noqa: F401
        lines.append("tkinterdnd2 OK")
    except Exception as exc:
        lines.append(f"tkinterdnd2 FAILED {exc!r}")
    lines.append(f"ocr_available={ocr_available()}")
    try:
        import anthropic  # noqa: F401
        lines.append("anthropic OK")
    except Exception as exc:
        lines.append(f"anthropic FAILED {exc!r}")
    for i, f in enumerate(files):
        try:
            prof = ClientProfile()
            out = os.path.join(os.path.dirname(os.path.abspath(report)), f"selftest_{i}.xlsx")
            out, sts = run_pipeline([(f, os.path.splitext(os.path.basename(f))[0], None)], prof, out)
            lines.append(f"OK {os.path.basename(f)}: client={prof.client_name!r} sheets={[s.label for s in sts]} "
                         f"rows={sum(len(s.rows) for s in sts)} "
                         f"suspense={sum(1 for s in sts for r in s.rows if r['category'] == SUSPENSE)} -> {out}")
        except Exception as exc:
            import traceback
            lines.append(f"FAILED {os.path.basename(f)}: {exc!r}\n{traceback.format_exc()}")
    with open(report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        self_test(sys.argv[2:])
    else:
        main()
