"""In-year re-forecast, manual overrides and back-test. Pure functions.

Every output is an ESTIMATE; callers must display the method used.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .seasonality import index_matrix
from .variance import DEFAULT_TOL_PCT, KEY, classify, fiscal_months

METHODS = ["Run-rate", "Seasonal", "LY-growth", "Budget-remaining", "Blended"]
BASE_METHODS = METHODS[:4]
MIN_ACTUAL_MONTHS = 2
HOLDOUT = 3

METHOD_HELP = {
    "Run-rate": "Mean of the last N actual months, repeated for every remaining month.",
    "Seasonal": "Remaining-month budget total reshaped across remaining months by the LY seasonality index.",
    "LY-growth": "LY actual of each remaining month x (1 + YTD year-on-year growth). Lines with no LY basis fall back to run-rate.",
    "Budget-remaining": "Budget as-is for remaining months (the 'no change' baseline).",
    "Blended": "User-weighted average of the four methods above (weights must sum to 100%).",
}


class ForecastError(ValueError):
    pass


def forecast_guard(n_actual_months: int) -> str | None:
    """Message when forecasts must be suppressed, else None."""
    if n_actual_months < MIN_ACTUAL_MONTHS:
        return (f"Forecasts are suppressed: only {n_actual_months} month(s) of actuals exist in the fiscal year; "
                f"at least {MIN_ACTUAL_MONTHS} are required.")
    return None


def count_actual_months(monthly: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp) -> int:
    fy_end = fy_start + pd.DateOffset(months=12)
    m = monthly[(monthly["period"] >= fy_start) & (monthly["period"] < fy_end) & (monthly["period"] <= cutoff)]
    return int(m.loc[m["actual"].notna(), "period"].nunique())


@dataclass
class Wide:
    lines: pd.DataFrame   # KEY + gl_name + account_group + fav_sign
    A: np.ndarray         # actual, NaN-filled with 0 where no row (known months only are used)
    B: np.ndarray         # budget
    L: np.ndarray         # LY aligned to CY month (NaN = unknown)
    months: list[pd.Timestamp]


def to_wide(monthly: pd.DataFrame, fy_start: pd.Timestamp) -> Wide:
    months = fiscal_months(fy_start)
    m = monthly[monthly["period"].isin(months)]
    lines = (m[[*KEY, "gl_name", "account_group", "fav_sign"]].drop_duplicates(KEY)
             .sort_values(KEY).reset_index(drop=True))

    def piv(col: str) -> np.ndarray:
        p = m.pivot_table(index=KEY, columns="period", values=col, aggfunc="first", dropna=False)
        p = p.reindex(index=pd.MultiIndex.from_frame(lines[KEY]), columns=months)
        return p.to_numpy(dtype=float)

    return Wide(lines, np.nan_to_num(piv("actual")), np.nan_to_num(piv("budget")), piv("ly_actual"), months)


def _method_arrays(w: Wide, c: int, n_lookback: int, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Forecast arrays (n_lines, 12-c) for each base method plus a 'ly_ok' mask."""
    rem = 12 - c
    n = max(1, min(n_lookback, c))
    rr = w.A[:, c - n:c].mean(axis=1, keepdims=True)
    f_run = np.repeat(rr, rem, axis=1)

    rb = w.B[:, c:]
    iw = idx[:, c:]
    f_seas = rb.sum(axis=1, keepdims=True) * iw / np.where(iw.sum(axis=1, keepdims=True) == 0, 1, iw.sum(axis=1, keepdims=True))

    ly_ytd = np.nansum(w.L[:, :c], axis=1)
    act_ytd = w.A[:, :c].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        growth = np.where(ly_ytd > 0, act_ytd / ly_ytd - 1.0, np.nan)
    ly_rem = w.L[:, c:]
    ly_ok = (ly_ytd > 0) & ~np.isnan(ly_rem).any(axis=1)
    f_ly = np.where(ly_ok[:, None], np.nan_to_num(ly_rem) * (1 + np.nan_to_num(growth))[:, None], f_run)
    return {"Run-rate": f_run, "Seasonal": f_seas, "LY-growth": f_ly, "Budget-remaining": rb.copy(), "_ly_ok": ly_ok}


def check_weights(weights: dict[str, float] | None) -> dict[str, float]:
    if not weights:
        raise ForecastError("Blended method needs weights for the four base methods.")
    full = {k: float(weights.get(k, 0.0)) for k in BASE_METHODS}
    if any(v < 0 for v in full.values()):
        raise ForecastError("Blend weights cannot be negative.")
    if abs(sum(full.values()) - 1.0) > 1e-6:
        raise ForecastError(f"Blend weights must sum to 100% (currently {sum(full.values()) * 100:.1f}%).")
    return full


def forecast_months(monthly: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp, method: str,
                    n_lookback: int = 3, weights: dict[str, float] | None = None,
                    idx_wide: pd.DataFrame | None = None) -> pd.DataFrame:
    """Forecast every remaining month (after ``cutoff``) for each line.

    Returns long frame: KEY, gl_name, account_group, fav_sign, period, forecast, method_used.
    """
    if method not in METHODS:
        raise ForecastError(f"Unknown method '{method}'.")
    w = to_wide(monthly, fy_start)
    c = sum(1 for p in w.months if p <= cutoff)
    n_act = count_actual_months(monthly, fy_start, cutoff)
    msg = forecast_guard(n_act)
    if msg:
        raise ForecastError(msg)
    if c >= 12:
        return pd.DataFrame(columns=[*KEY, "gl_name", "account_group", "fav_sign", "period", "forecast", "method_used"])
    idx = index_matrix(idx_wide, w.lines) if idx_wide is not None else np.ones((len(w.lines), 12))
    arrs = _method_arrays(w, c, n_lookback, idx)
    if method == "Blended":
        wt = check_weights(weights)
        f = sum(wt[k] * arrs[k] for k in BASE_METHODS)
    else:
        f = arrs[method]
    used = np.full(len(w.lines), method, dtype=object)
    if method in ("LY-growth", "Blended"):
        used = np.where(arrs["_ly_ok"], method, f"{method} (LY basis missing: run-rate used)")
    rem_months = w.months[c:]
    out = w.lines.loc[w.lines.index.repeat(len(rem_months))].reset_index(drop=True)
    out["period"] = rem_months * len(w.lines)
    out["forecast"] = f.reshape(-1)
    out["method_used"] = np.repeat(used, len(rem_months))
    return out


# --------------------------------------------------------------------------- FYE
def fye_table(monthly: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp, method: str,
              n_lookback: int = 3, weights: dict[str, float] | None = None,
              idx_wide: pd.DataFrame | None = None, overrides: dict[tuple, float] | None = None,
              tol_pct: float = DEFAULT_TOL_PCT) -> pd.DataFrame:
    """Line-level full-year estimate. ``overrides`` maps (entity, cost_centre, gl_code) -> FYE."""
    w = to_wide(monthly, fy_start)
    c = sum(1 for p in w.months if p <= cutoff)
    fc = forecast_months(monthly, fy_start, cutoff, method, n_lookback, weights, idx_wide)
    rem = fc.groupby(KEY)["forecast"].sum() if len(fc) else pd.Series(dtype=float)
    used = fc.groupby(KEY)["method_used"].first() if len(fc) else pd.Series(dtype=object)
    t = w.lines.copy()
    t["ytd_actual"] = w.A[:, :c].sum(axis=1)
    t["fy_budget"] = w.B.sum(axis=1)
    key_idx = pd.MultiIndex.from_frame(t[KEY])
    t["remaining_forecast"] = rem.reindex(key_idx).to_numpy() if len(rem) else 0.0
    t["remaining_forecast"] = np.nan_to_num(t["remaining_forecast"].to_numpy(dtype=float))
    t["method_used"] = used.reindex(key_idx).to_numpy() if len(used) else method
    t["overridden"] = False
    ov = overrides or {}
    for i, k in enumerate(t[KEY].itertuples(index=False, name=None)):
        if k in ov and ov[k] is not None and not pd.isna(ov[k]):
            t.loc[i, "remaining_forecast"] = float(ov[k]) - t.loc[i, "ytd_actual"]
            t.loc[i, "overridden"] = True
            t.loc[i, "method_used"] = "Manual override"
    t["fye"] = t["ytd_actual"] + t["remaining_forecast"]
    return finish_fye(t, tol_pct)


def finish_fye(t: pd.DataFrame, tol_pct: float = DEFAULT_TOL_PCT, sign_col: str = "fav_sign_row") -> pd.DataFrame:
    d = t.copy()
    if sign_col not in d.columns:
        d[sign_col] = d["fav_sign"]
    d["fye_vs_budget_abs"] = d["fye"] - d["fy_budget"]
    d["fye_vs_budget_pct"] = np.where(d["fy_budget"] != 0, d["fye_vs_budget_abs"] / d["fy_budget"].abs().replace(0, np.nan), np.nan)
    d["achievement_pct"] = np.where(d["fy_budget"] != 0, d["fye"] / d["fy_budget"].abs().replace(0, np.nan), np.nan)
    d["fye_fav_impact"] = d[sign_col] * d["fye_vs_budget_abs"]
    d["direction"] = classify(d["fye_fav_impact"], d["fy_budget"], tol_pct)
    return d


def rollup_fye(t: pd.DataFrame, by: list[str], tol_pct: float = DEFAULT_TOL_PCT) -> pd.DataFrame:
    """Roll the line table up. Mixed groups are shown as signed net result (Revenue less costs)."""
    d = t.copy()
    for c in ("ytd_actual", "remaining_forecast", "fye", "fy_budget"):
        d[f"s_{c}"] = d["fav_sign"] * d[c]
    d["_all"] = 1
    gk = by if by else ["_all"]
    g = d.groupby(gk, sort=True)
    a = g.agg(ytd_actual=("ytd_actual", "sum"), remaining_forecast=("remaining_forecast", "sum"), fye=("fye", "sum"),
              fy_budget=("fy_budget", "sum"), s_ytd=("s_ytd_actual", "sum"), s_rem=("s_remaining_forecast", "sum"),
              s_fye=("s_fye", "sum"), s_bud=("s_fy_budget", "sum"), n=("fav_sign", "nunique"),
              sign=("fav_sign", "first"), overridden=("overridden", "sum")).reset_index()
    if not by:
        a = a.drop(columns="_all")
    mixed = a["n"] > 1
    for plain, s in (("ytd_actual", "s_ytd"), ("remaining_forecast", "s_rem"), ("fye", "s_fye"), ("fy_budget", "s_bud")):
        a[plain] = np.where(mixed, a[s], a[plain])
    a["fav_sign_row"] = np.where(mixed, 1, a["sign"])
    a["basis"] = np.where(mixed, "net result", "magnitude")
    a = a.drop(columns=["s_ytd", "s_rem", "s_fye", "s_bud", "n", "sign"])
    return finish_fye(a, tol_pct)


# --------------------------------------------------------------------------- back-test
def backtest(monthly: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp, n_lookback: int = 3,
             weights: dict[str, float] | None = None, idx_wide: pd.DataFrame | None = None,
             holdout: int = HOLDOUT) -> tuple[pd.DataFrame | None, str | None]:
    """Fit on the first (n - holdout) actual months, score on the held-out months.

    Returns (table, message). Table has one row per method: line_mape (mean abs % error over
    line-months with non-zero actual), group_mape (same at account-group level) and n_obs.
    Message is set (and table None) when history is insufficient.
    """
    n = count_actual_months(monthly, fy_start, cutoff)
    if n - holdout < MIN_ACTUAL_MONTHS:
        return None, (f"Back-test suppressed: needs at least {MIN_ACTUAL_MONTHS + holdout} actual months "
                      f"(have {n}) to train on {MIN_ACTUAL_MONTHS}+ and hold out {holdout}.")
    months = fiscal_months(fy_start)
    train_cutoff = months[n - holdout - 1]
    held = months[n - holdout:n]
    actual = monthly[monthly["period"].isin(held)][[*KEY, "account_group", "period", "actual"]]
    actual = actual.assign(actual=actual["actual"].fillna(0.0))
    use = [m for m in METHODS if m != "Blended" or weights]
    rows = []
    for meth in use:
        try:
            fc = forecast_months(monthly, fy_start, train_cutoff, meth, n_lookback, weights, idx_wide)
        except ForecastError as exc:
            return None, str(exc)
        fc = fc[fc["period"].isin(held)][[*KEY, "period", "forecast"]]
        j = actual.merge(fc, on=[*KEY, "period"], how="left").fillna({"forecast": 0.0})
        nz = j[j["actual"] > 0]
        line_mape = float((nz["forecast"] - nz["actual"]).abs().div(nz["actual"]).mean()) if len(nz) else np.nan
        gj = j.groupby(["account_group", "period"], as_index=False)[["actual", "forecast"]].sum()
        gj = gj[gj["actual"] > 0]
        group_mape = float((gj["forecast"] - gj["actual"]).abs().div(gj["actual"]).mean()) if len(gj) else np.nan
        rows.append(dict(method=meth, line_mape=line_mape, group_mape=group_mape, n_obs=len(nz)))
    res = pd.DataFrame(rows)
    res["best"] = res["line_mape"] == res["line_mape"].min()
    return res, None
