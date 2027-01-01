"""Schema validation with Pydantic. Never silently drops a row."""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from pydantic import BaseModel, ValidationError, field_validator

GROUPS = ("Revenue", "COGS", "OpEx", "Other")

_GROUP_ALIASES = {
    "revenue": "Revenue", "rev": "Revenue", "sales": "Revenue", "income": "Revenue", "turnover": "Revenue",
    "cogs": "COGS", "cost of goods sold": "COGS", "cost of sales": "COGS", "direct cost": "COGS", "cos": "COGS",
    "opex": "OpEx", "operating expense": "OpEx", "operating expenses": "OpEx", "expense": "OpEx",
    "expenses": "OpEx", "overhead": "OpEx", "overheads": "OpEx", "indirect cost": "OpEx",
    "other": "Other", "others": "Other", "non operating": "Other", "misc": "Other",
}

_REVENUE_KW = ("revenue", "sales", "turnover", "income", "service fee", "commission received")
_COGS_KW = ("raw material", "material", "cogs", "cost of goods", "freight", "packing", "direct", "purchase",
            "consumable", "stores", "power & fuel", "power and fuel", "job work")


def normalise_group(value: Any) -> str | None:
    key = re.sub(r"[^a-z ]+", " ", str(value).lower()).strip()
    key = re.sub(r"\s+", " ", key)
    return _GROUP_ALIASES.get(key)


def infer_group(gl_name: str) -> str:
    n = str(gl_name).lower()
    if any(k in n for k in _REVENUE_KW):
        return "Revenue"
    if any(k in n for k in _COGS_KW):
        return "COGS"
    return "OpEx"


_FORMATS = ("%b-%y", "%b-%Y", "%b %y", "%b %Y", "%B-%y", "%B-%Y", "%B %Y", "%B %y", "%Y-%m", "%Y/%m", "%m/%Y", "%m-%Y",
            "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y%m", "%d-%b-%Y", "%d-%b-%y")


def parse_period(v: Any) -> pd.Timestamp:
    """Parse a month label to the first day of that month. Strict: ambiguous 'Apr-26' is month-year, never day 26."""
    if isinstance(v, (pd.Timestamp, datetime.datetime, datetime.date)):
        ts = pd.Timestamp(v)
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        if pd.isna(v):
            raise ValueError("period is missing")
        n = float(v)
        if 190001 <= n <= 210012 and n == int(n) and 1 <= int(n) % 100 <= 12:
            ts = pd.Timestamp(int(n) // 100, int(n) % 100, 1)
        elif 20000 <= n <= 80000:                       # Excel serial date
            ts = pd.Timestamp("1899-12-30") + pd.Timedelta(days=n)
        else:
            raise ValueError(f"period '{v}' is not parseable")
    else:
        s = str(v).strip()
        if not s:
            raise ValueError("period is missing")
        ts = None
        for f in _FORMATS:
            try:
                ts = pd.to_datetime(s, format=f)
                break
            except (ValueError, TypeError):
                continue
        if ts is None:
            raise ValueError(f"period '{v}' is not parseable")
    if not 1990 <= ts.year <= 2100:
        raise ValueError(f"period '{v}' is outside 1990-2100")
    return pd.Timestamp(ts.year, ts.month, 1)


class Row(BaseModel):
    """One accepted ledger row."""

    period: pd.Timestamp
    entity: str
    cost_centre: str
    gl_code: str
    gl_name: str
    account_group: str
    amount: float

    model_config = {"arbitrary_types_allowed": True}

    @field_validator("period", mode="before")
    @classmethod
    def _period(cls, v: Any) -> pd.Timestamp:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            raise ValueError("period is missing")
        return parse_period(v)

    @field_validator("entity", "cost_centre", "gl_code", mode="before")
    @classmethod
    def _key(cls, v: Any) -> str:
        if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
            raise ValueError("key field is empty")
        s = str(v).strip()
        return s[:-2] if re.fullmatch(r"\d+\.0", s) else s

    @field_validator("gl_name", mode="before")
    @classmethod
    def _name(cls, v: Any) -> str:
        return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()

    @field_validator("account_group")
    @classmethod
    def _group(cls, v: str) -> str:
        if v not in GROUPS:
            raise ValueError(f"account_group '{v}' not in {GROUPS}")
        return v

    @field_validator("amount", mode="before")
    @classmethod
    def _amount(cls, v: Any) -> float:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            raise ValueError("amount is missing")
        if isinstance(v, str):
            s = v.strip().replace(",", "").replace("₹", "").replace("INR", "")
            neg = s.startswith("(") and s.endswith(")")
            s = s.strip("()")
            try:
                f = float(s)
            except ValueError as exc:
                raise ValueError(f"amount '{v}' is not numeric") from exc
            return -f if neg else f
        try:
            return float(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"amount '{v}' is not numeric") from exc


@dataclass
class ValidationReport:
    accepted: pd.DataFrame
    rejected: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    rows_in: int = 0

    @property
    def n_accepted(self) -> int:
        return len(self.accepted)

    @property
    def n_rejected(self) -> int:
        return len(self.rejected)

    def error_csv(self) -> bytes:
        return self.rejected.to_csv(index=False).encode("utf-8")


def validate_ledger(mapped: pd.DataFrame, label: str = "file") -> ValidationReport:
    """Validate a mapped (canonical-name) ledger frame.

    Returns accepted rows (duplicates aggregated, amounts as positive magnitudes) and a
    rejected frame with a reason per row.
    """
    df = mapped.copy()
    warnings: list[str] = []
    rows_in = len(df)
    if "_source_row" not in df.columns:
        df["_source_row"] = range(2, len(df) + 2)

    if "entity" not in df.columns:
        df["entity"] = "ALL"
    df["entity"] = df["entity"].where(df["entity"].notna() & (df["entity"].astype(str).str.strip() != ""), "ALL")
    if "gl_name" not in df.columns:
        df["gl_name"] = df["gl_code"].astype(str)
        warnings.append(f"{label}: gl_name not mapped; GL code used as name.")
    if "account_group" not in df.columns:
        df["account_group"] = df["gl_name"].map(infer_group)
        warnings.append(f"{label}: account_group not mapped; inferred from GL name keywords. Review before relying on it.")
    else:
        normed = df["account_group"].map(lambda v: normalise_group(v) if pd.notna(v) else None)
        df["account_group"] = normed.where(normed.notna(), df["account_group"])

    accepted_rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for rec in df.to_dict("records"):
        try:
            row = Row(**{k: rec.get(k) for k in Row.model_fields})
            accepted_rows.append({**row.model_dump(), "_source_row": rec["_source_row"]})
        except ValidationError as exc:
            reason = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg'].removeprefix('Value error, ')}" for e in exc.errors())
            rejected.append({"_source_row": rec["_source_row"], "reason": reason,
                             **{k: rec.get(k) for k in df.columns if k != "_source_row"}})

    acc = pd.DataFrame(accepted_rows, columns=[*Row.model_fields, "_source_row"])
    rej = pd.DataFrame(rejected) if rejected else pd.DataFrame(columns=["_source_row", "reason"])

    n_neg = int((acc["amount"] < 0).sum()) if len(acc) else 0
    if n_neg:
        warnings.append(f"{label}: {n_neg} negative amount(s) converted to positive magnitudes "
                        "(sign is carried by account_group). Check credit notes / reversals.")
        acc["amount"] = acc["amount"].abs()

    key = ["period", "entity", "cost_centre", "gl_code"]
    if len(acc):
        dup = acc.duplicated(key, keep=False)
        if dup.any():
            n_groups = int(acc[dup].groupby(key).ngroups)
            warnings.append(f"{label}: {int(dup.sum())} rows in {n_groups} duplicate (period, cost_centre, gl_code) "
                            "keys were aggregated by summing.")
        acc = (acc.sort_values("_source_row")
                  .groupby(key, as_index=False, sort=False)
                  .agg(gl_name=("gl_name", "first"), account_group=("account_group", "first"),
                       amount=("amount", "sum"), _source_row=("_source_row", "first")))
        acc = acc[[*Row.model_fields, "_source_row"]]
    if rows_in == 0:
        warnings.append(f"{label}: no rows supplied.")
    return ValidationReport(accepted=acc.reset_index(drop=True), rejected=rej, warnings=warnings, rows_in=rows_in)


def duplicate_report(mapped: pd.DataFrame) -> pd.DataFrame:
    """Rows sharing (period, entity, cost_centre, gl_code) in the *raw* mapped frame."""
    key = [c for c in ("period", "entity", "cost_centre", "gl_code") if c in mapped.columns]
    if not key:
        return pd.DataFrame()
    return mapped[mapped.duplicated(key, keep=False)].sort_values(key)
