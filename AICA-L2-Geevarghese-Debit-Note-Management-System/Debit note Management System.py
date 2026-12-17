#!/usr/bin/env python3
"""
Debit note Management System (DMS)
Run:        python DMS.py          (missing packages are installed automatically on first run)
Self test:  python DMS.py --selftest
Input:      Statement of Account files (.xlsb .xlsx .xlsm .xls .csv) with a header row containing
            Date, Description and Debit/Credit (or Amount). Subsidiary is read from "Affiliate Rec <name>"
            or "Subsidiary: <name>" in the heading, otherwise from the file name.
PDF:        Uses Microsoft Word if available, else LibreOffice, else a simplified built-in renderer.
Carry over:  Items dated in an earlier month that are on no debit note can be added to the current month's note.
Master:     One "Debit Note Master File - <Subsidiary>.xlsx" per subsidiary, with one sheet and a Category column.
Duplicates: A line with the same date, reference, description and amount in two files is counted once.
Email:      "3. Send Email" mails approved notes (PDF + schedule) through classic Outlook on this PC or an SMTP
            server. To/CC are kept per subsidiary. An SMTP password is encrypted for the Windows user only.
Themes:     Light, Dark, Golden, Blue, Solar, Professional, Forest (top bar; saved per user).
Gmail:      Choose "Gmail" in Email account and use a Google app password.
File names: Cleaned for Windows (reserved characters and device names, length limits).
Folders:    Link the statement folder once. Month folders (Nov-26, November 2026, 2026-11) are picked to match
            the month on screen, together with the month before for missed items. A file named
            <Subsidiary>_Statement... or <Subsidiary>_SOA... is read for that subsidiary.
Removing:   "Remove" on the Subsidiaries page hides a subsidiary everywhere; no file is deleted and it can be restored.
Deleting:   "Delete" sends a note to the Recycle Bin page and leaves its files in place. Deleting it again
            from there removes the files and the database record. It can be restored before that.
Word edits: Edit and save the generated Word file; the PDF is made from your edited file.
Output:     Debit note .docx, schedule .xlsx and (on approval) .pdf in Output/<Subsidiary>/<YYYY-MM>/.
Tested:     Scenario tests on Linux (PDF via LibreOffice). Not tested on Windows/macOS or with Microsoft Word.
Check:      The sample schedule shows Others 21,017.545 but the sample statement gives 19,785.213, because
            the two samples do not contain the same lines. Use "Review lines" to add or remove lines.
"""
import base64, calendar, csv, hashlib, hmac, html, importlib.util, json, mimetypes, os, re, shutil, smtplib, sqlite3, ssl
import subprocess, sys, tempfile, traceback, unicodedata, zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path


def ensure_packages():
    need = {"PyQt5": "PyQt5", "openpyxl": "openpyxl", "docx": "python-docx", "pyxlsb": "pyxlsb", "xlrd": "xlrd"}
    if sys.platform == "win32":
        need["win32com"] = "pywin32"
    elif sys.platform == "darwin":
        need["docx2pdf"] = "docx2pdf"
    missing = [pkg for mod, pkg in need.items() if importlib.util.find_spec(mod) is None]
    if missing and not getattr(sys, "frozen", False):
        print("Installing required packages:", ", ".join(missing))
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])


ensure_packages()

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from PyQt5.QtCore import QDate, QEventLoop, QPoint, QRect, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QGuiApplication, QPageSize, QPainter, QPalette, QPen, QPixmap, QPdfWriter, QTextDocument
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                             QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLayout, QSplitter, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QPlainTextEdit,                             QMainWindow, QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

APP_TITLE = "Debit note Management System (DMS)"
CONFIG = Path.home() / ".dms_config.json"
CATS = ("Payroll", "Others")
LOCKED = ("Approved", "Sent", "Paid")
EXTS = (".xlsb", ".xlsx", ".xlsm", ".xls", ".csv")
CURRENCIES = ("KWD", "SAR", "AED", "BHD", "QAR", "OMR", "JOD", "USD", "EUR", "GBP", "EGP", "INR", "IQD")
CATEGORY_LABELS = {"Payroll": "Payroll", "Others": "Other expenses"}
NOT_GENERATED = "Not generated"  # a list row deleted before any debit note was made
SETTINGS_PAGE = 1  # position in the left menu
MASTER_PREFIX = "Debit Note Master File - "
OLD_MASTER = re.compile(MASTER_PREFIX + r"(Payroll|Others) (\d{4})\.xlsx")  # layout of earlier versions
THREE_DECIMALS = ("KWD", "BHD", "OMR", "JOD", "IQD")
EMAIL = re.compile(r"[^@\s<>(),;:\"]+@[^@\s<>(),;:\"]+\.[^@\s<>(),;:\"]+")
OUTLOOK, GMAIL, SMTP = "Outlook on this computer", "Gmail", "Other mail server (SMTP)"
SECURITY = ("STARTTLS", "SSL/TLS", "None (internal relay, no password)")
BRAND = "Debit Note Management System (DMS)"
ROLES = ("Administrator", "User")
MODES = ("", "Offset against Interco balance", "Payment to be received")
SETTLEMENT = ("Pending", "Partially settled", "Settled")
CONFIRMATION = ("Awaiting confirmation", "Confirmed", "Disputed")
TEMPLATE_TYPES = (".docx", ".doc", ".dotx")
PLACEHOLDERS = ("serial", "date", "billing", "subsidiary", "period", "description", "currency", "amount", "bank",
                "swift", "account")
DEFAULTS = {
    "reminder_subject": "Reminder: debit note(s) awaiting your response - {subsidiary}",
    "reminder_body": "Dear Sir/Madam,\n\nThis is a reminder about the following debit note(s) from {billing} to "
                     "{subsidiary}:\n\n{details}\n\nWe would be grateful for your response at the earliest."
                     "\n\nRegards,\n{sender}",
    "mail_subject": "Debit note - {subsidiary} - {month}",
    "mail_body": "Dear Sir/Madam,\n\nPlease find attached the debit note from {billing} to {subsidiary} for {month}:"
                 "\n\n{details}\n\nKindly arrange the settlement and confirm receipt.\n\nRegards,\n{sender}",
    "letterhead": "ABC Ltd.", "billing_party": "ABC Ltd Group Management", "currency": "KWD", "other_accounts": "",
    "bank_name": "National Bank of Kuwait", "swift": "NBOKKWKW", "account_no": "1000273064",
    "desc_others": "Amount paid by {billing} on Behalf of {subsidiary} as per attachment.",
    "desc_payroll": "Payroll cost paid by {billing} on Behalf of {subsidiary} as per attachment.",
    "payroll_keywords": "payroll, salary, salaries, wages, social security, gosi, indemnity accrual, end of service, "
                        "eosb, vacation accrual, leave salary, overtime, bonus, gratuity, staff allowance",
    "payment_keywords": "payment received, receipt from, funds received, settlement received, offset of receivables",
    "ignore_below": "0.01",
}
ALIASES = {
    "date": ("date", "transaction date", "posting date", "value date", "voucher date", "gl date", "doc date"),
    "desc": ("description", "particulars", "narration", "details", "line description", "remarks"),
    "debit": ("debit", "debit amount", "dr"), "credit": ("credit", "credit amount", "cr"),
    "amount": ("amount", "net amount", "amount kd", "amount kwd", "transaction amount"),
    "ref": ("reference", "ref", "ref no", "reference no", "voucher no", "document no", "doc no"),
    "type": ("category", "type", "expense type"),
}


# ------------------------------------------------------------------ helpers
def clean(v):
    return " ".join(ILLEGAL_CHARACTERS_RE.sub("", str("" if v is None else v)).split())


RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{d}{n}" for d in ("COM", "LPT") for n in "0123456789\u00b9\u00b2\u00b3")}


def safe_name(s, limit=100):
    """A name that Windows (and an Excel sheet) accepts: no reserved characters or device names, bounded length."""
    name = unicodedata.normalize("NFC", str("" if s is None else s))
    name = "".join(" " if c in '\\/:*?"<>|[]' or unicodedata.category(c)[0] == "C" else c for c in name)
    name = " ".join(name.split())[:limit].strip(" .'")
    if name.split(".")[0].strip().upper() in RESERVED:
        name = "_" + name
    return name or "Unnamed"


def plabel(period):
    return datetime.strptime(period, "%Y-%m").strftime("%b %Y")


def pdays(period):
    y, m = map(int, period.split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def shift_period(period, months):
    y, m = map(int, period.split("-"))
    n = y * 12 + m - 1 + months
    return f"{n // 12}-{n % 12 + 1:02d}"


def parse_date(v, datemode=0):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 30000 < v < 80000:
        return date(1899, 12, 30) + timedelta(days=int(v) + (1462 if datemode else 0))
    s = clean(v)
    s = s.split(" ")[0] if re.match(r"\d{4}-\d\d-\d\d ", s) else s
    for f in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d", "%d-%b-%y", "%d-%b-%Y",
              "%d %b %Y", "%d %B %Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def parse_amount(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = clean(v).upper().replace(",", "")
    negative = s.startswith("(") or s.endswith("-") or s.endswith("CR")
    s = re.sub(r"[^0-9.\-]", "", s).rstrip("-")
    try:
        x = float(s)
    except ValueError:
        return None
    return -abs(x) if negative else x


def has_word(text, words):
    return any(re.search(r"\b" + re.escape(w) + r"\b", text, re.I) for w in (x.strip() for x in words.split(",")) if w)


# ------------------------------------------------------------------ statement reader
def read_tables(path):
    """Return [(sheet_name, rows, excel_datemode)] for any supported statement file."""
    ext = path.suffix.lower()
    if ext == ".csv":
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "cp1256", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        first = text[:4000]
        delim = max(",;\t", key=first.count)
        return [("csv", list(csv.reader(text.splitlines(), delimiter=delim)), 0)]
    if ext == ".xlsb":
        from pyxlsb import open_workbook
        out = []
        with open_workbook(str(path)) as wb:
            for name in wb.sheets:
                with wb.get_sheet(name) as sh:
                    rows = []
                    for r in sh.rows():
                        values = {c.c: c.v for c in r}
                        rows.append([values.get(i) for i in range(max(values, default=-1) + 1)])
                out.append((name, rows, 0))
        return out
    if ext == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(path))
        return [(s.name, [s.row_values(i) for i in range(s.nrows)], wb.datemode) for s in wb.sheets() if not s.visibility]
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        return [(s.title, [list(r) for r in s.iter_rows(values_only=True)], 0) for s in wb.worksheets
                if s.sheet_state == "visible"]
    finally:
        wb.close()


def find_header(rows):
    for i, row in enumerate(rows[:40]):
        cols = {}
        for j, v in enumerate(row):
            h = clean(re.sub(r"\(.*?\)", "", clean(v)).replace(".", " ")).lower()
            for key, names in ALIASES.items():
                if h in names:
                    cols.setdefault(key, j)
        if "date" in cols and "desc" in cols and ("amount" in cols or "debit" in cols):
            return i, cols
    return None, None


def name_from_file(stem):
    months = "|".join(calendar.month_name[1:] + calendar.month_abbr[1:])
    s = re.sub(r"(?i)statement[ _-]*of[ _-]*accounts?|\bSOA\b|\bsample\b", " ", stem.replace("_", " "))
    s = re.sub(rf"(?i)\b({months})\b[ .\-]*(20)?\d\d\b|\b20\d\d[ \-.]?\d\d\b|\b\d\d[ \-.]20\d\d\b|\b20\d\d\b", " ", s)
    s = re.sub(rf"(?i)[ \-]+({months}|payroll|others|expenses)\s*$", "", s.strip(" -."))
    return clean(s).strip(" -.()") or clean(stem)


def name_prefix(stem):
    """The subsidiary in a file called '<Subsidiary>_Statement ...' or '<Subsidiary>_SOA ...', else None."""
    m = re.match(r"(?i)^\s*([^_]+?)\s*_\s*(?:sample\s+)?(?:statement|soa)(?![a-z])", stem)
    if m and m.group(1).lower() not in ("sample", "statement", "soa", "account", "final", "copy", "new"):
        return safe_name(m.group(1))
    return None


MONTHS = {name.lower(): n for n in range(1, 13) for name in (calendar.month_name[n], calendar.month_abbr[n])}


def folder_month(name):
    """(year or None, month) for folders such as Nov-26, November 2026, 2026-11 or November; otherwise None."""
    text = re.sub(r"(?i)statements?( of accounts?)?|\bsoa\b", " ", name.replace("_", " "))
    text = " ".join(text.split()).strip(" -.()").lower()
    text = re.sub(r"^\d{1,2}\s*[.)\-]?\s+(?=[a-z])", "", text)  # "11. November 2026"
    m = re.fullmatch(r"([a-z]{3,9})[ .\-']*(\d\d|20\d\d)?", text)
    if m and (m.group(1) in MONTHS or m.group(1) == "sept"):
        year = m.group(2) and int(m.group(2))
        return (year + 2000 if year and year < 100 else year), MONTHS.get(m.group(1), 9)
    m = re.fullmatch(r"(20\d\d)[ .\-]?(\d\d)", text)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)), int(m.group(2))
    m = re.fullmatch(r"(\d\d)[ .\-](20\d\d)", text)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)), int(m.group(1))
    return None


_CODES = r"(?:KWD|SAR|AED|AER|BHD|QAR|OMR|JOD|USD|EUR|GBP|EGP|INR|IQD|CHF|JPY|CNY|LKR|PKR)"
# codes are matched in capitals only, so that names such as "Sdn Bhd" are left alone
_SIGN = rf"(?-i:(?<![A-Za-z])(?<!SDN ){_CODES}(?![A-Za-z])\.?|(?<![A-Za-z])(?:K\.D\.|KD(?![A-Za-z]))|US\$|[$€£¥₹])"
_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?(?:\s?/-)?"
_LEAD = (r"(?:\b(?:for\s+)?(?:an?\s+|the\s+)?(?:total\s+)?(?:amount(?:ing)?|value|sum)\b"
         r"(?:\s*(?:of|to|is)\b)?\s*[:=\-]?\s*)")
_REFERENCE = r"(?:\b(?:inv(?:oice)?|ref(?:erence)?|no|po|batch|receipt|claim)\b[\s.:#\-]*(?:no\b[\s.:#\-]*)?|#\s*)$"
# codes such as SAR-2026-001 or INV-KWD-100 are reference numbers, never amounts
_CODE_TOKEN = r"\b[A-Za-z][A-Za-z0-9]*(?:[-/_][A-Za-z0-9]+)*[-/_]\d[A-Za-z0-9/_\-]*(?![A-Za-z0-9]|[.,]\d)"
_GONE = "\x00"


def bill_description(text):
    """A line description for the subsidiary's schedule: no currency and no amounts. Invoice, PO and reference
    numbers, dates and quantities are kept."""
    original = str(text or "")
    kept = []

    def keep(m):
        kept.append(m.group())
        return f"\x01{len(kept) - 1}\x01"

    def drop(m):
        if "number" in m.re.groupindex and re.search(_REFERENCE, m.string[:m.start("number")], re.I):
            return m.group()
        return f" {_GONE} "

    text = re.sub(_CODE_TOKEN, keep, " ".join(original.split()))
    text = re.sub(rf"(?i){_LEAD}?{_SIGN}\s*[:=]?\s*{_NUMBER}", drop, text)                # KWD 1,795.000
    text = re.sub(rf"(?i){_LEAD}?(?<![\w.,/\-])(?P<number>{_NUMBER})\s*{_SIGN}", drop, text)  # 1,795 KWD
    text = re.sub(rf"(?i){_LEAD}(?P<number>\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d{{3,}}(?:\.\d+)?)(?![\w/])",
                  drop, text)                                                             # amounting to 5,000
    text = re.sub(r"(?<![\w.,/\-])(?P<number>(?:\d{1,3}(?:,\d{3})+\.\d{1,3}|\d+\.\d{3}|\d{3,}\.\d{2}|\d+\.00)"
                  r"(?:\s?/-)?)(?![\w%]|[.,/]\d|\s*%)", drop, text)                        # a bare 350.00
    text = re.sub(_SIGN, f" {_GONE} ", text)                                              # a currency on its own
    if _GONE in text:
        # words left hanging in front of what was removed: "Prepayment of USD 50 to" -> "Prepayment to"
        text = re.sub(rf"(?i)(?:\b(?:of|for|in|at|amounting to)\b|@|=)\s*(?:{_GONE}\s*)+"
                      rf"(?=(?:to|for|from|against)\b|[(),;.]|$)", " ", text)
        text = re.sub(rf"(?:@|=)\s*{_GONE}", " ", text).replace(_GONE, " ")
        text = re.sub(r"\(\s*[-,;:/@=]*\s*\)|\[\s*\]", " ", text)
        text = re.sub(r"(?:(?<=\s)-\s+){2,}", "- ", " ".join(text.split()))
        text = re.sub(r"\s+([,;.])(?=\s|$)", r"\1", text)
        text = re.sub(r"([,;])(?:\s*[,;])+", r"\1", text)
        text = re.sub(r"\s*[-:]\s*$", "", " ".join(text.split())).strip(" ,;:-")
    text = re.sub("\x01(\\d+)\x01", lambda m: kept[int(m.group(1))], text)
    return " ".join(text.split())


def all_paragraphs(doc):
    """Every paragraph of a document: body, tables, headers, footers and text boxes."""
    parts = [doc.element.body]
    for section_ in doc.sections:
        for part in (section_.header, section_.footer, section_.first_page_header, section_.first_page_footer):
            if not part.is_linked_to_previous:
                parts.append(part._element)
    return [docx.text.paragraph.Paragraph(p, doc._body) for part in parts for p in part.iter(qn("w:p"))]


def replace_span(paragraph, start, end, value):
    """Replace characters start..end of a paragraph and keep the formatting of the runs around them."""
    position, placed = 0, False
    for run in paragraph.runs:
        text = run.text
        first, last = position, position + len(text)
        position = last
        if last < start or first > end or (first == end and placed) or (last == start and end > start):
            continue
        keep_before = text[:max(start - first, 0)]
        keep_after = text[max(end - first, 0):]
        run.text = keep_before + ("" if placed else value) + keep_after
        placed = True
    if not placed:
        paragraph.add_run(value)


def set_after(paragraph, label, value):
    """Write value after the label on the same line, e.g. 'Date: ' -> 'Date: 30/11/2026'."""
    m = re.search(rf"(?i)({label})([^\n\t]*)", paragraph.text)
    if m:
        replace_span(paragraph, m.start(2), m.end(2), f" {value}")
    return bool(m)


def set_cell(cell, value):
    """Replace a cell's wording, keeping the look of its first piece of text."""
    paragraphs = cell.paragraphs
    target = next((p for p in paragraphs if p.text.strip()), paragraphs[0])
    for p in paragraphs:
        if p is not target:
            for run in p.runs:
                run.text = ""
    if target.runs:
        target.runs[0].text = value
        for run in target.runs[1:]:
            run.text = ""
    else:
        target.add_run(value)


def unique_cells(row):
    seen = []
    for cell in row.cells:
        if not any(cell._tc is c._tc for c in seen):
            seen.append(cell)
    return seen


def fill_placeholders(doc, values):
    used = set()
    for p in all_paragraphs(doc):
        while True:
            m = next((m for m in re.finditer(r"\{\{\s*(\w+)\s*\}\}", p.text) if m.group(1).lower() in values), None)
            if not m:
                break
            used.add(m.group(1).lower())
            replace_span(p, m.start(), m.end(), values[m.group(1).lower()])
    return used


def fill_layout(doc, v):
    """Fill a format that is an ordinary debit note (no placeholders) by its labels. Returns what was not found."""
    found = set()
    for p in all_paragraphs(doc):
        if set_after(p, r"Serial\s*(?:#|No\.?|Number)\s*:?", v["serial"]):
            found.add("Serial #")
        if re.match(r"(?i)\s*(debit note )?date\s*:", p.text) and set_after(p, r"date\s*:", v["date"]):
            found.add("Date:")
    for table in doc.tables:
        rows = [unique_cells(r) for r in table.rows]
        billed_column = next((i for row in rows for i, c in enumerate(row) if "billed party" in c.text.lower()), None)
        header = next((n for n, row in enumerate(rows) if any("description" in c.text.lower() for c in row)
                       and any("amount" in c.text.lower() for c in row)), None)
        if billed_column is not None and header is None:
            for row in rows:
                for i, cell in enumerate(row):
                    for p in cell.paragraphs:
                        if i == billed_column:
                            if set_after(p, r"Company\s*Name\s*:", v["subsidiary"]):
                                found.add("Billed Party 'Company Name :'")
                            continue
                        set_after(p, r"Company\s*Name\s*:", v["billing"])
                        set_after(p, r"Period\s*Covered\s*:", v["period"])
                        set_after(p, r"Bank\s*(?:Details|Name)\s*:", v["bank"])
                        set_after(p, r"Swift\s*(?:ID|Code)?\s*:", v["swift"])
                        m = re.search(r"(?im)^[ \t]*(?:[A-Z]{3}\s+)?Account\s*(?:Number|No\.?)\s*:[^\n]*", p.text)
                        if m:
                            replace_span(p, m.start(), m.end(), f'{v["currency"]} Account Number : {v["account"]}')
        if header is None:
            continue
        titles = [c.text.lower() for c in rows[header]]
        description = next(i for i, t in enumerate(titles) if "description" in t)
        amount = next(i for i, t in enumerate(titles) if "amount" in t)
        set_cell(rows[header][amount], f'Amount in {v["currency"]}')
        written = False
        for row in rows[header + 1:]:
            if any(c.text.strip().lower().startswith("total") for c in row):
                set_cell(row[-1], f'{v["currency"]}  {v["amount"]}')
                found.add("Total row")
                break
            if len(row) != len(titles):
                continue
            if not written:
                if description > 0:
                    set_cell(row[0], "1")
                set_cell(row[description], v["description"])
                set_cell(row[amount], v["amount"])
                written = True
                found.add("Description and Amount table")
            else:
                for cell in row:
                    set_cell(cell, "")
    needed = ("Serial #", "Date:", "Billed Party 'Company Name :'", "Description and Amount table", "Total row")
    return [n for n in needed if n not in found]


def standard_body(doc, v):
    """The debit note itself, laid out as in the company sample."""
    def para(text="", size=10, bold=False, align=None):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.name, run.font.size, run.bold = "Times New Roman", Pt(size), bold
        if align is not None:
            p.alignment = align
        return p

    def fill(cell, items, align=None):
        cell.text = ""
        for i, (text, size, bold) in enumerate(items):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            run = p.add_run(text)
            run.font.name, run.font.size, run.bold = "Times New Roman", Pt(size), bold
            if align is not None:
                p.alignment = align

    def table(rows, widths, grid=True):
        t = doc.add_table(rows=rows, cols=len(widths))
        if grid:
            try:
                t.style = "Table Grid"
            except KeyError:  # a letterhead without that style: draw the borders directly
                borders = t._tbl.tblPr.makeelement(qn("w:tblBorders"), {})
                for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
                    borders.append(borders.makeelement(qn(f"w:{edge}"), {qn("w:val"): "single", qn("w:sz"): "4"}))
                t._tbl.tblPr.append(borders)
        t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        for row in t.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = Inches(width)
        for col, width in zip(t.columns, widths):
            col.width = Inches(width)
        return t

    page = doc.sections[-1]
    room = ((page.page_width or Inches(8.27)) - (page.left_margin or Inches(0.55))
            - (page.right_margin or Inches(0.55))) / Inches(1)
    scale = min(1.0, room / 7.1)
    center, right = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT
    for _ in range(2):
        para()
    para("Inter company", 12, True, center)
    para("Debit Note", 12, True, center)
    para(f"Serial # {v['serial']}", 11, align=right)
    para(f"Date: {v['date']}", 11)
    t = table(1, (3.55 * scale, 3.55 * scale))
    fill(t.cell(0, 0), [("Billing Party", 12, True), (f"Company Name : {v['billing']}", 9, True),
                        (f"Period Covered : {v['period']}", 9, False), (f"Bank Details:  {v['bank']}", 9, False),
                        (f"Swift ID: {v['swift']}", 9, False),
                        (f"{v['currency']} Account Number : {v['account']}", 9, False)])
    fill(t.cell(0, 1), [("Billed Party", 12, True), (f"Company Name : {v['subsidiary']}", 9, True)])
    para()
    t = table(3, (0.55 * scale, 4.6 * scale, 1.95 * scale))
    for i, value in enumerate(["Item No.", "Description", f"Amount in {v['currency']}"]):
        fill(t.cell(0, i), [(value, 11, True)], center)
    fill(t.cell(1, 0), [("1", 9, True)], center)
    fill(t.cell(1, 1), [(v["description"], 9, False)])
    fill(t.cell(1, 2), [(v["amount"], 10, True)], right)
    fill(t.cell(2, 1), [("Total", 11, False)], center)
    fill(t.cell(2, 2), [(v["currency"], 9, True), (v["amount"], 10, True)], right)
    for _ in range(5):
        para()
    t = table(1, (2.36 * scale,) * 3, grid=False)
    for i, value in enumerate(["PREPARED BY", "REVIEWED BY", "APPROVED BY"]):
        fill(t.cell(0, i), [(value, 8, False)], center)


def as_docx(path, folder):
    """A .docx copy of a .doc or .dotx format, made with Word or LibreOffice."""
    target = Path(folder) / (path.stem + ".docx")
    if sys.platform == "win32":
        word = None
        try:
            import win32com.client
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible, word.DisplayAlerts = False, 0
            document = word.Documents.Open(str(path.resolve()), ReadOnly=True, AddToRecentFiles=False)
            document.SaveAs2(str(target.resolve()), 16)
            document.Close(False)
        except Exception:
            traceback.print_exc()
        finally:
            if word is not None:
                word.Quit()
    office = find_office()
    if not target.exists() and office:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run([office, f"-env:UserInstallation={(Path(tmp) / 'profile').as_uri()}", "--headless",
                                "--convert-to", "docx", "--outdir", str(folder), str(path)],
                               check=True, capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            traceback.print_exc()
    if not target.exists():
        raise ValueError(f"{path.name} could not be read. Open it in Word and save it as a .docx file.")
    return target


_CONVERTED = {}


def converted_format(template):
    """as_docx once per version of the file: starting Word for every debit note would be slow."""
    key = (str(template.resolve()), template.stat().st_mtime_ns)
    if key not in _CONVERTED or not _CONVERTED[key].is_file():
        _CONVERTED[key] = as_docx(template, tempfile.mkdtemp(prefix="dms_format_"))
    return _CONVERTED[key]


def build_note(path, v, template=None, letterhead=""):
    """Write the Word debit note, using the accountant's saved format when there is one."""
    if template is None:
        doc = docx.Document()
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
        sec.left_margin = sec.right_margin = Inches(0.55)
        sec.top_margin = sec.bottom_margin = Inches(0.75)
        normal = doc.styles["Normal"]
        normal.font.name, normal.font.size = "Times New Roman", Pt(10)
        normal.paragraph_format.space_after = Pt(2)
        run = sec.header.paragraphs[0].add_run(letterhead)
        run.bold, run.font.size = True, Pt(18)
        standard_body(doc, v)
        return doc.save(path)
    source = template if template.suffix.lower() == ".docx" else converted_format(template)
    try:
        doc = docx.Document(source)
    except Exception as exc:
        raise ValueError(f"The format {template.name} cannot be opened: {exc}")
    text = " ".join(p.text for p in all_paragraphs(doc))
    if re.search(r"\{\{\s*\w+\s*\}\}", text):
        used = fill_placeholders(doc, v)
        missing = [f"{{{{{n}}}}}" for n in ("serial", "date", "subsidiary", "amount") if n not in used]
    elif doc.tables:
        missing = fill_layout(doc, v)
    else:  # a letterhead: keep its header, footer and page setup and put the debit note on it
        standard_body(doc, v)
        missing = []
    if missing:
        raise ValueError(f"The format {template.name} has no place for: {', '.join(missing)}.\n"
                         "Use the labels of the company debit note, or placeholders such as {{serial}}.")
    doc.save(path)


def parse_statement(path):
    """Return (subsidiary, lines, warnings)."""
    subsidiary, lines, warnings, found = None, [], [], False
    for sheet, rows, datemode in read_tables(path):
        head, cols = find_header(rows)
        if head is None:
            continue
        found = True
        for row in rows[:head]:
            text = clean(" ".join(str(v) for v in row if v not in (None, "")))
            m = re.search(r"(?i)(?:affiliate\s+rec(?:eivable)?|subsidiary\s*(?:name)?\s*:)\s*[-:]?\s*(.+)", text)
            if m and not subsidiary:
                subsidiary = clean(m.group(1))
        bad = 0
        for row in rows[head + 1:]:
            def cell(key):
                j = cols.get(key)
                return row[j] if j is not None and j < len(row) else None
            if "debit" in cols:
                dr, cr = parse_amount(cell("debit")), parse_amount(cell("credit"))
                amount = None if dr is None and cr is None else (dr or 0) - abs(cr or 0)
            else:
                amount = parse_amount(cell("amount"))
            day, desc = parse_date(cell("date"), datemode), clean(cell("desc"))
            if re.match(r"(?i)(opening|closing) balance|balance [bc]/f|(grand )?total\b", desc):
                continue
            if day is None or amount is None:
                bad += bool((day and desc) or (amount and desc))
                continue
            ref = cell("ref")
            ref = str(int(ref)) if isinstance(ref, float) and ref.is_integer() else clean(ref)
            lines.append({"date": day, "ref": ref, "desc": desc, "amount": round(amount, 3),
                          "type": clean(cell("type")), "sheet": sheet, "file": path.name})
        if bad:
            warnings.append(f"{path.name}/{sheet}: {bad} row(s) skipped (date or amount unreadable)")
    if not found:
        raise ValueError("No header row with Date, Description and Debit/Amount was found")
    named, heading = name_prefix(path.stem), subsidiary and safe_name(subsidiary)
    if named and heading and named.lower() != heading.lower():
        warnings.append(f"{path.name}: the statement heading says '{heading}' but the file name says '{named}'. "
                        f"Read as {named}.")
    return named or heading or safe_name(name_from_file(path.stem)), lines, warnings


def exchange(amount, rate, decimals):
    """Convert with accounting (half-up) rounding, free of binary floating point surprises."""
    value = Decimal(str(amount)) * Decimal(str(rate))
    return float(value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def line_key(sub, k, i):
    """Stable identity of a statement line: (date, reference, description, amount) and occurrence number."""
    return hashlib.sha1(f"{sub.lower()}|{k}|{i}".encode()).hexdigest()


def file_hash(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def is_open(path):
    """True while Word or LibreOffice holds a lock file for this document."""
    locks = (f.name[2:] for f in path.parent.glob("~$*"))
    return any(len(n) > 4 and path.name.endswith(n) for n in locks) or (path.parent / f".~lock.{path.name}#").exists()


def word_text(path):
    return "\n".join(p.text for p in all_paragraphs(docx.Document(path)))


# ------------------------------------------------------------------ database and business logic
class Core:
    def __init__(self, folders):
        self.folders = {k: Path(v) for k, v in folders.items()}
        for p in self.folders.values():
            p.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folders["master"] / "dms_database.db", timeout=20)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS subsidiaries(name TEXT PRIMARY KEY COLLATE NOCASE, billed_name TEXT);
            CREATE TABLE IF NOT EXISTS overrides(key TEXT PRIMARY KEY, include INTEGER, category TEXT);
            CREATE TABLE IF NOT EXISTS updates(period TEXT, sub TEXT, sig TEXT, at TEXT, PRIMARY KEY(period, sub));
            CREATE TABLE IF NOT EXISTS lines(period TEXT, sub TEXT, category TEXT, date TEXT, ref TEXT, descr TEXT,
                amount REAL);
            CREATE TABLE IF NOT EXISTS notes(period TEXT, sub TEXT, category TEXT, number TEXT UNIQUE, note_date TEXT,
                amount REAL, status TEXT, docx TEXT, xlsx TEXT, pdf TEXT, PRIMARY KEY(period, sub, category));
            CREATE TABLE IF NOT EXISTS audit(at TEXT, action TEXT, detail TEXT);""")
        self.db.execute("CREATE TABLE IF NOT EXISTS skipped(period TEXT, key TEXT, PRIMARY KEY(period, key))")
        self.db.execute("CREATE TABLE IF NOT EXISTS recycle(id INTEGER PRIMARY KEY AUTOINCREMENT, deleted_at TEXT, "
                        "period TEXT, sub TEXT, category TEXT, number TEXT, note_date TEXT, amount REAL, status TEXT, "
                        "docx TEXT, xlsx TEXT, pdf TEXT, currency TEXT, rate REAL, hash TEXT, value REAL, items TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS removed(period TEXT, sub TEXT, category TEXT, items TEXT, "
                        "PRIMARY KEY(period, sub, category, items))")  # rows deleted for good
        self.db.execute("CREATE TABLE IF NOT EXISTS mails(at TEXT, period TEXT, sub TEXT, number TEXT, recipients TEXT, "
                        "cc TEXT, subject TEXT, sender TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS settlement(period TEXT, sub TEXT, category TEXT, mode TEXT, "
                        "settled TEXT, confirmed TEXT, PRIMARY KEY(period, sub, category))")
        self.db.execute("CREATE TABLE IF NOT EXISTS excluded(sub TEXT, key TEXT, reason TEXT, at TEXT, "
                        "PRIMARY KEY(sub, key))")  # transactions the accountant keeps out of every debit note
        self.db.execute("CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY COLLATE NOCASE, salt TEXT, hash TEXT, "
                        "role TEXT, created TEXT)")
        self.user, self.role = "", ROLES[0]  # set by the sign-in screen
        self.upgrade()
        self.db.commit()
        self.cache = {}

    def get(self, key):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else DEFAULTS.get(key, "")

    def put(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))
        self.cache.clear()

    def upgrade(self):
        """Add the columns introduced after the first version, without losing data."""
        columns = lambda t: {r[1] for r in self.db.execute(f"PRAGMA table_info({t})")}
        for name, kind in (("email_to", "TEXT"), ("email_cc", "TEXT"), ("removed", "INTEGER")):
            if name not in columns("subsidiaries"):
                self.db.execute(f"ALTER TABLE subsidiaries ADD COLUMN {name} {kind}")
        for name, kind in (("currency", "TEXT"), ("rate", "REAL"), ("hash", "TEXT")):
            if name not in columns("notes"):
                self.db.execute(f"ALTER TABLE notes ADD COLUMN {name} {kind}")
        if "user" not in columns("audit"):
            self.db.execute("ALTER TABLE audit ADD COLUMN user TEXT")
        if "kind" not in columns("mails"):
            self.db.execute("ALTER TABLE mails ADD COLUMN kind TEXT")
        if "source" not in columns("lines"):
            self.db.execute("ALTER TABLE lines ADD COLUMN source TEXT")
        for name, kind in (("excluded", "INTEGER DEFAULT 0"), ("reason", "TEXT")):
            if name not in columns("lines"):
                self.db.execute(f"ALTER TABLE lines ADD COLUMN {name} {kind}")
        if "key" not in columns("lines"):
            self.db.execute("ALTER TABLE lines ADD COLUMN key TEXT")
            seen = Counter()
            for r in self.db.execute("SELECT rowid, * FROM lines ORDER BY rowid").fetchall():
                k = (date.fromisoformat(r["date"]), r["ref"], r["descr"], r["amount"])
                seen[(r["period"], r["sub"], k)] += 1
                self.db.execute("UPDATE lines SET key=? WHERE rowid=?",
                                (line_key(r["sub"], k, seen[(r["period"], r["sub"], k)]), r["rowid"]))

    def dec(self, currency=None):
        return 3 if (currency or self.get("currency")) in THREE_DECIMALS else 2

    def account(self, currency):
        if currency == self.get("currency"):
            return self.get("account_no")
        for item in self.get("other_accounts").split(","):
            name, _, number = item.partition("=")
            if name.strip().upper() == currency and number.strip():
                return number.strip()
        raise ValueError(f"Add the {currency} account number in Settings, e.g. {currency}=123456")

    def money(self, v, currency=None):
        return f"{v:,.{self.dec(currency)}f}"

    def numfmt(self, currency=None):
        z = "#,##0." + "0" * self.dec(currency)
        return f"{z}_);[Red]\\({z}\\)"

    def log(self, action, detail):
        with self.db:
            self.db.execute("INSERT INTO audit(at, action, detail, user) VALUES(?,?,?,?)",
                            (datetime.now().isoformat(" ", "seconds"), action, detail, self.user))

    # ---- users and sign-in
    @staticmethod
    def password_hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()

    def has_users(self):
        return bool(self.db.execute("SELECT 1 FROM users").fetchone())

    def users(self):
        return self.db.execute("SELECT name, role, created FROM users ORDER BY name").fetchall()

    def add_user(self, name, password, role=None):
        name = " ".join(str(name).split())
        if not 2 <= len(name) <= 40:
            raise ValueError("The user name must have 2 to 40 characters.")
        if len(password) < 6:
            raise ValueError("The password must have at least 6 characters.")
        if self.db.execute("SELECT 1 FROM users WHERE name=?", (name,)).fetchone():
            raise ValueError(f"{name} already exists.")
        role = role if role in ROLES else (ROLES[0] if not self.has_users() else ROLES[1])
        salt = os.urandom(16).hex()
        with self.db:
            self.db.execute("INSERT INTO users VALUES(?,?,?,?,?)", (name, salt, self.password_hash(password, salt), role,
                                                                    datetime.now().isoformat(" ", "seconds")))
        self.log("User added", f"{name} ({role})")

    def check_login(self, name, password):
        """The user's exact name and role when the password is right, else None."""
        row = self.db.execute("SELECT * FROM users WHERE name=?", (" ".join(str(name).split()),)).fetchone()
        if row and hmac.compare_digest(self.password_hash(password, row["salt"]), row["hash"]):
            return row["name"], row["role"]
        return None

    def set_password(self, name, password):
        if len(password) < 6:
            raise ValueError("The password must have at least 6 characters.")
        salt = os.urandom(16).hex()
        with self.db:
            self.db.execute("UPDATE users SET salt=?, hash=? WHERE name=?", (salt, self.password_hash(password, salt), name))
        self.log("Password changed", name)

    def remove_user(self, name):
        row = self.db.execute("SELECT role FROM users WHERE name=?", (name,)).fetchone()
        if not row:
            return
        if name.lower() == self.user.lower():
            raise ValueError("You cannot remove the user you are signed in as.")
        if row["role"] == ROLES[0] and self.db.execute("SELECT COUNT(*) FROM users WHERE role=?", (ROLES[0],)).fetchone()[0] < 2:
            raise ValueError("There must be at least one administrator.")
        with self.db:
            self.db.execute("DELETE FROM users WHERE name=?", (name,))
        self.log("User removed", name)

    def set_role(self, name, role):
        if role != ROLES[0] and self.db.execute("SELECT COUNT(*) FROM users WHERE role=? AND name<>?",
                                                (ROLES[0], name)).fetchone()[0] < 1:
            raise ValueError("There must be at least one administrator.")
        with self.db:
            self.db.execute("UPDATE users SET role=? WHERE name=?", (role, name))
        self.log("User role changed", f"{name}: {role}")

    def add_subsidiary(self, name):
        name = safe_name(name)
        row = self.db.execute("SELECT name FROM subsidiaries WHERE name=?", (name,)).fetchone()
        if row:
            name = row[0]
            with self.db:
                self.db.execute("UPDATE subsidiaries SET removed=0 WHERE name=?", (name,))
        else:
            with self.db:
                self.db.execute("INSERT INTO subsidiaries(name, billed_name) VALUES(?,?)", (name, name))
        (self.folders["output"] / name).mkdir(parents=True, exist_ok=True)
        return name

    def billed(self, sub):
        row = self.db.execute("SELECT billed_name FROM subsidiaries WHERE name=?", (sub,)).fetchone()
        return (row and row[0]) or sub

    # ---- removing subsidiaries (nothing is deleted, they are only hidden)
    def hidden(self):
        return {r[0].lower() for r in self.db.execute("SELECT name FROM subsidiaries WHERE removed=1")}

    def remove_subsidiary(self, name):
        name = self.add_subsidiary(name)  # it may so far exist only as a statement file
        with self.db:
            self.db.execute("UPDATE subsidiaries SET removed=1 WHERE name=?", (name,))
        self.log("Subsidiary removed", name)

    def restore_subsidiary(self, name):
        with self.db:
            self.db.execute("UPDATE subsidiaries SET removed=0 WHERE name=?", (name,))
        self.log("Subsidiary restored", name)

    # ---- email
    def recipients(self, sub):
        row = self.db.execute("SELECT email_to, email_cc FROM subsidiaries WHERE name=?", (sub,)).fetchone()
        return ((row and row[0]) or "", (row and row[1]) or "")

    def set_recipients(self, sub, to, cc):
        to, cc = "; ".join(addresses(to)), "; ".join(addresses(cc))
        with self.db:
            self.db.execute("UPDATE subsidiaries SET email_to=?, email_cc=? WHERE name=?", (to, cc, sub))

    def emailed(self, period, sub, number):
        return self.db.execute("SELECT MAX(at) FROM mails WHERE period=? AND sub=? AND number=? "
                               "AND COALESCE(kind,'note')='note'",
                               (period, sub, number)).fetchone()[0] or ""

    def build_mails(self, period, keys, sender="", schedule=True, separate=False, subject=None, body=None):
        """Turn chosen (subsidiary, category) notes into emails. Returns (mails, problems)."""
        subject = subject if subject is not None else self.get("mail_subject")
        body = body if body is not None else self.get("mail_body")
        ready, problems = defaultdict(list), []
        for sub, category in keys:
            note, label = self.note(period, sub, category), f"{sub} ({category})"
            if not note or note["status"] not in LOCKED:
                problems.append(f"{label}: approve it first, only approved notes are emailed.")
                continue
            files, problem = self.note_files(note, schedule)
            if problem:
                problems.append(f"{label}: {problem}")
            else:
                ready[(sub, category if separate else "")].append((category, note, files))
        mails = []
        for (sub, _), notes in ready.items():
            try:
                to, cc = (addresses(x) for x in self.recipients(sub))
            except ValueError as exc:
                problems.append(f"{sub}: {exc}")
                continue
            if not to:
                problems.append(f"{sub}: no To address. Use Set To / CC.")
                continue
            details = []
            for category, note, _ in notes:
                currency, value = self.note_value(note)
                details.append(f'- {note["number"]} ({CATEGORY_LABELS[category]}): {currency} {self.money(value, currency)}')
            words = {"{subsidiary}": self.billed(sub), "{month}": plabel(period), "{billing}": self.get("billing_party"),
                     "{details}": "\n".join(details), "{sender}": sender,
                     "{serial}": ", ".join(n["number"] for _, n, _ in notes)}

            def fill(template):
                return re.sub(r"\{\w+\}", lambda m: words.get(m.group(), m.group()), template)
            mails.append({"sub": sub, "to": to, "cc": cc, "subject": " ".join(fill(subject).split()), "body": fill(body),
                          "files": [f for _, _, files in notes for f in files],
                          "notes": [(category, note["number"]) for category, note, _ in notes]})
        return mails, problems

    @staticmethod
    def note_files(note, schedule):
        """The attachments of an approved note, or the reason it cannot be sent."""
        word, pdf, sheet = (Path(note[k] or "-") for k in ("docx", "pdf", "xlsx"))
        if not pdf.is_file():
            return [], "the PDF is missing. Use Update PDF from Word."
        if word.is_file() and word.stat().st_mtime > pdf.stat().st_mtime + 2:
            return [], "the Word file changed after the PDF was made. Use Update PDF from Word."
        if schedule and not sheet.is_file():
            return [], "the Excel schedule is missing."
        return [str(pdf)] + ([str(sheet)] if schedule else []), ""

    # ---- settlement and confirmation
    def settlement(self, period, sub, category):
        row = self.db.execute("SELECT * FROM settlement WHERE period=? AND sub=? AND category=?",
                              (period, sub, category)).fetchone()
        note = self.note(period, sub, category)
        mode, settled, confirmed = ((row["mode"], row["settled"], row["confirmed"]) if row else ("", "", ""))
        if note and note["status"] == "Paid":
            settled = "Settled"
        elif settled == "Settled" or not settled:
            settled = "Pending"
        return {"mode": mode or "", "settled": settled, "confirmed": confirmed or CONFIRMATION[0]}

    def set_settlement(self, period, sub, category, mode=None, settled=None, confirmed=None):
        """Record how a debit note is being settled. None leaves a value as it is."""
        note = self.note(period, sub, category)
        if not note:
            raise ValueError("Generate the debit note first.")
        if note["status"] not in LOCKED and (settled not in (None, "Pending") or
                                             confirmed not in (None, CONFIRMATION[0])):
            raise ValueError("Approve the note before recording settlement or confirmation.")
        now = self.settlement(period, sub, category)
        new = {"mode": now["mode"] if mode is None else mode,
               "settled": now["settled"] if settled is None else settled,
               "confirmed": now["confirmed"] if confirmed is None else confirmed}
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settlement VALUES(?,?,?,?,?,?)",
                            (period, sub, category, new["mode"], new["settled"], new["confirmed"]))
            if new["settled"] == "Settled" and note["status"] != "Paid":
                self.db.execute("UPDATE notes SET status='Paid' WHERE period=? AND sub=? AND category=?",
                                (period, sub, category))
            elif new["settled"] != "Settled" and note["status"] == "Paid":
                back = "Sent" if self.emailed(period, sub, note["number"]) else "Approved"
                self.db.execute("UPDATE notes SET status=? WHERE period=? AND sub=? AND category=?",
                                (back, period, sub, category))
        self.log("Settlement updated", f'{note["number"]}: {new["mode"] or "mode not set"}, {new["settled"]}, '
                                       f'{new["confirmed"]}')

    def reset_settlement(self, period, sub, category):
        """The figures changed: the mode stays, settlement and confirmation start again."""
        with self.db:
            self.db.execute("UPDATE settlement SET settled='Pending', confirmed=? WHERE period=? AND sub=? "
                            "AND category=?", (CONFIRMATION[0], period, sub, category))

    def outstanding(self, show="all"):
        """Debit notes that went to a subsidiary and still await confirmation or settlement, all months."""
        hidden, result = self.hidden(), []
        for note in self.db.execute("SELECT * FROM notes WHERE status IN ('Approved','Sent','Paid') "
                                    "ORDER BY period, sub, category").fetchall():
            period, sub, category = note["period"], note["sub"], note["category"]
            if sub.lower() in hidden:
                continue
            first = self.db.execute("SELECT MIN(at) FROM mails WHERE period=? AND sub=? AND number=? "
                                    "AND COALESCE(kind,'note')='note'", (period, sub, note["number"])).fetchone()[0]
            if not first and note["status"] == "Approved":
                continue  # it has not gone out yet
            state = self.settlement(period, sub, category)
            needs_confirmation = state["confirmed"] != "Confirmed"
            needs_settlement = state["settled"] != "Settled"
            if not (needs_confirmation or needs_settlement) or (show == "confirmation" and not needs_confirmation) \
                    or (show == "settlement" and not needs_settlement):
                continue
            count, last = self.db.execute("SELECT COUNT(*), MAX(at) FROM mails WHERE period=? AND sub=? AND number=? "
                                          "AND kind='reminder'", (period, sub, note["number"])).fetchone()
            currency, value = self.note_value(note)
            result.append({**state, "period": period, "sub": sub, "category": category, "number": note["number"],
                           "value": f"{currency} {self.money(value, currency)}", "sent": (first or "")[:10],
                           "days": (date.today() - date.fromisoformat(first[:10])).days if first else None,
                           "reminders": count, "last": (last or "")[:16]})
        return result

    def build_reminders(self, keys, sender="", schedule=True, subject=None, body=None):
        """One reminder per subsidiary for the chosen (period, subsidiary, category) notes."""
        subject = subject if subject is not None else self.get("reminder_subject")
        body = body if body is not None else self.get("reminder_body")
        open_items = {(r["period"], r["sub"], r["category"]): r for r in self.outstanding()}
        ready, problems = defaultdict(list), []
        for key in keys:
            item = open_items.get(tuple(key))
            if not item:
                problems.append(f"{key[1]} ({key[2]}): nothing is awaited for this note.")
                continue
            files, problem = self.note_files(self.note(*key), schedule)
            if problem:
                problems.append(f"{item['number']}: {problem}")
                continue
            ready[item["sub"]].append((item, files))
        mails = []
        for sub, items in ready.items():
            try:
                to, cc = (addresses(x) for x in self.recipients(sub))
                if not to:  # use the addresses the note was last sent to
                    last = self.db.execute("SELECT recipients, cc FROM mails WHERE sub=? ORDER BY at DESC", (sub,)).fetchone()
                    to, cc = (addresses(x) for x in (last if last else ("", "")))
            except ValueError as exc:
                problems.append(f"{sub}: {exc}")
                continue
            if not to:
                problems.append(f"{sub}: no To address. Use Set To / CC.")
                continue
            details = []
            for item, _ in items:
                awaiting = []
                if item["confirmed"] != "Confirmed":
                    awaiting.append("resolution of your query" if item["confirmed"] == "Disputed"
                                    else "your confirmation")
                if item["settled"] != "Settled":
                    what = {MODES[1]: "offset against the intercompany balance", MODES[2]: "payment"}
                    awaiting.append(("the balance of the " if item["settled"] == SETTLEMENT[1] else "")
                                    + what.get(item["mode"], "settlement"))
                sent = f", sent {date.fromisoformat(item['sent']):%d %b %Y}" if item["sent"] else ""
                details.append(f"- {item['number']} ({CATEGORY_LABELS[item['category']]}, {plabel(item['period'])}): "
                               f"{item['value']}{sent} - awaiting {' and '.join(awaiting)}")
            months = list(dict.fromkeys(plabel(i["period"]) for i, _ in items))
            words = {"{subsidiary}": self.billed(sub), "{month}": ", ".join(months), "{sender}": sender,
                     "{billing}": self.get("billing_party"), "{details}": "\n".join(details),
                     "{serial}": ", ".join(i["number"] for i, _ in items)}

            def fill(template):
                return re.sub(r"\{\w+\}", lambda m: words.get(m.group(), m.group()), template)
            mails.append({"sub": sub, "to": to, "cc": cc, "subject": " ".join(fill(subject).split()), "body": fill(body),
                          "files": [f for _, files in items for f in files],
                          "notes": [(i["period"], i["category"], i["number"]) for i, _ in items]})
        return mails, problems

    def record_reminder(self, mail, sender):
        now = datetime.now().isoformat(" ", "seconds")
        with self.db:
            for period, _, number in mail["notes"]:
                self.db.execute("INSERT INTO mails(at, period, sub, number, recipients, cc, subject, sender, kind) "
                                "VALUES(?,?,?,?,?,?,?,?,'reminder')",
                                (now, period, mail["sub"], number, "; ".join(mail["to"]), "; ".join(mail["cc"]),
                                 mail["subject"], sender))
        self.log("Reminder sent", f'{", ".join(n[2] for n in mail["notes"])} to {"; ".join(mail["to"])}')

    def record_mail(self, period, mail, sender):
        now = datetime.now().isoformat(" ", "seconds")
        with self.db:
            for category, number in mail["notes"]:
                self.db.execute("INSERT INTO mails(at, period, sub, number, recipients, cc, subject, sender, kind) "
                                "VALUES(?,?,?,?,?,?,?,?,'note')",
                                (now, period, mail["sub"], number, "; ".join(mail["to"]), "; ".join(mail["cc"]),
                                 mail["subject"], sender))
                self.db.execute("UPDATE notes SET status='Sent' WHERE period=? AND sub=? AND category=? "
                                "AND status='Approved'", (period, mail["sub"], category))
        self.log("Emailed", f'{", ".join(n for _, n in mail["notes"])} to {"; ".join(mail["to"])}')

    # ---- scanning
    def statement_index(self):
        """Every statement under the linked folder, as [(path, month of its folder or None)]."""
        top = self.folders["input"].resolve()
        skip = {self.folders["output"].resolve(), self.folders["master"].resolve()} - {top}
        found = []

        def walk(folder, month, depth):
            try:
                entries = sorted(folder.iterdir())
            except OSError:
                return
            for p in entries:
                if p.is_file():
                    if p.suffix.lower() in EXTS and not p.name.startswith(("~$", ".", "Debit Note Master")):
                        found.append((p, month))
                elif depth < 4 and p.is_dir() and p.resolve() not in skip and not p.name.startswith((".", "_")) \
                        and p.name not in ("Backups", "Old master files"):
                    walk(p, folder_month(p.name) or month, depth + 1)

        walk(top, folder_month(top.name), 0)
        if folder_month(top.name):  # one month folder was linked: use its neighbours for the other months
            for p in sorted(top.parent.iterdir()):
                if p.is_dir() and p != top and p.resolve() not in skip and folder_month(p.name):
                    walk(p, folder_month(p.name), 1)
        return found

    def statement_files(self, period=None):
        """(files of the month, files of the month before). Without month folders every file counts as current."""
        index = self.statement_index()
        if not period:
            return [p for p, _ in index], []

        def of(wanted):
            year, month = int(wanted[:4]), int(wanted[5:])
            exact = [p for p, m in index if m == (year, month)]
            return exact or [p for p, m in index if m == (None, month)]

        current = of(period)
        if current:
            return current, of(shift_period(period, -1))  # for items missed last month
        return [p for p, m in index if m is None], []

    def shown_name(self, path):
        top = self.folders["input"].resolve()
        base = top.parent if folder_month(top.name) else top
        return str(path.relative_to(base))

    def scan(self, period=None):
        """Group the statements for a month by subsidiary. Returns (groups, errors).
        Files of removed subsidiaries are listed in self.ignored."""
        groups, errors = {}, []
        self.ignored = defaultdict(list)
        hidden = self.hidden()
        current, previous = self.statement_files(period)
        for path, is_current in [(p, True) for p in current] + [(p, False) for p in previous]:
            try:
                stamp = (path.stat().st_mtime_ns, path.stat().st_size)
                if self.cache.get(path, (None,))[0] != stamp:
                    self.cache[path] = (stamp, parse_statement(path))
                sub, lines, warnings = self.cache[path][1]
            except Exception as exc:
                if is_current:
                    errors.append((path.name, str(exc)))
                continue
            if sub.lower() in hidden:
                if is_current:
                    self.ignored[sub].append(path.name)
                continue
            if not is_current and sub.lower() not in groups:
                continue
            g = groups.setdefault(sub.lower(), {"sub": sub, "files": [], "lines": [], "warnings": []})
            g["files"].append(self.shown_name(path))
            g["lines"].append(lines)
            if is_current:
                g["warnings"] += warnings
        return {g["sub"]: g for g in groups.values()}, errors

    def check_before_update(self, groups, names):
        """Reasons to look twice before billing: a heading that disagrees with the file name, or copied statements."""
        notes = [w for n in names for w in groups[n]["warnings"] if "heading says" in w]
        same = defaultdict(list)
        for n in names:
            content = frozenset((x["date"], x["ref"], x["desc"], x["amount"]) for f in groups[n]["lines"] for x in f)
            if content:
                same[content].append(n)
        notes += [f"{', '.join(subs)} have exactly the same transactions." for subs in same.values() if len(subs) > 1]
        return notes

    def master_subsidiaries(self):
        """Subsidiaries that already have a master file in the master folder."""
        hidden = self.hidden()
        return sorted(f.stem[len(MASTER_PREFIX):] for f in self.folders["master"].glob(f"{MASTER_PREFIX}*.xlsx")
                      if not OLD_MASTER.fullmatch(f.name) and f.stem[len(MASTER_PREFIX):].lower() not in hidden)

    def empty_reason(self, period=None):
        """Why no statement is listed, in words the accountant can act on."""
        folder = self.folders["input"]
        index = self.statement_index()
        current = self.statement_files(period)[0]
        if current and self.ignored:
            return (f"{len(current)} statement file(s) were found, but they belong to removed subsidiaries: "
                    f"{', '.join(sorted(self.ignored))}.\n\nOpen Subsidiaries and click Restore removed, or name each file "
                    "<Subsidiary>_Statement ... so it is read for the right subsidiary.")
        if index and not current:
            months = sorted({(m[0] or 0, m[1]) for _, m in index if m})
            listed = ", ".join(f"{calendar.month_abbr[m]} {y or ''}".strip() for y, m in months)
            return (f"No statement folder for {plabel(period)}.\n\nMonth folders found: {listed}.\nChoose that month at "
                    f"the top, or add a folder named like {plabel(period).replace(' ', '-')} under the statement folder.")
        others = [p.name for p in sorted(folder.iterdir()) if p.is_file() and not p.name.startswith((".", "~$"))]
        text = (f"NO STATEMENT OF ACCOUNT FOUND in:\n{folder}\nor in its subfolders.\n\nSupported files: "
                f"{', '.join(EXTS)}")
        if others:
            text += "\nFiles in this folder that cannot be read: " + ", ".join(others[:6])
        return text + "\n\nCopy the statements into this folder and click Refresh, or choose another folder."

    def period_lines(self, sub, file_lines, period):
        """Lines that belong on the debit note of `period`: that month's lines plus earlier ones on no note.
        Already billed lines are never repeated; reversals are paired only among unbilled lines."""
        keywords, payments = self.get("payroll_keywords"), self.get("payment_keywords")
        floor = parse_amount(self.get("ignore_below")) or 0
        union, store, file_months = Counter(), {}, defaultdict(set)
        for lines in file_lines:
            for ln in lines:
                file_months[ln["file"]].add(ln["date"].strftime("%Y-%m"))
            seen = Counter()
            for ln in lines:
                k = (ln["date"], ln["ref"], ln["desc"], ln["amount"])
                seen[k] += 1
                store.setdefault((k, seen[k]), ln)
            union |= seen
        rows = self.db.execute("SELECT * FROM lines WHERE sub=?", (sub,)).fetchall()
        assigned = {r["key"]: r for r in rows}
        notes = self.db.execute("SELECT period, category, status FROM notes WHERE sub=?", (sub,)).fetchall()
        notes += self.db.execute("SELECT period, category, status FROM recycle WHERE sub=?", (sub,)).fetchall()
        noted = {(n["period"], n["category"]) for n in notes if n["status"] not in ("Outdated", NOT_GENERATED)}
        locked = {(n["period"], n["category"]) for n in notes if n["status"] in LOCKED}
        overrides = {r["key"]: r for r in self.db.execute("SELECT * FROM overrides")}
        skipped = {r[0] for r in self.db.execute("SELECT key FROM skipped WHERE period=?", (period,))}
        never = {r[0] for r in self.db.execute("SELECT key FROM skipped WHERE period='*'")}
        end, present, result = pdays(period)[1], set(), []
        for k, count in union.items():
            for i in range(1, count + 1):
                key = line_key(sub, k, i)
                present.add(key)
                old = assigned.get(key)
                if k[0] > end or (old and old["period"] != period
                                  and (old["period"] > period or (old["period"], old["category"]) in noted)):
                    continue
                ln = dict(store[(k, i)], key=key, earlier=k[0].strftime("%Y-%m") < period,
                          here=bool(old and old["period"] == period), auto="")
                payroll = has_word(f'{ln["desc"]} {ln["type"]} {ln["sheet"]}', keywords)
                ln["category"] = "Payroll" if payroll else "Others"
                if key in overrides and overrides[key]["category"]:
                    ln["category"] = overrides[key]["category"]
                if ln["amount"] < 0 and has_word(ln["desc"], payments):
                    ln["auto"] = "Payment/receipt"
                result.append(ln)
        # keep this month's lines if their statement file was removed or replaced (but not if merely corrected)
        identities = {(str(k[0]), k[1], k[2]) for k in union}
        for r in rows:
            month = r["date"][:7]
            if (r["period"] == period and r["key"] not in present and month not in file_months.get(r["source"], ())
                    and (r["date"], r["ref"], r["descr"]) not in identities):
                result.append({"date": date.fromisoformat(r["date"]), "ref": r["ref"], "desc": r["descr"],
                               "amount": r["amount"], "category": r["category"], "key": r["key"], "here": True,
                               "earlier": month < period, "auto": "", "retained": True, "file": r["source"]})
        result.sort(key=lambda x: x["date"])
        open_lines = [x for x in result if not x["auto"] and not x.get("retained")]
        # an amount changed after billing must not be billed a second time in full
        gone = {(r["date"], r["ref"], r["descr"]): r["amount"] for r in rows
                if r["period"] != period and (r["period"], r["category"]) in noted and r["key"] not in present}
        for ln in open_lines:
            before = gone.get((str(ln["date"]), ln["ref"], ln["desc"]))
            if before is not None:
                ln["auto"] = f"Amended: billed before as {self.money(before)}"
        for credit in [x for x in open_lines if x["amount"] < 0]:
            matches = [d for d in open_lines if not d["auto"] and d["category"] == credit["category"]
                       and abs(d["amount"] + credit["amount"]) < 0.0005
                       # an approved line is never cancelled by a later entry; that entry is billed next month
                       and ((period, d["category"]) not in locked or d["here"] == credit["here"])]
            if matches and not credit["auto"]:
                best = max(matches, key=lambda d: (bool(d["ref"]) and d["ref"] == credit["ref"],
                                                   d["desc"].lower().startswith("accrual")))
                best["auto"] = credit["auto"] = "Reversal pair"
        for ln in result:
            if not ln["auto"] and abs(ln["amount"]) < floor:
                ln["auto"] = "Rounding"
            ln["include"] = not ln["auto"]
            choice = overrides.get(ln["key"])
            if choice and choice["include"] is not None:
                ln["include"] = bool(choice["include"])
            if ln["key"] in skipped:
                ln["include"], ln["auto"] = False, "Left out of this month"
            elif ln["key"] in never and ln["earlier"] and not ln["here"]:
                ln["include"], ln["auto"] = False, "Marked as already billed"
            if ln["include"] and not ln["here"] and (period, ln["category"]) in locked:
                ln["include"], ln["auto"] = False, "Late: this note is already approved"
        return result

    @staticmethod
    def missed(lines):
        """Earlier-month lines that would be newly added to this month's note."""
        return [x for x in lines if x["include"] and x["earlier"] and not x["here"]]

    @staticmethod
    def signature(lines):
        data = sorted((str(x["date"]), x["ref"], x["desc"], x["amount"], x["category"]) for x in lines if x["include"])
        return hashlib.sha1(repr(data).encode()).hexdigest()

    def master_status(self, sub, period, lines):
        row = self.db.execute("SELECT sig FROM updates WHERE period=? AND sub=?", (period, sub)).fetchone()
        late = sum(x["auto"].startswith("Late") for x in lines)
        extra = f" ({late} late item(s) go to the next month)" if late else ""
        if not row:
            return "Pending" if any(x["include"] for x in lines) else "No transactions" + extra
        return "Updated" + extra if row[0] == self.signature(lines) else "Changed - update again"

    def subsidiary_status(self, period, groups):
        """One row per subsidiary: where its work for the month stands."""
        rows = defaultdict(dict)
        for r in self.note_rows(period):
            rows[r["sub"].lower()][r["category"]] = r
        found = {safe_name(k).lower(): g for k, g in groups.items()}
        names = {r[0].lower(): r[0] for r in self.db.execute(
            "SELECT name FROM subsidiaries WHERE COALESCE(removed,0)=0")}
        for low, g in found.items():
            if low not in self.hidden():
                names.setdefault(low, g["sub"])
        result = []
        for low, sub in sorted(names.items()):
            files, notes = found.get(low), rows.get(low, {})
            stored = self.db.execute("SELECT COUNT(*) FROM lines WHERE period=? AND sub=?", (period, sub)).fetchone()[0]
            received = bool(files) and any(x["date"].strftime("%Y-%m") == period for f in files["lines"] for x in f)
            master = self.master_status(sub, period, self.period_lines(sub, files["lines"], period)) if files \
                else "Updated" if stored else "-"
            due = [r for r in notes.values() if r["status"] != "Nil / credit balance"]
            states = {r["status"] for r in due}
            numbers = [r["number"] for r in due if r.get("number")]
            mailed = sum(bool(self.emailed(period, sub, n)) for n in numbers)
            email = "-" if not numbers else "Emailed" if mailed == len(numbers) else \
                f"{mailed} of {len(numbers)} emailed" if mailed else "Not emailed"
            if master.startswith(("Pending", "Changed")):
                stage = "Update master file"
            elif not stored:
                stage = "Nothing to bill" if received else "Awaiting statement"
            elif not due:
                stage = "Nothing to bill" if notes else "Debit note deleted"
            elif states & {"Ready to generate", "Outdated"}:
                stage = "Generate debit note"
            elif "Draft" in states:
                stage = "Awaiting approval"
            elif "Approved" in states:
                stage = "Ready to email"
            elif states == {"Paid"}:
                stage = "Completed"
            else:
                stage = "Sent - awaiting payment"
            result.append({"sub": sub, "stage": stage, "statement": "Received" if received else "Missing",
                           "master": master, "notes": notes, "email": email})
        return result

    # ---- master file
    def master_path(self, sub):
        return self.folders["master"] / f"{MASTER_PREFIX}{safe_name(sub)}.xlsx"

    def old_masters(self):
        """Combined master files written by earlier versions of the application."""
        return sorted(f for f in self.folders["master"].glob(f"{MASTER_PREFIX}*.xlsx") if OLD_MASTER.fullmatch(f.name))

    def old_rows(self, sub):
        """Rows of this subsidiary in the old files, converted to the new column layout."""
        rows = []
        for path in self.old_masters():
            category = CATEGORY_LABELS[OLD_MASTER.fullmatch(path.name)[1]]
            for ws in openpyxl.load_workbook(path).worksheets:
                if str(ws["C1"].value).lower() == sub.lower():
                    rows += [[r[0], r[1], r[2], category, r[3], r[4], *r[5:]]
                             for r in ws.iter_rows(min_row=7, values_only=True) if len(r) >= 5 and r[0] not in (None, "")]
        return rows

    def update_master(self, groups, names, period, carry="include"):
        """carry: what to do with earlier-month items on no note: include, skip (this month) or never.
        Returns {subsidiary: message}; messages starting 'Updated' mean success."""
        results, todo = {}, {}
        for name in names:
            sub = self.add_subsidiary(name)
            files = groups[name]["lines"]
            lines = self.period_lines(sub, files, period)
            if carry != "include":
                with self.db:
                    for x in self.missed(lines):
                        if carry == "skip":
                            self.db.execute("INSERT OR IGNORE INTO skipped VALUES(?,?)", (period, x["key"]))
                        else:
                            self.db.execute("INSERT OR IGNORE INTO skipped VALUES('*',?)", (x["key"],))
                lines = self.period_lines(sub, files, period)
            status = self.master_status(sub, period, lines)
            blocked = []
            for n in self.db.execute("SELECT category FROM notes WHERE period=? AND sub=? AND status IN (?,?,?) UNION "
                                     "SELECT category FROM recycle WHERE period=? AND sub=? AND status IN (?,?,?)",
                                     (period, sub, *LOCKED) * 2).fetchall():
                now = {x["key"] for x in lines if x["include"] and x["category"] == n["category"]}
                before = {r[0] for r in self.db.execute("SELECT key FROM lines WHERE period=? AND sub=? AND category=?",
                                                        (period, sub, n["category"]))}
                if now != before:
                    blocked.append(n["category"])
            if status.startswith("No transactions"):
                results[name] = status
            elif blocked:
                results[name] = f"Locked: approved {' and '.join(blocked)} note would change (reopen or restore it first)"
            else:
                todo[name] = (sub, files, lines)
        if not todo:
            return results
        now = datetime.now().isoformat(" ", "seconds")
        with self.db:  # rolled back if the master file cannot be written
            for sub, files, lines in todo.values():
                used = [x for x in lines if x["include"]]
                content = lambda: {(r["key"], r["category"]) for r in self.db.execute(
                    "SELECT key, category FROM lines WHERE period=? AND sub=?", (period, sub))}
                before = content()
                sources = set()
                for x in used:
                    for r in self.db.execute("SELECT period FROM lines WHERE sub=? AND key=? AND period<>?",
                                             (sub, x["key"], period)).fetchall():
                        sources.add(r[0])
                    self.db.execute("DELETE FROM lines WHERE sub=? AND key=?", (sub, x["key"]))
                self.db.execute("DELETE FROM lines WHERE period=? AND sub=?", (period, sub))
                kept_out = {r[0]: r[1] for r in self.db.execute("SELECT key, reason FROM excluded WHERE sub=?", (sub,))}
                self.db.executemany(
                    "INSERT INTO lines(period, sub, category, date, ref, descr, amount, key, source, excluded, reason) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    [(period, sub, x["category"], str(x["date"]), x["ref"], x["desc"], x["amount"], x["key"], x["file"],
                      int(x["key"] in kept_out), kept_out.get(x["key"])) for x in used])
                self.db.execute("INSERT OR REPLACE INTO updates VALUES(?,?,?,?)", (period, sub, self.signature(lines), now))
                self.db.execute("DELETE FROM removed WHERE period=? AND sub=?", (period, sub))
                for category in CATS:
                    if {k for k, c in before if c == category} != {k for k, c in content() if c == category}:
                        self.db.execute("UPDATE notes SET status='Outdated' WHERE period=? AND sub=? AND category=? "
                                        "AND status='Draft'", (period, sub, category))
                for source in sources:
                    own = next((g["lines"] for k, g in self.scan(source)[0].items() if k.lower() == sub.lower()), files)
                    self.db.execute("UPDATE updates SET sig=? WHERE period=? AND sub=?",
                                    (self.signature(self.period_lines(sub, own, source)), source, sub))
            self.write_masters([sub for sub, _, _ in todo.values()])
        for name, (sub, files, lines) in todo.items():
            results[name] = self.master_status(sub, period, lines)
            added = [x for x in lines if x["include"] and x["earlier"]]
            self.log("Master updated", f"{sub} {period}" + (f", {len(added)} earlier item(s)" if added else ""))
        return results

    def write_masters(self, subs):
        """Rewrite the master file of each subsidiary; either all files are saved or none."""
        old = self.old_masters()
        if old:  # convert every subsidiary at once, so the old combined files can be put away
            subs = list({*subs, *(r[0] for r in self.db.execute("SELECT DISTINCT sub FROM updates"))})
        saved = []
        with tempfile.TemporaryDirectory() as tmp:
            for sub in subs:
                target = self.master_path(sub)
                temp = Path(tmp) / target.name
                self.write_master_file(target, sub).save(temp)
                saved.append((temp, target))
            backups = self.folders["master"] / "Backups"
            backups.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            originals, created = [], []
            for _, target in saved:
                if target.exists():
                    copy = backups / f"{target.stem} {stamp}.xlsx"
                    shutil.copy2(target, copy)
                    originals.append((copy, target))
                    pattern = re.escape(target.stem) + r" \d{8}_\d{6}_\d{6}\.xlsx"
                    for extra in sorted(f for f in backups.iterdir() if re.fullmatch(pattern, f.name))[:-20]:
                        extra.unlink()
                else:
                    created.append(target)
            try:
                for temp, target in saved:
                    shutil.copyfile(temp, target)
            except OSError:
                for copy, target in originals:
                    try:
                        shutil.copyfile(copy, target)
                    except OSError:
                        pass
                for target in created:
                    target.unlink(missing_ok=True)
                raise
        if old:
            archive = self.folders["master"] / "Old master files"
            archive.mkdir(exist_ok=True)
            for f in old:
                try:
                    f.replace(archive / f.name)
                except OSError:
                    self.log("Old master file not moved", f"{f.name} is open")

    def write_master_file(self, target, sub):
        """Return the subsidiary's workbook (one sheet, all months, both categories) brought up to date."""
        existed = target.exists()
        wb = openpyxl.load_workbook(target) if existed else openpyxl.Workbook()
        ws = next((s for s in wb.worksheets if str(s["C1"].value).lower() == sub.lower()), None)
        if ws is None:
            ws = wb.create_sheet(safe_name(sub)[:31], 0) if existed else wb.active
            ws.title = safe_name(sub)[:31]
            ws["C1"], ws["A3"] = sub, "Expense type : Payroll and Other expenses"
            ws["C1"].font = Font(name="Arial", size=12, bold=True, color="0000FF")
            heads = ["S No.", "Date", "Description", "Category", f'Amount {self.get("currency")}',
                     "Included in Debit note - Month"]
            for col, text in enumerate(heads, 1):
                style_head(ws.cell(6, col, text))
            for col, width in zip("ABCDEF", (8, 13, 90, 24, 20, 30)):
                ws.column_dimensions[col].width = width
            ws.freeze_panes = "A7"
        old = [list(r) for r in ws.iter_rows(min_row=7, values_only=True) if len(r) >= 6 and r[0] not in (None, "")]
        if not existed:
            old = self.old_rows(sub)
        known = {plabel(r[0]) for r in self.db.execute("SELECT period FROM updates WHERE sub=?", (sub,))}
        mark = " - EXCLUDED"
        ident = lambda day, text, category, amount: (str(day)[:10], text, category, round(float(amount or 0), 3))
        extras = {ident(*r[1:5]): r[6:] for r in old if any(v is not None for v in r[6:])}  # accountant's own columns
        rows = [r for r in old if str(r[5]).split(mark)[0] not in known]  # months this database has never processed stay untouched
        for r in self.db.execute("SELECT * FROM lines WHERE sub=?", (sub,)).fetchall():
            day, category = datetime.fromisoformat(r["date"]), CATEGORY_LABELS[r["category"]]
            label = plabel(r["period"]) + (mark + (f": {r['reason']}" if r["reason"] else "") if r["excluded"] else "")
            rows.append([0, day, r["descr"], category, r["amount"], label,
                         *extras.get(ident(day, r["descr"], category, r["amount"]), ())])
        rows.sort(key=lambda r: (str(r[1])[:10], r[3]))
        if ws.max_row >= 7:
            ws.delete_rows(7, ws.max_row - 6)
        for n, values in enumerate(rows, 1):
            values[0] = n
            for col, value in enumerate(values, 1):
                c = put_cell(ws, 6 + n, col, value)
                c.font, c.border = Font(name="Times New Roman", size=10), BOX
                c.alignment = Alignment(vertical="top", wrap_text=col == 3)
            if mark in str(values[5]):  # left out of the debit note: grey, struck through
                for col in range(1, 7):
                    ws.cell(6 + n, col).font = Font(name="Times New Roman", size=10, italic=True, strike=True, color="808080")
                    ws.cell(6 + n, col).fill = PatternFill("solid", fgColor="EDEDED")
                ws.cell(6 + n, 6).font = Font(name="Times New Roman", size=10, bold=True, color="C00000")
            ws.cell(6 + n, 2).number_format = "dd-mmm-yy"
            ws.cell(6 + n, 5).number_format = self.numfmt()
        total = 7 + len(rows)
        end = max(total - 1, 7)
        for row, label in ((3, "Payroll"), (4, "Other expenses")):
            ws.cell(row, 4, f"Total {label}").font = Font(name="Arial", size=10, bold=True)
            c = ws.cell(row, 5, f'=SUMIFS(E7:E{end},D7:D{end},"{label}",F7:F{end},"<>*EXCLUDED*")')
            c.number_format, c.font = self.numfmt(), Font(name="Arial", size=10, bold=True)
        ws.cell(total, 3, "TOTAL")
        ws.cell(total, 5, f'=SUMIF(F7:F{end},"<>*EXCLUDED*",E7:E{end})' if rows else 0).number_format = self.numfmt()
        for col in range(1, 7):
            style_head(ws.cell(total, col))
        ws.auto_filter.ref = f"A6:F{end}"
        return wb

    # ---- debit notes
    def note_rows(self, period):
        amounts = {(r["sub"], r["category"]): round(r["a"], 3) for r in self.db.execute(
            "SELECT sub, category, SUM(CASE WHEN excluded=1 THEN 0 ELSE amount END) a FROM lines WHERE period=? "
            "GROUP BY sub, category", (period,))}
        notes = {(r["sub"], r["category"]): dict(r)
                 for r in self.db.execute("SELECT * FROM notes WHERE period=?", (period,))}
        rows = []
        binned = {(r["sub"], r["category"], r["items"])
                  for r in self.db.execute("SELECT * FROM recycle WHERE period=?", (period,))}
        binned |= {(r["sub"], r["category"], r["items"])
                   for r in self.db.execute("SELECT * FROM removed WHERE period=?", (period,))}
        hidden = self.hidden()
        for key in sorted(set(amounts) | set(notes), key=lambda k: (k[0].lower(), k[1])):
            if key[0].lower() in hidden:
                continue
            if key not in notes and (*key, self.items(period, *key)) in binned:
                continue
            note = notes.get(key, {})
            status = note.get("status") or ("Ready to generate" if amounts.get(key, 0) > 0 else "Nil / credit balance")
            amount = note["amount"] if status in LOCKED else amounts.get(key, 0)
            rows.append({**note, "sub": key[0], "category": key[1], "amount": amount, "status": status})
        return rows

    def generate(self, sub, category, period, note_date, currency=None, rate=1.0, overwrite_edited=False):
        old = self.note(period, sub, category)
        if old and old["status"] in LOCKED:
            raise ValueError("Already approved. Reopen or delete it before generating again.")
        lines = self.db.execute("SELECT * FROM lines WHERE period=? AND sub=? AND category=? AND excluded=0 "
                                "ORDER BY date", (period, sub, category)).fetchall()
        total = round(sum(x["amount"] for x in lines), 3)
        if total <= 0:
            raise ValueError("Nothing to bill: the balance is zero or a credit.")
        if not self.get("billing_party").strip():
            raise ValueError("Enter the Billing Party name first.")
        base_currency = self.get("currency")
        currency = currency or base_currency
        if currency == base_currency:
            rate = 1.0
        elif not rate or rate <= 0:
            raise ValueError(f"Enter the exchange rate: 1 {base_currency} = ? {currency}")
        self.account(currency)
        amounts = [exchange(x["amount"], rate, self.dec(currency)) for x in lines]
        billed_total = round(sum(amounts), self.dec(currency))
        base = f"{note_date:%d%m%y} {sub}" + (" Payroll" if category == "Payroll" else "")
        number, n = base, 2
        while self.db.execute("SELECT 1 FROM notes WHERE number=? AND NOT(period=? AND sub=? AND category=?) "
                              "UNION SELECT 1 FROM recycle WHERE number=?",
                              (number, period, sub, category, number)).fetchone():
            number, n = f"{base}-{n}", n + 1
        folder = self.folders["output"] / sub / period
        folder.mkdir(parents=True, exist_ok=True)
        # keep the whole path, including backup suffixes added later, within the Windows limit of 260 characters
        room = max(30, 195 - len(str(folder.resolve())))
        tail = f" DN - {plabel(period)} - {category}"
        first_stem = stem = safe_name(safe_name(self.billed(sub), max(8, min(100, room - len(tail)))) + tail, 140)
        taken = {r[0].lower() for r in self.db.execute("SELECT docx FROM recycle")}
        n = 2
        while str(folder / f"{stem}.docx").lower() in taken:
            stem, n = f"{first_stem} ({n})", n + 1
        word, excel = folder / f"{stem}.docx", folder / f"{stem}.xlsx"
        if old and old["docx"] and Path(old["docx"]).exists():
            previous = Path(old["docx"])
            if is_open(previous):
                raise ValueError("The Word file is open. Save and close it first.")
            if self.edited(old):
                if not overwrite_edited:
                    raise ValueError("The Word file was edited by you. It was not overwritten.")
                shutil.copy2(previous, previous.with_name(f"{previous.stem} (edited backup {datetime.now():%Y%m%d_%H%M%S}).docx"))
        self.write_note(word, sub, category, period, number, note_date, billed_total, currency, lines)
        self.write_schedule(excel, sub, category, period, lines, currency, rate, amounts)
        if old and old["docx"] and Path(old["docx"]) != word:  # billed name changed: retire the old files
            self.retire(old)
        with self.db:
            self.db.execute("DELETE FROM recycle WHERE period=? AND sub=? AND category=? AND status=?",
                            (period, sub, category, NOT_GENERATED))
            self.db.execute("INSERT OR REPLACE INTO notes(period, sub, category, number, note_date, amount, status, docx, "
                            "xlsx, pdf, currency, rate, hash) VALUES(?,?,?,?,?,?,'Draft',?,?,'',?,?,?)",
                            (period, sub, category, number, str(note_date), total, str(word), str(excel), currency, rate,
                             file_hash(word)))
        self.reset_settlement(period, sub, category)
        self.log("Generated", f"{number} {currency} {self.money(billed_total, currency)}")

    @staticmethod
    def edited(note):
        """True if the Word file differs from the one the application wrote."""
        path = Path(note["docx"] or "")
        return path.is_file() and file_hash(path) != note["hash"]

    def note_value(self, note):
        """(currency, amount) as printed on the debit note."""
        currency, rate = note["currency"] or self.get("currency"), note["rate"] or 1
        lines = self.db.execute("SELECT amount FROM lines WHERE period=? AND sub=? AND category=? AND excluded=0",
                                (note["period"], note["sub"], note["category"])).fetchall()
        d = self.dec(currency)
        return currency, round(sum(exchange(x[0], rate, d) for x in lines), d)

    def entries(self, period, sub, category):
        return self.db.execute("SELECT * FROM lines WHERE period=? AND sub=? AND category=? ORDER BY date, rowid",
                               (period, sub, category)).fetchall()

    def exclude(self, period, sub, category, keys, leave_out=True, reason=""):
        """Keep transactions out of the debit note and its schedule (or bring them back). They stay in the master
        file, marked EXCLUDED, and stay excluded when the master file is updated again."""
        keys = list(dict.fromkeys(keys))
        note = self.note(period, sub, category)
        if note and note["status"] in LOCKED:
            raise ValueError("This debit note is already approved. Reopen it first.")
        mine = {r["key"]: r for r in self.entries(period, sub, category)}
        keys = [k for k in keys if k in mine and bool(mine[k]["excluded"]) != leave_out]
        if not keys:
            raise ValueError("Nothing to change: the selected entries are already " +
                             ("excluded." if leave_out else "included."))
        now = datetime.now().isoformat(" ", "seconds")
        with self.db:  # undone if the master file cannot be written
            for key in keys:
                if leave_out:
                    self.db.execute("INSERT OR REPLACE INTO excluded VALUES(?,?,?,?)", (sub, key, reason.strip(), now))
                else:
                    self.db.execute("DELETE FROM excluded WHERE sub=? AND key=?", (sub, key))
                self.db.execute("UPDATE lines SET excluded=?, reason=? WHERE sub=? AND key=?",
                                (int(leave_out), reason.strip() if leave_out else None, sub, key))
            if note and note["status"] == "Draft":
                self.db.execute("UPDATE notes SET status='Outdated' WHERE period=? AND sub=? AND category=?",
                                (period, sub, category))
            self.reset_settlement(period, sub, category)
            if self.master_path(sub).exists() or self.db.execute("SELECT 1 FROM updates WHERE sub=?", (sub,)).fetchone():
                self.write_masters([sub])
        self.log("Excluded" if leave_out else "Included again",
                 f"{sub} {category} {period}: {len(keys)} transaction(s)" + (f" - {reason.strip()}" if reason.strip() else ""))
        return len(keys)

    # ---- backups
    @staticmethod
    def half_year(today=None):
        """(label, end date) of the latest half-year (ending 30 June or 31 December) that has ended or ends today."""
        today = today or date.today()
        if today >= date(today.year, 12, 31):
            return f"{today.year} H2", date(today.year, 12, 31)
        if today >= date(today.year, 6, 30):
            return f"{today.year} H1", date(today.year, 6, 30)
        return f"{today.year - 1} H2", date(today.year - 1, 12, 31)

    DATA_TABLES = ("lines", "notes", "updates", "overrides", "skipped", "recycle", "removed", "mails", "settlement",
                   "excluded", "audit")

    def clear_database(self, everything=False):
        """Empty the database after a full backup. Subsidiaries (names, billing names, email addresses) and settings
        stay unless everything is True. Files already saved in the folders are never touched."""
        saved = self.backup(self.backup_folder(), None, auto="") if self.has_data() else None
        with self.db:
            for table in self.DATA_TABLES + (("subsidiaries",) if everything else ()):
                self.db.execute(f"DELETE FROM {table}")
            if everything:
                self.db.execute("DELETE FROM settings WHERE key<>'auto_backup_last'")
        self.db.execute("VACUUM")
        self.cache = {}
        self.log("Database cleared", ("everything, including subsidiaries and settings" if everything
                                      else "transactions, debit notes, emails and history") +
                 (f"; backup {saved.name}" if saved else ""))
        return saved

    def backup_folder(self):
        chosen = load_ui().get("backup_folder", "")
        return Path(chosen) if chosen else self.folders["master"] / "DMS Backups"

    def backup_periods(self):
        found = {r[0] for r in self.db.execute("SELECT period FROM lines UNION SELECT period FROM notes "
                                               "UNION SELECT period FROM updates")}
        return sorted(p for p in found if p and re.fullmatch(r"\d{4}-\d\d", p))

    def has_data(self):
        return bool(self.db.execute("SELECT 1 FROM lines UNION SELECT 1 FROM notes UNION SELECT 1 FROM updates "
                                    "LIMIT 1").fetchone())

    def auto_backup_due(self, today=None):
        label, _ = self.half_year(today)
        return label if self.has_data() and label > (self.get("auto_backup_last") or "") else None

    def run_auto_backup(self, today=None):
        label = self.auto_backup_due(today)
        if not label:
            return None
        path = self.backup(self.backup_folder(), None, auto=label)
        self.put("auto_backup_last", label)
        return label, path

    def backup(self, folder, periods=None, auto=""):
        """A zip with the database, the master files and the output files. Everything when periods is None;
        otherwise the debit notes and statements of those months (the database and master files are always whole)."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        periods = sorted(set(periods)) if periods else None
        stamp = f"{datetime.now():%Y-%m-%d %H%M%S}"
        if auto:
            title = f"DMS Automatic backup {auto} (taken {stamp})"
        elif periods is None:
            title = f"DMS Full backup {stamp}"
        else:
            span = plabel(periods[0]) if len(periods) == 1 else f"{plabel(periods[0])} to {plabel(periods[-1])}"
            title = f"DMS Backup {span} ({len(periods)} month{'s' * (len(periods) > 1)}) {stamp}"
        target = folder / (safe_name(title, 150) + ".zip")
        partial = target.with_name(target.name + ".part")
        skip_root = folder.resolve()

        def inside(path, root):
            try:
                path.resolve().relative_to(root.resolve())
                return True
            except (ValueError, OSError):
                return False

        def usable(path):
            return path.is_file() and not path.name.startswith("~$") and not inside(path, skip_root)

        def month_of(path, root):
            for part in reversed(path.relative_to(root).parts[:-1]):
                found = folder_month(part)
                if found:
                    return found
            return None

        files, skipped = [], []
        master, output, source = (self.folders[k] for k in ("master", "output", "input"))
        self.db.commit()
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "dms_database.db"
            copy = sqlite3.connect(snapshot)
            try:
                self.db.backup(copy)
            finally:
                copy.close()
            files.append((snapshot, "dms_database.db"))
            for f in sorted(master.rglob("*")):
                relative = f.relative_to(master)
                if (usable(f) and relative.parts[0] != "Backups" and not (len(relative.parts) == 1 and f.name.startswith(
                        "dms_database.db"))) and (periods is None or relative.parts[0] != "Old master files"):
                    files.append((f, f"Master files/{relative.as_posix()}"))
            for f in sorted(output.rglob("*")):
                if not usable(f):
                    continue
                relative = f.relative_to(output)
                if periods is None or (len(relative.parts) > 2 and relative.parts[1] in periods):
                    files.append((f, f"Output/{relative.as_posix()}"))
            for f in sorted(source.rglob("*")):
                if not usable(f) or inside(f, master) and not inside(source, master):
                    continue
                if periods is None:
                    files.append((f, f"Statement of Account/{f.relative_to(source).as_posix()}"))
                else:
                    found = month_of(f, source)
                    if found and any(p.endswith(f"-{found[1]:02d}") and (not found[0] or p.startswith(str(found[0])))
                                     for p in periods):
                        files.append((f, f"Statement of Account/{f.relative_to(source).as_posix()}"))
            info = [f"{APP_TITLE} backup", f"Taken: {datetime.now():%d %b %Y %H:%M}",
                    "Type: " + (f"automatic six-monthly backup ({auto})" if auto else "full backup" if periods is None
                                else "selected months: " + ", ".join(plabel(p) for p in periods)),
                    "", "Contents: dms_database.db (all settings, notes and history), Master files, Output "
                    "(Word, PDF and schedules)" + (", Statement of Account." if periods is None else
                                                   " of the selected months and their statements."),
                    "", "To restore: close the application, copy dms_database.db and the Master files into the master "
                    "folder, and the Output files into the output folder (keep the folder names). Keep a copy of "
                    "what is there first."]
            try:
                with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                    for path, name in files:
                        try:
                            z.write(path, name)
                        except OSError as exc:
                            skipped.append(f"{path.name}: {exc.strerror or exc}")
                    z.writestr("BACKUP INFO.txt", "\n".join(info + (["", "Not copied (in use):"] + skipped if skipped else [])))
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
        self.log("Backup taken", f"{target.name} - {len(files) - len(skipped)} file(s)" +
                 (f", {len(skipped)} in use and skipped" if skipped else ""))
        return target

    @staticmethod
    def backups(folder):
        folder = Path(folder)
        found = [f for f in folder.glob("DMS*.zip")] if folder.is_dir() else []
        return sorted(found, key=lambda f: f.stat().st_mtime, reverse=True)

    def retire(self, note):
        """Move a note's files to Output/_Deleted so that nothing is lost by mistake."""
        bin_folder = self.folders["output"] / "_Deleted" / f"{datetime.now():%Y%m%d_%H%M%S_%f}"
        files = [Path(note[k]) for k in ("docx", "xlsx", "pdf") if note[k] and Path(note[k]).is_file()]
        if files:
            bin_folder.mkdir(parents=True)
        moved = []
        try:
            for f in files:
                f.rename(bin_folder / f.name)
                moved.append(f)
        except OSError:
            for f in moved:
                (bin_folder / f.name).rename(f)
            raise

    def items(self, period, sub, category):
        """Fingerprint of the transactions behind a note."""
        rows = self.db.execute("SELECT key, amount FROM lines WHERE period=? AND sub=? AND category=? AND excluded=0",
                               (period, sub, category))
        return hashlib.sha1(repr(sorted(tuple(r) for r in rows)).encode()).hexdigest()

    def delete_note(self, period, sub, category):
        """Move a row of the Debit Notes list to the Recycle Bin. Any files stay where they are."""
        note = self.note(period, sub, category)
        if note:
            record = {**dict(note), "value": self.note_value(note)[1]}
        else:
            found = self.db.execute("SELECT COUNT(*) n, SUM(CASE WHEN excluded=1 THEN 0 ELSE amount END) a "
                                    "FROM lines WHERE period=? AND sub=? AND category=?", (period, sub, category)).fetchone()
            if not found["n"]:
                raise ValueError("There is nothing to delete.")
            amount = round(found["a"] or 0, 3)
            record = dict(period=period, sub=sub, category=category, number="", note_date="", amount=amount,
                          status=NOT_GENERATED, docx="", xlsx="", pdf="", currency=self.get("currency"), rate=1.0,
                          hash="", value=amount)
        record.update(deleted_at=datetime.now().isoformat(" ", "seconds"), items=self.items(period, sub, category))
        with self.db:
            self.db.execute(f"INSERT INTO recycle({','.join(record)}) VALUES({','.join('?' * len(record))})",
                            list(record.values()))
            self.db.execute("DELETE FROM notes WHERE period=? AND sub=? AND category=?", (period, sub, category))
        self.log("Moved to Recycle Bin", f'{record["number"] or f"{sub} {category} {period}"} (was {record["status"]})')

    def recycled(self, rid=None):
        if rid is None:
            return self.db.execute("SELECT * FROM recycle ORDER BY id DESC").fetchall()
        row = self.db.execute("SELECT * FROM recycle WHERE id=?", (rid,)).fetchone()
        if not row:
            raise ValueError("This item is no longer in the Recycle Bin.")
        return row

    def restore_note(self, rid):
        """Bring a note back. Returns its status."""
        row = self.recycled(rid)
        key = (row["period"], row["sub"], row["category"])
        if row["sub"].lower() in self.hidden():
            self.restore_subsidiary(row["sub"])
        if row["status"] == NOT_GENERATED:  # there is no note to bring back, only the list row
            with self.db:
                self.db.execute("DELETE FROM recycle WHERE id=?", (rid,))
            self.log("Restored", f"{key[1]} {key[2]} {key[0]}")
            return NOT_GENERATED
        if self.note(*key):
            raise ValueError(f"A newer note exists for {plabel(key[0])}. Delete that one first.")
        record = {k: row[k] for k in row.keys() if k not in ("id", "deleted_at", "value", "items")}
        if self.items(*key) != row["items"]:
            record["status"] = "Outdated"  # the transactions changed while it was in the bin
        with self.db:
            self.db.execute(f"INSERT INTO notes({','.join(record)}) VALUES({','.join('?' * len(record))})",
                            list(record.values()))
            self.db.execute("DELETE FROM recycle WHERE id=?", (rid,))
        self.log("Restored", f'{row["number"]} ({record["status"]})')
        return record["status"]

    def purge_note(self, rid):
        """Delete a note in the Recycle Bin for good: its files and its database record."""
        row = self.recycled(rid)
        files = [Path(row[k]) for k in ("docx", "xlsx", "pdf") if row[k]]
        if row["docx"]:
            word = Path(row["docx"])
            if word.exists() and is_open(word):
                raise ValueError("The Word file is open. Close it first.")
            stem = word.stem
            if word.parent.is_dir():  # backup copies made when the wording was edited or replaced
                files += [f for f in word.parent.iterdir()
                          if f.name.startswith((f"{stem} (edited backup ", f"{stem} (replaced "))]
            files.append(word.with_suffix(".pdf"))
        for f in files:
            f.unlink(missing_ok=True)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO removed VALUES(?,?,?,?)",
                            (row["period"], row["sub"], row["category"], row["items"]))
            self.db.execute("DELETE FROM recycle WHERE id=?", (rid,))
            self.db.execute("DELETE FROM settlement WHERE period=? AND sub=? AND category=? AND NOT EXISTS "
                            "(SELECT 1 FROM notes n WHERE n.period=settlement.period AND n.sub=settlement.sub "
                            "AND n.category=settlement.category)", (row["period"], row["sub"], row["category"]))
            if row["number"]:
                self.db.execute("DELETE FROM mails WHERE period=? AND sub=? AND number=?",
                                (row["period"], row["sub"], row["number"]))
        self.log("Permanently deleted", row["number"] or f'{row["sub"]} {row["category"]} {row["period"]}')

    def write_schedule(self, path, sub, category, period, lines, currency, rate, amounts):
        wb = openpyxl.Workbook()
        cur, name = self.get("currency"), self.billed(sub)
        convert = currency != cur
        first, last = pdays(period)
        start = min(date.fromisoformat(x["date"]) for x in lines)
        span = f"Period : {first.day} - {last.day} {plabel(period)}"
        if start < first:
            span = f"Period : {start:%d %b %Y} - {last:%d %b %Y} (includes earlier items)"
        arial = lambda size=9, **kw: Font(name="Arial", size=size, **kw)
        heads = [f"Amount {cur}"] + ([f"Amount {currency}"] if convert else [])
        formats = [self.numfmt()] + ([self.numfmt(currency)] if convert else [])
        letters = ["D", "E"][:len(heads)]

        def heading(ws, rows):
            ws["C2"] = name
            ws["C2"].font, ws["C2"].alignment = arial(12, bold=True, color="0000FF"), Alignment(horizontal="center")
            for ref, text, color in rows:
                ws[ref] = text
                ws[ref].font = arial(10, bold=True, color=color)
            ws.page_setup.paperSize, ws.sheet_properties.pageSetUpPr.fitToPage = ws.PAPERSIZE_A4, True
            ws.page_setup.fitToHeight = 0
            ws.oddFooter.left.text = f"{ws.title} - {self.get('letterhead')}".replace("&", "&&")

        end = 7 + len(lines)
        s = wb.active
        s.title = "Summary"
        notes = [("A4", "Summary", "FF0000"), ("A5", span, "808080")]
        if convert:
            notes.append(("A11", f"Exchange rate: 1 {cur} = {rate:g} {currency}", "808080"))
        heading(s, notes)
        for col, width in zip("ABCDE", (8, 12, 53, 20, 20)):
            s.column_dimensions[col].width = width
        for col, text in enumerate(["S No.", "Type", "", *heads], 1):
            style_head(s.cell(7, col, text))
        for col, value in enumerate([1, category, None, *[f"='{category}'!{c}{end}" for c in letters]], 1):
            c = s.cell(8, col, value)
            c.font, c.border = arial(), BOX
        for col, value in enumerate(["TOTAL", None, None, *[f"=SUM({c}8:{c}8)" for c in letters]], 1):
            style_head(s.cell(9, col, value))
        for i, fmt in enumerate(formats):
            s.cell(8, 4 + i).number_format = s.cell(9, 4 + i).number_format = fmt
        for r in (7, 8):
            s.merge_cells(f"B{r}:C{r}")
        s.merge_cells("A9:C9")

        d = wb.create_sheet(category)
        heading(d, [("A3", f"Expense type : {category}", "808080"), ("A4", span, "808080")])
        for col, width in zip("ABCDE", (7, 12, 80, 20, 20)):
            d.column_dimensions[col].width = width
        for col, text in enumerate(["S No.", "Date", "Description", *heads], 1):
            style_head(d.cell(6, col, text))
        for n, (x, converted) in enumerate(zip(lines, amounts), 1):
            values = [n, date.fromisoformat(x["date"]), bill_description(x["descr"]),
                      x["amount"]] + ([converted] if convert else [])
            for col, value in enumerate(values, 1):
                c = put_cell(d, 6 + n, col, value)
                c.font, c.border = Font(name="Times New Roman", size=9 if col < 4 else 10), BOX
                c.alignment = Alignment(vertical="top", wrap_text=col == 3)
            d.cell(6 + n, 2).number_format = "dd-mmm-yy"
            for i, fmt in enumerate(formats):
                d.cell(6 + n, 4 + i).number_format = fmt
        for col, value in enumerate(["", "", "TOTAL", *[f"=SUM({c}7:{c}{end - 1})" for c in letters]], 1):
            style_head(d.cell(end, col, value))
        for i, fmt in enumerate(formats):
            d.cell(end, 4 + i).number_format = fmt
        d.print_title_rows = "6:6"
        wb.save(path)

    def template_for(self, sub, category):
        """The saved Word format for this subsidiary and type, or None to use the built-in layout."""
        chosen = load_ui().get("template_folder", "")
        if not chosen:
            return None
        folder = Path(chosen)
        if not folder.is_dir():
            raise ValueError(f"The debit note format folder was not found:\n{chosen}\nChoose it again in Settings.")
        files = [p for p in sorted(folder.iterdir()) if p.is_file() and p.suffix.lower() in TEMPLATE_TYPES
                 and not p.name.startswith(("~$", "."))]
        if not files:
            raise ValueError(f"There is no Word file in the debit note format folder:\n{chosen}")
        words = lambda name: f" {' '.join(re.split(r'[^a-z0-9]+', name.lower()))} "
        names = {words(r[0]) for r in self.db.execute("SELECT name FROM subsidiaries")} | {words(sub)}
        own = [p for p in files if words(sub) in words(p.stem)]
        general = [p for p in files if not any(n in words(p.stem) for n in names)]
        for group in (own, general):
            typed = [p for p in group if ("payroll" in words(p.stem)) == (category == "Payroll")]
            pool = typed or [p for p in group if "payroll" not in words(p.stem)]
            if len(pool) > 1:
                preferred = [p for p in pool if "default" in words(p.stem)] \
                    or [p for p in pool if "template" in words(p.stem) or "format" in words(p.stem)]
                if len(preferred) != 1:
                    raise ValueError(f"Several formats could apply to {sub}: {', '.join(p.name for p in pool[:4])}."
                                     "\nAdd 'Default' to the name of the one to use.")
                pool = preferred
            if pool:
                return pool[0]
        raise ValueError(f"No format in the format folder applies to {sub} ({category}). Add a general one, "
                         "for example 'Debit Note Default.docx'.")

    def write_note(self, path, sub, category, period, number, note_date, total, cur, lines):
        billing, billed = self.get("billing_party"), self.billed(sub)
        start = min(x["date"] for x in lines)[:7]
        covered = plabel(period) if start >= period else f"{plabel(start)} - {plabel(period)}"
        wording = self.get("desc_payroll" if category == "Payroll" else "desc_others")
        values = dict(serial=number, date=f"{note_date:%d/%m/%Y}", billing=billing, subsidiary=billed, period=covered,
                      description=wording.replace("{billing}", billing).replace("{subsidiary}", sub)
                      .replace("{period}", covered), currency=cur, amount=self.money(total, cur),
                      bank=self.get("bank_name"), swift=self.get("swift"), account=self.account(cur))
        build_note(path, values, self.template_for(sub, category), self.get("letterhead"))

    def note(self, period, sub, category):
        return self.db.execute("SELECT * FROM notes WHERE period=? AND sub=? AND category=?",
                               (period, sub, category)).fetchone()

    def set_note(self, period, sub, category, **values):
        with self.db:
            self.db.execute(f"UPDATE notes SET {','.join(k + '=?' for k in values)} "
                            "WHERE period=? AND sub=? AND category=?", (*values.values(), period, sub, category))

    def word_warning(self, note):
        """Message if the (edited) Word file no longer shows the recorded total."""
        if note and note["docx"] and Path(note["docx"]).is_file():
            currency, value = self.note_value(note)
            if self.money(value, currency) not in word_text(note["docx"]):
                return f'{note["sub"]} ({note["category"]}): Word file no longer shows {currency} {self.money(value, currency)}'
        return ""

    def make_pdf(self, note):
        if not note["docx"] or not Path(note["docx"]).is_file():
            raise ValueError("The Word file is missing. Generate the note again.")
        word = Path(note["docx"])
        if is_open(word):
            raise ValueError("The Word file is open. Save and close it, then try again.")
        pdf = word.with_suffix(".pdf")
        return pdf, to_pdf(word, pdf)

    def approve(self, period, sub, category):
        note = self.note(period, sub, category)
        if not note or note["status"] != "Draft":
            raise ValueError("Only a Draft note can be approved (generate it first).")
        pdf, engine = self.make_pdf(note)
        self.set_note(period, sub, category, status="Approved", pdf=str(pdf))
        self.log("Approved", f'{note["number"]} (PDF by {engine})')
        return engine

    def rebuild_pdf(self, period, sub, category):
        """Remake the PDF of an approved note after its Word wording was changed."""
        note = self.note(period, sub, category)
        if not note or note["status"] not in LOCKED:
            raise ValueError("Only approved notes have a PDF. Use Approve for drafts.")
        pdf, engine = self.make_pdf(note)
        self.set_note(period, sub, category, pdf=str(pdf))
        self.log("PDF rebuilt", f'{note["number"]} (PDF by {engine})')
        return engine

    def replace_word(self, period, sub, category, source):
        """Use a Word file prepared by the accountant for this note."""
        note = self.note(period, sub, category)
        if not note:
            raise ValueError("Generate the note first.")
        target, source = Path(note["docx"]), Path(source)
        docx.Document(source)  # fails early if it is not a real .docx
        if is_open(target):
            raise ValueError("The Word file is open. Close it first.")
        if source.resolve() != target.resolve():
            if target.exists():
                shutil.copy2(target, target.with_name(f"{target.stem} (replaced {datetime.now():%Y%m%d_%H%M%S}).docx"))
            shutil.copyfile(source, target)
        self.log("Word file replaced", note["number"])

    def reopen(self, period, sub, category):
        note = self.note(period, sub, category)
        if not note or note["status"] not in LOCKED:
            raise ValueError("Only an approved note can be reopened.")
        if note["pdf"] and Path(note["pdf"]).exists():
            Path(note["pdf"]).unlink()
        self.set_note(period, sub, category, status="Draft", pdf="")
        self.reset_settlement(period, sub, category)
        self.log("Reopened", note["number"])

    def mark(self, period, sub, category, status):
        note = self.note(period, sub, category)
        if not note or note["status"] not in LOCKED:
            raise ValueError("Approve the note first.")
        self.set_note(period, sub, category, status=status)
        self.log(f"Marked {status}", note["number"])


BOX = Border(*[Side(style="thin")] * 4)


def style_head(cell):
    cell.font = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    cell.fill, cell.border = PatternFill("solid", fgColor="008080"), BOX
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def put_cell(ws, row, col, value):
    c = ws.cell(row, col, value)
    if isinstance(value, str) and value.startswith("="):
        c.data_type = "s"  # statement text must never run as a formula
    return c


def find_office():
    office = shutil.which("soffice") or shutil.which("libreoffice")
    for p in (r"C:\Program Files\LibreOffice\program\soffice.exe", "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        office = office or (p if Path(p).exists() else None)
    return office


def to_pdf(source, target):
    """Convert Word to PDF with the best engine available. Returns the engine name."""
    if target.exists():
        target.unlink()
    if sys.platform == "win32":
        word = None
        try:  # a private Word instance, so documents the user has open are never touched
            import win32com.client
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible, word.DisplayAlerts = False, 0
            doc = word.Documents.Open(str(source.resolve()), ReadOnly=True, AddToRecentFiles=False)
            doc.ExportAsFixedFormat(str(target.resolve()), 17)
            doc.Close(False)
        except Exception:
            traceback.print_exc()
        finally:
            if word is not None:
                word.Quit()
        if target.exists():
            return "Microsoft Word"
    if sys.platform == "darwin":
        try:
            from docx2pdf import convert
            convert(str(source), str(target))
            if target.exists():
                return "Microsoft Word"
        except BaseException:
            pass
    office = find_office()
    if office:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run([office, f"-env:UserInstallation={(Path(tmp) / 'profile').as_uri()}", "--headless",
                                "--convert-to", "pdf", "--outdir", tmp, str(source)],
                               check=True, capture_output=True, timeout=120)
                shutil.copyfile(Path(tmp) / (source.stem + ".pdf"), target)
                return "LibreOffice"
        except (OSError, subprocess.SubprocessError):
            pass
    d = docx.Document(source)
    pictures = [d.element.body] + [part._element for s_ in d.sections for part in (s_.header, s_.footer)
                                   if not part.is_linked_to_previous]
    if any(True for part in pictures for tag in ("w:drawing", "w:pict") for _ in part.iter(qn(tag))):
        raise ValueError("This note has a letterhead picture. Microsoft Word or LibreOffice is needed to make its PDF.")
    esc = lambda p: html.escape(p.text) or "&nbsp;"
    parts = [f"<h2>{esc(p)}</h2>" for p in d.sections[0].header.paragraphs if p.text.strip()]
    for child in d.element.body.iterchildren():
        if child.tag.endswith("}p"):
            p = docx.text.paragraph.Paragraph(child, d)
            side = {WD_ALIGN_PARAGRAPH.CENTER: "center", WD_ALIGN_PARAGRAPH.RIGHT: "right"}
            align = child.pPr.find(docx.oxml.ns.qn("w:jc")) if child.pPr is not None else None
            value = align.get(docx.oxml.ns.qn("w:val")) if align is not None else "left"
            parts.append(f'<p align="{value if value in side.values() else "left"}">{esc(p)}</p>')
        elif child.tag.endswith("}tbl"):
            t = docx.table.Table(child, d)
            border = 1 if t.style is not None and t.style.name == "Table Grid" else 0
            rows = "".join("<tr>" + "".join(f"<td>{'<br>'.join(esc(p) for p in c.paragraphs)}</td>" for c in r.cells)
                           + "</tr>" for r in t.rows)
            parts.append(f'<table width="100%" border="{border}" cellspacing="0" cellpadding="5">{rows}</table>')
    parts += [f"<p>{esc(p)}</p>" for p in d.sections[0].footer.paragraphs if p.text.strip()]
    writer = QPdfWriter(str(target))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    text = QTextDocument()
    text.setHtml("".join(parts))
    text.print_(writer)
    return "built-in renderer"


# ------------------------------------------------------------------ user interface
# ------------------------------------------------------------------ email
def addresses(text):
    """Split 'a@x.com; b@y.com' and reject anything that is not an email address."""
    found = [a.strip().strip("<>") for a in re.split(r"[;,\n]+", text or "") if a.strip()]
    for a in found:
        if not EMAIL.fullmatch(a):
            raise ValueError(f"Not a valid email address: {a}")
    return list(dict.fromkeys(found))


def mail_config_path():
    return CONFIG.with_name(".dms_mail.json")  # per user and per computer, never in the shared folders


def load_mail_config():
    try:
        return json.loads(mail_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_mail_config(cfg):
    mail_config_path().write_text(json.dumps(cfg, indent=1), encoding="utf-8")


def protect(password):
    """Encrypt for the signed-in Windows user. Elsewhere nothing is stored and the password is asked for."""
    if not password or sys.platform != "win32":
        return ""
    import win32crypt
    return base64.b64encode(win32crypt.CryptProtectData(password.encode(), "DMS", None, None, None, 0)).decode()


def unprotect(stored):
    if not stored or sys.platform != "win32":
        return ""
    import win32crypt
    try:
        return win32crypt.CryptUnprotectData(base64.b64decode(stored), None, None, None, 0)[1].decode()
    except Exception:  # copied from another user or computer
        return ""


class SmtpSender:
    def __init__(self, cfg, password):
        self.cfg, self.password, self.server = cfg, password, None

    def __enter__(self):
        cfg = self.cfg
        if cfg.get("method") == GMAIL:
            cfg = self.cfg = {**cfg, "server": "smtp.gmail.com", "port": 587, "security": "STARTTLS"}
            self.password = "".join(self.password.split())  # Google shows app passwords in groups of four
        host, port, security = cfg.get("server", ""), int(cfg.get("port") or 0), cfg.get("security", SECURITY[0])
        if not host or not port:
            raise ValueError("Enter the mail server and port in Email account.")
        if security == SECURITY[2] and self.password:
            raise ValueError("A password is never sent without encryption. Choose STARTTLS or SSL/TLS.")
        try:
            if security == "SSL/TLS":
                self.server = smtplib.SMTP_SSL(host, port, timeout=30, context=ssl.create_default_context())
            else:
                self.server = smtplib.SMTP(host, port, timeout=30)
                if security == "STARTTLS":
                    self.server.starttls(context=ssl.create_default_context())
            if self.password:
                self.server.login(cfg.get("user") or cfg.get("address"), self.password)
        except smtplib.SMTPAuthenticationError as exc:
            self.__exit__()
            if cfg.get("method") == GMAIL:
                raise ValueError("Gmail refused the sign-in. Use a 16-letter app password, not your normal Gmail "
                                 "password (see 'How to get an app password' in Email account).")
            raise ValueError("The mail server refused the sign-in. Check the password. Many company and Microsoft 365 "
                             "accounts block password sign-in: use 'Outlook on this computer' or ask IT for an app "
                             f"password.\n\nServer said: {exc.smtp_code} {exc.smtp_error.decode(errors='replace')[:200]}")
        except (OSError, smtplib.SMTPException) as exc:
            self.__exit__()
            raise ValueError(f"Cannot connect to {host}:{port} ({security}).\n{exc}")
        return self

    def send(self, mail, draft=False):
        cfg = self.cfg
        message = EmailMessage()
        message["From"] = formataddr((cfg.get("name", ""), cfg["address"]))
        message["To"] = ", ".join(mail["to"])
        if mail["cc"]:
            message["Cc"] = ", ".join(mail["cc"])
        message["Subject"] = mail["subject"]
        message.set_content(mail["body"])
        for f in map(Path, mail["files"]):
            main, _, sub = (mimetypes.guess_type(f.name)[0] or "application/octet-stream").partition("/")
            message.add_attachment(f.read_bytes(), maintype=main, subtype=sub, filename=f.name)
        everyone = mail["to"] + mail["cc"] + ([cfg["address"]] if cfg.get("bcc_me") else [])
        refused = self.server.send_message(message, to_addrs=list(dict.fromkeys(everyone)))
        return f"the server refused {', '.join(refused)}" if refused else ""

    def __exit__(self, *_):
        if self.server:
            try:
                self.server.quit()
            except (OSError, smtplib.SMTPException):
                pass
            self.server = None


def outlook_application():
    if sys.platform != "win32":
        raise ValueError("Sending through Outlook works on Windows only. Choose 'Mail server (SMTP)'.")
    try:
        import win32com.client
        return win32com.client.Dispatch("Outlook.Application")
    except Exception as exc:
        raise ValueError("Outlook could not be opened. This needs the classic Outlook desktop program (the 'new "
                         f"Outlook' cannot be used by other programs), or choose 'Mail server (SMTP)'.\n\n{exc}")


def outlook_accounts():
    return [a.SmtpAddress for a in outlook_application().Session.Accounts]


class OutlookSender:
    def __init__(self, cfg):
        self.cfg = cfg

    def __enter__(self):
        self.app = outlook_application()
        wanted = self.cfg.get("address", "").lower()
        self.account = next((a for a in self.app.Session.Accounts if str(a.SmtpAddress).lower() == wanted), None)
        if self.account is None:
            raise ValueError(f"{wanted} is not signed in to Outlook on this computer. Choose it again in Email account.")
        return self

    def send(self, mail, draft=False):
        item = self.app.CreateItem(0)
        item._oleobj_.Invoke(64209, 0, 8, 0, self.account)  # SendUsingAccount
        item.To, item.CC = "; ".join(mail["to"]), "; ".join(mail["cc"])
        item.Subject, item.Body = mail["subject"], mail["body"]
        if self.cfg.get("bcc_me"):
            item.BCC = self.cfg["address"]
        for f in mail["files"]:
            item.Attachments.Add(str(Path(f).resolve()))
        item.Save() if draft else item.Send()
        return ""

    def __exit__(self, *_):
        pass


def _theme(window, card, text, muted, border, accent, on_accent, nav, nav_text, head, field, chart2, danger="#c0392b"):
    return dict(window=window, card=card, text=text, muted=muted, border=border, accent=accent, on_accent=on_accent,
                nav=nav, nav_text=nav_text, head=head, field=field, chart1=accent, chart2=chart2, danger=danger)


THEMES = {
    #                 window     card       text       muted      border     accent     on accent  menu       menu text  header     field      chart 2
    "Light": _theme("#f4f6fa", "#ffffff", "#1d2939", "#667085", "#dde3ec", "#0e8a8a", "#ffffff", "#101c34", "#cbd5e1", "#e8edf5", "#ffffff", "#1e3a6e"),
    "Dark": _theme("#12151c", "#1b202a", "#e6e9ef", "#98a2b3", "#313949", "#3fbfb0", "#0b1014", "#0b0e13", "#b8c0cc", "#252c39", "#151a22", "#7aa2f7", "#e5675a"),
    "Golden": _theme("#fbf6e9", "#fffdf7", "#3b2f14", "#7d6a3d", "#ead9a8", "#a8780c", "#ffffff", "#3b2c08", "#f3e3b0", "#f5e8c0", "#ffffff", "#6b4a12"),
    "Blue": _theme("#eef5fd", "#ffffff", "#10294a", "#56709a", "#cfe0f5", "#1d6fd1", "#ffffff", "#0b3a75", "#d4e6ff", "#dcebfc", "#ffffff", "#0b3a75"),
    "Solar": _theme("#fdf6e3", "#fffbf0", "#073642", "#657b83", "#e7ddbc", "#cb4b16", "#ffffff", "#073642", "#eee8d5", "#eee8d5", "#fffdf6", "#268bd2"),
    "Professional": _theme("#f2f3f5", "#ffffff", "#1f2933", "#616e7c", "#d5d9e0", "#334e68", "#ffffff", "#1f2933", "#d9e2ec", "#e4e7eb", "#ffffff", "#829ab1"),
    "Forest": _theme("#f1f6f1", "#ffffff", "#1c3124", "#5c7264", "#d3e3d6", "#2f7d4f", "#ffffff", "#14301f", "#cfe6d6", "#e2efe4", "#ffffff", "#8a6d3b"),
}

STYLE = """
QWidget{font-family:'Segoe UI',Arial;font-size:10pt;color:%(text)s}
QMainWindow,QDialog,QStackedWidget,QScrollArea,QScrollArea>QWidget>QWidget{background:%(window)s}
QListWidget#nav{background:%(nav)s;border:0;padding-top:12px;outline:0}
QListWidget#nav::item{color:%(nav_text)s;padding:12px 16px;margin:2px 8px;border-radius:8px}
QListWidget#nav::item:hover{background:rgba(255,255,255,30)}
QListWidget#nav::item:selected{background:%(accent)s;color:%(on_accent)s}
QGroupBox{background:%(card)s;border:1px solid %(border)s;border-radius:10px;margin-top:11px;padding:12px 8px 8px 8px;font-weight:600}
QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 6px;color:%(accent)s}
QGroupBox QLabel,QGroupBox QCheckBox{background:transparent;font-weight:400}
QPushButton{background:%(card)s;color:%(accent)s;border:1px solid %(accent)s;border-radius:6px;padding:6px 13px;font-weight:600}
QPushButton:hover{background:%(head)s}
QPushButton[kind="primary"]{background:%(accent)s;color:%(on_accent)s}
QPushButton[kind="danger"]{color:%(danger)s;border-color:%(danger)s}
QTableWidget{background:%(field)s;alternate-background-color:%(card)s;border:1px solid %(border)s;border-radius:8px;gridline-color:%(border)s;selection-background-color:%(accent)s;selection-color:%(on_accent)s}
QHeaderView::section{background:%(head)s;color:%(text)s;border:0;padding:7px;font-weight:600}
QLineEdit,QPlainTextEdit{background:%(field)s;border:1px solid %(border)s;border-radius:5px;padding:5px;selection-background-color:%(accent)s;selection-color:%(on_accent)s}
QFrame#card{background:%(card)s;border:1px solid %(border)s;border-left:4px solid %(accent)s;border-radius:10px}
QFrame#card QLabel{background:transparent;color:%(muted)s}
QFrame#card QLabel#value{font-size:13pt;font-weight:700;color:%(accent)s}
QLabel#user{padding:2px 6px}
QLabel#title{font-size:17pt;font-weight:700}
QLabel#brand{background:%(accent)s;color:%(on_accent)s;font-size:15pt;font-weight:700;padding:5px}
QTableWidget QComboBox{border:0;border-radius:0;padding:1px 6px}
QLabel#strong{font-weight:700}
QLabel#banner{background:#fff4d6;color:#4a3800;border:1px solid #e8c66a;border-radius:8px;padding:14px}
QScrollArea{border:0}
QTableWidget::indicator,QCheckBox::indicator{width:14px;height:14px;border:1px solid %(muted)s;border-radius:3px;background:%(field)s}
QTableWidget::indicator:checked,QCheckBox::indicator:checked{border-color:%(accent)s;background:%(accent)s;image:url("%(tick)s")}
"""


def ui_config_path():
    return CONFIG.with_name(".dms_ui.json")  # each user keeps their own theme


def load_ui():
    try:
        data = json.loads(ui_config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_ui(**values):
    ui_config_path().write_text(json.dumps({**load_ui(), **values}), encoding="utf-8")


def load_theme():
    name = load_ui().get("theme")
    return name if name in THEMES else "Light"


def tick_image(colour):
    """A check mark in the given colour, so ticked boxes are clear in every theme."""
    path = Path(tempfile.gettempdir()) / f"dms_tick_{colour.lstrip('#')}.png"
    if not path.is_file():
        image = QPixmap(14, 14)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(colour), 2.2))
        painter.drawPolyline(QPoint(3, 7), QPoint(6, 10), QPoint(11, 4))
        painter.end()
        image.save(str(path))
    return path.as_posix()


def apply_theme(app, name):
    t = THEMES[name]
    palette = QPalette()
    for role, key in (("Window", "window"), ("WindowText", "text"), ("Base", "field"), ("AlternateBase", "card"),
                      ("Text", "text"), ("Button", "card"), ("ButtonText", "text"), ("Highlight", "accent"),
                      ("HighlightedText", "on_accent"), ("ToolTipBase", "card"), ("ToolTipText", "text"),
                      ("PlaceholderText", "muted")):
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(t[key]))
    app.setPalette(palette)
    app.setStyleSheet(STYLE % {**t, "tick": tick_image(t["on_accent"])})


def paint(item, colour):
    """Status cells keep a light background, so their text stays dark in every theme."""
    item.setBackground(QColor(colour))
    item.setForeground(QColor("#1d2939"))


def section(title, *items):
    """A titled card that separates one part of a page from the next."""
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    for item in items:
        if isinstance(item, list):
            row = FlowLayout()
            for x in item:
                row.addWidget(x)
            layout.addLayout(row)
        else:
            grows = isinstance(item, (QTableWidget, QSplitter))
            layout.addWidget(item, 1 if grows else 0)
            if grows:
                box.setProperty("grow", True)
    return box


SETTLE_COLOURS = {"Settled": "#8fd9a8", "Partially settled": "#ffd0b0", "Pending": "#fde9a9", "Confirmed": "#8fd9a8",
                  "Disputed": "#ffc4c4", "Awaiting confirmation": "#fde9a9"}
PRIMARY = ("Full backup", "Back up selected months", "Send reminder", "Update Master File", "Generate Word + Schedule", "Approve + create PDF", "Send selected",
           "Save settings", "Save changes", "Restore", "Add subsidiary", "Export month summary to Excel")
DANGER = ("Delete", "Delete permanently", "Remove", "Clear log")
COLOURS = {"Completed": "#8fd9a8", "Sent - awaiting": "#c7dcff", "Ready to email": "#b7ebc6",
           "Awaiting approval": "#fde9a9", "Generate": "#ffd0b0", "Update master": "#ffd0b0", "Not emailed": "#fde9a9", "1 of": "#fde9a9", "2 of": "#fde9a9",
           "Awaiting statement": "#ffc4c4", "Missing": "#ffc4c4", "Received": "#b7ebc6", "Emailed": "#c7dcff",
           "Updated": "#b7ebc6", "Approved": "#b7ebc6", "Sent": "#c7dcff", "Paid": "#8fd9a8", "Draft": "#fde9a9",
           "Outdated": "#ffd0b0", "Changed": "#ffd0b0", "Locked": "#ffd0b0", "Error": "#ffc4c4", "Pending": "#eef1f6"}


def button(text, slot):
    b = QPushButton(text)
    b.setProperty("kind", "primary" if text in PRIMARY else "danger" if text in DANGER else "plain")
    b.clicked.connect(lambda _=False: slot())
    return b


def make_table(headers, stretch=1):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return t


def set_row(t, r, values, check=None, status_col=None):
    for c, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        item.setToolTip(str(value))
        if c == 0 and check is not None:
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if check else Qt.CheckState.Unchecked)
        if c == status_col:
            colour = next((v for k, v in COLOURS.items() if str(value).startswith(k)), None)
            if colour:
                paint(item, colour)
        t.setItem(r, c, item)


class FlowLayout(QLayout):
    """Lays widgets left to right and wraps them, so buttons stay visible on small screens."""
    def __init__(self):
        super().__init__()
        self.items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        return size

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect, True)

    def arrange(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        for item in self.items:
            hint = item.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x, line = x + hint.width() + self.spacing(), max(line, hint.height())
        return y + line - rect.y()


def labelled(text, widget):
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 8, 0)
    row.addWidget(QLabel(text))
    row.addWidget(widget)
    return box


def targets(t):
    """Rows an action applies to: the ticked rows, or else the highlighted ones."""
    return checked(t) or sorted(i.row() for i in t.selectionModel().selectedRows() if not t.isRowHidden(i.row()))


def checked(t):
    return [r for r in range(t.rowCount()) if t.item(r, 0).checkState() == Qt.CheckState.Checked]


def toggle_all(t):
    state = Qt.CheckState.Unchecked if len(checked(t)) == t.rowCount() else Qt.CheckState.Checked
    for r in range(t.rowCount()):
        t.item(r, 0).setCheckState(state)


def open_path_url(url):
    QDesktopServices.openUrl(QUrl(url))


def open_path(path):
    if path and Path(path).exists():
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class ChoiceBox(QComboBox):
    """A drop-down inside a table: scrolling the page with the mouse wheel must not change it."""
    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        event.ignore()


class CurrencyBox(QComboBox):
    """Currency selector with the text()/setText() interface of the other settings fields."""
    def __init__(self):
        super().__init__()
        self.addItems(CURRENCIES)

    def text(self):
        return self.currentText()

    def setText(self, value):
        if self.findText(value) < 0:
            self.addItem(value)
        self.setCurrentText(value)


class TrendChart(QWidget):
    def __init__(self):
        super().__init__()
        self.data = []
        self.setMinimumHeight(210)

    def paintEvent(self, _):
        p = QPainter(self)
        theme = THEMES[load_theme()]
        p.fillRect(self.rect(), QColor(theme["card"]))
        p.setPen(QColor(theme["text"]))
        title = "12-month billing trend"
        p.drawText(12, 20, title)
        x = 12 + p.fontMetrics().horizontalAdvance(title) + 28
        for name, colour in (("Payroll", theme["chart2"]), ("Other expenses", theme["chart1"])):
            p.fillRect(x, 9, 13, 13, QColor(colour))
            p.drawText(x + 19, 20, name)
            x += 19 + p.fontMetrics().horizontalAdvance(name) + 22
        if not self.data:
            return
        top = max(max(a + b for _, a, b in self.data), 1)
        slot, base = self.width() / len(self.data), self.height() - 25
        for i, (label, payroll, others) in enumerate(self.data):
            x, w = int(i * slot + slot * 0.2), int(slot * 0.6)
            h1, h2 = int(others / top * (base - 55)), int(payroll / top * (base - 55))
            p.fillRect(x, base - h1, w, h1, QColor(theme["chart1"]))
            p.fillRect(x, base - h1 - h2, w, h2, QColor(theme["chart2"]))
            if payroll + others:
                p.drawText(x - 20, base - h1 - h2 - 18, w + 40, 16, Qt.AlignmentFlag.AlignCenter,
                           f"{payroll + others:,.0f}")
            p.drawText(x - 10, base + 4, w + 20, 18, Qt.AlignmentFlag.AlignCenter, label)


class ReviewDialog(QDialog):
    def __init__(self, parent, core, sub, period, lines):
        super().__init__(parent)
        # old rounding entries and reversal pairs go to the bottom of the list
        lines = sorted(lines, key=lambda x: x["earlier"] and x["auto"] in ("Rounding", "Reversal pair"))
        self.core, self.lines, self.period = core, lines, period
        self.setWindowTitle(f"Review transactions - {sub} - {plabel(period)}")
        self.resize(1150, 620)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Ticked lines go into the master file and debit note. You can change the type. "
                             "Lines from earlier months are those not yet on any debit note."))
        self.table = make_table(["Date", "Reference", "Description", "Amount", "Type", "Note"], 2)
        self.table.setRowCount(len(lines))
        for r, x in enumerate(lines):
            remark = x["auto"] or ("Earlier month" if x["earlier"] else "")
            set_row(self.table, r, [x["date"].strftime("%d-%b-%y"), x["ref"], x["desc"], core.money(x["amount"]),
                                    "", remark], check=x["include"])
            combo = QComboBox()
            combo.addItems(CATS)
            combo.setCurrentText(x["category"])
            self.table.setCellWidget(r, 4, combo)
            if x["auto"].startswith("Late"):
                item = self.table.item(r, 0)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                combo.setEnabled(False)
        box.addWidget(self.table)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def save(self):
        db = self.core.db
        with db:
            for r, x in enumerate(self.lines):
                include = self.table.item(r, 0).checkState() == Qt.CheckState.Checked
                category = self.table.cellWidget(r, 4).currentText()
                if include == x["include"] and category == x["category"]:
                    continue
                old = db.execute("SELECT include FROM overrides WHERE key=?", (x["key"],)).fetchone()
                choice = old[0] if old else None
                if include != x["include"]:
                    if x["earlier"] and not include:  # "not on this month's note", not "never bill"
                        db.execute("INSERT OR IGNORE INTO skipped VALUES(?,?)", (self.period, x["key"]))
                    else:
                        db.execute("DELETE FROM skipped WHERE period IN (?, '*') AND key=?", (self.period, x["key"]))
                        choice = int(include)
                db.execute("INSERT OR REPLACE INTO overrides VALUES(?,?,?)", (x["key"], choice, category))
        self.accept()


class LoginDialog(QDialog):
    """Sign in, or create the first administrator when nobody has an account yet."""
    def __init__(self, parent, core, can_cancel=True):
        super().__init__(parent)
        self.core, self.result_user, self.failures = core, None, 0
        self.first = not core.has_users()
        self.setWindowTitle(APP_TITLE)
        layout = QVBoxLayout(self)
        brand = QLabel(BRAND)
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(brand)
        intro = QLabel("Create the administrator account. Only an administrator can add other users."
                       if self.first else "Sign in to continue.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.name, self.password, self.again = QLineEdit(), QLineEdit(), QLineEdit()
        for edit in (self.password, self.again):
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        form = QFormLayout()
        form.addRow("User name", self.name)
        form.addRow("Password", self.password)
        if self.first:
            form.addRow("Repeat password", self.again)
        layout.addLayout(form)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        if not self.first:
            hint = QLabel("Forgot your password? Ask an administrator to reset it.")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch()
        self.ok = button("Create account" if self.first else "Sign in", self.submit)
        self.ok.setDefault(True)
        row.addWidget(self.ok)
        row.addWidget(button("Cancel" if can_cancel else "Exit", self.reject))
        layout.addLayout(row)
        self.setMinimumWidth(420)
        self.name.setText(load_ui().get("last_user", "") if not self.first else "")
        (self.password if self.name.text() else self.name).setFocus()

    def submit(self):
        name, password = self.name.text(), self.password.text()
        if self.first:
            if password != self.again.text():
                return self.message.setText("The two passwords are not the same.")
            try:
                self.core.add_user(name, password, ROLES[0])
            except ValueError as exc:
                return self.message.setText(str(exc))
        found = self.core.check_login(name, password)
        if not found:
            self.failures += 1
            self.password.clear()
            self.message.setText("The user name or password is not right.")
            if self.failures >= 5:  # slow down guessing
                self.ok.setEnabled(False)
                self.message.setText("Too many attempts. Wait 10 seconds.")
                QTimer.singleShot(10000, lambda: self.ok.setEnabled(True))
            return
        self.result_user = found
        self.accept()


class UserDialog(QDialog):
    """Name, password and role of a new user, or a new password for an existing one."""
    def __init__(self, parent, title, name="", role=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.name.setReadOnly(bool(name))
        self.password, self.again = QLineEdit(), QLineEdit()
        for edit in (self.password, self.again):
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.role = QComboBox()
        self.role.addItems(ROLES)
        self.role.setCurrentIndex(1)
        form.addRow("User name", self.name)
        form.addRow("Password (6 or more characters)", self.password)
        form.addRow("Repeat password", self.again)
        if role:
            form.addRow("Role", self.role)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.check)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.setMinimumWidth(420)

    def check(self):
        if self.password.text() != self.again.text():
            return QMessageBox.warning(self, APP_TITLE, "The two passwords are not the same.")
        self.accept()


class MailAccountDialog(QDialog):
    """Link the sender's mail: an Outlook account on this computer, or a mail server."""
    def __init__(self, parent, password=""):
        super().__init__(parent)
        self.setWindowTitle("Sender email account")
        self.setMinimumWidth(520)
        cfg = load_mail_config()
        form = QFormLayout(self)
        self.method, self.address, self.security = QComboBox(), QComboBox(), QComboBox()
        self.method.addItems([OUTLOOK, GMAIL, SMTP])
        self.method.setCurrentText(cfg.get("method", OUTLOOK if sys.platform == "win32" else SMTP))
        self.address.setEditable(True)
        self.address.setEditText(cfg.get("address", ""))
        self.find = button("Find my Outlook accounts", self.find_accounts)
        self.name = QLineEdit(cfg.get("name", ""))
        self.server, self.port = QLineEdit(cfg.get("server", "")), QLineEdit(str(cfg.get("port", 587)))
        self.security.addItems(SECURITY)
        self.security.setCurrentText(cfg.get("security", SECURITY[0]))
        self.password = QLineEdit(password or unprotect(cfg.get("password", "")))
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.bcc = QCheckBox("Send a blind copy of every email to me")
        self.bcc.setChecked(bool(cfg.get("bcc_me")))
        form.addRow("Send using", self.method)
        form.addRow("My email address", self.address)
        form.addRow("", self.find)
        form.addRow("My name (signature)", self.name)
        self.smtp_rows = [("Mail server", self.server), ("Port", self.port), ("Security", self.security),
                          ("Password", self.password)]
        for label, widget in self.smtp_rows:
            form.addRow(label, widget)
        form.addRow("", self.bcc)
        self.help = button("How to get an app password", self.gmail_help)
        form.addRow(self.help)
        self.note = QLabel()
        self.note.setWordWrap(True)
        form.addRow(self.note)
        form.addRow(button("Send a test email to myself", self.test))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.form = form
        self.method.currentTextChanged.connect(lambda _: self.arrange())
        self.arrange()

    def arrange(self):
        method = self.method.currentText()
        for label, widget in self.smtp_rows:
            shown = method == SMTP or (method == GMAIL and widget is self.password)
            widget.setVisible(shown)
            caption = self.form.labelForField(widget)
            caption.setVisible(shown)
            caption.setText("Gmail app password" if method == GMAIL and widget is self.password else label)
        self.find.setVisible(method == OUTLOOK)
        self.help.setVisible(method == GMAIL)
        stored = ("Stored encrypted for your Windows user only." if sys.platform == "win32"
                  else "The password is not stored on this computer.")
        self.note.setText({OUTLOOK: "Uses the account already signed in to classic Outlook. No password needed.",
                           GMAIL: f"Server settings are filled in for you. {stored}", SMTP: stored}[method])
        self.adjustSize()

    def gmail_help(self):
        QMessageBox.information(self, APP_TITLE, "1. In your Google Account turn on 2-Step Verification.\n"
                                "2. Open https://myaccount.google.com/apppasswords\n"
                                "3. Create an app password (name it DMS) and paste the 16 letters here.\n\n"
                                "Company Google accounts may need your administrator to allow app passwords.")
        open_path_url("https://myaccount.google.com/apppasswords")

    def config(self):
        address = addresses(self.address.currentText())
        if len(address) != 1:
            raise ValueError("Enter your own email address (one address).")
        return {"method": self.method.currentText(), "address": address[0], "name": self.name.text().strip(),
                "server": self.server.text().strip(), "port": int(self.port.text().strip() or 0)
                if self.method.currentText() == SMTP else 587,
                "security": self.security.currentText(), "bcc_me": self.bcc.isChecked()}

    def find_accounts(self):
        try:
            found = outlook_accounts()
        except Exception as exc:
            return QMessageBox.warning(self, APP_TITLE, str(exc))
        self.address.clear()
        self.address.addItems(found)

    def test(self):
        try:
            cfg = self.config()
            mail = {"to": [cfg["address"]], "cc": [], "subject": "DMS test email",
                    "body": "Your email account is linked to the Debit note Management System.", "files": []}
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                sender = OutlookSender(cfg) if cfg["method"] == OUTLOOK else SmtpSender(cfg, self.password.text())
                with sender:
                    problem = sender.send(mail)
            finally:
                QApplication.restoreOverrideCursor()
            if problem:
                raise ValueError(problem)
            QMessageBox.information(self, APP_TITLE, f"Test email sent to {cfg['address']}. Check your inbox.")
        except Exception as exc:
            QMessageBox.warning(self, APP_TITLE, str(exc))

    def save(self):
        try:
            cfg = self.config()
            if cfg["method"] == SMTP and not cfg["server"]:
                raise ValueError("Enter the mail server.")
            cfg["password"] = "" if cfg["method"] == OUTLOOK else protect(self.password.text())
            save_mail_config(cfg)
        except Exception as exc:
            return QMessageBox.warning(self, APP_TITLE, str(exc))
        self.accept()


class RecipientsDialog(QDialog):
    def __init__(self, parent, core, subs):
        super().__init__(parent)
        self.setWindowTitle("To and CC")
        self.setMinimumWidth(560)
        self.core, self.rows = core, []
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Separate several addresses with ;"))
        inner = QWidget()
        form = QFormLayout(inner)
        for sub in subs:
            to, cc = (QLineEdit(x) for x in core.recipients(sub))
            form.addRow(QLabel(f"<b>{html.escape(sub)}</b>"))
            form.addRow("To", to)
            form.addRow("CC", cc)
            self.rows.append((sub, to, cc))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(inner)
        area.setMinimumHeight(min(130 * len(self.rows), 420))
        layout.addWidget(area)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        try:
            for sub, to, cc in self.rows:  # validate everything before saving anything
                addresses(to.text()), addresses(cc.text())
            for sub, to, cc in self.rows:
                self.core.set_recipients(sub, to.text(), cc.text())
        except ValueError as exc:
            return QMessageBox.warning(self, APP_TITLE, str(exc))
        self.accept()


class Window(QMainWindow):
    def __init__(self, config=None):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, screen.width() - 40), min(800, screen.height() - 60))
        self.core, self.groups, self.messages = None, {}, {}
        self.require_login = False  # set by main(): everyone signs in before the data opens
        self.smtp_password = ""  # only kept in memory where it cannot be stored encrypted
        try:
            self.folders = config or json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.folders = {}

        root, whole, outer = QWidget(), QVBoxLayout(), QHBoxLayout()
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        root.setLayout(whole)
        brand = QLabel(BRAND)
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        whole.addWidget(brand)
        whole.addLayout(outer, 1)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(210)
        self.nav.addItems(["Dashboard", "Settings", "1. Update Master", "2. Debit Notes", "3. Send Email",
                           "4. Reminders", "Recycle Bin", "Subsidiaries", "Activity Log", "Backup"])
        left = QVBoxLayout()
        left.addWidget(self.nav, 1)
        self.user_label = QLabel()
        self.user_label.setWordWrap(True)
        self.user_label.setObjectName("user")
        left.addWidget(self.user_label)
        left.addWidget(button("Switch user", self.switch_user))
        outer.addLayout(left)
        right = QVBoxLayout()
        outer.addLayout(right)

        bar = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("title")
        bar.addWidget(self.title)
        bar.addStretch()
        previous = date.today().replace(day=1) - timedelta(days=1)
        self.month, self.year = QComboBox(), QSpinBox()
        self.month.addItems(calendar.month_name[1:])
        self.month.setCurrentIndex(previous.month - 1)
        self.year.setRange(2000, 2100)
        self.year.setValue(previous.year)
        self.theme_box = QComboBox()
        self.theme_box.addItems(list(THEMES))
        self.theme_box.setCurrentText(load_theme())
        apply_theme(QApplication.instance(), self.theme_box.currentText())
        self.theme_box.currentTextChanged.connect(self.change_theme)
        for w in (QLabel("Theme"), self.theme_box, QLabel("Month"), self.month, QLabel("Year"), self.year,
                  button("Refresh", self.refresh)):
            bar.addWidget(w)
        right.addLayout(bar)
        self.stack = QStackedWidget()
        right.addWidget(self.stack)
        for build in (self.page_dashboard, self.page_settings, self.page_master, self.page_notes, self.page_mail,
                      self.page_reminders, self.page_recycle, self.page_subs, self.page_log, self.page_backup):
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(build())
            self.stack.addWidget(area)
        self.setCentralWidget(root)

        self.nav.currentRowChanged.connect(self.switch)
        self.month.currentIndexChanged.connect(self.period_changed)
        self.year.valueChanged.connect(self.period_changed)
        self.open_core()
        self.nav.setCurrentRow(0 if self.core else SETTINGS_PAGE)
        self.backup_timer = QTimer(self)  # the six-monthly backup is also noticed when the application stays open
        self.backup_timer.timeout.connect(self.check_backup_due)
        self.backup_timer.start(3600 * 1000)

    # ---- common
    def change_theme(self, name):
        apply_theme(QApplication.instance(), name)
        try:
            save_ui(theme=name)
        except OSError:
            pass  # the theme still applies until the app is closed
        self.chart.update()

    @property
    def period(self):
        return f"{self.year.value()}-{self.month.currentIndex() + 1:02d}"

    def open_core(self):
        if not all(self.folders.get(k) and Path(self.folders[k]).is_dir() for k in ("input", "output", "master")):
            return
        try:
            self.core = Core(self.folders)
            if self.require_login and not self.sign_in(False):
                self.core = None
                raise ValueError("Signing in is needed to open the data in these folders.")
            self.show_user()
            for key, edit in self.fields.items():
                edit.setText(self.core.get(key))
            self.billing.setText(self.core.get("billing_party"))
            self.note_currency.setText(self.core.get("currency"))
            self.currency_changed()
            self.load_wording()
        except (OSError, sqlite3.Error) as exc:
            self.core = None
            QMessageBox.critical(self, APP_TITLE, f"Cannot open the database:\n{exc}")

    # ---- users
    def sign_in(self, can_cancel=True):
        """Ask who is using the application. False when the person gave up."""
        dialog = LoginDialog(self, self.core, can_cancel)
        if not dialog.exec_():
            return False
        self.core.user, self.core.role = dialog.result_user
        save_ui(last_user=self.core.user)
        self.core.log("Signed in", self.core.user)
        self.show_user()
        return True

    def switch_user(self):
        if self.core and self.sign_in():
            self.refresh()

    def show_user(self):
        core = self.core
        self.user_label.setText(f"User: {core.user} ({core.role})" if core and core.user else "")
        if hasattr(self, "users_table"):
            self.load_users()

    def need_admin(self):
        if self.core and self.core.role == ROLES[0]:
            return True
        QMessageBox.information(self, APP_TITLE, "Only an administrator can do this.")
        return False

    def load_users(self):
        rows = self.core.users() if self.core else []
        self.users_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            set_row(self.users_table, i, [r["name"], r["role"], (r["created"] or "")[:16]])

    def chosen_user(self):
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.information(self, APP_TITLE, "Click a user in the list first.")
            return None
        return self.users_table.item(row, 0).text()

    def add_user(self):
        if not self.need_admin():
            return
        dialog = UserDialog(self, "Add user")
        if dialog.exec_():
            self.guard(lambda: self.core.add_user(dialog.name.text(), dialog.password.text(), dialog.role.currentText()))
            self.load_users()

    def reset_password(self):
        name = self.chosen_user()
        if name and self.need_admin():
            dialog = UserDialog(self, "Reset password", name, False)
            if dialog.exec_() and self.guard(lambda: self.core.set_password(name, dialog.password.text()) or True):
                QMessageBox.information(self, APP_TITLE, f"The password of {name} was changed.")

    def change_my_password(self):
        if not self.core or not self.core.user:
            return
        dialog = UserDialog(self, "Change my password", self.core.user, False)
        if dialog.exec_() and self.guard(lambda: self.core.set_password(self.core.user, dialog.password.text()) or True):
            QMessageBox.information(self, APP_TITLE, "Your password was changed.")

    def remove_user(self):
        name = self.chosen_user()
        if name and self.need_admin() and QMessageBox.question(self, APP_TITLE, f"Remove {name}?") \
                == QMessageBox.StandardButton.Yes:
            self.guard(lambda: self.core.remove_user(name))
            self.load_users()

    def change_role(self):
        name = self.chosen_user()
        if name and self.need_admin():
            current = next((r["role"] for r in self.core.users() if r["name"] == name), ROLES[1])
            new = ROLES[1] if current == ROLES[0] else ROLES[0]
            if QMessageBox.question(self, APP_TITLE, f"Make {name} a{'n' if new == ROLES[0] else ''} {new.lower()}?") \
                    == QMessageBox.StandardButton.Yes:
                self.guard(lambda: self.core.set_role(name, new))
                self.load_users()

    def guard(self, action):
        """Run an action with a wait cursor and a readable error message."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        error = None
        try:
            return action()
        except PermissionError as exc:
            error = f"A file is open or read-only. Close it in Excel/Word and try again.\n\n{exc.filename}"
        except Exception as exc:
            traceback.print_exc()
            error = str(exc)
        finally:
            QApplication.restoreOverrideCursor()
            if error:
                QMessageBox.warning(self, APP_TITLE, error)

    def switch(self, index):
        if self.stack.currentIndex() == SETTINGS_PAGE and index != SETTINGS_PAGE:  # leaving Settings: use any folder typed there
            self.apply_folders()
        self.stack.setCurrentIndex(index)
        self.title.setText(self.nav.item(index).text())
        self.refresh()
        if not self.core and index != SETTINGS_PAGE:
            QMessageBox.information(self, APP_TITLE, "Choose all three folders in Settings first. A folder that was "
                                    "moved or renamed must be chosen again.")

    def period_changed(self):
        self.messages = {}
        self.note_date.setDate(QDate(*pdays(self.period)[1].timetuple()[:3]))
        self.refresh()

    def refresh(self):
        if self.core:
            pages = (self.load_dashboard, None, self.load_master, self.load_notes, self.load_mail,
                     self.load_reminders, self.load_recycle, self.load_subs, self.load_log, self.load_backup)
            load = pages[self.stack.currentIndex()]
            if load:
                self.guard(load)

    @staticmethod
    def page(*items):
        w = QWidget()
        box = QVBoxLayout(w)
        for item in items:
            if isinstance(item, list):
                row = FlowLayout()
                for x in item:
                    row.addWidget(x)
                box.addLayout(row)
            else:
                box.addWidget(item, 1 if isinstance(item, (QTableWidget, QSplitter)) or item.property("grow") else 0)
        return w

    # ---- dashboard
    def page_dashboard(self):
        self.cards, frames = {}, []
        for name in ("Total billing", "Awaiting approval", "Unpaid (all months)", "Missing statements"):
            frame = QFrame()
            frame.setObjectName("card")
            box = QVBoxLayout(frame)
            box.addWidget(QLabel(name))
            self.cards[name] = QLabel("-")
            self.cards[name].setObjectName("value")
            box.addWidget(self.cards[name])
            frames.append(frame)
        self.dash = make_table(["Subsidiary", "Statement", "Master file", "Email sent", "Payroll", "Others",
                                "Total", "vs previous month"], 0)
        self.chart = TrendChart()
        self.dash.setMinimumHeight(110)
        self.settle_table = make_table(["Subsidiary", "Type", "Serial #", "Value", "Mode of settlement",
                                        "Settlement status", "Confirmed by subsidiary", "Last reminder"], 0)
        self.settle_table.setMinimumHeight(150)
        for table in (self.dash, self.settle_table):
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)
        self.settle_text = QLabel()
        self.settle_text.setWordWrap(True)
        self.settle_box = section("Settlement and confirmation", self.settle_text, self.settle_table)
        strip = QWidget()
        grid = QGridLayout(strip)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, frame in enumerate(frames):
            grid.addWidget(frame, 0, i)
        self.status_box = section("Subsidiary status", self.dash,
                                  [button("Export month summary to Excel", self.export_summary)])
        return self.page(strip, self.status_box, self.settle_box, section("Billing trend", self.chart))

    def load_dashboard(self):
        core, period = self.core, self.period
        rows = core.note_rows(period)
        previous = defaultdict(float)
        for r in core.db.execute("SELECT sub, SUM(amount) a FROM lines WHERE period=? AND excluded=0 GROUP BY sub",
                                 (shift_period(period, -1),)):
            previous[r["sub"]] = r["a"]
        status = core.subsidiary_status(period, core.scan(period)[0])
        self.dash.setRowCount(0)
        self.dash.setRowCount(len(status))
        for i, item in enumerate(status):
            sub, pay, oth = item["sub"], item["notes"].get("Payroll", {}), item["notes"].get("Others", {})
            total = pay.get("amount", 0) + oth.get("amount", 0)
            change = f"{(total - previous[sub]) / abs(previous[sub]):+.1%}" if previous[sub] and total else "-"
            set_row(self.dash, i, [sub, item["statement"], item["master"], item["email"],
                                   core.money(pay.get("amount", 0)), core.money(oth.get("amount", 0)),
                                   core.money(total), change])
            for col in (1, 2, 3):
                value = self.dash.item(i, col).text()
                colour = next((v for k, v in COLOURS.items() if value.startswith(k)), None)
                if colour:
                    paint(self.dash.item(i, col), colour)
        self.status_box.setTitle(f"Subsidiary status - {plabel(period)}")
        self.load_settlement_summary(rows)
        sums = {c: sum(r["amount"] for r in rows if r["category"] == c) for c in CATS}
        shown = "sub NOT IN (SELECT name FROM subsidiaries WHERE removed=1)"
        unpaid = core.db.execute("SELECT COALESCE(SUM(amount),0) FROM notes WHERE status IN ('Approved','Sent') "
                                 f"AND {shown}").fetchone()[0]
        missing = [item["sub"] for item in status if item["statement"] == "Missing"]
        values = {"Total billing": core.money(sum(sums.values())),
                  "Awaiting approval": str(sum(r["status"] == "Draft" for r in rows)),
                  "Unpaid (all months)": core.money(unpaid), "Missing statements": str(len(missing))}
        for name, value in values.items():
            self.cards[name].setText(value)
        self.cards["Missing statements"].setToolTip("\n".join(missing))
        trend = []
        for n in range(-11, 1):
            p = shift_period(period, n)
            a = dict(core.db.execute("SELECT category, SUM(amount) FROM lines WHERE period=? AND excluded=0 AND sub NOT IN "
                                     "(SELECT name FROM subsidiaries WHERE removed=1) GROUP BY category", (p,)).fetchall())
            trend.append((plabel(p), max(a.get("Payroll", 0), 0), max(a.get("Others", 0), 0)))
        self.chart.data = trend
        self.chart.update()

    def settlement_rows(self, rows):
        """One line per debit note of the month with its settlement and confirmation."""
        core, period, result = self.core, self.period, []
        for r in rows:
            if not r.get("number"):
                continue
            state = core.settlement(period, r["sub"], r["category"])
            currency, value = core.note_value(core.note(period, r["sub"], r["category"]))
            last = core.db.execute("SELECT MAX(at) FROM mails WHERE period=? AND sub=? AND number=? "
                                   "AND kind='reminder'", (period, r["sub"], r["number"])).fetchone()[0]
            result.append([r["sub"], r["category"], r["number"], f"{currency} {core.money(value, currency)}",
                           r["status"], state["mode"] or "Not selected", state["settled"], state["confirmed"],
                           (last or "")[:16]])
        return result

    def load_settlement_summary(self, rows):
        table = self.settle_table
        data = [v[:4] + v[5:] for v in self.settlement_rows(rows)]  # the note's own status is on the Debit Notes page
        table.setRowCount(0)
        table.setRowCount(len(data))
        for i, values in enumerate(data):
            set_row(table, i, values)
            for col in (5, 6):
                colour = SETTLE_COLOURS.get(values[col])
                if colour:
                    paint(table.item(i, col), colour)
        self.settle_box.setTitle(f"Settlement and confirmation - {plabel(self.period)}")
        count = lambda col, value: sum(v[col - 1] == value for v in data)
        self.settle_text.setText(
            "   |   ".join([f"Settled: {count(6, 'Settled')} of {len(data)}",
                            f"Partially settled: {count(6, 'Partially settled')}",
                            f"Confirmed: {count(7, 'Confirmed')} of {len(data)}",
                            f"Disputed: {count(7, 'Disputed')}",
                            f"Interco offset: {count(5, MODES[1])}", f"Payment to be received: {count(5, MODES[2])}"])
            if data else "No debit notes generated for this month yet.")

    def export_summary(self):
        if not self.core:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export", str(self.core.folders["output"] / f"Summary {self.period}.xlsx"),
                                              "Excel (*.xlsx)")
        if not path:
            return

        def work():
            wb = openpyxl.Workbook()
            ws = wb.active
            state = wb.create_sheet("Status")
            state.append(["Subsidiary", "Status", "Statement", "Master file", "Email"])
            for x in self.core.subsidiary_status(self.period, self.core.scan(self.period)[0]):
                state.append([x["sub"], x["stage"], x["statement"], x["master"], x["email"]])
            for c in state[1]:
                style_head(c)
            for col, width in zip("ABCDE", (32, 26, 14, 30, 20)):
                state.column_dimensions[col].width = width
            ws.title = "Debit notes"
            ws.append(["Subsidiary", "Type", "Serial #", "Amount", "Status"])
            for r in self.core.note_rows(self.period):
                ws.append([r["sub"], r["category"], r.get("number", ""), r["amount"], r["status"]])
                ws.cell(ws.max_row, 4).number_format = self.core.numfmt()
            for c in ws[1]:
                style_head(c)
            for col, width in zip("ABCDE", (32, 12, 36, 18, 22)):
                ws.column_dimensions[col].width = width
            settle = wb.create_sheet("Settlement", 1)
            settle.append(["Subsidiary", "Type", "Serial #", "Value", "Status", "Mode of settlement",
                           "Settlement status", "Confirmed by subsidiary", "Last reminder"])
            for values in self.settlement_rows(self.core.note_rows(self.period)):
                settle.append(values)
            for c in settle[1]:
                style_head(c)
            for col, width in zip("ABCDEFGHI", (32, 12, 36, 20, 12, 34, 20, 26, 18)):
                settle.column_dimensions[col].width = width
            wb.save(path)
            open_path(path)
        self.guard(work)

    # ---- master update
    def page_master(self):
        self.empty = QLabel()
        self.empty.setWordWrap(True)
        self.empty.setObjectName("banner")
        self.empty.hide()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search subsidiary...")
        self.search.textChanged.connect(self.filter_master)
        self.mtable = make_table(["Subsidiary", "Statement file(s)", "Lines", "Payroll", "Others", "Total",
                                  "Master file status", "Master file (double-click to open)"], 1)
        self.mtable.setMinimumHeight(220)
        self.mtable.cellDoubleClicked.connect(lambda r, c: self.open_master() if c == 7 else self.review())
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        return self.page(self.empty, section("Statements and master files", self.search, self.mtable, self.hint), [
            button("Select all / none", lambda: toggle_all(self.mtable)), button("Review lines", self.review),
            button("Update Master File", self.update_master), button("Open master file", self.open_master),
            button("Choose statement folder", lambda: self.browse(self.folder_edits["input"])),
            button("Open statement folder", lambda: open_path(self.folders.get("input"))),
            button("Open master folder", lambda: open_path(self.folders.get("master")))])

    def open_master(self):
        r = self.mtable.currentRow()
        if not self.core or r < 0:
            return QMessageBox.information(self, APP_TITLE, "Click a subsidiary row first.")
        path = self.core.master_path(self.mtable.item(r, 0).text())
        if not path.exists():
            return QMessageBox.information(self, APP_TITLE, "No master file yet. Click Update Master File first.")
        open_path(path)

    def filter_master(self):
        for r in range(self.mtable.rowCount()):
            self.mtable.setRowHidden(r, self.search.text().lower() not in self.mtable.item(r, 0).text().lower())

    def load_master(self):
        core, period = self.core, self.period
        keep = {self.mtable.item(r, 0).text() for r in checked(self.mtable)}
        current = self.mtable.item(self.mtable.currentRow(), 0).text() if self.mtable.currentRow() >= 0 else None
        self.groups, errors = core.scan(period)
        masters = {m.lower(): m for m in core.master_subsidiaries()}
        self.empty.setVisible(not self.groups and not errors)
        if not self.groups and not errors:
            self.empty.setText(core.empty_reason(period))
        rows, notes = [], []
        for sub, g in sorted(self.groups.items()):
            lines = core.period_lines(sub, g["lines"], period)
            used = [x for x in lines if x["include"]]
            sums = {c: sum(x["amount"] for x in used if x["category"] == c) for c in CATS}
            earlier = sum(x["earlier"] for x in used)
            status = core.master_status(sub, period, lines)
            if self.messages.get(sub, "").startswith("Locked"):
                status = self.messages[sub]
            count = f"{len(used)}" + (f" ({earlier} from earlier months)" if earlier else "")
            path = core.master_path(sub)
            rows.append([sub, ", ".join(g["files"]), count, core.money(sums["Payroll"]), core.money(sums["Others"]),
                         core.money(sum(sums.values())), status, path.name if path.exists() else "Not created yet"])
            notes += g["warnings"]
            amended = sum(x["auto"].startswith("Amended") for x in lines)
            if amended:
                notes.append(f"{sub}: {amended} amended item(s) left out - please review")
        if self.groups and core.ignored:
            notes.insert(0, f"Skipped files of removed subsidiaries: {', '.join(sorted(core.ignored))}")
        notes = core.check_before_update(self.groups, sorted(self.groups))[::-1] + [
            n for n in notes if "heading says" not in n]
        have = {s.lower() for s in self.groups}
        rows += [[name, "No statement file", "", "", "", "", "No statement", core.master_path(name).name]
                 for low, name in sorted(masters.items()) if low not in have]
        rows += [[name, name, "", "", "", "", f"Error: {message}", ""] for name, message in errors]
        self.mtable.setRowCount(0)
        self.mtable.setRowCount(len(rows))
        for r, values in enumerate(rows):
            set_row(self.mtable, r, values, check=values[0] in keep, status_col=6)
            if values[0] == current:
                self.mtable.selectRow(r)
        self.hint.setText("Tick or click subsidiaries, then Update Master File. Double-click a row to review its "
                          "lines." + "".join(f"\nCheck: {n}" for n in notes[:6]))
        self.filter_master()

    def selected_subs(self):
        return [s for s in (self.mtable.item(r, 0).text() for r in targets(self.mtable)) if s in self.groups]

    def review(self):
        r = self.mtable.currentRow()
        if not self.core or r < 0 or self.mtable.item(r, 0).text() not in self.groups:
            return QMessageBox.information(self, APP_TITLE, "Click a subsidiary row first.")
        sub = self.mtable.item(r, 0).text()
        lines = self.core.period_lines(sub, self.groups[sub]["lines"], self.period)
        if ReviewDialog(self, self.core, sub, self.period, lines).exec_():
            self.messages.pop(sub, None)
            self.refresh()

    def ask_carry(self, summary):
        """Returns include, skip, never or None (cancel)."""
        box = QMessageBox(self)
        box.setWindowTitle(APP_TITLE)
        box.setText(f"These earlier items are not on any debit note yet:\n\n{summary}\n\n"
                    f"Add them to the {plabel(self.period)} debit note?")
        role = QMessageBox.ButtonRole
        buttons = {box.addButton("Yes, include them", role.YesRole): "include",
                   box.addButton("Not this month", role.NoRole): "skip",
                   box.addButton("Already billed, never ask", role.DestructiveRole): "never"}
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec_()
        return buttons.get(box.clickedButton())

    def update_master(self):
        if not self.core:
            return QMessageBox.information(self, APP_TITLE, "Choose the three folders in Settings first.")
        core, period = self.core, self.period
        if not self.groups:
            return QMessageBox.information(self, APP_TITLE, core.empty_reason(period))
        names = self.selected_subs()
        if not names:
            if targets(self.mtable):
                return QMessageBox.information(self, APP_TITLE, "Tick or click a subsidiary that has a statement file.")
            names = sorted(self.groups)
            if not self.confirm(f"Update the {plabel(period)} master files of all {len(names)} subsidiaries with a "
                                f"statement?\n\n{', '.join(names)}"):
                return
        doubts = core.check_before_update(self.groups, names)
        if doubts and not self.confirm("Please check before updating:\n\n" + "\n".join(doubts[:8])
                                       + "\n\nContinue?"):
            return

        def find_missed():
            found = []
            for sub in names:
                items = core.missed(core.period_lines(sub, self.groups[sub]["lines"], period))
                if items:
                    months = ", ".join(plabel(m) for m in sorted({x["date"].strftime("%Y-%m") for x in items}))
                    found.append(f"{sub}: {len(items)} item(s) from {months}, "
                                 f"{core.get('currency')} {core.money(sum(x['amount'] for x in items))}")
            return "\n".join(found[:15])
        summary = self.guard(find_missed)
        if summary is None:
            return
        carry = self.ask_carry(summary) if summary else "include"
        if not carry:
            return
        results = self.guard(lambda: core.update_master(self.groups, names, period, carry))
        if results is not None:
            self.messages = results
            self.refresh()
            done = sum(v.startswith("Updated") for v in results.values())
            problems = "\n".join(f"{k}: {v}" for k, v in results.items() if v != "Updated")
            QMessageBox.information(self, APP_TITLE, f"{done} of {len(results)} subsidiaries updated.\n{problems}")

    # ---- debit notes
    def page_notes(self):
        self.billing = QLineEdit()
        self.billing.setMinimumWidth(240)
        self.billing.editingFinished.connect(self.save_billing)
        self.note_date = QDateEdit()
        self.note_date.setDisplayFormat("dd/MM/yyyy")
        self.note_date.setCalendarPopup(True)
        previous = date.today().replace(day=1) - timedelta(days=1)
        self.note_date.setDate(QDate(previous.year, previous.month, previous.day))
        self.note_currency = CurrencyBox()
        self.rate_label, self.rate = QLabel("Exchange rate"), QLineEdit("1")
        self.rate.setFixedWidth(90)
        self.note_currency.currentTextChanged.connect(self.currency_changed)
        rate_box = QWidget()
        rate_row = QHBoxLayout(rate_box)
        rate_row.setContentsMargins(0, 0, 8, 0)
        rate_row.addWidget(self.rate_label)
        rate_row.addWidget(self.rate)
        self.ntable = make_table(["Subsidiary", "Type", "Serial #", "Amount", "Debit note value", "Status",
                                  "Mode of settlement", "Settlement status", "Confirmed by subsidiary"], 0)
        self.ntable.setMinimumHeight(90)
        # show the status and the three settlement drop-downs next to the serial number, so they are in view
        header = self.ntable.horizontalHeader()
        for position, column in enumerate((5, 6, 7, 8), 3):
            header.moveSection(header.visualIndex(column), position)
        self.ntable.itemSelectionChanged.connect(self.show_entries)
        self.ntable.cellDoubleClicked.connect(lambda r, c: self.open_note("pdf"))
        self.entry_title = QLabel()
        self.entry_title.setObjectName("strong")
        self.etable = make_table(["S No.", "Date", "Reference", "Description", "Amount", "In debit note"], 3)
        self.etable.setMinimumHeight(70)
        self.etable.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(section("Debit notes", self.ntable))
        head = QWidget()
        head_row = QHBoxLayout(head)
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.addWidget(self.entry_title, 1)
        head_row.addWidget(button("Exclude selected entries", self.exclude_entries))
        head_row.addWidget(button("Include selected entries again", lambda: self.exclude_entries(False)))
        split.addWidget(section("Entries in the selected debit note", head, self.etable))
        split.setChildrenCollapsible(False)
        split.setSizes([150, 200])
        return self.page(
            section("Debit note details", [labelled("Billing Party name", self.billing),
                                           labelled("Debit note date", self.note_date),
                                           labelled("Currency", self.note_currency), rate_box]),
            split,
            [button("Select all / none", lambda: toggle_all(self.ntable)),
             button("Generate Word + Schedule", self.generate), button("Approve + create PDF", self.approve),
             button("Reopen", self.reopen), button("Delete", self.delete),
             button("Mark Sent", lambda: self.mark("Sent")), button("Mark Paid", lambda: self.mark("Paid")),
             button("Edit Word", lambda: self.open_note("docx")), button("Replace Word", self.replace_word),
             button("Update PDF from Word", self.rebuild_pdf), button("Open PDF", lambda: self.open_note("pdf")),
             button("Open schedule", lambda: self.open_note("xlsx")), button("Open folder", self.open_folder)])

    def show_entries(self):
        """List the transactions of the highlighted debit note; excluded ones are shown struck through."""
        r = self.ntable.currentRow()
        chosen = {i.row() for i in self.ntable.selectionModel().selectedRows()}
        self.etable.setRowCount(0)
        if not self.core or r not in chosen or self.ntable.item(r, 1) is None:
            self.entry_title.setText("Click a debit note above to see its entries.")
            return
        core, period = self.core, self.period
        sub, category = self.ntable.item(r, 0).text(), self.ntable.item(r, 1).text()
        lines = core.entries(period, sub, category)
        note, base = core.note(period, sub, category), core.get("currency")
        currency = (note["currency"] or base) if note and note["status"] != "Outdated" else base
        rate = note["rate"] if currency != base else 1
        converted = [exchange(x["amount"], rate, core.dec(currency)) for x in lines]
        used = [i for i, x in enumerate(lines) if not x["excluded"]]
        headers = ["S No.", "Date", "Reference", "Description", f"Amount {base}"]
        if currency != base:
            headers.append(f"Amount {currency}")
        headers.append("In debit note")
        extra = currency != base
        self.etable.setColumnCount(len(headers))
        self.etable.setHorizontalHeaderLabels(headers)
        self.etable.setRowCount(len(lines) + 1 if lines else 0)
        for i, x in enumerate(lines):
            row = [i + 1, date.fromisoformat(x["date"]).strftime("%d-%b-%y"), x["ref"], x["descr"], core.money(x["amount"])]
            state = f"EXCLUDED{': ' + x['reason'] if x['reason'] else ''}" if x["excluded"] else "Included"
            set_row(self.etable, i, row + ([core.money(converted[i], currency)] if extra else []) + [state])
            self.etable.item(i, 0).setData(Qt.ItemDataRole.UserRole, x["key"])
            for c in range(len(headers)):
                item = self.etable.item(i, c)
                if x["excluded"]:
                    font = item.font()
                    font.setStrikeOut(c != len(headers) - 1)
                    font.setItalic(True)
                    item.setFont(font)
                    paint(item, "#e6e6e6")
        if lines:
            total = ["", "", "", "TOTAL", core.money(sum(lines[i]["amount"] for i in used))]
            set_row(self.etable, len(lines), total + ([core.money(sum(converted[i] for i in used), currency)] if extra else [])
                    + [""])
            for c in range(len(headers)):
                font = self.etable.item(len(lines), c).font()
                font.setBold(True)
                self.etable.item(len(lines), c).setFont(font)
        left = len(lines) - len(used)
        self.entry_title.setText(f"Entries in {sub} - {category} - {plabel(period)}: {len(used)} item(s)"
                                 + (f", {left} excluded" if left else ""))

    def exclude_entries(self, leave_out=True):
        r = self.ntable.currentRow()
        if not self.core or r < 0 or self.ntable.item(r, 1) is None or not self.ntable.selectionModel().isRowSelected(
                r, self.ntable.rootIndex()):
            return QMessageBox.information(self, APP_TITLE, "Click a debit note above first.")
        keys = [self.etable.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in targets(self.etable)]
        keys = [k for k in keys if k]
        if not keys:
            return QMessageBox.information(self, APP_TITLE, "Click the entry (or entries) in the list below first. "
                                           "Hold Ctrl to choose several.")
        reason = ""
        if leave_out:
            reason, ok = QInputDialog.getText(self, APP_TITLE, f"Exclude {len(keys)} entr{'y' if len(keys) == 1 else 'ies'} "
                                              "from this debit note and schedule.\nReason (optional; shown in the master "
                                              "file):")
            if not ok:
                return
        sub, category, period = self.ntable.item(r, 0).text(), self.ntable.item(r, 1).text(), self.period
        done = self.guard(lambda: self.core.exclude(period, sub, category, keys, leave_out, reason))
        self.refresh()
        if done:
            again = self.core.note(period, sub, category)
            QMessageBox.information(self, APP_TITLE, f"{done} entr{'y' if done == 1 else 'ies'} "
                                    f"{'excluded' if leave_out else 'included again'} and marked in the master file."
                                    + ("\n\nGenerate the debit note again to apply it." if again and
                                       again["status"] == "Outdated" else ""))

    def currency_changed(self):
        if not self.core:
            return
        base, currency = self.core.get("currency"), self.note_currency.text()
        self.rate_label.setText(f"Rate: 1 {base} =")
        self.rate.setEnabled(currency != base)
        self.rate.setText("1" if currency == base else self.core.get(f"rate_{base}_{currency}"))

    def save_billing(self):
        if self.core:
            self.core.put("billing_party", self.billing.text().strip())
            self.fields["billing_party"].setText(self.billing.text().strip())

    def load_notes(self):
        def key(r):
            return (self.ntable.item(r, 0).text(), self.ntable.item(r, 1).text())
        keep = {key(r) for r in checked(self.ntable)}
        chosen = {key(i.row()) for i in self.ntable.selectionModel().selectedRows()}
        rows, core = self.core.note_rows(self.period), self.core
        self.ntable.blockSignals(True)
        self.ntable.setRowCount(0)
        self.ntable.setRowCount(len(rows))
        for i, r in enumerate(rows):
            value = ""
            if r.get("number") and r["status"] != "Outdated":
                currency, amount = core.note_value(r)
                value = f"{currency} {core.money(amount, currency)}"
            set_row(self.ntable, i, [r["sub"], r["category"], r.get("number", ""), core.money(r["amount"]), value,
                                     r["status"]], check=(r["sub"], r["category"]) in keep, status_col=5)
            self.settlement_boxes(i, r)
        for i, r in enumerate(rows):
            if (r["sub"], r["category"]) in chosen:
                self.ntable.selectRow(i)
                break
        self.ntable.horizontalHeaderItem(3).setText(f"Amount {core.get('currency')}")
        self.ntable.blockSignals(False)
        self.show_entries()

    def settlement_boxes(self, row, note_row):
        """The three drop-downs of a debit note: mode, settlement status and confirmation."""
        core, period = self.core, self.period
        sub, category = note_row["sub"], note_row["category"]
        if not note_row.get("number"):
            for col in (6, 7, 8):
                self.ntable.setItem(row, col, QTableWidgetItem("-"))
            return
        state = core.settlement(period, sub, category)
        approved = note_row["status"] in LOCKED
        for col, field, choices in ((6, "mode", MODES), (7, "settled", SETTLEMENT), (8, "confirmed", CONFIRMATION)):
            box = ChoiceBox()
            for value in choices:
                box.addItem(value or "Select mode", value)
            box.setCurrentIndex(box.findData(state[field]))
            box.setEnabled(approved or field == "mode")
            box.setToolTip("" if box.isEnabled() else "Available after the debit note is approved")
            box.activated.connect(lambda _, b=box, f=field, key=(period, sub, category):
                                  self.change_settlement(key, f, b.currentData()))
            self.ntable.setItem(row, col, QTableWidgetItem())
            self.ntable.setCellWidget(row, col, box)
            self.ntable.horizontalHeader().setMinimumSectionSize(60)
        widths = (225, 140, 180)
        for col, width in zip((6, 7, 8), widths):
            self.ntable.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            self.ntable.setColumnWidth(col, width)

    def change_settlement(self, key, field, value):
        self.guard(lambda: self.core.set_settlement(*key, **{field: value}))
        QTimer.singleShot(0, self.refresh)  # after the drop-down has finished with its own event

    def checked_keys(self):
        keys = [(self.ntable.item(r, 0).text(), self.ntable.item(r, 1).text()) for r in targets(self.ntable)]
        if not self.core or not keys:
            QMessageBox.information(self, APP_TITLE, "Tick or click a debit note first.")
            return []
        return keys

    def act_on_checked(self, verb, action):
        keys, period = self.checked_keys(), self.period
        if not keys:
            return
        done, problems = 0, []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        for sub, category in keys:
            try:
                action(period, sub, category)
                done += 1
            except PermissionError as exc:
                problems.append(f"{sub} ({category}): close the file first - {exc.filename}")
            except ValueError as exc:  # expected validation messages
                problems.append(f"{sub} ({category}): {exc}")
            except Exception as exc:
                traceback.print_exc()
                problems.append(f"{sub} ({category}): {exc}")
            QApplication.processEvents()
        QApplication.restoreOverrideCursor()
        self.refresh()
        QMessageBox.information(self, APP_TITLE, f"{verb}: {done} of {len(keys)}.\n" + "\n".join(problems[:15]))

    def generate(self):
        keys = self.checked_keys()
        if not keys:
            return
        core, day, currency = self.core, self.note_date.date().toPyDate(), self.note_currency.text()
        self.save_billing()
        base = core.get("currency")
        rate = 1.0
        if currency != base:
            rate = parse_amount(self.rate.text()) or 0
            if rate > 0:
                core.put(f"rate_{base}_{currency}", self.rate.text().strip())
        changed = []
        for sub, category in keys:
            note = core.note(self.period, sub, category)
            if note and note["status"] not in LOCKED and core.edited(note):
                changed.append(f"{sub} ({category})")
        overwrite = bool(changed) and self.confirm(
            "You edited the Word file of:\n" + "\n".join(changed[:10]) +
            "\n\nCreate it again? Your edited version is kept as a backup copy.\nChoose No to leave it unchanged.")
        self.act_on_checked("Generated",
                            lambda p, s, c: core.generate(s, c, p, day, currency, rate, overwrite))

    def confirm(self, text):
        return QMessageBox.question(self, APP_TITLE, text) == QMessageBox.StandardButton.Yes

    def approve(self):
        keys = self.checked_keys()
        if not keys:
            return
        warnings = self.guard(lambda: [w for w in (self.core.word_warning(self.core.note(self.period, s, c))
                                                   for s, c in keys) if w])
        if warnings is None:
            return
        text = "Approve the ticked debit notes and create their PDF files from the Word files?"
        if warnings:
            text = "Please check:\n" + "\n".join(warnings[:8]) + "\n\n" + text
        if self.confirm(text):
            self.pdf_action("Approved", self.core.approve)

    def rebuild_pdf(self):
        if self.core:
            self.pdf_action("PDF updated", self.core.rebuild_pdf)

    def pdf_action(self, verb, action):
        engines = set()
        self.act_on_checked(verb, lambda p, s, c: engines.add(action(p, s, c)))
        if "built-in renderer" in engines:
            QMessageBox.warning(self, APP_TITLE, "Word/LibreOffice was not available, so a simplified PDF layout "
                                "was used. Please check the PDF before sending.")

    def delete(self):
        keys = self.checked_keys()
        if not keys:
            return
        notes = {k: self.core.note(self.period, *k) for k in keys}
        names = "\n".join(f'{k[0]} ({k[1]}) - ' + (f'{notes[k]["number"]} - {notes[k]["status"]}' if notes[k]
                                                  else "not generated yet") for k in keys[:12])
        if len(keys) > 12:
            names += f"\n... and {len(keys) - 12} more"
        text = (f"Delete {len(keys)} row(s) from the Debit Notes list?\n\n{names}\n\n"
                "They move to the Recycle Bin and can be restored. Files stay in the output folder.")
        if any(n and n["status"] in ("Sent", "Paid") for n in notes.values()):
            text += "\n\nWARNING - this includes notes already sent or paid."
        if not self.confirm(text):
            return
        period, done = self.period, 0
        for sub, category in keys:
            if self.guard(lambda: self.core.delete_note(period, sub, category) or True):
                done += 1
        self.ntable.clearSelection()
        for r in range(self.ntable.rowCount()):
            self.ntable.item(r, 0).setCheckState(Qt.CheckState.Unchecked)
        self.refresh()
        QMessageBox.information(self, APP_TITLE, f"Moved to Recycle Bin: {done} of {len(keys)}.")

    # ---- recycle bin
    def page_recycle(self):
        self.rtable = make_table(["Deleted on", "Month", "Subsidiary", "Type", "Serial #", "Debit note value",
                                  "Status when deleted"], 4)
        self.rtable.cellDoubleClicked.connect(lambda r, c: self.open_recycled(False))
        hint = QLabel("All months are listed. Restore brings a row back. Delete permanently removes its files "
                      "from the computer and its record from the database. To list it again after that, "
                      "run Update Master File.")
        hint.setWordWrap(True)
        return self.page(section("Deleted items", hint, self.rtable), [
            button("Select all / none", lambda: toggle_all(self.rtable)), button("Restore", self.restore),
            button("Delete permanently", self.purge), button("Open Word", lambda: self.open_recycled(False)),
            button("Open folder", lambda: self.open_recycled(True))])

    def load_recycle(self):
        core = self.core
        keep = {self.rtable.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in checked(self.rtable)}
        rows = core.recycled()
        self.rtable.setRowCount(0)
        self.rtable.setRowCount(len(rows))
        for i, r in enumerate(rows):
            currency = r["currency"] or core.get("currency")
            set_row(self.rtable, i, [r["deleted_at"], plabel(r["period"]), r["sub"], r["category"], r["number"] or "-",
                                     f"{currency} {core.money(r['value'], currency)}", r["status"]],
                    check=r["id"] in keep, status_col=6)
            self.rtable.item(i, 0).setData(Qt.ItemDataRole.UserRole, r["id"])

    def recycle_action(self, verb, action, question):
        ids = [self.rtable.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in targets(self.rtable)] if self.core else []
        if not ids:
            return QMessageBox.information(self, APP_TITLE, "Tick or click a row first.")
        if question and not self.confirm(question.format(len(ids))):
            return
        done, remarks = 0, []
        for rid in ids:
            try:
                number = self.core.recycled(rid)["number"]
                result = action(rid)
                done += 1
                if result == "Outdated":
                    remarks.append(f"{number}: its transactions changed, so generate it again.")
            except PermissionError as exc:
                remarks.append(f"Close the file first: {exc.filename}")
            except Exception as exc:
                remarks.append(str(exc))
        self.refresh()
        QMessageBox.information(self, APP_TITLE, f"{verb}: {done} of {len(ids)}.\n" + "\n".join(remarks[:15]))

    def restore(self):
        self.recycle_action("Restored", lambda rid: self.core.restore_note(rid), "")

    def purge(self):
        self.recycle_action("Permanently deleted", lambda rid: self.core.purge_note(rid),
                            "Permanently delete {} debit note(s)?\n\nThe Word, Excel and PDF files are removed from "
                            "the computer. This cannot be undone.")

    def open_recycled(self, folder):
        r = self.rtable.currentRow()
        if not self.core or r < 0:
            return QMessageBox.information(self, APP_TITLE, "Click a row first.")
        row = self.guard(lambda: self.core.recycled(self.rtable.item(r, 0).data(Qt.ItemDataRole.UserRole)))
        if row:
            if not row["docx"]:
                return QMessageBox.information(self, APP_TITLE, "No files: this debit note was never generated.")
            path = Path(row["docx"]).parent if folder else Path(row["docx"])
            if not path.exists():
                return QMessageBox.warning(self, APP_TITLE, f"Not found:\n{path}")
            open_path(path)

    def replace_word(self):
        note = self.current_note()
        if not note:
            return QMessageBox.information(self, APP_TITLE, "Click a generated debit note first.")
        path, _ = QFileDialog.getOpenFileName(self, "Choose the Word file to use", str(Path(note["docx"]).parent),
                                              "Word (*.docx)")
        if path:
            self.guard(lambda: self.core.replace_word(note["period"], note["sub"], note["category"], path))
            if note["status"] in LOCKED:
                QMessageBox.information(self, APP_TITLE, "Now click 'Update PDF from Word' for this note.")

    def reopen(self):
        if self.confirm("Reopen the ticked notes? Their PDF files will be deleted."):
            self.act_on_checked("Reopened", self.core.reopen)

    def mark(self, status):
        self.act_on_checked(f"Marked {status}", lambda p, s, c: self.core.mark(p, s, c, status))

    def current_note(self):
        r = self.ntable.currentRow()
        if not self.core or r < 0:
            return None
        return self.core.note(self.period, self.ntable.item(r, 0).text(), self.ntable.item(r, 1).text())

    def open_note(self, kind):
        note = self.current_note()
        if not note:
            return QMessageBox.information(self, APP_TITLE, "Click a generated debit note first.")
        path = note[kind] or note["docx"]
        if not Path(path).exists():
            return QMessageBox.warning(self, APP_TITLE, f"File not found:\n{path}")
        open_path(path)

    def open_folder(self):
        note = self.current_note()
        open_path(Path(note["docx"]).parent if note else self.folders.get("output"))

    # ---- subsidiaries, settings, log
    def page_subs(self):
        self.stable = make_table(["Subsidiary (folder and sheet name)", "Billed Party name on debit note",
                                  "Email To", "Email CC"], 1)
        header = self.stable.horizontalHeader()
        for column in (2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.stable.setEditTriggers(QTableWidget.EditTrigger.AllEditTriggers)
        hint = QLabel("Double-click a cell to edit, then Save changes. Separate several email addresses with ; "
                      "Remove hides a subsidiary from every page; its files and records are kept.")
        hint.setWordWrap(True)
        return self.page(section("Subsidiaries and email addresses", hint, self.stable), [
            button("Add subsidiary", self.add_sub), button("Save changes", self.save_subs),
            button("Remove", self.remove_subs), button("Restore removed", self.restore_subs)])

    def load_subs(self):
        for name in self.core.scan()[0]:  # new in the statements: list them so email addresses can be entered
            self.core.add_subsidiary(name)
        rows = self.core.db.execute("SELECT * FROM subsidiaries WHERE COALESCE(removed,0)=0 ORDER BY name").fetchall()
        self.stable.setRowCount(0)
        self.stable.setRowCount(len(rows))
        for i, r in enumerate(rows):
            set_row(self.stable, i, [r["name"], r["billed_name"], r["email_to"] or "", r["email_cc"] or ""],
                    check=False)
            item = self.stable.item(i, 0)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

    def add_sub(self):
        name, ok = QInputDialog.getText(self, "New subsidiary", "Name")
        if ok and name.strip() and self.core:
            self.guard(lambda: self.core.add_subsidiary(name))
            self.refresh()

    def save_subs(self, quiet=False):
        if not self.core:
            return
        self.stable.setCurrentItem(None)
        cell = lambda r, c: clean(self.stable.item(r, c).text())
        rows = [[cell(r, c) for c in range(4)] for r in range(self.stable.rowCount())]
        try:
            for name, _, to, cc in rows:
                addresses(to), addresses(cc)
        except ValueError as exc:
            QMessageBox.warning(self, APP_TITLE, f"{name}: {exc}\nNothing was saved.")
            return False

        def work():
            for name, billed, to, cc in rows:
                with self.core.db:
                    self.core.db.execute("UPDATE subsidiaries SET billed_name=? WHERE name=?", (billed, name))
                self.core.set_recipients(name, to, cc)
            self.load_subs()
            if not quiet:
                QMessageBox.information(self, APP_TITLE, "Saved.")
        self.guard(work)

    def remove_subs(self):
        names = [self.stable.item(r, 0).text() for r in targets(self.stable)]
        if not self.core or not names:
            return QMessageBox.information(self, APP_TITLE, "Tick or click a subsidiary first.")
        listed = "\n".join(names[:15])
        if not self.confirm(f"Remove {len(names)} subsidiary(ies)?\n\n{listed}\n\nThey disappear from every page. "
                            "No file is deleted, and Restore removed brings them back."):
            return

        def work():
            for name in names:
                self.core.remove_subsidiary(name)
            self.messages = {}
            self.load_subs()
        self.guard(work)

    def restore_subs(self):
        if not self.core:
            return
        names = [r[0] for r in self.core.db.execute("SELECT name FROM subsidiaries WHERE removed=1 ORDER BY name")]
        if not names:
            return QMessageBox.information(self, APP_TITLE, "No subsidiary has been removed.")
        name, ok = QInputDialog.getItem(self, "Restore subsidiary", "Removed subsidiary", names, 0, False)
        if ok:
            self.guard(lambda: self.core.restore_subsidiary(name))
            self.refresh()

    # ---- email
    def page_mail(self):
        self.sender_label = QLabel()
        self.sender_label.setWordWrap(True)
        self.etmail = make_table(["Subsidiary", "Type", "Serial #", "Value", "Status", "To", "CC", "Last emailed"], 5)
        header = self.etmail.horizontalHeader()  # addresses stay readable; scroll sideways on small screens
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.etmail.cellDoubleClicked.connect(lambda r, c: self.edit_recipients([self.etmail.item(r, 0).text()]))
        self.etmail.setMinimumHeight(110)
        self.mail_subject, self.mail_body = QLineEdit(), QPlainTextEdit()
        self.mail_body.setFixedHeight(96)
        self.mail_subject.setText(DEFAULTS["mail_subject"])
        self.mail_body.setPlainText(DEFAULTS["mail_body"])
        self.attach_schedule = QCheckBox("Attach the Excel schedule with the PDF")
        self.attach_schedule.setChecked(True)
        self.separate = QCheckBox("Separate email for each debit note (otherwise one per subsidiary)")
        words = QLabel("Wording may use {subsidiary} {month} {billing} {details} {serial} {sender}")
        words.setWordWrap(True)
        return self.page(section("Debit notes to send", self.sender_label, self.etmail),
                         section("Message", labelled("Subject", self.mail_subject), self.mail_body, words,
                                 [self.attach_schedule, self.separate]), [
                             button("Select all / none", lambda: toggle_all(self.etmail)),
                             button("Send selected", self.send_mails), button("Preview", lambda: self.preview_mails()),
                             button("Save as Outlook draft", lambda: self.send_mails(draft=True)),
                             button("Set To / CC", self.edit_recipients),
                             button("Email account", self.link_account),
                             button("Save wording", self.save_wording)])

    def load_wording(self):
        self.mail_subject.setText(self.core.get("mail_subject"))
        self.mail_body.setPlainText(self.core.get("mail_body"))
        self.remind_subject.setText(self.core.get("reminder_subject"))
        self.remind_body.setPlainText(self.core.get("reminder_body"))

    def save_wording(self):
        if not self.core:
            return
        self.core.put("mail_subject", self.mail_subject.text().strip() or DEFAULTS["mail_subject"])
        self.core.put("mail_body", self.mail_body.toPlainText().strip() or DEFAULTS["mail_body"])
        self.load_wording()
        QMessageBox.information(self, APP_TITLE, "Wording saved for the team.")

    def load_mail(self):
        core, period, table = self.core, self.period, self.etmail
        cfg = load_mail_config()
        self.sender_label.setText(f"Sending from: {cfg['address']}  ({cfg['method']})" if cfg.get("address") else
                                  "No sender email linked yet. Click Email account.")
        key = lambda r: (table.item(r, 0).text(), table.item(r, 1).text())
        keep = {key(r) for r in checked(table)}
        current = key(table.currentRow()) if table.currentRow() >= 0 else None
        rows = [r for r in core.note_rows(period) if r.get("number")]
        table.setRowCount(0)
        table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            note = core.note(period, row["sub"], row["category"])
            currency, value = core.note_value(note)
            to, cc = core.recipients(row["sub"])
            values = [row["sub"], row["category"], row["number"], f"{currency} {core.money(value, currency)}",
                      row["status"], to or "Not set", cc, core.emailed(period, row["sub"], row["number"])]
            set_row(table, i, values, check=(row["sub"], row["category"]) in keep, status_col=4)
            if (row["sub"], row["category"]) == current:
                table.selectRow(i)

    def link_account(self):
        dialog = MailAccountDialog(self, self.smtp_password)
        if dialog.exec_():
            self.smtp_password = dialog.password.text()
            if self.core:
                self.refresh()

    def edit_recipients(self, subs=None):
        if subs is None:
            subs = list(dict.fromkeys(self.etmail.item(r, 0).text() for r in targets(self.etmail)))
        if not self.core or not subs:
            return QMessageBox.information(self, APP_TITLE, "Tick or click a debit note first. To and CC can also be "
                                           "entered on the Subsidiaries page.")
        if RecipientsDialog(self, self.core, subs).exec_():
            self.refresh()

    def chosen_mails(self):
        """The emails for the ticked (or highlighted) rows, or None if nothing can be built."""
        keys = [(self.etmail.item(r, 0).text(), self.etmail.item(r, 1).text()) for r in targets(self.etmail)]
        if not self.core or not keys:
            QMessageBox.information(self, APP_TITLE, "Tick or click the debit note(s) to email.")
            return None
        cfg = load_mail_config()
        built = self.guard(lambda: self.core.build_mails(
            self.period, keys, cfg.get("name") or cfg.get("address", ""), self.attach_schedule.isChecked(),
            self.separate.isChecked(), self.mail_subject.text(), self.mail_body.toPlainText()))
        if built and not built[0]:
            QMessageBox.information(self, APP_TITLE, "Nothing to send.\n\n" + "\n".join(built[1][:15]))
            return None
        return built

    def preview_mails(self, built=None):
        built = built or self.chosen_mails()
        if not built:
            return
        mails, problems = built
        text = "\n\n".join(
            f"To: {'; '.join(m['to'])}\nCC: {'; '.join(m['cc'])}\nSubject: {m['subject']}\nAttachments: "
            f"{', '.join(Path(f).name for f in m['files'])}\n\n{m['body']}\n\n{'-' * 60}" for m in mails)
        if problems:
            text = "NOT INCLUDED:\n" + "\n".join(problems) + "\n\n" + text
        dialog = QDialog(self)
        dialog.setWindowTitle("Preview")
        dialog.resize(700, 520)
        box = QVBoxLayout(dialog)
        view = QPlainTextEdit()
        view.setPlainText(text)
        view.setReadOnly(True)
        box.addWidget(view)
        box.addWidget(button("Close", dialog.accept))
        dialog.exec_()

    def send_mails(self, draft=False):
        cfg = load_mail_config()
        if not cfg.get("address"):
            QMessageBox.information(self, APP_TITLE, "Link your email account first.")
            return self.link_account()
        if draft and cfg.get("method") != OUTLOOK:
            return QMessageBox.information(self, APP_TITLE, "Drafts need Outlook. Use Preview to check the email.")
        built = self.chosen_mails()
        if not built:
            return
        period = self.period

        def note(m):
            again = any(self.core.emailed(period, m["sub"], number) for _, number in m["notes"])
            return "  [ALREADY EMAILED]" if again else ""
        self.deliver(*built, cfg, draft, note, lambda m: self.core.record_mail(period, m, cfg["address"]), self.etmail)

    def deliver(self, mails, problems, cfg, draft, remark, record, table):
        """Confirm, then send (or save as drafts) the prepared emails and record each one that went out."""
        lines = []
        for m in mails:
            lines.append(f"{m['sub']}: {'; '.join(m['to'])}" + (f" (CC {'; '.join(m['cc'])})" if m["cc"] else "")
                         + f" - {len(m['files'])} attachment(s)" + remark(m))
        text = (f"{'Save as draft' if draft else 'Send'} {len(mails)} email(s) from {cfg['address']}?\n\n"
                + "\n".join(lines[:15]) + (f"\n... and {len(lines) - 15} more" if len(lines) > 15 else ""))
        if problems:
            text += "\n\nNot included:\n" + "\n".join(problems[:8])
        if not self.confirm(text):
            return
        password = ""
        if cfg["method"] == GMAIL or (cfg["method"] == SMTP and cfg["security"] != SECURITY[2]):
            password = unprotect(cfg.get("password", "")) or self.smtp_password
            if not password:
                password, ok = QInputDialog.getText(self, "Email password", f"Password for {cfg['address']}",
                                                    QLineEdit.EchoMode.Password)
                if not ok:
                    return
        done, failures = 0, []

        def work():
            nonlocal done
            sender = OutlookSender(cfg) if cfg["method"] == OUTLOOK else SmtpSender(cfg, password)
            with sender:
                for mail in mails:
                    QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
                    try:
                        warning = sender.send(mail, draft)
                    except Exception as exc:
                        traceback.print_exc()
                        failures.append(f"{mail['sub']}: {exc}")
                        continue
                    done += 1
                    if warning:
                        failures.append(f"{mail['sub']}: {warning}")
                    if draft:
                        self.core.log("Email draft saved", mail["sub"])
                    else:
                        record(mail)
            self.smtp_password = password
            return True
        finished = self.guard(work)
        for r in range(table.rowCount()):
            table.item(r, 0).setCheckState(Qt.CheckState.Unchecked)
        table.clearSelection()
        self.refresh()
        if finished:
            QMessageBox.information(self, APP_TITLE, f"{'Drafts saved' if draft else 'Emails sent'}: {done} of "
                                    f"{len(mails)}.\n" + "\n".join((failures + problems)[:15]))

    # ---- reminders
    def page_reminders(self):
        self.remind_sender = QLabel()
        self.remind_sender.setWordWrap(True)
        self.remind_filter = QComboBox()
        for text, value in (("All outstanding", "all"), ("Awaiting confirmation", "confirmation"),
                            ("Awaiting settlement", "settlement")):
            self.remind_filter.addItem(text, value)
        self.remind_filter.currentIndexChanged.connect(self.refresh)
        self.due_table = make_table(["Subsidiary", "Month", "Type", "Serial #", "Value", "Sent on", "Days",
                                  "Confirmation", "Settlement", "Mode", "Reminders", "Last reminder", "To"], 0)
        self.due_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.due_table.horizontalHeader().setStretchLastSection(True)
        self.due_table.setMinimumHeight(130)
        self.remind_subject, self.remind_body = QLineEdit(), QPlainTextEdit()
        self.remind_body.setFixedHeight(96)
        self.remind_subject.setText(DEFAULTS["reminder_subject"])
        self.remind_body.setPlainText(DEFAULTS["reminder_body"])
        self.remind_schedule = QCheckBox("Attach the PDF and Excel schedule again (PDF only if unticked)")
        self.remind_schedule.setChecked(True)
        words = QLabel("Wording may use {subsidiary} {month} {billing} {details} {serial} {sender}. "
                       "All months are listed, whatever month is selected above.")
        words.setWordWrap(True)
        return self.page(
            section("Waiting for confirmation or payment", self.remind_sender,
                    [labelled("Show", self.remind_filter)], self.due_table),
            section("Reminder message", labelled("Subject", self.remind_subject), self.remind_body, words,
                    self.remind_schedule), [
                button("Select all / none", lambda: toggle_all(self.due_table)),
                button("Send reminder", self.send_reminders),
                button("Preview", lambda: self.preview_mails(self.chosen_reminders())),
                button("Save as Outlook draft", lambda: self.send_reminders(draft=True)),
                button("Set To / CC", self.reminder_recipients),
                button("Save wording", self.save_reminder_wording)])

    def load_reminders(self):
        core, table = self.core, self.due_table
        cfg = load_mail_config()
        self.remind_sender.setText(f"Sending from: {cfg['address']}  ({cfg['method']})" if cfg.get("address") else
                                   "No sender email linked yet. Link it on the Send Email page.")
        key = lambda r: table.item(r, 0).data(Qt.ItemDataRole.UserRole)
        keep = {tuple(key(r)) for r in checked(table)}
        chosen = {tuple(key(i.row())) for i in table.selectionModel().selectedRows()}
        rows = core.outstanding(self.remind_filter.currentData())
        table.setRowCount(0)
        table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            note_key = (r["period"], r["sub"], r["category"])
            values = [r["sub"], plabel(r["period"]), r["category"], r["number"], r["value"], r["sent"] or "-",
                      "-" if r["days"] is None else r["days"], r["confirmed"], r["settled"],
                      r["mode"] or "Not selected", r["reminders"], r["last"] or "-",
                      core.recipients(r["sub"])[0] or "Not set"]
            set_row(table, i, values, check=note_key in keep)
            table.item(i, 0).setData(Qt.ItemDataRole.UserRole, list(note_key))
            for col in (7, 8):
                colour = SETTLE_COLOURS.get(values[col])
                if colour:
                    paint(table.item(i, col), colour)
            if note_key in chosen:
                table.selectRow(i)

    def reminder_keys(self):
        return [tuple(self.due_table.item(r, 0).data(Qt.ItemDataRole.UserRole)) for r in targets(self.due_table)]

    def chosen_reminders(self):
        keys = self.reminder_keys()
        if not self.core or not keys:
            QMessageBox.information(self, APP_TITLE, "Tick or click the debit note(s) to remind about.")
            return None
        cfg = load_mail_config()
        built = self.guard(lambda: self.core.build_reminders(
            keys, cfg.get("name") or cfg.get("address", ""), self.remind_schedule.isChecked(),
            self.remind_subject.text(), self.remind_body.toPlainText()))
        if built and not built[0]:
            QMessageBox.information(self, APP_TITLE, "Nothing to send.\n\n" + "\n".join(built[1][:15]))
            return None
        return built

    def send_reminders(self, draft=False):
        cfg = load_mail_config()
        if not cfg.get("address"):
            QMessageBox.information(self, APP_TITLE, "Link your email account first.")
            return self.link_account()
        if draft and cfg.get("method") != OUTLOOK:
            return QMessageBox.information(self, APP_TITLE, "Drafts need Outlook. Use Preview to check the email.")
        built = self.chosen_reminders()
        if not built:
            return
        today = date.today().isoformat()

        def remark(m):
            already = any(self.core.db.execute(
                "SELECT 1 FROM mails WHERE period=? AND sub=? AND number=? AND kind='reminder' AND at>=?",
                (period, m["sub"], number, today)).fetchone() for period, _, number in m["notes"])
            return "  [ALREADY REMINDED TODAY]" if already else ""
        self.deliver(*built, cfg, draft, remark, lambda m: self.core.record_reminder(m, cfg["address"]), self.due_table)

    def reminder_recipients(self):
        subs = list(dict.fromkeys(key[1] for key in self.reminder_keys()))
        if not self.core or not subs:
            return QMessageBox.information(self, APP_TITLE, "Tick or click a debit note first.")
        if RecipientsDialog(self, self.core, subs).exec_():
            self.refresh()

    def save_reminder_wording(self):
        if not self.core:
            return
        self.core.put("reminder_subject", self.remind_subject.text().strip() or DEFAULTS["reminder_subject"])
        self.core.put("reminder_body", self.remind_body.toPlainText().strip() or DEFAULTS["reminder_body"])
        self.load_wording()
        QMessageBox.information(self, APP_TITLE, "Wording saved for the team.")

    def page_settings(self):
        inner = QWidget()
        column = QVBoxLayout(inner)

        def group(title):
            box = QGroupBox(title)
            form = QFormLayout(box)
            column.addWidget(box)
            return form

        self.folder_edits, self.fields = {}, {}
        form = group("Folders")
        for key, label in (("input", "Statement of Account folder"), ("output", "Output folder"),
                           ("master", "Master file folder")):
            edit = QLineEdit(self.folders.get(key, ""))
            row = QHBoxLayout()
            row.addWidget(edit)
            row.addWidget(button("Browse", lambda e=edit: self.browse(e)))
            form.addRow(label, row)
            self.folder_edits[key] = edit
        form = group("Word letterhead / debit note format")
        self.template_edit = QLineEdit(load_ui().get("template_folder", ""))
        self.template_edit.setPlaceholderText("Optional: leave empty to use the built-in layout")
        self.template_edit.editingFinished.connect(self.apply_template_folder)
        row = QHBoxLayout()
        row.addWidget(self.template_edit)
        row.addWidget(button("Browse", self.browse_template))
        row.addWidget(button("Clear", lambda: self.use_template_folder("")))
        form.addRow("Format folder", row)
        self.template_info = QLabel()
        self.template_info.setWordWrap(True)
        form.addRow(self.template_info)
        form.addRow(button("Create sample format in this folder", self.create_sample_format))
        self.show_formats()
        groups = (
            ("Debit note", {"letterhead": "Letterhead", "billing_party": "Billing Party name",
                            "desc_others": "Debit note line (Others)", "desc_payroll": "Debit note line (Payroll)"}),
            ("Currency and bank", {"currency": "Statement currency",
                                   "other_accounts": "Accounts in other currencies (USD=..., EUR=...)",
                                   "bank_name": "Bank name", "swift": "Swift ID", "account_no": "Account number"}),
            ("Statement rules", {"payroll_keywords": "Payroll keywords",
                                 "payment_keywords": "Payment keywords (credits to exclude)",
                                 "ignore_below": "Ignore amounts below"}))
        for title, labels in groups:
            form = group(title)
            for key, label in labels.items():
                self.fields[key] = CurrencyBox() if key == "currency" else QLineEdit()
                self.fields[key].setText(DEFAULTS[key])
                form.addRow(label, self.fields[key])
        form = group("Email")
        form.addRow("Outlook, Gmail or other mail server",
                    button("Link sender email account", self.link_account))
        form = group("Users and sign-in")
        self.users_table = make_table(["User", "Role", "Added"], 0)
        self.users_table.setMinimumHeight(110)
        self.users_table.setMaximumHeight(170)
        form.addRow(self.users_table)
        bar_users = FlowLayout()
        for text, action in (("Add user", self.add_user), ("Reset password", self.reset_password),
                             ("Make administrator / user", self.change_role), ("Remove user", self.remove_user),
                             ("Change my password", self.change_my_password)):
            bar_users.addWidget(button(text, action))
        form.addRow(bar_users)
        column.addWidget(button("Save settings", self.save_settings))
        column.addStretch()
        return inner

    def browse_template(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder with your Word letterhead or debit note format",
                                                  self.template_edit.text())
        if folder:
            self.use_template_folder(folder)

    def use_template_folder(self, folder):
        self.template_edit.setText(folder)
        self.apply_template_folder()

    def apply_template_folder(self):
        folder = self.template_edit.text().strip()
        if folder != load_ui().get("template_folder", "") and (not folder or Path(folder).is_dir()):
            self.guard(lambda: save_ui(template_folder=folder))
        self.show_formats()

    def show_formats(self):
        folder = self.template_edit.text().strip()
        help_text = ("Keep your Word letterhead or debit note format here (.docx, .doc or .dotx). A file named after "
                     "a subsidiary is used for that subsidiary, a file with 'Payroll' in its name for payroll notes, "
                     "and otherwise the general file.")
        if not folder:
            found = "No folder linked: the built-in layout is used."
        elif not Path(folder).is_dir():
            found = "This folder does not exist."
        else:
            names = [p.name for p in sorted(Path(folder).iterdir()) if p.suffix.lower() in TEMPLATE_TYPES
                     and not p.name.startswith(("~$", "."))]
            found = "Formats found: " + (", ".join(names) if names else "none")
        self.template_info.setText(f"{help_text}\n{found}")

    def create_sample_format(self):
        folder = self.template_edit.text().strip()
        if not folder or not Path(folder).is_dir():
            return QMessageBox.information(self, APP_TITLE, "Choose the format folder first.")
        target = Path(folder) / "Debit Note Default.docx"
        if target.exists():
            return QMessageBox.information(self, APP_TITLE, f"{target.name} is already there. Open it in Word to "
                                           "change it.")

        def work():
            letterhead = self.fields["letterhead"].text().strip()
            build_note(target, {name: f"{{{{{name}}}}}" for name in PLACEHOLDERS}, None, letterhead)
            self.show_formats()
            open_path(target)
            QMessageBox.information(self, APP_TITLE, f"Created {target.name}.\n\nAdd your logo and wording in Word. "
                                    "Keep the words in {{ }}: they are filled in for each debit note.")
        self.guard(work)

    def browse(self, edit):
        folder = QFileDialog.getExistingDirectory(self, "Select folder", edit.text())
        if folder:
            edit.setText(folder)
            self.apply_folders()

    def apply_folders(self):
        """Start using the chosen folders at once, without waiting for 'Save settings'."""
        folders = {k: e.text().strip() for k, e in self.folder_edits.items()}
        if folders == self.folders or not all(v and Path(v).is_dir() for v in folders.values()):
            return
        typed = {k: e.text().strip() for k, e in self.fields.items()} if self.core is None else {}
        self.folders, self.core, self.groups, self.messages = folders, None, {}, {}

        def work():
            CONFIG.write_text(json.dumps(folders), encoding="utf-8")
            self.open_core()
            for key, value in typed.items():  # settings typed before the folders were chosen
                if value != DEFAULTS[key]:
                    self.core.put(key, value)
                    self.fields[key].setText(value)
                    if key == "billing_party":
                        self.billing.setText(value)
            self.refresh()
        self.guard(work)

    def save_settings(self):
        self.apply_template_folder()
        folders = {k: e.text().strip() for k, e in self.folder_edits.items()}
        if not all(v and Path(v).is_dir() for v in folders.values()):
            return QMessageBox.warning(self, APP_TITLE, "Select three existing folders.")
        values = {k: e.text().strip() for k, e in self.fields.items()}
        first_time = self.core is None
        self.folders, self.groups = folders, {}

        def work():
            CONFIG.write_text(json.dumps(folders), encoding="utf-8")
            self.open_core()
            for key, value in values.items():
                # on first use, untouched defaults must not overwrite settings already stored by the team
                if not first_time or value != DEFAULTS[key]:
                    self.core.put(key, value)
                    self.fields[key].setText(value)
            self.billing.setText(self.core.get("billing_party"))
            self.note_currency.setText(self.core.get("currency"))
            self.currency_changed()
            self.messages = {}
            QMessageBox.information(self, APP_TITLE, "Settings saved.")
        self.guard(work)

    # ---- backup
    def page_backup(self):
        self.backup_edit = QLineEdit()
        self.backup_edit.editingFinished.connect(self.save_backup_folder)
        row = QHBoxLayout()
        row.addWidget(self.backup_edit)
        folder = QWidget()
        folder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button("Browse", self.browse_backup))
        row.addWidget(button("Use default", lambda: self.use_backup_folder("")))
        self.backup_months = QListWidget()
        self.backup_months.setMinimumHeight(120)
        self.backup_status = QLabel()
        self.backup_status.setWordWrap(True)
        self.backup_table = make_table(["Taken", "Type", "Size", "File"], 3)
        self.backup_table.setMinimumHeight(120)
        note = QLabel("A backup is one zip file with the database, the master files and the Word, PDF and Excel files "
                      "of the debit notes. Tick the months for a partial backup, or take a full backup (which also "
                      "includes the statements and the recycle folder). Keep a copy on another drive.")
        note.setWordWrap(True)
        clear_note = QLabel("Starts the application again from empty: transactions, debit notes, email history, "
                            "settlement records, the recycle bin and the activity log are removed from the database. "
                            "A full backup is taken first. Files already saved in your folders are not deleted.")
        clear_note.setWordWrap(True)
        return self.page(
            section("Backup folder", labelled("Save backups in", folder),
                    QLabel("Each person can choose their own folder. The default is inside the master folder.")),
            section("Back up now", note, self.backup_months),
            [button("Back up selected months", self.backup_selected), button("Full backup", self.backup_full),
             button("Select all / none months", self.toggle_backup_months), button("Open backup folder", self.open_backups)],
            section("Clear the database", clear_note), [button("Clear database", self.clear_database)],
            section("Automatic backup", self.backup_status),
            section("Backups in this folder", self.backup_table))

    def toggle_backup_months(self):
        items = [self.backup_months.item(i) for i in range(self.backup_months.count())]
        state = Qt.CheckState.Unchecked if all(i.checkState() == Qt.CheckState.Checked for i in items) \
            else Qt.CheckState.Checked
        for i in items:
            i.setCheckState(state)

    def browse_backup(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder for backups", self.backup_edit.text())
        if folder:
            self.use_backup_folder(folder)

    def use_backup_folder(self, folder):
        self.backup_edit.setText(folder)
        self.save_backup_folder()

    def save_backup_folder(self):
        folder = self.backup_edit.text().strip()
        if folder != load_ui().get("backup_folder", "") and self.core and (not folder or Path(folder).parent.exists()):
            self.guard(lambda: save_ui(backup_folder=folder))
        self.load_backup()

    def load_backup(self):
        core = self.core
        if not core:
            return
        folder = core.backup_folder()
        if not self.backup_edit.hasFocus():
            self.backup_edit.setText(load_ui().get("backup_folder", ""))
            self.backup_edit.setPlaceholderText(f"Default: {folder}")
        ticked = {self.backup_months.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.backup_months.count())
                  if self.backup_months.item(i).checkState() == Qt.CheckState.Checked}
        self.backup_months.clear()
        for p in reversed(core.backup_periods()):
            item = QListWidgetItem(plabel(p))
            item.setData(Qt.ItemDataRole.UserRole, p)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if p in ticked else Qt.CheckState.Unchecked)
            self.backup_months.addItem(item)
        label, end = core.half_year()
        last = core.get("auto_backup_last")
        year = int(label[:4])
        following = date(year, 12, 31) if label.endswith("H1") else date(year + 1, 6, 30)
        if core.auto_backup_due():
            when = "A backup is due now and will be taken when the application is opened (or within the hour)."
        else:
            when = f"Next automatic backup: {following:%d %B %Y}."
        self.backup_status.setText("A full backup is taken automatically at the end of every six months (30 June and "
                                   "31 December) the first time the application is opened afterwards, and a message "
                                   f"tells you.\nLast automatic backup: {last or 'none yet'}.   {when}")
        files = core.backups(folder)
        self.backup_table.setRowCount(0)
        self.backup_table.setRowCount(len(files))
        for i, f in enumerate(files):
            kind = "Automatic" if "Automatic" in f.name else "Full" if "Full" in f.name else "Selected months"
            size = f.stat().st_size
            set_row(self.backup_table, i, [f"{datetime.fromtimestamp(f.stat().st_mtime):%d-%b-%Y %H:%M}", kind,
                                           f"{size / 1048576:,.1f} MB" if size >= 1048576 else f"{size / 1024:,.0f} KB",
                                           f.name])

    def run_backup(self, periods):
        core = self.core
        target = self.guard(lambda: core.backup(core.backup_folder(), periods))
        self.load_backup()
        if target:
            QMessageBox.information(self, APP_TITLE, f"Backup saved:\n{target}")
        return target

    def backup_selected(self):
        periods = [self.backup_months.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.backup_months.count())
                   if self.backup_months.item(i).checkState() == Qt.CheckState.Checked]
        if not self.core or not periods:
            return QMessageBox.information(self, APP_TITLE, "Tick the months to back up first.")
        self.run_backup(periods)

    def backup_full(self):
        if self.core:
            self.run_backup(None)

    def clear_database(self):
        core = self.core
        if not core or not self.need_admin():
            return
        box = QDialog(self)
        box.setWindowTitle("Clear the database")
        layout = QVBoxLayout(box)
        text = QLabel("This removes all transactions, debit notes, email history, settlement records, the recycle bin "
                      "and the activity log from the database.\n\n"
                      "A full backup is taken first, so it can be recovered from the backup file.\n\n"
                      "Your Word, PDF, Excel and master files in the folders are NOT deleted, but master files are "
                      "written again from the database, and new debit notes can reuse old serial numbers and "
                      "overwrite files of the same name. Move or rename old files first if you want to keep them.")
        text.setWordWrap(True)
        text.setMinimumWidth(460)
        everything = QCheckBox("Also remove the subsidiaries list, email addresses and settings")
        confirm = QLineEdit()
        confirm.setPlaceholderText("Type CLEAR to confirm")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Back up and clear")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        confirm.textChanged.connect(lambda t: buttons.button(QDialogButtonBox.StandardButton.Ok)
                                    .setEnabled(t.strip() == "CLEAR"))
        buttons.accepted.connect(box.accept)
        buttons.rejected.connect(box.reject)
        for item in (text, everything, confirm, buttons):
            layout.addWidget(item)
        if not box.exec_():
            return
        done = []
        saved = self.guard(lambda: done.append(core.clear_database(everything.isChecked())) or True)
        self.refresh()
        if saved:
            QMessageBox.information(self, APP_TITLE, "The database is now empty."
                                    + (f"\n\nBackup saved:\n{done[0]}" if done[0] else ""))

    def open_backups(self):
        if self.core:
            folder = self.core.backup_folder()
            folder.mkdir(parents=True, exist_ok=True)
            open_path(folder)

    def check_backup_due(self):
        """Take the six-monthly backup when it is due and tell the accountant."""
        if not self.core:
            return
        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                done = self.core.run_auto_backup()
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:
            traceback.print_exc()
            return QMessageBox.warning(self, APP_TITLE, "The automatic six-monthly backup could not be taken:\n\n"
                                       f"{exc}\n\nCheck the backup folder on the Backup page. It will be tried again.")
        if done:
            QMessageBox.information(self, APP_TITLE, f"The automatic six-monthly backup for {done[0]} has been taken.\n\n"
                                    f"Saved to:\n{done[1]}\n\nKeep a copy on another drive or in cloud storage.")
            if self.stack.currentIndex() == 9:
                self.load_backup()

    def page_log(self):
        self.ltable = make_table(["Time", "Action", "Detail", "User"], 2)
        return self.page(section("Recent activity", self.ltable), [button("Clear log", self.clear_log)])

    def clear_log(self):
        if not self.core or not self.ltable.rowCount():
            return QMessageBox.information(self, APP_TITLE, "The activity log is already empty.")
        if QMessageBox.question(self, APP_TITLE, "Clear the whole activity log? This cannot be undone.\n\n"
                                "Debit notes, files and master files are not affected.") \
                != QMessageBox.StandardButton.Yes:
            return

        def work():
            with self.core.db:
                self.core.db.execute("DELETE FROM audit")
            self.load_log()
        self.guard(work)

    def load_log(self):
        rows = self.core.db.execute("SELECT * FROM audit ORDER BY rowid DESC LIMIT 500").fetchall()
        self.ltable.setRowCount(len(rows))
        for i, r in enumerate(rows):
            set_row(self.ltable, i, list(r))


# ------------------------------------------------------------------ self test
def selftest():
    with tempfile.TemporaryDirectory() as tmp:
        folders = {k: str(Path(tmp) / k) for k in ("input", "output", "master")}
        core = Core(folders)
        statement = Path(folders["input"]) / "Statement Nov 2026.csv"
        statement.write_text(
            "Account : 1 Affiliate Rec  Kuwait\nDate,Reference,Description,Debit,Credit\n"
            "02/11/2026,1,Airline ticket,1795,0\n09/11/2026,2,Accrual against PO 5,500,0\n"
            "09/11/2026,2,Invoice Acme,500,0\n10/11/2026,2,Accrual against PO 5,0,500\n"
            "22/11/2026,3,Group Payroll Nov 2026,48175,0\n30/11/2026,4,=rounding,0.001,0\n", encoding="utf-8")
        groups, errors = core.scan()
        assert not errors and list(groups) == ["Kuwait"], (groups, errors)
        assert core.update_master(groups, ["Kuwait"], "2026-11") == {"Kuwait": "Updated"}
        core.update_master(groups, ["Kuwait"], "2026-11")  # running twice must not duplicate rows
        sheet = openpyxl.load_workbook(core.master_path("Kuwait"))["Kuwait"]
        assert [(sheet.cell(r, 4).value, sheet.cell(r, 5).value) for r in (7, 8, 9)] == [
            ("Other expenses", 1795), ("Other expenses", 500), ("Payroll", 48175)]
        assert sheet.cell(10, 3).value == "TOTAL"
        assert [r["amount"] for r in core.note_rows("2026-11")] == [2295, 48175]
        for category in CATS:
            core.generate("Kuwait", category, "2026-11", date(2026, 11, 29))
            core.approve("2026-11", "Kuwait", category)
            note = core.note("2026-11", "Kuwait", category)
            assert all(Path(note[k]).stat().st_size for k in ("docx", "xlsx", "pdf")), category
        # a late November item and a December item: both go on the December note, nothing is billed twice
        statement.write_text(statement.read_text(encoding="utf-8") +
                             "28/11/2026,5,Late taxi,25,0\n05/12/2026,6,December hotel,300,0\n", encoding="utf-8")
        assert core.update_master(core.scan()[0], ["Kuwait"], "2026-12") == {"Kuwait": "Updated"}
        assert [r["amount"] for r in core.note_rows("2026-12")] == [325]
        assert [r["amount"] for r in core.note_rows("2026-11")] == [2295, 48175]
        core.put("other_accounts", "USD=123")
        core.generate("Kuwait", "Others", "2026-12", date(2026, 12, 31), "USD", 3.25)
        assert core.note_value(core.note("2026-12", "Kuwait", "Others")) == ("USD", 1056.25)
        state = core.subsidiary_status("2026-12", core.scan()[0])
        assert [(x["sub"], x["statement"], x["stage"]) for x in state] == [("Kuwait", "Received", "Awaiting approval")], state
        core.set_recipients("Kuwait", "a@x.com; b@x.com", "c@x.com")
        mails, problems = core.build_mails("2026-11", [("Kuwait", c) for c in CATS], "Me")
        assert not problems and len(mails) == 1 and len(mails[0]["files"]) == 4, (mails, problems)
        core.remove_subsidiary("Kuwait")
        assert not core.note_rows("2026-11") and not core.scan()[0]
        core.restore_subsidiary("Kuwait")
        core.delete_note("2026-11", "Kuwait", "Others")  # to the bin, files kept
        word = Path(core.recycled()[0]["docx"])
        assert core.note("2026-11", "Kuwait", "Others") is None and word.exists()
        core.restore_note(core.recycled()[0]["id"])
        assert core.note("2026-11", "Kuwait", "Others") and not core.recycled()
        core.delete_note("2026-11", "Kuwait", "Others")
        core.purge_note(core.recycled()[0]["id"])
        assert not word.exists() and not core.recycled()
        assert [safe_name(x) for x in ("CON", "a<b>:c", "x. . ", "com1.txt", "")] == \
            ["_CON", "a b c", "x", "_com1.txt", "Unnamed"]
        assert len(safe_name("y" * 300)) == 100
        assert [folder_month(x) for x in ("Nov-26", "November 2026", "2026-11", "11.2026", "Input")] == \
            [(2026, 11)] * 4 + [None]
        assert name_prefix("Jordan_Sample statement Oct-26 - Nov-26 - Copy") == "Jordan" and not name_prefix("Kuwait SOA")
        core.db.close()
    print("Self test passed.")


def reset_admin():
    """For a forgotten administrator password: run 'python DMS.py --reset-admin' on a PC that can open the folders."""
    import getpass
    folders = json.loads(CONFIG.read_text(encoding="utf-8"))
    core = Core(folders)
    name = input("Administrator user name (new or existing): ").strip()
    password = getpass.getpass("New password (6 or more characters): ")
    if password != getpass.getpass("Repeat password: "):
        return print("The passwords are not the same.")
    if core.db.execute("SELECT 1 FROM users WHERE name=?", (name,)).fetchone():
        core.set_password(name, password)
        core.set_role(name, ROLES[0])
    else:
        core.add_user(name, password, ROLES[0])
    core.log("Administrator reset", name)
    print("Done. You can sign in now.")


def main():
    if "--reset-admin" in sys.argv:
        return reset_admin()
    if "--selftest" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # sharp text and correct sizes on Windows screens set to 125% or 150%
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_theme(app, load_theme())
    if "--selftest" in sys.argv:
        return selftest()
    window = Window()
    window.require_login = True
    if window.core and not window.sign_in():
        return 0
    sys.excepthook = lambda t, v, tb: (traceback.print_exception(t, v, tb),
                                       QMessageBox.critical(window, APP_TITLE, str(v)))
    window.showMaximized()
    QTimer.singleShot(1500, window.check_backup_due)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
