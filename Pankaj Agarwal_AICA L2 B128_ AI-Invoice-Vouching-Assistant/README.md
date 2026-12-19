# AI Invoice Vouching Assistant

**AICA Level 2 capstone project by CA Pankaj Agarwal**

A Windows desktop app that helps auditors vouch purchase invoices. It reads invoices in many layouts (digital PDF, scan or phone photo), compares them with the purchase register, and lists exceptions for the auditor to decide. It runs on the user's own computer. No API key is needed and no invoice data is uploaded.

![Dashboard](screenshots/dashboard.png)

## The problem

Vouching purchase invoices by hand is slow, and every supplier uses a different format. Edited PDFs, duplicate bills and wrong GST are easy to miss.

## What it does

- Reads the supplier, GSTIN, invoice number, date, item, HSN/SAC, taxable value, CGST, SGST, IGST and total
- Matches each invoice to the purchase register, or to an A/B/C value-based sample
- Flags amount, date, GSTIN and invoice number differences, missing invoices and invoices from the wrong period
- Checks GST arithmetic and whether CGST/SGST or IGST was expected
- Finds possible duplicates, such as `INV-001` booked again as `INV/1`, or the same bill under two vendor codes
- Compares the printed invoice with its signed e-invoice QR code to spot edited PDFs
- Reviews the ledger using the item description, for example a laptop booked to repairs
- Exports a PDF report and an Excel working paper with the auditor's decisions and remarks

## Where AI is used

| Job | Method |
|---|---|
| Reading scans and phone photos | OCR neural network (RapidOCR), after the photo is straightened |
| Ledger review | Text model (TF-IDF with logistic regression) trained on `ledger_training.csv` |

Matching, GST arithmetic, duplicate and QR checks use fixed rules, so each result can be explained.

**The auditor stays in control.** If the AI is unsure, it asks. Corrections are recorded with what the AI first read. The register and invoices are never changed.

| Phone photo | Straightened and read by the app |
|---|---|
| <img src="screenshots/phone_photo_original.jpg" width="260"> | <img src="screenshots/phone_photo_result.png" width="560"> |

## How to run (Windows)

1. Install 64-bit Python (3.11 to 3.14) from python.org.
2. Download this folder and double-click `RUN_ME.bat`. The first run installs the libraries and needs internet.
3. Click **Start vouching**. Sample data is already selected.

## Test results (dummy data only)

| Sample set | Planted errors caught | Extra flags | Fields read correctly |
|---|---|---|---|
| 50 standard invoices | 14 of 14 | 1 | 549 of 550 |
| 16 mixed formats, including 2 phone photos | 4 of 4 | 1 | 169 of 169 |

The reader was improved using these samples. On 8 layouts it had not seen before, it first read 74 of 86 fields. Run `python evaluate.py` to repeat the two tests in the table.

## Limits

- Tested only on dummy invoices and computer-made phone photos. Real invoices will give lower accuracy.
- Not built for handwritten bills. Photos must be JPG or PNG.
- The QR check uses a test key. Live use needs the official e-invoice public key.
- The GST type check assumes the place of supply is the client's state.
- Exceptions are matters for review, not findings of error or fraud.

## Files

| File | Purpose |
|---|---|
| `app.py` | Screens |
| `reader.py` | Reads invoices and photos |
| `engine.py` | Matching and checks |
| `report.py`, `pdf_report.py` | Excel and PDF output |
| `evaluate.py`, `answer_key/` | Accuracy test |
| `sample_data/`, `sample_data_mixed/` | Dummy registers and invoices |

All names, GSTINs and invoices in this project are invented. Built with AI assistance (Claude).
