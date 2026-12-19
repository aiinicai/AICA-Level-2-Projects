"""Previous-year cross-check: comparatives vs last year's reported statements (prepared in this app, or printed figures entered)."""
from datetime import date

import pandas as pd
from nicegui import ui

from engine import pycheck

from ..components import card, empty, grid, kpi, num_col, refresh_grid, select_col, text_col
from ..shell import frame, refresh, step_nav
from ..state import STATE


def run():
    R = STATE.R
    res = pycheck.compare(R, STATE.prior(), STATE.pack["PY_Reported"], STATE.cfg)
    dec = pycheck.merge_decisions(res, STATE.pack["PY_Decisions"])
    old = STATE.pack["PY_Decisions"]
    if not STATE.locked and not (len(old) == len(dec) and (old[["Key", "Decision"]].astype(str).values == dec[["Key", "Decision"]].astype(str).values).all()):
        STATE.save("PY_Decisions", dec, "Cross-check", f"{len(dec)} difference(s) found")
    return res


@ui.page("/pycheck")
def pycheck_page():
    page = frame("pycheck", "Previous-year check", "Do the comparatives agree with last year's reported statements?")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    with page:
        if R.first_year:
            with card():
                empty("event_available", "First financial year", "There are no comparatives, so there is nothing to cross-check.")
            step_nav("pycheck")
            return
        res = run()
        src = res["source"]
        if src is None:
            with card("No last-year statements to compare with yet", "choose one"):
                ui.markdown("- **Last year prepared in this app**: open *Versions & backups* - when last year's year exists for this company, "
                            "the check runs automatically against its final figures (after audit adjustments).\n"
                            "- **Last year prepared elsewhere**: enter last year's printed figures by note row below (or in the import template, "
                            "sheet *PY Reported*). Amounts in the reporting unit, as printed.").classes("text-sm")
            reported_editor()
            step_nav("pycheck")
            return
        dec = STATE.pack["PY_Decisions"]
        open_n = pycheck.unresolved(dec)
        with ui.row().classes("w-full gap-3"):
            kpi("Compared with", "Last year (app)" if src == "app" else "Printed figures", "info")
            kpi("GL differences", len(res["gl"]), "warn" if res["gl"] else "ok")
            kpi("Note-row differences", len(res["rows"]), "warn" if res["rows"] else "ok")
            kpi("Mapping changes (regrouping)", len(res["mapping"]), "warn" if res["mapping"] else "ok")
            kpi("Without a decision", open_n, "err" if open_n else "ok")
        if not len(dec):
            with card():
                empty("task_alt", "Comparatives agree", "Every previous-year figure agrees with last year's reported statements.")
        else:
            decisions_grid(res, dec)
        if res["opening"]:
            opening_card(res)
        if src == "reported":
            with ui.expansion("Last year's printed figures (edit)", icon="edit").classes("w-full card p-0"):
                reported_editor()
        step_nav("pycheck")


def decisions_grid(res, dec):
    with card("Differences", "default: align to last year's reported figures - any other decision needs a comment"):
        cols = [text_col("Level", width=80), text_col("Description", width=250, tooltipField="Description"), num_col("Ours", width=135), num_col("Reported", width=135),
                num_col("Difference", width=130, cellClassRules={":ag-cell-bad": "x => Math.abs(x.value) > 0.5"}),
                text_col("Reason", width=230, tooltipField="Reason"),
                select_col("Decision", pycheck.DECISIONS, width=270, pinned="right"), text_col("Comment", editable=True, width=200, pinned="right")]

        def changed(pos, col, val):
            d = STATE.pack["PY_Decisions"].copy()
            d.loc[d.index[pos], col] = val or ""
            if col == "Decision":
                d.loc[d.index[pos], "Decided On"] = date.today().isoformat()
                if val and val != pycheck.ALIGN and not str(d.loc[d.index[pos], "Comment"]).strip():
                    ui.notify("Add a comment explaining this decision (kept in the audit trail)", type="warning")
            STATE.save("PY_Decisions", d, "Decision", f"{d.loc[d.index[pos], 'Key']}: {col} = {val}")
            refresh()
        g = grid(dec, cols, height=420, on_change=changed)

        def align_all():
            d = STATE.pack["PY_Decisions"].copy()
            m = (d["Decision"].astype(str).str.strip() == "") & (d["Level"] != "Mapping")
            d.loc[m, "Decision"] = pycheck.ALIGN
            d.loc[m, "Decided On"] = date.today().isoformat()
            STATE.save("PY_Decisions", d, "Decision", f"{int(m.sum())} set to align")
            refresh_grid(g, d)
            refresh()

        def post():
            new, msg = pycheck.alignment_entry(STATE.pack, STATE.pack["PY_Decisions"], res, STATE.R, STATE.cfg)
            if new is None:
                ui.notify(msg, type="warning", timeout=6000)
                return
            STATE.backup("Before previous-year alignment", "Auto")
            STATE.save("Adjustments", new, "PYA", msg)
            refresh()
            ui.notify(f"Posted {msg}. The comparatives now follow last year's reported figures.", type="positive", timeout=6000)
            ui.navigate.reload()
        with ui.row().classes("w-full gap-2"):
            ui.button("Align all undecided", icon="done_all", on_click=align_all).props("flat no-caps color=primary")
            ui.button("Post alignment entry (PYA)", icon="post_add", on_click=post).props("unelevated no-caps color=primary")
            ui.label("Aligning posts one balanced PYA entry (previous-year column only) - see Adjustments.").classes("hint self-center")


def opening_card(res):
    with card("This year's opening balances vs last year's final closing", "usually last year's audit adjustments not posted in the ERP"):
        o = pd.DataFrame(res["opening"])
        grid(o, [text_col("GL Code", width=130), text_col("GL Name", flex=2), num_col("Opening (ERP)", width=150),
                 num_col("Last year's final", width=150), num_col("Difference", width=140)], height=min(60 + 33 * len(o), 320))

        def post():
            new, msg = pycheck.opening_entry(STATE.pack, res, STATE.R, STATE.cfg)
            if new is None:
                ui.notify(msg, type="warning")
                return
            STATE.backup("Before carrying forward last year's adjustments", "Auto")
            STATE.save("Adjustments", new, "MJE", msg)
            refresh()
            ui.notify(f"Posted {msg}: balance-sheet GLs brought to last year's closing, profit effect to retained earnings.", type="positive", timeout=6000)
            ui.navigate.reload()
        ui.button("Carry forward as a management entry (MJE)", icon="post_add", on_click=post).props("unelevated no-caps color=primary")


def reported_editor():
    lab = {x["id"]: x["label"] for x in STATE.cfg["master"]["leaves"]}
    with card("Last year's printed figures", "one row per note row, in the reporting unit, as printed (positive for the row's normal balance)"):
        rep = STATE.pack["PY_Reported"].copy()

        def view():
            r = STATE.pack["PY_Reported"].copy()
            r["Row"] = r["Map ID"].map(lambda m: lab.get(m, m))
            return r[["Row", "Amount"]]

        def changed(pos, col, val):
            d = STATE.pack["PY_Reported"].copy()
            d.loc[d.index[pos], "Amount"] = float(val or 0)
            STATE.save("PY_Reported", d, "Edit", "PY reported figure")
            refresh()
        g = grid(view(), [text_col("Row", flex=3), num_col("Amount", "Amount as printed", editable=True, width=180)], height=340,
                 on_change=changed, selection="multiple")

        def add(mid):
            d = STATE.pack["PY_Reported"]
            if mid in set(d["Map ID"]):
                ui.notify("That row is already in the list", type="info")
                return
            STATE.save("PY_Reported", pd.concat([d, pd.DataFrame([{"Map ID": mid, "Row": lab.get(mid, ""), "Amount": 0.0}])], ignore_index=True),
                       "Add", "PY reported row")
            refresh_grid(g, view())

        def fill():
            d = STATE.pack["PY_Reported"]
            have = set(d["Map ID"])
            mids = [m for m in dict.fromkeys(STATE.pack["Mapping"]["Map ID"]) if m and m not in have]
            STATE.save("PY_Reported", pd.concat([d, pd.DataFrame([{"Map ID": m, "Row": lab.get(m, ""), "Amount": 0.0} for m in mids])], ignore_index=True),
                       "Add", f"{len(mids)} rows listed")
            refresh_grid(g, view())

        async def delete():
            rows = await g.get_selected_rows()
            if rows:
                d = STATE.pack["PY_Reported"]
                STATE.save("PY_Reported", d.drop(index=[d.index[r["_rid"]] for r in rows]).reset_index(drop=True), "Delete", f"{len(rows)} rows")
                refresh_grid(g, view())
        from ..dialogs import map_picker
        with ui.row().classes("gap-1"):
            ui.button("List every row used this year", icon="playlist_add", on_click=fill).props("flat dense no-caps color=primary")
            ui.button("Add a row", icon="add", on_click=lambda: map_picker("Add a row of last year's statements", add)).props("flat dense no-caps")
            ui.button("Delete selected", icon="delete_outline", on_click=delete).props("flat dense no-caps")
            ui.button("Run the check", icon="compare_arrows", on_click=lambda: ui.navigate.reload()).props("unelevated dense no-caps color=primary")
        ui.label("Or fill the sheet 'PY Reported' of the import template (searchable dropdown) and upload it under Import data.").classes("hint")
        _ = rep
