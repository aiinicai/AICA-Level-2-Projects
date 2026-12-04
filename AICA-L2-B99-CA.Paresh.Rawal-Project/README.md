# Accounts vs 2b

Desktop GST reconciliation by **Paresh Rawal & Associates, Chartered Accountants**. The app compares a purchase register with a GSTR-2B extract and produces a master register, vendor audit, Excel reports, and printable supplier verification letters.

## Windows setup

1. Install 64-bit Python 3.12 or newer and make the python command available in your terminal.
2. Extract or clone the repository.
3. Run **SETUP.bat** from the project folder. It creates a local .venv folder and installs the dependencies. Internet access is needed for this step.
4. Run **RUN.bat** to open the app.

Both scripts can be run from Command Prompt in the project directory. Keeping the terminal open makes setup and launch errors visible.

## Run from source on macOS

Use a native Python 3.12 or newer installation for your Mac. Run these commands from the project folder.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install "PyQt6>=6.8,<7" "pandas==3.1.1" "openpyxl==3.1.5"
python Accounts_vs_2b.py
~~~

The macOS commands are provided for source setup. A macOS build was not tested. This repository contains a desktop application.

## Reconcile and export

1. In **Import and Reconcile**, select the purchase register and GSTR-2B extract. Use .xlsx, .xlsm, or .csv. Save legacy .xls workbooks as .xlsx.
2. Review matches, date differences, amendments, and unmatched entries in the **Master Register** and **Vendor Withholding Audit**.
3. Use **Reports** to export Excel workbooks. The Table 4 worksheet presents reconciliation figures for review. Verify period-level eligibility and adjustments against the official statements before filing.
4. In **Legal Notice**, select a supplier. Confirm the dealer and supplier GSTINs and fill in the verified addresses. Choose **Print** or **Save PDF** for the A4 letter. The firm letterhead omits the FRN and membership number.

The purchase register importer recognizes rate-based purchase ledgers and an **Audit Fees** ledger where there is no explicit taxable-value column. For other ledger layouts, supply an explicit **Taxable Value** column and verify the imported figures against the source.

## Repository contents

| File | Purpose |
| --- | --- |
| Accounts_vs_2b.py | Application source |
| SETUP.bat | Creates the Windows environment and installs dependencies |
| RUN.bat | Starts the Windows app |
| README.md | Setup and usage |

Keep GST spreadsheets, generated reports, notices, and .venv out of version control. Before public distribution, review the [PyQt licensing terms](https://riverbankcomputing.com/software) and select an appropriate license for this repository.
