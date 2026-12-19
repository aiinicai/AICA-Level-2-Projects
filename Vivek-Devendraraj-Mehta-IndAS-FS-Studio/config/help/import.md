## What this screen is for

![import](/help-media/import.jpg)

Bring data in - either **everything in one Excel workbook**, or **the trial balance straight from your ERP**.

### Option 1 - Master import template (one workbook)
1. Choose **Blank** (structure only) or **Pre-filled** (this year's data) and the sheets you need, then **Download template**.
2. Fill the **yellow** cells. Grey cells are formulas and are locked.
3. Check the **Validation** sheet: every line must show ✔ OK (⚠ means review, it does not block). *Go to* jumps to the first problem row.
4. Upload it here. Each section shows ✔ ready, ⚠ review or ✖ fix in Excel, with the rows concerned and what will change (new / changed / removed).
5. Every value that will change is listed **before → after** (old value struck through in red, new value in green), with rows added and removed. Tick the sections to accept and click **Accept**. A backup version is saved first. Sections with errors cannot be accepted. **A blank template changes nothing.**

### Updating figures with the template
Choose **Pre-filled**, change only the yellow cells, upload it again. Each sheet has a **How to update this sheet** box on its right; **Start here** lists the steps and links to every sheet; the **Fields** sheet lists the {codes} you can type in texts, in plain words, with today's value. Sheets you leave untouched change nothing.

### The TB sheet of the template
- **Row 4 is the column identifier** (dropdown): it says what each column is. Paste any ERP layout and set row 4.
- Identifiers exist for both years: Opening Balance / Opening Dr / Opening Cr, Period Dr / Period Cr / Period Net, Closing Balance / Closing Dr / Closing Cr, and the same with **PY** in front.
- **One amount column: debit = +, credit = −.** Separate Dr and Cr columns: both positive.
- **Map to** has a searchable dropdown; the grey *Statement, Face line, Note, Note row, Schedule, Cash flow* columns then show where that GL flows.
- Checks per row: opening + debits − credits = closing (both years), duplicates, text in number cells, unmapped GLs, balances on the unusual side.

### Option 2 - Trial balance from ERP file
1. **Choose the file** (SAP S/4HANA FAGLB03 / S_ALR_87012277 / F.01, Tally, any Excel or CSV). The heading row is found automatically; change it if needed. Say whether the file is for the current year, previous year or both.
2. **Say what each column is** - the app has guessed from the headings. A Company Code column lets you keep only one company code.
3. **Check and import** - totals must net to zero; any row where opening + debits − credits ≠ closing is listed.
4. **Save this layout** to reuse it next time (Settings & templates lists saved layouts).

| How amounts appear in the file | How the app reads them |
|---|---|
| 1,234.00 / −1,234.00 | debit / credit |
| (1,234.00) or 1,234.00- | credit |
| 1,234.00 Dr / 1,234.00 Cr | debit / credit |
| Amount + indicator column S/H or D/C | H, C, CR = credit |

### Rules for each year
- Opening = Opening Balance, else Opening Dr − Opening Cr.
- Period = Period Dr and Period Cr, else Period Net.
- Closing = Closing Balance, else Closing Dr − Closing Cr, else opening + debits − credits.
- Missing opening with closing and period given = closing − debits + credits.

### Difficult files
- **.xlsx, .xlsm (values only - macros never run), old .xls, CSV / text** in any common encoding and separator (comma, semicolon, tab, |).
- Amounts like *1,23,456.00 · (500) · 500- · 500 Cr · 1.234,56 (decimal comma) · ₹ 1,000* are all read correctly.
- **Total / sub-total rows** are left out automatically; **duplicate GL rows** are added together (you are told which); GL codes damaged by Excel (*1.0E+05*) are flagged.
- A **password-protected**, PDF, Word or damaged file gives a plain message - nothing changes.
- Importing **the same file again** is detected. After an **updated** trial balance you see what is new, what is no longer in the file (balances become zero; mapping and adjustments are kept and flagged), names that changed and GLs that look **renumbered** - with one click to carry their mapping over.
