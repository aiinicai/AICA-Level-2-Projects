# Upasthiti — day-to-day guide for operators

*Upasthiti — Attendance, Leave & Compliance, reconciled.*

Open Upasthiti (the desktop shortcut, or the address your Admin gave you, e.g.
`http://192.168.1.20:8000`) and log in. Pick the **company** at the top of the page. Every screen
works on that company.

Every import works the same way: **Upload → Review → Confirm**. Nothing is saved until you
press **Confirm**. **Cancel import** throws the file away. In the review, red **✕** means the row
cannot be saved yet; amber **!** is a warning; grey **·** is information.

**Confirm always works.** Every row that is OK is saved; rows that still have a red ✕ are
*held back* (not saved) and their *Result* says why. For those people, either mark attendance by
hand, or fix the problem and import the same file again — rows already saved then show
“No change”, so nothing is counted twice.

If the file date you choose does not fit the posts (for example it was left at today's date but
the chat is from 1 December), Upasthiti uses the date most posts carry and says so at the top.

---

## Every morning — stand-up
1. Save the ClickUp stand-up chat as a Word file (`.docx`).
2. **Stand-up import** → choose the file, set the **file date** (the stand-up day) → *Upload and read*.
3. Click **Needs attention** and work down the list:
   * *Several fit — pick one*: choose the right person (the list shows team, team leader and why).
   * *No employee with this name*: pick **Other employee…** and type the ID or name, or *Skip*.
   * *Post date … far from the file date* (amber): check it; correct the date, or tick **date is right**.
   * *Stored as … ; the chat says …*: tick **replace** only if the chat is right (give a reason).
4. **Save changes** whenever you like, then **Confirm import** (rows still red are held back).
5. Open **Exceptions** and give each EX day its real status (call the person if needed).
6. Open **Discrepancies** ("yesterday I was on leave" but stored differently): *Apply* or *Dismiss* with a note.

Names you pick are remembered for that team leader, so the next day they match by themselves.

### Stand-up grid (mark by hand)
**Stand-up grid** shows the month like the Attendance grid, only for the stand-up:
✓ = in the imported chat, M✓ = marked by hand, ✗ = marked “not attended”, red blank = missed.
For people whose chat could not be imported, click their cell (✓ → ✗ → back to the chat),
add a note if you like, and press **Save marks**. Every working day without a ✓ counts as a
missed stand-up (non-compliant) in the reports, the dashboard and the PowerPoint.

### Wrong chat imported? Delete that day
At the bottom of the Stand-up grid (Admin, or whoever has the *edit imported data* right):
**Delete the stand-up of one day** → date + reason → *Delete*. It removes that day's imported
lines and their open exceptions / discrepancies, and (ticked by default) the attendance the
stand-up marked that day. Attendance changed by hand later is kept. Then import the right file.

## Every evening — daily update
1. Save the "Work Done" chat as a Word file.
2. **Daily update import** → file + date → check unmatched names → **Confirm**.

An update may also cover earlier days — up to **20 days back**. Each of these becomes that
day's update (so that day is compliant):
* a line that starts with a date inside the update: `02 Dec: made 60`, `For 1st December - QC of 40`
  (a later `Today: …` line goes back to the update's own day);
* several days on the Work Done line: `Work Done | 1st to 3rd December 2026`.
If that earlier day already had an update, the new part is added to it. Parts older than
20 days are held back.

## When the timesheet arrives
1. Export the timesheet to Excel.
2. **Timesheet import** → file → look at *Rows not counted* and unknown employee codes → **Confirm**.
   Importing the same days again replaces the hours; nothing is counted twice.

## Marking by hand
**Attendance** → click a cell → choose the status (or *Half day* for two halves) → *Save*.
EX needs a remark. Leave that takes a balance below zero asks you to tick *allow* and add a remark.
Imported or locked days ask for a reason. **Bulk mark** fills a date range for many people.

## Comp off (Admin, or whoever has the right)
**Comp-off approvals** lists work on weekends and holidays. Tick → *Approve* (1 or ½ day) or
*Reject* with a note.

## Fortnight and month end — who missed how often
**Reports → Fortnightly missed days per employee** (1–15 or 16–month end) and **Monthly missed
days per employee**: for each person, the expected days and how many times the stand-up, the
daily update and the timesheet were missed, plus unmarked attendance. Put e.g. `7` in
*Show people who missed at least* to list only those who missed 7 or more days of one kind.

**Reports → Reconciliation**: *Attendance vs timesheet*, *Attendance vs stand-up*,
*Attendance vs daily update* and *all three* (attendance vs stand-up vs timesheet).
They show only the mismatches; choose *Every day* to see all days.

## Month end
1. **Reports → Unmarked attendance** for the month: fill every blank.
2. **Exceptions** and **Discrepancies**: nothing left pending.
3. **Reports → Monthly attendance register** → *Export to Excel*.
4. **Reports → Monthly compliance PowerPoint** → check the three lists → leave out rows only with a
   reason → *Download PowerPoint* → send to the client.
5. Admin: **Month lock** the month.

## The dashboard
Shows, for any day, which imports are done, who is present / on leave / unmarked, who missed the
stand-up, daily update or timesheet, and what is waiting for you. Click any figure to open the report.

## Who may add employees
Admin can tick **Add new employees (on screen or by Excel import)** for a user (Users →
Permissions). That user sees *Add employee* and *Import from Excel* on the Employees page. The
Excel import then adds new people only; rows for existing employees are refused (changing them
needs the *edit master data* right).

## Backups
Upasthiti backs up every day by itself (Admin chooses the folder and time in *Settings*).
The dashboard warns if no backup ran in the last 24 hours — then ask Admin to click *Backup now*.
