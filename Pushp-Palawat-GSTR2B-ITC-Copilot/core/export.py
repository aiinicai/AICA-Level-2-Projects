"""Multi-tab reconciliation working paper."""
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .emails import audit_note
from .reconcile import BUCKETS, EXACT, MISMATCH, MISSING_2B, MISSING_BOOKS

SHEETS = {EXACT: "Exact Match", MISMATCH: "Mismatch", MISSING_2B: "Missing in 2B",
          MISSING_BOOKS: "Missing in Books"}

COLUMNS = [("GSTIN", "gstin"), ("Vendor", "vendor_name"), ("Type", "doc_type"),
           ("Books invoice", "books_invoice_no"), ("Books date", "books_date"),
           ("2B invoice", "b2b_invoice_no"), ("2B date", "b2b_date"),
           ("Books taxable", "books_taxable"), ("Books IGST", "books_igst"), ("Books CGST", "books_cgst"),
           ("Books SGST", "books_sgst"), ("Books cess", "books_cess"), ("Books tax", "books_tax"),
           ("2B taxable", "b2b_taxable"), ("2B IGST", "b2b_igst"), ("2B CGST", "b2b_cgst"),
           ("2B SGST", "b2b_sgst"), ("2B cess", "b2b_cess"), ("2B tax", "b2b_tax"),
           ("Tax difference", "tax_difference"), ("ITC at risk", "itc_at_risk"),
           ("Needs review", "needs_review"), ("Reasons", "reasons")]
MONEY_KEYS = ("taxable", "igst", "cgst", "sgst", "cess", "tax", "tax_difference", "itc_at_risk")

MONEY = "#,##0.00;-#,##0.00"
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _put(sheet, row, column, value):
    if value != value:  # NaN / NaT
        value = None
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell = sheet.cell(row=row, column=column, value=value)
    if isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"  # uploaded text must never run as a formula
    if isinstance(value, float):
        cell.number_format = MONEY
    if isinstance(value, date):
        cell.number_format = "DD-MM-YYYY"
    return cell


def _table(sheet, headers, rows, totals=(), start=1):
    for c, header in enumerate(headers, 1):
        cell = sheet.cell(row=start, column=c, value=header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for r, row in enumerate(rows, start + 1):
        for c, value in enumerate(row, 1):
            _put(sheet, r, c, value)
    last = start + len(rows)
    if rows:
        sheet.auto_filter.ref = f"A{start}:{get_column_letter(len(headers))}{last}"
    if totals and rows:
        sheet.cell(row=last + 1, column=1, value="Total").font = Font(bold=True)
        for header in totals:
            c = headers.index(header) + 1
            letter = get_column_letter(c)
            cell = sheet.cell(row=last + 1, column=c, value=f"=SUM({letter}{start + 1}:{letter}{last})")
            cell.number_format, cell.font = MONEY, Font(bold=True)
    for c, header in enumerate(headers, 1):
        longest = max([len(str(header))] + [len(str(row[c - 1])) for row in rows[:200]])
        sheet.column_dimensions[get_column_letter(c)].width = min(max(longest + 2, 12), 60)


def build_workbook(results, summary, screening, issues, tolerance: float, memo: str = "") -> bytes:
    book = Workbook()
    cover = book.active
    cover.title = "Summary"
    _put(cover, 1, 1, "GSTR-2B vs Purchase Register Reconciliation").font = Font(bold=True, size=14)
    _put(cover, 2, 1, f"Run date: {date.today():%d-%m-%Y}. Tolerance: Rs {tolerance:g}.")
    headers = list(summary.columns)
    _table(cover, headers, summary.values.tolist(), totals=headers[1:], start=4)
    cover.auto_filter.ref = None
    cover.column_dimensions["A"].width = 26
    note_row = 5 + len(summary) + 2
    if memo:
        _put(cover, note_row, 1, "Audit memo").font = Font(bold=True)
        for offset, line in enumerate(memo.splitlines(), 1):
            _put(cover, note_row + offset, 1, line)
        note_row += len(memo.splitlines()) + 2
    _put(cover, note_row, 1, "For review support only; not tax advice.").font = Font(italic=True)
    cover.freeze_panes = "A5"

    money_headers = [h for h, key in COLUMNS
                     if key in MONEY_KEYS or key.split("_", 1)[-1] in MONEY_KEYS[:6]]
    records = results.to_dict("records")
    for bucket in BUCKETS:
        sheet = book.create_sheet(SHEETS[bucket])
        rows = [[("Yes" if r[key] else "No") if key == "needs_review" else r[key] for _, key in COLUMNS]
                for r in records if r["bucket"] == bucket]
        _table(sheet, [h for h, _ in COLUMNS], rows, totals=money_headers)
        sheet.freeze_panes = "E2"

    extra = [
        ("17(5) Screening",
         ["Row", "Vendor", "Invoice", "Description", "Taxable", "Tax", "Status", "Clause", "Reason", "Source"],
         screening.values.tolist() if screening is not None else []),
        ("Audit Notes", ["Category", "Note"],
         [[r["bucket"], audit_note(r)] for r in records if r["bucket"] != EXACT]),
        ("Data Issues", ["File", "Row", "Issue"], [[i["file"], i["row"], i["issue"]] for i in issues]),
    ]
    for name, headers, rows in extra:
        sheet = book.create_sheet(name)
        _table(sheet, headers, rows)
        sheet.freeze_panes = "A2"

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
