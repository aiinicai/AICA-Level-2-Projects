# Install Samlaun on another PC (same configuration)

## If Setup.exe fails: “Unable to execute file in the temporary directory / Error 5”

That PC’s antivirus or company policy blocks running files from the Temp folder (common with McAfee / AppLocker). **Do not use `Samlaun-Setup.exe` on that PC.**

Use the **portable ZIP** instead:

On **this** PC:

```powershell
cd D:\MySoftwares\Telegram\Samlaun
powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
powershell -ExecutionPolicy Bypass -File .\pack-portable-zip.ps1
```

Copy **`dist\Samlaun-Portable.zip`** to the other PC → extract → double-click **`Install-Samlaun.bat`**.

That installs to the user folder, creates shortcuts, and lists the app under **Settings → Apps** — without needing Temp EXE execution.

---

## Windows installer (when Temp is allowed)

On **this** PC (once):

```powershell
cd D:\MySoftwares\Telegram\Samlaun
powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
powershell -ExecutionPolicy Bypass -File .\build-installer.ps1
```

That creates the Windows setup EXE (see `build-installer.ps1` output path).

On the **other** PC:

1. Copy **only** `Samlaun-Setup.exe`
2. Run it (Next → Install)
3. App installs under Program Files, Start Menu + Desktop shortcut
4. Shows in **Settings → Apps** (Add or Remove Programs) — uninstall from there

No Python or Node.js needed. Same Google Sheet / passwords from `.env` are included.

### Portable folder (optional)

```powershell
powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
```

Creates **`dist\Samlaun-Portable\`** — copy the whole folder and run `Samlaun.exe` (no installer / no Add-Remove Programs entry).

---

## Alternative: source zip (needs Python + Node on the other PC)

This copies the app **with the same Google Sheet, sync secret, panel password, and login** as this PC.

## On this PC (source)

1. Open PowerShell in the Samlaun folder:

```powershell
cd D:\MySoftwares\Telegram\Samlaun
.\pack-for-another-pc.ps1
```

2. A zip appears on your Desktop, e.g. `Samlaun-portable-20261115-1330.zip`.

3. Copy that zip to a USB drive / network share / email (file may be large if billing data is big).

**Included:** source code, `.env` (Sheet URL, secrets, passwords), `backend\data` (local bills/menu if present), `Code.gs`, install/start scripts.  
**Not included:** `node_modules`, `.venv` (rebuilt on the new PC).

---

## On the other PC (destination)

### Prerequisites (install once)

| Software | Download |
|----------|----------|
| **Python 3.11+** | https://www.python.org/downloads/ — tick **Add python.exe to PATH** |
| **Node.js LTS** | https://nodejs.org/ |

Optional (only if invoice PDF print fails): WeasyPrint may need [GTK3 for Windows](https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer).

### Install

1. Extract the zip anywhere, e.g. `C:\Samlaun` or `D:\MySoftwares\Telegram\Samlaun`.
2. Double-click **`install.bat`** and wait until it finishes.
3. Double-click **`start.bat`**.
4. Browser opens **http://localhost:5173**.

### Same settings (already in `.env`)

| Setting | Meaning |
|---------|---------|
| `SPREADSHEET_ID` | Same Google Sheet |
| `GAS_WEBAPP_URL` / `GAS_SYNC_SECRET` | Same Apps Script bridge — **no need to redeploy** |
| `SHEETS_PANEL_PASSWORD` | Google Sheet menu password (`Prateek@1234`) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | App login |

Apps Script stays on Google’s side; both PCs talk to the same web app URL.

---

## Daily use on the new PC

- Start: **`start.bat`**
- Stop: close the two black windows (Backend + Frontend)
- Google Sheet panel: menu → **Google Sheet** → password → **Sync now** (admin user)

---

## Notes

- Each PC has its **own local database** under `backend\data`. If you packed from this PC, the zip includes that data snapshot. Later bills on PC A do **not** auto-merge into PC B’s local files — use **Sync now** so both write to the **same Google Sheet**.
- If two PCs bill at the same time, prefer one PC as primary for day-to-day billing, or sync carefully so you don’t overwrite the sheet with an older local copy.
- To change passwords later, edit `.env` on that PC and restart the backend.
