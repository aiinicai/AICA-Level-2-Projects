"""Map TB: one mapping row per GL, auto-mapping, bulk mapping, guide, mapping workbook, templates and rules."""
import pandas as pd
from nicegui import ui

from engine.flows import flows
from engine.forms import mapping_workbook, read_mapping_workbook
from engine.mapper import source_labels
from engine.rules import applicable, first_match, suggest_rule

from ..components import save_file, card, grid, kpi, num_col, refresh_grid, text_col, upload
from ..dialogs import custom_row_dialog, leaf_detail, leaf_options, map_picker
from ..shell import frame, refresh, step_nav
from ..rules_ui import rule_editor
from ..state import STATE


def src_label(s):
    labs = source_labels(STATE.cfg)
    base, _, rule = str(s or "").partition(" · ")
    return labs.get(base, base) + (f" · {rule}" if rule else "")


def rows_df():
    R = STATE.R
    t = R.tb[["GL Code", "GL Name", "ERP Group", "GL Type", "Final CY", "Final PY", "Map ID"]].copy()
    lab = leaf_options()
    fl = flows(STATE.cfg, R.notes)
    t["Map to"] = t["Map ID"].map(lambda m: lab.get(m, ""))
    t["Statement"] = t["Map ID"].map(lambda m: fl.get(m, {}).get("Statement", ""))
    t["Note"] = t["Map ID"].map(lambda m: fl.get(m, {}).get("Note", ""))
    src = dict(zip(STATE.pack["Mapping"]["GL Code"], STATE.pack["Mapping"]["Source"])) if "Source" in STATE.pack["Mapping"] else {}
    t["Src"] = t.apply(lambda r: (src.get(r["GL Code"]) or "Saved") if r["Map ID"] else "", axis=1)
    t["Source"] = t["Src"].map(src_label)
    return t


def set_maps(pairs, source="Manual"):
    """pairs: {GL: map_id}; source: one source for all, or {GL: source}. Saves the mapping and the company's chart of accounts.
    A changed mapping of a GL with a previous-year balance asks how the comparatives are treated (Ind AS 1.41 / Ind AS 8 / Ind AS 1.42)."""
    cols = ["GL Code", "Map ID", "Source", "CF Class"]
    mp = STATE.pack["Mapping"].reindex(columns=cols).fillna("")
    before = dict(zip(mp["GL Code"].astype(str), mp["Map ID"].astype(str)))
    mp = mp[~mp["GL Code"].isin(pairs)]
    srcs = source if isinstance(source, dict) else {g: source for g in pairs}
    mp = pd.concat([mp, pd.DataFrame([{"GL Code": g, "Map ID": m, "Source": srcs.get(g, "Manual")} for g, m in pairs.items() if m])],
                   ignore_index=True)
    new = STATE.mapper.to_mapping(mp, STATE.captions())
    kinds = sorted({str(v).split(" · ")[0] for v in srcs.values()})
    STATE.save("Mapping", new, "Map", f"{len(pairs)} GL(s) mapped ({', '.join(kinds)})")
    manual = STATE.coa_settings()["maker_checker"] and any(str(v).split(" · ")[0] == "Manual" for v in srcs.values())
    STATE.db.save_mapping_master(STATE.cid, new.merge(STATE.pack["TB"][["GL Code", "GL Name"]], on="GL Code", how="left"),
                                 status="Pending" if manual else None, user=STATE.user)
    STATE.apply_chart_cf()
    refresh()
    moved = _moved_with_py(before, pairs)
    if moved:
        reclass_dialog(moved)


def _moved_with_py(before, pairs):
    """GLs whose statement row changed and that carry a previous-year balance."""
    if STATE.R is None:
        return []
    leaves = {x["id"]: x for x in STATE.cfg["master"]["leaves"]}
    py = dict(zip(STATE.R.tb["GL Code"].astype(str), STATE.R.tb["Final PY"]))
    names = dict(zip(STATE.R.tb["GL Code"].astype(str), STATE.R.tb["GL Name"]))
    out = []
    for g, m in pairs.items():
        o = before.get(str(g), "")
        a, b = leaves.get(o), leaves.get(m)
        if not a or not b or abs(py.get(str(g), 0.0)) < 0.5 or (a["line_code"], a["row"]) == (b["line_code"], b["row"]):
            continue
        out.append({"GL Code": str(g), "GL Name": names.get(str(g), ""), "From": f"{a['row']} ({a['note']})", "To": f"{b['row']} ({b['note']})",
                    "PY": py.get(str(g), 0.0)})
    return out


TREATMENTS = {"reclass": ("Reclassify comparatives and disclose (Ind AS 1.41)", "Use uploaded TB - regrouping"),
              "error": ("Prior-period error - restate (Ind AS 8)", "Correction of an error (Ind AS 8)"),
              "impracticable": ("Impracticable - keep previous year as reported (Ind AS 1.42)", "Reclassification impracticable (Ind AS 1.42)")}


def reclass_dialog(moved):
    """Asks how the comparatives of re-mapped GLs are treated; records the decision (drives the disclosure note)."""
    with ui.dialog() as d, ui.card().classes("w-[760px]"):
        ui.label("Mapping changed for GLs with previous-year balances").classes("text-lg font-semibold")
        for m in moved[:8]:
            ui.label(f"{m['GL Code']} {m['GL Name']}: {m['From']} → {m['To']} · PY {m['PY']:,.0f}").classes("text-sm")
        if len(moved) > 8:
            ui.label(f"… and {len(moved) - 8} more").classes("hint")
        tr = ui.radio({k: v[0] for k, v in TREATMENTS.items()}, value="reclass").classes("mt-2")
        why = ui.input("Reason (shown in the note)", value="To conform to the current year's classification").props("outlined dense").classes("w-full")

        def save():
            if not (why.value or "").strip():
                ui.notify("A reason is required", type="warning")
                return
            dec = STATE.pack["PY_Decisions"].copy()
            keys = {m["GL Code"] for m in moved}
            dec = dec[~((dec["Level"].astype(str) == "Reclass") & dec["Key"].astype(str).isin(keys))]
            from datetime import date
            rows = [{"Level": "Reclass", "Key": m["GL Code"], "Description": f"{m['GL Name']}: from {m['From']} to {m['To']}", "Ours": "", "Reported": "",
                     "Difference": abs(m["PY"]), "Reason": why.value.strip(), "Decision": TREATMENTS[tr.value][1], "Comment": STATE.user,
                     "Decided On": date.today().strftime("%d-%m-%Y")} for m in moved]
            STATE.save("PY_Decisions", pd.concat([dec, pd.DataFrame(rows)], ignore_index=True), "Reclass",
                       f"{len(rows)} GL(s): {TREATMENTS[tr.value][0]}")
            if tr.value == "error":
                ui.notify("Restatement: add the Ind AS 8 disclosure and consider a third balance sheet (Ind AS 1.40A)", type="warning", timeout=8000)
            d.close()
            refresh()
        with ui.row().classes("w-full justify-end"):
            ui.button("Save", icon="check", on_click=save).props("unelevated color=primary no-caps")
    d.props("persistent")
    d.open()


@ui.page("/map")
def map_page(show: str = ""):
    page = frame("map", "Map TB", "Point every GL to a row of the Universal FS Master - the note, the face line and the cash flow follow")
    if page is None:
        return
    R = STATE.R
    if R is None:
        return
    with page.actions:
        ui.button("Mapping workbook", icon="download", on_click=lambda: save_file(mapping_workbook(R.tb, STATE.pack["Mapping"], STATE.cfg),
                                                                                 "Mapping workbook.xlsx")).props("flat no-caps")
        ui.button("Custom row", icon="add", on_click=lambda: custom_row_dialog(lambda: ui.navigate.reload())).props("flat no-caps")
    with page:
        t = rows_df()
        live = t[(t["Final CY"].abs() > 0) | (t["Final PY"].abs() > 0)]
        unm = int((live["Map ID"] == "").sum())
        with ui.row().classes("w-full gap-3"):
            kpi("GLs with balances", f"{len(live):,}")
            kpi("Mapped", f"{len(live) - unm:,}", "ok" if not unm else "warn")
            kpi("Not mapped", unm, "err" if unm else "ok")
            kpi("Mapping rows available", f"{len(STATE.cfg['master']['leaves']):,}")
        with ui.row().classes("w-full gap-4 no-wrap items-start"):
            with card(None, None, "flex-1 min-w-0"):
                with ui.row().classes("w-full items-center gap-2"):
                    ui.button("Run auto-mapping", icon="auto_fix_high", on_click=lambda: auto(False)).props("unelevated color=primary no-caps")
                    with ui.button(icon="arrow_drop_down").props("flat dense"):
                        with ui.menu():
                            ui.menu_item("Re-suggest every GL (overwrites)", on_click=lambda: auto(True))
                    show = ui.toggle({"all": "All", "unmapped": "Not mapped", "check": "Suggested - check"},
                                     value=show if show in ("all", "unmapped", "check") else ("unmapped" if unm else "all")).props("no-caps dense")
                    ui.space()
                    q = ui.input(placeholder="Filter GLs").props("outlined dense clearable").classes("w-60")
                cols = [text_col("GL Code", width=140, pinned="left"),
                        text_col("GL Name", width=230), text_col("ERP Group", width=120), num_col("Final CY", width=125), num_col("Final PY", width=125),
                        text_col("Map to", width=360, cellClassRules={":ag-cell-bad": "x => !x.value"},
                                 tooltipField="Map to", headerTooltip="Double-click to choose"),
                        text_col("Source", width=120), text_col("Statement", width=130), text_col("Note", width=220)]

                def view():
                    d = rows_df()
                    d = d[(d["Final CY"].abs() > 0) | (d["Final PY"].abs() > 0) | (d["Map ID"] != "")]
                    if show.value == "unmapped":
                        d = d[d["Map ID"] == ""]
                    elif show.value == "check":
                        chk = set(STATE.settings["mapping"].get("check_sources", []))
                        d = d[d["Src"].map(lambda x: str(x).split(" · ")[0] in chk)]
                    return d
                g = grid(view(), cols, height=560, selection="multiple", extra={"suppressRowClickSelection": True})
                q.on_value_change(lambda: g.run_grid_method("setGridOption", "quickFilterText", q.value or ""))

                def redraw():
                    refresh_grid(g, view())
                show.on_value_change(redraw)

                def dbl(e):
                    a = e.args
                    if a.get("colId") != "Map to" or not a.get("data"):
                        return
                    code = a["data"]["GL Code"]
                    map_picker(f"Map {code} · {a['data']['GL Name']}", lambda mid: (set_maps({code: mid}), redraw()), a["data"].get("Map ID"))
                g.on("cellDoubleClicked", dbl)
                ui.label("Double-click 'Map to' to choose a row · tick several GLs and use the panel on the right to map them together").classes("hint")

                def auto(overwrite):
                    saved = STATE.db.mapping_master(STATE.cid)
                    rules = applicable(STATE.rules(), STATE.cid)
                    tb = STATE.pack["TB"]
                    cur = dict(zip(STATE.pack["Mapping"]["GL Code"], STATE.pack["Mapping"]["Map ID"]))
                    sug = STATE.mapper.suggest(tb, saved if len(saved) else None, None, rules)
                    pairs, srcs = {}, {}
                    for _, r in sug.iterrows():
                        if r["Map ID"] and (overwrite or not cur.get(r["GL Code"])):
                            pairs[r["GL Code"]] = r["Map ID"]
                            srcs[r["GL Code"]] = r["Source"] + (f" · {r['Rule']}" if r["Rule"] else "")
                    if not pairs:
                        ui.notify("Nothing new to suggest - map the rest by hand", type="info")
                        return
                    set_maps(pairs, srcs)
                    left = int((sug["Map ID"] == "").sum())
                    ui.notify(f"{len(pairs)} GL(s) mapped automatically" + (f" · {left} need you" if left else "") + " - check the 'Suggested' ones",
                              type="positive", timeout=6000)
                    ui.navigate.to("/map?show=check")
            with card("Map ticked GLs", "search the Universal FS Master", "w-[400px] flex-none"):
                sel = ui.select(leaf_options(), with_input=True, label="Type a word: gratuity, GST, debenture...").props(
                    "outlined dense options-dense use-input input-debounce=150").classes("w-full")
                box = ui.column().classes("w-full gap-1")
                sel.on_value_change(lambda e: leaf_detail(box, e.value))

                async def apply():
                    rows = await g.get_selected_rows()
                    if not rows or not sel.value:
                        ui.notify("Tick GLs in the table and choose a row", type="warning")
                        return
                    set_maps({r["GL Code"]: sel.value for r in rows})
                    ui.notify(f"{len(rows)} GL(s) mapped", type="positive")
                    redraw()
                ui.button("Map ticked GLs", icon="check", on_click=apply).props("unelevated color=primary no-caps").classes("w-full")
                ui.separator().classes("my-2")
                ui.label("Rules").classes("font-semibold")

                async def make_rule():
                    rows = await g.get_selected_rows()
                    if not rows:
                        ui.notify("Tick the GLs the rule should catch", type="warning")
                        return
                    targets = {r["Map ID"] for r in rows if r.get("Map ID")}
                    tgt = sel.value or (targets.pop() if len(targets) == 1 else "")
                    rule = suggest_rule(rows, tgt, STATE.cfg)
                    rule["company_id"] = STATE.cid
                    rule_editor(rule, lambda: ui.navigate.to("/map"))
                ui.button("Make a rule from ticked GLs", icon="rule", on_click=make_rule).props("flat no-caps").classes("w-full")
                ui.button("Re-apply rules…", icon="replay", on_click=lambda: reapply_dialog(redraw)).props("flat no-caps").classes("w-full").tooltip(
                    "Run your rules again over GLs that are already mapped - you see every change before it is applied")
                ui.button("Manage rules", icon="tune", on_click=lambda: ui.navigate.to("/settings?tab=rules")).props("flat no-caps").classes("w-full")
        with ui.expansion("Mapping in Excel, templates and rules", icon="tune").classes("w-full card p-0"):
            with ui.row().classes("w-full gap-4 items-start p-3"):
                with ui.column().classes("flex-1"):
                    ui.label("Upload the mapping workbook").classes("font-semibold")

                    def got(name, data):
                        m = read_mapping_workbook(data)
                        pairs = {r["GL Code"]: r["Map ID"] for _, r in m.iterrows() if r["Map ID"] in leaf_options()}
                        set_maps(pairs, "Workbook")
                        ui.notify(f"{len(pairs)} mapping(s) imported", type="positive")
                        ui.navigate.reload()
                    upload("Mapping workbook (.xlsx)", got, ".xlsx")
                with ui.column().classes("flex-1"):
                    ui.label("Mapping templates").classes("font-semibold")
                    tn = ui.input("Save this mapping as a template").props("outlined dense").classes("w-full")

                    def save_t():
                        if tn.value and tn.value.strip():
                            mp = STATE.pack["Mapping"][["GL Code", "Map ID"]]
                            STATE.db.save_template("mapping", tn.value.strip(), {"columns": list(mp.columns), "data": mp.values.tolist()})
                            ui.notify("Template saved", type="positive")
                    ui.button("Save template", on_click=save_t).props("flat no-caps")
                    ts = STATE.db.templates("mapping")
                    if ts:
                        tsel = ui.select(ts, label="Apply a template to unmapped GLs").props("outlined dense").classes("w-full")

                        def apply_t():
                            t_ = STATE.db.get_template("mapping", tsel.value)
                            cur = set(STATE.pack["Mapping"][STATE.pack["Mapping"]["Map ID"] != ""]["GL Code"])
                            pairs = {g_: m_ for g_, m_ in t_["data"] if g_ not in cur and g_ in set(STATE.pack["TB"]["GL Code"])}
                            set_maps(pairs, "Template")
                            ui.notify(f"{len(pairs)} GL(s) mapped from the template", type="positive")
                            ui.navigate.reload()
                        ui.button("Apply", on_click=apply_t).props("flat no-caps")
        step_nav("map")


def reapply_dialog(after):
    """Rules again over every GL (also mapped ones): shows before -> after for each GL that would change; apply the ticked ones."""
    rules = applicable(STATE.rules(), STATE.cid)
    if not rules:
        ui.notify("No rules for this company yet", type="info")
        return
    lab = leaf_options()
    cur = dict(zip(STATE.pack["Mapping"]["GL Code"], STATE.pack["Mapping"]["Map ID"]))
    rows = []
    for _, t in STATE.pack["TB"].iterrows():
        hit = first_match(rules, t.to_dict(), STATE.cfg)
        if hit and hit["target"] != cur.get(t["GL Code"], "") and hit["target"] in lab:
            rows.append({"GL Code": t["GL Code"], "GL Name": t["GL Name"], "Now": lab.get(cur.get(t["GL Code"], ""), "(not mapped)"),
                         "Rule maps to": lab[hit["target"]], "Rule": hit.get("name", ""), "_mid": hit["target"]})
    df = pd.DataFrame(rows, columns=["GL Code", "GL Name", "Now", "Rule maps to", "Rule", "_mid"])
    with ui.dialog() as d, ui.card().classes("w-[1100px] max-w-[96vw]"):
        ui.label("Re-apply rules").classes("text-lg font-semibold")
        if not len(df):
            ui.label("Every GL already matches your rules - nothing would change.").classes("hint")
            ui.button("Close", on_click=d.close).props("flat").classes("self-end")
            d.open()
            return
        ui.label(f"{len(df)} GL(s) would change. Untick any you want to keep as they are.").classes("hint")
        g = grid(df, [text_col("GL Code", width=130), text_col("GL Name", width=220),
                      text_col("Now", flex=1), text_col("Rule maps to", flex=1), text_col("Rule", width=160)], height=420, selection="multiple")
        g.on("firstDataRendered", lambda: g.run_grid_method("selectAll"))

        async def go():
            sel = await g.get_selected_rows()
            if not sel:
                ui.notify("Nothing ticked", type="warning")
                return
            set_maps({r["GL Code"]: r["_mid"] for r in sel}, {r["GL Code"]: f"Rule · {r['Rule']}" for r in sel})
            d.close()
            ui.notify(f"{len(sel)} GL(s) re-mapped by rules", type="positive")
            after()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Apply ticked", icon="check", on_click=go).props("unelevated color=primary")
    d.open()
