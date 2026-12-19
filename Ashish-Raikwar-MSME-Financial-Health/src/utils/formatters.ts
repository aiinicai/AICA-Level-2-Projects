import { DisplayUnit } from '../types/financial';

export const UNIT_DIVISOR: Record<DisplayUnit, number> = {
  rupees: 1,
  lakhs: 100000,
  crores: 10000000,
};

export const UNIT_LABEL: Record<DisplayUnit, string> = {
  rupees: '₹ (INR)',
  lakhs: '₹ Lakhs',
  crores: '₹ Crores',
};

export const UNIT_SHORT: Record<DisplayUnit, string> = {
  rupees: '₹',
  lakhs: '₹ L',
  crores: '₹ Cr',
};

export function formatINR(
  amountInRupees: number | null | undefined,
  unit: DisplayUnit = 'lakhs',
  options?: { showSymbol?: boolean; showUnitSuffix?: boolean; decimals?: number }
): string {
  if (amountInRupees === null || amountInRupees === undefined || Number.isNaN(amountInRupees)) {
    return 'Not Available';
  }
  const showSymbol = options?.showSymbol ?? true;
  const showUnitSuffix = options?.showUnitSuffix ?? true;
  const divisor = UNIT_DIVISOR[unit];
  const value = amountInRupees / divisor;

  const defaultDecimals = unit === 'rupees' ? 0 : 2;
  const decimals = options?.decimals ?? defaultDecimals;

  const absFormatted = new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Math.abs(value));

  const sign = value < 0 ? '-' : '';
  const sym = showSymbol ? '₹' : '';
  const suffix =
    showUnitSuffix && unit === 'lakhs' ? ' L' : showUnitSuffix && unit === 'crores' ? ' Cr' : '';

  return `${sign}${sym}${absFormatted}${suffix}`;
}

export function formatCompactAxisINR(amountInRupees: number, unit: DisplayUnit): string {
  const value = amountInRupees / UNIT_DIVISOR[unit];
  if (unit === 'rupees') {
    return new Intl.NumberFormat('en-IN', {
      notation: 'compact',
      maximumFractionDigits: 1,
    }).format(value);
  }
  const suffix = unit === 'lakhs' ? 'L' : 'Cr';
  return `${value.toFixed(Math.abs(value) >= 100 ? 0 : 1)}${suffix}`;
}

export function formatPercent(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value) || !Number.isFinite(value)) {
    return 'Not Available';
  }
  return `${value.toFixed(decimals)}%`;
}

export function formatRatio(value: number | null | undefined, suffix = 'x', decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value) || !Number.isFinite(value)) {
    return 'Not Available';
  }
  return `${value.toFixed(decimals)}${suffix}`;
}

export function formatDays(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value) || !Number.isFinite(value)) {
    return 'Not Available';
  }
  return `${value.toFixed(decimals)} days`;
}

export function formatDateIN(isoDate: string | null | undefined): string {
  if (!isoDate) return '—';
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(parsed);
}

/**
 * Strip control characters and neutralize spreadsheet formula prefixes when exporting/sanitizing text.
 */
export function sanitizeText(input: unknown, maxLength = 500): string {
  if (input === null || input === undefined) return '';
  const cleaned = String(input)
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, '')
    .trim();
  return cleaned.slice(0, maxLength);
}

export function escapeCsvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '';
  const str = String(value);
  // Prevent CSV formula injection in spreadsheet tools
  const safeStr = /^[=+\-@\t\r]/.test(str) ? `'${str}` : str;
  if (/[",\n\r]/.test(safeStr)) {
    return `"${safeStr.replace(/"/g, '""')}"`;
  }
  return safeStr;
}

export function parseStrictNumber(raw: unknown): number | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? raw : null;
  }
  const str = String(raw).trim();
  if (str === '' || str === '-' || str.toLowerCase() === 'na' || str.toLowerCase() === 'n/a') {
    return null;
  }
  // Remove INR symbol, commas, and spaces; handle accounting parentheses e.g. (1,250)
  const isParenNegative = /^\(.*\)$/.test(str);
  const normalized = str.replace(/[₹,\s()]/g, '').replace(/−/g, '-');
  if (normalized === '' || !/^[-+]?\d*\.?\d+$/.test(normalized)) {
    return null;
  }
  const parsed = Number(normalized);
  if (!Number.isFinite(parsed)) return null;
  return isParenNegative ? -Math.abs(parsed) : parsed;
}
