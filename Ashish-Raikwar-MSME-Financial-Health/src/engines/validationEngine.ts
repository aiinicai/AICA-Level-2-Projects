import * as XLSX from 'xlsx';
import {
  FinancialStatement,
  InvoiceRecord,
  NullableNumber,
} from '../types/financial';
import {
  escapeCsvCell,
  parseStrictNumber,
  sanitizeText,
} from '../utils/formatters';
import { deriveBalanceSheet } from './financialEngine';

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MB

export const STATEMENT_FIELD_DEFS: Array<{
  key: string;
  label: string;
  section: 'pnl' | 'balanceSheet' | 'additional';
  required: boolean;
}> = [
  // P&L
  { key: 'revenueFromOperations', label: 'Revenue from Operations', section: 'pnl', required: true },
  { key: 'otherIncome', label: 'Other Income', section: 'pnl', required: true },
  { key: 'costOfGoodsSold', label: 'Cost of Goods Sold', section: 'pnl', required: true },
  { key: 'employeeExpenses', label: 'Employee Expenses', section: 'pnl', required: true },
  { key: 'otherOperatingExpenses', label: 'Other Operating Expenses', section: 'pnl', required: true },
  { key: 'depreciation', label: 'Depreciation', section: 'pnl', required: true },
  { key: 'interest', label: 'Interest', section: 'pnl', required: true },
  { key: 'tax', label: 'Tax', section: 'pnl', required: true },
  // Balance Sheet — Equity & Liabilities
  { key: 'capitalEquity', label: 'Capital / Equity', section: 'balanceSheet', required: true },
  { key: 'reserves', label: 'Reserves', section: 'balanceSheet', required: true },
  { key: 'longTermBorrowings', label: 'Long-Term Borrowings', section: 'balanceSheet', required: true },
  { key: 'shortTermBorrowings', label: 'Short-Term Borrowings', section: 'balanceSheet', required: true },
  { key: 'tradePayables', label: 'Trade Payables', section: 'balanceSheet', required: true },
  { key: 'otherCurrentLiabilities', label: 'Other Current Liabilities', section: 'balanceSheet', required: true },
  { key: 'otherNonCurrentLiabilities', label: 'Other Non-Current Liabilities', section: 'balanceSheet', required: true },
  // Balance Sheet — Assets
  { key: 'netFixedAssets', label: 'Net Fixed Assets', section: 'balanceSheet', required: true },
  { key: 'inventory', label: 'Inventory', section: 'balanceSheet', required: true },
  { key: 'tradeReceivables', label: 'Trade Receivables', section: 'balanceSheet', required: true },
  { key: 'cashAndBank', label: 'Cash and Bank', section: 'balanceSheet', required: true },
  { key: 'otherCurrentAssets', label: 'Other Current Assets', section: 'balanceSheet', required: true },
  { key: 'otherNonCurrentAssets', label: 'Other Non-Current Assets', section: 'balanceSheet', required: true },
  { key: 'intangibleAssets', label: 'Intangible Assets', section: 'balanceSheet', required: true },
  // Additional
  { key: 'scheduledPrincipalRepayment', label: 'Scheduled Principal Repayment', section: 'additional', required: false },
  { key: 'operatingCashFlow', label: 'Operating Cash Flow', section: 'additional', required: false },
  { key: 'capitalExpenditure', label: 'Capital Expenditure', section: 'additional', required: false },
  { key: 'openingReceivables', label: 'Opening Receivables', section: 'additional', required: false },
  { key: 'openingInventory', label: 'Opening Inventory', section: 'additional', required: false },
  { key: 'openingPayables', label: 'Opening Payables', section: 'additional', required: false },
  { key: 'prepaidExpenses', label: 'Prepaid Expenses (for Quick Ratio)', section: 'additional', required: false },
];

export interface ParsedSheetData {
  headers: string[];
  rows: Array<Record<string, string>>;
  sheetName: string;
}

export function validateSpreadsheetFile(file: File): string | null {
  const allowedExt = /\.(csv|xlsx|xls)$/i;
  if (!allowedExt.test(file.name)) {
    return 'Unsupported file type. Please upload a .csv, .xlsx, or .xls spreadsheet.';
  }
  if (file.size === 0) {
    return 'The uploaded file is empty.';
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return 'File exceeds the 10 MB upload limit.';
  }
  return null;
}

export async function parseSpreadsheetFile(file: File): Promise<ParsedSheetData> {
  const error = validateSpreadsheetFile(file);
  if (error) throw new Error(error);

  const buffer = await file.arrayBuffer();
  const workbook = XLSX.read(buffer, { type: 'array', cellDates: false });
  const sheetName = workbook.SheetNames[0];
  if (!sheetName) {
    throw new Error('Spreadsheet contains no worksheets.');
  }
  const sheet = workbook.Sheets[sheetName];
  const matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
    header: 1,
    defval: '',
    raw: false,
  });

  if (matrix.length < 2) {
    throw new Error('Spreadsheet must contain a header row and at least one data row.');
  }

  const rawHeaders = matrix[0].map((h, idx) => sanitizeText(h, 80) || `Column ${idx + 1}`);
  const rows: Array<Record<string, string>> = [];

  for (let i = 1; i < matrix.length; i++) {
    const r = matrix[i];
    if (!r || r.every((cell) => sanitizeText(cell) === '')) continue;
    const obj: Record<string, string> = {};
    rawHeaders.forEach((header, cIdx) => {
      obj[header] = sanitizeText(r[cIdx] ?? '', 200);
    });
    rows.push(obj);
  }

  if (rows.length === 0) {
    throw new Error('No populated data rows found beneath the header row.');
  }

  return { headers: rawHeaders, rows, sheetName };
}

export function autoMapStatementColumns(headers: string[]): Record<string, string> {
  const mapping: Record<string, string> = {};
  const usedHeaders = new Set<string>();
  const normalize = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');

  const fyHeader = headers.find((h) => {
    const n = normalize(h);
    return n.includes('financialyear') || n === 'fy' || n.includes('period') || n === 'year';
  });
  if (fyHeader) {
    mapping['financialYear'] = fyHeader;
    usedHeaders.add(fyHeader);
  }

  // Pass 1: exact normalized label/key matches only
  for (const field of STATEMENT_FIELD_DEFS) {
    const fNorm = normalize(field.label);
    const keyNorm = normalize(field.key);
    const exact = headers.find((h) => {
      if (usedHeaders.has(h)) return false;
      const hNorm = normalize(h);
      return hNorm === fNorm || hNorm === keyNorm;
    });
    if (exact) {
      mapping[field.key] = exact;
      usedHeaders.add(exact);
    }
  }

  // Pass 2: partial matches strictly against unclaimed headers (never reuse Inventory for Opening Inventory)
  for (const field of STATEMENT_FIELD_DEFS) {
    if (mapping[field.key]) continue;
    const fNorm = normalize(field.label);
    const partial = headers.find((h) => {
      if (usedHeaders.has(h)) return false;
      const hNorm = normalize(h);
      return hNorm.length >= 4 && (hNorm.includes(fNorm) || fNorm.includes(hNorm));
    });
    if (partial) {
      mapping[field.key] = partial;
      usedHeaders.add(partial);
    }
  }
  return mapping;
}

export interface ValidationIssue {
  severity: 'error' | 'warning';
  period?: string;
  field?: string;
  message: string;
}

export interface MappedStatementValidationResult {
  statements: FinancialStatement[];
  issues: ValidationIssue[];
  missingValues: Array<{ period: string; fieldLabel: string }>;
  duplicatePeriods: string[];
  unreconciledPeriods: Array<{ period: string; difference: number | null }>;
  hasBlockingErrors: boolean;
}

export function buildAndValidateStatements(
  rows: Array<Record<string, string>>,
  columnMapping: Record<string, string>,
  existingPeriods: string[] = []
): MappedStatementValidationResult {
  const issues: ValidationIssue[] = [];
  const missingValues: Array<{ period: string; fieldLabel: string }> = [];
  const duplicatePeriods: string[] = [];
  const unreconciledPeriods: Array<{ period: string; difference: number | null }> = [];
  const seenPeriods = new Set<string>();
  const statements: FinancialStatement[] = [];

  if (!columnMapping['financialYear']) {
    issues.push({
      severity: 'error',
      field: 'Financial Year',
      message: 'Map a column to Financial Year before validating or importing.',
    });
    return {
      statements: [],
      issues,
      missingValues,
      duplicatePeriods,
      unreconciledPeriods,
      hasBlockingErrors: true,
    };
  }

  rows.forEach((row, idx) => {
    const rawFy = sanitizeText(row[columnMapping['financialYear']] ?? '', 30);
    const fy = rawFy || `Row ${idx + 2}`;

    if (!rawFy) {
      issues.push({
        severity: 'error',
        period: fy,
        field: 'Financial Year',
        message: `Row ${idx + 2} is missing a Financial Year identifier.`,
      });
    }

    if (seenPeriods.has(fy.toLowerCase())) {
      duplicatePeriods.push(fy);
      issues.push({
        severity: 'error',
        period: fy,
        field: 'Financial Year',
        message: `Duplicate financial period "${fy}" detected inside the uploaded file.`,
      });
    } else {
      seenPeriods.add(fy.toLowerCase());
      if (existingPeriods.some((ep) => ep.toLowerCase() === fy.toLowerCase())) {
        issues.push({
          severity: 'warning',
          period: fy,
          field: 'Financial Year',
          message: `Period "${fy}" already exists in this company workspace. Confirming import will update it.`,
        });
      }
    }

    const pnl: Record<string, NullableNumber> = {};
    const balanceSheet: Record<string, NullableNumber> = {};
    const additional: Record<string, NullableNumber> = {};

    for (const def of STATEMENT_FIELD_DEFS) {
      const col = columnMapping[def.key];
      const rawCell = col ? row[col] : undefined;
      const parsed = col ? parseStrictNumber(rawCell) : null;

      if (parsed === null) {
        const hasRawText = Boolean(rawCell && rawCell.trim() !== '');
        if (def.required || hasRawText) {
          missingValues.push({ period: fy, fieldLabel: def.label });
          issues.push({
            severity: def.required ? 'error' : 'warning',
            period: fy,
            field: def.label,
            message: hasRawText
              ? `${fy}: "${def.label}" has non-numeric value "${rawCell}". Kept as missing (not coerced to zero).`
              : `${fy}: "${def.label}" is missing.`,
          });
        }
      }

      if (def.section === 'pnl') pnl[def.key] = parsed;
      else if (def.section === 'balanceSheet') balanceSheet[def.key] = parsed;
      else additional[def.key] = parsed;
    }

    const stmt: FinancialStatement = {
      id: `imp-${fy.toLowerCase().replace(/[^a-z0-9]/g, '-')}-${idx}`,
      financialYear: fy,
      pnl: {
        revenueFromOperations: pnl.revenueFromOperations ?? null,
        otherIncome: pnl.otherIncome ?? null,
        costOfGoodsSold: pnl.costOfGoodsSold ?? null,
        employeeExpenses: pnl.employeeExpenses ?? null,
        otherOperatingExpenses: pnl.otherOperatingExpenses ?? null,
        depreciation: pnl.depreciation ?? null,
        interest: pnl.interest ?? null,
        tax: pnl.tax ?? null,
      },
      balanceSheet: {
        capitalEquity: balanceSheet.capitalEquity ?? null,
        reserves: balanceSheet.reserves ?? null,
        longTermBorrowings: balanceSheet.longTermBorrowings ?? null,
        shortTermBorrowings: balanceSheet.shortTermBorrowings ?? null,
        tradePayables: balanceSheet.tradePayables ?? null,
        otherCurrentLiabilities: balanceSheet.otherCurrentLiabilities ?? null,
        otherNonCurrentLiabilities: balanceSheet.otherNonCurrentLiabilities ?? null,
        netFixedAssets: balanceSheet.netFixedAssets ?? null,
        inventory: balanceSheet.inventory ?? null,
        tradeReceivables: balanceSheet.tradeReceivables ?? null,
        cashAndBank: balanceSheet.cashAndBank ?? null,
        otherCurrentAssets: balanceSheet.otherCurrentAssets ?? null,
        otherNonCurrentAssets: balanceSheet.otherNonCurrentAssets ?? null,
        intangibleAssets: balanceSheet.intangibleAssets ?? null,
      },
      additional: {
        scheduledPrincipalRepayment: additional.scheduledPrincipalRepayment ?? null,
        operatingCashFlow: additional.operatingCashFlow ?? null,
        capitalExpenditure: additional.capitalExpenditure ?? null,
        openingReceivables: additional.openingReceivables ?? null,
        openingInventory: additional.openingInventory ?? null,
        openingPayables: additional.openingPayables ?? null,
      },
    };

    const bsDerived = deriveBalanceSheet(stmt.balanceSheet);
    if (bsDerived.isReconciled === false) {
      unreconciledPeriods.push({ period: fy, difference: bsDerived.difference });
      issues.push({
        severity: 'error',
        period: fy,
        field: 'Balance Sheet Reconciliation',
        message: `${fy}: Balance Sheet does not balance (Equity & Liabilities minus Assets = ₹${bsDerived.difference?.toLocaleString('en-IN')}).`,
      });
    } else if (bsDerived.isReconciled === null) {
      unreconciledPeriods.push({ period: fy, difference: null });
    }

    statements.push(stmt);
  });

  const withAutoOpenings = applyAutoOpeningBalances(statements);
  const hasBlockingErrors = issues.some((i) => i.severity === 'error');
  return {
    statements: withAutoOpenings,
    issues,
    missingValues,
    duplicatePeriods,
    unreconciledPeriods,
    hasBlockingErrors,
  };
}

/**
 * Automatically pull missing Opening Receivables, Inventory, and Payables
 * from the immediately preceding financial year's closing balances (when available).
 * Explicitly entered opening balances always take precedence.
 */
export function applyAutoOpeningBalances(statements: FinancialStatement[]): FinancialStatement[] {
  const sorted = [...statements].sort((a, b) => a.financialYear.localeCompare(b.financialYear));
  const byFy = new Map<string, FinancialStatement>();
  for (let i = 0; i < sorted.length; i++) {
    const curr = sorted[i];
    const prev = i > 0 ? sorted[i - 1] : null;
    if (!prev) {
      byFy.set(curr.id, curr);
      continue;
    }
    byFy.set(curr.id, {
      ...curr,
      additional: {
        ...curr.additional,
        openingReceivables:
          curr.additional.openingReceivables ?? prev.balanceSheet.tradeReceivables ?? null,
        openingInventory:
          curr.additional.openingInventory ?? prev.balanceSheet.inventory ?? null,
        openingPayables:
          curr.additional.openingPayables ?? prev.balanceSheet.tradePayables ?? null,
      },
    });
  }
  return statements.map((s) => byFy.get(s.id) ?? s);
}

export function revalidateStatements(
  statements: FinancialStatement[],
  existingPeriods: string[] = []
): MappedStatementValidationResult {
  const issues: ValidationIssue[] = [];
  const missingValues: Array<{ period: string; fieldLabel: string }> = [];
  const duplicatePeriods: string[] = [];
  const unreconciledPeriods: Array<{ period: string; difference: number | null }> = [];
  const seen = new Set<string>();

  for (const s of statements) {
    const fy = sanitizeText(s.financialYear, 30);
    if (!fy) {
      issues.push({
        severity: 'error',
        field: 'Financial Year',
        message: 'Financial Year cannot be empty.',
      });
    } else if (seen.has(fy.toLowerCase())) {
      duplicatePeriods.push(fy);
      issues.push({
        severity: 'error',
        period: fy,
        field: 'Financial Year',
        message: `Duplicate financial period "${fy}" detected inside the uploaded file.`,
      });
    } else {
      seen.add(fy.toLowerCase());
      if (existingPeriods.some((ep) => ep.toLowerCase() === fy.toLowerCase())) {
        issues.push({
          severity: 'warning',
          period: fy,
          field: 'Financial Year',
          message: `Period "${fy}" already exists in this company workspace. Confirming import will update it.`,
        });
      }
    }

    for (const def of STATEMENT_FIELD_DEFS) {
      const val = (s[def.section] as unknown as Record<string, NullableNumber | undefined>)[def.key];
      if (val === null || val === undefined) {
        if (def.required) {
          missingValues.push({ period: fy || 'Unnamed', fieldLabel: def.label });
          issues.push({
            severity: 'error',
            period: fy || 'Unnamed',
            field: def.label,
            message: `${fy || 'Unnamed'}: "${def.label}" is missing.`,
          });
        }
      }
    }

    const bs = deriveBalanceSheet(s.balanceSheet);
    if (bs.isReconciled === false) {
      unreconciledPeriods.push({ period: fy || 'Unnamed', difference: bs.difference });
      issues.push({
        severity: 'error',
        period: fy || 'Unnamed',
        field: 'Balance Sheet Reconciliation',
        message: `${fy || 'Unnamed'}: Balance Sheet does not balance (E&L minus Assets = INR ${bs.difference?.toLocaleString('en-IN')}).`,
      });
    } else if (bs.isReconciled === null) {
      unreconciledPeriods.push({ period: fy || 'Unnamed', difference: null });
    }
  }

  return {
    statements: applyAutoOpeningBalances(statements),
    issues,
    missingValues,
    duplicatePeriods,
    unreconciledPeriods,
    hasBlockingErrors: issues.some((i) => i.severity === 'error'),
  };
}

function isValidIsoCalendarDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const dt = new Date(Date.UTC(year, month - 1, day));
  return (
    dt.getUTCFullYear() === year &&
    dt.getUTCMonth() === month - 1 &&
    dt.getUTCDate() === day
  );
}

export function parseInvoiceCsvRows(
  rows: Array<Record<string, string>>,
  type: 'debtor' | 'creditor'
): { invoices: InvoiceRecord[]; errors: string[] } {
  const errors: string[] = [];
  const invoices: InvoiceRecord[] = [];
  const normalize = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');

  const findVal = (row: Record<string, string>, keys: string[]) => {
    for (const [col, val] of Object.entries(row)) {
      const n = normalize(col);
      if (keys.some((k) => n.includes(k))) return val;
    }
    return '';
  };

  rows.forEach((row, idx) => {
    const name = sanitizeText(
      findVal(row, ['customer', 'supplier', 'party', 'name', 'counterparty']),
      120
    );
    const invNo = sanitizeText(findVal(row, ['invoiceno', 'invoicenumber', 'invno', 'bill']), 50);
    const invDate = sanitizeText(findVal(row, ['invoicedate', 'billdate', 'date']), 20);
    const dueDate = sanitizeText(findVal(row, ['duedate', 'maturity']), 20);
    const amountRaw = findVal(row, ['outstanding', 'amount', 'balance']);
    const amount = parseStrictNumber(amountRaw);

    if (!name || !invNo || !invDate || !dueDate || amount === null || amount < 0) {
      errors.push(`Row ${idx + 2}: Incomplete or invalid invoice fields (${name || 'No Party'}, ${invNo || 'No Inv#'}).`);
      return;
    }
    if (!isValidIsoCalendarDate(invDate) || !isValidIsoCalendarDate(dueDate)) {
      errors.push(`Row ${idx + 2}: Dates must use valid YYYY-MM-DD format (${invDate}, ${dueDate}).`);
      return;
    }
    if (dueDate < invDate) {
      errors.push(`Row ${idx + 2}: Due date (${dueDate}) cannot precede invoice date (${invDate}).`);
      return;
    }

    invoices.push({
      id: `${type}-imp-${Date.now()}-${idx}`,
      type,
      counterpartyName: name,
      invoiceNumber: invNo,
      invoiceDate: invDate,
      dueDate,
      outstandingAmount: amount,
    });
  });

  return { invoices, errors };
}

export function buildStatementCsvTemplate(sampleStatements?: FinancialStatement[]): string {
  const headers = ['Financial Year', ...STATEMENT_FIELD_DEFS.map((f) => f.label)];
  const rows: Array<Array<string | number | null>> = [];

  if (sampleStatements && sampleStatements.length > 0) {
    for (const s of sampleStatements) {
      rows.push([
        s.financialYear,
        ...STATEMENT_FIELD_DEFS.map((f) => {
          if (f.section === 'pnl') return s.pnl[f.key as keyof typeof s.pnl] ?? '';
          if (f.section === 'balanceSheet')
            return s.balanceSheet[f.key as keyof typeof s.balanceSheet] ?? '';
          return s.additional[f.key as keyof typeof s.additional] ?? '';
        }),
      ]);
    }
  } else {
    rows.push(['FY 2024-25', ...STATEMENT_FIELD_DEFS.map(() => '')]);
    rows.push(['FY 2025-26', ...STATEMENT_FIELD_DEFS.map(() => '')]);
  }

  return [
    headers.map(escapeCsvCell).join(','),
    ...rows.map((r) => r.map((cell) => escapeCsvCell(cell)).join(',')),
  ].join('\n');
}

export function downloadStatementExcelTemplate(
  fileName: string,
  sampleStatements?: FinancialStatement[]
) {
  const headers = ['Financial Year', ...STATEMENT_FIELD_DEFS.map((f) => f.label)];
  const aoa: Array<Array<string | number>> = [headers];
  if (sampleStatements && sampleStatements.length > 0) {
    for (const s of sampleStatements) {
      aoa.push([
        s.financialYear,
        ...STATEMENT_FIELD_DEFS.map((f) => {
          const val =
            f.section === 'pnl'
              ? s.pnl[f.key as keyof typeof s.pnl]
              : f.section === 'balanceSheet'
              ? s.balanceSheet[f.key as keyof typeof s.balanceSheet]
              : s.additional[f.key as keyof typeof s.additional];
          return typeof val === 'number' ? val : '';
        }),
      ]);
    }
  } else {
    aoa.push(['FY 2024-25', ...STATEMENT_FIELD_DEFS.map(() => '')]);
    aoa.push(['FY 2025-26', ...STATEMENT_FIELD_DEFS.map(() => '')]);
  }

  const ws = XLSX.utils.aoa_to_sheet(aoa);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Financial_Statements');
  XLSX.writeFile(wb, fileName);
}

export function buildInvoiceCsvTemplate(type: 'debtor' | 'creditor'): string {
  const label = type === 'debtor' ? 'Customer Name' : 'Supplier Name';
  const headers = [label, 'Invoice Number', 'Invoice Date', 'Due Date', 'Outstanding Amount'];
  const sample =
    type === 'debtor'
      ? ['Sample Auto Components Ltd', 'INV-2026-001', '2026-02-10', '2026-03-12', '450000']
      : ['Sample Steel Traders', 'BILL-881', '2026-02-18', '2026-03-20', '310000'];

  return [headers.map(escapeCsvCell).join(','), sample.map(escapeCsvCell).join(',')].join('\n');
}
