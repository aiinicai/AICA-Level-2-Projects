"""Variance bridge: how a measure moved from a base month to a compare month.

Two views, both closing exactly (residual = 0 up to rounding):

``drivers`` - people and pay drivers
    Leavers       - their base-month amount leaves the total
    Joiners       - their compare-month amount is added
    Continuing employees, split where the data allows:
      Rate revision      (new rate - old rate) x base-month paid fraction
      Pay-days and other the rest of the regular-pay change (attendance, LOP, arrears)
      One-time payments  change in one-time components (leave encashment, gratuity...)
      Deductions         for net pay: minus the change in deductions
      Other              anything the split above does not explain
    Rows without a key   change in rows that have a blank key

``components`` - one step per component (earnings, deductions or rate parts),
    plus "Not itemised" for any difference between the total and its parts.

The residual is computed independently as (compare total - base total) - sum(steps)
and shown on screen; it must be 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.dashboard import plabel
from core.consolidate import ConsolidationResult
from core.models import MeasureGroup, Profile

TOL = 0.005


@dataclass
class BridgeStep:
    label: str
    amount: float
    people: Optional[int] = None
    note: str = ""
    keys: list[str] = field(default_factory=list)
    optional: bool = False  # hidden when zero (e.g. "Other", "Not itemised")


@dataclass
class Bridge:
    measure: str
    measure_label: str
    base: pd.Timestamp
    compare: pd.Timestamp
    mode: str
    start: float
    end: float
    steps: list[BridgeStep]

    @property
    def residual(self) -> float:
        return float(round(self.end - self.start - sum(s.amount for s in self.steps), 6))

    @property
    def closes(self) -> bool:
        return abs(self.residual) < TOL

    def table(self) -> pd.DataFrame:
        rows = [{"Step": f"{self.measure_label}, {plabel(self.base)}", "Amount": self.start, "People": None,
                 "Explanation": "starting total"}]
        rows += [{"Step": s.label, "Amount": s.amount, "People": s.people, "Explanation": s.note}
                 for s in self.steps]
        rows.append({"Step": f"{self.measure_label}, {plabel(self.compare)}", "Amount": self.end, "People": None,
                     "Explanation": "closing total"})
        rows.append({"Step": "Residual", "Amount": self.residual, "People": None,
                     "Explanation": "closing - starting - steps; must be 0"})
        return pd.DataFrame(rows)


# ------------------------------------------------------------------ helpers

def _components(result: ConsolidationResult, measure: str, profile: Optional[Profile]) -> list[tuple[str, int]]:
    """(component field, sign) whose sum should equal the measure, or [] if it has no parts."""
    fmap = result.field_map
    f = fmap[measure]

    def parts(group: MeasureGroup) -> list[str]:
        return [x.id for x in result.measures() if x.group == group and not x.total_of and not x.rate_of]

    if f.total_of in (MeasureGroup.EARNINGS, MeasureGroup.DEDUCTIONS):
        return [(c, 1) for c in parts(f.total_of)]
    if f.total_of == MeasureGroup.RATE:
        return [(x.id, 1) for x in result.measures() if x.group == MeasureGroup.RATE and not x.total_of]
    nc = profile.net_check if profile else None
    if nc and measure == nc.net and nc.gross in fmap and nc.deductions in fmap:
        return [(c, 1) for c in parts(MeasureGroup.EARNINGS)] + [(c, -1) for c in parts(MeasureGroup.DEDUCTIONS)]
    return []


def _by_key(df: pd.DataFrame, period: pd.Timestamp, cols: list[str]) -> pd.DataFrame:
    """Per-key sums for a month (rows with a blank key are excluded)."""
    sub = df[(df["_period"] == period) & (df["_key"] != "")]
    cols = [c for c in dict.fromkeys(cols) if c in sub]
    return sub.groupby("_key")[cols].sum(min_count=1).fillna(0.0) if len(sub) else pd.DataFrame(columns=cols)


def _total(df: pd.DataFrame, period: pd.Timestamp, col: str, keyed: Optional[bool] = None) -> float:
    sub = df[df["_period"] == period]
    if keyed is True:
        sub = sub[sub["_key"] != ""]
    elif keyed is False:
        sub = sub[sub["_key"] == ""]
    return float(sub[col].fillna(0).sum()) if col in sub else 0.0


def _rate_total_field(result: ConsolidationResult) -> Optional[str]:
    return next((f.id for f in result.measures() if f.total_of == MeasureGroup.RATE), None)


def _present(result: ConsolidationResult, fid: str, period: pd.Timestamp) -> bool:
    from core.analytics.summaries import present_in_period
    return present_in_period(result, fid, period)


# -------------------------------------------------------------------- build

def bridge(result: ConsolidationResult, df: pd.DataFrame, measure: str, base, compare,
           mode: str = "drivers", profile: Optional[Profile] = None) -> Bridge:
    """Build the bridge for a measure between two months of (filtered) data."""
    base, compare = pd.Timestamp(base), pd.Timestamp(compare)
    label = result.label(measure)
    start, end = _total(df, base, measure), _total(df, compare, measure)
    if mode == "components" and _components(result, measure, profile):
        steps = _component_steps(result, df, measure, base, compare, profile)
    else:
        mode = "drivers"
        steps = _driver_steps(result, df, measure, base, compare, profile)
    steps = [s for s in steps if not s.optional or abs(s.amount) >= TOL or (s.people or 0) > 0]
    return Bridge(measure, label, base, compare, mode, start, end, steps)


def _component_steps(result, df, measure, base, compare, profile) -> list[BridgeStep]:
    steps = []
    explained = 0.0
    for fid, sign in _components(result, measure, profile):
        a, b = _total(df, base, fid), _total(df, compare, fid)
        d = sign * (b - a)
        explained += d
        note = ""
        if not _present(result, fid, base):
            note = f"not in the {plabel(base)} file"
        elif not _present(result, fid, compare):
            note = f"not in the {plabel(compare)} file"
        name = result.label(fid) + (" (deduction)" if sign < 0 else "")
        steps.append(BridgeStep(name, d, note=note, optional=True))
    total = _total(df, compare, measure) - _total(df, base, measure)
    steps.append(BridgeStep("Not itemised", total - explained,
                            note="difference between the total column and the sum of its components",
                            optional=True))
    return steps


def _driver_steps(result, df, measure, base, compare, profile) -> list[BridgeStep]:
    fmap = result.field_map
    comps = _components(result, measure, profile)
    one_time = [c for c, s in comps if fmap[c].one_time]
    nc = profile.net_check if profile else None
    is_net = bool(nc and measure == nc.net)
    gross = nc.gross if is_net else (measure if fmap[measure].total_of == MeasureGroup.EARNINGS else None)
    ded = nc.deductions if is_net else None
    rate = _rate_total_field(result) if gross else None
    if rate and not (_present(result, rate, base) and _present(result, rate, compare)):
        rate = None
    cols = [measure] + one_time + [c for c in (gross, ded, rate) if c]
    A, B = _by_key(df, base, cols), _by_key(df, compare, cols)
    a_keys, b_keys = set(A.index), set(B.index)
    leavers, joiners, cont = sorted(a_keys - b_keys), sorted(b_keys - a_keys), sorted(a_keys & b_keys)

    steps = [
        BridgeStep("Leavers", -float(A.loc[leavers, measure].sum()) if leavers else 0.0, len(leavers),
                   f"in {plabel(base)}, not in {plabel(compare)}", leavers),
        BridgeStep("Joiners", float(B.loc[joiners, measure].sum()) if joiners else 0.0, len(joiners),
                   f"in {plabel(compare)}, not in {plabel(base)}", joiners),
    ]
    a, b = A.loc[cont], B.loc[cont]
    cont_delta = b[measure] - a[measure]
    explained = pd.Series(0.0, index=cont)

    if gross:
        ot_a = a[one_time].sum(axis=1) if one_time else pd.Series(0.0, index=cont)
        ot_b = b[one_time].sum(axis=1) if one_time else pd.Series(0.0, index=cont)
        reg_a, reg_b = a[gross] - ot_a, b[gross] - ot_b
        if rate:
            ra, rb = a[rate], b[rate]
            frac = np.where(ra > 0, reg_a / ra.where(ra > 0, 1), 0.0)
            rate_eff = pd.Series((rb - ra).to_numpy() * frac, index=cont)
            revised = rate_eff.index[(rb - ra).abs() >= TOL]
            steps.append(BridgeStep("Rate revision", float(rate_eff.sum()), len(revised),
                                    "change in monthly rate x share of the month paid in the base month",
                                    sorted(revised)))
            days = (reg_b - reg_a) - rate_eff
            explained += rate_eff
        else:
            days = reg_b - reg_a
        moved = days.index[days.abs() >= TOL]
        steps.append(BridgeStep("Pay-days and other regular pay" if rate else "Regular pay change",
                                float(days.sum()), len(moved),
                                "attendance / loss of pay, arrears and other regular components", sorted(moved)))
        explained += days
        ot = ot_b - ot_a
        if one_time:
            paid = ot.index[ot.abs() >= TOL]
            steps.append(BridgeStep("One-time payments", float(ot.sum()), len(paid),
                                    ", ".join(fmap[c].label for c in one_time), sorted(paid)))
            explained += ot
        if is_net and ded:
            dd = -(b[ded] - a[ded])
            moved = dd.index[dd.abs() >= TOL]
            steps.append(BridgeStep("Deductions change", float(dd.sum()), len(moved),
                                    f"minus the change in {fmap[ded].label}", sorted(moved)))
            explained += dd
        other = cont_delta - explained
        steps.append(BridgeStep("Other (continuing employees)", float(other.sum()),
                                int((other.abs() >= TOL).sum()),
                                f"rows where {fmap[measure].label} does not equal its parts", optional=True))
    else:
        moved = cont_delta.index[cont_delta.abs() >= TOL]
        steps.append(BridgeStep("Change for continuing IDs", float(cont_delta.sum()), len(moved),
                                f"change for IDs present in both months", sorted(moved)))

    unkeyed = _total(df, compare, measure, keyed=False) - _total(df, base, measure, keyed=False)
    if unkeyed:
        steps.append(BridgeStep("Rows without a key", unkeyed, note="rows whose primary key is blank", optional=True))
    return steps
