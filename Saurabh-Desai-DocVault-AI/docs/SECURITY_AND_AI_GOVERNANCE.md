# Security and AI Governance

This document describes the controls actually implemented in DocVault AI 1.0.0 and their limitations. It is an
educational capstone project. It has **not** been certified, independently audited or assessed for compliance with
any law, regulation or standard, and it makes no such claim.

## 1. Offline architecture

* All processing (scanning, hashing, text extraction, OCR, classification, training, reporting, backup) happens on
  the local computer inside the DocVault AI process.
* The application source imports no HTTP client library or cloud AI SDK. Automated test **T-SEC-03** scans the
  source tree for such imports, and **T-SEC-02** runs the complete demo workflow with Python socket creation
  disabled.
* Network folders and external drives can be audited or monitored. They are accessed as ordinary file-system paths
  and are not uploaded anywhere.
* The only external program used is the optional Tesseract OCR executable, which runs locally.

## 2. No external API dependency

No Gemini, OpenAI, Claude or other AI API, cloud database, Firebase, Supabase, external authentication service or paid
API is used at runtime. The application needs no credentials, licence keys or internet connection after installation.
Claude Code (an AI coding assistant) was used **during development** to help write the source code. It is not part of
the application (see `PROMPTS_USED.md`).

## 3. Data minimisation

| Data | Default handling |
|---|---|
| Document content | Read in memory for classification and metadata, then discarded. It is stored only if the user enables full-text indexing in the Audit screen or the "Store extracted text" setting. |
| Source documents | Never copied into the application database or backups. The organiser copies them only to the destination the user approves. |
| Identifiers (PAN, GSTIN, TAN) | Masked (for example `AA******4F`) in the activity log, views and reports when "Mask identifiers" is enabled (default on). |
| Logs | Contain operational events only. Identifiers in log details are masked. |
| Demonstration data | Fictional clients and test identifiers (PANs and TANs beginning `ZZZ`, chosen so they do not correspond to real taxpayers), each marked **SAMPLE – EDUCATIONAL PURPOSE ONLY**. |

## 4. Local machine learning

* **Model:** TF-IDF features (1–2 word n-grams) feed a multinomial logistic-regression model trained with
  scikit-learn on the local machine. A deterministic keyword rule layer is combined with the model, and the source of
  each result (`rule`, `ml` or `rule+ml`) is recorded.
* **Baseline:** trained on a reproducible synthetic corpus (18 categories × 40 samples). Its held-out accuracy is
  measured on synthetic text. That figure overstates real-world accuracy, and the user interface says so.
* **Scores:** the model score is an uncalibrated softmax value. It is not presented as a statistically verified
  probability.
* **Storage:** model files are JSON weights validated on load. No pickle or joblib objects are deserialised, so a
  model file restored from a backup cannot execute code.

## 5. Document integrity controls

* A SHA-256 hash is computed for every file. Hashing re-checks size and mtime and reports a file that changes while
  it is being read (`FileChangedDuringProcessing`).
* Duplicates are detected by content hash, not by name, and are never deleted automatically.
* The organiser copies to a temporary file, flushes it to disk, re-hashes it, compares the hash with the source, and
  only then renames it into place. It never overwrites an existing file. A source that changed since the preview is
  not copied.
* In Move Mode the source is deleted only after the destination copy is verified, and only after the user has
  confirmed Move Mode explicitly. Copy Mode is the default.
* Undo removes only copies whose hash still matches. A modified copy stops the undo for human review.
* Monitoring keeps the previous hash as a version when a file changes.

## 6. Human oversight

* The organisation plan is always previewed. Nothing is written until the user approves it, and individual rows can
  be edited or excluded first.
* Low-score, empty-text and unclassified results go to a review queue. Corrections are stored and never trigger
  automatic retraining.
* Retraining is started manually. The candidate model is evaluated against the active model on the same held-out
  test split, and it becomes active only after explicit approval. Rollback to a previous version is available.
* Monitoring alerts must be acknowledged by the user, and exceptions carry a resolution status and note.
* Automatic organisation from monitored folders is off by default. It is copy-only and acts only on confident
  classifications.

## 7. Audit trails

* `activity_log` records significant actions with a timestamp, the Windows account, the action and masked details.
* SQLite triggers reject `UPDATE` and `DELETE` on the log.
* Each record stores the SHA-256 of the previous record, forming a hash chain. **Settings → Verify Activity-Log Chain**
  recomputes the chain and reports the first broken link (test **T-DB-02**).
* **Limitation:** the chain is *tamper-evident, not tamper-proof*. Someone with write access to the database file
  can delete the triggers and rebuild the entire chain. It has no digital signature, trusted timestamp or blockchain,
  and it is not evidence of legal authenticity.

## 8. Backup encryption

* Backups are a ZIP (database snapshot taken with the SQLite backup API, model files, and a manifest of SHA-256
  hashes) encrypted with **AES-256-GCM** from the `cryptography` library.
* The key is derived from the user's password with **scrypt** (n = 2^15, r = 8, p = 1, random 16-byte salt, random
  12-byte nonce).
* No custom cryptography is used, and the password is never stored. The optional automatic-backup password is
  protected with Windows DPAPI (current user).
* Verification checks authentication, entry names (unsafe paths rejected), hashes, schema compatibility, SQLite
  `integrity_check` and model JSON validity.
* Restore first creates a pre-restore backup. An existing backup file is never overwritten.
* A forgotten password cannot be recovered.

## 9. Least-privilege access

* The application runs as the logged-in user. It requires no administrator rights and installs no service, driver
  or scheduled task.
* Scanning is limited to folders the user selects. The application refuses Windows, Program Files and ProgramData,
  its own data folder (except the built-in sample sandbox) and backup destinations.
* Symbolic links, junctions and shortcuts are reported, never followed.
* Writes happen only inside the approved destination, plus the application's own data folder.

## 10. Limitations of attribution

* The account recorded for an event is **the Windows account running DocVault AI**. It is not necessarily the person
  who changed the file, since files on shared or network folders can be changed by other users or processes.
* Detected changes are observations, not conclusions that a change was unauthorised.
* Changes made while the application was closed are found only by reconciliation at the next start, and their exact
  time is unknown.

## 11. Local database privacy risks

* The SQLite database is **not encrypted at rest**. It holds file names, paths, hashes, extracted metadata (client
  names and identifiers) and, if enabled, extracted text.
* Its protection relies on the Windows account password, NTFS permissions and, ideally, full-disk encryption
  (BitLocker), all of which are outside this application.
* Exported reports (PDF/XLSX/CSV) are unencrypted files. Users should store and share them carefully.
* Uninstalling the application does not delete `%LOCALAPPDATA%\DocVaultAI`. The user should delete it, after taking
  a backup if needed, when the data is no longer required.

## 12. Risks and limitations of AI classification

* Classification can be wrong, especially for scanned documents with poor OCR, mixed-content files, or document
  types not represented in training data.
* Because the baseline training data is synthetic, its reported metrics (100 % on the synthetic held-out split in
  the test run) say nothing about accuracy on real client documents.
* The model learns only from corrections the user approves. Incorrect corrections degrade later models, which is why
  activation needs approval and rollback exists.
* Identifier checks (PAN/TAN pattern, GSTIN check character) are **format validation only**. They do not verify
  anything with the Income Tax or GST portals.
* Financial-year derivation follows Indian April–March rules. Ambiguous or conflicting dates are flagged rather than
  guessed, and missing metadata appears as placeholders (`UNKNOWN_CLIENT`, `REVIEW_REQUIRED`) rather than invented
  values.
* Outputs support professional judgement and do not replace it.
