# ExpenseZest: Capstone Submission (ICAI Level 2 AI Course)

| Folder | Contents |
|---|---|
| `01_Prompt_File/` | Prompt and Instruction File (Word and PDF): the extraction, prediction, policy-validation and risk-scoring instructions, with sample inputs and outputs, plus the prompts used to build the tool |
| `02_Project_Summary/` | Project Summary (Word and PDF): problem, solution and architecture, tools and models, CA impact and controls |
| `03_Code_and_Sample_Data/source/` | Clean source code: Python backend (`backend/`), React interface (`frontend/`), tests, `start.ps1` |
| `03_Code_and_Sample_Data/requirements.txt` | Python dependencies |
| `03_Code_and_Sample_Data/sample_data/` | Anonymized sample data (see below) |

## Sample data (all fictitious)

- `receipts/`: five PDF receipts and one photo-style PNG. Each is stamped "SAMPLE DOCUMENT - NOT A REAL RECEIPT".
- `sample_outputs.json`: what the tool extracted and predicted for each receipt, plus policy-validation and risk results from the demo organization.
- `export_example/`: one approved claim exported as an Excel voucher register and Tally Prime XML (one file per branch).
- `sample_prior_claims.csv`: the format for uploading claims made before the tool was introduced.

The demo organization ("Northwind Advisory (Demo)"), its people and its vendors are invented. No real client, company or personal data is included.

## Running the tool

1. Install Python 3.14 (the version the tool was built and tested with) and Node.js 22 or later.
2. Open PowerShell in `source/` and run `.\start.ps1 -Demo`. This loads the demo organization; `.\start.ps1` alone starts an empty installation with a setup wizard.
3. Open http://localhost:8000. Demo users share the password defined as `DEMO_PASSWORD` in `backend/scripts/seed_demo.py`.
4. To regenerate the sample outputs, run `.venv\Scripts\python scripts\capstone_samples.py <folder>` from `source/backend` after loading the demo.
5. To run the tests, run `.venv\Scripts\python -m pytest` from `source/backend`.

Disclaimer: AI predictions and risk scores in ExpenseZest are advisory. They do not constitute financial, tax, legal or audit advice.
