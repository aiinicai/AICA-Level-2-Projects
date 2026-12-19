"""Page frame: header (home, company / year / version, search, undo, saved, checks, export, help), phased menu from
config/navigation.json, help drawer with pictures and video, locked-year banner, friendly error handling, step navigation."""
import json
import logging
import logging.handlers
import traceback
from pathlib import Path

from nicegui import ui

from engine.db import YearLocked

from . import theme
from .state import HELP_DIR, ROOT, STATE, fy_label

_NAVCFG = json.loads((ROOT / "config" / "navigation.json").read_text(encoding="utf-8"))
NAV = [(p["phase"], [(i["key"], i["label"], i["icon"]) for i in p["items"]]) for p in _NAVCFG["workflow"]]
OTHER = [(i["key"], i["label"], i["icon"]) for i in _NAVCFG["other"]]
TIPS = {i["key"]: i.get("tip", "") for p in _NAVCFG["workflow"] for i in p["items"]} | {i["key"]: i.get("tip", "") for i in _NAVCFG["other"]}
FLOW = [k for _, items in NAV for k, _, _ in items]
LABEL = {k: lab for _, items in NAV for k, lab, _ in items} | {k: lab for k, lab, _ in OTHER}

LOG_FILE = ROOT / "data" / "logs" / "errors.log"
_log = logging.getLogger("fsstudio")
if not _log.handlers:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    _h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    _h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    _log.addHandler(_h)
    _log.setLevel(logging.ERROR)


def log_error(e):
    """Details to the error log only (for problems the screen already explains)."""
    _log.error("".join(traceback.format_exception(type(e), e, e.__traceback__)))


def friendly_error(e):
    """Any unexpected problem: a plain message, the details in the error log, nothing half-saved (every save is one transaction)."""
    if isinstance(e, YearLocked):
        ui.notify(str(e), type="warning", multi_line=True, timeout=6000, actions=[{"label": "Unlock", "color": "white",
                                                                                   ":handler": "() => window.location.href='/years'"}])
        return
    _log.error("".join(traceback.format_exception(type(e), e, e.__traceback__)))
    msg = str(e).splitlines()[0][:160] if str(e) else type(e).__name__
    ui.notify(f"Something went wrong: {msg}. Nothing was half-saved. Help & self-test → Error report has the details.",
              type="negative", multi_line=True, timeout=9000)


def help_text(key):
    p = HELP_DIR / f"{key}.md"
    return p.read_text(encoding="utf-8") if p.exists() else "No help written for this page yet."


@ui.refreshable
def status_badges():
    if not STATE.has:
        return
    c = STATE.counts()
    kind = "err" if c["err"] else ("warn" if c["warn"] else "ok")
    txt = f"{c['err']} to fix" if c["err"] else (f"{c['warn']} to review" if c["warn"] else "Casts ✔")
    b = ui.button(on_click=lambda: ui.navigate.to("/review")).props("flat dense no-caps")
    with b:
        ui.html(f'<span class="pill {kind}">● {txt}</span>', sanitize=False)
    b.tooltip(f"Checks: {c['ok']} OK · {c['warn']} warnings · {c['err']} errors - open Review & cast")
    if STATE.last_saved:
        ui.icon("cloud_done", color="positive").classes("text-lg").tooltip(f"Saved {STATE.last_saved:%H:%M} - every change is saved automatically on this PC")
    undo_btn = ui.button(icon="undo", on_click=do_undo).props("flat round dense color=grey-8")
    undo_btn.tooltip(f"Undo: {STATE.undo_stack[-1]['label']}" if STATE.can_undo() else "Nothing to undo")
    undo_btn.set_enabled(STATE.can_undo())


def next_step(current):
    """First workflow step (in menu order) that is not done yet, other than the page you are on."""
    try:
        st = STATE.status()
    except Exception:  # noqa: BLE001
        return None
    for k in FLOW:
        if k != current and st.get(k, "done") in ("todo", "wip"):
            return k
    return None


def do_undo():
    lab = STATE.undo()
    if lab:
        ui.notify(f"Undone: {lab}", type="info")
        ui.navigate.reload()


@ui.refreshable
def nav_dots(key):
    st = STATE.status() if STATE.has else {}
    for phase, items in NAV:
        ui.label(phase).classes("nav-phase")
        for k, lab, icon in items:
            s = st.get(k, "todo") if STATE.has else "todo"
            with ui.element("a").classes(f"nav-item {'active' if k == key else ''}").on("click", lambda k=k: ui.navigate.to(f"/{k}")) as a:
                ui.icon(icon)
                ui.label(lab)
                ui.element("span").classes(f"dot {s}").tooltip({"done": "Done", "wip": "In progress", "todo": "Not started",
                                                                  "na": "Not needed"}.get(s, ""))
            a.tooltip(TIPS.get(k, "")).props("delay=600")


def refresh():
    """Call after any change: updates the checks badge, saved time and menu progress."""
    status_badges.refresh()
    nav_dots.refresh()


def search_dialog():
    idx = [(f"Go to: {LABEL[k]}", f"/{k}") for k in FLOW + [k for k, _, _ in OTHER]]
    R = STATE.R
    if R:
        idx += [(f"Note {n['no']}. {n['title']}", f"/studio?sec=notes&item={n['group']}") for n in R.notes]
        idx += [(f"GL {r['GL Code']} · {r['GL Name']}", f"/tb?gl={r['GL Code']}") for _, r in R.tb.iterrows()]
        idx += [(f"Disclosure: {d['title']}", f"/studio?sec=disc&item={d['ix']}") for d in R.disclosure_notes if d.get("ix") is not None]
    with ui.dialog() as d, ui.card().classes("w-[640px] p-0"):
        q = ui.input(placeholder="Search pages, notes, GL codes, disclosures...").props("autofocus outlined dense clearable").classes("w-full p-3")
        box = ui.column().classes("w-full max-h-[420px] overflow-auto px-2 pb-3 gap-0")

        def show():
            box.clear()
            t = (q.value or "").lower().strip()
            hits = [x for x in idx if t in x[0].lower()][:40] if t else idx[:12]
            with box:
                for lab, url in hits:
                    ui.item(lab, on_click=lambda u=url: (d.close(), ui.navigate.to(u))).classes("rounded-lg")
                if not hits:
                    ui.label("No match").classes("hint p-3")
        q.on_value_change(show)
        q.on("keydown.enter", lambda: (box.default_slot.children and box.default_slot.children[0].run_method("click")))
        show()
    d.open()


def switch_dialog():
    with ui.dialog() as d, ui.card().classes("w-[560px]"):
        ui.label("Switch company / year").classes("text-lg font-semibold")
        comps = STATE.companies()
        opts = {c["id"]: c["name"] for c in comps}
        cs = ui.select(opts, value=STATE.cid, label="Company", with_input=True).props("outlined").classes("w-full")
        ys = ui.select({}, label="Financial year").props("outlined").classes("w-full")

        def fill():
            yrs = STATE.years(cs.value) if cs.value else []
            ys.options = {y["id"]: f"{fy_label(y['fy_end'])} · {y['status']}" for y in yrs}
            ys.value = STATE.yid if any(y["id"] == STATE.yid for y in yrs) else (yrs[0]["id"] if yrs else None)
            ys.update()
        cs.on_value_change(fill)
        fill()
        with ui.row().classes("w-full justify-between mt-2"):
            ui.button("Close company", icon="logout", on_click=lambda: (d.close(), close_company())).props("flat no-caps")
            ui.button("Open", on_click=lambda: (STATE.open(cs.value, ys.value), d.close(), ui.navigate.to("/home"))).props("unelevated color=primary")
    d.open()


def shortcuts_dialog():
    with ui.dialog() as d, ui.card().classes("w-[520px]"):
        ui.label("Shortcuts and top-bar buttons").classes("text-lg font-semibold")
        for k, v in (("Ctrl + K", "Search pages, notes, GL codes, disclosures"), ("☰", "Show / hide the menu"), ("⌂", "Home"),
                     ("⇄ Company · year", "Switch company or year, or close the company"), ("🕘 v0.7 · Draft", "Versions, status, backups"),
                     ("● Casts ✔", "Checks - open Review & cast"), ("☁ (green)", "Everything is saved"), ("↶", "Undo the last change"),
                     ("Next", "The next step that still needs you"), ("?", "Help for this screen, with a video"), ("⋮", "More: close company, appearance, quit")):
            with ui.row().classes("w-full todo-row no-wrap"):
                ui.label(k).classes("w-40 font-semibold text-sm")
                ui.label(v).classes("flex-1 text-sm")
        ui.button("Close", on_click=d.close).props("flat").classes("self-end")
    d.open()


def close_company():
    """Back to the start screen without quitting; the company is not reopened automatically next time."""
    STATE.db.log(STATE.yid, "Company", "Close", STATE.company().get("Company Name", ""), company_id=STATE.cid)
    STATE.close()
    STATE.db.delete_template("app", "last_opened")
    ui.navigate.to("/")


def quit_app():
    from nicegui import app
    from .components import confirm
    confirm("Quit IndAS FS Studio?", "Everything is already saved on this PC.", lambda: (ui.run_javascript("window.close()"), app.shutdown()), "Quit")


def frame(key, title, sub="", need_company=True, nav_open=True):
    """Builds the page chrome and returns the content column. Pages without a company open go back to the start screen."""
    theme.apply()
    ui.on_exception(friendly_error)
    ui.page_title(f"{LABEL.get(key, title)} · IndAS FS Studio")
    if need_company and not STATE.has:
        ui.navigate.to("/")
        return None
    co = STATE.company()
    with ui.header().classes("app-header items-center px-3 gap-2 no-wrap"):
        ui.button(icon="menu", on_click=lambda: left.toggle()).props("flat round dense color=grey-8").tooltip("Show / hide the menu")
        ui.button(icon="home", on_click=lambda: ui.navigate.to("/home" if STATE.has else "/")).props("flat round dense color=grey-8").tooltip("Home")
        ui.html('<div class="brand">IndAS FS Studio</div>', sanitize=False).classes("mr-2 gt-md")
        if STATE.has:
            ui.button(f"{co.get('Company Name', '')} · {fy_label(co.get('Financial Year End'))}", icon="swap_horiz",
                      on_click=switch_dialog).props("flat no-caps color=grey-9").classes("hdr-co").tooltip("Switch company or year, or close the company")
            yr = STATE.db.year(STATE.yid)
            locked = bool(yr.get("locked"))
            tip = "Locked (Final) - open Versions & backups to unlock" if locked else "Latest version and status - open Versions & backups"
            props = f"flat dense no-caps color={'orange-9' if locked else 'grey-8'}"
            ui.button(f"{STATE.current_version()} · {yr.get('status', 'Draft')}", icon="lock" if locked else "history",
                      on_click=lambda: ui.navigate.to("/years")).props(props).classes("gt-sm").tooltip(tip)
            ui.button(icon="lock" if locked else "history", on_click=lambda: ui.navigate.to("/years")).props(props + " round").classes("lt-md").tooltip(
                f"{STATE.current_version()} · {yr.get('status', 'Draft')} - {tip}")
        ui.space()
        ui.button(icon="search", on_click=search_dialog).props("flat round dense color=grey-8").tooltip("Search pages, notes, GLs (Ctrl+K)")
        with ui.row().classes("items-center gap-1 no-wrap"):
            status_badges()
        if STATE.has:
            nxt = next_step(key)
            if nxt:
                ui.button(f"Next: {LABEL[nxt]}", icon="arrow_forward", on_click=lambda: ui.navigate.to(f"/{nxt}")).props(
                    "outline no-caps color=primary dense").classes("px-2 gt-md").tooltip("The next step that still needs you")
                ui.button("Next", icon="arrow_forward", on_click=lambda: ui.navigate.to(f"/{nxt}")).props(
                    "outline no-caps color=primary dense").classes("px-2 lt-lg").tooltip(f"Next step: {LABEL[nxt]}")
            ui.button("Export", icon="ios_share", on_click=lambda: ui.navigate.to("/export")).props("unelevated no-caps color=primary dense").classes("px-3")
        ui.button(icon="help_outline", on_click=lambda: right.toggle()).props("flat round dense color=grey-8").tooltip("Help for this screen")
        with ui.button(icon="more_vert").props("flat round dense color=grey-8").tooltip("More"):
            with ui.menu():
                if STATE.has:
                    ui.menu_item("Close company (back to start)", on_click=close_company)
                ui.menu_item("Appearance (colours, text size)", on_click=lambda: ui.navigate.to("/settings?tab=appearance"))
                ui.menu_item("Help & self-test", on_click=lambda: ui.navigate.to("/help"))
                ui.menu_item("Keyboard shortcuts", on_click=shortcuts_dialog)
                ui.separator()
                ui.menu_item("Quit the app (everything is saved)", on_click=quit_app)
    with ui.left_drawer(value=None if nav_open else False, fixed=True).classes("app-nav p-0").props("width=250 bordered") as left:
        if STATE.has:
            nav_dots(key)
            ui.separator().classes("my-2")
        for k, lab, icon in OTHER:
            if k != "home" or STATE.has:
                with ui.element("a").classes(f"nav-item {'active' if k == key else ''}").on("click", lambda k=k: ui.navigate.to(f"/{k}")):
                    ui.icon(icon)
                    ui.label(lab)
    with ui.right_drawer(value=False, fixed=True).props("width=460 bordered overlay elevated").classes("bg-white p-5") as right:
        with ui.row().classes("w-full items-center"):
            ui.icon("help_outline", color="primary").classes("text-2xl")
            ui.label(f"Help · {LABEL.get(key, title)}").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="close", on_click=lambda: right.toggle()).props("flat round dense")
        vid = HELP_DIR / "media" / f"{key}.mp4"
        if vid.exists():
            ui.button("Watch the video", icon="smart_display", on_click=lambda: video_dialog(key)).props("unelevated no-caps color=primary").classes("mb-2")
        ui.markdown(help_text(key), extras=["tables"]).classes("help-md w-full")
    ui.keyboard(on_key=lambda e: search_dialog() if (e.key == "k" and e.modifiers.ctrl and e.action.keydown) else None)
    page = ui.column().classes("page w-full")
    with page:
        if STATE.has and key not in ("years", "help", "settings", "library", "home") and STATE.locked:
            with ui.row().classes("lock-banner w-full items-center no-wrap"):
                ui.icon("lock")
                ui.label("This year is Final and locked - you can view and export; changes need unlocking.").classes("flex-1")
                ui.button("Unlock", on_click=lambda: ui.navigate.to("/years")).props("flat dense no-caps color=orange-10")
        with ui.row().classes("w-full items-end justify-between"):
            with ui.column().classes("gap-0"):
                ui.label(title).classes("page-title")
                if sub:
                    ui.label(sub).classes("page-sub")
            actions = ui.row().classes("items-center gap-2")
        if STATE.error:
            ui.label("The statements could not be computed: " + STATE.error.splitlines()[0]).classes("text-red-700")
    page.actions = actions
    return page


def video_dialog(key):
    with ui.dialog().props("maximized=false") as d, ui.card().classes("w-[1100px] max-w-[95vw] p-2"):
        with ui.row().classes("w-full items-center"):
            ui.label(f"Video · {LABEL.get(key, key)}").classes("font-semibold")
            ui.space()
            ui.button(icon="close", on_click=d.close).props("flat round dense")
        ui.video(f"/help-media/{key}.mp4", autoplay=True).classes("w-full")
    d.open()


def step_nav(key):
    """Previous / next step buttons at the bottom of each workflow page."""
    if key not in FLOW:
        return
    i = FLOW.index(key)
    with ui.row().classes("w-full justify-between sticky-actions"):
        if i > 0:
            ui.button(f"← {LABEL[FLOW[i - 1]]}", on_click=lambda: ui.navigate.to(f"/{FLOW[i - 1]}")).props("flat no-caps")
        else:
            ui.element("div")
        if i < len(FLOW) - 1:
            ui.button(f"Next: {LABEL[FLOW[i + 1]]} →", on_click=lambda: ui.navigate.to(f"/{FLOW[i + 1]}")).props("unelevated no-caps color=primary")


_ = Path
