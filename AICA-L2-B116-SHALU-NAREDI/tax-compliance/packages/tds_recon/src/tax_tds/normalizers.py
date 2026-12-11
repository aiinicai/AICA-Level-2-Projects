from __future__ import annotations

import io
import json
import re
from typing import Any

import pandas as pd


def _read_table(data: bytes, filename: str) -> pd.DataFrame:
    ext = filename.lower().split(".")[-1]
    if ext == "json":
        payload = json.loads(data.decode("utf-8", errors="replace"))
        if isinstance(payload, list):
            return pd.DataFrame(payload)
        if isinstance(payload, dict) and "records" in payload:
            return pd.DataFrame(payload["records"])
        return pd.DataFrame([payload])
    if ext in ("xlsx", "xls"):
        return pd.read_excel(io.BytesIO(data))
    return pd.read_csv(io.BytesIO(data))


def norm_section(val: str | None) -> str | None:
    if not val:
        return None
    m = re.search(r"194[A-Z0-9]+", str(val).upper())
    return m.group(0) if m else str(val).upper()[:16]


def normalize_ledger(data: bytes, filename: str) -> list[dict[str, Any]]:
    df = _read_table(data, filename)
    cols = {c.lower().strip(): c for c in df.columns}
    rows = []
    for _, r in df.iterrows():
        def g(*names: str, default=None):
            for n in names:
                if n in cols:
                    return r.get(cols[n], default)
            return default

        rows.append(
            {
                "deductor_name": str(g("deductor_name", "deductor", "party name", default="") or "")[:256],
                "deductor_pan": str(g("deductor_pan", "pan", default="") or "").upper()[:10] or None,
                "tan": str(g("tan", default="") or "").upper()[:10] or None,
                "section": norm_section(str(g("section", "tds section", default="") or "")),
                "rate": float(g("rate", "tds rate", default=0) or 0),
                "amount": float(g("amount", "tds amount", "tax deducted", default=0) or 0),
                "gross_amount": float(g("gross_amount", "income", default=0) or 0),
                "quarter": str(g("quarter", default="") or "")[:8] or None,
                "assessment_year": str(g("assessment_year", "ay", default="") or "")[:16] or None,
            }
        )
    return rows


def normalize_26as(data: bytes, filename: str) -> list[dict[str, Any]]:
    df = _read_table(data, filename)
    rows = []
    for _, r in df.iterrows():
        rows.append(
            {
                "deductor_name": str(r.get("deductor_name", r.get("name", "")) or "")[:256],
                "deductor_pan": str(r.get("deductor_pan", r.get("pan", "")) or "").upper()[:10] or None,
                "tan": str(r.get("tan", "") or "").upper()[:10] or None,
                "section": norm_section(str(r.get("section", "") or "")),
                "amount": float(r.get("amount", r.get("tds_deposited", 0)) or 0),
                "gross_amount": float(r.get("gross_amount", r.get("income", 0)) or 0),
                "quarter": str(r.get("quarter", "") or "")[:8] or None,
                "assessment_year": str(r.get("assessment_year", r.get("ay", "")) or "")[:16] or None,
                "source": "26as",
            }
        )
    return rows


def normalize_ais(data: bytes, filename: str) -> list[dict[str, Any]]:
    df = _read_table(data, filename)
    rows = []
    for _, r in df.iterrows():
        rows.append(
            {
                "info_code": str(r.get("info_code", r.get("code", "")) or "")[:32],
                "reporter": str(r.get("reporter", r.get("source", "")) or "")[:256],
                "amount": float(r.get("amount", 0) or 0),
                "quarter": str(r.get("quarter", "") or "")[:8] or None,
                "description": str(r.get("description", r.get("particulars", "")) or "")[:512],
                "source": "ais",
            }
        )
    return rows


def normalize_tis(data: bytes, filename: str) -> list[dict[str, Any]]:
    df = _read_table(data, filename)
    rows = []
    for _, r in df.iterrows():
        rows.append(
            {
                "category": str(r.get("category", r.get("head", "")) or "")[:128],
                "amount": float(r.get("amount", 0) or 0),
                "source": "tis",
            }
        )
    return rows