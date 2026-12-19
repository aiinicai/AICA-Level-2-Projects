export type PdfFieldKey =
  | 'revenueFromOperations'
  | 'ebitda'
  | 'profitBeforeTax'
  | 'profitAfterTax'
  | 'depreciation'
  | 'interest'
  | 'equityNetWorth'
  | 'totalBorrowings'
  | 'inventory'
  | 'tradeReceivables'
  | 'tradePayables'
  | 'cashAndBank'
  | 'operatingCashFlow';

export type PdfAmountUnit = 'rupees' | 'thousands' | 'lakhs' | 'crores' | 'millions';

export type StatementBasis = 'standalone' | 'consolidated' | 'unknown';

export type PreferredBasis = 'standalone' | 'consolidated';

export type PdfReviewStatus = 'pending' | 'approved' | 'rejected' | 'not_found';

export type PdfConfidence = 'high' | 'medium' | 'low';

export type PdfStatementTag = 'pnl' | 'balance_sheet' | 'cash_flow';

export interface PdfFieldMeta {
  key: PdfFieldKey;
  label: string;
  targetSection: 'pnl' | 'balanceSheet' | 'additional';
  targetKey: string;
  isVerificationOnly: boolean;
  mappingNote: string;
}

export interface ExtractedPdfRow {
  id: string;
  fieldKey: PdfFieldKey;
  fieldLabel: string;
  financialYear: string;
  basis: StatementBasis;
  amount: number | null; // In original unit; null means "Not Found"
  originalCurrency: string;
  originalUnit: PdfAmountUnit;
  pageNumber: number | null; // Original 1-indexed PDF page number
  sourceLabel: string;
  reviewStatus: PdfReviewStatus;
  confidence: PdfConfidence;
  isVerificationOnly: boolean;
  targetMappingNote: string;
}

export interface PdfPageInfo {
  pageNumber: number; // 1-indexed
  score: number;
  tags: PdfStatementTag[];
  basisHint: StatementBasis;
  hasText: boolean;
  preview: string;
}

export interface PdfPageScanResult {
  totalPages: number;
  isLikelyScanned: boolean;
  detectedStandalonePages: number[];
  detectedConsolidatedPages: number[];
  suggestedPages: number[];
  hasStandalone: boolean;
  hasConsolidated: boolean;
  pages: PdfPageInfo[];
}

export interface PdfBatchState {
  batchIndex: number;
  pages: number[]; // Original 1-indexed page numbers
  status: 'idle' | 'processing' | 'succeeded' | 'failed';
  errorMessage?: string;
  extractedCount?: number;
}

export interface RawGeminiPdfRow {
  fieldKey?: string | null;
  financialYear?: string | null;
  basis?: string | null;
  amount?: number | string | null;
  originalCurrency?: string | null;
  originalUnit?: string | null;
  pageNumber?: number | null;
  sourceLabel?: string | null;
  confidence?: string | null;
}

export interface PdfExtractBatchResponse {
  detectedBasis: StatementBasis;
  detectedCurrency: string;
  detectedUnit: PdfAmountUnit;
  detectedYears: string[];
  notes: string;
  rows: RawGeminiPdfRow[];
}

export interface PdfImportItem {
  rowId: string;
  fieldKey: PdfFieldKey;
  fieldLabel: string;
  financialYear: string;
  basis: StatementBasis;
  amountInRupees: number;
  originalAmount: number;
  originalCurrency: string;
  originalUnit: PdfAmountUnit;
  pageNumber: number | null;
  targetSection: 'pnl' | 'balanceSheet' | 'additional';
  targetKey: string;
  isVerificationOnly: boolean;
}

export interface PdfImportConflict {
  financialYear: string;
  fieldKey: PdfFieldKey;
  fieldLabel: string;
  existingValue: number;
  newValue: number;
  pageNumber: number | null;
}

export interface PdfImportPlan {
  items: PdfImportItem[];
  conflicts: PdfImportConflict[];
  skippedUnapprovedCount: number;
  skippedNotFoundCount: number;
  targetYears: string[];
}

export interface PdfImportSummary {
  appliedCount: number;
  skippedConflictCount: number;
  touchedYears: string[];
  overwroteExisting: boolean;
}
