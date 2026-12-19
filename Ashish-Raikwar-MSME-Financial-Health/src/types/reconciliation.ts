import { WarningLevel } from './financial';

export type ReconciliationStatus =
  | 'Reconciled'
  | 'Partially Reconciled'
  | 'Review Required'
  | 'Insufficient Data';

export type ReviewDecisionStatus = 'Pending' | 'Verified';

export type ReconciliationSectionKey =
  | 'sales'
  | 'purchases'
  | 'borrowings'
  | 'interest'
  | 'conduct';

export const EXPLANATION_CATEGORIES = [
  'GST Timing / Component',
  'Credit Terms / Cut-off',
  'Cash Sales',
  'Customer Advance',
  'Credit Note / Write-off',
  'Missing Bank Account',
  'Loan / Non-Business Exclusion',
  'Accrued / Capitalised Interest',
  'Non-Bank Interest',
  'Inventory / Direct Cost Adjustment',
  'Data Classification',
  'Other',
] as const;

export type ExplanationCategory = (typeof EXPLANATION_CATEGORIES)[number];

export interface ReconciliationAdjustmentItem {
  id: string;
  section: 'sales' | 'purchases' | 'borrowings' | 'interest';
  label: string;
  amount: number; // Always positive INR; direction controls sign
  direction: 'add' | 'subtract';
  remark: string;
  evidenceRef: string;
  createdAt: string;
}

export interface ReconciliationReviewItem {
  itemKey: string; // e.g., "sales-unexplained", "borrowings-gap", "interest-gap"
  section: ReconciliationSectionKey;
  title: string;
  differenceAmount: number | null;
  explanationCategory: ExplanationCategory;
  remarks: string;
  supportingReference: string;
  status: ReviewDecisionStatus;
  updatedAt: string;
}

export interface ReconciliationManualInputs {
  cashSales: number | null;
  gstRatePct: number | null; // Never silently assumed; null means GST not applied/entered
  gstInCollectionsAmount: number | null; // Explicit GST override if known
  customerAdvancesMovement: number | null; // Closing - Opening customer advances
  creditNotesAndWriteOffs: number | null;
  declaredPurchases: number | null; // Actual purchases if known (prevents equating COGS directly)
  purchasesGstAdjustment: number | null;
  openingInterestPayable: number | null;
  closingInterestPayable: number | null;
  // Optional Borrowing split overrides (INR)
  termLoanOpening: number | null;
  termLoanClosing: number | null;
  ccOdOpening: number | null;
  ccOdClosing: number | null;
  otherBorrowingOpening: number | null;
  otherBorrowingClosing: number | null;
  identifiedPrincipalRepaymentsOverride: number | null;
  // Capitalised / non-bank interest adjustments
  capitalisedInterest: number | null;
  nonBankInterest: number | null;
}

export interface ReconciliationPeriodDraft {
  draftKey: string; // `${financialYear}::${accountId}::${periodKey}`
  financialYear: string;
  accountId: string;
  periodKey: string;
  inputs: ReconciliationManualInputs;
  adjustments: ReconciliationAdjustmentItem[];
  reviews: Record<string, ReconciliationReviewItem>;
  updatedAt: string;
}

export interface ReconciliationLineRow {
  label: string;
  amount: number | null;
  source: string;
  note?: string;
  highlight?: boolean;
  drilldownCategory?: 'receipts' | 'excluded-credits' | 'supplier-payments' | 'loan-disbursements' | 'emi' | 'interest' | 'gst' | 'cash-deposits' | 'unclassified';
}

export interface ReconciliationBridgeResult {
  status: ReconciliationStatus;
  statusNote: string;
  rows: ReconciliationLineRow[];
  expectedAmount: number | null;
  observedBankAmount: number | null;
  explainedDifference: number;
  unexplainedDifference: number | null;
  missingInformation: string[];
}

export interface ConductCrossObservation {
  id: string;
  title: string;
  level: WarningLevel;
  observation: string;
  supportingFigures: string;
  verificationRequired: string;
}

export interface ReconciliationDatasetResult {
  financialYear: string;
  periodLabel: string;
  accountScopeLabel: string;
  coveredMonths: number;
  isFullYearCoverage: boolean;
  coverageLimitations: string[];
  excludedCreditsBreakdown: {
    loanDisbursements: number;
    ownAccountTransfers: number;
    capitalIntroductions: number;
    investmentRedemptions: number;
    otherNonBusinessCredits: number;
    totalExcluded: number;
  };
  salesBridge: ReconciliationBridgeResult;
  purchasesBridge: ReconciliationBridgeResult;
  borrowingsBridge: ReconciliationBridgeResult & {
    splitBreakdown: Array<{
      label: string;
      opening: number | null;
      closing: number | null;
      change: number | null;
    }>;
  };
  interestBridge: ReconciliationBridgeResult;
  crossObservations: ConductCrossObservation[];
  kpis: {
    salesStatus: ReconciliationStatus;
    collectionStatus: ReconciliationStatus;
    borrowingStatus: ReconciliationStatus;
    interestStatus: ReconciliationStatus;
    totalUnexplainedAbs: number | null;
    outstandingVerificationCount: number;
  };
  defaultReviewItems: Array<{
    itemKey: string;
    section: ReconciliationSectionKey;
    title: string;
    differenceAmount: number | null;
    defaultReason: string;
  }>;
}

export type CreditRecommendationOutcome =
  | 'Further Review Required'
  | 'Information Incomplete'
  | 'Concerns Identified'
  | 'Financial Position Appears Stable';

export type CreditAppraisalSectionKey =
  | 'executiveView'
  | 'businessProfile'
  | 'financialPerformance'
  | 'bankingConduct'
  | 'reconciliationSummary'
  | 'keyStrengths'
  | 'keyRisks'
  | 'repaymentCapacity'
  | 'workingCapitalAssessment'
  | 'informationRequired'
  | 'suggestedCreditConditions'
  | 'recommendation'
  | 'assumptionsAndLimitations';

export interface CreditAppraisalRiskItem {
  id: string;
  observation: string;
  supportingFigures: string;
  relevantPeriod: string;
  riskImplication: string;
  verificationRequired: string;
  suggestedMitigation: string;
  level: WarningLevel;
}

export interface CreditAppraisalReport {
  id: string;
  version: number;
  companyId: string;
  financialYear: string;
  bankingPeriodLabel: string;
  accountScopeLabel: string;
  generatedAt: string;
  updatedAt: string;
  source: 'rule-based' | 'gemini';
  modelLabel: string;
  reviewStatus: 'Draft' | 'Reviewed';
  analystName: string;
  // Section A–M content
  executiveView: string;
  businessProfile: string;
  financialPerformance: string;
  bankingConduct: string;
  reconciliationSummary: string;
  keyStrengths: string[];
  keyRisks: CreditAppraisalRiskItem[];
  repaymentCapacity: string;
  workingCapitalAssessment: string;
  informationRequired: string[];
  suggestedCreditConditions: string[];
  preliminaryOutcome: CreditRecommendationOutcome;
  analystFinalRecommendation: string;
  assumptionsAndLimitations: string[];
  analystRemarks: string;
  editedSections: CreditAppraisalSectionKey[];
  // Frozen snapshot metrics for consistent PDF/print display
  snapshot: {
    revenue: number | null;
    prevRevenue: number | null;
    ebitda: number | null;
    pat: number | null;
    netWorth: number | null;
    totalDebt: number | null;
    currentRatio: number | null;
    debtEquity: number | null;
    dscr: number | null;
    interestCoverage: number | null;
    cccDays: number | null;
    externalCredits: number;
    customerReceipts: number;
    avgMonthlyBalance: number | null;
    emiReturnCount: number;
    peakCcUtilPct: number | null;
    salesUnexplained: number | null;
    borrowingUnexplained: number | null;
    interestUnexplained: number | null;
    reconciliationSalesStatus: ReconciliationStatus;
    reconciliationBorrowingStatus: ReconciliationStatus;
    reconciliationInterestStatus: ReconciliationStatus;
    baseEndingCash: number;
    downsideFirstDeficitWeek: number | null;
  };
}
