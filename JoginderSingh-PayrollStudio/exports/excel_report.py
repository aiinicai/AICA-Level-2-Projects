"""Excel version of the comparison (XlsxWriter): the numbers behind the PPT / PDF report.

Sheets: Summary, Per_Head (when A and B differ in length), By_Dimension,
Components, Bridge, Trend, Data_Quality, About, and - only with employee
detail - Joiners, Leavers, Largest_Changes.

Amounts are full rupees with Indian digit grouping (the display unit used on
screen applies to the PPT / PDF / HTML only). Change, Change %, totals and the
bridge residual are live formulas, with cached values so the file shows numbers
before Excel recalculates. Charts are native Excel charts.
"""

from __future__ import annotations

import io
import re

import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell as rc

from core.charts import AMBER, NAVY, SERIES, TEAL
from core.log import get_logger
from core.report import COUNT, NUMBER, Report, axis_floor, bridge_axis
from exports.excel_consolidated import INR, _Fmt, _py, _write

log = get_logger("export.excel_report")

DEC1 = "#,##0.0"
PCT = "+0.0%;-0.0%;0.0%"


class _F(_Fmt):
    def __init__(self, wb):
        super().__init__(wb)
        base = {"font_name": "Calibri", "font_size": 10}
        self.pct = wb.add_format({**base, "num_format": PCT})
        self.dec1 = wb.add_format({**base, "num_format": DEC1})
        self.num0 = wb.add_format({**base, "num_format": "#,##0"})
        self.dec1_bold = wb.add_format({**base, "num_format": DEC1, "bold": True, "top": 1, "bg_color": "#F5F7FA"})
        self.resid = wb.add_format({**base, "num_format": "#,##0.00", "bold": True, "top": 1, "bg_color": "#F5F7FA"})
        self.h2 = wb.add_format({**base, "bold": True, "font_size": 12, "font_color": NAVY})
        self.note = wb.add_format({**base, "font_color": "#64748B", "text_wrap": True, "valign": "top"})
        self.helper = wb.add_format({**base, "font_color": "#94A3B8", "italic": True})
        self.helper_num = wb.add_format({**base, "font_color": "#94A3B8", "num_format": "#,##0.00"})


def _fmt_for(f: _F, kind: str):
    return f.dec1 if kind == COUNT else f.num0 if kind == NUMBER else f.inr


def _sheet_name(name: str) -> str:
    return re.sub(r"[\[\]:*?/\\]", "_", name)[:31]


def _header(ws, f: _F, rep: Report, title: str, row: int = 0) -> int:
    ws.write(row, 0, title, f.title)
    ws.write(row + 1, 0, f"{rep.company + ' · ' if rep.company else ''}{rep.subtitle} ({rep.grain.lower()}) · "
                         f"filters: {rep.filters_text} · amounts in Rs", f.sub)
    return row + 3


def _formula(ws, r, c, formula, value, fmt) -> None:
    v = _py(value)
    ws.write_formula(r, c, formula, fmt, "" if v is None else v)


def _change_cells(ws, f: _F, r: int, ca: int, cb: int, a, b, fmt, c_out: int) -> None:
    """Change = B - A and Change % = Change / |A| as formulas (blank when either side is not in file)."""
    A, B, C = rc(r, ca), rc(r, cb), rc(r, c_out)
    d = (b - a) if pd.notna(a) and pd.notna(b) else None
    _formula(ws, r, c_out, f'=IF(OR(ISBLANK({A}),ISBLANK({B})),"",{B}-{A})', d, fmt)
    p = d / abs(a) if d is not None and a else None
    _formula(ws, r, c_out + 1, f'=IF(OR({C}="",N({A})=0),"",{C}/ABS({A}))', p, f.pct)


def _frame_rows(ws, f: _F, df: pd.DataFrame, r0: int, fmts: dict, widths: dict | None = None) -> int:
    for j, c in enumerate(df.columns):
        ws.write(r0, j, c, f.header)
        if widths and c in widths:
            ws.set_column(j, j, widths[c])
    for i, (_, row) in enumerate(df.iterrows(), start=1):
        for j, c in enumerate(df.columns):
            _write(ws, r0 + i, j, row[c], fmts.get(c, f.text))
    return r0 + len(df) + 1


# ----------------------------------------------------------------- sheets

def _summary(wb, f: _F, rep: Report) -> None:
    ws = wb.add_worksheet("Summary")
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 34)
    ws.set_column(1, 1, 16)
    ws.set_column(2, 4, 17)
    ws.set_column(5, 5, 11)
    r = _header(ws, f, rep, rep.title)
    ws.write(r, 0, f"Key measures: {rep.subtitle}", f.h2)
    r += 1
    for j, h in enumerate(["Measure", "Basis", f"A · {rep.label_a}", f"B · {rep.label_b}", "Change", "Change %"]):
        ws.write(r, j, h, f.header)
    first = r + 1
    money_rows = []
    for _, row in rep.key_rows.iterrows():
        r += 1
        fmt = _fmt_for(f, row["kind"])
        ws.write(r, 0, row["Measure"], f.text)
        ws.write(r, 1, row["Basis"], f.text)
        for c, key in ((2, "A"), (3, "B")):
            if pd.isna(row[key]):
                ws.write_blank(r, c, None, fmt)
            else:
                ws.write_number(r, c, float(row[key]), fmt)
        _change_cells(ws, f, r, 2, 3, row["A"], row["B"], fmt, 4)
        if row["kind"] not in (COUNT, NUMBER) and row["Basis"] != "monthly average":
            money_rows.append(r)
    ws.write(r + 1, 0, "Blank = not in file. Headcount and rates are monthly averages; amounts are totals. "
                       "Change and Change % are formulas.", f.sub)
    ws.freeze_panes(first, 1)
    r += 3
    if rep.insights:
        ws.write(r, 0, "What changed", f.h2)
        for line in rep.insights:
            r += 1
            ws.write(r, 0, "• " + line, f.text)
    if money_rows:
        ch = wb.add_chart({"type": "bar"})
        for col, name, color in ((2, rep.label_a, NAVY), (3, rep.label_b, TEAL)):
            ch.add_series({
                "name": name,
                "categories": [ws.name, money_rows[0], 0, money_rows[-1], 0],
                "values": [ws.name, money_rows[0], col, money_rows[-1], col],
                "fill": {"color": color}, "border": {"none": True}, "gap": 60,
            })
        ch.set_title({"name": f"{rep.label_a} vs {rep.label_b}", "name_font": {"size": 11, "color": NAVY}})
        ch.set_x_axis({"num_format": INR, "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}},
                       "num_font": {"color": "#64748B"}})
        ch.set_y_axis({"reverse": True, "num_font": {"color": "#1E293B"}})
        ch.set_legend({"position": "top"})
        ch.set_size({"width": 620, "height": 300})
        ws.insert_chart(r + 2, 0, ch)
    ws.activate()


def _per_head(wb, f: _F, rep: Report) -> None:
    if rep.per_head is None or not len(rep.per_head):
        return
    ws = wb.add_worksheet("Per_Head")
    ws.set_column(0, 0, 40)
    ws.set_column(1, 4, 16)
    r = _header(ws, f, rep, "Per head per month (like for like when the periods differ in length)")
    for j, h in enumerate(["Measure", rep.label_a, rep.label_b, "Change", "Change %"]):
        ws.write(r, j, h, f.header)
    for _, row in rep.per_head.iterrows():
        r += 1
        ws.write(r, 0, row["Measure"], f.text)
        _write(ws, r, 1, row["A"], f.inr)
        _write(ws, r, 2, row["B"], f.inr)
        _change_cells(ws, f, r, 1, 2, row["A"], row["B"], f.inr, 3)


def _by_dim(wb, f: _F, rep: Report) -> None:
    d = rep.by_dim
    if not len(d):
        return
    ws = wb.add_worksheet("By_Dimension")
    ws.set_column(0, 0, 30)
    ws.set_column(1, 3, 16)
    ws.set_column(4, 6, 12)
    r = _header(ws, f, rep, f"Where the change came from: {rep.dim_measure_label} by {rep.dim_label}")
    heads = [rep.dim_label, rep.label_a, rep.label_b, "Change", "Change %", f"HC {rep.label_a}", f"HC {rep.label_b}"]
    for j, h in enumerate(heads):
        ws.write(r, j, h, f.header)
    first = r + 1
    for _, row in d.iterrows():
        r += 1
        ws.write(r, 0, str(row["Value"]), f.text)
        _write(ws, r, 1, row["A"], f.inr)
        _write(ws, r, 2, row["B"], f.inr)
        _change_cells(ws, f, r, 1, 2, row["A"], row["B"], f.inr, 3)
        _write(ws, r, 5, row["Headcount A"], f.dec1)
        _write(ws, r, 6, row["Headcount B"], f.dec1)
    last = r
    r += 1
    ws.write(r, 0, "Total", f.total_lbl)
    for c, vals in ((1, d["A"]), (2, d["B"]), (3, d["Change"])):
        _formula(ws, r, c, f"=SUM({rc(first, c)}:{rc(last, c)})", float(vals.sum()), f.inr_bold)
    for c, vals in ((5, d["Headcount A"]), (6, d["Headcount B"])):
        _formula(ws, r, c, f"=SUM({rc(first, c)}:{rc(last, c)})", float(vals.sum()), f.dec1_bold)
    ws.write(r + 1, 0, "HC = monthly average headcount. Largest changes first; the rest fold into Others.", f.sub)
    ch = wb.add_chart({"type": "bar"})
    ch.add_series({"name": "Change", "categories": [ws.name, first, 0, last, 0],
                   "values": [ws.name, first, 3, last, 3], "gap": 50,
                   "points": [{"fill": {"color": TEAL if v >= 0 else AMBER}} for v in d["Change"]]})
    ch.set_title({"name": f"Change in {rep.dim_measure_label}", "name_font": {"size": 11, "color": NAVY}})
    ch.set_x_axis({"num_format": INR, "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
    ch.set_y_axis({"reverse": True})
    ch.set_legend({"none": True})
    ch.set_size({"width": 620, "height": max(280, 26 * len(d) + 90)})
    ws.insert_chart(3, 8, ch)
    ws.freeze_panes(first, 1)


def _components(wb, f: _F, rep: Report) -> None:
    c = rep.components
    if not len(c):
        return
    ws = wb.add_worksheet("Components")
    ws.set_column(0, 0, 13)
    ws.set_column(1, 1, 32)
    ws.set_column(2, 2, 9)
    ws.set_column(3, 6, 16)
    r = _header(ws, f, rep, f"Components: {rep.subtitle}")
    for j, h in enumerate(["Group", "Component", "One-time", rep.label_a, rep.label_b, "Change", "Change %"]):
        ws.write(r, j, h, f.header)
    first = r + 1
    for _, row in c.iterrows():
        r += 1
        ws.write(r, 0, row["Group"], f.text)
        ws.write(r, 1, row["Component"], f.text)
        ws.write(r, 2, "yes" if row["One-time"] else "", f.text)
        for col, key in ((3, "A"), (4, "B")):
            if pd.isna(row[key]):
                ws.write_string(r, col, "not in file", f.na)
            else:
                ws.write_number(r, col, float(row[key]), f.inr)
        A, B, C = rc(r, 3), rc(r, 4), rc(r, 5)
        _formula(ws, r, 5, f"=N({B})-N({A})", row["Change"], f.inr)
        _formula(ws, r, 6, f'=IF(N({A})=0,"",{C}/ABS({A}))', row["Change %"], f.pct)
    ws.write(r + 1, 0, "'not in file' = the column was absent in every file of that period; the change counts it "
                       "as 0.", f.sub)
    ws.autofilter(first - 1, 0, r, 6)
    ws.freeze_panes(first, 2)


def _bridge(wb, f: _F, rep: Report) -> None:
    br = rep.bridge
    if br is None:
        return
    ws = wb.add_worksheet("Bridge")
    ws.set_column(0, 0, 34)
    ws.set_column(1, 1, 16)
    ws.set_column(2, 2, 9)
    ws.set_column(3, 3, 62)
    r = _header(ws, f, rep, f"Variance bridge: {br.measure_label}, {rep.bridge_title}")
    for j, h in enumerate(["Step", "Amount", "People", "Explanation"]):
        ws.write(r, j, h, f.header)
    r += 1
    start_row = r
    ws.write(r, 0, f"{br.measure_label}, {rep.bridge_title.split(' to ')[0]}", f.bold)
    ws.write_number(r, 1, br.start, f.inr)
    ws.write(r, 3, "starting total", f.text)
    for s in br.steps:
        r += 1
        ws.write(r, 0, s.label, f.text)
        ws.write_number(r, 1, s.amount, f.inr)
        _write(ws, r, 2, s.people, f.num0)
        ws.write(r, 3, s.note, f.text)
    last_step = r
    r += 1
    end_row = r
    ws.write(r, 0, f"{br.measure_label}, {rep.bridge_title.split(' to ')[-1]}", f.bold)
    ws.write_number(r, 1, br.end, f.inr)
    ws.write(r, 3, "closing total", f.text)
    r += 1
    ws.write(r, 0, "Residual (must be 0)", f.total_lbl)
    steps_rng = f"{rc(start_row + 1, 1)}:{rc(last_step, 1)}" if last_step > start_row else None
    _formula(ws, r, 1, f"={rc(end_row, 1)}-{rc(start_row, 1)}" + (f"-SUM({steps_rng})" if steps_rng else ""),
             br.residual, f.resid)
    ws.write(r, 3, "closing - starting - steps", f.total_lbl)
    if rep.bridge_note:
        ws.write(r + 1, 0, rep.bridge_note, f.sub)

    # chart helper columns (stacked columns: invisible base + total / increase / decrease)
    hc = 6
    for j, h in enumerate(["Chart: label", "Base", "Total", "Increase", "Decrease"]):
        ws.write(start_row - 1, hc + j, h, f.helper)
    level = br.start
    rows = [(rep.bridge_title.split(" to ")[0], 0.0, br.start, None, None)]
    for s in br.steps:
        nxt = level + s.amount
        rows.append((s.label, min(level, nxt), None, s.amount if s.amount >= 0 else None,
                     -s.amount if s.amount < 0 else None))
        level = nxt
    rows.append((rep.bridge_title.split(" to ")[-1], 0.0, br.end, None, None))
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            _write(ws, start_row + i, hc + j, v, f.helper if j == 0 else f.helper_num)
    ws.set_column(hc, hc + 4, 12)
    last = start_row + len(rows) - 1
    ch = wb.add_chart({"type": "column", "subtype": "stacked"})
    for j, (name, color) in enumerate((("Base", None), ("Total", NAVY), ("Increase", TEAL), ("Decrease", AMBER))):
        spec = {"name": name, "categories": [ws.name, start_row, hc, last, hc],
                "values": [ws.name, start_row, hc + 1 + j, last, hc + 1 + j], "gap": 55}
        spec |= {"fill": {"none": True}, "border": {"none": True}} if color is None else \
            {"fill": {"color": color}, "border": {"none": True}}
        ch.add_series(spec)
    floor = axis_floor(br)
    lo, hi, step = bridge_axis(br)
    ch.set_y_axis({"num_format": INR, "min": lo if floor > 0 else None, "max": hi, "major_unit": step,
                   "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
    ch.set_title({"name": f"{br.measure_label}: {rep.bridge_title}" + (" (axis not from zero)" if floor > 0 else ""),
                  "name_font": {"size": 11, "color": NAVY}})
    ch.set_legend({"none": True})
    ch.set_size({"width": 760, "height": 340})
    ws.insert_chart(r + 3, 0, ch)


def _trend(wb, f: _F, rep: Report) -> None:
    t = rep.trend
    if not len(t):
        return
    ws = wb.add_worksheet("Trend")
    ws.set_column(0, 0, 10)
    ws.set_column(1, 3, 11)
    ws.set_column(4, 4 + len(t.columns), 15)
    r = _header(ws, f, rep, "Trend by month")
    cols = list(t.columns)
    ws.write(r, 0, "Month", f.header)
    for j, c in enumerate(cols, start=1):
        ws.write(r, j, c, f.header)
    first = r + 1
    for label, row in t.iterrows():
        r += 1
        ws.write(r, 0, label, f.text)
        for j, c in enumerate(cols, start=1):
            fmt = f.num0 if c in ("Headcount", "Joiners", "Leavers") else f.inr if c in rep.trend_money else f.dec1
            _write(ws, r, j, row[c], fmt)
    ws.write(r + 1, 0, "Blank = not in that month's file. Joiners / leavers are against the previous month in "
                       "the data.", f.sub)
    ws.freeze_panes(first, 1)
    money_cols = [j for j, c in enumerate(cols, start=1) if c in rep.trend_money][:5]
    if money_cols:
        ch = wb.add_chart({"type": "line"})
        for i, j in enumerate(money_cols):
            ch.add_series({"name": [ws.name, first - 1, j], "categories": [ws.name, first, 0, r, 0],
                           "values": [ws.name, first, j, r, j],
                           "line": {"color": SERIES[i], "width": 2.25},
                           "marker": {"type": "circle", "size": 5, "fill": {"color": SERIES[i]},
                                      "border": {"color": "#FFFFFF"}}})
        ch.set_y_axis({"num_format": INR, "min": 0, "major_gridlines": {"visible": True,
                                                                         "line": {"color": "#E2E8F0"}}})
        ch.set_title({"name": "Monthly amounts", "name_font": {"size": 11, "color": NAVY}})
        ch.set_legend({"position": "top"})
        ch.show_blanks_as("gap")
        ch.set_size({"width": 760, "height": 320})
        ws.insert_chart(r + 3, 0, ch)


def _quality(wb, f: _F, rep: Report) -> None:
    ws = wb.add_worksheet("Data_Quality")
    ws.set_column(0, 0, 42)
    ws.set_column(1, 1, 22)
    r = _header(ws, f, rep, "Data quality")
    q = rep.quality
    rows = [("Rows consolidated", int(q["rows"])), ("Errors", int(q["errors"])), ("Warnings", int(q["warnings"])),
            ("Info", int(q["info"])),
            ("Rows without errors", q["clean_share"] if pd.notna(q["clean_share"]) else None),
            ("Fields in every month", f"{int(q['fields_every_month'])} of {int(q['fields'])}"),
            ("Reconciliation (rows and totals vs source)", "OK" if q["recon_ok"] else "Differences")]
    ws.write(r, 0, "Check", f.header)
    ws.write(r, 1, "Result", f.header)
    for name, v in rows:
        r += 1
        ws.write(r, 0, name, f.text)
        _write(ws, r, 1, v, f.pct if name == "Rows without errors" else f.num0)
    ws.write(r + 2, 0, "Full exception detail is in the consolidated workbook (Validate & consolidate > Export).",
             f.sub)


def _about(wb, f: _F, rep: Report) -> None:
    ws = wb.add_worksheet("About")
    ws.set_column(0, 0, 26)
    ws.set_column(1, 1, 100)
    rows = [("Report", rep.title), ("Organisation", rep.company or "-"),
            ("Comparison", f"{rep.subtitle} ({rep.grain})"),
            ("A months", ", ".join(rep.months_a)), ("B months", ", ".join(rep.months_b)),
            ("Filters", rep.filters_text), ("Profile", rep.profile_name),
            ("Data run", f"{rep.run_at:%d-%b-%Y %H:%M}"), ("Generated", f"{rep.generated_at:%d-%b-%Y %H:%M}"),
            ("Amounts", "Full rupees with Indian digit grouping (PPT / PDF / HTML use the on-screen unit)."),
            ("Employee detail", "Included (switched on by the user)" if rep.detail else
             "Not included - aggregates only"),
            ("Privacy", "Generated offline on this computer. Bank account numbers are never included.")]
    ws.write(0, 0, "About this workbook", f.title)
    for i, (k, v) in enumerate(rows, start=2):
        ws.write(i, 0, k, f.bold)
        ws.write(i, 1, v, f.wrap)
    r = len(rows) + 3
    ws.write(r, 0, "Notes", f.h2)
    for n in rep.notes:
        r += 1
        ws.write(r, 1, "• " + n, f.wrap)


def _detail(wb, f: _F, rep: Report) -> None:
    for name, t in rep.detail_tables.items():
        ws = wb.add_worksheet(_sheet_name(name.replace(" ", "_")))
        r = _header(ws, f, rep, f"Employee detail: {name}")
        fmts = {c: f.inr for c in t.columns if pd.api.types.is_float_dtype(t[c])}
        widths = {c: (14 if c in fmts else 24) for c in t.columns}
        last = _frame_rows(ws, f, t, r, fmts, widths)
        ws.autofilter(r, 0, last - 1, len(t.columns) - 1)
        ws.freeze_panes(r + 1, 1)


def build_excel_report(rep: Report) -> bytes:
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"nan_inf_to_errors": True})
    wb.set_properties({"title": f"{rep.title} - {rep.subtitle}", "company": rep.company,
                       "comments": "Generated offline by Payroll Consolidation & Analytics Studio"})
    f = _F(wb)
    _summary(wb, f, rep)
    _per_head(wb, f, rep)
    _by_dim(wb, f, rep)
    _components(wb, f, rep)
    _bridge(wb, f, rep)
    _trend(wb, f, rep)
    _quality(wb, f, rep)
    _about(wb, f, rep)
    _detail(wb, f, rep)
    wb.close()
    data = buf.getvalue()
    log.info("Excel report built: %d bytes", len(data))
    return data
