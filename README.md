# FinLedger MIS — ICAI AICA Level-2 Capstone Project

An interactive **Management Information System (MIS) & FP&A Financial Dashboard** built for the **ICAI AICA Level-2 Capstone Project**. Upload any Trial Balance (`.xlsx`, `.xls`, `.csv`) to automatically generate Schedule III Profit & Loss Statements, a reconciled Balance Sheet, Financial Ratios, 12-month Actual vs. Budget Trends, an editable Monthly Budgeted P&L, and one-click ICAI Presentation & Submission PDFs.

---

## Key Features

1. **Trial Balance Ingestion & Auto-Classification**
   - Upload Excel (`.xlsx` / `.xls`) or `.csv` Trial Balances from TallyPrime, Zoho Books, or ERP exports.
   - Automatic Debit = Credit parity check and intelligent Indian ledger mapping across 21 Schedule III groups with manual reclassification support.
   - Pre-loaded balanced sample datasets (*Apex Precision Manufacturing Pvt. Ltd.* and *Verdant Tech & Analytics Pvt. Ltd.*) plus downloadable Excel templates.

2. **Automated Schedule III Financial Statements**
   - **Statement of Profit & Loss**: Calculates Revenue, Gross Profit, EBITDA, PBT, and PAT with Actual vs. Budget, Variance (₹/$), Variance (%), and Favorable/Unfavorable indicators. Includes expandable ledger-level drilldown.
   - **Balance Sheet**: Equity & Liabilities vs. Assets with automatic roll-up of Current Period Net Profit (PAT) into Reserves & Surplus and live Accounting Equation verification.
   - **Financial Ratios**: Gross Margin %, EBITDA Margin %, Net Profit Margin %, Current Ratio, Quick Ratio, Debt-to-Equity, Return on Equity (ROE), and Working Capital.

3. **Manual Editable Monthly Budgeted P&L**
   - Edit any P&L line item across all 12 fiscal months (`Apr`–`Mar`) or adjust the Annual Budget directly with automatic proportional distribution.
   - One-click sensitivity scenarios (`+10% Revenue Target`, `-5% Cost Optimization`, `Set Budget = Actuals`, `Reset Baseline`).

4. **Monthly Trends & Variance Analytics**
   - Interactive SVG Actual vs. Budget combo chart and Monthly Variance Divergence bars across Revenue, Gross Profit, EBITDA, and Net Profit (PAT).
   - Full 12-month Actual vs. Budget Variance Matrix table.

5. **ICAI Capstone Submission Kit (PDF + ZIP)**
   - **7-Slide 16:9 Presentation Deck (PDF)** tailored for ICAI AICA Level-2 evaluation.
   - **Schedule III Financial Report (PDF)** in portrait A4 format.
   - **Complete Google Drive Submission Pack (`.zip`)** containing documentation, PDFs, Excel Trial Balance & Budget schedules, and submission guide.

---

## Tech Stack
- **React 19 + TypeScript + Vite**
- **Tailwind CSS v4** (Mint Green, Crisp White & Soft Sky-Blue visual system)
- **SheetJS (`xlsx`)** for Excel/CSV parsing & template generation
- **jsPDF & jsPDF-AutoTable** for client-side multi-slide PDF presentation & report generation
- **JSZip** for bundling Google Drive submission archives

---

## Running Locally

### Option 1: Web Dashboard (React + Vite)
```bash
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

### Option 2: Offline Python Edition (Streamlit)
Run the complete tool 100% offline using Python:
```bash
cd python_offline
pip install -r requirements.txt
streamlit run app.py
```
Open `http://localhost:8501` locally. On Windows, you can also double-click `python_offline/run_offline.bat`.

