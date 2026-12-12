JOB TRACKER

To use
1. Keep all these files together in one folder.
2. Double-click JobTracker.exe (or Run_Job_Tracker.bat).
3. Choose job boards and number of days, then click "Find jobs now".
4. The Word report opens when the search finishes. All reports are kept in the Reports folder.

First run
Windows may show "Windows protected your PC" because the file is not code-signed.
If your antivirus blocks or removes it, do not switch the antivirus off; use
Run_Job_Tracker.bat with Python 3.12 instead (install requirements first:
py -3.12 -m pip install -r requirements.txt).

Settings
config.json (created on first run) holds the search terms, minimum years and results per search.
seen_jobs.json remembers jobs already reported. Delete it to see them again.

Good to know
- The app reads public job listings on LinkedIn, Indeed and Naukri. These sites restrict
  automated collection in their terms, can block searches or change without notice.
  Run it a few times a day at most. It never signs in to your accounts.
- Naukri often asks for a CAPTCHA; the report's "Source status" shows when a board failed.
- Match % is a keyword estimate, not an ATS score.
