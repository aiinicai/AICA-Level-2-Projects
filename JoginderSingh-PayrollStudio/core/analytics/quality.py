"""Data-quality views of a consolidation result: coverage, completeness, exceptions, reconciliation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.analytics.summaries import present_in_period
from core.consolidate import ConsolidationResult
from core.models import FieldType
from core.periods import period_label

SEVERITIES = ["error", "warning", "info"]


def _pl(p) -> str:
    return period_label(pd.Timestamp(p).date())


def presence_matrix(result: ConsolidationResult) -> pd.DataFrame:
    """Rows: field ids; columns: period labels; True when the field is in a file of that month."""
    periods = result.periods
    data = {_pl(p): [present_in_period(result, f.id, p) for f in result.fields] for p in periods}
    return pd.DataFrame(data, index=[f.id for f in result.fields])


def completeness(result: ConsolidationResult) -> pd.DataFrame:
    """Per field: rows where the field was in the file, how many are filled, and the fill rate.

    Numbers count a present-but-blank cell as 0 (filled); text and dates show real gaps.
    """
    df = result.data
    rows = []
    for f in result.fields:
        has = df["_source_id"].isin([s for s, fs in result.presence.items() if f.id in fs])
        n = int(has.sum())
        col = df.loc[has, f.id]
        if f.dtype == FieldType.TEXT:
            filled = int(col.map(lambda v: v is not None and not (isinstance(v, float) and np.isnan(v))
                                 and str(v).strip() != "").sum())
        else:
            filled = int(col.notna().sum())
        rows.append({"field": f.id, "Field": f.label, "Type": f.dtype.value, "Class": f.role.value,
                     "Months in file": int(sum(present_in_period(result, f.id, p) for p in result.periods)),
                     "Rows in file": n, "Filled": filled, "Blank": n - filled,
                     "Fill rate": filled / n if n else np.nan})
    return pd.DataFrame(rows)


def exceptions_matrix(result: ConsolidationResult, severities=("error", "warning")) -> pd.DataFrame:
    """Counts by check (rows) and period (columns, in period order)."""
    exc = result.exceptions
    exc = exc[exc["severity"].isin(severities)]
    cols = [_pl(p) for p in result.periods]
    if exc.empty:
        return pd.DataFrame(columns=cols)
    t = exc.pivot_table(index="check", columns="period", values="severity", aggfunc="count", fill_value=0)
    return t.reindex(columns=cols, fill_value=0).astype(int)


def flagged_rows(result: ConsolidationResult, severity: str) -> int:
    """Distinct consolidated rows (file, sheet, Excel row) with at least one exception of a severity."""
    exc = result.exceptions
    exc = exc[(exc["severity"] == severity) & exc["excel_row"].notna()]
    return int(exc[["file", "sheet", "excel_row"]].drop_duplicates().shape[0])


def recon_by_period(result: ConsolidationResult) -> pd.DataFrame:
    """Per period: files, rows loaded, rows consolidated, row and total differences, status."""
    rr = result.recon_rows
    if rr.empty:
        return pd.DataFrame(columns=["Period", "Files", "Rows loaded", "Rows consolidated", "Row difference",
                                     "Totals checked", "Totals with difference", "Status"])
    rt = result.recon_totals
    rows = []
    for p in [_pl(x) for x in result.periods]:
        r = rr[rr["Period"] == p]
        t = rt[rt["Period"] == p] if len(rt) else rt
        bad_t = int((t["Difference"].abs() >= 0.005).sum()) if len(t) else 0
        row_diff = int(r["Difference"].sum())
        rows.append({"Period": p, "Files": len(r), "Rows loaded": int(r["Rows loaded"].sum()),
                     "Rows consolidated": int(r["Rows consolidated"].sum()), "Row difference": row_diff,
                     "Totals checked": len(t), "Totals with difference": bad_t,
                     "Status": "OK" if row_diff == 0 and bad_t == 0 else "CHECK"})
    return pd.DataFrame(rows)


def quality_summary(result: ConsolidationResult) -> dict[str, float]:
    """Headline numbers for the Data Quality page."""
    n = len(result.data)
    err_rows = flagged_rows(result, "error")
    warn_rows = flagged_rows(result, "warning")
    pm = presence_matrix(result)
    return {
        "rows": float(n),
        "errors": float(result.count("error")),
        "warnings": float(result.count("warning")),
        "info": float(result.count("info")),
        "error_rows": float(err_rows),
        "warning_rows": float(warn_rows),
        "clean_share": (n - err_rows) / n if n else np.nan,
        "fields": float(len(pm)),
        "fields_every_month": float(pm.all(axis=1).sum()) if len(pm.columns) else 0.0,
        "recon_ok": float(result.recon_ok),
    }
