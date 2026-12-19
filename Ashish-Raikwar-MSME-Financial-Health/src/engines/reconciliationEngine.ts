import {
  BankAccount,
  BankCcOdAccountAnalysis,
  BankEmiConductSummary,
  BankingOverviewMetrics,
  BankTransaction,
} from '../types/banking';
import {
  DisplayUnit,
  FinancialStatement,
} from '../types/financial';
import {
  ConductCrossObservation,
  ReconciliationAdjustmentItem,
  ReconciliationDatasetResult,
  ReconciliationLineRow,
  ReconciliationManualInputs,
  ReconciliationPeriodDraft,
  ReconciliationStatus,
} from '../types/reconciliation';
import { ComputedRatioBundle, deriveBalanceSheet } from './financialEngine';
import { formatINR, formatPercent, formatRatio } from '../utils/formatters';

export function createEmptyReconciliationInputs(): ReconciliationManualInputs {
  return {
    cashSales: null,
    gstRatePct: null,
    gstInCollectionsAmount: null,
    customerAdvancesMovement: null,
    creditNotesAndWriteOffs: null,
    declaredPurchases: null,
    purchasesGstAdjustment: null,
    openingInterestPayable: null,
    closingInterestPayable: null,
    termLoanOpening: null,
    termLoanClosing: null,
    ccOdOpening: null,
    ccOdClosing: null,
    otherBorrowingOpening: null,
    otherBorrowingClosing: null,
    identifiedPrincipalRepaymentsOverride: null,
    capitalisedInterest: null,
    nonBankInterest: null,
  };
}

export function makeReconciliationDraftKey(
  financialYear: string,
  accountId: string,
  periodKey: string
): string {
  return `${financialYear}::${accountId}::${periodKey}`;
}

export function createDefaultReconciliationDraft(
  financialYear: string,
  accountId: string,
  periodKey: string
): ReconciliationPeriodDraft {
  return {
    draftKey: makeReconciliationDraftKey(financialYear, accountId, periodKey),
    financialYear,
    accountId,
    periodKey,
    inputs: createEmptyReconciliationInputs(),
    adjustments: [],
    reviews: {},
    updatedAt: new Date().toISOString(),
  };
}

function sumAdjustments(
  adjustments: ReconciliationAdjustmentItem[],
  section: ReconciliationAdjustmentItem['section']
): number {
  return adjustments
    .filter((a) => a.section === section)
    .reduce((sum, a) => sum + (a.direction === 'add' ? a.amount : -a.amount), 0);
}

function determineStatus(params: {
  hasCoreInputs: boolean;
  missingCritical: boolean;
  expectedAmount: number | null;
  unexplainedDiff: number | null;
  toleranceBase: number;
  hasPartialCoverage?: boolean;
}): { status: ReconciliationStatus; note: string } {
  if (!params.hasCoreInputs || params.expectedAmount === null || params.unexplainedDiff === null) {
    return {
      status: 'Insufficient Data',
      note: 'Not Fully Reconciled — required financial or banking inputs are missing.',
    };
  }
  const absDiff = Math.abs(params.unexplainedDiff);
  const absBase = Math.max(Math.abs(params.toleranceBase), 100000);
  const pct = (absDiff / absBase) * 100;

  if (absDiff <= 50000 || pct <= 2) {
    if (params.missingCritical || params.hasPartialCoverage) {
      return {
        status: 'Partially Reconciled',
        note: 'Within tolerance for supplied data, but period coverage or supporting inputs remain incomplete.',
      };
    }
    return {
      status: 'Reconciled',
      note: 'Within ±2% (or ₹0.50 L) analytical tolerance.',
    };
  }
  if (pct <= 10) {
    return {
      status: 'Partially Reconciled',
      note: `Unexplained difference of ${pct.toFixed(1)}% of base — review timing, GST, or missing cut-off entries.`,
    };
  }
  return {
    status: 'Review Required',
    note: `Material unexplained difference of ${pct.toFixed(1)}% of base — supporting verification required.`,
  };
}

export function getDrilldownTransactions(
  txns: BankTransaction[],
  category: ReconciliationLineRow['drilldownCategory']
): BankTransaction[] {
  if (!category) return [];
  switch (category) {
    case 'receipts':
      return txns.filter((t) => t.category === 'Customer Receipts' && (t.credit ?? 0) > 0);
    case 'excluded-credits':
      return txns.filter(
        (t) =>
          (t.credit ?? 0) > 0 &&
          (t.isOwnAccountTransfer ||
            t.category === 'Own Account Transfer' ||
            t.category === 'Loan Disbursement' ||
            t.category === 'Investment' ||
            t.category === 'Related Party Transfer')
      );
    case 'supplier-payments':
      return txns.filter((t) => t.category === 'Supplier Payments' && (t.debit ?? 0) > 0);
    case 'loan-disbursements':
      return txns.filter(
        (t) =>
          t.category === 'Loan Disbursement' &&
          (t.credit ?? 0) > 0 &&
          !t.isOwnAccountTransfer
      );
    case 'emi':
      return txns.filter((t) => t.category === 'EMI' && (t.debit ?? 0) > 0 && !t.isReturnOrBounce);
    case 'interest':
      return txns.filter((t) => t.category === 'Interest' && (t.debit ?? 0) > 0);
    case 'gst':
      return txns.filter((t) => t.category === 'GST' && (t.debit ?? 0) > 0);
    case 'cash-deposits':
      return txns.filter((t) => t.category === 'Cash Deposit' && (t.credit ?? 0) > 0);
    case 'unclassified':
      return txns.filter((t) => t.category === 'Unclassified');
  }
}

export function computeFinancialBankingReconciliation(params: {
  currentStmt: FinancialStatement | null;
  previousStmt: FinancialStatement | null;
  ratioBundle: ComputedRatioBundle | null;
  allAccounts: BankAccount[];
  selectedAccountId: string;
  filteredTxns: BankTransaction[];
  overview: BankingOverviewMetrics;
  emi: BankEmiConductSummary;
  ccOdList: BankCcOdAccountAnalysis[];
  draft: ReconciliationPeriodDraft;
  unit: DisplayUnit;
  periodLabel: string;
}): ReconciliationDatasetResult {
  const {
    currentStmt,
    previousStmt,
    ratioBundle,
    allAccounts,
    selectedAccountId,
    filteredTxns,
    overview,
    emi,
    ccOdList,
    draft,
    unit,
    periodLabel,
  } = params;

  const inp = draft.inputs;
  const coveredMonths = overview.monthlySummaries.length;
  const isFullYearCoverage = coveredMonths >= 12;
  const accountScopeLabel =
    selectedAccountId === 'all'
      ? `All Accounts (${overview.accountCount} of ${allAccounts.length})`
      : (() => {
          const acc = allAccounts.find((a) => a.id === selectedAccountId);
          return acc ? `${acc.bankName} ${acc.accountType} (${acc.accountNumberMasked})` : 'Selected Account';
        })();

  const coverageLimitations: string[] = [];
  if (!currentStmt) {
    coverageLimitations.push('No financial statement period selected for comparison.');
  }
  if (allAccounts.length === 0 || filteredTxns.length === 0) {
    coverageLimitations.push('No bank statement transactions available in the selected scope.');
  } else if (!isFullYearCoverage) {
    coverageLimitations.push(
      `Partial period coverage: Bank statements cover ${coveredMonths} month(s) versus a 12-month financial year. Compare equivalent periods before drawing conclusions.`
    );
  }
  if (selectedAccountId !== 'all' && allAccounts.length > 1) {
    coverageLimitations.push(
      `Single-account view: Only 1 of ${allAccounts.length} saved bank accounts is selected; flows routed via other accounts are excluded.`
    );
  }
  if (overview.unclassifiedCount > 0) {
    coverageLimitations.push(
      `${overview.unclassifiedCount} unclassified transaction(s) (${formatINR(overview.unclassifiedAmount, unit)}) remain in the selected bank data.`
    );
  }

  // Strictly exclude non-business credits (never treat total bank credits as sales)
  let loanDisbursements = 0;
  let ownAccountTransfers = 0;
  let capitalIntroductions = 0;
  let investmentRedemptions = 0;
  let otherNonBusinessCredits = 0;
  let identifiedCustomerReceipts = 0;
  let identifiedSupplierPayments = 0;
  let identifiedInterestDebits = 0;
  let gstPaid = 0;
  let cashDeposits = 0;

  for (const t of filteredTxns) {
    const cr = t.credit ?? 0;
    const dr = t.debit ?? 0;
    const isOwn = t.isOwnAccountTransfer || t.category === 'Own Account Transfer';

    if (isOwn) {
      ownAccountTransfers += cr;
    } else if (cr > 0) {
      if (t.category === 'Loan Disbursement') loanDisbursements += cr;
      else if (t.category === 'Investment') investmentRedemptions += cr;
      else if (t.category === 'Related Party Transfer') capitalIntroductions += cr;
      else if (t.category === 'Customer Receipts') identifiedCustomerReceipts += cr;
      else if (t.category === 'Cash Deposit') cashDeposits += cr;
      else if (t.category === 'Other') otherNonBusinessCredits += cr;
    }

    if (!isOwn && dr > 0) {
      if (t.category === 'Supplier Payments') identifiedSupplierPayments += dr;
      if (t.category === 'Interest') identifiedInterestDebits += dr;
      if (t.category === 'GST') gstPaid += dr;
    }
  }

  const totalExcludedCredits =
    loanDisbursements +
    ownAccountTransfers +
    capitalIntroductions +
    investmentRedemptions +
    otherNonBusinessCredits;

  // =========================================================================
  // 1. SALES VS BANK RECEIPTS BRIDGE
  // =========================================================================
  const reportedRevenue = currentStmt?.pnl.revenueFromOperations ?? null;
  const openingRec =
    currentStmt?.additional.openingReceivables ??
    previousStmt?.balanceSheet.tradeReceivables ??
    null;
  const closingRec = currentStmt?.balanceSheet.tradeReceivables ?? null;
  const cashSales = inp.cashSales ?? 0;
  const creditSales = reportedRevenue !== null ? Math.max(0, reportedRevenue - cashSales) : null;

  const salesMissing: string[] = [];
  if (reportedRevenue === null) salesMissing.push('Revenue from Operations');
  if (openingRec === null) salesMissing.push('Opening Trade Receivables');
  if (closingRec === null) salesMissing.push('Closing Trade Receivables');
  if (inp.gstRatePct === null && inp.gstInCollectionsAmount === null) {
    salesMissing.push('GST rate/component not specified (GST-inclusive bank receipts vs net P&L revenue)');
  }
  if (!isFullYearCoverage) {
    salesMissing.push(`Bank statement covers ${coveredMonths} of 12 months`);
  }

  const baseCreditCollectionsExGst =
    openingRec !== null && creditSales !== null && closingRec !== null
      ? openingRec + creditSales - closingRec
      : null;

  // Consistent GST treatment ONLY when user explicitly supplies GST rate or explicit GST override
  const gstInCollections =
    inp.gstInCollectionsAmount !== null
      ? inp.gstInCollectionsAmount
      : inp.gstRatePct !== null && creditSales !== null
      ? Math.round((creditSales * inp.gstRatePct) / 100)
      : 0;

  const advancesAdj = inp.customerAdvancesMovement ?? 0;
  const creditNotesAdj = inp.creditNotesAndWriteOffs ?? 0;
  const manualSalesAdj = sumAdjustments(draft.adjustments, 'sales');

  const salesExplainedDiff =
    gstInCollections + advancesAdj - creditNotesAdj + manualSalesAdj;

  const expectedCollections =
    baseCreditCollectionsExGst !== null
      ? baseCreditCollectionsExGst + salesExplainedDiff
      : null;

  const salesUnexplained =
    expectedCollections !== null && filteredTxns.length > 0
      ? identifiedCustomerReceipts - expectedCollections
      : null;

  const salesStatusRes = determineStatus({
    hasCoreInputs: baseCreditCollectionsExGst !== null && filteredTxns.length > 0,
    missingCritical: salesMissing.length > 0,
    expectedAmount: expectedCollections,
    unexplainedDiff: salesUnexplained,
    toleranceBase: reportedRevenue ?? 0,
    hasPartialCoverage: !isFullYearCoverage,
  });

  const salesRows: ReconciliationLineRow[] = [
    { label: 'Reported Revenue from Operations (P&L, net of GST)', amount: reportedRevenue, source: 'P&L Statement' },
    { label: 'Less: Cash Sales (kept separate from credit sales)', amount: inp.cashSales !== null ? -inp.cashSales : null, source: 'Manual Input', note: inp.cashSales === null ? 'Not provided — assumed 0 only for credit bridge display' : 'Verified cash sales separated' },
    { label: 'Credit Sales (Revenue − Cash Sales)', amount: creditSales, source: 'Calculated' },
    { label: 'Add: Opening Trade Receivables', amount: openingRec, source: currentStmt?.additional.openingReceivables !== null ? 'Additional Info' : 'Prior BS' },
    { label: 'Less: Closing Trade Receivables', amount: closingRec !== null ? -closingRec : null, source: 'Balance Sheet' },
    { label: 'Expected Collections (Ex-GST, before adjustments)', amount: baseCreditCollectionsExGst, source: 'Calculated', highlight: true },
    {
      label: 'Add: GST Component in Collections',
      amount: inp.gstInCollectionsAmount !== null || inp.gstRatePct !== null ? gstInCollections : null,
      source: inp.gstInCollectionsAmount !== null ? 'Manual Override' : inp.gstRatePct !== null ? `Manual GST @ ${inp.gstRatePct}%` : 'Not Specified',
      note: 'Apply only when consistent with Revenue & Receivables basis',
    },
    { label: 'Add/Less: Customer Advances Movement (Closing − Opening)', amount: inp.customerAdvancesMovement, source: 'Manual Input' },
    { label: 'Less: Credit Notes & Bad-Debt Write-offs', amount: inp.creditNotesAndWriteOffs !== null ? -inp.creditNotesAndWriteOffs : null, source: 'Manual Input' },
    { label: 'Manual Reconciling Adjustments (net)', amount: draft.adjustments.some((a) => a.section === 'sales') ? manualSalesAdj : null, source: 'Analyst Adjustments' },
    { label: 'Adjusted Expected Customer Collections', amount: expectedCollections, source: 'Reconciliation Bridge', highlight: true },
    { label: 'Identified Customer Receipts (Bank, excl. non-business credits)', amount: filteredTxns.length > 0 ? identifiedCustomerReceipts : null, source: 'Bank Statements', drilldownCategory: 'receipts', highlight: true },
    { label: 'Non-Business Credits Excluded (Loans, Own Trf, Inv., Related Party)', amount: totalExcludedCredits, source: 'Bank Statements', drilldownCategory: 'excluded-credits', note: 'Never equated to sales' },
    { label: 'Cash Deposits (separate note — verify if Cash Sales)', amount: cashDeposits, source: 'Bank Statements', drilldownCategory: 'cash-deposits' },
    { label: 'Explained Difference (GST + Advances − Credit Notes + Adj.)', amount: salesExplainedDiff, source: 'Bridge' },
    { label: 'Unexplained Difference (Bank Receipts − Expected)', amount: salesUnexplained, source: 'Variance', highlight: true },
  ];

  // =========================================================================
  // 2. PURCHASES VS SUPPLIER PAYMENTS BRIDGE
  // =========================================================================
  const cogs = currentStmt?.pnl.costOfGoodsSold ?? null;
  const openInv = currentStmt?.additional.openingInventory ?? previousStmt?.balanceSheet.inventory ?? null;
  const closeInv = currentStmt?.balanceSheet.inventory ?? null;
  const openPay = currentStmt?.additional.openingPayables ?? previousStmt?.balanceSheet.tradePayables ?? null;
  const closePay = currentStmt?.balanceSheet.tradePayables ?? null;

  // Never silently equate COGS with Purchases — adjust for inventory movement when explicitly missing
  const derivedPurchasesFromCogs =
    inp.declaredPurchases === null && cogs !== null && openInv !== null && closeInv !== null
      ? cogs + closeInv - openInv
      : null;

  const purchasesBase = inp.declaredPurchases ?? derivedPurchasesFromCogs;
  const purchasesIsEstimate = inp.declaredPurchases === null && derivedPurchasesFromCogs !== null;
  const purchasesMissing: string[] = [];
  if (inp.declaredPurchases === null) {
    purchasesMissing.push('Actual Purchases figure not provided (using COGS + Closing Inv − Opening Inv indicative estimate where available)');
  }
  if (openPay === null) purchasesMissing.push('Opening Trade Payables');
  if (closePay === null) purchasesMissing.push('Closing Trade Payables');
  if (!isFullYearCoverage) purchasesMissing.push(`Bank statement covers ${coveredMonths} of 12 months`);

  const manualPurchAdj = sumAdjustments(draft.adjustments, 'purchases');
  const purchGst = inp.purchasesGstAdjustment ?? 0;
  const expectedSupplierPayments =
    purchasesBase !== null && openPay !== null && closePay !== null
      ? openPay + purchasesBase - closePay + purchGst + manualPurchAdj
      : null;
  const purchasesUnexplained =
    expectedSupplierPayments !== null && filteredTxns.length > 0
      ? identifiedSupplierPayments - expectedSupplierPayments
      : null;

  const purchStatusRes = determineStatus({
    hasCoreInputs: expectedSupplierPayments !== null && filteredTxns.length > 0,
    missingCritical: purchasesMissing.length > 0,
    expectedAmount: expectedSupplierPayments,
    unexplainedDiff: purchasesUnexplained,
    toleranceBase: purchasesBase ?? 0,
    hasPartialCoverage: !isFullYearCoverage,
  });

  const purchasesRows: ReconciliationLineRow[] = [
    {
      label: purchasesIsEstimate ? 'Indicative Purchases (COGS + Closing Inv − Opening Inv)' : 'Declared Actual Purchases',
      amount: purchasesBase,
      source: purchasesIsEstimate ? 'COGS + Inventory Estimate' : 'Manual Input',
      note: purchasesIsEstimate ? 'COGS is NOT equated directly to purchases; verify direct manufacturing/labour costs excluded.' : 'User-supplied purchases figure',
    },
    { label: 'Add: Opening Trade Payables', amount: openPay, source: currentStmt?.additional.openingPayables !== null ? 'Additional Info' : 'Prior BS' },
    { label: 'Less: Closing Trade Payables', amount: closePay !== null ? -closePay : null, source: 'Balance Sheet' },
    { label: 'Add/Less: GST / Input Tax Credit Adjustment', amount: inp.purchasesGstAdjustment, source: 'Manual Input' },
    { label: 'Manual Reconciling Adjustments (net)', amount: draft.adjustments.some((a) => a.section === 'purchases') ? manualPurchAdj : null, source: 'Analyst Adjustments' },
    { label: 'Expected Supplier Payments', amount: expectedSupplierPayments, source: 'Reconciliation Bridge', highlight: true },
    { label: 'Identified Supplier Payments (Bank)', amount: filteredTxns.length > 0 ? identifiedSupplierPayments : null, source: 'Bank Statements', drilldownCategory: 'supplier-payments', highlight: true },
    { label: 'Explained Difference (GST + Adj.)', amount: purchGst + manualPurchAdj, source: 'Bridge' },
    { label: 'Unexplained Difference (Bank Payments − Expected)', amount: purchasesUnexplained, source: 'Variance', highlight: true },
  ];

  // =========================================================================
  // 3. BORROWINGS RECONCILIATION
  // =========================================================================
  const bsCurr = currentStmt ? deriveBalanceSheet(currentStmt.balanceSheet) : null;
  const bsPrev = previousStmt ? deriveBalanceSheet(previousStmt.balanceSheet) : null;

  const openingBorrowings =
    inp.termLoanOpening !== null || inp.ccOdOpening !== null || inp.otherBorrowingOpening !== null
      ? (inp.termLoanOpening ?? 0) + (inp.ccOdOpening ?? 0) + (inp.otherBorrowingOpening ?? 0)
      : bsPrev?.totalDebt ?? null;

  const closingBorrowings =
    inp.termLoanClosing !== null || inp.ccOdClosing !== null || inp.otherBorrowingClosing !== null
      ? (inp.termLoanClosing ?? 0) + (inp.ccOdClosing ?? 0) + (inp.otherBorrowingClosing ?? 0)
      : bsCurr?.totalDebt ?? null;

  const principalRepaid =
    inp.identifiedPrincipalRepaymentsOverride ??
    currentStmt?.additional.scheduledPrincipalRepayment ??
    null;

  const manualBorrAdj = sumAdjustments(draft.adjustments, 'borrowings');
  const borrowingMissing: string[] = [];
  if (openingBorrowings === null) borrowingMissing.push('Opening Borrowings (prior FY Balance Sheet or manual split)');
  if (closingBorrowings === null) borrowingMissing.push('Closing Borrowings');
  if (principalRepaid === null) borrowingMissing.push('Identified Principal Repayments (EMI includes interest; enter principal component separately)');
  if (!isFullYearCoverage) borrowingMissing.push(`Bank statement covers ${coveredMonths} of 12 months`);

  const expectedClosingBorrowings =
    openingBorrowings !== null && principalRepaid !== null
      ? openingBorrowings + loanDisbursements - principalRepaid + manualBorrAdj
      : null;

  const borrowingUnexplained =
    expectedClosingBorrowings !== null && closingBorrowings !== null
      ? closingBorrowings - expectedClosingBorrowings
      : null;

  const borrStatusRes = determineStatus({
    hasCoreInputs: expectedClosingBorrowings !== null && closingBorrowings !== null,
    missingCritical: borrowingMissing.length > 0,
    expectedAmount: expectedClosingBorrowings,
    unexplainedDiff: borrowingUnexplained,
    toleranceBase: closingBorrowings ?? openingBorrowings ?? 0,
    hasPartialCoverage: !isFullYearCoverage,
  });

  const splitBreakdown = [
    {
      label: 'Term Loans (Long-Term)',
      opening: inp.termLoanOpening ?? previousStmt?.balanceSheet.longTermBorrowings ?? null,
      closing: inp.termLoanClosing ?? currentStmt?.balanceSheet.longTermBorrowings ?? null,
      change: null as number | null,
    },
    {
      label: 'CC / OD (Short-Term Working Capital)',
      opening: inp.ccOdOpening ?? previousStmt?.balanceSheet.shortTermBorrowings ?? null,
      closing: inp.ccOdClosing ?? currentStmt?.balanceSheet.shortTermBorrowings ?? null,
      change: null as number | null,
    },
    {
      label: 'Other Borrowings',
      opening: inp.otherBorrowingOpening,
      closing: inp.otherBorrowingClosing,
      change: null as number | null,
    },
  ].map((s) => ({
    ...s,
    change: s.opening !== null && s.closing !== null ? s.closing - s.opening : null,
  }));

  const borrowingRows: ReconciliationLineRow[] = [
    { label: 'Opening Total Borrowings', amount: openingBorrowings, source: inp.termLoanOpening !== null || inp.ccOdOpening !== null ? 'Manual Split' : 'Prior BS Total Debt' },
    { label: 'Add: Identified Loan Disbursements (excl. own transfers)', amount: filteredTxns.length > 0 ? loanDisbursements : null, source: 'Bank Statements', drilldownCategory: 'loan-disbursements' },
    { label: 'Less: Identified Principal Repayments', amount: principalRepaid !== null ? -principalRepaid : null, source: inp.identifiedPrincipalRepaymentsOverride !== null ? 'Manual Override' : 'Scheduled Principal (Additional Info)' },
    { label: 'Manual Borrowing Adjustments (net)', amount: draft.adjustments.some((a) => a.section === 'borrowings') ? manualBorrAdj : null, source: 'Analyst Adjustments' },
    { label: 'Expected Closing Borrowings', amount: expectedClosingBorrowings, source: 'Calculated', highlight: true },
    { label: 'Actual Closing Borrowings (BS Total Debt)', amount: closingBorrowings, source: 'Balance Sheet', highlight: true },
    { label: 'Identified EMI Debits (Principal + Interest memo)', amount: emi.identifiedEmiAmount, source: 'Bank Statements', drilldownCategory: 'emi', note: 'Shown as memo only — not subtracted directly as principal' },
    { label: 'Unexplained Difference (Actual − Expected)', amount: borrowingUnexplained, source: 'Variance', highlight: true },
  ];

  // =========================================================================
  // 4. INTEREST RECONCILIATION
  // =========================================================================
  const pnlInterest = currentStmt?.pnl.interest ?? null;
  const intPayableChange =
    inp.openingInterestPayable !== null && inp.closingInterestPayable !== null
      ? inp.closingInterestPayable - inp.openingInterestPayable
      : 0;
  const capInt = inp.capitalisedInterest ?? 0;
  const nonBankInt = inp.nonBankInterest ?? 0;
  const manualIntAdj = sumAdjustments(draft.adjustments, 'interest');

  const interestMissing: string[] = [];
  if (pnlInterest === null) interestMissing.push('P&L Interest Expense');
  if (inp.openingInterestPayable === null || inp.closingInterestPayable === null) {
    interestMissing.push('Opening / Closing Interest Payable (for accrued unpaid interest timing)');
  }
  if (!isFullYearCoverage) interestMissing.push(`Bank statement covers ${coveredMonths} of 12 months`);

  const interestExplained = intPayableChange + capInt + nonBankInt + manualIntAdj;
  const expectedBankInterest =
    pnlInterest !== null ? pnlInterest - intPayableChange - capInt - nonBankInt + manualIntAdj : null;
  const interestUnexplained =
    expectedBankInterest !== null && filteredTxns.length > 0
      ? identifiedInterestDebits - expectedBankInterest
      : null;

  const intStatusRes = determineStatus({
    hasCoreInputs: pnlInterest !== null && filteredTxns.length > 0,
    missingCritical: interestMissing.length > 0,
    expectedAmount: expectedBankInterest,
    unexplainedDiff: interestUnexplained,
    toleranceBase: pnlInterest ?? 0,
    hasPartialCoverage: !isFullYearCoverage,
  });

  const interestRows: ReconciliationLineRow[] = [
    { label: 'P&L Interest Expense', amount: pnlInterest, source: 'P&L Statement' },
    { label: 'Less: Increase in Interest Payable (Accrued Unpaid)', amount: inp.openingInterestPayable !== null && inp.closingInterestPayable !== null ? -intPayableChange : null, source: 'Manual Input' },
    { label: 'Less: Capitalised / Non-Cash Interest', amount: inp.capitalisedInterest !== null ? -capInt : null, source: 'Manual Input' },
    { label: 'Less: Non-Bank / NBFC / Promoter Interest', amount: inp.nonBankInterest !== null ? -nonBankInt : null, source: 'Manual Input' },
    { label: 'Manual Interest Adjustments (net)', amount: draft.adjustments.some((a) => a.section === 'interest') ? manualIntAdj : null, source: 'Analyst Adjustments' },
    { label: 'Expected Cash Interest Debited via Bank', amount: expectedBankInterest, source: 'Reconciliation Bridge', highlight: true },
    { label: 'Identified Bank Interest Debits', amount: filteredTxns.length > 0 ? identifiedInterestDebits : null, source: 'Bank Statements', drilldownCategory: 'interest', highlight: true },
    { label: 'Explained Difference (Accrual / Cap. / Non-Bank / Adj.)', amount: interestExplained, source: 'Bridge' },
    { label: 'Unexplained Difference (Bank Interest − Expected)', amount: interestUnexplained, source: 'Variance', highlight: true },
  ];

  // =========================================================================
  // 5. REPAYMENT CAPACITY VS BANK CONDUCT CROSS-OBSERVATIONS
  // =========================================================================
  const crossObservations: ConductCrossObservation[] = [];
  const rMap = new Map(ratioBundle?.ratios.map((r) => [r.id, r]) ?? []);
  const dscr = rMap.get('dscr')?.currentValue ?? null;
  const icr = rMap.get('interest-coverage')?.currentValue ?? null;
  const cr = rMap.get('current-ratio')?.currentValue ?? null;
  const de = rMap.get('debt-equity')?.currentValue ?? null;
  const recDays = rMap.get('receivable-days');
  const validCc = ccOdList.filter((c) => c.available);
  const peakCc = validCc.length > 0 ? Math.max(...validCc.map((c) => c.peakUtilisationPct ?? 0)) : null;
  const avgCc = validCc.length > 0 ? Math.max(...validCc.map((c) => c.averageUtilisationPct ?? 0)) : null;

  // Obs 1: Weak repayment capacity + suspected EMI returns
  if ((dscr !== null && dscr < 1.25) || emi.suspectedReturnCount > 0) {
    const bothWeak = dscr !== null && dscr < 1.25 && emi.suspectedReturnCount > 0;
    crossObservations.push({
      id: 'dscr-vs-returns',
      title: bothWeak
        ? 'Weak Repayment Capacity Coinciding with Suspected EMI Returns'
        : emi.suspectedReturnCount > 0
        ? 'Suspected Return Entries Require Repayment Verification'
        : 'Tight Cash-Accrual DSCR Relative to Debt Service',
      level: bothWeak ? 'RED' : 'AMBER',
      observation: bothWeak
        ? `Reported DSCR is below 1.25x while ${emi.suspectedReturnCount} suspected return/bounce entry(ies) appear in bank statements.`
        : emi.suspectedReturnCount > 0
        ? `${emi.suspectedReturnCount} suspected return/bounce entry(ies) detected; verify technical vs financial reasons.`
        : `Reported DSCR (${formatRatio(dscr)}) provides thin coverage even before stress testing.`,
      supportingFigures: `DSCR: ${formatRatio(dscr)} | ICR: ${formatRatio(icr)} | EMI Debits: ${emi.identifiedEmiCount} (${formatINR(emi.identifiedEmiAmount, unit)}) | Suspected Returns: ${emi.suspectedReturnCount}`,
      verificationRequired: 'Obtain official bank return memos and updated loan repayment schedules.',
    });
  }

  // Obs 2: Receivable days rising while bank receipts weakened
  if (recDays && recDays.change !== null && recDays.change > 5 && overview.monthlySummaries.length >= 4) {
    const mid = Math.floor(overview.monthlySummaries.length / 2);
    const h1 = overview.monthlySummaries.slice(0, mid).reduce((s, m) => s + m.customerReceipts, 0) / mid;
    const h2 = overview.monthlySummaries.slice(mid).reduce((s, m) => s + m.customerReceipts, 0) / (overview.monthlySummaries.length - mid);
    const rcptChangePct = h1 > 0 ? ((h2 - h1) / h1) * 100 : 0;
    if (rcptChangePct < -5) {
      crossObservations.push({
        id: 'rec-days-vs-collections',
        title: 'Receivable Days Lengthened While Bank Collections Weakened',
        level: rcptChangePct <= -15 ? 'RED' : 'AMBER',
        observation: `Receivable days increased by ${recDays.change.toFixed(1)} days YoY while average monthly customer receipts dropped ${Math.abs(rcptChangePct).toFixed(1)}% in the second half.`,
        supportingFigures: `Receivable Days: ${recDays.previousValue?.toFixed(1) ?? 'N/A'} -> ${recDays.currentValue?.toFixed(1) ?? 'N/A'} days | H1 vs H2 Receipts: ${formatINR(h1, unit)} -> ${formatINR(h2, unit)}/mo`,
        verificationRequired: 'Confirm top overdue customer balances and verify no sales were routed to unuploaded accounts.',
      });
    }
  }

  // Obs 3: Borrowings increased alongside high CC/OD utilisation
  const debtChange =
    bsCurr?.totalDebt !== null && bsCurr?.totalDebt !== undefined &&
    bsPrev?.totalDebt !== null && bsPrev?.totalDebt !== undefined
      ? bsCurr.totalDebt - bsPrev.totalDebt
      : null;
  if (debtChange !== null && debtChange > 0 && avgCc !== null && avgCc >= 80) {
    crossObservations.push({
      id: 'debt-vs-cc-util',
      title: 'Higher Total Borrowings Alongside Persistent High CC/OD Utilisation',
      level: (peakCc ?? 0) > 100 ? 'RED' : 'AMBER',
      observation: `Total borrowings increased by ${formatINR(debtChange, unit)} YoY while CC/OD facilities averaged ${formatPercent(avgCc, 1)} utilisation (peak ${formatPercent(peakCc, 1)}).`,
      supportingFigures: `Debt/Equity: ${formatRatio(de)} | Current Ratio: ${formatRatio(cr)} | Loan Disbursements in Bank: ${formatINR(loanDisbursements, unit)}`,
      verificationRequired: 'Check drawing power certificates, stock statements, and end-use of incremental term/short-term debt.',
    });
  }

  // Obs 4: Profitability vs Operating Cash Flow divergence
  const currPat = ratioBundle?.currentDerivedPnL.pat ?? null;
  const prevPat = ratioBundle?.previousDerivedPnL?.pat ?? null;
  const ocf = currentStmt?.additional.operatingCashFlow ?? null;
  if (currPat !== null && prevPat !== null && currPat > prevPat && ocf !== null && ocf < currPat * 0.5) {
    crossObservations.push({
      id: 'profit-vs-ocf',
      title: 'Reported Profitability Improved While Cash Generation Lagged',
      level: ocf < 0 ? 'RED' : 'AMBER',
      observation: `PAT increased from ${formatINR(prevPat, unit)} to ${formatINR(currPat, unit)}, yet Operating Cash Flow was ${formatINR(ocf, unit)} (less than half of PAT).`,
      supportingFigures: `PAT: ${formatINR(currPat, unit)} | OCF: ${formatINR(ocf, unit)} | Net Bank Movement: ${formatINR(overview.netCashMovement, unit)}`,
      verificationRequired: 'Reconcile working capital buildup (receivables/inventory) and non-cash revenue accruals.',
    });
  }

  // Obs 5: Healthy alignment when strong indicators align
  if (
    crossObservations.length === 0 &&
    dscr !== null && dscr >= 1.5 &&
    emi.suspectedReturnCount === 0 &&
    (avgCc === null || avgCc < 75) &&
    overview.netCashMovement >= 0
  ) {
    crossObservations.push({
      id: 'aligned-conduct',
      title: 'Financial Repayment Metrics Align with Healthy Banking Conduct',
      level: 'GREEN',
      observation: 'Reported repayment coverage, zero suspected return entries, positive net bank movement, and moderate CC/OD utilisation are consistent.',
      supportingFigures: `DSCR: ${formatRatio(dscr)} | ICR: ${formatRatio(icr)} | Current Ratio: ${formatRatio(cr)} | Peak CC Util: ${peakCc !== null ? formatPercent(peakCc, 1) : 'N/A'}`,
      verificationRequired: 'Continue routine quarterly monitoring and GST-to-bank turnover checks.',
    });
  }

  const defaultReviewItems: ReconciliationDatasetResult['defaultReviewItems'] = [
    {
      itemKey: 'sales-gap',
      section: 'sales',
      title: 'Sales vs Bank Customer Receipts Variance',
      differenceAmount: salesUnexplained,
      defaultReason: salesStatusRes.note,
    },
    {
      itemKey: 'purchases-gap',
      section: 'purchases',
      title: 'Purchases vs Supplier Payments Variance',
      differenceAmount: purchasesUnexplained,
      defaultReason: purchStatusRes.note,
    },
    {
      itemKey: 'borrowings-gap',
      section: 'borrowings',
      title: 'Borrowings Opening-to-Closing Variance',
      differenceAmount: borrowingUnexplained,
      defaultReason: borrStatusRes.note,
    },
    {
      itemKey: 'interest-gap',
      section: 'interest',
      title: 'P&L Interest vs Bank Interest Variance',
      differenceAmount: interestUnexplained,
      defaultReason: intStatusRes.note,
    },
    {
      itemKey: 'unclassified-bank',
      section: 'conduct',
      title: `Unclassified Bank Transactions (${overview.unclassifiedCount} entries)`,
      differenceAmount: overview.unclassifiedAmount > 0 ? overview.unclassifiedAmount : 0,
      defaultReason: 'Unclassified credits/debits may materially affect customer receipt and borrowing bridges.',
    },
  ];

  const nonZeroUnexplainedParts = [
    salesUnexplained,
    borrowingUnexplained,
    interestUnexplained,
  ].filter((v): v is number => v !== null);
  const totalUnexplainedAbs =
    nonZeroUnexplainedParts.length > 0
      ? nonZeroUnexplainedParts.reduce((s, v) => s + Math.abs(v), 0)
      : null;

  const outstandingVerificationCount = defaultReviewItems.filter((item) => {
    const rev = draft.reviews[item.itemKey];
    const hasIssue =
      item.differenceAmount === null ||
      Math.abs(item.differenceAmount) > 50000 ||
      item.itemKey === 'unclassified-bank' && overview.unclassifiedCount > 0;
    return hasIssue && rev?.status !== 'Verified';
  }).length;

  return {
    financialYear: currentStmt?.financialYear ?? 'No FY Selected',
    periodLabel,
    accountScopeLabel,
    coveredMonths,
    isFullYearCoverage,
    coverageLimitations,
    excludedCreditsBreakdown: {
      loanDisbursements,
      ownAccountTransfers,
      capitalIntroductions,
      investmentRedemptions,
      otherNonBusinessCredits,
      totalExcluded: totalExcludedCredits,
    },
    salesBridge: {
      status: salesStatusRes.status,
      statusNote: salesStatusRes.note,
      rows: salesRows,
      expectedAmount: expectedCollections,
      observedBankAmount: filteredTxns.length > 0 ? identifiedCustomerReceipts : null,
      explainedDifference: salesExplainedDiff,
      unexplainedDifference: salesUnexplained,
      missingInformation: salesMissing,
    },
    purchasesBridge: {
      status: purchStatusRes.status,
      statusNote: purchStatusRes.note,
      rows: purchasesRows,
      expectedAmount: expectedSupplierPayments,
      observedBankAmount: filteredTxns.length > 0 ? identifiedSupplierPayments : null,
      explainedDifference: purchGst + manualPurchAdj,
      unexplainedDifference: purchasesUnexplained,
      missingInformation: purchasesMissing,
    },
    borrowingsBridge: {
      status: borrStatusRes.status,
      statusNote: borrStatusRes.note,
      rows: borrowingRows,
      expectedAmount: expectedClosingBorrowings,
      observedBankAmount: closingBorrowings,
      explainedDifference: manualBorrAdj,
      unexplainedDifference: borrowingUnexplained,
      missingInformation: borrowingMissing,
      splitBreakdown,
    },
    interestBridge: {
      status: intStatusRes.status,
      statusNote: intStatusRes.note,
      rows: interestRows,
      expectedAmount: expectedBankInterest,
      observedBankAmount: filteredTxns.length > 0 ? identifiedInterestDebits : null,
      explainedDifference: interestExplained,
      unexplainedDifference: interestUnexplained,
      missingInformation: interestMissing,
    },
    crossObservations,
    kpis: {
      salesStatus: salesStatusRes.status,
      collectionStatus:
        overview.unclassifiedCount > 0 && salesStatusRes.status === 'Reconciled'
          ? 'Partially Reconciled'
          : salesStatusRes.status,
      borrowingStatus: borrStatusRes.status,
      interestStatus: intStatusRes.status,
      totalUnexplainedAbs,
      outstandingVerificationCount,
    },
    defaultReviewItems,
  };
}
