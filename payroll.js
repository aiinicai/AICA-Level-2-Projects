'use strict';
const { db, getSettings } = require('./db');
const E = require('./engine');

const monthEnd = (m) => `${m}-${String(E.daysInMonth(m)).padStart(2, '0')}`;
const todayIST = () => E.localDate(new Date().toISOString());

function structureFor(empId, month) {
  return db.prepare('SELECT * FROM salary_structures WHERE employee_id=? AND effective_from<=? ORDER BY effective_from DESC, id DESC LIMIT 1').get(empId, monthEnd(month)) || null;
}

function computeEmployee(emp, month, ctx) {
  const settings = ctx.settings;
  const logs = db.prepare('SELECT type,server_time FROM attendance_logs WHERE employee_id=? AND local_date>=? AND local_date<=? ORDER BY server_time')
    .all(emp.id, `${month}-01`, monthEnd(month));
  const adjustments = {};
  for (const a of db.prepare('SELECT date,hours FROM attendance_adjustments WHERE employee_id=? AND date LIKE ? ORDER BY id').all(emp.id, `${month}-%`)) adjustments[a.date] = a.hours;
  const leaveDays = {};
  for (const l of db.prepare('SELECT date,paid FROM leave_days WHERE employee_id=? AND date LIKE ?').all(emp.id, `${month}-%`)) leaveDays[l.date] = l.paid;
  const extras = db.prepare('SELECT type,label,amount FROM monthly_extras WHERE employee_id=? AND month=?').all(emp.id, month);
  let dayApprovals, otApproval;
  if (settings.require_day_approval) {
    dayApprovals = {};
    for (const a of db.prepare('SELECT date,status FROM attendance_approvals WHERE employee_id=? AND date LIKE ?').all(emp.id, `${month}-%`)) dayApprovals[a.date] = a.status;
  }
  if (settings.ot_approval_required) otApproval = db.prepare('SELECT status,hours,note FROM ot_approvals WHERE employee_id=? AND month=?').get(emp.id, month) || null;
  const today = todayIST();
  const asOf = monthEnd(month) < today ? monthEnd(month) : (today < `${month}-01` ? `${month}-00` : today);
  const r = E.computeMonth({
    month, settings, holidays: ctx.holidays, workingDays: ctx.workingDays, logs, adjustments, leaveDays,
    structure: structureFor(emp.id, month), emp, extras, asOf, dayApprovals, otApproval,
  });
  r.extras = extras;
  r.isPreview = asOf < monthEnd(month);
  return { employee: { id: emp.id, emp_code: emp.emp_code, name: emp.name, uan: emp.uan, designation: emp.designation, doj: emp.doj }, ...r };
}

function context(month) {
  const settings = getSettings();
  const holidays = db.prepare('SELECT date,name,paid FROM holidays WHERE date LIKE ?').all(`${month}-%`);
  const wdRow = db.prepare('SELECT days FROM working_days WHERE month=?').get(month);
  return { settings, holidays, workingDays: wdRow ? wdRow.days : null };
}

function activeEmployees(month) {
  return db.prepare(`SELECT e.* FROM employees e JOIN users u ON u.id=e.user_id
    WHERE u.status IN ('active','disabled') AND u.role='employee' AND (e.doj IS NULL OR e.doj<=?) ORDER BY e.emp_code, e.name`).all(monthEnd(month));
}

function getRun(month) { return db.prepare('SELECT * FROM payroll_runs WHERE month=?').get(month); }

// Finalized months come from the immutable snapshot; open months are computed live.
function computeAll(month) {
  const run = getRun(month);
  if (run) {
    const items = db.prepare('SELECT data FROM payroll_items WHERE month=? ORDER BY emp_code').all(month).map((r) => JSON.parse(r.data));
    return { month, finalized: true, finalizedAt: run.finalized_at, settings: JSON.parse(run.settings_snapshot), items };
  }
  const ctx = context(month);
  const items = [];
  for (const emp of activeEmployees(month)) {
    const u = db.prepare('SELECT status FROM users WHERE id=?').get(emp.user_id);
    if (u.status === 'disabled' && !db.prepare('SELECT 1 FROM attendance_logs WHERE employee_id=? AND local_date LIKE ? LIMIT 1').get(emp.id, `${month}-%`)) continue;
    items.push(computeEmployee(emp, month, ctx));
  }
  return { month, finalized: false, settings: ctx.settings, items };
}

function computeOne(empId, month) {
  const run = getRun(month);
  if (run) {
    const row = db.prepare('SELECT data FROM payroll_items WHERE month=? AND employee_id=?').get(month, empId);
    return row ? { finalized: true, settings: JSON.parse(run.settings_snapshot), item: JSON.parse(row.data) } : null;
  }
  const emp = db.prepare('SELECT * FROM employees WHERE id=?').get(empId);
  if (!emp) return null;
  const ctx = context(month);
  return { finalized: false, settings: ctx.settings, item: computeEmployee(emp, month, ctx) };
}

function finalize(month, userId) {
  const bad = (m) => Object.assign(new Error(m), { status: 409 });
  if (getRun(month)) throw bad('Month already finalized');
  if (monthEnd(month) >= todayIST()) throw bad('Month has not ended yet; finalize after the last day of the month');
  const data = computeAll(month);
  const pd = data.items.reduce((a, i) => a + i.pendingDays, 0); const po = data.items.filter((i) => i.otStatus === 'pending').length;
  if (pd || po) throw bad(`Cannot finalize: ${pd} attendance day(s) and ${po} overtime request(s) are still awaiting your approval.`);
  const tx = db.transaction(() => {
    db.prepare('INSERT INTO payroll_runs(month,finalized_at,finalized_by,settings_snapshot) VALUES(?,?,?,?)').run(month, new Date().toISOString(), userId, JSON.stringify(data.settings));
    const ins = db.prepare('INSERT INTO payroll_items(month,employee_id,emp_code,name,uan,data) VALUES(?,?,?,?,?,?)');
    for (const it of data.items) ins.run(month, it.employee.id, it.employee.emp_code, it.employee.name, it.employee.uan, JSON.stringify(it));
  });
  tx();
  return data.items.length;
}

function leaveBalance(empId, onDate, settings) {
  const s = settings || getSettings();
  const emp = db.prepare('SELECT leave_opening FROM employees WHERE id=?').get(empId);
  const { from, to } = E.leaveYearRange(onDate, s.leave_year_start_month);
  const used = db.prepare('SELECT COUNT(*) c FROM leave_days WHERE employee_id=? AND paid=1 AND date>=? AND date<=?').get(empId, from, to).c;
  const unpaid = db.prepare('SELECT COUNT(*) c FROM leave_days WHERE employee_id=? AND paid=0 AND date>=? AND date<=?').get(empId, from, to).c;
  const entitled = s.paid_leave_per_year + (emp ? emp.leave_opening || 0 : 0);
  return { entitled, used, unpaidTaken: unpaid, balance: entitled - used, from, to };
}

module.exports = { computeAll, computeOne, finalize, getRun, leaveBalance, monthEnd, todayIST, structureFor, context };
