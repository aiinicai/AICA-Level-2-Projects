import { WarningLevel } from './financial';

export type BankAccountType = 'Current' | 'CC' | 'OD' | 'Savings';

export type BankTransactionCategory =
  | 'Customer Receipts'
  | 'Supplier Payments'
  | 'Salary'
  | 'Rent'
  | 'Electricity'
  | 'GST'
  | 'Income Tax'
  | 'Loan Disbursement'
  | 'EMI'
  | 'Interest'
  | 'Bank Charges'
  | 'Cash Deposit'
  | 'Cash Withdrawal'
  | 'Own Account Transfer'
  | 'Related Party Transfer'
  | 'Investment'
  | 'Other'
  | 'Unclassified';

export const BANK_TRANSACTION_CATEGORIES: BankTransactionCategory[] = [
  'Customer Receipts',
  'Supplier Payments',
  'Salary',
  'Rent',
  'Electricity',
  'GST',
  'Income Tax',
  'Loan Disbursement',
  'EMI',
  'Interest',
  'Bank Charges',
  'Cash Deposit',
  'Cash Withdrawal',
  'Own Account Transfer',
  'Related Party Transfer',
  'Investment',
  'Other',
  'Unclassified',
];

export type ClassificationConfidence = 'high' | 'medium' | 'low';

export type ClassificationSource = 'rule' | 'manual' | 'ai';

export interface BankAccount {
  id: string;
  bankName: string;
  branchName?: string;
  accountType: BankAccountType;
  accountNumberMasked: string; // Always masked for display/storage hygiene, e.g., "XXXX XXXX 4821"
  accountLast4: string;
  statementFrom: string; // YYYY-MM-DD
  statementTo: string; // YYYY-MM-DD
  sanctionedLimit: number | null; // Applicable to CC / OD only
  drawingPower: number | null; // Effective drawing power if provided
  openingBalanceDeclared: number | null; // Opening balance prior to first txn if supplied
  closingBalanceDeclared: number | null; // Closing balance stated on statement header/footer if supplied
  notes?: string;
  createdAt: string;
  updatedAt: string;
}

export interface BankTransaction {
  id: string;
  accountId: string;
  transactionDate: string; // YYYY-MM-DD
  valueDate: string | null; // YYYY-MM-DD
  narration: string;
  debit: number | null; // Positive INR amount or null if credit / blank
  credit: number | null; // Positive INR amount or null if debit / blank
  closingBalance: number | null; // Negative indicates OD/CC utilisation (debit balance)
  referenceNumber: string;
  category: BankTransactionCategory;
  confidence: ClassificationConfidence;
  classificationSource: ClassificationSource;
  classificationReason: string;
  isOwnAccountTransfer: boolean;
  isSuspectedEmiReturn: boolean;
  isReturnOrBounce: boolean;
  isPenalCharge: boolean;
  needsReview: boolean;
  importSource: 'csv' | 'excel' | 'pdf-ocr' | 'manual' | 'demo';
  notes?: string;
}

export interface BankingThresholdConfig {
  receiptDeclineAmberPct: number; // % drop comparing second half vs first half of period
  receiptDeclineRedPct: number;
  emiReturnAmberCount: number; // >= count
  emiReturnRedCount: number;
  lowBalanceAmberAmount: number; // INR
  lowBalanceRedAmount: number;
  ccUtilisationAmberPct: number; // % of effective limit
  ccUtilisationRedPct: number;
  ccNearLimitPct: number; // % threshold defining "close to limit"
  ccOverdrawnDaysAmber: number;
  ccOverdrawnDaysRed: number;
  cashDepositShareAmberPct: number; // % of total external credits
  cashDepositShareRedPct: number;
  bankChargesAmberCount: number;
  bankChargesRedCount: number;
  receiptVolatilityAmberCv: number; // Coefficient of variation %
  receiptVolatilityRedCv: number;
  largeTransferMultiplier: number; // Multiple of avg txn size flagged for review
}

export type BankingFilterMode = 'all' | 'monthly' | 'quarterly' | 'custom';

export interface BankingDateFilter {
  mode: BankingFilterMode;
  selectedMonth?: string; // YYYY-MM
  selectedQuarter?: string; // YYYY-Q1 .. Q4
  customFrom?: string; // YYYY-MM-DD
  customTo?: string; // YYYY-MM-DD
}

export interface BankMonthlySummary {
  monthKey: string; // YYYY-MM
  label: string; // e.g., "Apr 2025"
  totalCredits: number;
  totalDebits: number;
  externalCredits: number;
  externalDebits: number;
  customerReceipts: number;
  supplierPayments: number;
  emiPayments: number;
  returnCount: number;
  interestDebits: number;
  bankCharges: number;
  openingBalance: number | null;
  closingBalance: number | null;
  averageClosingBalance: number | null;
  lowestBalance: number | null;
  highestBalance: number | null;
  transactionCount: number;
}

export interface BankEmiConductSummary {
  identifiedEmiCount: number;
  identifiedEmiAmount: number;
  nachDebitCount: number;
  suspectedReturnCount: number;
  emiReturnCount: number;
  chequeReturnCount: number;
  ecsReturnCount: number;
  penalChargeCount: number;
  penalChargeAmount: number;
  repeatedFailures: boolean;
  uncertainReviewCount: number;
  returnEntries: BankTransaction[];
  emiEntries: BankTransaction[];
  penalEntries: BankTransaction[];
  monthlyRepaymentTrend: Array<{
    monthKey: string;
    label: string;
    emiPaid: number;
    emiCount: number;
    returnCount: number;
    penalAmount: number;
  }>;
}

export interface BankCcOdAccountAnalysis {
  accountId: string;
  bankName: string;
  accountNumberMasked: string;
  accountType: BankAccountType;
  available: boolean;
  unavailableReason?: string;
  sanctionedLimit: number | null;
  drawingPower: number | null;
  effectiveLimit: number | null;
  observedDays: number;
  averageUtilisedBalance: number | null;
  peakUtilisedBalance: number | null;
  averageUtilisationPct: number | null;
  peakUtilisationPct: number | null;
  daysAboveEffectiveLimit: number;
  daysCloseToLimit: number;
  interestDebits: number;
  creditTurnover: number;
  dailySeries: Array<{
    date: string;
    balance: number;
    utilised: number;
    utilisationPct: number;
    effectiveLimit: number;
  }>;
}

export interface BankWarningSignal {
  id: string;
  ruleName: string;
  level: WarningLevel;
  observation: string;
  supportingEvidence: string;
  relevantPeriod: string;
  thresholdUsed: string;
  possibleExplanation: string;
  suggestedVerification: string;
  category: string;
}

export interface FinancialBankReconciliationBridge {
  financialYear: string;
  reportedRevenue: number | null;
  identifiedCustomerReceipts: number;
  totalExternalCredits: number;
  ownAccountTransfersExcluded: number;
  openingReceivables: number | null;
  closingReceivables: number | null;
  receivablesMovement: number | null; // Closing - Opening
  expectedCashFromSalesExGst: number | null; // Revenue - Receivables Movement
  receiptsVsExpectedGap: number | null; // Customer Receipts - Expected Cash (Ex-GST)
  reportedBorrowings: number | null;
  previousBorrowings: number | null;
  netBorrowingsChange: number | null;
  identifiedLoanDisbursements: number;
  identifiedEmiPrincipalInterest: number;
  reportedInterest: number | null;
  identifiedInterestDebits: number;
  interestDifference: number | null; // Identified Bank Interest - Reported P&L Interest
  gstPaidInBank: number;
  cashSalesDepositsNote: number;
  unclassifiedCredits: number;
  unclassifiedDebits: number;
  accountCoverageNote: string;
  explanationsRequired: string[];
}

export interface BankingOverviewMetrics {
  accountCount: number;
  transactionCount: number;
  dateFrom: string | null;
  dateTo: string | null;
  totalCredits: number; // All credits incl. own-account transfers
  totalDebits: number;
  externalCredits: number; // Excludes identified own-account transfers
  externalDebits: number;
  ownAccountTransfersExcluded: number;
  netCashMovement: number;
  openingBalance: number | null;
  closingBalance: number | null;
  averageMonthlyBalance: number | null;
  averageDailyClosingBalance: number | null;
  dailyBalanceAvailable: boolean;
  dailyBalanceNote: string;
  lowestBalance: number | null;
  highestBalance: number | null;
  identifiedBusinessReceipts: number;
  identifiedSupplierPayments: number;
  identifiedEmiPayments: number;
  identifiedInterestDebits: number;
  unclassifiedCount: number;
  unclassifiedAmount: number;
  reviewRequiredCount: number;
  categoryBreakdown: Array<{
    category: BankTransactionCategory;
    credits: number;
    debits: number;
    count: number;
  }>;
  monthlySummaries: BankMonthlySummary[];
  balanceTrend: Array<{
    date: string;
    balance: number;
    label: string;
  }>;
}

export interface BankingAppraisalSummary {
  generatedAt: string;
  source: 'rule-based' | 'gemini';
  modelLabel: string;
  periodLabel: string;
  bankingRelationship: string;
  statementCoverage: string;
  receiptTrends: string;
  repaymentConduct: string;
  liquidityPosition: string;
  ccOdConduct: string;
  keyStrengths: string[];
  keyConcerns: string[];
  informationRequired: string[];
  recommendedVerification: string[];
}

export interface BankingWorkspaceData {
  accounts: BankAccount[];
  transactions: BankTransaction[];
  thresholds: BankingThresholdConfig;
  lastAppraisalSummary?: BankingAppraisalSummary;
}
