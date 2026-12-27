// Rent, dues and occupancy maths. Pure functions: no page, no storage.
// Dates are 'YYYY-MM-DD' strings, compared as text.

export const pad = (n, w = 2) => String(n).padStart(w, '0');
export const num = v => Number(v) || 0;

export function todayISO(d = new Date()) {
  return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
}
function parts(iso) { const [y, m, d] = String(iso).split('-').map(Number); return { y, m, d }; }
function daysInMonth(y, m) { return new Date(Date.UTC(y, m, 0)).getUTCDate(); }

// k months after iso, keeping the day of month where the month is long enough.
export function addMonths(iso, k) {
  const { y, m, d } = parts(iso);
  const t = y * 12 + (m - 1) + k;
  const ny = Math.floor(t / 12), nm = t % 12 + 1;
  return ny + '-' + pad(nm) + '-' + pad(Math.min(d, daysInMonth(ny, nm)));
}
export function addDays(iso, n) {
  const { y, m, d } = parts(iso);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}
// Whole days from a to b.
export function diffDays(a, b) {
  const A = parts(a), B = parts(b);
  return Math.round((Date.UTC(B.y, B.m - 1, B.d) - Date.UTC(A.y, A.m - 1, A.d)) / 86400000);
}
export function addMonthYM(ym, k) { return addMonths(ym + '-01', k).slice(0, 7); }

// ended    the tenant has moved out (endedOn is in the past)
// upcoming starts in the future
// expired  end date has passed but the tenant has not been moved out or renewed
// expiring ends within the alert window
export function leaseStatus(l, today, alertDays = 60) {
  if (l.endedOn && l.endedOn < today) return 'ended';
  if (l.start > today) return 'upcoming';
  const end = l.endedOn || l.end;
  if (end < today) return 'expired';
  if (diffDays(today, end) <= alertDays) return 'expiring';
  return 'active';
}
export const isLive = s => s === 'active' || s === 'expiring' || s === 'expired';

// One rent charge per month, due on the start date and on the same day of each
// following month, for as long as the tenant stays (to the move-out date, or today).
export function charges(l, today) {
  const stop = l.endedOn && l.endedOn < today ? l.endedOn : today;
  const out = [], rent = num(l.rent);
  for (let k = 0; k < 1200; k++) {
    const due = addMonths(l.start, k);
    if (due > stop) break;
    out.push({ k, due, to: addDays(addMonths(l.start, k + 1), -1), amount: rent });
  }
  return out;
}

// Payments settle the oldest unpaid month first.
export function leaseLedger(l, pays, today) {
  const ch = charges(l, today);
  const billed = ch.reduce((s, c) => s + c.amount, 0);
  const paid = pays.reduce((s, p) => s + num(p.amount), 0);
  let pool = paid;
  const periods = ch.map(c => {
    const p = Math.min(pool, c.amount); pool -= p;
    return { ...c, paid: p, open: c.amount - p };
  });
  const unpaid = periods.filter(p => p.open > 0.005);
  const oldestDue = unpaid.length ? unpaid[0].due : null;
  return {
    billed, paid, balance: Math.round((billed - paid) * 100) / 100, periods,
    monthsBehind: unpaid.length, oldestDue,
    daysOverdue: oldestDue ? diffDays(oldestDue, today) : 0,
  };
}

export function sortPays(pays) {
  return [...pays].sort((a, b) =>
    String(a.date).localeCompare(String(b.date)) || String(a.receiptNo || '').localeCompare(String(b.receiptNo || '')) || String(a.id).localeCompare(String(b.id)));
}

// Which rent months one payment went toward.
export function paymentCoverage(l, pays, payId) {
  const rent = num(l.rent); if (rent <= 0) return [];
  let before = 0, amount = 0, found = false;
  for (const p of sortPays(pays)) {
    if (p.id === payId) { amount = num(p.amount); found = true; break; }
    before += num(p.amount);
  }
  if (!found || amount <= 0) return [];
  const after = before + amount, out = [];
  for (let k = Math.floor(before / rent + 1e-9); k * rent < after - 0.005 && out.length < 120; k++) {
    const part = Math.min(after, (k + 1) * rent) - Math.max(before, k * rent);
    if (part > 0.005) out.push({ from: addMonths(l.start, k), to: addDays(addMonths(l.start, k + 1), -1), amount: part, full: part > rent - 0.005 });
  }
  return out;
}

export function nextNumber(list, field) {
  let max = 0;
  for (const x of list) { const m = /(\d+)\s*$/.exec(String(x[field] || '')); if (m) max = Math.max(max, Number(m[1])); }
  return max + 1;
}

// Does lease a overlap another agreement on the same unit?
export function clash(a, leases) {
  const endOf = l => l.endedOn || l.end;
  return leases.find(b => b.id !== a.id && b.unitId === a.unitId && a.start <= endOf(b) && b.start <= endOf(a)) || null;
}

const blank = () => ({ units: 0, occupied: 0, vacant: 0, roll: 0, avgRent: 0, vacantAsk: 0, due: 0, dueCount: 0, mBilled: 0, mPaid: 0, mCash: 0 });

export function derive(S, today) {
  const alertDays = num(S.settings && S.settings.alertDays) || 60;
  const idx = a => new Map(a.map(x => [x.id, x]));
  const prop = idx(S.properties), unit = idx(S.units), tenant = idx(S.tenants), lease = idx(S.leases);
  const paysBy = new Map();
  for (const p of S.payments) { if (!paysBy.has(p.leaseId)) paysBy.set(p.leaseId, []); paysBy.get(p.leaseId).push(p); }

  const L = new Map(), liveBy = new Map(), nextBy = new Map(), lastEnd = new Map();
  for (const l of S.leases) {
    const status = leaseStatus(l, today, alertDays);
    L.set(l.id, { status, ...leaseLedger(l, paysBy.get(l.id) || [], today) });
    if (isLive(status)) { const c = liveBy.get(l.unitId); if (!c || l.start > c.start) liveBy.set(l.unitId, l); }
    else if (status === 'upcoming') { const c = nextBy.get(l.unitId); if (!c || l.start < c.start) nextBy.set(l.unitId, l); }
    else if (!lastEnd.get(l.unitId) || l.endedOn > lastEnd.get(l.unitId)) lastEnd.set(l.unitId, l.endedOn);
  }

  const month = today.slice(0, 7);
  const P = new Map(S.properties.map(p => [p.id, blank()]));
  const statOf = l => { const u = l && unit.get(l.unitId); return u ? P.get(u.propertyId) : null; };
  for (const u of S.units) {
    const s = P.get(u.propertyId); if (!s) continue;
    s.units++;
    const l = liveBy.get(u.id);
    if (l) { s.occupied++; s.roll += num(l.rent); } else { s.vacant++; s.vacantAsk += num(u.askingRent); }
  }
  for (const l of S.leases) {
    const s = statOf(l); if (!s) continue;
    const i = L.get(l.id);
    if (i.balance > 0.005) { s.due += i.balance; s.dueCount++; }
    for (const c of i.periods) if (c.due.slice(0, 7) === month) { s.mBilled += c.amount; s.mPaid += c.paid; }
  }
  for (const p of S.payments) {
    if (p.method === 'waiver' || String(p.date).slice(0, 7) !== month) continue;
    const s = statOf(lease.get(p.leaseId)); if (s) s.mCash += num(p.amount);
  }
  const T = blank();
  for (const s of P.values()) {
    s.avgRent = s.occupied ? s.roll / s.occupied : 0;
    for (const k of Object.keys(T)) if (k !== 'avgRent') T[k] += s[k];
  }
  T.avgRent = T.occupied ? T.roll / T.occupied : 0;
  return { today, month, alertDays, prop, unit, tenant, lease, paysBy, L, liveBy, nextBy, lastEnd, P, T };
}

// Rent due in one month, agreement by agreement.
export function monthRoll(S, D, ym) {
  const rows = [];
  for (const l of S.leases) for (const c of D.L.get(l.id).periods) if (c.due.slice(0, 7) === ym) rows.push({ lease: l, ...c });
  return rows.sort((a, b) => a.due.localeCompare(b.due));
}

// Billed and cash received for the n months ending at ym.
export function series(S, D, ym, n = 6) {
  const months = Array.from({ length: n }, (_, i) => addMonthYM(ym, i - n + 1));
  const out = new Map(months.map(m => [m, { ym: m, billed: 0, cash: 0 }]));
  for (const i of D.L.values()) for (const c of i.periods) { const o = out.get(c.due.slice(0, 7)); if (o) o.billed += c.amount; }
  for (const p of S.payments) { if (p.method === 'waiver') continue; const o = out.get(String(p.date).slice(0, 7)); if (o) o.cash += num(p.amount); }
  return [...out.values()];
}
