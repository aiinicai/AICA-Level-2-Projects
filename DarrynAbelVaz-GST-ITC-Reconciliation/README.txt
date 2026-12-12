AICA LEVEL 2 - CAPSTONE PROJECT
AI-Powered GST ITC Reconciliation Assistant

FOLDER CONTENTS
01_Project_Summary.docx         Project summary document
02_Prompts\                     All prompts used (build, AI email, test data, automation)
03_Example_Files\               Sample Purchase Register and GSTR-2B (November 2026)
04_Executable\                  gst_itc_recon.py, requirements.txt, Run_Reconciliation.bat
05_Sample_Output\               Excel report and vendor emails produced by the tool

HOW TO RUN (Windows)
1. Install Python 3.10+ (tick "Add Python to PATH").
2. Double-click 04_Executable\Run_Reconciliation.bat
3. The Excel report opens automatically.

Optional: for AI-written vendor emails, get a free Gemini API key from Google AI Studio
and set it in Run_Reconciliation.bat (set GEMINI_API_KEY=...).
Without a key, the tool uses a built-in template.

To use your own client's data, export the purchase register and GSTR-2B B2B data
to CSV/Excel with these columns:
GSTIN, Vendor, Invoice_No, Invoice_Date, Taxable_Value, IGST, CGST, SGST
