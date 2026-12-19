# Final Release Report – DocVault AI 1.0.0

Prepared 18 Dec 2026 from actual execution on the development machine (Windows 10 Pro 19045, Python 3.15.2).

**Public-package revision (19 Dec 2026):** removed custom project licence and private submission identifiers; preserved application code, sample data and test evidence. Tests were not rerun for this documentation and packaging revision.

## 1. Project completion status

**Complete for submission, pending the participant's own actions** (see section 16). All three core modules, local
AI with learning, reports, backup and restore, Demonstration Mode, tests, documentation, the executable and the
submission package are done.

## 2. Status of the three core modules

| Module | Status | Evidence |
|---|---|---|
| A – Document Audit (read-only) | Working | T-AUD-01..05, T-EXT-01, T-META-01..03; S-01; GUI run (screenshot 02) |
| B – Intelligent Organisation | Working | T-ORG-01..09, T-NEG-07/08; S-02 (32 copied and verified, undo of 32 with no conflict); GUI run (screenshots 03, 04) |
| C – Continuous Monitoring | Working while the application runs | T-MON-01..07; S-03; live watchdog events in the GUI run (screenshots 05, 06) |

## 3. Screenshot / GUI verification status

* 15 screenshots were captured from the real GUI on the native Windows platform by `scripts/capture_screenshots.py`,
  which drives the full demonstration workflow (`docs/screenshots/`).
* GUI smoke tests T-GUI-01..03 passed on the offscreen platform.
* The packaged EXE was launched (main window shown) and was also used manually. That manual use revealed the
  packaging defect described in section 7, which has since been fixed.

## 4. Local AI implementation status

* Rules plus a TF-IDF / logistic-regression model, trained locally with scikit-learn. Models are stored as validated
  JSON, with no pickle.
* Baseline v1 is trained on 720 synthetic samples. Its held-out accuracy of 1.000 is measured on synthetic data, so
  real-world accuracy is not measured.
* Corrections become samples. Retraining is manual, the candidate is compared with the active model on the same
  split, activation needs approval, and rollback works (T-CLS-01..07).
* No external AI service is used at runtime.

## 5. OCR dependency status

Tesseract 5.5.3 is installed locally and auto-detected. In the demonstration, `scan0001.png` was OCR-read and
classified as a Tax invoice. OCR is optional: without Tesseract, images are inventoried and reported as *OCR
unavailable*.

## 6. Automated test results

`pytest -q --junitxml=docs/test_results.xml`: **67 passed, 0 failed, 0 errors, 0 skipped, 0 pending** (8 test
modules, about 100 s). Details are in `docs/TESTING_REPORT.pdf`.

## 7. Smoke test results

| ID | Result |
|---|---|
| S-01 Audit | 35 files in 0.8 s, 3 duplicates, 28 findings |
| S-02 Organisation | 32 completed / 0 failed, all hash-verified; undo 32 / 0 conflicts |
| S-03 Monitoring | new 1, modified 1, renamed 1, unchanged 33 |
| S-04 Reports | 13 types × 3 formats = 39 files |
| S-05 Backup | created and verified; wrong password rejected (T-BAK-02) |
| S-06 Native GUI end-to-end | all steps completed |
| S-07 EXE launch | main window shown, database created, model v1 trained |
| S-08 EXE `--self-test` | 6/6 checks passed in the frozen build |

**Defect found and fixed during release.** In the first EXE build, Demonstration Mode failed with `DependencyError`.
cryptography's `_rust.pyd` depends on `python3t.dll`, which Python 3.15 keeps in `abi3t-compat\` and which
PyInstaller did not collect, so encrypted backups also failed in that build. The DLL is now bundled by
`DocVaultAI.spec`, and the new built-in self-test (T-PKG-01 from source, S-08 in the EXE) verifies it.

## 8. Failed and skipped tests

None in the final run. Tests not performed: Python 3.11/3.12, Windows 11, very large repositories, multi-day
monitoring, network-share notification behaviour, and classifier accuracy on real documents.

## 9. Known limitations

* Monitoring runs only while the application runs.
* The SQLite database is not encrypted at rest. The activity log is tamper-evident, not tamper-proof.
* Classifier scores are uncalibrated, and the training data is synthetic.
* Identifier checks are format-only, and OCR is English only.
* The executable is unsigned. Testing covered only Python 3.15.2 on Windows 10.

Full list: `docs/LIMITATIONS_AND_FUTURE_SCOPE.md`.

## 10. Security and sensitive-data scan results

`scripts/make_submission.py` scanned the exact submission folder, 214 files, all scanned as text, including text
extracted from PDF, DOCX and XLSX and image metadata. It checked for private keys, cloud and API tokens,
hard-coded passwords, e-mail addresses, Indian mobile numbers, user-profile paths, PAN-format identifiers not
beginning `ZZZ`, and a private list of terms kept outside the package: the developer's e-mail, Windows account and
computer name.

**Result: 0 findings.**

Earlier false positives were reviewed and handled precisely: digit runs inside SHA-256 hashes, the `AAAAA9999A`
format example, and the documented test passwords.

* Not included: `.venv`, caches, build output, runtime databases, logs, backups and Git history (no Git repository
  exists).
* Sample outputs and screenshots were produced from a neutral data folder, with the Windows account shown as
  `DEMO-PC\demo.user`. The JUnit hostname was replaced with `DEMO-PC`.
* Screenshots were checked visually. Image pixels cannot be text-scanned.

## 11. Locations

| Item | Location |
|---|---|
| Source code (development) | `D:\AICA-Capstone\DocVault-AI\src\docvault` |
| Executable | `D:\AICA-Capstone\DocVault-AI\dist\DocVaultAI\DocVaultAI.exe` (one-folder, about 221 MB) |
| Documentation | `D:\AICA-Capstone\DocVault-AI\docs` |
| Clean submission folder | `D:\AICA-Capstone\Saurabh-Desai-DocVault-AI` |
| Submission ZIP | `D:\AICA-Capstone\Saurabh-Desai-DocVault-AI.zip` (earlier development archive; superseded by revised public source package) |
| Executable ZIP (separate) | `D:\AICA-Capstone\Saurabh-Desai-DocVault-AI-win64-exe.zip` (99.23 MB) |

## 12. Installation and demonstration

* **From source:** `setup.bat`, then `run.bat`.
* **Executable:** extract the EXE ZIP and run `DocVaultAI.exe`. Optionally run `DocVaultAI.exe --self-test
  report.json` first.
* **Demonstration:** Dashboard → Demonstration Mode… → Generate / Reset Sample Data, then follow
  `docs/DEMONSTRATION_VIDEO_SCRIPT.md`.

## 13. Outstanding actions requiring the participant's approval or action

1. The custom project licence has been removed from the public source ZIP. Third-party licence notices and texts remain included. Review the applicable ICAI submission and repository terms before accepting them. The earlier separate EXE ZIP is not part of this revised source package.
2. Complete membership number, batch number, e-mail, phone and GitHub URL privately in the ICAI form. The public form template contains placeholders and the demonstration video URL.
3. Demonstration video: recorded and uploaded by the participant (9:59, longer than the 5–7 minutes in the brief).
4. Create the GitHub repository and push the submission folder. Not done; this requires your authorisation.
5. Accept the ICAI declarations and submit the form. Not done.
6. Delete `build\exe_test_home` in the development folder when no longer needed. It holds the database from the
   manual EXE test, which audited real folders. It is excluded from the submission package.
