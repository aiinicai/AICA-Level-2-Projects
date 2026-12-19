# Limitations and Future Scope

## Actual limitations of version 1.0.0

### Platform and environment
* Developed and tested only on **Windows 10 Pro (19045)** with **Python 3.15.2**, the interpreter available on the
  development machine. The intended target is Python 3.11/3.12, which has not been tested.
* No installer (MSI/MSIX) is provided, and the executable is not code-signed, so Windows SmartScreen may warn on
  first launch.
* The one-folder build is about 221 MB uncompressed, mostly Qt, SciPy and NumPy libraries.
* Single user, single computer. There are no user accounts or role-based permissions, and concurrent use of the same
  database from two computers is not supported.

### Monitoring
* Monitoring works only while DocVault AI is running, either open or minimised to the tray. It is not a Windows
  service.
* Changes made while the application is closed are found by reconciliation at the next start. Their exact time and
  order are unknown, and a file renamed and edited while the application was closed appears as a deletion plus a new
  file.
* On network shares, Windows change notifications can be delayed, coalesced or lost. Periodic reconciliation
  (default every 30 minutes) is the safety net.
* The recorded user is the Windows account running DocVault AI, not necessarily the person who changed the file.
  Detected changes are not evidence of unauthorised activity.

### Classification and extraction
* The baseline model is trained on **synthetic** text. Its 100 % held-out score on synthetic data does not reflect
  real-world accuracy, which has not been measured on real documents.
* Model scores are uncalibrated.
* Only 18 fixed categories, plus "Unclassified", are supported. New categories need code changes.
* OCR depends on a separate Tesseract installation and works poorly on low-resolution scans, handwriting and
  regional-language text. Only English OCR is configured.
* Password-protected PDFs and Office files are reported but not opened, since there is no password prompt.
* Legacy `.doc` and `.xls` formats and Tally data files are inventoried and hashed but not text-extracted.
* Metadata extraction is rule-based (regular expressions). Unusual layouts can be missed. PAN, GSTIN and TAN checks
  are format checks only; no portal verification takes place.

### Security
* The SQLite database is not encrypted at rest. It depends on Windows account security and disk encryption.
* The activity-log hash chain is tamper-evident only. It has no digital signature or trusted timestamp.
* Exported reports are unencrypted files.
* A lost backup password cannot be recovered.

### Testing
* The 67 automated tests run on the development machine. GUI tests are smoke tests using the Qt offscreen platform;
  the full GUI workflow was exercised once on the native platform by `scripts/capture_screenshots.py`.
* No performance testing was done on very large repositories (more than 100,000 files). Results tables page
  through the data, but initial audits of very large trees can take a long time.
* The packaged EXE was launched and its start-up verified (main window, database, model bootstrap), and its built-in `--self-test` passed. The automated
  test suite runs against the source, not the EXE.

## Potential future scope (not implemented)

| Area | Idea |
|---|---|
| Advanced local semantic search | Local sentence-embedding model with a vector index, for "find documents like this". |
| Optional local language models | A small, locally hosted LLM for summarising notices or drafting replies, kept offline and optional. |
| Multi-user permissions | User accounts, roles (partner / manager / article), and per-client access restrictions. |
| Centralised LAN deployment | A shared server database (for example PostgreSQL) with desktop clients across the office network. |
| Advanced OCR | Layout-aware OCR, table extraction, Hindi and Marathi language packs, image pre-processing (deskew, denoise). |
| Digital signature validation | Verification of signed PDFs (for example DSC-signed returns and certificates) against certificate chains. |
| Enterprise retention policies | Retention schedules by document type, legal-hold flags, and review-before-disposal workflows. |
| Centralised monitoring agents | A Windows service or agent per file server so that monitoring continues without a logged-in user. |
| Stronger tamper-evident logging | Periodic signed checkpoints of the log chain, external timestamping or write-once storage. |
| Database encryption | SQLCipher or an equivalent tested at-rest encryption for the database. |
| Installer and code signing | MSIX/MSI installer with a code-signing certificate. |

These were deliberately left out of the current build, as the project brief requires.
