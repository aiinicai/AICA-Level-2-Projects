SHAHSOL INVOICE MANAGEMENT WORKFLOW
Sales & Purchase Invoice Manager  -  version 6.5 - Phase 32 (19-12-2026)
=============================================================

What the tool does
------------------
0. Security: password, recovery key, encryption of all data, automatic lock, encrypted backup.
1. Client setup: profiles, GSTIN check, financial year, turnover band, backup and restore,
   ledger mapping for Tally (with Excel download and upload).
2. Upload and reading: many files at once; e-invoice QR code first, then PDF text,
   then OCR for scanned files only. Sale or Purchase is worked out from the client's GSTIN.
3. GST checks: 37 checks with plain-English explanations (see the How to use page).
4. Review screen: invoice image beside editable values, Mark as Reviewed, and a full
   change history for every invoice.
5. Outputs (all Excel unless stated):
   - Sales Register and Purchase Register, with a totals row and a rate-wise summary.
     Credit notes are shown as minus figures.
   - Tally voucher files: sales, purchases, and credit/debit notes in separate files
     (Tally imports one sheet at a time).
   - Tally ledger masters (optional, to create missing ledgers in Tally first).
   - Tally XML file (an alternative way to import).
   - Exception report: errors and unreviewed warnings, plus the invoices that were
     not exported to Tally and why.
6. Formats page: learned supplier formats (Format Library), Label Dictionary and Test Formats.
7. Help: step-by-step guide, TallyPrime import guide, and the list of all problem codes.

New in version 6.5 - Phase 32 (19-12-2026) - one-click Tally ledgers
- Tally Export > "One-click Tally ledgers" (also step 2 of the 4 easy steps): ONE button
  "Check & create missing ledgers in Tally". It reads the ledger list live from TallyPrime,
  works out every ledger the invoices need (customers, suppliers, sales, purchase, GST, cess,
  round off), and compares each one with the ledgers already in Tally:
  * already in Tally (same name, same GSTIN or your saved choice): used, never created again;
  * similar ledger / possible duplicate: highlighted in yellow and NOT created. Choose
    "Use existing" or "Create a NEW ledger" in the row; the choice is remembered;
  * not in Tally: created in the right group after one confirmation - parties under Sundry
    Debtors / Creditors with GSTIN, registration type and state; sales / purchase under Sales /
    Purchase Accounts; GST under Duties & Taxes with tax type, duty head and rate; round off
    under Indirect Expenses;
  * a party whose GSTIN on the bill is invalid is held back (red) until the bill is corrected.
- After creating, the tool reads Tally again to confirm each ledger exists, and saves all
  matches, so "Match my Tally ledgers" is complete without choosing row by row.

New in version 6.4 (16-12-2026) - security clean-up
- Update 19-12-2026: the example company names, GSTINs and amounts inside the tool (Test Formats
  template, OCR self-test, notes) were replaced with made-up ones. Nothing else changed.
- The helper now hands out only the tool's own program files (index.html, the user guide and the
  app, libs, templates and samples folders). Any other file in the folder - for example a
  recovery key PDF, Word files or server.ps1 - is refused.
- The "no internet" rule is now sent with every file, so the background PDF and OCR readers
  obey it too. The "eval" permission was removed (PDF, OCR, handwriting and Excel re-tested).
- New passwords need at least 12 characters. An existing shorter password still works, and the
  tool reminds you after login to change it.
- The wait after 5 wrong passwords no longer resets when the page is reloaded, and it grows:
  30 seconds, then 1 minute, 2 minutes ... up to 15 minutes.

New in version 6.3 - Phase 31 (16-12-2026) - invoices from Excel
- Upload Invoices > "Upload invoices from Excel": download the Sales or Purchase template (with
  a "How to fill" sheet), let the client fill one row per invoice (one row per GST rate), and
  upload it. A preview shows every invoice, rows with mistakes (with the reason) and invoices
  already in the tool (left out). Then "Add N invoices".
- Missing GST amounts are worked out from the rate (IGST for another state, else CGST + SGST),
  and a missing total from taxable + tax + round off (noted on the invoice).
- These invoices are checked, verified, finalised and sent to Tally like uploaded bills. They have
  no picture: the review screen shows the Excel row(s) instead, and "Check all files" and
  "Read file again" skip them. The history records the file, sheet and row numbers.

New in version 6.2 - Phase 30 (16-12-2026) - remember formats, check less
- Review screen: a coloured line at the top says "Known format" (green) or "New format - teach it"
  (yellow), and how many other bills this supplier has.
- After you check one bill and teach its format, "Apply this bill to the other bills of this
  supplier" reads those bills again with the format and copies the supplier choices (registered
  or not, ITC Y/N, fixed asset, TDS yes/no). Optional tick: also mark as verified the bills that
  then have no problems, a Match of 90% or more and a known layout (never handwritten bills).
  Each bill's history records it with your name.
- The supplier choices are remembered and filled in on new bills from that supplier (with a note).
- Credit and debit notes get their own number / date layout (taught once from a note); the
  invoice layout of the same supplier is kept.
- Invoices page: "Suppliers and their bill formats" - every supplier, its bills, how many are
  not verified, and whether the format is known, with a button to open the next bill.

New in version 6.1 - Phase 29 (16-12-2026) - simpler screens
- New tab "Settings" (right side of the tab bar) for everything that is not about one client:
  firm name and your name, Backup / Restore, review screen view, handwriting reader,
  Check OCR Setup, GST portal name check, GST check settings, Security (password, recovery
  key, auto-lock, security events). Settings opens even when no client is chosen.
- Client Setup now has only: choose / add / import clients, client details, Tally ledgers and
  the ledger mapping (folded as "advanced" - Tally Export > "Match my Tally ledgers" fills it).
- Upload page: only the upload box (Check OCR Setup moved to Settings).
- Nothing was removed: every button and setting still works, only its place changed.

New in version 6.0 - Phase 28 (16-12-2026)
- Tally Export page: "Send to Tally - 4 easy steps" (connect, match ledgers, finalise, send).
- "Match my Tally ledgers": choose your own Tally ledger for each sales / purchase / GST ledger
  the invoices need (right Tally group only, best guess marked with a star), or "Create it in
  Tally" - the tool then creates that ledger in the right group when sending.
- "Do not send to Tally" on the review screen keeps an invoice in the registers only.
- Tally ledger list: filter by group, with the number of ledgers in each group.

New in version 5.9 - Phase 27 (12-12-2026)
- Handwriting reader (Microsoft TrOCR, smaller version) on this PC, offline. On the review screen,
  draw a box around a handwritten value: the normal reading comes first and the handwriting
  reader's reading is shown as "Other reading" - click it if it is better. Setting in Settings.
  Check OCR Setup also tests it. Handwritten bills must still be checked field by field.

New in version 5.8 - Phase 26 (12-12-2026)
- TDS box on every purchase review screen (Income-tax Act 2025, s. 393): suggestion for service
  bills (SAC 99 / service words), section, base, rate, amount, net payable; Yes / No / Decide later.
  Used at Tally export. Purchase Register: TDS Section, TDS Amount, Net Payable.

New in version 5.7 - Phase 25 (12-12-2026)
- "Not taxable" column (Non-GST / Exempt / Nil rated) in the amounts table, registers and
  rate-wise summary; own Tally ledger. Bills with GST on only part of the value are split.
- "Fixed asset purchase" choice: asset ledger in Tally, register columns and a "Fixed Assets" sheet.

New in version 5.6 - Phase 24 (12-12-2026)
- HSN/SAC optional (note only, no 0%). Better invoice number reading (serial no., No. & Date,
  bare "No.", spaces in the number, Tally boxes). "Supplier registered under GST?" choice on
  purchases (unregistered = no GSTIN, ITC N). 17(5): tour/holiday words. GST portal check fills
  the name by itself after the captcha.

New in version 5.5 - simpler review screen (12-12-2026)
- Simple view (default): no GSTIN breakup unless something is wrong, one line per problem
  ("How to fix?" shows the explanation), MSME box and ledger chooser folded when not needed.
  Settings > Review screen > "Show detailed explanations" brings everything back.
- "Invoice No. & Date.", a PAN or a GSTIN is no longer read as a party name; a missing name
  is taken from the Tally ledger with the same GSTIN (with a note).

New in version 5.4 - Phase 23, GST portal name check (11-12-2026)
- New switch (Settings > GST portal name check), OFF by default. When on, "Check name on GST
  portal" on the review screen shows the portal's captcha inside the tool; after you type it,
  only that GSTIN is sent to services.gst.gov.in and only the legal / trade name comes back.
- "Use legal name" / "Use trade name" fills the name. The name is remembered on this PC
  (encrypted) and shown next to the GSTIN on later invoices.
- The helper can reach only 3 fixed addresses on services.gst.gov.in; every other address,
  redirect, wrong GSTIN or other website is refused. Each check is written in the security log.
- When the switch is off, the button only opens the portal in your browser, as before.
- After updating, close the old tool window and start the tool again (Start Tool.bat).

New in version 5.3 - Phase 22, MSME (Udyam) details of suppliers (11-12-2026)
- Purchase bills: the supplier's Udyam number, category (Micro / Small / Medium) and activity are
  read and shown in a "Supplier MSME (Udyam)" box on the review screen.
- Micro / Small suppliers (not traders): pay-by dates shown (15 days without agreement, 45 days
  with) - Income-tax Act 2025 s. 37(2)(g), old s. 43B(h). Codes MSME-01, MSME-02, MSME-03.
- Purchase Register: MSME columns and a new "MSME Suppliers" sheet.
- A later bill of the same supplier gets the Udyam number from its earlier bill (with a note).

New in version 5.2 - Phase 21, better buyer and supplier names (11-12-2026)
- Buyer name found under more headings: Buyer's Name, Name of Buyer, Party Name, Customer Name,
  Invoice To, "To, M/s.", Details of Receiver.
- Side-by-side seller / buyer boxes are read by column: supplier and buyer GSTINs are not swapped.
- Supplier name from the line above its GSTIN; address lines and headings are not taken as names.
- "# INV-000452" invoice numbers are read. A missing name is taken from an earlier invoice
  with the same GSTIN (with a note).

New in version 5.1 - Phase 20, several invoices in one PDF (11-12-2026)
- A PDF with several invoices gives a separate entry for each invoice (new invoice number = new
  invoice; "Page 2 of 3" pages and Original / Duplicate copies stay together).
- Each entry shows only its own pages and is labelled "[invoice 4 of 9, pages 4-5]".
- Up to 50 pages per PDF are read (before: 10).
- "Original for Recipient" is no longer taken as the buyer's section.

New in version 5.0 - Phase 19 (11-12-2026)
- Every GSTIN is shown in its parts: state code, PAN (and type of person), registration number, Z,
  check character. A wrong part is shown in red. GSTINs printed with spaces are found too.
- Warning GST-40 when a PAN printed on the invoice is not inside the supplier or buyer GSTIN.
- Error GST-39 when the invoice belongs to another company (neither supplier nor buyer is the client).
  Shown as "NOT THIS CLIENT'S INVOICE" on the upload screen; never exported to Tally.
- CGST and SGST are always equal: misread amounts are corrected from the invoice total, typing one
  fills the other, and unequal amounts are an error (GST-06).

New in version 4.9 - Phase 18, TDS on purchases of services (11-12-2026)
- Service bills are found by SAC code (99...) or, without SAC, by words like installation, service,
  labour, maintenance, management, repair, rent, commission.
- Suggested section of the Income-tax Act, 2025, section 393(1) (old 194C / 194J / 194-I / 194H shown),
  rate, limits and TDS amount (on the amount excluding GST). You decide Yes / No for every bill.
- You are asked every time you export purchases to Tally (XML or Send). "Yes" bills become separate
  Journal vouchers (Dr party, Cr TDS payable). Or choose not to pass them in Tally and save a separate
  TDS list (Excel) instead.
- Rates and limits are editable on the Tally Export page (TDS card). Please confirm them.

New in version 4.8 - Phase 17, Section 17(5) blocked credit check (11-12-2026)
- Purchases: line items (description and HSN/SAC) are checked against each clause of Section 17(5)
  of the CGST Act. A pop-up "Section 17(5) block may apply" shows the clause, what was found and
  when ITC is still allowed. You decide: Blocked (ITC N) or Not blocked (ITC Y). It is never decided for you.
- Blocked: in Tally the GST is added to the purchase cost (no input tax ledger); the narration
  names the clause. Purchase Register: new "ITC Note" column. The decision is kept in the history.

New in version 4.7 - Phase 16, better reading of invoices (11-12-2026)
- Invoice number and date printed BELOW their label (Tally boxed header, header bands) are read.
  "Document No.", "Bill No.", "Inv. No." and "Ref." are understood.
- CGST / SGST / IGST are read separately, also from the tax summary table only.
- More total wordings: Amount Due, Net Total, Bill Amount, Invoice Amount, "Total Rs.".
- Phone photos: faded prints are no longer taken as blank, boxed headers are no longer cut off,
  box lines are removed when needed, and a missed invoice number is read again, enlarged.
- Fewer wrong "Handwritten" marks on poor print photos (bills fully written by hand are still marked).
- Purchase from an unregistered party (no GSTIN, no GST): information only (GST-38), ITC N, and a
  new Purchase Register column "Purchase from Unregistered party".
- Measured on 26 lookalike test bills (8 layouts, digital / scan / phone photo, 2 handwritten):
  correct fields went from about 83% to about 98%.

New in version 4.6 - Phase 15, pick values from the invoice picture (11-12-2026)
- If a value was not read, draw a box around it on the invoice picture (or click it). The text
  is read (exact text from a digital PDF, or OCR of only that part for scans and photos), copied,
  and can be dragged into a field or sent with one click. Amounts, GSTINs and dates are cleaned.
- A picked party name or GSTIN is checked against the Tally ledger list first.
- Under each GSTIN: the name known on this PC (Tally ledgers, clients, earlier invoices) with
  "Use this name", and "Check on GST portal" - copies the GSTIN and opens the portal's Search
  Taxpayer page in your browser. The tool itself sends nothing to the internet.
- "Teach this format" now also remembers the spots you picked values from, so the next invoice
  from that supplier is read from the same place.

New in version 4.5 - Phase 14, final testing and user guide (10-12-2026)
- All test cases from the upgrade plan were run on a test copy (DPDP items are on hold).
- New: "User Guide - One Page.html" - a printable one-page guide in plain language.
  Open it from the "How to use" page, or double-click it in this folder.
- Better: a handwritten bill whose invoice number and date cannot be read is now marked
  HANDWRITTEN (compulsory check of every field).
- Better: for a new client, the State now shows as "27-Maharashtra" (code and name).
- Safer: the helper now answers only requests from this computer's internal address
  (127.0.0.1). Other computers on the network are always refused.
- Keep your RECOVERY KEY out of this folder: print it and store it safely.

New in version 4.4 - Phase 12, export finalised entries to Tally (10-12-2026)
- Status flow: Draft -> Needs Review / Errors -> Reviewed -> Finalised -> Exported to Tally.
  "Finalise" button on the review screen, and "Finalise all reviewed invoices" on the
  Tally Export page. Changing a finalised invoice removes the Finalised status.
- Only Finalised invoices are exported. Always blocked: unverified handwritten invoices,
  Not Processed files, invoices whose image is missing.
- Export to Tally XML: filters (dates, Sales / Purchase / Credit Note / Debit Note), checks
  (debits = credits, GST = taxable x rate within Rs 1, ledgers exist in Tally), preview and
  error list, new party ledgers in a separate Masters file, Save preview to Excel.
- Send to Tally: pushes the same entries to TallyPrime on this PC and shows Tally's reply
  (Created / Errors, with Tally's message per invoice).
- No double posting: re-export needs the "Re-export" tick; before sending, the tool warns if
  the same party + number + date already exists in Tally.
- The older "Download Tally XML" button was replaced by the new export. The Excel files for
  "Import Data from Excel" are still available as before (they also block missing images).

New in version 4.3 - Phase 11, Tally connection and ledger import (10-12-2026)
- Client details: Tally company name, Tally address (http://localhost:9000, this PC only)
  and a "Test connection" button that lists the companies open in TallyPrime.
- Import the client's ledgers, groups and voucher types: live from TallyPrime on this PC
  (Method A) or from a "List of Accounts" XML file exported from Tally (Method B).
  Kept encrypted, with "Last synced on" and "Refresh from Tally".
- Party matching: (1) GSTIN, (2) your saved choice, (3) similar name. The review screen shows
  "Existing ledger" or "New ledger will be created"; with more than one possible match you
  choose. Your choice is remembered for the party.
- Ledger mapping: ledger names come as a drop-down from the Tally list, with "in Tally" /
  "new" marks; "Fill mapping from Tally ledgers". TCS and TDS ledger rows added.
- Duplicate ledger report (same GSTIN under two names, or very similar names), screen + Excel.
- The Tally ledger masters file now lists only ledgers that are NOT already in Tally.

New in version 4.2 - Phase 10, debit and credit notes (10-12-2026)
- Four kinds of notes: Sales Credit / Debit Note, Purchase Credit / Debit Note received,
  each with its GST effect.
- Reads the original invoice number and date (Rule 53) and the reason; links the note
  to the original invoice when it is in the tool.
- Warnings: original reference missing (GST-36); credit note after the Section 34(2)
  time limit (GST-37, warning only).
- Credit Notes / Debit Notes tiles and filters; Debit / Credit Notes register (screen + Excel).
- Tally: a separate, changeable voucher type for each of the four kinds; narration shows
  the original invoice and reason.

New in version 4.1 - Phase 9, Sale / Purchase classification (10-12-2026)
- Sale / Purchase decided by GSTIN (check digit verified), then PAN, then name
  (M/s, Pvt Ltd, initials), then parties learned from your corrections.
- Bill To wins over Ship To / Consignee; consignee kept separately.
- Branch / stock transfer (same PAN) flagged (GST-33); RCM self invoice = Purchase (GST-35);
  uncertain classification flagged (GST-34) and held back from Tally until confirmed.
- Colour badge, confidence and plain reason on every invoice; one-click change in the
  review screen, recorded in the history and remembered for that party.
- New document types: Export Invoice, Revised Invoice. Editable Buyer / Consignee headings.

New in version 4.0 - Phase 8, handwritten and review step (10-12-2026)
- Handwritten invoices (fully or partly) are marked "Needs Review - Handwritten" (check GST-31).
  They cannot be verified or exported to Tally until every field is checked and
  "I have verified this invoice" is clicked. A tick box lets the reviewer correct the guess.
- Scanned/photo invoices are never auto-OK: key values below 80% give an Error (GST-32).
- Review screen: "Check these first" list (lowest % first), Tab jumps to the next doubtful
  field, a yellow box shows where a field was read, turn picture, Re-run OCR, Reject.
- Verification history records who, when, and OCR value vs corrected value for each field.
- Supplier name/GSTIN corrections on scanned invoices are remembered for that supplier.
- "What to do" advice now differs for sales and purchases (e.g. GST-11 HSN).
- No handwriting model was installed (your decision is pending).

New in version 3.9 - Phase 7, OCR reading step (10-12-2026)
------------------------------------------------------------
- No download: OCR uses the Tesseract engine and English language file already in the tool.
- Each invoice shows what kind of document it is: Digital / Scanned / Photo / Mixed.
  Digital pages are read directly (no OCR). A PDF whose text layer is garbled is read with OCR.
- Before OCR, a copy of the page is cleaned up: photo cropped to the paper edge, shadows and
  uneven light removed, tilted pages straightened, upside-down or sideways pages turned.
  The original file is never changed. Each step is noted on the invoice.
- Confidence % for each main field in the review screen: 100% = read exactly (PDF text or
  e-invoice QR code) or confirmed by you; 80-99% = yellow, please check; below 80% = red.
- New check GST-30: amount in words does not match the total in figures.
- "Check OCR Setup" button on the Upload page: confirms OCR works on this PC, offline.

New in version 3.8 - Phase 6, tiles and file alerts step (10-12-2026)
---------------------------------------------------------------------
- The summary tiles on the Invoices page are filters: click (or double-click) a tile to
  show only those invoices, click it again or "Clear filter" to show all. Ctrl+click
  combines two tiles. Tiles and filter buttons always agree; "OK" and "Reviewed" buttons added.
- Previous / Next in the review screen move only through the filtered invoices.
- New red tiles "Not Processed" and "Image missing". The tool checks that the counts add up.
- Files that cannot be read are no longer only shown in the upload list: they are kept as
  "NOT PROCESSED" with the reason in plain language (damaged, password-locked, unsupported
  type, too large, blank, too unclear, not an invoice, OCR not working), and buttons
  Try again / Replace file / Mark as Not an invoice / Delete. They are never exported.
- Password-locked PDFs: the password is asked when needed, used once, and never saved.
- File Health Check when a client is chosen, and a "Check all files" button. Missing or damaged
  originals show "IMAGE MISSING"; the review screen gives the reason and a
  "Re-attach original file" button. Such an invoice cannot be marked Verified until fixed.

New in version 3.7 - Phase 5, Excel client import step (10-12-2026)
-------------------------------------------------------------------
- "Download sample template" saves the firm's Client Import Template.xlsx
  (kept in the "templates" folder of the tool).
- "Import clients from Excel": .xlsx and .csv only; .xlsm/.xls and renamed macro files are
  refused; values are read only, formulas and macros are never run.
- Preview with Ready / Warning / Error / Duplicate per row, plain reasons, corrections in the
  table, "Save corrections as Excel...", Skip / Update existing / Import as new year for
  duplicates, "Import Ready rows", summary, and "Download error report (Excel)".
- Each import is recorded in the client history, in "Recent imports" and in the security log.
- Client form choices now use the same wording as the template (for example
  "Private Limited Company"); values saved earlier are converted automatically.

New in version 3.6 - Phase 5, client profile step (10-12-2026)
--------------------------------------------------------------
- Searchable "Select Client" dropdown (type part of the name or GSTIN) with a Financial
  Year dropdown, "+ New client", "Edit client" and "+ Add another year".
- No client is pre-selected when the tool opens; upload, review and export stay closed
  until a client is chosen. Green client band on every screen.
- Client profile: trade name, PAN (masked for individuals, "Show" is logged), registration
  type, constitution, nature of business, own HSN/SAC codes, Udyam (MSME) details, address,
  pincode, Tally company name, retention period (minimum 72 months). No personal contact
  details are accepted (data minimisation).
- New checks: GST-26 new item/service (with "Add to the client's list"), GST-27 GST charged
  by a composition taxpayer, GST-28 no ITC for composition, GST-29 unusual for the business.
- Every profile change is recorded in the client's history.

New in version 3.5 - Phase 5, save options step (10-12-2026)
------------------------------------------------------------
- Invoice review: Save, Save & Next, Save & Mark Verified, Discard changes.
- Client details: Save, Save & New, Cancel. Check settings and firm settings: Save, Cancel.
- "You have unsaved changes. Save / Don't save / Cancel" when closing an invoice, going to
  Previous/Next, switching client or leaving the Client Setup page.
- Save status next to the Save buttons ("All changes saved at 10:32 am" / "Unsaved changes").
  Ctrl + S saves the current screen.
- Encrypted draft of unsaved invoice changes every 2 minutes and when the tool locks;
  "Recover unsaved changes?" when the invoice is opened again.
- Delete invoice / delete client / clear all invoices need two confirmations.
- Excel, Tally XML and format files: "Save as..." (you choose the folder). Excel cells starting
  with = + or @ are saved as text (formula-injection protection).

New in version 3.4 - Phase 5, security step (10-12-2026)
--------------------------------------------------------
- Password: the tool opens only with your password. The first time, you choose a password
  and print a recovery key (the only way in if the password is forgotten).
- Encryption: every client, invoice and uploaded file is locked with AES-256 encryption
  (built into Chrome/Edge; nothing was downloaded). A copied folder or a lost laptop
  cannot be read without the password or the recovery key.
- Data folder moved out of OneDrive to C:\InvoiceManagerData (only your Windows user can
  open it). The old copy inside the tool folder can be deleted from Settings > Security
  once your data is protected. (Another place can be written in data-location.txt.)
- Automatic lock after 15 minutes without use (5 to 60 minutes), and a Lock button.
- Encrypted backup ("Save encrypted backup..." - you choose the place) and restore.
- Security events (logins, wrong passwords, backups ...) are recorded; a warning is shown
  after 3 or more wrong password attempts.
- Offline lock-down: the page cannot contact any website, and only this PC can open the tool.
  "Offline mode - no data leaves this PC" is shown at the top.
- The tool no longer keeps any copy of client data inside the browser.

New in version 3.3 (09-12-2026)
-------------------------------
- Name changed to SHAHSOL INVOICE MANAGEMENT WORKFLOW (header, browser tab, Excel files,
  Exception Report, help page). The "Firm name" setting is now printed as "Prepared by".
- Supplier GSTIN: a GSTIN in the page header, or next to the CIN, is the supplier's.
  If the letterhead is a picture, the top of page 1 is read with OCR to find it.
  A GSTIN in the "Billing To", "Bill To", "Buyer", "Shipping To" or "Consignee" section
  is the recipient's. OCR mix-ups O/0, I/1, S/5 and B/8 are corrected.
- Supplier state comes ONLY from the first 2 digits of the supplier GSTIN.
- Place of supply, in this order: (a) the "Place of Supply" field; (b) the state in the
  "Shipping To" address, for goods; (c) the first 2 digits of the recipient GSTIN;
  (d) the state in the "Billing To" address.
- The review screen shows the supplier state, the place of supply and how each was found,
  and whether IGST or CGST + SGST is correct.
- If only the client's GSTIN is on a sale, the buyer is shown as "Not found - possibly
  unregistered (B2C)" (new warning GST-25).
- "Read file again" (review screen) and "Read all files again" (Invoices page) read saved
  files with the latest rules. Your own entries, review marks and history are kept, and
  every changed value is recorded in the history.
- Fixed: a month and year such as "NOVEMBER 2026" was read as an HSN code.

Phase 3
-------
- "5. Tally Export" page.
- Missing ledger names: the tool lists every ledger the vouchers need that is not in the
  mapping yet, with suggested names. Correct them once and they are saved to the client.
- Vouchers are checked before export: debit must equal credit. Invoices with errors,
  unclassified invoices and unbalanced vouchers are not exported (you can choose to
  include invoices with errors).
- When ITC Eligible is N, the tax is added to the purchase ledger instead of the input
  tax ledgers.
- Credit/debit notes: a credit note issued by the client is a Credit Note voucher (sales
  return); a credit note from a supplier is a Debit Note voucher (purchase return).
- Options: voucher type names, Tally company name (for XML), only reviewed invoices,
  repeat voucher details on every row.


WHERE YOUR DATA IS SAVED
------------------------
When you start the tool with "Start Tool.bat", everything is saved as files in the
"data" folder inside the tool folder:
  data\clients.json      client profiles and ledger mappings
  data\settings.json     firm name, your name, check settings, Tally options
  data\invoices\         one file per invoice (values, problems, review status, change history),
                         in a separate folder for each client
  data\files\            a copy of every uploaded invoice file (PDF / JPG / PNG)
- Clearing browser history or cookies does NOT delete this data.
- To back up: close the tool, then copy the whole "data" folder somewhere safe
  (a pen drive or another disk). To restore, put the copy back in the tool folder.
- To move the tool to a new computer: copy the whole "Invoice Manager" folder, data included.
- Do not edit or rename files inside "data" by hand.
- First start after this update: invoices that were saved earlier inside the browser are
  moved into the data folder automatically, and the tool tells you how many were moved.
  (If the tool opened on a different address, such as localhost:8766, last time, the old
  browser data may not be found. Your original invoice files are not affected; upload them
  again if needed.)
- If you double-click index.html instead of using Start Tool.bat, the tool cannot reach the
  data folder and keeps work inside the browser only. Always use Start Tool.bat.

ONEDRIVE NOTE: this tool folder is on your OneDrive Desktop, so OneDrive will copy the
"data" folder (client invoices included) to your Microsoft cloud account. If client
invoices must stay only on this computer, move the whole "Invoice Manager" folder to a
place outside OneDrive, for example C:\Invoice Manager, and start it from there.


ASSUMPTIONS ABOUT TALLY  -  PLEASE CHECK THESE ON YOUR TALLYPRIME
------------------------------------------------------------------
The voucher Excel file uses the "voucher in multiple rows" layout:
  - The first row of each voucher has the date, voucher type, number, party and the
    party's amount. The following rows (with no date) have the other ledgers.
  - Columns: Voucher Date | Voucher Type Name | Voucher Number | Reference No. |
    Reference Date | Party Name | Party GSTIN/UIN | GST Registration Type | Party State |
    Place of Supply | Ledger Name | Ledger Amount | Ledger Amount Dr/Cr | Narration
  - Sales: Voucher Number = invoice number. Purchases: Voucher Number is left blank
    (Tally numbers it); the supplier's invoice number and date are in Reference No. /
    Reference Date.
These column names were chosen to be clear. They may not match the names in Tally's sample
file "Sales Voucher with GST details" exactly. In TallyPrime you map each column once and
save the mapping template, so small name differences do not matter. If your Tally needs the
date and party on every row, turn on "Repeat date, voucher type and party on every row".

Please open Tally's sample file and tell me if the layout is different. I can change the
columns to match it exactly.

The vouchers are accounting vouchers (no stock items). GST is entered through the tax
ledgers. Tally may show some vouchers as "uncertain" in its GST reports until the
ledgers' GST details (GST applicability, tax type, rate) are set up. Check GSTR-1 and
GSTR-3B in Tally after the first import.


HOW TO START
------------
1. Unzip the folder. When replacing an older copy, keep its "data" folder.
2. Double-click "Start Tool.bat". Keep the black window open while you work.
3. If Windows shows "Windows protected your PC", click "More info" and then "Run anyway".


WHAT TO TEST
------------
1. Add the sample client: Sample Traders Pvt Ltd, GSTIN 27AABCS1234F1ZR, FY 2025-26.
   Type your name under Firm settings.
2. Under "Ledger mapping for Tally", click "Fill standard tax ledgers", change any names to
   match your Tally, and click "Save mapping".
3. Upload the 5 sample files.
4. Go to "5. Tally Export". Three party ledgers are missing: check the suggested names
   and click "Save these ledger names".
5. Expected: 1 sales voucher, 2 purchase vouchers, 2 not exported (the two faulty invoices).
   Look at the preview. Every voucher should balance.
6. Download all files. In a TEST copy of a Tally company:
   a. Import the ledger masters (Alt+O > Import > Masters).
   b. Import the sales vouchers, then the purchase vouchers (Alt+O > Import > Transactions).
   c. Or import the XML file instead.
   Follow the guide on the "How to use" page.
7. Download the exception report and check that it lists the two faulty invoices and the
   blocked-credit warning.
8. Fix invoice 5 on the review screen (move the IGST to CGST + SGST). Check that it then
   appears in the sales voucher file.
9. Most important: run one real client month from upload to Tally import, and compare the
   Tally registers with the tool's registers.


KNOWN LIMITS
------------
- Handwritten invoices and very poor scans cannot be read reliably.
- Unusual layouts may put the party name or line items in the wrong place.
- English only. One invoice per file. Only the first 10 pages of a PDF are read.
- The e-invoice QR signature and a GSTIN's live status are not checked (both need the internet).
- ITC Eligible is Y or N for the whole invoice. If only some items are blocked, adjust the
  voucher in Tally by hand.
- Reverse charge purchases are imported as billed. Make the RCM liability entry separately.
- Vouchers are accounting vouchers; stock items and quantities are not imported.
- The blocked-credit check looks for words and can miss items or give false warnings.
- Use the tool in one browser window at a time. Two windows open together can overwrite
  each other's changes.


PRIVACY
-------
The tool makes no internet connections, with ONE exception that you approved in writing
on 11-12-2026 and that is OFF until you switch it on (Settings > GST portal name check):
when you click "Check name on GST portal" and type the captcha, the helper sends only that
one GSTIN to services.gst.gov.in and brings back only the legal and trade name. No other
site can be reached and nothing else is sent; each check is written in the security log.
The local server accepts connections from this computer only, and only this tool's own page
can change the data folder. Invoices never leave the computer (but see the OneDrive note above).


FOLDER CONTENTS
---------------
index.html          the tool
Start Tool.bat      starts the tool (double-click this)
User Guide - One Page.html   printable one-page guide
server.ps1          small local web server used by Start Tool.bat (built-in Windows PowerShell);
                    it also saves your work into the data folder
data\               your saved work (created on first start; back this up)
app\                the tool's own code (validate.js: GST checks; tally.js: Tally export)
libs\               offline copies of the libraries (with licence files):
                    pdf.js 3.11.174, Tesseract.js 5.1.1 (+ core and English data),
                    jsQR 1.4.0, SheetJS 0.20.3
samples\            5 sample invoices (fictional names and GSTINs)
