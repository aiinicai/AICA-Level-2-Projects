"""Checklist & forms: Yes/No disclosure checklist, note forms (fill tables, ties to the books), schedules."""
import pandas as pd
from nicegui import ui

from engine.forms import SCHEDULES, active_forms

from ..components import card, empty, kpi, save_file, upload
from ..disc_editor import disclosure_editor
from ..editors import sheet_editor
from ..shell import frame, refresh, step_nav
from ..state import STATE

SCHED_INFO = {"CF_Inputs": ("Cash flow inputs", "Investing and financing items, taxes paid, opening cash (previous year) - in rupees"),
              "Equity_Movements": ("Equity movements", "Dividends, share issues, transfers between reserves - by component, in rupees"),
              "PPE_Movement": ("PPE movement", "Gross block and depreciation by class, both years - closing must agree to the TB"),
              "Ageing_Receivables": ("Receivables ageing", "Schedule III ageing buckets by category - total must agree to the note"),
              "Ageing_Payables": ("Payables ageing", "Schedule III ageing - MSME / others, disputed / undisputed"),
              "Shareholding": ("Shareholding", "Shareholders > 5% and promoters' shareholding")}


@ui.page("/checklist")
def checklist_page(tab: str = "checklist", form: str = "", sched: str = ""):
    page = frame("checklist", "Checklist & forms", "Answer the checklist; the right notes switch on. Fill their tables and the schedules.")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    with page:
        act = active_forms(STATE.pack, STATE.cfg)
        ck = STATE.checks()
        tie_fail = int(((ck["Area"] == "Note forms") & (~ck["Status"].isin(["OK", "Rounding"]))).sum())
        with ui.tabs().classes("w-full") as tabs:
            t1 = ui.tab("checklist", "Disclosure checklist", icon="checklist")
            t2 = ui.tab("forms", "Note forms", icon="table_chart")
            t3 = ui.tab("schedules", "Schedules", icon="calendar_view_month")
        with ui.tab_panels(tabs, value=tab if tab in ("checklist", "forms", "schedules") else "checklist").classes("w-full bg-transparent"):
            with ui.tab_panel(t1).classes("p-0"):
                checklist(tie_fail)
            with ui.tab_panel(t2).classes("p-0"):
                forms_tab(act, form)
            with ui.tab_panel(t3).classes("p-0"):
                schedules(sched)
        step_nav("checklist")


def prev_questionnaire():
    """Last year's checklist answers (the year before the open one), if that year is in the app."""
    me = STATE.db.year(STATE.yid)
    older = [y for y in STATE.years() if str(y["fy_end"]) < str(me["fy_end"])]
    if not older:
        return None
    y = max(older, key=lambda y: str(y["fy_end"]))
    return STATE.db.load_pack(y["id"], STATE.cfg).get("Questionnaire")


def checklist(tie_fail=0):
    from engine.checklist import status, summary, working_paper_pdf, working_paper_xlsx
    prevq = prev_questionnaire()
    rows = status(STATE.pack, STATE.cfg, prevq)
    ui_state = {"focus": 0, "filter": "all", "q": ""}

    def save_row(qid, answer=None, reason=None):
        q = STATE.pack["Questionnaire"].copy()
        if "Comment" not in q.columns:
            q["Comment"] = ""
        if not (q["ID"] == qid).any():
            q = pd.concat([q, pd.DataFrame([{"ID": qid, "Answer": "", "Comment": ""}])], ignore_index=True)
        if answer is not None:
            q.loc[q["ID"] == qid, "Answer"] = answer
        if reason is not None:
            q.loc[q["ID"] == qid, "Comment"] = reason
        STATE.save("Questionnaire", q, "Answer" if answer is not None else "Comment",
                   f"{qid} = {answer}" if answer is not None else f"{qid}: {reason}")
        n = STATE.sync_forms() if answer is not None else 0
        refresh()
        if n:
            ui.notify(f"{n} note form(s) switched on - fill them under 'Note forms'", type="positive")
        r = next(r for r in rows if r["id"] == qid)
        if answer is not None:
            r["answer"] = answer
            r["changed"] = bool(r["prev"] and answer != r["prev"])
        if reason is not None:
            r["reason"] = reason
        r["missing"] = r["answer"] == "No" and not r["reason"]
        tiles.refresh()
        body.refresh()

    def export(kind):
        co = dict(zip(STATE.pack["Company"]["Field"], STATE.pack["Company"]["Value"])) if "Field" in STATE.pack["Company"] else {}
        name, period = STATE.db.company_name(STATE.cid), str(co.get("Financial Year End", ""))
        s = summary(rows)
        if s["missing"]:
            ui.notify(f"Draft: {s['missing']} 'No' answer(s) without a reason", type="warning")
        data = (working_paper_xlsx if kind == "xlsx" else working_paper_pdf)(rows, name, period, STATE.user)
        save_file(data, f"Disclosure checklist.{kind}")

    @ui.refreshable
    def tiles():
        s = summary(rows)
        with ui.row().classes("w-full gap-3"):
            kpi("Answered", f"{s['answered']}/{s['total']}", "ok" if s["answered"] == s["total"] else "warn")
            kpi("No without reason", s["missing"], "err" if s["missing"] else "ok", "Every 'No' needs a reason - Mark Final is blocked until it has one")
            kpi("Note forms switched on", s["switched"])
            kpi("Forms not tying", tie_fail, "err" if tie_fail else "ok", "Note forms whose tables do not agree to the books")
    tiles()
    with ui.row().classes("w-full items-center gap-2 sticky top-0 z-10 bg-white py-2"):
        srch = ui.input(placeholder="Search question or reference").props("outlined dense clearable").classes("w-72")
        flt = ui.toggle({"all": "All", "un": "Not answered", "Yes": "Yes", "No": "No", "miss": "Missing reason", "chg": "Changed"},
                        value="all").props("no-caps dense")
        ui.space()
        ui.button(icon="unfold_more", on_click=lambda: [e.open() for e in exps]).props("flat dense").tooltip("Expand all")
        ui.button(icon="unfold_less", on_click=lambda: [e.close() for e in exps]).props("flat dense").tooltip("Collapse all")
        ui.button("Excel", icon="download", on_click=lambda: export("xlsx")).props("flat no-caps").tooltip("Working paper with user and date")
        ui.button("PDF", icon="picture_as_pdf", on_click=lambda: export("pdf")).props("flat no-caps")
        ui.icon("keyboard", color="grey-6").tooltip("Click a row, then: Y = Yes, N = No, ↓ / ↑ = next / previous question")
    exps = []

    def visible():
        f, q = flt.value, (srch.value or "").lower()
        out = []
        for r in rows:
            if q and q not in (r["question"] + " " + r["ref"] + " " + r["id"]).lower():
                continue
            if (f == "un" and r["answer"]) or (f in ("Yes", "No") and r["answer"] != f) or (f == "miss" and not r["missing"]) or (f == "chg" and not r["changed"]):
                continue
            out.append(r)
        return out

    @ui.refreshable
    def body():
        exps.clear()
        vis = visible()
        ui_state["vis"] = [r["id"] for r in vis]
        secs = {}
        for r in vis:
            secs.setdefault(r["section"], []).append(r)
        if not vis:
            empty("checklist", "Nothing to show", "Change the filter or search")
        for sec, rs in secs.items():
            allr = [r for r in rows if r["section"] == sec]
            done = sum(1 for r in allr if r["answer"])
            miss = sum(1 for r in allr if r["missing"])
            cap = f"{done}/{len(allr)}" + (f" · {miss} missing reason" if miss else "")
            with ui.expansion(sec, caption=cap, value=bool(flt.value != "all" or srch.value or done < len(allr))).classes(
                    "w-full card mb-2").props("dense header-class=font-semibold") as e:
                exps.append(e)
                for r in rs:
                    row_ui(r)

    def row_ui(r):
        foc = ui_state["vis"][ui_state["focus"]] == r["id"] if ui_state.get("vis") and ui_state["focus"] < len(ui_state["vis"]) else False
        with ui.row().classes("w-full todo-row no-wrap items-start gap-3" + (" bg-blue-50" if foc else "")).on(
                "click", lambda rid=r["id"]: focus(rid)):
            ui.html(f'<span class="pill mute">{r["id"]}</span>', sanitize=False).tooltip(r["ref"] or "-")
            with ui.column().classes("gap-0 flex-1 min-w-0"):
                ui.label(r["question"]).classes("text-sm")
                with ui.row().classes("gap-1 items-center"):
                    ui.label(r["ref"]).classes("hint text-xs")
                    for f in r["forms"]:
                        ui.chip(f, icon="table_chart").props("dense outline color=primary size=sm clickable").on(
                            "click", lambda: ui.navigate.to("/checklist?tab=forms"))
                    if r["prev"]:
                        ui.label(f"LY: {r['prev']}" + (" · changed" if r["changed"] else "")).classes(
                            "text-xs " + ("text-amber-700 font-semibold" if r["changed"] else "hint"))
                rs = ui.input(placeholder="Reason (required for No)" if r["answer"] == "No" else "Comment", value=r["reason"]).props(
                    "dense borderless" + (" error error-message='Reason required'" if r["missing"] else "")).classes("w-full text-xs")
                rs.on("blur", lambda e, rid=r["id"], rs=rs: (rs.value or "").strip() != next(x for x in rows if x["id"] == rid)["reason"] and
                      save_row(rid, reason=(rs.value or "").strip()))
            ui.toggle(["Yes", "No"], value=r["answer"] or None, on_change=lambda e, rid=r["id"]: e.value and save_row(rid, answer=e.value)).props(
                "no-caps dense toggle-color=primary" + ("" if r["answer"] else " color=red-1 text-color=red-9"))
            if not r["answer"]:
                ui.label("Not answered").classes("text-xs text-red-700 w-20")
            if r.get("help"):
                ui.icon("info", color="grey-5").tooltip(r["help"])

    def focus(rid):
        if rid in ui_state.get("vis", []):
            ui_state["focus"] = ui_state["vis"].index(rid)
            body.refresh()

    def key(e):
        if not e.action.keydown or not ui_state.get("vis"):
            return
        k = str(e.key.name if hasattr(e.key, "name") else e.key)
        n = len(ui_state["vis"])
        if k in ("ArrowDown", "ArrowUp"):
            ui_state["focus"] = max(0, min(n - 1, ui_state["focus"] + (1 if k == "ArrowDown" else -1)))
            body.refresh()
        elif k.lower() in ("y", "n"):
            save_row(ui_state["vis"][ui_state["focus"]], answer="Yes" if k.lower() == "y" else "No")
    ui.keyboard(on_key=key, ignore=["input", "select", "button", "textarea"])
    srch.on_value_change(body.refresh)
    flt.on_value_change(body.refresh)
    body()


def forms_tab(act, sel):
    d = STATE.pack["Disclosures"]
    sub = d[d["Form ID"].isin(act)].sort_values("Order")
    if not len(sub):
        with card():
            empty("table_chart", "No note forms switched on", "Answer the checklist - each Yes switches on its forms.")
        return
    ck = STATE.checks()
    bad = set(ck[(ck["Area"] == "Note forms") & (~ck["Status"].isin(["OK", "Rounding"]))]["Check"])
    forms = {f["id"]: f for f in STATE.cfg["forms"]["forms"]}
    cur = {"ix": int(sel) if str(sel).isdigit() and int(sel) in sub.index else sub.index[0]}

    def status(ix):
        f = forms.get(d.at[ix, "Form ID"], {})
        if any(t["label"] in b for t in f.get("ties", []) for b in bad):
            return "err", "✖"
        t = str(d.at[ix, "Table"])
        filled = any(ch.isdigit() for ch in t) if f.get("columns") else True
        return ("ok", "✔") if filled else ("mute", "○")
    with ui.row().classes("w-full gap-4 no-wrap items-start"):
        with card("Forms", f"{len(sub)} switched on", "w-[340px] flex-none"):
            lst = ui.column().classes("w-full gap-0 max-h-[640px] overflow-auto")

            @ui.refreshable
            def items():
                for ix in sub.index:
                    k, s = status(ix)
                    with ui.element("div").classes(f"outline-item {'sel' if ix == cur['ix'] else ''}").on("click", lambda ix=ix: pick(ix)):
                        ui.html(f'<span class="pill {k}">{s}</span>', sanitize=False)
                        ui.label(d.at[ix, "Title"]).classes("text-sm")
            with lst:
                items()
        with card(None, None, "flex-1 min-w-0") as right:
            ed = ui.column().classes("w-full gap-2")

            def draw():
                ed.clear()
                with ed:
                    disclosure_editor(cur["ix"], on_change=lambda: items.refresh())

            def pick(ix):
                cur["ix"] = ix
                items.refresh()
                draw()
            draw()
    _ = right


def schedules(first=""):
    names = [s for s in SCHEDULES if s in STATE.pack]
    with ui.tabs().props("dense align=left").classes("w-full") as st:
        tabs = {s: ui.tab(s, SCHED_INFO.get(s, (s, ""))[0]) for s in names}
    with ui.tab_panels(st, value=first if first in names else names[0]).classes("w-full bg-transparent"):
        for s in names:
            with ui.tab_panel(tabs[s]).classes("p-0"):
                with card(SCHED_INFO.get(s, (s, ""))[0], SCHED_INFO.get(s, ("", ""))[1]):
                    kinds = [k for k, v in STATE.cfg["support"]["kinds"].items() if v["sheet"] == s]
                    if kinds:
                        ui.button("Import from ERP report", icon="upload_file", on_click=lambda k=kinds[0]: report_import_dialog(k)).props(
                            "flat no-caps").tooltip(STATE.cfg["support"]["kinds"][kinds[0]]["label"])
                    sel = {"Year": ["CY", "PY"]} if "Year" in STATE.pack[s].columns else {}
                    sheet_editor(s, height=440, selects=sel, wide=("Particulars",), label=SCHED_INFO.get(s, (s,))[0])


def _ppe_classifier():
    """FAR class name -> PPE sub-head used in the mapping; False when the name belongs to another note (e.g. CWIP)."""
    from rapidfuzz import fuzz, process
    R, cfg = STATE.R, STATE.cfg
    ppe_line = cfg["layout"]["keys"]["ppe"] if "keys" in cfg["layout"] else "BS_PPE"
    subs = sorted(set(R.tb.loc[R.tb["Line Code"] == ppe_line, "Sub-head"].astype(str)) - {""}) if R is not None else []

    def classify(name):
        k, _ = STATE.mapper.keyword(name, "BS")
        lf = STATE.mapper.by_id.get(k) if k else None
        if lf and lf["line_code"] != ppe_line:
            return False
        if subs:
            hit = process.extractOne(name, subs, scorer=fuzz.token_set_ratio)
            if hit and hit[1] >= 80:
                return hit[0]
        return lf["row"] if lf else None
    return classify


def report_import_dialog(kind):
    from engine.importer import sheet_names
    from engine.support_import import ageing_rows, ppe_rows, read_report, replace_year
    from engine.utils import to_date
    spec = STATE.cfg["support"]["kinds"][kind]
    sheet = spec["sheet"]
    w = {}
    with ui.dialog() as d, ui.card().classes("w-[900px]"):
        ui.label(spec["label"]).classes("text-lg font-semibold")
        with ui.row().classes("w-full gap-3 items-center"):
            sh = ui.select([], label="Sheet").props("outlined dense").classes("w-64")
            yr = ui.toggle({"CY": "Current year", "PY": "Previous year"}, value="CY").props("no-caps dense")
        box = ui.column().classes("w-full")

        def run():
            box.clear()
            if not w.get("data") or not sh.value:
                return
            try:
                raw, cols = read_report(w["data"], w["name"], sh.value, spec)
                if kind == "ppe":
                    df, basis = ppe_rows(raw, cols, spec, yr.value, _ppe_classifier()), set()
                else:
                    co = dict(zip(STATE.pack["Company"]["Field"], STATE.pack["Company"]["Value"])) if "Field" in STATE.pack["Company"] else {}
                    as_at = to_date(co.get("Financial Year End" if yr.value == "CY" else "Previous Year End"))
                    if not as_at:
                        raise ValueError("Enter the financial year end dates on the Company page first")
                    df, basis = ageing_rows(raw, cols, spec, yr.value, as_at)
            except ValueError as e:
                with box:
                    ui.label(str(e)).classes("text-red-700")
                return
            w["df"] = df
            with box:
                ui.label("Columns used: " + " · ".join(f"{k} ← {v}" for k, v in cols.items())).classes("hint")
                if "document date" in basis:
                    ui.label("Some items have no due date - aged from the document date").classes("text-amber-700 text-sm")
                num_cols = [c for c in df.columns if c not in ("Year", "Asset Class", "Category")]
                with ui.element("div").classes("w-full overflow-x-auto"):
                    ui.table(columns=[{"name": c, "label": c, "field": c, "align": "left" if c in ("Year", "Asset Class", "Category") else "right"}
                                      for c in df.columns],
                             rows=[{c: (f"{v:,.0f}" if c in num_cols else v) for c, v in r.items()} for r in df.to_dict("records")]).props(
                        "dense flat").classes("w-full")

        def got(name, data):
            w.update(name=name, data=data)
            names = sheet_names(data, name)
            sh.options = names
            want = "vendor|supplier|payable|creditor" if kind == "ageing_payables" else ("customer|receivable|debtor" if kind == "ageing_receivables" else ".")
            import re
            sh.value = next((n for n in names if re.search(want, n, re.I)), names[0])
            sh.update()
            run()
        upload("Report file (Excel / CSV)", got, ".xlsx,.xlsm,.xls,.csv")
        sh.on_value_change(lambda: (yr.set_value("PY" if any(x in str(sh.value).upper() for x in (" PY", "PREVIOUS", "2024-25", "FY 2024", "2025")) and
                                                 not any(x in str(sh.value).upper() for x in (" CY", "2026", "FY 2025")) else yr.value), run()))
        yr.on_value_change(run)

        def save():
            if w.get("df") is None or not len(w["df"]):
                ui.notify("Nothing to import", type="warning")
                return
            new = replace_year(STATE.pack[sheet], w["df"], yr.value)
            STATE.save(sheet, new, "Import", f"{w['name']} / {sh.value}: {len(w['df'])} row(s) for {yr.value}")
            ui.notify(f"{sheet.replace('_', ' ')} {yr.value} replaced from {w['name']}", type="positive")
            d.close()
            refresh()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Replace this year's rows", icon="check", on_click=save).props("unelevated color=primary no-caps")
    d.open()
