"""Report set & pages: which reports make up the financial statements and in what order, page numbering per report,
reserved pages / attached files (auditor's report, CARO, IFC ...), the look (themes) and every fixed wording."""
import uuid

import pandas as pd
from nicegui import run, ui

from engine.docstyle import label_overrides, report_set, set_style, style, texts
from engine.html_render import render_html
from engine.pdf_writer import page_map
from engine.report_model import build_document
from engine.richtext import plain

from ..components import card, confirm, empty, grid, text_col, upload
from ..doc_editors import edit_label, edit_text_key, logo_upload
from ..shell import frame, refresh, step_nav
from ..state import STATE


@ui.page("/layout")
def layout_page(tab: str = "reports"):
    page = frame("layout", "Report set & pages", "Which reports, their order and page numbers · the look · the wording", nav_open=False)
    if page is None or STATE.R is None:
        return
    with page:
        with ui.tabs(value=tab).props("align=left inline-label").classes("w-full") as tabs:
            ui.tab("reports", "Reports & page numbers", icon="format_list_numbered")
            ui.tab("look", "Look", icon="palette")
            ui.tab("wording", "Wording", icon="text_fields")
        with ui.tab_panels(tabs, value=tab).classes("w-full bg-transparent"):
            with ui.tab_panel("reports").classes("p-0"):
                reports_tab()
            with ui.tab_panel("look").classes("p-0"):
                look_tab()
            with ui.tab_panel("wording").classes("p-0"):
                wording_tab()
        step_nav("layout")


# ------------------------------------------------------------------ reports and page numbers
def _save_rs(df, what):
    STATE.save("Report_Set", df.drop(columns=[c for c in df.columns if c.startswith("_")], errors="ignore"), "Report set", what)
    refresh()


def reports_tab():
    rsc = STATE.cfg["report_set"]
    app = rsc["app_sections"]
    box = ui.column().classes("w-full gap-3")
    pages = {}

    def draw():
        box.clear()
        df = report_set(STATE.pack, STATE.cfg)
        with box:
            with card():
                with ui.row().classes("w-full items-center gap-2"):
                    ui.button("Calculate page numbers", icon="calculate", on_click=calc).props("unelevated color=primary no-caps")
                    ui.button("Add a report", icon="add", on_click=add_report).props("flat no-caps")
                    ui.space()
                    if pages.get("_total"):
                        ui.html(f'<span class="pill ok">{pages["_total"]} pages in the PDF</span>', sanitize=False)
                hdr = ["", "In set", "Report", "Comes from", "Pages", "Numbering", "Starts at", "Style", "Contents", "Pages shown", ""]
                with ui.grid(columns="36px 56px minmax(200px,2fr) 160px 72px 120px 80px 112px 80px 120px 40px").classes("w-full items-center gap-x-2 gap-y-1"):
                    for h in hdr:
                        ui.label(h).classes("text-xs font-semibold text-slate-500")
                    for i, r in df.iterrows():
                        key = r["Key"]
                        is_app = key in app
                        with ui.column().classes("gap-0"):
                            ui.button(icon="keyboard_arrow_up", on_click=lambda i=i: move(i, -1)).props("flat dense size=sm").set_enabled(i > 0)
                            ui.button(icon="keyboard_arrow_down", on_click=lambda i=i: move(i, 1)).props("flat dense size=sm").set_enabled(i < len(df) - 1)
                        ui.switch(value=str(r["Include"]).lower() == "yes", on_change=lambda e, i=i: setv(i, "Include", "Yes" if e.value else "No")).props("dense")
                        nm = ui.input(value=r["Report"]).props("outlined dense").classes("w-full")
                        nm.on("blur", lambda e, i=i, nm=nm: setv(i, "Report", nm.value))
                        srcs = (["App"] if is_app else []) + [x for x in rsc["sources"] if x != "App"]
                        ui.select(srcs, value=r["Source"] if r["Source"] in srcs else srcs[0], on_change=lambda e, i=i: setv(i, "Source", e.value)).props(
                            "outlined dense options-dense")
                        pg = ui.number(value=int(r["Pages"] or 0), min=0, max=200, step=1).props("outlined dense")
                        pg.set_enabled(str(r["Source"]).startswith("Reserve"))
                        pg.on("blur", lambda e, i=i, pg=pg: setv(i, "Pages", int(pg.value or 0)))
                        ui.select(rsc["numbering"], value=r["Numbering"], on_change=lambda e, i=i: setv(i, "Numbering", e.value)).props("outlined dense")
                        stt = ui.number(value=int(r["Start"] or 1), min=1, max=9999, step=1).props("outlined dense")
                        stt.set_enabled(r["Numbering"] == "Restart")
                        stt.on("blur", lambda e, i=i, stt=stt: setv(i, "Start", int(stt.value or 1)))
                        ui.select(rsc["styles"], value=r["Style"] if r["Style"] in rsc["styles"] else "1", on_change=lambda e, i=i: setv(i, "Style", e.value)).props(
                            "outlined dense")
                        ui.switch(value=str(r["In index"]).lower() == "yes", on_change=lambda e, i=i: setv(i, "In index", "Yes" if e.value else "No")).props("dense")
                        pm = pages.get(key)
                        ui.label("" if str(r["Include"]).lower() != "yes" else (
                            "-" if pm is None else (f"{pm[0]} – {pm[1]}" if pm[0] and pm[1] and pm[0] != pm[1] else (pm[0] or f"{pm[2]} p. (no number)"))
                        )).classes("text-sm font-medium")
                        with ui.row().classes("gap-0"):
                            if str(r["Source"]).startswith("Attach"):
                                ui.button(icon="attach_file", on_click=lambda i=i: attach_dialog(i)).props("flat round dense").tooltip(
                                    STATE.file_name_of(r["Attachment"]) or "Attach the file")
                            elif not is_app:
                                ui.button(icon="delete_outline", on_click=lambda i=i: remove(i)).props("flat round dense").tooltip("Remove from the list")
                ui.label("Reserve pages = blank pages headed with the report name, for reports you insert after printing. Attach file = the signed "
                         "PDF (merged into the PDF and numbered) or Word file (merged into the Word output).").classes("hint")

    async def calc():
        n = ui.notification("Laying out the pages…", spinner=True, timeout=None)
        R = STATE.R
        doc = build_document(R, STATE.pack, STATE.cfg)
        att = {k: v[2] for k, v in STATE.attachments().items() if v[0] == "pdf"}
        try:
            res = await run.io_bound(page_map, doc, STATE.cfg, R.company.get("Company Name", ""), {}, att)
        finally:
            n.dismiss()
        pages.clear()
        pages.update(res)
        draw()

    def setv(i, col, val):
        df = report_set(STATE.pack, STATE.cfg)
        if str(df.at[i, col]) == str(val):
            return
        df.at[i, col] = val
        _save_rs(df, f"{df.at[i, 'Report']}: {col} = {val}")
        pages.clear()
        draw()

    def move(i, step):
        df = report_set(STATE.pack, STATE.cfg)
        order = list(df.index)
        j = i + step
        order[i], order[j] = order[j], order[i]
        df = df.loc[order].reset_index(drop=True)
        df["Order"] = range(1, len(df) + 1)
        _save_rs(df, "Order changed")
        pages.clear()
        draw()

    def add_report():
        df = report_set(STATE.pack, STATE.cfg)
        row = {"Key": f"x{uuid.uuid4().hex[:6]}", "Report": "New report", "Include": "Yes", "Order": len(df) + 1, "Source": "Reserve pages", "Pages": 1,
               "Numbering": "Continue", "Start": 1, "Style": "1", "In index": "Yes", "Attachment": ""}
        _save_rs(pd.concat([df, pd.DataFrame([row])], ignore_index=True), "Report added")
        draw()

    def remove(i):
        df = report_set(STATE.pack, STATE.cfg)
        confirm("Remove this report?", df.at[i, "Report"], lambda: (_save_rs(df.drop(index=i).reset_index(drop=True), f"Removed {df.at[i, 'Report']}"), draw()),
                "Remove", danger=True)

    def attach_dialog(i):
        df = report_set(STATE.pack, STATE.cfg)
        with ui.dialog() as d, ui.card().classes("w-[560px]"):
            ui.label(f"Attach · {df.at[i, 'Report']}").classes("text-lg font-semibold")
            cur = STATE.file_name_of(df.at[i, "Attachment"])
            if cur:
                ui.html(f'<span class="pill ok">Attached: {cur}</span>', sanitize=True)

            def got(name, data):
                if not name.lower().endswith((".pdf", ".docx")):
                    ui.notify("Use a PDF or a Word (.docx) file", type="warning")
                    return
                fid = STATE.add_attachment(name, data)
                df2 = report_set(STATE.pack, STATE.cfg)
                df2.at[i, "Attachment"] = str(fid)
                _save_rs(df2, f"{df2.at[i, 'Report']}: attached {name}")
                d.close()
                pages.clear()
                draw()
            upload("PDF or Word file", got, ".pdf,.docx")
            ui.button("Close", on_click=d.close).props("flat").classes("self-end")
        d.open()
    draw()


# ------------------------------------------------------------------ look
def look_tab():
    th = STATE.cfg["doc_themes"]
    with ui.row().classes("w-full gap-4 no-wrap items-start"):
        left = ui.column().classes("w-[440px] flex-none gap-3")
        right = ui.column().classes("flex-1 min-w-0 max-h-[78vh] overflow-auto")

    @ui.refreshable
    def preview():
        R = STATE.R
        doc = build_document(R, STATE.pack, STATE.cfg, ["Balance Sheet"])
        ui.html(render_html(doc, editable=False, style=style(STATE.pack, STATE.cfg)), sanitize=False).classes("w-full")

    @ui.refreshable
    def controls():
        st = style(STATE.pack, STATE.cfg)
        with card("Theme"):
            with ui.grid(columns=2).classes("w-full gap-2"):
                for name, t in th["themes"].items():
                    sel = name == st["theme"]
                    with ui.column().classes(f"action-tile gap-0 p-3 {'sit-on' if sel else ''}").on(
                            "click", lambda name=name: set_vals({"theme": name}, f"Theme {name}")):
                        ui.html(f'<div style="height:6px;width:100%;min-width:150px;border-radius:3px;background:linear-gradient(90deg,{t["heading_color"]} 40%,{t["accent_color"]} 40%);margin-bottom:6px"></div>', sanitize=False)
                        ui.label(name).classes("t text-sm")
                        ui.label(f"{t['font']} · {t['base_size']} pt").classes("d")
        with card("Your changes to the theme"):
            for key, spec in th["settings"].items():
                if key == "logo":
                    continue
                v = st.get(key)
                if spec["type"] == "select":
                    w = ui.select(spec["options"], value=v if v in spec["options"] else spec["options"][0], label=spec["label"])
                elif spec["type"] == "number":
                    w = ui.number(spec["label"], value=v, min=spec["min"], max=spec["max"], step=spec["step"])
                elif spec["type"] == "color":
                    w = ui.color_input(spec["label"], value=v)
                elif spec["type"] == "switch":
                    w = ui.switch(spec["label"], value=bool(v))
                else:
                    w = ui.input(spec["label"], value=v or "")
                if spec["type"] != "switch":
                    w.props("outlined dense").classes("w-full")
                if spec["type"] in ("text", "number"):
                    w.on("blur", lambda e, key=key, w=w: set_vals({key: w.value}, key))
                else:
                    w.on_value_change(lambda e, key=key: set_vals({key: e.value}, key))
            ui.button("Back to the theme's settings", icon="restart_alt", on_click=lambda: set_vals({"theme": st["theme"]}, "Reset look")).props(
                "flat no-caps color=grey-8")
        with card("Logo"):
            logo_upload(lambda: (controls.refresh(), preview.refresh()))

    def set_vals(values, what):
        if STATE.locked:
            ui.notify("This year is Final and locked", type="warning")
            return
        STATE.save("Doc_Style", set_style(STATE.pack, values), "Look", what)
        controls.refresh()
        preview.refresh()
    with left:
        controls()
    with right:
        preview()


# ------------------------------------------------------------------ wording
def wording_tab():
    box = ui.column().classes("w-full gap-3")

    def draw():
        box.clear()
        std = {k: v for k, v in STATE.cfg["doc_texts"].items() if not k.startswith("_")}
        cur = texts(STATE.pack, STATE.cfg)
        rows = pd.DataFrame([{"Key": k, "Standard wording": plain(v), "Your wording": plain(cur.get(k, v)) if cur.get(k, v) != v else "",
                              "Changed": "✔" if cur.get(k, v) != v else ""} for k, v in std.items()])
        labs = label_overrides(STATE.pack)
        with box:
            with card("Sentences and titles", "click a row to change it"):
                q = ui.input(placeholder="Search").props("outlined dense clearable").classes("w-72")
                g = grid(rows, [text_col("Changed", header="✔", width=60), text_col("Standard wording", flex=1, wrapText=True, autoHeight=True),
                                text_col("Your wording", flex=1, wrapText=True, autoHeight=True)], height=420)
                q.on_value_change(lambda e: g.run_grid_method("setGridOption", "quickFilterText", e.value or ""))
                g.on("cellClicked", lambda e: edit_text_key(e.args["data"]["Key"], draw) if e.args.get("data") else None)
            with card("Table labels you changed"):
                if not labs:
                    empty("label", "None yet", "Click any table heading or label in Document Studio to change its wording.")
                for k, v in labs.items():
                    with ui.row().classes("w-full todo-row no-wrap items-center"):
                        ui.label(k).classes("flex-1 text-sm text-slate-500")
                        ui.icon("arrow_forward")
                        ui.label(v).classes("flex-1 text-sm font-medium")
                        ui.button(icon="edit", on_click=lambda k=k: edit_label(k, draw)).props("flat round dense")
    draw()
