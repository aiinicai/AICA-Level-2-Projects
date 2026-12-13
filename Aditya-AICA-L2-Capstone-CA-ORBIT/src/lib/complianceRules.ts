/**
 * Statutory due-date RULES for Indian CA compliance — per the master spec
 * (section 21/31): deterministic rules, not hardcoded calendar dates, so
 * this stays correct on every run rather than needing hand-edited dates
 * each year. Every function takes a reference point (a month, or a
 * financial-year-end year) and computes the due date from it.
 *
 * Verified via web search on 2026-08-30. Government bodies (CBIC/CBDT/MCA)
 * do issue one-off extensions by notification — this module encodes the
 * *standard* rule, not any particular year's extension. Recheck sources
 * periodically rather than assuming these are permanent.
 *
 * Sources:
 * - GST (GSTR-1/3B): https://www.indiafilings.com/gst-return-filing/due-dates
 * - Income Tax / Tax Audit (AY 2026-27): https://taxfetchindia.com/blog/taxation-time/itr-filing-due-dates-ay-2026-27-calendar ,
 *   https://computaxonline.com/blog/post/2026/08/23/tax-audit-ay-2026-27-due-date-3ca-3cb-3cd
 * - TDS quarterly pattern: https://www.onlinetds.com/tds-due-date-calendar.html
 * - ROC/MCA (AGM/AOC-4/MGT-7): https://www.kanakkupillai.com/learn/roc-filing-due-dates/
 */

const MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

/** The Indian financial year runs 1 April – 31 March. Given "today", returns
 * the calendar year in which the CURRENTLY RUNNING FY ends (e.g. Aug 2026 →
 * FY2026-27, ends March 2027, so this returns 2027). */
export function currentFyEndYear(today = new Date()): number {
  return today.getMonth() >= 3 /* April */ ? today.getFullYear() + 1 : today.getFullYear();
}

/** The most recently COMPLETED financial year's end year — the one whose
 * annual compliance (ITR, tax audit, AGM/ROC filings) is due right now.
 * Aug 2026 → FY2025-26 completed March 2026 → returns 2026. */
export function lastCompletedFyEndYear(today = new Date()): number {
  return currentFyEndYear(today) - 1;
}

// ---------- GST ----------

/** GSTR-3B for a given reporting month is due the 20th of the following
 * month (the common baseline; some state/turnover bands get 22nd/24th). */
export function gstr3bDueDate(reportingMonth: number, reportingYear: number): { dueDate: Date; period: string } {
  const dueMonth = reportingMonth === 12 ? 1 : reportingMonth + 1;
  const dueYear = reportingMonth === 12 ? reportingYear + 1 : reportingYear;
  return {
    dueDate: new Date(dueYear, dueMonth - 1, 20),
    period: `${MONTH_NAMES[reportingMonth - 1]} ${reportingYear}`,
  };
}

/** Convenience: GSTR-3B due date for the Nth full calendar month before
 * "today" (monthsBack=1 → last full month). */
export function gstDueDateForRecentMonth(monthsBack: number, today = new Date()) {
  const ref = new Date(today.getFullYear(), today.getMonth() - monthsBack, 1);
  return gstr3bDueDate(ref.getMonth() + 1, ref.getFullYear());
}

/** GSTR-1 for a given reporting month is due the 11th of the following
 * month (monthly filers; QRMP/quarterly filers get the 13th after the
 * quarter instead — not modelled separately here). */
export function gstr1DueDate(reportingMonth: number, reportingYear: number): { dueDate: Date; period: string } {
  const dueMonth = reportingMonth === 12 ? 1 : reportingMonth + 1;
  const dueYear = reportingMonth === 12 ? reportingYear + 1 : reportingYear;
  return {
    dueDate: new Date(dueYear, dueMonth - 1, 11),
    period: `${MONTH_NAMES[reportingMonth - 1]} ${reportingYear}`,
  };
}

/** Convenience: GSTR-1 due date for the Nth full calendar month before
 * "today" (monthsBack=1 → last full month). */
export function gstr1DueDateForRecentMonth(monthsBack: number, today = new Date()) {
  const ref = new Date(today.getFullYear(), today.getMonth() - monthsBack, 1);
  return gstr1DueDate(ref.getMonth() + 1, ref.getFullYear());
}

// ---------- TDS ----------

/** Quarterly TDS return (24Q/26Q/27Q) due dates follow a fixed pattern
 * every year, keyed to the financial year's start calendar year:
 * Q1 (Apr-Jun) → 31 Jul, Q2 (Jul-Sep) → 31 Oct, Q3 (Oct-Dec) → 31 Jan,
 * Q4 (Jan-Mar) → 31 May. */
export function tdsReturnDueDate(quarter: 1 | 2 | 3 | 4, fyStartYear: number): { dueDate: Date; period: string } {
  const table: Record<1 | 2 | 3 | 4, [Date, string]> = {
    1: [new Date(fyStartYear, 6, 31), `Q1 FY${String(fyStartYear).slice(-2)}-${String(fyStartYear + 1).slice(-2)}`],
    2: [new Date(fyStartYear, 9, 31), `Q2 FY${String(fyStartYear).slice(-2)}-${String(fyStartYear + 1).slice(-2)}`],
    3: [new Date(fyStartYear + 1, 0, 31), `Q3 FY${String(fyStartYear).slice(-2)}-${String(fyStartYear + 1).slice(-2)}`],
    4: [new Date(fyStartYear + 1, 4, 31), `Q4 FY${String(fyStartYear).slice(-2)}-${String(fyStartYear + 1).slice(-2)}`],
  };
  const [dueDate, period] = table[quarter];
  return { dueDate, period };
}

/** Which TDS quarter is currently "live" (in progress or just closed) for a
 * given date, plus the FY start year it belongs to. */
export function currentTdsQuarter(today = new Date()): { quarter: 1 | 2 | 3 | 4; fyStartYear: number } {
  const month = today.getMonth(); // 0-indexed
  if (month >= 3 && month <= 5) return { quarter: 1, fyStartYear: today.getFullYear() }; // Apr-Jun
  if (month >= 6 && month <= 8) return { quarter: 2, fyStartYear: today.getFullYear() }; // Jul-Sep
  if (month >= 9 && month <= 11) return { quarter: 3, fyStartYear: today.getFullYear() }; // Oct-Dec
  // Jan-Mar belongs to the FY that started the previous calendar year
  return { quarter: 4, fyStartYear: today.getFullYear() - 1 };
}

// ---------- Income Tax (ITR) ----------

/** ITR due date for the financial year ending 31 March `fyEndYear`.
 * Non-audit business/professional: 31 Jul. Audit cases: 31 Oct. */
export function itrDueDate(fyEndYear: number, isAuditCase: boolean): { dueDate: Date; period: string } {
  const period = `FY${String(fyEndYear - 1).slice(-2)}-${String(fyEndYear).slice(-2)} (AY${String(fyEndYear).slice(-2)}-${String(fyEndYear + 1).slice(-2)})`;
  return {
    dueDate: isAuditCase ? new Date(fyEndYear, 9, 31) : new Date(fyEndYear, 6, 31),
    period,
  };
}

// ---------- Tax Audit ----------

/** Tax audit report (Form 3CA/3CB-3CD) due 30 Sept following the FY end. */
export function taxAuditDueDate(fyEndYear: number): { dueDate: Date; period: string } {
  return {
    dueDate: new Date(fyEndYear, 8, 30),
    period: `FY${String(fyEndYear - 1).slice(-2)}-${String(fyEndYear).slice(-2)}`,
  };
}

// ---------- Statutory Audit ----------

/** Not an independent statutory filing deadline — practically must
 * complete ahead of the AGM (30 Sept). Approximated as 5 days before AGM;
 * treat this one as a target, not a hard legal cutoff like the others. */
export function statutoryAuditTargetDate(fyEndYear: number): { dueDate: Date; period: string } {
  return {
    dueDate: new Date(fyEndYear, 8, 25),
    period: `FY${String(fyEndYear - 1).slice(-2)}-${String(fyEndYear).slice(-2)}`,
  };
}

// ---------- ROC / MCA ----------

export function agmDueDate(fyEndYear: number): Date {
  return new Date(fyEndYear, 8, 30); // 30 Sept
}
export function aoc4DueDate(fyEndYear: number): { dueDate: Date; period: string } {
  const dueDate = new Date(agmDueDate(fyEndYear).getTime() + 30 * 86_400_000);
  return { dueDate, period: `FY${String(fyEndYear - 1).slice(-2)}-${String(fyEndYear).slice(-2)} AOC-4` };
}
export function mgt7DueDate(fyEndYear: number): { dueDate: Date; period: string } {
  const dueDate = new Date(agmDueDate(fyEndYear).getTime() + 60 * 86_400_000);
  return { dueDate, period: `FY${String(fyEndYear - 1).slice(-2)}-${String(fyEndYear).slice(-2)} MGT-7` };
}
