# Prompt notes — how the prompt was used

**Prompt file:** `InvoiceBook_Pro_Prompt_v2.1.md` (kept exactly as used)
**AI tool:** Claude (Anthropic)
**Output asked for:** two files — `supabase_setup.sql` and `invoicebook.html` (plus the PWA files from the addendum)
**Name:** the prompt calls the app *InvoiceBook Pro*. It was renamed **SHYV Pro Books** in version 3.0; the HTML file is now `shyvprobooks.html`. The original prompt is kept unchanged because it is the prompt actually used.

## Why the prompt is written this way

| Section of the prompt | Purpose |
|---|---|
| Opening ("I am a Chartered Accountant, not a programmer… exactly 2 files") | Fixes the role, the deliverable and the order: SQL first, then HTML with the same names |
| 1. What this app is | Sets the design rule "the database is the boss" so totals and numbers cannot be tampered with from the browser |
| 2–3. Professions and document types | Turns professional knowledge (RCM for advocates, bill of supply for doctors, composition wording) into rules |
| 4. Screens | Lists every screen, field and button so nothing is left to guesswork |
| 5. GST & money rules | Gives exact formulas and rounding so the browser preview and the database agree to the paisa |
| 5A. Books of accounts | Specifies the chart of accounts, posting rules, period lock and financial-statement heads |
| 6. Checks | Validation rules, enforced twice (browser and database) |
| 7. Look and feel | Premium design, dark mode, no browser pop-ups, print layout |
| 8. Supabase | Exact table, column and function names so the two files match |
| 9. Security | RLS, no delete on invoices, revoked anonymous access, upgrade-safe SQL |
| 10. How to answer | Output format and a self-check list for the AI |

## Iterations after generation

The generated code was run on a local PostgreSQL database and in a headless browser with dummy data. Six defects were found and corrected:

1. A `%` sign inside a database error message (PostgreSQL reads it as a placeholder) stopped the SQL file.
2. A loop variable had the same name as a table alias inside the rebuild function.
3. Picking a saved service redrew the items table while the cursor left the field (browser error).
4. The Reports screen used a helper before it was defined, so the first report failed to load.
5. On a phone the top menu was squeezed to zero width.
6. CSV exports carried Indian digit grouping, which spreadsheets read as text.

## PWA addendum (v2.1.1)

`PWA_Addendum_Prompt.md` was run afterwards to make the app installable. It adds `manifest.webmanifest`, `sw.js` and icons, an Install app button, an offline banner and shortcut links. The service worker caches only the app's own files — never login or database traffic — so no client data is stored on the device (DPDP Act 2023). Checked in Chromium: no installability errors, service worker active, app opens offline with a clear message.

## Login, live sync and Android addendum (v2.2)

`Login_LiveSync_Android_Addendum_Prompt.md` added: email-code login (mobile SMS/WhatsApp code built in but switched off until an SMS provider and TRAI DLT registration are in place), live sync through Supabase Realtime filtered by the user's own id, and an Android APK as a Trusted Web Activity of the hosted PWA. Tested: email and mobile code flows, two-device live update, and a full regression.

## Advanced books, users and two-factor addendum (v3.0)

`Advanced_Books_Users_2FA_Addendum_Prompt.md` renamed the app to SHYV Pro Books and added: module-wise period locks with a reason log; year-end closing that carries the books into every following year (with partner split and reopen); comparison of 1 to 5 months, quarters, years or custom periods; cash flow statement, ratios and budget vs actual; bank reconciliation; fixed asset register with book and Income-tax depreciation; users with roles and custom rights; client books with a dropdown; and optional two-factor login. Tested in the database (year-end, locks, roles enforced on direct calls, 2FA levels) and in the browser (every new screen, a billing clerk's limited view, 2FA set-up and login). Two defects found by testing were fixed: the lock shown after closing a year was stale until reload, and the start-up code could run before the new screens had loaded.

## Points checked against the law before building

- GST rates 0 / 0.25 / 3 / 5 / 18 / 40 — Notification 9/2025-Central Tax (Rate), from 22 September 2025 (12% and 28% kept only for old bills).
- Legal services by advocates under reverse charge — Notification 13/2017-Central Tax (Rate), Sl. No. 2.
- TDS on professional fees 10% and technical services 2% — section 393(1), Table Sl. No. 6(iii), Income-tax Act 2025.
- Balance Sheet and P&L heads — ICAI Guidance Note on Financial Statements of Non-Corporate Entities, and Schedule III Division I.
- Income-tax depreciation by block of assets, half rate for assets used less than 180 days — section 33, Income-tax Act 2025 (rates kept editable as they are prescribed).
- Cash flow statement, indirect method — AS 3 (ICAI).
