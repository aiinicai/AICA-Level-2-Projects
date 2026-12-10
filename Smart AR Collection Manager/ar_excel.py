"""Formatted Excel reports and customer statements."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
import re

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError

from ar_data import ZERO, ageing, invoice_values

NAVY = "17344E"
TEAL = "007D78"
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
        cell.fill = PatternFill("solid", fgColor=TEAL)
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
    banner(ws, 2, width, f"As of {date_as_of:%d %b %Y}", TEAL, 11, 21)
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
    banner(ws, 2, 8, "Statement of Outstanding Balances", TEAL, 13)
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
