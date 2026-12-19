"""Start screen (create / open / demo / restore) and the Home dashboard with the to-do list."""
from datetime import date
from pathlib import Path

import pandas as pd
from nicegui import ui

from engine.adjust import opposite_balances, presentation_review
from engine.loader import load_pack, normalise_sheet
from engine.review import variance_rows
from engine.situations import todo as situation_todo
from engine.utils import fmt, long_date, to_date

from .. import theme
from ..components import card, confirm, empty, kpi, upload
from ..shell import FLOW, LABEL, frame, friendly_error, refresh
from ..state import HELP_DIR, ROOT, STATE, fy_label


def demo_kits():
    pre = STATE.base_cfg["settings"].get("demo_folder_prefix", "")
    return sorted((ROOT / "sample_data").glob(f"{pre}*/Complete Input Pack*.xlsx"))


def create_dialog(situation=None):
    S = STATE.base_cfg["settings"]
    schema = STATE.base_cfg["schema"]
    today = date.today()
    default_fy = date(today.year if today.month <= 3 else today.year + 1, 3, 31)
    with ui.dialog() as d, ui.card().classes("w-[780px] max-w-[95vw] gap-3"):
        ui.label("Create a company").classes("text-lg font-semibold")
        ui.label("You can change all of this later in Company & people.").classes("hint")
        sits = STATE.base_cfg["situations"]
        sit = {"v": situation or sits.get("default", sits["situations"][0]["id"])}
        ui.label("Which situation are you in?").classes("font-semibold")
        with ui.row().classes("w-full gap-2 no-wrap"):
            cards = {}
            for x in sits["situations"]:
                with ui.card().classes("sit-card flex-1 p-3 cursor-pointer gap-1").on("click", lambda x=x: pick(x["id"])) as c_:
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        ui.icon(x.get("icon", "business"), size="20px", color="primary")
                        ui.label(x["label"]).classes("text-sm font-semibold leading-tight")
                    ui.label(x.get("short", "")).classes("hint text-xs")
                cards[x["id"]] = c_
        new_box, next_box = ui.column().classes("w-full gap-3"), ui.column().classes("w-full gap-3")
        with next_box:
            comps_all = {c["id"]: c["name"] for c in STATE.companies()}
            ui.label("Open the company and create the next year from its latest year. Last year's final figures become the comparatives; "
                     "notes, texts, mapping and schedules carry forward.").classes("hint")
            nco = ui.select(comps_all, value=next(iter(comps_all), None), label="Company").props("outlined").classes("w-full")

            def roll_go():
                if not nco.value:
                    ui.notify("No company yet - choose one of the other situations", type="warning")
                    return
                ys = STATE.db.years(nco.value)
                STATE.open(nco.value, ys[0]["id"] if ys else None)
                nxt = STATE.R.fy_end.replace(year=STATE.R.fy_end.year + 1) if STATE.R and STATE.R.fy_end else None
                if nxt and any(y["fy_end"] == nxt.isoformat() for y in ys):
                    d.close()
                    ui.notify(f"{fy_label(nxt)} already exists - opened the company", type="info")
                    ui.navigate.to("/years")
                    return
                STATE.roll_forward()
                d.close()
                ui.notify("Next year created - import its trial balance", type="positive")
                ui.navigate.to("/import")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Create next year", icon="event_repeat", on_click=roll_go).props("unelevated color=primary no-caps")

        def pick(v):
            sit["v"] = v
            x = next(s_ for s_ in sits["situations"] if s_["id"] == v)
            for k, c_ in cards.items():
                c_.classes(add="sit-on" if k == v else "", remove="" if k == v else "sit-on")
            new_box.set_visibility(not x.get("roll_forward"))
            next_box.set_visibility(bool(x.get("roll_forward")))
        with new_box:
            name = ui.input("Company name *").props("outlined autofocus").classes("w-full")
            with ui.row().classes("w-full gap-3 no-wrap"):
                fy = ui.input("Financial year end *", value=default_fy.isoformat()).props("outlined type=date").classes("flex-1")
                unit = ui.select(list(S["units"]), value="Lakhs" if "Lakhs" in S["units"] else list(S["units"])[0], label="Reporting unit").props("outlined").classes("flex-1")
            ctype = ui.select(schema["company_options"]["Company Type"], value=schema["company_options"]["Company Type"][0],
                              label="Company type").props("outlined").classes("w-full")
            comps = {c["id"]: c["name"] for c in STATE.companies()}
            maps = {f"c:{k}": f"Company: {v}" for k, v in comps.items()} | {f"t:{t}": f"Template: {t}" for t in STATE.db.templates("mapping")}
            msrc = ui.select({"": "Start fresh (auto-mapping suggests)"} | maps, value="", label="Start the mapping from").props("outlined").classes("w-full")
            lays = {"": "Standard (Big 4 illustrative)"} | {t: t for t in STATE.db.templates("layout")}
            lay = ui.select(lays, value="", label="Notes, texts and checklist layout").props("outlined").classes("w-full")

            def go():
                if not (name.value or "").strip():
                    ui.notify("Enter the company name", type="warning")
                    return
                if not to_date(fy.value):
                    ui.notify("Enter the financial year end", type="warning")
                    return
                src = msrc.value or ""
                cid, yid = STATE.create_company(name.value.strip(), fy.value, unit.value, ctype.value, sit["v"],
                                                copy_mapping_from=int(src[2:]) if src.startswith("c:") else None)
                if src.startswith("t:"):
                    t = STATE.db.get_template("mapping", src[2:])
                    STATE.db.save_mapping_master(cid, STATE.mapper.to_mapping(pd.DataFrame(t["data"], columns=t["columns"])))
                if lay.value:
                    for k, v in STATE.db.get_template("layout", lay.value).items():
                        STATE.save(k, pd.DataFrame(v["data"], columns=v["columns"]), "Template", f"Layout '{lay.value}' applied")
                d.close()
                ui.notify(f"{STATE.company().get('Company Name')} created", type="positive")
                ui.navigate.to("/home")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Create company", icon="add", on_click=go).props("unelevated color=primary")
        pick(sit["v"])
    d.open()


def demo_dialog():
    with ui.dialog() as d, ui.card().classes("w-[620px]"):
        ui.label("Open a demo company").classes("text-lg font-semibold")
        ui.label("Fictitious companies with every type of note - to learn the app. The raw files to build them from scratch are in sample_data.").classes("hint")
        for f in demo_kits():
            kit = f.parent.name
            with ui.row().classes("w-full items-center card no-wrap"):
                ui.icon("factory" if "comprehensive" in kit else "store", color="primary").classes("text-2xl")
                with ui.column().classes("gap-0 flex-1"):
                    ui.label(kit.split(" - ", 1)[-1]).classes("font-semibold")
                    ui.label("Comprehensive: listed, SAP TB, all major notes" if "comprehensive" in kit else "Simple: private company, Tally-style TB").classes("hint")
                ui.button("Open", on_click=lambda f=f: (STATE.load_demo(f), d.close(), ui.navigate.to("/home"))).props("unelevated color=primary")
        ui.button("Close", on_click=d.close).props("flat").classes("self-end")
    d.open()


def restore_dialog():
    with ui.dialog() as d, ui.card().classes("w-[560px]"):
        ui.label("Restore from a backup").classes("text-lg font-semibold")
        ui.label("A full backup (.fsbackup) replaces everything on this PC (current data is backed up first). "
                 "An Input Pack (.xlsx) is added as a new company - nothing is overwritten.").classes("hint")
        pw = ui.input("Backup password (if it has one)", password=True, password_toggle_button=True).props("outlined dense").classes("w-full")

        def got(name, data):
            if name.lower().endswith(".fsbackup"):
                from .versions import restore_flow
                d.close()
                restore_flow(data, name, pw.value or "")
                return
            pack, msgs = load_pack(data, STATE.base_cfg)
            STATE.create_from_pack({k: normalise_sheet(v, k, STATE.base_cfg) for k, v in pack.items()})
            d.close()
            ui.notify("Restored as a new company", type="positive")
            ui.navigate.to("/home")
        upload("Backup (.fsbackup) or Input Pack (.xlsx)", got, ".fsbackup,.xlsx")
    d.open()


def recovery_screen():
    """The data file failed its health check at start-up: offer the safe ways back."""
    from datetime import datetime
    from .versions import restore_flow
    files = sorted(STATE.backup_dir().glob("*.fsbackup"), reverse=True)
    with card("The data file needs attention", STATE.db.problem):
        ui.label("Nothing has been changed. Choose how to continue:").classes("hint")
        if files:
            ui.label("Restore an automatic backup").classes("font-semibold mt-2")
            for f in files[:8]:
                with ui.row().classes("w-full todo-row no-wrap items-center"):
                    ui.icon("inventory_2", color="primary")
                    ui.label(f.stem).classes("flex-1")
                    ui.button("Restore", on_click=lambda f=f: restore_flow(f.read_bytes(), f.name)).props("unelevated dense no-caps color=primary")
        ui.label("Or restore a backup file you saved").classes("font-semibold mt-2")
        upload("Backup file (.fsbackup)", lambda n, b: restore_flow(b, n), ".fsbackup")

        def fresh():
            p = STATE.db.path
            p.rename(p.with_name(f"{p.stem} damaged {datetime.now():%Y-%m-%d %H%M%S}{p.suffix}"))
            STATE.__init__()
            ui.navigate.to("/")
        ui.button("Start with an empty data file (the damaged one is kept aside)", icon="restart_alt", on_click=lambda: confirm(
            "Start fresh?", "The damaged file is renamed and kept in the data folder; a new empty one is created.", fresh, "Start fresh")).props(
            "flat no-caps color=negative").classes("mt-2")


@ui.page("/")
def start_page():
    theme.apply()
    ui.on_exception(friendly_error)
    ui.page_title("IndAS FS Studio")
    if STATE.db.problem:
        with ui.column().classes("page w-full"):
            recovery_screen()
        return
    with ui.column().classes("page w-full"):
        with ui.element("div").classes("launch-hero w-full"):
            with ui.row().classes("items-center w-full"):
                with ui.column().classes("gap-1"):
                    ui.label("IndAS FS Studio").classes("text-3xl font-bold")
                    ui.label(STATE.base_cfg["settings"].get("app_tagline", "")).classes("text-base opacity-90")
                    ui.html('<span class="pill ok">● Offline - your data stays on this PC</span>', sanitize=False).classes("mt-2")
                ui.space()
                ui.button("Help", icon="help_outline", on_click=lambda: ui.navigate.to("/help")).props("outline color=white no-caps")
        with ui.row().classes("w-full gap-4 no-wrap"):
            for icon, t, dsc, fn in (("add_business", "Create company", "Start a new company and financial year", create_dialog),
                                     ("folder_open", "Open company", "Continue where you left off",
                                      lambda: ui.run_javascript("document.getElementById('companies').scrollIntoView({behavior:'smooth'})")),
                                     ("school", "Open a demo", "Learn with a complete example", demo_dialog),
                                     ("settings_backup_restore", "Restore backup", "Full backup or a saved Input Pack", restore_dialog)):
                with ui.column().classes("action-tile flex-1 gap-0").on("click", fn):
                    ui.icon(icon)
                    ui.label(t).classes("t")
                    ui.label(dsc).classes("d")
        comps = STATE.companies()
        binned = len(STATE.db.recycle_bin()[0])
        with card("Your companies", f"{len(comps)} on this PC").props("id=companies"):
            if binned:
                ui.button(f"Recycle bin ({binned})", icon="delete_sweep", on_click=lambda: ui.navigate.to("/years?tab=bin")).props(
                    "flat dense no-caps color=grey-8").classes("self-end -mt-8")
            if not comps:
                empty("apartment", "No companies yet", "Create your first company, or open a demo to look around.", create_dialog, "Create company")
            q = ui.input(placeholder="Search companies").props("outlined dense clearable").classes("w-72") if len(comps) > 6 else None
            box = ui.column().classes("w-full gap-0")

            def show():
                box.clear()
                t = (q.value or "").lower() if q else ""
                with box:
                    for c in [c for c in comps if t in c["name"].lower()]:
                        yrs = STATE.years(c["id"])
                        with ui.row().classes("w-full items-center todo-row no-wrap"):
                            ui.icon("apartment", color="primary")
                            with ui.column().classes("gap-0 flex-1"):
                                ui.label(c["name"]).classes("font-semibold")
                                ui.label(" · ".join(f"{fy_label(y['fy_end'])} ({y['status']})" for y in yrs) or "no years").classes("hint")
                            ui.label(f"Updated {str(c.get('updated') or '')[:16]}").classes("hint")
                            if yrs:
                                ui.button("Open", on_click=lambda c=c, y=yrs[0]: (STATE.open(c["id"], y["id"]), ui.navigate.to("/home"))
                                          ).props("unelevated color=primary dense no-caps").classes("px-3")
                            with ui.button(icon="more_vert").props("flat round dense"):
                                with ui.menu():
                                    ui.menu_item("Rename", on_click=lambda c=c: rename(c))
                                    ui.menu_item("Delete", on_click=lambda c=c: confirm(
                                        "Move company to the recycle bin?", f"'{c['name']}' and its years can be restored from Versions & backups → "
                                        f"Recycle bin for {STATE.settings.get('recycle_bin_days', 30)} days.",
                                        lambda c=c: (STATE.db.log(None, "Company", "Delete", c["name"], company_id=c["id"]), STATE.db.delete_company(c["id"]),
                                                     STATE.close() if STATE.cid == c["id"] else None, ui.navigate.reload()), "Move to recycle bin", danger=True))
            if q:
                q.on_value_change(show)
            show()


def rename(c):
    with ui.dialog() as d, ui.card().classes("w-[420px]"):
        n = ui.input("Company name", value=c["name"]).props("outlined autofocus").classes("w-full")
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", on_click=lambda: (STATE.db.rename_company(c["id"], n.value.strip()), d.close(), ui.navigate.reload())).props("unelevated color=primary")
    d.open()


def todo_items():
    """What is left to do, with the page that fixes it."""
    R, items = STATE.R, []
    if not R:
        return [("err", "The statements could not be computed - check the trial balance and mapping", "/tb")]
    co, ppl, tb = R.company, STATE.pack["People"], R.tb
    if not len(tb) or tb["CY Closing"].abs().sum() == 0:
        items.append(("err", "Import the trial balance (current year)", "/import"))
    if not R.first_year and len(tb) and tb["PY ERP"].abs().sum() == 0:
        items.append(("warn", "Import the previous year's trial balance (comparatives)", "/import"))
    if abs(R.tb_diff_CY) > 0.5 or abs(R.tb_diff_PY) > 0.5:
        items.append(("err", f"Trial balance does not tally (CY {fmt(R.tb_diff_CY)}, PY {fmt(R.tb_diff_PY)})", "/tb"))
    if R.tb_arith_fail or R.tb_arith_fail_py:
        items.append(("err", f"{len(R.tb_arith_fail) + len(R.tb_arith_fail_py)} GL(s): opening + debits - credits ≠ closing", "/tb"))
    if R.tb_cont_fail:
        items.append(("err", f"{len(R.tb_cont_fail)} GL(s): this year's opening ≠ last year's closing", "/tb"))
    live = tb[(tb["Final CY"].abs() > 0) | (tb["Final PY"].abs() > 0)]
    unm = int((live["Line Code"] == "").sum())
    if unm:
        items.append(("err", f"{unm} GL(s) with balances are not mapped", "/map"))
    opp = opposite_balances(R, STATE.cfg)
    if opp:
        items.append(("warn", f"{len(opp)} balance(s) on the opposite side (e.g. debtors in credit) - reclassify", "/adjustments?tab=opposite"))
    pres = presentation_review(STATE.pack)
    if len(pres):
        items.append(("warn", f"{len(pres)} presentation GL(s) carried from last year - review", "/adjustments?tab=presentation"))
    if R.py_unresolved:
        items.append(("err", f"{R.py_unresolved} difference(s) to last year's statements need a decision", "/pycheck"))
    if not co.get("Company Name") or not (ppl["Signs FS"] == "Yes").any():
        items.append(("warn", "Add the directors / officers who sign the statements", "/company"))
    ck = STATE.checks()
    fw = int(((ck["Area"] == "Note forms") & (~ck["Status"].isin(["OK", "Rounding"]))).sum())
    if fw:
        items.append(("warn", f"{fw} note form(s) do not tie to the books", "/checklist"))
    ns = STATE.pack["Note_Settings"]
    rev = int((ns["Status"] == "Reviewed").sum())
    if rev < len(R.notes):
        items.append(("mute", f"{len(R.notes) - rev} note(s) not yet marked Reviewed", "/studio?sec=notes"))
    items += situation_todo(R, STATE.pack, STATE.prior(), STATE.cfg)
    on = STATE.db.open_notes(STATE.yid)
    if on:
        items.append(("warn", f"{on} review note(s) open", "/review?tab=notes"))
    nv = sum(1 for v in variance_rows(R, STATE.pack, STATE.cfg) if v["Needs comment"] and not v["Comment"])
    if nv:
        items.append(("mute", f"{nv} statement line(s) changed significantly - add a comment", "/review?tab=var"))
    pend = [r for r in R.ratios if r["needs_reason"] and not str(r["explanation"]).strip()]
    if pend:
        items.append(("warn", f"{len(pend)} ratio variance(s) above the threshold need an explanation", "/studio?sec=ratio"))
    err = int((ck["Status"] == "Error").sum())
    if err:
        items.append(("err", f"{err} casting check(s) fail", "/review"))
    return items


def tour():
    import json
    steps = json.loads((HELP_DIR / "tour.json").read_text(encoding="utf-8"))
    with ui.dialog().props("persistent") as d, ui.card().classes("w-[560px] p-0"):
        with ui.carousel(animated=True, arrows=False, navigation=True).props("height=270px control-color=primary").classes("w-full") as car:
            for i, st in enumerate(steps):
                with ui.carousel_slide(name=str(i)).classes("column items-center justify-center text-center gap-2"):
                    ui.icon(st["icon"], color="primary").classes("text-5xl")
                    ui.label(st["title"]).classes("text-xl font-semibold")
                    ui.label(st["text"]).classes("text-slate-600 px-6")

        def nxt():
            i = int(car.value or 0)
            if i + 1 < len(steps):
                car.set_value(str(i + 1))
            else:
                done()

        def done():
            STATE.db.save_template("app", "tour_done", {"done": True})
            d.close()
        with ui.row().classes("w-full justify-between p-3"):
            ui.button("Skip", on_click=done).props("flat no-caps")
            ui.button("Next", on_click=nxt).props("unelevated color=primary no-caps icon-right=arrow_forward")
    d.open()


@ui.page("/home")
def home_page():
    page = frame("home", "Home", "Where things stand and what is left to do")
    if page is None:
        return
    if not STATE.db.get_template("app", "tour_done"):
        tour()
    R = STATE.R
    with page.actions:
        from ..shell import close_company
        ui.button("Close company", icon="logout", on_click=close_company).props("flat no-caps").tooltip("Back to the start screen - the app stays open")
    with page:
        if R:
            v, k = R["values"], STATE.cfg["layout"]["keys"]
            c = STATE.counts()
            with ui.row().classes("w-full gap-3"):
                kpi(f"Revenue ({R.unit})", fmt(v[k["revenue"]]["CY"], R.dec), "info", f"Previous year {fmt(v[k['revenue']]['PY'], R.dec)}")
                kpi(f"Profit after tax ({R.unit})", fmt(v[k["pat"]]["CY"], R.dec), "info", f"Previous year {fmt(v[k['pat']]['PY'], R.dec)}")
                kpi(f"Total assets ({R.unit})", fmt(v[k["total_assets"]]["CY"], R.dec), "info")
                kpi("Checks", f"{c['ok']} ✔  {c['warn']} ⚠  {c['err']} ✖", "err" if c["err"] else ("warn" if c["warn"] else "ok"))
                ns = STATE.pack["Note_Settings"]
                kpi("Notes reviewed", f"{int((ns['Status'] == 'Reviewed').sum())} / {len(R.notes)}", "info")
        with ui.row().classes("w-full gap-4 no-wrap items-start"):
            with card("Progress", "click a step to open it", "w-[330px] flex-none"):
                st = STATE.status()
                for i, key in enumerate(FLOW, 1):
                    s = st.get(key, "todo")
                    with ui.row().classes("w-full items-center todo-row no-wrap cursor-pointer").on("click", lambda key=key: ui.navigate.to(f"/{key}")):
                        ui.icon({"done": "check_circle", "wip": "pending", "todo": "radio_button_unchecked", "na": "remove_circle_outline"}[s],
                                color={"done": "positive", "wip": "warning", "todo": "grey-5", "na": "grey-4"}[s])
                        ui.label(f"{i}. {LABEL[key]}").classes("text-sm")
            with card("To do", "most important first", "flex-1 min-w-0"):
                items = sorted(todo_items(), key=lambda x: {"err": 0, "warn": 1, "mute": 2}[x[0]])
                if not items:
                    empty("task_alt", "All done", "Every check passes. Export the statements.", lambda: ui.navigate.to("/export"), "Go to Export")
                for kind, text, url in items:
                    with ui.row().classes("w-full items-center todo-row no-wrap"):
                        ui.icon({"err": "error", "warn": "warning", "mute": "radio_button_unchecked"}[kind],
                                color={"err": "negative", "warn": "warning", "mute": "grey-6"}[kind])
                        ui.label(text).classes("flex-1 text-sm")
                        ui.button("Open", on_click=lambda url=url: ui.navigate.to(url)).props("flat dense no-caps color=primary")
        with card("Recent activity"):
            au = STATE.db.audit(STATE.yid)
            if len(au):
                for _, r in au.head(8).iterrows():
                    with ui.row().classes("w-full todo-row no-wrap"):
                        ui.label(str(r.iloc[0])[:16]).classes("hint w-36")
                        ui.label(" · ".join(str(x) for x in r.iloc[1:4] if str(x))).classes("text-sm")
            else:
                ui.label("No changes yet").classes("hint")
    refresh()


_ = (Path, long_date)
