# Prompt used to build Cyber Guard

This is the prompt given to Claude (Anthropic), word for word.

```text
Create a desktop app called "Cyber Guard" for Windows 10/11 in Python, using only
the standard library (tkinter, winsound, winreg). It warns the user about cyber
risks and gives safety tips.

SCREEN (modern dark theme)
- Header with the app name and last scan time.
- Large status banner: green (safe), red (risk found) or amber (a check failed).
- Status cards showing OK / AT RISK / Not known for: Firewall, Antivirus running,
  Antivirus up to date, Windows updates (warn after 45 days), Remote Desktop,
  User Account Control.
- Safety tip panel and a list of recent warnings.
- Buttons: Scan now, Next tip, Test alert, Stop siren, Auto-protect ON/OFF, Exit.

SAFETY TIPS
- Blue pop-up at the bottom right every hour. Include OTP fraud, "digital arrest"
  calls (report to 1930), phishing emails, strong passwords, two-factor login,
  backups, unknown pen drives, screen-sharing apps, changed bank details and
  removing the DSC token after signing.

RISK WARNINGS (red pop-up with an ambulance-style siren)
- Every 10 seconds: risky new files in Downloads or Desktop (programs, scripts,
  double extensions such as invoice.pdf.exe, macro files, disk images) and USB
  drives.
- Every 5 minutes: the status cards above, new auto-start programs and changes
  to the hosts file.
- Also warn if a check cannot be read.
- Siren plays up to 30 seconds or until the warnings are closed. Repeat an
  unresolved warning every 4 hours.

BACKGROUND PROTECTION
- Ask me before turning Auto-protect on. When on, start hidden at logon, reopen
  within 5 minutes if closed (scheduled task, also on battery), and show the
  dashboard when a risk appears.
- Allow only one running copy. Turning Auto-protect off must remove everything
  it added.

RULES
- Only read system settings and warn. Do not change security settings or send
  data anywhere.
- Show a clear message if the app cannot start, and keep a log file.

DELIVER
1. cyber_guard.py
2. Start_Cyber_Guard.bat (double-click to run)
3. Test_Siren.bat (checks the sound)
4. Build_EXE.bat (makes CyberGuard.exe, which runs on PCs without Python)
5. Simple installation steps. Tell me what you tested and what you could not test.
```
