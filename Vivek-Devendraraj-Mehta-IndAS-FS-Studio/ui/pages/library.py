"""Library: your own notes / disclosures, face line items and mapping rows - shared by all companies."""
import pandas as pd
from nicegui import ui

from engine.coa import cf_options, tax_options
from engine.library import KIND_EDIT, KIND_FORM, KIND_LINE, KIND_ROW, edit_target

from ..components import card, confirm, grid, refresh_grid, select_col, text_col
from ..dialogs import custom_row_dialog, face_line_dialog, line_label, new_note_dialog
from ..shell import frame, refresh
from ..state import STATE


@ui.page("/library")
def library_page():
    page = frame("library", "Library", "Your own formats - available to every company, in mapping, the checklist, Document Studio, the template and outputs",
                 need_company=False)
    if page is None:
        return
    with page.actions:
        ui.button("Note / disclosure", icon="add", on_click=lambda: new_note_dialog(lambda: ui.navigate.reload())).props("unelevated color=primary no-caps")
        ui.button("Face line item", icon="add", on_click=lambda: face_line_dialog(lambda: ui.navigate.reload())).props("flat no-caps")
        ui.button("Mapping row", icon="add", on_click=lambda: custom_row_dialog(lambda: ui.navigate.reload())).props("flat no-caps")
    cos = {c["id"]: c["name"] for c in STATE.companies()}
    with page:
        with ui.tabs().props("dense align=left no-caps").classes("w-full") as tabs:
            t_map = ui.tab("Mapping library", icon="account_tree")
            t_notes = ui.tab("Notes & disclosures", icon="description")
            t_own = ui.tab("My items", icon="collections_bookmark")
        with ui.tab_panels(tabs, value=t_map).classes("w-full bg-transparent"):
            with ui.tab_panel(t_map).classes("p-0"):
                standard_editor()
            with ui.tab_panel(t_notes).classes("p-0"):
                notes_editor()
            with ui.tab_panel(t_own).classes("p-0"):
                own_items(cos)


def own_items(cos):
    if True:
        for kind, title, cols in (
                (KIND_FORM, "Notes & disclosures", {"ID": lambda x: x["id"], "Title": lambda x: x["title"], "Type": lambda x: x.get("kind", ""),
                                                    "Placement": lambda x: x["attach_to"] or "Separate note",
                                                    "Checklist question": lambda x: x.get("question_text", ""), "Ties": lambda x: str(len(x.get("ties", [])))}),
                (KIND_LINE, "Face line items", {"Code": lambda x: x["code"], "Line item": lambda x: x["label"], "Statement": lambda x: x["statement"],
                                                "After": lambda x: line_label(x["insert_after"]), "Note title": lambda x: x.get("note_title", ""),
                                                "Cash flow": lambda x: "Working capital" if x.get("cf_wc") else "Manual"}),
                (KIND_ROW, "Mapping rows", {"Map ID": lambda x: x["id"], "Row": lambda x: x["row"], "Line": lambda x: line_label(x["line_code"]),
                                            "Keywords": lambda x: x.get("keywords", ""), "Scope": lambda x: cos.get(x.get("company"), "All companies")})):
            names = STATE.db.templates(kind)
            if not names:
                with ui.row().classes("w-full items-center gap-2 card p-3 mb-2"):
                    ui.label(title).classes("font-semibold")
                    ui.label("none yet").classes("hint")
                continue
            with card(title, f"{len(names)} item(s)"):
                items = [STATE.db.get_template(kind, n) for n in names]
                df = pd.DataFrame([{k: f(x) for k, f in cols.items()} | {"_name": n} for x, n in zip(items, names)])
                g = grid(df.drop(columns="_name"), [text_col(c, flex=1, minWidth=120) for i, c in enumerate(cols)],
                         height=min(90 + 33 * len(df), 360), selection="multiple")

                async def delete(kind=kind, g=g, df=df):
                    rows = await g.get_selected_rows()
                    if not rows:
                        ui.notify("Tick items to delete", type="warning")
                        return
                    picked = [df.iloc[r["_rid"]]["_name"] for r in rows]

                    from ..change_flow import change_dialog
                    its = [(kind, n, STATE.db.get_template(kind, n)) for n in picked]
                    if kind == KIND_LINE:
                        its += [(KIND_ROW, rn, STATE.db.get_template(KIND_ROW, rn)) for rn in STATE.db.templates(KIND_ROW)
                                if STATE.db.get_template(KIND_ROW, rn).get("line_code") in picked]
                    rids = [x["id"] for k_, _, x in its if k_ == KIND_ROW]
                    change_dialog(f"Delete {len(picked)} item(s) from the current year on", its, retire_ids=rids or None, end=True,
                                  on_done=lambda **_: ui.navigate.reload())
                ui.button("Delete ticked", icon="delete_outline", on_click=delete).props("flat dense no-caps")


def _edit(key, **kw):
    """Every library change goes through scope (this company / selected / all), impact preview and apply (current and later years)."""
    from ..change_flow import change_dialog
    what = ", ".join(f"{k} = {v}" for k, v in kw.items())
    change_dialog(f"Change {key.split(':', 1)[-1]}: {what}"[:120], [(KIND_EDIT, key, kw)], on_done=lambda **_: ui.navigate.reload())


def _after_edit():
    """Library changed: rebuild the configuration and refresh this year's mapping captions / lines so every statement follows."""
    STATE.library_changed()
    if STATE.has and len(STATE.pack["Mapping"]):
        mp = STATE.pack["Mapping"]
        new = STATE.mapper.to_mapping(mp.reindex(columns=["GL Code", "Map ID", "Source"]).fillna(""), STATE.captions())
        if "CF Class" in mp.columns:
            new["CF Class"] = new["GL Code"].map(dict(zip(mp["GL Code"], mp["CF Class"]))).fillna("")
        lost = int(((mp["Map ID"] != "") & ~mp["Map ID"].isin(new.loc[new["Map ID"] != "", "Map ID"])).sum())
        STATE.save("Mapping", new, "Library", "Mapping refreshed after a library edit")
        if lost:
            ui.notify(f"{lost} GL(s) used a hidden row and are now not mapped - map them again", type="warning")
    refresh()


def standard_editor():
    """Every mapping row, note and disclosure - standard and own - editable; edits are kept separately (Reset = back to standard)."""
    cfg = STATE.cfg
    edits = {edit_target(n) for n in STATE.db.templates(KIND_EDIT)}
    cfo = cf_options(cfg)
    lines = {it["code"]: f"{it['label']} ({it['code']})" for s in cfg["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
    used = {}
    if STATE.R is not None:
        used = STATE.R.tb.groupby("Map ID")["GL Code"].count().to_dict()
    with card("Mapping library", f"{len(cfg['master']['leaves'])} rows · double-click a cell to edit · Statement line: double-click to move"):
        def rows_df():
            c = STATE.cfg
            ed = {edit_target(n) for n in STATE.db.templates(KIND_EDIT)}
            return pd.DataFrame([{"ID": x["id"], "Note": x["note"], "Row": x["row"], "Movement / part": x.get("detail", ""),
                                  "Statement line": lines.get(x["line_code"], x["line_code"]), "Keywords": x.get("keywords", ""),
                                  "Cash flow": cfo.get(x.get("cf_class", ""), ""), "CF section": x.get("cf_section", ""),
                                  "Current / non-current": x.get("cnc", ""), "Tax class": x.get("tax_class", ""),
                                  "SOCIE column": x.get("socie_column", ""), "SOCIE movement": x.get("socie_movement", ""), "GLs": used.get(x["id"], 0),
                                  "Edited": "Yes" if f"row:{x['id']}" in ed else ""} for x in c["master"]["leaves"]])
        df = {"d": rows_df()}
        cols = [text_col("ID", width=105, pinned="left"), text_col("Note", width=200), text_col("Row", width=260, editable=True),
                text_col("Movement / part", width=170, editable=True, headerTooltip="Equity: the SOCIE movement (e.g. Final dividend). Assets: Gross / Accumulated depreciation"),
                text_col("Statement line", width=260), text_col("Keywords", width=260, editable=True, headerTooltip="Auto-mapping words, separated by |"),
                select_col("Cash flow", list(cfo.values()), header="CF row (override)", width=200,
                           headerTooltip="Moves the GL's movement out of working capital into this cash flow row"),
                text_col("CF section", width=230, headerTooltip="Worked out from the statement line and the CF row - not typed"),
                text_col("Current / non-current", width=150, headerTooltip="Worked out from the Balance Sheet section of the statement line"),
                select_col("Tax class", tax_options(STATE.cfg)[1:] + ["Not applicable"], width=200,
                           headerTooltip="Default tax class for GLs mapped here - chart of accounts and its tax class totals"),
                text_col("SOCIE column", width=170, headerTooltip="Equity rows: the SOCIE column (the row itself)"),
                text_col("SOCIE movement", width=170, headerTooltip="Equity rows: the SOCIE movement - edit it in 'Movement / part'"),
                text_col("GLs", width=70), text_col("Edited", width=80)]
        q = ui.input(placeholder="Filter (e.g. dividend, GST, lease)").props("outlined dense clearable").classes("w-72")

        def changed(i, col, val):
            rid = df["d"].iloc[i]["ID"]
            fld = {"Row": "row", "Movement / part": "detail", "Keywords": "keywords", "Tax class": "tax_class"}.get(col)
            if fld:
                _edit(f"row:{rid}", **{fld: (val or "").strip()})
            elif col == "Cash flow":
                _edit(f"row:{rid}", cf_class={v: k for k, v in cfo.items()}.get(val, ""))
            df["d"] = rows_df()
        g = grid(df["d"], cols, height=420, on_change=changed, selection="multiple", extra={"suppressRowClickSelection": True})
        q.on_value_change(lambda: g.run_grid_method("setGridOption", "quickFilterText", q.value or ""))

        def dbl(e):
            a = e.args
            if a.get("colId") != "Statement line" or not a.get("data"):
                return
            rid = a["data"]["ID"]
            with ui.dialog() as d, ui.card().classes("w-[560px]"):
                ui.label(f"Move {rid} · {a['data']['Row']}").classes("text-lg font-semibold")
                sel = ui.select(lines, label="Statement line (the note follows the line)", with_input=True).props("outlined").classes("w-full")

                def go():
                    if sel.value:
                        _edit(f"row:{rid}", line_code=sel.value)
                        df["d"] = rows_df()
                        refresh_grid(g, df["d"])
                    d.close()
                with ui.row().classes("w-full justify-end"):
                    ui.button("Cancel", on_click=d.close).props("flat")
                    ui.button("Move", on_click=go).props("unelevated color=primary")
            d.open()
        g.on("cellDoubleClicked", dbl)

        async def ticked():
            return [r["ID"] for r in await g.get_selected_rows()]

        async def hide():
            ids = await ticked()
            if not ids:
                ui.notify("Tick the rows to retire", type="warning")
                return
            from ..change_flow import change_dialog
            change_dialog(f"Retire {len(ids)} mapping row(s): {', '.join(ids[:6])}", [(KIND_EDIT, f"row:{rid}", {"hidden": True}) for rid in ids],
                          retire_ids=ids, on_done=lambda **_: ui.navigate.reload())

        async def reset():
            ids = await ticked()
            for rid in ids:
                for n in STATE.db.templates(KIND_EDIT):
                    if edit_target(n) == f"row:{rid}":
                        STATE.db.delete_template(KIND_EDIT, n)
            if ids:
                _after_edit()
                ui.navigate.reload()
        with ui.row().classes("gap-2"):
            ui.button("Retire ticked", icon="visibility_off", on_click=hide).props("flat dense no-caps").tooltip("Not offered in mapping from the current year; its GLs move to the row you choose")
            ui.button("Reset ticked to standard", icon="restart_alt", on_click=reset).props("flat dense no-caps")
            hidden = [k for k in STATE.db.templates(KIND_EDIT) if k.startswith("row:") and (STATE.db.get_template(KIND_EDIT, k) or {}).get("hidden")]
            if hidden:
                def unhide():
                    for k in hidden:
                        e = STATE.db.get_template(KIND_EDIT, k)
                        e.pop("hidden", None)
                        STATE.db.save_template(KIND_EDIT, k, e)
                    _after_edit()
                    ui.navigate.reload()
                ui.button(f"Show {len(hidden)} hidden row(s)", icon="visibility", on_click=unhide).props("flat dense no-caps")


def notes_editor():
    cfg = STATE.cfg
    edits = {edit_target(n) for n in STATE.db.templates(KIND_EDIT)}
    with ui.column().classes("w-full gap-4"):
        with card("Notes", "Double-click a title to rename", "w-full"):
            notes = {}
            for x in cfg["master"]["leaves"]:
                notes.setdefault(x["note_id"], x["note"])
            nd = pd.DataFrame([{"Note": k, "Title": v, "Edited": "Yes" if f"note:{k}" in edits else ""} for k, v in notes.items()])
            gn = grid(nd, [text_col("Note", width=90), text_col("Title", flex=1, editable=True), text_col("Edited", width=90)], height=300)
            gn.on("cellValueChanged", lambda e: _edit(f"note:{e.args['data']['Note']}", title=(e.args.get("newValue") or "").strip()))
        with card("Disclosures", "Double-click an ID to edit its layout in the note builder; a title or question to change it", "w-full"):
            qs = {q["id"]: f"{q['id']} {q['question'][:60]}" for q in cfg["forms"]["questions"]}
            fd = pd.DataFrame([{"ID": f["id"], "Title": f["title"], "Switched on by": qs.get(f.get("question", ""), ""),
                                "Edited": "Yes" if f"form:{f['id']}" in edits else ""} for f in cfg["forms"]["forms"]])
            gf = grid(fd, [text_col("ID", width=170), text_col("Title", flex=1, editable=True), select_col("Switched on by", list(qs.values()), width=420),
                           text_col("Edited", width=90)], height=300, selection="multiple", extra={"suppressRowClickSelection": True})

            async def retire_forms():
                ids = [r["ID"] for r in await gf.get_selected_rows()]
                if not ids:
                    ui.notify("Tick the disclosures to retire", type="warning")
                    return
                from ..change_flow import change_dialog
                change_dialog(f"Retire {len(ids)} disclosure(s): {', '.join(ids[:5])}", [(KIND_EDIT, f"form:{i}", {"retired": True}) for i in ids],
                              on_done=lambda **_: ui.navigate.reload())
            ui.button("Retire ticked", icon="visibility_off", on_click=retire_forms).props("flat dense no-caps").tooltip(
                "Not printed from the current year on; earlier years unchanged")

            def fchg(e):
                a = e.args
                if a.get("colId") == "Title":
                    _edit(f"form:{a['data']['ID']}", title=(a.get("newValue") or "").strip())
                elif a.get("colId") == "Switched on by":
                    _edit(f"form:{a['data']['ID']}", question=str(a.get("newValue") or "").split(" ")[0])
            gf.on("cellValueChanged", fchg)

            def open_builder(e):
                if e.args.get("colId") != "ID" or not e.args.get("data"):
                    return
                from ..note_builder import note_builder
                f = next((x for x in STATE.cfg["forms"]["forms"] if x["id"] == e.args["data"]["ID"]), None)
                if f:
                    note_builder(f, lambda: ui.navigate.reload())
            gf.on("cellDoubleClicked", open_builder)
