# Software Requirements Specification (MVP)

Project: CA Office Notice Intake and Task Dashboard
Version: 0.1 (draft for approval) · 15-12-2026
Status: Planning only. No application code written.

## 1. Purpose

A LAN-only web application for an Indian CA firm handling income-tax search and seizure, assessment, reassessment, penalty and appeal work. It:

1. Collects incoming **notices and orders from tax authorities** from 2 to 3 Gmail IDs, an Incoming Notices folder, and manual upload.
2. Reads only those notices (text extraction, OCR, rules, optional AI) to propose the assessee, case, section, dates and filing folder.
3. Puts every proposal in a **Notice Verification Inbox** for one-click human approval.
4. Files the approved notice in the document vault and creates a case and task.
5. Tracks tasks, owners and deadlines on dashboards, sends a daily 08:30 email, and keeps an append-only audit trail.

It never reads, OCRs, hashes beyond a basic copy, or sends to AI any seized material, panchnama, annexure, statement, working paper or client record.

## 2. Users and scale

| Group | Count today | Design target |
|---|---|---|
| Partners | 4 | |
| Seniors | 2 | |
| Juniors | 2 | |
| Technical admin | 1 (may be a partner) | |
| Total concurrent | 8 | 20 users |

Roles and visibility are defined in [PERMISSIONS.md](PERMISSIONS.md).

## 3. Scope

### 3.1 In scope (MVP = Phases 1 to 4)

| ID | Area | Phase |
|---|---|---|
| F-AUTH | Login, roles, lockout, session timeout, login history | 1 |
| F-AUD | Append-only audit log | 1 |
| F-MST | Masters with Excel template and bulk upload | 1 |
| F-CASE | Case register | 1 |
| F-NOT | Notice register (manual form in Phase 1) | 1 |
| F-TASK | Tasks, workflow, history, completion evidence | 1 |
| F-DASH | Office, partner and staff dashboards | 1 |
| F-VLT | Document vault with versions, hash, access log, search | 2 |
| F-FLD | Folder poller with No-Read Zones and notice gate | 2 |
| F-PIPE | Validate, dedupe, extract, OCR, rule extraction | 2 |
| F-VER | Notice Verification Inbox and Unclassified queue | 2 |
| F-MAIL | Gmail IMAP read-only intake (up to 5 IDs) | 3 |
| F-AI | Optional AI (Gemini / Ollama) with masking and schema validation | 3 |
| F-QST | Questionnaire tracker per question | 3 |
| F-DLY | Daily 08:30 emails, deadlines, escalation | 4 |

Phase 5 (typed registers) and Phase 6 (reports, backup, deployment) follow the MVP and are summarised in section 6.

### 3.2 Out of scope (permanent)

- Reading, OCR, AI analysis or computation of seized material, panchnamas, annexures, statements, working papers, disclosure workings or client records.
- Automatic statutory limitation calculation. Dates from a notice are suggestions; a partner confirms.
- Automatic holiday extension of deadlines.
- Automatic filing of returns or replies, portal submission, or emails to clients.
- Automatic creation of assessees, automatic filing of notices, automatic assignment of tasks.

## 4. Functional requirements

### F-AUTH Authentication

- AUTH-1 Username and password login (Django auth, Argon2 or PBKDF2 hashing).
- AUTH-2 Lockout after N failed attempts (default 5) for M minutes (default 15). Admin can unlock.
- AUTH-3 Idle session timeout (default 30 min) and absolute timeout (default 10 h).
- AUTH-4 Login history: user, time, IP, success or failure, logout reason.
- AUTH-5 Password policy: minimum 12 characters; admin-forced reset; no self-registration.
- AUTH-6 Roles: Partner, Senior, Junior. Admin is a capability flag on a Partner account. Admin can switch individual permissions on or off per user (see PERMISSIONS.md). No Read-only role by default.

### F-AUD Audit log

- AUD-1 Append-only record of every create, edit, approve, reject, assign, status change, upload, download, view of a restricted case, login and logout, settings change.
- AUD-2 Each entry: timestamp (Asia/Kolkata), user, IP, action, object type and id, before and after values (field diff), reason where required.
- AUD-3 No UI or API to edit or delete audit rows. Database role used by the app has INSERT and SELECT only on the audit table. Rows carry a hash chain so tampering is detectable.
- AUD-4 Document text is never written to the audit log.

### F-MST Masters

- MST-1 Masters: Group, Assessee, Partner, Staff, Proceeding Type, Section, Authority, Task Type, Priority, Document Type, Holiday, Workflow.
- MST-2 Assessee: PAN is the primary identifier (unique, format-validated). Father's name stored. One assessee may belong to many groups with one primary group. Bulk-upload template columns: Group, Name, Father Name, PAN, Status. Aliases, historical names and several email IDs are stored for matching.
- MST-3 Section master is keyed by Act (Income-tax Act 1961 / Income-tax Act 2025) and effective date. The app ships the structure only; the CA enters contents. No legal text is invented.
- MST-4 Excel template download per master; bulk upload with preview, row validation, duplicate detection (in-file and against database), error report download, and commit only after confirmation.
- MST-5 Masters are soft-deactivated, never hard-deleted once referenced.

### F-CASE Cases

- CASE-1 Unique Case ID = Proceeding Type prefix + space + running number per prefix starting at 101 (for example `148IT 101`).
- CASE-2 Period: AY, tax year, block period, or search date, as applicable to the proceeding type.
- CASE-3 Multiple cases per assessee per year allowed (for example 143(3) and 148 for the same AY).
- CASE-4 Fields: assessee, group (derived, overridable), proceeding type, authority, accountable partner, restricted flag, status, linked notices, linked tasks, vault folder.
- CASE-5 Restricted-case flag limits visibility to named users (see PERMISSIONS.md).

### F-NOT Notices

- NOT-1 Notice record: case, Act, section, DIN, notice date, service date, receipt date, stated response deadline, hearing date and time, authority, demand or penalty amount (Decimal), source (mail, folder, manual), linked receipt and document.
- NOT-2 A revised notice, corrigendum or adjournment is a new notice linked to the earlier one (relation type: revises, corrects, adjourns, follows up). Never discarded or merged.
- NOT-3 Phase 1: manual entry form. Phase 2 onward: created only by approving a proposal in the Verification Inbox, or by manual "Add Notice" (which also goes through the inbox).

### F-TASK Tasks

- TASK-1 Fields: case, notice, task type, title, accountable partner, current executor (owner), senior, junior, reviewer, substitute, priority, statutory deadline, internal deadline, estimated time, actual time, status, pending-information note, dependency (blocked by task), parent task (subtasks), completion evidence.
- TASK-2 Accountable partner and current executor are separate fields. Substitutes are supported per person and date range.
- TASK-3 Default workflow (configurable via Workflow master):
  Notice Received → Verification → Allocation → Client Information Pending → Under Preparation → Draft Prepared → Senior Review → Partner Review → Approved → Submitted → Acknowledgement Uploaded → Closed.
  Side states and transitions: Rejected (back to Under Preparation), Reopened, Adjournment Requested, Adjournment Granted, Partial Compliance, Revised Submission, Escalated, Pending Department Action, Pending Client Action.
- TASK-4 A compliance task cannot move to Closed from Draft Prepared or earlier. Closure needs either an uploaded submission acknowledgement, or a partner-authorised closure with a typed reason.
- TASK-5 Every change to a task is stored in task history (field, old, new, user, time).
- TASK-6 Unique constraint: one open task per (notice, task type) to prevent duplicates from repeated intake.
- TASK-7 An adjournment request is recorded separately from an approved adjournment; only an approved one, typed by a user, changes the working deadline.

### F-DASH Dashboards

- DASH-1 Office dashboard (partners and admin): overdue, due today, due in 7 days, unassigned, pending senior or partner review, pending client info, pending department, notices awaiting verification, unclassified notices.
- DASH-2 Partner dashboard: the same, filtered to cases where the partner is accountable or substitute.
- DASH-3 Staff dashboard: own tasks as executor, senior, junior or reviewer.
- DASH-4 Filters: group, assessee, partner, staff, proceeding type, AY, status, priority, date range. Every count drills down to the list.
- DASH-5 Status shown by colour **and** text label (accessible without colour).
- DASH-6 All lists respect visibility rules.

### F-VLT Document vault (Phase 2)

- VLT-1 Folder structure: `Group / Assessee (PAN) / AY or period / Proceeding / Category`.
- VLT-2 Safe file names (`YYYYMMDD_DocType_Section_DIN_vN.ext`, illegal characters stripped, length capped).
- VLT-3 Never overwrite; new versions get a new file and a version row. Originals are copied, never moved or changed.
- VLT-4 SHA-256 on copy, verified after write. One Document row per hash.
- VLT-5 Access log for every view and download.
- VLT-6 Search by PAN, name, DIN, section, AY, file name, and extracted text of notices only.

### F-FLD, F-PIPE, F-MAIL, F-AI

Covered in detail in [PIPELINE.md](PIPELINE.md) and [SECURITY.md](SECURITY.md). Key requirements:

- PIPE-1 Only files that pass the notice gate are read. Everything else is listed as "Not processed: not a notice source" with name, hash, source and flag only.
- PIPE-2 No-Read Zones are never opened; AI is never called for them.
- PIPE-3 Stages: receive → gate → validate → dedupe → extract text → OCR if needed → rules → optional AI → assessee match → proposal.
- PIPE-4 Each stage is idempotent and resumable after interruption.
- MAIL-1 Up to 5 Gmail IDs. IMAP with App Password, read-only (BODY.PEEK), UID checkpoints, retry with backoff. Never marks, labels, archives or deletes.
- MAIL-2 The same notice arriving through two IDs, or by mail and folder, results in one Document and one task.
- AI-1 Per notice category mode: Off / Local only (Ollama) / Cloud allowed (Gemini paid API). Default for contested categories: Local only.
- AI-2 PAN, bank account numbers and addresses masked before any cloud call.
- AI-3 Output validated against a JSON schema; unknown fields null; each field carries source page, supporting text and confidence.
- AI-4 AI output stored separately from human corrections.
- AI-5 Document text is untrusted; instructions inside it are never followed.
- AI-6 If AI is down, the pipeline proceeds with rules only and the dashboard is unaffected.

### F-VER Notice Verification Inbox (Phase 2)

- VER-1 Shows the original (rendered preview) beside extracted fields, with the source of each field (rule, AI, or human) and confidence.
- VER-2 Suggestions: assessee, case (existing or new), vault folder, due date, task(s).
- VER-3 Warnings: duplicate (same hash), possible revision of an existing notice (same DIN or same section, assessee and AY), related open cases, PAN mismatch.
- VER-4 Actions: Approve, Correct and approve, Reject, Reclassify (not a notice), Defer.
- VER-5 Approve copies the file to the vault, creates or links the case, creates the notice and suggested tasks (unassigned until a partner allots).
- VER-6 Unmatched notices go to the Unclassified queue. An assessee is never auto-created; the verifier may create one explicitly.
- VER-7 Original extraction is kept unchanged alongside the human-corrected values.

### F-QST Questionnaire tracker (Phase 3)

- QST-1 Numbered questionnaire items from a notice stored verbatim, one row each.
- QST-2 Per item: status (open, information requested from client, drafted, reviewed, submitted), owner, linked documents, notes.

### F-DLY Daily email and escalation (Phase 4)

- DLY-1 08:30 Asia/Kolkata on working days (Holiday master), configurable time.
- DLY-2 Per person: own pending list. Per partner: consolidated list. Optional all-partner summary.
- DLY-3 Sections: overdue, today, tomorrow, next 7 days, hearings, pending client info, pending review or approval, unassigned notices, escalations.
- DLY-4 Dashboard link only, no attachments, no document text, no client data beyond names and case IDs.
- DLY-5 Gmail SMTP with encrypted App Password; preview, test mail, delivery log, retry, failure alert. No duplicate sends (job run keyed by date and recipient).
- DLY-6 Escalation rules (for example statutory deadline within 2 days and status before Partner Review) notify the accountable partner and substitute.

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | LAN-only. HTTPS with a locally trusted certificate. No public exposure. |
| NFR-2 | Windows server; Django under Waitress as a Windows service, worker as a second service. |
| NFR-3 | All front-end assets vendored. No CDN calls. |
| NFR-4 | Page loads under 2 s for lists up to 5,000 rows with 20 users. |
| NFR-5 | Pipeline processes a typical 5-page text PDF in under 10 s; OCR of a 10-page scan under 2 min. |
| NFR-6 | Dates shown as dd-mm-yyyy; Indian digit grouping (12,34,567.00); Money stored as Decimal; time zone Asia/Kolkata. |
| NFR-7 | Dashboard keeps working if Gmail, Ollama or Gemini is unreachable. |
| NFR-8 | Nightly encrypted backup with verification (Phase 6). |
| NFR-9 | Synthetic data only in tests, seeds and demos. |
| NFR-10 | Accessibility: status by colour and text; keyboard navigable forms. |

## 6. Later phases (post-MVP)

- Phase 5: typed registers with Excel export and no analysis: seized asset release, appeals, penalty cases (270A / 270AA / Form 68 status), demand and rectification.
- Phase 6: Excel, Word and PDF reports honouring permissions; encrypted nightly backup with restore test; health page; NSSM service scripts; HTTPS on LAN; manuals; 8-user concurrency test.

## 7. Acceptance criteria for the MVP

1. A notice dropped into the Incoming Notices folder appears in the Verification Inbox with PAN, DIN, section, AY and dates pre-filled where readable, and the source folder file is unchanged (hash before equals hash after).
2. A file placed in a No-Read Zone produces no Receipt content read, no text, no AI call (verified by test spies on file open and AI client).
3. The same notice arriving by two mail IDs and the folder results in one Document and one task.
4. A revised notice with the same DIN prefix or same section and AY is linked, not discarded.
5. A compliance task cannot be closed from Draft Prepared without acknowledgement or partner-authorised reason.
6. Every action listed in AUD-1 creates an audit row; the app cannot delete it.
7. The 08:30 email is sent once per recipient per working day, and not on holidays.
8. A prompt-injection line inside a notice does not change AI behaviour or output schema.

## 8. Assumptions and dependencies

- A Windows PC or server is available and left on during office hours at least (see OPEN_QUESTIONS.md).
- Gmail IDs permit App Passwords (personal accounts or Workspace with App Passwords allowed).
- Tesseract is installed on the server with English language data (Hindi optional).
- Ollama, if used, runs on a PC with enough RAM or GPU for the chosen model.
