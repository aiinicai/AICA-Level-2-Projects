# MIS Mitra – Tally exports → client MIS report in 2 minutes

**AICA Level 2 Capstone Project · CA Bijay Agrawal, Raipur**

MIS Mitra turns a client's Tally exports into a one-page MIS report that a CA can review and share. The report covers sales, profit, the GST position, receivables ageing, financial ratios and automated exception checks, with commentary written in **English or Hindi**. It runs entirely in the browser: **the client's books never leave the CA's computer.**

![Dashboard](docs/screenshots/2_dashboard.png)

---

## The problem

Most small and mid-sized clients of a CA firm (traders, manufacturers, contractors, doctors) keep their books in Tally but never see a proper MIS. Making one by hand means exporting registers, cleaning them in Excel, building pivots for the GST summary and debtor ageing, working out ratios, drawing charts and writing comments. That takes **3–4 hours per client per month**, so most firms simply don't offer it.

## The solution

1. Export four standard reports from Tally (Sales Register, Purchase Register, Bills Receivable, Trial Balance).
2. Drop them into MIS Mitra.
3. Review the dashboard, pick the commentary language, and click **Print / Save PDF** or **Download Excel MIS**.

| Step | Manual (estimate) | With MIS Mitra |
|---|---|---|
| Export & clean registers | 30 min | 5 min (export only, no cleaning) |
| Monthly sales / purchase & GST summary | 45 min | automatic |
| Receivables ageing, party-wise | 45 min | automatic |
| Ratios from trial balance | 30 min | automatic |
| Charts + written observations | 60 min | automatic, English / Hindi |
| Checking registers for errors | 45 min | automatic exception list |
| CA review before sending | – | 15 min |
| **Total per client per month** | **~4 hours** | **~20 minutes** |

*Time estimates are based on a typical trading client with ~500 invoices a year.*

---

## What the report contains

| Section | Details |
|---|---|
| **KPI cards** | Sales, purchases, gross & net profit with margins, output GST, GST paid in cash, ITC carried forward, receivables, collection period (DSO) |
| **Monthly trend** | Sales vs purchases chart, month by month |
| **GST position** | Output tax vs ITC per month, with cash payable and ITC carry-forward worked out month by month |
| **Key observations** | 8–11 plain-language points, colour-coded good / watch / alert, in **English or हिंदी** |
| **Receivables ageing** | Not due, 1–30, 31–60, 61–90, 90+ days; party-wise top 10 |
| **Customer concentration** | Top 10 customers and the top-5 share |
| **Financial ratios** | GP %, NP %, current ratio, debt-equity, debtor days, inventory days, cash conversion, with benchmarks |
| **Exceptions to review** | Duplicate voucher numbers · GST rate different from the usual rate · rate matching no GST slab · **wrong tax type** (CGST+SGST charged to an out-of-state GSTIN, or IGST charged within the state) · large invoices without a GSTIN |
| **AI commentary (optional)** | Builds a prompt with **anonymised** figures (customers become "Customer 1, 2…") for Claude. Paste it into Claude, or call the Claude API with your own key |

Exports: **A4 PDF** (browser print, 3 pages) and an **Excel workbook** with Summary, Monthly, GST, Receivables, Customers, Exceptions and Commentary sheets.

| Upload | Observations in Hindi |
|---|---|
| ![Upload](docs/screenshots/1_upload.png) | ![Hindi](docs/screenshots/6_observations_hindi.png) |

![Exceptions](docs/screenshots/5_exceptions.png)

A complete sample output is in [`docs/Sample_MIS_Report_ABC_Steel.pdf`](docs/Sample_MIS_Report_ABC_Steel.pdf).

---

## How to use it

**Easiest (no installation, works offline):** download [`dist/MIS-Mitra-offline.html`](dist/MIS-Mitra-offline.html) and double-click it. It opens in Chrome or Edge. Click **Load demo company** to see it with fictional data.

**Online:** open `index.html` (this version loads its two libraries from a CDN), or enable GitHub Pages for the repo.

### Exporting from Tally

| File | Path in Tally (names vary slightly by version) |
|---|---|
| Sales Register *(required)* | Display More Reports → Account Books → Sales Register → full period → voucher-wise **Columnar** view (so the GST ledgers are columns) → Export (Ctrl+E in TallyPrime / Alt+E in ERP 9) → Excel |
| Purchase Register | Same path, using the Purchase Register |
| Bills Receivable | Display More Reports → Statements of Accounts → Outstandings → Receivables → Export → Excel |
| Trial Balance | Display More Reports → Trial Balance (condensed, primary groups) → Export → Excel. If closing stock isn't in the file, type it in the box. |

You don't need to clean the files. MIS Mitra skips the company and title rows, finds the header row by column names, ignores "Grand Total" lines, and reads amounts written like `1,18,000`, `(5,000)` or `12,500 Dr`. CSV files and other layouts (for example *Invoice Date / Customer Name / Taxable Value*) also work.

---

## How it works

```
Tally exports (.xlsx / .csv)
        │  SheetJS reads the file in the browser
        ▼
Header detection ── finds the header row by column names, maps columns by keywords
        │           (date, party, voucher no., GSTIN, taxable, CGST/SGST/IGST, gross)
        ▼
Normalise ── text/serial dates, Indian number formats, Dr/Cr, credit/debit notes (negative)
        ▼
Analyse ── monthly totals · GST with ITC carry-forward · ageing buckets
        │  · TB groups mapped to P&L / balance sheet · ratios · exception rules
        ▼
Explain ── rule-based observations (EN / HI), plus an optional anonymised prompt for Claude
        ▼
Output ── dashboard (Chart.js) · A4 PDF (print CSS) · Excel workbook (SheetJS)
```

**Formulas used**

- Gross profit = Sales + Direct incomes + Closing stock − Opening stock − Purchases − Direct expenses
- Net profit = Gross profit + Indirect incomes − Indirect expenses
- Current ratio = (Current assets + Closing stock) ÷ Current liabilities
- Debt-equity = Loans (Liability) ÷ (Capital + Reserves + Current-year profit)
- DSO = Receivables ÷ Gross sales (incl. GST) × days in period
- Inventory days = Closing stock ÷ Cost of goods sold × days in period
- GST cash payable per month = max(0, Output − (ITC + ITC brought forward))

## Data confidentiality

- No server and no upload: files are read with JavaScript in the CA's own browser.
- The offline build has its libraries built in, so it works with the internet switched off.
- The AI step is optional and sends **only summary numbers**, with customer names masked. The API key stays in that browser tab and is never saved.
- The demo company *ABC Steel Traders (Demo)* and all its parties, GSTINs and amounts are **fictional**, generated by `scripts/generate_sample_data.py`.

---

## Repository layout

```
├── dist/MIS-Mitra-offline.html   ← the app, single file, works offline
├── index.html                    ← same app, libraries from CDN (GitHub Pages)
├── src/app.html                  ← source
├── sample-data/                  ← fictional Tally-format exports (4 files)
├── scripts/
│   ├── generate_sample_data.py   ← creates the demo data, with planted errors
│   ├── build.py                  ← builds index.html and the offline file
│   └── test_app.py               ← end-to-end test against pandas-computed figures
└── docs/                         ← screenshots, sample PDF report
```

### Build & test (for developers)

```bash
npm install                         # Chart.js 4.4.1 and SheetJS 0.18.5
pip install -r requirements.txt && playwright install chromium
python scripts/generate_sample_data.py
python scripts/build.py
python scripts/test_app.py          # 9 checks: sales, GP, NP, GST, ITC, receivables, DSO, 90+ days, exceptions
```

**Tech:** HTML, CSS and JavaScript (no framework) · SheetJS for Excel · Chart.js · Python (openpyxl, pandas, Playwright) for the demo data and tests · Claude API for the optional commentary. Built with Claude as an AI pair-programmer, as taught in AICA Level 2.

## Limitations & roadmap

- The Trial Balance should be the condensed, primary-group view; a detailed TB with sub-groups can double count.
- Bills receivable only: payables ageing and the MSME 45-day check (sec 43B(h)) are next.
- **Next:** pull data live from Tally over its XML port (9000) instead of exporting files; an n8n workflow that emails each client's MIS on the 7th of every month; GSTR-2B matching; a comparison with the previous year.

---

*MIS Mitra produces figures from the files it is given. The CA must review the report before sharing it with a client.*
