# Nishpaksh — handover notes

For a Claude session (or a person) picking this project up with only this repository. It
collects what earlier sessions learned and agreed with the owner, Arya, up to **15 Dec 2026**.
Nothing here is secret: no keys, passwords or client secrets are written anywhere in this repo.
Where a value is secret, this file says where it lives instead.

## 1. What this is

Nishpaksh is an independence confirmation portal for a (fictional) firm of Chartered Accountants,
"Sahyadri Ledger": annual / new-joiner / engagement / prospect declarations, listed holdings matched
against audit clients by ISIN, conflict review, gating of an Audit Workspace, certificates, reports,
and Microsoft 365 sign-in, email and joiner/leaver sync. It is Arya's **AICA Level 2 capstone**
for ICAI. Full scope: `docs/DEVELOPMENT_PLAN.md`. Product description: `README.md`.

## 2. Where things are

| Thing | Where |
|---|---|
| Scope, rules R1–R36, data model, phase plan, video script, submission checklist | `docs/DEVELOPMENT_PLAN.md` |
| Designs (55 screens, one shared stylesheet), tokens, brief | `docs/design/` (`README.md`, `DESIGN_BRIEF.md`, `canvas.json`, `screens/*.dc.html`) |
| Release notes and test checklists per phase | `docs/releases/` |
| Demo video run sheet and Phase 7 submission checklist | `docs/releases/phase-7-video-run-sheet.md`, `docs/releases/phase-7-submission-checklist.md` |
| NSE equity list (ISIN master source, 2,648 companies) | `data/EQUITY_L.csv` |
| Database changes, in order | `supabase/migrations/` (01 … 12, described in README → Database) |
| Seed stories run once on live | `supabase/seed/demo_stories.sql`, `supabase/seed/demo_phase3.sql` |
| Business rules as plain functions with tests | `lib/rules/`, `tests/rules/` |

## 3. Stack and hosting

- **App:** Next.js 15 (App Router, TypeScript), Tailwind v4 without preflight (design CSS ported
  verbatim into `app/globals.css`), React 19, `@react-pdf/renderer` for PDFs, ExcelJS, Vitest,
  Playwright.
- **Vercel:** team "Sivol's projects" (`team_7asu4KApbn9O7udnJJd6Ao2q`), project `nishpaksh`
  (`prj_AsFs35sLBi7kk5VaQkhCSh8Cf1hu`). Live URL **https://nishpaksh-eight.vercel.app** (the
  `*-sivol-s-projects.vercel.app` aliases need a Vercel login). Every push to `main` deploys
  production; branches get preview deployments, **which use the live database**. Functions run in
  `bom1` (Mumbai).
  Env vars on Vercel: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`,
  `DEMO_USER_PASSWORD`, `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET` (Sensitive,
  added by Arya, Production + Preview). Values are never in the repo or chat.
- **Supabase:** project "nishpaksh", ref **`hpnfntcuhiqdsvbepmry`**, org "Arya's Org", **free plan**,
  region `ap-south-1`, Postgres 17. Auth (email/password for demo users + Azure provider), Storage
  (private `evidence` bucket), `pg_cron` + `pg_net`. The free plan pauses after about a week idle:
  keep it active until the capstone results are out.
- **Microsoft 365 / Entra ID:** app registration "Nishpaksh Independence Portal", single tenant.
  Application (client) ID `69e3ac9d-26cf-4ea4-9702-da92be7c1a11`, directory (tenant) ID
  `80f3dcb8-eca3-4fca-ae94-5073e1701a21` (not secret). Redirect URI
  `https://hpnfntcuhiqdsvbepmry.supabase.co/auth/v1/callback`. Permissions: delegated `User.Read`,
  `openid`, `email`, `profile`; application `User.Read.All`, `Mail.Send`, admin consent granted.
  Optional claims `email`, `xms_edov`. The client secret was created 13 Dec 2026 with a 12-month
  expiry; its only copies are in Arya's password manager, Supabase's Azure provider and Vercel.
  **Rotate it after grading** (steps in `docs/releases/phase-7-submission-checklist.md`). Graph
  `sendMail` sends from the compliance mailbox set in Settings → General → Firm details.
- **Supabase Auth URL config:** Site URL `https://nishpaksh-eight.vercel.app`; redirect URLs
  `…/auth/callback` for production and `https://*-sivol-s-projects.vercel.app/**` for previews.
- **GitHub:** `sivol3578-cmd/Nishpaksh` (private, created by Arya). Default branch `main`; work goes
  through PRs that Arya asks to squash-merge.

## 4. Run, test and e2e locally

See README → Setup and Running the tests for the full commands. In short:

- `npm install`, then `npx supabase start` (Docker), generate the seed with
  `DEMO_USER_PASSWORD=… npm run seed:sql > supabase/seed/.generated/seed.sql`, then
  `npx supabase db reset`; put the printed URL and publishable key in `.env.local`; `npm run dev`.
  `supabase/seed/local_dev.sql` switches off cron so a local DB never calls the live app.
- **Unit + DB tests:** `npm test` (330 passing, 18 Dec 2026). DB tests need a local PostgreSQL 16
  where the user can create databases and `TEST_DATABASE_URL` set, e.g.
  `postgresql://postgres@localhost:54329/postgres?host=/tmp/pgtest`. In a cloud container this
  server is container-local: recreate it if missing (`initdb` into `/tmp/pgtest`, start it **as the
  `postgres` user** on port 54329). Each test file builds and drops its own database.
- **E2E:** `npm run test:e2e` (7 Playwright specs in `tests/e2e/`) against a **local** Supabase stack
  and a mock Microsoft Graph (`tests/e2e/mock-graph.mjs`, via `E2E_GRAPH_URL` / `E2E_LOGIN_URL`,
  test-only, never on Vercel). Specs depend on a fresh seed and run in order (`00-` first). Mock
  users must use an `onmicrosoft.com` domain, not `.example` (demo domains are skipped by the sync).
- Vitest uses `oxc: { jsx: { runtime: "automatic" } }` (Vite 8) so `.tsx` PDF layouts compile.
- After deleting a route, `rm -rf .next/types` before `npm run typecheck`.

## 5. Migrations and live database changes

- Every change is a new file `supabase/migrations/2026MMDD0000NN_name.sql`. Never edit one that has
  been applied; write a new one. Current last: `…15_admin_delete_client.sql`. 1–14 are applied live (14 on 18 Dec 2026); 15 is applied when Arya asks.
- From a cloud session, `*.supabase.co` is not reachable, so the Supabase CLI cannot push. Live
  changes were made with the **Supabase connector** (`apply_migration` for migrations,
  `execute_sql` for one-off data fixes and run-once seeds). Connect the Supabase connector to the
  org that holds project `hpnfntcuhiqdsvbepmry` before doing this.
- **Approval prompts:** `apply_migration` with `drop` statements of objects that hold data shows Arya
  an approval prompt, which times out after about 60 seconds if unseen. Warn Arya in chat right
  before calling it. Fallback: give Arya the SQL to paste into the Supabase SQL editor. Never rewrite
  a migration just to avoid the prompt.
- `storage.objects` policy DDL may lack privilege (owned by `supabase_storage_admin`), so migration
  07 wraps it in an exception block; do the same for any new storage policy.
- Acting as a user in SQL (used to publish questionnaire v2 on live): set `request.jwt.claims` and
  call the RPC, so the rules and the audit log apply as normal.
- Change the live DB only when Arya has asked for it; preview deploys share the live DB too.

## 6. Security pattern

- **Row-Level Security on every table** (migration 02, tuned in 06 so checks run once per query).
- **Every write is a `SECURITY DEFINER` function in `public`** that checks who is calling and
  enforces the business rule (from migration 05 on). Screens and server actions only call these
  RPCs, so no screen can skip a rule. **No service-role key** exists on Vercel or in code.
- **Audit log** (R34): append-only (no one can update or delete rows, not even the owner), a SHA-256
  hash chain over every entry (migration 09), `audit_chain_check` run nightly. Declarations,
  conflict events, overrides, API calls and report exports are append-only too.
- **Scheduled jobs:** `pg_cron` → `POST /api/jobs/run` with `x-job-key` from `private.job_secret`,
  which the database generates and keeps to itself (not in Vercel or the repo). Cron calls only the
  production URL (setting `jobs.app_url`); previews use the "Run now" buttons.
- **Clearance API** (R36): key created at Settings → Integrations, shown once, only its hash stored.
- **Emails** are queued in `email_log` and sent through Graph. `…@sahyadriledger.example`
  addresses are demo-only: setting `email.demo_addresses` is `log_only` (default) or `redirect`
  (Settings → Integrations → Email → Configure → "Send one copy to a demo inbox").
- Before any upload or submission, run a secret scan (gitleaks found nothing on 15 Dec 2026).

## 7. Deployment gotchas

- **Tags and GitHub releases are created by Arya**, not by Claude: the cloud session's proxy refuses
  tag pushes (403) and release creation. Naming: `Phase-1` … `Phase-6`. Write release notes in
  `docs/releases/phase-N-release-notes.md` for Arya to paste.
- **No route-level `loading.tsx`.** `app/(app)/loading.tsx` made clicks seem to do nothing and left
  decisions stuck pending; it was removed in Phase 6 and replaced by `components/ui/LinkPending`
  (`useLinkStatus`). Do not add one back.
- **Fast tab switching (18 Dec 2026).** Sidebar and section-tab links use `prefetch` (the page is
  loaded ahead), and `next.config.ts` sets `experimental.staleTimes` to 30 s so a page already
  loaded is shown at once when the person comes back to it. Every save goes through a Server
  Action that calls `revalidatePath`, which clears that browser cache, so keep calling
  `revalidatePath` in new actions. The Compliance and Settings links point straight at their first
  tab (`/compliance/annual-campaign`, `/settings/general`) to skip a redirect.
- **PDF fonts:** `@react-pdf` → pdfkit loads its standard fonts from files at run time, which
  Vercel's tracing missed (downloads failed in production). `next.config.ts`
  `outputFileTracingIncludes` adds them for `/certificates/*`, `/conflicts/export`,
  `/reports/export/*`; add any new PDF route there. Also: hyphenation is turned off
  (`Font.registerHyphenationCallback`), long emails wrap after "@" (`emailForPdf`); zero-width spaces
  do not work in react-pdf (it inserts a hyphen).
- `data/EQUITY_L.csv` is traced for `/settings/general` ("Load NSE list").
- Merging: in auto mode a PR merge is blocked until Arya asks in words; with Arya's "merge it",
  `gh api … /pulls/N/merge -f merge_method=squash` works. `Atharva9281` (Arya's GitHub login) is
  not a collaborator on this repo, so PR assignee/review requests fail; that is expected.

## 8. Demo data

- **17 people only:** the 12 sign-in-screen demo accounts (`lib/demo-accounts.ts`; table in README:
  Neha Joshi Admin; Vikram Deshpande Managing Partner; Meera Kulkarni Risk Partner; Rohit Bapat
  EQCR-eligible; Anjali Gokhale; Sameer Patwardhan, Pooja Ranade Managers; Aditya Sathe, Kavya Iyer,
  Rahul Mehendale, Sneha Pawar, Omkar Dhole Staff) **plus the 5 users of the Microsoft 365 test
  tenant**, who sign in with Microsoft and arrive through the sync. The 35 extra seeded staff were
  deleted by migration 11 at Arya's request (15 Dec 2026). **Do not re-add filler staff.** The 5 M365
  users have only pending new-joiner requests and no engagements.
- Demo emails are `first.last@sahyadriledger.example`; the shared demo password is in README (demo
  only, agreed in plan §11) and on Vercel as `DEMO_USER_PASSWORD`. "Sign in as" needs no typing.
- Arya's own Microsoft 365 account was promoted to Admin (via Neha in Users & Roles).
- 9 clients + 1 prospect; four are real listed companies (Ather Energy, Bajaj Auto, Persistent
  Systems, KPIT Technologies; CIN/PAN masked) to show ISIN auto-flagging. Seed dates are relative to
  today. Stories: Aditya's Ather Energy shares (ENG-0142 blocked), Kavya's clarification (ENG-0151),
  Rahul overdue on the annual declaration, Sneha a new joiner, the Mula Mutha prospect with Rohit's
  family relationship. ENG-0161 is partner-only.
- The annual campaign has already been sent to everyone (Launch has nobody left).
- Live questionnaires are on **version 2** (references SQC 1 paragraph 23 and ICAI Code of Ethics
  2026, Arya's decision 15 Dec 2026); v1s are retired.
- The welcome emails of Arya and Sneha failed on 14 Dec (before the Entra secret was added); use
  Remind if needed.

## 9. Phase history and status

| Phase | What | Status |
|---|---|---|
| 1 | Foundation: schema, RLS, audit log, demo firm, sign-in, role menus | Done 13 Dec 2026 (tag Phase-1) |
| 2 | Clients, engagements, prospects (PR #1; migrations 05–06) | Done 14 Dec (Phase-2) |
| 3 | Declarations, holdings, conflicts, gating, clearance API (PR #2; migration 07) | Done 14 Dec (Phase-3) |
| 4 | Microsoft 365 sign-in, Graph email, joiner/leaver sync, reminders, jobs (PR #3; migration 08) | Done 14 Dec (Phase-4) |
| 5 | Dashboards, certificates, questionnaire builder/approval, reports, log viewers (PR #4; migrations 09–10) | Done 15 Dec (Phase-5) |
| 6 | Hardening, Playwright journeys, top-bar search, README, secret scan (PR #5) | Done 15 Dec |
| — | Keep only demo + M365 people (PR #6; migration 11) | Merged 15 Dec |
| — | PDF download fix, sticky top bar and sidebar, Admin "New joiners" card (PR #7; migration 12) | Merged 15 Dec |
| 7 | Submission | **In progress** |
| 8 | Extensions (CAS import, rotation report, etc.) | **Dropped** by Arya, 15 Dec 2026 (no time). Listed in README as possible extensions; placeholders removed from the app. |

Changes agreed along the way (do not undo):
- **Certificate verification removed** (no public `/verify` page; migration 10 dropped
  `verify_certificate`). Certificates still carry a SHA-256 fingerprint.
- **New joiners card** on the Admin dashboard (migration 12 `new_joiner_tracker`,
  `lib/rules/new-joiners.ts`).
- **Engagement compliance card** (Admin dashboard, 16 Dec 2026): counts engagements, not people:
  live engagements whose whole team (EQCR included) has submitted, out of all live engagements.
  It opens `/engagements?decl=pending` (the list's "Declarations" filter). The list has a
  "Declared" column (x of n).
- **Re-check is not a conflict** on screen: the engagement page banner and readiness chip list
  conflicts and re-checks apart, with the re-check reason and date; a declaration page shows
  "Status now" next to what was declared.
- **Admin delete** (18 Dec 2026, migration 14): the Admin can permanently delete a person or an
  engagement, with what belongs only to them. Refused for the Admin's own account, the last Admin,
  Risk/Managing Partner, Client/Engagement/"Brought by" partners, and anyone whose decisions are on
  others' records. A deleted Microsoft 365 user comes back at the next sync if still in Microsoft 365.
  Clients and prospects too (migration 15): the name must be typed; engagements, prospect
  declarations and conflicts on the client go with it.
- Prospects have "Brought by" partners; only they see details and edit/remind/convert; others see
  the name and declare. Risk/Managing Partner keep read access for decisions.
- No audit-client hints in the holding picker; matching only after save. Safeguarded holdings are
  not counted as flagged.
- Design's "New questionnaire" became "Start new version" per questionnaire.
- Manager dashboard adapted from the Partner layout (not drawn in the designs).

**Phase 7 open items (all Arya's):** record the demo video (`docs/releases/phase-7-video-run-sheet.md`;
record engagement controls before the partner approval, because approving Aditya un-greys him);
upload to ICAI's GitHub (method not yet known; offer exact steps once Arya says how ICAI asks);
rotate the Entra secret after grading; keep Supabase active. Offer to restore any live record if a
video take goes wrong. Last checked 15 Dec 2026: production = `main`, sign-in and disclaimer OK, no
runtime errors.

## 10. Arya's working rules and UI preferences

- Plain language, no jargon; click-by-click steps for anything in Entra, Supabase, Vercel or GitHub.
- Phase by phase; no code until Arya gives the go-ahead. End each piece of work with a test checklist
  and release notes in `docs/releases/`.
- Arya says when to merge; Arya creates tags and releases.
- **Lean sidebar, tabs over many links.** Admin sidebar: Dashboard, Users & Roles, Clients &
  Engagements, Compliance (tabs annual campaign / conflicts / questionnaires / reports), My area, and
  Settings pinned at the bottom (tabs general / email log / audit log / integrations). "Clients &
  Engagements" is one link with tabs for Admin, Partners and Managers.
- **Full screen width**, no big blank margins. Top bar and sidebar stay on screen (sticky, ≥820px).
- **Buttons over plain text links** (e.g. "All engagements" is `btn btn-secondary btn-sm`).
- **Whole table rows clickable** (`components/ui/RowLink`), not just a chip.
- Engagements and prospects open in a new tab. One Sign out, in the user menu. Toasts fade. Tables
  fit the screen.
- Test checklists use only the sign-in-screen demo accounts and the 5 Microsoft 365 users.
- Wants real, checked regulatory references with sources; say when a reference needs Arya's check.
