"""Financial statements, variance analysis and ratios."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfo_system.engine import SUBTOTALS
from cfo_system.ratios import RATIO_DEFS, ratio_table, ratio_trend
from cfo_system.variance import account_variance, top_variances, waterfall_steps
from ui import theme
from ui.common import M, money, show_chart, show_table, unit_label, want_charts, want_numbers


def render(world, review):
    fm = world.fm
    theme.hero("Financial Statements & Analysis", f"{fm.company}  |  Statutory-style statements built from the trial balance", [unit_label()])
    periods = list(fm.periods)
    p = st.selectbox("Reporting period", periods, index=len(periods) - 1, format_func=lambda d: f"{d:%B %Y}", key="fs_period")
    t1, t2, t3, t4, t5 = st.tabs(["Profit & loss", "Balance sheet", "Cash flow", "Budget variance", "Ratios"])
    with t1:
        basis = st.radio("Basis", ["YTD", "Month"], horizontal=True, key="pl_basis")
        df = fm.income_statement(p, basis)
        if want_numbers():
            show_table(df, pct_cols=("Var %", "YoY %"), colour_cols=("Variance",), bold_idx=tuple(SUBTOTALS), height="auto")
        if want_charts():
            a, b = st.columns(2)
            with a:
                base = df["Actual"]
                labels = ["Revenue", "Cost of sales", "Total operating expenses", "Depreciation & amortisation", "Finance costs", "Income tax", "Net profit"]
                vals = [base["Revenue"], -base["Cost of sales"], -base["Total operating expenses"], -base["Depreciation & amortisation"], -base["Finance costs"] + base["Other income"], -base["Income tax"], 0]
                meas = ["absolute"] + ["relative"] * 5 + ["total"]
                fig = go.Figure(go.Waterfall(x=labels, y=vals, measure=meas, increasing=dict(marker=dict(color=theme.GREEN)), decreasing=dict(marker=dict(color=theme.RED)), totals=dict(marker=dict(color=theme.NAVY2)),
                                             connector=dict(line=dict(color="#B0BCCB"))))
                fig.update_xaxes(tickangle=-20)
                show_chart(theme.style_fig(fig, 360, "Revenue to net profit"), "fs_wf")
            with b:
                t = fm.is_trend().T.tail(18)
                fig = go.Figure()
                fig.add_bar(x=t.index.strftime("%b-%y"), y=t["Revenue"], name="Revenue", marker_color=theme.NAVY2)
                fig.add_scatter(x=t.index.strftime("%b-%y"), y=t["EBITDA"], name="EBITDA", line=dict(color=theme.GOLD, width=3))
                show_chart(theme.style_fig(fig, 360, "Revenue and EBITDA trend"), "fs_tr")
    with t2:
        bs = fm.balance_sheet(p)
        tot = fm.bs_totals(p)
        rows = []
        for sec in ["Non-current assets", "Current assets", "Equity", "Non-current liabilities", "Current liabilities"]:
            part = bs[bs["Section"] == sec]
            for r in part.itertuples():
                rows.append((r.Line, r.Amount, sec))
            rows.append((f"Total {sec.lower()}", tot.get(sec, part["Amount"].sum()), sec))
            if sec == "Current assets":
                rows.append(("TOTAL ASSETS", tot["Total assets"], ""))
            if sec == "Current liabilities":
                rows.append(("TOTAL EQUITY & LIABILITIES", tot["Total equity & liabilities"], ""))
        d = pd.DataFrame(rows, columns=["Line", "Amount", "Section"]).set_index("Line")[["Amount"]]
        if want_numbers():
            show_table(d, bold_idx=tuple(i for i in d.index if i.startswith(("Total", "TOTAL"))), height="auto")
        st.caption(f"Balance check (assets - equity & liabilities): {tot['Difference']:,.3f}")
        if want_charts():
            a, b = st.columns(2)
            with a:
                fig = go.Figure(go.Bar(x=["Non-current assets", "Current assets"], y=[tot["Non-current assets"], tot["Current assets"]], marker_color=[theme.NAVY2, theme.SERIES[1]]))
                show_chart(theme.style_fig(fig, 300, "Asset structure"), "fs_a")
            with b:
                fig = go.Figure(go.Bar(x=["Equity", "Non-current liabilities", "Current liabilities"], y=[tot["Equity"], tot["Non-current liabilities"], tot["Current liabilities"]], marker_color=[theme.GREEN, theme.GOLD, theme.RED]))
                show_chart(theme.style_fig(fig, 300, "Funding structure"), "fs_l")
    with t3:
        scope = st.radio("Period covered", ["Financial year to date", "Month"], horizontal=True, key="cf_scope")
        per = fm.period_range_ytd(p) if scope.startswith("Fin") else [p]
        cf = fm.cashflow(per)
        if want_numbers():
            show_table(cf, bold_idx=tuple(i for i in cf.index if i.startswith(("Net cash", "Net change", "Closing"))))
        if want_charts() and len(cf):
            keys = ["Net cash from operating activities", "Net cash from investing activities", "Net cash from financing activities", "Net change in cash"]
            fig = go.Figure(go.Bar(x=[k.replace("Net cash from ", "").replace(" activities", "").capitalize() if k != keys[-1] else "Net change in cash" for k in keys], y=[cf.loc[k, "Amount"] for k in keys],
                                   marker_color=[theme.GREEN if cf.loc[k, "Amount"] >= 0 else theme.RED for k in keys]))
            show_chart(theme.style_fig(fig, 320, "Cash flow summary"), "fs_cf")
    with t4:
        if not fm.has_budget:
            st.info("Upload a budget to see variance analysis.")
        else:
            basis = st.radio("Basis", ["YTD", "Month"], horizontal=True, key="var_basis")
            av = account_variance(fm, p, basis)
            tv = top_variances(av, 10).set_index("Name")[["Actual", "Budget", "Variance", "Var %"]]
            a, b = st.columns([1.3, 1])
            with a:
                if want_charts():
                    ws = waterfall_steps(fm, p, basis)
                    bud_np = fm.bud_vals(p, basis)
                    fig = go.Figure(go.Waterfall(x=["Budget net profit"] + list(ws["Line"]) + ["Actual net profit"], measure=["absolute"] + ["relative"] * len(ws) + ["total"],
                                                 y=[__import__("cfo_system.engine", fromlist=["build_is"]).build_is(bud_np)["Net profit"]] + list(ws["Impact"]) + [0],
                                                 increasing=dict(marker=dict(color=theme.GREEN)), decreasing=dict(marker=dict(color=theme.RED)), totals=dict(marker=dict(color=theme.NAVY2))))
                    fig.update_xaxes(tickangle=-30)
                    show_chart(theme.style_fig(fig, 400, "Net profit bridge: budget to actual"), "fs_bridge")
            with b:
                if want_numbers():
                    st.caption("Largest account variances (positive = favourable)")
                    show_table(tv, pct_cols=("Var %",), colour_cols=("Variance",))
    with t5:
        rt = ratio_table(fm, p)
        if want_numbers():
            show_table(rt.set_index("Ratio")[["Category", "Value", "Unit", "Prior year", "Status", "Guide"]], raw_cols=("Value", "Prior year"), dec2=("Value", "Prior year"), status_col="Status", scale=False)
        if want_charts():
            names = st.multiselect("Ratio trend", list(RATIO_DEFS), default=["Current ratio", "Net debt / EBITDA", "Receivable days (DSO)"], key="rt_sel")
            if names:
                tr = ratio_trend(fm, names).tail(18)
                fig = go.Figure()
                for i, n in enumerate(names):
                    fig.add_scatter(x=tr.index.strftime("%b-%y"), y=tr[n], name=n, mode="lines+markers", line=dict(color=theme.SERIES[i % 8], width=2.5))
                show_chart(theme.style_fig(fig, 340, "Ratio trend"), "fs_rt")
