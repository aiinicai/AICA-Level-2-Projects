# Ind AS reminders (Google Apps Script)

Reminders for lease payments, lease expiry and renewal notice dates, deposit maturity and quarter-end close, driven from a Google Sheet.

## Set up (about 5 minutes)
1. Create a new Google Sheet. Go to Extensions, then Apps Script.
2. Replace the contents of `Code.gs` with the file from this folder. In Project Settings, tick "Show appsscript.json" and paste in the contents of `appsscript.json`.
3. Save, then reload the Sheet. A menu "Ind AS Reminders" appears.
4. Choose "Set up sheets" (Google asks for permission the first time). It creates Settings, Leases, Deposits and Reminder log with sample rows.
5. On Settings, replace the sample e-mail address in `recipients`. Replace the sample leases and deposits with yours.
6. Choose "Preview today's reminders" to see what would be sent. Then "Install daily trigger" so it runs every morning around 8 am.

## How it behaves
- One digest e-mail per day, only when something new is due.
- Each reminder is sent once per lead time (for example 90, 30 and 7 days before expiry) and recorded on the Reminder log sheet. If the trigger misses a day, the next run still sends it.
- Closed leases and deposits (Status = Closed) are ignored.
- A payment day of 31 falls on the last day of shorter months.
- Quarter ends are 30 Jun, 30 Sep, 31 Dec and 31 Mar.
- Lease expiry is the commencement date plus the term, less one day. If a lease was modified or terminated, update the Term or set Status to Closed.

## Test the date logic without Google
    node test_logic.js
Loads `Code.gs` with the Google services stubbed. It does not test the e-mail or sheet calls, which need a real Sheet.

The reminders contain no calculations. The figures come from the Python workings.
