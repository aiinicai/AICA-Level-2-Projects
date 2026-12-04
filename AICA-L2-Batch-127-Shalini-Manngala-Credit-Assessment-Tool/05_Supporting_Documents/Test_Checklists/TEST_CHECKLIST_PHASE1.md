# Phase 1 test checklist

Tick each line. If something fails, note the exact message / what you clicked and send it to me.
Log file for technical errors: `%LOCALAPPDATA%\InnovativeCreditAssessmentTool\logs\app.log`.

## A. Automatic tests
- [ ] Double-click `run_tests.bat`. Expected: **52 passed** (49 logic/installer tests + 3 screen tests) and no failures.
      (If the UI tests show "skipped", PyQt6 is not installed in the environment.)

## B. First start (use a test database - you can delete it afterwards)
- [ ] (Only if you skipped `setup_windows.bat`) `run.bat` should offer to install the missing libraries. Choose Yes; it installs once and starts. Next start: no question asked.
- [ ] Double-click `run.bat`. A window asks you to **create the administrator account**.
- [ ] Mismatched passwords -> red message "The two passwords do not match."
- [ ] Short/weak password (e.g. `abc`) -> red message explaining the rule.
- [ ] Valid details -> login screen appears. Wrong password -> "Incorrect username or password."
- [ ] Correct login -> main window opens with the blue left menu: Dashboard, Customer Master, Audit Trail.

## C. Customers
- [ ] Customer Master -> **Add customer**. Save with the name empty -> a list of problems is shown, nothing saved.
- [ ] Enter name, type, country, industry. Add a director, two shareholders (60 + 40), one related party. Save.
- [ ] Customer appears in the list with code **CUST-0001**.
- [ ] Add a second customer with shareholders 70 + 40 -> blocked ("more than 100%").
- [ ] Add a customer with the same registration number -> blocked.
- [ ] Type part of a name in the search box -> list filters instantly. Try the Industry and Status filters.
- [ ] Click a column heading -> sorts.
- [ ] Double-click a customer -> edit; change trading name; save; reopen -> change is kept, directors still there.
- [ ] **Deactivate selected** -> confirmation -> customer disappears from "Active", appears under "Inactive".
      **Reactivate selected** brings it back. (There is intentionally no delete.)

## D. Dashboard and Audit
- [ ] Dashboard cards show correct customer counts and the industry table matches.
- [ ] Audit Trail lists logins, customer created / updated / deactivated, with your user name and time.
- [ ] Sign out -> back to the login screen. Closing the window ends the program.

## E. Data safety
- [ ] Close the program, start again -> customers are still there.
- [ ] Data folder exists: `%LOCALAPPDATA%\InnovativeCreditAssessmentTool` (database, documents, backups, logs).

## F. Packaged EXE (optional now, required at the end)
- [ ] Double-click `build_exe.bat` (takes a few minutes). Run `dist\InnovativeCreditAssessmentTool.exe`.
- [ ] It starts without any installation message and shows the same data as the Python version.
