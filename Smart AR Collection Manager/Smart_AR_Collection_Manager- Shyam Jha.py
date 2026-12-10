"""
Smart AR Collection Manager | Offline desktop application | Python 3.10+

Windows setup (run once in Command Prompt):
    py -m pip install "pandas>=2.2,<3" "openpyxl>=3.1,<4" "xlrd>=2.0.1,<3" "Pillow>=10,<14"

Run:
    py Smart_AR_Collection_Manager.py

Build an EXE on Windows:
    py -m pip install "pyinstaller>=6,<7"
    py -m PyInstaller --noconfirm --clean --onefile --windowed --hidden-import openpyxl --hidden-import xlrd Smart_AR_Collection_Manager.py

Tkinter with ttk ships with standard Windows Python installations and
can be packaged with PyInstaller. The app works offline after setup.

Start in Settings to configure company information, reporting buckets and
payment instructions. Open a report with one header row, no subtotals and
text identifiers to preserve leading zeroes. Map the report columns and
apply the report date. Use Reconciliation detail and Data Quality to review
the results. Select customer rows on the current Customer-wise Ageing page
with Ctrl or Shift before using the selected-customer statement option.

Balances and thresholds are evaluated separately per currency. Credits and
suspected duplicates are retained. Rows with invalid dates remain in the
Unknown age bucket, and invalid amounts block statements until corrected.
Rows without a customer code or name cannot be assigned to a statement.
Overdue selection uses a positive outstanding amount and a valid due date.
Each batch saves in a separate folder with a Statement Index for manual
email. The app creates its local settings and diagnostic log as needed.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
import logging
import os
from pathlib import Path
from queue import Empty, Queue
import re
from tempfile import NamedTemporaryFile, mkdtemp
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError


# Local settings

DEFAULTS = {
    "boundaries": [30, 60, 90, 120],
    "company": "Your Company Name",
    "payment": "",
    "contact": "",
    "logo": "",
    "currency": "",
    "day_first": True,
}
DIRECTORY = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "SmartAR"
CONFIG = DIRECTORY / "settings.json"


def load_settings():
    if not CONFIG.exists():
        return DEFAULTS.copy()
    with CONFIG.open(encoding="utf-8") as file:
        stored = json.load(file)
    if not isinstance(stored, dict):
        raise ValueError("Settings must be a JSON object.")
    settings = DEFAULTS | stored
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ValueError(f"Invalid setting: {key}")
    return settings


def save_settings(settings):
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=DIRECTORY, delete=False, mode="w", encoding="utf-8") as file:
            temporary = Path(file.name)
            json.dump(settings, file, indent=2, ensure_ascii=False)
        temporary.replace(CONFIG)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


# Import, validation and ageing

FIELDS = (
    "Customer Code", "Customer Name", "Business Unit", "Geography/Region",
    "Invoice Number", "Invoice Date", "Due Date", "Currency", "Outstanding Amount",
)
OPTIONAL = {"Due Date", "Currency"}
UNSPECIFIED = "(Unspecified)"
ZERO = Decimal(0)


def read_report(path, sheet=0):
    if Path(path).suffix.lower() == ".csv":
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                return pd.read_csv(path, header=None, dtype=object, keep_default_na=False,
                                   sep=None, engine="python", encoding=encoding,
                                   skip_blank_lines=False)
            except UnicodeDecodeError:
                continue
        raise ValueError("CSV encoding could not be read. Save the file as UTF-8 CSV.")
    engine = "xlrd" if Path(path).suffix.lower() == ".xls" else "openpyxl"
    return pd.read_excel(path, sheet_name=sheet, header=None, dtype=object,
                         keep_default_na=False, engine=engine)


def sheet_names(path):
    if Path(path).suffix.lower() == ".csv":
        return ["CSV"]
    engine = "xlrd" if Path(path).suffix.lower() == ".xls" else "openpyxl"
    with pd.ExcelFile(path, engine=engine) as workbook:
        return workbook.sheet_names


def clean(value):
    return "" if pd.isna(value) else str(value).strip()


def header_labels(frame):
    if frame.empty:
        raise ValueError("The selected sheet is empty.")
    return [f"{index + 1}. {clean(value) or '(Blank header)'}"
            for index, value in enumerate(frame.iloc[0])]


def suggested_mapping(frame):
    aliases = {
        "Business Unit": ("bu", "businessunit"),
        "Geography/Region": ("geography", "region", "geographyregion"),
        "Invoice Number": ("invoiceno", "invoicenumber", "invoice"),
        "Outstanding Amount": ("outstandingamount", "outstanding", "balance", "amount"),
    }

    def key(value):
        return re.sub(r"[^a-z0-9]", "", clean(value).lower())

    headers = [key(value) for value in frame.iloc[0]]
    result = {}
    for field in FIELDS:
        matches = [i for i, header in enumerate(headers)
                   if header in aliases.get(field, (key(field),))]
        if len(matches) == 1:
            result[field] = matches[0]
    return result


def amount(value):
    value = clean(value)
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1].strip()
    if "," in value and not re.fullmatch(
        r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?", value
    ):
        raise ValueError("Invalid thousands separators")
    try:
        number = Decimal(value.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if (not number.is_finite() or abs(number) >= Decimal("1e15")
            or (number and number.adjusted() < -12)
            or len(number.normalize().as_tuple().digits) > 15):
        raise ValueError("Amount exceeds supported spreadsheet precision")
    return number


def parse_date(value, day_first):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    value = clean(value)
    if not value or not re.search(r"\d{4}", value):
        raise ValueError("Enter a date with a four-digit year")
    if re.match(r"^\d{4}-\d\d-\d\d(?:$|[ T])", value):
        return date.fromisoformat(value[:10])
    result = pd.to_datetime(value, dayfirst=day_first, errors="raise")
    if pd.isna(result):
        raise ValueError("Invalid date")
    return result.date()


@dataclass(frozen=True)
class Buckets:
    boundaries: tuple[int, ...]

    def __post_init__(self):
        if (not 1 <= len(self.boundaries) <= 12 or
                any(type(value) is not int or value < 0 for value in self.boundaries) or
                tuple(sorted(set(self.boundaries))) != self.boundaries):
            raise ValueError("Enter 1 to 12 strictly increasing non-negative bucket limits.")

    @property
    def labels(self):
        lower = (0, *(n + 1 for n in self.boundaries[:-1]))
        return ("Future dated", *(f"{a}-{b}" for a, b in zip(lower, self.boundaries)),
                f">{self.boundaries[-1]}", "Unknown age")

    def classify(self, age):
        if age is None:
            return self.labels[-1]
        if age < 0:
            return self.labels[0]
        for i, limit in enumerate(self.boundaries, 1):
            if age <= limit:
                return self.labels[i]
        return self.labels[-2]


@dataclass(frozen=True)
class Invoice:
    source_row: int
    code: str
    name: str
    bu: str
    region: str
    number: str
    issued: date | None
    due: date | None
    currency: str
    balance: Decimal | None
    age: int | None
    bucket: str
    issues: tuple[str, ...]

    @property
    def customer(self):
        return self.code, self.name


@dataclass
class Report:
    rows: list[Invoice]
    source_totals: dict[str, Decimal]
    as_of: date
    buckets: Buckets
    source_count: int


def analyse(frame, mapping, as_of, buckets, default_currency="", day_first=True):
    missing = [field for field in FIELDS if field not in OPTIONAL and field not in mapping]
    if missing:
        raise ValueError("Map these required fields: " + ", ".join(missing))
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Each mapped field must use a different source column.")
    rows = []
    source = defaultdict(lambda: ZERO)
    seen = set()
    for row_number, raw in enumerate(frame.iloc[1:].itertuples(index=False, name=None), 2):
        if not any(map(clean, raw)):
            continue
        values = {field: raw[index] for field, index in mapping.items()}
        code, name, bu, region, number, issued, due, currency, balance = (
            values.get(field, "") for field in FIELDS
        )
        code, name, bu, region, number = map(clean, (code, name, bu, region, number))
        currency = clean(currency).upper() or default_currency.strip().upper() or UNSPECIFIED
        issues = []
        for value, label in ((code, "Blank customer code"), (name, "Blank customer name"),
                             (bu, "Blank BU"), (region, "Blank geography"),
                             (number, "Blank invoice number")):
            if not value:
                issues.append(label)
        try:
            balance = amount(balance)
            source[currency] += balance
        except ValueError:
            balance = None
            issues.append("Invalid or missing amount")
        try:
            issued = parse_date(issued, day_first)
        except (ValueError, TypeError, OverflowError):
            issued = None
            issues.append("Invalid or missing invoice date")
        try:
            due = parse_date(due, day_first) if clean(due) else None
        except (ValueError, TypeError, OverflowError):
            due = None
            issues.append("Invalid due date")
        if issued and due and due < issued:
            issues.append("Due date before invoice date")
            due = None
        identity = (code, name, bu, region, number, issued, due, currency, balance)
        if identity in seen:
            issues.append("Duplicate mapped row retained")
        seen.add(identity)
        age = (as_of - issued).days if issued else None
        if age is not None and age < 0:
            issues.append("Future invoice date")
        rows.append(Invoice(row_number, code, name, bu, region, number, issued, due,
                            currency, balance, age, buckets.classify(age), tuple(issues)))
    names = defaultdict(set)
    for row in rows:
        if row.code and row.name:
            names[row.code].add(row.name)
    if any(len(group) > 1 for group in names.values()):
        rows = [replace(row, issues=(*row.issues, "Customer code has multiple names"))
                if len(names[row.code]) > 1 else row for row in rows]
    if not rows:
        raise ValueError("The selected sheet contains no data rows.")
    return Report(rows, dict(source), as_of, buckets, len(rows))


def ageing(rows, dimensions=()):
    result = {}
    for row in rows:
        key = (*(getattr(row, field) for field in dimensions), row.currency)
        totals = result.setdefault(key, defaultdict(lambda: ZERO))
        if row.balance is not None:
            totals[row.bucket] += row.balance
    return result


def invoice_values(row):
    return (row.number, row.issued, row.due, row.currency, row.balance, row.age, row.bucket,
            "Credit / negative" if row.balance is not None and row.balance < ZERO else "")


# Excel reports and statements

NAVY = "17344E"
EXCEL_TEAL = "007D78"
AMOUNT_FORMAT = '#,##0.00##########;[Red](#,##0.00##########);0.00'
INVOICE_HEADERS = ("Invoice No", "Invoice Date", "Due Date", "Currency", "Amount",
                   "Age (days)", "Bucket", "Flag")


def put(ws, row, col, value):
    if isinstance(value, str):
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
        if len(value) > 32767:
            raise ValueError("An Excel cell exceeds the 32,767-character limit.")
    cell = ws.cell(row, col, value)
    if isinstance(value, str):
        cell.data_type = "s"
    elif isinstance(value, Decimal):
        cell.number_format = AMOUNT_FORMAT
    elif isinstance(value, date):
        cell.number_format = "dd-mmm-yyyy"
    return cell


def banner(ws, row, width, value, color=NAVY, size=14, height=26):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width)
    cell = put(ws, row, 1, value)
    cell.font = Font(name="Calibri", color="FFFFFF", bold=True, size=size)
    cell.fill = PatternFill("solid", fgColor=color)
    cell.alignment = Alignment(vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[row].height = height


def table(ws, start, headers, rows, totals=(), percentages=(), filter_rows=False,
          adjust_width=True):
    widths = [len(str(header)) for header in headers]
    last = start
    for col, value in enumerate(headers, 1):
        cell = put(ws, start, col, value)
        cell.fill = PatternFill("solid", fgColor=EXCEL_TEAL)
        cell.font = Font(name="Calibri", color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[start].height = 29
    last_data = start
    for block, kind in ((rows, "body"), (totals, "total")):
        for values in block:
            last += 1
            for col, value in enumerate(values, 1):
                cell = put(ws, last, col, value)
                if col - 1 in percentages and isinstance(value, Decimal):
                    cell.number_format = "0.0%;[Red](0.0%);0.0%"
                cell.font = Font(name="Calibri", color=NAVY, bold=kind == "total")
                cell.fill = PatternFill("solid", fgColor=(
                    "DCEFED" if kind == "total" else "F1F6FA" if last % 2 == 0 else "FFFFFF"))
                cell.border = Border(bottom=Side(style="hair", color="C7D8E4"))
                sample = f"{value:,.2f}" if isinstance(value, Decimal) else str(value or "")
                widths[col - 1] = max(widths[col - 1], len(sample))
            if kind == "body":
                last_data = last
    for col, width in enumerate(widths, 1):
        if adjust_width:
            ws.column_dimensions[get_column_letter(col)].width = min(62, max(15, width + 4))
    if filter_rows and last_data > start:
        ws.auto_filter.ref = f"A{start}:{get_column_letter(len(headers))}{last_data}"
    return last


def page_setup(ws, landscape=True):
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.print_options.horizontalCentered = True


def save_atomic(book, path):
    path = Path(path)
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".xlsx", delete=False) as handle:
            temp = Path(handle.name)
        book.save(temp)
        temp.replace(path)
    finally:
        book.close()
        if temp is not None:
            temp.unlink(missing_ok=True)


def export_view(path, title, date_as_of, headers, rows, totals=(), percentages=(),
                description="", extra=()):
    book = Workbook()
    ws = book.active
    ws.title = "AR Report"
    width = max(len(headers), 2)
    banner(ws, 1, width, title)
    banner(ws, 2, width, f"As of {date_as_of:%d %b %Y}", EXCEL_TEAL, 11, 21)
    if description:
        banner(ws, 3, width, description, NAVY, 10, 27)
    table(ws, 5, headers, rows, totals, percentages, filter_rows=True)
    page_setup(ws)
    ws.freeze_panes = "A6"
    ws.print_title_rows = "5:5"
    for name, columns, records, grand_totals, ratios in extra:
        sheet = book.create_sheet(name)
        banner(sheet, 1, len(columns), name)
        table(sheet, 3, columns, records, grand_totals, ratios, filter_rows=True)
        page_setup(sheet)
        sheet.freeze_panes = "A4"
        sheet.print_title_rows = "3:3"
    save_atomic(book, path)


def filename_part(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return (value[:65].rstrip(" .") or "Unknown")


def statement(path, customer, rows, report, settings):
    book = Workbook()
    ws = book.active
    ws.title = "Customer Statement"
    banner(ws, 1, 8, settings["company"], NAVY, 16, 32)
    if settings["logo"]:
        logo = Image(settings["logo"])
        ratio = min(120 / logo.width, 45 / logo.height, 1)
        logo.width = int(logo.width * ratio)
        logo.height = int(logo.height * ratio)
        ws.add_image(logo, "G1")
        ws.row_dimensions[1].height = 38
    banner(ws, 2, 8, "Statement of Outstanding Balances", EXCEL_TEAL, 13)
    code, name = customer
    banner(ws, 3, 8, f"{name}  |  Customer code: {code}", NAVY, 11)
    banner(ws, 4, 8, f"Statement date: {report.as_of:%d %b %Y}", NAVY, 11, 22)
    ordered = sorted(rows, key=lambda item: (item.currency, item.issued or date.max, item.number))
    last = table(ws, 6, INVOICE_HEADERS, map(invoice_values, ordered), filter_rows=True)
    ws.freeze_panes = "A7"
    ws.print_title_rows = "6:6"
    banner(ws, last + 2, 8, "Ageing summary by currency", NAVY, 12)
    groups = ageing(rows)
    summary = [(currency, bucket, balances[bucket]) for (currency,), balances in sorted(groups.items())
               for bucket in report.buckets.labels]
    totals = [(currency, "Total outstanding", sum(balances.values(), ZERO))
              for (currency,), balances in sorted(groups.items())]
    last = table(ws, last + 3, ("Currency", "Ageing bucket", "Amount"), summary, totals,
                 adjust_width=False)
    for label, value in (("Payment instructions", settings["payment"]),
                         ("Contact details", settings["contact"]),
                         ("Please ignore if already paid.", "")):
        text = f"{label}: {value}" if value else label
        if value or not label.startswith(("Payment", "Contact")):
            height = min(300, 18 * (sum(max(1, (len(line) + 95) // 96)
                                        for line in text.splitlines()) + 1))
            banner(ws, last + 2, 8, text, NAVY, 10, height)
            last += 2
    page_setup(ws)
    ws.print_area = f"A1:H{last}"
    save_atomic(book, path)


def customers_for(rows, mode, selected=(), threshold=ZERO, overdue_days=0, as_of=None):
    groups = defaultdict(list)
    for row in rows:
        if row.code and row.name:
            groups[row.customer].append(row)
    for customer, items in sorted(groups.items()):
        if mode == "selected" and customer not in selected:
            continue
        if mode == "balance" and not any(sum(group.values(), ZERO) > threshold
                                         for group in ageing(items).values()):
            continue
        if mode == "overdue" and not any(row.balance is not None and row.balance > ZERO
                                        and row.due and (as_of - row.due).days > overdue_days
                                        for row in items):
            continue
        yield customer, items


def batch(folder, groups, report, settings, progress):
    output = Path(mkdtemp(prefix=f"Statements_{report.as_of.isoformat()}_", dir=folder))
    index = []
    used = set()
    successes = failures = 0
    for current, (customer, rows) in enumerate(groups, 1):
        code, name = customer
        base = f"Statement_{filename_part(code)}_{filename_part(name)}_{report.as_of.isoformat()}"
        filename = f"{base}.xlsx"
        suffix = 2
        while filename.casefold() in used:
            filename = f"{base}_{suffix}.xlsx"
            suffix += 1
        used.add(filename.casefold())
        try:
            statement(output / filename, customer, rows, report, settings)
            successes += 1
            status = "Generated"
        except (OSError, ValueError, TypeError, IllegalCharacterError) as exc:
            failures += 1
            status = f"Failed: {exc}"
            filename = ""
        for (currency,), balances in sorted(ageing(rows).items()):
            index.append((code, name, filename, currency, sum(balances.values(), ZERO), "", status))
        progress(current, len(groups))
    try:
        export_view(output / "Statement_Index.xlsx", "Statement Index", report.as_of,
                    ("Customer Code", "Customer Name", "File Name", "Currency",
                     "Outstanding Amount", "Email Address", "Status"), index)
        index_error = ""
    except (OSError, ValueError) as exc:
        index_error = str(exc)
    return output, successes, failures, index_error


# Desktop interface

TITLE = "Smart AR Collection Manager"
PAGE_SIZE = 300
INK = "#17344e"
TEAL = "#007d78"
BACKGROUND = "#edf3f7"
DETAIL_HEADERS = ("Source row", "Customer Code", "Customer Name", "BU", "Geography",
                  *INVOICE_HEADERS, "Data quality")


def display(value, percent=False):
    if isinstance(value, Decimal):
        if percent:
            return f"{value:.1%}"
        precision = max(2, -value.normalize().as_tuple().exponent)
        return f"{value:,.{precision}f}"
    if isinstance(value, date):
        return value.isoformat()
    return "" if value is None else str(value)


def detail(row):
    return (row.source_row, row.code, row.name, row.bu, row.region,
            *invoice_values(row), "; ".join(row.issues))


def percentage(value, total):
    return value / total if total else None


@dataclass
class View:
    headers: tuple
    rows: list
    totals: list
    percentages: tuple = ()


def detail_view(rows):
    return View(DETAIL_HEADERS, [detail(row) for row in rows],
                [("Grand total", "", "", "", "", "", "", "", curr, sum(values.values(), ZERO),
                  "", "", "", "") for (curr,), values in sorted(ageing(rows).items())])


def summary_view(rows, buckets, dimensions, captions):
    headers = (*captions, "Currency", *buckets.labels, "Total")

    def cells(values):
        return (*[values[bucket] for bucket in buckets.labels], sum(values.values(), ZERO))

    return View(headers, [(*key, *cells(values))
                          for key, values in sorted(ageing(rows, dimensions).items())],
                [("Grand total", *[""] * (len(dimensions) - 1), currency, *cells(values))
                 for (currency,), values in sorted(ageing(rows).items())])


def overall_view(rows, buckets):
    lines, totals = [], []
    for (currency,), values in sorted(ageing(rows).items()):
        total = sum(values.values(), ZERO)
        lines.extend((bucket, currency, values[bucket], percentage(values[bucket], total))
                     for bucket in buckets.labels)
        totals.append(("Grand total", currency, total, percentage(total, total)))
    return View(("Bucket", "Currency", "Amount", "% of net total"), lines, totals, (3,))


class Grid(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=(8, 6))
        self.view = View((), [], [])
        self.page = 0
        self.order = None
        self.descending = False
        self.tree = ttk.Treeview(self, show="headings", selectmode="extended")
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        nav = ttk.Frame(self)
        nav.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        ttk.Button(nav, text="Previous", command=lambda: self.move(-1)).pack(side="left")
        ttk.Button(nav, text="Next", command=lambda: self.move(1)).pack(side="left", padx=4)
        self.info = ttk.Label(nav)
        self.info.pack(side="left", padx=8)
        self.summary = ttk.Label(self, wraplength=1000, foreground=INK)
        self.summary.grid(row=3, column=0, sticky="w", pady=(5, 0))
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.tree.tag_configure("stripe", background="#f0f6fa")
        self.tree.tag_configure("total", background="#dcefed", foreground=INK)

    def set_view(self, view):
        if view.headers != self.view.headers:
            self.order = None
            columns = tuple(str(i) for i in range(len(view.headers)))
            self.tree.configure(columns=columns)
            for i, name in enumerate(view.headers):
                self.tree.column(str(i), width=max(100, min(230, len(name) * 9 + 18)),
                                 stretch=False)
        self.view = view
        self.page = 0
        self.draw()

    def sort(self, index):
        self.descending = not self.descending if self.order == index else False
        self.order = index
        self.page = 0
        self.draw()

    def ordered(self):
        rows = self.view.rows
        if self.order is None:
            return rows
        index = self.order
        populated = [row for row in rows if row[index] is not None]
        blanks = [row for row in rows if row[index] is None]

        def key(row):
            value = row[index]
            return value.casefold() if isinstance(value, str) else value

        return sorted(populated, key=key, reverse=self.descending) + blanks

    def move(self, delta):
        last = max(0, (len(self.view.rows) - 1) // PAGE_SIZE)
        self.page = max(0, min(last, self.page + delta))
        self.draw()

    def draw(self):
        for i, name in enumerate(self.view.headers):
            marker = (" ▼" if self.descending else " ▲") if self.order == i else ""
            self.tree.heading(str(i), text=name + marker, command=lambda col=i: self.sort(col))
        self.tree.delete(*self.tree.get_children())
        start = self.page * PAGE_SIZE
        current = self.ordered()[start:start + PAGE_SIZE]
        self.visible_rows = current
        for i, values in enumerate(current):
            self.tree.insert("", "end", iid=f"r{i}", values=self.format_row(values),
                             tags=("stripe",) if i % 2 else ())
        for i, values in enumerate(self.view.totals):
            self.tree.insert("", "end", iid=f"t{i}", values=self.format_row(values), tags=("total",))
        count = len(self.view.rows)
        self.info.configure(text=f"Rows {start + 1 if current else 0:,}–{start + len(current):,} of {count:,}")
        self.summary.configure(text="")

    def format_row(self, values):
        return tuple(display(value, i in self.view.percentages) for i, value in enumerate(values))

    def selected(self):
        return [self.visible_rows[int(i[1:])] for i in self.tree.selection() if i.startswith("r")]


class Application:
    VIEWS = ("Dashboard", "Overall Ageing", "BU-wise Ageing", "Geography-wise Ageing",
             "Customer-wise Ageing", "BU × Geography", "Invoices", "Data Quality")

    def __init__(self, root):
        self.root = root
        self.report = self.frame = None
        self.mapping = {}
        self.filtered = []
        self.drill_customer = None
        self.events = Queue()
        self.busy = False
        self.refresh_job = None
        root.title(TITLE)
        root.geometry("1260x790")
        root.minsize(900, 645)
        root.configure(background=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.settings = load_settings()
            Buckets(tuple(self.settings["boundaries"]))
        except (OSError, ValueError) as exc:
            self.settings = DEFAULTS.copy()
            messagebox.showwarning("Settings", f"Using defaults.\n{exc}", parent=root)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=25, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), foreground=INK)
        style.configure("TButton", padding=(8, 5))
        style.configure("Primary.TButton", foreground="white", background=TEAL)
        style.map("Primary.TButton", background=[("active", "#006d68"), ("disabled", "#769a99")])
        style.configure("TNotebook.Tab", padding=(10, 7))
        hero = tk.Frame(root, bg=INK, padx=20, pady=12)
        hero.pack(fill="x")
        tk.Label(hero, text=TITLE, font=("Segoe UI", 21, "bold"), fg="white", bg=INK).pack(anchor="w")
        self.source_label = tk.Label(hero, text="Open an AR report to begin", fg="#c4dbea", bg=INK,
                                     font=("Segoe UI", 10))
        self.source_label.pack(anchor="w", pady=(2, 0))
        toolbar = ttk.Frame(root, padding=(12, 8))
        toolbar.pack(fill="x")
        actions = (("Open AR report", self.open_report, "Primary.TButton"),
                   ("Column mapping", self.remap, "TButton"), ("Settings", self.edit_settings, "TButton"),
                   ("Export current view", self.export, "TButton"),
                   ("Generate statements", self.statement_dialog, "Primary.TButton"))
        self.actions = []
        for label, callback, button_style in actions:
            button = ttk.Button(toolbar, text=label, command=callback, style=button_style)
            button.pack(side="left", padx=(0, 5))
            self.actions.append(button)
        controls = ttk.Frame(root, padding=(12, 1, 12, 8))
        controls.pack(fill="x")
        self.date_text = tk.StringVar(value=date.today().isoformat())
        ttk.Label(controls, text="Report date (YYYY-MM-DD)").pack(side="left")
        ttk.Entry(controls, textvariable=self.date_text, width=13).pack(side="left", padx=5)
        self.date_button = ttk.Button(controls, text="Apply date", command=self.apply_date)
        self.date_button.pack(side="left", padx=(0, 13))
        self.filters = {}
        for label in ("BU", "Geography", "Currency"):
            ttk.Label(controls, text=label).pack(side="left")
            widget = ttk.Combobox(controls, width=14 if label != "Currency" else 10,
                                  state="readonly", values=("All",))
            widget.current(0)
            widget.pack(side="left", padx=(4, 8))
            widget.bind("<<ComboboxSelected>>", self.filters_changed)
            self.filters[label] = widget
        ttk.Label(controls, text="Customer").pack(side="left")
        self.search = tk.StringVar()
        ttk.Entry(controls, textvariable=self.search, width=18).pack(side="left", padx=4, fill="x", expand=True)
        self.search.trace_add("write", self.queue_refresh)
        status_frame = ttk.Frame(root, padding=(12, 3))
        status_frame.pack(fill="x")
        self.reconciliation = ttk.Label(status_frame, foreground=INK, wraplength=1130)
        self.reconciliation.pack(side="left", anchor="w", fill="x", expand=True)
        ttk.Button(status_frame, text="Reconciliation detail",
                   command=self.show_reconciliation).pack(side="right", padx=(6, 0))
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(5, 2))
        self.grids = {}
        for title in self.VIEWS:
            page = ttk.Frame(self.notebook)
            self.notebook.add(page, text=title)
            if title == "Dashboard":
                self.dashboard_controls(page)
            if title == "Invoices":
                self.drill_label = ttk.Label(page, text="All filtered invoices")
                self.drill_label.pack(side="top", anchor="w", padx=9, pady=4)
                ttk.Button(page, text="Clear customer drill-down",
                           command=self.clear_drill).pack(side="top", anchor="w", padx=9)
            if title == "Data Quality":
                self.quality_label = ttk.Label(page, wraplength=1100)
                self.quality_label.pack(side="top", anchor="w", padx=9, pady=4)
            grid = Grid(page)
            grid.pack(fill="both", expand=True)
            self.grids[title] = grid
        self.grids["Customer-wise Ageing"].tree.bind("<Double-1>", self.drill)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _: self.render())
        footer = ttk.Frame(root, padding=(12, 4, 12, 9))
        footer.pack(fill="x", side="bottom")
        self.status = ttk.Label(footer, text="Ready")
        self.status.pack(side="left")
        self.progress = ttk.Progressbar(footer, length=230)
        self.progress.pack(side="right")
        self.update_buttons()
        root.after(60, self.poll)

    def dashboard_controls(self, page):
        strip = ttk.Frame(page, padding=(9, 7))
        strip.pack(fill="x")
        ttk.Label(strip, text="Dashboard currency").pack(side="left")
        self.dashboard_currency = ttk.Combobox(strip, state="readonly", width=18)
        self.dashboard_currency.pack(side="left", padx=7)
        self.dashboard_currency.bind("<<ComboboxSelected>>", lambda _: self.render())
        self.kpis = ttk.Label(strip, foreground=INK, font=("Segoe UI", 11, "bold"))
        self.kpis.pack(side="left", padx=8)
        self.chart = tk.Canvas(page, height=190, background="white", highlightthickness=0)
        self.chart.pack(fill="x", padx=9)
        self.chart.bind("<Configure>", lambda _: self.draw_chart())
        ttk.Label(page, text="Top 10 customers by net outstanding", padding=(9, 6)).pack(anchor="w")
        self.chart_data = []

    def draw_chart(self):
        canvas = self.chart
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if not self.chart_data:
            canvas.create_text(width / 2, height / 2, text="Ageing chart", fill=INK)
            return
        lower = min(ZERO, *(value for _, value in self.chart_data))
        upper = max(ZERO, *(value for _, value in self.chart_data))
        span = upper - lower or Decimal(1)
        plot_height = height - 54
        baseline = 22 + float(upper / span) * plot_height
        canvas.create_line(15, baseline, width - 15, baseline, fill="#9ab0c0")
        step = (width - 30) / len(self.chart_data)
        total = sum((value for _, value in self.chart_data), ZERO)
        for i, (label, value) in enumerate(self.chart_data):
            x = 15 + step * (i + .5)
            y = baseline - float(value / span) * plot_height
            canvas.create_rectangle(x - step * .25, min(y, baseline), x + step * .25,
                                    max(y, baseline), width=0, fill=TEAL if value >= ZERO else "#ad4c44")
            canvas.create_text(x, height - 11, text=label, fill=INK, font=("Segoe UI", 8))
            share = percentage(value, total)
            canvas.create_text(x, max(9, min(height - 33, y - 9 if value >= ZERO else y + 9)),
                               text=display(share, True) if share is not None else "—",
                               fill=INK, font=("Segoe UI", 8))

    def update_buttons(self):
        for index, button in enumerate(self.actions):
            button.configure(state="disabled" if self.busy or
                             (index in (1, 3, 4) and self.report is None) else "normal")
        self.date_button.configure(state="disabled" if self.busy else "normal")

    def work(self, label, function, done, determinate=False):
        if self.busy:
            return
        self.busy = True
        self.update_buttons()
        self.status.configure(text=label)
        self.progress.configure(value=0, mode="determinate" if determinate else "indeterminate")
        if not determinate:
            self.progress.start(12)

        def run():
            try:
                self.events.put(("done", done, function()))
            except Exception as exc:
                logging.exception("Background task failed")
                self.events.put(("error", str(exc) or type(exc).__name__))

        Thread(target=run, daemon=True).start()

    def poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "progress":
                    self.progress.configure(maximum=event[2], value=event[1])
                    self.status.configure(text=f"Generating statements · {event[1]} / {event[2]}")
                    continue
                self.progress.stop()
                self.progress.configure(value=0)
                self.busy = False
                self.update_buttons()
                self.status.configure(text="Ready")
                if event[0] == "error":
                    messagebox.showerror(TITLE, event[1], parent=self.root)
                else:
                    event[1](event[2])
        except Empty:
            pass
        finally:
            self.root.after(60, self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo(TITLE, "Please wait for the current operation to finish.", parent=self.root)
        else:
            self.root.destroy()

    def get_date(self):
        try:
            value = self.date_text.get().strip()
            parsed = date.fromisoformat(value)
            if value != parsed.isoformat():
                raise ValueError
            return parsed
        except ValueError:
            messagebox.showerror("Invalid report date", "Use a date in YYYY-MM-DD format.", parent=self.root)
            return None

    def open_report(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[
            ("AR reports", "*.xlsx *.xls *.csv"), ("All files", "*.*")])
        if path:
            self.work("Reading workbook…", lambda: sheet_names(path),
                      lambda names: self.pick_sheet(path, names))

    def pick_sheet(self, path, names):
        if not names:
            messagebox.showerror(TITLE, "No worksheets found.", parent=self.root)
            return
        if len(names) == 1:
            self.load_sheet(path, names[0])
            return
        dialog = self.dialog("Select worksheet")
        box = ttk.Combobox(dialog, values=names, state="readonly", width=36)
        box.current(0)
        box.pack(padx=14, pady=12)
        ttk.Button(dialog, text="Continue", command=lambda: (
            self.load_sheet(path, box.get()), dialog.destroy())).pack(pady=(0, 12))

    def load_sheet(self, path, sheet):
        def load():
            frame = read_report(path, sheet)
            labels = header_labels(frame)
            return frame, labels, suggested_mapping(frame)

        self.work("Reading AR rows…", load, lambda result: self.map_dialog(
            result[0], f"{Path(path).name} · {sheet}", result[1], result[2], True))

    def remap(self):
        self.map_dialog(self.frame, self.source, header_labels(self.frame), self.mapping, False)

    def dialog(self, title):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(padx=14, pady=12)
        return dialog

    def map_dialog(self, frame, source, labels, guesses, new_source):
        dialog = self.dialog("Map source columns")
        ttk.Label(dialog, text="Choose one source column for each required field.",
                  padding=(0, 0, 0, 8)).grid(row=0, columnspan=2, sticky="w")
        combos = {}
        for i, field in enumerate(FIELDS, 1):
            ttk.Label(dialog, text=field + (" (optional)" if field in OPTIONAL else "")).grid(
                row=i, column=0, sticky="w", padx=(0, 14), pady=3)
            combo = ttk.Combobox(dialog, values=("[Unmapped]", *labels),
                                 state="readonly", width=42)
            combo.current(guesses[field] + 1 if field in guesses else 0)
            combo.grid(row=i, column=1, sticky="ew")
            combos[field] = combo

        def apply():
            mapping = {field: box.current() - 1 for field, box in combos.items() if box.current() > 0}
            missing = [field for field in FIELDS if field not in OPTIONAL and field not in mapping]
            if missing or len(set(mapping.values())) != len(mapping):
                messagebox.showerror("Column mapping", "Required fields: " + ", ".join(missing)
                                     if missing else "Each field needs a different source column.", parent=dialog)
                return
            as_of = self.get_date()
            if as_of:
                dialog.destroy()
                self.process(frame, source, mapping, as_of, self.settings, reset=new_source)

        ttk.Button(dialog, text="Analyse report", command=apply,
                   style="Primary.TButton").grid(row=len(FIELDS) + 1, column=1, sticky="e", pady=(10, 0))

    def process(self, frame, source, mapping, as_of, settings, reset=False, persist=False):
        def calculate():
            report = analyse(frame, mapping, as_of, Buckets(tuple(settings["boundaries"])),
                             settings["currency"], settings["day_first"])
            if persist:
                save_settings(settings)
            return report

        def accepted(report):
            self.report, self.frame, self.source, self.mapping = report, frame, source, mapping
            self.settings = settings
            self.date_text.set(as_of.isoformat())
            self.source_label.configure(text=f"{source}   |   As of {as_of.isoformat()}")
            if reset:
                self.drill_customer = None
                self.search.set("")
            for label, attr in (("BU", "bu"), ("Geography", "region"), ("Currency", "currency")):
                widget = self.filters[label]
                old = widget.get() if not reset else ""
                entries = ["All values", *[f"= {value or '(Blank)'}" for value in
                                            sorted({getattr(row, attr) for row in report.rows})]]
                widget.configure(values=entries)
                widget.current(entries.index(old) if old in entries else 0)
                widget.actual_values = sorted({getattr(row, attr) for row in report.rows})
            self.apply_filters()
            self.update_buttons()

        self.work("Validating invoices and calculating ageing…", calculate, accepted)

    def apply_date(self):
        as_of = self.get_date()
        if as_of and self.report:
            self.process(self.frame, self.source, self.mapping, as_of, self.settings)

    def edit_settings(self):
        dialog = self.dialog("AR settings")
        fields = (
            ("company", "Company name"), ("boundaries", "Bucket upper limits (comma separated)"),
            ("currency", "Currency for blank values (optional)"), ("logo", "Company logo (optional PNG/JPEG)"),
            ("payment", "Payment instructions"), ("contact", "Contact details"),
        )
        form = {}
        for i, (key, title) in enumerate(fields):
            ttk.Label(dialog, text=title).grid(row=i, column=0, sticky="nw", pady=4, padx=(0, 8))
            value = self.settings[key]
            if key in ("payment", "contact"):
                widget = tk.Text(dialog, height=3, width=50, wrap="word")
                widget.insert("1.0", value)
            else:
                widget = ttk.Entry(dialog, width=51)
                widget.insert(0, ", ".join(map(str, value)) if key == "boundaries" else value)
            widget.grid(row=i, column=1, sticky="ew", pady=4)
            form[key] = widget
        day_first = tk.BooleanVar(value=self.settings["day_first"])
        ttk.Checkbutton(dialog, text="Interpret ambiguous dates as day/month/year",
                        variable=day_first).grid(row=6, column=1, sticky="w")

        def browse():
            path = filedialog.askopenfilename(parent=dialog, filetypes=[("Company logo", "*.png *.jpg *.jpeg")])
            if path:
                form["logo"].delete(0, "end")
                form["logo"].insert(0, path)

        ttk.Button(dialog, text="Browse", command=browse).grid(row=3, column=2, padx=5)

        def save():
            settings = {key: widget.get("1.0", "end-1c").strip() if isinstance(widget, tk.Text)
                        else widget.get().strip() for key, widget in form.items()}
            try:
                settings["boundaries"] = [int(token) for token in settings["boundaries"].split(",")]
                Buckets(tuple(settings["boundaries"]))
                settings["day_first"] = day_first.get()
                if not settings["company"]:
                    raise ValueError("Enter a company name.")
                if settings["logo"]:
                    from PIL import Image
                    with Image.open(settings["logo"]) as logo:
                        if logo.format not in {"PNG", "JPEG"}:
                            raise ValueError("Choose a PNG or JPEG logo.")
                        logo.verify()
                if not self.report:
                    save_settings(settings)
                    self.settings = settings
            except (ValueError, OSError) as exc:
                messagebox.showerror("Settings", str(exc), parent=dialog)
                return
            dialog.destroy()
            if self.report:
                self.process(self.frame, self.source, self.mapping, self.report.as_of, settings, persist=True)

        ttk.Button(dialog, text="Save settings", command=save,
                   style="Primary.TButton").grid(row=7, column=1, sticky="e", pady=8)

    def queue_refresh(self, *_):
        if self.refresh_job is not None:
            self.root.after_cancel(self.refresh_job)
        self.refresh_job = self.root.after(180, self.filters_changed)

    def filters_changed(self, _event=None):
        self.refresh_job = None
        self.apply_filters()

    def apply_filters(self):
        if not self.report:
            return
        query = self.search.get().strip().casefold()
        criteria = {}
        for label, attr in (("BU", "bu"), ("Geography", "region"), ("Currency", "currency")):
            widget = self.filters[label]
            position = widget.current()
            if position > 0:
                criteria[attr] = widget.actual_values[position - 1]
        self.filtered = [row for row in self.report.rows
                         if all(getattr(row, attr) == value for attr, value in criteria.items())
                         and (not query or query in f"{row.code} {row.name}".casefold())]
        computed = {key[0]: sum(values.values(), ZERO)
                    for key, values in ageing(self.report.rows).items()}
        changes = [currency for currency in set(computed) | set(self.report.source_totals)
                   if computed.get(currency, ZERO) != self.report.source_totals.get(currency, ZERO)]
        self.invalid_amounts = sum(row.balance is None for row in self.report.rows)
        quality = sum(bool(row.issues) for row in self.report.rows)
        credits = sum(row.balance is not None and row.balance < ZERO for row in self.report.rows)
        state = ("FAIL · totals differ" if changes else
                 "INCOMPLETE · numeric amounts match" if self.invalid_amounts else "PASS · source totals match")
        self.reconciliation.configure(text=f"Reconciliation {state}   |   "
                                      f"{len(self.filtered):,} of {self.report.source_count:,} rows shown   |   "
                                      f"{quality:,} flagged rows   |   {credits:,} credits   |   "
                                      f"{self.invalid_amounts:,} invalid amounts")
        currencies = sorted({row.currency for row in self.filtered})
        current = self.dashboard_currency.get()
        self.dashboard_currency.configure(values=currencies)
        self.dashboard_currency.set(current if current in currencies else currencies[0] if currencies else "")
        self.render()

    def active_title(self):
        selected = self.notebook.select()
        return self.notebook.tab(selected, "text") if selected else "Dashboard"

    def render(self):
        if not self.report:
            return
        title = self.active_title()
        rows = self.filtered
        buckets = self.report.buckets
        dimensions = {
            "BU-wise Ageing": (("bu",), ("BU",)),
            "Geography-wise Ageing": (("region",), ("Geography",)),
            "Customer-wise Ageing": (("code", "name"), ("Customer Code", "Customer Name")),
            "BU × Geography": (("bu", "region"), ("BU", "Geography")),
        }
        if title == "Dashboard":
            currency = self.dashboard_currency.get()
            rows = [row for row in rows if row.currency == currency]
            groups = ageing(rows)
            values = groups.get((currency,), {})
            total = sum(values.values(), ZERO)
            unique_customers = {row.customer for row in rows if row.code and row.name}
            invoice_count = len({(row.code, row.name, row.number)
                                 for row in rows if row.code and row.name and row.number})
            self.kpis.configure(text=f"{currency} {display(total)}    |    "
                                f"{len(unique_customers):,} customers    |    {invoice_count:,} invoices")
            self.chart_data = [(bucket, values.get(bucket, ZERO)) for bucket in buckets.labels] if rows else []
            self.draw_chart()
            view = summary_view([row for row in rows if row.code and row.name], buckets,
                                ("code", "name"), ("Customer Code", "Customer Name"))
            view.rows = sorted(view.rows, key=lambda row: -row[-1])[:10]
            view.totals = summary_view(rows, buckets, ("code", "name"), ("Customer Code", "Customer Name")).totals
        elif title == "Overall Ageing":
            view = overall_view(rows, buckets)
        elif title in dimensions:
            view = summary_view(rows, buckets, *dimensions[title])
        elif title == "Invoices":
            if self.drill_customer is not None:
                rows = [row for row in rows if row.customer == self.drill_customer]
                self.drill_label.configure(text="Customer: " + " · ".join(self.drill_customer))
            else:
                self.drill_label.configure(text="All filtered invoices")
            view = detail_view(rows)
        else:
            counts = Counter(issue for row in rows for issue in row.issues)
            self.quality_label.configure(text="   |   ".join(f"{issue}: {count:,}"
                                                            for issue, count in counts.most_common())
                                         or "No data-quality issues for these filters.")
            view = detail_view([row for row in rows if row.issues or
                                (row.balance is not None and row.balance < ZERO)])
        self.grids[title].set_view(view)

    def drill(self, event):
        grid = self.grids["Customer-wise Ageing"]
        item = grid.tree.identify_row(event.y)
        if item.startswith("r"):
            self.drill_customer = tuple(grid.visible_rows[int(item[1:])][:2])
            self.notebook.select(self.VIEWS.index("Invoices"))

    def clear_drill(self):
        self.drill_customer = None
        self.render()

    def reconciliation_rows(self):
        computed = ageing(self.report.rows)
        currencies = set(self.report.source_totals) | {key[0] for key in computed}
        missing = Counter(row.currency for row in self.report.rows if row.balance is None)
        result = []
        for currency in sorted(currencies):
            source = self.report.source_totals.get(currency, ZERO)
            view = sum(computed.get((currency,), {}).values(), ZERO)
            status = "Difference" if source != view else "Incomplete" if missing[currency] else "Pass"
            result.append((currency, source, view, source - view, missing[currency], status))
        return result

    def show_reconciliation(self):
        if self.report is None:
            return
        dialog = self.dialog("Source reconciliation by currency")
        dialog.geometry("790x370")
        ttk.Label(dialog, text="Full uploaded report. Invalid amounts have no numeric value to reconcile.",
                  wraplength=715).pack(anchor="w")
        grid = Grid(dialog)
        grid.pack(fill="both", expand=True)
        grid.set_view(View(("Currency", "Numeric source", "Ageing total", "Difference",
                            "Invalid amounts", "Status"), self.reconciliation_rows(), []))

    def export(self):
        if self.refresh_job is not None:
            self.root.after_cancel(self.refresh_job)
            self.filters_changed()
        title = self.active_title()
        grid = self.grids[title]
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".xlsx",
                                           initialfile=f"{title.replace(' × ', '_x_')}.xlsx",
                                           filetypes=[("Excel workbook", "*.xlsx")])
        if not path:
            return
        report = self.report
        description = " | ".join([*(f"{key}: {widget.get()}" for key, widget in self.filters.items()),
                                  f"Customer search: {self.search.get() or 'All'}"])
        if title == "Invoices" and self.drill_customer:
            description += " | Drill-down: " + " / ".join(self.drill_customer)
        rows, view = grid.ordered(), grid.view
        extra = [("Reconciliation", ("Currency", "Numeric source", "Ageing total", "Difference",
                                     "Invalid amounts", "Status"),
                  self.reconciliation_rows(), (), ())]
        if title == "Dashboard":
            currency = self.dashboard_currency.get()
            dashboard_rows = [row for row in self.filtered if row.currency == currency]
            overview = overall_view(dashboard_rows, report.buckets)
            extra.append(("Bucket breakdown", overview.headers, overview.rows,
                          overview.totals, overview.percentages))
            description += f" | {self.kpis.cget('text')}"
        self.work("Exporting Excel workbook…",
                  lambda: export_view(path, title, report.as_of, view.headers, rows, view.totals,
                                      view.percentages, description, extra),
                  lambda _: self.status.configure(text=f"Saved {Path(path).name}"))

    def statement_dialog(self):
        if self.invalid_amounts:
            messagebox.showerror("Incomplete reconciliation",
                                 "Correct or map the invalid outstanding amounts and reimport before "
                                 "generating customer statements. See Data Quality for source rows.",
                                 parent=self.root)
            return
        selected = {tuple(values[:2]) for values in self.grids["Customer-wise Ageing"].selected()}
        dialog = self.dialog("Generate customer statements")
        choices = (
            ("all", "All customers in the uploaded report"),
            ("selected", f"Selected in Customer-wise Ageing ({len(selected):,})"),
            ("balance", "Net balance above threshold in any currency"),
            ("overdue", "Positive item overdue by more than X days (uses Due Date)"),
        )
        mode = tk.StringVar(value="all")
        for value, label in choices:
            ttk.Radiobutton(dialog, text=label, variable=mode, value=value).pack(anchor="w", pady=2)
        ttk.Label(dialog, text="Threshold amount or overdue days").pack(anchor="w", pady=(8, 0))
        limit = ttk.Entry(dialog, width=15)
        limit.insert(0, "0")
        limit.pack(anchor="w", pady=(2, 10))
        ttk.Label(dialog, text="Statements include all uploaded invoices for each chosen customer.",
                  wraplength=470).pack(anchor="w")

        def generate():
            report = self.report
            as_of = self.get_date()
            if as_of is None:
                return
            if as_of != report.as_of:
                messagebox.showerror("Report date", "Apply the new report date before generating.", parent=dialog)
                return
            try:
                threshold = amount(limit.get()) if mode.get() == "balance" else ZERO
                overdue_days = int(limit.get()) if mode.get() == "overdue" else 0
                if overdue_days < 0:
                    raise ValueError("Overdue days must be zero or more.")
            except ValueError as exc:
                messagebox.showerror("Statement options", str(exc), parent=dialog)
                return
            groups = list(customers_for(report.rows, mode.get(), selected, threshold, overdue_days, report.as_of))
            if not groups:
                messagebox.showinfo("Statement options", "No customers matched your selection.", parent=dialog)
                return
            warnings = sum(bool(row.issues) for _, group in groups for row in group)
            blanks = sum(not row.code or not row.name for row in report.rows)
            if (warnings or blanks) and not messagebox.askyesno(
                "Review source data",
                f"{warnings:,} rows in these statements have data-quality flags. "
                f"{blanks:,} report rows lack a customer code or name and cannot be assigned to statements.\n\n"
                "Generate statements now?", parent=dialog
            ):
                return
            folder = filedialog.askdirectory(parent=dialog, title="Choose statement output folder", mustexist=True)
            if not folder:
                return
            dialog.destroy()
            settings = self.settings.copy()
            self.work("Generating statements…", lambda: batch(
                folder, groups, report, settings,
                lambda current, count: self.events.put(("progress", current, count))),
                self.batch_done, determinate=True)

        ttk.Button(dialog, text="Choose folder and generate", command=generate,
                   style="Primary.TButton").pack(anchor="e", pady=(10, 0))

    def batch_done(self, result):
        output, successes, failures, index_error = result
        message = f"Generated: {successes:,}\nFailed: {failures:,}\nOutput folder: {output}"
        if index_error:
            message += "\nStatement Index could not be saved: " + index_error
        alert = messagebox.showwarning if failures or index_error else messagebox.showinfo
        alert("Statement batch complete", message, parent=self.root)


def main():
    root = tk.Tk()
    try:
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        from logging.handlers import RotatingFileHandler
        handler = RotatingFileHandler(DIRECTORY / "application.log",
                                      maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        logging.basicConfig(level=logging.ERROR, handlers=[handler])
    except OSError:
        logging.basicConfig(level=logging.ERROR)

    def report_callback_exception(_type, value, traceback):
        logging.error("Interface callback failed", exc_info=(_type, value, traceback))
        messagebox.showerror(TITLE, str(value), parent=root)

    root.report_callback_exception = report_callback_exception
    Application(root)
    root.mainloop()


if __name__ == "__main__":
    main()
