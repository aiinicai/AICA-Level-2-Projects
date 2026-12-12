"""PDF report (ReportLab, A4 landscape): the comparison on screen, its bridge, trend and data quality.

Charts are PNGs drawn with matplotlib (``exports/static_charts.py``); tables are
native PDF text. Every page carries a confidentiality footer and page number.
"""

from __future__ import annotations

import io
from typing import Optional

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from xml.sax.saxutils import escape

from core.charts import AMBER, BG, GRID, INK, MUTED, NAVY, TEAL
from core.fmt import inr
from core.log import get_logger
from core.report import Report, axis_floor, waterfall_levels
from exports import static_charts as sc

log = get_logger("export.pdf")

PAGE = landscape(A4)
MARGIN = 14 * mm
WIDTH = PAGE[0] - 2 * MARGIN
C_NAVY, C_TEAL, C_AMBER = colors.HexColor(NAVY), colors.HexColor(TEAL), colors.HexColor(AMBER)
C_INK, C_MUTED, C_GRID, C_BG = (colors.HexColor(x) for x in (INK, MUTED, GRID, BG))

_S = {
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=colors.white),
    "band": ParagraphStyle("band", fontName="Helvetica", fontSize=10, leading=13, textColor=colors.white),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=C_NAVY,
                         spaceBefore=4, spaceAfter=6),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9, leading=12, textColor=C_INK),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.5, leading=10, textColor=C_MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=C_INK),
    "cellh": ParagraphStyle("cellh", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white),
    "lbl": ParagraphStyle("lbl", fontName="Helvetica", fontSize=7.5, leading=9, textColor=C_MUTED),
    "val": ParagraphStyle("val", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=C_NAVY),
    "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9, leading=12.5, textColor=C_INK,
                             leftIndent=10, bulletIndent=0, alignment=TA_LEFT),
}


def _p(text, style="body") -> Paragraph:
    return Paragraph(escape(str(text)), _S[style])


def _table(df: pd.DataFrame, widths: Optional[list[float]] = None, right: Optional[list[str]] = None,
           bold_last: bool = False) -> Table:
    right = set(right or [])
    data = [[Paragraph(escape(str(c)), ParagraphStyle("h", parent=_S["cellh"], alignment=2 if c in right else 0))
             for c in df.columns]]
    for _, r in df.iterrows():
        data.append([Paragraph(escape(str(v)), ParagraphStyle(
            "c", parent=_S["cell"], alignment=2 if c in right else 0)) for c, v in r.items()])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), C_NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, C_GRID),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFBFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if bold_last:
        style += [("BACKGROUND", (0, -1), (-1, -1), C_BG), ("LINEABOVE", (0, -1), (-1, -1), 0.8, C_NAVY)]
    t.setStyle(TableStyle(style))
    return t


def _img(png: bytes, width: float = WIDTH, max_h: float = 120 * mm) -> Image:
    im = Image(io.BytesIO(png))
    ratio = im.imageHeight / im.imageWidth
    w = width
    h = w * ratio
    if h > max_h:
        h, w = max_h, max_h / ratio
    im.drawWidth, im.drawHeight = w, h
    im.hAlign = "LEFT"
    return im


def _cards(rep: Report) -> Table:
    cells = [[_p(lbl, "lbl"), Spacer(1, 2), _p(val, "val"), Spacer(1, 2), _p(sub, "small")]
             for lbl, val, sub in rep.cards]
    n = len(cells)
    t = Table([cells], colWidths=[WIDTH / n - 2] * n, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, C_GRID), ("INNERGRID", (0, 0), (-1, -1), 0.6, C_GRID),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEABOVE", (0, 0), (-1, 0), 2.5, C_TEAL),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def _band(rep: Report) -> Table:
    who = f"{rep.company} · " if rep.company else ""
    rows = [[_p(rep.title, "h1")],
            [_p(f"{who}{rep.subtitle} ({rep.grain.lower()})", "band")],
            [_p(f"Filters: {rep.filters_text} · {rep.unit_note} · run {rep.run_at:%d-%b-%Y %H:%M} · "
                f"generated {rep.generated_at:%d-%b-%Y %H:%M}", "band")]]
    t = Table(rows, colWidths=[WIDTH], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C_NAVY),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (0, 0), 12),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 12)]))
    return t


def _key_table(rep: Report) -> pd.DataFrame:
    rows = []
    for _, r in rep.key_rows.iterrows():
        rows.append({"Measure": r["Measure"], "Basis": r["Basis"],
                     f"A · {rep.label_a}": rep.value(r["A"], r["kind"]),
                     f"B · {rep.label_b}": rep.value(r["B"], r["kind"]),
                     "Change": rep.value(r["Change"], r["kind"], signed=True),
                     "Change %": rep.percent(r["Change %"])})
    return pd.DataFrame(rows)


def _footer(rep: Report):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(C_MUTED)
        canvas.drawString(MARGIN, 8 * mm, f"Confidential - generated offline by Payroll Consolidation & Analytics "
                                          f"Studio on {rep.generated_at:%d-%b-%Y %H:%M}"
                                          + (" - contains employee detail" if rep.detail else
                                             " - aggregates only"))
        canvas.drawRightString(PAGE[0] - MARGIN, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def build_pdf(rep: Report) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                            bottomMargin=16 * mm, title=f"{rep.title} - {rep.subtitle}",
                            author="Payroll Consolidation & Analytics Studio", subject="Payroll comparison")
    story: list = [_band(rep), Spacer(1, 8), _cards(rep), Spacer(1, 10)]

    if rep.insights:
        story.append(_p("What changed", "h2"))
        story += [Paragraph(escape(x), _S["bullet"], bulletText="•") for x in rep.insights]
        story.append(Spacer(1, 8))
    kt = _key_table(rep)
    story.append(KeepTogether([_p(f"Key measures: {rep.subtitle}", "h2"),
                               _table(kt, [WIDTH * w for w in (.27, .13, .17, .17, .15, .11)],
                                      right=list(kt.columns[2:])),
                               Spacer(1, 3), _p(rep.unit_note + " Change % is against A.", "small")]))
    if rep.per_head is not None and len(rep.per_head):
        ph = rep.per_head.drop(columns=["field"]).copy()
        for c in ("A", "B"):
            ph[c] = ph[c].map(rs)
        ph["Change"] = rep.per_head["Change"].map(lambda v: rs(v, signed=True))
        ph["Change %"] = rep.per_head["Change %"].map(rep.percent)
        ph = ph.rename(columns={"A": rep.label_a, "B": rep.label_b})
        story += [Spacer(1, 6), _p("Per head per month, in Rs (like for like when the periods differ in length)",
                                   "h2"),
                  _table(ph, [WIDTH * w for w in (.4, .17, .17, .15, .11)], right=list(ph.columns[1:]))]

    # bridge
    br = rep.bridge
    if br is not None:
        story += [PageBreak(), _p(f"Variance bridge: {br.measure_label}, {rep.bridge_title}", "h2")]
        lv = waterfall_levels(br)
        amounts = [br.start] + [s.amount for s in br.steps] + [br.end]
        story.append(_img(sc.waterfall(lv, axis_floor(br), rep.unit, "", amounts, size=(11, 3.9)),
                          max_h=88 * mm))
        t = br.table()
        t["Amount"] = [rep.amount(v, signed=0 < i < len(t) - 2) if t["Step"].iloc[i] != "Residual"
                       else f"{v:,.2f}" for i, v in enumerate(t["Amount"])]
        t["People"] = t["People"].map(lambda x: "" if pd.isna(x) else f"{int(x):,}")
        story += [Spacer(1, 4), _table(t, [WIDTH * w for w in (.27, .15, .08, .5)], right=["Amount", "People"],
                                       bold_last=True),
                  Spacer(1, 3),
                  _p(("Bridge closes: residual 0. " if br.closes else "Bridge does NOT close - check the data. ")
                     + rep.unit_note + (" " + rep.bridge_note if rep.bridge_note else ""), "small")]

    # by dimension
    if len(rep.by_dim):
        story += [PageBreak(), _p(f"Where the change came from: {rep.dim_measure_label} by {rep.dim_label}", "h2")]
        story.append(_img(sc.change_hbar(rep.by_dim["Value"].astype(str), rep.by_dim["Change"], rep.unit, ""),
                          max_h=80 * mm))
        d = rep.by_dim.copy()
        tb = pd.DataFrame({rep.dim_label: d["Value"].astype(str),
                           rep.label_a: d["A"].map(rep.amount), rep.label_b: d["B"].map(rep.amount),
                           "Change": d["Change"].map(lambda v: rep.amount(v, signed=True)),
                           "Change %": d["Change %"].map(rep.percent),
                           f"HC {rep.label_a}": d["Headcount A"].map(lambda v: f"{v:,.1f}"),
                           f"HC {rep.label_b}": d["Headcount B"].map(lambda v: f"{v:,.1f}")})
        story += [CondPageBreak(60 * mm), Spacer(1, 4),
                  _table(tb, [WIDTH * w for w in (.26, .14, .14, .13, .1, .115, .115)], right=list(tb.columns[1:])),
                  Spacer(1, 3), _p("HC = monthly average headcount. Largest changes first; the rest fold into "
                                   "Others.", "small")]

    # components
    if len(rep.components):
        story.append(PageBreak())
        for grp in ("Earnings", "Deductions"):
            sub = rep.components[rep.components["Group"] == grp]
            if sub.empty:
                continue
            names = [f"{c} *" if ot else c for c, ot in zip(sub["Component"], sub["One-time"])]
            tb = pd.DataFrame({"Component": names, rep.label_a: sub["A"].map(rep.amount),
                               rep.label_b: sub["B"].map(rep.amount),
                               "Change": sub["Change"].map(lambda v: rep.amount(v, signed=True)),
                               "Change %": sub["Change %"].map(rep.percent)})
            story += [CondPageBreak(70 * mm), _p(f"{grp}: {rep.subtitle}", "h2"),
                      _img(sc.paired_hbar(names, sub["A"], sub["B"], rep.label_a, rep.label_b, rep.unit, ""),
                           max_h=85 * mm),
                      Spacer(1, 4),
                      _table(tb, [WIDTH * w for w in (.34, .18, .18, .18, .12)], right=list(tb.columns[1:])),
                      Spacer(1, 8)]
        story.append(_p("* one-time / variable component. A component not in a period's files shows "
                        "'not in file'; its change counts it as 0.", "small"))

    # trend
    if len(rep.trend):
        story += [PageBreak(), _p("Trend by month", "h2")]
        periods = list(rep.trend.index)
        series = {m: rep.trend[m].to_numpy() for m in rep.trend_money[:5]}
        if series:
            story.append(_img(sc.lines(periods, series, rep.unit, "Monthly amounts", size=(11, 3.0)),
                              max_h=85 * mm))
        story.append(_img(sc.lines(periods, {"Headcount": rep.trend["Headcount"].to_numpy()}, None,
                                   "Headcount (distinct IDs)", integer=True, size=(11, 2.3)), max_h=70 * mm))
        story += [CondPageBreak(50 * mm), _table(_trend_table(rep), right=None)]

    # quality and notes
    q = rep.quality
    story += [PageBreak(), _p("Data quality", "h2")]
    qt = pd.DataFrame([
        ("Rows consolidated", f"{int(q['rows']):,}"),
        ("Errors / warnings / info", f"{int(q['errors']):,} / {int(q['warnings']):,} / {int(q['info']):,}"),
        ("Rows without errors", f"{q['clean_share'] * 100:.1f}%" if pd.notna(q["clean_share"]) else ""),
        ("Fields in every month", f"{int(q['fields_every_month']):,} of {int(q['fields']):,}"),
        ("Reconciliation (rows and totals vs source)", "OK" if q["recon_ok"] else "Differences - see workbook"),
    ], columns=["Check", "Result"])
    story += [_table(qt, [WIDTH * .45, WIDTH * .3]), Spacer(1, 10), _p("Notes", "h2")]
    story += [Paragraph(escape(x), _S["bullet"], bulletText="•") for x in rep.notes]
    story += [Spacer(1, 6), _p("Bank account numbers are never included. "
                               + ("This report includes employee IDs and names because employee detail was "
                                  "switched on." if rep.detail else
                                  "This report shows aggregates only (employee detail was off)."), "small")]

    for name, t in rep.detail_tables.items():
        story += [PageBreak(), _p(f"Employee detail: {name}", "h2"), _table(_fmt_detail(rep, t), right=None)]

    doc.build(story, onFirstPage=_footer(rep), onLaterPages=_footer(rep))
    data = buf.getvalue()
    log.info("PDF report built: %d bytes", len(data))
    return data


def _trend_table(rep: Report) -> pd.DataFrame:
    t = rep.trend
    out = pd.DataFrame({"Month": list(t.index)})
    out["Headcount"] = [f"{int(x):,}" for x in t["Headcount"]]
    for c in ("Joiners", "Leavers"):
        out[c] = ["" if pd.isna(x) else f"{int(x):,}" for x in t[c]]
    for c in t.columns[3:]:
        if c in rep.trend_money:
            out[c] = [rep.amount(x) for x in t[c]]
        else:
            out[c] = ["not in file" if pd.isna(x) else f"{x:,.1f}" if x % 1 else f"{x:,.0f}" for x in t[c]]
    return out


def rs(v, signed: bool = False) -> str:
    """Rupees with Indian grouping (per-head values and individual employees are shown in Rs)."""
    if v is None or pd.isna(v):
        return ""
    s = inr(abs(v) if signed else v)
    return (("+" if v > 0 else "-" if v < 0 else "") + s) if signed else s


def _fmt_detail(rep: Report, t: pd.DataFrame) -> pd.DataFrame:
    out = t.copy()
    for c in out.columns:
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].map(lambda v, c=c: rs(v, signed=(c == "Change")))
    return out.fillna("")
