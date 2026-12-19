"""Document Studio: everything that prints, in one place. Outline (drag to reorder) · live preview (click anything to edit) · properties."""
import pandas as pd
from nicegui import ui

from engine.docstyle import report_set, set_style, style
from engine.html_render import render_html
from engine.report_model import _paras, build_document, custom_table, finalize, note_blocks, prepare, ratio_blocks

from ..components import card, confirm, empty, grid, num_col, text_col
from ..dialogs import face_line_dialog, face_lines, new_note_dialog
from ..doc_editors import edit_text_value, ns_get, ns_set, open_edit, para_dialog, rename_row, text_box
from ..disc_editor import delete as del_disc
from ..disc_editor import disclosure_editor
from ..disc_editor import move as move_disc
from ..disc_editor import toggle_hide
from ..shell import frame, refresh
from ..state import STATE

SECS = {"doc": "Full document", "stm": "Statements", "notes": "Notes", "disc": "Disclosures", "pol": "Policies", "board": "Board's Report",
        "resp": "Responsibility", "ratio": "Ratios"}
STMTS = ["Cover", "Balance Sheet", "Statement of Profit and Loss", "Statement of Changes in Equity", "Statement of Cash Flows"]


def text_dialog(title, value, on_save, multiline=False):
    with ui.dialog() as d, ui.card().classes("w-[640px]"):
        ui.label(title).classes("text-lg font-semibold")
        i = (ui.textarea(value=value).props("outlined autogrow autofocus") if multiline else ui.input(value=value).props("outlined autofocus")).classes("w-full")
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", on_click=lambda: (on_save(i.value), d.close())).props("unelevated color=primary")
    d.open()


@ui.page("/studio")
def studio_page(sec: str = "doc", item: str = ""):
    page = frame("studio", "Document Studio", "Click anything in the preview to edit it · drag items in the outline to reorder", nav_open=False)
    if page is None:
        return
    if STATE.R is None:
        return
    S = {"sec": sec if sec in SECS else "doc", "item": item}
    with page.actions:
        ui.button("Note / disclosure", icon="add", on_click=lambda: new_note_dialog(lambda: ui.navigate.reload())).props("unelevated color=primary no-caps")
        ui.button("Face line item", icon="add", on_click=lambda: face_line_dialog(lambda: ui.navigate.reload())).props("flat no-caps")

        def mark_all():
            todo = [n["group"] for n in STATE.R.notes if ns_get(n["group"], "Status") != "Reviewed"]
            if not todo:
                ui.notify("Every note is already marked Reviewed", type="info")
                return
            confirm("Mark all notes reviewed", f"{len(todo)} note(s) will be marked Reviewed. Each change is logged in the audit trail.",
                    lambda: (ns_set({k: {"Status": "Reviewed"} for k in todo}, f"{len(todo)} note(s) marked Reviewed"), ui.navigate.reload()),
                    yes="Mark reviewed")
        ui.button("Mark all reviewed", icon="done_all", on_click=mark_all).props("flat no-caps").tooltip("Sign off every note in one step")
    with page:
        tog = ui.toggle(SECS, value=S["sec"]).props("no-caps spread unelevated toggle-color=primary").classes("w-full card p-1")
        with ui.row().classes("w-full gap-3 no-wrap items-start"):
            left = ui.column().classes("card w-[280px] flex-none gap-1 max-h-[78vh] overflow-auto")
            mid = ui.column().classes("flex-1 min-w-0 max-h-[78vh] overflow-auto")
            right = ui.column().classes("card w-[420px] flex-none gap-2 max-h-[78vh] overflow-auto")

    # ------------------------------------------------------------------ outline items per section
    def items():
        R, p = STATE.R, STATE.pack
        s = S["sec"]
        if s == "doc":
            rs = report_set(p, STATE.cfg)
            return [(r["Key"], r["Report"], "📄" if str(r["Source"]).startswith("App") else "📎") for _, r in rs.iterrows()
                    if str(r["Include"]).lower() == "yes"], False
        if s == "stm":
            return [(x, x, "") for x in STMTS], False
        if s == "notes":
            ic = {"Reviewed": "🟢", "Prepared": "🟡"}
            return [(n["group"], f"{n['no']}. {n['title']}", ic.get(ns_get(n["group"], "Status"), "⚪")) for n in R.notes], False
        if s == "disc":
            from engine.forms import active_forms
            act = active_forms(p, STATE.cfg)
            d = p["Disclosures"]
            sub = d[(d["Form ID"] == "") | d["Form ID"].isin(act)].sort_values("Order")
            groups = {n["group"]: n["no"] for n in R.notes}
            return [(str(ix), d.at[ix, "Title"] + (f"  → note {groups[d.at[ix, 'Note Key']]}" if d.at[ix, "Note Key"] in groups else ""),
                     "🙈" if str(d.at[ix, "Hidden"]).lower() == "yes" else "") for ix in sub.index], True
        if s in ("pol", "resp"):
            types = ("corporate", "policy") if s == "pol" else ("mrs", "drs")
            n = p["Narratives"]
            sub = n[n["Type"].str.lower().isin(types)].sort_values(["Type", "Order"])
            return [(str(ix), f"[{n.at[ix, 'Type']}] {n.at[ix, 'Title']}", "🙈" if str(n.at[ix, "Hidden"]).lower() == "yes" else "") for ix in sub.index], True
        if s == "board":
            b = p["Board_Report"].sort_values("Order")
            return [(str(ix), b.at[ix, "Section"], "🙈" if str(b.at[ix, "Hidden"]).lower() == "yes" else "") for ix in b.index], True
        return [("ratios", "Ratio analysis", "")], False

    def sheet_of():
        return {"disc": "Disclosures", "pol": "Narratives", "resp": "Narratives", "board": "Board_Report"}.get(S["sec"])

    @ui.refreshable
    def outline():
        its, sortable = items()
        if not its:
            empty("description", "Nothing here", "Use the buttons at the top to add.")
            return
        if S["item"] not in [k for k, _, _ in its]:
            S["item"] = its[0][0]
        ui.label("Outline" + (" · drag to reorder" if sortable else "")).classes("hint")
        col = ui.column().classes("w-full gap-0")
        with col:
            for k, lab, icon in its:
                with ui.element("div").classes(f"outline-item {'sel' if k == S['item'] else ''}").on("click", lambda k=k: pick(k)) as el:
                    if sortable:
                        ui.icon("drag_indicator").classes("drag")
                    if icon:
                        ui.label(icon)
                    ui.label(lab).classes("text-sm")
                    if sortable:
                        with ui.context_menu():
                            ui.menu_item("Move up", on_click=lambda k=k: reorder_one(k, -1))
                            ui.menu_item("Move down", on_click=lambda k=k: reorder_one(k, 1))
                            ui.menu_item("Hide / show", on_click=lambda k=k: hide(k))
                            ui.menu_item("Delete", on_click=lambda k=k: remove(k))
                el.key = k
        if sortable:
            keys = [k for k, _, _ in its]

            def ended(e):
                order = keys[:]
                order.insert(e.new_index, order.pop(e.old_index))
                save_order([int(x) for x in order])
            col.make_sortable(on_end=ended)
        if S["sec"] in ("pol", "resp", "board"):
            ui.button("Add", icon="add", on_click=add_text).props("flat dense no-caps color=primary").classes("mt-2")
        if S["sec"] == "disc":
            ui.button("Free-text disclosure", icon="add", on_click=add_free).props("flat dense no-caps color=primary").classes("mt-2")

    def save_order(order):
        sh = sheet_of()
        df = STATE.pack[sh].copy()
        for n, ix in enumerate(order, 1):
            df.at[ix, "Order"] = n
        STATE.save(sh, df, "Move", "Order changed (drag)")
        refresh()
        draw()

    def reorder_one(k, step):
        keys = [int(x) for x, _, _ in items()[0]]
        i = keys.index(int(k))
        j = i + step
        if 0 <= j < len(keys):
            keys[i], keys[j] = keys[j], keys[i]
            save_order(keys)

    def hide(k):
        sh = sheet_of()
        if sh == "Disclosures":
            toggle_hide(int(k))
        else:
            df = STATE.pack[sh].copy()
            df.at[int(k), "Hidden"] = "" if str(df.at[int(k), "Hidden"]).lower() == "yes" else "Yes"
            STATE.save(sh, df, "Hide / show", str(k))
            refresh()
        draw()

    def remove(k):
        sh = sheet_of()
        if sh == "Disclosures":
            del_disc(int(k), draw)
            return
        confirm("Delete?", "This paragraph will be removed (a backup version is kept).",
                lambda: (STATE.backup("Before delete", "Auto"), STATE.save(sh, STATE.pack[sh].drop(index=int(k)), "Delete", str(k)), refresh(), draw()),
                "Delete", danger=True)

    def add_text():
        sh = sheet_of()
        df = STATE.pack[sh]
        row = {c: "" for c in df.columns}
        row["Order"] = float(pd.to_numeric(df["Order"], errors="coerce").max() or 0) + 1
        if sh == "Narratives":
            row.update({"Type": "Policy" if S["sec"] == "pol" else "MRS", "Title": "New paragraph"})
        else:
            row["Section"] = "New section"
        STATE.save(sh, pd.concat([df, pd.DataFrame([row])], ignore_index=True), "Add", "New paragraph")
        S["item"] = str(STATE.pack[sh].index[-1])
        refresh()
        draw()

    def add_free():
        d = STATE.pack["Disclosures"]
        row = {c: "" for c in d.columns} | {"Order": float(pd.to_numeric(d["Order"], errors="coerce").max() or 0) + 1, "Title": "New disclosure"}
        STATE.save("Disclosures", pd.concat([d, pd.DataFrame([row])], ignore_index=True), "Add", "Free-text disclosure")
        S["item"] = str(STATE.pack["Disclosures"].index[-1])
        refresh()
        draw()

    # ------------------------------------------------------------------ preview
    def blocks():
        R, p, cfg, s, it = STATE.R, STATE.pack, STATE.cfg, S["sec"], S["item"]
        if s == "doc":
            return build_document(R, p, cfg)
        bl = _blocks(R, p, cfg, s, it)
        prepare(R, p, cfg)
        finalize(bl, R, p)
        return bl

    def _blocks(R, p, cfg, s, it):
        prepare(R, p, cfg)
        if s == "stm":
            return [b for b in build_document(R, p, cfg, [it]) if b["t"] != "pb"]
        if s == "notes":
            n = next((n for n in R.notes if n["group"] == it), None)
            return note_blocks(R, n, p) if n else []
        if s == "disc":
            d = next((x for x in R.disclosure_notes if str(x.get("ix")) == it), None)
            if d:
                ed = {"k": "disc", "ix": d["ix"]}
                b = [{"t": "h2", "text": f"{d['no']}. {d['title']}", "edit": ed}] + _paras(d["text"], R.ctx, edit=ed)
                return b + ([dict(custom_table(d["table"]), edit=ed)] if d.get("table") else [])
            for n in R.notes:
                if any(str(a.get("ix")) == it for a in R.note_attachments.get(n["group"], [])):
                    return note_blocks(R, n, p)
            return [{"t": "p", "text": "Hidden, or switched off in the checklist - not printed."}]
        if s == "pol":
            return [b for b in build_document(R, p, cfg, ["Notes"]) if b["t"] != "pb"][:200]
        if s == "board":
            return [b for b in build_document(R, p, cfg, ["Board's Report"]) if b["t"] != "pb"]
        if s == "resp":
            b = [x for x in build_document(R, p, cfg, ["Management Responsibility Statement"]) if x["t"] != "pb"]
            n = p["Narratives"]
            for ix, r in n[n["Type"].str.lower() == "drs"].sort_values("Order").iterrows():
                b += [{"t": "p", "text": f"{r['Title']} {r['Text']}", "edit": {"k": "nar", "ix": ix}}]
            return b
        return ratio_blocks(R, cfg["settings"]["ratio_variance_threshold_pct"])

    @ui.refreshable
    def preview():
        sel = None
        if S["sec"] == "disc":
            sel = {"k": "disc", "ix": S["item"]}
        elif S["sec"] in ("pol", "resp"):
            sel = {"k": "nar", "ix": S["item"]}
        elif S["sec"] == "board":
            sel = {"k": "br", "ix": S["item"]}
        ui.html(render_html(blocks(), editable=True, selected=sel, style=style(STATE.pack, STATE.cfg), pages=S["sec"] == "doc"),
                sanitize=False).classes("w-full")

    def clicked(e):
        a = e.args if isinstance(e.args, dict) else (e.args[0] if e.args else {})
        k = a.get("k")
        if S["sec"] == "doc" or k in ("txt", "lbl", "num", "sheet", "company", "sign", "cover", "layout", "ratio"):
            open_edit(a, draw)
            return
        if k == "face":
            code = a.get("code")
            it = next((it for _, it in face_lines() if it["code"] == code), None)
            if it:
                text_dialog(f"Face label · {it['label']}", ns_get(code, "Face Label") or it["label"],
                            lambda v: (ns_set({code: {"Face Label": "" if v == it["label"] else v}}, f"Face label {code}"), draw()))
        elif k == "row":
            text_dialog("Row caption", a.get("label", ""), lambda v: (rename_row(a["line"], a["label"], v.strip()), draw()))
        elif k == "note":
            S["sec"], S["item"] = "notes", a.get("key")
            tog.value = "notes"
            draw()
        elif k == "disc":
            S["sec"], S["item"] = "disc", str(a.get("ix"))
            tog.value = "disc"
            draw()
        elif k in ("nar", "br"):
            n = STATE.pack["Narratives"]
            ix = int(a.get("ix"))
            if k == "nar":
                S["sec"] = "resp" if str(n.at[ix, "Type"]).lower() in ("mrs", "drs") else "pol"
            else:
                S["sec"] = "board"
            S["item"] = str(ix)
            tog.value = S["sec"]
            draw()
    ui.on("fsedit", clicked)

    # ------------------------------------------------------------------ properties
    @ui.refreshable
    def props():
        R, s, it = STATE.R, S["sec"], S["item"]
        ui.label("Properties").classes("card-title")
        if s == "doc":
            doc_props()
            return
        if s == "stm":
            key = {"Balance Sheet": "BS", "Statement of Profit and Loss": "PL"}.get(it)
            if not key:
                ui.label("Built automatically from the notes and schedules." if it != "Cover" else "The cover uses Company & people.").classes("hint")
                ui.button("Open " + ("Company & people" if it == "Cover" else "Checklist & forms → Schedules"),
                          on_click=lambda: ui.navigate.to("/company" if it == "Cover" else "/checklist?tab=schedules")).props("flat no-caps")
                return
            ui.label("Rename face line items (blank = Schedule III wording). Or click a line in the preview.").classes("hint")
            rows = [{"Code": x["code"], "Standard": x["label"], "Your label": ns_get(x["code"], "Face Label")} for _, x in face_lines(key)
                    if x["code"] in R.lines and (R["values"][x["code"]]["CY"] or R["values"][x["code"]]["PY"])]

            def ch(pos, col, val):
                r = rows[pos]
                ns_set({r["Code"]: {"Face Label": (val or "").strip()}}, f"Face label {r['Code']}")
                preview.refresh()
            grid(pd.DataFrame(rows), [text_col("Standard", flex=1), text_col("Your label", editable=True, flex=1)], height=440, on_change=ch)
            cust = [x for _, x in face_lines(key) if x.get("custom")]
            if cust:
                ui.label("Your custom line items are in the Library.").classes("hint")
            return
        if s == "notes":
            n = next((n for n in R.notes if n["group"] == it), None)
            if not n:
                return
            with ui.tabs().props("dense").classes("w-full") as tb:
                a = ui.tab("Note")
                b = ui.tab("Rows")
                c = ui.tab("GLs")
            with ui.tab_panels(tb, value=a).classes("w-full"):
                with ui.tab_panel(a).classes("p-0 gap-2"):
                    std = STATE.cfg["layout"]["notes"].get(n["group"], {}).get("title") or n["title"]
                    t = ui.input("Note title", value=ns_get(n["group"], "Note Title") or n["title"]).props("outlined dense").classes("w-full")
                    t.on("blur", lambda: (ns_set({n["group"]: {"Note Title": "" if t.value == std else t.value}}, "Note title"), draw()))
                    for code in n["codes"]:
                        if code in R.lines:
                            lab = R.lines[code]["item"]["label"]
                            fl = ui.input(f"Face label · {lab[:40]}", value=ns_get(code, "Face Label") or lab).props("outlined dense").classes("w-full")
                            fl.on("blur", lambda e, code=code, lab=lab, fl=fl: (ns_set({code: {"Face Label": "" if fl.value == lab else fl.value}}, "Face label"), draw()))
                    text_box("Text below the table", ns_get(n["group"], "Note Text"),
                             lambda: edit_text_value("Text below the table", ns_get(n["group"], "Note Text"),
                                                     lambda v: (ns_set({n["group"]: {"Note Text": v}}, "Note text"), draw())))
                    with ui.row().classes("w-full no-wrap gap-2"):
                        stt = ui.select(["Draft", "Prepared", "Reviewed"], value=ns_get(n["group"], "Status") or "Draft", label="Review status").props("outlined dense").classes("w-40")
                        stt.on_value_change(lambda e: (ns_set({n["group"]: {"Status": e.value}}, f"Status {e.value}"), outline.refresh()))
                        cm = ui.input("Reviewer comment", value=ns_get(n["group"], "Reviewer Comment")).props("outlined dense").classes("flex-1")
                        cm.on("blur", lambda: ns_set({n["group"]: {"Reviewer Comment": cm.value}}, "Comment"))
                    ui.label("Notes are numbered automatically in the order their lines appear on the face. "
                             "Add tables or text with 'Note / disclosure' → placement inside this note.").classes("hint")
                with ui.tab_panel(b).classes("p-0"):
                    rows = []
                    for code in n["codes"]:
                        for i, s_ in enumerate(R.lines.get(code, {"subs": []})["subs"], 1):
                            rows.append({"Line": code, "Order": i, "Caption": s_["label"], "Old": s_["label"], "CY": s_["CY"]})
                    if not rows:
                        ui.label("Built from schedules.").classes("hint")
                    else:
                        df = pd.DataFrame(rows)

                        def ch(pos, col, val):
                            r = df.iloc[pos]
                            if col == "Caption":
                                rename_row(r["Line"], r["Old"], (val or "").strip())
                            else:
                                df.at[df.index[pos], "Order"] = float(val or 0)
                                rank = {(x["Line"], x["Old"]): float(x["Order"]) for _, x in df.iterrows()}
                                mp = STATE.pack["Mapping"].copy()
                                mp["_k"] = [rank.get((lc, sh), 999) for lc, sh in zip(mp["Line Code"], mp["Sub-head"])]
                                STATE.save("Mapping", mp.sort_values("_k", kind="stable").drop(columns="_k"), "Order", "Row order")
                                refresh()
                            preview.refresh()
                        grid(df, [num_col("Order", editable=True, width=80, d=0), text_col("Caption", editable=True, flex=2), num_col("CY", width=110)],
                             height=360, on_change=ch)
                        ui.label("Edit the caption, or change Order to move a row. New rows come from mapping GLs (Map TB → Custom row).").classes("hint")
                with ui.tab_panel(c).classes("p-0"):
                    gl = R.tb[R.tb["Line Code"].isin(n["codes"])][["GL Code", "GL Name", "Sub-head", "Final CY", "Final PY"]]
                    grid(gl, [text_col("GL Code", width=110), text_col("GL Name", flex=2), num_col("Final CY", width=120), num_col("Final PY", width=120)],
                         height=380)
            return
        if s == "disc":
            ix = int(it)
            disclosure_editor(ix, on_change=lambda: (preview.refresh(), outline.refresh()))
            keys = [int(k) for k, _, _ in items()[0]]
            with ui.row().classes("gap-1"):
                ui.button(icon="arrow_upward", on_click=lambda: (move_disc(ix, -1, keys), draw())).props("flat dense").tooltip("Move up")
                ui.button(icon="arrow_downward", on_click=lambda: (move_disc(ix, 1, keys), draw())).props("flat dense").tooltip("Move down")
                ui.button(icon="visibility_off", on_click=lambda: hide(str(ix))).props("flat dense").tooltip("Hide / show")
                ui.button(icon="delete_outline", on_click=lambda: remove(str(ix))).props("flat dense").tooltip("Delete")
            return
        if s in ("pol", "resp", "board"):
            sh = sheet_of()
            df = STATE.pack[sh]
            ix = int(it)
            if ix not in df.index:
                return
            tcol, xcol = ("Title", "Text") if sh == "Narratives" else ("Section", "Content")

            def sv(col, val):
                d = STATE.pack[sh].copy()
                if str(d.at[ix, col]) != str(val):
                    d.at[ix, col] = val
                    STATE.save(sh, d, "Edit", f"{col}")
                    refresh()
                    draw()
            t = ui.input("Title", value=df.at[ix, tcol]).props("outlined dense").classes("w-full")
            t.on("blur", lambda: sv(tcol, t.value))
            if sh == "Narratives":
                opts = ["Corporate", "Policy"] if s == "pol" else ["MRS", "DRS"]
                cur = next((o for o in opts if o.lower() == str(df.at[ix, "Type"]).lower()), opts[0])
                ui.select(opts, value=cur, label="Type", on_change=lambda e: sv("Type", e.value)).props("outlined dense").classes("w-full")
            text_box("Text", df.at[ix, xcol], lambda: para_dialog(sh, ix, draw))
            with ui.row().classes("gap-1"):
                ui.button(icon="arrow_upward", on_click=lambda: reorder_one(it, -1)).props("flat dense").tooltip("Move up")
                ui.button(icon="arrow_downward", on_click=lambda: reorder_one(it, 1)).props("flat dense").tooltip("Move down")
                ui.button(icon="visibility_off", on_click=lambda: hide(it)).props("flat dense").tooltip("Hide / show")
                ui.button(icon="delete_outline", on_click=lambda: remove(it)).props("flat dense").tooltip("Delete")
            return
        ui.label("Click a ratio's reason in the preview, or below, to write it. Required above the threshold; optional otherwise.").classes("hint")
        from ..doc_editors import ratio_dialog
        for r in R.ratios:
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.label(r["name"]).classes("flex-1 text-sm")
                v = "" if r["variance"] is None else f"{r['variance']:.1f}%"
                kind = "err" if r["needs_reason"] and not str(r["explanation"]).strip() else "mute"
                ui.html(f'<span class="pill {kind}">{v}</span>', sanitize=False)
                ui.button(icon="edit", on_click=lambda r=r: ratio_dialog(r["name"], lambda: (preview.refresh(), props.refresh()))).props("flat round dense")

    def doc_props():
        st = style(STATE.pack, STATE.cfg)
        th = STATE.cfg["doc_themes"]
        ui.label("Click any title, sentence, label or number in the document to change it.").classes("hint")
        sel = ui.select(list(th["themes"]), value=st.get("theme"), label="Theme").props("outlined dense").classes("w-full")
        sel.on_value_change(lambda e: (STATE.save("Doc_Style", set_style(STATE.pack, {"theme": e.value}), "Look", f"Theme {e.value}"), refresh(), draw()))
        for key in ("font", "base_size", "accent_color", "heading_color"):
            spec = th["settings"][key]
            if spec["type"] == "select":
                w = ui.select(spec["options"], value=st.get(key), label=spec["label"]).props("outlined dense").classes("w-full")
            elif spec["type"] == "number":
                w = ui.number(spec["label"], value=st.get(key), min=spec["min"], max=spec["max"], step=spec["step"]).props("outlined dense").classes("w-full")
            else:
                w = ui.color_input(spec["label"], value=st.get(key)).props("outlined dense").classes("w-full")
            w.on_value_change(lambda e, key=key: (STATE.save("Doc_Style", set_style(STATE.pack, {key: e.value}), "Look", key), draw()))
        with ui.row().classes("w-full gap-1"):
            ui.button("All look settings", icon="palette", on_click=lambda: ui.navigate.to("/layout?tab=look")).props("flat no-caps")
            ui.button("Reports & page numbers", icon="auto_stories", on_click=lambda: ui.navigate.to("/layout")).props("flat no-caps")
            ui.button("All wording", icon="text_fields", on_click=lambda: ui.navigate.to("/layout?tab=wording")).props("flat no-caps")

    def pick(k):
        S["item"] = k
        if S["sec"] == "doc":
            outline.refresh()
            ui.run_javascript(f"document.getElementById('sec-{k}')?.scrollIntoView({{behavior:'smooth', block:'start'}})")
            return
        draw()

    def draw():
        outline.refresh()
        preview.refresh()
        props.refresh()
    with left:
        outline()
    with mid:
        preview()
    with right:
        props()
    tog.on_value_change(lambda e: (S.update(sec=e.value, item=""), draw()))
    _ = card
