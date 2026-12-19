# Invoice Management Tools — SHAHSOL Sales & Purchase Invoice Manager (v6.5)

**Author:** Jagdish Solanki · AICA Level 2 project

An offline tool for Chartered Accountants and accounts teams. It reads clients' sales and purchase invoices (PDF, scans, photos or Excel), checks them against GST rules, lets a person review and correct them, and sends them to TallyPrime.

**Fully offline.** No invoice data leaves the computer, and all saved data is encrypted with the user's password.

## Demo video

▶ **[Watch the demo (14 minutes)](Demo%20Video.mp4)**: uploading bills, GST checks, the review screen, supplier formats, Excel upload, and one-click ledgers and posting in TallyPrime. All data in the video is made up. The screen appears after about 20 seconds.

## What it does

| Area | Features |
|---|---|
| Upload | Many PDFs / scans / photos at once; e-invoice QR code first, then PDF text, then OCR; handwriting reader for handwritten bills; or **upload invoices from an Excel template** (Sales / Purchase) |
| GST checks | 37+ checks in plain English: GSTIN check digit, valid GST rates (old and new from 22-09-2025), IGST vs CGST/SGST, totals, amount in words, duplicates, Section 17(5), RCM, unregistered suppliers, fixed assets, TDS |
| Review | Invoice picture beside editable fields, confidence marks, full change history (audit trail), verify → finalise |
| Formats | Learns each supplier's bill layout once ("teach format") and applies it to all their bills |
| Outputs | Sales and Purchase Registers, exception report, Tally voucher Excel, Tally XML |
| Tally | One click: reads the ledger list from TallyPrime, uses existing ledgers, highlights possible duplicates, creates missing ledgers in the right group, and sends vouchers to TallyPrime on the same PC (localhost only) |
| Security | Password + recovery key, AES-GCM encryption, auto-lock, encrypted backups, security log, strict "no internet" page rule |

## How to run (Windows)

1. Download this folder.
2. Double-click **`Start Tool.bat`**. It starts a small helper (`server.ps1`, built-in Windows PowerShell) that listens only on this computer (`localhost`). The browser opens the tool.
3. Set a password (at least 12 characters) and save the recovery key.
4. Open the **How to use** tab, or `User Guide - One Page.html`.

Nothing needs to be installed. Client data is stored in `C:\InvoiceManagerData` (encrypted), never in this folder.

**Try it:** the `samples` folder has made-up invoices, including two with deliberate GST mistakes. Every name and GSTIN in this folder is made up.

## Folder contents

```
index.html, app/        the tool (HTML, JavaScript, CSS)
server.ps1, Start Tool.bat   local helper (localhost only)
libs/                   third-party libraries, bundled for offline use
samples/                made-up test invoices
templates/              Excel template for importing clients
README.txt              full change history (versions 1 to 6.5)
Demo Video.mp4          14-minute demo of the tool
INSTALLED_COMPONENTS.txt  list of every third-party component
```

## Third-party components

All of these are bundled unchanged, under their own licences:

| Component | Version | Licence |
|---|---|---|
| PDF.js (Mozilla) | 3.11.174 | Apache-2.0 |
| Tesseract.js / tesseract.js-core | 5.1.1 | Apache-2.0 |
| Tesseract English data (tessdata_best) | 4.0.0 | Apache-2.0 |
| jsQR | 1.4.0 | Apache-2.0 |
| SheetJS Community Edition | 0.20.3 | Apache-2.0 |
| Transformers.js (Hugging Face) | 4.3.2 | Apache-2.0 |
| ONNX Runtime Web (Microsoft) | 1.31.0-dev | MIT, © Microsoft Corporation |
| TrOCR-small-handwritten (Microsoft; ONNX by Xenova) | quantized | MIT, © Microsoft Corporation |

## Note

The tool helps with checking invoices. A qualified person must still review the results before filing returns or posting entries.
