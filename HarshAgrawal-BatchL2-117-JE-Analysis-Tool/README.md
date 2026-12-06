# JE Analysis Tool: Journal Entry Testing & Trial Balance Reconciliation

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20offline-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

**Capstone project.** An offline desktop application that lets auditors test journal entries and reconcile
the trial balance in seconds. Load an opening TB, a closing TB and a GL entry dump; the tool runs 19
journal-entry tests, Benford's Law and a full TB roll-forward, then produces a risk-ranked Excel workpaper.

**Run it:** the ready-to-run program `JE_Analysis_Tool.exe` is in the [`release/`](release/) folder -
download it and double-click. No Python is needed. The full
[**User Guide (PDF)**](docs/JE_Analysis_Tool_User_Guide.pdf) explains every screen, parameter and test.

![Overview of results](docs/img/04_overview.png)

## Problem statement
Journal-entry testing (SA 240 / ISA 240) and TB reconciliation are required on every audit, but they are
usually done by hand in Excel or with costly licensed tools. Manual work is slow on large ledgers, hard to
repeat, and client data often cannot be uploaded to cloud tools for confidentiality reasons.

## Solution
* **Offline and private:** runs on the auditor's own PC (local server on `127.0.0.1`, browser-style window);
  no internet, no cloud, data kept in memory only.
* **Minimal standard input:** 3 TB columns and 5 GL columns are enough; Tally/ERP headers are mapped automatically.
* **19 tests** modelled on the IDEA Smart Analyser JE conditions (C01-C18, X01), **Benford's Law** (1st and
  first-two digits, Nigrini MAD), and an **Exceptions Master** with a weighted risk score.
* **TB reconciliation:** Opening + GL movement - Closing = 0 for every account, plus 4 control checks.
* **Excel workpaper** ready to file as audit evidence; scales to about **10 lakh GL lines**.

## Screenshots
| Load data | TB reconciliation |
|---|---|
| ![Load](docs/img/02_loaded.png) | ![Recon](docs/img/05_recon.png) |
| **Exceptions Master** | **After remediation: reconciled** |
| ![Master](docs/img/07_master.png) | ![After](docs/img/10_after_top.png) |

## Quick start
| I want to... | Do this |
|---|---|
| Use the app | Download `release/JE_Analysis_Tool.exe` and double-click it |
| Run from source | Install Python 3.10+, then `pip install -r requirements.txt` and `python run_app.py` (Windows: double-click `run_app.bat`) |
| Try a demo | Load the 3 files in `demo_data/1_Before`, set *Large amount threshold* = 1000000, click **Run analysis**; then repeat with `demo_data/2_After_Remediated` |
| Build the exe | Windows: double-click `build_exe.bat` (creates `dist\JE_Analysis_Tool.exe`) |
| Run the tests | `python -m pytest tests -q` |

## Technology
Python 3 · pandas · openpyxl / python-calamine (reading) · XlsxWriter (workpaper) · standard-library HTTP
server · vanilla HTML/JavaScript UI (no external CDN) · PyInstaller (single exe) · Inno Setup (installer) ·
pytest.

```
Input files ──► loader.py (read, map headers, clean, validate)
                  ├─► recon.py     TB roll-forward + control checks
                  ├─► criteria.py  C01-C18, X01, Exceptions Master
                  └─► benford.py   1D / F2D + MAD
                        └─► report.py  Excel workpaper     server.py + static/index.html  UI
```

## Author
**Harsh Agrawal** - AICA Level 2 capstone project.  Demo video: [add your YouTube link here]

---
# Technical reference

## 1. Inputs: standard minimal format

| File | Required columns | Optional columns |
|---|---|---|
| **Opening TB** | `Account_Code`, `Debit`, `Credit` | `Account_Name` |
| **Closing TB** | `Account_Code`, `Debit`, `Credit` | `Account_Name` |
| *or* **Combined TB** (one file) | `Account_Code`, `Opening_Debit`, `Opening_Credit`, `Closing_Debit`, `Closing_Credit` | `Account_Name` |
| **GL entry dump** (one row per journal line) | `Journal_No`, `Posting_Date`, `Account_Code`, `Debit`, `Credit` | `Entry_Time`, `Account_Name`, `Narration`, `Source`, `User`, `Period` |

* Accepted file types: CSV, TXT (comma, tab, pipe or semicolon separated), XLSX, XLS.
* Dates can be `dd-mm-yyyy`, `dd/mm/yyyy` or `yyyy-mm-dd`, and may include a time.
  If there is no `Entry_Time` column, the time part of `Posting_Date` is used.
* You can give one signed `Amount` column (Dr +, Cr −) instead of Debit/Credit.
  Values like `1,23,456.00`, `(500)`, `500 Cr` and `₹` are all read correctly.
* Common ERP and Tally headers are mapped automatically, for example Voucher No,
  Date, Ledger, Dr, Cr, Voucher Type and Created By. The list is in `jvtool/config.py → ALIASES`.
* If an optional column is missing, only the tests that need it are skipped.
  For example, the time test is not run when there is no time stamp.
* Templates are in `templates/` and can also be downloaded from the app.

## 2. TB reconciliation (per account)

```
Opening GL Balance  = Opening Debit − Opening Credit
GL Movement         = GL Debit Movement − GL Credit Movement
Derived Closing     = Opening GL Balance + GL Movement
Closing TB Balance  = Closing Debit − Closing Credit
Difference          = Derived Closing − Closing TB Balance        (expected 0)
```
Each account gets a status: Matched / Difference / In GL only (not in TB) /
TB moved but no GL entries. Four control checks also run: opening TB balanced,
closing TB balanced, GL balanced, and net TB movement = net GL movement.

## 3. Criteria

| ID | Criterion (IDEA Smart Analyser) | Type |
|---|---|---|
| C01 | JEs posted at specific times (outside business hours) | Exception |
| C02 | JEs with rounded amounts | Exception |
| C03 | JEs with large amounts (threshold, or auto 99th percentile) | Exception |
| C04 | JEs posted on weekends | Exception |
| C05 | JEs posted on specific dates (your dates + 26-Jan/15-Aug/2-Oct + FY end) | Exception |
| C06 | Missing JEs (gaps in voucher number series) | Summary |
| C07 | JEs with specific comments (keywords / blank narration) | Exception |
| C08 | JEs by period | Summary |
| C09 | Out-of-balance JEs | Exception |
| C10 | JEs with amounts ending in 999 | Exception |
| C11 | JEs by period & journal source | Summary |
| C12 | Duplicate JEs (same account + amount + date; identical journals) | Exception |
| C13 | Summary by account combinations (rare pairs flagged) | Exception |
| C14 | Summary by account number | Summary |
| C15 | Account balances by journal source | Summary |
| C16 | Account balances by period | Summary |
| C17 | JEs by user | Summary |
| C18 | JEs by journal source *(extra)* | Summary |
| X01 | JEs outside the audit period (cut-off) *(extra)* | Exception |
| Benford | First digit and first-two digits, Nigrini MAD conformity *(from reference suite)* | Analytic |

The **Exceptions Master** has one row per flagged journal, with the criteria it
hit and a weighted **risk score** (0–100). Use it to select your sample.
All thresholds can be changed in the Parameters panel.

## 3a. Large files (tested with 10 lakh GL lines)
| Step | CSV (81 MB) | Excel .xlsx (44 MB) |
|---|---|---|
| Read GL dump | ~10 s | ~25 s (with python-calamine; ~95 s without it) |
| Run all criteria and reconciliation | ~20 s | ~20 s |
| Excel workpaper download | ~50 s | ~50 s |
| Memory used | ~1.8 GB | ~1.8 GB |

* Excel's own limit is 10,48,576 rows per sheet. For bigger GL dumps, export to **CSV**: the tool has
  no row limit, only your PC's memory (allow roughly 2 GB of RAM per 10 lakh lines).
* CSV is the fastest input format. Upload limit: 750 MB per file (env `JE_MAX_UPLOAD_MB`).
* Workpaper detail sheets are capped at the Excel row limit; the on-screen tables are not.

## 4. Running it

One-time setup (Python 3.10+):
```
pip install -r requirements.txt
```
Browser app. On Windows, double-click `run_app.bat`. On other systems run:
```
python run_app.py
```
Then: load the files (**Select my files**), check the parameters, click **Run analysis**, and click **Download Excel workpaper**.

Command line (batch, no browser):
```
python jv_cli.py --tb-open TB_Opening.csv --tb-close TB_Closing.csv --gl GL_Dump.csv --out JV_Report.xlsx --param large_amount_threshold=1000000
```

## 5. Excel workpaper
The **Summary** sheet has hyperlinks to every sheet. The workbook also contains:
**TB Reconciliation** (totals and differences highlighted), **Exceptions Master**,
one sheet per criterion, **Benford** (tables and charts) and **Data Validation**
(row-level problems in the GL file).

## 6. Folder layout
```
run_app.py / run_app.bat   launch browser UI
jv_cli.py                  command-line runner
jvtool/loader.py           file reading, header mapping, cleaning, validation
jvtool/recon.py            TB reconciliation
jvtool/criteria.py         C01–C18, X01, Exceptions Master
jvtool/benford.py          Benford 1D / F2D
jvtool/report.py           Excel workpaper
jvtool/server.py, static/  offline local web UI (Python standard library only)
templates/                 blank input templates
sample_data/               large sample data set (about 9,000 lines)
demo_data/                 demonstration set: Before / After remediation, highlighted workbook, reports
sample_data_30/, test_data_35*/  small reconciled and all-criteria test sets
docs/                      user guide (PDF) and screenshots
tools/                     generators for sample/demo data and the user guide
tests/                     python -m pytest tests -q
release/                   ready-to-run JE_Analysis_Tool.exe
```

## 7. Windows application (.exe and installer)
**Step A: single .exe.** Double-click `build_exe.bat`. It creates `dist\JE_Analysis_Tool.exe`:
one file, with no console window and its own icon. The tool opens in its own app window
(Edge or Chrome app mode, with no address bar or tabs), or in the default browser if neither is installed.
Stop it with **⏻ Exit** or by closing the window. Messages are written to
`%LOCALAPPDATA%\JE_Analysis_Tool\je_analysis_tool.log`.

**Step B: installer (optional).** Install Inno Setup once (free:
`winget install JRSoftware.InnoSetup`), then double-click `build_installer.bat`.
It creates `installer_output\JE_Analysis_Tool_Setup.exe`. Users run that file like any other
Windows setup, and it gives them:
* a Start-menu entry and an optional desktop shortcut,
* an entry in Settings > Apps, with an uninstaller,
* no admin rights needed (it installs under the user's AppData\Local\Programs).
**Download Tool**https://github.com/Harsh-ag91/AICA-Level-2B117-JE-Analysis-Tool/releases/download/v1.0/JE_Analysis_Tool.exe
**Harsh Agrawal** - AICA Level 2 capstone project.  Demo video: [[https://drive.google.com/file/d/1R2zbkiIlXyON8dPbq-w58uITxcwzpoZv/view?usp=sharing](https://youtu.be/AbCdEf12345)]
