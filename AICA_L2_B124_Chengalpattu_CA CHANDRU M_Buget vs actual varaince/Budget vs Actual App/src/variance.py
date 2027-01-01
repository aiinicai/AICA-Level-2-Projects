"""Core variance engine. Pure functions: DataFrames in, DataFrames out.

Sign convention (see README): amounts are positive magnitudes; ``account_group`` decides
whether a positive variance is favourable (Revenue) or adverse (COGS / OpEx / Other).
``fav_impact`` expresses any variance in "profit impact" terms: positive = favourable.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .format import ADV, FAV, ONT

KEY = ["entity", "cost_centre", "gl_code"]
LEVELS = {
    "gl": ["entity", "cost_centre", "gl_code", "gl_name", "account_group"],
    "cost_centre": ["cost_centre"],
    "account_group": ["account_group"],
    "entity": ["entity"],
    "total": [],
}
DEFAULT_TOL_PCT = 0.005  # within +/-0.5% of budget (or base) counts as On-target


# --------------------------------------------------------------------------- scalars
def group_sign(account_group: str) -> int:
    """+1 when higher-than-budget is favourable (Revenue), -1 for cost groups."""
    return 1 if account_group == "Revenue" else -1


def safe_pct(numerator: float, denominator: float) -> float | None:
    """Ratio with a zero/missing denominator returning None (never inf, never 100%)."""
    if denominator is None or pd.isna(denominator) or denominator == 0 or pd.isna(numerator):
        return None
    return float(numerator) / abs(float(denominator))


def variance_pct(actual: float, budget: float) -> float | None:
    return safe_pct(actual - budget, budget)


def direction_for(account_group: str, actual: float, base: float, tol_pct: float = DEFAULT_TOL_PCT) -> str:
    """Group-aware direction of ``actual`` relative to ``base`` (budget or last year)."""
    impact = group_sign(account_group) * (actual - base)
    return _classify_scalar(impact, base, tol_pct)


def _classify_scalar(impact: float, base: float, tol_pct: float) -> str:
    band = abs(base) * tol_pct if base is not None and not pd.isna(base) else 0.0
    if abs(impact) <= band:
        return ONT
    return FAV if impact > 0 else ADV


def classify(impact: pd.Series, base: pd.Series, tol_pct: float = DEFAULT_TOL_PCT) -> pd.Series:
    """Vectorised direction from profit-impact and its base."""
    band = base.abs().fillna(0.0) * tol_pct
    out = np.where(impact.abs() <= band, ONT, np.where(impact > 0, FAV, ADV))
    out = pd.Series(out, index=impact.index, dtype="object")
    return out.where(impact.notna(), ONT)


# --------------------------------------------------------------------------- fiscal calendar
def fiscal_year_start(period: pd.Timestamp, fy_start_month: int) -> pd.Timestamp:
    year = period.year if period.month >= fy_start_month else period.year - 1
    return pd.Timestamp(year, fy_start_month, 1)


def fiscal_months(fy_start: pd.Timestamp) -> list[pd.Timestamp]:
    return list(pd.date_range(fy_start, periods=12, freq="MS"))


def fiscal_position(period: pd.Timestamp, fy_start_month: int) -> int:
    """1..12 position of a calendar month within the fiscal year."""
    return (period.month - fy_start_month) % 12 + 1


# --------------------------------------------------------------------------- monthly frame
def _meta(*frames: pd.DataFrame) -> pd.DataFrame:
    parts = [f[[*KEY, "gl_name", "account_group"]] for f in frames if f is not None and len(f)]
    if not parts:
        return pd.DataFrame(columns=[*KEY, "gl_name", "account_group"])
    return pd.concat(parts).drop_duplicates(KEY, keep="first")


def build_monthly(budget: pd.DataFrame, actual: pd.DataFrame, ly: pd.DataFrame | None) -> pd.DataFrame:
    """One row per (line, period) with budget, actual, ly_actual.

    * actual is NaN for months with no actual row yet (distinct from a genuine 0).
    * budget is 0 where a line has actuals but no budget row (phantom-variance case).
    * LY is shifted forward 12 months so it lines up with the CY month it compares to;
      ly_actual is NaN where the line has no LY row for that month.
    """
    b = budget[[*KEY, "period", "amount"]].rename(columns={"amount": "budget"})
    a = actual[[*KEY, "period", "amount"]].rename(columns={"amount": "actual"})
    frames = [b, a]
    m = b.merge(a, on=[*KEY, "period"], how="outer")
    if ly is not None and len(ly):
        l = ly[[*KEY, "period", "amount"]].rename(columns={"amount": "ly_actual"}).copy()
        l["period"] = l["period"] + pd.DateOffset(years=1)
        m = m.merge(l, on=[*KEY, "period"], how="left")
    else:
        m["ly_actual"] = np.nan
    m["budget"] = m["budget"].fillna(0.0)
    meta = _meta(budget, actual, ly if ly is not None else None)
    m = m.merge(meta, on=KEY, how="left")
    m["fav_sign"] = m["account_group"].map(group_sign)
    cols = [*KEY, "gl_name", "account_group", "period", "budget", "actual", "ly_actual", "fav_sign"]
    return m[cols].sort_values([*KEY, "period"]).reset_index(drop=True)


def apply_filters(monthly: pd.DataFrame, entities: list[str] | None = None,
                  cost_centres: list[str] | None = None, groups: list[str] | None = None) -> pd.DataFrame:
    m = monthly
    if entities:
        m = m[m["entity"].isin(entities)]
    if cost_centres:
        m = m[m["cost_centre"].isin(cost_centres)]
    if groups:
        m = m[m["account_group"].isin(groups)]
    return m


def slice_period(monthly: pd.DataFrame, period: pd.Timestamp, fy_start_month: int, mode: str) -> pd.DataFrame:
    """MTD = selected period only; YTD = fiscal year start through selected period."""
    if mode == "MTD":
        return monthly[monthly["period"] == period]
    start = fiscal_year_start(period, fy_start_month)
    return monthly[(monthly["period"] >= start) & (monthly["period"] <= period)]


# --------------------------------------------------------------------------- aggregation
@dataclass(frozen=True)
class Thresholds:
    abs_threshold: float = 100_000.0
    pct_threshold: float = 0.10
    tol_pct: float = DEFAULT_TOL_PCT


def aggregate(sliced: pd.DataFrame, level: str, th: Thresholds = Thresholds()) -> pd.DataFrame:
    """Aggregate a period slice to a rollup level and compute all variance measures.

    Homogeneous rows (one account group) are shown as plain magnitudes. Mixed rows
    (cost centre, entity, total spanning Revenue and costs) are shown on a signed
    'net result' basis: Revenue less costs, so variance_abs is the profit impact.
    """
    keys = LEVELS[level]
    d = sliced.copy()
    for c in ("budget", "actual", "ly_actual"):
        d[f"s_{c}"] = d["fav_sign"] * d[c].fillna(0.0)
    d["ly_known"] = d["ly_actual"].notna().astype(int)
    d["actual_lfl"] = d["actual"].fillna(0.0).where(d["ly_actual"].notna(), 0.0)      # like-for-like: months with LY data
    d["s_actual_lfl"] = d["fav_sign"] * d["actual_lfl"]
    d["_all"] = 1
    gk = keys if keys else ["_all"]
    g = d.groupby(gk, dropna=False, sort=True)
    agg = g.agg(budget=("budget", "sum"), actual=("actual", "sum"), ly_actual=("ly_actual", "sum"),
                s_budget=("s_budget", "sum"), s_actual=("s_actual", "sum"), s_ly=("s_ly_actual", "sum"),
                actual_lfl=("actual_lfl", "sum"), s_lfl=("s_actual_lfl", "sum"),
                n_groups=("fav_sign", "nunique"), n_acct=("account_group", "nunique"), grp=("account_group", "first"),
                sign=("fav_sign", "first"), ly_rows=("ly_known", "sum"), n_rows=("_all", "sum")).reset_index()
    if not keys:
        agg = agg.drop(columns=["_all"])
    mixed = agg["n_groups"] > 1
    agg["account_group"] = (np.where(mixed, "Mixed", np.where(agg["n_acct"] > 1, "Costs", agg["grp"])) if "account_group" not in keys else agg["account_group"])
    agg["basis"] = np.where(mixed, "net result", "magnitude")
    agg["fav_sign_row"] = np.where(mixed, 1, agg["sign"])
    for c, s in (("budget", "s_budget"), ("actual", "s_actual"), ("ly_actual", "s_ly")):
        agg[c] = np.where(mixed, agg[s], agg[c])
    agg["actual_lfl"] = np.where(mixed, agg["s_lfl"], agg["actual_lfl"])
    agg["ly_available"] = agg["ly_rows"] > 0
    agg.loc[~agg["ly_available"], "ly_actual"] = np.nan
    agg.loc[~agg["ly_available"], "actual_lfl"] = np.nan
    out = _measures(agg, th)
    drop = ["s_budget", "s_actual", "s_ly", "s_lfl", "n_groups", "n_acct", "grp", "sign", "ly_rows", "n_rows"]
    out = out.drop(columns=[c for c in drop if c in out.columns])
    return out


def _measures(df: pd.DataFrame, th: Thresholds) -> pd.DataFrame:
    d = df.copy()
    s = d["fav_sign_row"]
    d["variance_abs"] = d["actual"] - d["budget"]
    d["variance_pct"] = np.where(d["budget"] != 0, d["variance_abs"] / d["budget"].abs().replace(0, np.nan), np.nan)
    d["fav_impact"] = s * d["variance_abs"]
    d["direction"] = classify(d["fav_impact"], d["budget"], th.tol_pct)
    # YoY is like-for-like: only months/lines that have LY data (a new line with no LY would otherwise inflate growth).
    d["yoy_abs"] = d["actual_lfl"] - d["ly_actual"]
    ly = d["ly_actual"]
    d["yoy_pct"] = np.where(ly.notna() & (ly != 0), d["yoy_abs"] / ly.abs().replace(0, np.nan), np.nan)
    d["yoy_fav_impact"] = s * d["yoy_abs"]
    d["yoy_direction"] = classify(d["yoy_fav_impact"], ly, th.tol_pct).where(ly.notna(), "n/a")
    d["bud_vs_ly_abs"] = d["budget"] - d["ly_actual"]
    d["bud_vs_ly_pct"] = np.where(ly.notna() & (ly != 0), d["bud_vs_ly_abs"] / ly.abs().replace(0, np.nan), np.nan)
    d["bud_vs_ly_direction"] = classify(s * d["bud_vs_ly_abs"], ly, th.tol_pct).where(ly.notna(), "n/a")
    d["bud_vs_ly_fav_impact"] = s * d["bud_vs_ly_abs"]
    d["material"] = materiality_flag(d["direction"], d["variance_abs"], d["variance_pct"], th)
    return d


def materiality_flag(direction: pd.Series, var_abs: pd.Series, var_pct: pd.Series, th: Thresholds) -> pd.Series:
    """Adverse AND (|abs| >= abs_threshold OR |pct| >= pct_threshold). pct None never triggers."""
    big_abs = var_abs.abs() >= th.abs_threshold
    big_pct = var_pct.abs().fillna(0.0) >= th.pct_threshold
    return (direction == ADV) & (big_abs | big_pct)


# --------------------------------------------------------------------------- persistence
def run_lengths(monthly: pd.DataFrame, upto: pd.Timestamp, tol_pct: float = DEFAULT_TOL_PCT) -> pd.DataFrame:
    """Trailing run of identical non-On-target direction per line, up to ``upto``.

    persistent = run of 3+ consecutive months in the same direction.
    Only months with an actual row are considered.
    """
    d = monthly[(monthly["period"] <= upto) & monthly["actual"].notna()].copy()
    d["fav_impact"] = d["fav_sign"] * (d["actual"] - d["budget"])
    d["direction"] = classify(d["fav_impact"], d["budget"], tol_pct)
    rows = []
    for key, g in d.sort_values("period").groupby(KEY, sort=False):
        dirs = g["direction"].tolist()
        last = dirs[-1] if dirs else ONT
        n = 0
        if last != ONT:
            for x in reversed(dirs):
                if x != last:
                    break
                n += 1
        rows.append((*key, last, n))
    out = pd.DataFrame(rows, columns=[*KEY, "run_direction", "run_months"])
    out["persistent"] = out["run_months"] >= 3
    out["persistent_adverse"] = out["persistent"] & (out["run_direction"] == ADV)
    return out


# --------------------------------------------------------------------------- pareto
def add_pareto(df: pd.DataFrame, impact_col: str = "fav_impact") -> pd.DataFrame:
    """Rank adverse rows by size; cumulative share of total adverse variance."""
    d = df.copy()
    adverse_amt = (-d[impact_col]).where(d[impact_col] < 0, 0.0)
    d["adverse_amt"] = adverse_amt
    total = adverse_amt.sum()
    order = d["adverse_amt"].rank(method="first", ascending=False)
    d["pareto_rank"] = np.where(d["adverse_amt"] > 0, order, np.nan)
    ranked = d[d["adverse_amt"] > 0].sort_values("adverse_amt", ascending=False)
    cum = ranked["adverse_amt"].cumsum() / total if total else ranked["adverse_amt"] * np.nan
    d["cum_share"] = np.nan
    d.loc[ranked.index, "cum_share"] = cum
    d["share_of_adverse"] = np.where(total > 0, d["adverse_amt"] / total if total else np.nan, np.nan)
    return d


# --------------------------------------------------------------------------- high level
def line_table(monthly: pd.DataFrame, period: pd.Timestamp, fy_start_month: int, mode: str,
               th: Thresholds = Thresholds()) -> pd.DataFrame:
    """GL-line table for MTD or YTD with persistence and Pareto columns."""
    sl = slice_period(monthly, period, fy_start_month, mode)
    if sl.empty:
        return pd.DataFrame()
    t = aggregate(sl, "gl", th)
    runs = run_lengths(monthly, period, th.tol_pct)
    t = t.merge(runs, on=KEY, how="left")
    t["run_months"] = t["run_months"].fillna(0).astype(int)
    t["persistent"] = t["persistent"].fillna(False).astype(bool)
    t["persistent_adverse"] = t["persistent_adverse"].fillna(False).astype(bool)
    return add_pareto(t)


def rollup_table(monthly: pd.DataFrame, level: str, period: pd.Timestamp, fy_start_month: int, mode: str,
                 th: Thresholds = Thresholds()) -> pd.DataFrame:
    sl = slice_period(monthly, period, fy_start_month, mode)
    if sl.empty:
        return pd.DataFrame()
    return add_pareto(aggregate(sl, level, th))


def period_series(monthly: pd.DataFrame, level: str = "total", th: Thresholds = Thresholds()) -> pd.DataFrame:
    """Per-period aggregate (for trend charts): one row per period with measures."""
    rows = []
    for p, g in monthly.groupby("period"):
        t = aggregate(g, level, th)
        if not g["actual"].notna().any():
            t["actual"] = np.nan            # no actuals booked for that month yet (not a genuine zero)
        t.insert(0, "period", p)
        rows.append(t)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def comparison_columns(mode: str) -> tuple[str, str]:
    """Which two measures a comparison mode contrasts: returns (current, base)."""
    return {"Actual vs Budget": ("actual", "budget"), "Actual vs LY": ("actual", "ly_actual"),
            "Budget vs LY": ("budget", "ly_actual")}.get(mode, ("actual", "budget"))
