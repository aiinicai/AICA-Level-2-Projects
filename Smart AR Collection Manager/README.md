# Smart AR Collection Manager

Smart AR Collection Manager turns a locally supplied outstanding AR report into ageing analyses and customer statements for manual email. It uses Tkinter with ttk because standard Python installations on Windows include it, and PyInstaller can bundle it with the application.

## Run on Windows

Extract the ZIP, open Command Prompt in the extracted project folder, and run the following commands using Python 3.10 or later.

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe smart_ar.py
```

After the first setup, run only the last command. The app has no network calls. On a disconnected PC, obtain compatible dependency wheels on another PC and install from the local wheel folder using the following command.

```bat
.venv\Scripts\python.exe -m pip install --no-index --find-links wheels -r requirements.txt
```

## Build a Windows executable

Run these commands on Windows from the project folder. PyInstaller itself is required on the build machine. Copy the resulting executable to the offline PC.

```bat
.venv\Scripts\python.exe -m pip install "pyinstaller>=6,<7"
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Smart_AR_Collection_Manager --hidden-import openpyxl --hidden-import xlrd smart_ar.py
```

The executable is created under `dist\Smart_AR_Collection_Manager.exe`.

## Use the app

1. In **Settings**, enter the company name, payment instructions, contact details, and optional PNG or JPEG logo. Set the bucket limits or keep 30, 60, 90 and 120. Set a default currency if the report uses one currency and leaves the currency field blank. Select the date interpretation for ambiguous text dates.
2. Choose **Open AR report**, select a CSV or Excel workbook, and choose the worksheet if prompted. Use one header row at the top and one outstanding line per row. Remove report total and subtotal lines before importing. Map each header, then choose **Analyse report**. Store identifiers as text in the source to preserve leading zeroes. Supported amounts include decimal points, properly grouped Western or Indian thousands separators and parentheses for credits. Use a separate field for currency.
3. Enter the report date and select **Apply date**. The same filters apply across tabs. Click a heading to sort and double-click a customer for invoice detail. Use **Reconciliation detail** to compare imported numeric amounts to the full ageing roll-up by currency. **Data Quality** identifies flagged rows by source row or CSV record number.
4. Choose **Export current view** to export all rows for that view and its filters, including the full-source reconciliation on a separate sheet. The dashboard export includes the top 10 table and bucket breakdown. For mixed currencies, choose a currency on the dashboard.
5. Choose **Generate statements**. For selected customers, first select the desired rows on the current page of **Customer-wise Ageing** using Ctrl or Shift. Threshold and overdue options evaluate all uploaded customers. Each statement includes every uploaded row assigned to that customer. The selected output folder receives a separate batch folder with statements and a Statement Index workbook. The index includes an email column for manual entry and a row per statement currency.

## Accounting and data-quality rules

- Ageing counts calendar days from invoice date to report date. Future dates and missing or invalid invoice dates have separate buckets. Report date controls ageing of the uploaded balances. Use a source snapshot for the same date to produce a historical statement.
- Credit notes and suspected duplicates remain in the signed totals. Duplicate checks compare the mapped customer, invoice, financial and organisational fields. Resolve duplicates in the source if their balances should be removed.
- The dashboard shows distinct customer code/name pairs and distinct customer/invoice combinations within the selected currency. Statement grouping uses customer code and name. Multiple names under one code are flagged for review. Rows missing either field remain visible in ageing and are skipped during statement creation.
- Currency amounts are never combined. Blank currencies use the configured default or appear as Unspecified. A balance threshold is applied independently in each currency with no currency conversion. A qualifying overdue item must have a positive amount and a valid due date earlier than the report date by more than the requested days. Missing or invalid due dates do not qualify.
- Invalid amounts are flagged and excluded from the numeric comparison. Reconciliation shows Incomplete and the app blocks statement generation until the amounts are corrected. A zero net total has an undefined percentage. Signed amounts can produce negative bucket shares or shares over 100%.
- A statement batch uses a new folder, so rerunning it preserves prior batches. Review the Data Quality tab and statement index before emailing. Settings and diagnostic logs are stored under `%LOCALAPPDATA%\SmartAR` on Windows.

## Source layout

| Module | Responsibility |
| --- | --- |
| `smart_ar.py` | Desktop entry point, mapping and settings dialogs, tabular views, chart, filters, background jobs, statement controls |
| `ar_data.py` | Local file readers, column mapping, validation, signed balances, ageing buckets and currency roll-ups |
| `ar_excel.py` | Excel exports, print-ready statements, file naming, batch progress and Statement Index |
| `ar_config.py` | Default settings and atomic local preference writes |
| `tests/test_workflows.py` | Import, validation, reconciliation, filters and workbook regression checks |

Run the automated workflow checks with `.venv\Scripts\python.exe -m unittest discover -s tests -v`.
