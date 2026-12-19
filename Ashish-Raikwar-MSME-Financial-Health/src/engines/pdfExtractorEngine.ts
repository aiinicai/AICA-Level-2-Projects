import { PDFDocument } from 'pdf-lib';
import { FinancialStatement, NullableNumber } from '../types/financial';
import {
  ExtractedPdfRow,
  PdfAmountUnit,
  PdfConfidence,
  PdfFieldKey,
  PdfFieldMeta,
  PdfImportConflict,
  PdfImportItem,
  PdfImportPlan,
  PdfPageInfo,
  PdfPageScanResult,
  PdfStatementTag,
  PreferredBasis,
  RawGeminiPdfRow,
  StatementBasis,
} from '../types/pdfExtractor';
import { applyAutoOpeningBalances } from './validationEngine';
import { parseStrictNumber, sanitizeText } from '../utils/formatters';

export const PDF_MAX_PAGES_PER_BATCH = 6;
export const PDF_MAX_BATCH_BYTES = 9.5 * 1024 * 1024; // Safety margin beneath 10 MB binary limit

/**
 * Exact 13-field allowlist requested for Basic Financial PDF Extractor.
 * Any field returned outside this list is discarded.
 */
export const PDF_EXTRACTOR_FIELDS: PdfFieldMeta[] = [
  {
    key: 'revenueFromOperations',
    label: 'Revenue from Operations',
    targetSection: 'pnl',
    targetKey: 'revenueFromOperations',
    isVerificationOnly: false,
    mappingNote: 'Maps to P&L → Revenue from Operations',
  },
  {
    key: 'ebitda',
    label: 'EBITDA (if explicitly reported)',
    targetSection: 'pnl',
    targetKey: 'reportedEbitda',
    isVerificationOnly: true,
    mappingNote: 'Saved as reported EBITDA reference (derived P&L formulas untouched)',
  },
  {
    key: 'profitBeforeTax',
    label: 'Profit Before Tax',
    targetSection: 'pnl',
    targetKey: 'reportedPbt',
    isVerificationOnly: true,
    mappingNote: 'Saved as reported PBT reference (derived P&L formulas untouched)',
  },
  {
    key: 'profitAfterTax',
    label: 'Profit After Tax',
    targetSection: 'pnl',
    targetKey: 'reportedPat',
    isVerificationOnly: true,
    mappingNote: 'Saved as reported PAT reference (derived P&L formulas untouched)',
  },
  {
    key: 'depreciation',
    label: 'Depreciation',
    targetSection: 'pnl',
    targetKey: 'depreciation',
    isVerificationOnly: false,
    mappingNote: 'Maps to P&L → Depreciation',
  },
  {
    key: 'interest',
    label: 'Interest Expense',
    targetSection: 'pnl',
    targetKey: 'interest',
    isVerificationOnly: false,
    mappingNote: 'Maps to P&L → Interest Expense',
  },
  {
    key: 'equityNetWorth',
    label: 'Equity / Net Worth',
    targetSection: 'balanceSheet',
    targetKey: 'capitalEquity',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Capital / Equity (existing Reserves untouched)',
  },
  {
    key: 'totalBorrowings',
    label: 'Total Borrowings',
    targetSection: 'balanceSheet',
    targetKey: 'longTermBorrowings',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Long-Term Borrowings (existing ST split untouched)',
  },
  {
    key: 'inventory',
    label: 'Inventory',
    targetSection: 'balanceSheet',
    targetKey: 'inventory',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Inventory',
  },
  {
    key: 'tradeReceivables',
    label: 'Trade Receivables',
    targetSection: 'balanceSheet',
    targetKey: 'tradeReceivables',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Trade Receivables',
  },
  {
    key: 'tradePayables',
    label: 'Trade Payables',
    targetSection: 'balanceSheet',
    targetKey: 'tradePayables',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Trade Payables',
  },
  {
    key: 'cashAndBank',
    label: 'Cash and Bank Balance',
    targetSection: 'balanceSheet',
    targetKey: 'cashAndBank',
    isVerificationOnly: false,
    mappingNote: 'Maps to Balance Sheet → Cash and Bank',
  },
  {
    key: 'operatingCashFlow',
    label: 'Operating Cash Flow',
    targetSection: 'additional',
    targetKey: 'operatingCashFlow',
    isVerificationOnly: false,
    mappingNote: 'Maps to Additional Info → Operating Cash Flow',
  },
];

export const PDF_FIELD_MAP: Record<PdfFieldKey, PdfFieldMeta> = Object.fromEntries(
  PDF_EXTRACTOR_FIELDS.map((f) => [f.key, f])
) as Record<PdfFieldKey, PdfFieldMeta>;

export const PDF_FIELD_KEYS: PdfFieldKey[] = PDF_EXTRACTOR_FIELDS.map((f) => f.key);

export const PDF_UNIT_MULTIPLIER: Record<PdfAmountUnit, number> = {
  rupees: 1,
  thousands: 1_000,
  lakhs: 100_000,
  crores: 10_000_000,
  millions: 1_000_000,
};

export const PDF_UNIT_LABEL: Record<PdfAmountUnit, string> = {
  rupees: 'Rupees',
  thousands: 'Thousands',
  lakhs: 'Lakhs',
  crores: 'Crores',
  millions: 'Millions',
};

export const PDF_UNIT_OPTIONS: PdfAmountUnit[] = [
  'rupees',
  'thousands',
  'lakhs',
  'crores',
  'millions',
];

export function convertToRupees(
  amount: number | null | undefined,
  unit: PdfAmountUnit
): number | null {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) {
    return null;
  }
  return Math.round(amount * PDF_UNIT_MULTIPLIER[unit]);
}

export function normalizePdfUnit(raw: string | null | undefined): PdfAmountUnit {
  const s = sanitizeText(raw ?? '', 40).toLowerCase();
  if (!s) return 'rupees';
  if (s.includes('crore') || /\bcr\b/.test(s) || s === 'crs') return 'crores';
  if (s.includes('lakh') || s.includes('lac')) return 'lakhs';
  if (s.includes('million') || /\bmn\b/.test(s) || /\bmil\b/.test(s)) return 'millions';
  if (s.includes('thousand') || s.includes("'000") || s.includes('000')) return 'thousands';
  return 'rupees';
}

export function normalizeStatementBasis(raw: string | null | undefined): StatementBasis {
  const s = sanitizeText(raw ?? '', 40).toLowerCase();
  if (s.includes('consol')) return 'consolidated';
  if (s.includes('stand')) return 'standalone';
  return 'unknown';
}

export function normalizePdfConfidence(raw: string | null | undefined): PdfConfidence {
  const s = sanitizeText(raw ?? '', 20).toLowerCase();
  if (s === 'high') return 'high';
  if (s === 'medium') return 'medium';
  return 'low';
}

/**
 * Normalize Indian/annual-report FY labels into consistent "FY YYYY-YY" strings where possible.
 */
export function normalizePdfFinancialYear(raw: string | null | undefined): string {
  const text = sanitizeText(raw ?? '', 40);
  if (!text) return 'Unspecified FY';

  // Already "FY 2024-25" or "2024-25" or "2024-2025"
  const rangeMatch = /(?:fy\s*)?(20\d{2})\s*[-–/]\s*(20\d{2}|\d{2})/i.exec(text);
  if (rangeMatch) {
    const startYear = Number(rangeMatch[1]);
    const endRaw = rangeMatch[2];
    const endShort = endRaw.length === 4 ? endRaw.slice(2) : endRaw.padStart(2, '0');
    return `FY ${startYear}-${endShort}`;
  }

  // "31 March 2025", "March 31, 2025", "31/03/2025", "2025-03-31"
  const dateEndMatch =
    /(?:31\s*(?:st)?\s*(?:march|mar)\s*,?\s*|(?:march|mar)\s*31\s*,?\s*|31[/-]0?3[/-]|0?3[/-]31[/-])(20\d{2})/i.exec(
      text
    );
  if (dateEndMatch) {
    const endYear = Number(dateEndMatch[1]);
    const startYear = endYear - 1;
    return `FY ${startYear}-${String(endYear).slice(2)}`;
  }

  // "FY25" / "FY 25" / "FY 2025"
  const shortFy = /\bfy\s*'?\s*(\d{2,4})\b/i.exec(text);
  if (shortFy) {
    const num = Number(shortFy[1]);
    const endYear = num < 100 ? 2000 + num : num;
    const startYear = endYear - 1;
    return `FY ${startYear}-${String(endYear).slice(2)}`;
  }

  return text;
}

const CONFIDENCE_RANK: Record<PdfConfidence, number> = {
  high: 3,
  medium: 2,
  low: 1,
};

function isAllowedFieldKey(key: string): key is PdfFieldKey {
  return key in PDF_FIELD_MAP;
}

/**
 * Normalize raw Gemini batch rows strictly against the 13-field allowlist,
 * remap batch-relative page numbers to original 1-indexed PDF pages,
 * and ensure missing fields show as "Not Found" (amount: null).
 */
export function normalizeExtractedBatchRows(
  rawRows: RawGeminiPdfRow[],
  batchPageMap: number[],
  fallbackUnit: PdfAmountUnit = 'rupees',
  fallbackCurrency = 'INR',
  fallbackBasis: StatementBasis = 'unknown'
): ExtractedPdfRow[] {
  const normalized: ExtractedPdfRow[] = [];

  for (let i = 0; i < rawRows.length; i++) {
    const raw = rawRows[i];
    const keyCandidate = sanitizeText(raw.fieldKey ?? '', 60);
    if (!isAllowedFieldKey(keyCandidate)) continue;

    const meta = PDF_FIELD_MAP[keyCandidate];
    const fy = normalizePdfFinancialYear(raw.financialYear);
    const basisRaw = normalizeStatementBasis(raw.basis);
    const basis: StatementBasis = basisRaw !== 'unknown' ? basisRaw : fallbackBasis;
    const parsedAmount = parseStrictNumber(raw.amount);
    const unit = raw.originalUnit ? normalizePdfUnit(raw.originalUnit) : fallbackUnit;
    const currency = sanitizeText(raw.originalCurrency ?? '', 12).toUpperCase() || fallbackCurrency || 'INR';
    const relPage =
      typeof raw.pageNumber === 'number' && Number.isFinite(raw.pageNumber)
        ? Math.floor(raw.pageNumber)
        : null;
    const originalPage =
      relPage !== null && relPage >= 1 && relPage <= batchPageMap.length
        ? batchPageMap[relPage - 1]
        : batchPageMap.length === 1
        ? batchPageMap[0]
        : null;
    const confidence = normalizePdfConfidence(raw.confidence);

    normalized.push({
      id: `${basis}-${fy}-${meta.key}-${originalPage ?? 'x'}-${i}`.replace(/\s+/g, '_'),
      fieldKey: meta.key,
      fieldLabel: meta.label,
      financialYear: fy,
      basis,
      amount: parsedAmount,
      originalCurrency: currency,
      originalUnit: unit,
      pageNumber: originalPage,
      sourceLabel: sanitizeText(raw.sourceLabel ?? '', 120),
      reviewStatus: parsedAmount === null ? 'not_found' : 'pending',
      confidence,
      isVerificationOnly: meta.isVerificationOnly,
      targetMappingNote: meta.mappingNote,
    });
  }

  return dedupeExtractedRows(normalized);
}

/**
 * Deduplicate rows with the same (basis, financialYear, fieldKey).
 * Always prefer non-null values and higher confidence; keep stable ordering.
 */
export function dedupeExtractedRows(rows: ExtractedPdfRow[]): ExtractedPdfRow[] {
  const bestByKey = new Map<string, ExtractedPdfRow>();

  for (const row of rows) {
    const key = `${row.basis}|${row.financialYear}|${row.fieldKey}`;
    const existing = bestByKey.get(key);
    if (!existing) {
      bestByKey.set(key, row);
      continue;
    }

    const existingHasVal = existing.amount !== null;
    const candidateHasVal = row.amount !== null;

    if (!existingHasVal && candidateHasVal) {
      bestByKey.set(key, row);
    } else if (existingHasVal && candidateHasVal) {
      const existingApproved = existing.reviewStatus === 'approved' || existing.reviewStatus === 'rejected';
      if (existingApproved) continue;
      if (CONFIDENCE_RANK[row.confidence] > CONFIDENCE_RANK[existing.confidence]) {
        bestByKey.set(key, row);
      }
    }
  }

  // Ensure every detected (basis, financialYear) pair displays all 13 fields clearly
  const groups = new Set<string>();
  for (const r of bestByKey.values()) {
    groups.add(`${r.basis}|${r.financialYear}`);
  }

  const completed: ExtractedPdfRow[] = [];
  const sortedGroups = [...groups].sort((a, b) => a.localeCompare(b));

  for (const groupKey of sortedGroups) {
    const [basis, fy] = groupKey.split('|') as [StatementBasis, string];
    const sampleRow = [...bestByKey.values()].find(
      (r) => r.basis === basis && r.financialYear === fy
    );
    const defaultUnit = sampleRow?.originalUnit ?? 'rupees';
    const defaultCurrency = sampleRow?.originalCurrency ?? 'INR';

    for (const meta of PDF_EXTRACTOR_FIELDS) {
      const existing = bestByKey.get(`${basis}|${fy}|${meta.key}`);
      if (existing) {
        completed.push(existing);
      } else {
        completed.push({
          id: `${basis}-${fy}-${meta.key}-missing`.replace(/\s+/g, '_'),
          fieldKey: meta.key,
          fieldLabel: meta.label,
          financialYear: fy,
          basis,
          amount: null,
          originalCurrency: defaultCurrency,
          originalUnit: defaultUnit,
          pageNumber: null,
          sourceLabel: '',
          reviewStatus: 'not_found',
          confidence: 'low',
          isVerificationOnly: meta.isVerificationOnly,
          targetMappingNote: meta.mappingNote,
        });
      }
    }
  }

  return completed;
}

/**
 * Filter rows to the active basis (Standalone default, switchable to Consolidated).
 * Falls back to 'unknown' rows only if no rows explicitly match the selected basis.
 */
export function filterRowsByBasis(
  rows: ExtractedPdfRow[],
  preferredBasis: PreferredBasis
): ExtractedPdfRow[] {
  const exact = rows.filter((r) => r.basis === preferredBasis);
  if (exact.length > 0) return exact;
  return rows.filter((r) => r.basis === 'unknown');
}

export function getAvailableBases(rows: ExtractedPdfRow[]): {
  standalone: boolean;
  consolidated: boolean;
  unknown: boolean;
} {
  return {
    standalone: rows.some((r) => r.basis === 'standalone'),
    consolidated: rows.some((r) => r.basis === 'consolidated'),
    unknown: rows.some((r) => r.basis === 'unknown'),
  };
}

/**
 * Parse manual page-range string like "1-4, 8, 12-15" into sorted unique 1-indexed page numbers.
 */
export function parsePageRangeInput(
  input: string,
  totalPages: number
): { pages: number[]; error: string | null } {
  const cleaned = input.trim();
  if (!cleaned) {
    return { pages: [], error: 'Enter at least one page number or range (for example, 1-4, 12-15).' };
  }
  if (totalPages <= 0) {
    return { pages: [], error: 'PDF has no pages.' };
  }

  const tokens = cleaned.split(',').map((t) => t.trim()).filter(Boolean);
  const pageSet = new Set<number>();

  for (const token of tokens) {
    const singleMatch = /^(\d+)$/.exec(token);
    if (singleMatch) {
      const p = Number(singleMatch[1]);
      if (p < 1 || p > totalPages) {
        return { pages: [], error: `Page ${p} is out of range (1–${totalPages}).` };
      }
      pageSet.add(p);
      continue;
    }

    const rangeMatch = /^(\d+)\s*[-–]\s*(\d+)$/.exec(token);
    if (rangeMatch) {
      const start = Number(rangeMatch[1]);
      const end = Number(rangeMatch[2]);
      if (start < 1 || end < 1 || start > totalPages || end > totalPages) {
        return {
          pages: [],
          error: `Range "${token}" is out of bounds (1–${totalPages}).`,
        };
      }
      if (start > end) {
        return {
          pages: [],
          error: `Invalid range "${token}". Start page must be less than or equal to end page.`,
        };
      }
      for (let p = start; p <= end; p++) pageSet.add(p);
      continue;
    }

    return {
      pages: [],
      error: `Could not understand "${token}". Use numbers and ranges like "1-4, 8, 12-15".`,
    };
  }

  const pages = [...pageSet].sort((a, b) => a - b);
  return { pages, error: null };
}

/**
 * Format sorted page numbers [1,2,3,5,8,9] into "1-3, 5, 8-9".
 */
export function formatPageRanges(pages: number[]): string {
  if (pages.length === 0) return '';
  const sorted = [...new Set(pages)].sort((a, b) => a - b);
  const parts: string[] = [];
  let start = sorted[0];
  let prev = sorted[0];

  for (let i = 1; i < sorted.length; i++) {
    const curr = sorted[i];
    if (curr === prev + 1) {
      prev = curr;
      continue;
    }
    parts.push(start === prev ? `${start}` : `${start}-${prev}`);
    start = curr;
    prev = curr;
  }
  parts.push(start === prev ? `${start}` : `${start}-${prev}`);
  return parts.join(', ');
}

export function chunkPagesIntoBatches(
  pages: number[],
  maxPagesPerBatch = PDF_MAX_PAGES_PER_BATCH
): number[][] {
  const sorted = [...new Set(pages)].sort((a, b) => a - b);
  const batches: number[][] = [];
  for (let i = 0; i < sorted.length; i += maxPagesPerBatch) {
    batches.push(sorted.slice(i, i + maxPagesPerBatch));
  }
  return batches;
}

/**
 * Heuristic keyword scorer for embedded text of a single PDF page.
 * Flags Balance Sheet, Profit & Loss, and Cash Flow Statement pages plus Standalone/Consolidated hints.
 */
export function scoreFinancialPageText(text: string): {
  score: number;
  tags: PdfStatementTag[];
  basisHint: StatementBasis;
  hasText: boolean;
} {
  const normalized = text.replace(/\s+/g, ' ').trim();
  const hasText = normalized.length >= 25;
  if (!hasText) {
    return { score: 0, tags: [], basisHint: 'unknown', hasText: false };
  }

  const lower = normalized.toLowerCase();
  const tags: PdfStatementTag[] = [];
  let score = 0;

  // Statement headings
  const isBalanceSheet =
    /\bbalance\s+sheet\b/.test(lower) &&
    (lower.includes('assets') || lower.includes('equity') || lower.includes('liabilities'));
  const isPnL =
    (lower.includes('statement of profit and loss') ||
      lower.includes('profit and loss account') ||
      lower.includes('statement of profit & loss') ||
      lower.includes('income statement')) &&
    (lower.includes('revenue') || lower.includes('expenses') || lower.includes('profit before tax'));
  const isCashFlow =
    (lower.includes('cash flow statement') || lower.includes('statement of cash flow')) &&
    (lower.includes('operating activities') || lower.includes('cash and cash equivalents'));

  if (isBalanceSheet) {
    tags.push('balance_sheet');
    score += 5;
  }
  if (isPnL) {
    tags.push('pnl');
    score += 5;
  }
  if (isCashFlow) {
    tags.push('cash_flow');
    score += 5;
  }

  // Supporting line-item signals (helps catch continuation pages of statements)
  const lineKeywords = [
    'revenue from operations',
    'trade receivables',
    'trade payables',
    'inventories',
    'total borrowings',
    'long-term borrowings',
    'short-term borrowings',
    'non-current liabilities',
    'current liabilities',
    'depreciation and amortisation',
    'depreciation and amortization',
    'finance costs',
    'profit before tax',
    'profit for the year',
    'profit after tax',
    'cash generated from operations',
    'net cash flow from operating',
    'share capital',
    'other equity',
    'reserves and surplus',
  ];

  let hits = 0;
  for (const kw of lineKeywords) {
    if (lower.includes(kw)) hits++;
  }
  score += Math.min(hits, 6);

  // Penalize obvious narrative / table-of-contents noise
  if (lower.includes('table of contents') && score < 8) {
    score = Math.max(0, score - 5);
  }
  if (lower.includes('independent auditor') && !isBalanceSheet && !isPnL && !isCashFlow) {
    score = Math.max(0, score - 3);
  }

  // Statement basis hint
  const hasConsol = /\bconsolidated\b/.test(lower);
  const hasStand = /\bstandalone\b/.test(lower);
  const basisHint: StatementBasis =
    hasStand && !hasConsol ? 'standalone' : hasConsol && !hasStand ? 'consolidated' : 'unknown';

  // Count numeric density slightly — financial tables usually have many digits
  const digitGroups = (lower.match(/\d[\d,]{1,}/g) ?? []).length;
  if (digitGroups >= 15) score += 2;
  else if (digitGroups < 4) score = Math.max(0, score - 2);

  return { score, tags, basisHint, hasText };
}

/**
 * Pure scan-summary builder over extracted page text array.
 */
export function buildPdfScanSummaryFromTexts(pageTexts: string[]): PdfPageScanResult {
  const totalPages = pageTexts.length;
  let pagesWithText = 0;
  let activeBasis: StatementBasis = 'unknown';

  const pages: PdfPageInfo[] = pageTexts.map((rawText, idx) => {
    const scored = scoreFinancialPageText(rawText);
    if (scored.hasText) pagesWithText++;
    if (scored.basisHint !== 'unknown' && scored.tags.length > 0) {
      activeBasis = scored.basisHint;
    }
    const effectiveBasis: StatementBasis =
      scored.basisHint !== 'unknown' ? scored.basisHint : scored.tags.length > 0 ? activeBasis : 'unknown';

    return {
      pageNumber: idx + 1,
      score: scored.score,
      tags: scored.tags,
      basisHint: effectiveBasis,
      hasText: scored.hasText,
      preview: sanitizeText(rawText.replace(/\s+/g, ' '), 140),
    };
  });

  const isLikelyScanned = totalPages > 0 && pagesWithText / totalPages < 0.25;

  const detectedStandalonePages = pages
    .filter((p) => p.score >= 5 && p.basisHint === 'standalone')
    .map((p) => p.pageNumber);
  const detectedConsolidatedPages = pages
    .filter((p) => p.score >= 5 && p.basisHint === 'consolidated')
    .map((p) => p.pageNumber);

  // Suggest top candidate pages; prefer Standalone when both are detected, capped at 12 pages
  let suggested =
    detectedStandalonePages.length > 0
      ? detectedStandalonePages
      : pages.filter((p) => p.score >= 5).map((p) => p.pageNumber);

  if (suggested.length === 0 && !isLikelyScanned) {
    // Fallback to top-scoring pages if thresholds were missed
    suggested = [...pages]
      .filter((p) => p.score >= 3)
      .sort((a, b) => b.score - a.score)
      .slice(0, 6)
      .map((p) => p.pageNumber)
      .sort((a, b) => a - b);
  }

  if (suggested.length === 0 && totalPages <= 6) {
    suggested = pages.map((p) => p.pageNumber);
  }

  return {
    totalPages,
    isLikelyScanned,
    detectedStandalonePages,
    detectedConsolidatedPages,
    suggestedPages: suggested.slice(0, 12),
    hasStandalone: detectedStandalonePages.length > 0,
    hasConsolidated: detectedConsolidatedPages.length > 0,
    pages,
  };
}

function uint8ToBase64(bytes: Uint8Array): string {
  // Works reliably in both browser and Node runtimes
  let binary = '';
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    const slice = bytes.subarray(i, i + chunkSize);
    binary += String.fromCharCode(...slice);
  }
  return btoa(binary);
}

/**
 * Slice specific 1-indexed pages from an uploaded PDF into a compact standalone sub-PDF
 * and return base64 plus the index-aligned pageMap back to original page numbers.
 */
export async function slicePdfPages(
  pdfBytes: Uint8Array,
  originalPages: number[]
): Promise<{ base64Data: string; pageMap: number[]; byteLength: number }> {
  const srcDoc = await PDFDocument.load(pdfBytes, { ignoreEncryption: true });
  const totalPages = srcDoc.getPageCount();
  const validPages = originalPages.filter((p) => p >= 1 && p <= totalPages);

  if (validPages.length === 0) {
    throw new Error('No valid pages selected for slicing.');
  }

  const subDoc = await PDFDocument.create();
  const copied = await subDoc.copyPages(
    srcDoc,
    validPages.map((p) => p - 1)
  );
  for (const page of copied) {
    subDoc.addPage(page);
  }
  const savedBytes = await subDoc.save();

  if (savedBytes.byteLength > PDF_MAX_BATCH_BYTES) {
    throw new Error(
      `Selected batch (${(savedBytes.byteLength / (1024 * 1024)).toFixed(1)} MB) exceeds the safe 9.5 MB per-batch limit. Try fewer pages per batch.`
    );
  }

  return {
    base64Data: uint8ToBase64(savedBytes),
    pageMap: validPages,
    byteLength: savedBytes.byteLength,
  };
}

function readExistingFieldValue(
  stmt: FinancialStatement,
  section: 'pnl' | 'balanceSheet' | 'additional',
  key: string
): NullableNumber {
  const bucket = stmt[section] as unknown as Record<string, NullableNumber | undefined>;
  const val = bucket[key];
  return typeof val === 'number' && Number.isFinite(val) ? val : null;
}

/**
 * Build an import plan using ONLY user-approved rows with non-null numeric amounts
 * matching the currently selected basis. Flags every conflict against existing non-null values.
 */
export function computePdfImportPlan(
  rows: ExtractedPdfRow[],
  existingStatements: FinancialStatement[],
  preferredBasis: PreferredBasis
): PdfImportPlan {
  const basisRows = filterRowsByBasis(rows, preferredBasis);
  const existingByFy = new Map<string, FinancialStatement>();
  for (const s of existingStatements) {
    existingByFy.set(s.financialYear.toLowerCase(), s);
  }

  const items: PdfImportItem[] = [];
  const conflicts: PdfImportConflict[] = [];
  const yearsSet = new Set<string>();
  let skippedUnapprovedCount = 0;
  let skippedNotFoundCount = 0;

  for (const row of basisRows) {
    if (row.amount === null || row.reviewStatus === 'not_found') {
      skippedNotFoundCount++;
      continue;
    }
    if (row.reviewStatus !== 'approved') {
      skippedUnapprovedCount++;
      continue;
    }

    const amountInRupees = convertToRupees(row.amount, row.originalUnit);
    if (amountInRupees === null) {
      skippedNotFoundCount++;
      continue;
    }

    const meta = PDF_FIELD_MAP[row.fieldKey];
    yearsSet.add(row.financialYear);

    items.push({
      rowId: row.id,
      fieldKey: row.fieldKey,
      fieldLabel: row.fieldLabel,
      financialYear: row.financialYear,
      basis: row.basis,
      amountInRupees,
      originalAmount: row.amount,
      originalCurrency: row.originalCurrency,
      originalUnit: row.originalUnit,
      pageNumber: row.pageNumber,
      targetSection: meta.targetSection,
      targetKey: meta.targetKey,
      isVerificationOnly: meta.isVerificationOnly,
    });

    const existing = existingByFy.get(row.financialYear.toLowerCase());
    if (existing) {
      const existingVal = readExistingFieldValue(existing, meta.targetSection, meta.targetKey);
      if (existingVal !== null && existingVal !== amountInRupees) {
        conflicts.push({
          financialYear: row.financialYear,
          fieldKey: row.fieldKey,
          fieldLabel: row.fieldLabel,
          existingValue: existingVal,
          newValue: amountInRupees,
          pageNumber: row.pageNumber,
        });
      }
    }
  }

  return {
    items,
    conflicts,
    skippedUnapprovedCount,
    skippedNotFoundCount,
    targetYears: [...yearsSet].sort((a, b) => a.localeCompare(b)),
  };
}

function createEmptyStatement(financialYear: string): FinancialStatement {
  const slug = financialYear.toLowerCase().replace(/[^a-z0-9]/g, '-');
  return {
    id: `pdf-${slug}-${Date.now()}`,
    financialYear,
    pnl: {
      revenueFromOperations: null,
      otherIncome: null,
      costOfGoodsSold: null,
      employeeExpenses: null,
      otherOperatingExpenses: null,
      depreciation: null,
      interest: null,
      tax: null,
    },
    balanceSheet: {
      capitalEquity: null,
      reserves: null,
      longTermBorrowings: null,
      shortTermBorrowings: null,
      tradePayables: null,
      otherCurrentLiabilities: null,
      otherNonCurrentLiabilities: null,
      netFixedAssets: null,
      inventory: null,
      tradeReceivables: null,
      cashAndBank: null,
      otherCurrentAssets: null,
      otherNonCurrentAssets: null,
      intangibleAssets: null,
    },
    additional: {
      scheduledPrincipalRepayment: null,
      operatingCashFlow: null,
      capitalExpenditure: null,
      openingReceivables: null,
      openingInventory: null,
      openingPayables: null,
    },
  };
}

/**
 * Safely merge approved PDF import items into existing statements.
 * Existing non-null values are NEVER overwritten unless allowOverwrite === true.
 */
export function mergeApprovedPdfExtractions(
  existingStatements: FinancialStatement[],
  plan: PdfImportPlan,
  allowOverwrite: boolean
): {
  statements: FinancialStatement[];
  appliedCount: number;
  skippedConflictCount: number;
  touchedYears: string[];
} {
  const byFy = new Map<string, FinancialStatement>();
  for (const s of existingStatements) {
    byFy.set(s.financialYear.toLowerCase(), {
      ...s,
      pnl: { ...s.pnl },
      balanceSheet: { ...s.balanceSheet },
      additional: { ...s.additional },
    });
  }

  let appliedCount = 0;
  let skippedConflictCount = 0;
  const touched = new Set<string>();

  for (const item of plan.items) {
    const key = item.financialYear.toLowerCase();
    let stmt = byFy.get(key);
    if (!stmt) {
      stmt = createEmptyStatement(item.financialYear);
      byFy.set(key, stmt);
    }

    const existingVal = readExistingFieldValue(stmt, item.targetSection, item.targetKey);
    if (existingVal !== null && existingVal !== item.amountInRupees && !allowOverwrite) {
      skippedConflictCount++;
      continue;
    }

    const bucket = stmt[item.targetSection] as unknown as Record<string, NullableNumber>;
    bucket[item.targetKey] = item.amountInRupees;

    const tag = `Imported from PDF (${item.basis === 'unknown' ? 'basis unspecified' : item.basis}${item.pageNumber ? `, p.${item.pageNumber}` : ''})`;
    if (!stmt.notes || !stmt.notes.includes(tag)) {
      stmt.notes = stmt.notes ? `${stmt.notes}; ${tag}` : tag;
    }

    appliedCount++;
    touched.add(stmt.financialYear);
  }

  const sorted = [...byFy.values()].sort((a, b) =>
    a.financialYear.localeCompare(b.financialYear)
  );

  return {
    statements: applyAutoOpeningBalances(sorted),
    appliedCount,
    skippedConflictCount,
    touchedYears: [...touched].sort((a, b) => a.localeCompare(b)),
  };
}
