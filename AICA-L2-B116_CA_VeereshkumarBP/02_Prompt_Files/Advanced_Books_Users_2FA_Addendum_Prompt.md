# SHYV Pro Books — addendum prompt: advanced books, users and roles, client books, two-factor login (v3.0)

> Used after the v2.1 prompt, the PWA addendum and the login / live sync / Android addendum, in the same conversation. Choices made before running it: all four core books features; period types months, quarters, financial years and custom ranges; cash flow, depreciation, bank reconciliation, ratios and budget; standard roles; new books only by owners of existing books; users added by email or mobile; rights by module group; two-factor login optional. The app was renamed from InvoiceBook Pro to **SHYV Pro Books** at this stage.

---

Extend the app without breaking anything that already works (double-click, Google Sites, PWA, Android app, live sync, all books and reports). Keep the SQL upgrade-safe: it must run on an empty project, on a v2.2 project with data, and twice in a row.

**0. Name**
- Call the app **SHYV Pro Books** everywhere: page title, login page, top bar, install name ("SHYV Books" as the short name), authenticator label, backup file name and the HTML file name `shyvprobooks.html`.

**1. Period locks**
- Keep the whole-books lock date and add separate lock dates for sales (invoices, credit notes, receipts), purchases and manual vouchers.
- Lock dates change only through one database function that needs a reason (at least 3 characters) and writes a lock history row (old date, new date, reason, who, when). Direct updates of the lock columns must be ignored.

**2. Year-end closing and unlimited years**
- Financial years run from the first year with data to the current year, with no end year to set up.
- "Close year" moves the year's profit or loss to the capital account(s) — one ledger, or partners in a profit-sharing ratio adding to 100%, or "Surplus in Statement of Profit and Loss" for a company — through a Closing voucher dated 1 April of the next year, optionally transfers drawings to capital, and locks the books up to 31 March. The closed year's P&L must still show its result. Refuse a second close; refuse unlocking a closed year; allow "Reopen" only with a reason. The closing voucher cannot be edited or deleted by hand.

**3. Analysis**
- Comparison of 1 to 5 periods (months, quarters, financial years or custom date ranges) for P&L (movement for the period), Balance Sheet and trial balance (as at each period end), with change and % change against the previous column, and a tally check for each Balance Sheet column. CSV and print.
- Cash flow statement (indirect method, operating / investing / financing) with a check that closing cash agrees with the Balance Sheet.
- Ratios for two years (current, quick, debt-equity, margins, return on capital, debtor and creditor days, and so on).
- Budget vs actual by ledger for a financial year (year to date prorated or full year), favourable / adverse.

**4. Bank reconciliation**
- For each bank ledger, let the user enter the date an entry cleared in the bank statement; list uncleared cheques and deposits and work out the bank reconciliation statement against the statement balance.

**5. Fixed assets and depreciation**
- Asset register (name, asset ledger, date put to use, cost, residual value, life, SLM / WDV, Income-tax block).
- Book depreciation, time-proportionate for the year; post one journal on 31 March (warn if already posted).
- Income-tax depreciation by block: opening WDV, additions (180 days or more / less than 180 days), sales, half rate for less than 180 days, closing WDV, short-term capital gain if the block ceases. Default rates editable, with a note to confirm the prescribed rates.

**6. Users, roles and client books**
- One login can be a member of many sets of books. A dropdown in the top bar switches books; live sync and all screens follow the chosen books.
- Roles: Owner, Accountant, Billing clerk, Auditor (view only), Viewer, with default rights. The owner can change rights per module — Sales, Purchases, Vouchers, Masters, Reports, Settings and users — to No access, View or Edit.
- The owner adds users by email or 10-digit mobile number (the login must already exist in Supabase Auth; no invitations from the app). The last owner cannot be removed.
- Only an owner of existing books can create new client books. The first login on a new project gets the main books; nobody else gets books automatically.
- Enforce every right in the database (Row Level Security and every function), not only in the menus.

**7. Two-factor login (optional)**
- Users can switch on an authenticator-app code (Supabase MFA, TOTP) in Settings > Security, with a QR code and a verify step; switch it off again.
- At login, if the user has 2FA, ask for the 6-digit code before showing anything.
- An owner can require 2FA for a set of books; a user without it sees no data in those books until they set it up. Turning the requirement on needs the owner's own 2FA.

Still: no alert(), confirm() or prompt(); escape all user text; dummy data only; give full files.
