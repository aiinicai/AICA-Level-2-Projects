# MailMate AI

**Intelligent Email, Task & Reminder Assistant** (v0.8.0 — Production Ready).

MailMate AI connects read-only Gmail with local AI (LM Studio + Gemma), stores tasks, email metadata, AI analyses, and reminders in a local SQLite database, and delivers due reminders over your private Wi-Fi to your Android phone via a token-authenticated FastAPI service.

---

## Features

- **Final Dashboard (`pages/dashboard.py`):** Total emails, unread emails, urgent emails, emails awaiting response, pending tasks, overdue tasks, tasks/reminders due today, recently processed emails, and live component status.
- **Read-Only Gmail Inbox (`pages/inbox.py` & `services/gmail_service.py`):** OAuth 2.0 (`gmail.readonly` only), pagination (20/50/100), sender/subject/keyword/date filters, full thread viewer, local spam/quarantine flag, and offline sample email mode.
- **Local AI Intelligence (`services/ai_service.py`):** Classification, priority, response requirement, thread-aware summary (focusing on latest incoming message + deadlines/changes), editable reply drafts (blocked for phishing/no-reply emails), and SQLite-cached analysis.
- **Task Management (`pages/tasks.py`):** Confirmed task extraction (never auto-creates tasks or invents dates), categories (`Income Tax`, `TDS`, `GST`, `MCA`, `FEMA`, `Audit`, `Accounting`, `General`), staff assignment, duplicate detection, and Word/CSV exports.
- **Reminder System & Android Integration (`api/reminder_api.py` & `pages/reminders.py`):** Scheduled and recurring reminders, atomic due-reminder claiming (duplicate prevention), Bearer-token FastAPI service on LAN, and Android MacroDroid/Tasker polling ([TASKER_SETUP.md](TASKER_SETUP.md)).
- **Settings & Backup (`pages/settings.py`):** AI provider configuration, LM Studio URL/model/timeout, optional masked Gemini key, Gmail OAuth controls, Reminder API LAN controls, application preferences, and one-click SQLite backup & validated restore.

---

## Quick Start (Desktop Shortcut)

1. Double-click the **`MailMate AI`** shortcut on your Desktop (or run `launch_mailmate.bat`).
   - Starts the FastAPI Reminder Service (`0.0.0.0:8000`) if not already running.
   - Starts the Streamlit UI (`http://localhost:8501`) and opens it automatically in your default browser.
2. To run only the Reminder API standalone, double-click **`start_reminder_api.bat`**.
3. Make sure **LM Studio** Local Server is running on `http://127.0.0.1:1234` with your model loaded before running AI analysis.

---

## Project Structure

```text
MailMate_AI/
├── app.py                     # Main Streamlit entry point & sidebar navigation
├── config.py                  # App configuration, LAN IP, system status & sample data
├── ui_helpers.py              # Shared UI formatting & escaping helpers
├── launch_mailmate.bat        # One-click Windows launcher (Reminder API + Streamlit UI)
├── start_reminder_api.bat     # Standalone FastAPI Reminder Service launcher
├── setup_private_firewall.ps1 # Scoped Private-network Windows Firewall rule for port 8000
├── requirements.txt           # Python dependencies
├── README.md                  # Application documentation
├── TROUBLESHOOTING.md         # Diagnostics & common fixes
├── BACKUP_AND_RESTORE.md      # Database & secrets backup/restore guide
├── TASKER_SETUP.md            # Android Tasker / phone setup guide
├── api/
│   └── reminder_api.py        # Token-authenticated FastAPI reminder service
├── database/
│   ├── db.py                  # SQLite schema, connection manager, backup & restore
│   ├── models.py              # Task, Reminder, validation & date parsing models
│   ├── task_repository.py     # Task CRUD, search, categories & duplicate helpers
│   ├── reminder_repository.py # Reminder CRUD, recurrence & atomic due claiming
│   └── analysis_repository.py # Email metadata & fingerprint-cached AI analysis
├── services/
│   ├── ai_service.py          # Local LM Studio client, prompt-injection defense & extraction
│   ├── gmail_service.py       # Read-only Gmail OAuth 2.0 & message/thread retrieval
│   └── export_service.py      # Daily reminder & task board CSV/Word exports
├── pages/
│   ├── dashboard.py           # KPI dashboard & recently processed emails
│   ├── inbox.py               # Gmail/sample inbox, thread view & AI analysis
│   ├── tasks.py               # Task board, categories & duplicate finder
│   ├── reminders.py           # Reminder scheduler & daily export sync
│   └── settings.py            # Settings, backup/restore & system diagnostics
├── secrets/                   # Git-ignored OAuth credentials.json & token.json
├── data/                      # Local SQLite DB (mailmate.db) & backups/
├── exports/                   # Generated CSV and Word reports
└── tests/                     # Automated unit & integration tests (Phases 2–8)
```

---

## Security Guarantees

- **Read-Only Gmail:** Uses strictly `https://www.googleapis.com/auth/gmail.readonly`. Never sends, deletes, archives, or modifies emails.
- **Local-First AI:** LM Studio base URL validator blocks non-localhost endpoints. Email bodies are wrapped in untrusted-data delimiters to prevent prompt injection.
- **Private LAN Reminder API:** Protected by constant-time Bearer token comparison (`hmac.compare_digest`), scoped to Private Wi-Fi `LocalSubnet` via Windows Firewall — never exposed to the public internet.
- **No Hardcoded Secrets:** OAuth files (`secrets/`), `.env`, databases (`data/`), and backups are excluded via `.gitignore`.

---

## Further Documentation

- [Troubleshooting Guide](TROUBLESHOOTING.md)
- [Backup and Restore Instructions](BACKUP_AND_RESTORE.md)
- [Android / Tasker Setup Guide](TASKER_SETUP.md)
