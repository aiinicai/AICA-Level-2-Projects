"""Dashboard page: Variance bridge from a base month to a compare month."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import charts
from core.analytics.bridge import bridge
from core.analytics.compare import default_pair, period_groups
from core.analytics.dashboard import amount_measures, key_measures, plabel
from core.analytics.filters import filter_dimensions
from core.fmt import inr, money
from core.models import MeasureGroup
from ui.dash import chart, filter_bar, get_result, period_pair, unit_note
from ui.state import get_ws
from ui.theme import cards, hero

MODES = {"drivers": "People and pay drivers", "components": "By component"}


def render() -> None:
    """Render the Variance bridge page."""
    ws = get_ws()
    hero("Variance bridge",
         "Walk a total from one month to another: who left, who joined, rate revisions, pay-days, one-time "
         "payments and deductions - or component by component. Every bridge closes with zero residual.",
         "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False, show_range=False)
    groups = period_groups(res, "Month")
    if len(groups) < 2:
        st.info("A bridge needs at least two months.")
        return
    money_ms = [f.id for f in res.measures() if f.group != MeasureGroup.ATTENDANCE]
    default_m = next(iter(amount_measures(res, key_measures(res, v.profile))), money_ms[0])
    c1, c2, c3 = st.columns([1.2, 1.2, 2.6])
    meas = c1.selectbox("Measure", money_ms, index=money_ms.index(default_m), format_func=res.label, key="br_meas")
    mode = c2.radio("View", list(MODES), format_func=MODES.get, key="br_mode")
    st.session_state["_sel_br"] = {"meas": meas, "mode": mode}  # read by Reports & exports
    with c3:
        la, lb = period_pair(groups, "br", default_pair(groups))
    if la == lb:
        st.info("Choose two different months.")
        return
    a, b = groups[la][0], groups[lb][0]
    br = bridge(res, v.data, meas, a, b, mode, v.profile)
    if mode == "components" and br.mode != "components":
        st.info(f"{res.label(meas)} has no component fields, so the people and pay drivers view is shown.")

    change = br.end - br.start
    cards([
        (f"{br.measure_label}, {la}", money(br.start, v.unit), "base month"),
        (f"{br.measure_label}, {lb}", money(br.end, v.unit), "compare month"),
        ("Change", ("+" if change >= 0 else "-") + money(abs(change), v.unit),
         f"{change / br.start * 100:+.1f}%" if br.start else ""),
        ("Residual", inr(br.residual, 2), "✓ bridge closes" if br.closes else "✗ does not close - check data"),
    ])
    st.write("")

    steps = [(s.label, s.amount) for s in br.steps]
    chart(charts.bridge_waterfall(la, br.start, steps, lb, br.end, v.unit,
                                  f"{br.measure_label}: {la} to {lb}"), "br_wf")

    t = br.table()
    t["Amount"] = t["Amount"].map(lambda x: inr(x, unit=v.unit) if v.unit != "Rs" else inr(x, 2))
    t["People"] = t["People"].map(lambda x: "" if pd.isna(x) else f"{int(x):,}")
    st.dataframe(t, hide_index=True, width="stretch")
    st.caption(unit_note(v.unit) + " People = IDs that the step applies to. "
               + ("Rate revision = (new monthly rate - old) x share of the base month that was paid; the rest "
                  "of the regular-pay change is pay-days and other. " if br.mode == "drivers" else "")
               + "A component missing from one month's file counts as 0 there.")
    if v.filters.active_dims():
        st.caption("With a dimension filter on, an employee who moved between departments shows as a leaver "
                   "in one and a joiner in the other.")
    _detail(v, br, res)


def _detail(v, br, res) -> None:
    people = [s for s in br.steps if s.keys]
    if not people:
        return
    if not v.detail:
        st.caption("Turn on *Show employee detail* at the top of the page to list the IDs behind each step.")
        return
    prof = v.profile
    name = prof.name_field if prof and prof.name_field in res.data else None
    dims = filter_dimensions(res, prof)[:1]
    with st.expander("IDs behind each step"):
        pick = st.selectbox("Step", [s.label for s in people], key="br_step")
        step = next(s for s in people if s.label == pick)
        period = br.base if step.label == "Leavers" else br.compare
        sub = v.data[(v.data["_period"] == period) & v.data["_key"].isin(step.keys)]
        other = br.compare if period == br.base else br.base
        prev = v.data[(v.data["_period"] == other) & v.data["_key"].isin(step.keys)].groupby("_key")[br.measure].sum()
        cur = sub.groupby("_key")[br.measure].sum()
        out = pd.DataFrame({"ID": cur.index})
        if name:
            out["Name"] = out["ID"].map(sub.drop_duplicates("_key").set_index("_key")[name])
        for d in dims:
            out[res.label(d)] = out["ID"].map(sub.drop_duplicates("_key").set_index("_key")[d])
        a_vals = prev if period == br.compare else cur
        b_vals = cur if period == br.compare else prev
        out[plabel(br.base)] = out["ID"].map(a_vals).fillna(0)
        out[plabel(br.compare)] = out["ID"].map(b_vals).fillna(0)
        out["Change"] = out[plabel(br.compare)] - out[plabel(br.base)]
        out = out.sort_values("Change", key=lambda s: s.abs(), ascending=False)
        for c in (plabel(br.base), plabel(br.compare), "Change"):
            out[c] = out[c].map(lambda x: inr(x))
        st.dataframe(out, hide_index=True, width="stretch", height=360)
        st.caption(f"{len(out):,} ID(s). Amounts in Rs; the step total may differ from the sum of "
                   f"{br.measure_label} changes for split steps (rate / pay-days / one-time).")
