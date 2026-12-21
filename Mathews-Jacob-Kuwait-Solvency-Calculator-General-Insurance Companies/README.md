# Kuwait Solvency Margin Calculator

Desktop application (Python, PyQt6) for calculating the solvency margin of a foreign branch of a
general insurer in Kuwait under Articles 141 to 144 of the Executive Regulations.
Single file, runs offline.

## Run

```
pip install -r requirements.txt
python solvency_calculator.py
```

Python 3.12 or 3.13 is recommended. Tests are inside the same file: `pytest solvency_calculator.py`.

## Features

- Premium and claims methods, net assets and liabilities, IFRS 17 breakup with reconciliation
- One-click import of the Excel input template
- Template coefficients (default), Article 141 set and a PIN-protected custom set, with audit trail
- Article 144 classification, Excel / Word / PDF reports
- Opens blank each session; saved periods are kept in a local SQLite file

## Data and privacy

All data stays on the local computer in `solvency_data.db`. Do not commit that file or any
company workbook; `.gitignore` excludes them.

## Documentation

- [User manual](docs/USER_MANUAL.md)
- [Capstone presentation script](docs/CAPSTONE_PRESENTATION_SCRIPT.md)
