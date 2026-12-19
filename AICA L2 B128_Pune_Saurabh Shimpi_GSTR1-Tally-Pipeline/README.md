# GSTR-1 & TallyPrime Automated Pipeline — AICA Level 2 Capstone

A desktop automation pipeline for Chartered Accountants that transforms mixed GST tax invoice PDFs into **live TallyPrime Sales Vouchers** (`localhost:9000`), **GST Offline Tool GSTR-1 JSON** (`Tables 4A, 5, 7, 12`), and **Excel Review Workbooks**, complete with startup user login, offline signed license verification, companion 24-key non-repeating License Key Generator, and white-label Software Name customization.

---

## Key Capabilities & 3-Tier Architecture

- **Presentation Layer (`02_Source_Code/main_app.py`, `ui_dialogs.py`, `ui_theme.py`, `license_key_generator.py`)**:
  - PyQt6 5-Step Sequential CA Workbench (`LoginDialog` at startup with license activation, custom software branding, collapsible sidebar, symbol-only Dark/Light theme toggle, persistent drag-to-reorder columns, `Code - State Name` selectors, Excel-style AutoFilter/Sort, Visual Preview & Raw-Text field editor, and `Auto-Apply ↓` propagation).
  - Companion `license_key_generator.py` issuing signed offline license keys with persistent SQLite enforcement guaranteeing zero collisions across the previous 24 issued keys.
- **Logical Layer (`02_Source_Code/logic/`)**:
  - `flexible_parser.py` & `pdf_extractor.py`: Layout-agnostic multi-strategy PDF parser using PyMuPDF spatial blocks, bordered & borderless semantic table detection, field synonym resolution, role-aware GSTIN attribution, date normalization, multi-page splitting, and optional Gemini / Ollama extraction via `01_Prompts/`.
  - `gst_validator.py`: Deterministic Python engine verifying 15-character GSTIN Mod-36 checksums, `DD-MM-YYYY` normalization, Intra/Inter POS state logic, `Taxable + Tax + RoundOff == Total`, and GSTR-1 bucketing (`4A_B2B`, `5_B2CL`, `7_B2CS`, `REVIEW_REQUIRED`).
  - `ledger_mapper.py`: `>90%` normalized fuzzy ledger matching against pulled Tally ledgers, expense-group guard on Sales Credit ledgers, and automatic tax/round-off reconciliation before live push.
  - `duplicate_detector.py`: Bucketed `DuplicateIndex` detecting duplicates by Invoice No, GSTIN, Party similarity, Date, Amount, and Month/Year (`CONSIDER` vs `DO_NOT_CONSIDER`).
  - `tally_xml_builder.py`: Generates TallyPrime Sales Tax Invoice XML (`<ISINVOICE>Yes</ISINVOICE>`, deterministic `REMOTEID`/`GUID`, `<BILLALLOCATIONS.LIST>`, `<RATEDETAILS.LIST>`, HSN metadata), pulls open companies/ledger names (no balances), and verifies the live active company before pushing to `http://localhost:9000`.
  - `gstr1_json_builder.py` & `excel_exporter.py`: GSTR-1 JSON (`b2b`, `b2cl`, `b2cs`, `hsn` with invoice-level Table 12 fallback & `gt` turnover) and formatted `.xlsx` workbooks.
  - `licensing.py`: HMAC-SHA256 signed license keys (`GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX`), PBKDF2-HMAC-SHA256 password hashing, and 24-key non-repeat guard.
- **Database Layer (`02_Source_Code/database/`)**:
  - Normalized SQLite (`schema.sql`, `connection.py` with WAL mode, `repositories.py`) storing multi-company GSTIN profiles, invoice formats, pulled Tally ledger names, remembered ledger rules, deduplicated invoices, export logs, `app_users`, `app_licenses`, and `app_settings`.

---

## Project Structure (AICA Format)

```text
AICA-L2-GSTR1-Tally-Pipeline/
├── 01_Prompts/
│   ├── invoice_extraction_prompt.txt
│   └── ledger_mapping_prompt.txt
├── 02_Source_Code/
│   ├── assets/                    # Multi-resolution .ico and .png software icons
│   ├── bootstrap.py               # Automatic runtime dependency installer
│   ├── config.py                  # App config, Indian state codes, runtime paths
│   ├── installer_wizard.py        # Standalone Windows Setup.exe wizard
│   ├── license_key_generator.py   # Standalone License Key Generator GUI (24-key guard)
│   ├── main_app.py                # PyQt6 5-Step CA Workbench GUI
│   ├── ui_dialogs.py / ui_theme.py
│   ├── database/                  # schema.sql, connection.py, repositories.py
│   ├── logic/                     # Flexible extraction, GST validation, Mapper, Licensing, JSON/Excel/Tally Push
│   └── tests/test_pipeline.py     # 19-test automated verification suite
├── 03_Sample_Data/
│   ├── sample_invoices/           # 6 anonymized PDFs (B2B, B2CL, B2CS, Error case)
│   └── expected_outputs/          # Sample Tally XML, GSTR-1 JSON & Excel outputs
├── requirements.txt
└── README.md
```

---

## Quick Start

```bash
# 1. Install dependencies (also auto-checked at startup via bootstrap.py)
pip install -r requirements.txt

# 2. Run the 5-Step CA Workbench
python 02_Source_Code/main_app.py

# 3. Run Companion License Key Generator
python 02_Source_Code/license_key_generator.py

# 4. Run Automated Tests (offscreen supported)
cd 02_Source_Code
python -m unittest tests.test_pipeline -v

# 5. Build standalone Windows EXE
build_exe.bat
```
