"""Dashboard page: Data quality - exceptions, reconciliation, field coverage and completeness."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import charts
from core.analytics.dashboard import plabel
from core.analytics.quality import (
    completeness, exceptions_matrix, presence_matrix, quality_summary, recon_by_period,
)
from core.fmt import inr, pct
from core.validate import summarise_exceptions
from ui.dash import chart, filter_bar, get_result
from ui.state import get_ws
from ui.theme import cards, hero

PERSONAL_COLS = ["key", "name", "value"]


def render() -> None:
    """Render the Data Quality page."""
    ws = get_ws()
    hero("Data quality",
         "How trustworthy the consolidated data is: exceptions by check and month, reconciliation to the "
         "source files, which fields each month's file carried, and how complete they are.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False)
    months = {plabel(p) for p in v.periods}
    st.caption("This page follows the period range; dimension filters do not apply to file-level checks.")

    q = quality_summary(res)
    exc = res.exceptions[res.exceptions["period"].isin(months)] if len(res.exceptions) else res.exceptions
    n_err = int((exc["severity"] == "error").sum())
    n_warn = int((exc["severity"] == "warning").sum())
    n_info = int((exc["severity"] == "info").sum())
    rp = recon_by_period(res)
    rp = rp[rp["Period"].isin(months)]
    pm = presence_matrix(res)[[c for c in presence_matrix(res).columns if c in months]]
    every = int(pm.all(axis=1).sum()) if len(pm.columns) else 0
    rows = int(res.data["_period"].isin(v.periods).sum())
    cards([
        ("Rows", f"{rows:,}", f"{len(v.periods)} month(s)"),
        ("Errors", f"{n_err:,}", "must be reviewed"),
        ("Warnings", f"{n_warn:,}", f"{n_info:,} info"),
        ("Rows without errors", pct(q["clean_share"]), f"{int(q['error_rows']):,} row(s) with an error (all months)"),
        ("Reconciliation", "✓ OK" if (rp["Status"] == "OK").all() else "✗ CHECK", "rows and control totals"),
        ("Field coverage", f"{every} / {len(pm)}", "fields in every month's file"),
    ])
    st.write("")

    # ------------------------------------------------------------ exceptions
    c1, c2 = st.columns([2, 3])
    real = exc[exc["severity"].isin(["error", "warning", "info"])]
    with c1:
        if real.empty:
            st.success("No exceptions in the selected months.")
        else:
            chart(charts.severity_bars(summarise_exceptions(real), "Exceptions by check"), "dq_sev")
    with c2:
        mat = exceptions_matrix(res)
        mat = mat[[c for c in mat.columns if c in months]] if len(mat) else mat
        mat = mat[mat.sum(axis=1) > 0] if len(mat) else mat
        if len(mat):
            chart(charts.count_heatmap(mat, "Errors and warnings by month"), "dq_heat")
        else:
            st.success("No errors or warnings in any month of the range.")

    # -------------------------------------------------------- reconciliation
    st.markdown("#### Reconciliation by month")
    st.dataframe(rp.assign(Status=rp["Status"].map({"OK": "✓ OK", "CHECK": "✗ CHECK"})),
                 hide_index=True, width="stretch")
    bad = res.recon_totals
    bad = bad[(bad["Difference"].abs() >= 0.005) & bad["Period"].isin(months)] if len(bad) else bad
    if len(bad):
        st.error(f"{len(bad)} control total(s) differ from the source. Details on *Validate & consolidate* → "
                 "Reconciliation.")
    else:
        st.caption("Every consolidated control total equals its source total (and the file's own total row "
                   "where the file had one).")

    # --------------------------------------------------------- coverage
    st.markdown("#### Field coverage and completeness")
    c1, c2 = st.columns([3, 2])
    with c1:
        show_all = st.toggle("Show fields present in every month too", value=False, key="dq_all")
        sub = pm if show_all else pm[~pm.all(axis=1)]
        if sub.empty:
            st.success("Every field is in every month's file.")
        else:
            chart(charts.presence_heatmap(sub, [res.label(i) for i in sub.index],
                                          "Which month's file carried each field"), "dq_pm")
            st.caption("Grey = not in file: the month is blank for that field, never zero.")
    with c2:
        comp = completeness(res)
        comp = comp[comp["Rows in file"] > 0].sort_values(["Fill rate", "Field"])
        st.dataframe(
            comp[["Field", "Type", "Months in file", "Rows in file", "Blank", "Fill rate"]],
            hide_index=True, width="stretch", height=420,
            column_config={"Fill rate": st.column_config.ProgressColumn(
                "Fill rate", min_value=0.0, max_value=1.0, format="percent")})
        st.caption("All months. Numbers treat a blank cell as 0, so gaps show mainly in text and date fields.")

    # ----------------------------------------------------------- detail
    with st.expander(f"Exception detail ({len(exc):,})"):
        if exc.empty:
            st.caption("Nothing to show.")
            return
        c1, c2 = st.columns(2)
        sev = c1.multiselect("Severity", ["error", "warning", "info"], default=["error", "warning"], key="dq_sev_f")
        checks = c2.multiselect("Check", sorted(exc["check"].unique()), key="dq_chk_f")
        view = exc[exc["severity"].isin(sev)]
        if checks:
            view = view[view["check"].isin(checks)]
        view = view.copy()
        for c in ("expected", "actual", "difference"):
            view[c] = view[c].map(lambda x: inr(x, 2) if pd.notna(x) else "")
        if not v.detail:
            view = view.drop(columns=PERSONAL_COLS)
            st.caption("IDs, names and cell values are hidden. Turn on *Show employee detail* at the top of the page "
                       "to see them.")
        st.dataframe(view, hide_index=True, width="stretch", height=380)
