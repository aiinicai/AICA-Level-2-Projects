# CA Payroll Suite

AICA Level 2 Capstone Project | CA Prajit Mehta | Membership No. 144889 | Batch 125

- **Video walkthrough:** [Watch on Google Drive](https://drive.google.com/file/d/1g-ZQ6c__CVhWhgEr2iE4utrYWntmZw92/view?usp=sharing)
- **Ready-to-run trial program (Windows, 115 MB):** [Download from Google Drive](https://drive.google.com/file/d/1z7l_b7juLKLoNtWd5o0CI7YIRLKjYUm4/view?usp=sharing)

> **Status: demonstration project.** The statutory rates have not yet been verified and no file has been tried on the PF, ESI or income tax portal. Do not use it for real payroll. All names and numbers in this folder are made up.

## The problem
A CA firm that runs payroll for several clients works across many Excel sheets. Attendance, overtime, PF, ESI, TDS, bonus and gratuity are worked out separately, rates change during the year, and PAN, Aadhaar and bank numbers are copied from file to file. Mistakes are found late and it is hard to show who approved what.

## What the project does
| Area | What it covers |
|---|---|
| Masters | Clients, locations, employees, salary and shifts, entered on screen or loaded from Excel |
| Time | Attendance, overtime, leave, month sheet |
| Payroll | Monthly payroll, payslips, arrears, loans, bonus, gratuity, full and final settlement |
| Statutory | PF and ESI challan working, ECR and ESI files, TDS, due dates |
| Accounts and payment | Bank payment file, Tally journal as XML |
| Audit and privacy | Reports in Excel and PDF, masked ID numbers, access log, data requests, breach register, encrypted backup |

Statutory rates are kept in dated rule files, not in the program code, so a new rate does not need a program change.

## Screenshots
Taken from the program with the sample data in this folder.

| | |
|---|---|
| Monthly payroll ![Monthly payroll](screenshots/03_monthly_payroll.png) | Final settlement ![Final settlement](screenshots/04_payroll_result.png) |
| Payslip ![Payslip](screenshots/05_payslip.png) | PF and ESI challan ![PF and ESI challan](screenshots/06_pf_esi_challan.png) |

More pictures are in the `screenshots` folder.

## What is in this folder
| Item | Contents |
|---|---|
| `source_code.zip` | The source code, database scripts, rule files and tests |
| `docs` | User manual, design, legal questions, test plan, security review |
| `sample_data` | Made-up data for 55 employees, a testing guide and the expected results |
| `screenshots` | The program in use |

The tool that issues licence keys is not included, and the few tests that depend on it will not run.

## How to try it
1. Download the trial program from the link above and double-click `CA Payroll Suite.exe`. It works for 90 days without a licence key. Windows may say that the publisher is unknown, because the program is not code-signed.
2. Create your account on the page that opens in the browser.
3. Open `sample_data/00 READ FIRST - how to test.pdf` and load the sample files in the order shown.
4. Compare the figures with `sample_data/Expected results.xlsx`.

## How AI was used
The requirements and accounting rules were written in plain language. Claude, an AI coding agent, was used to write, test and revise the code in phases. The working rules given to it are in `CLAUDE.md` inside `source_code.zip`.

## Technology
Python, FastAPI, SQLAlchemy, PostgreSQL, Jinja2, openpyxl, ReportLab, Tesseract OCR, pytest and Playwright.
