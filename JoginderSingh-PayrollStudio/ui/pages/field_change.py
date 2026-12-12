"""Dashboard page: Field change check - which employees (by CODE) had a field change between two periods.

Typical use: Account, Bank name, IFSC or Payee name changes, listed so another team can reconfirm them.
"""

from __future__ import annotations

import streamlit as st

from core.analytics.changes import field_changes, to_excel
from core.analytics.compare import GRAINS, default_pair, period_groups
from core.analytics.custom import key_options, sensitive_keys
from core.normalize import looks_like_person_name
from ui.dash import filter_bar, get_result
from ui.state import get_ws
from ui.theme import cards, hero

_S = "_field_change"     # chosen settings, kept when the user switches pages


def _store() -> dict:
    return st.session_state.setdefault(_S, {})


def _save(key: str) -> None:
    _store()[key] = st.session_state[key]


def _bind(key: str, value) -> dict:
    st.session_state[key] = value
    return {"key": key, "on_change": _save, "args": (key,)}


def _pick(key: str, options: list, default):
    v = _store().get(key)
    return v if v in options else default


def _name_field(res, profile, key: str):
    """The employee-name field: the profile's, else the first name-like heading in grid order."""
    if profile and profile.name_field in res.data and profile.name_field != key:
        return profile.name_field
    return next((f.id for f in res.fields if f.id in res.data and f.id != key and looks_like_person_name(f.label)),
                None)


def render() -> None:
    """Render the Field change check page."""
    ws = get_ws()
    hero("Field change check",
         "Pick two periods and the fields to check, for example Account. The page lists every employee (by code) "
         "whose value changed between the two periods, so the changes can be reconfirmed with another team.",
         "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False, show_range=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return
    if not v.detail:
        st.info("This report lists individual employees. Turn on **Show employee detail** at the top of the "
                "page to see it.")
        return

    all_fields = key_options(res, v.profile)
    if not all_fields:
        st.info("No fields found in the consolidated data.")
        return

    st.markdown("#### Parameters")
    left, right = st.columns(2, gap="large")
    with left:
        pk_default = next((k for k in res.primary_key if k in all_fields), all_fields[0])
        key = st.selectbox("Identify each employee by", all_fields, format_func=res.label,
                           **_bind("fc_key", _pick("fc_key", all_fields, pk_default)),
                           help="One row per value of this field. Normally the employee code (the primary key).")
        options = [f for f in all_fields if f != key]
        bank = [f for f in sensitive_keys(res, options)]
        default_fields = bank[:1] or options[:1]
        stored = [f for f in _store().get("fc_fields", default_fields) if f in options]
        fields = st.multiselect("Fields to check for a change", options, format_func=res.label,
                                **_bind("fc_fields", stored or default_fields),
                                help="Any field of the mapping grid. A row is listed when at least one of these "
                                     "differs between A and B.")
    with right:
        grain = st.radio("Compare by", GRAINS, horizontal=True, **_bind("fc_grain", _pick("fc_grain", GRAINS, GRAINS[0])))
        groups = period_groups(res, grain)
        opts = list(groups)
        da, db = default_pair(groups)
        c1, c2 = st.columns(2)
        la = c1.selectbox("Base (A)", opts, **_bind(f"fc_a_{grain}", _pick(f"fc_a_{grain}", opts, da)))
        lb = c2.selectbox("Compare (B)", opts, **_bind(f"fc_b_{grain}", _pick(f"fc_b_{grain}", opts, db)))
    if not fields:
        st.info("Choose at least one field to check.")
        return
    if la == lb:
        st.info("Base (A) and Compare (B) are the same period, so nothing can differ.")

    fc = field_changes(res, v.data, key, fields, groups[la], groups[lb], la, lb,
                       name_field=_name_field(res, v.profile, key))
    for n in fc.notes:
        st.warning(n)
    st.divider()
    flabels = ", ".join(res.label(f) for f in fc.fields)
    st.markdown(f"#### Changes in {flabels}: {la} → {lb}")
    st.caption(f"One row per {res.label(key)} present in both periods whose value differs. "
               f"{res.label(key)} values present in only one period are listed separately and are not counted "
               "as changes.")
    cards([
        (f"{res.label(key)} compared", f"{fc.compared:,}", f"present in both {la} and {lb}"),
        ("Changed", f"{len(fc.changed):,}", "to reconfirm"),
        ("Unchanged", f"{fc.unchanged:,}", "same value in both"),
        (f"Only in {la}", f"{len(fc.only_a):,}", "not in the other period"),
        (f"Only in {lb}", f"{len(fc.only_b):,}", "not in the other period"),
    ])
    st.write("")
    if fc.changed.empty:
        st.success("No change found in the checked fields for the employees present in both periods.")
    else:
        st.dataframe(fc.changed, hide_index=True, width="stretch", height=min(38 * (len(fc.changed) + 1) + 4, 560))
    with st.expander(f"Only in {la} ({len(fc.only_a):,})"):
        st.dataframe(fc.only_a, hide_index=True, width="stretch")
    with st.expander(f"Only in {lb} ({len(fc.only_b):,})"):
        st.dataframe(fc.only_b, hide_index=True, width="stretch")

    about = [
        "Payroll Studio - Field change check.",
        f"Employees identified by: {res.label(key)}.",
        f"Fields checked: {flabels}.",
        f"Period A: {la}. Period B: {lb}. Compared by {grain.lower()}.",
        f"Compared {fc.compared:,}; changed {len(fc.changed):,}; only in A {len(fc.only_a):,}; "
        f"only in B {len(fc.only_b):,}.",
        f"Filters: {v.filters.describe(res)}.",
        *fc.notes,
    ]
    st.download_button("Download this report (Excel)", data=lambda: to_excel(fc, about),
                       file_name=f"Field changes {flabels} {la} vs {lb}.xlsx".replace("/", "-"),
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       on_click="ignore", icon=":material/download:", key="fc_xlsx")
