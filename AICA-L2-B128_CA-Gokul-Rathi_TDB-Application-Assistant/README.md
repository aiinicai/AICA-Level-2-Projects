# TDB Application Assistant

**AICA Level 2 – Individual Capstone Project**
CA Gokul Rathi, M. No. 035258 · Batch: _B128
Video: https://drive.google.com/file/d/1UYhhta2vfa95snZinXZemGR6nYmV5F0s/view?usp=drive_link (Google Drive)
Windows program (.exe): https://drive.google.com/file/d/1P8L6zDly7uDrFcPn9QoY-reXMJww-URn/view?usp=drive_link (Google Drive link)

---

## 1. The problem

The Technology Development Board (TDB), Department of Science & Technology, gives soft loans, equity and occasionally grants to Indian companies commercialising indigenous technology. Preparing an application is slow and error-prone:

- eligibility conditions, funding caps (loan up to 50% of project cost, 70% in special cases), the repayment pattern (moratorium, then half-yearly instalments) and the document list are spread across TDB's guidelines;
- applicants and consultants build their projections in Excel by hand, where a typed-over formula or a missing line goes unnoticed;
- the Chartered Accountant who reviews the application has no structured record of what was checked, what was queried and who approved it.

## 2. The solution

A Windows desktop application, used by a CA firm and later by its clients, that takes an application from first data entry to a CA-approved review report:

| Screen | What it does |
|---|---|
| Client | Applicant and project details |
| Eligibility | TDB eligibility questions with automatic result |
| Funding | Assistance as % of project cost with TDB caps; the full TDB repayment schedule (moratorium, 9 half-yearly instalments, simple interest) and earnest fee |
| Financials | Three audited years of balance sheet and P&L, typed, pasted or imported from an Excel template; ratio analysis with flags for the CA; driver-based projections (P&L, balance sheet, cash flow) for the full loan period, with a balance check every year |
| Projections | DSCR, IRR, payback, debt-equity, break-even and cash break-even |
| Sensitivity | 12 standard stress scenarios (price, volume, costs, interest, cost overrun, delay, combined) plus the user's own scenario, judged against the firm's DSCR limits |
| Documents | TDB document checklist with status and remarks |
| CA review | Ten review checks, reviewer's comments, query to client |
| Report | Review report as PDF, with review history |

Around these screens: user sign-in with roles (Administrator, Reviewer, Client), a workflow (Draft → Submitted → Returned with queries → Approved), a tamper-evident audit trail, encrypted storage, encrypted case packages for exchange between client and CA, and DPDP Act features (privacy notice, consent, data export, erasure).

**The application runs fully offline and uses no AI at run time.** No client data leaves the computer.

## 3. How AI was used to build it (course learning applied)

The whole application was designed, coded, tested and documented by working with **Claude** (Anthropic), applying the AICA Level 2 learning on AI agents, skills, MCP, Python and agentic workflows:

| Course topic | How it was applied |
|---|---|
| AI agents and Claude tools | Requirements given in plain English; Claude wrote the Python/PyQt6 code, tests and user guide, and revised them through several versions (v1 → v2.4) after my review |
| Skills | Claude's spreadsheet skill built the formula-driven test workbook (with built-in integrity checks) used to verify the commercial edition |
| MCP / computer use | Claude, connected to my laptop through the desktop app, checked and installed the Python libraries and ran the Windows build |
| Python | Python 3, PyQt6 (screens), SQLite (storage), `cryptography` (encryption), `openpyxl` (Excel), PyInstaller (Windows .exe) |
| Agentic AI | For the commercial edition, **Claude Code** works as a coding agent on a private GitHub repository, phase by phase, with pull requests that I review and approve |
| Responsible AI | AI is used to build the tool, not inside it; every rule is traceable to a source; the CA reviews and approves every output |

The key prompts are in [PROMPTS.md](PROMPTS.md).

## 4. Verification – how I made sure the figures are right

AI-written code was not accepted on trust:

- **Automated tests**: 4 test files (core rules, storage and security, financial model, full screen-by-screen workflow) run before every build; the build stops if any test fails.
- **Hand-checked figures**: e.g. Rs 1,000 lakh project at 50% for 2 years → loan Rs 500 lakh, earnest fee Rs 5 lakh, total interest Rs 100 lakh; IRR checked against a known case.
- **Projected balance sheet must balance** in every year, or the screen shows an error.
- **Independent review**: a second AI model reviewed the code written by the first and listed its gaps; these became the roadmap below.
- **Golden-case testing (commercial edition)**: a real CMA prepared by my firm (anonymised) was re-created by the new engine in all 1,096 cells before any correction. The exercise also exposed weaknesses that a manual review had missed – for example interest during construction that appeared nowhere in the statements, and a working-capital loan larger than the current assets financing it. Each became an automatic red flag.

## 5. Data protection (DPDP Act 2023)

- Data stored encrypted on the user's own computer; key protected by Windows DPAPI.
- Passwords hashed (PBKDF2, 240,000 iterations); lock-out after 5 wrong attempts; idle lock.
- Privacy notice with recorded consent; export of own data; consent withdrawal and erasure.
- Every change logged in a hash-chained audit trail that shows any tampering.
- **This submission contains only synthetic data.** The demo company and all figures are fictional.

## 6. Contents of this folder

| Path | Contents |
|---|---|
| `README.md` | This summary |
| `PROMPTS.md` | Key prompts used to build the application |
| `source/` | Python source code (v2.4), tests and build script |
| `screenshots/` | Every screen, with the synthetic demo case |
| `examples/Demo_case_package.tdbcase` | Encrypted demo case – import from File → Import case package; password `DemoCase2026` |
| `examples/Demo_past_financials_filled_template.xlsx` | Filled Excel template showing the financials import |
| `examples/Demo_TDB_review_report.pdf` | The review report produced for the demo case |

## 7. How to run

**Ready-made program**: download `TDB_Application_Assistant.exe` from the Drive link above and double-click it. Windows SmartScreen may warn about an unsigned program; choose *More info → Run anyway*. On first start, create the Administrator account.

**From source** (Windows, Python 3.10+): open the `source` folder and double-click `build_exe.bat`. It creates a private Python environment, installs the libraries, runs all tests and builds `dist\TDB_Application_Assistant.exe`.

## 8. Limitations and roadmap

This is a working prototype for use inside the firm. Known limits: TDB royalty is not yet in the projections; interest during construction is not capitalised; tax is a flat rate; the IRR covers the whole business, not only the project; the repayment pattern is my reading of TDB's guidelines and must be confirmed against a TDB loan agreement.

A commercial edition is being built with Claude Code to remove these limits: full tax computation under the Income-tax Act, 2025, TDB royalty and IDC in the projections, Tandon working-capital methods, RBI stress tests and Altman Z-score with sourced thresholds, a "CMA checker" that audits an outside CMA, Form-A and CMA-form outputs, and a Windows installer.

*Rules are summarised from TDB's published guidelines and FAQ. This is not an official TDB tool.*
