# Prompts Used

## How AI was used in this project

DocVault AI was developed with **Claude Code**, Anthropic's AI coding assistant, used in the Claude desktop
application on the developer's Windows computer. Claude Code wrote and revised the source code, tests, scripts and
documentation, ran the test suite and the application, and corrected the defects the tests revealed. The developer,
CA Saurabh Subhash Desai, supplied the requirements and is responsible for reviewing, approving and submitting the
work.

**Runtime processing is entirely local.** The finished application contains no AI service client. It uses only
local Python libraries (scikit-learn for classification, an optional local Tesseract for OCR), and it never sends
documents or personal data to Claude or any other external service.

## Record of material prompts

| # | Date | Prompt | Notes |
|---|---|---|---|
| 1 | 18 Dec 2026 | The master development prompt, reproduced in full in section 1 | Basis of the whole build. |
| 2 | 18 Dec 2026 | "Select All Rights Reserved. Create a proprietary LICENSE file with Copyright © 2026 Saurabh Subhash Desai. Permit ICAI AICA Level 2 evaluators to download, execute and review the application solely for academic evaluation. Prohibit unauthorised commercial use, modification, redistribution, sublicensing and resale. Preserve all third-party licence obligations and create a THIRD_PARTY_NOTICES.md file. Verify PySide6 and Qt LGPL compliance before distribution." | Licence decision (answer to a question from Claude Code). |
| 3 | 18 Dec 2026 | "Create a custom licence granting ICAI unrestricted access to the submitted source code for academic evaluation, testing, demonstration, internal educational use and archival purposes. Permit ICAI to host the project in its GitHub repository. Retain copyright and commercialisation rights with Saurabh Subhash Desai, subject to applicable ICAI submission terms and existing repository licensing requirements. Preserve all third-party licence obligations." | Superseded prompt 2; the custom licence was subsequently removed from the public package. |
| 4 | 18 Dec 2026 | "now prepare a good presentation script and guide me what to show and how to do and on which app should i record" | Recording guide and script. |
| 5 | 18 Dec 2026 | "yes reading version" | Phone reading version of the script. |

The developer also sent a screenshot of an error from the first executable build, which led to the packaging fix, and
short questions about the licence, recording tools and uploading. Routine questions are not listed. When the
conversation grew long, the tool summarised earlier context automatically; that summary is not a developer prompt.
No prompts have been reconstructed or invented.
## 1. Master development prompt (personal identifier redacted)

The master prompt is reproduced as supplied except for the redaction of the private membership number in section 19.12. The historical licence prompts above are retained as development evidence only; the proposed custom licence has been withdrawn from the public submission package.

~~~~text
1. PERSONA AND PROJECT SUMMARY
Act as a senior Python software architect, desktop application developer, machine learning engineer, cybersecurity specialist, information systems auditor, Chartered Accountant domain consultant, UI/UX designer and technical documentation specialist.
Build a complete, functional Windows desktop application named:
DocVault AI – Intelligent Document Audit, Organisation & Continuous Monitoring System
Developed by: CA Saurabh Subhash Desai
Purpose: ICAI AICA Level 2 Individual Capstone Project.
The application must help Chartered Accountants, professional firms and organisations audit existing document repositories, intelligently classify and organise files, establish document integrity baselines and continuously monitor folders for subsequent changes.
The application must operate entirely on the local computer without sending documents or personal information to external services.
The core philosophy is:
AUDIT → CORRECT → CONTINUOUSLY CONTROL → LEARN
This is an educational, functional capstone application, not a production-certified document management or security system.
The target is to complete development, testing, documentation and preparation of the submission package today.
Prioritise working functionality over unnecessary architectural complexity.
2. ARCHITECTURE REQUIREMENTS
Build a modular, maintainable Python desktop application.
Technology stack:

* Python 3.11 or 3.12.
* PySide6 for the desktop GUI.
* SQLite for local database storage.
* SQLite FTS5 for full-text searching, where available.
* Watchdog for filesystem monitoring.
* Scikit-learn for local document classification.
* TF-IDF for text feature extraction.
* Pypdf or another appropriately licensed PDF parsing library.
* Tesseract for optional offline OCR.
* Pillow for image processing.
* Python-docx for Word documents.
* OpenPyXL for Excel document processing and exports.
* ReportLab for PDF reports.
* Cryptography for encrypted backup functionality.
* PyInstaller for Windows executable packaging.
* Pytest for automated testing.

Review and document applicable third-party dependency licences before public distribution.
Organise the architecture into the following layers:

1. Desktop presentation layer.
2. Application services layer.
3. Document ingestion engine.
4. Document text extraction engine.
5. OCR engine.
6. Local classification engine.
7. Metadata extraction engine.
8. Document organisation engine.
9. File integrity and hashing engine.
10. Continuous monitoring engine.
11. Database and search engine.
12. Audit logging engine.
13. Backup and recovery engine.
14. Reporting engine.

All long-running operations must run in background workers so that the GUI remains responsive.
Use cancellation signals, progress indicators and controlled exception handling.
Do not implement a web server unless there is a demonstrated technical necessity.
3. INTEGRATION RULES
The application must function with:

* No Gemini API.
* No OpenAI API.
* No Claude API.
* No cloud database.
* No Firebase.
* No Supabase.
* No external authentication service.
* No paid APIs.
* No external AI inference platform.

All production document processing must remain local.
Claude Code is being used as a development tool, not as a runtime dependency.
The application may use dependencies installed during initial setup, but after installation its core functions must work without internet access.
Offline OCR and optional dependencies must degrade gracefully if not installed.
Show clear status information for the availability of local OCR and local classification.
Never silently send a document to any third-party service.
4. INPUT REQUIREMENTS
The application must primarily work using folder paths rather than requiring manual upload of every individual file.
Provide:

* Browse and select folder functionality.
* Manual folder path entry.
* Multiple source folder registration.
* Destination folder selection.
* Include/exclude subfolders option.
* Maximum file size configuration.
* File extension filters.
* Hidden file exclusion.
* Temporary file exclusion.
* Network folder support where accessible.
* External storage support.
* Password-protected document detection.

Supported formats should include:

* PDF.
* DOCX.
* XLSX.
* CSV.
* TXT.
* JPG.
* JPEG.
* PNG.
* TIFF, where supported.

Unsupported formats must still be inventoried but marked as unsupported for content extraction.
Allow users to configure excluded paths, excluded extensions and excluded folders.
Never follow shortcuts, symbolic links or Windows junctions recursively by default.
Prevent access outside approved source and destination roots.
Validate all paths before processing.
Do not scan application data folders, system folders or backup destinations automatically.
5. CORE MODULE A — DOCUMENT AUDIT
5.1 Objective
Perform a read-only information systems audit of the selected document repository.
No source files or folder structures may be changed in Audit Mode.
5.2 Audit configuration
Allow users to select:

* Source folder.
* Include subfolders.
* Enable content extraction.
* Enable OCR.
* Enable duplicate detection.
* Enable AI classification.
* Enable financial year detection.
* Enable client identification.
* Enable full-text indexing.
* Enable expected document checklist verification.

5.3 Audit processing
Recursively scan documents and capture:

* Unique document ID.
* Filename.
* Original full path.
* Relative path.
* File extension.
* File size.
* Filesystem creation and modification timestamps, where available.
* First observed timestamp.
* Last observed timestamp.
* SHA-256 hash.
* Document classification.
* Classification confidence.
* Extraction status.
* Document date.
* Financial year.
* Assessment year, where explicitly identifiable.
* Client name or client ID, where reliably identifiable.
* Duplicate group.
* Processing status.
* Exception status.
* Review status.

Identify:

1. Exact duplicate documents through matching content hashes.
2. Inconsistent file naming.
3. Empty files and folders.
4. Unsupported file formats.
5. Password-protected documents.
6. Corrupt or unreadable files.
7. Missing metadata.
8. Unclassified documents.
9. Conflicting document dates.
10. Documents with ambiguous financial periods.
11. Missing expected documents based on user-configured checklists.
12. Files modified since the previous integrity baseline.

Do not infer that every missing checklist item constitutes statutory non-compliance.
Do not treat identical filenames as proof that two files have identical content.
Do not treat filesystem modification timestamps as proof of authorship.
5.4 Audit reports
Generate:

* Document inventory report.
* Duplicate document report.
* File integrity report.
* Document classification report.
* Exception report.
* Missing expected document report.
* Folder-wise storage analysis.
* Suggested organisation plan.
* Audit summary report.

Provide PDF, CSV and Excel export options.
6. CORE MODULE B — INTELLIGENT DOCUMENT ORGANISATION
6.1 Objective
Organise documents identified during the audit into a consistent structure while preserving original information.
6.2 Organisation configuration
Provide configurable destination structures:
Option A:
Client / Financial Year / Document Type
Option B:
Financial Year / Client / Document Type
Option C:
Document Type / Client / Financial Year
Option D:
Custom folder hierarchy using approved metadata fields.
Users must be able to customise naming rules and folder hierarchy.
Example filename convention:
ClientName_DocumentType_FY_DocumentDate_ReferenceNumber.pdf
Do not invent missing metadata merely to complete filenames.
Use explicit placeholders such as UNKNOWN_CLIENT or REVIEW_REQUIRED when necessary.
Sanitise filenames and handle Windows reserved characters, reserved names and maximum path lengths.
6.3 Organisation workflow

1. Select source folder.
2. Select destination folder.
3. Retrieve audit data or perform an initial scan.
4. Extract document metadata.
5. Perform local classification.
6. Generate a proposed destination path.
7. Generate a proposed filename.
8. Detect conflicts and duplicates.
9. Display an organisation preview.
10. Allow manual corrections.
11. Obtain explicit user approval.
12. Execute approved operations.
13. Validate destination file hash against source hash.
14. Record operation results.
15. Generate organisation summary.

6.4 File safety
Copy Mode must be the default.
No original file may be deleted automatically.
Move Mode, if implemented, must require explicit user approval and successful destination verification.
Prevent silent overwriting of existing files.
Allow separate duplicate handling:

* Leave in original location.
* Copy to a duplicate review folder.
* Exclude from organisation.
* Mark for manual decision.

Never automatically delete duplicates.
Implement conflict resolution through unique filenames or a manual review queue.
Handle inaccessible files, locked files, insufficient disk space and interrupted copying.
6.5 Undo functionality
Maintain an organisation operation register.
Provide safe undo for completed operations.
Undo must verify that the destination file has not been modified since the original operation.
Never delete or overwrite unrelated files during undo.
For conflicts, stop and request human review.
7. CORE MODULE C — CONTINUOUS FOLDER MONITORING
7.1 Objective
Maintain ongoing visibility and control over registered document folders.
7.2 Folder registration
Allow users to:

* Register multiple folders.
* Assign folder names.
* Enable or disable monitoring individually.
* Select recursive monitoring.
* Configure excluded paths.
* Select notification preferences.
* Select audit-only monitoring or approved automatic organisation.
* Set destination folders for organised files.
* Configure periodic reconciliation intervals.

Continuous monitoring must be read-only by default.
Automatic organisation must be separately enabled and must follow explicitly approved rules.
7.3 Events to monitor
Detect and record:

* New files.
* Modified files.
* Renamed files.
* Moved files.
* Deleted files.
* Reappearing files.
* Duplicate file additions.
* Folder availability changes.

Use Watchdog filesystem events together with periodic reconciliation scans.
Handle event duplication, temporary files, incomplete downloads and rapid consecutive changes.
Introduce configurable debouncing and file-stability checks before hashing or processing a file.
Exclude destination folders and application-managed temporary directories to prevent recursive processing loops.
7.4 Event actions
New document:

* Generate hash.
* Extract metadata.
* Classify document.
* Check duplicates.
* Add to document register.
* Apply approved organisation rules or send to review.

Modified document:

* Preserve previous hash.
* Calculate current hash.
* Record detected modification.
* Update document version history.
* Generate a modification alert.

Renamed or moved document:

* Update location.
* Compare hashes where available.
* Preserve document identity when reliably matched.

Deleted document:

* Record deletion event.
* Preserve historical metadata.
* Do not automatically mark it as unauthorised.

Unavailable folder:

* Record exception.
* Display disconnected status.
* Attempt controlled reconnection.
* Reconcile when available again.

7.5 Monitoring controls
Provide:

* Start monitoring.
* Stop monitoring.
* Pause monitoring.
* Resume monitoring.
* Monitor all registered folders.
* View live activity register.
* View modification alerts.
* Acknowledge alerts.
* Run manual reconciliation.
* Export monitoring report.

Use a Windows system tray icon if feasible and tested.
Clearly disclose that monitoring operates while the application or its background process is running.
Upon restart, run reconciliation to identify changes that occurred while monitoring was inactive.
Do not claim real-time monitoring while the application is not running.
Do not claim that file changes are necessarily unauthorised.
8. LOCAL AI AND SELF-LEARNING ENGINE
Implement genuine local machine learning without external AI APIs.
Use a lightweight text classification pipeline with TF-IDF and an appropriate Scikit-learn classifier.
Initial document categories should include:

* Income Tax Return.
* ITR acknowledgement.
* Income Tax notice.
* GST return.
* GST notice.
* GST registration certificate.
* Tax invoice.
* Credit note.
* Debit note.
* Bank statement.
* Financial statements.
* Audit report.
* TDS certificate.
* PAN document.
* Agreement.
* Incorporation document.
* Correspondence.
* Other documents.

Use an initial rule-based classification layer combined with the trained local classifier.
Clearly distinguish rule-based classification from machine-learning predictions in processing records.
Provide confidence or model scores with appropriate limitations. Do not describe an uncalibrated model score as a statistically verified probability.
Low-confidence results must be routed for manual review.
Self-learning workflow

1. Application suggests a classification.
2. User reviews the result.
3. User corrects or approves the proposed category.
4. Approved corrections are stored as labelled samples.
5. User can initiate model retraining.
6. Evaluate the candidate model using an appropriate held-out test dataset when sufficient labelled examples exist.
7. Compare candidate performance against the active model.
8. Activate the candidate only after approval.
9. Retain previous model version for rollback.

Maintain:

* Training sample register.
* Classification correction history.
* Model version.
* Training timestamp.
* Evaluation results.
* Supported document categories.
* Model activation history.

Do not automatically retrain on every correction.
Do not fabricate accuracy metrics.
If there is insufficient training data, display the actual limitation.
Provide a reproducible synthetic training dataset for the capstone.
Clearly label all synthetic documents as sample data.
9. METADATA EXTRACTION ENGINE
Implement structured extraction using text parsing, configurable regular expressions and deterministic validation.
Extract where available:

* Client name.
* PAN.
* GSTIN.
* TAN.
* Document date.
* Financial year.
* Assessment year.
* Invoice number.
* Reference number.
* Notice section.
* Document category.

Implement format validation where appropriate.
Do not treat format validation as government portal verification.
Financial periods must be derived carefully from explicit document content and applicable date rules.
If multiple periods exist or the relevant period is unclear, send the document for review.
Allow a local client master with names, aliases and relevant identifiers.
Mask sensitive identifiers in logs and dashboard views where full display is unnecessary.
10. DATABASE REQUIREMENTS
Use a local SQLite database with foreign key enforcement, transactions, appropriate indexes and schema migrations.
Maintain tables for:

* Application settings.
* Registered folders.
* Client master.
* Document master.
* Document versions.
* Document metadata.
* Audit sessions.
* Audit findings.
* Duplicate groups.
* Organisation plans.
* Organisation operations.
* Monitoring events.
* Exceptions.
* Classification corrections.
* Training samples.
* Model versions.
* Processing history.
* Backup history.
* User activity logs.

Use persistent unique identifiers rather than relying only on filenames.
Support database versioning and migration.
Store document metadata and file references rather than unnecessarily duplicating original files inside the database.
Store extracted text only when explicitly enabled.
The application must explain that local extracted-text indexes and databases may contain confidential information.
Do not claim the SQLite database is encrypted at rest unless actual database encryption has been implemented and tested.
11. AUDIT TRAIL AND INFORMATION SECURITY
Maintain a chronological audit trail covering:

* Audit session started and completed.
* Source folders selected.
* Files processed.
* Metadata extracted.
* Classification proposed.
* User correction made.
* Organisation plan approved.
* File copied or moved.
* File modification detected.
* File deletion detected.
* Alert acknowledged.
* Backup created.
* Restore completed.
* Model trained and activated.
* Settings changed.

Each relevant event should include:

* Unique event ID.
* Timestamp.
* Event type.
* Document or folder reference.
* Local application user or operating system account where available.
* Previous value.
* New value.
* Result.
* Exception details, if any.

Use clear attribution language.
The application may record the currently signed-in account or the account under which monitoring runs, but cannot conclusively identify who physically modified a specific file.
SHA-256 hashing provides evidence of content changes relative to an existing baseline, not proof of the identity of the person who changed a file.
Protect logs against accidental editing through application controls.
If implementing hash-chained audit records, describe them as tamper-evident subject to their security limitations, not tamper-proof.
Never claim blockchain, digital signatures or legal authenticity unless actually implemented.
12. DATA BACKUP AND RESTORE REQUIREMENTS
Provide a Backup and Restore screen.
Allow:

* Manual backup.
* Configurable automatic backup.
* Backup destination selection.
* Backup history.
* Backup verification.
* Restore preview.
* Restore from previous backup.

Backups should cover:

* SQLite database.
* Configuration.
* Classification model.
* Training samples.
* Organisation rules.
* Relevant application state.

Back up SQLite using a consistent database backup mechanism rather than blindly copying an actively written database file.
Provide password-based encrypted backups using a recognised authenticated encryption mechanism and a secure key derivation function.
Do not store backup passwords in plaintext.
Never implement custom cryptographic algorithms.
Do not overwrite an existing backup silently.
Before restore:

* Validate archive structure.
* Check backup integrity.
* Check application compatibility.
* Obtain confirmation.
* Create a pre-restore recovery backup where feasible.

Avoid unsafe restoration of untrusted serialized machine-learning artifacts.
Clearly explain that losing the encryption password may make a backup unrecoverable.
Original source documents must not be included in application metadata backups unless explicitly selected.
13. BACKUP REMINDER ON EXIT
On application exit:

* Check the last successful backup date.
* Check whether important application data has changed since the last backup.
* Display a reminder when backup is overdue.

Provide options:

* Backup and Exit.
* Exit Without Backup.
* Cancel.

If continuous monitoring is active, inform the user whether closing the application stops monitoring or minimises the application to the system tray.
Do not silently terminate an active organisation operation.
14. PRINT, PDF AND EXCEL REQUIREMENTS
Provide professional reports suitable for review by Chartered Accountants.
Reports:

1. Document audit summary.
2. Detailed document register.
3. Duplicate file report.
4. Integrity exception report.
5. Organisation summary.
6. Continuous monitoring activity report.
7. Unresolved exceptions.
8. AI classification and correction report.
9. Backup history.

PDF reports should contain:

* Report title.
* Reporting period.
* Generation timestamp.
* Source folder reference.
* Summary statistics.
* Detailed observations.
* Page numbering.
* Clear limitations.
* Prepared using DocVault AI.

Support print preview where feasible.
Provide Excel and CSV exports with filters and readable column headings.
Prevent spreadsheet formula injection when exporting untrusted file names or extracted text.
15. INTERFACE AND UI/UX REQUIREMENTS
Use PySide6 or a higher suitable Qt desktop framework.
Build a professional, modern dark-themed desktop application.
Design characteristics:

* Dark charcoal background.
* Blue accent colour.
* Green success indicators.
* Amber review indicators.
* Red exception indicators.
* Consistent iconography.
* Readable typography.
* Responsive layouts.
* Clear hierarchy.
* Appropriate spacing.
* Minimal visual clutter.

Provide a light theme as an optional setting if time permits.
The interface must feel like a professional information systems audit application, not a basic Python utility.
Main navigation:

1. Dashboard.
2. Audit.
3. Organise.
4. Continuous Monitor.
5. Document Register.
6. Exception Centre.
7. Learning Centre.
8. Reports.
9. Backup and Restore.
10. Settings.

Dashboard
Display actual database-derived values for:

* Total documents indexed.
* Total storage size.
* Folders registered.
* Folders actively monitored.
* Duplicate documents.
* Classified documents.
* Unclassified documents.
* Pending review items.
* Documents organised.
* Integrity alerts.
* Monitoring status.
* Last successful backup.
* Recent activity.

Provide:

* Document category chart.
* Folder-wise storage chart.
* Exception status chart.
* Recent audit sessions.
* Monitoring activity feed.

Do not use fabricated dashboard statistics outside explicitly labelled demonstration data.
Screen requirements
All data grids should include relevant:

* Search.
* Sorting.
* Filters.
* Pagination or efficient lazy loading.
* Status indicators.
* Contextual actions.
* Export options.

Display actionable error messages rather than technical stack traces.
Use confirmation dialogues for operations affecting documents.
Show actual processing progress.
Provide empty states and cancellation controls.
All visible buttons must work or be explicitly disabled with a meaningful explanation.
16. FILE AND FOLDER HANDLING
Use Python pathlib and safe file handling methods.
Maintain separate directories for:

* Application database.
* Logs.
* Model files.
* Configuration.
* Temporary files.
* Reports.
* Backups.
* Sample documents.

Use the appropriate Windows application data directory for runtime state.
Do not assume that the executable installation directory is writable.
Support Unicode filenames.
Handle:

* Long file paths.
* Locked files.
* Read-only files.
* Missing folders.
* Interrupted operations.
* Permission errors.
* Insufficient storage.
* Network interruptions.
* Concurrent file changes.
* Duplicate names.

Clean up temporary files after processing.
Never recursively copy a source folder into itself.
Never automatically escalate operating-system privileges.
Do not implement destructive filesystem operations without explicit user approval.
17. DEMONSTRATION MODE
Provide a built-in demonstration mode for ICAI reviewers.
Generate a synthetic document dataset containing approximately 25–40 sample documents, with categories such as:

* GST returns.
* Sample tax invoices.
* Sample bank statements.
* Income Tax notices.
* ITR acknowledgements.
* Financial statements.
* Duplicate documents.
* Incorrect filenames.
* Files requiring manual classification.
* Simulated file modifications.

Use fictional client names and non-sensitive test identifiers.
Do not include actual client information or government-issued personal documents.
Clearly watermark synthetic documents as SAMPLE – EDUCATIONAL PURPOSE ONLY.
Store demonstration files in a separate sandboxed sample directory.
Provide a reset demonstration data option that only affects the designated sample directory.
Allow the reviewer to:

1. Run an audit.
2. Identify duplicates and exceptions.
3. Review the proposed classifications.
4. Execute an organisation plan.
5. Start continuous monitoring.
6. Add or modify a sample file.
7. Observe the generated event.
8. Correct a classification.
9. View the learning register.
10. Export reports.

18. TESTING AND ACCEPTANCE CRITERIA
Create automated unit and integration tests.
At minimum test:

* Recursive scanning.
* Hidden and excluded file handling.
* Symbolic link and junction handling.
* SHA-256 hashing.
* Duplicate file detection.
* Read-only audit behaviour.
* Text extraction.
* Classification workflow.
* Classification correction persistence.
* Filename sanitisation.
* Folder hierarchy generation.
* Organisation preview.
* Safe copying.
* Destination hash verification.
* File conflict handling.
* Undo behaviour.
* Filesystem event detection.
* Event deduplication.
* File stability checks.
* Monitoring path exclusions.
* Database persistence.
* Backup creation.
* Backup verification.
* Restore behaviour.
* Export generation.
* Spreadsheet formula-injection protection.

Include negative tests for:

* Permission denied.
* Missing folders.
* Locked files.
* Empty files.
* Invalid or corrupt documents.
* Unsupported formats.
* Modified files during processing.
* Destination filename conflicts.
* Invalid backup passwords.

Verify that:

* Audit Mode does not modify source documents.
* Organisation Mode preserves original documents by default.
* Continuous Monitor detects sample changes.
* No external network API is required.
* The application runs without commercial credentials.
* Demonstration Mode works using synthetic data.
* The dashboard accurately reflects stored records.

Perform a real smoke test of each primary module.
Do not claim Windows packaging or GUI tests succeeded unless actually executed in a suitable Windows environment.
Record any environment-dependent tests that could not be performed.
Generate an actual testing report with passed, failed, skipped and pending tests.
19. CAPSTONE DOCUMENTATION REQUIREMENTS
Prepare a dedicated documentation folder for the ICAI submission.
Create the following:
19.1 README.md
Include:

* Project title.
* Developer information.
* Project overview.
* Features.
* Architecture.
* Software requirements.
* Installation.
* Running the application.
* Demonstration Mode.
* Testing commands.
* Windows EXE build instructions.
* Optional OCR setup.
* Screenshots if actually captured.
* Known limitations.
* Third-party dependency and licensing information.

19.2 PROJECT_SUMMARY.pdf and editable source
Include:

* Title page.
* Abstract.
* Introduction.
* Problem statement.
* Project objectives.
* Existing challenges.
* Proposed solution.
* Scope.
* Three core modules.
* AI methodology.
* Technology stack.
* Architecture.
* Workflow.
* Security and internal controls.
* Testing evidence.
* Results based on actual execution.
* AICA Level 2 learning outcomes demonstrated.
* Limitations.
* Future scope.
* Conclusion.

19.3 SYSTEM_ARCHITECTURE.md
Include:

* Component architecture diagram.
* Data flow diagram.
* Document lifecycle.
* Database overview.
* Monitoring architecture.
* Classification architecture.
* Backup and restore workflow.
* Security boundaries.

Use Mermaid diagrams or another suitable editable format.
19.4 USER_MANUAL.pdf
Include step-by-step instructions for:

* Installation.
* First launch.
* Running an audit.
* Reviewing audit findings.
* Organising documents.
* Approving file operations.
* Starting folder monitoring.
* Reviewing detected changes.
* Correcting classifications.
* Retraining the classifier.
* Exporting reports.
* Backup and restore.
* Closing or minimising the application.

19.5 PROMPTS_USED.md
Preserve the complete master development prompt supplied for this project.
Maintain a record of subsequent material prompts actually used during development.
Do not invent historical development prompts.
Explain that Claude Code was used for software development assistance and that runtime processing is local.
19.6 TESTING_REPORT.pdf
Include:

* Test ID.
* Test description.
* Expected result.
* Actual result.
* Test status.
* Test date.
* Environment.
* Evidence.
* Known failures.
* Limitations.

19.7 SAMPLE_INPUT_OUTPUT.md
Explain the synthetic sample dataset.
Include:

* Example input folder.
* Example documents.
* Expected classifications.
* Duplicate detection example.
* Organisation output structure.
* Monitoring event example.
* Exception report example.
* Learning from correction example.

Distinguish expected outputs from actually generated outputs.
19.8 SECURITY_AND_AI_GOVERNANCE.md
Explain:

* Offline architecture.
* No external API dependency.
* Data minimisation.
* Local machine learning.
* Document integrity controls.
* Human oversight.
* Audit trails.
* Backup encryption.
* Least-privilege access.
* Limitations of attribution.
* Local database privacy risks.
* Risks and limitations of AI classification.

Do not claim certification or regulatory compliance.
19.9 AICA_LEVEL_2_LEARNING_MAPPING.md
Map actual implemented features to relevant AICA Level 2 learning concepts, including:

* Prompt engineering.
* AI-assisted software development.
* Python automation.
* Computer vision and OCR.
* Machine learning.
* Local processing.
* Workflow automation.
* Data extraction.
* Database management.
* Cybersecurity.
* Human-in-the-loop controls.
* GUI development.
* Version control.

Identify related concepts versus features that have actually been implemented.
Do not claim every course topic has been covered.
19.10 LIMITATIONS_AND_FUTURE_SCOPE.md
Document actual limitations.
Potential future scope may include:

* Advanced local semantic search.
* Optional local language models.
* Multi-user permissions.
* Centralised LAN deployment.
* Advanced OCR.
* Digital signature validation.
* Enterprise retention policies.
* Centralised monitoring agents.
* Stronger tamper-evident logging.

Do not add these features to the current build unless necessary.
19.11 DEMONSTRATION_VIDEO_SCRIPT.md
Prepare a professional 5–7 minute video script covering:

1. Participant introduction.
2. Project title.
3. Problem statement.
4. Technical architecture.
5. Audit demonstration.
6. Organisation demonstration.
7. Continuous monitoring demonstration.
8. Local AI classification and learning.
9. Security and privacy controls.
10. AICA Level 2 learning outcomes.
11. Limitations and conclusion.

Include on-screen demonstration instructions.
The participant will record their own face and application demonstration as required by the ICAI submission form.
Do not generate or impersonate the participant's video.
19.12 ICAI_SUBMISSION_FORM.txt
Prepare ready-to-paste content for the ICAI submission form:
Name: CA Saurabh Subhash Desai
Membership Number: [REDACTED FOR PUBLICATION]
Batch Number: [TO BE FILLED]
Registered Email: [TO BE FILLED]
Registered Phone: [TO BE FILLED]
Project Title: DocVault AI – Intelligent Document Audit, Organisation & Continuous Monitoring System
Project Description: Prepare an accurate 200–300 word description based on completed functionality.
Demonstration Video URL: [TO BE FILLED]
GitHub URL: [TO BE FILLED]
Do not invent missing personal details, URLs or submission confirmations.
19.13 SUBMISSION_CHECKLIST.md
Include a final checklist for:

* Source code.
* README.
* Project summary.
* Development prompts.
* Synthetic sample files.
* Example output files.
* Executable, where successfully built.
* User manual.
* Testing evidence.
* Security documentation.
* Licence information.
* Demonstration recording.
* GitHub upload.
* ICAI form submission.

20. EXECUTABLE AND PACKAGING REQUIREMENTS
Prepare:

* requirements.txt with tested dependency versions.
* pyproject.toml or equivalent project configuration.
* setup.bat.
* run.bat.
* build.bat.
* PyInstaller configuration.
* .gitignore.
* Installation instructions.

Prefer a reliable one-folder Windows executable build over an unnecessarily complicated single-file executable.
If building the executable fails, preserve a fully working source distribution and document the exact build failure and resolution steps.
Do not describe an untested executable as functional.
Ensure runtime assets, model files and sample data are correctly bundled or generated.
Do not commit virtual environments, build caches or large dependency directories.
21. GITHUB AND SUBMISSION PACKAGE
Prepare a separate clean submission folder suitable for publication.
Suggested project folder name:
Saurabh-Desai-DocVault-AI
Suggested structure:
Saurabh-Desai-DocVault-AI/
README.md
requirements.txt
pyproject.toml
.gitignore
setup.bat
run.bat
build.bat
src/
tests/
assets/
samples/
docs/
scripts/
licences/
Create a separate ZIP package intended for ICAI submission.
Aim to keep the submission ZIP below 100 MB.
Never sacrifice required source files merely to reduce archive size.
If an executable exceeds publication limits, document an approved alternative distribution method rather than pretending it fits.
Exclude:

* Actual client files.
* Personal documents.
* Runtime databases containing real information.
* Actual monitored folder paths.
* API credentials.
* Passwords.
* Private keys.
* Environment secrets.
* Real processing logs.
* Virtual environments.
* Cache files.
* Unnecessary build artifacts.
* Git history.
* Unrelated workspace files.

Perform a final secret scan and sensitive-data scan of the exact submission folder.
Document the applicable licences of third-party libraries and bundled components.
Do not select or apply a project ownership licence without developer approval.
Do not push to GitHub, publish publicly, accept declarations or submit to ICAI without my explicit authorisation.
22. DEVELOPMENT EXECUTION PRIORITY
The capstone must be ready today.
Follow this sequence:
Phase 1: Establish project architecture, database and desktop application shell.
Phase 2: Implement working Document Audit Module.
Phase 3: Implement working Intelligent Organisation Module.
Phase 4: Implement working Continuous Monitoring Module.
Phase 5: Implement local classification, correction workflow and demonstration dataset.
Phase 6: Implement dashboards, exception handling and essential reports.
Phase 7: Implement backup and restore and complete security testing.
Phase 8: Run automated tests and smoke tests.
Phase 9: Prepare documentation and demonstration script.
Phase 10: Build executable where possible and prepare sanitised submission ZIP.
Do not spend excessive time implementing advanced animations, enterprise authentication, sophisticated branding or optional future-scope functionality.
If time is insufficient, preserve the three working core modules and document incomplete secondary features honestly.
Do not replace working functionality with mock interfaces.
Do not generate misleading test results or simulated successful execution.
23. FINAL RELEASE REPORT
Before declaring the project ready, present:

* Project completion status.
* Status of all three core modules.
* Screenshot or actual GUI verification status.
* Local AI implementation status.
* OCR dependency status.
* Automated test results.
* Smoke test results.
* Failed and skipped tests.
* Known limitations.
* Security and sensitive-data scan results.
* Source code location.
* Executable location, if built.
* Documentation folder location.
* Submission ZIP location and size.
* Installation and demonstration instructions.
* Outstanding actions requiring user approval.

Do not stop after creating a project plan. Implement the application, run the available tests, generate the documentation and prepare the submission package.
Begin by examining the current workspace, identifying the development environment and creating a concise execution plan. Then proceed with implementation.
~~~~
