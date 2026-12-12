"""Month and dimension summaries of a consolidation result.

Headcount = distinct primary keys (row count when no key is defined). It is
never added across months.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from core.consolidate import ConsolidationResult
from core.periods import period_label

HEADCOUNT = "Headcount"


def headcount(df: pd.DataFrame) -> int:
    """Distinct non-blank keys (or rows when there is no key)."""
    keys = df["_key"]
    if (keys == "").all():
        return int(len(df))
    return int(keys[keys != ""].nunique())


def present_in_period(result: ConsolidationResult, fid: str, period: pd.Timestamp) -> bool:
    """True when at least one source of the period contains the field."""
    srcs = result.sources.loc[result.sources["period"] == period, "source_id"]
    return any(fid in result.presence.get(s, set()) for s in srcs)


def month_summary(result: ConsolidationResult, measures: Optional[list[str]] = None) -> pd.DataFrame:
    """Rows: headcount + measures; columns: periods. NaN means 'not in file'."""
    df = result.data
    ms = measures or [f.id for f in result.measures()]
    periods = result.periods
    out = {}
    for p in periods:
        sub = df[df["_period"] == p]
        col = {HEADCOUNT: headcount(sub)}
        for fid in ms:
            col[fid] = float(sub[fid].fillna(0).sum()) if present_in_period(result, fid, p) else np.nan
        out[period_label(pd.Timestamp(p).date())] = col
    table = pd.DataFrame(out)
    table.index.name = "Measure"
    return table


def dimension_summary(
    result: ConsolidationResult,
    dimensions: Optional[list[str]] = None,
    measures: Optional[list[str]] = None,
) -> pd.DataFrame:
    """Long table: Dimension, Value, Period, Headcount, measure totals."""
    df = result.data
    fmap = result.field_map
    dims = [d for d in (dimensions or [f.id for f in result.dimensions()]) if d in df and not fmap[d].sensitive]
    ms = measures or [f.id for f in result.measures()]
    frames = []
    for d in dims:
        g = df.assign(_v=df[d].fillna("(blank)").astype(str)).groupby(["_v", "_period"], sort=True)
        agg = g[ms].sum(min_count=0) if ms else pd.DataFrame(index=g.size().index)
        hc = g["_key"].agg(lambda k: k[k != ""].nunique() if (k != "").any() else len(k))
        part = agg.assign(**{HEADCOUNT: hc}).reset_index()
        part.insert(0, "Dimension", fmap[d].label)
        frames.append(part.rename(columns={"_v": "Value", "_period": "Period"}))
    if not frames:
        return pd.DataFrame(columns=["Dimension", "Value", "Period", HEADCOUNT] + ms)
    out = pd.concat(frames, ignore_index=True)
    return out[["Dimension", "Value", "Period", HEADCOUNT] + ms]


def overview(result: ConsolidationResult) -> dict[str, float]:
    """Headline numbers for the consolidation page."""
    df = result.data
    by_p = [headcount(df[df["_period"] == p]) for p in result.periods]
    return {
        "rows": float(len(df)),
        "sources": float(len(result.sources)),
        "periods": float(len(result.periods)),
        "closing_headcount": float(by_p[-1]) if by_p else 0.0,
        "average_headcount": float(np.mean(by_p)) if by_p else 0.0,
    }
