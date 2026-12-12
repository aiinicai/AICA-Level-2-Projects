"""Typed conversion and text standardisation of source values.

All functions are vectorised over a pandas Series and return masks of the
values that could not be converted, so the caller can log exceptions with
full lineage. Nothing is dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

import numpy as np
import pandas as pd

from core.config import mask_bank_accounts
from core.models import CleaningRules, FieldRole, FieldType, MasterField
from core.normalize import mask_value
from core.periods import to_datetime_value

_NUM_CLEAN = re.compile(r"[,\s₹]|(?i:rs\.?)|(?i:inr)")
_WS = re.compile(r"\s+")


def raw_key(v: Any) -> str:
    """Canonical string for a raw cell, used for value maps and identifiers.

    ``1``, ``1.0`` and ``"1"`` all become ``"1"``; dates become ``YYYY-MM-DD``.
    """
    if v is None:
        return ""
    if isinstance(v, float):
        if np.isnan(v):
            return ""
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, (bool, np.bool_)):
        return str(bool(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (datetime, pd.Timestamp)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    s = _WS.sub(" ", str(v)).strip()
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _text_to_float(s: str) -> Optional[float]:
    t = s.strip()
    neg = t.startswith("(") and t.endswith(")")
    t = _NUM_CLEAN.sub("", t.strip("()"))
    if t in ("", "-"):
        return 0.0 if t == "-" else None
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


@dataclass
class Converted:
    """Result of converting one column."""

    values: pd.Series
    bad: pd.Series          # bool mask: value present but not convertible
    note: str = ""


def to_number(raw: pd.Series, blank_as_zero: bool = True) -> Converted:
    """Convert to float. Numeric text (``"1,23,456"``, ``"(500)"``, ``"₹ 10"``) is accepted."""
    obj = raw.astype(object)
    is_bool = obj.map(lambda v: isinstance(v, (bool, np.bool_)))
    vals = pd.to_numeric(obj.where(~is_bool, None), errors="coerce").astype(float)
    present = obj.notna() & obj.map(lambda v: not (isinstance(v, str) and v.strip() == ""))
    pending = present & vals.isna()
    if pending.any():
        fixed = obj[pending].map(lambda v: _text_to_float(v) if isinstance(v, str) else None)
        vals.loc[pending] = fixed.astype(float)
    bad = present & vals.isna()
    if blank_as_zero:
        vals = vals.where(present, 0.0)
    return Converted(vals, bad)


def to_date(raw: pd.Series) -> Converted:
    """Convert dates stored as dates, Excel serial numbers or text (day first)."""
    obj = raw.astype(object)
    present = obj.notna() & obj.map(lambda v: not (isinstance(v, str) and v.strip() == ""))
    cache: dict[Any, Optional[datetime]] = {}

    def conv(v: Any) -> Optional[datetime]:
        key = (type(v).__name__, raw_key(v))
        if key not in cache:
            cache[key] = to_datetime_value(v)
        return cache[key]

    out = pd.to_datetime(obj[present].map(conv), errors="coerce") if present.any() else pd.Series(dtype="datetime64[ns]")
    vals = pd.Series(pd.NaT, index=obj.index, dtype="datetime64[ns]")
    if len(out):
        vals.loc[present] = out.astype("datetime64[ns]")
    bad = present & vals.isna()
    return Converted(vals, bad)


def _apply_case(s: str, case: str) -> str:
    if case == "upper":
        return s.upper()
    if case == "lower":
        return s.lower()
    if case == "title":
        return s.title()
    return s


def to_text(raw: pd.Series, field: MasterField, rules: CleaningRules) -> Converted:
    """Trim/collapse spaces, apply value map, aliases and case; mask sensitive values.

    ``bad`` flags values of a field that has a value map but no entry for them.
    """
    vmap = {k.strip().casefold(): v for k, v in rules.value_maps.get(field.id, {}).items()}
    amap = {k.strip().casefold(): v for k, v in rules.aliases.get(field.id, {}).items() if v and str(v).strip()}
    case = rules.text_case.get(field.id, "as_is")
    masking = mask_bank_accounts() if field.sensitive else True
    uniques = {v: raw_key(v) for v in pd.unique(raw.astype(object).dropna())}
    unmapped: set[str] = set()
    lookup: dict[Any, Optional[str]] = {}
    for v, s in uniques.items():
        if s == "":
            lookup[v] = None
            continue
        k = s.casefold()
        if vmap:
            if k in vmap:
                s = vmap[k]
            else:
                unmapped.add(s)
        if k in amap:
            s = amap[k]
        s = _apply_case(s, case)
        if field.sensitive and masking:
            s = str(mask_value(s))
        lookup[v] = s
    vals = raw.astype(object).map(lambda v: lookup.get(v) if v is not None else None)
    bad = raw.astype(object).map(lambda v: v is not None and raw_key(v) in unmapped)
    note = ", ".join(sorted(unmapped))
    return Converted(vals.astype(object), bad.astype(bool), note)


def convert_field(raw: pd.Series, field: MasterField, rules: CleaningRules) -> Converted:
    """Dispatch on the field type. Sensitive fields are always masked text, even when typed as number."""
    if field.sensitive:
        return to_text(raw, field, rules)
    if field.dtype == FieldType.NUMBER:
        return to_number(raw, blank_as_zero=field.role == FieldRole.MEASURE)
    if field.dtype == FieldType.DATE:
        return to_date(raw)
    return to_text(raw, field, rules)


def observed_values(raw: pd.Series, limit: int = 500) -> list[str]:
    """Distinct raw keys of a column (for value-map and alias editors)."""
    vals = sorted({raw_key(v) for v in pd.unique(raw.astype(object).dropna())} - {""})
    return vals[:limit]
