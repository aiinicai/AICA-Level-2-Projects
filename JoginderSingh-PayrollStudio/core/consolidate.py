"""Consolidation: mapped sources -> one typed table with lineage, checks and reconciliation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

import numpy as np
import pandas as pd

from core.clean import convert_field, raw_key, to_number
from core.ingest import SheetTable
from core.log import get_logger
from core.mapping import MappingState
from core.models import CleaningRules, FieldRole, FieldType, MasterField, Profile
from core.periods import fy_half, fy_label, fy_quarter, period_label
from core.validate import (
    EXC_COLS,
    empty_exceptions,
    make_exceptions,
    run_checks,
    sort_exceptions,
)

log = get_logger("consolidate")

LINEAGE = ["_uid", "_source_id", "_file", "_sheet", "_src_row", "_period", "_fy", "_fq", "_fh", "_key"]


class ConsolidationError(Exception):
    """Consolidation cannot start (message is user-facing)."""


@dataclass
class SourceBundle:
    """One source ready for consolidation."""

    source_id: str
    label: str
    file_name: str
    sheet: str
    period: date
    header_row: int
    table: SheetTable


@dataclass
class ConsolidationResult:
    """Everything produced by a consolidation run."""

    data: pd.DataFrame
    fields: list[MasterField]
    presence: dict[str, set[str]]
    sources: pd.DataFrame
    exceptions: pd.DataFrame
    recon_rows: pd.DataFrame
    recon_totals: pd.DataFrame
    mapping_used: pd.DataFrame
    primary_key: list[str]
    profile_name: str
    fy_start_month: int
    rules: CleaningRules
    run_at: datetime = field(default_factory=datetime.now)

    # ------------------------------------------------------------ helpers
    @property
    def field_map(self) -> dict[str, MasterField]:
        return {f.id: f for f in self.fields}

    def label(self, fid: str) -> str:
        f = self.field_map.get(fid)
        return f.label if f else fid

    def count(self, severity: str) -> int:
        return int((self.exceptions["severity"] == severity).sum()) if len(self.exceptions) else 0

    @property
    def recon_ok(self) -> bool:
        rows_ok = (self.recon_rows["Difference"] == 0).all() if len(self.recon_rows) else True
        tot_ok = (self.recon_totals["Difference"].abs() < 0.005).all() if len(self.recon_totals) else True
        return bool(rows_ok and tot_ok)

    @property
    def periods(self) -> list[pd.Timestamp]:
        return sorted(self.data["_period"].dropna().unique())

    def measures(self) -> list[MasterField]:
        return [f for f in self.fields if f.role == FieldRole.MEASURE and f.dtype == FieldType.NUMBER
                and not f.sensitive]

    def dimensions(self) -> list[MasterField]:
        return [f for f in self.fields if f.role != FieldRole.MEASURE]


# ------------------------------------------------------------------- build

def _raw_frame(b: SourceBundle, state: MappingState, fields: list[MasterField],
               exc: list[pd.DataFrame]) -> tuple[pd.DataFrame, set[str]]:
    """Per-source frame of raw values keyed by field id (sums already added)."""
    t = b.table.data
    out = pd.DataFrame(index=t.index)
    present: set[str] = set()
    for f in fields:
        cell = state.cell(b.source_id, f.id)
        cols = [c for c in cell.source_cols if c in t.columns]
        if not cols:
            continue
        present.add(f.id)
        if len(cols) == 1:
            out[f.id] = t[cols[0]].astype(object)
        elif f.dtype == FieldType.NUMBER:
            total = pd.Series(0.0, index=t.index)
            for c in cols:
                conv = to_number(t[c])
                if conv.bad.any():
                    exc.append(_bad_raw(b, t, conv.bad, c, "error", "Text in numeric column",
                                        f"'{c}' (summed into {f.label}) holds text"))
                total = total + conv.values.fillna(0)
            out[f.id] = total.astype(object)
        else:  # non-numeric "sum": first non-blank value
            out[f.id] = t[cols].bfill(axis=1).iloc[:, 0].astype(object)
    return out, present


def _bad_raw(b: SourceBundle, t: pd.DataFrame, mask: pd.Series, col: str,
             sev: str, check: str, msg: str) -> pd.DataFrame:
    sub = t.loc[mask]
    return pd.DataFrame({
        "severity": sev, "check": check, "period": period_label(b.period), "file": b.file_name,
        "sheet": b.sheet, "excel_row": sub["_src_row"], "key": "", "name": "", "field": col,
        "value": sub[col].astype(str), "expected": np.nan, "actual": np.nan, "difference": np.nan,
        "message": msg,
    })[EXC_COLS]


def _excluded_rows(b: SourceBundle) -> pd.DataFrame:
    ex = b.table.excluded
    if ex.empty:
        return empty_exceptions()
    return pd.DataFrame({
        "severity": "info", "check": "Row excluded at import", "period": period_label(b.period),
        "file": b.file_name, "sheet": b.sheet, "excel_row": ex["_src_row"], "key": "", "name": "",
        "field": "", "value": "", "expected": np.nan, "actual": np.nan, "difference": np.nan,
        "message": "Excluded: " + ex["reason"],
    })[EXC_COLS]


def consolidate(
    bundles: list[SourceBundle],
    state: MappingState,
    profile: Profile,
    rules: CleaningRules,
    primary_key: Optional[list[str]] = None,
) -> ConsolidationResult:
    """Build the consolidated table, run checks and reconcile to the sources."""
    if not bundles:
        raise ConsolidationError("No sources to consolidate.")
    if any(b.period is None for b in bundles):
        raise ConsolidationError("Every source needs a confirmed period.")
    # Re-validated copies: a bank-account field edited to "number" in the grid is still masked text.
    fields = [MasterField.model_validate(f.model_dump()) for f in state.fields if not f.ignored]
    pk = [k for k in (primary_key if primary_key is not None else profile.primary_key)
          if any(f.id == k for f in fields)]
    fy = profile.fy_start_month
    exc: list[pd.DataFrame] = []
    frames: list[pd.DataFrame] = []
    presence: dict[str, set[str]] = {}
    uid = 0
    for b in sorted(bundles, key=lambda x: (x.period, x.file_name, x.sheet)):
        raw, present = _raw_frame(b, state, fields, exc)
        presence[b.source_id] = present
        n = len(raw)
        p = pd.Timestamp(b.period)
        lin = pd.DataFrame({
            "_uid": np.arange(uid, uid + n),
            "_source_id": b.source_id, "_file": b.file_name, "_sheet": b.sheet,
            "_src_row": b.table.data["_src_row"].to_numpy(),
            "_period": p, "_fy": fy_label(b.period, fy), "_fq": fy_quarter(b.period, fy),
            "_fh": fy_half(b.period, fy),
        }, index=raw.index)
        uid += n
        frames.append(pd.concat([lin, raw], axis=1))
        exc.append(_excluded_rows(b))
    df = pd.concat(frames, ignore_index=True, sort=False)
    df["_period"] = pd.to_datetime(df["_period"])

    # typed conversion, one pass per field over all rows
    pending: list[tuple] = []
    for f in fields:
        if f.id not in df:
            df[f.id] = None
        has = df["_source_id"].isin([s for s, fs in presence.items() if f.id in fs])
        raw_series = df[f.id].copy()
        conv = convert_field(raw_series, f, rules)
        vals = conv.values
        if f.dtype == FieldType.NUMBER:
            vals = vals.where(has, np.nan)  # "not in file" stays blank, counts as 0 in sums
        df[f.id] = vals
        bad = conv.bad & has
        if bad.any():
            if f.dtype == FieldType.NUMBER:
                sev, check, msg = "error", "Text in numeric column", f"{f.label} holds text; treated as blank"
            elif f.dtype == FieldType.DATE:
                sev, check, msg = "warning", "Unparseable date", f"{f.label} is not a recognisable date"
            else:
                sev, check, msg = "warning", "Value not in value map", f"{f.label} value has no mapping"
            shown = raw_series.map(lambda v: "" if v is None else str(v))
            pending.append((bad, sev, check, msg, f.label, shown))

    # key
    if pk:
        parts = [df[k].map(raw_key) for k in pk]
        key = parts[0]
        blank = parts[0].eq("")
        for p_ in parts[1:]:
            key = key + " | " + p_
            blank |= p_.eq("")
        df["_key"] = key.where(~blank, "")
    else:
        df["_key"] = ""

    name_col = profile.name_field if profile.name_field in df else None
    for bad, sev, check, msg, label, shown in pending:
        exc.append(make_exceptions(df, bad, sev, check, msg, label, name_col, value=shown))
    exc += run_checks(df, fields, profile, rules, presence, has_key=bool(pk))
    exceptions = sort_exceptions(pd.concat([e for e in exc if len(e)], ignore_index=True)
                                 if any(len(e) for e in exc) else empty_exceptions())
    ordered = LINEAGE + [f.id for f in fields]
    df = df[ordered]

    sources = pd.DataFrame([{
        "source_id": b.source_id, "label": b.label, "file": b.file_name, "sheet": b.sheet,
        "period": pd.Timestamp(b.period), "header_row": b.header_row,
        "rows_loaded": b.table.row_count, "rows_excluded": len(b.table.excluded),
    } for b in bundles]).sort_values("period").reset_index(drop=True)

    recon_rows, recon_totals = reconcile(bundles, state, fields, df, profile)
    result = ConsolidationResult(
        data=df, fields=fields, presence=presence, sources=sources, exceptions=exceptions,
        recon_rows=recon_rows, recon_totals=recon_totals, mapping_used=mapping_table(state, bundles),
        primary_key=pk, profile_name=profile.name, fy_start_month=fy, rules=rules,
    )
    log.info("Consolidated %d sources, %d rows, %d fields; %d errors, %d warnings",
             len(bundles), len(df), len(fields), result.count("error"), result.count("warning"))
    return result


# --------------------------------------------------------------- reconcile

def reconcile(
    bundles: list[SourceBundle], state: MappingState, fields: list[MasterField],
    df: pd.DataFrame, profile: Profile,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Row counts and control totals: source vs consolidated (difference must be 0).

    Control totals are recomputed independently from the raw source columns.
    Where the file carried its own total row (excluded at import) its value is
    shown as a third, independent control.
    """
    measures = [f for f in fields if f.role == FieldRole.MEASURE and f.dtype == FieldType.NUMBER]
    rows, tots = [], []
    for b in sorted(bundles, key=lambda x: (x.period, x.file_name)):
        sub = df[df["_source_id"] == b.source_id]
        body = b.table.row_count + len(b.table.excluded)
        rows.append({
            "Period": period_label(b.period), "File": b.file_name, "Sheet": b.sheet,
            "Rows below header": body, "Excluded at import": len(b.table.excluded),
            "Rows loaded": b.table.row_count, "Rows consolidated": len(sub),
            "Difference": b.table.row_count - len(sub),
            "Distinct keys": int(sub.loc[sub["_key"] != "", "_key"].nunique()),
        })
        t = b.table.data
        for f in measures:
            cols = [c for c in state.cell(b.source_id, f.id).source_cols if c in t.columns]
            if not cols:
                continue
            src_total = float(sum(to_number(t[c]).values.fillna(0).sum() for c in cols))
            cons_total = float(sub[f.id].fillna(0).sum())
            file_total = _file_total_row(b, cols)
            tots.append({
                "Period": period_label(b.period), "File": b.file_name, "Sheet": b.sheet, "Field": f.label,
                "Source total": src_total, "Consolidated total": cons_total,
                "Difference": round(cons_total - src_total, 2),
                "File's own total row": file_total,
                "Diff vs file total": round(cons_total - file_total, 2) if file_total is not None else None,
            })
    return pd.DataFrame(rows), pd.DataFrame(tots)


def _file_total_row(b: SourceBundle, cols: list[str]) -> Optional[float]:
    """Value of the file's own (excluded) total row for the given columns."""
    from core.ingest import _to_float  # private helper shared with ingest

    if not b.table.total_rows:
        return None
    row = b.table.total_rows[max(b.table.total_rows)]  # last total row = grand total
    vals = [_to_float(row.get(c)) for c in cols]
    vals = [v for v in vals if v is not None]
    return float(sum(vals)) if vals else None


def mapping_table(state: MappingState, bundles: list[SourceBundle]) -> pd.DataFrame:
    """Mapping actually used, one row per field x source."""
    labels = {b.source_id: b.label for b in bundles}
    rows = []
    for f in state.fields:
        for sid in state.sources:
            if sid not in labels:
                continue
            c = state.cell(sid, f.id)
            rows.append({
                "Field": f.label, "Field id": f.id, "Type": f.dtype.value, "Class": f.role.value,
                "Group": f.group.value if f.group else "", "Ignored": "yes" if f.ignored else "",
                "Source": labels[sid], "Source column(s)": " + ".join(c.source_cols) or "not in file",
                "Status": c.status if not (c.status == "suggested" and c.confirmed) else "suggested (confirmed)",
                "Method": c.method, "Confidence": c.confidence,
            })
    return pd.DataFrame(rows)
