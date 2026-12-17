export const TRANSACTION_CATEGORIES = [
  'Sales Receipts',
  'Purchase Payments',
  'Salary Payments',
  'EMI & Loan Repayments',
  'Interest Payments',
  'Bank Charges',
  'Cash Withdrawals',
  'Fund Transfers',
  'GST & Tax Payments',
  'Other Income & Expenses',
] as const;

export type TransactionCategory = (typeof TRANSACTION_CATEGORIES)[number];

export type SubscriptionPlanId = 'starter' | 'business' | 'professional';

export interface SubscriptionPlan {
  id: SubscriptionPlanId;
  name: string;
  priceMonthlyInr: number;
  audience: string;
  maxBankAccounts: number | null;
  maxMonthlyStatements: number | null;
  maxMonthlyAiQueries: number | null;
  features: string[];
}

export const SUBSCRIPTION_PLANS: SubscriptionPlan[] = [
  {
    id: 'starter',
    name: 'Starter',
    priceMonthlyInr: 299,
    audience: 'For individual proprietors & freelancers',
    maxBankAccounts: 2,
    maxMonthlyStatements: 5,
    maxMonthlyAiQueries: 50,
    features: [
      'Up to 2 linked bank accounts',
      '5 statement uploads per month (PDF, Excel, CSV)',
      '50 AI Financial Assistant queries/month',
      'Automated transaction categorization & anomaly flags',
      'PDF & Excel categorisation report exports',
    ],
  },
  {
    id: 'business',
    name: 'Business',
    priceMonthlyInr: 799,
    audience: 'For growing MSMEs & finance teams',
    maxBankAccounts: 10,
    maxMonthlyStatements: 30,
    maxMonthlyAiQueries: 300,
    features: [
      'Up to 10 bank accounts across entities',
      '30 statement uploads per month',
      '300 bilingual AI Assistant queries/month',
      'Automated Bank Reconciliation & BRS generator',
      'Tally-compatible Excel export & GST transaction tagging',
    ],
  },
  {
    id: 'professional',
    name: 'Professional',
    priceMonthlyInr: 1499,
    audience: 'For Chartered Accountants & audit firms',
    maxBankAccounts: null,
    maxMonthlyStatements: 150,
    maxMonthlyAiQueries: null,
    features: [
      'Unlimited client bank accounts with strict isolation',
      '150 statement uploads per month',
      'Unlimited bilingual AI Financial Assistant queries',
      'Full forensic audit trail, custom retention & rule memory',
      'All PDF, Excel, BRS & Tally audit packs',
    ],
  },
];

export interface BankAccount {
  id: number;
  userId?: number;
  accountName: string;
  bankName: string;
  accountNumberMasked: string;
  accountType: string;
  ifscCode: string;
  currency: string;
  createdAt?: string;
}

export interface StatementRecord {
  id: number;
  userId?: number;
  bankAccountId: number;
  fileName: string;
  fileType: string;
  bankFormat: string;
  periodStart: string;
  periodEnd: string;
  openingBalance: number;
  closingBalance: number;
  totalCredits: number;
  totalDebits: number;
  transactionCount: number;
  isDemo: boolean;
  status: string;
  uploadedAt?: string;
}

export interface ExtractedTransaction {
  id?: number;
  statementId?: number;
  bankAccountId?: number;
  txDate: string;
  description: string;
  referenceNo: string;
  debit: number;
  credit: number;
  balance: number;
  category: TransactionCategory | string;
  counterparty: string;
  isGstRelated: boolean;
  gstType?: string;
  confidence?: number;
  isReviewed?: boolean;
}

export interface CategorizationRule {
  id: number;
  keyword: string;
  category: string;
  counterparty: string;
  isGstRelated: boolean;
}

export interface DetectiveAlert {
  id: number;
  statementId: number;
  alertType: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  reason: string;
  evidenceDetails: string;
  transactionIds: string;
  totalAmount: number;
  status: 'open' | 'dismissed' | 'verified';
  createdAt?: string;
}

export interface LedgerEntry {
  txDate: string;
  particulars: string;
  voucherNo: string;
  debit: number;
  credit: number;
}

export interface ReconciliationSummary {
  ledgerFileName: string;
  statementId: number;
  bankClosingBalance: number;
  ledgerClosingBalance: number;
  matched: Array<{
    bankTx: ExtractedTransaction;
    ledgerTx: LedgerEntry;
    matchType: 'exact' | 'date_diff';
    dayDiff: number;
  }>;
  discrepancies: Array<{
    bankTx: ExtractedTransaction;
    ledgerTx: LedgerEntry;
    reason: string;
    amountDiff: number;
    dayDiff: number;
  }>;
  unmatchedBank: ExtractedTransaction[];
  unmatchedLedger: LedgerEntry[];
  duplicateCandidates: Array<{
    source: 'bank' | 'ledger';
    amount: number;
    date: string;
    description: string;
    count: number;
  }>;
  brsStatement: {
    balanceAsPerBank: number;
    addUncreditedDeposits: number;
    lessUnpresentedPayments: number;
    addBankDebitsNotInBooks: number;
    lessBankCreditsNotInBooks: number;
    adjustedBalance: number;
  };
}

export interface AuditLogRecord {
  id: number;
  action: string;
  resourceType: string;
  resourceId: string;
  details: string;
  createdAt: string;
}

export interface UserProfile {
  id: number;
  uid: string;
  email: string;
  displayName: string;
  plan: SubscriptionPlanId;
  retentionDays: number;
  monthlyUploadsUsed: number;
  monthlyAiQueriesUsed: number;
}
