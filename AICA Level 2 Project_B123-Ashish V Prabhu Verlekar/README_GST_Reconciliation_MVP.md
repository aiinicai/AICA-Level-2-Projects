# GST Reconciliation MVP — Streamlit

## 1. Overview

This is a local Streamlit application for invoice-wise reconciliation of Tally Books ledger Excel exports against GSTR-8A.

The application supports:
- Uploading multiple Tally Books Excel files and one GSTR-8A Excel file.
- Automatic column detection (no manual mapping screen).
- Global voucher deduplication across Books files.
- Invoice reconciliation and categorisation into Matched – Agree, Books Not in 8A, Portal Not in Books, Value/Tax Differences and Manual Review.
- Reviewer decisions through dropdowns in the app.
- Excel reconciliation report export.

**Important:** A reconciliation result is a review aid. It does not by itself establish ITC eligibility. Review source records, amendments, credit/debit notes, tax differences and applicable GST provisions before finalising conclusions.

## 2. Files to keep together

Keep these two files and the Python application in the same folder:

- `GST_Reconciliation_Streamlit_UserDecisionRefresh_Workflow.py`
- `Run_GST_Reconciliation_MVP.bat`

This README can also be kept in that folder.

## 3. Prerequisites

- Windows 10/11
- Python 3.11 or later installed
- Internet connection for initial package installation, if packages are not already installed

During Python installation, select **Add Python to PATH**.

## 4. Start the application (recommended)

1. Place the Python application and BAT file in the same folder.
2. Double-click `Run_GST_Reconciliation_MVP.bat`.
3. The BAT file checks for the required packages and installs them if missing.
4. Streamlit should open in your default browser at:

   `http://localhost:8501`

If the browser does not open automatically, copy the URL above into your browser.

## 5. Manual setup / launch

Open Command Prompt in the application folder and run:

```bat
python -m pip install --upgrade pip
python -m pip install streamlit pandas openpyxl
python -m streamlit run GST_Reconciliation_Streamlit_UserDecisionRefresh_Workflow.py
```

## 6. Basic usage

1. Enter the entity name, recipient GSTIN, financial year and tolerance in the sidebar.
2. Upload the Tally Books ledger Excel exports (multiple files are allowed).
3. Upload the GSTR-8A Excel workbook.
4. Review the detected column preview and any detected-field exceptions.
5. Click **Run reconciliation**.
6. Review the dashboard categories and invoice-level records.
7. In applicable review categories, select a **User Decision** from the dropdown and add a **Decision Audit** note where relevant.
8. Click **Refresh reconciliation** to rerun the process using the current uploads and settings.
9. Download the generated Excel reconciliation workbook.

### Reviewer decisions

The available decisions include:
- `Pending Review`
- `Accept as Reconciled`
- `Reject`
- `Keep for Manual Review`

Depending on the app workflow, accepted and rejected items are shown in separate reviewer outcome tabs. A reviewer-accepted item is not automatically a system “Matched – Agree” item. Confirm that decisions are retained as expected after refresh and inspect the exported workbook.

## 7. Troubleshooting

### Python is not found
Install Python and enable **Add Python to PATH**, then reopen Command Prompt or double-click the BAT file again.

### Missing packages
Run:

```bat
python -m pip install streamlit pandas openpyxl
```

### Port 8501 is already in use
Run the application on another port:

```bat
python -m streamlit run GST_Reconciliation_Streamlit_UserDecisionRefresh_Workflow.py --server.port 8502
```

Then browse to `http://localhost:8502`.

### Application error
Expand **Technical details (for troubleshooting)** in Streamlit, copy the traceback, and retain the source workbooks used for that run. Do not rely on dashboard totals until the issue is resolved and results are validated.

## 8. Data handling and security

The app is intended to process uploaded workbooks locally on your PC through the local Streamlit server. Treat the source files and generated reconciliation report as confidential client records. Store them in access-controlled folders and follow your firm's data retention and security procedures.

## 9. Output

The app generates a downloadable Excel report named:

`GST_Reconciliation_Report.xlsx`

The exported file is an `.xlsx` report, not a macro-enabled `.xlsm` workbook. It therefore does not include a VBA-based Excel refresh button.
