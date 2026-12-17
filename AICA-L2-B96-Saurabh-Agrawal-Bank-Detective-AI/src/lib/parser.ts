import Papa from 'papaparse';
import * as XLSX from 'xlsx';
import type { ExtractedTransaction, LedgerEntry } from '../types/finance.ts';
import { extractTransactionsFromRawRows } from './gemini.ts';

const MONTHS: Record<string, string> = {
  jan: '01',
  feb: '02',
  mar: '03',
  apr: '04',
  may: '05',
  jun: '06',
  jul: '07',
  aug: '08',
  sep: '09',
  sept: '09',
  oct: '10',
  nov: '11',
  dec: '12',
};

export function normalizeIndianDate(raw: unknown): string {
  if (raw == null || raw === '') return '';

  // Excel serial date
  if (typeof raw === 'number' && raw > 25000 && raw < 80000) {
    const utcDays = Math.floor(raw - 25569);
    const d = new Date(utcDays * 86400 * 1000);
    if (!Number.isNaN(d.getTime())) {
      return d.toISOString().slice(0, 10);
    }
  }

  const s = String(raw).trim();
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) {
    return s.slice(0, 10);
  }

  // DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY or DD/MM/YY
  const slashMatch = s.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2,4})/);
  if (slashMatch) {
    const dd = slashMatch[1].padStart(2, '0');
    const mm = slashMatch[2].padStart(2, '0');
    let yyyy = slashMatch[3];
    if (yyyy.length === 2) {
      yyyy = Number(yyyy) > 50 ? `19${yyyy}` : `20${yyyy}`;
    }
    return `${yyyy}-${mm}-${dd}`;
  }

  // DD MMM YYYY or DD-MMM-YY (e.g. 14 Oct 2026 or 14-Oct-26)
  const textMonthMatch = s.match(
    /^(\d{1,2})[\s\-/]([A-Za-z]{3,4})[\s\-/](\d{2,4})/
  );
  if (textMonthMatch) {
    const dd = textMonthMatch[1].padStart(2, '0');
    const mm = MONTHS[textMonthMatch[2].toLowerCase()] || '01';
    let yyyy = textMonthMatch[3];
    if (yyyy.length === 2) {
      yyyy = Number(yyyy) > 50 ? `19${yyyy}` : `20${yyyy}`;
    }
    return `${yyyy}-${mm}-${dd}`;
  }

  const fallback = new Date(s);
  if (!Number.isNaN(fallback.getTime())) {
    return fallback.toISOString().slice(0, 10);
  }
  return '';
}

export function parseAmount(raw: unknown): number {
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? Math.abs(raw) : 0;
  }
  if (raw == null) return 0;
  const cleaned = String(raw)
    .replace(/[₹$€£,\s]/g, '')
    .replace(/(CR|DR)$/i, '')
    .trim();
  if (!cleaned || cleaned === '-' || cleaned === '--') return 0;
  const num = Number.parseFloat(cleaned);
  return Number.isFinite(num) ? Math.abs(num) : 0;
}

export function parseSignedBalance(raw: unknown): number {
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? raw : 0;
  }
  if (raw == null) return 0;
  const str = String(raw).trim();
  const isDr = /\bDR\b/i.test(str) || str.startsWith('-');
  const cleaned = str
    .replace(/[₹$€£,\s]/g, '')
    .replace(/(CR|DR)$/i, '')
    .trim();
  const num = Number.parseFloat(cleaned);
  if (!Number.isFinite(num)) return 0;
  return isDr ? -Math.abs(num) : num;
}

function findHeaderRowIndex(matrix: unknown[][]): number {
  const keywords = ['date', 'narration', 'particular', 'description', 'debit', 'withdrawal', 'credit', 'deposit', 'balance'];
  for (let i = 0; i < Math.min(matrix.length, 30); i++) {
    const rowText = (matrix[i] || []).map((c) => String(c ?? '').toLowerCase()).join(' | ');
    let hits = 0;
    for (const kw of keywords) {
      if (rowText.includes(kw)) hits++;
    }
    if (hits >= 3) return i;
  }
  return 0;
}

function detectBankFromMatrix(matrix: unknown[][]): string {
  const topText = matrix
    .slice(0, 12)
    .flat()
    .map((c) => String(c ?? ''))
    .join(' ')
    .toUpperCase();
  if (topText.includes('HDFC')) return 'HDFC Bank';
  if (topText.includes('ICICI')) return 'ICICI Bank';
  if (topText.includes('STATE BANK') || topText.includes('SBI')) return 'State Bank of India (SBI)';
  if (topText.includes('AXIS')) return 'Axis Bank';
  if (topText.includes('KOTAK')) return 'Kotak Mahindra Bank';
  if (topText.includes('INDUSIND')) return 'IndusInd Bank';
  if (topText.includes('YES BANK')) return 'Yes Bank';
  return 'Indian Bank Statement';
}

function mapRowObjectsToTransactions(
  rows: Array<Record<string, unknown>>
): ExtractedTransaction[] {
  if (rows.length === 0) return [];
  const sampleKeys = Object.keys(rows[0]);

  const findKey = (patterns: RegExp[]) =>
    sampleKeys.find((k) => patterns.some((p) => p.test(k.trim())));

  const dateKey = findKey([/^tx.?date$/i, /tran.*date/i, /txn.*date/i, /^date$/i, /value.*date/i]);
  const descKey = findKey([/narration/i, /particular/i, /description/i, /remark/i, /detail/i]);
  const refKey = findKey([/chq/i, /cheque/i, /ref/i, /utr/i, /instrument/i]);
  const debitKey = findKey([/withdrawal/i, /debit/i, /^dr$/i, /dr\.?\s*amt/i, /paid\s*out/i]);
  const creditKey = findKey([/deposit/i, /credit/i, /^cr$/i, /cr\.?\s*amt/i, /paid\s*in/i]);
  const amountKey = findKey([/^amount$/i, /txn\s*amt/i]);
  const typeKey = findKey([/^type$/i, /dr\/cr/i, /cr\/dr/i]);
  const balanceKey = findKey([/closing/i, /balance/i, /^bal$/i]);

  if (!dateKey || !descKey) return [];

  const extracted: ExtractedTransaction[] = [];
  for (const row of rows) {
    const txDate = normalizeIndianDate(row[dateKey]);
    const description = String(row[descKey] ?? '').trim();
    if (!txDate || !description) continue;
    if (/opening balance|closing balance|total|statement summary/i.test(description)) {
      continue;
    }

    let debit = debitKey ? parseAmount(row[debitKey]) : 0;
    let credit = creditKey ? parseAmount(row[creditKey]) : 0;

    if (!debitKey && !creditKey && amountKey) {
      const amt = parseAmount(row[amountKey]);
      const typeVal = typeKey ? String(row[typeKey] ?? '').toUpperCase() : '';
      if (typeVal.includes('CR')) {
        credit = amt;
      } else if (typeVal.includes('DR')) {
        debit = amt;
      } else if (Number(row[amountKey]) < 0) {
        debit = amt;
      } else {
        credit = amt;
      }
    }

    if (debit === 0 && credit === 0) continue;

    extracted.push({
      txDate,
      description,
      referenceNo: refKey ? String(row[refKey] ?? '').trim() : '',
      debit,
      credit,
      balance: balanceKey ? parseSignedBalance(row[balanceKey]) : 0,
      category: 'Other Income & Expenses',
      counterparty: 'Unassigned',
      isGstRelated: false,
      gstType: '',
      confidence: 0.9,
    });
  }

  return extracted;
}

export async function parseSpreadsheetOrCsv(
  buffer: Buffer,
  fileName: string,
  bankHint?: string
) {
  const lower = fileName.toLowerCase();
  let matrix: unknown[][] = [];

  if (lower.endsWith('.csv')) {
    const text = buffer.toString('utf8');
    const parsed = Papa.parse<string[]>(text, {
      skipEmptyLines: true,
    });
    matrix = parsed.data;
  } else {
    const workbook = XLSX.read(buffer, { type: 'buffer' });
    const firstSheetName = workbook.SheetNames[0];
    const sheet = workbook.Sheets[firstSheetName];
    matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, defval: '' });
  }

  const headerIdx = findHeaderRowIndex(matrix);
  const bankName = bankHint || detectBankFromMatrix(matrix);
  const headers = (matrix[headerIdx] || []).map((h, i) =>
    String(h ?? '').trim() || `Col_${i}`
  );

  const objectRows: Array<Record<string, unknown>> = [];
  for (let r = headerIdx + 1; r < matrix.length; r++) {
    const rowArr = matrix[r] || [];
    if (rowArr.every((cell) => String(cell ?? '').trim() === '')) continue;
    const obj: Record<string, unknown> = {};
    for (let c = 0; c < headers.length; c++) {
      obj[headers[c]] = rowArr[c] ?? '';
    }
    objectRows.push(obj);
  }

  let transactions = mapRowObjectsToTransactions(objectRows);
  if (transactions.length === 0 && objectRows.length > 0) {
    transactions = await extractTransactionsFromRawRows(objectRows, bankName);
  }

  // Sort chronologically if balances exist
  if (transactions.length > 1 && transactions[0].txDate > transactions[transactions.length - 1].txDate) {
    transactions = [...transactions].reverse();
  }

  const first = transactions[0];
  const last = transactions[transactions.length - 1];
  const openingBalance = first
    ? Number((first.balance - first.credit + first.debit).toFixed(2))
    : 0;

  return {
    bankName,
    accountNumberMasked: 'XXXX0000',
    periodStart: first?.txDate || '',
    periodEnd: last?.txDate || '',
    openingBalance,
    closingBalance: last?.balance ?? 0,
    transactions,
  };
}

export function parseAccountingLedgerFile(
  buffer: Buffer,
  fileName: string
): LedgerEntry[] {
  const lower = fileName.toLowerCase();
  let matrix: unknown[][] = [];

  if (lower.endsWith('.csv')) {
    const parsed = Papa.parse<string[]>(buffer.toString('utf8'), {
      skipEmptyLines: true,
    });
    matrix = parsed.data;
  } else {
    const workbook = XLSX.read(buffer, { type: 'buffer' });
    const sheet = workbook.Sheets[workbook.SheetNames[0]];
    matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, defval: '' });
  }

  const headerIdx = findHeaderRowIndex(matrix);
  const headers = (matrix[headerIdx] || []).map((h, i) =>
    String(h ?? '').trim() || `Col_${i}`
  );

  const entries: LedgerEntry[] = [];
  for (let r = headerIdx + 1; r < matrix.length; r++) {
    const row = matrix[r] || [];
    const obj: Record<string, unknown> = {};
    for (let c = 0; c < headers.length; c++) {
      obj[headers[c]] = row[c] ?? '';
    }

    const keys = Object.keys(obj);
    const findKey = (patterns: RegExp[]) =>
      keys.find((k) => patterns.some((p) => p.test(k.trim())));

    const dateKey = findKey([/date/i]);
    const partKey = findKey([/particular/i, /narration/i, /description/i, /ledger/i, /party/i]);
    const vchKey = findKey([/vch/i, /voucher/i, /ref/i, /chq/i, /no/i]);
    const debitKey = findKey([/debit/i, /dr/i, /deposit/i, /receipt/i]);
    const creditKey = findKey([/credit/i, /cr/i, /withdrawal/i, /payment/i]);

    if (!dateKey || !partKey) continue;
    const txDate = normalizeIndianDate(obj[dateKey]);
    const particulars = String(obj[partKey] ?? '').trim();
    if (!txDate || !particulars) continue;
    if (/opening balance|closing balance|total/i.test(particulars)) continue;

    const debit = debitKey ? parseAmount(obj[debitKey]) : 0;
    const credit = creditKey ? parseAmount(obj[creditKey]) : 0;
    if (debit === 0 && credit === 0) continue;

    entries.push({
      txDate,
      particulars,
      voucherNo: vchKey ? String(obj[vchKey] ?? '').trim() : '',
      debit,
      credit,
    });
  }

  return entries;
}
