"""Create, modify or delete mapping rows, face lines, notes and disclosures - with scope, impact preview and apply.

Scope: this company (default), selected companies, or all companies.
Years: the change applies to the current year (the open year for the open company, the latest year for the others) and later
years. Earlier years keep the mapping and notes they were prepared with. A Final year is never overwritten: its issued versions
stay as they are, the change is saved as a new version and the year goes back to review.
When a GL with a previous-year amount moves to another line, a regrouping note is added at the end of that line's note
(editable in Document Studio, like any other note paragraph)."""
from datetime import datetime

import pandas as pd
from nicegui import ui

from engine.compute import build
from engine.library import KIND_EDIT, KIND_LINE, edit_target, effective_cfg
from engine.mapper import Mapper
from engine.utils import fmt

from .shell import refresh
from .state import STATE


def targets(scope):
    """{company id: [years from the current year on]}."""
    comps = [c["id"] for c in STATE.db.companies()] if scope is None else list(scope)
    out = {}
    for cid in comps:
        ys = STATE.db.years(cid)  # newest first
        if not ys:
            continue
        start = STATE.db.year(STATE.yid)["fy_end"] if cid == STATE.cid and STATE.yid else ys[0]["fy_end"]
        out[cid] = [y for y in ys if str(y["fy_end"]) >= str(start)]
    return out


def stamp(data, scope, tg, end=False):
    """The item with its scope: companies, the year it starts from (or, for a deletion, the year it stops from)."""
    d = dict(data)
    d["companies"] = None if scope is None else sorted(scope)
    marks = {str(cid): ys[-1]["fy_end"] for cid, ys in tg.items()}
    if end:
        d["to"] = dict(d.get("to") or {}) | marks | ({"*": "0000-00-00"} if scope is None else {})
    else:
        d["from"] = dict(d.get("from") or {}) | marks
    d["_ts"] = datetime.now().isoformat()
    return d


def edit_name(key, scope):
    return f"{edit_target(key)}|{'all' if scope is None else '-'.join(str(c) for c in sorted(scope))}"


def _captions(pack):
    ns = pack["Note_Settings"]
    return {k[4:]: v for k, v in zip(ns["Key"], ns["Face Label"]) if str(k).startswith("ROW:") and str(v).strip()}


def remap(pack, cfg, moves=None):
    """This year's mapping again from the (changed) library: line, caption and detail follow the mapping row; moved GLs follow `moves`."""
    mp = pack["Mapping"]
    ids = mp.reindex(columns=["GL Code", "Map ID", "Source"]).fillna("")
    if moves:
        ids["Map ID"] = ids["Map ID"].map(lambda m: moves.get(m, m))
    new = Mapper(cfg).to_mapping(ids, _captions(pack))
    if "CF Class" in mp.columns:
        new["CF Class"] = new["GL Code"].map(dict(zip(mp["GL Code"], mp["CF Class"]))).fillna("")
    return new


def move_entry_gls(pack, cfg, moves):
    """Entries posted to rows by id (e.g. the previous-year alignment 'PYA-N25.03') follow a retired row to its new row."""
    adj = pack["Adjustments"]
    if not moves or not len(adj):
        return None
    types = cfg["schema"]["adjustment_types"]
    ren = {f"{t}-{a}": f"{t}-{b}" for t in types for a, b in moves.items()}
    if not adj["GL Code"].isin(list(ren)).any():
        return None
    return adj.assign(**{"GL Code": adj["GL Code"].map(lambda g: ren.get(g, g))})


def regroup_note(pack, cfg, old, new):
    """Disclosures with a regrouping paragraph at the end of each note that received a GL with a previous-year amount."""
    face = {it["code"]: it for s in cfg["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
    co = pack["Company"].set_index("Field")["Value"].to_dict()
    div = cfg["settings"]["units"].get(co.get("Reporting Unit", ""), 1)
    dec = int(float(co.get("Decimals") or 2))
    tb = pack["TB"].set_index("GL Code")
    was = dict(zip(old["GL Code"], old["Line Code"]))
    by_note = {}
    for _, r in new.iterrows():
        g, ln = r["GL Code"], r["Line Code"]
        if ln and was.get(g) and was[g] != ln and g in tb.index and abs(float(tb.at[g, "PY Closing"])) > 0.5:
            grp = face.get(ln, {}).get("note_group") or ln
            amt = fmt(abs(float(tb.at[g, "PY Closing"])) / div, dec)
            by_note.setdefault(grp, []).append(f"{r['Sub-head']} ({amt}) earlier shown under '{face.get(was[g], {}).get('label', was[g])}'")
    if not by_note:
        return None
    d = pack["Disclosures"].copy()
    for grp, items in by_note.items():
        txt = ("Previous year's figures have been regrouped to conform to the current year's classification: " + "; ".join(items) + ".")
        d = pd.concat([d, pd.DataFrame([{"Order": (d["Order"].max() if len(d) else 0) + 1, "Form ID": "", "Note Key": grp,
                                         "Title": "Regrouping of previous year figures", "Text": txt, "Table": "", "Hidden": ""}])],
                      ignore_index=True)
    return d


def save_year(cid, y, pack, sheets, label, cfg):
    """Never overwrites a Final year in place: unlocks it with the reason, back to review, and saves the change as a new version."""
    from engine.loader import normalise_sheet
    sheets = {k: normalise_sheet(v, k, cfg) for k, v in sheets.items()}
    db = STATE.db
    final_st = STATE.settings.get("final_status", "Final")
    final = y.get("status") == final_st or db.is_locked(y["id"])
    db.save_sheets(y["id"], sheets, force=final)
    if final:
        st = STATE.settings.get("statuses", ["Draft", "In review"])[1]
        db.set_lock(y["id"], False, f"Mapping change: {label}")
        db.set_status(y["id"], st)
        db.log(y["id"], "Status", "Back to review", f"Mapping change after {final_st}: {label} - issued versions unchanged", y.get("status", ""), st, cid)
    pk = dict(pack) | sheets
    v = db.save_version(y["id"], f"Change: {label}", pk, "Mapping change", db.year(y["id"]).get("status", ""))
    db.log(y["id"], "Library", "Change applied", f"{v['label']} {label}", "", "", cid)


def apply(items, scope, moves, label, end=False):
    """items: [(kind, name, data)]. Saves them with their scope, then brings every target year in line."""
    tg = targets(scope)
    for kind, name, data in items:
        if kind == KIND_EDIT:
            nm = edit_name(name, scope)
            cur = STATE.db.get_template(KIND_EDIT, nm) or {}
            STATE.db.save_template(KIND_EDIT, nm, stamp(cur | data, scope, tg))
        else:
            STATE.db.save_template(kind, name, stamp(data, scope, tg, end))
    STATE.library_changed()
    for cid, ys in tg.items():
        for y in ys:
            cfg = effective_cfg(STATE.base_cfg, STATE.db, cid, y["fy_end"])
            pack = STATE.db.load_pack(y["id"], cfg)
            if not len(pack["Mapping"]):
                continue
            new = remap(pack, cfg, moves)
            old = pack["Mapping"]
            same = new[["GL Code", "Map ID", "Line Code", "Sub-head", "Detail"]].reset_index(drop=True).equals(
                old.reindex(columns=["GL Code", "Map ID", "Line Code", "Sub-head", "Detail"]).fillna("").reset_index(drop=True))
            sheets = {} if same else {"Mapping": new}
            rg = regroup_note(pack, cfg, old, new) if not same else None
            if rg is not None:
                sheets["Disclosures"] = rg
            ae = move_entry_gls(pack, cfg, moves)
            if ae is not None:
                sheets["Adjustments"] = ae
            if sheets or kind_changes_print(items):
                save_year(cid, y, pack, sheets or {"Mapping": old}, label, cfg)
        if moves and ys:
            latest = STATE.db.load_pack(ys[0]["id"], effective_cfg(STATE.base_cfg, STATE.db, cid, ys[0]["fy_end"]))
            STATE.db.save_mapping_master(cid, latest["Mapping"].merge(latest["TB"][["GL Code", "GL Name"]], on="GL Code", how="left"),
                                         user=STATE.user)
    STATE.library_changed()
    if STATE.yid:
        STATE.open(STATE.cid, STATE.yid)
    return sum(len(v) for v in tg.values())


def kind_changes_print(items):
    """Notes / disclosures / face lines change what prints even when no GL moves - those years get a new version too."""
    return any(k != KIND_EDIT or not str(n).startswith("row:") for k, n, _ in items)


def impact(items, scope_has_open, moves):
    """Open year before -> after: statement lines that change, GLs that move, checks."""
    if not (STATE.has and scope_has_open):
        return None
    fy = STATE.db.year(STATE.yid)["fy_end"]
    tg = {STATE.cid: [STATE.db.year(STATE.yid)]}
    extra = {}
    for kind, name, data in items:
        d = stamp(data, [STATE.cid], tg, end=kind != KIND_EDIT and data.get("_end"))
        if kind == KIND_EDIT:
            d = (STATE.db.get_template(KIND_EDIT, edit_name(name, [STATE.cid])) or {}) | d
            d["_key"] = name
        extra.setdefault(kind, []).append(d)
    cfg2 = effective_cfg(STATE.base_cfg, STATE.db, STATE.cid, fy, extra)
    p2 = dict(STATE.pack)
    p2["Mapping"] = remap(STATE.pack, cfg2, moves)
    ae = move_entry_gls(STATE.pack, cfg2, moves)
    if ae is not None:
        p2["Adjustments"] = ae
    R1, R2 = STATE.R, build(p2, cfg2)
    lab = {it["code"]: it["label"] for s in cfg2["layout"]["statements"].values() for it in s["items"] if it.get("code")}
    rows = []
    for code, v in R2["values"].items():
        a = R1["values"].get(code, {"CY": 0.0, "PY": 0.0})
        if code[:3] in ("BS_", "PL_") and (abs(v["CY"] - a["CY"]) > 0.004 or abs(v["PY"] - a["PY"]) > 0.004):
            rows.append({"Line": lab.get(code, code), "This year before": a["CY"], "after": v["CY"], "Previous year before": a["PY"], "after ": v["PY"]})
    m1 = STATE.pack["Mapping"].set_index("GL Code")
    m2 = p2["Mapping"].set_index("GL Code")
    moved = [g for g in m2.index if g in m1.index and (m1.at[g, "Line Code"], m1.at[g, "Sub-head"]) != (m2.at[g, "Line Code"], m2.at[g, "Sub-head"])]
    unm = int((R2.tb["Line Code"] == "").sum() - (R1.tb["Line Code"] == "").sum())
    bad = [c for c in R2.checks if c["Status"] not in ("OK", "Rounding")]
    return {"rows": rows, "moved": len(moved), "unmapped": unm, "bad": len(bad), "checks": len(R2.checks)}


def change_dialog(title, items, retire_ids=None, end=False, on_done=None):
    """items: [(kind, name, data)]. retire_ids: mapping rows going out of use - their GLs must move to another row."""
    comps = {c["id"]: c["name"] for c in STATE.db.companies()}
    with ui.dialog() as d, ui.card().classes("w-[960px] max-w-[96vw] gap-2"):
        ui.label(title).classes("text-lg font-semibold")
        with ui.row().classes("w-full items-center gap-3"):
            mode = ui.toggle({"this": "This company", "selected": "Selected companies", "all": "All companies"}, value="this").props("no-caps")
            pick = ui.select(comps, multiple=True, value=[STATE.cid] if STATE.cid else [], label="Companies").props(
                "outlined dense use-chips").classes("flex-1")
        pick.set_visibility(False)
        tgt = None
        if retire_ids:
            opts = {x["id"]: x["label"] for x in STATE.cfg["master"]["leaves"] if x["id"] not in retire_ids}
            tgt = ui.select(opts, label="Move their GLs to", with_input=True).props("outlined dense").classes("w-full")
        ui.label("Current year and later years only · earlier years unchanged · a Final year keeps its issued versions and returns to "
                 "review with a new version").classes("hint")
        box = ui.column().classes("w-full gap-1")

        def scope():
            return None if mode.value == "all" else ([STATE.cid] if mode.value == "this" else list(pick.value or []))

        def moves():
            return {k: tgt.value for k in retire_ids} if (retire_ids and tgt and tgt.value) else {}

        def show():
            pick.set_visibility(mode.value == "selected")
            box.clear()
            sc = scope()
            with box:
                n = sum(len(v) for v in targets(sc).values()) if sc != [] else 0
                ui.label(f"Years that will change: {n}").classes("text-sm font-semibold")
                try:
                    im = impact([(k, nm, dict(dt, _end=end)) for k, nm, dt in items], sc is None or STATE.cid in sc, moves())
                except Exception as e:  # noqa: BLE001
                    ui.label(f"Impact could not be worked out: {e}").classes("hint")
                    return
                if im is None:
                    ui.label("The open company is not in the scope - no preview of figures").classes("hint")
                    return
                ui.label(f"Open year: {im['moved']} GL(s) change line or row · checks not passing after the change: {im['bad']} of {im['checks']}"
                         + (f" · {im['unmapped']} GL(s) would be left unmapped" if im["unmapped"] > 0 else "")).classes("text-sm")
                if im["rows"]:
                    df = pd.DataFrame(im["rows"])
                    from .components import grid, num_col, text_col
                    grid(df, [text_col("Line", flex=1)] + [num_col(c, width=140) for c in df.columns[1:]], height=min(80 + 30 * len(df), 280))
                else:
                    ui.label("No statement amount changes - captions, notes or future mapping only").classes("hint")
        for w in (mode, pick) + ((tgt,) if tgt else ()):
            w.on_value_change(lambda: show())
        show()

        def go():
            sc = scope()
            if sc == []:
                ui.notify("Pick at least one company", type="warning")
                return
            if retire_ids and not (tgt and tgt.value):
                ui.notify("Choose where the GLs of the retired row(s) go", type="warning")
                return
            n = apply(items, sc, moves(), title, end)
            d.close()
            refresh()
            ui.notify(f"Applied to {n} year(s); earlier years unchanged", type="positive")
            on_done and on_done()

        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=lambda: (d.close(), on_done and on_done(cancelled=True))).props("flat no-caps")
            ui.button("Apply", icon="check", on_click=go).props("unelevated color=primary no-caps")
    d.open()


__all__ = ["change_dialog", "apply", "stamp", "targets", "KIND_LINE"]
