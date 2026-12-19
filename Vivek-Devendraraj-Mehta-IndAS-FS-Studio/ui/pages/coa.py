"""Chart of accounts: one per company. Map once, review, approve; every new trial balance maps from it.
Import the ERP account master, copy from / export to another company, cash flow and tax class per GL, new-GL control."""
import pandas as pd
from nicegui import ui

from engine.coa import COLS, cf_options, export_bytes, import_chart_file, new_gls, read_gl_master, suggest_tax_class, tax_options

from ..components import card, confirm, grid, kpi, refresh_grid, save_file, select_col, text_col, upload
from ..dialogs import leaf_options, map_picker
from ..shell import frame, refresh, step_nav
from ..state import STATE


def chart_view():
    ch = STATE.chart()
    tb = STATE.pack["TB"] if STATE.has else pd.DataFrame(columns=["GL Code"])
    bal = {}
    if STATE.R is not None:
        bal = {str(g): (cy, py) for g, cy, py in zip(STATE.R.tb["GL Code"], STATE.R.tb["Final CY"], STATE.R.tb["Final PY"])}
    lab, cfo = leaf_options(), cf_options(STATE.cfg)
    d = ch.reindex(columns=COLS).fillna("").copy()
    d["Map to"] = d["Map ID"].map(lambda m: lab.get(m, ""))
    d["CF"] = d["CF Class"].map(lambda c: cfo.get(c, c))
    d["In TB"] = d["GL Code"].astype(str).isin(set(tb["GL Code"].astype(str))).map({True: "Yes", False: ""})
    d["CY"] = d["GL Code"].map(lambda g: bal.get(str(g), (0, 0))[0])
    d["PY"] = d["GL Code"].map(lambda g: bal.get(str(g), (0, 0))[1])
    return d


@ui.page("/coa")
def coa_page(show: str = ""):
    page = frame("coa", "Chart of accounts", "Map once - every trial balance maps from here")
    if page is None:
        return
    st = STATE.coa_settings()
    with page.actions:
        ui.button("Export", icon="download", on_click=lambda: save_file(export_bytes(STATE.chart(), STATE.cfg, STATE.db.company_name(STATE.cid)),
                                                                          "Chart of accounts.xlsx")).props("flat no-caps").tooltip(
            "Excel copy of the chart - can be imported into another company")
        mc = ui.switch("Maker-checker", value=st["maker_checker"]).tooltip(
            "On: every new or changed GL waits as 'Pending' until a second person approves it")
        mc.on_value_change(lambda e: (STATE.save_coa_settings(maker_checker=e.value), ui.navigate.reload()))
    with page:
        d = chart_view()
        tbn = new_gls(STATE.pack["TB"], STATE.chart()) if STATE.has else pd.DataFrame()
        pend = int((d["Status"] == "Pending").sum())
        unm = int((d["Map ID"] == "").sum())
        with ui.row().classes("w-full gap-3"):
            kpi("Accounts", f"{len(d):,}")
            kpi("Approved", f"{int((d['Status'] == 'Approved').sum()):,}", "ok")
            kpi("Pending approval", pend, "warn" if pend else "ok", "Maker-checker: changed or new GLs awaiting approval")
            kpi("Not mapped", unm, "err" if unm else "ok")
            kpi("New GLs in TB", len(tbn), "err" if len(tbn) else "ok", "GLs in this year's trial balance that are not in the chart yet")
        with ui.row().classes("w-full gap-4 no-wrap items-start"):
            with card(None, None, "flex-1 min-w-0"):
                with ui.row().classes("w-full items-center gap-2"):
                    flt = ui.toggle({"all": "All", "pending": "Pending", "unmapped": "Not mapped", "tb": "In this TB"},
                                    value=show if show in ("all", "pending", "unmapped", "tb") else "all").props("no-caps dense")
                    ui.space()
                    q = ui.input(placeholder="Filter").props("outlined dense clearable").classes("w-56")
                cfo = cf_options(STATE.cfg)
                cols = [text_col("GL Code", width=130, pinned="left"),
                        text_col("GL Name", width=230), text_col("ERP Group", width=150, editable=True),
                        text_col("Map to", width=330, cellClassRules={":ag-cell-bad": "x => !x.value"}, tooltipField="Map to",
                                 headerTooltip="Double-click to choose"),
                        select_col("CF", list(cfo.values()), header="Cash flow class", width=230,
                                   headerTooltip="Blank = by statement line. A class moves the GL's movement out of working capital into that row"),
                        select_col("Tax Class", tax_options(STATE.cfg), header="Tax class", width=210),
                        text_col("Status", width=100, cellClassRules={":ag-cell-bad": "x => x.value == 'Pending'"}),
                        text_col("Changed by", width=110), text_col("Approved by", width=110), text_col("In TB", width=70)]

                def view():
                    v = chart_view()
                    if flt.value == "pending":
                        v = v[v["Status"] == "Pending"]
                    elif flt.value == "unmapped":
                        v = v[v["Map ID"] == ""]
                    elif flt.value == "tb":
                        v = v[v["In TB"] == "Yes"]
                    return v.reset_index(drop=True)
                cur = {"df": view()}

                def changed(i, col, val):
                    row = cur["df"].iloc[i]
                    upd = {"GL Code": row["GL Code"]}
                    if col == "CF":
                        upd["CF Class"] = {v: k for k, v in cfo.items()}.get(val, "")
                    elif col in ("Tax Class", "ERP Group"):
                        upd[col] = val or ""
                    else:
                        return
                    if STATE.coa_settings()["maker_checker"]:
                        upd["Status"] = "Pending"
                    STATE.db.save_coa(STATE.cid, pd.DataFrame([upd]), STATE.user)
                    STATE.db.log(STATE.yid, "Chart of accounts", "Edit", f"{row['GL Code']}: {col} = {val}", "", "", STATE.cid)
                    if col == "CF" and STATE.has:
                        STATE.apply_chart_cf()
                        refresh()
                g = grid(cur["df"], cols, height=560, on_change=changed, selection="multiple", extra={"suppressRowClickSelection": True})
                q.on_value_change(lambda: g.run_grid_method("setGridOption", "quickFilterText", q.value or ""))

                def redraw():
                    cur["df"] = view()
                    refresh_grid(g, cur["df"])
                flt.on_value_change(redraw)

                def dbl(e):
                    a = e.args
                    if a.get("colId") != "Map to" or not a.get("data"):
                        return
                    code = a["data"]["GL Code"]

                    def pick(mid):
                        lf = next(x for x in STATE.cfg["master"]["leaves"] if x["id"] == mid)
                        STATE.db.save_coa(STATE.cid, pd.DataFrame([{"GL Code": code, "Map ID": mid, "Line Code": lf["line_code"], "Sub-head": lf["row"],
                                                                    "Detail": lf["detail"],
                                                                    "Status": "Pending" if STATE.coa_settings()["maker_checker"] else "Approved"}]), STATE.user)
                        if STATE.has and code in set(STATE.pack["TB"]["GL Code"].astype(str)):
                            from .mapping import set_maps
                            set_maps({code: mid}, "Saved")
                        redraw()
                    map_picker(f"Map {code} · {a['data']['GL Name']}", pick, a["data"].get("Map ID"))
                g.on("cellDoubleClicked", dbl)

                async def ticked():
                    return [r["GL Code"] for r in await g.get_selected_rows()]
            with ui.column().classes("w-[330px] flex-none gap-4"):
                with card("Approve", "Maker-checker" if st["maker_checker"] else "Off - changes are approved as made"):
                    async def approve():
                        codes = await ticked()
                        ch = STATE.chart()
                        mine = ch[ch["GL Code"].isin(codes) & (ch["Changed by"] == STATE.user) & (ch["Status"] == "Pending")]
                        if st["maker_checker"] and len(mine):
                            ui.notify(f"{len(mine)} GL(s) were changed by you - a different user must approve them", type="warning")
                            codes = [c for c in codes if c not in set(mine["GL Code"])]
                        if codes:
                            STATE.db.approve_coa(STATE.cid, codes, STATE.user)
                            STATE.db.log(STATE.yid, "Chart of accounts", "Approve", f"{len(codes)} GL(s) approved", "", "", STATE.cid)
                            redraw()
                    ui.button("Approve ticked GLs", icon="verified", on_click=approve).props("unelevated color=primary no-caps").classes("w-full")
                with card("New GLs in this TB", f"{len(tbn)} not in the chart"):
                    def add_new():
                        t = new_gls(STATE.pack["TB"], STATE.chart())
                        mp = dict(zip(STATE.pack["Mapping"]["GL Code"].astype(str), STATE.pack["Mapping"]["Map ID"].astype(str)))
                        leaves = {x["id"]: x for x in STATE.cfg["master"]["leaves"]}
                        rows = []
                        for _, r in t.iterrows():
                            mid = mp.get(str(r["GL Code"]), "")
                            lf = leaves.get(mid, {})
                            rows.append({"GL Code": r["GL Code"], "GL Name": r["GL Name"], "ERP Group": r.get("ERP Group", ""), "Map ID": mid,
                                         "Line Code": lf.get("line_code", ""), "Sub-head": lf.get("row", ""), "Detail": lf.get("detail", ""),
                                         "Tax Class": lf.get("tax_class") or suggest_tax_class(STATE.cfg, r["GL Name"], lf.get("line_code", "")),
                                         "Status": "Pending" if st["maker_checker"] else "Approved"})
                        if rows:
                            STATE.db.save_coa(STATE.cid, pd.DataFrame(rows), STATE.user)
                            STATE.db.log(STATE.yid, "Chart of accounts", "Add", f"{len(rows)} new GL(s) added from the trial balance", "", "", STATE.cid)
                        ui.navigate.reload()
                    if len(tbn):
                        ui.label(", ".join(f"{a} {b}" for a, b in zip(tbn["GL Code"].head(6), tbn["GL Name"].head(6)))[:220]).classes("hint")
                    ui.button("Add them to the chart", icon="playlist_add", on_click=add_new).props(
                        "flat no-caps" if not len(tbn) else "unelevated color=primary no-caps").classes("w-full").tooltip(
                        "Uses this year's mapping where it exists; map the rest here")
                with card("Import", "Account master or another company's chart"):
                    def got_master(name, data):
                        try:
                            if name.lower().endswith((".xlsx", ".xlsm")) and _is_chart_export(data):
                                df = import_chart_file(data, name, STATE.cfg)
                                kind = "chart"
                            else:
                                df, _ = read_gl_master(data, name, STATE.cfg["tb_columns"])
                                kind = "account master"
                        except ValueError as e:
                            ui.notify(str(e), type="warning", multi_line=True)
                            return
                        have = STATE.chart()
                        known = set(have["GL Code"].astype(str))
                        if kind == "account master":
                            # an account master never overwrites existing mapping: only names and groups are refreshed
                            df = df[["GL Code", "GL Name", "ERP Group"]]
                        df = df.assign(Status="Pending" if st["maker_checker"] else "Approved")
                        df.loc[df["GL Code"].astype(str).isin(known), "Status"] = have.set_index("GL Code").reindex(
                            df.loc[df["GL Code"].astype(str).isin(known), "GL Code"])["Status"].values
                        STATE.db.save_coa(STATE.cid, df, STATE.user)
                        STATE.db.log(STATE.yid, "Chart of accounts", "Import", f"{name}: {len(df)} account(s) ({kind})", "", "", STATE.cid)
                        ui.notify(f"{len(df)} accounts read from {name} - {len(set(df['GL Code']) - known)} new", type="positive")
                        ui.navigate.reload()
                    upload("SAP account master, Tally list of ledgers, or an exported chart", got_master, ".xlsx,.xlsm,.xls,.csv")
                    others = {c["id"]: c["name"] for c in STATE.companies() if c["id"] != STATE.cid}
                    if others:
                        src = ui.select(others, label="Copy chart from company").props("outlined dense").classes("w-full")

                        def copy():
                            if not src.value:
                                return
                            ch = STATE.db.coa(src.value)
                            ch = ch.assign(Status="Pending" if st["maker_checker"] else "Approved", **{"Approved by": "", "Approved on": ""})
                            confirm("Copy chart", f"{len(ch)} account(s) from {others[src.value]} - existing GLs with the same code are updated.",
                                    lambda: (STATE.db.save_coa(STATE.cid, ch, STATE.user),
                                             STATE.db.log(STATE.yid, "Chart of accounts", "Copy", f"{len(ch)} GL(s) from {others[src.value]}", "", "",
                                                          STATE.cid), ui.navigate.reload()))
                        ui.button("Copy", icon="content_copy", on_click=copy).props("flat no-caps")
                with card("Tax class totals", "This year's P&L by tax class"):
                    _tax_totals()
        step_nav("coa")


def _is_chart_export(data):
    import io
    import openpyxl
    try:
        ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True).worksheets[0]
        return str(ws["A1"].value or "").startswith("Chart of accounts")
    except Exception:
        return False


def _tax_totals():
    if STATE.R is None:
        return
    ch = STATE.chart()
    cls = dict(zip(ch["GL Code"].astype(str), ch["Tax Class"].astype(str)))
    t = STATE.R.tb[STATE.R.tb["Line Code"].astype(str).str.startswith("PL_")]
    agg = {}
    for g, v in zip(t["GL Code"].astype(str), t["Final CY"]):
        k = cls.get(g, "") or "Not classified"
        agg[k] = agg.get(k, 0.0) + v
    for k, v in sorted(agg.items(), key=lambda kv: -abs(kv[1])):
        with ui.row().classes("w-full no-wrap justify-between"):
            ui.label(k).classes("text-sm")
            ui.label(f"{v:,.0f}").classes("text-sm tabular-nums")
