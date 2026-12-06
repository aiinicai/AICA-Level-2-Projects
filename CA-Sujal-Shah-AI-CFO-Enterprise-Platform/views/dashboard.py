"""Executive dashboard."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfo_system.insights import kpis
from cfo_system.variance import monthly_vs_budget
from ui import theme
from ui.common import M, short, show_chart, unit_label, want_charts, want_numbers, show_table

NAVY, NAVY2, BLUE, GOLD, GREEN, RED, AMBER = theme.NAVY, theme.NAVY2, theme.BLUE, theme.GOLD, theme.GREEN, theme.RED, theme.AMBER


def _tone(v, good_hi=True, tol=0.0):
    if v is None or pd.isna(v):
        return ""
    return "good" if (v >= tol if good_hi else v <= tol) else "bad"


def render(world, review):
    fm, bum, p, cur = world.fm, world.bum, world.period, world.currency
    k = kpis(fm, p)
    theme.hero("Executive Dashboard", f"{fm.company}  |  Financial year-to-date to {p:%d %B %Y}  |  Amounts in {cur}",
               [f"{k['fy_months']} months YTD", "vs budget & prior year"])
    mv = monthly_vs_budget(fm).tail(12)
    rep = review.reports
    liq, fc_, perf = rep.get("Liquidity Agent"), rep.get("Forecast & Scenario Agent"), rep.get("Performance Agent")

    def vs(a, b):
        return (a - b) / abs(b) * 100 if b else np.nan

    rv_b = vs(k["revenue_ytd"], k.get("revenue_budget"))
    eb_b = vs(k["ebitda_ytd"], k.get("ebitda_budget"))
    np_b = vs(k["net_profit_ytd"], k.get("net_profit_budget"))
    gm = k["gross_profit_ytd"] / k["revenue_ytd"] * 100
    gm_b = k["gross_profit_budget"] / k["revenue_budget"] * 100 if k.get("revenue_budget") else np.nan
    cash_series = [fm.cash(x) for x in fm.periods[-12:]]
    c = st.columns(6)
    with c[0]: theme.kpi("Revenue YTD", short(k["revenue_ytd"]), f"{rv_b:+.1f}% vs budget" if not pd.isna(rv_b) else "", _tone(rv_b, tol=-2), mv["Revenue"].tolist())
    with c[1]: theme.kpi("Gross margin", f"{gm:.1f}%", f"{gm-gm_b:+.1f} pts vs budget" if not pd.isna(gm_b) else "", _tone(gm - gm_b if not pd.isna(gm_b) else None, tol=-0.5))
    with c[2]: theme.kpi("EBITDA YTD", short(k["ebitda_ytd"]), f"{eb_b:+.1f}% vs budget" if not pd.isna(eb_b) else "", _tone(eb_b, tol=-5), mv["EBITDA"].tolist())
    with c[3]: theme.kpi("Net profit YTD", short(k["net_profit_ytd"]), f"{np_b:+.1f}% vs budget" if not pd.isna(np_b) else "", _tone(np_b, tol=-5), mv["Net profit"].tolist())
    with c[4]: theme.kpi("Cash & bank", short(k["cash"]), f"Net debt {short(k['net_debt'])}", "", cash_series)
    mn = fc_.metrics.get("base_lowest_cash") if fc_ else None
    with c[5]: theme.kpi("13-week cash low", short(mn) if mn is not None else "n/a", f"Policy minimum {short(world.min_cash)}", "good" if (mn is not None and mn >= world.min_cash) else "bad")
    st.write("")
    r = k["ratios"]
    lm = liq.metrics if liq else {}
    c = st.columns(6)
    with c[0]: theme.kpi("Net debt / EBITDA", f"{r['Net debt / EBITDA']:.2f}x", "Covenant max 3.00x", _tone(r["Net debt / EBITDA"], False, 3.0))
    with c[1]: theme.kpi("Current ratio", f"{r['Current ratio']:.2f}x", "Covenant min 1.20x", _tone(r["Current ratio"], True, 1.2))
    with c[2]: theme.kpi("Receivable days", f"{r['Receivable days (DSO)']:.0f} d", "Target 70 / alert 85", "good" if r["Receivable days (DSO)"] <= 70 else "warn" if r["Receivable days (DSO)"] <= 85 else "bad")
    with c[3]: theme.kpi("AR > 90 days overdue", f"{lm.get('ar_over90_pct', float('nan')):.1f}%", "Policy max 10%", "good" if lm.get("ar_over90_pct", 0) <= 10 else "bad")
    with c[4]: theme.kpi("Stock > 180 days", f"{lm.get('inv_over180_pct', float('nan')):.0f}%", "Policy max 25%", "good" if lm.get("inv_over180_pct", 0) <= 25 else "bad")
    reg = review.register()
    red = int((reg["Rating"] == "Red").sum()) if len(reg) else 0
    with c[5]: theme.kpi("Red-rated risks", str(red), f"{int((reg['Rating']=='Amber').sum()) if len(reg) else 0} amber", "good" if red == 0 else "bad")

    if want_charts():
        theme.section("Performance trend")
        a, b = st.columns(2)
        with a:
            fig = go.Figure()
            lab = mv.index.strftime("%b-%y")
            fig.add_bar(x=lab, y=mv["Revenue"], name="Revenue", marker_color=NAVY2)
            if "Budget revenue" in mv:
                fig.add_scatter(x=lab, y=mv["Budget revenue"], name="Budget", mode="lines+markers", line=dict(color=GOLD, width=2.5, dash="dot"))
            show_chart(theme.style_fig(fig, 330, "Monthly revenue vs budget"), "d_rev")
        with b:
            fig = go.Figure()
            fig.add_bar(x=lab, y=mv["EBITDA"], name="EBITDA", marker_color=theme.SERIES[1])
            if "Budget EBITDA" in mv:
                fig.add_scatter(x=lab, y=mv["Budget EBITDA"], name="Budget", mode="lines+markers", line=dict(color=GOLD, width=2.5, dash="dot"))
            show_chart(theme.style_fig(fig, 330, "Monthly EBITDA vs budget"), "d_ebitda")
        if bum is not None:
            theme.section("Business units")
            kt = bum.kpi_table(p, "YTD", True).drop(index="Company")
            a, b, c3 = st.columns([1, 1.2, 1.2])
            with a:
                fig = go.Figure(go.Pie(labels=kt.index, values=kt["Revenue"], hole=.6, marker=dict(colors=theme.SERIES), textinfo="percent"))
                fig.update_layout(annotations=[dict(text=f"<b>{short(kt['Revenue'].sum(), '')}</b><br>revenue", showarrow=False, font=dict(size=12))])
                show_chart(theme.style_fig(fig, 300, "Revenue mix"), "d_mix")
            with b:
                fig = go.Figure(go.Bar(x=kt["EBIT"], y=kt.index, orientation="h", marker_color=[GREEN if v >= 0 else RED for v in kt["EBIT"]], text=[f"{v:,.0f}" for v in kt["EBIT"]], textposition="outside"))
                fig.update_yaxes(autorange="reversed")
                show_chart(theme.style_fig(fig, 300, "EBIT by unit (after shared costs)"), "d_ebit")
            with c3:
                fig = go.Figure(go.Bar(x=kt["Gross margin %"], y=kt.index, orientation="h", marker_color=BLUE, text=[f"{v:.1f}%" for v in kt["Gross margin %"]], textposition="outside"))
                fig.update_yaxes(autorange="reversed"); fig.update_xaxes(ticksuffix="%")
                show_chart(theme.style_fig(fig, 300, "Gross margin by unit"), "d_gm")
        if fc_ is not None and "Scenario summary" in fc_.tables:
            theme.section("Liquidity outlook (13 weeks)")
            from cfo_system.predict import scenario_summary
            a, b = st.columns([1.6, 1])
            with a:
                fig = go.Figure()
                mcp = fc_.metrics.get("_mc", {}).get("percentiles")
                if mcp is not None:
                    fig.add_scatter(x=mcp.index, y=mcp["P95"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
                    fig.add_scatter(x=mcp.index, y=mcp["P5"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(31,95,168,0.15)", name="Base 90% range (Monte Carlo)")
                from cfo_system.predict import forecast_13w, SCENARIOS
                cols = {"Base": NAVY2, "Upside": GREEN, "Downside": AMBER, "Stress": RED}
                for s in SCENARIOS:
                    d = forecast_13w(world.cash_inputs, s)
                    fig.add_scatter(x=d.index, y=d["Closing cash"], name=s.name, mode="lines", line=dict(color=cols[s.name], width=3 if s.name == "Base" else 2, dash=None if s.name == "Base" else "dot"))
                fig.add_hline(y=world.min_cash, line_color=GOLD, line_dash="dash", annotation_text="Minimum cash policy", annotation_position="bottom right")
                show_chart(theme.style_fig(fig, 340, "Closing cash by scenario"), "d_cash")
            with b:
                t = liq.tables.get("Covenant tests") if liq else None
                if t is not None and len(t):
                    fig = go.Figure(go.Bar(x=t["Headroom %"], y=t["Covenant"], orientation="h", marker_color=[GREEN if v >= 10 else AMBER if v >= 0 else RED for v in t["Headroom %"]], text=[f"{v:.0f}%" for v in t["Headroom %"]], textposition="outside"))
                    fig.update_yaxes(autorange="reversed"); fig.update_xaxes(ticksuffix="%")
                    show_chart(theme.style_fig(fig, 340, "Covenant headroom"), "d_cov")
    theme.section("Priority issues identified by the AI agents")
    pr = review.priorities.head(6)
    a, b = st.columns([1.6, 1])
    with a:
        top = [f for f in sorted(review.all_findings(), key=lambda f: -f.score()) if f.severity in ("High", "Medium")][:6]
        st.markdown("".join(theme.finding_card(f) for f in top), unsafe_allow_html=True)
    with b:
        st.markdown('<div class="card"><h4>Cross-agent insights</h4>' + "".join(f"<p style='font-size:.88rem;margin:6px 0'>&bull; {x['insight']}</p>" for x in review.cross) + "</div>", unsafe_allow_html=True)
        st.caption("Open the AI CFO page to ask questions, rerun the agents with a live AI, or see the full risk register.")
