# CA File Manager

**AICA Level 2 capstone project** · Batch AICA-L2-B82 - COE JAIPUR

**Intelligent file management & document classification for Indian Chartered Accountant firms.**
A Windows desktop application (Python 3.12, PySide6, SQLite) that scans large drives, recognises client
documents by PAN / GSTIN / CIN and content, removes duplicate clutter safely, files documents into a
clean Client → FY → Category structure, watches your Downloads folder, and tells you which required
documents are still missing for every client and financial year.

> **Safety first.** Nothing is ever deleted or overwritten automatically. Every move is journalled and
> reversible, duplicates go to a 30-day quarantine, and permanent deletion needs explicit approval.

---

## Quick start (try it safely with made-up files)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tools\make_demo_kit.py
```

This creates `Downloads\CA Demo` with 52 fictional client files. Double-click **START DEMO APP** inside it: the app opens
with its own empty database, so your own files are not touched. Then import `4 Client list to import\demo clients.xlsx` in
Client Master and click *Scan source folders* on the Dashboard. All names, PANs and GSTINs in this project are invented.

## 1. Project overview

| | |
|---|---|
| Entry point | `main.py` (GUI) · `CAFileManager.exe` (packaged) |
| Package | `cafm/` – modular services + `cafm/gui/` PySide6 interface |
| Database | SQLite (WAL mode) – schema in `cafm/schema.sql` |
| Config | `config.json` (all business rules), template: `config.example.json` |
| Tests | `tests/` (17 tests) and `python main.py --selftest` |
| Presentation | `CA_File_Manager_Presentation.pptx` (4 slides) |

## 2. Problem being solved

* Client documents are scattered across drives, Downloads and email attachments.
* Staff open each file to find the PAN, FY and form type, then rename and drag it into place.
* The same ITR-V, Form 26AS or Tally backup is saved repeatedly (`Final`, `Final2`, `Final_new`…).
* Finding "Client X, GSTR-3B, FY 2024-25" means browsing by memory.
* Nobody has a reliable list of **which required documents are missing** per client and year.
* Manual drag-and-drop can overwrite, mis-file or lose documents, with no record of what moved.

## 3. Features and capabilities

**Classification** – PAN/GSTIN/CIN/FY/AY extraction, 25 built-in document types (ITR-V, ITR acknowledgement,
computation, 26AS, AIS/TIS, Form 16, Form 3CA/3CB/3CD, tax audit report, GSTR-1/2B/3B/9/9C, GST registration,
bank statements, balance sheet, P&L, financial statements, audit reports, TDS returns, challans, PAN card),
OCR for scans and images with confidence scores, configurable weighted regex dictionary, learning from your corrections.

**Client master** – client ID, name, PAN, multiple GSTINs, CIN, category, default folder, applicable FYs, aliases,
requirement flags; manual entry and bulk Excel import/export.

**Duplicates** – (A) size → partial hash → full SHA-256 only when needed; (B) same text, different bytes (re-saved PDFs);
(C) Excel/Word version families (`Final`, `Final2`, `Final_new`, `Final_latest`) with the latest recommended;
(D) image pHash (resized / compressed / re-saved); (E) Tally backups grouped by company + FY with the latest valid one kept.

**Scale** – incremental scanning (re-hash only when size/mtime changes), parallel hashing, process-pool extraction,
background threads (the GUI never freezes), SQLite indexes and transactions, exclusions, progress bars,
cancellation and automatic resume of interrupted scans.

**Safety** – operation journal with crash recovery, full undo / batch rollback, quarantine with 30-day retention and
audit trail, never-overwrite rule, destination validation, cloud-sync awareness (OneDrive / Google Drive) with retry queue,
security hygiene flags (double extensions, executables in Downloads, macro files, suspicious extensions,
password-protected PDFs). Files and macros are never executed.

**Renaming** – optional, configurable pattern (e.g. `{client}_{doc}_{fy}`) applied when files are organised; the original name is kept in the undo log so rollback restores it.

**Automation** – watchdog-based Downloads watcher (waits until copying finishes → classify → duplicate check →
file or send to review), review queue with correction learning, weekly report (Excel + PDF, optional schedule).

**Compliance** – configurable requirement matrix (by client category, FY, GST applicability, client flags),
completion %, exportable pending lists, manual overrides with remarks. No document is assumed mandatory for everybody.

**GUI** – 12 modules, dark/light themes, sidebar navigation, dashboard cards, filters, confirmation dialogs.

## 4. Technology stack

Python 3.12 · PySide6 (Qt) · SQLite · PyMuPDF + pdfplumber · Tesseract OCR (pytesseract + Pillow preprocessing) ·
openpyxl · python-docx · `email` / `mailbox` · hashlib · ImageHash (pHash) · watchdog · concurrent.futures ·
JSON config (PyYAML available) · pandas + openpyxl + reportlab for reports · PyInstaller for the `.exe`.

## 5. System architecture

```
┌────────────────────────────── PySide6 GUI (cafm/gui) ──────────────────────────────┐
│ Dashboard · Clients · Explorer · Classification · Duplicates · Missing · Review      │
│ Downloads · Security · Reports · Settings · Activity & Undo                          │
└───────────────┬──────────────────────────────────────────────────────────────────────┘
                │ background Task threads (cancellable, progress signals)
┌───────────────┴───────────── services (cafm/*.py) ───────────────────────────────────┐
│ scanner  extract/ocr  classifier  clients  hashing  duplicates  tally  fileops        │
│ routing  watcher  compliance  reports  security  cloud  config  db                    │
└───────────────┬──────────────────────────────────────────────────────────────────────┘
                │ transactions (WAL)
          SQLite  cafm.db   ← files, clients, dup_groups, review_queue, ops_log, quarantine …
```

| Module | Responsibility |
|---|---|
| `scanner.py` | walk → partial hash → extract + classify; incremental, resumable, cancellable |
| `extract.py`, `ocr.py` | PDF/Word/Excel/email/image content + metadata; Tesseract with preprocessing |
| `classifier.py`, `patterns.py` | identifiers, FY/AY, doc type scoring, client matching, learned rules, destinations |
| `duplicates.py`, `hashing.py`, `tally.py` | the five duplicate layers |
| `fileops.py` | journalled moves, quarantine, restore, purge (approval-gated), undo, retry queue, crash recovery |
| `routing.py`, `watcher.py` | organise, review resolution, Downloads pipeline |
| `compliance.py`, `reports.py` | requirement matrix, weekly Excel/PDF report |
| `security.py`, `cloud.py` | hygiene flags, sync-folder / lock detection |

## 6. Installation instructions

### Option A – use the packaged executable (no Python needed)
The `.exe` is not stored in the repository because of its size. Run `build_exe.bat` once to create it.

1. Copy the folder `dist\CAFileManager\` (or the single `CAFileManager.exe`) to the PC.
2. Install Tesseract OCR if you need OCR (section 9).
3. Double-click `CAFileManager.exe`.

### Option B – run from source
Requires **Windows 10/11** and **Python 3.12+**.

## 7. Python environment setup

```powershell
cd "<this folder>"
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
```

## 8. Dependency installation

```powershell
pip install -r requirements.txt
```

## 9. Tesseract OCR installation (Windows)

OCR is optional but needed for scanned PDFs and photos of documents.

1. Download the Windows installer from the UB Mannheim build: <https://github.com/UB-Mannheim/tesseract/wiki>.
2. Install to the default folder `C:\Program Files\Tesseract-OCR` (tick the *English* language data).
3. The app auto-detects that folder and `PATH`. Otherwise set **Settings ▸ Scanning & OCR ▸ Tesseract path**
   or the environment variable `TESSERACT_CMD` (see `.env.example`).
4. Verify: `tesseract --version`. Without Tesseract the app still works; scanned files go to the review queue.

## 10. Configuration instructions

* On first start `config.json` is created in `%APPDATA%\CAFM\` (override with the `CAFM_HOME` environment variable).
* Edit through **Settings**, or edit the JSON directly. `config.example.json` shows every key.
* Important keys: `source_folders`, `destination_root`, `quarantine_path`, `quarantine_days`, `exclusions`,
  `ocr`, `classification.auto_move_threshold` (default 0.85), `duplicates.*`, `folders.*` (naming), `watcher`,
  `reports`, `doc_types` (the regex dictionary), `requirements` (compliance matrix), `satisfies`.
* **Folder structure** is `Client Documents / <Client> / FY 2025-26 / <Category> / file` by default. Change
  `folders.client_root`, `folders.fy_folder`, `folders.category_template` and `folders.categories`
  (e.g. `"{fy_folder}/{category}"` → `"{category}/{fy}"`). PAN-card documents go to `<Client>/PAN/`.
* Document types: edit the weighted regex dictionary in **Smart Classification ▸ Dictionary** or add
  `filename_patterns` such as `{"regex": "ledger", "field": "doc_type", "value": "BANK_STATEMENT"}`.

## 11. Database structure

SQLite file `cafm.db` (default `%APPDATA%\CAFM\cafm.db`), created by `cafm/schema.sql` (idempotent):

| Table | Purpose |
|---|---|
| `files` | one row per file: path, size, mtime, partial_hash, sha256, phash, simhash, text_hash, client, FY/AY, doc_type, confidence, PAN/GSTIN/CIN, OCR confidence, security flags, status, suggested_dest, scan stage |
| `file_text` | extracted text (for content/version similarity and re-running classification) |
| `clients`, `client_gstins`, `client_aliases` | client master |
| `dup_groups`, `dup_members` | duplicate / version / image / Tally groups with keep/duplicate roles and scores |
| `review_queue` | uncertain files awaiting a decision |
| `learned_rules` | corrections turned into reusable rules |
| `ops_log` | journal of every file operation (undo + crash recovery) |
| `quarantine` | quarantined files, expiry date, status |
| `audit` | audit trail (who/what/when) |
| `retry_queue` | files skipped because locked / syncing |
| `compliance_overrides` | waived documents with remarks |
| `scans`, `reports`, `meta` | scan history, generated reports, schema version |

Create/upgrade manually: `python tools/init_db.py` (or `python main.py --init-db`).
Integrity check: **Settings ▸ Backup & restore ▸ Check database integrity**.

## 12. How to run the application

```powershell
python main.py                  # GUI
python main.py --selftest       # headless end-to-end check
python main.py --weekly-report  # generate the weekly report and exit (use with Windows Task Scheduler)
python main.py --init-db        # create the database and exit
```

Build the executable: `build_exe.bat` (folder build, fast start) or `build_exe.bat onefile` (single file).

## 13. How to configure client masters

1. **Client Master ▸ Download template…** and fill the Excel sheet (see `templates/client_master_template.xlsx`):
   Client ID, Name, PAN, GSTIN(s), CIN, Category, Default folder, Applicable FYs, Aliases, Flags.
2. **Import Excel…** – rows are matched by PAN, then client ID; errors are reported per row (bad PAN/GSTIN).
3. Or **＋ Add client** for single entries. Tick *Tax audit applicable* / *GSTR-9C applicable* / *Maintains books*
   so the requirement matrix expects those documents.
4. **Create folder structure** builds `PAN/` and the FY/category folders for the selected client.

## 14. How to perform the first scan

1. Add clients first (matching uses them).
2. **Settings ▸ Folders** – add source folders and the destination root; review **Scan exclusions**.
3. **Dashboard ▸ Scan source folders**. Watch progress in the status bar; you can **Cancel** and later re-run –
   unchanged files are skipped and interrupted work resumes.
4. Open **Smart Classification** → *Ready to organise* → **Organise high-confidence files…** (preview, untick, confirm).
5. Work through **Review Queue**; run **Duplicate Finder**; check **Missing Documents**.

## 15. How classification works

For every file the engine gathers evidence and scores it:

1. **Identifiers** – PAN (4th letter validated), GSTIN (structure; checksum available), CIN.
2. **Document type** – weighted text and filename regexes; scores combine (`1-∏(1-w)`); close rivals reduce confidence.
3. **FY/AY** – explicit labels ("Assessment Year 2025-26" ⇒ FY 2024-25) beat bare year ranges.
4. **Client** – exact PAN (0.95) / GSTIN (0.95) / CIN (0.92); known client name in text (0.72) or filename (0.65);
   folder name / metadata are supporting evidence only. Several different clients matching ⇒ review.
   **Fuzzy name similarity is suggestion-only (confidence capped at 0.40) and never auto-assigns.**
5. **Learned rules** – a correction stores a filename skeleton (`ITR-V 2024-25 (1).pdf` → `itr v # # (#).pdf`) → client/type.
6. **Confidence** = 0.50·client + 0.35·document type + 0.15·FY (weights configurable), capped for low-confidence OCR,
   password-protected or ambiguous files. ≥ threshold (0.85) with client + FY + type known ⇒ *ready*; otherwise *review*.

Use **Smart Classification ▸ Test a file…** to see the evidence for any file.

## 16. How duplicate detection works

1. **Exact** – group by size, then partial hash (head/middle/tail), then full SHA-256 only for collisions.
   Recommended keeper prefers files already in the organised tree, outside Downloads/Temp, without "copy" names.
2. **Content** – normalised text hash plus a SimHash/Jaccard comparison (threshold in settings) finds re-saved PDFs.
3. **Versions** – Excel/Word files with the same normalised name (`Final`, `Final2`, `Final_new`…) in a folder are
   grouped if content similarity ≥ the version threshold; the newest by modified date is recommended.
4. **Images** – perceptual hash with an LSH bucket index; Hamming distance ≤ threshold.
5. **Tally** – `.tbk/.900/.001` (and Tally-named archives) grouped by company + FY + backup date; the latest *valid*
   backup is kept (empty / zero-header / corrupt zips are marked invalid).

Detection only **recommends**. You tick files and choose *Quarantine*.

## 17. How to restore quarantined files

**Activity & Undo Log ▸ Quarantine ▸ select ▸ Restore selected** – the file returns to its original folder
(a unique name is used if the name is taken). Files stay in `Quarantine\<date>\` for the retention period (30 days default).
After that they are only *listed as expired*; **Permanently delete…** requires a confirmation dialog **and** typing `DELETE`,
and is recorded in the audit trail. To roll back an organise run: **Operations ▸ Undo entire batch**.

## 18. How to configure automatic monitoring

**Downloads Automation** – add the folders (Downloads by default), choose whether high-confidence files are moved
automatically, click **Start watching**. Each new file: detect → wait until size/mtime are stable → extract → classify →
duplicate check → move or send to the Review Queue (with the reason). Weekly report: **Settings ▸ Watcher & reports**
(*generate automatically while the app is open*), or schedule `CAFileManager.exe --weekly-report` in Windows Task Scheduler.

## 19. Troubleshooting

| Symptom | Fix |
|---|---|
| Scanned PDFs all land in review | Install Tesseract (section 9) or set its path |
| Few files get classified | Add clients with exact PAN/GSTIN; check **Test a file…**; lower `auto_move_threshold` carefully |
| "Locked / syncing" skips | Files in OneDrive / Google Drive being synced are queued – **Activity ▸ Retry queue ▸ Retry now** |
| Cloud-only placeholders not read | By design (reading would download them); make them "Always keep on this device" |
| Scan feels slow on a first run | OCR and PDF extraction dominate; disable *Read file content* for a metadata-only index, or reduce OCR pages |
| SmartScreen warns on the exe | Unsigned build – *More info ▸ Run anyway*, or code-sign your build |
| Database locked | Close other instances; the DB uses WAL with a 60 s busy timeout |
| Something crashed mid-move | On next start interrupted operations are reconciled from the journal (`ops_log`) |
| Logs | `%APPDATA%\CAFM\logs\cafm.log` |

## 20. Security and backup guidelines

* Keep client data on an encrypted drive (BitLocker); restrict the `%APPDATA%\CAFM` folder and the destination root.
* Back up **config.json** and **cafm.db** with **Settings ▸ Backup & restore ▸ Back up now** (consistent SQLite copy); store off-site.
  The database is an *index* – source documents are never stored in it – but it holds client names, PAN/GSTIN and your decisions.
* Keep backups of the documents themselves; this tool moves files, it is not a backup solution.
* Review the **Security Centre** regularly; quarantine suspicious files rather than opening them.
* Test **Restore** on a spare machine before relying on it.
* Run a first scan on a *copy* of a representative folder and review the results before pointing the app at the whole drive.

---

### Sample files
`templates/client_master_template.xlsx` · `templates/document_requirement_matrix.xlsx` (editable; re-import in **Missing Documents**) ·
`config.example.json` · `.env.example` · `tools/init_db.py` · `tools/make_templates.py` · `tools/make_pptx.py`

### Development
```powershell
pip install -r requirements.txt
python -m pytest tests -q
python tools/gui_smoke.py <outdir>      # offscreen screenshots of every page
python tools/bench.py 20000             # throughput benchmark
```
