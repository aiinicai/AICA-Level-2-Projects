TDB Application Assistant - version 2.4 (client edition)
=========================================================
Clients prepare applications to the Technology Development Board (TDB); the CA office reviews,
returns with queries, and approves them.

BUILD ON WINDOWS
  Install Python 3.10+ (python.org, tick "Add to PATH"), then double-click build_exe.bat.
  The tests run first; the program is created as dist\TDB_Application_Assistant.exe.

FIRST RUN
  Create the administrator account. Then Administration > Users to add reviewers (CA staff)
  and clients. New users get a temporary password and must change it at first sign-in.
  Administration > Settings: enter the firm name and grievance officer contact for the privacy notice.
  Administration > Export recovery key: save it on a USB drive kept in a safe. Without it, backups
  cannot be opened on another computer.

MOVING AROUND
  Every screen scrolls: use the mouse wheel, the scroll bars, or the arrow and Page Up/Down keys.
  View > Hide / show case list (F9) gives more room. Ctrl+Tab and Ctrl+Shift+Tab change tabs.
  The program opens maximised. Help > About shows the version (2.4).

ROLES
  Administrator  all cases, users, audit trail, settings, backup, deletion and erasure.
  Reviewer       all cases; fills the CA review; returns with queries or approves.
  Client         only own cases; cannot change the CA review; consents to the privacy notice.

FINANCIALS (Financials tab, and section 3B of the PDF report)
  1 Past statements: three audited years of balance sheet and P&L in Rs lakh. Type them, paste from
    Excel with Ctrl+V, or click "Save blank Excel template", fill it, and "Import filled template".
    Pick Rs, Rs thousand, Rs lakh or Rs crore in the template; the app converts to Rs lakh.
    Check every imported figure against the audited accounts. The balance sheet must balance.
  2 Analysis: growth, margins, net worth, debt-equity, current ratio, interest cover, receivable,
    inventory and payable days, past DSCR, and points for the CA to look at.
  3 Assumptions: press "Fill suggested values" (taken from the last audited year), then set each
    driver. Project cost, TDB loan and its repayment schedule come from the Funding tab.
  4 Projected statements: profit and loss, balance sheet, cash flow and ratios for 8 years (a 3-year
    project's TDB loan runs to year 8). The balance sheet is checked every year. Press "Use these
    figures in Projections and Sensitivity" to load them into those tabs.
  Notes: the whole project cost is treated as capital expenditure; TDB interest is shown when it falls due
  under the indicative schedule; the IRR is for the whole business. For a new company leave the past
  statements blank.

SENSITIVITY ANALYSIS (Sensitivity tab, and section 3A of the PDF report)
  Enter Sales, Variable costs and Fixed costs (including depreciation and interest) on the
  Projections tab. Break-even and cash break-even are shown for each year.
  Standard scenarios: selling price -5% and -10%; sales volume -10% and -20%; variable costs +10%;
  fixed cash costs +10%; interest rate +2 points; project cost overrun +10% and +20%; 1-year delay
  in operations; and a combined case (price -5%, variable costs +5%, rate +1 point). One custom
  scenario can mix any of these. For each: minimum and average DSCR, IRR, payback, average
  break-even and cash break-even, and a result against your own acceptable DSCR levels.
  Your own scenario: type values in the boxes at the top right of the Sensitivity tab; a yellow row
  appears under Base case. The table recalculates by itself, or press Recalculate. Settings at the top
  left (tax rate, interest rate, acceptable DSCR) apply to every row.
  Assumptions are printed under the table and in the report.

WORKFLOW
  Draft -> Submitted for review -> Returned with queries -> Submitted -> Approved for submission.
  A client cannot edit a case while it is with the CA, and nobody can edit an approved case until
  a reviewer reopens it. Approval needs every review check answered, no open query, and the
  reviewer's name.

CLIENT AND CA ON DIFFERENT COMPUTERS
  File > Export case package creates an encrypted .tdbcase file. Send it by email and give the
  password separately (phone or SMS). The other side uses File > Import case package.
  When the CA office imports a client's package, the office keeps its own review, history and
  status: a package cannot approve itself. Treat only reports printed in the CA office as final.

SECURITY
  Passwords: PBKDF2-SHA256, 240,000 rounds, salted. 10+ characters with letters and digits.
  Lockout: 5 wrong passwords lock the account for 15 minutes (admin can unlock).
  Idle lock: after 15 minutes without activity (changeable); Ctrl+L locks at once.
  Encryption: case names and data are encrypted (Fernet: AES-128 + HMAC-SHA256). The key is in
  %APPDATA%\TDBAssistant\data.key, protected by Windows DPAPI for this computer.
  Audit trail: every sign-in, failed sign-in, case opened, field changed (names of fields only,
  no values), status change, export, backup and user change. Each entry is chained with an HMAC,
  so Administration > Audit trail > Verify integrity detects altered or removed entries.

DPDP ACT FEATURES
  Privacy notice and recorded consent for clients (asked again when the notice changes);
  Privacy > Export my data; Privacy > Withdraw consent (flags cases for erasure);
  Administration > Erase case data permanently; retention period in Settings.

RESTORE ON ANOTHER COMPUTER
  Copy the backup .db into %APPDATA%\TDBAssistant\ as tdb_secure.db and the recovery key as
  restore.key, then start the program. Delete restore.key after the first successful start.

VERSION 1 DATA
  Administration > Import cases from version 1 reads the old unencrypted cases.db.
  Delete the old file after checking the import.

FILES
  app.py (screens, sign-in, admin), store.py (database, workflow, audit), security.py (passwords,
  keys), tabs.py (case screens, PDF report), tdb_core.py (TDB rules and calculations),
  test_core.py, test_store.py, smoke_test.py (tests).

Rules are summarised from TDB's Project Funding Guidelines and FAQ (tdb.gov.in). Screening aid
only; verify against the current guidelines before each submission. Not an official TDB tool.
