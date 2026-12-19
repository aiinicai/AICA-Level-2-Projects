"""Versions & backups: financial years (status, Final lock, roll forward), numbered versions (restore, compare, issued files),
whole-database backups (manual, automatic, password), file fingerprint check, the audit trail and the recycle bin."""
import hashlib
import io
from datetime import datetime

import pandas as pd
from nicegui import run, ui

from engine.compute import build
from engine.diffs import compare_figures, compare_packs
from engine.redline import redline_docx
from engine.report_model import build_document
from engine.utils import long_date

from ..components import card, confirm, empty, grid, kpi, num_col, refresh_grid, save_file, text_col, upload
from ..shell import frame, refresh
from ..state import STATE, fy_label


def _when(ts):
    st = STATE.settings
    try:
        d = datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S")
        return d.strftime(f"{st.get('display_date_format', '%d-%m-%Y')} {st.get('display_time_format', '%H:%M')}")
    except ValueError:
        return str(ts)


@ui.page("/years")
def versions_page(tab: str = "years"):
    page = frame("years", "Versions & backups", "Years, numbered versions, comparison, backups, audit trail and recycle bin", need_company=False)
    if page is None:
        return
    tabs_all = (("years", "Financial years", "event"), ("versions", "Versions", "history"), ("compare", "Compare", "difference"),
                ("backups", "Backups", "backup"), ("audit", "Audit trail", "policy"), ("bin", "Recycle bin", "delete_sweep"))
    shown = [t for t in tabs_all if STATE.has or t[0] in ("backups", "bin")]
    tab = tab if any(t[0] == tab for t in shown) else shown[0][0]
    with page:
        with ui.tabs(value=tab).props("align=left inline-label").classes("w-full") as tabs:
            for k, lab, ic in shown:
                ui.tab(k, lab, icon=ic)
        with ui.tab_panels(tabs, value=tab).classes("w-full bg-transparent"):
            if STATE.has:
                with ui.tab_panel("years").classes("p-0"):
                    years_tab()
                with ui.tab_panel("versions").classes("p-0"):
                    versions_tab()
                with ui.tab_panel("compare").classes("p-0"):
                    compare_tab()
            with ui.tab_panel("backups").classes("p-0"):
                backups_tab()
            if STATE.has:
                with ui.tab_panel("audit").classes("p-0"):
                    audit_tab()
            with ui.tab_panel("bin").classes("p-0"):
                bin_tab()


# ------------------------------------------------------------------ financial years
def years_tab():
    R = STATE.R
    ys = STATE.years()
    statuses = STATE.settings.get("statuses", ["Draft", "In review", "Final"])
    final = STATE.settings.get("final_status", "Final")
    with card("Financial years"):
        for y in ys:
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.icon("lock" if y.get("locked") else "event", color="orange-9" if y.get("locked") else "primary")
                ui.label(f"{fy_label(y['fy_end'])} · year ended {long_date(y['fy_end'])}").classes(
                    "flex-1 font-semibold" if y["id"] == STATE.yid else "flex-1")
                st = ui.select(statuses, value=y["status"] if y["status"] in statuses else statuses[0]).props("outlined dense").classes("w-36")
                st.on_value_change(lambda e, y=y, st=st: status_change(y, e.value, st))
                if y["id"] != STATE.yid:
                    ui.button("Open", on_click=lambda y=y: (STATE.open(STATE.cid, y["id"]), ui.navigate.to("/home"))).props("flat dense no-caps")
                else:
                    ui.html('<span class="pill ok">open</span>', sanitize=False)
        nxt = R.fy_end.replace(year=R.fy_end.year + 1) if R and R.fy_end else None
        exists = nxt and any(y["fy_end"] == nxt.isoformat() for y in ys)

        def roll():
            def go():
                STATE.roll_forward()
                ui.notify("Next year created - import its trial balance", type="positive")
                ui.navigate.to("/import")
            if STATE.db.year(STATE.yid).get("status") != final:
                confirm("This year is not Final yet", "You can roll forward now; if this year changes later, the Previous-year check in the new "
                        "year shows the differences and re-syncs them with one click.", go, "Roll forward anyway")
            else:
                go()
        with ui.row().classes("w-full gap-2 mt-2"):
            b = ui.button(f"Create {fy_label(nxt) if nxt else 'next year'} from this year", icon="arrow_forward", on_click=roll).props(
                "unelevated color=primary no-caps")
            b.set_enabled(bool(nxt) and not exists)
            if exists:
                b.tooltip("That year already exists - open it from the list")
            ui.button("Delete this year", icon="delete_outline", on_click=lambda: confirm(
                "Move this year to the recycle bin?", f"You can restore it from the Recycle bin for {STATE.settings.get('recycle_bin_days', 30)} days.",
                del_year, "Move to recycle bin", danger=True)).props("flat no-caps color=negative").set_enabled(len(ys) > 1)


def del_year():
    yid = STATE.yid
    STATE.db.log(yid, "All", "Delete year", "Moved to recycle bin", company_id=STATE.cid)
    STATE.db.delete_year(yid)
    STATE.open(STATE.cid, STATE.years()[0]["id"])
    ui.navigate.to("/home")


def status_change(y, new, sel):
    final = STATE.settings.get("final_status", "Final")
    old = y["status"]
    if new == old:
        return
    if y.get("locked"):
        sel.value = old
        unlock_dialog(y)
        return
    if new == final:
        from engine.checklist import status as ck_status, summary as ck_summary
        pk = STATE.pack if y["id"] == STATE.yid else STATE.db.load_pack(y["id"], STATE.cfg)
        miss = ck_summary(ck_status(pk, STATE.cfg))["missing"]
        if miss:
            sel.value = old
            ui.notify(f"{miss} checklist answer(s) are 'No' without a reason - complete them on Checklist & forms before marking {final}",
                      type="negative", timeout=8000)
            return

        def do():
            if y["id"] != STATE.yid:
                STATE.open(STATE.cid, y["id"])
            STATE.db.set_status(y["id"], new)
            v = STATE.backup("Issued", "Final", issue=True)
            STATE.db.set_lock(y["id"], True, "")
            STATE.db.log(y["id"], "Status", "Final - locked", f"{v['label']} issued", old, new, STATE.cid)
            ui.notify(f"{v['label']} issued and the year is locked", type="positive")
            ui.navigate.reload()
        sel.value = old
        on = STATE.db.open_notes(y["id"])
        warn = f" {on} review note(s) are still open - clear them on Review & cast first, or go ahead if they are settled." if on else ""
        confirm(f"Mark {fy_label(y['fy_end'])} as {final}?", "Saves the issued version (next whole number, e.g. v1.0) and locks the year "
                "against changes. Export the final files after this." + warn, do, f"Mark {final} and lock")
        return
    STATE.db.set_status(y["id"], new)
    STATE.db.log(y["id"], "Status", "Status changed", "", old, new, STATE.cid)
    v = STATE.backup(f"Status: {new}", "Status") if y["id"] == STATE.yid else None
    ui.notify(f"Status: {new}" + (f" ({v['label']} saved)" if v else ""))
    ui.navigate.reload()


def unlock_dialog(y):
    with ui.dialog() as d, ui.card().classes("w-[480px]"):
        ui.label(f"Unlock {fy_label(y['fy_end'])}?").classes("text-lg font-semibold")
        ui.label("Changes after issue become revisions (v1.1, v1.2 ...). Marking Final again issues the next whole version.").classes("hint")
        reason = ui.textarea("Reason (recorded in the audit trail)").props("outlined autogrow").classes("w-full")

        def go():
            if not (reason.value or "").strip():
                ui.notify("Enter the reason", type="warning")
                return
            STATE.db.set_lock(y["id"], False, reason.value.strip())
            STATE.db.set_status(y["id"], STATE.settings.get("statuses", ["Draft", "In review"])[1])
            STATE.db.log(y["id"], "Status", "Unlocked", reason.value.strip(), "Final", "In review", STATE.cid)
            d.close()
            ui.navigate.reload()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Unlock", icon="lock_open", on_click=go).props("unelevated color=warning")
    d.open()


# ------------------------------------------------------------------ versions
def versions_tab():
    vs = STATE.db.versions(STATE.yid)
    with card():
        with ui.row().classes("w-full no-wrap gap-2 items-center"):
            lab = ui.input(placeholder="Label, e.g. Before audit adjustments").props("outlined dense").classes("flex-1")

            def save():
                if not (lab.value or "").strip():
                    ui.notify("Type a label", type="warning")
                    return
                v = STATE.backup(lab.value.strip())
                ui.notify(f"{v['label']} saved", type="positive")
                ui.navigate.to("/years?tab=versions")
            ui.button("Save version", icon="save", on_click=save).props("unelevated color=primary no-caps")
            filt = ui.toggle({"all": "All", "draft": "Drafts", "issued": "Issued", "export": "Exports"}, value="all").props("no-caps dense")
        if not vs:
            empty("history", "No versions yet", "A version is saved automatically before every import, restore and export.")
            return
        df = pd.DataFrame([{"Version": v["number"], "Date & time": _when(v["created"]), "Label": v["label"], "Event": v["event"],
                            "Status": v["status"], "User": v["user"], "Files": v["files"], "_id": v["id"], "_major": v["major"]} for v in vs])
        cols = [text_col("Version", width=95, pinned="left"), text_col("Date & time", width=150), text_col("Label", flex=1),
                text_col("Event", width=120), text_col("Status", width=110), text_col("User", width=120), num_col("Files", width=80, d=0)]
        g = grid(df, cols, height=420, selection="single")

        def apply_filter():
            f = filt.value
            d2 = df if f == "all" else df[(df["_major"] == 0) if f == "draft" else ((df["Event"] == "Final") if f == "issued" else df["Event"].eq("Export"))]
            refresh_grid(g, d2)
        filt.on_value_change(lambda: apply_filter())

        async def chosen():
            rows = await g.get_selected_rows()
            if not rows:
                ui.notify("Tick a version first", type="warning")
                return None
            return rows[0]

        async def restore():
            r = await chosen()
            if not r:
                return

            def go():
                before = STATE.backup(f"Before restoring {r['Version']}", "Before restore")
                STATE.db.restore_version(r["_id"], STATE.cfg)
                STATE.open(STATE.cid, STATE.yid)
                after = STATE.backup(f"Restored from {r['Version']}", "Restore")
                STATE.db.log(STATE.yid, "Versions", "Restore", f"{r['Version']} restored as {after['label']} (previous state kept as {before['label']})",
                             company_id=STATE.cid)
                refresh()
                ui.notify(f"Restored - now {after['label']}", type="positive")
                ui.navigate.to("/home")
            confirm(f"Restore {r['Version']}?", "The current state is saved first. The restored copy gets the next version number - history only moves "
                    "forward, nothing is overwritten.", go, "Restore")

        async def compare():
            r = await chosen()
            if r:
                ui.navigate.to(f"/years?tab=compare&a={r['_id']}")

        async def files():
            r = await chosen()
            if r:
                files_dialog(r["_id"], r["Version"])
        with ui.row().classes("gap-2"):
            ui.button("Restore", icon="settings_backup_restore", on_click=restore).props("flat no-caps")
            ui.button("Compare with current", icon="difference", on_click=compare).props("flat no-caps")
            ui.button("Files of this version", icon="folder_zip", on_click=files).props("flat no-caps")


def files_dialog(vid, number):
    fs = STATE.db.files(vid=vid)
    with ui.dialog() as d, ui.card().classes("w-[760px]"):
        ui.label(f"Files exported with {number}").classes("text-lg font-semibold")
        if not fs:
            ui.label("No files were exported with this version.").classes("hint")
        for f in fs:
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.icon("description", color="primary")
                with ui.column().classes("flex-1 gap-0"):
                    ui.label(f["name"]).classes("text-sm font-medium")
                    ui.label(f"{f['size'] / 1024:,.0f} KB · {_when(f['created'])} · fingerprint {f['sha256'][:16]}…").classes("hint")
                if f["kept"]:
                    ui.button("Save again", icon="download", on_click=lambda f=f: save_file(*reversed(STATE.db.file_bytes(f["id"])))).props(
                        "flat dense no-caps")
                else:
                    ui.label("not kept (draft)").classes("hint").tooltip("Drafts are not kept unless switched on in Settings")
        ui.button("Close", on_click=d.close).props("flat").classes("self-end")
    d.open()


# ------------------------------------------------------------------ compare
def compare_tab():
    from nicegui import context
    q = context.client.request.query_params if context.client.request else {}
    vs = STATE.db.versions(STATE.yid)
    opts = {"current": "Current (unsaved state)"} | {str(v["id"]): f"{v['number']} · {_when(v['created'])} · {v['label']}" for v in vs}
    with card():
        with ui.row().classes("w-full gap-3 items-center no-wrap"):
            a = ui.select(opts, value=q.get("a") if q.get("a") in opts else (str(vs[0]["id"]) if vs else "current"), label="From (before)").props(
                "outlined dense").classes("flex-1")
            ui.icon("arrow_forward")
            b = ui.select(opts, value="current", label="To (after)").props("outlined dense").classes("flex-1")
            go = ui.button("Compare", icon="difference").props("unelevated color=primary no-caps")
        out = ui.column().classes("w-full gap-3")

    def pack_of(k):
        return STATE.pack if k == "current" else STATE.db.version_pack(int(k), STATE.cfg)

    async def run_cmp():
        out.clear()
        with out:
            ui.spinner()
        pa, pb = pack_of(a.value), pack_of(b.value)
        Ra, Rb = await run.io_bound(build, pa, STATE.cfg), await run.io_bound(build, pb, STATE.cfg)
        figs, ins = compare_figures(Ra, Rb), compare_packs(pa, pb)
        out.clear()
        with out:
            with ui.row().classes("gap-3"):
                kpi("Figures changed", len(figs), "warn" if len(figs) else "ok")
                kpi("Input changes", len(ins), "warn" if len(ins) else "ok")
                ui.button("Save as Excel", icon="download", on_click=lambda: save_file(_cmp_xlsx(figs, ins, opts[a.value], opts[b.value]),
                                                                                         STATE.out_name("compare", "xlsx"))).props("flat no-caps")

                async def redline():
                    da, db_ = await run.io_bound(build_document, Ra, pa, STATE.cfg), await run.io_bound(build_document, Rb, pb, STATE.cfg)
                    data, n = redline_docx(da, db_, STATE.company().get("Company Name", ""), opts[a.value], opts[b.value])
                    await save_file(data, STATE.out_name("changes", "docx"))
                ui.button("Changes document (Word)", icon="difference", on_click=redline).props("flat no-caps").tooltip(
                    "Every wording and figure change in the financial statements - removed text struck through, new text underlined")
            if not len(figs) and not len(ins):
                empty("check_circle", "No differences", "The two versions are the same.")
                return
            ui.label(f"Figures on the statements and notes ({STATE.R.unit if STATE.R else ''})").classes("card-title")
            grid(figs, [text_col("Where", width=220), text_col("Item", flex=1), text_col("Year", width=120), num_col("Before"), num_col("After"),
                        num_col("Change", cellClassRules={":ag-cell-warn": "x => Math.abs(x.value) > 0"})], height=min(90 + 33 * len(figs), 380))
            ui.label("Inputs (trial balance, mapping, adjustments, notes, texts ...)").classes("card-title")
            grid(ins, [text_col("Area", width=150), text_col("Item", width=200), text_col("Field", width=150), text_col("Before", flex=1),
                       text_col("After", flex=1), text_col("Kind", width=100)], height=min(90 + 33 * len(ins), 420))
    go.on_click(run_cmp)
    if q.get("a"):
        ui.timer(0.1, run_cmp, once=True)


def _cmp_xlsx(figs, ins, a, b):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame({"Item": ["From", "To", "Compared on", "By"], "Value": [a, b, datetime.now().strftime("%d-%m-%Y %H:%M"), STATE.user]}).to_excel(
            w, "Summary", index=False)
        figs.to_excel(w, "Figures", index=False)
        ins.to_excel(w, "Inputs", index=False)
    return buf.getvalue()


# ------------------------------------------------------------------ backups
def backups_tab():
    ab = STATE.settings.get("auto_backup", {})
    with ui.row().classes("w-full gap-4 items-start"):
        with card("Back up everything", "all companies, years, versions, files and the audit trail", "flex-1"):
            pw1 = ui.input("Password (optional)", password=True, password_toggle_button=True).props("outlined dense").classes("w-full")
            pw2 = ui.input("Repeat password", password=True).props("outlined dense").classes("w-full")

            async def make():
                if (pw1.value or "") != (pw2.value or ""):
                    ui.notify("The two passwords differ", type="warning")
                    return
                data = await run.io_bound(STATE.db.backup_bytes, pw1.value or "")
                name = f"IndAS FS Studio backup {datetime.now():%Y-%m-%d %H%M}.fsbackup"
                STATE.db.log(STATE.yid, "Backup", "Full backup", f"{name}{' (password)' if pw1.value else ''}", company_id=STATE.cid)
                await save_file(data, name)
            ui.button("Create backup file", icon="backup", on_click=make).props("unelevated color=primary no-caps")
            ui.label("Keep it on a USB drive or another folder. A forgotten password cannot be recovered.").classes("hint")
        with card("Automatic backups", None, "flex-1"):
            on = ui.switch("Back up automatically", value=bool(ab.get("enabled", True)))
            with ui.row().classes("gap-2"):
                hrs = ui.number("Every (hours)", value=ab.get("every_hours", 24), min=1, max=720, step=1).props("outlined dense").classes("w-36")
                keep = ui.number("Keep last", value=ab.get("keep", 10), min=1, max=100, step=1).props("outlined dense").classes("w-36")
            folder = ui.input("Folder", value=str(STATE.backup_dir())).props("outlined dense").classes("w-full")

            def save_ab():
                STATE.set_setting("auto_backup", {"enabled": on.value, "every_hours": int(hrs.value or 24), "keep": int(keep.value or 10),
                                                  "folder": folder.value.strip()})
                ui.notify("Saved", type="positive")
            with ui.row().classes("gap-2"):
                ui.button("Save", on_click=save_ab).props("flat no-caps")
                ui.button("Back up now", icon="bolt", on_click=lambda: (STATE.auto_backup(force=True), ui.navigate.to("/years?tab=backups"))).props(
                    "flat no-caps")
            files = sorted(STATE.backup_dir().glob("*.fsbackup"), reverse=True)[:12]
            for f in files:
                with ui.row().classes("w-full todo-row no-wrap items-center"):
                    ui.icon("inventory_2", color="primary")
                    ui.label(f.stem).classes("flex-1 text-sm")
                    ui.label(f"{f.stat().st_size / 1024:,.0f} KB").classes("hint")
                    ui.button("Restore", on_click=lambda f=f: restore_flow(f.read_bytes(), f.name)).props("flat dense no-caps")
    with ui.row().classes("w-full gap-4 items-start"):
        with card("Restore from a backup file", None, "flex-1"):
            pw = ui.input("Password (if it has one)", password=True, password_toggle_button=True).props("outlined dense").classes("w-full")
            upload("Backup file (.fsbackup)", lambda name, data: restore_flow(data, name, pw.value or ""), ".fsbackup")
        with card("Check a file", "was this file issued from this app, and which version?", "flex-1"):
            res = ui.column().classes("w-full")

            def check(name, data):
                res.clear()
                hit = STATE.db.find_fingerprint(hashlib.sha256(data).hexdigest())
                with res:
                    if hit:
                        ui.html(f'<span class="pill ok">✔ Match</span> {hit["company"]} · FY ending {hit["fy_end"]} · '
                                f'v{hit["major"]}.{hit["minor"]} · exported {_when(hit["created"])} as "{hit["name"]}"', sanitize=True)
                    else:
                        ui.html('<span class="pill err">No match</span> This exact file was not exported from this app on this PC '
                                '(or it has been changed since).', sanitize=True)
            upload("Any exported file (Excel, Word, PDF)", check, ".xlsx,.docx,.pdf")


def restore_flow(data, name, password=""):
    try:
        manifest, _ = STATE.db.read_backup(data, password)
    except ValueError as e:
        ui.notify(str(e), type="warning", multi_line=True)
        return

    def go():
        try:
            STATE.db.restore_backup(data, password, STATE.backup_dir())
        except ValueError as e:
            ui.notify(str(e), type="negative", multi_line=True)
            return
        STATE.__init__()
        STATE.db.log(None, "Backup", "Restore", f"Whole database restored from {name}")
        ui.notify("Backup restored", type="positive")
        ui.navigate.to("/")
    confirm(f"Restore '{name}'?", f"Created {_when(manifest.get('created'))} by {manifest.get('user', '')} with {manifest.get('companies', '?')} "
            "compan(ies). Everything on this PC is replaced by the backup; the current data is backed up first.", go, "Restore", danger=True)


# ------------------------------------------------------------------ audit trail
def audit_tab():
    au = STATE.db.audit(STATE.yid)
    n, bad = STATE.db.verify_audit()
    with card():
        with ui.row().classes("w-full items-center gap-3"):
            q = ui.input(placeholder="Search the audit trail").props("outlined dense clearable").classes("w-80")
            if bad:
                ui.html(f'<span class="pill err">✖ Entry {bad} does not match its seal - the trail was changed outside the app</span>', sanitize=False)
            else:
                ui.html(f'<span class="pill ok">✔ {n} entries sealed and intact</span>', sanitize=False).tooltip(
                    "Each entry is sealed with the one before it; any change outside the app breaks the seal")
            ui.space()
            ui.button("Save as Excel", icon="download", on_click=lambda: save_file(_xlsx(au, "Audit trail"), STATE.out_name("audit", "xlsx"))).props(
                "flat no-caps")
        g = grid(au.assign(**{"Date & time": au["Date & time"].map(_when)}),
                 [text_col("Date & time", width=140), text_col("User", width=110), text_col("Area", width=130), text_col("Action", width=140),
                  text_col("Details", flex=2, tooltipField="Details"), text_col("Before", flex=1, tooltipField="Before"),
                  text_col("After", flex=1, tooltipField="After")], height=560)
        q.on_value_change(lambda e: g.run_grid_method("setGridOption", "quickFilterText", e.value or ""))
        ui.label("Click an entry to see everything that changed.").classes("hint")

        def detail(e):
            r = e.args.get("data") if isinstance(e.args, dict) else None
            if not r:
                return
            with ui.dialog() as d, ui.card().classes("w-[1000px] max-w-[96vw]"):
                ui.label(f"{r['Action']} · {r['Area']}").classes("text-lg font-semibold")
                ui.label(f"{r['Date & time']} · {r['User']} · {r['Details']}").classes("hint")
                with ui.row().classes("w-full gap-3 no-wrap items-start"):
                    for k in ("Before", "After"):
                        with ui.column().classes("flex-1 min-w-0"):
                            ui.label(k).classes("font-semibold")
                            ui.label(r.get(k) or "-").classes("text-sm whitespace-pre-wrap bg-slate-50 rounded p-2 w-full max-h-[55vh] overflow-auto")
                ui.button("Close", on_click=d.close).props("flat").classes("self-end")
            d.open()
        g.on("cellClicked", detail)


def _xlsx(df, sheet):
    buf = io.BytesIO()
    df.to_excel(buf, sheet_name=sheet[:31], index=False)
    return buf.getvalue()


# ------------------------------------------------------------------ recycle bin
def bin_tab():
    comp, yrs = STATE.db.recycle_bin()
    days = STATE.settings.get("recycle_bin_days", 30)
    with card(None):
        ui.label(f"Deleted companies and years stay here for {days} days, then are removed for good.").classes("hint")
        if not comp and not yrs:
            empty("delete_sweep", "Recycle bin is empty", "")
        for c in comp:
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.icon("apartment", color="grey")
                ui.label(c["name"]).classes("flex-1")
                ui.label(f"deleted {_when(c['deleted'])}").classes("hint")
                ui.button("Restore", on_click=lambda c=c: (STATE.db.restore_company(c["id"]), STATE.db.log(None, "Company", "Restore", c["name"]),
                                                            ui.navigate.to("/years?tab=bin"))).props("flat dense no-caps")
                ui.button("Delete for good", on_click=lambda c=c: confirm("Delete for good?", f"'{c['name']}' cannot be recovered afterwards.",
                                                                           lambda: (STATE.db.purge_company(c["id"]), STATE.db.log(None, "Company", "Purge", c["name"]),
                                                                                    ui.navigate.to("/years?tab=bin")), "Delete", danger=True)).props(
                    "flat dense no-caps color=negative")
        for y in yrs:
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.icon("event", color="grey")
                ui.label(f"{y['name']} · {fy_label(y['fy_end'])}").classes("flex-1")
                ui.label(f"deleted {_when(y['deleted'])}").classes("hint")
                ui.button("Restore", on_click=lambda y=y: (STATE.db.restore_year(y["id"]), STATE.db.log(y["id"], "Year", "Restore", y["name"]),
                                                            ui.navigate.to("/years?tab=bin"))).props("flat dense no-caps")
                ui.button("Delete for good", on_click=lambda y=y: confirm("Delete for good?", "This year cannot be recovered afterwards.",
                                                                           lambda: (STATE.db.purge_year(y["id"]), ui.navigate.to("/years?tab=bin")),
                                                                           "Delete", danger=True)).props("flat dense no-caps color=negative")
