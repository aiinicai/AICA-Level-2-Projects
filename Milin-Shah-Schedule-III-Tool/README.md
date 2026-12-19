# Schedule III Tool: Tally to audit-ready financial statements

**AICA Level II capstone project** · CA Milin Shah, RDA & Associates · ICAI membership no. 175331 · Batch b128_Pune

**Demo video (16 min, Google Drive):** https://drive.google.com/file/d/1b2zd0qVqVyiEm5IapmP42UZlaBjM78ET/view?usp=sharing

A Windows application and an Excel engine that turn a Tally trial balance into a complete, formula-driven set of financial statements in about a minute: Schedule III (Division I) for companies and the ICAI Guidance Note formats for LLPs, partnership firms and proprietorships, with notes, ageing, audit report, CARO, working papers, a client summary and tax and filing data.

## The problem

Every year a CA firm re-builds each client's statements by hand: export the trial balance, group hundreds of ledgers into Schedule III lines, type the notes and schedules, draft the reports and re-key figures into AOC-4, MGT-7 and Form 3CD. It takes days, and every hand-off is a chance for error.

## What the tool does

| Area | What it does |
| --- | --- |
| Tally connection | Reads groups, ledgers, four years of balances, period turnover, bill-wise details and MSME status through Tally's XML server, read-only, one request at a time |
| Mapping | 1,068 rules on ledger name and group path; a manual override column and a firm-wide memory of overrides |
| Statements | Balance Sheet, P&L, Cash Flow, auto-numbered notes, previous-year figures, Schedule III ratios |
| Ageing and MSME | Receivables and payables by bill (where Tally has bills) or by FIFO; MSME split; Sec 43B(h) |
| Audit | Auditor's report (four opinion types), CARO 2020, IFC, management representation letter, statutory dues ageing |
| Working papers | Client query list, analytical review (SA 520), one-page client summary |
| Company law and tax | Board's report, AGM notice, AOC-4 / MGT-7 data, LLP Forms 8 and 11, tax computation, Form 3CD and ITR data |
| Ease of use | One installer, a demo company, batch mode, a setup check, logs, locked formula cells, PDF and Word export |

## How to run it

Windows 10 or 11 and Excel 2016 or later. Tally is optional. Nothing to install.

1. Download this folder (on GitHub: **Code > Download ZIP**, then extract it).
2. Open the `app` folder and double-click **Start Schedule III Tool.bat**. If Windows SmartScreen appears, click **More info**, then **Run anyway**.
3. Without Tally: **Help > Try the demo company** creates a full workbook for a made-up trading company.
4. With Tally: open the company in TallyPrime (F1 > Settings > Connectivity: TallyPrime acts as Both, port 9000), choose it and click **Create workbook**.
5. Work through the workbook's **Home** sheet, then **Export PDF / Word**.

The Excel templates in `app/` also work on their own: paste a trial balance into the TB Mapping sheet.

A one-click Windows installer (`Schedule III Tool Setup.exe`, built from `app/Setup.cs` and `app/Launcher.cs`) is used in practice; it is not committed here because this repository excludes `.exe` files.

## How AI was used

The tool was built with an AI assistant, **Claude (Anthropic)**, working as the developer under the author's direction. The author set the scope and formats, decided the accounting and audit treatment, reviewed every phase and ran the live Tally tests. The AI designed and wrote the code, formulas and tests and fixed the bugs found (38 found, 37 fixed, 1 avoided by design). **The finished tool contains no AI**: it runs offline and gives the same result every time.

## Testing

- 16 test trial balances (13 companies, a partnership firm, an LLP and a proprietorship): 0 formula errors in about 119,000 formulas each; Balance Sheet agrees; every ledger mapped.
- A listed manufacturer's published FY 2024-25 statements reproduced exactly.
- Live Tally, read-only: a 1,080-ledger company read in 22 seconds, Balance Sheet agreed to the rupee.
- Real Excel 2016: the demo workbook opens without repair and Excel's results match the test engine on all 114,786 formulas; every build passes an automatic check against Excel's limits (`excel_lint` rules: dropdown length, names, formula length, nesting, Excel 2016 functions).

## Data privacy

All data stays on the user's PC: no internet, no cloud, no AI service. The app only sends export requests to Tally and never changes the books. Every trial balance in this folder is either made up for testing or taken from published textbook and exam examples; no client data is included.

## Folder contents

| Folder | Contents |
| --- | --- |
| `app/` | The Windows app, ready to run: PowerShell program and start file, the three Excel templates (standard 1,500 ledgers, large 4,000, small entity 500), demo company CSV, and the C# source of the launcher and installer |
| `samples/` | 14 test trial balances (CSV); output workbooks and PDFs for a company (demo), a partnership firm, an LLP and a proprietorship |
| `docs/` | Project report, START HERE guide, test-run video and screenshots |

## Limitations

Indian GAAP only (no Ind AS); Tally or a CSV trial balance only; FIFO ageing is an estimate where bills are not kept; Tally's Edit Log cannot be read through XML; the tax computation is an estimate for the provision.

## Declaration

I declare that this project is my original work, developed with the help of the AI assistant described above. I acknowledge that on submission it becomes the property of the Institute of Chartered Accountants of India, and I consent to ICAI and AI in ICAI publishing it, in whole or in part, for knowledge sharing.

CA Milin Shah, M. No. 175331, RDA & Associates · Submitted 19 December 2026
