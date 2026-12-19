# Tally Business Dashboard (offline, for TallyPrime), version 5.22.0

**Author:** CA Rasik Chauhan, Rasik Chauhan & Associates  |  **Programme:** AICA Level-2 Capstone Project

**Video demonstration:** https://drive.google.com/file/d/1kkliz0dl-XxRt3EdRbjtEYLUgTv_QLpb/view?usp=sharing

A Windows desktop application (one Go executable with an embedded web interface) that reads live from TallyPrime (port 9000), or from Tally CSV files when Tally is not running, and turns the books into reports a CA, CFO or bank manager can use. It works fully offline.

## Problem it solves
Tally gives vouchers and ledgers but not ready management reports, bank-ratio working, tax-audit data or reconciliations. Professionals rebuild these in Excel every month. This tool produces them in seconds.

## Tech stack
- Go 1.24 (single executable, no external runtime)
- Embedded HTML/JavaScript interface (`Source/web`)
- TallyPrime XML over ODBC / port 9000, or Tally CSV tables for offline use
- Platform: Windows (platform-specific code in `sys_windows.go`; other systems use the fallback in `sys_other.go`)

## Features
- MD report, CEO summary, MIS, Management report with annexures, period comparison, site-wise (cost-centre) and state-wise profit
- **Ratio sheet (business health check):** current, quick and cash ratio, GP / EBITDA / net margin, capital employed, ROCE, debt-equity, TOL/TNW, interest coverage, DSCR, debtor / creditor / stock days, turnover ratios, employee ratios, EPS, P/E, P/B, DuPont and a health score
- Bank reports: MSOD / drawing power, bank ratios, CMA data, monthly P&L
- Statutory: TDS check, **Form 3CD clause-wise report** (cash payments, TDS defaults, loans above limits, etc.), depreciation, **GSTR-2B reconciliation**
- Debtors, creditors, MSME payment due, cash control, receipts and payments
- Excel / CSV export of every table, print-ready PDF report

## Folder contents
| Folder | What it holds |
|---|---|
| `Setup/` | `TallyDashboard_Setup.exe`, the Windows installer (not digitally signed; if SmartScreen warns, click More info, then Run anyway) |
| `Source/` | Go source code and the embedded web interface |
| `Docs/` | User guide and build prompts (md, docx, pdf) |
| `Demo_Data/` | Demo steel company: Tally XML, CSV tables, sample GSTR-2B and a test guide |
| `Screenshots/` | Screens of the main reports |
| `RELEASE_NOTES.txt` | Version history up to 5.22.0 |

## Screenshots
| | |
|---|---|
| ![MD report](Screenshots/MD_report.png) **MD report** | ![CEO summary](Screenshots/CEO_summary.png) **CEO summary** |
| ![Ratio sheet](Screenshots/Ratio_sheet.png) **Ratio sheet** | ![Bank ratios](Screenshots/Bank_ratios.png) **Bank ratios** |
| ![MSOD](Screenshots/MSOD.png) **MSOD / drawing power** | ![Form 3CD](Screenshots/Form_3CD.png) **Form 3CD report** |
| ![GSTR-2B](Screenshots/GSTR-2B.png) **GSTR-2B reconciliation** | ![Depreciation](Screenshots/Depreciation.png) **Depreciation** |
| ![Site-wise](Screenshots/Site_wise.png) **Site-wise profit** | ![State-wise](Screenshots/State_wise.png) **State-wise profit** |

## How to run
1. Run `Setup/TallyDashboard_Setup.exe` (Windows), or build from `Source/` with Go 1.24: `go build -o TallyDashboard.exe .`
2. With TallyPrime: open the company, enable ODBC / port 9000, then pick the company in the dashboard.
3. Without Tally: choose **"Open data from a folder"** and select `Demo_Data/Demo_Steel_Data`.

## Demo data
`Demo_Data/` holds an invented steel-manufacturing company (Demo Steel & Alloys Pvt Ltd, 4 states, FY 2025-26 continuing to 2026-27) with:
- masters and vouchers XML that can be imported into a **new, empty** Tally company,
- CSV tables the dashboard reads directly (`Demo_Steel_Data/`),
- a sample GSTR-2B file,
- a test guide (`Demo_Steel_Test_Guide.xlsx`) listing planted exceptions such as cash violations and TDS defaults.

All names, PANs and GSTINs are invented.

## Licence note
This submission is the **Open edition**: no licence key is needed and every company opens directly. The code also contains an optional key-based licensing module (`Source/license.go`). The secret in that file is a placeholder; replace it with your own long random value before building a licensed edition.
