"""Page 4: validate, consolidate, reconcile and export the consolidated workbook."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core import store
from core.analytics.summaries import HEADCOUNT, month_summary, overview
from core.consolidate import ConsolidationError, ConsolidationResult, consolidate
from core.fmt import inr
from core.log import get_logger
from core.mapping import blocking_issues
from core.periods import period_issues, period_label
from core.validate import summarise_exceptions
from exports.excel_consolidated import build_consolidated_workbook
from ui.state import Workspace, get_ws
from ui.theme import cards, hero

log = get_logger("ui.consolidate")


def render() -> None:
    """Render the consolidation page."""
    ws = get_ws()
    hero("Validate & consolidate",
         "Combine every mapped month into one table with full lineage, run the checks, reconcile "
         "to the source files and export the consolidated workbook.",
         "Step 4 of 4")
    if not ws.sources:
        st.info("Upload files first.")
        return
    state = ws.ensure_mapping()
    infos = ws.source_infos()

    # ---------------------------------------------------------- pre-flight
    pk_opts = {f.id: f.label for f in state.fields if not f.ignored}
    default_pk = [k for k in ws.effective_primary_key() if k in pk_opts]
    c1, c2 = st.columns([2, 3])
    pk = c1.multiselect("Primary key (composite allowed)", list(pk_opts), default=default_pk,
                        format_func=pk_opts.get,
                        help="Identifies an employee (or record) across months. Headcount = distinct keys.")
    if pk != default_pk:
        ws.primary_key = pk
        st.rerun()
    issues = _preflight(ws, infos, pk)
    with c2:
        if issues:
            st.error("Fix before consolidating:\n\n" + "\n".join(f"- {i}" for i in issues))
        else:
            st.success("Ready: mapping complete, periods confirmed and unique.")
    run = st.button("▶ Run validation & consolidation", type="primary", disabled=bool(issues))
    if run:
        with st.spinner("Consolidating…"):
            try:
                result = consolidate(ws.bundles(), state, ws.profile, ws.rules, pk)
                store.save_result(result)
                ws.result = result
                ws.result_signature = ws.signature()
                st.session_state.pop("_xlsx", None)
                st.session_state.pop("_result_from_store", None)
            except ConsolidationError as exc:
                st.error(str(exc))
            except Exception as exc:  # noqa: BLE001
                log.exception("Consolidation failed")
                st.error(f"Consolidation failed ({type(exc).__name__}). Details are in the log (see *About* in the sidebar).")

    res = ws.result
    if res is None:
        st.caption("No consolidation yet.")
        return
    if ws.result_stale:
        st.warning("Files, mapping, rules or key changed since this run. Re-run to refresh the results.")
    _results(ws, res)


def _preflight(ws: Workspace, infos, pk: list[str]) -> list[str]:
    issues = blocking_issues(ws.mapping, infos, pk)
    srcs = ws.ordered_sources()
    unconf = [s for s in srcs if not s.period_confirmed]
    if unconf:
        issues.append(f"{len(unconf)} period(s) not confirmed on the Upload page.")
    pi = period_issues([s.period for s in srcs])
    if pi["duplicates"]:
        st.warning("More than one file for " + ", ".join(period_label(p) for p in pi["duplicates"])
                   + ". That is fine for separate units; the duplicate-key check will catch overlaps.")
    if pi["missing"]:
        st.warning("Missing month(s): " + ", ".join(period_label(p) for p in pi["missing"]))
    if not pk:
        st.caption("No primary key: headcount will count rows and key checks are skipped.")
    return issues


# ------------------------------------------------------------------ results

def _results(ws: Workspace, res: ConsolidationResult) -> None:
    ov = overview(res)
    errors, warnings = res.count("error"), res.count("warning")
    cards([
        ("Rows consolidated", f"{int(ov['rows']):,}", f"{int(ov['sources'])} source(s), {int(ov['periods'])} month(s)"),
        ("Closing headcount", f"{int(ov['closing_headcount']):,}", f"average {ov['average_headcount']:.1f}"),
        ("Errors", str(errors), "must be reviewed"),
        ("Warnings", str(warnings), f"{res.count('info')} info"),
        ("Reconciliation", "✓ OK" if res.recon_ok else "✗ CHECK", "rows and control totals"),
    ])
    c1, c2 = st.columns([4, 1])
    c1.caption(f"Run at {res.run_at:%d-%b-%Y %H:%M} · saved to the local database on this computer")
    c2.page_link(st.session_state["_pages"]["executive"], label="Open the dashboard →", icon="📈")
    tabs = st.tabs(["Exceptions", "Reconciliation", "Month summary", "Data preview", "⬇ Export workbook"])
    with tabs[0]:
        _exceptions(res)
    with tabs[1]:
        _recon(res)
    with tabs[2]:
        _month(res)
    with tabs[3]:
        _preview(res)
    with tabs[4]:
        _export(ws, res)


def _exceptions(res: ConsolidationResult) -> None:
    exc = res.exceptions
    if exc.empty:
        st.success("No exceptions.")
        return
    summ = summarise_exceptions(exc)
    st.dataframe(summ.rename(columns={"severity": "Severity", "check": "Check", "count": "Count"}),
                 hide_index=True, width="stretch")
    c1, c2, c3 = st.columns(3)
    sev = c1.multiselect("Severity", ["error", "warning", "info"], default=["error", "warning"])
    checks = c2.multiselect("Check", sorted(exc["check"].unique()))
    files = c3.multiselect("File", sorted(exc["file"].unique()))
    view = exc[exc["severity"].isin(sev)]
    if checks:
        view = view[view["check"].isin(checks)]
    if files:
        view = view[view["file"].isin(files)]
    shown = view.copy()
    for c in ("expected", "actual", "difference"):
        shown[c] = shown[c].map(lambda v: inr(v, 2) if pd.notna(v) else "")
    st.dataframe(shown, hide_index=True, width="stretch", height=420, column_config={
        "severity": "Severity", "check": "Check", "period": "Period", "file": "File", "sheet": "Sheet",
        "excel_row": st.column_config.NumberColumn("Excel row", format="%d"), "key": "Key", "name": "Name",
        "field": "Field", "value": "Value", "expected": "Expected", "actual": "Actual",
        "difference": "Difference", "message": "Message"})
    st.caption(f"{len(view):,} of {len(exc):,} exception(s) shown. Every row stays in the consolidated data; "
               "exceptions only describe them.")


def _recon(res: ConsolidationResult) -> None:
    st.markdown("**Row counts** - rows below header = excluded at import + loaded; loaded = consolidated")
    st.dataframe(res.recon_rows.assign(Status=res.recon_rows["Difference"].map(lambda d: "✓" if d == 0 else "✗")),
                 hide_index=True, width="stretch")
    st.markdown("**Control totals** - recomputed from the source columns; the file's own total row is "
                "shown where the file had one")
    t = res.recon_totals.copy()
    t["Status"] = t["Difference"].map(lambda d: "✓" if abs(d) < 0.005 else "✗")
    only_bad = st.toggle("Show only differences", value=False)
    if only_bad:
        t = t[t["Status"] == "✗"]
    for c in ("Source total", "Consolidated total", "Difference", "File's own total row", "Diff vs file total"):
        t[c] = t[c].map(lambda v: inr(v, 2) if pd.notna(v) else "")
    st.dataframe(t, hide_index=True, width="stretch", height=420)


def _month(res: ConsolidationResult) -> None:
    ms = month_summary(res)
    shown = ms.copy()
    labels = [HEADCOUNT if i == HEADCOUNT else res.label(i) for i in ms.index]
    groups = ["" if i == HEADCOUNT else (res.field_map[i].group.value if res.field_map[i].group else "")
              for i in ms.index]
    for c in shown.columns:
        shown[c] = [("not in file" if pd.isna(v) else (f"{int(v):,}" if i == HEADCOUNT else inr(v)))
                    for i, v in zip(ms.index, ms[c])]
    shown.insert(0, "Group", groups)
    shown.index = labels
    st.dataframe(shown, width="stretch", height=min(36 * (len(shown) + 1), 760))
    st.caption("Headcount = distinct primary keys in the month. 'not in file' = the column was absent that month.")


def _preview(res: ConsolidationResult) -> None:
    df = res.data
    periods = [period_label(pd.Timestamp(p).date()) for p in res.periods]
    pick = st.selectbox("Period", ["All"] + periods)
    view = df if pick == "All" else df[df["_period"].map(lambda p: period_label(p.date())) == pick]
    cols = {"_period": "Period", "_key": "Key"} | {f.id: f.label for f in res.fields} | {
        "_file": "Source file", "_sheet": "Sheet", "_src_row": "Excel row"}
    show = view[list(cols)].head(500).rename(columns=cols)
    show["Period"] = show["Period"].dt.strftime("%b-%y")
    st.dataframe(show, hide_index=True, width="stretch", height=460)
    st.caption(f"Showing {len(show):,} of {len(view):,} row(s). Bank account numbers are masked.")


def _export(ws: Workspace, res: ConsolidationResult) -> None:
    company = st.text_input("Company name (printed on the About sheet)", value=st.session_state.get("company", ""))
    st.session_state["company"] = company
    st.caption("Sheets: Consolidated_Data, Month_Summary, Dimension_Summary, Mapping_Used, Reconciliation, "
               "Exceptions, About. Totals and reconciliation use live Excel formulas; amounts use Indian "
               "digit grouping.")
    if st.button("Build workbook"):
        with st.spinner("Writing workbook…"):
            st.session_state["_xlsx"] = build_consolidated_workbook(res, company)
            store.audit("export_consolidated_xlsx", {"rows": len(res.data)})
    data = st.session_state.get("_xlsx")
    if data:
        st.download_button(
            "⬇ Download consolidated workbook (.xlsx)", data,
            file_name=f"Consolidated_{res.profile_name}_{datetime.now():%Y%m%d_%H%M}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
