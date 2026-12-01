export const MUSCAT_TIMEZONE = 'Asia/Muscat';

export interface InvoiceDerivedState {
  original_baisa: number;
  credited_baisa: number;
  paid_baisa: number;
  written_off_baisa: number;
  outstanding_baisa: number;
  days_overdue: number;
  ageing_bucket: 'current' | '1_30' | '31_60' | '61_90' | '90_plus';
  derived_status:
    | 'paid'
    | 'written_off'
    | 'disputed'
    | 'verification_pending'
    | 'overdue'
    | 'partially_paid'
    | 'unpaid';
}

export function toBaisa(omrValue: number | string): number {
  const cleaned = typeof omrValue === 'string' ? omrValue.replace(/,/g, '').trim() : omrValue;
  const parsed = Number(cleaned);
  if (!Number.isFinite(parsed)) {
    throw new Error('Invalid OMR monetary amount');
  }
  return Math.round(parsed * 1000);
}

export function fromBaisa(baisa: number): string {
  const sign = baisa < 0 ? '-' : '';
  const abs = Math.abs(Math.round(baisa));
  const whole = Math.floor(abs / 1000);
  const frac = String(abs % 1000).padStart(3, '0');
  return `${sign}${whole}.${frac}`;
}

export function formatOMR(baisa: number, lang: 'en' | 'ar' = 'en'): string {
  const abs = Math.abs(Math.round(baisa));
  const whole = Math.floor(abs / 1000).toLocaleString('en-US');
  const frac = String(abs % 1000).padStart(3, '0');
  const sign = baisa < 0 ? '-' : '';
  return lang === 'ar' ? `${sign}${whole}.${frac} ر.ع.` : `${sign}OMR ${whole}.${frac}`;
}

export function getMuscatDateParts(date: Date = new Date()): {
  isoDate: string;
  hhmm: string;
  dayOfWeek: number;
  monthKey: string;
} {
  const formatter = new Intl.DateTimeFormat('en-CA', {
    timeZone: MUSCAT_TIMEZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    weekday: 'short',
  });
  const parts = formatter.formatToParts(date);
  const map: Record<string, string> = {};
  for (const part of parts) {
    map[part.type] = part.value;
  }
  const hour = map.hour === '24' ? '00' : map.hour;
  const isoDate = `${map.year}-${map.month}-${map.day}`;
  const hhmm = `${hour}:${map.minute}`;
  const weekdayMap: Record<string, number> = {
    Sun: 0,
    Mon: 1,
    Tue: 2,
    Wed: 3,
    Thu: 4,
    Fri: 5,
    Sat: 6,
  };
  return {
    isoDate,
    hhmm,
    dayOfWeek: weekdayMap[map.weekday] ?? 0,
    monthKey: `${map.year}-${map.month}`,
  };
}

export function getMuscatToday(): string {
  return getMuscatDateParts().isoDate;
}

export function addDaysIso(baseIso: string, deltaDays: number): string {
  const [y, m, d] = baseIso.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

export function daysBetween(startIso: string, endIso: string): number {
  const [sy, sm, sd] = startIso.split('-').map(Number);
  const [ey, em, ed] = endIso.split('-').map(Number);
  const startUtc = Date.UTC(sy, sm - 1, sd);
  const endUtc = Date.UTC(ey, em - 1, ed);
  return Math.round((endUtc - startUtc) / 86400000);
}

export function formatOmanPhone(raw: string): string {
  const trimmed = (raw || '').trim();
  if (!trimmed) return '';
  const digits = trimmed.replace(/[^\d+]/g, '');
  // If international non-Oman
  if (digits.startsWith('+') && !digits.startsWith('+968')) {
    return digits;
  }
  const localDigits = digits.replace(/^\+?968/, '').replace(/\D/g, '');
  if (localDigits.length === 8) {
    return `+968 ${localDigits.slice(0, 4)} ${localDigits.slice(4)}`;
  }
  return trimmed;
}

export function isValidPhone(raw: string): boolean {
  const cleaned = (raw || '').replace(/[\s\-()]/g, '');
  if (/^\+968\d{8}$/.test(cleaned)) return true;
  if (/^\d{8}$/.test(cleaned)) return true;
  if (/^\+[1-9]\d{7,14}$/.test(cleaned)) return true;
  return false;
}

export function isWithinQuietHours(hhmm: string, quietStart: string, quietEnd: string): boolean {
  if (!quietStart || !quietEnd) return false;
  if (quietStart === quietEnd) return false;
  if (quietStart < quietEnd) {
    return hhmm >= quietStart && hhmm < quietEnd;
  }
  // Overnight quiet hours e.g. 20:00 -> 08:00
  return hhmm >= quietStart || hhmm < quietEnd;
}

export function isWorkingDay(
  isoDate: string,
  weekendDays: number[],
  holidays: string[]
): boolean {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dow = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  if (weekendDays.includes(dow)) return false;
  if (holidays.includes(isoDate)) return false;
  return true;
}

export function computeInvoiceState(
  inv: {
    original_baisa: number;
    credited_baisa: number;
    paid_baisa: number;
    written_off_baisa: number;
    due_date: string;
    has_open_dispute: number;
    has_pending_payment: number;
  },
  todayIso: string = getMuscatToday()
): InvoiceDerivedState {
  const rawOutstanding =
    inv.original_baisa - inv.credited_baisa - inv.paid_baisa - inv.written_off_baisa;
  const outstanding_baisa = Math.max(0, rawOutstanding);
  const rawOverdueDays = daysBetween(inv.due_date, todayIso);
  const days_overdue = outstanding_baisa > 0 && rawOverdueDays > 0 ? rawOverdueDays : 0;

  let ageing_bucket: InvoiceDerivedState['ageing_bucket'] = 'current';
  if (days_overdue >= 1 && days_overdue <= 30) ageing_bucket = '1_30';
  else if (days_overdue >= 31 && days_overdue <= 60) ageing_bucket = '31_60';
  else if (days_overdue >= 61 && days_overdue <= 90) ageing_bucket = '61_90';
  else if (days_overdue > 90) ageing_bucket = '90_plus';

  let derived_status: InvoiceDerivedState['derived_status'] = 'unpaid';
  if (outstanding_baisa === 0) {
    if (inv.written_off_baisa > 0 && inv.paid_baisa === 0) {
      derived_status = 'written_off';
    } else {
      derived_status = 'paid';
    }
  } else if (inv.has_open_dispute) {
    derived_status = 'disputed';
  } else if (inv.has_pending_payment) {
    derived_status = 'verification_pending';
  } else if (days_overdue > 0) {
    derived_status = 'overdue';
  } else if (inv.paid_baisa > 0 || inv.credited_baisa > 0) {
    derived_status = 'partially_paid';
  }

  return {
    original_baisa: inv.original_baisa,
    credited_baisa: inv.credited_baisa,
    paid_baisa: inv.paid_baisa,
    written_off_baisa: inv.written_off_baisa,
    outstanding_baisa,
    days_overdue,
    ageing_bucket,
    derived_status,
  };
}
