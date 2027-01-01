"""Turns computed DataFrames / Model objects into JSON-ready dictionaries for the web front end.

Pure functions: nothing here changes data or applies business rules. Numbers stay raw (rupees);
the browser formats them in the chosen unit. Text built here (commentary, Q&A) uses ``format.fmt_amount``.
"""
from __future__ import annotations

import importlib.metadata as md
import json
from dataclasses import replace as dc_replace

import numpy as np
import pandas as pd

from . import budget_build as BB
from . import commentary as CM
from . import drivers as D
from . import export
from . import forecast as F
from . import mapping as MP
from . import pipeline as P
from . import qa_curated as QC
from . import qa_llm as QL
from . import scenarios as S
from . import validate as VL
from . import variance as V
from .format import ADV, FAV, SIGN_RULE_TEXT, fmt_amount
from .workspace import KINDS, Workspace

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
UNIT_TO_MODE = {"lacs": "indian", "crores": "indian", "auto": "indian", "thousands": "thousands", "plain": "plain"}
FIELD_LABEL = {"period": "Period", "entity": "Entity (optional)", "cost_centre": "Cost centre", "gl_code": "GL code",
               "gl_name": "GL name (optional)", "account_group": "Account group (optional)", "amount": "Amount"}


# ------------------------------------------------------------------------------------------ helpers
def recs(df: pd.DataFrame | None, cols: list[str] | None = None) -> list[dict]:
    """DataFrame -> list of JSON-safe records (NaN/inf -> null, periods -> 'Nov-26')."""
    if df is None or len(df) == 0:
        return []
    d = df if cols is None else df[[c for c in cols if c in df.columns]]
    d = d.copy()
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            d[c] = d[c].dt.strftime("%b-%y")
    d = d.replace([np.inf, -np.inf], np.nan)
    return json.loads(d.to_json(orient="records"))


def num(x: object) -> float | None:
    try:
        v = float(x)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return None if np.isnan(v) or np.isinf(v) else v


def key_of(r: pd.Series | dict) -> str:
    return f"{r['entity']}|{r['cost_centre']}|{r['gl_code']}"


def settings_from(d: dict, ws: Workspace) -> tuple[P.Settings, dict]:
    """Browser settings JSON -> pipeline.Settings (+ flags). Percent inputs arrive as percent."""
    periods = sorted(set(ws.actual["period"]))
    period = periods[-1]
    if d.get("period"):
        try:
            cand = pd.Timestamp(f"{d['period']}-01")
            if cand in periods:
                period = cand
        except ValueError:
            pass
    method = d.get("method") or "Run-rate"
    weights = {k: float(v) / 100.0 for k, v in (d.get("weights") or {}).items()} or {k: 0.25 for k in F.BASE_METHODS}
    blend_bad = method == "Blended" and abs(sum(weights.values()) - 1.0) > 1e-6
    st = P.Settings(
        period=period, fy_start_month=int(d.get("fy_start_month") or 4),
        abs_threshold=float(d.get("abs_threshold_lacs", 1.0)) * 1e5,
        pct_threshold=float(d.get("pct_threshold", 10.0)) / 100.0,
        comparison=d.get("comparison") or "Actual vs Budget",
        method="Run-rate" if blend_bad else method, n_lookback=max(1, int(d.get("n_lookback") or 3)),
        weights=tuple(weights.items()), entities=tuple(d.get("entities") or ()),
        cost_centres=tuple(d.get("cost_centres") or ()), groups=tuple(d.get("groups") or ()))
    return st, {"blend_bad": blend_bad, "unit": d.get("unit") or "lacs"}


def text_mode(unit: str) -> str:
    return UNIT_TO_MODE.get(unit, "indian")


# ------------------------------------------------------------------------------------------ state
def v_state(ws: Workspace) -> dict:
    files = []
    for kind, (label, req) in KINDS.items():
        s = ws.slots.get(kind)
        row = {"kind": kind, "label": label, "required": req, "loaded": s is not None}
        if s is not None:
            row.update(name=s.name, sample=s.sample, error=s.error, sheets=s.sheets, sheet=s.sheet,
                       columns=list(s.raw.columns) if s.raw is not None else [], mapping=s.mapping)
            if s.report is not None:
                row.update(rows_in=s.report.rows_in, accepted=s.report.n_accepted, rejected=s.report.n_rejected,
                           warnings=list(s.report.warnings))
            elif s.table is not None:
                row.update(rows_in=len(s.raw) if s.raw is not None else 0, accepted=len(s.table), rejected=0, warnings=[])
        files.append(row)
    out: dict = {"files": files, "ready": ws.ready, "fields": [{"key": k, "label": FIELD_LABEL[k]} for k in MP.CANONICAL],
                 "has_samples": ws.has_sample_files(), "groups": list(VL.GROUPS), "sign_rule": SIGN_RULE_TEXT,
                 "saved": bool(ws.store is not None and ws.store.ok), "methods": F.METHODS, "base_methods": F.BASE_METHODS, "method_help": F.METHOD_HELP}
    if ws.ready:
        b, a = ws.budget, ws.actual
        periods = sorted(set(a["period"]))
        out.update(periods=[{"value": f"{p:%Y-%m}", "label": f"{p:%b-%Y}"} for p in periods],
                   cost_centres=sorted(set(b["cost_centre"]) | set(a["cost_centre"])),
                   entities=sorted(set(b["entity"]) | set(a["entity"])), has_ly=ws.ly is not None,
                   has_headcount=ws.headcount is not None, has_volume=ws.volume is not None)
    return out


# ------------------------------------------------------------------------------------------ summary
def _growth(df: pd.DataFrame, rev: bool) -> float | None:
    d = df[df["account_group"] == "Revenue"] if rev else df[df["account_group"] != "Revenue"]
    ly = float(d["ly_actual"].sum()) if len(d) else 0.0
    return float(d["actual_lfl"].sum() / ly - 1) if ly else None


def ly_coverage(ws: Workspace) -> dict | None:
    """How the last-year file lines up with the actuals. LY months are shifted forward one year before matching."""
    if ws.ly is None or ws.actual is None or not len(ws.ly):
        return None
    lp = sorted(set(ws.ly["period"]))
    shifted = {p + pd.DateOffset(years=1) for p in lp}
    ap = sorted(set(ws.actual["period"]))
    matched = [p for p in ap if p in shifted]
    f = lambda t: f"{t:%b-%y}"  # noqa: E731
    msg = ""
    if not matched:
        msg = (f"The last-year file covers {f(lp[0])} to {f(lp[-1])}, which is compared with {f(min(shifted))} to {f(max(shifted))}. "
               f"Your actuals run {f(ap[0])} to {f(ap[-1])}, so no month matches and no last-year figures can be shown. "
               "The last-year file must hold the previous year's months (for example Apr-25 to Mar-26 for FY 2026-27).")
    elif len(matched) < len(ap):
        msg = (f"Last-year data exists for {len(matched)} of {len(ap)} actual months "
               f"(last-year file: {f(lp[0])} to {f(lp[-1])}). Year-on-year figures use only the matched months.")
    return {"ly_from": f(lp[0]), "ly_to": f(lp[-1]), "compared_from": f(min(shifted)), "compared_to": f(max(shifted)),
            "actual_from": f(ap[0]), "actual_to": f(ap[-1]), "actual_months": len(ap), "matched_months": len(matched),
            "lines_in_ly": int(len(ws.ly[["entity", "cost_centre", "gl_code"]].drop_duplicates())), "message": msg}


def v_summary(ws: Workspace, m: P.Model, p: dict) -> dict:
    view = p.get("view", "YTD")
    mode = text_mode(p.get("unit", "lacs"))
    tot = m.rollup("total", view)
    if tot.empty:
        return {"empty": True}
    t = tot.iloc[0]
    lines = m.ytd if view == "YTD" else m.mtd
    fy = None
    if m.fye_f is not None:
        r = F.rollup_fye(m.fye_f, []).iloc[0]
        fy = {"abs": num(r["fye_vs_budget_abs"]), "pct": num(r["fye_vs_budget_pct"]), "direction": r["direction"], "fye": num(r["fye"])}
    kpi = {"view": view, "budget": num(t["budget"]), "actual": num(t["actual"]), "variance_abs": num(t["variance_abs"]),
           "variance_pct": num(t["variance_pct"]), "direction": t["direction"], "basis": t["basis"],
           "material": int(lines["material"].sum()) if len(lines) else 0, "lines": int(len(lines)),
           "gl_codes": int(lines["gl_code"].nunique()) if len(lines) else 0, "fye": fy, "forecast_msg": m.forecast_msg,
           "method": m.settings.method, "yoy_cost": _growth(m.ytd, False) if m.has_ly else None,
           "yoy_rev": _growth(m.ytd, True) if m.has_ly else None,
           "persistent": int(m.ytd["persistent_adverse"].sum()) if len(m.ytd) else 0, "has_ly": m.has_ly,
           "comparison": m.settings.comparison, "ly": num(t["ly_actual"]), "actual_lfl": num(t["actual_lfl"]),
           "yoy_abs": num(t["yoy_abs"]), "yoy_pct": num(t["yoy_pct"]), "yoy_direction": t["yoy_direction"],
           "bl_abs": num(t["bud_vs_ly_abs"]), "bl_pct": num(t["bud_vs_ly_pct"]), "bl_direction": t["bud_vs_ly_direction"]}
    # bridge: net-result basis uses signed profit impact, a single-direction (cost) selection shows cost up/down
    grp = m.rollup("account_group", view)
    order = {"Revenue": 0, "COGS": 1, "OpEx": 2, "Other": 3}
    grp = grp.assign(_o=grp["account_group"].map(order).fillna(9)).sort_values("_o")
    net = t["basis"] == "net result"
    def _f(x: object) -> float:
        return 0.0 if x is None or pd.isna(x) else float(x)  # type: ignore[arg-type]
    steps = [{"label": r.account_group, "value": float(r.fav_impact if net else r.variance_abs),
              "direction": r.direction, "pct": num(r.variance_pct),
              "yoy": _f(r.yoy_fav_impact if net else r.yoy_abs), "yoy_dir": r.yoy_direction,
              "bl": _f(r.bud_vs_ly_fav_impact if net else r.bud_vs_ly_abs), "bl_dir": r.bud_vs_ly_direction} for r in grp.itertuples()]
    bridge = {"net": bool(net), "budget": num(t["budget"]), "actual": num(t["actual"]), "steps": steps,
              "ly": num(t["ly_actual"]) if m.has_ly else None, "lfl": num(t["actual_lfl"]) if m.has_ly else None}
    # commentary (MTD, deterministic; no causes asserted)
    mt = m.mtd
    items: list[dict] = []
    if len(mt):
        adv = mt[mt["fav_impact"] < 0]
        fav = mt[mt["fav_impact"] > 0]
        adv_t, fav_t = float((-adv["fav_impact"]).sum()), float(fav["fav_impact"].sum())
        for _, r in adv.sort_values("fav_impact").head(3).iterrows():
            if r["direction"] == ADV:
                items.append({"kind": "adverse", "lead": f"{r['gl_name']} ({r['cost_centre']})",
                              "text": CM.sentence(r, m.settings.period, (-r["fav_impact"]) / adv_t if adv_t else 0.0, mode)})
        for _, r in fav.sort_values("fav_impact", ascending=False).head(1).iterrows():
            if r["direction"] == FAV:
                items.append({"kind": "favourable", "lead": f"{r['gl_name']} ({r['cost_centre']})",
                              "text": CM.sentence(r, m.settings.period, r["fav_impact"] / fav_t if fav_t else 0.0, mode)})
        if adv_t:
            top3 = float((-adv.sort_values("fav_impact").head(3)["fav_impact"]).sum())
            items.append({"kind": "note", "lead": "", "text": f"Top 3 adverse lines account for {top3 / adv_t:.0%} of total adverse variance this month."})
    # panels
    cc = m.rollup("cost_centre", view)
    cc = cc.assign(adverse=-cc["fav_impact"]).sort_values("adverse", ascending=False)
    par = V.add_pareto(lines)
    par = par[par["pareto_rank"].notna()].sort_values("pareto_rank").head(5)
    mat = lines[lines["material"]].sort_values("fav_impact").copy()
    mat["flag"] = np.where(mat["budget"] == 0, "No budget", np.where(mat["run_months"] >= 2, mat["run_months"].astype(int).astype(str) + " mths", "One-off"))
    # data quality strip
    dq = P.data_quality(ws.budget, ws.actual, ws.ly, m)
    pres = dq["presence"]
    phantom = int(pres[pres["finding"].str.startswith("In actuals, not in budget")]["gl_code"].nunique()) if len(pres) else 0
    dups = [w for rep in ws.reports.values() for w in rep.warnings if "duplicate" in w]
    strip = {"phantom": phantom, "no_season": int(len(dq["no_seasonality"])), "duplicates": dups,
             "accepted": int(sum(rep.n_accepted for rep in ws.reports.values())),
             "rejected": int(sum(rep.n_rejected for rep in ws.reports.values()))}
    from . import insights as INS

    fmeth = v_forecast(ws, m, {"unit": p.get("unit", "lacs")}, {"unit": p.get("unit", "lacs"), "blend_bad": False}).get("methods") if m.fye_f is not None else None
    extra = INS.build(ws, m, bool(net), mode, kpi, fmeth)
    return {"empty": False, **extra, "kpi": kpi, "bridge": bridge, "commentary": items,
            "cc": recs(cc, ["cost_centre", "fav_impact", "adverse", "direction", "basis", "budget", "actual", "yoy_fav_impact", "yoy_direction",
                                "bud_vs_ly_fav_impact", "bud_vs_ly_direction"]),
            "pareto": recs(par, ["gl_name", "cost_centre", "gl_code", "adverse_amt", "cum_share", "share_of_adverse", "pareto_rank"]),
            "material": recs(mat, ["entity", "cost_centre", "gl_code", "gl_name", "account_group", "budget", "actual", "ly_actual", "variance_abs",
                                   "variance_pct", "direction", "run_months", "flag"]),
            "strip": strip, "notes": list(m.notes) + ([c["message"]] if (c := ly_coverage(ws)) and c["message"] else []), "period_label": f"{m.settings.period:%b-%Y}"}


def v_line_trend(m: P.Model, entity: str, cost_centre: str, gl_code: str) -> dict:
    mm = m.monthly[(m.monthly["entity"] == entity) & (m.monthly["cost_centre"] == cost_centre) & (m.monthly["gl_code"] == gl_code)]
    ps = V.period_series(mm, "total", m.settings.th)
    ps = ps[(ps["period"] >= m.fy_start) & (ps["period"] < m.fy_start + pd.DateOffset(months=12))]
    name = mm["gl_name"].iloc[0] if len(mm) else gl_code
    return {"title": f"{name} ({cost_centre})", "gl_code": gl_code,
            "rows": recs(ps.assign(label=ps["period"].dt.strftime("%b-%y")), ["label", "budget", "actual", "ly_actual", "variance_abs", "variance_pct", "direction"])}


# ------------------------------------------------------------------------------------------ cost centre / GL / trend
def v_costcentre(m: P.Model, p: dict) -> dict:
    mode = p.get("mode", "YTD")
    t = m.rollup("cost_centre", mode)
    return {"rows": recs(t.drop(columns=["fav_sign_row", "ly_available"], errors="ignore")), "mode": mode}


def v_gl(m: P.Model, p: dict) -> dict:
    mode = p.get("mode", "YTD")
    t = (m.ytd if mode == "YTD" else m.mtd).copy()
    t["label"] = t["gl_name"] + " (" + t["cost_centre"] + ")"
    return {"rows": recs(t.drop(columns=["fav_sign_row", "ly_available"], errors="ignore")), "mode": mode}


def v_trend(m: P.Model, p: dict) -> dict:
    scope = p.get("scope", "All")
    mm = m.monthly_f if scope.startswith("All") else m.monthly_f[m.monthly_f["account_group"] == scope]
    if mm.empty:
        return {"rows": [], "has_ly": m.has_ly}
    ps = V.period_series(mm, "total", m.settings.th)
    ps = ps[(ps["period"] >= m.fy_start) & (ps["period"] < m.fy_start + pd.DateOffset(months=12))].copy()
    ps["label"] = ps["period"].dt.strftime("%b-%y")
    ps["month"] = ps["period"].dt.strftime("%b")
    ps["has_actual"] = ps["actual"].notna()
    return {"rows": recs(ps.drop(columns=["period"]).assign(label=ps["label"].values)), "has_ly": m.has_ly,
            "net": bool(ps["basis"].eq("net result").any()) if "basis" in ps else False}


# ------------------------------------------------------------------------------------------ forecast
def v_forecast(ws: Workspace, m: P.Model, p: dict, flags: dict) -> dict:
    s = m.settings
    base = {"method": s.method, "method_help": F.METHOD_HELP, "blend_bad": flags.get("blend_bad", False),
            "weights": {k: v * 100 for k, v in s.weights}}
    if m.fye is None:
        return {**base, "available": False, "message": m.forecast_msg}
    ft = F.rollup_fye(m.fye_f, []).iloc[0]
    out = P.outlook_series(m)
    chart = None
    if out:
        chart = {"actual": recs(out[0].assign(label=out[0]["period"].dt.strftime("%b")), ["label", "v"]),
                 "forecast": recs(out[1].assign(label=out[1]["period"].dt.strftime("%b")), ["label", "v"]),
                 "budget": recs(out[2].assign(label=out[2]["period"].dt.strftime("%b")), ["label", "v"])}
    auto = m.fye_auto[["entity", "cost_centre", "gl_code", "fye"]].rename(columns={"fye": "auto_fye"})
    lines = m.fye_f.merge(auto, on=["entity", "cost_centre", "gl_code"], how="left")
    lines["key"] = lines["entity"] + "|" + lines["cost_centre"] + "|" + lines["gl_code"]
    mc = P.method_comparison(m)
    bt = m.backtest
    return {**base, "available": True, "n_actual": m.n_actual,
            "kpi": {"ytd_actual": num(ft["ytd_actual"]), "remaining": num(ft["remaining_forecast"]), "fye": num(ft["fye"]),
                    "fy_budget": num(ft["fy_budget"]), "abs": num(ft["fye_vs_budget_abs"]), "pct": num(ft["fye_vs_budget_pct"]),
                    "direction": ft["direction"], "overrides": int(len(m.overrides)), "basis": ft["basis"]},
            "chart": chart, "groups": recs(F.rollup_fye(m.fye_f, ["account_group"])),
            "cc": recs(F.rollup_fye(m.fye_f, ["cost_centre"])),
            "lines": recs(lines, ["key", "entity", "cost_centre", "gl_code", "gl_name", "account_group", "ytd_actual", "remaining_forecast", "fye",
                                  "auto_fye", "fy_budget", "fye_vs_budget_abs", "fye_vs_budget_pct", "achievement_pct", "direction", "method_used", "overridden"]),
            "methods": recs(mc), "backtest": recs(bt), "backtest_msg": m.backtest_msg}


# ------------------------------------------------------------------------------------------ FY+1
def _hint(row: pd.Series, rates: pd.DataFrame) -> str:
    k = (row["entity"], row["cost_centre"], row["gl_code"])
    if k not in rates.index:
        return ""
    rr = rates.loc[k]
    d = row["driver"]
    if d == "REVENUE_LINKED" and pd.notna(rr["base_pct_of_revenue"]):
        return f"{rr['base_pct_of_revenue'] * 100:.3f}% of revenue"
    if d == "VOLUME_LINKED" and pd.notna(rr["cost_per_unit"]):
        return f"{rr['cost_per_unit']:.2f} per unit"
    if d == "HEADCOUNT_LINKED" and pd.notna(rr["cost_per_head"]):
        return f"{rr['cost_per_head']:,.0f} per head (annual)"
    return ""


def v_fy1(ws: Workspace, m: P.Model, p: dict) -> dict:
    inp, ccs = ws.ensure_fy1(m)
    if inp is None:
        return {"available": False, "message": m.forecast_msg}
    s = m.settings
    have_hc, have_vol = ws.headcount is not None, ws.volume is not None
    sc_name = ws.active_scenario
    a = ws.scenarios[sc_name].assumptions
    res = BB.run_build(inp, a, ws.driver_grid)
    L = res.lines
    fy1_year = m.fy_start.year + 1
    labels = export.month_labels(s.fy_start_month, fy1_year)
    growth = P.derived_growth(m)
    rates = inp.rates.set_index(V.KEY)
    g = ws.driver_grid.copy()
    g["derived"] = [_hint(r, rates) for _, r in g.iterrows()]
    g["esc_pct"] = g["esc_pct"] * 100
    g["step_pct"] = g["step_pct"] * 100
    g["key"] = g["entity"] + "|" + g["cost_centre"] + "|" + g["gl_code"]
    # per-line guardrail flag shown beside every line
    Lf = L.copy()
    Lf["flag"] = ""
    big = Lf["growth_vs_fye_pct"].abs() > BB.GUARDRAIL_PCT
    Lf.loc[big, "flag"] = "Growth above " + f"{BB.GUARDRAIL_PCT:.0%}"
    Lf.loc[(Lf["driver"] == D.Driver.ZERO_BASED.value) & (~Lf["filled"]), "flag"] = "Unfilled"
    Lf.loc[(Lf["driver"] == D.Driver.MANUAL.value) & (~Lf["filled"]), "flag"] = "No value"
    Lf.loc[Lf["fy1_annual"] < 0, "flag"] = "Negative"
    mon = res.monthly.merge(L[V.KEY + ["gl_name", "fy1_annual"]], on=V.KEY)
    mon = mon.rename(columns=dict(zip(BB.MONTH_COLS, labels)))
    cmp = S.compare(inp, ws.scenarios, ws.driver_grid)
    tot = BB.rollup_build(L, []).iloc[0]
    rev = BB.rollup_build(L[L["account_group"] == "Revenue"], [])
    rt = inp.rates.merge(inp.fye[V.KEY + ["gl_name", "account_group"]], on=V.KEY)
    rt = rt[rt["account_group"] != "Revenue"]
    cph = pd.to_numeric(inp.rates["cost_per_head"], errors="coerce").dropna()
    cpu = pd.to_numeric(inp.rates["cost_per_unit"], errors="coerce").dropna()
    hint = {"inflation": growth["other_cost"], "salary": growth["payroll"], "revenue": growth["revenue"],
            "cost_per_head": float(cph.median()) if len(cph) else None, "cost_per_unit": float(cpu.median()) if len(cpu) else None}
    avg_cy = D.heads_avg_ytd(ws.headcount, m.fy_start, s.period) if have_hc else {}
    heads = [{"cost_centre": c, "opening": a.heads_open.get(c, 0.0), "cy_avg": avg_cy.get(c), "add": a.heads_add.get(c, [0.0] * 12),
              "attr": a.heads_attr.get(c, [0.0] * 12)} for c in ccs]
    cc_ov = [{"cost_centre": c, **{k: (a.cc_overrides.get(c, {}).get(k) * 100 if k in a.cc_overrides.get(c, {}) else None) for k in D.GLOBAL_RATES}} for c in ccs]
    levels = {"Account group": ["account_group"], "Cost centre": ["cost_centre"], "GL line": ["cost_centre", "gl_code", "gl_name", "account_group"], "Total": []}
    review = {k: recs(BB.rollup_build(L, by)) for k, by in levels.items()}
    gr = [{"code": x["code"], "message": x["message"], "rows": recs(x["rows"], ["cost_centre", "gl_code", "gl_name", "driver", "cy_fye", "fy1_annual", "growth_vs_fye_pct"])[:60]}
          for x in BB.guardrails(L)]
    return {"available": True, "fy1_label": f"{MONTHS[s.fy_start_month - 1]}-{str(fy1_year)[2:]} to {MONTHS[(s.fy_start_month - 2) % 12]}-{str(fy1_year + (0 if s.fy_start_month == 1 else 1))[2:]}",
            "scenarios": list(ws.scenarios), "active": sc_name, "month_labels": labels,
            "assumptions": {"inflation": a.inflation * 100, "salary_increment": a.salary_increment * 100, "revenue_growth": a.revenue_growth * 100,
                            "volume_growth": a.volume_growth * 100, "fx_rate_base": a.fx_rate_base, "fx_rate_new": a.fx_rate_new},
            "hint": hint, "have_headcount": have_hc, "have_volume": have_vol, "heads": heads, "cc_overrides": cc_ov, "global_rates": list(D.GLOBAL_RATES),
            "drivers": [d.value for d in D.available_drivers(have_hc, have_vol)], "driver_help": {d.value: t for d, t in D.DRIVER_HELP.items()},
            "grid": recs(g, ["key", "cost_centre", "gl_code", "gl_name", "account_group", "driver", "derived", "esc_pct", "step_month", "step_pct", "manual_value", "fx_exposed"]),
            "lines": recs(Lf, ["key", "cost_centre", "gl_code", "gl_name", "account_group", "driver", "ly_actual", "cy_budget", "cy_fye", "fy1_annual",
                               "growth_vs_fye_abs", "growth_vs_fye_pct", "filled", "no_seasonality_basis", "formula", "flag"]),
            "monthly": recs(mon, ["cost_centre", "gl_code", "gl_name", *labels, "fy1_annual"]), "warnings": list(res.warnings),
            "review": review, "guardrails": gr, "scenario_cmp": recs(cmp),
            "total": {"fy1": num(tot["fy1_annual"]), "cy_fye": num(tot["cy_fye"]), "growth": num(tot["growth_vs_fye_pct"]), "basis": tot["basis"],
                      "revenue_growth": num(rev.iloc[0]["growth_vs_fye_pct"]) if len(rev) else None},
            "rates": recs(rt, ["cost_centre", "gl_code", "gl_name", "base_pct_of_revenue", "cost_per_unit", "cost_per_head"])}


def set_assumptions(ws: Workspace, body: dict) -> None:
    """Apply percent inputs from the browser to the active scenario."""
    sc = ws.scenarios[body.get("scenario") or ws.active_scenario]
    a = sc.assumptions
    kw: dict = {}
    for k in ("inflation", "salary_increment", "revenue_growth", "volume_growth"):
        if body.get(k) is not None:
            kw[k] = round(float(body[k]) / 100.0, 6)
    for k in ("fx_rate_base", "fx_rate_new"):
        if body.get(k) is not None:
            kw[k] = float(body[k])
    if "cc_overrides" in body:
        co = {}
        for c, d in (body["cc_overrides"] or {}).items():
            vals = {k: float(v) / 100.0 for k, v in (d or {}).items() if v not in (None, "")}
            if vals:
                co[c] = vals
        kw["cc_overrides"] = co
    for k in ("heads_open", "heads_add", "heads_attr"):
        if k in body:
            kw[k] = body[k]
    ws.scenarios[sc.name] = S.Scenario(sc.name, a.with_(**kw), sc.driver_grid, sc.notes)


def set_grid(ws: Workspace, rows: list[dict]) -> None:
    g = ws.driver_grid.copy()
    idx = {f"{r.entity}|{r.cost_centre}|{r.gl_code}": i for i, r in enumerate(g.itertuples())}
    for r in rows:
        i = idx.get(r.get("key", ""))
        if i is None:
            continue
        if r.get("driver"):
            g.at[g.index[i], "driver"] = r["driver"]
        for col, scale in (("esc_pct", 0.01), ("step_pct", 0.01), ("manual_value", 1.0)):
            if col in r:
                v = r[col]
                g.at[g.index[i], col] = np.nan if v in (None, "") else float(v) * scale
        if r.get("step_month") not in (None, ""):
            g.at[g.index[i], "step_month"] = int(r["step_month"])
        if "fx_exposed" in r:
            g.at[g.index[i], "fx_exposed"] = bool(r["fx_exposed"])
    ws.driver_grid = g[BB.GRID_COLS].reset_index(drop=True)


# ------------------------------------------------------------------------------------------ ask
def qa_ctx(ws: Workspace, m: P.Model, unit: str) -> QC.QACtx:
    inp, _ = ws.ensure_fy1(m)
    a = ws.scenarios[ws.active_scenario].assumptions if inp is not None else None
    res = BB.run_build(inp, a, ws.driver_grid) if inp is not None else None
    return QC.QACtx(m, text_mode(unit), inp, a, ws.driver_grid, res)


EXAMPLES = ["What is IT's actual vs budget in September?", "How is Plant-A doing this month?", "Top 3 cost lines by overspend", "Compare Plant-A and Plant-B",
            "Trend of Raw Materials by month", "Why is IT over budget?", "What is the full-year forecast for Plant-B?", "What is next year's budget for IT?",
            "Is the audit clean?", "How is materiality calculated?"]


def library() -> list[dict]:
    out = [{"theme": th, "questions": [{"qid": q.qid, "label": q.label} for q in qs]} for th, qs in QC.themes().items()]
    out.append({"theme": "Ask in your own words", "questions": [{"qid": "", "label": x, "text": x} for x in EXAMPLES]})
    return out


def result_json(res: QC.QAResult, i: int) -> dict:
    t = res.table if isinstance(res.table, pd.DataFrame) else pd.DataFrame()
    cols = set(t.columns)
    open_tab = "gl" if "gl_code" in cols else "cc" if "cost_centre" in cols else "fy1" if "fy1_annual" in cols else "forecast" if "fye" in cols else None
    chart = None
    if res.chart is not None:
        try:
            chart = json.loads(res.chart.to_json())
        except Exception:  # noqa: BLE001 - a chart that cannot serialise should not hide the answer
            chart = None
    return {"i": i, "question": res.question, "text": res.text, "label": res.label, "verified": res.verified, "filters": res.filters,
            "check": res.check, "qid": res.qid, "columns": list(t.columns), "rows": recs(t.head(200)), "chart": chart, "open_tab": open_tab}


def run_question(ws: Workspace, m: P.Model, unit: str, qid: str | None, text: str | None, key: str | None, llm=None) -> QC.QAResult:
    ctx = qa_ctx(ws, m, unit)
    if qid:
        res = QC.answer(ctx, QC.BY_ID[qid])
    else:
        from difflib import SequenceMatcher

        from . import qa_engine as QE

        q, score = QC.route(text or "")
        near = q is not None and SequenceMatcher(None, QE._n(text or ""), QE._n(q.label)).ratio() >= 0.72   # (almost) the exact curated question
        res = None if near else QE.answer(ws, ctx, text or "")   # engine understands scope, period and intent; no key needed
        if near or (res is None and q is not None):
            res = QC.answer(ctx, q)
            res.question = text or res.question
        elif res is None:
            res = QL.answer_free_form(ctx, text or "", key, llm) if (key or llm) else QE._help(QE.Engine(ws, ctx), text or "")
            if not (key or llm):
                res.text = "I could not map that to a figure in the data. " + res.text
    ws.chat.append(res)
    return res


# ------------------------------------------------------------------------------------------ audit
def v_audit(ws: Workspace, m: P.Model) -> dict:
    from . import audit as A

    rows = A.run_controls(ws, m)
    return {"controls": rows, "summary": A.summarise(rows),
            "files": A.fingerprints(ws), "settings": audit_settings(ws, m), "log": ws.activity(300)}


def audit_settings(ws: Workspace, m: P.Model) -> list[dict]:
    s = m.settings
    items = [("Period", f"{s.period:%b %Y}"), ("Fiscal year starts in month", s.fy_start_month), ("Materiality: rupees", s.abs_threshold),
             ("Materiality: percent", f"{s.pct_threshold:.0%}"), ("Forecast method", s.method), ("Run-rate look-back (months)", s.n_lookback),
             ("Entities", ", ".join(s.entities) or "all"), ("Cost centres", ", ".join(s.cost_centres) or "all"), ("Account groups", ", ".join(s.groups) or "all"),
             ("Manual overrides", len(ws.overrides)), ("FY+1 scenario", ws.active_scenario)]
    return [{"name": a, "value": str(b)} for a, b in items]


def audit_workbook(ws: Workspace, m: P.Model) -> bytes:
    v = v_audit(ws, m)
    ctl = pd.DataFrame(v["controls"])[["id", "area", "check", "how", "expected", "actual", "diff", "status"]]
    ctl.columns = ["Control", "Area", "What is checked", "How the expected value was obtained", "Independent value", "Value in the app", "Difference", "Result"]
    files = pd.DataFrame(v["files"])
    log = pd.DataFrame([{"Time": e["ts"], "Event": e["event"], "Detail": "; ".join(f"{k}={x}" for k, x in e["detail"].items() if x is not None)} for e in v["log"]])
    sm = v["summary"]
    summ = pd.DataFrame([{"item": "Checks passed", "value": sm["passed"]}, {"item": "Checks failed", "value": sm["failed"]},
                         {"item": "Information only", "value": sm["info"]}, {"item": "Run at", "value": sm["run_at"]}]
                        + [{"item": d["name"], "value": d["value"]} for d in v["settings"]])
    return export.to_xlsx({"Summary": summ, "Controls": ctl, "Input files": files, "Activity log": log}, False,
                          {"Summary": "Independent re-computation of the headline numbers from the accepted ledger rows."})


# ------------------------------------------------------------------------------------------ data quality
def v_dq(ws: Workspace, m: P.Model) -> dict:
    reps = []
    for kind, rep in ws.reports.items():
        reps.append({"kind": kind, "label": KINDS[kind][0], "rows_in": rep.rows_in, "accepted": rep.n_accepted, "rejected": rep.n_rejected,
                     "warnings": list(rep.warnings), "rejected_rows": recs(rep.rejected.head(200))})
    dq = P.data_quality(ws.budget, ws.actual, ws.ly, m)
    libs = {}
    for lib in ("pandas", "numpy", "plotly", "fastapi", "uvicorn", "openpyxl", "XlsxWriter", "pydantic", "anthropic"):
        try:
            libs[lib] = md.version(lib)
        except md.PackageNotFoundError:
            libs[lib] = None
    dups = [w for rep in ws.reports.values() for w in rep.warnings if "duplicate" in w]
    return {"reports": reps, "presence": recs(dq["presence"]), "zero_budget": recs(dq["zero_budget"].drop(columns=["entity"])),
            "no_seasonality": recs(dq["no_seasonality"].drop(columns=["entity"], errors="ignore")), "duplicates": dups, "ly_cov": ly_coverage(ws), "libs": libs, "notes": m.notes}


# ------------------------------------------------------------------------------------------ exports
def workbook_all(ws: Workspace, m: P.Model) -> bytes:
    sheets: dict[str, pd.DataFrame] = {}
    for mode in ("YTD", "MTD"):
        tot = m.rollup("total", mode)
        sheets[f"Summary {mode}"] = tot.drop(columns=["fav_sign_row", "ly_available"], errors="ignore")
        sheets[f"Cost centre {mode}"] = m.rollup("cost_centre", mode).drop(columns=["fav_sign_row", "ly_available"], errors="ignore")
        sheets[f"GL {mode}"] = (m.ytd if mode == "YTD" else m.mtd).drop(columns=["fav_sign_row", "ly_available"], errors="ignore")
    if m.fye_f is not None:
        sheets["Forecast by line"] = m.fye_f
        sheets["Forecast by cost centre"] = F.rollup_fye(m.fye_f, ["cost_centre"])
    titles = {"Summary YTD": f"{m.settings.filter_text()}. {SIGN_RULE_TEXT}"}
    return export.to_xlsx(sheets, False, titles)


def forecast_wb(m: P.Model) -> bytes:
    return export.forecast_workbook(m.fye_f, {"group": F.rollup_fye(m.fye_f, ["account_group"]), "cost centre": F.rollup_fye(m.fye_f, ["cost_centre"])},
                                    m.backtest, m.settings.method, False)


def fy1_wb(ws: Workspace, m: P.Model) -> bytes:
    inp, _ = ws.ensure_fy1(m)
    a = ws.scenarios[ws.active_scenario].assumptions
    res = BB.run_build(inp, a, ws.driver_grid)
    cmp = S.compare(inp, ws.scenarios, ws.driver_grid)
    at = pd.DataFrame({"assumption": ["Scenario", "General inflation", "Salary increment", "Revenue growth", "Volume growth", "FX base", "FX FY+1"],
                       "value": [ws.active_scenario, a.inflation, a.salary_increment, a.revenue_growth, a.volume_growth, a.fx_rate_base, a.fx_rate_new]})
    return export.fy1_workbook(res, ws.driver_grid, inp.rates, at, cmp, m.settings.fy_start_month, m.fy_start.year + 1, False)


__all__ = ["dc_replace"]
