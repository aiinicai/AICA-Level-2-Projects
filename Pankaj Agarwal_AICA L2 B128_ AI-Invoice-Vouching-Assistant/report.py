"""Writes the Excel working paper."""
import datetime as dt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

HEAD = PatternFill("solid", fgColor="1F3A5F")
INR = r"[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;#,##0.00"
THIN = Border(*[Side(style="thin", color="D0D5DD")] * 4)
RISK = {"High": "FBD5D5", "Medium": "FDECC8", "Low": "E3F1E3"}
FIELDS = [("supplier", "Supplier"), ("gstin", "GSTIN"), ("invoice_no", "Invoice No"), ("date", "Date"), ("description", "Description"), ("hsn", "HSN/SAC"),
          ("taxable", "Taxable"), ("cgst", "CGST"), ("sgst", "SGST"), ("igst", "IGST"), ("total", "Total")]


def _safe(v):
    """Text read from an invoice must never run as an Excel formula."""
    return " " + v if isinstance(v, str) and v.startswith(("=", "+", "@")) else v


def _table(ws, heads, rows, widths, top=1):
    for c, h in enumerate(heads, 1):
        x = ws.cell(top, c, h); x.font = Font(bold=True, color="FFFFFF"); x.fill = HEAD; x.border = THIN
        x.alignment = Alignment(wrap_text=True, vertical="center"); ws.column_dimensions[L(c)].width = widths[c - 1]
    for r, row in enumerate(rows, top + 1):
        for c, v in enumerate(row, 1):
            x = ws.cell(r, c, _safe(v)); x.border = THIN; x.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(v, float): x.number_format = INR
            if isinstance(v, dt.date): x.number_format = "DD-MM-YYYY"
    ws.freeze_panes = ws.cell(top + 1, 1); ws.auto_filter.ref = f"A{top}:{L(len(heads))}{top + max(1, len(rows))}"
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True


def write(res, path, client="Demo Manufacturing Private Limited"):
    df, ex, s = res["register"], res["exceptions"], res["settings"]
    wb = Workbook(); ws = wb.active; ws.title = "Summary"
    e = wb.create_sheet("Exceptions")
    heads = ["No", "Voucher No", "Vendor", "Exception", "Risk", "Reason", "Register shows", "Invoice shows", "Suggested query", "File", "Page", "Decision", "Auditor remarks"]
    _table(e, heads, [[x[h] for h in heads] for x in ex], [5, 12, 24, 19, 9, 46, 26, 26, 42, 13, 6, 14, 30])
    for r in range(2, len(ex) + 2): e.cell(r, 5).fill = PatternFill("solid", fgColor=RISK[e.cell(r, 5).value])
    if ex:
        dv = DataValidation(type="list", formula1='"Pending,Confirmed,Cleared"', allow_blank=False); e.add_data_validation(dv); dv.add(f"L2:L{len(ex) + 1}")
    v = wb.create_sheet("Vouching"); rows = []
    for i, r in df.iterrows():
        mine = [x for x in ex if x["Voucher No"] == r["Voucher No"]]; inv = res["invoices"][res["pairs"][i]] if i in res["pairs"] else None
        status = "Not selected" if not r["Selected"] and not mine else "Exception" if mine else "Agreed"
        rows.append([r["Voucher No"], r["Voucher Date"], r["Vendor Name"], r["Invoice No"], r["Class"], float(r["Total"]), inv.get("total") if inv and r["Selected"] else None, None, r["File"],
                     inv.qr_status if inv else "", status, ", ".join(dict.fromkeys(x["Exception"] for x in mine))])
    _table(v, ["Voucher No", "Voucher Date", "Vendor", "Invoice No", "Class", "Register total", "Invoice total", "Difference", "File", "QR check", "Result", "Exceptions"], rows, [12, 13, 30, 18, 7, 15, 15, 13, 13, 30, 13, 34])
    for r in range(2, len(rows) + 2):
        v.cell(r, 8, f'=IF(G{r}="","",F{r}-G{r})').number_format = INR
        if v.cell(r, 11).value == "Exception": v.cell(r, 11).fill = PatternFill("solid", fgColor=RISK["High"])
    d = wb.create_sheet("Data read"); rows = []
    for inv in res["invoices"]:
        conf = [f.confidence for f in inv.fields.values()]
        rows.append([inv.file, "Phone photo (OCR)" if inv.photo else "Scanned (OCR)" if inv.scanned else "Digital"] + [inv.get(k) for k, _ in FIELDS] + [min(conf) if conf else 0.0, "; ".join(filter(None, [inv.error] + [f"{n}: AI read {a[0]}, auditor entered {inv.get(n)}" for n, a in inv.corrections.items()]))])
    _table(d, ["File", "Type"] + [n for _, n in FIELDS] + ["Lowest confidence", "Note"], rows, [13, 14, 30, 19, 18, 12, 36, 9, 14, 12, 12, 12, 14, 12, 44])
    for r in range(2, len(rows) + 2): d.cell(r, 14).number_format = "0%"
    # summary, with live formulas so it updates when decisions change
    ws.column_dimensions["A"].width = 44; ws.column_dimensions["B"].width = 20
    for c in "CDE": ws.column_dimensions[c].width = 14
    ws["A1"] = "Purchase Invoice Vouching - Working Paper"; ws["A1"].font = Font(bold=True, size=15, color="1F3A5F")
    n, m = len(df) + 1, max(2, len(ex) + 1)
    info = [("Client", client), ("Period", f"{s.fy_start:%d-%m-%Y} to {s.fy_end:%d-%m-%Y}"), ("Prepared on", dt.date.today()), ("Prepared by", ""), ("Reviewed by", ""), None,
            ("Entries in register", f"=COUNTA(Vouching!A2:A{n})"), ("Value of register", f"=SUM(Vouching!F2:F{n})"),
            ("Entries vouched", f'=B9-COUNTIF(Vouching!K2:K{n},"Not selected")'), ("Entries agreed without exception", f'=COUNTIF(Vouching!K2:K{n},"Agreed")'),
            ("Exceptions raised", f"=COUNTA(Exceptions!B2:B{m})"), None]
    for k, row in enumerate(info, 3):
        if row: ws.cell(k, 1, row[0]); x = ws.cell(k, 2, row[1]); x.alignment = Alignment(horizontal="left"); x.number_format = INR if "Value" in row[0] else "DD-MM-YYYY" if "Prepared on" in row[0] else "General"
    top = 15
    for c, h in enumerate(["Exception type", "Count", "Pending", "Confirmed", "Cleared"], 1):
        x = ws.cell(top, c, h); x.font = Font(bold=True, color="FFFFFF"); x.fill = HEAD
    kinds = list(dict.fromkeys(x["Exception"] for x in ex))
    for k, kind in enumerate(kinds, top + 1):
        ws.cell(k, 1, kind); ws.cell(k, 2, f"=COUNTIF(Exceptions!D$2:D${m},A{k})")
        for c, dec in enumerate(("Pending", "Confirmed", "Cleared"), 3): ws.cell(k, c, f'=COUNTIFS(Exceptions!$D$2:$D${m},$A{k},Exceptions!$L$2:$L${m},"{dec}")')
    k = top + len(kinds) + 3
    notes = ["Basis and limits", f"Selection: " + (f"sample - A {s.pct_a}%, B {s.pct_b}%, C {s.pct_c}% by count at regular intervals" if s.sample_mode else "all entries") + ". Duplicates are tested on the full register.",
             f"Tolerance: Rs. {s.tolerance:g}. Fields read with confidence below {s.review_below:.0%} are sent for manual review.",
             "Exceptions are matters for review, not findings of error or fraud. The auditor decides each one.",
             "GST type is tested on the assumption that the place of supply is the client's state.",
             "QR checks in this demo use a test signing key. Live invoices need the official e-invoice public key.", "Photos are straightened before reading. Up to 10 pages of each invoice are read."]
    for j, t in enumerate(notes): x = ws.cell(k + j, 1, t); x.font = Font(bold=j == 0)
    ws.sheet_view.showGridLines = False; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
