"""Excel export (XlsxWriter). Consumes ExportModel only."""
from __future__ import annotations

import datetime as dt
from typing import Optional

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from .model import ExportModel, RowOut

DISCLAIMER_ROW_HEIGHT = 30
HEAD_BG = "#1f4e79"
PANEL_BG = "#dde6ee"
RED_BG, RED_FG = "#f8d7da", "#842029"
BLUE_BG, BLUE_FG = "#d6e4ff", "#1c3f8f"
AMBER_BG, AMBER_FG = "#fff0c2", "#7a5200"
GREEN_BG, GREEN_FG = "#d9f2e0", "#14532d"


class _Fmt:
    def __init__(self, wb: xlsxwriter.Workbook) -> None:
        self.wb = wb
        base = {"font_name": "Calibri", "font_size": 10, "valign": "vcenter"}
        self.base = base
        self.disc = wb.add_format({**base, "italic": True, "font_size": 9, "font_color": "#7a1f1f", "text_wrap": True, "valign": "top"})
        self.title = wb.add_format({**base, "bold": True, "font_size": 15, "font_color": HEAD_BG})
        self.h2 = wb.add_format({**base, "bold": True, "font_size": 12, "font_color": HEAD_BG, "bottom": 1})
        self.head = wb.add_format({**base, "bold": True, "font_color": "#ffffff", "bg_color": HEAD_BG, "border": 1, "text_wrap": True, "align": "center"})
        self.head_left = wb.add_format({**base, "bold": True, "font_color": "#ffffff", "bg_color": HEAD_BG, "border": 1, "text_wrap": True})
        self.panel = wb.add_format({**base, "bold": True, "bg_color": PANEL_BG, "border": 1})
        self.text = wb.add_format({**base, "border": 1})
        self.wrap = wb.add_format({**base, "border": 1, "text_wrap": True, "valign": "top"})
        self.plain = wb.add_format(base)
        self.plain_wrap = wb.add_format({**base, "text_wrap": True, "valign": "top"})
        self.bold = wb.add_format({**base, "bold": True})
        self.center = wb.add_format({**base, "border": 1, "align": "center"})
        self.pct = wb.add_format({**base, "border": 1, "num_format": "0.0%", "align": "center"})
        self.chg = wb.add_format({**base, "border": 1, "num_format": "0.###", "align": "center"})
        self.int = wb.add_format({**base, "border": 1, "num_format": "0", "align": "center"})
        self.red = wb.add_format({"bg_color": RED_BG, "font_color": RED_FG, "bold": True})
        self.blue = wb.add_format({"bg_color": BLUE_BG, "font_color": BLUE_FG, "bold": True})
        self.amber = wb.add_format({"bg_color": AMBER_BG, "font_color": AMBER_FG, "bold": True})
        self.green = wb.add_format({"bg_color": GREEN_BG, "font_color": GREEN_FG, "bold": True})
        self.low_conf = wb.add_format({"bg_color": "#ffe8a3"})
        self.date = wb.add_format({**base, "num_format": "dd mmm yyyy", "border": 1})
        self._num: dict[int, xlsxwriter.format.Format] = {}

    def num(self, decimals: int):
        if decimals not in self._num:
            nf = "0" if decimals <= 0 else "0." + "0" * decimals
            self._num[decimals] = self.wb.add_format({**self.base, "border": 1, "num_format": nf, "align": "center"})
        return self._num[decimals]


def _decimals(text: str) -> int:
    t = text.strip().lstrip("<>=")
    return len(t.split(".")[1]) if "." in t else 0


def _banner(ws, m: ExportModel, f: _Fmt, ncols: int) -> int:
    ws.merge_range(0, 0, 0, max(ncols - 1, 5), m.disclaimer, f.disc)
    ws.set_row(0, DISCLAIMER_ROW_HEIGHT)
    ws.set_footer("&L&8" + m.disclaimer.replace("&", "&&") + "&R&8Page &P of &N")
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    return 1


# ---------------------------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------------------------

def _summary(wb, m: ExportModel, f: _Fmt) -> None:
    ws = wb.add_worksheet("Summary")
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 34)
    ws.set_column(1, 1, 16)
    ws.set_column(2, 2, 12)
    ws.set_column(3, 3, 22)
    ws.set_column(4, 4, 18)
    ws.set_column(5, 5, 14)
    ws.set_column(6, 6, 12)
    ws.set_column(7, 7, 70)
    r = _banner(ws, m, f, 8)
    ws.write(r, 0, m.title, f.title)
    r += 2
    sm = m.summary
    rows = [
        ("Patient", m.patient_name),
        ("Age / sex", m.patient_line),
        ("Laboratory", ", ".join(m.labs)),
        ("Reports compared" if m.mode == "multi" else "Report", f"{m.report_count}"),
        ("Date range" if m.mode == "multi" else "Collection date", f"{m.date_from} to {m.date_to}" if m.mode == "multi" else sm.collection_date),
        ("Date taken from", sm.date_source),
        ("Source files", "; ".join(m.source_files)),
        ("Parameters read (latest report)", str(sm.total)),
        ("Within range", str(sm.within)),
        ("Outside range", str(sm.outside)),
        ("No reference range printed", str(sm.no_range)),
        ("Needs review (below confidence threshold)", str(sm.needs_review)),
        ("Unmapped names", str(sm.unmapped)),
    ]
    for k, v in rows:
        ws.write(r, 0, k, f.bold)
        ws.merge_range(r, 1, r, 7, v, f.plain)
        r += 1
    r += 1
    if m.mode == "multi":
        ws.write(r, 0, "Movement between the earliest and the latest report", f.h2)
        r += 1
        for title in ("New abnormal", "Worsening", "Improving", "Normalised"):
            ws.write(r, 0, title, f.bold)
            items = m.movement.get(title, [])
            ws.merge_range(r, 1, r, 7, "; ".join(items) if items else "None", f.plain_wrap)
            if len(items) > 3:
                ws.set_row(r, 15 * (1 + len(items) // 3))
            r += 1
        r += 1
    if sm.critical:
        ws.write(r, 0, "Critical alerts", f.h2)
        r += 1
        ws.merge_range(r, 0, r, 7, m.placeholder_note, f.disc)
        r += 1
        for it in sm.critical:
            ws.write(r, 0, it.name, f.bold)
            ws.merge_range(r, 1, r, 7, f"{it.value_text} {it.unit} ({it.direction}). {it.critical_reason}", f.plain_wrap)
            r += 1
        r += 1
    ws.write(r, 0, "Values outside the printed reference range (latest report)", f.h2)
    r += 1
    heads = ["Parameter", "Value", "Unit", "Reference range", "Direction", "% beyond limit", "Severity", "What the test measures"]
    for c, h in enumerate(heads):
        ws.write(r, c, h, f.head)
    r += 1
    if not sm.flagged:
        ws.merge_range(r, 0, r, 7, "No values outside the printed reference range.", f.plain)
        r += 1
    last_panel = None
    for it in sm.flagged:
        if it.panel != last_panel:
            ws.merge_range(r, 0, r, 7, it.panel, f.panel)
            last_panel = it.panel
            r += 1
        fmt = f.red if it.direction == "above range" else f.blue if it.direction == "below range" else f.amber
        ws.write(r, 0, it.name + (" (review)" if it.needs_review else ""), f.text)
        ws.write(r, 1, it.value_text, fmt)
        ws.write(r, 2, it.unit, f.text)
        ws.write(r, 3, it.ref_text, f.text)
        ws.write(r, 4, it.direction, f.text)
        if it.deviation_pct is not None:
            ws.write_number(r, 5, round(it.deviation_pct, 1), f.chg)
        else:
            ws.write(r, 5, "", f.text)
        ws.write(r, 6, it.severity, f.text)
        ws.write(r, 7, it.description, f.wrap)
        r += 1
    r += 1
    ws.write(r, 0, "Within range (latest report)", f.h2)
    r += 1
    for panel, items in sm.within_by_panel.items():
        ws.write(r, 0, panel, f.bold)
        ws.merge_range(r, 1, r, 7, "; ".join(items), f.plain_wrap)
        ws.set_row(r, 15 * (1 + len("; ".join(items)) // 110))
        r += 1
    if m.narratives:
        r += 1
        ws.write(r, 0, "Impression text from narrative reports (not compared numerically)", f.h2)
        r += 1
        for lab, n in m.narratives:
            ws.write(r, 0, f"{lab} - {n.title}", f.bold)
            ws.merge_range(r, 1, r, 7, n.text, f.plain_wrap)
            ws.set_row(r, 15 * (1 + len(n.text) // 110))
            r += 1
    if m.warnings or m.summary.warnings:
        r += 1
        ws.write(r, 0, "Warnings", f.h2)
        r += 1
        for w in list(dict.fromkeys(m.warnings + m.summary.warnings)):
            ws.merge_range(r, 0, r, 7, w, f.plain_wrap)
            r += 1
    ws.write(r + 1, 0, m.disclaimer, f.disc)


# ---------------------------------------------------------------------------------------------
# Comparison matrix (also used by "Abnormal Only")
# ---------------------------------------------------------------------------------------------

def _matrix(wb, name: str, m: ExportModel, rows: list[RowOut], f: _Fmt, empty_note: str) -> None:
    ws = wb.add_worksheet(name)
    n = m.n_columns
    c_first = 2 + n                    # First
    c_latest, c_chg, c_pct, c_trend, c_days, c_rng = c_first + 1, c_first + 2, c_first + 3, c_first + 4, c_first + 5, c_first + 6
    c_flag0 = c_first + 7
    width = c_flag0
    r0 = _banner(ws, m, f, width)
    ws.merge_range(r0, 0, r0, width - 1, f"{m.patient_name}  |  {m.date_from} to {m.date_to}  |  flagged against the range printed on each report", f.title)
    hdr = r0 + 2
    ws.write(hdr, 0, "Parameter", f.head_left)
    ws.write(hdr, 1, "Unit", f.head)
    for i, lab in enumerate(m.columns):
        ws.write(hdr, 2 + i, lab, f.head)
    for c, h in ((c_first, "First value"), (c_latest, "Latest value"), (c_chg, "Change"), (c_pct, "% change"),
                 (c_trend, "Trend"), (c_days, "Days first to latest"), (c_rng, "Ref. range changed")):
        ws.write(hdr, c, h, f.head)
    for i, lab in enumerate(m.columns):
        ws.write(hdr, c_flag0 + i, f"Flag {lab}", f.head)
    ws.set_row(hdr, 32)
    ws.set_column(0, 0, 38)
    ws.set_column(1, 1, 12)
    ws.set_column(2, 1 + n, 13)
    ws.set_column(c_first, c_latest, 12)
    ws.set_column(c_chg, c_pct, 11)
    ws.set_column(c_trend, c_trend, 20)
    ws.set_column(c_days, c_rng, 14)
    ws.set_column(c_flag0, c_flag0 + n - 1, 9, None, {"level": 1, "hidden": True})
    ws.freeze_panes(hdr + 1, 1)         # frozen header rows and first column
    if not rows:
        ws.merge_range(hdr + 1, 0, hdr + 1, width - 1, empty_note, f.plain)
        return
    r = hdr + 1
    first_data = r
    last_panel = None
    for row in rows:
        if row.panel != last_panel:
            ws.merge_range(r, 0, r, c_rng, row.panel, f.panel)
            last_panel = row.panel
            r += 1
        ws.write(r, 0, row.name, f.text)
        ws.write(r, 1, row.unit, f.center)
        for i, cell in enumerate(row.cells):
            col = 2 + i
            if cell is None:
                ws.write_blank(r, col, None, f.text)          # missing = blank, never zero
                ws.write_string(r, c_flag0 + i, "", f.plain)
                continue
            if cell.value is not None and not cell.text.startswith(("<", ">")):
                ws.write_number(r, col, cell.value, f.num(_decimals(cell.text)))
            else:
                ws.write_string(r, col, cell.text, f.center)
            ws.write_string(r, c_flag0 + i, cell.flag, f.plain)
            if row.range_changed:
                ws.write_comment(r, col, f"Reference range on this report: {cell.ref_text or 'none printed'}", {"x_scale": 1.6, "y_scale": 0.6})
        a, b = xl_rowcol_to_cell(r, 2), xl_rowcol_to_cell(r, 1 + n)
        rng = f"{a}:{b}"
        first_c, latest_c = xl_rowcol_to_cell(r, c_first), xl_rowcol_to_cell(r, c_latest)
        ws.write_formula(r, c_first, f'=IFERROR(INDEX({rng},MATCH(TRUE,INDEX(ISNUMBER({rng}),0),0)),"")',
                         f.chg, row.first if row.first is not None else "")
        ws.write_formula(r, c_latest, f'=IFERROR(LOOKUP(2,1/ISNUMBER({rng}),{rng}),"")', f.chg, row.latest if row.latest is not None else "")
        two = f"COUNT({rng})>=2"
        ws.write_formula(r, c_chg, f'=IF(AND({two},ISNUMBER({first_c}),ISNUMBER({latest_c})),{latest_c}-{first_c},"")', f.chg,
                         row.abs_change if row.abs_change is not None else "")
        ws.write_formula(r, c_pct, f'=IF(AND({two},ISNUMBER({first_c}),ISNUMBER({latest_c})),IF({first_c}<>0,({latest_c}-{first_c})/ABS({first_c}),""),"")', f.pct,
                         (row.pct_change / 100.0) if row.pct_change is not None else "")
        ws.write(r, c_trend, row.trend, f.text)
        if row.days is not None:
            ws.write_number(r, c_days, row.days, f.int)
        else:
            ws.write_blank(r, c_days, None, f.text)
        ws.write(r, c_rng, "⚑ changed" if row.range_changed else "", f.center)
        r += 1
    last_data = r - 1
    # live conditional formatting: each value is coloured by ITS OWN report's flag (helper columns)
    first_cell = xl_rowcol_to_cell(first_data, 2)
    rng_all = f"{first_cell}:{xl_rowcol_to_cell(last_data, 1 + n)}"
    flag_ref = xl_rowcol_to_cell(first_data, c_flag0)
    for flag, fmt in (("H", f.red), ("L", f.blue), ("A", f.amber)):
        ws.conditional_format(rng_all, {"type": "formula", "criteria": f'={flag_ref}="{flag}"', "format": fmt})
    trend_rng = f"{xl_rowcol_to_cell(first_data, c_trend)}:{xl_rowcol_to_cell(last_data, c_trend)}"
    for txt, fmt in (("Worsening", f.red), ("New abnormal", f.red), ("Improving", f.green), ("Normalised", f.green), ("Changed within range", f.amber)):
        ws.conditional_format(trend_rng, {"type": "cell", "criteria": "==", "value": f'"{txt}"', "format": fmt})
    pct_rng = f"{xl_rowcol_to_cell(first_data, c_pct)}:{xl_rowcol_to_cell(last_data, c_pct)}"
    ws.conditional_format(pct_rng, {"type": "cell", "criteria": ">=", "value": 0.1, "format": f.amber})
    ws.conditional_format(pct_rng, {"type": "cell", "criteria": "<=", "value": -0.1, "format": f.amber})
    ws.autofilter(hdr, 0, last_data, c_rng)
    ws.write(r + 1, 0, "Colour: red = above the range printed on that report, blue = below, amber = different from the expected result.", f.disc)
    ws.write(r + 2, 0, m.disclaimer, f.disc)


# ---------------------------------------------------------------------------------------------
# Trends (native Excel charts)
# ---------------------------------------------------------------------------------------------

def _trends(wb, m: ExportModel, f: _Fmt) -> None:
    ws = wb.add_worksheet("Trends")
    r = _banner(ws, m, f, 14)
    ws.set_column(0, 0, 14)
    ws.set_column(1, 4, 11)
    ws.write(r, 0, "Trend charts: abnormal and changed parameters first. The shaded band is the reference range printed on each report.", f.plain)
    r += 2
    if not m.trends:
        ws.write(r, 0, "No parameter has two or more numeric values to chart.", f.plain)
        return
    for t in m.trends:
        ws.write(r, 0, f"{t.name} ({t.unit})" if t.unit else t.name, f.h2)
        r += 1
        for c, h in enumerate(["Date", "Value", "Ref low", "Range width", "Ref high"]):
            ws.write(r, c, h, f.head)
        d0 = r + 1
        for i, (d, v, lo, hi) in enumerate(zip(t.dates, t.values, t.low, t.high)):
            rr = d0 + i
            try:
                ws.write_datetime(rr, 0, dt.datetime.fromisoformat(d), f.date)
            except ValueError:
                ws.write_string(rr, 0, t.labels[i], f.text)
            ws.write_number(rr, 1, v, f.chg)
            lo_v = lo if lo is not None else (0 if hi is not None else None)
            if lo_v is not None and hi is not None:
                ws.write_number(rr, 2, lo_v, f.chg)
                ws.write_number(rr, 3, hi - lo_v, f.chg)
                ws.write_number(rr, 4, hi, f.chg)
            else:
                for c in (2, 3, 4):
                    ws.write_blank(rr, c, None, f.text)
        d1 = d0 + len(t.dates) - 1
        sheet = "'Trends'"
        cats = [sheet.strip("'"), d0, 0, d1, 0]
        area = wb.add_chart({"type": "area", "subtype": "stacked"})
        area.add_series({"name": "Ref low", "categories": cats, "values": [sheet.strip("'"), d0, 2, d1, 2], "fill": {"none": True}, "border": {"none": True}})
        area.add_series({"name": "Reference range", "categories": cats, "values": [sheet.strip("'"), d0, 3, d1, 3],
                         "fill": {"color": "#8fd19e", "transparency": 55}, "border": {"none": True}})
        line = wb.add_chart({"type": "line"})
        line.add_series({"name": t.name, "categories": cats, "values": [sheet.strip("'"), d0, 1, d1, 1],
                         "line": {"color": "#1f4e79", "width": 2.0}, "marker": {"type": "circle", "size": 6, "fill": {"color": "#1f4e79"}},
                         "data_labels": {"value": True, "position": "above", "font": {"size": 8}}})
        area.combine(line)
        area.set_title({"name": f"{t.name} ({t.unit})" if t.unit else t.name, "name_font": {"size": 11}})
        area.set_x_axis({"date_axis": True, "num_format": "dd mmm yy", "num_font": {"size": 8}})
        area.set_y_axis({"name": t.unit, "major_gridlines": {"visible": True, "line": {"color": "#dddddd"}}})
        area.set_legend({"position": "bottom", "delete_series": [0]})
        area.set_size({"width": 560, "height": 280})
        area.show_blanks_as("gap")
        ws.insert_chart(r - 1, 6, area)
        r = max(d1 + 3, r + 15)


# ---------------------------------------------------------------------------------------------
# Extracted data / needs review / disclaimer
# ---------------------------------------------------------------------------------------------

_EX_HEAD = ["Report", "Source file", "Page", "Panel (as printed)", "Name (as printed)", "Canonical name", "Value (as printed)", "Unit (as printed)",
            "Value (standard unit)", "Standard unit", "Reference range (as printed)", "Ref low (standard)", "Ref high (standard)",
            "Flag printed", "Flag computed", "Confidence", "Edited by user", "Conversion note", "Notes"]


def _extracted_sheet(wb, name: str, m: ExportModel, items, f: _Fmt, intro: str) -> None:
    ws = wb.add_worksheet(name)
    r = _banner(ws, m, f, len(_EX_HEAD))
    ws.merge_range(r, 0, r, len(_EX_HEAD) - 1, intro, f.plain_wrap)
    ws.set_row(r, 30)
    hdr = r + 1
    for c, h in enumerate(_EX_HEAD):
        ws.write(hdr, c, h, f.head)
    widths = [14, 28, 6, 24, 32, 28, 14, 12, 14, 12, 28, 10, 10, 8, 8, 10, 8, 40, 60]
    for c, w in enumerate(widths):
        ws.set_column(c, c, w)
    ws.freeze_panes(hdr + 1, 0)
    r = hdr + 1
    for e in items:
        vals = [e.column, e.source_file, e.page, e.panel, e.raw_name, e.canonical, e.value_text, e.unit, e.value_std, e.unit_std, e.ref_text,
                e.ref_low_std, e.ref_high_std, e.flag_printed, e.flag_computed, e.confidence, "yes" if e.edited else "", e.conversion_note, e.notes]
        for c, v in enumerate(vals):
            if c == 15:
                ws.write_number(r, c, v, f.chg)
            elif c == 2:
                ws.write_number(r, c, v, f.int)
            else:
                ws.write(r, c, v, f.wrap if c in (17, 18) else f.text)
        if e.needs_review:
            ws.write_number(r, 15, e.confidence, wb.add_format({"num_format": "0.000", "bg_color": "#ffe8a3", "border": 1}))
        r += 1
    if items:
        ws.autofilter(hdr, 0, r - 1, len(_EX_HEAD) - 1)
    else:
        ws.write(r, 0, "Nothing to list.", f.plain)
    ws.write(r + 1, 0, m.disclaimer, f.disc)


def _extracted_with_range_notes(m: ExportModel):
    notes = {}
    for row in m.rows:
        if row.range_changed:
            notes[row.name] = row.range_note
    return notes


def _disclaimer_sheet(wb, m: ExportModel, f: _Fmt) -> None:
    ws = wb.add_worksheet("Disclaimer")
    ws.set_column(0, 0, 110)
    ws.write(0, 0, "Disclaimer", f.title)
    ws.write(2, 0, m.disclaimer, wb.add_format({**f.base, "bold": True, "font_size": 12, "text_wrap": True}))
    lines = [
        "",
        "This workbook was produced offline by MedCompare from the PDF report(s) listed on the Summary sheet.",
        "Values are described against the reference range printed on each report (above range / below range). The software does not diagnose and does not advise treatment.",
        "Every extracted value carries a confidence score, its source file and page. Values below the confidence threshold "
        f"({m.confidence_threshold:.2f}) are listed on the Needs Review sheet and were presented to the user for confirmation before export.",
        m.placeholder_note,
        "Severity words (mild, moderate, marked) are descriptive cut-offs taken from settings.json and are not clinical grades.",
        "",
        f"Generated on {m.generated_on}.",
    ]
    for i, t in enumerate(lines):
        ws.write(3 + i, 0, t, f.plain_wrap)
    ws.set_footer("&L&8" + m.disclaimer.replace("&", "&&") + "&R&8Page &P of &N")


def write_excel(model: ExportModel, path: str) -> str:
    wb = xlsxwriter.Workbook(path, {"strings_to_numbers": False, "strings_to_formulas": False, "strings_to_urls": False})
    wb.set_properties({"title": f"Report summary - {model.patient_name}", "subject": "Automated summary", "comments": model.disclaimer})
    f = _Fmt(wb)
    _summary(wb, model, f)
    _matrix(wb, "Comparison", model, model.rows, f, "No parameters were extracted.")
    _trends(wb, model, f)
    _matrix(wb, "Abnormal Only", model, model.abnormal_rows, f, "No values outside the printed reference range.")
    _extracted_sheet(wb, "Extracted Data", model, model.extracted, f,
                     "Every value that was read, with its source file, page and confidence. " + " ".join(
                         f"[{k}] {v}" for k, v in _extracted_with_range_notes(model).items()))
    _extracted_sheet(wb, "Needs Review", model, model.review, f,
                     "Values below the confidence threshold or with unmapped names. They were shown to the user for confirmation before this file was exported.")
    _disclaimer_sheet(wb, model, f)
    wb.close()
    return path
