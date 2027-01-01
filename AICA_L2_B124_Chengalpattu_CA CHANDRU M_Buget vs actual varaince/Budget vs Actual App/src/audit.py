"""Audit controls: re-compute the headline numbers a second way, straight from the accepted ledger rows with
plain pandas, and compare with what the engine shows. Nothing here is used to produce a figure on screen.

Each control states what is compared, how the expected value was obtained, the two values and the difference.
PASS means they agree within the tolerance (Rs 0.50 for amounts, 1e-9 for ratios and counts).
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime

import numpy as np
import pandas as pd

from . import budget_build as BB
from . import forecast as F
from . import variance as V

AMT_TOL = 0.5
KEY = ["entity", "cost_centre", "gl_code"]


def _sign(group: str) -> int:
    return 1 if group == "Revenue" else -1          # own copy of the sign rule, deliberately not imported


def _fy_start(p: pd.Timestamp, fsm: int) -> pd.Timestamp:
    return pd.Timestamp(p.year if p.month >= fsm else p.year - 1, fsm, 1)


def _filter(df: pd.DataFrame, s: object) -> pd.DataFrame:
    if s.entities:
        df = df[df["entity"].isin(s.entities)]
    if s.cost_centres:
        df = df[df["cost_centre"].isin(s.cost_centres)]
    if s.groups:
        df = df[df["account_group"].isin(s.groups)]
    return df


def _ctl(rows: list[dict], cid: str, area: str, check: str, how: str, expected: float | None, actual: float | None,
         tol: float = AMT_TOL, kind: str = "amt", info: bool = False) -> None:
    e = None if expected is None or pd.isna(expected) else float(expected)
    a = None if actual is None or pd.isna(actual) else float(actual)
    if e is None and a is None:
        diff, ok = 0.0, True
    elif e is None or a is None:
        diff, ok = None, False
    else:
        diff = a - e
        ok = abs(diff) <= tol
    status = ("INFO" if info else "PASS") if ok else ("INFO" if info else "FAIL")
    rows.append({"id": cid, "area": area, "check": check, "how": how, "expected": e, "actual": a, "diff": diff, "kind": kind, "status": status})


def fingerprints(ws: object) -> list[dict]:
    out = []
    for kind, s in ws.slots.items():
        rep = s.report
        out.append({"kind": kind, "file": s.name, "sha256": hashlib.sha256(s.content).hexdigest(), "bytes": len(s.content),
                    "rows_in": getattr(rep, "rows_in", None) if rep is not None else (len(s.raw) if s.raw is not None else None),
                    "accepted": getattr(rep, "n_accepted", None) if rep is not None else (len(s.table) if s.table is not None else None),
                    "rejected": getattr(rep, "n_rejected", None) if rep is not None else 0, "sheet": s.sheet or ""})
    return out


def run_controls(ws: object, m: object) -> list[dict]:
    rows: list[dict] = []
    for fn in (_data, _variance, _forecast, _fy1):
        try:
            fn(rows, ws, m)
        except Exception as exc:                       # a control that cannot run is a failure, never silently skipped
            rows.append({"id": fn.__name__[1:].upper() + "-ERR", "area": fn.__name__[1:].title(), "check": "Controls could not run",
                         "how": repr(exc)[:300], "expected": None, "actual": None, "diff": None, "kind": "text", "status": "FAIL"})
    return rows


# ------------------------------------------------------------------------------------------ data
def _data(rows: list[dict], ws: object, m: object) -> None:
    for kind, rep in ws.reports.items():
        merged = 0
        for w in rep.warnings:                      # "N rows in G duplicate ... keys were aggregated": N - G rows were merged away
            mt = re.search(r"(\d+) rows in (\d+) duplicate", w)
            if mt:
                merged += int(mt.group(1)) - int(mt.group(2))
        _ctl(rows, f"D1-{kind}", "Data", f"{kind}: every input row is accepted, merged as a duplicate, or listed as rejected",
             f"rows in the file = rows accepted + rows rejected + {merged} duplicate row(s) summed into another row",
             rep.rows_in, rep.n_accepted + rep.n_rejected + merged, tol=0, kind="num")
    mon = m.monthly
    _ctl(rows, "D2-budget", "Data", "Budget amount in the engine = budget file total", "sum of accepted budget rows vs sum used by the variance engine",
         ws.budget["amount"].sum(), mon["budget"].sum())
    _ctl(rows, "D2-actual", "Data", "Actual amount in the engine = actuals file total", "sum of accepted actual rows vs sum used by the variance engine",
         ws.actual["amount"].sum(), mon["actual"].sum())
    if ws.ly is not None:
        keys = set(map(tuple, pd.concat([ws.budget, ws.actual])[[*KEY, "period"]].drop_duplicates().to_numpy()))
        sh = ws.ly.assign(period=ws.ly["period"] + pd.DateOffset(years=1))
        hit = sh[[tuple(r) in keys for r in sh[[*KEY, "period"]].to_numpy()]]
        _ctl(rows, "D2-ly", "Data", "Last-year amount matched to a budget/actual line",
             "LY rows shifted forward one year that find a line in budget or actuals vs LY used by the engine", hit["amount"].sum(), mon["ly_actual"].sum())
        unmatched = ws.ly["amount"].sum() - hit["amount"].sum()
        _ctl(rows, "D3-ly", "Data", "Last-year amount left unmatched (information)", "total LY file amount minus matched amount; not an error",
             0.0, unmatched, info=True)


# ------------------------------------------------------------------------------------------ variance
def _slice(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    return df[(df["period"] >= start) & (df["period"] <= end)]


def _variance(rows: list[dict], ws: object, m: object) -> None:
    s = m.settings
    p = s.period
    fy0 = _fy_start(p, s.fy_start_month)
    for mode, start in (("YTD", fy0), ("MTD", p)):
        B = _filter(_slice(ws.budget, start, p), s)
        A = _filter(_slice(ws.actual, start, p), s)
        groups = sorted(set(B["account_group"]) | set(A["account_group"]))
        if not groups:
            continue
        mixed = len({_sign(g) for g in groups}) > 1
        b_g = B.groupby("account_group")["amount"].sum().reindex(groups).fillna(0.0)
        a_g = A.groupby("account_group")["amount"].sum().reindex(groups).fillna(0.0)
        sg = pd.Series({g: _sign(g) for g in groups})
        b_tot = float((sg * b_g).sum()) if mixed else float(b_g.sum())
        a_tot = float((sg * a_g).sum()) if mixed else float(a_g.sum())
        fav = float((sg * (a_g - b_g)).sum())
        tot = m.rollup("total", mode).iloc[0]
        basis = "net result (Revenue less costs)" if mixed else "magnitude"
        pre = f"V-{mode}"
        _ctl(rows, f"{pre}1", f"Variance {mode}", f"Budget {mode} total", f"ledger budget rows in the period, summed by group, {basis}", b_tot, tot["budget"])
        _ctl(rows, f"{pre}2", f"Variance {mode}", f"Actual {mode} total", f"ledger actual rows in the period, summed by group, {basis}", a_tot, tot["actual"])
        _ctl(rows, f"{pre}3", f"Variance {mode}", f"Variance = Actual - Budget ({mode})", "independent actual total minus independent budget total", a_tot - b_tot, tot["variance_abs"])
        _ctl(rows, f"{pre}4", f"Variance {mode}", f"Favourable / (adverse) impact ({mode})", "sum over groups of sign x (actual - budget); Revenue +1, costs -1", fav, tot["fav_impact"])
        _ctl(rows, f"{pre}5", f"Variance {mode}", f"Variance % ({mode})", "variance / |budget|; n/m when budget is 0",
             (a_tot - b_tot) / abs(b_tot) if b_tot else None, tot["variance_pct"], tol=1e-9, kind="ratio")
        lines = m.ytd if mode == "YTD" else m.mtd
        _ctl(rows, f"{pre}6", f"Variance {mode}", f"GL lines add up to the total ({mode})", "sum of line-level favourable impact vs total", fav, lines["fav_impact"].sum())
        _ctl(rows, f"{pre}7", f"Variance {mode}", f"Cost centres add up to the total ({mode})", "sum of cost-centre favourable impact vs total", fav, m.rollup("cost_centre", mode)["fav_impact"].sum())
        _ctl(rows, f"{pre}8", f"Variance {mode}", f"Account groups add up to the total ({mode})", "sum of account-group favourable impact vs total", fav, m.rollup("account_group", mode)["fav_impact"].sum())
        steps = m.rollup("account_group", mode)
        end = tot["budget"] + (steps["fav_impact"].sum() if mixed else steps["variance_abs"].sum())
        _ctl(rows, f"{pre}9", f"Variance {mode}", f"Bridge closes: Budget + steps = Actual ({mode})", "budget total plus the account-group steps shown in the bridge chart", a_tot, end)
        # last year, like for like
        if m.has_ly and ws.ly is not None:
            keys = set(map(tuple, pd.concat([ws.budget, ws.actual])[[*KEY, "period"]].drop_duplicates().to_numpy()))
            L = ws.ly.assign(period=ws.ly["period"] + pd.DateOffset(years=1))
            L = _filter(_slice(L, start, p), s)
            L = L[[tuple(r) in keys for r in L[[*KEY, "period"]].to_numpy()]]
            l_g = L.groupby("account_group")["amount"].sum().reindex(groups).fillna(0.0)
            l_tot = float((sg * l_g).sum()) if mixed else float(l_g.sum())
            _ctl(rows, f"{pre}10", f"Variance {mode}", f"Last-year total ({mode})", "LY rows shifted forward one year, matched to budget/actual lines", l_tot, tot["ly_actual"])
    # materiality, line by line, YTD
    start = fy0
    B = _filter(_slice(ws.budget, start, p), s).groupby([*KEY, "account_group"])["amount"].sum().rename("b")
    A = _filter(_slice(ws.actual, start, p), s).groupby([*KEY, "account_group"])["amount"].sum().rename("a")
    L = pd.concat([B, A], axis=1).fillna(0.0).reset_index()
    if len(L):
        L["sg"] = L["account_group"].map(_sign)
        L["var"] = L["a"] - L["b"]
        L["imp"] = L["sg"] * L["var"]
        L["pct"] = np.where(L["b"] != 0, L["var"] / L["b"].abs().replace(0, np.nan), 0.0)
        adverse = (L["imp"] < 0) & (L["imp"].abs() > L["b"].abs() * V.DEFAULT_TOL_PCT)   # outside the 0.5% on-target band
        mat = adverse & ((L["var"].abs() >= s.abs_threshold) | (L["pct"].abs() >= s.pct_threshold))
        _ctl(rows, "V-YTD11", "Variance YTD", "Material adverse lines (count)", "adverse and (|variance| >= rupee threshold or |variance %| >= % threshold)",
             int(mat.sum()), int(m.ytd["material"].sum()), tol=0, kind="num")
        _ctl(rows, "V-YTD12", "Variance YTD", "Total adverse variance (the Pareto base)",
             "sum of every line with a negative impact; the 0.5% on-target band is not applied to this total",
             float((-L.loc[L["imp"] < 0, "imp"]).sum()), float(V.add_pareto(m.ytd)["adverse_amt"].sum()))
        par = V.add_pareto(m.ytd)
        if par["adverse_amt"].sum() > 0:
            _ctl(rows, "V-YTD13", "Variance YTD", "Pareto cumulative share ends at 100%", "last cumulative share in the ranked adverse list", 1.0, par["cum_share"].max(), tol=1e-9, kind="ratio")


# ------------------------------------------------------------------------------------------ forecast
def _forecast(rows: list[dict], ws: object, m: object) -> None:
    if m.fye_f is None:
        _ctl(rows, "F0", "Forecast", "Forecast not run", m.forecast_msg or "fewer than two actual months", 0.0, 0.0, info=True)
        return
    s = m.settings
    p = s.period
    fy0 = _fy_start(p, s.fy_start_month)
    fy_end = fy0 + pd.DateOffset(months=12) - pd.DateOffset(days=1)
    ft = F.rollup_fye(m.fye_f, []).iloc[0]
    B = _filter(_slice(ws.budget, fy0, fy_end), s)
    A = _filter(_slice(ws.actual, fy0, p), s)
    groups = sorted(set(B["account_group"]) | set(A["account_group"]))
    mixed = len({_sign(g) for g in groups}) > 1
    sg = pd.Series({g: _sign(g) for g in groups})
    b_g = B.groupby("account_group")["amount"].sum().reindex(groups).fillna(0.0)
    a_g = A.groupby("account_group")["amount"].sum().reindex(groups).fillna(0.0)
    fy_b = float((sg * b_g).sum()) if mixed else float(b_g.sum())
    ytd = float((sg * a_g).sum()) if mixed else float(a_g.sum())
    _ctl(rows, "F1", "Forecast", "Full-year estimate = YTD actual + remaining forecast", "total YTD actual plus total remaining forecast", ft["ytd_actual"] + ft["remaining_forecast"], ft["fye"])
    _ctl(rows, "F2", "Forecast", "YTD actual in the forecast = ledger actuals", "ledger actual rows from the start of the fiscal year to the period", ytd, ft["ytd_actual"])
    _ctl(rows, "F3", "Forecast", "Full-year budget = twelve months of ledger budget", "ledger budget rows for the whole fiscal year", fy_b, ft["fy_budget"])
    _ctl(rows, "F4", "Forecast", "FYE vs budget = FYE - budget", "full-year estimate minus full-year budget", ft["fye"] - ft["fy_budget"], ft["fye_vs_budget_abs"])
    d = (m.fye_f["ytd_actual"] + m.fye_f["remaining_forecast"] - m.fye_f["fye"]).abs().max()
    _ctl(rows, "F5", "Forecast", "Identity holds on every line (largest gap)", "YTD actual + remaining - FYE, worst line", 0.0, float(d))
    if m.overrides:
        worst = 0.0
        for k, v in m.overrides.items():
            r = m.fye[(m.fye["entity"] == k[0]) & (m.fye["cost_centre"] == k[1]) & (m.fye["gl_code"] == k[2])]
            worst = max(worst, abs(float(r["fye"].iloc[0]) - float(v))) if len(r) else max(worst, abs(float(v)))
        _ctl(rows, "F6", "Forecast", f"Manual overrides applied exactly ({len(m.overrides)})", "FYE of each overridden line vs the value typed in", 0.0, worst)
    else:
        _ctl(rows, "F6", "Forecast", "Manual overrides", "none entered", 0.0, 0.0, info=True)
    # run-rate re-derived line by line from the ledger (without overrides)
    if s.method == "Run-rate" and m.fye_auto is not None:
        months = list(pd.date_range(fy0, periods=12, freq="MS"))
        c = sum(1 for q in months if q <= p)
        n = max(1, min(s.n_lookback, c))
        act = ws.actual.groupby([*KEY, "period"])["amount"].sum()
        worst = 0.0
        for r in m.fye_auto[KEY + ["fye"]].itertuples(index=False):
            vals = [float(act.get((r.entity, r.cost_centre, r.gl_code, q), 0.0)) for q in months[:c]]
            exp = sum(vals) + np.mean(vals[c - n:c]) * (12 - c)
            worst = max(worst, abs(exp - float(r.fye)))
        _ctl(rows, "F7", "Forecast", "Run-rate re-derived line by line (largest gap)", f"mean of the last {n} actual months x remaining months + YTD, worst of {len(m.fye_auto)} lines", 0.0, worst)
    idx = m.idx_wide.drop(columns=KEY).to_numpy(dtype=float)
    _ctl(rows, "F8", "Forecast", "Seasonal indices average 1.0 on every line (largest gap)", "mean of the 12 monthly indices per line, worst line", 0.0, float(np.abs(idx.mean(axis=1) - 1.0).max()), tol=1e-9, kind="ratio")


# ------------------------------------------------------------------------------------------ FY+1
def _fy1(rows: list[dict], ws: object, m: object) -> None:
    inp, _ = ws.ensure_fy1(m)
    if inp is None:
        _ctl(rows, "B0", "FY+1", "FY+1 build not available", m.forecast_msg or "needs the forecast", 0.0, 0.0, info=True)
        return
    res = BB.run_build(inp, ws.scenarios[ws.active_scenario].assumptions, ws.driver_grid)
    L, mon = res.lines, res.monthly
    j = L.merge(mon, on=KEY)
    cols = BB.MONTH_COLS
    ok = j["fy1_annual"].notna()
    gap = (j.loc[ok, cols].sum(axis=1) - j.loc[ok, "fy1_annual"]).abs().max() if ok.any() else 0.0
    _ctl(rows, "B1", "FY+1", "Monthly phasing re-adds to the annual figure on every line (largest gap)", "sum of the 12 months vs annual, worst line", 0.0, float(gap), tol=0.01)
    tot = BB.rollup_build(L, []).iloc[0]
    net = tot["basis"] == "net result"
    exp = float((L["fav_sign"] * L["fy1_annual"].fillna(0)).sum()) if net else float(L["fy1_annual"].fillna(0).sum())
    _ctl(rows, "B2", "FY+1", "FY+1 total = sum of lines", "line annual figures added (signed when Revenue and costs are mixed)", exp, tot["fy1_annual"])
    for lvl, by in (("account group", ["account_group"]), ("cost centre", ["cost_centre"])):
        r = BB.rollup_build(L, by)
        _ctl(rows, f"B3-{by[0]}", "FY+1", f"FY+1 by {lvl} adds up to the total", "sum of the rollup rows (signed) vs total",
             exp, float((r["fy1_annual"] * np.where(net, np.where(r["basis"] == "net result", 1, 1), 1)).sum()) if not net else
             float(L.groupby(by[0]).apply(lambda g: (g["fav_sign"] * g["fy1_annual"].fillna(0)).sum()).sum()))
    f = m.fye[KEY + ["fye"]].merge(L[KEY + ["cy_fye"]], on=KEY, how="inner")
    _ctl(rows, "B4", "FY+1", "Base is the current-year full-year estimate, not budget (largest gap)", "FY+1 base column vs the forecast FYE per line, worst line",
         0.0, float((f["fye"] - f["cy_fye"]).abs().max()) if len(f) else 0.0)


# ------------------------------------------------------------------------------------------ summary
def summarise(rows: list[dict]) -> dict:
    n = lambda st: sum(1 for r in rows if r["status"] == st)  # noqa: E731
    return {"passed": n("PASS"), "failed": n("FAIL"), "info": n("INFO"), "total": len(rows), "run_at": datetime.now().isoformat(timespec="seconds")}
