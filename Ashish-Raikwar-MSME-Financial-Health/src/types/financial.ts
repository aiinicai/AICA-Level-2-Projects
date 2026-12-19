export type DisplayUnit = 'rupees' | 'lakhs' | 'crores';

export type NavSection =
  | 'overview'
  | 'workspace'
  | 'financial-data'
  | 'pdf-extractor'
  | 'banking'
  | 'reconciliation'
  | 'credit-appraisal'
  | 'ratios'
  | 'warnings'
  | 'ageing'
  | 'cashflow'
  | 'advisor'
  | 'reports'
  | 'settings';

export type WarningLevel = 'GREEN' | 'AMBER' | 'RED' | 'NA';

export type NullableNumber = number | null;

export interface CompanyProfile {
  id: string;
  name: string;
  industry: string;
  constitution: string;
  financialYear: string;
  state: string;
  description: string;
  analysisDate: string;
  isDemo?: boolean;
  updatedAt: string;
}

export interface ProfitAndLoss {
  revenueFromOperations: NullableNumber;
  otherIncome: NullableNumber;
  costOfGoodsSold: NullableNumber;
  employeeExpenses: NullableNumber;
  otherOperatingExpenses: NullableNumber;
  depreciation: NullableNumber;
  interest: NullableNumber;
  tax: NullableNumber;
  // Optional overrides/reported values imported directly; derived totals are computed automatically.
  reportedEbitda?: NullableNumber;
  reportedPbt?: NullableNumber;
  reportedPat?: NullableNumber;
}

export interface BalanceSheet {
  // Equity and Liabilities
  capitalEquity: NullableNumber;
  reserves: NullableNumber;
  longTermBorrowings: NullableNumber;
  shortTermBorrowings: NullableNumber;
  tradePayables: NullableNumber;
  otherCurrentLiabilities: NullableNumber;
  otherNonCurrentLiabilities: NullableNumber;

  // Assets
  netFixedAssets: NullableNumber;
  inventory: NullableNumber;
  tradeReceivables: NullableNumber;
  cashAndBank: NullableNumber;
  otherCurrentAssets: NullableNumber;
  otherNonCurrentAssets: NullableNumber;
  intangibleAssets: NullableNumber;
}

export interface AdditionalFinancialInfo {
  scheduledPrincipalRepayment: NullableNumber;
  operatingCashFlow: NullableNumber;
  capitalExpenditure: NullableNumber;
  openingReceivables: NullableNumber;
  openingInventory: NullableNumber;
  openingPayables: NullableNumber;
  prepaidExpenses?: NullableNumber;
}

export interface FinancialStatement {
  id: string;
  financialYear: string; // e.g., "FY 2024-25", "FY 2025-26"
  pnl: ProfitAndLoss;
  balanceSheet: BalanceSheet;
  additional: AdditionalFinancialInfo;
  notes?: string;
}

export interface DerivedPnL {
  totalIncome: NullableNumber;
  totalOperatingExpenses: NullableNumber;
  ebitda: NullableNumber;
  ebit: NullableNumber;
  pbt: NullableNumber;
  pat: NullableNumber;
  missingFields: string[];
}

export interface DerivedBalanceSheet {
  netWorth: NullableNumber;
  totalNonCurrentLiabilities: NullableNumber;
  totalCurrentLiabilities: NullableNumber;
  totalDebt: NullableNumber;
  totalOutsideLiabilities: NullableNumber;
  totalEquityAndLiabilities: NullableNumber;
  totalNonCurrentAssets: NullableNumber;
  totalCurrentAssets: NullableNumber;
  totalAssets: NullableNumber;
  difference: NullableNumber; // Equity & Liabilities - Assets
  isReconciled: boolean | null;
  missingFields: string[];
}

export type RatioCategory =
  | 'Profitability'
  | 'Liquidity'
  | 'Leverage'
  | 'Repayment Capacity'
  | 'Operating Efficiency';

export interface RatioResult {
  id: string;
  name: string;
  category: RatioCategory;
  unit: 'percent' | 'ratio' | 'days' | 'currency';
  currentValue: number | null;
  previousValue: number | null;
  change: number | null; // current - previous
  formula: string;
  inputsUsed: string;
  interpretation: string;
  status: WarningLevel;
  usesClosingApprox?: boolean;
  unavailableReason?: string;
  higherIsBetter: boolean | null;
}

export interface WarningThresholdConfig {
  revenueDeclineAmberPct: number; // e.g., 0 (decline < 0%)
  revenueDeclineRedPct: number; // e.g., -10
  ebitdaMarginDropAmberBps: number; // basis points drop YoY
  ebitdaMarginDropRedBps: number;
  currentRatioAmberMin: number;
  currentRatioRedMin: number;
  debtIncreaseAmberPct: number;
  debtIncreaseRedPct: number;
  receivableDaysAmberMax: number;
  receivableDaysRedMax: number;
  receivableDaysSpikeAmber: number;
  inventoryDaysAmberMax: number;
  inventoryDaysRedMax: number;
  inventoryDaysSpikeAmber: number;
  payableDaysAmberMax: number;
  payableDaysRedMax: number;
  interestCoverageAmberMin: number;
  interestCoverageRedMin: number;
  dscrAmberMin: number;
  dscrRedMin: number;
  cccSpikeAmberDays: number;
  cccSpikeRedDays: number;
  netWorthAmberMax: number;
}

export interface WarningSignal {
  id: string;
  ruleName: string;
  level: WarningLevel;
  riskDescription: string;
  supportingFigures: string;
  previousYearComparison: string;
  reasonForWarning: string;
  suggestedAction: string;
  thresholdUsed: string;
  category: string;
}

export interface InvoiceRecord {
  id: string;
  type: 'debtor' | 'creditor';
  counterpartyName: string;
  invoiceNumber: string;
  invoiceDate: string; // YYYY-MM-DD
  dueDate: string; // YYYY-MM-DD
  outstandingAmount: number;
}

export type AgeingBucketKey = '0-30' | '31-60' | '61-90' | '90+';

export interface AgedInvoice extends InvoiceRecord {
  ageDays: number;
  daysOverdue: number;
  isOverdue: boolean;
  bucket: AgeingBucketKey;
}

export interface CounterpartySummary {
  name: string;
  totalOutstanding: number;
  overdueAmount: number;
  invoiceCount: number;
  sharePct: number;
  maxAgeDays: number;
  priority: 'Immediate' | 'Monitor' | 'Normal';
}

export interface AgeingAnalysis {
  type: 'debtor' | 'creditor';
  asOfDate: string;
  invoices: AgedInvoice[];
  totalOutstanding: number;
  totalOverdue: number;
  overduePct: number;
  buckets: {
    key: AgeingBucketKey;
    label: string;
    amount: number;
    sharePct: number;
    count: number;
  }[];
  topCounterparties: CounterpartySummary[];
  top5ConcentrationPct: number;
  balanceSheetAmount: number | null;
  reconciliationVariance: number | null;
  isReconciled: boolean | null;
}

export interface CashFlowWeek {
  weekNumber: number; // 1..13
  weekStartDate: string; // YYYY-MM-DD
  openingCash: number;
  expectedCollections: number;
  otherInflows: number;
  supplierPayments: number;
  salaries: number;
  operatingExpenses: number;
  taxes: number;
  interest: number;
  principalRepayments: number;
  capex: number;
  otherOutflows: number;
}

export interface CalculatedCashFlowWeek extends CashFlowWeek {
  totalInflows: number;
  totalOutflows: number;
  netCashFlow: number;
  closingCash: number;
  isDeficit: boolean;
}

export type ScenarioId = 'base' | 'optimistic' | 'downside';

export interface ScenarioAdjustments {
  collectionDelayWeeks: number; // 0 to 4
  collectionShortfallPct: number; // -20 to +40 (% reduction in collections; negative = uplift)
  expenseIncreasePct: number; // -15 to +40 (% change in operating + salary expenses)
  supplierPaymentTimingWeeks: number; // -2 to +2 (negative = pay earlier, positive = defer)
}

export interface CashFlowSummary {
  scenarioId: ScenarioId;
  scenarioLabel: string;
  weeks: CalculatedCashFlowWeek[];
  minimumCashBalance: number;
  minimumCashWeek: number;
  firstDeficitWeek: number | null;
  maximumFundingGap: number;
  totalCollections: number;
  totalInflows: number;
  totalPayments: number;
  endingCash: number;
}

export interface AdvisorNarrative {
  generatedAt: string;
  source: 'gemini' | 'rule-based';
  modelLabel: string;
  financialYear: string;
  executiveSummary: string;
  keyStrengths: string[];
  financialWeaknesses: string[];
  liquidityConcerns: string[];
  workingCapitalIssues: string[];
  repaymentCapacity: string[];
  immediateActions: string[];
  mediumTermActions: string[];
  additionalInfoRequired: string[];
}

export interface CompanyWorkspace {
  profile: CompanyProfile;
  statements: FinancialStatement[]; // Sorted ascending by financialYear
  receivables: InvoiceRecord[];
  payables: InvoiceRecord[];
  cashFlowBaseline: CashFlowWeek[];
  thresholds: WarningThresholdConfig;
  lastAdvisorNarrative?: AdvisorNarrative;
  banking?: import('./banking').BankingWorkspaceData;
  reconciliationDrafts?: Record<string, import('./reconciliation').ReconciliationPeriodDraft>;
  creditAppraisals?: import('./reconciliation').CreditAppraisalReport[];
}

export interface WorkspaceStore {
  version: number;
  activeCompanyId: string;
  activeFinancialYear: string;
  displayUnit: DisplayUnit;
  companies: CompanyWorkspace[];
}
