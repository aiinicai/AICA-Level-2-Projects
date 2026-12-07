# Phase 5 - part 4 (v0.5.3): Forgot password and Review mode

Run UPDATE.bat first (it installs, runs the tests, loads the demonstration data and starts the program).

1. Sign in, then **Settings > Users**. The line under the buttons says a recovery key is NOT created yet. Click
   **Create recovery key...**. A window shows the key (looks like ICAT-XXXXX-XXXXX-XXXXX-XXXXX). Try **Done** without ticking
   the box - it refuses. Click **Save to a file...** and save it, tick the box, **Done**. The line now says "created".
2. **Sign out.** On the Sign in screen there is a **Forgot password?** button. Click it: it explains what Analysts and
   Administrators do.
3. Enter your administrator username, the key (capitals or small letters, with or without dashes all work), and a new
   password twice. **Reset password**. A message says the key is used up. Sign in with the new password.
4. Settings > Users says the key is not created again. Create a new one (keep it). Open **Audit Trail**: you see
   RECOVERY_KEY_CREATED, PASSWORD_RECOVERED and the earlier entries.
5. Optional: sign out, try Forgot password? with a wrong key - it says the username or key is not correct (and the Audit Trail
   shows RECOVERY_FAILED).
6. **Review mode:** close the program, then double-click `REVIEW_MODE.bat` in C:\ICAT. The Sign in screen shows the review account
   (username reviewer). Sign in: the title bar says REVIEW MODE and the sample portfolio is there. Close it. Your own data is
   unchanged (start run.bat to confirm).
