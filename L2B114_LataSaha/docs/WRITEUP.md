# GSTR 9 and 9C Preparation tool - write-up

**Issues addressed:** manual re-keying of GSTR-9 Tables 4-19 from portal PDFs; scattered sources (GSTR-1/3B/2A/2B summaries, sales and purchase registers, audited FS); books-vs-Table 8A ITC mismatches; dirty invoice data (duplicates, wrong IGST/CGST-SGST split, odd rates, dates outside FY); GSTR-9C reconciliations; filing checks (thresholds, late fee, cross-table arithmetic).

**Tools:** Python + Tkinter (UI); pdfplumber / pypdf / PyMuPDF (portal PDFs); openpyxl / xlrd (Excel); regex rules (GSTIN check digit, state codes, dates, rates); JSON project files (`.gstr9.json`); PyInstaller (exe).

**Process:** 1 Profile -> 2 Download portal summary PDFs -> 3 Import PDFs and registers (auto column detection, review before apply) -> 4 Review GSTR-9 -> 5 Validate (Checks tab) -> 6 GSTR-9C reconciliation -> 7 Export (Excel/HTML) and key into the portal.

**Outcome:** a working paper (Excel/HTML report + project file), not a portal-ready filing. Verify figures and thresholds against current CBIC notifications.

**Known exe issues:** built without openpyxl (Excel features fell back to HTML); bundled unused pandas (large file). The .py launcher auto-installs the missing libraries; `build_exe.bat` rebuilds the exe with them.
