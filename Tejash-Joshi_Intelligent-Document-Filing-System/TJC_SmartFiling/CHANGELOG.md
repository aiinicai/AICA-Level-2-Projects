# Changelog

## 0.3.1 — 2026-12-05

* Nothing is ever deleted. When a file is moved to another drive, the verified original is renamed into a
  `TJC KEPT FILES` folder next to it, not removed; the same goes for unusable temporary copies. Old database
  backups are no longer pruned, a replaced settings file is kept under a new name, removed client identifiers are only
  marked as removed, and the processing lock file is reused, not deleted.
* A file is put in a client folder only when everything is certain (new code E020 otherwise): type not ambiguous,
  client matched by an identifier or exact name with no similar other client, and for scans the invoice number and
  date read consistently.
* MANUAL CHECK is always inside the common download folder, never in a client folder.
* MANUAL CHECK files get ordinary names (no `CHECK_` prefix, no amount); files whose name cannot be decided keep
  their original name.
* Bank statements: the main account holder decides the client (joint holders ignored); the bank is taken from the
  IFSC; masked account numbers use only the visible last digits; statements over several months are filed under
  the month with most entries (setting *Statements covering several months*, default changed from review).

## 0.3.0 — 2026-12-05

* Filing order: all files are renamed in the download folder first, then moved (both steps journaled; undo restores
  the original name).
* Duplicates are moved to a `DUPLICATE` folder in the download folder; documents that need a person go to a
  `MANUAL CHECK` folder (in the client's folder when the client is known, else in the download folder). Files there
  are not picked up again and are listed in the Exception Centre with their new location.
* Identical copies are detected first, before anything else (e.g. `191.pdf` and `191 (1).pdf`).
* PDF text is re-assembled by position on the page: labels and values written separately by billing programs
  ("Invoice No :" … "-00191") are read correctly; names no longer pick up text from the next column; copy markers
  such as "ORIGINAL FOR RECIPIENT" are not taken as party labels. Invoice numbers are never taken from the next line.
* Office template styles: `20XX-XX` year placeholders, numbered folders (`01 ACCOUNTS`), month folders like
  `08 NOVEMBER` (financial-year number, capitals kept), quarter folders like `01 QUARTER 1 (APR-JUN)`,
  `DOCUMENTS - PERMANENT`, `NOTICE - LEGAL`, `INVESTMENT`, `OTHER`; annual documents never go into month/quarter
  folders; a wrapper folder around the template is stepped into. Choosing the template with Browse learns it at once.
* OCR: Tesseract 5.4 (UB Mannheim) with high-accuracy English, Hindi and Gujarati data in the app data folder;
  upscaling of small images, shadow removal for phone photos, best of two passes by confidence; GSTINs repaired with
  their check digit; documents read with less than 75 % confidence go to MANUAL CHECK instead of being filed.
* MANUAL CHECK files are renamed `CHECK_<type>_<date>_<issuer>[_Inv<no>][_Rs<amount>]` from values read with high
  OCR confidence only (dates checked against the day the file arrived; invoice numbers must agree across OCR passes;
  copy markers such as "Triplicate" are left out). Nothing is guessed: missing parts are omitted.
* The folder structure is never learned from folders TJC SmartFiling created itself. A structure learned that way
  earlier is dropped automatically at the next start, with a message asking for the sample folder.

## 0.2.0 — 2026-12-05

* Document type is always recognised automatically: the per-type "Automatic filing" switches (and error E018) and the
  document-type choice in the Exception Centre are removed. Unrecognised documents can be filed by giving client,
  destination and filename.
* New *Sample folder structure (template)* setting: the folder structure is learned from one client folder and applied
  automatically (destination templates, FY / month / AY formats).
* Automatic client index: client folders are reconciled and each client's identity documents read in the background
  after saving Settings, at every start-up and from Client Master. Identifiers from documents carrying the client's own
  name are recorded and the client verified automatically; others stay suggestions.
* Defaults: missing destination folders created automatically; "verified clients only" now optional (off).
* Window close waits for a running index build to stop.
* The sample folder is optional: without one, the best organised client folder is picked from the client index.
* Unrecognised documents: the client is identified from the client index and the destination folder and filename are
  proposed automatically; one click on Reprocess files it.

## 0.1.0 — 2026-12-05 (first working version)

* Client Master (SQLite) with identifiers, verification, Excel import/export, duplicate detection, suggestions from
  client identity documents.
* Folder discovery and reconciliation (new / missing / possible rename / path changed / duplicate / unverified /
  inaccessible), never deleting records.
* Document reading: PDF, scanned PDF and images (OCR when Tesseract is available), XLSX, XLS, DOCX, CSV, TXT;
  password-protected PDFs.
* Rule-based classification of 55 document categories (JSON rules).
* Information extraction and party-role analysis; purchase/sales determination.
* Client recognition with scores, evidence and configurable threshold.
* Folder Structure Master (templates, client overrides, preview, scan-and-learn) and Naming Convention Master.
* Journaled, collision-safe, hash-verified moves; crash recovery; undo of files and batches.
* Exact and business duplicate detection.
* Preview, automatic and folder-monitoring modes; per-category enablement of automatic filing.
* Exception Centre with corrections, reprocessing and opt-in learning.
* Five-sheet Excel report, permanent history, audit log, database backup/restore.
* 12-screen PySide6 interface; bootstrap launcher; PyInstaller/Inno Setup/offline-package scripts.
