# GST Reco: Yearly GST Reconciliation App

**AICA 2 Capstone Project**

**Project download link:** [GST Reco on Google Drive](https://drive.google.com/file/d/1c7eiqADIvXW8fxHGZPf8hlNt34uexe8J/view?usp=drive_link)

| Item | Detail |
|---|---|
| Application name | GST Reco |
| Version | 1.12 |
| Type | Desktop application (Windows, also runs on macOS and Linux with Python) |
| Language | Python 3 with PyQt5 |
| Main file | `gst_reco.py` (one single file) |
| Output | One Excel workbook in the firm's standard Reco-GJ format |

---

## 1. Problem statement

A seller who sells on e-commerce platforms such as Amazon, Flipkart, Meesho, Myntra and Ajio must file GST returns every month. At the year end, the accountant has to check that the **GST portal returns** (GSTR-1, GSTR-2A, GSTR-3B and the cash and credit ledgers) agree with the **books of account** kept in Tally.

Doing this by hand is slow and error-prone:

- Thousands of invoices must be matched one by one between the portal and the books.
- Invoice numbers often differ between the portal and the books, so a simple lookup does not work.
- Amendments (B2BA, CDNRA, B2CSA) made in the same year, the previous year or the next year change the figures.
- TCS collected by many e-commerce operators must be added up platform-wise.
- The final GSTR-3B summary must explain every difference.

A full yearly reconciliation for one client can take several days of manual Excel work.

## 2. Solution

**GST Reco** is a simple desktop app that does the full yearly GST reconciliation in a few minutes. The user uploads the portal files and the Tally exports, clicks **Run Reconciliation**, and saves one Excel workbook that has the same sheets, layout and colours as the firm's own manual reconciliation file (Reco-GJ).

All work happens **offline on the user's computer**. No client data is uploaded or sent anywhere, which keeps client data private as the DPDP Act requires.

## 3. Key features

- **Professional PyQt window** with a white, blue and red theme.
- **12 upload boxes** for portal files, books files and optional other-year files. The last folder and file names are remembered.
- **Smart invoice matching** that works even when invoice numbers differ between portal and books.
- **Amendment handling** for B2BA, CDNRA and B2CSA, including previous-year and next-year amendments.
- **TCS reconciliation** grouped by platform name (Amazon, Flipkart / Shopsy, Meesho / Fashnear, Myntra, Ajio / JioMart, Nykaa and others).
- **GSTR-3B summary sheet** with output tax, ITC, electronic credit ledger, cash ledger, late fees and interest blocks.
- **Query sheet** listing every mismatch once, with a remark column for the user.
- **Exact Excel format** of the firm's file: Excel tables with total rows, live formulas, the same colour codes, and yellow cells only for manual figures.
- **Empty sheets are left out** automatically.
- **Automatic voucher type sorting** by keywords (Sale, B2B, Credit Note, Return). No settings to edit.
- **Auto-install of libraries** on first run, so it runs straight from Python IDLE.
- **Windows EXE** option, so the end user does not need Python at all.

## 4. Technology stack

| Layer | Technology | Purpose |
|---|---|---|
| Language | Python 3 (3.9 or newer) | Core logic |
| User interface | PyQt5 | Window, upload boxes, progress bar, summary table, log |
| Background work | `QtCore.QThread` | Keeps the window responsive during the run |
| Reading Excel | pandas, openpyxl (`.xlsx`), xlrd (old `.xls` Tally files) | Reads every sheet and finds the header row by its titles |
| Writing Excel | openpyxl | Builds tables, formulas, merged headings, colours and number formats |
| Matching helpers | Python standard library (`difflib`, `bisect`, `re`, `datetime`) | Similar party names, nearest date, text clean-up |
| Packaging | PyInstaller (`--onefile --windowed`) | Builds a single `GST Reco.exe` for Windows |

## 5. Inputs (12 upload boxes)

| # | Upload box | Group | Required? | Source |
|---|---|---|---|---|
| 1 | GSTR-1 (yearly) | GST Portal data | Required | GST software export |
| 2 | GSTR-2A (yearly) | GST Portal data | Required | GST software export |
| 3 | GSTR-3B (yearly) | GST Portal data | Required | GST software export |
| 4 | Sale file | Books data | Required | Tally sales register |
| 5 | ITC workbook (ITC + CN-ITC) | Books data | Required | Tally purchase register |
| 6 | Import journal | Books data | Optional | Tally import journal |
| 7 | GSTR-1 previous year | Other years and comparison | Optional | Same layout as box 1 |
| 8 | GSTR-2A previous year | Other years and comparison | Optional | Same layout as box 2 |
| 9 | GSTR-1 next year | Other years and comparison | Optional | Same layout as box 1 |
| 10 | GSTR-2B next year | Other years and comparison | Optional | Same layout as GSTR-2A |
| 11 | Tax liability and ITC comparison | Other years and comparison | Optional | GST portal report |
| 12 | Cash & Credit Ledger | Other years and comparison | Optional | GST software ledger export |

The app finds each header row by its column titles, not a fixed row number, and matches sheet names loosely (for example `CN-ITC`, `cn itc` and `CNITC` are all accepted). If a required sheet or column is missing, it stops with a clear message.

### Sample files

A full set of sample files with dummy data is included in the `sample-files` folder, one for each upload box, so the app can be tested right away:

| File | Upload box |
|---|---|
| 1 Sample - Sale file.xlsx | Sale file |
| 2 Sample - ITC workbook.xlsx | ITC workbook |
| 3 Sample - Import journal (optional).xlsx | Import journal |
| 4 Sample - GSTR-1 yearly 2025-26.xlsx | GSTR-1 (yearly) |
| 5 Sample - GSTR-2A yearly 2025-26.xlsx | GSTR-2A (yearly) |
| 6 Sample - GSTR-3B yearly 2025-26.xlsx | GSTR-3B (yearly) |
| 7 Sample - GSTR-1 previous year 2024-25.xlsx | GSTR-1 previous year |
| 8 Sample - GSTR-2A previous year 2024-25.xlsx | GSTR-2A previous year |
| 9 Sample - GSTR-1 next year 2026-27.xlsx | GSTR-1 next year |
| 10 Sample - GSTR-2B next year 2026-27.xlsx | GSTR-2B next year |
| 11 Sample - Tax liability and ITC comparison 2025-26.xlsx | Tax liability and ITC comparison |
| 12 Sample - Cash and Credit Ledger.xlsx | Cash & Credit Ledger |
| All sample files.zip | All of the above in one zip |
| Result - Reco-GJ 2025-26 made from these samples.xlsx | The output the app makes from these samples |

## 6. How the matching works

The same matching engine is used for four pairs: **B2B Sales**, **B2B Credit Notes**, **ITC** and **CN ITC**. Bills are first grouped per invoice.

| Step | Rule | Result |
|---|---|---|
| 1 | GSTIN totals agree on both sides | Matched |
| 2 | Same taxable value, IGST, CGST and SGST, whatever the invoice number | Matched |
| 3 | Remaining bills of the same GSTIN are paired by amount and the difference is flagged | Amount different / Tax class different / Only invoice value different |
| 4 | Same party (similar name or same PAN) with a different GSTIN and identical amounts | GSTIN different (shown with a "GSTIN : Portal" column) |
| 5 | Anything left | Not in books / Not on portal |

Other rules:

- **Credit notes:** a credit note with a blank GSTIN or an e-commerce operator (TCS) GSTIN is treated as a B2CS credit note; any other is a B2B credit note.
- **Amendments:** the B2B and CN rows show bills as first filed, and separate "Amended On Portal" rows show only the change.
- **One state (GSTIN) per run.** A client registered in several states is run once per state.

## 7. Output workbook

| Area | Sheets |
|---|---|
| B2B Sales | `B2B_Sale_1`, `Sale_B2B_Acc`, `Reco_B2B_Sale` |
| B2B Credit notes | `CN_B2B_1`, `CN B2B_Sale_Acc`, `Reco_CN_B2B` |
| B2CS | `B2CS_GSTR 1`, `B2Cs_Sale_Acc`, `CN B2Cs_Sale_Acc` |
| ITC | `2A`, `ITC`, `Reco_ITC` |
| CN ITC | `CN_2A`, `CN ITC`, `Reco_CN ITC` |
| Import | `Import_Acc`, `Import_2A` |
| TCS | `TCS`, `Reco_TCS` |
| Summary | `GSTR 3B`, `Query` |

- **Reco sheets** show three blocks side by side: As Per Portal, As Per Account, and Difference.
- **Query sheet** lists, for each area: not in account, not on portal, GSTIN mismatch, amount mismatch, tax amount mismatch, only invoice value mismatch, and bills amended in the next year return.
- **GSTR 3B sheet** brings everything together: output tax, ITC, the electronic credit ledger, the cash ledger, late fees and interest. Rows appear only when there is data for them.

### Colour codes (same as the firm's file)

| Colour | Meaning |
|---|---|
| Light green | Not available on the other side |
| Light blue | GSTIN difference |
| Light orange | Amount or invoice value difference |
| Light pink | Tax class difference (IGST vs CGST + SGST) |
| Yellow | Manual figure to be filled by the user |
| Red text | Notes |

## 8. How to run

### Option A: Python IDLE

1. Install Python 3 from python.org and tick **"Add python.exe to PATH"**.
2. Open `gst_reco.py` in IDLE and press **F5**, or double-click the file.
3. On the first run only, the libraries (PyQt5, pandas, openpyxl, xlrd) install automatically. This needs internet and takes a few minutes. Later runs work offline.

### Option B: Windows EXE

1. Unzip `GST_Reco_EXE_Build_Kit.zip` on a Windows PC that has Python.
2. Double-click `Build_GST_Reco_EXE.bat` once (about 5 to 10 minutes).
3. Copy the new `GST Reco.exe` to any Windows PC and double-click it. Nothing else needs to be installed.

### Using the app

1. Fill in **Client name**, **Financial year** (for example 2025-26) and **State** (for example GJ).
2. Click **Browse** next to each file you have.
3. Click **Run Reconciliation**. The progress bar and Log show each step.
4. Check the **Summary** table (Portal / Books / Difference).
5. Click **Save Excel** to save the output workbook.
6. Click **Clear** to start the next client or state.

## 9. Testing

- Tested end to end on the full sample set (all 12 uploads) and on the firm's real files.
- Output recalculated in LibreOffice: no formula errors and no circular references.
- Key figures checked against the firm's manual Reco-GJ file, for example B2CS 53,350,881.96 and Net ITC (other) 10,208,623.91 agree exactly.

## 10. Limitations

- One state (GSTIN) per run.
- Input files must follow the layouts of the sample files.
- Books voucher types are sorted by keywords only; other voucher types are listed in the Log and not taken.
- Yellow manual cells and Query remarks are filled by the user after saving.
- The EXE build needs Windows.

## 11. Data privacy

- No network calls after the first-run library install.
- No client data leaves the user's computer.
- Only a small settings file (`gst_reco_settings.json`) is saved next to the app.

## 12. Future scope

- Multiple states in a single run.
- Support for more GST software export layouts.
- Direct download of returns from the GST portal through an authorised API.
- Charts and a dashboard view of differences.

---

**Download the project:** [https://drive.google.com/file/d/1c7eiqADIvXW8fxHGZPf8hlNt34uexe8J/view?usp=drive_link](https://drive.google.com/file/d/1c7eiqADIvXW8fxHGZPf8hlNt34uexe8J/view?usp=drive_link)
