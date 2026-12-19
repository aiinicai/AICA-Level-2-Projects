import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import {
  BankAccount,
  BankCcOdAccountAnalysis,
  BankEmiConductSummary,
  BankingAppraisalSummary,
  BankingOverviewMetrics,
  BankTransaction,
  BankWarningSignal,
  FinancialBankReconciliationBridge,
} from '../types/banking';
import { CompanyProfile, DisplayUnit } from '../types/financial';
import {
  escapeCsvCell,
  formatDateIN,
  formatINR,
  formatPercent,
  UNIT_LABEL,
} from '../utils/formatters';
import { pdfINR, toPdfSafeText } from './reportService';

export function buildClassifiedTransactionsCsv(
  accounts: BankAccount[],
  transactions: BankTransaction[]
): string {
  const accMap = new Map(accounts.map((a) => [a.id, a]));
  const headers = [
    'Bank Name',
    'Account (Masked)',
    'Account Type',
    'Transaction Date',
    'Value Date',
    'Reference Number',
    'Narration',
    'Debit (INR)',
    'Credit (INR)',
    'Closing Balance (INR)',
    'Category',
    'Confidence',
    'Source',
    'Own Account Transfer',
    'EMI/Return Flag',
    'Penal Charge Flag',
    'Needs Review',
    'Classification Note',
  ];

  const rows = transactions.map((t) => {
    const acc = accMap.get(t.accountId);
    return [
      acc?.bankName ?? 'Unknown',
      acc?.accountNumberMasked ?? t.accountId,
      acc?.accountType ?? '',
      t.transactionDate,
      t.valueDate ?? '',
      t.referenceNumber,
      t.narration,
      t.debit ?? '',
      t.credit ?? '',
      t.closingBalance ?? '',
      t.category,
      t.confidence,
      t.classificationSource,
      t.isOwnAccountTransfer ? 'Yes' : 'No',
      t.isSuspectedEmiReturn ? 'EMI Return' : t.isReturnOrBounce ? 'Return/Bounce' : '',
      t.isPenalCharge ? 'Yes' : 'No',
      t.needsReview ? 'Yes' : 'No',
      t.classificationReason,
    ];
  });

  return [
    headers.map(escapeCsvCell).join(','),
    ...rows.map((r) => r.map(escapeCsvCell).join(',')),
  ].join('\n');
}

export function buildBankingReportPdfDoc(params: {
  profile: CompanyProfile;
  accounts: BankAccount[];
  transactions: BankTransaction[];
  overview: BankingOverviewMetrics;
  emi: BankEmiConductSummary;
  ccOdList: BankCcOdAccountAnalysis[];
  warnings: BankWarningSignal[];
  reconciliation: FinancialBankReconciliationBridge;
  summary: BankingAppraisalSummary;
  unit: DisplayUnit;
}): jsPDF {
  const {
    profile,
    accounts,
    transactions,
    overview,
    emi,
    ccOdList,
    warnings,
    reconciliation,
    summary,
    unit,
  } = params;

  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 14;
  let y = 16;
  const safeUnit = toPdfSafeText(UNIT_LABEL[unit]);

  const section = (title: string) => {
    if (y > 260) {
      doc.addPage();
      y = 16;
    }
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10.5);
    doc.setTextColor(15, 23, 42);
    doc.text(toPdfSafeText(title), margin, y);
    y += 1.6;
    doc.setDrawColor(15, 118, 110);
    doc.setLineWidth(0.45);
    doc.line(margin, y, pageWidth - margin, y);
    y += 4.5;
  };

  // Header Banner
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, pageWidth, 34, 'F');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(14.5);
  doc.setTextColor(255, 255, 255);
  doc.text('Banking Analysis & Account Conduct Report', margin, 14);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.2);
  doc.setTextColor(203, 213, 225);
  doc.text(
    toPdfSafeText(`${profile.name}  |  Period: ${summary.periodLabel}  |  Figures in ${safeUnit}`),
    margin,
    22
  );
  doc.text(
    `Analysis Date: ${formatDateIN(profile.analysisDate)}  |  Generated: ${formatDateIN(new Date().toISOString())}`,
    margin,
    28
  );

  y = 42;

  // 1. Bank Account Overview
  section('1. Company & Bank Account Details');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.8 },
    styles: { fontSize: 7.6, cellPadding: 1.8 },
    head: [['Bank', 'Type', 'Account (Masked)', 'Period', 'Sanctioned Limit', 'Drawing Power']],
    body: accounts.length > 0
      ? accounts.map((a) => [
          toPdfSafeText(a.bankName),
          a.accountType,
          a.accountNumberMasked,
          `${a.statementFrom} to ${a.statementTo}`,
          a.sanctionedLimit !== null ? pdfINR(a.sanctionedLimit, unit) : 'N/A',
          a.drawingPower !== null ? pdfINR(a.drawingPower, unit) : 'N/A',
        ])
      : [['No bank accounts recorded', '-', '-', '-', '-', '-']],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 2. Key Conduct KPIs
  section('2. Banking Conduct Snapshot');
  autoTable(doc, {
    startY: y,
    theme: 'plain',
    margin: { left: margin, right: margin },
    styles: { fontSize: 8, cellPadding: 1.6, textColor: [30, 41, 59] },
    columnStyles: { 0: { fontStyle: 'bold', cellWidth: 46 }, 2: { fontStyle: 'bold', cellWidth: 48 } },
    body: [
      ['External Credits (excl. own)', pdfINR(overview.externalCredits, unit), 'External Debits (excl. own)', pdfINR(overview.externalDebits, unit)],
      ['Own-Account Transfers Excl.', pdfINR(overview.ownAccountTransfersExcluded, unit), 'Net Cash Movement', pdfINR(overview.netCashMovement, unit)],
      ['Opening Balance', pdfINR(overview.openingBalance, unit), 'Closing Balance', pdfINR(overview.closingBalance, unit)],
      ['Average Monthly Balance', pdfINR(overview.averageMonthlyBalance, unit), 'Avg Daily Closing Balance', overview.dailyBalanceAvailable ? pdfINR(overview.averageDailyClosingBalance, unit) : 'Unavailable'],
      ['Lowest Balance', pdfINR(overview.lowestBalance, unit), 'Highest Balance', pdfINR(overview.highestBalance, unit)],
      ['Identified Customer Receipts', pdfINR(overview.identifiedBusinessReceipts, unit), 'Identified Supplier Payments', pdfINR(overview.identifiedSupplierPayments, unit)],
      ['Identified EMI Payments', pdfINR(overview.identifiedEmiPayments, unit), 'Unclassified Transactions', `${overview.unclassifiedCount} (${pdfINR(overview.unclassifiedAmount, unit)})`],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 3. Monthly Summary
  section('3. Monthly Banking Summary');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.2 },
    styles: { fontSize: 7.1, cellPadding: 1.6 },
    columnStyles: { 1: { halign: 'right' }, 2: { halign: 'right' }, 3: { halign: 'right' }, 4: { halign: 'right' }, 5: { halign: 'right' } },
    head: [['Month', 'Ext. Credits', 'Ext. Debits', 'Cust. Receipts', 'EMI Paid', 'Closing Bal.']],
    body: overview.monthlySummaries.map((m) => [
      m.label,
      pdfINR(m.externalCredits, unit),
      pdfINR(m.externalDebits, unit),
      pdfINR(m.customerReceipts, unit),
      pdfINR(m.emiPayments, unit),
      pdfINR(m.closingBalance, unit),
    ]),
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 4. EMI Conduct & CC/OD Analysis
  doc.addPage();
  y = 16;
  section('4. EMI & Repayment Conduct');
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.2);
  doc.setTextColor(51, 65, 85);
  const repayLines = doc.splitTextToSize(
    toPdfSafeText(summary.repaymentConduct),
    pageWidth - margin * 2
  );
  doc.text(repayLines, margin, y);
  y += Math.max(8, repayLines.length * 4 + 3.5);

  if (emi.returnEntries.length > 0) {
    autoTable(doc, {
      startY: y,
      margin: { left: margin, right: margin },
      headStyles: { fillColor: [185, 28, 28], fontSize: 7.5 },
      styles: { fontSize: 7.3, cellPadding: 1.6 },
      head: [['Date', 'Amount', 'Type', 'Narration']],
      body: emi.returnEntries.slice(0, 15).map((e) => [
        e.transactionDate,
        pdfINR(e.debit ?? e.credit ?? 0, unit),
        e.isSuspectedEmiReturn ? 'EMI/NACH Return' : 'Return/Bounce',
        toPdfSafeText(e.narration.slice(0, 75)),
      ]),
    });
    y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;
  }

  section('5. CC / OD Facility Utilisation Analysis');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 118, 110], fontSize: 7.5 },
    styles: { fontSize: 7.4, cellPadding: 1.7 },
    head: [['Bank / Account', 'Effective Limit', 'Avg Util %', 'Peak Util %', 'Days > Limit', 'Interest Debited']],
    body: ccOdList.length > 0
      ? ccOdList.map((c) => [
          toPdfSafeText(`${c.bankName} ${c.accountNumberMasked}`),
          c.available ? pdfINR(c.effectiveLimit, unit) : 'N/A',
          c.available ? formatPercent(c.averageUtilisationPct, 1) : 'N/A',
          c.available ? formatPercent(c.peakUtilisationPct, 1) : 'N/A',
          c.available ? String(c.daysAboveEffectiveLimit) : 'N/A',
          pdfINR(c.interestDebits, unit),
        ])
      : [['No CC/OD accounts available', '-', '-', '-', '-', '-']],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 6. Early Warnings
  section('6. Banking Early Warning Signals');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.2 },
    styles: { fontSize: 7.0, cellPadding: 1.5 },
    head: [['Signal', 'Level', 'Observation', 'Suggested Verification']],
    body: warnings.map((w) => [
      toPdfSafeText(w.ruleName),
      w.level,
      toPdfSafeText(w.observation),
      toPdfSafeText(w.suggestedVerification),
    ]),
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 7. Financial Reconciliation
  section(`7. Financials vs Banking Reconciliation (${reconciliation.financialYear})`);
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 7.5 },
    styles: { fontSize: 7.5, cellPadding: 1.7 },
    columnStyles: { 1: { halign: 'right' } },
    head: [['Reconciliation Line Item', `Amount (${safeUnit})`]],
    body: [
      ['Reported Revenue from Operations (net of GST)', pdfINR(reconciliation.reportedRevenue, unit)],
      ['Trade Receivables Movement (Closing - Opening)', pdfINR(reconciliation.receivablesMovement, unit)],
      ['Indicative Cash from Sales (Ex-GST)', pdfINR(reconciliation.expectedCashFromSalesExGst, unit)],
      ['Identified Customer Receipts (Bank, GST-incl.)', pdfINR(reconciliation.identifiedCustomerReceipts, unit)],
      ['Gap (Customer Receipts vs Ex-GST Sales Cash)', pdfINR(reconciliation.receiptsVsExpectedGap, unit)],
      ['Own-Account Transfers Excluded', pdfINR(reconciliation.ownAccountTransfersExcluded, unit)],
      ['Reported Borrowings (BS Total Debt)', pdfINR(reconciliation.reportedBorrowings, unit)],
      ['Identified Loan Disbursements (Bank)', pdfINR(reconciliation.identifiedLoanDisbursements, unit)],
      ['Reported P&L Interest Expense', pdfINR(reconciliation.reportedInterest, unit)],
      ['Identified Bank Interest Debits', pdfINR(reconciliation.identifiedInterestDebits, unit)],
      ['GST Payments Observed in Bank', pdfINR(reconciliation.gstPaidInBank, unit)],
      ['Unclassified Credits (Require Review)', pdfINR(reconciliation.unclassifiedCredits, unit)],
    ],
  });
  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;

  // 8. Appraisal Summary & Limitations
  section('8. Credit Appraisal Summary & Limitations');
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(7.8);
  doc.setTextColor(51, 65, 85);
  const narrativeLines = doc.splitTextToSize(
    toPdfSafeText(
      [
        `Source: ${summary.modelLabel}`,
        `Key Strengths: ${summary.keyStrengths.join(' ')}`,
        `Key Concerns: ${summary.keyConcerns.join(' ')}`,
        `Information Required: ${summary.informationRequired.join(' ')}`,
        'Limitations: Total bank credits are never equated directly to sales. Return entries are review indicators requiring official bank return memos; absence of an EMI entry is not treated as a missed EMI. Large/cash transfers are flagged for review only and do not constitute fraud findings.',
      ].join('\n\n')
    ),
    pageWidth - margin * 2
  );
  if (y + narrativeLines.length * 3.8 > 280) {
    doc.addPage();
    y = 16;
  }
  doc.text(narrativeLines, margin, y);

  // 9. Supporting Transactions Appendix (up to 40 key/recent entries)
  doc.addPage();
  y = 16;
  section('9. Supporting Transactions Sample (Latest 40 Entries)');
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    headStyles: { fillColor: [15, 23, 42], fontSize: 6.8 },
    styles: { fontSize: 6.6, cellPadding: 1.3 },
    columnStyles: { 2: { halign: 'right' }, 3: { halign: 'right' }, 4: { halign: 'right' } },
    head: [['Date', 'Narration', 'Debit', 'Credit', 'Balance', 'Category']],
    body: transactions.length > 0
      ? transactions.slice(-40).map((t) => [
          t.transactionDate,
          toPdfSafeText(t.narration.slice(0, 52)),
          t.debit ? toPdfSafeText(formatINR(t.debit, 'rupees')) : '',
          t.credit ? toPdfSafeText(formatINR(t.credit, 'rupees')) : '',
          t.closingBalance !== null ? toPdfSafeText(formatINR(t.closingBalance, 'rupees')) : '',
          toPdfSafeText(t.category),
        ])
      : [['-', 'No transactions available', '-', '-', '-', '-']],
  });

  const pageCount = doc.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFontSize(7.5);
    doc.setTextColor(100, 116, 139);
    doc.text(
      `MSME Financial Health & Early Warning Platform  -  Banking Analysis Report  -  Page ${i} of ${pageCount}`,
      margin,
      doc.internal.pageSize.getHeight() - 8
    );
  }

  return doc;
}

export function downloadBankingReportPdf(
  params: Parameters<typeof buildBankingReportPdfDoc>[0]
) {
  const doc = buildBankingReportPdfDoc(params);
  const slug = params.profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 38);
  doc.save(`${slug}_Banking_Analysis_Report.pdf`);
}
