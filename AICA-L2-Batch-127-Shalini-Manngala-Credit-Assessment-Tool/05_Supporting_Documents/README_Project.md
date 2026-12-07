# Innovative Credit Assessment Tool

Offline Windows desktop application for corporate credit assessment (Python, PyQt6, SQLite).
Current version: see `CHANGELOG.md`.

## Setup on Windows (one time)
1. Install Python 3.10 - 3.13 from python.org (tick **Add python.exe to PATH**).
2. Double-click `setup_windows.bat`.

## Updating (every phase)
Download the new `ICAT_v....zip`, then double-click `UPDATE.bat` (in `C:\ICAT`, or next to the zip).
It installs, tests, loads test data and starts the application.

## Use
* `run_tests.bat` - runs the automatic tests.
* `run.bat` - starts the application.
* `RESET_PASSWORD.bat` - last-resort password reset for the Python version (shows the users, writes an audit entry). Normally use **Forgot password?** on the Sign in screen.
* `REVIEW_MODE.bat` - starts the program in Review mode: separate data folder, demonstration account and sample portfolio (for reviewers).
* `build_exe.bat` - tests, then builds `dist\InnovativeCreditAssessmentTool.exe` (with icon, user guide inside) and runs the EXE's own self-check.
* `python main.py --selftest` (or `InnovativeCreditAssessmentTool.exe --selftest`) - checks that every feature and report works.

## Where is my data?
`%LOCALAPPDATA%\InnovativeCreditAssessmentTool\` containing `database`, `documents`, `backups`, `logs`.
It is separate from the program, so updating or re-building the program never touches it.

## Documents
* `docs/USER_GUIDE.docx` - the user guide (also opened by the **User guide** button in the program).
* `docs/TEST_CHECKLIST_PHASE1.md` ... `docs/TEST_CHECKLIST_PHASE4.md` - what to test.
* `docs/SCORING_METHOD.md` - every weight, threshold and percentage used in scoring.
* `docs/VERSION_CONTROL.md` - how to save versions and go back.

## Layout
`app/db` database and migrations - `app/logic` business rules and calculations (no UI) -
`app/ui` screens - `tests` automated tests - `main.py` start-up.
