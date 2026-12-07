"""Business-unit financial analysis."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfo_system.engine import SUBTOTALS
from ui import theme
from ui.common import M, money, short, show_chart, show_table, want_charts, want_numbers

SER = theme.SERIES


def render(world, review):
    bum, p = world.bum, world.period
    theme.hero("Business-Unit Analysis", f"{world.fm.company}  |  Segment profitability to {p:%d %B %Y}", ["4 operating units + corporate"])
    if bum is None:
        st.info("Business-unit analysis needs a trial balance with a **Business Unit** column. Switch to the sample company or add that column to your file.")
        return
    c1, c2, c3 = st.columns([1, 1.3, 2])
    basis = c1.radio("Period basis", ["YTD", "Month"], horizontal=True, key="bu_basis")
    alloc = c2.toggle("Allocate corporate costs to units (by revenue)", value=True, key="bu_alloc")
    kt = bum.kpi_table(p, basis, alloc)
    ops = [i for i in kt.index if i != "Company"]

    theme.section("Segment scorecard")
    cols = st.columns(len(ops))
    sa = bum.segment_assets(p)
    for col, nm in zip(cols, ops):
        r = kt.loc[nm]
        tone = "good" if r["EBIT"] > 0 and r["EBIT margin %"] >= 10 else "bad" if r["EBIT"] < 0 else "warn"
        with col:
            theme.kpi(nm, short(r["Revenue"]), f"GM {r['Gross margin %']:.1f}%  |  EBIT {short(r['EBIT'], '')}", tone)
    st.write("")
    if want_numbers():
        show_table(kt, pct_cols=(), raw_cols=("Gross margin %", "EBITDA margin %", "EBIT margin %", "Revenue share %"), colour_cols=("EBIT", "EBITDA"), bold_idx=("Company",))
    if want_charts():
        a, b = st.columns(2)
        with a:
            fig = go.Figure()
            for i, m in enumerate(["Gross profit", "EBITDA", "EBIT"]):
                fig.add_bar(x=ops, y=[kt.loc[o, m] for o in ops], name=m, marker_color=SER[i])
            fig.update_layout(barmode="group")
            show_chart(theme.style_fig(fig, 340, f"Profit by unit ({basis}{', after allocation' if alloc else ', direct'})"), "u_profit")
        with b:
            fig = go.Figure()
            for m, col in (("Gross margin %", SER[0]), ("EBITDA margin %", SER[1]), ("EBIT margin %", SER[2])):
                fig.add_bar(x=ops, y=[kt.loc[o, m] for o in ops], name=m, marker_color=col)
            fig.update_layout(barmode="group"); fig.update_yaxes(ticksuffix="%")
            show_chart(theme.style_fig(fig, 340, "Margins by unit"), "u_margin")

    theme.section("Income statement by business unit")
    t = bum.pl_table(p, basis, alloc)
    if want_numbers():
        show_table(t, bold_idx=tuple(SUBTOTALS), height="auto")
    if bum.budget is not None:
        theme.section("Performance against budget")
        vt = bum.variance_table(p, basis)
        metric = st.selectbox("Metric", ["Revenue", "Gross profit", "EBITDA", "EBIT (operating profit)"], key="bu_metric")
        v = vt[(vt["Metric"] == metric) & (vt["Code"] != "COR")]
        a, b = st.columns([1.2, 1])
        with a:
            if want_charts():
                fig = go.Figure()
                fig.add_bar(x=v["BU"], y=v["Actual"], name="Actual", marker_color=SER[0])
                fig.add_bar(x=v["BU"], y=v["Budget"], name="Budget", marker_color=theme.GOLD)
                fig.update_layout(barmode="group")
                show_chart(theme.style_fig(fig, 320, f"{metric}: actual vs budget (direct, before allocation)"), "u_var")
        with b:
            if want_numbers():
                show_table(v[["BU", "Actual", "Budget", "Variance", "Var %"]].set_index("BU"), pct_cols=("Var %",), colour_cols=("Variance",))

    if want_charts():
        theme.section("Trends")
        a, b = st.columns(2)
        rev = bum.monthly_series("Revenue").drop(columns=[c for c in bum.monthly_series("Revenue").columns if c.startswith("Corporate")]).tail(18)
        with a:
            fig = go.Figure()
            for i, c in enumerate(rev.columns):
                fig.add_bar(x=rev.index.strftime("%b-%y"), y=rev[c], name=c, marker_color=SER[i])
            fig.update_layout(barmode="stack")
            show_chart(theme.style_fig(fig, 340, "Monthly revenue by unit"), "u_trend_rev")
        gp, rv = bum.monthly_series("Gross profit").tail(18), bum.monthly_series("Revenue").tail(18)
        with b:
            fig = go.Figure()
            for i, c in enumerate(rev.columns):
                fig.add_scatter(x=gp.index.strftime("%b-%y"), y=(gp[c] / rv[c] * 100), name=c, mode="lines+markers", line=dict(color=SER[i], width=2.5))
            fig.update_yaxes(ticksuffix="%")
            show_chart(theme.style_fig(fig, 340, "Gross margin % trend by unit"), "u_trend_gm")

    theme.section("Capital employed, returns and working capital")
    roce = bum.roce(p, basis)
    wc = bum.working_capital_by_bu(p)
    a, b = st.columns(2)
    with a:
        st.caption("Return on segment operating assets (annualised EBIT after allocation / receivables + stock + net PPE)")
        show_table(roce, raw_cols=("Return on assets % (annualised)",), colour_cols=("EBIT (allocated)",))
    with b:
        st.caption("Working capital tied up by unit")
        show_table(wc, raw_cols=("DSO (days)",))
    findings = [f for f in review.reports.get("Performance Agent", None).findings if any(t in f.tags for t in ("margin", "segment", "positive"))] if review.reports.get("Performance Agent") else []
    if findings:
        theme.section("What the Performance Agent found")
        st.markdown("".join(theme.finding_card(f) for f in findings[:6]), unsafe_allow_html=True)
