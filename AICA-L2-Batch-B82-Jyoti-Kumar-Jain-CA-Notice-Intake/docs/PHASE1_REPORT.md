# Phase 1 report: Core

15-12-2026 · Status: built and tested, waiting for your approval before Phase 2.

## What works

| Area | What you can do |
|---|---|
| Login | Username and password (min 12 characters, Argon2). Lockout after 5 failures for 15 minutes; admin can unlock. Idle timeout 30 min, absolute 10 h. Login history screen. |
| Roles | Partner, Senior, Junior. Admin is a flag on a partner. Admin can switch any of 24 powers on or off per user. Everyone can download within what they can see. Seniors can be flagged as notice verifiers. |
| Visibility | All partners see all groups (default for new partners). Others see by group or assessee grant, or by being on a task. Restricted cases: only the accountable partner and listed users. Substitutes get their principal's view for the date range (optionally one group). |
| Audit log | Every create, edit, delete, status change, allotment, upload, download, restricted-case view, login, logout and failed login. Append-only: the database itself refuses UPDATE, DELETE and TRUNCATE. Rows are hash-chained; `verify_audit_chain` detects tampering. |
| Masters | Groups, Assessees (with father's name, aliases, historical names, emails, several groups with one primary), Proceeding types (with Case ID prefix), Sections (Act 1961 and 2025, effective dates, contents left to you), Authorities, Task types, Priorities, Document types, Holidays, Workflow states and transitions, Task templates (buffer 3–7 days). Partners and staff are the user screens. |
| Bulk upload | Excel template per master. Assessee template columns are exactly Group, Name, Father Name, PAN, Status. Preview marks valid, new-group notes, duplicates and errors; nothing is saved until you confirm; error report downloads as Excel. PAN format and PAN-vs-status checked. |
| Cases | Case ID like `148IT 101` (prefix from the proceeding type, running number from 101 per prefix). AY, tax year, block period or search date as the proceeding needs. Several cases per assessee-year. |
| Notices | Manual entry with Act, section, DIN, notice / service / receipt dates, stated deadline, hearing, authority, demand and penalty (Decimal, Indian grouping). A revised notice, corrigendum or adjournment is a new notice linked to the earlier one. Option to create suggested tasks from the templates. |
| Tasks | All fields from the spec: accountable partner and current owner kept separate, senior, junior, reviewer, statutory vs internal deadline, estimated and actual hours, pending information, dependency, subtasks, completion evidence (stored write-once with SHA-256), full change history. |
| Workflow | The default 12-step flow plus rejection (with reason), reopening (partner, with reason), adjournment requested / granted, partial compliance, revised submission, escalation, pending department / client. Steps are limited by role. |
| Deadline rules | Dates from a notice are suggestions. A partner confirms the statutory limitation. An adjournment request does not move the deadline; only an approved adjournment does. Internal deadline = deadline minus buffer, moved earlier off Sundays and holidays; nothing is ever extended automatically. |
| Closure rules | A compliance task cannot close from Draft Prepared or anything short of an uploaded acknowledgement, unless a partner closes it with a written reason. A blocked task cannot reach Draft Prepared. A parent cannot close while subtasks are open. One open task per notice and task type (database constraint). |
| Dashboards | Office, partner and "my tasks" views. Tiles: overdue, due today, due in 7 days, unassigned, pending senior review, pending partner review, pending client information, pending department, limitation to confirm. Each tile drills down to the task list. Filters for group, partner, staff, proceeding, AY. Charts by status, by partner and an 8-week overdue trend. Status always shown as colour plus text. |

## Added 16-12-2026: extra client details

Assessee now also stores Computax code, AO code, mobile, residential status, TAN, GSTIN, CIN, partnership firm(s) and partners / directors. Business name is kept as a "Business name" alias and up to two emails per client from Excel (more can be added on screen), so notice matching and the client-email gate can use them. The assessee Excel template keeps your five columns first; the new columns are optional, so a five-column file still imports. A bad TAN, GSTIN, CIN or email is left blank with a note and the client is still imported. `scripts/computax_to_assessee_xlsx.py` turns the Computax "Column wise master report" into the import file. Migration `masters 0003`.

## Migrations

`accounts 0001–0002`, `audit 0001` and `0002` (append-only trigger), `masters 0001` and `0002` (default workflow), `cases 0001`, `tasks 0001`. `makemigrations --check` reports no pending changes.

## Tests

75 tests, all passing on Python 3.12 and 3.13 with PostgreSQL 16 (synthetic data only). They cover lockout, timeouts, per-user powers, the audit trigger and hash chain, bulk-upload classification and commit, Case ID numbering, every visibility rule, restricted cases, substitutes, every workflow and closure rule, adjournment and limitation handling, duplicate-task prevention, evidence upload and download permissions, dashboard counts, Indian number and date formats, and that no page loads anything from a CDN.

## How to run

See `README.md`: install Python 3.12 and PostgreSQL 16, `pip install -r requirements.txt`, `migrate`, `create_admin`, optionally `seed_demo`, then `runserver`.

## Limitations and notes

1. Built and tested on Linux. The code avoids anything Windows-unfriendly, but it has not yet been run on your Windows 11 PC.
2. Screens were checked by automated page loads for every demo user. Nobody has clicked through them in a browser yet.
3. Phase 1 runs with Django's `runserver` for trial use. HTTPS on the server IP, Waitress as a Windows service, and backups are Phase 6.
4. Task evidence is kept in a protected folder (`CA_EVIDENCE_ROOT`). The full document vault arrives in Phase 2.
5. Users (partners and staff) are added on the Users screen, not through Excel, so that passwords are never in a spreadsheet.
6. Workflow states and transitions can be edited on the masters screens. There is no visual editor.
7. The overdue trend is rebuilt from deadlines and closing dates. It is not a stored daily snapshot.
8. Internal deadlines skip Sundays and holidays only, so Saturday counts as a working day until you say otherwise.

## Still open from your answers (not needed for Phase 1)

- Which PC stays on all day, and where the vault and backups go (Phase 2 and 6).
- Whether Saturday is a working day for the 08:30 email and buffers (Phase 4).
- Sender domains for the e-filing portal and e-proceedings will be entered on the setup screen (Phase 2–3).
- **Client emails in the notice gate:** you asked to allow client addresses. Clients also send working papers, so in Phase 2–3 client mail will pass the gate only for files the rules recognise as a notice (DIN, "notice under section" and so on). Anything else from a client is stopped with only its name and hash kept, and nothing from a client goes to Gemini unless the rules have first identified it as a notice.
