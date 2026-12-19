"""Trial balance: the standard TB for both years with every check, where each GL flows, and inline editing."""
import pandas as pd
from nicegui import ui

from engine.flows import flows
from engine.tb_layout import AMOUNT_COLS

from ..components import card, grid, kpi, num_col, refresh_grid, text_col
from ..shell import frame, refresh, step_nav
from ..state import STATE

FLOW_COLS = ["Statement", "Face line", "Note", "Note row", "Schedule", "Cash flow"]


def tb_frame():
    R = STATE.R
    t = R.tb.copy()
    fl = flows(STATE.cfg, R.notes)
    lab = {x["id"]: x["label"] for x in STATE.cfg["master"]["leaves"]}
    for c in FLOW_COLS:
        t[c] = t["Map ID"].map(lambda m, c=c: fl.get(m, {}).get(c, ""))
    t["Map to"] = t["Map ID"].map(lambda m: lab.get(m, ""))
    t["CY check"] = (t["Opening"] + t["Period Dr"] - t["Period Cr"] - t["CY Closing"]).round(2)
    t["PY check"] = (t["PY Opening"] + t["PY Period Dr"] - t["PY Period Cr"] - t["PY Closing"]).round(2)
    if not R.tb_detail:
        t["CY check"] = 0.0
    if not R.tb_detail_py:
        t["PY check"] = 0.0
    t["Issue"] = ""
    t.loc[t["GL Code"].isin(R.tb_arith_fail + R.tb_arith_fail_py), "Issue"] = "Opening + Dr - Cr ≠ closing"
    t.loc[t["GL Code"].isin(R.tb_cont_fail), "Issue"] = "Opening ≠ last year's closing"
    live = (t["Final CY"].abs() > 0) | (t["Final PY"].abs() > 0)
    t.loc[live & (t["Line Code"] == ""), "Issue"] = "Not mapped"
    return t


@ui.page("/tb")
def tb_page(gl: str = ""):
    page = frame("tb", "Trial balance", "Standard trial balance for both years - opening, period debits and credits, closing - with every check")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    with page.actions:
        ui.button("Import data", icon="upload_file", on_click=lambda: ui.navigate.to("/import")).props("flat no-caps")
    with page:
        with ui.row().classes("w-full gap-3"):
            kpi("GL accounts", f"{len(R.tb):,}")
            kpi("CY difference", f"{R.tb_diff_CY:,.2f}", "ok" if abs(R.tb_diff_CY) < 0.5 else "err", "Debits minus credits after adjustments - must be 0.00")
            kpi("PY difference", "N/A" if R.first_year else f"{R.tb_diff_PY:,.2f}", "ok" if abs(R.tb_diff_PY) < 0.5 else "err",
                "First financial year - no comparatives" if R.first_year else "Previous year after regrouping - must be 0.00")
            na = not (R.tb_detail or R.tb_detail_py)
            n_ar = len(R.tb_arith_fail) + len(R.tb_arith_fail_py)
            kpi("Opening + Dr − Cr = closing", "not given" if na else ("✔" if not n_ar else f"{n_ar} ✖"), "warn" if na else ("err" if n_ar else "ok"),
                "Add opening and period columns to enable this check" if na else "GLs whose row arithmetic fails, both years")
            cont = R.get("tb_cont")
            kpi("Opening = last year's closing", "N/A" if (R.first_year or cont is None) else ("✔" if not R.tb_cont_fail else f"{len(R.tb_cont_fail)} ✖"),
                "err" if R.tb_cont_fail else ("info" if cont is None else "ok"),
                "Balance-sheet GLs open at last year's closing; P&L GLs at zero; retained earnings / OCI reserve at last year's closing plus last year's result")
        if cont:
            with card("Reserves roll-forward", "opening per TB vs last year's closing + last year's result"):
                for name, a, b in cont:
                    with ui.row().classes("w-full todo-row no-wrap"):
                        ui.label(name).classes("flex-1")
                        ui.label(f"Opening {a:,.2f}").classes("w-56 text-right")
                        ui.label(f"Expected {b:,.2f}").classes("w-56 text-right")
                        ok = abs(a - b) < 0.5
                        ui.html(f'<span class="pill {"ok" if ok else "err"}">{"✔ agrees" if ok else f"✖ {a - b:,.2f}"}</span>', sanitize=False)
        t = tb_frame()
        with card():
            with ui.row().classes("w-full items-center gap-2"):
                show = ui.toggle({"all": "All GLs", "issue": "With issues", "unmapped": "Not mapped", "pres": "Presentation GLs"}, value="all").props("no-caps dense")
                cols_sel = ui.toggle({"bal": "Balances", "adj": "+ adjustments", "flow": "+ where it flows"}, value="flow").props("no-caps dense")
                ui.space()
                q = ui.input(placeholder="Filter: code, name, row...", value=gl).props("outlined dense clearable").classes("w-72")

            def columns(mode):
                base = [text_col("GL Code", width=125, pinned="left"), text_col("GL Name", editable=True, width=240, pinned="left"),
                        text_col("ERP Group", editable=True, width=130), text_col("Issue", width=170, cellClassRules={":ag-cell-bad": "x => x.value"})]
                amt = [num_col(c, editable=True, width=150) for c in AMOUNT_COLS[:4]] + [num_col("CY check", width=95)] + \
                      [num_col(c, editable=True, width=150) for c in AMOUNT_COLS[4:]] + [num_col("PY check", width=95)]
                for a in amt:
                    if a["field"].endswith("check"):
                        a["cellClassRules"] = {":ag-cell-bad": "x => Math.abs(x.value) > 0.5"}
                adj = [num_col("Adj CY", "Adjustments CY", width=125), num_col("Final CY", width=135), num_col("Adj PY", "Adjustments PY", width=125),
                       num_col("Final PY", width=135)] if mode in ("adj", "flow") else []
                fl = [text_col("Map to", width=330)] + [text_col(c, width=170) for c in FLOW_COLS] if mode == "flow" else []
                return base + amt + adj + fl

            def rows():
                m = pd.Series(True, index=t.index)
                if show.value == "issue":
                    m = t["Issue"] != ""
                elif show.value == "unmapped":
                    m = t["Issue"] == "Not mapped"
                elif show.value == "pres":
                    m = t["GL Type"] == "Presentation"
                return t[m]

            def changed(pos, col, val):
                v = rows()
                code = v.iloc[pos]["GL Code"]
                df = STATE.pack["TB"].copy()
                df.loc[df["GL Code"] == code, col] = val
                STATE.save("TB", df, "Edit", f"{code}: {col}")
                refresh()
            g = grid(rows(), columns(cols_sel.value), height=560, on_change=changed,
                     extra={"quickFilterText": gl, ":getRowClass": "p => p.data.Issue ? 'ag-cell-warn' : ''"})

            def redraw():
                g.options["columnDefs"] = columns(cols_sel.value)
                refresh_grid(g, rows())
            show.on_value_change(redraw)
            cols_sel.on_value_change(redraw)
            q.on_value_change(lambda: g.run_grid_method("setGridOption", "quickFilterText", q.value or ""))
            ui.label("Balances: debit +, credit −. Period debits / credits are positive. Presentation GLs (created in the app) carry no ERP "
                     "balance - amounts reach them through adjustments.").classes("hint")
        step_nav("tb")
