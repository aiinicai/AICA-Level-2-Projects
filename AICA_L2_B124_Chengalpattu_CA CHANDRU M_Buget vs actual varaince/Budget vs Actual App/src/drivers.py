"""Cost drivers, assumptions, rate derivation and headcount / volume helpers."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd

from .validate import parse_period
from .variance import KEY


class Driver(str, Enum):
    FIXED_ESCALATION = "FIXED_ESCALATION"
    REVENUE_LINKED = "REVENUE_LINKED"
    VOLUME_LINKED = "VOLUME_LINKED"
    HEADCOUNT_LINKED = "HEADCOUNT_LINKED"
    STEP_FIXED = "STEP_FIXED"
    MANUAL = "MANUAL"
    ZERO_BASED = "ZERO_BASED"


DRIVER_HELP = {
    Driver.FIXED_ESCALATION: "base x (1 + escalation%). Base = CY FYE. Default escalation: revenue growth for Revenue, salary increment for payroll-type lines, otherwise inflation.",
    Driver.REVENUE_LINKED: "base_pct_of_revenue x projected FY+1 revenue. Rate = CY YTD cost / CY YTD revenue.",
    Driver.VOLUME_LINKED: "cost_per_unit x (1 + inflation) x projected units. Rate = CY YTD cost / CY YTD units.",
    Driver.HEADCOUNT_LINKED: "cost_per_head x (1 + salary increment) x planned average headcount. Rate = CY YTD cost / CY YTD average headcount, annualised.",
    Driver.STEP_FIXED: "Base / 12 per month; from the chosen month the monthly run-rate changes by the step %.",
    Driver.MANUAL: "Annual number typed by the user.",
    Driver.ZERO_BASED: "Excluded from the auto-build; must be entered line by line.",
}

_PAYROLL_KW = ("salary", "salaries", "wage", "payroll", "bonus", "provident", "pf ", "esi", "staff", "employee", "gratuity")
_VOLUME_KW = ("freight", "logistic", "packing", "packaging", "raw material", "material", "consumable", "power", "fuel",
              "job work", "stores", "purchase")
_REV_KW = ("commission", "brokerage", "royalty", "marketing", "advertis", "selling", "distribution", "incentive")
_ZERO_KW = ("capex", "project", "one-off", "one off", "recruitment", "campaign", "restructur")


def is_payroll(gl_name: str) -> bool:
    return any(k in str(gl_name).lower() for k in _PAYROLL_KW)


def suggest_driver(account_group: str, gl_name: str, have_headcount: bool = True, have_volume: bool = True) -> Driver:
    """Auto-suggest a driver from account group and GL-name keywords (user can edit)."""
    n = str(gl_name).lower()
    if account_group == "Revenue":
        return Driver.FIXED_ESCALATION  # grows at revenue growth (cannot be revenue-linked to itself)
    if any(k in n for k in _ZERO_KW):
        return Driver.ZERO_BASED
    if is_payroll(n):
        return Driver.HEADCOUNT_LINKED if have_headcount else Driver.FIXED_ESCALATION
    if any(k in n for k in _VOLUME_KW):
        return Driver.VOLUME_LINKED if have_volume else Driver.REVENUE_LINKED
    if any(k in n for k in _REV_KW):
        return Driver.REVENUE_LINKED
    return Driver.FIXED_ESCALATION


def available_drivers(have_headcount: bool, have_volume: bool) -> list[Driver]:
    out = list(Driver)
    if not have_headcount:
        out.remove(Driver.HEADCOUNT_LINKED)
    if not have_volume:
        out.remove(Driver.VOLUME_LINKED)
    return out


# --------------------------------------------------------------------------- assumptions
GLOBAL_RATES = ("inflation", "salary_increment", "revenue_growth", "volume_growth")


@dataclass
class Assumptions:
    """Named, JSON-serialisable set of assumptions (rates are decimals: 0.06 = 6%)."""
    inflation: float = 0.06
    salary_increment: float = 0.08
    revenue_growth: float = 0.10
    volume_growth: float = 0.08
    fx_rate_base: float = 1.0
    fx_rate_new: float = 1.0
    cc_overrides: dict[str, dict[str, float]] = field(default_factory=dict)
    heads_open: dict[str, float] = field(default_factory=dict)       # cost centre -> opening headcount
    heads_add: dict[str, list[float]] = field(default_factory=dict)  # cost centre -> 12 monthly additions
    heads_attr: dict[str, list[float]] = field(default_factory=dict) # cost centre -> 12 monthly attrition

    def rate(self, name: str, cost_centre: str | None = None) -> float:
        if cost_centre and cost_centre in self.cc_overrides and name in self.cc_overrides[cost_centre]:
            v = self.cc_overrides[cost_centre][name]
            if v is not None and not pd.isna(v):
                return float(v)
        return float(getattr(self, name))

    @property
    def fx_factor(self) -> float:
        return self.fx_new_over_base()

    def fx_new_over_base(self) -> float:
        return self.fx_rate_new / self.fx_rate_base if self.fx_rate_base else 1.0

    def with_(self, **kw: Any) -> "Assumptions":
        return replace(self, **kw)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Assumptions":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


# --------------------------------------------------------------------------- driver formulas
def fixed_escalation(base: float, esc: float) -> float:
    return base * (1.0 + esc)


def revenue_linked(pct_of_revenue: float, projected_revenue: float) -> float:
    return pct_of_revenue * projected_revenue


def volume_linked(cost_per_unit: float, projected_units: float) -> float:
    return cost_per_unit * projected_units


def headcount_linked(cost_per_head: float, planned_headcount: float) -> float:
    return cost_per_head * planned_headcount


def step_weights(step_month: int, step_pct: float) -> np.ndarray:
    """Relative monthly profile: 1.0 before the step month, (1 + step) from it on."""
    w = np.ones(12)
    w[max(1, min(12, int(step_month))) - 1:] = 1.0 + step_pct
    return w


def step_fixed(base: float, step_month: int, step_pct: float) -> float:
    """Annual = base/12 x sum(profile); equals base when the step is 0."""
    return base / 12.0 * float(step_weights(step_month, step_pct).sum())


def manual(value: float) -> float:
    return float(value)


def zero_based(value: float | None) -> float | None:
    """None (left blank) until the user enters a figure."""
    return None if value is None or pd.isna(value) else float(value)


# --------------------------------------------------------------------------- rates from actuals
def derive_rates(ytd_lines: pd.DataFrame, n_months: int, units_ytd: float | None,
                 heads_avg_ytd: dict[str, float] | None) -> pd.DataFrame:
    """Rates derived from CY actuals (YTD) and shown next to each input.

    base_pct_of_revenue = YTD cost / YTD revenue (all revenue lines)
    cost_per_unit       = YTD cost / YTD units
    cost_per_head       = YTD cost / YTD average headcount of the line's cost centre,
                          annualised x (12 / months in YTD)
    ``ytd_lines`` needs KEY, account_group, ytd_actual.
    """
    revenue = float(ytd_lines.loc[ytd_lines["account_group"] == "Revenue", "ytd_actual"].sum())
    out = ytd_lines[[*KEY, "ytd_actual"]].copy()
    out["base_pct_of_revenue"] = out["ytd_actual"] / revenue if revenue else np.nan
    out["cost_per_unit"] = out["ytd_actual"] / units_ytd if units_ytd else np.nan
    hv = out["cost_centre"].map(heads_avg_ytd or {})
    out["cost_per_head"] = np.where(hv.notna() & (hv > 0), out["ytd_actual"] / hv * (12.0 / max(n_months, 1)), np.nan)
    return out.drop(columns="ytd_actual")


# --------------------------------------------------------------------------- headcount / volume
def read_headcount(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise a headcount file to cost_centre, period, opening, additions, attrition, closing."""
    d = df.copy()
    d.columns = [str(c).strip().lower().replace(" ", "_") for c in d.columns]
    need = {"cost_centre", "period", "opening", "additions", "attrition"}
    if not need <= set(d.columns):
        raise ValueError(f"Headcount file needs columns {sorted(need)}; found {sorted(d.columns)}")
    d["period"] = d["period"].map(parse_period)
    for c in ("opening", "additions", "attrition"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    d["cost_centre"] = d["cost_centre"].astype(str).str.strip()
    d["closing"] = d["opening"] + d["additions"] - d["attrition"]
    return d[["cost_centre", "period", "opening", "additions", "attrition", "closing"]]


def read_volume(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d.columns = [str(c).strip().lower().replace(" ", "_") for c in d.columns]
    unit_col = next((c for c in ("units", "volume", "qty", "quantity") if c in d.columns), None)
    if "period" not in d.columns or unit_col is None:
        raise ValueError("Volume file needs 'period' and 'units' columns.")
    out = pd.DataFrame({"period": d["period"].map(parse_period),
                        "units": pd.to_numeric(d[unit_col], errors="coerce")})
    return out.dropna().groupby("period", as_index=False)["units"].sum()


def cy_units(volume: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp) -> tuple[float, float, int]:
    """(units_ytd, units_full_year_estimate, ytd_months). Full year = sum if all 12 months exist, else annualised."""
    end = fy_start + pd.DateOffset(months=12)
    cy = volume[(volume["period"] >= fy_start) & (volume["period"] < end)]
    ytd = cy[cy["period"] <= cutoff]
    n = int(ytd["period"].nunique())
    ytd_units = float(ytd["units"].sum())
    full = float(cy["units"].sum()) if cy["period"].nunique() >= 12 else (ytd_units * 12.0 / n if n else 0.0)
    return ytd_units, full, n


def heads_avg_ytd(hc: pd.DataFrame, fy_start: pd.Timestamp, cutoff: pd.Timestamp) -> dict[str, float]:
    d = hc[(hc["period"] >= fy_start) & (hc["period"] <= cutoff)]
    return d.groupby("cost_centre")["closing"].mean().to_dict()


def last_closing(hc: pd.DataFrame, cutoff: pd.Timestamp) -> dict[str, float]:
    d = hc[hc["period"] <= cutoff].sort_values("period")
    return d.groupby("cost_centre")["closing"].last().to_dict()


def plan_headcount(a: Assumptions, cost_centres: list[str]) -> tuple[pd.DataFrame, dict[str, float]]:
    """FY+1 closing headcount by cost centre x month (1..12) and the average per cost centre."""
    rows, avg = {}, {}
    for cc in cost_centres:
        o = float(a.heads_open.get(cc, 0.0))
        add = np.array(a.heads_add.get(cc, [0.0] * 12), dtype=float)
        att = np.array(a.heads_attr.get(cc, [0.0] * 12), dtype=float)
        closing = o + np.cumsum(add - att)
        rows[cc] = closing
        avg[cc] = float(closing.mean())
    return pd.DataFrame(rows, index=range(1, 13)).T, avg
