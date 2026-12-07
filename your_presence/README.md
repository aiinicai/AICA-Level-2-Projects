# Your Presence — attendance tracker

A Python (Flask + SQLite) attendance tracker for a 100+ person organisation, with a
responsive web app that installs on phones as a mobile app (PWA).

## Download & run (Windows app, no Python needed)

The ready-to-share app is in **`download\`**:
- `YourPresence.exe` — single-file Windows app (~12 MB). Double-click to start; the browser opens.
- `YourPresence-Windows.zip` — the exe plus *How to use* instructions, for emailing / sharing.

On first start it creates `YourPresence_data\` next to the exe (database + demo data). Keep the
black window open while using the app; close it to stop. Windows SmartScreen may warn because the
exe isn't code-signed: *More info → Run anyway*. Rebuild after code changes with `build_exe.bat`.

## Quick start (from source)

**Easiest:** double-click **`Start Your Presence.bat`** in this folder. It installs the
packages if needed, starts the server and opens <http://localhost:5050>.

Or from PowerShell:

```powershell
cd "C:\Users\Gagnendu\OneDrive\Desktop\L2\Project\Capacity planning\your_presence"
pip install -r requirements.txt
python app.py
```

Then open <http://localhost:5050> (set the `PORT` environment variable to change it).
The app runs on the **Waitress** production server; set `FLASK_DEBUG=1` for Flask's
auto-reloading developer server instead.

On first start the app creates `instance/your_presence.db` and seeds **110 dummy employees**
(fictitious names and +91 phone numbers) with about six months of attendance history up to
yesterday. Today is left blank so you can try checking in.

Re-seed from scratch (stop the server first): `python seed.py --reset`

### Demo logins (change before real use)

| Role | Login (code **or** mobile) | Password |
|---|---|---|
| Administrator | `ADMIN` | `admin@123` |
| Employee | `EMP001` … `EMP110` (or that person's mobile number) | `welcome@123` |

## Working week

**5 working days (Monday–Friday). Saturday and Sunday are weekly offs.**
- Employees can't check in on weekly offs; they see a "Weekly off" card instead.
- Admins can't record attendance or declare holidays on Saturdays/Sundays.
- Weekly offs never count in summaries, unmarked days, trends or compliance.
- Configured in `reports.py` → `WEEKLY_OFF = {5, 6}` (5 = Saturday, 6 = Sunday).

## Teams

Every employee belongs to one of five teams: **Sales, Accounts & Finance, Commercial,
Quality, Production** (defined in `reports.py` → `TEAMS`).
- **Dashboard** has a team switcher: pick a team to see the same dashboard (snapshot, KPIs,
  16-week trend, defaulters, member breakdown) for that team only.
- **Teams** page compares all teams: cards with office share, compliance and defaulters, an
  office-share trend line per team (daily / weekly / monthly), and a team attendance table.
- Every list, report, trend and CSV can be filtered by team.

## WFO planner (2 days a week, next 3 months)

`planner.py` builds a 13-week plan starting next Monday:
- Every employee gets **2 office days per Mon–Fri week**.
- The 10 possible weekday pairs are handed out round-robin across employees (sorted by team), so
  **every working day carries about the same office headcount**, overall and within each team.
- Pairs rotate every 4 weeks so nobody is always on Mondays or Fridays.
- A planned day that falls on a declared company holiday moves to the least-busy free day of that week.
- **Employees**: *WFO planner* tab shows their pattern, a 3-month calendar, week-by-week list and an
  **Add to my calendar (.ics)** download.
- **Admin**: *WFO planner* page shows planned headcount per day (flat = even use of the office), averages per
  weekday and per team, every employee's pattern, and a CSV of the full plan.
- The plan is calculated, not stored: adding or deactivating employees rebalances it automatically.

## Month-end defaulter notices

After a month closes, each employee who fell below 2 office days in any week of that month sees a
professional **attendance notice** on their *Today* page throughout the next month. It states the office
days attended vs required, the weeks that fell short, asks them to correct it next month, and suggests their
planned office days. Tone escalates with the shortfall (Reminder → Warning → Escalation; 3+ default months
in six are flagged for manager/HR review). On the *Defaulters* page the admin can open each notice to review,
copy or open it in their email app, or export all notices as CSV.

## Features

**Employees** (see only their own data)
- One-tap daily check-in: Work from Office, Work from Home, Sick Leave, Leave, Holiday, with optional note; can change it until midnight.
- This-week tracker showing progress toward the 2-office-days goal.
- History in **Daily** (list), **Weekly** (week-by-week compliance) and **Monthly** (colour calendar + 6-month trend chart) views.
- Change password.

**Administrator**
- **Dashboard** — latest working day snapshot by type, office share, weekly compliance rate, defaulter count, 16-week trend, department mix.
- **Daily status** — who is where on any working day, filter by type/department, see who hasn't marked.
- **Employees** — per-employee monthly summary (counts per type, unmarked days, WFO %, default weeks), search/sort/filter, CSV export, add/edit/deactivate, reset password.
- **Employee detail** — same daily/weekly/monthly views as the employee, plus click-a-day corrections (logged as "admin").
- **Monthly summary** — organisation and department totals, attendance mix, month-over-month, CSV exports (summary and raw records).
- **Trends** — daily / weekly / monthly series for the whole organisation, a department or one employee; stacked, line or 100% views; office-share line against the 40% target.
- **Defaulters** — everyone below 2 WFO days in a week, with a 6-month heat-map of **default counts per employee per month**, week-by-week detail, repeat-defaulter count and CSV export.
- **Holidays** — declare a company holiday for everyone in one step.

## Compliance rule (2 days a week in office)

Defined in `reports.py` (`MIN_WFO_PER_WEEK = 2`):
- Judged on each Monday–Friday work week; only **completed** weeks are judged.
- Sick leave, leave and holidays lower the requirement: required = min(2, 5 − absence days). Unmarked days do not.
- A week counts toward the month containing its Thursday, so each week belongs to exactly one month.

## Mobile app

The UI is mobile-first below 860 px (bottom tab bar, large tap targets) and ships a web
app manifest + service worker, so it installs like an app:
- **Android (Chrome):** open the site → "Install app" button in the header or menu → *Install*.
- **iPhone (Safari):** Share → *Add to Home Screen*.

Phones on the same Wi-Fi can open `http://<this PC's IP>:5050`. Installing as an app needs
the site served over **HTTPS** (localhost is exempt for testing). To publish to the Play Store /
App Store, wrap the same URL with a tool such as PWABuilder or Capacitor.

## Production notes

- Run behind HTTPS on a server, not from a OneDrive folder (OneDrive syncs the live database file).
- Replace the demo passwords; the secret key is generated in `instance/secret.key`.
- SQLite comfortably handles a few hundred users; point `db.py` at PostgreSQL for larger rollouts.

## Project layout

```
download/                 YourPresence.exe + zip for sharing
build_exe.bat             rebuilds the exe
run_app.py                exe entry point (starts server, opens browser)
Start Your Presence.bat   double-click launcher (source version)
app.py                    routes, auth, CSV exports, server start-up
reports.py                summaries, working week, compliance/defaulters, trends
db.py                     SQLite schema + connection
seed.py                   110 dummy employees + history
templates/                Jinja pages (employee + admin)
static/                   CSS, charts JS, PWA manifest, service worker, icons
instance/                 database + secret key (created on first run)
```
