export const FISCAL_MONTHS = [
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
  'Jan',
  'Feb',
  'Mar',
] as const;

export type FiscalMonth = (typeof FISCAL_MONTHS)[number];

export type AccountGroup =
  // P&L Income
  | 'Revenue from Operations'
  | 'Other Income'
  // P&L Expenses
  | 'Cost of Materials & Direct Expenses'
  | 'Employee Benefit Expenses'
  | 'Operating & Admin Expenses'
  | 'Finance Costs'
  | 'Depreciation & Amortization'
  | 'Tax Expense'
  // Balance Sheet - Equity & Liabilities
  | 'Share Capital'
  | 'Reserves & Surplus'
  | 'Long-Term Borrowings'
  | 'Short-Term Borrowings'
  | 'Trade Payables'
  | 'Other Current Liabilities'
  // Balance Sheet - Assets
  | 'Property, Plant & Equipment'
  | 'Intangible Assets & CWIP'
  | 'Non-Current Investments'
  | 'Inventories'
  | 'Trade Receivables'
  | 'Cash & Cash Equivalents'
  | 'Other Current Assets';

export const ACCOUNT_GROUPS: AccountGroup[] = [
  'Revenue from Operations',
  'Other Income',
  'Cost of Materials & Direct Expenses',
  'Employee Benefit Expenses',
  'Operating & Admin Expenses',
  'Finance Costs',
  'Depreciation & Amortization',
  'Tax Expense',
  'Share Capital',
  'Reserves & Surplus',
  'Long-Term Borrowings',
  'Short-Term Borrowings',
  'Trade Payables',
  'Other Current Liabilities',
  'Property, Plant & Equipment',
  'Intangible Assets & CWIP',
  'Non-Current Investments',
  'Inventories',
  'Trade Receivables',
  'Cash & Cash Equivalents',
  'Other Current Assets',
];

export type PnLCategoryKey =
  | 'revenue'
  | 'otherIncome'
  | 'cogs'
  | 'employee'
  | 'opex'
  | 'finance'
  | 'depreciation'
  | 'tax';

export interface TrialBalanceRow {
  id: string;
  code: string;
  ledgerName: string;
  group: AccountGroup;
  debit: number; // Stored in INR exact rupees
  credit: number; // Stored in INR exact rupees
  monthlyActuals?: Record<FiscalMonth, number>; // Signed positive amounts in INR for P&L heads
}

export interface BudgetPnLLine {
  key: PnLCategoryKey;
  label: string;
  type: 'income' | 'expense';
  group: AccountGroup;
  monthly: Record<FiscalMonth, number>; // Positive amounts in INR
}

export type BudgetPnLMap = Record<PnLCategoryKey, BudgetPnLLine>;

export type VarianceStatus = 'Favorable' | 'Unfavorable' | 'On Target';

export interface PnLRowResult {
  key: string;
  label: string;
  type: 'income' | 'expense' | 'subtotal' | 'total';
  actual: number;
  budget: number;
  variance: number; // Favorable is positive for income/profit, and positive when actual expense < budget expense
  variancePct: number;
  status: VarianceStatus;
  pctOfRevenue: number;
  editableKey?: PnLCategoryKey;
}

export interface BalanceSheetLine {
  label: string;
  group: AccountGroup | 'Net Profit (Current Period)';
  amount: number;
  pctOfTotal: number;
}

export interface BalanceSheetSection {
  title: string;
  items: BalanceSheetLine[];
  total: number;
}

export interface BalanceSheetResult {
  equityAndLiabilities: {
    shareholdersFunds: BalanceSheetSection;
    nonCurrentLiabilities: BalanceSheetSection;
    currentLiabilities: BalanceSheetSection;
    total: number;
  };
  assets: {
    nonCurrentAssets: BalanceSheetSection;
    currentAssets: BalanceSheetSection;
    total: number;
  };
  isBalanced: boolean;
  difference: number;
}

export interface MonthlyTrendPoint {
  month: FiscalMonth;
  revenueActual: number;
  revenueBudget: number;
  cogsActual: number;
  cogsBudget: number;
  grossProfitActual: number;
  grossProfitBudget: number;
  opexActual: number;
  opexBudget: number;
  ebitdaActual: number;
  ebitdaBudget: number;
  patActual: number;
  patBudget: number;
  revenueVariance: number;
  revenueVariancePct: number;
  ebitdaVariance: number;
  ebitdaVariancePct: number;
  patVariance: number;
  patVariancePct: number;
}

export interface FinancialRatios {
  grossMarginPct: number;
  ebitdaMarginPct: number;
  netProfitMarginPct: number;
  currentRatio: number;
  quickRatio: number;
  debtToEquity: number;
  returnOnEquityPct: number;
  workingCapital: number;
}

export type CurrencyMode = 'INR_LAKHS' | 'INR_CRORES' | 'INR_EXACT' | 'USD';

export interface CapstoneProfile {
  studentName: string;
  icaiRegNo: string;
  batchName: string;
  companyName: string;
  financialYear: string;
  facultyMentor: string;
  githubRepoUrl: string;
}

export interface MonthlyCellMetric {
  actual: number;
  budget: number;
  variance: number;
  variancePct: number;
  status: VarianceStatus;
}

export interface MonthlyPnLMatrixRow {
  key: string;
  label: string;
  type: 'income' | 'expense' | 'subtotal' | 'total';
  months: Record<FiscalMonth, MonthlyCellMetric>;
  fyTotal: MonthlyCellMetric;
}

export type NavTab =
  | 'overview'
  | 'trial-balance'
  | 'pnl'
  | 'balance-sheet'
  | 'budget-editor'
  | 'monthly-trends'
  | 'monthly-mis'
  | 'capstone-kit';
