# MyBusiness — Payments Tracker

**AICA Level 2 Capstone Project | Manu Chacko**

## In one line

An offline business-accounts app for Windows that reads payment letters (typed PDFs, phone photos and scans), records the payments in the books, and produces the ledger, trial balance and financial statements. It runs entirely in the browser on your own PC.

## The problem

Payment letters reach the accounts team as typed PDFs, phone photos and scanned copies. Each one had to be read by hand, typed into the accounting records, matched to a bill and later reconciled with the bank statement. The work was slow, error-prone and hard to trace back to the source document.

## The solution

MyBusiness reads each letter (PDF text extraction, plus OCR for photos and scans), detects the details (reference, date, debit account, currency, amount, payee, beneficiary bank, IBAN, invoice and purpose), suggests a category, and posts it to the ledger when you click **Record in books**.

| Module | What it does |
|---|---|
| Payment letters | Capture PDF / photo / scan, read the text, detect details, record in books |
| Payments & bills | Accounts payable, mark paid, record payment |
| Receipts & receivables | Invoices, receipts, receipt vouchers |
| Bank | Bank statement lines, match / unmatch, bank reconciliation statement |
| Payroll | Employees, salaries, leave accrual, end-of-service and final settlement (Kuwait Labour Law defaults) |
| Loans | Loan register, EMI schedule, accrued interest (actual/365) |
| Fixed assets | Capitalise, depreciate, dispose |
| Ledger & reports | Chart of accounts, ledger, trial balance and financial statements, multi-currency closing rates |
| Export | Excel (.xlsx), CSV, PDF and PowerPoint (.pptx) |

## Data confidentiality

- Runs offline. `MyBusiness-Server.ps1` serves the folder to **this PC only** (`http://localhost:47615`). Nothing is reachable from other computers or the internet.
- OCR (Tesseract) and PDF reading (PDF.js) are bundled in `lib/`, so no file is sent to any online service.
- The built-in sample demo data is **synthetic**. No real company, bank account or person is identifiable.

## How AI was used

I wrote the requirements and accounting rules in plain language. Claude, an AI coding agent, generated, tested and revised the code over several iterations. I validated the outputs against test letters and the books.

**My role:** problem definition, accounting rules, ledger mapping, validation.
**AI's role:** writing and debugging the code.

## Folder guide

| Item | Contents |
|---|---|
| `Start MyBusiness.bat` | Double-click to start the app and open it in your browser |
| `MyBusiness-Server.ps1` | Local web server (this PC only) |
| `index.html` | The app |
| `manifest.webmanifest`, `sw.js`, `icons/` | Lets the browser install MyBusiness as an app that opens offline |
| `lib/` | PDF.js and Tesseract OCR with the English language data (see `THIRD-PARTY-NOTICES.txt`) |

## Run it

1. Download or clone this folder to a Windows PC.
2. Double-click **`Start MyBusiness.bat`**. Your browser opens at `http://localhost:47615`.
3. The first time, click **Install app** at the top to install MyBusiness as an app.
4. To try it out, click **Load sample demo data**.

## Future scope

- Read payment letters straight from email.
- Bank statement import in more bank formats.
- Arabic OCR for bilingual letters.

## Declaration

This is my own work, built with the help of an AI coding agent as described above. All data in this submission is synthetic.
