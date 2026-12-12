"""Field change check: which employees (by key, e.g. CODE) had a field change between two periods.

For each key present in both periods, the value of every checked field in period A is compared
with its value in period B (for a period of several months, the latest non-blank value is used).
Keys present in only one period are listed separately and are not counted as changes.
Typical use: bank account, bank name, IFSC or payee name changes, to be reconfirmed by another team.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.custom import _masked, _sensitive, key_values, masked_keys
from core.analytics.filters import BLANK
from core.consolidate import ConsolidationResult
from core.models import FieldRole, FieldType


@dataclass
class FieldChanges:
    """Result of :func:`field_changes`."""

    key: str
    fields: list[str]
    label_a: str
    label_b: str
    compared: int                 # keys present in both periods
    changed: pd.DataFrame         # keys whose checked fields differ (columns already labelled)
    only_a: pd.DataFrame          # keys only in A
    only_b: pd.DataFrame          # keys only in B
    notes: list[str] = field(default_factory=list)

    @property
    def unchanged(self) -> int:
        return self.compared - len(self.changed)


def _snapshot(df: pd.DataFrame, key: str, fields: list[str], periods: list[pd.Timestamp],
              masked: set[str], name_field: Optional[str]) -> pd.DataFrame:
    """One row per key: latest non-blank value of each field within the periods ('' when none)."""
    cols = fields + ([name_field] if name_field and name_field not in fields else [])
    sub = df[df["_period"].isin(periods)].sort_values("_period", kind="stable")
    out = pd.DataFrame({"_id": key_values(sub, key).to_numpy()}, index=sub.index)
    for f in cols:
        v = key_values(sub, f)
        if f in masked:
            v = _masked(v)
        out[f] = v.str.strip().to_numpy()
    out = out[out["_id"] != BLANK]
    out = out.replace({BLANK: np.nan, "": np.nan})
    snap = out.groupby("_id", sort=True).last()          # last non-blank value per key
    return snap.fillna("")


CHANGED_COL = "Changed fields"


def with_attributes(result: ConsolidationResult, df: pd.DataFrame, table: pd.DataFrame, key: str,
                    fields: list[str], periods_a: list[pd.Timestamp], periods_b: list[pd.Timestamp]) -> pd.DataFrame:
    """Add the other grid fields to a table that has one row per ``key``.

    Each field shows its latest non-blank value in period B (period A when the case has none
    in B). A last column, :data:`CHANGED_COL`, lists the fields whose value differs between A
    and B. Columns are named by field id, placed right after the key column.
    """
    fields = [f for f in dict.fromkeys(fields) if f != key and f in df]
    if not fields or key not in table or key not in df:
        return table
    masked = set(masked_keys(result, [key, *fields]))
    snaps = []
    for periods in (periods_a, periods_b):
        s = _snapshot(df, key, fields, periods, masked, None)
        if key in masked:
            s = s.copy()
            s.index = [v if v == BLANK else _masked(pd.Series([v])).iloc[0] for v in s.index]
            s = s[~s.index.duplicated(keep="last")]
        snaps.append(s)
    snap_a, snap_b = snaps
    ids = table[key].astype(str)
    out = table.copy()
    changed = pd.Series([[] for _ in range(len(out))], index=out.index, dtype=object)
    values = {}
    for f in fields:
        a = ids.map(snap_a[f] if f in snap_a else {}).fillna("")
        b = ids.map(snap_b[f] if f in snap_b else {}).fillna("")
        values[f] = b.where(b != "", a)
        diff = (a != "") & (b != "") & (a != b)
        fd = result.field_map[f]
        if fd.dtype == FieldType.NUMBER and fd.role == FieldRole.MEASURE and not _sensitive(fd):
            continue                      # amounts change every month; not a 'changed field'
        for i in out.index[diff]:
            changed.at[i] = [*changed.at[i], result.label(f)]
    pos = list(out.columns).index(key) + 1
    for n, f in enumerate(fields):
        out.insert(pos + n, f, values[f])
    out[CHANGED_COL] = changed.map(", ".join)
    return out


def field_changes(result: ConsolidationResult, df: pd.DataFrame, key: str, fields: list[str],
                  periods_a: list[pd.Timestamp], periods_b: list[pd.Timestamp], label_a: str, label_b: str,
                  name_field: Optional[str] = None) -> FieldChanges:
    """Keys whose checked ``fields`` differ between period A and period B."""
    fields = [f for f in dict.fromkeys(fields) if f != key]
    if not fields:
        raise ValueError("Choose at least one field to check.")
    missing = [f for f in [key, *fields] if f not in df]
    key_lbl = result.label(key)
    empty = pd.DataFrame(columns=[key_lbl])
    if missing:
        return FieldChanges(key, fields, label_a, label_b, 0, empty, empty, empty,
                            [f"{', '.join(result.label(m) for m in missing)} is not in the data."])
    if name_field not in df or name_field == key:
        name_field = None
    masked = set(masked_keys(result, [*fields, *([name_field] if name_field else [])]))
    a = _snapshot(df, key, fields, periods_a, masked, name_field)
    b = _snapshot(df, key, fields, periods_b, masked, name_field)
    both = a.index.intersection(b.index)
    name_lbl = result.label(name_field) if name_field else None

    def name_of(ids: pd.Index) -> pd.Series:
        if not name_field:
            return pd.Series("", index=ids)
        nb = b[name_field].reindex(ids) if name_field in b else pd.Series("", index=ids)
        na = a[name_field].reindex(ids) if name_field in a else pd.Series("", index=ids)
        return nb.where(nb.fillna("") != "", na).fillna("")

    diff = pd.DataFrame({f: a.loc[both, f] != b.loc[both, f] for f in fields}, index=both)
    changed_ids = both[diff.any(axis=1).to_numpy()]
    table = pd.DataFrame({key_lbl: changed_ids})
    if name_lbl:
        table[name_lbl] = name_of(changed_ids).to_numpy()
    for f in fields:
        lab = result.label(f)
        table[f"{lab} · {label_a}"] = a.loc[changed_ids, f].to_numpy()
        table[f"{lab} · {label_b}"] = b.loc[changed_ids, f].to_numpy()
    table["What changed"] = [", ".join(result.label(f) for f in fields if diff.loc[i, f]) for i in changed_ids]

    def one_sided(snap: pd.DataFrame, other: pd.DataFrame, label: str) -> pd.DataFrame:
        ids = snap.index.difference(other.index)
        t = pd.DataFrame({key_lbl: ids})
        if name_lbl:
            t[name_lbl] = snap.loc[ids, name_field].to_numpy()
        for f in fields:
            t[f"{result.label(f)} · {label}"] = snap.loc[ids, f].to_numpy()
        return t

    notes = []
    if len(periods_a) != len(periods_b):
        notes.append(f"{label_a} has {len(periods_a)} month(s) and {label_b} has {len(periods_b)}; the latest "
                     "non-blank value in each period is compared.")
    if masked:
        notes.append(f"{', '.join(result.label(m) for m in sorted(masked))} is masked (last 4 characters): a change "
                     "that keeps the same last 4 characters cannot be seen. Turn masking off under Security in "
                     "the sidebar and run Validate & consolidate again for an exact check.")
    return FieldChanges(key, fields, label_a, label_b, len(both), table.reset_index(drop=True),
                        one_sided(a, b, label_a), one_sided(b, a, label_b), notes)


def to_excel(fc: FieldChanges, about: list[str]) -> bytes:
    """Workbook with sheets 'Changed', 'Only in A', 'Only in B' and 'About'."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        fc.changed.to_excel(xw, sheet_name="Changed", index=False)
        fc.only_a.to_excel(xw, sheet_name="Only in A", index=False)
        fc.only_b.to_excel(xw, sheet_name="Only in B", index=False)
        pd.DataFrame({"About this report": about}).to_excel(xw, sheet_name="About", index=False)
        for ws in xw.sheets.values():
            for i, cell in enumerate(ws[1], 1):
                ws.column_dimensions[cell.column_letter].width = max(14, min(42, len(str(cell.value or "")) + 4))
            ws.freeze_panes = "A2"
        xw.sheets["About"].column_dimensions["A"].width = 100
    return buf.getvalue()
