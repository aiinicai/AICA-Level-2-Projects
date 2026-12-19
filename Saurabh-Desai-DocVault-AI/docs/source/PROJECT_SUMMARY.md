---
title: DocVault AI – Intelligent Document Audit, Organisation & Continuous Monitoring System
subtitle: Project Summary – ICAI AICA Level 2 Individual Capstone Project
author: CA Saurabh Subhash Desai
date: 18 December 2026 · Version 1.0.0
---

# Abstract

DocVault AI is an offline Windows desktop application that applies automation, local machine learning and
information-systems audit controls to the everyday problem of disorganised client document repositories in a
Chartered Accountancy practice. Its working philosophy is **Audit → Correct → Continuously Control → Learn**.

* **Audit Module.** Inventories a repository strictly read-only: SHA-256 hashes, text extraction, OCR, metadata,
  classification and findings.
* **Organisation Module.** Proposes a structured folder hierarchy and file names, then executes only an approved plan
  with hash-verified copies and undo.
* **Continuous Monitoring Module.** Watches registered folders while the application runs and reconciles changes
  made while it was closed.

A local classifier learns from user corrections, but only under human approval. Every result reported in this
summary comes from actual execution on the development computer on 18 December 2026.

# Introduction

Practices keep thousands of files per client: returns, notices, certificates, financial statements, invoices, bank
statements and correspondence. They arrive through e-mail downloads, scans and portals, and end up with
inconsistent names and duplicate copies, with no reliable record of what changed. Cloud AI tools could help to
classify such documents, but client confidentiality makes uploading them unacceptable. DocVault AI shows that useful
AI-assisted organisation can be done entirely on the practitioner's own computer.

# Problem statement

Practitioners need to answer, quickly and with evidence:

* What documents exist, for which client and financial year?
* What is duplicated, unreadable, password-protected or missing?
* How can the repository be reorganised without risking loss of the originals?
* What has changed since the last review, and when?

They need answers to all four without sending confidential documents outside the office.

# Project objectives

1. Perform a read-only, reproducible audit of a document folder with integrity hashes and categorised findings.
2. Organise documents into a consistent structure only after preview and approval, with verification and undo.
3. Provide ongoing visibility of file changes in registered folders, with honest disclosure of what monitoring can
   and cannot see.
4. Classify documents locally and improve through human-approved learning.
5. Keep an auditable record of actions, encrypted backups and professional reports.
6. Run without internet access, external APIs or commercial credentials.

# Existing challenges

| Challenge | Typical consequence |
|---|---|
| Inconsistent file names ("final (1).pdf", "statement.csv") | Time lost searching; wrong versions used |
| Copies scattered in Downloads and e-mail folders | Duplicates, confusion over the current version |
| Scanned images and PDFs without text | Not searchable; manual review needed |
| No change history on shared folders | Changes noticed late or never |
| Manual reorganisation | Risk of overwriting or losing originals |
| Cloud AI tools | Confidentiality and data-protection concerns |

# Proposed solution

A single desktop application with three core modules, a local AI layer and governance controls.

* **Data.** Stored in a local SQLite database under the user's profile.
* **Background work.** Long operations run in worker threads with progress bars and cancellation.
* **Interface.** A dark, professional interface with ten screens: Dashboard, Audit, Organise, Continuous Monitor,
  Document Register, Exception Centre, Learning Centre, Reports, Backup and Restore, and Settings.
* **Demonstration Mode.** Generates a sandboxed, watermarked synthetic dataset so that reviewers can try every
  feature safely.

# Scope

**In scope:** local or network folders accessible to the Windows user, and these formats:

* PDF (text and scanned)
* DOCX, XLSX, CSV and TXT
* PNG, JPG and TIFF images (via OCR)

Unsupported formats are inventoried and hashed. The project also covers 18 document categories relevant to Indian CA
practice, single-user operation, and PDF, Excel and CSV reporting.

**Out of scope:**

* Multi-user access control and server deployment
* Database encryption at rest
* Government portal verification
* Digital-signature validation
* Generative AI

# Three core modules

## Module A – Document Audit (read-only)

* **Scanning.** Recursive scanning with hidden, temporary and excluded-file filters. Links and junctions are never
  followed.
* **Integrity and content.** SHA-256 hashing, text extraction, optional OCR, and metadata extraction (client, PAN,
  GSTIN with check character, TAN, FY, AY, invoice and reference numbers, return period, notice section).
* **Findings.** Duplicates, empty files and folders, corrupt, password-protected and unsupported files, naming
  inconsistencies, missing metadata, ambiguous or conflicting dates, low-confidence classification, missing expected
  documents (client checklist), and files modified or missing since the previous audit.
* **Read-only guarantee.** Verified by test T-AUD-01, which snapshots the source tree before and after an audit.

## Module B – Intelligent Organisation

* **Hierarchies.** Options A (Client / FY / Type), B (FY / Client / Type), C (Type / Client / FY), or D (custom).
* **Naming.** A template with placeholders, for example `{client}_{category}_{fy}_{date}_{ref}`, sanitised for
  Windows.
* **Missing values.** Explicit placeholders (`UNKNOWN_CLIENT`, `REVIEW_REQUIRED`), never invented metadata.
* **Preview and approval.** An editable preview, explicit approval, and Copy Mode by default. Move Mode requires an
  extra confirmation.
* **Safe execution.** Each file goes to a temporary file, is hash-verified, and is atomically renamed. Nothing is
  overwritten.
* **Duplicates and recovery.** Duplicate policies (leave / exclude / copy to review folder / manual decision; never delete), interruption
  recovery, and undo.

## Module C – Continuous Monitoring

* **Live detection.** A watchdog observer per registered folder. Events are coalesced, debounced and
  stability-checked.
* **What is recorded.** New, modified (previous hash kept as a version), renamed, moved, deleted, reappeared and
  duplicate-added files.
* **Alerts.** Raised with acknowledgement notes.
* **Reconciliation.** At start-up, periodically and on demand, to catch offline changes. Folder availability is
  checked continuously.
* **Tray and exclusions.** The application keeps monitoring while minimised to the system tray. Temporary files and
  organiser destinations are excluded so the monitor never loops on its own output.
* **Optional auto-organisation.** Copy-only, for confident classifications only.
* **Disclosure.** Monitoring runs only while the application runs, and a detected change is an observation, not
  proof of unauthorised activity.

# AI methodology

* **Rule layer.** Weighted keyword rules per category. A "strong" rule requires a score of at least 4 and a margin
  of 2 over the next category.
* **Statistical model.**
  * Features: TF-IDF with word 1–2 grams, sublinear term frequency, at most 6,000 features.
  * Classifier: multinomial logistic regression trained with scikit-learn.
  * Storage: exported to validated JSON; no pickle.
  * Inference: plain NumPy.
* **Combination.** Agreement gives `rule+ml`. A strong rule alone gives `rule`, and the model alone gives `ml`. A
  model score below 0.60 (configurable), no text, or no category sends the document to review.
* **Training data.** A reproducible synthetic corpus of 18 categories × 40 samples (seed 20241218), plus user
  corrections.
* **Evaluation.** A stratified 20 % held-out split, with accuracy, macro F1 and per-class precision, recall and F1.
  A candidate is compared with the active model on the *same* split.
* **Governance.** No automatic retraining. Activation needs approval, and rollback is available. Metrics are stored
  with each version, and metrics are "not evaluated" when data is insufficient.

# Technology stack

| Layer | Technology (tested version) |
|---|---|
| Language | Python 3.15.2 (target 3.11+) |
| GUI | PySide6 6.12.1 (Qt 6) |
| Database | SQLite 3.53 with FTS5, WAL mode |
| File events | watchdog 7.1.1 |
| Machine learning | scikit-learn 1.10.0, NumPy 2.5.5 |
| Extraction | pypdf 7.4.1, python-docx 1.2.0, openpyxl 3.1.5, Pillow 13.0.0 |
| OCR | Tesseract 5.5.3 (optional, local) via pytesseract 0.3.13 |
| Reports | ReportLab 5.1.3, openpyxl |
| Cryptography | cryptography 51.0.1 (AES-256-GCM, scrypt), Windows DPAPI |
| Testing / packaging | pytest 9.2.0, PyInstaller 6.22.3 |

# Architecture

The application is layered:

* **Presentation:** PySide6 pages and widgets.
* **Background workers:** a QThreadPool with cancellation.
* **Application context:** database, settings, OCR and classifier.
* **Services:** audit, organiser, monitor, pipeline, classifier, reports, backup, demo.
* **Infrastructure:** scanner and path safety, hashing, extraction and OCR, metadata rules, activity log, database.

Mermaid diagrams for the component, data-flow, lifecycle, monitoring, classification, backup and security-boundary
views are in `docs/SYSTEM_ARCHITECTURE.md`.

# Workflow

1. **Configure.** Add clients (names, aliases, identifiers) and expected-document checklists in Settings.
2. **Audit.** Choose a folder and run the read-only audit, then review findings in the Audit screen and the
   Exception Centre.
3. **Correct.** Approve or correct classifications in the Document Register or review queue.
4. **Organise.** Generate a preview, edit or exclude rows, approve, execute, verify, and undo if needed.
5. **Continuously control.** Register folders, start monitoring, and acknowledge alerts. Reconciliation catches
   offline changes.
6. **Learn.** Train a candidate model, compare it with the active model, and activate or reject it.
7. **Report and protect.** Export PDF, Excel and CSV reports, and create and verify encrypted backups.

# Security and internal controls

| Control objective | Implemented control |
|---|---|
| Integrity of source documents | Read-only audit; Copy Mode default; temp file + hash verification + atomic rename; no overwrite; source re-hashed before copying |
| Completeness and accuracy | Recursive scan with recorded errors; reconciliation; duplicate detection by content; checklist verification |
| Authorisation | Preview and approval for organisation; confirmation for Move Mode, restore and model activation |
| Audit trail | Append-only, hash-chained activity log with chain verification (tamper-evident) |
| Confidentiality | Offline; no network client; identifier masking; text not stored by default; encrypted backups |
| Availability | AES-256-GCM backups with verification, pre-restore backup, backup reminder on exit, optional automatic backups |
| Safe outputs | Formula-injection protection in Excel and CSV; limitations stated in every report |
| Least privilege | Runs as the user; system and app-data folders blocked; links not followed |

# Testing evidence

* **Automated tests.** 67 tests in 8 modules, covering scanning, hashing, audit, extraction, metadata,
  classification, organisation, monitoring, backup, reports, database, security and GUI, including the negative
  tests the brief requires. Result: **67 passed, 0 failed, 0 skipped** (`docs/test_results.xml`).
* **Smoke tests.** A core smoke run, a native-GUI end-to-end run that captured 15 screenshots, and a launch check of
  the packaged EXE.
* **Details.** See `docs/TESTING_REPORT.pdf`.

# Results based on actual execution

Demonstration dataset: 35 synthetic files.

* **Audit.** Completed in under one second (0.8 s in the core smoke run). Found 3 duplicates and 28 findings; 32
  files were classified, 3 were unclassified and 1 was sent to review.
* **OCR.** Correctly read the scanned invoice image and classified it as a Tax invoice for the right client and FY.
* **Organisation.** 32 files copied and hash-verified; originals unchanged. Undo removed all 32 copies with no
  conflict.
* **Monitoring.** Detected a modification, a new file and a rename within seconds. Reconciliation reported the same
  three changes with 33 unchanged files.
* **Reports.** All 13 report types exported in PDF, Excel and CSV (39 files).
* **Backup.** Encrypted backup created and verified; a wrong password was rejected.
* **Learning.** A correction created a training sample, and candidate model v2 was evaluated against v1 on the same
  145-sample split. Both scored 1.000 on synthetic data, which demonstrates the workflow, not real-world accuracy.

# AICA Level 2 learning outcomes demonstrated

Prompt engineering and AI-assisted development (Claude Code), Python automation, OCR, machine learning with
evaluation and governance, data extraction, database design, cybersecurity controls, human-in-the-loop design and
GUI development. Version control is related only, because Git was not available on the build machine. The full
mapping is in `docs/AICA_LEVEL_2_LEARNING_MAPPING.md`.

# Limitations

* Monitoring only while the application runs.
* Database not encrypted at rest; tamper-evident (not tamper-proof) log.
* Synthetic training data; real-world accuracy not measured; uncalibrated scores.
* Format-only identifier validation; English OCR only; no password prompt for protected files.
* Tested only on Windows 10 with Python 3.15.2; unsigned executable.

Details are in `docs/LIMITATIONS_AND_FUTURE_SCOPE.md`.

# Future scope

* Local semantic search and optional local language models.
* Multi-user permissions and LAN deployment.
* Advanced multilingual OCR.
* Digital-signature validation and retention policies.
* Service-based monitoring agents.
* Signed log checkpoints and database encryption.

# Conclusion

DocVault AI demonstrates that a practitioner can apply AI and automation to document management without
compromising confidentiality. The application audits a repository without touching it and corrects it only with
approval and verification. It continues to control the repository with transparent monitoring and learns only
under human supervision. The three core modules are complete and tested on the development machine. The remaining
steps (video recording, licence choice, GitHub upload and ICAI submission) are the participant's decisions.
