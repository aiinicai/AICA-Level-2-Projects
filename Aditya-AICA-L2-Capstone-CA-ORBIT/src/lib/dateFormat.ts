/**
 * DD/MM/YYYY date helpers, used anywhere a date needs to be typed by hand
 * (reminder dates on /invoices) rather than picked from a native <input
 * type="date">. The native date picker renders in the *browser/OS* locale
 * (often MM/DD/YYYY on a US-locale Windows install regardless of the
 * server's `toLocaleDateString("en-IN")` output), which looked broken/
 * confusing to an Indian user typing a date the Indian way — so these
 * dates are plain text inputs with an explicit, always-DD/MM/YYYY format
 * on both display and entry. No "server-only" here: used from both client
 * components (form defaultValue) and server actions (parsing on submit).
 */

// Day-first always. Lenient on entry: 1- or 2-digit day/month and "/", "-"
// or "." separators (5/8/2026, 05-08-2026, 05.08.2026 all mean 5 Aug 2026).
const DDMMYYYY = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/;

export function formatDDMMYYYY(date: Date): string {
  const d = String(date.getDate()).padStart(2, "0");
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const y = date.getFullYear();
  return `${d}/${m}/${y}`;
}

/** Parses a strict DD/MM/YYYY string. Returns null for anything malformed
 * or for a calendar date that doesn't actually exist (e.g. 31/02/2026). */
export function parseDDMMYYYY(input: string): Date | null {
  const match = DDMMYYYY.exec(input.trim());
  if (!match) return null;
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const date = new Date(year, month - 1, day);
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) {
    return null;
  }
  return date;
}
