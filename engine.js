'use strict';
// Pure calculation engine: attendance -> hours -> pay days -> salary, overtime, EPF.
// No database access here so every rule can be unit-tested.

const IST_MS = 5.5 * 3600 * 1000;
const r2 = (n) => Math.round((n + Number.EPSILON) * 100) / 100;
const rInt = (n) => Math.floor(n + 0.5 + 1e-9); // round half up (EPFO rounds to nearest rupee)

const DEFAULTS = {
  company_name: 'My Company',
  establishment_code: '',
  // Attendance rules
  full_day_hours: 6,          // >= this -> full day, otherwise half day
  std_daily_hours: 8,         // used for monthly minimum = std_daily_hours x working days
  ot_daily_threshold: 8.5,    // daily hours above this are recorded as potential overtime
  // Overtime payment
  ot_base: 'basic_da',        // basic_da | gross : wage base for hourly OT rate
  ot_multiplier: 2,           // employer-defined multiple of normal hourly rate
  ot_cap_potential: false,    // optional: payable OT cannot exceed total potential OT
  // Sunday / leave policy
  sunday_policy: 'paid',      // paid | unpaid | conditional
  sunday_min_days: 4,         // conditional: paid days Mon-Sat of that week needed to earn the Sunday
  leave_count_sundays: true,  // Sundays inside a leave period are counted as leave days
  paid_leave_per_year: 12,
  leave_year_start_month: 1,
  // EPF statutory parameters (editable because the law changes)
  pf_ceiling: 15000,
  ee_rate: 12,
  er_rate: 12,
  eps_rate: 8.33,
  eps_max_wage: 15000,
  edli_rate: 0.5,
  edli_max_wage: 15000,
  admin_rate: 0.5,
  admin_min: 500,
  // Attendance workflow
  attendance_mode: 'simple',  // simple = punch in panel, employer approves | strict = GPS + selfie + device checks
  require_day_approval: true, // only employer-approved days count in payroll
  ot_approval_required: true, // overtime is paid only after employer approves the hours
  // Anti-proxy (strict mode)
  geofence_mode: 'block',     // block | flag
  max_accuracy_m: 100,
  device_binding: true,
  selfie_required: true,
  max_speed_kmh: 150,
  position_max_age_s: 180,
  min_punch_gap_s: 60,
};

const localDate = (iso) => new Date(new Date(iso).getTime() + IST_MS).toISOString().slice(0, 10);
const daysInMonth = (m) => { const [y, mm] = m.split('-').map(Number); return new Date(Date.UTC(y, mm, 0)).getUTCDate(); };
const dow = (d) => new Date(d + 'T00:00:00Z').getUTCDay(); // 0 = Sunday
const addDays = (d, n) => new Date(new Date(d + 'T00:00:00Z').getTime() + n * 864e5).toISOString().slice(0, 10);
const datesOf = (m) => Array.from({ length: daysInMonth(m) }, (_, i) => `${m}-${String(i + 1).padStart(2, '0')}`);

// Pair IN/OUT punches into sessions; hours are credited to the date of the IN punch.
function sessionsFromLogs(logs) {
  const sorted = [...logs].sort((a, b) => new Date(a.server_time) - new Date(b.server_time));
  const sessions = []; const issues = []; let open = null;
  for (const l of sorted) {
    if (l.type === 'IN') {
      if (open) issues.push({ date: localDate(open.server_time), issue: 'missing OUT' });
      open = l;
    } else if (l.type === 'OUT') {
      if (open) {
        const ms = new Date(l.server_time) - new Date(open.server_time);
        sessions.push({ date: localDate(open.server_time), in: open.server_time, out: l.server_time, hours: ms / 3.6e6 });
        open = null;
      } else issues.push({ date: localDate(l.server_time), issue: 'OUT without IN' });
    }
  }
  if (open) issues.push({ date: localDate(open.server_time), issue: 'missing OUT' });
  return { sessions, issues };
}

function workingDaysDefault(month, holidays) {
  const hol = new Set(holidays.map((h) => h.date));
  return datesOf(month).filter((d) => dow(d) !== 0 && !hol.has(d)).length;
}

/**
 * input: {
 *  month 'YYYY-MM', settings, holidays [{date,paid}], workingDays (override|null),
 *  logs [{type,server_time}], adjustments {date: hours}, leaveDays {date: paid(0/1)},
 *  structure {basic,da,hra,other_allow,ot_rate_type,ot_rate_value}|null,
 *  emp {doj, pf_applicable, pf_on_actual, eps_eligible}, extras [{type:'earning'|'deduction',label,amount}],
 *  asOf 'YYYY-MM-DD' (days after this are not counted; default = month end)
 * }
 */
function computeMonth(inp) {
  const S = { ...DEFAULTS, ...(inp.settings || {}) };
  const month = inp.month; const dates = datesOf(month); const dim = dates.length;
  const asOf = inp.asOf || dates[dim - 1];
  const hol = new Map((inp.holidays || []).map((h) => [h.date, h]));
  const wd = inp.workingDays || workingDaysDefault(month, inp.holidays || []);
  const { sessions, issues } = sessionsFromLogs(inp.logs || []);
  const hoursBy = {};
  for (const s of sessions) hoursBy[s.date] = (hoursBy[s.date] || 0) + s.hours;
  const adj = inp.adjustments || {};
  for (const d of Object.keys(adj)) hoursBy[d] = adj[d]; // employer correction replaces punch hours (audited)
  const leaveDays = inp.leaveDays || {};
  const doj = inp.emp && inp.emp.doj ? inp.emp.doj : '0000-00-00';

  const days = []; let actual = 0, potential = 0;
  let pendingDays = 0;
  let present = 0, half = 0, plDays = 0, ulDays = 0, absent = 0, paidSundays = 0, paidHolidays = 0, preJoin = 0;
  for (const date of dates) {
    const d = { date, dow: dow(date), hours: 0, potentialOT: 0, status: '', paid: 0 };
    days.push(d);
    if (date > asOf) { d.status = ''; continue; }
    if (date < doj) { d.status = '-'; preJoin++; continue; }
    let h = r2(hoursBy[date] || 0);
    if (inp.dayApprovals !== undefined && h > 0 && !(date in adj)) { // employer corrections count as approved
      const ap = inp.dayApprovals[date];
      if (ap !== 'approved') { d.approval = ap || 'pending'; d.rawHours = h; h = 0; if (!ap) pendingDays++; }
    }
    d.hours = h;
    const worked = h > 0;
    if (worked) { actual += h; d.potentialOT = r2(Math.max(0, h - S.ot_daily_threshold)); potential += d.potentialOT; }
    const att = !worked ? 0 : (h >= S.full_day_hours ? 1 : 0.5);
    const isSun = d.dow === 0; const H = hol.get(date);
    if (isSun) d.status = 'SUN'; else if (H) d.status = 'HOL';
    else if (att === 1) d.status = 'P'; else if (att === 0.5) d.status = 'H';
    else if (leaveDays[date] === 1) d.status = 'PL'; else if (leaveDays[date] === 0) d.status = 'UL'; else d.status = 'A';
    if (isSun || H) { d.worked = att; }
    // paid value of the day
    if (isSun) { d.paid = 0; /* resolved after loop for conditional policy */ }
    else if (H) d.paid = H.paid === 0 ? att : 1;
    else if (att) d.paid = att;
    else if (leaveDays[date] === 1) d.paid = 1;
    // leave on a half day: other half is not paid (attendance prevails)
    if (d.status === 'P') present++; else if (d.status === 'H') half++;
    else if (d.status === 'PL') plDays++; else if (d.status === 'UL') ulDays++; else if (d.status === 'A') absent++;
  }
  // Sundays
  for (const d of days) {
    if (d.dow !== 0 || d.status !== 'SUN') continue;
    const att = d.worked || 0; let paid = 0;
    if (S.sunday_policy === 'paid') paid = 1;
    else if (S.sunday_policy === 'conditional') {
      let earned = 0;
      for (let i = 6; i >= 1; i--) { const x = days.find((y) => y.date === addDays(d.date, -i)); if (x) earned += x.paid; }
      paid = earned >= S.sunday_min_days ? 1 : 0;
    }
    d.paid = Math.max(paid, att);
    if (d.paid) paidSundays += d.paid;
  }
  for (const d of days) if (d.status === 'HOL') paidHolidays += d.paid;

  const paidDays = Math.min(dim, r2(days.reduce((a, d) => a + d.paid, 0)));
  const requiredHours = r2(S.std_daily_hours * wd);
  actual = r2(actual); potential = r2(potential);
  let payableOT = r2(Math.max(0, actual - requiredHours));
  if (S.ot_cap_potential) payableOT = Math.min(payableOT, potential);
  let approvedOT = payableOT, otStatus = 'auto';
  if (inp.otApproval !== undefined) { // employer approval gate
    const a = inp.otApproval || {};
    if (a.status === 'approved') { approvedOT = r2(Math.min(payableOT, a.hours == null ? payableOT : +a.hours)); otStatus = 'approved'; }
    else if (a.status === 'rejected') { approvedOT = 0; otStatus = 'rejected'; }
    else { approvedOT = 0; otStatus = payableOT > 0 ? 'pending' : 'none'; }
  }

  // ---- Salary ----
  const st = inp.structure || null;
  const comp = st ? { basic: +st.basic || 0, da: +st.da || 0, hra: +st.hra || 0, other: +st.other_allow || 0 } : { basic: 0, da: 0, hra: 0, other: 0 };
  const fixedGross = r2(comp.basic + comp.da + comp.hra + comp.other);
  const f = paidDays / dim;
  const earned = { basic: r2(comp.basic * f), da: r2(comp.da * f), hra: r2(comp.hra * f), other: r2(comp.other * f) };
  const earnedGross = r2(earned.basic + earned.da + earned.hra + earned.other);

  let otRate = 0;
  const type = st && st.ot_rate_type ? st.ot_rate_type : null;
  if (type === 'fixed' && st.ot_rate_value != null) otRate = +st.ot_rate_value;
  else {
    const mult = type === 'multiplier' && st.ot_rate_value != null ? +st.ot_rate_value : S.ot_multiplier;
    const base = S.ot_base === 'gross' ? fixedGross : comp.basic + comp.da;
    otRate = (base / (wd * S.std_daily_hours)) * mult;
  }
  otRate = r2(otRate);
  const otPay = r2(approvedOT * otRate);

  const extrasE = (inp.extras || []).filter((x) => x.type === 'earning').reduce((a, x) => a + +x.amount, 0);
  const extrasD = (inp.extras || []).filter((x) => x.type === 'deduction').reduce((a, x) => a + +x.amount, 0);

  // ---- EPF ----
  const e = inp.emp || {};
  const pfWage = r2(earned.basic + earned.da);
  const pfOn = !!e.pf_applicable;
  const epfWages = pfOn ? rInt(e.pf_on_actual ? pfWage : Math.min(pfWage, S.pf_ceiling)) : 0;
  const epsWages = pfOn && e.eps_eligible !== 0 && e.eps_eligible !== false ? rInt(Math.min(pfWage, S.eps_max_wage)) : 0;
  const edliWages = pfOn ? rInt(Math.min(pfWage, S.edli_max_wage)) : 0;
  const eeEpf = rInt(epfWages * S.ee_rate / 100);
  const erTotal = rInt(epfWages * S.er_rate / 100);
  const eps = Math.min(rInt(epsWages * S.eps_rate / 100), rInt(S.eps_max_wage * S.eps_rate / 100));
  const erEpf = Math.max(0, erTotal - eps);
  const edli = rInt(edliWages * S.edli_rate / 100);
  const adminCharge = rInt(epfWages * S.admin_rate / 100); // establishment minimum applied in the EPF report
  const ncp = Math.max(0, dim - preJoin - Math.min(paidDays, dim - preJoin));

  const grossTotal = r2(earnedGross + otPay + extrasE);
  const totalDed = r2(eeEpf + extrasD);
  const net = r2(grossTotal - totalDed);

  return {
    month, daysInMonth: dim, workingDays: wd, asOf, days, issues,
    present, half, paidLeave: plDays, unpaidLeave: ulDays, absent, paidSundays, paidHolidays, paidDays,
    actualHours: actual, requiredHours, potentialOT: potential, payableOT, approvedOT, otStatus, pendingDays, otRate, otPay,
    fixed: { ...comp, gross: fixedGross }, earned: { ...earned, gross: earnedGross },
    extrasEarning: r2(extrasE), extrasDeduction: r2(extrasD),
    epf: { pfWage, epfWages, epsWages, edliWages, eeEpf, erEpf, eps, erTotal, edli, adminCharge, ncp, applicable: pfOn },
    grossTotal, totalDeductions: totalDed, netPay: net,
    hasStructure: !!st,
  };
}

// Leave year helpers
function leaveYearRange(date, startMonth) {
  const [y, m] = date.split('-').map(Number);
  const sy = m >= startMonth ? y : y - 1;
  const from = `${sy}-${String(startMonth).padStart(2, '0')}-01`;
  const toY = startMonth === 1 ? sy : sy + 1; const toM = startMonth === 1 ? 12 : startMonth - 1;
  const to = `${toY}-${String(toM).padStart(2, '0')}-${String(daysInMonth(`${toY}-${String(toM).padStart(2, '0')}`)).padStart(2, '0')}`;
  return { from, to };
}

module.exports = { DEFAULTS, computeMonth, sessionsFromLogs, workingDaysDefault, localDate, daysInMonth, dow, addDays, datesOf, leaveYearRange, r2, rInt };
