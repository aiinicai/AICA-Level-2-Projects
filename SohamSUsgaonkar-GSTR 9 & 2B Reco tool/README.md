# GSTR-9 PRO — User Guide

GSTR-9 PRO is an offline desktop tool for organizing GST return and ledger data into GSTR-9 working papers. It imports books and return files, prepares summary tables, compares sales and purchase records, and highlights items for review. It is intended to support a CA or GST preparer; it does **not** file a return with the GST portal or replace professional review.

## What the app does

- Keeps each client separate by GSTIN and financial year.
- Imports sales registers, purchase registers, GSTR-1, GSTR-2B and GSTR-3B data.
- Prepares expandable GSTR-9 Tables 4–18. Tables 4–7 are populated from supported mapped data; Table 6B also shows estimated ledger nature splits for inputs, input services and capital goods.
- Uses quarterly GSTR-2B “ITC Available” summary figures for a provisional Table 8A value when that sheet is present.
- Reads GSTR-3B PDF Table 6.1 tax payable, ITC utilisation and cash paid for Table 9 when the PDF layout is recognized.
- Provides sales and purchase matching, GSTR-2B purchase detail, matched purchases, unmatched/mismatched purchases, HSN Table 17, CA Review, Documents and Audit Trail views.
- Exports a draft Excel working paper and can back up the local database.

Some GSTR-9 fields need records that may not be in the files for the current year—for example next-year returns, portal-only summaries, refund/demand details or inward HSN quantities. Those fields are left blank and marked for source data or CA review. A blank means the app could not populate the field; it does not mean zero.

## Files and data formats

The upload dialog accepts multiple files in one selection. Choose the correct document type from the type list before uploading; every file in that selection is imported under the selected type.

Supported file types:

- Excel: `.xlsx`, `.xlsm`, `.xls`
- Delimited/text: `.csv`, `.tsv`, `.txt`
- Structured data: `.json` containing arrays/records
- PDF: machine-readable, table-based PDFs; filed GSTR-1 and GSTR-3B summary PDFs have dedicated readers

Scanned/image-only PDFs are not OCR-processed. Arbitrary PDFs must contain extractable tables. For spreadsheets, the importer looks for common column headings. If it cannot identify required columns, it may offer a manual column-mapping prompt. Use a consistent register layout and verify that dates, invoice numbers, GSTINs and tax values mapped correctly.

### Select the right type before upload

| Type | Select for |
|---|---|
| `SALES` | Sales/outward register and credit/debit note ledger used for books and HSN analysis |
| `PURCHASE` | Purchase register or Tally purchase register used for books and Table 6B ledger analysis |
| `GSTR1` | Filed GSTR-1 return data or supported filed GSTR-1 PDF summary |
| `GSTR2B` | GSTR-2B workbook or supported GSTR-2B data |
| `GSTR3B` | GSTR-3B return workbook or supported filed GSTR-3B PDF |

For GSTR-2B invoice-level purchase matching, the importer reads supported invoice and note sheets. The quarterly “ITC Available” sheet is also used for a provisional Table 8A summary when present. Always check the imported file list and exceptions after upload.

## First launch and client setup

1. Start the app using one of the methods in [Run the app](#run-the-app).
2. Click **New client**.
3. Enter the client name, GSTIN, financial year (for example `2025-26`), aggregate turnover and reviewing CA.
4. Confirm that the client name, GSTIN and financial year in the top banner are the intended project before importing anything.

The app checks a return’s GSTIN against the open client when it can read the GSTIN from the source. A mismatch is rejected. Use a separate client project for each GSTIN and financial year.

## Typical workflow

1. **Create or open the client.** Select the project in the client list at the top.
2. **Upload files in batches by type.** Set the type list (for example `PURCHASE`), click **Upload files**, select one or more files of that type, and wait for the import to finish. Repeat for each type.
3. **Review upload results.** Read any error or exception message. Open **Documents** to check which files were stored and the **CA Review** tab for RED/AMBER observations.
4. **Check GSTR-9 tables.** In the **GSTR-9** section, expand a table using its arrow. Expand Table 6B for its estimated ledger classifications. Figures marked as estimates or needing review should be verified against source documents and the portal.
5. **Reconcile books and returns.** In **GSTR-2B vs Books**, inspect **Reconciliation**, **Purchase Matching**, **GSTR-2B Detail**, **Matched Purchases** and **Unmatched / Mismatched Purchases**. Use the search field to filter displayed rows.
6. **Resolve data issues.** Correct the source file or mappings, then upload the corrected file. If the importer has been updated since the original upload, use **Reprocess imports** to reread all stored source files for the current client.
7. **Review and approve supported tables.** Click **Approve table** and enter table number `4`, `5`, `6` or `7`, reviewer name and remarks. Approval is tied to the current figures; if the underlying figures change, the approval is revoked and should be reviewed again.
8. **Export and back up.** Use **Export Excel** to save draft working papers. Use **Backup** to save a copy of the database before major changes or client deletion.

## Main sections and tabs

### GSTR-9

- **CA Review:** prioritized RED/AMBER findings, import exceptions and review observations.
- **GSTR-9 Tables:** expandable summaries and row details for Tables 4–18. Search filters the displayed table rows. The first amount column is labelled **Taxable / payable** because it is used for taxable values in some tables and tax payable in Table 9.
- **Table 6B Ledger Detail:** purchase-ledger based classification into inputs, input services, capital goods or unclassified. This is an estimate from ledger names and transaction data, not a definitive accounting conclusion.
- **Sales Matching:** books sales compared with GSTR-1.
- **HSN Table 17:** outward HSN/UQC/rate/quantity and values derived from imported sales rows where those fields are available.
- **Documents:** uploaded source documents; select a document row before using **Delete document**.
- **Audit Trail:** recorded app actions for the client.

### GSTR-2B vs Books

- **Reconciliation:** aggregate comparisons between books, GSTR-1, GSTR-3B and GSTR-2B where data is available.
- **Purchase Matching:** invoice-level purchase register comparison with GSTR-2B.
- **GSTR-2B Detail:** detailed books-to-GSTR-2B amounts and differences.
- **Matched Purchases:** exact and unique amount/date-based matches, including possible matches with different invoice numbers that should be verified.
- **Unmatched / Mismatched Purchases:** only purchase rows that are not in the matched set, including missing or amount-mismatched entries.

## Toolbar actions

- **New client:** creates a client project.
- **Load/Reset sample:** loads the built-in sample project. Resetting the sample clears that sample’s stored imports and approvals; it does not reset other client projects.
- **Upload files:** imports one or more files of the selected type.
- **Reprocess imports:** rereads the current client’s stored source files using the current importer. It replaces imported rows for those same files. It does not recover source files that are missing from the client storage folder.
- **Delete document:** deletes the selected document and its imported rows from the client.
- **Delete client:** permanently deletes the selected client’s database records and stored source files after a GSTIN confirmation. Make a backup first if the records may be needed later.
- **Adjustment:** adds a documented manual adjustment to supported GSTR-9 rows. Enter the row, values and reason/reference. Adjustments should be supported by working papers.
- **Approve table:** records reviewer name and remarks for supported Tables 4–7.
- **Export Excel:** creates a draft workbook with available GSTR-9 tables, source mapping, reconciliations, matching and CA review details.
- **Backup:** saves an **unencrypted** SQLite database backup to the chosen path. Store it securely because it contains client tax and financial information.
- **Search:** filters the visible rows in the current views. Clear the search text to show all rows again.

## Run the app

### Run from Python

Keep `GSTR9.py` in the application folder. Install Python 3, then install the required libraries from Command Prompt:

```bat
py -3 -m pip install openpyxl xlrd pymupdf
```

Start the app from that folder:

```bat
py -3 GSTR9.py
```

If the `py` command is unavailable, use `python` in place of `py -3`.

### Build and run the Windows EXE

Keep `Build_GSTR9_EXE.bat` beside `GSTR9.py`. Double-click the batch file. It checks for Python 3, installs PyInstaller and the app’s data-reading libraries if they are missing, and builds:

```text
GSTR9_PRO.exe
```

The EXE is written into the same folder as the batch file and `GSTR9.py`. The first build may take several minutes and may require an internet connection for package installation. After a successful build, double-click `GSTR9_PRO.exe` to launch the app. If you change the Python source, run the batch file again to rebuild the EXE.

## Where client data is stored

The app stores its SQLite database and copies of imported source files under:

```text
%USERPROFILE%\GSTR9_PRO\
```

Client projects are stored separately by GSTIN and financial year. Back up the database regularly and keep the backup and source documents in a secure location. Avoid deleting or moving the app’s client storage folders manually while the app is in use.

## Important review notes

- The app produces **draft working papers**, not an official GSTR-9 filing JSON or portal submission.
- A matching status is a reconciliation aid. Review document number, date, GSTIN, tax amounts and source references before relying on it.
- A Table 8A amount derived from GSTR-2B summaries depends on the quarter files uploaded and should be checked for complete FY coverage and eligibility treatment.
- Table 9 figures depend on the uploaded GSTR-3B periods and whether Table 6.1 could be extracted from their PDF layouts. Reprocess earlier uploads after updating the app so new fields are imported.
- Tables needing next-year, portal-only, refund/demand, import or HSN detail remain for manual/source review when those records are unavailable.
- Ledger classification and all estimates must be reviewed by the responsible CA/GST professional before filing.

## Troubleshooting

| Issue | What to do |
|---|---|
| Batch file says Python 3 was not found | Install Python 3 and enable **Add Python to PATH**, then run the batch file again. |
| EXE build fails while installing packages | Confirm internet access, then run `py -3 -m pip install pyinstaller openpyxl xlrd pymupdf` in Command Prompt and rerun the batch file. |
| App says a PDF has no supported tables | Confirm that it is a text-based filed GSTR-1/GSTR-3B summary PDF, not a scan. Scanned PDFs require OCR before import. |
| Columns are not identified | Check the selected file type and headings. Use the manual column mapper if offered, or prepare a clean register with clear invoice number, date, GSTIN, taxable value and tax columns. |
| Return rejected for GSTIN mismatch | Open/create the client project matching the GSTIN printed in the return. |
| Updated importer fields are blank for old uploads | Open the client and click **Reprocess imports** to reread its stored source files. |
| Some rows show source required or CA review | Upload the relevant source records if available, or enter/review the figures through the appropriate professional workflow. Blank values are not zero values. |

