const test = require('node:test'), assert = require('node:assert'), fs = require('fs'), path = require('path'), nodeCrypto = require('crypto');
const createGoogleStandIn = require('../tools/google-stand-in.js');
const code = fs.readFileSync(path.join(__dirname, '../src/Code.gs'), 'utf8');
const page = fs.readFileSync(path.join(__dirname, '../src/Index.html'), 'utf8');

/** A fresh app with its own clock. Default: Wednesday 16 Dec 2026, 8:00 PM IST. */
function app(at = '2026-12-16T20:00:00+05:30') {
  const g = createGoogleStandIn();
  const clock = { now: Date.parse(at) };
  class FakeDate extends Date { constructor(...a) { a.length ? super(...a) : super(clock.now); } static now() { return clock.now; } }
  const names = ['SpreadsheetApp', 'CacheService', 'PropertiesService', 'LockService', 'Utilities', 'Date', 'console'];
  const errors = [];
  const s = new Function(...names, code + '\nreturn { api, setUp_, startFresh_, setUpTimesheetApp, newDemoPassword, startWithMyFirm, pbkdf2_, sha256Hex_, read_, ROUTES_, settings_, makeBook_, slip_, lockRun_, yearTax_, splitDay_, isOff_, reportLines_, book_, halfStart_, monthsAfter_, withLock_ };')(
    g.SpreadsheetApp, g.CacheService, g.PropertiesService, g.LockService, g.Utilities, FakeDate, { error(e) { errors.push(e); } });
  const password = s.setUp_('Test');
  const raw = (token, action, data) => { const r = JSON.parse(s.api(token, action, data)); assert.deepEqual(errors, []); return r; };
  const login = (id, pw = password) => {
    const r = raw('', 'login', { userId: id, password: pw });
    if (!r.ok) throw new Error(r.error);
    const call = (action, data) => raw(r.data.token, action, data);
    call.profile = r.data;
    call.ok = (action, data) => { const x = call(action, data); assert.ok(x.ok, action + ': ' + x.error); return x.data; };
    return call;
  };
  const go = (time) => { clock.now = Date.parse(time + '+05:30'); };
  return { s, g, password, raw, login, go };
}

/* ---------- The pay calculation, against figures worked out by hand ---------- */

const world = app();
function book(options = {}) {
  const user = { UserID: 'E1', Name: 'Test', Role: options.role || 'Staff', Team: 'GST', JoinDate: '2026-04-01', ExitDate: '', Designation: '', Status: 'Active', ...options.user };
  const settings = { ...world.s.settings_(), holidayDates: { '2026-10-02': 'Gandhi Jayanti' } };
  const salaries = (options.salaries || [['2026-04-01', 40000]]).map(([d, m]) => ({ UserID: 'E1', EffectiveFrom: d, Monthly: m, SetAt: d }));
  const b = world.s.makeBook_({
    users: [user], attendance: (options.present || []).map((d) => ({ UserID: 'E1', Date: d })), leave: options.leave || [], timesheet: options.time || [], salaries, settings,
    details: [{ UserID: 'E1', PF: 'Y', ESI: 'Y', PT: 'Y', ...options.detail }], adjustments: options.adjustments || [], slips: [], months: []
  });
  return { b, user, slip: (m) => world.s.slip_(b, user, m).row, lock: (m) => { const run = [world.s.slip_(b, user, m)]; world.s.lockRun_(b, m, run, 'A', ''); return run[0].row; } };
}
let n = 0;
const time = (date, from, to, more = {}) => ({ ID: 'T' + n++, UserID: 'E1', Date: date, From: `${date} ${from}:00`, To: `${date} ${to}:00`, Role: 'Staff', Status: 'Approved', ClientID: 'C1', PaidIn: '', ...more });

test('a plain month: split, PF, professional tax and no TDS', () => {
  const x = book().slip('2026-10');
  assert.deepEqual([x.WorkingDays, x.Basic, x.HRA, x.Special, x.Gross], [21, 20000, 8000, 12000, 40000]);
  assert.deepEqual([x.PF, x.ESI, x.PT, x.TDS, x.Net], [3000, 0, 208, 0, 40000 - 3208]);
  assert.deepEqual([x.EmployerPF, x.EmployerPFOther], [3000, 250]);
});

test('overtime counts from 30 minutes, at 2x for staff and 1.5x for managers', () => {
  const day = '2026-10-05', hour = 40000 / 187;
  assert.equal(book({ time: [time(day, '10:00', '18:59')] }).slip('2026-10').Overtime, 0);
  const half = book({ time: [time(day, '10:00', '19:00')] }).slip('2026-10');
  assert.deepEqual([half.Overtime, half.OvertimeHours], [Math.round(hour * 0.5 * 2), 0.5]);
  assert.equal(book({ time: [time(day, '10:00', '20:30')] }).slip('2026-10').Overtime, Math.round(hour * 2 * 2));
  assert.equal(book({ role: 'Manager', salaries: [['2026-04-01', 80000]], time: [time(day, '10:00', '20:30', { Role: 'Manager' })] }).slip('2026-10').Overtime, Math.round(80000 / 187 * 2 * 1.5));
  assert.equal(book({ time: [time(day, '10:00', '20:30', { Status: 'Submitted' })] }).slip('2026-10').Overtime, 0, 'unapproved time is never paid');
});

test('weekend and holiday time is 2x for every hour, for everyone', () => {
  for (const day of ['2026-10-03', '2026-10-04', '2026-10-02']) assert.equal(book({ time: [time(day, '10:00', '14:00')] }).slip('2026-10').Weekend, Math.round(40000 / 187 * 4 * 2), day);
  assert.equal(book({ role: 'Manager', salaries: [['2026-04-01', 80000]], time: [time('2026-10-03', '10:00', '14:00', { Role: 'Manager' })] }).slip('2026-10').Weekend, Math.round(80000 / 187 * 4 * 2));
});

test('overtime goes to the work done last, whatever order it was entered in', () => {
  const parts = world.s.splitDay_([time('2026-10-05', '16:00', '20:30', { ID: 'late' }), time('2026-10-05', '10:00', '16:00', { ID: 'early' })], false, { standardHours: 8.5, overtimeAfter: 30 });
  assert.deepEqual(parts.map((p) => [p.entry.ID, p.normal, p.overtime]), [['early', 360, 0], ['late', 150, 120]]);
});

test('unpaid leave, a mid-month joiner, a leaver and a mid-month rise', () => {
  const leave = [{ UserID: 'E1', Type: 'Unpaid Leave', Status: 'Approved', From: '2026-10-09', To: '2026-10-12' }];   // Friday to Monday: 2 working days
  const x = book({ leave }).slip('2026-10');
  assert.deepEqual([x.UnpaidDays, x.PaidDays, x.UnpaidLeave], [2, 19, Math.round(40000 / 21 * 2)]);
  assert.equal(book({ leave: [{ ...leave[0], From: '2026-10-01', To: '2026-10-31' }] }).slip('2026-10').Net, 0, 'a whole month unpaid pays nothing');
  assert.equal(book({ leave: [{ ...leave[0], Type: 'Casual Leave' }] }).slip('2026-10').UnpaidLeave, 0);
  assert.equal(book({ leave, present: ['2026-10-09'] }).slip('2026-10').UnpaidDays, 1, 'a day actually worked is paid');
  assert.equal(book({ user: { JoinDate: '2026-10-19' }, salaries: [['2026-10-19', 42000]] }).slip('2026-10').Gross, 20000);   // 10 of 21 days
  assert.equal(book({ user: { ExitDate: '2026-10-16' }, salaries: [['2026-04-01', 42000]] }).slip('2026-10').Gross, 22000);   // 11 of 21 days
  assert.equal(book({ salaries: [['2026-04-01', 42000], ['2026-10-19', 63000]] }).slip('2026-10').Gross, 22000 + 30000);
});

test('PF ceiling, ESI limit and the ESI contribution period', () => {
  const low = book({ salaries: [['2026-04-01', 25000]] }).slip('2026-10');   // wages: 80% = 20,000
  assert.deepEqual([low.PFWages, low.PF, low.ESI, low.EmployerESI], [20000, 2400, 150, 650]);
  assert.equal(book({ salaries: [['2026-04-01', 26251]] }).slip('2026-10').ESI, 0);
  const risen = book({ salaries: [['2026-04-01', 25000], ['2026-11-01', 30000]] });
  assert.equal(risen.slip('2026-12').ESI, 180, 'covered until the period ends in March');
  assert.equal(risen.slip('2027-04').ESI, 0);
  const off = book({ detail: { PF: 'N', ESI: 'N', PT: 'N' }, salaries: [['2026-04-01', 25000]] }).slip('2026-10');
  assert.equal(off.Deductions, 0);
});

test('professional tax for a half-year adds up to the slab exactly', () => {
  const x = book();
  const paid = ['2026-10', '2026-11', '2026-12', '2027-01', '2027-02', '2027-03'].map((m) => x.lock(m).PT);
  assert.equal(paid.reduce((a, b) => a + b), 1250);
  assert.ok(paid.every((p) => p === 208 || p === 209), String(paid));
});

test('income tax: slabs, rebate, marginal relief, and the monthly deduction', () => {
  const tax = (x) => world.s.yearTax_(x, world.s.settings_());
  assert.equal(tax(1275000), 0);
  assert.equal(tax(1285000), 10400);    // 12,10,000 taxable: limited to the 10,000 above 12 lakh, plus cess
  assert.equal(tax(1800000), 150800);   // 17,25,000 taxable: 20,000 + 40,000 + 60,000 + 25,000, plus cess
  assert.equal(tax(3075000), Math.round((300000 + 600000 * 0.3) * 1.04));
  const x = book({ salaries: [['2026-04-01', 150000]], detail: { PriorYear: '2026-27', PriorIncome: 900000, PriorTDS: 75400 } });
  const months = ['2026-10', '2026-11', '2026-12', '2027-01', '2027-02', '2027-03'].map((m) => x.lock(m));
  assert.equal(months[0].TDS, Math.round(75400 / 6));
  assert.ok(Math.abs(months.reduce((a, m) => a + m.TDS, 0) - 75400) <= 1);
  assert.equal(months[5].YearIncome, 1800000);
});

test('time approved after a month is locked is paid once, as arrears', () => {
  const x = book({ time: [time('2026-10-05', '10:00', '19:30')] });
  assert.equal(x.lock('2026-10').Overtime, 428);
  assert.equal(x.slip('2026-11').Arrears, 0);
  const late = time('2026-10-05', '19:30', '20:30');
  x.b.timesheet.push(late); x.b.entries['E12026-10-05'].push(late);
  assert.equal(x.lock('2026-11').Arrears, 428);
  assert.equal(x.slip('2026-12').Arrears, 0);
});

test('bonus, arrears and recovery', () => {
  const add = (Type, Amount) => ({ UserID: 'E1', Month: '2026-10', Type, Amount });
  const x = book({ adjustments: [add('Bonus', 5000), add('Arrears', 1000), add('Advance or loan recovery', 2000)] }).slip('2026-10');
  assert.deepEqual([x.Gross, x.Recovery, x.Net], [46000, 2000, 46000 - 3208 - 2000]);
});

/* ---------- Sample data and reports ---------- */

test('sample data is consistent, and the readable password is not in the Sheet', () => {
  const { s, g, password } = world;
  const users = s.read_('Users');
  assert.deepEqual(['Admin', 'Manager', 'Staff'].map((r) => users.filter((u) => u.Role === r).length), [2, 6, 42]);
  assert.equal(new Set(users.map((u) => u.Name)).size, 50);
  const sheet = s.read_('Timesheet');
  assert.ok(sheet.length > 4000);
  const mine = {};
  sheet.forEach((e) => { (mine[e.UserID] = mine[e.UserID] || []).push(e); assert.ok(e.To > e.From && e.To <= '2026-12-16 20:00:00'); });
  for (const list of Object.values(mine)) { list.sort((a, b) => (a.From < b.From ? -1 : 1)); list.forEach((e, i) => assert.ok(!i || e.From >= list[i - 1].To)); }
  const weekend = {};
  s.read_('Attendance').forEach((a) => { if (s.isOff_(a.Date)) { const k = a.UserID + a.Date.slice(0, 7); weekend[k] = (weekend[k] || 0) + 1; assert.ok(weekend[k] <= 2); } });
  assert.ok(s.read_('Leave').some((l) => l.Type === 'Unpaid Leave' && l.Status === 'Approved'));
  assert.ok(!JSON.stringify(g.sheets).includes(password));
});

test('set-up works at any time of day, on any day of the week and in any month', () => {
  for (const at of ['2026-12-13T09:00:00', '2026-12-31T00:05:00', '2027-01-01T08:00:00', '2027-02-27T23:55:00', '2027-04-01T07:00:00', '2027-05-03T12:00:00']) {
    const a = app(at + '+05:30'), admin = a.login('EMP001');
    admin.ok('todayStatus'); admin.ok('timeReport', { from: '2026-12-01', to: '2027-05-31', groups: ['client'] });
    const p = admin.ok('payroll');
    assert.equal(p.month, at.slice(0, 7)); assert.equal(p.slips.length, 48);
  }
});

test('the cost report agrees with payroll for every locked month', () => {
  const admin = world.login('EMP001');
  for (const [month, last] of [['2026-10', '31'], ['2026-11', '30']]) {
    const pay = admin.ok('payroll', { month });
    assert.ok(pay.locked && pay.slips.length === 48);
    const paid = pay.slips.reduce((t, x) => t + x.fixed - x.UnpaidLeave + x.Overtime + x.Weekend, 0);
    for (const groups of [['client'], ['person', 'month'], ['type', 'head', 'year']]) {
      const r = admin.ok('timeReport', { from: `${month}-01`, to: `${month}-${last}`, groups });
      assert.ok(Math.abs(r.total.cost - paid) < 60, `${month}: ${r.total.cost} against ${paid}`);
      assert.ok(Math.abs(r.rows.reduce((t, x) => t + x.cost, 0) - r.total.cost) < 1);
    }
    const people = admin.ok('timeReport', { from: `${month}-01`, to: `${month}-${last}`, groups: ['person'] }).rows;
    for (const x of pay.slips) assert.ok(Math.abs(people.find((p) => p.names[0] === x.Name).cost - (x.fixed - x.UnpaidLeave + x.Overtime + x.Weekend)) < 2, x.Name);
  }
});

test('report filters, and one client\'s cost adds up by employee', () => {
  const admin = world.login('EMP001'), range = { from: '2026-11-01', to: '2026-11-30' };
  const all = admin.ok('timeReport', { ...range, groups: ['client'] });
  const client = all.rows.find((r) => r.names[0] === 'Coral Bay Exports');
  const one = admin.ok('exportTimeReport', { ...range, groups: ['person'], filters: { client: 'C003' }, format: 'Excel' });
  assert.equal(one.total.cost, client.cost);
  assert.ok(Math.abs(one.detail.reduce((t, x) => t + x.cost, 0) - client.cost) < 1);
  assert.ok(all.total.utilisation > 50 && all.total.utilisation < 100);
  assert.equal(admin.ok('timeReport', { ...range, groups: ['client'], ownTime: false }).rows.some((r) => /no client/.test(r.names[0])), false);
  assert.match(admin('timeReport', { from: '2026-11-30', to: '2026-11-01' }).error, /before the From/);
});

/* ---------- Who can see and do what ---------- */

test('every action refuses the roles it is not meant for', () => {
  const a = app(), who = { Staff: a.login('EMP009'), Manager: a.login('EMP003'), Admin: a.login('EMP001') };
  for (const [name, route] of Object.entries(a.s.ROUTES_)) {
    if (!route.roles) { assert.equal(name, 'login'); continue; }
    assert.equal(a.raw('', name, {}).code, 'LOGIN');
    for (const role of Object.keys(who)) if (!route.roles.includes(role)) assert.match(who[role](name, {}).error, /do not have access/, role + ' ' + name);
  }
  for (const name of ['payroll', 'salary', 'saveSalary', 'users', 'lockPayroll', 'exportPayroll', 'settings']) assert.deepEqual(a.s.ROUTES_[name].roles, ['Admin']);
  for (const bad of ['constructor', '__proto__', 'nothing']) assert.match(who.Admin(bad).error, /Unknown/);
});

test('managers and staff never receive a salary or a cost', () => {
  const a = app(), range = { from: '2026-11-01', to: '2026-11-30' };
  const secret = /cost"|salary|monthly|"net"|gross|\b[48]0000\b|pbkdf2/i;
  for (const id of ['EMP003', 'EMP009']) {
    const c = a.login(id);
    const text = JSON.stringify([c.profile, ...['me', 'myAttendance', 'myLeave', 'timesheet', 'work'].map((x) => c.ok(x))]).replace('"salaryNotice":null', '').replace('"salaryNotice":null', '');
    assert.deepEqual(text.match(secret), null, 'found near: ' + text.slice(Math.max(0, text.search(secret) - 60), text.search(secret) + 40));
    const own = c.ok('myPay');
    assert.ok(own.slips.length === 2 && own.slips.every((x) => x.UserID === id));
    assert.ok(![...JSON.stringify(own).matchAll(/EMP\d{3}/g)].some((m) => m[0] !== id));
  }
  const m = a.login('EMP003');
  const text = JSON.stringify([m.ok('approvals'), m.ok('todayStatus'), m.ok('masters'), m.ok('report', range), m.ok('timeReport', { ...range, groups: ['person'] }), m.ok('exportTimeReport', { ...range, groups: ['client'], format: 'Excel' })]);
  assert.deepEqual(text.match(secret), null, 'found near: ' + text.slice(Math.max(0, text.search(secret) - 60), text.search(secret) + 40));
});

test('a manager sees and decides only their own team', () => {
  const a = app(), m = a.login('EMP003'), other = a.login('EMP004');
  const r = m.ok('timeReport', { from: '2026-11-01', to: '2026-11-30', groups: ['person'], filters: { person: 'EMP016' } });
  assert.equal(r.rows.length, 0);
  assert.equal(m.ok('timeReport', { from: '2026-11-01', to: '2026-11-30', groups: ['person'] }).rows.length, 8);
  const theirs = other.ok('approvals').timesheets[0];
  assert.match(m('decideTimesheet', { userId: theirs.userId, decision: 'Approved', ids: theirs.entries.map((e) => e.id) }).error, /cannot decide/);
  assert.match(m('decideTimesheet', { userId: 'EMP003', decision: 'Approved', ids: ['x'] }).error, /cannot decide/);
  assert.ok(m.ok('masters').departments.every((d) => d.name === 'Statutory Audit'));
  assert.match(m('saveHead', { deptId: 'D04', name: 'X' }).error, /own department/);
});

/* ---------- Everyday work ---------- */

test('timesheet: entry rules, submission, return and approval', () => {
  const a = app(), staff = a.login('EMP013'), m = a.login('EMP003');
  a.s.withLock_(() => {});
  const w = staff.ok('timesheet'), job = w.jobs[0].id, day = '2026-12-16';
  const add = (from, to, more = {}) => staff('saveEntry', { date: day, from, to, workId: job, ...more });
  assert.match(add('10:00', '23:00').error, /future/);
  assert.match(staff('saveEntry', { date: '2026-12-17', from: '10:00', to: '11:00', workId: job }).error, /future/);
  assert.match(staff('saveEntry', { date: '2026-12-12', from: '10:00', to: '11:00', workId: job }).error, /check-in/);
  assert.match(add('10:00', '12:00', { workId: 'W0001' }).error, /assigned to you/);
  const attended = w.days.find((d) => d.date === day).attendance;
  assert.ok(attended > 8);
  add('10:00', '14:00');
  assert.match(add('13:00', '15:00').error, /overlaps/);
  assert.equal(add('14:00', '19:59').code, 'REASON');
  assert.ok(add('14:00', '19:59', { reason: 'Call with client after check-out' }).ok);
  assert.match(staff('saveEntry', { date: day, from: '09:00', to: '10:00', headId: 'H006', reason: 'x' }).error, /Others/);
  const today = staff.ok('timesheet').days.find((d) => d.date === day);
  assert.deepEqual([today.hours, today.overtime], [9.98, 1.48]);
  staff.ok('submitWeek', { week: day });
  assert.match(staff('deleteEntry', { id: today.entries[0].id }).error, /submitted/);
  const mine = () => m.ok('approvals').timesheets.filter((t) => t.userId === 'EMP013' && t.week === '2026-12-14')[0];
  const ids = mine().entries.map((e) => e.id);
  assert.match(m('decideTimesheet', { userId: 'EMP013', decision: 'Returned', ids }).error, /corrected/);
  m.ok('decideTimesheet', { userId: 'EMP013', decision: 'Returned', note: 'Check the times', ids });
  staff.ok('submitWeek', { week: day });
  assert.match(m('decideTimesheet', { userId: 'EMP013', decision: 'Approved', ids: ids.slice(1).concat('gone') }).error, /changed/);
  const before = staff.ok('myPay').current.Overtime;
  m.ok('decideTimesheet', { userId: 'EMP013', decision: 'Approved', ids });
  assert.equal(mine(), undefined);
  assert.ok(staff.ok('myPay').current.Overtime - before >= Math.round(40000 / 187 * 1.48 * 2) - 5);
  assert.equal(a.s.read_('Timesheet').filter((e) => e.UserID === 'EMP014' && e.DecidedAt.startsWith('2026-12-16')).length, 0, 'nobody else\'s rows change');
});

test('time past midnight belongs to the day it began', () => {
  const a = app('2026-12-17T09:00:00+05:30'), staff = a.login('EMP013');
  const job = staff.ok('timesheet').jobs[0].id;
  staff.ok('saveEntry', { date: '2026-12-16', from: '22:00', to: '01:00', workId: job, reason: 'Filing deadline' });
  assert.equal(staff.ok('timesheet').days.find((d) => d.date === '2026-12-16').entries.at(-1).to, '2026-12-17 01:00:00');
});

test('a third weekend day needs the manager and then the admin', () => {
  const a = app('2026-12-05T10:00:00+05:30');
  const id = 'EMP020', work = (day) => { a.go(day + 'T10:00:00'); const c = a.login(id); const r = c('checkIn', { place: 'Head Office' }); if (r.ok) { a.go(day + 'T15:00:00'); a.login(id).ok('checkOut'); } return r; };
  const had = a.s.read_('Attendance').filter((r) => r.UserID === id && r.Date.startsWith('2026-12') && a.s.isOff_(r.Date)).length;
  assert.equal(had, 0);
  assert.ok(work('2026-12-05').ok); assert.ok(work('2026-12-12').ok);
  assert.match(work('2026-12-13').error, /approval/);
  a.go('2026-12-14T10:00:00');
  const staff = a.login(id), boss = a.s.read_('Users').find((u) => u.UserID === id).ManagerID;
  staff.ok('requestWeekend', { date: '2026-12-19', reason: 'Deadline' });
  assert.match(staff('requestWeekend', { date: '2026-12-21', reason: 'x' }).error, /working day/);
  const req = staff.ok('myAttendance').weekend.requests[0];
  const admin = a.login('EMP001');
  assert.match(admin('decideWeekend', { id: req.id, decision: 'Approved' }).error, /cannot decide/, 'the manager comes first');
  assert.match(a.login(boss === 'EMP003' ? 'EMP004' : 'EMP003')('decideWeekend', { id: req.id, decision: 'Approved' }).error, /cannot decide/);
  assert.equal(a.login(boss).ok('decideWeekend', { id: req.id, decision: 'Approved' }).status, 'Pending admin');
  a.go('2026-12-19T10:00:00');
  assert.match(a.login(id)('checkIn', { place: 'Head Office' }).error, /approval/);
  a.login('EMP001').ok('decideWeekend', { id: req.id, decision: 'Approved' });
  a.login(id).ok('checkIn', { place: 'Head Office' });
});

test('work: assign, transfer, accept, return', () => {
  const a = app(), audit = a.login('EMP003'), gst = a.login('EMP006'), staff = a.login('EMP030');
  assert.equal(a.s.read_('Users').find((u) => u.UserID === 'EMP030').ManagerID, 'EMP006');
  const data = audit.ok('work');
  assert.deepEqual(Object.keys(data.heads), ['D01'], 'a manager gets only their own dropdown');
  assert.match(audit('saveWork', { clientId: 'C001', year: '2026-27', headId: data.heads.D01[0].id, assigneeId: 'EMP030' }).error, /who will do/);
  assert.match(audit('saveWork', { clientId: 'C001', year: '2026-27', headId: data.heads.D01.at(-1).id, assigneeId: 'EMP009' }).error, /Others/);
  assert.match(audit('saveHead', { deptId: 'D01', name: 'bank-audit' }).error, /already exists/);
  const head = audit.ok('saveHead', { deptId: 'D01', name: 'Trust Audit' });
  audit.ok('saveWork', { clientId: 'C001', year: '2026-27', headId: head.id, assigneeId: 'EMP009', budget: 20 });
  audit.ok('transferWork', { clientId: 'C002', year: '2025-26', description: 'Reconcile input credit', deptId: 'D04' });
  const find = (c) => c.ok('work').rows.find((w) => w.description === 'Reconcile input credit');
  const id = find(gst).id;
  assert.ok(find(gst).incoming);
  assert.match(audit('answerTransfer', { id, accept: true }).error, /not waiting/);
  assert.match(gst('answerTransfer', { id }).error, /reason/);
  gst.ok('answerTransfer', { id, note: 'Need the client login' });
  assert.equal(find(audit).status, 'Transfer returned');
  audit.ok('transferWork', { id, deptId: 'D04', note: 'Login sent' });
  gst.ok('answerTransfer', { id, accept: true });
  const g = gst.ok('work');
  gst.ok('saveWork', { id, clientId: 'C002', year: '2025-26', description: 'Reconcile input credit', headId: g.heads.D04[0].id, assigneeId: 'EMP030' });
  assert.equal(find(staff).status, 'Assigned');
  assert.equal(find(audit).status, 'Assigned', 'the first manager can follow it');
  assert.match(audit('setWorkStatus', { id, status: 'Cancelled' }).error, /not found/);
  staff.ok('setWorkStatus', { id, status: 'Completed' });
});

test('masters: merged and renamed heads keep old records readable', () => {
  const a = app(), admin = a.login('EMP001'), range = { from: '2026-11-01', to: '2026-11-30', groups: ['head'], filters: { dept: 'D01' } };
  const heads = admin.ok('masters').departments.find((d) => d.id === 'D01').heads, id = (n) => heads.find((h) => h.name === n).id;
  const hours = (n) => (admin.ok('timeReport', range).rows.find((r) => r.names[0] === n) || { hours: 0 }).hours;
  const total = hours('Vouching') + hours('Planning');
  admin.ok('mergeHead', { id: id('Planning'), intoId: id('Vouching') });
  assert.ok(Math.abs(hours('Vouching') - total) < 0.02); assert.equal(hours('Planning'), 0);
  admin.ok('saveDepartment', { id: 'D01', name: 'Audit and Assurance', status: 'Active' });
  assert.equal(a.login('EMP003').profile.user.team, 'Audit and Assurance');
  assert.equal(a.login('EMP003').ok('work').heads.D01.length, 5);
  assert.match(admin('saveDepartment', { id: 'D01', name: 'Audit and Assurance', status: 'Closed' }).error, /people/);
  assert.match(admin('saveClient', { name: 'coral bay exports.' }).error, /already exists/);
  assert.match(admin('saveYear', { year: '2027-29' }).error, /2027-28/);
});

test('a salary change shows only to that employee, once, and leaves old months alone', () => {
  const a = app(), admin = a.login('EMP001');
  assert.match(admin('saveSalary', { id: 'EMP009', monthly: 48000, from: '2026-11-01', reason: 'x' }).error, /closed/);
  assert.match(admin('saveSalary', { id: 'EMP009', monthly: 48000, from: '2026-12-01' }).error, /reason/);
  const before = a.login('EMP009').ok('myPay').slips;
  admin.ok('saveSalary', { id: 'EMP009', monthly: 48000, from: '2026-12-01', reason: 'Annual increment' });
  assert.equal(a.login('EMP010').profile.salaryNotice, null);
  assert.equal(a.login('EMP003').profile.salaryNotice, null);
  const staff = a.login('EMP009');
  assert.deepEqual(staff.profile.salaryNotice, { from: '2026-12-01', monthly: 48000, previous: 40000, reason: 'Annual increment' });
  staff.ok('seenSalary');
  assert.equal(a.login('EMP009').profile.salaryNotice, null);
  assert.deepEqual(staff.ok('myPay').slips, before);
  assert.equal(staff.ok('myPay').current.fixed, 48000);
});

test('locking payroll: order, checks, slips, late approvals and late unpaid leave', () => {
  const a = app('2026-12-30T12:00:00+05:30');
  let admin = a.login('EMP001');
  const net = (p) => p.slips.reduce((t, x) => t + x.Net, 0);
  assert.match(admin('lockPayroll', { month: '2026-12', net: 0 }).error, /last working day/);
  assert.match(admin('lockPayroll', { month: '2027-01', net: 0 }).error, /open month/);
  a.go('2026-12-31T19:00:00'); admin = a.login('EMP001');
  admin.ok('saveAdjustment', { month: '2026-12', userId: 'EMP009', type: 'Bonus', amount: 5000, note: 'Diwali' });
  assert.match(admin('saveAdjustment', { month: '2026-11', userId: 'EMP009', type: 'Bonus', amount: 5000, note: 'x' }).error, /open month/);
  const absent = admin.ok('payroll').absent[0];
  const had = admin.ok('payroll').slips.find((x) => x.UserID === absent.userId).UnpaidLeave;
  admin.ok('markUnpaid', { userId: absent.userId, date: absent.date });
  assert.ok(admin.ok('payroll').slips.find((x) => x.UserID === absent.userId).UnpaidLeave > had);
  const p = admin.ok('payroll');
  assert.ok(p.canLock && p.warnings.length);
  assert.match(admin('lockPayroll', { month: '2026-12', net: net(p) + 1 }).error, /changed/);
  admin.ok('lockPayroll', { month: '2026-12', net: net(p) });
  const locked = admin.ok('payroll', { month: '2026-12' });
  assert.ok(locked.locked && net(locked) === net(p));
  assert.equal(a.login('EMP009').ok('myPay').slips[0].Bonus, 5000);
  assert.ok(a.s.read_('Timesheet').filter((e) => e.Date.startsWith('2026-12') && e.Status === 'Approved').every((e) => e.PaidIn === '2026-12'));
  // Settings changed later leave the locked month alone.
  const report = () => admin.ok('timeReport', { from: '2026-12-01', to: '2026-12-30', groups: ['month'] }).total.cost;
  const cost = report(), s = admin.ok('settings'), split = (k) => s[k].split('|');
  admin.ok('saveSettings', { ...s, Places: split('Places'), Holidays: split('Holidays'), PTSlabs: split('PTSlabs'), TaxSlabs: split('TaxSlabs'), OvertimeStaff: 3 });
  assert.equal(report(), cost);
  // Approving the rest of December in January pays it as arrears.
  a.go('2027-01-04T10:00:00'); admin = a.login('EMP001');
  assert.equal(net(admin.ok('payroll')), admin.ok('payroll').slips.reduce((t, x) => t + x.Net, 0));
  assert.equal(admin.ok('payroll').month, '2027-01');
  assert.ok(admin.ok('payroll').slips.every((x) => x.Arrears === 0));
  for (const t of admin.ok('approvals').timesheets) admin.ok('decideTimesheet', { userId: t.userId, decision: 'Approved', ids: t.entries.map((e) => e.id) });
  assert.ok(admin.ok('payroll').slips.some((x) => x.Arrears > 0));
  // Unpaid leave applied late, for December, is recovered in January.
  const staff = a.login('EMP012'), free = ['2026-12-28', '2026-12-29', '2026-12-30'].find((d) => !a.s.read_('Attendance').some((r) => r.UserID === 'EMP012' && r.Date === d));
  if (free) {
    staff.ok('applyLeave', { type: 'Unpaid Leave', from: free, to: free, reason: 'Travel' });
    admin.ok('decideLeave', { id: staff.ok('myLeave').requests[0].id, decision: 'Approved' });
    assert.equal(admin.ok('payroll').slips.find((x) => x.UserID === 'EMP012').UnpaidLeave, Math.round(40000 / 22));
  }
});

test('leave skips weekends and holidays, and nobody approves their own', () => {
  const a = app(), staff = a.login('EMP013');
  assert.equal(staff.ok('applyLeave', { type: 'Casual Leave', from: '2026-12-24', to: '2026-12-28', reason: 'Trip' }).days, 2);   // Christmas and the weekend are off
  assert.match(staff('applyLeave', { type: 'Casual Leave', from: '2027-01-09', to: '2027-01-10', reason: 'x' }).error, /weekends or holidays/);
  const m = a.login('EMP004'), own = m.ok('myLeave').requests.find((r) => r.status === 'Pending');
  assert.match(m('decideLeave', { id: own.id, decision: 'Approved' }).error, /cannot decide/);
});

test('settings are checked before they are saved', () => {
  const a = app(), admin = a.login('EMP001'), s = admin.ok('settings');
  const base = { ...s, Places: ['Office'], Holidays: ['2027-01-26 Republic Day'], PTSlabs: ['21000 : 0', 'above : 1250'], TaxSlabs: ['400000 : 0', 'above : 30'] };
  assert.match(admin('saveSettings', { ...base, PTSlabs: ['21000 : 0', '15000 : 5', 'above : 9'] }).error, /rise/);
  assert.match(admin('saveSettings', { ...base, TaxSlabs: ['400000 : 0', '900000 : 5'] }).error, /above/);
  assert.match(admin('saveSettings', { ...base, BasicPercent: 90 }).error, /100/);
  assert.match(admin('saveSettings', { ...base, Holidays: ['26 January'] }).error, /holiday date/);
  assert.match(admin('saveSettings', { ...base, PFRate: '' }).error, /PF rate/);
  assert.equal(admin.ok('saveSettings', base).places[0], 'Office');
  assert.equal(admin.ok('settings').PayrollStart, '2026-10');
});

test('login: lockout, sign out, deactivation, and typed formulas stay text', () => {
  const a = app();
  for (let i = 0; i < 5; i++) assert.throws(() => a.login('EMP010', 'bad'), /Wrong/);
  assert.throws(() => a.login('EMP010'), /Too many/);
  const staff = a.login('emp011'), admin = a.login('EMP001');
  admin.ok('saveUser', { ...admin.ok('users').users.find((x) => x.id === 'EMP011'), status: 'Inactive' });
  assert.equal(staff('me').code, 'LOGIN');
  admin.ok('saveClient', { name: '=IMPORTXML("x")' });
  assert.ok(admin.ok('masters').clients.some((c) => c.name === '=IMPORTXML("x")'));
  assert.ok(!JSON.stringify(a.g.sheets).includes('FORMULA RAN'));
});

test('starting with a real firm: clean, and a full first month works', () => {
  const a = app('2027-02-01T10:00:00+05:30');
  const password = a.s.withLock_(() => a.s.startFresh_('Asha'));
  let admin = a.login('EMP001', password);
  assert.equal(admin('users').code, 'PASSWORD');
  admin.ok('changePassword', { current: password, next: 'a-long-password' });
  assert.equal(admin.ok('users').users.length, 1);
  assert.match(admin('resetDemo', { confirm: 'RESET' }).error, /no sample data/);
  const boss = { name: 'Bala', role: 'Manager', team: 'GST', designation: 'Manager', joinDate: '2027-02-01' };
  assert.match(admin('saveUser', boss).error, /salary/);
  const m = admin.ok('saveUser', { ...boss, salary: 80000 });
  const s = admin.ok('saveUser', { name: 'Chitra', role: 'Staff', managerId: m.id, designation: 'Assistant', joinDate: '2027-02-01', salary: 40000 });
  admin.ok('saveClient', { name: 'First Client' });
  let staff = a.login(s.id, s.temporaryPassword);
  staff.ok('changePassword', { current: s.temporaryPassword, next: 'another-password' });
  staff.ok('checkIn', { place: 'Head Office' });
  assert.equal(admin.ok('payroll').slips.length, 2);
  a.go('2027-02-26T19:00:00'); admin = a.login('EMP001', 'a-long-password');
  const p = admin.ok('payroll');
  admin.ok('lockPayroll', { month: '2027-02', net: p.slips.reduce((t, x) => t + x.Net, 0) });
  assert.equal(admin.ok('payroll', { month: '2027-02' }).slips.length, 2);
});

test('password scrambling matches the standard algorithms', () => {
  for (const x of ['', 'abc', 'é₹', 'x'.repeat(64), 'x'.repeat(200)]) {
    assert.equal(world.s.sha256Hex_(x), nodeCrypto.createHash('sha256').update(x).digest('hex'));
    assert.equal(world.s.pbkdf2_(x, 'salt', 500), nodeCrypto.pbkdf2Sync(x, 'salt', 500, 32, 'sha256').toString('hex'));
  }
});

test('nothing private can be called from a browser', () => {
  const open = [...code.matchAll(/^(?:function\s+(\w+)|var\s+(\w+)\s*=\s*function)/gm)].map((m) => m[1] || m[2]).filter((x) => !x.endsWith('_'));
  assert.deepEqual(open.sort(), ['api', 'doGet', 'newDemoPassword', 'onOpen', 'setUpTimesheetApp', 'startWithMyFirm']);
  for (const f of ['setUpTimesheetApp', 'newDemoPassword', 'startWithMyFirm']) assert.throws(() => world.s[f](), /getUi/);
  assert.ok(!page.includes('//'), 'Index.html must not contain two slashes in a row');
});
