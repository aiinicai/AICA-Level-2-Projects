---
title: DocVault AI – Testing Report
subtitle: Automated, smoke and GUI test evidence · Version 1.0.0
author: CA Saurabh Subhash Desai
date: Test execution 2026-12-18 15:45:24 (local time of test run)
---

# 1. Summary

The automated suite was executed with `pytest -q --junitxml=docs/test_results.xml` on 2026-12-18. Every row below is taken from that JUnit file; no result was entered by hand.

| Total | Passed | Failed | Errors | Skipped | Pending |
|---|---|---|---|---|---|
| 67 | 67 | 0 | 0 | 0 | 0 |

# 2. Test environment

| Item | Value |
|---|---|
| Operating system | Windows 10 (10.0.19045), AMD64 |
| Python | 3.15.2 |
| SQLite | 3.53.4 |
| PySide6 / Qt | 6.12.1 |
| scikit-learn | 1.10.0 |
| Test runner | pytest 9.2.0; GUI tests on the Qt 'offscreen' platform |
| OCR | Tesseract 5.5.3 installed locally (auto-detected) |
| Network | Not required; T-SEC-02 runs with socket creation disabled |

# 3. Automated test results

Expected result = the behaviour stated in the test's specification (its docstring); the test asserts it. Test date for every row: 2026-12-18. Evidence = the test function in `tests/` and its entry in `docs/test_results.xml`.

| Test ID | Description / expected result | Actual result | Status | Evidence |
|---|---|---|---|---|
| T-SCAN-01 | Recursive scan finds files in all sub-folders. | Behaved as expected; all assertions passed (0.03 s) | **PASSED** | `test_scanner_hashing.py::test_recursive_scanning` |
| T-SCAN-02 | Include-subfolders off scans only the top level. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_non_recursive_scanning` |
| T-SCAN-03 | Hidden, dot and temporary/incomplete-download files are excluded by default. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_hidden_and_temp_files_excluded` |
| T-SCAN-04 | Excluded extensions, folder names and paths are honoured; extension filter works. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_excluded_extensions_folders_paths` |
| T-SCAN-05 | Windows junctions are reported and never followed. | Behaved as expected; all assertions passed (0.09 s) | **PASSED** | `test_scanner_hashing.py::test_junction_not_followed` |
| T-SCAN-06 | Symbolic links are reported and never followed (skipped if OS denies symlink creation). | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_symlink_not_followed` |
| T-SCAN-07 | Empty folders are identified. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_empty_folder_detection` |
| T-HASH-01 | SHA-256 matches hashlib for a known payload. | Behaved as expected; all assertions passed (0.04 s) | **PASSED** | `test_scanner_hashing.py::test_sha256` |
| T-HASH-02 | Stability check fails while a file is being written and passes once it is static. | Behaved as expected; all assertions passed (1.01 s) | **PASSED** | `test_scanner_hashing.py::test_file_stability_check` |
| T-NEG-01 | A folder that raises PermissionError is recorded as an error and scanning continues. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_permission_denied_folder` |
| T-NEG-02 | Missing folders and system folders are rejected with clear messages. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_scanner_hashing.py::test_missing_folder_validation` |
| T-NEG-03 | Destination inside source (recursive copy into itself) is rejected. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_scanner_hashing.py::test_destination_inside_source_rejected` |
| T-NEG-04 | A file changing while being hashed is detected. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_scanner_hashing.py::test_modified_during_processing` |
| T-NEG-05 | Corrupt, empty, unsupported and password-protected documents are reported, not crashed on. | Behaved as expected; all assertions passed (0.12 s) | **PASSED** | `test_audit_extraction.py::test_invalid_corrupt_and_protected_documents` |
| T-NEG-06 | A locked/permission-denied file is recorded as an exception and the audit continues. | Behaved as expected; all assertions passed (0.41 s) | **PASSED** | `test_audit_extraction.py::test_locked_file_is_reported` |
| T-NEG-07 | Locked files fail gracefully; a source changed after planning is not copied. | Behaved as expected; all assertions passed (3.60 s) | **PASSED** | `test_organiser.py::test_locked_source_and_changed_source` |
| T-NEG-08 | A destination file appearing after preview is not overwritten (unique name used at execution). | Behaved as expected; all assertions passed (3.00 s) | **PASSED** | `test_organiser.py::test_destination_conflict_at_execution` |
| T-AUD-01 | Audit Mode does not create, modify, rename or delete any source file or folder. | Behaved as expected; all assertions passed (4.91 s) | **PASSED** | `test_audit_extraction.py::test_audit_is_read_only` |
| T-AUD-02 | Audit identifies duplicates, empty/corrupt/protected/unsupported files, naming and period issues. | Behaved as expected; all assertions passed (1.61 s) | **PASSED** | `test_audit_extraction.py::test_audit_findings_on_demo` |
| T-AUD-03 | Same filename with different content is NOT a duplicate; different names with same content are. | Behaved as expected; all assertions passed (0.25 s) | **PASSED** | `test_audit_extraction.py::test_duplicate_detection_uses_content_not_names` |
| T-AUD-04 | Re-audit flags files modified since the baseline and files no longer present. | Behaved as expected; all assertions passed (0.32 s) | **PASSED** | `test_audit_extraction.py::test_reaudit_detects_modification_and_missing` |
| T-AUD-05 | An audit can be cancelled and is recorded as cancelled. | Behaved as expected; all assertions passed (0.39 s) | **PASSED** | `test_audit_extraction.py::test_audit_cancellation` |
| T-EXT-01 | Text is extracted from PDF, DOCX, XLSX, CSV and TXT. | Behaved as expected; all assertions passed (0.27 s) | **PASSED** | `test_audit_extraction.py::test_text_extraction_formats` |
| T-META-01 | PAN/TAN/GSTIN format validation including the GSTIN check character. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_audit_extraction.py::test_identifier_validation` |
| T-META-02 | FY derived from explicit text, AY, return period or date (Apr–Mar); ambiguity flagged. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_audit_extraction.py::test_financial_year_rules` |
| T-META-03 | Client master matching by identifier and alias; references and notice sections extracted. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_audit_extraction.py::test_client_matching_and_reference` |
| T-CLS-01 | A baseline model trained on synthetic data is active with recorded, non-fabricated metrics. | Behaved as expected; all assertions passed (0.10 s) | **PASSED** | `test_classifier.py::test_baseline_model_active` |
| T-CLS-02 | Rule layer and model are distinguished; agreement → rule+ml, model-only → ml. | Behaved as expected; all assertions passed (0.10 s) | **PASSED** | `test_classifier.py::test_rule_and_ml_classification` |
| T-CLS-03 | Low model scores and empty text are routed to manual review. | Behaved as expected; all assertions passed (0.11 s) | **PASSED** | `test_classifier.py::test_low_confidence_routed_to_review` |
| T-CLS-04 | A user correction is stored with history and a labelled training sample, and survives re-audit. | Behaved as expected; all assertions passed (0.33 s) | **PASSED** | `test_classifier.py::test_correction_persistence_and_learning_register` |
| T-CLS-05 | Retraining creates a candidate evaluated against the active model; activation needs approval; rollback works. | Behaved as expected; all assertions passed (0.87 s) | **PASSED** | `test_classifier.py::test_retrain_requires_approval_and_rollback` |
| T-CLS-06 | With too little data, metrics are explicitly 'not evaluated' rather than fabricated. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_classifier.py::test_insufficient_data_reported_honestly` |
| T-CLS-07 | Model files are JSON weights validated before use; malformed/tampered files are rejected. | Behaved as expected; all assertions passed (0.23 s) | **PASSED** | `test_classifier.py::test_model_json_validation_rejects_tampering` |
| T-ORG-01 | Windows reserved characters, reserved device names and length limits are handled. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_organiser.py::test_filename_sanitisation` |
| T-ORG-02 | Hierarchy options Aâ€“C and custom D; unsupported custom fields rejected. | Behaved as expected; all assertions passed (0.00 s) | **PASSED** | `test_organiser.py::test_folder_hierarchy_generation` |
| T-ORG-03 | Preview writes no files; unknown metadata uses explicit placeholders (never invented). | Behaved as expected; all assertions passed (1.25 s) | **PASSED** | `test_organiser.py::test_preview_changes_nothing_and_uses_placeholders` |
| T-ORG-04 | Copy Mode preserves originals and verifies every destination hash. | Behaved as expected; all assertions passed (4.07 s) | **PASSED** | `test_organiser.py::test_safe_copy_with_hash_verification` |
| T-ORG-05 | Duplicates are left/excluded/sent to review folder â€“ never deleted. | Behaved as expected; all assertions passed (5.14 s) | **PASSED** | `test_organiser.py::test_duplicate_policies` |
| T-ORG-06 | An existing different file at the destination is never overwritten; identical file is skipped. | Behaved as expected; all assertions passed (4.02 s) | **PASSED** | `test_organiser.py::test_conflict_handling_never_overwrites` |
| T-ORG-07 | Manual corrections are sanitised, kept inside the destination and checked for conflicts. | Behaved as expected; all assertions passed (3.93 s) | **PASSED** | `test_organiser.py::test_manual_correction_of_preview` |
| T-ORG-08 | Undo removes only verified, unmodified copies; a modified copy stops undo for human review. | Behaved as expected; all assertions passed (4.04 s) | **PASSED** | `test_organiser.py::test_undo_and_undo_conflict` |
| T-ORG-09 | Move Mode needs explicit confirmation, removes the source only after verification, and undo restores it. | Behaved as expected; all assertions passed (0.38 s) | **PASSED** | `test_organiser.py::test_move_mode_requires_confirmation_and_verification` |
| T-MON-01 | Baseline is established at start; a new file is detected, hashed, classified and registered. | Behaved as expected; all assertions passed (3.19 s) | **PASSED** | `test_monitor.py::test_baseline_and_new_file_detection` |
| T-MON-02 | Modification preserves the previous hash, adds a version and raises an alert. | Behaved as expected; all assertions passed (3.40 s) | **PASSED** | `test_monitor.py::test_modification_detected_with_previous_hash` |
| T-MON-03 | Rapid consecutive writes to one file produce a single modification event (debounce/coalesce). | Behaved as expected; all assertions passed (5.19 s) | **PASSED** | `test_monitor.py::test_event_deduplication` |
| T-MON-04 | Rename preserves document identity; deletion is recorded without being labelled unauthorised. | Behaved as expected; all assertions passed (4.39 s) | **PASSED** | `test_monitor.py::test_rename_and_delete` |
| T-MON-05 | Duplicate additions are alerted; temp files and destination folders are excluded (no loops). | Behaved as expected; all assertions passed (5.47 s) | **PASSED** | `test_monitor.py::test_duplicate_addition_and_exclusions` |
| T-MON-06 | Changes made while monitoring was stopped are found by start-up reconciliation. | Behaved as expected; all assertions passed (2.26 s) | **PASSED** | `test_monitor.py::test_reconciliation_detects_offline_changes` |
| T-MON-07 | Pause/resume works; an unavailable folder is recorded as disconnected and reconnects. | Behaved as expected; all assertions passed (4.42 s) | **PASSED** | `test_monitor.py::test_pause_resume_and_unavailable_folder` |
| T-BAK-01 | Encrypted backup is created (never overwriting) and verifies structure, hashes and DB integrity. | Behaved as expected; all assertions passed (0.67 s) | **PASSED** | `test_backup_reports_db.py::test_backup_create_and_verify` |
| T-BAK-02 | Wrong password and tampered archives are rejected (authenticated encryption). | Behaved as expected; all assertions passed (0.54 s) | **PASSED** | `test_backup_reports_db.py::test_invalid_backup_password_and_tampering` |
| T-BAK-03 | Archives containing unexpected/unsafe paths are refused before restore. | Behaved as expected; all assertions passed (0.18 s) | **PASSED** | `test_backup_reports_db.py::test_unsafe_archive_rejected` |
| T-BAK-04 | Restore returns the database to the backup state, after creating a pre-restore recovery backup. | Behaved as expected; all assertions passed (0.86 s) | **PASSED** | `test_backup_reports_db.py::test_restore_behaviour` |
| T-BAK-05 | Backup reminder: overdue when never backed up and data changed; not overdue right after backup. | Behaved as expected; all assertions passed (0.93 s) | **PASSED** | `test_backup_reports_db.py::test_backup_reminder_logic` |
| T-REP-01 | Every report exports to PDF, Excel and CSV; PDF has page numbering and limitations. | Behaved as expected; all assertions passed (1.52 s) | **PASSED** | `test_backup_reports_db.py::test_all_reports_export` |
| T-REP-02 | Untrusted file names starting with = + - @ are neutralised in CSV and Excel exports. | Behaved as expected; all assertions passed (0.33 s) | **PASSED** | `test_backup_reports_db.py::test_formula_injection_protection` |
| T-DB-01 | Schema is versioned, migration is idempotent, foreign keys are enforced and data persists. | Behaved as expected; all assertions passed (0.11 s) | **PASSED** | `test_backup_reports_db.py::test_database_persistence_and_migrations` |
| T-DB-02 | Activity log rejects UPDATE/DELETE; direct tampering is detected by hash-chain verification. | Behaved as expected; all assertions passed (0.21 s) | **PASSED** | `test_backup_reports_db.py::test_activity_log_append_only_and_tamper_evident` |
| T-SEC-01 | PAN/GSTIN values are masked in activity log details. | Behaved as expected; all assertions passed (0.15 s) | **PASSED** | `test_backup_reports_db.py::test_identifiers_masked_in_logs` |
| T-SEC-02 | Demo generation, audit, classification, organisation, reports and backup work with networking disabled. | Behaved as expected; all assertions passed (4.40 s) | **PASSED** | `test_backup_reports_db.py::test_no_network_required` |
| T-SEC-03 | Application source imports no HTTP client or cloud AI SDK. | Behaved as expected; all assertions passed (0.01 s) | **PASSED** | `test_backup_reports_db.py::test_source_has_no_network_or_cloud_ai_clients` |
| T-DASH-01 | Dashboard statistics equal direct database counts. | Behaved as expected; all assertions passed (0.22 s) | **PASSED** | `test_backup_reports_db.py::test_dashboard_reflects_stored_records` |
| T-DEMO-01 | Demo data is watermarked, sandboxed, and reset/simulation refuse non-sample folders. | Behaved as expected; all assertions passed (1.02 s) | **PASSED** | `test_backup_reports_db.py::test_demo_generation_and_sandbox` |
| T-GUI-01 | Main window opens; all ten screens load and refresh from the database without errors. | Behaved as expected; all assertions passed (5.33 s) | **PASSED** | `test_gui_smoke.py::test_main_window_all_pages` |
| T-GUI-02 | Organise screen generates a preview into the grid; execute stays disabled until a plan exists. | Behaved as expected; all assertions passed (4.23 s) | **PASSED** | `test_gui_smoke.py::test_organise_preview_through_gui` |
| T-GUI-03 | Continuous Monitor screen starts and stops monitoring and shows live events. | Behaved as expected; all assertions passed (8.06 s) | **PASSED** | `test_gui_smoke.py::test_monitor_page_start_stop` |
| T-PKG-01 | The built-in --self-test (crypto provider, backup encryption, sample generation, FTS5, watchdog, demo → audit → plan → reports) passes. | Behaved as expected; all assertions passed (3.03 s) | **PASSED** | `test_selftest.py::test_self_test_passes_from_source` |

# 4. Smoke tests of each primary module (actually executed)

| ID | Module | Procedure | Actual result | Status |
|---|---|---|---|---|
| S-01 | Audit | Core smoke script: demo data generated, `run_audit` with full-text indexing | 35 files audited in 0.8 s; 3 duplicates; 28 findings; OCR read `scan0001.png` and it was classified as Tax invoice | PASSED |
| S-02 | Organisation | Build plan → approve → execute → undo on the demo audit | 32 completed, 0 failed, all hash-verified; undo: 32 undone, no conflict | PASSED |
| S-03 | Monitoring | `scripts/generate_samples.py`: register folder, baseline, simulate changes, reconcile | new 1, modified 1, renamed 1, unchanged 33 | PASSED |
| S-04 | Reports | Export all 13 report types × PDF/XLSX/CSV | 39 files written | PASSED |
| S-05 | Backup | Create encrypted backup, verify with correct password | Created and verified (structure, hashes, integrity, models) | PASSED |
| S-06 | GUI (native Windows platform) | `scripts/capture_screenshots.py` drives the real MainWindow: demo → audit worker → organise preview and execution → monitoring with live watchdog events → correction → candidate training → backup | All steps completed; 15 screenshots in `docs/screenshots/` | PASSED |
| S-07 | Packaged EXE – launch | PyInstaller one-folder build (`DocVaultAI.spec`) started with an empty data folder | Build succeeded (about 221 MB); main window shown, database created, baseline model v1 trained | PASSED |
| S-08 | Packaged EXE – self-test | `DocVaultAI.exe --self-test report.json` (frozen build) | All 6 checks passed: pypdf AES provider, AES-256-GCM backup round trip, sample generation, SQLite FTS5, watchdog observer, demo → audit → plan → PDF/XLSX reports | PASSED |

# 5. Acceptance criteria verification

| Criterion | Verified by | Result |
|---|---|---|
| Audit Mode does not modify source documents | T-AUD-01 (before/after snapshot of names, sizes, mtimes, hashes) | Verified |
| Organisation preserves originals by default | T-ORG-04, S-02 | Verified |
| Continuous Monitor detects sample changes | T-MON-01..07, S-03, S-06 | Verified |
| No external network API is required | T-SEC-02 (sockets disabled), T-SEC-03 (source import scan) | Verified |
| Runs without commercial credentials | All tests and smoke runs used no keys or accounts | Verified |
| Demonstration Mode works with synthetic data | T-DEMO-01, S-06 | Verified |
| Dashboard reflects stored records | T-DASH-01 | Verified |

# 6. Known failures

None in the final run.

Defects found by tests during development and fixed before the final run: a conflicting-date rule that produced false positives on reports dated after year end; 8.3 short-path normalisation of the data folder; disabled buttons without explanatory tooltips (found by T-GUI-01); two test-expectation errors. Packaging defect found during manual use of the first EXE build: Demonstration Mode failed with 'DependencyError' because `python3t.dll` (Python 3.15 stable-ABI forwarder needed by cryptography's `_rust.pyd`) was not bundled - which also broke encrypted backups in the EXE. Fixed in `DocVaultAI.spec`; the built-in self-test (T-PKG-01 from source, S-08 in the EXE) now guards against this class of defect.

# 7. Tests not performed / environment limitations

* Python 3.11 and 3.12 were not tested; only Python 3.15.2 was available on the development machine.
* Windows 11, other screen scalings and non-English Windows locales were not tested.
* The pytest suite runs against source code. The packaged EXE was verified by launch (S-07) and the built-in self-test (S-08); its GUI was not driven by an automated test.
* GUI tests are smoke tests (offscreen platform) plus one native end-to-end run; no pixel-level or accessibility testing was performed.
* No load test on very large repositories (above 100,000 files) and no long-duration (multi-day) monitoring test.
* Network-share behaviour (delayed or lost change notifications) was not tested; reconciliation is the designed safety net.
* Classifier accuracy on real client documents has not been measured; metrics are on synthetic data.

# 8. How to reproduce

```
.venv\Scripts\python -m pytest -q --junitxml=docs\test_results.xml
.venv\Scripts\python scripts\generate_samples.py
.venv\Scripts\python scripts\capture_screenshots.py
build.bat
dist\DocVaultAI\DocVaultAI.exe --self-test selftest.json
```
