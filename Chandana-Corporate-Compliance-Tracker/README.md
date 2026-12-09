# Corporate Compliance Tracker

ICAI AICA Level 2 individual capstone project.

A Streamlit application that helps a Chartered Accountant firm extract company details from documents with AI, decide which statutory compliances apply using editable rules, and track them to completion.

**All data in this repository is fictional** (ABC Manufacturing Private Limited). The demonstration CIN, PAN and GSTIN must not be used for any actual statutory filing. All AI output and rule results are indicative and require verification and approval by a qualified Chartered Accountant.

## Modules

1. **AI document extraction** - upload a PDF or DOCX, extract 22 company fields with source references, then review, correct and approve them (CA approval is logged).
2. **Compliance applicability engine** - rules in `compliance_rules/rules.json` (Companies Act 2013, Income-tax, GST) are applied to the approved profile. Outcomes: Applicable, Not applicable, Requires further verification, Insufficient information. The CA approves or overrides each result.
3. **Tracker and dashboard** - approved compliances are tracked with statutory and internal dates, status and history, with Plotly charts.

## Technology

Python, Streamlit, OpenAI API, PyMuPDF, python-docx, SQLite, Pandas, Plotly, python-dotenv.

## Setup (Windows)

1. Install Python 3.10 or later.
2. Open Command Prompt in the project folder and run:
   ```
   pip install -r requirements.txt
   ```
3. Create a file named `.env` in the project folder (never upload it to GitHub):
   ```
   OPENAI_API_KEY=your_key_here
   OPENAI_MODEL=your_model_name
   MAX_UPLOAD_MB=15
   ```
4. Start the app:
   ```
   streamlit run app.py
   ```

## Tests

```
python test_system.py
```
Runs 92 automated checks on a temporary database with fictional data. It makes no OpenAI calls.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface and navigation |
| `document_extractor.py` | Reads text from PDF and DOCX |
| `ai_extractor.py` | AI extraction and format checks |
| `compliance_engine.py` | Rule engine (no thresholds in code) |
| `compliance_rules/rules.json` | Statutory rules, sources and due-date formulas |
| `compliance_page.py` | Applicability screen |
| `tracker_page.py`, `dashboard_page.py` | Tracker and dashboard screens |
| `database.py`, `compliance_store.py`, `tracker_store.py` | SQLite storage |
| `utils.py` | Upload validation and identifier checks |
| `test_system.py` | Automated tests |

## Limitations

All rules are marked "Pending" CA verification and were compiled from secondary sources. Rules for the Income-tax Act 1961 and GST cover FY 2025-26 only. Tested on one fictional document pack. See the capstone report for details.
