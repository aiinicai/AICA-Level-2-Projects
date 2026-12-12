"""Dashboard page: Custom dashboard - top variance cases for the chosen key fields.

The user picks how many key fields to use (1 up to every field of the grid, or all of them at once), the key fields themselves, one
amount field (the secondary key), a coverage % and two periods. The page lists the
key combinations with the largest change from A to B until together they explain
the chosen % of the total change.
"""

from __future__ import annotations

import streamlit as st

from core import charts
from core.analytics.compare import GRAINS, default_pair, period_groups
from core.analytics.custom import (STATUS_ALL, STATUS_BOTH, STATUS_GONE, STATUS_NEW, STATUSES,
                                   amount_options, identifying_fields, key_options, sensitive_keys, to_excel,
                                   variance_coverage)
from core.analytics.changes import with_attributes
from core.analytics.dashboard import amount_measures, key_measures
from core.analytics.filters import filter_dimensions
from core.fmt import money
from ui.dash import chart, filter_bar, get_result, show_amounts, unit_note
from ui.state import get_ws
from ui.theme import cards, hero

_S = "_custom_dash"      # chosen settings, kept when the user switches pages
CHART_ROWS = 20
STATUS_TEXT = {STATUS_ALL: "All", STATUS_BOTH: "In both", STATUS_GONE: "Only in A (not in B)",
               STATUS_NEW: "Only in B (not in A)"}


def _store() -> dict:
    return st.session_state.setdefault(_S, {})


def _save(key: str) -> None:
    _store()[key] = st.session_state[key]


def _bind(key: str, value) -> dict:
    """Seed a widget from the stored value and save it back on change (widget state does not
    survive a page switch, the stored value does)."""
    st.session_state[key] = value
    return {"key": key, "on_change": _save, "args": (key,)}


def _pick(key: str, options: list, default):
    """Stored value when still valid, else the default."""
    v = _store().get(key)
    return v if v in options else default


def render() -> None:
    """Render the Custom dashboard page."""
    ws = get_ws()
    hero("Custom dashboard",
         "Choose the key fields (any number, up to every field of the mapping grid) and one amount (secondary "
         "key). The report lists the key combinations "
         "with the largest change between two periods, until they cover the % of the total change you ask for.",
         "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False, show_range=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return

    keys_sorted = key_options(res, v.profile)          # every mapping-grid field, in grid order
    amounts = amount_options(res)
    if not keys_sorted or not amounts:
        st.info("This data has no key fields or no amount fields to analyse. Check the Column mapping page.")
        return
    people = identifying_fields(res, v.profile)
    preferred = [d for d in filter_dimensions(res, v.profile) if d in keys_sorted]
    hidden_default = people | set(sensitive_keys(res, keys_sorted))
    defaults = preferred + [k for k in keys_sorted if k not in preferred and k not in hidden_default]
    defaults = defaults or keys_sorted
    s = _store()

    # ------------------------------------------------------------ parameters
    st.markdown("#### Parameters")
    left, right = st.columns(2, gap="large")
    with left:
        total = len(keys_sorted)
        n_opts = list(range(1, total + 1))
        all_on = st.checkbox(f"Select all fields ({total})", **_bind("cd_all", bool(s.get("cd_all", False))),
                             help="Group the report by every field of the mapping grid, in grid order.")
        keys = []
        extra: list[str] = []
        if all_on:
            pk_default = next((k for k in res.primary_key if k in keys_sorted), keys_sorted[0])
            pk = st.selectbox("Primary key", keys_sorted, format_func=res.label,
                              **_bind("cd_pk", _pick("cd_pk", keys_sorted, pk_default)),
                              help="The report has one row per value of this field (e.g. one row per employee "
                                   "Code). Every other field of the mapping grid is added as a column.")
            keys = [pk]
            extra = [k for k in keys_sorted if k != pk]
            st.caption(f"One row per {res.label(pk)}. All other fields are shown as columns, in grid order: "
                       + ", ".join(res.label(k) for k in extra) + ". Each shows its latest value in B (A if none "
                       "in B); 'Changed fields' lists those that differ between A and B.")
        else:
            n = st.selectbox("Number of key fields", n_opts, **_bind("cd_n", _pick("cd_n", n_opts, min(2, total))),
                             help=f"How many key fields (Primary key 1 to {total}) to group the report by. "
                                  f"The maximum is the number of fields in the mapping grid ({total}).")
            for i in range(n):
                default = defaults[i] if i < len(defaults) else defaults[0]
                k = st.selectbox(f"Primary key {i + 1}", keys_sorted, format_func=res.label,
                                 **_bind(f"cd_key{i}", _pick(f"cd_key{i}", keys_sorted, default)))
                keys.append(k)
            st.caption("Every field of the mapping grid is listed, in grid order.")
        if len(set(keys)) > 5:
            st.caption("With many key fields almost every case is a single employee.")
    with right:
        default_m = next(iter(amount_measures(res, key_measures(res, v.profile))), amounts[0])
        if default_m not in amounts:
            default_m = amounts[0]
        meas = st.selectbox("Secondary key (amount)", amounts, format_func=res.label,
                            **_bind("cd_meas", _pick("cd_meas", amounts, default_m)),
                            help="The amount compared between the two periods, e.g. Gross salary or Net pay.")
        pct_val = s.get("cd_pct", 25.0)
        p1, p2 = st.columns(2)
        pct_in = p1.number_input("% of Secondary key (coverage)", min_value=1.0, max_value=100.0, step=5.0,
                                 format="%.2f", **_bind("cd_pct", float(pct_val)),
                                 help="The report lists the largest changes, from the top down, until they add "
                                      "up to this % of the total change (in absolute terms).")
        st_opts = [STATUS_ALL, *STATUSES]
        status = p2.selectbox("Status", st_opts, format_func=STATUS_TEXT.get,
                              **_bind("cd_status", _pick("cd_status", st_opts, STATUS_ALL)),
                              help="All cases, or only cases present in both periods, only in A (not in B, "
                                   "e.g. leavers) or only in B (not in A, e.g. joiners). The coverage % is then "
                                   "worked out within that status.")
        grain = st.radio("Compare by", GRAINS, horizontal=True,
                         **_bind("cd_grain", _pick("cd_grain", GRAINS, GRAINS[0])))
        groups = period_groups(res, grain)
        opts = list(groups)
        da, db = default_pair(groups)
        c1, c2 = st.columns(2)
        la = c1.selectbox("Base (A)", opts, **_bind(f"cd_a_{grain}", _pick(f"cd_a_{grain}", opts, da)))
        lb = c2.selectbox("Compare (B)", opts, **_bind(f"cd_b_{grain}", _pick(f"cd_b_{grain}", opts, db)))

    dupes = len(keys) != len(set(keys))
    if dupes:
        st.warning("The same field is chosen more than once; it is used once.")
    if la == lb:
        st.info("Base (A) and Compare (B) are the same period, so there is no change to show.")
    personal = [k for k in dict.fromkeys([*keys, *extra]) if k in people]
    if personal and not v.detail:
        st.info(f"{', '.join(res.label(k) for k in personal)} identifies individual employees. Turn on "
                "**Show employee detail** at the top of the page to see this report, or choose other key fields.")
        return

    # ---------------------------------------------------------------- report
    cov = variance_coverage(res, v.data, keys, meas, groups[la], groups[lb], pct_in / 100.0,
                            status=None if status == STATUS_ALL else status)
    if extra and not cov.shown.empty:
        cov.shown = with_attributes(res, v.data, cov.shown, keys[0], extra, groups[la], groups[lb])
        cov.extra = [k for k in extra if k in cov.shown.columns]
    for note in cov.notes:
        st.warning(note)
    st.divider()
    mlabel = res.label(meas)
    keys_txt = " × ".join(res.label(k) for k in cov.keys)
    st_note = "" if status == STATUS_ALL else f" Status: {STATUS_TEXT[status]} (totals and coverage within it)."
    st.markdown(f"#### Top variance cases: {mlabel}, {la} → {lb}")
    st.caption(f"Grouped by {keys_txt}. Cases are listed from the largest change down until they cover "
               f"{pct_in:.2f}% of the total change.{st_note}")
    cards([
        ("Total change (absolute)", money(cov.total_abs, v.unit), f"sum of every case's change, {la} → {lb}"),
        ("Net change", ("+" if cov.net >= 0 else "-") + money(abs(cov.net), v.unit), f"{mlabel} B minus A"),
        ("Cases in report", f"{len(cov.shown):,}", f"of {int((cov.table['Change'] != 0).sum()):,} case(s) that changed"),
        ("Coverage reached", f"{cov.covered * 100:.2f}%", f"asked for {pct_in:.2f}%"),
    ])
    st.write("")
    if cov.shown.empty:
        st.caption("Nothing to list for these choices.")
        return

    top = cov.shown.head(CHART_ROWS)
    names = [" · ".join(str(x) for x in row[:3]) + (" · …" if len(cov.keys) > 3 else "")
             for row in top[cov.keys].itertuples(index=False)]
    extra = [f"{la}: {money(a)} · {lb}: {money(b)}" for a, b in zip(top["A"], top["B"])]
    by = f" by {keys_txt}" if len(cov.keys) <= 2 else ""
    title = f"Change in {mlabel}{by}" + (f" (largest {CHART_ROWS})" if len(cov.shown) > CHART_ROWS else "")
    chart(charts.change_bars(names, top["Change"], v.unit, title, extra), "cd_chart")

    shown = cov.shown.rename(columns={k: res.label(k) for k in [*cov.keys, *cov.extra]})
    shown = show_amounts(shown.rename(columns={"A": la, "B": lb, "Headcount A": f"HC {la}",
                                               "Headcount B": f"HC {lb}"}),
                         [la, lb, "Change"], v.unit, count_cols=(f"HC {la}", f"HC {lb}"))
    for c in ("Share", "Cumulative"):
        shown[c] = cov.shown[c].map(lambda x: f"{x * 100:.2f}%")
    shown = shown.rename(columns={"Share": "Share of total change", "Cumulative": "Cumulative share"})
    st.dataframe(shown, hide_index=True, width="stretch", height=min(38 * (len(shown) + 1) + 4, 560))
    st.caption(unit_note(v.unit) + " HC = monthly average headcount. 'Only in A' / 'Only in B' = the case "
               "exists in one period only (counted as 0 in the other). Rates are monthly averages; other "
               "amounts are totals over the months of each period.")

    about = [
        "Payroll Studio - Custom dashboard (top variance cases).",
        f"Key fields: {keys_txt}.",
        f"Secondary key (amount): {mlabel}.",
        f"Period A: {la}. Period B: {lb}. Compared by {grain.lower()}.",
        f"Status: {STATUS_TEXT[status]}.",
        f"Coverage asked: {pct_in:.2f}%. Coverage reached: {cov.covered * 100:.2f}% with {len(cov.shown)} case(s).",
        f"Filters: {v.filters.describe(res)}.",
        "Amounts in Rs. Bank account numbers and other sensitive fields are never included.",
    ]
    st.download_button("Download this report (Excel)", data=lambda: to_excel(cov, res, la, lb, about),
                       file_name=f"Top variance {mlabel} {la} vs {lb}.xlsx".replace("/", "-"),
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       on_click="ignore", icon=":material/download:", key="cd_xlsx")
