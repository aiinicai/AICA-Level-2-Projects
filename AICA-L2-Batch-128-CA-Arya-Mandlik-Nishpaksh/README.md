> **ICAI AICA Level 2 Capstone Project**  
> Participant: CA Arya Mandlik · ICAI membership no. 638908 · Batch 128  
> Project: Nishpaksh, Independence Confirmation Platform  
> Live app: https://nishpaksh-eight.vercel.app · Presentation deck: `presentation/nishpaksh-presentation.html`  

# Nishpaksh — Independence Confirmation Platform

Nishpaksh helps a firm of Chartered Accountants collect independence declarations, check them
against audit clients, and block anyone who is not cleared from an engagement's audit workspace.
Built as an AICA Level 2 capstone.

> **Disclaimer.** Fictional firm and illustrative data for an academic project. No audit or
> professional relationship with any named company is implied. Nishpaksh is a prototype, not
> professional advice: regulatory references are pointers for the reader and must be read with
> the current text issued by ICAI and the Ministry of Corporate Affairs.

**Live app:** https://nishpaksh-eight.vercel.app (demo accounts below; "Sign in as" needs no password)

## Purpose

Every partner and staff member of an audit firm must confirm their independence: once a year for
the firm, again for each engagement they join, and whenever something changes. Most firms still do
this with Excel sheets and emails, which makes it hard to see who has declared, to spot a holding in
an audit client, and to stop someone who is not cleared from working on the audit.

Nishpaksh puts the whole cycle in one place:

- **Declarations**: annual, new joiner, engagement and prospect questionnaires with a locked undertaking.
- **Holdings**: listed shares picked from the NSE list (never typed), matched automatically against the
  ISINs of every audit client and its group.
- **Conflicts**: routed to the right reviewer (never the person themself), with clarification,
  safeguards, divestment proof or disqualification, all in an append-only history.
- **Gating**: the Audit Workspace (a mock of the firm's audit software) and a clearance API refuse entry
  until the person is cleared.
- **Evidence**: certificates with a SHA-256 fingerprint, a hash-chained audit log, reports and exports
  for peer review.
- **Microsoft 365**: sign-in, email through Microsoft Graph, and new joiners and leavers picked up from
  Entra ID automatically.

## Regulatory mapping

What each part of the app supports. References were checked on 15 Dec 2026 against the sources
linked below.

| Requirement | Reference | Where in Nishpaksh |
|---|---|---|
| Firm policies to keep personnel independent; at least annual written confirmation of compliance with them from all personnel | **SQC 1**, Standard on Quality Control (still in force: ICAI deferred SQM 1 and SQM 2 "until further announcement" at its Council meeting of 30–31 March 2026). The annual confirmation is **paragraph 23** of SQC 1 (as cited in an NFRA inspection report); the questionnaires cite paragraph 23 (Arya's decision, 15 Dec 2026). | Annual campaign (R27), reminders and escalations (R30), annual-first rule (R5) |
| Engagement-level independence and engagement quality control review for listed entities | SQC 1 (engagement quality control review) and SA 220 | Engagement declarations (R20), EQCR mandatory for PIE engagements (R18, R19) |
| Financial interests, loans and guarantees, business, family and personal relationships, recent service, serving as director, employment with the client, gifts | **ICAI Code of Ethics**, independence sections numbered as in the IESBA Code: 510, 511, 520, 521, 522, 523, 524, 420. The questionnaires cite the current 13th edition, *ICAI Code of Ethics 2026* (applicable from 1 April 2026), whose Volume II is converged with the IESBA Code 2024 (Arya's decision, 15 Dec 2026). | Questionnaire questions and their reference line; holdings matching (R6, R7) |
| Non-assurance services to audit clients | **Companies Act, 2013, section 144** (accounting and book-keeping, internal audit, design and implementation of a financial information system, actuarial, investment advisory, investment banking, outsourced financial services, management services; to the company, its holding or subsidiary company); Code of Ethics section 600 | Section 144 block when creating an engagement (R21); prohibited service types flagged in the seed |
| Auditor's relatives may hold securities of the company only up to a face value of ₹1 lakh | **Companies Act, 2013, section 141(3)(d)(i)** read with **Rule 10 of the Companies (Audit and Auditors) Rules, 2014** | Holdings by holder (Self / Spouse / Dependant); every matched holding is reviewed as a conflict, whatever the value |
| Threats, safeguards and documenting the reasoning | Code of Ethics section 120 (conceptual framework) | Approve with safeguards needs at least one safeguard and a written justification (R13) |
| Records kept and protected | SQC 1 (documentation: retained for at least 7 years) | Append-only audit log with hash chain (R34), append-only conflict history (R16), certificates (R33), 7-year retention setting |

Sources: [ICAI: SQM 1 and SQM 2 deferred](https://www.caclubindia.com/news/icai-defers-implementation-of-sqm-1-sqm-2-sqc-1-to-continue-until-further-notice-26400.asp) ·
[NFRA inspection report citing SQC 1 para 23](https://taxguru.in/company-law/deloitte-haskins-sells-llp-audit-quality-inspection-2022-report.html) ·
[ICAI: revised Code of Ethics, 13th edition](https://icai.org/post/revised-code-of-ethics-13th-edition) ·
[ICAI FAQs on Code of Ethics 2026](https://ethics.icai.org/uploads/mt8q1tqa-msxcl9qo-Compilation-of-FAQs-on-Code-of-Ethics-2026.pdf) ·
[Companies Act, 2013, section 144](https://ca2013.com/auditor-not-to-render-certain-services/) ·
[Rule 10, Companies (Audit and Auditors) Rules, 2014](https://ca2013.com/rule/10-10-audit-auditors/)

## Features by role

**Staff** (Senior, Article, Executive): Home with what to do next; annual, new-joiner, engagement and
change declarations with saved drafts; My holdings (picker, Excel template and upload, mark as sold
with proof); reply to a reviewer's question; Audit Workspace that opens only when cleared and says why
not; My declarations, each with its certificate PDF once cleared.

**Manager**: everything Staff has, plus a dashboard of the engagements they manage, engagement
creation (naming an Engagement Partner, R22), clarification requests and recommendations on
conflicts (no decisions, R12), reminders to their teams.

**Partner**: dashboard of their engagements, conflicts awaiting their decision, overdue people on their
teams, their prospects, and a prompt when a prospect waits for their own declaration; engagement
creation with team builder, EQCR and Section 144 checks; conflict decisions (clarify, approve with
safeguards, disqualify, verify divestment); prospects they bring in (all partners declare, convert to
client); reports for the engagements they lead or review as EQCR.

**Risk Partner** (a partner with the flag; label set in Settings): firm-wide Conflict Register,
conflicts of partners and prospects (R11), access-block overrides (R4), questionnaire approvals (R31),
firm-wide reports.

**Managing Partner** (flag): decides conflicts that concern the Risk Partner.

**Admin**: firm dashboard (compliance, overdue, open conflicts, engagements not cleared); Users &
Roles (Microsoft 365 sync, roles and flags); clients and engagements; annual campaign; questionnaire
builder; reports and exports; Settings (firm details, reminders, scheduled jobs), Email Log, Audit Log
and Integrations (Microsoft 365, clearance API key).

Everyone has the top-bar search (people for the Admin; clients, prospects and engagements each person
may see).

## Architecture

```
Browser ──► Next.js 15 on Vercel (Mumbai, bom1)
              │  pages (server components) and server actions
              │  /api/clearance (R36) · /api/jobs/run (scheduled jobs)
              ▼
            Supabase (Postgres 17, Auth, Storage) in ap-south-1
              │  Row-Level Security on every table
              │  every write is a database function that checks the caller and the rule
              │  pg_cron ──► /api/jobs/run with a job key the database keeps to itself
              ▼
            Microsoft 365: Entra ID sign-in (Supabase Azure provider), Graph for users and email
```

- **Rules in one place.** Business rules live in the database functions (so no screen can skip them)
  and in `lib/rules/` as plain functions with tests. No service-role key is used anywhere.
- **Evidence.** Declarations, conflict events, overrides, API calls and the audit log are
  append-only; the audit log is a hash chain checked nightly.
- **Design.** The frozen design stylesheet is ported verbatim into `app/globals.css` (Tailwind
  without preflight), so screens match `design/screens/*.dc.html`.

## Where the project stands

| Phase | What | Status |
|---|---|---|
| 1 | Foundation: database, privacy rules, locked audit log, demo firm, sign-in, role menus | **Done** (tag `Phase-1`) |
| 2 | Clients, engagements (team builder, EQCR, Section 144, roll forward), prospects | **Done** (tag `Phase-2`) |
| 3 | Declarations, holdings, matching and re-check, conflict review, overrides, Audit Workspace gating, clearance API | **Done** (tag `Phase-3`) |
| 4 | Microsoft 365: sign-in, Graph email, joiner/leaver sync, reminders and escalations, scheduled jobs | **Done** (tag `Phase-4`) |
| 5 | Dashboards, certificates with SHA-256, questionnaire builder and approval, reports and exports, log viewers | **Done** (tag `Phase-5`) |
| 6 | Hardening: demo script run end to end with fixes, Playwright journeys, top-bar search, README, secret scan | **Done** (tag `Phase-6`) |
| 7 | Submission: demo video, upload, live check, rotate the Entra secret after grading | **In progress** |
| 8 | Extensions | **Not built** (Arya's decision, 15 Dec 2026). See "Possible extensions" below. |

## Stack

Next.js 15 (App Router, TypeScript) · Tailwind CSS v4 · shadcn/ui conventions · Supabase (Postgres,
Auth, Storage, Row-Level Security, pg_cron, pg_net) · Microsoft Graph · Vercel · Vitest · Playwright.

## Folder layout

```
app/                 pages (login, signed-in area under app/(app)/), API routes
components/          shell (top bar, sidebar, search), screens' shared parts, icons from the designs
lib/rules/           business rules as plain functions, each with tests
lib/data/            data loading for the pages
lib/graph/           Microsoft Graph: Entra ID users and sendMail (app-only)
lib/jobs/            scheduled jobs and the email outbox
lib/pdf, lib/reports certificate, pack and report files (PDF, Excel, ZIP)
lib/supabase/        Supabase clients for the server and middleware
supabase/            migrations (every database change, in order), demo seed stories, local config
scripts/seed/        the demo firm (people, clients, engagements, questionnaires)
data/EQUITY_L.csv    NSE equity list for the ISIN master
docs/                handover notes, development plan, designs, release notes (start at docs/HANDOVER.md)
tests/rules, db,     unit and database tests (Vitest)
  seed
tests/e2e/           end-to-end journeys in a browser (Playwright) and a stand-in for Microsoft Graph
```

## Setup

### Run it on your own computer

Needs Node.js 20+, Docker (for the local Supabase stack) and about 4 GB of free memory.

```
npm install
npx supabase start                       # local Postgres, Auth and Storage in Docker (first run downloads images)
mkdir -p supabase/seed/.generated
DEMO_USER_PASSWORD='Sahyadri@Demo2026' npm run seed:sql > supabase/seed/.generated/seed.sql
npx supabase db reset                    # applies every migration, the demo firm and supabase/seed/local_dev.sql
```

`npx supabase start` prints the local API URL and publishable key. Put them in `.env.local`
(git-ignored):

```
NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:54321
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<the publishable key it printed>
DEMO_USER_PASSWORD=Sahyadri@Demo2026
```

Then `npm run dev` and open http://localhost:3000. The local database has no scheduled jobs
(`supabase/seed/local_dev.sql` removes them so it never calls the live app); use the "Run now"
buttons. Without the Entra settings, Microsoft sign-in and email are off and emails stay in the
Email Log.

### Deploy (how the live app is set up)

1. **Supabase**: create a project (region Mumbai, `ap-south-1`); apply `supabase/migrations/` in order
   (Supabase CLI `supabase db push`, or the SQL editor); run the generated seed SQL once; Authentication →
   URL Configuration: add `https://<app>/auth/callback`; Authentication → Providers → Azure: the Entra
   app's client ID and secret, tenant URL `https://login.microsoftonline.com/<tenant-id>`.
2. **Entra ID**: an app registration with the redirect URI Supabase shows for Azure, application
   permissions `User.Read.All` and `Mail.Send` with admin consent, and a client secret.
3. **Vercel**: import the GitHub repository; set the environment variables below (mark the Entra
   secret Sensitive); every push to `main` deploys. Functions run in `bom1`.
4. Sign in as the Admin → Settings → General: **Load NSE list**, the compliance mailbox, and check the
   scheduled jobs' app URL.

## Demo accounts

All demo accounts use the password **`Sahyadri@Demo2026`** (demo users only, never a real
Microsoft 365 password). On the sign-in page, "Sign in as" signs in without typing it.

| Person | Role | Email |
|---|---|---|
| Neha Joshi | Admin | neha.joshi@sahyadriledger.example |
| CA Vikram Deshpande | Partner · Managing Partner | vikram.deshpande@sahyadriledger.example |
| CA Meera Kulkarni | Partner · Risk Partner | meera.kulkarni@sahyadriledger.example |
| CA Rohit Bapat | Partner · EQCR-eligible | rohit.bapat@sahyadriledger.example |
| CA Anjali Gokhale | Partner | anjali.gokhale@sahyadriledger.example |
| Sameer Patwardhan | Manager | sameer.patwardhan@sahyadriledger.example |
| Pooja Ranade | Manager | pooja.ranade@sahyadriledger.example |
| Aditya Sathe | Staff (Senior) | aditya.sathe@sahyadriledger.example |
| Kavya Iyer | Staff (Senior) | kavya.iyer@sahyadriledger.example |
| Rahul Mehendale | Staff (Article) | rahul.mehendale@sahyadriledger.example |
| Sneha Pawar | Staff (Article, new joiner) | sneha.pawar@sahyadriledger.example |
| Omkar Dhole | Staff (Executive) | omkar.dhole@sahyadriledger.example |

The firm has 17 people: the 12 demo accounts above and the 5 users of the firm's Microsoft 365
test tenant, who sign in with Microsoft and arrive through the Microsoft 365 sync (Arya's decision,
15 Dec 2026; the 35 extra seeded staff were removed with migration 11). The seed creates the 12
demo accounts (1 Admin, 4 Partners, 2 Managers, 5 Staff), 9 clients and
1 prospect, 6 engagements with teams, 13 engagement types and the three questionnaires
(version 1). Four clients are real listed companies, used to show ISIN auto-flagging: Ather
Energy, Bajaj Auto, Persistent Systems and KPIT Technologies (names and ISINs from the NSE
list; their CIN and PAN in the app are masked placeholders). The rest are fictional.


## Environment variables

Copy `.env.example` to `.env.local` (git-ignored) and fill it in. On Vercel the same names go
under Project → Settings → Environment Variables.

| Name | What | Secret? |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL | No |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase publishable key | No |
| `DEMO_USER_PASSWORD` | Password of the seeded demo accounts, used by "Sign in as" | Server-only |
| `ENTRA_TENANT_ID` | Directory (tenant) ID of the firm's Microsoft 365 | Server-only (not secret) |
| `ENTRA_CLIENT_ID` | Application (client) ID of the Entra ID app registration | Server-only (not secret) |
| `ENTRA_CLIENT_SECRET` | Client secret of that app (Microsoft Graph: `User.Read.All`, `Mail.Send`) | **Secret** — mark Sensitive in Vercel |
| `E2E_GRAPH_URL`, `E2E_LOGIN_URL` | Test only: point Microsoft calls at the local mock during the Playwright run. **Never set them on Vercel.** | No |

The Entra client secret is a secret: never commit it or paste it into chat. No Supabase
service-role key is used anywhere: every write goes through a database function that checks the
caller, and the scheduled jobs use a job key that the database generates and keeps to itself.


## Database

Migrations in `supabase/migrations/` are the only way the database changes:

1. `…01_schema.sql` — every table in DEVELOPMENT_PLAN §4.
2. `…02_rls.sql` — Row-Level Security on every table (who may read and change what).
3. `…03_audit_log.sql` — the append-only audit log (R34): every change is recorded and no
   one, not even the database owner, can edit or delete a log row.
4. `…04_isin_loader.sql` — the Admin-only "Load NSE list" action.
5. `…05_clients_engagements.sql` — Phase 2 rules as database functions: client duplicate check
   (R23), engagement creation and Section 144 block (R21, R22), team builder that refuses
   conflicted people (R17, R18), EQCR rules (R19), activation (R20), prospect requests, decision
   and convert (R24–R26). The screens only call these functions, so the rules cannot be skipped.
6. `…06_prospect_owners.sql` — prospects are "brought by" one or more partners; only they (and
   the Risk Partner / Managing Partner, who decide on conflicts) see a prospect's details and
   status, edit, remind or convert it. Other partners see the name and who brought it, and declare.
   Also makes the row-level security checks run once per query instead of once per row.
7. `…07_declarations_conflicts.sql` — Phase 3 rules as database functions: annual campaign and
   new-joiner requests (R27), saved drafts, declaration submission with the locked undertaking
   (R32) and an evidence hash, the annual-first rule (R5), holdings add / import / mark as sold,
   the matching engine on holdings and answers (R6, R7), re-check of clearances when holdings or
   answers change (R8), conflict review: clarification, recommendation, safeguards, disqualify,
   divestment proof (R9–R16), Audit Workspace gating and the Risk Partner's access-block override
   (R1–R4), and the clearance API with its key (R36). Proof files go to the private `evidence`
   storage bucket; only the owner, reviewers and the Risk Partner can open them.

8. `…08_microsoft365_jobs.sql` — Phase 4: emails are queued for Microsoft 365 (`email_log`
   status `queued` → `sent` / `failed`, or `skipped` when every recipient is a demo address);
   reminders and escalations (R30); the Microsoft 365 joiner/leaver sync (R28, R29) and first
   Microsoft sign-in; Users & Roles (one Risk Partner, one Managing Partner, at least one Admin);
   Settings; the quarterly "anything changed?" prompt; the nightly holdings match and audit-log
   check; and the `pg_cron` + `pg_net` schedule that calls `/api/jobs/run` with the job key.
9. `…09_dashboards_reports_certificates.sql` — Phase 5: certificate IDs (`CERT-2627-A-0001`,
   `CERT-2627-E-0142-05`) given once when a declaration is filed and never changed, existing
   declarations numbered in filing order; `certificate_view` and `my_certificates`
   (the public `verify_certificate` was dropped again in migration 10 at Arya's review); questionnaire drafts, save,
   submit, approve & publish and send back, with a published version's questions fixed (R31);
   the audit log hash chain over every entry (existing entries chained in order) and
   `audit_chain_check`; `report_compliance`, `engagement_pack`, `report_certificates` and the
   append-only `report_exports` log (Admin and Risk Partner see the firm, a partner only the
   engagements they lead or review as EQCR); reminders from the dashboards.
10. `…10_remove_certificate_verify.sql` — drops the public `verify_certificate` function (Arya's
    Phase 5 review: no public certificate check for the Capstone).
11. `…11_keep_demo_and_m365_people.sql` — removes the 35 extra seeded staff with their team
    places, requests, declarations and conflicts (Arya's decision, 15 Dec 2026). The audit log
    records each deletion; earlier audit-log and email-log entries stay as they were.
12. `…12_new_joiner_tracker.sql` — `new_joiner_tracker` for the Admin dashboard's "New joiners" card:
    for each person from Microsoft 365 or who joined in the last 90 days, when the declaration was
    sent, the welcome email's status and whether they have declared (R28).
13. `…13_engagement_rechecks.sql` — `engagement_overview` also returns `rechecks` (team members
    whose clearance is "Re-check required", R8), so readiness chips say "1 conflict, 1 re-check"
    instead of counting a re-check as a conflict.
14. `…14_admin_delete.sql` — the Admin can delete a person (Users & Roles, bin icon) or an
    engagement (engagement page, "Delete engagement", the code must be typed). Everything that
    belongs only to them goes too; people who lead clients or engagements, hold the Risk or
    Managing Partner flag, or whose decisions are evidence on others' records are refused. Every
    deleted row is written to the audit log.
15. `…15_admin_delete_client.sql` — the Admin can delete a client ("Delete client" on the client
    page) or a prospect ("Delete prospect"); the name must be typed. Its engagements go exactly as
    an engagement delete, with its prospect declarations, conflicts on it, prospect decisions, ISINs
    and its group if empty. People, holdings and annual declarations stay.

To rebuild the seed SQL: `DEMO_USER_PASSWORD=… npm run seed:sql > supabase/seed/.generated/seed.sql`
(the output folder is git-ignored), then run it in the Supabase SQL editor.

On a local stack (`supabase db reset`), `supabase/seed/local_dev.sql` runs last: it switches off the
scheduled jobs and points them at `http://localhost:3000`, so a local database never calls the live app.

`supabase/seed/demo_stories.sql` adds the independence situations the designs tell (Aditya's
Ather Energy shares, Kavya's clarification, the Mula Mutha prospect with Rohit's family
relationship). It is included in a fresh seed and refuses to run twice. Loaded on the live app
on 13 Dec 2026.

`supabase/seed/demo_phase3.sql` adds the Phase 3 declarations: the annual campaign (10 of 12
submitted; Rahul Mehendale overdue; Sneha Pawar a new joiner), Aditya's other shares, and the
engagement declarations behind each team screen (ENG-0142 Aditya blocked, ENG-0150 three of four
declared, ENG-0151 Kavya's clarification, ENG-0160 waiting on Rahul, ENG-0161 the partner only). Run it after migration 07; it also refuses to run twice.

**ISIN master:** after seeding, sign in as Neha Joshi (Admin) → Settings (bottom of the sidebar) → General → **Load NSE list**
(done on the live app on 13 Dec 2026: 2,648 NSE companies).


## Clearance API (R36)

Other systems can ask whether a person may work on an engagement:

```
GET https://nishpaksh-eight.vercel.app/api/clearance?user=<email>&engagement=ENG-0142
x-api-key: <key>
```

The answer says `cleared` (true or false) and a status: `cleared`, `cleared_by_override` or
`blocked`, with the reasons. It can also be sent as a POST with a JSON body `{user, engagement}`. The Admin
creates or revokes the key at Settings → Integrations; it is shown once and only its hash is
stored. Every call is logged.


## Microsoft 365 (Phase 4)

**Sign-in.** Supabase Auth with the Azure provider, single tenant. "Sign in with Microsoft 365"
goes to Microsoft and back to `/auth/callback`, which links the person to their profile by email:
someone the sync already added is simply signed in; someone new becomes a new joiner (Staff).
Supabase → Authentication → URL Configuration must allow `https://<app>/auth/callback`.

**Email.** Every email the rules create is queued in `email_log`. The app sends it with Microsoft
Graph `sendMail` from the compliance mailbox (Settings → General → Firm details), usually within a
minute. Addresses of the demo firm (`…@sahyadriledger.example`) cannot receive mail: they are kept
in the log only, or (Settings → Integrations → Email → Configure) collected into one copy for a demo
inbox. Five or more recipients go in Bcc.

**Scheduled jobs** (Supabase `pg_cron` → `POST /api/jobs/run` with the job key):

| Job | When |
|---|---|
| Email sending | every minute, only when something is waiting |
| New-joiner and leaver sync (R28, R29) | every 15 minutes |
| Reminders and escalations (R30), quarterly prompt | daily 09:00 IST |
| Holdings match against clients | nightly 02:00 IST |
| Audit log integrity check | nightly 03:00 IST |

Each job also has **Run now** (Settings → General → Scheduled jobs; Users & Roles → Sync; Annual
Campaign → Run reminders now). Every run is listed with its result. The schedule calls the
production URL (setting `jobs.app_url`); preview deployments use the Run now buttons.


## Running the tests

```
npm install
npm test           # all tests
npm run lint
npm run typecheck
```

Database tests (R34 audit log, R35 holdings privacy, ISIN loader) need a local PostgreSQL 16
server where the user may create databases. Set `TEST_DATABASE_URL`, for example
`postgresql://postgres@localhost:54329/postgres?host=/tmp/pgtest`. Each test file creates a
throw-away database, loads a small stand-in for Supabase, applies every migration and drops
it afterwards.

Phase 1 tests: **R34** audit log is append-only · **R35** holdings visible only to the owner,
Admin and Risk Partner · each role lands on the right page and sees only its menu · the seed
matches the designs · NSE list parsing and the Admin-only loader · financial-year label.

Phase 2 tests: **R17** conflicted people cannot be added (Risk Partner override is logged) ·
**R18** EQCR must be an eligible partner outside the team · **R19/R20** activation needs every
member and the EQCR cleared · **R21** Section 144 blocks prohibited services for audit clients and
their group · **R22** engagement creation, roll forward · **R23** duplicate name/CIN/PAN ·
**R24–R26** prospect requests to all partners, not-cleared flow, decision and convert · prospect
ownership (who sees, edits and converts).

Phase 3 tests: **R1–R5** Audit Workspace gating, override and annual-first · **R6–R9** holding
and answer matching, re-check · **R10–R16** clarification, recommendation, safeguards,
disqualification, divestment and who decides (own conflicts go to the Risk Partner) ·
**R32** locked undertaking · **R36** clearance API key · questionnaire rules (visibility,
progress, submit) · holdings upload checks.

Phase 4 tests (Microsoft Graph mocked; nothing calls Microsoft): **R27** one annual request per
person, emails queued · **R28** new Entra ID user → profile, auth account, new-joiner request due
in 7 days, welcome email, Admin alert; first Microsoft sign-in; re-joiners · **R29** disabled or
deleted account → inactive, removed from open engagements, requests cancelled, EP and Admin emailed;
an empty Microsoft 365 list changes nothing · **R30** 7 and 2 days before, due date, every 3 days
after, escalation to the EP at +3 and Risk Partner and Admin at +10, never twice a day, switched-off
steps · job key · Users & Roles rules · Settings · quarterly prompt · email queue, demo addresses,
Bcc, Graph requests and errors, the outbox and the sync end to end with Graph mocked.

Phase 5 tests: **R31** only the Admin or Risk Partner drafts, only the Risk Partner approves (not
their own submission), sending back needs a reason, publishing retires the old version and can ask
for re-declarations, a published version's questions cannot change · **R33** certificate IDs,
verification by ID or fingerprint without signing in (no answers shown), the ID cannot change, who
may open a certificate · the audit chain check and tamper detection · report scoping by role, the
engagement pack, the export log · reminders by team leads only · version comparison and word diff,
audit entries in plain words, report filters and CSV safety · certificate and pack PDFs render.

Phase 6 tests: global search patterns and links; menus without the dropped Rotation Report.

Admin delete tests: only the Admin, not their own account or the last Admin, leads and decision
makers refused, a person's and an engagement's own records removed and nobody else's, audit entries
written, append-only guards back on, the engagement code and the client name must be typed;
a client goes with its engagements and conflicts, its group stays while others are in it.

Total: 26 test files, 333 tests.

### End-to-end tests (Playwright)

Seven journeys click through the real app in a browser, against the local Supabase stack. They follow
the demo script (DEVELOPMENT_PLAN §10):

| File | Journey |
|---|---|
| `00-engagement-controls` | Section 144 block, a conflicted person greyed out in the team picker, EQCR mandatory for a PIE |
| `01-staff-conflict` | Aditya's Ather holding → workspace blocked → partner asks a question → reply → approve with safeguards → re-confirm (R8) → workspace opens |
| `02-holdings-upload` | Excel template filled and uploaded → holding flagged across the client group → partner sees the conflict |
| `03-prospect` | Partner adds a prospect → every partner declares from their dashboard → convert → firm-wide email |
| `04-new-joiner` | New Microsoft 365 user → Sync now → new joiner with a declaration due in 7 days → welcome email sent through Graph |
| `05-search` | Top-bar search for the Admin and for staff |
| `06-evidence` | Run reminders, compliance register (Excel), audit log chain and export, certificate PDF |

```
npx supabase db reset        # a fresh demo firm (the journeys change it)
npm run build
npm run test:e2e             # starts the app and a stand-in for Microsoft Graph, then runs the journeys
```

Microsoft is never called: Playwright starts `tests/e2e/mock-graph.mjs` and the app with fake Entra
settings pointing at it (`E2E_GRAPH_URL`, `E2E_LOGIN_URL`, read only when set; never set them on Vercel).
Never run the journeys against the live app.

## Free-tier cautions

- Supabase free projects pause after a week without activity. Open the app (or the Supabase
  dashboard) before a demo; a paused project is resumed from the Supabase dashboard.
- Supabase free plan: 500 MB database, 1 GB file storage, 50,000 monthly active users. Ample for the
  demo firm; divestment proof files are the only uploads.
- Vercel Hobby is for non-commercial use, which fits an academic project. Server functions run in
  Mumbai (`bom1`), next to the Supabase database.
- `pg_cron` runs the email outbox every minute only when something is waiting, to stay within the free
  plan's limits.

## Possible extensions (not built)

Phase 8 of the plan was dropped on 15 Dec 2026 for lack of time. The extensions are recorded here so
a reader knows what was considered; none is in the app, and their placeholders were removed.

- **CAS statement import.** Upload an NSDL/CDSL Consolidated Account Statement (password-protected
  PDF; the password typed and never stored), extract equity holdings and ISINs, preview, then save.
  Today holdings come from the NSE picker or the Excel template.
- **In-app notification centre.** A bell with an unread count; every email event also creates an
  in-app item that links to the record. Today every notification is an email, listed in the Email Log.
- **Microsoft Teams alerts.** Conflict, escalation and override events posted to a person's Teams chat
  or a compliance channel through Graph (needs `ChatMessage.Send` or channel permissions).
- **Partner rotation and long association.** Years on each client per partner, with alerts to the Risk
  Partner as limits approach (Companies Act section 139 and Code of Ethics section 540). Today only the
  Engagement Partner's start year is recorded on each engagement.
- **Entra ID group-based access.** One security group per engagement; members added only when cleared
  and removed when blocked, so the real audit software can rely on Entra ID. Today the clearance API
  (R36) serves the same purpose for any system that asks.

## Disclaimer

Fictional firm and illustrative data for an academic project. No audit or professional relationship
with any named company is implied. The four real listed companies (Ather Energy, Bajaj Auto,
Persistent Systems, KPIT Technologies) appear only to show ISIN matching, with masked CIN and PAN.
Nishpaksh is not legal or professional advice. The same disclaimer is on the sign-in page, in every
page footer and on every PDF.
