"""Page 2: column mapping grid, field management, templates and synonyms."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core.config import (
    ConfigError,
    list_templates,
    load_synonyms,
    load_template,
    save_synonyms,
    save_template,
    template_from_json,
)
from core.mapping import (
    NOT_IN_FILE,
    MappingError,
    MappingState,
    SourceInfo,
    add_field,
    blocking_issues,
    confirm_all_suggested,
    confirm_cell,
    delete_field,
    headers_needing_attention,
    ignore_column,
    set_mapping,
    status_counts,
    to_template,
    unassigned_columns,
    update_field,
)
from core.models import FieldRole, FieldType, MappingCell, MeasureGroup
from core.template_io import apply_grid, grid_template, grid_to_csv, grid_to_excel, read_grid
from core.normalize import mask_value
from ui.state import Workspace, _cached_profile, get_ws
from ui.theme import STATUS_STYLE, cards, hero, legend

TYPES = [t.value for t in FieldType]
ROLES = [r.value for r in FieldRole]
NO_GROUP = "-"
GROUPS = [NO_GROUP] + [g.value for g in MeasureGroup]


def _style_key(c: MappingCell) -> str:
    if c.status == "suggested":
        return "suggested" if not c.confirmed else "confirmed"
    return c.status


def render() -> None:
    """Render the mapping page."""
    ws = get_ws()
    hero(
        "Column mapping",
        "Every master field (row) is fed by one column of each file (column). "
        "Rate fields such as BASIC(R) are never merged with earned fields such as BASIC.",
        "Step 2 of 4",
    )
    if not ws.sources:
        st.info(
            "Upload files on the **Upload & periods** page first.\n\n"
            "**Mapping templates (Excel / CSV):** to export or import a template, first upload at least "
            "one sample payroll file. The exported template then shows the real column headings of your "
            "own files, so it always matches the data you upload."
        )
        pages = st.session_state.get("_pages") or {}
        if "upload" in pages:
            st.page_link(pages["upload"], label="Go to Upload & periods →", icon="📤")
        return
    state = ws.ensure_mapping()
    infos = ws.source_infos()
    by_id = {i.source_id: i for i in infos}

    _flash()
    _summary(ws, state, infos)
    _toolbar(ws, state, infos)

    tabs = st.tabs([
        "Mapping grid", "Field details & sums", "Unassigned / ignored",
        "Status matrix", "Templates", "Synonyms",
    ])
    with tabs[0]:
        _grid(ws, state, infos)
    with tabs[1]:
        _field_details(ws, state, by_id)
    with tabs[2]:
        _unassigned(ws, state, infos, by_id)
    with tabs[3]:
        _status_matrix(state)
    with tabs[4]:
        _templates(ws, state, infos)
    with tabs[5]:
        _synonyms(ws, state)


# --------------------------------------------------------------------- helpers

def _flash() -> None:
    for kind, msg in st.session_state.pop("_flash", []):
        getattr(st, kind)(msg)


def _say(kind: str, msg: str) -> None:
    st.session_state.setdefault("_flash", []).append((kind, msg))


def _summary(ws: Workspace, state: MappingState, infos: list[SourceInfo]) -> None:
    counts = status_counts(state)
    to_confirm = counts.get("suggested (to confirm)", 0)
    auto = counts.get("auto", 0) + counts.get("template", 0)
    cards([
        ("Master fields", str(len(state.fields)), f"{len(infos)} source(s)"),
        ("Auto / template", str(auto), "mapped with confidence ≥ "
         f"{state.thresholds_auto:.0f}"),
        ("To confirm", str(to_confirm), f"suggested {state.thresholds_suggest:.0f}-"
         f"{state.thresholds_auto - 1:.0f}"),
        ("Manual", str(counts.get("manual", 0)), f"{counts.get('new', 0)} new field cell(s)"),
        ("Not in file", str(counts.get("missing", 0)), "counted as 0 in sums"),
    ])
    st.write("")
    issues = blocking_issues(state, infos, ws.profile.primary_key)
    if issues:
        with st.container(border=True):
            st.markdown("**Needs attention before consolidation**")
            for i in issues:
                st.markdown(f"- {i}")
    else:
        st.success("Mapping complete: every column is mapped or ignored and all suggestions are confirmed.")
    legend()


def _toolbar(ws: Workspace, state: MappingState, infos: list[SourceInfo]) -> None:
    c1, c2, c3, c4 = st.columns(4)
    n_sugg = status_counts(state).get("suggested (to confirm)", 0)
    if c1.button(f"✔ Confirm all suggestions ({n_sugg})", disabled=not n_sugg, width="stretch"):
        ws.push_undo()
        n = confirm_all_suggested(state)
        ws.editor_version += 1
        _say("success", f"Confirmed {n} suggestion(s).")
        st.rerun()
    if c2.button("↶ Undo last change", disabled=not ws.undo, width="stretch"):
        ws.pop_undo()
        st.rerun()
    with c3.popover("➕ Add field", width="stretch"):
        with st.form("add_field", clear_on_submit=True):
            label = st.text_input("Field name")
            dtype = st.selectbox("Type", TYPES, index=1)
            role = st.selectbox("Class", ROLES, index=2)
            group = st.selectbox("Group", GROUPS[1:], index=len(GROUPS) - 2)
            if st.form_submit_button("Add"):
                try:
                    ws.push_undo()
                    f = add_field(state, label, FieldType(dtype), FieldRole(role), MeasureGroup(group))
                    ws.editor_version += 1
                    _say("success", f"Added field '{f.label}'. Map it in the grid.")
                    st.rerun()
                except MappingError as exc:
                    st.error(str(exc))
    with c4.popover("⟳ Re-run auto-mapping", width="stretch"):
        st.caption("Discards manual decisions and maps again from the template (if loaded), "
                   "exact names, synonyms and fuzzy matching.")
        if st.button("Re-run now", type="primary"):
            _cached_profile.clear()
            ws.remap(ws.template)
            _say("info", "Auto-mapping re-run. Use Undo to go back.")
            st.rerun()


# ------------------------------------------------------------------- grid

def _grid(ws: Workspace, state: MappingState, infos: list[SourceInfo]) -> None:
    flt = st.radio(
        "Show", ["All fields", "Needs attention", "Measures", "Dimensions & identifiers"],
        horizontal=True, label_visibility="collapsed",
    )
    labels = [state.source_labels[i.source_id] for i in infos]
    rows = []
    for f in state.fields:
        cells = [state.cell(i.source_id, f.id) for i in infos]
        attention = any(c.needs_attention or c.status == "new" for c in cells)
        if flt == "Needs attention" and not attention:
            continue
        if flt == "Measures" and f.role != FieldRole.MEASURE:
            continue
        if flt == "Dimensions & identifiers" and f.role == FieldRole.MEASURE:
            continue
        row = {
            "_id": f.id,
            "Status": "".join(STATUS_STYLE[_style_key(c)][2] for c in cells),
            "Field": f.label,
            "Type": f.dtype.value,
            "Class": f.role.value,
            "Group": f.group.value if f.group else NO_GROUP,
            "One-time": f.one_time,
            "Ignore": f.ignored,
            "Delete": False,
        }
        for lbl, c in zip(labels, cells):
            row[lbl] = " + ".join(c.source_cols) if c.source_cols else NOT_IN_FILE
        rows.append(row)
    if not rows:
        st.info("Nothing to show for this filter.")
        return
    base = pd.DataFrame(rows).set_index("_id")

    col_cfg = {
        "Status": st.column_config.TextColumn(
            "Status", disabled=True, width="small",
            help="One dot per file in column order: 🟢 auto/template 🟡 suggested 🟨 confirmed "
                 "🔵 manual 🟣 new field ⚪ not in file",
        ),
        "Field": st.column_config.TextColumn("Master field", help="Rename here; the old name is kept as a synonym."),
        "Type": st.column_config.SelectboxColumn("Type", options=TYPES, width="small"),
        "Class": st.column_config.SelectboxColumn("Class", options=ROLES, width="small"),
        "Group": st.column_config.SelectboxColumn("Group", options=GROUPS, width="small"),
        "One-time": st.column_config.CheckboxColumn("One-time", width="small",
                                                    help="One-time / variable pay (used by the variance bridge)."),
        "Ignore": st.column_config.CheckboxColumn("Ignore", width="small"),
        "Delete": st.column_config.CheckboxColumn("Delete", width="small"),
    }
    for i, lbl in zip(infos, labels):
        opts = [NOT_IN_FILE] + [c.name for c in i.columns]
        opts += [v for v in base[lbl].unique() if v not in opts]  # sums shown as "A + B"
        col_cfg[lbl] = st.column_config.SelectboxColumn(lbl, options=opts, width="medium")

    st.caption("Edit any cell. Choosing a column that is already used elsewhere in that file moves it. "
               "To sum several columns into one field, use *Field details & sums*.")
    edited = st.data_editor(
        base, column_config=col_cfg, hide_index=True, width="stretch",
        height=min(38 * (len(base) + 1) + 4, 760),
        key=f"grid_{ws.editor_version}_{flt}", num_rows="fixed",
    )
    if not edited.equals(base):
        _apply_grid(ws, state, infos, labels, base, edited)


def _apply_grid(ws, state, infos, labels, base: pd.DataFrame, edited: pd.DataFrame) -> None:
    ws.push_undo()
    msgs: list[str] = []
    errors: list[str] = []
    for fid in base.index:
        b, e = base.loc[fid], edited.loc[fid]
        if bool(e["Delete"]):
            msgs += delete_field(state, fid) or [f"Deleted field '{b['Field']}'."]
            continue
        changes = {}
        if e["Field"] != b["Field"]:
            changes["label"] = str(e["Field"])
        if e["Type"] != b["Type"]:
            changes["dtype"] = FieldType(e["Type"])
        if e["Class"] != b["Class"]:
            changes["role"] = FieldRole(e["Class"])
        if e["Group"] != b["Group"]:
            changes["group"] = MeasureGroup(e["Group"]) if e["Group"] not in (NO_GROUP, "", None) else None
        if bool(e["One-time"]) != bool(b["One-time"]):
            changes["one_time"] = bool(e["One-time"])
        if bool(e["Ignore"]) != bool(b["Ignore"]):
            changes["ignored"] = bool(e["Ignore"])
        if changes:
            try:
                update_field(state, fid, **changes)
            except MappingError as exc:
                errors.append(str(exc))
        for info, lbl in zip(infos, labels):
            if e[lbl] == b[lbl]:
                continue
            cols = [] if e[lbl] in (NOT_IN_FILE, None) else [str(e[lbl])]
            try:
                msgs += set_mapping(state, info, fid, cols)
            except MappingError as exc:
                errors.append(str(exc))
    for m in msgs:
        _say("info", m)
    for er in errors:
        _say("error", er)
    ws.editor_version += 1
    st.rerun()


# --------------------------------------------------------------- field details

def _field_details(ws: Workspace, state: MappingState, by_id: dict[str, SourceInfo]) -> None:
    labels = {f.id: f"{f.label}  ({f.role.value}{', ' + f.group.value if f.group else ''})" for f in state.fields}
    fid = st.selectbox("Master field", list(labels), format_func=labels.get, key="detail_field")
    if not fid:
        return
    f = state.field(fid)
    meta = [f"id `{f.id}`", f"type **{f.dtype.value}**", f"class **{f.role.value}**"]
    if f.qualifiers:
        meta.append(f"qualifier **({', '.join(f.qualifiers)})** - only columns with the same qualifier can map here")
    if f.rate_of:
        meta.append(f"rate of **{state.field(f.rate_of).label if any(x.id == f.rate_of for x in state.fields) else f.rate_of}**")
    if f.synonyms:
        meta.append("synonyms: " + ", ".join(f.synonyms[:8]))
    st.caption(" · ".join(meta))

    for sid in state.sources:
        info = by_id.get(sid)
        if info is None:
            continue
        c = state.cell(sid, fid)
        bg, fg, emoji, slabel = STATUS_STYLE[_style_key(c)]
        with st.container(border=True):
            h1, h2 = st.columns([3, 2])
            h1.markdown(
                f"**{state.source_labels[sid]}** &nbsp; <span class='studio-chip' "
                f"style='background:{bg};color:{fg}'>{emoji} {slabel}</span> "
                f"<span class='studio-muted'>{c.method} · confidence {c.confidence:.0f}</span>",
                unsafe_allow_html=True,
            )
            if c.needs_attention and h2.button("Confirm suggestion", key=f"conf_{sid}_{fid}"):
                ws.push_undo()
                confirm_cell(state, sid, fid)
                ws.editor_version += 1
                st.rerun()
            if c.hint:
                st.caption(c.hint)
            names = [x.name for x in info.columns]
            sel = st.multiselect(
                "Source column(s) - select several to sum them into this field",
                names, default=[x for x in c.source_cols if x in names], key=f"ms_{ws.editor_version}_{sid}_{fid}",
            )
            if sel != c.source_cols:
                ws.push_undo()
                try:
                    for m in set_mapping(state, info, fid, sel):
                        _say("info", m)
                except MappingError as exc:
                    _say("error", str(exc))
                ws.editor_version += 1
                st.rerun()
            if c.source_cols:
                rows = []
                for name in c.source_cols:
                    col = info.col(name)
                    if not col:
                        continue
                    samples = col.samples
                    if f.sensitive and not col.sensitive:
                        samples = [str(mask_value(s)) for s in samples]
                    rows.append({"Column": f"{col.letter}: {col.name}", "Detected type": col.inferred_type,
                                 "Filled rows": col.non_null, "Sample values": ", ".join(samples)})
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


# --------------------------------------------------------------- unassigned

def _unassigned(ws, state: MappingState, infos: list[SourceInfo], by_id) -> None:
    un = unassigned_columns(state, infos)
    if not un:
        st.success("No unassigned columns.")
    field_opts = {f.id: f.label for f in state.fields}
    for sid, cols in un.items():
        st.markdown(f"**{state.source_labels[sid]}**")
        for col in cols:
            c1, c2, c3 = st.columns([2, 2, 1])
            c1.markdown(f"`{col}`")
            target = c2.selectbox("Map to", [""] + list(field_opts), format_func=lambda x: field_opts.get(x, "- choose field -"),
                                  key=f"un_{sid}_{col}", label_visibility="collapsed")
            if target:
                ws.push_undo()
                try:
                    for m in set_mapping(state, by_id[sid], target, [col]):
                        _say("info", m)
                except MappingError as exc:
                    _say("error", str(exc))
                ws.editor_version += 1
                st.rerun()
            if c3.button("Ignore", key=f"ig_{sid}_{col}"):
                ws.push_undo()
                ignore_column(state, sid, col)
                ws.editor_version += 1
                st.rerun()
    st.divider()
    st.markdown("**Ignored columns** (excluded from consolidation, listed in the audit)")
    any_ign = False
    for sid in state.sources:
        for col in state.ignored.get(sid, []):
            any_ign = True
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"{state.source_labels[sid]} - `{col}`")
            if c2.button("Restore", key=f"restore_{sid}_{col}"):
                ws.push_undo()
                state.ignored[sid].remove(col)
                ws.editor_version += 1
                st.rerun()
    if not any_ign:
        st.caption("None.")
    st.divider()
    st.markdown("**Ignore a mapped column**")
    c1, c2, c3 = st.columns([2, 2, 1])
    sid = c1.selectbox("File", state.sources, format_func=lambda s: state.source_labels[s], key="ign_src")
    mapped = sorted(state.assigned_columns(sid))
    col = c2.selectbox("Column", mapped, key="ign_col")
    if c3.button("Ignore column", disabled=not col):
        ws.push_undo()
        ignore_column(state, sid, col)
        ws.editor_version += 1
        st.rerun()


# --------------------------------------------------------------- status matrix

def _status_matrix(state: MappingState) -> None:
    st.caption("Colour-coded view of every cell: source column, confidence and method.")
    data, styles = {}, {}
    for sid in state.sources:
        lbl = state.source_labels[sid]
        data[lbl], styles[lbl] = [], []
        for f in state.fields:
            c = state.cell(sid, f.id)
            key = _style_key(c)
            text = " + ".join(c.source_cols) if c.source_cols else "not in file"
            if c.source_cols:
                text += f"  ·  {c.confidence:.0f} {c.method}"
            data[lbl].append(text)
            bg, fg, _, _ = STATUS_STYLE[key]
            styles[lbl].append(f"background-color:{bg};color:{fg}")
    idx = [f.label for f in state.fields]
    df = pd.DataFrame(data, index=idx)
    sty = pd.DataFrame(styles, index=idx)
    st.dataframe(df.style.apply(lambda _: sty, axis=None), width="stretch",
                 height=min(36 * (len(df) + 1), 900))


# ------------------------------------------------------------------ templates

def _templates(ws: Workspace, state: MappingState, infos: list[SourceInfo]) -> None:
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Save current mapping as a template**")
        name = st.text_input("Template name", value=f"{ws.profile_name}_mapping")
        if st.button("Save template", type="primary"):
            try:
                t = to_template(state, infos, name, ws.profile_name)
                path = save_template(t)
                ws.template = t
                _say("success", f"Saved template '{path.stem}' ({len(t.entries)} header rule(s)).")
                st.rerun()
            except ConfigError as exc:
                st.error(str(exc))
        stem = f"{name or 'mapping'}_{datetime.now():%Y%m%d}"
        st.markdown("**Export template**")
        st.caption("Same layout as the Mapping grid: one row per master field, one column per file. "
                   "Check or edit it in Excel, then import it back.")
        with st.container(horizontal=True, gap="small", key="tpl_exports"):
            st.download_button(
                "Excel", lambda: grid_to_excel(state, infos, name or "mapping"), file_name=f"{stem}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore",
                icon=":material/table_view:", key="tpl_xlsx",
                help="Mapping grid as a workbook, with dropdowns and an About sheet with instructions.")
            st.download_button(
                "CSV", lambda: grid_to_csv(state, infos), file_name=f"{stem}.csv", mime="text/csv",
                on_click="ignore", icon=":material/csv:", key="tpl_csv",
                help="Mapping grid as a CSV file (same columns as the Excel file).")
    with c2:
        st.markdown("**Load a template**")
        saved = list_templates()
        pick = st.selectbox("Saved templates", [""] + saved, format_func=lambda x: x or "- choose -")
        up = st.file_uploader("…or import a template file (Excel or CSV)", type=["xlsx", "xlsm", "csv", "json"],
                              key="tpl_upload",
                              help="Use a file exported here (Mapping grid layout). JSON files from older "
                                   "versions are still accepted.")
        tpl = None
        grid = None
        try:
            if up is not None:
                if up.name.lower().endswith(".json"):
                    tpl = template_from_json(up.getvalue())
                else:
                    grid = read_grid(up.getvalue(), up.name, state.fields)
            elif pick:
                tpl = load_template(pick)
        except (ConfigError, OSError) as exc:
            st.error(str(exc))
        if grid is not None:
            labels = set(state.source_labels.values())
            match = [lb for lb in grid.file_labels if lb in labels]
            st.caption(f"Read **{up.name}**: {len(grid.fields)} field(s) kept, {len(grid.deleted)} marked Delete, "
                       f"{len(match)} of {len(grid.file_labels)} file column(s) match the loaded files.")
            if not match:
                st.warning("None of the file columns match the loaded files, so the file will be applied as "
                           "heading rules (like a template).")
            if st.button("Apply this file to the mapping grid", type="primary", key="tpl_apply_grid",
                         help="Sets the Mapping grid exactly as the file says. Use Undo to go back."):
                try:
                    new_state, notes = apply_grid(grid, ws.profile, infos)
                except ConfigError as exc:
                    st.error(str(exc))
                else:
                    ws.replace_mapping(new_state, grid_template(grid, ws.profile_name))
                    _say("success", f"Applied '{up.name}' to the mapping grid. Use Undo to go back.")
                    for n in notes:
                        _say("info", n)
                    st.rerun()
        if tpl is not None:
            if tpl.profile_name != ws.profile_name:
                st.warning(f"Template was made for profile '{tpl.profile_name}', current profile is '{ws.profile_name}'.")
            need = headers_needing_attention(tpl, infos)
            if need:
                st.info("Headers not covered by this template (will need attention):\n\n" + "\n".join(
                    f"- **{k}**: {', '.join(v)}" for k, v in need.items()))
            else:
                st.caption("Every header in the loaded files is covered by this template.")
            if st.button("Apply template (re-maps all files)"):
                ws.remap(tpl)
                _say("success", f"Applied template '{tpl.name}'. Use Undo to go back.")
                st.rerun()
    if ws.template is not None:
        st.caption(f"Active template: **{ws.template.name}** (saved {ws.template.created_at:%d-%b-%Y %H:%M})")


# ------------------------------------------------------------------ synonyms

def _synonyms(ws: Workspace, state: MappingState) -> None:
    st.caption("Extra names that should map to a field. Saved in your user folder (synonyms.json) and used the next time "
               "auto-mapping runs. Synonyms carrying a qualifier such as (R) are only allowed on fields with "
               "the same qualifier.")
    user_syn = load_synonyms()
    prof_ids = {f.id for f in ws.profile.fields}
    rows = [{"Field id": f.id, "Field": f.label,
             "Synonyms (comma separated)": ", ".join(user_syn.get(f.id, []))}
            for f in state.fields if f.id in prof_ids]
    df = pd.DataFrame(rows)
    edited = st.data_editor(
        df, hide_index=True, width="stretch", disabled=["Field id", "Field"], key="syn_editor",
        height=min(36 * (len(df) + 1), 700),
    )
    if st.button("Save synonyms"):
        new = {r["Field id"]: [s.strip() for s in str(r["Synonyms (comma separated)"]).split(",") if s.strip()]
               for _, r in edited.iterrows()}
        new = {k: v for k, v in new.items() if v}
        try:
            from core.config import load_profile
            load_profile(ws.profile_name, synonyms=new)  # validates qualifier rule
            save_synonyms(new)
            _cached_profile.clear()
            st.success("Synonyms saved. Use *Re-run auto-mapping* to apply them.")
        except ConfigError as exc:
            st.error(str(exc))
