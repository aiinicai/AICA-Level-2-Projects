// Client-side Sec 16 calculator used ONLY by the mock backend (the real calc is the DB function
// calc_interest_whatif). Compound interest, monthly rests from the appointed day, split by rate
// period and by part-payment dates.
import { addMonths, diffDays } from './dates';
import type { InterestCalc, InterestSlice } from '@/api/types';

export interface RatePeriod {
  effective_from: string;
  msme_rate: number;
}

export function rateOn(rates: RatePeriod[], iso: string): number {
  const sorted = [...rates].sort((a, b) => a.effective_from.localeCompare(b.effective_from));
  let r = sorted[0]?.msme_rate ?? 0;
  for (const x of sorted) if (x.effective_from <= iso) r = x.msme_rate;
  return r;
}

const r2 = (n: number) => Math.round(n * 100) / 100;

export function calcSec16(
  principal: number,
  appointedDay: string,
  endDate: string,
  payments: { date: string; amount: number }[],
  rates: RatePeriod[],
  basis: 'CALENDAR' | 'DAYS_30' = 'CALENDAR',
): InterestCalc {
  const slices: InterestSlice[] = [];
  let p = principal;
  let total = 0;
  let blockStart = appointedDay;
  let block = 1;
  const pays = [...payments].filter((x) => x.date > appointedDay && x.date <= endDate).sort((a, b) => a.date.localeCompare(b.date));
  let guard = 0;
  while (blockStart < endDate && p > 0.005 && guard++ < 600) {
    const fullEnd = addMonths(blockStart, 1);
    const blockEnd = fullEnd < endDate ? fullEnd : endDate;
    const blockDays = basis === 'DAYS_30' ? 30 : diffDays(blockStart, fullEnd);
    const cuts = new Set<string>([blockStart, blockEnd]);
    for (const r of rates) if (r.effective_from > blockStart && r.effective_from < blockEnd) cuts.add(r.effective_from);
    for (const x of pays) if (x.date > blockStart && x.date < blockEnd) cuts.add(x.date);
    const pts = [...cuts].sort();
    let blockInterest = 0;
    for (let i = 0; i < pts.length - 1; i++) {
      const from = pts[i];
      const to = pts[i + 1];
      for (const x of pays) if (x.date === from && from !== blockStart) p = Math.max(0, p - x.amount);
      const days = diffDays(from, to);
      const rate = rateOn(rates, from);
      const interest = (p * rate) / 100 / 12 * (days / blockDays);
      blockInterest += interest;
      slices.push({ seg_from: from, seg_to: to, block_no: block, principal: r2(p), annual_rate: rate, days, block_days: blockDays, interest: r2(interest) });
    }
    for (const x of pays) if (x.date === blockEnd) p = Math.max(0, p - x.amount);
    p += blockInterest;
    total += blockInterest;
    blockStart = fullEnd;
    block++;
  }
  return { total: Math.round(total), days: Math.max(0, diffDays(appointedDay, endDate)), basis, slices };
}
