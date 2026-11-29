# Phase 5 - part 2 (v0.5.1): Users, Backup and restore, Audit Trail

Sign in as the administrator. UPDATE.bat already ran the automatic checks.

**A. Change your own password (any user)**
1. Top right: **Change password**. Enter a wrong current password - you are told it is incorrect. Then do it correctly,
   sign out, sign in with the new password.

**B. Users (Settings > Users)**
2. **Add user**: username `test.analyst`, any name, role Analyst, a password. Mismatching passwords are refused.
3. Select the new user: **Edit name / role**, **Reset password**, **Deactivate** (confirm). The status turns red.
   Sign out and try to sign in as that user: "account has been deactivated". Sign back in as admin and **Activate** again.
4. Select yourself and try to Deactivate: you are told you cannot deactivate your own account.

**C. Backup and restore (Settings > Backup and restore)**
5. **Create backup...** and save it (for example on the Desktop). Message shows the customer / assessment / document counts.
   The status line says "Last backup: today". Open the zip: it holds manifest.json, a database folder and your documents.
6. Add a new dummy customer. Then **Restore from backup...**, choose the zip you made. A warning explains that everything
   entered since will be lost; confirm. You are signed out. Sign in: the dummy customer is gone, everything else is back, and
   the documents open normally.
7. Restore again but choose the "ICAT_before_restore_..." file in the backup folder: the dummy customer is back (this is the
   safety copy - restore is reversible).
8. Choose any non-backup file (for example a .txt renamed to .zip): you get "This backup cannot be used" and nothing changes.
9. Tick **Make a backup automatically...**, keep 3, Save. Close the program and open it again: a new ICAT_auto_... file
   appears in the standard backup folder (press **Open the standard backup folder**).

**D. Audit Trail**
10. Filter by a user, by an action (for example BACKUP_CREATED), by dates (type 2026-11-27 in From / To, or press Today).
    A wrongly typed date shows a red message. **Export to Excel** opens the filtered list in Excel.
