# Timesheet, leave and payroll

A Google Apps Script web app over one private Google Sheet, for an audit firm. Separate from the attendance demo. All sample people and clients are fictional.

- `src/Code.gs`: server code. Checks login, role and team on every request. Payroll and the cost report share one set of calculation rules.
- `src/Index.html`: the screens, with the Excel and PDF writers.
- `src/appsscript.json`: script settings, for anyone deploying with Google's `clasp` tool.
- `dist/Timesheet-1-Code.txt`, `dist/Timesheet-2-Index.txt`: the same two files, ready to paste into the Apps Script editor.
- `dist/Timesheet-Preview.html`: opens in any browser and runs the real code on temporary data in the page.

`npm test` runs the checks. `npm run build` rebuilds `dist/`. Both need only Node.js.
