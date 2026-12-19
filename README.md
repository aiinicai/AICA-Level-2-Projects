# EPFO Employee Attendance, Payroll & PF Compliance System

Self-hosted web app (Node.js 22.13+ with its built-in SQLite; no compiler or Visual Studio needed). Separate Employer/Admin and Employee portals, mobile-responsive.

## Run
    npm install
    npm start            # http://localhost:3000  -> first visit asks you to create the employer account
    npm test             # 13 rule tests + end-to-end API test

**GPS and camera only work on HTTPS (or localhost).** For real use put it behind HTTPS (nginx/Caddy) and set:
`HTTPS_ONLY=1 TRUST_PROXY=1 PORT=3000 DATA_DIR=/var/hrms` (and optionally `SESSION_SECRET`).

## Business rules implemented
| Rule | Implementation |
|---|---|
| Full day | >= 6 h worked in the day (setting `full_day_hours`) |
| Half day | > 0 and < 6 h |
| Daily potential OT | hours above 8.5 in a day, recorded separately |
| Monthly minimum | 8 x working days of the month (default = days - Sundays - holidays; overridable per month) |
| Payable OT | max(0, actual monthly hours - 8 x working days) - only when positive. Optional stricter cap at potential OT |
| OT rate | (Basic+DA or Gross) / (working days x 8) x multiplier (default 2x), or per-employee override / fixed Rs./hr |
| Sundays | Policy: always paid / unpaid / paid if enough paid days that week. Sundays inside leave periods are counted as leave days (toggle) |
| Paid leave | Yearly quota + opening balance, deducted day by day at approval; excess days become unpaid |
| EPF | Employee 12%; employer 12% split EPS 8.33% (max Rs.1,250) + EPF 3.67%; EDLI 0.5%; admin 0.5% (min Rs.500); wage ceiling Rs.15,000 (or on actual wages if opted); on earned Basic+DA; all rates editable |
| ECR | `ECR_<month>.txt` in `#~#` format, plus challan split by A/c 01, 02, 10, 21 |

## Attendance workflow (default: simple mode)
1. Employee taps **Check In / Check Out** in their panel (no GPS or camera; time is set by the server).
2. Employer reviews days under **Attendance approvals**, can correct hours (e.g. forgotten check-out), then approves or rejects. Only approved days are paid.
3. Overtime: the monthly formula gives the eligible hours; the employer approves (or reduces / rejects) them on the **Payroll** page. Unapproved overtime is not paid.
4. A month cannot be finalized while any day or overtime request is waiting.
Settings let you switch to **strict mode** (GPS + selfie + registered phone) or turn either approval off.

## Anti-proxy attendance (strict mode)
Server-side time only; live GPS (high accuracy, fresh reading <= 3 min, accuracy <= 100 m); geofence around office locations;
one registered device per employee; live selfie per punch; impossible-travel check; punch cooldown; IP/user-agent logged;
attendance rows are append-only (database triggers block UPDATE/DELETE) and hash-chained - "Verify record integrity" detects tampering.
Corrections are separate, reasoned, audited adjustments by the employer. Browsers cannot detect all GPS-spoofing apps; the selfie,
device binding and flags are the compensating controls - review flagged punches.

## History & backup
Salary structures are effective-dated. Finalizing a month snapshots payroll and settings and locks that month. Daily automatic
SQLite backups (last 30 kept) + manual backup/download. To restore, stop the app and replace `data/hrms.db` with a backup file.

## Please verify before relying on it for filing
Statutory EPF limits and rates change by notification; they are editable under Rules & settings. Have your payroll/compliance
professional validate the first month's ECR before uploading to the EPFO portal.
