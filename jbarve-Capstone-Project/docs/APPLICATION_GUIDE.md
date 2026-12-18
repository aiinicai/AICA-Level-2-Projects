# IT Asset Inventory — Business & Technical Guide

A concise overview of the **IT Asset Inventory** platform—covering its business advantages, core ITAM workflows, system architecture, Supabase integration, and user management.

---

## 1. Executive Summary & Business Advantage

Organizations often track laptops, monitors, servers, and peripherals in disconnected spreadsheets. As teams scale, spreadsheets fail—leading to untracked custody during offboarding, missed OEM warranty claims, unmonitored repair expenses, and audit gaps.

**IT Asset Inventory** replaces ad-hoc spreadsheets with a single, role-governed system of record built with **React**, **Express.js**, and **Supabase (PostgreSQL, Auth, Private Storage)**.

### Key Business Advantages

| Business Pillar | Operational Gap Solved | Value Delivered |
|---|---|---|
| **Loss Prevention & Accountability** | Hardware lost during onboarding, transfers, or exits. | Database-enforced **single open custodian** constraint (`assignments_one_open_key`). Inactive staff cannot receive assets, and holders with active assets cannot be deactivated. |
| **Financial & TCO Visibility** | True cost hidden across invoices and repair bills. | Combines purchase price, tax, and cumulative repairs into **Total Cost of Ownership (TCO)** per asset and fleet-wide, with filtered CSV exports for finance. |
| **Proactive Warranty Savings** | Paying for repairs while still under OEM warranty. | Live **30 / 60 / 90-day Warranty Expiry Radar** on the dashboard flags expiring coverage early so IT can claim warranty service or plan replacements. |
| **Maintenance & Vendor Control** | Repeat failures and unmonitored vendor spend. | Tracks repair tickets (`repair`, `preventive`, `upgrade`), open repair duration, and vendor spend, automatically marking assets **Under repair** until closed. |
| **Audit & Compliance Readiness** | No reliable record of who changed what and when. | PostgreSQL triggers automatically log every `INSERT`, `UPDATE`, and `DELETE` with actor attribution into an **append-only, non-editable `audit_log`**. |
| **Fast, Error-Free Onboarding** | Slow, error-prone manual entry of bulk purchases. | **Two-phase Atomic CSV Import** previews and validates every row (serials, types, vendors, dates) before committing all-or-nothing. |
| **Zero-Trust Data Security** | Client-side queries risking exposure of internal records. | **Strict RLS isolation**: browser roles have zero table access; all requests pass through the Express API with JWT + RBAC enforcement. |

### Stakeholder Value
- **IT Operations (`IT Staff`)**: Instant search across tags, serials, custodians, and locations; printable asset tag labels; custom fields per hardware type; one-click issue/transfer/return workflows.
- **IT & Security Leadership (`Admin`)**: 3-tier Role-Based Access Control (`Admin`, `IT Staff`, `Viewer`), invite-only onboarding, instant access revocation (`active = false`), and tamper-proof audit logs.
- **Finance & Procurement (`Viewer` / `Admin`)**: Accurate fleet valuation, vendor purchase/repair rollups, private invoice/warranty document vault, and exportable reports.

---

## 2. How the Application Works

```
[ 1. Procure & Auto-Tag ] ──▶ [ 2. Issue / Transfer ] ──▶ [ 3. Maintain & Move ] ──▶ [ 4. Retire / Archive ]
  • Immutable ID (LAP-0001)     • Single custodian rule      • Open repair status         • Requires return & closed repairs
  • Unique serial per make      • Condition logged           • Location move history      • Full history preserved forever
  • Purchase & warranty         • No future-dated issues     • Private invoice vault      • Admin-only restore if needed
```

### Core Modules
- **Executive Dashboard (`/`)**: Fleet KPIs (active assets, utilization %, total purchase value, open repairs, 90-day warranty radar), interactive status donut chart, asset distributions by type/location, 12-month repair spend chart (Columns/Trend), and CSV export.
- **Asset Registry (`/assets`, `/assets/:id`)**: Auto-generated immutable asset numbers (`LAP-0001`), case-insensitive unique serials per make, configurable custom fields per asset type, printable asset tags, and full custody, location, repair, file, and audit history tabs.
- **Repairs (`/repairs`)**: Filterable maintenance log by open/closed state, vendor, and date range with spend totals.
- **People & Vendors (`/people`, `/vendors`)**: Manage custodians (no login required) and suppliers/service vendors.
- **Atomic CSV Import (`/import`)**: Template download, dry-run validation preview, and single-transaction commit.
- **Settings (`/settings`) — Admin Only**: Configure asset types/custom fields, physical locations, user accounts/roles, and inspect the global audit log.

### System Architecture
```
┌──────────────────────────┐        HTTPS / JSON        ┌──────────────────────────────┐
│  React 19 + Tailwind v4  │ ◄────────────────────────► │  Express 5 API Server        │
│  (client/)               │   Bearer JWT (Supabase)    │  (server/src/)               │
└────────────┬─────────────┘                            └──────┬───────────────┬───────┘
             │                                                 │               │
             │ Sign in / OTP / Password                        │ pg Pool       │ Service Role
             ▼                                                 ▼               ▼
┌──────────────────────────┐                            ┌──────────────┐ ┌──────────────┐
│  Supabase Auth (Client)  │                            │ PostgreSQL   │ │ Supabase     │
│  Publishable Key only    │                            │ (001-003 SQL)│ │ Storage      │
└──────────────────────────┘                            └──────────────┘ └──────────────┘
```
- **Local Demo & Automated Tests**: `npm run demo` and `npm test` run the exact SQL migrations (`001`–`003`) against an in-memory **PGlite** database with auth/storage stand-ins, verified by **21 automated integration tests**.

---

## 3. Supabase Integration & Security Model

Supabase provides three services: **PostgreSQL Database**, **Authentication**, and **Private File Storage**.

1. **Database Schema & Triggers (`supabase/migrations/001_tables.sql`, `002_rules_and_views.sql`)**:
   - Enforces core constraints at the DB level (`assignments_one_open_key`, unique serial per make, warranty/repair date checks).
   - `assign_asset_number()` generates sequential `CODE-0001` IDs; `protect_asset()` locks `asset_number` and `type_id` after creation.
   - `log_change()` triggers record every change across 11 tables using `app.actor_id` and `app.actor_name` injected per transaction (`server/src/lib/db.js`), while `protect_audit_log()` blocks all edits/deletes to `audit_log`.
   - `asset_overview` view aggregates live status, custodian, purchase totals, and repair counts.
2. **Zero-Trust Row Level Security (`003_security_and_storage.sql`)**:
   - RLS is enabled on all 12 tables with **zero client policies**, and all privileges are revoked from `anon` and `authenticated` roles (including views and default privileges).
   - The browser never queries Postgres directly—every request goes through Express, which validates the JWT and role first.
3. **Private File Storage (`asset-files` bucket)**:
   - Configured with `public = false`, a **10 MB** limit, and `application/pdf`, `image/jpeg`, `image/png`.
   - Uploads are verified by file content/magic bytes (`server/src/services/attachments.js`) and served via **60-second signed URLs** (`server/src/lib/supabase.js`).

---

## 4. How Users Are Created & Authenticated on Supabase

Public sign-up is disabled in Supabase Auth (*Authentication > Sign In / Providers > Allow new users to sign up = OFF*). A user can only sign in when they exist in **both** `auth.users` and `public.profiles` with `active = true`.

### A. First Admin (One-Time Setup)
1. In **Supabase Dashboard** → *Authentication > Users > Add user > Create new user*, create the admin's email and password.
2. Update the name and email in `supabase/first_admin.sql` and run it in the **SQL Editor** to link `auth.users.id` to `public.profiles` with `role = 'admin'`.

### B. Inviting Additional Users (Admin UI)
1. Admin opens **Settings > Users > Invite user** with Name, Email, and Role (`admin`, `it_staff`, or `viewer`).
2. `server/src/services/users.js` (`inviteUser`) checks for duplicate emails, calls `supabase.auth.admin.generateLink({ type: 'invite', email })`, and inserts the `profiles` row (rolling back `deleteUser` if DB insert fails).
3. The server returns a one-time hash URL (`<APP_URL>/set-password#type=invite&token=<hashed_token>`) so tokens never appear in server logs.
4. Opening the link loads `SetPassword.jsx`, strips the hash from browser history, verifies the OTP (`supabase.auth.verifyOtp`), and saves the user's password (`supabase.auth.updateUser`).

### C. Request Verification, Password Resets & Revocation
- **Per-Request Auth (`server/src/middleware/auth.js`)**: Validates the `Bearer` JWT via `supabase.auth.getClaims(token)` and checks `profiles.active === true`.
- **Password Reset**: Admin clicks **Password link** in *Settings > Users* (`generateLink({ type: 'recovery' })`).
- **Deactivation**: Unchecking **Can sign in** (`active = false`) immediately blocks all API access; Admins cannot lock themselves out.

---

## 5. Strategic Enhancement Roadmap

To expand the platform further in future phases:
1. **Asset Depreciation & Book Value**: Straight-line / WDV depreciation schedules alongside TCO.
2. **Software License & SaaS Seat Management**: Track license keys, seat counts, and renewal dates.
3. **Automated Alerts & Email Dispatch**: Scheduled reminders for 30/60/90-day warranty expiries, overdue repairs, and automated invite emails.
4. **Mobile QR/Barcode Stocktake Mode**: Camera scan workflow for periodic physical inventory audits.
5. **Employee Self-Service Portal**: Allow custodians to view assigned devices and submit repair requests.
