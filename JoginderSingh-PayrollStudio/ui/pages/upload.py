"""Page 1: upload files, confirm periods, then (if needed) adjust sheets and header rows.

Layout, top to bottom:
  1. profile and file uploader
  2. summary cards
  3. Periods - one compact, editable row per file/sheet (month, year, confirmed)
     with "Confirm all" above it and "Continue to column mapping" below it
  4. File details - one collapsed section per file (sheets, header row, preview),
     opened only when something needs checking
"""

from __future__ import annotations

import calendar
import hashlib
from datetime import date

import pandas as pd
import streamlit as st

from core.config import list_profiles
from core.ingest import IngestError, load_workbook_bytes, plan_sheets, preview
from core.periods import fy_label, period_issues, period_label
from ui.state import LoadedSource, Workspace, get_ws
from ui.theme import cards, hero

MONTH_NAMES = list(calendar.month_abbr)[1:]


@st.cache_data(show_spinner=False, max_entries=64)
def _load(file_name: str, content: bytes):
    return load_workbook_bytes(file_name, content)


def render() -> None:
    """Render the upload page."""
    ws = get_ws()
    hero(
        "Upload & periods",
        "Add monthly files, confirm each period, and open a file's details only if something needs checking.",
        "Step 1 of 4",
    )
    _profile_picker(ws)
    _uploader(ws)
    if not ws.files:
        st.info("Upload one file per month, or one workbook with a sheet per month "
                "(.xlsx, .xls, .xlsm, .csv) to begin. You can also mix both.")
        label = ("Load dummy sales data (6 months, FY 2025-26)" if ws.profile_name == "generic"
                 else "Load dummy sample data (12 files, FY 2025-26)")
        with st.container(horizontal=True):
            if st.button(label):
                _load_samples(ws)
                st.rerun()
            if ws.profile_name != "generic" and st.button("Load dummy sample workbook (1 file, 12 month sheets)"):
                _load_samples(ws, workbook=True)
                st.rerun()
        return
    _summary(ws)
    _multi_sheet_note(ws)
    issues = _period_editor(ws)
    if st.button("Continue to column mapping →", type="primary", disabled=not ws.sources):
        if issues:
            st.warning("Some periods are unconfirmed or duplicated - you can still map, but fix them before consolidation.")
        st.switch_page(st.session_state["_pages"]["mapping"])

    st.divider()
    st.subheader("File details")
    st.caption("Open a file to choose its sheets, change the header row or look at the first 20 rows. "
               "Most files need nothing here.")

    def _first_period(sha: str):
        ps = [s.period for s in ws.sources.values() if s.sha == sha and s.period]
        return (not ps, min(ps) if ps else date.max, ws.files[sha].file_name)

    for sha in sorted(ws.files, key=_first_period):
        _file_panel(ws, sha)


def _profile_picker(ws: Workspace) -> None:
    profiles = list_profiles()
    c1, c2 = st.columns([1, 3])
    idx = profiles.index(ws.profile_name) if ws.profile_name in profiles else 0
    choice = c1.selectbox(
        "Field profile", profiles, index=idx,
        help="Payroll uses the reference payroll layout. Generic builds fields from your headers "
             "(sales, expenses, vendor data).",
    )
    if choice != ws.profile_name:
        ws.profile_name = choice
        for sha, sheets in ws.selected.items():
            for sh in sheets:
                ws.add_source(sha, sh)
        ws.mapping = None
        ws.mapping_stale = True
        st.rerun()
    c2.caption(ws.profile.description)


def _uploader(ws: Workspace) -> None:
    key = f"uploader_{st.session_state.get('_upl_ver', 0)}"
    files = st.file_uploader(
        "Monthly files, or one workbook with a sheet per month", type=["xlsx", "xls", "xlsm", "csv"],
        accept_multiple_files=True, key=key,
        help="Each sheet of a workbook whose sheets share the same column headings is treated as a "
             "separate month. Summary, notes and empty sheets are left out automatically.",
    )
    if not files:
        return
    added = 0
    for f in files:
        try:
            added += _add_file(ws, f.name, f.getvalue())
        except IngestError as exc:
            st.error(str(exc))
    if added:
        st.session_state["_upl_ver"] = st.session_state.get("_upl_ver", 0) + 1
        st.toast(f"Added {added} file(s)")
        st.rerun()


def _add_file(ws: Workspace, name: str, content: bytes) -> bool:
    """Load one file into the workspace; returns False if it was already loaded.

    A workbook with several sheets that share their column headings (for example
    one sheet per month) loads every such sheet as a separate source.
    """
    wb = _load(name, content)
    if wb.sha256 in ws.files:
        return False
    ws.files[wb.sha256] = wb
    plan = plan_sheets(wb)
    ws.skipped[wb.sha256] = plan.skipped if plan.multi else {}
    ws.sync_sheets(wb.sha256, plan.sheets)
    return True


def _multi_sheet_note(ws: Workspace) -> None:
    """One line per workbook whose sheets were loaded as separate months."""
    for sha, wb in ws.files.items():
        if not ws.is_multi_sheet(sha):
            continue
        n = len(ws.selected[sha])
        left = ws.skipped.get(sha, {})
        why = ""
        if left:
            why = " Left out: " + "; ".join(f"*{s}* ({r})" for s, r in left.items()) + "."
        st.info(f"📚 **{wb.file_name}**: {n} sheets loaded as separate months.{why} "
                "To add or remove a sheet, open the file under *File details* below.")


def _load_samples(ws: Workspace, workbook: bool = False) -> None:
    """Load the generated dummy files for the profile (creating them on first use).

    ``workbook``: the same 12 months as one workbook with one sheet per month.
    """
    from core.paths import SAMPLE_FILES_DIR

    if workbook:
        from sample_data.generate import write_workbook
        folder = SAMPLE_FILES_DIR / "payroll_workbook"
        paths = sorted(folder.glob("*.xlsx")) if folder.exists() else []
        for p in paths or [write_workbook(folder)]:
            try:
                _add_file(ws, p.name, p.read_bytes())
            except IngestError as exc:
                st.error(str(exc))
        return
    if ws.profile_name == "generic":
        from sample_data.generate_sales import write_sales_files as writer
        folder = SAMPLE_FILES_DIR / "sales"
    else:
        from sample_data.generate import write_files as writer
        folder = SAMPLE_FILES_DIR / "payroll"
    exts = {".xlsx", ".xls", ".xlsm", ".csv"}
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in exts) if folder.exists() else []
    if not paths:
        paths = writer(folder)
    for p in paths:
        try:
            _add_file(ws, p.name, p.read_bytes())
        except IngestError as exc:
            st.error(str(exc))


def _summary(ws: Workspace) -> None:
    srcs = ws.ordered_sources()
    rows = sum(s.table.row_count for s in srcs)
    excluded = sum(len(s.table.excluded) for s in srcs)
    periods = [s.period for s in srcs if s.period]
    span = f"{period_label(min(periods))} to {period_label(max(periods))}" if periods else "-"
    confirmed = sum(s.period_confirmed for s in srcs)
    cards([
        ("Files", str(len(ws.files)), f"{len(srcs)} sheet(s) selected"),
        ("Rows loaded", f"{rows:,}", f"{excluded} row(s) excluded with reason"),
        ("Period span", span, fy_label(min(periods), ws.profile.fy_start_month) if periods else ""),
        ("Periods confirmed", f"{confirmed}/{len(srcs)}", "confirm them in the table below"),
    ])
    st.write("")


# --------------------------------------------------------------------- periods

def _editor_key(srcs: list[LoadedSource]) -> str:
    """Editor widget key: changes when the set of sheets changes or after 'Confirm all',
    so the table never re-applies stale edits to different rows."""
    sig = hashlib.sha1("|".join(s.source_id for s in srcs).encode()).hexdigest()[:10]
    return f"period_editor_{sig}_{st.session_state.get('_period_ver', 0)}"


def _bump_editor() -> None:
    st.session_state["_period_ver"] = st.session_state.get("_period_ver", 0) + 1


def _period_editor(ws: Workspace) -> list[str]:
    """One compact row per file/sheet: month, year and confirmed are edited in place."""
    st.subheader("Periods")
    srcs = ws.ordered_sources()
    unconf = [s for s in srcs if not s.period_confirmed]
    missing = [s for s in srcs if not s.period]

    c1, c2, c3 = st.columns([1.3, 1.3, 3])
    c1.button(
        f"✅ Confirm all {len(unconf)} period(s)" if unconf else "✅ All periods confirmed",
        type="primary" if unconf else "secondary",
        disabled=not unconf or bool(missing),
        on_click=_confirm_all, args=(ws,),
        help="Accept every detected period at once. Change any wrong month in the table first.",
    )
    c2.button("Clear all confirmations", disabled=not any(s.period_confirmed for s in srcs),
              on_click=_unconfirm_all, args=(ws,))
    if missing:
        c3.warning(f"{len(missing)} sheet(s) have no detected period - set the month and year in the table.")
    else:
        c3.caption("Check the Month and Year columns; correct any row in place, then tick it or use "
                   "*Confirm all*.")

    fy = ws.profile.fy_start_month
    base = pd.DataFrame([{
        "File": s.file_name,
        "Sheet": s.sheet,
        "Month": MONTH_NAMES[s.period.month - 1] if s.period else None,
        "Year": s.period.year if s.period else None,
        "Confirmed": bool(s.period_confirmed),
        "FY": fy_label(s.period, fy) if s.period else "",
        "Rows": s.table.row_count,
        "Detected from": (s.table.period_guess.source or "-") if s.table.period_guess else "-",
    } for s in srcs], index=[s.source_id for s in srcs])

    edited = st.data_editor(
        base,
        key=_editor_key(srcs),
        hide_index=True,
        width="stretch",
        height=min(35 * (len(base) + 1) + 3, 520),
        disabled=["File", "Sheet", "FY", "Rows", "Detected from"],
        column_config={
            "File": st.column_config.TextColumn(width="medium"),
            "Sheet": st.column_config.TextColumn(width="small"),
            "Month": st.column_config.SelectboxColumn(options=MONTH_NAMES, required=True, width="small"),
            "Year": st.column_config.NumberColumn(min_value=2000, max_value=2100, step=1, format="%d",
                                                  required=True, width="small"),
            "FY": st.column_config.TextColumn(width="small"),
            "Rows": st.column_config.NumberColumn(format="%d", width="small"),
            "Detected from": st.column_config.TextColumn(width="medium"),
            "Confirmed": st.column_config.CheckboxColumn(width="small",
                                                         help="Tick when the month and year are right."),
        },
    )
    if _apply_period_edits(ws, srcs, edited):
        st.rerun()

    issues: list[str] = []
    pi = period_issues([s.period for s in srcs])
    if pi["duplicates"]:
        msg = "Duplicate period(s): " + ", ".join(period_label(p) for p in pi["duplicates"])
        st.error(msg + " - two sheets cannot be the same month. Correct the Month / Year above.")
        issues.append(msg)
    if pi["missing"]:
        msg = "Missing month(s) in the range: " + ", ".join(period_label(p) for p in pi["missing"])
        st.warning(msg)
        issues.append(msg)
    still = sum(not s.period_confirmed for s in srcs)
    if still:
        issues.append(f"{still} unconfirmed")
    return issues


def _apply_period_edits(ws: Workspace, srcs: list[LoadedSource], edited: pd.DataFrame) -> bool:
    """Write table edits back to the sources; True if anything changed."""
    changed = False
    by_id = {s.source_id: s for s in srcs}
    for sid, row in edited.iterrows():
        s = by_id.get(sid)
        if s is None:
            continue
        month, year = row.get("Month"), row.get("Year")
        new_p = s.period
        if month in MONTH_NAMES and pd.notna(year):
            new_p = date(int(year), MONTH_NAMES.index(month) + 1, 1)
        conf = bool(row.get("Confirmed")) and new_p is not None
        if new_p != s.period:
            s.period = new_p
            changed = True
        if conf != s.period_confirmed:
            s.period_confirmed = conf
            changed = True
    return changed


def _confirm_all(ws: Workspace) -> None:
    """Button callback (runs before the page re-renders)."""
    for s in ws.sources.values():
        if s.period:
            s.period_confirmed = True
    _bump_editor()


def _unconfirm_all(ws: Workspace) -> None:
    for s in ws.sources.values():
        s.period_confirmed = False
    _bump_editor()


# ---------------------------------------------------------------- file details

def _file_panel(ws: Workspace, sha: str) -> None:
    wb = ws.files[sha]
    sheets = list(wb.sheets)
    srcs = [s for s in ws.sources.values() if s.sha == sha]
    label = f"📄 {wb.file_name}  -  " + ", ".join(
        f"{s.sheet}: {period_label(s.period)}{' ✓' if s.period_confirmed else ''}" for s in srcs
    )
    with st.expander(label, expanded=False):
        c1, c2 = st.columns([4, 1])
        sel = c1.multiselect(
            "Sheets to load", sheets, default=ws.selected.get(sha, []), key=f"sheets_{sha}",
            help="Sheet names may differ between files; choose the ones holding the data. "
                 "Choose several sheets to treat each one as a separate month.",
        )
        left = {s: r for s, r in ws.skipped.get(sha, {}).items() if s not in ws.selected.get(sha, [])}
        if left:
            c1.caption("Not loaded: " + "; ".join(f"{s} ({r})" for s, r in left.items())
                       + ". Add a sheet above if it does hold monthly data.")
        if c2.button("Remove file", key=f"rm_{sha}"):
            ws.remove_file(sha)
            _bump_editor()
            st.rerun()
        if sel != ws.selected.get(sha, []):
            try:
                ws.sync_sheets(sha, sel)
            except IngestError as exc:
                st.error(str(exc))
            _bump_editor()
            st.rerun()
        for src in sorted((s for s in ws.sources.values() if s.sha == sha), key=lambda s: s.sheet):
            _sheet_panel(ws, src)


def _sheet_panel(ws: Workspace, src: LoadedSource) -> None:
    t = src.table
    st.markdown(f"**Sheet `{src.sheet}`** · period {period_label(src.period)}"
                f"{' (confirmed)' if src.period_confirmed else ' (not confirmed yet)'} - "
                "change it in the Periods table above.")
    c1, _ = st.columns([1.1, 3.5])
    hdr = c1.number_input(
        "Header row", min_value=1, max_value=max(1, len(ws.files[src.sha].sheets[src.sheet])),
        value=t.header_row, key=f"hdr_{src.source_id}",
        help=f"Auto-detected: row {src.header_auto}. Rows above it are treated as titles.",
    )
    if hdr != t.header_row:
        try:
            ws.add_source(src.sha, src.sheet, int(hdr))
        except IngestError as exc:
            st.error(str(exc))
        _bump_editor()
        st.rerun()

    g = t.period_guess
    detected = f"Detected from **{g.detail}**" if g and g.period else "⚠️ Period not detected - set it in the Periods table."
    st.caption(
        f"{detected} · {t.row_count:,} rows loaded · {t.title_rows} title row(s) skipped · "
        f"{len(t.columns)} columns · {len(t.dropped_columns)} blank column(s) dropped · "
        f"{len(t.excluded)} row(s) excluded"
    )
    for w in t.warnings:
        st.warning(w)
    tabs = st.tabs(["Preview (20 rows)", "Excluded rows", "Columns"])
    with tabs[0]:
        st.dataframe(preview(t, 20), hide_index=True, width="stretch")
    with tabs[1]:
        if len(t.excluded):
            st.dataframe(t.excluded.rename(columns={"_src_row": "Excel row", "reason": "Reason"}),
                         hide_index=True)
        else:
            st.caption("No rows excluded.")
        if t.dropped_columns:
            st.caption("Dropped columns: " + ", ".join(t.dropped_columns))
    with tabs[2]:
        st.dataframe(
            pd.DataFrame([{
                "Column": c.letter, "Header": c.name, "Type": c.inferred_type,
                "Filled": c.non_null, "Samples": ", ".join(c.samples[:3]),
                "Masked": "yes" if c.sensitive else "",
            } for c in t.columns]),
            hide_index=True, width="stretch",
        )
