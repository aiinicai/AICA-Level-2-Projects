# Troubleshooting

**Nothing is moved when I click START PROCESSING.**
Look at the Exception Centre: every file that was not moved is listed there with the reason. Common causes: the client
was not recognised (E001/E017 — check its GSTIN/PAN in the Client Master or wait until the client index has finished
building), *Only file automatically for clients marked Verified* is ticked, or automatic folder creation is turned off.

**"Another TJC SmartFiling instance is already processing this folder."**
Another computer or window is processing the same download folder. Wait for it to finish. If no one is processing,
delete the hidden file `.tjc_smartfiling.lock` in the download folder.

**Scanned PDFs / photos go to MANUAL CHECK with E006 "read with only NN% OCR confidence".**
OCR worked but the picture is too small or blurred to trust the invoice number and date (phone photos of a whole page
are often 720 × 1280 pixels). Ask for the PDF, or photograph closer / scan at 300 dpi. GSTINs are corrected
automatically with their check digit, but invoice numbers and dates cannot be checked that way.

**Scanned PDFs / photos always go to the Exception Centre with E006 "OCR engine missing".**
OCR is not installed. Diagnostics shows *Tesseract OCR: PROBLEM*. Install Tesseract for Windows (UB Mannheim build) for
the current user, or ask the administrator to rebuild the installer with OCR bundled (installer\README.md). For Hindi /
Gujarati, the `hin` / `guj` language files must be present (Diagnostics lists the installed languages).

**A client is never recognised.**
Open the client in the Client Master: is the GSTIN/PAN entered? If not, put its GST certificate or PAN card in its folder and click *Build client index now*, or add it by hand. For invoices, the client must appear in a
*Bill to / Buyer* or *Supplier* section. Check the evidence column in the Preview results.

**A client folder disappeared from the Client Master.**
It did not — records are never deleted. Set the status filter to *All*. If the folder was renamed, use
Reconciliation → *Confirm rename for selected…*.

**Documents go to the wrong sub-folder.**
The structure is learned from the sample folder in Settings. Make sure that folder contains a sub-folder for each kind
of document (e.g. `Purchase`, `Sales`, `Bank`) under the year/month folders, then save Settings again or use Folder
Structure Master → *Learn from sample folder…*. Individual templates can be edited there.

**The program closed during processing.**
Start it again. Unfinished moves are resolved automatically at start-up (a message tells you what happened). Diagnostics
→ *Recover unfinished operations* does the same on demand.

**The network drive was disconnected.**
Files stay in the download folder (E007/E012). Reconnect and run again. Reconciliation reports *Inaccessible path* but
keeps every client record.

**Setup window says it cannot install components.**
Check the internet connection and press Retry, or use the offline package (contains `wheels\`) or the Setup.exe.

**Restoring an older database.**
Settings → *Restore from backup…*. The current database is saved alongside as `smartfiling.before_restore_*.db`.

**Where are the logs?** Diagnostics → *Open log folder*. Logs do not contain GSTINs, PANs or account numbers.
