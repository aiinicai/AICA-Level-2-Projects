"""Shared pieces of the dashboard pages: result loading, the global filter bar, KPI cards."""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Optional

import pandas as pd
import streamlit as st

from core import store
from core.analytics.dashboard import KpiValue, plabel, range_periods
from core.analytics.filters import Filters, apply_filters, dim_values, filter_dimensions
from core.charts import CONFIG
from core.config import ConfigError, load_profile
from core.consolidate import ConsolidationResult
from core.fmt import money, pct
from core.models import Profile
from ui.state import Workspace, get_ws
from ui.theme import themed_figure

UNITS = ["Lakhs", "Crores", "Rs"]
_STATE = "_dash"  # session key holding the filter values (survives page switches)


@dataclass
class View:
    """What a dashboard page works with after the filter bar."""

    result: ConsolidationResult
    profile: Optional[Profile]
    data: pd.DataFrame            # filtered rows
    periods: list[pd.Timestamp]   # periods in the selected range
    focus: pd.Timestamp           # the month the KPIs describe
    unit: str
    filters: Filters
    detail: bool                  # employee detail switched on


# ------------------------------------------------------------------ result

def get_result(ws: Workspace) -> Optional[ConsolidationResult]:
    """The session's consolidation result, or an offer to load the last saved run."""
    if ws.result is not None:
        if st.session_state.get("_result_from_store"):
            st.caption("Showing the last saved run from the local database.")
        elif ws.result_stale:
            st.warning("Files, mapping, rules or key changed since the last consolidation. "
                       "The dashboard shows the last run; re-run it on *Validate & consolidate* to refresh.")
        return ws.result
    meta = store.read_table("run_meta")
    if meta is None or meta.empty:
        st.info("No consolidated data yet. Upload, map and run *Validate & consolidate* first.")
        return None
    m = meta.iloc[0]
    st.info(f"No consolidation in this session. The last saved run is from "
            f"{pd.Timestamp(m['run_at']):%d-%b-%Y %H:%M} (profile: {m['profile']}).")
    if st.button("Load last saved run", type="primary"):
        res = store.load_result()
        if res is None:
            st.error("The saved run could not be read. Run the consolidation again.")
            return None
        ws.result = res
        ws.result_signature = ws.signature()
        st.session_state["_result_from_store"] = True
        st.rerun()
    return None


def profile_of(result: ConsolidationResult) -> Optional[Profile]:
    try:
        return load_profile(result.profile_name)
    except ConfigError:
        return None


# ------------------------------------------------------------- filter bar

def _store(result: ConsolidationResult) -> dict:
    """Filter values for this result (reset when a new run arrives)."""
    tag = f"{result.run_at:%Y%m%d%H%M%S%f}"
    s = st.session_state.get(_STATE)
    if not s or s.get("tag") != tag:
        names = [plabel(p) for p in result.periods]
        old = s or {}
        s = {"tag": tag, "range": (names[0], names[-1]), "focus": names[-1],
             "unit": old.get("unit", "Lakhs"), "dims": {}, "detail": old.get("detail", True)}
        st.session_state[_STATE] = s
    return s


def _sync(key: str, field: str, sub: Optional[str] = None) -> None:
    """Widget callback: copy the widget's new value into the stored filters (runs before the rerun)."""
    s = st.session_state[_STATE]
    val = st.session_state[key]
    if sub is None:
        s[field] = tuple(val) if isinstance(val, (list, tuple)) else val
    else:
        s[field][sub] = list(val)


def _bind(key: str, value, field: str, sub: Optional[str] = None) -> dict:
    """Seed a widget from the stored value on every run and sync it back on change.

    Streamlit drops (or keeps stale) widget state when the user switches pages, so
    the stored filters, not the widget, are the source of truth.
    """
    st.session_state[key] = value
    return {"key": key, "on_change": _sync, "args": (key, field, sub)}


def filter_bar(result: ConsolidationResult, show_focus: bool = True, show_range: bool = True) -> View:
    """Global filters in one row above the charts; values are shared by every dashboard page.

    Pages that pick their own periods (Comparison, Bridge) hide the range and focus
    controls; dimension filters, unit and employee detail still apply.
    """
    s = _store(result)
    prof = profile_of(result)
    ps = [pd.Timestamp(p) for p in result.periods]
    labels = {plabel(p): p for p in ps}
    names = list(labels)
    lo, hi = s["range"] if len(s["range"]) == 2 else (names[0], names[-1])
    if lo not in labels or hi not in labels or labels[lo] > labels[hi]:
        lo, hi = names[0], names[-1]
    s["range"] = (lo, hi)
    c1, c2, c3, c4, c5 = st.columns([2.8, 1.2, 1.1, 1.1, 1.5], vertical_alignment="bottom")
    if not show_range:
        lo, hi = names[0], names[-1]
        c1.caption("This page picks its own periods below; dimension filters and units still apply.")
    elif len(names) > 1:
        c1.select_slider("Period range", options=names, **_bind("f_range", (lo, hi), "range"))
    else:
        c1.markdown(f"**Period:** {names[0]}")
    start, end = labels[lo], labels[hi]
    in_range = range_periods(result, start, end)
    opts = [plabel(p) for p in in_range]
    if s["focus"] not in opts:
        s["focus"] = opts[-1]
    focus = labels[s["focus"]]
    if show_focus:
        c2.selectbox("Focus month", opts, **_bind("f_focus", s["focus"], "focus"),
                     help="KPIs, movement and mix describe this month; it is compared with the "
                          "previous month in the data.")

    c3.selectbox("Amounts in", UNITS, **_bind("f_unit", s["unit"], "unit"))
    unit = s["unit"]

    dims = filter_dimensions(result, prof)
    s["dims"] = {k: v for k, v in s["dims"].items() if v and k in dims}
    active = s["dims"]
    with c4.popover(f"Filters{f' ({len(active)})' if active else ''}", width="stretch"):
        st.caption("Narrow every dashboard page to these values. Headcount stays distinct keys per month.")
        for fid in dims[:12]:
            vals = sorted(dim_values(result.data, fid).unique())
            chosen = [x for x in active.get(fid, []) if x in vals]
            s["dims"].setdefault(fid, chosen)
            st.multiselect(result.label(fid), vals, **_bind(f"f_dim_{fid}", chosen, "dims", fid))
    c5.toggle("Show employee detail", **_bind("f_detail", s["detail"], "detail"),
              help="On by default for the dashboard pages: names and IDs appear in lists such as joiners, "
                   "leavers and exceptions. Off: aggregates only. Downloaded reports stay aggregates-only "
                   "unless you also tick the option on Reports & exports. Bank account numbers are never shown.")
    s["dims"] = {k: v for k, v in s["dims"].items() if v}
    flt = Filters(start=start, end=end, dims=dict(s["dims"]))
    data = apply_filters(result, flt)
    st.caption(f"Showing: {flt.describe(result)} · {len(data):,} row(s) · run {result.run_at:%d-%b-%Y %H:%M}"
               + (" · **employee detail on**" if s["detail"] else ""))
    return View(result, prof, data, in_range, focus, unit, flt, s["detail"])


# ------------------------------------------------------------------ tables

def show_amounts(df: pd.DataFrame, money_cols: list[str], unit: str, pct_cols: tuple[str, ...] = ("Change %",),
                 count_cols: tuple[str, ...] = (), blank: str = "not in file") -> pd.DataFrame:
    """Copy of a table with amounts as Indian-grouped text in the unit, % and counts formatted."""
    from core.fmt import inr
    out = df.copy()
    for c in money_cols:
        if c in out:
            out[c] = out[c].map(lambda v: inr(v, unit=unit) if pd.notna(v) else blank)
    for c in pct_cols:
        if c in out:
            out[c] = out[c].map(lambda v: f"{v * 100:+.1f}%" if pd.notna(v) else "")
    for c in count_cols:
        if c in out:
            out[c] = out[c].map(lambda v: "" if pd.isna(v) else f"{v:,.1f}" if v % 1 else f"{int(v):,}")
    return out


def unit_note(unit: str) -> str:
    return {"Rs": "Amounts in Rs.", "Lakhs": "Amounts in Rs lakhs.", "Crores": "Amounts in Rs crores."}[unit]


def period_pair(groups: dict, key: str, default: tuple[str, str]) -> tuple[str, str]:
    """Two selectboxes (base A, compare B) over period labels."""
    opts = list(groups)
    c1, c2 = st.columns(2)
    a = c1.selectbox("Base (A)", opts, index=opts.index(default[0]), key=f"{key}_a")
    b = c2.selectbox("Compare (B)", opts, index=opts.index(default[1]), key=f"{key}_b")
    return a, b


# ------------------------------------------------------------------- cards

def kpi_html(k: KpiValue, unit: str, prev_label: str = "") -> str:
    """KPI card with the change against the previous month (neutral colours: up is not 'good')."""
    if k.is_count:
        val = "" if pd.isna(k.value) else f"{int(k.value):,}"
        dtxt = "" if pd.isna(k.delta) else f"{int(k.delta):+,}"
    else:
        val = money(k.value, unit)
        dtxt = "" if pd.isna(k.delta) else ("-" if k.delta < 0 else "+") + money(abs(k.delta), unit)
    if dtxt:
        arrow = "▲" if k.delta > 0 else "▼" if k.delta < 0 else "■"
        chg = "" if pd.isna(k.change) else f" ({pct(k.change)})"
        sub = f"{arrow} {dtxt}{chg} vs {prev_label}"
    else:
        sub = "no earlier month" if not prev_label else f"not in {prev_label} file"
    return (f'<div class="studio-card"><div class="lbl">{html.escape(k.label)}</div>'
            f'<div class="val">{html.escape(val or "-")}</div><div class="sub">{html.escape(sub)}</div></div>')


def kpi_row(kpis: list[KpiValue], unit: str, prev_label: str) -> None:
    cols = st.columns(len(kpis))
    for col, k in zip(cols, kpis):
        col.markdown(kpi_html(k, unit, prev_label), unsafe_allow_html=True)


def chart(fig, key: Optional[str] = None) -> None:
    """Show a Plotly figure with the studio config, recoloured for the chosen theme."""
    st.plotly_chart(themed_figure(fig), theme=None, config=CONFIG, key=key)


def insight_box(lines: list[str]) -> None:
    if not lines:
        return
    items = "".join(f"<li>{html.escape(x)}</li>" for x in lines)
    st.markdown(f'<div class="studio-card studio-insights"><div class="lbl">What changed</div>'
                f'<ul>{items}</ul></div>', unsafe_allow_html=True)
