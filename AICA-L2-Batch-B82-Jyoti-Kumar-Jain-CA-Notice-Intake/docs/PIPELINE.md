# Intake Pipeline

Version 0.1 (draft) · 15-12-2026

## 1. Overview

```
 Sources                     Gate                   Content stages (notices only)               Human
 ------------------------    -------------------    ------------------------------------------  -----------------
 Gmail poller (Phase 3) ─┐
 Folder poller (Phase 2) ─┼─> S1 Receive ─> S2 Gate ─> S3 Validate ─> S4 Dedupe ─> S5 Extract
 Add Notice upload       ─┘       |            |                                     |
                                  |       NO_READ_ZONE / NOT_NOTICE_SOURCE           S6 OCR (if scanned)
                                  |       (stop, metadata only)                       |
                                  |                                                  S7 Rules
                                  |                                                   |
                                  |                                                  S8 Classify ── not a notice → stop, purge text
                                  |                                                   |
                                  |                                                  S9 AI (optional, per category)
                                  |                                                   |
                                  |                                                  S10 Match assessee / case
                                  |                                                   |
                                  |                                                  S11 Proposal ──> Verification Inbox
                                                                                                       Approve → S12 File
```

Every stage runs as a job in the DB queue. A Receipt row records the current `stage` and each stage is idempotent: re-running it produces the same result or no change. On worker restart, stale RUNNING jobs are requeued and continue from the recorded stage.

## 2. Stages

### S0 Poll (sources)

**Folder poller** (every 2 min, configurable)
- Lists configured Incoming Notices folders (non-recursive by default).
- Ignores temp and hidden files.
- Settle check: a file is eligible only when size and mtime are unchanged across two consecutive polls.
- Skips any path inside a No-Read Zone (metadata-only Receipt if logging is enabled).
- `external_ref` = normalised path + size + mtime. Unique (source, external_ref) makes re-polls no-ops.

**Mail poller** (every 10 min per account, configurable; Phase 3)
- `EXAMINE` each configured mailbox (default `INBOX`, or `[Gmail]/All Mail` with label filter).
- Checks `UIDVALIDITY`; if changed, resets checkpoint for that folder and re-scans by date range, relying on Receipt uniqueness to avoid duplicates.
- `UID SEARCH UID <last_uid+1>:*` plus `SINCE` date filter.
- For each UID: fetch `X-GM-LABELS`, `X-GM-THRID`, `X-GM-MSGID`, envelope and `BODYSTRUCTURE` with `BODY.PEEK` only.
- If any No-Read label → Receipt `NO_READ_ZONE`, no body fetch.
- If sender not allow-listed → Receipt `NOT_NOTICE_SOURCE`, no body fetch.
- Else fetch attachment parts with `BODY.PEEK[<part>]`; one Receipt per attachment (and one for the body if the notice is inline HTML, rendered to text).
- Checkpoint `last_uid` advanced in the same DB transaction that creates the Receipts.
- Retry with exponential backoff (1, 2, 4, 8 … max 60 min); after N consecutive failures, admin alert and account marked "error".

**Add Notice** (web upload): creates a Receipt with source MANUAL and enqueues S2.

### S1 Receive

- Creates a Receipt (one per arrival). Copies the file to staging (`staging/<receipt_id>/<safe_name>`), computing SHA-256 while streaming; re-hashes the staging copy and compares.
- Failure: copy error or hash mismatch → retry; after 3 attempts, Receipt `FAILED_COPY`, admin alert. Source untouched.

### S2 Gate

- Evaluates No-Read Zone, then notice-source rules (see SECURITY.md section 2).
- Folder-path checks also happen before S1 so No-Read files are never copied. For mail, label and sender checks happen in S0 before any attachment download.
- Outcome: `PASSED` continues; anything else stops with metadata only.

### S3 Validate

- Checks extension and magic bytes agree; type in allow-list; size under limit.
- PDF: opens with PyMuPDF; detects encryption. If encrypted → stage `NEEDS_PASSWORD`, goes to the inbox with a password prompt; nothing else extracted until supplied.
- ZIP: lists entries only; flags bomb ratios; does not extract. Goes to inbox as "ZIP: choose entries" (each chosen entry becomes a new manual Receipt).
- Corrupt file → stage `INVALID`, shown in Not processed list with reason.

### S4 Dedupe

- `Document` lookup by SHA-256.
  - Exists → Receipt linked to the existing Document. If that Document already has an approved Notice, the Receipt is marked `DUPLICATE` and shown as an info line on the existing notice ("also received via X on dd-mm-yyyy"). No new proposal, no new task.
  - Exists but still pending → Receipt linked; the pending proposal shows "received N times".
  - New → create Document, continue.
- Same email via two Gmail IDs: same attachment hash, so one Document. `MAIL_MESSAGE.message_id` also cross-links.
- Revised notices have different hashes, so they always proceed; linkage to earlier notices is suggested at S10.

### S5 Text extraction

- PyMuPDF page text; pdfplumber for pages with tables or when PyMuPDF output is poor.
- A page is "scanned" if extracted characters < threshold (e.g. 50) and it has a full-page image.
- Text stored in `DOCUMENT_TEXT` with page markers. Never logged.
- DOCX: python-docx paragraphs. Images: go straight to OCR.

### S6 OCR

- Only for scanned pages. PyMuPDF renders at 300 DPI; Tesseract (`eng`, optional `hin`) with `--psm 6`.
- Per-page timeout; pages that fail are marked and the proposal shows "page N unreadable".
- Long scans (> 30 pages) OCR only the first 5 and last 2 pages by default (notices put key data there), with a "OCR all" button in the inbox.

### S7 Rules extraction

Deterministic, no AI. Each extracted value carries page number and matched text span.

| Field | Approach |
|---|---|
| PAN | Regex `[A-Z]{5}[0-9]{4}[A-Z]`; 4th character checked against assessee status |
| DIN | Regex for ITBA/e-proceeding DIN formats (e.g. `ITBA/AST/S/143(2)/2025-26/1234567890(1)`), plus "Document Identification Number" label |
| Section | Patterns like `u/s 148A(b)`, `section 142(1)`, `under section ...` matched against the Section master (by Act and effective date) |
| Act | Explicit "Income-tax Act, 1961/2025"; else inferred from notice date vs 2025 Act commencement (suggestion only) |
| AY / tax year / block | `A.Y. 2023-24`, `Assessment Year`, `tax year`, `block period` patterns |
| Dates | Labelled dates (`Dated`, `on or before`, `hearing on`, `date of service`), dd-mm-yyyy / dd.mm.yyyy / dd/mm/yyyy / `15th December, 2026` |
| Hearing time | `at 11:00 AM`, `11.00 hrs` |
| Authority | Lines with `Assessing Officer`, `ACIT`, `DCIT`, `ITO`, `Ward`, `Circle`, `NFAC`, matched to Authority master |
| Amounts | `Rs.`, `₹`, `INR` followed by Indian-grouped numbers → Decimal |

Rules output is stored as JSON in `PROPOSAL.rule_extraction` and never overwritten.

### S8 Classify

- Rules first: presence of DIN, "Notice under section", "Order under section", Section match → notice or order. Keywords typical of seized or working material (panchnama, inventory, annexure A/B, "statement recorded", ledger layout, bank statement layout) without notice markers → not a notice.
- Notice category assigned (e.g. scrutiny 143(2)/142(1), reassessment 148/148A, search 153A/153C/158B-series, penalty, demand 156, rectification 154, appeal order, other).
- If rules are unsure and AI mode for "unknown" permits, AI may classify; otherwise human decides in inbox.
- Not a notice → stop and purge text (SECURITY.md 2.3).

### S9 AI (optional)

- Runs only if: gate PASSED, not in a No-Read Zone (re-checked), category mode is Local or Cloud, and some required fields are missing or low-confidence after rules, or questionnaire items are present.
- Cloud: masked text sent. Local: Ollama on LAN, unmasked allowed (configurable).
- Output schema fields: names, PAN, AY/tax year/block, Act, section, DIN, notice / service / receipt dates, response deadline, hearing date and time, authority, demand and penalty amounts, numbered questionnaire items (verbatim), documents requested, short summary, suggested proceeding and tasks, `is_notice`, per-field confidence, source page and supporting text.
- Validation: JSON schema; dates parse; PAN format; supporting text must actually occur on the cited page (otherwise the field is nulled). Unknown = null.
- Stored in `AI_RUN`. Never overwrites rule output.
- Failures: timeout, HTTP error, schema failure → `AI_RUN.outcome` recorded, proposal proceeds with rules only and shows "AI unavailable".

### S10 Match

- Assessee: exact PAN match first; then name match against names, aliases and historical names (normalised, fuzzy with threshold); email sender against assessee emails. Multiple candidates are shown ranked. No match → Unclassified.
- Case: existing open case with same assessee, proceeding type and period → suggested; else "new case".
- Related notices: same DIN root, or same assessee + section + period within N days → suggested NOTICE_LINK (revises / adjourns / follows up).
- Vault folder path computed from the suggested group, assessee, period, proceeding and document category.
- Suggested tasks from Task Type defaults per notice category; suggested internal deadline = stated deadline minus configurable buffer (suggestion only).
- Restricted case matches are shown to the verifier only if they have access.

### S11 Proposal

- One PENDING proposal per Document. Appears in the Verification Inbox for users with visibility of the suggested assessee (or to partners if Unclassified).

### S12 File (on approval, in the web process)

In this order, so a failure never leaves half a record:

1. Lock the proposal row (`SELECT … FOR UPDATE`); refuse if not PENDING.
2. Copy staging file to vault path with versioned safe name; verify SHA-256.
3. In one DB transaction: create or link Case; create Notice and NOTICE_LINKs; create tasks (unassigned unless the approver allots); store human values; set proposal APPROVED; write audit rows.
4. If the transaction fails, the vault file is left as an orphan version and a cleanup job records it (it is never deleted automatically; admin reviews).
5. Staging copy removed after a retention period (default 30 days).

## 3. Failure handling summary

| Failure | Behaviour |
|---|---|
| Source folder offline | Poll logs warning, retries next interval; alert after 3 failures |
| File still being written | Settle check delays processing |
| Copy or hash mismatch | Retry ×3, then FAILED_COPY + alert; source untouched |
| Unsupported or corrupt file | INVALID, listed in Not processed |
| Encrypted PDF | NEEDS_PASSWORD in inbox |
| OCR failure on a page | Page marked unreadable; proposal continues |
| Rules find nothing | Proposal with empty fields; human enters |
| AI down / timeout / bad JSON | Rules only; flag on proposal; admin count |
| Prompt injection in text | Schema rejects anything off-format; values cross-checked against page text |
| No assessee match | Unclassified queue |
| Duplicate arrival | Linked to existing Document; no new proposal or task |
| Revised notice | New proposal with suggested link to earlier notice |
| Gmail auth failure | Account marked error; alert; other accounts continue |
| Gmail UIDVALIDITY change | Re-scan by date; uniqueness prevents duplicates |
| Worker crash mid-stage | Heartbeat timeout requeues the job; stage is idempotent |
| Vault disk full | Approval fails before DB commit; message to user; alert |
| DB unavailable | Worker pauses with backoff; nothing lost from sources since they are not modified |

## 4. Observability

- Per-source counters: seen, passed, no-read, not-a-notice-source, invalid, duplicate, proposed, approved, rejected.
- Job queue depth and oldest queued job on the Admin intake page.
- Logs contain IDs, stages, timings and error classes only, never text or secrets.
