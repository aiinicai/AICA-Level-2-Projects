# CA Office Notice Intake and Task Dashboard

LAN-only Django app for the firm's income-tax notices, cases and tasks. See `CLAUDE.md` for the standing
rules and `docs/` for the design. **Phase 1 (Core)** is implemented: login and roles, audit log, masters
with Excel bulk upload, cases, notices (manual entry), tasks with the full workflow, and dashboards.
**Phase 2** adds the document vault, the Incoming Notices folder, text extraction and OCR, and the
Verification Inbox (see `docs/PHASE2_REPORT.md`).

## Try Phase 1 on a Windows 11 PC

1. Install **Python 3.12** (tick "Add to PATH") and **PostgreSQL 16** (remember the `postgres` password).
2. Create the database (in "SQL Shell (psql)" as `postgres`):
   ```sql
   CREATE ROLE ca_app LOGIN PASSWORD 'choose-a-password' CREATEDB;
   CREATE DATABASE ca_notice OWNER ca_app;
   ```
   (`CREATEDB` is only needed to run the tests.)
3. In PowerShell, inside this folder:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   $env:CA_DEBUG="1"; $env:CA_DB_PASSWORD="choose-a-password"
   python manage.py migrate
   python manage.py create_admin yourname --first-name "Your Name"
   ```
4. Optional, for a demo with **synthetic** data only (never on the live database):
   `python manage.py seed_demo` creates partner1–4, senior1–2, junior1–2 (password printed on screen).
5. Run: `python manage.py runserver 0.0.0.0:8000` and open `http://<server-ip>:8000` from office PCs
   (allow port 8000 in Windows Firewall for the trial only).

`CA_DEBUG=1` is for the trial. The proper setup (HTTPS with Caddy for the server IP, Waitress as a
Windows service via NSSM, backups) is Phase 6; `serve.py` and `.env.example` are already here for it.

## Phase 2: notice intake (Incoming folder, OCR, Verification Inbox)

1. Update the Python packages (inside this folder, with `.venv` active): `pip install -r requirements.txt`
   then `python manage.py migrate`.
2. Install **Tesseract OCR** for scanned notices (English only): download the Windows installer from
   the UB Mannheim Tesseract page, install it, then set
   `$env:CA_TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"`. Without it, typed PDFs still
   work; scanned pages are shown as "not read".
3. Choose where filed notices and working copies live, for example
   `$env:CA_VAULT_ROOT="D:\CANotice\vault"` and `$env:CA_STAGING_ROOT="D:\CANotice\staging"`.
4. Log in as the admin, open **Admin > Notice intake settings**, and add the Incoming Notices folder
   (for example `D:\Incoming Notices`). Tick "Create the folder" if it does not exist yet.
5. **Background worker:** open a second PowerShell window in this folder, activate `.venv`, set the same
   `$env:` values, and run `python manage.py run_worker`. Leave it running. It checks the folder every
   2 minutes and reads new files. **Admin > Intake status** shows whether it is running.
6. Staff save notices into the Incoming folder (or use **Add notice** to upload one). They appear in the
   **Verification Inbox** a minute or two later. Nothing is filed until a partner or a named senior approves.

The app never moves, renames or deletes anything in the Incoming folder. Filed copies go to the vault
folder as `Group / Assessee PAN / AY / Proceeding / Notices`.

## Phase 3: Gmail intake and AI suggestions

See `docs/PHASE3_REPORT.md`. After copying the code: stop the app and worker, run
`pip install -r requirements.txt`, then `python manage.py migrate`, then start them again.
Admin > **Gmail intake** holds the Gmail IDs (App Passwords) and the sender allow-list; Admin >
**AI suggestions** holds the Gemini key and which notice types use AI. Back up
`C:\ProgramData\CANotice\secrets.key` with the database.

## Run the tests

```powershell
$env:CA_DEBUG="1"; $env:CA_DB_PASSWORD="choose-a-password"
python -m pytest
```

Tests use PostgreSQL (a throwaway `test_ca_notice` database) and synthetic data only.

## Useful commands

| Command | Purpose |
|---|---|
| `python manage.py create_admin <username>` | First partner who is also the technical admin |
| `python manage.py seed_demo` | Synthetic demo data (empty database only) |
| `python manage.py verify_audit_chain` | Check the audit log has not been tampered with |
| `python manage.py run_worker` | Background worker: checks Incoming folders and reads new notices |
| `python manage.py run_worker --once` | One round only (useful to test) |
