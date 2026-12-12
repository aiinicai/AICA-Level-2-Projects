"""Dashboard page: Key analysis - the population of IDs (employees) across months.

Counts and bands are always shown; IDs and names only with "Show employee detail" on.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import charts
from core.analytics.dashboard import amount_measures, key_measures, plabel
from core.analytics.filters import filter_dimensions
from core.analytics.keys import (
    attach, change_bands, history, movers, population, rate_field, rate_revisions, revision_summary,
    status_counts,
)
from core.fmt import inr, money
from core.models import MeasureGroup
from ui.dash import chart, filter_bar, get_result
from ui.state import get_ws
from ui.theme import cards, hero


def render() -> None:
    """Render the Key analysis page."""
    ws = get_ws()
    hero("Key analysis",
         "The people behind the totals, by primary key: who was there every month, who joined or left, "
         "whose rate was revised, and how individual pay moved between two months.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    if not res.primary_key:
        st.info("Key analysis needs a primary key. Set one on Validate & consolidate and run again.")
        return
    v = filter_bar(res, show_focus=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return
    prof = v.profile
    name = prof.name_field if prof and prof.name_field in res.data else None
    dims = filter_dimensions(res, prof)[:2]
    show_cols = ([name] if name else []) + dims

    # ------------------------------------------------------------ population
    pop = population(v.data, v.periods)
    sc = status_counts(pop)
    counts = dict(zip(sc["Status"], sc["People"]))
    cards([
        ("Distinct IDs", f"{len(pop):,}", f"{plabel(v.periods[0])} to {plabel(v.periods[-1])}"),
        ("Every month", f"{counts['Every month']:,}", f"present in all {len(v.periods)} month(s)"),
        ("Joined in range", f"{counts['Joined in range'] + counts['Joined and left']:,}",
         f"{counts['Joined and left']:,} of them also left"),
        ("Left in range", f"{counts['Left in range'] + counts['Joined and left']:,}", "last seen before the end"),
        ("Gap in months", f"{counts['Gap in months']:,}", "missing in between (hold, leave, error?)"),
    ])
    st.write("")
    c1, c2 = st.columns([1, 1])
    with c1:
        chart(charts.count_bars(sc["Status"], sc["People"], "IDs by presence in the range", charts.NAVY,
                                horizontal=True), "ka_pop")
    with c2:
        if v.detail:
            pick = st.multiselect("Status", list(sc["Status"]), default=["Gap in months"], key="ka_status")
            lst = attach(v.data, pop[pop["Status"].isin(pick)], show_cols)
            lst = lst.rename(columns={"key": "ID"} | {c: res.label(c) for c in show_cols})
            st.dataframe(lst, hide_index=True, width="stretch", height=330)
        else:
            st.caption("Turn on *Show employee detail* at the top of the page to list the IDs in each group.")
        st.caption("A gap can be a hold month, long leave, or a file that missed someone - worth a look.")

    # ------------------------------------------------------------ revisions
    rf = rate_field(res)
    st.markdown("#### Rate revisions")
    if not rf:
        st.caption("This profile has no monthly rate total, so revisions cannot be detected.")
    else:
        rev = rate_revisions(v.data, rf, v.periods)
        summ = revision_summary(rev, v.periods)
        c1, c2 = st.columns([3, 2])
        with c1:
            chart(charts.count_bars(summ["Period"], summ["People revised"],
                                    f"People whose {res.label(rf)} changed", charts.TEAL), "ka_rev")
        with c2:
            shown = summ.copy()
            shown["Monthly rate change"] = shown["Monthly rate change"].map(lambda x: inr(x))
            shown["Median change %"] = shown["Median change %"].map(lambda x: "" if pd.isna(x) else f"{x * 100:+.1f}%")
            st.dataframe(shown, hide_index=True, width="stretch", height=330)
        st.caption(f"A revision = an ID's {res.label(rf)} differs from its previous month present. Monthly rate "
                   "change is the added monthly cost of the revisions (Rs).")
        if v.detail and len(rev):
            with st.expander(f"Revisions by ID ({len(rev):,})"):
                t = attach(v.data, rev.drop(columns=["_period"]), show_cols)
                for c in ("Old rate", "New rate", "Change"):
                    t[c] = t[c].map(lambda x: inr(x))
                t["Change %"] = t["Change %"].map(lambda x: "" if pd.isna(x) else f"{x * 100:+.1f}%")
                st.dataframe(t.rename(columns={"key": "ID"} | {c: res.label(c) for c in show_cols}),
                             hide_index=True, width="stretch", height=360)

    # --------------------------------------------------------------- movers
    st.markdown("#### Individual change between two months")
    if len(v.periods) < 2:
        st.caption("Widen the period range to at least two months.")
    else:
        opts = [plabel(p) for p in v.periods]
        money_ms = [f.id for f in res.measures() if f.group not in (MeasureGroup.ATTENDANCE, MeasureGroup.RATE)]
        default_m = next(iter(amount_measures(res, key_measures(res, prof))), money_ms[0])
        c1, c2, c3 = st.columns(3)
        meas = c1.selectbox("Measure", money_ms, index=money_ms.index(default_m), format_func=res.label,
                            key="ka_meas")
        la = c2.selectbox("Base (A)", opts, index=len(opts) - 2, key="ka_a")
        lb = c3.selectbox("Compare (B)", opts, index=len(opts) - 1, key="ka_b")
        pa, pb = v.periods[opts.index(la)], v.periods[opts.index(lb)]
        mv = movers(v.data, meas, pa, pb)
        bands = change_bands(mv)
        cont = mv[mv["Status"] == "Continuing"]
        c1, c2 = st.columns([1, 1])
        with c1:
            chart(charts.count_bars(bands["Band"], bands["People"],
                                    f"Continuing IDs by % change in {res.label(meas)}", charts.NAVY,
                                    horizontal=True), "ka_bands")
            st.caption(f"{len(cont):,} continuing ID(s); joiners {int((mv['Status'] == 'Joiner').sum()):,}, "
                       f"leavers {int((mv['Status'] == 'Leaver').sum()):,}. Total change "
                       f"{'+' if mv['Change'].sum() >= 0 else '-'}{money(abs(mv['Change'].sum()), v.unit)}.")
        with c2:
            if v.detail:
                top = attach(v.data, mv.head(25), show_cols)
                for c in ("A", "B", "Change"):
                    top[c] = top[c].map(lambda x: inr(x))
                top["Change %"] = top["Change %"].map(lambda x: "" if pd.isna(x) else f"{x * 100:+.1f}%")
                st.dataframe(top.rename(columns={"key": "ID", "A": la, "B": lb} | {c: res.label(c) for c in show_cols}),
                             hide_index=True, width="stretch", height=380)
                st.caption("Largest 25 changes (Rs), joiners and leavers included.")
            else:
                st.caption("Turn on *Show employee detail* to see the largest individual changes.")

    # -------------------------------------------------------------- history
    if v.detail:
        st.markdown("#### Employee history")
        keys = sorted(pop["key"])
        labels = dict(zip(pop["key"], pop["key"]))
        if name:
            nm = v.data.drop_duplicates("_key", keep="last").set_index("_key")[name]
            labels = {k: f"{k} · {nm.get(k, '')}" for k in keys}
        k = st.selectbox("ID", keys, format_func=labels.get, key="ka_key")
        fields = show_cols + [m for m in key_measures(res, prof)] + \
            [f.id for f in res.measures() if f.one_time]
        if prof and prof.leaving_date_field:
            fields.append(prof.leaving_date_field)
        h = history(res, v.data, k, list(dict.fromkeys(fields)))
        for f in fields:
            lab = res.label(f)
            if lab in h and res.field_map[f].group not in (None, MeasureGroup.ATTENDANCE) and f in res.data \
                    and pd.api.types.is_numeric_dtype(res.data[f]):
                h[lab] = h[lab].map(lambda x: "not in file" if pd.isna(x) else inr(x))
        st.dataframe(h, hide_index=True, width="stretch")
        st.caption("Bank account numbers are never shown here.")
