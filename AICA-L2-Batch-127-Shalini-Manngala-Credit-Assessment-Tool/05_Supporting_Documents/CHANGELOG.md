# Changelog

## v0.5.5 (Approved against recommended, ageing required, leaner Dashboard, Exceptions page)
- **Dashboard tables no longer cut words off:** every column of the Reviews and Ageing tables is at least as wide as its heading and
  text (Review period, Approved limit, Outstanding, Not yet due, "32 days overdue", "Large exposure"); spare width is shared out,
  and a narrow window scrolls sideways instead of clipping.
- **Approved against recommended:** the Total approved and Total recommended tiles open the same table (customer, grade, recommended,
  approved, difference, decision, reason). A required **Reason for difference** box on the Decision tab (migration 6) must be filled
  in to finalise whenever the approved limit differs from the recommended limit. Sample data: Al Noor approved below, Barka above,
  each with a reason.
- **Ageing is required to finalise** (zeros allowed; drafts may be partial). Outstanding and overdue are always worked out from the
  five boxes (read-only). Ageing for every sample customer, the drafts and the history; ageing table has a total row and a line that
  reconciles with the Overdue with us tile; automatic test that tile = sum of the overdue buckets. Older finals show "reassess to
  add ageing".
- **Dashboard re-ordered and simplified:** the Outstanding tile, the Exceptions tile and chart, the Customers tile group, the
  Requested limit column and the Overall score chart are removed. Order: limits and exposure, credit quality (Active, Rated, Average
  score, status and grade charts), reviews and renewals (with completed / in-progress assessment tiles), ageing, limits by grade and
  industry, customer overview, small strip for statements and documents. The Rated tile lists every active customer with its status.
  The overview keeps urgency order.
- **Plain traffic-light wording:** No concerns / Watch / Action needed / Not yet rated, with the rules printed under the chart,
  in its tooltip and in the reports.
- **Exceptions page** in the menu with search and Customer / Severity / Type filters, double-click to open the record, and the count
  on the menu item. **Filters and search** on all Dashboard lists and the Customer overview ("Showing x of y").
- The status rules are a small table under the two rings (rings the same size), not text under one ring.
- Layout fixes: the *Overdue more than 90 days* tile moved into the Ageing section; customer columns are left-aligned in the overview and
  the lists; the review and ageing tables share the width beside their charts (no cut-off text); chart legends are never clipped.
- Management report: score chart removed; presentation slide 4 now shows the review schedule instead.
- **FRESH_START.bat** puts the data folder aside under a time-stamped name (nothing deleted). Review mode and administrator login load
  the same demonstration data (automatic test compares them).

## v0.5.4 (Limit use, ageing and review schedule)
- **Unutilised limit** (approved limit less outstanding) per customer and in total; **Utilisation %**; new Dashboard tiles for
  unutilised limits, customers over their limit, customers using most of their limit and balances over 90 days.
- **Over-limit** customers are red ("Over limit") and a **High exception**; use at or above the policy alert level is amber.
- **Ageing of outstanding balances:** five boxes on the Exposure tab feed the outstanding and overdue totals automatically
  (migration 5, older assessments simply have no ageing and show "ageing not provided"). Dashboard bar chart (double-click a bar),
  per-customer ageing table, red flag for balances over 90 days.
- **Reviews and renewals:** the review date is when the approved limit expires. Four clickable tiles (overdue, within 30 days,
  31-90 days, up to date, with limits at stake), a chart that opens the table behind it, a table sorted by urgency and a
  "Next review" column. Review period by grade (A/B 12, C 6, D/E 3 months) and exposure (100,000 or more in the customer's own
  currency: at most 9 months; shorter applies), editable in Settings > Credit policy > Review schedule with change history.
  This replaces the old fixed "older than 12 months" rule.
- **% of total limits** (concentration) column; Customer overview and drill-down lists are centred.
- **Sample data:** all dates are relative to today; ageing for three customers; one customer over its limit, one near its limit;
  a sixth customer (Barka Fresh Foods, grade B, assessed about ten months ago).
- Reports show the ageing lines; the management report and presentation show unutilised limits.
- Documents: ERP / online / multi-user are listed as future enhancements; the assumption that outstanding balances are kept up to
  date is stated in the user guide, project summary and scoring method.

## v0.5.3 (Forgot password and Review mode)
- **Forgot password?** on the Sign in screen. The program is offline, so it cannot e-mail a link: an Analyst is told to ask an
  administrator (Settings > Users > Reset password); an administrator uses a **recovery key**.
- **Recovery key:** created automatically when the first administrator is set up (shown once, must be confirmed as saved, can be
  saved to a text file) and any time in Settings > Users > Create recovery key. Stored only as a salted hash; works once and is
  used up by a successful reset; a new key replaces the old; only active administrators can use it. Created, failed and
  successful uses are all in the Audit Trail.
- **Review mode** (`main.py --review`, `REVIEW_MODE.bat`, or `Start_Review_Mode.bat` beside the EXE): own data folder (real data
  never touched), fresh every time, demonstration account (username `reviewer`) shown on the Sign in screen, demonstration
  portfolio loaded, title bar says REVIEW MODE. Login, roles and the audit trail are unchanged - only the setup is done for the
  reviewer. Login was deliberately NOT removed: roles, locking and the audit trail depend on knowing who is signed in.
- Self-check (`--selftest`) now also proves the recovery key and review-mode preparation work.
- User guide updated (Forgot password, Review mode, recovery key in Users, troubleshooting row).

## v0.5.2 (Phase 5, part 3 - icon, EXE build, user guide, demonstration data)
- **Program icon** (window, taskbar and EXE file).
- **User guide** (docs/USER_GUIDE.docx) with a **User guide** button in the program header.
- **Settings > Demonstration data:** loads the made-up sample portfolio into an empty database, so the packaged EXE can be tried
  without typing anything in. Refuses if any customer exists (real data is never mixed with it). The loader moved into the
  program (app/demo_data.py); load_test_data.py remains as a thin starter.
- **EXE build (build_exe.bat):** runs the tests, refreshes the guide, builds one EXE with all libraries (Word, PDF, Excel,
  PowerPoint, charts) and then runs `--selftest`, which proves the EXE can create every report and a backup in a temporary
  folder, without touching your data.
- `main.py --selftest` available for the Python version as well.

## v0.5.1 (Phase 5, part 2 - Users, Backup and restore, Audit Trail)
- **Change password** button in the header for every user.
- **Settings > Users:** add users, edit name and role, reset a password, deactivate / activate. Users are never deleted; you cannot
  deactivate yourself or remove the last active administrator. Every action is in the Audit Trail.
- **Settings > Backup and restore:** one zip with the database and all customer documents plus a manifest with checksums.
  Restore checks the file first (damaged, wrong file or newer-version backups are refused), saves a safety copy of the current
  data, then restores database, documents and policy settings and signs everyone out. Optional automatic backup when the
  program closes (keeps the newest N; manual backups are never deleted). Reminder when no backup was made for 7 days.
- **Audit Trail:** filters for user, action and dates (your local dates), search, and Export to Excel (all matching entries).
- Found by testing and fixed before release: two backups made in the same second could share a file name.

## v0.5.0 (Phase 5, part 1 - Settings: credit policy)
- **New Settings screen (administrators only)** with an editable credit policy: financial / non-financial weights, grade cut-offs,
  the Critical-flag cap and High-flag downgrade rule, financial score category weights, ratio cut-offs, audit and trend
  adjustments, limit percentages by grade, rounding and an optional overall ceiling, red flag levels, document/ageing analysis
  tolerances. Each value shows the standard beside it; edited values turn amber.
- Every save needs a reason, is checked first (weights must add to 100, cut-offs must fall from A to D, a better grade cannot get
  a smaller limit percentage, ...) and is recorded in the Audit Trail with each old -> new value. **Change history** tab.
- **Restore standard settings** button (recorded as a new version).
- **Policy versions:** each assessment records the policy version it was scored under. Final assessments are never recalculated
  and their reports keep the original weights, grade bands and rounding. Drafts use the policy in force when calculated.
- Reports now describe the policy the assessment was scored under (weights, grade cut-offs, rounding, ceiling).

## v0.4.8 (Phase 4 - self-test pass)
- Management presentation: the "Key exceptions" slide now shows the full finding and suggested action (wrapped on two lines)
  instead of cutting them short with "...". Shows the 8 most severe items.
- Internal tidy-up (unused import). Full self-test run: 295 + 268 automated checks, scenario self-test, and the Word, PDF, Excel
  and PowerPoint reports were generated from the sample data and viewed page by page.

## v0.4.7 (Phase 4 - New look for the whole application)
- **Look and feel** now follows the "Meridian" style you showed: light page background with white rounded cards and thin borders,
  light sidebar (white, soft blue highlight for the open screen, small IC logo), white header with a thin line.
- **Dashboard tiles:** small grey caption on top, the figure below in a monospaced bold font, a coloured line along the top edge
  and a faint tint. Green / amber / red tiles show a small OK / Watch / Action pill. Blue stays the main colour; teal and purple
  are used only as thin accent lines (amounts in teal/purple, statements purple, documents teal).
- **Charts** have a softer, lighter style (light grid, no top/right frame, Segoe UI); the history line has a soft shaded area.
- **Compare history:** the Overall/Financial/Non-financial period choice is now a pill selector.
- No change to calculations, data or reports.

## v0.4.6 (Phase 4 - Dashboard and assessment list tidy-up)
- **Credit Assessment list:** Requested limit, Recommended limit and Approved limit now sit side by side (then Decision).
- **Dashboard - amounts on top:** a new first section "Credit limits and exposure" with Total approved limits, Total recommended
  limits, Outstanding with us and Overdue with us (double-click the last two to see which customers).
- **Dashboard - clearer titles:** tiles are grouped under headings (Credit limits and exposure, Credit quality of the portfolio,
  Customers, Financial statements and assessments, Customer documents, Scores limits and industries) and renamed in plain words
  (for example "High-risk customers (grade D or E)", "Statements waiting for verification", "Assessments in progress (drafts)").
- **Customer overview slimmed down:** Customer, Status, Grade, Score, Requested, Recommended, Approved limit, Latest assessment.
  Removed the Verified / Draft / Latest verified period / Decision columns.
- **Fixed: a customer with only a Draft assessment showed a grade (for example Gulf Steel as B) although its status was
  "Not yet rated".** The overview now shows grade, score and limits only from Final assessments; a draft-only customer shows
  "Draft only (date) - not rated".

## v0.4.5
- Fixed one automatic test that was wrong for the real Windows window (no change to the application itself).

## v0.4.4 (Phase 4 - starting from the previous assessment, and a better Compare screen)
- **Start from previous assessment (Credit Assessment window, tab 1):** a button copies the ratings and comments of the customer's
  last Final assessment. Every copied rating is marked *Confirmed* (tick box) only when you tick it or change the rating; the
  window shows how many are still to confirm, and **Confirm all carried-over ratings** is there for a quick review. Years in
  business is recalculated, not copied. The assessment **cannot be finalised** while any copied rating is unconfirmed. If nothing
  at all was changed and the earlier assessment is more than 12 months old, the analyst notes must explain why. A saved draft
  remembers what is still unconfirmed. The audit trail records the source assessment and how many ratings were changed.
- **New assessments are never silently pre-filled:** only the *Existing limit* is filled in (from the last approved limit). Last
  time's outstanding, overdue, security and requested figures appear in grey as "last time: ..." for reference and must be
  re-entered. Decision and notes always start blank.
- **Compare screen:** choose Earlier and Later, then click **Apply** - the comparison and the chart update together. The chart now
  shows only the period you chose (Earlier to Later, including the assessments in between). You can switch the chart to "Only the
  two chosen" or "All assessments", and choose which scores to draw (Overall, Financial, Non-financial). The two assessments being
  compared have a red ring on the chart.

## v0.4.3 (Phase 4 - second round of revisions)
- **Compare history fixed:** the Earlier / Later boxes no longer fail when you change them. Choosing the same assessment on both
  sides now moves the other side to its neighbour automatically, and choosing an Earlier that is later than the Later puts them in
  date order. The screen updates every time.
- **More sample data for the requested limit:** new customer *Muscat Packaging LLC* (strong, request within policy); Al Noor now has
  four assessments (2023-09-30 within policy, 2024-09-30, 2025-03-31 above policy, 2025-09-30 draft asking for much more with some
  security); Gulf Steel's draft is within policy only because of the 100,000 security. Existing sample data is kept; the update adds
  the new records.
- **Credit Assessment Report shortened:** main report is about 3 pages (summary with score chart, strengths and concerns, red flags,
  credit limit and exposure with a chart, decision, sign-off). Detail moved to **Annexures A to E** (customer profile, financial
  analysis with trend and category charts, non-financial scorecard, limit calculation, basis of scoring). Word and PDF.
- **Credit limit and exposure explained in plain words:** lettered lines A to K ("Limit requested", "Limit recommended by the policy",
  "Security we hold", "Most the policy supports", "Request compared with the policy", "Existing limit used", "Room left"...) with a
  meaning for each and a one-sentence Result. The Excel report's limit sheet uses the same wording.

## v0.4.2 (Phase 4 revisions after your review)
- **Documents:** new **Save copy...** button (saves the stored file wherever you choose, with its name). **Open file** now opens a
  read-only temporary copy, so editing it in Word can never alter the stored document. **Edit details** can now change the
  **title and the file name**, and has **Replace file...** to attach a newer version (the earlier file is kept, everything audited).
  A red notice at the top of the page explains any expired / expiring document and what it will do to new assessments.
- **Management Reports (new page):** Management report (Word or PDF), Management presentation (PowerPoint, about 10 slides) and
  Exceptions report (Excel with filters and an "action taken" column, Word or PDF). Exceptions found: weak grades, Critical / High
  red flags, overdue, limit above 100%, approved above recommended, missing / draft / old assessments, no verified financials,
  expired / expiring documents.
- **Dashboard redesigned:** traffic-light tiles (green / amber / red), doughnut charts (customer status, grades, exceptions), bar
  charts (scores, limits by grade, industries), a Status column in the customer table. Double-click any tile, chart segment, bar
  or row to see the list behind it. Grade and industry tables were replaced by their charts.
- New library `python-pptx` (installed automatically by the update step; only the PowerPoint needs it).

## v0.4.1
- Fixed an automatic test that opened a real pop-up window and made the update wait forever. Tests now fail instead of hanging if a pop-up is ever opened. No change to the application.

## v0.4.0 (Phase 4 - for your review)
- **Reports:** Credit Assessment Report as Word, PDF or Excel for any assessment (Final, or Draft marked DRAFT):
  summary, customer profile, financial tables, scorecard, red flags, limit calculation, exposure, decision, sign-off.
  Button "Create report..." on the Credit Assessment page and inside the assessment window.
- **Compare / history:** score-history chart and side-by-side comparison of two assessments of a customer
  (grade, scores, limits, ratios, scorecard factors, red flags new / cleared / continuing).
- **Documents:** new page to attach files to customers (copy stored in the application), category, issue and expiry
  dates, open / edit / remove with reason, integrity check, all audited. Expired documents show in red and raise a
  Medium red flag in new assessments (never changes the grade).
- **Dashboard:** cards for documents on file / expired / expiring and total approved limits; all drill-down enabled.
- Sample data: sample documents and an earlier Al Noor assessment. Tests never touch real data any more.

## v0.3.2
- Dashboard drill-down: double-click any card (customers, statements, assessments) or any row of the overview,
  industry and grade tables to see the list behind the number; double-click an item in that list to go straight to
  its record (Customer Master, Financial Information or the assessment itself).

## v0.3.1 (fixes from the Phase 3 user test)
- Credit Assessment page now lists the assessments of **all customers** (new Customer column); the "Show" drop-down
  can narrow it to one customer. New assessment uses the chosen customer or the selected row's customer.
- Finalise now checks what is missing (incomplete scorecard, no decision, etc.) **before** asking for confirmation,
  and no longer leaves a stray draft behind when refused.
- Dashboard rebuilt: 8 summary cards in one tidy grid (adds Final / Draft assessments), a customer overview table
  with each customer's latest assessment grade, score and limit, industry and grade tables sized to their content,
  page scrolls instead of leaving a large blank area.
- Table columns are measured directly so text such as "Transportation and Logistics" is never cut off.

## v0.3.0 (Phase 3 - for your review)
- **Credit Assessment** page: 15-factor non-financial scorecard, overall score, grade A-E, red flags (automatic and manual),
  recommended credit limit (lowest of net worth / working capital / turnover basis), exposure comparison, decision and
  notes. Draft assessments can be edited and discarded; Final assessments are locked in the database and audited.
- "Start credit assessment" button on the Financial Analysis page.
- Sample data now includes a weak company (Sunrise Contracting) and sample assessments (Final and Draft).
- New documents: docs/SCORING_METHOD.md (every weight and threshold), docs/PHASE3_SELFTEST_REPORT.md, docs/TEST_CHECKLIST_PHASE3.md.
- 231 automatic tests (49 hand-calculated scoring tests, 13 end-to-end assessment tests, screen tests).

## v0.2.3
- Dashboard redesigned: second row of cards (verified statements, drafts awaiting verification, customers
  without verified financials), a per-customer financial status table, and an industry table that no longer
  stretches across the page. Includes all v0.2.2 fixes (table sizing, maximised start, etc.).

## v0.2.2 (fixes from the Phase 2 user test)
- Application starts maximised.
- All tables: columns size to their content; very long text is capped and shows in full on hover
  (fixes cut-off bank names, dates, sources and growth figures).
- Trends tab: no stretched last column, full table visible, the page scrolls; chart axis in thousands.
- Ageing dialog: placeholder now reads "enter amount (0 if none)".
- "Fill empty boxes with 0" no longer fills the optional "as reported" cross-check totals.
- Saving a statement, facility or ageing row without changes no longer writes an audit entry.

## v0.2.1
- **UPDATE.bat**: one double-click installs the newest ICAT_v*.zip from Downloads/Desktop into C:\ICAT,
  runs the automatic tests, loads the test data and starts the application.
- Ready-made Excel import file in `test_data` (two valid years and one deliberately invalid column).
- Shorter Phase 2 test checklist with the exact figures to expect.

## v0.2.0 - Phase 2 (Financial information and analysis)
- New screens: **Financial Information** (statements, bank facilities, receivables and payables
  ageing) and **Financial Analysis** (ratios, trends with charts, validation, facilities and ageing review).
- Statement entry for balance sheet, profit and loss and cash flow; empty = not available (never silently zero).
- Draft / Verified workflow: only Verified statements feed the analysis. A statement with validation
  ERRORS can be verified only after the analyst records an explanation for each error.
- Excel import with a downloadable template (up to five periods per file). Imports always arrive as Draft.
- 27 ratios (liquidity, solvency, profitability, efficiency, cash flow, working capital) with the formula,
  an N/A reason when they cannot be calculated, and a plain-language interpretation.
- Trend analysis over up to five annual statements with improving / deteriorating flags and charts.
- Validation: balance sheet, P&L and cash flow cross-checks; mixed basis, audit-status mix, gaps in years,
  unusual year-on-year swings.
- Database upgraded to schema 2 automatically (a backup of your data is taken first).
- Customer Master has an **Open financials** button. load_test_data.py now also loads sample financials.
- Known limits: statements cannot be deleted (correct and re-verify instead); no currency conversion
  (each statement is analysed in its own currency; trends use one currency/basis only).

## v0.1.2
- Tables: every column now sizes to its content (no more cut-off headings or names); long tables
  scroll sideways instead of truncating text.
- Version number shown in the window is now correct.
- Added load_test_data.bat / .py (sample customers for testing).

## v0.1.1
- First-run dependency installer moved to `app/bootstrap.py` and covers all libraries the full
  application will use (PyQt6, openpyxl, python-docx, reportlab, matplotlib). Installs only what is
  missing, only once, never inside the packaged EXE. Eight automated tests added.

## v0.1.0 - Phase 1 (Foundation)
- Project structure, SQLite database with migrations, automatic integrity check and
  automatic pre-update backup.
- First-run administrator setup, login, PBKDF2 password hashing, admin/analyst roles.
- Read-only audit trail (database-enforced), viewable by administrators.
- Customer Master: add, edit, search, filter, deactivate/reactivate (no deletion), directors,
  shareholding, group and related parties, duplicate and input validation.
- Dashboard with live customer counts and industry breakdown.
- Dependency check on first run from source (skipped in the packaged EXE).
- 41 automated logic tests + UI smoke tests.
