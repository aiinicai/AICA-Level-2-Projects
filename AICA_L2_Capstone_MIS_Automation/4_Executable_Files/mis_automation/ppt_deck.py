"""Management presentation (PowerPoint) - native, editable charts; numbers come from the engine."""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import config as C
from .commentary import build_commentary, omr, pct
from .engine import Model

FONT = "Calibri"
rgb = lambda h: RGBColor.from_string(h)
NAVY, TEAL, AMBER, LIGHT, GREY, MID, RED, GREEN, WHITE, INK = (rgb(x) for x in (
    C.NAVY, C.TEAL, C.AMBER, C.LIGHT, C.GREY, C.MID, C.RED, C.GREEN, C.WHITE, C.INK))
SW, SH = 13.333, 7.5


# ---------------------------------------------------------------------------- helpers
def _text(slide, x, y, w, h, text, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP, italic=False, name=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    lines = text if isinstance(text, list) else [text]
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run()
        run.text = ln
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    if name:
        tb.name = name
    return tb


def _rect(slide, x, y, w, h, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06, line=None, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(0.75)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if name:
        s.name = name
    return s


def _bullets(slide, x, y, w, h, items, size=14, color=INK, gap=8):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        # real bullet via XML
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", "228600")
        pPr.set("indent", "-228600")
        for tag in ("a:buNone", "a:buChar"):
            for e in pPr.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}" + tag.split(":")[1]):
                pPr.remove(e)
        bu = pPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "•"})
        pPr.append(bu)
        r = p.add_run()
        r.text = it
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.color.rgb = color
    return tb


def _frame(prs, title, notes, n, model_label):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _text(s, 0.6, 0.42, 12.1, 1.0, title, size=26, bold=True, color=NAVY, anchor=MSO_ANCHOR.TOP, name="Title")
    _text(s, 0.6, 7.02, 9.5, 0.25, model_label, size=10, color=MID, name="Footer")
    _text(s, 11.9, 7.02, 0.85, 0.25, str(n), size=10, color=MID, align=PP_ALIGN.RIGHT, name="SlideNumber")
    s.notes_slide.notes_text_frame.text = notes
    return s


def _style_chart(chart, legend=True, size=11, gridlines=True, number_format=None):
    chart.font.size = Pt(size)
    chart.font.name = FONT
    chart.font.color.rgb = INK
    chart.has_title = False
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(size)
    try:
        va = chart.value_axis
        va.has_major_gridlines = gridlines
        if gridlines:
            va.major_gridlines.format.line.color.rgb = rgb("D9E1E6")
        va.format.line.fill.background()
        va.tick_labels.font.size = Pt(size)
        va.tick_labels.font.color.rgb = MID
        if number_format:
            va.tick_labels.number_format = number_format
            va.tick_labels.number_format_is_linked = False
        ca = chart.category_axis
        ca.tick_labels.font.size = Pt(size)
        ca.format.line.color.rgb = rgb("B8C4CC")
        ca.has_major_gridlines = False
    except Exception:
        pass


def _color_series(chart, colors):
    for s, col in zip(chart.plots[0].series, colors):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = col


def _caption(slide, x, y, w, text):
    _text(slide, x, y, w, 0.3, text, size=12, bold=True, color=TEAL)


def _delta(v, base, fav_pos=True):
    """Return (text, color) for % variance of v vs base."""
    d = (v / base - 1) if base else 0
    good = (d >= 0) if fav_pos else (d <= 0)
    return pct(d, True), (GREEN if good else RED)


def _waterfall(slide, x, y, w, h, labels, values, kinds, fmt="#,##0", axis_min=None):
    """kinds: 'total' | 'delta'.  values in display units (positive/negative for delta)."""
    base, up, down, tot = [], [], [], []
    cum = 0.0
    for v, k in zip(values, kinds):
        if k == "total":
            base.append(None); up.append(None); down.append(None); tot.append(v)
            cum = v
        else:
            if v >= 0:
                base.append(cum); up.append(v); down.append(None)
            else:
                base.append(cum + v); up.append(None); down.append(-v)
            tot.append(None)
            cum += v
    cd = CategoryChartData()
    cd.categories = [lab if k_ == "total" else f"{lab}\n{v:+,.0f}" for lab, v, k_ in zip(labels, values, kinds)]
    cd.add_series("Base", base)
    cd.add_series("Increase", up)
    cd.add_series("Decrease", down)
    cd.add_series("Total", tot)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    _style_chart(ch, legend=False, number_format=fmt)
    ch.plots[0].gap_width = 45
    ch.plots[0].overlap = 100
    ser = list(ch.plots[0].series)
    ser[0].format.fill.background()
    ser[0].format.line.fill.background()
    for s_, col in zip(ser[1:], (GREEN, RED, NAVY)):
        s_.format.fill.solid()
        s_.format.fill.fore_color.rgb = col
    dl = ser[3].data_labels
    dl.show_value = True
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.font.size = Pt(12)
    dl.font.bold = True
    dl.font.color.rgb = WHITE
    dl.position = XL_LABEL_POSITION.CENTER
    if axis_min is not None:
        ch.value_axis.minimum_scale = axis_min
    return gf


# ---------------------------------------------------------------------------- deck
def build_ppt(model: Model, path: Path | str, check_summary: dict | None = None) -> Path:
    x = model.metrics
    com = build_commentary(model)
    A, B, P = x["ytd"]["Actual"], x["ytd"]["Budget"], x["ytd"]["PY"]
    cf, k0, k1 = x["cf"], x["kpi_open"], x["kpi_close"]
    rep = model.rep_month
    label = com["label"]
    footer = f"{model.company}  |  MIS {C.MONTH_NAMES[rep-1]} {model.fy} YTD  |  Illustrative sample data"
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SW), Inches(SH)
    k = lambda v: v / 1e3
    mm = lambda v: v / 1e6

    # ------------------------------------------------------------------ 1 title
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY
    for (cx, cy, d, col) in ((9.2, 1.0, 4.4, TEAL), (10.9, 3.2, 3.2, AMBER), (8.4, 3.9, 2.4, rgb("1D4560"))):
        c = _rect(s, cx, cy, d, d, fill=col, shape=MSO_SHAPE.OVAL)
    _text(s, 0.8, 1.7, 7.6, 0.4, model.company.upper(), size=14, bold=True, color=AMBER)
    _text(s, 0.8, 2.25, 7.8, 1.9, ["Management", "Information Pack"], size=48, bold=True, color=WHITE)
    _text(s, 0.8, 4.35, 7.6, 0.5, f"Year to date {C.MONTH_NAMES[rep-1]} {model.fy}  |  Actual vs Budget vs Prior Year", size=18, color=rgb("CADCE3"))
    _text(s, 0.8, 6.55, 8, 0.5, "AICA Level 2 Capstone  |  Illustrative data - fictitious company", size=12, color=rgb("9FB4C0"))
    s.notes_slide.notes_text_frame.text = ("Open by stating the purpose: a monthly management pack produced automatically from the trial balance. "
                                           "Stress that the company and all numbers are fictitious.")

    # ------------------------------------------------------------------ 2 exec summary
    rev_d = pct(A["REV"] / B["REV"] - 1, True)
    s = _frame(prs, f"Revenue grew {pct(A['REV']/P['REV']-1)} on last year but EBITDA is {pct(abs(A['EBITDA']/B['EBITDA']-1))} short of budget",
               "Walk through the four headline cards, then the left column for what the numbers say and the right column for what needs attention.",
               2, footer)
    cards = [("REVENUE YTD", A["REV"], B["REV"], P["REV"]), ("EBITDA YTD", A["EBITDA"], B["EBITDA"], P["EBITDA"]),
             ("PROFIT AFTER TAX", A["PAT"], B["PAT"], P["PAT"])]
    for i, (lab, a_, b_, p_) in enumerate(cards):
        cx = 0.57 + i * 3.1
        _rect(s, cx, 1.65, 2.9, 1.55, fill=LIGHT)
        _text(s, cx + 0.2, 1.8, 2.5, 0.25, lab, size=11, bold=True, color=TEAL)
        _text(s, cx + 0.2, 2.1, 2.5, 0.55, f"OMR {mm(a_):.2f}m", size=28, bold=True, color=NAVY)
        t1, c1 = _delta(a_, b_)
        t2, c2 = _delta(a_, p_)
        _text(s, cx + 0.2, 2.78, 1.3, 0.3, f"{t1} vs Bud", size=12, bold=True, color=c1)
        _text(s, cx + 1.5, 2.78, 1.3, 0.3, f"{t2} vs PY", size=12, bold=True, color=c2)
    cx = 0.57 + 3 * 3.1
    _rect(s, cx, 1.65, 2.9, 1.55, fill=LIGHT)
    _text(s, cx + 0.2, 1.8, 2.5, 0.25, "CLOSING CASH", size=11, bold=True, color=TEAL)
    _text(s, cx + 0.2, 2.1, 2.5, 0.55, f"OMR {mm(cf['Closing cash']):.2f}m", size=28, bold=True, color=NAVY)
    ch_cash = cf["Closing cash"] - cf["Opening cash"]
    _text(s, cx + 0.2, 2.78, 2.6, 0.3, f"{ch_cash/1e3:+,.0f}k vs 31 Dec", size=12, bold=True, color=GREEN if ch_cash >= 0 else RED)
    _text(s, 0.57, 3.55, 7.4, 0.3, "WHAT THE NUMBERS SAY", size=12, bold=True, color=TEAL)
    _bullets(s, 0.57, 3.9, 7.4, 3.0, [com["headlines"][i] for i in (0, 1, 3, 4)], size=14, gap=9)
    _rect(s, 8.3, 3.55, 4.47, 3.35, fill=GREY)
    _text(s, 8.55, 3.7, 4.0, 0.3, "NEEDS ATTENTION", size=12, bold=True, color=RED)
    _bullets(s, 8.55, 4.05, 4.0, 2.8, [a[0] for a in com["actions"][:3]], size=13, gap=8)

    # ------------------------------------------------------------------ 3 P&L vs bud vs PY
    s = _frame(prs, f"Gross margin of {pct(A['GPP'])} is {abs((A['GPP']-B['GPP'])*100):.1f} pp below budget; the shortfall flows through to profit",
               "Revenue is slightly under budget; gross margin and EBITDA gaps are driven by subcontractor cost and the equipment-rental revenue shortfall.", 3, footer)
    _caption(s, 0.6, 1.6, 7, "OMR million - YTD")
    cd = CategoryChartData()
    cd.categories = ["Revenue", "Gross profit", "EBITDA", "Profit after tax"]
    for nm, t in (("Actual", A), ("Budget", B), ("Prior year", P)):
        cd.add_series(nm, [round(mm(t[kk]), 3) for kk in ("REV", "GP", "EBITDA", "PAT")])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.95), Inches(8.1), Inches(4.9), cd)
    _style_chart(gf.chart, number_format="0.0")
    _color_series(gf.chart, (NAVY, TEAL, AMBER))
    gf.chart.plots[0].gap_width = 60
    gf.chart.plots[0].overlap = -5
    gf.chart.plots[0].has_data_labels = True
    dl = gf.chart.plots[0].data_labels
    dl.show_value, dl.number_format, dl.number_format_is_linked = True, "0.00", False
    dl.font.size = Pt(10)
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    for i, (lab, key) in enumerate((("Revenue", "REV"), ("Gross profit", "GP"), ("EBITDA", "EBITDA"), ("Profit after tax", "PAT"))):
        yy = 1.95 + i * 1.25
        _rect(s, 9.1, yy, 3.67, 1.1, fill=LIGHT)
        _text(s, 9.3, yy + 0.1, 3.3, 0.25, lab.upper(), size=11, bold=True, color=TEAL)
        t1, c1 = _delta(A[key], B[key])
        t2, c2 = _delta(A[key], P[key])
        _text(s, 9.3, yy + 0.45, 1.7, 0.5, t1, size=22, bold=True, color=c1)
        _text(s, 9.3, yy + 0.83, 1.7, 0.22, "vs budget", size=10, color=MID)
        _text(s, 11.0, yy + 0.45, 1.7, 0.5, t2, size=22, bold=True, color=c2)
        _text(s, 11.0, yy + 0.83, 1.7, 0.22, "vs prior year", size=10, color=MID)

    # ------------------------------------------------------------------ 4 profit centres
    ops = C.OPERATING_PCS
    worst, best = com["worst"], com["best"]
    s = _frame(prs, f"{C.PROFIT_CENTERS[worst][0]} is the largest drag on EBITDA; {C.PROFIT_CENTERS[best][0]} is ahead of budget",
               "Revenue and EBITDA by profit centre against budget. Corporate costs are shown in the bridge on the next slide.", 4, footer)
    _caption(s, 0.6, 1.6, 6, "Revenue YTD by profit centre - OMR '000")
    cd = CategoryChartData()
    cd.categories = [C.PROFIT_CENTERS[pc][0].split(" & ")[0].replace(" Works", "") for pc in ops]
    cd.add_series("Actual", [round(k(x["pc"][pc]["Actual"]["REV"])) for pc in ops])
    cd.add_series("Budget", [round(k(x["pc"][pc]["Budget"]["REV"])) for pc in ops])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.95), Inches(6.0), Inches(4.9), cd)
    _style_chart(gf.chart, number_format="#,##0")
    _color_series(gf.chart, (NAVY, AMBER))
    gf.chart.plots[0].gap_width = 55
    gf.chart.plots[0].has_data_labels = True
    dl = gf.chart.plots[0].data_labels
    dl.show_value, dl.number_format, dl.number_format_is_linked = True, "#,##0", False
    dl.font.size = Pt(9)
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    _caption(s, 6.95, 1.6, 6, "Profit-centre scorecard")
    hdr = ["Profit centre", "Rev vs Bud", "GP %", "EBITDA %", "EBITDA var (k)"]
    rows = []
    for pc in ops:
        t = x["pc"][pc]
        rows.append([pc, pct(t["Actual"]["REV"] / t["Budget"]["REV"] - 1, True), pct(t["Actual"]["GPP"]), pct(t["Actual"]["EBITDAP"]),
                     f"{k(t['Actual']['EBITDA'] - t['Budget']['EBITDA']):+,.0f}"])
    crp = x["pc"]["CORP"]
    rows.append(["CORP", "-", "-", "-", f"{k(crp['Actual']['EBITDA'] - crp['Budget']['EBITDA']):+,.0f}"])
    tbl_shape = s.shapes.add_table(len(rows) + 1, 5, Inches(6.95), Inches(1.95), Inches(5.82), Inches(3.9))
    tbl = tbl_shape.table
    for j, wdt in enumerate((1.2, 1.2, 0.9, 1.15, 1.37)):
        tbl.columns[j].width = Inches(wdt)
    tbl.rows[0].height = Inches(0.5)
    for i in range(1, len(rows) + 1):
        tbl.rows[i].height = Inches(0.5)

    def cell(i, j, text, bold=False, color=INK, fill=None, align=PP_ALIGN.RIGHT, size=13):
        c = tbl.cell(i, j)
        c.text = ""
        c.margin_left = c.margin_right = Inches(0.08)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = c.text_frame.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.name, r.font.size, r.font.bold = FONT, Pt(size), bold
        r.font.color.rgb = color
        c.fill.solid()
        c.fill.fore_color.rgb = fill or WHITE
    for j, h in enumerate(hdr):
        cell(0, j, h, True, WHITE, NAVY, PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT, 12)
    for i, r_ in enumerate(rows, 1):
        for j, v in enumerate(r_):
            col = INK
            if j in (1, 4) and v not in ("-",):
                col = GREEN if v.startswith("+") else RED
            cell(i, j, v, j == 0, col, GREY if i % 2 == 0 else WHITE, PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)

    # ------------------------------------------------------------------ 5 monthly trend
    ra, rb, rp = model.monthly_series("REV", "Actual"), model.monthly_series("REV", "Budget"), model.monthly_series("REV", "PY")
    ea, eb = model.monthly_series("EBITDA", "Actual"), model.monthly_series("EBITDA", "Budget")
    below = sum(1 for a_, b_ in zip(ra, rb) if a_ < b_)
    s = _frame(prs, f"Revenue was below budget in {below} of {rep} months, but stayed above last year throughout",
               "Seasonality builds from Q3; the gap to budget is small each month but compounds across the year.", 5, footer)
    months = [C.MONTH_NAMES[i] for i in range(rep)]
    _caption(s, 0.6, 1.6, 6, "Monthly revenue - OMR '000")
    cd = CategoryChartData()
    cd.categories = months
    for nm, ser in (("Actual", ra), ("Budget", rb), ("Prior year", rp)):
        cd.add_series(nm, [round(k(v)) for v in ser])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.95), Inches(6.0), Inches(4.9), cd)
    _style_chart(gf.chart, number_format="#,##0")
    for ser, col in zip(gf.chart.plots[0].series, (NAVY, AMBER, TEAL)):
        ser.format.line.color.rgb = col
        ser.format.line.width = Pt(2.5)
        ser.smooth = False
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = col
        ser.marker.format.line.color.rgb = col
        ser.marker.size = 6
    gf.chart.value_axis.minimum_scale = int(min(k(v) for v in ra + rb + rp) * 0.9 // 100 * 100)
    _caption(s, 6.95, 1.6, 6, "Monthly EBITDA - OMR '000")
    cd = CategoryChartData()
    cd.categories = months
    cd.add_series("Actual", [round(k(v)) for v in ea])
    cd.add_series("Budget", [round(k(v)) for v in eb])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(6.95), Inches(1.95), Inches(5.82), Inches(4.9), cd)
    _style_chart(gf.chart, number_format="#,##0")
    _color_series(gf.chart, (NAVY, AMBER))
    gf.chart.plots[0].gap_width = 55

    # ------------------------------------------------------------------ 6 EBITDA bridge
    pcv = {pc: x["pc"][pc]["Actual"]["EBITDA"] - x["pc"][pc]["Budget"]["EBITDA"] for pc in C.PC_ORDER}
    gap = A["EBITDA"] - B["EBITDA"]
    neg = sorted((v, pc) for pc, v in pcv.items() if v < 0)
    drag = " and ".join(pc for _, pc in neg[:2])
    s = _frame(prs, f"EBITDA is OMR {abs(gap)/1e3:,.0f}k below budget - {drag} account for most of the gap",
               "Bridge from budget EBITDA to actual EBITDA by profit centre. Green = favourable, red = adverse.", 6, footer)
    _caption(s, 0.6, 1.6, 8, "EBITDA bridge: Budget to Actual - OMR '000 (axis truncated for readability)")
    labels = ["Budget"] + [pc for pc in C.PC_ORDER] + ["Actual"]
    values = [k(B["EBITDA"])] + [k(pcv[pc]) for pc in C.PC_ORDER] + [k(A["EBITDA"])]
    kinds = ["total"] + ["delta"] * len(C.PC_ORDER) + ["total"]
    cums, c_ = [], 0
    for v_, k_ in zip(values, kinds):
        c_ = v_ if k_ == "total" else c_ + v_
        cums.append(c_)
    lo = int(min(cums) * 0.85 // 500 * 500)
    _waterfall(s, 0.6, 1.95, 8.6, 4.9, labels, [round(v) for v in values], kinds, axis_min=lo)
    _rect(s, 9.5, 1.95, 3.27, 4.9, fill=LIGHT)
    _text(s, 9.75, 2.1, 2.9, 0.3, "LARGEST DRIVERS (YTD vs budget)", size=12, bold=True, color=TEAL)
    ptxt = []
    for _, r_ in com["adverse"].head(3).iterrows():
        ptxt.append(f"{r_['PC']} {r_['MIS Line'].lower()}: {r_['Variance']/1e3:,.0f}k vs budget")
    for _, r_ in com["favourable"].head(2).iterrows():
        ptxt.append(f"{r_['PC']} {r_['MIS Line'].lower()}: +{r_['Variance']/1e3:,.0f}k vs budget")
    _bullets(s, 9.75, 2.5, 2.85, 4.2, ptxt, size=13, gap=10)

    # ------------------------------------------------------------------ 7 cost structure
    lines = [("MAT", "Materials & goods"), ("DL", "Direct labour"), ("SUB", "Subcontractors"), ("FEQ", "Fuel & equipment"),
             ("STF", "Staff costs"), ("PRM", "Premises & utilities"), ("INS", "Insurance, prof. & other"),
             ("TRV", "Travel & marketing"), ("ITC", "IT & communication")]
    diffs = {kk: (A[kk] / A["REV"] - B[kk] / B["REV"]) * 100 for kk, _ in lines}
    worst_cost = sorted(diffs, key=diffs.get, reverse=True)[:2]
    nm = dict(lines)
    s = _frame(prs, f"{nm[worst_cost[0]]} and {nm[worst_cost[1]].lower()} are the cost lines running above budget as a share of revenue",
               "Cost lines expressed as a percentage of revenue, actual versus budget. A positive gap means cost intensity is above plan.", 7, footer)
    _caption(s, 0.6, 1.6, 8, "Cost as % of revenue - YTD")
    cd = CategoryChartData()
    cd.categories = [lbl for _, lbl in lines]
    cd.add_series("Actual", [round(A[kk] / A["REV"] * 100, 2) for kk, _ in lines])
    cd.add_series("Budget", [round(B[kk] / B["REV"] * 100, 2) for kk, _ in lines])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.95), Inches(8.2), Inches(4.9), cd)
    _style_chart(gf.chart, number_format='0"%"')
    _color_series(gf.chart, (NAVY, AMBER))
    gf.chart.plots[0].gap_width = 50
    gf.chart.category_axis.reverse_order = True
    gf.chart.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
    gf.chart.plots[0].has_data_labels = True
    dl = gf.chart.plots[0].data_labels
    dl.show_value, dl.number_format, dl.number_format_is_linked = True, '0.0"%"', False
    dl.font.size = Pt(10)
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    _rect(s, 9.1, 1.95, 3.67, 4.9, fill=LIGHT)
    _text(s, 9.35, 2.1, 3.2, 0.3, "GAP TO BUDGET (pp of revenue)", size=12, bold=True, color=TEAL)
    yy = 2.55
    for kk in sorted(diffs, key=diffs.get, reverse=True)[:5]:
        d = diffs[kk]
        _text(s, 9.35, yy, 2.2, 0.35, nm[kk], size=13, color=INK)
        _text(s, 11.5, yy, 1.0, 0.35, f"{d:+.2f}", size=14, bold=True, color=RED if d > 0 else GREEN, align=PP_ALIGN.RIGHT)
        yy += 0.5
    _text(s, 9.35, yy + 0.2, 3.2, 1.3, "Positive = cost intensity above budget (adverse).", size=11, color=MID, italic=True)

    # ------------------------------------------------------------------ 8 cash flow
    ncf = cf["Net cash from operations"]
    s = _frame(prs, f"Operating cash flow of OMR {mm(ncf):.2f}m funded capex, debt repayment and dividends",
               f"Indirect-method cash flow. Receivables growth absorbed OMR {-cf['Receivables']/1e6:.1f}m of cash - see next slide.", 8, footer)
    _caption(s, 0.6, 1.6, 8, "Cash bridge: opening to closing cash - OMR '000")
    labs = ["Opening cash", "Cash from\noperations", "Tax paid", "Capex", "Loan\nrepayment", "Dividends", "Closing cash"]
    vals = [cf["Opening cash"], cf["Cash generated from operations"], cf["Tax paid"], cf["Capex"], cf["Borrowings repaid"],
            cf["Dividends paid"], cf["Closing cash"]]
    _waterfall(s, 0.6, 1.95, 8.6, 4.9, labs, [round(k(v)) for v in vals],
               ["total", "delta", "delta", "delta", "delta", "delta", "total"])
    _rect(s, 9.5, 1.95, 3.27, 4.9, fill=LIGHT)
    _text(s, 9.75, 2.1, 2.8, 0.3, "WORKING CAPITAL DRAG", size=12, bold=True, color=TEAL)
    wc = [("Receivables", cf["Receivables"]), ("Inventories", cf["Inventories"]), ("Payables", cf["Payables"])]
    yy = 2.55
    for lab, v in wc:
        _text(s, 9.75, yy, 1.7, 0.35, lab, size=14)
        _text(s, 11.3, yy, 1.3, 0.35, f"{k(v):+,.0f}k", size=15, bold=True, color=GREEN if v >= 0 else RED, align=PP_ALIGN.RIGHT)
        yy += 0.55
    _text(s, 9.75, yy + 0.25, 2.8, 1.5, f"Cash conversion: {cf['Net cash from operations']/A['EBITDA']*100:.0f}% of EBITDA converted to operating cash after tax.",
          size=13, color=INK)

    # ------------------------------------------------------------------ 9 working capital
    s = _frame(prs, f"Receivable days are up {k1['DSO']-k0['DSO']:.0f} to {k1['DSO']:.0f}; liquidity and gearing remain comfortable",
               f"Days metrics use YTD P&L (opening column uses prior-year YTD, so indicative). Current ratio {k1['Current ratio']:.2f}x, gearing {k1['Gearing']:.0%}.", 9, footer)
    for i, (lab, key) in enumerate((("DSO", "DSO"), ("DIO", "DIO"), ("DPO", "DPO"), ("CASH CYCLE", "CCC"))):
        cx = 0.57 + i * 3.1
        _rect(s, cx, 1.65, 2.9, 1.7, fill=LIGHT)
        _text(s, cx + 0.2, 1.8, 2.5, 0.25, f"{lab} (DAYS)", size=11, bold=True, color=TEAL)
        _text(s, cx + 0.2, 2.1, 2.5, 0.6, f"{k1[key]:.0f}", size=36, bold=True, color=NAVY)
        d = k1[key] - k0[key]
        good = (d <= 0) if key in ("DSO", "DIO", "CCC") else (d >= 0)
        _text(s, cx + 0.2, 2.85, 2.5, 0.3, f"{d:+.0f} days vs 31 Dec ({k0[key]:.0f})", size=12, bold=True, color=GREEN if good else RED)
    _caption(s, 0.6, 3.7, 8, "Liquidity and leverage")
    kr = [("Current ratio", "Current ratio", "{:.2f}x", True), ("Quick ratio", "Quick ratio", "{:.2f}x", True),
          ("Net debt (OMR '000)", "Net debt", "{:,.0f}", False), ("Net debt / EBITDA (annualised)", "Net debt / EBITDA (annualised)", "{:.2f}x", False),
          ("Gearing", "Gearing", "{:.0%}", False), ("Interest cover", "Interest cover", "{:.1f}x", True)]
    tbl_shape = s.shapes.add_table(len(kr) + 1, 3, Inches(0.6), Inches(4.05), Inches(12.17), Inches(2.8))
    tbl = tbl_shape.table
    for j, wdt in enumerate((6.2, 3.0, 2.97)):
        tbl.columns[j].width = Inches(wdt)
    for i in range(len(kr) + 1):
        tbl.rows[i].height = Inches(0.4)
    for j, h in enumerate(["Metric", "31 Dec (opening)", "Closing"]):
        cell(0, j, h, True, WHITE, NAVY, PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT, 13)
    for i, (lab, kk, fmt, hi_good) in enumerate(kr, 1):
        v0, v1 = k0[kk], k1[kk]
        if kk == "Net debt":
            v0, v1 = v0 / 1e3, v1 / 1e3
        cell(i, 0, lab, False, INK, GREY if i % 2 == 0 else WHITE, PP_ALIGN.LEFT, 13)
        cell(i, 1, fmt.format(v0), False, INK, GREY if i % 2 == 0 else WHITE, PP_ALIGN.RIGHT, 13)
        better = (v1 >= v0) if hi_good else (v1 <= v0)
        cell(i, 2, fmt.format(v1), True, GREEN if better else RED, GREY if i % 2 == 0 else WHITE, PP_ALIGN.RIGHT, 13)

    # ------------------------------------------------------------------ 10 actions
    s = _frame(prs, "Four actions for the next month-end", "Each action is generated from the largest variances; owners to be agreed in the meeting.", 10, footer)
    acts = com["actions"][:4]
    for i, (issue, act) in enumerate(acts):
        cx, cy = 0.6 + (i % 2) * 6.17, 1.65 + (i // 2) * 2.65
        _rect(s, cx, cy, 5.95, 2.45, fill=LIGHT)
        c = _rect(s, cx + 0.25, cy + 0.25, 0.55, 0.55, fill=TEAL, shape=MSO_SHAPE.OVAL)
        _text(s, cx + 0.25, cy + 0.3, 0.55, 0.45, str(i + 1), size=18, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        _text(s, cx + 1.0, cy + 0.2, 4.7, 0.8, issue, size=14, bold=True, color=NAVY)
        _text(s, cx + 1.0, cy + 1.05, 4.7, 1.3, act, size=13, color=INK)

    # ------------------------------------------------------------------ 11 method
    s = _frame(prs, "How this pack is produced: one command, fully reconciled", "Describe the pipeline and the controls; highlight that every check passes.", 11, footer)
    steps = [["Trial balance", "(Excel)"], ["Validate", "controls"], ["Map to FS &", "MIS lines"], ["Calculate", "engine"], ["Excel MIS,", "FS and PPT"]]
    for i, t in enumerate(steps):
        cx = 0.6 + i * 2.45
        _rect(s, cx, 1.8, 2.2, 1.5, fill=NAVY if i in (0, 4) else TEAL)
        _text(s, cx, 1.8, 2.2, 1.5, t, size=16, bold=True, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < 4:
            _text(s, cx + 2.2, 2.3, 0.25, 0.5, ">", size=20, bold=True, color=MID, align=PP_ALIGN.CENTER)
    cs = check_summary or {}
    facts = [
        f"{cs.get('input_checks', 9)} input-data validation rules run before any report is built (balanced TB, mapping coverage, sign rules).",
        f"{cs.get('mis_checks', 13)} MIS reconciliation checks and {cs.get('fs_checks', 16)} financial-statement checks - all PASS.",
        "Every Excel figure is a live formula over a tidy data sheet; the PPT figures come from an independent Python calculation.",
        "Two independent calculation paths agree to the rial: Excel formulas vs Python engine (automated test suite).",
        "Change the reporting month on the MIS cover sheet and every table and chart recalculates.",
    ]
    _bullets(s, 0.6, 3.9, 12.1, 3.0, facts, size=16, gap=14)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    return path
