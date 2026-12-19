"""Reusable building blocks: cards, KPI tiles, data grids, confirm / paste dialogs, empty states."""
import io

import pandas as pd
from nicegui import events, ui

from engine.utils import fmt


def card(title=None, sub=None, classes=""):
    width = "" if any(w in classes for w in ("w-[", "flex-1", "w-1/", "w-2/")) else "w-full"
    c = ui.column().classes(f"card {width} gap-2 {classes}")
    with c:
        if title:
            with ui.row().classes("items-baseline gap-2"):
                ui.label(title).classes("card-title")
                if sub:
                    ui.label(sub).classes("card-sub")
    return c


def kpi(label, value, kind="info", tip=None):
    with ui.element("div").classes(f"kpi {kind}") as k:
        ui.label(label).classes("k-l")
        ui.label(str(value)).classes("k-v")
    if tip:
        k.tooltip(tip)
    return k


def pill(text, kind="mute"):
    return ui.html(f'<span class="pill {kind}">{text}</span>', sanitize=False)


def empty(icon, title, text, action=None, action_label=None):
    with ui.column().classes("empty w-full items-center gap-1"):
        ui.icon(icon)
        ui.label(title).classes("text-base font-semibold text-slate-600")
        ui.label(text).classes("hint")
        if action:
            ui.button(action_label, on_click=action).props("unelevated color=primary").classes("mt-2")


def money(v, d=2):
    return fmt(v, d)


def confirm(title, text, on_yes, yes="Confirm", danger=False):
    with ui.dialog() as d, ui.card().classes("w-[440px]"):
        ui.label(title).classes("text-lg font-semibold")
        ui.label(text).classes("hint")
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button(yes, on_click=lambda: (d.close(), on_yes())).props(f"unelevated color={'negative' if danger else 'primary'}")
    d.open()


def num_col(field, header=None, editable=False, width=140, d=2, **kw):
    return {"field": field, "headerName": header or field, "type": "rightAligned", "editable": editable, "width": width,
            ":valueFormatter": f"p => window.fmtIN(p.value, {d})", ":valueParser": "p => window.parseNum(p.newValue)", **kw}


def text_col(field, header=None, editable=False, width=None, flex=None, **kw):
    c = {"field": field, "headerName": header or field, "editable": editable, "filter": True, **kw}
    if width:
        c["width"] = width
    if flex:
        c["flex"] = flex
    if not editable:
        c["cellClass"] = "ag-cell-ro"
    return c


def select_col(field, values, header=None, width=160, **kw):
    return {"field": field, "headerName": header or field, "editable": True, "width": width, "cellEditor": "agSelectCellEditor",
            "cellEditorParams": {"values": list(values)}, **kw}


def records(df):
    d = df.reset_index(drop=True).copy()
    d.insert(0, "_rid", range(len(d)))
    return d.astype(object).where(pd.notna(d), None).to_dict("records")


def grid(df, columns, *, height=520, on_change=None, selection=None, extra=None, row_class=None):
    """AG Grid (community) bound to a DataFrame. on_change(row_index, column, new_value) is called after each edit."""
    opts = {"columnDefs": columns, "rowData": records(df), ":getRowId": "p => String(p.data._rid)",
            "defaultColDef": {"resizable": True, "sortable": True, "filter": True, "minWidth": 70},
            "undoRedoCellEditing": True, "undoRedoCellEditingLimit": 50, "stopEditingWhenCellsLoseFocus": True,
            "enableCellTextSelection": True, "animateRows": False, "tooltipShowDelay": 300}
    if selection:
        opts["rowSelection"] = {"mode": "multiRow" if selection == "multiple" else "singleRow", "enableClickSelection": selection != "multiple"}
    if row_class:
        opts[":getRowClass"] = row_class
    opts.update(extra or {})
    g = ui.aggrid(opts, theme="quartz", auto_size_columns=False).classes("w-full").style(f"height:{height}px")
    if on_change:
        def changed(e: events.GenericEventArguments):
            a = e.args
            if a.get("rowId") is None or a.get("colId") is None:
                return
            on_change(int(a["rowId"]), a["colId"], a.get("newValue"))
        g.on("cellValueChanged", changed)
    return g


def refresh_grid(g, df):
    g.options["rowData"] = records(df)
    g.update()


def paste_dialog(columns, on_rows, title="Paste rows from Excel"):
    """Excel copy (tab separated) -> rows. on_rows(DataFrame)."""
    with ui.dialog() as d, ui.card().classes("w-[760px]"):
        ui.label(title).classes("text-lg font-semibold")
        ui.label("Copy the rows in Excel (without headings) and paste below. Columns in this order: " + " | ".join(columns)).classes("hint")
        ta = ui.textarea(placeholder="Paste here (Ctrl+V)").props("outlined autogrow input-style='min-height:220px;font-family:monospace;font-size:12px'").classes("w-full")
        mode = ui.toggle({"append": "Add to the list", "replace": "Replace the list"}, value="append")

        def go():
            lines = [x for x in (ta.value or "").splitlines() if x.strip()]
            rows = [(ln.split("\t") + [""] * len(columns))[:len(columns)] for ln in lines]
            if not rows:
                ui.notify("Nothing pasted", type="warning")
                return
            on_rows(pd.DataFrame(rows, columns=columns), mode.value)
            d.close()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Add rows", on_click=go).props("unelevated color=primary")
    d.open()


def upload(label, on_bytes, types=".xlsx,.xlsm,.csv", hint=None):
    """Drop zone: on_bytes(name, data)."""
    async def got(e):
        data = await e.file.read() if hasattr(e, "file") else e.content.read()
        name = e.file.name if hasattr(e, "file") else e.name
        await _call(on_bytes, name, data)
    u = ui.upload(label=label, auto_upload=True, on_upload=got, max_file_size=50_000_000).props(f'accept="{types}" flat bordered color=grey-2 text-color=primary')
    u.classes("w-full")
    if hint:
        ui.label(hint).classes("hint")
    return u


async def _call(fn, *a):
    r = fn(*a)
    if hasattr(r, "__await__"):
        await r


def native_window():
    """The desktop window when the app runs in one (None in the browser)."""
    from nicegui import app
    try:
        return app.native.main_window
    except Exception:  # noqa: BLE001
        return None


def open_path(path):
    """Open a file or folder with the PC's own program (Explorer / Finder / default app). Only local paths."""
    import os
    import platform
    import subprocess
    path = str(path)
    try:
        if platform.system() == "Windows":
            os.startfile(path)  # noqa: S606 - a local file the user has just saved
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", path])  # noqa: S603,S607
        else:
            subprocess.Popen(["xdg-open", path])  # noqa: S603,S607
    except Exception as e:  # noqa: BLE001
        ui.notify(f"Could not open it: {e}", type="warning")


def _free_path(path):
    """When the file is open in Excel / Word (locked), save next to it as 'name (1).ext' instead of failing."""
    from pathlib import Path
    p, i = Path(path), 1
    while True:
        try:
            with open(p, "ab"):
                pass
            return p
        except PermissionError:
            p = Path(path).with_name(f"{Path(path).stem} ({i}){Path(path).suffix}")
            i += 1
            if i > 50:
                raise


async def save_file(data, name, after=None):
    """Save an output. Desktop window: Windows 'Save as' box (remembers the folder), then offers Open file / Open folder.
    Browser: normal download. after(path_or_None) runs once the file is saved."""
    from pathlib import Path
    from ui.state import STATE
    data = data if isinstance(data, (bytes, bytearray)) else io.BytesIO(data).getvalue()
    win = native_window()
    if win is None:
        ui.download.content(bytes(data), name)
        if after:
            await _call(after, None)
        return None
    import webview
    last = (STATE.db.get_template("app", "last_folder") or {}).get("path") or str(Path.home() / "Documents")
    ext = Path(name).suffix.lstrip(".") or "*"
    try:
        res = await win.create_file_dialog(webview.FileDialog.SAVE, directory=last, save_filename=name,
                                           file_types=(f"{ext.upper()} file (*.{ext})", "All files (*.*)"))
    except Exception:  # noqa: BLE001 - very old WebView: fall back to a normal download
        ui.download.content(bytes(data), name)
        return None
    if not res:
        ui.notify("Not saved", type="info")
        return None
    target = Path(res if isinstance(res, str) else res[0])
    if not target.suffix:
        target = target.with_suffix(Path(name).suffix)
    try:
        final = _free_path(target)
        final.write_bytes(data)
    except OSError as e:
        ui.notify(f"Could not save there ({e.strerror or e}). Choose another folder.", type="negative", multi_line=True)
        return None
    STATE.db.save_template("app", "last_folder", {"path": str(final.parent)})
    if final != target:
        ui.notify(f"'{target.name}' is open in another program - saved as '{final.name}'", type="warning", multi_line=True)
    with ui.dialog().props("position=bottom") as d, ui.card().classes("p-3"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            ui.icon("check_circle", color="positive").classes("text-xl")
            ui.label(final.name).classes("font-medium max-w-[420px] truncate")
            ui.button("Open file", icon="open_in_new", on_click=lambda: (open_path(final), d.close())).props("flat no-caps")
            ui.button("Open folder", icon="folder_open", on_click=lambda: (open_path(final.parent), d.close())).props("flat no-caps")
            ui.button(icon="close", on_click=d.close).props("flat round dense")
    d.open()
    if after:
        await _call(after, final)
    return final


def download(data, name):
    """Kept for older calls - saves through save_file."""
    from nicegui import background_tasks
    background_tasks.create(save_file(data, name))
