# Gold Jewellery Billing System (KWD)

**AICA Level 2 Project**

**Author:** Huzefa Khoj Dakorwala 

**Batch:** AICA-L2-B130-Kuwait

An offline billing system for gold and jewellery shops. It calculates each bill from gold weight, karat rate, making charges and stone charges, prints an invoice, and keeps a searchable record of past bills. Amounts are in Kuwaiti Dinar, to 3 decimals (1 fils).

## The problem

A jewellery bill has several parts: net weight, a daily rate for each karat, making charges per gram, stone charges, old gold taken in exchange, discount and tax. Working these out by hand or in a loose spreadsheet leads to rounding differences, duplicate invoice numbers and lost records. This project handles them in one tool that needs no internet connection or server.

## Features

- Daily gold rates for 24K, 22K, 21K and 18K, saved automatically
- Any number of items per bill, with weight, rate, making and stone charges
- Old gold exchange, discount and optional VAT / tax
- Automatic invoice numbers, such as `INV-2026-001`
- Customer name, phone, Civil ID / passport and payment mode
- Printable A4 invoice with terms and signature lines
- Saved bills that can be searched, reopened, reprinted or deleted
- Export to Excel and CSV, plus JSON backup and restore

## How a bill is calculated

| Figure | Formula |
|---|---|
| Gold value | Net weight × rate per gram |
| Making charge | Net weight × making charge per gram |
| Line total | Gold value + making charge + stone / extra |
| Amount before tax | Sum of line totals − old gold exchange − discount (not below zero) |
| Tax | Amount before tax × tax % |
| **Net payable** | Amount before tax + tax |

Each gold value, making charge and tax amount is rounded half up to 3 decimals, and totals are added from the rounded figures, so the printed invoice always adds up.

### Worked example (the app's "Load Sample" bill)

| Item | Weight (g) | Rate | Making/g | Stone | Line total (KWD) |
|---|---:|---:|---:|---:|---:|
| 22K necklace set | 34.500 | 24.300 | 3.200 | 18.000 | 966.750 |
| 21K bangles | 18.250 | 23.200 | 2.500 | 0.000 | 469.025 |
| 24K gold bar | 10.000 | 26.500 | 0.800 | 0.000 | 273.000 |

Total 1,708.775 − old gold 120.000 − discount 15.000 = **net payable 1,573.775 KWD** (tax 0%).

## Controls

- Negative or invalid amounts are highlighted, and the bill cannot be saved until they are corrected.
- The app asks before replacing a saved bill that has the same invoice number.
- It warns when old gold and discount are more than the bill value.
- It asks before discarding unsaved changes or deleting bills.
- When a backup is restored, the more recently saved copy of a bill is kept.
- Changing the daily rate does not alter bills that are already saved.

## Project files

```text
Huzefa-Gold-Jewellery-Billing/
├── README.md
└── Output_Builds/
    ├── Gold_Jewellery_Billing.exe            Windows app, no installation needed
    ├── Gold_Jewellery_Billing_Offline.html   Single-file browser version
    ├── billing_app.py                        Python source code of the Windows app
    └── tests/test_billing_app.py             Automated tests
```

## How to run

**Windows app:** double-click `Gold_Jewellery_Billing.exe`. It is not digitally signed, so Windows may show a SmartScreen warning the first time.

**Browser version:** download `Gold_Jewellery_Billing_Offline.html` and double-click it.

**From source (Python 3):**

```powershell
py -m pip install openpyxl reportlab arabic-reshaper python-bidi
py Output_Builds/billing_app.py
```

`arabic-reshaper` and `python-bidi` are optional. They are used for Arabic text in PDF invoices.

## Quick start

1. Enter today's gold rates.
2. Click **Load Sample** to see a completed bill, or fill in the customer and item details.
3. Click **Save Bill**, or **Save & Print** for the invoice. The Windows app opens it as a PDF, and the browser version opens the print window.
4. Click **Saved Bills** to search, reopen, export or back up.

## Where data is stored

| Version | Location |
|---|---|
| Windows app and Python source | `%APPDATA%\GoldJewelleryBilling\billing.db` on the same PC |
| Browser version | The browser's local storage |

The two stores are separate. Use **Backup JSON** and **Restore JSON** to move bills between them. Bills are not uploaded anywhere.

## Technology

- **Windows app:** Python, Tkinter, SQLite, `Decimal` arithmetic, ReportLab (PDF), openpyxl (Excel), PyInstaller (packaging)
- **Browser version:** HTML, CSS and JavaScript in one file, with exact integer (`BigInt`) arithmetic

## Testing

During development, 51 automated tests passed. They covered calculations, rounding, invoice numbering, storage, exports, PDF invoices and the user interface. They also compared 5,000 random bills between the Python and browser versions, and the results were identical. A further 22 checks of the browser version passed in Microsoft Edge.

To run the automated tests:

```powershell
py -m pip install pytest pandas openpyxl reportlab pypdf arabic-reshaper python-bidi
cd Output_Builds
py -m pytest tests
```

The tests that compare the two versions also need Node.js, and are skipped without it.

## Limitations

- Each installation is for a single PC. There is no login or shared database.
- There is no wastage field. Wastage has to be included in the making or stone charge.
- Tax is calculated after deducting old gold and discount. Confirm the correct treatment for your country before charging tax.
- Backups are manual.

## Use of AI

This project was developed with the help of an AI coding assistant (Claude Code), which was used to review the original code, find and fix errors, build the Windows and browser versions, and write the tests.

## Note

The shop name, contact details and sample customer in the app are placeholders, not real records.
