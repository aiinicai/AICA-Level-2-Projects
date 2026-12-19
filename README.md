# Singhi & Co & Affiliates – Office Management & Time Tracker
### Deployment guide (Google Apps Script + Google Sheets)

This app runs on your own Google account. All data stays in one Google Sheet that you own, and staff open it through a web link using their own user ID and password. Staff don't need Google accounts.

---

## 1. What's in the package

| File | Type in Apps Script | Purpose |
|---|---|---|
| `appsscript.json` | Manifest | Time zone (IST), web-app settings, permissions |
| `Config.gs` | Script | Tables, service lines, default settings |
| `Db.gs` | Script | Sheet database layer, locking, audit logging, date helpers |
| `Auth.gs` | Script | Login, password hashing, sessions, lockout |
| `Code.gs` | Script | Web-app entry point, API router, role permissions |
| `Masters.gs` | Script | Users, clients, projects (Project ID), rate card, codes, holidays, settings |
| `Timesheet.gs` | Script | Daily timesheet, submit/approve/reject/lock |
| `Ope.gs` | Script | Out-of-pocket expense claims + bill uploads to Drive |
| `Leave.gs` | Script | Leave requests and monthly attendance |
| `Reports.gs` | Script | Dashboard, reports, Excel/PDF export, audit log viewer |
| `Notify.gs` | Script | Scheduled reminder and alert emails (quota-aware) |
| `Setup.gs` | Script | One-time setup, demo data, emergency admin reset |
| `Index.html`, `Styles.html`, `App.html`, `AppAdmin.html` | HTML | The screens |

---

## 2. Install (about 15 minutes)

**Step 1 – Create the database sheet.**
Sign in to the Google account that will own the app. If you later get Google Workspace, use that account or a shared one such as `office@singhico.com`. Create a new blank Google Sheet and name it **"Time Tracker – Database"**.

**Step 2 – Open Apps Script.**
In the Sheet, go to **Extensions → Apps Script**. Rename the project (top left) to **"Singhi Time Tracker"**.

**Step 3 – Show the manifest.**
Click ⚙️ **Project Settings** and tick **"Show 'appsscript.json' manifest file in editor"**. Go back to the editor (`< >` icon), open `appsscript.json`, delete its contents, and paste the contents of our `appsscript.json`.

**Step 4 – Add the script files.**
- The editor already has `Code.gs`. Replace its contents with our `Code.gs`.
- For each of the other `.gs` files, click **＋ → Script** and type the name without `.gs` (for example `Config`). Then paste the file's contents. You need `Config`, `Db`, `Auth`, `Masters`, `Timesheet`, `Ope`, `Leave`, `Reports`, `Notify` and `Setup`.

**Step 5 – Add the HTML files.**
Click **＋ → HTML** and create `Index`, `Styles`, `App` and `AppAdmin`. Replace each file's default contents with ours. Names are case-sensitive.

**Step 6 – Save and run setup.**
Press **Ctrl+S**. In the function drop-down above the code, choose **`setup`** and click **Run**.
- Google will ask for permission. Click **Review permissions**, choose your account, then **Advanced → Go to Singhi Time Tracker (unsafe)** → **Allow**. The "unverified" warning appears because this is your own private script, not a public app.
- When setup finishes, open **View → Logs** (or the Execution log at the bottom). It shows:
  `User ID: ADMIN  Temporary password: xxxxxxxx`
  **Copy this password now.**
- The Sheet now has tabs for Users, Projects, Timesheets and so on. Don't rename or reorder their columns.

**Step 7 – Deploy as a web app.**
Click **Deploy → New deployment**. Click ⚙️ next to "Select type" and choose **Web app**.
- Description: `v1`
- Execute as: **Me**
- Who has access: **Anyone**. Staff log in with the app's own user ID and password, so they don't need Google accounts.

Click **Deploy** and copy the **Web app URL**. This is the link you share with staff. Bookmark it, and add it to phones with "Add to Home screen".

**Step 8 – First login.**
Open the URL and sign in as **ADMIN** with the temporary password. You will be asked to set your own password. Then go to **Users → Edit ADMIN** and change the name to your own and add your email.

---

## 3. Optional – try it with demo data first

In the Apps Script editor, run **`loadDemoData`**. It creates 3 clients, 5 projects, 6 users and two weeks of timesheets, expense claims and leave.

| Demo login | Role |
|---|---|
| PRT01 | Partner / Admin |
| MGR01, MGR02 | Managers |
| SNR01, ART01, ART02 | Staff / Articles |

All demo passwords are **`Demo@1234`**. When you have finished testing, run **`clearDemoData`**. It removes every demo record and keeps your own data. **Run `clearDemoData` before sharing the link with staff.**

---

## 4. Set up your firm (Admin menu)

1. **Masters & Settings → Rate card.** Enter your hourly cost per designation. These rates drive profitability, and staff never see them.
2. **Masters & Settings → Holidays.** Add festival and state holidays for the year. Only national fixed-date holidays are pre-loaded.
3. **Masters & Settings → Non-chargeable codes.** Check the list (training, admin, exam leave and so on).
4. **Clients.** Add clients with code, PAN, GSTIN, CIN and assigned partner.
5. **Users.** Add partners first, then managers, then staff.
   - **Bulk upload:** paste CSV or Excel rows with the columns `UserID, Name, Email, Designation, Role, ReportsTo`.
   - Role is `ADMIN` (partner), `MANAGER` (manager/senior who approves) or `STAFF` (article/staff).
   - **ReportsTo** decides who approves that person's timesheets, expenses and leave.
   - Temporary passwords appear **once**. Click *Download CSV* and hand them out. Everyone must change their password at first login.
6. **Projects → New project.** Choose client, service line, FY, partner, manager, desk file reference, budget hours, fee, deadline and the assigned team.
   - The Project ID is created automatically, e.g. **ABC-SA-FY27-01**. Service codes: DT, GST, SA, CA, ROC, PAY, OTH.
   - Only assigned team members can book time or expenses to a project.
7. **Compliance Calendar.** Indicative statutory due dates for the next 12 months are pre-loaded. Edit them for extensions and link them to Project IDs if you like.

---

## 5. How it works day to day

| Who | What they do |
|---|---|
| Staff / Articles | **My Timesheet:** add rows (project or non-chargeable code + hours in 0.25 steps + task note), then **Submit day**. Claim expenses with a bill photo or PDF. Apply for leave. |
| Managers | **Approvals:** approve or reject timesheets (a reason is required to reject), expense claims and leave. Approved entries are locked. Team dashboard, attendance and reports. |
| Partners / Admin | Everything above, plus users, clients, projects, fees, rate card, profitability, OPE reimbursement (date + UTR), settings and the audit log. |

**Rules built in:**
- No future dates.
- Back-dating is limited to 7 days (setting `BACKDATE_DAYS`). Rejected entries can still be corrected after that.
- A day can't exceed 16 hours (`MAX_HOURS_DAY`), and the app warns above 10.
- Staff can't log time on a day of approved leave.
- Partners with nobody above them are auto-approved.

**Automatic emails (IST):**
- 7 PM on `REMINDER_DAYS` (Mon–Fri by default): "timesheet not filled" reminders.
- 9 AM daily: budget (80%/100%), deadline and compliance alerts to the responsible partner.
- Monday 10 AM: weekly team summary to each manager.

`EMAIL_MODE = AUTO` sends individual reminders when the daily quota allows. Otherwise it switches to one digest per manager. A free Gmail account can email about 100 recipients a day; Google Workspace allows about 1,500. Check the quota and send a test email from **Masters & Settings → Email & reminders**.

**Exports:** Reports & Export → choose a report → Excel, PDF or CSV.

**Audit trail:** every create, edit, delete, approval, login, failed login and export is logged with old and new values (Admin → Audit Log, or the AuditLog tab).

---

## 6. Updating the app later

Edit the files in Apps Script, then go to **Deploy → Manage deployments → ✏️ Edit → Version: New version → Deploy**. The web link stays the same.

If you ever re-run `setup`, it only adds what's missing and never deletes data.

---

## 7. If something goes wrong

| Problem | Fix |
|---|---|
| Admin password lost | In the editor, run **`emergencyResetAdmin`** and read the new temporary password in the log. |
| A user is locked out (5 wrong attempts) | Wait 15 minutes, or Admin → Users → *Reset password*. |
| "The system is busy" | Many people saved at the same moment. Try again after a few seconds. |
| Emails not arriving | Check Masters & Settings → Email, the user's email address, and **Triggers** (⏰ icon in Apps Script) for the three jobs. Run `installTriggers` to recreate them. |
| Downloads blocked on a phone | Use the CSV button, or download from a desktop browser. |
| Receipts | Saved in your Drive folder "Singhi & Co & Affiliates – Time Tracker Files / OPE / <Project ID>". The links open for the owner's Google account. Share that folder with partners who need to view bills. |

**Security notes:**
- Passwords are stored only as salted, stretched SHA-256 hashes.
- Sessions expire after 6 hours of inactivity.
- All permissions are checked on the server, not in the browser.
- Maintenance functions (setup, demo data, admin reset, email jobs) refuse to run unless started by the script owner or the app's own triggers.
- Don't edit the database Sheet by hand while people are using the app. Use the app screens so every change is logged.

---

## 8. Known limits and phase-2 ideas

- **Volume:** Google Sheets handles this comfortably for 75 users for a year or two (≈60,000 timesheet rows a year). Screens may get slower beyond ~150,000 rows. Phase 2: an archive of closed FYs, or moving to a proper database (Firebase/Supabase).
- **Apps Script quotas:** a script can run for at most 6 minutes per call, which is far above what any screen uses. Email quotas are explained above.
- **Phase-2 ideas:**
  - Invoicing from approved hours and recoverable OPE
  - Leave balances and entitlements per year
  - Client portal and document requests
  - WhatsApp reminders
  - UDIN tracking per audit report
  - Two-factor login for partners
