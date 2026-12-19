"""The small web service n8n talks to.  Start with:  python -m uvicorn app:app --port 8000
Open http://localhost:8000/docs to try it in the browser.
"""
import io

import pandas as pd
from fastapi import FastAPI, File, Form, UploadFile
from pydantic import BaseModel

import checks
import sarvam

app = FastAPI(title="Audit Exception Copilot")


@app.get("/health")
def health():
    return {"status": "ok", "sarvam_key_set": bool(sarvam._key())}


@app.post("/analyze")
async def analyze(file: UploadFile = File(...), top_n: int = Form(25)):
    """Upload the journal-entry CSV or Excel. Returns the top_n riskiest entries with reasons."""
    raw = await file.read()
    if file.filename.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw))
    else:
        df = pd.read_csv(io.BytesIO(raw))
    missing = {"entry_id", "posting_date", "doc_date", "vendor_id", "vendor_name", "amount",
               "created_by", "approved_by", "account_code", "account_name"} - set(df.columns)
    if missing:
        return {"error": f"Missing columns: {sorted(missing)}"}
    return checks.run_all(df, top_n=top_n)


class Entry(BaseModel):
    entry_id: str
    posting_date: str
    doc_date: str
    vendor_id: str
    vendor_name: str
    account: str
    amount: float
    created_by: str
    approved_by: str
    tests_failed: list[str] = []
    reasons: list[str]
    criteria: list[str]
    risk_score: int = 0
    translate_to: str = "hi-IN"


@app.post("/draft")
def draft(entry: Entry):
    """Writes the draft audit observation (English + Hindi) for ONE flagged entry."""
    e = entry.model_dump()
    d = sarvam.draft_observation(e)
    t = sarvam.translate(d["text"], entry.translate_to)
    return {
        "entry_id": entry.entry_id,
        "risk_score": entry.risk_score,
        "amount": entry.amount,
        "vendor_id": entry.vendor_id,
        "reasons": "; ".join(entry.reasons),
        "observation_en": d["text"],
        "observation_hi": t["text"],
        "drafted_by": d["source"],
        "amount_check_passed": d["amount_check"],
        "notes": " | ".join(x for x in (d["note"], t["note"]) if x),
        "status": "DRAFT - pending CA review",
    }
