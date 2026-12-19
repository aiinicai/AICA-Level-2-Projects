# ExpClaim: local expense tracker and reimbursement claim app

ExpClaim runs entirely on your own computer: a Python (Flask) backend, a SQLite database and a browser interface on `http://127.0.0.1:8765`. It makes no cloud storage or external network calls.

## 0. Quickest start (Windows): double-click

| File | Opens |
|---|---|
| `Start-Demo-Ready.bat` | AICA demo, all data loaded and reviewed (ABC & Associates, November 2026) |
| `Start-Demo-Start.bat` | AICA demo with masters only, for importing documents live |
| `Start-ExpClaim.bat` | Your own data (default folder in your user profile) |

Requires Python and Tesseract installed once (section 1). The first double-click installs the libraries. The demo launchers work on a copy (`demo-aica\work-ready`, `demo-aica\work-start`), so the original demo data is never changed; delete the copy to start the demo afresh. App password for the demo: `Demo@12345`. On macOS/Linux: `./start.sh ready`, `./start.sh start` or `./start.sh own`.

## 1. Installation on your computer

The app needs two things: (a) Python with the libraries in `requirements.txt`; (b) the Tesseract program, which reads UPI screenshots. Install once, in this order.

### 1.1 Windows 10/11

| Step | Action |
|---|---|
| 1 | Install Python 3.12 or later from python.org (Downloads, Windows installer, 64-bit). On the first installer screen tick **Add python.exe to PATH**. |
| 2 | Install Tesseract: download the 64-bit installer from the UB Mannheim page (github.com/UB-Mannheim/tesseract/wiki) and run it with the default folder `C:\Program Files\Tesseract-OCR`. The app finds it there automatically. |
| 3 | Unzip the latest zip (for example `expense-claim-v1.2.zip`), for example to `D:\ExpClaim\expense-claim`. |
| 4 | Open **Command Prompt** in that folder and run the commands below. |

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
python -m expclaim --data D:\ExpClaimData
```

If Tesseract is installed in another folder, set its full path once: `setx EXPCLAIM_TESSERACT "E:\Tools\Tesseract-OCR\tesseract.exe"`, then open a new Command Prompt.

### 1.2 macOS

```bash
brew install python tesseract          # Homebrew from brew.sh
cd expense-claim
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m expclaim
```

### 1.3 Linux (Ubuntu/Debian)

```bash
sudo apt install python3-venv tesseract-ocr
cd expense-claim
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m expclaim
```

### 1.4 Checks

| Check | Expected result |
|---|---|
| `python -m pytest -q` | All tests pass. The OCR test is skipped only if Tesseract was not found. |
| UPI screenshots screen | Shows "OCR: available (Tesseract)". |
| Each later start | Activate `.venv`, then run `python -m expclaim`. |

OCR accuracy varies with screenshot quality. Check the values read on the UPI screenshots screen before relying on them; typed values override OCR.

## 2. Running

```bash
python -m expclaim                      # opens the browser; data in ~/ExpClaimData
python -m expclaim --data D:\ExpClaimData --port 8765
```

On first run you set the app password (at least 10 characters). The app stores it only as a salted PBKDF2-SHA256 hash (600,000 iterations).

To try the app with sample data (November 2026, fictitious names):

```bash
python -m expclaim.sample --data ./demo-data
python -m expclaim --data ./demo-data          # password: demo1234
```

## 3. AICA Level 2 demo pack (ABC & Associates)

Fictitious data for November 2026: firm ABC & Associates, Chartered Accountants; clients XYZ Pvt Ltd (Nashik) and PQR Ltd (Mumbai). Every document is marked SAMPLE. The backlog section is switched off in both demo folders (Settings and backup, Display, "Show backlog").

| Folder in `demo-aica/` | Contents |
|---|---|
| `documents/1_bank_statement` | Bank statement, 10 lines (5 business, 5 personal): PDF with password `ABC2026`, and the same in Excel |
| `documents/2_credit_card_statement` | Card statement dated 30-11-2026 (period 31-10-2026 to 30-11-2026): 3 business, 3 personal, 1 payment of the previous bill. PDF with password `DEMO4321`, and Excel |
| `documents/3_upi_screenshots` | 5 UPI screenshots (4 business, 1 personal) |
| `documents/4_fastag_statement` | FASTag statement (PDF and CSV): 1 recharge, 4 tolls |
| `documents/5_supporting_invoices` | 8 documents: tax invoices in Rule 46 CGST Rules format (6), fuel cash memo, ROC fee acknowledgement. Each reconciles to its statement line to the paisa |
| `data-ready` | Bank, FASTag and UPI lines imported, tagged and confirmed. **Credit card lines imported but PENDING REVIEW** for tagging on camera |
| `data-start` | Masters only (firm, clients, bank, card, FASTag, categories) for importing live |

App password for both data folders: `Demo@12345`. Use `Start-Demo-Ready.bat` / `Start-Demo-Start.bat`: they work on a copy, so the originals stay unchanged.

### 3.0 Suggested tagging of the credit card lines (on camera)

| Date | Line | Amount (Rs) | Firm/Personal | Category | Client | GST (Rs) and invoice | Result |
|---|---|---|---|---|---|---|---|
| 07-11 | Spice Tree Restaurant | 1,840.00 | Personal | Food and Beverages | - | - | Personal report |
| 09-11 | Ledgerly Software | 5,900.00 | Firm | Software and Subscriptions | - | 900.00 IGST, firm GSTIN; attach invoice 06 | ITC |
| 14-11 | Metro Cabs | 1,180.00 | Firm | Rent-a-cab / Taxi | PQR Ltd, recharge | 56.20, firm GSTIN; attach invoice 07 | BLOCKED s.17(5)(b)(i) |
| 16-11 | Online Mart Electronics | 2,999.00 | Personal | Shopping | - | - | Personal report |
| 21-11 | Tax Forum Pune LLP | 2,360.00 | Firm | Professional Development | - | 360.00, firm GSTIN; attach invoice 08 | ITC |
| 27-11 | City Health Diagnostics | 1,500.00 | Personal | Medical | - | - | Personal report |

The payment received on 31-10-2026 (Rs 6,250.00) is a transfer dated in October; it is pending in October and does not enter any claim.

### 3.0.1 Suggested video sequence (month 2026-11)

| No. | Screen | Show |
|---|---|---|
| 1 | Firm, Masters | ABC & Associates with GSTIN; clients XYZ Pvt Ltd and PQR Ltd; bank account masked; card shows last four digits only |
| 2 | Dashboard | Card statement for November "received"; 6 lines pending review |
| 3 | Review, line screen | Tag the 6 card lines as in 3.0; attach invoices 06 to 08; show BLOCKED (cab), ITC (software, seminar) |
| 4 | Claims and lock | Generate CLM-2026-11 |
| 5 | Report log | Open the claim pack: summary, schedule, stamped annexure with bookmarks, exceptions |
| 6 | Report Engine | Three tiles: XYZ Pvt Ltd and PQR Ltd recharge reports; Firm expenses report (Recoverable from Client Rs 5,705.00; Firm Admin Expenses Rs 11,480.00); personal expenses |
| 7 | Claims and lock | Lock November (type LOCK 2026-11) |

Optional with `data-start`: import the bank PDF (password `ABC2026`), the card PDF (password `DEMO4321`), the FASTag PDF and the 5 UPI screenshots; re-import the bank Excel to show 10 duplicates skipped.

### 3.0.2 Expected figures

| Figure | Claim before card review | Claim after card review as in 3.0 |
|---|---|---|
| Lines | 9 | 12 |
| Total claimed (Rs) | 7,745.00 | 17,185.00 |
| Firm cost (Rs) | 3,220.00 | 11,480.00 |
| Client-rechargeable (Rs) | 4,525.00 (XYZ 3,570.00; PQR 955.00) | 5,705.00 (XYZ 3,570.00; PQR 2,135.00) |
| GST highlighted as potential ITC (Rs) | 360.00 | 1,620.00 |
| Personal expenses (Rs) | 8,988.60 | 15,327.60 |
| Firm expenses report: Recoverable from Client / Firm Admin Expenses (Rs) | 4,525.00 / 3,220.00 | 5,705.00 / 11,480.00 |

If the claim is generated before the card lines are reviewed, the card lines go into addendum CLM-2026-11-A1 (Rs 9,440.00).

### 3.1 If the data does not appear

| Symptom | Cause | Remedy |
|---|---|---|
| App asks to set a new password | The app opened an empty data folder, not the demo folder | Use `Start-Demo-Ready.bat`, or `python -m expclaim --data demo-aica\data-ready` from the `expense-claim` folder |
| Logged in but 0 lines | A month without data is selected | From v1.4 the app opens on the latest month with data, and the dashboard lists the months that have data. Select 2026-11 in the month selector |
| "No ExpClaim database in ..." at start | The `--data` folder name or the current folder is wrong | Correct the path. (Before v1.4 a wrong path silently created a new empty folder) |

The startup message names the data folder, the firm and the number of lines loaded. Check it first.

## 4. Tests

```bash
python -m pytest -q
```

## 5. Monthly workflow

| Step | Screen | What happens |
|---|---|---|
| 1 | Firm, Masters | Enter the firm, claimant, payout account, banks, cards (last four digits only), UPI IDs, FASTag, clients and categories. |
| 2 | Month selector (header) | Every list, review and report works on the selected month. |
| 3 | Import | Upload bank, card or FASTag statements (PDF/XLSX/CSV), any period, overlaps allowed. The app skips duplicates. You type a PDF password at upload; it is never stored. |
| 4 | UPI screenshots | Upload screenshots. When the UPI reference and amount match a bank line, the screenshot is attached to that line as support. |
| 5 | Dashboard | Shows which card statements covering the month are still missing, using each card's statement day. |
| 6 | Review | Confirm every line. Suggested tags learned from earlier lines are pre-filled. Enter the GST details and attach receipts. |
| 7 | Claims and lock | Generate the claim pack (CLM-YYYY-MM). Later lines go into addenda (-A1, -A2). Lock the month when it is final: claims and addenda are then blocked. |
| 8 | Report Engine, Report log | Three reports, all allowed even for locked months: (a) client-wise recharge report; (b) Firm expenses report for a period, in two sections, "Recoverable from Client" (Firm lines marked rechargeable to a client, subtotalled by client) and "Firm Admin Expenses" (all other Firm lines, subtotalled by category), claimed or not, with the claim number shown, followed by every supporting document (UPI screenshot, invoice) stamped A-1, B-1 ... and bookmarked by section; (c) personal expense report. Every generated file is logged with a link to open it. |
| 9 | Settings and backup | Choose a second local folder and back up the data. |

## 6. Data folder

```
ExpClaimData/
  expclaim.sqlite3          database (not encrypted at this stage)
  files/YYYY/MM/<sha256>.ext receipts, screenshots, statements: unchanged, named by content hash
  reports/YYYY-MM/          claim packs (PDF) and schedules (Excel)
  reports/clients/          client-wise reports
  reports/firm/             firm expenses reports
  .session_key              random session-signing key (excluded from backups)
```

## 7. Limitations

1. PDF statements: the app reads text-based PDFs that contain tables, and falls back to "date ... amount Dr/Cr" text lines. Scanned PDFs and unusual layouts need an Excel or CSV export from net-banking. Legacy `.xls` must be re-saved as `.xlsx`.
2. Card-payment and FASTag-recharge detection uses narration keywords (`expclaim/importers/service.py`). Lines it misclassifies can be corrected on the line screen (Kind).
3. The database and files are not encrypted (as specified). Protect the computer account and the backup drive.
4. OCR often misreads the Rupee sign, either dropping it or reading it as a digit (Rs 295.00 read as 4295.00). The app reads a bare amount line, and it corrects a leading misread digit only when the 12-digit UPI reference matches a bank line exactly; each such correction shows a "Please verify" note on the UPI screenshots screen.
5. The ITC highlight marks potential credit only. It does not check GSTR-2B or the section 16(2) conditions.

See `docs/DESIGN.md` for the design and data model.
