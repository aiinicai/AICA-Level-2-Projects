# Architecture

Version 0.1 (draft) · 15-12-2026

## 1. Deployment view

```
 Office PCs (browser, HTTPS on LAN only)
        |
  Caddy (or IIS) reverse proxy, TLS with local CA certificate
        |
  Waitress  ->  Django web app            [Windows service: ca-notice-web]
        |
  PostgreSQL 16 (localhost only)          [Windows service: postgresql]
        |                     \
  Document vault (NTFS)        Worker process             [Windows service: ca-notice-worker]
  D:\CAVault\...               APScheduler (Asia/Kolkata)
                               - folder poller
                               - mail poller (IMAP, read-only)
                               - pipeline job runner
                               - daily email, escalation
                               - nightly backup (Phase 6)
                                     |
                       optional: Ollama (LAN PC)  /  Gemini API (internet, paid)
```

- One Windows machine runs web, worker and database. Ollama may run on a different LAN PC with a GPU.
- Services are installed with NSSM (Phase 6). No registry changes beyond what NSSM and the PostgreSQL installer do; firewall changes are listed in the install manual.
- Outbound internet is needed only for Gmail (IMAP 993, SMTP 465/587) and, if enabled, Gemini. Everything else is LAN.

## 2. Process model

| Process | Responsibility | Talks to |
|---|---|---|
| Web (Django + Waitress) | UI, forms, Verification Inbox approvals, dashboards, downloads | PostgreSQL, vault (read, and write on approval) |
| Worker (Python, APScheduler) | Polling, pipeline stages, emails, escalation, backups | PostgreSQL, intake folder (read), staging area (write), vault (read), IMAP/SMTP, AI providers |

The web process never polls or calls AI. The worker never serves HTTP. They coordinate only through the database job queue, so either can restart without losing work.

### Job queue

A `Job` table in PostgreSQL (no Redis or Celery, to keep Windows deployment simple):

- Workers claim jobs with `SELECT ... FOR UPDATE SKIP LOCKED`.
- Each job has `kind`, `payload` (ids only, never document text), `status`, `attempts`, `next_run_at`, `last_error` (sanitised), `idempotency_key` (unique).
- Retry with exponential backoff up to a limit, then `failed` with an alert on the admin dashboard.
- Stale `running` jobs (heartbeat older than N minutes) are reset to `queued` on worker start.

## 3. Django application layout (planned)

```
ca_notice/                 project settings (split: base, local, prod)
apps/
  accounts/                users, roles, lockout, login history, sessions
  audit/                   append-only audit log, hash chain
  masters/                 Group, Assessee, Partner, Staff, ProceedingType, Section,
                           Authority, TaskType, Priority, DocumentType, Holiday, Workflow
                           + Excel template, bulk upload
  cases/                   Case, Notice, NoticeLink
  tasks/                   Task, TaskHistory, workflow engine, Substitute
  vault/                   Document, DocumentVersion, VaultFolder, AccessLog, search
  intake/                  Source, NoReadZone, SenderAllowRule, Receipt, Proposal,
                           pipeline stages, Verification Inbox
  mail/                    EmailAccount, MailCheckpoint, MailMessage (metadata)
  ai/                      provider interface, masking, schema, AIRun
  questionnaire/           QuestionItem tracker
  notify/                  daily email, escalation rules, delivery log
  core/                    Job queue, settings store, encryption, formatting helpers
worker/                    worker entry point and scheduler definitions
static/vendor/             Bootstrap 5, HTMX, Chart.js (vendored)
templates/
tests/
docs/
```

## 4. Key technical choices

| Concern | Choice | Reason |
|---|---|---|
| Web framework | Django 5.x | Admin, auth, ORM, migrations, forms |
| UI | Django templates + Bootstrap 5 + HTMX, Chart.js | No build step, LAN-friendly, vendored |
| App server | Waitress | Pure Python, works on Windows |
| Reverse proxy | Caddy (preferred) or IIS | HTTPS with internal CA |
| Database | PostgreSQL 16 | Unique constraints, row locking for the job queue, full-text search |
| Scheduler | APScheduler in a separate process | Simple, timezone-aware |
| PDF text | PyMuPDF (primary), pdfplumber (tables, fallback) | Fast and accurate |
| OCR | Tesseract via pytesseract, pages rendered by PyMuPDF | Free, local |
| Excel | openpyxl | Templates, bulk upload, exports |
| Word | python-docx | Reports (Phase 6) |
| Secrets | cryptography Fernet, key file outside DB and repo | Encrypt App Passwords and API keys |
| AI | google-genai (Gemini), requests (Ollama) behind one interface | Switchable, optional |
| Tests | pytest, pytest-django | |

## 5. Data storage

- **PostgreSQL**: all structured data, job queue, audit log, extracted notice text (notices only), AI outputs.
- **Staging area** (`D:\CAIntake\staging\`): copies of incoming notice files awaiting verification. Never in the source folder. Cleared after approval or rejection (after copy to vault or retention period).
- **Vault** (`D:\CAVault\`): approved documents in `Group / Assessee (PAN) / Period / Proceeding / Category`. Files are write-once.
- **Key file** (`C:\ProgramData\CANotice\secret.key`): Fernet key, NTFS permissions restricted to the service account. Backed up separately from the database.
- **Logs** (`D:\CANotice\logs\`): rotating, no document text, no secrets.

Exact drive letters are to be confirmed (OPEN_QUESTIONS.md).

## 6. Integration points

| Integration | Direction | Protocol | Notes |
|---|---|---|---|
| Gmail intake | In | IMAPS 993, App Password | Read-only, BODY.PEEK, UID checkpoints |
| Gmail outbound | Out | SMTP 465/587, App Password | Daily emails only, to staff and partners, never to clients |
| Gemini | Out | HTTPS | Paid API, masked text, per-category switch |
| Ollama | LAN | HTTP | Local model; no data leaves the office |
| Incoming Notices folder | In | Filesystem | Polling, copy-and-verify |

## 7. Time and formatting

- `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`. Stored as UTC in DB, shown in IST.
- Dates input and output as dd-mm-yyyy. Custom template filters for Indian grouping (`12,34,567.00`).
- Money fields use `DecimalField(max_digits=18, decimal_places=2)`.

## 8. Failure isolation

- Gmail, Ollama or Gemini down: worker logs, backs off, raises an admin alert; web and dashboards unaffected.
- Worker down: intake pauses; dashboards still show existing data; health page (Phase 6) shows last heartbeat.
- Database down: everything stops; Windows service recovery restarts it; backups allow restore.
- Disk full on vault: approval fails cleanly before any DB change commits (copy first, verify hash, then commit DB transaction).

## 9. Phase map

| Phase | Adds |
|---|---|
| 1 | accounts, audit, masters, cases, tasks, dashboards |
| 2 | vault, intake (folder), pipeline (rules), Verification Inbox |
| 3 | mail, ai, questionnaire |
| 4 | notify (daily email, escalation), deadline revision history, statutory calendar |
| 5 | registers |
| 6 | reports, backup, health, deployment scripts, manuals |
