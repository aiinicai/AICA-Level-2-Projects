import * as XLSX from 'xlsx';
import {
  BankAccount,
  BankTransaction,
  BankTransactionCategory,
  ClassificationConfidence,
} from '../types/banking';
import { escapeCsvCell, parseStrictNumber, sanitizeText } from '../utils/formatters';

export const MAX_BANK_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MB

export const BANK_CSV_FIELD_DEFS = [
  { key: 'transactionDate', label: 'Transaction Date', required: true },
  { key: 'valueDate', label: 'Value Date', required: false },
  { key: 'narration', label: 'Narration / Description', required: true },
  { key: 'debit', label: 'Debit / Withdrawal (₹)', required: false },
  { key: 'credit', label: 'Credit / Deposit (₹)', required: false },
  { key: 'closingBalance', label: 'Closing / Running Balance (₹)', required: false },
  { key: 'referenceNumber', label: 'Reference / Cheque No.', required: false },
] as const;

export type BankCsvFieldKey = (typeof BANK_CSV_FIELD_DEFS)[number]['key'];

export interface ParsedBankSheet {
  headers: string[];
  rows: Record<string, unknown>[];
  sheetName: string;
}

export interface BankImportIssue {
  severity: 'error' | 'warning';
  rowNumber?: number;
  message: string;
}

export interface BankImportValidationResult {
  transactions: BankTransaction[];
  issues: BankImportIssue[];
  duplicateKeys: string[];
  hasBlockingErrors: boolean;
  reconciliation: {
    openingBalanceUsed: number | null;
    computedClosingBalance: number | null;
    statedLastBalance: number | null;
    balanceDifference: number | null;
    isReconciled: boolean | null;
    mismatchedRowCount: number;
  };
}

/**
 * Mask an account number so full digits are never displayed in the UI.
 */
export function maskAccountNumber(raw: string): { masked: string; last4: string } {
  const digits = String(raw || '').replace(/[^a-zA-Z0-9]/g, '');
  if (!digits) {
    return { masked: 'XXXX XXXX ----', last4: '----' };
  }
  const last4 = digits.slice(-4).toUpperCase();
  return { masked: `XXXX XXXX ${last4}`, last4 };
}

/**
 * Strict calendar date parser supporting Excel serial dates, YYYY-MM-DD,
 * DD/MM/YYYY, DD-MM-YYYY, and DD-MMM-YYYY. Rejects invalid dates like 31/02/2026.
 */
export function parseBankDate(raw: unknown): string | null {
  if (raw === null || raw === undefined || raw === '') return null;

  const isValidYMD = (y: number, m: number, d: number): string | null => {
    if (y < 1990 || y > 2100 || m < 1 || m > 12 || d < 1 || d > 31) return null;
    const dt = new Date(Date.UTC(y, m - 1, d));
    if (
      dt.getUTCFullYear() !== y ||
      dt.getUTCMonth() !== m - 1 ||
      dt.getUTCDate() !== d
    ) {
      return null;
    }
    return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  };

  if (typeof raw === 'number' && raw > 20000 && raw < 80000) {
    const dt = new Date(Date.UTC(1899, 11, 30) + Math.round(raw) * 86400000);
    return isValidYMD(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate());
  }

  if (raw instanceof Date && !Number.isNaN(raw.getTime())) {
    return isValidYMD(raw.getFullYear(), raw.getMonth() + 1, raw.getDate());
  }

  const str = sanitizeText(raw, 40);
  if (!str) return null;

  // ISO YYYY-MM-DD
  const iso = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/.exec(str);
  if (iso) {
    return isValidYMD(Number(iso[1]), Number(iso[2]), Number(iso[3]));
  }

  // Indian DD/MM/YYYY or DD-MM-YYYY
  const dmy = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})$/.exec(str);
  if (dmy) {
    const yRaw = Number(dmy[3]);
    const y = yRaw < 100 ? 2000 + yRaw : yRaw;
    return isValidYMD(y, Number(dmy[2]), Number(dmy[1]));
  }

  // DD-MMM-YYYY or DD MMM YY
  const monMap: Record<string, number> = {
    jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
    jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12,
  };
  const dMonY = /^(\d{1,2})[\s\-/]*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-/,]*(\d{2,4})$/i.exec(str);
  if (dMonY) {
    const yRaw = Number(dMonY[3]);
    const y = yRaw < 100 ? 2000 + yRaw : yRaw;
    return isValidYMD(y, monMap[dMonY[2].toLowerCase().slice(0, 3)], Number(dMonY[1]));
  }

  return null;
}

export interface ClassificationOutput {
  category: BankTransactionCategory;
  confidence: ClassificationConfidence;
  reason: string;
  isOwnAccountTransfer: boolean;
  isSuspectedEmiReturn: boolean;
  isReturnOrBounce: boolean;
  isPenalCharge: boolean;
  needsReview: boolean;
}

/**
 * Deterministic Indian banking narration classifier covering all 18 categories.
 * Flags EMI/NACH/cheque/ECS returns and penal charges without claiming fraud or missed EMIs.
 */
export function classifyNarration(
  narrationRaw: string,
  debit: number | null,
  credit: number | null,
  context?: {
    companyName?: string;
    knownAccountLast4s?: string[];
  }
): ClassificationOutput {
  const n = sanitizeText(narrationRaw, 400).toLowerCase();
  const isDebit = (debit ?? 0) > 0 && (credit ?? 0) <= 0;
  const isCredit = (credit ?? 0) > 0 && (debit ?? 0) <= 0;

  const isReturnOrBounce =
    /\b(return|rtn|ret|bounce|dishonour|dishonor|unpaid|insufficient\s*fund|funds?\s*insuff|mandate\s*fail|ecs\s*fail|nach\s*fail|nach\s*ret|emi\s*ret|chq\s*ret|cheque\s*ret)\b/.test(n);

  const isPenalCharge =
    /\b(penal\s*(int|chg|charge|interest)?|penalty|late\s*(fee|chg|charge|payment)|bounce\s*(chg|charge)|return\s*(chg|charge)|ecs\s*ret\s*chg|nach\s*ret\s*chg|overdraw|overdue\s*chg|tod\s*chg|adhoc\s*chg|folio\s*chg|sms\s*chg|min\s*bal\s*chg|service\s*chg|bank\s*chg)\b/.test(n);

  const mentionsEmiOrNach =
    /\b(emi|nach|ecs|enach|auto\s*debit|ach\s*dr|ach-dr|loan\s*inst|installment|instalment|term\s*loan|tl\s*rep|repay)\b/.test(n);

  const isSuspectedEmiReturn = isReturnOrBounce && mentionsEmiOrNach;

  // Check own-account transfer markers including matching account last-4 digits or company name self-transfers
  const last4Match =
    context?.knownAccountLast4s?.some(
      (last4) => last4 && last4 !== '----' && n.includes(last4.toLowerCase())
    ) ?? false;
  const companyToken = context?.companyName
    ? context.companyName
        .toLowerCase()
        .replace(/\b(pvt|private|ltd|limited|llp|co|company|inc|industries|engineering|components)\b/g, '')
        .trim()
        .split(/\s+/)
        .filter((t) => t.length >= 4)
        .slice(0, 2)
        .join(' ')
    : '';
  const hasSelfKeyword =
    /\b(own\s*a\/?c|self\s*trf|self\s*transfer|internal\s*trf|sweep\s*(in|out|to|from)|contra|inter\s*a\/?c|transfer\s*(to|from)\s*own|cc\s*to\s*ca|ca\s*to\s*cc|od\s*to\s*ca|ca\s*to\s*od)\b/.test(n) ||
    (last4Match && /\b(trf|transfer|neft|rtgs|imps|sweep)\b/.test(n)) ||
    (companyToken.length >= 5 && n.includes(companyToken) && /\b(trf|transfer|self|sweep|neft|rtgs)\b/.test(n));

  if (hasSelfKeyword && !isPenalCharge && !isReturnOrBounce) {
    return {
      category: 'Own Account Transfer',
      confidence: last4Match || /\b(own|self|sweep|internal|cc to ca|ca to cc)\b/.test(n) ? 'high' : 'medium',
      reason: 'Matched internal/own-account transfer pattern (excluded from consolidated external turnover).',
      isOwnAccountTransfer: true,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: !last4Match && !/\b(own|self|sweep|internal)\b/.test(n),
    };
  }

  // Return / Penal charge entries
  if (isPenalCharge && isDebit) {
    return {
      category: 'Bank Charges',
      confidence: 'high',
      reason: isReturnOrBounce
        ? 'Matched return/bounce/penal charge narration.'
        : 'Matched bank charge / fee / penalty narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn,
      isReturnOrBounce,
      isPenalCharge: true,
      needsReview: isSuspectedEmiReturn || isReturnOrBounce,
    };
  }

  if (isReturnOrBounce) {
    return {
      category: mentionsEmiOrNach ? 'EMI' : 'Bank Charges',
      confidence: 'medium',
      reason: mentionsEmiOrNach
        ? 'Matched potential EMI/NACH/ECS return or mandate failure narration — review required.'
        : 'Matched cheque/instrument return narration — review required.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn,
      isReturnOrBounce: true,
      isPenalCharge: false,
      needsReview: true,
    };
  }

  // Statutory taxes
  if (/\b(gst|cgst|sgst|igst|cbic|gstn|cpin|gst\s*pmt|gst\s*pay)\b/.test(n)) {
    return {
      category: 'GST',
      confidence: 'high',
      reason: 'Matched GST statutory payment narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  if (/\b(income\s*tax|advance\s*tax|tds|tin\s*nsdl|cbd|oltas|self\s*assess|itr\s*tax)\b/.test(n)) {
    return {
      category: 'Income Tax',
      confidence: 'high',
      reason: 'Matched Income Tax / TDS / Advance Tax narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Interest
  if (/\b(int\.?\s*coll|interest\s*(debited|dr|paid|chg|capital|on\s*cc|on\s*od|on\s*tl)|cc\s*int|od\s*int|debit\s*int|int\s*applied|int\s*run)\b/.test(n) && isDebit) {
    return {
      category: 'Interest',
      confidence: 'high',
      reason: 'Matched CC/OD/loan interest debit narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // EMI & Loan Repayment
  if (mentionsEmiOrNach && isDebit) {
    return {
      category: 'EMI',
      confidence: /\b(emi|term\s*loan|loan\s*inst|nach|enach)\b/.test(n) ? 'high' : 'medium',
      reason: 'Matched EMI / NACH / loan repayment narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: !/\b(emi|loan|term\s*loan)\b/.test(n),
    };
  }

  // Loan Disbursement / Short-term funding
  if (
    isCredit &&
    /\b(loan\s*disb|disbursement|disb\s*cr|tl\s*disb|working\s*cap\s*loan|short\s*term\s*loan|bridge\s*loan|unsecured\s*loan|nbfc\s*disb|bajaj\s*finserv|l&t\s*finance|tata\s*capital|sidbi|mudra|ecgls|gecl|overdraft\s*disb|hand\s*loan)\b/.test(n)
  ) {
    return {
      category: 'Loan Disbursement',
      confidence: 'high',
      reason: 'Matched loan / credit facility disbursement narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: /\b(hand\s*loan|bridge|unsecured)\b/.test(n),
    };
  }

  // Cash Deposit / Withdrawal
  if (isCredit && /\b(cash\s*dep|cdm|by\s*cash|cash\s*cr|atm\s*dep|branch\s*cash)\b/.test(n)) {
    return {
      category: 'Cash Deposit',
      confidence: 'high',
      reason: 'Matched cash deposit narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: (credit ?? 0) >= 200000,
    };
  }

  if (isDebit && /\b(cash\s*wdl|cash\s*with|atm\s*wdl|self\s*cash|to\s*cash|cwdr)\b/.test(n)) {
    return {
      category: 'Cash Withdrawal',
      confidence: 'high',
      reason: 'Matched cash withdrawal narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Operating expenses
  if (isDebit && /\b(salary|salaries|payroll|wages|staff\s*sal|epf|pf\s*contrib|esi\s*contrib|stipend)\b/.test(n)) {
    return {
      category: 'Salary',
      confidence: 'high',
      reason: 'Matched salary / payroll / statutory employee benefit narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  if (isDebit && /\b(rent|lease\s*rent|factory\s*rent|office\s*rent|godown\s*rent|warehouse\s*rent)\b/.test(n)) {
    return {
      category: 'Rent',
      confidence: 'high',
      reason: 'Matched rent / lease payment narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  if (isDebit && /\b(electric|eb\s*bill|bescom|msedcl|tangedco|power\s*bill|tata\s*power|adani\s*elec|torrent\s*power|utility\s*bill|mseb)\b/.test(n)) {
    return {
      category: 'Electricity',
      confidence: 'high',
      reason: 'Matched electricity / utility bill narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Related party transfer
  if (/\b(director|partner|promoter|proprietor|relative|family|sister\s*concern|group\s*co|associate\s*co|inter\s*corporate|icd|loan\s*from\s*dir|remuneration)\b/.test(n)) {
    return {
      category: 'Related Party Transfer',
      confidence: 'medium',
      reason: 'Matched director/partner/group entity narration — verify related-party nature.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: true,
    };
  }

  // Investments / FD / MF
  if (/\b(fd\s*(open|book|mat|closure|liq)|fixed\s*deposit|mutual\s*fund|sip|bse\s*star|nse\s*mf|zerodha|ppf|rd\s*inst|treasury|t-bill|liquid\s*fund)\b/.test(n)) {
    return {
      category: 'Investment',
      confidence: 'high',
      reason: 'Matched fixed deposit / mutual fund / investment narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Bank Charges (general non-penal)
  if (isDebit && /\b(ledger\s*folio|annual\s*maint|amc\s*chg|neft\s*chg|rtgs\s*chg|imps\s*chg|dd\s*chg|cheque\s*book|statement\s*chg|processing\s*fee|commission|gst\s*on\s*chg)\b/.test(n)) {
    return {
      category: 'Bank Charges',
      confidence: 'high',
      reason: 'Matched routine bank service fee/charge narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Customer Receipts (inward business remittances)
  if (
    isCredit &&
    /\b(inv|invoice|bill\s*no|sales|receipt|collection|rcpt|customer|oem|auto|motors|gears|tractors|valves|hydraulics|tools|tech|industries|pvt\s*ltd|limited|llp|corp|enterprise)\b/.test(n) &&
    /\b(neft|rtgs|imps|upi|clg|cheque|chq|ft|cr)\b/.test(n)
  ) {
    return {
      category: 'Customer Receipts',
      confidence: /\b(inv|invoice|bill|receipt|collection)\b/.test(n) ? 'high' : 'medium',
      reason: 'Matched inward commercial NEFT/RTGS/UPI/cheque receipt pattern.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // Supplier Payments (outward trade remittances)
  if (
    isDebit &&
    /\b(vendor|supplier|inv|invoice|bill|po\s*no|steel|alloy|castings|foundry|forgings|fasteners|lubricant|coating|packaging|rubber|seals|machined|raw\s*mat|freight|transport|logistics|hardware|works)\b/.test(n)
  ) {
    return {
      category: 'Supplier Payments',
      confidence: /\b(vendor|supplier|inv|invoice|po\s*no)\b/.test(n) ? 'high' : 'medium',
      reason: 'Matched outward vendor / raw material / logistics payment narration.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: false,
    };
  }

  // General business NEFT/RTGS/IMPS fallback with lower confidence so user verifies
  if (isCredit && /\b(neft|rtgs|imps|clg|chq\s*dep)\b/.test(n)) {
    return {
      category: 'Customer Receipts',
      confidence: 'low',
      reason: 'Generic inward electronic/cheque credit — confirm whether business receipt or non-sales credit.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: true,
    };
  }

  if (isDebit && /\b(neft|rtgs|imps|clg|vendor|paid\s*to)\b/.test(n)) {
    return {
      category: 'Supplier Payments',
      confidence: 'low',
      reason: 'Generic outward electronic/cheque debit — confirm whether supplier payment or other expense.',
      isOwnAccountTransfer: false,
      isSuspectedEmiReturn: false,
      isReturnOrBounce: false,
      isPenalCharge: false,
      needsReview: true,
    };
  }

  return {
    category: 'Unclassified',
    confidence: 'low',
    reason: 'No deterministic narration rule matched. Assign category manually or use optional AI classification.',
    isOwnAccountTransfer: false,
    isSuspectedEmiReturn: false,
    isReturnOrBounce: false,
    isPenalCharge: false,
    needsReview: true,
  };
}

export function autoMapBankColumns(headers: string[]): Record<string, string> {
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const mapping: Record<string, string> = {};

  const aliases: Record<BankCsvFieldKey, string[]> = {
    transactionDate: ['transactiondate', 'txndate', 'date', 'postingdate', 'transdate', 'dt'],
    valueDate: ['valuedate', 'valdate', 'valdt', 'effectivedate'],
    narration: ['narration', 'description', 'particulars', 'remarks', 'details', 'transactionremarks', 'memo'],
    debit: ['debit', 'debitamount', 'withdrawal', 'withdrawalamt', 'dr', 'paidout', 'withdrawal₹'],
    credit: ['credit', 'creditamount', 'deposit', 'depositamt', 'cr', 'paidin', 'deposit₹'],
    closingBalance: ['closingbalance', 'balance', 'runningbalance', 'bal', 'closingbal', 'availablebalance'],
    referenceNumber: ['referencenumber', 'refno', 'chqrefno', 'chequeno', 'utr', 'instrumentno', 'ref'],
  };

  for (const field of BANK_CSV_FIELD_DEFS) {
    const candidates = aliases[field.key];
    const match =
      headers.find((h) => candidates.includes(norm(h))) ??
      headers.find((h) => candidates.some((a) => a.length >= 4 && norm(h).includes(a)));
    if (match) mapping[field.key] = match;
  }

  return mapping;
}

export async function parseBankSpreadsheetFile(file: File): Promise<ParsedBankSheet> {
  if (!/\.(csv|xlsx|xls)$/i.test(file.name)) {
    throw new Error('Unsupported file format. Please upload a .csv, .xlsx, or .xls bank statement.');
  }
  if (file.size === 0) {
    throw new Error('The uploaded bank statement file is empty.');
  }
  if (file.size > MAX_BANK_UPLOAD_BYTES) {
    throw new Error('File exceeds the 10 MB upload limit.');
  }

  const buffer = await file.arrayBuffer();
  const workbook = XLSX.read(buffer, { type: 'array', cellDates: false });
  const sheetName = workbook.SheetNames[0];
  if (!sheetName) {
    throw new Error('No worksheets were found inside this file.');
  }
  const sheet = workbook.Sheets[sheetName];
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: '',
    raw: true,
  });

  if (rows.length === 0) {
    throw new Error('No transaction rows were detected. Ensure row 1 contains column headers.');
  }

  const headers = Object.keys(rows[0]).filter((h) => h.trim() !== '');
  return { headers, rows, sheetName };
}

function makeDuplicateSignature(t: {
  transactionDate: string;
  narration: string;
  debit: number | null;
  credit: number | null;
  referenceNumber: string;
}): string {
  return [
    t.transactionDate,
    (t.debit ?? '').toString(),
    (t.credit ?? '').toString(),
    t.referenceNumber.toLowerCase().trim(),
    t.narration.toLowerCase().replace(/\s+/g, ' ').trim().slice(0, 60),
  ].join('|');
}

/**
 * Re-validate an array of normalized BankTransaction objects for missing fields,
 * duplicates (within batch and against existing account transactions), and running
 * balance reconciliation. Never silently coerces unknown amounts to zero.
 */
export function revalidateBankTransactions(
  transactions: BankTransaction[],
  existingTransactions: BankTransaction[],
  openingBalanceDeclared: number | null,
  closingBalanceDeclared: number | null
): BankImportValidationResult {
  const issues: BankImportIssue[] = [];
  const existingSigs = new Set(existingTransactions.map(makeDuplicateSignature));
  const batchSigs = new Map<string, number>();
  const duplicateKeys: string[] = [];

  transactions.forEach((t, idx) => {
    const rowNum = idx + 1;
    if (!t.transactionDate || !parseBankDate(t.transactionDate)) {
      issues.push({
        severity: 'error',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Missing or invalid transaction date ("${t.transactionDate || 'blank'}").`,
      });
    }
    if (!t.narration.trim()) {
      issues.push({
        severity: 'error',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Narration / description is required.`,
      });
    }
    const hasDebit = t.debit !== null && Number.isFinite(t.debit) && t.debit > 0;
    const hasCredit = t.credit !== null && Number.isFinite(t.credit) && t.credit > 0;
    if (!hasDebit && !hasCredit) {
      issues.push({
        severity: 'error',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Neither a positive Debit nor Credit amount is present (unknown amounts are never coerced to zero).`,
      });
    }
    if (hasDebit && hasCredit) {
      issues.push({
        severity: 'warning',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Both Debit and Credit are populated on the same row — verify statement layout.`,
      });
    }
    if (t.debit !== null && t.debit < 0) {
      issues.push({
        severity: 'error',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Debit amount must be positive.`,
      });
    }
    if (t.credit !== null && t.credit < 0) {
      issues.push({
        severity: 'error',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Credit amount must be positive.`,
      });
    }
    if (t.closingBalance === null) {
      issues.push({
        severity: 'warning',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Closing balance is blank — running balance reconciliation cannot check this row.`,
      });
    }

    const sig = makeDuplicateSignature(t);
    if (existingSigs.has(sig)) {
      duplicateKeys.push(sig);
      issues.push({
        severity: 'warning',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Potential duplicate of an existing transaction on ${t.transactionDate} (${t.narration.slice(0, 40)}).`,
      });
    } else if (batchSigs.has(sig)) {
      duplicateKeys.push(sig);
      issues.push({
        severity: 'warning',
        rowNumber: rowNum,
        message: `Row ${rowNum}: Potential duplicate of Row ${batchSigs.get(sig)} inside this upload.`,
      });
    } else {
      batchSigs.set(sig, rowNum);
    }
  });

  // Sort copy chronologically for balance reconciliation (preserving original order when dates match)
  const ordered = transactions
    .map((t, idx) => ({ t, idx }))
    .sort((a, b) => a.t.transactionDate.localeCompare(b.t.transactionDate) || a.idx - b.idx);

  let openingUsed = openingBalanceDeclared;
  if (openingUsed === null && ordered.length > 0) {
    const first = ordered[0].t;
    if (first.closingBalance !== null && (first.debit !== null || first.credit !== null)) {
      openingUsed = first.closingBalance - (first.credit ?? 0) + (first.debit ?? 0);
    }
  }

  let running = openingUsed;
  let mismatchedRowCount = 0;
  let lastStatedBalance: number | null = null;

  if (running !== null) {
    for (const { t, idx } of ordered) {
      running = Number((running + (t.credit ?? 0) - (t.debit ?? 0)).toFixed(2));
      if (t.closingBalance !== null) {
        lastStatedBalance = t.closingBalance;
        if (Math.abs(running - t.closingBalance) > 1.0) {
          mismatchedRowCount++;
          if (mismatchedRowCount <= 5) {
            issues.push({
              severity: 'warning',
              rowNumber: idx + 1,
              message: `Row ${idx + 1} (${t.transactionDate}): Running balance mismatch — expected ₹${running.toFixed(2)}, sheet states ₹${t.closingBalance.toFixed(2)}.`,
            });
          }
        }
      }
    }
  }

  const targetClosing = closingBalanceDeclared ?? lastStatedBalance;
  const balanceDifference =
    running !== null && targetClosing !== null
      ? Number((running - targetClosing).toFixed(2))
      : null;
  const isReconciled =
    balanceDifference !== null ? Math.abs(balanceDifference) <= 1.0 && mismatchedRowCount === 0 : null;

  if (mismatchedRowCount > 5) {
    issues.push({
      severity: 'warning',
      message: `${mismatchedRowCount - 5} additional row(s) also had running balance mismatches.`,
    });
  }

  if (balanceDifference !== null && Math.abs(balanceDifference) > 1.0) {
    issues.push({
      severity: 'warning',
      message: `Opening/Closing reconciliation gap of ₹${Math.abs(balanceDifference).toFixed(2)}. Check row order, opening balance, or missing rows before saving.`,
    });
  }

  return {
    transactions,
    issues,
    duplicateKeys: Array.from(new Set(duplicateKeys)),
    hasBlockingErrors: issues.some((i) => i.severity === 'error'),
    reconciliation: {
      openingBalanceUsed: openingUsed !== null ? Number(openingUsed.toFixed(2)) : null,
      computedClosingBalance: running,
      statedLastBalance: targetClosing,
      balanceDifference,
      isReconciled,
      mismatchedRowCount,
    },
  };
}

export function buildAndValidateBankTransactions(
  rows: Record<string, unknown>[],
  mapping: Record<string, string>,
  account: BankAccount,
  existingTransactions: BankTransaction[],
  importSource: 'csv' | 'excel' | 'pdf-ocr',
  context?: { companyName?: string; knownAccountLast4s?: string[] }
): BankImportValidationResult {
  const missingRequired: BankImportIssue[] = [];
  if (!mapping.transactionDate) {
    missingRequired.push({
      severity: 'error',
      message: 'Please map the Transaction Date column.',
    });
  }
  if (!mapping.narration) {
    missingRequired.push({
      severity: 'error',
      message: 'Please map the Narration / Description column.',
    });
  }
  if (!mapping.debit && !mapping.credit) {
    missingRequired.push({
      severity: 'error',
      message: 'Please map at least Debit or Credit column.',
    });
  }
  if (missingRequired.length > 0) {
    return {
      transactions: [],
      issues: missingRequired,
      duplicateKeys: [],
      hasBlockingErrors: true,
      reconciliation: {
        openingBalanceUsed: account.openingBalanceDeclared,
        computedClosingBalance: null,
        statedLastBalance: account.closingBalanceDeclared,
        balanceDifference: null,
        isReconciled: null,
        mismatchedRowCount: 0,
      },
    };
  }

  const ts = Date.now();
  const normalized: BankTransaction[] = rows.map((row, idx) => {
    const rawDate = row[mapping.transactionDate];
    const parsedDate = parseBankDate(rawDate) ?? sanitizeText(rawDate, 30);
    const rawValDate = mapping.valueDate ? row[mapping.valueDate] : null;
    const valueDate = rawValDate ? parseBankDate(rawValDate) : null;
    const narration = sanitizeText(row[mapping.narration], 300);

    const rawDebit = mapping.debit ? parseStrictNumber(row[mapping.debit]) : null;
    const rawCredit = mapping.credit ? parseStrictNumber(row[mapping.credit]) : null;
    // Do NOT coerce missing/blank amounts to 0; keep null. Treat explicit 0 as null when opposite side is populated.
    const debit = rawDebit === 0 && (rawCredit ?? 0) > 0 ? null : rawDebit;
    const credit = rawCredit === 0 && (rawDebit ?? 0) > 0 ? null : rawCredit;

    const closingBalance = mapping.closingBalance
      ? parseStrictNumber(row[mapping.closingBalance])
      : null;
    const referenceNumber = mapping.referenceNumber
      ? sanitizeText(row[mapping.referenceNumber], 80)
      : '';

    const cls = classifyNarration(narration, debit, credit, context);

    return {
      id: `btxn-${account.id}-${ts}-${idx}`,
      accountId: account.id,
      transactionDate: parsedDate,
      valueDate,
      narration,
      debit,
      credit,
      closingBalance,
      referenceNumber,
      category: cls.category,
      confidence: cls.confidence,
      classificationSource: 'rule',
      classificationReason: cls.reason,
      isOwnAccountTransfer: cls.isOwnAccountTransfer,
      isSuspectedEmiReturn: cls.isSuspectedEmiReturn,
      isReturnOrBounce: cls.isReturnOrBounce,
      isPenalCharge: cls.isPenalCharge,
      needsReview: cls.needsReview,
      importSource,
    };
  });

  return revalidateBankTransactions(
    normalized,
    existingTransactions,
    account.openingBalanceDeclared,
    account.closingBalanceDeclared
  );
}

export function buildBankStatementCsvTemplate(): string {
  const headers = [
    'Transaction Date',
    'Value Date',
    'Narration',
    'Debit',
    'Credit',
    'Closing Balance',
    'Reference Number',
  ];
  const sampleRows = [
    ['2025-04-02', '2025-04-02', 'NEFT CR Bharat Automotive Systems INV-401', '', '1450000', '2970000', 'NEFT250402001'],
    ['2025-04-05', '2025-04-05', 'RTGS DR Vardhman Alloy Steels INV-1102', '780000', '', '2190000', 'RTGS250405014'],
    ['2025-04-07', '2025-04-07', 'NACH DR Term Loan EMI HDFC TL-9012', '420000', '', '1770000', 'NACH250407881'],
    ['2025-04-18', '2025-04-18', 'GST PAYMENT CPIN25042700192837', '185000', '', '1585000', 'GST250418009'],
  ];
  return [
    headers.map(escapeCsvCell).join(','),
    ...sampleRows.map((r) => r.map(escapeCsvCell).join(',')),
  ].join('\n');
}

export function downloadBankStatementExcelTemplate(filename: string) {
  const headers = [
    'Transaction Date',
    'Value Date',
    'Narration',
    'Debit',
    'Credit',
    'Closing Balance',
    'Reference Number',
  ];
  const rows = [
    ['2025-04-02', '2025-04-02', 'NEFT CR Bharat Automotive Systems INV-401', null, 1450000, 2970000, 'NEFT250402001'],
    ['2025-04-05', '2025-04-05', 'RTGS DR Vardhman Alloy Steels INV-1102', 780000, null, 2190000, 'RTGS250405014'],
    ['2025-04-07', '2025-04-07', 'NACH DR Term Loan EMI HDFC TL-9012', 420000, null, 1770000, 'NACH250407881'],
    ['2025-04-18', '2025-04-18', 'GST PAYMENT CPIN25042700192837', 185000, null, 1585000, 'GST250418009'],
  ];
  const ws = XLSX.utils.aoa_to_sheet([headers, ...rows]);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Bank Statement');
  XLSX.writeFile(wb, filename);
}
