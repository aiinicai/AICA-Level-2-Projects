"""Dashboard page: Comparison - any two months, quarters, half-years or financial years."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import charts
from core.analytics.compare import (
    GRAINS, compare, compare_by_dimension, compare_components, default_pair, per_head, period_groups,
)
from core.analytics.dashboard import amount_measures, key_measures
from core.analytics.filters import filter_dimensions
from core.analytics.summaries import HEADCOUNT
from core.fmt import inr, money, pct
from core.models import MeasureGroup
from ui.dash import chart, filter_bar, get_result, period_pair, show_amounts, unit_note
from ui.state import get_ws
from ui.theme import cards, hero


def _num(x: float) -> str:
    """Headcount: whole number when whole, else one decimal (monthly averages)."""
    return "-" if pd.isna(x) else (f"{int(x):,}" if float(x).is_integer() else f"{x:,.1f}")


def _export_link() -> None:
    pages = st.session_state.get("_pages", {})
    if "reports" in pages:
        st.page_link(pages["reports"], label="Export this comparison: PowerPoint, PDF, Excel, HTML →",
                     icon=":material/download:")


def render() -> None:
    """Render the Comparison page."""
    ws = get_ws()
    hero("Comparison",
         "Put any two periods side by side: month vs month, quarter vs quarter, half-year or financial year. "
         "Totals for amounts, monthly averages for headcount and rates.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False, show_range=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return

    c1, c2 = st.columns([1, 3])
    grain = c1.radio("Compare by", GRAINS, key="cmp_grain")
    groups = period_groups(res, grain)
    if len(groups) < 2:
        c2.info(f"Only one {grain.lower()} in the data; choose a finer grain to compare.")
    with c2:
        la, lb = period_pair(groups, f"cmp_{grain}", default_pair(groups))
    pa, pb = groups[la], groups[lb]
    sel = {"grain": grain, "a": la, "b": lb}  # read by Reports & exports (widget state does not survive)
    st.session_state["_sel_cmp"] = sel
    _export_link()

    all_money = [f.id for f in res.measures()]
    km = key_measures(res, v.profile)
    comp = compare(res, v.data, la, pa, lb, pb, km)
    for n in comp.notes:
        st.warning(n)

    # ---------------------------------------------------------------- cards
    m = comp.measures.set_index("field")
    items = []
    hc = m.loc[HEADCOUNT]
    items.append((f"{HEADCOUNT}, {lb}", _num(hc["B"]),
                  f"{la}: {_num(hc['A'])}" + (f" · {hc['Change']:+,.1f}" if pd.notna(hc["Change"]) else "")))
    for fid in amount_measures(res, km)[:4]:
        r = m.loc[fid]
        sub = f"{la}: {money(r['A'], v.unit)}"
        if pd.notna(r["Change"]):
            sub += f" · {'+' if r['Change'] >= 0 else '-'}{money(abs(r['Change']), v.unit)} ({pct(r['Change %'])})"
        items.append((f"{r['Measure']}, {lb}", money(r["B"], v.unit), sub))
    cards(items[:5])
    st.write("")

    # -------------------------------------------------------- summary table
    st.markdown(f"#### Key measures: {la} vs {lb}")
    col_a, col_b = f"A · {la}", f"B · {lb}"
    rows = []
    for _, r in comp.measures.iterrows():
        is_hc = r["field"] == HEADCOUNT or r["Group"] == MeasureGroup.ATTENDANCE.value  # counts, not rupees

        def fmt(x, signed=False):
            if pd.isna(x):
                return "" if signed else ("not in file" if r["field"] != HEADCOUNT else "")
            if is_hc:
                return f"{x:+,.1f}" if signed else f"{x:,.1f}"
            return ("+" if signed and x > 0 else "") + inr(x, unit=v.unit)

        rows.append({"Measure": r["Measure"], "Group": r["Group"], "Basis": r["basis"], col_a: fmt(r["A"]),
                     col_b: fmt(r["B"]), "Change": fmt(r["Change"], True),
                     "Change %": "" if pd.isna(r["Change %"]) else f"{r['Change %'] * 100:+.1f}%"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(unit_note(v.unit) + " 'not in file' = the column was absent in every file of that period.")
    if len(pa) != len(pb):
        ph = per_head(comp)
        st.markdown("**Per head per month** (like-for-like when the periods differ in length)")
        st.dataframe(show_amounts(ph.drop(columns=["field"]).rename(columns={"A": la, "B": lb}),
                                  [la, lb, "Change"], "Rs"), hide_index=True, width="stretch")

    # ---------------------------------------------------------- by dimension
    st.markdown("#### Where the change came from")
    dims = filter_dimensions(res, v.profile)
    money_ms = [x for x in all_money if res.field_map[x].group not in (MeasureGroup.ATTENDANCE,)]
    if dims:
        d1, d2 = st.columns(2)
        dim = d1.selectbox("Dimension", dims, format_func=res.label, key="cmp_dim")
        default_m = next((x for x in amount_measures(res, km)), money_ms[0])
        meas = d2.selectbox("Measure", money_ms, index=money_ms.index(default_m), format_func=res.label,
                            key="cmp_meas")
        sel.update(dim=dim, meas=meas)
        bd = compare_by_dimension(res, v.data, dim, meas, pa, pb, top=12)
        c1, c2 = st.columns([3, 2])
        with c1:
            extra = [f"{la}: {money(a)} · {lb}: {money(b)}" for a, b in zip(bd["A"], bd["B"])]
            chart(charts.change_bars(bd["Value"], bd["Change"], v.unit,
                                     f"Change in {res.label(meas)} by {res.label(dim)}", extra), "cmp_dimchart")
        with c2:
            tb = bd.rename(columns={"Value": res.label(dim), "A": la, "B": lb,
                                    "Headcount A": f"HC {la}", "Headcount B": f"HC {lb}"})
            st.dataframe(show_amounts(tb, [la, lb, "Change"], v.unit, count_cols=(f"HC {la}", f"HC {lb}")),
                         hide_index=True, width="stretch", height=420)
            st.caption("HC = monthly average headcount. Largest changes first; the rest fold into Others.")

    # ----------------------------------------------------------- components
    st.markdown("#### Components")
    comp_t = compare_components(res, v.data, pa, pb)
    if comp_t.empty:
        st.caption("No earnings or deduction components in this profile.")
        return
    tabs = st.tabs(["Earnings", "Deductions"])
    for tab, grp in zip(tabs, ["Earnings", "Deductions"]):
        with tab:
            sub = comp_t[comp_t["Group"] == grp]
            if sub.empty:
                st.caption(f"No {grp.lower()} components.")
                continue
            names = [f"{c} *" if ot else c for c, ot in zip(sub["Component"], sub["One-time"])]
            c1, c2 = st.columns([3, 2])
            with c1:
                chart(charts.paired_bars(names, sub["A"], sub["B"], la, lb, v.unit, f"{grp}: {la} vs {lb}"),
                      f"cmp_pb_{grp}")
            with c2:
                tb = sub.drop(columns=["Group", "field"]).rename(columns={"A": la, "B": lb})
                tb["One-time"] = tb["One-time"].map({True: "yes", False: ""})
                st.dataframe(show_amounts(tb, [la, lb, "Change"], v.unit), hide_index=True, width="stretch",
                             height=420)
            st.caption(r"\* one-time / variable component. A component not in a period's files shows no bar and "
                       "'not in file'; its change counts it as 0.")
