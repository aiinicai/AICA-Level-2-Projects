# TJC SmartFiling — Technical Documentation

## Architecture

```
main.py                 entry point: logging, DB, startup backup, crash recovery, Qt app
bootstrap.py            stdlib-only setup (venv, pinned deps, OCR, DB init, health check, launch)
core/
  errors.py             error codes E001–E019, final statuses
  client_master.py      clients + identifiers CRUD, verification, suggestions, Excel import/export
  client_index.py       folder discovery and reconciliation (never deletes, never auto-links renames)
  identity_scanner.py   suggests identifiers from a client's own identity documents
  ocr_engine.py         Tesseract wrapper + OpenCV preprocessing (denoise, CLAHE, Otsu, deskew, OSD rotation)
  document_reader.py    PDF (PyMuPDF), images, XLSX/XLS, DOCX, CSV/TXT; password handling; no macro execution
  document_classifier.py keyword/regex scoring from config/document_rules.json
  information_extractor.py labelled dates, invoice no, totals, GSTIN/PAN/TAN, bank/account, periods, FY/AY
  invoice_classifier.py party-role sections (Bill to/Buyer/Supplier/Consignee) → purchase vs sales decision
  client_recognition.py identifier/name matching with scores and evidence; verified-only for auto filing
  folder_mapper.py      templates, client overrides, safety (stays inside client folder), scan-and-learn
  filename_generator.py templates, required tokens, Windows-safe names, conflict variants
  file_mover.py         journaled, collision-safe, SHA-256 verified moves
  recovery_engine.py    crash recovery + undo (file/batch)
  duplicate_detector.py exact (hash) and business duplicates
  processing_engine.py  batch pipeline, processing lock, Exception Centre reprocessing
  folder_monitor.py     watchdog/polling monitor with settle time, pause/resume
database/               SQLite (WAL, synchronous=FULL), numbered SQL migrations, settings, audit, backup/restore
reporting/              5-sheet Excel batch report, error rows, history search/export
ui/                     PySide6 screens (12), background worker threads
config/                 default_settings.json, document_rules.json, folder_rules.json, naming_rules.json
tests/                  pytest suite with synthetic documents
installer/              PyInstaller spec, Inno Setup script, build and offline-package scripts
```

Rule files are layered: the bundled file in `config/` is the default; a copy saved from the UI goes to
`%LOCALAPPDATA%\TJC SmartFiling\config\` and wins. New document categories can be added by editing
`document_rules.json` (keywords, regex patterns, negative keywords, period rule, identity rule) plus a folder template and a
naming template — no code changes.

## Data locations

`%LOCALAPPDATA%\TJC SmartFiling\` → `smartfiling.db`, `logs\`, `backups\`, `config\`. Override with the environment
variable `TJC_SMARTFILING_HOME` (used by tests). Reports default to `Documents\TJC SmartFiling Reports`.

## Pipeline per file

1. Skip partial downloads (`.crdownload`, `.part`, …), files modified within *N* seconds, locked files → E014.
2. SHA-256, read text (OCR for pages with < 40 characters of text).
3. Classify (score, margin to runner-up, evidence). Learned phrases from the Exception Centre add +8.
4. Extract information (labelled dates preferred; an unlabelled date is used only if it is the only date in the header).
5. Identify the client:
   * *party* documents (invoices, notes, e-way bills): parties from labelled sections; letterhead = supplier only when a
     buyer label exists (recorded as layout evidence); `decide_invoice` applies the purchase/sales rules.
   * other documents: identifiers/names only from the header region (default 2,500 chars) so GSTR-2A supplier lists,
     ledgers etc. do not mislead; account numbers for bank documents.
   * scores: GSTIN 100, PAN/TAN 95, bank account 90, PAN inside another GSTIN 85, legal 80, trade 75, alias/folder 70,
     address +5, fuzzy ≤ 60 (never sufficient). Automatic filing needs ≥ threshold (default 80) and a strong method; a
     *Verified* client only when `require_verified_clients_for_auto` is on (off by default).
6. Period: per-category rule (`doc_date`, `statement_period`, `tax_period`, `fy`, `ay`, `none`). Indian FY April–March.
   The system date is never used.
7. Destination from template; must start with `{ClientPath}` and resolve inside it.
8. Filename from template; required tokens missing → exception (never invented).
9. Duplicates: exact hash vs filed history and within the batch; business key (client, type, party GSTIN, invoice no,
   date) or bank (bank, last 4, period).
10. Move only if: no error and the folder exists or creation is enabled (default on). There is no per-category
    switch and no manual choice of category: an unrecognised document (E002) is never moved automatically. `_unrecognised` still identifies
    the client (`match_document`, one strong match ≥ threshold) and proposes a destination from the `unclassified`
    template (learned from an *Others/Misc* folder, else the fallback) plus the original filename; the Exception Centre
    sends that proposal back as overrides (category `unclassified`).

## Automatic set-up

* `core/structure_learning.py` — `learn_structure(template)` walks the sample client folder (depth 6). Folder names are
  classed as FY / AY / Month / Quarter / role keyword / literal; year and month folders become `{FY}`, `{AY}`, `{Month}`,
  `{Quarter}` and their formats are detected. Every path ending in a role folder (Purchase, Sales, Bank, GSTR-3B, ITR,
  KYC, Deeds…) is a candidate for the categories of that role; the best candidate per category is chosen by
  (keyword specificity, has a period token, depth, frequency). `learn_and_apply` writes the user `folder_rules.json`
  (`learned_from`) and the format settings; it runs when the template path is saved in Settings.
* `pick_template_folder` — when no template was given and nothing was learned yet, `build_index` scores every
  client folder with `learn_structure` (document types with a destination, how many use period folders, number of
  folders; 30 s budget) and learns from the best one that has at least one role folder below a period folder.
* `core/index_builder.py` — `build_index` reconciles client folders (apply) and then runs
  `identity_scanner.scan_client_folder` for clients not scanned yet (`clients.identity_scanned_at`, migration 002), or
  all clients on request. Identifiers from GST certificates, PAN cards, ITR/26AS and bank statements are accepted
  automatically (source `auto: …`, client marked Verified) only when the client's own name appears in the document
  header; otherwise they become suggestions. Runs in a background thread after saving folders, at start-up
  (`auto_build_index_on_start`) and from Client Master.

### MANUAL CHECK names (`core/check_namer.py`)

All MANUAL CHECK files go to `<download>/MANUAL CHECK`. A text PDF whose normal name was complete keeps that name; otherwise
`propose_check_name` builds `<type>_<date>_<issuer>[_Inv<no>]` (None for unknown types) only from trusted values: for OCR
text every word must have confidence >= 85 in some pass; the date must lie between 550 days before and 1 day after the
day the file arrived (date in the filename, else modification time) and be confident or found by >= 2 passes; the
invoice number must appear in >= 2 OCR passes and contain a non-zero digit. Copy markers (Original/Duplicate/
Triplicate/…, "for Recipient", "Supplier copy") are stripped from names by `clean_name`. Returns None when neither a
date nor an issuer is reliable; the file then keeps its name.

### Program-made folders

Folders created by the engine are recorded in `app_created_dirs` (migration 003); `app_made_dirs` adds journal
ancestors holding only filed files. Structure learning and template auto-pick ignore them, and `build_index` drops a
template inside the client root whose structure consists only of such folders.

### Certainty gate and bank statements

`ProcessingEngine._not_certain` runs after all other checks and raises E020 when the type is ambiguous, the client
match is not an identifier / exact name, another client scores >= 60, or (OCR) the invoice number is not found in two
passes or the date is not confidently read. Bank statements: `InformationExtractor._holder` reads the main holder
(joint holder / nominee lines skipped) and `ClientRecognizer.match_document` matches names only against it;
`_txn_months` counts date-led lines per month inside the statement period and `resolve_period` (policy `majority`)
takes the month with the unique highest count if it holds >= `bank_statement_majority_share` (0.6) of entries,
else E016. Migration 004 changes a stored `review` policy to `majority`.

## File-movement safety

**No deletion anywhere.** `file_mover.keep_aside` renames a file that would have been removed (the source after a
verified cross-volume copy, a failed temp copy, recovery leftovers) into `TJC KEPT FILES` beside it. Backups are not
pruned, `reset_user_rules` renames, identifiers are soft-removed (`removed_at`, migration 005), folder overrides are
cleared to '' and the lock file is kept. The only `unlink` left is the POSIX half of `claim_no_overwrite`
(link then unlink of the old name = an atomic no-overwrite rename).

Journal states `PLANNED → (COPIED) → CLAIMED → COMPLETED`, plus `FAILED`, `RECOVERED`, `UNDONE`.

* Same volume: `os.rename` straight to the final name (Windows refuses to overwrite) — atomic.
* Cross volume / network: copy to `.tjc_partial_*` beside the target, fsync, verify hash, claim the final name without
  overwrite, verify again, then delete the source.
* Recovery on every start and before every batch inspects disk state for unfinished entries: verified destination →
  complete (delete source only if its hash still matches); otherwise roll back and remove temp files.
* Undo verifies the destination hash before moving back; never overwrites (`_restored` suffix).
* Destinations passing through symlinks/junctions or outside the client folder are refused.
* One processing run at a time: byte-range lock on `.tjc_smartfiling.lock` in the download folder (works across PCs that
  share the folder; released by the OS if the program crashes). Preview uses a local lock only, so it never writes to the
  download folder.

## Security

No network code in the application (pip only during setup, from PyPI or the offline `wheels\`). No telemetry.
Passwords are kept in memory only. Logs pass through a redaction filter (GSTIN, PAN, long numbers). Excel exports
neutralise formula injection. Workbooks are opened with `data_only=True` and macros are never executed. Document text is
treated as data only. Full account/Aadhaar numbers are never used in filenames (only last 4 digits).

## Testing

```
.venv\Scripts\python.exe -m pytest -q
```
Covers utilities, classification of 14 document types, extraction, invoice roles, client reconciliation (new / rename /
moved / unreachable / duplicates / Excel), end-to-end preview and automatic filing, duplicates, password PDFs, missing
dates, FY boundaries, multi-invoice PDFs, cancellation, filename conflicts, Exception Centre reprocessing, crash recovery
at every stage for same-volume and copy moves, undo (single, batch, modified, deleted, occupied), backup/restore, and an
offscreen build of every UI screen. Tests use synthetic documents and temporary folders only.

Not covered by automated tests: real OCR (Tesseract not installed on the dev PC), real network drives, real office
documents, multi-PC concurrent access.
