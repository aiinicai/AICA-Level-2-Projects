# VS Invoice & Bank Parser

**Author:** CA Vikrant Somani - AICA Level 2 capstone project

## What it does
A Windows desktop tool (Python + Tkinter) for a Chartered Accountant's practice. It reads purchase invoices (digital or
scanned PDFs, images) and bank statements (PDF, Excel, CSV), validates them with GST rules, lets the user review and fix
the flagged items, and exports to **Tally Prime** (XML or live post) or **Excel** (including GSTR-2B style sheets).
It works fully offline by default; an LLM is an optional fallback and is off unless switched on.

Highlights: multi-client workspaces, ledger sync and remembered mappings, OCR for scanned invoices (multi-pass voting,
table reconstruction), GSTIN check-digit validation, tax/total arithmetic checks, duplicate detection, bank running-balance checks.

## Quick start (Windows)
1. Install Python 3.10+ (python.org installer, keep "tcl/tk and IDLE" ticked).
2. Double-click `start.bat` (installs packages on first run, then opens the app).
3. Open any invoice (PDF/image) with **Add invoices** and any bank statement (PDF/Excel/CSV) with **Add bank statements**.
4. Scanned files need OCR: `Tesseract-OCR/` is the portable folder the tool looks for. If `tesseract.exe` is not in it yet, run `bundle_tesseract.bat` once (copies it from an installed Tesseract) or install Tesseract normally.

## Bank narration reference numbers
In the Excel export, cheque numbers, NEFT/RTGS UTRs and IMPS/UPI reference numbers are taken out of the narration into one "Ref no" column (with a "Ref type" column); the remaining narration can be split into up to 4 columns. Both options are on the Export tab.

## First-time setup per client
1. **New client** (top bar) - one folder, database and settings per client.
2. **Settings**: client name, GSTIN, financial year, Tally company, and your ledger names
   (purchase, input CGST/SGST/IGST, round-off, bank charges, interest, cash, suspense).
3. In Tally Prime: `F1 (Help) > Settings > Connectivity > Client/Server configuration` -> *Tally acts as: Server* (or Both), port 9000. Keep the company open.
4. **Tally ledgers & mappings > Sync from Tally Prime** (or *Import ledger list* from a file exported from Tally).

## Daily workflow
**Invoices** tab (or **Bank statements** tab) -> *Add invoices* / *Add folder* -> files are read and checked automatically ->
click a row, fix **red** then **yellow** items (source page on the left, fields on the right) -> set ledgers -> **Approve** -> *Export* tab.
Hover the mouse over any button or field for a one-line explanation.
Every ledger choice you confirm is remembered (supplier by GSTIN, bank narration by payee/keyword), so each month needs less review.

## What is checked (no LLM involved)
GSTIN format + check digit, PAN inside GSTIN, buyer = client GSTIN, invoice no. rules (16 chars), dates and financial year,
taxable + taxes = total (Rs 1 rounding), CGST = SGST, IGST vs CGST+SGST from supplier state vs place of supply,
standard GST slabs, duplicates (same supplier + invoice no.), e-invoice QR cross-check, hints for ITC 17(5) and TDS sections.
Bank: opening + credits - debits = closing, running balance continuity row by row, dates, unmapped rows.

## Privacy / LLM modes (Settings)
* **Off** (default) - nothing leaves the PC.
* **Local** - Ollama on your PC (`http://localhost:11434`).
* **Cloud** - Anthropic API. Text is masked first (GSTIN, PAN, account no., phone, e-mail, IFSC, UPI, party names from your
  ledger list), you see the exact masked text and must click *Send*; a per-client lock can forbid cloud for a client.
  The LLM is only called when checks fail, may only fill empty/failing fields, and everything it supplies is flagged "verify".
  Page images are never sent. Each send is written to the audit log (counts only, no raw values).
* The masking is pattern based. Names that are not in your ledger list are not masked - use the preview, or stay on Off/Local
  for highly confidential files.

## Tally import notes
* Export tab -> *Save Tally XML files* gives `*_1_masters.xml` (new ledgers) and `*_2_vouchers.xml`.
  Import masters first (Gateway of Tally > Import > Data), then vouchers. Or *Post straight to Tally*.
* Purchase vouchers are accounting-style: party (bill reference = supplier invoice no.), purchase ledger, GST ledgers, round-off.
* Bank rows become Payment / Receipt / Contra vouchers against the statement's bank ledger.
* **Test on a dummy company first** and compare totals with Tally's reports. The XML follows Tally Prime's import schema, but
  Tally versions differ in details (especially GST ledger masters) - this build has not been run against a live Tally.

## Batch mode
`python -m vsparser.cli --client "ABC Traders" --folder D:\docs\oct --excel out.xlsx --approve-clean`

## Limits to know
* Line items are read from tables (rebuilt from OCR positions on scans); scanned copies can still need a check of amounts and invoice no. - the app flags them.
* Per-bank parsing is generic (column names / running balance), not bank-specific templates - tell me which banks fail and they can be added.
* TDS and ITC hints are prompts to review, not determinations.
* `.xls` (old Excel) bank files: save as `.xlsx` or `.csv` first.

## Files
`vsparser/` engine (extract_text, invoice_rules, bank_parsers, validate, redact, llm, ledger_map, tally, export_excel, session) and `app.py` (UI).
Data lives in `%APPDATA%\VSInvoiceParser\clients\<client>\` (client.json, client.db).
`tests/` has a sample generator and the test scripts used to verify the engine.
