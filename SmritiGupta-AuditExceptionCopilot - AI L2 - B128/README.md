# Audit Exception Copilot - how to run it (plain language)

Python finds the exceptions. Sarvam AI only writes the draft observation. n8n joins the steps.
The CA reviews everything: nothing is final until you accept it.

## One-time setup
1. Put this whole folder at `C:\audit-copilot` (the n8n workflow uses that path).
2. In PowerShell:
   ```
   cd C:\audit-copilot
   pip install pandas numpy scipy openpyxl fastapi uvicorn requests python-dotenv python-multipart
   ```
3. Sarvam key: sign up at dashboard.sarvam.ai, create an API key. Copy `.env.example` to `.env`
   and paste the key. Also check docs.sarvam.ai for the current chat model name and translate
   model name and the working chat model is `sarvam-105b` (older names like sarvam-m are retired).
   Without a key the tool still works using a built-in template (no Hindi).

## Every time
1. Make the dummy data (only once): `python generate_data.py`
2. Start the service (leave this window open): `python -m uvicorn app:app --port 8000`
3. Quick test without n8n (new window): `python run_pipeline.py`  -> `output\audit_working_paper.xlsx`
4. Score the tool: `python evaluate.py`

## Using n8n
1. Start n8n: `npx n8n` and open http://localhost:5678 (create your free local account).
2. Workflows -> Import from file -> choose `n8n_workflow.json`.
3. Click "Execute workflow". The Excel working paper appears in `C:\audit-copilot\output`.
4. If n8n says it cannot access the file, start it with:
   `$env:N8N_RESTRICT_FILE_ACCESS_TO="C:\audit-copilot"; npx n8n`

## What each file does
| File | Job |
|---|---|
| generate_data.py | Makes a dummy ledger with 80 planted errors + an answer key |
| checks.py | The six audit tests, risk score, Benford's-law vendor check |
| sarvam.py | Drafts the observation (English) and Hindi translation; checks the amount matches |
| app.py | The service n8n calls (/analyze, /draft) |
| evaluate.py | Compares findings with the answer key (recall / precision) |
| run_pipeline.py | Same steps as n8n, in Python |
| n8n_workflow.json | The n8n workflow to import |

## Controls to describe in your capstone report
- AI never decides what is an exception; fixed rules do.
- Only one entry's facts go to Sarvam; vendor names are replaced by IDs; no PAN/bank data.
- Draft amounts are cross-checked against the ledger; failures fall back to a template.
- Output is labelled "DRAFT - pending CA review" with columns for your decision and comments.
- Dummy data results (100% recall/precision) are optimistic: real ledgers are messier. Say so.

