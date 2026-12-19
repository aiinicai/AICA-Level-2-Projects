import {
  BalanceSheet,
  DerivedBalanceSheet,
  DerivedPnL,
  FinancialStatement,
  NullableNumber,
  ProfitAndLoss,
  RatioResult,
  WarningLevel,
  WarningThresholdConfig,
} from '../types/financial';

export const RECONCILIATION_TOLERANCE_INR = 1; // ₹1 rounding tolerance

const isNum = (v: NullableNumber | undefined): v is number =>
  typeof v === 'number' && Number.isFinite(v);

/**
 * Sum strictly when ALL required fields are present (never silently treating missing as zero).
 */
export function strictSum(values: Array<{ label: string; value: NullableNumber | undefined }>): {
  sum: NullableNumber;
  missing: string[];
} {
  const missing: string[] = [];
  let sum = 0;
  for (const item of values) {
    if (!isNum(item.value)) {
      missing.push(item.label);
    } else {
      sum += item.value;
    }
  }
  return {
    sum: missing.length === 0 ? sum : null,
    missing,
  };
}

export function derivePnL(pnl: ProfitAndLoss): DerivedPnL {
  const income = strictSum([
    { label: 'Revenue from Operations', value: pnl.revenueFromOperations },
    { label: 'Other Income', value: pnl.otherIncome },
  ]);

  const opEx = strictSum([
    { label: 'Cost of Goods Sold', value: pnl.costOfGoodsSold },
    { label: 'Employee Expenses', value: pnl.employeeExpenses },
    { label: 'Other Operating Expenses', value: pnl.otherOperatingExpenses },
  ]);

  const missingFields = [...income.missing, ...opEx.missing];
  if (!isNum(pnl.depreciation)) missingFields.push('Depreciation');
  if (!isNum(pnl.interest)) missingFields.push('Interest');
  if (!isNum(pnl.tax)) missingFields.push('Tax');

  // Operating EBITDA = Revenue from Operations + Other Income - COGS - Employee Expenses - Other Operating Expenses
  // Wait: Standard MSME banking EBITDA excludes or includes Other Income depending on analyst policy.
  // Here we clearly compute Operating EBITDA = Revenue - Operating Expenses when core operating lines exist,
  // and add Other Income into EBIT/PBT, OR fall back to reported EBITDA if provided.
  let ebitda: NullableNumber = null;
  if (
    isNum(pnl.revenueFromOperations) &&
    isNum(pnl.costOfGoodsSold) &&
    isNum(pnl.employeeExpenses) &&
    isNum(pnl.otherOperatingExpenses)
  ) {
    ebitda =
      pnl.revenueFromOperations -
      (pnl.costOfGoodsSold + pnl.employeeExpenses + pnl.otherOperatingExpenses);
  } else if (isNum(pnl.reportedEbitda)) {
    ebitda = pnl.reportedEbitda;
  }

  let ebit: NullableNumber = null;
  if (isNum(ebitda) && isNum(pnl.depreciation)) {
    ebit = ebitda - pnl.depreciation;
  }

  // PBT includes Other Income (total earnings before tax less interest)
  let pbt: NullableNumber = null;
  if (isNum(ebit) && isNum(pnl.otherIncome) && isNum(pnl.interest)) {
    pbt = ebit + pnl.otherIncome - pnl.interest;
  } else if (isNum(pnl.reportedPbt)) {
    pbt = pnl.reportedPbt;
  }

  let pat: NullableNumber = null;
  if (isNum(pbt) && isNum(pnl.tax)) {
    pat = pbt - pnl.tax;
  } else if (isNum(pnl.reportedPat)) {
    pat = pnl.reportedPat;
  }

  return {
    totalIncome: income.sum,
    totalOperatingExpenses: opEx.sum,
    ebitda,
    ebit,
    pbt,
    pat,
    missingFields,
  };
}

export function deriveBalanceSheet(bs: BalanceSheet): DerivedBalanceSheet {
  const nw = strictSum([
    { label: 'Capital / Equity', value: bs.capitalEquity },
    { label: 'Reserves', value: bs.reserves },
  ]);

  const ncl = strictSum([
    { label: 'Long-Term Borrowings', value: bs.longTermBorrowings },
    { label: 'Other Non-Current Liabilities', value: bs.otherNonCurrentLiabilities },
  ]);

  const cl = strictSum([
    { label: 'Short-Term Borrowings', value: bs.shortTermBorrowings },
    { label: 'Trade Payables', value: bs.tradePayables },
    { label: 'Other Current Liabilities', value: bs.otherCurrentLiabilities },
  ]);

  const debt = strictSum([
    { label: 'Long-Term Borrowings', value: bs.longTermBorrowings },
    { label: 'Short-Term Borrowings', value: bs.shortTermBorrowings },
  ]);

  const tol =
    isNum(ncl.sum) && isNum(cl.sum) ? ncl.sum + cl.sum : null;

  const totalEqLiab =
    isNum(nw.sum) && isNum(ncl.sum) && isNum(cl.sum) ? nw.sum + ncl.sum + cl.sum : null;

  const nca = strictSum([
    { label: 'Net Fixed Assets', value: bs.netFixedAssets },
    { label: 'Other Non-Current Assets', value: bs.otherNonCurrentAssets },
    { label: 'Intangible Assets', value: bs.intangibleAssets },
  ]);

  const ca = strictSum([
    { label: 'Inventory', value: bs.inventory },
    { label: 'Trade Receivables', value: bs.tradeReceivables },
    { label: 'Cash and Bank', value: bs.cashAndBank },
    { label: 'Other Current Assets', value: bs.otherCurrentAssets },
  ]);

  const totalAssets = isNum(nca.sum) && isNum(ca.sum) ? nca.sum + ca.sum : null;

  const difference =
    isNum(totalEqLiab) && isNum(totalAssets) ? totalEqLiab - totalAssets : null;

  const isReconciled =
    difference === null ? null : Math.abs(difference) <= RECONCILIATION_TOLERANCE_INR;

  const missingFields = Array.from(
    new Set([...nw.missing, ...ncl.missing, ...cl.missing, ...nca.missing, ...ca.missing])
  );

  return {
    netWorth: nw.sum,
    totalNonCurrentLiabilities: ncl.sum,
    totalCurrentLiabilities: cl.sum,
    totalDebt: debt.sum,
    totalOutsideLiabilities: tol,
    totalEquityAndLiabilities: totalEqLiab,
    totalNonCurrentAssets: nca.sum,
    totalCurrentAssets: ca.sum,
    totalAssets,
    difference,
    isReconciled,
    missingFields,
  };
}

function safeDivide(numerator: NullableNumber, denominator: NullableNumber): number | null {
  if (!isNum(numerator) || !isNum(denominator) || denominator === 0) return null;
  const res = numerator / denominator;
  return Number.isFinite(res) ? res : null;
}

function calcSingleYearRatios(
  current: FinancialStatement,
  previous: FinancialStatement | null
) {
  const cPnl = derivePnL(current.pnl);
  const cBs = deriveBalanceSheet(current.balanceSheet);
  const pPnl = previous ? derivePnL(previous.pnl) : null;

  const rev = current.pnl.revenueFromOperations;
  const prevRev = previous?.pnl.revenueFromOperations ?? null;
  const cogs = current.pnl.costOfGoodsSold;
  const interest = current.pnl.interest;
  const dep = current.pnl.depreciation;
  const principal = current.additional.scheduledPrincipalRepayment;
  const prepaid = isNum(current.additional.prepaidExpenses) ? current.additional.prepaidExpenses : 0;

  // Turnover balance selection: average balance when opening exists (explicit or prior year closing)
  const openRec = isNum(current.additional.openingReceivables)
    ? current.additional.openingReceivables
    : previous?.balanceSheet.tradeReceivables ?? null;
  const recApprox = !isNum(openRec);
  const avgRec = isNum(current.balanceSheet.tradeReceivables)
    ? isNum(openRec)
      ? (openRec + current.balanceSheet.tradeReceivables) / 2
      : current.balanceSheet.tradeReceivables
    : null;

  const openInv = isNum(current.additional.openingInventory)
    ? current.additional.openingInventory
    : previous?.balanceSheet.inventory ?? null;
  const invApprox = !isNum(openInv);
  const avgInv = isNum(current.balanceSheet.inventory)
    ? isNum(openInv)
      ? (openInv + current.balanceSheet.inventory) / 2
      : current.balanceSheet.inventory
    : null;

  const openPay = isNum(current.additional.openingPayables)
    ? current.additional.openingPayables
    : previous?.balanceSheet.tradePayables ?? null;
  const payApprox = !isNum(openPay);
  const avgPay = isNum(current.balanceSheet.tradePayables)
    ? isNum(openPay)
      ? (openPay + current.balanceSheet.tradePayables) / 2
      : current.balanceSheet.tradePayables
    : null;

  const ebitdaMargin =
    isNum(cPnl.ebitda) && isNum(rev) && rev !== 0 ? (cPnl.ebitda / rev) * 100 : null;
  const ebitMargin =
    isNum(cPnl.ebit) && isNum(rev) && rev !== 0 ? (cPnl.ebit / rev) * 100 : null;
  const patMargin =
    isNum(cPnl.pat) && isNum(rev) && rev !== 0 ? (cPnl.pat / rev) * 100 : null;
  const revenueGrowth =
    isNum(rev) && isNum(prevRev) && prevRev !== 0 ? ((rev - prevRev) / Math.abs(prevRev)) * 100 : null;

  const currentRatio = safeDivide(cBs.totalCurrentAssets, cBs.totalCurrentLiabilities);
  const quickNumerator =
    isNum(cBs.totalCurrentAssets) && isNum(current.balanceSheet.inventory)
      ? cBs.totalCurrentAssets - current.balanceSheet.inventory - prepaid
      : null;
  const quickRatio = safeDivide(quickNumerator, cBs.totalCurrentLiabilities);

  const nwc =
    isNum(cBs.totalCurrentAssets) && isNum(cBs.totalCurrentLiabilities)
      ? cBs.totalCurrentAssets - cBs.totalCurrentLiabilities
      : null;

  // Negative net worth invalidates meaningful leverage ratios
  const netWorthPositive = isNum(cBs.netWorth) && cBs.netWorth > 0;
  const debtToEquity = netWorthPositive ? safeDivide(cBs.totalDebt, cBs.netWorth) : null;
  const tolToTnw = netWorthPositive ? safeDivide(cBs.totalOutsideLiabilities, cBs.netWorth) : null;

  // Interest Coverage = EBIT / Interest Expense
  const interestCoverage =
    isNum(cPnl.ebit) && isNum(interest) && interest > 0 ? cPnl.ebit / interest : null;

  // Cash-Accrual DSCR = (PAT + Depreciation + Interest) / (Interest + Scheduled Principal Repayment)
  const dscrNum =
    isNum(cPnl.pat) && isNum(dep) && isNum(interest) ? cPnl.pat + dep + interest : null;
  const dscrDen =
    isNum(interest) && isNum(principal) ? interest + principal : null;
  const dscr =
    isNum(dscrNum) && isNum(dscrDen) && dscrDen > 0 ? dscrNum / dscrDen : null;

  const receivableDays =
    isNum(avgRec) && isNum(rev) && rev > 0 ? (avgRec / rev) * 365 : null;
  const inventoryDays =
    isNum(avgInv) && isNum(cogs) && cogs > 0 ? (avgInv / cogs) * 365 : null;
  const payableDays =
    isNum(avgPay) && isNum(cogs) && cogs > 0 ? (avgPay / cogs) * 365 : null;
  const ccc =
    isNum(receivableDays) && isNum(inventoryDays) && isNum(payableDays)
      ? receivableDays + inventoryDays - payableDays
      : null;

  return {
    derivedPnL: cPnl,
    derivedBS: cBs,
    previousPnL: pPnl,
    ebitdaMargin,
    ebitMargin,
    patMargin,
    revenueGrowth,
    currentRatio,
    quickRatio,
    nwc,
    debtToEquity,
    tolToTnw,
    interestCoverage,
    dscr,
    dscrNum,
    dscrDen,
    receivableDays,
    inventoryDays,
    payableDays,
    ccc,
    recApprox,
    invApprox,
    payApprox,
    avgRec,
    avgInv,
    avgPay,
    netWorthNegativeOrZero: isNum(cBs.netWorth) && cBs.netWorth <= 0,
    prepaid,
  };
}

function getRatioStatus(
  id: string,
  val: number | null,
  prevVal: number | null,
  t: WarningThresholdConfig
): WarningLevel {
  if (val === null) return 'NA';
  switch (id) {
    case 'revenue-growth':
      if (val <= t.revenueDeclineRedPct) return 'RED';
      if (val < t.revenueDeclineAmberPct) return 'AMBER';
      return 'GREEN';
    case 'ebitda-margin': {
      if (prevVal !== null) {
        const bpsChange = (val - prevVal) * 100;
        if (bpsChange <= -t.ebitdaMarginDropRedBps) return 'RED';
        if (bpsChange <= -t.ebitdaMarginDropAmberBps) return 'AMBER';
      }
      if (val < 5) return 'RED';
      if (val < 10) return 'AMBER';
      return 'GREEN';
    }
    case 'ebit-margin': {
      if (val < 0) return 'RED';
      if (prevVal !== null) {
        const bpsChange = (val - prevVal) * 100;
        if (bpsChange <= -t.ebitdaMarginDropRedBps) return 'RED';
        if (bpsChange <= -t.ebitdaMarginDropAmberBps) return 'AMBER';
      }
      if (val < 5) return 'AMBER';
      return 'GREEN';
    }
    case 'pat-margin':
      if (val < 0) return 'RED';
      if (val < 3) return 'AMBER';
      return 'GREEN';
    case 'current-ratio':
      if (val < t.currentRatioRedMin) return 'RED';
      if (val < t.currentRatioAmberMin) return 'AMBER';
      return 'GREEN';
    case 'quick-ratio':
      if (val < 0.7) return 'RED';
      if (val < 1.0) return 'AMBER';
      return 'GREEN';
    case 'nwc':
      if (val < 0) return 'RED';
      return 'GREEN';
    case 'debt-equity':
      if (val > 2.5) return 'RED';
      if (val > 1.5) return 'AMBER';
      return 'GREEN';
    case 'tol-tnw':
      if (val > 4.0) return 'RED';
      if (val > 2.5) return 'AMBER';
      return 'GREEN';
    case 'interest-coverage':
      if (val < t.interestCoverageRedMin) return 'RED';
      if (val < t.interestCoverageAmberMin) return 'AMBER';
      return 'GREEN';
    case 'dscr':
      if (val < t.dscrRedMin) return 'RED';
      if (val < t.dscrAmberMin) return 'AMBER';
      return 'GREEN';
    case 'receivable-days':
      if (val > t.receivableDaysRedMax) return 'RED';
      if (val > t.receivableDaysAmberMax) return 'AMBER';
      return 'GREEN';
    case 'inventory-days':
      if (val > t.inventoryDaysRedMax) return 'RED';
      if (val > t.inventoryDaysAmberMax) return 'AMBER';
      return 'GREEN';
    case 'payable-days':
      if (val > t.payableDaysRedMax) return 'RED';
      if (val > t.payableDaysAmberMax) return 'AMBER';
      return 'GREEN';
    case 'ccc':
      if (prevVal !== null && val - prevVal >= t.cccSpikeRedDays) return 'RED';
      if (prevVal !== null && val - prevVal >= t.cccSpikeAmberDays) return 'AMBER';
      if (val > 120) return 'RED';
      if (val > 75) return 'AMBER';
      return 'GREEN';
    default:
      return 'GREEN';
  }
}

export interface ComputedRatioBundle {
  currentDerivedPnL: DerivedPnL;
  currentDerivedBS: DerivedBalanceSheet;
  previousDerivedPnL: DerivedPnL | null;
  previousDerivedBS: DerivedBalanceSheet | null;
  ratios: RatioResult[];
  rawCurrent: ReturnType<typeof calcSingleYearRatios>;
  rawPrevious: ReturnType<typeof calcSingleYearRatios> | null;
}

export function computeRatios(
  current: FinancialStatement,
  previous: FinancialStatement | null,
  priorToPrevious: FinancialStatement | null,
  thresholds: WarningThresholdConfig
): ComputedRatioBundle {
  const c = calcSingleYearRatios(current, previous);
  const p = previous ? calcSingleYearRatios(previous, priorToPrevious) : null;

  const delta = (cur: number | null, prev: number | null): number | null =>
    cur !== null && prev !== null ? cur - prev : null;

  const ratios: RatioResult[] = [
    // Profitability
    {
      id: 'ebitda-margin',
      name: 'EBITDA Margin',
      category: 'Profitability',
      unit: 'percent',
      currentValue: c.ebitdaMargin,
      previousValue: p?.ebitdaMargin ?? null,
      change: delta(c.ebitdaMargin, p?.ebitdaMargin ?? null),
      formula: '(EBITDA / Revenue from Operations) × 100',
      inputsUsed: `EBITDA: ${c.derivedPnL.ebitda ?? 'Missing'} | Revenue: ${current.pnl.revenueFromOperations ?? 'Missing'}`,
      interpretation:
        c.ebitdaMargin === null
          ? 'Operating margin cannot be calculated due to missing or zero revenue/operating costs.'
          : c.ebitdaMargin >= 12
          ? 'Healthy operating profitability absorbing core manufacturing overheads.'
          : c.ebitdaMargin >= 7
          ? 'Moderate operating cushion; sensitive to raw material and wage inflation.'
          : 'Thin operating margin leaving limited buffer for debt service.',
      status: getRatioStatus('ebitda-margin', c.ebitdaMargin, p?.ebitdaMargin ?? null, thresholds),
      unavailableReason:
        current.pnl.revenueFromOperations === 0 ? 'Zero revenue denominator' : c.ebitdaMargin === null ? 'Incomplete P&L data' : undefined,
      higherIsBetter: true,
    },
    {
      id: 'ebit-margin',
      name: 'EBIT Margin',
      category: 'Profitability',
      unit: 'percent',
      currentValue: c.ebitMargin,
      previousValue: p?.ebitMargin ?? null,
      change: delta(c.ebitMargin, p?.ebitMargin ?? null),
      formula: '(EBIT / Revenue from Operations) × 100',
      inputsUsed: `EBIT (EBITDA − Depreciation): ${c.derivedPnL.ebit ?? 'Missing'} | Revenue: ${current.pnl.revenueFromOperations ?? 'Missing'}`,
      interpretation:
        c.ebitMargin === null
          ? 'Cannot compute operating profit margin after depreciation.'
          : c.ebitMargin >= 8
          ? 'Strong core earnings generation before financing costs.'
          : 'Compressed core profit after depreciation charge.',
      status: getRatioStatus('ebit-margin', c.ebitMargin, p?.ebitMargin ?? null, thresholds),
      unavailableReason: c.ebitMargin === null ? 'Incomplete P&L or zero revenue' : undefined,
      higherIsBetter: true,
    },
    {
      id: 'pat-margin',
      name: 'PAT Margin',
      category: 'Profitability',
      unit: 'percent',
      currentValue: c.patMargin,
      previousValue: p?.patMargin ?? null,
      change: delta(c.patMargin, p?.patMargin ?? null),
      formula: '(Profit After Tax / Revenue from Operations) × 100',
      inputsUsed: `PAT: ${c.derivedPnL.pat ?? 'Missing'} | Revenue: ${current.pnl.revenueFromOperations ?? 'Missing'}`,
      interpretation:
        c.patMargin === null
          ? 'Net profitability cannot be computed reliably.'
          : c.patMargin < 0
          ? 'Net loss eroding retained reserves and net worth.'
          : c.patMargin >= 5
          ? 'Solid bottom-line retention supporting internal accruals.'
          : 'Slim net profit margin; vulnerable to interest rate increases.',
      status: getRatioStatus('pat-margin', c.patMargin, p?.patMargin ?? null, thresholds),
      unavailableReason: c.patMargin === null ? 'Incomplete P&L or zero revenue' : undefined,
      higherIsBetter: true,
    },
    {
      id: 'revenue-growth',
      name: 'Revenue Growth',
      category: 'Profitability',
      unit: 'percent',
      currentValue: c.revenueGrowth,
      previousValue: p?.revenueGrowth ?? null,
      change: delta(c.revenueGrowth, p?.revenueGrowth ?? null),
      formula: '((Current Revenue − Previous Revenue) / |Previous Revenue|) × 100',
      inputsUsed: `Current Rev: ${current.pnl.revenueFromOperations ?? 'Missing'} | Prev Rev: ${previous?.pnl.revenueFromOperations ?? 'Missing'}`,
      interpretation:
        c.revenueGrowth === null
          ? 'Requires comparative previous-year revenue to measure growth.'
          : c.revenueGrowth >= 8
          ? 'Healthy top-line expansion in operations.'
          : c.revenueGrowth >= 0
          ? 'Flat to modest revenue growth.'
          : 'Revenue contraction signaling demand or execution pressure.',
      status: getRatioStatus('revenue-growth', c.revenueGrowth, p?.revenueGrowth ?? null, thresholds),
      unavailableReason: c.revenueGrowth === null ? 'Prior year revenue unavailable or zero' : undefined,
      higherIsBetter: true,
    },

    // Liquidity
    {
      id: 'current-ratio',
      name: 'Current Ratio',
      category: 'Liquidity',
      unit: 'ratio',
      currentValue: c.currentRatio,
      previousValue: p?.currentRatio ?? null,
      change: delta(c.currentRatio, p?.currentRatio ?? null),
      formula: 'Current Assets / Current Liabilities',
      inputsUsed: `Current Assets: ${c.derivedBS.totalCurrentAssets ?? 'Missing'} | Current Liabilities: ${c.derivedBS.totalCurrentLiabilities ?? 'Missing'}`,
      interpretation:
        c.currentRatio === null
          ? 'Incomplete Balance Sheet current sections or zero current liabilities.'
          : c.currentRatio >= thresholds.currentRatioAmberMin
          ? 'Comfortable short-term asset coverage over maturing obligations.'
          : c.currentRatio >= thresholds.currentRatioRedMin
          ? 'Liquidity buffer is below typical working capital benchmark.'
          : 'Acute liquidity tightness; risk of delayed statutory or vendor payments.',
      status: getRatioStatus('current-ratio', c.currentRatio, p?.currentRatio ?? null, thresholds),
      unavailableReason:
        c.derivedBS.totalCurrentLiabilities === 0 ? 'Zero current liabilities denominator' : c.currentRatio === null ? 'Missing current assets/liabilities' : undefined,
      higherIsBetter: true,
    },
    {
      id: 'quick-ratio',
      name: 'Quick Ratio',
      category: 'Liquidity',
      unit: 'ratio',
      currentValue: c.quickRatio,
      previousValue: p?.quickRatio ?? null,
      change: delta(c.quickRatio, p?.quickRatio ?? null),
      formula: '(Current Assets − Inventory − Prepaid Expenses) / Current Liabilities',
      inputsUsed: `Current Assets: ${c.derivedBS.totalCurrentAssets ?? 'Missing'} | Inventory: ${current.balanceSheet.inventory ?? 'Missing'} | Prepaid: ${c.prepaid} | CL: ${c.derivedBS.totalCurrentLiabilities ?? 'Missing'}`,
      interpretation:
        c.quickRatio === null
          ? 'Cannot compute acid-test liquidity ratio.'
          : c.quickRatio >= 1.0
          ? 'Liquid assets alone cover short-term liabilities without liquidating stock.'
          : 'Relies on inventory conversion to meet near-term obligations.',
      status: getRatioStatus('quick-ratio', c.quickRatio, p?.quickRatio ?? null, thresholds),
      unavailableReason: c.quickRatio === null ? 'Missing inputs or zero current liabilities' : undefined,
      higherIsBetter: true,
    },
    {
      id: 'nwc',
      name: 'Net Working Capital',
      category: 'Liquidity',
      unit: 'currency',
      currentValue: c.nwc,
      previousValue: p?.nwc ?? null,
      change: delta(c.nwc, p?.nwc ?? null),
      formula: 'Current Assets − Current Liabilities',
      inputsUsed: `Current Assets: ${c.derivedBS.totalCurrentAssets ?? 'Missing'} | Current Liabilities: ${c.derivedBS.totalCurrentLiabilities ?? 'Missing'}`,
      interpretation:
        c.nwc === null
          ? 'Incomplete Balance Sheet data.'
          : c.nwc >= 0
          ? 'Positive working capital cushion funded by long-term sources.'
          : 'Negative net working capital; short-term obligations exceed current assets.',
      status: getRatioStatus('nwc', c.nwc, p?.nwc ?? null, thresholds),
      unavailableReason: c.nwc === null ? 'Missing current assets/liabilities' : undefined,
      higherIsBetter: true,
    },

    // Leverage
    {
      id: 'debt-equity',
      name: 'Debt / Equity',
      category: 'Leverage',
      unit: 'ratio',
      currentValue: c.debtToEquity,
      previousValue: p?.debtToEquity ?? null,
      change: delta(c.debtToEquity, p?.debtToEquity ?? null),
      formula: 'Interest-Bearing Debt / Equity (Net Worth)',
      inputsUsed: `Total Debt (LT + ST): ${c.derivedBS.totalDebt ?? 'Missing'} | Net Worth: ${c.derivedBS.netWorth ?? 'Missing'}`,
      interpretation: c.netWorthNegativeOrZero
        ? 'Not meaningful because Net Worth is zero or negative (high solvency risk).'
        : c.debtToEquity === null
        ? 'Missing borrowings or equity balances.'
        : c.debtToEquity <= 1.5
        ? 'Conservative financial leverage with room for prudent borrowing.'
        : c.debtToEquity <= 2.5
        ? 'Elevated leverage; monitor interest burden closely.'
        : 'Aggressive debt reliance relative to owner equity.',
      status: c.netWorthNegativeOrZero
        ? 'RED'
        : getRatioStatus('debt-equity', c.debtToEquity, p?.debtToEquity ?? null, thresholds),
      unavailableReason: c.netWorthNegativeOrZero
        ? 'Negative or zero net worth'
        : c.debtToEquity === null
        ? 'Missing debt or equity inputs'
        : undefined,
      higherIsBetter: false,
    },
    {
      id: 'tol-tnw',
      name: 'TOL / TNW',
      category: 'Leverage',
      unit: 'ratio',
      currentValue: c.tolToTnw,
      previousValue: p?.tolToTnw ?? null,
      change: delta(c.tolToTnw, p?.tolToTnw ?? null),
      formula: 'Total Outside Liabilities / Tangible Net Worth',
      inputsUsed: `TOL: ${c.derivedBS.totalOutsideLiabilities ?? 'Missing'} | Net Worth: ${c.derivedBS.netWorth ?? 'Missing'}`,
      interpretation: c.netWorthNegativeOrZero
        ? 'Not meaningful because Net Worth is zero or negative.'
        : c.tolToTnw === null
        ? 'Missing liability or equity figures.'
        : c.tolToTnw <= 2.5
        ? 'Balanced outside liabilities relative to owners’ capital.'
        : 'High outside liabilities compared to net worth; common bank covenant watchpoint.',
      status: c.netWorthNegativeOrZero
        ? 'RED'
        : getRatioStatus('tol-tnw', c.tolToTnw, p?.tolToTnw ?? null, thresholds),
      unavailableReason: c.netWorthNegativeOrZero
        ? 'Negative or zero net worth'
        : c.tolToTnw === null
        ? 'Missing liability or equity inputs'
        : undefined,
      higherIsBetter: false,
    },

    // Repayment Capacity
    {
      id: 'interest-coverage',
      name: 'Interest Coverage',
      category: 'Repayment Capacity',
      unit: 'ratio',
      currentValue: c.interestCoverage,
      previousValue: p?.interestCoverage ?? null,
      change: delta(c.interestCoverage, p?.interestCoverage ?? null),
      formula: 'EBIT / Interest Expense',
      inputsUsed: `EBIT: ${c.derivedPnL.ebit ?? 'Missing'} | Interest Expense: ${current.pnl.interest ?? 'Missing'}`,
      interpretation:
        c.interestCoverage === null
          ? 'Interest expense is zero or missing; coverage ratio not applicable.'
          : c.interestCoverage >= thresholds.interestCoverageAmberMin
          ? 'Operating profits comfortably cover interest servicing obligations.'
          : c.interestCoverage >= thresholds.interestCoverageRedMin
          ? 'Moderate interest cover; earnings slowdown could strain servicing.'
          : 'Weak interest coverage; operating profit barely meets or falls short of interest.',
      status: getRatioStatus(
        'interest-coverage',
        c.interestCoverage,
        p?.interestCoverage ?? null,
        thresholds
      ),
      unavailableReason:
        current.pnl.interest === 0
          ? 'Zero interest expense'
          : c.interestCoverage === null
          ? 'Missing EBIT or interest expense'
          : undefined,
      higherIsBetter: true,
    },
    {
      id: 'dscr',
      name: 'DSCR (Cash-Accrual)',
      category: 'Repayment Capacity',
      unit: 'ratio',
      currentValue: c.dscr,
      previousValue: p?.dscr ?? null,
      change: delta(c.dscr, p?.dscr ?? null),
      formula: '(PAT + Depreciation + Interest) / (Interest + Scheduled Principal Repayment)',
      inputsUsed: `PAT+Dep+Int: ${c.dscrNum ?? 'Missing'} | Int+Principal: ${c.dscrDen ?? 'Missing'}`,
      interpretation:
        c.dscr === null
          ? 'Scheduled principal repayment or interest is missing/zero.'
          : c.dscr >= thresholds.dscrAmberMin
          ? 'Cash accruals comfortably service both interest and scheduled principal.'
          : c.dscr >= thresholds.dscrRedMin
          ? 'Tight repayment buffer; limited margin for cash flow slippage.'
          : 'Cash accruals below debt-service obligations — refinance or restructuring risk.',
      status: getRatioStatus('dscr', c.dscr, p?.dscr ?? null, thresholds),
      unavailableReason:
        c.dscrDen === 0
          ? 'Zero total debt service'
          : c.dscr === null
          ? 'Missing PAT, depreciation, interest, or scheduled principal'
          : undefined,
      higherIsBetter: true,
    },

    // Operating Efficiency
    {
      id: 'receivable-days',
      name: 'Receivable Days',
      category: 'Operating Efficiency',
      unit: 'days',
      currentValue: c.receivableDays,
      previousValue: p?.receivableDays ?? null,
      change: delta(c.receivableDays, p?.receivableDays ?? null),
      formula: `(${c.recApprox ? 'Closing' : 'Average'} Trade Receivables / Revenue from Operations) × 365`,
      inputsUsed: `${c.recApprox ? 'Closing' : 'Avg'} Rec: ${c.avgRec ?? 'Missing'} | Revenue: ${current.pnl.revenueFromOperations ?? 'Missing'}`,
      interpretation:
        c.receivableDays === null
          ? 'Missing receivables or zero/missing revenue.'
          : c.receivableDays <= thresholds.receivableDaysAmberMax
          ? 'Healthy customer collection cycle.'
          : 'Extended credit period tying up working capital cash.',
      status: getRatioStatus(
        'receivable-days',
        c.receivableDays,
        p?.receivableDays ?? null,
        thresholds
      ),
      usesClosingApprox: c.recApprox,
      unavailableReason: c.receivableDays === null ? 'Missing receivables or zero revenue' : undefined,
      higherIsBetter: false,
    },
    {
      id: 'inventory-days',
      name: 'Inventory Days',
      category: 'Operating Efficiency',
      unit: 'days',
      currentValue: c.inventoryDays,
      previousValue: p?.inventoryDays ?? null,
      change: delta(c.inventoryDays, p?.inventoryDays ?? null),
      formula: `(${c.invApprox ? 'Closing' : 'Average'} Inventory / Cost of Goods Sold) × 365`,
      inputsUsed: `${c.invApprox ? 'Closing' : 'Avg'} Inv: ${c.avgInv ?? 'Missing'} | COGS: ${current.pnl.costOfGoodsSold ?? 'Missing'}`,
      interpretation:
        c.inventoryDays === null
          ? 'Missing inventory or zero/missing COGS.'
          : c.inventoryDays <= thresholds.inventoryDaysAmberMax
          ? 'Efficient stock turnover aligned with production cycle.'
          : 'Elevated holding period suggesting slow-moving stock or over-procurement.',
      status: getRatioStatus(
        'inventory-days',
        c.inventoryDays,
        p?.inventoryDays ?? null,
        thresholds
      ),
      usesClosingApprox: c.invApprox,
      unavailableReason: c.inventoryDays === null ? 'Missing inventory or zero COGS' : undefined,
      higherIsBetter: false,
    },
    {
      id: 'payable-days',
      name: 'Payable Days',
      category: 'Operating Efficiency',
      unit: 'days',
      currentValue: c.payableDays,
      previousValue: p?.payableDays ?? null,
      change: delta(c.payableDays, p?.payableDays ?? null),
      formula: `(${c.payApprox ? 'Closing' : 'Average'} Trade Payables / Cost of Goods Sold) × 365`,
      inputsUsed: `${c.payApprox ? 'Closing' : 'Avg'} Pay: ${c.avgPay ?? 'Missing'} | COGS: ${current.pnl.costOfGoodsSold ?? 'Missing'}`,
      interpretation:
        c.payableDays === null
          ? 'Missing trade payables or zero/missing COGS.'
          : c.payableDays <= thresholds.payableDaysAmberMax
          ? 'Supplier payments tracking within normal commercial credit terms.'
          : 'Stretched creditor days — possible supplier payment delay or cash conservation.',
      status: getRatioStatus('payable-days', c.payableDays, p?.payableDays ?? null, thresholds),
      usesClosingApprox: c.payApprox,
      unavailableReason: c.payableDays === null ? 'Missing payables or zero COGS' : undefined,
      higherIsBetter: null,
    },
    {
      id: 'ccc',
      name: 'Cash Conversion Cycle',
      category: 'Operating Efficiency',
      unit: 'days',
      currentValue: c.ccc,
      previousValue: p?.ccc ?? null,
      change: delta(c.ccc, p?.ccc ?? null),
      formula: 'Receivable Days + Inventory Days − Payable Days',
      inputsUsed: `Rec Days: ${c.receivableDays?.toFixed(1) ?? 'N/A'} + Inv Days: ${c.inventoryDays?.toFixed(1) ?? 'N/A'} − Pay Days: ${c.payableDays?.toFixed(1) ?? 'N/A'}`,
      interpretation:
        c.ccc === null
          ? 'Requires all three turnover metrics to calculate net cash cycle.'
          : c.ccc <= 60
          ? 'Compact cash conversion cycle minimizing working capital borrowing need.'
          : 'Long cash lock-up period increasing reliance on short-term credit lines.',
      status: getRatioStatus('ccc', c.ccc, p?.ccc ?? null, thresholds),
      usesClosingApprox: c.recApprox || c.invApprox || c.payApprox,
      unavailableReason: c.ccc === null ? 'Incomplete turnover metrics' : undefined,
      higherIsBetter: false,
    },
  ];

  return {
    currentDerivedPnL: c.derivedPnL,
    currentDerivedBS: c.derivedBS,
    previousDerivedPnL: p?.derivedPnL ?? null,
    previousDerivedBS: p?.derivedBS ?? null,
    ratios,
    rawCurrent: c,
    rawPrevious: p,
  };
}
