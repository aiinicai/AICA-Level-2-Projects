const { computePayroll, datesBetween } = require('../portal/payroll.js');
const ok = (name, got, exp) => console.log((Math.abs(got - exp) < 0.01 ? 'PASS' : 'FAIL'), name, 'got', got, 'expected', exp);
const settings = { per_day_basis: '26', paid_leave_per_month: 0, late_treatment: 'report_only', late_every_n: 3, grace_minutes: 0, sunday_ot_multiplier: 1.5, absent_multiplier: 1 };
const holidays = [{ holiday_date: '2026-12-25', is_paid: true }];
const decWork = datesBetween('2026-12-01', '2026-12-31').filter(d => new Date(d + 'T12:00:00Z').getUTCDay() !== 0 && d !== '2026-12-25');
const emp = (id, name, extra = {}) => Object.assign({ id, full_name: name, role: 'employee', approval_status: 'approved' }, extra);
const sal = (id, g) => ({ employee_id: id, effective_from: '2026-12-01', monthly_gross: g, basic: g, allowances: 0, tds_monthly: 0 });
const att = (id, d, x = {}) => Object.assign({ employee_id: id, work_date: d, check_in_at: d + 'T04:30:00Z', status: 'present', late_minutes: 0 }, x);
console.log('Dec 2026 working days (Mon–Sat minus Christmas):', decWork.length);

// Employee H: full month, 5 late days (95 min), 1 approved Sunday OT on 13-Dec
let A = decWork.map(d => att('h', d));
[0, 3, 7, 10, 15].forEach((i, k) => A[i].late_minutes = [10, 25, 15, 30, 15][k]);
A.push(att('h', '2026-12-13', { is_overtime: true }));
// Employee A: 22 present, 1 leave, 1 half day, 2 absent (no rows), advance 2000
const an = decWork.slice(0, 22).map(d => att('a', d)); an.push(att('a', decWork[22], { status: 'leave', check_in_at: null })); an.push(att('a', decWork[23], { status: 'half_day' }));
// Employee R: joins 14-Dec, present every working day from joining
const rv = decWork.filter(d => d >= '2026-12-14').map(d => att('r', d));
// Employee S: whole team on official duty 7–12 Dec (bulk marked, no check-in), otherwise present
const so = decWork.map(d => d >= '2026-12-07' && d <= '2026-12-12' ? att('s', d, { status: 'official_duty', check_in_at: null }) : att('s', d));
const res = computePayroll({ month: '2026-12', today: '2027-01-02', settings, holidays,
  employees: [emp('h', 'Employee H'), emp('a', 'Employee A'), emp('r', 'Employee R', { date_of_joining: '2026-12-14' }), emp('s', 'Employee S'), emp('n', 'Employee N'), emp('x', 'Super', { role: 'admin' })],
  salaries: [sal('h', 18000), sal('a', 10000), sal('r', 15000), sal('s', 15000), sal('n', 0)],
  attendance: [...A, ...an, ...rv, ...so], adjustments: [{ employee_id: 'a', advance_recovery: 2000 }] });
const R = Object.fromEntries(res.rows.map(r => [r.employee.id, r]));
console.log('provisional:', res.provisional, '| rows:', res.rows.map(r => r.employee.full_name).join(', '));
ok('Employee H working days', R.h.workingDays, 26); ok('Employee H late days', R.h.lateDays, 5); ok('Employee H late minutes', R.h.lateMinutesTotal, 95);
ok('Employee H OT pay (1.5 × 18000/26)', R.h.otPay, 1038.46); ok('Employee H net (18000 + 1038.46)', R.h.net, 19038);
ok('Employee A LOP days (1 leave + 0.5 half + 2 absent)', R.a.lopDays, 3.5); ok('Employee A LOP ₹ (3.5 × 384.6154)', R.a.lossOfPay, 1346.15);
ok('Employee A net (10000 − 1346.15 − 2000 advance)', R.a.net, 6654);
ok('Employee R pre-joining days (1–12 Dec Mon–Sat)', R.r.preJoinDays, 11); ok('Employee R net (15000 − 11 × 576.923)', R.r.net, 8654);
ok('Employee S duty WITHOUT check-in -> paid duty days', R.s.duty, 0); ok('Employee S duty without check-in -> absent', R.s.absent, 6); ok('Employee S net (15000 − 6 × 576.923)', R.s.net, 11538);
ok('Employee N net', R.n.net, 0);
ok('Total net', res.totals.net, 19038 + 6654 + 8654 + 11538 + 0);
const rd = computePayroll({ month: '2026-12', today: '2027-01-02', settings, holidays, employees: [emp('d', 'Duty Checked In')], salaries: [sal('d', 15000)], attendance: decWork.map(d => att('d', d, d <= '2026-12-05' ? { status: 'official_duty' } : {})), adjustments: [] }).rows[0];
ok('Duty WITH check-in: duty days paid', rd.duty, 5); ok('Duty WITH check-in: absent', rd.absent, 0); ok('Duty WITH check-in: net', rd.net, 15000);
// rule variants
const r2 = computePayroll({ month: '2026-12', today: '2027-01-02', holidays, settings: Object.assign({}, settings, { late_treatment: 'every_n', late_every_n: 3, grace_minutes: 10 }),
  employees: [emp('h', 'Employee H')], salaries: [sal('h', 18000)], attendance: A, adjustments: [] }).rows[0];
ok('Grace 10: late days beyond grace (25,15,30,15 → 4)', r2.lateDays, 4); ok('Every 3 late days = ½ day: cut 0.5 × 692.31', r2.lateDeduction, 346.15);
const r3 = computePayroll({ month: '2026-12', today: '2027-01-02', holidays, settings: Object.assign({}, settings, { late_treatment: 'per_minute' }),
  employees: [emp('h', 'Employee H')], salaries: [sal('h', 18000)], attendance: A, adjustments: [] }).rows[0];
ok('Per-minute: 95 × 692.3077/390', r3.lateDeduction, 168.64);
// provisional month (today 10-Dec): future days not absent
const r4 = computePayroll({ month: '2026-12', today: '2026-12-10', holidays, settings, employees: [emp('a', 'A')], salaries: [sal('a', 10000)], attendance: decWork.filter(d => d <= '2026-12-10').map(d => att('a', d)), adjustments: [] });
console.log('provisional run:', r4.provisional, '| future days:', r4.rows[0].future, '| absent:', r4.rows[0].absent, '| net:', r4.rows[0].net);
// no salary effective yet (Nov) → not listed
console.log('Nov 2026 rows (salary effective Dec):', computePayroll({ month: '2026-11', today: '2026-11-30', holidays, settings, employees: [emp('a', 'A')], salaries: [sal('a', 10000)], attendance: [], adjustments: [] }).rows.length);
