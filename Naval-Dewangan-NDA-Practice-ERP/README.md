# NDA Practice ERP

**Proprietary tool of Naval Dewangan & Associates, Chartered Accountants**

A small practice ERP for a chartered accountancy office. Clients, statutory filings, compliance checks, billing, MIS and letter drafting are in one browser app that runs on the firm's own server.

AICA Level 2 capstone project. Participant and sole maker: **CA Naval Dewangan**.
Batch: **AICA L2B96, Raipur** (online 5 and 6 December 2026, offline 7 to 9 December 2026).

**Video demonstration (7 minutes):** [Watch on Google Drive](https://drive.google.com/drive/folders/1FToJ41NXq1p8Fp3ofsn6OLJhFEvhyoCW?usp=sharing)

All clients, staff, numbers, amounts and the office address are invented. There is no real client data in this folder.

![Dashboard](screenshots/dashboard.jpg)

## The problem

In a typical CA office, client details are in one sheet, tasks are on WhatsApp, due dates are in someone's head and fee bills go out late. Nobody sees, in one place, what is overdue, who is working on it and what has not been billed.

## What it does

| Area | Module | What you get |
|---|---|---|
| Overview | Dashboard | One action list from all modules, team workload, compliance exposure |
| Clients | Client master | PAN and GSTIN validation, Excel import and export, filings and fees per client |
| | Client 360 | Everything about one client, with a health score that explains every mark deducted |
| | Leads | Enquiry to client, with follow-up dates |
| | Documents | Checklists, pending items, ready WhatsApp and email reminders |
| Work | Filing calendar | 17 GST, TDS, income-tax, audit, ROC and payroll items with due dates worked out by rule; list and client grid |
| | Maker-checker | Staff prepare, the proprietor reviews and files; acknowledgement number is compulsory |
| | Due-date extension | Change a date once with the notification number; all open filings move |
| | Tasks, timesheets, notices | Assignment, hours, reply dates and hearings |
| Assurance | Four compliance checks | GSTR-2B match, MSME 45-day rule with interest, cash limits, TDS interest |
| | Advance tax planner | Instalments and interest under s.425 and s.424 of the Income-tax Act, 2025 |
| | UDIN and DSC registers | 60-day UDIN countdown, DSC expiry and custody |
| Practice | Billing | Draft invoice from filed work, GST split, number series by year, receipts with TDS, ageing |
| | Practice MIS | Billed and collected, filings on time, team hours, fees against cost of time; Excel export |
| | Drafting desk | Notice replies, document reminders, findings and status letters, prepared on the server from records and templates |
| Office | Team, firm profile, activity log, backup | Proprietor and staff rights, who changed what, one-click database backup |

## Privacy: everything stays on the firm's server

- The ERP uses no AI service, cloud service or tracking. It makes no outside connection while it runs.
- All records are kept in one database file on the server.
- Letters are prepared on the server from the records and fixed templates.
- Due dates, interest, tax and totals come from fixed rules in Python. The same input always gives the same answer.
- WhatsApp and email reminders open in the user's own app only when the user clicks them. The user reads the message and presses send.

AI was used only to help write the program code. The rules are covered by automated tests.

## Run it (Windows)

1. Install Python 3.10 or later from python.org, and tick "Add python.exe to PATH".
2. Double-click **Start_Local.bat**. The first run needs internet and takes a few minutes.
3. The browser opens at http://localhost:8000. Create the proprietor's account.
4. On the dashboard click **Load demo data**. Note the demo staff password shown once.

On Mac or Linux:

```
pip install -r requirements.txt
python app.py
```

To share it inside the office, create your account, close the app and run `Start_Office_Network.bat`. For a server, see the `Dockerfile`.

## Five-minute tour

1. **Dashboard:** the action list.
2. **Filing calendar:** choose "Show client grid", then file a return that is waiting for review.
3. **Notices:** click "Draft reply", then "Prepare draft".
4. **Billing > Filed, not billed:** make a draft invoice, issue it and view it.
5. **Practice MIS**, then **Client 360** for the health score.

Sign in as demo staff (for example `priya`) to see the limited rights.

## Screens

| Filing calendar | Practice MIS |
|---|---|
| ![Filing calendar](screenshots/filings.jpg) | ![Practice MIS](screenshots/mis.jpg) |
| **Client 360** | **Drafting desk** |
| ![Client 360](screenshots/client360.jpg) | ![Drafting desk](screenshots/drafting.jpg) |

## How it is built

| Layer | Files |
|---|---|
| Front end | `static/` (plain HTML, CSS and JavaScript, no outside libraries) |
| Back end | `app.py`, `core.py`, `compliance.py`, `billing.py`, `registers.py`, `insights.py`, `drafting.py` (Flask, served by waitress) |
| Rules | `duedates.py` (due dates, advance tax), `rules.py` (four checks) |
| Database | `db.py` (SQLite), kept in `%LOCALAPPDATA%\NDAPracticeSuite`, outside this folder |
| Demo data | `demo.py`, `samples.py`, `Input_Template.xlsx` |
| Integrations | Excel, calendar `.ics`, WhatsApp and email links, read-only API `GET /api/v1/tasks` |

Safety: passwords are stored as hashes, sign-in slows down after five wrong attempts, changes are accepted only from the app's own page, rights are checked on the server and every change is logged.

## Tests

```
python -m unittest discover tests
```

28 tests cover due dates, interest, GST split, invoice numbering, maker-checker, UDIN limits, drafting, privacy, rights of staff and proprietor, and the demo data. They use a temporary database.

## Limits

- Normal due dates only. Extensions have to be entered by the proprietor.
- GSTR-3B (QRMP) uses the 22nd. States with the 24th need a change in `duedates.py`.
- ROC dates assume an AGM on 30 September.
- Advance tax is for regular taxpayers: not for presumptive cases, or income such as capital gains that arises late in the year.
- The GST check does not cover credit notes, reverse charge, IMS actions or the raw portal layout.
- The app does not file returns or generate UDINs. It tracks them.
- Drafts are starting points. Complete every place marked [TO CONFIRM] and review the letter before it goes out.
- Verify section numbers, rates and due dates before using the app for client work.

## Ownership

Made by CA Naval Dewangan. There is no other participant or co-maker.

© 2026 Naval Dewangan & Associates. All rights reserved. Shared for evaluation under the AICA Level 2 course.
