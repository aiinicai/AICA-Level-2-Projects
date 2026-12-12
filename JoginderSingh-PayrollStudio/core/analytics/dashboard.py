"""Calculations behind the Executive dashboard.

Rules kept here:
- Headcount is distinct primary keys per month; it is never added across months.
  Across a range it is shown as an average or as the closing value.
- A measure absent from every file of a month is "not in file" (NaN), not 0.
- Rate fields describe a monthly rate; they are never summed across months.
- Joiners / leavers compare keys of a month with the previous month in the data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.filters import dim_values
from core.analytics.summaries import HEADCOUNT, headcount, present_in_period
from core.consolidate import ConsolidationResult
from core.fmt import money, pct
from core.models import MeasureGroup, Profile
from core.periods import period_label

JOINERS = "Joiners"
LEAVERS = "Leavers"
OTHERS = "Others"


# ------------------------------------------------------------------ basics

def plabel(p) -> str:
    """'Apr-26' for a Timestamp / date."""
    return period_label(pd.Timestamp(p).date())


def key_measures(result: ConsolidationResult, profile: Optional[Profile] = None, limit: int = 5) -> list[str]:
    """Headline measures: the profile's key measures that exist, else totals, else the first measures."""
    fmap = result.field_map
    ks = [m for m in (profile.key_measures if profile else []) if m in fmap and not fmap[m].ignored]
    if ks:
        return ks
    ms = result.measures()
    totals = [f.id for f in ms if f.group == MeasureGroup.TOTAL or f.total_of]
    return (totals or [f.id for f in ms])[:limit]


def amount_measures(result: ConsolidationResult, measures: list[str]) -> list[str]:
    """Measures that are money (not attendance, not rates)."""
    fmap = result.field_map
    return [m for m in measures if fmap[m].group not in (MeasureGroup.ATTENDANCE, MeasureGroup.RATE)
            and fmap[m].total_of != MeasureGroup.RATE]


def is_additive(result: ConsolidationResult, fid: str) -> bool:
    """False for rates (and their totals): a monthly rate is not added across months."""
    f = result.field_map[fid]
    return not (f.group == MeasureGroup.RATE or f.total_of == MeasureGroup.RATE or f.rate_of)


def range_periods(result: ConsolidationResult, start=None, end=None) -> list[pd.Timestamp]:
    """Periods of the result within an inclusive range."""
    out = []
    for p in result.periods:
        if start is not None and p < pd.Timestamp(start):
            continue
        if end is not None and p > pd.Timestamp(end):
            continue
        out.append(pd.Timestamp(p))
    return out


def previous_period(result: ConsolidationResult, period) -> Optional[pd.Timestamp]:
    """The period before ``period`` in the data (may be more than one month back)."""
    ps = [pd.Timestamp(p) for p in result.periods if pd.Timestamp(p) < pd.Timestamp(period)]
    return ps[-1] if ps else None


def keys_of(df: pd.DataFrame, period) -> set[str]:
    k = df.loc[df["_period"] == pd.Timestamp(period), "_key"]
    return set(k[k != ""])


def measure_total(result: ConsolidationResult, df: pd.DataFrame, fid: str, period) -> float:
    """Sum of a measure in a month; NaN when the field is not in any file of the month."""
    if not present_in_period(result, fid, pd.Timestamp(period)):
        return np.nan
    return float(df.loc[df["_period"] == pd.Timestamp(period), fid].fillna(0).sum())


# ----------------------------------------------------------- month table

def month_totals(result: ConsolidationResult, df: pd.DataFrame, measures: list[str],
                 periods: list[pd.Timestamp]) -> pd.DataFrame:
    """Index: periods. Columns: Headcount, Joiners, Leavers, measures (NaN = not in file).

    ``df`` is the filtered data; ``result`` supplies field presence and the
    previous month used for joiners / leavers (NaN for the first month in the data).
    """
    rows = []
    for p in periods:
        sub = df[df["_period"] == p]
        row = {"Period": p, HEADCOUNT: headcount(sub) if len(sub) else 0}
        prev = previous_period(result, p)
        if prev is None or not result.primary_key:
            row[JOINERS] = row[LEAVERS] = np.nan
        else:
            cur, old = keys_of(df, p), keys_of(df, prev)
            row[JOINERS], row[LEAVERS] = len(cur - old), len(old - cur)
        for m in measures:
            row[m] = measure_total(result, df, m, p)
        rows.append(row)
    cols = ["Period", HEADCOUNT, JOINERS, LEAVERS] + measures
    return pd.DataFrame(rows, columns=cols).set_index("Period")


# -------------------------------------------------------------- snapshot

@dataclass
class KpiValue:
    """One KPI for a month with its change against the previous month."""

    fid: str
    label: str
    value: float
    prev: float = np.nan
    is_count: bool = False

    @property
    def delta(self) -> float:
        return self.value - self.prev if pd.notna(self.value) and pd.notna(self.prev) else np.nan

    @property
    def change(self) -> float:
        d = self.delta
        return d / abs(self.prev) if pd.notna(d) and self.prev else np.nan


@dataclass
class Movement:
    """Headcount movement between two months (keys)."""

    period: pd.Timestamp
    prev: Optional[pd.Timestamp]
    opening: int
    joiners: int
    leavers: int
    closing: int
    joiner_keys: list[str] = field(default_factory=list)
    leaver_keys: list[str] = field(default_factory=list)


def movement(result: ConsolidationResult, df: pd.DataFrame, period) -> Movement:
    """Opening (previous month) + joiners - leavers = closing."""
    p = pd.Timestamp(period)
    prev = previous_period(result, p)
    cur = keys_of(df, p)
    old = keys_of(df, prev) if prev is not None else set()
    if prev is None:
        return Movement(p, None, 0, 0, 0, len(cur))
    j, l_ = sorted(cur - old), sorted(old - cur)
    return Movement(p, prev, len(old), len(j), len(l_), len(cur), j, l_)


def snapshot(result: ConsolidationResult, df: pd.DataFrame, period, measures: list[str]) -> list[KpiValue]:
    """Headcount, the measures and average amount per head for a month vs the previous month."""
    p = pd.Timestamp(period)
    prev = previous_period(result, p)

    def hc(q):
        if q is None:
            return np.nan
        sub = df[df["_period"] == q]
        return float(headcount(sub)) if len(sub) else 0.0

    out = [KpiValue(HEADCOUNT, HEADCOUNT, hc(p), hc(prev), is_count=True)]
    for m in measures:
        out.append(KpiValue(m, result.label(m), measure_total(result, df, m, p),
                            measure_total(result, df, m, prev) if prev is not None else np.nan))
    money = amount_measures(result, measures)
    gross = next((m for m in money if result.field_map[m].total_of == MeasureGroup.EARNINGS), None)
    gross = gross or (money[0] if money else None)
    if gross:
        cur_avg = out[[k.fid for k in out].index(gross)].value / out[0].value if out[0].value else np.nan
        prv = out[[k.fid for k in out].index(gross)].prev
        prev_avg = prv / out[0].prev if pd.notna(prv) and out[0].prev else np.nan
        out.append(KpiValue(f"{gross}_PER_HEAD", f"{result.label(gross)} per head", cur_avg, prev_avg))
    return out


# --------------------------------------------------------- compositions

def component_mix(result: ConsolidationResult, df: pd.DataFrame, period,
                  group: MeasureGroup = MeasureGroup.EARNINGS) -> pd.DataFrame:
    """Components of a group (e.g. Earnings) for a month: field, label, amount, share, one_time.

    Totals and rates are excluded; components not in any file of the month are left out.
    """
    fmap = result.field_map
    rows = []
    for f in result.measures():
        if f.group != group or f.total_of or f.rate_of:
            continue
        v = measure_total(result, df, f.id, period)
        if pd.isna(v):
            continue
        rows.append({"field": f.id, "label": f.label, "amount": v, "one_time": f.one_time})
    out = pd.DataFrame(rows, columns=["field", "label", "amount", "one_time"])
    total = out["amount"].sum()
    out["share"] = out["amount"] / total if total else np.nan
    return out.sort_values("amount", ascending=False, key=lambda s: s.abs()).reset_index(drop=True)


def by_dimension(result: ConsolidationResult, df: pd.DataFrame, dim: str, measure: str, period,
                 top: int = 10) -> pd.DataFrame:
    """Value, Headcount, amount, share for one month; the tail folds into 'Others'."""
    sub = df[df["_period"] == pd.Timestamp(period)]
    cols = ["Value", HEADCOUNT, "amount", "share"]
    if sub.empty or dim not in sub:
        return pd.DataFrame(columns=cols)
    g = sub.assign(_v=dim_values(sub, dim)).groupby("_v")
    amt = g[measure].sum(min_count=0) if measure in sub else pd.Series(0.0, index=g.size().index)
    hc = g["_key"].agg(lambda k: k[k != ""].nunique() if (k != "").any() else len(k))
    t = pd.DataFrame({"Value": amt.index, HEADCOUNT: hc.values, "amount": amt.fillna(0).values})
    t = t.sort_values("amount", ascending=False).reset_index(drop=True)
    if len(t) > top:
        head, tail = t.iloc[: top - 1], t.iloc[top - 1:]
        others = pd.DataFrame([{"Value": f"{OTHERS} ({len(tail)})", HEADCOUNT: int(tail[HEADCOUNT].sum()),
                                "amount": float(tail["amount"].sum())}])
        t = pd.concat([head, others], ignore_index=True)
    total = t["amount"].sum()
    t["share"] = t["amount"] / total if total else np.nan
    return t[cols]


def one_time_total(result: ConsolidationResult, df: pd.DataFrame, period) -> tuple[float, list[str]]:
    """Total of one-time components paid in a month and the names of those paid."""
    total, names = 0.0, []
    for f in result.measures():
        if not f.one_time:
            continue
        v = measure_total(result, df, f.id, period)
        if pd.notna(v) and v != 0:
            total += v
            names.append(f.label)
    return total, names


# -------------------------------------------------------------- insights

def _amt(v: float, unit: str) -> str:
    return money(v, unit)


def insights(result: ConsolidationResult, df: pd.DataFrame, period, measures: list[str],
             dims: list[str], unit: str = "Lakhs") -> list[str]:
    """Short, factual sentences for the selected month (no forecasts, no opinions)."""
    p = pd.Timestamp(period)
    prev = previous_period(result, p)
    pl = plabel(p)
    out: list[str] = []
    snap = {k.fid: k for k in snapshot(result, df, p, measures)}
    money = amount_measures(result, measures)
    for m in money[:3]:
        k = snap[m]
        if pd.isna(k.value):
            continue
        if pd.notna(k.delta) and prev is not None:
            way = "up" if k.delta > 0 else "down" if k.delta < 0 else "unchanged"
            chg = "" if way == "unchanged" else f" {way} {pct(abs(k.change))} ({_amt(abs(k.delta), unit)})"
            out.append(f"{k.label} {_amt(k.value, unit)} in {pl},{chg or ' unchanged'} vs {plabel(prev)}.")
        else:
            out.append(f"{k.label} {_amt(k.value, unit)} in {pl}.")
    mv = movement(result, df, p)
    if mv.prev is not None and result.primary_key:
        net = mv.closing - mv.opening
        out.append(f"Headcount {mv.closing:,} ({net:+,}): {mv.joiners:,} joined and {mv.leavers:,} left "
                   f"since {plabel(mv.prev)}.")
    elif result.primary_key:
        out.append(f"Headcount {mv.closing:,} in {pl} (first month in the data).")
    if prev is not None:
        best = None
        for f in result.measures():
            if f.total_of or f.rate_of or f.group not in (MeasureGroup.EARNINGS, MeasureGroup.DEDUCTIONS):
                continue
            a, b = measure_total(result, df, f.id, p), measure_total(result, df, f.id, prev)
            if pd.isna(a) and pd.isna(b):
                continue
            d = (0 if pd.isna(a) else a) - (0 if pd.isna(b) else b)
            if best is None or abs(d) > abs(best[1]):
                best = (f, d, a, b)
        if best and best[1]:
            f, d, a, b = best
            note = " (not in the earlier file)" if pd.isna(b) else " (not in this month's file)" if pd.isna(a) else ""
            out.append(f"Largest component change: {f.label} {'+' if d > 0 else '-'}{_amt(abs(d), unit)}{note}.")
    ot, names = one_time_total(result, df, p)
    if ot:
        out.append(f"One-time payments of {_amt(ot, unit)} in {pl}: {', '.join(names)}.")
    if dims and money:
        t = by_dimension(result, df, dims[0], money[0], p, top=50)
        if len(t) > 1 and pd.notna(t["share"].iloc[0]):
            out.append(f"Largest {result.label(dims[0])}: {t['Value'].iloc[0]} with {pct(t['share'].iloc[0])} "
                       f"of {result.label(money[0])}.")
    return out
