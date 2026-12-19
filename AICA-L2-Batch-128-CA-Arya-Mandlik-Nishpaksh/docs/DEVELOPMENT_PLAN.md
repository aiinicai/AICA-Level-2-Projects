# Independence Confirmation Platform — Development Plan

**Project:** AICA Level 2 capstone (Arya). **Submission deadline:** none — full scope, no features held back.
**Builder:** Claude Code (all code). **Owner / tester:** Arya (non-technical; tests through the browser).
**Plan date:** 13 December 2026 (revised: no deadline). **Source:** Requirements questionnaire (81 questions), answered by Arya.

> **Note for Claude Code:** This file is the single source of truth. Work phase by phase. Do not start a phase until the previous phase's tests pass and Arya has signed off its checklist. If something here conflicts with a later instruction from Arya in chat, follow Arya and update this file.

---

## 0. Scope

There is **no submission deadline**, so the plan builds the **full scope**: every feature Arya agreed to in the questionnaire, plus the extensions that were earlier parked for "later" (§9, Phase 8). Nothing is cut.

How the work is paced instead of by dates:
- **Quality gates, not dates.** A phase is finished only when its automated tests pass and Arya has clicked through its checklist.
- **Core first, extensions after.** Phases 1–7 deliver the complete platform exactly as Arya specified. Phase 8 adds the extensions (CAS statement import, Microsoft Teams and in-app alerts, partner rotation tracking, Entra ID group-based access control). Each extension is switchable in Settings, so Arya's original choices remain the default.
- **Design everything before code.** All screens in §8 are designed and frozen in Claude Design before Phase 1 starts, as Arya originally intended.

---

## 1. Decisions log (from the answered questionnaire)

| Area | Decision |
|---|---|
| Firms | One demo firm only. No firm ID / multi-tenancy. |
| Data | Fictional firm. Clients: mix of fictional names and **real listed companies** (needed to demo ISIN auto-flagging). A disclaimer appears on the login page, in the footer and in the README (see §11). |
| Codebase | Fresh codebase. The earlier build is not copied; its proven rules are restated in §6. |
| Audit platform blocking | Core: mock "Audit Workspace" page inside the app that refuses entry until the user is cleared, plus a clearance API (`GET /api/clearance?user&engagement`) that any external platform could call. Extension (Phase 8): Entra ID security group per engagement, updated automatically. |
| Block type | Hard block. Only the Risk Partner can override, with a written, logged reason. |
| Block scope | Annual missing/overdue → blocked from all engagements. Engagement declaration missing → blocked from that engagement only. |
| Firm roles | Admin (HR), Partner, Manager, Staff. |
| Flags | Risk Partner (label renamable; default "Risk Partner"), EQCR-eligible. One firm role + any flags. |
| Engagement roles | Engagement Partner, Manager, Senior, Article, **EQCR** (separate section on the engagement page). **EQCR mandatory for PIE clients.** |
| HR Admin limits | Runs users, clients, campaigns, reminders and reports. Cannot approve conflicts. Questionnaire changes need Risk Partner approval. |
| Partner's team | People on engagements where the partner is Engagement Partner or EQCR. |
| Holdings visibility | Full holdings visible only to the person, the Admin and the Risk Partner. Partners see status + conflict details for their clients. |
| Managers | Can create engagements under any active client (must name the Engagement Partner, who is notified). Cannot create clients or prospects. **Cannot approve safeguards or disqualify.** |
| Self-review | Nobody reviews their own conflict. Engagement Partner conflicts → Risk Partner. If the Risk Partner is conflicted → Managing Partner (seeded partner flagged as Managing Partner). |
| Sign-in | Real Entra ID sign-in (single tenant) for the 5 real M365 users + Supabase email/password accounts for the rest of the demo firm. See §2. |
| User onboarding | Automatic detection of new Entra ID users → app account created → welcome email from Admin mailbox asking for the annual declaration. Plus manual add in the app. |
| Roles assignment | Inside the app (Admin screen). |
| Leavers | Disabled account → user inactive, records kept, removed from open engagements, Engagement Partner notified. |
| Users without M365 | Out of scope (demo email/password users exist only for demo purposes). |
| Annual cycle | FY April–March; launch 1 April, due 30 April (configurable). New joiners: 7 days; counts as the current FY annual declaration; no engagement assignment until done. |
| Mid-year changes | "Update my declaration" button always visible + quarterly "Anything changed?" prompt. Every update re-checks all open engagements. |
| Dependency | Annual declaration must be complete before any engagement declaration. |
| Prospect → client | On conversion, email **all users** announcing the new client and service type, asking them to check and update their declarations. |
| Declarations | One per engagement per period. "Roll forward last year's team" for recurring work. Mandatory for **all** engagement types. |
| Questionnaires | Detailed annual questionnaire; shorter engagement-specific questionnaire. One engagement questionnaire for all types in the demo. |
| Section 144 | Enforced, including holding and subsidiary companies; warning on prospects. |
| Partner rotation | Core: record the Engagement Partner's start year. Extension (Phase 8): rotation and long-association tracking with alerts. |
| Client record | Name, CIN, PAN, listed flag, ISIN(s), PIE flag, group (parent/subsidiary/associate), status (Prospect/Active/Inactive). Duplicate check on CIN/PAN/name. |
| Prospects | Created by Partners only. Declaration request goes to **all partners, no exceptions**. Conflict → "Not cleared", Risk Partner decides, no hard block on pitching. Visible to creating partner, Risk Partner, partners asked; Admin sees counts only. |
| Holdings | Structured: ISIN, company, quantity, holder (Self/Spouse/Dependant). No mutual funds (one yes/no question instead). Entry by Excel template with a company dropdown (ISIN auto-fills) and by an in-app picker. Never typed free-hand. Extension (Phase 8): import from an NSDL/CDSL Consolidated Account Statement (CAS) PDF. |
| Matching | Exact ISIN match against client and client-group ISINs. ISIN master from NSE equity list. |
| Conflict rules | Trigger model only (question has a trigger answer). **No severity.** |
| Conflict stages | Pending Review → Clarification Requested → Approved with Safeguards / Disqualified / Resolved – Divested; Re-check Required after declaration changes. |
| Divestment | User uploads contract note or demat statement; Engagement Partner or Risk Partner verifies; holdings update. |
| Team builder | Anyone with an open conflict on the client or its group is greyed out with the reason; only the Risk Partner can override. |
| Notifications | Email (Microsoft Graph). Matrix in §7. Extension (Phase 8): in-app notification bell and Microsoft Teams messages, each switchable in Settings. |
| Questionnaire builder | Types: Yes/No/NA, short text, date, dropdown, holdings table, file upload, conditional follow-up. Versioned. Admin drafts, Risk Partner approves. Wording based on ICAI Code of Ethics with section references, reviewed by a partner. Locked "I will update this declaration" undertaking + unticked affirmation. |
| Reminders | At issue, 7 and 2 days before due, on due date, then every 3 days. Escalate to Engagement Partner at +3 days overdue, Risk Partner at +10. Configurable per campaign. |
| Certificates | PDF with name, timestamp, IP, questionnaire version, answers, disposition; SHA-256 stored server-side at submission; public "Verify certificate" page. |
| Audit trail | Append-only table; nobody (including Admin) can edit or delete. |
| Retention | 7 years default, configurable. (Verify the period against SQC 1 / SA 230 before quoting it in the report.) |
| DPDP Act 2023 | **No first sign-in privacy notice** (removed by Arya). Keep role-based holdings access and deletion after the retention period. |
| Database | Supabase (Postgres). |
| Dashboards | Every card, chart segment and row is clickable; Admin and Partner take actions directly from the dashboard (remind, review, open, export). Destructive actions stay off the dashboard. |
| Navigation | Collapsible sidebar (hamburger toggle). Expanded by default on first visit; collapsed state remembered. |
| Devices | Desktop only. |
| Environment | One environment, built to production standards (real auth, real database, real email). |
| Code | Small per-screen components, server-side API layer, one automated test per business rule. Regulatory paragraph references verified before use. |

---

## 2. Answers to Arya's open questions

### Q22 — Use the real M365 tenant when the code goes to GitHub?
**Yes, use the real tenant.** Putting code on GitHub is safe as long as **secrets never go into the repository**:
- Commit only `.env.example` (placeholder values). Real values go in `.env.local` (git-ignored) and in Vercel's environment settings.
- The tenant ID and app (client) ID are not secret, but keep them in environment variables anyway.
- The **client secret** and the **Supabase service-role key** are secret. Before upload, Claude Code runs a secret scan (`git log -p | grep` for key patterns, or `gitleaks` if available) and confirms nothing leaked.
- **After the capstone is graded, rotate (replace) the client secret** in Entra ID.
- Evaluators cannot sign in with your M365 accounts; they use the demo email/password accounts on the live site.

### Q23 / Q24 / Q63 — Only 5 M365 users; can Supabase do it all?
**Use both, each for what it is good at:**

| Need | Use | Why |
|---|---|---|
| Real Microsoft sign-in | **Supabase Auth with the Azure (Entra ID) provider**, single-tenant | Shows genuine M365 SSO for your 5 real users. |
| The rest of the demo firm (partners, managers, staff) | **Supabase Auth email/password users**, seeded by script | No licence needed; unlimited demo users. |
| New-joiner detection | **Microsoft Graph** (app permission `User.Read.All`) polled by a scheduled job | Creating a 6th user isn't needed for the demo: delete and re-create one of your 5 users (or create a free unlicensed user; only sign-in to M365 apps needs a licence, and the account still appears in Entra ID). |
| Sending email | **Microsoft Graph `sendMail`** from the Admin mailbox (app permission `Mail.Send`) | Recipients do **not** need to be in your tenant or licensed. Only the sending mailbox needs a licence. |
| Supabase's own email | **Not used for app emails** | Supabase's built-in sender is limited to 2 emails an hour and only to team addresses. It is fine for nothing here. |

**Demo email trick:** give every demo user an address like `yourname+priya@yourdomain.com`. If plus-addressing is enabled in Exchange Online (check in the Exchange admin centre), all demo emails arrive in one inbox you can show in the video.

### Q77 — Final stack, given the constraints

| Layer | Choice |
|---|---|
| App | **Next.js (App Router, TypeScript) on Vercel Hobby (free)** |
| Database, auth, file storage | **Supabase Free**: Postgres with Row-Level Security, Supabase Auth (Azure provider + email/password), Supabase Storage (divestment proofs, uploads) |
| Microsoft | Entra ID app registration; Graph app-only token for `User.Read.All` and `Mail.Send` (admin consent) |
| Scheduled jobs | **Supabase `pg_cron` + `pg_net`** calling a protected Next.js route `/api/jobs/run` every 15 minutes. (Vercel's free cron runs only once a day.) Every job also has a **"Run now"** button for the demo. |
| UI | Tailwind CSS + shadcn/ui components; lucide icons; Recharts for dashboard charts |
| PDF | `@react-pdf/renderer` (server-side) |
| Excel | `exceljs` (template generation with dropdowns + upload parsing) |
| Tests | Vitest for business rules; Playwright for 4–5 end-to-end journeys |

**Two free-tier cautions for the README:**
- Supabase pauses a free project after **1 week without activity**. Open the app at least every few days until grading finishes, or the evaluators may find it asleep.
- Vercel Hobby allows only daily cron, which is why scheduling runs from Supabase.

### Q5 — Real listed company names
Accepted. Two safeguards:
1. A disclaimer on the login page, in the app footer, in the PDF footer and in the README: *"Fictional firm and illustrative data for an academic project. No audit or professional relationship with any named company is implied."*
2. Keep the "audit client" list small (3–4 real names) and make all conflicts involve fictional people.

### Q46 / Q49 — ISIN selection
Users never type an ISIN. In the Excel template, the user picks the **company name** from a dropdown (searchable in Excel 365) and the **ISIN fills automatically** via a lookup formula. In the app, a searchable picker does the same. On upload the server re-validates every ISIN against the master list and rejects unknown ones.

### Q74 — Navigation
A collapsible left sidebar with a hamburger toggle. Collapsed = icon rail (or fully hidden on narrow windows); state remembered per user.

---

## 3. Architecture

```
Browser (desktop)
   │
   ▼
Next.js on Vercel ──── Server actions / API routes (all business rules live here)
   │                        │                     │
   │                        ▼                     ▼
   │                 Supabase Postgres      Microsoft Graph (app-only)
   │                 + RLS + Storage         ├─ /users (new-joiner sync)
   │                 + Auth                  └─ /users/{admin}/sendMail
   │                        ▲
   └── Supabase Auth ───────┘  (Azure provider for real M365 users,
                                email/password for demo users)

Supabase pg_cron (every 15 min) ──► POST /api/jobs/run  (secret header)
    → reminders & escalations, new-joiner sync, quarterly "anything changed?" prompt
```

**Principles**
- All permission checks run on the server **and** are backed by Row-Level Security in Postgres (defence in depth).
- The browser never holds the service-role key or Graph credentials.
- Every state change that affects independence writes an `audit_log` row in the same transaction.

---

## 4. Data model (Supabase tables)

| Table | Key columns | Notes |
|---|---|---|
| `profiles` | id (= auth user id), full_name, email, designation, office, firm_role (admin/partner/manager/staff), is_risk_partner, is_managing_partner, is_eqcr_eligible, auth_source (entra/demo), entra_object_id, status (active/inactive), joined_on, left_on | One row per person. |
| `settings` | key, value (JSON) | Risk Partner label, FY dates, due dates, reminder schedule, retention years, disclaimer text. |
| `client_groups` | id, name | |
| `clients` | id, name, cin, pan, is_listed, is_pie, status (prospect/active/inactive), group_id, group_relation (parent/subsidiary/associate), created_by, converted_on | Unique on cin, pan. |
| `client_isins` | client_id, isin | A client may have several ISINs. |
| `isin_master` | isin (PK), company_name, symbol, series, source, loaded_on | From the NSE equity list CSV. |
| `engagement_types` | id, name, is_assurance, is_prohibited_nas_for_audit_clients | Seed: Statutory Audit, Limited Review, Internal Audit, Accounting Outsourcing, Tax Audit, Certification, etc. |
| `engagements` | id, client_id, type_id, period (e.g., FY 2026-27), title, engagement_partner_id, partner_start_year, status (draft/active/completed), created_by, rolled_forward_from | |
| `engagement_members` | engagement_id, user_id, engagement_role (engagement_partner/manager/senior/article/eqcr), added_by, added_on, removed_on | EQCR shown in its own section. |
| `questionnaires` | id, kind (annual/engagement/prospect) | |
| `questionnaire_versions` | id, questionnaire_id, version_no, status (draft/pending_approval/published/retired), drafted_by, approved_by, published_on, requires_redeclaration | |
| `questions` | id, version_id, order_no, text, type, options (JSON), trigger_answer, parent_question_id, show_if_answer, code_of_ethics_ref, is_locked | |
| `declaration_requests` | id, kind (annual/new_joiner/engagement/prospect/change), user_id, engagement_id, client_id, fy, due_on, status (pending/submitted/cancelled), created_by, last_reminded_on, escalation_level | |
| `declarations` | id, request_id, user_id, version_id, submitted_at, ip_address, has_conflict, sha256, pdf_path | Immutable after submit; changes create a new declaration. |
| `declaration_answers` | declaration_id, question_id, question_text_snapshot, answer, comment | |
| `holdings` | id, user_id, holder (self/spouse/dependant), isin, company_name, quantity, as_of, status (held/divested), source (manual/excel) | Current holdings register. |
| `holdings_snapshots` | declaration_id, holdings JSON | Holdings as declared at each submission. |
| `conflicts` | id, user_id, client_id, engagement_id (nullable), source (holding/answer), isin, question_id, status, opened_on, closed_on | |
| `conflict_events` | conflict_id, action (opened/clarification_requested/safeguard_approved/disqualified/divested/recheck/override), by_user, notes, safeguards (JSON), proof_path, at | Full history; append-only. |
| `overrides` | id, kind (access_block/team_picker/prohibited_nas), target, reason, by_user (must be Risk Partner), at | |
| `email_log` | id, to, cc, subject, template, related_entity, status, sent_at, error | |
| `audit_log` | id, at, actor_id, action, entity, entity_id, before JSON, after JSON | Insert-only via trigger; UPDATE/DELETE revoked for all roles. |
| `jobs_runs` | id, job, started_at, finished_at, result | Visible on the Admin settings screen. |

---

## 5. Roles and permissions

| Capability | Admin (HR) | Partner | Manager | Staff | Risk Partner (flag) |
|---|---|---|---|---|---|
| See firm-wide compliance | ✅ | — | — | — | ✅ (conflicts) |
| See own engagements' compliance | ✅ | ✅ (EP/EQCR) | ✅ (own engagements) | own only | ✅ |
| Create clients | ✅ | ✅ | — | — | ✅ |
| Create prospects + send partner declarations | — | ✅ | — | — | ✅ |
| Create engagements | ✅ | ✅ | ✅ (names EP) | — | ✅ |
| Add team members / send requests | ✅ | ✅ | ✅ | — | ✅ |
| Send / schedule reminders | ✅ | ✅ | ✅ | — | ✅ |
| View declaration answers | ✅ all | engagement declarations of their team; conflict details only from annual | same as Partner for own engagements | own | ✅ all |
| View full holdings | ✅ | — | — | own | ✅ |
| Request clarification | — | ✅ | ✅ | — | ✅ |
| Approve with safeguards / disqualify | — | ✅ (not own, not partner conflicts) | — | — | ✅ |
| Override a block or greyed-out member | — | — | — | — | ✅ only |
| Draft questionnaire changes | ✅ | — | — | — | ✅ |
| Approve questionnaire changes | — | — | — | — | ✅ only |
| Manage users & roles | ✅ | — | — | — | — |
| Download own certificates | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## 6. Business rules (each one gets an automated test)

**Access & gating**
- **R1** A user with no submitted annual declaration for the current FY (or overdue new-joiner declaration) is blocked from every engagement workspace.
- **R2** A user without a cleared engagement declaration for engagement E is blocked from E's workspace only.
- **R3** "Cleared" = declaration submitted with no conflict, or all conflicts in Approved with Safeguards / Resolved – Divested.
- **R4** Only a Risk Partner can override a block; override requires a reason ≥ 20 characters and writes `overrides` + `audit_log`.
- **R5** An engagement declaration cannot be requested/submitted until the user's annual declaration is submitted.
- **R36** The clearance API answers cleared / blocked (with reason) for a user and engagement, only to callers with a valid API key, and logs every call.

**Conflict detection**
- **R6** On every declaration submit or holdings change, match each held ISIN against `client_isins` of all active clients **and every client in the same group**; each match opens a conflict (holding) unless an open one already exists.
- **R7** Each answer equal to its question's `trigger_answer` opens a conflict (answer) linked to the engagement/client in context.
- **R8** Any change to a user's holdings or annual answers marks their open-engagement clearances **Re-check Required** and notifies the Engagement Partner.
- **R9** Conflict notifications go to: the user, the Engagement Partner(s) of affected engagements, the Admin and the Risk Partner.

**Review & approval**
- **R10** Nobody can review their own conflict.
- **R11** Conflicts of an Engagement Partner (or any partner) route to the Risk Partner; if the Risk Partner is conflicted, to the Managing Partner.
- **R12** Managers can request clarification and add a recommendation note, but cannot approve safeguards or disqualify.
- **R13** Approve with Safeguards requires ≥ 1 safeguard and a written justification.
- **R14** Clarification reopens the user's request with answers pre-filled; resubmission returns it to the reviewer's queue.
- **R15** Divestment: user uploads proof; on verification the holding becomes `divested`, conflict → Resolved – Divested.
- **R16** Every disposition is appended to `conflict_events`; none is ever edited or deleted.

**Teams & engagements**
- **R17** In the team builder, users with an open or disqualified conflict on the client or its group are greyed out with the reason; adding them needs a Risk Partner override.
- **R18** An EQCR cannot also be a member of the same engagement team.
- **R19** A PIE client's engagement cannot be activated without an EQCR assigned and cleared.
- **R20** Adding a member creates a pending engagement declaration request (due in 3 days by default); removing a member cancels their pending requests and keeps history.
- **R21** Section 144: an engagement of a type flagged "prohibited NAS for audit clients" cannot be created for a client — or its holding/subsidiary — that has an active Statutory Audit or Limited Review in the same period, and vice versa. On prospects this is a warning.
- **R22** A Manager creating an engagement must name an Engagement Partner, who is emailed immediately and can reject it.
- **R23** Duplicate client check on CIN, PAN and normalised name before saving.

**Prospects**
- **R24** Creating a prospect sends a prospect declaration request to **every active partner**.
- **R25** Any partner conflict marks the prospect "Not cleared" and notifies the Risk Partner, who records a decision; pitching is not blocked.
- **R26** Converting a prospect to a client emails all active users announcing the client and service, asking them to review and update their declarations.

**Annual cycle & users**
- **R27** The annual campaign creates one annual request per active user for the FY (no duplicates).
- **R28** A newly detected Entra ID user gets a profile, a new-joiner request due in 7 days and a welcome email from the Admin mailbox; the Admin gets an alert.
- **R29** A disabled Entra ID user becomes inactive, is removed from open engagements, and each affected Engagement Partner is emailed.
- **R30** Reminder schedule and escalations follow `settings` (defaults in §1) and never send the same reminder twice on one day.

**Questionnaire & evidence**
- **R31** Publishing a questionnaire version requires Risk Partner approval; old declarations stay linked to their version.
- **R32** The locked undertaking and the unticked affirmation must be present and ticked to submit.
- **R33** On submit, compute SHA-256 over the canonical declaration JSON, store it, print it on the PDF; `/verify/{hash}` confirms the record and shows its status.
- **R34** `audit_log` rejects UPDATE and DELETE for every role (tested directly against the database).
- **R35** Holdings are readable only by their owner, Admin and Risk Partner (tested via RLS).

---

## 7. Notification matrix (email only)

| Event | User | Engagement Partner | Admin | Risk Partner | Others |
|---|---|---|---|---|---|
| Request issued (annual/engagement/new joiner) | ✅ | — | — | — | — |
| Reminder (scheduled) | ✅ | — | — | — | — |
| Overdue +3 days | ✅ | ✅ | — | — | — |
| Overdue +10 days | ✅ | ✅ | ✅ | ✅ | — |
| Conflict detected | ✅ | ✅ | ✅ | ✅ | — |
| Clarification requested | ✅ | — | — | — | — |
| Safeguards approved / disqualified / divested | ✅ | ✅ | ✅ | ✅ | — |
| Partner's own conflict | ✅ | — | ✅ | ✅ | Managing Partner if Risk Partner conflicted |
| Override used | — | ✅ | ✅ | ✅ | — |
| Manager creates engagement | — | ✅ | — | — | — |
| Prospect created | — | — | — | — | All partners |
| Prospect not cleared | creating partner | — | — | ✅ | — |
| Prospect converted to client | — | — | — | — | All active users |
| New joiner detected | ✅ (welcome) | — | ✅ | — | — |
| Leaver removed from engagement | — | ✅ | ✅ | — | — |
| Questionnaire version awaiting approval | — | — | — | ✅ | — |
| Quarterly "anything changed?" | ✅ | — | — | — | — |

---

## 8. Screen list (for the Claude Design phase)

The full, authoritative screen list (32 screens with their states, demo data, look and feel and navigation by role) is in **`design/DESIGN_BRIEF.md`**. The exported designs in `design/` are final: build every screen to match them exactly. Where this plan and the brief disagree on a screen detail, the brief wins; on a business rule, this plan wins.

---

## 9. Phase plan (build + test)

Each phase ends with: (1) automated tests green, (2) a short **"Arya's checklist"** of things to click in the browser, (3) a git commit tagged `phase-N`.

### Phase 0 — Design (all screens)
- Arya designs every screen in `design/DESIGN_BRIEF.md` in Claude Design, ★ screens first.
- Produce a short screen guide: navigation map per role, what each dashboard card opens, and the action available on each screen.
- Freeze look and feel, navigation and the screen guide before Phase 1.
- **Arya's checklist:** every screen approved; navigation map approved for all four roles.

### Phase 1 — Foundation
- Create repo, Next.js + TypeScript + Tailwind + shadcn/ui; folder structure (`app/`, `components/`, `lib/rules/`, `lib/graph/`, `supabase/migrations/`, `tests/`).
- Supabase project; migrations for every table in §4; RLS policies; `audit_log` trigger with UPDATE/DELETE revoked.
- Seed script: fictional firm, ~20 demo users across roles (incl. Risk Partner, Managing Partner, EQCR-eligible), 8–10 clients (3–4 real listed, rest fictional; 1 group with parent + subsidiary; 2 PIE), engagement types, ISIN master (NSE equity list CSV placed in `/data` by Arya), questionnaires v1.
- Auth: email/password demo users first; role-based sidebar.
- **Tests:** R34, R35; each role lands on the right dashboard and sees only its menu.
- **Arya's checklist:** sign in as Admin, Partner, Manager, Staff; check menus.

### Phase 2 — Clients, prospects, engagements, teams
- Clients CRUD with duplicate check (R23), ISINs, groups.
- Engagement creation (R22), team builder with EQCR section (R18, R19), greyed-out conflicted members (R17), roll forward, Section 144 (R21).
- Prospects: create, send to all partners (R24), not-cleared flow (R25), convert (R26 — email stubbed until Phase 4).
- **Tests:** R17–R26.
- **Arya's checklist:** create a client, a PIE engagement without EQCR (blocked), add EQCR, try Accounting Outsourcing on a statutory audit client (blocked), create and convert a prospect.

### Phase 3 — Declarations, holdings, conflicts, gating
- Questionnaire renderer (all question types, conditional logic, locked undertaking — R32).
- Annual, new-joiner, engagement and prospect requests (R5, R20, R27).
- Holdings: picker, Excel template (company dropdown → ISIN lookup) and upload with server validation.
- Matching engine (R6, R7), re-check (R8), conflict lifecycle and review screen (R10–R16), divestment proof upload to Supabase Storage.
- Mock Audit Workspace + gating (R1–R4) + clearance API with an API key (R36).
- **Tests:** R1–R16, R32.
- **Arya's checklist:** as Staff, add a holding in a real listed client (auto-flag appears); as Partner, approve with safeguards; as a Partner with own conflict, confirm it routes to the Risk Partner; try the Audit Workspace before and after clearance.

### Phase 4 — Microsoft 365: sign-in, email, joiners, reminders
- Entra ID app registration (Claude Code gives Arya click-by-click steps): redirect URIs, `User.Read.All` + `Mail.Send` application permissions, admin consent, client secret.
- Supabase Azure provider (single-tenant) for the 5 real users; link to `profiles` by email.
- Graph mail service + all templates in §7; `email_log`.
- Job runner `/api/jobs/run` + `pg_cron` every 15 min: reminders and escalations (R30), new-joiner and leaver sync (R28, R29), quarterly prompt. "Run now" buttons.
- **Tests:** R27–R30 (Graph mocked in tests); one live send to Arya's inbox.
- **Arya's checklist:** sign in with a real M365 account; create a new user in Entra ID, press "Sync now", receive the welcome email; trigger reminders and see them arrive.

### Phase 5 — Dashboards, reports, certificates, questionnaire admin
- Admin and Partner dashboards — everything clickable, actions inline.
- Reports & Excel/PDF exports.
- PDF certificate + SHA-256 + verify page (R33).
- Questionnaire builder + Risk Partner approval (R31).
- Email log and audit log viewer (filter by person, client, engagement, date; export).
- **Arya's checklist:** click every dashboard card; download a certificate and verify it; export the compliance register.

### Phase 6 — Hardening and documentation
- Run the full demo script (§10) end to end; fix bugs.
- Playwright journeys: staff conflict → partner approval → workspace access; prospect flow; new joiner.
- README: purpose, regulatory mapping (verified references), features by role, architecture, setup, environment variables, free-tier cautions, disclaimer, and a section on each Phase 8 extension.
- Deploy to Vercel; final secret scan.

### Phase 7 — Submission
- Record the demo video (§10).
- Upload the project folder to ICAI's GitHub; confirm no secrets; confirm the live URL works with demo accounts.
- After grading: rotate the Entra client secret; keep Supabase active until results.

### Phase 8 — Extensions (build after Phase 6, before Phase 7 if you want them in the video)
Each extension is a separate sub-phase with its own tests and checklist, and is switched on in Settings.
- **8a. CAS statement import:** upload an NSDL/CDSL Consolidated Account Statement PDF (password-protected; the user types the password, which is never stored); extract equity holdings and ISINs; show a preview to confirm before saving. Tests: sample CAS files with known holdings.
- **8b. In-app notification centre:** bell with unread count; every email event in §7 also creates an in-app item; mark read; link to the record.
- **8c. Microsoft Teams alerts:** conflict, escalation and override events posted to the user's Teams chat or a compliance channel via Graph (needs `ChatMessage.Send` / channel permissions — Claude Code gives Arya the consent steps).
- **8d. Partner rotation & long association:** record each partner's years on each client; alert the Risk Partner as limits approach (limits configurable in Settings; verify current Companies Act s.139 and Code of Ethics limits before entering defaults); report screen 29.
- **8e. Entra ID group-based access:** create one security group per engagement; add a member only when cleared, remove on block or removal from team; show sync status on the engagement page. Needs `Group.ReadWrite.All`. Tests: Graph calls mocked, plus one live run on the 5-user tenant.

---

## 10. Demo video script (target 12–15 minutes)

1. **Context (1 min):** SQC 1 + Code of Ethics requirement; problem with manual Excel/email confirmations.
2. **Sign-in (30 s):** real Microsoft 365 sign-in; roles explained.
3. **Admin (2 min):** dashboard; launch annual campaign; "Run reminders now"; new joiner detected from Entra ID and welcome email in inbox.
4. **Staff conflict (2 min):** staff uploads holdings via Excel template; real listed client auto-flagged; emails to staff, partner, Admin, Risk Partner.
5. **Blocking (1 min):** staff opens the Audit Workspace → blocked with reason.
6. **Partner review (2 min):** request clarification → resubmission → approve with safeguards (or divestment proof) → workspace opens.
7. **Engagement controls (1.5 min):** PIE engagement needs EQCR; conflicted member greyed out; Section 144 block.
8. **Prospect (1 min):** partner creates prospect → all partners declare → convert → firm-wide email.
9. **Evidence (1 min):** certificate PDF, SHA-256 verification, audit log, exports.
10. **Extensions (1–2 min, if built):** CAS import, notification bell / Teams alert, rotation report, Entra group created for an engagement.
11. **Close (30 s):** regulatory mapping and summary.

---

## 11. Submission and safety checklist

- [ ] `.env.local` and any secrets are git-ignored; `.env.example` contains placeholders only.
- [ ] Secret scan passed on the full git history.
- [ ] Disclaimer on login page, footer, PDF footer and README.
- [ ] Demo accounts listed in README (passwords for demo users only — never M365 passwords).
- [ ] Live URL works; Supabase project active.
- [ ] Every regulatory paragraph reference checked against ICAI text.
- [ ] Client secret rotated after grading.

---

## 12. Working rules for Claude Code

1. Explain each step to Arya in plain, non-technical language; give click-by-click instructions for anything Arya must do in Microsoft, Supabase or Vercel.
2. Never commit secrets. Never print secret values in chat.
3. Business rules live in `lib/rules/` as plain functions with tests; screens call them, never re-implement them.
4. Keep components small (one screen per file under `app/`, shared parts in `components/`).
5. Write a migration for every database change; never edit the database by hand.
6. After each phase: run all tests, update `README.md`, commit, and give Arya the phase checklist.
7. Do not skip or simplify an agreed feature without Arya's approval. If something proves technically difficult, explain the options in plain language and let Arya choose.
