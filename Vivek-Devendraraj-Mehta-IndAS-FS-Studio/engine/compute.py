"""Core engine: validation -> mapping -> adjustments -> statements -> notes -> schedules -> ratios -> casting."""
import re

import pandas as pd

from .tb_layout import AMOUNT_COLS, YEAR_COLS
from .tb_layout import upgrade as upgrade_tb

from .cashflow import build_cf_rows
from .expr import evaluate
from .pycheck import unresolved
from .utils import clean_str, fmt, long_date, num, rnd, to_date

Y = ("CY", "PY")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


class Result(dict):
    __getattr__ = dict.get


def _company(pack):
    df = pack["Company"]
    return {str(r["Field"]).strip(): r["Value"] for _, r in df.iterrows() if str(r["Field"]).strip()}


def build(pack, cfg):
    S, L = cfg["settings"], cfg["layout"]
    R = Result(issues=[], checks=[])
    co = _company(pack)
    unit_name = co.get("Reporting Unit") or "Lakhs"
    if unit_name not in S["units"]:
        R.issues.append(("Error", "Company", f"Unknown Reporting Unit '{unit_name}'. Allowed: {', '.join(S['units'])}"))
        unit_name = "Lakhs"
    div = float(S["units"][unit_name])
    dec = int(num(co.get("Decimals")) or (0 if div == 1 else 2))
    tol = S["rounding_tolerance_steps"] * 10 ** (-dec)
    cur = co.get("Currency Symbol") or "₹"
    R["people"] = pack.get("People")
    R.update(company=co, div=div, dec=dec, tol=tol, unit=unit_name, currency=cur)
    R["fy_end"], R["py_end"] = to_date(co.get("Financial Year End")), to_date(co.get("Previous Year End"))
    R["period_labels"] = {"BS": {y: f"As at {long_date(co.get(k))}" for y, k in (("CY", "Financial Year End"), ("PY", "Previous Year End"))},
                          "PL": {y: f"Year ended {long_date(co.get(k))}" for y, k in (("CY", "Financial Year End"), ("PY", "Previous Year End"))}}
    ps = to_date(co.get("Period Start Date"))
    if not ps and clean_str(co.get("First Financial Year")).lower() == "yes":
        ps = to_date(co.get("Date of Incorporation"))  # a first year starts on incorporation unless stated otherwise
    R["short_period"] = None
    if ps and R["fy_end"]:
        days = (R["fy_end"] - ps).days + 1
        if not 360 <= days <= 370:  # first period after incorporation or a change of year-end: not a 12-month year
            months = round(days / 30.44)
            R["short_period"] = {"start": ps, "months": months}
            lab = cfg["doc_texts"].get("period.label_pl", "Period ended {date}").replace("{date}", long_date(R["fy_end"]))
            R["period_labels"]["PL"]["CY"] = lab
    for f in ("Company Name", "Financial Year End", "Previous Year End"):
        if not co.get(f):
            R.issues.append(("Error", "Company", f"'{f}' is missing"))

    def u(x):
        return rnd(num(x) / div, dec)

    # ---------- TB + adjustments + mapping ----------
    tb = pack["TB"].copy()
    adj = pack["Adjustments"].copy()
    mp = pack["Mapping"].copy()
    tb = upgrade_tb(tb[tb["GL Code"] != ""])
    dup = tb["GL Code"][tb["GL Code"].duplicated()].unique().tolist()
    if dup:
        R.issues.append(("Error", "TB", f"Duplicate GL codes in TB: {', '.join(dup[:10])}"))
        tb = tb.groupby("GL Code", as_index=False, sort=False).agg({c: "first" for c in ("GL Name", "ERP Group", "GL Type")} | {c: "sum" for c in AMOUNT_COLS})
    mdup = mp["GL Code"][mp["GL Code"].duplicated()].unique().tolist()
    if mdup:
        R.issues.append(("Error", "Mapping", f"GL codes mapped more than once: {', '.join(mdup[:10])}"))
        mp = mp.drop_duplicates("GL Code")

    # ---------- adjustments: AJE / RJE / MJE change this year, PYR / PYA change the previous year (comparatives)
    types = cfg["schema"]["adjustment_types"]
    adj = adj[adj["GL Code"] != ""]
    adj["Type"] = adj["Type"].map(lambda x: str(x).strip().upper() if str(x).strip().upper() in types else "AJE")
    adj["Net"] = adj["Debit"] - adj["Credit"]
    for no, g in adj.groupby("Adj No", sort=False):
        d = round(g["Net"].sum(), 2)
        if abs(d) > 0.005:
            R.issues.append(("Error", "Adjustments", f"Adjustment {no} does not balance (Dr - Cr = {d:,.2f})"))
    new_gls = sorted(set(adj["GL Code"]) - set(tb["GL Code"]))
    if new_gls:
        extra = pd.DataFrame([{c: 0.0 for c in AMOUNT_COLS} | {"GL Code": g, "GL Name": adj.loc[adj["GL Code"] == g, "Description"].iloc[0],
                                                               "ERP Group": "", "GL Type": "Presentation"} for g in new_gls])
        tb = pd.concat([tb, extra], ignore_index=True)
        R.issues.append(("Info", "Adjustments", f"{len(new_gls)} GL(s) created by adjustments: {', '.join(new_gls)}"))
    by = adj.groupby(["GL Code", "Type"])["Net"].sum()
    for t in types:
        tb[f"{t} adj"] = [by.get((g, t), 0.0) for g in tb["GL Code"]]
    cy_t = [t for t, v in types.items() if v["year"] == "CY"]
    py_t = [t for t, v in types.items() if v["year"] == "PY"]
    tb["AJE CY"], tb["RJE CY"] = tb["AJE adj"], tb["RJE adj"]
    tb["Adj CY"] = tb[[f"{t} adj" for t in cy_t]].sum(axis=1)
    tb["Final CY"] = tb["CY Closing"] + tb["Adj CY"]
    tb["Adj PY"] = tb[[f"{t} adj" for t in py_t]].sum(axis=1)
    tb["PY ERP"] = tb["PY Closing"]
    tb["Final PY"] = tb["PY Closing"] + tb["Adj PY"]
    rg_t = [t for t, v in types.items() if v.get("regrouping")] or py_t  # PYA aligns to last year's reported figures - not a regrouping
    R["py_regrouped"] = bool((adj["Type"].isin(rg_t)).any())
    # GLs created by an entry and named '<entry type>-<mapping row id>' (e.g. the previous-year alignment) map to that row
    ids = {x["id"] for x in cfg["master"]["leaves"]}
    auto = [(g, g.split("-", 1)[1]) for g in new_gls if "-" in g and g.split("-", 1)[0] in types and g.split("-", 1)[1] in ids
            and g not in set(mp["GL Code"])]
    if auto:
        from .mapper import Mapper
        mp = pd.concat([mp, Mapper(cfg).to_mapping(pd.DataFrame(auto, columns=["GL Code", "Map ID"]))], ignore_index=True)
    tb = tb.merge(mp, on="GL Code", how="left")
    if "CF Class" not in tb.columns:
        tb["CF Class"] = ""
    for c in ("Map ID", "Line Code", "Sub-head", "Detail", "CF Class"):
        tb[c] = tb[c].fillna("")

    # ---------- standard TB checks (each year): opening + debits - credits = closing; opening = last year's closing
    first_year = str(co.get("First Financial Year", "")).strip().lower() == "yes"
    R["first_year"] = first_year
    R["tb_arith_fail"], R["tb_arith_fail_py"], R["tb_cont_fail"], R["tb_cont"] = [], [], [], None
    erp = tb["GL Type"] != "Presentation"
    R["tb_detail"], R["tb_detail_py"] = False, False
    for y, (oc, dc, cc, kc) in YEAR_COLS.items():
        det = tb[[oc, dc, cc]].abs().sum().sum() > 0
        R["tb_detail" if y == "CY" else "tb_detail_py"] = bool(det)
        if det:
            bad = tb[erp & ((tb[oc] + tb[dc] - tb[cc] - tb[kc]).abs() > 0.5)]
            R["tb_arith_fail" if y == "CY" else "tb_arith_fail_py"] = bad["GL Code"].tolist()
            if len(bad):
                R.issues.append(("Error", "TB", f"{y}: {len(bad)} GL(s) where opening + debits - credits does not equal closing: "
                                                f"{', '.join(bad['GL Code'].head(10))}"))
    for y, col in (("CY", "Final CY"), ("PY", "Final PY")):
        diff = round(tb[col].sum(), 2)
        R[f"tb_diff_{y}"] = diff
        if abs(diff) > 0.5:
            R.issues.append(("Error", "TB", f"{y} trial balance does not tally (difference {diff:,.2f})"))
    line_items = {it["code"]: it for st in L["statements"].values() for it in st["items"] if it["type"] == "line"}
    unmapped = tb[(tb["Line Code"] == "") & ((tb["Final CY"].abs() > 0) | (tb["Final PY"].abs() > 0))]
    if len(unmapped):
        R.issues.append(("Error", "Mapping", f"{len(unmapped)} GL(s) with balances are not mapped: {', '.join(unmapped['GL Code'].head(15))}"))
    bad = tb[(tb["Line Code"] != "") & (~tb["Line Code"].isin(line_items))]
    if len(bad):
        R.issues.append(("Error", "Mapping", f"Unknown line codes: {', '.join(sorted(bad['Line Code'].unique()))}"))
    nosub = tb[(tb["Line Code"] != "") & (tb["Sub-head"] == "")]
    if len(nosub):
        R.issues.append(("Warning", "Mapping", f"{len(nosub)} mapped GL(s) have no sub-head; shown under the line name"))
        tb.loc[nosub.index, "Sub-head"] = tb.loc[nosub.index, "Line Code"].map(lambda c: line_items.get(c, {}).get("label", c))
    unused_map = set(mp["GL Code"]) - set(tb["GL Code"])
    if unused_map:
        R.issues.append(("Info", "Mapping", f"{len(unused_map)} mapping row(s) have no TB GL"))
    if R.tb_detail and not first_year and tb["PY ERP"].abs().sum() > 0:
        eqc = cfg["layout"]["equity"]
        opening = tb["Opening"]
        is_pl = tb["Line Code"].str.startswith("PL_")
        is_oci = tb["Line Code"].str.startswith("PL_OCI")
        pat_r = -tb.loc[is_pl & ~is_oci, "PY ERP"].sum()
        oci_r = -tb.loc[is_oci, "PY ERP"].sum()
        re_m = (tb["Line Code"] == eqc["other_equity_line"]) & (tb["Sub-head"] == eqc["profit_subhead"])
        oc_m = (tb["Line Code"] == eqc["other_equity_line"]) & (tb["Sub-head"] == eqc["oci_subhead"])
        plain = erp & ~is_pl & ~re_m & ~oc_m & (tb["Line Code"] != "")
        fails = tb[plain & ((opening - tb["PY ERP"]).abs() > 0.5)]["GL Code"].tolist()
        fails += tb[erp & is_pl & (opening.abs() > 0.5)]["GL Code"].tolist()
        R["tb_cont_fail"] = fails
        R["tb_cont"] = [("Retained earnings", opening[re_m].sum(), tb.loc[re_m, "PY ERP"].sum() - pat_r),
                        ("Other comprehensive income reserve", opening[oc_m].sum(), tb.loc[oc_m, "PY ERP"].sum() - oci_r)]
        if fails:
            R.issues.append(("Error", "TB", f"{len(fails)} GL(s) where this year's opening differs from last year's closing "
                                            f"(P&L accounts must open at zero): {', '.join(fails[:10])}"))
    R["tb"] = tb
    R["adjustments"] = adj

    # sub-head order = first appearance in Mapping sheet
    order = {}
    for _, r in mp.iterrows():
        order.setdefault((r["Line Code"], r["Sub-head"]), len(order))

    # ---------- line values ----------
    lines, values = {}, {}
    for code, it in line_items.items():
        sign = 1 if it["nature"] == "debit" else -1
        g = tb[tb["Line Code"] == code]
        subs = []
        if len(g):
            agg = g.groupby("Sub-head", sort=False)[["Final CY", "Final PY"]].sum()
            for sh, row in sorted(agg.iterrows(), key=lambda kv: order.get((code, kv[0]), 10 ** 6)):
                subs.append({"label": sh, "CY": rnd(row["Final CY"] * sign / div, dec), "PY": rnd(row["Final PY"] * sign / div, dec)})
        lines[code] = {"item": it, "subs": subs}

    # Ind AS 12.71 / ICAI GN 8.1.19: current tax assets and liabilities are offset assessment year by assessment year
    # (GL names carry the year, e.g. "Advance tax AY 2025-26"); GLs without a year are offset with each other.
    to = L.get("tax_offset", {})
    R["tax_offset"] = {}
    if to.get("enabled") and to.get("asset_line") in lines and to.get("liability_line") in lines:
        ay_rx = re.compile(to.get("year_pattern", r"(20\d{2})\s*[-/]\s*(\d{2,4})"), re.I)
        A, Lb = lines[to["asset_line"]]["subs"], lines[to["liability_line"]]["subs"]
        off = {}
        for y, col in (("CY", "Final CY"), ("PY", "Final PY")):
            grp = {}
            for _, g in tb[tb["Line Code"].isin([to["asset_line"], to["liability_line"]])].iterrows():
                m_ = ay_rx.search(str(g["GL Name"]))
                k = m_.group(1) if m_ and to.get("basis", "assessment_year") == "assessment_year" else "all"
                d = grp.setdefault(k, [0.0, 0.0])
                if g["Line Code"] == to["asset_line"]:
                    d[0] += g[col]
                else:
                    d[1] += -g[col]
            off[y] = rnd(sum(min(max(a_, 0.0), max(l_, 0.0)) for a_, l_ in grp.values()) / div, dec)
        if off["CY"] or off["PY"]:
            A.append({"label": to["asset_less_label"], "CY": -off["CY"], "PY": -off["PY"], "offset_rupees": {y: off[y] * div for y in Y}})
            Lb.append({"label": to["liability_less_label"], "CY": -off["CY"], "PY": -off["PY"], "offset_rupees": {y: off[y] * div for y in Y}})
            R["tax_offset"] = off

    def line_total(code):
        subs = lines[code]["subs"]
        return {y: rnd(sum(s[y] for s in subs), dec) for y in Y}

    def total_of(formula):
        out = {y: 0.0 for y in Y}
        for t in formula:
            neg = t.startswith("-")
            c = t.lstrip("-")
            v = values.get(c, {"CY": 0.0, "PY": 0.0})
            for y in Y:
                out[y] += -v[y] if neg else v[y]
        return {y: rnd(out[y], dec) for y in Y}

    keys, eq = L["keys"], L["equity"]

    def run_statement(key):
        for it in L["statements"][key]["items"]:
            if it["type"] == "line":
                values[it["code"]] = line_total(it["code"])
            elif it["type"] == "total":
                values[it["code"]] = total_of(it["formula"])

    run_statement("PL")
    # profit and OCI flow into other equity
    oe = lines[eq["other_equity_line"]]["subs"]
    for sh, src in ((eq["profit_subhead"], keys["pat"]), (eq["oci_subhead"], keys["oci"])):
        s = next((x for x in oe if x["label"] == sh), None)
        if s is None:
            s = {"label": sh, "CY": 0.0, "PY": 0.0}
            oe.append(s)
        for y in Y:
            s[y] = rnd(s[y] + values[src][y], dec)
    run_statement("BS")
    # rounding: after rounding every row, total assets can differ from total equity and liabilities by a few units.
    # Setting "rounding_balance": "Adjust the largest row" puts that difference into the largest row of the largest line on the
    # smaller side (Big 4 practice) and records it; otherwise the difference is shown by the casting check.
    rb = S.get("rounding_balance", "Show the difference")
    R["rounding_adjustments"] = []
    if rb == "Adjust the largest row":
        ta, te = keys["total_assets"], keys["total_eq_liab"]
        step = 10 ** (-dec)
        for y in Y:
            diff = rnd(values[ta][y] - values[te][y], dec)
            if diff and abs(diff) <= step * float(S.get("rounding_tolerance_steps", 2)) * 5:
                side = [it["code"] for it in L["statements"]["BS"]["items"] if it["type"] == "line" and lines.get(it["code"], {}).get("subs")]
                src = [c for c in side if lines[c]["item"].get("nature") == ("credit" if diff > 0 else "debit")]
                if not src:
                    continue
                big = max(src, key=lambda c: max(abs(x[y]) for x in lines[c]["subs"]))
                row = max(lines[big]["subs"], key=lambda x: abs(x[y]))
                row[y] = rnd(row[y] + abs(diff), dec)
                R["rounding_adjustments"].append({"Year": y, "Line": lines[big]["item"]["label"], "Row": row["label"], "Amount": abs(diff)})
        if R["rounding_adjustments"]:
            run_statement("BS")

    # EPS
    for it in L["statements"]["PL"]["items"]:
        if it["type"] == "eps":
            v = {}
            for y in Y:
                sh = num(co.get(f"{it['shares_field']} {y}"))
                num_ = values.get(it.get("numerator") or keys["pat"], {"CY": 0.0, "PY": 0.0})[y]
                v[y] = rnd(num_ * div / sh, S["eps_decimals"]) if sh else 0.0
                msg = ("Warning", "Company", f"'{it['shares_field']} {y}' missing; EPS shown as nil")
                if not sh and msg not in R.issues:
                    R.issues.append(msg)
            values[it["code"]] = v
    R["lines"], R["values"] = lines, values

    def sub_value(code, subhead, y):
        s = next((x for x in lines.get(code, {"subs": []})["subs"] if x["label"] == subhead), None)
        return s[y] if s else 0.0
    R["sub_value"] = sub_value

    # ---------- visibility, statement rows and note numbering ----------
    hide = S["hide_zero_lines"]

    only_if = {it["code"]: it["only_if"] for st in L["statements"].values() for it in st["items"] if it.get("only_if")}

    def visible(code):
        if code in only_if:  # e.g. EPS split shown only when there are discontinued operations
            w = values.get(only_if[code], {"CY": 0, "PY": 0})
            if not (abs(w["CY"]) > 0 or abs(w["PY"]) > 0):
                return False
        v = values.get(code, {"CY": 0, "PY": 0})
        return not hide or abs(v["CY"]) > 0 or abs(v["PY"]) > 0

    ns = pack.get("Note_Settings", pd.DataFrame(columns=["Key", "Face Label", "Note Title", "Note Text"]))
    face_lbl = {r["Key"]: r["Face Label"] for _, r in ns.iterrows() if str(r["Face Label"]).strip()}
    note_ttl = {r["Key"]: r["Note Title"] for _, r in ns.iterrows() if str(r["Note Title"]).strip()}
    note_txt = {r["Key"]: r["Note Text"] for _, r in ns.iterrows() if str(r["Note Text"]).strip()}
    ctx_label = {"currency": cur, "face_value": fmt(num(co.get("Face Value per Share")), 2, blank_zero=False)}
    note_no, notes, nxt = {}, [], S["first_note_number"]
    for key in ("BS", "PL"):
        for it in L["statements"][key]["items"]:
            if it["type"] in ("line", "eps") and visible(it["code"]):
                grp = it.get("note_group") or it["code"]
                if grp not in note_no:
                    note_no[grp] = nxt
                    meta = L["notes"].get(grp, {})
                    notes.append({"no": nxt, "group": grp, "statement": key,
                                  "title": note_ttl.get(grp) or meta.get("title") or it.get("note_title") or it["label"],
                                  "special": meta.get("special"), "codes": [], "text": note_txt.get(grp, "")})
                    nxt += 1
                next(n for n in notes if n["group"] == grp)["codes"].append(it["code"])
    statements = {}
    for key, st in L["statements"].items():
        rows, prev_group = [], None
        for it in st["items"]:
            t = it["type"]
            label = face_lbl.get(it.get("code"), it["label"])
            label = label.format_map(ctx_label) if "{" in label else label
            if t == "heading":
                rows.append({"kind": "heading", "label": label, "ref": it.get("ref", ""), "level": it.get("level", 2)})
                prev_group = None
            elif t in ("line", "eps"):
                if not visible(it["code"]):
                    continue
                grp = it.get("group")
                if grp and grp != prev_group:
                    rows.append({"kind": "group", "label": grp})
                prev_group = grp
                n = note_no.get(it.get("note_group") or it["code"]) if t == "line" or it.get("note_group") else None
                rows.append({"kind": t, "code": it["code"], "label": label, "ref": it.get("ref", ""), "note": n,
                             "CY": values[it["code"]]["CY"], "PY": values[it["code"]]["PY"], "indent": 1 if grp else 0})
            elif t == "total":
                prev_group = None
                if it["code"] in only_if and not visible(it["code"]):
                    continue
                rows.append({"kind": "total", "code": it["code"], "label": label, "ref": it.get("ref", ""),
                             "style": it.get("style", "subtotal"), "CY": values[it["code"]]["CY"], "PY": values[it["code"]]["PY"]})
        if st.get("auto_numbering"):
            _number(rows)
        statements[key] = {"title": st["title"], "sheet": st["sheet"], "period_header": st["period_header"], "rows": rows}
    R["statements"], R["note_no"], R["notes"] = statements, note_no, notes

    # ---------- statement of changes in equity ----------
    em = pack["Equity_Movements"]
    esc_label = line_items[eq["share_capital_line"]]["label"]
    comps = [s["label"] for s in oe]
    movements = []
    for m in em["Movement"]:
        if m and m not in movements:
            movements.append(m)

    # equity movements posted in their own GLs (mapping row 'Detail' = movement, e.g. dividends) - no manual schedule needed
    soc = cfg["layout"].get("socie_from_gl", {})
    R["eq_extra"] = {}
    mv_details = set(soc.get("movements", []))
    gl_mv = tb[(tb["Line Code"] == eq["other_equity_line"]) & tb["Detail"].isin(mv_details)]
    for m in soc.get("movements", []):
        if (gl_mv["Detail"] == m).any() and m not in movements:
            movements.append(m)

    def em_val(comp, mov, y):
        g = em[(em["Component"] == comp) & (em["Movement"] == mov)]
        v = u(g[y].sum()) if len(g) else 0.0
        h = gl_mv[(gl_mv["Detail"] == mov) & (gl_mv["Sub-head"] == comp)]
        if len(h):  # equity GLs are credit (-) in the TB: a debit (dividend) reduces the component
            g = rnd(-h["Final CY" if y == "CY" else "Final PY"].sum() / div, dec)
            v += g
            if g:
                R["eq_extra"][(comp, mov, y)] = g * div
        return v

    def comp_moves(y):
        mv = [(eq["profit_movement"], {c: (values[keys["pat"]][y] if c == eq["profit_subhead"] else 0.0) for c in comps}),
              (eq["oci_movement"], {c: (values[keys["oci"]][y] if c == eq["oci_subhead"] else 0.0) for c in comps})]
        for m in movements:
            vals = {c: em_val(c, m, y) for c in comps}
            if any(abs(v) > 0 for v in vals.values()):
                mv.append((m, vals))
        return mv

    close = {y: {c: sub_value(eq["other_equity_line"], c, y) for c in comps} for y in Y}
    prior = soc.get("prior_period_movement")

    def prior_first(mv):
        """Schedule III (2021) order: prior-period / policy changes come first, followed by the restated opening balance."""
        if not prior:
            return mv
        hit = [x for x in mv if x[0] == prior]
        rest = [x for x in mv if x[0] != prior]
        return [hit[0] if hit else (prior, {c: 0.0 for c in comps})] + rest
    mv_py, mv_cy = prior_first(comp_moves("PY")), prior_first(comp_moves("CY"))
    # an ERP closes last year's OCI (a P&L-type account) into retained earnings: equal and opposite differences
    # between OCI and retained earnings are a transfer within equity (Ind AS 19.122), not an error
    tr = soc.get("oci_transfer_movement")
    if tr and eq["oci_subhead"] in comps and eq["profit_subhead"] in comps:
        gap = {c: rnd(close["CY"][c] - close["PY"][c] - sum(v[c] for _, v in mv_cy), dec) for c in (eq["oci_subhead"], eq["profit_subhead"])}
        g_oci, g_re = gap[eq["oci_subhead"]], gap[eq["profit_subhead"]]
        if abs(g_oci) > R.tol and abs(g_oci + g_re) <= max(R.tol, abs(g_oci) * 0.02):
            mv_cy.append((tr, {c: (g_oci if c == eq["oci_subhead"] else (-g_oci if c == eq["profit_subhead"] else 0.0)) for c in comps}))
            R["eq_extra"][(eq["oci_subhead"], tr, "CY")] = g_oci * div
            R["eq_extra"][(eq["profit_subhead"], tr, "CY")] = -g_oci * div
            mv_py.append((tr, {c: 0.0 for c in comps}))
    open_py = {c: rnd(close["PY"][c] - sum(v[c] for _, v in mv_py), dec) for c in comps}
    calc_cy = {c: rnd(close["PY"][c] + sum(v[c] for _, v in mv_cy), dec) for c in comps}
    esc_prior = soc.get("esc_prior_label")
    esc_moves = {y: [(m, em_val(esc_label, m, y)) for m in movements if abs(em_val(esc_label, m, y)) > 0 and m != esc_prior] for y in Y}
    if esc_prior:
        for y in Y:
            esc_moves[y].insert(0, (esc_prior, em_val(esc_label, esc_prior, y)))
    esc = values[eq["share_capital_line"]]
    esc_open_py = rnd(esc["PY"] - sum(v for _, v in esc_moves["PY"]), dec)
    esc_calc_cy = rnd(esc["PY"] + sum(v for _, v in esc_moves["CY"]), dec)
    R["socie"] = {"prior_labels": [x for x in (prior, esc_prior) if x], "restated_label": soc.get("restated_label", ""), "components": comps, "open_py": open_py, "mv_py": mv_py, "close_py": close["PY"], "mv_cy": mv_cy,
                  "close_cy": calc_cy, "bs_cy": close["CY"], "esc_label": esc_label, "esc_open_py": esc_open_py,
                  "esc_moves": esc_moves, "esc_close_py": esc["PY"], "esc_calc_cy": esc_calc_cy, "esc_bs_cy": esc["CY"]}

    # ---------- cash flow ----------
    cfi = pack["CF_Inputs"]

    def cf_input(code, y):
        g = cfi[cfi["Code"] == code]
        return u(g[y].sum()) if len(g) else 0.0

    # per-GL cash flow class (chart of accounts): the GL's movement leaves its working-capital line and joins the chosen row
    cf_move, cf_add = {}, {}
    leaf = {x["id"]: x for x in cfg["master"]["leaves"]}
    cfc = tb["CF Class"].astype(str).str.strip() if "CF Class" in tb.columns else pd.Series("", index=tb.index)
    cfc = cfc.where(cfc != "", tb["Map ID"].map(lambda m: leaf.get(m, {}).get("cf_class", "")).fillna(""))  # chart first, then the row's default
    for i, g in tb[cfc != ""].iterrows():
        if leaf.get(g["Map ID"], {}).get("flow"):  # a GL that holds one year's flow (e.g. dividend paid): the balance itself is the cash
            mv, on_wc = -g["Final CY"] / div, False
        else:  # cash effect of a balance sheet GL (debit +): decrease in asset / increase in liability = inflow
            mv, on_wc = (g["Final PY"] - g["Final CY"]) / div, True
        if on_wc:
            cf_move[g["Line Code"]] = cf_move.get(g["Line Code"], 0.0) + mv
        cf_add[cfc[i]] = cf_add.get(cfc[i], 0.0) + mv
    R["cf_class_moves"] = {k: rnd(v, dec) for k, v in cf_add.items()}
    R["cf_wc_moves"] = {k: rnd(v, dec) for k, v in cf_move.items()}

    auto = cfg["cashflow"].get("auto", {})
    R["cf_auto"], R["cf_extra_rupees"] = {}, {}
    # derived mode when no current-year input has been entered (entering any input switches to the inputs as entered)
    manual = cfi[~cfi["Code"].astype(str).str.contains(":")] if len(cfi) else cfi
    auto_on = bool(auto.get("enabled")) and not (len(manual) and manual["CY"].abs().sum() > 0)
    R["cf_mode"] = "Derived from the accounts" if auto_on else "Inputs"

    def cf_auto(expr):
        """Derived cash flow: D_X (movement), PY_X, X (this year), CF_X (moved by GL classes), POS()/NEG() split, SUB(line, 'row')."""
        import re as _re
        tok = dict(auto.get("tokens", {}))
        for fn, keep in (("POS", lambda x: max(x, 0.0)), ("NEG", lambda x: min(x, 0.0))):
            m = _re.fullmatch(fn + r"\((\w+)\)", expr.strip())
            if m:
                return keep(cf_auto(tok.get(m.group(1), m.group(1))))

        def val(n):
            if n.startswith("D_"):
                v = values.get(n[2:], {"CY": 0.0, "PY": 0.0})
                return v["CY"] - v["PY"]
            if n.startswith("PY_"):
                return values.get(n[3:], {"PY": 0.0})["PY"]
            if n.startswith("CF_"):
                return cf_add.get(n[3:], 0.0)
            return values.get(n, {"CY": 0.0})["CY"]
        r = evaluate(expr, val, lambda c_, s_: sub_value(c_, s_, "CY"), tok)
        return rnd(r or 0.0, dec)

    def get_cy(kind, code, row):
        if kind == "line":
            return rnd(values.get(row["ref"], {"CY": 0})["CY"] * row.get("sign", 1), dec)
        if kind == "subhead":
            return rnd(sub_value(row["ref"], row["subhead"], "CY") * row.get("sign", 1), dec)
        if kind == "wc":
            v = values[code]
            base = (v["PY"] - v["CY"]) if row["nature"] == "debit" else (v["CY"] - v["PY"])
            return rnd(base - cf_move.get(code, 0.0), dec)
        if kind == "opening":
            return values[keys["cash"]]["PY"]
        v = cf_input(code, "CY")
        if auto_on and code in auto.get("rows", {}):
            v = cf_auto(auto["rows"][code])
            R["cf_auto"][code] = v
        # an amount typed for this row is the cash figure as a whole; GL cash flow classes only fill rows that were not typed
        add_ = cf_add.get(code, 0.0) if (auto_on or abs(v) < 1e-9) else 0.0
        extra = (R["cf_auto"].get(code, 0.0) + add_)
        if extra:
            R["cf_extra_rupees"][code] = extra * div
        return rnd(v + add_, dec)

    def get_py(kind, code, row):
        if kind == "wc":
            return cf_input("WC:" + code, "PY")
        return cf_input(code, "PY")

    def show_wc(code):
        v = values[code]
        return abs(v["CY"]) > 0 or abs(v["PY"]) > 0 or abs(cf_input("WC:" + code, "PY")) > 0

    cy_rows = build_cf_rows(cfg["cashflow"], L, get_cy, show_wc)
    py_rows = build_cf_rows(cfg["cashflow"], L, get_py, show_wc)
    cf_rows = []
    for a, b in zip(cy_rows, py_rows):
        r = dict(a)
        r["CY"], r["PY"] = (None if a["value"] is None else rnd(a["value"], dec)), (None if b["value"] is None else rnd(b["value"], dec))
        r.pop("value")
        cf_rows.append(r)
    R["cashflow"] = cf_rows
    cf_vals = {r["code"]: {"CY": r["CY"] or 0.0, "PY": r["PY"] or 0.0} for r in cf_rows if r["code"]}

    # ---------- PPE movement ----------
    ppe_rows = {y: [] for y in Y}
    pm = pack["PPE_Movement"]
    tbp = tb[tb["Line Code"] == keys["ppe"]]
    for y in Y:
        col = "Final CY" if y == "CY" else "Final PY"
        for _, r in pm[pm["Year"].str.upper() == y].iterrows():
            row = {"class": r["Asset Class"]}
            for f in ("Gross Opening", "Additions", "Disposals", "Dep Opening", "Dep For Year", "Dep On Disposals"):
                row[f] = u(r[f])
            row["Gross Closing"] = rnd(row["Gross Opening"] + row["Additions"] - row["Disposals"], dec)
            row["Dep Closing"] = rnd(row["Dep Opening"] + row["Dep For Year"] - row["Dep On Disposals"], dec)
            row["Net"] = rnd(row["Gross Closing"] - row["Dep Closing"], dec)
            cls = tbp[tbp["Sub-head"] == r["Asset Class"]]
            row["TB Gross"] = rnd(cls.loc[cls["Detail"] == keys["ppe_gross_detail"], col].sum() / div, dec)
            row["TB Dep"] = rnd(-cls.loc[cls["Detail"] == keys["ppe_dep_detail"], col].sum() / div, dec)
            ppe_rows[y].append(row)
    R["ppe"] = ppe_rows

    # ---------- ageing ----------
    ageing = []
    for ag in L["ageing"]:
        df = pack.get(ag["sheet"], pd.DataFrame())
        block = {"title": ag["title"], "group": ag["note_group"], "buckets": ag["buckets"], "lines": ag["lines"], "sheet": ag["sheet"], "years": {}}
        for y in Y:
            rows = []
            for _, r in df[df["Year"].str.upper() == y].iterrows() if len(df) else []:
                vals = [u(r[b]) for b in ag["buckets"]]
                rows.append({"category": r["Category"], "values": vals, "total": rnd(sum(vals), dec)})
            note_total = rnd(sum(values[c][y] for c in ag["lines"]), dec)
            block["years"][y] = {"rows": rows, "total": rnd(sum(r["total"] for r in rows), dec), "note_total": note_total}
        if any(block["years"][y]["rows"] for y in Y):
            ageing.append(block)
    R["ageing"] = ageing

    # ---------- share capital ----------
    sh = pack["Shareholding"]
    fv = num(co.get("Face Value per Share"))
    sc = {"face_value": fv, "authorised_shares": num(co.get("Authorised Shares")), "holders": [], "shares": {}}
    sc["authorised_amount"] = u(sc["authorised_shares"] * fv)
    for y in Y:
        sc["shares"][y] = float(sh[f"Shares {y}"].sum()) if len(sh) else 0.0
    for _, r in sh.iterrows():
        h = {"name": r["Shareholder"], "promoter": str(r["Promoter"]).strip().lower() in ("yes", "y", "true", "1")}
        for y in Y:
            h[y] = r[f"Shares {y}"]
            h[f"pct_{y}"] = rnd(100 * r[f"Shares {y}"] / sc["shares"][y], 2) if sc["shares"][y] else 0.0
        h["change"] = rnd(h["pct_CY"] - h["pct_PY"], 2)
        sc["holders"].append(h)
    sc["issued_amount"] = {y: u(sc["shares"][y] * fv) for y in Y}
    R["share_capital"] = sc

    # ---------- ratios ----------
    rc = cfg["ratios"]
    expl = {str(r["Ratio"]).strip(): r["Explanation"] for _, r in pack["Ratio_Explanations"].iterrows()}
    ratios = []
    for rt in rc["ratios"]:
        out = {"name": rt["name"], "num_label": rt["num_label"], "den_label": rt["den_label"], "unit": rt["unit"]}
        for y in Y:
            def value_of(name, y=y):
                if name in values:
                    return values[name][y]
                if name in cf_vals:
                    return cf_vals[name][y]
                return 0.0
            n = evaluate(rt["numerator"], value_of, lambda c, s, y=y: sub_value(c, s, y), rc["tokens"])
            d = evaluate(rt["denominator"], value_of, lambda c, s, y=y: sub_value(c, s, y), rc["tokens"])
            v = None if (n is None or not d) else n / d * (100 if rt["unit"] == "%" else 1)
            out[y] = None if v is None else rnd(v, S["ratio_decimals"])
        out["variance"] = rnd((out["CY"] - out["PY"]) / abs(out["PY"]) * 100, 2) if out["CY"] is not None and out["PY"] else None
        out["needs_reason"] = out["variance"] is not None and abs(out["variance"]) > S["ratio_variance_threshold_pct"]
        out["explanation"] = expl.get(rt["name"], "")
        ratios.append(out)
    R["ratios"] = ratios
    R["ratio_note_no"] = nxt
    nxt += 1
    import json as _json
    dl = pack.get("Disclosures", pd.DataFrame(columns=["Order", "Note Key", "Title", "Text", "Table"])).sort_values("Order")
    from .forms import active_forms, answers
    act = active_forms(pack, cfg)
    R["answers"] = answers(pack, cfg)
    R["active_forms"] = act
    fmap = {f["id"]: f for f in cfg["forms"]["forms"]}
    attached, standalone, R["form_ties"] = {}, [], []
    for ix, r in dl.iterrows():
        fid = str(r.get("Form ID", "")).strip()
        if str(r.get("Hidden", "")).strip().lower() == "yes" or (fid and fid not in act):
            continue
        try:
            tbl = _json.loads(r["Table"]) if str(r["Table"]).strip() else None
        except ValueError:
            tbl = None
            R.issues.append(("Warning", "Disclosures", f"Table of '{r['Title']}' could not be read"))
        links = {}
        if tbl:  # cells linked to the books ("=CY:BS_TR", "=PY:SUB(BS_TR,'row')") take their value from the statements
            tbl = {"columns": list(tbl.get("columns", [])), "rows": [list(x) for x in tbl.get("rows", [])]}
            for ri, row_ in enumerate(tbl["rows"]):
                for ci, cell in enumerate(row_):
                    if isinstance(cell, str) and cell.strip().startswith("="):
                        yr, ex = parse_link(cell, tbl["columns"][ci] if ci < len(tbl["columns"]) else "")
                        try:
                            val = evaluate(ex, lambda n, y=yr: R["values"].get(n, {}).get(y, 0.0), lambda c_, s_, y=yr: R.sub_value(c_, s_, y), {})
                        except (ValueError, SyntaxError, AttributeError, KeyError):
                            val = None
                            R.issues.append(("Warning", "Disclosures", f"'{r['Title']}': link {cell} could not be read"))
                        row_[ci] = "" if val is None else fmt(val, R.dec)
                        links[(ri, ci)] = (yr, ex)
        item = {"title": r["Title"], "text": r["Text"], "table": tbl, "form": fid, "links": links, "ix": ix}
        for tie in fmap.get(fid, {}).get("ties", []):
            R["form_ties"].append((r["Title"], tie, tbl))
        key = str(r["Note Key"]).strip()
        if key and key in note_no:
            attached.setdefault(key, []).append(item)
        else:
            standalone.append(item)
    # previous year: regrouping footnote / restatement flag (from PY adjustments and cross-check decisions)
    py_dec = pack.get("PY_Decisions")
    decided = set(py_dec["Decision"].astype(str)) if py_dec is not None and len(py_dec) else set()
    rc = py_dec[py_dec["Level"].astype(str) == "Reclass"] if py_dec is not None and len(py_dec) else pd.DataFrame(columns=["Decision"])
    tt = cfg["texts"].get("py_reclass_table", {})
    rc_tbl = lambda rows: {"columns": tt.get("columns", ["Nature", "Amount", "Reason"]),  # noqa: E731
                           "rows": [[r["Description"], fmt(u(r["Difference"]), dec), r["Reason"]] for _, r in rows.iterrows()]}
    rg = rc[rc["Decision"] == "Use uploaded TB - regrouping"]
    if R.py_regrouped or "Use uploaded TB - regrouping" in decided:
        t = cfg["texts"]["py_regroup_note"]
        standalone.append({"title": t["title"], "text": t["text"] + (("\n\n" + tt.get("text", "")) if len(rg) else ""),
                           "table": rc_tbl(rg) if len(rg) else None, "form": "", "links": {}, "ix": None})
    imp = rc[rc["Decision"] == "Reclassification impracticable (Ind AS 1.42)"]
    if len(imp):
        t = cfg["texts"]["py_reclass_impracticable"]
        standalone.append({"title": t["title"], "text": t["text"], "table": rc_tbl(imp), "form": "", "links": {}, "ix": None})
    if "Correction of an error (Ind AS 8)" in decided:
        R.issues.append(("Warning", "Previous year", "A previous-year difference was treated as a correction of an error (Ind AS 8): add the restatement "
                                                     "disclosure (nature, amounts per line, EPS) and consider a third balance sheet (Ind AS 1.40A)"))
    R["py_unresolved"] = unresolved(py_dec) if py_dec is not None else 0
    R["py_check_ran"] = py_dec is not None and len(py_dec) > 0
    R["note_attachments"] = attached
    R["disclosure_notes"] = [dict(no=nxt + i, **d) for i, d in enumerate(standalone)]

    # ---------- placeholders for narratives ----------
    ctx = {"company_name": co.get("Company Name", ""), "cin": co.get("CIN", ""), "regd_office": co.get("Registered Office", ""),
           "company_type": (co.get("Company Type") or "").lower(), "principal_activity": co.get("Principal Activity", ""),
           "fy_end_long": long_date(co.get("Financial Year End")), "py_end_long": long_date(co.get("Previous Year End")),
           "currency": cur, "unit": unit_name.lower(), "decimals": dec, "auditor_firm": co.get("Auditor Firm", ""),
           "auditor_frn": co.get("Auditor FRN", ""), "date_of_signing": long_date(co.get("Date of Signing")),
           "place": co.get("Place of Signing", ""), "face_value": fmt(fv, 2, blank_zero=False)}
    fd = R["fy_end"]
    ctx["fy_label"] = f"FY {fd.year - 1}-{str(fd.year)[2:]}" if fd else ""
    for code, v in list(values.items()) + list(cf_vals.items()):
        k = slug(code)
        ctx[k], ctx[k + "_py"] = fmt(v["CY"], dec), fmt(v["PY"], dec)
        ctx["abs_" + k], ctx["abs_" + k + "_py"] = fmt(abs(v["CY"]), dec), fmt(abs(v["PY"]), dec)
    for m in movements:
        g = em[em["Movement"] == m]
        for y, suf in (("CY", ""), ("PY", "_py")):
            pos, neg = g.loc[g[y] > 0, y].sum(), g.loc[g[y] < 0, y].sum()
            ctx[f"abs_em_{slug(m)}{suf}"] = fmt(u(max(pos, abs(neg))), dec)
    R["ctx"] = ctx

    _checks(R, cfg)
    return R


ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]


def _number(rows):
    """Schedule III style: (a), (b) for items; (i), (ii) within a group. Restarts after each heading."""
    top = sub = 0
    for r in rows:
        if r["kind"] == "heading":
            top = sub = 0
            continue
        if r["kind"] == "total":
            continue
        if r["kind"] == "group":
            r["ref"] = f"({chr(97 + top)})"
            top += 1
            sub = 0
        elif r.get("indent"):
            r["ref"] = f"({ROMAN[sub % 12]})"
            sub += 1
        else:
            r["ref"] = f"({chr(97 + top)})"
            top += 1


def _checks(R, cfg):
    L, tol, dec, v = cfg["layout"], R.tol, R.dec, R["values"]
    keys = L["keys"]
    C = R.checks

    def add(area, check, year, a, b, warn_only=False, exact=False):
        diff = rnd(a - b, max(dec, 2))
        if abs(diff) < 1e-9:
            status = "OK"
        elif not exact and abs(diff) <= tol + 1e-9:
            status = "Rounding"
        else:
            status = "Warning" if warn_only else "Error"
        C.append({"Area": area, "Check": check, "Year": year, "A": a, "B": b, "Difference": diff, "Status": status})

    for y in Y:
        add("Trial balance", "Trial balance nets to zero (rupees)", y, R[f"tb_diff_{y}"], 0.0, exact=False)
    if R.tb_detail:
        add("Trial balance", "Opening + debits - credits = closing (GLs failing)", "CY", float(len(R.tb_arith_fail)), 0.0, exact=True)
        if R.get("tb_cont") is not None:
            add("Trial balance", "Opening balance = previous year closing (GLs failing)", "CY", float(len(R.tb_cont_fail)), 0.0, exact=True)
            for name, a_, b_ in R.tb_cont:
                add("Trial balance", f"{name}: opening = previous closing + previous year result (rupees)", "CY", round(a_, 2), round(b_, 2))
    if R.tb_detail_py:
        add("Trial balance", "Previous year: opening + debits - credits = closing (GLs failing)", "PY", float(len(R.tb_arith_fail_py)), 0.0, exact=True)
    if pack_has_pycheck(R):
        add("Previous year", "Comparatives agree to last year's statements (differences without a decision)", "PY", float(R.py_unresolved), 0.0, exact=True)
    for y in Y:
        add("Balance Sheet", "Total assets = Total equity and liabilities", y, v[keys["total_assets"]][y], v[keys["total_eq_liab"]][y])
    for code, ln in R.lines.items():
        if ln["subs"]:
            for y in Y:
                add("Notes", f"Note casts to face: {ln['item']['label'][:60]}", y, rnd(sum(s[y] for s in ln["subs"]), dec), v[code][y])
    for y in Y:
        add("Profit and Loss", "Profit for the year + OCI = Total comprehensive income", y,
            rnd(v[keys["pat"]][y] + v[keys["oci"]][y], dec), v[keys["tci"]][y])
    so = R.socie
    for c in so["components"]:
        add("Changes in equity", f"Closing {c} per SOCIE = Note", "CY", so["close_cy"][c], so["bs_cy"][c])
    add("Changes in equity", "Equity share capital per SOCIE = Balance Sheet", "CY", so["esc_calc_cy"], so["esc_bs_cy"])
    close = next(r for r in R.cashflow if r["code"] == "CF_CLOSE")
    for y in Y:
        add("Cash flow", "Closing cash per cash flow = Balance Sheet", y, close[y], v[keys["cash"]][y])
    sc = R.share_capital
    if sc["holders"]:
        for y in Y:
            add("Share capital", "Shares x face value = Equity share capital", y, sc["issued_amount"][y], v[L["equity"]["share_capital_line"]][y])
    if any(R.ppe.values()):
        for y in Y:
            for r in R.ppe[y]:
                add("PPE", f"{r['class']}: gross block per schedule = TB", y, r["Gross Closing"], r["TB Gross"])
                add("PPE", f"{r['class']}: accumulated depreciation per schedule = TB", y, r["Dep Closing"], r["TB Dep"])
            pl_dep = R.sub_value(keys["dep"], keys["ppe_dep_subhead"], y) if keys.get("ppe_dep_subhead") else v[keys["dep"]][y]
            add("PPE", "Depreciation per schedule = Profit and Loss", y, rnd(sum(r["Dep For Year"] for r in R.ppe[y]), dec), pl_dep)
        py = {r["class"]: r for r in R.ppe["PY"]}
        for r in R.ppe["CY"]:
            if r["class"] in py:
                add("PPE", f"{r['class']}: CY opening gross = PY closing gross", "CY", r["Gross Opening"], py[r["class"]]["Gross Closing"])
    for ag in R.ageing:
        for y in Y:
            add("Ageing", f"{ag['title']} total = Note", y, ag["years"][y]["total"], ag["years"][y]["note_total"])
    for r in R.ratios:
        if r["needs_reason"]:
            C.append({"Area": "Ratios", "Check": f"{r['name']}: variance {r['variance']:.2f}% needs explanation", "Year": "CY",
                      "A": r["CY"], "B": r["PY"], "Difference": r["variance"],
                      "Status": "OK" if str(r["explanation"]).strip() else "Warning"})
    from .forms import table_cell
    for title, tie, tbl in R.form_ties or []:
        y = "PY" if "previous" in tie["col"].lower() else "CY"
        exp = evaluate(tie["expr"], lambda n, y=y: v.get(n, {}).get(y, 0.0), lambda c_, s_, y=y: R.sub_value(c_, s_, y), {})
        got = table_cell(tbl, tie["row"], tie["col"]) if tbl else None
        if got is None:
            C.append({"Area": "Note forms", "Check": f"{tie['label']} ({title}: '{tie['row']}' not filled)", "Year": y, "A": None, "B": exp,
                      "Difference": None, "Status": "Warning"})
        else:
            add("Note forms", tie["label"], y, got, rnd(exp or 0.0, dec))
    for sev, area, msg in R.issues:
        if sev in ("Error", "Warning"):
            C.append({"Area": area, "Check": msg, "Year": "", "A": None, "B": None, "Difference": None, "Status": sev})


def parse_link(cell, column):
    """'=CY:BS_TR' / '=PY:SUB(BS_TR,\'row\')' / '=BS_TR' (year from the column heading)."""
    s = cell.strip()[1:].strip()
    yr = None
    for y in ("CY", "PY"):
        if s.upper().startswith(y + ":"):
            yr, s = y, s[3:].strip()
    if yr is None:
        h = str(column).lower()
        yr = "PY" if ("previous" in h or "prior" in h or h.startswith("py") or "last year" in h) else "CY"
    return yr, s


def pack_has_pycheck(R):
    return R.get("py_check_ran", False)
