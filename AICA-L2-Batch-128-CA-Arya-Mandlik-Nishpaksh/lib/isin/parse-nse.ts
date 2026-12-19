/**
 * Parses the NSE "Securities available for equity segment" list (EQUITY_L.csv).
 * Columns: SYMBOL, NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE,
 * MARKET LOT, ISIN NUMBER, FACE VALUE. Company names may be quoted and contain commas.
 */
export interface IsinRow {
  isin: string;
  company_name: string;
  symbol: string;
  series: string;
  listed_on: string | null; // yyyy-mm-dd
  face_value: string | null;
}

const MONTHS: Record<string, string> = {
  JAN: "01", FEB: "02", MAR: "03", APR: "04", MAY: "05", JUN: "06",
  JUL: "07", AUG: "08", SEP: "09", OCT: "10", NOV: "11", DEC: "12",
};

/** "06-OCT-2008" → "2008-10-06"; anything else → null. */
export function nseDate(s: string): string | null {
  const m = /^(\d{2})-([A-Z]{3})-(\d{4})$/i.exec(s.trim());
  if (!m || !MONTHS[m[2].toUpperCase()]) return null;
  return `${m[3]}-${MONTHS[m[2].toUpperCase()]}-${m[1]}`;
}

function splitCsvLine(line: string): string[] {
  const out: string[] = [];
  let cur = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quoted) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cur += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { out.push(cur); cur = ""; }
    else cur += ch;
  }
  out.push(cur);
  return out.map((c) => c.trim());
}

export function parseNseEquityList(csv: string): IsinRow[] {
  const lines = csv.replace(/^﻿/, "").split(/\r?\n/).filter((l) => l.trim() !== "");
  if (lines.length === 0) return [];
  const header = splitCsvLine(lines[0]).map((h) => h.toUpperCase());
  const col = (name: string) => header.indexOf(name);
  const iSym = col("SYMBOL"), iName = col("NAME OF COMPANY"), iSeries = col("SERIES"),
    iDate = col("DATE OF LISTING"), iIsin = col("ISIN NUMBER"), iFace = col("FACE VALUE");
  if ([iSym, iName, iIsin].some((i) => i < 0)) {
    throw new Error("This does not look like the NSE equity list: SYMBOL, NAME OF COMPANY or ISIN NUMBER column missing.");
  }
  const seen = new Set<string>();
  const rows: IsinRow[] = [];
  for (const line of lines.slice(1)) {
    const c = splitCsvLine(line);
    const isin = (c[iIsin] ?? "").toUpperCase();
    if (!/^IN[A-Z0-9]{10}$/.test(isin) || seen.has(isin)) continue;
    seen.add(isin);
    rows.push({
      isin,
      company_name: c[iName],
      symbol: c[iSym],
      series: iSeries >= 0 ? c[iSeries] : "",
      listed_on: iDate >= 0 ? nseDate(c[iDate] ?? "") : null,
      face_value: iFace >= 0 && c[iFace] ? c[iFace] : null,
    });
  }
  return rows;
}
