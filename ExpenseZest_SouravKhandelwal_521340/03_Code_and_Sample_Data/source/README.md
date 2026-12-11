# ExpenseZest

ExpenseZest is an expense reimbursement tool that each organization installs and runs on its own computer. It reads receipts, suggests the expense type, checks claims against policy, and helps reviewers spot risk. Everything runs locally: receipts and data never leave the machine.

## Start

1. Open PowerShell in this folder.
2. Run `.\start.ps1` and open http://localhost:8000.
3. On the first run, the setup wizard asks for the organization name, base currency, branches and the first Administrator.

To explore with a fictitious organization instead, run `.\start.ps1 -Demo` on an empty database. All demo users share the password defined as `DEMO_PASSWORD` in `backend/scripts/seed_demo.py`.

After changing interface code, run `.\start.ps1 -Rebuild`.

## What is inside

- **Backend**: Python, FastAPI, SQLite (`data/expensezest.db`), Alembic migrations, and an append-only audit log enforced by database triggers.
- **Interface**: React 19, TypeScript, Tailwind CSS v4, shadcn/ui, Motion and Recharts. Status ribbons mark claims as Approved, Under process or Rejected.
- **Receipt reading**: the PDF text layer first, then on-device OCR (RapidOCR on ONNX Runtime) for photos and scans.
- **Expense-type prediction**: a TF-IDF and logistic-regression model that learns from confirmed claims and retrains automatically. Until it has enough data, it uses the keywords an Administrator sets.
- **Claim risk**: weighted signals, such as amount versus receipt, duplicates, late claims and prior declines, and later a learned decline model. Only Managers and AP see the score. It is advisory and never approves or blocks a claim.
- **Exports**: an Excel register and an optional Tally XML file (Administration › Organization › Accounting export).

## Folders

| Folder | Contents |
|---|---|
| `backend/` | API, models, AI, tests (`.venv\Scripts\python -m pytest`) |
| `frontend/` | React source; the build output goes to `frontend/dist` |
| `data/` | Database, attachments, exports, trained models and logo (back this folder up) |
| `tools/node/` | Portable Node.js, used only to build the interface |

## Settings

Optional environment values go in `backend/.env`, with the prefix `EZ_`:
- `EZ_SECRET_KEY`
- `EZ_BASE_URL`
- `EZ_DATA_DIR`
- `EZ_GRAPH_*`, to send email notifications through Microsoft 365.
