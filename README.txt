ManpowerIQ 360 - setup
1. Install Python 3.10+ on ONE office PC (tick "Add to PATH").
2. Put app.py, requirements.txt and run_server.bat in one folder. Double-click run_server.bat.
3. Staff open  http://<that-PC-name-or-IP>:8501  in a browser on the office network.
4. First open: create the Admin account, then add users under Admin > Users.
5. Allow port 8501 in Windows Firewall (private network only). Keep the PC on during office hours.
6. Data lives in the audit360_data folder next to app.py (database, documents, daily backups). Copy it off the PC regularly.
7. OCR of scanned attendance needs the Tesseract program installed on that PC; everything else works without it.
8. Compliance Master: statutory defaults are for Haryana as on 6 Dec 2026. Verify each rate before relying on it.

v1.2 - what is new
- Fixed: error "'map' object has no attribute 'lower'" when uploading the vendor list.
- New tab "Recovery & Final Report" (Audit Workspace): payable as per audit vs actually paid (bank or vendor wage sheet),
  employee-wise short paid and excess paid (positive figures only), PF short deposit, excess billing and the total amount
  to be recovered / withheld from the vendor. Corrected wage sheet included.
- Downloads: recovery workbook (Excel) and a Word verification report (single vendor or all vendors of the client),
  written in the style of the Bill Verification Report. Fill FRN, signatory, UDIN under Admin > Settings.
To upgrade: stop the server, replace app.py, run run_server.bat again. Data is kept.

v1.3 - One workbook per vendor
- Input tab > "One workbook for all activities": upload ONE Excel (sheets: Vendor & Service, Employees, Agreement & Pay Scale, Attendance,
  Wage Sheet, Bank Payment, PF-ESIC, PF-ESIC Challan, Billing). Each sheet is read separately and routed to its service through Emp ID / Service.
  Vendor, services, employees, pay scale, attendance, vendor wages, bank, ECR, challans and invoices are all saved in one click, after a preview.
- Blank format: Vendor_Input_Template.xlsx (also downloadable inside the app).
- The single-document uploads still work, and now pick the matching sheet name automatically.

v1.4 - New colourful look
- Big gradient banner, colourful KPI cards, coloured task buttons, dark-blue sidebar with gold highlight.
- Admin > Settings: choose a new software name from the suggestions or type your own; the name shows in the banner and sidebar.
