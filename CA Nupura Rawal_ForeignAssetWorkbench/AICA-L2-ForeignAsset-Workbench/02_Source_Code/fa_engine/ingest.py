"""Statement ingestion. CSV/XLSX are parsed without AI. PDF uses AI, or pre-extracted JSON in demo mode."""
import hashlib
import io
import json

import pandas as pd

from .ai import FIELDS, AIError, extract_pdf
from .config import APP_DIR

DEMO_DIR = APP_DIR.parent / "sample_data" / "demo_json"


def _frame_to_rows(frame):
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    missing = {"date", "type", "account"} - set(frame.columns)
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(sorted(missing))}. Required layout: {', '.join(FIELDS)}")
    frame = frame.fillna("")
    for field in FIELDS:
        if field not in frame.columns:
            frame[field] = ""
    frame["date"] = frame["date"].astype(str).str[:10]
    return [{f: str(r[f]).strip() for f in FIELDS} for _, r in frame.iterrows()]


def demo_rows(pdf_bytes):
    index_file = DEMO_DIR / "index.json"
    if not index_file.exists():
        return None
    name = json.loads(index_file.read_text()).get(hashlib.sha256(pdf_bytes).hexdigest())
    return json.loads((DEMO_DIR / name).read_text())["transactions"] if name else None


def read_statement(name, data, provider="Gemini", key="", model=""):
    """Return (rows, method used)."""
    suffix = name.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        return _frame_to_rows(pd.read_csv(io.BytesIO(data), dtype=str, comment="#")), "CSV (no AI)"
    if suffix in ("xlsx", "xlsm"):
        return _frame_to_rows(pd.read_excel(io.BytesIO(data), dtype=str)), "Excel (no AI)"
    if suffix == "pdf":
        if key:
            return extract_pdf(data, provider, key, model), f"PDF via {provider} - check every row"
        rows = demo_rows(data)
        if rows is not None:
            return rows, "DEMO MODE: pre-extracted JSON for this sample PDF"
        raise AIError("No API key, and this is not one of the sample PDFs. Add a key or upload CSV/XLSX.")
    raise ValueError("Upload a CSV, XLSX or PDF file.")
