# Upasthiti (उपस्थिति)

**Upasthiti — Attendance, Leave & Compliance, reconciled.**

A web app for a CA firm that runs HR attendance work for several client companies.
It runs on one office Windows PC as **Upasthiti.exe** (a desktop window); everyone else opens
it in a browser at `http://<office-pc-ip>:8000`.

> **Status: all six phases are built.** Masters, leave set-up, the stand-up, daily-update and
> timesheet imports, comp off, every report (attendance register, reconciliations, compliance
> PowerPoint), the dashboard, and the Windows `.exe`. A short day-to-day guide for operators
> is in **`docs/USER_GUIDE.md`**.

---

## 1. Installing on the office PC (first time)

There are two ways to run Upasthiti. Use **A** for everyday office use.

**A. Upasthiti.exe (recommended).** Do 1.1 and 1.2 below, then:
1. Copy the `upasthiti` folder anywhere (e.g. `D:\Upasthiti-source`). Put the sample files
   back in its `sample_data` folder if you have them (the tests use them).
2. Double-click **`build_exe.bat`**. It installs what it needs, runs the automated tests,
   builds **Upasthiti.exe** into **`D:\App and tools\Upasthiti`** and puts an *Upasthiti*
   shortcut on the desktop. (5–15 minutes the first time; it needs the internet once.)
   Re-running it later updates the program and **never** touches `config.ini` or `data`.
3. Double-click the **Upasthiti** shortcut. The first time it creates `config.ini` and asks
   you to create the **Admin user**. To use PostgreSQL, close Upasthiti, edit
   `D:\App and tools\Upasthiti\config.ini` as in 1.3 step 3, and start it again.
4. The window's toolbar shows the address for the other office PCs (e.g.
   `http://192.168.1.20:8000`). When you close the window it asks whether to **keep running**
   for the others (it then waits in the system tray, near the clock) or to **stop**.
   For a PC that only serves others, a shortcut to `Upasthiti.exe --server` runs it without a window.

**B. From the Python source** (for whoever maintains it): sections 1.1–1.4.

### 1.1 Install Python
1. Download **Python 3.12** from <https://www.python.org/downloads/windows/>.
2. In the installer, tick **“Add python.exe to PATH”**, then click *Install Now*.

### 1.2 Install PostgreSQL (recommended — protects your data)
PostgreSQL is the database. It has its own password, copes with many users saving at
once, survives power cuts and has proper backup tools.

1. Download **PostgreSQL 16** for Windows from <https://www.postgresql.org/download/windows/>
   (the EDB installer). Keep the default port **5432**. Write down the password you give the
   `postgres` super-user and keep it safe.
2. Open **Start → PostgreSQL 16 → SQL Shell (psql)**, press Enter for each question,
   type the `postgres` password, then run (choose your own strong password):
   ```sql
   CREATE USER upasthiti WITH PASSWORD 'choose-a-strong-password';
   CREATE DATABASE upasthiti OWNER upasthiti;
   ```

### 1.3 Set up Upasthiti
1. Copy the `upasthiti` folder to the PC, e.g. `D:\App and tools\Upasthiti`.
2. Double-click **`setup_windows.bat`**. It creates a private Python environment,
   installs the libraries and creates `config.ini`. It stops at
   *“No Admin user yet”* the first time — that is fine; close the window.
3. Open **`config.ini`** in Notepad and change the `[database]` section:
   ```ini
   engine = postgresql
   name = upasthiti
   user = upasthiti
   password = choose-a-strong-password
   host = localhost
   port = 5432
   pg_bin = C:\Program Files\PostgreSQL\16\bin
   ```
4. Double-click **`setup_windows.bat`** again. Now it creates the tables and asks for the
   **first Admin user** (login name, e-mail — may be blank — and password).

> Just trying it out? You can skip PostgreSQL and leave `engine = sqlite`. Switch to
> PostgreSQL before real use.

### 1.4 Start it every day (source install)
Double-click **`start_upasthiti.bat`** (with Upasthiti.exe, just use the desktop shortcut). A black window opens and shows two addresses:
- On this PC: `http://localhost:8000`
- From other office PCs: `http://192.168.x.x:8000`

Keep the window open while people work. Closing it stops Upasthiti.
The first time, Windows Firewall asks whether to allow Python on networks:
allow **Private networks** only.

---

## 2. First steps in the app (Admin)

1. **Companies → Import from Excel** → choose `sample_data/Client_Master.xlsx`
   (or *Add company*). Check the preview, then **Confirm**.
   Open the company and add the Short Name, logo, weekly offs and comp-off expiry.
2. **Lists** → add or import Departments, Projects, Teams and Designations.
3. **Employees → Download template**, fill it in (or use your own sheet — column names such as
   *Empl ID*, *DOJ*, *PAN Card* are recognised), then **Import from Excel**.
   Tick *“Add missing list values automatically”* if the lists are not loaded yet.
4. **Users → Add user**: give each person a login, the companies they may open and a preset
   (*Viewer* or *Operator*). Fine-tune on **Rights** — one tick-box per right per user.
5. **Settings**: set the backup folder (ideally on a different drive, e.g. `E:\Upasthiti Backups`)
   and the daily backup hour. Click **Backups → Backup now** once to check it works.

### How imports work
Upload → **preview** (New / Update / No change / Error, with old → new values) → **Confirm**.
Nothing is saved before Confirm. Rows with errors are skipped; download the *check report*,
fix them and import again — already-imported rows show “No change”, so there are no duplicates.
A copy of every imported file is kept in `data\archive\<company>\...`.

---

## 2A. Leave set-up and the attendance grid (Phase 2)

Do these once per company, in this order (all under **Leave** in the sidebar):

1. **Leave types**: EL, CL, SL, M, CO, BL, PL, ML and UL are already there. Check the
   *keywords*. The stand-up import (Phase 3) uses them to recognise leave words in chat lines.
2. **Holidays**: add them one by one, or **Import from Excel** (columns: Date, Holiday Name).
   Weekly offs are set on the company page (default Saturday + Sunday).
3. **Quotas**: enter the annual days per employee type, and the intern monthly addition
   (e.g. EL 1 day on the 1st of every month). Use *Per-employee overrides* for exceptions.
4. **Opening data**: **Download template (with your employees)**, fill in each person's
   **brought-forward** balance, quota and leave taken up to **30-11-2026**, then
   **Import from Excel**. Every change made on the Opening data page asks for a reason.
   The EL / CL / SL / M columns of the employee master (e.g. 36, 61) are read as the
   brought-forward balance, so importing the master fills them in too.
5. **Leave balances**: shows B/F · Quota · Added · Taken · Left for each leave type as of any date.
   *Left = brought forward + quota + added − taken.* Only **EL** carries forward to the next
   year (its leftover, never below zero). A new joiner's quota is pro-rated: the joining month
   counts if they joined on or before the 15th, rounded to the nearest ½ day. Interns who join
   mid-month get no addition that month.
   Use **Export to Excel** to save it.

**Attendance** (sidebar → *Attendance*) shows a month grid. Holidays and weekly offs fill in
by themselves. Click a cell to mark P, a leave, EX (exceptional, needs a remark) or a half day
(two halves, e.g. SL + P). The side panel shows the leave left and the full history of that
cell. **Bulk mark** fills a date range for several people and skips holidays and days already marked.

**Month lock** (Admin): locks a finished month. After that, only users with the
*edit locked months* right can change it, and each change needs a reason.
Leave that would push a balance below zero shows a warning. To save it anyway, tick
*allow* and add a remark.

### Quick test of Phase 2
1. Add a holiday (e.g. 25-12-2026) and check that it shows as **H** in the December grid.
2. Set quotas (Employee 12/12/12/12, Intern EL addition 1). Leave balances should show 12,
   and interns 13 after 1 December.
3. Mark an EL for someone, then check that their EL **Left** drops by 1.
4. Mark a half day SL / P and check that the balance drops by 0.5.
5. Lock November, then try to change a November cell. Upasthiti should ask for a reason
   (or refuse, if you lack the right).
6. **Audit log**: every one of the above is listed, with old → new values.

## 2B. Stand-up import (Phase 3)

Sidebar → **Stand-up import**. The flow is: **Upload → Review → Confirm**. Nothing is saved
to attendance until you press **Confirm import**.

1. **Upload**: choose the `.docx` of the stand-up chat and the **file date** (the day it was
   exported). Upasthiti reads every line. Each line becomes a *person line*, or is shown under
   its post as an unused line. Nothing is dropped silently. If the same file was uploaded
   before, a warning says so.
2. **Review**: one card per post shows the team leader who posted, the project, the post date
   and the lines.
   * **Name in chat → employee**: Upasthiti picks the employee by combining the name written,
     the person who posted (their team / reporting line), the project, and the teammates named
     in the same post. When two people share a name it does **not** guess. It shows
     *Several fit — pick one* with the candidates and why each fits. Pick from the list, or choose
     *Other employee…* and type the ID or name.
   * **Status**: P, a leave type, EX (unclear, e.g. "on leave" without a type), or a half day
     (two halves). The chat text is shown beside it, with *Yesterday* and *Today* split.
   * **Action**: Save / Skip / Not a person.
   * **Checks**: red ✕ must be fixed (or the line skipped) before confirming. Amber ! is a
     warning. Grey · is information.
   * **Post date**: if the date in the post looks wrong (far from the file date), correct it or
     tick *date is right*. The lines are then matched again for that date.
   * Use the filters (**Needs attention**, **Not matched**, **Leave & EX**) and the find box.
     Press **Save changes** at any time; you can come back later.
3. **Confirm**: entries that already exist are left alone unless you tick **replace**. Replacing
   or touching a locked month needs a **reason**. Every saved cell shows the chat line in its
   side panel on the Attendance grid.

After confirming:
* **Exceptions** (sidebar): every EX day, to be resolved to a real status with a remark.
* **Discrepancies**: when a chat says *"yesterday I was on EL"* but the stored day is different,
  it is listed here. **Apply** the chat value, or **Dismiss** it with a note.
* **Unmarked**: working days with no status, for any date range (at most 62 days).
* **Name aliases → Learnt per poster**: names you picked by hand are remembered for that
  team leader and project, so the next import matches them by itself. Delete a learnt name
  if it was wrong.
* The original file is archived, and the whole import is in the **Audit log**.

Weekend / holiday work seen in chat is flagged now. The comp-off credit for it comes in Phase 4.

### Quick test of Phase 3
1. Import the employee master and opening data (Phase 2) for the company.
2. **Stand-up import** → upload `Standup_Pointers.docx`, file date `01-12-2026`.
3. Check the counts at the top. *Person lines* should be 365 in 62 posts.
4. Click **Needs attention**. Fix one *Several fit* line by picking the person, then **Save changes**.
5. Change a wrong post date (e.g. Gunashree BV's 01-10-2026 → 01-12-2026), tick *date is right*,
   save, and see the lines re-matched.
6. Skip the lines for people not in your master, then **Confirm import**.
7. Open **Attendance**, click a saved cell. The side panel shows the chat line and who posted it.
8. Check **Exceptions**, **Discrepancies** and **Unmarked**, then **Leave balances** (EL taken from
   chat reduces *Left*).
9. Upload the same file again. Upasthiti warns that it was already imported.

## 2C. Daily update, timesheet and comp off (Phase 4)

**Daily update import** (sidebar): upload the evening "Work Done" Word file and the day.
Each block (name → `Work Done | date` → Project / Team → text) becomes one row. Names are matched
like the stand-up; a team leader's post that lists several people (`1. Name - work`) is split
per person. Lines that belong to no block are listed under *Lines not used*. On Confirm,
Upasthiti records **update given** with the project, team and text. Attendance is **not** changed.

**Timesheet import**: upload the timesheet Excel. Columns are found by their header name
(Employee Code, Employee, Date, Duration, Submitted Date, Status, Job, Description), so extra or
moved columns are fine. Duration may be `9.5` or `09:30`. Rows without a Submitted Date, rows with
status **Rejected**, and unreadable rows (`#NAME?`) are not counted and are listed on the review.
Hours are added up per employee per day. Codes not in the master are shown and skipped.
Importing a day again **replaces** its total (never doubles it).

**Comp off**: work on a weekly off or holiday (stand-up **P**, a daily update or timesheet hours)
creates one **pending** credit per person per date: 1 day, or ½ for a half day / under 4.5
timesheet hours. **Comp-off approvals** (sidebar): tick and *Approve* (you may change 1 ↔ ½) or
*Reject* with a note. Approved credits expire after the company's *Comp-off expiry (days)*.
Marking **CO** on a working day uses the oldest valid credit; with no credit left Upasthiti warns
and asks for a remark.

The attendance grid shows timesheet hours under each status, and the cell panel shows the
daily update, hours and any comp-off credit.

### Quick test of Phase 4
1. **Daily update import** → `Daily_Update_export_from_chat.docx`, date `07-12-2026`. Pick the
   employee for any unmatched name (or Skip) → **Confirm**.
2. **Timesheet import** → your timesheet Excel → check *Rows not counted* → **Confirm**.
3. If a Saturday had hours, open **Comp-off approvals** and approve one credit.
4. Mark **CO** for that person on a working day and check *Reports → Comp-off register*.

## 2D. Reports and dashboard (Phase 5)

**Reports** (sidebar). Every report has dates and filters (department, project, team, team
leader, reporting manager, designation, employee type, employee) and **Export to Excel**:
leave summary, leave detail, negative balance, comp-off register, unmarked, exceptions,
discrepancies, missing stand-up / daily update / timesheet, combined defaulters, the three
reconciliations, compliance summary (by employee, team leader or project), timesheet hours,
import log and audit log.

**Monthly attendance register**: the `Attendance_format.xlsx` layout — same headings, merged
cells and columns, day initials, H for weekly offs and holidays, totals, Payable / Applicable /
Paid days, intern additions, total leaves for the FY, leave taken this month and FY to date,
unpaid leave, remaining leave and comp-off balance. Half days count ½. No links to other files.
*Total Leaves (FY)* = leave available in the month = remaining at month end + taken this month.

**Monthly compliance PowerPoint**: choose the period and the minimum days per section, check
the three lists (Timesheet Missed, StandUp Daily Missed, Team Daily Update Missed), tick any row
to leave out (a reason is required and kept in the audit log), then **Download PowerPoint**.
16:9 slides, navy title with the company short name and period, company logo top right, two
tables per slide, project cells merged, interns marked *, "Private & Confidential".
Upload the company logo on the company page so it appears on every slide.

**Dashboard**: for any day — imports done, present / leave / EX / unmarked, missing stand-up /
daily update / timesheet, and what is waiting (exceptions, discrepancies, comp-off approvals,
comp off expiring in 7 days, imports waiting for review), plus the backup state.

### Quick test of Phase 5
1. **Reports → Monthly attendance register**, December 2026 → **Export to Excel** and compare it
   with your current sheet.
2. **Reports → Monthly compliance PowerPoint**, 01-12-2026 to 31-12-2026 → leave out one row
   with a reason → **Download PowerPoint** and open it.
3. **Reports → Combined defaulters list** for a day → **Export to Excel**.
4. **Dashboard** → change the day and follow the links.

---

## 3. Rights

| Right | Default |
|---|---|
| View data and reports | Viewer, Operator |
| Import stand-up / daily update / timesheet files | Operator |
| Mark or edit attendance for unlocked dates | Operator |
| Edit masters · Edit personal data · Edit opening leave & quotas · Edit imported data · Edit locked months · Approve comp offs · Manage leave types · Manage holidays · Manage users · Manage backups · View audit log | Admin only (Admin can grant each one) |

Admin always has every right and sees every company. Personal data (PAN, DOB, address,
mobile, father's name) is visible to everyone but only editable with its own right.

---

## 4. Backup and restore

- **Automatic:** once a day after the hour set in Settings, and immediately if the last good
  backup is more than 24 hours old (checked every 10 minutes while Upasthiti runs).
  The newest *N* backups are kept; older ones are deleted.
- **Backup now:** *Backups* screen.
- Each backup is one zip: the database plus uploaded logos.
- **Restore (Admin only):** *Backups → Restore…*, type `RESTORE`. A safety backup of the
  current data is taken first, so a restore can itself be undone.
- The dashboard warns when there has been no backup for 24 hours.

### Keeping data safe — checklist
- Use PostgreSQL, and strong passwords for every Upasthiti user and for PostgreSQL.
- Keep the backup folder on a **different disk** (or a synced folder), and copy a backup
  off-site weekly.
- Turn on **BitLocker** for the drives holding `data\` and the backups (Windows Pro).
- Allow Python through the firewall on **Private** networks only. Do not expose port 8000 to
  the internet.
- Users are logged out after 9 idle hours (`session_hours` in `config.ini`); a login is
  paused for 15 minutes after 5 wrong passwords. Every login, change, import, rights change
  and restore is in the **Audit log**.

---

## 5. Files and folders

| Path | What it is |
|---|---|
| `config.ini` | Settings: database, port, folders. Created on first start. **Keep private.** |
| `data\` | SQLite file (if used), logos, archive of imported files, log file `upasthiti.log` |
| `run_server.py` | Starts the server (used by `start_upasthiti.bat`) |
| `upasthiti\` | Django project settings |
| `core\` | Users, rights, audit log, settings, backups, dashboard |
| `masters\` | Companies, employees, lists, aliases, Excel import engine |
| `leave\`, `attendance\` | Leave types, holidays, quotas, balances · attendance grid and marking |
| `standup\` | Stand-up Word import, name matching, exceptions, discrepancies |
| `feeds\` | Daily-update and timesheet imports, comp off |
| `reports\` | All reports, the attendance register and the PowerPoint |
| `desktop.py` | The Upasthiti.exe window (PySide6) · `upasthiti.spec` + `build_exe.bat` build the .exe |
| `templates\` | Page layouts · `core\static\core\css\upasthiti.css` holds the look |
| `tests\` | Automated tests (`run_tests.bat`) |
| `sample_data\` | The sample files the app is built and tested against |

## 6. For whoever maintains it

```bat
.venv\Scripts\activate
python manage.py runserver 0.0.0.0:8000     :: development server, reloads on code change
python -m pytest                            :: run all tests
python manage.py makemigrations && python manage.py migrate   :: after changing models.py
```
Set `UPASTHITI_DEBUG=1` to see detailed error pages while developing.
