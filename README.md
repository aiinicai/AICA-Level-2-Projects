# ForeignAsset Workbench - Schedule FA and Foreign Income

**Participant:**CA Nupura Rawal | **Membership No.:** 162495 | **AICA Level 2 Batch:** 128

A Streamlit app that reads foreign broker and bank statements, converts each value at the SBI TT buying rate for the required date, computes Schedule FA Tables A1, A2, A3 and C (immovable property) for calendar year 2025, prepares Schedules FSI and TR for FY 2025-26 with a Form 67 reminder, and flags Black Money Act exposure against the Rs 20 lakh relaxation. It also shows the average tax rate working, checks previous years' ITR JSON for omissions, and emails the reviewed result through n8n. AI is used only to read PDFs and to reword the memo note; all figures are computed by code after the user confirms the data. All data is synthetic.

## Run (Windows)
1. Install Python 3.11+ (tick "Add to PATH").
2. Double-click `02_Source_Code/start_app.bat`.
3. Load a sample taxpayer, review, confirm, download.

Publishing and hosting steps: `03_User_Guide/Deployment_and_Publishing_Guide.docx`. Email set-up: `07_n8n/n8n_Email_Guide.docx`.

**Hosted demo link:** [add after deployment]

Tests (from this folder, after installing requirements): `python -m pytest 05_Test_Evidence/tests -v`
The expected-results test recalculates the workbook with LibreOffice if present; otherwise it uses the pasted Python column.

## Folder map
| Folder | Contents |
|---|---|
| 00_Rulebook | Rulebook summary for CA verification (machine version: 02_Source_Code/rules.yaml) |
| 01_Prompt | Prompts used |
| 02_Source_Code | App, engine, rules, saved exchange rates |
| 03_User_Guide | User guide |
| 04_Project_Report | Project report |
| 05_Test_Evidence | Test report, pytest tests and log, screenshots |
| 06_Presentation | 7-slide deck, video script and tools list (Video_Script_and_Tools_Used.docx) |
| 07_n8n | n8n email workflow (import file) and guide |
| sample_data | Four fictional taxpayers, prices, rates, expected results |

Video Link: https://drive.google.com/file/d/1uNYLN0SrTxXJHP1_9W-KLpfJP7ZKfxTg/view?usp=drive_link

