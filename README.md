# Month-End MIS & Audit Analytics Tool for a Textile Processing Unit

**AICA Level 2 Capstone Project** | CA Abhishek Jain | Batch [__], [City]

**Video walkthrough:** [ADD YOUTUBE UNLISTED / DRIVE LINK]

## In one line
A Windows desktop tool that turns a month's trial balance into a GST-inclusive and GST-exclusive P&L, process-wise profitability, receivable/payable exceptions, ageing with MSME s.43B(h) checks, TB ratio analysis and tax-audit ledger scrutiny, as Excel and PDF reports, in minutes.

## The problem
A dyeing & printing job-work unit with four process lines keeps its books in accounting software. Every month the CA team rebuilt the P&L in Excel by hand, prepared GST-inclusive and GST-exclusive views separately, allocated common costs to each process line manually, and found receivable/payable problems (credit balances in debtors, MSME dues past 45 days, round sums, duplicates) only at year-end. Ledger scrutiny for the tax audit was also manual.

## The solution
Attach the Excel exports, type the few figures that are not in the books (consumption of colour, coal, power, gas, diesel; labour and master salary; production metres) and press Run.

| Module | Output | Value for the CA |
| --- | --- | --- |
| Monthly P&L | Without / with GST, month-wise, YTD, per metre | Management MIS in minutes |
| Master-wise P&L | Profit per process line with the allocation driver of each line | Pricing and capacity decisions |
| Debtors & Creditors Exceptions | Severity-rated exceptions with suggested action | Clean-up before audit |
| Ageing | Buckets, provision matrix, MSME 45-day check, TB reconciliation | s.43B(h) and bad-debt review |
| TB Analysis | Integrity checks, abnormal balances, ratios, expense trend | Bank / credit review |
| Ledger Scrutiny | s.40A(3), 269ST, 269SS, TDS thresholds, round sums, holidays, duplicates | Tax audit (Form 3CD) support |
| Mapping Master | Ledger to P&L head, treatment, GST rate; new ledgers flagged | No code change when the chart of accounts changes |

Built-in controls: TB tie-out (TB profit to P&L profit, difference must be nil), unmapped / new ledger flags, purchase vs consumption test, colour / chemical swap test, totals check.

## How AI was used (AICA Level 2 learning applied)
- **AI agent as developer (Modules 1, 2, 10):** I wrote the requirements and accounting rules in plain language; Claude, an AI coding agent, generated, tested and revised the code over several iterations. Prompts are in `02_Prompts`.
- **Python for CAs (Module 6):** pandas, openpyxl, reportlab, Tkinter; packaged as one .exe with PyInstaller.
- **Data confidentiality (Module 2):** the tool runs offline on the office PC with no internet or API calls. Everything in this submission is synthetic; no client is identifiable.

My role: problem definition, accounting / GST rules, allocation bases, scrutiny limits, validation of outputs against the trial balance. AI's role: writing and debugging the code and drafting the user guide.

## Folder guide
| Folder | Contents |
| --- | --- |
| `01_Project_Summary` | Project summary document |
| `02_Prompts` | Prompts and requirements given to the AI |
| `03_Example_Files` | Synthetic input Excel files and the reports the tool produced from them |
| `04_Source_Code` | Python source, build files, configuration |
| `05_Executable` | How to get / build MISTool.exe |
| `06_Supporting_Docs` | User guide |
| `07_Video` | Script of the video walkthrough |

## Run it
```
cd 04_Source_Code
pip install -r requirements.txt
python mis_app.py
```
Or double-click `build.bat` on Windows to create `dist\MISTool.exe`. Command-line examples are in `04_Source_Code/README.md`.

## Future scope
- Pull the trial balance straight from Tally through an MCP connector (Modules 5 and 10).
- Email the monthly MIS to management automatically with n8n (Module 9).
- Owner's web dashboard on Lovable + Supabase (Module 7).
- The same approach for a saree manufacturer's production MIS: work-in-process by stage, yarn requirement vs stock, unsold stock and repeat demand.

## Declaration
This tool was designed, specified, tested and validated by me for use in my practice. The code was generated with Claude, an AI coding agent, from my requirements, as taught in AICA Level 2. All data in this submission is synthetic.
