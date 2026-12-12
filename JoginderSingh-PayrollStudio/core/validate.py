"""Row- and file-level validation checks on the consolidated table.

Every check returns exception rows with lineage (file, sheet, Excel row). Rows
are never removed; exceptions only describe them.
"""

from __future__ import annotations

import calendar
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from core.models import CleaningRules, FieldRole, FieldType, MasterField, MeasureGroup, Profile
from core.periods import period_label

EXC_COLS = [
    "severity", "check", "period", "file", "sheet", "excel_row", "key", "name",
    "field", "value", "expected", "actual", "difference", "message",
]
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def empty_exceptions() -> pd.DataFrame:
    """An empty exceptions table with the standard columns."""
    return pd.DataFrame(columns=EXC_COLS)


def make_exceptions(
    df: pd.DataFrame,
    mask: pd.Series,
    severity: str,
    check: str,
    message: str | pd.Series,
    field: str = "",
    name_col: Optional[str] = None,
    value: Optional[pd.Series] = None,
    expected: Optional[pd.Series] = None,
    actual: Optional[pd.Series] = None,
) -> pd.DataFrame:
    """Build exception rows for ``df[mask]`` with lineage columns."""
    sub = df.loc[mask]
    if sub.empty:
        return empty_exceptions()
    out = pd.DataFrame({
        "severity": severity,
        "check": check,
        "period": sub["_period"].map(lambda p: period_label(p) if pd.notna(p) else ""),
        "file": sub["_file"],
        "sheet": sub["_sheet"],
        "excel_row": sub["_src_row"],
        "key": sub["_key"],
        "name": sub[name_col] if name_col and name_col in sub else "",
        "field": field,
        "value": value.loc[mask].astype(object) if value is not None else "",
        "expected": expected.loc[mask] if expected is not None else np.nan,
        "actual": actual.loc[mask] if actual is not None else np.nan,
        "message": message.loc[mask] if isinstance(message, pd.Series) else message,
    }, index=sub.index)
    out["difference"] = (pd.to_numeric(out["actual"], errors="coerce")
                         - pd.to_numeric(out["expected"], errors="coerce"))
    return out[EXC_COLS]


def _present(df: pd.DataFrame, presence: dict[str, set[str]], fid: str) -> pd.Series:
    srcs = [s for s, fields in presence.items() if fid in fields]
    return df["_source_id"].isin(srcs)


def check_totals(
    df: pd.DataFrame, fields: list[MasterField], presence: dict[str, set[str]],
    tol: float, name_col: Optional[str],
) -> list[pd.DataFrame]:
    """For each field with ``total_of = G``: sum of group G fields = total field."""
    out = []
    for total in [f for f in fields if f.total_of is not None]:
        members = [f.id for f in fields if f.group == total.total_of and f.role == FieldRole.MEASURE
                   and f.id != total.id and f.dtype == FieldType.NUMBER]
        if not members:
            continue
        computed = df[members].fillna(0).sum(axis=1)
        actual = df[total.id]
        mask = _present(df, presence, total.id) & ((computed - actual).abs() > tol)
        label = {MeasureGroup.EARNINGS: "earnings", MeasureGroup.DEDUCTIONS: "deductions",
                 MeasureGroup.RATE: "rate components"}.get(total.total_of, total.total_of.value)
        out.append(make_exceptions(
            df, mask, "error", f"Sum of {label} = {total.label}",
            f"Sum of {label} does not equal {total.label}", total.label, name_col,
            expected=computed, actual=actual,
        ))
    return out


def check_net(
    df: pd.DataFrame, fields: list[MasterField], profile: Profile,
    presence: dict[str, set[str]], tol: float, name_col: Optional[str],
) -> list[pd.DataFrame]:
    """gross - deductions = net."""
    nc = profile.net_check
    ids = {f.id: f for f in fields}
    if not nc or not all(x in ids for x in (nc.gross, nc.deductions, nc.net)):
        return []
    expected = df[nc.gross].fillna(0) - df[nc.deductions].fillna(0)
    actual = df[nc.net]
    mask = _present(df, presence, nc.net) & ((expected - actual).abs() > tol)
    g, d, n = ids[nc.gross].label, ids[nc.deductions].label, ids[nc.net].label
    return [make_exceptions(df, mask, "error", f"{g} - {d} = {n}",
                            f"{g} minus {d} does not equal {n}", n, name_col,
                            expected=expected, actual=actual)]


def check_keys(df: pd.DataFrame, has_key: bool, name_col: Optional[str]) -> list[pd.DataFrame]:
    """Blank keys and duplicate keys within a period."""
    if not has_key:
        return []
    blank = df["_key"].eq("")
    dup = ~blank & df.duplicated(["_period", "_key"], keep=False)
    return [
        make_exceptions(df, blank, "error", "Blank key", "Primary key is blank", "key", name_col),
        make_exceptions(df, dup, "error", "Duplicate key in month",
                        "The same key appears more than once in this month", "key", name_col),
    ]


def check_negative(
    df: pd.DataFrame, fields: list[MasterField], presence: dict[str, set[str]],
    name_col: Optional[str], net_field: Optional[str],
) -> list[pd.DataFrame]:
    """Negative values in measure fields (warnings)."""
    out = []
    for f in fields:
        if f.role != FieldRole.MEASURE or f.dtype != FieldType.NUMBER:
            continue
        mask = _present(df, presence, f.id) & (df[f.id] < 0)
        msg = ("Net pay is negative (recoveries exceed earnings)" if f.id == net_field
               else f"{f.label} is negative")
        out.append(make_exceptions(df, mask, "warning", "Negative value", msg, f.label, name_col,
                                   actual=df[f.id]))
    return out


def check_names(df: pd.DataFrame, name_col: Optional[str], has_key: bool) -> list[pd.DataFrame]:
    """One key with different names across months."""
    if not (has_key and name_col and name_col in df):
        return []
    norm = df[name_col].fillna("").astype(str).str.casefold().str.split().str.join(" ")
    sub = pd.DataFrame({"k": df["_key"], "n": norm})
    sub = sub[sub["k"] != ""]
    counts = sub.groupby("k")["n"].nunique()
    bad_keys = set(counts[counts > 1].index)
    if not bad_keys:
        return []
    variants = df[df["_key"].isin(bad_keys)].groupby("_key")[name_col].agg(
        lambda s: " / ".join(sorted({str(x) for x in s.dropna()})))
    mask = df["_key"].isin(bad_keys)
    msg = df["_key"].map(lambda k: f"Different names for this key: {variants.get(k, '')}")
    return [make_exceptions(df, mask, "warning", "Name differs across months", msg, "name", name_col)]


def check_leaving_date(df: pd.DataFrame, field: Optional[MasterField], name_col: Optional[str]) -> list[pd.DataFrame]:
    """Leaving date after the end of the period it is reported in."""
    if field is None or field.id not in df:
        return []
    period_end = df["_period"].map(
        lambda p: p + pd.offsets.MonthEnd(0) if pd.notna(p) else pd.NaT)
    mask = df[field.id].notna() & (df[field.id] > period_end)
    return [make_exceptions(df, mask, "warning", f"{field.label} after period end",
                            f"{field.label} falls after the end of the month it is reported in",
                            field.label, name_col, value=df[field.id].dt.strftime("%d-%b-%Y"))]


def check_period_column(df: pd.DataFrame, fields: list[MasterField], name_col: Optional[str]) -> list[pd.DataFrame]:
    """Month column value differs from the confirmed file period."""
    pf = next((f for f in fields if f.period_field and f.dtype == FieldType.DATE), None)
    if pf is None or pf.id not in df:
        return []
    col = df[pf.id]
    mask = col.notna() & ((col.dt.year != df["_period"].dt.year) | (col.dt.month != df["_period"].dt.month))
    return [make_exceptions(df, mask, "warning", "Month column differs from file period",
                            "Row's Month value is not the confirmed period of its file", pf.label, name_col,
                            value=col.dt.strftime("%b-%y"))]


def sort_exceptions(exc: pd.DataFrame) -> pd.DataFrame:
    """Errors first, then warnings, then info; stable within."""
    if exc.empty:
        return empty_exceptions()
    order = exc["severity"].map(SEVERITY_ORDER).fillna(9)
    return exc.assign(_o=order).sort_values(["_o", "check", "period", "file", "excel_row"],
                                            kind="stable").drop(columns="_o").reset_index(drop=True)


def run_checks(
    df: pd.DataFrame,
    fields: list[MasterField],
    profile: Profile,
    rules: CleaningRules,
    presence: dict[str, set[str]],
    has_key: bool,
) -> list[pd.DataFrame]:
    """Run every configured check; returns a list of exception tables."""
    name_col = profile.name_field if profile.name_field and profile.name_field in df else None
    tol = rules.amount_tolerance
    leave = next((f for f in fields if f.id == profile.leaving_date_field), None)
    out: list[pd.DataFrame] = []
    out += check_totals(df, fields, presence, tol, name_col)
    out += check_net(df, fields, profile, presence, tol, name_col)
    out += check_keys(df, has_key, name_col)
    if rules.flag_negative:
        out += check_negative(df, fields, presence, name_col, profile.net_check.net if profile.net_check else None)
    out += check_names(df, name_col, has_key)
    out += check_leaving_date(df, leave, name_col)
    out += check_period_column(df, fields, name_col)
    return out


def summarise_exceptions(exc: pd.DataFrame) -> pd.DataFrame:
    """Count of exceptions by severity and check."""
    if exc.empty:
        return pd.DataFrame(columns=["severity", "check", "count"])
    s = exc.groupby(["severity", "check"]).size().reset_index(name="count")
    s["_o"] = s["severity"].map(SEVERITY_ORDER)
    return s.sort_values(["_o", "count"], ascending=[True, False]).drop(columns="_o").reset_index(drop=True)


def month_days(p) -> int:
    """Calendar days in the month of ``p``."""
    return calendar.monthrange(p.year, p.month)[1]


def iter_check_names() -> Iterable[str]:  # pragma: no cover - documentation helper
    """Names of all checks (for the UI help text)."""
    return [
        "Sum of earnings = gross", "Sum of deductions = gross deductions", "Sum of rates = rate total",
        "Gross - deductions = net", "Blank key", "Duplicate key in month", "Negative value",
        "Text in numeric column", "Unparseable date", "Value not in value map",
        "Name differs across months", "Leaving date after period end",
        "Month column differs from file period", "Row excluded at import",
    ]
