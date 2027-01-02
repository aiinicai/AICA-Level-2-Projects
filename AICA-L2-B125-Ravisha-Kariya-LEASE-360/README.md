# LEASE 360

**Ravisha Kariya | AICA Level 2 | Batch B125**

LEASE 360 is an offline Python application for working through lease accounting under Ind AS 116. It links a company register to monthly schedules, journal previews and comparative disclosure drafts. The included demonstration uses 50 leases and three practice agreements. The presentation also describes the larger 800-lease exercise and the manual review workflow.

## Run the Python application

[Read the discount rate and IBR upload guide](Practice/README.md)

Run LEASE360.py with the adjacent ocr folder for offline OCR. Sample files are in Practice. The GitHub project contains the readable source and practice materials. On a Windows x64 development machine with Python and Chrome or Edge, run the following from the project folder in PowerShell. The dependency installation needs package access. Running the app is offline.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe LEASE360.py
~~~

## Five-minute demonstration

1. Start with Portfolio Demo, FY 2026-27, Full year. The demo includes 1,240 historical IBR bands, a Standard training rate and 14 GL mappings.
2. Select Upload Excel and choose the unchanged 50 Leases.xlsx. This specific file has preset sample approvals. The application validates it before saving. Other registers require confirmation.
3. Explore Lease register, ROU assets, Liability bridge, Quarterly MIS and Journals. In Disclosure pack, download Excel with formulas and Editable Word.
4. Create a second company. Select Upload PDF and choose A01, A02 and A03 from Demo PDFs together. Preset decisions apply only to these supplied examples. For other agreements use Document intake and verify the extracted terms.
5. The Motion ON / Motion OFF button displays the current state. Click once to change it.

## Correct an import

- In Lease register choose Delete leases, filter by ID or asset, select one or more rows and confirm with a reason. Select all visible adds the filtered rows to the current selection. Clear selection resets all checks.
- In Upload history select Undo import. Review the date, number of leases and sample IDs. Undo removes all currently linked leases, including later edits, and the related PDF batch when applicable. For an older ungrouped Excel upload, use Delete leases.
- In Manage records choose Company settings. Rename keeps the register. Reset clears leases and uploaded batches while retaining the rates, GL settings and audit history. Delete company creates a safety copy and moves the company to the recycle bin. At least one company must remain.
- Recycle bin restores a complete removal group or an archived company. Resolve duplicate IDs or company names before restoring. When a source was removed separately, restore its batch first. Removing a lease alone retains its source in upload history.
- Audit history records reasons and timestamps. Locked periods and active postings block applicable removals. Reopening a period archives its internal posting snapshot. This does not reverse any external ERP entry. Reconcile any exported entries separately.

## Storage and limitations

Practice data persists under Documents\Lease360Video50RK in the Windows user profile. Safety copies and recycled companies stay there. Rehearsals use Documents\Lease360Rehearsals. Keep databases and private contracts out of Git. Use a single running instance and back up before changes. This offline teaching edition has no user accounts or database encryption. Financial reporting and classifications require professional review. OCR quality depends on language and scan quality.

