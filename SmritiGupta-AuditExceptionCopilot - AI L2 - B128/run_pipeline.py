"""Runs the SAME steps as the n8n workflow, from Python (handy to test without n8n).
Needs the service running:  python -m uvicorn app:app --port 8000
Run:  python run_pipeline.py        -> output/audit_working_paper.xlsx
"""
from pathlib import Path

import pandas as pd
import requests

API = "http://localhost:8000"
Path("output").mkdir(exist_ok=True)

with open("data/journal_entries.csv", "rb") as f:
    analysis = requests.post(f"{API}/analyze", files={"file": f}, data={"top_n": 25}, timeout=120).json()
print(f"Entries: {analysis['total_entries']}  Flagged: {analysis['total_flagged']}  "
      f"Drafting top {len(analysis['flagged'])}...")

rows = []
for e in analysis["flagged"]:
    rows.append(requests.post(f"{API}/draft", json=e, timeout=180).json())

df = pd.DataFrame(rows)
df["ca_decision"] = ""      # CA fills: Accept / Edit / Reject
df["ca_comments"] = ""
df.to_excel("output/audit_working_paper.xlsx", index=False, sheet_name="Exceptions for CA review")
print("Saved output/audit_working_paper.xlsx")
print(df[["entry_id", "risk_score", "amount", "drafted_by", "status"]].head(8).to_string(index=False))
