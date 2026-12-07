/* =====================================================================
   ABV & Co. — Payroll calculation (pure functions, no database calls)
   Used by the Salary tab in app.js. Kept separate so it can be tested.
   ===================================================================== */
(function (root) {
  'use strict';
  const NET_MINUTES_PER_DAY = 390;          // 10:00–17:00 minus 30-min break

  const iso = d => d.toISOString().slice(0, 10);
  const isSunday = s => new Date(s + 'T12:00:00Z').getUTCDay() === 0;
  function monthBounds(month) {
    const [y, m] = month.split('-').map(Number);
    const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return { start: `${month}-01`, end: `${month}-${String(last).padStart(2, '0')}` };
  }
  function datesBetween(a, b) {
    const out = []; for (let d = new Date(a + 'T12:00:00Z'); iso(d) <= b; d.setUTCDate(d.getUTCDate() + 1)) out.push(iso(d));
    return out;
  }
  const r2 = n => Math.round((n + Number.EPSILON) * 100) / 100;

  function salaryFor(salaries, employeeId, monthStart) {
    return salaries.filter(s => s.employee_id === employeeId && s.effective_from <= monthStart)
      .sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0] || null;
  }

  /**
   * @param {object} p
   *   month 'YYYY-MM', today 'YYYY-MM-DD', employees [], salaries [], settings {}, holidays [],
   *   attendance [] (rows of the month), adjustments [] (rows of the month)
   * @returns {{rows: object[], totals: object, provisional: boolean, monthWorkingDays: number}}
   */
  function computePayroll(p) {
    const s = Object.assign({ per_day_basis: '26', paid_leave_per_month: 0, late_treatment: 'report_only', late_every_n: 3, grace_minutes: 0, sunday_ot_multiplier: 1.5, absent_multiplier: 1, pf_rate: null, esi_rate: null }, p.settings || {});
    const { start, end } = monthBounds(p.month);
    const provisional = p.today < end;
    const firmHol = new Set((p.holidays || []).filter(h => h.is_paid !== false && h.holiday_date >= start && h.holiday_date <= end).map(h => h.holiday_date));
    const monthMonSat = datesBetween(start, end).filter(d => !isSunday(d));
    const monthWorkingDays = monthMonSat.filter(d => !firmHol.has(d)).length;
    const rows = [];

    for (const e of p.employees) {
      if (e.role === 'admin') continue;
      // former employees are paid for the months they worked (up to the leaving date)
      const leftOn = e.date_of_leaving || null;
      if (e.approval_status !== 'approved' && !(leftOn && leftOn >= start)) continue;
      if (leftOn && leftOn < start) continue;
      const sal = salaryFor(p.salaries || [], e.id, start);
      if (!sal) continue;
      if (e.date_of_joining && e.date_of_joining > end) continue;
      const from = e.date_of_joining && e.date_of_joining > start ? e.date_of_joining : start;
      const to = leftOn && leftOn < end ? leftOn : end;
      const att = (p.attendance || []).filter(a => a.employee_id === e.id && a.work_date >= start && a.work_date <= end);
      const byDate = new Map(att.map(a => [a.work_date, a]));
      const empHol = new Set([...firmHol, ...att.filter(a => a.status === 'holiday' && !a.check_in_at).map(a => a.work_date)]);
      const workDays = monthMonSat.filter(d => d >= from && d <= to && !empHol.has(d));
      const holidaysInPeriod = monthMonSat.filter(d => d >= from && d <= to && empHol.has(d)).length;

      const gross = Number(sal.monthly_gross) || 0, allowances = Number(sal.allowances) || 0;
      const perDayBase = s.per_day_basis === '30' ? 30 : s.per_day_basis === 'actual' ? Math.max(1, monthWorkingDays) : 26;
      const perDay = gross / perDayBase;

      let present = 0, duty = 0, half = 0, leave = 0, absent = 0, future = 0, dutyNoCheckin = 0;
      for (const d of workDays) {
        if (d > p.today) { future++; continue; }
        const a = byDate.get(d);
        if (!a) { absent++; continue; }
        if (a.status === 'leave') leave++;
        else if (a.status === 'half_day') half++;
        else if (a.status === 'official_duty') { if (a.check_in_at) duty++; else { absent++; dutyNoCheckin++; } }   // official duty paid only with a check-in
        else if (a.status === 'absent') absent++;
        else if (a.check_in_at) present++;
        else absent++;
      }
      const otDays = att.filter(a => a.is_overtime && a.check_in_at).length;
      const lateRows = att.filter(a => a.check_in_at && !a.is_overtime && (a.late_minutes || 0) > 0);
      const lateMinutesTotal = lateRows.reduce((t, a) => t + (a.late_minutes || 0), 0);
      const lateBeyondGrace = lateRows.filter(a => a.late_minutes > s.grace_minutes);
      const lateDays = lateBeyondGrace.length;
      const lateMinutesBeyondGrace = lateBeyondGrace.reduce((t, a) => t + (a.late_minutes - s.grace_minutes), 0);

      const leaveDaysUsed = leave + 0.5 * half;
      const unpaidLeaveDays = Math.max(0, leaveDaysUsed - Number(s.paid_leave_per_month || 0));
      const absentDeductDays = absent * Number(s.absent_multiplier || 1);
      // days of the month before joining are not paid (Mon–Sat, incl. holidays before joining)
      const preJoinDays = monthMonSat.filter(d => d < from).length;
      // days after the leaving date are not paid either
      const postLeaveDays = monthMonSat.filter(d => d > to).length;
      const lopDays = unpaidLeaveDays + absentDeductDays + preJoinDays + postLeaveDays;
      const lossOfPay = r2(Math.min(gross, lopDays * perDay));
      let lateDeduction = 0;
      if (s.late_treatment === 'every_n') lateDeduction = Math.floor(lateDays / Math.max(1, s.late_every_n)) * 0.5 * perDay;
      else if (s.late_treatment === 'per_minute') lateDeduction = lateMinutesBeyondGrace * perDay / NET_MINUTES_PER_DAY;
      lateDeduction = r2(Math.min(lateDeduction, Math.max(0, gross - lossOfPay)));
      const otPay = r2(otDays * Number(s.sunday_ot_multiplier || 0) * perDay);

      const adj = (p.adjustments || []).find(x => x.employee_id === e.id) || {};
      const additions = Number(adj.other_additions) || 0;
      const earnedFixed = Math.max(0, gross - lossOfPay - lateDeduction);
      const earnedRatio = gross > 0 ? earnedFixed / gross : 0;
      const grossEarned = r2(earnedFixed + allowances + otPay + additions);
      const basic = sal.basic != null ? Number(sal.basic) : gross;
      const pf = sal.pf_applicable && s.pf_rate ? r2(Number(s.pf_rate) * basic * earnedRatio) : 0;
      const esi = sal.esi_applicable && s.esi_rate ? r2(Number(s.esi_rate) * grossEarned) : 0;
      const tds = Number(sal.tds_monthly) || 0;
      const advance = Number(adj.advance_recovery) || 0, otherDed = Number(adj.other_deductions) || 0;
      const totalDeductions = r2(pf + esi + tds + advance + otherDed);
      const net = Math.max(0, Math.round(grossEarned - totalDeductions));

      rows.push({
        employee: e, salary: sal, gross, allowances, perDay: r2(perDay), perDayBase,
        workingDays: workDays.length, holidays: holidaysInPeriod, present, duty, dutyNoCheckin, half, leave, absent, future,
        preJoinDays, postLeaveDays, leftOn: leftOn && leftOn <= end ? leftOn : null, lopDays: r2(lopDays), unpaidLeaveDays: r2(unpaidLeaveDays),
        lateDays, lateCount: lateRows.length, lateMinutesTotal, lateMinutesBeyondGrace, lateDeduction,
        otDays, otPay, lossOfPay, additions, grossEarned, pf, esi, tds, advance, otherDed, totalDeductions, net,
        adjustmentNote: adj.note || '', joinedMidMonth: from > start
      });
    }
    rows.sort((a, b) => a.employee.full_name.localeCompare(b.employee.full_name));
    const sum = k => r2(rows.reduce((t, r) => t + (r[k] || 0), 0));
    const totals = { gross: sum('gross'), lossOfPay: sum('lossOfPay'), lateDeduction: sum('lateDeduction'), otPay: sum('otPay'), additions: sum('additions'), allowances: sum('allowances'), grossEarned: sum('grossEarned'), totalDeductions: sum('totalDeductions'), net: rows.reduce((t, r) => t + r.net, 0), lateMinutesTotal: rows.reduce((t, r) => t + r.lateMinutesTotal, 0) };
    return { rows, totals, provisional, monthWorkingDays, start, end };
  }

  const api = { computePayroll, monthBounds, datesBetween, NET_MINUTES_PER_DAY };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.ABVPayroll = api;
})(typeof window !== 'undefined' ? window : globalThis);
