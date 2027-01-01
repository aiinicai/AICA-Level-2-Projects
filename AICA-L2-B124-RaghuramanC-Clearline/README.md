# Clearline — Pluscorp Compliance Workspace (v2.3.1)

A self-hosted local task-management application for SEZ, STPI and FTWZ. Runs with Python 3.10+ using the standard library; no external AI, cloud service, database installation or package downloads are required for single-computer operation. Original branding, dashboard, board, client directory, team register and notes history are retained.

## v2.3.1 update — role names

Manager is now **Power user**, and Staff is now **User**. Administrator is unchanged. Permissions are exactly the same as v2.3; existing internal database role codes are deliberately retained for compatibility. User-facing labels, sign-in test choices, Team management, reports and audit display use the new names.

## v2.3 functionality — shared task register and Power user access

- All signed-in users can see all in-progress and closed tasks, task notes, task-level audit trails and open-item reports. **My tasks** filters the register to your assignments.
- Users can create tasks for anyone (including Administrators), and edit, reassign or close tasks currently assigned to themselves while In Progress. Once reassigned, they lose edit access. Reassignment and closure must be separate actions. Other tasks and closed tasks are read-only.
- Power users can create tasks, edit, reassign, close and reopen any task, including those owned by Administrators. Administration of team members, client masters, settings, account recovery, organisation-level authentication and audit logs, and record deletion remains Admin-only.
- Admin: use Team > Add team member and choose User, Power user or Administrator. For an existing active team member use **Change role**; the user signs in again with the same email and password. Reissue invitations for pending users. Setup administrators retain their role and are now listed as assignable team members.
- The upgrade preserves prior administrator and employee access, task IDs, accounts, password hashes, notes, invitations, sessions and audit records. The earlier database's internal 'manager' role meant Administrator, and is converted to Administrator, not the new Power user role. Setup administrators with a valid email get an assignment ID. If a setup admin email already conflicts with a team member, migration stops rather than linking the wrong identity.
- Task statuses remain In Progress and Closed. All previous features including timestamped changes, email login, invitation-only signup, local password recovery and four open-item reports remain.
- Because all users now see all tasks, notes and task history, confirm that organisation-wide internal access is appropriate under your client confidentiality agreements before adoption.

**Upgrading:** Stop the old server, back up the original folder and live database, and extract the complete v2.3.1 ZIP to a separate local folder. Copy the existing live database to the new folder with both servers stopped, then start the live workspace there. Do not run the old software against the migrated database. Verify the migration on a copy before production cutover.

## 1. Test before using real records

1. Extract this ZIP into a new folder **outside OneDrive, Dropbox and other cloud-sync folders**, e.g. `C:\Pluscorp\Clearline`.
2. Double-click **Start Standalone Test.bat**. It opens a localhost test with fictional data and three quick sign-in buttons. Test records are temporary and are discarded when the test server stops.
3. Try as Administrator. Open Reports, choose each of the four report types, generate a report and export CSV. Under Team, add a fictional employee with their name and unique fictional email, and copy the invitation code. For an existing sample employee, use Authorise sign-up or Reissue invitation.
4. Sign out, select Sign up, use the invited email and code, create a password (15–128 characters) and sign in. Test self-allocation, allocating a new task to another employee, editing your own pending task and marking it Closed. The task stays visible to everyone as a closed, read-only task for Users. Try opening an assignment belonging to another employee and confirm that users cannot save changes. Try assigning and reassigning an open task to the Administrator.
5. Sign in as Power user and change an Administrator-owned task; verify that you cannot access Team, Settings or record deletion. Sign out and return as Administrator to check the complete register and task audit trail. Test Forgot password, generate a reset code in Team, and reset the fictional account password.

## 2. Live local workspace

**For a fresh installation:** in the extracted folder, double-click **Setup Administrator.bat**. Enter your work email, full name and strong password when prompted. Then double-click **Start Live Workspace.bat**; the browser opens at 127.0.0.1:8765. Create real clients, team members and tasks only after testing. Python must be installed and available on PATH.

**For migration:** stop the old application first. Make a separate, encrypted/appropriately protected local backup of its entire folder and database (including any SQLite sidecars; the old server must be stopped). Copy the existing `workspace.sqlite3` file to the extracted new folder before starting the live app; do not move or overwrite the original. Schema and role migration run automatically on startup. Do not open the migrated database with v2.2. Existing task IDs and records are retained. Existing valid email logins continue to work. Legacy non-email usernames are no longer accepted. The admin must use Team > Authorise sign-up / Reissue invitation to supply a real email to any legacy employee with Email required. If the original setup admin used a non-email username, use Setup Administrator.bat to create an email-based setup administrator and then remove the legacy setup login through Settings. Existing temporary-password accounts with valid emails can finish their password-change flow. Verify the migration on a copy before cutover.

The default live database is `workspace.sqlite3` in this folder. Optionally specify a dedicated local location when running both setup and the server:

```
python server.py --database "C:\Pluscorp\Data\workspace.sqlite3" --setup-admin
python server.py --database "C:\Pluscorp\Data\workspace.sqlite3" --open
```

All task records, clients, employees, accounts, passwords (salted hashes), notes, sessions, invitations and password reset codes (hashed), and event logs are persisted in the local SQLite database. Task IDs use the existing SQLite AUTOINCREMENT key, displayed as ACT-001, ACT-002, etc.; deleted numbers are not reused. IDs may have gaps and are unique within a workspace/database, not across independent installations.

## 3. Identity and permissions

- Admin manages clients and employees, creates/edits/assigns all tasks, sees all in-progress and closed tasks, exports organisation-wide reports, and reviews authentication and record-change logs.
- Power users have the same task editing and assignment access as Administrators (including closed tasks), but cannot manage master data, accounts, settings, global logs or delete records.
- Users view all tasks, notes and task-specific audit trails, including closed tasks, and can create assignments for any listed team member including an Admin. Users may edit, reassign or close their own in-progress assignments only. All roles have organisation-wide open-item reports. No separate reviewer or approval step. Only Admin receives account management details.
- Active accounts can be promoted or demoted via Team > Change role, which revokes existing sessions without changing passwords. Changes are audited. Setup administrators cannot be demoted by this mechanism. Invited and legacy nonregistered roster members remain selectable for assignment as in v2.2.
- Admin: Team > Add team member. Enter full name, unique work email and access level; the system generates the invitation code automatically, and deliver it privately to that person via an approved channel. Only an invited email with the valid single-use code can sign up. The code expires after 7 days; it is not stored in plaintext. Reissue invitation to change or re-activate an account; this invalidates current sessions and suspends existing login until the person signs up again. For forgotten passwords, use the separate recovery flow instead. No email is sent automatically.
- Passwords are stored with unique salts using PBKDF2-HMAC-SHA256 (600,000 iterations). Server-side checks enforce identity and task ownership. Authentication cookies are HTTP-only, SameSite=Strict, expire after eight hours, and are Secure with the HTTPS shared configuration.
- Audit history displays the latest 500 authentication events and 500 change events separately. The full log remains in SQLite. Authentication events include invitation issuance, registration success/failure, sign-in success/failure, logout, password reset requests, code issuance, reset successes/failures and password-change success. No plaintext password or invitation code is saved in those logs. Task create, edit, closure, deletion and linked-record changes have an actor, timestamp and before/after records. Earlier records cannot retroactively have historical events reconstructed.

## Password recovery (local-only)

1. On Sign in, select Forgot password. Enter the registered work email and choose Request reset code. A generic confirmation is shown whether or not the email is registered.
2. Contact the administrator through an approved office channel. The administrator refreshes Team, identifies the Reset requested account, verifies the person's identity independently, and selects the reset-code button. Setup admin accounts with valid email are also available through Team.
3. The administrator privately shares the generated code with the verified user. It expires in 30 minutes, is single-use, and is stored only as a hash. Reissuing invalidates the previous code.
4. On Forgot password, select I have a reset code (or proceed from the request screen). Enter the registered email, code, new password and confirmation. The password hash is updated in the database, all existing sessions are revoked, and the user can sign in using their new password. The old password and used code no longer work.
5. If the only setup administrator forgets their password, the authorised host operator uses Setup Administrator.bat on the trusted host (with the same live database) to reset the email-based setup admin password. No external recovery service or automatic email is configured.

## 4. Reports

The four open-item reports are grouped by Client, User, Criticality (High/Medium/Low), and Task status (In Progress, the sole remaining open classification). Closed tasks are excluded. Group summaries show pending and overdue counts; detail rows include Task ID, title, client, owner, deadline, category, program and status. Optional filters include date range, program, location, category and search. Export produces an Excel-compatible CSV including grouping and note history.

## 5. Office-network deployment

The one-PC launcher listens on loopback (not accessible from other computers). For 25 staff, use one always-on office host with a local persistent disk and one central database; **do not run separate copies against separate databases or open the raw database file over a network share**. The shared configuration still binds to loopback; an IT administrator must configure a trusted HTTPS reverse proxy, approved internal hostname/DNS and office-network firewall access. Do not expose it publicly. Example with a separately configured internal HTTPS host:

```
python server.py --shared-url https://clearline.example.com
```

Configure the reverse proxy to forward the exact hostname to 127.0.0.1:8765; ensure the chosen certificate is trusted by every client and is managed according to office policy. Keep the database and backups under restricted OS permissions (and encrypted disk/backups), avoid cloud sync, and arrange scheduled backups and a tested restore. Use SQLite's backup API or stop the application before copying its database. Regularly patch Python/OS and perform security and load testing before rolling out live client data. This prototype is not audited or certified for production regulatory use.

## 6. Local verification

```
python -m unittest -v test_shared.py
node --check app.js
node test_reports.js
```

Node is needed only for the optional JavaScript tests, not to run Clearline. The server tests cover migration, account/role permissions, invitation enforcement, task creation/closure, concurrent IDs, local persistence, task-level timestamped history and password-reset security. The JavaScript tests verify report grouping, closed exclusions, filtering and CSV escaping.

Known limitation: the installed browser launcher was missing its executable, so visual/browser-level verification must be completed with the standalone test before production use.
