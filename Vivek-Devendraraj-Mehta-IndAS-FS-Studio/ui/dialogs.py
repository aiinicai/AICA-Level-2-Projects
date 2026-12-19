"""Shared dialogs: mapping-row picker, custom mapping row, face line item, new note / disclosure, split GL, presentation GL."""
import pandas as pd
from nicegui import ui

from engine.adjust import add_presentation_gl, split_gl
from engine.flows import flows
from engine.library import KIND_FORM, KIND_LINE, KIND_ROW, effective_cfg, new_form_id, new_line_code, new_row_id

from .shell import refresh
from .state import STATE


def leaf_options():
    return {x["id"]: x["label"] for x in STATE.cfg["master"]["leaves"]}


def face_lines(stmt=None):
    return [(k, it) for k, s in STATE.cfg["layout"]["statements"].items() if stmt in (None, k) for it in s["items"] if it.get("type") == "line"]


def line_label(code):
    it = next((it for _, it in face_lines() if it["code"] == code), {"label": code})
    return f"{it['label']}  ({code})"


def leaf_detail(box, mid):
    """Guidance for one mapping row: what goes there and where it flows."""
    box.clear()
    lf = next((x for x in STATE.cfg["master"]["leaves"] if x["id"] == mid), None)
    if not lf:
        return
    f = flows(STATE.cfg, STATE.R.notes if STATE.R else None).get(mid, {})
    with box:
        ui.label(lf["label"]).classes("font-semibold text-sm")
        rows = [("What goes here", lf.get("description", "")), ("Typical GL names", lf.get("examples", "")), ("Normal balance", lf["normal"]),
                ("Statement", f.get("Statement", "")), ("Face line", f.get("Face line", "")), ("Note", f.get("Note", "")),
                ("Linked schedule", f.get("Schedule", "") or "-"), ("Cash flow", f.get("Cash flow", ""))]
        for k, v in rows:
            with ui.row().classes("w-full no-wrap gap-2"):
                ui.label(k).classes("hint w-32 flex-none")
                ui.label(str(v)).classes("text-sm")


def map_picker(title, on_pick, current=None):
    """Searchable list of all mapping rows with guidance."""
    with ui.dialog() as d, ui.card().classes("w-[760px]"):
        ui.label(title).classes("text-lg font-semibold")
        sel = ui.select(leaf_options(), value=current or None, with_input=True, label="Search: type a word (e.g. gratuity, debenture, GST)").props(
            "outlined autofocus options-dense use-input input-debounce=150").classes("w-full")
        box = ui.column().classes("w-full card gap-1")
        sel.on_value_change(lambda e: leaf_detail(box, e.value))
        if current:
            leaf_detail(box, current)
        with ui.row().classes("w-full justify-between"):
            ui.button("No suitable row? Create a custom row", icon="add", on_click=lambda: (d.close(), custom_row_dialog())).props("flat no-caps")
            with ui.row():
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Map", icon="check", on_click=lambda: (sel.value and on_pick(sel.value), d.close())).props("unelevated color=primary")
    d.open()


def custom_row_dialog(after=None):
    with ui.dialog() as d, ui.card().classes("w-[640px] gap-2"):
        ui.label("Create a custom mapping row").classes("text-lg font-semibold")
        ui.label("For a GL that fits no standard row. The row prints as a caption inside the chosen note.").classes("hint")
        code = ui.select({it["code"]: line_label(it["code"]) for _, it in face_lines()}, label="Statement line / note it belongs to",
                         with_input=True).props("outlined").classes("w-full")
        row = ui.input("Row caption (as printed in the note)").props("outlined").classes("w-full")
        detail = ui.select({"": "Whole amount", "Gross": "Gross", "Accumulated depreciation": "Accumulated depreciation"}, value="",
                           label="Part of (only for assets with a gross block)").props("outlined").classes("w-full")
        kw = ui.input("Auto-mapping keywords (separate with |)").props("outlined").classes("w-full")
        scope = ui.toggle({"library": "All companies (Library)", "company": "This company only"}, value="library").props("no-caps")

        def go():
            if not code.value or not (row.value or "").strip():
                ui.notify("Choose the line and enter the caption", type="warning")
                return
            leaves = STATE.cfg["master"]["leaves"]
            if any(x["line_code"] == code.value and x["row"].lower() == row.value.strip().lower() and x["detail"] == detail.value for x in leaves):
                ui.notify("This row already exists under that line - pick it from the list", type="warning")
                return
            rid = new_row_id(STATE.cfg, code.value)
            STATE.db.save_template(KIND_ROW, rid, {"id": rid, "line_code": code.value, "row": row.value.strip(), "detail": detail.value,
                                                   "keywords": (kw.value or "").strip(), "examples": "", "description": "Custom row",
                                                   "company": STATE.cid if scope.value == "company" else None})
            STATE.library_changed()
            d.close()
            ui.notify(f"Row '{row.value.strip()}' created ({rid}) - it is now in the mapping list", type="positive")
            if after:
                after()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Create row", on_click=go).props("unelevated color=primary")
    d.open()


def _face_fields():
    f = {}
    with ui.row().classes("w-full gap-3 no-wrap"):
        f["stmt"] = ui.toggle({"BS": "Balance Sheet", "PL": "Profit and Loss"}, value="BS").props("no-caps")
        f["after"] = ui.select({}, label="Place it after").props("outlined dense").classes("flex-1")

    def fill():
        opts = {it["code"]: line_label(it["code"]) for _, it in face_lines(f["stmt"].value) if not it["code"].startswith("PL_OCI")}
        f["after"].options, f["after"].value = opts, next(iter(opts), None)
        f["after"].update()
    f["stmt"].on_value_change(fill)
    fill()
    with ui.row().classes("w-full gap-3 no-wrap"):
        f["label"] = ui.input("Line item (as printed on the face)", placeholder="e.g. Carbon credits held").props("outlined dense").classes("flex-1")
        f["nature"] = ui.select({"debit": "Debit (asset / expense)", "credit": "Credit (liability / income)"}, value="debit",
                                label="Normal balance").props("outlined dense").classes("w-64")
    f["title"] = ui.input("Note title (blank = same as line item)").props("outlined dense").classes("w-full")
    f["rows"] = ui.textarea("Rows in the note (one per line)", placeholder="Certified emission reductions\nOther credits").props("outlined dense").classes("w-full")
    f["kw"] = ui.input("Auto-mapping keywords (separate with |)").props("outlined dense").classes("w-full")
    f["wc"] = ui.switch("Balance-sheet movement is a working-capital item in the cash flow", value=True)
    return f


def _create_face_line(f):
    label = (f["label"].value or "").strip()
    rows = [r.strip() for r in (f["rows"].value or "").split("\n") if r.strip()]
    if not label or not rows or not f["after"].value:
        ui.notify("Enter the line item, its position and at least one row", type="warning")
        return False
    if any(it["label"].lower() == label.lower() for _, it in face_lines(f["stmt"].value)):
        ui.notify("A line item with this name already exists", type="warning")
        return False
    code = new_line_code(STATE.cfg, f["stmt"].value)
    STATE.db.save_template(KIND_LINE, code, {"code": code, "statement": f["stmt"].value, "insert_after": f["after"].value, "label": label,
                                             "nature": f["nature"].value, "note_title": (f["title"].value or "").strip() or label,
                                             "cf_wc": bool(f["wc"].value) and f["stmt"].value == "BS"})
    cfg2 = effective_cfg(STATE.base_cfg, STATE.db, STATE.cid)
    for i, r in enumerate(rows):
        rid = new_row_id(cfg2, code)
        STATE.db.save_template(KIND_ROW, rid, {"id": rid, "line_code": code, "row": r, "detail": "", "keywords": (f["kw"].value or "") if i == 0 else "",
                                               "examples": "", "description": f"Custom row of '{label}'", "company": None})
        cfg2 = effective_cfg(STATE.base_cfg, STATE.db, STATE.cid)
    STATE.library_changed()
    return True


def face_line_dialog(after=None):
    with ui.dialog() as d, ui.card().classes("w-[720px] gap-2"):
        ui.label("Add a line item to the Balance Sheet or Profit and Loss").classes("text-lg font-semibold")
        ui.label("Saved in the Library for every company; its rows appear in the mapping list and the import template.").classes("hint")
        f = _face_fields()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Create line item", on_click=lambda: _create_face_line(f) and (d.close(), ui.notify("Line item created - map GLs to it", type="positive"),
                                                                                       after and after())).props("unelevated color=primary")
    d.open()


def new_note_dialog(after=None):
    from .note_builder import note_builder
    return note_builder(None, after)


def _old_note_dialog(after=None):
    kinds = {"table": "Input table", "movement": "Movement schedule", "text": "Text only", "account": "Account-based note"}
    helps = {"account": "A new face line with its own note - amounts come from the GLs you map to it.",
             "table": "A table you fill in (e.g. contingent liabilities). Cells can be typed or linked to the books.",
             "movement": "Opening, additions, deductions, closing (e.g. provisions). The closing can be tied to the books.",
             "text": "Narrative disclosure (e.g. events after the reporting period)."}
    with ui.dialog() as d, ui.card().classes("w-[760px] gap-2"):
        ui.label("Create a note or disclosure").classes("text-lg font-semibold")
        kind = ui.toggle(kinds, value="table").props("no-caps")
        hint = ui.label(helps["table"]).classes("hint")
        body = ui.column().classes("w-full gap-2")
        ctl = {}

        def draw():
            hint.text = helps[kind.value]
            body.clear()
            ctl.clear()
            with body:
                if kind.value == "account":
                    ctl["face"] = _face_fields()
                    return
                ctl["title"] = ui.input("Title", placeholder="e.g. Green bonds").props("outlined dense").classes("w-full")
                ctl["text"] = ui.textarea("Text (placeholders like {company_name} allowed)").props("outlined dense").classes("w-full")
                notes = {n["group"]: f"Inside note {n['no']}. {n['title']}" for n in (STATE.R.notes if STATE.R else [])}
                ctl["place"] = ui.select({"": "Separate note (after the account notes)"} | notes, value="", label="Placement").props("outlined dense").classes("w-full")
                if kind.value in ("table", "movement"):
                    dc = "Particulars, Current year, Previous year" if kind.value == "table" else "Particulars, Opening balance, Additions, Utilised / reversed, Closing balance"
                    ctl["cols"] = ui.input("Columns (comma separated)", value=dc).props("outlined dense").classes("w-full")
                    ctl["rows"] = ui.textarea("Rows (one per line)", value="Item 1\nItem 2\nTotal" if kind.value == "table" else "Class 1\nClass 2\nTotal").props("outlined dense").classes("w-full")
                    with ui.row().classes("w-full gap-2 no-wrap items-center"):
                        ctl["tie"] = ui.switch("Tie a cell to the books", value=kind.value == "movement")
                        ctl["tie_row"] = ui.input("Row", value="Total").props("outlined dense").classes("w-32")
                        ctl["tie_col"] = ui.input("Column", value="Current year" if kind.value == "table" else "Closing balance").props("outlined dense").classes("w-44")
                        ctl["tie_line"] = ui.select({it["code"]: line_label(it["code"]) for _, it in face_lines()}, with_input=True,
                                                    label="Must equal").props("outlined dense").classes("flex-1")
                ctl["ask"] = ui.switch("Add a Yes / No question to the disclosure checklist", value=True)
                ctl["q"] = ui.input("Question", placeholder="Does the Company have ... ?").props("outlined dense").classes("w-full")
        kind.on_value_change(draw)
        draw()

        def go():
            if kind.value == "account":
                if _create_face_line(ctl["face"]):
                    d.close()
                    ui.notify("Note created - map GLs to it", type="positive")
                    after and after()
                return
            title = (ctl["title"].value or "").strip()
            if not title:
                ui.notify("Enter a title", type="warning")
                return
            if any(f["title"].strip().lower() == title.lower() for f in STATE.cfg["forms"]["forms"]):
                ui.notify("A note / disclosure with this title already exists - choose another title", type="warning")
                return
            cols = [c.strip() for c in (ctl.get("cols").value if ctl.get("cols") else "").split(",") if c.strip()]
            rows = [r.strip() for r in (ctl.get("rows").value if ctl.get("rows") else "").split("\n") if r.strip()]
            ties = []
            if ctl.get("tie") and ctl["tie"].value and ctl["tie_line"].value:
                ties = [{"row": ctl["tie_row"].value, "col": ctl["tie_col"].value, "expr": ctl["tie_line"].value,
                         "label": f"{title} {ctl['tie_row'].value} = {line_label(ctl['tie_line'].value).split('  (')[0]}"}]
            fid = new_form_id(STATE.cfg, title)
            q = (ctl["q"].value or f"Does the Company have {title.lower()} to disclose?").strip() if ctl["ask"].value else ""
            STATE.db.save_template(KIND_FORM, fid, {"id": fid, "title": title, "attach_to": ctl["place"].value, "question_text": q,
                                                    "text": (ctl["text"].value or "").strip(), "columns": cols,
                                                    "rows": [[r] + [""] * (len(cols) - 1) for r in rows] if cols else [], "ties": ties, "kind": kind.value})
            STATE.library_changed()
            STATE.sync_forms()
            refresh()
            d.close()
            ui.notify(f"'{title}' created in the Library - fill it in Document Studio → Disclosures", type="positive")
            after and after()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Create", on_click=go).props("unelevated color=primary")
    d.open()


def split_dialog(gl=None, after=None):
    """Split one GL across several note rows (both years) - for summarised trial balances."""
    tb = STATE.R.tb
    with ui.dialog() as d, ui.card().classes("w-[860px] gap-2"):
        ui.label("Split a GL across rows").classes("text-lg font-semibold")
        ui.label("For a summarised GL (e.g. one 'Loans' GL holding current and non-current parts). The app creates presentation GLs and a balanced "
                 "RJE (this year) / PYR (previous year) - the ERP balance is untouched.").classes("hint")
        opts = {r["GL Code"]: f"{r['GL Code']} · {r['GL Name']}  (CY {r['Final CY']:,.2f} · PY {r['Final PY']:,.2f})" for _, r in tb.iterrows()
                if r["GL Type"] != "Presentation"}
        g = ui.select(opts, value=gl, with_input=True, label="GL to split").props("outlined").classes("w-full")
        parts = ui.column().classes("w-full gap-1")
        lines = []

        def add_line():
            with parts:
                with ui.row().classes("w-full no-wrap gap-2 items-center") as r:
                    m = ui.select(leaf_options(), with_input=True, label="Move to row").props("outlined dense options-dense").classes("flex-1")
                    cy = ui.number("Amount CY (signed like the GL)", value=0, format="%.2f").props("outlined dense").classes("w-52")
                    py = ui.number("Amount PY", value=0, format="%.2f").props("outlined dense").classes("w-44")
                    ui.button(icon="close", on_click=lambda r=r: (r.delete(), lines.remove(x))).props("flat round dense")
                x = (m, cy, py)
                lines.append(x)
        add_line()
        ui.button("Add another row", icon="add", on_click=add_line).props("flat dense no-caps")
        reason = ui.input("Reason (kept with the entry)", value="Split for presentation").props("outlined dense").classes("w-full")

        def go():
            ps = [(m.value, float(cy.value or 0), float(py.value or 0)) for m, cy, py in lines if m.value and (cy.value or py.value)]
            if not g.value or not ps:
                ui.notify("Choose the GL and at least one row with an amount", type="warning")
                return
            try:
                upd = split_gl(STATE.pack, g.value, ps, STATE.mapper, reason.value or "Split for presentation", STATE.captions())
            except ValueError as e:
                ui.notify(str(e), type="negative")
                return
            STATE.backup(f"Before splitting {g.value}", "Auto")
            STATE.save_many(upd, "Split", f"{g.value} split into {len(ps)} row(s)")
            refresh()
            d.close()
            ui.notify("Split posted - see Adjustments (RJE / PYR)", type="positive")
            after and after()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Post split", icon="call_split", on_click=go).props("unelevated color=primary")
    d.open()


def presentation_gl_dialog(after=None):
    with ui.dialog() as d, ui.card().classes("w-[640px] gap-2"):
        ui.label("New presentation GL").classes("text-lg font-semibold")
        ui.label("A GL that exists only in the app (zero balance). Use it in adjustments to present an amount the ERP does not hold separately.").classes("hint")
        n = ui.input("Name").props("outlined").classes("w-full")
        m = ui.select(leaf_options(), with_input=True, label="Map to").props("outlined options-dense").classes("w-full")

        def go():
            if not (n.value or "").strip() or not m.value:
                ui.notify("Enter the name and the mapping row", type="warning")
                return
            upd, code = add_presentation_gl(STATE.pack, n.value.strip(), m.value, STATE.mapper, STATE.captions())
            STATE.save_many(upd, "Presentation GL", f"{code} {n.value.strip()}")
            refresh()
            d.close()
            ui.notify(f"{code} created - use it in an adjustment", type="positive")
            after and after()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Create", on_click=go).props("unelevated color=primary")
    d.open()


_ = pd
