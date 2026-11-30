"""Reads the data workbook from a folder on this computer. Nothing is sent anywhere."""
import hashlib
import io

import pandas as pd

from .config import DATE_COLS, SHEETS


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_sheets(book: dict) -> list:
    problems = []
    for sheet, cols in SHEETS.items():
        if sheet not in book:
            problems.append(f"Sheet '{sheet}' is missing")
            continue
        miss = [c for c in cols if c not in book[sheet].columns]
        if miss:
            problems.append(f"Sheet '{sheet}' is missing column(s): {', '.join(miss)}")
    return problems


def load_workbook_bytes(name: str, data: bytes):
    """Returns (book, file_log). Dates are parsed; text is trimmed."""
    raw = pd.read_excel(io.BytesIO(data), sheet_name=None)
    book = {}
    for sheet, df in raw.items():
        df = df.copy()
        df.columns = [str(c).strip() for c in df.columns]
        for c in DATE_COLS.get(sheet, []):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], errors="coerce")
        for c in df.columns:
            if df[c].dtype == object:
                df[c] = df[c].map(lambda x: x.strip() if isinstance(x, str) else x)
        book[sheet] = df
    log = [dict(file=name, sheet=s, rows=len(df)) for s, df in book.items()]
    for row in log:
        row["sha256"] = sha256(data)
    return book, log


def load_path(path):
    from pathlib import Path
    p = Path(path)
    return load_workbook_bytes(p.name, p.read_bytes())
