"""Generic editors bound to the input pack: an Excel-like grid for any sheet (add, delete, paste from Excel, download, autosave)."""
import io

import pandas as pd
from nicegui import ui

from .components import save_file, grid, num_col, paste_dialog, refresh_grid, select_col, text_col
from .shell import refresh
from .state import STATE


def sheet_editor(sheet, *, cols=None, height=420, selects=None, readonly=(), wide=(), widths=None, defaults=None, hide=(),
                 after=None, label=None, can_add=True, can_delete=True, filt=None):
    """filt: optional function(df) -> boolean mask of rows shown (others are kept untouched)."""
    spec = STATE.cfg["schema"]["sheets"][sheet]
    numeric = set(spec.get("numeric", []))
    selects, widths = selects or {}, widths or {}
    shown_cols = [c for c in (cols or spec["columns"]) if c not in hide]

    def view():
        df = STATE.pack[sheet]
        m = filt(df) if filt else pd.Series(True, index=df.index)
        return df[m]
    columns = []
    for i, c in enumerate(shown_cols):
        w = widths.get(c)
        if c in selects:
            col = select_col(c, selects[c], width=w or 170)
        elif c in numeric:
            col = num_col(c, editable=c not in readonly, d=0 if c == "Order" else 2, width=w or (80 if c == "Order" else 140))
        else:
            col = text_col(c, editable=c not in readonly, width=w or (300 if c in wide else 150))
            col["tooltipField"] = c
            if c in wide:
                col.update({"cellEditor": "agLargeTextCellEditor", "cellEditorPopup": True, "cellEditorParams": {"maxLength": 4000, "rows": 8, "cols": 60}})
        columns.append(col)

    def changed(pos, col, val):
        v = view()
        if pos >= len(v):
            return
        idx = v.index[pos]
        df = STATE.pack[sheet].copy()
        df.at[idx, col] = val
        STATE.save(sheet, df, "Edit", f"{label or sheet}: {col}")
        refresh()
        if after:
            after()

    with ui.row().classes("w-full items-center gap-1"):
        if can_add:
            ui.button("Add row", icon="add", on_click=lambda: add()).props("flat dense no-caps color=primary")
        if can_delete:
            ui.button("Delete selected", icon="delete_outline", on_click=lambda: delete()).props("flat dense no-caps color=grey-8")
        if can_add:
            ui.button("Paste from Excel", icon="content_paste", on_click=lambda: paste_dialog(shown_cols, pasted)).props("flat dense no-caps color=grey-8")
        ui.button("Download", icon="download", on_click=lambda: dl()).props("flat dense no-caps color=grey-8")
        ui.space()
        ui.label("Double-click a cell to edit · changes save automatically · Ctrl+Z undoes the last edit").classes("hint")
    g = grid(view()[shown_cols], columns, height=height, on_change=changed, selection="multiple" if can_delete else None)

    def redraw():
        refresh_grid(g, view()[shown_cols])
        refresh()
        if after:
            after()

    def add():
        df = STATE.pack[sheet]
        row = {c: (0.0 if c in numeric else "") for c in df.columns}
        if "Order" in df.columns:
            row["Order"] = float(pd.to_numeric(df["Order"], errors="coerce").max() or 0) + 1
        row.update(defaults or {})
        STATE.save(sheet, pd.concat([df, pd.DataFrame([row])], ignore_index=True), "Add", label or sheet)
        redraw()

    async def delete():
        rows = await g.get_selected_rows()
        if not rows:
            ui.notify("Tick the rows to delete first", type="warning")
            return
        v = view()
        drop = [v.index[r["_rid"]] for r in rows if r["_rid"] < len(v)]
        sheets = {sheet: STATE.pack[sheet].drop(index=drop).reset_index(drop=True)}
        text = "You can undo this with the Undo button."
        if sheet == "TB":  # a GL that is mapped or used in adjustments: say what is linked
            codes = set(STATE.pack["TB"].loc[drop, "GL Code"])
            mp, adj = STATE.pack["Mapping"], STATE.pack["Adjustments"]
            n_map, n_adj = int(mp["GL Code"].isin(codes).sum()), int(adj[adj["GL Code"].isin(codes)]["Adj No"].nunique())
            if n_map:
                sheets["Mapping"] = mp[~mp["GL Code"].isin(codes)].reset_index(drop=True)
            text = (f"{n_map} mapping row(s) go with them. " if n_map else "") + (
                f"{n_adj} adjustment(s) use these GLs - they stay, flagged as unbalanced against the TB; review them in Adjustments. " if n_adj else "") + text

        def go():
            STATE.save_many(sheets, "Delete", f"{len(drop)} row(s) from {label or sheet}")
            redraw()
            ui.notify(f"{len(drop)} row(s) deleted", type="info")
        from .components import confirm
        confirm(f"Delete {len(drop)} row(s)?", text, go, "Delete", danger=True)

    def pasted(new, mode):
        df = STATE.pack[sheet]
        base = df[~df.index.isin(view().index)] if mode == "replace" else df
        STATE.save(sheet, pd.concat([base, new], ignore_index=True), "Paste", f"{len(new)} row(s) pasted")
        redraw()
        ui.notify(f"{len(new)} row(s) added", type="positive")

    def dl():
        buf = io.BytesIO()
        view()[shown_cols].to_excel(buf, index=False)
        return save_file(buf.getvalue(), f"{label or sheet}.xlsx")
    g.redraw = redraw
    return g
