# MailMate AI – Troubleshooting Guide

## 1. App Does Not Open After Double-Clicking `launch_mailmate.bat`
- **Check virtual environment:** Ensure `.venv\Scripts\python.exe` exists inside `MailMate_AI\`. If missing, run:
  ```bat
  python -m venv .venv
  .venv\Scripts\pip install -r requirements.txt
  ```
- **Port 8501 already in use:** `launch_mailmate.bat` detects an already-running Streamlit instance and opens `http://localhost:8501`. If the page fails to load, close any old `MailMate AI` terminal windows and relaunch.

## 2. Local AI (LM Studio) Shows Offline
1. Open **LM Studio** on your laptop.
2. Load your model (e.g., `google/gemma-4-e4b`).
3. Go to the **Local Server** tab and click **Start Server** on port `1234` (`http://127.0.0.1:1234/v1`).
4. In MailMate AI **Settings → AI Provider & Local AI Settings**, click **Test AI Connection**.
5. **Slow responses / timeouts:** Increase **Request Timeout (seconds)** in Settings (e.g., `150`–`240` seconds).

## 3. Gmail OAuth Shows Missing Credentials or Token Expired
- **Missing `credentials.json`:** Place your Google Cloud OAuth Desktop client JSON at `MailMate_AI\secrets\credentials.json` and click **Connect Gmail** in **Settings**.
- **Expired / Revoked Token (`invalid_grant`):** Click **Disconnect Gmail** in **Settings** (or delete `secrets\token.json`) and click **Connect Gmail** again to re-authorise.
- **Internet offline:** Gmail sync requires internet access. You can still switch **Inbox** to **Sample Emails (Offline Testing)** and manage all existing tasks/reminders offline.

## 4. Reminder Service Offline or Unreachable from Android Phone
1. On your laptop, open **MailMate AI → Settings → Reminder FastAPI Service (LAN & Tasker)** and click **`🔄 Start / Restart (LAN)`** (or run `start_reminder_api.bat`).
2. Click **`Test LAN API`** in Settings to verify `http://<laptop-ip>:8000/health` responds.
3. **Phone cannot reach laptop:**
   - Confirm both laptop and phone are on the **same Wi-Fi network** (not 5G mobile data).
   - Run `setup_private_firewall.ps1` once in **PowerShell (Run as Administrator)** to allow TCP port `8000` on Private `LocalSubnet`.
   - Test `http://<laptop-ip>:8000/health` in your phone's browser.
4. **401 Unauthorized on phone:** Check that the header name is **`Authorization`** (with a `z`) and value is `Bearer <token>` matching **Reveal API Token** in Settings.

## 5. Android Phone Does Not Ring Automatically
- Grant **Battery → Unrestricted** and **Alarms & reminders → Allow** to MacroDroid / Tasker in Android App Settings.
- Remove specific SSID constraints if Android Location is off, or use **Any Wi-Fi Network**.
- Remember that duplicate prevention marks a reminder **`Sent`** on the first fetch, so it intentionally will not re-alert on subsequent polls unless configured with a notification-present loop.

## 6. Database Errors or Corrupted State
- Check **Settings → SQLite Database Diagnostics** (`Integrity Check` should show `ok`).
- If an issue occurs, use **Settings → Database Backup & Restore** to restore a recent `.db` backup from `data\backups\`.
