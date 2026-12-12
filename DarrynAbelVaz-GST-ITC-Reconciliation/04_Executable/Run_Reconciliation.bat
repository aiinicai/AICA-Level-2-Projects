@echo off
title GST ITC Reconciliation Assistant
cd /d "%~dp0"
echo Installing required libraries (first run only)...
pip install -r requirements.txt --quiet
echo.
REM Optional: paste your Gemini API key below to get AI-drafted vendor emails
REM set GEMINI_API_KEY=your_key_here
python gst_itc_recon.py --books "..\03_Example_Files\purchase_register_Nov2026.csv" --gstr2b "..\03_Example_Files\gstr2b_Nov2026.csv" --period "November 2026" --client "ABC Manufacturing Pvt Ltd" --out "ITC_Reconciliation_Report.xlsx" --emails "Vendor_Followup_Emails.txt"
echo.
start "" "ITC_Reconciliation_Report.xlsx"
pause
