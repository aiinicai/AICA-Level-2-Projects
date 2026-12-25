# Sample US Bank Inc: SOX / FDICIA Internal Controls Model

**AICA Level 2 Capstone Project, ICAI**  
Prepared by: CA Umashankar J  
Membership No. 207999  
Batch No. B124, Chengalpattu

> All data is fictitious. This project is not affiliated with any real bank.

## Objective
To show how a bank can record its controls, test them, track deficiencies and report to senior management and the Audit Committee in one application.

## Modules
| Menu | Purpose |
|---|---|
| Executive Dashboard | Red/Amber/Green status, key figures, charts and ageing |
| Risk & Control Matrix | Processes, risks, controls, assertions, COSO principle and owners |
| Control Testing | Sample selection, evidence upload and reviewer sign-off |
| Continuous Monitoring | Rule-based checks on bank transactions |
| Deficiencies | Severity classification, action plans and ageing |
| ITGC & Access | Segregation of duties, leavers, privileged access and change management |
| SOX 302 Certification | Quarterly sub-certifications, reminder drafts and audit trail |
| Audit Committee MIS | Dashboard with PDF and PowerPoint downloads |
| AI Assistant | Record search, control-description check and deficiency draft |

## Sample data
Five controls (wire transfers, BSA/AML, CECL allowance, deposits and core banking access), 120 transactions with planted exceptions, access and change records, and four deficiencies. You can also import your own test data from Excel using the template in the app.

## Technology
Python 3.14, Streamlit, SQLite, pandas, Plotly, ReportLab, python-pptx, openpyxl. PyInstaller builds the optional EXE. The Claude API is optional for the AI Assistant.

## How to run (Windows 64-bit)
1. Install 64-bit Python 3.14 from python.org.
2. Download all project files into one folder.
3. Run `1_SETUP.bat` (needs internet) and wait for **SETUP COMPLETED**.
4. Run `2_RUN.bat`. The app opens at `localhost:8501`.
5. Optional: run `3_BUILD_EXE.bat`. The EXE is created in `dist\ICFR_Model`.

## Files
| File | Purpose |
|---|---|
| `app.py` | Application code |
| `launcher.py` | Starts the app |
| `requirements.txt` | Library list |
| `1_SETUP.bat`, `2_RUN.bat`, `3_BUILD_EXE.bat` | Setup, run and build |
| `README.txt` | Short installation notes |

## Assumptions and limitations
- Severity rule: a remote likelihood is a Control Deficiency. Otherwise, an amount at or above materiality (default $5 million) is a Material Weakness, and at or above 20% of it is a Significant Deficiency. This is a simplification and does not replace professional judgment.
- Sample sizes are illustrative.
- There are no user logins, so reviewer sign-off relies on the typed name.
- There is no live core banking connection, and emails are not sent automatically.
- With a Claude API key, the records used in a question are sent to Anthropic. Do not enter real client data.

## AI assistance
The code was generated with Claude, an AI assistant by Anthropic, from the author's requirements.
