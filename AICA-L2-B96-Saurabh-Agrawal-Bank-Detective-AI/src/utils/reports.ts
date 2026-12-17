import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import * as XLSX from 'xlsx';
import type {
  BankAccount,
  DetectiveAlert,
  ExtractedTransaction,
  ReconciliationSummary,
  StatementRecord,
} from '../types/finance.ts';
import { formatINR } from './formatters.ts';

function triggerExcelDownload(wb: XLSX.WorkBook, filename: string) {
  XLSX.writeFile(wb, filename);
}

function createPdfHeader(doc: jsPDF, title: string, subtitle: string) {
  doc.setFontSize(16);
  doc.setTextColor(15, 23, 42);
  doc.text('Bank Detective AI', 14, 16);

  doc.setFontSize(12);
  doc.setTextColor(30, 64, 175);
  doc.text(title, 14, 24);

  doc.setFontSize(9);
  doc.setTextColor(100, 116, 139);
  doc.text(subtitle, 14, 30);
  doc.text(`Generated: ${new Date().toLocaleString('en-IN')}`, 14, 35);
}

export function downloadBankStatementAnalysisPdf(params: {
  accountName: string;
  statements: StatementRecord[];
  transactions: ExtractedTransaction[];
  alerts: DetectiveAlert[];
  isDemo: boolean;
}) {
  const doc = new jsPDF();
  const totalCredits = params.transactions.reduce((s, t) => s + t.credit, 0);
  const totalDebits = params.transactions.reduce((s, t) => s + t.debit, 0);
  const opening = params.statements[0]?.openingBalance ?? 0;
  const closing =
    params.transactions[params.transactions.length - 1]?.balance ?? 0;

  createPdfHeader(
    doc,
    'Bank Statement Analysis Report',
    `${params.accountName}${params.isDemo ? ' (Sample Demo Dataset)' : ''}`
  );

  autoTable(doc, {
    startY: 42,
    head: [['Metric', 'Amount (INR)']],
    body: [
      ['Opening Balance', formatINR(opening)],
      ['Total Bank Credits', formatINR(totalCredits)],
      ['Total Bank Debits', formatINR(totalDebits)],
      ['Net Cash Flow', formatINR(totalCredits - totalDebits)],
      ['Closing Balance', formatINR(closing)],
      ['Total Transactions', String(params.transactions.length)],
      ['Open Detective Flags', String(params.alerts.filter((a) => a.status === 'open').length)],
    ],
    theme: 'grid',
    headStyles: { fillColor: [15, 23, 42] },
  });

  const catTotals: Record<string, { debit: number; credit: number; count: number }> = {};
  for (const t of params.transactions) {
    if (!catTotals[t.category]) {
      catTotals[t.category] = { debit: 0, credit: 0, count: 0 };
    }
    catTotals[t.category].debit += t.debit;
    catTotals[t.category].credit += t.credit;
    catTotals[t.category].count += 1;
  }

  autoTable(doc, {
    startY: (doc as any).lastAutoTable.finalY + 10,
    head: [['Category', 'Tx Count', 'Total Credits', 'Total Debits']],
    body: Object.entries(catTotals).map(([cat, v]) => [
      cat,
      String(v.count),
      formatINR(v.credit),
      formatINR(v.debit),
    ]),
    theme: 'striped',
    headStyles: { fillColor: [30, 64, 175] },
  });

  doc.save('Bank_Statement_Analysis_Report.pdf');
}

export function downloadMonthlyCashFlowReport(
  transactions: ExtractedTransaction[],
  format: 'pdf' | 'xlsx'
) {
  const monthly = new Map<
    string,
    { month: string; credits: number; debits: number; net: number; closingBal: number }
  >();
  for (const t of transactions) {
    const m = (t.txDate || '').slice(0, 7) || 'Unknown';
    const cur = monthly.get(m) || {
      month: m,
      credits: 0,
      debits: 0,
      net: 0,
      closingBal: t.balance,
    };
    cur.credits += t.credit;
    cur.debits += t.debit;
    cur.net = cur.credits - cur.debits;
    cur.closingBal = t.balance;
    monthly.set(m, cur);
  }
  const rows = Array.from(monthly.values()).sort((a, b) =>
    a.month.localeCompare(b.month)
  );

  if (format === 'xlsx') {
    const ws = XLSX.utils.json_to_sheet(
      rows.map((r) => ({
        Month: r.month,
        'Total Inflows (Credits)': Number(r.credits.toFixed(2)),
        'Total Outflows (Debits)': Number(r.debits.toFixed(2)),
        'Net Cash Flow': Number(r.net.toFixed(2)),
        'Month-End Balance': Number(r.closingBal.toFixed(2)),
      }))
    );
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Monthly Cash Flow');
    triggerExcelDownload(wb, 'Monthly_Cash_Flow_Report.xlsx');
    return;
  }

  const doc = new jsPDF();
  createPdfHeader(
    doc,
    'Monthly Cash Flow Report',
    'Month-by-Month Inflows, Outflows, Net Cash Flow & Closing Balance'
  );
  autoTable(doc, {
    startY: 42,
    head: [['Month', 'Credits (INR)', 'Debits (INR)', 'Net Cash Flow', 'Month-End Balance']],
    body: rows.map((r) => [
      r.month,
      formatINR(r.credits),
      formatINR(r.debits),
      formatINR(r.net),
      formatINR(r.closingBal),
    ]),
    headStyles: { fillColor: [15, 23, 42] },
  });
  doc.save('Monthly_Cash_Flow_Report.pdf');
}

export function downloadExceptionReport(
  alerts: DetectiveAlert[],
  format: 'pdf' | 'xlsx'
) {
  if (format === 'xlsx') {
    const ws = XLSX.utils.json_to_sheet(
      alerts.map((a) => ({
        'Alert Type': a.alertType,
        Severity: a.severity.toUpperCase(),
        Status: a.status.toUpperCase(),
        Title: a.title,
        'Total Amount (INR)': a.totalAmount,
        Reasoning: a.reason,
        'Supporting Evidence': a.evidenceDetails,
      }))
    );
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Transaction Exceptions');
    triggerExcelDownload(wb, 'Transaction_Exception_Report.xlsx');
    return;
  }

  const doc = new jsPDF();
  createPdfHeader(
    doc,
    'Transaction Exception Report',
    'Evidence-backed anomalies, cash threshold alerts, duplicates & liquidity flags'
  );
  autoTable(doc, {
    startY: 42,
    head: [['Type', 'Severity', 'Amount', 'Title & Evidence']],
    body: alerts.map((a) => [
      a.alertType,
      a.severity.toUpperCase(),
      formatINR(a.totalAmount),
      `${a.title}\nReason: ${a.reason}\nEvidence: ${a.evidenceDetails}`,
    ]),
    headStyles: { fillColor: [185, 28, 28] },
    styles: { fontSize: 8 },
  });
  doc.save('Transaction_Exception_Report.pdf');
}

export function downloadBankReconciliationReport(
  recon: ReconciliationSummary,
  format: 'pdf' | 'xlsx'
) {
  const b = recon.brsStatement;
  if (format === 'xlsx') {
    const wb = XLSX.utils.book_new();
    const brsSheet = XLSX.utils.json_to_sheet([
      { Item: 'Balance as per Bank Statement', Amount: b.balanceAsPerBank },
      { Item: 'Add: Cheques / Deposits in Ledger not cleared in Bank', Amount: b.addUncreditedDeposits },
      { Item: 'Less: Cheques Issued in Ledger not presented in Bank', Amount: -b.lessUnpresentedPayments },
      { Item: 'Add: Bank Debits not yet recorded in Books', Amount: b.addBankDebitsNotInBooks },
      { Item: 'Less: Bank Credits not yet recorded in Books', Amount: -b.lessBankCreditsNotInBooks },
      { Item: 'Reconciled Balance as per Books', Amount: b.adjustedBalance },
    ]);
    XLSX.utils.book_append_sheet(wb, brsSheet, 'BRS Summary');
    XLSX.utils.book_append_sheet(
      wb,
      XLSX.utils.json_to_sheet(
        recon.unmatchedBank.map((t) => ({
          Date: t.txDate,
          Description: t.description,
          Reference: t.referenceNo,
          Debit: t.debit,
          Credit: t.credit,
        }))
      ),
      'Unmatched Bank'
    );
    XLSX.utils.book_append_sheet(
      wb,
      XLSX.utils.json_to_sheet(
        recon.unmatchedLedger.map((l) => ({
          Date: l.txDate,
          Particulars: l.particulars,
          VoucherNo: l.voucherNo,
          Debit: l.debit,
          Credit: l.credit,
        }))
      ),
      'Unmatched Books'
    );
    triggerExcelDownload(wb, 'Bank_Reconciliation_Statement.xlsx');
    return;
  }

  const doc = new jsPDF();
  createPdfHeader(
    doc,
    'Bank Reconciliation Statement (BRS)',
    `Ledger File: ${recon.ledgerFileName} · Matched: ${recon.matched.length} · Discrepancies: ${recon.discrepancies.length}`
  );
  autoTable(doc, {
    startY: 42,
    head: [['Reconciliation Particulars', 'Amount (INR)']],
    body: [
      ['Balance as per Bank Statement', formatINR(b.balanceAsPerBank)],
      ['Add: Deposits in Books not cleared in Bank', formatINR(b.addUncreditedDeposits)],
      ['Less: Cheques Issued not presented in Bank', formatINR(-b.lessUnpresentedPayments)],
      ['Add: Bank Debits / Charges missing in Books', formatINR(b.addBankDebitsNotInBooks)],
      ['Less: Bank Credits missing in Books', formatINR(-b.lessBankCreditsNotInBooks)],
      ['Reconciled Adjusted Balance', formatINR(b.adjustedBalance)],
    ],
    headStyles: { fillColor: [15, 23, 42] },
  });
  doc.save('Bank_Reconciliation_Statement.pdf');
}

export function downloadCustomerSupplierReport(
  transactions: ExtractedTransaction[],
  format: 'pdf' | 'xlsx'
) {
  const map = new Map<
    string,
    { party: string; credits: number; debits: number; txCount: number; gstCount: number }
  >();
  for (const t of transactions) {
    const key = t.counterparty || 'Unassigned';
    const cur = map.get(key) || {
      party: key,
      credits: 0,
      debits: 0,
      txCount: 0,
      gstCount: 0,
    };
    cur.credits += t.credit;
    cur.debits += t.debit;
    cur.txCount += 1;
    if (t.isGstRelated) cur.gstCount += 1;
    map.set(key, cur);
  }
  const rows = Array.from(map.values()).sort(
    (a, b) => b.credits + b.debits - (a.credits + a.debits)
  );

  if (format === 'xlsx') {
    const ws = XLSX.utils.json_to_sheet(
      rows.map((r) => ({
        'Customer / Supplier': r.party,
        'Transactions': r.txCount,
        'Total Received (Credits)': Number(r.credits.toFixed(2)),
        'Total Paid (Debits)': Number(r.debits.toFixed(2)),
        'GST Tagged Entries': r.gstCount,
      }))
    );
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Customer & Supplier Report');
    triggerExcelDownload(wb, 'Customer_Supplier_Payment_Report.xlsx');
    return;
  }

  const doc = new jsPDF();
  createPdfHeader(
    doc,
    'Customer and Supplier Payment Report',
    'Consolidated receipts by customer and payments by vendor/supplier'
  );
  autoTable(doc, {
    startY: 42,
    head: [['Counterparty', 'Tx Count', 'Receipts (CR)', 'Payments (DR)', 'GST Tags']],
    body: rows.map((r) => [
      r.party,
      String(r.txCount),
      formatINR(r.credits),
      formatINR(r.debits),
      String(r.gstCount),
    ]),
    headStyles: { fillColor: [15, 23, 42] },
  });
  doc.save('Customer_Supplier_Payment_Report.pdf');
}

export function downloadCategorisationExcel(
  transactions: ExtractedTransaction[],
  accounts: BankAccount[]
) {
  const acctMap = new Map(accounts.map((a) => [a.id, a.accountName]));
  const wb = XLSX.utils.book_new();

  const txSheet = XLSX.utils.json_to_sheet(
    transactions.map((t) => ({
      Date: t.txDate,
      Account: acctMap.get(t.bankAccountId || 0) || 'Primary Account',
      Description: t.description,
      'Cheque / Ref No': t.referenceNo,
      Category: t.category,
      Counterparty: t.counterparty,
      'GST Related': t.isGstRelated ? 'Yes' : 'No',
      'GST Type': t.gstType || '',
      'Debit (INR)': t.debit,
      'Credit (INR)': t.credit,
      'Balance (INR)': t.balance,
    }))
  );
  XLSX.utils.book_append_sheet(wb, txSheet, 'Categorised Transactions');

  const gstRows = transactions.filter((t) => t.isGstRelated);
  XLSX.utils.book_append_sheet(
    wb,
    XLSX.utils.json_to_sheet(
      gstRows.map((t) => ({
        Date: t.txDate,
        Counterparty: t.counterparty,
        'GST Tag': t.gstType || t.category,
        Description: t.description,
        Debit: t.debit,
        Credit: t.credit,
      }))
    ),
    'GST Related Transactions'
  );

  triggerExcelDownload(wb, 'Excel_Transaction_Categorisation_Report.xlsx');
}

export function downloadTallyCompatibleExcel(
  transactions: ExtractedTransaction[],
  bankLedgerName = 'HDFC Bank Current A/c'
) {
  const rows = transactions.map((t, idx) => {
    const isContra = t.category === 'Fund Transfers' || t.category === 'Cash Withdrawals';
    const voucherType = isContra
      ? 'Contra'
      : t.credit > 0
        ? 'Receipt'
        : 'Payment';
    const partyLedger =
      t.category === 'Cash Withdrawals'
        ? 'Cash-in-Hand'
        : t.counterparty || t.category;

    return {
      'Vch No': `BD-${String(idx + 1).padStart(4, '0')}`,
      'Voucher Date': t.txDate,
      'Voucher Type': voucherType,
      'Debit Ledger': t.credit > 0 ? bankLedgerName : partyLedger,
      'Credit Ledger': t.credit > 0 ? partyLedger : bankLedgerName,
      Amount: Number((t.credit || t.debit).toFixed(2)),
      'Instrument / UTR No': t.referenceNo,
      'GST Tag': t.isGstRelated ? t.gstType || 'GST Applicable' : 'N/A',
      Narration: t.description,
    };
  });

  const ws = XLSX.utils.json_to_sheet(rows);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Tally_Voucher_Import');
  triggerExcelDownload(wb, 'Tally_Compatible_Bank_Vouchers.xlsx');
}

export function downloadSampleCsvTemplate(type: 'statement' | 'ledger') {
  if (type === 'statement') {
    const csv = [
      'Date,Narration,Chq/Ref No,Withdrawal Amt,Deposit Amt,Closing Balance',
      '01/12/2026,NEFT CR-BHARAT FORGE LTD-INV/510,HDFCN2633501,0,320000,745000',
      '03/12/2026,RTGS DR-TATA STEEL-RAW MATERIAL,HDFCR520261203,185000,0,560000',
      '05/12/2026,ACH DR-HDFC TERM LOAN EMI,ACH991024,45000,0,515000',
      '06/12/2026,ATM CASH WDL-MIDC PUNE,ATM90124,25000,0,490000',
      '07/12/2026,UPI DR-GSTN PORTAL PMT06,UPI63410922,64200,0,425800',
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'Sample_Indian_Bank_Statement.csv';
    a.click();
    URL.revokeObjectURL(url);
    return;
  }

  const csv = [
    'Date,Particulars,Vch No,Debit,Credit',
    '01/12/2026,Bharat Forge Ltd,HDFCN2633501,320000,0',
    '03/12/2026,Tata Steel Processing,HDFCR520261203,0,185000',
    '05/12/2026,HDFC Term Loan EMI,ACH991024,0,45000',
    '08/12/2026,Chq Issued - Kirloskar Pumps,CHQ004921,0,55000',
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'Sample_Tally_Accounting_Ledger.csv';
  a.click();
  URL.revokeObjectURL(url);
}
