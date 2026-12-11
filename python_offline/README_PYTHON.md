# FinLedger MIS — Offline Python Edition (ICAI AICA Level-2 Capstone)

Run the complete **FinLedger MIS Interactive Dashboard** 100% offline on your laptop using Python + Streamlit.

## Prerequisites
- Python 3.10 or higher (`python --version`)

## Quick Start (Windows / macOS / Linux)

1. Navigate to the `python_offline` directory:
   ```bash
   cd python_offline
   ```
2. Install dependencies (one-time, requires internet only during installation):
   ```bash
   pip install -r requirements.txt
   ```
3. Launch the offline dashboard (works completely without internet):
   ```bash
   streamlit run app.py
   ```
   Or double-click `run_offline.bat` on Windows.

4. Your browser will open `http://localhost:8501` locally on your machine.

## Included Offline Features
- Upload `.xlsx`, `.xls`, or `.csv` Trial Balances (with auto-classification into 21 Schedule III groups)
- Pre-loaded balanced sample Trial Balances (*Apex Precision Manufacturing* and *Verdant Tech & Analytics*)
- Automated Schedule III Statement of Profit & Loss + Balance Sheet with Dr = Cr reconciliation
- Manual 12-month Budgeted P&L editor (`Apr`–`Mar`) with one-click sensitivity scenarios
- Interactive Monthly Actual vs. Budget & Variance charts (Plotly)
- Offline multi-slide Presentation PDF export (`fpdf2`) and Excel MIS Workbook export (`openpyxl`)
