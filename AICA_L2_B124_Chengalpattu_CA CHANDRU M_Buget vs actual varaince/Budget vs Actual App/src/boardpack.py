"""Board pack: a 19-slide PowerPoint built from the same numbers the screens show (views.py), with native,
editable charts. Every figure on a slide is taken from the model; the only text written here is fixed wording
and the deterministic commentary the app already produces. No causes are asserted."""
from __future__ import annotations

from datetime import date

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import views as W

SLIDES = 19
NAVY, INK, MUTED, LINE = RGBColor(0x1B, 0x25, 0x59), RGBColor(0x1F, 0x29, 0x37), RGBColor(0x6B, 0x72, 0x80), RGBColor(0xE5, 0xE7, 0xEB)
GOOD, BAD, VIOLET, PALE = RGBColor(0x16, 0x8A, 0x4F), RGBColor(0xD1, 0x34, 0x38), RGBColor(0x7C, 0x3A, 0xED), RGBColor(0xF3, 0xF5, 0xFA)
FONT = "Calibri"
SH = {"lacs": ("Lacs", 1e5), "crores": ("Cr", 1e7), "thousands": ("K", 1e3), "plain": ("", 1.0)}


def _rgb(hexcode: str, default: RGBColor) -> RGBColor:
    try:
        h = hexcode.lstrip("#")
        return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except (ValueError, AttributeError, IndexError):
        return default


class Deck:
    def __init__(self, brand: dict, unit: str, period: str, scope: str) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(13.333), Inches(7.5)
        self.blank = self.prs.slide_layouts[6]
        self.accent = _rgb(brand.get("accent", ""), RGBColor(0x23, 0x79, 0xDF))
        self.company = (brand.get("company") or "").strip()
        self.title = (brand.get("title") or "FinLens").strip()
        self.unit = unit if unit in SH else "lacs"
        self.period, self.scope, self.n = period, scope, 0

    # ---------------------------------------------------------------- number formats
    def amt(self, v: float | None, sign: bool = False) -> str:
        if v is None:
            return "n/m"
        lab, div = SH[self.unit]
        x = v / div
        s = f"{abs(x):,.1f}" if self.unit != "plain" else f"{abs(x):,.0f}"
        out = f"₹{s}" + (f" {lab}" if lab else "")
        if x < 0 and round(abs(x), 1) != 0:
            return "-" + out
        return ("+" + out) if sign and x > 0 else out

    @staticmethod
    def pct(v: float | None, sign: bool = True) -> str:
        if v is None:
            return "n/m"
        return f"{v * 100:+.1f}%" if sign else f"{v * 100:.1f}%"

    # ---------------------------------------------------------------- primitives
    def text(self, s, x, y, w, h, t, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):  # type: ignore[no-untyped-def]
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.04)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        lines = t if isinstance(t, list) else [t]
        for i, ln in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run()
            r.text = ln
            r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
            r.font.color.rgb = color
        return tb

    def rect(self, s, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):  # type: ignore[no-untyped-def]
        r = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        r.fill.solid()
        r.fill.fore_color.rgb = fill
        if line is None:
            r.line.fill.background()
        else:
            r.line.color.rgb = line
            r.line.width = Pt(0.75)
        r.shadow.inherit = False
        return r

    def slide(self, headline: str, sub: str = "") -> object:
        s = self.prs.slides.add_slide(self.blank)
        self.n += 1
        self.rect(s, 0, 0, 13.333, 0.12, self.accent)
        self.text(s, 0.55, 0.35, 12.2, 0.9, headline, 26, True, NAVY, anchor=MSO_ANCHOR.TOP)
        if sub:
            self.text(s, 0.55, 1.2, 12.2, 0.4, sub, 13, False, MUTED)
        self.text(s, 0.55, 7.05, 10.5, 0.3, f"{self.company + ' · ' if self.company else ''}{self.title} · {self.period} · {self.scope}", 9, False, MUTED)
        self.text(s, 11.9, 7.05, 0.9, 0.3, str(self.n), 9, False, MUTED, PP_ALIGN.RIGHT)
        return s

    def kpi(self, s, x, y, w, label, value, note="", color=NAVY) -> None:  # type: ignore[no-untyped-def]
        self.rect(s, x, y, w, 1.35, PALE)
        self.rect(s, x, y, 0.07, 1.35, color)
        self.text(s, x + 0.2, y + 0.1, w - 0.3, 0.3, label, 11, False, MUTED)
        self.text(s, x + 0.2, y + 0.4, w - 0.3, 0.55, value, 24, True, color)
        if note:
            self.text(s, x + 0.2, y + 0.95, w - 0.3, 0.35, note, 10.5, False, MUTED)

    def callout(self, s, t, color=None, y=6.35, w=12.2) -> None:  # type: ignore[no-untyped-def]
        """One-line 'so what' strip under a chart: what the picture means for the decision."""
        color = color or self.accent
        self.rect(s, 0.55, y, w, 0.6, PALE)
        self.rect(s, 0.55, y, 0.07, 0.6, color)
        self.text(s, 0.75, y + 0.02, w - 0.3, 0.56, t, 12.5, False, INK, anchor=MSO_ANCHOR.MIDDLE)

    def table(self, s, x, y, w, cols, rows, widths=None, size=11, rh=0.34, color_cols=(), fills=None):  # type: ignore[no-untyped-def]
        gt = s.shapes.add_table(len(rows) + 1, len(cols), Inches(x), Inches(y), Inches(w), Inches(rh * (len(rows) + 1))).table
        tot = sum(widths or [1] * len(cols))
        for i, c in enumerate(cols):
            gt.columns[i].width = Emu(int(Inches(w) * (widths[i] if widths else 1) / tot))
        for r in range(len(rows) + 1):
            gt.rows[r].height = Inches(rh)
        for j, c in enumerate(cols):
            self._cell(gt.cell(0, j), c, size, True, RGBColor(255, 255, 255), NAVY, PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row):
                col = INK
                if j in color_cols and isinstance(v, tuple):
                    v, col = v
                self._cell(gt.cell(i, j), str(v), size, False, col, RGBColor(255, 255, 255) if i % 2 else PALE, PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
        for (i, j), col in (fills or {}).items():
            gt.cell(i, j).fill.solid()
            gt.cell(i, j).fill.fore_color.rgb = col
        return gt

    @staticmethod
    def _cell(c, t, size, bold, color, fill, align) -> None:  # type: ignore[no-untyped-def]
        c.fill.solid()
        c.fill.fore_color.rgb = fill
        c.margin_left = c.margin_right = Inches(0.08)
        c.margin_top = c.margin_bottom = Inches(0.03)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = c.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = t
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = color

    def style_chart(self, ch, legend=False) -> None:  # type: ignore[no-untyped-def]
        ch.font.size, ch.font.name = Pt(11), FONT
        ch.has_legend = legend
        if legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False

    def dcol(self, d: str) -> RGBColor:
        return GOOD if d == "Favourable" else BAD if d == "Adverse" else MUTED


def _wrap(t: str, n: int) -> str:
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def build_deck(ws: object, m: object, brand: dict, unit: str = "lacs") -> bytes:
    from . import audit as A

    s_ = m.settings
    scope = []
    for lab, vals in (("Entity", s_.entities), ("Cost centres", s_.cost_centres), ("Groups", s_.groups)):
        if vals:
            scope.append(f"{lab}: {', '.join(vals)}")
    d = Deck(brand, unit, f"{s_.period:%b %Y}", "; ".join(scope) or "All entities and cost centres")
    ytd = W.v_summary(ws, m, {"view": "YTD", "unit": unit})
    mtd = W.v_summary(ws, m, {"view": "MTD", "unit": unit})
    if ytd.get("empty"):
        raise ValueError("There is no data for the selected period and filters.")
    k, b = ytd["kpi"], ytd["bridge"]
    fc = W.v_forecast(ws, m, {"unit": unit}, {"unit": unit, "blend_bad": False}) if m.fye_f is not None else None
    fy1 = W.v_fy1(ws, m, {"unit": unit}) if m.fye_f is not None else None
    ctl = A.run_controls(ws, m)
    asum = A.summarise(ctl)
    net = b["net"]
    basis = "net result (Revenue less costs)" if net else "cost / magnitude"
    import pandas as pd
    from . import variance as V
    p_ = s_.period
    fy0 = V.fiscal_year_start(p_, s_.fy_start_month)
    from .insights import _fy_months
    sub_ = _fy_months(m)
    sg = sub_["fav_sign"] if net else 1
    sub_["b_"], sub_["a_"] = sub_["budget"].fillna(0) * sg, sub_["actual"].fillna(0) * sg
    sub_["l_"] = sub_["ly_actual"].fillna(0) * sg
    sub_["imp_"] = sub_["fav_sign"] * (sub_["actual"].fillna(0) - sub_["budget"].fillna(0))
    ms = sub_.groupby("period")[["b_", "a_", "l_", "imp_"]].sum().sort_index()
    sc_ = SH[d.unit][1]
    mlabels = [f"{x:%b}" for x in ms.index]
    top_cc = sorted(ytd["cc"], key=lambda r: r["fav_impact"])

    # 1 ---- title
    s = d.prs.slides.add_slide(d.blank)
    d.n += 1
    d.rect(s, 0, 0, 13.333, 7.5, NAVY)
    d.rect(s, 0.8, 2.55, 0.12, 1.7, d.accent)
    d.text(s, 1.15, 1.85, 11, 0.4, (d.company or d.title).upper(), 14, True, RGBColor(0xA5, 0xB4, 0xFC))
    d.text(s, 1.15, 2.4, 11, 1.2, "Board pack: budget vs actual and outlook", 38, True, RGBColor(255, 255, 255))
    d.text(s, 1.15, 3.55, 11, 0.6, f"Position at {s_.period:%B %Y} · fiscal year to date", 20, False, RGBColor(0xC7, 0xD2, 0xFE))
    d.text(s, 1.15, 4.3, 11, 0.4, d.scope, 13, False, RGBColor(0xC7, 0xD2, 0xFE))
    d.text(s, 1.15, 6.5, 11, 0.4, f"{d.company + ' · ' if d.company else ''}Prepared {date.today():%d %b %Y} · amounts in ₹ {SH[d.unit][0] or 'rupees'}", 12, False, RGBColor(0xA5, 0xB4, 0xFC))

    # 2 ---- executive summary
    v = k["variance_abs"] if not net else (b["actual"] - b["budget"])
    vdir = k["direction"]
    word = {"Favourable": "ahead of", "Adverse": "behind" if net else "over", "On target": "in line with"}.get(vdir, "against")
    head = f"Year to date we are {d.amt(abs(v))} {word} budget" + (f" ({d.pct(k['variance_pct'])})" if k["variance_pct"] is not None else "")
    s = d.slide(head, f"Year to date to {s_.period:%b %Y}, {basis}. Favourable means better for profit.")
    d.kpi(s, 0.55, 1.75, 2.9, "Budget, year to date", d.amt(k["budget"]))
    d.kpi(s, 3.65, 1.75, 2.9, "Actual, year to date", d.amt(k["actual"]))
    d.kpi(s, 6.75, 1.75, 2.9, "Variance to budget", d.amt(v, True), f"{d.pct(k['variance_pct'])} · {vdir}", d.dcol(vdir))
    if k["fye"]:
        fv = k["fye"]
        d.kpi(s, 9.85, 1.75, 2.9, "Full-year estimate vs budget", d.amt(fv["abs"], True), f"{d.pct(fv['pct'])} · {fv['direction']} · {k['method']}", d.dcol(fv["direction"]))
    else:
        d.kpi(s, 9.85, 1.75, 2.9, "Full-year estimate", "n/a", k["forecast_msg"] or "", MUTED)
    msgs = []
    steps = sorted(b["steps"], key=lambda x: abs(x["value"]), reverse=True)
    if steps:
        t = steps[0]
        msgs.append(f"Largest driver of the variance: {t['label']} at {d.amt(t['value'], True)} ({t['direction'].lower()}).")
    msgs.append(f"{k['material']} of {k['lines']} lines are material adverse variances; {k['persistent']} have been adverse for three months or more.")
    if ytd["pareto"]:
        top = ytd["pareto"][:3]
        msgs.append(f"The three largest adverse lines ({', '.join(p['gl_name'] + ' ' + p['cost_centre'] for p in top)}) make up {top[-1]['cum_share'] * 100:.0f}% of all adverse variance.")
    if k["fye"]:
        msgs.append(f"On the {k['method']} method the year ends at {d.amt(k['fye']['fye'])} against a budget of {d.amt(fc['kpi']['fy_budget']) if fc else 'n/a'}.")
    msgs.append(f"All {asum['passed']} independent audit checks passed." if not asum["failed"] else f"Audit: {asum['failed']} of {asum['total']} checks did not agree. See slide 9.")
    d.text(s, 0.55, 3.45, 12.2, 3.4, ["•  " + x for x in msgs], 16, False, INK)

    # 3 ---- decisions required
    dec = []
    if k["fye"] and fc:
        fa = fc["kpi"]["abs"]
        dec.append(("Confirm the full-year outlook",
                    f"The {k['method']} estimate is {d.amt(abs(fa))} {'above' if fa > 0 else 'below'} budget ({d.pct(fc['kpi']['pct'])}). Decide whether to adopt it as the working forecast or hold the budget.",
                    "CFO"))
    pers = m.ytd[(m.ytd["material"]) & (m.ytd["persistent_adverse"])].sort_values("fav_impact").head(3)
    for r in pers.itertuples():
        dec.append((f"Corrective action: {_wrap(r.gl_name, 34)} ({r.cost_centre})",
                    f"Adverse for {int(r.run_months)} months, {d.amt(abs(r.fav_impact))} against budget year to date. Decide on a recovery plan or a budget reset.", r.cost_centre))
    if top_cc and top_cc[0]["fav_impact"] < 0:
        dec.append((f"Recovery plan for {top_cc[0]['cost_centre']}", f"Largest adverse cost centre at {d.amt(abs(top_cc[0]['fav_impact']))} ({d.pct(top_cc[0]['fav_impact'] / abs(top_cc[0]['budget']), False) if top_cc[0]['budget'] else 'n/m'} of its budget).", top_cc[0]["cost_centre"]))
    if (ytd.get("strip") or {}).get("phantom"):
        dec.append(("Budget cover for unbudgeted spend", f"{ytd['strip']['phantom']} GL code(s) carry actuals but no budget. Approve cover or reclassify.", "Finance"))
    if fy1 and fy1.get("available"):
        ng = len(fy1.get("guardrails") or [])
        dec.append((f"Approve FY+1 scenario '{fy1['active']}'", f"Net result {d.amt(fy1['total']['fy1'])}, {d.pct(fy1['total']['growth'])} on this year's estimate." + (f" {ng} point(s) still to review." if ng else ""), "Board"))
    if asum["failed"]:
        dec.append(("Resolve audit exceptions before circulating", f"{asum['failed']} independent check(s) disagree with the app.", "Finance"))
    s = d.slide("Decisions we are asking the board to take", "Each item is triggered by a rule applied to the figures (size, persistence, threshold). Owners are suggestions.")
    rows = [[str(i + 1), _wrap(a, 46), _wrap(b_, 150), o] for i, (a, b_, o) in enumerate(dec[:7])]
    t_ = d.table(s, 0.55, 1.75, 12.2, ["#", "Decision", "Why now", "Owner"], rows, [0.4, 3.6, 7, 1.3], 11.5, 0.62)
    for r_ in range(0, len(rows) + 1):
        for c_ in (0, 1, 2, 3):
            t_.cell(r_, c_).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    if not rows:
        d.text(s, 0.55, 2, 12, 1, "No decisions are triggered at the current thresholds.", 18, False, MUTED)

    # 4 ---- monthly trend
    s = d.slide("Monthly trend: " + ("actual has run above budget in " + str(int((ms["a_"] > ms["b_"]).sum())) + f" of {len(ms)} months" if net else f"actual exceeded budget in {int((ms['a_'] > ms['b_']).sum())} of {len(ms)} months"),
                f"Monthly {'net result' if net else 'total'}, fiscal year to date, ₹ {SH[d.unit][0] or 'rupees'}.")
    cd = CategoryChartData(); cd.categories = mlabels
    cd.add_series("Budget", [x / sc_ for x in ms["b_"]]); cd.add_series("Actual", [x / sc_ for x in ms["a_"]])
    if m.has_ly:
        cd.add_series("Last year", [x / sc_ for x in ms["l_"]])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.55), Inches(1.7), Inches(8.0), Inches(4.55), cd)
    c = gf.chart; d.style_chart(c, True); c.value_axis.major_gridlines.format.line.color.rgb = LINE
    for ser, col in zip(c.series, (MUTED, d.accent, VIOLET)):
        ser.format.line.color.rgb, ser.format.line.width, ser.smooth = col, Pt(2.5), False
        ser.marker.format.fill.solid(); ser.marker.format.fill.fore_color.rgb = col
    best = ms["imp_"].idxmax(); worst = ms["imp_"].idxmin()
    d.text(s, 8.85, 1.75, 3.9, 0.35, "Monthly variance to budget", 14, True, NAVY)
    rows = [[f"{i:%b}", (d.amt(r_, True), GOOD if r_ >= 0 else BAD)] for i, r_ in ms["imp_"].items()]
    d.table(s, 8.85, 2.15, 3.9, ["Month", "Impact"], rows[-9:], [1, 1.6], 10.5, 0.36, color_cols=(1,))
    d.callout(s, f"Strongest month {best:%b} ({d.amt(ms['imp_'][best], True)}), weakest {worst:%b} ({d.amt(ms['imp_'][worst], True)}). "
                 f"{'Last month was ' + ('favourable' if ms['imp_'].iloc[-1] >= 0 else 'adverse') + ' at ' + d.amt(ms['imp_'].iloc[-1], True) + '.'}")

    # 5 ---- bridge
    s = d.slide(f"Budget to actual: {steps[0]['label'] if steps else 'no'} drives the {'gain' if v > 0 and net else 'movement'}" if steps else "Budget to actual bridge",
                f"Year to date, {basis}. Each bar is the favourable (+) or adverse (-) effect of an account group.")
    cats = ["Budget"] + [x["label"] for x in b["steps"]] + ["Actual"]
    vals = [b["budget"]] + [x["value"] for x in b["steps"]] + [b["actual"]]
    ok_wf = net and min(b["budget"], b["actual"]) >= 0
    run, base, up, dn, tot = b["budget"], [0.0], [0.0], [0.0], [b["budget"]]
    for x in b["steps"]:
        nxt = run + x["value"]
        ok_wf = ok_wf and min(run, nxt) >= 0
        base.append(min(run, nxt)); up.append(max(x["value"], 0)); dn.append(max(-x["value"], 0)); tot.append(0.0)
        run = nxt
    base.append(0.0); up.append(0.0); dn.append(0.0); tot.append(b["actual"])
    cd = CategoryChartData()
    cd.categories = cats
    if ok_wf:
        sc = SH[d.unit][1]
        for nm, ser in (("base", base), ("Total", tot), ("Favourable", up), ("Adverse", dn)):
            cd.add_series(nm, [x / sc for x in ser])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.55), Inches(1.7), Inches(8.2), Inches(4.55), cd)
        ch = gf.chart
        d.style_chart(ch, False)
        ch.plots[0].gap_width = 50
        for ser, col in zip(ch.series, (None, NAVY, GOOD, BAD)):
            if col is None:
                ser.format.fill.background(); ser.format.line.fill.background()
            else:
                ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
    else:
        sc = SH[d.unit][1]
        cd = CategoryChartData(); cd.categories = cats; cd.add_series("Amount", [x / sc for x in vals])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.7), Inches(8.2), Inches(4.55), cd)
        ch = gf.chart; d.style_chart(ch)
        for i, pt in enumerate(vals):
            ser = ch.series[0].points[i]; ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = NAVY if i in (0, len(vals) - 1) else (GOOD if pt >= 0 else BAD)
    ch.value_axis.has_major_gridlines = True
    ch.value_axis.major_gridlines.format.line.color.rgb = LINE
    ch.value_axis.tick_labels.font.size = Pt(10)
    rows = [[x["label"], (d.amt(x["value"], True), d.dcol(x["direction"])), d.pct(x["pct"]) if x["pct"] is not None else "n/m"] for x in b["steps"]]
    d.text(s, 9.1, 1.75, 3.7, 0.3, f"Values in ₹ {SH[d.unit][0] or 'rupees'}", 10, False, MUTED)
    d.table(s, 9.1, 2.1, 3.7, ["Group", "Effect", "vs budget"], rows, [1.2, 1.5, 1], 11, 0.38, color_cols=(1,))
    d.text(s, 9.1, 2.1 + 0.38 * (len(rows) + 1) + 0.2, 3.7, 1.2, [f"Budget {d.amt(b['budget'])}", f"Actual {d.amt(b['actual'])}"], 12, True, NAVY)
    adv_g = [x for x in b["steps"] if x["direction"] == "Adverse"]
    d.callout(s, (f"Adverse groups ({', '.join(x['label'] for x in adv_g)}) give back {d.amt(abs(sum(x['value'] for x in adv_g)))}" + (f" of the {d.amt(sum(x['value'] for x in b['steps'] if x['value'] > 0))} gained elsewhere." if net else ".")) if adv_g else "No account group is adverse to budget year to date.")

    # 6 ---- mix by account group
    mix = m.rollup("account_group", "YTD")
    s = d.slide("Where the money sits: budget vs actual by account group", f"Year to date, ₹ {SH[d.unit][0] or 'rupees'}, absolute amounts.")
    cd = CategoryChartData(); cd.categories = list(mix["account_group"])
    cd.add_series("Budget", [x / sc_ for x in mix["budget"].abs()]); cd.add_series("Actual", [x / sc_ for x in mix["actual"].abs()])
    if m.has_ly:
        cd.add_series("Last year", [x / sc_ for x in mix["ly_actual"].abs()])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.7), Inches(7.6), Inches(4.55), cd)
    c = gf.chart; d.style_chart(c, True); c.plots[0].gap_width = 60; c.value_axis.major_gridlines.format.line.color.rgb = LINE
    for ser, col in zip(c.series, (MUTED, d.accent, VIOLET)):
        ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
    rows = [[r.account_group, d.amt(r.budget), d.amt(r.actual), (d.amt(r.fav_impact, True), d.dcol(r.direction)), d.pct(r.variance_pct)] for r in mix.itertuples()]
    d.table(s, 8.4, 1.75, 4.4, ["Group", "Budget", "Actual", "Impact", "%"], rows, [1, 1.25, 1.25, 1.25, 0.7], 9, 0.5, color_cols=(3,))
    rev = mix[mix["account_group"] == "Revenue"]
    cost = mix[mix["account_group"] != "Revenue"]
    if len(rev) and len(cost) and rev["actual"].iloc[0] and rev["budget"].iloc[0]:
        mb = 1 - cost["budget"].sum() / rev["budget"].iloc[0]; ma = 1 - cost["actual"].sum() / rev["actual"].iloc[0]
        d.callout(s, f"Net margin is {ma * 100:.1f}% of revenue against {mb * 100:.1f}% in the budget ({(ma - mb) * 100:+.1f} points).")
    else:
        d.callout(s, "Selection has no revenue and cost together, so margin is not shown.")

    # 4 ---- cost centres
    cc = sorted(ytd["cc"], key=lambda r: r["fav_impact"])
    s = d.slide(f"{cc[0]['cost_centre']} is the largest adverse cost centre" if cc and cc[0]["fav_impact"] < 0 else "Cost centre performance",
                "Favourable / (adverse) impact on profit by cost centre, year to date.")
    sc = SH[d.unit][1]
    cd = CategoryChartData(); cd.categories = [r["cost_centre"] for r in cc]; cd.add_series("Impact", [r["fav_impact"] / sc for r in cc])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.55), Inches(1.7), Inches(7.4), Inches(4.55), cd)
    ch = gf.chart; d.style_chart(ch)
    ch.plots[0].gap_width = 40
    ch.has_title = False
    ch.category_axis.reverse_order = True
    from pptx.enum.chart import XL_TICK_LABEL_POSITION
    ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    ch.category_axis.tick_labels.font.size = Pt(11)
    ch.value_axis.major_gridlines.format.line.color.rgb = LINE
    ch.plots[0].has_data_labels = True
    ch.plots[0].data_labels.number_format = '#,##0.0;-#,##0.0'; ch.plots[0].data_labels.number_format_is_linked = False
    ch.plots[0].data_labels.font.size = Pt(10)
    for i, r in enumerate(cc):
        pt = ch.series[0].points[i]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = GOOD if r["fav_impact"] >= 0 else BAD
    rows = [[r["cost_centre"], d.amt(r["budget"]), d.amt(r["actual"]), (d.amt(r["fav_impact"], True), d.dcol(r["direction"]))] for r in cc[:9]]
    d.table(s, 8.2, 1.75, 4.6, ["Cost centre", "Budget", "Actual", "Impact"], rows, [1.5, 1.1, 1.1, 1.2], 10, 0.42, color_cols=(3,))

    if cc and cc[0]["fav_impact"] < 0:
        adv_tot = sum(-r["fav_impact"] for r in cc if r["fav_impact"] < 0)
        d.callout(s, f"{cc[0]['cost_centre']} alone is {(-cc[0]['fav_impact']) / adv_tot * 100:.0f}% of the {d.amt(adv_tot)} adverse impact across cost centres.")
    else:
        d.callout(s, "No cost centre is adverse to budget year to date.")

    # 9 ---- heatmap cost centre x month
    hm = sub_.groupby(["cost_centre", "period"])["imp_"].sum().unstack("period").fillna(0.0)
    hm = hm.loc[hm.sum(axis=1).sort_values().index]
    s = d.slide("Heat map: when each cost centre slipped", "Favourable / (adverse) impact on profit by month. Red is adverse, green is favourable; depth shows size.")
    lim = max(float(hm.abs().to_numpy().max()), 1.0)
    def shade(v: float) -> RGBColor:
        a = min(abs(v) / lim, 1.0) * 0.85
        base = (0x16, 0x8A, 0x4F) if v >= 0 else (0xD1, 0x34, 0x38)
        return RGBColor(*[int(255 - (255 - c_) * a) for c_ in base])
    cols = ["Cost centre"] + [f"{x:%b}" for x in hm.columns] + ["YTD"]
    rows, fills = [], {}
    for i, (cc_, r_) in enumerate(hm.iterrows(), 1):
        rows.append([cc_] + [f"{v / sc_:,.1f}" for v in r_] + [f"{r_.sum() / sc_:,.1f}"])
        for j, v in enumerate(list(r_) + [r_.sum()], 1):
            fills[(i, j)] = shade(v)
    d.table(s, 0.55, 1.75, 12.2, cols, rows, [1.8] + [0.8] * (len(cols) - 1), 11, 0.5, fills=fills)
    worst_cc = hm.sum(axis=1).idxmin()
    runs = {c_: int((r_ < 0).sum()) for c_, r_ in hm.iterrows()}
    rc = max(runs, key=runs.get)
    d.callout(s, f"₹ {SH[d.unit][0] or 'rupees'} impact. {worst_cc} has the largest YTD shortfall; {rc} has been adverse in {runs[rc]} of {len(hm.columns)} months.", y=6.35)

    # 10 --- pareto
    par = V.add_pareto(m.ytd)
    par = par[par["pareto_rank"].notna()].sort_values("pareto_rank").head(10)
    s = d.slide("Pareto: a few lines explain most of the overspend", "Ten largest adverse lines, year to date. Label shows the cumulative share of all adverse variance.")
    if len(par):
        cd = CategoryChartData(); cd.categories = [f"{_wrap(r.gl_name, 22)} · {r.cost_centre} ({r.cum_share * 100:.0f}%)" for r in par.itertuples()]
        cd.add_series("Adverse", [x / sc_ for x in par["adverse_amt"]])
        gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.55), Inches(1.7), Inches(12.2), Inches(4.55), cd)
        c = gf.chart; d.style_chart(c); c.has_title = False; c.plots[0].gap_width = 35
        c.category_axis.reverse_order = True; c.value_axis.major_gridlines.format.line.color.rgb = LINE
        c.plots[0].has_data_labels = True; c.plots[0].data_labels.number_format = '#,##0.0'; c.plots[0].data_labels.number_format_is_linked = False
        c.series[0].format.fill.solid(); c.series[0].format.fill.fore_color.rgb = BAD
        n80 = int((par["cum_share"] < 0.8).sum()) + 1
        d.callout(s, f"The top {min(n80, len(par))} line(s) account for about 80% of adverse variance ({d.amt(par['adverse_amt'].sum())} across these ten). Focus review time here.", BAD)
    else:
        d.text(s, 0.55, 2, 12, 1, "No adverse lines year to date.", 18, False, MUTED)

    # 11 --- material lines
    mat = ytd["material"][:8]
    s = d.slide(f"{k['material']} material adverse lines need attention", "Adverse and above the materiality threshold (rupees or percent). Largest first.")
    if mat:
        rows = [[_wrap(r["gl_name"], 28), r["cost_centre"], d.amt(r["budget"]), d.amt(r["actual"]), (d.amt(-abs(r["variance_abs"]) if r["direction"] == "Adverse" else r["variance_abs"], True), BAD),
                 d.pct(r["variance_pct"], False) if r["variance_pct"] is not None else "n/m", r["flag"]] for r in mat]
        d.table(s, 0.55, 1.75, 12.2, ["Line", "Cost centre", "Budget", "Actual", "Variance", "%", "Pattern"], rows, [3, 1.8, 1.5, 1.5, 1.5, 0.9, 1.3], 12, 0.5, color_cols=(4,))
    else:
        d.text(s, 0.55, 2, 12, 1, "No line breaches the materiality threshold.", 18, False, MUTED)
    d.text(s, 0.55, 6.5, 12.2, 0.4, f"Thresholds: ₹{s_.abs_threshold / 1e5:,.1f} Lacs or {s_.pct_threshold:.0%}. Pattern shows how many consecutive months a line has been adverse.", 11, False, MUTED)


    # 12 --- persistent watch-list
    wl = m.ytd[m.ytd["persistent_adverse"]].sort_values("fav_impact").head(8)
    s = d.slide(f"{int(m.ytd['persistent_adverse'].sum())} lines have been adverse for three months or more", "Persistent adverse lines are unlikely to correct themselves; each needs an owner and a decision.")
    if len(wl):
        rows = [[_wrap(r.gl_name, 30), r.cost_centre, f"{int(r.run_months)} months", d.amt(r.budget), d.amt(r.actual), (d.amt(-abs(r.fav_impact), True), BAD), "Yes" if r.material else "No"] for r in wl.itertuples()]
        d.table(s, 0.55, 1.75, 12.2, ["Line", "Cost centre", "Run", "Budget", "Actual", "YTD impact", "Material"], rows, [3, 1.8, 1.2, 1.5, 1.5, 1.6, 1], 12, 0.5, color_cols=(5,))
        d.callout(s, f"Together these lines cost {d.amt(abs(wl['fav_impact'].sum()))} against budget year to date. If the run continues the gap widens each month.", BAD)
    else:
        d.text(s, 0.55, 2, 12, 1, "No line has been adverse for three consecutive months.", 18, False, MUTED)

    # 13 --- commentary
    s = d.slide(f"What moved in {s_.period:%B %Y}", "Month commentary generated from the figures. It describes size and pattern; it does not assert causes.")
    items = mtd["commentary"]
    y = 1.8
    for it in items[:6]:
        col = BAD if it["kind"] == "adverse" else GOOD if it["kind"] == "favourable" else MUTED
        d.rect(s, 0.55, y + 0.05, 0.09, 0.62, col)
        d.text(s, 0.8, y, 11.9, 0.8, _wrap(it["text"], 260), 13, False, INK)
        y += 0.85
    if not items:
        d.text(s, 0.55, 2, 12, 1, "No notable movements this month.", 18, False, MUTED)

    # 7 ---- outlook
    if fc and fc.get("available"):
        fk = fc["kpi"]
        s = d.slide(f"Full-year estimate {d.amt(fk['fye'])}, {d.amt(abs(fk['abs']))} {'above' if fk['abs'] > 0 else 'below'} budget ({d.pct(fk['pct'])})" if fk["basis"] == "net result"
                    else f"Full-year estimate {d.amt(fk['fye'])} against a budget of {d.amt(fk['fy_budget'])}",
                    f"{s_.method} method, {fc['n_actual']} months of actuals. Monthly {fk['basis']}.")
        ch = fc["chart"]
        labels = [x["label"] for x in ch["budget"]]
        n_a = len(ch["actual"])
        sc = SH[d.unit][1]
        cd = CategoryChartData(); cd.categories = labels
        cd.add_series("Budget", [x["v"] / sc for x in ch["budget"]])
        cd.add_series("Actual", [x["v"] / sc for x in ch["actual"]] + [None] * (len(labels) - n_a))
        cd.add_series("Forecast", [None] * n_a + [x["v"] / sc for x in ch["forecast"]] + [None] * (len(labels) - n_a - len(ch["forecast"])))
        gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.55), Inches(1.7), Inches(7.6), Inches(4.55), cd)
        c = gf.chart; d.style_chart(c, True)
        c.value_axis.major_gridlines.format.line.color.rgb = LINE
        for ser, col in zip(c.series, (MUTED, d.accent, VIOLET)):
            ser.format.line.color.rgb, ser.format.line.width, ser.smooth = col, Pt(2.5), False
            ser.marker.format.fill.solid(); ser.marker.format.fill.fore_color.rgb = col
        c.series[2].format.line.dash_style = 4  # dash
        d.kpi(s, 8.45, 1.75, 4.3, "Full-year budget", d.amt(fk["fy_budget"]))
        d.kpi(s, 8.45, 3.2, 4.3, "Remaining months forecast", d.amt(fk["remaining"]),
              f"Year to date {d.amt(fk['ytd_actual'])}" + (f" · {fk['overrides']} manual override(s)" if fk["overrides"] else ""))
        bt = {r["method"]: r for r in (fc.get("backtest") or [])}
        mt = [[r["method"], (d.amt(r["fye"])), d.pct(r["fye_vs_budget_pct"]), (f"{bt[r['method']]['group_mape'] * 100:.1f}%" if r["method"] in bt and bt[r["method"]].get("group_mape") is not None else "n/a")]
              for r in fc["methods"][:5]]
        d.table(s, 8.45, 4.7, 4.3, ["Method", "FYE", "vs bud.", "Error*"], mt, [1.4, 1.2, 0.8, 0.8], 9.5, 0.32)
        d.text(s, 8.45, 6.72, 4.3, 0.3, "*Back-test error (MAPE) at group level.", 9, False, MUTED)
        gap_m = [(a_["label"], a_["v"] - b_["v"]) for a_, b_ in zip(ch["forecast"], ch["budget"][n_a:])]
        tot_gap = sum(g for _, g in gap_m)
        d.callout(s, f"Remaining {len(gap_m)} months are forecast {d.amt(abs(tot_gap))} {'above' if tot_gap >= 0 else 'below'} their budget; "
                     f"{d.amt(fk['ytd_actual'] - sum(x['v'] for x in ch['budget'][:n_a]), True)} of the full-year gap is already banked year to date.", w=7.6)

        # 8 ---- how sure are we: range across methods
        ms_ = fc["methods"]
        fyes = [r["fye"] for r in ms_]
        s = d.slide(f"Estimate range across methods: {d.amt(min(fyes))} to {d.amt(max(fyes))}", "Same actuals, different assumptions about the remaining months. The spread is the forecasting risk.")
        cd = CategoryChartData(); cd.categories = [r["method"] for r in ms_]
        cd.add_series("Full-year estimate", [x / sc_ for x in fyes]); cd.add_series("Full-year budget", [r["fy_budget"] / sc_ for r in ms_])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.7), Inches(7.6), Inches(4.55), cd)
        c = gf.chart; d.style_chart(c, True); c.plots[0].gap_width = 60; c.value_axis.major_gridlines.format.line.color.rgb = LINE
        c.value_axis.minimum_scale = 0
        for ser, col in zip(c.series, (d.accent, MUTED)):
            ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
        c.plots[0].has_data_labels = True; c.plots[0].data_labels.number_format = '#,##0'; c.plots[0].data_labels.number_format_is_linked = False; c.plots[0].data_labels.font.size = Pt(9)
        bt2 = {r["method"]: r for r in (fc.get("backtest") or [])}
        rows = [[r["method"], d.pct(r["fye_vs_budget_pct"]), (f"{bt2[r['method']]['group_mape'] * 100:.1f}%" if r["method"] in bt2 and bt2[r["method"]].get("group_mape") is not None else "n/a"),
                 ("Most accurate" if bt2.get(r["method"], {}).get("best") else "")] for r in ms_]
        d.table(s, 8.4, 1.75, 4.4, ["Method", "vs budget", "Back-test", ""], rows, [1.5, 1, 1, 1.4], 10, 0.42)
        spread = max(fyes) - min(fyes)
        in_use = next((r for r in ms_ if r["method"] == s_.method), None)
        direction_all = all(r["fye"] > r["fy_budget"] for r in ms_) or all(r["fye"] < r["fy_budget"] for r in ms_)
        d.callout(s, f"Spread of {d.amt(spread)} ({spread / abs(fc['kpi']['fy_budget']) * 100:.0f}% of budget). " +
                     ("Every method points the same way against budget, so the direction is robust; only the size is uncertain." if direction_all else "Methods disagree on whether the year lands above or below budget; treat the direction as uncertain."), VIOLET)
    else:
        s = d.slide("Full-year outlook", "")
        d.text(s, 0.55, 2, 12, 1, (m.forecast_msg or "The forecast needs at least two months of actuals in the fiscal year."), 18, False, MUTED)

    # 8 ---- FY+1
    if fy1 and fy1.get("available"):
        tt = fy1["total"]
        s = d.slide(f"Proposed {fy1['fy1_label']} budget: {d.amt(tt['fy1'])}, {d.pct(tt['growth'])} on this year's estimate",
                    f"Scenario '{fy1['active']}'. Base is the current-year full-year estimate, not this year's budget. {tt['basis'].capitalize()} basis.")
        rv = fy1["review"]["Account group"]
        rows = [[r["account_group"], d.amt(r["ly_actual"]), d.amt(r["cy_budget"]), d.amt(r["cy_fye"]), d.amt(r["fy1_annual"]), d.pct(r["growth_vs_fye_pct"])] for r in rv]
        rows.append([("Total (net result)" if tt["basis"] == "net result" else "Total"), "", "", d.amt(tt["cy_fye"]), d.amt(tt["fy1"]), d.pct(tt["growth"])])
        d.table(s, 0.55, 1.75, 7.6, ["Account group", "Last year", "CY budget", "CY estimate", "FY+1", "Growth"], rows, [1.6, 1.2, 1.2, 1.3, 1.2, 0.9], 11, 0.42)
        a = fy1["assumptions"]
        d.text(s, 0.55, 4.5, 7.6, 0.35, "Key assumptions", 14, True, NAVY)
        d.text(s, 0.55, 4.85, 7.6, 1.6, [f"Inflation {a['inflation']:.1f}%  ·  Salary increment {a['salary_increment']:.1f}%",
                                          f"Revenue growth {a['revenue_growth']:.1f}%  ·  Volume growth {a['volume_growth']:.1f}%",
                                          f"FX {a['fx_rate_base']:.2f} to {a['fx_rate_new']:.2f}"], 13, False, INK)
        scn_ = fy1["scenario_cmp"]
        if scn_:
            d.text(s, 8.5, 1.75, 4.3, 0.35, "Scenarios compared (net result)", 14, True, NAVY)
            rows = [[r["scenario"], d.amt(r["net_result"]), d.pct(r["net_vs_cy_fye_pct"])] for r in scn_[:5]]
            d.table(s, 8.5, 2.15, 4.3, ["Scenario", "Net result", "vs CY est."], rows, [1.5, 1.6, 1.1], 11, 0.4)
        gr = fy1.get("guardrails") or []
        if gr:
            d.text(s, 8.5, 4.5, 4.3, 0.35, "Points to review", 14, True, NAVY)
            d.text(s, 8.5, 4.85, 4.3, 2, ["•  " + _wrap(g["message"], 80) for g in gr[:4]], 11.5, False, INK)
    else:
        s = d.slide("Next-year budget proposal", "")
        d.text(s, 0.55, 2, 12, 1, "The FY+1 build needs the full-year estimate. See the forecast notes.", 18, False, MUTED)


    if fy1 and fy1.get("available"):
        # 16 --- FY+1 shape: by group, and monthly phasing
        rv = fy1["review"]["Account group"]
        s = d.slide("FY+1 in context: last year, this year's estimate and next year's proposal", f"By account group, ₹ {SH[d.unit][0] or 'rupees'}, absolute amounts. Monthly phasing of the proposal on the right.")
        cd = CategoryChartData(); cd.categories = [r["account_group"] for r in rv]
        cd.add_series("Last year", [abs(r["ly_actual"] or 0) / sc_ for r in rv]); cd.add_series("This year (estimate)", [abs(r["cy_fye"] or 0) / sc_ for r in rv]); cd.add_series("FY+1 proposal", [abs(r["fy1_annual"] or 0) / sc_ for r in rv])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.7), Inches(6.2), Inches(4.55), cd)
        c = gf.chart; d.style_chart(c, True); c.plots[0].gap_width = 60; c.value_axis.major_gridlines.format.line.color.rgb = LINE
        for ser, col in zip(c.series, (LINE, MUTED, d.accent)):
            ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
        grp = {(r["cost_centre"], r["gl_code"]): r["account_group"] for r in fy1["lines"]}
        mlab = fy1["month_labels"]
        rev_m, cost_m = [0.0] * 12, [0.0] * 12
        for r in fy1["monthly"]:
            g_ = grp.get((r["cost_centre"], r["gl_code"]))
            for i, lab in enumerate(mlab):
                v_ = r.get(lab)
                if v_ is None or g_ is None:
                    continue
                if g_ == "Revenue":
                    rev_m[i] += v_
                else:
                    cost_m[i] += v_
        cd = CategoryChartData(); cd.categories = [x.split("-")[0] for x in mlab]
        cd.add_series("Revenue", [x / sc_ for x in rev_m]); cd.add_series("Costs", [x / sc_ for x in cost_m])
        if net:
            cd.add_series("Net result", [(a_ - b2) / sc_ for a_, b2 in zip(rev_m, cost_m)])
        gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(6.9), Inches(1.7), Inches(5.85), Inches(4.55), cd)
        c = gf.chart; d.style_chart(c, True); c.value_axis.major_gridlines.format.line.color.rgb = LINE
        for ser, col in zip(c.series, (d.accent, BAD, GOOD)):
            ser.format.line.color.rgb, ser.format.line.width, ser.smooth = col, Pt(2.25), False
            ser.marker.format.fill.solid(); ser.marker.format.fill.fore_color.rgb = col
        gmax = max(rv, key=lambda r: abs(r["growth_vs_fye_pct"] or 0))
        d.callout(s, f"Fastest-growing group: {gmax['account_group']} at {d.pct(gmax['growth_vs_fye_pct'])} on this year's estimate. "
                     + (lambda pr, pc: f"Phasing peaks in {pr} for revenue" + (" and costs." if pr == pc else f" and {pc} for costs."))(mlab[max(range(12), key=lambda i: rev_m[i])].split('-')[0], mlab[max(range(12), key=lambda i: cost_m[i])].split('-')[0]))

        # 17 --- scenarios
        sc2 = fy1["scenario_cmp"]
        s = d.slide("FY+1 scenarios: what the answer depends on", "Revenue, costs and net result for each saved scenario. Change assumptions in the FY+1 tab to add more.")
        if sc2:
            cd = CategoryChartData(); cd.categories = [r["scenario"] for r in sc2]
            cd.add_series("Revenue", [r["Revenue"] / sc_ for r in sc2])
            cd.add_series("Costs", [(r["COGS"] + r["OpEx"] + r["Other"]) / sc_ for r in sc2])
            cd.add_series("Net result", [r["net_result"] / sc_ for r in sc2])
            gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.7), Inches(7.4), Inches(4.55), cd)
            c = gf.chart; d.style_chart(c, True); c.plots[0].gap_width = 60; c.value_axis.major_gridlines.format.line.color.rgb = LINE
            c.plots[0].has_data_labels = True; c.plots[0].data_labels.number_format = '#,##0'; c.plots[0].data_labels.number_format_is_linked = False; c.plots[0].data_labels.font.size = Pt(9)
            for ser, col in zip(c.series, (d.accent, BAD, GOOD)):
                ser.format.fill.solid(); ser.format.fill.fore_color.rgb = col
            rows = [[r["scenario"], d.amt(r["net_result"]), d.pct(r["net_vs_cy_fye_pct"])] for r in sc2]
            d.table(s, 8.2, 1.75, 4.6, ["Scenario", "Net result", "vs this year"], rows, [1.5, 1.6, 1.2], 11, 0.42)
            gr = fy1.get("guardrails") or []
            d.text(s, 8.2, 3.6, 4.6, 0.35, "Guard-rails raised", 14, True, NAVY)
            d.text(s, 8.2, 3.95, 4.6, 2.3, ["•  " + _wrap(g["message"], 90) for g in gr[:5]] or ["•  None."], 11.5, False, INK)
            nets = [r["net_result"] for r in sc2]
            d.callout(s, f"Net result ranges from {d.amt(min(nets))} to {d.amt(max(nets))}, a swing of {d.amt(max(nets) - min(nets))} between scenarios. The board is choosing a range, not a point.", VIOLET)

    # 18 --- risks, data quality and audit
    s = d.slide("Numbers in this pack were independently re-computed" + ("" if not asum["failed"] else ", with exceptions"),
                "Each headline figure was recalculated from the accepted ledger rows with separate code and compared with the app.")
    d.kpi(s, 0.55, 1.75, 2.9, "Checks passed", f"{asum['passed']} of {asum['passed'] + asum['failed']}", "", GOOD if not asum["failed"] else BAD)
    d.kpi(s, 3.65, 1.75, 2.9, "Checks that disagree", str(asum["failed"]), "", GOOD if not asum["failed"] else BAD)
    files = A.fingerprints(ws)
    rows = [[f["kind"].capitalize(), _wrap(f["file"], 32), f"{f['rows_in']:,}" if f["rows_in"] is not None else "", f"{f['accepted']:,}" if f["accepted"] is not None else "", str(f["rejected"] or 0), f["sha256"][:10]] for f in files]
    d.table(s, 0.55, 3.35, 7.4, ["Input", "File", "Rows", "Accepted", "Rejected", "Fingerprint"], rows, [1.1, 2.6, 0.8, 1, 0.9, 1.3], 10, 0.36)
    d.text(s, 8.3, 1.75, 4.5, 0.35, "Data quality and limits", 14, True, NAVY)
    notes = list(ytd.get("notes") or [])
    st = ytd.get("strip") or {}
    if st.get("rejected"):
        notes.append(f"{st['rejected']} input row(s) were rejected and are listed in the error report.")
    if st.get("no_season"):
        notes.append(f"{st['no_season']} line(s) have no last-year seasonality basis; a flat profile is used.")
    if st.get("phantom"):
        notes.append(f"{st['phantom']} GL code(s) appear in actuals with no budget.")
    if not m.has_ly:
        notes.append("No last-year file loaded: year-on-year figures are not shown.")
    bad = [c for c in ctl if c["status"] == "FAIL"]
    notes += [f"Audit exception: {c['check']}." for c in bad[:3]]
    d.text(s, 8.3, 2.15, 4.5, 4.5, ["•  " + _wrap(n_, 150) for n_ in notes] or ["No exceptions noted."], 12, False, INK)

    # 19 --- appendix
    s = d.slide("Appendix: basis of preparation", "")
    pts = ["Sign convention: amounts are stored as positive magnitudes with an account group. Revenue above budget is favourable; COGS, OpEx and Other above budget are adverse.",
           "Net result: when a selection mixes Revenue and costs, totals are Revenue less costs. A cost-only selection shows cost magnitudes.",
           "Variance % is variance divided by the absolute budget; where budget is zero it is shown as n/m.",
           f"Materiality: an adverse variance of at least ₹{s_.abs_threshold / 1e5:,.1f} Lacs or {s_.pct_threshold:.0%}. Differences within 0.5% of budget count as on target.",
           f"Fiscal year starts in month {s_.fy_start_month}. Year to date runs from the start of the fiscal year to {s_.period:%B %Y}.",
           f"Full-year estimate: year-to-date actual plus a forecast of the remaining months ({s_.method}); manual overrides replace the line estimate.",
           "FY+1 budget: built from the current-year full-year estimate with line drivers and assumptions; monthly phasing re-adds exactly to the annual figure.",
           "Audit: the checks recompute budget, actual, variance, bridge, forecast and FY+1 totals directly from the ledger rows and compare them with the app. The detailed workbook and activity log are available from the Audit tab."]
    d.text(s, 0.55, 1.45, 12.2, 5.4, ["•  " + p for p in pts], 13.5, False, INK)

    import io
    buf = io.BytesIO()
    d.prs.save(buf)
    return buf.getvalue()
