"""MIS Excel workbook - formula driven.

Every number on PnL_Summary / PC_Matrix / Monthly_Trend / BS_KPIs / Dashboard is a live Excel
formula (SUMIFS over the tidy `Data` sheet).  Change the reporting month on `Cover` and the
whole pack re-computes.  Blue = input, black = formula, green = cross-sheet link.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter as L

from . import config as C
from . import excel_style as S
from .commentary import build_commentary
from .engine import Model

SPEC = C.MIS_SPEC
KEY_ROWS = {"GP", "EBITDA", "EBIT", "PBT", "PAT"}
SUM_ROWS = {"TDC", "TOH"}
DIR = {k: d for k, _l, d, _kind, _e in SPEC}


# ======================================================================================
# generic P&L block writer
# ======================================================================================
def write_pnl_block(ws, top, cols, leaf_fn, label_col=1, last_col=None):
    """Write the MIS_SPEC rows starting at `top`.  Returns {key: row}."""
    rows, r = {}, top
    last_col = last_col or max(ws[f"{c}1"].column for c in cols)
    for key, label, d, kind, expr in SPEC:
        if kind == "section":
            c = ws.cell(row=r, column=label_col, value=label)
            for ci in range(label_col, last_col + 1):
                ws.cell(row=r, column=ci).fill = S.fill(C.LIGHT)
            c.font = S.font(True, C.TEAL, 9)
            rows[key] = r
            r += 1
            continue
        rows[key] = r
        r += 1
    # second pass: write cells (needs complete row map for sum expressions)
    for key, label, d, kind, expr in SPEC:
        if kind == "section":
            continue
        r = rows[key]
        lab = ws.cell(row=r, column=label_col, value=label)
        ws.cell(row=r, column=label_col + 1, value=d).font = S.font(False, "BBBBBB", 7)
        is_key, is_sum = key in KEY_ROWS, key in SUM_ROWS
        lab.font = S.font(is_key or is_sum or key == "REV", C.NAVY if is_key else C.INK)
        lab.alignment = Alignment(indent=0 if (is_key or is_sum or key == "REV") else 1)
        if kind == "pct":
            lab.font = S.font(False, C.MID, 9, True)
            lab.alignment = Alignment(indent=1)
        for col in cols:
            if kind == "leaf":
                f = "=" + leaf_fn(col, r)
            else:
                f = "=" + _subst(expr, rows, col)
            cell = ws[f"{col}{r}"]
            cell.value = f
            cell.number_format = S.PCT if kind == "pct" else S.NUM
            cell.font = S.font(is_key or is_sum or key == "REV", C.MID if kind == "pct" else C.INK, 9 if kind == "pct" else 10, kind == "pct")
        if is_key:
            for ci in range(label_col, last_col + 1):
                cell = ws.cell(row=r, column=ci)
                cell.fill = S.fill(C.LIGHT)
                cell.border = Border(top=S.thin, bottom=S.thin)
        elif is_sum:
            for ci in range(label_col, last_col + 1):
                ws.cell(row=ws.cell(row=r, column=ci).row, column=ci).border = Border(top=S.thin)
    return rows


def _subst(expr, rows, col):
    out = expr
    for k in sorted(rows, key=len, reverse=True):
        out = out.replace("{" + k + "}", f"{col}{rows[k]}")
    return out


def add_var_conditional(ws, rng):
    ws.conditional_formatting.add(rng, CellIsRule(operator="lessThan", formula=["0"], font=Font(name=S.FONT, color=C.RED)))
    ws.conditional_formatting.add(rng, CellIsRule(operator="greaterThan", formula=["0"], font=Font(name=S.FONT, color=C.GREEN)))


# ======================================================================================
def build_mis(model: Model, path: Path | str, validation: list | None = None) -> Path:
    com = build_commentary(model)
    wb = Workbook()
    rep = model.rep_month
    pcs = C.PC_ORDER
    months = list(range(1, rep + 1))
    mname = lambda m: f"{C.MONTH_NAMES[m-1]}-{str(model.fy)[2:]}"

    ws_cover = wb.active
    ws_cover.title = "Cover"
    ws_dash = wb.create_sheet("Dashboard")
    ws_pl = wb.create_sheet("PnL_Summary")
    ws_pc = wb.create_sheet("PC_Matrix")
    ws_tr = wb.create_sheet("Monthly_Trend")
    ws_bs = wb.create_sheet("BS_KPIs")
    ws_cm = wb.create_sheet("Commentary")
    ws_ck = wb.create_sheet("Checks")
    ws_d = wb.create_sheet("Data")
    ws_db = wb.create_sheet("Data_BS")

    # ----------------------------------------------------------------------- Data sheet
    hdr = ["Scenario", "Month", "Profit Center", "GL", "GL Name", "MIS Line", "MIS Section", "Amount (OMR)"]
    for i, h in enumerate(hdr, 1):
        ws_d.cell(row=1, column=i, value=h)
    S.header_row(ws_d, 1, 1, len(hdr))
    order = {"Actual": 0, "Budget": 1, "PY": 2}
    df = model.pnl.copy()
    df["o"] = df["Scenario"].map(order)
    df = df.sort_values(["o", "Month", "PC", "GL"])
    for r, row in enumerate(df.itertuples(index=False), 2):
        vals = [row.Scenario, int(row.Month), row.PC, int(row.GL), row._4, row._5, row._6, float(row.Amount)]
        for c, v in enumerate(vals, 1):
            cell = ws_d.cell(row=r, column=c, value=v)
            cell.font = S.font(False, "0000FF" if c == 8 else C.INK, 9)
        ws_d.cell(row=r, column=8).number_format = S.NUM
    nD = len(df) + 1
    S.setw(ws_d, {"A": 11, "B": 8, "C": 13, "D": 8, "E": 36, "F": 32, "G": 14, "H": 16})
    ws_d.freeze_panes = "A2"
    ws_d.auto_filter.ref = f"A1:H{nD}"
    S.add_name(wb, "DScen", f"Data!$A$2:$A${nD}")
    S.add_name(wb, "DMonth", f"Data!$B$2:$B${nD}")
    S.add_name(wb, "DPC", f"Data!$C$2:$C${nD}")
    S.add_name(wb, "DLine", f"Data!$F$2:$F${nD}")
    S.add_name(wb, "DAmt", f"Data!$H$2:$H${nD}")

    # ----------------------------------------------------------------------- Data_BS
    for i, h in enumerate(["GL", "GL Name", "FS Caption", "FS Group", "Opening (Dr+/Cr-)", "Closing (Dr+/Cr-)"], 1):
        ws_db.cell(row=1, column=i, value=h)
    S.header_row(ws_db, 1, 1, 6)
    for r, row in enumerate(model.bs.itertuples(index=False), 2):
        vals = [int(row.GL), row._1, row._2, row._3, float(row.Opening), float(row.Closing)]
        for c, v in enumerate(vals, 1):
            cell = ws_db.cell(row=r, column=c, value=v)
            cell.font = S.font(False, "0000FF" if c >= 5 else C.INK, 9)
            if c >= 5:
                cell.number_format = S.NUM
    nB = len(model.bs) + 1
    S.setw(ws_db, {"A": 8, "B": 38, "C": 38, "D": 14, "E": 18, "F": 18})
    ws_db.freeze_panes = "A2"
    S.add_name(wb, "BGL", f"Data_BS!$A$2:$A${nB}")
    S.add_name(wb, "BCap", f"Data_BS!$C$2:$C${nB}")
    S.add_name(wb, "BOpen", f"Data_BS!$E$2:$E${nB}")
    S.add_name(wb, "BClose", f"Data_BS!$F$2:$F${nB}")

    # ----------------------------------------------------------------------- Cover
    ws = ws_cover
    ws.sheet_view.showGridLines = False
    S.setw(ws, {"A": 3, "B": 30, "C": 46, "D": 3, "E": 60})
    ws["B2"] = model.company
    ws["B2"].font = S.font(True, C.NAVY, 22)
    ws["B3"] = "Management Information System (MIS) Pack"
    ws["B3"].font = S.font(False, C.TEAL, 14)
    ws["B4"] = "ILLUSTRATIVE SAMPLE DATA - fictitious company created for the AICA Level 2 capstone"
    ws["B4"].font = S.font(True, C.RED, 9)
    info = [
        ("Financial year", model.fy, False),
        ("Reporting month (1-12)  [input]", rep, True),
        ("Reporting period", '=TEXT(DATE(FYear,RepMonth,1),"mmmm yyyy")&" (year to date from January)"', False),
        ("Currency", model.currency, False),
        ("Basis of preparation", model.inp.config.get("Basis of preparation", C.COMPANY["basis"]), False),
        ("Source file", model.inp.source, False),
        ("Generated on", datetime.now().strftime("%d-%b-%Y %H:%M"), False),
        ("Integrity checks", "=ChkStatus", False),
    ]
    for i, (k, v, inp_) in enumerate(info):
        r = 6 + i
        ws.cell(row=r, column=2, value=k).font = S.font(True, C.NAVY)
        c = ws.cell(row=r, column=3, value=v)
        c.font = S.font(i == 7, "0000FF" if inp_ or i == 0 else C.INK, 11 if i < 2 else 10)
        c.alignment = Alignment(horizontal="left")
        if inp_:
            c.fill = S.fill("FFFF00")
            c.comment = Comment("Change this month number (1-12) and every sheet recalculates. "
                                "Data is loaded up to the month in the TB; Balance sheet shown as at the last TB period.", "MIS Automation")
    S.add_name(wb, "FYear", "Cover!$C$6")
    S.add_name(wb, "RepMonth", "Cover!$C$7")
    S.add_name(wb, "ChkStatus", "Checks!$C$4")
    ws["B16"] = "CONTENTS"
    ws["B16"].font = S.font(True, "FFFFFF")
    ws["B16"].fill = S.fill(C.NAVY)
    ws["C16"].fill = S.fill(C.NAVY)
    index = [("Dashboard", "KPI tiles and four charts - one-page management view"),
             ("PnL_Summary", "Month and YTD: Actual vs Budget vs Prior Year with Fav/(Adv) variances"),
             ("PC_Matrix", "Profit-centre P&L: Actual, Budget and variance by profit centre"),
             ("Monthly_Trend", "Month-by-month Actual / Budget / Prior Year trend"),
             ("BS_KPIs", "Working-capital days, liquidity and leverage ratios"),
             ("Commentary", "Auto-generated headlines, top variance drivers, recommended actions"),
             ("Checks", "Reconciliation and integrity checks (must all PASS)"),
             ("Data / Data_BS", "Tidy source data feeding every formula")]
    for i, (n, d) in enumerate(index):
        r = 17 + i
        c = ws.cell(row=r, column=2, value=n.split(" /")[0])
        c.hyperlink = f"#'{n.split(' /')[0]}'!A1"
        c.font = Font(name=S.FONT, color=C.TEAL, underline="single", size=10)
        ws.cell(row=r, column=3, value=d).font = S.font(False, C.INK, 10)
    ws["B27"] = "Colour legend:"
    ws["B27"].font = S.font(True, C.NAVY)
    ws["C27"] = "Blue = input / source data    Black = formula    Green = link to another sheet    Yellow = user input cell"
    ws["C27"].font = S.font(False, C.MID, 9, True)
    ws["B28"] = "Variance sign convention:"
    ws["B28"].font = S.font(True, C.NAVY)
    ws["C28"] = "Fav/(Adv): positive = favourable to profit, (negative) = adverse - for income AND cost lines."
    ws["C28"].font = S.font(False, C.MID, 9, True)

    # ----------------------------------------------------------------------- PnL_Summary
    ws = ws_pl
    S.title_block(ws, "Profit & Loss - Actual vs Budget vs Prior Year", "")
    ws["A2"] = '=FYear&"  |  "&TEXT(DATE(FYear,RepMonth,1),"mmmm yyyy")&"  |  ' + model.currency + '  |  Fav/(Adv) variances"'
    ws["A2"].font = S.font(False, C.MID, 10, True)
    S.setw(ws, {"A": 34, "B": 0.1, "C": 13, "D": 13, "E": 13, "F": 9, "G": 13, "H": 9, "I": 2,
                "J": 14, "K": 14, "L": 14, "M": 9, "N": 14, "O": 9})
    ws.column_dimensions["B"].hidden = True
    ws.merge_cells("C4:H4")
    ws.merge_cells("J4:O4")
    ws["C4"] = '="MONTH  -  "&TEXT(DATE(FYear,RepMonth,1),"mmm yyyy")'
    ws["J4"] = '="YEAR TO DATE  -  Jan to "&TEXT(DATE(FYear,RepMonth,1),"mmm yyyy")'
    for c in ("C4", "J4"):
        ws[c].font = S.font(True, "FFFFFF")
        ws[c].alignment = Alignment(horizontal="center")
        ws[c].fill = S.fill(C.TEAL)
    for col in "DEFGH":
        ws[f"{col}4"].fill = S.fill(C.TEAL)
    for col in "KLMNO":
        ws[f"{col}4"].fill = S.fill(C.TEAL)
    heads = {"A": "OMR", "C": "Actual", "D": "Budget", "E": "Var Fav/(Adv)", "F": "Var %", "G": "Prior year",
             "H": "vs PY %", "J": "Actual", "K": "Budget", "L": "Var Fav/(Adv)", "M": "Var %", "N": "Prior year", "O": "vs PY %"}
    for c, t in heads.items():
        ws[f"{c}5"] = t
    S.header_row(ws, 5, 1, 15)
    ws["I5"].fill = S.fill("FFFFFF")
    scen = {"C": "Actual", "D": "Budget", "G": "PY", "J": "Actual", "K": "Budget", "N": "PY"}

    def leaf_pl(col, r):
        crit = "RepMonth" if col in "CDG" else '"<="&RepMonth'
        return f'SUMIFS(DAmt,DScen,"{scen[col]}",DLine,$A{r},DMonth,{crit})'
    pl_rows = write_pnl_block(ws, 6, list(scen), leaf_pl, last_col=15)
    for key, r in pl_rows.items():
        kind = next(k for kk, _l, _d, k, _e in SPEC if kk == key)
        if kind == "section":
            continue
        for (a, b, v, vp, p, pp) in (("C", "D", "E", "F", "G", "H"), ("J", "K", "L", "M", "N", "O")):
            if kind == "pct":
                ws[f"{v}{r}"] = f"={a}{r}-{b}{r}"
                ws[f"{pp}{r}"] = f"={a}{r}-{p}{r}"
                for cc in (v, pp):
                    ws[f"{cc}{r}"].number_format = S.PCT
                    ws[f"{cc}{r}"].font = S.font(False, C.MID, 9, True)
            else:
                ws[f"{v}{r}"] = f"=({a}{r}-{b}{r})*$B{r}"
                ws[f"{vp}{r}"] = f"=IF({b}{r}=0,0,{v}{r}/ABS({b}{r}))"
                ws[f"{pp}{r}"] = f"=IF({p}{r}=0,0,({a}{r}-{p}{r})*$B{r}/ABS({p}{r}))"
                ws[f"{v}{r}"].number_format = S.NUM
                ws[f"{vp}{r}"].number_format = S.PCT
                ws[f"{pp}{r}"].number_format = S.PCT
                bold = key in KEY_ROWS or key in SUM_ROWS or key == "REV"
                for cc in (v, vp, pp):
                    ws[f"{cc}{r}"].font = S.font(bold)
            if key in KEY_ROWS:
                for cc in (v, vp, pp):
                    ws[f"{cc}{r}"].fill = S.fill(C.LIGHT)
                    ws[f"{cc}{r}"].border = Border(top=S.thin, bottom=S.thin)
    last_pl = max(pl_rows.values())
    for rng in (f"E6:F{last_pl}", f"H6:H{last_pl}", f"L6:M{last_pl}", f"O6:O{last_pl}"):
        add_var_conditional(ws, rng)
    ws.freeze_panes = "C6"
    ws[f"A{last_pl+2}"] = ("Notes: Fav/(Adv) = favourable / (adverse) to profit.  Margin rows show percentage-point (pp) differences.  "
                           "Source: sheet 'Data' (TB movements, Budget, Prior Year).")
    ws[f"A{last_pl+2}"].font = S.font(False, C.MID, 8, True)

    # ----------------------------------------------------------------------- PC_Matrix
    ws = ws_pc
    S.title_block(ws, "Profit-Centre P&L - Year to Date", "")
    ws["A2"] = '="YTD to "&TEXT(DATE(FYear,RepMonth,1),"mmmm yyyy")&"  |  ' + model.currency + '"'
    ws["A2"].font = S.font(False, C.MID, 10, True)
    pc_cols = [L(3 + i) for i in range(len(pcs))]        # C..H
    tot_col = L(3 + len(pcs))                            # I
    S.setw(ws, {"A": 34, "B": 0.1, **{c: 15 for c in pc_cols}, tot_col: 16})
    ws.column_dimensions["B"].hidden = True

    def pc_header(top, title):
        ws.cell(row=top, column=1, value=title)
        for i, pc in enumerate(pcs):
            ws[f"{pc_cols[i]}{top}"] = pc
            ws[f"{pc_cols[i]}{top+1}"] = C.PROFIT_CENTERS[pc][0]
        ws[f"{tot_col}{top}"] = "TOTAL"
        ws[f"{tot_col}{top+1}"] = "Company"
        S.header_row(ws, top, 1, 3 + len(pcs), 20)
        S.header_row(ws, top + 1, 1, 3 + len(pcs), 30)
        for c in range(2, 4 + len(pcs)):
            ws.cell(row=top + 1, column=c).font = S.font(False, "FFFFFF", 8)
            ws.cell(row=top + 1, column=c).fill = S.fill(C.TEAL)
        ws.cell(row=top + 1, column=1).fill = S.fill(C.TEAL)

    def mk_leaf(scenario, hdr_row):
        def leaf(col, r):
            if col == tot_col:
                return f"SUM({pc_cols[0]}{r}:{pc_cols[-1]}{r})"
            return f'SUMIFS(DAmt,DScen,"{scenario}",DLine,$A{r},DPC,{col}${hdr_row},DMonth,"<="&RepMonth)'
        return leaf
    all_cols = pc_cols + [tot_col]
    blocks = {}
    top = 4
    for scenario, title in (("Actual", "A. ACTUAL - YTD"), ("Budget", "B. BUDGET - YTD")):
        pc_header(top, title)
        blocks[scenario] = (top, write_pnl_block(ws, top + 2, all_cols, mk_leaf(scenario, top), last_col=3 + len(pcs)))
        top = max(blocks[scenario][1].values()) + 3
    pc_header(top, "C. VARIANCE Fav/(Adv) - Actual vs Budget")
    var_top = top
    rowsA, rowsB = blocks["Actual"][1], blocks["Budget"][1]
    vr = {}
    r = top + 2
    for key, label, d, kind, expr in SPEC:
        vr[key] = r
        r += 1
    for key, label, d, kind, expr in SPEC:
        rr = vr[key]
        if kind == "section":
            ws.cell(row=rr, column=1, value=label).font = S.font(True, C.TEAL, 9)
            for ci in range(1, 4 + len(pcs)):
                ws.cell(row=rr, column=ci).fill = S.fill(C.LIGHT)
            continue
        ws.cell(row=rr, column=1, value=label).font = S.font(key in KEY_ROWS or key in SUM_ROWS or key == "REV")
        ws.cell(row=rr, column=1).alignment = Alignment(indent=0 if key in KEY_ROWS else 1)
        for col in all_cols:
            if kind == "pct":
                ws[f"{col}{rr}"] = f"={col}{rowsA[key]}-{col}{rowsB[key]}"
                ws[f"{col}{rr}"].number_format = S.PCT
                ws[f"{col}{rr}"].font = S.font(False, C.MID, 9, True)
            else:
                ws[f"{col}{rr}"] = f"=({col}{rowsA[key]}-{col}{rowsB[key]})*{d}"
                ws[f"{col}{rr}"].number_format = S.NUM
                ws[f"{col}{rr}"].font = S.font(key in KEY_ROWS or key in SUM_ROWS)
        if key in KEY_ROWS:
            for ci in range(1, 4 + len(pcs)):
                ws.cell(row=rr, column=ci).fill = S.fill(C.LIGHT)
    add_var_conditional(ws, f"C{var_top+2}:{tot_col}{max(vr.values())}")
    ws.freeze_panes = "C4"
    pcA = rowsA

    # ----------------------------------------------------------------------- Monthly_Trend
    ws = ws_tr
    S.title_block(ws, "Monthly Trend", "")
    ws["A2"] = f"{model.currency}  |  Jan to {mname(rep)}  |  YTD column respects the reporting month on Cover"
    ws["A2"].font = S.font(False, C.MID, 10, True)
    m_cols = [L(3 + i) for i in range(len(months))]
    ytd_col = L(3 + len(months))
    S.setw(ws, {"A": 34, "B": 0.1, **{c: 12 for c in m_cols}, ytd_col: 14})
    ws.column_dimensions["B"].hidden = True
    tr_blocks = {}
    top = 4
    for scenario, title in (("Actual", "A. ACTUAL"), ("Budget", "B. BUDGET"), ("PY", "C. PRIOR YEAR")):
        ws.cell(row=top, column=1, value=title)
        ws.cell(row=top + 1, column=1, value="Month #")
        for i, m in enumerate(months):
            ws[f"{m_cols[i]}{top}"] = mname(m)
            ws[f"{m_cols[i]}{top+1}"] = m
            ws[f"{m_cols[i]}{top+1}"].font = S.font(False, "BBBBBB", 7)
            ws[f"{m_cols[i]}{top+1}"].alignment = Alignment(horizontal="center")
        ws[f"{ytd_col}{top}"] = "YTD"
        S.header_row(ws, top, 1, 3 + len(months))
        ws.cell(row=top + 1, column=1).font = S.font(False, "BBBBBB", 7)
        hdr_r = top + 1

        def mk(scn, hr):
            def leaf(col, r):
                if col == ytd_col:
                    return f'SUMIFS({m_cols[0]}{r}:{m_cols[-1]}{r},${m_cols[0]}${hr}:${m_cols[-1]}${hr},"<="&RepMonth)'
                return f'SUMIFS(DAmt,DScen,"{scn}",DLine,$A{r},DMonth,{col}${hr})'
            return leaf
        rows = write_pnl_block(ws, top + 2, m_cols + [ytd_col], mk(scenario, hdr_r), last_col=3 + len(months))
        tr_blocks[scenario] = rows
        top = max(rows.values()) + 3
    ws.freeze_panes = "C4"

    # ----------------------------------------------------------------------- BS_KPIs
    ws = ws_bs
    S.title_block(ws, "Balance Sheet Snapshot, Working Capital & Liquidity KPIs", "")
    ws["A2"] = (f'="Opening = 31 Dec "&(FYear-1)&"   |   Closing = latest TB period   |   Ratios use YTD P&L for the closing '
                f'column and prior-year YTD for the opening column (indicative)  |  ' + model.currency + '"')
    ws["A2"].font = S.font(False, C.MID, 10, True)
    S.setw(ws, {"A": 42, "B": 16, "C": 16, "D": 16, "E": 60})
    for i, h in enumerate(["BALANCE SHEET SNAPSHOT", "Opening", "Closing", "Change"], 1):
        ws.cell(row=4, column=i, value=h)
    S.header_row(ws, 4, 1, 4)
    snap = [("Cash and cash equivalents", 1, "Cash and cash equivalents"),
            ("Trade and other receivables", 1, "Trade and other receivables"),
            ("Inventories", 1, "Inventories"),
            ("Property, plant and equipment (net)", 1, "Property, plant and equipment"),
            ("Trade and other payables", -1, "Trade and other payables"),
            ("Current tax liability", -1, "Current tax liability"),
            ("Borrowings - current", -1, "Borrowings - current"),
            ("Borrowings - non-current", -1, "Borrowings - non-current"),
            ("Employees' end of service benefits", -1, "Employees' end of service benefits")]
    for i, (lab, sgn, cap) in enumerate(snap):
        r = 5 + i
        ws.cell(row=r, column=1, value=lab).font = S.font()
        ws[f"B{r}"] = f'={sgn}*SUMIFS(BOpen,BCap,"{cap}")'
        ws[f"C{r}"] = f'={sgn}*SUMIFS(BClose,BCap,"{cap}")'
        ws[f"D{r}"] = f"=C{r}-B{r}"
        for c in "BCD":
            ws[f"{c}{r}"].number_format = S.NUM
            ws[f"{c}{r}"].font = S.font(False, C.GREEN if c != "D" else C.INK)
    r0 = 5 + len(snap) + 1
    for i, h in enumerate(["COMPONENTS (feed the KPIs)", "Opening", "Closing", ""], 1):
        ws.cell(row=r0, column=i, value=h)
    S.header_row(ws, r0, 1, 4)
    pr = lambda k, col: f"PnL_Summary!{col}{pl_rows[k]}"
    comp = [
        ("Days in period (YTD)", "=DATE(FYear,RepMonth+1,1)-DATE(FYear,1,1)", "=DATE(FYear,RepMonth+1,1)-DATE(FYear,1,1)"),
        ("Revenue (YTD basis)", "=" + pr("REV", "N"), "=" + pr("REV", "J")),
        ("Materials & goods sold (YTD basis)", "=" + pr("MAT", "N"), "=" + pr("MAT", "J")),
        ("Purchases proxy: materials + subcontract + fuel/equipment", f"={pr('MAT','N')}+{pr('SUB','N')}+{pr('FEQ','N')}",
         f"={pr('MAT','J')}+{pr('SUB','J')}+{pr('FEQ','J')}"),
        ("EBITDA (YTD basis)", "=" + pr("EBITDA", "N"), "=" + pr("EBITDA", "J")),
        ("EBIT (YTD basis)", "=" + pr("EBIT", "N"), "=" + pr("EBIT", "J")),
        ("Finance costs (YTD basis)", "=" + pr("FIN_COST", "N"), "=" + pr("FIN_COST", "J")),
        ("Cash", '=SUMIFS(BOpen,BGL,1010)', '=SUMIFS(BClose,BGL,1010)'),
        ("Trade receivables", '=SUMIFS(BOpen,BGL,1100)', '=SUMIFS(BClose,BGL,1100)'),
        ("Inventories", '=SUMIFS(BOpen,BGL,1200)', '=SUMIFS(BClose,BGL,1200)'),
        ("Trade payables", '=-SUMIFS(BOpen,BGL,2010)', '=-SUMIFS(BClose,BGL,2010)'),
        ("Current assets", '=SUMIFS(BOpen,BGL,1010)+SUMIFS(BOpen,BGL,1100)+SUMIFS(BOpen,BGL,1110)+SUMIFS(BOpen,BGL,1200)',
         '=SUMIFS(BClose,BGL,1010)+SUMIFS(BClose,BGL,1100)+SUMIFS(BClose,BGL,1110)+SUMIFS(BClose,BGL,1200)'),
        ("Current liabilities", '=-(SUMIFS(BOpen,BGL,2010)+SUMIFS(BOpen,BGL,2020)+SUMIFS(BOpen,BGL,2040)+SUMIFS(BOpen,BGL,2100))',
         '=-(SUMIFS(BClose,BGL,2010)+SUMIFS(BClose,BGL,2020)+SUMIFS(BClose,BGL,2040)+SUMIFS(BClose,BGL,2100))'),
        ("Total borrowings", '=-(SUMIFS(BOpen,BGL,2100)+SUMIFS(BOpen,BGL,2110))', '=-(SUMIFS(BClose,BGL,2100)+SUMIFS(BClose,BGL,2110))'),
        ("Equity (incl. current-year profit)",
         '=-(SUMIFS(BOpen,BGL,3010)+SUMIFS(BOpen,BGL,3020)+SUMIFS(BOpen,BGL,3030)+SUMIFS(BOpen,BGL,3040))',
         '=-(SUMIFS(BClose,BGL,3010)+SUMIFS(BClose,BGL,3020)+SUMIFS(BClose,BGL,3030)+SUMIFS(BClose,BGL,3040))+' + pr("PAT", "J")),
    ]
    cref = {}
    for i, (lab, fo, fc) in enumerate(comp):
        r = r0 + 1 + i
        ws.cell(row=r, column=1, value=lab).font = S.font()
        ws[f"B{r}"], ws[f"C{r}"] = fo, fc
        for c in "BC":
            ws[f"{c}{r}"].number_format = S.NUM
            ws[f"{c}{r}"].font = S.font(False, C.GREEN)
        cref[lab] = r
    k0 = r0 + len(comp) + 2
    for i, h in enumerate(["KEY RATIOS", "Opening", "Closing", "Change", "Definition"], 1):
        ws.cell(row=k0, column=i, value=h)
    S.header_row(ws, k0, 1, 5)
    g = lambda lab, c: f"{c}{cref[lab]}"
    kp = [
        ("DSO - days sales outstanding", lambda c: f"={g('Trade receivables',c)}/{g('Revenue (YTD basis)',c)}*{g('Days in period (YTD)',c)}", S.NUM1, "Trade receivables / YTD revenue x days"),
        ("DIO - days inventory outstanding", lambda c: f"={g('Inventories',c)}/{g('Materials & goods sold (YTD basis)',c)}*{g('Days in period (YTD)',c)}", S.NUM1, "Inventories / YTD materials & goods sold x days"),
        ("DPO - days payables outstanding", lambda c: f"={g('Trade payables',c)}/{g('Purchases proxy: materials + subcontract + fuel/equipment',c)}*{g('Days in period (YTD)',c)}", S.NUM1, "Trade payables / YTD purchases proxy x days"),
        ("Cash conversion cycle (days)", None, S.NUM1, "DSO + DIO - DPO"),
        ("Current ratio", lambda c: f"={g('Current assets',c)}/{g('Current liabilities',c)}", '0.00"x"', "Current assets / current liabilities"),
        ("Quick ratio", lambda c: f"=({g('Current assets',c)}-{g('Inventories',c)})/{g('Current liabilities',c)}", '0.00"x"', "(Current assets - inventories) / current liabilities"),
        ("Net debt", lambda c: f"={g('Total borrowings',c)}-{g('Cash',c)}", S.NUM, "Borrowings - cash"),
        ("Net debt / annualised EBITDA", lambda c: f"=({g('Total borrowings',c)}-{g('Cash',c)})/({g('EBITDA (YTD basis)',c)}*12/RepMonth)", '0.00"x"', "Net debt / (YTD EBITDA x 12 / months)"),
        ("Gearing (debt / (debt + equity))", lambda c: f"={g('Total borrowings',c)}/({g('Total borrowings',c)}+{g('Equity (incl. current-year profit)',c)})", S.PCT, "Borrowings / (borrowings + equity)"),
        ("Interest cover", lambda c: f"={g('EBIT (YTD basis)',c)}/{g('Finance costs (YTD basis)',c)}", '0.0"x"', "EBIT / finance costs"),
    ]
    kref = {}
    for i, (lab, fn, fmt, dfn) in enumerate(kp):
        r = k0 + 1 + i
        kref[lab] = r
        ws.cell(row=r, column=1, value=lab).font = S.font(True)
        for c in "BC":
            if fn is None:
                ws[f"{c}{r}"] = f"={c}{kref['DSO - days sales outstanding']}+{c}{kref['DIO - days inventory outstanding']}-{c}{kref['DPO - days payables outstanding']}"
            else:
                ws[f"{c}{r}"] = fn(c)
            ws[f"{c}{r}"].number_format = fmt
            ws[f"{c}{r}"].font = S.font()
        ws[f"D{r}"] = f"=C{r}-B{r}"
        ws[f"D{r}"].number_format = fmt
        ws[f"E{r}"] = dfn
        ws[f"E{r}"].font = S.font(False, C.MID, 9, True)
    ws.freeze_panes = "A5"
    DSO_ROW = kref["DSO - days sales outstanding"]

    # ----------------------------------------------------------------------- Dashboard
    ws = ws_dash
    ws.sheet_view.showGridLines = False
    for i in range(1, 15):
        ws.column_dimensions[L(i)].width = 11.5
    ws["A1"] = model.company
    ws["A1"].font = S.font(True, C.NAVY, 18)
    ws["A2"] = '="Management dashboard  |  YTD to "&TEXT(DATE(FYear,RepMonth,1),"mmmm yyyy")&"  |  ' + model.currency + '  |  Illustrative data"'
    ws["A2"].font = S.font(False, C.MID, 10, True)
    sgn = '"+0.0%;-0.0%"'
    tiles = [
        ("REVENUE YTD", f"=PnL_Summary!J{pl_rows['REV']}", '#,##0.00,,"m"',
         f'="vs Bud "&TEXT(PnL_Summary!M{pl_rows["REV"]},{sgn})&"  |  vs PY "&TEXT(PnL_Summary!O{pl_rows["REV"]},{sgn})'),
        ("GROSS MARGIN", f"=PnL_Summary!J{pl_rows['GPP']}", "0.0%",
         f'="vs Bud "&TEXT(PnL_Summary!L{pl_rows["GPP"]}*100,"+0.0;-0.0")&" pp"'),
        ("EBITDA YTD", f"=PnL_Summary!J{pl_rows['EBITDA']}", '#,##0.00,,"m"',
         f'="vs Bud "&TEXT(PnL_Summary!M{pl_rows["EBITDA"]},{sgn})&"  |  vs PY "&TEXT(PnL_Summary!O{pl_rows["EBITDA"]},{sgn})'),
        ("PROFIT AFTER TAX", f"=PnL_Summary!J{pl_rows['PAT']}", '#,##0.00,,"m"',
         f'="vs Bud "&TEXT(PnL_Summary!M{pl_rows["PAT"]},{sgn})&"  |  vs PY "&TEXT(PnL_Summary!O{pl_rows["PAT"]},{sgn})'),
        ("CLOSING CASH", f"=BS_KPIs!C{cref['Cash']}", '#,##0.00,,"m"',
         f'="vs Dec "&TEXT(BS_KPIs!C{cref["Cash"]}-BS_KPIs!B{cref["Cash"]},"+#,##0;-#,##0")'),
        ("DSO (DAYS)", f"=BS_KPIs!C{DSO_ROW}", '0.0',
         f'="vs Dec "&TEXT(BS_KPIs!D{DSO_ROW},"+0.0;-0.0")&" days"'),
    ]
    for i, (lab, val, fmt, delta) in enumerate(tiles):
        c0 = 1 + i * 2 + (i // 3) * 0
        col1, col2 = L(c0 + (i % 6) * 0), L(c0 + 1)
        ws.merge_cells(f"{col1}4:{col2}4")
        ws.merge_cells(f"{col1}5:{col2}6")
        ws.merge_cells(f"{col1}7:{col2}7")
        ws[f"{col1}4"] = lab
        ws[f"{col1}5"] = val
        ws[f"{col1}7"] = delta
        ws[f"{col1}4"].font = S.font(True, C.TEAL, 9)
        ws[f"{col1}5"].font = S.font(True, C.NAVY, 20)
        ws[f"{col1}5"].number_format = fmt
        ws[f"{col1}7"].font = S.font(False, C.MID, 8)
        for rr in range(4, 8):
            for cc in (c0, c0 + 1):
                cell = ws.cell(row=rr, column=cc)
                cell.fill = S.fill(C.LIGHT)
                cell.alignment = Alignment(horizontal="left" if rr != 5 else "left", vertical="center", indent=1, wrap_text=(rr == 7))
        ws.row_dimensions[7].height = 26
    # helper data for charts (visible, labelled)
    hr = 52
    ws[f"A{hr-1}"] = "CHART DATA (formula-linked - do not edit)"
    ws[f"A{hr-1}"].font = S.font(True, C.MID, 9)
    ws[f"A{hr}"] = "Profit centre"
    ws[f"B{hr}"], ws[f"C{hr}"], ws[f"D{hr}"] = "Revenue Actual", "Revenue Budget", "Revenue PY"
    # PC revenue from PC_Matrix (Actual block + Budget block) and PY from Data directly
    op_pcs = C.OPERATING_PCS
    for i, pc in enumerate(op_pcs):
        r = hr + 1 + i
        col = pc_cols[pcs.index(pc)]
        ws[f"A{r}"] = pc
        ws[f"B{r}"] = f"=PC_Matrix!{col}{rowsA['REV']}"
        ws[f"C{r}"] = f"=PC_Matrix!{col}{rowsB['REV']}"
        ws[f"D{r}"] = f'=SUMIFS(DAmt,DScen,"PY",DLine,"Revenue",DPC,$A{r},DMonth,"<="&RepMonth)'
    r_pc_end = hr + len(op_pcs)
    t2 = hr + len(op_pcs) + 3
    ws[f"A{t2}"] = "Month"
    ws[f"B{t2}"], ws[f"C{t2}"], ws[f"D{t2}"], ws[f"E{t2}"], ws[f"F{t2}"] = "Revenue Actual", "Revenue Budget", "Revenue PY", "EBITDA Actual", "EBITDA Budget"
    for i, m in enumerate(months):
        r = t2 + 1 + i
        c = m_cols[i]
        ws[f"A{r}"] = mname(m)
        ws[f"B{r}"] = f"=Monthly_Trend!{c}{tr_blocks['Actual']['REV']}"
        ws[f"C{r}"] = f"=Monthly_Trend!{c}{tr_blocks['Budget']['REV']}"
        ws[f"D{r}"] = f"=Monthly_Trend!{c}{tr_blocks['PY']['REV']}"
        ws[f"E{r}"] = f"=Monthly_Trend!{c}{tr_blocks['Actual']['EBITDA']}"
        ws[f"F{r}"] = f"=Monthly_Trend!{c}{tr_blocks['Budget']['EBITDA']}"
    r_m_end = t2 + len(months)
    t3 = r_m_end + 3
    ws[f"A{t3}"] = "Profit centre"
    ws[f"B{t3}"], ws[f"C{t3}"] = "EBITDA % Actual", "EBITDA % Budget"
    for i, pc in enumerate(op_pcs):
        r = t3 + 1 + i
        col = pc_cols[pcs.index(pc)]
        ws[f"A{r}"] = pc
        ws[f"B{r}"] = f"=PC_Matrix!{col}{rowsA['EBITDAP']}"
        ws[f"C{r}"] = f"=PC_Matrix!{col}{rowsB['EBITDAP']}"
    r3_end = t3 + len(op_pcs)
    for rng in (f"A{hr}:D{r_pc_end}", f"A{t2}:F{r_m_end}", f"A{t3}:C{r3_end}"):
        for row in ws[rng]:
            for c in row:
                c.font = S.font(False, C.MID, 8)
                if isinstance(c.value, str) and c.value.startswith("=") and ("EBITDA %" not in str(c.value)):
                    c.number_format = S.NUM
    for r in range(t3 + 1, r3_end + 1):
        ws[f"B{r}"].number_format = S.PCT
        ws[f"C{r}"].number_format = S.PCT
    for r in (hr, t2, t3):
        for c in range(1, 7):
            ws.cell(row=r, column=c).font = S.font(True, C.MID, 8)

    def style_chart(ch, title, w=15.2, h=7.6):
        ch.title = title
        ch.title.overlay = False
        ch.roundedCorners = False
        ch.width, ch.height = w, h
        ch.legend.position = "b"
        ch.legend.overlay = False
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="D9E1E6"))
        return ch
    palette = [C.NAVY, C.TEAL, C.AMBER]

    ch1 = BarChart()
    ch1.type = "col"
    ch1.add_data(Reference(ws, min_col=2, max_col=4, min_row=hr, max_row=r_pc_end), titles_from_data=True)
    ch1.set_categories(Reference(ws, min_col=1, min_row=hr + 1, max_row=r_pc_end))
    style_chart(ch1, "Revenue YTD by profit centre")
    ch1.y_axis.number_format = '#,##0,"k"'
    for s, colr in zip(ch1.series, palette):
        s.graphicalProperties.solidFill = colr
        s.graphicalProperties.line.solidFill = colr
    ws.add_chart(ch1, "A9")

    ch2 = LineChart()
    ch2.add_data(Reference(ws, min_col=2, max_col=4, min_row=t2, max_row=r_m_end), titles_from_data=True)
    ch2.set_categories(Reference(ws, min_col=1, min_row=t2 + 1, max_row=r_m_end))
    style_chart(ch2, "Monthly revenue: Actual vs Budget vs Prior Year")
    ch2.y_axis.number_format = '#,##0,"k"'
    for s, colr in zip(ch2.series, palette):
        s.graphicalProperties.line.solidFill = colr
        s.graphicalProperties.line.width = 28000
        s.smooth = False
    ch2.series[1].graphicalProperties.line.dashStyle = "dash"
    ws.add_chart(ch2, "H9")

    ch3 = BarChart()
    ch3.type = "col"
    ch3.add_data(Reference(ws, min_col=2, max_col=3, min_row=t3, max_row=r3_end), titles_from_data=True)
    ch3.set_categories(Reference(ws, min_col=1, min_row=t3 + 1, max_row=r3_end))
    style_chart(ch3, "EBITDA margin by operating profit centre")
    ch3.y_axis.number_format = "0%"
    for s, colr in zip(ch3.series, (C.TEAL, C.AMBER)):
        s.graphicalProperties.solidFill = colr
        s.graphicalProperties.line.solidFill = colr
    ws.add_chart(ch3, "A26")

    ch4 = BarChart()
    ch4.type = "col"
    ch4.add_data(Reference(ws, min_col=5, max_col=6, min_row=t2, max_row=r_m_end), titles_from_data=True)
    ch4.set_categories(Reference(ws, min_col=1, min_row=t2 + 1, max_row=r_m_end))
    style_chart(ch4, "Monthly EBITDA: Actual vs Budget")
    ch4.y_axis.number_format = '#,##0,"k"'
    for s, colr in zip(ch4.series, (C.NAVY, C.AMBER)):
        s.graphicalProperties.solidFill = colr
        s.graphicalProperties.line.solidFill = colr
    ws.add_chart(ch4, "H26")

    # ----------------------------------------------------------------------- Commentary
    ws = ws_cm
    S.title_block(ws, "Management Commentary", "")
    ws["A2"] = "Auto-generated by rule-based logic from the model at run time (static text - re-run the tool to refresh). Use AI_Commentary_Prompt.md to draft a narrative with an AI assistant."
    ws["A2"].font = S.font(False, C.MID, 9, True)
    S.setw(ws, {"A": 4, "B": 56, "C": 14, "D": 16, "E": 16, "F": 16, "G": 16, "H": 16, "I": 16, "J": 16})
    r = 4
    ws.cell(row=r, column=2, value="HEADLINES")
    S.header_row(ws, r, 2, 10)
    for h in com["headlines"]:
        r += 1
        ws.cell(row=r, column=1, value="•").font = S.font(True, C.TEAL)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=10)
        c = ws.cell(row=r, column=2, value=h)
        c.font = S.font()
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 28
    r += 2
    for title, df_ in (("LARGEST ADVERSE VARIANCES vs BUDGET (YTD, by profit centre x line)", com["adverse"]),
                       ("LARGEST FAVOURABLE VARIANCES vs BUDGET", com["favourable"])):
        for i, h in enumerate([title, "Profit centre", "Actual", "Budget", "Fav/(Adv)"], 2):
            ws.cell(row=r, column=i, value=h)
        S.header_row(ws, r, 2, 6)
        for _, row in df_.iterrows():
            r += 1
            ws.cell(row=r, column=2, value=row["MIS Line"]).font = S.font()
            ws.cell(row=r, column=3, value=row["PC"]).font = S.font()
            for ci, key in ((4, "Actual"), (5, "Budget"), (6, "Variance")):
                cell = ws.cell(row=r, column=ci, value=float(row[key]))
                cell.number_format = S.NUM
                cell.font = S.font(False, ("0000FF" if key != "Variance" else (C.RED if row[key] < 0 else C.GREEN)))
        r += 2
    for i, h in enumerate(["RECOMMENDED ACTIONS (rule-based)", "", "", "", "Suggested action"], 2):
        ws.cell(row=r, column=i, value=h)
    S.header_row(ws, r, 2, 10)
    for issue, act in com["actions"]:
        r += 1
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=10)
        ws.cell(row=r, column=2, value=issue).font = S.font(True)
        ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        c = ws.cell(row=r, column=6, value=act)
        c.font = S.font()
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 30
    # ----------------------------------------------------------------------- Checks
    ws = ws_ck
    S.title_block(ws, "Integrity & Reconciliation Checks", "")
    ws["A2"] = "Every check must read PASS. Control totals are computed independently in Python from the source TB and written here as inputs (blue)."
    ws["A2"].font = S.font(False, C.MID, 9, True)
    S.setw(ws, {"A": 62, "B": 18, "C": 18, "D": 14, "E": 10, "F": 50})
    ws["A4"] = "OVERALL STATUS"
    ws["A4"].font = S.font(True, C.NAVY, 12)
    ws["C4"] = '=IF(COUNTIF(E7:E40,"FAIL")=0,"ALL CHECKS PASSED","CHECK FAILURES - REVIEW")'
    ws["C4"].font = S.font(True, C.GREEN, 12)
    ws.conditional_formatting.add("C4", CellIsRule(operator="equal", formula=['"CHECK FAILURES - REVIEW"'], font=Font(name=S.FONT, bold=True, color=C.RED)))
    for i, h in enumerate(["Check", "Workbook value", "Control / comparison", "Difference", "Status", "Comment"], 1):
        ws.cell(row=6, column=i, value=h)
    S.header_row(ws, 6, 1, 6)
    ctrl = model.metrics["ytd"]["Actual"]
    ctrl_row0 = 7
    ws["H6"], ws["I6"] = "Control month", rep
    ws["H6"].font = S.font(False, C.MID, 8)
    ws["I6"].font = S.font(False, "0000FF", 9)
    pa = lambda k, c="J": f"PnL_Summary!{c}{pl_rows[k]}"
    checks = [
        ("Revenue YTD: workbook vs control total from source TB", f"={pa('REV')}", float(ctrl["REV"]), True),
        ("EBITDA YTD: workbook vs control total from source TB", f"={pa('EBITDA')}", float(ctrl["EBITDA"]), True),
        ("Profit after tax YTD: workbook vs control total from source TB", f"={pa('PAT')}", float(ctrl["PAT"]), True),
        ("PC_Matrix total revenue = PnL_Summary YTD revenue", f"=PC_Matrix!{tot_col}{rowsA['REV']}", f"={pa('REV')}", False),
        ("PC_Matrix total EBITDA = PnL_Summary YTD EBITDA", f"=PC_Matrix!{tot_col}{rowsA['EBITDA']}", f"={pa('EBITDA')}", False),
        ("PC_Matrix total PAT = PnL_Summary YTD PAT", f"=PC_Matrix!{tot_col}{rowsA['PAT']}", f"={pa('PAT')}", False),
        ("PC_Matrix budget PAT = PnL_Summary YTD budget PAT", f"=PC_Matrix!{tot_col}{rowsB['PAT']}", f"={pa('PAT','K')}", False),
        ("Monthly_Trend YTD revenue = PnL_Summary YTD revenue", f"=Monthly_Trend!{ytd_col}{tr_blocks['Actual']['REV']}", f"={pa('REV')}", False),
        ("Monthly_Trend YTD PAT = PnL_Summary YTD PAT", f"=Monthly_Trend!{ytd_col}{tr_blocks['Actual']['PAT']}", f"={pa('PAT')}", False),
        ("Monthly_Trend budget YTD revenue = PnL_Summary budget revenue", f"=Monthly_Trend!{ytd_col}{tr_blocks['Budget']['REV']}", f"={pa('REV','K')}", False),
        ("Monthly_Trend prior-year YTD revenue = PnL_Summary PY revenue", f"=Monthly_Trend!{ytd_col}{tr_blocks['PY']['REV']}", f"={pa('REV','N')}", False),
        ("Opening balance sheet balances (sum of Dr/Cr = 0)", "=SUM(BOpen)", 0, False),
        ("Closing balance sheet + YTD P&L balance (BS net = PAT)", "=SUM(BClose)", f"={pa('PAT')}", True),
    ]
    for i, (name, a_, b_, gated) in enumerate(checks):
        r = ctrl_row0 + i
        ws[f"A{r}"] = name
        ws[f"B{r}"] = a_
        ws[f"C{r}"] = b_
        if gated:
            ws[f"D{r}"] = f"=IF(RepMonth=$I$6,B{r}-C{r},0)"
            ws[f"F{r}"] = "Only evaluated when the reporting month equals the month the control was generated for."
        else:
            ws[f"D{r}"] = f"=B{r}-C{r}"
        ws[f"E{r}"] = f'=IF(ABS(D{r})<1,"PASS","FAIL")'
        for c in "BCD":
            ws[f"{c}{r}"].number_format = S.NUM
        ws[f"A{r}"].font = S.font()
        ws[f"B{r}"].font = S.font(False, C.GREEN)
        ws[f"C{r}"].font = S.font(False, "0000FF" if not str(b_).startswith("=") and name.startswith(("Revenue", "EBITDA", "Profit")) else C.GREEN)
        ws[f"E{r}"].font = S.font(True)
        ws[f"F{r}"].font = S.font(False, C.MID, 8, True)
    ws.conditional_formatting.add("E7:E40", CellIsRule(operator="equal", formula=['"PASS"'], font=Font(name=S.FONT, bold=True, color=C.GREEN)))
    ws.conditional_formatting.add("E7:E40", CellIsRule(operator="equal", formula=['"FAIL"'], font=Font(name=S.FONT, bold=True, color=C.RED)))
    ws["C7"].comment = Comment("Control total computed in Python (pandas) directly from the source TB sheet - independent of the Excel formulas.", "MIS Automation")
    r = ctrl_row0 + len(checks) + 2
    ws.cell(row=r, column=1, value="INPUT DATA VALIDATION (run-time results from the loader)")
    S.header_row(ws, r, 1, 6)
    for name, ok, detail in (validation if validation is not None else model.inp.checks):
        r += 1
        ws.cell(row=r, column=1, value=name).font = S.font()
        ws.cell(row=r, column=5, value="PASS" if ok else "FAIL").font = S.font(True, C.GREEN if ok else C.RED)
        ws.cell(row=r, column=6, value=detail).font = S.font(False, C.MID, 8, True)
    for w in model.inp.warnings:
        r += 1
        ws.cell(row=r, column=1, value="Warning: " + w).font = S.font(False, C.AMBER, 9)

    for w in wb.worksheets:
        w.sheet_properties.tabColor = {"Cover": C.NAVY, "Dashboard": C.TEAL, "Checks": C.AMBER, "Data": C.MID, "Data_BS": C.MID}.get(w.title, C.TEAL)
        w.page_setup.orientation = "landscape"
        w.page_setup.fitToWidth = 1
        w.page_setup.fitToHeight = 0
        w.sheet_properties.pageSetUpPr.fitToPage = True
    wb.active = 0
    wb.calculation.fullCalcOnLoad = True   # Excel recalculates on open
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
