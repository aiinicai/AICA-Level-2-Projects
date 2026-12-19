# IndAS FS Studio - User Guide

Builds a complete set of Ind AS financial statements (Companies Act, Schedule III Division II) from your trial balance - on your own PC, without internet.

Every screen has a **❓ Help** button (top right) with detailed help, a picture and a short video for that screen. **Search** (🔍 or Ctrl+K) finds any screen, note, GL code or disclosure. **Next: …** at the top always opens the next step that still needs you, and **Undo** (↶) reverses your last change.

---

## 1. Install (one time)

1. Install **Python 3.13** from https://www.python.org/downloads/ - on the first screen tick **"Add python.exe to PATH"**.
2. Copy the `IndAS-FS-Studio` folder to your PC.
3. Double-click **`1_Setup_Windows.bat`** and wait for "Setup complete". It installs the libraries into a private `.venv` folder inside the app folder only - nothing else on the PC is changed.
4. Double-click **`2_Start_App_Windows.bat`**. The app opens in **its own window**. (`2b_Start_In_Browser.bat` opens it in the browser instead.)

**PC without internet:** run `3_Download_Packages_For_Offline_PC.bat` on a PC with internet, copy the folder (with `wheelhouse`) and run the setup on the offline PC.

Your data stays in `data/fs_studio.db` on this PC. Everything saves automatically and is recorded in the audit trail. **Quit** is the power button at the top right. Opening the app a second time just tells you it is already open.

**First check:** Help & self-test → **Run the self-test** - in about a minute it confirms that everything works on your PC (data file, backups folder, fonts, Excel / Word / PDF output, the desktop window).

---

## 2. Start screen

| Tile | What it does |
|---|---|
| **Create company** | First, **which situation are you in?** - *new company (first financial year)*, *existing company using the app for the first time*, or *company already in this app - next year* (this one rolls the last year forward). Then name, financial year end, reporting unit and company type; optionally start the mapping from another company or a template |
| **Open company** | Your companies, with their years |
| **Open a demo** | A complete fictitious company to learn with |
| **Restore backup** | A full backup (.fsbackup - everything on the PC) or an Input Pack saved from Export (added as a new company) |

After a company is opened, the menu on the left shows the workflow, grouped by phase, with a dot for each step (green done, amber in progress, grey not started). **Home** shows the key figures and a **To do** list - each line has an *Open* button that takes you to the fix. The list follows your situation - e.g. a company new to the app is asked for last year's trial balance and last year's PPE, equity and ageing schedules.

**Close company** (Home, or **⋯** top right) closes the company without closing the app. **⋯ → Appearance** changes the app colours (six schemes) and text size.

---

## 3. The workflow

### Setup - Company & people
Company master (each field saves when you leave it), reporting unit and decimals, **starting situation** (first financial year follows it; a first year runs from the date of incorporation), auditor, signing. **People** - who signs the statements and the Board's Report; the signature preview shows what prints.

### Data - Import data
**Master import template** - one Excel workbook for every input: company, people, trial balance with mapping, adjustments, checklist, every note form, schedules, texts, last year's printed figures. Download it blank or pre-filled (all or selected sheets), fill the yellow cells, check the *Validation* sheet, upload, review each section and accept. A blank template changes nothing.

**To update figures:** download it **pre-filled**, change only the yellow cells (each sheet has a *How to update this sheet* box on its right; *Start here* lists the steps), upload it. Every value that would change is listed **before → after** - nothing changes until you accept. The **Fields** sheet lists the {codes} that texts can use, in plain words.

**Trial balance from ERP file** - any SAP S/4HANA, Tally or Excel export:
1. Choose the file (the heading row is found automatically; the year is taken from the file name when it says *previous year*).
2. Say what each column is - already guessed from the headings: Opening Balance / Opening Dr / Opening Cr, Period Dr / Period Cr / Period Net, Closing Balance / Closing Dr / Closing Cr, and the same with **PY** for the previous year; GL code, name, ERP group, company code, Dr/Cr indicator.
3. Check and import.

**Sign rule:** one amount column = debit +, credit −. Separate Dr and Cr columns = both positive. `(1,234)`, `1,234-`, `1,234 Cr`, S/H indicators are all understood.

### Data - Trial balance
The standard TB for both years with every check: nets to zero, opening + debits − credits = closing, opening = last year's closing (P&L at zero; retained earnings and OCI reserve roll forward with last year's result). The *where it flows* view shows, for each GL, the statement, face line, note, note row, linked schedule and cash flow classification. Double-click to edit.

### Data - Previous-year check
Compares the comparatives with last year's reported statements - last year in this app (GL by GL), or last year's printed figures you enter. Each difference has a likely reason (e.g. *last year's audit adjustment not posted in the ERP*) and a decision; the default **aligns to last year's reported figures** with a PYA entry. Regrouping adds the footnote automatically. Opening-balance differences can be carried forward as an MJE.

### Mapping & adjustments - Map TB
**Run auto-mapping** (saved mapping → your rules → keywords → ERP group → similar names), then confirm the suggested ones. Double-click *Map to* for the searchable list with guidance; tick several GLs to map them together. **Custom row** if nothing fits. 57 notes, 324 rows cover Schedule III Division II.

### Mapping & adjustments - Adjustments
| Type | Year | Use |
|---|---|---|
| AJE | Current | Auditor's adjustments |
| RJE | Current | Reclassification for presentation |
| MJE | Current | Management closing entries not in the ERP |
| PYR | Previous | Regrouping of comparatives |
| PYA | Previous | Alignment to last year's reported figures |

**Summarised trial balance?** *Split a GL* moves part of a GL to another row for both years (e.g. current maturities of a loan, MSME creditors) through presentation GLs and a balanced RJE / PYR - the ERP balance stays untouched. **Opposite balances** finds debtors in credit, creditors in debit and bank overdrafts and reclassifies them in one click.

### Disclosures - Checklist & forms
Answer the Yes / No checklist - each Yes switches on its note forms. Each question shows its Ind AS / Schedule III reference; for a *No*, type why it does not apply (kept for the auditor). Fill the forms (cells can be **linked to the books** so they update by themselves); ties show ✔ / ✖. Enter the schedules (cash flow, equity, PPE, ageing, shareholding).

### Notes & reports - Document Studio
**Full document** shows the whole set report by report - **click anything to change it**: titles and sentences (with **bold**, *italic*, underline, bullets and placeholders), table headings and labels, face lines, note rows, schedules (PPE, ageing, shareholding, equity, cash flow, ratios), signatures, the cover. Clicking a **number** shows the GLs behind it (correct the mapping, post an adjustment or fix the TB - numbers are never typed over, so Excel, Word, PDF and the casting stay in agreement). The other tabs focus on statements, notes, disclosures, policies, the Board's Report, responsibility statements and ratios: **Outline** (drag to reorder, right-click for more) · preview · **Properties**. Create your own **note / disclosure** or **face line item** - saved in the Library for every company.

**Fields** - live values in texts (company name, dates, any figure) show as **chips with plain names**. *Insert field* (or typing **{**) opens a searchable list in plain words with today's value; *Show values* shows what will print. **Ratios** - click the edit button (or the reason cell) to type the reason for a change above 25%.

### Notes & reports - Report set & pages
Which reports make up the set and in what order (cover, contents, Board's Report, Independent Auditor's Report, CARO and IFC annexures, statements, notes - add your own), whether each is **built here**, has **pages reserved** or is an **attached** signed PDF / Word file, and how its pages are numbered (**none / continue / restart**, 1 · i · I). **Calculate page numbers** shows each report's page range; the **contents page** lists every report and note with its page. **Look**: themes, fonts, colours, lines, number styles, margins, header and footer, logo, landscape pages for wide tables. **Wording**: every fixed sentence and title.

### Finalise - Review & cast and Export
**Review & cast** has four tabs: every tie-out with drill-down to GLs; **variance review** (every line against last year - type a comment for each flagged line; the comments print on the Excel *Variance review* sheet); **wording check** (unknown fields, a year-end date from another year left in a text, an amount in the text that agrees to no figure); **review notes** (raise, reply, attach supporting files, clear - open notes are flagged before Final). Export **Excel** (every figure a live formula; the unit and decimals are on its Company sheet; a Casting sheet with a ✔ / ✖ banner; Company sheet straight after Index and Casting; a working panel beside each statement - note link, change, change %, GLs - outside the print area; *In_* sheets hold the inputs entered in the app; page x of y when printed). Tables in Word and PDF are laid out from their content: one text size, numbers never wrap, words never split, wide tables turn landscape, **Word** (one section per report, contents page numbers filled when Word opens it), **PDF** (direct - with page numbers, contents, reserved and attached reports - or via Word) and an **Input Pack** backup. Every export is a **numbered version** and the file name carries the version, date and time (e.g. *Company - Financial Statements FY 2025-26 - v0.7 - 2026-12-16 1435.pdf*); drafts carry a DRAFT watermark and a version stamp. In the desktop window a **Save as** box asks where to save.

---

## 4. Versions, backups and the audit trail
**Versions & backups**:
- **Financial years** - Draft → In review → **Final**. Final issues the version (v1.0) and **locks** the year; unlocking needs a reason, later changes are revisions (v1.1 …), Final again issues v2.0.
- **Versions** - numbered snapshots (automatic before imports, restores and on exports; your own with a label). Restore never overwrites history. Exported files are listed with their fingerprints; issued files can be saved again exactly as issued.
- **Compare** - any two versions: every figure and every input that changed, exportable to Excel, and a Word **changes document** (removed text struck through, new text underlined).
- **Backups** - everything on the PC in one file (optionally with a password), automatic backups, restore, and **Check a file** (was this PDF issued from the app, which version?).
- **Audit trail** - who, when, what, before → after; sealed so that changes made outside the app are detected.
- **Recycle bin** - deleted companies and years can be restored.

## 5. Next year
**Versions & backups → Create next year**: last year's final figures become the comparatives (with period debits and credits); mapping, checklist, notes, texts and schedules carry forward. Import the new trial balance - only new GLs need mapping, and the previous-year check runs automatically against last year. The same is available from the start screen: **Create company → Company already in this app - next year**. A year after a first year loses the "period ended" wording automatically; variance comments and the UDIN start empty.

## 6. Library, settings and templates
- **Library** - your notes & disclosures, face line items and mapping rows, shared by all companies.
- **Settings & templates** - **mapping rules** (conditions on code, name, ERP group, balance side or amount; priority; all companies or one), **mapping sources** (order, on/off, strictness), **files & versions** (file-name pattern, date and time styles, version stamp), saved TB column layouts, mapping templates, layout templates, **general** (recycle bin, undo, rounding of the balance sheet), the Mapping Guide in Excel.

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| "Python not found" | Reinstall Python and tick "Add python.exe to PATH" |
| The window does not open | Use `2b_Start_In_Browser.bat` (the desktop window needs Microsoft Edge WebView2, part of Windows 10/11) |
| TB does not net to zero on import | Check the column identifiers (Dr / Cr vs one column), the heading row and the company-code filter |
| A GL is in the wrong note | Map TB → double-click *Map to* |
| ✖ on a note form | The form differs from the books - correct it, or link the cell to the books |
| ₹ shows as "Rs." in the PDF | Install the Calibri or Arial fonts |
| Something went wrong | You see a plain message and nothing is half-saved; Help & self-test → **Error report** has the details to send for support |
| The data file is damaged | The start screen offers the latest automatic backup, a backup file, or a fresh start (the damaged file is kept) |
| A downloaded file will not save | The file may be open in Excel / Word - the app saves it as *name (1)*; or choose another folder |
| Start again | Quit the app and delete the `data` folder (back it up first) |
