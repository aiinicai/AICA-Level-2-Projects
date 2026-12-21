# Kuwait Solvency Margin Calculator - User manual

Dec 18, 2026 · @MATHEWS JACOB

## 1. Purpose and scope

The Kuwait Solvency Margin Calculator computes the minimum required solvency margin of a general insurer under the Executive Regulations (Articles 141 to 144) and compares it with the company’s net assets. It runs on one computer, works offline, and keeps every figure, saved period and coefficient change in a local database.

The workbook “Kuwait Solvency Temp” is the reference for input layout, formulas, signs and default coefficients. The app reproduces it line by line; the capital results match the workbook to the last decimal in parity tests.

| Item | How the app treats it |
| --- | --- |
| Premium method (S2) | Adjusted net premium = gross premium minus the smaller of reinsurance and 50% of gross premium, multiplied by the line coefficient |
| Claims method (S3) | The same logic on three-year average claims |
| Y | Higher of S2 and S3 |
| Z | Y + life requirement (S4) + investment risk (IR) |
| S | Higher of BCAR and Z, plus additional capital (default setting). S1 is not used, because it does not apply to a foreign branch |
| Surplus and ratio | Surplus = X - S. Ratio = X / S, where X = total assets - total liabilities |

Investment risk and BCAR are typed in by the user. The app does not supply any factor for them.

## 2. Installation and first start

Install Python 3.12 or 3.13 from python.org and tick “Add python.exe to PATH” during setup. The app was tested on Python 3.12; very new versions such as 3.15 may lack ready-made packages for some libraries.

1. Put `solvency_calculator.py` and `requirements.txt` in one folder.
2. Open Command Prompt in that folder and run `pip install -r requirements.txt` once. This needs internet.
3. Double-click `solvency_calculator.py`, or run `python solvency_calculator.py`. The main window opens.

The file `solvency_data.db` is created next to the script on first start. It holds all data. Back it up by copying it.

If a library is missing, a pop-up names it and gives the `pip install` command to run. Any other start-up error appears in a pop-up and is saved as `solvency_error.log` in the same folder. Send that log to the developer if the problem continues.

The automated tests are inside the same file: `pytest solvency_calculator.py`.

## 3. Screen layout and data entry

The left menu lists ten pages. The pages are Dashboard, Company Information, Premium Method, Claims Method, Net Assets and Liabilities, IFRS 17 Breakup, Investment Risk and Capital, Solvency Assessment, Reports and Exports, and Settings and Audit Trail. Results update instantly after every edit. The app opens blank every time: it does not reload the figures from the last session. Import the template, or use “Save period” to keep a quarter in the database.

Data entry rules for every table:

- Type a number and press Enter. Commas are accepted.
- Type a negative number as -1,000 or (1,000).
- Text in a number cell is rejected and a red message appears at the top.
- Copy a block of cells in Excel and paste it into the first target cell. The block fills the grid.
- Select cells and press Delete to clear them.
- Green, amber and red messages appear at the top right and fade after a few seconds.

All amounts are in KWD.

## 4. Step-by-step quarterly workflow

1. **Company Information.** Enter the company name, branch, reporting date and period type. Use “Save as default company profile” so the details load next time.
2. **Import the workbook.** Click “Import full template” (on any page) and select the filled Excel template (.xlsx or .xlsm). Read the confirmation box and click Yes. The box lists what will be replaced.
3. **Confirm the claims periods.** On Claims Method, check that the three historical periods are the right ones and tick the confirmation. Until then every result is marked DRAFT.
4. **Check the reconciliation.** On Net Assets and Liabilities or IFRS 17 Breakup, the difference must be nil. See section 5.
5. **Enter capital inputs.** On Investment Risk and Capital, enter investment risk, BCAR, additional capital and the life section if used.
6. **Read the result.** Solvency Assessment shows S, surplus, ratio and the Article 144 band.
7. **Export.** Reports and Exports creates the Excel, Word and PDF reports.
8. **Save the period.** Click “Save period”. Next quarter, click “Start next period”.

## 5. Page-by-page guide

| Page | What it does | Watch for |
| --- | --- | --- |
| Dashboard | Import full template, Save period, cards for assets, liabilities, net assets, S2, S3, higher of the two, investment risk, additional capital, total required capital, surplus and ratio, with charts | Cards are read-only |
| Company Information | Company details, reporting date, period type, default profile | A quarterly period needs a quarter-end date |
| Premium Method | Gross and reinsurance premium for nine lines plus one spare row; shows adjusted net premium and requirement per line | The 50% reinsurance cap is applied automatically |
| Claims Method | Three historical periods of gross and reinsurance claims per line; uses three-year averages | Never put current-year claims in a historical year. Confirm the periods |
| Net Assets and Liabilities | Assets A1 to A6, liabilities L1 to L3, optional list of non-real assets, X = A - L | Reconciliation panel sits at the bottom |
| IFRS 17 Breakup | Four blocks: gross LRC, reinsurance LRC, gross LIC, reinsurance LIC | Enter Discounting as a negative number. Reinsurance balances follow the template’s signs |
| Investment Risk and Capital | Investment risk, BCAR, additional capital, optional life section | These are user inputs only |
| Solvency Assessment | Required capital build-up, surplus, ratio, Article 144 band and required actions, comparison with the previous saved period | Shows which coefficient set was used |
| Reports and Exports | Full report and coefficient comparison report in Excel, Word and PDF | “Export everything” creates all six files |
| Settings and Audit Trail | Coefficients, general settings, audit log | Editing coefficients needs the PIN |

**Reconciliation.** The app checks that the IFRS 17 net insurance liability plus the net reinsurance balance equals L1 + L2 - A1 - A2 from the Equity sheet. A difference above zero turns the panel red and states the amount, split into gross and reinsurance parts. Fix the IFRS 17 breakup or the balance-sheet figures until the difference is nil.

**Import buttons.** Every page carries the same “Import full template” button. One click loads the premium, claims, equity, IFRS 17 and capital sheets together, so the pages always agree with each other.

**Non-real assets.** The template lists them but does not deduct them from net assets. The app follows the template by default. A tick box on the Net Assets page deducts them when your regulator requires it, and the change is written to the audit trail.

## 6. Coefficient sets and Article 141 comparison

The app holds three coefficient sets. The active set is chosen on Settings and Audit Trail, tab Coefficients. Every report and the Solvency Assessment page show which set was used.

| Set | Source | Editable |
| --- | --- | --- |
| Template (default) | The Excel template | No |
| Article 141 | Article 141 of the Executive Regulations | No |
| Custom | Starts as a copy of either set | Yes, with the administrator PIN |

The template coefficients are applied to every line and are the figures used in all results and reports. The Article 141 set is kept for reference, and the Custom set can be edited with the PIN.

**To change a coefficient:**

1. Open Settings and Audit Trail, tab Coefficients, and click “Unlock editing (PIN)”. The first time, create a PIN of at least four characters.
2. Optionally click “Copy Article 141 to Custom” to start from the regulation.
3. Edit the percentages in the Custom table. Each value must be between 0% and 100%.
4. Choose Custom as the active set.

Every change is recorded in the audit trail with old value, new value, user and time. “Reset Custom to template” restores the template values.

**Additional capital.** On Investment Risk and Capital, a dropdown sets how additional capital is treated: added to S (default), added to Z, or memo only. Keep the same choice from quarter to quarter.

## 7. Reports, saving, audit

**Reports.** Reports and Exports builds two reports, each as Excel, Word and PDF. “Export everything” creates all six files in a folder you choose.

- The full report holds company details, the premium and claims tables, net assets, the IFRS 17 breakup and reconciliation, the coefficients applied, the capital build-up, the Article 144 result and charts. The Excel version contains live formulas, so you can audit it cell by cell.
- The coefficient comparison report is a separate, optional export that lists the template, Article 141 and Custom sets side by side.

While the claims periods are unconfirmed, the report is marked DRAFT.

**Saving periods.** “Save period” stores the current figures under the reporting date. “Start next period” saves the current quarter, moves the date forward and clears the figures, keeping company details, coefficients and the audit trail. Saved periods feed the comparison with the previous quarter and the check for consecutive quarters under 100%.

**Audit trail.** Settings and Audit Trail, tab Audit trail, lists every import, coefficient change, setting change and export with date, time and user name. Set your name in tab General so entries carry it. “Export CSV” saves the log.

**Reset.** The reset button in tab General clears current figures only. Company details, saved periods, coefficients and the audit trail stay.

## 8. Troubleshooting and FAQ

| Problem | Cause | Fix |
| --- | --- | --- |
| Window flashes and closes | Missing library or start-up error | Read the pop-up. Run the `pip install` command it shows. Check `solvency_error.log` |
| Pop-up lists a missing library | Library not installed for the Python you use | The pop-up names that Python. Install the library for that same Python |
| Reconciliation difference shown | IFRS 17 sheet not loaded, or signs entered differently from the template | Import both sheets. Enter Discounting as a negative. Compare D26 + H26 with L1 + L2 - A1 - A2 |
| Results marked DRAFT | Claims periods not confirmed | Tick the confirmation on Claims Method after checking the three periods |
| Number rejected | Text or symbol in a number cell | Type digits only, with a minus sign or brackets for negatives |
| Coefficient cannot be edited | Custom set locked | Click “Unlock editing (PIN)”. Template and Article 141 sets are read-only |
| Forgotten PIN | PIN is stored as a hash and cannot be read back | Contact the developer. Do not delete the database, it holds saved periods |
| Arabic text missing in PDF | The PDF uses a standard font | Use Word or Excel output for Arabic names |
| Import says no expected sheets | Workbook lacks the five sheets | Use the template with sheets Premium Non-Life, Claims Non-Life, Equity and A&L, IFRS 17 Breakup and Solvency |

**Template points to be aware of.** The app reproduces the template, including these quirks:

- Rows 77 to 82 of the Solvency sheet carry labels shifted against the Equity sheet.
- Claims row 14 links to Premium B18.
- The life block header says min((3),(1)) while the formula uses min((3),(2)).
- Article 142(1) mentions no 50% reinsurance cap on life technical reserves, but the template applies one.

Review these with your regulator or actuary before relying on the figures in a filing.

*Sources: Kuwait Solvency Temp workbook; Executive Regulations, Articles 141 to 144 (scanned copy supplied by the company).*
