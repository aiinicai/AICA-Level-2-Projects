# CA Office Notice Intake and Task Dashboard

**AICA Level 2 Capstone Project** · Built by **Jyoti Kumar Jain**, Chartered Accountant

A LAN web application for a CA office that **receives income-tax notices, reads them, files them in the
right client folder and turns each one into tracked tasks with deadlines**, so that no notice is missed and
every partner can see what is pending, with whom and by when.

> All data in this repository is **synthetic** (fictional names, PANs and DINs). No Gmail App Password,
> API key, database password or client data is included anywhere.

---

## 1. The problem

A tax practice receives hundreds of notices a year (u/s 142(1), 143(2), 148A, 148, 270A, 156 ...) through the
e-filing portal, e-mail, and paper. In most offices:

* notices sit in several mailboxes and download folders, and some are noticed only near the deadline;
* the PAN, AY, section, DIN and reply date are typed by hand into Excel trackers;
* files are saved under inconsistent names and folders;
* nobody has one view of which reply is with whom, what is overdue, and what the partner still has to review.

## 2. The solution

| Stage | What the app does |
|---|---|
| **Intake** | Watches an *Incoming Notices* folder (and, optionally, read-only Gmail IDs). Anyone can also upload a notice. |
| **Read** | Extracts the text (PyMuPDF / pdfplumber, Tesseract OCR for scans) and picks out **PAN, name, DIN, section, Act, AY, notice date, reply deadline, authority, amounts and numbered questions** with page references. |
| **Match** | Suggests the assessee (by PAN, name, alias, e-mail), the existing case, the proceeding type and the vault folder; warns about duplicates and revised notices. |
| **Verify** | A partner or named senior approves, corrects or rejects in the **Verification Inbox**. Nothing is filed without a human. |
| **File** | Copies the notice into the document vault: `Group / Assessee PAN / AY / Proceeding / Notices`, write-once, hashed. |
| **Act** | Creates the case (Case ID like `RA 101`) and the tasks from templates, with statutory and internal deadlines, a configurable 19-stage workflow (allocation → preparation → senior review → partner review → submitted → closed, plus adjournment, partial compliance, escalation and pending-department stages) and a questionnaire tracker per question. |
| **Track** | Office, partner and staff dashboards: overdue, due soon, unassigned, pending client info, pending review. |
| **Control** | Roles (Partner / Senior / Junior, admin flag), group-wise visibility, restricted cases, lockout and session timeout, and an **append-only, hash-chained audit log**. |

### Where AI is used

1. **Building the app** – the whole application was designed and written with **Claude Code**, from a
   structured master prompt (see [`prompts/`](prompts/)) and a phase-by-phase approval method.
2. **Reading notices** – rule-based extraction runs first (no AI, no data leaves the office). An optional
   **AI suggestion** layer (Google Gemini in the cloud, or a local Ollama model) can be switched on per notice
   type by the admin. Cloud calls are **masked** (PAN, names, e-mails replaced), the answer is validated
   against a JSON schema, and it is shown only as an advisory column next to the rule result.
3. **Confidentiality by design** – seized material and client working papers are never opened, read, OCR'd
   or sent to AI ("No-Read Zones" and a notice gate, see [`docs/SECURITY.md`](docs/SECURITY.md)).

## 3. Try it in 2 minutes (Windows)

1. Download this folder. Double-click **`exe_build\build_exe.bat`** (needs Python 3.12 once; it installs the
   packages and builds the program).
2. Double-click **`dist\CA_Notice_Intake\CA_Notice_Intake.exe`**. The browser opens.
3. Log in as **`demo_partner`** with password **`Demo-Only-Pass-2026`** (demo only).
4. Copy `Sample files\Sample_Notice_143(2)_ZZZPZ1111Z.pdf` from the `CA_Notice_Data` folder (created next
   to the .exe) into `CA_Notice_Data\Incoming Notices`. Within a minute it appears in the
   **Verification Inbox** with PAN, AY, section, DIN, dates and the three questions already read.

**Working guide with screenshots of every screen:** [docs/CA_Notice_Intake_Working_Guide.pdf](docs/CA_Notice_Intake_Working_Guide.pdf) (Word version alongside).

Full steps, the run-from-source option and the full office installation with PostgreSQL are in
**[INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md)**.

## 4. Sample data (all fictional)

| Item | Content |
|---|---|
| Users | `demo_partner` (partner, admin), `demo_senior` (senior, verifier) |
| Assessees | Ramesh Sample Kumar `ZZZPZ1111Z` (individual), Sample Traders `ZZZFZ2222Z` (firm) |
| Cases | `SC 101` – scrutiny u/s 142(1), AY 2024-25 · `RA 101` – show cause u/s 148A, AY 2022-23 |
| Tasks | Two per notice from templates ("Collect information", "Prepare and file reply") |
| `sample_data/Sample_Notice_143(2)_ZZZPZ1111Z.pdf` | Typed notice for the folder-intake demo |
| `sample_data/Sample_Assessee_Import.xlsx` | Bulk upload of 2 more assessees (Masters → Assessees → Upload) |
| `sample_data/Sample_Case_Import.xlsx` | Bulk upload of 2 more cases with drop-downs (Cases → Import cases) |

The sample is loaded by `python manage.py seed_sample` (done automatically by the .exe on first start).
`scripts/make_sample_files.py` re-creates the files in `sample_data/`.

## 5. Technology

Python 3.12 · Django 5.2 · PostgreSQL 16 (office) or SQLite (portable demo) · Bootstrap 5 · HTMX · Chart.js ·
PyMuPDF · pdfplumber · Tesseract OCR · openpyxl · Argon2 · cryptography (Fernet) · Waitress · PyInstaller.
Runs on one Windows 11 PC in the office; staff open it in the browser over the LAN. No cloud hosting.

## 6. Tests

161 automated tests (synthetic data only): roles and permissions, audit chain tamper detection, Excel
uploads, case import, task workflow, folder intake, text extraction, matching, Gmail gate (mocked), AI
masking and malformed answers, prompt-injection text inside a notice.

```bat
set CA_DEBUG=1& set CA_DB_ENGINE=sqlite
python -m pytest
```

## 7. Folder structure

```
├── README.md                 this page
├── INSTALLATION_GUIDE.md     .exe build, run from source, full office install
├── GITHUB_UPLOAD_GUIDE.md    how this folder is submitted to the ICAI repository
├── SUBMISSION_FORM_ANSWERS.md text for the Google Form and the video
├── CLAUDE.md                 standing rules given to Claude Code
├── prompts/                  master prompt and the prompt log used to build the app
├── docs/                     Working guide (Word + PDF), SRS, architecture, ERD, permissions, screens, security, pipeline, phase reports
├── exe_build/                build_exe.bat (setup file), launcher.py, PyInstaller spec
├── sample_data/              synthetic notice PDF and Excel upload files
├── apps/                     Django apps: accounts, audit, masters, cases, tasks, dashboard, vault, intake, core
├── ca_notice/                Django settings and URLs
├── templates/ static/        screens, CSS, JS (Bootstrap, HTMX, Chart.js bundled - no internet needed)
├── scripts/                  helper scripts (Computax master → assessee upload file, sample files)
└── tests/                    pytest suite
```

## 8. Status and roadmap

Built and in use: Phase 1 (core, masters, cases, tasks, dashboards), Phase 2 (vault, folder intake, OCR,
Verification Inbox), Phase 3 (Gmail read-only intake, AI suggestions, questionnaire tracker).
Planned: Phase 4 daily e-mail digests and escalation, Phase 5 registers (seized assets, appeals, penalties,
demands), Phase 6 reports, encrypted backup and HTTPS service install.

## 9. Disclaimer

A practice-management aid. Every extracted date and suggestion must be checked by a qualified person; the
app never files anything on the income-tax portal. Sample data is fictional; any resemblance to a real PAN
or person is accidental.
