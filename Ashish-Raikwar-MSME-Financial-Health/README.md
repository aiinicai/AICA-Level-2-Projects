# MSME Financial Health & Early Warning Platform

A browser-based financial analysis, early warning screening, debtor/creditor ageing, 13-week cash flow forecasting, and banking report platform built for Indian MSMEs, Chartered Accountants, and credit analysts.

Runs immediately with two reconciled two-year fictional Indian manufacturing MSME datasets — **Deccan Precision Engineering Pvt. Ltd.** (financially stable) and **Kaveri Agro Components LLP** (cash flow stress) — without requiring any API keys.

## Features

- **Company Workspace**: Create, edit, select, switch, and delete (with confirmation) isolated multi-year company records.
- **Financial Data Input**: Comparative multi-year Manual Entry, Excel/CSV Upload (with preview, column mapping, missing-value detection, duplicate check, Balance Sheet reconciliation, and pre-save correction), a compliant **Screener.in Export-to-Excel (`.xlsx`)** importer (for NSE/BSE-listed companies using official Excel exports — converts Crores to INR locally with condensed-line warnings and editable preview, no scraping or live API calls), and optional consented PDF/JPG/PNG document extraction via server-side Gemini. Downloadable CSV and Excel templates are built in.
- **Banking Analysis & Account Conduct**: Multi-account bank statement management (masked account numbers, Current/CC/OD/Savings), CSV/Excel statement upload with running balance & duplicate checks, optional consented PDF/image OCR, 18-category deterministic narration classifier (with manual override and optional AI batch suggestion), EMI/NACH/cheque return & penal charge tracking, CC/OD utilisation vs effective limit/drawing power, 11 configurable banking warning rules, Financials-vs-Banking reconciliation bridge, deterministic/AI credit appraisal summary, classified CSV export, and dedicated Banking Analysis PDF report.
- **Financial Dashboard**: 12 KPI cards, FY selector, Indian numbering (`₹`, `₹ Lakhs`, `₹ Crores`), and 7 comparative charts.
- **Deterministic Ratio Engine**: 15 ratios across Profitability, Liquidity, Leverage, Repayment Capacity (including cash-accrual DSCR), and Operating Efficiency (with average balances and explicit closing-balance approximation flags). Handles missing inputs, zero denominators, and negative net worth safely.
- **Early Warning System**: 12 configurable rules (`GREEN – Healthy`, `AMBER – Attention Required`, `RED – High Concern`) with editable illustrative thresholds.
- **Debtors & Creditors Analysis**: Separate tabs, invoice CRUD, CSV upload, `0–30 / 31–60 / 61–90 / Above 90 Days` ageing, overdue calculations from due dates, top counterparty concentration, and Balance Sheet reconciliation variance.
- **13-Week Cash Flow Planner**: Rolling closing-to-opening carry-forward across Base, Optimistic, and Downside scenarios with interactive sliders.
- **AI Financial Advisor**: Structured 9-section credit commentary powered by optional server-side Gemini (`gemini-helium`, stateless `store: false`), with automatic deterministic rule-based fallback and clear provenance labeling.
- **Reports & Exports**: 15-section banking-format report preview, direct PDF download (`jsPDF`), print-to-PDF layout, Ratio CSV export, and JSON workspace backup/restore.
- **Optional Supabase Cloud Sync**: Downloadable PostgreSQL schema with Row-Level Security policies for all 7 tables (`supabase/schema.sql`).

## Local Setup

```bash
npm install
cp .env.example .env
npm run dev
```

Open `http://localhost:3000`. No environment variables are required to run with demo data and deterministic rule-based analysis.

### Environment Variables (Optional)

- `GEMINI_API_KEY`: Server-side only key for `/api/advisor` and `/api/extract-document`.
- `VITE_SUPABASE_URL` & `VITE_SUPABASE_ANON_KEY`: Optional client-side Supabase configuration for authenticated cloud sync. Never place a Supabase service-role key in frontend code.

## Scripts

- `npm run dev` — Starts the Express + Vite server on port 3000.
- `npm test` — Runs automated unit tests (`tests/financialEngines.test.ts`).
- `npm run lint` — Runs TypeScript type-checking (`tsc --noEmit`).
- `npm run build` — Builds production SPA (`dist/`) and Express bundle (`server.js`).
- `npm start` — Runs the production Node.js server.

## Financial Formula Reference

- **EBITDA** = Revenue from Operations − (COGS + Employee Expenses + Other Operating Expenses)
- **EBIT** = EBITDA − Depreciation
- **PBT** = EBIT + Other Income − Interest
- **PAT** = PBT − Tax
- **Current Ratio** = Current Assets / Current Liabilities
- **Quick Ratio** = (Current Assets − Inventory − Prepaid Expenses) / Current Liabilities
- **Net Working Capital** = Current Assets − Current Liabilities
- **Debt / Equity** = (Long-Term + Short-Term Borrowings) / Net Worth
- **TOL / TNW** = Total Outside Liabilities / Net Worth
- **Interest Coverage** = EBIT / Interest Expense
- **DSCR (Cash-Accrual)** = (PAT + Depreciation + Interest) / (Interest + Scheduled Principal Repayment)
- **Receivable Days** = (Average or Closing Trade Receivables / Revenue from Operations) × 365
- **Inventory Days** = (Average or Closing Inventory / COGS) × 365
- **Payable Days** = (Average or Closing Trade Payables / COGS) × 365
- **Cash Conversion Cycle** = Receivable Days + Inventory Days − Payable Days

## Sample Files

- `samples/deccan_precision_statements.csv` — Two-year reconciled sample P&L and Balance Sheet.
- `samples/sample_debtors_ageing.csv` — Sample receivable invoices for CSV upload.
- `supabase/schema.sql` — Optional PostgreSQL schema with authenticated Row-Level Security.

## Security & Limitations

- Local browser storage (`localStorage`) is specific to each browser and device. Export regular JSON backups.
- Early warning thresholds are illustrative analytical assumptions and not statistical default probabilities.
- Cash flow projections are assumption-based operational forecasts.
- Modules under the Future Roadmap (GST reconciliation, bank statement analysis, MCP data connectors, multi-user roles, full CMA appraisal reports) are marked **Planned**.
- This application is provided for analytical prototyping with fictional demo data and should undergo formal security testing before handling live confidential client records in production.
