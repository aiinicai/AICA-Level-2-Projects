"""Trend tables: measures over months, quarters, half-years or financial years.

Grouping rules: additive amounts are summed; headcount and rates are monthly
averages; a group where a field was never in the file stays blank.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.analytics.compare import OTHERS, period_groups
from core.analytics.dashboard import JOINERS, LEAVERS, is_additive, month_totals, plabel
from core.analytics.filters import dim_values
from core.analytics.summaries import HEADCOUNT
from core.consolidate import ConsolidationResult

PER_HEAD = " per head"


def trend_table(result: ConsolidationResult, df: pd.DataFrame, measures: list[str],
                periods: list[pd.Timestamp], grain: str = "Month") -> pd.DataFrame:
    """Index: period group labels (time order). Columns: Headcount, Joiners, Leavers, measures,
    '<measure> per head' (amount / headcount / months), and 'Months'."""
    mt = month_totals(result, df, measures, periods)
    groups = period_groups(result, grain)
    rows = []
    for label, months in groups.items():
        months = [m for m in months if m in mt.index]
        if not months:
            continue
        sub = mt.loc[months]
        row = {"Period": label, "Months": len(months), HEADCOUNT: float(sub[HEADCOUNT].mean()),
               JOINERS: sub[JOINERS].sum(min_count=1), LEAVERS: sub[LEAVERS].sum(min_count=1)}
        for m in measures:
            vals = sub[m]
            if vals.notna().any():
                row[m] = float(vals.sum()) if is_additive(result, m) else float(vals.mean())
            else:
                row[m] = np.nan
            months_in = int(vals.notna().sum())
            hc = row[HEADCOUNT]
            row[m + PER_HEAD] = (row[m] / months_in / hc if is_additive(result, m) else row[m] / hc) \
                if hc and months_in and pd.notna(row[m]) else np.nan
        rows.append(row)
    return pd.DataFrame(rows).set_index("Period") if rows else pd.DataFrame()


def growth(series: pd.Series) -> pd.Series:
    """Change % against the previous group (NaN where either side is blank or zero)."""
    prev = series.shift(1)
    return (series - prev) / prev.abs().replace(0, np.nan)


def dimension_trend(result: ConsolidationResult, df: pd.DataFrame, dim: str, measure: str,
                    periods: list[pd.Timestamp], top: int = 4) -> pd.DataFrame:
    """Months (rows) x dimension values (columns): the top values by total plus 'Others'.

    Colour follows the value, not its rank: callers keep the column order returned here.
    """
    sub = df[df["_period"].isin(periods)]
    if sub.empty or dim not in sub or measure not in sub:
        return pd.DataFrame()
    sub = sub.assign(_v=dim_values(sub, dim))
    pv = sub.pivot_table(index="_period", columns="_v", values=measure, aggfunc="sum", fill_value=0.0)
    pv = pv.reindex([p for p in periods if p in pv.index])
    order = pv.sum().sort_values(ascending=False).index.tolist()
    keep = order[:top]
    out = pv[keep].copy()
    if len(order) > top:
        out[f"{OTHERS} ({len(order) - top})"] = pv[order[top:]].sum(axis=1)
    out.index = [plabel(p) for p in out.index]
    return out
