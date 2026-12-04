# ABV Employee Attendance & Payroll Portal

**Submitted by:** CA Abhishek Verma (444887)  
**Author:** CA Abhishek Verma — Anand Behl Verma & Co., Chartered Accountants, Dehradun
**Project type:** AICA Level 2 project — a working, AI-assisted business application now used daily by the firm's staff

A mobile-friendly web app (installable as a PWA) that runs a small Chartered Accountancy firm's staff attendance, leave and monthly salary from one place. Staff check in and out from their phones with GPS. Admins approve requests, mark audit / official-duty days, and the system calculates salary, payslips, annual statements and appointment letters from the attendance record.

---

## What it does

**For employees**
- **GPS check-in / check-out** against the assigned project location (100 m geofence). Checking in from outside is allowed with a reason, and the location is shown to the admin on a map.
- **Requests:** full-day leave, half-day leave, missed check-in / check-out, GPS / internet issue, field visit, Sunday overtime.
- **My workspace** tile dashboard: profile, attendance, leave, requests, payslips, annual salary statement, appointment letter, office rules.
- **Profile photo** upload.

**For admins**
- **Dashboard:** project-wise "today" view (present, late, on leave or duty, absent) and a monthly summary.
- **Multiple projects and admins:** each project admin sees only their own project's staff. Locations can be set by pasting a Google Maps link.
- **Approvals:** correction requests record the actual times in attendance. If no check-in exists, the admin is warned and can approve the day as leave instead.
- **Bulk marking:** leave, official duty or holiday for the whole team on chosen working days, for example when the team goes to a client site.
- **Send mail:** builds a mail to project staff, project owners and extra addresses in Gmail.
- **Employees:** edit details, deactivate, or **mark as left** with a last working day. History is kept, and the person can be restored.
- **Full data backup** to a JSON file.

**Payroll**
- Monthly salary register and payslips. The rules:
  - per-day rate = gross ÷ 26;
  - a 30-minute break is deducted every day;
  - late arrivals are reported, with total late time on the payslip;
  - Sunday overtime is paid at 1.5×;
  - official duty is paid only with a check-in;
  - unapproved absence is unpaid;
  - days before joining or after leaving are unpaid.
- **Month lock:** after salary is paid, the month is frozen. Attendance, adjustments, holidays and salary rates for that month can no longer change, and unlocking requires a reason.
- **Annual salary statement** for the financial year (April–March), plus all payslips of the year and a CSV download.
- Employees see their own payslips only after the month is locked.

**Documents**
- **Appointment letters** on the firm letterhead (2 pages, A4), stored exactly as issued, with acceptance by email. Letters can be withdrawn, with a reason.
- Payslips and statements print as clean A4 PDFs, marked as computer-generated.

---

## How it is built

| Part | Technology |
|---|---|
| Front end | Plain HTML, CSS and JavaScript (no framework), installable PWA with service worker |
| Back end | [Supabase](https://supabase.com): PostgreSQL, Auth (email sign-in link), Storage (photos) |
| Security | Row-level security on every table; all sensitive writes go through `SECURITY DEFINER` database functions with role checks; audit log of every admin action |
| Hosting | Static files on Cloudflare Workers |
| Payroll engine | `portal/payroll.js`, a pure function covered by automated tests |

```
AbhishekVerma-ABV-Attendance-Portal/
├── portal/                  web app (upload these files to any static host)
│   ├── index.html           screens and styles
│   ├── app.js               sign-in, attendance, admin screens
│   ├── payroll.js           salary calculation engine
│   ├── docs.js              appointment letters, annual statements, "My documents"
│   ├── sw.js, manifest.webmanifest, icon.svg
│   └── config.example.js    copy to config.js and add your Supabase details
├── database/
│   ├── migrations/          000_base_schema.sql then 001 … 011, run in order
│   └── rollbacks/           matching undo scripts
└── tests/
    └── payroll.test.js      21 payroll checks (run: node tests/payroll.test.js)
```

---

## Setting it up

1. Create a Supabase project.
2. In its SQL Editor, run `database/migrations/000_base_schema.sql`, then `001` to `011` in order. Each file is additive and has a rollback script in `database/rollbacks/`.
3. Copy `portal/config.example.js` to `portal/config.js` and enter your project URL and **publishable** key. Never use the secret / service-role key.
4. Upload the `portal/` folder to any static host (Cloudflare, Netlify, GitHub Pages and so on).
5. Register yourself in the portal, then make that account the Super Administrator in the database (`role = 'admin'`, `approval_status = 'approved'`).
6. Add an office location (Projects tab), salaries (Salary tab), and approve staff as they register.
7. Optional: add your own logo as `portal/ca-logo.png` for the letterhead. The CA India logo is not included in this repository.

---

## Privacy and data protection

- The location is recorded **only at check-in and check-out**, never in between.
- No real staff names, contact details, salaries or keys are included in this repository. Configuration uses placeholders.
- Each employee sees only their own records. Project admins see only their own project's staff. Salary data is visible only to the Super Administrator.

---

## How it was developed

The first version was built with ChatGPT. It was then extended with Claude (Anthropic) through 11 reviewed database migrations, each tested on a copy of the database before going live after office hours. The work covered:
- security hardening;
- outside-geofence check-ins;
- leave, half-day and Sunday rules;
- multiple admins and projects;
- bulk marking;
- payroll and month locking;
- appointment letters;
- annual statements;
- request approval with times;
- leavers.
