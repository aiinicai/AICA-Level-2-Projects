# DMTT Pillar Two Suite

Python desktop application (PySide6) that computes the Kuwait Domestic Minimum Top-up Tax (DMTT) under
OECD Pillar Two (Decree-Law No. 157 of 2024) from IFRS trial balances in Excel, and produces advisory
analysis and reports in PDF, Word and Excel.

Built for the AICA Level 2 project. All sample data in `demo_data/` is fictional (Sahab Telecom Group).

## What it does
- Reads one trial balance workbook per Kuwaiti entity plus an optional group profile workbook
- GloBE income with an audit trail, covered taxes, ETR and blending, SBIE, safe harbours, top-up tax
- Readiness check, group screening, scenarios, Zakat/NLST sensitivity, compliance calendar
- Transfer Pricing Master File (OECD Annex I) and an OECD Pillar Two library
- Exports every analysis to PDF, Word and Excel

## Run it
```
python run_sss_suite.py             # start the app (installs missing libraries on first run)
python run_sss_suite.py --selftest  # automated end-to-end check
python -m pytest tests              # unit tests
```
Windows: double-click `RUN_APP.bat`. Full instructions are in `HOW_TO_RUN.txt`.

## Folder layout
`src/sss_dmtt/` code (rules, engine, loader, content, ui, exports) | `demo_data/` sample workbooks |
`templates/` blank trial balance template | `tests/` | `reports/` export output

## Disclaimer
Indicative analysis only. Not a tax return, tax advice or a legal opinion. Kuwait-specific positions must be
verified against the Decree-Law and Executive Regulations.
