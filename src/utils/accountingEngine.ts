import {
  AccountGroup,
  BalanceSheetLine,
  BalanceSheetResult,
  BudgetPnLMap,
  CurrencyMode,
  FISCAL_MONTHS,
  FinancialRatios,
  FiscalMonth,
  MonthlyCellMetric,
  MonthlyPnLMatrixRow,
  MonthlyTrendPoint,
  PnLCategoryKey,
  PnLRowResult,
  TrialBalanceRow,
  VarianceStatus,
} from '../types/finance';
import {SEASONALITY_CURVE} from '../data/sampleDatasets';

export const PNL_GROUP_MAP: Record<PnLCategoryKey, AccountGroup> = {
  revenue: 'Revenue from Operations',
  otherIncome: 'Other Income',
  cogs: 'Cost of Materials & Direct Expenses',
  employee: 'Employee Benefit Expenses',
  opex: 'Operating & Admin Expenses',
  finance: 'Finance Costs',
  depreciation: 'Depreciation & Amortization',
  tax: 'Tax Expense',
};

export function sumMonthly(monthly: Record<FiscalMonth, number>): number {
  return FISCAL_MONTHS.reduce((sum, m) => sum + (Number(monthly[m]) || 0), 0);
}

export function getRowMonthlyActual(
  row: TrialBalanceRow,
  month: FiscalMonth,
  isIncome: boolean
): number {
  if (row.monthlyActuals && typeof row.monthlyActuals[month] === 'number') {
    return row.monthlyActuals[month];
  }
  const net = isIncome ? row.credit - row.debit : row.debit - row.credit;
  return Math.round(net * SEASONALITY_CURVE[month]);
}

function getVarianceStatus(
  variance: number,
  budget: number,
  isIncomeOrProfit: boolean
): VarianceStatus {
  const tolerance = Math.max(1000, Math.abs(budget) * 0.002);
  if (Math.abs(variance) <= tolerance) return 'On Target';
  if (isIncomeOrProfit) {
    return variance > 0 ? 'Favorable' : 'Unfavorable';
  }
  // For expenses: lower actual than budget => favorable (variance = budget - actual > 0)
  return variance > 0 ? 'Favorable' : 'Unfavorable';
}

export interface ComputedPnL {
  rows: PnLRowResult[];
  totals: {
    revenueActual: number;
    revenueBudget: number;
    otherIncomeActual: number;
    otherIncomeBudget: number;
    totalIncomeActual: number;
    totalIncomeBudget: number;
    cogsActual: number;
    cogsBudget: number;
    grossProfitActual: number;
    grossProfitBudget: number;
    employeeActual: number;
    employeeBudget: number;
    opexActual: number;
    opexBudget: number;
    ebitdaActual: number;
    ebitdaBudget: number;
    financeActual: number;
    financeBudget: number;
    depreciationActual: number;
    depreciationBudget: number;
    pbtActual: number;
    pbtBudget: number;
    taxActual: number;
    taxBudget: number;
    netProfitActual: number;
    netProfitBudget: number;
  };
}

export function computePnL(
  tbRows: TrialBalanceRow[],
  budget: BudgetPnLMap
): ComputedPnL {
  const actualIncomeGroup = (g: AccountGroup) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + (r.credit - r.debit), 0);

  const actualExpenseGroup = (g: AccountGroup) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + (r.debit - r.credit), 0);

  const revenueActual = actualIncomeGroup('Revenue from Operations');
  const otherIncomeActual = actualIncomeGroup('Other Income');
  const totalIncomeActual = revenueActual + otherIncomeActual;

  const cogsActual = actualExpenseGroup('Cost of Materials & Direct Expenses');
  const grossProfitActual = revenueActual - cogsActual;

  const employeeActual = actualExpenseGroup('Employee Benefit Expenses');
  const opexActual = actualExpenseGroup('Operating & Admin Expenses');
  const ebitdaActual =
    totalIncomeActual - cogsActual - employeeActual - opexActual;

  const financeActual = actualExpenseGroup('Finance Costs');
  const depreciationActual = actualExpenseGroup('Depreciation & Amortization');
  const pbtActual = ebitdaActual - financeActual - depreciationActual;
  const taxActual = actualExpenseGroup('Tax Expense');
  const netProfitActual = pbtActual - taxActual;

  // Budget Totals
  const revenueBudget = sumMonthly(budget.revenue.monthly);
  const otherIncomeBudget = sumMonthly(budget.otherIncome.monthly);
  const totalIncomeBudget = revenueBudget + otherIncomeBudget;

  const cogsBudget = sumMonthly(budget.cogs.monthly);
  const grossProfitBudget = revenueBudget - cogsBudget;

  const employeeBudget = sumMonthly(budget.employee.monthly);
  const opexBudget = sumMonthly(budget.opex.monthly);
  const ebitdaBudget =
    totalIncomeBudget - cogsBudget - employeeBudget - opexBudget;

  const financeBudget = sumMonthly(budget.finance.monthly);
  const depreciationBudget = sumMonthly(budget.depreciation.monthly);
  const pbtBudget = ebitdaBudget - financeBudget - depreciationBudget;
  const taxBudget = sumMonthly(budget.tax.monthly);
  const netProfitBudget = pbtBudget - taxBudget;

  const safeDiv = (num: number, den: number) =>
    den !== 0 ? (num / Math.abs(den)) * 100 : 0;

  const makeIncomeRow = (
    key: string,
    label: string,
    actual: number,
    bgt: number,
    type: 'income' | 'subtotal' | 'total',
    editableKey?: PnLCategoryKey
  ): PnLRowResult => {
    const variance = actual - bgt;
    return {
      key,
      label,
      type,
      actual,
      budget: bgt,
      variance,
      variancePct: safeDiv(variance, bgt),
      status: getVarianceStatus(variance, bgt, true),
      pctOfRevenue: safeDiv(actual, revenueActual),
      editableKey,
    };
  };

  const makeExpenseRow = (
    key: string,
    label: string,
    actual: number,
    bgt: number,
    editableKey?: PnLCategoryKey
  ): PnLRowResult => {
    // Positive variance means cost saved (Budget - Actual > 0)
    const variance = bgt - actual;
    return {
      key,
      label,
      type: 'expense',
      actual,
      budget: bgt,
      variance,
      variancePct: safeDiv(variance, bgt),
      status: getVarianceStatus(variance, bgt, false),
      pctOfRevenue: safeDiv(actual, revenueActual),
      editableKey,
    };
  };

  const rows: PnLRowResult[] = [
    makeIncomeRow(
      'revenue',
      'Revenue from Operations',
      revenueActual,
      revenueBudget,
      'income',
      'revenue'
    ),
    makeIncomeRow(
      'otherIncome',
      'Other Income',
      otherIncomeActual,
      otherIncomeBudget,
      'income',
      'otherIncome'
    ),
    makeIncomeRow(
      'totalIncome',
      'Total Income',
      totalIncomeActual,
      totalIncomeBudget,
      'subtotal'
    ),
    makeExpenseRow(
      'cogs',
      'Cost of Materials & Direct Expenses',
      cogsActual,
      cogsBudget,
      'cogs'
    ),
    makeIncomeRow(
      'grossProfit',
      'Gross Profit (Revenue - Direct Costs)',
      grossProfitActual,
      grossProfitBudget,
      'subtotal'
    ),
    makeExpenseRow(
      'employee',
      'Employee Benefit Expenses',
      employeeActual,
      employeeBudget,
      'employee'
    ),
    makeExpenseRow(
      'opex',
      'Operating & Admin Expenses',
      opexActual,
      opexBudget,
      'opex'
    ),
    makeIncomeRow('ebitda', 'EBITDA', ebitdaActual, ebitdaBudget, 'subtotal'),
    makeExpenseRow(
      'finance',
      'Finance Costs',
      financeActual,
      financeBudget,
      'finance'
    ),
    makeExpenseRow(
      'depreciation',
      'Depreciation & Amortization',
      depreciationActual,
      depreciationBudget,
      'depreciation'
    ),
    makeIncomeRow(
      'pbt',
      'Profit Before Tax (PBT)',
      pbtActual,
      pbtBudget,
      'subtotal'
    ),
    makeExpenseRow('tax', 'Tax Expense', taxActual, taxBudget, 'tax'),
    makeIncomeRow(
      'netProfit',
      'Net Profit After Tax (PAT)',
      netProfitActual,
      netProfitBudget,
      'total'
    ),
  ];

  return {
    rows,
    totals: {
      revenueActual,
      revenueBudget,
      otherIncomeActual,
      otherIncomeBudget,
      totalIncomeActual,
      totalIncomeBudget,
      cogsActual,
      cogsBudget,
      grossProfitActual,
      grossProfitBudget,
      employeeActual,
      employeeBudget,
      opexActual,
      opexBudget,
      ebitdaActual,
      ebitdaBudget,
      financeActual,
      financeBudget,
      depreciationActual,
      depreciationBudget,
      pbtActual,
      pbtBudget,
      taxActual,
      taxBudget,
      netProfitActual,
      netProfitBudget,
    },
  };
}

export function computeBalanceSheet(
  tbRows: TrialBalanceRow[],
  netProfitActual: number
): BalanceSheetResult {
  const sumLiabGroup = (g: AccountGroup) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + (r.credit - r.debit), 0);

  const sumAssetGroup = (g: AccountGroup) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + (r.debit - r.credit), 0);

  const shareCapital = sumLiabGroup('Share Capital');
  const openingReserves = sumLiabGroup('Reserves & Surplus');
  const ltBorrowings = sumLiabGroup('Long-Term Borrowings');
  const stBorrowings = sumLiabGroup('Short-Term Borrowings');
  const tradePayables = sumLiabGroup('Trade Payables');
  const otherCurrLiab = sumLiabGroup('Other Current Liabilities');

  const totalEqLiab =
    shareCapital +
    openingReserves +
    netProfitActual +
    ltBorrowings +
    stBorrowings +
    tradePayables +
    otherCurrLiab;

  const ppe = sumAssetGroup('Property, Plant & Equipment');
  const intangibles = sumAssetGroup('Intangible Assets & CWIP');
  const investments = sumAssetGroup('Non-Current Investments');
  const inventories = sumAssetGroup('Inventories');
  const receivables = sumAssetGroup('Trade Receivables');
  const cash = sumAssetGroup('Cash & Cash Equivalents');
  const otherCurrAssets = sumAssetGroup('Other Current Assets');

  const totalAssets =
    ppe +
    intangibles +
    investments +
    inventories +
    receivables +
    cash +
    otherCurrAssets;

  const pct = (val: number, base: number) =>
    base !== 0 ? (val / base) * 100 : 0;

  const mkLine = (
    label: string,
    group: AccountGroup | 'Net Profit (Current Period)',
    amount: number,
    base: number
  ): BalanceSheetLine => ({
    label,
    group,
    amount,
    pctOfTotal: pct(amount, base),
  });

  const shItems: BalanceSheetLine[] = [
    mkLine('Share Capital', 'Share Capital', shareCapital, totalEqLiab),
    mkLine(
      'Opening Reserves & Surplus',
      'Reserves & Surplus',
      openingReserves,
      totalEqLiab
    ),
    mkLine(
      'Current Period Net Profit (from P&L)',
      'Net Profit (Current Period)',
      netProfitActual,
      totalEqLiab
    ),
  ];

  const nclItems: BalanceSheetLine[] = [
    mkLine(
      'Long-Term Borrowings',
      'Long-Term Borrowings',
      ltBorrowings,
      totalEqLiab
    ),
  ];

  const clItems: BalanceSheetLine[] = [
    mkLine(
      'Short-Term Borrowings',
      'Short-Term Borrowings',
      stBorrowings,
      totalEqLiab
    ),
    mkLine('Trade Payables', 'Trade Payables', tradePayables, totalEqLiab),
    mkLine(
      'Other Current Liabilities',
      'Other Current Liabilities',
      otherCurrLiab,
      totalEqLiab
    ),
  ];

  const ncaItems: BalanceSheetLine[] = [
    mkLine(
      'Property, Plant & Equipment',
      'Property, Plant & Equipment',
      ppe,
      totalAssets
    ),
    mkLine(
      'Intangible Assets & CWIP',
      'Intangible Assets & CWIP',
      intangibles,
      totalAssets
    ),
    mkLine(
      'Non-Current Investments',
      'Non-Current Investments',
      investments,
      totalAssets
    ),
  ];

  const caItems: BalanceSheetLine[] = [
    mkLine('Inventories', 'Inventories', inventories, totalAssets),
    mkLine('Trade Receivables', 'Trade Receivables', receivables, totalAssets),
    mkLine(
      'Cash & Cash Equivalents',
      'Cash & Cash Equivalents',
      cash,
      totalAssets
    ),
    mkLine(
      'Other Current Assets',
      'Other Current Assets',
      otherCurrAssets,
      totalAssets
    ),
  ];

  const diff = Math.round(totalAssets - totalEqLiab);

  return {
    equityAndLiabilities: {
      shareholdersFunds: {
        title: "I. Shareholders' Funds",
        items: shItems,
        total: shItems.reduce((s, i) => s + i.amount, 0),
      },
      nonCurrentLiabilities: {
        title: 'II. Non-Current Liabilities',
        items: nclItems,
        total: nclItems.reduce((s, i) => s + i.amount, 0),
      },
      currentLiabilities: {
        title: 'III. Current Liabilities',
        items: clItems,
        total: clItems.reduce((s, i) => s + i.amount, 0),
      },
      total: totalEqLiab,
    },
    assets: {
      nonCurrentAssets: {
        title: 'I. Non-Current Assets',
        items: ncaItems,
        total: ncaItems.reduce((s, i) => s + i.amount, 0),
      },
      currentAssets: {
        title: 'II. Current Assets',
        items: caItems,
        total: caItems.reduce((s, i) => s + i.amount, 0),
      },
      total: totalAssets,
    },
    isBalanced: Math.abs(diff) <= 5,
    difference: diff,
  };
}

export function computeMonthlyTrends(
  tbRows: TrialBalanceRow[],
  budget: BudgetPnLMap
): MonthlyTrendPoint[] {
  const monthActualGroup = (
    g: AccountGroup,
    month: FiscalMonth,
    isIncome: boolean
  ) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + getRowMonthlyActual(r, month, isIncome), 0);

  return FISCAL_MONTHS.map((month) => {
    const revA = monthActualGroup('Revenue from Operations', month, true);
    const otherIncA = monthActualGroup('Other Income', month, true);
    const cogsA = monthActualGroup('Cost of Materials & Direct Expenses', month, false);
    const empA = monthActualGroup('Employee Benefit Expenses', month, false);
    const opexA = monthActualGroup('Operating & Admin Expenses', month, false);
    const finA = monthActualGroup('Finance Costs', month, false);
    const depA = monthActualGroup('Depreciation & Amortization', month, false);
    const taxA = monthActualGroup('Tax Expense', month, false);

    const revB = budget.revenue.monthly[month] || 0;
    const otherIncB = budget.otherIncome.monthly[month] || 0;
    const cogsB = budget.cogs.monthly[month] || 0;
    const empB = budget.employee.monthly[month] || 0;
    const opexB = budget.opex.monthly[month] || 0;
    const finB = budget.finance.monthly[month] || 0;
    const depB = budget.depreciation.monthly[month] || 0;
    const taxB = budget.tax.monthly[month] || 0;

    const grossProfitActual = revA - cogsA;
    const grossProfitBudget = revB - cogsB;

    const ebitdaActual = revA + otherIncA - cogsA - empA - opexA;
    const ebitdaBudget = revB + otherIncB - cogsB - empB - opexB;

    const patActual = ebitdaActual - finA - depA - taxA;
    const patBudget = ebitdaBudget - finB - depB - taxB;

    const revVar = revA - revB;
    const ebitdaVar = ebitdaActual - ebitdaBudget;
    const patVar = patActual - patBudget;

    return {
      month,
      revenueActual: revA,
      revenueBudget: revB,
      cogsActual: cogsA,
      cogsBudget: cogsB,
      grossProfitActual,
      grossProfitBudget,
      opexActual: empA + opexA,
      opexBudget: empB + opexB,
      ebitdaActual,
      ebitdaBudget,
      patActual,
      patBudget,
      revenueVariance: revVar,
      revenueVariancePct: revB !== 0 ? (revVar / Math.abs(revB)) * 100 : 0,
      ebitdaVariance: ebitdaVar,
      ebitdaVariancePct:
        ebitdaBudget !== 0 ? (ebitdaVar / Math.abs(ebitdaBudget)) * 100 : 0,
      patVariance: patVar,
      patVariancePct:
        patBudget !== 0 ? (patVar / Math.abs(patBudget)) * 100 : 0,
    };
  });
}

export function computeFinancialRatios(
  pnl: ComputedPnL,
  bs: BalanceSheetResult
): FinancialRatios {
  const rev = pnl.totals.revenueActual || 1;
  const currentAssets = bs.assets.currentAssets.total;
  const currentLiabilities =
    bs.equityAndLiabilities.currentLiabilities.total || 1;
  const inventories =
    bs.assets.currentAssets.items.find((i) => i.group === 'Inventories')
      ?.amount || 0;
  const shareholdersEquity =
    bs.equityAndLiabilities.shareholdersFunds.total || 1;
  const totalDebt =
    bs.equityAndLiabilities.nonCurrentLiabilities.total +
    (bs.equityAndLiabilities.currentLiabilities.items.find(
      (i) => i.group === 'Short-Term Borrowings'
    )?.amount || 0);

  return {
    grossMarginPct: (pnl.totals.grossProfitActual / rev) * 100,
    ebitdaMarginPct: (pnl.totals.ebitdaActual / rev) * 100,
    netProfitMarginPct: (pnl.totals.netProfitActual / rev) * 100,
    currentRatio: currentAssets / currentLiabilities,
    quickRatio: (currentAssets - inventories) / currentLiabilities,
    debtToEquity: totalDebt / shareholdersEquity,
    returnOnEquityPct: (pnl.totals.netProfitActual / shareholdersEquity) * 100,
    workingCapital: currentAssets - bs.equityAndLiabilities.currentLiabilities.total,
  };
}

export function computeMonthlyPnLMatrix(
  tbRows: TrialBalanceRow[],
  budget: BudgetPnLMap
): MonthlyPnLMatrixRow[] {
  const monthActualGroup = (
    g: AccountGroup,
    month: FiscalMonth,
    isIncome: boolean
  ) =>
    tbRows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + getRowMonthlyActual(r, month, isIncome), 0);

  const mkCell = (
    actual: number,
    bgt: number,
    isIncomeOrProfit: boolean
  ): MonthlyCellMetric => {
    const variance = isIncomeOrProfit ? actual - bgt : bgt - actual;
    const variancePct = bgt !== 0 ? (variance / Math.abs(bgt)) * 100 : 0;
    return {
      actual,
      budget: bgt,
      variance,
      variancePct,
      status: getVarianceStatus(variance, bgt, isIncomeOrProfit),
    };
  };

  type RowKeyDef = {
    key: string;
    label: string;
    type: 'income' | 'expense' | 'subtotal' | 'total';
    isIncomeOrProfit: boolean;
    calc: (m: FiscalMonth) => {actual: number; budget: number};
  };

  const defs: RowKeyDef[] = [
    {
      key: 'revenue',
      label: 'Revenue from Operations',
      type: 'income',
      isIncomeOrProfit: true,
      calc: (m) => ({
        actual: monthActualGroup('Revenue from Operations', m, true),
        budget: budget.revenue.monthly[m] || 0,
      }),
    },
    {
      key: 'otherIncome',
      label: 'Other Income',
      type: 'income',
      isIncomeOrProfit: true,
      calc: (m) => ({
        actual: monthActualGroup('Other Income', m, true),
        budget: budget.otherIncome.monthly[m] || 0,
      }),
    },
    {
      key: 'totalIncome',
      label: 'Total Income',
      type: 'subtotal',
      isIncomeOrProfit: true,
      calc: (m) => ({
        actual:
          monthActualGroup('Revenue from Operations', m, true) +
          monthActualGroup('Other Income', m, true),
        budget:
          (budget.revenue.monthly[m] || 0) +
          (budget.otherIncome.monthly[m] || 0),
      }),
    },
    {
      key: 'cogs',
      label: 'Cost of Materials & Direct Expenses',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup(
          'Cost of Materials & Direct Expenses',
          m,
          false
        ),
        budget: budget.cogs.monthly[m] || 0,
      }),
    },
    {
      key: 'grossProfit',
      label: 'Gross Profit',
      type: 'subtotal',
      isIncomeOrProfit: true,
      calc: (m) => ({
        actual:
          monthActualGroup('Revenue from Operations', m, true) -
          monthActualGroup('Cost of Materials & Direct Expenses', m, false),
        budget:
          (budget.revenue.monthly[m] || 0) - (budget.cogs.monthly[m] || 0),
      }),
    },
    {
      key: 'employee',
      label: 'Employee Benefit Expenses',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup('Employee Benefit Expenses', m, false),
        budget: budget.employee.monthly[m] || 0,
      }),
    },
    {
      key: 'opex',
      label: 'Operating & Admin Expenses',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup('Operating & Admin Expenses', m, false),
        budget: budget.opex.monthly[m] || 0,
      }),
    },
    {
      key: 'ebitda',
      label: 'EBITDA',
      type: 'subtotal',
      isIncomeOrProfit: true,
      calc: (m) => ({
        actual:
          monthActualGroup('Revenue from Operations', m, true) +
          monthActualGroup('Other Income', m, true) -
          monthActualGroup('Cost of Materials & Direct Expenses', m, false) -
          monthActualGroup('Employee Benefit Expenses', m, false) -
          monthActualGroup('Operating & Admin Expenses', m, false),
        budget:
          (budget.revenue.monthly[m] || 0) +
          (budget.otherIncome.monthly[m] || 0) -
          (budget.cogs.monthly[m] || 0) -
          (budget.employee.monthly[m] || 0) -
          (budget.opex.monthly[m] || 0),
      }),
    },
    {
      key: 'finance',
      label: 'Finance Costs',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup('Finance Costs', m, false),
        budget: budget.finance.monthly[m] || 0,
      }),
    },
    {
      key: 'depreciation',
      label: 'Depreciation & Amortization',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup('Depreciation & Amortization', m, false),
        budget: budget.depreciation.monthly[m] || 0,
      }),
    },
    {
      key: 'pbt',
      label: 'Profit Before Tax (PBT)',
      type: 'subtotal',
      isIncomeOrProfit: true,
      calc: (m) => {
        const ebA =
          monthActualGroup('Revenue from Operations', m, true) +
          monthActualGroup('Other Income', m, true) -
          monthActualGroup('Cost of Materials & Direct Expenses', m, false) -
          monthActualGroup('Employee Benefit Expenses', m, false) -
          monthActualGroup('Operating & Admin Expenses', m, false);
        const ebB =
          (budget.revenue.monthly[m] || 0) +
          (budget.otherIncome.monthly[m] || 0) -
          (budget.cogs.monthly[m] || 0) -
          (budget.employee.monthly[m] || 0) -
          (budget.opex.monthly[m] || 0);
        return {
          actual:
            ebA -
            monthActualGroup('Finance Costs', m, false) -
            monthActualGroup('Depreciation & Amortization', m, false),
          budget:
            ebB -
            (budget.finance.monthly[m] || 0) -
            (budget.depreciation.monthly[m] || 0),
        };
      },
    },
    {
      key: 'tax',
      label: 'Tax Expense',
      type: 'expense',
      isIncomeOrProfit: false,
      calc: (m) => ({
        actual: monthActualGroup('Tax Expense', m, false),
        budget: budget.tax.monthly[m] || 0,
      }),
    },
    {
      key: 'netProfit',
      label: 'Net Profit After Tax (PAT)',
      type: 'total',
      isIncomeOrProfit: true,
      calc: (m) => {
        const ebA =
          monthActualGroup('Revenue from Operations', m, true) +
          monthActualGroup('Other Income', m, true) -
          monthActualGroup('Cost of Materials & Direct Expenses', m, false) -
          monthActualGroup('Employee Benefit Expenses', m, false) -
          monthActualGroup('Operating & Admin Expenses', m, false);
        const ebB =
          (budget.revenue.monthly[m] || 0) +
          (budget.otherIncome.monthly[m] || 0) -
          (budget.cogs.monthly[m] || 0) -
          (budget.employee.monthly[m] || 0) -
          (budget.opex.monthly[m] || 0);
        return {
          actual:
            ebA -
            monthActualGroup('Finance Costs', m, false) -
            monthActualGroup('Depreciation & Amortization', m, false) -
            monthActualGroup('Tax Expense', m, false),
          budget:
            ebB -
            (budget.finance.monthly[m] || 0) -
            (budget.depreciation.monthly[m] || 0) -
            (budget.tax.monthly[m] || 0),
        };
      },
    },
  ];

  return defs.map((def) => {
    const months = {} as Record<FiscalMonth, MonthlyCellMetric>;
    let sumAct = 0;
    let sumBgt = 0;
    FISCAL_MONTHS.forEach((m) => {
      const {actual, budget: bgt} = def.calc(m);
      sumAct += actual;
      sumBgt += bgt;
      months[m] = mkCell(actual, bgt, def.isIncomeOrProfit);
    });
    return {
      key: def.key,
      label: def.label,
      type: def.type,
      months,
      fyTotal: mkCell(sumAct, sumBgt, def.isIncomeOrProfit),
    };
  });
}

export function formatMoney(
  amountInInr: number,
  mode: CurrencyMode,
  compact = false
): string {
  const isNeg = amountInInr < 0;
  const absVal = Math.abs(amountInInr);
  let formatted = '';

  if (mode === 'INR_LAKHS') {
    const lakhs = absVal / 100000;
    formatted = `₹ ${lakhs.toLocaleString('en-IN', {
      minimumFractionDigits: compact ? 1 : 2,
      maximumFractionDigits: compact ? 1 : 2,
    })} L`;
  } else if (mode === 'INR_CRORES') {
    const cr = absVal / 10000000;
    formatted = `₹ ${cr.toLocaleString('en-IN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} Cr`;
  } else if (mode === 'USD') {
    const usd = absVal / 84;
    if (compact && usd >= 1000000) {
      formatted = `$ ${(usd / 1000000).toFixed(2)}M`;
    } else if (compact && usd >= 1000) {
      formatted = `$ ${(usd / 1000).toFixed(1)}K`;
    } else {
      formatted = `$ ${usd.toLocaleString('en-US', {
        minimumFractionDigits: 0,
        maximumFractionDigits: 0,
      })}`;
    }
  } else {
    formatted = `₹ ${Math.round(absVal).toLocaleString('en-IN')}`;
  }

  return isNeg ? `(${formatted})` : formatted;
}

export function formatPlainNumber(amountInInr: number, mode: CurrencyMode): number {
  if (mode === 'INR_LAKHS') return Number((amountInInr / 100000).toFixed(2));
  if (mode === 'INR_CRORES') return Number((amountInInr / 10000000).toFixed(3));
  if (mode === 'USD') return Number((amountInInr / 84).toFixed(2));
  return Math.round(amountInInr);
}

export function convertInputToInr(val: number, mode: CurrencyMode): number {
  if (mode === 'INR_LAKHS') return Math.round(val * 100000);
  if (mode === 'INR_CRORES') return Math.round(val * 10000000);
  if (mode === 'USD') return Math.round(val * 84);
  return Math.round(val);
}

export function getCurrencyUnitLabel(mode: CurrencyMode): string {
  switch (mode) {
    case 'INR_LAKHS':
      return 'INR (₹ Lakhs)';
    case 'INR_CRORES':
      return 'INR (₹ Crores)';
    case 'USD':
      return 'USD ($)';
    default:
      return 'INR (₹ Exact)';
  }
}
