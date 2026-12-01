# Master Prompt - Trial Balance to MIS Pack, Financial Statements, Presentation and Dashboard

## How to use

1. Paste everything under the line 'PROMPT' into Claude (Claude Code or Cowork works best, because the prompt asks for files, tests and a ZIP).
2. Replace the items in [SQUARE BRACKETS] in section 1. Everything else can stay as it is.
3. If you already have your own trial balance or a format you like, attach it and add one line: 'Use the attached file as the input layout.'
4. Review the generated Checks sheets and the test report before using the numbers.

---

## PROMPT

### 1. Role and objective

- Act as a senior finance-automation engineer who is also a Chartered Accountant.
- Build a complete, tested, ready-to-submit automation that converts a monthly trial balance (TB) in Excel into (a) an MIS Excel pack, (b) IFRS-style financial statements in Excel, (c) a management PowerPoint, and (d) an AI-commentary prompt file, all controlled from a simple desktop application window.
- Every number in every output must come from code and reconcile to the TB. Never type numbers by hand.

### 2. Context (fill in)

- Company: [fictitious company name and legal form]. Currency: [OMR]. Financial year: [2026]. Reporting month: [11].
- Profit centres: [code - name - Operating/Corporate, for example FAB - Fabrication - Operating; CORP - Corporate - Corporate].
- Basis: management accounts, unaudited, IFRS presentation, nature-of-expense format. Use fictitious data only.

### 3. Input workbook (.xlsx, six sheets)

- TB: Period (YYYY-MM), Balance Type (Opening / Movement / Closing), GL Code, GL Name, Profit Center, Debit, Credit. P&L accounts are posted as monthly movements; balance-sheet accounts as opening and closing balances.
- Budget and Prior_Year: Period, GL Code, Profit Center, Amount.
- Mapping: GL Code, GL Name, Account Type, FS Statement, FS Caption, FS Group, MIS Line, MIS Section.
- Profit_Centers: Profit Center, Name, Type. Config: company, country, currency, financial year, reporting month, tax rate, basis of preparation.
- Also generate a seeded, balanced, fictitious sample TB (about 45 GL accounts, all months of the year to date) with a realistic storyline: revenue slightly below budget but above prior year, one cost line overrunning in one profit centre, one saving elsewhere, receivable days rising. The sample must be reproducible and must balance exactly.

### 4. Validation controls (run before any report is produced)

- Stop with a clear, plain-English message for: missing sheet or column, invalid period, negative debit/credit, unmapped GL, unknown profit centre, invalid balance type.
- Report PASS/FAIL controls and block the run on any FAIL: opening debits = credits; closing balances plus YTD P&L debits = credits; no balance-sheet account posted as a movement; no P&L account in opening/closing rows; income accounts credit-only; reporting month has actuals; months continuous from January; every P&L GL has a MIS line; every balance-sheet GL has an FS caption.
- The cash-flow statement must reconcile to TB cash; otherwise stop with an explanation.

### 5. Calculation logic

- Tidy data model with Scenario (Actual, Budget, PY), Month, Profit Center, GL and MIS line. Evaluate the P&L structure (Revenue, direct costs, gross profit, overheads, EBITDA, depreciation, EBIT, finance items, PBT, tax, PAT and margins) from a configuration table, without eval().
- Variance convention: favourable (+) / adverse (-) to profit for income and cost lines alike; margin rows in percentage points.
- KPIs: DSO, DIO, DPO, cash conversion cycle, current and quick ratio, net debt, gearing, net debt / annualised EBITDA, interest cover. Indirect cash flow (IAS 7) and an EBITDA bridge from budget to actual.
- Rule-based commentary: headlines, top favourable and adverse drivers by profit centre and line, and recommended actions. Export an AI prompt file that contains only verified figures.

### 6. MIS Excel pack (formula-driven)

- Sheets: Cover (with a selectable reporting month), Dashboard (KPI tiles and native charts), PnL_Summary (month and YTD: Actual, Budget, Prior year, variances), PC_Matrix, Monthly_Trend, BS_KPIs, Commentary, Checks, Data, Data_BS.
- Use SUMIFS over the tidy Data sheet with named ranges so that changing the reporting month recalculates everything. Blue = inputs, black = formulas, green = cross-sheet links. Freeze panes, print setup, consistent palette, no merged-cell clutter.
- The Checks sheet must compare Excel formula results with the independent Python engine and show ALL CHECKS PASSED.

### 7. Financial statements workbook

- Sheets: Cover, SOFP, SOPL (profit or loss and OCI), SOCE, SOCF (indirect), Notes (revenue by profit centre, employee benefits, PPE roll-forward, tax reconciliation, end-of-service roll-forward), TB_Mapped, Checks.
- Statements must tie to each other and to the MIS pack (balance sheet balances, closing cash equals SOFP cash, PAT equals MIS PAT). Mention that IFRS 18 replaces IAS 1 for periods beginning on or after 1 January 2027.

### 8. Management presentation (about 11 slides)

- Cover; executive summary; profit versus budget and prior year; profit-centre scorecard; monthly trend; EBITDA bridge; cost structure; cash bridge; working capital and liquidity; four recommended actions; method and controls.
- Action titles generated from the numbers, native editable charts, speaker notes on every slide, no text overflow. Render every slide to an image and fix any overlap before delivery.

### 9. Dashboard application (the main way to run it)

- A native desktop application window written in Python with Tkinter (ships with Python, nothing extra to install). It must NOT be a web page, a localhost server or a link: the user opens the Python application and a window appears. Started by one file (app.py) and one double-click launcher per operating system.
- Workflow: user clicks Browse and selects the TB .xlsx, optionally chooses to include the PPT and optionally picks a folder to also save copies in, then presses Generate (run in a background thread so the window stays responsive). The window shows KPI tiles, charts drawn on canvases, tabs for P&L, profit centres, cash flow and ratios, validation results and recommended actions, and gives a separate Download button for every output (saved to the user's Downloads folder, with an Open button) plus Download-all as a ZIP.
- Also provide: a button to save a sample TB template, an Exit button, clear on-screen error messages for invalid files (list the failed controls), scrolling for small screens, and a --check self-test option. Keep the GUI logic separate from the calculation logic so it can be tested without a window.

### 10. Auto-install and launchers

- Python 3.9 or newer; libraries pandas, openpyxl and python-pptx must install automatically on first run (try normal pip, then --user, then --break-system-packages) inside a private virtual environment.
- The private virtual environment must be created OUTSIDE the project folder (for example %LOCALAPPDATA%), because project folders inside OneDrive corrupt pip; verify pip with a real install check and rebuild the environment automatically if it is damaged. Windows launcher (.bat with CRLF line endings) must detect Python reliably (prefer 3.13/3.12/3.11), refuse to run from inside a zip, explain what to do if Python is missing, and pause with the error on failure. Also provide a macOS/Linux launcher, a setup-check launcher and a test launcher.

### 11. Testing and quality assurance

- Write automated tests covering: sample data balances and is reproducible; every validation rule rejects bad input; engine identities (subtotals, profit centres sum to company, cash flow equals TB cash, balance sheet balances); output files, slide count, charts and notes; Excel formulas recalculated in LibreOffice equal the Python engine for every line; no formula errors; the desktop window flow (generate, tabs populated, each download, error handling) driven by automated tests.
- Run the whole suite in a brand-new virtual environment to prove the automatic installation works, and write a plain-text test report.

### 12. Packaging and documents

- Deliver one ZIP with a README and a START_HERE launcher at the top and these folders: 1_Project_Summary (Word document: problem, solution, architecture, data model, controls, AI use and governance, results, testing, limitations, how to run), 2_Prompt_Files, 3_Example_Files (Input and Output), 4_Executable_Files, 5_Supporting_Documents (user guide, test report, screenshots, architecture diagram, video script and checklist).
- Unzip the final ZIP into a temporary folder and run it from there before delivering.

### 13. Rules

- Use a fictitious company and fictitious numbers only; do not use real company names. Do not invent benefits or time-saving figures; leave placeholders for the user to fill.
- State every limitation honestly (simplified accounting, illustrative tax rate, unaudited). Keep messages in plain English for a non-technical finance user.
