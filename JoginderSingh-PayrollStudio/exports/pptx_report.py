"""PowerPoint report (python-pptx, 16:9): the comparison on screen as a leadership deck.

Charts are native PowerPoint charts (editable: right-click > Edit Data), so the
numbers stay with the slide. Tables are native tables. The deck shows
aggregates only unless the report was built with employee detail.
"""

from __future__ import annotations

import io
from typing import Optional, Sequence

import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from core.charts import AMBER, BG, GRID, INK, MUTED, NAVY, SERIES, TEAL, unit_title
from core.fmt import inr, money, scale
from core.log import get_logger
from core.report import Report, axis_floor, bridge_axis, nice_step

log = get_logger("export.pptx")

W, H = Inches(13.333), Inches(7.5)
M = Inches(0.55)
FONT = "Segoe UI"
INR_FMT = r'[>=10000000]##\,##\,##\,##0;[>=100000]##\,##\,##0;##,##0'
DETAIL_ROWS = 18


def _rgb(hex_: str) -> RGBColor:
    return RGBColor.from_string(hex_.lstrip("#"))


def _num_fmt(unit: str) -> str:
    return INR_FMT if unit == "Rs" else "#,##0.00"


# ----------------------------------------------------------------- basics

def _text(slide, left, top, width, height, text: str, size=12, bold=False, color=INK, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.02)
    lines = text if isinstance(text, list) else [text]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = _rgb(color)
    return tb


def _header(slide, title: str, sub: str = "") -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, M, Inches(0.42), Inches(0.08), Inches(0.62))
    bar.fill.solid()
    bar.fill.fore_color.rgb = _rgb(TEAL)
    bar.line.fill.background()
    _text(slide, M + Inches(0.2), Inches(0.32), W - 2 * M, Inches(0.5), title, 24, True, NAVY)
    if sub:
        _text(slide, M + Inches(0.2), Inches(0.82), W - 2 * M, Inches(0.35), sub, 12, False, MUTED)


def _footer(slide, rep: Report, n: int) -> None:
    txt = (f"Confidential · {rep.company + ' · ' if rep.company else ''}{rep.subtitle} · "
           f"generated offline {rep.generated_at:%d-%b-%Y} · "
           + ("contains employee detail" if rep.detail else "aggregates only"))
    _text(slide, M, H - Inches(0.42), W - 2 * M - Inches(0.6), Inches(0.3), txt, 9, False, MUTED)
    _text(slide, W - M - Inches(0.6), H - Inches(0.42), Inches(0.6), Inches(0.3), str(n), 9, False, MUTED,
          PP_ALIGN.RIGHT)


def _slide(prs, rep: Report, title: str, sub: str = ""):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _header(s, title, sub)
    _footer(s, rep, len(prs.slides))
    return s


def _table(slide, df: pd.DataFrame, left, top, width, right: Sequence[str] = (), widths: Optional[list] = None,
           size: int = 10, row_h=Inches(0.3), bold_last: bool = False):
    rows, cols = len(df) + 1, len(df.columns)
    gt = slide.shapes.add_table(rows, cols, left, top, width, row_h * rows).table
    widths = widths or [1 / cols] * cols
    for j, w in enumerate(widths):
        gt.columns[j].width = Emu(int(width * w))
    for i in range(rows):
        gt.rows[i].height = row_h
    right = set(right)

    def put(cell, text, bold=False, color=INK, fill=None, align=PP_ALIGN.LEFT):
        cell.text = ""
        p = cell.text_frame.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = str(text)
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = _rgb(color)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        cell.margin_left = cell.margin_right = Inches(0.07)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _rgb(fill or "#FFFFFF")

    for j, c in enumerate(df.columns):
        put(gt.cell(0, j), c, True, "#FFFFFF", NAVY, PP_ALIGN.RIGHT if c in right else PP_ALIGN.LEFT)
    for i, (_, r) in enumerate(df.iterrows(), start=1):
        last = bold_last and i == rows - 1
        fill = BG if last else ("#FFFFFF" if i % 2 else "#FAFBFC")
        for j, c in enumerate(df.columns):
            put(gt.cell(i, j), r[c], last, INK, fill, PP_ALIGN.RIGHT if c in right else PP_ALIGN.LEFT)
    return gt


def _style_chart(chart, unit: Optional[str], value_title: str = "", legend: bool = False) -> None:
    chart.has_title = False
    chart.font.size = Pt(10)
    chart.font.name = FONT
    chart.font.color.rgb = _rgb(MUTED)
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(10)
        chart.legend.font.color.rgb = _rgb(INK)
    va = chart.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = _rgb(GRID)
    va.format.line.fill.background()
    va.tick_labels.number_format = _num_fmt(unit) if unit else "#,##0"
    va.tick_labels.number_format_is_linked = False
    if value_title:
        va.has_title = True
        va.axis_title.text_frame.text = value_title
        r = va.axis_title.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.bold = Pt(10), False
        r.font.color.rgb = _rgb(MUTED)
    ca = chart.category_axis
    ca.format.line.color.rgb = _rgb(GRID)
    ca.tick_labels.font.color.rgb = _rgb(INK)
    ca.has_major_gridlines = False


def _label_points(series, texts: Sequence[str], pos=XL_LABEL_POSITION.OUTSIDE_END, size=9) -> None:
    for i, t in enumerate(texts):
        if not t:
            continue
        dl = series.points[i].data_label
        dl.has_text_frame = True
        dl.text_frame.text = t
        r = dl.text_frame.paragraphs[0].runs[0]
        r.font.size = Pt(size)
        r.font.color.rgb = _rgb(INK)
        if pos is not None:
            dl.position = pos


def _signed(v: float, unit: str) -> str:
    return ("+" if v > 0 else "-" if v < 0 else "") + money(abs(v), unit)


def _clean(vals) -> list:
    return [None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v) for v in vals]


# ----------------------------------------------------------------- charts

def _waterfall(slide, rep: Report, left, top, width, height) -> None:
    br = rep.bridge
    u = rep.unit
    floor = axis_floor(br)
    # step amounts go into the category labels (stacked charts cannot place labels above a bar)
    cats, base, up, down, total = [], [], [], [], []
    cats.append(f"{rep.bridge_title.split(' to ')[0]}\n{money(br.start, u)}")
    base.append(0)
    up.append(None)
    down.append(None)
    total.append(scale(br.start, u))
    level = br.start
    for s in br.steps:
        nxt = level + s.amount
        cats.append(f"{s.label}\n{_signed(s.amount, u)}")
        base.append(scale(min(level, nxt), u))
        total.append(None)
        up.append(scale(s.amount, u) if s.amount >= 0 else None)
        down.append(scale(-s.amount, u) if s.amount < 0 else None)
        level = nxt
    cats.append(f"{rep.bridge_title.split(' to ')[-1]}\n{money(br.end, u)}")
    base.append(0)
    up.append(None)
    down.append(None)
    total.append(scale(br.end, u))

    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("Base", base)
    cd.add_series("Total", total)
    cd.add_series("Increase", up)
    cd.add_series("Decrease", down)
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, left, top, width, height, cd).chart
    _style_chart(chart, u, unit_title(u))
    plot = chart.plots[0]
    plot.gap_width = 55
    plot.overlap = 100
    colors = [None, NAVY, TEAL, AMBER]
    for ser, col in zip(plot.series, colors):
        if col is None:
            ser.format.fill.background()
            ser.format.line.fill.background()
        else:
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = _rgb(col)
            ser.format.line.fill.background()
    lo, hi, step = bridge_axis(br, 1 / scale(1.0, u))
    va = chart.value_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = lo, hi, step
    if floor > 0:
        start_rs = va.minimum_scale / scale(1.0, u)  # back from display unit to rupees
        _text(slide, left, top + height - Inches(0.05), width, Inches(0.3),
              f"Axis starts at {money(start_rs, u)}, not zero, so the steps are visible", 9, False, MUTED)


def _no_invert(series) -> None:
    """Each coloured data point (c:dPt) defaults to 'invert if negative' (white fill); switch it off."""
    from pptx.oxml.ns import qn
    from lxml import etree
    for dpt in series._element.findall(qn("c:dPt")):
        if dpt.find(qn("c:invertIfNegative")) is None:
            el = etree.SubElement(dpt, qn("c:invertIfNegative"))
            el.set("val", "0")
            dpt.remove(el)
            dpt.find(qn("c:idx")).addnext(el)


def _change_bars(slide, labels, changes, unit, left, top, width, height) -> None:
    cd = CategoryChartData()
    cd.categories = list(labels)
    cd.add_series("Change", [scale(v, unit) for v in changes])
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, left, top, width, height, cd).chart
    _style_chart(chart, unit, f"Change, {unit_title(unit)}")
    chart.category_axis.reverse_order = True
    from pptx.enum.chart import XL_TICK_LABEL_POSITION
    chart.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    plot = chart.plots[0]
    plot.gap_width = 45
    ser = plot.series[0]
    ser.invert_if_negative = False
    for i, v in enumerate(changes):
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = _rgb(TEAL if v >= 0 else AMBER)
    _no_invert(ser)
    _label_points(ser, [_signed(v, unit) for v in changes])
    m = max((abs(scale(v, unit)) for v in changes), default=1) or 1
    step = nice_step(m * 3.2, 6)
    lim = float(np.ceil(m * 1.6 / step) * step)
    va = chart.value_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = -lim, lim, step


def _paired(slide, labels, a, b, name_a, name_b, unit, left, top, width, height) -> None:
    cd = CategoryChartData()
    cd.categories = list(labels)
    cd.add_series(name_a, _clean([scale(x, unit) for x in a]))
    cd.add_series(name_b, _clean([scale(x, unit) for x in b]))
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, left, top, width, height, cd).chart
    _style_chart(chart, unit, unit_title(unit), legend=True)
    chart.category_axis.reverse_order = True
    plot = chart.plots[0]
    plot.gap_width, plot.overlap = 40, -5
    for ser, col in zip(plot.series, (NAVY, TEAL)):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = _rgb(col)


def _lines(slide, periods, series: dict, unit: Optional[str], left, top, width, height, title_axis: str) -> None:
    cd = CategoryChartData()
    cd.categories = list(periods)
    for name, vals in list(series.items())[:5]:
        cd.add_series(name, _clean([v if unit is None else scale(v, unit) for v in vals]))
    chart = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, left, top, width, height, cd).chart
    _style_chart(chart, unit, title_axis, legend=len(series) > 1)
    from pptx.enum.chart import XL_MARKER_STYLE
    for i, ser in enumerate(chart.plots[0].series):
        col = _rgb(SERIES[i % 5])
        ser.format.line.color.rgb = col
        ser.format.line.width = Pt(2.25)
        ser.smooth = False
        ser.marker.style = XL_MARKER_STYLE.CIRCLE
        ser.marker.size = 6
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = col
        ser.marker.format.line.color.rgb = _rgb("#FFFFFF")
    chart.value_axis.minimum_scale = 0


# ----------------------------------------------------------------- slides

def _cards(slide, cards, top) -> None:
    n = len(cards)
    gap = Inches(0.18)
    w = (W - 2 * M - gap * (n - 1)) / n
    for i, (lbl, val, sub) in enumerate(cards):
        x = M + i * (w + gap)
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, top, w, Inches(1.35))
        box.adjustments[0] = 0.08
        box.fill.solid()
        box.fill.fore_color.rgb = _rgb("#FFFFFF")
        box.line.color.rgb = _rgb(GRID)
        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x + Inches(0.12), top, w - Inches(0.24), Inches(0.05))
        accent.fill.solid()
        accent.fill.fore_color.rgb = _rgb(TEAL)
        accent.line.fill.background()
        _text(slide, x + Inches(0.15), top + Inches(0.12), w - Inches(0.3), Inches(0.3), lbl, 10, False, MUTED)
        _text(slide, x + Inches(0.15), top + Inches(0.4), w - Inches(0.3), Inches(0.45), val, 20, True, NAVY)
        _text(slide, x + Inches(0.15), top + Inches(0.9), w - Inches(0.3), Inches(0.4), sub, 9, False, MUTED)


def _title_slide(prs, rep: Report) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = _rgb(NAVY)
    bg.line.fill.background()
    acc = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, M, Inches(2.55), Inches(1.2), Inches(0.07))
    acc.fill.solid()
    acc.fill.fore_color.rgb = _rgb(TEAL)
    acc.line.fill.background()
    _text(s, M, Inches(2.75), W - 2 * M, Inches(0.9), rep.title, 40, True, "#FFFFFF")
    _text(s, M, Inches(3.65), W - 2 * M, Inches(0.6), f"{rep.subtitle}  ({rep.grain.lower()})", 22, False,
          "#CBD5E1")
    lines = [x for x in (rep.company,
                         f"Filters: {rep.filters_text}",
                         f"{rep.unit_note} Data run {rep.run_at:%d-%b-%Y %H:%M} · generated "
                         f"{rep.generated_at:%d-%b-%Y %H:%M}") if x]
    _text(s, M, Inches(4.5), W - 2 * M, Inches(1.2), lines, 13, False, "#CBD5E1")
    _text(s, M, H - Inches(0.8), W - 2 * M, Inches(0.4),
          "Confidential · generated offline · " + ("contains employee detail" if rep.detail else "aggregates only"),
          11, False, "#94A3B8")


def _key_df(rep: Report) -> pd.DataFrame:
    return pd.DataFrame([{"Measure": r["Measure"], "Basis": r["Basis"],
                          f"A · {rep.label_a}": rep.value(r["A"], r["kind"]),
                          f"B · {rep.label_b}": rep.value(r["B"], r["kind"]),
                          "Change": rep.value(r["Change"], r["kind"], signed=True),
                          "Change %": rep.percent(r["Change %"])} for _, r in rep.key_rows.iterrows()])


def _rs(v, signed=False) -> str:
    if v is None or pd.isna(v):
        return ""
    s = inr(abs(v) if signed else v)
    return (("+" if v > 0 else "-" if v < 0 else "") + s) if signed else s


def build_pptx(rep: Report) -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    prs.core_properties.title = f"{rep.title} - {rep.subtitle}"
    prs.core_properties.author = "Payroll Consolidation & Analytics Studio"
    prs.core_properties.comments = "Generated offline"
    _title_slide(prs, rep)
    body_w = W - 2 * M

    # summary
    s = _slide(prs, rep, "Summary", f"{rep.subtitle} · {rep.unit_note}")
    _cards(s, rep.cards, Inches(1.35))
    if rep.insights:
        _text(s, M, Inches(2.95), body_w, Inches(0.4), "What changed", 15, True, NAVY)
        tb = _text(s, M, Inches(3.4), body_w, Inches(3.4), ["• " + x for x in rep.insights[:8]], 13, False, INK)
        for p in tb.text_frame.paragraphs:
            p.space_after = Pt(5)

    # key measures
    s = _slide(prs, rep, f"Key measures: {rep.subtitle}",
               rep.unit_note + " Amounts are period totals; headcount and rates are monthly averages.")
    kd = _key_df(rep)
    _table(s, kd, M, Inches(1.35), body_w, right=list(kd.columns[2:]), widths=[.27, .14, .17, .17, .14, .11],
           size=12, row_h=Inches(0.42))
    if rep.per_head is not None and len(rep.per_head):
        ph = pd.DataFrame({"Per head per month (Rs)": rep.per_head["Measure"],
                           rep.label_a: rep.per_head["A"].map(_rs), rep.label_b: rep.per_head["B"].map(_rs),
                           "Change": rep.per_head["Change"].map(lambda v: _rs(v, True)),
                           "Change %": rep.per_head["Change %"].map(rep.percent)})
        y = Inches(1.35) + Inches(0.42) * (len(kd) + 1) + Inches(0.35)
        _table(s, ph, M, y, body_w, right=list(ph.columns[1:]), widths=[.41, .17, .17, .14, .11], size=11,
               row_h=Inches(0.36))
        for n in rep.comparison.notes:
            _text(s, M, H - Inches(0.95), body_w, Inches(0.4), n, 10, False, MUTED)

    # bridge
    br = rep.bridge
    if br is not None:
        s = _slide(prs, rep, f"Variance bridge: {br.measure_label}, {rep.bridge_title}",
                   ("Closes with zero residual. " if br.closes else "Does NOT close - check the data. ")
                   + rep.unit_note + (" " + rep.bridge_note if rep.bridge_note else ""))
        _waterfall(s, rep, M, Inches(1.3), Inches(8.1), Inches(5.55))
        t = pd.DataFrame({"Step": [x.label for x in br.steps],
                          "Amount": [rep.amount(x.amount, signed=True) for x in br.steps],
                          "People": ["" if x.people is None else f"{x.people:,}" for x in br.steps]})
        t = pd.concat([pd.DataFrame([{"Step": f"Start, {rep.bridge_title.split(' to ')[0]}",
                                      "Amount": rep.amount(br.start), "People": ""}]), t,
                       pd.DataFrame([{"Step": f"End, {rep.bridge_title.split(' to ')[-1]}",
                                      "Amount": rep.amount(br.end), "People": ""},
                                     {"Step": "Residual", "Amount": f"{br.residual:,.2f}", "People": ""}])],
                      ignore_index=True)
        _table(s, t, M + Inches(8.35), Inches(1.45), body_w - Inches(8.35), right=["Amount", "People"],
               widths=[.55, .28, .17], size=10, row_h=Inches(0.36), bold_last=True)

    # by dimension
    if len(rep.by_dim):
        d = rep.by_dim
        s = _slide(prs, rep, f"Where the change came from: {rep.dim_measure_label} by {rep.dim_label}",
                   f"{rep.subtitle} · {rep.unit_note} Largest changes first; the rest fold into Others.")
        _change_bars(s, d["Value"].astype(str), d["Change"].to_numpy(), rep.unit, M, Inches(1.3), Inches(7.4),
                     Inches(5.55))
        t = pd.DataFrame({rep.dim_label: d["Value"].astype(str), rep.label_a: d["A"].map(rep.amount),
                          rep.label_b: d["B"].map(rep.amount),
                          "Change": d["Change"].map(lambda v: rep.amount(v, signed=True))})
        _table(s, t, M + Inches(7.6), Inches(1.4), body_w - Inches(7.6), right=list(t.columns[1:]),
               widths=[.4, .2, .2, .2], size=9, row_h=Inches(0.36))

    # components
    for grp in ("Earnings", "Deductions"):
        sub = rep.components[rep.components["Group"] == grp] if len(rep.components) else pd.DataFrame()
        if sub.empty:
            continue
        names = [f"{c} *" if ot else c for c, ot in zip(sub["Component"], sub["One-time"])]
        s = _slide(prs, rep, f"{grp}: {rep.subtitle}",
                   rep.unit_note + " * one-time / variable. 'not in file' = absent from that period's files.")
        _paired(s, names, sub["A"], sub["B"], rep.label_a, rep.label_b, rep.unit, M, Inches(1.3), Inches(7.4),
                Inches(5.55))
        t = pd.DataFrame({"Component": names, rep.label_a: sub["A"].map(rep.amount),
                          rep.label_b: sub["B"].map(rep.amount),
                          "Change": sub["Change"].map(lambda v: rep.amount(v, signed=True))})
        _table(s, t, M + Inches(7.6), Inches(1.4), body_w - Inches(7.6), right=list(t.columns[1:]),
               widths=[.4, .2, .2, .2], size=9 if len(t) < 13 else 8,
               row_h=Inches(0.36) if len(t) < 13 else Inches(0.28))

    # trend
    if len(rep.trend):
        s = _slide(prs, rep, "Trend by month", rep.unit_note + " Gaps = column not in that month's file.")
        periods = list(rep.trend.index)
        series = {m: rep.trend[m].to_numpy() for m in rep.trend_money[:5]}
        if series:
            _lines(s, periods, series, rep.unit, M, Inches(1.3), body_w, Inches(3.35), unit_title(rep.unit))
        _lines(s, periods, {"Headcount": rep.trend["Headcount"].to_numpy()}, None, M, Inches(4.75), body_w,
               Inches(2.15), "Headcount")

    # quality and notes
    q = rep.quality
    s = _slide(prs, rep, "Data quality and notes")
    qt = pd.DataFrame([
        ("Rows consolidated", f"{int(q['rows']):,}"),
        ("Errors / warnings / info", f"{int(q['errors']):,} / {int(q['warnings']):,} / {int(q['info']):,}"),
        ("Rows without errors", f"{q['clean_share'] * 100:.1f}%" if pd.notna(q["clean_share"]) else ""),
        ("Fields in every month", f"{int(q['fields_every_month']):,} of {int(q['fields']):,}"),
        ("Reconciliation vs source", "OK" if q["recon_ok"] else "Differences - see workbook"),
    ], columns=["Check", "Result"])
    _table(s, qt, M, Inches(1.35), Inches(5.6), widths=[.62, .38], size=11, row_h=Inches(0.4))
    notes = rep.notes + ["Bank account numbers are never included."]
    tb = _text(s, M + Inches(6.1), Inches(1.35), body_w - Inches(6.1), Inches(5.4), ["• " + n for n in notes],
               12, False, INK)
    for p in tb.text_frame.paragraphs:
        p.space_after = Pt(6)

    # employee detail (only when switched on)
    for name, t in rep.detail_tables.items():
        t = t.copy()
        for c in t.columns:
            if pd.api.types.is_float_dtype(t[c]):
                t[c] = t[c].map(lambda v, c=c: _rs(v, signed=(c == "Change")))
        t = t.fillna("").astype(str)
        for start in range(0, max(len(t), 1), DETAIL_ROWS):
            chunk = t.iloc[start:start + DETAIL_ROWS]
            s = _slide(prs, rep, f"Employee detail: {name}",
                       f"{len(t):,} row(s), amounts in Rs · rows {start + 1}-{start + len(chunk)}")
            nums = [c for c in chunk.columns if c not in ("ID", "Status") and chunk[c].str.match(r"^[+-]?[\d,]+$").all()]
            _table(s, chunk, M, Inches(1.3), body_w, right=nums, size=9, row_h=Inches(0.27))
            if len(chunk) == 0:
                break

    buf = io.BytesIO()
    prs.save(buf)
    data = buf.getvalue()
    log.info("PowerPoint report built: %d slides, %d bytes", len(prs.slides), len(data))
    return data
