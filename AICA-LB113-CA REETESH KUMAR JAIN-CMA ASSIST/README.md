# CMA Assist: Project Report, CMA Data and CC Renewal / Enhancement Tool

**Capstone Project, AI for CA (AICA) Level 2, ICAI**

**Prepared by: CA Reetesh Kumar Jain | Membership No. 407513 | Batch: AICA-LVB113**

CMA Assist is a Windows desktop tool for Chartered Accountants. It automates the bank-finance work that is usually built by hand in Excel:

| Module | What it does | Output |
|---|---|---|
| **1. New Project Report** | Cost of project and means of finance, 5 to 10 year projections, term-loan repayment, WDV depreciation, DSCR, break-even, IRR/NPV and payback | CMA workbook (.xlsx) and Project Report (.docx) |
| **2. CC Renewal / Enhancement** | Reads up to 3 years of **audited reports (PDF or Excel)**, maps them to CMA heads for review, projects the current and next year, and assesses the limit by the **Turnover method (Nayak)** and **MPBF Method II (Tandon)**. Also covers drawing power, account conduct, audit-report remarks and red flags | CMA workbook (.xlsx) and Proposal Note (.docx) |
| **3. Drawing Power Calculator** | Monthly DP from the stock and book-debt statement | On screen |
| **4. ITR / 44AD Provisional Financials** | For assessees under **Section 44AD** without books: rebuilds the P&L and balance sheet from the ITR. Turnover, profit, stock, debtors and creditors stay **locked** to the ITR. Adds the assessee's schedules of **fixed assets, investments and current assets**, a capital account, an ITR reconciliation and a compilation report, then sends the figures to Module 2 in one click | Excel + Word (provisional statements) |

All amounts are in **Rs. lakhs**.

---

## 1. Get the .exe

**Option A: Build on GitHub (no installation needed)**
1. Push this folder to your GitHub repository.
2. Open the repository and go to **Actions**, then **Build Windows EXE**. It runs automatically on every push.
3. Open the latest run and download the **CMA_Assist-windows** artifact. It is a zip that contains `CMA_Assist.exe`.

**Option B: Build on your own Windows PC**
1. Install Python 3.10 or later from python.org. During installation, tick **"Add python.exe to PATH"**.
2. Double-click **`build_exe.bat`**.
3. After 1 to 3 minutes, `dist\CMA_Assist.exe` opens in Explorer.

**Option C: Run without building.** Double-click `run_app.bat`.

> When an unsigned .exe is first run, Windows SmartScreen may warn. Click *More info*, then *Run anyway*.

---

## 2. How to use

### Module 1: New project report
1. Fill in the business profile, project cost, operating assumptions, depreciation rates and loan terms. Defaults are provided.
2. Click **GENERATE PROJECT REPORT + CMA DATA**.
3. The output folder (`Documents\CMA_Assist_Output\<Business>`) contains:
   - `CMA_Data_Project_*.xlsx`: Summary, Cost & Means, Assumptions, Forms II to VI, DSCR & BEP, TL Repayment, Depreciation, IRR & Payback, Ratios and Red Flags
   - `Project_Report_*.docx`: Executive summary, profile, cost & means, assumptions, projections, DSCR/BEP/IRR, repayment schedule, SWOT, observations and conclusion

### Module 2: CC renewal / enhancement
1. **Upload audit reports.** Select the last 2 to 3 years' audited financial statements.
   - Text-based PDFs work, in both the Schedule III vertical format and the T-format Trading / P&L / Balance Sheet used by proprietors and firms.
   - **Scanned PDFs** are read automatically by OCR (see "Scanned audit reports" below).
   - Alternatively, click **Blank Excel template**, fill it, and upload it. This is the most reliable route.
   - The FY 2024-25 report supplies the FY 2024-25 figures and the FY 2023-24 comparatives. Uploading several reports builds a 3-year history.
2. **Review the grid.** Every figure is editable (double-click it). The *Balance sheet difference* row must be **0**. **Unmapped lines / audit remarks** shows lines the tool could not classify, plus any *Qualified opinion*, *Emphasis of matter* or *Going concern* text found in the auditor's report.
3. **Enter proposal details.** These are the existing and requested limits, projection assumptions (blank = auto), the latest stock statement and account conduct.
4. Click **ASSESS LIMIT & GENERATE**. You get:
   - `CMA_Data_CC_Renewal_*.xlsx`: Forms II to VI (audited, estimated and projected years), the Turnover method, Drawing Power, Ratios, Red Flags and an Extraction Log
   - `CC_Proposal_Note_*.docx`: Narrative, performance, ratios and holding levels, both assessment methods, DP, account conduct, red flags, terms and recommendation

### Module 4: ITR / 44AD provisional financials
1. **A. General & ratios:** choose the activity type (trader, manufacturer or service provider). This sets the default GP % and expense split, which you can edit. Enter the first year's opening capital and stock, and choose where the balancing figure goes:
   - **Capital account:** drawings are derived as the balancing figure.
   - **Loans & advances / other liabilities:** drawings are given, and any gap is shown separately.
2. **B. ITR figures:** enter up to 3 years from the ITR.
   - **Import 44AD figures from ITR JSON** (the JSON downloaded from the e-filing portal) brings in only the turnover and presumptive income. The remaining fields are highlighted in yellow for you to fill manually.
   - If known, enter **opening stock** and actual **purchases**. With purchases, gross profit is worked out from them instead of the GP %.
   - Add CC and loan interest from the bank statement, plus GST turnover, bank credits and the stock-statement figures for the cross-checks.
3. **C to E. Schedules (optional, as informed by the assessee):**
   - **Fixed assets:** enter assets for the first year, then only additions or deletions in later years. Closing WDV carries forward automatically. Depreciation follows the WDV method at income-tax rates, with half rate for additions used less than 180 days. A separate **Fixed Assets & Depreciation** schedule is produced in both Excel and Word.
   - **Investments:** non-current or current.
   - **Current assets:** stock and debtor breakup, debtors over 6 months, loans & advances, deposits.
4. **F. Generate:** creates the provisional Balance Sheet (secured loans split into term loan and cash credit, then unsecured loans and current liabilities), the Trading and P&L account (two-sided, with opening stock, purchases and closing stock), capital account, schedules, ITR reconciliation, assumptions, CMA Forms II and III and red flags, plus a Word file with a **compilation report** (UDIN placeholder).
5. **Send to Module 2** assesses the CC limit from these figures, usually by the Turnover method.

How the figures are built:
- **Gross profit** = turnover × GP %, raised automatically if it can't cover the declared profit, interest and depreciation.
- **Purchases** = goods consumed + closing stock − opening stock.
- **Indirect expenses** = GP − net profit − interest − depreciation, split by the ratios you set.
- **Red flags:** net profit below 6%/8%, turnover above the 44AD limit, GST or bank-credit mismatch, stock-statement mismatch, negative or low drawings, high cash, schedule totals differing from the ITR, and large balancing figures.

Try it with **Load sample case** (dummy proprietor) or `sample_data/Sample_44AD_case_Sharma_Traders.json`. `sample_data/Dummy_ITR4_FY2024-25.json` is an illustrative JSON for testing the import. Field names in real ITR JSON files vary by year, so always check imported figures.

### Scanned audit reports (OCR)
When a PDF has no readable text, the tool renders each page at 300 dpi and tries, in order:
1. **Windows built-in OCR** (Windows 10/11, offline, nothing to install)
2. **Tesseract OCR**, if installed ([UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki))
3. **AI page reading**, only if *Allow AI to read SCANNED audit reports* is ticked in Settings. The page images are sent to the AI service, so use it only with the client's consent.

OCR can misread figures. Always check the balance-sheet difference row and every amount in the grid. For best results, scan at 300 dpi, straight, in black and white. Try `sample_data/XYZ_Traders_SCANNED_FY2024-25.pdf`.

### Optional AI narrative
In **Settings**, you can enable AI and enter an Anthropic or OpenAI API key. The executive summary, SWOT and proposal narrative are then drafted by the AI from the **computed figures only**; uploaded documents are never sent. Without a key, the tool works fully offline with template-based narrative.

---

## 3. Methodology

| Item | Logic |
|---|---|
| **Turnover method** | Working capital requirement = 25% of projected turnover. Bank finance = lower of 20% of turnover and (requirement − projected NWC). Applied automatically when the working capital **limit** is up to Rs. 5 crore, as RBI states that, per the Nayak Committee, working capital limits of SSI units are computed on minimum 20% of estimated turnover up to a credit limit of Rs. 5 crore. |
| **MPBF Method II** | WCG = TCA − OCL. MPBF = lower of (WCG − 25% of TCA) and (WCG − projected NWC). Applied automatically to limits above Rs. 5 crore, and always shown for reference. The method can also be forced in the proposal details. |
| **Recommended limit** | Lower of the requested limit and the eligible limit, rounded down to the nearest lakh. |
| **Projections (CC)** | Costs follow last year's ratio to sales (wages are semi-variable). Inventory, debtor and creditor days default to the last audited year and can be overridden. Bank borrowing is the **balancing figure**, i.e. the finance actually required. |
| **Drawing power** | (Stock − creditors) × (1 − stock margin) + debtors ≤ 90 days × (1 − debtor margin), capped at the limit. |
| **DSCR** | (PAT + depreciation + TL interest) ÷ (TL interest + principal). The average is taken over the repayment years. |
| **Project IRR** | Cash accruals plus post-tax TL interest; the final year adds the residual block and the WC margin. |
| **Red flags** | Falling sales or margins, rising debtor or stock days, losses, negative NWC (diversion), BS not tallying, current ratio < 1.33, TOL/TNW > 4, aggressive growth, credit summation < 70% of sales, GST vs book turnover gap > 10%, overdrawals, cheque returns, DP below the limit, old debtors, and audit-report qualifications |

Benchmarks and margins are editable because lending policies differ between banks.

---

## 4. Demo (sample data, all fictitious)

`sample_data/` contains:
- `XYZ_Traders_Audited_FY2023-24.pdf` and `XYZ_Traders_Audited_FY2024-25.pdf`: Schedule III format. The FY 2024-25 report contains an *Emphasis of Matter*.
- `Sharma_Enterprises_TFormat_FY2024-25.pdf`: proprietorship T-format accounts
- `XYZ_Traders_SCANNED_FY2024-25.pdf`: an image-only (scanned) copy, to demonstrate OCR

Suggested inputs for the video, using the two XYZ PDFs:

| Field | Value |
|---|---|
| Borrower / constitution | XYZ Traders Private Limited / Private limited company |
| Existing / requested limit | 50 / 75 |
| Inventory / debtor / creditor days | 55 / 60 / 35 |
| Drawings | 2 |
| Stock / debtors ≤ 90 / debtors > 90 / creditors | 72 / 70 / 9 / 40 |
| Credit summation / utilisation / GST turnover | 520 / 96 / 548 |

**Expected result:** the limit requested is under Rs. 5 crore, so the **Turnover method** applies. Eligibility is about Rs. 104.67 lakhs, so the **full Rs. 75 lakhs requested is recommended**. MPBF (about Rs. 73.85 lakhs) is shown for reference. The tool flags the PBDIT margin decline, the emphasis of matter, and a DP of Rs. 66 lakhs being below the recommended limit.

---

## 5. Project structure

```
app.py                      Desktop GUI (Tkinter)
engine/heads.py             CMA heads, derived figures, MPBF, turnover method, funds flow
engine/project.py           Module 1 - projections, loan, depreciation, DSCR, BEP, IRR
engine/cc_renewal.py        Module 2 - projections from audited data, assessment, DP, red flags
engine/extractor.py         PDF / Excel extraction and keyword mapping to CMA heads
engine/ocr.py               OCR for scanned PDFs (Windows OCR, Tesseract, optional AI)
engine/itr44ad.py           Module 4 - provisional financials from ITR u/s 44AD, ITR JSON import
engine/itr_writer.py        Module 4 outputs (Excel + Word with compilation report)
gui_itr.py / gui_common.py  Module 4 screens / shared screen helpers
engine/excel_writer.py      CMA workbook (live formulas in Forms II & III)
engine/word_writer.py       Project report and proposal note
engine/ai.py                Optional AI narrative
tests/test_engine.py        Self-test (also run by GitHub Actions)
tools/make_samples.py       Generates the dummy sample PDFs
build_exe.bat / run_app.bat Windows build / run
.github/workflows/          Automatic .exe build on GitHub
```

## 6. Limitations and professional responsibility
- PDF extraction is keyword-based, and scanned PDFs depend on OCR quality. Every figure must be reviewed in the grid before use.
- Projections are only as good as the assumptions entered.
- Module 4 statements are **compiled, not audited**. The GP % and expense split are estimates and must be disclosed as such. Never change ITR figures to suit a loan proposal.
- Outputs are **drafts**. The CA remains responsible for the figures, the assumptions and the opinion expressed.
- Use dummy or anonymised data in demonstrations, and protect client confidentiality (ICAI Code of Ethics).
