import {
  BalanceSheetResult,
  CapstoneProfile,
  CurrencyMode,
  FinancialRatios,
} from '../types/finance';
import {ComputedPnL, formatMoney} from '../utils/accountingEngine';

export function generateReadmeMarkdown(profile: CapstoneProfile): string {
  return `# FinLedger MIS — Interactive Financial Analytics & Budget Variance Dashboard

**ICAI AICA Level-2 Capstone Project Submission**

- **Submitted By:** ${profile.studentName}
- **ICAI Registration / Membership No.:** ${profile.icaiRegNo}
- **Batch:** ${profile.batchName}
- **Case Entity:** ${profile.companyName} (${profile.financialYear})
- **Faculty Mentor:** ${profile.facultyMentor}

---

## 1. Project Overview
**FinLedger MIS** is an interactive Management Information System (MIS) designed for Chartered Accountants and FP&A teams. It automates the end-to-end transformation of a raw **Trial Balance (.xlsx / .xls / .csv)** into:

1. **Schedule III Statement of Profit & Loss (P&L)** with Actual vs. Budget variance analysis.
2. **Schedule III Balance Sheet** with automated Current Period PAT roll-up into Reserves & Surplus and Accounting Equation validation.
3. **Interactive Editable Budgeted P&L** enabling manual month-by-month (Apr–Mar) or annual budget overrides with instant recalculation across all charts and tables.
4. **12-Month Trend & Variance Analytics** tracking Revenue, Gross Profit, EBITDA, and Net Profit against budgeted targets with Favorable / Unfavorable variance tagging.
5. **ICAI Capstone Submission Kit** with one-click generation of an Executive Presentation Deck (PDF), Statutory Financial Statements (PDF), Excel templates, and GitHub/Google Drive submission artifacts.

---

## 2. Tech Stack & Architecture
- **Frontend Framework:** React 19 + TypeScript + Vite
- **Styling & Design System:** Tailwind CSS v4 (Mint Green, Crisp White, and Soft Sky-Blue executive theme with \`Plus Jakarta Sans\`, \`DM Sans\`, and \`JetBrains Mono\` tabular figures)
- **Spreadsheet Ingestion & Export:** SheetJS (\`xlsx\`) supporting \`.xlsx\`, \`.xls\`, and \`.csv\`
- **PDF Presentation & Report Engine:** \`jsPDF\` + \`jsPDF-AutoTable\`
- **Packaging:** \`JSZip\` for one-click ICAI Google Drive submission bundles

### Key Modules
- \`src/utils/accountingEngine.ts\` — Deterministic double-entry Schedule III P&L, Balance Sheet, Monthly Variance, and Ratio calculation engine.
- \`src/utils/excelParser.ts\` — Trial Balance file parser with intelligent Indian ledger auto-classification (Tally / Zoho / SAP headers).
- \`src/utils/pdfExporter.ts\` — Multi-slide 16:9 Executive Presentation PDF & Portrait Financial Statements PDF generator.
- \`src/components/BudgetEditorView.tsx\` — Interactive 12-month Budgeted P&L editor with annual scaling and scenario adjustments.

---

## 3. Running Locally
\`\`\`bash
npm install
npm run dev
\`\`\`
Open \`http://localhost:3000\` in your browser.

---

## 4. Google Drive Submission Folder Structure
\`\`\`
ICAI_AICA_Level2_Capstone_${profile.studentName.replace(/\s+/g, '_')}/
├── 01_Project_Documentation/
│   ├── README.md
│   └── ICAI_Capstone_Project_Report.md
├── 02_Presentation_Deck/
│   └── AICA_Level2_MIS_Presentation.pdf
├── 03_Financial_Reports/
│   └── Schedule_III_MIS_Financial_Statements.pdf
├── 04_Trial_Balance_Data/
│   ├── Sample_Trial_Balance.xlsx
│   └── Budget_PnL_Schedule.xlsx
└── 05_Source_Code_Link/
    └── GitHub_Repository_and_Setup.txt
\`\`\`
`;
}

export function generateCapstoneReportMarkdown(
  profile: CapstoneProfile,
  pnl: ComputedPnL,
  bs: BalanceSheetResult,
  ratios: FinancialRatios,
  currency: CurrencyMode
): string {
  const fmt = (v: number) => formatMoney(v, currency);
  const revVar = pnl.totals.revenueActual - pnl.totals.revenueBudget;
  const patVar = pnl.totals.netProfitActual - pnl.totals.netProfitBudget;

  return `# ICAI AICA Level-2 Capstone Project Report
## Interactive MIS Financial Dashboard & Budget Variance Engine

| Field | Details |
| :--- | :--- |
| **Candidate Name** | ${profile.studentName} |
| **ICAI Membership / Reg. No.** | ${profile.icaiRegNo} |
| **AICA Level-2 Batch** | ${profile.batchName} |
| **Evaluated Entity** | ${profile.companyName} |
| **Financial Period** | ${profile.financialYear} |
| **Faculty Mentor** | ${profile.facultyMentor} |
| **GitHub Repository** | ${profile.githubRepoUrl || 'To be updated upon push'} |

---

## 1. Executive Summary & Problem Statement
Chartered Accountants in practice and industry spend significant manual hours reconciling raw Trial Balances exported from ERPs (TallyPrime, Zoho Books, SAP) into management-ready Profit & Loss statements, Balance Sheets, and Monthly Budget Variance MIS packs. Manual spreadsheet links are error-prone and lack real-time "what-if" budget sensitivity.

**Solution:** FinLedger MIS automates Trial Balance ingestion, classifies ledgers into Schedule III groupings, reconciles Debit = Credit parity, generates both P&L and Balance Sheet statements dynamically, and provides an interactive 12-month Budgeted P&L editor with real-time variance visualization and automated PDF presentation generation.

---

## 2. Financial Performance Highlights (${profile.companyName})
- **Revenue from Operations (Actual vs. Budget):** ${fmt(pnl.totals.revenueActual)} vs. ${fmt(pnl.totals.revenueBudget)} (Variance: ${fmt(revVar)})
- **Gross Profit Margin:** ${ratios.grossMarginPct.toFixed(2)}%
- **EBITDA (Actual vs. Budget):** ${fmt(pnl.totals.ebitdaActual)} vs. ${fmt(pnl.totals.ebitdaBudget)} (${ratios.ebitdaMarginPct.toFixed(2)}% margin)
- **Net Profit After Tax (PAT):** ${fmt(pnl.totals.netProfitActual)} vs. Budget ${fmt(pnl.totals.netProfitBudget)} (Variance: ${fmt(patVar)})
- **Balance Sheet Size (Total Assets):** ${fmt(bs.assets.total)} (${bs.isBalanced ? 'Reconciled: Assets = Equity + Liabilities' : 'Variance Detected'})
- **Current Ratio:** ${ratios.currentRatio.toFixed(2)}x | **Debt-to-Equity:** ${ratios.debtToEquity.toFixed(2)}x | **Return on Equity (ROE):** ${ratios.returnOnEquityPct.toFixed(2)}%

---

## 3. Methodology & Accounting Logic
1. **Ingestion & Validation:** Parses \`.xlsx\`, \`.xls\`, and \`.csv\` Trial Balances and checks $\\sum \\text{Debits} = \\sum \\text{Credits}$.
2. **Schedule III Classification:** Maps ledgers into 21 standardized Income, Expense, Equity, Liability, and Asset heads with manual override support.
3. **Automated P&L Roll-up:** Computes Gross Profit, EBITDA, PBT, and PAT; compares each head against editable 12-month Budget targets using directional variance logic (Income: \`Actual - Budget\`; Expense: \`Budget - Actual\`).
4. **Balance Sheet Linkage:** Rolls current-period Net Profit (PAT) directly into Shareholders' Funds (Reserves & Surplus) to preserve double-entry balance.

---

## 4. Conclusion
This project demonstrates how modern web technologies combined with Chartered Accountancy domain rigor can deliver audit-ready financial reporting, rapid monthly MIS close, and dynamic FP&A budgeting in a single reproducible open-source platform.
`;
}

export function generateGDriveGuideText(profile: CapstoneProfile): string {
  return `ICAI AICA LEVEL-2 CAPSTONE SUBMISSION CHECKLIST
===============================================

Candidate: ${profile.studentName} (${profile.icaiRegNo})
Batch: ${profile.batchName}
GitHub URL: ${profile.githubRepoUrl || 'https://github.com/<your-username>/finledger-mis-capstone'}

STEP 1: PUSH SOURCE CODE TO GITHUB
1. Initialize git in the project folder:
   git init
   git add .
   git commit -m "ICAI AICA Level-2 Capstone: FinLedger MIS Dashboard"
2. Create a new public/private repository on GitHub and push:
   git branch -M main
   git remote add origin <your-github-repo-url>
   git push -u origin main

STEP 2: UPLOAD THIS SUBMISSION PACK TO GOOGLE DRIVE
1. Extract this ZIP archive into a Google Drive folder named:
   ICAI_AICA_L2_${profile.studentName.replace(/\s+/g, '_')}_${profile.icaiRegNo.replace(/[^a-zA-Z0-9]/g, '')}
2. Verify all 5 subfolders are present:
   - 01_Project_Documentation (README.md + ICAI_Capstone_Project_Report.md)
   - 02_Presentation_Deck (AICA_Level2_MIS_Presentation.pdf)
   - 03_Financial_Reports (Schedule_III_MIS_Financial_Statements.pdf)
   - 04_Trial_Balance_Data (Sample_Trial_Balance.xlsx + Budget_PnL_Schedule.xlsx)
   - 05_Source_Code_Link (This guide with GitHub repository link)
3. Set Google Drive sharing permission to "Anyone with the link can view" and submit the Drive link + GitHub link on the ICAI Digital Learning Hub / Capstone portal.
`;
}
