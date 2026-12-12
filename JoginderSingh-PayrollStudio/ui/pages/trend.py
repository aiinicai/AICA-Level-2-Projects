"""Dashboard page: Trend - measures over months, quarters, half-years or financial years."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import charts
from core.analytics.compare import GRAINS
from core.analytics.dashboard import JOINERS, LEAVERS, amount_measures, is_additive, key_measures
from core.analytics.filters import filter_dimensions
from core.analytics.summaries import HEADCOUNT
from core.analytics.trend import PER_HEAD, dimension_trend, growth, trend_table
from core.fmt import inr
from core.models import MeasureGroup
from ui.dash import chart, filter_bar, get_result, unit_note
from ui.state import get_ws
from ui.theme import hero

VIEWS = ["Amounts", "Per head", "Change vs previous %"]


def render() -> None:
    """Render the Trend page."""
    ws = get_ws()
    hero("Trend",
         "How the numbers moved over time within the period range: totals, per-head values and growth, "
         "and which departments (or any dimension) drove them.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return
    money_ms = [f.id for f in res.measures() if f.group != MeasureGroup.ATTENDANCE]
    default = [m for m in amount_measures(res, key_measures(res, v.profile))][:3] or money_ms[:2]

    c1, c2, c3 = st.columns([1.2, 3, 1.6])
    grain = c1.selectbox("Grain", GRAINS, key="tr_grain")
    picked = c2.multiselect("Measures (up to 5)", money_ms, default=default, format_func=res.label,
                            max_selections=5, key="tr_meas")
    view = c3.radio("Show", VIEWS, key="tr_view", horizontal=False)
    if not picked:
        st.info("Pick at least one measure.")
        return
    tt = trend_table(res, v.data, picked, v.periods, grain)
    if tt.empty:
        st.warning("No months in the range.")
        return
    labels = list(tt.index)
    if grain != "Month" and any(n < max(tt["Months"]) for n in tt["Months"]):
        st.caption("Some groups have fewer months than others; compare per-head values for like-for-like.")

    if view == "Amounts":
        series = {res.label(m): tt[m] for m in picked}
        fig = charts.multi_line(labels, series, v.unit, f"{grain}ly amounts" if grain != "Financial year"
                                else "Financial-year amounts")
    elif view == "Per head":
        series = {res.label(m) + " per head per month": tt[m + PER_HEAD] for m in picked}
        fig = charts.multi_line(labels, series, "Rs", "Per head per month (Rs)")
    else:
        series = {res.label(m): growth(tt[m]) for m in picked}
        fig = charts.multi_line(labels, series, None, "Change against the previous period", pct_axis=True)
    chart(fig, "tr_main")
    rates = [m for m in picked if not is_additive(res, m)]
    if rates:
        st.caption(", ".join(res.label(m) for m in rates) + " are monthly rates: shown as the monthly average "
                   "for quarters and years, never summed.")

    c1, c2 = st.columns(2)
    with c1:
        chart(charts.line_trend(labels, tt[HEADCOUNT], "Headcount",
                                "Headcount (monthly average)" if grain != "Month" else "Headcount",
                                integer=grain == "Month"), "tr_hc")
    with c2:
        if res.primary_key and tt[JOINERS].notna().any():
            chart(charts.joiners_leavers(labels, tt[JOINERS].fillna(0), tt[LEAVERS].fillna(0),
                                         "Joiners and leavers"), "tr_jl")

    # ------------------------------------------------------ dimension split
    dims = filter_dimensions(res, v.profile)
    if dims:
        st.markdown("#### Split by dimension")
        d1, d2 = st.columns(2)
        dim = d1.selectbox("Dimension", dims, format_func=res.label, key="tr_dim")
        meas = d2.selectbox("Measure", picked, format_func=res.label, key="tr_dmeas")
        dt = dimension_trend(res, v.data, dim, meas, v.periods, top=4)
        if not dt.empty:
            chart(charts.multi_line(list(dt.index), {c: dt[c] for c in dt.columns}, v.unit,
                                    f"{res.label(meas)} by {res.label(dim)}, monthly"), "tr_dimchart")
            st.caption("The four largest values over the range, the rest as Others. Colours stay with the "
                       "value when the filters change.")

    with st.expander("Table view"):
        out = pd.DataFrame(index=labels)
        out["Months"] = tt["Months"].astype(int)
        out[HEADCOUNT] = tt[HEADCOUNT].map(lambda x: f"{x:,.1f}")
        for c in (JOINERS, LEAVERS):
            out[c] = tt[c].map(lambda x: "" if pd.isna(x) else f"{int(x):,}")
        for m in picked:
            out[res.label(m)] = tt[m].map(lambda x: "not in file" if pd.isna(x) else inr(x, unit=v.unit))
            out[res.label(m) + " per head (Rs)"] = tt[m + PER_HEAD].map(lambda x: "" if pd.isna(x) else inr(x))
            out[res.label(m) + " change %"] = growth(tt[m]).map(lambda x: "" if pd.isna(x) else f"{x * 100:+.1f}%")
        st.dataframe(out, width="stretch")
        st.caption(unit_note(v.unit) + " Headcount is the monthly average for groups of months.")
