# Design Brief — Independence Confirmation & Compliance Platform

**For:** Claude Design (screen prototypes only, no code)
**Owner:** Arya (Chartered Accountant). AICA Level 2 capstone project.
**Goal of this phase:** freeze the look and feel, navigation, dashboards and every screen before any coding starts. The screens will later be exported and handed to Claude Code, which will build them to match exactly. Every screen must therefore be specific, realistic and complete, never a vague wireframe.

---

## 1. What the product is

A web application that helps a Chartered Accountancy (CA) firm in India comply with the independence requirements of **SQC 1** (Standard on Quality Control), **SA 200**, **SA 220** and the **ICAI Code of Ethics**.

The firm must obtain:
- an **annual independence declaration** from every person in the firm, every financial year (April–March), and
- an **engagement independence declaration** from every member of an engagement team before work starts.

The platform collects these declarations, records each person's share holdings, **automatically detects conflicts** (for example, a staff member holding shares in a listed company the firm audits), routes conflicts to the right partner for a decision, **blocks uncleared people from the audit workspace**, sends reminders, and keeps tamper-evident evidence for peer review and regulators.

**Product name (placeholder):** Nishpaksh ("impartial").
**Fictional firm:** Sahyadri Ledger & Co., Chartered Accountants, Pune.
**Disclaimer (must appear on the sign-in screen and in the footer of every screen):**
*"Fictional firm and illustrative data for an academic project. No audit or professional relationship with any named company is implied."*

---

## 2. Users and roles

Every person has **one firm role** and may also carry **flags**.

| Firm role | Who | What they mainly do |
|---|---|---|
| **Admin** | HR team | Runs firm-wide compliance: users, clients, annual campaign, reminders, reports, questionnaire drafts, settings. Sees everything. **Cannot approve conflicts.** |
| **Partner** | Partners | Creates clients, prospects and engagements; builds teams; reviews and decides conflicts on their engagements; sees only their own engagements' compliance. |
| **Manager** | Managers | Creates engagements (not clients or prospects), builds teams, sends requests and reminders, can request clarification but **cannot approve or disqualify**. |
| **Staff** | Seniors, articles, executives | Completes own declarations, maintains own holdings, downloads own certificates, sees own status only. |

| Flag | Meaning |
|---|---|
| **Risk Partner** | A Partner with firm-wide authority over conflicts: decides conflicts of partners, approves questionnaire changes, is the only person who can override a block. Label is renamable in Settings. |
| **Managing Partner** | Decides conflicts if the Risk Partner is conflicted. |
| **EQCR-eligible** | Can be assigned as Engagement Quality Control Reviewer. |

**Engagement roles** (on one engagement): Engagement Partner, Manager, Senior, Article, **EQCR** (shown in its own section, mandatory for PIE clients).

---

## 3. Look and feel

**Character:** calm, trustworthy, professional, "audit-grade". Clean and spacious, not decorative. It should feel like a serious compliance tool a partner would trust in front of a peer reviewer.

| Element | Direction |
|---|---|
| Primary colour | Deep navy (around `#1F3A5F`) for the sidebar, headings and primary buttons |
| Surfaces | White cards on a very light cool-grey page background (around `#F5F7FA`) |
| Accent | One accent for links and secondary actions (a clear blue) |
| Typography | Inter for body and UI; a slightly stronger weight or Space Grotesk for page titles and big numbers |
| Corners | Soft (8 px cards, 6 px buttons and inputs) |
| Icons | Clean outline/stroke icons. **No emoji anywhere.** |
| Density | Comfortable tables (44 px rows), generous card padding (24 px) |
| Avoid | Gradient washes, glassmorphism, coloured left-border cards, stock illustrations, decorative charts with no action |

**Status system — use it identically on every screen.** Every status has a colour **and** an icon **and** a text label, so it is never told apart by colour alone.

| Status | Colour | Used for |
|---|---|---|
| Cleared | Green | Declaration submitted, no conflict |
| Cleared with safeguards | Blue | Conflict approved with safeguards |
| Pending | Amber | Declaration not yet submitted (not overdue) |
| Overdue | Orange/red-amber with clock icon | Past due date |
| Clarification requested | Purple | Sent back to the person for more detail |
| Conflict — review needed | Red | Conflict detected, awaiting decision |
| Disqualified | Dark red | Cannot work on that client |
| Resolved – divested | Teal | Shares sold, proof verified |
| Re-check required | Grey with refresh icon | Declaration changed, clearance must be re-checked |
| Blocked | Dark slate with lock icon | No access to the audit workspace |
| Not cleared (prospect) | Red outline | A partner has a conflict on a prospect |

**Accessibility:** text contrast at least 4.5:1, real buttons and form labels, visible focus states, icon-only buttons labelled.

**Canvas:** desktop web app only. Design each screen at **1440 px wide**, height as tall as the content needs. No mobile layouts.

---

## 4. Global layout (every signed-in screen)

**Top bar (full width):**
- Left: hamburger button (collapses/expands the sidebar), product logo mark + "Nishpaksh", firm name in smaller text.
- Centre: global search ("Search people, clients, engagements…").
- Right: notification bell with unread count, current FY pill ("FY 2026-27"), user menu (avatar initials, name, role badge, flags as small tags, "Sign out").

**Left sidebar (collapsible):**
- Expanded: icon + label, grouped sections. Collapsed: icon rail only, tooltips on hover. Show **both states** at least once (one screen expanded, one collapsed).
- The menu differs by role (section 5).
- A separate "My area" group at the bottom for every role: My declarations, My holdings, My certificates.

**Footer:** the disclaimer (section 1) in small grey text.

**Page header pattern:** breadcrumb, page title, one-line description, primary action button(s) on the right.

---

## 5. Navigation by role

| Admin (HR) | Partner | Partner + Risk Partner flag | Manager | Staff |
|---|---|---|---|---|
| Dashboard | Dashboard | Dashboard | Dashboard | Home |
| Users & Roles | Clients | Clients | Clients (view) | Audit Workspace |
| Clients | Prospects | Prospects | Engagements | — |
| Engagements | Engagements | Engagements | — | — |
| Annual Campaign | Conflicts awaiting me | Conflict Register | — | — |
| Conflict Register | Reports | Questionnaire Approvals | — | — |
| Questionnaires | — | Overrides | — | — |
| Reports | — | Rotation Report | — | — |
| Email Log | — | Reports | — | — |
| Audit Log | — | — | — | — |
| Settings | — | — | — | — |
| Integrations | — | — | — | — |
| *My area* | *My area* | *My area* | *My area* | *My area* |

---

## 6. Demo data to use in the designs

Use these consistently across all screens so the prototype tells one story.

**People**

| Name | Firm role | Flags | Notes |
|---|---|---|---|
| Neha Joshi | Admin (HR) | — | Runs compliance |
| CA Vikram Deshpande | Partner | Managing Partner | |
| CA Meera Kulkarni | Partner | Risk Partner | |
| CA Rohit Bapat | Partner | EQCR-eligible | |
| CA Anjali Gokhale | Partner | — | |
| Sameer Patwardhan | Manager | — | |
| Pooja Ranade | Manager | — | |
| Aditya Sathe | Staff (Senior) | — | **Holds shares in Ather Energy Ltd** → conflict story |
| Kavya Iyer | Staff (Senior) | — | Clarification requested story |
| Rahul Mehendale | Staff (Article) | — | Overdue annual declaration → blocked story |
| Sneha Pawar | Staff (Article) | — | New joiner, 5 days left |
| Omkar Dhole | Staff (Executive) | — | Cleared |

**Clients**

| Client | Type | Listed | PIE | Group |
|---|---|---|---|---|
| Ather Energy Ltd | Real listed company | Yes | Yes | — |
| Indrayani Motors Ltd | Fictional | Yes | Yes | Parent of Indrayani Components Pvt Ltd |
| Indrayani Components Pvt Ltd | Fictional | No | No | Subsidiary of Indrayani Motors Ltd |
| Kalyani Agro Foods Pvt Ltd | Fictional | No | No | — |
| Pavana Textiles Ltd | Fictional | Yes | No | — |
| Sinhagad Logistics LLP | Fictional | No | No | — |
| Prospect: Mula Mutha Renewables Ltd | Fictional | Yes | Yes | Status: Prospect |

ISINs shown in designs are **illustrative** (format `INE` + 9 characters, e.g., `INE0AB101012`). Real ISINs are loaded later from the NSE list.

**Engagements (FY 2026-27)**

| Engagement | Client | Type | Engagement Partner | EQCR | Readiness |
|---|---|---|---|---|---|
| ENG-0142 | Ather Energy Ltd | Statutory Audit | CA Anjali Gokhale | CA Rohit Bapat | Blocked — 1 conflict (Aditya Sathe) |
| ENG-0143 | Ather Energy Ltd | Limited Review Q2 | CA Anjali Gokhale | CA Rohit Bapat | Cleared |
| ENG-0150 | Indrayani Motors Ltd | Statutory Audit | CA Vikram Deshpande | CA Rohit Bapat | Pending — 2 of 6 declared |
| ENG-0151 | Indrayani Components Pvt Ltd | Tax Audit | CA Vikram Deshpande | — | Clarification pending |
| ENG-0160 | Kalyani Agro Foods Pvt Ltd | Accounting Outsourcing | CA Anjali Gokhale | — | Cleared |
| ENG-0161 | Pavana Textiles Ltd | Internal Audit | CA Meera Kulkarni | — | Cleared with safeguards |

**Firm numbers for dashboards:** 48 people; annual compliance 81% (39 of 48); engagement compliance 74% (62 of 84 required declarations); 5 open conflicts (oldest 9 days); 9 overdue declarations; 3 engagements not cleared.

No lorem ipsum, no invented statistics beyond these.

---

## 7. Screens

★ = design first (they set the patterns). Each screen lists what it must show and which **states** to draw. Where a screen has important states, draw each state as its own artboard (e.g., "Audit Workspace — blocked" and "Audit Workspace — access granted").

### A. Entry

**1 ★ Sign-in**
- Product name, firm name, one-line purpose.
- Primary: "Sign in with Microsoft 365" button.
- Secondary panel: "Demo accounts" — list of demo users with role badges and a "Sign in as" button each (email/password users for evaluators).
- Disclaimer prominently below.

**2. First sign-in privacy notice** — removed by Arya. Not part of the product.

### B. Dashboards

**3 ★ Admin dashboard** (Neha Joshi)
- Five KPI cards, **every card clickable**: Annual compliance 81% (39/48) with progress bar; Engagement compliance 74% (62/84); Open conflicts 5 (oldest 9 days); Overdue declarations 9; Engagements not cleared 3.
- "Needs action" table: overdue people with due date, days overdue, request type, last reminder, row actions **Send reminder** and **Open**; bulk select + "Remind selected".
- "Open conflicts by age" panel: list with person, client, source (Holding / Answer), age, status chip, "Open" action.
- "Engagements not cleared" panel: engagement, client, partner, readiness chip, "Open".
- Quick actions: Launch annual campaign, Add user, Add client, Run reminders now.
- Show the sidebar **expanded** here.

**4 ★ Partner dashboard** (CA Anjali Gokhale)
- "My engagements" readiness list: ENG-0142 Blocked, ENG-0143 Cleared, ENG-0160 Cleared, each with progress (declared/total) and "Open".
- "Conflicts awaiting my decision": Aditya Sathe — Ather Energy Ltd — Holding detected — 2 days — **Review**.
- "Overdue on my teams": people, engagement, days overdue, **Remind**.
- "My prospects" card (for a Partner who created one).
- Every number and row clickable.
- Also design a **Risk Partner variant** (CA Meera Kulkarni): adds "Partner conflicts escalated to me", "Questionnaire version awaiting approval (v3)", "Overrides this month".

**5 ★ Staff home** (Aditya Sathe)
- Greeting, overall status banner: "You are blocked from ENG-0142 Ather Energy Ltd – Statutory Audit: conflict under review."
- "To do" list: pending declarations with due dates and countdown ("Due in 3 days", "Overdue by 2 days"), each with **Start / Continue** button.
- "My holdings" summary card: count of holdings, last updated, flagged holdings count, "Update holdings".
- "My certificates" list with download buttons.
- Persistent "Update my declaration" button (circumstances changed).
- Show the sidebar **collapsed** here.

### C. Declarations and holdings

**6 ★ Declaration questionnaire** (annual, FY 2026-27, version 3)
- Header: declaration type, FY, questionnaire version, due date, progress indicator by section.
- Sections: Personal details (pre-filled), Financial interests, Holdings (embedded table — links to screen 7), Loans and guarantees, Employment and family relationships, Business relationships, Gifts and hospitality, Non-audit services, Other.
- Question types to show: Yes / No / Not applicable segmented control; a "Yes" answer reveals a required "Give details" text area (show one in this state); date picker; dropdown; file upload; the Code of Ethics reference as small grey text under each question.
- Inline warning when an answer triggers a conflict: "This answer will be reviewed by your Engagement Partner / Risk Partner."
- Final section: **locked undertaking** text — "I undertake to update this declaration immediately if any of my circumstances change during the year" — plus an **unticked affirmation checkbox**; Submit button disabled until ticked.
- Also design the **engagement-specific variant** (shorter, for ENG-0150 Indrayani Motors Ltd, showing the client group: parent + subsidiary).
- Also design the **"Clarification requested" state** (Kavya Iyer): purple banner quoting the partner's question, previous answers pre-filled, flagged question highlighted, button "Update & resubmit".

**7 ★ My holdings**
- Table: Holder (Self / Spouse / Dependant), Company name, ISIN (read-only, auto-filled), Quantity, As of, Status (Held / Divested), Flag (red chip "Matches audit client: Ather Energy Ltd" on one row), row actions Edit / Mark as sold.
- "Add holding" opens a side panel with a **searchable company picker** (type "ath…", list shows company + ISIN + symbol) — ISIN fills automatically, never typed.
- "Download Excel template" and "Upload Excel" buttons; show the **upload result state**: 12 rows read, 11 accepted, 1 rejected (unknown ISIN) with reason.
- Note: "Mutual funds are not listed here. Answer the mutual fund question in your declaration."
- Divestment flow side panel: upload contract note or demat statement, date of sale, quantity; "Submit for verification".

**8. My declarations**
- Tabs: Current, History. Table: type (Annual / New joiner / Engagement / Prospect / Change), FY, engagement, version, submitted on, status chip, actions View / Download certificate / Update.

**9. My certificates**
- List of PDF certificates with certificate ID, SHA-256 fingerprint (shortened with copy button), date, Download.
- Also design the **certificate PDF itself** (A4 portrait page): firm letterhead, Section A person details, Section B answers table, Section C partner review and safeguards, footer with full SHA-256, verification link, disclaimer.

**10. Verify certificate** (public page, no sign-in)
- Input for certificate ID or fingerprint; result card: "Authentic — matches the record filed on 22 Apr 2026", status at the time, current status.

### D. Clients, prospects, engagements

**11. Clients list**
- Filters: status (Active / Prospect / Inactive), listed, PIE, partner, group. Table: name, CIN, listed, PIE, group, engagements count, partner, status. "Add client".

**12. Client detail** (Indrayani Motors Ltd)
- Profile (CIN, PAN, listed, PIE, ISINs), **group tree** (parent → subsidiary), engagements list with readiness chips, **Section 144 panel** ("Prohibited non-audit services blocked for this group: Accounting & bookkeeping, Internal audit, …"), people with conflicts on this client/group.

**13. Add client / Add prospect form**
- Fields: name, CIN, PAN, listed toggle, ISIN picker (multi), PIE toggle, group + relation, status.
- Show the **duplicate warning state**: "A client with this PAN already exists: Pavana Textiles Ltd".

**14. Prospects list + prospect detail** (Mula Mutha Renewables Ltd)
- Detail: proposed services, Section 144 warnings, **partner declarations tracker** (all partners: 3 Cleared, 1 Pending, 1 Conflict → status "Not cleared"), Risk Partner decision box, "Convert to client" button with confirmation ("All 48 users will be emailed to review their declarations").

**15 ★ Engagement detail** (ENG-0142 Ather Energy Ltd – Statutory Audit FY 2026-27)
- Readiness banner at top: red "Blocked — 1 unresolved conflict" (also design the green "Cleared — audit workspace open" state).
- Summary: client, type, period, Engagement Partner, partner start year, PIE badge, progress ring (5 of 6 cleared).
- **Team section** table: name, engagement role, annual status, engagement declaration status chip, due date, actions (Remind, View declaration, Remove).
- **EQCR section** (separate card): CA Rohit Bapat, status; note "EQCR is mandatory for PIE clients".
- Buttons: Add team members, Send requests, Remind all pending, Roll forward to next year, Open Audit Workspace.

**16. Create engagement wizard**
- Steps: Client → Type & period → Engagement Partner (Manager must name one; note "The partner will be notified") → Team → EQCR → Review.
- Show the **Section 144 block state**: selecting "Accounting Outsourcing" for Indrayani Motors Ltd shows a red error: "Blocked under Section 144: the group has an active Statutory Audit for FY 2026-27."
- Team picker state: searchable list where **Aditya Sathe is greyed out** with reason "Open conflict on Ather Energy Ltd", lock icon, "Only the Risk Partner can override."

### E. Conflicts

**17 ★ Conflict review** (Aditya Sathe — Ather Energy Ltd)
- Left: person, engagement(s) affected, source "Holding detected", matched holding (company, ISIN, quantity, holder Self), date detected, declaration snapshot link.
- Centre: **timeline/history** of the conflict (detected → notified → clarification → …), append-only.
- Right: **decision panel** with four actions:
  1. Request clarification (text box).
  2. Approve with safeguards (checklist: Recusal from specific audit area, Independent second partner review, Divestment within N days, Custom) + required justification.
  3. Disqualify (reason).
  4. Verify divestment (shows uploaded proof, "Verify").
- Show the **Manager view** state: decision buttons disabled with note "Only the Engagement Partner or Risk Partner can decide. You can add a recommendation."
- Show the **self-review guard** state: "This conflict concerns a partner. It has been routed to the Risk Partner."

**18. Conflict register** (Admin / Risk Partner)
- Filters: status, client, source, age, partner. Table with all conflicts, status chips, age, decided by, safeguards. Export button.

**19. Overrides** (Risk Partner)
- Table of overrides: type (Access block / Team picker / Section 144), person, engagement, reason, by, date. "New override" form requiring a reason (min 20 characters) with warning text.

### F. Audit Workspace (mock)

**20. Audit Workspace entry**
- **Blocked state:** large lock, "You can't open ENG-0142 yet", reason list ("Your engagement declaration has a conflict under review"), what to do next, contact Engagement Partner button.
- **Blocked (annual missing) state:** Rahul Mehendale — "Your annual declaration for FY 2026-27 is overdue. You are blocked from all engagements." with "Complete now".
- **Access granted state:** simple mock workspace — engagement header, placeholder working-paper folders (Planning, Risk assessment, Fieldwork, Completion).

### G. Administration

**21. Users & Roles**
- Table: name, email, designation, office, firm role, flags, sign-in source (Microsoft 365 / Demo), status (Active / Inactive / New joiner), annual status. Actions: edit role and flags.
- Banner: "Last Microsoft 365 sync: today 09:15 — 1 new joiner found (Sneha Pawar)". Button "Sync from Microsoft 365 now".

**22. Annual campaign**
- Campaign card for FY 2026-27: launched 1 Apr, due 30 Apr, progress bar 39/48, reminders sent, escalations. Buttons: Launch campaign (with confirmation modal), Run reminders now, Export status.
- Reminder schedule display: at issue, 7 and 2 days before, on due date, every 3 days after; escalate to Engagement Partner at +3, Risk Partner at +10.

**23. Questionnaires (builder)**
- List of questionnaires (Annual, Engagement, Prospect) with versions (v1 retired, v2 published, v3 pending approval).
- Builder view: question list with drag handles, type, trigger answer, Code of Ethics reference, conditional rule ("show if Q4 = Yes"), locked undertaking shown as non-editable. Buttons: Save draft, Submit for Risk Partner approval. Toggle "Requires re-declaration now".

**24. Questionnaire approval** (Risk Partner)
- Side-by-side diff of v2 vs v3 (added, changed, removed questions), comment box, Approve & publish / Send back.

**25. Reports & exports**
- Cards for: Firm compliance register (Excel), Conflict register (Excel), Engagement independence pack (PDF), Peer review export (ZIP). Each with filters (FY, partner, client) and Generate button; recent exports list.

**26. Email log**
- Table: date/time, to, subject, template, related record, status (Sent / Failed). Detail drawer showing the email preview.

**27. Audit log**
- Read-only table: time, actor, action, record, before → after summary. Filters. Note: "Entries cannot be edited or deleted."

**28. Settings**
- Sections: Firm details; Financial year & due dates; Reminder schedule; Risk Partner label; Retention period (7 years); Disclaimer text; ISIN master (upload NSE list CSV, last loaded, 2,000+ companies); Scheduled jobs (last runs, Run now).

**29. Integrations**
- Cards with toggles and status: Microsoft 365 sign-in (Connected), Email via Microsoft 365 mailbox (Connected, sender compliance@…), New-joiner sync (Every 15 min), Microsoft Teams alerts (Off), Entra ID engagement groups (Off), Clearance API (API key masked, Regenerate), CAS statement import (Off).

### H. Extensions

**30. Notification centre**
- Bell dropdown and full page: unread/read, grouped by Today / Earlier, each item with icon, text, time and link.

**31. Holdings import from CAS PDF**
- Upload NSDL/CDSL CAS PDF + password field ("not stored"), preview table of extracted equity holdings with match/no-match against the ISIN master, Confirm import.

**32. Partner rotation & long association report**
- Table: partner, client, role, first year, years served, limit, status (OK / Approaching / Exceeded), with filter.

---

## 8. Interaction notes to show in the prototype

- Dashboard cards and table rows open the relevant screens (link them as a clickable prototype where possible: Admin dashboard → Conflict review; Staff home → Questionnaire; Engagement detail → Audit Workspace).
- Destructive actions (Remove member, Disqualify, Override) always open a confirmation dialog stating the consequence.
- Empty states: design one (e.g., "No conflicts awaiting your decision").
- Toast pattern for success: "Reminder sent to 4 people."

---

## 9. Deliverable expectations

1. Batch 1: the ★ screens (1, 3, 4, 5, 6, 7, 15, 17) with their listed states.
2. Batch 2: remaining Entry, Declarations, Clients, Engagements, Conflicts and Audit Workspace screens (2, 8–14, 16, 18–20).
3. Batch 3: Administration screens (21–29).
4. Batch 4: Extensions (30–32) and the certificate PDF page.
5. Organise the canvas with one page per batch, artboards titled "<number> <screen name> — <state>".
6. Keep every colour, status chip, table style and button identical across screens.
