"""Import data: the master import template (download / upload with review) and the ERP trial balance wizard
(any SAP / Tally / Excel layout: identify columns, check, import)."""
import io
from datetime import datetime

import pandas as pd
from nicegui import ui

from engine.importer import preview_rows, read_raw, sheet_names
from engine.template import SECTIONS, apply_section, export_template, read_template
from engine.coa import fill_groups, new_gls
from engine.tb_layout import STD_COLS, all_tags, build_tb, detect, guess_header_row, merge, reimport_report

from ..components import card, confirm, grid, kpi, num_col, save_file, text_col, upload
from ..shell import log_error, refresh, step_nav
from ..shell import frame
from ..state import STATE


@ui.page("/import")
def import_page():
    page = frame("import", "Import data", "One Excel template for everything, or the trial balance straight from your ERP")
    if page is None:
        return
    with page:
        with ui.tabs().classes("w-full") as tabs:
            t1 = ui.tab("Master import template", icon="dataset")
            t2 = ui.tab("Trial balance from ERP file", icon="table_view")
        with ui.tab_panels(tabs, value=t1).classes("w-full bg-transparent"):
            with ui.tab_panel(t1).classes("p-0"):
                master_template()
            with ui.tab_panel(t2).classes("p-0"):
                erp_wizard()
        step_nav("import")


# ============================================================== master template
def master_template():
    with ui.row().classes("w-full gap-4 items-start no-wrap"):
        with card("1 · Download", "fill it in Excel - every sheet has dropdowns and live checks", "w-[420px] flex-none"):
            mode = ui.toggle({"blank": "Blank (structure only)", "full": "Pre-filled with this year"}, value="full").props("no-caps")
            secs = ui.select(SECTIONS, value=list(SECTIONS), multiple=True, label="Sheets to include").props("outlined use-chips").classes("w-full")

            def dl():
                if not secs.value:
                    ui.notify("Choose at least one sheet", type="warning")
                    return
                data = export_template(STATE.pack, STATE.cfg, mode.value, set(secs.value))
                return save_file(data, STATE.out_name("template", "xlsx").replace(STATE.settings["documents"]["template"], f"{STATE.settings['documents']['template']} ({'blank' if mode.value == 'blank' else 'pre-filled'})"))
            ui.button("Download template", icon="download", on_click=dl).props("unelevated color=primary no-caps").classes("w-full")
            ui.markdown("**To update figures:** choose *Pre-filled*, change the yellow cells, upload it here - every changed value is listed "
                        "before → after, and nothing changes until you accept.\n\n"
                        "- **Yellow** = your input, **grey** = formulas (locked)\n- Each sheet has a *How to update this sheet* box on the right\n"
                        "- **Fields** sheet: the {codes} you can type in texts\n- **Validation** sheet must show ✔ OK everywhere\n"
                        "- A blank template changes nothing when uploaded").classes("hint")
        with card("2 · Upload and review", "full workbook or only some sheets - nothing changes until you accept", "flex-1 min-w-0"):
            review_box = ui.column().classes("w-full")

            def got(name, data):
                review_box.clear()
                with review_box:
                    review(data, name)
            upload("Filled template (.xlsx)", got, ".xlsx")
            with review_box:
                ui.label("The review appears here after the upload.").classes("hint")


def review(data, name):
    try:
        res = read_template(data, STATE.pack, STATE.cfg)
    except Exception as e:  # noqa: BLE001
        ui.label(f"This file could not be read as an import template: {e}").classes("text-red-700")
        return
    if not res:
        ui.label("No input found - a blank template changes nothing.").classes("hint")
        return
    picks = {}
    for k, r in res.items():
        kind = "err" if r["errors"] else ("warn" if r["warnings"] else "ok")
        with ui.expansion(value=bool(r["errors"])).classes("w-full card p-0") as ex:
            with ex.add_slot("header"):
                with ui.row().classes("w-full items-center no-wrap gap-3"):
                    cb = ui.checkbox(value=not r["errors"]).props("dense").on("click.stop", lambda: None)
                    cb.set_enabled(not r["errors"])
                    picks[k] = cb
                    ui.html(f'<span class="pill {kind}">{"✖ fix in Excel" if kind == "err" else ("⚠ review" if kind == "warn" else "✔ ready")}</span>',
                            sanitize=False)
                    ui.label(SECTIONS[k]).classes("font-semibold")
                    ui.label(r["diff"]).classes("hint flex-1 truncate")
            for e in r["errors"][:30]:
                ui.label("✖ " + e).classes("text-sm text-red-700")
            for w in r["warnings"][:30]:
                ui.label("⚠ " + w).classes("text-sm text-amber-700")
            for i in r["info"][:10]:
                ui.label("ℹ " + i).classes("hint")
            if not r["errors"] and r.get("data") is not None:
                changes_table(k, r["data"])
            if k == "tb" and r.get("data") is not None:
                tb, maps = r["data"]
                ui.label(f"Preview - first rows of the standard trial balance ({len(tb)} GLs)").classes("hint mt-2")
                tb_preview(tb.head(300), 260)

    def accept():
        chosen = [k for k, cb in picks.items() if cb.value]
        if not chosen:
            ui.notify("Tick at least one section", type="warning")
            return
        STATE.backup(f"Before template import ({name})", "Auto")
        for k in chosen:
            upd = apply_section(STATE.pack, k, res[k]["data"], STATE.cfg, STATE.mapper, STATE.captions())
            STATE.save_many(upd, "Import", f"Master template - {SECTIONS[k]}")
            if "Mapping" in upd:
                STATE.db.save_mapping_master(STATE.cid, STATE.pack["Mapping"].merge(STATE.pack["TB"][["GL Code", "GL Name"]], on="GL Code", how="left"))
        STATE.sync_forms()
        refresh()
        ui.notify(f"Imported: {', '.join(SECTIONS[k] for k in chosen)}. A backup version was saved first.", type="positive", timeout=6000)
        ui.navigate.to("/tb" if "tb" in chosen else "/home")
    with ui.row().classes("w-full justify-end mt-2"):
        ui.button("Accept ticked sections", icon="check", on_click=accept).props("unelevated color=primary no-caps")


def section_changes(sec, data):
    """Every value that would change if this section is accepted: sheet, row, column, before -> after."""
    from engine.diffs import sheet_changes
    upd = apply_section(STATE.pack, sec, data, STATE.cfg, STATE.mapper, STATE.captions())
    rows = []
    for sheet, new in upd.items():
        for c in sheet_changes(STATE.pack.get(sheet), new):
            rows.append({"Sheet": sheet.replace("_", " "), **c})
    return pd.DataFrame(rows, columns=["Sheet", "Kind", "Item", "Field", "Before", "After"])


def changes_table(sec, data):
    try:
        ch = section_changes(sec, data)
    except Exception as e:  # noqa: BLE001 - the review must still show; accepting reports any real problem
        log_error(e)
        ui.label("The changes could not be listed for this section.").classes("hint")
        return
    if ch.empty:
        ui.label("No values change in this section.").classes("hint mt-1")
        return
    counts = ch["Kind"].value_counts().to_dict()
    ui.label(" · ".join(f"{n} {k.lower()}" for k, n in counts.items())).classes("text-sm font-semibold mt-1")
    cols = [text_col("Sheet", width=130), text_col("Kind", width=95, cellClassRules={"text-green-700": "x == 'Added'", "text-red-700": "x == 'Removed'"}),
            text_col("Item", flex=1, minWidth=170), text_col("Field", width=150),
            text_col("Before", flex=1, minWidth=110, cellClassRules={"chg-before": "data.Kind == 'Changed'"}),
            text_col("After", flex=1, minWidth=110, cellClassRules={"chg-after": "data.Kind != 'Removed'"})]
    grid(ch.head(2000), cols, height=min(70 + 30 * len(ch), 300))


def tb_preview(tb, height=420):
    cols = [text_col("GL Code", width=120, pinned="left"), text_col("GL Name", flex=2, minWidth=200), text_col("ERP Group", width=130)]
    cols += [num_col(c, width=130) for c in STD_COLS[4:]]
    grid(tb, cols, height=height)


# ============================================================== ERP wizard
def erp_wizard():
    tbc = STATE.cfg["tb_columns"]
    w = {"data": None, "name": None, "raw": None, "tags": {}, "built": None}
    with ui.stepper().props("vertical flat animated").classes("w-full card p-0") as stp:
        with ui.step("Choose the file", icon="upload_file"):
            ui.label("Any trial balance export: SAP S/4HANA (FAGLB03, S_ALR_87012277, F.01), Tally, or your own Excel / CSV. No reformatting needed.").classes("hint")
            with ui.row().classes("w-full gap-4 items-end"):
                sheet_sel = ui.select([], label="Sheet").props("outlined dense").classes("w-56")
                hdr = ui.number("Heading row", value=1, min=1, max=50, step=1).props("outlined dense").classes("w-36")
                year = ui.select({"CY": "Current year", "PY": "Previous year", "BOTH": "Both (columns tagged CY / PY)"}, value="CY",
                                 label="This file is for").props("outlined dense").classes("w-64")
                profs = {"": "Detect automatically"} | {p: f"Saved: {p}" for p in STATE.db.templates("tbprofile")}
                prof = ui.select(profs, value="", label="Column layout").props("outlined dense").classes("w-72")

            def got(name, data):
                w["data"], w["name"] = data, name
                low = f" {name.lower()} "
                if any(k in low for k in ("previous year", "prior year", "last year", " py ", "(py)", "_py", "-py")) and year.value != "PY":
                    year.value = "PY"
                    ui.notify("The file name says previous year - set to 'Previous year' (change it if not)", type="info", timeout=6000)
                try:
                    sh = sheet_names(data, name)
                    rows = preview_rows(data, name, sh[0])
                except ValueError as e:
                    ui.notify(str(e), type="warning", multi_line=True, timeout=9000)
                    return
                sheet_sel.options, sheet_sel.value = sh, sh[0]
                sheet_sel.update()
                hdr.value = guess_header_row(rows, tbc)
                load()
                stp.next()
            upload("Trial balance file (Excel .xlsx / .xls, or CSV)", got, ".xlsx,.xlsm,.xls,.csv,.txt")

            def load():
                try:
                    w["raw"] = read_raw(w["data"], w["name"], sheet_sel.value, int(hdr.value or 1))
                except ValueError as e:
                    ui.notify(str(e), type="warning", multi_line=True, timeout=9000)
                    return
                p = STATE.db.get_template("tbprofile", prof.value) if prof.value else None
                w["tags"] = {c: p["tags"].get(c, "Ignore") for c in w["raw"].columns} if p else detect(list(w["raw"].columns), tbc, w["raw"])
                tag_box.refresh()
            sheet_sel.on_value_change(lambda: w["data"] and load())
            hdr.on("blur", lambda: w["data"] and load())
            prof.on_value_change(lambda: w["data"] and load())

        with ui.step("Say what each column is", icon="view_column"):
            ui.label("The app has guessed. Check each column - one amount column: debit +, credit -. Separate Dr and Cr columns: positive amounts.").classes("hint")
            opts = all_tags(tbc)

            @ui.refreshable
            def tag_box():
                raw = w["raw"]
                if raw is None:
                    return
                with ui.row().classes("w-full gap-2"):
                    for c in raw.columns:
                        sample = ", ".join(str(x) for x in raw[c].head(3).tolist())[:60]
                        with ui.column().classes("gap-0 w-[230px] card p-2"):
                            ui.label(c).classes("font-semibold text-sm truncate").tooltip(c)
                            ui.label(sample or "(blank)").classes("hint truncate")
                            ui.select(opts, value=w["tags"].get(c, "Ignore"), on_change=lambda e, c=c: w["tags"].__setitem__(c, e.value)
                                      ).props("outlined dense options-dense").classes("w-full")
                cc = [c for c, t in w["tags"].items() if t == "Company Code"]
                if cc:
                    freq = raw[cc[0]].astype(str).str.strip().value_counts()
                    vals = sorted(freq.index.tolist())
                    main_cc = next((v for v in freq.index if v), vals[0])  # the company code with the most rows, never a blank total line
                    w["filter"] = ui.select(vals, value=[main_cc], multiple=True, label=f"Keep only {cc[0]}").props("outlined dense use-chips").classes("w-80 mt-2")
                else:
                    w["filter"] = None
                w["strip"] = ui.switch("Remove leading zeros from GL codes", value=False).classes("mt-1")
            tag_box()
            with ui.row().classes("gap-2 mt-2"):
                ui.button("Check", icon="rule", on_click=lambda: (check(), stp.next())).props("unelevated color=primary no-caps")
                ui.button("Save this layout", icon="bookmark_add", on_click=lambda: save_profile()).props("flat no-caps")
                ui.button("Back", on_click=stp.previous).props("flat no-caps")

        with ui.step("Check and import", icon="fact_check"):
            res_box = ui.column().classes("w-full")
            with ui.row().classes("w-full gap-2 items-center"):
                replace = ui.switch("Replace this year's balances (GLs not in the file become zero)", value=True)
                ui.space()
                ui.button("Back", on_click=stp.previous).props("flat no-caps")
                ui.button("Import into the trial balance", icon="download_done", on_click=lambda: do_import()).props("unelevated color=primary no-caps")

    def check():
        res_box.clear()
        try:
            flt = w.get("filter")
            ccol = next((c for c, t in w["tags"].items() if t == "Company Code"), None)
            tb, info = build_tb(w["raw"], w["tags"], tbc, strip_zeros=w["strip"].value, filter_col=ccol if flt else None,
                                filter_values=flt.value if flt else None, as_year="PY" if year.value == "PY" else None)
        except ValueError as e:
            with res_box:
                ui.label(str(e)).classes("text-red-700")
            w["built"] = None
            return
        w["built"] = (tb, info)
        sup = info["supplied"]
        with res_box:
            with ui.row().classes("w-full gap-3"):
                kpi("GL accounts", f"{len(tb):,}")
                for y, col in (("CY", "CY Closing"), ("PY", "PY Closing")):
                    if any(sup[y].values()):
                        d = round(tb[col].sum(), 2)
                        kpi(f"{y} net (must be 0)", f"{d:,.2f}", "ok" if abs(d) < 0.5 else "err")
                kpi("Issues", len(info["issues"]), "err" if info["issues"] else "ok")
            parts = [f"{y}: " + ", ".join(k for k, v in sup[y].items() if v) for y in sup if any(sup[y].values())]
            ui.label("Read from the file - " + " · ".join(parts)).classes("hint")
            for m in info["messages"]:
                ui.label("ℹ " + m).classes("hint")
            for lvl, m in info["issues"][:30]:
                ui.label("✖ " + m).classes("text-sm text-red-700")
            tb_preview(tb.head(500), 320)

    def do_import():
        if not w.get("built"):
            ui.notify("Run the check first", type="warning")
            return
        tb, info = w["built"]
        sup = info["supplied"]
        years = [y for y in ("CY", "PY") if any(sup[y].values())]
        if info["issues"]:
            ui.notify("Fix the issues first (or the file layout) - see the list", type="negative")
            return
        import hashlib
        sha = hashlib.sha256(w["data"]).hexdigest()
        hist = STATE.db.get_template("imports", str(STATE.yid)) or []
        seen = next((h for h in hist if h["sha"] == sha), None)
        old_tb = STATE.pack["TB"].copy()

        def go():
            STATE.backup(f"Before TB import ({w['name']})", "Auto")
            chart = STATE.chart()
            tb2, n_grp = fill_groups(tb, chart)
            new, n_new = merge(STATE.pack["TB"], tb2, years, replace.value)
            STATE.save("TB", new, "Import", f"{w['name']}: {len(tb)} GLs for {', '.join(years)} ({n_new} new)")
            STATE.db.save_template("imports", str(STATE.yid), hist + [{"sha": sha, "name": w["name"], "when": datetime.now().strftime("%d-%m-%Y %H:%M"),
                                                                       "years": years}])
            refresh()
            if n_grp:
                ui.notify(f"{n_grp} GL group(s) taken from the chart of accounts", type="info")
            unknown = new_gls(tb2, chart) if len(chart) else tb2.iloc[0:0]
            if len(chart) and len(unknown):
                with ui.dialog() as nd, ui.card().classes("w-[620px]"):
                    ui.label(f"{len(unknown)} GL(s) are not in the chart of accounts").classes("text-lg font-semibold")
                    ui.label(", ".join(f"{a} {b}" for a, b in zip(unknown["GL Code"].head(12), unknown["GL Name"].head(12)))).classes("text-sm")
                    ui.label("Add and map them in the chart first - the next import then maps them automatically.").classes("hint")
                    with ui.row().classes("w-full justify-end"):
                        ui.button("Later", on_click=nd.close).props("flat no-caps")
                        ui.button("Open chart of accounts", icon="list_alt", on_click=lambda: ui.navigate.to("/coa")).props("unelevated color=primary no-caps")
                nd.open()
                return
            rep = reimport_report(old_tb, tb, years) if len(old_tb) else None
            if rep and (rep["gone"] or rep["renamed"] or rep["moved"]):
                reimport_dialog(rep, n_new)
            else:
                ui.notify(f"Imported {len(tb)} GLs for {' and '.join(years)} - {n_new} new GL(s). Next: map them.", type="positive", timeout=6000)
                ui.navigate.to("/map" if n_new else "/tb")
        if seen:
            confirm("This exact file was imported before", f"'{seen['name']}' on {seen['when']}. Importing it again changes nothing. Import anyway?",
                    go, "Import again")
        else:
            go()

    def save_profile():
        with ui.dialog() as d, ui.card().classes("w-[420px]"):
            n = ui.input("Layout name", placeholder="e.g. SAP S_ALR_87012277 - company 1000").props("outlined autofocus").classes("w-full")

            def ok():
                if n.value.strip():
                    STATE.db.save_template("tbprofile", n.value.strip(), {"tags": w["tags"]})
                    ui.notify("Layout saved - choose it next time under 'Column layout'", type="positive")
                    d.close()
            ui.button("Save", on_click=ok).props("unelevated color=primary")
        d.open()


_ = (io, pd)


def reimport_dialog(rep, n_new):
    """After an updated trial balance: what disappeared, what was renamed, what looks renumbered - and carry the mapping over."""
    from ..pages.mapping import set_maps
    with ui.dialog().props("persistent") as d, ui.card().classes("w-[980px] max-w-[96vw]"):
        ui.label("Trial balance updated - please check").classes("text-lg font-semibold")
        with ui.row().classes("gap-3"):
            kpi("New GLs", len(rep["added"]), "warn" if rep["added"] else "ok")
            kpi("No longer in the file", len(rep["gone"]), "warn" if rep["gone"] else "ok", "Their balances are now zero; mapping and adjustments are kept")
            kpi("Names changed", len(rep["renamed"]), "info")
            kpi("Look renumbered", len(rep["moved"]), "warn" if rep["moved"] else "ok")
        adj = STATE.pack["Adjustments"]
        gone_codes = {g["GL Code"] for g in rep["gone"]}
        hit = adj[adj["GL Code"].isin(gone_codes)]
        if len(hit):
            ui.label(f"⚠ {hit['Adj No'].nunique()} adjustment(s) use GLs that are no longer in the file - review them in Adjustments.").classes(
                "text-amber-700 font-semibold")
        if rep["moved"]:
            ui.label("Likely the same account with a new code - tick to give the new code the old code's mapping:").classes("font-semibold mt-2")
            g = grid(pd.DataFrame(rep["moved"]), [text_col("Old code", width=150), text_col("New code", width=150), text_col("Name", flex=1)],
                     height=min(90 + 33 * len(rep["moved"]), 260), selection="multiple")

            async def carry():
                rows = await g.get_selected_rows()
                cur = dict(zip(STATE.pack["Mapping"]["GL Code"], STATE.pack["Mapping"]["Map ID"]))
                pairs = {r["New code"]: cur[r["Old code"]] for r in rows if cur.get(r["Old code"])}
                if pairs:
                    set_maps(pairs, "Saved")
                    ui.notify(f"{len(pairs)} mapping(s) carried over", type="positive")
            ui.button("Carry the mapping over", icon="east", on_click=carry).props("flat no-caps")
        if rep["gone"]:
            with ui.expansion(f"No longer in the file ({len(rep['gone'])})").classes("w-full"):
                grid(pd.DataFrame(rep["gone"]), [text_col("GL Code", width=150), text_col("GL Name", flex=1)], height=min(90 + 33 * len(rep["gone"]), 260))
        if rep["renamed"]:
            with ui.expansion(f"Names changed ({len(rep['renamed'])})").classes("w-full"):
                grid(pd.DataFrame(rep["renamed"]), [text_col("GL Code", width=150), text_col("Before", flex=1), text_col("After", flex=1)],
                     height=min(90 + 33 * len(rep["renamed"]), 260))
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Trial balance", on_click=lambda: (d.close(), ui.navigate.to("/tb"))).props("flat no-caps")
            ui.button("Map TB", icon="account_tree", on_click=lambda: (d.close(), ui.navigate.to("/map"))).props("unelevated color=primary no-caps")
    d.open()
