/**
 * Indian financial year (April to March by default; the start month is a Setting).
 * 13 Dec 2026 → "FY 2026-27"; 15 Feb 2027 → "FY 2026-27"; 1 Apr 2027 → "FY 2027-28".
 */
export function financialYearStart(date: Date, startMonth = 4): number {
  const y = date.getFullYear();
  return date.getMonth() + 1 >= startMonth ? y : y - 1;
}

export function financialYearLabel(date: Date, startMonth = 4): string {
  const start = financialYearStart(date, startMonth);
  if (startMonth === 1) return `FY ${start}`;
  return `FY ${start}-${String((start + 1) % 100).padStart(2, "0")}`;
}
