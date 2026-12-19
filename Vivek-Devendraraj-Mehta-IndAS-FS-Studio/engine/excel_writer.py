"""Excel output with live formulas: TB -> Notes (SUMIFS) -> Statements -> SOCIE / Cash flow / Ratios -> Casting.
Every figure traces back to the TB or an input sheet. Values recalculate when Excel opens the file."""
import io
import re

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule, Rule
from openpyxl.styles.differential import DifferentialStyle
from openpyxl.styles.numbers import NumberFormat
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.worksheet.properties import PageSetupProperties

from .expr import to_excel
from .forms import parse_num
from .utils import long_date, num, to_date

# every formula refers to these named cells on the Company sheet - nothing is typed into formulas
DIV, DEC, TOL = "Unit_Divisor", "Decimals", "Tolerance"


def q(s):
    """Excel string literal, exact-match criteria (wildcards escaped)."""
    s = str(s).replace("~", "~~").replace("*", "~*").replace("?", "~?").replace('"', '""')
    return f'"={s}"'


def sref(sheet, col, row):
    return f"'{sheet}'!${col}${row}"


def crit(cell):
    """Exact-match SUMIFS criterion taken from a cell (the cell holds the key text)."""
    return f'"="&{cell}'


def key_text(s):
    """Key written into a key cell: wildcards escaped so SUMIFS matches the text exactly."""
    return str(s).replace("~", "~~").replace("*", "~*").replace("?", "~?")


class XL:
    def __init__(self, cfg, R):
        C = cfg["settings"]["colors"]
        self.C, self.R = C, R
        self.wb = Workbook()
        self.wb.remove(self.wb.active)
        d = R.dec
        z = "0." + "0" * d if d else "0"
        self.nf = f'#,##0{"." + "0" * d if d else ""};(#,##0{"." + "0" * d if d else ""});"-"'
        self.nf_rupee = '#,##0.00;(#,##0.00);"-"'
        self.f_head = PatternFill("solid", fgColor=C["header_fill"].lstrip("#"))
        self.f_total = PatternFill("solid", fgColor=C["total_fill"].lstrip("#"))
        self.f_grand = PatternFill("solid", fgColor=C["grand_fill"].lstrip("#"))
        self.f_title = PatternFill("solid", fgColor=C["primary"].lstrip("#"))
        thin = Side(style="thin", color=C["border"].lstrip("#"))
        dbl = Side(style="double", color=C["title"].lstrip("#"))
        self.b_top = Border(top=thin)
        self.b_grand = Border(top=thin, bottom=dbl)
        self.b_head = Border(bottom=thin)
        self.font_title = Font(bold=True, size=13, color=C["title"].lstrip("#"))
        self.font_white = Font(bold=True, size=11, color="FFFFFF")
        _ = z

    def sheet(self, name, widths, title=None, sub=None):
        ws = self.wb.create_sheet(name)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[CL(i)].width = w
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.fitToHeight = 0
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        if title:
            ws["A1"] = "=Company_Name"
            ws["A1"].font = self.font_title
            ws["A2"] = self.dated(title)
            ws["A2"].font = Font(bold=True, size=11)
            ws["A3"] = sub or '="(All amounts in "&Currency&" "&LOWER(Reporting_Unit)&", unless otherwise stated)"'
            ws["A3"].font = Font(italic=True, size=9, color="475569")
        return ws

    def dated(self, text):
        """Text containing the year-end date becomes a formula on the Company sheet's dates."""
        for d, name in ((self.R.ctx.get("fy_end_long"), "FY_End"), (self.R.ctx.get("py_end_long"), "PY_End")):
            if d and d in str(text):
                a, b = str(text).split(d, 1)
                parts = ([f'"{a}"'] if a else []) + [f'TEXT({name},"d mmmm yyyy")'] + ([f'"{b}"'] if b else [])
                return "=" + "&".join(parts)
        return text

    def dec_formats(self, ws, rng):
        """Number format follows the Decimals cell (0 to 3)."""
        for d in range(4):
            nfc = f'#,##0{"." + "0" * d if d else ""};(#,##0{"." + "0" * d if d else ""});"-"'
            dxf = DifferentialStyle(numFmt=NumberFormat(numFmtId=200 + d, formatCode=nfc))
            r = Rule(type="expression", dxf=dxf, formula=[f"Decimals={d}"])
            ws.conditional_formatting.add(rng, r)

    def header(self, ws, row, labels):
        for i, lab in enumerate(labels, 1):
            c = ws.cell(row=row, column=i, value=self.dated(lab))
            c.font, c.fill, c.border = Font(bold=True, color=self.C["title"].lstrip("#")), self.f_head, self.b_head
            c.alignment = Alignment(horizontal="left" if i == 1 else "center", vertical="center", wrap_text=True)

    def put(self, ws, row, col, value, style=None, numfmt=None, indent=0):
        c = ws.cell(row=row, column=col, value=value)
        if numfmt:
            c.number_format = numfmt
        if col == 1 and indent:
            c.alignment = Alignment(indent=indent, wrap_text=True)
        if style in ("total", "grand", "bold", "heading"):
            c.font = Font(bold=True, color=self.C["title"].lstrip("#") if style == "heading" else None)
        if style == "group":
            c.font = Font(italic=True)
        if style == "total" and col > 1:
            c.border = self.b_top
        if style == "grand":
            c.fill = self.f_grand
            if col > 1:
                c.border = self.b_grand
        return c


def write_excel(R, pack, cfg, meta=None):
    x = XL(cfg, R)
    L, S = cfg["layout"], cfg["settings"]
    keys, eq = L["keys"], L["equity"]
    nf = x.nf
    pl_lbl, bs_lbl = R.period_labels["PL"], R.period_labels["BS"]
    checks = []

    # ---------------- Index ----------------
    idx = x.sheet("Index", [6, 34, 70])
    idx["B2"] = R.company.get("Company Name", "")
    idx["B2"].font = Font(bold=True, size=16, color=x.C["title"].lstrip("#"))
    idx["B3"] = f"Financial statements for the year ended {R.ctx['fy_end_long']} - {cfg['framework']}"
    idx["B2"] = "=Company_Name"
    idx["B3"] = '="Financial statements for the year ended "&TEXT(FY_End,"d mmmm yyyy")&" - ' + cfg["framework"] + '"'
    idx["B4"] = (f"Generated by {S['app_name']} v{S['version']}. Every figure is a live formula: change the reporting unit or decimals on the "
                 "Company sheet, a Map ID on the TB sheet or a JE on the Adjustments sheet and everything recalculates and re-casts.")
    idx["B4"].font = Font(italic=True, size=9, color="475569")

    # ---------------- Company (all parameters used by formulas) ----------------
    st = x.sheet("Company", [36, 30, 4, 16, 16])
    co = R.company
    names = {}

    def param(r, label, value, name, fmt_=None, note=None):
        st.cell(row=r, column=1, value=label)
        c_ = st.cell(row=r, column=2, value=value)
        c_.fill = PatternFill("solid", fgColor="FFF9DB") if not (isinstance(value, str) and value.startswith("=")) else PatternFill("solid", fgColor="F1F5F9")
        if fmt_:
            c_.number_format = fmt_
        if note:
            st.cell(row=r, column=3, value=note).font = Font(italic=True, size=8, color="64748B")
        names[name] = f"Company!$B${r}"
    x.header(st, 1, ["Parameter", "Value"])
    units = list(S["units"].items())
    st.cell(row=1, column=4, value="Unit").font = Font(bold=True)
    st.cell(row=1, column=5, value="Divisor").font = Font(bold=True)
    for i, (u, dv) in enumerate(units, 2):
        st.cell(row=i, column=4, value=u)
        st.cell(row=i, column=5, value=dv).number_format = "#,##0"
    names["Units_Name"] = f"Company!$D$2:$D${len(units) + 1}"
    names["Units_Div"] = f"Company!$E$2:$E${len(units) + 1}"
    fy, py = to_date(co.get("Financial Year End")), to_date(co.get("Previous Year End"))
    rows_ = [("Company name", co.get("Company Name", ""), "Company_Name", None),
             ("Financial year end", fy, "FY_End", "d mmmm yyyy"), ("Previous year end", py, "PY_End", "d mmmm yyyy"),
             ("Reporting unit", R.unit, "Reporting_Unit", None), ("Unit divisor", "=INDEX(Units_Div,MATCH(Reporting_Unit,Units_Name,0))", "Unit_Divisor", "#,##0"),
             ("Decimals", R.dec, "Decimals", "0"), ("Rounding tolerance (steps)", S["rounding_tolerance_steps"], "Tolerance_Steps", "0"),
             ("Casting tolerance", "=Tolerance_Steps*10^(-Decimals)", "Tolerance", "0.000"),
             ("Currency symbol", R.currency, "Currency", None),
             ("Face value per share", num(co.get("Face Value per Share")), "Face_Value", "#,##0.00"),
             ("Authorised shares", num(co.get("Authorised Shares")), "Auth_Shares", "#,##0"),
             ("Weighted Average Shares CY", num(co.get("Weighted Average Shares CY")), "WAS_CY", "#,##0"),
             ("Weighted Average Shares PY", num(co.get("Weighted Average Shares PY")), "WAS_PY", "#,##0"),
             ("Diluted Weighted Average Shares CY", num(co.get("Diluted Weighted Average Shares CY")), "DWAS_CY", "#,##0"),
             ("Diluted Weighted Average Shares PY", num(co.get("Diluted Weighted Average Shares PY")), "DWAS_PY", "#,##0"),
             ("EPS decimals", S["eps_decimals"], "EPS_Decimals", "0"), ("Ratio decimals", S["ratio_decimals"], "Ratio_Decimals", "0"),
             ("Ratio variance threshold %", S["ratio_variance_threshold_pct"], "Variance_Threshold", "0")]
    for i, (lab_, val, nm_, f_) in enumerate(rows_, 2):
        param(i, lab_, val, nm_, f_)
    r_unit = 2 + [r[2] for r in rows_].index("Reporting_Unit")
    dv = DataValidation(type="list", formula1="=Units_Name", allow_blank=False)
    st.add_data_validation(dv)
    dv.add(f"B{r_unit}")
    st.cell(row=r_unit, column=3, value="change to re-state every figure").font = Font(italic=True, size=8, color="64748B")
    r_ = len(rows_) + 3
    x.put(st, r_, 1, "Other company details", "heading")
    for k_, v_ in co.items():
        if k_ not in ("Company Name", "Financial Year End", "Previous Year End", "Reporting Unit", "Decimals", "Currency Symbol", "Face Value per Share",
                      "Authorised Shares") and "Weighted Average" not in k_ and str(v_).strip():
            r_ += 1
            st.cell(row=r_, column=1, value=k_)
            st.cell(row=r_, column=2, value=str(v_))
    SET = {"fv": "Face_Value", "auth": "Auth_Shares", "Weighted Average Shares CY": "WAS_CY", "Weighted Average Shares PY": "WAS_PY",
           "Diluted Weighted Average Shares CY": "DWAS_CY", "Diluted Weighted Average Shares PY": "DWAS_PY"}

    # ---------------- Mapping (Map ID -> line, row, detail) ----------------
    mws = x.sheet("Mapping", [14, 34, 52, 22, 64])
    x.header(mws, 1, ["Map ID", "Line Code", "Row (prints in the note)", "Detail", "Description"])
    mp = {}
    for _, r in R.tb.iterrows():
        if str(r.get("Map ID", "")).strip():
            mp.setdefault(r["Map ID"], (r["Line Code"], r["Sub-head"], r["Detail"]))
    for lf in cfg["master"]["leaves"]:
        mp.setdefault(lf["id"], (lf["line_code"], lf["row"], lf["detail"]))
    lab_of = {lf["id"]: lf["label"] for lf in cfg["master"]["leaves"]}
    for i, (mid, (lc, rw, dt)) in enumerate(mp.items(), 2):
        for j, v in enumerate([mid, lc, rw, dt, lab_of.get(mid, "")], 1):
            mws.cell(row=i, column=j, value=v)
    me = len(mp) + 1
    names.update({"Map_ID": f"Mapping!$A$2:$A${me}", "Map_Line": f"Mapping!$B$2:$B${me}", "Map_Row": f"Mapping!$C$2:$C${me}", "Map_Detail": f"Mapping!$D$2:$D${me}"})
    mws.freeze_panes = "A2"
    mws.auto_filter.ref = f"A1:E{me}"

    # ---------------- TB & Adjustments ----------------
    types = cfg["schema"]["adjustment_types"]
    cy_t = [t for t, v in types.items() if v["year"] == "CY"]
    py_t = [t for t, v in types.items() if v["year"] == "PY"]
    heads = ["GL Code", "GL Name", "Map ID", "Line Code", "Row", "Detail", "TB CY (Rs)"] + cy_t + ["Final CY (Rs)", "TB PY (Rs)"] + py_t + ["Final PY (Rs)"]
    tbws = x.sheet("TB", [14, 44, 12, 22, 46, 22] + [16] * (len(heads) - 6))
    x.header(tbws, 1, heads)
    ci = {h: i for i, h in enumerate(heads, 1)}
    tb = R.tb
    for i, (_, r) in enumerate(tb.iterrows(), 2):
        tbws.cell(row=i, column=1, value=str(r["GL Code"]))
        tbws.cell(row=i, column=2, value=str(r["GL Name"]))
        mid = str(r.get("Map ID", "")).strip()
        c_ = tbws.cell(row=i, column=3, value=mid)
        c_.fill = PatternFill("solid", fgColor="FFF9DB")
        for j, rng in ((4, "Map_Line"), (5, "Map_Row"), (6, "Map_Detail")):
            if mid or not str(r["Line Code"]).strip():
                tbws.cell(row=i, column=j, value=f'=IF($C{i}="","",IFERROR(INDEX({rng},MATCH($C{i},Map_ID,0))&"","?"))')
            else:  # mapped without a master ID (older file): keep the mapping as text
                tbws.cell(row=i, column=j, value=str(r[{4: "Line Code", 5: "Sub-head", 6: "Detail"}[j]]))
        tbws.cell(row=i, column=ci["TB CY (Rs)"], value=float(r["CY Closing"])).number_format = x.nf_rupee
        tbws.cell(row=i, column=ci["TB PY (Rs)"], value=float(r["PY ERP"])).number_format = x.nf_rupee
        for t in cy_t + py_t:
            col = CL(ci[t])
            tbws.cell(row=i, column=ci[t], value=f"=SUMIFS(Adj_Net,Adj_GL,$A{i},Adj_Type,{col}$1)").number_format = x.nf_rupee
        for fin, base, ts in (("Final CY (Rs)", "TB CY (Rs)", cy_t), ("Final PY (Rs)", "TB PY (Rs)", py_t)):
            tbws.cell(row=i, column=ci[fin], value=f"=SUM({CL(ci[base])}{i}:{CL(ci[base] + len(ts))}{i})").number_format = x.nf_rupee
    tr = len(tb) + 2
    x.put(tbws, tr, 1, "Total (must be zero)", "grand")
    for j in range(7, len(heads) + 1):
        x.put(tbws, tr, j, f"=ROUND(SUM({CL(j)}2:{CL(j)}{tr - 1}),2)", "grand", x.nf_rupee)
    fcy, fpy = CL(ci["Final CY (Rs)"]), CL(ci["Final PY (Rs)"])
    names.update({f"TB_{k_}": f"TB!${col}$2:${col}${tr - 1}" for k_, col in
                  (("Code", "A"), ("Map", "C"), ("Line", "D"), ("Row", "E"), ("Detail", "F"), ("Final", fcy), ("PY", fpy))})
    dvm = DataValidation(type="list", formula1="=Map_ID", allow_blank=True, showErrorMessage=True, error="Pick a Map ID from the Mapping sheet")
    tbws.add_data_validation(dvm)
    dvm.add(f"C2:C{tr - 1}")
    tbws.freeze_panes = "C2"
    tbws.auto_filter.ref = f"A1:{CL(len(heads))}{tr - 1}"
    checks += [("Trial balance", "Trial balance nets to zero (rupees)", "CY", f"TB!${fcy}${tr}", "0"),
               ("Trial balance", "Trial balance nets to zero (rupees)", "PY", f"TB!${fpy}${tr}", "0")]
    aws = x.sheet("Adjustments", [10, 8, 12, 14, 50, 16, 16, 16])
    x.header(aws, 1, ["Adj No", "Type", "Date", "GL Code", "Description", "Debit", "Credit", "Net"])
    adj = R.adjustments
    for i, (_, r) in enumerate(adj.iterrows(), 2):
        for j, k_ in enumerate(["Adj No", "Type", "Date", "GL Code", "Description"], 1):
            aws.cell(row=i, column=j, value=str(r[k_]))
        aws.cell(row=i, column=6, value=float(r["Debit"])).number_format = x.nf_rupee
        aws.cell(row=i, column=7, value=float(r["Credit"])).number_format = x.nf_rupee
        aws.cell(row=i, column=8, value=f"=F{i}-G{i}").number_format = x.nf_rupee
    ar = max(len(adj) + 2, 3)
    x.put(aws, ar, 1, "Total", "total")
    for j in (6, 7, 8):
        x.put(aws, ar, j, f"=SUM({CL(j)}2:{CL(j)}{ar - 1})", "total", x.nf_rupee)
    names.update({"Adj_No": f"Adjustments!$A$2:$A${ar - 1}", "Adj_Type": f"Adjustments!$B$2:$B${ar - 1}", "Adj_GL": f"Adjustments!$D$2:$D${ar - 1}",
                  "Adj_Dr": f"Adjustments!$F$2:$F${ar - 1}", "Adj_Cr": f"Adjustments!$G$2:$G${ar - 1}", "Adj_Net": f"Adjustments!$H$2:$H${ar - 1}"})
    if len(adj):
        checks.append(("Adjustments", "Total debits = total credits", "CY", f"Adjustments!$F${ar}", f"Adjustments!$G${ar}"))
        seen = {}
        for i, no in enumerate(adj["Adj No"], 2):
            seen.setdefault(no, i)
        for no, i in seen.items():
            checks.append(("Adjustments", f"JE {no}: debits = credits", "CY", f"SUMIF(Adj_No,Adjustments!$A${i},Adj_Dr)", f"SUMIF(Adj_No,Adjustments!$A${i},Adj_Cr)"))

    # ---------------- input data sheets ----------------
    def data_sheet(name, df, numeric):
        ws = x.sheet(name, [16] + [22] * (len(df.columns) - 1))
        x.header(ws, 1, list(df.columns))
        for i, (_, r) in enumerate(df.iterrows(), 2):
            for j, c in enumerate(df.columns, 1):
                v = r[c]
                cell = ws.cell(row=i, column=j, value=float(v) if c in numeric else str(v))
                if c in numeric:
                    cell.number_format = x.nf_rupee
        ws.freeze_panes = "A2"
        k = len(df.columns) + 2
        note = ws.cell(row=1, column=k, value="Input data")
        note.font = Font(bold=True, color="92400E")
        for i, t in enumerate(("Entered in the app (or the import template). Amounts in rupees, as entered.",
                               "The statement and note sheets read this sheet with formulas - so it holds values, not formulas.",
                               "Change these figures in the app or the import template: changes typed here are not sent back to the app."), 2):
            ws.cell(row=i, column=k, value=t).font = Font(size=9, color="475569")
        ws.column_dimensions[CL(k)].width = 90
        ws.sheet_properties.tabColor = "F59E0B"
        return ws
    sch = cfg["schema"]["sheets"]
    cf_in = pack["CF_Inputs"].copy()
    for code, rup in (R.get("cf_extra_rupees") or {}).items():  # cash flow derived from the accounts / GL classes: shown as input rows
        lab = next((r_["label"] for s_ in cfg["cashflow"]["sections"] for r_ in s_["rows"] if r_.get("code") == code), code)
        cf_in = pd.concat([cf_in, pd.DataFrame([{"Code": code, "Particulars": f"{lab} - derived from the accounts", "CY": round(rup, 2), "PY": 0.0}])],
                          ignore_index=True)
    eq_in = pack["Equity_Movements"].copy()
    for (comp, mov, y), rup in (R.get("eq_extra") or {}).items():  # equity movements read from GLs
        eq_in = pd.concat([eq_in, pd.DataFrame([{"Component": comp, "Movement": mov, "CY": round(rup, 2) if y == "CY" else 0.0,
                                                 "PY": round(rup, 2) if y == "PY" else 0.0}])], ignore_index=True)
    for src, name in (("CF_Inputs", "In_CF"), ("Equity_Movements", "In_Equity"), ("PPE_Movement", "In_PPE"),
                      ("Ageing_Receivables", "In_Ageing_Receivables"), ("Ageing_Payables", "In_Ageing_Payables"), ("Shareholding", "In_Shares")):
        data_sheet(name, cf_in.reindex(columns=pack[src].columns) if src == "CF_Inputs" else (eq_in if src == "Equity_Movements" else pack[src]),
                   sch[src].get("numeric", []))

    def side(ws, r, row):
        """Working panel to the right of a statement (outside the print area): link to the note, change on last year, GL count."""
        ref = line_cell.get((row["code"], "CY"), "")
        if ref:
            c = ws.cell(row=r, column=6, value=f"→ Note {row['note']}" if row.get("note") else "→ Note")
            c.hyperlink = "#" + ref.replace("$", "")
            c.font = Font(color=x.C["primary"].lstrip("#"), underline="single", size=9)
        x.put(ws, r, 7, f"=C{r}-D{r}", numfmt=nf)
        x.put(ws, r, 8, f'=IF(D{r}=0,"",(C{r}-D{r})/ABS(D{r}))', numfmt="0.0%;-0.0%;-")
        x.put(ws, r, 9, f'=COUNTIFS(TB!$D:$D,"{row["code"]}")', numfmt="0")
        for col in (7, 8, 9):
            ws.cell(row=r, column=col).font = Font(size=9, color="475569")

    def side_header(ws, last):
        for col, t, w in ((6, "Working (not printed)", 14), (7, "Change", 13), (8, "Change %", 10), (9, "GLs", 6)):
            c = ws.cell(row=5, column=col, value=t)
            c.font = Font(bold=True, size=9, color="475569")
            ws.column_dimensions[CL(col)].width = w
        ws.column_dimensions["E"].width = 3
        ws.print_area = f"A1:D{last}"
        ws.print_title_rows = "1:5"

    # ---------------- statement row maps (needed before notes) ----------------
    stmt_ws, pos = {}, {}
    for key in ("BS", "PL"):
        st_ = R.statements[key]
        pos[key] = {}
        r = 6
        for row in st_["rows"]:
            if row.get("code"):
                pos[key][row["code"]] = r
            r += 1
    PL_SHEET, BS_SHEET = R.statements["PL"]["sheet"], R.statements["BS"]["sheet"]

    def cell_of(code, y):
        col = "C" if y == "CY" else "D"
        for key in ("BS", "PL"):
            if code in pos[key]:
                return sref(R.statements[key]["sheet"], col, pos[key][code])
        return None

    # ---------------- Notes ----------------
    nws = x.sheet("Notes", [70, 18, 18, 3, 16, 40, 6, 18, 18], f"Notes to the financial statements for the year ended {R.ctx['fy_end_long']}")
    line_cell, sub_cell, line_rows = {}, {}, []
    grey = Font(size=8, color="94A3B8")
    r = 5
    for n in R.notes:
        if n["special"] == "eps":
            continue
        x.put(nws, r, 1, f"Note {n['no']}: {n['title']}", "heading")
        nws.cell(row=r, column=1).fill = x.f_head
        r += 1
        lab = bs_lbl if n["statement"] == "BS" else pl_lbl
        x.header(nws, r, ["Particulars", lab["CY"], lab["PY"], "", "Line (key)", "Row (key)", "Sign", "CY (Rs)", "PY (Rs)"])
        r += 1
        multi = len(n["codes"]) > 1
        for code in n["codes"]:
            ln = R.lines[code]
            sign = 1 if ln["item"]["nature"] == "debit" else -1
            if multi:
                x.put(nws, r, 1, ln["item"]["label"], "bold")
                r += 1
            first = r
            for s in ln["subs"]:
                x.put(nws, r, 1, s["label"], indent=1)
                for j, v in ((5, code), (6, key_text(s["label"])), (7, sign)):
                    nws.cell(row=r, column=j, value=v).font = grey
                for rc, tbr, y_ in (("H", "TB_Final", "CY"), ("I", "TB_PY", "PY")):
                    if s.get("offset_rupees"):  # Ind AS 12.71 offset, assessment year-wise (amount worked out by the engine)
                        fx = f"={-sign * s['offset_rupees'][y_]:.2f}"
                    else:
                        fx = f"=SUMIFS({tbr},TB_Line,{crit(f'$E{r}')},TB_Row,{crit(f'$F{r}')})"
                    x.put(nws, r, " ABCDEFGHI".index(rc), fx, numfmt=x.nf_rupee)
                for col, rc, y in (("B", "H", "CY"), ("C", "I", "PY")):
                    f = f"ROUND({rc}{r}*$G{r}/{DIV},{DEC})"
                    if code == eq["other_equity_line"] and s["label"] == eq["profit_subhead"]:
                        f += f"+{cell_of(keys['pat'], y)}"
                    if code == eq["other_equity_line"] and s["label"] == eq["oci_subhead"]:
                        f += f"+{cell_of(keys['oci'], y)}"
                    x.put(nws, r, " ABC".index(col), "=" + f, numfmt=nf)
                    sub_cell[(code, s["label"], y)] = sref("Notes", col, r)
                r += 1
            x.put(nws, r, 1, "Total" if not multi else f"Total - {ln['item']['label']}", "total")
            nws.cell(row=r, column=5, value=code).font = grey
            nws.cell(row=r, column=7, value=sign).font = grey
            for col, y in (("B", "CY"), ("C", "PY")):
                x.put(nws, r, " ABC".index(col), f"=SUM({col}{first}:{col}{r - 1})" if r > first else "=0", "total", nf)
                line_cell[(code, y)] = sref("Notes", col, r)
            for rc in "HI":
                x.put(nws, r, " ABCDEFGHI".index(rc), f"=SUM({rc}{first}:{rc}{r - 1})" if r > first else "=0", "total", x.nf_rupee)
            line_rows.append((code, ln["item"]["label"], r))
            r += 1
        if multi:
            x.put(nws, r, 1, "Total", "grand")
            for col, y in (("B", "CY"), ("C", "PY")):
                x.put(nws, r, " ABC".index(col), "=" + "+".join(line_cell[(c, y)] for c in n["codes"]), "grand", nf)
            r += 1
        if n.get("text"):
            c = nws.cell(row=r, column=1, value=n["text"])
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.font = Font(italic=True, size=9, color="475569")
            nws.row_dimensions[r].height = 15 * (1 + len(n["text"]) // 110)
            r += 1
        r += 1
    nws.freeze_panes = "A5"
    names["Notes_Line"] = f"Notes!$E$5:$E${r}"
    x.dec_formats(nws, f"B5:C{r}")
    # every rupee of every line is in its note (exact, in rupees) and nothing in the TB sits outside the notes
    for code, lab_, rr in line_rows:
        for rc, tbr, y in (("H", "TB_Final", "CY"), ("I", "TB_PY", "PY")):
            checks.append(("Notes vs TB", f"{lab_}: note rows = TB total for the line (rupees)", y, f"Notes!${rc}${rr}",
                           f"SUMIFS({tbr},TB_Line,{crit(f'Notes!$E${rr}')})"))
    checks.append(("Notes vs TB", "TB balances not in any note - unmapped or unknown Map ID (rupees)", "CY+PY",
                   "SUMPRODUCT((COUNTIF(Notes_Line,TB_Line)=0)*(ABS(TB_Final)+ABS(TB_PY))"
                   + ")", "0"))

    def sub_ref(code, sub, y):
        return sub_cell.get((code, sub, y), "0")

    # ---------------- Balance Sheet & Profit and Loss ----------------
    for key in ("BS", "PL"):
        st_ = R.statements[key]
        ws = x.sheet(st_["sheet"], [70, 8, 18, 18], L["statements"][key]["title"].format_map({"fy_end_long": R.ctx["fy_end_long"]}))
        stmt_ws[key] = ws
        x.header(ws, 5, ["Particulars", "Note", R.period_labels[key]["CY"], R.period_labels[key]["PY"]])
        items = {it.get("code"): it for it in L["statements"][key]["items"] if it.get("code")}
        r = 6
        for row in st_["rows"]:
            lab = (f"{row['ref']}  " if row.get("ref") else "") + row["label"]
            k = row["kind"]
            if k in ("heading", "group"):
                x.put(ws, r, 1, lab, "heading" if k == "heading" and row.get("level") == 1 else ("bold" if k == "heading" else "group"),
                      indent=1 if k == "group" else 0)
            elif k == "line":
                x.put(ws, r, 1, lab, indent=row.get("indent", 0) + 1)
                ws.cell(row=r, column=2, value=row["note"]).alignment = Alignment(horizontal="center")
                for col, y in (("C", "CY"), ("D", "PY")):
                    x.put(ws, r, " ABCD".index(col), f"={line_cell[(row['code'], y)]}", numfmt=nf)
                side(ws, r, row)
            elif k == "eps":
                it = items[row["code"]]
                x.put(ws, r, 1, lab, indent=1)
                ws.cell(row=r, column=2, value=row.get("note")).alignment = Alignment(horizontal="center")
                for col, y in (("C", "CY"), ("D", "PY")):
                    shares = SET[f"{it['shares_field']} {y}"]
                    x.put(ws, r, " ABCD".index(col), f"=IFERROR(ROUND({col}{pos['PL'].get(it.get('numerator') or keys['pat'], pos['PL'][keys['pat']])}*{DIV}/{shares},EPS_Decimals),0)",
                          numfmt="#,##0.00;(#,##0.00);\"-\"")
            elif k == "total":
                it = items[row["code"]]
                style = "grand" if row.get("style") == "grand" else "total"
                x.put(ws, r, 1, lab, style)
                for col in "CD":
                    parts = []
                    for t in it["formula"]:
                        c = t.lstrip("-")
                        if c in pos[key]:
                            parts.append(("-" if t.startswith("-") else "+") + f"{col}{pos[key][c]}")
                    f = "".join(parts).lstrip("+") or "0"
                    x.put(ws, r, " ABCD".index(col), f"=ROUND({f},{DEC})", style, nf)
            r += 1
        ws.freeze_panes = "A6"
        x.dec_formats(ws, f"C6:D{r}")
        side_header(ws, r - 1)
        ws["F2"] = '=IF(Casting_Issues=0,"✔ Casts - all checks OK","✖ "&Casting_Issues&" casting check(s) - see Casting")'
        ws["F2"].font = Font(bold=True, size=10)
        ws.conditional_formatting.add("F2", FormulaRule(formula=["Casting_Issues=0"], fill=PatternFill("solid", fgColor="DCFCE7")))
        ws.conditional_formatting.add("F2", FormulaRule(formula=["Casting_Issues>0"], fill=PatternFill("solid", fgColor="FEE2E2")))
        ws["F3"] = "Columns F onwards are working information and do not print."
        ws["F3"].font = Font(italic=True, size=8, color="64748B")
    for y, col in (("CY", "C"), ("PY", "D")):
        checks.append(("Balance Sheet", "Total assets = Total equity and liabilities", y,
                       sref(BS_SHEET, col, pos["BS"][keys["total_assets"]]), sref(BS_SHEET, col, pos["BS"][keys["total_eq_liab"]])))
        checks.append(("Profit and Loss", "Profit for the year + OCI = Total comprehensive income", y,
                       f"{sref(PL_SHEET, col, pos['PL'][keys['pat']])}+{sref(PL_SHEET, col, pos['PL'][keys['oci']])}",
                       sref(PL_SHEET, col, pos["PL"][keys["tci"]])))

    # ---------------- SOCIE ----------------
    so = R.socie
    from datetime import timedelta
    open_lbl = f"Balance as at {long_date(R.py_end.replace(year=R.py_end.year - 1) + timedelta(days=1))}" if R.py_end else "Opening balance"
    comps = so["components"]
    nc = len(comps)
    ws = x.sheet("SOCIE", [44] + [17] * (nc + 1), f"Statement of Changes in Equity for the year ended {R.ctx['fy_end_long']}")
    esc_code, oe_code = eq["share_capital_line"], eq["other_equity_line"]
    x.put(ws, 5, 1, "A. Equity share capital", "heading")
    ws.cell(row=5, column=3, value=key_text(so["esc_label"])).font = Font(size=8, color="94A3B8")
    x.header(ws, 6, ["Particulars", "Amount"])
    r = 7
    py_moves = [m for m, _ in so["esc_moves"]["PY"]]
    cy_moves = [m for m, _ in so["esc_moves"]["CY"]]
    esc_open_r = r
    r += 1
    PRI, RST = set(so.get("prior_labels", [])), so.get("restated_label", "")
    mv_rows_py = []
    for m in py_moves:
        x.put(ws, r, 1, m, indent=1)
        x.put(ws, r, 2, f"=ROUND(SUMIFS(In_Equity!$D:$D,In_Equity!$A:$A,{crit('$C$5')},In_Equity!$B:$B,{crit(f'$A{r}')})/{DIV},{DEC})", numfmt=nf)
        mv_rows_py.append(r)
        r += 1
        if m in PRI and RST:  # Schedule III (2021): restated opening balance
            x.put(ws, r, 1, RST, "bold")
            x.put(ws, r, 2, f"=B{esc_open_r}+B{r - 1}", "bold", nf)
            r += 1
    esc_close_py_r = r
    x.put(ws, r, 1, f"Balance as at {R.ctx['py_end_long']}", "total")
    x.put(ws, r, 2, f"={cell_of(esc_code, 'PY')}", "total", nf)
    x.put(ws, esc_open_r, 1, open_lbl, "bold")
    x.put(ws, esc_open_r, 2, f"=B{esc_close_py_r}" + "".join(f"-B{k}" for k in mv_rows_py), "bold", nf)
    r += 1
    mv_rows_cy = []
    for m in cy_moves:
        x.put(ws, r, 1, m, indent=1)
        x.put(ws, r, 2, f"=ROUND(SUMIFS(In_Equity!$C:$C,In_Equity!$A:$A,{crit('$C$5')},In_Equity!$B:$B,{crit(f'$A{r}')})/{DIV},{DEC})", numfmt=nf)
        mv_rows_cy.append(r)
        r += 1
        if m in PRI and RST:
            x.put(ws, r, 1, RST, "bold")
            x.put(ws, r, 2, f"=B{esc_close_py_r}+B{r - 1}", "bold", nf)
            r += 1
    x.put(ws, r, 1, f"Balance as at {R.ctx['fy_end_long']}", "grand")
    x.put(ws, r, 2, f"=B{esc_close_py_r}" + "".join(f"+B{k}" for k in mv_rows_cy), "grand", nf)
    checks.append(("Changes in equity", "Equity share capital per SOCIE = Balance Sheet", "CY", f"SOCIE!$B${r}", cell_of(esc_code, "CY")))
    r += 2
    x.put(ws, r, 1, "B. Other equity", "heading")
    r += 1
    x.header(ws, r, ["Particulars"] + comps + ["Total"])
    hdr_r = r
    r += 1
    tcol = CL(nc + 2)

    def mv_formula(comp, mov, y, row, j):
        if mov == eq["profit_movement"]:
            return f"={cell_of(keys['pat'], y)}" if comp == eq["profit_subhead"] else "=0"
        if mov == eq["oci_movement"]:
            return f"={cell_of(keys['oci'], y)}" if comp == eq["oci_subhead"] else "=0"
        col = "C" if y == "CY" else "D"
        return f"=ROUND(SUMIFS(In_Equity!${col}:${col},In_Equity!$A:$A,{crit(f'{CL(j)}${hdr_r}')},In_Equity!$B:$B,{crit(f'$A{row}')})/{DIV},{DEC})"

    open_r = r
    r += 1
    py_rows = []
    for m, _ in so["mv_py"]:
        x.put(ws, r, 1, m, indent=1)
        for j, c in enumerate(comps, 2):
            x.put(ws, r, j, mv_formula(c, m, "PY", r, j), numfmt=nf)
        x.put(ws, r, nc + 2, f"=SUM(B{r}:{CL(nc + 1)}{r})", numfmt=nf)
        py_rows.append(r)
        r += 1
        if m in PRI and RST:
            x.put(ws, r, 1, RST, "bold")
            for j in range(2, nc + 3):
                x.put(ws, r, j, f"={CL(j)}{open_r}+{CL(j)}{r - 1}", "bold", nf)
            r += 1
    close_py_r = r
    x.put(ws, r, 1, f"Balance as at {R.ctx['py_end_long']}", "total")
    for j, c in enumerate(comps, 2):
        x.put(ws, r, j, f"={sub_ref(oe_code, c, 'PY')}", "total", nf)
    x.put(ws, r, nc + 2, f"=SUM(B{r}:{CL(nc + 1)}{r})", "total", nf)
    x.put(ws, open_r, 1, open_lbl, "bold")
    for j in range(2, nc + 3):
        col = CL(j)
        x.put(ws, open_r, j, f"={col}{close_py_r}" + "".join(f"-{col}{k}" for k in py_rows), "bold", nf)
    r += 1
    cy_rows = []
    for m, _ in so["mv_cy"]:
        x.put(ws, r, 1, m, indent=1)
        for j, c in enumerate(comps, 2):
            x.put(ws, r, j, mv_formula(c, m, "CY", r, j), numfmt=nf)
        x.put(ws, r, nc + 2, f"=SUM(B{r}:{CL(nc + 1)}{r})", numfmt=nf)
        cy_rows.append(r)
        r += 1
        if m in PRI and RST:
            x.put(ws, r, 1, RST, "bold")
            for j in range(2, nc + 3):
                x.put(ws, r, j, f"={CL(j)}{close_py_r}+{CL(j)}{r - 1}", "bold", nf)
            r += 1
    close_cy_r = r
    x.put(ws, r, 1, f"Balance as at {R.ctx['fy_end_long']}", "grand")
    for j in range(2, nc + 3):
        col = CL(j)
        x.put(ws, r, j, f"={col}{close_py_r}" + "".join(f"+{col}{k}" for k in cy_rows), "grand", nf)
    for j, c in enumerate(comps, 2):
        checks.append(("Changes in equity", f"Closing {c} per SOCIE = Note", "CY", f"SOCIE!${CL(j)}${close_cy_r}", sub_ref(oe_code, c, "CY")))
    _ = tcol
    x.dec_formats(ws, f"B6:{CL(nc + 2)}{r}")

    # ---------------- Cash flow ----------------
    cws = x.sheet(cfg["cashflow"]["sheet"], [72, 18, 18, 10, 22, 6], cfg["cashflow"]["title"].format_map({"fy_end_long": R.ctx["fy_end_long"]}))
    x.header(cws, 5, ["Particulars", pl_lbl["CY"], pl_lbl["PY"], "Type (not printed)", "Input code (key)", "Sign"])
    cfrow = {}
    for sec in cfg["cashflow"]["sections"]:
        for rr in sec["rows"]:
            if rr.get("code"):
                cfrow[rr["code"]] = rr
    wc_items = {it["code"]: it for st_ in L["statements"].values() for it in st_["items"] if it.get("cf_wc")}
    r, sec_start, sec_totals, cf_cell = 6, 6, [], {}
    style = {"section": "heading", "heading": "group", "subtotal": "total", "total": "total", "net": "grand", "close": "grand"}
    for row in R.cashflow:
        k = row["kind"]
        x.put(cws, r, 1, row["label"], style.get(k), indent=1 if k == "row" and row["code"] != "CF_OPEN" else 0)
        cws.cell(row=r, column=4, value=k).font = Font(color="94A3B8", size=8)
        if row["code"]:
            kc = cfg["cashflow"]["opening_cash_code"] if row["code"] == "CF_OPEN" else row["code"]
            cws.cell(row=r, column=5, value=key_text(kc)).font = Font(color="94A3B8", size=8)
            d0 = cfrow.get(row["code"], {})
            cws.cell(row=r, column=6, value=d0.get("sign", 1)).font = Font(color="94A3B8", size=8)
        if k == "section":
            sec_start = r + 1
        for col, y, incol in (("B", "CY", "C"), ("C", "PY", "D")):
            j = " ABC".index(col)
            code = row["code"]
            if k in ("section", "heading"):
                continue
            if k in ("subtotal", "total"):
                f = f"=SUMIFS({col}{sec_start}:{col}{r - 1},$D${sec_start}:$D${r - 1},$D$4)"
            elif k == "net":
                f = "=" + "+".join(f"{col}{t}" for t in sec_totals)
            elif k == "close":
                f = f"={col}{r - 2}+{col}{r - 1}"
            elif code == "CF_OPEN":
                f = f"={cell_of(keys['cash'], 'PY')}" if y == "CY" else \
                    f"=ROUND(SUMIFS(In_CF!$D:$D,In_CF!$A:$A,{crit(f'$E{r}')})/{DIV},{DEC})"
            elif y == "PY":
                f = f"=ROUND(SUMIFS(In_CF!$D:$D,In_CF!$A:$A,{crit(f'$E{r}')})/{DIV},{DEC})"
            elif code.startswith("WC:"):
                c = code[3:]
                cy_, py_ = cell_of(c, "CY"), cell_of(c, "PY")
                f = "=0" if not cy_ else (f"={py_}-{cy_}" if wc_items[c]["nature"] == "debit" else f"={cy_}-{py_}")
                mvd = (R.get("cf_wc_moves") or {}).get(c)
                if mvd and cy_:  # part of this line's movement is shown in investing / financing (GL cash flow class)
                    f += f"-({mvd})"
            else:
                d = cfrow[code]
                if d["source"] == "line":
                    ref = cell_of(d["ref"], "CY")
                    f = f"={ref}*$F{r}" if ref else "=0"
                elif d["source"] == "subhead":
                    f = f"={sub_ref(d['ref'], d['subhead'], 'CY')}*$F{r}"
                else:
                    f = f"=ROUND(SUMIFS(In_CF!$C:$C,In_CF!$A:$A,{crit(f'$E{r}')})/{DIV},{DEC})"
            x.put(cws, r, j, f, style.get(k), nf)
            cf_cell[(code, y)] = sref(cfg["cashflow"]["sheet"], col, r)
        if k == "total":
            sec_totals.append(r)
        r += 1
    cws["D4"] = "row"
    cws["D4"].font = Font(color="94A3B8", size=8)
    x.dec_formats(cws, f"B6:C{r}")
    for y in ("CY", "PY"):
        checks.append(("Cash flow", "Closing cash per cash flow = Balance Sheet", y, cf_cell[("CF_CLOSE", y)], cell_of(keys["cash"], y)))

    cws.print_area = f"A1:C{cws.max_row}"  # the working columns (type, input key, sign) stay on screen only
    cws.print_title_rows = "1:5"
    so_ws = x.wb["SOCIE"]
    so_ws.page_setup.orientation = "landscape"  # one column per equity component
    so_ws.print_area = f"A1:{CL(so_ws.max_column)}{so_ws.max_row}"

    # ---------------- PPE schedule ----------------
    if any(R.ppe.values()):
        pws = x.sheet("PPE", [26] + [15] * 13 + [3, 8, 30, 24], "Property, plant and equipment - movement schedule")
        for rr_, (lab_k, val_k) in enumerate((("PPE line", keys["ppe"]), ("Gross detail", keys["ppe_gross_detail"]), ("Dep. detail", keys["ppe_dep_detail"])), 2):
            pws.cell(row=rr_, column=18, value=lab_k).font = Font(color="94A3B8", size=8)
            pws.cell(row=rr_, column=19, value=key_text(val_k)).font = Font(color="94A3B8", size=8)
        hdr = ["Asset class", "Gross opening", "Additions", "Disposals", "Gross closing", "Dep. opening", "Dep. for year", "Dep. on disposals",
               "Dep. closing", "Net block", "TB gross", "TB dep.", "Diff gross", "Diff dep."]
        inp = {"Gross Opening": "C", "Additions": "D", "Disposals": "E", "Dep Opening": "F", "Dep For Year": "G", "Dep On Disposals": "H"}
        r = 5
        for y in ("CY", "PY"):
            if not R.ppe[y]:
                continue
            x.put(pws, r, 1, pl_lbl[y], "heading")
            r += 1
            x.header(pws, r, hdr)
            r += 1
            first = r
            tbr = "TB_Final" if y == "CY" else "TB_PY"
            for row in R.ppe[y]:
                cls = row["class"]
                x.put(pws, r, 1, cls)
                pws.cell(row=r, column=16, value=y).font = Font(color="94A3B8", size=8)
                pws.cell(row=r, column=17, value=key_text(cls)).font = Font(color="94A3B8", size=8)

                def g(field, r=r):
                    return f"=ROUND(SUMIFS(In_PPE!${inp[field]}:${inp[field]},In_PPE!$A:$A,{crit(f'$P{r}')},In_PPE!$B:$B,{crit(f'$Q{r}')})/{DIV},{DEC})"
                vals = [g("Gross Opening"), g("Additions"), g("Disposals"), f"=B{r}+C{r}-D{r}", g("Dep Opening"), g("Dep For Year"),
                        g("Dep On Disposals"), f"=F{r}+G{r}-H{r}", f"=E{r}-I{r}",
                        f"=ROUND(SUMIFS({tbr},TB_Line,{crit('$S$2')},TB_Row,{crit(f'$Q{r}')},TB_Detail,{crit('$S$3')})/{DIV},{DEC})",
                        f"=ROUND(-SUMIFS({tbr},TB_Line,{crit('$S$2')},TB_Row,{crit(f'$Q{r}')},TB_Detail,{crit('$S$4')})/{DIV},{DEC})",
                        f"=E{r}-K{r}", f"=I{r}-L{r}"]
                for j, v in enumerate(vals, 2):
                    x.put(pws, r, j, v, numfmt=nf)
                checks += [("PPE", f"{cls}: gross block per schedule = TB", y, f"PPE!$E${r}", f"PPE!$K${r}"),
                           ("PPE", f"{cls}: accumulated depreciation per schedule = TB", y, f"PPE!$I${r}", f"PPE!$L${r}")]
                r += 1
            x.put(pws, r, 1, "Total", "total")
            for j in range(2, 15):
                x.put(pws, r, j, f"=SUM({CL(j)}{first}:{CL(j)}{r - 1})", "total", nf)
            x.dec_formats(pws, f"B{first}:N{r}")
            checks.append(("PPE", "Depreciation per schedule = Profit and Loss", y, f"PPE!$G${r}",
                           sub_ref(keys["dep"], keys["ppe_dep_subhead"], y) if keys.get("ppe_dep_subhead") else cell_of(keys["dep"], y)))
            r += 2

    # ---------------- Ageing ----------------
    if R.ageing:
        gws = x.sheet("Ageing", [44] + [15] * 9 + [3, 6, 40], "Ageing schedules")
        r = 5
        for ag in R.ageing:
            src = next(a for a in L["ageing"] if a["title"] == ag["title"])
            in_sheet = "In_" + src["sheet"]
            for y in ("CY", "PY"):
                yr = ag["years"][y]
                if not yr["rows"]:
                    continue
                x.put(gws, r, 1, f"{ag['title']} - {bs_lbl[y]}", "heading")
                r += 1
                x.header(gws, r, ["Category"] + ag["buckets"] + ["Total"])
                r += 1
                first = r
                nb = len(ag["buckets"])
                for row in yr["rows"]:
                    x.put(gws, r, 1, row["category"])
                    gws.cell(row=r, column=12, value=y).font = Font(color="94A3B8", size=8)
                    gws.cell(row=r, column=13, value=key_text(row["category"])).font = Font(color="94A3B8", size=8)
                    for j, b in enumerate(ag["buckets"], 2):
                        col = CL(pack[src["sheet"]].columns.get_loc(b) + 1)
                        x.put(gws, r, j, f"=ROUND(SUMIFS({in_sheet}!${col}:${col},{in_sheet}!$A:$A,{crit(f'$L{r}')},{in_sheet}!$B:$B,{crit(f'$M{r}')})/{DIV},{DEC})", numfmt=nf)
                    x.put(gws, r, nb + 2, f"=SUM(B{r}:{CL(nb + 1)}{r})", numfmt=nf)
                    r += 1
                x.put(gws, r, 1, "Total", "total")
                for j in range(2, nb + 3):
                    x.put(gws, r, j, f"=SUM({CL(j)}{first}:{CL(j)}{r - 1})", "total", nf)
                tot = r
                r += 1
                x.put(gws, r, 1, "As per note", "group")
                x.put(gws, r, nb + 2, "=" + "+".join(line_cell[(c, y)] for c in ag["lines"] if (c, y) in line_cell) or "=0", numfmt=nf)
                checks.append(("Ageing", f"{ag['title']} total = Note", y, f"Ageing!${CL(nb + 2)}${tot}", f"Ageing!${CL(nb + 2)}${r}"))
                r += 2

    # ---------------- Share capital ----------------
    if R.share_capital["holders"]:
        sws = x.sheet("Share Capital", [40, 16, 14, 16, 14, 16], "Share capital and shareholding")
        x.header(sws, 5, ["Shareholder", "Shares CY", "% CY", "Shares PY", "% PY", "% change"])
        n = len(pack["Shareholding"])
        last = 5 + n
        for i, (_, h) in enumerate(pack["Shareholding"].iterrows(), 6):
            x.put(sws, i, 1, f"{h['Shareholder']}{' (Promoter)' if str(h['Promoter']).lower().startswith('y') else ''}")
            x.put(sws, i, 2, f"=In_Shares!C{i - 4}", numfmt="#,##0")
            x.put(sws, i, 3, f"=IFERROR(ROUND(B{i}/B${last + 1}*100,2),0)", numfmt="0.00")
            x.put(sws, i, 4, f"=In_Shares!D{i - 4}", numfmt="#,##0")
            x.put(sws, i, 5, f"=IFERROR(ROUND(D{i}/D${last + 1}*100,2),0)", numfmt="0.00")
            x.put(sws, i, 6, f"=C{i}-E{i}", numfmt="+0.00;-0.00;0.00")
        t = last + 1
        x.put(sws, t, 1, "Total shares", "total")
        x.put(sws, t, 2, f"=SUM(B6:B{last})", "total", "#,##0")
        x.put(sws, t, 4, f"=SUM(D6:D{last})", "total", "#,##0")
        x.put(sws, t + 1, 1, "Issued amount (shares x face value)", "bold")
        x.put(sws, t + 1, 2, f"=ROUND(B{t}*{SET['fv']}/{DIV},{DEC})", "bold", nf)
        x.put(sws, t + 1, 4, f"=ROUND(D{t}*{SET['fv']}/{DIV},{DEC})", "bold", nf)
        x.put(sws, t + 2, 1, "Authorised amount", "bold")
        x.put(sws, t + 2, 2, f"=ROUND({SET['auth']}*{SET['fv']}/{DIV},{DEC})", "bold", nf)
        for y, col in (("CY", "B"), ("PY", "D")):
            checks.append(("Share capital", "Shares x face value = Equity share capital", y, f"'Share Capital'!${col}${t + 1}", cell_of(esc_code, y)))

    # ---------------- Ratios ----------------
    rws = x.sheet("Ratios", [32, 34, 34, 13, 13, 12, 60], "Analytical ratios (Schedule III)")
    x.header(rws, 5, ["Ratio", "Numerator", "Denominator", "Current year", "Previous year", "Variance %", "Reason for variance"])
    rc = cfg["ratios"]
    for i, (rt, rv) in enumerate(zip(rc["ratios"], R.ratios), 6):
        x.put(rws, i, 1, rt["name"])
        x.put(rws, i, 2, rt["num_label"])
        x.put(rws, i, 3, rt["den_label"])
        for col, y in (("D", "CY"), ("E", "PY")):
            def ref_of(name, y=y):
                return cell_of(name, y) or cf_cell.get((name, y)) or "0"
            nmr = to_excel(rt["numerator"], ref_of, lambda c, s, y=y: sub_ref(c, s, y), rc["tokens"])
            dnm = to_excel(rt["denominator"], ref_of, lambda c, s, y=y: sub_ref(c, s, y), rc["tokens"])
            mult = "*100" if rt["unit"] == "%" else ""
            x.put(rws, i, " ABCDE".index(col), f'=IFERROR(ROUND({nmr}/{dnm}{mult},Ratio_Decimals),"N.A.")', numfmt="0.00")
        x.put(rws, i, 6, f'=IFERROR(ROUND((D{i}-E{i})/ABS(E{i})*100,2),"N.A.")', numfmt="0.00")
        x.put(rws, i, 7, str(rv.get("explanation") or "").strip() or (cfg["doc_texts"].get("ratios.missing", "") if rv["needs_reason"] else
                                                                       cfg["doc_texts"].get("ratios.not_applicable", "Not applicable")))
        rws.cell(row=i, column=7).alignment = Alignment(wrap_text=True, vertical="top")
    rws.conditional_formatting.add(f"F6:F{5 + len(R.ratios)}", FormulaRule(formula=['AND(ISNUMBER(F6),ABS(F6)>Variance_Threshold)'],
                                                                           fill=PatternFill("solid", fgColor="FEF3C7")))

    # ---------------- Variance review: every line vs last year, linked to the statements, with the reviewer's comment ----------------
    from .review import variance_rows
    vws = x.sheet("Variance review", [22, 52, 7, 16, 16, 16, 11, 60], "Variance review - every statement line against last year")
    x.header(vws, 5, ["Statement", "Line", "Note", "Current year", "Previous year", "Change", "Change %", "Comment"])
    codes = {(st_["sheet"], rw["label"]): rw.get("code") for st_ in R.statements.values() for rw in st_["rows"] if rw.get("kind") == "line"}
    vr = cfg["settings"].get("variance_review", {})
    i = 6
    for v in variance_rows(R, pack, cfg):
        if v["Total"]:
            continue
        code = codes.get((v["Statement"], v["Line"]))
        x.put(vws, i, 1, v["Statement"])
        x.put(vws, i, 2, v["Line"])
        x.put(vws, i, 3, v["Note"])
        for col, y in ((4, "CY"), (5, "PY")):
            x.put(vws, i, col, f"={line_cell[(code, y)]}" if (code, y) in line_cell else v[y], numfmt=nf)
        x.put(vws, i, 6, f"=D{i}-E{i}", numfmt=nf)
        x.put(vws, i, 7, f'=IFERROR(ROUND(F{i}/ABS(E{i})*100,1),"N.A.")', numfmt="0.0")
        x.put(vws, i, 8, v["Comment"] if v["Comment"] else ("Comment needed" if v["Needs comment"] else ""))
        vws.cell(row=i, column=8).alignment = Alignment(wrap_text=True, vertical="top")
        i += 1
    vws.conditional_formatting.add(f"G6:G{max(i - 1, 6)}", FormulaRule(formula=[f'AND(ISNUMBER(G6),ABS(G6)>{float(vr.get("pct", 10))})'],
                                                                       fill=PatternFill("solid", fgColor="FEF3C7")))
    vws.freeze_panes = "C6"

    # ---------------- Disclosures (user-entered tables and text) ----------------
    items = [(f"Note {nn['no']} - {a['title']}", a) for nn in R.notes for a in R.note_attachments.get(nn["group"], [])]
    items += [(f"Note {d['no']} - {d['title']}", d) for d in R.disclosure_notes]
    if items:
        dws = x.sheet("Disclosures", [60, 22, 22, 22, 22, 22], "Disclosure notes (as entered)")
        tie_cell = {}
        r = 5
        for title, d in items:
            x.put(dws, r, 1, title, "heading")
            r += 1
            if str(d.get("text", "")).strip():
                c = dws.cell(row=r, column=1, value=d["text"])
                c.alignment = Alignment(wrap_text=True, vertical="top")
                r += 1
            tbl = d.get("table")
            if tbl:
                x.header(dws, r, tbl["columns"])
                r += 1
                for row in tbl["rows"]:
                    for j, v in enumerate(row, 1):
                        pv = parse_num(v) if j > 1 and str(v).strip() and not str(v).strip().endswith("%") else None
                        cell = dws.cell(row=r, column=j, value=pv if pv is not None else v)
                        cell.alignment = Alignment(horizontal="left" if j == 1 else "right", wrap_text=True)
                        if pv is not None:
                            cell.number_format = nf
                            tie_cell[(id(tbl), str(row[0]).strip(), tbl["columns"][j - 1])] = f"Disclosures!${CL(j)}${r}"
                    r += 1
            r += 1

        # disclosure tables tie to the books (same rules as the app)
        for title, tie, tbl in R.form_ties or []:
            y = "PY" if "previous" in tie["col"].lower() else "CY"
            a_ = tie_cell.get((id(tbl), tie["row"], tie["col"])) if tbl else None
            if a_:
                b_ = to_excel(tie["expr"], lambda nm_, y=y: cell_of(nm_, y) or "0", lambda c_, s_, y=y: sub_ref(c_, s_, y), {})
                checks.append(("Note forms", f"{tie['label']} ({title})", y, a_, b_))

    # ---------------- previous-year reconciliation (cross-check decisions)
    dec = pack.get("PY_Decisions")
    if dec is not None and len(dec):
        pws = x.sheet("PY Reconciliation", [10, 18, 50, 18, 18, 16, 46, 34, 40], "Comparatives vs last year's reported figures")
        cols = ["Level", "Key", "Description", "Ours", "Reported", "Difference", "Reason", "Decision", "Comment"]
        x.header(pws, 5, cols)
        for i, (_, r) in enumerate(dec.iterrows(), 6):
            for j, k_ in enumerate(cols, 1):
                v_ = r[k_]
                cell = pws.cell(row=i, column=j, value=float(v_) if k_ in ("Ours", "Reported", "Difference") else str(v_))
                if k_ in ("Ours", "Reported", "Difference"):
                    cell.number_format = x.nf_rupee
        open_ = int(((dec["Decision"].astype(str).str.strip() == "") & (dec["Level"] != "Row")).sum())
        checks.append(("Previous year", "Differences to last year's statements without a decision", "PY", str(open_), "0"))

    # ---------------- Casting ----------------
    kws = x.sheet("Casting", [20, 70, 8, 18, 18, 14, 12], "Casting and tie-out checks (live)")
    x.header(kws, 5, ["Area", "Check", "Year", "Value A", "Value B", "Difference", "Status"])
    for i, (area, chk, y, a, b) in enumerate(checks, 6):
        x.put(kws, i, 1, area)
        x.put(kws, i, 2, chk)
        x.put(kws, i, 3, y)
        x.put(kws, i, 4, f"={a}", numfmt=x.nf_rupee)
        x.put(kws, i, 5, f"={b}", numfmt=x.nf_rupee)
        x.put(kws, i, 6, f"=ROUND(D{i}-E{i},4)", numfmt="0.00;(0.00);\"-\"")
        x.put(kws, i, 7, f'=IF(ABS(F{i})<0.000001,"OK",IF(ABS(F{i})<={TOL}+0.000001,"Rounding","CHECK"))')
        if area in ("Trial balance", "Adjustments", "Notes vs TB"):  # rupee checks: no rounding allowance
            x.put(kws, i, 7, f'=IF(ABS(F{i})<0.005,"OK","CHECK")')
    end = 5 + len(checks)
    green = PatternFill("solid", fgColor="DCFCE7")
    amber = PatternFill("solid", fgColor="FEF3C7")
    red = PatternFill("solid", fgColor="FEE2E2")
    for txt, fillc in (('"OK"', green), ('"Rounding"', amber), ('"CHECK"', red)):
        kws.conditional_formatting.add(f"G6:G{end}", CellIsRule(operator="equal", formula=[txt], fill=fillc))
    x.put(kws, 2, 4, "Checks to fix", "bold")
    x.put(kws, 2, 5, f'=COUNTIF(G6:G{end},"CHECK")', "bold", "0")
    names["Casting_Issues"] = "Casting!$E$2"
    kws.conditional_formatting.add("E2", FormulaRule(formula=["$E$2=0"], fill=green))
    kws.conditional_formatting.add("E2", FormulaRule(formula=["$E$2>0"], fill=red))
    x.put(kws, end + 2, 1, "Summary", "bold")
    x.put(kws, end + 2, 2, f'=COUNTIF(G6:G{end},"OK")&" OK, "&COUNTIF(G6:G{end},"Rounding")&" rounding, "&COUNTIF(G6:G{end},"CHECK")&" to check"', "bold")
    kws.freeze_panes = "A6"

    # ---------------- Index links ----------------
    desc = {"Company": "Reporting unit, decimals, dates, shares - every formula uses these cells", "Mapping": "Map ID -> line, row, detail (drives the TB)", "PY Reconciliation": "Comparatives vs last year's reported figures and decisions", "TB": "Trial balance with mapping and audit adjustments",
            "Adjustments": "Audit adjustments (Dr / Cr)", BS_SHEET: "Balance Sheet (linked to notes)", PL_SHEET: "Statement of Profit and Loss",
            "SOCIE": "Statement of Changes in Equity", cfg["cashflow"]["sheet"]: "Statement of Cash Flows (indirect method)",
            "Notes": "Notes - SUMIFS on mapped TB", "PPE": "PPE movement with TB tie-out", "Ageing": "Receivables / payables ageing with tie-out",
            "Share Capital": "Shareholding and promoter holding", "Ratios": "Schedule III analytical ratios", "Variance review": "Every line against last year, with comments", "Disclosures": "Disclosure notes and tables", "Casting": "All casting checks with status"}
    order = ["Casting", "Company", BS_SHEET, PL_SHEET, "SOCIE", cfg["cashflow"]["sheet"], "Notes", "PPE", "Ageing", "Share Capital", "Ratios", "Variance review", "Disclosures", "TB", "Adjustments", "PY Reconciliation", "Mapping"]
    for nm_in, d_in in (("In_CF", "Input data: cash flow items (rupees)"), ("In_Equity", "Input data: equity movements"), ("In_PPE", "Input data: PPE movement"),
                        ("In_Ageing_Receivables", "Input data: receivables ageing"), ("In_Ageing_Payables", "Input data: payables ageing"),
                        ("In_Shares", "Input data: shareholding")):
        if nm_in in x.wb.sheetnames:
            order.append(nm_in)
            desc[nm_in] = d_in + " - values entered in the app, read by the formulas"
    x.header(idx, 6, ["#", "Sheet", "Contents"])
    i = 7
    for name in order:
        if name in x.wb.sheetnames:
            idx.cell(row=i, column=1, value=i - 6)
            c = idx.cell(row=i, column=2, value=name)
            c.hyperlink = f"#'{name}'!A1"
            c.font = Font(color=x.C["primary"].lstrip("#"), underline="single")
            idx.cell(row=i, column=3, value=desc.get(name, ""))
            i += 1
    idx.cell(row=i + 1, column=2, value="Input data sheets (In_*) hold the source inputs used by the formulas.").font = Font(italic=True, size=9, color="475569")
    shown = [s for s in order if s in x.wb.sheetnames]
    rest = [s for s in x.wb.sheetnames if s not in shown and s != "Index"]
    x.wb._sheets = [x.wb["Index"]] + [x.wb[s] for s in shown] + [x.wb[s] for s in rest]
    for s in rest:
        x.wb[s].sheet_properties.tabColor = "94A3B8"
    x.wb["Casting"].sheet_properties.tabColor = x.C["accent"].lstrip("#")
    idx["B5"] = '=IF(Casting_Issues=0,"✔ Casts - all checks OK","✖ "&Casting_Issues&" casting check(s) - open the Casting sheet")'
    idx["B5"].font = Font(bold=True)
    idx.conditional_formatting.add("B5", FormulaRule(formula=["Casting_Issues=0"], fill=PatternFill("solid", fgColor="DCFCE7")))
    idx.conditional_formatting.add("B5", FormulaRule(formula=["Casting_Issues>0"], fill=PatternFill("solid", fgColor="FEE2E2")))
    for nm_, ref in names.items():
        x.wb.defined_names[nm_] = DefinedName(nm_, attr_text=ref)
    x.wb.calculation.fullCalcOnLoad = True
    # text typed by users that Excel would read as a formula (=, +, -, @ at the start) stays plain text
    risky = {str(v) for df in pack.values() if hasattr(df, "columns") for c in df.columns if df[c].dtype == object
             for v in df[c].dropna().unique() if isinstance(v, str) and v[:1] in ("=", "+", "@", "-") and not re.fullmatch(r"-?[\d.,]+", v)}
    if risky:
        for ws in x.wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value in risky:
                        c.data_type = "s"
    stamp = (meta or {}).get("stamp", "")
    for ws in x.wb.worksheets:  # printing: company and sheet at the top, version stamp and page x of y at the bottom
        ws.oddHeader.left.text = R.company.get("Company Name", "").replace("&", "&&")
        ws.oddHeader.left.size = 8
        ws.oddHeader.right.text = "&A"
        ws.oddHeader.right.size = 8
        ws.oddFooter.left.text = stamp.replace("&", "&&")
        ws.oddFooter.left.size = 7
        ws.oddFooter.right.text = "Page &P of &N"
        ws.oddFooter.right.size = 8
        ws.page_margins.top, ws.page_margins.bottom = 0.6, 0.6
    buf = io.BytesIO()
    x.wb.save(buf)
    return buf.getvalue(), len(checks)
