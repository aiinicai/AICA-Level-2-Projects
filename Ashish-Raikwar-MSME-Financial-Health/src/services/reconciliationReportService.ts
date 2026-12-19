import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import { CompanyProfile, DisplayUnit } from '../types/financial';
import {
  CreditAppraisalReport,
  ReconciliationDatasetResult,
  ReconciliationPeriodDraft,
} from '../types/reconciliation';
import {
  escapeCsvCell,
  formatDateIN,
  formatPercent,
  formatRatio,
  UNIT_LABEL,
} from '../utils/formatters';
import { pdfINR, toPdfSafeText } from './reportService';

export function buildReconciliationCsv(
  companyName: string,
  result: ReconciliationDatasetResult,
  draft: ReconciliationPeriodDraft
): string {
  const headers = [
    'Company',
    'Financial Year',
    'Banking Period',
    'Account Scope',
    'Bridge / Section',
    'Line Item / Check',
    'Amount (INR)',
    'Source / Status',
    'Notes / Remarks',
  ];

  const rows: Array<Array<string | number>> = [];

  const pushBridge = (
    name: string,
    bridge: ReconciliationDatasetResult['salesBridge']
  ) => {
    for (const r of bridge.rows) {
      rows.push([
        companyName,
        result.financialYear,
        result.periodLabel,
        result.accountScopeLabel,
        name,
        r.label,
        r.amount ?? '',
        r.source,
        r.note ?? '',
      ]);
    }
    rows.push([
      companyName,
      result.financialYear,
      result.periodLabel,
      result.accountScopeLabel,
      name,
      'BRIDGE STATUS',
      bridge.unexplainedDifference ?? '',
      bridge.status,
      bridge.statusNote,
    ]);
  };

  pushBridge('Sales vs Bank Receipts', result.salesBridge);
  pushBridge('Purchases vs Supplier Payments', result.purchasesBridge);
  pushBridge('Borrowings Reconciliation', result.borrowingsBridge);
  pushBridge('Interest Reconciliation', result.interestBridge);

  for (const adj of draft.adjustments) {
    rows.push([
      companyName,
      result.financialYear,
      result.periodLabel,
      result.accountScopeLabel,
      `Manual Adjustment (${adj.section})`,
      adj.label,
      adj.direction === 'add' ? adj.amount : -adj.amount,
      adj.evidenceRef || 'Manual Entry',
      adj.remark,
    ]);
  }

  for (const item of result.defaultReviewItems) {
    const rev = draft.reviews[item.itemKey];
    rows.push([
      companyName,
      result.financialYear,
      result.periodLabel,
      result.accountScopeLabel,
      `Review Workflow (${item.section})`,
      item.title,
      item.differenceAmount ?? '',
      rev?.status ?? 'Pending',
      rev ? `${rev.explanationCategory}: ${rev.remarks} (Ref: ${rev.supportingReference})` : item.defaultReason,
    ]);
  }

  return [
    headers.map(escapeCsvCell).join(','),
    ...rows.map((r) => r.map(escapeCsvCell).join(',')),
  ].join('\n');
}

export function buildCreditAppraisalPdfDoc(params: {
  profile: CompanyProfile;
  report: CreditAppraisalReport;
  reconciliation: ReconciliationDatasetResult;
  unit: DisplayUnit;
}): jsPDF {
  const { profile, report, reconciliation, unit } = params;
  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 14;
  const contentWidth = pageWidth - margin * 2;
  const safeUnit = toPdfSafeText(UNIT_LABEL[unit]);
  let y = 16;

  const ensureSpace = (neededMm: number) => {
    if (y + neededMm > 276) {
      doc.addPage();
      y = 16;
    }
  };

  const section = (title: string) => {
    ensureSpace(16);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10);
    doc.setTextColor(15, 23, 42);
    doc.text(toPdfSafeText(title), margin, y);
    y += 1.6;
    doc.setDrawColor(15, 118, 110);
    doc.setLineWidth(0.45);
    doc.line(margin, y, pageWidth - margin, y);
    y += 4.5;
  };

  const paragraph = (text: string) => {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.2);
    doc.setTextColor(51, 65, 85);
    const lines = doc.splitTextToSize(toPdfSafeText(text || 'Not available.'), contentWidth);
    const height = lines.length * 3.8 + 3;
    ensureSpace(Math.min(height, 40));
    for (const line of lines) {
      ensureSpace(5);
      doc.text(line, margin, y);
      y += 3.8;
    }
    y += 2.5;
  };

  const bullets = (items: string[]) => {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8);
    doc.setTextColor(51, 65, 85);
    for (const item of items) {
      const lines = doc.splitTextToSize(`- ${toPdfSafeText(item)}`, contentWidth - 2);
      ensureSpace(lines.length * 3.8 + 2);
      for (const line of lines) {
        doc.text(line, margin + 1, y);
        y += 3.7;
      }
      y += 1;
    }
    y += 2;
  };

  // Cover banner
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, pageWidth, 34, 'F');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(14.5);
  doc.setTextColor(255, 255, 255);
  doc.text('MSME Credit Appraisal Report', margin, 13.5);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(203, 213, 225);
  doc.text(
    toPdfSafeText(
      `${profile.name}  |  ${report.financialYear}  |  Version v${report.version} (${report.reviewStatus})  |  Units: ${safeUnit}`
    ),
    margin,
    21.5
  );
  doc.text(
    toPdfSafeText(
      `Generated: ${formatDateIN(report.generatedAt)}  |  Source: ${report.source === 'gemini' ? 'AI-Assisted (Gemini)' : 'Rule-Based Engine'}  |  Preliminary: ${report.preliminaryOutcome}`
    ),
    margin,
    27.5
  );
  y = 42;

  section('A. Executive Credit View');
  paragraph(report.executiveView);

  section('B. Business Profile');
  paragraph(report.businessProfile);

  section('C. Financial Performance Snapshot');
  paragraph(report.financialPerformance);
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.4 },
    styles: { fontSize: 7.4, cellPadding: 1.6 },
    head: [['Metric', 'Value', 'Metric', 'Value']],
    body: [
      ['Revenue (Current FY)', pdfINR(report.snapshot.revenue, unit), 'Revenue (Prior FY)', pdfINR(report.snapshot.prevRevenue, unit)],
      ['EBITDA', pdfINR(report.snapshot.ebitda, unit), 'PAT', pdfINR(report.snapshot.pat, unit)],
      ['Net Worth', pdfINR(report.snapshot.netWorth, unit), 'Total Debt', pdfINR(report.snapshot.totalDebt, unit)],
      ['Current Ratio', formatRatio(report.snapshot.currentRatio), 'Debt / Equity', formatRatio(report.snapshot.debtEquity)],
      ['DSCR (Cash-Accrual)', formatRatio(report.snapshot.dscr), 'Interest Coverage', formatRatio(report.snapshot.interestCoverage)],
      ['Cash Conversion Cycle', report.snapshot.cccDays !== null ? `${report.snapshot.cccDays.toFixed(1)} days` : 'N/A', 'Downside Deficit Week', report.snapshot.downsideFirstDeficitWeek ? `Week ${report.snapshot.downsideFirstDeficitWeek}` : 'None'],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  section('D. Banking Conduct Summary');
  paragraph(report.bankingConduct);
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 118, 110], fontSize: 7.4 },
    styles: { fontSize: 7.4, cellPadding: 1.6 },
    head: [['Banking Indicator', 'Observed Value', 'Banking Indicator', 'Observed Value']],
    body: [
      ['External Credits (excl. own)', pdfINR(report.snapshot.externalCredits, unit), 'Customer Receipts', pdfINR(report.snapshot.customerReceipts, unit)],
      ['Avg Monthly Balance', pdfINR(report.snapshot.avgMonthlyBalance, unit), 'Suspected EMI Returns', String(report.snapshot.emiReturnCount)],
      ['Peak CC/OD Utilisation', report.snapshot.peakCcUtilPct !== null ? formatPercent(report.snapshot.peakCcUtilPct, 1) : 'N/A', 'Period Coverage', `${reconciliation.coveredMonths} month(s)`],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  section('E. Financial-Banking Reconciliation Summary');
  paragraph(report.reconciliationSummary);
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.3 },
    styles: { fontSize: 7.2, cellPadding: 1.5 },
    head: [['Bridge', 'Expected', 'Observed / BS', 'Explained', 'Unexplained', 'Status']],
    body: [
      ['Sales vs Receipts', pdfINR(reconciliation.salesBridge.expectedAmount, unit), pdfINR(reconciliation.salesBridge.observedBankAmount, unit), pdfINR(reconciliation.salesBridge.explainedDifference, unit), pdfINR(reconciliation.salesBridge.unexplainedDifference, unit), reconciliation.salesBridge.status],
      ['Purchases vs Payments', pdfINR(reconciliation.purchasesBridge.expectedAmount, unit), pdfINR(reconciliation.purchasesBridge.observedBankAmount, unit), pdfINR(reconciliation.purchasesBridge.explainedDifference, unit), pdfINR(reconciliation.purchasesBridge.unexplainedDifference, unit), reconciliation.purchasesBridge.status],
      ['Borrowings', pdfINR(reconciliation.borrowingsBridge.expectedAmount, unit), pdfINR(reconciliation.borrowingsBridge.observedBankAmount, unit), pdfINR(reconciliation.borrowingsBridge.explainedDifference, unit), pdfINR(reconciliation.borrowingsBridge.unexplainedDifference, unit), reconciliation.borrowingsBridge.status],
      ['Interest', pdfINR(reconciliation.interestBridge.expectedAmount, unit), pdfINR(reconciliation.interestBridge.observedBankAmount, unit), pdfINR(reconciliation.interestBridge.explainedDifference, unit), pdfINR(reconciliation.interestBridge.unexplainedDifference, unit), reconciliation.interestBridge.status],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  section('F. Key Strengths');
  bullets(report.keyStrengths);

  section('G. Key Risks & Red Flags');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7 },
    styles: { fontSize: 6.9, cellPadding: 1.5 },
    head: [['Level', 'Observation', 'Supporting Figures', 'Verification / Mitigation']],
    body: report.keyRisks.map((r) => [
      r.level,
      toPdfSafeText(r.observation),
      toPdfSafeText(r.supportingFigures),
      toPdfSafeText(`${r.verificationRequired} | ${r.suggestedMitigation}`),
    ]),
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  section('H. Repayment Capacity');
  paragraph(report.repaymentCapacity);

  section('I. Working Capital Assessment');
  paragraph(report.workingCapitalAssessment);

  section('J. Information Required');
  bullets(report.informationRequired);

  section('K. Suggested Credit Conditions');
  bullets(report.suggestedCreditConditions);

  section('L. Credit Recommendation');
  paragraph(`Preliminary Analytical Outcome: ${report.preliminaryOutcome}`);
  paragraph(`Analyst Final Recommendation: ${report.analystFinalRecommendation}`);
  if (report.analystRemarks.trim()) {
    paragraph(`Analyst Remarks: ${report.analystRemarks}`);
  }
  if (report.analystName.trim()) {
    paragraph(`Prepared / Reviewed By: ${report.analystName} (${report.reviewStatus})`);
  }

  section('M. Assumptions and Limitations');
  bullets(report.assumptionsAndLimitations);

  const pageCount = doc.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFontSize(7.5);
    doc.setTextColor(100, 116, 139);
    doc.text(
      toPdfSafeText(`MSME Financial Health & Early Warning Platform  |  Credit Appraisal v${report.version}  |  Page ${i} of ${pageCount}`),
      margin,
      doc.internal.pageSize.getHeight() - 8
    );
  }
  return doc;
}

export function downloadCreditAppraisalPdf(
  params: Parameters<typeof buildCreditAppraisalPdfDoc>[0]
) {
  const doc = buildCreditAppraisalPdfDoc(params);
  const slug = params.profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 36);
  doc.save(`${slug}_Credit_Appraisal_${params.report.financialYear.replace(/\s+/g, '_')}_v${params.report.version}.pdf`);
}
