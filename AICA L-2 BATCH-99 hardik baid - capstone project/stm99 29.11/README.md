# GENIUS FINANCIAL STATEMENT PREPARATION UTILITY

Desktop application in Python (PyQt6) for preparing Financial Statements of Non-Corporate Entities in India in accordance with the ICAI *Guidance Note on Financial Statements of Non-Corporate Entities*.

## Features
- **Deterministic Decimal Engine**: Zero floating-point arithmetic; full traceability from Balance Sheet & P&L lines back to Trial Balance ledgers and Year-End Adjustments.
- **ICAI Guidance Note Formats**: Part I Balance Sheet, Part II Statement of Profit & Loss, Notes 1 to 26, AS 3 Cash Flow Statement (Indirect Method), and ICAI 1 April 2024 MSME Applicability Assessment.
- **Trial Balance Utility**: Built-in 18-column Excel Template Generator with dropdowns, XLSX/XLS/CSV importer with column mapping, 20-row preview, CY/PY tally validation, and rule-based Auto-Mapper (never silently classifies ambiguous ledgers).
- **Supporting Schedules**: Inventory Management (Notes 15, 21, 22), Fixed Asset Register & Depreciation (SLM/WDV, Notes 11 & 25), Year-End Adjustments, Partners' Capital/Current Accounts (Note 3), Disclosures & Materiality Review.
- **Professional Exports**: ReportLab A4 PDF Export & OpenPyXL Formula-Driven 10-Sheet Excel Workbook.
- **Client-Wise Storage & Security**: Local SQLite database, client/FY folder structure, transaction-safe ZIP Backup & Restore, Audit Trail, and optional password lock.

## Installation & Running

```powershell
pip install -r requirements.txt
python main.py
```

## Running Tests

```powershell
pytest -v
```

## Building Windows Executable (.exe)

```powershell
pyinstaller build_exe.spec --noconfirm
```
The standalone executable will be generated in `dist/GeniusFSUtility/`.
