# Al-Kuwait IFRS Consolidation Suite

**Author:** CA Vinod Varghese (219842)
**Programme:** AICA Level 2 — Capstone Project

A complete IFRS group consolidation application, delivered as a single Python file
(`AlKuwait_Consolidation_Suite.py`). It takes subsidiary trial balances and intercompany
statements, translates foreign operations, reconciles and eliminates intercompany balances,
applies Kuwait-specific levies, and produces the consolidated financial statements and a
full reporting pack (Excel, Word/PDF and a Board PowerPoint).

## Key features

- **IAS 21 currency translation** using Central Bank of Kuwait (CBK) exchange rates, with
  scraping, rollback, period averages and a local cache
- **Intercompany reconciliation and eliminations**, including an IC cut-off mismatch scenario
- **Kuwait levies** applied in the consolidation
- **IAS 1 or IFRS 18** presentation of the primary statements, notes and control checks
- **Management-defined performance measures (MPMs)** and holding-company sign-offs
- **Trial balance / IC statement import** from `.xlsx`, `.xls` and `.csv`, with templates
- **Exports:** formula-driven 8-tab consolidation workbook, statutory financial statements
  and notes (`.docx` / `.pdf`), and a 10-slide Board Report (`.pptx`)
- **One-click reporting pack**, blocked until the group structure is locked
- **PySide6 desktop interface** with five workflow views ("Nordic Forest & Brass" theme)

## How to run

Requires Python 3.10+.

```bash
python AlKuwait_Consolidation_Suite.py                  # desktop app (Balanced Demo on first launch)
python AlKuwait_Consolidation_Suite.py --demo           # desktop app with the Balanced Demo
python AlKuwait_Consolidation_Suite.py --demo-mismatch  # desktop app with the IC Cut-Off Mismatch demo

# Headless reporting-pack export
python AlKuwait_Consolidation_Suite.py --export OUTPUT_DIR [--demo|--demo-mismatch] [--standard IAS1|IFRS18] [--confirm-as NAME]
```

Missing packages (PySide6, pandas, numpy, openpyxl, python-docx, reportlab, python-pptx,
requests, beautifulsoup4, lxml, pydantic, QtAwesome) are installed automatically on first
launch. Application state is kept in `~/.alkuwait_consolidation/app_state.db`.

## How the file is organised

The application is made of 15 modules stored inside the single file; a small import hook
lets Python import them by name as if they were separate `.py` files.

| Module | Purpose |
|---|---|
| `main` | Entry point (bootstrap → SQLite → GUI, or headless export) |
| `bootstrap` | Silent dependency installer |
| `models` | Dataclass schemas, group chart of accounts, pydantic validators |
| `state_store` | SQLite persistence (config, sign-offs, CBK cache, MPMs, IC adjustments) |
| `cbk_fx_service` | CBK rate scraper, rollback, averages, cache |
| `consolidation_engine` | IAS 21 translation, IC reconciliation, eliminations, Kuwait levies, IAS 1 / IFRS 18 statements, notes and control checks |
| `demo_data` | Balanced and IC-mismatch demo presets |
| `importers` | Trial balance / IC statement upload parsing and templates |
| `export_excel` | Formula-driven 8-tab consolidation workbook |
| `export_word_pdf` | Statutory financial statements and notes (`.docx` / `.pdf`) |
| `export_board_ppt` | 10-slide Board Report (`.pptx`) |
| `reporting_pack` | One-click reporting pack |
| `ui_theme` | Design system (QSS, palette, icons) |
| `ui_main` | PySide6 desktop interface |
| `build_standalone` | PyInstaller builder |
