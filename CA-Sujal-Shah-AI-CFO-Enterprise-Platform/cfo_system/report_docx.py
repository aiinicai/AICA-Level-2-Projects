"""Automated management report (Word) with charts, tables, risk register and policy citations."""
from __future__ import annotations

import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from .insights import kpis
from .predict import SCENARIOS, forecast_13w
from .variance import monthly_vs_budget

NAVY, GOLD = "#0A2540", "#C9A227"
PAL = ["#123A6B", "#4C9BE8", "#C9A227", "#1B998B", "#8E6BBF"]


def _shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hex_.lstrip("#")); tcPr.append(sh)


def _fig(fig) -> io.BytesIO:
    b = io.BytesIO(); fig.savefig(b, format="png", dpi=170, bbox_inches="tight"); plt.close(fig); b.seek(0); return b


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=10, fontweight="bold", color=NAVY)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#E3E9F1"); ax.set_axisbelow(True); ax.tick_params(labelsize=8)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e6:.1f}M" if abs(v) >= 1e6 else f"{v/1e3:.0f}K"))


def _table(doc, df, widths=None, sev_col=None, size=8.5):
    t = doc.add_table(rows=1, cols=len(df.columns)); t.style = "Table Grid"; t.autofit = False; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, c in enumerate(df.columns):
        cell = t.rows[0].cells[j]; cell.text = ""; r = cell.paragraphs[0].add_run(str(c)); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = RGBColor(255, 255, 255); _shade(cell, NAVY)
    for i, (_, row) in enumerate(df.iterrows()):
        cells = t.add_row().cells
        for j, c in enumerate(df.columns):
            v = row[c]
            txt = v if isinstance(v, str) else "-" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:,.1f}" if isinstance(v, (float, np.floating)) and abs(v) < 1000 else f"{v:,.0f}" if isinstance(v, (int, float, np.number)) else str(v)
            cells[j].text = ""; p = cells[j].paragraphs[0]; r = p.add_run(txt); r.font.size = Pt(size)
            if not isinstance(v, str): p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if sev_col and c == sev_col:
                r.bold = True; r.font.color.rgb = RGBColor(*{"High": (192, 57, 43), "Red": (192, 57, 43), "BLOCK": (192, 57, 43), "Medium": (217, 138, 0), "Amber": (217, 138, 0), "Review": (217, 138, 0)}.get(txt, (30, 142, 90)))
            if i % 2: _shade(cells[j], "#EAF1F9")
    if widths:
        for row in t.rows:
            for j, w in enumerate(widths): row.cells[j].width = Inches(w)
    doc.add_paragraph()
    return t


def _clean(t):
    return " ".join(str(t).replace("**", "").replace("###", "").split())


def build_management_report(world, review, commentary: dict | None = None) -> bytes:
    fm, bum, p, cur = world.fm, world.bum, world.period, world.currency
    k = kpis(fm, p)
    reps = review.reports
    doc = Document()
    sec = doc.sections[0]; sec.left_margin = sec.right_margin = Inches(0.9); sec.top_margin = sec.bottom_margin = Inches(0.8)
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
    for name, size in (("Heading 1", 16), ("Heading 2", 12.5)):
        h = doc.styles[name]; h.font.name = "Calibri"; h.font.size = Pt(size); h.font.bold = True; h.font.color.rgb = RGBColor(0x0A, 0x25, 0x40)
    # cover
    for _ in range(5): doc.add_paragraph()
    pr = doc.add_paragraph(); r = pr.add_run("MANAGEMENT REPORT"); r.font.size = Pt(13); r.bold = True; r.font.color.rgb = RGBColor(0xC9, 0xA2, 0x27)
    pr = doc.add_paragraph(); r = pr.add_run(fm.company); r.font.size = Pt(30); r.bold = True; r.font.color.rgb = RGBColor(0x0A, 0x25, 0x40)
    pr = doc.add_paragraph(); r = pr.add_run(f"Financial performance, risks and outlook\nPeriod ended {p:%d %B %Y}"); r.font.size = Pt(14); r.font.color.rgb = RGBColor(0x12, 0x3A, 0x6B)
    pr = doc.add_paragraph(); r = pr.add_run("Prepared by the AI CFO Platform: five specialist agents coordinated by a supervisor. Figures are computed by a deterministic finance engine from the trial balance, budget and sub-ledgers."); r.font.size = Pt(9); r.italic = True
    doc.add_page_break()
    # 1 summary
    doc.add_heading("1. Executive summary", 1)
    hl = next((l for l in review.synthesis.splitlines() if "Headline" in l), "")
    doc.add_paragraph(_clean((commentary or {}).get("executive_summary") or hl or review.synthesis)[:900])
    kt = [("Revenue YTD", k["revenue_ytd"], k.get("revenue_budget")), ("EBITDA YTD", k["ebitda_ytd"], k.get("ebitda_budget")), ("Net profit YTD", k["net_profit_ytd"], k.get("net_profit_budget"))]
    _table(doc, pd.DataFrame([{"Measure": a, f"Actual ({cur})": b, f"Budget ({cur})": c, "Variance %": ((b - c) / abs(c) * 100) if c else np.nan} for a, b, c in kt] +
                             [{"Measure": "Cash & bank", f"Actual ({cur})": k["cash"], f"Budget ({cur})": np.nan, "Variance %": np.nan}, {"Measure": "Net debt", f"Actual ({cur})": k["net_debt"], f"Budget ({cur})": np.nan, "Variance %": np.nan}]), [2, 1.5, 1.5, 1.2])
    doc.add_heading("Key issues for the Board", 2)
    for f in [f for f in sorted(review.all_findings(), key=lambda f: -f.score()) if f.severity == "High"][:6]:
        doc.add_paragraph(f"{f.title}. {f.detail}", style="List Bullet")
    if review.cross:
        doc.add_heading("Cross-agent insights", 2)
        for c in review.cross: doc.add_paragraph(c["insight"], style="List Bullet")
    # 2 performance
    doc.add_heading("2. Financial performance", 1)
    mv = monthly_vs_budget(fm).tail(12)
    fig, ax = plt.subplots(figsize=(7.2, 2.7)); x = np.arange(len(mv))
    ax.bar(x, mv["Revenue"], color=PAL[0], label="Revenue"); 
    if "Budget revenue" in mv: ax.plot(x, mv["Budget revenue"], color=GOLD, marker="o", lw=2, label="Budget")
    ax.set_xticks(x); ax.set_xticklabels(mv.index.strftime("%b-%y"), rotation=0, fontsize=7); ax.legend(fontsize=8, frameon=False); _style(ax, "Monthly revenue vs budget")
    doc.add_picture(_fig(fig), width=Inches(6.4))
    isy = fm.income_statement(p, "YTD")
    t = isy.loc[["Revenue", "Gross profit", "Total operating expenses", "EBITDA", "EBIT (operating profit)", "Net profit"], ["Actual", "Budget", "Variance", "Var %", "Prior year", "YoY %"]].reset_index().rename(columns={"index": "Line"})
    _table(doc, t, [2.1, 1, 1, 1, .8, 1, .8])
    doc.add_paragraph(_clean((commentary or {}).get("performance") or reps["Performance Agent"].narrative))
    # 3 BU
    if bum is not None:
        doc.add_heading("3. Business-unit analysis", 1)
        kt_ = bum.kpi_table(p, "YTD", True); ops = [i for i in kt_.index if i != "Company"]
        fig, ax = plt.subplots(figsize=(7.2, 2.8)); x = np.arange(len(ops)); w = .27
        for i, (m, c) in enumerate((("Revenue", PAL[0]), ("Gross profit", PAL[1]), ("EBIT", GOLD))):
            ax.bar(x + (i - 1) * w, [kt_.loc[o, m] for o in ops], w, label=m, color=c)
        ax.set_xticks(x); ax.set_xticklabels(ops, fontsize=8); ax.axhline(0, color="#888", lw=.6); ax.legend(fontsize=8, frameon=False); _style(ax, "Revenue, gross profit and EBIT by business unit (after shared-cost allocation)")
        doc.add_picture(_fig(fig), width=Inches(6.4))
        t = kt_[["Revenue", "Gross margin %", "EBIT", "EBIT margin %", "Revenue share %"]].reset_index().rename(columns={"index": "Business unit"})
        _table(doc, t, [2.2, 1.1, 1, 1, 1, 1])
        for f in reps["Performance Agent"].top(5, "Medium"): doc.add_paragraph(f"{f.title}. {f.detail}", style="List Bullet")
    # 4 liquidity
    doc.add_heading("4. Liquidity, covenants and cash outlook", 1)
    liq, fc_ = reps.get("Liquidity Agent"), reps.get("Forecast & Scenario Agent")
    ct = liq.tables.get("Covenant tests") if liq else None
    if ct is not None and len(ct): _table(doc, ct[["Covenant", "Actual", "Limit", "Headroom %", "Status"]], [2.4, 1, 1, 1.1, 1.2], sev_col="Status")
    if world.cash_inputs is not None:
        inp = world.cash_inputs
        fig, ax = plt.subplots(figsize=(7.2, 3))
        for s, c in zip(SCENARIOS, (PAL[0], "#1E8E5A", "#D98A00", "#C0392B")):
            d_ = forecast_13w(inp, s); ax.plot(d_.index, d_["Closing cash"], label=s.name, color=c, lw=2.2 if s.name == "Base" else 1.6, ls="-" if s.name == "Base" else "--")
        ax.axhline(inp.min_cash, color=GOLD, ls=":", lw=1.6, label="Minimum cash"); ax.legend(fontsize=8, frameon=False, ncol=5); _style(ax, "13-week closing cash by scenario")
        fig.autofmt_xdate(); doc.add_picture(_fig(fig), width=Inches(6.4))
        sm = fc_.tables["Scenario summary"][["Net cash flow (13w)", "Closing cash week 13", "Lowest cash", "Peak funding need", "Facility headroom left"]].reset_index()
        _table(doc, sm, [1, 1.2, 1.2, 1.1, 1.1, 1.2])
        doc.add_paragraph(f"Monte Carlo ({fc_.metrics['_mc']['n']:,} paths): probability of cash below the {cur} {inp.min_cash:,.0f} minimum within 13 weeks = {fc_.metrics['p_below_min']*100:.0f}%; probability of exhausting the facility = {fc_.metrics['p_facility_breach']*100:.1f}%.")
    doc.add_paragraph(_clean((commentary or {}).get("liquidity_leverage") or (liq.narrative if liq else "")))
    # 5 working capital
    doc.add_heading("5. Working capital and credit risk", 1)
    if world.ar_aging:
        a = world.ar_aging["summary"]
        fig, ax = plt.subplots(figsize=(7.2, 2.5)); ax.bar(a.index, a["Amount"], color=["#1E8E5A", "#6FA8DC", "#D98A00", "#E07A5F", "#C0392B", "#7B241C"][:len(a)]); _style(ax, "Receivables by days past due")
        doc.add_picture(_fig(fig), width=Inches(6.0))
    for f in (liq.top(6, "Medium") if liq else []): doc.add_paragraph(f"{f.title}. {f.detail} {' '.join(f.citations)}", style="List Bullet")
    # 6 risk register
    doc.add_heading("6. Risk register", 1)
    reg = review.register()
    if len(reg): _table(doc, reg.head(12)[["Risk", "Category", "Score", "Rating", "Owner"]], [3.3, 1, .6, .7, 1.4], sev_col="Rating")
    # 7 documents
    docr = reps.get("Document Intelligence Agent")
    if docr is not None and "Document register" in docr.tables:
        doc.add_heading("7. Payment controls (OCR document review)", 1)
        _table(doc, docr.tables["Document register"][["Vendor", "Invoice no", "Total", "Status"]], [2.4, 1.6, 1.1, 1], sev_col="Status")
        ex = docr.tables["Exceptions"]
        for r_ in ex[ex["Severity"] == "High"].itertuples(): doc.add_paragraph(f"{r_.Vendor}: {r_.Finding} {r_.Policy}", style="List Bullet")
    # 8 actions
    doc.add_heading("8. Recommended actions", 1)
    pr_ = review.priorities.head(10)[["Severity", "Issue", "Action", "Owner"]]
    _table(doc, pr_, [.7, 2.4, 2.6, 1.2], sev_col="Severity", size=8)
    # appendix
    doc.add_heading("Appendix: policy references and method", 1)
    for c in sorted({c for f in review.all_findings() for c in f.citations}): doc.add_paragraph(c, style="List Bullet")
    doc.add_paragraph("Method: all numbers come from a deterministic finance engine (trial balance to statements, BU analytics, ageing, forecasts). Agents apply thresholds read from the approved policy documents (retrieval-augmented). Language models, where used, only draft narrative from aggregated results. Forecasts exclude VAT and are statistical estimates; OCR extractions should be verified against source documents.")
    b = io.BytesIO(); doc.save(b)
    return b.getvalue()
