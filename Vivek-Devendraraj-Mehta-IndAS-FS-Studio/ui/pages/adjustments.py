"""Adjustments: AJE / RJE / MJE (this year), PYR / PYA (previous year), new-entry dialog with live balance, split GL,
presentation GLs, opposite-balance detector and the TB trail."""
from datetime import date

import pandas as pd
from nicegui import ui

from engine.adjust import fix_opposite, next_no, opposite_balances, presentation_review

from ..components import card, empty, grid, kpi, num_col, text_col
from ..dialogs import presentation_gl_dialog, split_dialog
from ..editors import sheet_editor
from ..shell import frame, refresh, step_nav
from ..state import STATE


def entry_dialog():
    types = STATE.cfg["schema"]["adjustment_types"]
    tb = STATE.R.tb
    gl_opts = {r["GL Code"]: f"{r['GL Code']} · {r['GL Name']}" for _, r in tb.iterrows()}
    with ui.dialog() as d, ui.card().classes("w-[960px] gap-2"):
        ui.label("New adjustment").classes("text-lg font-semibold")
        with ui.row().classes("w-full gap-3 no-wrap"):
            typ = ui.select({k: f"{k} - {v['label']}" for k, v in types.items()}, value="AJE", label="Type").props("outlined dense").classes("w-96")
            dt = ui.input("Date", value=date.today().isoformat()).props("outlined dense type=date").classes("w-44")
            reason = ui.input("Reason / narration").props("outlined dense").classes("flex-1")
        lines = []
        box = ui.column().classes("w-full gap-1")
        bal = ui.label().classes("font-semibold")

        def upd():
            dr = sum(float(x[2].value or 0) for x in lines)
            cr = sum(float(x[3].value or 0) for x in lines)
            ok = abs(dr - cr) < 0.005 and dr > 0
            bal.text = f"Debit {dr:,.2f} · Credit {cr:,.2f} · " + ("✔ balanced" if ok else f"✖ difference {dr - cr:,.2f}")
            bal.classes(replace="font-semibold " + ("text-green-700" if ok else "text-red-700"))

        def add():
            with box:
                with ui.row().classes("w-full no-wrap gap-2 items-center") as r:
                    g = ui.select(gl_opts, with_input=True, label="GL").props("outlined dense options-dense").classes("flex-1")
                    ds = ui.input("Description").props("outlined dense").classes("w-64")
                    dr = ui.number("Debit", value=0, format="%.2f", on_change=upd).props("outlined dense").classes("w-40")
                    cr = ui.number("Credit", value=0, format="%.2f", on_change=upd).props("outlined dense").classes("w-40")
                    x = (g, ds, dr, cr)
                    ui.button(icon="close", on_click=lambda r=r, x=x: (r.delete(), lines.remove(x), upd())).props("flat round dense")
                lines.append(x)
        add()
        add()
        ui.button("Add line", icon="add", on_click=add).props("flat dense no-caps")
        upd()
        ui.label("New GLs? Create a presentation GL first (Split & presentation tab), then use it here.").classes("hint")

        def post():
            ls = [(g.value, ds.value, float(dr.value or 0), float(cr.value or 0)) for g, ds, dr, cr in lines if g.value and (dr.value or cr.value)]
            if len(ls) < 2 or abs(sum(x[2] for x in ls) - sum(x[3] for x in ls)) > 0.005:
                ui.notify("An entry needs at least two lines and must balance", type="warning")
                return
            adj = STATE.pack["Adjustments"]
            no = next_no(adj, typ.value)
            rows = [{"Adj No": no, "Type": typ.value, "Date": dt.value, "GL Code": g, "Description": ds or gl_opts.get(g, ""), "Debit": a, "Credit": b,
                     "Reason": reason.value or ""} for g, ds, a, b in ls]
            STATE.save("Adjustments", pd.concat([adj, pd.DataFrame(rows)], ignore_index=True), "Add", f"{no} ({len(rows)} lines)")
            refresh()
            d.close()
            ui.notify(f"{no} posted", type="positive")
            ui.navigate.reload()
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Post entry", icon="post_add", on_click=post).props("unelevated color=primary")
    d.open()


@ui.page("/adjustments")
def adjustments_page(tab: str = "entries"):
    page = frame("adjustments", "Adjustments", "Audit, reclassification and management entries; previous-year regrouping; presentation tools")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    types = STATE.cfg["schema"]["adjustment_types"]
    with page.actions:
        ui.button("New entry", icon="add", on_click=entry_dialog).props("unelevated color=primary no-caps")
    with page:
        adj = R.adjustments
        summ = adj.groupby(["Adj No", "Type"], sort=False).agg(Debit=("Debit", "sum"), Credit=("Credit", "sum")).reset_index() if len(adj) else pd.DataFrame()
        unbal = int((summ["Debit"] - summ["Credit"]).abs().gt(0.005).sum()) if len(summ) else 0
        opp = opposite_balances(R, STATE.cfg)
        pres = presentation_review(STATE.pack)
        with ui.row().classes("w-full gap-3"):
            kpi("Entries", len(summ))
            for t in types:
                n = int((summ["Type"] == t).sum()) if len(summ) else 0
                if n:
                    kpi(t, n, "info", types[t]["label"])
            kpi("Not balanced", unbal, "err" if unbal else "ok")
            kpi("Opposite balances", len(opp), "warn" if opp else "ok", "Debtors in credit, creditors in debit, bank overdrafts...")
        with ui.tabs().classes("w-full") as tabs:
            t1 = ui.tab("entries", "Entries", icon="list_alt")
            t2 = ui.tab("split", "Split & presentation", icon="call_split")
            t3 = ui.tab("opposite", f"Opposite balances ({len(opp)})", icon="swap_vert")
            t4 = ui.tab("presentation", f"Carried from last year ({len(pres)})", icon="history")
            t5 = ui.tab("trail", "TB trail", icon="timeline")
        with ui.tab_panels(tabs, value=tab if tab in ("entries", "split", "opposite", "presentation", "trail") else "entries").classes("w-full bg-transparent"):
            with ui.tab_panel(t1).classes("p-0"):
                with ui.row().classes("w-full gap-4 items-start no-wrap"):
                    with card("All entry lines", "edit in place - each entry (Adj No) must balance", "flex-1 min-w-0"):
                        sheet_editor("Adjustments", height=460, selects={"Type": list(types)}, wide=("Description", "Reason"),
                                     widths={"Adj No": 100, "Type": 90, "Date": 115, "GL Code": 130, "Debit": 130, "Credit": 130}, label="Adjustments",
                                     defaults={"Type": "AJE", "Date": date.today().isoformat()})
                    with card("Entries", None, "w-[330px] flex-none"):
                        if not len(summ):
                            empty("edit_note", "No entries", "Post audit, reclassification or management entries here.", entry_dialog, "New entry")
                        for _, s in summ.iterrows():
                            ok = abs(s["Debit"] - s["Credit"]) < 0.005
                            with ui.row().classes("w-full todo-row no-wrap"):
                                ui.html(f'<span class="pill {"ok" if ok else "err"}">{s["Type"]}</span>', sanitize=False)
                                ui.label(s["Adj No"]).classes("flex-1 font-semibold")
                                ui.label(f"{s['Debit']:,.2f}").classes("hint")
                                ui.icon("check_circle" if ok else "error", color="positive" if ok else "negative")
            with ui.tab_panel(t2).classes("p-0"):
                with ui.row().classes("w-full gap-4 items-start"):
                    with card("Split a GL across rows", "summarised GLs - e.g. one loan GL with current and non-current parts", "flex-1"):
                        ui.label("Creates presentation GLs and a balanced RJE (this year) and PYR (previous year). The ERP balance itself is untouched, "
                                 "so the TB still agrees to the ERP.").classes("hint")
                        ui.button("Split a GL", icon="call_split", on_click=lambda: split_dialog(after=lambda: ui.navigate.reload())).props("unelevated color=primary no-caps")
                    with card("Presentation GLs", "GLs that exist only in the app", "flex-1"):
                        ui.label("For amounts the ERP does not hold separately. They have no ERP balance - amounts reach them through entries.").classes("hint")
                        ui.button("New presentation GL", icon="add", on_click=lambda: presentation_gl_dialog(lambda: ui.navigate.reload())).props("flat no-caps color=primary")
                        p = R.tb[R.tb["GL Type"] == "Presentation"][["GL Code", "GL Name", "Final CY", "Final PY", "Sub-head"]]
                        if len(p):
                            grid(p, [text_col("GL Code", width=150), text_col("GL Name", flex=2), num_col("Final CY", width=130), num_col("Final PY", width=130),
                                     text_col("Sub-head", "Shown in", flex=1)], height=min(70 + 33 * len(p), 300))
            with ui.tab_panel(t3).classes("p-0"):
                with card("Balances on the opposite side", "Schedule III presents these elsewhere - reclassify with one click (RJE / PYR)"):
                    if not opp:
                        empty("task_alt", "None found", "No debtor in credit, creditor in debit, or bank overdraft.")
                    for o in opp:
                        with ui.row().classes("w-full todo-row no-wrap"):
                            ui.icon("swap_vert", color="warning")
                            with ui.column().classes("gap-0 flex-1"):
                                ui.label(f"{o['GL Code']} · {o['GL Name']}").classes("font-semibold text-sm")
                                ui.label(f"{o['Reason']} · now in '{o['Now in']}' → {o['Move to']}").classes("hint")
                            ui.label(f"CY {o['CY']:,.2f} · PY {o['PY']:,.2f}").classes("text-sm w-64 text-right")
                            ui.button("Reclassify", on_click=lambda o=o: reclass([o])).props("flat dense no-caps color=primary")
                    if len(opp) > 1:
                        ui.button(f"Reclassify all {len(opp)}", icon="done_all", on_click=lambda: reclass(opp)).props("unelevated color=primary no-caps")
            with ui.tab_panel(t4).classes("p-0"):
                with card("Presentation GLs carried from last year", "review - keep, change or clear this year's entries"):
                    if not len(pres):
                        empty("task_alt", "Nothing to review", "No presentation GLs came over from last year.")
                    else:
                        grid(pres[["GL Code", "GL Name", "PY Closing"]], [text_col("GL Code", width=150), text_col("GL Name", flex=2),
                                                                          num_col("PY Closing", "Last year", width=150)], height=min(70 + 33 * len(pres), 320))
                        ui.label("Their previous-year amounts stay as comparatives. For this year, post the entries again if the presentation still applies "
                                 "(Split a GL), otherwise nothing is needed.").classes("hint")
            with ui.tab_panel(t5).classes("p-0"):
                with card("TB → adjustments → final, for every adjusted GL"):
                    t = R.tb
                    cols_ = [c for c in t.columns if c.endswith(" adj")]
                    tr = t[(t["Adj CY"].abs() > 0) | (t["Adj PY"].abs() > 0)][["GL Code", "GL Name", "CY Closing"] + [c for c in cols_ if types[c[:-4]]["year"] == "CY"]
                                                                            + ["Final CY", "PY ERP"] + [c for c in cols_ if types[c[:-4]]["year"] == "PY"] + ["Final PY"]]
                    if not len(tr):
                        empty("timeline", "No adjustments yet", "Adjusted GLs appear here with their trail.")
                    else:
                        grid(tr, [text_col("GL Code", width=130, pinned="left"), text_col("GL Name", width=230)] +
                             [num_col(c, c.replace(" adj", "").replace("CY Closing", "TB CY").replace("PY ERP", "TB PY"), width=125) for c in tr.columns[2:]],
                             height=min(80 + 33 * len(tr), 460))
        step_nav("adjustments")


def reclass(items):
    STATE.backup("Before reclassification", "Auto")
    for o in items:
        upd = fix_opposite(STATE.pack, o, STATE.mapper, STATE.captions())
        STATE.save_many(upd, "Reclassify", f"{o['GL Code']}: {o['Reason']}")
    refresh()
    ui.notify(f"{len(items)} balance(s) reclassified (RJE / PYR posted)", type="positive")
    ui.navigate.to("/adjustments?tab=opposite")
