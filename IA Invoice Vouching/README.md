# Invoice Vouching Tool v0.3

1. First time only: double-click `Install_First.bat` (installs openpyxl and msoffcrypto-tool from the official Python registry).
2. Daily: double-click `Run_Vouching_Tool.bat`. Keep the black window open; close it to exit.
3. First login of a new company: `admin` / `Admin@1234` (you must change it at once).

Screens: 1 Invoice (search, vendor, nature, ticks, GST portal results) · 2 Checks (PR/PO/GRN, match, documents, e-way, approval, TDS, RCM, GL, prepaid, freight, entertainment, benefit query, RGP, advance, evidence photos) · 3 Observations and follow-ups · 4 Manpower testing · 5 Follow-ups (RCM update, credit notes, advances) · 6 Register and coverage · 7 Reports (Excel report; you choose at export whether to password-protect it) · 8 Data (GL, vendor master, GL list, DoA, export/import) · 9 Admin (settings, lists, users, audit).

Close the tool before copying the folder. Work between laptops: Data > Export my vouching file / Import a vouching file.
Not included yet: scan / OCR mode; approval-level test needs the DoA upload; TDS rates and e-way limit in Admin must be confirmed by your senior.

## Scan assist (optional)
On screen 2, attach the invoice (PDF or photo) under "Photos and files", then press "Read text (scan assist)". Text PDFs work as installed. For photos and scanned PDFs install the free **Tesseract OCR** program (Windows installer from github.com/UB-Mannheim/tesseract/wiki, default folder); the tool finds it by itself or use Admin > Tesseract path. Result is a suggestion only; check it against the paper.

## Rules built in
- TDS: Income-tax Act 2025, section 393(1) table (Admin table, with single / yearly thresholds). Rates are as published in secondary sources: confirm against the Act before issuing a report.
- E-way bill: Rule 138 CGST: inter-state limit ₹50,000; within Maharashtra ₹1,00,000 (state notification, any goods); West Bengal ₹50,000 from 1-Jun-2026. Add other states in Admin.
- Approval level: tested only after the DoA is uploaded (Data screen). Sample files: `Sample DoA.xlsx`, `Sample GL Codes.xlsx`.
