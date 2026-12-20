# MailMate AI – Backup & Restore Instructions

Your tasks, reminders, email metadata, cached AI analyses, and application settings are all stored in a single local SQLite database:

- **Active Database:** `MailMate_AI\data\mailmate.db`
- **Default Backup Folder:** `MailMate_AI\data\backups\`

---

## Method 1: In-App Backup & Restore (Recommended)

### Creating a Backup
1. Open **MailMate AI → Settings**.
2. Scroll to **Database Backup & Restore**.
3. Click **Create Backup Now**.
   - MailMate AI uses SQLite's online backup API (`sqlite3.Connection.backup`), which is safe even while the app and Reminder API are running.
   - A timestamped file `mailmate_backup_YYYYMMDD_HHMMSS.db` is saved in `data\backups\`.
4. Optionally click **Download Latest Backup (.db)** to save a copy to an external drive or secure folder.

### Restoring a Backup
1. Open **MailMate AI → Settings → Database Backup & Restore**.
2. Click **Browse files** under **Restore from `.db` backup file** and select your `.db` backup.
3. Click **Validate & Restore Backup**.
   - MailMate AI verifies the SQLite file header, runs `PRAGMA quick_check`, and confirms all 5 required tables (`tasks`, `reminders`, `email_metadata`, `ai_analysis`, `app_settings`) exist before replacing anything.
   - An automatic safety backup (`pre_restore_safety_YYYYMMDD_HHMMSS.db`) is created in `data\backups\` before the restore overwrites `mailmate.db`.

---

## Method 2: Manual File Backup

1. Stop MailMate AI and the Reminder Service (`Ctrl+C` or close their console windows).
2. Copy the following items to a secure backup location:
   - `MailMate_AI\data\mailmate.db` (all tasks, reminders, analyses, settings)
   - `MailMate_AI\secrets\credentials.json` (Gmail OAuth client config — keep private)
   - `MailMate_AI\.env` (if present)
3. To restore manually, stop MailMate AI and copy `mailmate.db` back to `MailMate_AI\data\mailmate.db`, then relaunch via `launch_mailmate.bat`.
