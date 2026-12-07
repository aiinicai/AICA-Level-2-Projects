# AB Attendance: Phone-Based Employee Attendance System

**Submitted by:** CA Aarti Beri, Aarti Beri & Associates, Chartered Accountants, Dehradun
**Programme:** ICAI AICA Level 2: AI project submission

> **No real data is included.** This folder holds source code, a sanitized backend workflow, and the structure of the data store. It contains no staff names, mobile numbers, PINs, attendance records, office location, secrets, credentials or live URLs.

---

## 1. Problem

A small CA firm (5–6 staff, expected to grow) had no simple, trustworthy way to record daily attendance. Start times differ by person (9:00, 9:30, 10:30). Admins travel for client work, and staff sometimes work on holidays. Paper registers and WhatsApp messages are hard to audit and easy to dispute.

## 2. Solution

A mobile-first web app that staff open on their own phone to **Check In / Check Out**. The server checks that they are at the office, applies their personal shift time and a late grace period, and stores the record. Admins get a live dashboard and daily e-mail summary.

## 3. Features

**Staff**
- Self-registration. The system allots the Employee ID. Staff log in only after admin approval.
- One large Check In / Check Out button with a live clock and status card.
- GPS check: attendance is accepted only within a set distance of the office.
- One phone per employee: the account is bound to the phone used at registration, and an admin can reset it.
- Own attendance history (last 30 days) and leave requests, with a view of their own leave balance.

**Admins (two admin accounts)**
- Daily dashboard: Present, Late, Absent, Not in yet, plus a per-person status with the distance from the office.
- Approve or reject registrations, and set each person's shift start time and role.
- Set the office location and allowed radius from the phone itself, and the late grace period (10 minutes).
- Holiday calendar: gazetted holidays, office-closed days, and turning a holiday into a working day. Sunday is the weekly off, and anyone who works on an off day can still mark attendance.
- Leave management: approve or decline requests, set balances, with half days allowed.
- Monthly attendance report, and a **7 pm Mon–Sat e-mail summary** to the admins.
- Reset a person's registered phone.

## 4. Architecture

```
 Staff / Admin phone                    n8n workflow                 Google Sheets
┌────────────────────┐   HTTPS POST   ┌────────────────────┐        ┌───────────────┐
│ React web app      │ ─────────────► │ Webhook "API"      │ ─────► │ Config        │
│ (TanStack Start,   │   {op: ...}    │  - validates input │ ◄───── │ Employees     │
│  TypeScript,       │ ◄───────────── │  - checks token,   │        │ Attendance    │
│  Tailwind)         │    JSON        │    device, GPS     │        │ Holidays      │
└────────────────────┘                │  - reads/writes    │        │ AdminLog      │
                                      │    sheets          │        │ Leave ledger  │
                                      └────────────────────┘        └───────────────┘
                                      ┌────────────────────┐
                                      │ Daily summary      │ ──► e-mail to admins
                                      │ (7 pm Mon–Sat)     │
                                      └────────────────────┘
```

| Layer | Technology | Folder |
|---|---|---|
| Front end | React + TypeScript + Tailwind (TanStack Start), generated with an AI app builder | [`app/`](app/) |
| Back end | n8n workflows exposing one webhook with an `op` field | [`backend-n8n/`](backend-n8n/) |
| Data store | Google Sheets (chosen for ease of admin access and no extra backend or database to maintain) | [`docs/google-sheet-structure.md`](docs/google-sheet-structure.md) |

The front end holds no business data. It talks only to the single webhook, and the browser keeps just a device ID and the login session.

## 5. How AI was used

- **Specification to app.** A detailed written specification (screens, colours, error messages, API contract) was given to an AI app builder, which generated the front end. The specification is kept in [`docs/original-build-prompt.md`](docs/original-build-prompt.md).
- **Backend.** The n8n workflows were designed and built with Claude (Anthropic) through n8n's MCP integration. This covered registration, login, token and device checks, GPS distance calculation, shift-based late logic, holiday handling, leave ledger logic and the e-mail summary.
- **Iterative requirements.** Requirements were refined in conversation, for example per-employee shifts, grace period, holiday overrides, auto-allotted IDs, leave rules, and keeping the scope to what was asked.
- **Human decisions.** The firm's rules came from the owner: one-device-per-employee as the only anti-cheating measure, Sunday off, 10-minute grace, two admins, a single leave balance with half days.

## 6. Repository layout

```
AartiBeri-AttendanceApp/
├── README.md                      ← this report
├── app/                           ← front-end source code
│   ├── .env.example               ← webhook address placeholder
│   └── src/ …
├── backend-n8n/
│   ├── README.md                  ← how to import and configure
│   ├── ab-attendance-api.workflow.json
│   └── ab-daily-summary.workflow.json
└── docs/
    ├── google-sheet-structure.md  ← tabs and column headings only (no rows)
    └── original-build-prompt.md   ← specification given to the app builder
```

## 7. How to run (summary)

1. Create the Google Sheets as described in `docs/google-sheet-structure.md`.
2. Import the two workflows into n8n, attach your own Google Sheets and Gmail credentials, and replace the placeholders (sheet IDs, token secret, PIN salt). See `backend-n8n/README.md`.
3. Activate the API workflow and copy its production webhook address.
4. In `app/`, copy `.env.example` to `.env`, put the webhook address in it, then run `bun install` and `bun run dev` (or `npm install` and `npm run dev`).

## 8. Privacy and data protection

- Personal data (names, mobile numbers, locations, timings) lives only in the firm's own Google Sheet and is never part of this repository.
- PINs are stored only as salted hashes, never in plain text.
- Location is read from the phone only at the moment of Check In or Check Out.
- Only the data needed for attendance is collected. No formal DPDP Act compliance review has been done.

## 9. Known limitations and next steps

- The webhook has no rate limiting, and cross-origin access is open (`*`). A production deployment should restrict allowed origins and add rate limiting.
- The token secret and PIN salt are values inside the workflow code. A hardened version should keep them in n8n credentials or environment variables.
- GPS can be spoofed on a rooted or modified phone. Device binding reduces buddy-punching but does not eliminate it.
- Google Sheets suits a small firm. A larger team would need a proper database.
- Client timesheets and other CA-specific features are deliberately left for a later phase.
