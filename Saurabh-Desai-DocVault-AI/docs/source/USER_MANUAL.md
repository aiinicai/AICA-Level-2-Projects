---
title: DocVault AI – User Manual
subtitle: Intelligent Document Audit, Organisation & Continuous Monitoring System · Version 1.0.0
author: CA Saurabh Subhash Desai
date: 18 December 2026
---

# 1. Installation

**Requirements:** Windows 10 or 11 (64-bit), 4 GB RAM or more, and about 1 GB of free disk space. No internet
connection is needed after installation.

## Option A – packaged executable (if supplied)

1. Extract `Saurabh-Desai-DocVault-AI-win64-exe.zip` to a folder, for example `C:\Tools\DocVaultAI`.
2. Double-click `DocVaultAI.exe`. If Windows SmartScreen warns about an unrecognised app, choose **More info → Run
   anyway**. The executable is not code-signed.

## Option B – from source

1. Install Python 3.11 or newer from python.org, ticking **Add python.exe to PATH**.
2. Extract the submission folder `Saurabh-Desai-DocVault-AI`.
3. Double-click `setup.bat`. It creates `.venv` and installs the pinned packages from `requirements.txt`.
4. Start the application with `run.bat`.

## Optional – OCR for scanned documents

Install Tesseract OCR for Windows (the UB Mannheim build) in its default location. DocVault detects it
automatically. If it is installed elsewhere, set the path in **Settings → Offline OCR → Tesseract path**. Without
Tesseract, images and scanned PDFs are still inventoried and hashed, and are reported as *OCR unavailable*.

# 2. First launch

* A splash screen appears while DocVault prepares its data folder, `%LOCALAPPDATA%\DocVaultAI`, and trains the
  baseline classifier on synthetic data. This takes a few seconds on the first launch only.
* The header shows status pills: **OCR available**, **Classifier v1**, **Monitoring stopped**, **Offline / local**.
* To explore safely, open **Dashboard → Demonstration Mode… → Generate / Reset Sample Data**. This creates 35
  fictional, watermarked documents in a sandbox and adds four fictional clients and an example checklist.
* For real work, first add your clients (name, aliases, PAN, GSTIN) under **Settings → Client master**, and any
  expected documents under **Settings → Expected-document checklist**.

![Dashboard after the demonstration workflow](../screenshots/14_dashboard.png)

# 3. Running an audit

1. Open **Audit**.
2. Click **Browse…** and choose the folder to audit. DocVault refuses system folders, its own data folder, and
   backup destinations.
3. Choose options: include subfolders, content extraction, OCR, duplicate detection, classification, financial-year
   detection, client identification, full-text indexing (stores extracted text locally; off by default), and
   checklist verification.
4. Click **Start Audit**. A progress bar shows the file count. **Cancel** stops the audit safely, and the session is
   recorded as cancelled.

Audit Mode is **read-only**: no file or folder is created, renamed, moved or deleted in the source.

# 4. Reviewing audit findings

* The **Audit findings** table lists each finding with its type, severity (`exception`, `review` or `info`), file
  and details. Use the search box and the type filter. Right-click a row to open the containing folder.
* **Exception Centre** gathers the review queue, open findings, system exceptions and monitoring alerts. Right-click
  an item to correct its category, resolve it, or add a note.
* **Document Register** shows every registered document with category, method, score, client, FY and review status.
  The full-text search box uses the FTS index when indexing was enabled. Select a document to see its metadata,
  version history and processing history.

![Audit findings](../screenshots/02_audit_findings.png)

# 5. Organising documents

1. Open **Organise**.
2. Choose the **destination folder**. It must not be inside the source, and the source must not be inside it.
3. Choose the **hierarchy**: A Client / FY / Type, B FY / Client / Type, C Type / Client / FY, or D custom (for
   example `client/financial_year/category`).
4. Adjust the **naming template**. Placeholders: `{client}`, `{category}`, `{fy}`, `{date}`, `{ref}` and others
   listed on screen.
5. Choose the **duplicate policy**: leave in place, exclude, copy to a `_Duplicate_Review` folder, or manual
   decision. Duplicates are never deleted.
6. Keep **Copy Mode** (default). Move Mode deletes each original only after its copy is verified, and requires a
   separate confirmation.
7. Click **Generate Preview**. Nothing is written yet. Missing information appears as `UNKNOWN_CLIENT` or
   `REVIEW_REQUIRED`.

![Organisation preview](../screenshots/03_organise_preview.png)

# 6. Approving file operations

1. Review the preview. Right-click a row to **Correct destination path…** or to exclude it. Corrected names are
   sanitised for Windows and kept inside the destination, and conflicts are checked.
2. Click **Approve & Execute…** and confirm. Each file is copied to a temporary name, flushed, hash-verified against
   the source, and renamed into place. Existing files are never overwritten: an identical file is skipped and a
   different one gets a unique name. A source that changed since the preview is not copied.
3. The result summary lists completed, skipped and failed operations.
4. **Undo Plan…** removes the verified copies (and restores originals in Move Mode). It stops for review if a copy
   was modified after organisation.

If the application is closed or crashes during execution, the interrupted plan is recovered safely at the next
start.

# 7. Starting folder monitoring

1. Open **Continuous Monitor** and click **Register Folder…**.
2. Enter a name, the folder, whether to include subfolders, the mode (*audit only*, or *auto-organise* copy-only
   into a destination), exclusions, and the reconciliation interval (default 30 minutes).
3. Click **Start Monitoring**. The first start records a baseline of hashes, and later starts reconcile changes made
   while DocVault was closed.
4. Use **Pause**, **Resume**, **Stop** and **Run Reconciliation** as needed.

Monitoring runs **only while DocVault AI is running**. If you close the window while monitoring is active,
DocVault minimises to the system tray and keeps monitoring.

# 8. Reviewing detected changes

* The **Live activity register** shows each event: new, modified, renamed, moved, deleted, reappeared, duplicate
  added, reconciliation and folder availability.
* **Modification alerts** lists events that need attention. Select alerts and use **Acknowledge selected…** with a
  review note.
* A modified document keeps its previous hash in its version history (Document Register → details).
* The recorded account is the Windows user running DocVault, not necessarily the person who changed the file. A
  change is an observation, not a conclusion that it was unauthorised.

![Continuous monitoring](../screenshots/05_monitor_activity.png)

# 9. Correcting classifications

1. In **Document Register** or the Exception Centre's **Review queue**, right-click a document.
2. Choose **Correct classification…** and pick the right category, or **Approve classification** if the result is
   correct.
3. The correction is applied immediately, stored in the correction history, and added as a labelled training sample.
   It does **not** retrain the model automatically.

Scores shown are uncalibrated model scores, not probabilities.

# 10. Retraining the classifier

1. Open **Learning Centre**. The cards show the active model, its held-out accuracy (on synthetic data), and the
   sample and correction counts.
2. Click **Train Candidate Model**. Training runs locally in the background.
3. Select the candidate row to see its evaluation: accuracy, macro F1, per-category precision, recall and F1, and
   the active model's score on the same test split.
4. Click **Activate Selected Candidate…** to use it, or **Reject Selected Candidate**.
   **Roll Back to Previous Version…** restores an earlier model.

![Learning Centre](../screenshots/10_learning_centre.png)

# 11. Exporting reports

1. Open **Reports** and choose a report, for example Audit Summary, Document Register, Duplicates, File Integrity,
   Classification, Integrity Exceptions, Unresolved Exceptions, Missing Expected Documents, Folder Storage,
   Suggested Plan, Organisation Summary, Monitoring Activity or Backup History.
2. Optionally set a date range or audit session.
3. Click **Export PDF**, **Export Excel** or **Export CSV**, or **Print Preview…** to print.
   **Open Output Folder** shows the files.

Reports state their limitations. Excel and CSV exports neutralise cells that could run as formulas. Identifiers are
masked when masking is enabled.

# 12. Backup and restore

* **Create Backup Now** asks for a password (minimum 8 characters) and writes an encrypted `.dvbak` file containing
  the database and models. Source documents are not included. Existing files are never overwritten. Keep the
  password safe: it cannot be recovered.
* **Verify:** right-click a backup → **Verify backup…**, or use **Verify Other Backup File…**. Verification checks
  the password, the hashes, database integrity and model files.
* **Restore:** **Restore preview…** shows the backup's contents and **Restore from this backup…** restores it. A
  pre-restore backup of the current state is created first.
* **Automatic backups:** set a password (stored with Windows DPAPI) and an interval.

# 13. Closing or minimising the application

* With monitoring **active**, closing the window minimises DocVault to the system tray, which you can switch off in
  Settings. Use the tray menu's **Exit** to quit. DocVault asks for confirmation because monitoring will stop.
* While an organisation operation or restore is running, DocVault will not exit until it finishes or you cancel it.
* If data changed since the last backup, an exit reminder offers **Backup and Exit**, **Exit Without Backup** or
  **Cancel**.
* Your data stays in `%LOCALAPPDATA%\DocVaultAI` (**Settings → Open Data Folder**). Delete that folder to remove all
  DocVault data, after backing up if needed.
