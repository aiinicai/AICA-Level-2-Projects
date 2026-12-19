import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import {
  AdvisorNarrative,
  AgeingAnalysis,
  CashFlowSummary,
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  RatioResult,
  WarningSignal,
} from '../types/financial';
import {
  escapeCsvCell,
  formatDateIN,
  formatDays,
  formatINR,
  formatPercent,
  formatRatio,
  UNIT_LABEL,
} from '../utils/formatters';
import { ComputedRatioBundle } from '../engines/financialEngine';

/**
 * Standard jsPDF built-in Helvetica uses WinAnsiEncoding, which lacks glyphs for
 * Unicode Rupee (U+20B9) and mathematical minus (U+2212). Convert them cleanly
 * for readable banking PDF exports across all viewers.
 */
export function toPdfSafeText(text: string): string {
  return text
    .replace(/₹\s?/g, 'INR ')
    .replace(/−/g, '-')
    .replace(/–/g, '-')
    .replace(/—/g, '-')
    .replace(/÷/g, '/')
    .replace(/×/g, 'x')
    .replace(/≥/g, '>=')
    .replace(/≤/g, '<=')
    .replace(/→/g, '->')
    .replace(/·/g, '|');
}

export function pdfINR(
  amountInRupees: number | null | undefined,
  unit: DisplayUnit
): string {
  return toPdfSafeText(formatINR(amountInRupees, unit));
}

export function buildRatiosCsv(
  companyName: string,
  currentFy: string,
  previousFy: string | null,
  ratios: RatioResult[],
  unit: DisplayUnit
): string {
  const headers = [
    'Company',
    'Financial Year',
    'Category',
    'Ratio',
    `Current (${currentFy})`,
    `Previous (${previousFy ?? 'N/A'})`,
    'Change',
    'Status',
    'Approximation Note',
    'Formula',
    'Inputs Used',
    'Interpretation',
  ];

  const fmtVal = (r: RatioResult, v: number | null) => {
    if (v === null) return 'Not Available';
    if (r.unit === 'percent') return formatPercent(v);
    if (r.unit === 'days') return formatDays(v);
    if (r.unit === 'currency') return formatINR(v, unit, { showSymbol: false });
    return formatRatio(v);
  };

  const rows = ratios.map((r) => [
    companyName,
    currentFy,
    r.category,
    r.name,
    fmtVal(r, r.currentValue),
    fmtVal(r, r.previousValue),
    r.change === null ? 'Not Available' : fmtVal(r, r.change),
    r.status,
    r.usesClosingApprox ? 'Closing-balance approximation' : r.unavailableReason ?? '',
    r.formula,
    r.inputsUsed,
    r.interpretation,
  ]);

  return [
    headers.map(escapeCsvCell).join(','),
    ...rows.map((r) => r.map(escapeCsvCell).join(',')),
  ].join('\n');
}

export function downloadFinancialReportPdf(params: {
  profile: CompanyProfile;
  current: FinancialStatement;
  previous: FinancialStatement | null;
  bundle: ComputedRatioBundle;
  warnings: WarningSignal[];
  debtors: AgeingAnalysis;
  creditors: AgeingAnalysis;
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  narrative: AdvisorNarrative;
  unit: DisplayUnit;
}) {
  const {
    profile,
    current,
    previous,
    bundle,
    warnings,
    debtors,
    creditors,
    baseCashFlow,
    downsideCashFlow,
    narrative,
    unit,
  } = params;

  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 14;
  let y = 16;

  const safeUnitLabel = toPdfSafeText(UNIT_LABEL[unit]);

  const addHeaderBar = (title: string) => {
    if (y > 265) {
      doc.addPage();
      y = 16;
    }
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(11);
    doc.setTextColor(15, 23, 42);
    doc.text(toPdfSafeText(title), margin, y);
    y += 1.8;
    doc.setDrawColor(15, 118, 110);
    doc.setLineWidth(0.45);
    doc.line(margin, y, pageWidth - margin, y);
    y += 5;
  };

  // Title banner
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, pageWidth, 34, 'F');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(15);
  doc.setTextColor(255, 255, 255);
  doc.text('MSME Financial Health & Early Warning Report', margin, 14);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(203, 213, 225);
  doc.text(
    toPdfSafeText(`${profile.name}  |  ${current.financialYear}  |  Figures in ${safeUnitLabel}`),
    margin,
    22
  );
  doc.text(
    `Analysis Date: ${formatDateIN(profile.analysisDate)}  |  Generated: ${formatDateIN(new Date().toISOString())}`,
    margin,
    28
  );

  y = 43;

  // 1. Company Overview & Executive Summary
  addHeaderBar('1. Company Overview & Executive Summary');
  autoTable(doc, {
    startY: y,
    theme: 'plain',
    margin: { left: margin, right: margin },
    styles: { fontSize: 8.5, cellPadding: 1.5, textColor: [30, 41, 59] },
    columnStyles: { 0: { fontStyle: 'bold', cellWidth: 42 }, 2: { fontStyle: 'bold', cellWidth: 38 } },
    body: [
      ['Company Name', toPdfSafeText(profile.name), 'Constitution', toPdfSafeText(profile.constitution)],
      ['Industry', toPdfSafeText(profile.industry), 'State', toPdfSafeText(profile.state)],
      ['Financial Year', current.financialYear, 'Display Unit', safeUnitLabel],
      ['Narrative Source', toPdfSafeText(narrative.modelLabel), 'Demo Dataset', profile.isDemo ? 'Yes (Fictional)' : 'No'],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 5;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(51, 65, 85);
  const summaryLines = doc.splitTextToSize(
    toPdfSafeText(narrative.executiveSummary),
    pageWidth - margin * 2
  );
  doc.text(summaryLines, margin, y);
  y += summaryLines.length * 4.4 + 5;

  // 2. Profit & Loss Comparative
  addHeaderBar('2. Profit & Loss Statement');
  const p = bundle.previousDerivedPnL;
  const c = bundle.currentDerivedPnL;
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 8 },
    styles: { fontSize: 8, cellPadding: 2 },
    columnStyles: { 1: { halign: 'right' }, 2: { halign: 'right' } },
    head: [['Particulars', current.financialYear, previous?.financialYear ?? 'Prior FY']],
    body: [
      ['Revenue from Operations', pdfINR(current.pnl.revenueFromOperations, unit), pdfINR(previous?.pnl.revenueFromOperations, unit)],
      ['Other Income', pdfINR(current.pnl.otherIncome, unit), pdfINR(previous?.pnl.otherIncome, unit)],
      ['Cost of Goods Sold', pdfINR(current.pnl.costOfGoodsSold, unit), pdfINR(previous?.pnl.costOfGoodsSold, unit)],
      ['Employee Expenses', pdfINR(current.pnl.employeeExpenses, unit), pdfINR(previous?.pnl.employeeExpenses, unit)],
      ['Other Operating Expenses', pdfINR(current.pnl.otherOperatingExpenses, unit), pdfINR(previous?.pnl.otherOperatingExpenses, unit)],
      ['EBITDA', pdfINR(c.ebitda, unit), pdfINR(p?.ebitda, unit)],
      ['Depreciation', pdfINR(current.pnl.depreciation, unit), pdfINR(previous?.pnl.depreciation, unit)],
      ['Interest', pdfINR(current.pnl.interest, unit), pdfINR(previous?.pnl.interest, unit)],
      ['Profit Before Tax', pdfINR(c.pbt, unit), pdfINR(p?.pbt, unit)],
      ['Tax', pdfINR(current.pnl.tax, unit), pdfINR(previous?.pnl.tax, unit)],
      ['Profit After Tax', pdfINR(c.pat, unit), pdfINR(p?.pat, unit)],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 7;

  // 3. Balance Sheet Comparative
  addHeaderBar('3. Balance Sheet Summary & Reconciliation');
  const cb = bundle.currentDerivedBS;
  const pb = bundle.previousDerivedBS;
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 8 },
    styles: { fontSize: 8, cellPadding: 2 },
    columnStyles: { 1: { halign: 'right' }, 2: { halign: 'right' } },
    head: [['Line Item', current.financialYear, previous?.financialYear ?? 'Prior FY']],
    body: [
      ['Net Worth (Capital + Reserves)', pdfINR(cb.netWorth, unit), pdfINR(pb?.netWorth, unit)],
      ['Total Debt (LT + ST Borrowings)', pdfINR(cb.totalDebt, unit), pdfINR(pb?.totalDebt, unit)],
      ['Total Current Liabilities', pdfINR(cb.totalCurrentLiabilities, unit), pdfINR(pb?.totalCurrentLiabilities, unit)],
      ['Total Equity & Liabilities', pdfINR(cb.totalEquityAndLiabilities, unit), pdfINR(pb?.totalEquityAndLiabilities, unit)],
      ['Total Non-Current Assets', pdfINR(cb.totalNonCurrentAssets, unit), pdfINR(pb?.totalNonCurrentAssets, unit)],
      ['Total Current Assets', pdfINR(cb.totalCurrentAssets, unit), pdfINR(pb?.totalCurrentAssets, unit)],
      ['Total Assets', pdfINR(cb.totalAssets, unit), pdfINR(pb?.totalAssets, unit)],
      ['Reconciliation Difference', pdfINR(cb.difference, unit), pdfINR(pb?.difference, unit)],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 7;

  // 4. Financial Ratios
  doc.addPage();
  y = 16;
  addHeaderBar('4. Financial Ratio Analysis');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.5 },
    styles: { fontSize: 7.3, cellPadding: 1.8 },
    columnStyles: { 2: { halign: 'right' }, 3: { halign: 'right' }, 4: { halign: 'center' } },
    head: [['Category', 'Ratio', current.financialYear, previous?.financialYear ?? 'Prior', 'Status', 'Formula']],
    body: bundle.ratios.map((r) => {
      const fmt = (v: number | null) =>
        v === null
          ? 'N/A'
          : r.unit === 'percent'
          ? formatPercent(v, 1)
          : r.unit === 'days'
          ? formatDays(v)
          : r.unit === 'currency'
          ? pdfINR(v, unit)
          : formatRatio(v);
      return [r.category, r.name, fmt(r.currentValue), fmt(r.previousValue), r.status, toPdfSafeText(r.formula)];
    }),
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 7;

  // 5. Early Warning Signals
  addHeaderBar('5. Early Warning Signals');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.5 },
    styles: { fontSize: 7.2, cellPadding: 1.8 },
    head: [['Rule', 'Level', 'Finding', 'Illustrative Threshold']],
    body: warnings.map((w) => [
      w.ruleName,
      w.level,
      toPdfSafeText(w.reasonForWarning),
      toPdfSafeText(w.thresholdUsed),
    ]),
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 7;

  // 6. Ageing & Cash Flow Summary
  addHeaderBar('6. Debtor / Creditor Ageing & 13-Week Cash Flow');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 118, 110], fontSize: 7.5 },
    styles: { fontSize: 7.6, cellPadding: 1.8 },
    head: [['Metric', 'Debtors (Receivables)', 'Creditors (Payables)']],
    body: [
      ['Total Outstanding', pdfINR(debtors.totalOutstanding, unit), pdfINR(creditors.totalOutstanding, unit)],
      ['Overdue Amount', pdfINR(debtors.totalOverdue, unit), pdfINR(creditors.totalOverdue, unit)],
      ['Overdue %', formatPercent(debtors.overduePct, 1), formatPercent(creditors.overduePct, 1)],
      ['Top 5 Concentration', formatPercent(debtors.top5ConcentrationPct, 1), formatPercent(creditors.top5ConcentrationPct, 1)],
      ['BS Reconciliation Variance', pdfINR(debtors.reconciliationVariance, unit), pdfINR(creditors.reconciliationVariance, unit)],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 5;

  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.5 },
    styles: { fontSize: 7.6, cellPadding: 1.8 },
    head: [['13-Week Forecast Metric (Assumption-Based)', 'Base Case', 'Downside Case']],
    body: [
      ['Total Collections', pdfINR(baseCashFlow.totalCollections, unit), pdfINR(downsideCashFlow.totalCollections, unit)],
      ['Total Payments', pdfINR(baseCashFlow.totalPayments, unit), pdfINR(downsideCashFlow.totalPayments, unit)],
      ['Minimum Cash Balance', pdfINR(baseCashFlow.minimumCashBalance, unit), pdfINR(downsideCashFlow.minimumCashBalance, unit)],
      ['First Deficit Week', baseCashFlow.firstDeficitWeek ? `Week ${baseCashFlow.firstDeficitWeek}` : 'None', downsideCashFlow.firstDeficitWeek ? `Week ${downsideCashFlow.firstDeficitWeek}` : 'None'],
      ['Maximum Funding Gap', pdfINR(baseCashFlow.maximumFundingGap, unit), pdfINR(downsideCashFlow.maximumFundingGap, unit)],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 7;

  // 7. Recommended Actions & Disclaimers
  addHeaderBar('7. Recommended Actions, Assumptions & Limitations');
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.2);
  doc.setTextColor(51, 65, 85);
  const actionsText = toPdfSafeText(
    [
      ...narrative.immediateActions.map((a) => `- ${a}`),
      ...narrative.mediumTermActions.map((a) => `- ${a}`),
      '',
      'Assumptions & Limitations: All thresholds are illustrative analytical assumptions. Cash flow projections are assumption-based. DSCR uses a cash-accrual approximation. This report does not represent a statutory audit opinion or probability of default rating.',
    ].join('\n')
  );
  const actionLines = doc.splitTextToSize(actionsText, pageWidth - margin * 2);
  doc.text(actionLines, margin, y);

  // Page footers
  const pageCount = doc.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFontSize(7.5);
    doc.setTextColor(100, 116, 139);
    doc.text(
      `MSME Financial Health & Early Warning Platform  -  Confidential Analytical Draft  -  Page ${i} of ${pageCount}`,
      margin,
      doc.internal.pageSize.getHeight() - 8
    );
  }

  const safeSlug = profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 40);
  doc.save(`${safeSlug}_${current.financialYear.replace(/\s+/g, '')}_Report.pdf`);
}
