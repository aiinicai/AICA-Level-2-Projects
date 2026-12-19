"""Review & cast (every tie-out with drill-down) and Export (Excel / Word / PDF, version saved)."""
from datetime import datetime

import pandas as pd
from nicegui import run, ui

from engine.convert import docx_to_pdf
from engine.docx_writer import render_docx
from engine.excel_writer import write_excel
from engine.loader import pack_to_bytes
from engine.pdf_writer import render_pdf
from engine.docstyle import report_set
from engine.report_model import build_document
from engine.review import consistency, variance_rows
from engine.utils import current_user, fill

from ..components import save_file, card, empty, grid, kpi, num_col, refresh_grid, text_col
from ..shell import frame, refresh, step_nav
from ..state import STATE, fy_label


@ui.page("/review")
def review_page(tab: str = "ties"):
    page = frame("review", "Review & cast", "Every tie-out - trial balance, statements, notes, schedules, note forms, previous year")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    with page:
        vrows = variance_rows(R, STATE.pack, STATE.cfg)
        need = sum(1 for v in vrows if v["Needs comment"] and not v["Comment"])
        cons = consistency(R, STATE.pack, STATE.cfg)
        nopen = STATE.db.open_notes(STATE.yid)
        with ui.tabs().props("dense align=left no-caps").classes("w-full") as tabs:
            t1 = ui.tab("ties", "Casting & tie-outs", icon="fact_check")
            t2 = ui.tab("var", f"Variance review{f' ({need})' if need else ''}", icon="compare_arrows")
            t3 = ui.tab("con", f"Wording check{f' ({len(cons)})' if cons else ''}", icon="spellcheck")
            t4 = ui.tab("notes", f"Review notes{f' ({nopen})' if nopen else ''}", icon="rate_review")
        with ui.tab_panels(tabs, value=tab if tab in ("ties", "var", "con", "notes") else "ties").classes("w-full bg-transparent"):
            with ui.tab_panel(t1).classes("p-0 gap-4 flex flex-col"):
                ck = STATE.checks()
                c = STATE.counts()
                with ui.row().classes("w-full gap-3"):
                    kpi("Checks passing", c["ok"], "ok")
                    kpi("Warnings", c["warn"], "warn" if c["warn"] else "ok")
                    kpi("Errors", c["err"], "err" if c["err"] else "ok")
                iss = [i for i in R.issues if i[0] in ("Error", "Warning")]
                if iss:
                    with card("Messages", "from building the statements"):
                        for lvl, area, msg in iss:
                            with ui.row().classes("w-full todo-row no-wrap"):
                                ui.icon("error" if lvl == "Error" else "warning", color="negative" if lvl == "Error" else "warning")
                                ui.label(area).classes("hint w-36")
                                ui.label(msg).classes("text-sm")
                with card("Casting and tie-outs"):
                    with ui.row().classes("w-full items-center"):
                        show = ui.toggle({"all": "All", "bad": "Not OK"}, value="bad" if (c["err"] or c["warn"]) else "all").props("no-caps dense")
                        areas = ["(all areas)"] + sorted(ck["Area"].unique().tolist())
                        area = ui.select(areas, value="(all areas)").props("outlined dense").classes("w-64")
                    cols = [text_col("Status", width=105, cellClassRules={":ag-cell-bad": "x => x.value == 'Error'", ":ag-cell-warn": "x => x.value == 'Warning'"}),
                            text_col("Area", width=150), text_col("Check", flex=3, minWidth=320), text_col("Year", width=70),
                            num_col("A", "Figure", width=140), num_col("B", "Should equal", width=140), num_col("Difference", width=120)]

                    def view():
                        d = ck.copy()
                        if show.value == "bad":
                            d = d[~d["Status"].isin(["OK", "Rounding"])]
                        if area.value != "(all areas)":
                            d = d[d["Area"] == area.value]
                        return d
                    g = grid(view(), cols, height=440)
                    show.on_value_change(lambda: refresh_grid(g, view()))
                    area.on_value_change(lambda: refresh_grid(g, view()))
                with card("Drill-down", "statement line → note rows → GLs with TB, adjustments and final"):
                    opts = {code: f"{ln['item']['label']}" for code, ln in R.lines.items() if (R["values"][code]["CY"] or R["values"][code]["PY"])}
                    sel = ui.select(opts, with_input=True, label="Statement line").props("outlined dense").classes("w-[520px]")
                    box = ui.column().classes("w-full")

                    def drill(e):
                        box.clear()
                        with box:
                            t = R.tb[R.tb["Line Code"] == e.value][["GL Code", "GL Name", "Sub-head", "CY Closing", "Adj CY", "Final CY", "PY ERP", "Adj PY", "Final PY"]]
                            grid(t, [text_col("GL Code", width=120), text_col("GL Name", flex=2), text_col("Sub-head", "Note row", flex=2)] +
                                 [num_col(x, width=120) for x in ("CY Closing", "Adj CY", "Final CY", "PY ERP", "Adj PY", "Final PY")], height=min(80 + 33 * len(t), 420))
                    sel.on_value_change(drill)
            with ui.tab_panel(t2).classes("p-0"):
                variance_tab(R, vrows)
            with ui.tab_panel(t3).classes("p-0"):
                consistency_tab(cons)
            with ui.tab_panel(t4).classes("p-0"):
                notes_tab(R)
        step_nav("review")


def variance_tab(R, rows):
    vr = STATE.cfg["settings"].get("variance_review", {})
    df = pd.DataFrame(rows)
    with card("Variance review", None):
        with ui.row().classes("w-full items-center gap-3"):
            only = ui.toggle({"need": "Needs comment", "all": "All lines"}, value="need" if df["Needs comment"].any() else "all").props("no-caps dense")
            ui.icon("info", color="grey-6").tooltip(f"Flagged: change above {vr.get('pct', 10)}% and above {vr.get('min_share', 0.5)}% of the statement total "
                                                     f"(Settings file: variance_review). Comments are saved with the year and go to the Excel output.")
        cols = [text_col("Statement", width=150), text_col("Line", flex=2, minWidth=220,
                                                            cellClassRules={"font-semibold": "data.Total"}),
                text_col("Note", width=80, filter=False), num_col("CY", fy_label(R.fy_end) if R.fy_end else "CY", width=130, filter=False),
                num_col("PY", fy_label(R.py_end) if R.py_end else "PY", width=130, filter=False), num_col("Change", width=120, filter=False),
                num_col("Change %", width=105, d=1, filter=False, cellClassRules={"text-red-700 font-semibold": "data['Needs comment'] && !data.Comment"}),
                text_col("Comment", editable=True, flex=3, minWidth=260,
                         tooltipValueGetter="() => 'Double-click to type the reason for the change'")]

        def view():
            d = df if only.value == "all" else df[df["Needs comment"]]
            return d.reset_index(drop=True)
        cur = {"d": view()}

        def save(ix, col, val):
            line = cur["d"].at[ix, "Line"]
            vc = STATE.pack["Variance_Comments"].copy()
            vc = vc[vc["Line"].astype(str) != line]
            if str(val or "").strip():
                vc = pd.concat([vc, pd.DataFrame([{"Line": line, "Comment": str(val).strip()}])], ignore_index=True)
            STATE.save("Variance_Comments", vc, "Comment", f"{line}: {val}")
            df.loc[df["Line"] == line, "Comment"] = str(val or "").strip()
        g = grid(cur["d"], cols, height=520, on_change=save)

        def flip():
            cur["d"] = view()
            refresh_grid(g, cur["d"])
        only.on_value_change(flip)


def consistency_tab(rows):
    with card("Wording check", "wording compared with the figures, the fields and the year"):
        if not rows:
            empty("task_alt", "No issues found", "Every field exists, year-end dates match this year, and amounts written in the text agree to the statements.")
            return
        grid(pd.DataFrame(rows), [text_col("Where", flex=2, minWidth=220), text_col("Issue", width=230), text_col("Found", width=170),
                                  text_col("Suggestion", flex=3, minWidth=300)], height=min(90 + 34 * len(rows), 520))
        ui.label("Fix the wording in Document Studio (or the template); the list updates when you come back.").classes("hint")


def notes_tab(R):
    targets = ["General"] + [f"{st.get('sheet', k)} · {r['label']}" for k, st in R.statements.items() for r in st["rows"] if r.get("kind") == "line"] + \
              [f"Note {n['no']} · {n['title']}" for n in R.notes if n.get("no")]
    box = ui.column().classes("w-full gap-3")

    async def attach(n, e):
        data = await e.file.read() if hasattr(e, "file") else e.content.read()
        name = e.file.name if hasattr(e, "file") else e.name
        STATE.db.add_file(STATE.yid, None, name, f"Evidence:{n['id']}", data)
        STATE.db.log(STATE.yid, "Review notes", "Supporting file", f"{n['target']}: {name}", company_id=STATE.cid)
        draw()

    def draw():
        box.clear()
        notes = STATE.db.notes(STATE.yid)
        evid = {}
        for f in STATE.db.files(STATE.yid):
            if str(f["kind"]).startswith("Evidence:"):
                evid.setdefault(int(f["kind"].split(":")[1]), []).append(f)
        with box:
            with card("Raise a review note", None):
                with ui.row().classes("w-full items-start gap-3 no-wrap"):
                    tg = ui.select(targets, value="General", with_input=True, label="About").props("outlined dense").classes("w-80")
                    tx = ui.textarea("Note").props("outlined dense autogrow").classes("flex-1")

                    def add():
                        if not (tx.value or "").strip():
                            ui.notify("Type the note", type="warning")
                            return
                        STATE.db.add_note(STATE.yid, tg.value or "General", tx.value.strip(), current_user())
                        draw()
                    ui.button("Raise", icon="add_comment", on_click=add).props("unelevated color=primary no-caps")
            show = {"v": "Open"}
            with card(f"Notes · {sum(n['status'] == 'Open' for n in notes)} open, {sum(n['status'] == 'Cleared' for n in notes)} cleared", None):
                if not notes:
                    empty("rate_review", "No review notes", "Reviewers raise notes here; preparers reply and clear them. Open notes are flagged before Final.")
                for n in notes:
                    opn = n["status"] == "Open"
                    with ui.row().classes("w-full todo-row no-wrap items-start"):
                        ui.icon("radio_button_unchecked" if opn else "check_circle", color="warning" if opn else "positive").classes("mt-1")
                        with ui.column().classes("gap-0 flex-1"):
                            ui.label(n["target"]).classes("text-xs hint")
                            ui.label(n["text"]).classes("text-sm")
                            ui.label(f"{n['raised_by']} · {n['raised'][:16]}" + (f"  ·  cleared by {n['cleared_by']} {n['cleared'][:16]}: {n['reply']}" if not opn else "")
                                     ).classes("hint text-xs")
                            with ui.row().classes("gap-1 items-center"):
                                for f in evid.get(n["id"], []):
                                    ui.button(f["name"], icon="attach_file", on_click=lambda f=f: save_file(STATE.db.file_bytes(f["id"])[1], f["name"])
                                              ).props("flat dense no-caps size=sm color=primary").tooltip("Supporting file - click to save a copy")
                                ui.upload(label="Attach supporting file", auto_upload=True, max_file_size=50_000_000,
                                          on_upload=lambda e, n=n: attach(n, e)).props("flat dense color=grey-2 text-color=primary").classes("w-60")
                        if opn:
                            rp = ui.input("Reply / action taken").props("outlined dense").classes("w-72")
                            ui.button("Clear", icon="done", on_click=lambda n=n, rp=rp: (STATE.db.set_note(n["id"], "Cleared", current_user(), rp.value or ""), draw())
                                      ).props("flat dense no-caps color=positive")
                        else:
                            ui.button("Reopen", icon="undo", on_click=lambda n=n: (STATE.db.set_note(n["id"], "Open", current_user()), draw())
                                      ).props("flat dense no-caps")
            _ = show
    draw()


@ui.page("/export")
def export_page():
    page = frame("export", "Export", "Excel with live formulas, editable Word, print-ready PDF - each export is a numbered version")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    co = R.company
    with page:
        c = STATE.counts()
        issued = STATE.is_issued()
        if c["err"]:
            with ui.row().classes("w-full card items-center no-wrap"):
                ui.icon("error", color="negative").classes("text-2xl")
                ui.label(f"{c['err']} check(s) fail - you can still export a draft, but review them first.").classes("flex-1")
                ui.button("Open Review & cast", on_click=lambda: ui.navigate.to("/review")).props("flat no-caps")
        with ui.row().classes("w-full gap-4 items-start"):
            with card("What goes in", None, "w-[380px] flex-none"):
                inc = report_set(STATE.pack, STATE.cfg)
                inc = inc[inc["Include"].str.lower() == "yes"]
                for _, r in inc.iterrows():
                    ui.label(("📄 " if str(r["Source"]).startswith("App") else "📎 ") + r["Report"]).classes("text-sm")
                ui.button("Change reports, order or page numbers", icon="auto_stories", on_click=lambda: ui.navigate.to("/layout")).props(
                    "flat no-caps dense")
                ui.separator()
                draft = ui.switch("Mark as DRAFT (watermark and file name)", value=not issued)
                ver = STATE.current_version()
                ui.html(f'<span class="pill {"ok" if issued else "mute"}">{"Issued" if issued else "Draft"} · next export saves a new version after {ver}</span>',
                        sanitize=False)
            with card("Download", None, "flex-1"):
                status = ui.label("").classes("hint")

                async def make(kind):
                    status.text = "Preparing..."
                    st = STATE.settings
                    sel = None
                    doc = build_document(R, STATE.pack, STATE.cfg, sel)
                    title = co.get("Company Name", "")
                    when = datetime.now()
                    v = STATE.backup(f"Exported {kind.upper()}", "Export") if kind != "pack" else None
                    vlab = v["label"] if v else STATE.current_version()
                    status_txt = STATE.db.year(STATE.yid).get("status", "")
                    show_stamp = st.get("version_stamp_on", "Drafts only")
                    stamp = ""
                    if show_stamp == "Always" or (show_stamp == "Drafts only" and draft.value):
                        stamp = fill(STATE.cfg["doc_texts"].get("stamp", "{version}"), {
                            "version": vlab, "date": when.strftime(st.get("display_date_format", "%d-%m-%Y")),
                            "time": when.strftime(st.get("display_time_format", "%H:%M")), "status": "Draft" if draft.value else status_txt})
                    meta = {"stamp": stamp, "draft": draft.value}
                    att = STATE.attachments()
                    try:
                        if kind == "xlsx":
                            data, _ = await run.io_bound(write_excel, R, STATE.pack, STATE.cfg, meta)
                        elif kind == "docx":
                            data = await run.io_bound(render_docx, doc, STATE.cfg, title, meta, {k: (x[0], x[2]) for k, x in att.items()})
                        elif kind == "pdf":
                            data = await run.io_bound(render_pdf, doc, STATE.cfg, title, meta, await _pdf_attachments(att))
                        elif kind == "pdfw":
                            d = await run.io_bound(render_docx, doc, STATE.cfg, title, meta, {k: (x[0], x[2]) for k, x in att.items()})
                            data, _ = await run.io_bound(docx_to_pdf, d, STATE.cfg)
                            kind = "pdf"
                        else:
                            data = pack_to_bytes(STATE.pack, STATE.cfg)
                    except Exception as e:  # noqa: BLE001
                        status.text = ""
                        ui.notify(f"Could not create the file: {e}", type="negative", timeout=8000, multi_line=True)
                        return
                    ext = "xlsx" if kind in ("xlsx", "pack") else kind
                    name = STATE.out_name("pack" if kind == "pack" else "fs", ext, vlab, when)
                    if draft.value and kind != "pack" and "draft" not in name.lower():
                        name = name[: -len(ext) - 1] + f" DRAFT.{ext}"
                    keep = kind != "pack" and (issued or st.get("keep_draft_exports"))
                    sha = STATE.db.add_file(STATE.yid, v["id"] if v else None, name, kind.upper(), data, keep_bytes=keep)
                    STATE.db.log(STATE.yid, "Export", "Export", f"{name} · fingerprint {sha[:16]}", company_id=STATE.cid)
                    STATE.outputs[kind] = name
                    await save_file(data, name)
                    status.text = f"Saved {name}"
                    refresh()
                with ui.row().classes("w-full gap-3"):
                    for kind, icon, t, d in (("xlsx", "grid_on", "Excel", "Live formulas: TB → notes → statements → casting"),
                                             ("docx", "description", "Word", "Editable; contents page numbers update on opening"),
                                             ("pdf", "picture_as_pdf", "PDF", "Print-ready with page numbers and attachments"),
                                             ("pdfw", "picture_as_pdf", "PDF via Word", "Needs Microsoft Word or LibreOffice on this PC"),
                                             ("pack", "save", "Input Pack (backup)", "Every input - restore any time")):
                        with ui.column().classes("action-tile w-[220px] gap-0").on("click", lambda kind=kind: make(kind)):
                            ui.icon(icon)
                            ui.label(t).classes("t")
                            ui.label(d).classes("d")
                ui.label("Every file is named with the version, date and time (Settings → Files & versions) and listed in Versions & backups "
                         "with its fingerprint.").classes("hint")
        step_nav("export")


async def _pdf_attachments(att):
    """PDF attachments as they are; Word attachments converted to PDF when Word / LibreOffice is available."""
    out = {}
    for k, (kind, name, data) in att.items():
        if kind == "pdf":
            out[k] = data
        else:
            try:
                out[k], _ = await run.io_bound(docx_to_pdf, data, STATE.cfg)
            except Exception:  # noqa: BLE001 - placeholder pages are printed instead
                pass
    return out


_ = (pd, empty)
