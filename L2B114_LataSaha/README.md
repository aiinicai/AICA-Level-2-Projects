# GSTR 9 and 9C Preparation (v1.2)

Run from source:   install_and_run.bat   (or: pip install -r requirements.txt && python GSTR_9_9C.py)
Install as a tool: pip install .         (then run: gstr9)
Build a .exe:      build_exe.bat         (output: dist\GSTR_9_9C.exe, build on Windows)

Needs Python 3.8+ with tkinter (included in the python.org Windows installer).
Optional libraries (pdfplumber/pypdf for PDF import, openpyxl/xlrd for Excel) are listed in requirements.txt.

## Look and feel (desktop application)
- **Vibrant side panel** (saffron-to-deep-orange gradient): brand, taxpayer card (name, GSTIN, FY), numbered navigation to the 9 workspaces,
  green / amber progress dots for Profile, Invoice Data, GSTR-9, GSTR-9C and Checks, and a footer.
- **Page header** that follows the selected workspace, tricolour strip, saffron toolbar, themed tables, navy status bar.
- **Shortcuts:** Alt+1..9 switch workspace, Ctrl+B shows / hides the side panel, plus a View menu. App icon and taskbar identity on Windows.
- Colours and fonts are constants at the top of `GSTR_9_9C.py` (SAFFRON, NAVY, GREEN, FONT); the side panel is the `Sidebar` class.
- Previews are in `docs/` (rendered on Linux, so the font differs from Segoe UI on Windows).

## Audited Accounts tab (validate GSTR-9C)
Upload the audited financial statements (Excel, CSV or PDF: balance sheet, profit and loss, notes, trial balance). The tool reads them automatically:
- **Table 5:** revenue from operations, unbilled revenue and customer advances (opening / closing), foreign-exchange adjustment.
- **Table 12:** ITC per books, earlier-year ITC claimed now, ITC to be claimed next year.
- **Table 14:** expense heads with value, ITC availed, eligible and ineligible ITC.
- **Table 9:** tax by rate (5%, 12%, 18%, 28% and RCM rows) when the notes give it.
- **Accounts integrity:** balance sheet balances, trial balance balances.

The **Validation against GSTR-9** table compares each figure with GSTR-9 and shows OK / DIFFERENCE / NOT FOUND with what to do. **Figures read from the accounts** lists every line found
(double-click to include or exclude). **Apply to GSTR-9C** writes the chosen figures into the GSTR-9C tabs, **Fill 7B-7D from GSTR-9** completes Table 7, and **Export validation** saves the result.
Differences also show on the Checks tab. Try it with `sample_data/Sample_Audited_Accounts_FY2025-26.xlsx` after loading the sample GSTR-9 figures:
expect 8 OK and differences of Rs 12,500 (turnover, Tables 5 and 7) and Rs 1,850 (ITC, Tables 12 and 14).

## Make it a desktop app (Windows)
1. `build_exe.bat` - builds `dist\GSTR_9_9C.exe` (single file, no console window, with icon).
2. `create_desktop_shortcut.bat` - puts a "GSTR 9 and 9C" shortcut with the icon on your Desktop
   (points to the exe if built, otherwise to `GSTR_9_9C.py` via pythonw).
3. `run.bat` starts it from source without a console window.

## Extra folders
- `sample_data/` - fictional FY 2025-26 data to try the tool: sales and purchase registers, Table 8A, monthly and HSN CSVs,
  `GSTR9_9C_Sample_Table_Values.xlsx` (every GSTR-9 table and the GSTR-9C tables) and `Sample_Audited_Accounts_FY2025-26.xlsx` (P&L, balance sheet, notes, trial balance and a line-by-line GSTR-9C validation sheet). Profile GSTIN: 27AABCS4821K1Z9.
- `docs/WRITEUP.md` - issues, tools, process and outcome.

## Books vs Table 8A (GSTR-2B) - what to expect
Of 56 registered-supplier purchase invoices, 54 tally exactly and there are exactly 3 differences:
1. In books only: KAR/0002 (Karnataka Castings, IGST 58,284.00) - supplier has not filed.
2. Matched, amount differs: SAI/0006 (Sai Steel) - books tax 48,006.00 vs 2B 43,205.40.
3. In 2B only: DEL/EXTRA/0114 (Delhi Tools Co, IGST 13,500.00) - invoice not booked by us.
Reverse-charge and import rows are not in 2B by nature, and the blocked-credit caterer invoice is reported in Table 8F, so none of them appear as differences.

## Trying the sample data

Everything in `sample_data/` belongs to one fictional company (Sample Auto Components Pvt Ltd, FY 2025-26) and ties together. Load in this order (all under the **Import** menu unless noted):

| Step | File | Where | What the tool takes from it |
|---|---|---|---|
| 1 | `00_Profile.xlsx` | Import > Profile from Excel / CSV (or the button on the Profile tab) | GSTIN, names, year, certifier, due and filing dates. Applied instantly: state and PAN are derived, the side-panel card and late-fee calculator update at once. |
| 2 | `01_Sales_Register.csv`, `02_Purchase_Register.csv`, `03_Table_8A_GSTR2B.csv` | Invoice Data & 8A tab | Tables 4, 5, 6, 8A; books-vs-2B reconciliation (54 matched, 3 differences). Then Analyse & reconcile > Apply to GSTR-9. |
| 3 | `05_HSN_Outward_Table17.csv`, `06_HSN_Inward_Table18.csv` | GSTR-9 > HSN tab > Import CSV | Tables 17 and 18 (columns are read by header name). |
| 4 | `04_Monthly_Data.csv` | Import > Import monthly data from CSV | Monthly working (12 months). |
| 5 | `07_GST_Paid_Monthly.csv` | Import > GST paid - cash / ITC by tax head | **Table 9** (payable, cash, ITC by head, interest, late fee) and Table 19. 9C Table 9 then reconciles to it automatically. |
| 6 | `GSTR9_9C_Sample_Table_Values.xlsx` | Import > Table values / manual entries (Excel) | The rows a register cannot give: 4F advances, 6H, 7A/7C, 8C/8E, Tables 10-16 and 19, plus 9C Tables 11 and 12. Rows already filled are kept unless you choose to replace them. |
| 7 | `Sample_Audited_Accounts_FY2025-26.xlsx` | Audited Accounts tab | GSTR-9C validation (see above). |

Expected result after all seven steps: no ERROR on the Checks tab; Table 9 checks all OK (tax payable Rs 25,75,803 = Table 4N tax); the only 9C differences are the two built in on purpose, Rs 12,500 of turnover and Rs 1,850 of ITC.

### GST paid file format (`07_GST_Paid_Monthly.csv`)
One row per month and tax head: `Month, Challan / ARN ref, Date of payment, Tax Head, Tax Payable, Paid through Cash, ITC - Integrated, ITC - Central, ITC - State/UT, ITC - Cess`. Tax heads: Integrated, Central, State/UT, Cess, Interest, Late fee, Penalty, Other. The tool adds up the months into Table 9 rows 9A-9H and warns for any row where payable is not equal to cash plus ITC. Import > Save GST paid template gives a blank file. In the sample, monthly ITC used never exceeds the ITC credited to the ledger up to that month.

### Profile file format (`00_Profile.xlsx`)
Two columns, Field and Value. Labels are matched by wording (GSTIN, Legal name, Trade name, Financial year, Certifier / auditor name, Designation, Membership no., Firm name, Place, Date of certification, Due date, Filing date). Dates may be real Excel dates or text; other rows are ignored.

## Build note
The earlier exe (GSTR_9_9C_LS2.exe) shipped without openpyxl, so Excel import/export fell back to HTML.
`build_exe.bat` and the .spec now also include openpyxl and pypdf; make sure `pip install -r requirements.txt` succeeds before building.
