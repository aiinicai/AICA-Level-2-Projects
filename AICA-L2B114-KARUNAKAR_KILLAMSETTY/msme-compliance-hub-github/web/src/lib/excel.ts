import * as XLSX from 'xlsx';
import { normaliseKey } from './normalise';

export interface ParsedSheet {
  sheetName: string;
  headers: string[]; // original
  keys: string[]; // normalised
  rows: Record<string, unknown>[]; // normalised keys
}

function cellToJson(v: unknown): unknown {
  if (v instanceof Date) {
    // cellDates:true gives JS Dates for date cells; send ISO strings (date-only when no time part)
    if (Number.isNaN(v.getTime())) return null;
    const iso = new Date(v.getTime() - v.getTimezoneOffset() * 60000).toISOString();
    return iso.endsWith('T00:00:00.000Z') ? iso.slice(0, 10) : iso;
  }
  if (typeof v === 'string') {
    const t = v.trim();
    return t === '' ? null : t;
  }
  return v ?? null;
}

export async function parseFile(file: File): Promise<ParsedSheet> {
  const buf = await file.arrayBuffer();
  const wb = XLSX.read(buf, { type: 'array', cellDates: true, raw: file.name.toLowerCase().endsWith('.csv') });
  const sheetName = wb.SheetNames[0];
  if (!sheetName) throw new Error('The file has no sheets');
  const ws = wb.Sheets[sheetName];
  const matrix = XLSX.utils.sheet_to_json<unknown[]>(ws, { header: 1, raw: true, defval: null, blankrows: false });
  const headerRow = (matrix[0] ?? []).map((h) => (h == null ? '' : String(h)));
  const keys = headerRow.map(normaliseKey);
  const rows: Record<string, unknown>[] = [];
  for (const r of matrix.slice(1)) {
    const o: Record<string, unknown> = {};
    let any = false;
    keys.forEach((k, i) => {
      if (!k) return;
      const val = cellToJson(r[i]);
      if (val !== null) any = true;
      o[k] = val;
    });
    if (any) rows.push(o);
  }
  return { sheetName, headers: headerRow, keys, rows };
}

export function downloadTemplate(feed: string, columns: string[]) {
  const ws = XLSX.utils.aoa_to_sheet([columns]);
  ws['!cols'] = columns.map((c) => ({ wch: Math.max(12, c.length + 2) }));
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, feed.slice(0, 31));
  XLSX.writeFile(wb, `${feed}_template.xlsx`);
}

export interface ExportColumn {
  key: string;
  label: string;
  type?: string;
}
/** Export rows to .xlsx. Numbers stay numeric; summary/notes go on a second sheet. */
export function exportToExcel(
  fileName: string,
  columns: ExportColumn[],
  rows: Record<string, unknown>[],
  extra?: { summary?: Record<string, unknown>; notes?: string[]; meta?: Record<string, unknown> },
) {
  const aoa: unknown[][] = [columns.map((c) => c.label)];
  for (const r of rows) {
    aoa.push(
      columns.map((c) => {
        const v = r[c.key];
        if (v == null) return null;
        if (['amount', 'number', 'int', 'percent'].includes(c.type ?? '') && typeof v === 'string' && v !== '' && !Number.isNaN(Number(v))) return Number(v);
        if (typeof v === 'object') return JSON.stringify(v);
        return v;
      }),
    );
  }
  const ws = XLSX.utils.aoa_to_sheet(aoa);
  ws['!cols'] = columns.map((c) => ({ wch: Math.max(10, Math.min(40, c.label.length + 4)) }));
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Data');
  if (extra && (extra.summary || extra.notes || extra.meta)) {
    const s: unknown[][] = [];
    for (const [k, v] of Object.entries(extra.meta ?? {})) s.push([k, typeof v === 'object' ? JSON.stringify(v) : v]);
    if (extra.meta) s.push([]);
    for (const [k, v] of Object.entries(extra.summary ?? {})) s.push([k, typeof v === 'object' ? JSON.stringify(v) : v]);
    if (extra.notes?.length) {
      s.push([]);
      s.push(['Notes']);
      for (const n of extra.notes) s.push([n]);
    }
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(s), 'Summary');
  }
  XLSX.writeFile(wb, fileName.endsWith('.xlsx') ? fileName : `${fileName}.xlsx`);
}
