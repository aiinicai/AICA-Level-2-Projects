# TJC SmartFiling — READ ME

TJC SmartFiling is an offline Windows program for the office. It reads the documents that arrive in the common
download folder (PDFs, scans, WhatsApp photos, Excel, Word, CSV, text), works out which client and which kind of
document each one is, renames it and files it into the right client folder.

Everything runs on this computer. No internet, no online AI, nothing about clients is sent anywhere.


## 1. What is in this folder

| Folder | What it is |
|---|---|
| `TJC_SmartFiling` | The program itself (start it from here, see section 2). |
| `Client` | Client master directory: one folder per client (e.g. `SHREE RANG JEWELLERS`). Filed documents end up here. |
| `Sample Common download folder` | Common download folder: put new documents here. |
| `Sample client folder template` | Sample folder structure. The program learns your folder layout from it (year, months, quarters, `01 ACCOUNTS`, `SALES`, `BANK STATEMENT` …). |
| `Report` | Excel reports of processing runs. |

Inside the download folder the program creates:

* `MANUAL CHECK` — documents it is **not 100 % sure** about. Check these yourself.
* `DUPLICATE` — exact copies of documents already processed.

Neither folder is ever created inside a client folder.


## 2. How to start

Double-click **`TJC_SmartFiling\Start_TJC_SmartFiling.bat`**.

The first start sets everything up automatically (takes a few minutes). After that it opens in seconds.

OCR (reading scans and photos) uses Tesseract, which is already installed on this computer
(`C:\Program Files\Tesseract-OCR`), with English, Hindi and Gujarati language data.


## 3. First-time setup (once)

Open **Settings** and choose:

1. **Common download folder** → `Sample Common download folder`
2. **Client master directory** → `Client`
   The client index is built automatically as soon as you choose it. Nothing to fill in by hand.
3. **Sample folder structure (template)** → `Sample client folder template`
   The folder structure is learned at once.
4. **Reports folder** → `Report` (optional)

Save. That is all.


## 4. Daily use

1. Put the new documents in the common download folder.
2. Click **Automatic** (or **Preview** first to see what would happen without changing anything).
3. The program then:
   1. reads every document (OCR for scans and photos);
   2. **renames** all the files it is sure about;
   3. **moves** them into the client's folder, e.g.
      `Client\SHREE RANG JEWELLERS\2026-27\01 ACCOUNTS\08 NOVEMBER\SALES\Sales_2026-11-15_HEENA_PATEL_Inv00192.pdf`;
   4. puts everything else in `MANUAL CHECK` or `DUPLICATE`;
   5. saves an Excel report.
4. Open **Exception Centre** to see why each file in MANUAL CHECK was not filed, correct it and file it with one click.

**Monitor** mode does the same automatically whenever a new file arrives.


## 5. Rules the program follows

* **Only files it is 100 % sure about go into a client folder.** It must be sure of the client (GSTIN, PAN, bank
  account or exact name, with no other client looking similar), the document type, the date or period and the name.
  Anything doubtful goes to `MANUAL CHECK` in the download folder.
* **Purchase or sales** is decided from whether the client is the seller or the buyer on the invoice.
* **Bank statements** belong to the **main account holder** (joint holders are ignored). A statement covering
  several months is filed under the month with the most entries — e.g. 1 May to 7 June with most entries in May →
  May. If no month clearly has most of the entries, it goes to MANUAL CHECK.
  Name example: `BOB_026_2026-05.pdf` (bank, last digits of the account, month).
* **Files in MANUAL CHECK get a normal name** read from the document, e.g.
  `Invoice_2026-10-31_PARSHWANATH_TEX_PARTS_Inv6515.pdf`. Only values read with confidence are used. If no reliable
  name can be made, the file keeps its original name.
* **Duplicates** (identical files) go to `DUPLICATE`.
* **Nothing is ever deleted.** Files are only renamed and moved, and existing files are never overwritten. When a
  file is moved to a different drive, the original is kept in a `TJC KEPT FILES` folder next to it.
* Full Aadhaar or bank account numbers are never put in filenames or logs.


## 6. Undo

Every rename and move is recorded. **Processing History → Undo** puts a file (or a whole run) back in the download
folder under its original name.


## 7. If something goes wrong

| Problem | What to do |
|---|---|
| A document was not filed | Open **Exception Centre**: it shows the reason. Correct and click **Reprocess**. |
| Wrong folder structure | Settings → choose `Sample client folder template` again. |
| New client | Just create the client's folder inside `Client`. The index updates automatically. |
| Files in MANUAL CHECK are not picked up again | Correct, intentionally. Move a file back into the download folder to process it again. |
| Program changed but behaves as before | Close it completely and start it again. |

More detail:

* User manual — `TJC_SmartFiling\documentation\USER_MANUAL.md`
* Troubleshooting — `TJC_SmartFiling\documentation\TROUBLESHOOTING.md`
* Technical documentation — `TJC_SmartFiling\documentation\TECHNICAL.md`
* Changes — `TJC_SmartFiling\CHANGELOG.md`

Program data (database, settings, logs, backups) is stored in `%LOCALAPPDATA%\TJC SmartFiling`.

Version 0.3.1 — December 2026
