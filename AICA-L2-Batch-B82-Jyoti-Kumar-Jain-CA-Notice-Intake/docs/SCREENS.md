# Screens

Version 0.1 (draft) · 15-12-2026

All screens use Django templates, Bootstrap 5 and HTMX. Dates dd-mm-yyyy, amounts with Indian grouping, status shown as a coloured badge **with** text. Every list has filters, sorting, pagination and an Excel export where permitted (Phase 6).

## 0. Navigation

Top bar: Dashboard · Verification Inbox (count) · Cases · Tasks · Documents · Masters · Registers (Phase 5) · Reports (Phase 6) · Admin (Admin only) · user menu (profile, change password, logout).

## 1. Authentication (Phase 1)

| Screen | Content |
|---|---|
| Login | Username, password, lockout message, no "remember me" |
| Change password | Current, new, confirm, policy hint |
| Login history (Admin) | Filters: user, date, success/failure |

## 2. Dashboards (Phase 1)

**Office dashboard** (Partner, Admin sees counts only)
- Tiles: Overdue · Due today · Due in 7 days · Unassigned · Pending senior review · Pending partner review · Pending client info · Pending department · Awaiting verification · Unclassified.
- Each tile is a link to a filtered task or notice list.
- Charts (Chart.js): tasks by status, by partner, overdue trend (last 8 weeks).
- Filters: group, assessee, partner, staff, proceeding type, AY, priority, date range.

**Partner dashboard**: same tiles limited to cases where the partner is accountable or substitute; plus "Limitation dates to confirm".

**Staff dashboard**: my tasks grouped by Overdue / Today / This week / Later; my reviews pending; hearings this week.

## 3. Cases, notices, tasks (Phase 1)

| Screen | Content |
|---|---|
| Case list | Case ID, assessee, PAN, group, proceeding, period, partner, open tasks, next deadline, restricted icon |
| Case detail | Header (assessee, period, proceeding, authority, partner, restricted flag); tabs: Notices (with links between revisions), Tasks, Documents, Questionnaire (Phase 3), History |
| Case form | Assessee picker (search by PAN or name), period fields shown per proceeding type, partner, authority, restricted users |
| Notice form (manual, Phase 1) | Case, Act, section, DIN, notice / service / receipt dates, stated deadline, hearing, authority, amounts, "links to earlier notice" picker |
| Task list | Columns: task, case, executor, partner, status, statutory deadline, internal deadline, priority; bulk allot (Partner) |
| Task detail | All fields; workflow buttons for permitted transitions only; pending-info box; subtasks; dependency; evidence uploads; deadline revisions; full history |
| Allot task (modal) | Executor, senior, junior, reviewer, internal deadline |
| Close task (modal) | Choice: attach acknowledgement, or partner-authorised closure with mandatory reason |

## 4. Masters (Phase 1)

One list and form per master. Assessee form has inline aliases, historical names, emails and group memberships (one primary).

**Bulk upload wizard** (per master): 1 Download template → 2 Upload file → 3 Preview (valid rows green, errors red with reasons, duplicates amber) → 4 Download error report → 5 Confirm and commit (only valid rows) → 6 Summary.

## 5. Documents (Phase 2)

| Screen | Content |
|---|---|
| Document search | Search by PAN, name, DIN, section, AY, file name, notice text; results honour visibility |
| Document detail | Metadata, versions, hash, where filed, access log (Partner), download button |
| Vault browser | Tree: Group → Assessee → Period → Proceeding → Category |

## 6. Intake (Phase 2–3)

**Notice Verification Inbox** (the key screen)
- Left pane: list of pending proposals with source icon (mail / folder / upload), received time, suggested assessee, confidence badge, warnings badge.
- Centre: rendered preview of the original (page images, zoom, page jump). Password-protected or unreadable files show a placeholder and a "enter details manually" option.
- Right pane: extracted fields as an editable form. Each field shows origin (Rule / AI / Human), confidence, and a "show source" link that highlights the page and text.
- Suggestions: assessee (with alternatives), case (existing or "new case"), vault folder path, suggested task(s) and due date.
- Warnings: duplicate, possible revision of notice X, related open cases, PAN mismatch, restricted-case match.
- Actions: Approve · Correct and approve · Reject (reason) · Reclassify as "not a notice" · Defer (till date) · Send to Unclassified.
- Keyboard shortcuts for approve and next.

| Screen | Content |
|---|---|
| Unclassified queue | Notices with no assessee match; actions: match to assessee, create assessee (explicit), reject |
| Not processed list | Files that failed the gate: name, source, size, hash (if allowed), reason. No preview, no content. Actions: "Treat as notice" (moves to manual Add Notice flow, logged), ignore |
| Add Notice (manual upload) | File picker, optional case hint; goes through the pipeline and lands in the inbox |
| Intake status (Admin) | Per source: last poll, last success, files seen, errors; job queue counts; retry failed |

## 7. Admin settings

| Screen | Content |
|---|---|
| Users | Create, role, verifier flag, visibility grants, deactivate, unlock, force password reset |
| Substitutes | Principal, substitute, date range, scope |
| Sources | Incoming Notices folder path(s), poll interval, size limits, allowed types |
| No-Read Zones | Folder paths and Gmail labels; per zone "allow hash" toggle; warning text explaining effect |
| Sender allow-list | Address or @domain, per account or global |
| Email accounts (Phase 3) | Address, App Password (write-only field, never shown again), test connection, enable/disable, label and subject filters, date range, interval, last sync, last error, disconnect |
| AI settings (Phase 3) | Provider config (Gemini key write-only, Ollama URL and model), per-category mode Off / Local / Cloud, timeout, test with synthetic sample |
| Daily email (Phase 4) | Time, recipients, sections, preview, send test, delivery log |
| Escalation rules (Phase 4) | Condition, recipients, cooldown |
| Holidays | Calendar list, bulk upload |
| Audit log | Filters: user, action, object, date; read-only; export |

## 8. Questionnaire tracker (Phase 3)

Per notice: list of numbered items verbatim, status, owner, linked documents, notes; progress bar; filter "open items" across a case.

## 9. Health (Phase 6)

Worker heartbeat, last poll per source, job queue depth, last backup and its verification result, disk free on vault and backup drives.
