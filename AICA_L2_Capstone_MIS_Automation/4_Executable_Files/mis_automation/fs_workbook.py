"""Financial Statements workbook (IAS 1 / IAS 7 presentation) - formula driven from `TB_Mapped`.

Sheets: Cover | SOFP | SOPL | SOCE | SOCF | Notes | TB_Mapped | Checks
Statement of cash flows uses the indirect method (IAS 7).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font

from . import config as C
from . import excel_style as S
from .engine import Model

REV = "Revenue from contracts with customers"


def build_fs(model: Model, path: Path | str) -> Path:
    wb = Workbook()
    ws_cov = wb.active
    ws_cov.title = "Cover"
    ws_pos = wb.create_sheet("SOFP")
    ws_pl = wb.create_sheet("SOPL")
    ws_eq = wb.create_sheet("SOCE")
    ws_cf = wb.create_sheet("SOCF")
    ws_nt = wb.create_sheet("Notes")
    ws_tb = wb.create_sheet("TB_Mapped")
    ws_ck = wb.create_sheet("Checks")
    cur = model.currency
    rep = model.rep_month
    end_label = f"{(__import__('calendar').monthrange(model.fy, rep)[1])} {C.MONTH_NAMES[rep-1]} {model.fy}"
    open_label = f"31 Dec {model.fy-1}"
    ytd_label = f"Jan - {C.MONTH_NAMES[rep-1]} {model.fy}"
    py_label = f"Jan - {C.MONTH_NAMES[rep-1]} {model.fy-1}"

    # ---------------------------------------------------------------- TB_Mapped
    ws = ws_tb
    heads = ["GL", "GL Name", "Profit Center", "FS Statement", "FS Caption", "FS Group",
             f"Opening {open_label} (Dr+)", f"Closing / YTD {end_label} (Dr+)", f"Prior-year YTD (Dr+)"]
    for i, h in enumerate(heads, 1):
        ws.cell(row=1, column=i, value=h)
    S.header_row(ws, 1, 1, 9, 32)
    tbm = model.tb_mapped
    for r, row in enumerate(tbm.itertuples(index=False), 2):
        vals = [int(row._0), row._5, row._1, row._6, row._7, row._8, float(row.Opening), float(row.YTD), float(row.PY)]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = S.font(False, "0000FF" if c >= 7 else C.INK, 9)
            if c >= 7:
                cell.number_format = S.NUM
    n = len(tbm) + 1
    S.setw(ws, {"A": 8, "B": 36, "C": 12, "D": 12, "E": 40, "F": 13, "G": 18, "H": 22, "I": 18})
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{n}"
    for nm, col in (("TGL", "A"), ("TPC", "C"), ("TCap", "E"), ("TOpen", "G"), ("TCur", "H"), ("TPY", "I")):
        S.add_name(wb, nm, f"TB_Mapped!${col}$2:${col}${n}")

    def sheet_head(ws, title, sub, widths):
        ws.sheet_view.showGridLines = False
        ws["A1"] = model.company
        ws["A1"].font = S.font(True, C.NAVY, 14)
        ws["A2"] = title
        ws["A2"].font = S.font(True, C.TEAL, 12)
        ws["A3"] = sub
        ws["A3"].font = S.font(False, C.MID, 9, True)
        S.setw(ws, widths)

    def col_heads(ws, row, labels):
        for i, h in enumerate(labels, 1):
            ws.cell(row=row, column=i, value=h)
        S.header_row(ws, row, 1, len(labels), 30)

    def line(ws, r, label, fC=None, fD=None, kind="line", note=None):
        c = ws.cell(row=r, column=1, value=label)
        if note:
            ws.cell(row=r, column=2, value=note).font = S.font(False, C.MID, 9)
            ws.cell(row=r, column=2).alignment = Alignment(horizontal="center")
        bold = kind in ("total", "grand", "head")
        c.font = S.font(bold, C.NAVY if kind in ("grand", "head") else C.INK, 10 if kind != "head" else 10)
        c.alignment = Alignment(indent=0 if bold else 1)
        for col, f in (("C", fC), ("D", fD)):
            if f is None:
                continue
            cell = ws[f"{col}{r}"]
            cell.value = f
            cell.number_format = S.NUM
            cell.font = S.font(bold, C.INK)
        if kind == "total":
            for ci in (1, 2, 3, 4):
                ws.cell(row=r, column=ci).border = Border(top=S.thin)
        if kind == "grand":
            for ci in (1, 2, 3, 4):
                ws.cell(row=r, column=ci).border = Border(top=S.thin, bottom=S.med)
                ws.cell(row=r, column=ci).fill = S.fill(C.LIGHT)
        if kind == "head":
            for ci in (1, 2, 3, 4):
                ws.cell(row=r, column=ci).fill = S.fill(C.GREY)

    bal = lambda cap, col, sgn=1: f'={"-" if sgn < 0 else ""}SUMIFS({col},TCap,"{cap}")'

    # ---------------------------------------------------------------- SOPL
    ws = ws_pl
    sheet_head(ws, "Statement of Profit or Loss and Other Comprehensive Income",
               f"For the period ended {end_label} (nature-of-expense presentation, IAS 1)  |  {cur}  |  Unaudited management accounts",
               {"A": 52, "B": 8, "C": 20, "D": 20})
    col_heads(ws, 5, ["", "Note", ytd_label, py_label])
    pl_lines = [
        ("Revenue", REV, "2"),
        ("Other operating income", "Other operating income", ""),
        ("Cost of materials and goods sold", "Cost of materials and goods sold", ""),
        ("Employee benefits expense", "Employee benefits expense", "3"),
        ("Subcontractor costs", "Subcontractor costs", ""),
        ("Depreciation", "Depreciation", "5"),
        ("Impairment losses on trade receivables", "Impairment losses on trade receivables", "6"),
        ("Other operating expenses", "Other operating expenses", "4"),
    ]
    R = {}
    r = 6
    for label, cap, nt in pl_lines:
        line(ws, r, label, bal(cap, "TCur", -1), bal(cap, "TPY", -1), note=nt or None)
        R[label] = r
        r += 1
    line(ws, r, "Operating profit", f"=SUM(C6:C{r-1})", f"=SUM(D6:D{r-1})", "total")
    R["op"] = r
    r += 1
    line(ws, r, "Finance income", bal("Finance income", "TCur", -1), bal("Finance income", "TPY", -1))
    R["fi"] = r
    r += 1
    line(ws, r, "Finance costs", bal("Finance costs", "TCur", -1), bal("Finance costs", "TPY", -1), note="7")
    R["fc"] = r
    r += 1
    line(ws, r, "Profit before tax", f"=C{R['op']}+C{R['fi']}+C{R['fc']}", f"=D{R['op']}+D{R['fi']}+D{R['fc']}", "total")
    R["pbt"] = r
    r += 1
    line(ws, r, "Income tax expense", bal("Income tax expense", "TCur", -1), bal("Income tax expense", "TPY", -1), note="8")
    R["tax"] = r
    r += 1
    line(ws, r, "Profit for the period", f"=C{R['pbt']}+C{R['tax']}", f"=D{R['pbt']}+D{R['tax']}", "grand")
    R["pat"] = r
    r += 1
    line(ws, r, "Other comprehensive income", 0, 0)
    R["oci"] = r
    r += 1
    line(ws, r, "Total comprehensive income for the period", f"=C{R['pat']}+C{R['oci']}", f"=D{R['pat']}+D{R['oci']}", "grand")
    R["tci"] = r
    ws[f"A{r+2}"] = ("Presentation: IAS 1 (nature of expense). IFRS 18 'Presentation and Disclosure in Financial Statements' "
                     "replaces IAS 1 for periods beginning on or after 1 January 2027 - category subtotals can be added from the MIS lines.")
    ws[f"A{r+2}"].font = S.font(False, C.MID, 8, True)
    ws[f"A{r+2}"].alignment = Alignment(wrap_text=True)
    ws.merge_cells(f"A{r+2}:D{r+3}")
    PL = R

    # ---------------------------------------------------------------- SOFP
    ws = ws_pos
    sheet_head(ws, "Statement of Financial Position", f"As at {end_label} and {open_label}  |  {cur}  |  Unaudited management accounts",
               {"A": 52, "B": 8, "C": 20, "D": 20})
    col_heads(ws, 5, ["", "Note", end_label, open_label])
    P = {}
    r = 6
    def sec(label):
        nonlocal r
        line(ws, r, label, kind="head")
        r += 1
    def item(key, label, cap, sgn, note=None, retained=False):
        nonlocal r
        fC, fD = bal(cap, "TCur", sgn), bal(cap, "TOpen", sgn)
        if retained:
            fC += f"+SOPL!C{PL['pat']}"
        line(ws, r, label, fC, fD, note=note)
        P[key] = r
        r += 1
    def tot(key, label, first, last, kind="total"):
        nonlocal r
        line(ws, r, label, f"=SUM(C{first}:C{last})", f"=SUM(D{first}:D{last})", kind)
        P[key] = r
        r += 1
    sec("ASSETS")
    sec("Non-current assets")
    a0 = r
    item("ppe", "Property, plant and equipment", "Property, plant and equipment", 1, "5")
    tot("nca", "Total non-current assets", a0, r - 1)
    sec("Current assets")
    a1 = r
    item("inv", "Inventories", "Inventories", 1)
    item("rec", "Trade and other receivables", "Trade and other receivables", 1, "6")
    item("cash", "Cash and cash equivalents", "Cash and cash equivalents", 1)
    tot("ca", "Total current assets", a1, r - 1)
    line(ws, r, "TOTAL ASSETS", f"=C{P['nca']}+C{P['ca']}", f"=D{P['nca']}+D{P['ca']}", "grand")
    P["ta"] = r
    r += 2
    sec("EQUITY AND LIABILITIES")
    sec("Equity")
    e0 = r
    item("sc", "Share capital", "Share capital", -1)
    item("lr", "Legal reserve", "Legal reserve", -1)
    item("re", "Retained earnings", "Retained earnings", -1, retained=True)
    tot("eq", "Total equity", e0, r - 1)
    sec("Non-current liabilities")
    n0 = r
    item("bnc", "Borrowings", "Borrowings - non-current", -1, "7")
    item("eosb", "Employees' end of service benefits", "Employees' end of service benefits", -1, "9")
    tot("ncl", "Total non-current liabilities", n0, r - 1)
    sec("Current liabilities")
    c0 = r
    item("pay", "Trade and other payables", "Trade and other payables", -1)
    item("bc", "Borrowings", "Borrowings - current", -1, "7")
    item("tax", "Current tax liability", "Current tax liability", -1, "8")
    tot("cl", "Total current liabilities", c0, r - 1)
    line(ws, r, "Total liabilities", f"=C{P['ncl']}+C{P['cl']}", f"=D{P['ncl']}+D{P['cl']}", "total")
    P["tl"] = r
    r += 1
    line(ws, r, "TOTAL EQUITY AND LIABILITIES", f"=C{P['eq']}+C{P['tl']}", f"=D{P['eq']}+D{P['tl']}", "grand")
    P["tel"] = r
    r += 2
    line(ws, r, "Check: assets - (equity + liabilities)", f"=C{P['ta']}-C{P['tel']}", f"=D{P['ta']}-D{P['tel']}")
    ws[f"A{r}"].font = S.font(False, C.MID, 8, True)
    P["chk"] = r

    # ---------------------------------------------------------------- SOCE
    ws = ws_eq
    sheet_head(ws, "Statement of Changes in Equity", f"For the period ended {end_label}  |  {cur}", {"A": 44, "B": 18, "C": 18, "D": 20, "E": 18})
    col_heads(ws, 5, ["", "Share capital", "Legal reserve", "Retained earnings", "Total equity"])
    ws["A6"] = f"Balance at {open_label}"
    ws["B6"] = '=-SUMIFS(TOpen,TCap,"Share capital")'
    ws["C6"] = '=-SUMIFS(TOpen,TCap,"Legal reserve")'
    ws["D6"] = '=-SUMIFS(TOpen,TCap,"Retained earnings")'
    ws["A7"] = "Total comprehensive income for the period"
    ws["B7"], ws["C7"], ws["D7"] = 0, 0, f"=SOPL!C{PL['tci']}"
    ws["A8"] = "Dividends paid"
    ws["B8"], ws["C8"], ws["D8"] = 0, 0, "=-SUMIFS(TCur,TGL,3040)"
    ws["A9"] = "Movement in share capital"
    ws["B9"], ws["C9"], ws["D9"] = '=-SUMIFS(TCur,TGL,3010)-B6', 0, 0
    ws["A10"] = f"Balance at {end_label}"
    for c in "BCD":
        ws[f"{c}10"] = f"=SUM({c}6:{c}9)"
    for r in range(6, 11):
        ws[f"E{r}"] = f"=SUM(B{r}:D{r})"
        for c in "BCDE":
            ws[f"{c}{r}"].number_format = S.NUM
            ws[f"{c}{r}"].font = S.font(r == 10)
        ws[f"A{r}"].font = S.font(r in (6, 10))
    for ci in range(1, 6):
        ws.cell(row=10, column=ci).border = Border(top=S.thin, bottom=S.med)
        ws.cell(row=10, column=ci).fill = S.fill(C.LIGHT)
    ws["A12"] = "Check: closing equity per SOCE - SOFP equity"
    ws["E12"] = f"=E10-SOFP!C{P['eq']}"
    ws["E12"].number_format = S.NUM
    ws["A12"].font = S.font(False, C.MID, 8, True)

    # ---------------------------------------------------------------- SOCF
    ws = ws_cf
    sheet_head(ws, "Statement of Cash Flows (indirect method, IAS 7)", f"For the period ended {end_label}  |  {cur}  |  Interest paid & received classified as operating",
               {"A": 58, "B": 8, "C": 22})
    col_heads(ws, 5, ["", "Note", ytd_label])
    F = {}
    pos = lambda k, col: f"SOFP!{col}{P[k]}"
    rows = [
        ("h", "Cash flows from operating activities"),
        ("pbt", "Profit before tax", f"=SOPL!C{PL['pbt']}"),
        ("dep", "Adjustment: depreciation", f"=-SOPL!C{PL['Depreciation']}"),
        ("eosb", "Increase in employees' end of service benefits (net of payments)", f"={pos('eosb','C')}-{pos('eosb','D')}"),
        ("rec", "(Increase) / decrease in trade and other receivables", f"=-({pos('rec','C')}-{pos('rec','D')})"),
        ("inv", "(Increase) / decrease in inventories", f"=-({pos('inv','C')}-{pos('inv','D')})"),
        ("pay", "Increase / (decrease) in trade and other payables", f"={pos('pay','C')}-{pos('pay','D')}"),
        ("cgo", "Cash generated from operations", "SUM"),
        ("taxp", "Income tax paid", f"=-({pos('tax','D')}-SOPL!C{PL['tax']}-{pos('tax','C')})"),
        ("cfo", "Net cash from operating activities", "CFO"),
        ("h2", "Cash flows from investing activities"),
        ("capex", "Purchase of property, plant and equipment", "=-(SUMIFS(TCur,TGL,1500)-SUMIFS(TOpen,TGL,1500))"),
        ("cfi", "Net cash used in investing activities", "CFI"),
        ("h3", "Cash flows from financing activities"),
        ("loan", "Repayment of borrowings", f"=({pos('bnc','C')}+{pos('bc','C')})-({pos('bnc','D')}+{pos('bc','D')})"),
        ("div", "Dividends paid", "=-SUMIFS(TCur,TGL,3040)"),
        ("shr", "Proceeds from issue of share capital", f"={pos('sc','C')}-{pos('sc','D')}"),
        ("cff", "Net cash used in financing activities", "CFF"),
        ("net", "Net (decrease) / increase in cash and cash equivalents", "NET"),
        ("open", f"Cash and cash equivalents at {open_label}", f"={pos('cash','D')}"),
        ("close", f"Cash and cash equivalents at {end_label}", "CLOSE"),
    ]
    r = 6
    for item_ in rows:
        key, label, *f = item_
        F[key] = r
        r += 1
    for item_ in rows:
        key, label, *f = item_
        r = F[key]
        if key in ("h", "h2", "h3"):
            ws.cell(row=r, column=1, value=label)
            for ci in (1, 2, 3):
                ws.cell(row=r, column=ci).fill = S.fill(C.GREY)
            ws.cell(row=r, column=1).font = S.font(True, C.NAVY)
            continue
        form = f[0]
        if form == "SUM":
            form = f"=SUM(C{F['pbt']}:C{F['pay']})"
        elif form == "CFO":
            form = f"=C{F['cgo']}+C{F['taxp']}"
        elif form == "CFI":
            form = f"=C{F['capex']}"
        elif form == "CFF":
            form = f"=SUM(C{F['loan']}:C{F['shr']})"
        elif form == "NET":
            form = f"=C{F['cfo']}+C{F['cfi']}+C{F['cff']}"
        elif form == "CLOSE":
            form = f"=C{F['open']}+C{F['net']}"
        bold = key in ("cgo", "cfo", "cfi", "cff", "net", "close")
        ws.cell(row=r, column=1, value=label).font = S.font(bold, C.INK)
        ws.cell(row=r, column=1).alignment = Alignment(indent=0 if bold else 1)
        ws[f"C{r}"] = form
        ws[f"C{r}"].number_format = S.NUM
        ws[f"C{r}"].font = S.font(bold)
        if bold:
            for ci in (1, 2, 3):
                ws.cell(row=r, column=ci).border = Border(top=S.thin)
        if key == "close":
            for ci in (1, 2, 3):
                ws.cell(row=r, column=ci).border = Border(top=S.thin, bottom=S.med)
                ws.cell(row=r, column=ci).fill = S.fill(C.LIGHT)
    rr = F["close"] + 2
    ws[f"A{rr}"] = "Check: closing cash per SOCF - cash per SOFP"
    ws[f"C{rr}"] = f"=C{F['close']}-SOFP!C{P['cash']}"
    ws[f"C{rr}"].number_format = S.NUM
    ws[f"A{rr}"].font = S.font(False, C.MID, 8, True)
    F["chk"] = rr

    # ---------------------------------------------------------------- Notes
    ws = ws_nt
    sheet_head(ws, "Selected Notes to the Financial Statements", f"{ytd_label}  |  {cur}  |  Illustrative sample data", {"A": 56, "B": 20, "C": 20, "D": 20})
    r = 5
    def nhead(txt, cols=("", ytd_label, py_label)):
        nonlocal r
        ws.cell(row=r, column=1, value=txt)
        for i, h in enumerate(cols[1:], 2):
            ws.cell(row=r, column=i, value=h)
        S.header_row(ws, r, 1, 1 + len(cols) - 1, 24)
        r += 1
    def nrow(label, fb=None, fc=None, bold=False):
        nonlocal r
        ws.cell(row=r, column=1, value=label).font = S.font(bold)
        for col, f in (("B", fb), ("C", fc)):
            if f is not None:
                ws[f"{col}{r}"] = f
                ws[f"{col}{r}"].number_format = S.NUM
                ws[f"{col}{r}"].font = S.font(bold)
        if bold:
            for ci in (1, 2, 3):
                ws.cell(row=r, column=ci).border = Border(top=S.thin)
        r += 1
        return r - 1
    N = {}
    nhead("1. Basis of preparation")
    for t in (f"These are unaudited management accounts of {model.company} prepared in accordance with IFRS Accounting Standards as issued by the IASB (illustrative).",
              f"Reporting currency: {cur}.  Period: {ytd_label}.  The tax charge is computed monthly at the statutory rate input on the Config sheet (illustrative).",
              "All data in this workbook is FICTITIOUS and created for the AICA Level 2 capstone project."):
        ws.cell(row=r, column=1, value=t).font = S.font(False, C.INK, 9)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 28
        r += 1
    r += 1
    nhead("2. Revenue by profit centre")
    first = r
    for pc in C.OPERATING_PCS:
        nrow(f"{C.PROFIT_CENTERS[pc][0]} ({pc})", f'=-SUMIFS(TCur,TCap,"{REV}",TPC,"{pc}")', f'=-SUMIFS(TPY,TCap,"{REV}",TPC,"{pc}")')
    N["rev"] = nrow("Total revenue", f"=SUM(B{first}:B{r-1})", f"=SUM(C{first}:C{r-1})", True)
    r += 1
    nhead("3. Employee benefits expense")
    first = r
    for gl, lab in ((5020, "Direct labour"), (6010, "Salaries & benefits - support staff"), (6012, "End of service benefits charge")):
        nrow(lab, f"=SUMIFS(TCur,TGL,{gl})", None)
    N["emp"] = nrow("Total employee benefits expense", f"=SUM(B{first}:B{r-1})", None, True)
    r += 1
    nhead("4. Other operating expenses", ("", ytd_label, ""))
    first = r
    for gl, lab in ((5040, "Fuel & vehicle running"), (5050, "Equipment hire & maintenance"), (6020, "Rent"), (6030, "Utilities"),
                    (6040, "Repairs & maintenance"), (6050, "Insurance"), (6060, "Travel"), (6070, "Professional fees"),
                    (6080, "Marketing"), (6090, "IT & communication"), (6110, "Other general expenses")):
        nrow(lab, f"=SUMIFS(TCur,TGL,{gl})", None)
    N["oth"] = nrow("Total other operating expenses", f"=SUM(B{first}:B{r-1})", None, True)
    r += 1
    nhead("5. Property, plant and equipment", ("", "Cost", "Acc. depreciation", "Net book value"))
    c5 = nrow(f"Balance at {open_label}", "=SUMIFS(TOpen,TGL,1500)", "=-SUMIFS(TOpen,TGL,1590)")
    ws[f"D{c5}"] = f"=B{c5}-C{c5}"
    c6 = nrow("Additions / depreciation charge for the period", "=SUMIFS(TCur,TGL,1500)-SUMIFS(TOpen,TGL,1500)", "=-(SUMIFS(TCur,TGL,1590)-SUMIFS(TOpen,TGL,1590))")
    ws[f"D{c6}"] = f"=B{c6}-C{c6}"
    c7 = nrow(f"Balance at {end_label}", f"=B{c5}+B{c6}", f"=C{c5}+C{c6}", True)
    ws[f"D{c7}"] = f"=B{c7}-C{c7}"
    for rr_ in (c5, c6, c7):
        ws[f"D{rr_}"].number_format = S.NUM
        ws[f"D{rr_}"].font = S.font(rr_ == c7)
    N["ppe"] = c7
    r += 1
    nhead("6. Trade and other receivables", ("", end_label, open_label))
    t0 = nrow("Trade receivables", "=SUMIFS(TCur,TGL,1100)", "=SUMIFS(TOpen,TGL,1100)")
    nrow("Prepayments and advances", "=SUMIFS(TCur,TGL,1110)", "=SUMIFS(TOpen,TGL,1110)")
    N["rec"] = nrow("Total", f"=SUM(B{t0}:B{r-1})", f"=SUM(C{t0}:C{r-1})", True)
    r += 1
    nhead("7. Borrowings (bank term loan)", ("", end_label, open_label))
    b0 = nrow("Current portion", "=-SUMIFS(TCur,TGL,2100)", "=-SUMIFS(TOpen,TGL,2100)")
    nrow("Non-current portion", "=-SUMIFS(TCur,TGL,2110)", "=-SUMIFS(TOpen,TGL,2110)")
    N["bor"] = nrow("Total borrowings", f"=SUM(B{b0}:B{r-1})", f"=SUM(C{b0}:C{r-1})", True)
    nrow("Repayments during the period", f"=C{N['bor']}-B{N['bor']}")
    nrow(f"Finance costs for the period ({ytd_label})", f"=-SOPL!C{PL['fc']}")
    r += 1
    nhead("8. Income tax", ("", ytd_label, ""))
    tr = nrow("Statutory tax rate (input - see Config sheet of source TB)", None, None)
    ws[f"B{tr}"] = model.tax_rate
    ws[f"B{tr}"].number_format = "0.0%"
    ws[f"B{tr}"].font = S.font(False, "0000FF")
    ws[f"B{tr}"].comment = Comment("Illustrative rate taken from the Config sheet of the input TB. Confirm the applicable statutory rate before real use.", "MIS Automation")
    tp = nrow("Profit before tax", f"=SOPL!C{PL['pbt']}")
    te = nrow("Tax at statutory rate", f"=B{tp}*B{tr}")
    ta = nrow("Tax expense per statement of profit or loss", f"=-SOPL!C{PL['tax']}")
    nrow("Difference (permanent / timing items)", f"=B{ta}-B{te}")
    er = nrow("Effective tax rate", f"=IF(B{tp}=0,0,B{ta}/B{tp})")
    ws[f"B{er}"].number_format = "0.0%"
    r += 1
    nrow(f"Current tax liability at {open_label}", f"=SOFP!D{P['tax']}")
    nrow("Charge for the period", f"=B{ta}")
    nrow("Tax paid during the period (derived)", f"=-(B{r-2}+B{r-1}-SOFP!C{P['tax']})")
    N["taxcl"] = nrow(f"Current tax liability at {end_label}", f"=SUM(B{r-3}:B{r-1})", None, True)
    r += 1
    nhead("9. Employees' end of service benefits", ("", ytd_label, ""))
    e0 = nrow(f"Provision at {open_label}", f"=SOFP!D{P['eosb']}")
    nrow("Charge for the period (GL 6012)", "=SUMIFS(TCur,TGL,6012)")
    nrow("Payments made (derived)", f"=-(B{r-2}+B{r-1}-SOFP!C{P['eosb']})")
    N["eosb"] = nrow(f"Provision at {end_label}", f"=SUM(B{e0}:B{r-1})", None, True)

    # ---------------------------------------------------------------- Checks
    ws = ws_ck
    sheet_head(ws, "Statement Integrity Checks", "Every check must read PASS", {"A": 66, "B": 20, "C": 20, "D": 14, "E": 10})
    ws["A5"] = "OVERALL STATUS"
    ws["A5"].font = S.font(True, C.NAVY, 12)
    ws["C5"] = '=IF(COUNTIF(E8:E30,"FAIL")=0,"ALL CHECKS PASSED","CHECK FAILURES - REVIEW")'
    ws["C5"].font = S.font(True, C.GREEN, 12)
    ws.conditional_formatting.add("C5", CellIsRule(operator="equal", formula=['"CHECK FAILURES - REVIEW"'], font=Font(name=S.FONT, bold=True, color=C.RED)))
    S.add_name(wb, "FSChk", "Checks!$C$5")
    col_heads(ws, 7, ["Check", "Value A", "Value B", "Difference", "Status"])
    ctrl = model.metrics["ytd"]["Actual"]
    cf = model.metrics["cf"]
    checks = [
        ("SOFP balances at closing (assets = equity + liabilities)", f"=SOFP!C{P['ta']}", f"=SOFP!C{P['tel']}"),
        ("SOFP balances at opening", f"=SOFP!D{P['ta']}", f"=SOFP!D{P['tel']}"),
        ("SOCF closing cash = SOFP cash", f"=SOCF!C{F['close']}", f"=SOFP!C{P['cash']}"),
        ("SOCE closing equity = SOFP equity", "=SOCE!E10", f"=SOFP!C{P['eq']}"),
        ("Profit for the period = MIS profit after tax (control, Python)", f"=SOPL!C{PL['pat']}", float(ctrl["PAT"])),
        ("Revenue per SOPL = MIS revenue (control, Python)", f"=SOPL!C{PL['Revenue']}", float(ctrl["REV"])),
        ("Operating profit + depreciation = MIS EBITDA (control, Python)", f"=SOPL!C{PL['op']}-SOPL!C{PL['Depreciation']}", float(ctrl["EBITDA"])),
        ("Closing cash per SOCF = Python cash-flow engine", f"=SOCF!C{F['close']}", float(cf["Closing cash"])),
        ("Note 2 revenue total = SOPL revenue", f"=Notes!B{N['rev']}", f"=SOPL!C{PL['Revenue']}"),
        ("Note 3 employee benefits = SOPL", f"=Notes!B{N['emp']}", f"=-SOPL!C{PL['Employee benefits expense']}"),
        ("Note 4 other operating expenses = SOPL", f"=Notes!B{N['oth']}", f"=-SOPL!C{PL['Other operating expenses']}"),
        ("Note 5 PPE net book value = SOFP", f"=Notes!D{N['ppe']}", f"=SOFP!C{P['ppe']}"),
        ("Note 6 receivables = SOFP", f"=Notes!B{N['rec']}", f"=SOFP!C{P['rec']}"),
        ("Note 7 borrowings = SOFP", f"=Notes!B{N['bor']}", f"=SOFP!C{P['bc']}+SOFP!C{P['bnc']}"),
        ("Accumulated depreciation movement = depreciation expense", "=-(SUMIFS(TCur,TGL,1590)-SUMIFS(TOpen,TGL,1590))", f"=-SOPL!C{PL['Depreciation']}"),
        ("Legal reserve and retained earnings b/f unchanged (no unmodelled equity movement)",
         '=(SUMIFS(TCur,TGL,3020)+SUMIFS(TCur,TGL,3030))-(SUMIFS(TOpen,TGL,3020)+SUMIFS(TOpen,TGL,3030))', 0),
    ]
    for i, (name, a_, b_) in enumerate(checks):
        r = 8 + i
        ws[f"A{r}"] = name
        ws[f"B{r}"], ws[f"C{r}"] = a_, b_
        ws[f"D{r}"] = f"=B{r}-C{r}"
        ws[f"E{r}"] = f'=IF(ABS(D{r})<1,"PASS","FAIL")'
        for c in "BCD":
            ws[f"{c}{r}"].number_format = S.NUM
            ws[f"{c}{r}"].font = S.font(False, "0000FF" if (c == "C" and not str(b_).startswith("=") and b_ != 0) else C.GREEN)
        ws[f"A{r}"].font = S.font()
        ws[f"E{r}"].font = S.font(True)
    ws.conditional_formatting.add("E8:E30", CellIsRule(operator="equal", formula=['"PASS"'], font=Font(name=S.FONT, bold=True, color=C.GREEN)))
    ws.conditional_formatting.add("E8:E30", CellIsRule(operator="equal", formula=['"FAIL"'], font=Font(name=S.FONT, bold=True, color=C.RED)))

    # ---------------------------------------------------------------- Cover
    ws = ws_cov
    ws.sheet_view.showGridLines = False
    S.setw(ws, {"A": 3, "B": 30, "C": 60})
    ws["B2"] = model.company
    ws["B2"].font = S.font(True, C.NAVY, 22)
    ws["B3"] = "Financial Statements (IFRS presentation)"
    ws["B3"].font = S.font(False, C.TEAL, 14)
    ws["B4"] = "ILLUSTRATIVE SAMPLE DATA - fictitious company created for the AICA Level 2 capstone"
    ws["B4"].font = S.font(True, C.RED, 9)
    info = [("Period", ytd_label), ("Reporting date", end_label), ("Currency", cur), ("Basis", "Unaudited management accounts"),
            ("Source file", model.inp.source), ("Generated on", datetime.now().strftime("%d-%b-%Y %H:%M")), ("Integrity checks", "=FSChk")]
    for i, (k, v) in enumerate(info):
        ws.cell(row=6 + i, column=2, value=k).font = S.font(True, C.NAVY)
        ws.cell(row=6 + i, column=3, value=v).font = S.font(i == 6)
        ws.cell(row=6 + i, column=3).alignment = Alignment(horizontal="left")
    ws["B15"], ws["C15"] = "CONTENTS", ""
    ws["B15"].font = S.font(True, "FFFFFF")
    ws["B15"].fill = S.fill(C.NAVY)
    ws["C15"].fill = S.fill(C.NAVY)
    for i, (n_, d_) in enumerate([("SOFP", "Statement of financial position"), ("SOPL", "Statement of profit or loss and OCI"),
                                  ("SOCE", "Statement of changes in equity"), ("SOCF", "Statement of cash flows (indirect method)"),
                                  ("Notes", "Selected notes: revenue, costs, PPE, receivables, borrowings, tax, EOSB"),
                                  ("TB_Mapped", "Trial balance mapped to FS captions (feeds every formula)"),
                                  ("Checks", "Integrity checks")]):
        c = ws.cell(row=16 + i, column=2, value=n_)
        c.hyperlink = f"#'{n_}'!A1"
        c.font = Font(name=S.FONT, color=C.TEAL, underline="single", size=10)
        ws.cell(row=16 + i, column=3, value=d_).font = S.font()

    for w in wb.worksheets:
        w.sheet_properties.tabColor = {"Cover": C.NAVY, "Checks": C.AMBER, "TB_Mapped": C.MID}.get(w.title, C.TEAL)
        w.page_setup.orientation = "portrait" if w.title in ("SOFP", "SOPL", "SOCF", "Notes") else "landscape"
        w.page_setup.fitToWidth = 1
        w.page_setup.fitToHeight = 0
        w.sheet_properties.pageSetUpPr.fitToPage = True
    wb.active = 0
    wb.calculation.fullCalcOnLoad = True   # Excel recalculates on open
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
