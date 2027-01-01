"""File loading: hashing, sheet listing and raw table reading. No UI imports."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pandas as pd

ALLOWED_EXT = {".xlsx", ".xls", ".csv"}


class LoadError(ValueError):
    """Raised with a user-readable message when a file cannot be read."""


def file_hash(content: bytes) -> str:
    """Content hash used as the cache key for expensive work."""
    return hashlib.sha256(content).hexdigest()


def _ext(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise LoadError(f"Unsupported file type '{ext}'. Use .xlsx, .xls or .csv.")
    return ext


def list_sheets(content: bytes, name: str) -> list[str]:
    ext = _ext(name)
    if ext == ".csv":
        return ["(csv)"]
    try:
        with pd.ExcelFile(io.BytesIO(content)) as xf:
            return list(xf.sheet_names)
    except Exception as exc:  # noqa: BLE001 - surface any reader failure readably
        raise LoadError(f"Could not open workbook: {exc}") from exc


def read_table(content: bytes, name: str, sheet: str | None = None) -> pd.DataFrame:
    """Read a file to a raw DataFrame (all strings preserved where possible)."""
    ext = _ext(name)
    if not content:
        raise LoadError("The file is empty.")
    try:
        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(content), sep=None, engine="python", dtype=object)
        else:
            df = pd.read_excel(io.BytesIO(content), sheet_name=sheet or 0, dtype=object)
    except Exception as exc:  # noqa: BLE001
        raise LoadError(f"Could not read file: {exc}") from exc
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty:
        raise LoadError("The file has no data rows.")
    return df.reset_index(drop=True)
