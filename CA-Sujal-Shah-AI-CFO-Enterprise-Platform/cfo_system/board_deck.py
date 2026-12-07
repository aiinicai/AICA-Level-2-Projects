"""Automated board presentation: navy-themed PowerPoint with native (editable) charts, built from the model and the agent review."""
from __future__ import annotations

import io

import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from .insights import kpis
from .predict import SCENARIOS, forecast_13w
from .variance import monthly_vs_budget

NAVY, NAVY2, BLUE, GOLD = RGBColor(0x0A, 0x25, 0x40), RGBColor(0x12, 0x3A, 0x6B), RGBColor(0x1F, 0x5F, 0xA8), RGBColor(0xC9, 0xA2, 0x27)
WHITE, GREY, LIGHT, GREEN, RED, AMBER = RGBColor(255, 255, 255), RGBColor(0x6B, 0x7A, 0x90), RGBColor(0xEA, 0xF1, 0xF9), RGBColor(0x1E, 0x8E, 0x5A), RGBColor(0xC0, 0x39, 0x2B), RGBColor(0xD9, 0x8A, 0x00)
SER = [RGBColor(0x12, 0x3A, 0x6B), RGBColor(0x4C, 0x9B, 0xE8), RGBColor(0xC9, 0xA2, 0x27), RGBColor(0x1B, 0x99, 0x8B), RGBColor(0x8E, 0x6B, 0xBF), RGBColor(0xE0, 0x7A, 0x5F)]
SEV = {"High": RED, "Medium": AMBER, "Low": BLUE, "Info": GREEN, "Red": RED, "Amber": AMBER, "Green": GREEN, "BLOCK": RED, "Review": AMBER, "Clear": GREEN}
W, H = Inches(13.333), Inches(7.5)


def _fmt(v, d=0):
    return "-" if v is None or (isinstance(v, float) and np.isnan(v)) else f"({abs(v):,.{d}f})" if v < 0 else f"{v:,.{d}f}"


def short(v):
    a = abs(v)
    s = f"{a/1e6:,.2f}M" if a >= 1e6 else f"{a/1e3:,.0f}K"
    return f"{'-' if v < 0 else ''}{s}"


class Deck:
    def __init__(self, company, cur, period):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.company, self.cur, self.period = company, cur, period
        self.n = 0

    # ------------------------------------------------------------ primitives
    def text(self, s, txt, x, y, w, h, size=14, bold=False, color=NAVY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, font="Calibri"):
        tb = s.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        lines = txt if isinstance(txt, list) else [txt]
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run(); r.text = line
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, color, font
            if i: p.space_before = Pt(5)
        return tb

    def rect(self, s, x, y, w, h, fill=NAVY, line=None, shape=MSO_SHAPE.RECTANGLE):
        sh = s.shapes.add_shape(shape, x, y, w, h)
        sh.fill.solid(); sh.fill.fore_color.rgb = fill
        if line is None: sh.line.fill.background()
        else: sh.line.color.rgb = line
        sh.shadow.inherit = False
        return sh

    def slide(self, title, subtitle=""):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        self.rect(s, 0, 0, W, Inches(0.95), NAVY)
        self.rect(s, 0, Inches(0.95), W, Inches(0.05), GOLD)
        self.text(s, title, Inches(0.5), Inches(0.12), Inches(10.5), Inches(0.5), 24, True, WHITE)
        if subtitle:
            self.text(s, subtitle, Inches(0.5), Inches(0.55), Inches(11), Inches(0.35), 12, False, RGBColor(0xBB, 0xD3, 0xEE))
        self.text(s, f"{self.company}  |  Board pack  |  {self.period:%B %Y}", Inches(0.5), Inches(7.1), Inches(9), Inches(0.3), 9, False, GREY)
        self.text(s, str(self.n + 1), Inches(12.3), Inches(7.1), Inches(0.6), Inches(0.3), 9, False, GREY, PP_ALIGN.RIGHT)
        return s

    def tile(self, s, x, y, w, h, label, value, sub="", tone=None):
        self.rect(s, x, y, w, h, LIGHT)
        self.rect(s, x, y, Inches(0.07), h, {"good": GREEN, "bad": RED, "warn": AMBER}.get(tone, NAVY2))
        self.text(s, label.upper(), x + Inches(0.15), y + Inches(0.07), w - Inches(0.2), Inches(0.3), 9, True, GREY)
        self.text(s, value, x + Inches(0.15), y + Inches(0.32), w - Inches(0.2), Inches(0.5), 22, True, NAVY)
        if sub:
            self.text(s, sub, x + Inches(0.15), y + h - Inches(0.36), w - Inches(0.2), Inches(0.3), 10, True, {"good": GREEN, "bad": RED, "warn": AMBER}.get(tone, GREY))

    def table(self, s, df, x, y, w, row_h=0.32, widths=None, size=10, bold_rows=(), sev_col=None, num_cols=None, max_rows=14):
        df = df.head(max_rows)
        labels = [str(i) for i in df.index]
        if not pd.api.types.is_integer_dtype(df.index):
            df = df.reset_index(); df.columns = [""] + list(df.columns[1:])
        rows, cols = len(df) + 1, len(df.columns)
        gt = s.shapes.add_table(rows, cols, x, y, w, Inches(row_h * rows))
        t = gt.table
        tot = sum(widths) if widths else cols
        for i, c in enumerate(df.columns):
            t.columns[i].width = int(w * ((widths[i] if widths else 1) / tot))
        for j, c in enumerate(df.columns):
            cell = t.cell(0, j); cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
            cell.text = str(c); p = cell.text_frame.paragraphs[0]
            p.font.size, p.font.bold, p.font.color.rgb, p.font.name = Pt(size), True, WHITE, "Calibri"
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            cell.margin_top = cell.margin_bottom = Inches(0.03)
        for i, (idx, row) in enumerate(df.iterrows(), 1):
            for j, c in enumerate(df.columns):
                v = row[c]
                cell = t.cell(i, j); cell.fill.solid(); cell.fill.fore_color.rgb = LIGHT if i % 2 == 0 else WHITE
                txt = v if isinstance(v, str) else _fmt(v, 1 if (num_cols and c in num_cols and num_cols[c] == 1) else 0) if isinstance(v, (int, float, np.number)) else str(v)
                cell.text = txt; p = cell.text_frame.paragraphs[0]
                p.font.size, p.font.name = Pt(size), "Calibri"
                p.font.bold = labels[i - 1] in bold_rows
                p.font.color.rgb = SEV.get(txt, NAVY) if (sev_col and c == sev_col) else (RED if isinstance(v, (int, float, np.number)) and v < 0 else NAVY)
                if sev_col and c == sev_col: p.font.bold = True
                p.alignment = PP_ALIGN.LEFT if (j == 0 or isinstance(v, str)) else PP_ALIGN.RIGHT
                cell.margin_top = cell.margin_bottom = Inches(0.02)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        return t

    def chart(self, s, kind, cats, series: dict, x, y, w, h, title="", colors=None, legend=True, number_format='#,##0', labels=False):
        cd = CategoryChartData(); cd.categories = list(cats)
        for k, v in series.items():
            cd.add_series(k, [None if (isinstance(a, float) and np.isnan(a)) else float(a) for a in v])
        gf = s.shapes.add_chart(kind, x, y, w, h, cd)
        ch = gf.chart
        ch.has_title = bool(title)
        if title:
            ch.chart_title.text_frame.text = title
            r = ch.chart_title.text_frame.paragraphs[0]; r.font.size, r.font.bold, r.font.color.rgb = Pt(12), True, NAVY
        ch.has_legend = legend and len(series) > 1
        if ch.has_legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
            ch.legend.font.size = Pt(9)
        try:
            ch.value_axis.tick_labels.font.size = Pt(9); ch.value_axis.tick_labels.number_format = number_format; ch.value_axis.tick_labels.number_format_is_linked = False
            ch.value_axis.major_gridlines.format.line.color.rgb = RGBColor(0xE3, 0xE9, 0xF1)
            ch.category_axis.tick_labels.font.size = Pt(9); ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        except Exception:
            pass
        cols = colors or SER
        try:
            for i, se in enumerate(ch.plots[0].series):
                if kind in (XL_CHART_TYPE.LINE_MARKERS, XL_CHART_TYPE.LINE):
                    se.format.line.color.rgb = cols[i % len(cols)]; se.format.line.width = Pt(2.5); se.smooth = False
                else:
                    se.format.fill.solid(); se.format.fill.fore_color.rgb = cols[i % len(cols)]
            if labels:
                pl = ch.plots[0]; pl.has_data_labels = True
                pl.data_labels.font.size = Pt(9); pl.data_labels.number_format = number_format; pl.data_labels.number_format_is_linked = False
        except Exception:
            pass
        return ch

    def notes(self, s, text):
        s.notes_slide.notes_text_frame.text = text

    def bullets(self, s, items, x, y, w, h, size=13):
        tb = s.shapes.add_textbox(x, y, w, h); tf = tb.text_frame; tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            r = p.add_run(); r.text = "▪  " + it
            r.font.size, r.font.color.rgb, r.font.name = Pt(size), NAVY, "Calibri"
            p.space_after = Pt(6)
        return tb


def _clean(txt: str, n=330) -> str:
    t = " ".join(str(txt).replace("**", "").replace("#", "").split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def build_board_deck(world, review, commentary: dict | None = None) -> bytes:
    fm, bum, p, cur = world.fm, world.bum, world.period, world.currency
    k = kpis(fm, p)
    d = Deck(fm.company, cur, p)
    reps = review.reports
    liq, fc_, perf, risk, doc = (reps.get(n) for n in ("Liquidity Agent", "Forecast & Scenario Agent", "Performance Agent", "Risk & Compliance Agent", "Document Intelligence Agent"))
    I = Inches
    # ---- 1 title
    s = d.prs.slides.add_slide(d.prs.slide_layouts[6])
    d.rect(s, 0, 0, W, H, NAVY); d.rect(s, 0, I(5.2), W, I(0.06), GOLD)
    d.text(s, "BOARD OF DIRECTORS", I(0.8), I(1.7), I(10), I(0.4), 14, True, GOLD)
    d.text(s, fm.company, I(0.8), I(2.1), I(11.5), I(1.0), 40, True, WHITE)
    d.text(s, "Financial performance, risk and outlook", I(0.8), I(3.1), I(11), I(0.6), 24, False, RGBColor(0xBB, 0xD3, 0xEE))
    d.text(s, f"Period ended {p:%d %B %Y}   |   Prepared by the AI CFO Platform (five specialist agents + supervisor)", I(0.8), I(5.45), I(11.5), I(0.4), 14, False, WHITE)
    d.text(s, "Figures are computed from the trial balance by a deterministic finance engine; AI is used only to explain them.", I(0.8), I(5.9), I(11.5), I(0.4), 11, False, RGBColor(0x9F, 0xB8, 0xD6))
    # ---- 2 executive summary
    s = d.slide("Executive summary", "Where we stand and what the Board needs to decide")
    rv_b = (k["revenue_ytd"] - k["revenue_budget"]) / k["revenue_budget"] * 100 if k.get("revenue_budget") else None
    eb_b = (k["ebitda_ytd"] - k["ebitda_budget"]) / k["ebitda_budget"] * 100 if k.get("ebitda_budget") else None
    np_b = (k["net_profit_ytd"] - k["net_profit_budget"]) / k["net_profit_budget"] * 100 if k.get("net_profit_budget") else None
    tiles = [("Revenue YTD", short(k["revenue_ytd"]), f"{rv_b:+.1f}% vs budget" if rv_b is not None else "", "bad" if (rv_b or 0) < -2 else "good"),
             ("EBITDA YTD", short(k["ebitda_ytd"]), f"{eb_b:+.1f}% vs budget" if eb_b is not None else "", "bad" if (eb_b or 0) < -5 else "good"),
             ("Net profit YTD", short(k["net_profit_ytd"]), f"{np_b:+.1f}% vs budget" if np_b is not None else "", "bad" if (np_b or 0) < -5 else "good"),
             ("Cash & bank", short(k["cash"]), f"Net debt {short(k['net_debt'])}", None),
             ("13-wk cash low", short(fc_.metrics.get("base_lowest_cash", 0)) if fc_ and fc_.metrics else "n/a", f"Policy min {short(world.min_cash)}", "good" if fc_ and fc_.metrics.get("base_lowest_cash", 0) >= world.min_cash else "bad")]
    for i, t in enumerate(tiles):
        d.tile(s, I(0.5 + i * 2.5), I(1.25), I(2.35), I(1.25), *t)
    summ = _clean((commentary or {}).get("executive_summary") or review.synthesis, 900)
    top = [f for f in sorted(review.all_findings(), key=lambda f: -f.score()) if f.severity == "High"][:5]
    d.text(s, "KEY MESSAGES", I(0.5), I(2.75), I(4), I(0.3), 11, True, GOLD)
    d.bullets(s, [f"{f.title}" for f in top] or ["No high-severity findings."], I(0.5), I(3.05), I(7.4), I(3.8), 13)
    d.rect(s, I(8.2), I(2.75), I(4.65), I(4.1), LIGHT)
    d.text(s, "CROSS-AGENT INSIGHTS", I(8.35), I(2.82), I(4.3), I(0.3), 11, True, GOLD)
    d.bullets(s, [c["insight"] for c in review.cross][:3] or ["-"], I(8.35), I(3.12), I(4.4), I(3.7), 11)
    # ---- 3 financial highlights
    s = d.slide("Financial highlights", f"Year to date ({k['fy_months']} months) versus budget and prior year, {cur}")
    isy = fm.income_statement(p, "YTD")
    rows = ["Revenue", "Gross profit", "Total operating expenses", "EBITDA", "EBIT (operating profit)", "Net profit"]
    tdf = isy.loc[rows, ["Actual", "Budget", "Variance", "Var %", "Prior year", "YoY %"]].copy()
    tdf.index.name = None
    d.table(s, tdf.reset_index().rename(columns={"index": "Line"}).set_index("Line"), I(0.5), I(1.3), I(7.6), 0.42, [2.4, 1.3, 1.3, 1.2, 0.9, 1.3, 0.9], 11, bold_rows=("EBITDA", "Net profit"), num_cols={"Var %": 1, "YoY %": 1})
    mv = monthly_vs_budget(fm).tail(12)
    d.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, mv.index.strftime("%b-%y"), {"Revenue": mv["Revenue"], "Budget": mv.get("Budget revenue", mv["Revenue"])}, I(8.3), I(1.2), I(4.6), I(3.0), "Monthly revenue vs budget", [SER[0], GOLD])
    d.chart(s, XL_CHART_TYPE.LINE_MARKERS, mv.index.strftime("%b-%y"), {"EBITDA": mv["EBITDA"], "Budget": mv.get("Budget EBITDA", mv["EBITDA"])}, I(8.3), I(4.25), I(4.6), I(2.7), "Monthly EBITDA vs budget", [SER[1], GOLD])
    d.text(s, _clean((commentary or {}).get("performance") or (perf.narrative if perf else ""), 520), I(0.5), I(4.55), I(7.6), I(2.4), 12, False, NAVY)
    # ---- 4 BU performance
    if bum is not None:
        kt = bum.kpi_table(p, "YTD", True)
        ops = [i for i in kt.index if i != "Company"]
        s = d.slide("Business-unit performance", "Revenue, margins and EBIT after allocating shared corporate costs by revenue")
        d.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, ops, {"Revenue": [kt.loc[o, "Revenue"] for o in ops], "Gross profit": [kt.loc[o, "Gross profit"] for o in ops], "EBIT": [kt.loc[o, "EBIT"] for o in ops]},
                I(0.5), I(1.2), I(6.3), I(3.4), "Revenue, gross profit and EBIT by unit", [SER[0], SER[1], GOLD])
        t = kt[["Revenue", "Gross margin %", "EBIT", "EBIT margin %", "Revenue share %"]].copy()
        t.index.name = None
        d.table(s, t.round(1), I(7.0), I(1.3), I(5.9), 0.42, [2.6, 1.3, 1.2, 1.2, 1.2, 1.2], 10, bold_rows=("Company",), num_cols={"Gross margin %": 1, "EBIT margin %": 1, "Revenue share %": 1})
        d.text(s, "WHAT THE PERFORMANCE AGENT FOUND", I(0.5), I(4.75), I(6), I(0.3), 11, True, GOLD)
        d.bullets(s, [f.title + " - " + _clean(f.detail, 110) for f in (perf.top(4, "Medium") if perf else [])], I(0.5), I(5.05), I(12.3), I(1.9), 12)
        if bum.budget is not None:
            vt = bum.variance_table(p, "YTD")
            v = vt[(vt["Metric"] == "EBIT (operating profit)") & (vt["Code"] != "COR")]
            s = d.slide("Business units against budget", "EBIT: actual versus budget (direct, before shared-cost allocation)")
            d.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, list(v["BU"]), {"Actual": v["Actual"], "Budget": v["Budget"]}, I(0.5), I(1.2), I(6.5), I(4.0), "EBIT by unit", [SER[0], GOLD])
            vv = vt[vt["Code"] != "COR"].pivot(index="BU", columns="Metric", values="Var %")[["Revenue", "Gross profit", "EBITDA", "EBIT (operating profit)"]]
            vv.index.name = None; vv.columns = ["Revenue %", "Gross profit %", "EBITDA %", "EBIT %"]
            d.table(s, vv.round(1), I(7.2), I(1.4), I(5.7), 0.45, [2.6, 1, 1.2, 1, 1], 11, num_cols={c: 1 for c in vv.columns})
            d.text(s, "Variance to budget in %, positive = favourable. Units with EBIT shortfall greater than 10% require a Board-level explanation (policy POL-06).", I(7.2), I(4.2), I(5.7), I(1.0), 11, False, GREY)
    # ---- cash flow & liquidity
    s = d.slide("Cash flow, liquidity and covenants", "Year-to-date cash flow and bank-covenant compliance")
    cf = fm.cashflow(fm.period_range_ytd(p))
    keys = ["Net cash from operating activities", "Net cash from investing activities", "Net cash from financing activities", "Net change in cash"]
    d.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, ["Operating", "Investing", "Financing", "Net change"], {"Cash flow": [cf.loc[x, "Amount"] for x in keys]}, I(0.5), I(1.2), I(5.6), I(3.2), "Cash flow YTD", [SER[0]], labels=True)
    ct = liq.tables.get("Covenant tests") if liq else None
    if ct is not None and len(ct):
        t = ct[["Covenant", "Actual", "Limit", "Headroom %", "Status"]].set_index("Covenant")
        d.table(s, t.round(2), I(6.4), I(1.3), I(6.5), 0.42, [2.8, 1, 1, 1.1, 1.3], 11, sev_col="Status", num_cols={"Actual": 1, "Limit": 1, "Headroom %": 0})
    d.text(s, _clean((commentary or {}).get("liquidity_leverage") or (liq.narrative if liq else ""), 560), I(0.5), I(4.6), I(12.3), I(2.3), 12)
    # ---- working capital
    if world.ar_aging:
        s = d.slide("Working capital", "Receivables ageing, payables and inventory")
        a = world.ar_aging
        d.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, list(a["summary"].index), {"Receivables": a["summary"]["Amount"]}, I(0.5), I(1.2), I(6.0), I(3.1), "Receivables by days past due", [SER[0]], labels=True)
        kk = a["kpi"]
        d.tile(s, I(6.8), I(1.25), I(2.0), I(1.2), "Overdue", f"{kk['overdue_pct']:.0f}%", short(kk["overdue"]), "warn")
        d.tile(s, I(8.95), I(1.25), I(2.0), I(1.2), "Over 90 days", f"{kk['over90_pct']:.1f}%", "Policy max 10%", "bad" if kk["over90_pct"] > 10 else "good")
        iv = world.inv_aging["kpi"] if world.inv_aging else None
        if iv: d.tile(s, I(11.1), I(1.25), I(1.8), I(1.2), "Stock >180d", f"{iv['over180_pct']:.0f}%", "Policy max 25%", "bad" if iv["over180_pct"] > 25 else "good")
        cl = liq.tables.get("Credit-limit utilisation") if liq else None
        if cl is not None:
            t = cl.head(6)[["Total", "Overdue", "Credit Limit", "Utilisation %"]].copy(); t.index.name = None
            d.table(s, t.round(0), I(6.8), I(2.75), I(6.1), 0.38, [2.6, 1.1, 1.1, 1.1, 1.1], 10, num_cols={"Utilisation %": 0})
        d.bullets(s, [f.title for f in (liq.top(4, "Medium") if liq else [])], I(0.5), I(4.55), I(6.0), I(2.4), 11)
    # ---- 13-week cash
    if world.cash_inputs is not None:
        inp = world.cash_inputs
        s = d.slide("Cash outlook: 13-week forecast and scenarios", "Direct-method weekly forecast; Base, Upside, Downside and Stress")
        res = {sc.name: forecast_13w(inp, sc) for sc in SCENARIOS}
        cats = [x.strftime("%d-%b") for x in res["Base"].index]
        series = {n: list(r["Closing cash"]) for n, r in res.items()}
        series["Minimum cash"] = [inp.min_cash] * len(cats)
        d.chart(s, XL_CHART_TYPE.LINE_MARKERS, cats, series, I(0.5), I(1.2), I(7.4), I(4.0), "Closing cash by scenario", [SER[0], GREEN, AMBER, RED, GOLD])
        sm = fc_.tables["Scenario summary"][["Net cash flow (13w)", "Lowest cash", "Peak funding need", "Facility headroom left"]].copy(); sm.index.name = None
        d.table(s, sm.round(0), I(8.1), I(1.3), I(4.8), 0.5, [1.3, 1.5, 1.2, 1.4, 1.5], 10)
        d.text(s, f"Undrawn facility headroom assumed: {short(inp.facility_limit - inp.drawn)}.  Monte Carlo ({fc_.metrics.get('_mc', {}).get('n', 0):,} paths): probability cash falls below the minimum = {fc_.metrics.get('p_below_min', 0)*100:.0f}%; exhausting the facility = {fc_.metrics.get('p_facility_breach', 0)*100:.1f}%.",
               I(8.1), I(4.1), I(4.8), I(1.4), 11, False, NAVY)
        d.bullets(s, [f.title for f in fc_.top(3, "Medium")], I(0.5), I(5.35), I(12.3), I(1.6), 12)
        # predictive
        mdl = world.delay_model
        if mdl is not None:
            s = d.slide("Predictive analytics: who will pay late", f"Payment-delay model - AUC {mdl.metrics['auc']:.2f} on {mdl.metrics['test_n']} unseen invoices")
            cs = mdl.cust_stats.sort_values("Recent days late (EWMA)", ascending=False).head(8)
            d.chart(s, XL_CHART_TYPE.BAR_CLUSTERED, list(cs.index)[::-1], {"Recent avg days late": list(cs["Recent days late (EWMA)"])[::-1]}, I(0.5), I(1.2), I(6.0), I(4.6), "Average days late (recent, weighted)", [SER[0]], labels=True)
            ol = fc_.tables["Open invoices - late-payment risk"].head(8)[["Customer", "Amount", "P(>30d late)", "Risk"]].set_index("Customer")
            ol["P(>30d late)"] = (ol["P(>30d late)"] * 100).round(0)
            ol = ol.rename(columns={"P(>30d late)": "P(>30d late) %"})
            d.table(s, ol, I(6.8), I(1.3), I(6.1), 0.42, [2.6, 1.2, 1.3, 1.0], 10, sev_col="Risk")
            d.text(s, "Logistic regression on 1,100+ settled invoices (customer payment record, terms, size, season, unit). Probabilities rank collection effort; they are not guarantees.", I(6.8), I(5.0), I(6.1), I(0.9), 10, False, GREY)
    # ---- risk register
    reg = review.register()
    s = d.slide("Risk register", "Findings from all agents consolidated and rated (likelihood x impact)")
    if len(reg):
        t = reg.head(9)[["Risk", "Category", "Score", "Rating", "Owner"]].copy()
        t["Risk"] = t["Risk"].map(lambda x: _clean(x, 80)); t.index.name = None
        d.table(s, t, I(0.5), I(1.25), I(12.4), 0.52, [6, 1.6, 0.8, 1, 2.2], 11, sev_col="Rating", max_rows=9)
    # ---- document controls
    if doc is not None and "Document register" in doc.tables:
        s = d.slide("Payment controls: document intelligence", "OCR-read supplier invoices checked against vendor master, VAT, authority limits and duplicates")
        dr = doc.tables["Document register"][["Vendor", "Invoice no", "Total", "Status"]].set_index("Vendor")
        d.table(s, dr, I(0.5), I(1.3), I(6.6), 0.42, [2.8, 1.8, 1.2, 1.0], 11, sev_col="Status")
        ex = doc.tables["Exceptions"]
        d.bullets(s, [f"{r.Vendor}: {_clean(r.Finding, 120)}" for r in ex[ex["Severity"] == "High"].head(5).itertuples()], I(7.3), I(1.3), I(5.6), I(4.5), 11)
        d.text(s, f"{doc.metrics.get('blocked', 0)} invoice(s) worth {short(doc.metrics.get('amount_blocked', 0))} should not be paid until cleared.", I(0.5), I(5.2), I(12), I(0.5), 13, True, RED)
    # ---- actions
    s = d.slide("Recommended actions", "Prioritised by severity and exposure; owners to report back at the next Board meeting")
    pr = review.priorities.head(9)[["Severity", "Issue", "Action", "Owner"]].copy()
    pr["Issue"] = pr["Issue"].map(lambda x: _clean(x, 70)); pr["Action"] = pr["Action"].map(lambda x: _clean(x, 90)); pr.index.name = None
    d.table(s, pr, I(0.5), I(1.25), I(12.4), 0.55, [0.9, 3.8, 4.3, 1.8], 10, sev_col="Severity", max_rows=9)
    # ---- policy & method
    s = d.slide("Policy references and methodology")
    cites = sorted({c for f in review.all_findings() for c in f.citations})
    d.text(s, "POLICY CLAUSES APPLIED (RAG)", I(0.5), I(1.2), I(6), I(0.3), 11, True, GOLD)
    d.bullets(s, cites[:12] or ["-"], I(0.5), I(1.5), I(6.2), I(5.3), 11)
    d.text(s, "METHOD AND LIMITATIONS", I(7.0), I(1.2), I(6), I(0.3), 11, True, GOLD)
    d.bullets(s, ["All figures are calculated from the uploaded trial balance, budget and sub-ledgers by a deterministic finance engine and reconcile to the ledger.",
                  "Five specialist agents analyse independently; a supervisor routes work, cross-checks and consolidates. AI language models only draft explanations from aggregated results.",
                  "Policy thresholds are read from the approved policy documents; tests change when the policy changes.",
                  "13-week forecast excludes VAT and assumes the facility limit stated; Monte Carlo and the delay model are statistical estimates.",
                  "OCR output is verified by validation rules; low-confidence reads must be checked against the source document."], I(7.0), I(1.5), I(5.9), I(5.3), 11)
    buf = io.BytesIO(); d.prs.save(buf)
    return buf.getvalue()
