"""Settings & templates, Help."""
import pandas as pd
from nicegui import ui

from engine.forms import guide_bytes

from ..components import card, confirm, empty, save_file
from ..rules_ui import rules_panel
from ..shell import frame, refresh
from ..state import HELP_DIR, ROOT, STATE


@ui.page("/settings")
def settings_page(tab: str = "appearance"):
    page = frame("settings", "Settings & templates", "Mapping rules and sources, file names and versions, saved templates", need_company=False)
    if page is None:
        return
    with page:
        with ui.tabs(value=tab).props("align=left inline-label").classes("w-full") as tabs:
            for k, lab, ic in (("appearance", "Appearance", "palette"), ("rules", "Mapping rules", "rule"), ("sources", "Mapping sources", "low_priority"),
                               ("files", "Files & versions", "badge"), ("templates", "Templates", "inventory_2"), ("general", "General", "tune")):
                ui.tab(k, lab, icon=ic)
        with ui.tab_panels(tabs, value=tab).classes("w-full bg-transparent"):
            with ui.tab_panel("appearance").classes("p-0"):
                appearance_tab()
            with ui.tab_panel("rules").classes("p-0"):
                with card():
                    rules_panel()
            with ui.tab_panel("sources").classes("p-0"):
                sources_tab()
            with ui.tab_panel("files").classes("p-0"):
                files_tab()
            with ui.tab_panel("templates").classes("p-0"):
                templates_tab()
            with ui.tab_panel("general").classes("p-0"):
                general_tab()


def appearance_tab():
    from .. import theme
    T = theme._T
    cur = STATE.settings.get("app_theme") or T["default_theme"]
    with card("Colours of the app", "the financial statements have their own look - Report set & pages → Look"):
        with ui.grid(columns=3).classes("w-full gap-3"):
            for name, c in T["themes"].items():
                sel = name == cur
                with ui.column().classes(f"action-tile gap-1 p-3 {'ring-2' if sel else ''}").style(f"--tw-ring-color:{c['primary']}").on(
                        "click", lambda name=name: (STATE.set_setting("app_theme", name), ui.navigate.reload())):
                    ui.html(f'<div style="display:flex;gap:4px"><span style="width:34px;height:22px;border-radius:5px;background:{c["primary"]}"></span>'
                            f'<span style="width:34px;height:22px;border-radius:5px;background:{c["navy"]}"></span>'
                            f'<span style="width:34px;height:22px;border-radius:5px;background:{c["bg"]};border:1px solid #CBD5E1"></span></div>', sanitize=False)
                    ui.label(name + ("  ✓" if sel else "")).classes("t text-sm")
    with card("Text size"):
        ui.toggle(list(T["text_sizes"]), value=STATE.settings.get("app_text_size") or T["default_text_size"],
                  on_change=lambda e: (STATE.set_setting("app_text_size", e.value), ui.navigate.reload())).props("no-caps")


def _reset_btn(key):
    ui.button("Reset to default", icon="restart_alt", on_click=lambda: (STATE.reset_setting(key), ui.notify("Back to default"),
                                                                       ui.navigate.reload())).props("flat dense no-caps color=grey-8")


def sources_tab():
    ms = dict(STATE.settings["mapping"])
    order = list(ms["source_order"])
    on = dict(ms["source_enabled"])
    labs = ms["source_labels"]
    with ui.row().classes("w-full gap-4 items-start"):
        with card("Order of sources", "auto-mapping tries them top to bottom; the first that finds a row wins", "flex-1"):
            box = ui.column().classes("w-full gap-1")

            def draw():
                box.clear()
                with box:
                    for i, src in enumerate(order):
                        with ui.row().classes("w-full todo-row no-wrap items-center"):
                            ui.label(f"{i + 1}.").classes("hint w-6")
                            ui.label(labs.get(src, src)).classes("flex-1")
                            sw = ui.switch(value=on.get(src, True)).props("dense")
                            sw.on_value_change(lambda e, src=src: on.update({src: e.value}))
                            ui.button(icon="arrow_upward", on_click=lambda i=i: mv(i, -1)).props("flat round dense").set_enabled(i > 0)
                            ui.button(icon="arrow_downward", on_click=lambda i=i: mv(i, 1)).props("flat round dense").set_enabled(i < len(order) - 1)

            def mv(i, step):
                j = i + step
                order[i], order[j] = order[j], order[i]
                draw()
            draw()
        with card("Matching strictness", None, "w-[420px] flex-none"):
            sim = ui.number("Similar name: minimum match (%)", value=ms.get("similar_name_cutoff", 86), min=50, max=100, step=1).props(
                "outlined dense").classes("w-full").tooltip("Higher = fewer but surer suggestions")
            kw = ui.number("Keyword: length for 'Medium' confidence", value=ms.get("keyword_medium_score", 8), min=1, max=40, step=1).props(
                "outlined dense").classes("w-full")
            chk = ui.select({k: labs.get(k, k) for k in order}, value=ms.get("check_sources", []), multiple=True,
                            label="Show under 'Suggested - check'").props("outlined dense use-chips").classes("w-full")
    with ui.row().classes("gap-2"):
        def save():
            STATE.set_setting("mapping", dict(ms, source_order=order, source_enabled=on, similar_name_cutoff=int(sim.value or 86),
                                              keyword_medium_score=int(kw.value or 8), check_sources=chk.value))
            STATE._mapper = None
            ui.notify("Saved - used by the next auto-mapping", type="positive")
        ui.button("Save", icon="check", on_click=save).props("unelevated color=primary no-caps")
        _reset_btn("mapping")


def files_tab():
    st = STATE.settings
    toks = st.get("file_name_tokens", {})
    from datetime import datetime
    now = datetime.now()
    with ui.row().classes("w-full gap-4 items-start"):
        with card("Output file names", None, "flex-1"):
            pat = ui.input("Pattern", value=st.get("file_name_pattern", "")).props("outlined dense").classes("w-full")
            with ui.row().classes("gap-1"):
                for k, v in toks.items():
                    ui.button("{" + k + "}", on_click=lambda k=k: (pat.set_value((pat.value or "") + (" - " if pat.value else "") + "{" + k + "}"))).props(
                        "outline dense no-caps size=sm").tooltip(v)
            df = ui.select({f: now.strftime(f) for f in st.get("file_date_format_options", [])}, value=st.get("file_date_format"), label="Date in file names").props(
                "outlined dense").classes("w-full")
            tf = ui.select({f: now.strftime(f) for f in st.get("file_time_format_options", [])}, value=st.get("file_time_format"), label="Time in file names").props(
                "outlined dense").classes("w-full")
            prev = ui.label().classes("pill mute")

            def show():
                from engine.utils import file_name
                tk = {"company": (STATE.company().get("Company Name") if STATE.has else "ABC Limited"), "document": st.get("documents", {}).get("fs", "Financial Statements"),
                      "fy": "FY 2025-26", "version": STATE.current_version() if STATE.has else "v0.3", "date": now.strftime(df.value or "%Y-%m-%d"),
                      "time": now.strftime(tf.value or "%H%M"), "status": "Draft"}
                prev.text = "Preview: " + file_name(pat.value or "", tk, "pdf")
            for w in (pat, df, tf):
                w.on_value_change(show)
            show()
        with card("Versions and stamps", None, "w-[440px] flex-none"):
            stamp = ui.select(st.get("version_stamp_options", []), value=st.get("version_stamp_on"), label="Version stamp in document footers").props(
                "outlined dense").classes("w-full")
            keep = ui.switch("Keep a copy of every draft export (issued files are always kept)", value=bool(st.get("keep_draft_exports")))
            dd = ui.select({f: now.strftime(f) for f in st.get("display_date_format_options", [])}, value=st.get("display_date_format"),
                           label="Dates on screen").props("outlined dense").classes("w-full")

    def save():
        for k, v in (("file_name_pattern", pat.value), ("file_date_format", df.value), ("file_time_format", tf.value), ("version_stamp_on", stamp.value),
                     ("keep_draft_exports", keep.value), ("display_date_format", dd.value)):
            if v != st.get(k):
                STATE.set_setting(k, v)
        ui.notify("Saved", type="positive")
    with ui.row().classes("gap-2"):
        ui.button("Save", icon="check", on_click=save).props("unelevated color=primary no-caps")
        ui.button("Reset file names", icon="restart_alt", on_click=lambda: ([STATE.reset_setting(k) for k in (
            "file_name_pattern", "file_date_format", "file_time_format")], ui.navigate.to("/settings?tab=files"))).props("flat no-caps color=grey-8")


def general_tab():
    st = STATE.settings
    with card(None, None, "w-[560px]"):
        days = ui.number("Keep deleted companies / years in the recycle bin (days)", value=st.get("recycle_bin_days", 30), min=1, max=3650, step=1).props(
            "outlined dense").classes("w-full")
        undo = ui.number("Undo steps remembered", value=st.get("undo_steps", 30), min=1, max=200, step=1).props("outlined dense").classes("w-full")
        lines = ui.number("Changed values shown per audit entry", value=st.get("audit_change_lines", 25), min=5, max=500, step=5).props(
            "outlined dense").classes("w-full")
        rb = ui.select(st.get("rounding_balance_options", []), value=st.get("rounding_balance"), label="Balance sheet rounding difference").props(
            "outlined dense").classes("w-full").tooltip("After rounding to the reporting unit, total assets can differ from total equity and liabilities "
                                                        "by a few units: show it (casting check), or put it into the largest row")

        def save():
            for k, w in (("recycle_bin_days", days), ("undo_steps", undo), ("audit_change_lines", lines)):
                if int(w.value or 0) != st.get(k):
                    STATE.set_setting(k, int(w.value))
            if rb.value != st.get("rounding_balance"):
                STATE.set_setting("rounding_balance", rb.value)
            ui.notify("Saved", type="positive")
        ui.button("Save", icon="check", on_click=save).props("unelevated color=primary no-caps")


def templates_tab():
    with ui.row().classes("w-full gap-4 items-start"):
        with card("Saved TB column layouts", "remembered from the ERP import", "flex-1"):
            ps = STATE.db.templates("tbprofile")
            if not ps:
                ui.label("Save one from Import data → Trial balance from ERP file.").classes("hint")
            for p in ps:
                with ui.row().classes("w-full todo-row no-wrap"):
                    ui.label(p).classes("flex-1")
                    ui.button(icon="delete_outline", on_click=lambda p=p: confirm("Delete this layout?", p, lambda p=p: (
                        STATE.db.delete_template("tbprofile", p), STATE.db.log(STATE.yid, "Templates", "Delete TB layout", p), ui.navigate.to(
                            "/settings?tab=templates")), "Delete", danger=True)).props("flat dense")
        with card("Mapping templates", "a whole company's mapping, reusable", "flex-1"):
            ts = STATE.db.templates("mapping")
            if not ts:
                ui.label("Save one from Map TB → Mapping in Excel, templates and rules.").classes("hint")
            for t in ts:
                with ui.row().classes("w-full todo-row no-wrap"):
                    ui.label(f"{t} · {len(STATE.db.get_template('mapping', t)['data'])} GLs").classes("flex-1")
                    ui.button(icon="delete_outline", on_click=lambda t=t: confirm("Delete this template?", t, lambda t=t: (
                        STATE.db.delete_template("mapping", t), STATE.db.log(STATE.yid, "Templates", "Delete mapping template", t), ui.navigate.to(
                            "/settings?tab=templates")), "Delete", danger=True)).props("flat dense")
            ui.button("Mapping guide (Excel)", icon="download", on_click=lambda: save_file(guide_bytes(STATE.cfg), "Mapping Guide.xlsx")).props("flat no-caps")
        with card("Layout templates", "notes, texts, checklist, forms and report set of a company", "flex-1"):
            if STATE.has:
                with ui.row().classes("w-full no-wrap gap-2"):
                    nm = ui.input(placeholder="Template name").props("outlined dense").classes("flex-1")

                    def save_l():
                        if nm.value and nm.value.strip():
                            STATE.db.save_template("layout", nm.value.strip(), {k: {"columns": list(STATE.pack[k].columns), "data": STATE.pack[k].astype(object).where(
                                pd.notna(STATE.pack[k]), None).values.tolist()} for k in LAYOUT_SHEETS if k in STATE.pack})
                            STATE.db.log(STATE.yid, "Templates", "Save layout template", nm.value.strip(), company_id=STATE.cid)
                            ui.notify("Saved", type="positive")
                            ui.navigate.to("/settings?tab=templates")
                    ui.button("Save this company's", on_click=save_l).props("flat no-caps")
            for t in STATE.db.templates("layout"):
                with ui.row().classes("w-full todo-row no-wrap"):
                    ui.label(t).classes("flex-1")
                    if STATE.has:
                        ui.button("Apply", on_click=lambda t=t: confirm("Apply layout?", "Notes, texts, checklist, forms and report set of this company are "
                                                                        "replaced (a version is saved first).", lambda t=t: apply_layout(t))).props("flat dense no-caps")
                    ui.button(icon="delete_outline", on_click=lambda t=t: confirm("Delete this template?", t, lambda t=t: (
                        STATE.db.delete_template("layout", t), ui.navigate.to("/settings?tab=templates")), "Delete", danger=True)).props("flat dense")


LAYOUT_SHEETS = ("Narratives", "Board_Report", "Note_Settings", "Disclosures", "Questionnaire", "Report_Set", "Doc_Style")


def apply_layout(t):
    STATE.backup(f"Before layout '{t}'", "Auto")
    STATE.save_many({k: pd.DataFrame(v["data"], columns=v["columns"]) for k, v in STATE.db.get_template("layout", t).items()
                     if k in STATE.cfg["schema"]["sheets"]}, "Template", f"Layout '{t}' applied")
    refresh()
    ui.notify("Layout applied", type="positive")


@ui.page("/help")
def help_page(tab: str = "guide"):
    page = frame("help", "Help & self-test", "Guides, videos, the self-test for this PC and the error report", need_company=False)
    if page is None:
        return
    from ..shell import LABEL, LOG_FILE, help_text
    media = HELP_DIR / "media"
    with page:
        with ui.tabs(value=tab).props("align=left inline-label").classes("w-full") as tabs:
            for k, lab, ic in (("guide", "Screen by screen", "menu_book"), ("fields", "Fields", "data_object"), ("videos", "Videos", "smart_display"), ("manual", "User guide", "description"),
                               ("selftest", "Self-test", "health_and_safety"), ("errors", "Error report", "bug_report"), ("security", "Security", "shield")):
                ui.tab(k, lab, icon=ic)
        with ui.tab_panels(tabs, value=tab).classes("w-full bg-transparent"):
            with ui.tab_panel("guide").classes("p-0"):
                with ui.row().classes("w-full gap-4 no-wrap items-start"):
                    lst = ui.column().classes("card w-[260px] flex-none gap-0")
                    body = ui.column().classes("card flex-1 min-w-0")

                    def show(k):
                        body.clear()
                        with body:
                            ui.label(LABEL.get(k, k)).classes("text-xl font-semibold")
                            if (media / f"{k}.mp4").exists():
                                ui.video(f"/help-media/{k}.mp4").classes("w-full max-w-[900px] rounded-lg")
                            ui.markdown(help_text(k), extras=["tables"]).classes("help-md w-full")
                    with lst:
                        for k in [x for x in LABEL]:
                            ui.item(LABEL[k], on_click=lambda k=k: show(k)).classes("rounded-lg")
                    show("home")
            with ui.tab_panel("videos").classes("p-0"):
                vids = sorted(media.glob("*.mp4"))
                if not vids:
                    empty("smart_display", "No videos in this copy", "The videos are in config/help/media.")
                with ui.grid(columns=3).classes("w-full gap-4"):
                    for v in vids:
                        with ui.column().classes("card gap-1"):
                            ui.label(LABEL.get(v.stem, v.stem)).classes("font-semibold")
                            ui.video(f"/help-media/{v.name}").classes("w-full rounded")
            with ui.tab_panel("fields").classes("p-0"):
                fields_tab()
            with ui.tab_panel("manual").classes("p-0"):
                with card():
                    ui.markdown((ROOT / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8"), extras=["tables"]).classes("help-md w-full")
            with ui.tab_panel("selftest").classes("p-0"):
                selftest_tab()
            with ui.tab_panel("errors").classes("p-0"):
                with card("Error report", "the technical details of any problem, for support - contains no amounts"):
                    txt = LOG_FILE.read_text(encoding="utf-8", errors="replace")[-20000:] if LOG_FILE.exists() else ""
                    if not txt.strip():
                        empty("check_circle", "No errors recorded", "")
                    else:
                        ui.code(txt).classes("w-full max-h-[55vh] overflow-auto text-xs")
                        with ui.row():
                            ui.button("Copy", icon="content_copy", on_click=lambda: (ui.clipboard.write(txt), ui.notify("Copied"))).props("flat no-caps")
                            ui.button("Save as text file", icon="download", on_click=lambda: save_file(txt.encode("utf-8"), "IndAS FS Studio error report.txt")).props(
                                "flat no-caps")
                            ui.button("Clear", icon="delete_outline", on_click=lambda: (LOG_FILE.write_text(""), ui.navigate.to("/help?tab=errors"))).props(
                                "flat no-caps color=grey-8")
            with ui.tab_panel("security").classes("p-0"):
                with card():
                    ui.markdown((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), extras=["tables"]).classes("help-md w-full")


def fields_tab():
    from engine.docstyle import doc_ctx
    from engine.fields import catalogue
    from ..components import grid, text_col
    with card("Fields you can use in any wording", "in the editor click 'Insert field' (or type {) - the field always shows the latest value"):
        if not STATE.R:
            empty("data_object", "Open a company to see the fields with their values", "")
            return
        df = pd.DataFrame(catalogue(STATE.cfg, doc_ctx(STATE.R))).rename(columns={"label": "Field", "group": "Group", "value": "Value now", "key": "Code"})
        q = ui.input(placeholder="Search").props("outlined dense clearable").classes("w-72")
        g = grid(df[["Group", "Field", "Value now", "Code"]], [text_col("Group", width=190), text_col("Field", flex=2), text_col("Value now", flex=1),
                                                                text_col("Code", width=200)], height=520)
        q.on_value_change(lambda e: g.run_grid_method("setGridOption", "quickFilterText", e.value or ""))
        ui.label("The code is what is stored, e.g. {company_name}; you never need to type it.").classes("hint")


def selftest_tab():
    import io as _io
    from nicegui import run
    from ..components import grid, kpi, text_col
    from ..selftest import run_selftest
    async def go():
        box.clear()
        with box:
            with ui.row().classes("items-center gap-2"):
                ui.spinner()
                ui.label("Testing… about a minute")
        res = await run.io_bound(run_selftest)
        df = pd.DataFrame(res)
        STATE.db.log(STATE.yid, "Self-test", "Run", f"{(df['Result'] == 'Pass').sum()} pass, {(df['Result'] == 'Warning').sum()} warning, "
                                                    f"{(df['Result'] == 'Fail').sum()} fail")
        box.clear()
        with box:
            with ui.row().classes("gap-3 items-center"):
                kpi("Pass", int((df["Result"] == "Pass").sum()), "ok")
                kpi("Warning", int((df["Result"] == "Warning").sum()), "warn" if (df["Result"] == "Warning").any() else "ok")
                kpi("Fail", int((df["Result"] == "Fail").sum()), "err" if (df["Result"] == "Fail").any() else "ok")

                def xlsx():
                    b = _io.BytesIO()
                    df.to_excel(b, index=False, sheet_name="Self-test")
                    return b.getvalue()
                ui.button("Save the report", icon="download", on_click=lambda: save_file(xlsx(), STATE.out_name("tests", "xlsx") if STATE.has else
                                                                                         "Self-test report.xlsx")).props("flat no-caps")
            grid(df, [text_col("Area", width=130), text_col("Test", width=280), text_col("Result", width=110,
                                                                                      cellClassRules={":ag-cell-bad": "x => x.value === 'Fail'",
                                                                                                      ":ag-cell-warn": "x => x.value === 'Warning'"}),
                      text_col("Detail", flex=1, tooltipField="Detail"), text_col("Seconds", width=100)], height=min(110 + 33 * len(df), 520))
    with card("Self-test", "checks this PC: data file, backups, fonts, and builds the demo company's Excel, Word and PDF"):
        ui.button("Run the self-test", icon="play_arrow", on_click=go).props("unelevated color=primary no-caps")
        ui.button("Show the welcome tour again", icon="tour", on_click=lambda: (STATE.db.delete_template("app", "tour_done"),
                                                                               ui.navigate.to("/home"))).props("flat no-caps")
    box = ui.column().classes("w-full gap-3")


_ = refresh
