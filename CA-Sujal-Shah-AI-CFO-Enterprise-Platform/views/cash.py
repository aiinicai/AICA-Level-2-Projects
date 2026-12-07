"""Cash-flow scenarios and predictive analytics."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfo_system.predict import SCENARIOS, Scenario, forecast_13w, monte_carlo, scenario_summary, score_open_ar
from ui import theme
from ui.common import M, money, short, show_chart, show_table, want_charts, want_numbers

COL = {"Base": theme.NAVY2, "Upside": theme.GREEN, "Downside": theme.AMBER, "Stress": theme.RED, "Custom": theme.GOLD}


def render(world, review):
    theme.hero("Cash Flow Scenarios & Predictive Analytics", f"{world.fm.company}  |  13-week direct cash forecast from {world.period:%d %b %Y}", ["Scenarios", "Monte Carlo", "Payment-delay model"])
    inp = world.cash_inputs
    if inp is None:
        st.info("Predictive analytics needs a business-unit trial balance, AR/AP sub-ledgers and payment history. Switch to the sample company or upload those files.")
        return
    t1, t2, t3, t4, t5 = st.tabs(["13-week forecast", "Scenario comparison", "What-if simulator", "Monte Carlo risk", "Payment-delay model"])
    summ, res = scenario_summary(inp)
    with t1:
        sel = st.selectbox("Scenario", [s.name for s in SCENARIOS], key="cf_sc")
        d = res[sel]
        st.caption(next(s.description for s in SCENARIOS if s.name == sel))
        c = st.columns(5)
        r = summ.loc[sel]
        with c[0]: theme.kpi("Opening cash", short(inp.opening_cash), f"as at {inp.asof:%d %b %Y}")
        with c[1]: theme.kpi("13-week net cash flow", short(r["Net cash flow (13w)"]), "", "good" if r["Net cash flow (13w)"] >= 0 else "bad")
        with c[2]: theme.kpi("Closing cash (wk 13)", short(r["Closing cash week 13"]), "", "good" if r["Closing cash week 13"] >= inp.min_cash else "bad")
        with c[3]: theme.kpi("Lowest cash", short(r["Lowest cash"]), f"week ending {pd.Timestamp(r['Lowest in week ending']):%d %b}", "good" if r["Lowest cash"] >= inp.min_cash else "bad")
        with c[4]: theme.kpi("Peak funding need", short(r["Peak funding need"]), f"headroom {short(inp.facility_limit - inp.drawn)}", "good" if not r["Facility breached"] else "bad")
        if want_charts():
            a, b = st.columns([1.5, 1])
            with a:
                fig = go.Figure()
                fig.add_bar(x=d.index, y=d["Total receipts"], name="Receipts", marker_color=theme.GREEN)
                fig.add_bar(x=d.index, y=d["Total payments"], name="Payments", marker_color=theme.RED)
                fig.add_scatter(x=d.index, y=d["Closing cash"], name="Closing cash", mode="lines+markers", line=dict(color=theme.NAVY, width=3))
                fig.add_hline(y=inp.min_cash, line_color=theme.GOLD, line_dash="dash", annotation_text="Minimum cash")
                fig.update_layout(barmode="relative")
                show_chart(theme.style_fig(fig, 380, "Weekly receipts, payments and closing cash"), "c_wk")
            with b:
                pay = d[[c for c in d.columns if c in ("Suppliers - opening payables", "Suppliers - new purchases", "Direct costs (service & fleet)", "Payroll", "Other operating expenses", "Opening accruals settled", "Loan instalments", "Interest", "Capex")]].sum().abs()
                rec = d[["Collections - opening receivables", "Collections - new sales"]].sum()
                fig = go.Figure(go.Pie(labels=list(rec.index) + list(pay.index), values=list(rec.values) + list(pay.values), hole=.55, marker=dict(colors=theme.SERIES * 2), textinfo="percent"))
                show_chart(theme.style_fig(fig, 380, "Where the cash comes from and goes"), "c_mix")
        if want_numbers():
            show = d.drop(columns=["Minimum cash policy", "Cash vs minimum", "Facility headroom after funding"]).T
            show.columns = [x.strftime("%d %b") for x in show.columns]
            show["13-week total"] = [d[i].sum() if i in d.columns and i not in ("Opening cash", "Closing cash", "Funding needed") else np.nan for i in show.index]
            show_table(show, bold_idx=("Total receipts", "Total payments", "Net cash flow", "Closing cash"), height="auto")
        st.caption("Assumptions: receipts of open invoices follow each customer's recent payment behaviour; new sales follow the seasonal revenue forecast and each unit's collection lag; "
                   "payments use supplier due dates, payroll on the 25th, loan instalments and interest at month end. Amounts exclude VAT. Facility limit is an assumption (editable in Data & Settings).")
    with t2:
        if want_numbers():
            st_ = summ.drop(columns=["Lowest in week ending", "Facility breached"])
            show_table(st_.T, raw_cols=(), bold_idx=("Closing cash week 13", "Lowest cash"), height="auto")
        if want_charts():
            fig = go.Figure()
            for n, d in res.items():
                fig.add_scatter(x=d.index, y=d["Closing cash"], name=n, mode="lines+markers", line=dict(color=COL[n], width=3 if n == "Base" else 2))
            fig.add_hline(y=inp.min_cash, line_color=theme.GOLD, line_dash="dash", annotation_text="Minimum cash policy")
            fig.add_hline(y=-(inp.facility_limit - inp.drawn) + inp.min_cash, line_color=theme.RED, line_dash="dot", annotation_text="Facility exhausted below this line")
            show_chart(theme.style_fig(fig, 400, "Closing cash under each scenario"), "c_sc")
        st.markdown("".join(f'<div class="finding Info"><span class="ti">{s.name}</span> &mdash; {s.description}</div>' for s in SCENARIOS), unsafe_allow_html=True)
    with t3:
        st.markdown("Build your own scenario and compare it with the base case.")
        a, b, c = st.columns(3)
        rev = a.slider("Revenue vs forecast (%)", -30, 20, -10, key="wi_rev")
        dly = b.slider("Customers pay slower by (days)", -10, 60, 20, key="wi_dly")
        cost = c.slider("Cost of sales / opex inflation (%)", 0, 10, 2, key="wi_cost")
        a, b, c = st.columns(3)
        intr = a.slider("Interest rate increase (pts)", 0.0, 5.0, 1.0, 0.5, key="wi_int")
        capex = b.number_input(f"Unplanned capex (OMR)", 0, 3_000_000, 250_000, 25_000, key="wi_capex")
        cap_wk = c.slider("Capex in week", 1, 13, 6, key="wi_capwk")
        slow_extra = st.checkbox("Rated-C customers pay a further 30 days later", value=False, key="wi_slow")
        sc = Scenario("Custom", revenue_mult=1 + rev / 100, delay_add_days=dly, slow_extra_days=30 if slow_extra else 0, cost_mult=1 + cost / 100, interest_add=intr / 100,
                      capex_extra=[(inp.asof + pd.Timedelta(days=7 * cap_wk - 3), capex)] if capex else [], over90_prob=max(0.2, 0.5 - dly / 100))
        d = forecast_13w(inp, sc)
        base = res["Base"]
        c = st.columns(4)
        with c[0]: theme.kpi("Closing cash wk 13", short(d["Closing cash"].iloc[-1]), f"{short(d['Closing cash'].iloc[-1] - base['Closing cash'].iloc[-1])} vs base", "good" if d["Closing cash"].iloc[-1] >= base["Closing cash"].iloc[-1] else "bad")
        with c[1]: theme.kpi("Lowest cash", short(d["Closing cash"].min()), f"policy {short(inp.min_cash)}", "good" if d["Closing cash"].min() >= inp.min_cash else "bad")
        with c[2]: theme.kpi("Peak funding need", short(d["Funding needed"].max()), f"headroom {short(inp.facility_limit - inp.drawn)}", "good" if d["Funding needed"].max() <= inp.facility_limit - inp.drawn else "bad")
        with c[3]: theme.kpi("Weeks below minimum", str(int((d["Closing cash"] < inp.min_cash).sum())), "of 13", "good" if (d["Closing cash"] < inp.min_cash).sum() == 0 else "bad")
        fig = go.Figure()
        fig.add_scatter(x=base.index, y=base["Closing cash"], name="Base", line=dict(color=theme.NAVY2, width=2.5))
        fig.add_scatter(x=d.index, y=d["Closing cash"], name="Your scenario", line=dict(color=theme.GOLD, width=3))
        fig.add_hline(y=inp.min_cash, line_color=theme.RED, line_dash="dash", annotation_text="Minimum cash")
        show_chart(theme.style_fig(fig, 360, "Your scenario vs base"), "c_wi")
    with t4:
        n = st.select_slider("Simulations", [300, 800, 1500, 3000], value=800, key="mc_n")
        scn = st.selectbox("Simulate around scenario", [s.name for s in SCENARIOS], key="mc_sc")
        mc = _mc(inp, next(s for s in SCENARIOS if s.name == scn), n)
        c = st.columns(4)
        with c[0]: theme.kpi("P(cash below minimum)", f"{mc['p_below_min']*100:.0f}%", "within 13 weeks", "good" if mc["p_below_min"] < 0.1 else "warn" if mc["p_below_min"] < 0.3 else "bad")
        with c[1]: theme.kpi("P(facility exhausted)", f"{mc['p_facility_breach']*100:.1f}%", "", "good" if mc["p_facility_breach"] < 0.02 else "bad")
        with c[2]: theme.kpi("Lowest cash (5th pct)", short(mc["lowest_cash_p5"]), f"median {short(mc['lowest_cash_p50'])}")
        with c[3]: theme.kpi("Cash at risk (wk 13)", short(mc["cash_at_risk_95"]), "median minus 5th percentile")
        pc = mc["percentiles"]
        fig = go.Figure()
        for lo, hi, a_ in (("P5", "P95", .12), ("P25", "P75", .25)):
            fig.add_scatter(x=pc.index, y=pc[hi], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
            fig.add_scatter(x=pc.index, y=pc[lo], mode="lines", line=dict(width=0), fill="tonexty", fillcolor=f"rgba(18,58,107,{a_})", name=f"{lo}-{hi}")
        fig.add_scatter(x=pc.index, y=pc["P50"], name="Median", line=dict(color=theme.NAVY, width=3))
        fig.add_hline(y=inp.min_cash, line_color=theme.GOLD, line_dash="dash", annotation_text="Minimum cash")
        show_chart(theme.style_fig(fig, 380, f"{n:,} simulated cash paths - {scn} scenario"), "c_mc")
        st.caption("Each path randomly shifts every customer's payment timing (macro + customer-specific noise from their history), revenue by unit (common + unit-specific shock) and costs.")
        paths = mc["paths"]
        fig = go.Figure(go.Histogram(x=paths.min(axis=1), nbinsx=40, marker_color=theme.NAVY2))
        fig.add_vline(x=inp.min_cash, line_color=theme.GOLD, line_dash="dash", annotation_text="Minimum cash")
        show_chart(theme.style_fig(fig, 280, "Distribution of the lowest cash balance in the 13 weeks"), "c_hist")
    with t5:
        mdl = world.delay_model
        if mdl is None:
            st.info("Upload payment history to train the delay model.")
        else:
            m = mdl.metrics
            c = st.columns(4)
            with c[0]: theme.kpi("Hold-out AUC", f"{m['auc']:.2f}", "ability to rank late payers", "good" if m["auc"] > .75 else "warn")
            with c[1]: theme.kpi("Accuracy", f"{m['accuracy']*100:.0f}%", f"{m['test_n']} unseen invoices")
            with c[2]: theme.kpi("MAE: model vs naive", f"{m['mae_model_days']:.1f} d", f"customer-average {m['mae_customer_mean_days']:.1f} d | global {m['mae_global_mean_days']:.1f} d")
            with c[3]: theme.kpi("Training data", f"{m['train_n']+m['test_n']:,}", "settled invoices")
            st.caption("Logistic regression predicts the probability an invoice is paid more than 30 days late (features: terms, size, the customer's prior payment record, season, unit); ridge regression predicts days late. "
                       "Trained on the first 70% of invoices in time order, tested on the last 30%. Behaviour features use only information available before each invoice.")
            a, b = st.columns(2)
            with a:
                scored = score_open_ar(mdl, inp.ar, inp.asof)
                st.markdown("**Open invoices most likely to be paid late**")
                show_table(scored[["Customer", "BU", "Amount", "Days past due", "P(>30d late)", "Expected days late", "Risk"]].head(12).set_index("Customer"), raw_cols=("Days past due", "Expected days late"), dec2=("P(>30d late)",), status_col="Risk", height="auto")
            with b:
                cs = mdl.cust_stats.sort_values("Recent days late (EWMA)", ascending=False)
                fig = go.Figure(go.Bar(y=cs.index[:12], x=cs["Recent days late (EWMA)"][:12], orientation="h", marker_color=theme.NAVY2))
                fig.update_yaxes(autorange="reversed")
                show_chart(theme.style_fig(fig, 380, "Recent average days late by customer"), "c_cust")
            bt = review.reports["Forecast & Scenario Agent"].tables.get("Revenue forecast backtest")
            if bt is not None and len(bt):
                st.markdown("**Revenue forecast back-test** (rolling origin, 3 months ahead)")
                show_table(bt.set_index("Origin"), raw_cols=("MAPE model %", "MAPE naive %"), dec2=("MAPE model %", "MAPE naive %"), scale=False, height="auto")


@st.cache_data(show_spinner="Running Monte Carlo simulation ...")
def _mc_cached(_inp, scn_name, n, key):
    sc = next(s for s in SCENARIOS if s.name == scn_name)
    return monte_carlo(_inp, sc, n)


def _mc(inp, sc, n):
    return _mc_cached(inp, sc.name, n, (str(inp.asof), round(inp.opening_cash), len(inp.ar)))
