# DocVault AI – Intelligent Document Audit, Organisation & Continuous Monitoring System

**Audit → Correct → Continuously Control → Learn**, entirely on your own computer.

| | |
|---|---|
| Developer | CA Saurabh Subhash Desai |
| Programme | ICAI AICA Level 2 – Individual Capstone Project |
| Version | 1.0.0 (18 Dec 2026) |
| Platform | Windows 10/11 desktop (PySide6) |
| Status | Educational capstone; not a certified or production system |

![Dashboard](docs/screenshots/14_dashboard.png)

## Overview

DocVault AI helps a Chartered Accountancy practice take control of client document folders, the usual mix of
returns, notices, certificates, invoices, bank statements and scans with inconsistent names and duplicate copies,
without uploading anything to a cloud service.

* **Audit (read-only).** Inventories a folder with SHA-256 hashes, text extraction, OCR, metadata extraction and
  classification. It reports duplicates, unreadable, empty, protected and unsupported files, naming problems, date
  conflicts and missing expected documents.
* **Organise.** Previews a Client / Financial Year / Document Type structure with consistent file names, then copies
  files only after approval. Every copy is hash-verified, nothing is ever overwritten, and undo is available.
* **Continuously control.** Watches registered folders while the app runs, records new, modified, renamed, moved and
  deleted files with their hashes, raises alerts, and reconciles changes made while the app was closed.
* **Learn.** A local classifier improves from your corrections, with manual retraining, side-by-side evaluation,
  approval before activation, and rollback.

## Features

* Recursive scanning with hidden, temporary and excluded-file filters. Symbolic links, junctions and shortcuts are
  never followed. System and application folders are blocked.
* Text extraction from PDF, DOCX, XLSX, CSV and TXT. Optional local OCR (Tesseract) for PNG, JPG, TIFF and scanned
  PDFs.
* Indian-practice metadata: PAN, GSTIN (with check-character validation), TAN, FY, AY, return period, invoice and
  reference numbers, notice section, and client matching against a local client master. These are format checks
  only, not portal verification.
* 18 document categories (tax invoice, GST return, ITR acknowledgement, TDS certificate, bank statement, financial
  statements, audit report, notices and more).
* Organisation hierarchies A, B and C plus custom D, a naming template, `UNKNOWN_CLIENT` / `REVIEW_REQUIRED`
  placeholders (never invented values), Copy Mode by default, duplicate policies, conflict handling, interruption
  recovery and undo.
* Continuous monitoring: watchdog events with debounce, stability checks, exclusions, alerts, a system-tray mode,
  periodic and start-up reconciliation, folder-availability checks, and optional copy-only auto-organisation.
* Document register with full-text search (SQLite FTS5), version history and processing history. An Exception
  Centre with review queue, resolution notes and acknowledgement.
* 13 report types in PDF, Excel and CSV, plus print preview, with formula-injection protection and stated
  limitations.
* AES-256-GCM encrypted backups (scrypt key derivation) with verification, safe restore, a pre-restore backup, an
  exit reminder, and optional scheduled backups using a DPAPI-protected password.
* A hash-chained, append-only activity log with chain verification (tamper-evident, not tamper-proof). Identifier
  masking.
* Dark and light themes, ten screens, background workers with progress and cancellation.
* Demonstration Mode with 35 fictional, watermarked sample documents in a sandbox.

## Architecture

```
PySide6 GUI (10 screens, tray) ── background workers (QThreadPool, cancel/progress)
        │
AppContext ── audit · organiser · monitor (watchdog + reconciliation) · pipeline · classifier · reports · backup · demo
        │
scanner/pathsafe · hashing · extract/ocr · metadata rules · activity log · settings
        │
SQLite (WAL, FTS5, 22 tables)   models/*.json (validated weights)   local folders
```

The diagrams are in [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) (Mermaid).

## Software requirements

* Windows 10 or 11, 64-bit.
* Python 3.11 or newer. Tested only with **Python 3.15.2**, the version available on the development machine.
* Packages pinned in `requirements.txt`: PySide6-Essentials, watchdog, scikit-learn, NumPy, SciPy, pypdf,
  python-docx, openpyxl, Pillow, ReportLab, cryptography, pytesseract.
* Optional: Tesseract OCR 5.x for scanned documents.
* No internet connection, API key, account or commercial licence is needed to run it.

## Installation

```bat
setup.bat
```

This creates `.venv` and installs the pinned dependencies. To do it manually:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Running the application

```bat
run.bat
```

or `set PYTHONPATH=src` followed by `.venv\Scripts\python -m docvault`. Data is stored in
`%LOCALAPPDATA%\DocVaultAI`; set the `DOCVAULT_HOME` environment variable to use another folder.

## Demonstration Mode

1. **Dashboard → Demonstration Mode… → Generate / Reset Sample Data.** This creates 35 synthetic documents for four
   fictional clients, marked SAMPLE – EDUCATIONAL PURPOSE ONLY, inside the sandbox, plus an example client master
   and checklist.
2. **Go to Audit**, then run the audit on the sample folder.
3. **Organise:** generate a preview, then click Approve & Execute.
4. **Continuous Monitor:** register the sample folder, start monitoring, then use **Simulate File Changes**.
5. Correct a classification, train a candidate model in the **Learning Centre**, export reports, and create a backup.

The sample set is also included in `samples/DemoRepository`, with real outputs in `samples/example_outputs`. See
[docs/SAMPLE_INPUT_OUTPUT.md](docs/SAMPLE_INPUT_OUTPUT.md).

## Testing

```bat
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m pytest -q --junitxml=docs\test_results.xml
```

Result on the development machine (18 Dec 2026): **67 passed, 0 failed, 0 skipped**. The GUI smoke tests use the Qt
offscreen platform. See [docs/TESTING_REPORT.pdf](docs/TESTING_REPORT.pdf).

Helper scripts:

* `scripts/generate_samples.py` regenerates the samples and example outputs.
* `scripts/capture_screenshots.py` drives the real GUI and captures the screenshots.
* `scripts/build_docs.py` builds the PDFs.
* `scripts/collect_licences.py` rebuilds the licence inventory.
* `scripts/make_assets.py` creates the icons.

## Windows EXE build

```bat
build.bat
```

This runs the tests, then `pyinstaller DocVaultAI.spec`, which produces the one-folder build
`dist\DocVaultAI\DocVaultAI.exe`. Unused Qt modules are excluded.

* The build succeeded on the development machine (about 221 MB uncompressed). The EXE was launched, and its built-in self-test (`DocVaultAI.exe --self-test report.json`) passed all checks. Start-up was
  verified: main window, database creation and baseline model training.
* The executable is not code-signed.
* Because of its size, the EXE is distributed as a separate ZIP, not inside the source submission ZIP.

## Optional OCR setup

1. Install Tesseract OCR for Windows (UB Mannheim build) to its default folder, such as
   `C:\Program Files\Tesseract-OCR` or `%LOCALAPPDATA%\Programs\Tesseract-OCR`.
2. Restart DocVault AI. The header should show **OCR available**. If it does not, set the path under
   **Settings → Offline OCR**.

Without Tesseract, images and scanned PDFs are inventoried and reported as *OCR unavailable*.

## Screenshots

All screenshots were captured from the real application running on Windows with synthetic data
(`docs/screenshots/`):

| | |
|---|---|
| ![Audit](docs/screenshots/02_audit_findings.png) Audit findings | ![Organise](docs/screenshots/03_organise_preview.png) Organisation preview |
| ![Monitor](docs/screenshots/05_monitor_activity.png) Continuous monitoring | ![Register](docs/screenshots/08_register_details.png) Document register |
| ![Learning](docs/screenshots/10_learning_centre.png) Learning Centre | ![Backup](docs/screenshots/12_backup.png) Backup and Restore |

## Known limitations

* Monitoring runs only while the application is running; offline changes are found by reconciliation, without exact
  times.
* The SQLite database is **not encrypted at rest**. Backups are encrypted.
* The activity log is tamper-evident, not tamper-proof. There are no digital signatures.
* The baseline classifier is trained on synthetic data, its scores are uncalibrated, and real-world accuracy has not
  been measured.
* Identifier validation is format-only. OCR is English only. Password-protected files are not opened.
* Tested on Windows 10 with Python 3.15.2 only, and the EXE is unsigned.

Full list: [docs/LIMITATIONS_AND_FUTURE_SCOPE.md](docs/LIMITATIONS_AND_FUTURE_SCOPE.md).

## Project submission terms

Prepared by CA Saurabh Subhash Desai for the ICAI AICA Level 2 capstone. No separate project-specific licence is included in this public submission package. The applicable ICAI submission and repository terms govern the submission. Third-party components retain their own licences.

### Third-party dependencies

Third-party components keep their own licences; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
[licences/THIRD_PARTY_LICENSES.md](licences/THIRD_PARTY_LICENSES.md), with licence texts in `licences/texts/`.

* Qt and PySide6 are used unmodified under the LGPL-3.0. In the executable they remain separate, replaceable files
  under `_internal\PySide6` and `_internal\shiboken6`.
* Most other packages are BSD, MIT or Apache-2.0.
## Documentation

| Document | Purpose |
|---|---|
| [docs/PROJECT_SUMMARY.pdf](docs/PROJECT_SUMMARY.pdf) | Capstone project summary (source: `docs/source/PROJECT_SUMMARY.md`) |
| [docs/USER_MANUAL.pdf](docs/USER_MANUAL.pdf) | Step-by-step user manual |
| [docs/TESTING_REPORT.pdf](docs/TESTING_REPORT.pdf) | Test evidence |
| [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) | Architecture diagrams |
| [docs/SECURITY_AND_AI_GOVERNANCE.md](docs/SECURITY_AND_AI_GOVERNANCE.md) | Security, privacy and AI governance |
| [docs/PROMPTS_USED.md](docs/PROMPTS_USED.md) | Development prompt record |
| [docs/AICA_LEVEL_2_LEARNING_MAPPING.md](docs/AICA_LEVEL_2_LEARNING_MAPPING.md) | Learning-outcome mapping |
| [docs/DEMONSTRATION_VIDEO_SCRIPT.md](docs/DEMONSTRATION_VIDEO_SCRIPT.md) | 5–7 minute video script |
| [docs/ICAI_SUBMISSION_FORM.txt](docs/ICAI_SUBMISSION_FORM.txt) | Form template (personal details withheld; complete privately) |
| [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) | Final checklist |

Development note: the code was written with the help of Claude Code, an AI coding assistant. The application itself
uses no external AI service at runtime.
