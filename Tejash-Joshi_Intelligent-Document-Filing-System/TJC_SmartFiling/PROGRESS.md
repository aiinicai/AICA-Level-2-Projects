# Development progress

Status date: 2026-12-05 · Version 0.2.0

| Stage | Status | Notes |
|---|---|---|
| 1 Foundation | Done | Project structure, SQLite + migrations, settings, logging with redaction, bootstrap launcher, diagnostics |
| 2 Client management | Done | Discovery, reconciliation, Client Master, automatic index building with identity-document verification, Excel import/export |
| 3 Folder configuration | Done | Structure learned automatically from a sample client folder, templates, formats, client overrides, naming master |
| 4 Document intelligence | Done (OCR untested) | Readers for all formats; OCR code path written but Tesseract is not installed on the dev PC |
| 5 Client & invoice recognition | Done | Party roles, purchase/sales rules, scored evidence, optional verified-only automatic filing |
| 6 Processing engine | Done | Safe moves, duplicates, fully automatic type recognition, processing lock |
| 7 Reports & recovery | Done | 5-sheet report, history, audit log, journal, crash recovery, undo, backups |
| 8 Final automation | Partly | Folder monitoring done. **Optional local AI (Ollama) not implemented** — the core works without it by design |
| 9 Testing & deployment | Partly | 81 automated tests pass. PyInstaller build of 0.1.0 smoke-tested (not rebuilt for 0.2.0) (`dist\TJC_SmartFiling`, 274 MB, no OCR bundled). Setup.exe **not built** (Inno Setup not installed). Offline package script not run |

## Verified on the development PC
* `pytest`: 81 passed, 1 skipped (copy-stage crash test not applicable to same-volume moves).
* Frozen build `dist\TJC_SmartFiling\TJC_SmartFiling.exe --smoke-test`: starts without Python, creates DB, exits 0.
* `bootstrap.py --console`: environment check, pinned install, DB init, health check.
* `main.py --smoke-test`: real window opens, startup backup written, clean exit.
* Offscreen screenshots of all 12 screens reviewed.

## Known limitations / pending work
1. **OCR not exercised** — install Tesseract (installer/README.md) and test with real scans; preprocessing parameters
   (denoise strength, deskew) will likely need tuning on real office scans.
2. **Recognition accuracy has not been measured on real documents.** Classification rules were written for typical
   Indian layouts and tested on synthetic samples only. Run Preview on a copy of real documents and review before the
   first automatic run. No accuracy percentage is claimed.
3. Letterhead-based supplier detection (invoice with a "Bill to" label but no "Supplier" label) is weaker evidence;
   it is recorded as a warning. Unusual layouts without party labels go to the Exception Centre.
4. Dual-filing policy for invoices between two clients: only "review" is implemented.
5. Multi-document PDFs are detected only for invoice-type documents with different invoice numbers per page; never split.
6. Legacy `.doc` files are flagged (E011), not read.
7. XLS/XLSX password protection is detected but not unlocked (PDF passwords are supported).
8. Local AI assistance (Ollama) — not implemented.
9. Multi-PC use: the processing lock uses a byte-range lock on the shared download folder; each PC has its own
   database. A shared central database for several PCs is not implemented.
10. PyMuPDF licence (AGPL) must be reviewed before distributing outside the firm.
