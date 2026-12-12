"""Dashboard page: Executive summary for a focus month within the selected period range."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from core import charts
from core.analytics.dashboard import (
    HEADCOUNT, JOINERS, LEAVERS, amount_measures, by_dimension, component_mix, insights, is_additive,
    key_measures, month_totals, movement, plabel, previous_period, snapshot,
)
from core.analytics.filters import dim_values, filter_dimensions
from core.fmt import inr, money
from core.models import MeasureGroup
from ui.dash import View, chart, filter_bar, get_result, insight_box, kpi_row
from ui.state import get_ws
from ui.theme import cards, hero


def render() -> None:
    """Render the Executive page."""
    ws = get_ws()
    hero("Executive summary",
         "Headline numbers for the focus month, how they moved against the previous month, and the trend "
         "across the selected period range.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return
    measures = key_measures(res, v.profile)
    money_ms = amount_measures(res, measures)
    prev = previous_period(res, v.focus)
    prev_label = plabel(prev) if prev is not None else ""

    # --------------------------------------------------------------- KPIs
    snap = snapshot(res, v.data, v.focus, measures)
    shown = [k for k in snap if k.fid == HEADCOUNT or k.fid in money_ms or k.fid.endswith("_PER_HEAD")]
    st.markdown(f"#### {plabel(v.focus)}")
    kpi_row(shown[:6], v.unit, prev_label)
    st.write("")
    mt = month_totals(res, v.data, measures, v.periods)
    _range_cards(v, mt, money_ms)
    st.write("")
    insight_box(insights(res, v.data, v.focus, measures, filter_dimensions(res, v.profile), v.unit))
    st.write("")

    # ------------------------------------------------------------- trends
    labels = [plabel(p) for p in mt.index]
    c1, c2 = st.columns([3, 2])
    with c1:
        series = {res.label(m): mt[m].to_numpy() for m in money_ms[:4]}
        chart(charts.amount_trend(labels, series, v.unit, "Monthly amounts"), "ex_amt")
    with c2:
        chart(charts.line_trend(labels, mt[HEADCOUNT].to_numpy(), "Headcount", "Headcount (distinct IDs)"),
              "ex_hc")

    # ------------------------------------------------------------ movement
    c1, c2 = st.columns([2, 3])
    mv = movement(res, v.data, v.focus)
    with c1:
        if mv.prev is None or not res.primary_key:
            st.info("Movement needs a previous month and a primary key.")
        else:
            chart(charts.movement_waterfall(mv.opening, mv.joiners, mv.leavers, mv.closing, plabel(mv.prev),
                                            plabel(v.focus), f"Headcount movement, {plabel(v.focus)}"), "ex_mv")
    with c2:
        if res.primary_key and mt[JOINERS].notna().any():
            chart(charts.joiners_leavers(labels, mt[JOINERS].fillna(0), mt[LEAVERS].fillna(0),
                                         "Joiners and leavers by month"), "ex_jl")
    st.caption("Joiners = IDs present this month but not in the previous month of the data; leavers = the "
               "reverse. With a dimension filter on, a transfer between departments shows as a joiner in one "
               "and a leaver in the other.")

    # ---------------------------------------------------------- compositions
    c1, c2 = st.columns(2)
    with c1:
        mix = component_mix(res, v.data, v.focus, MeasureGroup.EARNINGS)
        if len(mix):
            names = [f"{lbl} *" if ot else lbl for lbl, ot in zip(mix["label"], mix["one_time"])]
            chart(charts.hbar(names, mix["amount"], v.unit, f"Earnings mix, {plabel(v.focus)}", charts.TEAL),
                  "ex_mix")
            if mix["one_time"].any():
                st.caption(r"\* one-time / variable component")
        else:
            st.caption("No earnings components in this profile.")
    with c2:
        dims = filter_dimensions(res, v.profile)
        if dims and money_ms:
            d1, d2 = st.columns(2)
            dim = d1.selectbox("Break down by", dims, format_func=res.label, key="ex_dim")
            meas = d2.selectbox("Measure", money_ms, format_func=res.label, key="ex_meas")
            t = by_dimension(res, v.data, dim, meas, v.focus, top=10)
            extra = [f"Headcount {int(h):,}" for h in t[HEADCOUNT]]
            chart(charts.hbar(t["Value"], t["amount"], v.unit, f"{res.label(meas)} by {res.label(dim)}",
                              charts.NAVY, extra), "ex_dimchart")

    # --------------------------------------------------------------- tables
    with st.expander("Table view: month by month"):
        st.dataframe(_month_table(res, mt, v.unit), width="stretch")
        st.caption("'not in file' = the column was absent in every file of that month. Rates are not added "
                   "across months; headcount is averaged.")
    _people(v, mv)


def _range_cards(v: View, mt: pd.DataFrame, money_ms: list[str]) -> None:
    res = v.result
    n = len(mt)
    first, last = plabel(mt.index[0]), plabel(mt.index[-1])
    items = [("Months in range", str(n), f"{first} to {last}"),
             ("Average headcount", f"{mt[HEADCOUNT].mean():,.1f}", f"closing {int(mt[HEADCOUNT].iloc[-1]):,}")]
    for m in money_ms[:3]:
        if is_additive(res, m):
            months = int(mt[m].notna().sum())
            items.append((f"{res.label(m)}, range total", money(mt[m].sum(min_count=1), v.unit),
                          f"{months} month(s) in file"))
    if res.primary_key and mt[JOINERS].notna().any():
        items.append(("Joiners / leavers", f"{int(mt[JOINERS].sum()):,} / {int(mt[LEAVERS].sum()):,}",
                      "within the range"))
    cards(items[:6])


def _month_table(res, mt: pd.DataFrame, unit: str) -> pd.DataFrame:
    out = pd.DataFrame(index=[plabel(p) for p in mt.index])
    out[HEADCOUNT] = [f"{int(x):,}" for x in mt[HEADCOUNT]]
    for c in (JOINERS, LEAVERS):
        out[c] = ["" if pd.isna(x) else f"{int(x):,}" for x in mt[c]]
    for m in [c for c in mt.columns if c not in (HEADCOUNT, JOINERS, LEAVERS)]:
        f = res.field_map[m]
        if f.group == MeasureGroup.ATTENDANCE:
            out[res.label(m)] = ["not in file" if pd.isna(x) else f"{x:,.1f}" for x in mt[m]]
        else:
            out[res.label(m)] = ["not in file" if pd.isna(x) else inr(x, unit=unit) for x in mt[m]]
    total = {HEADCOUNT: f"avg {mt[HEADCOUNT].mean():,.1f}",
             JOINERS: "" if mt[JOINERS].isna().all() else f"{int(np.nansum(mt[JOINERS])):,}",
             LEAVERS: "" if mt[LEAVERS].isna().all() else f"{int(np.nansum(mt[LEAVERS])):,}"}
    for m in [c for c in mt.columns if c not in (HEADCOUNT, JOINERS, LEAVERS)]:
        f = res.field_map[m]
        if not is_additive(res, m):
            total[res.label(m)] = "not additive"
        elif f.group == MeasureGroup.ATTENDANCE:
            total[res.label(m)] = f"{np.nansum(mt[m]):,.1f}"
        else:
            total[res.label(m)] = inr(mt[m].sum(min_count=1), unit=unit)
    out.loc["Range total"] = pd.Series(total)
    return out


def _people(v: View, mv) -> None:
    res = v.result
    if not res.primary_key or mv.prev is None:
        return
    if not v.detail:
        st.caption(f"{mv.joiners:,} joiner(s) and {mv.leavers:,} leaver(s) in {plabel(v.focus)}. Turn on "
                   "*Show employee detail* at the top of the page to list them.")
        return
    prof = v.profile
    name = prof.name_field if prof and prof.name_field in res.data else None
    dims = [d for d in filter_dimensions(res, prof)[:2]]
    cols = (["_key"] + ([name] if name else []) + dims)

    def listing(period, keys):
        sub = v.data[(v.data["_period"] == period) & v.data["_key"].isin(keys)]
        sub = sub.drop_duplicates("_key")[cols]
        for d in dims:
            sub[d] = dim_values(sub, d)
        return sub.rename(columns={"_key": "ID"} | {c: res.label(c) for c in cols[1:]})

    with st.expander(f"Joiners ({mv.joiners}) and leavers ({mv.leavers}), {plabel(v.focus)}"):
        c1, c2 = st.columns(2)
        c1.markdown("**Joiners** (in the focus month)")
        c1.dataframe(listing(v.focus, mv.joiner_keys), hide_index=True, width="stretch")
        c2.markdown(f"**Leavers** (last seen in {plabel(mv.prev)})")
        c2.dataframe(listing(mv.prev, mv.leaver_keys), hide_index=True, width="stretch")
