"""Key analysis: the population of primary keys (employees) across months.

Aggregates (status counts, revision counts, change bands) need no personal
data. Lists of IDs and names are returned too, but pages show them only when
"Show employee detail" is on.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.dashboard import plabel
from core.analytics.filters import dim_values
from core.consolidate import ConsolidationResult
from core.models import MeasureGroup

STATUSES = ["Every month", "Joined in range", "Left in range", "Joined and left", "Gap in months"]
BANDS = [(-np.inf, -0.10, "below -10%"), (-0.10, -0.02, "-10% to -2%"), (-0.02, 0.02, "-2% to +2%"),
         (0.02, 0.10, "+2% to +10%"), (0.10, np.inf, "above +10%")]


def _keyed(df: pd.DataFrame, periods: list[pd.Timestamp]) -> pd.DataFrame:
    return df[df["_period"].isin(periods) & (df["_key"] != "")]


def population(df: pd.DataFrame, periods: list[pd.Timestamp]) -> pd.DataFrame:
    """One row per key: first / last month seen, months present, and a status.

    Status: every month; joined in range (first seen after the first month); left
    in range (last seen before the last month); joined and left; gap in months
    (present at both ends but missing in between).
    """
    cols = ["key", "First", "Last", "Months present", "Status"]
    sub = _keyed(df, periods)
    if sub.empty:
        return pd.DataFrame(columns=cols)
    idx = {p: i for i, p in enumerate(periods)}
    g = sub.groupby("_key")["_period"].agg(["min", "max", "nunique"])
    first_i = g["min"].map(idx)
    last_i = g["max"].map(idx)
    n_all = len(periods)
    joined = first_i > 0
    left = last_i < n_all - 1
    span = last_i - first_i + 1
    status = np.select(
        [joined & left, joined, left, g["nunique"] == n_all, g["nunique"] < span],
        ["Joined and left", "Joined in range", "Left in range", "Every month", "Gap in months"],
        default="Gap in months")
    return pd.DataFrame({"key": g.index, "First": g["min"].map(plabel).to_numpy(),
                         "Last": g["max"].map(plabel).to_numpy(), "Months present": g["nunique"].to_numpy(),
                         "Status": status})[cols]


def status_counts(pop: pd.DataFrame) -> pd.DataFrame:
    c = pop["Status"].value_counts()
    return pd.DataFrame({"Status": STATUSES, "People": [int(c.get(s, 0)) for s in STATUSES]})


def rate_field(result: ConsolidationResult) -> Optional[str]:
    """The total monthly rate field (e.g. RATEGROSSTOTAL), if the profile has one."""
    return next((f.id for f in result.measures() if f.total_of == MeasureGroup.RATE), None)


def rate_revisions(df: pd.DataFrame, rate: str, periods: list[pd.Timestamp]) -> pd.DataFrame:
    """Each change of a key's rate against that key's previous month present.

    Columns: key, Period, Old rate, New rate, Change, Change %.
    """
    cols = ["key", "Period", "_period", "Old rate", "New rate", "Change", "Change %"]
    sub = _keyed(df, periods)
    if sub.empty or rate not in sub:
        return pd.DataFrame(columns=cols)
    s = sub.groupby(["_key", "_period"])[rate].sum(min_count=1).dropna().reset_index().sort_values(["_key", "_period"])
    s["prev"] = s.groupby("_key")[rate].shift(1)
    ch = s[s["prev"].notna() & ((s[rate] - s["prev"]).abs() >= 0.5)].copy()
    ch["Change"] = ch[rate] - ch["prev"]
    ch["Change %"] = np.where(ch["prev"] > 0, ch["Change"] / ch["prev"].where(ch["prev"] > 0, 1), np.nan)
    out = pd.DataFrame({"key": ch["_key"], "Period": ch["_period"].map(plabel), "_period": ch["_period"],
                        "Old rate": ch["prev"], "New rate": ch[rate], "Change": ch["Change"],
                        "Change %": ch["Change %"]})
    return out[cols].reset_index(drop=True)


def revision_summary(rev: pd.DataFrame, periods: list[pd.Timestamp]) -> pd.DataFrame:
    """Per month: people revised, increases, decreases, total monthly rate change, median change %."""
    rows = []
    for p in periods:
        r = rev[rev["_period"] == p]
        rows.append({"Period": plabel(p), "People revised": len(r), "Increases": int((r["Change"] > 0).sum()),
                     "Decreases": int((r["Change"] < 0).sum()), "Monthly rate change": float(r["Change"].sum()),
                     "Median change %": float(r["Change %"].median()) if len(r) else np.nan})
    return pd.DataFrame(rows)


def movers(df: pd.DataFrame, measure: str, base, compare) -> pd.DataFrame:
    """Per key: amount in base and compare month, change, change %, and movement status."""
    base, compare = pd.Timestamp(base), pd.Timestamp(compare)
    cols = ["key", "Status", "A", "B", "Change", "Change %"]
    a = _keyed(df, [base]).groupby("_key")[measure].sum(min_count=1)
    b = _keyed(df, [compare]).groupby("_key")[measure].sum(min_count=1)
    t = pd.concat([a.rename("A"), b.rename("B")], axis=1)
    if t.empty:
        return pd.DataFrame(columns=cols)
    in_a, in_b = t.index.isin(a.index), t.index.isin(b.index)
    t["Status"] = np.select([in_a & in_b, in_b], ["Continuing", "Joiner"], default="Leaver")
    t = t.fillna({"A": 0.0, "B": 0.0})
    t["Change"] = t["B"] - t["A"]
    t["Change %"] = np.where((t["Status"] == "Continuing") & (t["A"] != 0),
                             t["Change"] / t["A"].abs().replace(0, np.nan), np.nan)
    t = t.reset_index().rename(columns={"index": "key", "_key": "key"})
    return t[cols].sort_values("Change", key=lambda s: s.abs(), ascending=False).reset_index(drop=True)


def change_bands(mv: pd.DataFrame) -> pd.DataFrame:
    """Continuing employees counted by size of change (no IDs)."""
    c = mv[(mv["Status"] == "Continuing") & mv["Change %"].notna()]["Change %"]
    rows = [{"Band": name, "People": int(((c >= lo) & (c < hi)).sum())} for lo, hi, name in BANDS]
    return pd.DataFrame(rows)


def attach(df: pd.DataFrame, table: pd.DataFrame, fields: list[str], period=None) -> pd.DataFrame:
    """Add display columns (name, department...) for each key from its latest (or given) month."""
    if table.empty:
        return table
    src = df[df["_key"] != ""]
    if period is not None:
        src = src[src["_period"] == pd.Timestamp(period)]
    src = src.sort_values("_period").drop_duplicates("_key", keep="last").set_index("_key")
    out = table.copy()
    for f in fields:
        if f in src:
            vals = dim_values(src, f)
            out[f] = out["key"].map(vals)
    return out


def history(result: ConsolidationResult, df: pd.DataFrame, key: str, fields: list[str]) -> pd.DataFrame:
    """Month-by-month rows of one key (all its rows), with the chosen fields."""
    sub = df[df["_key"] == key].sort_values("_period")
    cols = ["_period"] + [f for f in fields if f in sub]
    out = sub[cols].copy()
    out["_period"] = out["_period"].map(plabel)
    return out.rename(columns={"_period": "Period"} | {f: result.label(f) for f in fields})
