"""
deck_builder.py - builds the management presentation (.pptx) from the engine's numbers.

Charts are native PowerPoint charts, so management can click them and edit the data.
Every headline on a slide is a sentence written from the numbers (see commentary.py),
not a fixed label, so the deck says what the data says.
"""
from __future__ import annotations

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

import commentary as C
from engine import mon3

NAVY, INDIGO, TEAL, AMBER = "0F2A43", "4F46E5", "0EA5A4", "F59E0B"
GOOD, BAD, SLATE, LIGHT, MID = "16A34A", "DC2626", "64748B", "F3F6FB", "CBD5E1"
WHITE, INK = "FFFFFF", "1E293B"
FONT = "Calibri"
W, H = Inches(13.333), Inches(7.5)


def rgb(h):
    return RGBColor.from_string(h)


# ------------------------------------------------------------------- helpers
def _text(slide, x, y, w, h, text, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, font=FONT, wrap=True):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = anchor
    lines = text if isinstance(text, list) else [text]
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = ln
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, font
        r.font.color.rgb = rgb(color)
    return tb


def _rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def _card(slide, x, y, w, h, fill=WHITE):
    return _rect(slide, x, y, w, h, fill, line="E2E8F0", shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)


def _chip(slide, x, y, text, fill, color=WHITE, size=11, w=None):
    w = w or Inches(0.14 * len(text) + 0.35)
    s = _rect(slide, x, y, w, Inches(0.3), fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.size, r.font.bold, r.font.name = Pt(size), True, FONT
    r.font.color.rgb = rgb(color)
    return s


def _base(prs, title, sub, cfg, story_, page, notes=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = rgb(LIGHT)
    _rect(s, 0, 0, Inches(0.22), H, INDIGO)
    _text(s, Inches(0.6), Inches(0.38), Inches(12.2), Inches(0.8), title, size=24 if len(title) <= 92 else 20, bold=True, color=NAVY, anchor=MSO_ANCHOR.TOP)
    if sub:
        _text(s, Inches(0.6), Inches(1.18), Inches(12.2), Inches(0.4), sub, size=14, color=SLATE)
    _text(s, Inches(0.6), Inches(7.08), Inches(9), Inches(0.3),
          f"{cfg['company_name']}  |  {story_['period']}  |  figures in {cfg['display_unit']}" + (f"  |  Membership No. {cfg['membership_no']}" if cfg.get("membership_no") else ""), size=10, color=SLATE)
    _text(s, Inches(11.9), Inches(7.08), Inches(1.0), Inches(0.3), str(page), size=10, color=SLATE, align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def _style_chart(chart, legend=True, size=11, legend_pos=XL_LEGEND_POSITION.TOP):
    chart.font.size, chart.font.name = Pt(size), FONT
    chart.font.color.rgb = rgb(INK)
    chart.has_legend = legend
    if legend:
        chart.legend.position = legend_pos
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(size)
    chart.has_title = False


def _axis_style(chart, val_fmt="#,##0", grid=True, cat_lbl_low=False):
    va, ca = chart.value_axis, chart.category_axis
    va.has_major_gridlines = grid
    if grid:
        va.major_gridlines.format.line.color.rgb = rgb("E2E8F0")
    va.format.line.fill.background()
    va.tick_labels.number_format = val_fmt
    va.tick_labels.number_format_is_linked = False
    va.tick_labels.font.color.rgb = rgb(SLATE)
    ca.format.line.color.rgb = rgb(MID)
    ca.tick_labels.font.color.rgb = rgb(INK)
    ca.has_major_gridlines = False
    if cat_lbl_low:
        ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW


def _fill_series(series, color):
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = rgb(color)


def _fill_point(series, idx, color):
    pt = series.points[idx]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = rgb(color)


def _table(slide, x, y, w, h, headers, rows, col_w, size=11, align=None, fills=None, bold_rows=()):
    gs = slide.shapes.add_table(len(rows) + 1, len(headers), x, y, w, h)
    tbl = gs.table
    tblPr = gs._element.graphic.graphicData.tbl.tblPr
    for a in ("bandRow", "firstRow"):
        tblPr.set(a, "0")
    sid = tblPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId")
    if sid is not None:
        sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"       # no style, no grid
    total = sum(col_w)
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = int(w * cw / total)
    align = align or ["l"] + ["r"] * (len(headers) - 1)
    amap = {"l": PP_ALIGN.LEFT, "r": PP_ALIGN.RIGHT, "c": PP_ALIGN.CENTER}

    def setc(cell, text, bold=False, color=INK, fill=None, a="l", sz=size):
        cell.margin_left = cell.margin_right = Inches(0.08)
        cell.margin_top = cell.margin_bottom = Inches(0.025)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = amap[a]
        for r_ in list(p.runs):
            r_._r.getparent().remove(r_._r)
        r = p.add_run()
        r.text = str(text)
        r.font.size, r.font.bold, r.font.name = Pt(sz), bold, FONT
        r.font.color.rgb = rgb(color)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(fill or WHITE)

    for j, hd in enumerate(headers):
        setc(tbl.cell(0, j), hd, True, WHITE, NAVY, align[j], size - 1)
    rh = int(h / (len(rows) + 1))
    for i in range(len(rows) + 1):
        tbl.rows[i].height = rh
    for i, row in enumerate(rows, 1):
        base = "F8FAFC" if i % 2 == 0 else WHITE
        for j, val in enumerate(row):
            f, col = base, INK
            if fills and (i - 1, j) in fills:
                f, col = fills[(i - 1, j)]
            setc(tbl.cell(i, j), val, bold=(i - 1) in bold_rows, color=col, fill=f, a=align[j])
    return tbl


GOODF, BADF, WARNF = ("DCFCE7", "166534"), ("FEE2E2", "991B1B"), ("FEF3C7", "92400E")


def _tone(v, good_if_positive=True):
    if v is None:
        return None
    return GOODF if (v >= 0) == good_if_positive else BADF


# -------------------------------------------------------------------- slides
def build_deck(res, story_, path, presenter="", presenter_title="") -> str:
    cfg, h = res["config"], res["headline"]
    f = C.Fmt(cfg)
    oi, tns = h["oi"], h["tns"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    page = [0]

    def nxt():
        page[0] += 1
        return page[0]

    # ---------- 1 cover
    s = prs.slides.add_slide(prs.slide_layouts[6])
    nxt()
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(NAVY)
    _rect(s, 0, 0, Inches(0.35), H, AMBER)
    _rect(s, Inches(8.8), 0, Inches(4.533), H, "17385A")
    _rect(s, Inches(9.6), Inches(1.2), Inches(2.9), Inches(2.9), INDIGO, shape=MSO_SHAPE.OVAL)
    _rect(s, Inches(10.9), Inches(3.4), Inches(1.9), Inches(1.9), TEAL, shape=MSO_SHAPE.OVAL)
    _rect(s, Inches(9.3), Inches(4.6), Inches(1.2), Inches(1.2), AMBER, shape=MSO_SHAPE.OVAL)
    _text(s, Inches(1.0), Inches(2.0), Inches(7.6), Inches(1.6), cfg["report_title"], size=48, bold=True, color=WHITE)
    _text(s, Inches(1.0), Inches(3.75), Inches(7.6), Inches(0.5), cfg["company_name"], size=24, color="C7D2FE")
    _text(s, Inches(1.0), Inches(4.3), Inches(7.6), Inches(0.5), story_["period"], size=20, color="E2E8F0")
    presenter = presenter or cfg.get("presenter_name", "")
    ids = [x for x in (f"Membership No. {cfg['membership_no']}" if cfg.get("membership_no") else "", f"Batch {cfg['batch']}" if cfg.get("batch") else "") if x]
    if presenter:
        _text(s, Inches(1.0), Inches(5.6), Inches(7.6), Inches(0.9),
              [f"Presented by {presenter}"] + ([presenter_title] if presenter_title else []) + ([" | ".join(ids)] if ids else []), size=16, color="E2E8F0")
    _text(s, Inches(1.0), Inches(6.85), Inches(7.6), Inches(0.4), "Source: ERP sales extract", size=11, color="94A3B8")

    # ---------- 2 executive summary
    gap = oi["landing_vs_target"]
    t2 = (f"Orders are {'up' if (oi['growth'] or 0) >= 0 else 'down'} {abs(oi['growth'] or 0)*100:.1f}% on last year, "
          f"and the year {'finished' if h['months_left'] == 0 else 'is heading'} about {f.m(abs(gap))} {'short of' if gap < 0 else 'ahead of'} target" if oi["target"] else "Executive summary")
    s = _base(prs, t2, None, cfg, story_, nxt(),
              notes=story_["headline"] + "\n\n" + "\n".join(f"{b['title']}: {b['text']}" for b in story_["bullets"]))
    kp = [("Orders for the year" if h["months_left"] == 0 else "Orders, year to date", f"{oi['ytd']:,.1f}", f.p(oi["growth"]) + " vs last year", INDIGO, oi["growth"] or 0),
          ("Billing for the year" if h["months_left"] == 0 else "Billing, year to date", f"{tns['ytd']:,.1f}", f.p(tns["growth"]) + " vs last year", TEAL, tns["growth"] or 0),
          ("Order gap to target" if h["months_left"] == 0 else "Order gap at year end", f"{gap:+,.1f}",
           (f"actual {oi['ytd']:,.1f} against target {oi['target']:,.0f}" if h["months_left"] == 0 else f"expected {oi['landing']:,.0f} against target {oi['target']:,.0f}"), AMBER, gap),
          ("Billing gap to target" if h["months_left"] == 0 else "Billing gap at year end", f"{tns['landing_vs_target']:+,.1f}",
           (f"actual {tns['ytd']:,.1f} against target {tns['target']:,.0f}" if h["months_left"] == 0 else f"expected {tns['landing']:,.0f} against target {tns['target']:,.0f}"), "A855F7", tns["landing_vs_target"])]
    for i, (lab, val, sub, col, sign) in enumerate(kp):
        x = Inches(0.6 + i * 3.1)
        _card(s, x, Inches(1.45), Inches(2.9), Inches(1.75))
        _rect(s, x + Inches(0.01), Inches(1.45), Inches(2.88), Inches(0.09), col)
        _text(s, x + Inches(0.15), Inches(1.6), Inches(2.6), Inches(0.3), lab.upper(), size=11, bold=True, color=SLATE)
        _text(s, x + Inches(0.15), Inches(1.88), Inches(2.6), Inches(0.7), val, size=36, bold=True,
              color=(GOOD if sign >= 0 else BAD) if i >= 2 else NAVY)
        _text(s, x + Inches(0.15), Inches(2.62), Inches(2.6), Inches(0.4), sub, size=12, bold=True,
              color=SLATE if i >= 2 else (GOOD if sign >= 0 else BAD))
    _text(s, Inches(0.6), Inches(3.4), Inches(6), Inches(0.35), "THE SHORT VERSION", size=12, bold=True, color=INDIGO)
    want = ("Scorecard", "Strongest category", "Weakest category", "Regions")
    top = [b for t in want for b in story_["bullets"] if b["title"] == t] or story_["bullets"][:4]
    y = Inches(3.8)
    for b in top:
        tone = {"good": GOOD, "bad": BAD, "warn": AMBER}.get(b["tone"], INDIGO)
        _rect(s, Inches(0.6), y + Inches(0.07), Inches(0.12), Inches(0.5), tone)
        _text(s, Inches(0.85), y, Inches(11.8), Inches(0.78), [b["title"].upper(), b["text"]], size=14, color=INK)
        tb = s.shapes[-1].text_frame
        tb.paragraphs[0].runs[0].font.size = Pt(10)
        tb.paragraphs[0].runs[0].font.bold = True
        tb.paragraphs[0].runs[0].font.color.rgb = rgb(SLATE)
        y += Inches(0.8)

    # ---------- 3 month by month
    m = res["monthly"]
    lcm = cfg["last_closed_month"]
    pace_word = "behind" if oi["vs_pace"] < 0 else "ahead of"
    full = h["months_left"] == 0
    s = _base(prs, (f"For the full year, orders finished {f.m(abs(oi['vs_pace']))} {'behind' if oi['vs_pace'] < 0 else 'ahead of'} target" if full else
                    f"Year to date, orders are {f.m(abs(oi['vs_pace']))} {'behind' if oi['vs_pace'] < 0 else 'ahead of'} the pace the target needs"),
              f"Monthly order intake against last year and the phased target ({cfg['display_unit']})", cfg, story_, nxt())
    cd = CategoryChartData()
    cd.categories = mon3(cfg)
    cd.add_series("This year", [None if (v is None or v != v) else round(v, 1) for v in m["oi_cy"]])
    cd.add_series("Last year", [round(v, 1) for v in m["oi_py"]])
    cd.add_series("Target (phased)", [round(v, 1) for v in m["oi_target"]])
    _card(s, Inches(0.6), Inches(1.7), Inches(8.6), Inches(5.2))
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.7), Inches(1.8), Inches(8.4), Inches(5.0), cd)
    ch = gf.chart
    _style_chart(ch)
    _axis_style(ch)
    vals = [v for v in list(m["oi_cy"]) + list(m["oi_py"]) + list(m["oi_target"]) if v == v and v is not None]
    ch.value_axis.minimum_scale = float(max(0, (min(vals) * 0.8) // 20 * 20))
    for ser, col, wd, dash in zip(ch.plots[0].series, (INDIGO, SLATE, AMBER), (4, 2.25, 2.25), (None, None, "dash")):
        ser.format.line.color.rgb = rgb(col)
        ser.format.line.width = Pt(wd)
        ser.smooth = False
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = rgb(col)
        ser.marker.format.line.color.rgb = rgb(col)
        ser.marker.size = 7 if col == INDIGO else 5
        if dash:
            from pptx.enum.dml import MSO_LINE
            ser.format.line.dash_style = MSO_LINE.DASH
    # right panel
    px = Inches(9.5)
    stats = [("Full-year orders" if full else "Full-year landing", f"{oi['landing']:,.0f}", f"target {oi['target']:,.0f}"),
             ("Average per month" if full else "Needed per month", f"{oi['avg_month']:,.1f}" if full else f"{oi['needed_per_month']:,.1f}",
              f"best month {oi['best_month']:,.1f}" if full else f"same months last year: {(oi['py_full'] - oi['ytd_py']) / max(h['months_left'], 1):,.1f}"),
             ("Best month" if full else "Best month so far", f"{oi['best_month']:,.1f}", mon3(cfg)[oi['best_month_no'] - 1] if oi['best_month_no'] else "")]
    for i, (a, b, c) in enumerate(stats):
        yy = Inches(1.7 + i * 1.75)
        _card(s, px, yy, Inches(3.3), Inches(1.6))
        _text(s, px + Inches(0.15), yy + Inches(0.12), Inches(3.0), Inches(0.3), a.upper(), size=11, bold=True, color=SLATE)
        _text(s, px + Inches(0.15), yy + Inches(0.42), Inches(3.0), Inches(0.7), b, size=34, bold=True, color=NAVY)
        _text(s, px + Inches(0.15), yy + Inches(1.1), Inches(3.0), Inches(0.35), c, size=12, color=SLATE)

    # ---------- 4 bridge
    seg = res["segments"].sort_values("oi_gap")
    behind = seg[seg["oi_gap"] < 0]
    ahead_s = seg[seg["oi_gap"] >= 0]
    if len(behind) and len(ahead_s):
        t4 = f"{behind.iloc[0]['Segment']} is the main gap to target, while {' and '.join(ahead_s['Segment'])} {'is' if len(ahead_s) == 1 else 'are'} ahead"
    elif len(behind):
        t4 = f"{behind.iloc[0]['Segment']} is the main gap to target"
    else:
        t4 = "Every segment is landing at or above target"
    s = _base(prs, t4, f"Full-year order-intake landing against target, by segment ({cfg['display_unit']})", cfg, story_, nxt())
    names = ["Target"] + list(seg["Segment"]) + ["Landing"]
    base, up, down, tot = [], [], [], []
    run = oi["target"]
    base.append(0); up.append(None); down.append(None); tot.append(oi["target"])
    for g in seg["oi_gap"]:
        if g >= 0:
            base.append(run); up.append(g); down.append(None); run += g
        else:
            run += g; base.append(run); up.append(None); down.append(-g)
        tot.append(None)
    base.append(0); up.append(None); down.append(None); tot.append(oi["landing"])
    lo = max(0, (min(oi["target"], oi["landing"], run) - abs(seg["oi_gap"]).max() * 3) // 50 * 50)
    cd = CategoryChartData()
    cd.categories = names
    cd.add_series("base", [round(v, 1) if v is not None else None for v in base])
    cd.add_series("Total", [round(v, 1) if v is not None else None for v in tot])
    cd.add_series("Shortfall", [round(v, 1) if v is not None else None for v in down])
    cd.add_series("Ahead", [round(v, 1) if v is not None else None for v in up])
    _card(s, Inches(0.6), Inches(1.7), Inches(8.6), Inches(5.2))
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.7), Inches(1.8), Inches(8.4), Inches(4.65), cd)
    ch = gf.chart
    _style_chart(ch, legend=False)
    _axis_style(ch)
    ch.value_axis.minimum_scale = float(lo)
    ch.plots[0].gap_width = 45
    ch.plots[0].overlap = 100
    sers = list(ch.plots[0].series)
    sers[0].format.fill.background()
    sers[0].format.line.fill.background()
    for ser, col in zip(sers[1:], (INDIGO, BAD, GOOD)):
        _fill_series(ser, col)
    # labels on points
    for si, ser in enumerate(sers[1:], 1):
        vals = [tot, down, up][si - 1]
        for pi, v in enumerate(vals):
            if v is None:
                continue
            dl = ser.points[pi].data_label
            tf = dl.text_frame
            tf.text = f"{v:,.0f}" if si == 1 else (f"-{v:,.1f}" if si == 2 else f"+{v:,.1f}")
            tf.paragraphs[0].runs[0].font.size = Pt(12)
            tf.paragraphs[0].runs[0].font.bold = True
            tf.paragraphs[0].runs[0].font.color.rgb = rgb(WHITE if si == 1 else INK)
            dl.position = XL_LABEL_POSITION.INSIDE_END if si == 1 else XL_LABEL_POSITION.INSIDE_BASE
    _text(s, Inches(0.8), Inches(6.52), Inches(8.0), Inches(0.3), f"Axis starts at {lo:,.0f} so the gaps are visible.", size=10, color=SLATE)
    px = Inches(9.5)
    _card(s, px, Inches(1.7), Inches(3.3), Inches(5.2))
    _text(s, px + Inches(0.15), Inches(1.85), Inches(3.0), Inches(0.3), "SEGMENT GAP TO TARGET", size=11, bold=True, color=SLATE)
    yy = Inches(2.25)
    for r in seg.itertuples():
        _text(s, px + Inches(0.15), yy, Inches(1.8), Inches(0.5), r.Segment, size=14, bold=True, color=NAVY)
        _chip(s, px + Inches(2.0), yy + Inches(0.05), f"{r.oi_gap:+,.1f}", {"On track": GOOD, "Needs attention": AMBER}.get(r.status, BAD), w=Inches(1.1))
        yy += Inches(0.62)
    bk = [b for b in story_["bullets"] if b["title"] in ("Weakest category", "Strongest category")]
    if bk:
        _text(s, px + Inches(0.15), yy + Inches(0.1), Inches(3.0), Inches(1.6), [b["text"] for b in bk][:2], size=11, color=INK)

    # ---------- 5 scorecard
    sc = res["scorecard"].sort_values(["Segment", "oi_gap"])
    seg_order = list(res["segments"]["Segment"])
    sc = sc.assign(_o=sc["Segment"].map({k: i for i, k in enumerate(seg_order)})).sort_values(["_o", "oi_gap"])
    n_off = int((sc["status"] == "Off track").sum())
    n_on = int((sc["status"] == "On track").sum())
    n_near = int((sc["status"] == "Needs attention").sum())
    s = _base(prs, f"{n_on} of {len(sc)} categories are on track, {n_near} need attention and {n_off} are off track",
              "Where each category finished against target" if h["months_left"] == 0 else "Where each category will land if the year-to-date pace continues", cfg, story_, nxt())
    rows, fills = [], {}
    for i, r in enumerate(sc.itertuples()):
        rows.append([r.Segment, r.Category, f"{r.oi_ytd:,.1f}", f.p(r.oi_growth), f"{r.oi_target:,.0f}", f"{r.oi_landing:,.0f}",
                     f"{r.oi_gap:+,.1f}", f"{r.tns_gap:+,.1f}", r.status])
        fills[(i, 3)] = _tone(r.oi_growth)
        fills[(i, 6)] = _tone(r.oi_gap)
        fills[(i, 7)] = _tone(r.tns_gap)
        fills[(i, 8)] = GOODF if r.status == "On track" else (WARNF if r.status == "Needs attention" else BADF)
    rh = min(5.15, 0.36 * (len(rows) + 1))
    _table(s, Inches(0.6), Inches(1.65), Inches(12.1), Inches(rh),
           ["Segment", "Category", "Orders YTD", "vs LY", "Order target", "Order landing", "Order gap", "Billing gap", "Status"], rows,
           [1.4, 2.2, 1.1, 0.9, 1.2, 1.2, 1.1, 1.1, 1.1], size=12, align=["l", "l", "r", "r", "r", "r", "r", "r", "c"], fills=fills)

    # ---------- 6 regions and channels
    reg = res["regions"].sort_values("oi_change")
    wr = reg.iloc[0]
    t6 = (f"{wr['Region']} is the one region behind last year, down {f.m(abs(wr['oi_change']))}; the others are growing"
          if wr["oi_change"] < 0 and (reg["oi_change"] > 0).sum() == len(reg) - 1
          else f"{wr['Region']} has the weakest orders against last year" if wr["oi_change"] < 0 else "Every region is ahead of last year")
    s = _base(prs, t6, "Change in orders on the same months last year, by region and by sales channel", cfg, story_, nxt())
    _card(s, Inches(0.6), Inches(1.7), Inches(6.0), Inches(4.2))
    cd = CategoryChartData()
    cd.categories = list(reg["Region"])
    cd.add_series("Change vs last year", [round(v, 1) for v in reg["oi_change"]])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.7), Inches(1.8), Inches(5.8), Inches(4.0), cd)
    ch = gf.chart
    _style_chart(ch, legend=False)
    _axis_style(ch, val_fmt="+#,##0;-#,##0", cat_lbl_low=True)
    pl = ch.plots[0]
    pl.gap_width = 50
    pl.has_data_labels = True
    pl.data_labels.number_format = "+#,##0.0;-#,##0.0"
    pl.data_labels.number_format_is_linked = False
    pl.data_labels.font.size = Pt(12)
    pl.data_labels.font.bold = True
    pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    ser = pl.series[0]
    ser.invert_if_negative = False
    for i, v in enumerate(reg["oi_change"]):
        _fill_point(ser, i, GOOD if v >= 0 else BAD)
    chn = res["channels"]
    if len(chn):
        _card(s, Inches(6.8), Inches(1.7), Inches(6.0), Inches(4.2))
        cd = CategoryChartData()
        cd.categories = list(chn["Channel"])
        cd.add_series("Last year", [round(v, 1) for v in chn["oi_py"]])
        cd.add_series("This year", [round(v, 1) for v in chn["oi_ytd"]])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(6.9), Inches(1.8), Inches(5.8), Inches(4.0), cd)
        ch = gf.chart
        _style_chart(ch)
        _axis_style(ch)
        ch.plots[0].gap_width = 60
        ch.plots[0].overlap = -5
        _fill_series(ch.plots[0].series[0], MID)
        _fill_series(ch.plots[0].series[1], INDIGO)
        pl = ch.plots[0]
        pl.series[1].data_labels.show_value = False
        for i, g in enumerate(chn["oi_growth"]):
            dl = pl.series[1].points[i].data_label
            dl.text_frame.text = f"{(g or 0)*100:+.0f}%"
            r_ = dl.text_frame.paragraphs[0].runs[0]
            r_.font.size, r_.font.bold = Pt(12), True
            r_.font.color.rgb = rgb(GOOD if (g or 0) >= 0 else BAD)
            dl.position = XL_LABEL_POSITION.OUTSIDE_END
    ch_b = next((b for b in story_["bullets"] if b["title"] == "Channels"), None)
    rg_b = next((b for b in story_["bullets"] if b["title"] == "Regions"), None)
    _text(s, Inches(0.6), Inches(6.05), Inches(6.0), Inches(0.95), rg_b["text"] if rg_b else "", size=12, color=INK)
    _text(s, Inches(6.8), Inches(6.05), Inches(6.0), Inches(0.95), ch_b["text"] if ch_b else "", size=12, color=INK)

    # ---------- 7 sales team
    sp = res["sales"]
    rated = sp[sp["pace"] != "No target"]
    nb = int((rated["pace"] == "Behind pace").sum())
    na = int((rated["pace"] == "Ahead of pace").sum())
    s = _base(prs, (f"{na} of {len(rated)} sales people reached their yearly target, and {nb} finished behind" if h["months_left"] == 0 else
                    f"{na} of {len(rated)} sales people are ahead of the {oi['elapsed']*100:.0f}% pace expected by now, and {nb} are behind") if len(rated) else "Sales team",
              "Order intake achieved as a share of each person's annual target", cfg, story_, nxt())
    if len(rated):
        r2 = rated.sort_values("achieved_pct")
        _card(s, Inches(0.6), Inches(1.7), Inches(6.6), Inches(5.2))
        cd = CategoryChartData()
        cd.categories = list(r2["Sales Person"])
        cd.add_series("Expected by now", [round(oi["elapsed"], 4)] * len(r2))
        cd.add_series("Achieved", [round(v, 4) for v in r2["achieved_pct"]])
        gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.7), Inches(1.8), Inches(6.4), Inches(5.0), cd)
        ch = gf.chart
        _style_chart(ch)
        _axis_style(ch, val_fmt="0%")
        pl = ch.plots[0]
        pl.gap_width = 40
        pl.overlap = 100
        _fill_series(pl.series[0], "E2E8F0")
        _fill_series(pl.series[1], INDIGO)
        for i, p in enumerate(r2["pace"]):
            _fill_point(pl.series[1], i, GOOD if p == "Ahead of pace" else (AMBER if p == "Near pace" else BAD))
            dl = pl.series[1].points[i].data_label
            dl.text_frame.text = f"{r2['achieved_pct'].iloc[i]*100:.0f}%"
            rr = dl.text_frame.paragraphs[0].runs[0]
            rr.font.size, rr.font.bold = Pt(11), True
            rr.font.color.rgb = rgb(INK)
            dl.position = XL_LABEL_POSITION.INSIDE_BASE
        low = r2[r2["pace"] == "Behind pace"].head(5)
        rows = [[r["Sales Person"], f"{r['oi_ytd']:,.1f}", f.p(r["oi_growth"]), f"{r['target_total']:,.0f}", (f"{r['achieved_pct']*100:.0f}%" if h["months_left"] == 0 else f"{r['needed_per_month']:,.1f}")] for _, r in low.iterrows()]
        fills = {(i, 2): _tone(g) for i, g in enumerate(low["oi_growth"])}
        _text(s, Inches(7.45), Inches(1.7), Inches(5.3), Inches(0.35), "FURTHEST BEHIND TARGET" if h["months_left"] == 0 else "FURTHEST BEHIND PACE", size=12, bold=True, color=BAD)
        if rows:
            _table(s, Inches(7.45), Inches(2.1), Inches(5.35), Inches(0.42 * (len(rows) + 1)),
                   ["Sales person", "Orders", "vs LY", "Target", "Achieved" if h["months_left"] == 0 else "Needs / month"], rows, [1.7, 1.1, 0.9, 0.9, 1.3], size=12, fills=fills)
        sb = next((b for b in story_["bullets"] if b["title"] == "Sales team"), None)
        _text(s, Inches(7.45), Inches(4.8), Inches(5.3), Inches(1.9), [sb["text"] if sb else "",
                                                                         ("Bars show each person's orders as a share of their yearly target." if h["months_left"] == 0 else "Grey bar = the share of target that should be done by now; the coloured bar is what has been achieved.")],
              size=12, color=INK)

    # ---------- 8 customers
    grp = res["groups"]
    kc = res["key_client"]
    ar = res["at_risk"]
    t8 = (f"{kc['name']} is {kc['oi_share']*100:.0f}% of orders; without it, orders are {f.d(kc['oi_rest_growth'])} on last year" if kc.get("found") and kc["oi_share"] >= 0.15
          else f"{len(ar)} customer groups have stalled" if len(ar) else "Customer concentration is healthy")
    s = _base(prs, t8, "Top customer groups by orders this year, and the accounts that have stalled", cfg, story_, nxt())
    top8 = grp.head(8).iloc[::-1]
    cd = CategoryChartData()
    cd.categories = list(top8["Group"])
    cd.add_series("Same months last year", [round(v, 1) for v in top8["oi_py"]])
    cd.add_series("This year", [round(v, 1) for v in top8["oi_ytd"]])
    _card(s, Inches(0.6), Inches(1.7), Inches(6.6), Inches(5.2))
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.7), Inches(1.8), Inches(6.4), Inches(5.0), cd)
    ch = gf.chart
    _style_chart(ch)
    _axis_style(ch)
    ch.plots[0].gap_width = 45
    ch.plots[0].overlap = -5
    _fill_series(ch.plots[0].series[0], MID)
    _fill_series(ch.plots[0].series[1], INDIGO)
    key = cfg.get("key_client_name")
    for i, nme in enumerate(top8["Group"]):
        if nme == key:
            _fill_point(ch.plots[0].series[1], i, AMBER)
    _text(s, Inches(7.45), Inches(1.7), Inches(5.3), Inches(0.35), "AT-RISK CUSTOMER GROUPS", size=12, bold=True, color=BAD)
    if len(ar):
        rows = [[r["Group"], r["owner"], f"{r['oi_py']:,.1f}", f"{r['oi_ytd']:,.1f}", r["status"]] for _, r in ar.head(6).iterrows()]
        fills = {(i, 4): BADF for i in range(len(rows))}
        _table(s, Inches(7.45), Inches(2.1), Inches(5.35), Inches(0.46 * (len(rows) + 1)),
               ["Group", "Owner", "LY", "This yr", "Status"], rows, [2.3, 1.2, 0.8, 0.9, 1.5], size=11, fills=fills,
               align=["l", "l", "r", "r", "l"])
    else:
        _text(s, Inches(7.45), Inches(2.1), Inches(5.3), Inches(0.6), "No customer group meets the at-risk rule.", size=13)
    c = res["concentration"]
    _text(s, Inches(7.45), Inches(5.3), Inches(5.3), Inches(1.5),
          [f"Top customer group = {c['top1']*100:.0f}% of orders; top 5 = {c['top5']*100:.0f}%; {c['groups_for_80pct']} of {c['n_groups']} groups make up 80%.",
           (f"Excluding {kc['name']}, orders are {f.d(kc['oi_rest_growth'])} on last year." if kc.get('found') else "")],
          size=12, color=INK)

    # ---------- 9 what it takes + focus
    s = _base(prs, "Carrying into next year, and where to focus" if h["months_left"] == 0 else "What it takes to close the year, and where to focus", None, cfg, story_, nxt())
    items = [("Billing still to go", f"{tns['still_to_go']:,.0f}", f"{tns['needed_per_month']:,.1f} a month for the last {h['months_left']} months", INDIGO),
             ("Open order book", f"{h['open_order_book']:,.0f}", f"covers {((h['order_book_cover'] or 0)*100):.0f}% of what is left to bill", TEAL),
             ("Still to win and bill", f"{h['must_book_and_bill']:,.0f}", f"{h['months_left']} months left; open quotations {h['open_quotations']:,.0f}", AMBER)]
    if h["months_left"] == 0:
        items = [("Open order book", f"{h['open_order_book']:,.0f}", "orders booked and not yet invoiced", TEAL),
                 ("Open quotations", f"{h['open_quotations']:,.0f}", "quotes still with customers", AMBER),
                 ("Billing gap to target", f"{abs(tns['landing_vs_target']):,.1f}", f"{'below' if tns['landing_vs_target'] < 0 else 'above'} the yearly billing target", INDIGO)]
    for i, (a, b, c_, col) in enumerate(items):
        y = Inches(1.5 + i * 1.8)
        _card(s, Inches(0.6), y, Inches(4.6), Inches(1.65))
        _rect(s, Inches(0.61), y, Inches(0.1), Inches(1.65), col)
        _text(s, Inches(0.9), y + Inches(0.1), Inches(4.2), Inches(0.3), a.upper(), size=11, bold=True, color=SLATE)
        _text(s, Inches(0.9), y + Inches(0.4), Inches(4.2), Inches(0.7), b, size=36, bold=True, color=NAVY)
        _text(s, Inches(0.9), y + Inches(1.1), Inches(4.2), Inches(0.5), c_, size=12, color=SLATE)
    _card(s, Inches(5.5), Inches(1.5), Inches(7.3), Inches(5.35))
    _text(s, Inches(5.75), Inches(1.65), Inches(6.8), Inches(0.4), "SUGGESTED FOCUS", size=12, bold=True, color=INDIGO)
    y = Inches(2.1)
    for i, a in enumerate(story_["actions"][:6], 1):
        o = _rect(s, Inches(5.75), y + Inches(0.05), Inches(0.38), Inches(0.38), INDIGO, shape=MSO_SHAPE.OVAL)
        tf = o.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = str(i)
        r.font.size, r.font.bold, r.font.name = Pt(12), True, FONT
        r.font.color.rgb = rgb(WHITE)
        _text(s, Inches(6.3), y, Inches(6.3), Inches(0.75), a, size=12.5, color=INK)
        y += Inches(0.78)

    # ---------- 10 appendix
    s = _base(prs, "Appendix: how the numbers are worked out", "Every figure comes from the same calculation as the Excel report and the app", cfg, story_, nxt())
    pts = ["YTD is the first month of the financial year to the last closed month; 'vs LY' compares the same months last year.",
           "Landing = year to date divided by the share of last year's total that fell in those months (or a straight-line run rate if chosen). It is an estimate, not a forecast.",
           "Phased target spreads the annual target over the months in the same pattern as last year; expected pace is the share of the year that pattern says is done by now.",
           "Needed per month = (target - year to date) / months left.",
           "At-risk: a customer group that ordered at least " + f"{cfg['at_risk_min_prior_year_orders']:,.0f} in the same months last year and is now down {cfg['at_risk_drop_threshold']*100:.0f}% or more, or has stopped.",
           story_["caveat"]]
    _card(s, Inches(0.6), Inches(1.7), Inches(12.2), Inches(5.2))
    _text(s, Inches(0.85), Inches(1.9), Inches(11.7), Inches(4.9), ["\u2022 " + p for p in pts], size=15, color=INK)
    tf = s.shapes[-1].text_frame
    for p in tf.paragraphs:
        p.space_after = Pt(9)
    prs.save(path)
    return path
