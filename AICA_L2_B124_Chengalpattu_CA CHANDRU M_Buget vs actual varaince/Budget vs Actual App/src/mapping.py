"""Column mapping: fuzzy-match detected columns to canonical fields."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import pandas as pd

REQUIRED = ["period", "cost_centre", "gl_code", "amount"]
OPTIONAL = ["entity", "gl_name", "account_group"]
CANONICAL = ["period", "entity", "cost_centre", "gl_code", "gl_name", "account_group", "amount"]

ALIASES: dict[str, list[str]] = {
    "period": ["period", "month", "date", "posting date", "fiscal period", "yyyy-mm", "mth"],
    "entity": ["entity", "company", "legal entity", "unit", "plant", "business unit"],
    "cost_centre": ["cost centre", "cost center", "costcentre", "costcenter", "cc", "department", "dept"],
    "gl_code": ["gl code", "gl", "account code", "account no", "ledger code", "gl account", "glcode"],
    "gl_name": ["gl name", "gl description", "account name", "ledger", "ledger name", "description", "head"],
    "account_group": ["account group", "group", "category", "type", "pl group", "account type", "nature"],
    "amount": ["amount", "value", "amt", "actual", "budget", "total", "net amount", "inr"],
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    """Best guess raw column per canonical field (each raw column used at most once)."""
    scores: list[tuple[float, str, str]] = []
    for field in CANONICAL:
        for col in columns:
            nc = norm(col)
            best = 0.0
            for alias in ALIASES[field]:
                na = norm(alias)
                r = 1.0 if nc == na else SequenceMatcher(None, nc, na).ratio()
                if na and (na in nc or nc in na) and len(nc) > 1:
                    r = max(r, 0.85)
                best = max(best, r)
            scores.append((best, field, col))
    scores.sort(reverse=True)
    out: dict[str, str | None] = {f: None for f in CANONICAL}
    used: set[str] = set()
    for score, field, col in scores:
        if score < 0.6 or out[field] is not None or col in used:
            continue
        out[field] = col
        used.add(col)
    return out


def apply_mapping(raw: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    """Return a frame with canonical column names (unmapped optional fields are absent)."""
    missing = [f for f in REQUIRED if not mapping.get(f)]
    if missing:
        raise ValueError(f"Required fields not mapped: {', '.join(missing)}")
    cols = {f: c for f, c in mapping.items() if c and c in raw.columns}
    out = raw[list(cols.values())].copy()
    out.columns = list(cols.keys())
    out["_source_row"] = raw.index + 2  # +2: header row and 1-based like Excel
    return out
