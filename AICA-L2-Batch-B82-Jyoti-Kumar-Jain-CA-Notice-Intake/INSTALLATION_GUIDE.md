# Installation Guide

Three ways to run the app. Pick one.

| Option | For whom | Database | Time |
|---|---|---|---|
| **A. Build and run the .exe** | Reviewers, a quick demo | SQLite file, created automatically | 10 minutes (first build) |
| **B. Run from source** | Developers | SQLite file | 5 minutes |
| **C. Full office installation** | A CA office, 5–15 users on the LAN | PostgreSQL 16 | 1 hour |

No passwords or keys are shipped. The demo login `demo_partner` / `Demo-Only-Pass-2026` exists only in the
sample data; change it (top-right menu → Change password) if you keep using the demo.

---

## Option A. Build and run the Windows .exe (recommended for review)

### What you need

* Windows 10 or 11, 64-bit, about 1 GB free space.
* **Python 3.12** from <https://www.python.org/downloads/>. During installation tick
  **"Add python.exe to PATH"**. (Only needed to *build* the .exe. The finished .exe runs on PCs without Python.)
* Internet connection for the first build (to download the Python packages).

### Steps

1. Download the project folder (from GitHub: **Code → Download ZIP**, then right-click → *Extract All*).
2. Open the folder `exe_build` and double-click **`build_exe.bat`**.
   It (1) finds Python, (2) creates a private environment `.venv_build`, (3) installs the packages from
   `requirements.txt` plus PyInstaller, (4) builds the program. Wait for **DONE**.
3. Open `dist\CA_Notice_Intake\` and double-click **`CA_Notice_Intake.exe`**.
   * Windows SmartScreen may say "Windows protected your PC" because the program is not signed:
     click **More info → Run anyway**.
   * A black window opens and shows the address. Keep it open while you use the app.
4. The browser opens `http://127.0.0.1:8765`. Log in with **`demo_partner`** / **`Demo-Only-Pass-2026`**.
5. To stop the app, close the black window.

### What the .exe creates

Everything is kept in one folder next to the .exe, **`CA_Notice_Data`**:

```
CA_Notice_Data\
  ca_notice_demo.sqlite3   the database
  Incoming Notices\        drop notice PDFs here (watched every 20 seconds)
  Sample files\            sample notice PDF and Excel upload files
  vault\                   filed notices: Group / PAN / AY / Proceeding / Notices
  staging\  evidence\      working copies and task evidence
  django_secret.txt        random key made on first start (do not share)
```

Delete `CA_Notice_Data` to start again with fresh sample data. Nothing is written to the registry or to
`C:\ProgramData`.

### Demo walk-through (5 minutes)

1. **Dashboard** – two sample cases, their tasks, deadlines and colour labels.
2. **Cases → SC 101** – notice u/s 142(1), questionnaire tracker with two questions, tasks.
3. **Folder intake** – copy `Sample files\Sample_Notice_143(2)_ZZZPZ1111Z.pdf` into `Incoming Notices`.
   Within a minute open **Verification Inbox**: PAN, name, AY 2025-26, section 143(2), DIN, notice date,
   reply date and three questions are read, the assessee is matched and the vault folder is suggested.
   Click **Approve and file** to file the notice in the vault and create its tasks.
4. **Masters → Assessees → Upload** – upload `Sample_Assessee_Import.xlsx`, see the preview, commit.
5. **Cases → Import cases** – upload `Sample_Case_Import.xlsx` (drop-down template).
6. **Audit log** (Admin menu) – every change with old and new values. Rows cannot be edited or deleted;
   `python manage.py verify_audit_chain` (from source) proves nobody altered the hash chain.

### Options

`CA_Notice_Intake.exe --port 9000` (other port) · `--no-browser` · `--no-worker` ·
`--data "D:\Demo Data"` (keep the data folder elsewhere).

### Scanned notices (optional)

Typed PDFs (like those from the e-filing portal) are read without extra software. For scanned notices install
**Tesseract OCR** (Windows installer from the UB Mannheim Tesseract page) to
`C:\Program Files\Tesseract-OCR\`. The .exe finds it there automatically.

---

## Option B. Run from source (developers)

```bat
cd path\to\project
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

rem Either: the portable launcher (does everything below and opens the browser)
python exe_build\launcher.py

rem Or: plain Django with a SQLite file
set CA_DEBUG=1
set CA_DB_ENGINE=sqlite
python manage.py migrate
python manage.py seed_sample
python manage.py runserver
rem   second window (same set commands) for the background worker:
python manage.py run_worker
```

Run the tests: `set CA_DEBUG=1& set CA_DB_ENGINE=sqlite& python -m pytest`

---

## Option C. Full office installation (PostgreSQL, LAN)

1. Install **Python 3.12** (Add to PATH) and **PostgreSQL 16**. Keep the `postgres` password safe.
2. Create the database in *SQL Shell (psql)* as `postgres` (choose your own password):
   ```sql
   CREATE ROLE ca_app LOGIN PASSWORD '<your-db-password>' CREATEDB;
   CREATE DATABASE ca_notice OWNER ca_app;
   ```
3. Store secrets **outside** the code folder, for example in `C:\ProgramData\CANotice\`:
   a random Django key in `django_secret.txt`; copy `.env.example` to `app.env` there and fill it in.
   Never commit these files (they are in `.gitignore`).
4. In PowerShell inside the project folder:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   $env:CA_SECRET_KEY_FILE="C:\ProgramData\CANotice\django_secret.txt"
   $env:CA_DB_PASSWORD="<your-db-password>"     # or load it from your env file
   $env:CA_ALLOWED_HOSTS="localhost,<server-LAN-IP>"
   python manage.py migrate
   python manage.py create_admin <your-username> --first-name "<Your Name>"
   python serve.py                                # Waitress on port 8000
   ```
5. Second window, same environment: `python manage.py run_worker` (folder and Gmail intake, extraction).
6. Log in → **Admin → Initial setup (folders)**: choose the Incoming Notices, vault and working-copy folders.
7. Load masters with the Excel templates (Masters → each master → Download template / Upload).
   `scripts/computax_to_assessee_xlsx.py` converts a Computax "Column wise master report" into the assessee
   upload file.
8. Optional:
   * **Gmail intake** (Admin → Gmail intake). Each office enters **its own** Gmail ID and a Google
     *App Password* in the app; it is encrypted with a key file kept outside the database
     (`CA_SECRETS_KEY_FILE`) and never shown again. The connection is read-only IMAP. **No App Password is
     included in this repository**; the feature stays off until someone adds an ID.
   * **AI suggestions** (Admin → AI suggestions): Off by default. Choose Local (Ollama) or Cloud (Gemini),
     paste your own API key in the app, and choose which notice types use it.
9. Staff open `http://<server-LAN-IP>:8000` in Chrome or Edge. Allow the port in Windows Firewall.
   (HTTPS with Caddy and Windows services with NSSM are described in `docs/ARCHITECTURE.md`; planned Phase 6.)

Back up the PostgreSQL database **and** the secrets key file together.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `build_exe.bat` says Python was not found | Install Python 3.12 with "Add python.exe to PATH", open a new window, run again. |
| `pip install` fails behind an office proxy | Run from a network without the proxy, or set `HTTPS_PROXY` before running the script. |
| Browser shows "This site can't be reached" | The black window was closed or is still starting; wait 10 seconds and refresh. |
| Port 8765 in use | The launcher picks the next free port and prints it; or use `--port 9000`. |
| A scanned notice shows "not read" | Install Tesseract OCR (see above). Typed PDFs do not need it. |
| Notice does not appear in the inbox | Check **Admin → Intake status**; the worker must be running (it is, inside the .exe, unless `--no-worker`). |
| Antivirus blocks the .exe | PyInstaller programs are sometimes flagged. Run from source (Option B) instead, or allow the file. |
