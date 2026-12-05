# TJC SmartFiling — User Manual

TJC SmartFiling reads the documents in your common download folder, works out which client each one belongs to and
what it is, renames it and moves it into the right client folder. Anything it is not sure about stays where it is and
appears in the **Exception Centre**. Nothing leaves your computer.

## 1. First-time setup (a few minutes, once)

1. **Start the program.** Double-click the *TJC SmartFiling* desktop shortcut (or `Start_TJC_SmartFiling.bat`).
2. **Settings → Folders.** Choose:
   * *Common download folder*: where unsorted files arrive, for example `D:\Common Downloads`.
   * *Client master directory*: the folder that contains one folder per client, for example `D:\Office Data\Clients`.
   * *Sample folder structure (template)* — optional: one client folder that is already organised the way your office
     files documents, for example `D:\Office Data\Clients\ABC Limited` containing `2026-27\December\Purchase`.
     Leave it empty and the best organised client folder (the one with the most year/month and Purchase / Sales /
     Bank … folders) is picked from the client index automatically; the chosen folder then appears in this field.
   * *Report folder*: where Excel reports are saved (must be outside the download folder).
   The client index starts building the moment the client master directory is chosen (no Save click needed);
   click **Save settings** for the other folders. That is all the set-up needed.
3. **What happens automatically:**
   * The folder structure is learned from the sample folder: where purchase bills, sales bills, bank statements, GST
     returns, income-tax papers, KYC and so on go, and how years and months are written (`FY 2026-27`, `12 - December`…).
     **Folder Structure Master** shows the result ("Learned automatically from: …").
   * The client index is built: every client folder is added to the Client Master (folders such as `_Admin`,
     `Archive`, `Templates` are skipped), and each client's own GST certificate, PAN card, ITR acknowledgement and bank
     statements are read. When a document carries the client's own name, its GSTIN / PAN / bank account is recorded and
     the client is marked *Verified*. Identifiers found in documents that do **not** carry the client's name (a
     supplier's certificate kept in the client's folder, say) are only listed as *Suggested identifiers* for you to
     check. Progress is shown on the Dashboard and in Settings.
   * The index is refreshed every time the program starts and before every processing run, so new client folders are
     picked up without any action.
4. **Optional checks.** Client Master → *Build client index now* re-reads all clients. You can also add identifiers by
   hand or **Import Excel** (columns: Folder name, Legal name, Trade name, Alternative names, PAN, GSTIN, TAN, Address,
   Bank name, Bank account, Verified (Yes/No); several values in one cell separated with `;`).
5. **Test.** Put some documents in the download folder and click **PREVIEW DOCUMENTS**. Nothing is moved. Check client,
   type, date, filename and destination for each file, then use **START PROCESSING**.

The document type is always recognised automatically — there is nothing to choose or switch on per type. Missing
destination folders (for example a new month) are created automatically following the learned structure; this can be
turned off in Settings. *Only file automatically for clients marked Verified* is off by default and can be ticked for
extra caution.

## 2. Daily routine

**Open the program → START PROCESSING → look at the summary → open the Exception Centre.**

Processing automatically, in this order:

1. reconciles client folders and reads every file (scanned PDFs and photos with OCR);
2. **renames** every file that can be filed, inside the download folder;
3. **moves** the renamed files into the client folders (folders are created following your structure);
4. puts the rest aside, unchanged:
   * identical copies of a file → `DUPLICATE` folder inside the download folder;
   * files that need a person (client not recognised, unclear scan, missing date, anything not 100 % certain) →
     `MANUAL CHECK` folder inside the common download folder. Nothing is ever put in a client folder unless the
     program is certain of the client, the document type, the date/period and the name.
     Files in MANUAL CHECK get an ordinary name read from the document (e.g.
     `Invoice_2026-11-12_KESHMA_CREATIONS_PVT_LTD.jpeg`), built only from values read with confidence. When no
     reliable name can be made (unknown type, unreadable photo) the file keeps its original name.
   * **Bank statements** belong to the *main* account holder (joint holders and nominees are ignored). A statement
     covering several months is filed under the month that holds most of its entries (e.g. 1 May – 7 June with most
     entries in May → May). If no month clearly has most of the entries (at least 60 %), it goes to MANUAL CHECK.
5. saves an Excel report (**OPEN LAST REPORT** on the Dashboard).

**TJC SmartFiling never deletes anything.** Files are only renamed and moved. When a move goes to another drive,
the original is kept in a `TJC KEPT FILES` folder beside it after the copy is verified; you can clear that folder
yourself when you are satisfied.

Files that are still downloading, locked by another program or of an unsupported type stay where they are.
Everything is journaled: **Processing History → Undo** brings a file back to the download folder under its original
name.

**Folder monitoring** (Document Processing screen) processes new files on its own while the program is open. A file is
only touched after it has stopped changing (download finished). Pause or stop at any time.

## 3. Exception Centre

Every unresolved document is listed with the reason, where it is now (download folder, `DUPLICATE` or `MANUAL CHECK`) and a suggested action. Select one to see a preview, then correct
what is wrong — client, date, financial year, filename or destination — and click **Reprocess**. The document type is
never chosen by hand: it is shown as recognised. For an invoice, choosing the client decides purchase or sales (the
client is the buyer → purchase; the supplier → sales). A document whose type could not be recognised (E002) is never filed automatically,
but its client is still identified from the client index and the client, a destination folder inside that client's
folder (an *Others* folder if your structure has one, otherwise `Unsorted\Other Documents`) and the filename are filled
in for you: check them and click **Reprocess**. Optional: *remember this
name as an alternative name* (the client will be recognised by it next time).

| Code | Meaning | What to do |
|---|---|---|
| E001 | Client not identified | Choose the client; add its GSTIN/PAN/name in the Client Master |
| E002 | Document type not identified | Client and folder are proposed from the client index: check and Reprocess |
| E003 | Date unavailable | Tick *Set document date* and enter it |
| E004 | Several clients matched / both parties are clients | Choose the client that owns this copy |
| E005 | Password-protected | **Enter password…** (kept in memory only) |
| E006 | OCR failure / unclear scan | The scan was read with low confidence (below 75 %): check client, invoice number and date, then Reprocess |
| E007 | Destination folder missing | Only when automatic folder creation is turned off: create it or turn it on |
| E008 | Duplicate | Same file already filed, or same invoice number/party/date already filed. Delete or keep it yourself |
| E009/E010/E012 | File problems | Close programs using the file and retry |
| E011 | Unsupported format | Convert (e.g. `.doc` → PDF) |
| E013 | No folder template | Add one in the Folder Structure Master |
| E014 | Still downloading | Picked up next time |
| E015 | Several documents in one PDF | Split the PDF manually |
| E016 | Statement covers several months | Enter the date, or change the policy in Settings |
| E017 | Recognition score too low (or client not verified when *verified only* is ticked) | Choose the client |

## 4. Purchase or sales?

The same invoice is a purchase for the buyer and a sale for the supplier. SmartFiling reads the *Bill to / Buyer /
Supplier* sections. If your client is the buyer it is filed as a Purchase invoice of that client; if your client is the
supplier, as a Sales invoice. If both parties are your clients, or both GSTINs belong to the same client (branch
transfer), it goes to the Exception Centre so you decide.

## 5. Undo

* **Dashboard → UNDO LAST BATCH** moves every file of the last batch back to the download folder under its original name.
* **Processing History** → select rows → **Undo selected file(s)** or **Undo whole batch**.
A file that was changed after filing is not moved back. Nothing is ever overwritten; if the original name is taken, the
file comes back as `name_restored.pdf`.

## 6. History, reports and backups

* **Processing History** searches every document ever processed (client, filename, type, dates, batch, status) and exports to Excel.
* **Reports** lists every batch report.
* The database is backed up automatically each time the program starts (Settings → Database backup).
