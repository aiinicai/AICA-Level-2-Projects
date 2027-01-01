"""Decision-support extras for the Executive Summary: monthly trend, cost-centre x month heat map, account-group mix,
persistent-adverse watch-list and a short list of rule-based 'needs attention' points.

Everything is computed from the model's tables. The wording states size, persistence and thresholds only; it never
asserts a cause. Amounts in text use the same formatter as the rest of the app."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import forecast as F
from . import variance as V
from .format import fmt_amount


def _fy_months(m: object) -> pd.DataFrame:
    s = m.settings
    fy0 = V.fiscal_year_start(s.period, s.fy_start_month)
    d = m.monthly[(m.monthly["period"] >= fy0) & (m.monthly["period"] <= s.period)]
    if s.entities:
        d = d[d["entity"].isin(s.entities)]
    if s.cost_centres:
        d = d[d["cost_centre"].isin(s.cost_centres)]
    if s.groups:
        d = d[d["account_group"].isin(s.groups)]
    return d.copy()


def _num(x: float | None) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def build(ws: object, m: object, net: bool, mode: str, view: dict, methods: list[dict] | None = None) -> dict:
    amt = lambda v, d=1: fmt_amount(v, mode, d)  # noqa: E731
    sub = _fy_months(m)
    if sub.empty:
        return {"trend": [], "heat": {"months": [], "rows": []}, "mix": [], "watch": [], "insights": []}
    sg = sub["fav_sign"] if net else 1
    sub["b_"], sub["a_"] = sub["budget"].fillna(0) * sg, sub["actual"].fillna(0) * sg
    sub["l_"] = sub["ly_actual"].fillna(0) * sg
    sub["imp_"] = sub["fav_sign"] * (sub["actual"].fillna(0) - sub["budget"].fillna(0))
    ms = sub.groupby("period")[["b_", "a_", "l_", "imp_"]].sum().sort_index()
    trend = [{"label": f"{p:%b}", "budget": float(r.b_), "actual": float(r.a_), "ly_actual": float(r.l_) if m.has_ly else None, "impact": float(r.imp_)} for p, r in ms.iterrows()]

    hm = sub.groupby(["cost_centre", "period"])["imp_"].sum().unstack("period").fillna(0.0)
    hm = hm.loc[hm.sum(axis=1).sort_values().index]
    heat = {"months": [f"{p:%b}" for p in hm.columns],
            "rows": [{"cost_centre": c, "values": [float(v) for v in r.to_numpy()], "total": float(r.sum()),
                      "adverse_months": int((r < -1).sum())} for c, r in hm.iterrows()]}

    mix = m.rollup("account_group", "YTD")
    mix_rows = [{"label": r.account_group, "budget": abs(float(r.budget)), "actual": abs(float(r.actual)), "ly_actual": abs(float(r.ly_actual)) if m.has_ly and pd.notna(r.ly_actual) else None,
                 "fav_impact": float(r.fav_impact), "direction": r.direction} for r in mix.itertuples()]

    y = m.ytd
    wl = y[y["persistent_adverse"]].sort_values("fav_impact").head(8)
    watch = [{"entity": r.entity, "cost_centre": r.cost_centre, "gl_code": r.gl_code, "gl_name": r.gl_name, "budget": float(r.budget), "actual": float(r.actual),
              "ly_actual": _num(r.ly_actual), "variance_abs": float(r.variance_abs), "variance_pct": _num(r.variance_pct), "direction": r.direction,
              "run_months": int(r.run_months), "material": bool(r.material), "fav_impact": float(r.fav_impact)} for r in wl.itertuples()]

    ins: list[dict] = []
    add = lambda lvl, title, text, tab=None: ins.append({"level": lvl, "title": title, "text": text, "tab": tab})  # noqa: E731

    # 1 outlook
    fye_rows = None
    if m.fye_f is not None:
        t = F.rollup_fye(m.fye_f, []).iloc[0]
        gap, pct = float(t["fye_vs_budget_abs"]), _num(t["fye_vs_budget_pct"])
        good = t["direction"] == "Favourable"
        bad = t["direction"] == "Adverse"
        word = ("above" if gap > 0 else "below") + " budget"
        add("good" if good else "risk" if bad else "info", "Full-year outlook",
            f"The {m.settings.method} estimate ends the year {amt(abs(gap))} {word}" + (f" ({pct * 100:+.1f}%)" if pct is not None else "") + f" at {amt(t['fye'])}.", "forecast")
        # range across methods (from the forecast tab's own method table)
        rng = [(r["method"], float(r["fye"]), float(r["fye_vs_budget_abs"])) for r in (methods or []) if r.get("fye") is not None]
        if len(rng) > 1:
            fy_lo, fy_hi = min(r[1] for r in rng), max(r[1] for r in rng)
            same = all(r[2] > 0 for r in rng) or all(r[2] < 0 for r in rng)
            add("info" if same else "warn", "Forecast confidence",
                f"Methods put the year between {amt(fy_lo)} and {amt(fy_hi)} (a {amt(fy_hi - fy_lo)} spread). " +
                ("All of them point the same way against budget, so the direction is robust and only the size is uncertain." if same else "They disagree on whether the year lands above or below budget, so treat the direction as uncertain."), "forecast")
    # 2 momentum
    if len(ms) >= 2:
        s_ = np.sign(ms["imp_"].to_numpy())
        last = s_[-1]
        run = 1
        for v in s_[-2::-1]:
            if v == last:
                run += 1
            else:
                break
        if last != 0 and run >= 2:
            lvl = "good" if last > 0 else "warn"
            add(lvl, "Momentum", f"{'Ahead of' if last > 0 else 'Behind'} budget for {run} months running; the latest month is {amt(abs(ms['imp_'].iloc[-1]))} {'favourable' if last > 0 else 'adverse'}.", "trend")
        elif last < 0:
            add("warn", "Latest month", f"The latest month is {amt(abs(ms['imp_'].iloc[-1]))} adverse after {int((s_ >= 0).sum())} non-adverse month(s).", "trend")
    # 3 concentration
    par = V.add_pareto(y)
    tot_adv = float(par["adverse_amt"].sum())
    if tot_adv > 0:
        top = par[par["pareto_rank"].notna()].sort_values("pareto_rank").head(3)
        share = float(top["adverse_amt"].sum() / tot_adv)
        add("warn" if share > 0.6 else "info", "Overspend is concentrated",
            f"Three lines ({', '.join(top['gl_name'] + ' ' + top['cost_centre'])}) make up {share * 100:.0f}% of the {amt(tot_adv)} adverse variance. Reviewing them covers most of the problem.", "gl")
    # 4 persistent
    if len(watch):
        tot = sum(abs(w["fav_impact"]) for w in watch)
        add("risk", "Persistent adverse lines", f"{int(y['persistent_adverse'].sum())} line(s) have been adverse for three months or more, costing {amt(tot)} year to date. They are unlikely to self-correct; each needs an owner and a decision.", "gl")
    # 5 worst cost centre
    cc = m.rollup("cost_centre", "YTD")
    adv = cc[cc["fav_impact"] < 0].sort_values("fav_impact")
    if len(adv):
        w = adv.iloc[0]
        add("risk" if w["direction"] == "Adverse" else "info", f"Largest adverse cost centre: {w['cost_centre']}", f"{amt(abs(w['fav_impact']))} adverse year to date, {abs(w['fav_impact']) / abs(adv['fav_impact']).sum() * 100:.0f}% of all adverse cost-centre impact.", "cc")
    # 6 margin
    g = m.rollup("account_group", "YTD")
    rev, cost = g[g["account_group"] == "Revenue"], g[g["account_group"] != "Revenue"]
    if len(rev) and len(cost) and float(rev["actual"].iloc[0]) and float(rev["budget"].iloc[0]):
        mb, ma = 1 - float(cost["budget"].sum()) / float(rev["budget"].iloc[0]), 1 - float(cost["actual"].sum()) / float(rev["actual"].iloc[0])
        add("good" if ma >= mb else "warn", "Margin", f"Net margin is {ma * 100:.1f}% of revenue against {mb * 100:.1f}% budgeted ({(ma - mb) * 100:+.1f} points).", "summary")
    # 7 costs vs revenue growth (needs LY)
    if m.has_ly:
        cg, rg = view.get("yoy_cost"), view.get("yoy_rev")
        if cg is not None and rg is not None and not (pd.isna(cg) or pd.isna(rg)):
            add("warn" if cg > rg else "good", "Costs vs revenue growth", f"Costs are up {cg * 100:.1f}% on last year against revenue {rg * 100:+.1f}%. " + ("Costs are growing faster than revenue." if cg > rg else "Revenue is growing faster than costs."), "trend")
    # 8 unbudgeted spend
    nb = y[(y["budget"].fillna(0) == 0) & (y["actual"].fillna(0) != 0)]
    if len(nb):
        add("warn", "Spend with no budget", f"{len(nb)} line(s) carry {amt(float(nb['actual'].abs().sum()))} of actuals with no budget (e.g. {nb.iloc[0]['gl_name']}, {nb.iloc[0]['cost_centre']}). Approve cover or reclassify.", "dq")
    order = {"risk": 0, "warn": 1, "good": 2, "info": 3}
    ins.sort(key=lambda i: order[i["level"]])
    return {"trend": trend, "heat": heat, "mix": mix_rows, "watch": watch, "insights": ins[:8]}
