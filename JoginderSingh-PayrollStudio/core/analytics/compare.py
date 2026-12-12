"""Period-vs-period comparison: months, quarters, half-years or financial years.

For a selection of several months:
- additive amounts are totals over the months;
- headcount is the monthly average of distinct keys (never added across months);
- rates (and their totals) are monthly averages, never summed;
- a field absent from every file of the selection is "not in file" (NaN).
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.dashboard import is_additive, measure_total, plabel
from core.analytics.filters import dim_values
from core.analytics.summaries import HEADCOUNT, headcount
from core.consolidate import ConsolidationResult
from core.models import MeasureGroup

GRAINS = ["Month", "Quarter", "Half-year", "Financial year"]
OTHERS = "Others"


def period_groups(result: ConsolidationResult, grain: str) -> "OrderedDict[str, list[pd.Timestamp]]":
    """Selectable periods at a grain, in time order: label -> months."""
    src = result.data[["_period", "_fy", "_fq", "_fh"]].drop_duplicates().sort_values("_period")
    out: OrderedDict[str, list[pd.Timestamp]] = OrderedDict()
    for p, fy, fq, fh in src.itertuples(index=False):
        p = pd.Timestamp(p)
        label = {"Month": plabel(p), "Quarter": f"{fy} {fq}", "Half-year": f"{fy} {fh}",
                 "Financial year": str(fy)}[grain]
        out.setdefault(label, []).append(p)
    return out


def default_pair(groups: "OrderedDict[str, list]") -> tuple[str, str]:
    """Last two selectable periods (or the only one twice)."""
    keys = list(groups)
    return (keys[-2], keys[-1]) if len(keys) > 1 else (keys[0], keys[0])


# ----------------------------------------------------------------- values

def headcount_avg(df: pd.DataFrame, periods: list[pd.Timestamp]) -> float:
    """Average monthly headcount over the months (distinct keys per month)."""
    vals = [headcount(df[df["_period"] == p]) if (df["_period"] == p).any() else 0 for p in periods]
    return float(np.mean(vals)) if vals else np.nan


def measure_value(result: ConsolidationResult, df: pd.DataFrame, fid: str, periods: list[pd.Timestamp]) -> float:
    """Total over the months for additive measures; monthly average for rates. NaN when never in file."""
    vals = [measure_total(result, df, fid, p) for p in periods]
    present = [v for v in vals if pd.notna(v)]
    if not present:
        return np.nan
    return float(np.sum(present)) if is_additive(result, fid) else float(np.mean(present))


def basis(result: ConsolidationResult, fid: str, n_months: int) -> str:
    if n_months <= 1:
        return "month"
    return "total" if is_additive(result, fid) else "monthly average"


def _change(a: float, b: float) -> tuple[float, float]:
    if pd.isna(a) or pd.isna(b):
        return np.nan, np.nan
    d = b - a
    return d, (d / abs(a) if a else np.nan)


@dataclass
class Comparison:
    """Everything shown on the Comparison page (also used by the Phase 5 exports)."""

    label_a: str
    label_b: str
    periods_a: list[pd.Timestamp]
    periods_b: list[pd.Timestamp]
    measures: pd.DataFrame                       # Measure, field, basis, A, B, Change, Change %
    notes: list[str] = field(default_factory=list)


def compare(result: ConsolidationResult, df: pd.DataFrame, label_a: str, periods_a: list[pd.Timestamp],
            label_b: str, periods_b: list[pd.Timestamp], measures: list[str]) -> Comparison:
    """Headcount plus each measure for selection A and B."""
    rows = []
    a_hc, b_hc = headcount_avg(df, periods_a), headcount_avg(df, periods_b)
    d, pc = _change(a_hc, b_hc)
    multi = max(len(periods_a), len(periods_b)) > 1
    rows.append({"Measure": HEADCOUNT + (" (monthly average)" if multi else ""), "field": HEADCOUNT,
                 "Group": "", "basis": "monthly average" if multi else "month",
                 "A": a_hc, "B": b_hc, "Change": d, "Change %": pc})
    fmap = result.field_map
    for m in measures:
        a, b = measure_value(result, df, m, periods_a), measure_value(result, df, m, periods_b)
        d, pc = _change(a, b)
        f = fmap[m]
        rows.append({"Measure": f.label, "field": m, "Group": f.group.value if f.group else "",
                     "basis": basis(result, m, max(len(periods_a), len(periods_b))),
                     "A": a, "B": b, "Change": d, "Change %": pc})
    notes = []
    if len(periods_a) != len(periods_b):
        notes.append(f"{label_a} has {len(periods_a)} month(s) and {label_b} has {len(periods_b)}; totals "
                     "are not like-for-like. Compare monthly averages or per-head values instead.")
    return Comparison(label_a, label_b, periods_a, periods_b, pd.DataFrame(rows), notes)


def compare_by_dimension(result: ConsolidationResult, df: pd.DataFrame, dim: str, measure: str,
                         periods_a: list[pd.Timestamp], periods_b: list[pd.Timestamp],
                         top: int = 12) -> pd.DataFrame:
    """Value, A, B, Change, Change %, Headcount A / B (monthly averages); tail folded into Others."""
    cols = ["Value", "A", "B", "Change", "Change %", "Headcount A", "Headcount B"]
    if dim not in df or measure not in df:
        return pd.DataFrame(columns=cols)
    agg_mean = not is_additive(result, measure)

    def side(periods):
        sub = df[df["_period"].isin(periods)]
        if sub.empty:
            return pd.DataFrame(columns=["amount", "hc"])
        sub = sub.assign(_v=dim_values(sub, dim))
        per_month = sub.groupby(["_v", "_period"]).agg(
            amount=(measure, lambda s: s.fillna(0).sum()),
            hc=("_key", lambda k: k[k != ""].nunique() if (k != "").any() else len(k)))
        n = len(periods)
        g = per_month.groupby(level=0)
        amount = g["amount"].mean() if agg_mean else g["amount"].sum()
        return pd.DataFrame({"amount": amount, "hc": g["hc"].sum() / n})

    a, b = side(periods_a), side(periods_b)
    t = a.add_suffix("_a").join(b.add_suffix("_b"), how="outer").fillna(0.0)
    t = pd.DataFrame({"Value": t.index, "A": t["amount_a"].to_numpy(), "B": t["amount_b"].to_numpy(),
                      "Headcount A": t["hc_a"].to_numpy(), "Headcount B": t["hc_b"].to_numpy()})
    t["Change"] = t["B"] - t["A"]
    t = t.sort_values("Change", key=lambda s: s.abs(), ascending=False).reset_index(drop=True)
    if len(t) > top:
        head, tail = t.iloc[: top - 1], t.iloc[top - 1:]
        rest = tail[["A", "B", "Change", "Headcount A", "Headcount B"]].sum()
        t = pd.concat([head, pd.DataFrame([{"Value": f"{OTHERS} ({len(tail)})", **rest.to_dict()}])],
                      ignore_index=True)
    t["Change %"] = np.where(t["A"] != 0, t["Change"] / t["A"].abs().replace(0, np.nan), np.nan)
    return t[cols]


def compare_components(result: ConsolidationResult, df: pd.DataFrame, periods_a: list[pd.Timestamp],
                       periods_b: list[pd.Timestamp], groups=(MeasureGroup.EARNINGS, MeasureGroup.DEDUCTIONS)
                       ) -> pd.DataFrame:
    """Component lines (not totals, not rates) for A and B, with 'not in file' kept as NaN."""
    rows = []
    for f in result.measures():
        if f.group not in groups or f.total_of or f.rate_of:
            continue
        a, b = measure_value(result, df, f.id, periods_a), measure_value(result, df, f.id, periods_b)
        if pd.isna(a) and pd.isna(b):
            continue
        d = (0 if pd.isna(b) else b) - (0 if pd.isna(a) else a)
        rows.append({"Group": f.group.value, "Component": f.label, "field": f.id, "One-time": f.one_time,
                     "A": a, "B": b, "Change": d,
                     "Change %": d / abs(a) if pd.notna(a) and a else np.nan})
    return pd.DataFrame(rows, columns=["Group", "Component", "field", "One-time", "A", "B", "Change", "Change %"])


def per_head(comp: Comparison) -> pd.DataFrame:
    """Amounts per head (monthly average headcount), for unequal-length selections."""
    m = comp.measures.set_index("field")
    hc_a, hc_b = m.loc[HEADCOUNT, "A"], m.loc[HEADCOUNT, "B"]
    na, nb = len(comp.periods_a), len(comp.periods_b)
    rows = []
    for fid, r in m.iterrows():
        if fid == HEADCOUNT or r["basis"] == "monthly average":
            continue
        a = r["A"] / na / hc_a if hc_a and pd.notna(r["A"]) else np.nan
        b = r["B"] / nb / hc_b if hc_b and pd.notna(r["B"]) else np.nan
        d, pc = _change(a, b)
        rows.append({"Measure": f"{r['Measure']} per head per month", "field": fid, "A": a, "B": b,
                     "Change": d, "Change %": pc})
    return pd.DataFrame(rows, columns=["Measure", "field", "A", "B", "Change", "Change %"])


def pick(groups: "OrderedDict[str, list]", label: Optional[str]) -> list[pd.Timestamp]:
    return list(groups.get(label, []))
