# ComplianceRadar – Indian Business Applicability Checker

A production-quality PyQt6 desktop application built for Practising Indian Chartered Accountants to assess statutory applicability, registration gaps, document checklists, and recurring compliance calendars for Indian businesses, with branded A4 PDF report export.

---

## 1. Folder Structure

```text
ComplianceRadar/
├── main.py                     # Entry point with first-run dependency bootstrap
├── requirements.txt            # Pinned dependencies
├── setup.bat / setup.sh        # Virtual environment + pip install scripts
├── app/
│   ├── config.py               # Constants, states, constitutions, paths
│   ├── models/                 # Pydantic input & rule schemas
│   ├── engine/                 # Safe simpleeval rule engine, loader, checklists, calendar
│   ├── db/                     # SQLite3 repository (clients, assessments, firm settings)
│   ├── pdf/                    # ReportLab A4 PDF + Matplotlib chart + Excel/JSON export
│   └── ui/                     # PyQt6 5-tab input, dashboard results, rules manager
├── rules/
│   ├── 2025-26/                # FY-versioned JSON rule modules (8 acts)
│   └── documents.json          # Registration document checklists by constitution
└── tests/                      # Pytest unit & offscreen GUI tests
```

---

## 2. Quick Install & Run

### Windows
```bat
setup.bat
.venv\Scripts\python.exe main.py
```

### Linux / macOS
```bash
chmod +x setup.sh && ./setup.sh
.venv/bin/python main.py
```

### One-Line Install & Run
```bash
pip install -r requirements.txt && python main.py
```

---

## 3. Updating Statutory Rules
1. Open the **Rules Manager** tab inside the app.
2. Select the **Financial Year** (`2024-25`, `2025-26`, `2026-27`) and module.
3. Rules older than 6 months trigger an amber staleness banner.
4. Edit thresholds, enable/disable rules, add custom rules, or click **Mark Reviewed Today**.
5. User edits are saved to `data/rules/<FY>/<module>.json` without overwriting bundled defaults.

---

## 4. Running Tests
```bash
pytest -v
```

---

## 5. Building a Single Executable (.exe) with PyInstaller
```bash
pyinstaller --noconfirm --onefile --windowed --name ComplianceRadar --add-data "rules;rules" --add-data "resources;resources" main.py
```
*(On Linux/macOS, replace `;` with `:` in `--add-data`.)*
