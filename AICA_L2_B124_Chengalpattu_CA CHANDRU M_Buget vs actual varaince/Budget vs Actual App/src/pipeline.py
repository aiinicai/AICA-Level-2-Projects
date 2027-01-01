"""Orchestration: turns validated ledgers + settings into one Model object. Pure functions.

app.py calls build_model()/make_build_inputs() and only renders the results.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import drivers as D
from .budget_build import BuildInputs
from .forecast import (METHODS, ForecastError, backtest, count_actual_months, forecast_guard, forecast_months,
                       fye_table, rollup_fye)
from .seasonality import seasonality_table
from .variance import (KEY, Thresholds, apply_filters, build_monthly, fiscal_year_start, line_table,
                       rollup_table)


@dataclass(frozen=True)
class Settings:
    period: pd.Timestamp
    fy_start_month: int = 4
    abs_threshold: float = 100_000.0
    pct_threshold: float = 0.10
    tol_pct: float = 0.005
    comparison: str = "Actual vs Budget"
    method: str = "Run-rate"
    n_lookback: int = 3
    weights: tuple[tuple[str, float], ...] = (("Run-rate", 0.25), ("Seasonal", 0.25), ("LY-growth", 0.25), ("Budget-remaining", 0.25))
    entities: tuple[str, ...] = ()
    cost_centres: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()

    @property
    def th(self) -> Thresholds:
        return Thresholds(self.abs_threshold, self.pct_threshold, self.tol_pct)

    @property
    def weights_dict(self) -> dict[str, float]:
        return dict(self.weights)

    def filter_text(self) -> str:
        f = lambda t: ", ".join(t) if t else "all"  # noqa: E731
        return (f"Period {self.period:%b-%y} | entity: {f(self.entities)} | cost centre: {f(self.cost_centres)} | "
                f"group: {f(self.groups)} | forecast: {self.method}")


@dataclass
class Model:
    settings: Settings
    monthly: pd.DataFrame            # all lines (unfiltered)
    monthly_f: pd.DataFrame          # sidebar-filtered
    fy_start: pd.Timestamp
    n_actual: int
    has_ly: bool
    idx_wide: pd.DataFrame
    basis: pd.DataFrame
    mtd: pd.DataFrame
    ytd: pd.DataFrame
    forecast_msg: str | None = None
    fye: pd.DataFrame | None = None          # all lines (unfiltered), overrides applied
    fye_auto: pd.DataFrame | None = None     # same without manual overrides
    overrides: dict = field(default_factory=dict)
    fye_f: pd.DataFrame | None = None        # filtered lines
    fc_months: pd.DataFrame | None = None
    backtest: pd.DataFrame | None = None
    backtest_msg: str | None = None
    notes: list[str] = field(default_factory=list)

    def rollup(self, level: str, mode: str = "YTD") -> pd.DataFrame:
        return rollup_table(self.monthly_f, level, self.settings.period, self.settings.fy_start_month, mode, self.settings.th)


def build_model(budget: pd.DataFrame, actual: pd.DataFrame, ly: pd.DataFrame | None, s: Settings,
                overrides: dict[tuple, float] | None = None) -> Model:
    monthly = build_monthly(budget, actual, ly)
    mf = apply_filters(monthly, list(s.entities), list(s.cost_centres), list(s.groups))
    fy_start = fiscal_year_start(s.period, s.fy_start_month)
    n_act = count_actual_months(monthly, fy_start, s.period)
    idx_wide, basis = seasonality_table(ly, monthly[KEY].drop_duplicates(), s.fy_start_month)
    mtd = line_table(mf, s.period, s.fy_start_month, "MTD", s.th)
    ytd = line_table(mf, s.period, s.fy_start_month, "YTD", s.th)
    m = Model(s, monthly, mf, fy_start, n_act, ly is not None and len(ly) > 0, idx_wide, basis, mtd, ytd)
    if ly is None or not len(ly):
        m.notes.append("No last-year file: YoY, LY-growth and seasonality features are degraded (flat index used).")
    msg = forecast_guard(n_act)
    m.forecast_msg = msg
    if msg:
        return m
    w = s.weights_dict
    try:
        m.fye_auto = fye_table(monthly, fy_start, s.period, s.method, s.n_lookback, w, idx_wide, None, s.tol_pct)
        m.overrides = {k: v for k, v in (overrides or {}).items() if v is not None and not pd.isna(v)}
        m.fye = (fye_table(monthly, fy_start, s.period, s.method, s.n_lookback, w, idx_wide, m.overrides, s.tol_pct)
                 if m.overrides else m.fye_auto)
        m.fye_f = apply_filters(m.fye.assign(period=s.period), list(s.entities), list(s.cost_centres), list(s.groups)).drop(columns="period")
        m.fc_months = forecast_months(monthly, fy_start, s.period, s.method, s.n_lookback, w, idx_wide)
    except ForecastError as exc:
        m.forecast_msg = str(exc)
        return m
    m.backtest, m.backtest_msg = backtest(monthly, fy_start, s.period, s.n_lookback, w, idx_wide)
    return m


def make_build_inputs(model: Model, ly: pd.DataFrame | None, volume: pd.DataFrame | None,
                      headcount: pd.DataFrame | None) -> BuildInputs | None:
    """Assemble FY+1 inputs from the model (base = CY FYE). None when forecasts are suppressed."""
    if model.fye is None:
        return None
    s = model.settings
    f = model.fye
    ly_full = (ly.groupby(KEY, as_index=False)["amount"].sum().rename(columns={"amount": "ly_actual"})
               if ly is not None and len(ly) else pd.DataFrame(columns=[*KEY, "ly_actual"]))
    units_ytd = units_full = None
    if volume is not None and len(volume):
        units_ytd, units_full, _ = D.cy_units(volume, model.fy_start, s.period)
    heads = D.heads_avg_ytd(headcount, model.fy_start, s.period) if headcount is not None and len(headcount) else None
    rates = D.derive_rates(f, model.n_actual, units_ytd, heads)
    return BuildInputs(f, ly_full, rates, model.idx_wide, units_full, headcount is not None, volume is not None)


# --------------------------------------------------------------------------- data quality
def data_quality(budget: pd.DataFrame, actual: pd.DataFrame, ly: pd.DataFrame | None, model: Model) -> dict[str, pd.DataFrame]:
    """Tables for the Data Quality tab."""
    def codes(df: pd.DataFrame | None) -> pd.DataFrame:
        if df is None or not len(df):
            return pd.DataFrame(columns=["cost_centre", "gl_code"])
        return df[["cost_centre", "gl_code"]].drop_duplicates()

    cb, ca, cl = codes(budget), codes(actual), codes(ly)
    names = pd.concat([x[["cost_centre", "gl_code", "gl_name"]] for x in (budget, actual, ly) if x is not None and len(x)]).drop_duplicates(["cost_centre", "gl_code"])

    def only_in(a: pd.DataFrame, b: pd.DataFrame, label: str) -> pd.DataFrame:
        j = a.merge(b, on=["cost_centre", "gl_code"], how="left", indicator=True)
        o = j[j["_merge"] == "left_only"][["cost_centre", "gl_code"]].merge(names, on=["cost_centre", "gl_code"], how="left")
        o.insert(0, "finding", label)
        return o

    pres = [only_in(ca, cb, "In actuals, not in budget (phantom variance)"),
            only_in(cb, ca, "In budget, not in actuals")]
    if len(cl):
        pres += [only_in(ca, cl, "In actuals, not in last year"), only_in(cl, ca, "In last year, not in actuals")]
    presence = pd.concat(pres, ignore_index=True)

    fy_bud = model.monthly.groupby(KEY, as_index=False).agg(fy_budget=("budget", "sum"), gl_name=("gl_name", "first"))
    zero_budget = fy_bud[fy_bud["fy_budget"] == 0]
    no_season = model.basis[~model.basis["has_basis"]].merge(
        model.monthly[[*KEY, "gl_name"]].drop_duplicates(KEY), on=KEY, how="left")
    return {"presence": presence, "zero_budget": zero_budget, "no_seasonality": no_season}


def ingest_ledger(raw: pd.DataFrame, mapping: dict[str, str | None], label: str):
    """Raw table + column mapping -> ValidationReport (accepted / rejected / warnings)."""
    from .mapping import apply_mapping
    from .validate import validate_ledger

    return validate_ledger(apply_mapping(raw, mapping), label)


def method_comparison(model: Model) -> pd.DataFrame | None:
    """Total FYE under every method (same overrides), for the Forecast tab's method comparison."""
    if model.fye is None:
        return None
    s = model.settings
    rows = []
    for meth in METHODS:
        if meth == "Blended" and abs(sum(s.weights_dict.values()) - 1.0) > 1e-6:
            continue
        t = fye_table(model.monthly, model.fy_start, s.period, meth, s.n_lookback, s.weights_dict, model.idx_wide, model.overrides or None, s.tol_pct)
        t = apply_filters(t.assign(period=s.period), list(s.entities), list(s.cost_centres), list(s.groups)).drop(columns="period")
        r = rollup_fye(t, []).iloc[0]
        rows.append(dict(method=meth, fye=r["fye"], fy_budget=r["fy_budget"], fye_vs_budget_abs=r["fye_vs_budget_abs"],
                         fye_vs_budget_pct=r["fye_vs_budget_pct"], direction=r["direction"], basis=r["basis"]))
    return pd.DataFrame(rows)


def derived_growth(model: Model) -> dict[str, float | None]:
    """YTD year-on-year growth derived from actuals, shown next to the assumption inputs (like-for-like lines)."""
    y = model.ytd
    if y is None or y.empty or not model.has_ly:
        return {"revenue": None, "payroll": None, "other_cost": None}
    from .drivers import is_payroll

    def g(d: pd.DataFrame) -> float | None:
        if d.empty:
            return None
        ly = d["ly_actual"].sum()
        return float(d["actual_lfl"].sum() / ly - 1) if ly else None

    cost = y[y["account_group"] != "Revenue"]
    is_pay = cost["gl_name"].map(is_payroll).astype(bool) if len(cost) else pd.Series(dtype=bool)
    pay, oth = cost[is_pay], cost[~is_pay]
    return {"revenue": g(y[y["account_group"] == "Revenue"]), "payroll": g(pay), "other_cost": g(oth)}


def outlook_series(model: Model) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame] | None:
    """Monthly actual / forecast / budget totals (v) for the projection chart; net result basis when groups are mixed."""
    if model.fc_months is None:
        return None
    mf = model.monthly_f
    fcm = apply_filters(model.fc_months, list(model.settings.entities), list(model.settings.cost_centres), list(model.settings.groups))
    mixed = mf["fav_sign"].nunique() > 1

    def tot(d: pd.DataFrame, col: str) -> pd.DataFrame:
        v = (d["fav_sign"] if mixed else 1) * d[col].fillna(0.0)
        return v.groupby(d["period"]).sum().rename("v").reset_index()

    fy_end = model.fy_start + pd.DateOffset(months=12)
    fy = mf[(mf["period"] >= model.fy_start) & (mf["period"] < fy_end)]
    act = fy[(fy["period"] <= model.settings.period) & fy["actual"].notna()]
    return tot(act, "actual"), tot(fcm, "forecast"), tot(fy, "budget")
