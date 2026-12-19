import test from 'node:test';
import assert from 'node:assert/strict';
import { createDemoWorkspaces } from '../src/data/demoData';
import {
  computeRatios,
  deriveBalanceSheet,
  derivePnL,
} from '../src/engines/financialEngine';
import {
  DEFAULT_WARNING_THRESHOLDS,
  evaluateEarlyWarnings,
} from '../src/engines/warningEngine';
import { analyzeAgeing } from '../src/engines/ageingEngine';
import {
  runCashFlowScenario,
  SCENARIO_PRESETS,
} from '../src/engines/forecastEngine';
import {
  applyAutoOpeningBalances,
  autoMapStatementColumns,
  buildAndValidateStatements,
  parseInvoiceCsvRows,
  revalidateStatements,
} from '../src/engines/validationEngine';
import {
  exportWorkspaceJson,
  importWorkspaceJson,
  loadWorkspaceStore,
  saveWorkspaceStore,
  StorageLike,
} from '../src/services/storageService';
import {
  buildStatementsFromScreener,
  mergeScreenerStatements,
  parseScreenerPeriodLabel,
  parseScreenerSheetMatrix,
} from '../src/engines/screenerImportEngine';
import {
  analyzeCcOdAccounts,
  analyzeEmiConduct,
  buildFinancialBankReconciliation,
  computeBankingOverview,
  DEFAULT_BANKING_THRESHOLDS,
  evaluateBankingWarnings,
  generateRuleBasedBankingAppraisal,
} from '../src/engines/bankingAnalysisEngine';
import {
  classifyNarration,
  maskAccountNumber,
  parseBankDate,
  revalidateBankTransactions,
} from '../src/engines/bankingClassificationEngine';
import {
  buildBankingReportPdfDoc,
  buildClassifiedTransactionsCsv,
} from '../src/services/bankingReportService';
import { buildRatiosCsv, pdfINR, toPdfSafeText } from '../src/services/reportService';
import {
  computeFinancialBankingReconciliation,
  createDefaultReconciliationDraft,
  getDrilldownTransactions,
} from '../src/engines/reconciliationEngine';
import {
  generateRuleBasedCreditAppraisal,
  mergeRegeneratedSections,
} from '../src/engines/creditAppraisalEngine';
import {
  buildCreditAppraisalPdfDoc,
  buildReconciliationCsv,
} from '../src/services/reconciliationReportService';
import { PDFDocument } from 'pdf-lib';
import {
  buildPdfScanSummaryFromTexts,
  chunkPagesIntoBatches,
  computePdfImportPlan,
  convertToRupees,
  filterRowsByBasis,
  formatPageRanges,
  mergeApprovedPdfExtractions,
  normalizeExtractedBatchRows,
  normalizePdfFinancialYear,
  normalizePdfUnit,
  parsePageRangeInput,
  PDF_EXTRACTOR_FIELDS,
  scoreFinancialPageText,
  slicePdfPages,
} from '../src/engines/pdfExtractorEngine';

const approxEq = (actual: number | null, expected: number, eps = 0.001, msg?: string) => {
  assert.notEqual(actual, null, msg ?? 'Expected numeric value, got null');
  assert.ok(Math.abs((actual as number) - expected) <= eps, `${msg ?? 'Mismatch'}: got ${actual}, expected ${expected}`);
};

test('Both demo companies reconcile BS to exact zero and match debtor/creditor schedules with realistic overdue rates', () => {
  const [deccan, kaveri] = createDemoWorkspaces();

  for (const company of [deccan, kaveri]) {
    for (const stmt of company.statements) {
      const bs = deriveBalanceSheet(stmt.balanceSheet);
      assert.equal(bs.isReconciled, true, `${company.profile.name} ${stmt.financialYear} must reconcile`);
      assert.equal(bs.difference, 0);
    }
    const latest = company.statements[company.statements.length - 1];
    const debtors = analyzeAgeing(
      company.receivables,
      'debtor',
      company.profile.analysisDate,
      latest.balanceSheet.tradeReceivables
    );
    const creditors = analyzeAgeing(
      company.payables,
      'creditor',
      company.profile.analysisDate,
      latest.balanceSheet.tradePayables
    );
    assert.equal(debtors.isReconciled, true);
    assert.equal(creditors.isReconciled, true);
  }

  // Healthy company has modest overdue exposure; stressed company has severe overdue exposure
  const dDeb = analyzeAgeing(deccan.receivables, 'debtor', deccan.profile.analysisDate, 27500000);
  const kDeb = analyzeAgeing(kaveri.receivables, 'debtor', kaveri.profile.analysisDate, 43800000);
  assert.ok(dDeb.overduePct < 20, `Healthy company overdue % should be <20%, got ${dDeb.overduePct.toFixed(1)}%`);
  assert.ok(kDeb.overduePct > 75, `Stressed company overdue % should be >75%, got ${kDeb.overduePct.toFixed(1)}%`);
});

test('Independent verification of all 15 ratios for Deccan Precision Engineering (FY 2025-26)', () => {
  const [deccan] = createDemoWorkspaces();
  const [prev, curr] = deccan.statements;
  const bundle = computeRatios(curr, prev, null, DEFAULT_WARNING_THRESHOLDS);
  const r = Object.fromEntries(bundle.ratios.map((x) => [x.id, x]));

  // Independent hand calculations:
  // EBITDA = 2180 - (1374 + 264 + 186) = 356 L
  // EBIT = 356 - 64 = 292 L
  // PBT = 292 + 26 - 32 = 286 L
  // PAT = 286 - 72 = 214 L
  approxEq(bundle.currentDerivedPnL.ebitda, 35600000);
  approxEq(bundle.currentDerivedPnL.ebit, 29200000);
  approxEq(bundle.currentDerivedPnL.pbt, 28600000);
  approxEq(bundle.currentDerivedPnL.pat, 21400000);

  approxEq(r['ebitda-margin'].currentValue, (356 / 2180) * 100);
  approxEq(r['ebit-margin'].currentValue, (292 / 2180) * 100);
  approxEq(r['pat-margin'].currentValue, (214 / 2180) * 100);
  approxEq(r['revenue-growth'].currentValue, ((2180 - 1850) / 1850) * 100);
  approxEq(r['current-ratio'].currentValue, 810 / 360);
  approxEq(r['quick-ratio'].currentValue, (810 - 242 - 14) / 360);
  approxEq(r['nwc'].currentValue, 45000000);
  approxEq(r['debt-equity'].currentValue, 285 / 875);
  approxEq(r['tol-tnw'].currentValue, 545 / 875);
  approxEq(r['interest-coverage'].currentValue, 292 / 32);
  approxEq(r['dscr'].currentValue, (214 + 64 + 32) / (32 + 50));
  approxEq(r['receivable-days'].currentValue, (((248 + 275) / 2) / 2180) * 365);
  approxEq(r['inventory-days'].currentValue, (((225 + 242) / 2) / 1374) * 365);
  approxEq(r['payable-days'].currentValue, (((162 + 175) / 2) / 1374) * 365);
  approxEq(
    r['ccc'].currentValue,
    (((248 + 275) / 2) / 2180) * 365 +
      (((225 + 242) / 2) / 1374) * 365 -
      (((162 + 175) / 2) / 1374) * 365
  );
  assert.equal(r['receivable-days'].usesClosingApprox, false);
  for (const item of bundle.ratios) {
    assert.equal(item.status, 'GREEN', `Expected GREEN for ${item.id}`);
  }
});

test('Independent verification of all 15 ratios & negative EBIT margin status for Kaveri Agro Components (FY 2025-26)', () => {
  const [, kaveri] = createDemoWorkspaces();
  const [prev, curr] = kaveri.statements;
  const bundle = computeRatios(curr, prev, null, DEFAULT_WARNING_THRESHOLDS);
  const r = Object.fromEntries(bundle.ratios.map((x) => [x.id, x]));

  // EBITDA = 1240 - (938 + 146 + 112) = 44 L; EBIT = 44 - 49 = -5 L; PAT = -77 L
  approxEq(r['ebitda-margin'].currentValue, (44 / 1240) * 100);
  approxEq(r['ebit-margin'].currentValue, (-5 / 1240) * 100);
  assert.equal(r['ebit-margin'].status, 'RED', 'Negative EBIT margin must be flagged RED');
  approxEq(r['pat-margin'].currentValue, (-77 / 1240) * 100);
  approxEq(r['revenue-growth'].currentValue, ((1240 - 1420) / 1420) * 100);
  approxEq(r['current-ratio'].currentValue, 856 / 770);
  approxEq(r['quick-ratio'].currentValue, (856 - 342 - 9) / 770);
  approxEq(r['nwc'].currentValue, 8600000);
  approxEq(r['debt-equity'].currentValue, 695 / 218);
  approxEq(r['tol-tnw'].currentValue, 1102 / 218);
  approxEq(r['interest-coverage'].currentValue, -5 / 78);
  approxEq(r['dscr'].currentValue, (-77 + 49 + 78) / (78 + 85));
  approxEq(r['receivable-days'].currentValue, (((265 + 438) / 2) / 1240) * 365);
  approxEq(r['inventory-days'].currentValue, (((228 + 342) / 2) / 938) * 365);
  approxEq(r['payable-days'].currentValue, (((195 + 295) / 2) / 938) * 365);

  const warnings = evaluateEarlyWarnings(curr, prev, bundle, DEFAULT_WARNING_THRESHOLDS, 'lakhs');
  const redIds = warnings.filter((w) => w.level === 'RED').map((w) => w.id);
  assert.ok(redIds.includes('falling-revenue'));
  assert.ok(redIds.includes('declining-profitability'));
  assert.ok(redIds.includes('increasing-borrowings'));
  assert.ok(redIds.includes('rising-receivable-days'));
  assert.ok(redIds.includes('inventory-accumulation'));
  assert.ok(redIds.includes('delayed-supplier-payments'));
  assert.ok(redIds.includes('weak-interest-coverage'));
  assert.ok(redIds.includes('low-dscr'));
  assert.ok(redIds.includes('negative-ocf'));
  assert.ok(redIds.includes('increasing-ccc'));
});

test('Missing inputs and zero denominators never coerce silently to zero or Infinity', () => {
  const [deccan] = createDemoWorkspaces();
  const broken = structuredClone(deccan.statements[1]);
  broken.pnl.interest = 0;
  broken.pnl.revenueFromOperations = 0;
  broken.balanceSheet.capitalEquity = -90000000;
  broken.additional.openingReceivables = null;

  const bundle = computeRatios(broken, null, null, DEFAULT_WARNING_THRESHOLDS);
  const byId = Object.fromEntries(bundle.ratios.map((r) => [r.id, r]));

  assert.equal(byId['interest-coverage'].currentValue, null);
  assert.equal(byId['ebitda-margin'].currentValue, null);
  assert.equal(byId['debt-equity'].currentValue, null);
  assert.equal(byId['debt-equity'].status, 'RED');
  assert.equal(byId['receivable-days'].usesClosingApprox, true);

  broken.pnl.costOfGoodsSold = null;
  const missingPnl = derivePnL(broken.pnl);
  assert.equal(missingPnl.ebitda, null);
  assert.ok(missingPnl.missingFields.includes('Cost of Goods Sold'));
});

test('Ageing buckets, overdue flags, and invalid CSV date rejection', () => {
  const analysis = analyzeAgeing(
    [
      { id: '1', type: 'debtor', counterpartyName: 'A', invoiceNumber: 'I1', invoiceDate: '2026-03-20', dueDate: '2026-04-19', outstandingAmount: 100 },
      { id: '2', type: 'debtor', counterpartyName: 'B', invoiceNumber: 'I2', invoiceDate: '2026-02-15', dueDate: '2026-03-17', outstandingAmount: 200 },
      { id: '3', type: 'debtor', counterpartyName: 'C', invoiceNumber: 'I3', invoiceDate: '2026-01-10', dueDate: '2026-02-09', outstandingAmount: 300 },
      { id: '4', type: 'debtor', counterpartyName: 'D', invoiceNumber: 'I4', invoiceDate: '2025-11-20', dueDate: '2025-12-20', outstandingAmount: 400 },
    ],
    'debtor',
    '2026-03-31',
    1000
  );
  assert.equal(analysis.totalOutstanding, 1000);
  assert.equal(analysis.totalOverdue, 900);
  assert.equal(analysis.buckets[0].amount, 100);
  assert.equal(analysis.buckets[1].amount, 200);
  assert.equal(analysis.buckets[2].amount, 300);
  assert.equal(analysis.buckets[3].amount, 400);

  const csvRes = parseInvoiceCsvRows(
    [
      { 'Customer Name': 'Valid Co', 'Invoice Number': 'INV-1', 'Invoice Date': '2026-03-01', 'Due Date': '2026-03-31', 'Outstanding Amount': '50000' },
      { 'Customer Name': 'Bad Date Co', 'Invoice Number': 'INV-2', 'Invoice Date': '2026-13-45', 'Due Date': '2026-14-01', 'Outstanding Amount': '20000' },
      { 'Customer Name': 'Inverted Co', 'Invoice Number': 'INV-3', 'Invoice Date': '2026-03-20', 'Due Date': '2026-03-10', 'Outstanding Amount': '15000' },
    ],
    'debtor'
  );
  assert.equal(csvRes.invoices.length, 1);
  assert.equal(csvRes.errors.length, 2);
});

test('13-week cash flow carry-forward and exact arithmetic reconciliation for both companies', () => {
  const [deccan, kaveri] = createDemoWorkspaces();
  for (const co of [deccan, kaveri]) {
    const base = runCashFlowScenario(co.cashFlowBaseline, 'base', SCENARIO_PRESETS.base.adjustments);
    const opt = runCashFlowScenario(co.cashFlowBaseline, 'optimistic', SCENARIO_PRESETS.optimistic.adjustments);
    const down = runCashFlowScenario(co.cashFlowBaseline, 'downside', SCENARIO_PRESETS.downside.adjustments);
    assert.equal(base.weeks.length, 13);
    for (let i = 1; i < base.weeks.length; i++) {
      assert.equal(base.weeks[i].openingCash, base.weeks[i - 1].closingCash);
    }
    assert.equal(
      base.endingCash,
      base.weeks[0].openingCash + base.totalInflows - base.totalPayments
    );
    assert.ok(opt.endingCash > base.endingCash);
    assert.ok(down.endingCash < base.endingCash);
  }
  const kBase = runCashFlowScenario(kaveri.cashFlowBaseline, 'base', SCENARIO_PRESETS.base.adjustments);
  assert.equal(kBase.firstDeficitWeek, 3);
  assert.equal(kBase.maximumFundingGap, 11270000);
});

test('Import validation and revalidation preserve duplicate-period blocking errors', () => {
  const headers = ['Financial Year', 'Revenue from Operations', 'Capital / Equity', 'Net Fixed Assets'];
  const mapping = autoMapStatementColumns(headers);
  const rows = [
    { 'Financial Year': 'FY 2025-26', 'Revenue from Operations': '1000000', 'Capital / Equity': '500000', 'Net Fixed Assets': '300000' },
    { 'Financial Year': 'FY 2025-26', 'Revenue from Operations': '', 'Capital / Equity': '500000', 'Net Fixed Assets': '500000' },
  ];
  const res = buildAndValidateStatements(rows, mapping);
  assert.equal(res.hasBlockingErrors, true);
  assert.ok(res.duplicatePeriods.includes('FY 2025-26'));

  // Revalidating after filling values without renaming duplicate FY must STILL block
  const reval = revalidateStatements(res.statements, []);
  assert.equal(reval.hasBlockingErrors, true);
  assert.ok(reval.duplicatePeriods.includes('FY 2025-26'));
});

test('Local save, restore, JSON backup round-trip, Ratio CSV export, and PDF-safe INR formatting', () => {
  const mem = new Map<string, string>();
  const mockStorage: StorageLike = {
    getItem: (k) => mem.get(k) ?? null,
    setItem: (k, v) => { mem.set(k, v); },
    removeItem: (k) => { mem.delete(k); },
  };
  const initial = loadWorkspaceStore(mockStorage);
  initial.displayUnit = 'crores';
  assert.equal(saveWorkspaceStore(initial, mockStorage).ok, true);
  assert.equal(loadWorkspaceStore(mockStorage).displayUnit, 'crores');

  const reimported = importWorkspaceJson(exportWorkspaceJson(initial));
  assert.equal(reimported.error, undefined);
  assert.equal(reimported.store?.companies.length, 2);

  // WinAnsi-safe PDF formatting replaces ₹ and − cleanly
  assert.equal(toPdfSafeText('₹215.00 L − ₹10.00 L'), 'INR 215.00 L - INR 10.00 L');
  assert.equal(pdfINR(21500000, 'lakhs').includes('₹'), false);
  assert.equal(pdfINR(21500000, 'lakhs'), 'INR 215.00 L');

  const [deccan] = createDemoWorkspaces();
  const bundle = computeRatios(deccan.statements[1], deccan.statements[0], null, DEFAULT_WARNING_THRESHOLDS);
  const csv = buildRatiosCsv(deccan.profile.name, 'FY 2025-26', 'FY 2024-25', bundle.ratios, 'lakhs');
  assert.equal(csv.split('\n').length, 16); // 1 header + 15 ratios
});

test('Screener.in period label normalization handles serial dates, ISO dates, short months, and FY labels', () => {
  // Excel serial 45747 = 2025-03-31
  assert.equal(parseScreenerPeriodLabel(45747), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('2024-03-31'), 'FY 2023-24');
  assert.equal(parseScreenerPeriodLabel('2024-12-31'), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('Mar-25'), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('Mar 2025'), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('FY 2024-25'), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('not-a-date'), null);
});

test('Screener.in Data Sheet parser converts Crores to INR, reconciles memo rows, and guards condensed lines', () => {
  // Two annual columns in ₹ Crores
  // FY 2023-24: E&L = 10 + 40 + 25 + 15 = 90; Assets = 35 (Net Block) + 5 (CWIP) + 5 (Inv) + 45 (Other Assets incl. memo: Rec 18 + Inv 12 + Cash 5 = 35, non-memo Other CA = 10) = 90
  // FY 2024-25: E&L = 10 + 52 + 20 + 18 = 100; Assets = 40 + 4 + 6 + 50 (memo: Rec 22 + Inv 14 + Cash 6 = 42, non-memo Other CA = 8) = 100
  const matrix: unknown[][] = [
    ['COMPANY NAME', 'Example Listed Gears Ltd'],
    ['PROFIT & LOSS'],
    ['Report Date', '2024-03-31', '2025-03-31'],
    ['Sales', 120, 150],
    ['Raw Material Cost', 65, 78],
    ['Change in Inventory', 3, 2],
    ['Power and Fuel', 5, 6],
    ['Other Mfr. Exp', 4, 5],
    ['Employee Cost', 12, 15],
    ['Selling and admin', 8, 9],
    ['Other Expenses', 2, 3],
    ['Other Income', 1, 2],
    ['Depreciation', 5, 6],
    ['Interest', 3, 2.5],
    ['Tax', 4, 5.5],
    ['BALANCE SHEET'],
    ['Report Date', '2024-03-31', '2025-03-31'],
    ['Equity Share Capital', 10, 10],
    ['Reserves', 40, 52],
    ['Borrowings', 25, 20],
    ['Other Liabilities', 15, 18],
    ['Total', 90, 100],
    ['Net Block', 35, 40],
    ['Capital Work in Progress', 5, 4],
    ['Investments', 5, 6],
    ['Other Assets', 45, 50],
    ['Total', 90, 100],
    ['Receivables', 18, 22],
    ['Inventory', 12, 14],
    ['Cash & Bank', 5, 6],
    ['CASH FLOW:'],
    ['Report Date', '2024-03-31', '2025-03-31'],
    ['Cash from Operating Activity', 18.5, 24.2],
    ['QUARTERLY'],
    ['Report Date', '2025-03-31', '2025-06-30'],
    ['Sales', 40, 42],
  ];

  const parsed = parseScreenerSheetMatrix(matrix, 'Data Sheet');
  assert.equal(parsed.companyName, 'Example Listed Gears Ltd');
  assert.deepEqual(parsed.detectedPeriods, ['FY 2023-24', 'FY 2024-25']);

  const resLT = buildStatementsFromScreener(parsed, {
    selectedPeriods: ['FY 2024-25'],
    sourceUnit: 'crores',
    debtPlacement: 'longTerm',
  });
  assert.equal(resLT.statements.length, 1);
  const fy25 = resLT.statements[0];

  // Conversion precision: ₹150 Cr = ₹1,500,000,000
  assert.equal(fy25.pnl.revenueFromOperations, 1500000000);
  // COGS = (78 - 2 + 6 + 5) = 87 Cr
  assert.equal(fy25.pnl.costOfGoodsSold, 870000000);
  // Other OpEx = (9 + 3) = 12 Cr
  assert.equal(fy25.pnl.otherOperatingExpenses, 120000000);
  // Operating Cash Flow = 24.2 Cr
  assert.equal(fy25.additional.operatingCashFlow, 242000000);
  // Scheduled Principal Repayment stays strictly null
  assert.equal(fy25.additional.scheduledPrincipalRepayment, null);
  // Opening balances pulled from FY 2023-24
  assert.equal(fy25.additional.openingReceivables, 180000000);
  assert.equal(fy25.additional.openingInventory, 120000000);
  assert.equal(fy25.additional.openingPayables, null);
  // Borrowings placement
  assert.equal(fy25.balanceSheet.longTermBorrowings, 200000000);
  assert.equal(fy25.balanceSheet.shortTermBorrowings, 0);
  // Memo-row deduction leaves Other Current Assets = 50 - (22 + 14 + 6) = 8 Cr and BS reconciles exactly
  assert.equal(fy25.balanceSheet.otherCurrentAssets, 80000000);
  const bs = deriveBalanceSheet(fy25.balanceSheet);
  assert.equal(bs.isReconciled, true);
  assert.equal(bs.difference, 0);
  // Warnings populated for Borrowings split and Other Liabilities (optional Principal Repayment no longer nags)
  assert.ok(resLT.condensedWarnings.length >= 2);
  assert.equal(resLT.condensedWarnings.some((w) => w.includes('Scheduled Principal')), false);
  assert.ok(resLT.mappingNotes.some((n) => n.includes('memo rows')));

  // Switching debtPlacement to shortTerm moves Borrowings cleanly
  const resST = buildStatementsFromScreener(parsed, {
    selectedPeriods: ['FY 2024-25'],
    sourceUnit: 'crores',
    debtPlacement: 'shortTerm',
  });
  assert.equal(resST.statements[0].balanceSheet.longTermBorrowings, 0);
  assert.equal(resST.statements[0].balanceSheet.shortTermBorrowings, 200000000);

  // Invalid sheet without P&L / BS throws clear error
  assert.throws(
    () => parseScreenerSheetMatrix([['Random Header', 'Value'], ['Foo', 123]], 'Sheet1'),
    /PROFIT & LOSS/
  );
});

test('Banking classification, account masking, date validation, and duplicate detection', () => {
  assert.deepEqual(maskAccountNumber('12345678904821'), {
    masked: 'XXXX XXXX 4821',
    last4: '4821',
  });
  assert.equal(parseBankDate('31/03/2026'), '2026-03-31');
  assert.equal(parseBankDate('31/02/2026'), null); // invalid calendar date
  assert.equal(parseBankDate('2025-04-07'), '2025-04-07');

  const own = classifyNarration('Own A/c Transfer Sweep to ICICI CC 7304', 500000, null, {
    knownAccountLast4s: ['7304'],
  });
  assert.equal(own.category, 'Own Account Transfer');
  assert.equal(own.isOwnAccountTransfer, true);

  const emiRet = classifyNarration('NACH RET EMI Return Insufficient Funds SBI TL', 720000, null);
  assert.equal(emiRet.isSuspectedEmiReturn, true);
  assert.equal(emiRet.isReturnOrBounce, true);

  const penal = classifyNarration('Penal Charges NACH Return Fee Bounce Chg', 5900, null);
  assert.equal(penal.isPenalCharge, true);
  assert.equal(penal.category, 'Bank Charges');

  const gst = classifyNarration('GST PAYMENT CBIC CPIN25042700192837', 185000, null);
  assert.equal(gst.category, 'GST');

  // Revalidation flags blank amounts and duplicate rows without coercing to 0
  const sampleTxn = {
    id: 't1',
    accountId: 'a1',
    transactionDate: '2025-04-02',
    valueDate: '2025-04-02',
    narration: 'NEFT CR Customer INV-101',
    debit: null,
    credit: 100000,
    closingBalance: 200000,
    referenceNumber: 'REF1',
    category: 'Customer Receipts' as const,
    confidence: 'high' as const,
    classificationSource: 'rule' as const,
    classificationReason: 'test',
    isOwnAccountTransfer: false,
    isSuspectedEmiReturn: false,
    isReturnOrBounce: false,
    isPenalCharge: false,
    needsReview: false,
    importSource: 'csv' as const,
  };
  const valRes = revalidateBankTransactions(
    [sampleTxn, { ...sampleTxn, id: 't2' }, { ...sampleTxn, id: 't3', credit: null, debit: null, referenceNumber: 'REF3' }],
    [],
    100000,
    null
  );
  assert.equal(valRes.hasBlockingErrors, true);
  assert.equal(valRes.duplicateKeys.length, 1);
});

test('Banking demo workspaces compute healthy vs stressed conduct, reconciliation bridge, and CSV export', () => {
  const [deccan, kaveri] = createDemoWorkspaces();
  assert.ok(deccan.banking && kaveri.banking);

  // Healthy company: Deccan Precision
  const dOv = computeBankingOverview(
    deccan.banking!.accounts,
    deccan.banking!.transactions,
    'all',
    { mode: 'all' }
  );
  const dEmi = analyzeEmiConduct(deccan.banking!.transactions);
  const dCc = analyzeCcOdAccounts(
    deccan.banking!.accounts,
    deccan.banking!.transactions,
    { mode: 'all' },
    DEFAULT_BANKING_THRESHOLDS
  );
  assert.ok(dOv.ownAccountTransfersExcluded > 0, 'Own-account sweeps must be excluded from external turnover');
  assert.equal(dOv.totalCredits - dOv.externalCredits, dOv.ownAccountTransfersExcluded / 2);
  assert.equal(dEmi.suspectedReturnCount, 0);
  assert.equal(dCc.length, 1);
  assert.equal(dCc[0].daysAboveEffectiveLimit, 0);

  const dRec = buildFinancialBankReconciliation(
    deccan.statements[1],
    deccan.statements[0],
    dOv,
    deccan.banking!.transactions,
    deccan.banking!.accounts.length
  );
  assert.equal(dRec.identifiedCustomerReceipts, dOv.identifiedBusinessReceipts);
  assert.equal(
    dRec.receiptsVsExpectedGap,
    dRec.identifiedCustomerReceipts - (dRec.expectedCashFromSalesExGst ?? 0)
  );

  // Stressed company: Kaveri Agro
  const kOv = computeBankingOverview(
    kaveri.banking!.accounts,
    kaveri.banking!.transactions,
    'all',
    { mode: 'all' }
  );
  const kEmi = analyzeEmiConduct(kaveri.banking!.transactions);
  const kCc = analyzeCcOdAccounts(
    kaveri.banking!.accounts,
    kaveri.banking!.transactions,
    { mode: 'all' },
    DEFAULT_BANKING_THRESHOLDS
  );
  const kWarn = evaluateBankingWarnings(
    kOv,
    kEmi,
    kCc,
    kaveri.banking!.transactions,
    DEFAULT_BANKING_THRESHOLDS,
    'lakhs'
  );
  const wMap = Object.fromEntries(kWarn.map((w) => [w.id, w.level]));
  assert.equal(wMap['emi-returns'], 'RED');
  assert.equal(wMap['falling-receipts'], 'RED');
  assert.equal(wMap['short-term-funding'], 'RED');

  const kRec = buildFinancialBankReconciliation(
    kaveri.statements[1],
    kaveri.statements[0],
    kOv,
    kaveri.banking!.transactions,
    kaveri.banking!.accounts.length
  );
  const kSummary = generateRuleBasedBankingAppraisal({
    profile: kaveri.profile,
    accounts: kaveri.banking!.accounts,
    overview: kOv,
    emi: kEmi,
    ccOdList: kCc,
    warnings: kWarn,
    reconciliation: kRec,
    unit: 'lakhs',
  });
  assert.equal(kSummary.source, 'rule-based');
  assert.ok(kSummary.keyConcerns.length > 0);

  const csv = buildClassifiedTransactionsCsv(
    deccan.banking!.accounts,
    deccan.banking!.transactions.slice(0, 5)
  );
  assert.equal(csv.split('\n').length, 6);

  // Actual PDF generation check for healthy, stressed, and empty banking states
  const checkPdf = (doc: ReturnType<typeof buildBankingReportPdfDoc>, label: string) => {
    const out = doc.output('arraybuffer');
    const bytes = new Uint8Array(out);
    const header = new TextDecoder().decode(bytes.slice(0, 5));
    assert.equal(header, '%PDF-', `${label} PDF must start with %PDF-`);
    assert.ok(bytes.byteLength > 8000, `${label} PDF unexpectedly small (${bytes.byteLength} bytes)`);
    assert.ok(doc.getNumberOfPages() >= 3, `${label} PDF should have at least 3 pages`);
  };

  const dSummary = generateRuleBasedBankingAppraisal({
    profile: deccan.profile,
    accounts: deccan.banking!.accounts,
    overview: dOv,
    emi: dEmi,
    ccOdList: dCc,
    warnings: evaluateBankingWarnings(dOv, dEmi, dCc, deccan.banking!.transactions, DEFAULT_BANKING_THRESHOLDS, 'lakhs'),
    reconciliation: dRec,
    unit: 'lakhs',
  });
  checkPdf(
    buildBankingReportPdfDoc({
      profile: deccan.profile,
      accounts: deccan.banking!.accounts,
      transactions: deccan.banking!.transactions,
      overview: dOv,
      emi: dEmi,
      ccOdList: dCc,
      warnings: evaluateBankingWarnings(dOv, dEmi, dCc, deccan.banking!.transactions, DEFAULT_BANKING_THRESHOLDS, 'lakhs'),
      reconciliation: dRec,
      summary: dSummary,
      unit: 'lakhs',
    }),
    'Deccan'
  );
  checkPdf(
    buildBankingReportPdfDoc({
      profile: kaveri.profile,
      accounts: kaveri.banking!.accounts,
      transactions: kaveri.banking!.transactions,
      overview: kOv,
      emi: kEmi,
      ccOdList: kCc,
      warnings: kWarn,
      reconciliation: kRec,
      summary: { ...kSummary, repaymentConduct: 'Long wrapped narrative '.repeat(12) },
      unit: 'crores',
    }),
    'Kaveri'
  );

  // WinAnsi sanitizer strips problematic Unicode glyphs
  assert.equal(toPdfSafeText('₹5 L ≥ ₹2 L ≤ ₹9 L → ok · —'), 'INR 5 L >= INR 2 L <= INR 9 L -> ok | -');
});

test('Financial–Banking Reconciliation bridges: Sales, Purchases, Borrowings, Interest, exclusions, and missing/partial data', () => {
  const [deccan, kaveri] = createDemoWorkspaces();
  const [prev, curr] = deccan.statements;
  const bundle = computeRatios(curr, prev, null, DEFAULT_WARNING_THRESHOLDS);
  const allTxns = deccan.banking!.transactions;
  const overview = computeBankingOverview(deccan.banking!.accounts, allTxns, 'all', { mode: 'all' });
  const emi = analyzeEmiConduct(allTxns);
  const ccOd = analyzeCcOdAccounts(deccan.banking!.accounts, allTxns, { mode: 'all' }, DEFAULT_BANKING_THRESHOLDS);

  const draft = createDefaultReconciliationDraft(curr.financialYear, 'all', 'ALL');
  // Apply cash sales separation, explicit GST rate, manual adjustment, and borrowing/interest inputs
  draft.inputs.cashSales = 8000000;
  draft.inputs.gstRatePct = 18;
  draft.inputs.customerAdvancesMovement = 500000;
  draft.inputs.creditNotesAndWriteOffs = 200000;
  draft.inputs.declaredPurchases = 120000000;
  draft.inputs.openingInterestPayable = 100000;
  draft.inputs.closingInterestPayable = 250000;
  draft.inputs.capitalisedInterest = 50000;
  draft.inputs.nonBankInterest = 100000;
  draft.inputs.termLoanOpening = prev.balanceSheet.longTermBorrowings;
  draft.inputs.termLoanClosing = curr.balanceSheet.longTermBorrowings;
  draft.inputs.ccOdOpening = prev.balanceSheet.shortTermBorrowings;
  draft.inputs.ccOdClosing = curr.balanceSheet.shortTermBorrowings;
  draft.adjustments.push({
    id: 'adj-1',
    section: 'sales',
    label: 'Cheque in transit',
    amount: 300000,
    direction: 'add',
    remark: 'Cleared 2 Apr',
    evidenceRef: 'BRS-01',
    createdAt: '2026-04-02T00:00:00Z',
  });
  draft.reviews['sales-gap'] = {
    itemKey: 'sales-gap',
    section: 'sales',
    title: 'Sales vs Bank Customer Receipts Variance',
    differenceAmount: 0,
    explanationCategory: 'GST Timing / Component',
    remarks: 'Checked against GSTR-1',
    supportingReference: 'GSTR1-FY26',
    status: 'Verified',
    updatedAt: '2026-04-02T00:00:00Z',
  };

  const res = computeFinancialBankingReconciliation({
    currentStmt: curr,
    previousStmt: prev,
    ratioBundle: bundle,
    allAccounts: deccan.banking!.accounts,
    selectedAccountId: 'all',
    filteredTxns: allTxns,
    overview,
    emi,
    ccOdList: ccOd,
    draft,
    unit: 'lakhs',
    periodLabel: 'Full Statement Period',
  });

  // Sales bridge formula verification
  const openRec = curr.additional.openingReceivables!;
  const closeRec = curr.balanceSheet.tradeReceivables!;
  const creditSales = curr.pnl.revenueFromOperations! - 8000000;
  const expectedGst = Math.round(creditSales * 0.18);
  const expectedSalesExplained = expectedGst + 500000 - 200000 + 300000;
  const expectedCollections = openRec + creditSales - closeRec + expectedSalesExplained;
  assert.equal(res.salesBridge.explainedDifference, expectedSalesExplained);
  assert.equal(res.salesBridge.expectedAmount, expectedCollections);
  assert.ok(res.excludedCreditsBreakdown.ownAccountTransfers > 0);
  assert.ok(getDrilldownTransactions(allTxns, 'receipts').length > 0);
  assert.ok(getDrilldownTransactions(allTxns, 'excluded-credits').length > 0);

  // Purchases uses declared actual figure (not COGS estimate)
  assert.equal(
    res.purchasesBridge.expectedAmount,
    curr.additional.openingPayables! + 120000000 - curr.balanceSheet.tradePayables!
  );
  assert.equal(res.purchasesBridge.rows[0].source, 'Manual Input');

  // Borrowings opening + disbursements - principal = expected closing
  const openDebt = prev.balanceSheet.longTermBorrowings! + prev.balanceSheet.shortTermBorrowings!;
  assert.equal(
    res.borrowingsBridge.expectedAmount,
    openDebt + res.excludedCreditsBreakdown.loanDisbursements - curr.additional.scheduledPrincipalRepayment!
  );
  assert.equal(res.borrowingsBridge.splitBreakdown.length, 3);

  // Interest bridge accounts for accrual change (250k - 100k = 150k), capitalised (50k), and non-bank (100k)
  assert.equal(
    res.interestBridge.expectedAmount,
    curr.pnl.interest! - 150000 - 50000 - 100000
  );

  // Without declared purchases, engine uses COGS + inventory adjustment and warns (never equates COGS directly)
  const estDraft = createDefaultReconciliationDraft(curr.financialYear, 'all', 'ALL');
  const estRes = computeFinancialBankingReconciliation({
    currentStmt: curr,
    previousStmt: prev,
    ratioBundle: bundle,
    allAccounts: deccan.banking!.accounts,
    selectedAccountId: 'all',
    filteredTxns: allTxns,
    overview,
    emi,
    ccOdList: ccOd,
    draft: estDraft,
    unit: 'lakhs',
    periodLabel: 'Full Statement Period',
  });
  assert.equal(estRes.purchasesBridge.rows[0].source, 'COGS + Inventory Estimate');
  assert.ok(estRes.purchasesBridge.missingInformation.some((m) => m.includes('Actual Purchases')));

  // Missing data / empty banking returns Insufficient Data & "Not Fully Reconciled"
  const emptyOv = computeBankingOverview([], [], 'all', { mode: 'all' });
  const missingRes = computeFinancialBankingReconciliation({
    currentStmt: null,
    previousStmt: null,
    ratioBundle: null,
    allAccounts: [],
    selectedAccountId: 'all',
    filteredTxns: [],
    overview: emptyOv,
    emi: analyzeEmiConduct([]),
    ccOdList: [],
    draft: estDraft,
    unit: 'lakhs',
    periodLabel: 'Full Statement Period',
  });
  assert.equal(missingRes.salesBridge.status, 'Insufficient Data');
  assert.ok(missingRes.salesBridge.statusNote.includes('Not Fully Reconciled'));
  assert.equal(missingRes.borrowingsBridge.status, 'Insufficient Data');

  // Partial period coverage (<12 months) & single-account scope emit explicit limitation warnings
  const partialTxns = allTxns.filter((t) => t.transactionDate.startsWith('2025-04'));
  const partialOv = computeBankingOverview(
    deccan.banking!.accounts,
    partialTxns,
    deccan.banking!.accounts[0].id,
    { mode: 'monthly', selectedMonth: '2025-04' }
  );
  const partialRes = computeFinancialBankingReconciliation({
    currentStmt: curr,
    previousStmt: prev,
    ratioBundle: bundle,
    allAccounts: deccan.banking!.accounts,
    selectedAccountId: deccan.banking!.accounts[0].id,
    filteredTxns: partialTxns,
    overview: partialOv,
    emi: analyzeEmiConduct(partialTxns),
    ccOdList: [],
    draft: estDraft,
    unit: 'lakhs',
    periodLabel: 'Apr 2025',
  });
  assert.equal(partialRes.isFullYearCoverage, false);
  assert.ok(partialRes.coverageLimitations.some((l) => l.includes('Partial period coverage')));
  assert.ok(partialRes.coverageLimitations.some((l) => l.includes('Single-account view')));

  // Stressed company triggers evidence-based conduct cross-observations
  const [kPrev, kCurr] = kaveri.statements;
  const kBundle = computeRatios(kCurr, kPrev, null, DEFAULT_WARNING_THRESHOLDS);
  const kTxns = kaveri.banking!.transactions;
  const kOv = computeBankingOverview(kaveri.banking!.accounts, kTxns, 'all', { mode: 'all' });
  const kRes = computeFinancialBankingReconciliation({
    currentStmt: kCurr,
    previousStmt: kPrev,
    ratioBundle: kBundle,
    allAccounts: kaveri.banking!.accounts,
    selectedAccountId: 'all',
    filteredTxns: kTxns,
    overview: kOv,
    emi: analyzeEmiConduct(kTxns),
    ccOdList: analyzeCcOdAccounts(kaveri.banking!.accounts, kTxns, { mode: 'all' }, DEFAULT_BANKING_THRESHOLDS),
    draft: createDefaultReconciliationDraft(kCurr.financialYear, 'all', 'ALL'),
    unit: 'lakhs',
    periodLabel: 'Full Statement Period',
  });
  assert.ok(kRes.crossObservations.some((o) => o.level === 'RED'));

  // Reconciliation CSV export contains bridge rows, manual adjustments, and review decision
  const csv = buildReconciliationCsv(deccan.profile.name, res, draft);
  assert.ok(csv.includes('Cheque in transit'));
  assert.ok(csv.includes('Verified'));
  assert.ok(csv.includes('GSTR1-FY26'));
});

test('Credit Appraisal report (A–M), edit-preserving regeneration, PDF generation, and storage round-trip', () => {
  const [, kaveri] = createDemoWorkspaces();
  const [kPrev, kCurr] = kaveri.statements;
  const kBundle = computeRatios(kCurr, kPrev, null, DEFAULT_WARNING_THRESHOLDS);
  const kWarn = evaluateEarlyWarnings(kCurr, kPrev, kBundle, DEFAULT_WARNING_THRESHOLDS, 'lakhs');
  const kDebtors = analyzeAgeing(kaveri.receivables, 'debtor', kaveri.profile.analysisDate, kCurr.balanceSheet.tradeReceivables);
  const kCreditors = analyzeAgeing(kaveri.payables, 'creditor', kaveri.profile.analysisDate, kCurr.balanceSheet.tradePayables);
  const kBaseCf = runCashFlowScenario(kaveri.cashFlowBaseline, 'base', SCENARIO_PRESETS.base.adjustments);
  const kDownCf = runCashFlowScenario(kaveri.cashFlowBaseline, 'downside', SCENARIO_PRESETS.downside.adjustments);
  const kTxns = kaveri.banking!.transactions;
  const kOv = computeBankingOverview(kaveri.banking!.accounts, kTxns, 'all', { mode: 'all' });
  const kEmi = analyzeEmiConduct(kTxns);
  const kCc = analyzeCcOdAccounts(kaveri.banking!.accounts, kTxns, { mode: 'all' }, DEFAULT_BANKING_THRESHOLDS);
  const kRecon = computeFinancialBankingReconciliation({
    currentStmt: kCurr,
    previousStmt: kPrev,
    ratioBundle: kBundle,
    allAccounts: kaveri.banking!.accounts,
    selectedAccountId: 'all',
    filteredTxns: kTxns,
    overview: kOv,
    emi: kEmi,
    ccOdList: kCc,
    draft: createDefaultReconciliationDraft(kCurr.financialYear, 'all', 'ALL'),
    unit: 'lakhs',
    periodLabel: 'Full Statement Period',
  });

  const report = generateRuleBasedCreditAppraisal({
    profile: kaveri.profile,
    currentStmt: kCurr,
    previousStmt: kPrev,
    ratioBundle: kBundle,
    warningSignals: kWarn,
    debtors: kDebtors,
    creditors: kCreditors,
    baseCashFlow: kBaseCf,
    downsideCashFlow: kDownCf,
    bankingOverview: kOv,
    emi: kEmi,
    ccOdList: kCc,
    reconciliation: kRecon,
    unit: 'lakhs',
    version: 1,
    analystName: 'CA Test Analyst',
  });

  assert.equal(report.source, 'rule-based');
  assert.equal(report.preliminaryOutcome, 'Concerns Identified');
  assert.ok(report.executiveView.length > 50);
  assert.ok(report.keyRisks.length >= 2);
  assert.ok(report.informationRequired.length >= 1);
  assert.ok(report.suggestedCreditConditions.length >= 3);
  assert.ok(report.assumptionsAndLimitations.length >= 3);

  // Edit one section and regenerate another: edited section must stay untouched
  const edited = {
    ...report,
    executiveView: 'Custom analyst executive summary preserved.',
    editedSections: ['executiveView' as const],
  };
  const fresh = generateRuleBasedCreditAppraisal({
    profile: kaveri.profile,
    currentStmt: kCurr,
    previousStmt: kPrev,
    ratioBundle: kBundle,
    warningSignals: kWarn,
    debtors: kDebtors,
    creditors: kCreditors,
    baseCashFlow: kBaseCf,
    downsideCashFlow: kDownCf,
    bankingOverview: kOv,
    emi: kEmi,
    ccOdList: kCc,
    reconciliation: kRecon,
    unit: 'crores',
    version: 1,
    analystName: 'CA Test Analyst',
  });
  const merged = mergeRegeneratedSections(edited, fresh, ['repaymentCapacity']);
  assert.equal(merged.executiveView, 'Custom analyst executive summary preserved.');
  assert.ok(merged.editedSections.includes('executiveView'));
  assert.equal(merged.repaymentCapacity, fresh.repaymentCapacity);

  // PDF generation succeeds with %PDF- header and multiple pages
  const doc = buildCreditAppraisalPdfDoc({
    profile: kaveri.profile,
    report: merged,
    reconciliation: kRecon,
    unit: 'lakhs',
  });
  const pdfBytes = new Uint8Array(doc.output('arraybuffer'));
  assert.equal(new TextDecoder().decode(pdfBytes.slice(0, 5)), '%PDF-');
  assert.ok(pdfBytes.byteLength > 8000);
  assert.ok(doc.getNumberOfPages() >= 2);

  // Storage & JSON backup round-trip preserve reconciliationDrafts and creditAppraisals per company
  const mem = new Map<string, string>();
  const mockStorage: StorageLike = {
    getItem: (k) => mem.get(k) ?? null,
    setItem: (k, v) => { mem.set(k, v); },
    removeItem: (k) => { mem.delete(k); },
  };
  const store = loadWorkspaceStore(mockStorage);
  const kDraft = createDefaultReconciliationDraft(kCurr.financialYear, 'all', 'ALL');
  kDraft.inputs.cashSales = 123456;
  store.companies[1].reconciliationDrafts = { [kDraft.draftKey]: kDraft };
  store.companies[1].creditAppraisals = [merged];
  assert.equal(saveWorkspaceStore(store, mockStorage).ok, true);

  const reloaded = loadWorkspaceStore(mockStorage);
  assert.equal(reloaded.companies[0].creditAppraisals?.length ?? 0, 0); // Company isolation preserved
  assert.equal(reloaded.companies[1].creditAppraisals?.length, 1);
  assert.equal(reloaded.companies[1].reconciliationDrafts?.[kDraft.draftKey]?.inputs.cashSales, 123456);

  const backup = importWorkspaceJson(exportWorkspaceJson(store));
  assert.equal(backup.error, undefined);
  assert.equal(backup.store?.companies[1].creditAppraisals?.length, 1);
  assert.equal(backup.store?.companies[1].reconciliationDrafts?.[kDraft.draftKey]?.inputs.cashSales, 123456);
});

test('Screener.in Data Sheet regression: QUARTERS before BS never overwrites annual P&L, Tax % ignored, TTM skipped, inventory sign verified, and stale scr-* replaced cleanly', () => {
  // Real official Screener Data Sheet order: PROFIT & LOSS -> QUARTERS -> BALANCE SHEET -> CASH FLOW -> PRICE
  // Also tests reversed column order (newest first), DD/MM/YYYY date, TTM column, Tax % row, and Preference Capital + Minority Interest
  const matrix: unknown[][] = [
    ['COMPANY NAME', 'Real Layout Screener Ltd'],
    ['Units: Rs. Crores'],
    ['PROFIT & LOSS'],
    ['Report Date', '31/03/2025', '31/03/2024', 'TTM'],
    ['Sales', 200, 160, 210],
    ['Raw Material Cost', 100, 80, 105],
    // Opening - Closing = +10 -> must be ADDED to COGS to match PBT!
    ['Change in Inventory', 10, 5, 0],
    ['Power and Fuel', 5, 4, 5],
    ['Other Mfr. Exp', 5, 4, 5],
    ['Employee Cost', 20, 16, 21],
    ['Selling and admin', 10, 8, 10],
    ['Other Expenses', 4, 3, 4],
    ['Other Income', 6, 4, 6],
    ['Depreciation', 8, 7, 8],
    ['Interest', 4, 3, 4],
    // Expected PBT = 200 - (100+10+5+5) - 20 - (10+4) + 6 - 8 - 4 = 40
    ['Profit before tax', 40, 34, 44],
    ['Tax', 10, 8.5, 11],
    ['Tax %', 25, 25, 25], // Must NOT overwrite Tax rupee value!
    ['Net profit', 30, 25.5, 33],
    ['QUARTERS'],
    ['Report Date', '31/03/2025', '31/12/2024'],
    ['Sales', 55, 48], // Quarterly values must NEVER overwrite annual P&L!
    ['Depreciation', 2, 2],
    ['Interest', 1, 1],
    ['Tax', 2.5, 2],
    ['Net profit', 8, 6],
    ['BALANCE SHEET'],
    ['Report Date', '31/03/2025', '31/03/2024'],
    ['Equity Share Capital', 20, 20],
    ['Preference Capital', 5, 5],
    ['Reserves', 80, 60],
    ['Minority Interest', 5, 5],
    ['Borrowings', 40, 50],
    ['Other Liabilities', 30, 25],
    ['Total', 180, 165],
    ['Net Block', 70, 65],
    ['Intangible Assets', 10, 10],
    ['Capital Work in Progress', 5, 5],
    ['Investments', 15, 15],
    // Other Assets (80) ALREADY includes memo rows: Rec 30 + Inv 20 + Cash 10 = 60 -> residual Other CA = 20
    ['Other Assets', 80, 70],
    ['Total', 180, 165],
    ['Receivables', 30, 25],
    ['Inventory', 20, 18],
    ['Cash & Bank', 10, 7],
    ['CASH FLOW:'],
    ['Report Date', '31/03/2025', '31/03/2024'],
    ['Cash from Operating Activity', 36, 28],
    ['PRICE:'],
    ['Report Date', '31/03/2025'],
  ];

  const parsed = parseScreenerSheetMatrix(matrix, 'Data Sheet');
  assert.deepEqual(parsed.detectedPeriods, ['FY 2023-24', 'FY 2024-25']); // Sorted ascending, TTM excluded
  assert.ok(parsed.ignoredSections.includes('QUARTERS'));
  assert.ok(parsed.skippedColumns.includes('TTM'));
  assert.equal(parsed.defaultUnit, 'crores');

  const mapped = buildStatementsFromScreener(parsed, {
    selectedPeriods: ['FY 2023-24', 'FY 2024-25'],
    sourceUnit: 'crores',
    debtPlacement: 'longTerm',
  });
  const fy25 = mapped.statements[1];
  const chk25 = mapped.sourceChecks[1];

  // Verify QUARTERS did NOT overwrite annual Sales, Dep, Interest, Tax
  assert.equal(fy25.pnl.revenueFromOperations, 2000000000);
  assert.equal(fy25.pnl.depreciation, 80000000);
  assert.equal(fy25.pnl.interest, 40000000);
  assert.equal(fy25.pnl.tax, 100000000); // NOT 25 (Tax %) and NOT 2.5 (Quarterly)

  // Verify Change in Inventory sign auto-verified as "add" to match Screener PBT = 40 Cr
  assert.equal(chk25.inventorySignConvention, 'add');
  assert.equal(chk25.pbtDiffInr, 0);
  assert.equal(chk25.patDiffInr, 0);
  assert.equal(chk25.bsDiffInr, 0);
  assert.equal(chk25.status, 'match');

  // Verify BS preserves Preference Capital + Minority Interest + Intangibles and reconciles cleanly
  const bs = deriveBalanceSheet(fy25.balanceSheet);
  assert.equal(bs.isReconciled, true);
  assert.equal(bs.totalEquityAndLiabilities, 1800000000);
  assert.equal(bs.totalAssets, 1800000000);
  assert.equal(fy25.balanceSheet.otherCurrentAssets, 200000000);

  // Verify DD/MM/YYYY parsing directly
  assert.equal(parseScreenerPeriodLabel('31/03/2025'), 'FY 2024-25');
  assert.equal(parseScreenerPeriodLabel('TTM'), null);

  // Verify clean replacement removes stale scr-* statements while preserving manual ones
  const manualStmt = structuredClone(fy25);
  manualStmt.id = 'manual-fy2022';
  manualStmt.financialYear = 'FY 2022-23';
  const staleScr = structuredClone(fy25);
  staleScr.id = 'scr-old-corrupted';
  staleScr.financialYear = 'FY 2020-21';

  const replaced = mergeScreenerStatements([manualStmt, staleScr], mapped.statements, true);
  assert.deepEqual(
    replaced.map((s) => s.financialYear),
    ['FY 2022-23', 'FY 2023-24', 'FY 2024-25']
  );
  assert.equal(replaced.some((s) => s.id === 'scr-old-corrupted'), false);
  assert.equal(replaced.some((s) => s.id === 'manual-fy2022'), true);
});

test('Optional additional fields stay silent when blank, warn on invalid text, and auto-pull prior year opening balances', () => {
  const headers = [
    'Financial Year',
    'Revenue from Operations',
    'Other Income',
    'Cost of Goods Sold',
    'Employee Expenses',
    'Other Operating Expenses',
    'Depreciation',
    'Interest',
    'Tax',
    'Capital / Equity',
    'Reserves',
    'Long-Term Borrowings',
    'Short-Term Borrowings',
    'Trade Payables',
    'Other Current Liabilities',
    'Other Non-Current Liabilities',
    'Net Fixed Assets',
    'Inventory',
    'Trade Receivables',
    'Cash and Bank',
    'Other Current Assets',
    'Other Non-Current Assets',
    'Intangible Assets',
    'Scheduled Principal Repayment',
  ];
  const mapping = autoMapStatementColumns(headers);
  const rows = [
    {
      'Financial Year': 'FY 2024-25',
      'Revenue from Operations': '10000000',
      'Other Income': '0',
      'Cost of Goods Sold': '6000000',
      'Employee Expenses': '1000000',
      'Other Operating Expenses': '500000',
      Depreciation: '500000',
      Interest: '200000',
      Tax: '300000',
      'Capital / Equity': '4000000',
      Reserves: '1000000',
      'Long-Term Borrowings': '0',
      'Short-Term Borrowings': '0',
      'Trade Payables': '1500000',
      'Other Current Liabilities': '0',
      'Other Non-Current Liabilities': '0',
      'Net Fixed Assets': '3000000',
      Inventory: '1200000',
      'Trade Receivables': '1800000',
      'Cash and Bank': '500000',
      'Other Current Assets': '0',
      'Other Non-Current Assets': '0',
      'Intangible Assets': '0',
      'Scheduled Principal Repayment': '', // blank optional -> zero warnings!
    },
    {
      'Financial Year': 'FY 2025-26',
      'Revenue from Operations': '12000000',
      'Other Income': '0',
      'Cost of Goods Sold': '7000000',
      'Employee Expenses': '1200000',
      'Other Operating Expenses': '600000',
      Depreciation: '550000',
      Interest: '220000',
      Tax: '350000',
      'Capital / Equity': '4000000',
      Reserves: '2000000',
      'Long-Term Borrowings': '0',
      'Short-Term Borrowings': '0',
      'Trade Payables': '1700000',
      'Other Current Liabilities': '0',
      'Other Non-Current Liabilities': '0',
      'Net Fixed Assets': '3200000',
      Inventory: '1400000',
      'Trade Receivables': '2100000',
      'Cash and Bank': '1000000',
      'Other Current Assets': '0',
      'Other Non-Current Assets': '0',
      'Intangible Assets': '0',
      'Scheduled Principal Repayment': '', // blank optional -> zero warnings!
    },
  ];

  const res = buildAndValidateStatements(rows, mapping);
  assert.equal(res.hasBlockingErrors, false);
  // Zero optional-field missing warnings!
  assert.equal(res.issues.length, 0);

  // Auto-opening balances pulled from FY 2024-25 closing balances into FY 2025-26
  const fy26 = res.statements[1];
  assert.equal(fy26.additional.openingReceivables, 1800000);
  assert.equal(fy26.additional.openingInventory, 1200000);
  assert.equal(fy26.additional.openingPayables, 1500000);
  // Scheduled Principal remains null -> DSCR stays null (never coerced to 0)
  assert.equal(fy26.additional.scheduledPrincipalRepayment, null);
  const bundle = computeRatios(fy26, res.statements[0], null, DEFAULT_WARNING_THRESHOLDS);
  const dscr = bundle.ratios.find((r) => r.id === 'dscr');
  assert.equal(dscr?.currentValue, null);

  // Explicit user-entered opening balance takes precedence over auto-pull
  const withExplicit = structuredClone(res.statements);
  withExplicit[1].additional.openingReceivables = 999999;
  const normalized = applyAutoOpeningBalances(withExplicit);
  assert.equal(normalized[1].additional.openingReceivables, 999999);
  assert.equal(normalized[1].additional.openingInventory, 1200000);

  // Invalid non-numeric text in an optional field still warns cleanly
  const badRows = [
    { ...rows[0], 'Scheduled Principal Repayment': 'not-a-number' },
  ];
  const badRes = buildAndValidateStatements(badRows, mapping);
  assert.equal(badRes.hasBlockingErrors, false);
  assert.equal(badRes.issues.length, 1);
  assert.equal(badRes.issues[0].severity, 'warning');
});

test('Financial PDF Extractor enforces 13-field allowlist, converts units accurately, and labels missing fields Not Found', () => {
  assert.equal(PDF_EXTRACTOR_FIELDS.length, 13);

  // Unit normalization & exact conversion
  assert.equal(normalizePdfUnit('₹ in Lakhs'), 'lakhs');
  assert.equal(normalizePdfUnit('Rs. Cr'), 'crores');
  assert.equal(normalizePdfUnit('USD Millions'), 'millions');
  assert.equal(normalizePdfUnit("INR '000"), 'thousands');
  assert.equal(normalizePdfUnit('Rupees'), 'rupees');

  assert.equal(convertToRupees(125.5, 'rupees'), 126);
  assert.equal(convertToRupees(42, 'thousands'), 42_000);
  assert.equal(convertToRupees(18.5, 'lakhs'), 1_850_000);
  assert.equal(convertToRupees(3.25, 'crores'), 32_500_000);
  assert.equal(convertToRupees(2.4, 'millions'), 2_400_000);
  assert.equal(convertToRupees(null, 'lakhs'), null);

  // FY normalization
  assert.equal(normalizePdfFinancialYear('For the year ended 31 March 2025'), 'FY 2024-25');
  assert.equal(normalizePdfFinancialYear('2023-2024'), 'FY 2023-24');
  assert.equal(normalizePdfFinancialYear('FY26'), 'FY 2025-26');

  // Strict allowlist + batch page remapping + missing -> Not Found
  const normalized = normalizeExtractedBatchRows(
    [
      {
        fieldKey: 'revenueFromOperations',
        financialYear: '31 March 2025',
        basis: 'standalone',
        amount: 120.5,
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 2, // maps to original page 115
        sourceLabel: 'Revenue from operations',
        confidence: 'high',
      },
      {
        fieldKey: 'ebitda',
        financialYear: '31 March 2025',
        basis: 'standalone',
        amount: null,
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 2,
        sourceLabel: '',
        confidence: 'low',
      },
      {
        fieldKey: 'profitAfterTax',
        financialYear: 'FY 2024-25',
        basis: 'consolidated',
        amount: 14.2,
        originalCurrency: 'INR',
        originalUnit: 'crores',
        pageNumber: 1, // maps to original page 112
        sourceLabel: 'Profit for the year',
        confidence: 'high',
      },
      {
        // Outside the 13-field allowlist — must be dropped!
        fieldKey: 'employeeExpenses',
        financialYear: 'FY 2024-25',
        basis: 'standalone',
        amount: 99,
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 2,
        sourceLabel: 'Employee benefits expense',
        confidence: 'high',
      },
    ],
    [112, 115, 118]
  );

  // Neither standalone nor consolidated may contain out-of-scope keys
  assert.ok(normalized.every((r) => r.fieldKey !== ('employeeExpenses' as string)));

  // Standalone view has all 13 rows with revenue populated & missing lines as not_found
  const standalone = filterRowsByBasis(normalized, 'standalone');
  assert.equal(standalone.length, 13);
  const rev = standalone.find((r) => r.fieldKey === 'revenueFromOperations');
  assert.equal(rev?.amount, 120.5);
  assert.equal(rev?.pageNumber, 115);
  assert.equal(rev?.financialYear, 'FY 2024-25');
  assert.equal(rev?.reviewStatus, 'pending');

  const ebitda = standalone.find((r) => r.fieldKey === 'ebitda');
  assert.equal(ebitda?.amount, null);
  assert.equal(ebitda?.reviewStatus, 'not_found');

  const inv = standalone.find((r) => r.fieldKey === 'inventory');
  assert.equal(inv?.amount, null);
  assert.equal(inv?.reviewStatus, 'not_found');

  // Consolidated view switches cleanly
  const consolidated = filterRowsByBasis(normalized, 'consolidated');
  assert.equal(consolidated.length, 13);
  const pat = consolidated.find((r) => r.fieldKey === 'profitAfterTax');
  assert.equal(pat?.amount, 14.2);
  assert.equal(pat?.pageNumber, 112);
});

test('Financial PDF Extractor parses page ranges, auto-detects financial pages, and slices sub-PDF preserving page map', async () => {
  const parsed = parsePageRangeInput('12-14, 2, 14, 18', 20);
  assert.equal(parsed.error, null);
  assert.deepEqual(parsed.pages, [2, 12, 13, 14, 18]);
  assert.equal(formatPageRanges(parsed.pages), '2, 12-14, 18');

  const bad = parsePageRangeInput('5-3', 20);
  assert.ok(bad.error);
  const oob = parsePageRangeInput('25', 20);
  assert.ok(oob.error);

  assert.deepEqual(chunkPagesIntoBatches([1, 2, 3, 4, 5, 6, 7, 8], 3), [
    [1, 2, 3],
    [4, 5, 6],
    [7, 8],
  ]);

  const bsText =
    'Standalone Balance Sheet as at 31 March 2025 Assets Non-current Liabilities Share Capital Other Equity Trade Receivables Trade Payables Inventories 12,450 11,200 10,800 9,500 8,400 7,300 6,200 5,100 4,000 3,000 2,500 2,100 1,900 1,800 1,500 1,200';
  const consolPnlText =
    'Consolidated Statement of Profit and Loss Revenue from operations 25,000 22,000 Expenses Depreciation and amortisation Finance costs Profit before tax Profit for the year 1,200 850 3,400 2,500 1,000 900 800 700 600 500 400 300 200';
  const scoredBs = scoreFinancialPageText(bsText);
  assert.ok(scoredBs.tags.includes('balance_sheet'));
  assert.equal(scoredBs.basisHint, 'standalone');

  const summary = buildPdfScanSummaryFromTexts([
    'Annual Report 2025 Table of Contents Chairman Letter Board Report',
    bsText,
    consolPnlText,
  ]);
  assert.equal(summary.hasStandalone, true);
  assert.equal(summary.hasConsolidated, true);
  assert.deepEqual(summary.detectedStandalonePages, [2]);
  assert.deepEqual(summary.detectedConsolidatedPages, [3]);
  // Default suggested prefers Standalone
  assert.deepEqual(summary.suggestedPages, [2]);

  // Real PDF slicing using pdf-lib
  const doc = await PDFDocument.create();
  for (let i = 0; i < 5; i++) {
    doc.addPage([595, 842]);
  }
  const fullBytes = await doc.save();
  const sliced = await slicePdfPages(fullBytes, [2, 5]);
  assert.deepEqual(sliced.pageMap, [2, 5]);
  assert.ok(sliced.byteLength > 0);
  assert.ok(sliced.base64Data.length > 20);

  const reDoc = await PDFDocument.load(Buffer.from(sliced.base64Data, 'base64'));
  assert.equal(reDoc.getPageCount(), 2);
});

test('Financial PDF Extractor imports only approved rows, guards overwrites, and recalculates ratios', () => {
  const [deccan] = createDemoWorkspaces();
  const existingLatest = deccan.statements[deccan.statements.length - 1];
  const originalRevenue = existingLatest.pnl.revenueFromOperations;
  const originalReserves = existingLatest.balanceSheet.reserves;

  const rawExtracted = normalizeExtractedBatchRows(
    [
      {
        fieldKey: 'revenueFromOperations',
        financialYear: existingLatest.financialYear,
        basis: 'standalone',
        amount: 999.5, // ₹999.5 Lakhs = ₹9,99,50,000 (conflicts with existing!)
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 1,
        sourceLabel: 'Revenue from operations',
        confidence: 'high',
      },
      {
        fieldKey: 'profitAfterTax',
        financialYear: existingLatest.financialYear,
        basis: 'standalone',
        amount: 88,
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 1,
        sourceLabel: 'Profit for the year',
        confidence: 'high',
      },
      {
        fieldKey: 'interest',
        financialYear: existingLatest.financialYear,
        basis: 'standalone',
        amount: 77,
        originalCurrency: 'INR',
        originalUnit: 'lakhs',
        pageNumber: 1,
        sourceLabel: 'Finance costs',
        confidence: 'high',
      },
      {
        fieldKey: 'tradeReceivables',
        financialYear: 'FY 2026-27',
        basis: 'standalone',
        amount: 12.5,
        originalCurrency: 'INR',
        originalUnit: 'millions',
        pageNumber: 2,
        sourceLabel: 'Trade receivables',
        confidence: 'high',
      },
    ],
    [101, 102]
  );

  // Approve revenue (conflict), PAT (reference), and FY 2026-27 receivables (new year). Leave interest PENDING!
  const reviewed = rawExtracted.map((r) => {
    if (
      r.fieldKey === 'revenueFromOperations' ||
      r.fieldKey === 'profitAfterTax' ||
      (r.fieldKey === 'tradeReceivables' && r.financialYear === 'FY 2026-27')
    ) {
      return { ...r, reviewStatus: 'approved' as const };
    }
    return r;
  });

  const plan = computePdfImportPlan(reviewed, deccan.statements, 'standalone');
  assert.equal(plan.items.length, 3); // interest excluded because pending!
  assert.equal(plan.conflicts.length, 1);
  assert.equal(plan.conflicts[0].fieldKey, 'revenueFromOperations');
  assert.equal(plan.conflicts[0].existingValue, originalRevenue);
  assert.equal(plan.conflicts[0].newValue, 99_950_000);

  // Without overwrite confirmation: existing revenue MUST stay preserved, non-conflicting & new rows apply
  const safeMerge = mergeApprovedPdfExtractions(deccan.statements, plan, false);
  assert.equal(safeMerge.skippedConflictCount, 1);
  const safeLatest = safeMerge.statements.find(
    (s) => s.financialYear === existingLatest.financialYear
  )!;
  assert.equal(safeLatest.pnl.revenueFromOperations, originalRevenue);
  assert.equal(safeLatest.pnl.reportedPat, 8_800_000);
  assert.equal(safeLatest.balanceSheet.reserves, originalReserves); // untouched!
  const safeNewYear = safeMerge.statements.find((s) => s.financialYear === 'FY 2026-27')!;
  assert.equal(safeNewYear.balanceSheet.tradeReceivables, 12_500_000); // 12.5 million INR
  // Auto-opening carryover runs automatically for FY 2026-27 from FY 2025-26 closing
  assert.equal(
    safeNewYear.additional.openingReceivables,
    existingLatest.balanceSheet.tradeReceivables
  );

  // With explicit overwrite confirmation: revenue updates, pending interest STILL untouched, ratios recalculate cleanly
  const overwriteMerge = mergeApprovedPdfExtractions(deccan.statements, plan, true);
  assert.equal(overwriteMerge.skippedConflictCount, 0);
  const updatedLatest = overwriteMerge.statements.find(
    (s) => s.financialYear === existingLatest.financialYear
  )!;
  assert.equal(updatedLatest.pnl.revenueFromOperations, 99_950_000);
  assert.equal(updatedLatest.pnl.interest, existingLatest.pnl.interest); // pending row was ignored!

  const prevStmt = overwriteMerge.statements.find((s) => s.financialYear === 'FY 2024-25') ?? null;
  const recalculated = computeRatios(
    updatedLatest,
    prevStmt,
    null,
    deccan.thresholds
  );
  assert.ok(recalculated.ratios.length > 0);
  const updatedPnL = derivePnL(updatedLatest.pnl);
  assert.equal(updatedPnL.totalIncome, 99_950_000 + (updatedLatest.pnl.otherIncome ?? 0));
});




