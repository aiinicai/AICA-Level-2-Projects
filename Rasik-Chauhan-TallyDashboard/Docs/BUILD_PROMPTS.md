---
title: "Tally Business Dashboard - Step-wise Build Prompts"
subtitle: "17 prompts to rebuild the software with any AI coding tool"
date: "December 2026 - version 5.4 (open edition)"
---

# How to use these prompts

- Give the prompts to an AI coding assistant **one at a time, in order** (Claude with a code workspace, Claude Code, or any other AI coding tool or mode).
- After each prompt, ask the tool to **build, run on a test company, and compare one figure with Tally** (sales total or net profit) before giving the next prompt.
- Replace the parts in angle brackets, such as `<company name>`, with your own values.
- Each prompt stands on its own, so you can also use a single prompt to add that feature to another project.

# Flow of prompts

```
 Stage 1  FOUNDATION        P1 Goal & rules -> P2 Read Tally -> P3 Engine -> P4 Screens
                                                     |
 Stage 2  OUTPUT            P5 Excel/PDF/Word  ->  P6 Several companies, linked once
                                                     |
 Stage 3  LICENSING         P7 Key per company -> P8 Google Sheet script -> P9 Setup file
                                                     |
 Stage 4  TEST AND SHIP     P10 Test all  ->  P11 Try on my PC  ->  P12 Package
                                                     |
 Stage 5  MULTI-COMPANY     P13 Auto-detect Tally port and licence key
                                                     |
 Stage 6  CORRECT FIGURES   P14 Stock ledgers, profit equal to Tally
                                                     |
 Stage 7  ANALYSIS          P15 State-wise, party-wise, cash flow, expense mode, ageing
                                                     |
 Stage 8  TWO REPORTS       P16 Management summary + Detailed report
                                                     |
 Stage 9  OPEN EDITION      P17 Remove licence, add backup (local + Google Drive) and restore
```

| Stage | Prompts | What you have at the end of the stage |
|---|---|---|
| 1. Foundation | 1 to 4 | A desktop program that reads Tally over XML, saves tables and shows a dashboard in its own window |
| 2. Output | 5 and 6 | Excel, PDF and Word downloads; several companies, each linked once, with a Refresh button |
| 3. Licensing | 7 to 9 | A licence key per company, checked against a Google Sheet, for a set number of days; a setup file |
| 4. Test and ship | 10 to 12 | A tested build and a zip to hand over |
| 5. Multi-company | 13 | The program finds the Tally port and the licence key by itself |
| 6. Correct figures | 14 | Stock read from Stock-in-Hand ledgers, so net profit equals Tally |
| 7. Analysis | 15 | State-wise and party-wise contribution, cash and bank flow, expense mode, ageing |
| 8. Two reports | 16 | A short Management summary for decisions and a Detailed report for reference |
| 9. Open edition | 17 | No licence key; works for any company on any computer; backup to a local folder and Google Drive, and restore |

# The prompts

## Prompt 1 - Goal and ground rules

```text
I want my own desktop reporting software for TallyPrime, without Power BI.
Ground rules for everything you build:
- One Windows .exe written in Go using ONLY the standard library (no internet packages), built with GOOS=windows GOARCH=amd64 and -ldflags "-H windowsgui -s -w".
- The user interface is HTML/CSS/JavaScript embedded in the exe with go:embed, served on 127.0.0.1 (port 8765, next free port if busy) and opened in Chrome (first) or Edge in --app mode. Never Internet Explorer.
- Works fully offline except licence activation.
- Data and settings live in %LOCALAPPDATA%\TallyDashboard.
First give me the folder layout and the plan; do not write code yet.
```

## Prompt 2 - Read Tally (the extractor)

```text
Write tally.go: a client for the TallyPrime XML server (http://<host>:9000).
- Use TDL Collection export requests with SVCURRENTCOMPANY, SVFROMDATE, SVTODATE.
- Read: list of open companies (Name, BooksFrom); Groups (Name, Parent, IsRevenue, IsDeemedPositive, AffectsGrossProfit); Ledgers (Parent, OpeningBalance, ClosingBalance, PartyGSTIN, State); Voucher types; Cost centres; Vouchers month by month from books start to today (fall back to one full-period request if Tally ignores the dates).
- For each voucher keep all ledger lines (ALLLEDGERENTRIES.LIST and LEDGERENTRIES.LIST, plus ACCOUNTINGALLOCATIONS.LIST inside inventory lines), cost-centre allocations and bill allocations (Name, BillType, Amount). Skip cancelled and optional vouchers.
- Tally shows debit as negative: flip so Debit = +. Strip invalid character references like &#4;. Read UTF-16 or UTF-8 replies.
- Work out for each group its primary group, nearest reserved group, nature (Asset/Liability/Income/Expense) and path.
- Write CSV tables Company, Groups, Ledgers, VoucherTypes, Vouchers, LedgerEntries, CostCentres, CostAllocations, BillAllocations into a temp folder, then replace the files one by one (a folder in use cannot be renamed on Windows).
- Friendly error when Tally is not reachable, telling the user to set TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration: Both, port 9000.
Also give me a mock Tally server in Python to test it.
```

## Prompt 3 - The analytics engine

```text
Write web/engine.js (plain JavaScript, no libraries) that loads those CSVs and computes, for any period:
- Sales split into Contract Receipts and Material Sales, total and site-wise; other income.
- Expenses by head (auto-suggested from ledger names, editable) and by site.
- Sites: if cost centres are used, report by cost centre AND allow ledger-wise; if not, ledger-wise only (ledger -> site and party -> site mapping). Expenses with no site are shared among sites in turnover ratio (switchable).
- Profit total and site-wise, matching Tally's P&L.
- Debtors and creditors: opening, invoices, received/paid, closing, also site-wise; bill-wise using Agst Ref matching, otherwise FIFO; old dues vs current year; ageing; list over 180 days (setting); average realisation and payment days; each party's % of sales or purchases.
- Receipts and payments; cash flow overall and per bank and cash, deposits and withdrawals separately, Operating/Investing/Financing/Transfers; a cash-only control view by head with Sec 40A(3) (over Rs 10,000 per party per day) and Sec 269ST (Rs 2 lakh or more) alerts and negative cash balance.
- GST site-wise: output liability, input credit, paid by credit, paid in cash.
- Ratios and rule-based suggestions, with comparison to the previous comparable period.
Give me a Node test that checks: net profit equals Tally's P&L, every party's opening + debits - credits = closing, cash/bank opening + in - out = closing, and the sum of site profits equals the total.
```

## Prompt 4 - The dashboard screens

```text
Write web/index.html and web/app.js: a clean dashboard with a left menu (Summary, Sales, Expenses, Site-wise profit, Debtors, Creditors, Cash & bank flow, Cash control, Receipts & payments, GST, Ratios, Suggestions, Settings), a top bar with period (financial years and custom dates), site basis, Refresh from Tally, Download menu and status.
- KPI tiles, SVG bar and column charts with hover tooltips, sortable and searchable tables with totals.
- Indian number format (lakh/crore).
- Settings screen to map ledgers to heads, sales types and sites, saved through /api/settings.
If the page finds no fetch or Promise (old IE engine), show a clear message instead of a blank page.
```

## Prompt 5 - Downloads in Excel, PDF and Word

```text
Add a Download menu with Full report and This page, each in Excel, PDF and Word, plus Print.
- Excel: my own .xlsx writer in JavaScript (zip without compression + CRC32), one sheet per table plus a Summary sheet with suggestions.
- PDF: POST the finished report HTML to /api/pdf; the Go server prints it with the installed Chrome or Edge in headless mode (--headless --print-to-pdf, no header/footer, hidden window, 120 s timeout). If that fails, fall back to the print window.
- Word: my own .docx writer in JavaScript that walks the report and writes headings, KPI tiles as tables, tables with header rows, charts as PNG images (SVG -> canvas), suggestions as coloured paragraphs; A4 landscape with page numbers.
Test that all three files open correctly.
```

## Prompt 6 - Several companies, linked once

```text
Make the software work for any number of Tally companies on one computer.
- companies.json keeps each linked company: id (hash of the name), name, Tally host and port, linked date, last refresh.
- Each company has its own data folder and its own settings.
- A company list at the top switches between them; '+ Link another company' opens the link wizard.
- Link wizard: Step 1 find Tally (host, port) and list open companies; Step 2 choose the company; Step 3 enter that company's licence key; then read its data once.
- After linking, Tally is read ONLY when the user clicks Refresh from Tally: no auto-refresh, no refresh on opening.
```

## Prompt 7 - Licence per company with a Google Sheet

```text
Add licensing: ONE KEY PER COMPANY PER COMPUTER, verified on my Google Sheet.
- Machine ID = SHA-256 of Windows MachineGuid + C: volume serial, shown as XXXX-XXXX-XXXX-XXXX.
- Activation (internet needed once) sends action, key, machine, company, a random nonce to my Apps Script web app. The reply holds ok, code, key, machine, company, validTill, status, serverDate, nonce and an HMAC-SHA256 signature over ok|code|key|machine|company|validTill|status|serverDate|nonce with a shared secret. Reject a reply whose signature, nonce, machine or company does not match.
- Store each company's licence encrypted (AES-256-GCM, key from secret + machine + company id) in a file and a copy in HKCU\Software\TallyBusinessDashboard.
- Valid while today <= ValidTill (inclusive). Works offline until then; stops after it. If the PC clock is set back more than a day before the last use, refuse until verified online.
- Check online silently every 6 hours when internet is available: picks up renewals and blocks; never stops a valid copy because of a network error.
- Renewal screen per company; licence badge with days left; warning in the last 15 days.
- All data endpoints return 403 unless the open company's licence is valid.
- The licence server URL sits in a fixed-length marker string in the exe so I can stamp it later with: TallyDashboard.exe --set-licence-url <URL> <file>.
```

## Prompt 8 - The Google Sheet and Apps Script

```text
Write LicenceServer.gs, bound to a Google Sheet with columns Key, Customer, Contact, Company, Days, Status, MachineID, ActivatedOn, ValidTill, LastCheck, PC, Notes, and a Summary tab.
- Menu 'Licence': Set up sheet, Generate new key (customer, company or blank, days default 365), Generate several keys, Free a key for a new computer, Refresh summary.
- doGet(action=activate|renew|check): unknown key -> invalid; Blocked -> blocked; Company filled and different -> other_company; bound to another machine -> other_machine.
- First activation binds MachineID and Company, sets ActivatedOn = today (Asia/Kolkata) and ValidTill = start + Days, where start = the latest ValidTill of this machine+company if not yet ended, else yesterday.
- Use LockService; sign every reply with the same HMAC as the program; dates as text yyyy-MM-dd.
Give me deployment steps: Deploy as Web app, Execute as Me, Access Anyone. Also a Python mock of the same logic for testing.
```

## Prompt 9 - The setup file

```text
Make the same exe act as its own installer when its file name contains 'Setup':
- Ask 'Install?' (Yes/No), close any running copy, copy itself to %LOCALAPPDATA%\Programs\TallyBusinessDashboard\TallyDashboard.exe (no admin rights).
- Create Desktop and Start-menu shortcuts (PowerShell WScript.Shell, fallback .url file) and an 'Uninstall' shortcut.
- Register in HKCU ...\Uninstall so it shows in Settings > Apps.
- TallyDashboard.exe --uninstall removes shortcuts and the program and asks whether to keep licences and data.
Also write Set_Licence_URL.bat that asks for the Web app URL and writes TallyDashboard_Setup_ready.exe.
```

## Prompt 10 - Test everything

```text
Test with the mock Tally and mock licence server, and show me the results:
- licence: wrong key, blocked key, key reused for a second company, key fixed to another company, 30-day key, expiry, renewal adding days after the end date, blocking later, offline use, clock set back;
- two companies linked with separate keys; switching between them; one expired while the other still works;
- the CSVs from the Go reader are identical to a known-good extraction;
- all downloads (Excel, PDF, Word) for full report and one page open without errors;
- the browser console shows no errors on any screen.
```

## Prompt 11 - Try it on my PC

```text
Copy the setup file to <folder on my PC>, run it, link my company <company name> with a test key from my sheet, refresh, and download one report in each format. Compare the figures with Tally's Profit & Loss and Balance Sheet for <financial year>.
```

## Prompt 12 - Package and hand over

```text
Make a zip with: Vendor/TallyDashboard_Setup.exe, Vendor/Set_Licence_URL.bat, Vendor/LicenceServer.gs, Vendor/Licence_Sheet_Template.xlsx, HOW_TO_SET_UP.txt. Write the set-up guide for me (Google Sheet, making keys, renewals, blocking) and for my customers (install, link company, refresh, download).
```

## Prompt 13 - Auto-detect Tally port and licence key

```text
More than one Tally company can be open on different ports (for example 9000 and 9001). Change the program so the user never types a port:
1. On start, scan ports 9000 to 9010 on localhost. For each port that answers Tally XML, list the open companies.
2. For each company found, look in the local licence store for a key saved for that company name. If a key exists and is valid (not expired, verified with the Google Sheet or cached signed reply), link that company automatically.
3. If exactly one company has a valid key, open its dashboard straight away. If several do, show a short picker. If none do, show the activation screen with the detected companies listed.
4. Remember the last port per company, try it first next time, and fall back to the scan if it fails.
5. Show which port and company are linked in the header, and a Change company button.
Test with two Tally instances on 9000 and 9001, each with a different company and key.
```

## Prompt 14 - Stock and profit that match Tally

```text
The dashboard's net profit must equal Tally's Profit & Loss to the rupee. Fix stock and group classification:
1. Classify ledgers by reserved group case-insensitively, checking the parent group and every segment of the group path. A group named "Stock-in-hand" (any case) is stock even if its reserved group reads Current Assets.
2. Read stock from ledgers under Stock-in-Hand first: opening balance at the day before the period start, closing balance at each month end and at today. Save these in a Stock table (Company, Date, Value, Items).
3. If all those ledger values are zero, fall back to stock items' opening and closing values.
4. In the P&L use: Sales + other income + closing stock - opening stock - purchases - direct and indirect expenses. Show opening stock, closing stock and the source (ledgers or items).
5. Lay the P&L out like Tally (trading account, then P&L account) and add a check line that shows the difference from Tally's figure, which must be zero.
Test: pick a company, note Tally's net profit, refresh, and confirm the two match line by line.
```

## Prompt 15 - State-wise and party-wise analysis, cash flow, expense mode

```text
Add these analyses to the engine:
1. State of each P&L line, in this order: the ledger name, the cost centre (site) state, the site name, then the party's state (debtor for income, creditor for costs). Get the party's state from its State field or GSTIN code (first two digits). Map state names and common spellings to the GST state list.
2. State-wise sales, purchases, expenses and profit. A state with costs but no sales goes into the "state not known" pool. Share that pool (purchases, expenses, other income, stock change) across states in the ratio of their sales. The state profits must add up to the total net profit.
3. Client-wise sales with % of total sales, and supplier-wise purchases with % of total purchases, each with its state.
4. Cash flow for the period: opening, received, paid, closing, for the business as a whole, for each bank account and for each cash account, split into Operating, Investing and Financing.
5. Expense heads: amount, % of sales, and how they were paid (cash, bank or on credit).
6. Debtors and creditors ageing (0-30, 31-60, 61-90, 91-180, over 180 days, less advances) as on the period end, with average realisation days and average payment days.
Test that every total ties back to the P&L and to the trial balance.
```

## Prompt 16 - Two-part report: Management summary and Detailed report

```text
Management has no time for a 100-page report. Split the output into two reports and remove voucher-level detail.
Part 1 - Management summary (first screen and a short PDF), with charts and figures:
  - Key figures: sales, net profit, debtors, creditors, bank balance and cash in hand as on the report date.
  - A. Focus areas needing attention: up to 10 points, generated from the data (loss or low margin, loss-making states or sites, debtors and creditors over 180 days, overdrawn bank accounts, unusual cash payments, dependence on a few clients).
  - B. Profit and loss in Tally layout, monthly chart, top 8 expense heads with % of sales and payment mode.
  - C. State-wise contribution: sales donut, profit bar chart, compact table.
  - D. Party-wise contribution: top 10 clients and top 10 suppliers with an "Others" row.
  - E. Ageing: debtors and creditors period-wise donuts and tables, average days, top 10 parties by ageing.
  - F. Cash and bank: closing balance of each bank and cash account as on the date, totals, summary cash flow statement, monthly received and paid chart.
Part 2 - Detailed report: full state tables, all clients and suppliers, full cash and bank flow, all expense heads, party-wise ageing, with a contents list and numbered sections.
Remove: party transaction lists, pending-bill lists, per-account voucher flows. Keep party-wise ageing.
Download menu: Part 1 (PDF, Word, Print), Part 2 (PDF, Word, Excel), Both parts, This page only. Each summary section starts on a new page in PDF.
Also: if an older version of the program is already running, close it and start the new one.
```

## Prompt 17 - Open edition: no licence, with backup and restore

```text
Make the program free to use, with no licence key, and add backup.
1. Licence: remove every licence check. A company that is open in TallyPrime is listed with "Open dashboard"; no key, no Google Sheet, no internet needed. Hide the licence badge and the renew / verify buttons. Keep one switch (a constant) so the licence code can be turned back on later.
2. Backup: write a zip of the whole data folder (linked companies, saved Tally tables, settings; not the log) to a local folder (default Documents\TallyDashboard Backup) and, if set, to a Google Drive folder. Do not use Google sign-in inside the program: detect the folder of Google Drive for desktop (G:\My Drive and similar) and let the user choose a folder inside it; Drive uploads the files itself.
3. Buttons on a new "Backup and restore" screen: Save settings, Back up now, Download a backup file, Restore from a file or from a list of earlier backups. Settings: local folder, Drive folder, back up automatically once a day, keep the latest N backups in each folder (delete older ones).
4. Restore: check that the zip is a real backup, save the current data first, refuse paths that leave the data folder, do not overwrite the backup settings, then reload the dashboard. This is also how data moves to another computer.
5. Security: backup, restore and settings requests are accepted only from the program's own page (reject a foreign Origin header).
Test: link a company with no key, back up to two folders with keep=2 (older file deleted), delete the data, restore, and confirm the dashboard shows the same figures.
```

## Prompt 18: plain-language management report (version 5.5)

```text
The Part 1 report must be written for a manager, not an accountant: plain words, a chart and a few figures, one sheet per page, no technical working. Remove the "focus areas" block. Build a cover summary and nine sheets:
1. Sales: total, contract receipts and material sales; state-wise, site-wise and month-wise; ledger-wise with cost centres.
2. Purchases: state-wise, and material consumed (opening stock + purchases - closing stock) as % of sales.
3. Expenses: every head, site-wise, and as % of total sales (sub-contract, wages and so on); ledger-wise with cost centres.
4. Profit: state-wise and site-wise, with a simple "how profit is worked out" box.
5. Cash and bank: opening, received, paid and balance for cash and each bank separately; head-wise received and paid for each account; a cash flow statement in simple words with cash and banks in separate columns.
6. Bank interest and charges: interest paid per bank, average amount used, average rate of interest a year, and bank charges.
7. Debtors and 8. Creditors: opening, bills issued / purchases, amount received / paid, outstanding by FIFO; site-wise and by age; party-wise and site-wise.
9. GST: state-wise liability, input credit, paid by credit and paid in cash.
Fixes to make at the same time: (a) if sales are booked in a group that Tally does not treat as Sales Accounts (for example "Contract Receipts"), walk the group nature, then the ledger name, then how the ledger is used on customer bills, so that sales are not shown as zero; add a Settings box "Is any sales missing?" where the user marks ledgers as "Count as sales" or "Not sales". (b) measure the age of debtors and creditors up to the date the Tally data was taken, not the end of the financial year. Add a Part 2 tab "Ledger and cost-centre wise".
Test with a company whose sales ledger sits in a custom liability group: sales must still appear, with a note saying which ledgers were counted as sales.
```

## Prompt 19: Tally connection and period comparison (version 5.6)

```text
1. Tally connection: add a visible box on the link screen with Tally computer, Tally port and Tally folder (path). Save them in tally.json in the data folder (only accept requests from the program's own page). "Save and search" scans with the saved host and port. "Start TallyPrime" runs TallyPrime.exe / tally.exe from the folder and reports if it is not there.
2. Compare periods: new menu under Part 1. The user picks up to 6 periods (this month to date, last month, 2 months ago, same month last year, this and last quarter, this and last financial year, same period last year, or typed dates). Run the analysis once per period on the already loaded data and show side by side: key figures, percentages of sales, a chart, and tables by state, state profit, expense head, site sales and profit, bank interest, GST by state and ledger. Add the change between the last two periods, with %, and an optional Consolidated column for the whole span.
```

## Prompt 20: the MD report (version 5.7)

```text
Replace the first screen with a two-page report for the managing director, who has little time. Page 1: six scorecard figures with red / amber / green and change from the earlier period; five "is the business healthy" lines in plain words; "what needs your attention" with at most six items ranked by amount, each naming the party, bank, state or site and the action to ask for; a month-by-month chart. Page 2: state-wise and best / weakest site profit (maximum six rows each); money position (each bank, cash, customers owe, we owe suppliers, net position); the biggest costs as % of sales against the earlier period. No tables longer than eight rows. Keep the nine detailed sheets under a separate menu "Management schedules".
```

## Prompt 21: management report in the company's own format (version 5.8)

```text
Build a menu "Management report + annexures" that follows the company's MIS and requirement note. Part A turnover, material, contractor, labour, other expenses, net profit and % of sales. Parts B, C, D: debtors, suppliers and contractors party-wise (opening, bills, received or paid, outstanding, days outstanding, age buckets; bill-wise allocation first, then FIFO). A contractor is a creditor whose bills go to contract expenses. Part E: balances of cash and each bank, payments head-wise split into cash and bank with % in cash, receipts head-wise. Part F: interest by account with average rate, bank charges. Part G: state-wise profit and loss with each cost as % of the state's sales (costs without a state shared by sales ratio). Annexures: month-wise MIS with quarters, gross profit, EBITDA, net profit %; state by head in amount and %; bill-wise lists; cash and bank head-wise; ledger and cost-centre wise; GST by state. Include it in the Part 1 print.
```

## Prompt 22: dashboard and charts in the management report (version 5.9)

```text
At the top of the management report add a dashboard: a profit and loss summary (every head, % of sales, change against the previous period), a cash summary (opening, received, paid, closing; month-wise received and paid chart; balance of each account; % paid in cash) and growth charts (sales, expenses, profit by month; month-on-month sales growth; cumulative sales; expense heads as % of sales). Then add a chart beside the table in every part: cost structure and expense-head share, ageing and largest parties for debtors, suppliers and contractors, cash vs bank for the top payments, interest by account, state-wise sales, profit and a 100% stacked bar of where each state's sales go, and monthly profit-percentage charts in the month-wise MIS. SVG charts with hover tooltips, no libraries.
```

## Prompt 23: start without Tally, data from a folder (version 5.10)

```text
The dashboard must open and work with no Tally link. On the link screen add a box "Open data from a folder": the user types a folder holding the Tally CSV files (Company.csv, Groups.csv, Ledgers.csv, Vouchers.csv, LedgerEntries.csv and the optional others, also accepted inside a TallyData sub-folder). Check the files, copy them into the company's data folder, create the company from the name in Company.csv, remember the folder as its source, and let Refresh re-read that folder instead of calling Tally. Skip the automatic switch to a Tally company for such a company.
```

## Prompt 24: MSOD / drawing power (version 5.11)

```text
Add a menu "MSOD / Drawing power". Read item-wise stock from Tally (item, group, category, unit, closing quantity and value at every month end) and the item lines of sales and purchase vouchers (item, quantity, amount). Valuation: raw material at cost; finished goods at the average sales rate of the 30 days before the statement date; trading goods at cost (purchase), else the 30-day average sales rate. If item-wise stock is not kept, use the Stock-in-Hand ledger. Debtors: count only bills up to 90 days; show the rest separately. Margin 25% on stock and 40% on debtors; drawing power = stock x (1-25%) + debtors x (1-40%). Bank: auto-detect cash credit and overdraft accounts (editable), editable limits, used = overdrawn balance; show allowed = lower of drawing power and limit, and available or excess drawn. Every variable is editable: date, margins, days, stock source, quantity, rate, basis and type per item, adjustments. Save the entries on the computer; export to Excel and PDF.
```

# Building the source code yourself

The `Source` folder holds the code these prompts produced. To build it:

1. Install Go 1.24 or later from https://go.dev/dl/.
2. Open a command prompt in the `Source` folder.
3. Run:

```text
set GOOS=windows
set GOARCH=amd64
go build -trimpath -ldflags "-H windowsgui -s -w" -o TallyDashboard_Setup.exe .
```

4. Stamp your Google Sheet address with `Set_Licence_URL.bat` as in the User Guide, section 3.5.

In this open edition `openEdition = true` in `license.go` switches the licence off. Set it to `false` to bring the licence checks back (then the licence secret in `license.go` and `google/LicenceServer.gs` must be the same).
