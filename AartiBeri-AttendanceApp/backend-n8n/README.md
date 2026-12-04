# Backend: n8n workflows

Two sanitized exports. Everything private has been removed or replaced by a placeholder.

| File | Purpose |
|---|---|
| `ab-attendance-api.workflow.json` | The single webhook API (POST `/webhook/ab-attendance`) used by the app. 26 nodes. |
| `ab-daily-summary.workflow.json` | Sends the 7 pm Mon–Sat attendance summary to the admins by e-mail. |

## What was removed
Credentials, credential IDs, Google Sheet IDs, the webhook instance address, the e-mail address of the admin, and the two secret values used for login tokens and PIN hashing.

## Set-up steps
1. In n8n choose **Import from file** for each JSON.
2. On every Google Sheets node attach **your own** Google Sheets credential. On the e-mail nodes attach your own Gmail credential.
3. Replace these placeholders (search for them in the workflow):
   - `YOUR_ATTENDANCE_SHEET_ID`: ID of the "AB Attendance" sheet
   - `YOUR_LEAVE_LEDGER_SHEET_ID`: ID of the "AB Leave Ledger" sheet
   - `REPLACE_WITH_YOUR_OWN_RANDOM_TOKEN_SECRET`: a long random string
   - `REPLACE_WITH_YOUR_OWN_RANDOM_PIN_SALT`: another long random string
   - `admin@example.com`: fallback admin e-mail (normally the `AdminEmails` value in the Config tab is used)
4. Create the sheet tabs from `../docs/google-sheet-structure.md`.
5. Activate the workflow and copy the **production** webhook URL into the app's `.env`.

## API operations
Public: `register`, `login`, `status`, `mark`, `history`, `leave_apply`, `leave_cancel`, `leave_my`
Admin only: `admin_dashboard`, `admin_listPending`, `admin_approve`, `admin_reject`, `admin_listStaff`, `admin_setShift`, `admin_resetDevice`, `admin_getConfig`, `admin_setOffice`, `admin_listHolidays`, `admin_addHolidays`, `admin_setDayType`, `admin_deleteHoliday`, `admin_leave_requests`, `admin_leave_decide`, `admin_leave_balances`, `admin_leave_setBalance`, `admin_monthlyReport`

Every call returns JSON `{ ok, code, message, ... }`.
