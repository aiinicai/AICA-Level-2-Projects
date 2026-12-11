import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import JSZip from 'jszip';
import {
  BalanceSheetResult,
  BudgetPnLMap,
  CapstoneProfile,
  CurrencyMode,
  FinancialRatios,
  MonthlyTrendPoint,
  TrialBalanceRow,
} from '../types/finance';
import {ComputedPnL, formatMoney} from './accountingEngine';
import {
  buildBudgetWorkbook,
  buildTrialBalanceWorkbook,
  workbookToArrayBuffer,
} from './excelParser';
import {
  generateCapstoneReportMarkdown,
  generateGDriveGuideText,
  generateReadmeMarkdown,
} from '../data/capstoneDocs';
import pythonAppPy from '../../python_offline/app.py?raw';
import pythonRequirementsTxt from '../../python_offline/requirements.txt?raw';
import pythonReadmeMd from '../../python_offline/README_PYTHON.md?raw';
import pythonRunBat from '../../python_offline/run_offline.bat?raw';
import pythonStreamlitConfig from '../../python_offline/.streamlit/config.toml?raw';

// PDF-safe currency formatter (jsPDF built-in fonts do not include ₹ glyph, so use Rs. / INR cleanly)
function pdfMoney(amountInInr: number, mode: CurrencyMode): string {
  const isNeg = amountInInr < 0;
  const absVal = Math.abs(amountInInr);
  let str = '';
  if (mode === 'INR_LAKHS') {
    str = `Rs. ${(absVal / 100000).toLocaleString('en-IN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} L`;
  } else if (mode === 'INR_CRORES') {
    str = `Rs. ${(absVal / 10000000).toLocaleString('en-IN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} Cr`;
  } else if (mode === 'USD') {
    str = `$ ${Math.round(absVal / 84).toLocaleString('en-US')}`;
  } else {
    str = `Rs. ${Math.round(absVal).toLocaleString('en-IN')}`;
  }
  return isNeg ? `(${str})` : str;
}

function drawSlideChrome(
  doc: jsPDF,
  slideNumber: number,
  totalSlides: number,
  title: string,
  subtitle: string,
  profile: CapstoneProfile
) {
  const w = doc.internal.pageSize.getWidth();
  const h = doc.internal.pageSize.getHeight();

  // Soft Mint-White-Blue top header band
  doc.setFillColor(238, 249, 244); // light mint
  doc.rect(0, 0, w * 0.55, 26, 'F');
  doc.setFillColor(238, 245, 255); // light blue
  doc.rect(w * 0.55, 0, w * 0.45, 26, 'F');

  // Accent hairline
  doc.setDrawColor(15, 118, 110); // emerald-700
  doc.setLineWidth(0.6);
  doc.line(14, 26, w - 14, 26);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(15);
  doc.setTextColor(15, 41, 38);
  doc.text(title, 14, 13);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(71, 85, 105);
  doc.text(subtitle, 14, 20);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.5);
  doc.setTextColor(15, 118, 110);
  doc.text('ICAI AICA LEVEL-2 CAPSTONE', w - 14, 13, {align: 'right'});
  doc.setFont('helvetica', 'normal');
  doc.setTextColor(71, 85, 105);
  doc.text(
    `${profile.companyName}  |  ${profile.financialYear}`,
    w - 14,
    20,
    {align: 'right'}
  );

  // Clean Footer
  doc.setDrawColor(215, 232, 226);
  doc.setLineWidth(0.3);
  doc.line(14, h - 12, w - 14, h - 12);
  doc.setFontSize(8);
  doc.setTextColor(100, 116, 139);
  doc.text(
    `Prepared by: ${profile.studentName} (${profile.icaiRegNo})  ·  Batch: ${profile.batchName}`,
    14,
    h - 6.5
  );
  doc.text(`Slide ${slideNumber} of ${totalSlides}`, w - 14, h - 6.5, {
    align: 'right',
  });
}

export function buildPresentationPDF(
  profile: CapstoneProfile,
  pnl: ComputedPnL,
  bs: BalanceSheetResult,
  trends: MonthlyTrendPoint[],
  ratios: FinancialRatios,
  currency: CurrencyMode
): jsPDF {
  const doc = new jsPDF({orientation: 'landscape', unit: 'mm', format: 'a4'});
  const w = doc.internal.pageSize.getWidth(); // 297
  const h = doc.internal.pageSize.getHeight(); // 210
  const totalSlides = 7;

  // SLIDE 1: COVER SLIDE
  doc.setFillColor(242, 251, 246); // light green tint
  doc.rect(0, 0, w * 0.58, h, 'F');
  doc.setFillColor(239, 246, 255); // light blue tint
  doc.rect(w * 0.58, 0, w * 0.42, h, 'F');

  // Crisp inner white card
  doc.setFillColor(255, 255, 255);
  doc.setDrawColor(209, 231, 222);
  doc.setLineWidth(0.5);
  doc.roundedRect(16, 18, w - 32, h - 36, 4, 4, 'FD');

  // Emerald top accent stripe inside cover card
  doc.setFillColor(15, 118, 110);
  doc.rect(16, 18, w - 32, 3.5, 'F');

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(10);
  doc.setTextColor(15, 118, 110);
  doc.text('INSTITUTE OF CHARTERED ACCOUNTANTS OF INDIA (ICAI)  ·  AICA LEVEL-2 CAPSTONE', 28, 38);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(26);
  doc.setTextColor(15, 41, 38);
  doc.text('FinLedger MIS Interactive Dashboard', 28, 56);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(13);
  doc.setTextColor(51, 65, 85);
  doc.text(
    'Automated Trial Balance Ingestion, Schedule III Financial Statements & Monthly Budget Variance Analytics',
    28,
    67,
    {maxWidth: w - 60}
  );

  // Two clean info panels on cover
  doc.setFillColor(244, 251, 248);
  doc.setDrawColor(213, 231, 225);
  doc.roundedRect(28, 86, 118, 70, 2.5, 2.5, 'FD');

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(10);
  doc.setTextColor(15, 118, 110);
  doc.text('CANDIDATE & SUBMISSION DETAILS', 35, 96);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);
  doc.setTextColor(30, 41, 59);
  const metaLeft = [
    `Candidate Name: ${profile.studentName}`,
    `ICAI Reg. / Mem. No.: ${profile.icaiRegNo}`,
    `AICA Batch: ${profile.batchName}`,
    `Faculty Mentor: ${profile.facultyMentor}`,
  ];
  metaLeft.forEach((line, idx) => doc.text(line, 35, 108 + idx * 10));

  doc.setFillColor(239, 246, 255);
  doc.setDrawColor(203, 224, 247);
  doc.roundedRect(154, 86, 115, 70, 2.5, 2.5, 'FD');

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(10);
  doc.setTextColor(3, 105, 161);
  doc.text('EVALUATED ENTITY SNAPSHOT', 161, 96);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);
  doc.setTextColor(30, 41, 59);
  const metaRight = [
    `Entity: ${profile.companyName}`,
    `Financial Year: ${profile.financialYear}`,
    `Revenue: ${pdfMoney(pnl.totals.revenueActual, currency)}`,
    `Net Profit (PAT): ${pdfMoney(pnl.totals.netProfitActual, currency)}`,
  ];
  metaRight.forEach((line, idx) => doc.text(line, 161, 108 + idx * 10));

  doc.setFontSize(8.5);
  doc.setTextColor(100, 116, 139);
  doc.text(
    `Generated on ${new Date().toLocaleDateString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    })}  ·  Reporting Scale: ${currency.replace('_', ' ')}`,
    28,
    174
  );

  // SLIDE 2: OBJECTIVES & ARCHITECTURE
  doc.addPage();
  drawSlideChrome(
    doc,
    2,
    totalSlides,
    'Project Objectives & System Architecture',
    'End-to-end automated pipeline from raw Trial Balance to executive MIS & Variance Analytics',
    profile
  );

  const pillars = [
    {
      head: '01. Trial Balance Ingestion',
      body: 'Parses Excel (.xlsx / .xls) and CSV Trial Balances exported from Tally, Zoho Books, or SAP. Automatically validates Debit = Credit parity and classifies ledgers into 21 Schedule III groups.',
      bg: [242, 251, 246] as [number, number, number],
      accent: [15, 118, 110] as [number, number, number],
    },
    {
      head: '02. Statutory Statements Engine',
      body: 'Computes Schedule III Profit & Loss (Gross Profit, EBITDA, PBT, PAT) and links Net Profit dynamically into Reserves & Surplus on the Balance Sheet for guaranteed double-entry balance.',
      bg: [239, 246, 255] as [number, number, number],
      accent: [3, 105, 161] as [number, number, number],
    },
    {
      head: '03. Editable Monthly Budget',
      body: 'Allows FP&A teams and CAs to manually adjust any P&L budget head across Apr–Mar or apply annual target multipliers with instantaneous variance recalculation.',
      bg: [242, 251, 246] as [number, number, number],
      accent: [15, 118, 110] as [number, number, number],
    },
    {
      head: '04. Monthly Trends & Governance',
      body: 'Visualizes 12-month Actual vs. Budget performance, Favorable/Unfavorable variance drivers, liquidity & solvency ratios, and exports audit-ready PDF & Excel packs.',
      bg: [239, 246, 255] as [number, number, number],
      accent: [3, 105, 161] as [number, number, number],
    },
  ];

  pillars.forEach((p, idx) => {
    const col = idx % 2;
    const row = Math.floor(idx / 2);
    const x = 14 + col * 136;
    const y = 36 + row * 74;
    doc.setFillColor(...p.bg);
    doc.setDrawColor(213, 229, 224);
    doc.roundedRect(x, y, 130, 66, 2.5, 2.5, 'FD');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(12);
    doc.setTextColor(...p.accent);
    doc.text(p.head, x + 8, y + 14);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9.5);
    doc.setTextColor(30, 41, 59);
    doc.text(p.body, x + 8, y + 24, {maxWidth: 114, lineHeightFactor: 1.45});
  });

  // SLIDE 3: EXECUTIVE KPI & RATIO SUMMARY
  doc.addPage();
  drawSlideChrome(
    doc,
    3,
    totalSlides,
    'Executive Financial Summary & Ratios',
    `Key performance indicators and financial health ratios for ${profile.companyName}`,
    profile
  );

  const kpiCards = [
    {
      label: 'Revenue from Operations',
      val: pdfMoney(pnl.totals.revenueActual, currency),
      sub: `Budget: ${pdfMoney(pnl.totals.revenueBudget, currency)}`,
      bg: [242, 251, 246] as [number, number, number],
    },
    {
      label: 'EBITDA & Margin',
      val: pdfMoney(pnl.totals.ebitdaActual, currency),
      sub: `Margin: ${ratios.ebitdaMarginPct.toFixed(1)}%  |  Bgt: ${pdfMoney(pnl.totals.ebitdaBudget, currency)}`,
      bg: [239, 246, 255] as [number, number, number],
    },
    {
      label: 'Net Profit (PAT)',
      val: pdfMoney(pnl.totals.netProfitActual, currency),
      sub: `Net Margin: ${ratios.netProfitMarginPct.toFixed(1)}%  |  Bgt: ${pdfMoney(pnl.totals.netProfitBudget, currency)}`,
      bg: [242, 251, 246] as [number, number, number],
    },
    {
      label: 'Balance Sheet Size',
      val: pdfMoney(bs.assets.total, currency),
      sub: bs.isBalanced ? 'Reconciled (Assets = Eq. + Liab.)' : 'Out of balance',
      bg: [239, 246, 255] as [number, number, number],
    },
  ];

  kpiCards.forEach((k, idx) => {
    const x = 14 + idx * 68;
    doc.setFillColor(...k.bg);
    doc.setDrawColor(213, 229, 224);
    doc.roundedRect(x, 35, 64, 42, 2, 2, 'FD');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(8.5);
    doc.setTextColor(71, 85, 105);
    doc.text(k.label, x + 5, 45);

    doc.setFontSize(13.5);
    doc.setTextColor(15, 41, 38);
    doc.text(k.val, x + 5, 57);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(7.5);
    doc.setTextColor(15, 118, 110);
    doc.text(k.sub, x + 5, 68, {maxWidth: 54});
  });

  autoTable(doc, {
    startY: 88,
    margin: {left: 14, right: 14},
    head: [['Financial Ratio / Health Metric', 'Computed Value', 'Benchmark / Interpretation']],
    body: [
      ['Gross Profit Margin', `${ratios.grossMarginPct.toFixed(2)}%`, 'Measures direct production/service efficiency'],
      ['EBITDA Margin', `${ratios.ebitdaMarginPct.toFixed(2)}%`, 'Operating cash profitability before financing & tax'],
      ['Net Profit Margin (PAT %)', `${ratios.netProfitMarginPct.toFixed(2)}%`, 'Bottom-line profitability after all charges'],
      ['Current Ratio', `${ratios.currentRatio.toFixed(2)}x`, ratios.currentRatio >= 1.33 ? 'Healthy short-term liquidity (>= 1.33x)' : 'Monitor short-term working capital'],
      ['Quick Ratio (Acid Test)', `${ratios.quickRatio.toFixed(2)}x`, 'Immediate liquidity excluding inventory'],
      ['Debt-to-Equity Ratio', `${ratios.debtToEquity.toFixed(2)}x`, ratios.debtToEquity <= 1.0 ? 'Conservative capital leverage' : 'Elevated leverage'],
      ['Return on Equity (ROE)', `${ratios.returnOnEquityPct.toFixed(2)}%`, 'Return generated on shareholders’ funds'],
      ['Net Working Capital', pdfMoney(ratios.workingCapital, currency), 'Current Assets minus Current Liabilities'],
    ],
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 9},
    styles: {fontSize: 8.5, cellPadding: 2.5},
    alternateRowStyles: {fillColor: [246, 251, 249]},
  });

  // SLIDE 4: PROFIT & LOSS STATEMENT (ACTUAL VS BUDGET)
  doc.addPage();
  drawSlideChrome(
    doc,
    4,
    totalSlides,
    'Statement of Profit & Loss (Actual vs. Budget)',
    `Schedule III MIS Profit & Loss with Variance Analysis (${profile.financialYear})`,
    profile
  );

  autoTable(doc, {
    startY: 32,
    margin: {left: 14, right: 14},
    head: [['Particulars', 'Actual', 'Budget', 'Variance', 'Var %', 'Status']],
    body: pnl.rows.map((r) => [
      r.label,
      pdfMoney(r.actual, currency),
      pdfMoney(r.budget, currency),
      pdfMoney(r.variance, currency),
      `${r.variancePct >= 0 ? '+' : ''}${r.variancePct.toFixed(1)}%`,
      r.status,
    ]),
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8, cellPadding: 2.1},
    columnStyles: {
      1: {halign: 'right'},
      2: {halign: 'right'},
      3: {halign: 'right'},
      4: {halign: 'right'},
      5: {halign: 'center'},
    },
    didParseCell: (data) => {
      const rowData = pnl.rows[data.row.index];
      if (data.section === 'body' && rowData) {
        if (rowData.type === 'subtotal' || rowData.type === 'total') {
          data.cell.styles.fontStyle = 'bold';
          data.cell.styles.fillColor =
            rowData.type === 'total' ? [232, 247, 239] : [239, 246, 255];
        }
        if (data.column.index === 5) {
          if (rowData.status === 'Favorable') data.cell.styles.textColor = [22, 163, 74];
          if (rowData.status === 'Unfavorable') data.cell.styles.textColor = [220, 38, 38];
        }
      }
    },
  });

  // SLIDE 5: BALANCE SHEET SUMMARY
  doc.addPage();
  drawSlideChrome(
    doc,
    5,
    totalSlides,
    'Balance Sheet Summary (Schedule III Format)',
    `As at end of ${profile.financialYear}  ·  ${bs.isBalanced ? 'Reconciled' : 'Check Imbalance'}`,
    profile
  );

  const bsLeftBody = [
    [{content: bs.equityAndLiabilities.shareholdersFunds.title, colSpan: 2, styles: {fontStyle: 'bold', fillColor: [232, 247, 239]}}],
    ...bs.equityAndLiabilities.shareholdersFunds.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: bs.equityAndLiabilities.nonCurrentLiabilities.title, colSpan: 2, styles: {fontStyle: 'bold', fillColor: [232, 247, 239]}}],
    ...bs.equityAndLiabilities.nonCurrentLiabilities.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: bs.equityAndLiabilities.currentLiabilities.title, colSpan: 2, styles: {fontStyle: 'bold', fillColor: [232, 247, 239]}}],
    ...bs.equityAndLiabilities.currentLiabilities.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: 'TOTAL EQUITY & LIABILITIES', styles: {fontStyle: 'bold', fillColor: [209, 242, 228]}}, {content: pdfMoney(bs.equityAndLiabilities.total, currency), styles: {fontStyle: 'bold', fillColor: [209, 242, 228]}}],
  ];

  const bsRightBody = [
    [{content: bs.assets.nonCurrentAssets.title, colSpan: 2, styles: {fontStyle: 'bold', fillColor: [239, 246, 255]}}],
    ...bs.assets.nonCurrentAssets.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: bs.assets.currentAssets.title, colSpan: 2, styles: {fontStyle: 'bold', fillColor: [239, 246, 255]}}],
    ...bs.assets.currentAssets.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: 'TOTAL ASSETS', styles: {fontStyle: 'bold', fillColor: [219, 234, 254]}}, {content: pdfMoney(bs.assets.total, currency), styles: {fontStyle: 'bold', fillColor: [219, 234, 254]}}],
  ];

  autoTable(doc, {
    startY: 34,
    margin: {left: 14, right: 152},
    head: [['Equity & Liabilities', 'Amount']],
    body: bsLeftBody as unknown as string[][],
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8, cellPadding: 2.2},
    columnStyles: {1: {halign: 'right'}},
  });

  autoTable(doc, {
    startY: 34,
    margin: {left: 152, right: 14},
    head: [['Assets', 'Amount']],
    body: bsRightBody as unknown as string[][],
    theme: 'grid',
    headStyles: {fillColor: [3, 105, 161], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8, cellPadding: 2.2},
    columnStyles: {1: {halign: 'right'}},
  });

  // SLIDE 6: 12-MONTH REVENUE & PAT TREND CHART + TABLE
  doc.addPage();
  drawSlideChrome(
    doc,
    6,
    totalSlides,
    'Monthly Trends: Actual vs. Budget & Variance',
    '12-Month Revenue Trajectory (Apr–Mar) and Monthly Net Profit Variance',
    profile
  );

  // Draw crisp vector bar chart in top half (y: 34 to 104)
  const chartX = 22;
  const chartY = 38;
  const chartW = w - 38;
  const chartH = 56;
  const maxVal = Math.max(
    1,
    ...trends.map((t) => Math.max(t.revenueActual, t.revenueBudget))
  );

  doc.setFillColor(250, 253, 252);
  doc.setDrawColor(213, 229, 224);
  doc.roundedRect(14, 32, w - 28, 74, 2, 2, 'FD');

  // Legend
  doc.setFillColor(15, 118, 110);
  doc.rect(w - 92, 36, 4, 3, 'F');
  doc.setFontSize(7.5);
  doc.setTextColor(30, 41, 59);
  doc.text('Actual Revenue', w - 86, 38.5);
  doc.setFillColor(56, 189, 248);
  doc.rect(w - 52, 36, 4, 3, 'F');
  doc.text('Budgeted Revenue', w - 46, 38.5);

  // Baseline
  doc.setDrawColor(148, 163, 184);
  doc.line(chartX, chartY + chartH, chartX + chartW, chartY + chartH);

  const slotW = chartW / trends.length;
  trends.forEach((t, idx) => {
    const bx = chartX + idx * slotW + 3;
    const barW = (slotW - 8) / 2;
    const hA = Math.max(1, (t.revenueActual / maxVal) * (chartH - 6));
    const hB = Math.max(1, (t.revenueBudget / maxVal) * (chartH - 6));

    doc.setFillColor(15, 118, 110);
    doc.rect(bx, chartY + chartH - hA, barW, hA, 'F');

    doc.setFillColor(56, 189, 248);
    doc.rect(bx + barW + 1, chartY + chartH - hB, barW, hB, 'F');

    doc.setFontSize(7.5);
    doc.setTextColor(71, 85, 105);
    doc.text(t.month, bx + barW, chartY + chartH + 5, {align: 'center'});
  });

  autoTable(doc, {
    startY: 112,
    margin: {left: 14, right: 14},
    head: [
      ['Metric', ...trends.map((t) => t.month)],
    ],
    body: [
      ['Rev Actual', ...trends.map((t) => pdfMoney(t.revenueActual, currency).replace('Rs. ', ''))],
      ['Rev Budget', ...trends.map((t) => pdfMoney(t.revenueBudget, currency).replace('Rs. ', ''))],
      ['Rev Var %', ...trends.map((t) => `${t.revenueVariancePct >= 0 ? '+' : ''}${t.revenueVariancePct.toFixed(1)}%`)],
      ['PAT Actual', ...trends.map((t) => pdfMoney(t.patActual, currency).replace('Rs. ', ''))],
      ['PAT Budget', ...trends.map((t) => pdfMoney(t.patBudget, currency).replace('Rs. ', ''))],
    ],
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 7},
    styles: {fontSize: 6.8, cellPadding: 1.6, halign: 'right'},
    columnStyles: {0: {halign: 'left', fontStyle: 'bold'}},
  });

  // SLIDE 7: KEY INSIGHTS & RECOMMENDATIONS
  doc.addPage();
  drawSlideChrome(
    doc,
    7,
    totalSlides,
    'Analytical Insights & Management Recommendations',
    'Data-driven variance takeaways and strategic actions derived from the current MIS dataset',
    profile
  );

  const revVar = pnl.totals.revenueActual - pnl.totals.revenueBudget;
  const patVar = pnl.totals.netProfitActual - pnl.totals.netProfitBudget;
  const bestMonth = [...trends].sort((a, b) => b.revenueVariance - a.revenueVariance)[0];
  const worstMonth = [...trends].sort((a, b) => a.revenueVariance - b.revenueVariance)[0];

  const insights = [
    {
      title: '1. Top-Line & Margin Execution',
      text: `Revenue from Operations closed at ${pdfMoney(pnl.totals.revenueActual, currency)} against a budget of ${pdfMoney(pnl.totals.revenueBudget, currency)}, delivering a ${revVar >= 0 ? 'favorable' : 'unfavorable'} variance of ${pdfMoney(revVar, currency)}. Gross Margin stands at ${ratios.grossMarginPct.toFixed(1)}% and EBITDA Margin at ${ratios.ebitdaMarginPct.toFixed(1)}%.`,
    },
    {
      title: '2. Bottom-Line & Cost Discipline',
      text: `Net Profit (PAT) reached ${pdfMoney(pnl.totals.netProfitActual, currency)} vs. budgeted ${pdfMoney(pnl.totals.netProfitBudget, currency)} (variance: ${pdfMoney(patVar, currency)}). Manual budget sensitivity allows continuous cost-center tracking across Employee, Direct, and Admin heads.`,
    },
    {
      title: '3. Monthly Seasonality & Peak Variance',
      text: `Strongest monthly outperformance occurred in ${bestMonth?.month ?? 'N/A'} (${bestMonth ? `${bestMonth.revenueVariancePct >= 0 ? '+' : ''}${bestMonth.revenueVariancePct.toFixed(1)}%` : '0%'} vs. budget), while ${worstMonth?.month ?? 'N/A'} recorded the lowest variance (${worstMonth ? `${worstMonth.revenueVariancePct.toFixed(1)}%` : '0%'}).`,
    },
    {
      title: '4. Balance Sheet Strength & Governance',
      text: `Current Ratio is ${ratios.currentRatio.toFixed(2)}x with Debt-to-Equity at ${ratios.debtToEquity.toFixed(2)}x and ROE of ${ratios.returnOnEquityPct.toFixed(1)}%. Automated Trial Balance to Schedule III linkage eliminates manual spreadsheet reconciliation risk.`,
    },
  ];

  insights.forEach((item, idx) => {
    const y = 36 + idx * 36;
    doc.setFillColor(idx % 2 === 0 ? 242 : 239, idx % 2 === 0 ? 251 : 246, idx % 2 === 0 ? 246 : 255);
    doc.setDrawColor(213, 229, 224);
    doc.roundedRect(14, y, w - 28, 30, 2, 2, 'FD');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10.5);
    doc.setTextColor(idx % 2 === 0 ? 15 : 3, idx % 2 === 0 ? 118 : 105, idx % 2 === 0 ? 110 : 161);
    doc.text(item.title, 20, y + 9.5);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9.2);
    doc.setTextColor(30, 41, 59);
    doc.text(item.text, 20, y + 17.5, {maxWidth: w - 42, lineHeightFactor: 1.4});
  });

  return doc;
}

export function buildFinancialStatementsPDF(
  profile: CapstoneProfile,
  pnl: ComputedPnL,
  bs: BalanceSheetResult,
  ratios: FinancialRatios,
  currency: CurrencyMode
): jsPDF {
  const doc = new jsPDF({orientation: 'portrait', unit: 'mm', format: 'a4'});
  const w = doc.internal.pageSize.getWidth();

  doc.setFillColor(238, 249, 244);
  doc.rect(0, 0, w, 30, 'F');
  doc.setDrawColor(15, 118, 110);
  doc.setLineWidth(0.6);
  doc.line(14, 30, w - 14, 30);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(15);
  doc.setTextColor(15, 41, 38);
  doc.text(profile.companyName, 14, 13);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(71, 85, 105);
  doc.text(
    `Schedule III Financial Statements & Budget Variance Report  |  ${profile.financialYear}`,
    14,
    20
  );
  doc.text(
    `Prepared by: ${profile.studentName} (${profile.icaiRegNo})`,
    14,
    26
  );

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.setTextColor(15, 118, 110);
  doc.text('1. Statement of Profit & Loss (Actual vs. Budget)', 14, 40);

  autoTable(doc, {
    startY: 44,
    margin: {left: 14, right: 14},
    head: [['Particulars', 'Actual', 'Budget', 'Variance', 'Var %', 'Status']],
    body: pnl.rows.map((r) => [
      r.label,
      pdfMoney(r.actual, currency),
      pdfMoney(r.budget, currency),
      pdfMoney(r.variance, currency),
      `${r.variancePct >= 0 ? '+' : ''}${r.variancePct.toFixed(1)}%`,
      r.status,
    ]),
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8, cellPadding: 2},
    columnStyles: {
      1: {halign: 'right'},
      2: {halign: 'right'},
      3: {halign: 'right'},
      4: {halign: 'right'},
      5: {halign: 'center'},
    },
  });

  doc.addPage();
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.setTextColor(3, 105, 161);
  doc.text('2. Balance Sheet (Schedule III Format)', 14, 18);

  const bsRows = [
    [{content: 'EQUITY & LIABILITIES', colSpan: 2, styles: {fontStyle: 'bold', fillColor: [232, 247, 239]}}],
    ...bs.equityAndLiabilities.shareholdersFunds.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    ...bs.equityAndLiabilities.nonCurrentLiabilities.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    ...bs.equityAndLiabilities.currentLiabilities.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: 'Total Equity & Liabilities', styles: {fontStyle: 'bold'}}, {content: pdfMoney(bs.equityAndLiabilities.total, currency), styles: {fontStyle: 'bold'}}],
    [{content: 'ASSETS', colSpan: 2, styles: {fontStyle: 'bold', fillColor: [239, 246, 255]}}],
    ...bs.assets.nonCurrentAssets.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    ...bs.assets.currentAssets.items.map((i) => [i.label, pdfMoney(i.amount, currency)]),
    [{content: 'Total Assets', styles: {fontStyle: 'bold'}}, {content: pdfMoney(bs.assets.total, currency), styles: {fontStyle: 'bold'}}],
  ];

  autoTable(doc, {
    startY: 22,
    margin: {left: 14, right: 14},
    head: [['Schedule III Line Item', 'Closing Balance']],
    body: bsRows as unknown as string[][],
    theme: 'grid',
    headStyles: {fillColor: [3, 105, 161], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8.2, cellPadding: 2.2},
    columnStyles: {1: {halign: 'right'}},
  });

  const finalY = (doc as unknown as {lastAutoTable?: {finalY: number}}).lastAutoTable?.finalY ?? 180;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.setTextColor(15, 118, 110);
  doc.text('3. Key Financial Ratios', 14, finalY + 12);

  autoTable(doc, {
    startY: finalY + 16,
    margin: {left: 14, right: 14},
    head: [['Ratio', 'Value', 'Ratio', 'Value']],
    body: [
      ['Gross Margin %', `${ratios.grossMarginPct.toFixed(2)}%`, 'Current Ratio', `${ratios.currentRatio.toFixed(2)}x`],
      ['EBITDA Margin %', `${ratios.ebitdaMarginPct.toFixed(2)}%`, 'Quick Ratio', `${ratios.quickRatio.toFixed(2)}x`],
      ['Net Profit Margin %', `${ratios.netProfitMarginPct.toFixed(2)}%`, 'Debt-to-Equity', `${ratios.debtToEquity.toFixed(2)}x`],
      ['Return on Equity', `${ratios.returnOnEquityPct.toFixed(2)}%`, 'Working Capital', pdfMoney(ratios.workingCapital, currency)],
    ],
    theme: 'grid',
    headStyles: {fillColor: [15, 118, 110], textColor: 255, fontSize: 8.5},
    styles: {fontSize: 8.2, cellPadding: 2},
  });

  // Note: formatMoney unused import prevention if needed
  void formatMoney;
  return doc;
}

export async function downloadCapstoneSubmissionZip(params: {
  profile: CapstoneProfile;
  rows: TrialBalanceRow[];
  budget: BudgetPnLMap;
  pnl: ComputedPnL;
  bs: BalanceSheetResult;
  trends: MonthlyTrendPoint[];
  ratios: FinancialRatios;
  currency: CurrencyMode;
}) {
  const {profile, rows, budget, pnl, bs, trends, ratios, currency} = params;
  const zip = new JSZip();

  const docsFolder = zip.folder('01_Project_Documentation');
  docsFolder?.file('README.md', generateReadmeMarkdown(profile));
  docsFolder?.file(
    'ICAI_Capstone_Project_Report.md',
    generateCapstoneReportMarkdown(profile, pnl, bs, ratios, currency)
  );

  const presPdf = buildPresentationPDF(profile, pnl, bs, trends, ratios, currency);
  const presFolder = zip.folder('02_Presentation_Deck');
  presFolder?.file('AICA_Level2_MIS_Presentation.pdf', presPdf.output('arraybuffer'));

  const stmtPdf = buildFinancialStatementsPDF(profile, pnl, bs, ratios, currency);
  const stmtFolder = zip.folder('03_Financial_Reports');
  stmtFolder?.file('Schedule_III_MIS_Financial_Statements.pdf', stmtPdf.output('arraybuffer'));

  const dataFolder = zip.folder('04_Trial_Balance_Data');
  dataFolder?.file(
    'Sample_Trial_Balance.xlsx',
    workbookToArrayBuffer(buildTrialBalanceWorkbook(rows, true))
  );
  dataFolder?.file(
    'Budget_PnL_Schedule.xlsx',
    workbookToArrayBuffer(buildBudgetWorkbook(budget))
  );

  const guideFolder = zip.folder('05_Submission_Checklist');
  guideFolder?.file('GDrive_and_GitHub_Guide.txt', generateGDriveGuideText(profile));

  const pythonFolder = zip.folder('06_Python_Offline_App');
  pythonFolder?.file('app.py', pythonAppPy);
  pythonFolder?.file('requirements.txt', pythonRequirementsTxt);
  pythonFolder?.file('README_PYTHON.md', pythonReadmeMd);
  pythonFolder?.file('run_offline.bat', pythonRunBat);
  pythonFolder?.folder('.streamlit')?.file('config.toml', pythonStreamlitConfig);

  const blob = await zip.generateAsync({type: 'blob'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const safeName = profile.studentName.replace(/[^a-zA-Z0-9]+/g, '_') || 'Candidate';
  a.href = url;
  a.download = `ICAI_AICA_L2_Capstone_${safeName}.zip`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
