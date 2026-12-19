import * as XLSX from 'xlsx';
import { DisplayUnit, FinancialStatement, NullableNumber } from '../types/financial';
import { parseStrictNumber, sanitizeText, UNIT_DIVISOR } from '../utils/formatters';
import { deriveBalanceSheet, derivePnL } from './financialEngine';
import { MAX_UPLOAD_BYTES } from './validationEngine';

export interface ScreenerParsedSection {
  periods: string[]; // Normalized FY labels sorted chronologically ascending, e.g., "FY 2024-25"
  rows: Map<string, Array<number | null>>; // Normalized row key -> values aligned with periods
  rawLabels: Map<string, string>;
  totalRows: Array<{ label: string; values: Array<number | null> }>; // Preserves duplicate "Total" rows in order
}

export interface ScreenerParsedWorkbook {
  companyName: string | null;
  sheetName: string;
  detectedPeriods: string[];
  pnl: ScreenerParsedSection;
  balanceSheet: ScreenerParsedSection;
  cashFlow: ScreenerParsedSection;
  defaultUnit: DisplayUnit;
  unitHintNote: string | null;
  ignoredSections: string[];
  skippedColumns: string[];
}

export interface ScreenerBuildOptions {
  selectedPeriods: string[];
  sourceUnit: DisplayUnit;
  debtPlacement: 'longTerm' | 'shortTerm';
}

export interface ScreenerSourceCheck {
  financialYear: string;
  rawSalesInr: number | null;
  mappedSalesInr: number | null;
  rawPbtInr: number | null;
  mappedPbtInr: number | null;
  pbtDiffInr: number | null;
  rawPatInr: number | null;
  mappedPatInr: number | null;
  patDiffInr: number | null;
  rawBsTotalInr: number | null;
  mappedLiabInr: number | null;
  mappedAssetsInr: number | null;
  bsDiffInr: number | null;
  inventorySignConvention: 'subtract' | 'add' | 'not-applicable';
  status: 'match' | 'variance' | 'partial';
}

export interface ScreenerMappingResult {
  statements: FinancialStatement[];
  mappingNotes: string[];
  condensedWarnings: string[];
  sourceChecks: ScreenerSourceCheck[];
}

function normalizeLabel(raw: unknown): string {
  return sanitizeText(raw, 120)
    .toLowerCase()
    .replace(/%/g, ' pct ')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function isSectionMarker(label: string):
  | 'pnl'
  | 'quarters'
  | 'balanceSheet'
  | 'cashFlow'
  | 'price'
  | 'derived'
  | 'meta'
  | null {
  if (!label) return null;
  if (label === 'profit loss' || label.startsWith('profit and loss') || label === 'p l') return 'pnl';
  if (label === 'quarters' || label.startsWith('quarterly')) return 'quarters';
  if (label === 'balance sheet') return 'balanceSheet';
  if (label.startsWith('cash flow')) return 'cashFlow';
  if (label === 'price' || label.startsWith('price ')) return 'price';
  if (label === 'derived' || label.startsWith('derived ')) return 'derived';
  if (label === 'meta' || label.startsWith('meta ')) return 'meta';
  return null;
}

/**
 * Convert Excel serial date, ISO date, DD/MM/YYYY, "Mar-25" / "March 2025", or "FY 2024-25"
 * into Indian FY label "FY YYYY-YY". Skips TTM / YTD / invalid values safely.
 */
export function parseScreenerPeriodLabel(raw: unknown): string | null {
  if (raw === null || raw === undefined || raw === '') return null;

  let year: number | null = null;
  let month: number | null = null;

  if (typeof raw === 'number' && Number.isFinite(raw) && raw > 20000 && raw < 80000) {
    // Excel 1900 serial date (days since 1899-12-30)
    const dt = new Date(Date.UTC(1899, 11, 30) + Math.round(raw) * 86400000);
    year = dt.getUTCFullYear();
    month = dt.getUTCMonth() + 1;
  } else if (raw instanceof Date && !Number.isNaN(raw.getTime())) {
    year = raw.getFullYear();
    month = raw.getMonth() + 1;
  } else {
    const str = sanitizeText(raw, 40);
    if (!str) return null;
    if (/^(ttm|ytd|latest|trailing|estimate|proj)/i.test(str)) return null;

    // ISO YYYY-MM-DD or YYYY/MM/DD
    const iso = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/.exec(str);
    if (iso) {
      year = Number(iso[1]);
      month = Number(iso[2]);
    } else {
      // Indian DD-MM-YYYY or DD/MM/YYYY
      const dmy = /^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/.exec(str);
      if (dmy) {
        const d = Number(dmy[1]);
        const m = Number(dmy[2]);
        const y = Number(dmy[3]);
        if (m >= 1 && m <= 12 && d >= 1 && d <= 31) {
          year = y;
          month = m;
        }
      } else {
        // Mar-25, Mar 2025, March 2025, Dec-24
        const mon = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-/'.,]*(\d{2,4})$/i.exec(str);
        if (mon) {
          const mMap: Record<string, number> = {
            jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
            jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12,
          };
          month = mMap[mon[1].toLowerCase().slice(0, 3)];
          const yNum = Number(mon[2]);
          year = yNum < 100 ? 2000 + yNum : yNum;
        } else {
          // Already FY YYYY-YY format
          const fy = /^FY\s*(\d{4})\s*[-/]\s*(\d{2,4})$/i.exec(str);
          if (fy) {
            const endShort = fy[2].slice(-2);
            return `FY ${fy[1]}-${endShort}`;
          }
        }
      }
    }
  }

  if (year === null || month === null || month < 1 || month > 12 || year < 1990 || year > 2100) {
    return null;
  }
  // Indian FY runs Apr–Mar: Jan–Mar belong to FY (year-1)-(yy), Apr–Dec to FY year-(yy+1)
  if (month <= 3) {
    const startYear = year - 1;
    return `FY ${startYear}-${String(year).slice(-2)}`;
  }
  const endYear = year + 1;
  return `FY ${year}-${String(endYear).slice(-2)}`;
}

function fySortKey(label: string): number {
  const m = /(\d{4})/.exec(label);
  return m ? Number(m[1]) : 0;
}

function emptySection(): ScreenerParsedSection {
  return { periods: [], rows: new Map(), rawLabels: new Map(), totalRows: [] };
}

function parseSectionFromMatrix(
  matrix: unknown[][],
  startRow: number,
  endRow: number,
  skippedColumns: Set<string>
): ScreenerParsedSection {
  const section = emptySection();

  let headerRowIdx = -1;
  let foundCols: Array<{ colIdx: number; label: string }> = [];

  for (let r = startRow; r < Math.min(endRow, startRow + 8); r++) {
    const row = matrix[r] ?? [];
    const firstCell = normalizeLabel(row[0]);
    const cols: Array<{ colIdx: number; label: string }> = [];
    const seenInRow = new Set<string>();

    for (let c = 1; c < row.length; c++) {
      const rawCell = row[c];
      if (rawCell === null || rawCell === undefined || String(rawCell).trim() === '') continue;
      const label = parseScreenerPeriodLabel(rawCell);
      if (!label) {
        if (firstCell.includes('report date')) {
          skippedColumns.add(sanitizeText(rawCell, 32));
        }
        continue;
      }
      if (!seenInRow.has(label)) {
        seenInRow.add(label);
        cols.push({ colIdx: c, label });
      }
    }

    if ((firstCell.includes('report date') && cols.length >= 1) || cols.length >= 2) {
      headerRowIdx = r;
      foundCols = cols;
      break;
    }
  }

  if (headerRowIdx < 0 || foundCols.length === 0) return section;

  // Sort columns chronologically ascending so newest years are always last
  const sortedCols = [...foundCols].sort((a, b) => fySortKey(a.label) - fySortKey(b.label));
  section.periods = sortedCols.map((p) => p.label);

  for (let r = headerRowIdx + 1; r < endRow; r++) {
    const row = matrix[r] ?? [];
    const rawLabel = sanitizeText(row[0], 120);
    const key = normalizeLabel(rawLabel);
    if (!key || key === 'report date') continue;

    // Defensive guard: never read into another section marker
    if (isSectionMarker(key) !== null) break;

    const values = sortedCols.map((p) => parseStrictNumber(row[p.colIdx]));
    if (!values.some((v) => v !== null)) continue;

    // Preserve duplicate "Total" rows in order (BS Total E&L vs Total Assets)
    if (key === 'total' || key === 'total liabilities' || key === 'total assets' || key === 'total equity and liabilities') {
      section.totalRows.push({ label: rawLabel, values });
    }

    // Do not overwrite an earlier valid row with a duplicate label (e.g. memo / repeated rows)
    if (!section.rows.has(key)) {
      section.rows.set(key, values);
      section.rawLabels.set(key, rawLabel);
    }
  }

  return section;
}

function detectUnitHint(matrix: unknown[][], maxRows: number): { unit: DisplayUnit; note: string | null } {
  for (let r = 0; r < Math.min(matrix.length, maxRows); r++) {
    const joined = (matrix[r] ?? [])
      .slice(0, 6)
      .map((cell) => sanitizeText(cell, 80).toLowerCase())
      .join(' ');
    if (/\b(in lakhs|rs\.?\s*lakhs|inr lakhs|₹\s*lakhs|in lacs)\b/.test(joined)) {
      return { unit: 'lakhs', note: 'Detected "Lakhs" unit hint in sheet header.' };
    }
    if (/\b(in crores|rs\.?\s*cr|rs\.?\s*crores|inr crores|₹\s*cr)\b/.test(joined)) {
      return { unit: 'crores', note: 'Detected "Crores" unit hint in sheet header.' };
    }
    if (/\b(in rupees|exact inr|amount in rs\.?$|in inr$)\b/.test(joined)) {
      return { unit: 'rupees', note: 'Detected "Rupees" unit hint in sheet header.' };
    }
  }
  return {
    unit: 'crores',
    note: 'Defaulting to ₹ Crores (standard Screener.in Data Sheet export). Confirm below if your file uses Lakhs or exact Rupees.',
  };
}

/**
 * Pure parser for official Screener.in Export-to-Excel (.xlsx) Data Sheet matrix.
 * Strictly isolates annual P&L, Balance Sheet, and Cash Flow blocks so QUARTERS,
 * PRICE, DERIVED, and META rows never overwrite annual figures.
 */
export function parseScreenerSheetMatrix(
  matrix: unknown[][],
  sheetName = 'Data Sheet'
): ScreenerParsedWorkbook {
  let companyName: string | null = null;
  const markers: Array<{ kind: NonNullable<ReturnType<typeof isSectionMarker>>; row: number }> = [];

  for (let r = 0; r < matrix.length; r++) {
    const row = matrix[r] ?? [];
    const label = normalizeLabel(row[0]);
    if (label === 'company name' && row[1] && !companyName) {
      companyName = sanitizeText(row[1], 160);
    }
    const marker = isSectionMarker(label);
    if (marker) {
      markers.push({ kind: marker, row: r });
    }
  }

  const pnlMarker = markers.find((m) => m.kind === 'pnl');
  const bsMarker = markers.find((m) => m.kind === 'balanceSheet');
  const cfMarker = markers.find((m) => m.kind === 'cashFlow');

  if (!pnlMarker || !bsMarker) {
    throw new Error(
      'Could not find "PROFIT & LOSS" and "BALANCE SHEET" sections. Please upload an official Screener.in Export-to-Excel (.xlsx) workbook containing a "Data Sheet" tab.'
    );
  }

  const nextRowAfter = (currentRow: number): number => {
    const next = markers.find((m) => m.row > currentRow);
    return next ? next.row : matrix.length;
  };

  const skippedColumns = new Set<string>();
  const pnl = parseSectionFromMatrix(
    matrix,
    pnlMarker.row + 1,
    nextRowAfter(pnlMarker.row),
    skippedColumns
  );
  const balanceSheet = parseSectionFromMatrix(
    matrix,
    bsMarker.row + 1,
    nextRowAfter(bsMarker.row),
    skippedColumns
  );
  const cashFlow = cfMarker
    ? parseSectionFromMatrix(
        matrix,
        cfMarker.row + 1,
        nextRowAfter(cfMarker.row),
        skippedColumns
      )
    : emptySection();

  const ignoredSections = Array.from(
    new Set(
      markers
        .filter((m) => m.kind === 'quarters' || m.kind === 'price' || m.kind === 'derived' || m.kind === 'meta')
        .map((m) => m.kind.toUpperCase())
    )
  );

  // Union detected periods sorted chronologically ascending
  const allPeriods = Array.from(new Set([...pnl.periods, ...balanceSheet.periods])).sort(
    (a, b) => fySortKey(a) - fySortKey(b)
  );
  if (allPeriods.length === 0) {
    throw new Error('No annual financial year columns were detected inside the Screener sheet.');
  }

  const unitHint = detectUnitHint(matrix, pnlMarker.row);

  return {
    companyName,
    sheetName,
    detectedPeriods: allPeriods,
    pnl,
    balanceSheet,
    cashFlow,
    defaultUnit: unitHint.unit,
    unitHintNote: unitHint.note,
    ignoredSections,
    skippedColumns: Array.from(skippedColumns),
  };
}

export async function parseScreenerExcelFile(file: File): Promise<ScreenerParsedWorkbook> {
  if (!/\.(xlsx|xls)$/i.test(file.name)) {
    throw new Error('Unsupported file type. Please upload a Screener.in .xlsx or .xls export.');
  }
  if (file.size === 0) {
    throw new Error('The uploaded file is empty.');
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error('File exceeds the 10 MB upload limit.');
  }

  const buffer = await file.arrayBuffer();
  const workbook = XLSX.read(buffer, { type: 'array', cellDates: false });

  // Prefer official "Data Sheet" tab; otherwise search remaining tabs
  const preferredName = workbook.SheetNames.find(
    (name) => name.trim().toLowerCase() === 'data sheet'
  );
  const candidateNames = preferredName
    ? [preferredName, ...workbook.SheetNames.filter((n) => n !== preferredName)]
    : workbook.SheetNames;

  let lastError: Error | null = null;
  for (const sheetName of candidateNames) {
    const sheet = workbook.Sheets[sheetName];
    const matrix = XLSX.utils.sheet_to_json<unknown[]>(sheet, {
      header: 1,
      defval: '',
      raw: true,
    });
    try {
      return parseScreenerSheetMatrix(matrix, sheetName);
    } catch (err) {
      lastError = err instanceof Error ? err : new Error('Unable to parse sheet.');
    }
  }

  throw lastError ?? new Error('Unable to detect Screener.in Data Sheet format.');
}

function getRowVal(
  section: ScreenerParsedSection,
  period: string,
  aliases: string[]
): number | null {
  const colIdx = section.periods.indexOf(period);
  if (colIdx < 0) return null;
  for (const alias of aliases) {
    const arr = section.rows.get(alias);
    if (arr && arr[colIdx] !== null && arr[colIdx] !== undefined) {
      return arr[colIdx];
    }
  }
  return null;
}

function getTotalVal(
  section: ScreenerParsedSection,
  period: string,
  index: 'first' | 'last'
): number | null {
  const colIdx = section.periods.indexOf(period);
  if (colIdx < 0 || section.totalRows.length === 0) return null;
  const target =
    index === 'first'
      ? section.totalRows[0]
      : section.totalRows[section.totalRows.length - 1];
  const val = target.values[colIdx];
  return val !== undefined ? val : null;
}

function scale(val: number | null, factor: number): NullableNumber {
  if (val === null || !Number.isFinite(val)) return null;
  return Math.round(val * factor);
}

/**
 * Cleanly replace prior Screener-imported statements (scr-* IDs) while keeping
 * manually entered or standard CSV/Excel statements untouched.
 */
export function mergeScreenerStatements(
  existingStatements: FinancialStatement[],
  incomingStatements: FinancialStatement[],
  replacePreviousScreener: boolean
): FinancialStatement[] {
  const base = replacePreviousScreener
    ? existingStatements.filter((s) => !s.id.startsWith('scr-'))
    : [...existingStatements];

  for (const incoming of incomingStatements) {
    const idx = base.findIndex(
      (s) => s.financialYear.toLowerCase() === incoming.financialYear.toLowerCase()
    );
    if (idx >= 0) {
      base[idx] = { ...incoming, id: incoming.id };
    } else {
      base.push(incoming);
    }
  }
  return base.sort((a, b) => fySortKey(a.financialYear) - fySortKey(b.financialYear));
}

/**
 * Map parsed Screener workbook sections into platform FinancialStatement[] in exact INR Rupees,
 * with automatic Change in Inventory sign verification against Screener's reported PBT,
 * memo-row Balance Sheet reconciliation, and per-year Source Check rows.
 */
export function buildStatementsFromScreener(
  parsed: ScreenerParsedWorkbook,
  options: ScreenerBuildOptions
): ScreenerMappingResult {
  const factor = UNIT_DIVISOR[options.sourceUnit];
  const mappingNotes: string[] = [
    `Source unit conversion: ${
      options.sourceUnit === 'crores'
        ? '₹ Crores × 1,00,00,000'
        : options.sourceUnit === 'lakhs'
        ? '₹ Lakhs × 1,00,000'
        : '₹ Rupees × 1'
    } → exact INR Rupees.`,
  ];
  if (parsed.ignoredSections.length > 0) {
    mappingNotes.push(
      `Isolated annual sections strictly — ignored non-annual section(s): ${parsed.ignoredSections.join(', ')}.`
    );
  }
  if (parsed.skippedColumns.length > 0) {
    mappingNotes.push(
      `Skipped non-FY column(s): ${parsed.skippedColumns.join(', ')}.`
    );
  }

  const condensedWarnings: string[] = [
    'Screener reports combined "Borrowings" without Long-Term / Short-Term split. Mapped to ' +
      (options.debtPlacement === 'longTerm' ? 'Long-Term Borrowings' : 'Short-Term Borrowings') +
      ' (other set to 0) — review and split in the preview if needed.',
  ];

  const sortedAll = parsed.detectedPeriods;
  const selected = sortedAll.filter((p) => options.selectedPeriods.includes(p));
  const sourceChecks: ScreenerSourceCheck[] = [];

  let recordedMemoNote = false;
  let recordedPayablesWarning = false;
  let recordedInvSignNote: string | null = null;
  let recordedExtraEquityNote = false;

  const statements: FinancialStatement[] = selected.map((fy, sIdx) => {
    const allIdx = sortedAll.indexOf(fy);
    const prevFy = allIdx > 0 ? sortedAll[allIdx - 1] : null;

    // ------------------------------------------------------------------
    // PROFIT & LOSS
    // ------------------------------------------------------------------
    const sales = getRowVal(parsed.pnl, fy, ['sales', 'revenue from operations', 'income']);
    const rawMat = getRowVal(parsed.pnl, fy, ['raw material cost', 'cost of materials consumed']);
    const chgInv = getRowVal(parsed.pnl, fy, ['change in inventory', 'changes in inventory']);
    const power = getRowVal(parsed.pnl, fy, ['power and fuel']);
    const otherMfr = getRowVal(parsed.pnl, fy, ['other mfr exp', 'other manufacturing exp']);
    const empCost = getRowVal(parsed.pnl, fy, ['employee cost', 'employee benefit expense', 'employee expenses']);
    const sga = getRowVal(parsed.pnl, fy, ['selling and admin', 'selling and administrative', 'selling and general']);
    const otherExp = getRowVal(parsed.pnl, fy, ['other expenses']);
    const expensesTotal = getRowVal(parsed.pnl, fy, ['expenses', 'total expenses']);
    const otherInc = getRowVal(parsed.pnl, fy, ['other income']);
    const dep = getRowVal(parsed.pnl, fy, ['depreciation', 'depreciation and amortization']);
    const interest = getRowVal(parsed.pnl, fy, ['interest', 'finance costs']);
    const rawPbt = getRowVal(parsed.pnl, fy, ['profit before tax', 'pbt']);
    const tax = getRowVal(parsed.pnl, fy, ['tax', 'income tax', 'tax expense']); // Strictly excludes "tax pct"
    const rawPat = getRowVal(parsed.pnl, fy, ['net profit', 'profit after tax', 'pat']);

    const hasDetailedCogs = rawMat !== null || chgInv !== null || power !== null || otherMfr !== null;
    const hasDetailedOpex = sga !== null || otherExp !== null;

    // Auto-verify Change in Inventory sign against Screener's reported PBT when available
    let invSign: 'subtract' | 'add' | 'not-applicable' = 'not-applicable';
    let cogsRaw: number | null = null;
    let otherOpexRaw: number | null = hasDetailedOpex ? (sga ?? 0) + (otherExp ?? 0) : null;

    if (hasDetailedCogs) {
      const baseCogs = (rawMat ?? 0) + (power ?? 0) + (otherMfr ?? 0);
      const invVal = chgInv ?? 0;

      if (chgInv !== null && chgInv !== 0 && sales !== null && rawPbt !== null) {
        const calcPbtWithSubtract =
          sales - (baseCogs - invVal) - (empCost ?? 0) - (otherOpexRaw ?? 0) + (otherInc ?? 0) - (dep ?? 0) - (interest ?? 0);
        const calcPbtWithAdd =
          sales - (baseCogs + invVal) - (empCost ?? 0) - (otherOpexRaw ?? 0) + (otherInc ?? 0) - (dep ?? 0) - (interest ?? 0);
        const errSub = Math.abs(calcPbtWithSubtract - rawPbt);
        const errAdd = Math.abs(calcPbtWithAdd - rawPbt);
        if (errAdd < errSub) {
          invSign = 'add';
          cogsRaw = baseCogs + invVal;
        } else {
          invSign = 'subtract';
          cogsRaw = baseCogs - invVal;
        }
      } else {
        // Default Screener convention: Change in Inventory = Closing - Opening -> subtract from COGS
        invSign = chgInv !== null ? 'subtract' : 'not-applicable';
        cogsRaw = baseCogs - invVal;
      }

      if (!recordedInvSignNote && invSign !== 'not-applicable') {
        recordedInvSignNote =
          invSign === 'add'
            ? 'Verified "Change in Inventory" sign as Opening − Closing (added to COGS) to match Screener Profit before tax.'
            : 'Verified "Change in Inventory" sign as Closing − Opening (subtracted from COGS) to match Screener Profit before tax.';
      }
    } else if (expensesTotal !== null) {
      // Fallback when company only publishes condensed "Expenses" row
      cogsRaw = Math.max(0, expensesTotal - (empCost ?? 0));
      otherOpexRaw = 0;
      if (sIdx === 0) {
        condensedWarnings.push(
          'Detailed P&L cost breakdown not found; mapped combined "Expenses" (less Employee Cost) into COGS.'
        );
      }
    }

    // ------------------------------------------------------------------
    // BALANCE SHEET
    // ------------------------------------------------------------------
    const equityCap = getRowVal(parsed.balanceSheet, fy, ['equity share capital', 'share capital']);
    const prefCap = getRowVal(parsed.balanceSheet, fy, ['preference capital', 'preference share capital']);
    const reserves = getRowVal(parsed.balanceSheet, fy, ['reserves', 'reserves and surplus']);
    const minority = getRowVal(parsed.balanceSheet, fy, ['minority interest', 'non controlling interest']);
    const borrowings = getRowVal(parsed.balanceSheet, fy, ['borrowings', 'total borrowings']);
    const tradePayablesRow = getRowVal(parsed.balanceSheet, fy, ['trade payables', 'creditors']);
    const otherLiab = getRowVal(parsed.balanceSheet, fy, ['other liabilities', 'other current liabilities']);
    const deferredTax = getRowVal(parsed.balanceSheet, fy, ['deferred tax liability', 'deferred tax']);

    const bsTotalLiab = getTotalVal(parsed.balanceSheet, fy, 'first');
    const bsTotalAssets = getTotalVal(parsed.balanceSheet, fy, 'last') ?? bsTotalLiab;

    const netBlock = getRowVal(parsed.balanceSheet, fy, ['net block', 'fixed assets', 'tangible assets']);
    const intangibles = getRowVal(parsed.balanceSheet, fy, ['intangible assets', 'goodwill']);
    const cwip = getRowVal(parsed.balanceSheet, fy, ['capital work in progress', 'cwip']);
    const investments = getRowVal(parsed.balanceSheet, fy, ['investments']);
    const otherAssets = getRowVal(parsed.balanceSheet, fy, ['other assets']);
    const receivables = getRowVal(parsed.balanceSheet, fy, ['receivables', 'trade receivables']);
    const inventory = getRowVal(parsed.balanceSheet, fy, ['inventory', 'inventories']);
    const cashBank = getRowVal(parsed.balanceSheet, fy, ['cash bank', 'cash and bank', 'cash equivalents', 'cash and cash equivalents']);

    // Include Preference Capital / Minority Interest / Deferred Tax if present so E&L matches Screener Total
    const effectiveReserves =
      reserves !== null || prefCap !== null || minority !== null
        ? (reserves ?? 0) + (prefCap ?? 0) + (minority ?? 0)
        : null;
    if ((prefCap || minority || deferredTax) && !recordedExtraEquityNote) {
      recordedExtraEquityNote = true;
      mappingNotes.push(
        'Additional equity/liability lines (Preference Capital / Minority Interest / Deferred Tax) were preserved inside Reserves / Non-Current Liabilities to match Screener Total.'
      );
    }

    // Memo-row detection: check whether Screener "Other Assets" already includes Receivables + Inventory + Cash & Bank
    const memoCurrentSum = (receivables ?? 0) + (inventory ?? 0) + (cashBank ?? 0);
    const baseAssetSum = (netBlock ?? 0) + (intangibles ?? 0) + (cwip ?? 0) + (investments ?? 0) + (otherAssets ?? 0);
    const sumWithMemoAdded = baseAssetSum + memoCurrentSum;
    const referenceTotal = bsTotalAssets ?? bsTotalLiab;

    const diffIfMemoIncluded = referenceTotal !== null ? Math.abs(baseAssetSum - referenceTotal) : Infinity;
    const diffIfMemoSeparate = referenceTotal !== null ? Math.abs(sumWithMemoAdded - referenceTotal) : Infinity;

    const otherAssetsIncludesMemo =
      otherAssets !== null &&
      memoCurrentSum > 0 &&
      (diffIfMemoIncluded <= diffIfMemoSeparate || (referenceTotal === null && otherAssets >= memoCurrentSum));

    let otherCurrentAssetsRaw: number | null = otherAssets;
    if (otherAssets !== null && otherAssetsIncludesMemo) {
      const residual = otherAssets - memoCurrentSum;
      if (residual < -0.5) {
        condensedWarnings.push(
          `${fy}: Screener "Other Assets" (${otherAssets}) is smaller than memo rows sum (${memoCurrentSum}). Review Current Asset classification manually.`
        );
        otherCurrentAssetsRaw = 0;
      } else {
        otherCurrentAssetsRaw = Math.max(0, residual);
      }
      if (!recordedMemoNote) {
        recordedMemoNote = true;
        mappingNotes.push(
          'Detected Screener memo rows: Receivables, Inventory, and Cash & Bank were deducted from "Other Assets" to prevent double-counting.'
        );
      }
    }

    const otherNonCurrentAssetsRaw =
      cwip !== null || investments !== null ? (cwip ?? 0) + (investments ?? 0) : 0;

    // Trade payables memo check
    const tradePayablesRaw = tradePayablesRow !== null ? tradePayablesRow : 0;
    const otherCurrentLiabRaw =
      otherLiab === null
        ? null
        : tradePayablesRow !== null && bsTotalLiab !== null
        ? (() => {
            const liabWithoutDeduct =
              (equityCap ?? 0) + (effectiveReserves ?? 0) + (borrowings ?? 0) + (deferredTax ?? 0) + otherLiab;
            const liabWithDeduct = liabWithoutDeduct - tradePayablesRow;
            return Math.abs(liabWithoutDeduct - bsTotalLiab) <= Math.abs(liabWithDeduct - bsTotalLiab)
              ? Math.max(0, otherLiab - tradePayablesRow)
              : otherLiab;
          })()
        : otherLiab;

    if (tradePayablesRow === null && !recordedPayablesWarning) {
      recordedPayablesWarning = true;
      condensedWarnings.push(
        'Screener "Other Liabilities" does not separate Trade Payables. Placed in Other Current Liabilities (Trade Payables = 0) — adjust manually if payable days are needed.'
      );
    }

    // ------------------------------------------------------------------
    // CASH FLOW & OPENING BALANCES
    // ------------------------------------------------------------------
    const ocf = getRowVal(parsed.cashFlow, fy, [
      'cash from operating activity',
      'cash from operations',
      'operating cash flow',
    ]);
    const prevRec = prevFy
      ? getRowVal(parsed.balanceSheet, prevFy, ['receivables', 'trade receivables'])
      : null;
    const prevInv = prevFy
      ? getRowVal(parsed.balanceSheet, prevFy, ['inventory', 'inventories'])
      : null;
    const prevPay = prevFy
      ? getRowVal(parsed.balanceSheet, prevFy, ['trade payables', 'creditors'])
      : null;

    const stmt: FinancialStatement = {
      id: `scr-${fy.toLowerCase().replace(/[^a-z0-9]/g, '-')}`,
      financialYear: fy,
      pnl: {
        revenueFromOperations: scale(sales, factor),
        otherIncome: scale(otherInc ?? 0, factor),
        costOfGoodsSold: scale(cogsRaw, factor),
        employeeExpenses: scale(empCost ?? 0, factor),
        otherOperatingExpenses: scale(otherOpexRaw, factor),
        depreciation: scale(dep, factor),
        interest: scale(interest, factor),
        tax: scale(tax, factor),
      },
      balanceSheet: {
        capitalEquity: scale(equityCap, factor),
        reserves: scale(effectiveReserves, factor),
        longTermBorrowings:
          borrowings === null
            ? null
            : options.debtPlacement === 'longTerm'
            ? scale(borrowings, factor)
            : 0,
        shortTermBorrowings:
          borrowings === null
            ? null
            : options.debtPlacement === 'shortTerm'
            ? scale(borrowings, factor)
            : 0,
        tradePayables: scale(tradePayablesRaw, factor),
        otherCurrentLiabilities: scale(otherCurrentLiabRaw, factor),
        otherNonCurrentLiabilities: scale(deferredTax ?? 0, factor),
        netFixedAssets: scale(netBlock, factor),
        inventory: scale(inventory, factor),
        tradeReceivables: scale(receivables, factor),
        cashAndBank: scale(cashBank, factor),
        otherCurrentAssets: scale(otherCurrentAssetsRaw, factor),
        otherNonCurrentAssets: scale(otherNonCurrentAssetsRaw, factor),
        intangibleAssets: scale(intangibles ?? 0, factor),
      },
      additional: {
        scheduledPrincipalRepayment: null,
        operatingCashFlow: scale(ocf, factor),
        capitalExpenditure: null,
        openingReceivables: scale(prevRec, factor),
        openingInventory: scale(prevInv, factor),
        openingPayables: scale(prevPay, factor),
      },
      notes: `Imported from Screener.in Export (${parsed.sheetName}) converted from ${options.sourceUnit}. Review condensed lines before finalizing.`,
    };

    // Per-year Source Check comparing Screener raw totals vs our derived figures
    const mappedPnL = derivePnL(stmt.pnl);
    const mappedBS = deriveBalanceSheet(stmt.balanceSheet);
    const rawSalesInr = scale(sales, factor);
    const rawPbtInr = scale(rawPbt, factor);
    const rawPatInr = scale(rawPat, factor);
    const rawBsTotalInr = scale(referenceTotal, factor);

    const pbtDiffInr =
      rawPbtInr !== null && mappedPnL.pbt !== null ? mappedPnL.pbt - rawPbtInr : null;
    const patDiffInr =
      rawPatInr !== null && mappedPnL.pat !== null ? mappedPnL.pat - rawPatInr : null;
    const bsDiffInr = mappedBS.difference;

    const tol = Math.max(factor * 0.5, 100);
    const hasVariance =
      (pbtDiffInr !== null && Math.abs(pbtDiffInr) > tol) ||
      (patDiffInr !== null && Math.abs(patDiffInr) > tol) ||
      (bsDiffInr !== null && Math.abs(bsDiffInr) > tol);

    const status: ScreenerSourceCheck['status'] =
      rawSalesInr === null || rawBsTotalInr === null
        ? 'partial'
        : hasVariance
        ? 'variance'
        : 'match';

    sourceChecks.push({
      financialYear: fy,
      rawSalesInr,
      mappedSalesInr: stmt.pnl.revenueFromOperations,
      rawPbtInr,
      mappedPbtInr: mappedPnL.pbt,
      pbtDiffInr,
      rawPatInr,
      mappedPatInr: mappedPnL.pat,
      patDiffInr,
      rawBsTotalInr,
      mappedLiabInr: mappedBS.totalEquityAndLiabilities,
      mappedAssetsInr: mappedBS.totalAssets,
      bsDiffInr,
      inventorySignConvention: invSign,
      status,
    });

    return stmt;
  });

  if (recordedInvSignNote) {
    mappingNotes.push(recordedInvSignNote);
  }

  return { statements, mappingNotes, condensedWarnings, sourceChecks };
}
