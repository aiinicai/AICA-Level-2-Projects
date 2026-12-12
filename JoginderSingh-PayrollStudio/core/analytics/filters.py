"""Global dashboard filters: a period range plus dimension values.

Filters only narrow the rows a page looks at. They never change the
consolidated data, and headcount is still counted per month (distinct keys).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from core.consolidate import ConsolidationResult
from core.models import FieldType, Profile
from core.normalize import looks_like_bank_account, looks_like_person_name
from core.periods import period_label

BLANK = "(blank)"
MAX_FILTER_VALUES = 400  # dimensions with more distinct values are not offered as filters


@dataclass
class Filters:
    """Period range (inclusive, month starts) and selected values per dimension."""

    start: Optional[pd.Timestamp] = None
    end: Optional[pd.Timestamp] = None
    dims: dict[str, list[str]] = field(default_factory=dict)

    def active_dims(self) -> dict[str, list[str]]:
        return {k: v for k, v in self.dims.items() if v}

    def describe(self, result: ConsolidationResult) -> str:
        """One-line, human-readable summary for captions and report footers."""
        parts = []
        ps = result.periods
        if ps:
            s = self.start if self.start is not None else ps[0]
            e = self.end if self.end is not None else ps[-1]
            parts.append(f"{period_label(pd.Timestamp(s).date())} to {period_label(pd.Timestamp(e).date())}")
        for fid, vals in self.active_dims().items():
            shown = ", ".join(vals[:3]) + (f" +{len(vals) - 3}" if len(vals) > 3 else "")
            parts.append(f"{result.label(fid)}: {shown}")
        return " · ".join(parts) if parts else "All data"


def dim_values(df: pd.DataFrame, fid: str) -> pd.Series:
    """Dimension values as display strings; blanks become '(blank)'."""
    s = df[fid]
    if pd.api.types.is_datetime64_any_dtype(s):
        out = s.dt.strftime("%d-%b-%Y")
    else:
        out = s.astype(object).where(s.notna(), None).map(lambda v: None if v is None else str(v).strip())
    return out.fillna(BLANK).replace("", BLANK)


def filter_dimensions(result: ConsolidationResult, profile: Optional[Profile] = None) -> list[str]:
    """Dimensions offered as filters: the profile's summary dimensions first, then other text
    dimensions with a manageable number of values. Sensitive fields are never offered."""
    fmap = result.field_map
    df = result.data
    preferred = [d for d in (profile.summary_dimensions if profile else []) if d in fmap]
    others = [f.id for f in result.dimensions() if f.id not in preferred and f.dtype == FieldType.TEXT]
    out = []
    for fid in preferred + others:
        f = fmap[fid]
        if f.sensitive or looks_like_bank_account(f.label) or f.ignored or f.period_field or fid not in df or fid == (profile.name_field if profile else None):
            continue
        if fid in result.primary_key or looks_like_person_name(f.label):
            continue
        n = df[fid].nunique(dropna=True)
        if 0 < n <= MAX_FILTER_VALUES:
            out.append(fid)
    return out


def apply_filters(result: ConsolidationResult, flt: Optional[Filters]) -> pd.DataFrame:
    """Rows of the consolidated data that pass the filters (a view, never a copy to edit)."""
    df = result.data
    if flt is None:
        return df
    mask = pd.Series(True, index=df.index)
    if flt.start is not None:
        mask &= df["_period"] >= pd.Timestamp(flt.start)
    if flt.end is not None:
        mask &= df["_period"] <= pd.Timestamp(flt.end)
    for fid, vals in flt.active_dims().items():
        if fid in df:
            mask &= dim_values(df, fid).isin(vals)
    return df[mask]
