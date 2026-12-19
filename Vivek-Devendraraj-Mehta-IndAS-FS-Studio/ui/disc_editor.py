"""Editor for one disclosure / note form: title, placement, text, table (typed or linked to the books), ties, move / hide / delete."""
import json

import pandas as pd
from nicegui import ui

from engine.forms import table_cell
from engine.utils import fmt

from .components import confirm, grid
from .dialogs import face_lines, line_label
from .shell import refresh
from .state import STATE


def _table(ix):
    d = STATE.pack["Disclosures"]
    try:
        return json.loads(d.at[ix, "Table"]) if str(d.at[ix, "Table"]).strip() else None
    except ValueError:
        return None


def _save_table(ix, tbl, what="table"):
    d = STATE.pack["Disclosures"].copy()
    d.at[ix, "Table"] = json.dumps(tbl) if tbl else ""
    STATE.save("Disclosures", d, "Edit", f"{d.at[ix, 'Title']}: {what}")
    refresh()


def link_dialog(ix, tbl, on_done):
    """Link a table cell to the books: the cell shows the statement figure and updates with the trial balance."""
    with ui.dialog() as d, ui.card().classes("w-[640px] gap-2"):
        ui.label("Link a cell to the books").classes("text-lg font-semibold")
        ui.label("The cell will show the figure from the statements and update automatically.").classes("hint")
        r = ui.select([row[0] for row in tbl["rows"]], label="Row").props("outlined dense").classes("w-full")
        c = ui.select(tbl["columns"][1:], label="Column").props("outlined dense").classes("w-full")
        y = ui.toggle({"CY": "Current year", "PY": "Previous year"}, value="CY").props("no-caps")
        line = ui.select({it["code"]: line_label(it["code"]) for _, it in face_lines()}, with_input=True, label="Statement line").props("outlined dense").classes("w-full")
        subs = ui.select([], label="Note row (optional - blank = whole line)", clearable=True).props("outlined dense").classes("w-full")

        def fill():
            R = STATE.R
            subs.options = [s["label"] for s in R.lines.get(line.value, {"subs": []})["subs"]] if R and line.value else []
            subs.value = None
            subs.update()
        line.on_value_change(fill)

        def go():
            if r.value is None or not c.value or not line.value:
                ui.notify("Choose row, column and line", type="warning")
                return
            expr = f"SUB({line.value},'{subs.value}')" if subs.value else line.value
            ri = [row[0] for row in tbl["rows"]].index(r.value)
            ci = tbl["columns"].index(c.value)
            row = tbl["rows"][ri] + [""] * (len(tbl["columns"]) - len(tbl["rows"][ri]))
            row[ci] = f"={y.value}:{expr}"
            tbl["rows"][ri] = row
            on_done(tbl)
            d.close()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Link", icon="link", on_click=go).props("unelevated color=primary")
    d.open()


def columns_dialog(tbl, on_done):
    with ui.dialog() as d, ui.card().classes("w-[520px]"):
        ui.label("Table columns").classes("text-lg font-semibold")
        t = ui.textarea("One column per line (first = row labels)", value="\n".join(tbl["columns"])).props("outlined autogrow").classes("w-full")

        def go():
            cols = [x.strip() for x in (t.value or "").split("\n") if x.strip()]
            if len(cols) < 1:
                return
            old = tbl["columns"]
            rows = []
            for row in tbl["rows"]:
                m = dict(zip(old, row))
                rows.append([m.get(c, "") for c in cols])
            on_done({"columns": cols, "rows": rows})
            d.close()
        ui.button("Apply", on_click=go).props("unelevated color=primary")
    d.open()


def disclosure_editor(ix, on_change=None, compact=False):
    """Full editor for Disclosures row ix."""
    d = STATE.pack["Disclosures"]
    if ix not in d.index:
        ui.label("This item no longer exists.").classes("hint")
        return
    r = d.loc[ix]
    forms = {f["id"]: f for f in STATE.cfg["forms"]["forms"]}
    form = forms.get(str(r["Form ID"]).strip(), {})
    R = STATE.R
    notes = {n["group"]: f"Inside note {n['no']}. {n['title']}" for n in (R.notes if R else [])}

    def save_field(col, val):
        dd = STATE.pack["Disclosures"].copy()
        if str(dd.at[ix, col]) == str(val):
            return
        dd.at[ix, col] = val
        STATE.save("Disclosures", dd, "Edit", f"{dd.at[ix, 'Title']}: {col}")
        refresh()
        on_change and on_change()
    title = ui.input("Title", value=r["Title"]).props("outlined dense").classes("w-full")
    title.on("blur", lambda: save_field("Title", title.value))
    place = ui.select({"": "Separate note"} | notes, value=r["Note Key"] if r["Note Key"] in notes else "", label="Placement").props("outlined dense").classes("w-full")
    place.on_value_change(lambda e: save_field("Note Key", e.value or ""))
    from .doc_editors import edit_text_value, text_box
    text_box("Text", r["Text"], lambda: edit_text_value("Disclosure text", STATE.pack["Disclosures"].at[ix, "Text"],
                                                        lambda v: (save_field("Text", v), on_change and on_change())))
    tbl = _table(ix)
    if tbl:
        tbl = {"columns": list(tbl.get("columns", [])), "rows": [list(x) for x in tbl.get("rows", [])]}
        width = len(tbl["columns"])
        df = pd.DataFrame([(row + [""] * width)[:width] for row in tbl["rows"]], columns=[f"c{i}" for i in range(width)]).astype(str)
        cols = [{"field": f"c{i}", "headerName": h, "editable": True, "flex": 2 if i == 0 else 1, "minWidth": 120,
                 "cellClassRules": {":ag-cell-warn": "x => String(x.value).startsWith('=')"}, "tooltipField": f"c{i}"} for i, h in enumerate(tbl["columns"])]

        def changed(pos, col, val):
            t = _table(ix)
            ci = int(col[1:])
            row = t["rows"][pos] + [""] * (len(t["columns"]) - len(t["rows"][pos]))
            row[ci] = "" if val is None else str(val)
            t["rows"][pos] = row
            _save_table(ix, t)
            on_change and on_change()
        g = grid(df, cols, height=min(90 + 33 * len(df), 380), on_change=changed, selection="single")

        def set_tbl(t):
            _save_table(ix, t)
            on_change and on_change()
            ui.navigate.reload()

        async def del_row():
            rows = await g.get_selected_rows()
            if rows:
                t = _table(ix)
                t["rows"].pop(rows[0]["_rid"])
                set_tbl(t)
        with ui.row().classes("gap-1"):
            ui.button("Add row", icon="add", on_click=lambda: set_tbl({**tbl, "rows": tbl["rows"] + [[""] * width]})).props("flat dense no-caps")
            ui.button("Delete selected row", icon="delete_outline", on_click=del_row).props("flat dense no-caps")
            ui.button("Columns", icon="view_column", on_click=lambda: columns_dialog(tbl, set_tbl)).props("flat dense no-caps")
            ui.button("Link a cell to the books", icon="link", on_click=lambda: link_dialog(ix, tbl, set_tbl)).props("flat dense no-caps color=primary")
        ui.label("Yellow cells are linked to the books (e.g. =CY:BS_TR) and update automatically.").classes("hint")
        for t in form.get("ties", []):
            got = table_cell(tbl, t["row"], t["col"])
            ck = next((c for c in (R.checks if R else []) if c["Area"] == "Note forms" and t["label"] in c["Check"]), None)
            ok = ck is not None and ck["Status"] in ("OK", "Rounding")
            ui.html(f'<span class="pill {"ok" if ok else ("mute" if got is None else "err")}">'
                    f'{"✔" if ok else ("○" if got is None else "✖")} {t["label"]}'
                    f'{"" if ck is None else f" · books {fmt(ck["B"], R.dec)}"}</span>', sanitize=False)
    elif not compact:
        def add_table():
            _save_table(ix, {"columns": ["Particulars", "Current year", "Previous year"], "rows": [["", "", ""]] * 3}, "table added")
            on_change and on_change()
            ui.navigate.reload()
        ui.button("Add a table", icon="table_chart", on_click=add_table).props("flat dense no-caps")


def move(ix, step, idxs):
    d = STATE.pack["Disclosures"].copy()
    order = list(idxs)
    i = order.index(ix)
    j = i + step
    if 0 <= j < len(order):
        order[i], order[j] = order[j], order[i]
        for n, k in enumerate(order, 1):
            d.at[k, "Order"] = n
        STATE.save("Disclosures", d, "Move", f"{d.at[ix, 'Title']}")
        refresh()


def toggle_hide(ix):
    d = STATE.pack["Disclosures"].copy()
    hidden = str(d.at[ix, "Hidden"]).lower() == "yes"
    d.at[ix, "Hidden"] = "" if hidden else "Yes"
    STATE.save("Disclosures", d, "Show" if hidden else "Hide", d.at[ix, "Title"])
    refresh()


def delete(ix, after):
    d = STATE.pack["Disclosures"]
    if str(d.at[ix, "Form ID"]).strip():
        ui.notify("A standard form: answer 'No' in the checklist to switch it off, or hide it", type="info")
        return
    confirm("Delete this disclosure?", f"'{d.at[ix, 'Title']}' will be removed (a backup version is kept).",
            lambda: (STATE.backup("Before delete", "Auto"), STATE.save("Disclosures", STATE.pack["Disclosures"].drop(index=ix), "Delete", d.at[ix, "Title"]),
                     refresh(), after()), "Delete", danger=True)
