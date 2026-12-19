"""Excel schedule for a claim (and generic line lists). Amounts written as numbers in rupees."""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEAD = ["S.No.", "Date", "Payee", "Category", "Client", "Purpose", "Amount (Rs)", "GST (Rs)", "Payment mode",
        "Source", "Reference", "Receipt ref", "Support", "ITC flag", "ITC note", "Invoice GSTIN",
        "Client-rechargeable", "Rule 33 pure agent"]
GREEN = PatternFill("solid", fgColor="D9F2D9")
RED = PatternFill("solid", fgColor="FDE2E1")
INR_FMT = '[>=10000000]##\\,##\\,##\\,##0.00;[>=100000]##\\,##\\,##0.00;##,##0.00'   # Indian grouping


def _sheet(ws, lines, extra=None):
    """extra: optional (column heading, function(line) -> value) appended after the standard columns."""
    head = HEAD + ([extra[0]] if extra else [])
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for ln in lines:
        ws.append([ln["serial"], ln["date"], ln["payee"], ln["category"], ln["client"], ln["purpose"],
                   ln["amount"] / 100, ln["gst"] / 100, ln["mode"], ln["source"], ln["reference"],
                   ln["receipt_ref"], ln["support"], ln["itc"], ln["itc_note"], ln["invoice_gstin"],
                   "Yes" if ln["rechargeable"] else "No", ln["pure_agent"] or ("Pending" if ln["rechargeable"] else "")]
                  + ([extra[1](ln)] if extra else []))
        r = ws.max_row
        if ln["itc"] == "ITC":
            for c in ws[r]:
                c.fill = GREEN
        elif ln["itc"] == "BLOCKED":
            ws.cell(r, 14).fill = RED
    n = ws.max_row
    ws.append(["", "", "Total", "", "", "", f"=SUM(G2:G{n})", f"=SUM(H2:H{n})"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=2, min_col=7, max_col=8):
        for c in row:
            c.number_format = INR_FMT
    for i, w in enumerate([6, 11, 28, 22, 20, 30, 13, 11, 10, 22, 16, 22, 24, 9, 40, 17, 10, 10], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(head))}{n}"


def claim_schedule_xlsx(d, out_path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Schedule"
    _sheet(ws, d["lines"])
    s = wb.create_sheet("Summary")
    c = d["claim"]
    for row in (["Claim No.", c["claim_no"]], ["Addendum to", d["parent"]["claim_no"] if d["parent"] else ""],
                ["Period", c["ym"]], ["Claimant", d["claimant"]], ["Total", c["total"] / 100],
                ["Firm cost", c["firm_cost"] / 100], ["Client-rechargeable", c["client_recharge"] / 100],
                ["Less advance", c["advance"] / 100], ["Net claimed", c["net"] / 100]):
        s.append(row)
    for r in range(5, 10):
        s.cell(r, 2).number_format = INR_FMT
    e = wb.create_sheet("Exceptions")
    e.append(["S.No.", "Exception", "Detail"])
    for x in d["exceptions"]:
        e.append([x["serial"], x["type"], x["detail"]])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def lines_xlsx(lines, out_path: Path, title="Lines") -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    _sheet(ws, lines)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def firm_report_xlsx(firm, date_from, date_to, sections: dict, out_path: Path) -> Path:
    """Summary sheet plus one sheet per section: Recoverable from Client, Firm Admin Expenses."""
    rec, adm = sections["recoverable"], sections["admin"]
    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    s.append(["Firm expenses report", firm["name"] if firm else ""])
    s.append(["Period", f"{date_from} to {date_to}"])
    s.append([])
    s.append(["Section", "Lines", "Amount (Rs)", "GST (Rs)", "GST highlighted as potential ITC (Rs)"])
    for name, ls in (("A. Recoverable from Client", rec), ("B. Firm Admin Expenses", adm), ("Total Firm expenses", rec + adm)):
        s.append([name, len(ls), sum(l["amount"] for l in ls) / 100, sum(l["gst"] for l in ls) / 100,
                  sum(l["gst"] for l in ls if l["itc"] == "ITC") / 100])
    for c in s[4] + s[7]:
        c.font = Font(bold=True)
    for row in s.iter_rows(min_row=5, max_row=7, min_col=3, max_col=5):
        for c in row:
            c.number_format = INR_FMT
    for i, w in enumerate([30, 8, 15, 12, 34], 1):
        s.column_dimensions[get_column_letter(i)].width = w
    claim = ("Claim No.", lambda ln: ln["claim_no"])
    _sheet(wb.create_sheet("Recoverable from Client"), rec, claim)
    _sheet(wb.create_sheet("Firm Admin Expenses"), adm, claim)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path
