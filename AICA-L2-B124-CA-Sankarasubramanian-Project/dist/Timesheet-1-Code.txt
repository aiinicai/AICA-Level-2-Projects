/**
 * Timesheet, Leave and Payroll: server code (Google Apps Script).
 *
 * The database is the Google Sheet this script is attached to. Nobody using the
 * app touches the Sheet: every request passes through api(), which checks the
 * login, the role and the team before it reads or writes anything.
 *
 * SECURITY RULE: a browser can call any top-level function whose name does not
 * end in an underscore. Only api, doGet, onOpen and the menu functions may be
 * named without one, and the menu functions work only from inside the Sheet.
 *
 * SALARY RULE: salary and cost leave the server only for an admin, or for the
 * employee they belong to. Managers get hours, never amounts.
 *
 * @OnlyCurrentDoc
 */

var TABLES = {
  Users: ['UserID', 'Name', 'Role', 'Team', 'ManagerID', 'Designation', 'Status', 'JoinDate', 'ExitDate', 'PasswordHash', 'MustChange'],
  Clients: ['ID', 'Name', 'Type', 'GSTIN', 'Contact', 'Phone', 'Status'],
  Departments: ['ID', 'Name', 'Kind', 'Status'],
  'Work Heads': ['ID', 'DeptID', 'Name', 'Status', 'MergedInto', 'CreatedBy'],
  'Financial Years': ['Year', 'Status'],
  Work: ['ID', 'ClientID', 'DeptID', 'HeadID', 'Description', 'Year', 'AssigneeID', 'ManagerID', 'FromManagerID', 'FromDeptID', 'BudgetHours', 'DueDate', 'Status', 'Note', 'CreatedAt', 'CompletedAt'],
  Timesheet: ['ID', 'UserID', 'Date', 'From', 'To', 'Hours', 'WorkID', 'ClientID', 'DeptID', 'HeadID', 'Year', 'Role', 'Note', 'Reason', 'Status', 'SubmittedAt', 'DecidedBy', 'DecidedAt', 'DecisionNote', 'PaidIn'],
  Attendance: ['ID', 'UserID', 'Date', 'CheckIn', 'CheckOut', 'Place', 'Task'],
  Leave: ['ID', 'UserID', 'Type', 'From', 'To', 'Days', 'Reason', 'Status', 'SubmittedAt', 'DecidedBy', 'DecidedAt', 'Note'],
  'Weekend Requests': ['ID', 'UserID', 'Date', 'Reason', 'Status', 'SubmittedAt', 'ManagerBy', 'ManagerAt', 'AdminBy', 'AdminAt', 'Note'],
  Salaries: ['ID', 'UserID', 'EffectiveFrom', 'Monthly', 'Reason', 'SetBy', 'SetAt', 'SeenAt'],
  'Pay Details': ['UserID', 'PF', 'ESI', 'PT', 'PAN', 'UAN', 'Bank', 'PriorYear', 'PriorIncome', 'PriorTDS'],
  Adjustments: ['ID', 'UserID', 'Month', 'Type', 'Amount', 'Note', 'AddedBy', 'AddedAt'],
  'Payroll Months': ['Month', 'LockedBy', 'LockedAt', 'Rules'],
  'Salary Slips': ['Month', 'UserID', 'Name', 'Designation', 'Team', 'Salary', 'WorkingDays', 'PaidDays', 'UnpaidDays', 'Basic', 'HRA', 'Special', 'Overtime', 'OvertimeHours', 'Weekend', 'WeekendHours', 'Arrears', 'Bonus', 'Gross', 'PF', 'ESI', 'PT', 'TDS', 'UnpaidLeave', 'Recovery', 'Deductions', 'Net', 'PFWages', 'ESIWages', 'EmployerPF', 'EmployerPFOther', 'EmployerESI', 'YearIncome', 'YearTax'],
  'Saved Reports': ['ID', 'UserID', 'Name', 'Setup'],
  Settings: ['Key', 'Value'],
  'Audit Log': ['Time', 'UserID', 'Name', 'Action', 'Target', 'Details']
};
var LEAVE_TYPES = ['Casual Leave', 'Sick Leave', 'Earned Leave', 'Unpaid Leave', 'Other'];
var UNPAID = 'Unpaid Leave';
var OTHERS = 'Others';
var INTERNAL_DEPT = 'D00';
var ADJUSTMENTS = { Bonus: 1, Arrears: 1, 'Advance or loan recovery': -1, 'Late unpaid leave': -1 };
var DEFAULT_SETTINGS = {
  FirmName: 'Sample Audit Firm',
  FirmAddress: 'Chennai',
  OfficeStart: '10:00',
  OfficeEnd: '18:30',
  GraceMinutes: '15',
  StandardHours: '8.5',
  Places: 'Head Office|Client Office|Department Visit|Work From Home',
  Holidays: '',                 // 2026-01-26 Republic Day|...
  PayrollStart: '',             // first month this app pays, such as 2026-10
  MonthDays: '22',              // hourly rate = salary / (MonthDays x StandardHours)
  OvertimeAfter: '30',          // minutes past the standard hours before overtime counts
  OvertimeStaff: '2',
  OvertimeManager: '1.5',
  WeekendRate: '2',
  WeekendLimit: '2',
  BasicPercent: '50',
  HraPercent: '20',
  PFRate: '12',
  PFCeiling: '25000',
  PFOtherRate: '1',             // employer: 0.5% insurance (EDLI) and 0.5% administration
  ESIRate: '0.75',
  ESIEmployerRate: '3.25',
  ESICeiling: '21000',
  PTSlabs: '21000:0|30000:180|45000:425|60000:930|75000:1025|above:1250',   // half-yearly income : tax, Chennai
  TaxSlabs: '400000:0|800000:5|1200000:10|1600000:15|2000000:20|2400000:25|above:30',
  StandardDeduction: '75000',
  RebateLimit: '1200000',
  CessPercent: '4'
};
var IST_OFFSET_MS = 330 * 60000;
var DAY_MS = 86400000;
var OPEN_HOURS = 16;           // after this, an open check-in counts as a missed check-out
var SESSION_SECONDS = 7200;    // signed out after two hours without use
var MAX_FAILED_LOGINS = 5;
var LOCKOUT_SECONDS = 600;
var HASH_ROUNDS = 100000;
var MAX_REPORT_DAYS = 366;
var MAX_BACKDATE_DAYS = 60;    // how far back a timesheet entry may go
var ATTENDANCE_SLACK = 15;     // minutes a day's timesheet may pass attendance without a reason

/* ---------- Entry points ---------- */

function doGet() {
  return HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('Timesheet and Payroll')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Timesheet App')
    .addItem('Set up / restore sample data', 'setUpTimesheetApp')
    .addItem('Create a new demo password', 'newDemoPassword')
    .addSeparator()
    .addItem('Remove sample data and start with my firm', 'startWithMyFirm')
    .addToUi();
}

/** Menu item. getUi() fails outside the Sheet, so a web visitor cannot run this. */
function setUpTimesheetApp() {
  var ui = SpreadsheetApp.getUi();
  var answer = ui.alert('Set up the app',
    'This fills the Sheet with 50 fictional employees, clients and sample records. Everything already in this Sheet will be replaced. Continue?',
    ui.ButtonSet.YES_NO);
  if (answer !== ui.Button.YES) return;
  var password = withLock_(function () { return setUp_('Sheet owner'); });
  ui.alert('Setup complete', passwordMessage_(password), ui.ButtonSet.OK);
}

/** Menu item. Clears the sample data and leaves one admin, ready for real use. */
function startWithMyFirm() {
  var ui = SpreadsheetApp.getUi();
  var reply = ui.prompt('Start with my firm',
    'This removes ALL people, clients, work, timesheets, salaries and slips in this Sheet, and cannot be undone. Departments, work heads and settings stay.\n\nTo continue, type the name of the first admin:', ui.ButtonSet.OK_CANCEL);
  var name = text_(reply.getResponseText(), 80);
  if (reply.getSelectedButton() !== ui.Button.OK || !name) return;
  var password = withLock_(function () { return startFresh_(name); });
  ui.alert('Ready', 'Sign in as EMP001 with this temporary password:\n\n' + password + '\n\nYou will be asked to choose your own.', ui.ButtonSet.OK);
}

/** Menu item. Gives every sample employee a new shared password. */
function newDemoPassword() {
  var ui = SpreadsheetApp.getUi();
  if (!demoHash_()) { ui.alert('There is no sample data in this Sheet.'); return; }
  if (ui.alert('New demo password', 'All 50 sample employees will get a new password. Continue?', ui.ButtonSet.YES_NO) !== ui.Button.YES) return;
  var password = withLock_(function () {
    var fresh = createDemoPassword_();
    var hash = demoHash_();
    var demoIds = index_(demoUsers_(today_(), hash), 'UserID');
    var changed = read_('Users').filter(function (u) { return demoIds[u.UserID]; });
    changed.forEach(function (u) { u.PasswordHash = hash; u.MustChange = ''; clearFailedLogins_(u.UserID); });
    updateMany_('Users', changed);
    audit_({ UserID: '', Name: 'Sheet owner' }, 'Demo password changed', '', '');
    return fresh;
  });
  ui.alert('New demo password', passwordMessage_(password), ui.ButtonSet.OK);
}

function passwordMessage_(password) {
  return 'Demo password for all 50 sample employees:\n\n' + password +
    '\n\nPlease note it now. It is not stored anywhere in readable form.' +
    '\n\nAdmin: EMP001    Manager: EMP003    Staff: EMP009';
}

/** The only function the app's pages call. Always returns JSON text. */
function api(token, action, data) {
  TABLE_CACHE_ = {};
  try {
    var route = Object.prototype.hasOwnProperty.call(ROUTES_, action) ? ROUTES_[action] : null;
    if (!route) fail_('Unknown request.');
    data = data && typeof data === 'object' ? data : {};
    var run = function () {
      var user = null;
      if (route.roles) {
        user = sessionUser_(token);
        if (user.MustChange === 'Y' && !route.beforePasswordChange) fail_('Please change your password first.', 'PASSWORD');
        if (route.roles.indexOf(user.Role) < 0) {
          var note = function () { audit_(user, 'Access refused', action, ''); };
          if (route.writes) note(); else withLock_(note);   // a write already holds the lock
          fail_('You do not have access to this.');
        }
      }
      return route.run(data, user, token);
    };
    return JSON.stringify({ ok: true, data: route.writes ? withLock_(run) : run() });
  } catch (e) {
    if (e && e.friendly) return JSON.stringify({ ok: false, error: e.friendly, code: e.code || '' });
    console.error(e && e.stack ? e.stack : e);
    return JSON.stringify({ ok: false, error: 'Something went wrong. Please try again.', code: '' });
  }
}

var ALL_ = ['Staff', 'Manager', 'Admin'];
var LEADS_ = ['Manager', 'Admin'];
var ADMIN_ = ['Admin'];
var ROUTES_ = {
  login: { run: login_ },
  logout: { roles: ALL_, run: logout_, beforePasswordChange: true },
  me: { roles: ALL_, run: function (d, user) { return profile_(user); }, beforePasswordChange: true },
  changePassword: { roles: ALL_, run: changePassword_, writes: true, beforePasswordChange: true },
  myAttendance: { roles: ALL_, run: myAttendance_ },
  checkIn: { roles: ALL_, run: checkIn_, writes: true },
  checkOut: { roles: ALL_, run: checkOut_, writes: true },
  requestWeekend: { roles: ALL_, run: requestWeekend_, writes: true },
  cancelWeekend: { roles: ALL_, run: cancelWeekend_, writes: true },
  myLeave: { roles: ALL_, run: myLeave_ },
  applyLeave: { roles: ALL_, run: applyLeave_, writes: true },
  cancelLeave: { roles: ALL_, run: cancelLeave_, writes: true },
  timesheet: { roles: ALL_, run: timesheet_ },
  saveEntry: { roles: ALL_, run: saveEntry_, writes: true },
  deleteEntry: { roles: ALL_, run: deleteEntry_, writes: true },
  submitWeek: { roles: ALL_, run: submitWeek_, writes: true },
  work: { roles: ALL_, run: work_ },
  setWorkStatus: { roles: ALL_, run: setWorkStatus_, writes: true },
  saveWork: { roles: LEADS_, run: saveWork_, writes: true },
  transferWork: { roles: LEADS_, run: transferWork_, writes: true },
  answerTransfer: { roles: LEADS_, run: answerTransfer_, writes: true },
  myPay: { roles: ALL_, run: myPay_ },
  seenSalary: { roles: ALL_, run: seenSalary_, writes: true },
  todayStatus: { roles: LEADS_, run: todayStatus_ },
  approvals: { roles: LEADS_, run: approvals_ },
  decideLeave: { roles: LEADS_, run: decideLeave_, writes: true },
  decideWeekend: { roles: LEADS_, run: decideWeekend_, writes: true },
  decideTimesheet: { roles: LEADS_, run: decideTimesheet_, writes: true },
  report: { roles: LEADS_, run: report_ },
  exportReport: { roles: ADMIN_, run: exportReport_ },
  timeReport: { roles: LEADS_, run: timeReport_ },
  exportTimeReport: { roles: LEADS_, run: exportTimeReport_ },
  saveReport: { roles: LEADS_, run: saveReport_, writes: true },
  deleteReport: { roles: LEADS_, run: deleteReport_, writes: true },
  masters: { roles: LEADS_, run: masters_ },
  saveHead: { roles: LEADS_, run: saveHead_, writes: true },
  mergeHead: { roles: ADMIN_, run: mergeHead_, writes: true },
  saveClient: { roles: ADMIN_, run: saveClient_, writes: true },
  saveDepartment: { roles: ADMIN_, run: saveDepartment_, writes: true },
  saveYear: { roles: ADMIN_, run: saveYear_, writes: true },
  payroll: { roles: ADMIN_, run: payroll_ },
  exportPayroll: { roles: ADMIN_, run: exportPayroll_ },
  saveAdjustment: { roles: ADMIN_, run: saveAdjustment_, writes: true },
  deleteAdjustment: { roles: ADMIN_, run: deleteAdjustment_, writes: true },
  markUnpaid: { roles: ADMIN_, run: markUnpaid_, writes: true },
  lockPayroll: { roles: ADMIN_, run: lockPayroll_, writes: true },
  salary: { roles: ADMIN_, run: salary_ },
  saveSalary: { roles: ADMIN_, run: saveSalary_, writes: true },
  savePayDetails: { roles: ADMIN_, run: savePayDetails_, writes: true },
  users: { roles: ADMIN_, run: users_ },
  saveUser: { roles: ADMIN_, run: saveUser_, writes: true },
  resetPassword: { roles: ADMIN_, run: resetPassword_, writes: true },
  settings: { roles: ADMIN_, run: function () { var s = rawSettings_(); s.Demo = !!demoHash_(); return s; } },
  saveSettings: { roles: ADMIN_, run: saveSettings_, writes: true },
  auditLog: { roles: ADMIN_, run: auditLog_ },
  resetDemo: { roles: ADMIN_, run: resetDemo_, writes: true }
};

/* ---------- Login and sessions ---------- */

function login_(data) {
  var id = text_(data.userId, 20).toUpperCase();
  var password = String(data.password || '').slice(0, 200);
  if (!id || !password) fail_('Enter your user ID and password.');
  var user = find_(read_('Users'), 'UserID', id);
  var cache = CacheService.getScriptCache();
  var failKey = 'fail_' + sha256Hex_(id);
  var failures = Number(cache.get(failKey) || 0);
  if (failures >= MAX_FAILED_LOGINS) fail_('Too many wrong attempts. Please try again after 10 minutes.');
  cache.put(failKey, String(failures + 1), LOCKOUT_SECONDS);
  // Unknown IDs go through the same work, so the reply time gives nothing away.
  var valid = checkPassword_(password, user ? user.PasswordHash : 'pbkdf2$' + HASH_ROUNDS + '$none$none');
  if (!user || !valid || user.Status !== 'Active') {
    withLock_(function () { audit_(user || { UserID: '', Name: 'Unknown user ID' }, 'Login failed', '', ''); });
    fail_('Wrong user ID or password.');
  }
  cache.remove(failKey);
  var token = Utilities.getUuid() + Utilities.getUuid();
  cache.put(sessionKey_(token), JSON.stringify({ id: user.UserID, stamp: passwordStamp_(user) }), SESSION_SECONDS);
  withLock_(function () { audit_(user, 'Login', '', ''); });
  var result = profile_(user);
  result.token = token;
  return result;
}

function logout_(data, user, token) {
  CacheService.getScriptCache().remove(sessionKey_(token));
  withLock_(function () { audit_(user, 'Logout', '', ''); });
  return {};
}

/** Reads the user afresh each time, so a role change or deactivation applies at once. */
function sessionUser_(token) {
  var cache = CacheService.getScriptCache();
  var key = sessionKey_(token);
  var saved = cache.get(key);
  if (!saved) fail_('Your session has ended. Please sign in again.', 'LOGIN');
  var session = JSON.parse(saved);
  var user = find_(read_('Users'), 'UserID', session.id);
  if (!user || user.Status !== 'Active' || passwordStamp_(user) !== session.stamp) {
    cache.remove(key);
    fail_('Your session has ended. Please sign in again.', 'LOGIN');
  }
  cache.put(key, saved, SESSION_SECONDS);
  return user;
}

function sessionKey_(token) { return 'session_' + sha256Hex_(String(token || '').slice(0, 200)); }
function passwordStamp_(user) { return sha256Hex_(user.PasswordHash).slice(0, 16); }
function clearFailedLogins_(id) { CacheService.getScriptCache().remove('fail_' + sha256Hex_(id)); }

function profile_(user) {
  var s = publicSettings_();
  return {
    user: { id: user.UserID, name: user.Name, role: user.Role, team: user.Team, designation: user.Designation, mustChange: user.MustChange === 'Y' },
    now: Date.now(), today: today_(), leaveTypes: LEAVE_TYPES, settings: s, years: activeYears_(), year: yearOf_(today_()), salaryNotice: salaryNotice_(user)
  };
}

function changePassword_(data, user, token) {
  if (!checkPassword_(String(data.current || '').slice(0, 200), user.PasswordHash)) fail_('Your current password is not correct.');
  var next = String(data.next || '');
  if (next.length < 8 || next.length > 100) fail_('The new password must have 8 to 100 characters.');
  if (next === data.current) fail_('The new password must be different from the current one.');
  user.PasswordHash = hashPassword_(next);
  user.MustChange = '';
  update_('Users', user);
  CacheService.getScriptCache().put(sessionKey_(token), JSON.stringify({ id: user.UserID, stamp: passwordStamp_(user) }), SESSION_SECONDS);
  audit_(user, 'Password changed', user.UserID, '');
  return {};
}

/* ---------- Own attendance ---------- */

function myAttendance_(data, user) {
  var today = today_();
  var month = /^\d{4}-(0[1-9]|1[0-2])$/.test(data.month) ? data.month : today.slice(0, 7);
  var from = month + '-01';
  var to = monthEnd_(from);
  var mine = read_('Attendance').filter(function (r) { return r.UserID === user.UserID; });
  var leave = read_('Leave').filter(function (r) { return r.UserID === user.UserID; });
  var open = openRecord_(mine);
  return {
    month: month, today: today,
    open: open ? recordView_(open) : null,
    weekend: weekendView_(user, mine, today),
    summary: summarise_([user], mine, leave, from, to, settings_()).rows[0],
    records: mine.filter(function (r) { return r.Date >= from && r.Date <= to; }).sort(newestFirst_('CheckIn')).map(recordView_)
  };
}

function checkIn_(data, user) {
  var place = text_(data.place, 80);
  if (!place) fail_('Select or enter your place of work.');
  var mine = read_('Attendance').filter(function (r) { return r.UserID === user.UserID; });
  if (openRecord_(mine)) fail_('You are already checked in. Please check out first.');
  var now = now_();
  var block = weekendBlock_(user, mine, now.slice(0, 10));
  if (block) fail_(block);
  append_('Attendance', [{ ID: newId_('A'), UserID: user.UserID, Date: now.slice(0, 10), CheckIn: now, CheckOut: '', Place: place, Task: '' }]);
  audit_(user, 'Check-in', user.UserID, place);
  return { time: now };
}

function checkOut_(data, user) {
  var task = text_(data.task, 500) || 'As per timesheet';
  var open = openRecord_(read_('Attendance').filter(function (r) { return r.UserID === user.UserID; }));
  if (!open) fail_('No open check-in was found.');
  open.CheckOut = now_();
  open.Task = task;
  update_('Attendance', open);
  audit_(user, 'Check-out', user.UserID, 'Record ' + open.ID);
  return { time: open.CheckOut };
}

function openRecord_(records) {
  var open = records.filter(isOpen_).sort(newestFirst_('CheckIn'));
  return open[0] || null;
}
function isOpen_(r) { return !r.CheckOut && Date.now() - millis_(r.CheckIn) < OPEN_HOURS * 3600000; }
function hours_(r) { return r.CheckOut ? Math.max(0, millis_(r.CheckOut) - millis_(r.CheckIn)) / 3600000 : 0; }
function recordView_(r) {
  return {
    date: r.Date, checkIn: r.CheckIn, checkOut: r.CheckOut, place: r.Place, task: r.Task, hours: round_(hours_(r)),
    status: r.CheckOut ? 'Completed' : isOpen_(r) ? 'Inside' : 'Missed check-out'
  };
}

/* ---------- Weekend and holiday work ---------- */

/** Weekend days already worked in the month of the given date (that date left out) or month. */
function weekendDays_(records, date) {
  var seen = {};
  records.forEach(function (r) { if (r.Date.slice(0, 7) === date.slice(0, 7) && r.Date !== date && isOff_(r.Date)) seen[r.Date] = true; });
  return Object.keys(seen).sort();
}

/** The reason a check-in is refused on this date, or nothing. */
function weekendBlock_(user, records, date) {
  var limit = settings_().weekendLimit;
  if (!isOff_(date) || weekendDays_(records, date).length < limit) return '';
  var allowed = read_('Weekend Requests').some(function (r) { return r.UserID === user.UserID && r.Date === date && r.Status === 'Approved'; });
  return allowed ? '' : 'You have already worked ' + limit + ' weekend days this month. Another day needs approval first. Use Request weekend work.';
}

function weekendView_(user, records, today) {
  var names = names_();
  return {
    limit: settings_().weekendLimit, used: weekendDays_(records, today.slice(0, 7)).length,
    blocked: weekendBlock_(user, records, today),
    requests: read_('Weekend Requests').filter(function (r) { return r.UserID === user.UserID; }).sort(newestFirst_('SubmittedAt')).slice(0, 20).map(function (r) { return weekendRow_(r, names); })
  };
}
function weekendRow_(r, names) {
  return { id: r.ID, userId: r.UserID, name: names[r.UserID], date: r.Date, reason: r.Reason, status: r.Status, submittedAt: r.SubmittedAt, managerBy: names[r.ManagerBy] || '', adminBy: names[r.AdminBy] || '', note: r.Note };
}

function requestWeekend_(data, user) {
  var date = date_(data.date, 'date');
  var reason = text_(data.reason, 300);
  if (date < today_()) fail_('Choose today or a later date.');
  if (date > addDays_(today_(), 60)) fail_('Choose a date within the next 60 days.');
  if (!isOff_(date)) fail_('That date is a working day. No permission is needed.');
  if (!reason) fail_('Enter the reason.');
  if (read_('Weekend Requests').some(function (r) { return r.UserID === user.UserID && r.Date === date && ['Rejected', 'Cancelled'].indexOf(r.Status) < 0; })) fail_('You already have a request for this date.');
  var id = newId_('R');
  append_('Weekend Requests', [{ ID: id, UserID: user.UserID, Date: date, Reason: reason, Status: user.Role === 'Staff' ? 'Pending manager' : 'Pending admin', SubmittedAt: now_() }]);
  audit_(user, 'Weekend work requested', id, date);
  return {};
}

function cancelWeekend_(data, user) {
  var r = find_(read_('Weekend Requests'), 'ID', String(data.id || ''));
  if (!r || r.UserID !== user.UserID || r.Status.indexOf('Pending') !== 0) fail_('Only your own pending request can be cancelled.');
  r.Status = 'Cancelled';
  update_('Weekend Requests', r);
  audit_(user, 'Weekend request cancelled', r.ID, '');
  return {};
}

/** The manager decides first, then an admin. A manager's own request goes straight to an admin. */
function canDecideWeekend_(actor, r, applicant) {
  if (!applicant || applicant.UserID === actor.UserID) return false;
  if (r.Status === 'Pending manager') return actor.Role === 'Manager' && applicant.ManagerID === actor.UserID;
  return r.Status === 'Pending admin' && actor.Role === 'Admin';
}

function decideWeekend_(data, user) {
  if (data.decision !== 'Approved' && data.decision !== 'Rejected') fail_('Choose approve or reject.');
  var r = find_(read_('Weekend Requests'), 'ID', String(data.id || ''));
  var applicant = r ? find_(read_('Users'), 'UserID', r.UserID) : null;
  if (!r || !canDecideWeekend_(user, r, applicant)) fail_('You cannot decide this request.');
  var first = r.Status === 'Pending manager';
  if (first) { r.ManagerBy = user.UserID; r.ManagerAt = now_(); } else { r.AdminBy = user.UserID; r.AdminAt = now_(); }
  r.Status = data.decision === 'Rejected' ? 'Rejected' : first ? 'Pending admin' : 'Approved';
  if (data.note) r.Note = text_(data.note, 300);
  update_('Weekend Requests', r);
  audit_(user, 'Weekend work ' + (r.Status === 'Pending admin' ? 'approved by manager' : r.Status.toLowerCase()), r.ID, applicant.UserID + ' ' + applicant.Name + ', ' + r.Date);
  return { status: r.Status };
}

/* ---------- Leave ---------- */

function myLeave_(data, user) {
  var names = names_();
  return {
    approver: user.Role === 'Staff' && names[user.ManagerID] ? names[user.ManagerID] : 'Admin',
    requests: read_('Leave').filter(function (r) { return r.UserID === user.UserID; })
      .sort(newestFirst_('SubmittedAt')).map(function (r) { return leaveView_(r, names); })
  };
}

function applyLeave_(data, user) {
  var type = String(data.type || '');
  if (LEAVE_TYPES.indexOf(type) < 0) fail_('Select the type of leave.');
  var from = date_(data.from, 'From date');
  var to = date_(data.to, 'To date');
  var reason = text_(data.reason, 500);
  var today = today_();
  if (to < from) fail_('The To date cannot be before the From date.');
  if (from < addDays_(today, -30)) fail_('Leave can be applied for up to 30 days in the past.');
  if (to > addDays_(today, 365)) fail_('Leave can be applied for up to one year ahead.');
  if (!reason) fail_('Enter the reason for leave.');
  var days = workingDays_(from, to);
  if (!days) fail_('The selected dates are all weekends or holidays.');
  var clash = read_('Leave').some(function (r) {
    return r.UserID === user.UserID && (r.Status === 'Pending' || r.Status === 'Approved') && r.From <= to && r.To >= from;
  });
  if (clash) fail_('You already have a pending or approved request for these dates.');
  var id = newId_('L');
  append_('Leave', [{ ID: id, UserID: user.UserID, Type: type, From: from, To: to, Days: days, Reason: reason, Status: 'Pending', SubmittedAt: now_(), DecidedBy: '', DecidedAt: '', Note: '' }]);
  audit_(user, 'Leave applied', id, type + ', ' + from + ' to ' + to);
  return { days: days };
}

function cancelLeave_(data, user) {
  var request = find_(read_('Leave'), 'ID', String(data.id || ''));
  var own = !!request && request.UserID === user.UserID;
  if (!request || (!own && user.Role !== 'Admin')) fail_('Leave request not found.');
  if (request.Status === 'Approved' && user.Role === 'Admin' && !own) {
    if (request.From.slice(0, 7) <= lastLocked_()) fail_('That month\'s salary is locked, so this leave can no longer be cancelled.');
  } else if (!own || request.Status !== 'Pending') fail_('Only a pending request can be cancelled.');
  request.Status = 'Cancelled';
  request.DecidedBy = user.UserID;
  request.DecidedAt = now_();
  update_('Leave', request);
  audit_(user, 'Leave cancelled', request.ID, '');
  return {};
}

/** Managers decide for their own staff. Admins decide for anyone but themselves. */
function canDecide_(actor, applicant) {
  if (!applicant || applicant.UserID === actor.UserID) return false;
  if (actor.Role === 'Admin') return true;
  return actor.Role === 'Manager' && applicant.Role === 'Staff' && applicant.ManagerID === actor.UserID;
}

function approverName_(u, names) { return u.Role === 'Staff' && names[u.ManagerID] ? names[u.ManagerID] : 'Admin'; }

function approvals_(data, user) {
  var users = index_(read_('Users'), 'UserID');
  var names = names_();
  var visible = read_('Leave').filter(function (r) { return canDecide_(user, users[r.UserID]); }).sort(newestFirst_('SubmittedAt'));
  var locked = lastLocked_();
  var view = function (r) {
    var v = leaveView_(r, names);
    v.team = users[r.UserID].Team;
    v.approver = approverName_(users[r.UserID], names);
    v.canCancel = user.Role === 'Admin' && r.Status === 'Approved' && r.From.slice(0, 7) > locked;
    return v;
  };
  var weekend = read_('Weekend Requests').filter(function (r) { return canDecide_(user, users[r.UserID]); }).sort(newestFirst_('SubmittedAt'));
  return {
    pending: visible.filter(function (r) { return r.Status === 'Pending'; }).map(view),
    decided: visible.filter(function (r) { return r.Status !== 'Pending'; }).slice(0, 100).map(view),
    timesheets: pendingWeeks_(user, users),
    weekend: weekend.slice(0, 60).map(function (r) { var v = weekendRow_(r, names); v.team = users[r.UserID].Team; v.mine = canDecideWeekend_(user, r, users[r.UserID]); return v; })
  };
}

/** How many decisions are waiting for this person. */
function pendingCount_(user, users) {
  var weeks = {};
  read_('Timesheet').forEach(function (e) { if (e.Status === 'Submitted' && canDecide_(user, users[e.UserID])) weeks[e.UserID + monday_(e.Date)] = true; });
  return Object.keys(weeks).length +
    read_('Leave').filter(function (r) { return r.Status === 'Pending' && canDecide_(user, users[r.UserID]); }).length +
    read_('Weekend Requests').filter(function (r) { return canDecideWeekend_(user, r, users[r.UserID]); }).length;
}

function decideLeave_(data, user) {
  var decision = data.decision;
  if (decision !== 'Approved' && decision !== 'Rejected') fail_('Choose approve or reject.');
  var request = find_(read_('Leave'), 'ID', String(data.id || ''));
  var applicant = request ? find_(read_('Users'), 'UserID', request.UserID) : null;
  if (!canDecide_(user, applicant)) {
    audit_(user, 'Access refused', 'decideLeave', request ? request.ID : '');
    fail_('You cannot decide this request.');
  }
  if (request.Status !== 'Pending') fail_('This request is already ' + request.Status.toLowerCase() + '.');
  request.Status = decision;
  request.DecidedBy = user.UserID;
  request.DecidedAt = now_();
  request.Note = text_(data.note, 300);
  update_('Leave', request);
  if (decision === 'Approved' && request.Type === UNPAID) lateUnpaid_(user, applicant, request);
  audit_(user, 'Leave ' + decision.toLowerCase(), request.ID, applicant.UserID + ' ' + applicant.Name);
  return {};
}

function leaveView_(r, names) {
  return {
    id: r.ID, userId: r.UserID, name: names[r.UserID] || r.UserID, type: r.Type, from: r.From, to: r.To, days: Number(r.Days),
    reason: r.Reason, status: r.Status, submittedAt: r.SubmittedAt, decidedBy: names[r.DecidedBy] || '', decidedAt: r.DecidedAt, note: r.Note
  };
}

/* ---------- Statistics and MIS ---------- */

/** The people whose records this user may see: a manager's own team, or everyone for an admin. */
function scope_(user) {
  var users = read_('Users');
  if (user.Role === 'Admin') return users;
  return users.filter(function (u) { return u.Role === 'Staff' && u.ManagerID === user.UserID; });
}

function todayStatus_(data, user) {
  var today = today_();
  var people = scope_(user).filter(function (u) { return u.Status === 'Active' && u.JoinDate <= today; });
  var s = settings_();
  var records = groupBy_(read_('Attendance').filter(function (r) { return r.Date === today; }), 'UserID');
  var allLeave = read_('Leave');
  var onLeave = {};
  allLeave.forEach(function (r) { if (r.Status === 'Approved' && r.From <= today && r.To >= today) onLeave[r.UserID] = r.Type; });
  var users = index_(read_('Users'), 'UserID');
  var rows = people.map(function (u) {
    var mine = (records[u.UserID] || []).sort(newestFirst_('CheckIn'));
    var first = mine[mine.length - 1];
    return {
      id: u.UserID, name: u.Name, team: u.Team, role: u.Role,
      status: mine.length ? (mine.some(isOpen_) ? 'Inside' : 'Checked out') : isOff_(today) ? 'Weekly off' : onLeave[u.UserID] ? 'On leave' : 'Not checked in',
      late: !!first && isLate_(first, s),
      checkIn: first ? first.CheckIn : '', checkOut: mine.length ? mine[0].CheckOut : '', place: mine.length ? mine[0].Place : ''
    };
  });
  return {
    today: today, off: isOff_(today), rows: rows,
    pending: pendingCount_(user, users)
  };
}

function isLate_(record, s) {
  if (isOff_(record.Date)) return false;
  return minutes_(record.CheckIn.slice(11, 16)) > minutes_(s.officeStart) + s.graceMinutes;
}

/**
 * One rule set for every screen and report.
 *   Present  any check-in on that date
 *   Leave    working day with approved leave and no check-in
 *   Absent   past working day with neither
 *   Late     first check-in on a working day after office start plus grace
 *   Overtime hours above the standard hours, day by day
 * Today is never counted as absent. Weekends and holidays are not working days.
 */
function summarise_(people, attendance, leave, from, to, s) {
  var today = today_();
  var end = to < today ? to : today;
  var days = from <= end ? dateRange_(from, end) : [];
  var recordsByUser = groupBy_(attendance.filter(function (r) { return r.Date >= from && r.Date <= to; }), 'UserID');
  var leaveByUser = groupBy_(leave.filter(function (r) { return r.Status === 'Approved' && r.From <= to && r.To >= from; }), 'UserID');
  var daily = {};
  days.forEach(function (d) { if (!isOff_(d)) daily[d] = { date: d, present: 0, leave: 0, absent: 0 }; });
  var rows = people.map(function (u) {
    var row = { id: u.UserID, name: u.Name, team: u.Team, role: u.Role, present: 0, weekends: 0, leave: 0, absent: 0, late: 0, missed: 0, hours: 0, overtime: 0, rate: null };
    var byDate = groupBy_(recordsByUser[u.UserID] || [], 'Date');
    var userLeave = leaveByUser[u.UserID] || [];
    days.forEach(function (d) {
      if (d < u.JoinDate || (u.ExitDate && d > u.ExitDate)) return;
      var records = byDate[d];
      var off = isOff_(d);
      if (records) {
        records.sort(newestFirst_('CheckIn'));
        var worked = records.reduce(function (sum, r) { return sum + hours_(r); }, 0);
        row.hours += worked;
        row.overtime += Math.max(0, worked - s.standardHours);
        row.missed += records.filter(function (r) { return !r.CheckOut && !isOpen_(r); }).length;
        if (isLate_(records[records.length - 1], s)) row.late++;
        if (off) row.weekends++;
        else { row.present++; daily[d].present++; }
      } else if (!off) {
        if (userLeave.some(function (r) { return r.From <= d && r.To >= d; })) { row.leave++; daily[d].leave++; }
        else if (d < today) { row.absent++; daily[d].absent++; }
      }
    });
    row.hours = round_(row.hours);
    row.overtime = round_(row.overtime);
    row.rate = rate_(row);
    return row;
  });
  return { rows: rows, daily: days.filter(function (d) { return daily[d]; }).map(function (d) { return daily[d]; }) };
}

/** Attendance % = days present / (present + leave + absent), working days only. */
function rate_(x) {
  var expected = x.present + x.leave + x.absent;
  return expected ? Math.round(x.present / expected * 1000) / 10 : null;
}

function report_(data, user) { return buildReport_(data, user, 200); }

function exportReport_(data, user) {
  var format = data.format === 'PDF' ? 'PDF' : 'Excel';
  var result = buildReport_(data, user, format === 'PDF' ? 0 : Infinity);
  withLock_(function () { audit_(user, 'Report downloaded', format, result.from + ' to ' + result.to + (result.team ? ', ' + result.team : '') + (result.userId ? ', ' + result.userId : '')); });
  return result;
}

function buildReport_(data, user, recordLimit) {
  var from = date_(data.from, 'From date');
  var to = date_(data.to, 'To date');
  if (to < from) fail_('The To date cannot be before the From date.');
  if (dayCount_(from, to) > MAX_REPORT_DAYS) fail_('Please choose a period of one year or less.');
  var allowed = scope_(user);
  var options = allowed.map(function (u) { return { id: u.UserID, name: u.Name, team: u.Team }; });
  var team = text_(data.team, 60);
  var userId = text_(data.userId, 20);
  var people = allowed.filter(function (u) {
    if (team && u.Team !== team) return false;
    if (userId && u.UserID !== userId) return false;
    return u.JoinDate <= to && (!u.ExitDate || u.ExitDate >= from);
  });
  var included = index_(people, 'UserID');
  var attendance = read_('Attendance').filter(function (r) { return included[r.UserID] && r.Date >= from && r.Date <= to; });
  var leave = read_('Leave').filter(function (r) { return included[r.UserID] && r.From <= to && r.To >= from; });
  var names = names_();
  var result = summarise_(people, attendance, leave, from, to, settings_());
  attendance.sort(newestFirst_('CheckIn'));
  var shown = attendance.slice(0, recordLimit === Infinity ? attendance.length : recordLimit);
  return {
    from: from, to: to, team: team, userId: userId, generatedAt: now_(), generatedBy: user.Name, options: options,
    rows: result.rows, daily: result.daily,
    recordCount: attendance.length,
    records: shown.map(function (r) {
      var v = recordView_(r);
      v.userId = r.UserID;
      v.name = names[r.UserID];
      v.team = included[r.UserID].Team;
      return v;
    }),
    leave: leave.sort(newestFirst_('SubmittedAt')).map(function (r) { return leaveView_(r, names); })
  };
}

/* ---------- Timesheets ---------- */

function minutesOf_(e) { return Math.round((millis_(e.To) - millis_(e.From)) / 60000); }

function attendanceMinutes_(records, date) {
  return records.reduce(function (sum, r) {
    if (r.Date !== date) return sum;
    var end = r.CheckOut ? millis_(r.CheckOut) : isOpen_(r) ? Date.now() : millis_(r.CheckIn);
    return sum + Math.max(0, end - millis_(r.CheckIn)) / 60000;
  }, 0);
}

/**
 * Splits one person's entries for one day into normal, overtime and weekend minutes.
 * Overtime is whatever comes after the standard hours, in the order worked, so it is
 * charged to the client who caused it. Below the minimum it is "short" and unpaid.
 */
function splitDay_(entries, off, rules) {
  var list = entries.slice().sort(function (a, b) { return a.From < b.From ? -1 : 1; });
  var standard = Math.round(rules.standardHours * 60);
  var total = list.reduce(function (sum, e) { return sum + minutesOf_(e); }, 0);
  var paid = total - standard >= rules.overtimeAfter;
  var before = 0;
  return list.map(function (e) {
    var m = minutesOf_(e);
    if (off) return { entry: e, normal: 0, overtime: 0, weekend: m, short: 0 };
    var normal = Math.max(0, Math.min(m, standard - before));
    before += m;
    return { entry: e, normal: normal, overtime: paid ? m - normal : 0, weekend: 0, short: paid ? 0 : m - normal };
  });
}

function timesheet_(data, user) {
  var today = today_();
  var week = monday_(data.date ? date_(data.date, 'date') : today);
  var end = addDays_(week, 6);
  var labels = labels_();
  var mine = read_('Timesheet').filter(function (e) { return e.UserID === user.UserID; });
  var records = read_('Attendance').filter(function (r) { return r.UserID === user.UserID && r.Date >= week && r.Date <= end; });
  var leave = read_('Leave').filter(function (r) { return r.UserID === user.UserID && r.Status === 'Approved'; });
  var rules = settings_();
  var recent = addDays_(today, -14);
  return {
    week: week, today: today, earliest: addDays_(today, -MAX_BACKDATE_DAYS),
    days: dateRange_(week, end).map(function (d) {
      var entries = mine.filter(function (e) { return e.Date === d; }).sort(function (a, b) { return a.From < b.From ? -1 : 1; });
      var split = splitDay_(entries, isOff_(d), rules);
      var sum = function (k) { return round_(split.reduce(function (t, x) { return t + x[k]; }, 0) / 60); };
      var away = leave.filter(function (r) { return r.From <= d && r.To >= d; })[0];
      return {
        date: d, off: isOff_(d), leave: away && !isOff_(d) ? away.Type : '', attendance: round_(attendanceMinutes_(records, d) / 60), overtime: sum('overtime'), weekend: sum('weekend'),
        hours: round_(entries.reduce(function (t, e) { return t + minutesOf_(e); }, 0) / 60), entries: entries.map(function (e) { return entryView_(e, labels); })
      };
    }),
    waiting: mine.filter(function (e) { return (e.Status === 'Draft' || e.Status === 'Returned') && e.Date < week; }).map(function (e) { return monday_(e.Date); }).sort()[0] || '',
    jobs: read_('Work').filter(function (w) {
      return w.AssigneeID === user.UserID && (w.Status === 'Assigned' || w.Status === 'In progress' || (w.Status === 'Completed' && w.CompletedAt.slice(0, 10) >= recent));
    }).map(function (w) { return { id: w.ID, client: labels.client(w.ClientID), head: labels.head(w.HeadID), year: w.Year, description: w.Description, status: w.Status }; }),
    internal: activeHeads_(INTERNAL_DEPT)
  };
}

function entryView_(e, labels) {
  return {
    id: e.ID, date: e.Date, from: e.From, to: e.To, hours: round_(minutesOf_(e) / 60), workId: e.WorkID, headId: e.HeadID, client: e.ClientID ? labels.client(e.ClientID) : '',
    head: labels.head(e.HeadID), year: e.Year, chargeable: !!e.ClientID, note: e.Note, reason: e.Reason, status: e.Status, decisionNote: e.DecisionNote, decidedBy: labels.person(e.DecidedBy)
  };
}

function saveEntry_(data, user) {
  var today = today_();
  var date = date_(data.date, 'date');
  var clock = /^([01]\d|2[0-3]):[0-5]\d$/;
  if (!clock.test(data.from) || !clock.test(data.to)) fail_('Enter the from and to times.');
  if (date > today) fail_('Time cannot be entered for a future date.');
  if (date < addDays_(today, -MAX_BACKDATE_DAYS)) fail_('Time can be entered for up to ' + MAX_BACKDATE_DAYS + ' days in the past.');
  if (date < user.JoinDate) fail_('That date is before your joining date.');
  var from = date + ' ' + data.from + ':00';
  var to = (data.to > data.from ? date : addDays_(date, 1)) + ' ' + data.to + ':00';   // past midnight belongs to the day it began
  var minutes = (millis_(to) - millis_(from)) / 60000;
  if (minutes > OPEN_HOURS * 60) fail_('One entry can be at most ' + OPEN_HOURS + ' hours. Check the from and to times.');
  if (to > now_()) fail_('The To time is still in the future.');

  var mine = read_('Timesheet').filter(function (e) { return e.UserID === user.UserID; });
  var entry = null;
  if (data.id) {
    entry = find_(mine, 'ID', String(data.id));
    if (!entry) fail_('Entry not found.');
    if (entry.Status !== 'Draft' && entry.Status !== 'Returned') fail_('This entry is ' + entry.Status.toLowerCase() + ' and cannot be changed.');
  }
  var others = mine.filter(function (e) { return e !== entry; });
  var clash = others.filter(function (e) { return e.From < to && e.To > from; })[0];
  if (clash) fail_('This overlaps your entry from ' + clash.From.slice(11, 16) + ' to ' + clash.To.slice(11, 16) + ' on ' + clash.Date + '.');

  var note = text_(data.note, 500);
  var job = data.workId ? find_(read_('Work'), 'ID', String(data.workId)) : null;
  var head;
  if (data.workId) {
    if (!job || job.AssigneeID !== user.UserID || ['Assigned', 'In progress', 'Completed'].indexOf(job.Status) < 0) fail_('Select work that is assigned to you.');
    head = headOf_(job.HeadID);
  } else {
    head = find_(read_('Work Heads'), 'ID', String(data.headId || ''));
    if (!head || head.DeptID !== INTERNAL_DEPT || head.Status !== 'Active') fail_('Select the work done.');
  }
  if (head.Name === OTHERS && !note) fail_('Describe the work, because it is booked under Others.');

  var records = read_('Attendance').filter(function (r) { return r.UserID === user.UserID; });
  var present = records.some(function (r) { return r.Date === date; });
  if (isOff_(date) && !present) fail_('Weekend and holiday time needs a check-in on that day.');
  if (!present && read_('Leave').some(function (r) { return r.UserID === user.UserID && r.Status === 'Approved' && r.From <= date && r.To >= date; })) fail_('You were on approved leave on this date.');
  var total = others.reduce(function (sum, e) { return e.Date === date ? sum + minutesOf_(e) : sum; }, minutes);
  var attended = attendanceMinutes_(records, date);
  var reason = text_(data.reason, 300);
  if (total > attended + ATTENDANCE_SLACK) {
    if (!reason) fail_('Your timesheet for this day is ' + round_(total / 60) + ' hours, but attendance shows ' + round_(attended / 60) + '. Enter a reason for the difference.', 'REASON');
  } else reason = '';

  var isNew = !entry;
  if (isNew) entry = { ID: newId_('T'), UserID: user.UserID, SubmittedAt: '', DecidedBy: '', DecidedAt: '', DecisionNote: '', PaidIn: '' };
  entry.Date = date; entry.From = from; entry.To = to; entry.Hours = round_(minutes / 60);
  entry.WorkID = job ? job.ID : ''; entry.ClientID = job ? job.ClientID : ''; entry.DeptID = head.DeptID; entry.HeadID = head.ID; entry.Year = job ? job.Year : '';
  entry.Role = user.Role; entry.Note = note; entry.Reason = reason; entry.Status = 'Draft';
  if (isNew) append_('Timesheet', [entry]); else update_('Timesheet', entry);
  if (job && job.Status === 'Assigned') { job.Status = 'In progress'; update_('Work', job); }
  audit_(user, isNew ? 'Time entry added' : 'Time entry changed', entry.ID, date + ' ' + data.from + ' to ' + data.to);
  return {};
}

function deleteEntry_(data, user) {
  var e = find_(read_('Timesheet'), 'ID', String(data.id || ''));
  if (!e || e.UserID !== user.UserID) fail_('Entry not found.');
  if (e.Status !== 'Draft' && e.Status !== 'Returned') fail_('This entry is ' + e.Status.toLowerCase() + ' and cannot be deleted.');
  remove_('Timesheet', e);
  audit_(user, 'Time entry deleted', e.ID, e.From + ' to ' + e.To);
  return {};
}

function submitWeek_(data, user) {
  var week = monday_(date_(data.week, 'week'));
  var end = addDays_(week, 6);
  var list = read_('Timesheet').filter(function (e) { return e.UserID === user.UserID && e.Date >= week && e.Date <= end && (e.Status === 'Draft' || e.Status === 'Returned'); });
  if (!list.length) fail_('There is nothing to submit for this week.');
  var now = now_();
  list.forEach(function (e) { e.Status = 'Submitted'; e.SubmittedAt = now; e.DecisionNote = ''; e.DecidedBy = ''; e.DecidedAt = ''; });
  updateMany_('Timesheet', list);
  audit_(user, 'Timesheet submitted', 'Week of ' + week, list.length + ' entries');
  return { count: list.length };
}

/** Submitted time this person may decide, as one block for each employee and week. */
function pendingWeeks_(actor, users) {
  var labels = labels_();
  var rules = settings_();
  var all = groupBy_(read_('Timesheet').filter(function (e) { return e.Status === 'Submitted' || e.Status === 'Approved'; }), 'UserID');
  var attendance = groupBy_(read_('Attendance'), 'UserID');
  var out = [];
  Object.keys(all).forEach(function (id) {
    if (!canDecide_(actor, users[id])) return;
    var weeks = groupBy_(all[id].filter(function (e) { return e.Status === 'Submitted'; }).map(function (e) { return { week: monday_(e.Date), entry: e }; }), 'week');
    Object.keys(weeks).forEach(function (week) {
      var mine = weeks[week].map(function (x) { return x.entry; });
      var total = { normal: 0, overtime: 0, weekend: 0, short: 0 };
      var extra = {};
      Object.keys(groupBy_(mine, 'Date')).forEach(function (d) {
        splitDay_(all[id].filter(function (e) { return e.Date === d; }), isOff_(d), rules).forEach(function (x) {
          if (x.entry.Status !== 'Submitted') return;
          extra[x.entry.ID] = round_((x.overtime + x.weekend) / 60);
          Object.keys(total).forEach(function (k) { total[k] += x[k]; });
        });
      });
      out.push({
        userId: id, name: users[id].Name, team: users[id].Team, week: week,
        hours: round_((total.normal + total.overtime + total.weekend + total.short) / 60), overtime: round_(total.overtime / 60), weekend: round_(total.weekend / 60),
        entries: mine.sort(function (a, b) { return a.From < b.From ? -1 : 1; }).map(function (e) {
          var v = entryView_(e, labels);
          v.extra = extra[e.ID];
          v.attendance = round_(attendanceMinutes_((attendance[id] || []).filter(function (r) { return r.Date === e.Date; }), e.Date) / 60);
          return v;
        })
      });
    });
  });
  return out.sort(function (a, b) { return a.week < b.week ? -1 : a.week > b.week ? 1 : a.name < b.name ? -1 : 1; });
}

function decideTimesheet_(data, user) {
  if (data.decision !== 'Approved' && data.decision !== 'Returned') fail_('Choose approve or return.');
  var note = text_(data.note, 300);
  if (data.decision === 'Returned' && !note) fail_('Enter what needs to be corrected.');
  var person = find_(read_('Users'), 'UserID', String(data.userId || ''));
  if (!canDecide_(user, person)) {
    audit_(user, 'Access refused', 'decideTimesheet', text_(data.userId, 20));
    fail_('You cannot decide this timesheet.');
  }
  var ids = {};
  (Array.isArray(data.ids) ? data.ids : []).forEach(function (id) { ids[String(id)] = true; });
  var list = read_('Timesheet').filter(function (e) { return ids[e.ID] && e.UserID === person.UserID && e.Status === 'Submitted'; });
  if (!list.length || list.length !== Object.keys(ids).length) fail_('This timesheet has changed. Please open Approvals again.');
  var now = now_();
  list.forEach(function (e) { e.Status = data.decision; e.DecidedBy = user.UserID; e.DecidedAt = now; e.DecisionNote = note; });
  updateMany_('Timesheet', list);
  audit_(user, 'Timesheet ' + data.decision.toLowerCase(), person.UserID + ' ' + person.Name, 'Week of ' + monday_(list[0].Date) + ', ' + list.length + ' entries' + (note ? '. ' + note : ''));
  return {};
}

/* ---------- Work: assignment and transfer between departments ---------- */

var OPEN_WORK_ = ['Transfer requested', 'Transfer returned', 'To assign', 'Assigned', 'In progress'];

/** Names for IDs. A merged work head shows the name of the head it went into. */
function labels_() {
  var clients = index_(read_('Clients'), 'ID'), departments = index_(read_('Departments'), 'ID'), names = names_();
  return {
    client: function (id) { return clients[id] ? clients[id].Name : ''; },
    head: function (id) { var h = headOf_(id); return h ? h.Name : ''; },
    department: function (id) { return departments[id] ? departments[id].Name : ''; },
    person: function (id) { return names[id] || ''; }
  };
}
function headOf_(id) {
  var rows = read_('Work Heads');
  var h = find_(rows, 'ID', id);
  for (var i = 0; h && h.MergedInto && i < 20; i++) h = find_(rows, 'ID', h.MergedInto);
  return h;
}
function activeHeads_(deptId) {
  return read_('Work Heads').filter(function (h) { return h.DeptID === deptId && h.Status === 'Active'; })
    .sort(function (a, b) { return a.Name === OTHERS ? 1 : b.Name === OTHERS ? -1 : a.Name < b.Name ? -1 : 1; }).map(function (h) { return { id: h.ID, name: h.Name }; });
}
function departmentOf_(user) { return find_(read_('Departments'), 'Name', user.Team); }
function activeYears_() { return read_('Financial Years').filter(function (y) { return y.Status === 'Active'; }).map(function (y) { return y.Year; }).sort().reverse(); }

/** A manager runs the work they own. An admin runs all of it. */
function runsWork_(user, w) { return user.Role === 'Admin' || (user.Role === 'Manager' && w.ManagerID === user.UserID); }

function work_(data, user) {
  var labels = labels_();
  var dept = departmentOf_(user);
  var lead = user.Role !== 'Staff';
  var hours = {};
  read_('Timesheet').forEach(function (e) { if (e.WorkID) hours[e.WorkID] = (hours[e.WorkID] || 0) + minutesOf_(e); });
  var today = today_();
  var incoming = function (w) { return w.Status === 'Transfer requested' && user.Role === 'Manager' && !!dept && w.DeptID === dept.ID; };
  var rows = read_('Work').filter(function (w) {
    return w.AssigneeID === user.UserID || (lead && (runsWork_(user, w) || w.FromManagerID === user.UserID || incoming(w)));
  }).map(function (w) {
    return {
      id: w.ID, client: labels.client(w.ClientID), clientId: w.ClientID, dept: labels.department(w.DeptID), deptId: w.DeptID, head: labels.head(w.HeadID), headId: w.HeadID, description: w.Description, year: w.Year,
      assignee: labels.person(w.AssigneeID), assigneeId: w.AssigneeID, manager: labels.person(w.ManagerID), fromManager: labels.person(w.FromManagerID), budget: Number(w.BudgetHours) || 0, hours: round_((hours[w.ID] || 0) / 60),
      due: w.DueDate, overdue: !!w.DueDate && w.DueDate < today && OPEN_WORK_.indexOf(w.Status) >= 0, status: w.Status, note: w.Note, created: w.CreatedAt,
      incoming: incoming(w) || (user.Role === 'Admin' && w.Status === 'Transfer requested'), mine: w.AssigneeID === user.UserID, runs: lead && runsWork_(user, w), sent: w.FromManagerID === user.UserID && w.ManagerID !== user.UserID
    };
  }).sort(newestFirst_('created'));
  var isOpen = function (w) { return OPEN_WORK_.indexOf(w.status) >= 0; };
  var result = { rows: rows.filter(isOpen).concat(rows.filter(function (w) { return !isOpen(w); }).slice(0, 150)) };
  if (lead) {
    var departments = read_('Departments').filter(function (d) { return d.Status === 'Active' && d.Kind === 'Client work'; });
    result.clients = read_('Clients').filter(function (c) { return c.Status === 'Active'; }).map(function (c) { return { value: c.ID, label: c.Name }; }).sort(function (a, b) { return a.label < b.label ? -1 : 1; });
    result.departments = departments.map(function (d) { return { value: d.ID, label: d.Name }; });
    result.ownDept = user.Role === 'Manager' && dept ? dept.ID : '';
    result.heads = {};
    result.people = {};
    departments.forEach(function (d) {
      if (user.Role === 'Manager' && (!dept || d.ID !== dept.ID)) return;   // other departments' lists stay with their managers
      result.heads[d.ID] = activeHeads_(d.ID);
      result.people[d.ID] = assignable_(user, d).map(function (u) { return { value: u.UserID, label: u.UserID === user.UserID ? u.Name + ' (me)' : u.Name }; });
    });
  }
  return result;
}

/** Who can be given a department's work: a manager's own staff and themself, or anyone in it for an admin. */
function assignable_(user, dept) {
  return read_('Users').filter(function (u) {
    if (u.Status !== 'Active' || u.Team !== dept.Name) return false;
    return user.Role === 'Admin' || u.UserID === user.UserID || u.ManagerID === user.UserID;
  });
}

function workBasics_(data) {
  var client = find_(read_('Clients'), 'ID', String(data.clientId || ''));
  if (!client || client.Status !== 'Active') fail_('Select a client.');
  if (activeYears_().indexOf(data.year) < 0) fail_('Select the financial year the work relates to.');
  return {
    ClientID: client.ID, Year: data.year, Description: text_(data.description, 300),
    DueDate: data.due ? date_(data.due, 'due date') : '', BudgetHours: data.budget === '' || data.budget === undefined || data.budget === null ? '' : number_(data.budget, 'Budgeted hours', 0, 5000)
  };
}

function saveWork_(data, user) {
  var w = null;
  if (data.id) {
    w = find_(read_('Work'), 'ID', String(data.id));
    if (!w || !runsWork_(user, w)) fail_('Work not found.');
    if (['To assign', 'Assigned', 'In progress'].indexOf(w.Status) < 0) fail_('This work can no longer be changed.');
  }
  var dept = w ? find_(read_('Departments'), 'ID', w.DeptID) : user.Role === 'Manager' ? departmentOf_(user) : find_(read_('Departments'), 'ID', String(data.deptId || ''));
  if (!dept || dept.Status !== 'Active' || dept.Kind !== 'Client work') fail_('Select a department.');
  var basics = workBasics_(data);
  var head = find_(read_('Work Heads'), 'ID', String(data.headId || ''));
  if (!head || head.DeptID !== dept.ID || (head.Status !== 'Active' && !(w && w.HeadID === head.ID))) fail_('Select the type of work.');
  if (head.Name === OTHERS && !basics.Description) fail_('Describe the work, because it is under Others.');
  var person = find_(assignable_(user, dept), 'UserID', String(data.assigneeId || ''));
  if (!person) fail_('Select who will do the work.');
  var isNew = !w;
  if (isNew) w = { ID: newId_('W'), DeptID: dept.ID, FromManagerID: '', FromDeptID: '', Note: '', CreatedAt: now_(), CompletedAt: '', Status: 'To assign' };
  var before = w.AssigneeID;
  Object.keys(basics).forEach(function (k) { w[k] = basics[k]; });
  w.HeadID = head.ID;
  w.AssigneeID = person.UserID;
  w.ManagerID = person.Role === 'Staff' ? person.ManagerID : person.UserID;
  if (w.Status === 'To assign' || before !== person.UserID) w.Status = 'Assigned';
  if (isNew) append_('Work', [w]); else update_('Work', w);
  audit_(user, isNew ? 'Work assigned' : before !== person.UserID ? 'Work assigned' : 'Work changed', w.ID, labels_().client(w.ClientID) + ', ' + head.Name + ', ' + w.Year + ', to ' + person.Name);
  return {};
}

/** Sends work to another department. Its manager accepts it and gives it to their own staff. */
function transferWork_(data, user) {
  var target = find_(read_('Departments'), 'ID', String(data.deptId || ''));
  if (!target || target.Status !== 'Active' || target.Kind !== 'Client work') fail_('Select the department to transfer to.');
  if (!read_('Users').some(function (u) { return u.Role === 'Manager' && u.Status === 'Active' && u.Team === target.Name; })) fail_('That department has no active manager.');
  var note = text_(data.note, 300);
  var w = null;
  if (data.id) {
    w = find_(read_('Work'), 'ID', String(data.id));
    if (!w || !(runsWork_(user, w) || (w.FromManagerID === user.UserID && w.Status === 'Transfer returned'))) fail_('Work not found.');
    if (['To assign', 'Assigned', 'In progress', 'Transfer returned'].indexOf(w.Status) < 0) fail_('This work can no longer be transferred.');
    if (w.DeptID === target.ID && w.Status !== 'Transfer returned') fail_('This work is already with that department.');
  } else {
    var own = departmentOf_(user);
    if (own && own.ID === target.ID) fail_('That is your own department. Use Assign work.');
    var basics = workBasics_(data);
    if (!basics.Description) fail_('Describe the work for the other department.');
    w = { ID: newId_('W'), CreatedAt: now_(), CompletedAt: '' };
    Object.keys(basics).forEach(function (k) { w[k] = basics[k]; });
  }
  if (w.Status !== 'Transfer returned') w.FromDeptID = w.DeptID || (own ? own.ID : '');
  w.FromManagerID = user.UserID;
  w.DeptID = target.ID;
  w.HeadID = '';            // the receiving manager picks from their own list
  w.AssigneeID = '';
  w.ManagerID = '';
  w.Status = 'Transfer requested';
  w.Note = note;
  if (data.id) update_('Work', w); else append_('Work', [w]);
  audit_(user, 'Work transferred', w.ID, labels_().client(w.ClientID) + ', to ' + target.Name);
  return {};
}

function answerTransfer_(data, user) {
  var w = find_(read_('Work'), 'ID', String(data.id || ''));
  var dept = departmentOf_(user);
  if (!w || w.Status !== 'Transfer requested' || (user.Role === 'Manager' && (!dept || dept.ID !== w.DeptID))) fail_('This transfer is not waiting for you.');
  var note = text_(data.note, 300);
  if (data.accept) {
    w.Status = 'To assign';
    w.ManagerID = user.Role === 'Manager' ? user.UserID : read_('Users').filter(function (u) { return u.Role === 'Manager' && u.Status === 'Active' && u.Team === labels_().department(w.DeptID); })[0].UserID;
  } else {
    if (!note) fail_('Enter the reason for returning it.');
    w.Status = 'Transfer returned';
  }
  w.Note = note;
  update_('Work', w);
  audit_(user, data.accept ? 'Transfer accepted' : 'Transfer returned', w.ID, note);
  return {};
}

function setWorkStatus_(data, user) {
  var w = find_(read_('Work'), 'ID', String(data.id || ''));
  var runs = !!w && user.Role !== 'Staff' && (runsWork_(user, w) || (w.FromManagerID === user.UserID && ['Transfer requested', 'Transfer returned'].indexOf(w.Status) >= 0));
  if (!w || !(runs || w.AssigneeID === user.UserID)) fail_('Work not found.');
  var open = OPEN_WORK_.indexOf(w.Status) >= 0;
  if (data.status === 'Completed') {
    if (w.Status !== 'Assigned' && w.Status !== 'In progress') fail_('Only assigned work can be completed.');
    w.Status = 'Completed'; w.CompletedAt = now_();
  } else if (data.status === 'Cancelled') {
    if (!runs || !open) fail_('This work cannot be cancelled.');
    w.Status = 'Cancelled'; w.CompletedAt = now_();
  } else if (data.status === 'In progress') {
    if (!runs || w.Status !== 'Completed') fail_('Only a manager can reopen completed work.');
    w.Status = 'In progress'; w.CompletedAt = '';
  } else fail_('Choose a status.');
  update_('Work', w);
  audit_(user, 'Work ' + (data.status === 'In progress' ? 'reopened' : data.status.toLowerCase()), w.ID, labels_().client(w.ClientID));
  return {};
}

/* ---------- Masters: clients, departments, work heads, financial years ---------- */

function masters_(data, user) {
  var admin = user.Role === 'Admin';
  var own = departmentOf_(user);
  var users = read_('Users');
  var names = names_();
  var heads = read_('Work Heads');
  var result = {
    departments: read_('Departments').filter(function (d) { return admin || (own && d.ID === own.ID); }).map(function (d) {
      return {
        id: d.ID, name: d.Name, kind: d.Kind, status: d.Status, people: users.filter(function (u) { return u.Team === d.Name && u.Status === 'Active'; }).length,
        managers: users.filter(function (u) { return u.Team === d.Name && u.Status === 'Active' && u.Role === 'Manager'; }).map(function (u) { return u.Name; }).join(', '),
        heads: heads.filter(function (h) { return h.DeptID === d.ID && !h.MergedInto; }).map(function (h) { return { id: h.ID, name: h.Name, status: h.Status, by: names[h.CreatedBy] || '' }; })
          .sort(function (a, b) { return a.name === OTHERS ? 1 : b.name === OTHERS ? -1 : a.name < b.name ? -1 : 1; })
      };
    })
  };
  if (admin) {
    result.clients = read_('Clients').map(function (c) { return { id: c.ID, name: c.Name, type: c.Type, gstin: c.GSTIN, contact: c.Contact, phone: c.Phone, status: c.Status }; }).sort(function (a, b) { return a.name < b.name ? -1 : 1; });
    result.years = read_('Financial Years').map(function (y) { return { year: y.Year, status: y.Status }; }).sort(function (a, b) { return a.year < b.year ? 1 : -1; });
  }
  return result;
}

function sameName_(a, b) { return a.toLowerCase().replace(/[^a-z0-9]/g, '') === b.toLowerCase().replace(/[^a-z0-9]/g, ''); }

/** Adds, renames, or switches a work head on or off. A used head is never deleted. */
function saveHead_(data, user) {
  var heads = read_('Work Heads');
  var h = data.id ? find_(heads, 'ID', String(data.id)) : null;
  if (data.id && !h) fail_('Work head not found.');
  var dept = find_(read_('Departments'), 'ID', h ? h.DeptID : String(data.deptId || ''));
  var own = departmentOf_(user);
  if (!dept || (user.Role !== 'Admin' && (!own || own.ID !== dept.ID))) fail_('You can change work heads only for your own department.');
  var name = text_(data.name, 60);
  if (!name) fail_('Enter the name of the work head.');
  if (h && h.Name === OTHERS) fail_('Others is always available and cannot be changed.');
  var same = heads.filter(function (x) { return x.DeptID === dept.ID && !x.MergedInto && x !== h && sameName_(x.Name, name); })[0];
  if (same) fail_('"' + same.Name + '" already exists in ' + dept.Name + (same.Status === 'Active' ? '.' : ', but it is switched off.'));
  var status = data.status === 'Off' ? 'Off' : 'Active';
  if (h) {
    var change = [h.Name === name ? '' : h.Name + ' to ' + name, h.Status === status ? '' : 'Status: ' + status].filter(Boolean).join('; ');
    h.Name = name; h.Status = status;
    update_('Work Heads', h);
    audit_(user, 'Work head changed', dept.Name, change || 'No change');
  } else {
    h = { ID: newId_('H'), DeptID: dept.ID, Name: name, Status: 'Active', MergedInto: '', CreatedBy: user.UserID };
    append_('Work Heads', [h]);
    audit_(user, 'Work head added', dept.Name, name);
  }
  return { id: h.ID, name: h.Name, heads: activeHeads_(dept.ID) };
}

function mergeHead_(data, user) {
  var heads = read_('Work Heads');
  var from = find_(heads, 'ID', String(data.id || '')), into = find_(heads, 'ID', String(data.intoId || ''));
  if (!from || !into || from === into || from.DeptID !== into.DeptID || from.MergedInto || into.MergedInto) fail_('Select two work heads of the same department.');
  if (from.Name === OTHERS) fail_('Others cannot be merged into another head.');
  from.MergedInto = into.ID;
  from.Status = 'Off';
  update_('Work Heads', from);
  audit_(user, 'Work heads merged', from.Name, 'Into ' + into.Name + '. Earlier records now show ' + into.Name);
  return {};
}

function saveClient_(data, user) {
  var clients = read_('Clients');
  var c = data.id ? find_(clients, 'ID', String(data.id)) : null;
  if (data.id && !c) fail_('Client not found.');
  var name = text_(data.name, 100);
  if (!name) fail_('Enter the client name.');
  if (clients.some(function (x) { return x !== c && sameName_(x.Name, name); })) fail_('A client with this name already exists.');
  var gstin = text_(data.gstin, 15).toUpperCase();
  if (gstin && !/^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]{3}$/.test(gstin)) fail_('The GSTIN must have 15 characters, such as 33ABCDE1234F1Z5.');
  var status = data.status === 'Inactive' ? 'Inactive' : 'Active';
  if (c && status === 'Inactive' && read_('Work').some(function (w) { return w.ClientID === c.ID && OPEN_WORK_.indexOf(w.Status) >= 0; })) fail_('This client still has open work. Complete or cancel it first.');
  var isNew = !c;
  if (isNew) c = { ID: newId_('C') };
  c.Name = name; c.Type = text_(data.type, 40); c.GSTIN = gstin; c.Contact = text_(data.contact, 80); c.Phone = text_(data.phone, 20); c.Status = status;
  if (isNew) append_('Clients', [c]); else update_('Clients', c);
  audit_(user, isNew ? 'Client added' : 'Client changed', name, status);
  return {};
}

function saveDepartment_(data, user) {
  var all = read_('Departments');
  var d = data.id ? find_(all, 'ID', String(data.id)) : null;
  if (data.id && !d) fail_('Department not found.');
  if (d && d.Kind !== 'Client work') fail_('This department is built in and cannot be changed.');
  var name = text_(data.name, 60);
  if (!name) fail_('Enter the department name.');
  if (all.some(function (x) { return x !== d && sameName_(x.Name, name); })) fail_('A department with this name already exists.');
  if (!d) {
    var highest = all.reduce(function (max, x) { return Math.max(max, Number(x.ID.slice(1))); }, 0);
    d = { ID: 'D' + ('0' + (highest + 1)).slice(-Math.max(2, String(highest + 1).length)), Name: name, Kind: 'Client work', Status: 'Active' };
    append_('Departments', [d]);
    append_('Work Heads', [{ ID: newId_('H'), DeptID: d.ID, Name: OTHERS, Status: 'Active', MergedInto: '', CreatedBy: user.UserID }]);
    audit_(user, 'Department added', name, '');
    return {};
  }
  var status = data.status === 'Closed' ? 'Closed' : 'Active';
  var people = read_('Users').filter(function (u) { return u.Team === d.Name; });
  if (status === 'Closed') {
    if (people.some(function (u) { return u.Status === 'Active'; })) fail_('Move this department\'s people to another department first.');
    if (read_('Work').some(function (w) { return w.DeptID === d.ID && OPEN_WORK_.indexOf(w.Status) >= 0; })) fail_('This department still has open work.');
  }
  audit_(user, 'Department changed', d.Name, (d.Name === name ? '' : 'Renamed to ' + name + '. ') + status);
  if (d.Name !== name) { people.forEach(function (u) { u.Team = name; }); updateMany_('Users', people); }
  d.Name = name; d.Status = status;
  update_('Departments', d);
  return {};
}

function saveYear_(data, user) {
  var year = String(data.year || '');
  if (!/^20\d{2}-\d{2}$/.test(year) || yearOf_(year.slice(0, 4) + '-04-01') !== year) fail_('Enter the year as 2027-28.');
  var y = find_(read_('Financial Years'), 'Year', year);
  if (y) {
    y.Status = y.Status === 'Active' ? 'Off' : 'Active';
    update_('Financial Years', y);
    audit_(user, 'Financial year changed', year, y.Status);
  } else {
    append_('Financial Years', [{ Year: year, Status: 'Active' }]);
    audit_(user, 'Financial year added', year, '');
  }
  return {};
}

/* ---------- Payroll: the calculation ----------
 * Everything is worked out from a "book" of plain rows, so the sample data, the
 * payroll screen, the salary slips and the cost report all use the same rules.
 *
 *   Fixed pay     salary / working days of the month, for each working day employed
 *   Hourly rate   salary / (MonthDays x StandardHours), for overtime and weekends
 *   Unpaid leave  fixed pay of each working day on approved unpaid leave
 *   Arrears       overtime and weekend time approved after its month was locked
 */

function book_() {
  return makeBook_({
    users: read_('Users'), attendance: read_('Attendance'), leave: read_('Leave'), timesheet: read_('Timesheet'), salaries: read_('Salaries'),
    details: read_('Pay Details'), adjustments: read_('Adjustments'), slips: read_('Salary Slips'), months: read_('Payroll Months'), settings: settings_()
  });
}

function makeBook_(b) {
  b.present = {};
  b.attendance.forEach(function (r) { b.present[r.UserID + r.Date] = true; });
  b.entries = {};
  b.timesheet.forEach(function (e) { if (e.Status === 'Approved') { var k = e.UserID + e.Date; (b.entries[k] = b.entries[k] || []).push(e); } });
  b.entryDays = {};
  Object.keys(b.entries).forEach(function (k) { var e = b.entries[k][0]; (b.entryDays[e.UserID] = b.entryDays[e.UserID] || []).push(e.Date); });
  b.pay = groupBy_(b.salaries, 'UserID');
  Object.keys(b.pay).forEach(function (k) { b.pay[k].sort(function (x, y) { return x.EffectiveFrom < y.EffectiveFrom ? -1 : x.EffectiveFrom > y.EffectiveFrom ? 1 : x.SetAt < y.SetAt ? -1 : 1; }); });
  b.away = groupBy_(b.leave.filter(function (r) { return r.Status === 'Approved'; }), 'UserID');
  b.detail = index_(b.details, 'UserID');
  b.locked = index_(b.months, 'Month');
  b.rulesMemo = {};
  b.daysMemo = {};
  return b;
}

/** A locked month keeps the rules it was paid under, even if Settings change later. */
function rulesFor_(b, month) {
  if (!b.rulesMemo[month]) {
    var s = b.settings;
    b.rulesMemo[month] = b.locked[month] ? JSON.parse(b.locked[month].Rules) : {
      standardHours: s.standardHours, monthDays: s.monthDays, overtimeAfter: s.overtimeAfter, overtimeStaff: s.overtimeStaff, overtimeManager: s.overtimeManager, weekendRate: s.weekendRate, holidays: s.holidayDates
    };
  }
  return b.rulesMemo[month];
}

/** Working days of a month: Monday to Friday, less holidays. */
function monthDays_(b, month) {
  if (!b.daysMemo[month]) {
    var holidays = rulesFor_(b, month).holidays;
    b.daysMemo[month] = dateRange_(month + '-01', monthEnd_(month + '-01')).filter(function (d) { return !isOff_(d, holidays); });
  }
  return b.daysMemo[month];
}

function salaryOn_(b, userId, date) {
  var amount = 0;
  (b.pay[userId] || []).forEach(function (r) { if (r.EffectiveFrom <= date) amount = Number(r.Monthly); });
  return amount;
}
function employed_(u, d) { return d >= u.JoinDate && (!u.ExitDate || d <= u.ExitDate); }
function dayPay_(b, u, d) { var month = d.slice(0, 7); return salaryOn_(b, u.UserID, d) / monthDays_(b, month).length; }

/** The approved leave covering a working day, unless the person came in or has approved time that day. */
function leaveOn_(b, u, d) {
  if (b.present[u.UserID + d] || b.entries[u.UserID + d]) return null;
  return (b.away[u.UserID] || []).filter(function (r) { return r.From <= d && r.To >= d; })[0] || null;
}

/** Overtime and weekend pay for one day's approved entries. */
function extraPay_(b, u, date, entries) {
  var rules = rulesFor_(b, date.slice(0, 7));
  var minute = salaryOn_(b, u.UserID, date) / (rules.monthDays * rules.standardHours * 60);
  var out = { overtime: 0, weekend: 0, overtimeMinutes: 0, weekendMinutes: 0, parts: [] };
  splitDay_(entries, isOff_(date, rules.holidays), rules).forEach(function (x) {
    x.overtimePay = x.overtime * minute * (x.entry.Role === 'Staff' ? rules.overtimeStaff : rules.overtimeManager);
    x.weekendPay = x.weekend * minute * rules.weekendRate;
    out.overtime += x.overtimePay; out.weekend += x.weekendPay;
    out.overtimeMinutes += x.overtime; out.weekendMinutes += x.weekend;
    out.parts.push(x);
  });
  return out;
}

function slabRate_(slabs, amount) {
  for (var i = 0; i < slabs.length; i++) if (slabs[i].upTo === null || amount <= slabs[i].upTo) return slabs[i].value;
  return 0;
}

/** Income tax for a year under the new regime, with the rebate, its marginal relief, and cess. Surcharge (above 50 lakh) is not included. */
function yearTax_(income, s) {
  var taxable = Math.round(Math.max(0, income - s.standardDeduction) / 10) * 10;
  var tax = 0, from = 0;
  s.taxSlabs.forEach(function (slab) {
    var top = slab.upTo === null ? Infinity : slab.upTo;
    if (taxable > from) tax += (Math.min(taxable, top) - from) * slab.value / 100;
    from = top;
  });
  if (taxable <= s.rebateLimit) tax = 0;
  else tax = Math.min(tax, taxable - s.rebateLimit);
  return Math.round(tax * (1 + s.cessPercent / 100));
}

/** Months left in the financial year after the given one. */
function monthsAfter_(month) {
  var n = 0;
  for (var m = nextMonth_(month); m.slice(5) !== '04'; m = nextMonth_(m)) n++;
  return month.slice(5) === '03' ? 0 : n;
}
function halfStart_(month) {
  var n = Number(month.slice(5));
  return n >= 4 && n <= 9 ? month.slice(0, 4) + '-04' : (n >= 10 ? month.slice(0, 4) : String(Number(month.slice(0, 4)) - 1)) + '-10';
}
function halfMonthsLeft_(month) { return (15 - Number(month.slice(5))) % 6; }   // after this one: April 5 ... September 0

function slip_(b, u, month) {
  var s = b.settings;
  var end = monthEnd_(month + '-01');
  var id = u.UserID;
  var days = monthDays_(b, month);
  var fixed = 0, unpaid = 0, unpaidDays = 0, employedDays = 0, absent = [];
  var today = today_();
  days.forEach(function (d) {
    if (!employed_(u, d)) return;
    employedDays++;
    var pay = dayPay_(b, u, d);
    fixed += pay;
    var away = leaveOn_(b, u, d);
    if (away && away.Type === UNPAID) { unpaid += pay; unpaidDays++; }
    else if (!away && d < today && !b.present[id + d] && !b.entries[id + d]) absent.push(d);
  });
  fixed = Math.round(fixed);
  unpaid = Math.min(fixed, Math.round(unpaid));

  // Extra pay not yet paid: this month's as overtime and weekend, earlier months' as arrears.
  var overtime = 0, weekend = 0, late = 0, overtimeMinutes = 0, weekendMinutes = 0, paidNow = [];
  (b.entryDays[id] || []).forEach(function (d) {
    if (d > end) return;
    var all = b.entries[id + d];
    var fresh = all.filter(function (e) { return !e.PaidIn; });
    if (!fresh.length) return;
    paidNow = paidNow.concat(fresh);
    var now = extraPay_(b, u, d, all);
    var before = extraPay_(b, u, d, all.filter(function (e) { return e.PaidIn; }));
    if (d.slice(0, 7) === month) {
      overtime += now.overtime - before.overtime; weekend += now.weekend - before.weekend;
      overtimeMinutes += now.overtimeMinutes - before.overtimeMinutes; weekendMinutes += now.weekendMinutes - before.weekendMinutes;
    } else late += now.overtime + now.weekend - before.overtime - before.weekend;
  });
  overtime = Math.round(overtime); weekend = Math.round(weekend); late = Math.round(late);

  var added = { Bonus: 0, Arrears: 0, 'Advance or loan recovery': 0, 'Late unpaid leave': 0 };
  b.adjustments.forEach(function (a) { if (a.UserID === id && a.Month === month) added[a.Type] += Number(a.Amount); });
  var lateUnpaid = Math.round(added['Late unpaid leave']);
  var arrears = late + Math.round(added.Arrears), bonus = Math.round(added.Bonus), recovery = Math.round(added['Advance or loan recovery']);
  var basic = Math.round(fixed * s.basicPercent / 100), hra = Math.round(fixed * s.hraPercent / 100);
  var gross = fixed + overtime + weekend + arrears + bonus;
  var earned = gross - unpaid - lateUnpaid;

  // Statutory wages: basic plus special allowance (HRA and overtime are excluded), and never under half of total pay.
  var detail = b.detail[id] || {};
  var share = 1 - s.hraPercent / 100;
  var wages = Math.max((fixed - unpaid) * share, (fixed - unpaid + overtime + weekend + late) / 2);
  var pfWages = detail.PF === 'N' ? 0 : Math.round(Math.min(wages, s.pfCeiling));
  var pf = Math.round(pfWages * s.pfRate / 100);
  // ESI: decided by the wage at the start of the contribution period, or now if it is within the limit.
  var half = halfStart_(month);
  var first = (b.pay[id] || [{ EffectiveFrom: end }])[0].EffectiveFrom;
  var startDay = [half + '-01', u.JoinDate, first].sort()[2];
  var monthly = salaryOn_(b, id, u.ExitDate && u.ExitDate < end ? u.ExitDate : end);
  var insured = detail.ESI !== 'N' && monthly > 0 && (monthly * share <= s.esiCeiling || salaryOn_(b, id, startDay) * share <= s.esiCeiling);
  var esiWages = insured ? Math.round(wages) : 0;
  var esi = Math.ceil(round_(esiWages * s.esiRate / 100));

  // Professional tax: the half-year's tax spread evenly over its months.
  var mine = b.slips.filter(function (x) { return x.UserID === id; });
  var sum = function (rows, k) { return rows.reduce(function (t, x) { return t + Number(x[k]); }, 0); };
  var inHalf = mine.filter(function (x) { return x.Month >= half && x.Month < month; });
  var leaving = !!u.ExitDate && u.ExitDate <= end;
  var left = leaving ? 0 : halfMonthsLeft_(month);
  var halfIncome = sum(inHalf, 'Gross') - sum(inHalf, 'UnpaidLeave') + earned + left * monthly;
  var halfTax = slabRate_(s.ptSlabs, halfIncome);
  var pt = detail.PT === 'N' || earned <= 0 ? 0 : Math.max(0, Math.round(halfTax * (inHalf.length + 1) / (inHalf.length + 1 + left)) - sum(inHalf, 'PT'));

  // Income tax: tax on the whole year's expected salary, less what is already deducted, over the months left.
  var year = yearOf_(month);
  var inYear = mine.filter(function (x) { return yearOf_(x.Month) === year && x.Month < month; });
  var prior = detail.PriorYear === year;
  var yearIncome = (prior ? Number(detail.PriorIncome) || 0 : 0) + sum(inYear, 'Gross') - sum(inYear, 'UnpaidLeave') + earned;
  var ahead = leaving ? 0 : monthsAfter_(month);
  for (var m = nextMonth_(month), i = 0; i < ahead; i++, m = nextMonth_(m)) yearIncome += salaryOn_(b, id, monthEnd_(m + '-01'));
  var yearTax = yearTax_(yearIncome, s);
  var deducted = (prior ? Number(detail.PriorTDS) || 0 : 0) + sum(inYear, 'TDS');
  var tds = Math.max(0, Math.round((yearTax - deducted) / (ahead + 1)));

  var deductions = pf + esi + pt + tds + unpaid + lateUnpaid + recovery;
  return {
    row: {
      Month: month, UserID: id, Name: u.Name, Designation: u.Designation, Team: u.Team, Salary: monthly, WorkingDays: days.length, PaidDays: employedDays - unpaidDays, UnpaidDays: unpaidDays,
      Basic: basic, HRA: hra, Special: fixed - basic - hra, Overtime: overtime, OvertimeHours: round_(overtimeMinutes / 60), Weekend: weekend, WeekendHours: round_(weekendMinutes / 60), Arrears: arrears, Bonus: bonus, Gross: gross,
      PF: pf, ESI: esi, PT: pt, TDS: tds, UnpaidLeave: unpaid + lateUnpaid, Recovery: recovery, Deductions: deductions, Net: gross - deductions,
      PFWages: pfWages, ESIWages: esiWages, EmployerPF: pf, EmployerPFOther: Math.round(pfWages * s.pfOtherRate / 100), EmployerESI: Math.ceil(round_(esiWages * s.esiEmployerRate / 100)), YearIncome: yearIncome, YearTax: yearTax
    },
    absent: absent, paidNow: paidNow
  };
}

/** Everyone who should be paid in a month, admins with no salary left out. */
function payRun_(b, month) {
  var end = monthEnd_(month + '-01');
  return b.users.filter(function (u) {
    if (!(b.pay[u.UserID] || []).some(function (r) { return r.EffectiveFrom <= end; }) || u.JoinDate > end) return false;
    if (!u.ExitDate || u.ExitDate >= month + '-01') return true;
    // Someone who has left is still paid for time approved, or amounts added, after they went.
    return b.adjustments.some(function (a) { return a.UserID === u.UserID && a.Month === month; }) ||
      (b.entryDays[u.UserID] || []).some(function (d) { return b.entries[u.UserID + d].some(function (e) { return !e.PaidIn; }); });
  }).map(function (u) { return slip_(b, u, month); });
}

/* ---------- Payroll: screens and actions ---------- */

function lastLocked_() { return read_('Payroll Months').reduce(function (max, r) { return r.Month > max ? r.Month : max; }, ''); }
/** The one month that can still be changed and locked next. */
function openMonth_() { var last = lastLocked_(); return last ? nextMonth_(last) : settings_().payrollStart; }

function slipView_(row, detail, firm) {
  var v = {};
  TABLES['Salary Slips'].forEach(function (k) { v[k] = ['Month', 'UserID', 'Name', 'Designation', 'Team'].indexOf(k) >= 0 ? row[k] : Number(row[k]); });
  v.fixed = v.Basic + v.HRA + v.Special;
  v.variable = v.Overtime + v.Weekend + v.Arrears + v.Bonus;
  v.pan = detail ? detail.PAN : ''; v.uan = detail ? detail.UAN : ''; v.bank = detail ? detail.Bank : '';
  return v;
}

function firm_() { var s = settings_(); return { name: s.firmName, address: s.firmAddress }; }

function payroll_(data) {
  var b = book_();
  var open = openMonth_();
  var month = data.month ? month_(data.month) : open <= today_().slice(0, 7) ? open : lastLocked_() || open;
  if (month < b.settings.payrollStart) fail_('Payroll in this app starts from ' + b.settings.payrollStart + '.');
  if (month > open) fail_('Lock ' + open + ' before opening a later month.');
  var locked = b.locked[month];
  var names = names_();
  var result = {
    month: month, open: open, start: b.settings.payrollStart, locked: !!locked, lockedAt: locked ? locked.LockedAt : '', lockedBy: locked ? names[locked.LockedBy] || '' : '', firm: firm_(),
    adjustments: b.adjustments.filter(function (a) { return a.Month === month; }).map(function (a) { return { id: a.ID, userId: a.UserID, name: names[a.UserID], type: a.Type, amount: Number(a.Amount), note: a.Note, by: names[a.AddedBy] || '' }; }),
    types: Object.keys(ADJUSTMENTS).slice(0, 3), warnings: [], absent: []
  };
  if (locked) {
    result.slips = b.slips.filter(function (x) { return x.Month === month; }).map(function (x) { return slipView_(x, b.detail[x.UserID]); });
    return result;
  }
  var run = payRun_(b, month);
  result.slips = run.map(function (x) { return slipView_(x.row, b.detail[x.row.UserID]); });
  run.forEach(function (x) { x.absent.forEach(function (d) { result.absent.push({ userId: x.row.UserID, name: x.row.Name, date: d }); }); });
  result.unpaid = b.leave.filter(function (r) { return r.Status === 'Approved' && r.Type === UNPAID && r.Reason === MARKED_UNPAID && r.From.slice(0, 7) === month; }).map(function (r) { return { id: r.ID, name: names[r.UserID], date: r.From }; });
  result.canLock = today_() >= lastWorkingDay_(b, month);
  result.lockFrom = lastWorkingDay_(b, month);
  result.warnings = payrollWarnings_(b, month, result, names);
  return result;
}

function lastWorkingDay_(b, month) { var d = monthDays_(b, month); return d[d.length - 1]; }

function payrollWarnings_(b, month, result, names) {
  var out = [];
  var end = monthEnd_(month + '-01');
  var waiting = b.timesheet.filter(function (e) { return e.Date <= end && !e.PaidIn && e.Status !== 'Approved'; });
  var people = function (list) { var ids = Object.keys(groupBy_(list, 'UserID')); return ids.length + (ids.length === 1 ? ' person' : ' people') + ' (' + ids.slice(0, 4).map(function (id) { return names[id]; }).join(', ') + (ids.length > 4 ? ' and others' : '') + ')'; };
  var submitted = waiting.filter(function (e) { return e.Status === 'Submitted'; }), drafts = waiting.filter(function (e) { return e.Status !== 'Submitted'; });
  if (submitted.length) out.push(submitted.length + ' time entries of ' + people(submitted) + ' are still waiting for approval. If approved after locking, their overtime and weekend pay go into the next month as arrears.');
  if (drafts.length) out.push(drafts.length + ' time entries of ' + people(drafts) + ' have not been submitted.');
  var leave = b.leave.filter(function (r) { return r.Status === 'Pending' && r.From <= end; });
  if (leave.length) out.push(leave.length + ' leave requests of ' + people(leave) + ' are not decided.');
  if (result.absent.length) out.push(result.absent.length + ' absences have no leave request. They are paid unless you mark them unpaid below.');
  b.users.forEach(function (u) { if (u.Status === 'Active' && u.Role !== 'Admin' && !b.pay[u.UserID]) out.push(u.Name + ' has no salary set and will not be paid.'); });
  result.slips.forEach(function (x) {
    if (x.Net < 0) out.push(x.Name + ' has deductions greater than pay. Reduce the recovery before locking.');
    else if (x.Deductions - x.UnpaidLeave > (x.Gross - x.UnpaidLeave) / 2) out.push(x.Name + ' has deductions above half of wages, the usual legal limit. Please check.');
    if (x.YearIncome > 5000000) out.push(x.Name + ' has yearly income above 50 lakh. Surcharge is not included in the tax shown.');
  });
  return out;
}

function needOpenMonth_(month) {
  if (month !== openMonth_()) fail_('Only the open month, ' + openMonth_() + ', can be changed.');
}

function saveAdjustment_(data, admin) {
  var month = month_(data.month);
  needOpenMonth_(month);
  var u = find_(read_('Users'), 'UserID', String(data.userId || ''));
  if (!u) fail_('Select the employee.');
  if (Object.keys(ADJUSTMENTS).slice(0, 3).indexOf(data.type) < 0) fail_('Select the type.');
  var amount = Math.round(number_(data.amount, 'Amount', 1, 10000000));
  var note = text_(data.note, 200);
  if (!note) fail_('Enter a note, so the entry can be explained later.');
  append_('Adjustments', [{ ID: newId_('J'), UserID: u.UserID, Month: month, Type: data.type, Amount: amount, Note: note, AddedBy: admin.UserID, AddedAt: now_() }]);
  audit_(admin, 'Payroll entry added', u.UserID + ' ' + u.Name, month + ', ' + data.type + ', Rs ' + amount + '. ' + note);
  return {};
}

function deleteAdjustment_(data, admin) {
  var a = find_(read_('Adjustments'), 'ID', String(data.id || ''));
  if (!a) fail_('Entry not found.');
  needOpenMonth_(a.Month);
  if (a.Type === 'Late unpaid leave') fail_('This entry comes from approved leave and cannot be removed.');
  remove_('Adjustments', a);
  audit_(admin, 'Payroll entry removed', a.UserID, a.Month + ', ' + a.Type + ', Rs ' + a.Amount);
  return {};
}

var MARKED_UNPAID = 'Absent without leave, marked unpaid';
/** Turns an absence with no leave request into one day of approved unpaid leave. */
function markUnpaid_(data, admin) {
  var date = date_(data.date, 'date');
  needOpenMonth_(date.slice(0, 7));
  var u = find_(read_('Users'), 'UserID', String(data.userId || ''));
  if (!u || isOff_(date) || date >= today_() || !employed_(u, date)) fail_('That is not an absence.');
  if (read_('Attendance').some(function (r) { return r.UserID === u.UserID && r.Date === date; })) fail_('This person was present on that date.');
  if (read_('Leave').some(function (r) { return r.UserID === u.UserID && (r.Status === 'Approved' || r.Status === 'Pending') && r.From <= date && r.To >= date; })) fail_('There is already a leave request for that date.');
  append_('Leave', [{ ID: newId_('L'), UserID: u.UserID, Type: UNPAID, From: date, To: date, Days: 1, Reason: MARKED_UNPAID, Status: 'Approved', SubmittedAt: now_(), DecidedBy: admin.UserID, DecidedAt: now_(), Note: '' }]);
  audit_(admin, 'Absence marked unpaid', u.UserID + ' ' + u.Name, date);
  return {};
}

/** Unpaid leave approved after its month was locked is recovered in the open month. */
function lateUnpaid_(actor, u, request) {
  var locked = lastLocked_();
  if (!locked || request.From.slice(0, 7) > locked) return;
  var b = book_();
  var days = dateRange_(request.From, request.To).filter(function (d) {
    return d.slice(0, 7) <= locked && d.slice(0, 7) >= b.settings.payrollStart && employed_(u, d) && monthDays_(b, d.slice(0, 7)).indexOf(d) >= 0 && leaveOn_(b, u, d);
  });
  var amount = Math.round(days.reduce(function (t, d) { return t + dayPay_(b, u, d); }, 0));
  if (!amount) return;
  append_('Adjustments', [{ ID: newId_('J'), UserID: u.UserID, Month: nextMonth_(locked), Type: 'Late unpaid leave', Amount: amount, Note: days.length + ' day(s) from ' + days[0] + ', approved after that month was locked', AddedBy: actor.UserID, AddedAt: now_() }]);
}

function lockPayroll_(data, admin) {
  var month = month_(data.month);
  needOpenMonth_(month);
  var b = book_();
  if (today_() < lastWorkingDay_(b, month)) fail_('This month can be locked from ' + lastWorkingDay_(b, month) + ', its last working day.');
  var run = payRun_(b, month);
  if (!run.length) fail_('There is nobody to pay in this month.');
  var short = run.filter(function (x) { return x.row.Net < 0; })[0];
  if (short) fail_(short.row.Name + ' has deductions greater than pay. Correct this first.');
  if (Math.round(Number(data.net)) !== run.reduce(function (t, x) { return t + x.row.Net; }, 0)) fail_('The figures have changed since you opened this page. Please check them again.');
  lockRun_(b, month, run, admin.UserID, now_());
  append_('Salary Slips', run.map(function (x) { return x.row; }));
  append_('Payroll Months', [b.locked[month]]);
  var paid = run.reduce(function (list, x) { return list.concat(x.paidNow); }, []);
  if (paid.length) writeColumn_('Timesheet', 'PaidIn');
  audit_(admin, 'Payroll locked', month, run.length + ' salary slips released');
  return { count: run.length };
}

/** Marks a run as paid in the book: rules kept, and every entry it paid stamped with the month. */
function lockRun_(b, month, run, by, at) {
  var row = { Month: month, LockedBy: by, LockedAt: at, Rules: JSON.stringify(rulesFor_(b, month)) };
  b.months.push(row);
  b.locked[month] = row;
  run.forEach(function (x) { b.slips.push(x.row); x.paidNow.forEach(function (e) { e.PaidIn = month; }); });
}

function exportPayroll_(data, admin) {
  var month = month_(data.month);
  withLock_(function () { audit_(admin, 'Payroll downloaded', month, data.format === 'PDF' ? 'Salary slips' : 'Register'); });
  return {};
}

/* ---------- Salaries ---------- */

function salary_(data) {
  var u = find_(read_('Users'), 'UserID', String(data.id || ''));
  if (!u) fail_('User not found.');
  var names = names_();
  var d = find_(read_('Pay Details'), 'UserID', u.UserID) || {};
  return {
    id: u.UserID, name: u.Name, open: openMonth_(), year: yearOf_(today_()),
    history: read_('Salaries').filter(function (r) { return r.UserID === u.UserID; }).sort(newestFirst_('EffectiveFrom')).map(function (r) { return { from: r.EffectiveFrom, monthly: Number(r.Monthly), reason: r.Reason, by: names[r.SetBy] || '', at: r.SetAt, seen: r.SeenAt }; }),
    details: { pf: d.PF !== 'N', esi: d.ESI !== 'N', pt: d.PT !== 'N', pan: d.PAN || '', uan: d.UAN || '', bank: d.Bank || '', priorYear: d.PriorYear || '', priorIncome: d.PriorIncome || '', priorTds: d.PriorTDS || '' }
  };
}

function saveSalary_(data, admin) {
  var u = find_(read_('Users'), 'UserID', String(data.id || ''));
  if (!u) fail_('User not found.');
  var monthly = Math.round(number_(data.monthly, 'Monthly salary', 1, 10000000));
  var from = date_(data.from, 'effective date');
  var reason = text_(data.reason, 200);
  if (from < u.JoinDate) fail_('The effective date is before the joining date.');
  if (from.slice(0, 7) < openMonth_()) fail_('Salaries up to ' + (lastLocked_() || 'the start of this app') + ' are closed. Choose a date from ' + openMonth_() + '-01, and add any difference as Arrears in Payroll.');
  var mine = read_('Salaries').filter(function (r) { return r.UserID === u.UserID; }).sort(newestFirst_('EffectiveFrom'));
  if (mine.length && !reason) fail_('Enter the reason for the change.');
  if (mine.length && from <= mine[0].EffectiveFrom) fail_('There is already a salary effective from ' + mine[0].EffectiveFrom + '. Choose a later date.');
  if (mine.length && Number(mine[0].Monthly) === monthly) fail_('That is the same as the present salary.');
  append_('Salaries', [{ ID: newId_('S'), UserID: u.UserID, EffectiveFrom: from, Monthly: monthly, Reason: reason, SetBy: admin.UserID, SetAt: now_(), SeenAt: mine.length ? '' : 'First salary' }]);
  audit_(admin, 'Salary changed', u.UserID + ' ' + u.Name, (mine.length ? 'Rs ' + mine[0].Monthly : 'None') + ' to Rs ' + monthly + ' from ' + from + (reason ? '. ' + reason : ''));
  return {};
}

function savePayDetails_(data, admin) {
  var u = find_(read_('Users'), 'UserID', String(data.id || ''));
  if (!u) fail_('User not found.');
  var pan = text_(data.pan, 10).toUpperCase();
  if (pan && !/^[A-Z]{5}\d{4}[A-Z]$/.test(pan)) fail_('The PAN must look like ABCDE1234F.');
  var uan = text_(data.uan, 12);
  if (uan && !/^\d{12}$/.test(uan)) fail_('The UAN must have 12 digits.');
  var d = find_(read_('Pay Details'), 'UserID', u.UserID);
  var isNew = !d;
  if (isNew) d = { UserID: u.UserID };
  d.PF = data.pf ? 'Y' : 'N'; d.ESI = data.esi ? 'Y' : 'N'; d.PT = data.pt ? 'Y' : 'N';
  d.PAN = pan; d.UAN = uan; d.Bank = text_(data.bank, 60);
  d.PriorIncome = Math.round(number_(data.priorIncome || 0, 'Salary already paid', 0, 100000000));
  d.PriorTDS = Math.round(number_(data.priorTds || 0, 'Tax already deducted', 0, 100000000));
  d.PriorYear = yearOf_(settings_().payrollStart);
  if (isNew) append_('Pay Details', [d]); else update_('Pay Details', d);
  audit_(admin, 'Pay details changed', u.UserID + ' ' + u.Name, 'PF ' + d.PF + ', ESI ' + d.ESI + ', professional tax ' + d.PT);
  return {};
}

/** The pop-up for a salary change the employee has not seen yet. Only their own. */
function salaryNotice_(user) {
  var mine = read_('Salaries').filter(function (r) { return r.UserID === user.UserID; }).sort(newestFirst_('EffectiveFrom'));
  if (mine.length < 2 || mine[0].SeenAt) return null;
  return { from: mine[0].EffectiveFrom, monthly: Number(mine[0].Monthly), previous: Number(mine[1].Monthly), reason: mine[0].Reason };
}
function seenSalary_(data, user) {
  var list = read_('Salaries').filter(function (r) { return r.UserID === user.UserID && !r.SeenAt; });
  list.forEach(function (r) { r.SeenAt = now_(); });
  updateMany_('Salaries', list);
  return {};
}

/** The signed-in person's own pay: slips already released, and an estimate for the open month. */
function myPay_(data, user) {
  var b = book_();
  var detail = b.detail[user.UserID];
  var open = openMonth_();
  var mine = (b.pay[user.UserID] || []).slice().reverse();
  var u = find_(b.users, 'UserID', user.UserID);
  var current = null;
  if (mine.length && open <= today_().slice(0, 7)) {
    current = slipView_(slip_(b, u, open).row, detail);
    current.waiting = round_(b.timesheet.filter(function (e) { return e.UserID === user.UserID && e.Date.slice(0, 7) <= open && !e.PaidIn && e.Status !== 'Approved'; }).reduce(function (t, e) { return t + minutesOf_(e); }, 0) / 60);
  }
  return {
    firm: firm_(), current: current, today: today_(), salary: salaryOn_(b, user.UserID, today_()),
    history: mine.map(function (r) { return { from: r.EffectiveFrom, monthly: Number(r.Monthly), reason: r.Reason }; }),
    slips: b.slips.filter(function (x) { return x.UserID === user.UserID; }).sort(newestFirst_('Month')).map(function (x) { return slipView_(x, detail); })
  };
}

/* ---------- Time and cost report ----------
 * Each line is one person's time on one job on one day. The day's fixed pay is spread
 * over the standard hours: booked hours carry their share, and the rest shows as
 * "Time not booked", so the total always equals what the firm paid for those days.
 */

var GROUPS_ = {
  client: 'Client', dept: 'Department', head: 'Work', year: 'Financial year', person: 'Employee', team: 'Employee\'s department', month: 'Month', type: 'Chargeable or not'
};
var OWN_TIME = 'Firm (no client)';
var MEASURES_ = ['hours', 'chargeable', 'overtime', 'weekend'];
var COSTS_ = ['fixedCost', 'overtimeCost', 'weekendCost', 'cost'];

function reportLines_(b, people, from, to) {
  var today = today_();
  var last = to < today ? to : today;
  var labels = labels_();
  var internal = labels.department(INTERNAL_DEPT);
  var lines = [];
  if (from > last) return lines;
  people.forEach(function (u) {
    dateRange_(from, last).forEach(function (d) {
      var entries = b.entries[u.UserID + d];
      if (!entries && (!employed_(u, d) || d === today)) return;
      var month = d.slice(0, 7);
      var rules = rulesFor_(b, month);
      var off = isOff_(d, rules.holidays);
      if (off && !entries) return;
      var add = function (x) {
        x.person = u.Name; x.userId = u.UserID; x.team = u.Team; x.month = month; x.date = d;
        x.type = x.leave ? 'Leave' : x.client === OWN_TIME ? 'Non-chargeable' : 'Chargeable';
        x.chargeable = x.type === 'Chargeable' ? x.minutes : 0;
        x.cost = x.fixedCost + x.overtimeCost + x.weekendCost;
        lines.push(x);
      };
      var none = function (head, minutes, cost, leave) {
        add({ client: OWN_TIME, clientId: '', dept: internal, deptId: INTERNAL_DEPT, head: head, headId: '', year: '-', minutes: minutes, overtime: 0, weekend: 0, fixedCost: cost, overtimeCost: 0, weekendCost: 0, leave: leave, unbooked: true });
      };
      var standard = Math.round(rules.standardHours * 60);
      var day = off || !employed_(u, d) ? 0 : dayPay_(b, u, d);
      var away = off ? null : leaveOn_(b, u, d);
      if (away) return none(away.Type === UNPAID ? 'Unpaid leave' : 'Paid leave', standard, away.Type === UNPAID ? 0 : day, true);
      var booked = 0;
      if (entries) extraPay_(b, u, d, entries).parts.forEach(function (x) {
        var e = x.entry;
        booked += x.normal;
        add({
          client: e.ClientID ? labels.client(e.ClientID) : OWN_TIME, clientId: e.ClientID, dept: labels.department(e.DeptID), deptId: e.DeptID, head: labels.head(e.HeadID), headId: (headOf_(e.HeadID) || {}).ID, year: e.Year || '-',
          minutes: minutesOf_(e), overtime: x.overtime, weekend: x.weekend, fixedCost: day * x.normal / standard, overtimeCost: x.overtimePay, weekendCost: x.weekendPay, entry: e
        });
      });
      if (!off && booked < standard) none('Time not booked', standard - booked, day * (standard - booked) / standard, false);
    });
  });
  return lines;
}

/** Reads and checks what the person asked for. */
function reportSetup_(data) {
  var from = date_(data.from, 'From date'), to = date_(data.to, 'To date');
  if (to < from) fail_('The To date cannot be before the From date.');
  if (dayCount_(from, to) > MAX_REPORT_DAYS) fail_('Please choose a period of one year or less.');
  var groups = (Array.isArray(data.groups) ? data.groups : []).filter(function (g, i, a) { return Object.prototype.hasOwnProperty.call(GROUPS_, g) && a.indexOf(g) === i; }).slice(0, 4);
  var f = data.filters && typeof data.filters === 'object' ? data.filters : {};
  return {
    from: from, to: to, groups: groups.length ? groups : ['client'], ownTime: data.ownTime !== false,
    filters: { client: text_(f.client, 40), dept: text_(f.dept, 40), head: text_(f.head, 40), year: text_(f.year, 10), person: text_(f.person, 20), team: text_(f.team, 60) }
  };
}

function timeReport_(data, user) { return buildTimeReport_(reportSetup_(data), user, false); }

function exportTimeReport_(data, user) {
  var setup = reportSetup_(data);
  var format = data.format === 'PDF' ? 'PDF' : 'Excel';
  var result = buildTimeReport_(setup, user, format === 'Excel');
  withLock_(function () { audit_(user, 'Time report downloaded', format, setup.from + ' to ' + setup.to + ', by ' + setup.groups.join(', ')); });
  return result;
}

function buildTimeReport_(setup, user, withDetail) {
  var admin = user.Role === 'Admin';
  var b = book_();
  var allowed = scope_(user);
  if (!admin) allowed = allowed.concat(b.users.filter(function (u) { return u.UserID === user.UserID; }));   // a manager's own hours belong in the team's picture
  var f = setup.filters;
  var people = allowed.filter(function (u) { return (!f.person || u.UserID === f.person) && (!f.team || u.Team === f.team); });
  var byWork = f.client || f.dept || f.head || f.year;
  var lines = reportLines_(b, people, setup.from, setup.to).filter(function (x) {
    if (!setup.ownTime && x.client === OWN_TIME) return false;
    if (byWork && x.unbooked) return false;
    return (!f.client || x.clientId === f.client) && (!f.dept || x.deptId === f.dept) && (!f.head || x.headId === f.head) && (!f.year || x.year === f.year);
  });
  var keys = MEASURES_.concat(admin ? COSTS_ : []);
  var blank = function () { var t = { available: 0 }; keys.forEach(function (k) { t[k] = 0; }); return t; };
  var add = function (t, x) { t.available += x.leave ? 0 : x.minutes; t.hours += x.minutes; t.chargeable += x.chargeable; t.overtime += x.overtime; t.weekend += x.weekend; if (admin) COSTS_.forEach(function (k) { t[k] += x[k]; }); };
  var finish = function (t) {
    MEASURES_.forEach(function (k) { t[k] = round_(t[k] / 60); });
    if (admin) COSTS_.forEach(function (k) { t[k] = round_(t[k]); });
    // Chargeable hours against all hours paid for, leave left out. Meaningless once work or client filters hide the rest.
    t.utilisation = t.available && !byWork && setup.ownTime ? Math.round(t.chargeable / (t.available / 60) * 1000) / 10 : null;
    delete t.available;
    return t;
  };
  var total = blank(), map = {};
  lines.forEach(function (x) {
    var names = setup.groups.map(function (g) { return x[g]; });
    var key = JSON.stringify(names.concat(setup.groups.indexOf('person') >= 0 ? [x.userId] : []));
    if (!map[key]) { map[key] = blank(); map[key].names = names; }
    add(map[key], x);
    add(total, x);
  });
  var waiting = index_(people, 'UserID');
  var departments = read_('Departments'), own = departmentOf_(user);
  var labels = labels_();
  var visible = departments.filter(function (d) { return admin || d.ID === INTERNAL_DEPT || (own && d.ID === own.ID); });
  var result = {
    from: setup.from, to: setup.to, setup: setup, generatedAt: now_(), generatedBy: user.Name, firm: firm_(), costs: admin,
    rows: Object.keys(map).map(function (k) { return finish(map[k]); }).sort(function (x, y) {
      for (var i = 0; i < x.names.length; i++) if (x.names[i] !== y.names[i]) return x.names[i] === OWN_TIME ? 1 : y.names[i] === OWN_TIME ? -1 : x.names[i] < y.names[i] ? -1 : 1;
      return 0;
    }),
    total: finish(total),
    waiting: round_(b.timesheet.reduce(function (t, e) { return waiting[e.UserID] && e.Date >= setup.from && e.Date <= setup.to && e.Status !== 'Approved' ? t + minutesOf_(e) : t; }, 0) / 60),
    options: {
      groups: GROUPS_, clients: read_('Clients').map(function (c) { return { value: c.ID, label: c.Name }; }).sort(function (x, y) { return x.label < y.label ? -1 : 1; }),
      departments: visible.map(function (d) { return { value: d.ID, label: d.Name }; }),
      heads: read_('Work Heads').filter(function (h) { return !h.MergedInto && visible.some(function (d) { return d.ID === h.DeptID; }); }).map(function (h) { return { value: h.ID, label: h.Name, dept: h.DeptID }; }),
      years: read_('Financial Years').map(function (y) { return y.Year; }).sort().reverse(), people: allowed.map(function (u) { return { value: u.UserID, label: u.Name, team: u.Team }; }),
      teams: allowed.map(function (u) { return u.Team; }).filter(function (t, i, a) { return a.indexOf(t) === i; })
    },
    saved: read_('Saved Reports').filter(function (r) { return r.UserID === user.UserID; }).map(function (r) { return { id: r.ID, name: r.Name, setup: JSON.parse(r.Setup) }; }),
    budget: budgetRows_(b, user, setup, labels)
  };
  if (withDetail) result.detail = lines.map(function (x) {
    var d = { date: x.date, userId: x.userId, person: x.person, team: x.team, client: x.client, dept: x.dept, head: x.head, year: x.year, from: x.entry ? x.entry.From : '', to: x.entry ? x.entry.To : '', hours: round_(x.minutes / 60), overtime: round_(x.overtime / 60), weekend: round_(x.weekend / 60), type: x.type, note: x.entry ? x.entry.Note : '' };
    if (admin) d.cost = round_(x.cost);
    return d;
  });
  return result;
}

/** Budgeted against approved hours to date, for work worked on or due in the period. */
function budgetRows_(b, user, setup, labels) {
  var f = setup.filters;
  var hours = {}, active = {};
  b.timesheet.forEach(function (e) {
    if (!e.WorkID) return;
    var h = hours[e.WorkID] = hours[e.WorkID] || { approved: 0, waiting: 0 };
    h[e.Status === 'Approved' ? 'approved' : 'waiting'] += minutesOf_(e);
    if (e.Date >= setup.from && e.Date <= setup.to) active[e.WorkID] = true;
  });
  var teams = index_(b.users, 'UserID');
  return read_('Work').filter(function (w) {
    if (!runsWork_(user, w) || !w.AssigneeID || w.Status === 'Cancelled' || !Number(w.BudgetHours)) return false;
    if (!active[w.ID] && !(w.DueDate >= setup.from && w.DueDate <= setup.to)) return false;
    return (!f.client || w.ClientID === f.client) && (!f.dept || w.DeptID === f.dept) && (!f.head || (headOf_(w.HeadID) || {}).ID === f.head) && (!f.year || w.Year === f.year) && (!f.person || w.AssigneeID === f.person) && (!f.team || (teams[w.AssigneeID] || {}).Team === f.team);
  }).map(function (w) {
    var h = hours[w.ID] || { approved: 0, waiting: 0 };
    var budget = Number(w.BudgetHours), used = round_(h.approved / 60);
    return { client: labels.client(w.ClientID), head: labels.head(w.HeadID), year: w.Year, person: labels.person(w.AssigneeID), due: w.DueDate, status: w.Status, budget: budget, used: used, waiting: round_(h.waiting / 60), left: round_(budget - used), percent: Math.round(used / budget * 100) };
  }).sort(function (x, y) { return y.percent - x.percent; });
}

function saveReport_(data, user) {
  var name = text_(data.name, 60);
  if (!name) fail_('Enter a name for this report.');
  var setup = reportSetup_(data.setup || {});
  setup.period = text_(data.setup.period, 20);
  setup.columns = (Array.isArray(data.setup.columns) ? data.setup.columns : []).filter(function (c) { return MEASURES_.concat(COSTS_, 'utilisation').indexOf(c) >= 0; });
  var mine = read_('Saved Reports').filter(function (r) { return r.UserID === user.UserID; });
  var same = find_(mine, 'Name', name);
  if (!same && mine.length >= 20) fail_('You can keep up to 20 saved reports. Delete one first.');
  if (same) { same.Setup = JSON.stringify(setup); update_('Saved Reports', same); }
  else append_('Saved Reports', [{ ID: newId_('V'), UserID: user.UserID, Name: name, Setup: JSON.stringify(setup) }]);
  return {};
}
function deleteReport_(data, user) {
  var r = find_(read_('Saved Reports'), 'ID', String(data.id || ''));
  if (!r || r.UserID !== user.UserID) fail_('Saved report not found.');
  remove_('Saved Reports', r);
  return {};
}

/* ---------- Admin: users, settings, audit log ---------- */

function users_() {
  var b = { pay: groupBy_(read_('Salaries'), 'UserID') };
  Object.keys(b.pay).forEach(function (k) { b.pay[k].sort(function (x, y) { return x.EffectiveFrom < y.EffectiveFrom ? -1 : 1; }); });
  return {
    teams: officeTeams_(),
    users: read_('Users').map(function (u) {
      return { salary: salaryOn_(b, u.UserID, today_()), id: u.UserID, name: u.Name, role: u.Role, team: u.Team, managerId: u.ManagerID, designation: u.Designation, status: u.Status, joinDate: u.JoinDate };
    })
  };
}

function saveUser_(data, admin) {
  var users = read_('Users');
  var isNew = !data.id;
  var user = isNew ? null : find_(users, 'UserID', String(data.id));
  if (!isNew && !user) fail_('User not found.');
  var name = text_(data.name, 80);
  var designation = text_(data.designation, 80);
  var role = data.role;
  var status = isNew ? 'Active' : data.status;
  if (!name) fail_('Enter the name.');
  if (ALL_.indexOf(role) < 0) fail_('Select a role.');
  if (status !== 'Active' && status !== 'Inactive') fail_('Select a status.');
  var joinDate = date_(data.joinDate, 'Joining date');
  var team;
  var managerId = '';
  if (role === 'Staff') {
    var manager = find_(users, 'UserID', String(data.managerId || ''));
    if (!manager || manager.Role !== 'Manager' || (manager.Status !== 'Active' && status === 'Active')) fail_('Select an active manager for this staff member.');
    if (user && manager.UserID === user.UserID) fail_('A person cannot be their own manager.');
    managerId = manager.UserID;
    team = manager.Team;
  } else {
    team = String(data.team || '');
    if (officeTeams_().indexOf(team) < 0) fail_('Select a department.');
  }
  if (user) {
    if (user.UserID === admin.UserID && (role !== 'Admin' || status !== 'Active')) fail_('You cannot remove your own admin access.');
    var reports = users.filter(function (u) { return u.ManagerID === user.UserID && u.Status === 'Active'; });
    if (reports.length && (role !== 'Manager' || status !== 'Active')) fail_('Move this manager\'s ' + reports.length + ' staff to another manager first.');
  }
  var salary = isNew && data.salary !== '' && data.salary !== undefined ? Math.round(number_(data.salary, 'Monthly salary', 1, 10000000)) : 0;
  if (isNew && role !== 'Admin' && !salary) fail_('Enter the monthly salary.');
  var temporary = '';
  if (isNew) {
    var highest = users.reduce(function (max, u) { return Math.max(max, Number(u.UserID.replace(/\D/g, '')) || 0); }, 0);
    temporary = randomPassword_();
    user = { UserID: 'EMP' + ('000' + (highest + 1)).slice(-Math.max(3, String(highest + 1).length)), PasswordHash: hashPassword_(temporary), MustChange: 'Y', ExitDate: '' };
  }
  var before = isNew ? null : [user.Name, user.Role, user.Team, user.ManagerID, user.Designation, user.Status, user.JoinDate];
  if (status === 'Inactive' && user.Status !== 'Inactive') user.ExitDate = today_();
  if (status === 'Active') user.ExitDate = '';
  user.Name = name;
  user.Role = role;
  user.Team = team;
  user.ManagerID = managerId;
  user.Designation = designation;
  user.Status = status;
  user.JoinDate = joinDate;
  if (isNew) {
    append_('Users', [user]);
    if (salary) append_('Salaries', [{ ID: newId_('S'), UserID: user.UserID, EffectiveFrom: joinDate, Monthly: salary, Reason: 'Joining salary', SetBy: admin.UserID, SetAt: now_(), SeenAt: 'First salary' }]);
    audit_(admin, 'User created', user.UserID, name + ', ' + role + ', ' + team);
  } else {
    update_('Users', user);
    var moved = users.filter(function (u) { return u.ManagerID === user.UserID && u.Team !== team; });
    moved.forEach(function (u) { u.Team = team; });
    updateMany_('Users', moved);
    var after = [name, role, team, managerId, designation, status, joinDate];
    var labels = ['Name', 'Role', 'Department', 'Manager', 'Designation', 'Status', 'Joining date'];
    var changes = labels.map(function (label, i) { return before[i] === after[i] ? '' : label + ': ' + (before[i] || 'none') + ' to ' + (after[i] || 'none'); }).filter(Boolean);
    audit_(admin, 'User updated', user.UserID, changes.join('; ') || 'No change');
  }
  return { id: user.UserID, temporaryPassword: temporary };
}

function resetPassword_(data, admin) {
  var user = find_(read_('Users'), 'UserID', String(data.id || ''));
  if (!user) fail_('User not found.');
  if (user.UserID === admin.UserID) fail_('Use Change password for your own account.');
  var temporary = randomPassword_();
  user.PasswordHash = hashPassword_(temporary);
  user.MustChange = 'Y';
  update_('Users', user);
  clearFailedLogins_(user.UserID);
  audit_(admin, 'Password reset', user.UserID, '');
  return { id: user.UserID, temporaryPassword: temporary };
}

/** Departments people can belong to. */
function officeTeams_() { return read_('Departments').filter(function (d) { return d.Status === 'Active' && d.Kind !== 'Internal'; }).map(function (d) { return d.Name; }); }

function rawSettings_() {
  var s = {};
  Object.keys(DEFAULT_SETTINGS).forEach(function (k) { s[k] = DEFAULT_SETTINGS[k]; });
  read_('Settings').forEach(function (r) { if (r.Key in s) s[r.Key] = r.Value; });
  return s;
}

function slabs_(text) {
  return text.split('|').map(function (x) { var p = x.split(':'); return { upTo: p[0] === 'above' ? null : Number(p[0]), value: Number(p[1]) }; });
}

/** Holiday dates, worked out once for each reading of the Settings tab. */
var HOLIDAY_MEMO_ = { rows: null, dates: {} };
function holidayDates_() {
  var rows = read_('Settings');
  if (HOLIDAY_MEMO_.rows !== rows) {
    var dates = {};
    rawSettings_().Holidays.split('|').forEach(function (x) { if (x) dates[x.slice(0, 10)] = x.slice(11); });
    HOLIDAY_MEMO_ = { rows: rows, dates: dates };
  }
  return HOLIDAY_MEMO_.dates;
}

function settings_() {
  var s = rawSettings_();
  var n = function (k) { return Number(s[k]); };
  return {
    firmName: s.FirmName, firmAddress: s.FirmAddress, officeStart: s.OfficeStart, officeEnd: s.OfficeEnd, graceMinutes: n('GraceMinutes'), standardHours: n('StandardHours'),
    places: s.Places.split('|'), holidayDates: holidayDates_(), payrollStart: s.PayrollStart, monthDays: n('MonthDays'), overtimeAfter: n('OvertimeAfter'),
    overtimeStaff: n('OvertimeStaff'), overtimeManager: n('OvertimeManager'), weekendRate: n('WeekendRate'), weekendLimit: n('WeekendLimit'),
    basicPercent: n('BasicPercent'), hraPercent: n('HraPercent'), pfRate: n('PFRate'), pfCeiling: n('PFCeiling'), pfOtherRate: n('PFOtherRate'),
    esiRate: n('ESIRate'), esiEmployerRate: n('ESIEmployerRate'), esiCeiling: n('ESICeiling'), ptSlabs: slabs_(s.PTSlabs), taxSlabs: slabs_(s.TaxSlabs),
    standardDeduction: n('StandardDeduction'), rebateLimit: n('RebateLimit'), cessPercent: n('CessPercent')
  };
}

function slabText_(value, label, percent) {
  var last = 0;
  var rows = (Array.isArray(value) ? value : []).map(function (x) { return String(x).replace(/[\s,]/g, '').toLowerCase(); }).filter(Boolean);
  rows.forEach(function (x, i) {
    var m = /^(above|\d+):(\d+(?:\.\d+)?)$/.exec(x);
    if (!m || (m[1] === 'above') !== (i === rows.length - 1)) fail_(label + ': write each line as "income limit : ' + (percent ? 'rate' : 'tax') + '", with "above" on the last line.');
    if (m[1] !== 'above' && Number(m[1]) <= last) fail_(label + ': the limits must rise from line to line.');
    if (percent && Number(m[2]) > 60) fail_(label + ': a rate is too high.');
    last = Number(m[1]);
  });
  if (rows.length < 2) fail_(label + ': enter at least two lines.');
  return rows.join('|');
}

function saveSettings_(data, admin) {
  var time = /^([01]\d|2[0-3]):[0-5]\d$/;
  if (!time.test(data.OfficeStart) || !time.test(data.OfficeEnd) || data.OfficeEnd <= data.OfficeStart) fail_('Enter valid office hours.');
  var limits = {
    GraceMinutes: ['Grace time', 0, 240], StandardHours: ['Standard hours', 0.5, 24], MonthDays: ['Days for the hourly rate', 1, 31], OvertimeAfter: ['Overtime starts after', 0, 240], OvertimeStaff: ['Staff overtime rate', 0, 5], OvertimeManager: ['Manager overtime rate', 0, 5],
    WeekendRate: ['Weekend rate', 0, 5], WeekendLimit: ['Weekend days a month', 0, 10], BasicPercent: ['Basic', 1, 100], HraPercent: ['HRA', 0, 99], PFRate: ['PF rate', 0, 30], PFCeiling: ['PF wage ceiling', 0, 1000000], PFOtherRate: ['Employer PF charges', 0, 10],
    ESIRate: ['ESI rate', 0, 10], ESIEmployerRate: ['Employer ESI rate', 0, 10], ESICeiling: ['ESI wage ceiling', 0, 1000000], StandardDeduction: ['Standard deduction', 0, 1000000], RebateLimit: ['Rebate limit', 0, 10000000], CessPercent: ['Cess', 0, 20]
  };
  var before = rawSettings_();
  var next = { FirmName: text_(data.FirmName, 80), FirmAddress: text_(data.FirmAddress, 200), OfficeStart: data.OfficeStart, OfficeEnd: data.OfficeEnd };
  if (!next.FirmName) fail_('Enter the firm name.');
  Object.keys(limits).forEach(function (k) { next[k] = number_(data[k], limits[k][0], limits[k][1], limits[k][2]); });
  if (next.BasicPercent + next.HraPercent > 100) fail_('Basic and HRA together cannot be more than 100%.');
  var places = list_(data.Places);
  if (!places.length) fail_('Enter at least one place of work.');
  next.Places = places.join('|');
  var holidays = {};
  (Array.isArray(data.Holidays) ? data.Holidays : []).forEach(function (line) {
    line = text_(line, 80).replace(/\|/g, '/');
    if (line) holidays[date_(line.slice(0, 10), 'holiday date, such as 2027-01-26 Republic Day')] = line.slice(10).replace(/^[\s:,-]+/, '') || 'Holiday';
  });
  next.Holidays = Object.keys(holidays).sort().map(function (d) { return d + ' ' + holidays[d]; }).join('|');
  next.PTSlabs = slabText_(data.PTSlabs, 'Professional tax', false);
  next.TaxSlabs = slabText_(data.TaxSlabs, 'Income tax', true);
  next.PayrollStart = before.PayrollStart;
  writeSettings_(next);
  var changes = Object.keys(next).filter(function (k) { return String(before[k]) !== String(next[k]); }).map(function (k) { return k + ': ' + (before[k] || 'none') + ' to ' + (next[k] === '' ? 'none' : next[k]); });
  audit_(admin, 'Settings changed', '', changes.join('; ') || 'No change');
  return publicSettings_();
}

/** The part of the settings every signed-in person's screens need. */
function publicSettings_() {
  var s = settings_();
  return { firmName: s.firmName, officeStart: s.officeStart, officeEnd: s.officeEnd, graceMinutes: s.graceMinutes, standardHours: s.standardHours, places: s.places, teams: officeTeams_(), holidays: s.holidayDates, weekendLimit: s.weekendLimit, overtimeAfter: s.overtimeAfter };
}

function writeSettings_(values) {
  replace_('Settings', Object.keys(values).map(function (k) { return { Key: k, Value: values[k] }; }));
}

function auditLog_() {
  return { entries: read_('Audit Log', 500).reverse().map(function (r) { return { time: r.Time, id: r.UserID, name: r.Name, action: r.Action, target: r.Target, details: r.Details }; }) };
}

function audit_(user, action, target, details) {
  append_('Audit Log', [{ Time: now_(), UserID: user.UserID, Name: user.Name, Action: action, Target: target, Details: text_(details, 1000) }]);
}

/* ---------- Sample data ---------- */

function resetDemo_(data, admin) {
  if (data.confirm !== 'RESET') fail_('Type RESET to confirm.');
  restoreSampleData_();
  audit_(admin, 'Sample data restored', '', 'Audit log kept');
  return {};
}

function setUp_(actorName) {
  var book = SpreadsheetApp.getActiveSpreadsheet();
  Object.keys(TABLES).forEach(function (name) {
    var sheet = book.getSheetByName(name) || book.insertSheet(name);
    var missing = TABLES[name].length - sheet.getMaxColumns();
    if (missing > 0) sheet.insertColumnsAfter(sheet.getMaxColumns(), missing);
    sheet.getRange(1, 1, sheet.getMaxRows(), TABLES[name].length).setNumberFormat('@');
    sheet.getRange(1, 1, 1, TABLES[name].length).setValues([TABLES[name]]).setFontWeight('bold');
    sheet.setFrozenRows(1);
  });
  var blank = book.getSheetByName('Sheet1');
  if (blank && blank.getLastRow() === 0) book.deleteSheet(blank);
  var password = createDemoPassword_();
  restoreSampleData_();
  audit_({ UserID: '', Name: actorName }, 'App set up', '', '50 sample employees');
  return password;
}

/** Only the scrambled form is kept, so a reset can restore it without knowing the password. */
function createDemoPassword_() {
  var password = randomPassword_();
  PropertiesService.getScriptProperties().setProperty('demoHash', hashPassword_(password));
  return password;
}
function demoHash_() { return PropertiesService.getScriptProperties().getProperty('demoHash'); }

/** Clears everything except departments, work heads, years and settings, and adds one admin. */
function startFresh_(name) {
  var month = today_().slice(0, 7);
  var settings = rawSettings_();
  settings.PayrollStart = month;
  if (settings.FirmName === DEFAULT_SETTINGS.FirmName) settings.FirmName = 'Your firm name';
  writeSettings_(settings);
  ['Clients', 'Work', 'Timesheet', 'Attendance', 'Leave', 'Weekend Requests', 'Salaries', 'Pay Details', 'Adjustments', 'Payroll Months', 'Salary Slips', 'Saved Reports', 'Audit Log'].forEach(function (t) { replace_(t, []); });
  var password = randomPassword_();
  replace_('Users', [{ UserID: 'EMP001', Name: name, Role: 'Admin', Team: 'Administration', ManagerID: '', Designation: 'Partner', Status: 'Active', JoinDate: month + '-01', ExitDate: '', PasswordHash: hashPassword_(password), MustChange: 'Y' }]);
  PropertiesService.getScriptProperties().setProperty('demoHash', '');   // sample data can no longer be restored over real records from the app
  clearFailedLogins_('EMP001');
  audit_({ UserID: '', Name: 'Sheet owner' }, 'Sample data removed', '', 'First admin: ' + name);
  return password;
}

function restoreSampleData_() {
  var hash = demoHash_();
  if (!hash) fail_('There is no sample data to restore. Use the menu in the Google Sheet.');
  var today = today_();
  var thisMonth = today.slice(0, 7);
  var start = addDays_(addDays_(thisMonth + '-01', -32).slice(0, 8) + '01', 0);   // two full months, plus this one
  var settings = {};
  Object.keys(DEFAULT_SETTINGS).forEach(function (k) { settings[k] = DEFAULT_SETTINGS[k]; });
  settings.PayrollStart = start.slice(0, 7);
  var y = Number(today.slice(0, 4));
  settings.Holidays = [y - 1, y, y + 1].map(function (n) {
    return [n + '-01-26 Republic Day', n + '-05-01 May Day', n + '-08-15 Independence Day', n + '-10-02 Gandhi Jayanti', n + '-12-25 Christmas'].join('|');
  }).join('|');
  writeSettings_(settings);
  var data = demoRecords_(demoUsers_(today, hash), start, today, now_());
  data['Saved Reports'] = [];
  Object.keys(data).forEach(function (name) { replace_(name, data[name]); });
  data.Users.forEach(function (u) { clearFailedLogins_(u.UserID); });
}

/** 2 admins, 6 managers and 42 staff. All names are invented. */
function demoUsers_(today, hash) {
  var join = addDays_(today, -400);
  var teams = DEMO_DEPARTMENTS_.map(function (d) { return d[0]; });
  var leads = ['Raghav Narayanan', 'Meenakshi Iyer', 'Suresh Balakrishnan', 'Kavitha Raman', 'Arvind Menon', 'Farida Sheikh', 'Joseph Mathew', 'Lakshmi Prabhu'];
  var staff = [
    'Aditya Krishnan', 'Divya Shankar', 'Karthik Subramani', 'Nisha Agarwal', 'Imran Qureshi', 'Pooja Venkatesh', 'Rahul Deshmukh',
    'Sneha Pillai', 'Vignesh Murugan', 'Anjali Nambiar', 'Harish Chandran', 'Ritu Malhotra', 'Samuel George', 'Yamini Rajan',
    'Bharath Sundaram', 'Charu Bansal', 'Deepak Reddy', 'Gayathri Mohan', 'Naveen Joshi', 'Priya Varadhan', 'Tanvi Kulkarni',
    'Ashwin Raghunath', 'Fatima Khan', 'Ganesh Kumaran', 'Ishita Mehra', 'Manoj Pandian', 'Revathi Selvam', 'Varun Bhatt',
    'Akshara Nair', 'Dinesh Rathod', 'Keerthana Bose', 'Mohit Saxena', 'Preethi Anand', 'Sanjay Thomas', 'Uma Parthasarathy',
    'Abhinav Rao', 'Chitra Gopal', 'Hemant Solanki', 'Jaya Srinivasan', 'Nikhil Verghese', 'Swathi Ramesh', 'Zubin Contractor'
  ];
  var titles = {
    'Statutory Audit': ['Audit Senior', 'Audit Assistant'], 'Internal Audit': ['Internal Audit Senior', 'Audit Assistant'],
    'Direct Tax': ['Tax Senior', 'Tax Assistant'], 'GST': ['GST Senior', 'GST Assistant'],
    'Company Law/ROC': ['Compliance Senior', 'Compliance Assistant'], 'Accounts & Payroll': ['Accounts Senior', 'Payroll Assistant']
  };
  var list = [];
  var add = function (name, role, team, manager, designation) {
    list.push({ UserID: 'EMP' + ('00' + (list.length + 1)).slice(-3), Name: name, Role: role, Team: team, ManagerID: manager, Designation: designation, Status: 'Active', JoinDate: join, ExitDate: '', PasswordHash: hash, MustChange: '' });
  };
  leads.slice(0, 2).forEach(function (name) { add(name, 'Admin', 'Administration', '', 'Partner'); });
  leads.slice(2).forEach(function (name, i) { add(name, 'Manager', teams[i], '', 'Manager'); });
  staff.forEach(function (name, i) {
    var t = Math.floor(i / 7);
    var position = i % 7;
    var title = position < 2 ? titles[teams[t]][0] : position < 4 ? titles[teams[t]][1] : 'Executive';
    add(name, 'Staff', teams[t], 'EMP' + ('00' + (t + 3)).slice(-3), title);
  });
  return list;
}

var DEMO_DEPARTMENTS_ = [
  ['Statutory Audit', 'Planning|Vouching|Stock Verification|Bank Audit|Finalisation'],
  ['Internal Audit', 'Process Review|Risk Assessment|Branch Visit|Reporting'],
  ['Direct Tax', 'ITR Filing|Tax Audit|TDS Returns|Notices|Appeals'],
  ['GST', 'GSTR-1|GSTR-3B|Annual Return|Refunds|Notices'],
  ['Company Law/ROC', 'AOC-4|MGT-7|Board Minutes|Incorporation'],
  ['Accounts & Payroll', 'Bookkeeping|Bank Reconciliation|Payroll|PF/ESI']
];
var DEMO_CLIENTS_ = [
  'Aaranya Textiles Pvt Ltd', 'Bluewave Logistics LLP', 'Coral Bay Exports', 'Dhanvi Pharma Pvt Ltd', 'Eastgate Constructions', 'Fernhill Foods Pvt Ltd', 'Greenleaf Agro LLP', 'Harbourline Shipping Pvt Ltd',
  'Indus Craft Furniture', 'Jasmine Hospitality LLP', 'Kaveri Auto Components Pvt Ltd', 'Lotus Learning Trust', 'Marigold Retail Pvt Ltd', 'Northstar Software Pvt Ltd', 'Palmyra Granites', 'Quartz Medical Systems Pvt Ltd'
];

/** Two full months and the present one, ending today. The same pattern is produced each time. All names are invented. */
function demoRecords_(users, start, today, now) {
  var random = seededRandom_(20261227);
  var pick = function (list) { return list[Math.floor(random() * list.length)]; };
  var between = function (low, high) { return low + Math.floor(random() * (high - low + 1)); };
  var time = function (day, minutes) { return stamp_(millis_(day + ' 00:00:00') + (Math.round(minutes) * 60 + Math.floor(random() * 60)) * 1000); };
  var clean = function (day, minutes) { return stamp_(millis_(day + ' 00:00:00') + minutes * 60000); };
  var year = yearOf_(today), lastYear = yearOf_(addDays_(today, -365));

  /* Masters */
  var departments = [{ ID: INTERNAL_DEPT, Name: 'Non-chargeable', Kind: 'Internal', Status: 'Active' }];
  var heads = [];
  var addHeads = function (dept, names) { names.concat(OTHERS).forEach(function (n) { heads.push({ ID: 'H' + ('00' + (heads.length + 1)).slice(-3), DeptID: dept, Name: n, Status: 'Active', MergedInto: '', CreatedBy: '' }); }); };
  addHeads(INTERNAL_DEPT, ['Training', 'Office Admin', 'Internal Meetings', 'Business Development', 'Unassigned/Idle']);
  DEMO_DEPARTMENTS_.forEach(function (d, i) { var id = 'D0' + (i + 1); departments.push({ ID: id, Name: d[0], Kind: 'Client work', Status: 'Active' }); addHeads(id, d[1].split('|')); });
  departments.push({ ID: 'D07', Name: 'Administration', Kind: 'Office', Status: 'Active' });
  var clients = DEMO_CLIENTS_.map(function (n, i) {
    return { ID: 'C' + ('00' + (i + 1)).slice(-3), Name: n, Type: /Pvt/.test(n) ? 'Private Limited' : /LLP/.test(n) ? 'LLP' : /Trust/.test(n) ? 'Trust' : 'Partnership', GSTIN: '', Contact: '', Phone: '', Status: 'Active' };
  });
  var first = Number(year.slice(0, 4));
  var years = [-3, -2, -1, 0, 1].map(function (n) { return { Year: yearOf_((first + n) + '-04-01'), Status: n === -3 ? 'Off' : 'Active' }; });

  /* Leave */
  var reasons = { 'Casual Leave': ['Family function', 'Personal work', 'Travel to native place'], 'Sick Leave': ['Fever', 'Medical check-up', 'Not feeling well'], 'Earned Leave': ['Family trip', 'Wedding in the family'], 'Unpaid Leave': ['Extended personal work'], Other: ['Professional examination'] };
  var types = ['Casual Leave', 'Casual Leave', 'Sick Leave', 'Sick Leave', 'Earned Leave', 'Unpaid Leave', 'Other'];
  var leave = [], onLeave = {};
  var decider = function (u) { return u.Role === 'Staff' ? u.ManagerID : u.UserID === 'EMP001' ? 'EMP002' : 'EMP001'; };
  var addLeave = function (u, from, length, status, submitted) {
    while (isOff_(from)) from = addDays_(from, 1);
    var to = addDays_(from, length - 1);
    var type = pick(types), decided = status !== 'Pending';
    leave.push({
      ID: 'L' + ('0000' + (leave.length + 1)).slice(-5), UserID: u.UserID, Type: type, From: from, To: to, Days: workingDays_(from, to), Reason: pick(reasons[type]), Status: status, SubmittedAt: time(submitted, between(560, 760)),
      DecidedBy: decided ? decider(u) : '', DecidedAt: decided ? time(submitted, between(780, 1080)) : '', Note: status === 'Rejected' ? pick(['Filing deadline that week', 'Two team members already on leave']) : ''
    });
    if (status === 'Approved') dateRange_(from, to).forEach(function (d) { onLeave[u.UserID + d] = true; });
  };
  users.forEach(function (u, i) {
    if (random() < 0.7) { var a = addDays_(start, between(8, 20)); addLeave(u, a, between(1, 2), random() < 0.85 ? 'Approved' : 'Rejected', addDays_(a, -between(2, 6))); }
    if (random() < 0.5) { var b = addDays_(start, between(32, 48)); addLeave(u, b, between(1, 3), 'Approved', addDays_(b, -between(2, 6))); }
    if ((u.Role === 'Staff' && (i - 8) % 7 >= 1 && (i - 8) % 7 <= 2) || u.UserID === 'EMP004') addLeave(u, addDays_(today, between(4, 17)), between(1, 3), 'Pending', addDays_(today, -between(1, 2)));
  });
  leave.sort(function (a, b) { return a.SubmittedAt < b.SubmittedAt ? -1 : 1; });

  /* Attendance, with a little weekend work */
  var attendance = [];
  var habits = users.map(function () { return { late: 0.03 + random() * 0.14, overtime: 0.06 + random() * 0.2 }; });
  var weekendCount = {};
  dateRange_(start, today).forEach(function (day) {
    var off = isOff_(day);
    users.forEach(function (u, i) {
      if (off) {
        var k = u.UserID + day.slice(0, 7);
        if (u.Role === 'Admin' || day === today || random() > 0.06 || (weekendCount[k] || 0) >= 2) return;
        weekendCount[k] = (weekendCount[k] || 0) + 1;
      } else if (onLeave[u.UserID + day] || random() < 0.012) return;
      // One person per department and the managers stay unmarked today, ready for a live demo.
      if (day === today && (u.Role !== 'Staff' || (i - 8) % 7 === 0)) return;
      var arrive = off ? between(600, 640) : random() < habits[i].late ? between(616, 665) : between(584, 609);
      var leaveAt = off ? arrive + between(240, 420) : random() < habits[i].overtime ? between(1180, 1290) : between(1108, 1122);
      var checkIn = time(day, arrive), checkOut = time(day, leaveAt);
      if (checkIn > now) return;
      if (random() < 0.01 || checkOut > now) checkOut = '';
      attendance.push({ ID: 'A' + ('00000' + (attendance.length + 1)).slice(-6), UserID: u.UserID, Date: day, CheckIn: checkIn, CheckOut: checkOut, Place: random() < 0.68 ? 'Head Office' : pick(['Client Office', 'Client Office', 'Department Visit', 'Work From Home']), Task: checkOut ? 'As per timesheet' : '' });
    });
  });

  /* Work: each person moves through a series of jobs, two at a time */
  var work = [], jobs = {};
  users.forEach(function (u) {
    var dept = find_(departments, 'Name', u.Team);
    if (dept.Kind !== 'Client work') return;
    var list = heads.filter(function (h) { return h.DeptID === dept.ID && h.Name !== OTHERS; });
    jobs[u.UserID] = [0, 1, 2, 3, 4, 5, 6, 7].map(function (n) {
      var made = addDays_(start, Math.max(-6, n * 12 - 14));
      if (made > today) made = today;
      var w = {
        ID: 'W' + ('000' + (work.length + 1)).slice(-4), ClientID: pick(clients).ID, DeptID: dept.ID, HeadID: pick(list).ID, Description: '', Year: random() < 0.55 ? year : lastYear, AssigneeID: u.UserID, ManagerID: u.Role === 'Staff' ? u.ManagerID : u.UserID,
        FromManagerID: '', FromDeptID: '', BudgetHours: '', DueDate: addDays_(start, n * 12 + 22), Status: 'Assigned', Note: '', CreatedAt: clean(made, 560), CompletedAt: ''
      };
      if (w.CreatedAt > now) w.CreatedAt = now;
      work.push(w);
      return w;
    });
  });

  /* Timesheets, built from the attendance so the two agree */
  var timesheet = [], used = {}, lastUse = {};
  var internal = heads.filter(function (h) { return h.DeptID === INTERNAL_DEPT && h.Name !== OTHERS; });
  var thisWeek = monday_(today), lastWeek = addDays_(thisWeek, -7);
  attendance.forEach(function (r) {
    var u = users[Number(r.UserID.slice(3)) - 1];
    if (!jobs[r.UserID] || r.Date === today) return;
    var from = Math.ceil((millis_(r.CheckIn) - millis_(r.Date + ' 00:00:00')) / 300000) * 5;
    var to = r.CheckOut ? Math.floor((millis_(r.CheckOut) - millis_(r.Date + ' 00:00:00')) / 300000) * 5 : 1110;
    var n = Math.min(6, Math.floor(dayCount_(start, r.Date) / 12));
    var parts = [];
    var second = to - from > 300 ? from + between(12, 22) * 15 : to;
    parts.push([from, second, jobs[r.UserID][n]]);
    if (second < to) {
      var end = to;
      if (random() < 0.65 && to - second > 165) { end = to - between(3, 9) * 15; if (random() < 0.7) parts.push([end, to, null]); }   // the rest of the time stays unbooked
      parts.push([second, end, jobs[r.UserID][n + 1 > 6 ? 5 : n + 1]]);
    }
    var week = monday_(r.Date);
    var status = week === thisWeek ? 'Draft' : week === lastWeek ? 'Submitted' : 'Approved';
    var sent = clean(addDays_(week, 7), 580), decided = clean(addDays_(week, 7), 690);
    parts.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (p) {
      var w = p[2];
      timesheet.push({
        ID: 'T' + ('00000' + (timesheet.length + 1)).slice(-6), UserID: r.UserID, Date: r.Date, From: clean(r.Date, p[0]), To: clean(r.Date, p[1]), Hours: round_((p[1] - p[0]) / 60), WorkID: w ? w.ID : '', ClientID: w ? w.ClientID : '', DeptID: w ? w.DeptID : INTERNAL_DEPT,
        HeadID: w ? w.HeadID : pick(internal).ID, Year: w ? w.Year : '', Role: u.Role, Note: '', Reason: r.CheckOut ? '' : 'Forgot to check out', Status: status, SubmittedAt: status === 'Draft' ? '' : sent < now ? sent : now, DecidedBy: status === 'Approved' ? decider(u) : '', DecidedAt: status === 'Approved' ? decided : '', DecisionNote: '', PaidIn: ''
      });
      if (w) { used[w.ID] = (used[w.ID] || 0) + (p[1] - p[0]) / 60; if (!(lastUse[w.ID] > r.Date)) lastUse[w.ID] = r.Date; }
    });
  });
  work.forEach(function (w) {
    var hours = used[w.ID];
    w.BudgetHours = hours ? Math.max(8, Math.round(hours * (0.8 + random() * 0.5) / 4) * 4) : 40;
    if (!hours) return;
    w.Status = lastUse[w.ID] < addDays_(today, -12) ? 'Completed' : 'In progress';
    if (w.Status === 'Completed') w.CompletedAt = clean(lastUse[w.ID], 1100);
  });
  var transfer = function (from, to, client, text, status, note) {
    work.push({ ID: 'W' + ('000' + (work.length + 1)).slice(-4), ClientID: clients[client].ID, DeptID: to, HeadID: '', Description: text, Year: year, AssigneeID: '', ManagerID: '', FromManagerID: 'EMP00' + (from + 2), FromDeptID: 'D0' + from, BudgetHours: 24, DueDate: addDays_(today, 20), Status: status, Note: note, CreatedAt: clean(addDays_(today, -1), 960), CompletedAt: '' });
  };
  transfer(1, 'D04', 0, 'Input tax credit difference found during audit, please reconcile', 'Transfer requested', '');
  transfer(3, 'D01', 3, 'Stock figures needed for the tax audit report', 'Transfer requested', 'Client is ready from Monday');
  transfer(1, 'D05', 12, 'Share allotment filing', 'Transfer returned', 'Board resolution is not yet signed');

  var saturday = addDays_(monday_(today), 12);
  var ask = function (n, id, reason, status) { return { ID: 'R0000' + n, UserID: id, Date: saturday, Reason: reason, Status: status, SubmittedAt: clean(addDays_(today, -1), 1000), ManagerBy: '', ManagerAt: '', AdminBy: '', AdminAt: '', Note: '' }; };
  var weekend = [ask(1, 'EMP010', 'Bank audit closing', 'Pending manager'), ask(2, 'EMP006', 'GST annual return deadline', 'Pending admin')];

  /* Salaries, and the earlier months paid and locked by the real payroll rules */
  var paid = users.filter(function (u) { return u.Role !== 'Admin'; });
  var amount = function (u) { return u.Role === 'Manager' ? 80000 : 40000; };
  var months = 0;
  for (var m = yearOf_(start).slice(0, 4) + '-04'; m < start.slice(0, 7); m = nextMonth_(m)) if (m + '-01' >= users[0].JoinDate) months++;
  var book = makeBook_({
    users: users, attendance: attendance, leave: leave, timesheet: timesheet, adjustments: [], slips: [], months: [], settings: settings_(),
    salaries: paid.map(function (u, i) { return { ID: 'S' + ('000' + (i + 1)).slice(-4), UserID: u.UserID, EffectiveFrom: u.JoinDate, Monthly: amount(u), Reason: 'Joining salary', SetBy: 'EMP001', SetAt: u.JoinDate + ' 10:00:00', SeenAt: 'First salary' }; }),
    details: paid.map(function (u) { return { UserID: u.UserID, PF: 'Y', ESI: 'Y', PT: 'Y', PAN: '', UAN: '', Bank: '', PriorYear: yearOf_(start), PriorIncome: months * amount(u), PriorTDS: 0 }; })
  });
  for (var month = start.slice(0, 7); month < today.slice(0, 7); month = nextMonth_(month)) {
    var at = clean(nextMonth_(month) + '-01', 660);
    lockRun_(book, month, payRun_(book, month), 'EMP001', at < now ? at : now);
  }
  return {
    Clients: clients, Departments: departments, 'Work Heads': heads, 'Financial Years': years, Work: work, Timesheet: timesheet, Attendance: attendance, Leave: leave, 'Weekend Requests': weekend,
    Salaries: book.salaries, 'Pay Details': book.details, Adjustments: [], 'Payroll Months': book.months, 'Salary Slips': book.slips, Users: users
  };
}

function seededRandom_(seed) {
  return function () {
    seed = (seed + 0x6D2B79F5) | 0;
    var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* ---------- Sheet access ---------- */

function sheet_(name) {
  var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name);
  if (!sheet) fail_('The app is not set up yet. Open the Google Sheet and choose Timesheet App, then Set up.');
  return sheet;
}

/** Tables already read during this request. Cleared at its start, when the lock is taken, and when rows are added or removed. */
var TABLE_CACHE_ = {};

/** Reads a tab as objects. With lastRows, reads only that many rows from the end. */
function read_(name, lastRows) {
  if (!lastRows && TABLE_CACHE_[name]) return TABLE_CACHE_[name];
  var sheet = sheet_(name);
  var columns = TABLES[name];
  var last = sheet.getLastRow();
  if (last < 2) return [];
  var first = lastRows ? Math.max(2, last - lastRows + 1) : 2;
  var rows = sheet.getRange(first, 1, last - first + 1, columns.length).getValues().map(function (values, i) {
    var row = { _row: first + i };
    columns.forEach(function (c, j) { row[c] = fromCell_(values[j]); });
    return row;
  }).filter(function (row) { return row[columns[0]] !== ''; });
  if (!lastRows) TABLE_CACHE_[name] = rows;
  return rows;
}

function append_(name, rows) {
  if (!rows.length) return;
  delete TABLE_CACHE_[name];
  var sheet = sheet_(name);
  var start = sheet.getLastRow() + 1;
  var missing = start + rows.length - 1 - sheet.getMaxRows();
  if (missing > 0) sheet.insertRowsAfter(sheet.getMaxRows(), missing);
  writeRows_(sheet, name, start, rows);
}

function update_(name, row) { writeRows_(sheet_(name), name, row._row, [row]); }

/**
 * Saves several changed rows of a table read under the lock. Scattered rows are
 * written as one block, because a separate write for each is very slow in Sheets.
 */
function updateMany_(name, rows) {
  if (!rows.length) return;
  var numbers = rows.map(function (r) { return r._row; });
  var first = Math.min.apply(null, numbers), last = Math.max.apply(null, numbers);
  if (rows.length < 3) { rows.forEach(function (r) { update_(name, r); }); return; }
  var byRow = {};
  read_(name).forEach(function (r) { byRow[r._row] = r; });
  rows.forEach(function (r) { byRow[r._row] = r; });
  var block = [];
  for (var n = first; n <= last; n++) block.push(byRow[n] || {});
  writeRows_(sheet_(name), name, first, block);
}

/** Writes one column of a table read under the lock, for changes that touch thousands of rows. */
function writeColumn_(name, column) {
  var values = [];
  read_(name).forEach(function (r) { values[r._row - 2] = r[column]; });
  for (var i = 0; i < values.length; i++) values[i] = [toCell_(values[i])];
  if (values.length) sheet_(name).getRange(2, TABLES[name].indexOf(column) + 1, values.length, 1).setNumberFormat('@').setValues(values);
}

function remove_(name, row) {
  sheet_(name).getRange(row._row, 1, 1, TABLES[name].length).clearContent();
  delete TABLE_CACHE_[name];
}

function replace_(name, rows) {
  delete TABLE_CACHE_[name];
  var sheet = sheet_(name);
  var last = sheet.getLastRow();
  if (last > 1) sheet.getRange(2, 1, last - 1, TABLES[name].length).clearContent();
  append_(name, rows);
}

function writeRows_(sheet, name, start, rows) {
  var columns = TABLES[name];
  sheet.getRange(start, 1, rows.length, columns.length).setNumberFormat('@')
    .setValues(rows.map(function (row) { return columns.map(function (c) { return toCell_(row[c]); }); }));
}

/** A leading space stops typed text such as "=IMPORTXML(...)" from running as a formula. */
function toCell_(value) {
  var s = value === undefined || value === null ? '' : String(value);
  return /^[=+\-@']/.test(s) ? ' ' + s : s;
}
function fromCell_(value) {
  if (Object.prototype.toString.call(value) === '[object Date]') {
    var s = stamp_(value.getTime());
    return s.slice(11) === '00:00:00' ? s.slice(0, 10) : s;
  }
  return String(value).trim();
}

/** One write at a time, so two people cannot overwrite each other. */
function withLock_(work) {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) fail_('The app is busy. Please try again in a moment.');
  try {
    TABLE_CACHE_ = {};
    var result = work();
    SpreadsheetApp.flush();
    return result;
  } finally {
    lock.releaseLock();
  }
}

/* ---------- Dates: always Indian time, from Google's clock ---------- */

function stamp_(ms) { return new Date(ms + IST_OFFSET_MS).toISOString().slice(0, 19).replace('T', ' '); }
function now_() { return stamp_(Date.now()); }
function today_() { return now_().slice(0, 10); }
function millis_(s) { return Date.parse(s.replace(' ', 'T') + 'Z') - IST_OFFSET_MS; }
function dayNumber_(d) { return Date.parse(d + 'T00:00:00Z') / DAY_MS; }
function addDays_(d, n) { return new Date((dayNumber_(d) + n) * DAY_MS).toISOString().slice(0, 10); }
/** Saturday, Sunday or a holiday in the list given, or in Settings. */
function isOff_(d, holidays) {
  var n = new Date(d + 'T00:00:00Z').getUTCDay();
  return n === 0 || n === 6 || !!(holidays || holidayDates_())[d];
}
function monday_(d) { return addDays_(d, -((new Date(d + 'T00:00:00Z').getUTCDay() + 6) % 7)); }
/** Financial year of a date or month: April to March, such as 2026-27. */
function yearOf_(d) {
  var y = Number(d.slice(0, 4)) - (d.slice(5, 7) < '04' ? 1 : 0);
  return y + '-' + ('0' + (y + 1) % 100).slice(-2);
}
function nextMonth_(m) { return addDays_(m + '-01', 32).slice(0, 7); }
function dayCount_(from, to) { return dayNumber_(to) - dayNumber_(from) + 1; }
function dateRange_(from, to) {
  var list = [];
  for (var i = 0, n = dayCount_(from, to); i < n; i++) list.push(addDays_(from, i));
  return list;
}
function workingDays_(from, to) { return dateRange_(from, to).filter(function (d) { return !isOff_(d); }).length; }
function monthEnd_(first) { return addDays_(addDays_(first, 32).slice(0, 8) + '01', -1); }
function minutes_(hhmm) { return Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5)); }

/* ---------- Small helpers ---------- */

function fail_(message, code) {
  var e = new Error(message);
  e.friendly = message;
  e.code = code;
  throw e;
}
function text_(value, max) {
  return String(value === undefined || value === null ? '' : value).replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, max);
}
function date_(value, label) {
  var s = String(value || '');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s) || isNaN(dayNumber_(s)) || addDays_(s, 0) !== s) fail_('Enter a valid ' + label + '.');
  return s;
}
function list_(value) {
  var seen = {};
  return (Array.isArray(value) ? value : []).map(function (x) { return text_(x, 60).replace(/\|/g, '/'); })
    .filter(function (x) { if (!x || seen[x]) return false; seen[x] = true; return true; }).slice(0, 50);
}
function number_(value, label, min, max) {
  var n = Number(value);
  if (value === '' || value === null || value === undefined || !(n >= min && n <= max)) fail_(label + ' must be between ' + min + ' and ' + max + '.');
  return n;
}
function month_(value) {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(String(value || ''))) fail_('Choose a month.');
  return String(value);
}
function round_(n) { return Math.round(n * 100) / 100; }
function find_(rows, key, value) { return rows.filter(function (r) { return r[key] === value; })[0] || null; }
function index_(rows, key) { var m = {}; rows.forEach(function (r) { m[r[key]] = r; }); return m; }
function groupBy_(rows, key) { var m = {}; rows.forEach(function (r) { (m[r[key]] = m[r[key]] || []).push(r); }); return m; }
function newestFirst_(key) { return function (a, b) { return a[key] < b[key] ? 1 : a[key] > b[key] ? -1 : 0; }; }
function names_() { var m = {}; read_('Users').forEach(function (u) { m[u.UserID] = u.Name; }); return m; }
function newId_(prefix) { return prefix + Utilities.getUuid().replace(/-/g, '').slice(0, 12); }

/* ---------- Passwords: PBKDF2 with HMAC-SHA-256 ---------- */

function randomPassword_() {
  var letters = 'ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789';
  var hex = sha256Hex_(Utilities.getUuid() + Utilities.getUuid());
  var out = '';
  for (var i = 0; i < 12; i++) out += letters.charAt(parseInt(hex.substr(i * 4, 4), 16) % letters.length);
  return out.slice(0, 4) + '-' + out.slice(4, 8) + '-' + out.slice(8);
}

function hashPassword_(password) {
  var salt = Utilities.getUuid().replace(/-/g, '');
  return 'pbkdf2$' + HASH_ROUNDS + '$' + salt + '$' + pbkdf2_(password, salt, HASH_ROUNDS);
}

function checkPassword_(password, stored) {
  var parts = String(stored).split('$');
  if (parts.length !== 4 || parts[0] !== 'pbkdf2') return false;
  var actual = pbkdf2_(password, parts[2], Number(parts[1]));
  var difference = actual.length ^ parts[3].length;
  for (var i = 0; i < actual.length; i++) difference |= actual.charCodeAt(i) ^ parts[3].charCodeAt(i);
  return difference === 0;
}

var SHA_K_ = (function () {
  var k = [];
  for (var n = 2; k.length < 64; n++) {
    var prime = true;
    for (var f = 2; f * f <= n; f++) if (n % f === 0) { prime = false; break; }
    if (prime) k.push((Math.cbrt(n) % 1) * 4294967296 | 0);
  }
  return new Int32Array(k);
})();
var SHA_W_ = new Int32Array(64);
var SHA_START_ = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];

/** Mixes one 16-word block into the 8-word state. */
function shaBlock_(state, block, offset) {
  var w = SHA_W_, k = SHA_K_, i, x, y;
  for (i = 0; i < 16; i++) w[i] = block[offset + i];
  for (; i < 64; i++) {
    x = w[i - 15]; y = w[i - 2];
    w[i] = (w[i - 16] + w[i - 7] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ (x >>> 3)) + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ (y >>> 10))) | 0;
  }
  var a = state[0], b = state[1], c = state[2], d = state[3], e = state[4], f = state[5], g = state[6], h = state[7];
  for (i = 0; i < 64; i++) {
    var t1 = (h + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + k[i] + w[i]) | 0;
    var t2 = (((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b ^ a & c ^ b & c)) | 0;
    h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
  }
  state[0] += a; state[1] += b; state[2] += c; state[3] += d; state[4] += e; state[5] += f; state[6] += g; state[7] += h;
}

function utf8_(s) {
  var raw = unescape(encodeURIComponent(s));
  var bytes = [];
  for (var i = 0; i < raw.length; i++) bytes.push(raw.charCodeAt(i));
  return bytes;
}

/** SHA-256 of bytes. With a state, continues from one 64-byte block already mixed in. */
function sha256_(bytes, state) {
  var out = new Int32Array(state || SHA_START_);
  var padded = bytes.concat([128]);
  while (padded.length % 64 !== 56) padded.push(0);
  var bits = (bytes.length + (state ? 64 : 0)) * 8;
  padded.push(0, 0, 0, 0, bits >>> 24, bits >>> 16 & 255, bits >>> 8 & 255, bits & 255);
  var words = new Int32Array(padded.length / 4);
  for (var i = 0; i < words.length; i++) words[i] = padded[i * 4] << 24 | padded[i * 4 + 1] << 16 | padded[i * 4 + 2] << 8 | padded[i * 4 + 3];
  for (var j = 0; j < words.length; j += 16) shaBlock_(out, words, j);
  return out;
}
function hex_(state) { return Array.prototype.map.call(state, function (x) { return ('0000000' + (x >>> 0).toString(16)).slice(-8); }).join(''); }
function bytesOf_(state) {
  var b = [];
  for (var i = 0; i < 8; i++) b.push(state[i] >>> 24, state[i] >>> 16 & 255, state[i] >>> 8 & 255, state[i] & 255);
  return b;
}
function sha256Hex_(s) { return hex_(sha256_(utf8_(s))); }

function pbkdf2_(password, salt, rounds) {
  var key = utf8_(password);
  if (key.length > 64) key = bytesOf_(sha256_(key));
  while (key.length < 64) key.push(0);
  var pad = function (mask) {
    var state = new Int32Array(SHA_START_);
    var words = new Int32Array(16);
    for (var i = 0; i < 16; i++) words[i] = (key[i * 4] ^ mask) << 24 | (key[i * 4 + 1] ^ mask) << 16 | (key[i * 4 + 2] ^ mask) << 8 | (key[i * 4 + 3] ^ mask);
    shaBlock_(state, words, 0);
    return state;
  };
  var inner = pad(0x36), outer = pad(0x5c);
  var u = sha256_(bytesOf_(sha256_(utf8_(salt).concat([0, 0, 0, 1]), inner)), outer);
  var result = new Int32Array(u);
  var block = new Int32Array(16);
  block[8] = 0x80000000 | 0;
  block[15] = 768;             // 64 + 32 bytes, in bits
  var state = new Int32Array(8);
  for (var r = 1; r < rounds; r++) {
    block.set(u);
    state.set(inner);
    shaBlock_(state, block, 0);
    block.set(state);
    u.set(outer);
    shaBlock_(u, block, 0);
    for (var i = 0; i < 8; i++) result[i] ^= u[i];
  }
  return hex_(result);
}
