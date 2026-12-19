/**
 * Checking an uploaded holdings workbook (screen S07, "Upload result"). The file is read on
 * the server; every row is checked here and again by the database (save_holding) on import.
 */

export interface RawRow { row: number; holder: unknown; company: unknown; isin: unknown; quantity: unknown; as_of: unknown }
export interface GoodRow { row: number; holder: "self" | "spouse" | "dependant"; isin: string; company_name: string; quantity: number; as_of: string }
export interface BadRow { row: number; isin: string; company: string; reason: string; detail: string }

const HOLDERS: Record<string, GoodRow["holder"]> = { self: "self", spouse: "spouse", dependant: "dependant", dependent: "dependant" };

const text = (v: unknown) => (v === null || v === undefined ? "" : String(v).trim());

/** A date from a cell: a Date, an Excel serial number, "2026-03-31" or "31/03/2026". */
export function toIsoDate(v: unknown): string | null {
  if (v instanceof Date && !Number.isNaN(v.getTime())) return v.toISOString().slice(0, 10);
  if (typeof v === "number" && v > 20000 && v < 80000) return new Date(Date.UTC(1899, 11, 30) + v * 86_400_000).toISOString().slice(0, 10);
  const s = text(v);
  let m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[1]}-${m[2]}-${m[3]}`;
  m = s.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/);
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  return null;
}

/**
 * Check rows against the ISIN master. `byIsin` and `byName` (lower-case name) come from isin_master.
 * Blank rows are skipped. Returns accepted and rejected rows, numbered as in the sheet.
 */
export function checkRows(rows: RawRow[], byIsin: Map<string, string>, byName: Map<string, string>, today: string): { read: number; good: GoodRow[]; bad: BadRow[] } {
  const good: GoodRow[] = [];
  const bad: BadRow[] = [];
  let read = 0;
  for (const r of rows) {
    const company = text(r.company);
    let isin = text(r.isin).toUpperCase();
    if (!company && !isin && !text(r.quantity) && !text(r.holder)) continue;
    read++;
    const reject = (reason: string, detail: string) => bad.push({ row: r.row, isin, company, reason, detail });
    if (!isin && company) isin = byName.get(company.toLowerCase()) ?? "";
    if (!isin) { reject("Unknown company", "— not found in the ISIN master. Pick the company from the list in the template."); continue; }
    if (!byIsin.has(isin)) { reject("Unknown ISIN", "— not found in the ISIN master. Check the ISIN, or add this holding manually."); continue; }
    const holder = HOLDERS[text(r.holder).toLowerCase()];
    if (!holder) { reject("Holder missing", "— choose Self, Spouse or Dependant."); continue; }
    const qty = Number(text(r.quantity).replace(/,/g, ""));
    if (!Number.isFinite(qty) || qty <= 0) { reject("Quantity missing", "— enter the number of shares (more than 0)."); continue; }
    const asOf = text(r.as_of) ? toIsoDate(r.as_of) : today;
    if (!asOf) { reject("Date not understood", "— enter the date as DD/MM/YYYY."); continue; }
    if (asOf > today) { reject("Date in the future", "— the \"as of\" date cannot be after today."); continue; }
    good.push({ row: r.row, holder, isin, company_name: byIsin.get(isin)!, quantity: qty, as_of: asOf });
  }
  return { read, good, bad };
}
