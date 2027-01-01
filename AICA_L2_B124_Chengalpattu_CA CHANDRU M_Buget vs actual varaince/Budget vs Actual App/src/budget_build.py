"""FY+1 budget builder: driver-based annual figure per line, seasonal phasing, review and guardrails.

The base for every line is the CY full-year estimate (FYE), NOT the CY budget.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import drivers as D
from .drivers import Assumptions, Driver
from .seasonality import index_matrix
from .variance import KEY

MONTH_COLS = [f"m{i}" for i in range(1, 13)]
GUARDRAIL_PCT = 0.25
GRID_COLS = [*KEY, "gl_name", "account_group", "driver", "esc_pct", "step_month", "step_pct", "manual_value", "fx_exposed"]


@dataclass
class BuildInputs:
    fye: pd.DataFrame            # KEY, gl_name, account_group, fav_sign, ytd_actual, fy_budget, fye
    ly_full: pd.DataFrame        # KEY, ly_actual (LY full-year total; NaN where unknown)
    rates: pd.DataFrame          # output of drivers.derive_rates
    idx_wide: pd.DataFrame       # seasonality index (KEY + 1..12)
    units_full: float | None = None
    have_headcount: bool = False
    have_volume: bool = False


@dataclass
class BuildResult:
    lines: pd.DataFrame
    monthly: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    projected_revenue: float = 0.0
    projected_units: float | None = None
    headcount_plan: pd.DataFrame | None = None


# --------------------------------------------------------------------------- phasing
def phase_cents(annual: float, weights: np.ndarray) -> np.ndarray:
    """Split an annual figure across 12 months in integer cents.

    Rounding residue is reconciled into the largest month, and the identity
    sum(months) == annual (in cents) is asserted.
    """
    cents = int(round(float(annual) * 100))
    w = np.asarray(weights, dtype=float)
    if w.shape != (12,) or not np.isfinite(w).all() or w.sum() <= 0:
        w = np.ones(12)
    m = np.rint(cents * w / w.sum()).astype(np.int64)
    m[int(np.argmax(np.abs(m)))] += cents - int(m.sum())
    assert int(m.sum()) == cents, "phasing must re-sum exactly to the annual figure"
    return m


def phase(annual: float, weights: np.ndarray) -> np.ndarray:
    return phase_cents(annual, weights) / 100.0


# --------------------------------------------------------------------------- grid
def default_driver_grid(fye: pd.DataFrame, have_headcount: bool, have_volume: bool) -> pd.DataFrame:
    g = fye[[*KEY, "gl_name", "account_group"]].copy().reset_index(drop=True)
    g["driver"] = [D.suggest_driver(a, n, have_headcount, have_volume).value for a, n in zip(g["account_group"], g["gl_name"])]
    g["esc_pct"] = np.nan
    g["step_month"] = 7
    g["step_pct"] = 0.0
    g["manual_value"] = np.nan
    g["fx_exposed"] = False
    return g[GRID_COLS]


def _align_grid(grid: pd.DataFrame, fye: pd.DataFrame, have_hc: bool, have_vol: bool) -> pd.DataFrame:
    base = default_driver_grid(fye, have_hc, have_vol)
    if grid is None or grid.empty:
        return base
    cols = [c for c in GRID_COLS if c in grid.columns and c not in ("gl_name", "account_group")]
    g = base.drop(columns=[c for c in cols if c not in KEY]).merge(grid[cols], on=KEY, how="left")
    d0 = base.set_index(KEY)["driver"]
    g["driver"] = g["driver"].where(g["driver"].notna(), pd.Series(list(map(tuple, g[KEY].to_numpy())), index=g.index).map(d0))
    for c, dflt in (("step_month", 7), ("step_pct", 0.0), ("fx_exposed", False)):
        if c not in g.columns:
            g[c] = dflt
        g[c] = g[c].fillna(dflt)
    for c in ("esc_pct", "manual_value"):
        if c not in g.columns:
            g[c] = np.nan
    return g[GRID_COLS]


# --------------------------------------------------------------------------- build
def _fmt(x: float) -> str:
    return f"{x:,.2f}"


def run_build(inp: BuildInputs, a: Assumptions, grid: pd.DataFrame | None = None) -> BuildResult:
    fye = inp.fye.reset_index(drop=True)
    g = _align_grid(grid, fye, inp.have_headcount, inp.have_volume)
    t = fye.merge(g[[*KEY, "driver", "esc_pct", "step_month", "step_pct", "manual_value", "fx_exposed"]], on=KEY, how="left")
    t = t.merge(inp.ly_full, on=KEY, how="left").merge(inp.rates, on=KEY, how="left")
    warns: list[str] = []
    ccs = sorted(t["cost_centre"].unique())
    hc_plan, heads_avg = D.plan_headcount(a, ccs)
    proj_units = None
    if inp.units_full is not None:
        proj_units = inp.units_full * (1.0 + a.volume_growth)

    n = len(t)
    annual = np.full(n, np.nan)
    formula = [""] * n
    rate_used = np.full(n, np.nan)
    drv = t["driver"].astype(str).tolist()
    idx = index_matrix(inp.idx_wide, t)
    has_basis = (np.abs(idx - 1.0).sum(axis=1) > 1e-12)

    def esc_for(i: int) -> tuple[float, str]:
        row = t.iloc[i]
        if pd.notna(row["esc_pct"]):
            return float(row["esc_pct"]), "line escalation"
        if row["account_group"] == "Revenue":
            return a.rate("revenue_growth", row["cost_centre"]), "revenue growth"
        if D.is_payroll(row["gl_name"]):
            return a.rate("salary_increment", row["cost_centre"]), "salary increment"
        return a.rate("inflation", row["cost_centre"]), "inflation"

    def fixed(i: int, note: str = "") -> None:
        base = float(t.at[i, "fye"])
        e, lab = esc_for(i)
        annual[i] = D.fixed_escalation(base, e)
        rate_used[i] = e
        formula[i] = f"{note}FIXED_ESCALATION: CY FYE {_fmt(base)} x (1 + {e * 100:.2f}% {lab}) = {_fmt(annual[i])}"

    def one(i: int) -> None:
        row = t.iloc[i]
        d = drv[i]
        cc = row["cost_centre"]
        base = float(row["fye"])
        if d == Driver.FIXED_ESCALATION.value:
            fixed(i)
        elif d == Driver.REVENUE_LINKED.value:
            if row["account_group"] == "Revenue":
                warns.append(f"{row['gl_code']} ({row['gl_name']}): a Revenue line cannot be revenue-linked; escalated by revenue growth instead.")
                fixed(i, "[fallback] ")
            elif pd.isna(row["base_pct_of_revenue"]):
                warns.append(f"{row['gl_code']} ({row['gl_name']}): % of revenue not derivable (no CY revenue); fixed escalation used.")
                fixed(i, "[fallback] ")
            else:
                p = float(row["base_pct_of_revenue"])
                annual[i] = D.revenue_linked(p, proj_rev[0])
                rate_used[i] = p
                formula[i] = f"REVENUE_LINKED: {p * 100:.4f}% (CY cost / CY revenue) x projected revenue {_fmt(proj_rev[0])} = {_fmt(annual[i])}"
        elif d == Driver.VOLUME_LINKED.value:
            if proj_units is None or pd.isna(row["cost_per_unit"]):
                warns.append(f"{row['gl_code']} ({row['gl_name']}): no volume data; fixed escalation used.")
                fixed(i, "[fallback] ")
            else:
                infl = a.rate("inflation", cc)
                cpu = float(row["cost_per_unit"]) * (1 + infl)
                annual[i] = D.volume_linked(cpu, proj_units)
                rate_used[i] = cpu
                formula[i] = (f"VOLUME_LINKED: cost/unit {float(row['cost_per_unit']):.4f} x (1 + {infl * 100:.2f}% inflation) = {cpu:.4f}; "
                              f"x projected units {proj_units:,.0f} = {_fmt(annual[i])}")
        elif d == Driver.HEADCOUNT_LINKED.value:
            avg = heads_avg.get(cc, 0.0)
            if avg <= 0 or pd.isna(row["cost_per_head"]):
                warns.append(f"{row['gl_code']} ({row['gl_name']}): no headcount basis for {cc}; fixed escalation used.")
                fixed(i, "[fallback] ")
            else:
                s = a.rate("salary_increment", cc)
                cph = float(row["cost_per_head"]) * (1 + s)
                annual[i] = D.headcount_linked(cph, avg)
                rate_used[i] = cph
                formula[i] = (f"HEADCOUNT_LINKED: cost/head {float(row['cost_per_head']):,.2f} x (1 + {s * 100:.2f}% salary increment) = {cph:,.2f}; "
                              f"x planned avg headcount {avg:.2f} = {_fmt(annual[i])}")
        elif d == Driver.STEP_FIXED.value:
            sm, sp = int(row["step_month"]), float(row["step_pct"])
            annual[i] = D.step_fixed(base, sm, sp)
            rate_used[i] = sp
            formula[i] = f"STEP_FIXED: CY FYE {_fmt(base)} / 12 per month, {sp * 100:+.2f}% from month {sm} of FY+1 = {_fmt(annual[i])}"
        elif d == Driver.MANUAL.value:
            v = D.zero_based(row["manual_value"])
            if v is None:
                warns.append(f"{row['gl_code']} ({row['gl_name']}): MANUAL line has no value entered.")
                formula[i] = "MANUAL: no value entered"
            else:
                annual[i] = D.manual(v)
                formula[i] = f"MANUAL: user-entered annual figure {_fmt(v)}"
        elif d == Driver.ZERO_BASED.value:
            v = D.zero_based(row["manual_value"])
            if v is None:
                formula[i] = "ZERO_BASED: not yet entered"
            else:
                annual[i] = v
                formula[i] = f"ZERO_BASED: user-entered {_fmt(v)}"
        else:
            warns.append(f"{row['gl_code']}: unknown driver '{d}'.")
            formula[i] = f"unknown driver {d}"

    is_rev = (t["account_group"] == "Revenue").to_numpy()
    proj_rev = [0.0]
    for i in np.where(is_rev)[0]:
        one(i)
    proj_rev[0] = float(np.nansum(annual[is_rev]))
    for i in np.where(~is_rev)[0]:
        one(i)

    fx = a.fx_new_over_base()
    for i in range(n):
        if bool(t.at[i, "fx_exposed"]) and not np.isnan(annual[i]) and drv[i] not in (Driver.MANUAL.value, Driver.ZERO_BASED.value):
            annual[i] *= fx
            formula[i] += f"; x FX {fx:.4f} (new/base rate) = {_fmt(annual[i])}"

    annual = np.where(np.isnan(annual), np.nan, np.round(annual, 2))
    months = np.zeros((n, 12))
    for i in range(n):
        if np.isnan(annual[i]):
            continue
        w = D.step_weights(int(t.at[i, "step_month"]), float(t.at[i, "step_pct"])) if drv[i] == Driver.STEP_FIXED.value else idx[i]
        months[i] = phase(annual[i], w)
        assert round(months[i].sum() * 100) == round(annual[i] * 100)

    out = t[[*KEY, "gl_name", "account_group", "fav_sign"]].copy()
    out["ly_actual"] = t["ly_actual"]
    out["cy_budget"] = t["fy_budget"]
    out["cy_fye"] = t["fye"]
    out["driver"] = drv
    out["rate_used"] = rate_used
    out["fy1_annual"] = annual
    out["filled"] = ~np.isnan(annual)
    out["growth_vs_fye_abs"] = out["fy1_annual"] - out["cy_fye"]
    out["growth_vs_fye_pct"] = np.where(out["cy_fye"] != 0, out["growth_vs_fye_abs"] / out["cy_fye"].abs().replace(0, np.nan), np.nan)
    out["formula"] = formula
    out["no_seasonality_basis"] = ~has_basis
    out["fx_exposed"] = t["fx_exposed"].astype(bool).to_numpy()
    mon = t[KEY].copy()
    for j, c in enumerate(MONTH_COLS):
        mon[c] = months[:, j]
    return BuildResult(out, mon, warns, proj_rev[0], proj_units, hc_plan)


# --------------------------------------------------------------------------- review
def rollup_build(lines: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """LY | CY Budget | CY FYE | FY+1 with growth % at any level (mixed = net result)."""
    d = lines.copy()
    cols = ["ly_actual", "cy_budget", "cy_fye", "fy1_annual"]
    for c in cols:
        d[c] = d[c].astype(float)
        d[f"s_{c}"] = d["fav_sign"] * d[c].fillna(0.0)
    d["_all"] = 1
    gk = by if by else ["_all"]
    g = d.groupby(gk, sort=True)
    a = g.agg(**{c: (c, lambda s: s.sum(min_count=1)) for c in cols}, **{f"s_{c}": (f"s_{c}", "sum") for c in cols},
              n=("fav_sign", "nunique")).reset_index()
    if not by:
        a = a.drop(columns="_all")
    mixed = a["n"] > 1
    for c in cols:
        a[c] = np.where(mixed, a[f"s_{c}"], a[c])
    a["basis"] = np.where(mixed, "net result", "magnitude")
    a = a.drop(columns=[f"s_{c}" for c in cols] + ["n"])
    for new, num, den in (("growth_vs_fye_pct", "fy1_annual", "cy_fye"), ("fye_vs_ly_pct", "cy_fye", "ly_actual"),
                          ("fy1_vs_budget_pct", "fy1_annual", "cy_budget")):
        a[new] = np.where(a[den].fillna(0) != 0, (a[num] - a[den]) / a[den].abs().replace(0, np.nan), np.nan)
    return a


def guardrails(lines: pd.DataFrame, pct: float = GUARDRAIL_PCT) -> list[dict]:
    """Warnings that never block: [{'code','message','rows': DataFrame}]."""
    out: list[dict] = []
    big = lines[lines["growth_vs_fye_pct"].abs() > pct]
    if len(big):
        out.append({"code": "LINE_MOVE", "message": f"{len(big)} line(s) move more than {pct:.0%} versus CY FYE.", "rows": big})
    ox = rollup_build(lines[lines["account_group"] == "OpEx"], [])
    rv = rollup_build(lines[lines["account_group"] == "Revenue"], [])
    if len(ox) and len(rv) and pd.notna(ox.at[0, "growth_vs_fye_pct"]) and pd.notna(rv.at[0, "growth_vs_fye_pct"]):
        if ox.at[0, "growth_vs_fye_pct"] > rv.at[0, "growth_vs_fye_pct"]:
            out.append({"code": "OPEX_GT_REV", "message": (f"Total OpEx growth ({ox.at[0, 'growth_vs_fye_pct']:+.1%}) exceeds revenue growth "
                                                          f"({rv.at[0, 'growth_vs_fye_pct']:+.1%})."), "rows": pd.DataFrame()})
    neg = lines[lines["fy1_annual"] < 0]
    if len(neg):
        out.append({"code": "NEGATIVE", "message": f"{len(neg)} line(s) have a negative FY+1 budget.", "rows": neg})
    blank = lines[(lines["driver"] == Driver.ZERO_BASED.value) & (~lines["filled"])]
    if len(blank):
        out.append({"code": "ZERO_BASED_BLANK", "message": f"{len(blank)} ZERO_BASED line(s) are still blank.", "rows": blank})
    blank_m = lines[(lines["driver"] == Driver.MANUAL.value) & (~lines["filled"])]
    if len(blank_m):
        out.append({"code": "MANUAL_BLANK", "message": f"{len(blank_m)} MANUAL line(s) have no value.", "rows": blank_m})
    return out
