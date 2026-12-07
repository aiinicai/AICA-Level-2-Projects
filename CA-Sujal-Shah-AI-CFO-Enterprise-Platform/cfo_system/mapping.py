"""Map trial-balance accounts to standard financial-statement lines."""
from __future__ import annotations

import pandas as pd

from .config import CODE_RANGES, FS_LINE_NAMES, KEYWORDS

_FIRST_DIGIT_FALLBACK = {
    "1": "Other receivables", "2": "Other payables", "3": "Reserves", "4": "Revenue",
    "5": "Cost of sales", "6": "Administrative expenses", "7": "Finance costs", "8": "Income tax",
}


def _numeric_code(code: str):
    try:
        return int(float(str(code).strip()))
    except (ValueError, TypeError):
        return None


def map_account(code: str, name: str, override: str | None = None) -> tuple[str, str]:
    """Return (fs_line, source). Source tells the user how reliable the mapping is."""
    if override and override in FS_LINE_NAMES:
        return override, "file / user"
    n = _numeric_code(code)
    if n is not None:
        for lo, hi, line in CODE_RANGES:
            if lo <= n <= hi:
                return line, "code range"
    low = str(name).lower()
    for kw, line in KEYWORDS:
        if kw in low:
            return line, "keyword"
    first = str(code).strip()[:1]
    if first in _FIRST_DIGIT_FALLBACK:
        return _FIRST_DIGIT_FALLBACK[first], "fallback - please review"
    return "Administrative expenses", "fallback - please review"


def build_mapping(accounts: pd.DataFrame, user_overrides: dict | None = None) -> pd.DataFrame:
    """accounts: columns Code, Name and optional 'FS Line'. Returns mapping table."""
    user_overrides = user_overrides or {}
    rows = []
    for _, r in accounts.drop_duplicates("Code").iterrows():
        ov = user_overrides.get(r["Code"]) or (r.get("FS Line") if "FS Line" in accounts else None)
        line, src = map_account(r["Code"], r["Name"], ov if isinstance(ov, str) else None)
        if r["Code"] in user_overrides:
            src = "user"
        rows.append({"Code": r["Code"], "Name": r["Name"], "FS Line": line, "Source": src})
    return pd.DataFrame(rows).sort_values("Code").reset_index(drop=True)
