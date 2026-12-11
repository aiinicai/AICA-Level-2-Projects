from __future__ import annotations

import io
import re
from datetime import date, datetime
from typing import Any

import pandas as pd
from pypdf import PdfReader

DEFAULT_COLUMN_ALIASES = {
    "vendor_name": ["vendor", "vendor name", "party name", "supplier", "creditor"],
    "invoice_no": ["invoice no", "bill no", "voucher no", "ref no"],
    "invoice_date": ["invoice date", "bill date", "date"],
    "due_date": ["due date", "payment due"],
    "outstanding": ["outstanding", "balance", "amount due", "pending"],
    "age_days": ["age", "days", "age days"],
    "gl_account": ["gl", "ledger", "account"],
    "pan": ["pan", "vendor pan"],
    "gstin": ["gstin", "gst no"],
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


def infer_column_mapping(columns: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {k: None for k in DEFAULT_COLUMN_ALIASES}
    norm_cols = {_norm(c): c for c in columns}
    for field, aliases in DEFAULT_COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in norm_cols:
                mapping[field] = norm_cols[alias]
                break
            for nc, orig in norm_cols.items():
                if alias in nc:
                    mapping[field] = orig
                    break
            if mapping[field]:
                break
    return mapping


def _parse_date(val: Any) -> date | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    try:
        ts = pd.to_datetime(val, dayfirst=True, errors="coerce")
        if pd.isna(ts):
            return None
        return ts.date()
    except Exception:
        return None


def parse_aged_payables(
    data: bytes,
    filename: str,
    column_mapping: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str | None]]:
    ext = filename.lower().split(".")[-1]
    if ext in ("xlsx", "xls"):
        df = pd.read_excel(io.BytesIO(data))
    else:
        df = pd.read_csv(io.BytesIO(data))

    mapping = column_mapping or infer_column_mapping(list(df.columns))
    rows: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        vendor_col = mapping.get("vendor_name")
        if not vendor_col:
            continue
        vendor_name = str(row.get(vendor_col, "")).strip()
        if not vendor_name or vendor_name.lower() == "nan":
            continue
        inv_date = _parse_date(row.get(mapping.get("invoice_date"))) if mapping.get("invoice_date") else None
        due_date = _parse_date(row.get(mapping.get("due_date"))) if mapping.get("due_date") else None
        outstanding = 0.0
        if mapping.get("outstanding"):
            try:
                outstanding = float(row.get(mapping.get("outstanding"), 0) or 0)
            except (TypeError, ValueError):
                outstanding = 0.0
        age_days = None
        if mapping.get("age_days"):
            try:
                age_days = int(row.get(mapping.get("age_days"), 0))
            except (TypeError, ValueError):
                age_days = None
        rows.append(
            {
                "vendor_name_raw": vendor_name,
                "invoice_no": str(row.get(mapping.get("invoice_no"), "") or "")[:128] or None,
                "invoice_date": inv_date,
                "due_date": due_date,
                "outstanding": outstanding,
                "age_days": age_days,
                "gl_account": str(row.get(mapping.get("gl_account"), "") or "")[:128] or None,
                "pan_raw": str(row.get(mapping.get("pan"), "") or "").upper()[:10] or None,
                "gstin_raw": str(row.get(mapping.get("gstin"), "") or "").upper()[:15] or None,
            }
        )
    return rows, mapping


def parse_udyam_pdf(data: bytes) -> dict[str, Any]:
    reader = PdfReader(io.BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    udyam = re.search(r"UDYAM[-\s]?([A-Z]{2}[-\s]?\d{2}[-\s]?\d{7})", text, re.I)
    pan = re.search(r"\b([A-Z]{5}\d{4}[A-Z])\b", text)
    category = "unknown"
    lower = text.lower()
    if "micro" in lower:
        category = "micro"
    elif "small" in lower:
        category = "small"
    name = None
    m = re.search(r"(?:Enterprise Name|Name of Enterprise)\s*[:\-]\s*(.+)", text, re.I)
    if m:
        name = m.group(1).strip().split("\n")[0][:512]
    return {
        "udyam_number": udyam.group(0).replace(" ", "-").upper() if udyam else None,
        "pan": pan.group(1) if pan else None,
        "category": category,
        "enterprise_name": name,
        "raw_excerpt": text[:2000],
    }