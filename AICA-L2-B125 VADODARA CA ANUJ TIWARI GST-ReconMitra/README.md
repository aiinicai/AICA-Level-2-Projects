# GST ReconMitra: Offline Tally-to-GSTR-9 Reconciliation

An offline tool for Chartered Accountants. It compares one year of Tally books with GST portal data and prepares a working for GSTR-9 and GSTR-9C.

ICAI AICA Level 2 capstone project by CA Anuj.

## Objective
**The basic objective of GST ReconMitra is to identify, in detail, the differences between the books and GST portal data, in addition to assisting in preparing GSTR-9 and 9C. The tool only gives suggestions: what to do about each difference is for the professional to judge.**

## Contents
1. [Features](#features)
2. [Files in this folder](#files-in-this-folder)
3. [Install and run](#install-and-run)
4. [Input files](#input-files)
5. [How to use](#how-to-use)
6. [How differences are worked out](#how-differences-are-worked-out)
7. [Output](#output)
8. [Sample data and planted differences](#sample-data-and-planted-differences)
9. [Troubleshooting](#troubleshooting)
10. [Confidentiality and use of AI](#confidentiality-and-use-of-ai)
11. [Scope and limits](#scope-and-limits)

Step-by-step instructions with screenshots are in [the handbook](GST%20ReconMitra%20Handbook.pdf).

## Features
**Sales**
- Annual GSTR-1 against annual GSTR-3B, and month-wise when the month-wise GSTR-1 is given.
- Books against GSTR-3B, month by month.
- Turnover at three levels:
  1. Nature of supply, against GSTR-3B table 3.1.
  2. GSTR-9 Tables 4 and 5 (B2C, B2B, exports, SEZ, exempt, notes), against annual GSTR-1.
  3. Rate-wise, as per books.
- Credit and debit notes classified as sales or purchase from the ledger mapping.
- Capital asset sales passed through the Journal with output GST: B2B if the buyer has a GSTIN, otherwise B2C. Other journal sales are shown as reconciling items.
- Rate correction for invoices whose tax does not match one GST rate.
- Optional invoice-level check with filed GSTR-1 JSON.

**Input tax credit**
- Net ITC in GSTR-3B table 4C against books, month-wise.
- Book entries behind each month.
- Pending and reversal ledgers, and boxes for earlier-year and next-year credit.

**Annual return**
- GSTR-9 and 9C draft on screen and in Excel.
- Proposed payable and excess summary.
- Reverse charge entered by rate and checked against 3B.

**Review**
- Differences shown in red on screen and in Excel.
- Each discrepancy can be marked Open, Resolved or Accepted, with remarks.
- Ledger mapping can be changed and the run repeated.

## Files in this folder
| File | Purpose |
|---|---|
| `run.bat` | Starts the tool on Windows |
| `app.py` | Local server and screen results |
| `page.html` | Screen design |
| `sales_reco.py` | Sales reconciliation and its Excel |
| `itc_reco.py` | Input tax credit reconciliation and its Excel |
| `annual.py` | GSTR-9 / 9C draft |
| `tally_xml.py` | Reads Tally Day Book and Masters XML |
| `gstr1_json.py` | Invoice-level check with GSTR-1 JSON |
| `crossyear.py` | Earlier-year and next-year credit |
| `ainote.py` | Masks text before it is given to an AI assistant |
| `highlight.py` | Red highlighting of differences in Excel |
| `fill_values.py` | Fills formula results in Excel files |
| `bills8a.py` | Table 8A reader kept for a later version; not used on screen |
| `sample_data` | Made-up files for trying the tool, and screenshots |

## Install and run
You need Windows and Python 3.
1. Download the folder and extract it if it is a ZIP.
2. Install Python from python.org and tick **Add python.exe to PATH**.
3. Double-click `run.bat`. The first run needs the internet to install `openpyxl` and `pdfplumber`.
4. The tool opens in your browser. Keep the black window open; close it to stop the tool.

## Input files
| File | Source | Needed |
|---|---|---|
| Day Book XML, full year | Tally: Day Book, Alt+E, XML (Data Interchange) | Yes |
| Masters XML | Tally: Alt+E, Masters | Yes, with XML |
| Annual GSTR-3B (PDF) | GST portal: Annual Return, GSTR-9, Download GSTR-3B Summary | Yes |
| Annual GSTR-1 (PDF) | Same page, Download GSTR-1/IFF Summary | For sales |
| Month-wise GSTR-3B (Excel) | myGSTcafe | Yes |
| Month-wise GSTR-1 (Excel) | myGSTcafe | When GSTR-1 and 3B differ |
| GSTR-1 JSON, month by month | GST portal: Returns Dashboard, Prepare Offline | Optional |

Excel registers and ITC ledgers from Tally can be used in place of the XML.

The month-wise files I used come from myGSTcafe (mygstcafe.com, Pinnacle Finserv Advisors Private Limited), which imports the data from GSTN. Files from other software may need changes in the code.

## How to use
1. Keep **Day Book XML** selected and choose each file.
2. Click **Start sales reconciliation**.
3. Check every line of the ledger mapping, then **Confirm and generate**. A wrong category can still give matching totals.
4. Read the message at the top, then the red cells and the Discrepancies list.
5. Click **Next: input tax credit reconciliation**, check the ITC ledger roles and generate.
6. Open **GSTR-9 / 9C draft**, enter reverse charge and audited figures, and update the draft.
7. Download the Excel files, or take them from the `Output` folder.

## How differences are worked out
| Comparison | Working | Treated as agreeing |
|---|---|---|
| GSTR-1 and GSTR-3B | GSTR-1 less 3B, each tax head | Up to Rs 1 |
| Books and GSTR-3B | 3B less books less adjustments, month-wise | Up to Rs 1 |
| Input tax credit | 3B table 4C less books | Up to Rs 1 |
| Payable and excess | Each tax head separately, never set off | Up to Rs 10 |

The GSTR-9 draft takes sales from books. Tax declared is taken from GSTR-3B. Credit in books but not claimed is not added as a new claim. Credit claimed in excess of books is shown for reversal or payment.

## Output
- **Sales workbook:** Summary, Ledger_Mapping, GSTR1_vs_3B, GSTR1_Monthwise, 3B_vs_Books, Category_3B_vs_Books, Level2_GSTR1_vs_Books, Ratewise, Turnover, Adjustments, Books_Sales, Portal_3B, Review, Note_Check.
- **ITC workbook:** Summary, CrossYear_ITC, Monthwise, Month_Vouchers, Books_Entries, Pending_ITC, Ledger_Proof, Ledger_Mapping, Portal_3B, Review, Note_Check.
- **GSTR-9 / 9C workbook:** GSTR9, GSTR9C, Payable_Excess, RCM_Ratewise, Notes.

## Sample data and planted differences
All files in `sample_data` are made up: Demo Traders Private Limited, GSTIN 24AAAPD0000D1Z0, FY 2025-26. The portal files are simplified and marked DUMMY. See [the steps](sample_data/README.md).

The Day Book has 99 vouchers: 49 sales, 49 purchases and 1 credit note.

### 1. June sale reported in July's GSTR-3B
- **Planted:** S010, 10 June 2025, Sample Buyer Two: taxable 66,000; CGST and SGST 5,940 each.
- **Shows in:** month-wise comparisons for June and July. The year total agrees, so an annual comparison would miss it.
- **Follow-up:** confirm the timing error and work out interest for late payment.

### 2. October sale left out of GSTR-1
- **Planted:** S027, 15 October 2025, Sample Buyer Interstate: taxable 1,04,000; IGST 18,720.
- **Shows in:** annual GSTR-1 against 3B, October, level 2 B2B (4B), and the invoice count (books 36, GSTR-1 35).
- **Follow-up:** check whether it was reported later; keep it in GSTR-9.

### 3. September input credit not claimed
- **Planted:** books have CGST and SGST 11,250 each; GSTR-3B claimed 9,450 each. Difference 1,800 each.
- **Shows in:** net ITC for September and "ITC in books not claimed".
- **Follow-up:** find the missed bill. The general time limit for FY 2025-26 was 30 November 2026.

### Figures that should agree
| Figure | Amount (Rs) |
|---|---|
| Sales: books and GSTR-3B | Taxable 40,10,000; IGST 2,20,320; CGST and SGST 2,43,990 each |
| Annual GSTR-1 | Taxable 39,06,000; IGST 2,01,600; CGST and SGST 2,43,990 each |
| Export without payment of tax | 75,000 |
| Credit note CN001 | Taxable 10,000; CGST and SGST 900 each |
| Net ITC in GSTR-3B | IGST 1,10,160; CGST and SGST 1,38,600 each |
| Net ITC in books | IGST 1,10,160; CGST and SGST 1,40,400 each |

## Troubleshooting
| Problem | What to do |
|---|---|
| Python is not installed | Install it and tick Add python.exe to PATH |
| Add-ons fail to install | Connect to the internet and run `run.bat` again |
| Could not read one of the files | Check each file is in the right box |
| Request failed | Refresh the page, or run `run.bat` again |
| Takes long | A large XML can take about a minute a step |

## Confidentiality and use of AI
- The tool runs on your computer and sends nothing.
- **Ask AI (masked)** hides names, GSTINs, PANs, bill numbers, phone numbers and emails. Amounts and dates are not masked. Read the text before copying it.
- Reconciliation figures come from fixed rules, not an AI model.
- The tool was developed with the help of an AI assistant (Claude).
- No client data is included here. Do not upload the `Output` or `Saved mappings` folders.

## Scope and limits
- Covers outward supplies and input tax credit as per books against GSTR-1 and GSTR-3B.
- Outside scope: reverse charge working, identifying cross-year credit from supplier bills, and matching with GSTR-2B or Table 8A. Reverse charge and cross-year figures can be typed in.
- A capital asset sale is picked up from the Journal when its ledger is mapped as Sale of capital asset and output GST is charged. One booked in a Receipt voucher is not picked up; add it in the Adjustments sheet.
- Some GSTR-9 / 9C rows are left for the user.
- A working aid and draft only. The CA must confirm the mapping and check every result.
- The sales and net ITC comparisons were also tested on real client data, which is not included.
