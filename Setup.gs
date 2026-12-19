/**
 * File: Setup.gs
 * One-time setup (run from the Apps Script editor):
 *   setup()          – creates all tabs, seeds masters, creates the ADMIN user, Drive folder and triggers
 *   loadDemoData()   – optional sample clients, projects, users and two weeks of entries
 *   clearDemoData()  – removes everything loadDemoData() created
 *   emergencyResetAdmin() – issues a new temporary password for the ADMIN user
 *   renameDesignations() – Senior -> Senior Associate, Semi-Senior -> Executive, adds Associate, Articles role
 */

/**
 * Every function without a trailing underscore can be called from a browser through
 * google.script.run. The maintenance functions below therefore refuse to run unless
 * they are started by the script owner (from the Apps Script editor or the Sheet).
 */
function requireOwner_() {
  var active = '', owner = '';
  try { active = Session.getActiveUser().getEmail(); } catch (e) {}
  try { owner = Session.getEffectiveUser().getEmail(); } catch (e) {}
  if (!active || !owner || active.toLowerCase() !== owner.toLowerCase()) {
    throw new Error('This function can only be run by the script owner from the Apps Script editor.');
  }
}

/** Scheduled jobs: allowed when started by one of this project's own triggers, or by the owner. */
function guardJob_(e) {
  if (e && e.triggerUid) {
    var ok = ScriptApp.getProjectTriggers().some(function (t) { return t.getUniqueId() === String(e.triggerUid); });
    if (ok) return;
  }
  requireOwner_();
}

var DEMO_USERS = ['PRT01', 'MGR01', 'MGR02', 'SNR01', 'ART01', 'ART02'];
var DEMO_CLIENTS = ['ABC', 'SUN', 'KAV'];

function setup() {
  requireOwner_();
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  if (!ss) throw new Error('Open the Apps Script editor from the Google Sheet (Extensions > Apps Script) and run setup() there.');
  PropertiesService.getScriptProperties().setProperty('SPREADSHEET_ID', ss.getId());
  _SS = ss;
  ss.setSpreadsheetTimeZone(APP.TZ);

  Object.keys(SCHEMA).forEach(function (t) {
    var sh = ss.getSheetByName(t) || ss.insertSheet(t);
    var cols = SCHEMA[t];
    if (sh.getMaxColumns() < cols.length) sh.insertColumnsAfter(sh.getMaxColumns(), cols.length - sh.getMaxColumns());
    sh.getRange(1, 1, sh.getMaxRows(), cols.length).setNumberFormat('@');
    sh.getRange(1, 1, 1, cols.length).setValues([cols]).setFontWeight('bold').setBackground('#1F3A5F').setFontColor('#FFFFFF');
    sh.setFrozenRows(1);
  });
  var def = ss.getSheetByName('Sheet1');
  if (def && def.getLastRow() === 0 && ss.getSheets().length > 1) ss.deleteSheet(def);
  ['Users', 'AuditLog', 'Settings'].forEach(function (t) { ss.getSheetByName(t).setTabColor('#C8102E'); });

  var adminInfo = withLock_(function () {
    // Settings
    var have = {};
    readAll_('Settings').forEach(function (r) { have[r.Key] = 1; });
    insertMany_('Settings', DEFAULT_SETTINGS.filter(function (d) { return !have[d[0]]; }).map(function (d) { return { Key: d[0], Value: d[1], Description: d[2] }; }), 'setup', true);
    _SETTINGS = null;

    // Rate card (indicative daily cost rates – edit in Admin > Masters). Cost per hour = DailyRate ÷ STD_HOURS_DAY.
    if (!readAll_('RateCard').length) {
      insertMany_('RateCard', [
        { Designation: 'Partner', HourlyRate: 5000, SortOrder: 1, DailyRate: 40000 },
        { Designation: 'Director', HourlyRate: 3500, SortOrder: 2, DailyRate: 28000 },
        { Designation: 'Senior Manager', HourlyRate: 3000, SortOrder: 2.5, DailyRate: 24000 },
        { Designation: 'Manager', HourlyRate: 2500, SortOrder: 3, DailyRate: 20000 },
        { Designation: 'Assistant Manager', HourlyRate: 1800, SortOrder: 4, DailyRate: 14400 },
        { Designation: 'Senior Associate', HourlyRate: 1200, SortOrder: 5, DailyRate: 9600 },
        { Designation: 'Associate', HourlyRate: 1000, SortOrder: 5.5, DailyRate: 8000 },
        { Designation: 'Executive', HourlyRate: 900, SortOrder: 6, DailyRate: 7200 },
        { Designation: 'Article Assistant', HourlyRate: 400, SortOrder: 7, DailyRate: 3200 },
        { Designation: 'Admin Staff', HourlyRate: 500, SortOrder: 8, DailyRate: 4000 }
      ], 'setup', true);
    } else if (!findBy_('RateCard', 'Senior Manager')) {
      // Upgrade: add the Senior Manager designation (existing rows are left exactly as they are).
      insertMany_('RateCard', [{ Designation: 'Senior Manager', HourlyRate: 3000, SortOrder: 2.5, DailyRate: 24000 }], 'setup', true);
    }

    // Non-chargeable codes
    if (!readAll_('NCCodes').length) {
      insertMany_('NCCodes', [
        { Code: 'NC-TRAIN', Name: 'Training / CPE', Active: 'Y' },
        { Code: 'NC-ADMIN', Name: 'Office Administration', Active: 'Y' },
        { Code: 'NC-EXAM', Name: 'CA Exam / Study Leave', Active: 'Y' },
        { Code: 'NC-BENCH', Name: 'Idle / Bench', Active: 'Y' },
        { Code: 'NC-MEET', Name: 'Internal Meetings', Active: 'Y' },
        { Code: 'NC-BD', Name: 'Business Development / Proposals', Active: 'Y' },
        { Code: 'NC-QC', Name: 'Firm Quality Control / SQM', Active: 'Y' }
      ], 'setup', true);
    }

    // Fixed-date national holidays for the current and next year (add festival holidays yourself)
    if (!readAll_('Holidays').length) {
      var y = Number(today_().slice(0, 4));
      var hol = [];
      [y, y + 1].forEach(function (yr) {
        hol.push({ Date: yr + '-01-26', Name: 'Republic Day' }, { Date: yr + '-08-15', Name: 'Independence Day' }, { Date: yr + '-10-02', Name: 'Gandhi Jayanti' }, { Date: yr + '-12-25', Name: 'Christmas' });
      });
      insertMany_('Holidays', hol, 'setup', true);
    }

    if (!readAll_('Compliance').length) insertMany_('Compliance', sampleCompliance_(), 'setup', true);

    // Admin user
    var admin = findBy_('Users', 'ADMIN');
    var temp = null;
    if (!admin) {
      temp = tempPassword_();
      var salt = newSalt_();
      var email = '';
      try { email = Session.getEffectiveUser().getEmail(); } catch (e) {}
      insertMany_('Users', [{
        UserID: 'ADMIN', Name: 'Administrator', Email: email, Designation: 'Partner', Role: ROLES.ADMIN, ReportsTo: '',
        Salt: salt, PwdHash: hash_(salt, temp), MustReset: 'Y', Active: 'Y', FailedCount: 0, LockedUntil: '', LastLogin: '', CreatedAt: nowStr_(), FillsTimesheet: 'N'
      }], 'setup', true);
    }
    designationUpgrade_('setup');
    audit_('setup', 'SETUP', 'System', 'setup', 'Version ' + APP.VERSION);
    return temp;
  });

  rootFolder_();
  installTriggers();

  var msg = adminInfo
    ? 'Setup complete.\n\nAdmin login:\n  User ID: ADMIN\n  Temporary password: ' + adminInfo + '\n\nCopy this password now – you will be asked to change it on first login.\nNext: Deploy > New deployment > Web app.'
    : 'Setup re-run complete (existing data kept). ADMIN user already exists.';
  Logger.log(msg);
  try { SpreadsheetApp.getUi().alert(msg); } catch (e) {}
  return msg;
}

/**
 * One-off upgrade (also run automatically by setup): renames designations
 * (Senior -> Senior Associate, Semi-Senior -> Executive), adds the Associate designation
 * (₹8,000 a day) and moves STAFF users with designation "Article Assistant" to the ARTICLE role.
 * Only rate-card rows and user records are changed, each change is written to the AuditLog,
 * and nothing is deleted. Timesheets don't store designations, so no timesheet row changes.
 * Safe to run more than once.
 */
function renameDesignations() {
  requireOwner_();
  var log = withLock_(function () { return designationUpgrade_('setup'); });
  var msg = log.length ? 'Done:\n' + log.join('\n') : 'Nothing to change – designations and roles are already up to date.';
  Logger.log(msg);
  try { SpreadsheetApp.getUi().alert(msg); } catch (e) {}
  return msg;
}

/** Inside withLock_. Returns a list of what changed. */
function designationUpgrade_(actor) {
  var log = [];
  Object.keys(DESIGNATION_RENAMES).forEach(function (oldName) {
    var newName = DESIGNATION_RENAMES[oldName];
    if (findBy_('RateCard', oldName) && !findBy_('RateCard', newName)) {
      update_('RateCard', oldName, { Designation: newName }, actor);
      log.push('Rate card: "' + oldName + '" renamed to "' + newName + '" (rates kept)');
    }
    readAll_('Users').filter(function (u) { return u.Designation === oldName; }).forEach(function (u) {
      update_('Users', u.UserID, { Designation: newName }, actor);
      log.push('User ' + u.UserID + ': designation ' + oldName + ' -> ' + newName);
    });
  });
  if (!findBy_('RateCard', 'Associate')) {
    insertMany_('RateCard', [{ Designation: 'Associate', HourlyRate: 1000, SortOrder: 5.5, DailyRate: 8000 }], actor);
    log.push('Rate card: added "Associate" at ₹8,000 a day');
  }
  readAll_('Users').filter(function (u) { return u.Role === ROLES.STAFF && u.Designation === 'Article Assistant'; }).forEach(function (u) {
    update_('Users', u.UserID, { Role: ROLES.ARTICLE }, actor);
    log.push('User ' + u.UserID + ': role STAFF -> ARTICLE');
  });
  return log;
}

/** (Re)install the three scheduled jobs. Safe to run again. */
function installTriggers() {
  requireOwner_();
  var names = ['dailyReminderJob', 'weeklyDigestJob', 'dailyAlertsJob'];
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (names.indexOf(t.getHandlerFunction()) >= 0) ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('dailyReminderJob').timeBased().everyDays(1).atHour(19).inTimezone(APP.TZ).create();
  ScriptApp.newTrigger('weeklyDigestJob').timeBased().onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(10).inTimezone(APP.TZ).create();
  ScriptApp.newTrigger('dailyAlertsJob').timeBased().everyDays(1).atHour(9).inTimezone(APP.TZ).create();
  return 'Triggers installed';
}

/** Indicative statutory due dates for the next 12 months. Verify against current notifications / extensions. */
function sampleCompliance_() {
  var out = [], seq = 0;
  var start = today_().slice(0, 7) + '-01';
  var note = 'Indicative – verify against current notifications/extensions';
  var add = function (title, cat, date) { seq++; out.push({ DueID: 'DUE-S' + ('000' + seq).slice(-4), Title: title, Category: cat, DueDate: date, ProjectID: '', Notes: note }); };
  for (var i = 0; i < 12; i++) {
    var m0 = addDays_(start, 0);
    var d = new Date(Date.UTC(+m0.slice(0, 4), +m0.slice(5, 7) - 1 + i, 1));
    var y = d.getUTCFullYear(), m = d.getUTCMonth() + 1, ym = y + '-' + (m < 10 ? '0' : '') + m;
    var lastDay = fmtD_(new Date(Date.UTC(y, m, 0)));
    add('TDS/TCS payment (previous month)', 'TDS', m === 4 ? ym + '-30' : ym + '-07');
    add('GSTR-1 (monthly filers)', 'GST', ym + '-11');
    add('GSTR-3B (monthly filers)', 'GST', ym + '-20');
    add('PF & ESI contribution', 'Payroll', ym + '-15');
    if (m === 6 || m === 9 || m === 12 || m === 3) add('Advance tax instalment', 'Income Tax', ym + '-15');
    if (m === 7 || m === 10 || m === 1) add('TDS return (24Q/26Q) for last quarter', 'TDS', lastDay);
    if (m === 5) add('TDS return (24Q/26Q) Q4', 'TDS', ym + '-31');
    if (m === 7) add('ITR – non-audit cases', 'Income Tax', ym + '-31');
    if (m === 9) { add('Tax Audit Report (Form 3CA/3CB-3CD)', 'Income Tax', ym + '-30'); add('DIR-3 KYC', 'ROC', ym + '-30'); }
    if (m === 10) { add('ITR – audit cases', 'Income Tax', ym + '-31'); add('AOC-4 (30 days from AGM)', 'ROC', ym + '-30'); add('MSME-1 (Apr–Sep)', 'ROC', ym + '-31'); }
    if (m === 11) add('MGT-7 / MGT-7A (60 days from AGM)', 'ROC', ym + '-29');
    if (m === 12) add('GSTR-9 / 9C annual return', 'GST', ym + '-31');
    if (m === 6) add('DPT-3 return of deposits', 'ROC', ym + '-30');
    if (m === 4) add('MSME-1 (Oct–Mar)', 'ROC', ym + '-30');
  }
  return out;
}

/** Optional: sample data so you can try every screen. Demo password for all demo users: Demo@1234 */
function loadDemoData() {
  requireOwner_();
  _SS = SpreadsheetApp.getActiveSpreadsheet() || ss_();
  return withLock_(function () {
    if (findBy_('Users', 'PRT01')) return 'Demo data already loaded.';
    var now = nowStr_(), today = today_(), fy = fyOf_(today);
    var mk = function (id, name, desig, role, boss) {
      var salt = newSalt_();
      return { UserID: id, Name: name, Email: '', Designation: desig, Role: role, ReportsTo: boss, Salt: salt, PwdHash: hash_(salt, 'Demo@1234'),
        MustReset: 'N', Active: 'Y', FailedCount: 0, LockedUntil: '', LastLogin: '', CreatedAt: addDays_(today, -60) + ' 09:00:00', FillsTimesheet: 'Y' };
    };
    insertMany_('Users', [
      mk('PRT01', 'CA Ramesh Rao (Demo)', 'Partner', ROLES.ADMIN, ''),
      mk('MGR01', 'Priya Iyer (Demo)', 'Manager', ROLES.MANAGER, 'PRT01'),
      mk('MGR02', 'Arjun Shah (Demo)', 'Assistant Manager', ROLES.MANAGER, 'PRT01'),
      mk('SNR01', 'Kavya Reddy (Demo)', 'Senior Associate', ROLES.STAFF, 'MGR01'),
      mk('ART01', 'Rahul Verma (Demo)', 'Article Assistant', ROLES.ARTICLE, 'MGR01'),
      mk('ART02', 'Sneha Nair (Demo)', 'Article Assistant', ROLES.ARTICLE, 'MGR02')
    ], 'demo');
    insertMany_('Clients', [
      { ClientCode: 'ABC', Name: 'ABC Auto Components Pvt Ltd', PAN: 'AABCA1234F', GSTIN: '27AABCA1234F1Z5', CIN: 'U34300MH2010PTC123456', ContactPerson: 'Mr. Desai', Email: '', Phone: '9800000001', Address: 'Pune', Partner: 'PRT01', Status: 'Active', CreatedAt: now },
      { ClientCode: 'SUN', Name: 'Sunrise Textiles LLP', PAN: 'ABMFS5678K', GSTIN: '24ABMFS5678K1Z2', CIN: '', ContactPerson: 'Ms. Patel', Email: '', Phone: '9800000002', Address: 'Surat', Partner: 'PRT01', Status: 'Active', CreatedAt: now },
      { ClientCode: 'KAV', Name: 'Kaveri Foods Pvt Ltd', PAN: 'AAECK9012Q', GSTIN: '29AAECK9012Q1Z8', CIN: 'U15400KA2015PTC098765', ContactPerson: 'Mr. Gowda', Email: '', Phone: '9800000003', Address: 'Bengaluru', Partner: 'PRT01', Status: 'Active', CreatedAt: now }
    ], 'demo');
    var start = addDays_(today, -30);
    var P = function (c, s, n, desc, desk, mgr, staff, dl, bh, fee, st) {
      return { ProjectID: c + '-' + s + '-' + fy + '-0' + n, ClientCode: c, Service: s, FY: fy, Description: desc, DeskFileRef: desk, Partner: 'PRT01',
        Manager: mgr, AssignedStaff: staff, StartDate: start, Deadline: dl, BudgetHours: bh, Fee: fee, Status: st, CreatedAt: now };
    };
    var projects = [
      P('ABC', 'SA', 1, 'Statutory audit ' + fy, 'SA/ABC/' + fy + '/DF-01', 'MGR01', 'SNR01,ART01', addDays_(today, 25), 400, 450000, 'WIP'),
      P('ABC', 'GST', 1, 'GST monthly returns', 'GST/ABC/' + fy + '/01', 'MGR02', 'ART02', addDays_(today, 5), 100, 96000, 'WIP'),
      P('SUN', 'DT', 1, 'ITR & assessment support', 'DT/SUN/' + fy + '/01', 'MGR02', 'ART02,SNR01', addDays_(today, 3), 95, 60000, 'Open'),
      P('KAV', 'CA', 1, 'Concurrent audit – stores', 'CA/KAV/' + fy + '/DF-02', 'MGR01', 'SNR01,ART01', addDays_(today, 60), 300, 180000, 'WIP'),
      P('KAV', 'ROC', 1, 'Annual filings AOC-4 / MGT-7', 'ROC/KAV/' + fy + '/01', 'MGR01', 'ART01', addDays_(today, -2), 20, 25000, 'Under Review')
    ];
    insertMany_('Projects', projects, 'demo');

    // Two weeks of timesheets
    var seed = 7;
    var rnd = function () { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
    var work = {
      SNR01: ['ABC-SA-' + fy + '-01', 'KAV-CA-' + fy + '-01', 'SUN-DT-' + fy + '-01'],
      ART01: ['ABC-SA-' + fy + '-01', 'KAV-CA-' + fy + '-01', 'KAV-ROC-' + fy + '-01'],
      ART02: ['ABC-GST-' + fy + '-01', 'SUN-DT-' + fy + '-01'],
      MGR01: ['ABC-SA-' + fy + '-01', 'KAV-CA-' + fy + '-01'],
      MGR02: ['ABC-GST-' + fy + '-01', 'SUN-DT-' + fy + '-01']
    };
    var tasks = ['Vouching – purchases', 'Bank reconciliation review', 'Fixed asset verification', 'GSTR-2B reconciliation', 'Drafting notes to accounts',
      'Stock observation', 'TDS default review', 'Client meeting & queries', 'Ledger scrutiny', 'Working paper review', 'Filing & DSC coordination'];
    var ts = [];
    var n = Number(PropertiesService.getScriptProperties().getProperty('SEQ_TS') || 0);
    for (var back = 14; back >= 1; back--) {
      var d = addDays_(today, -back);
      if (dow_(d) === 7 || holidayOn_(d)) continue;
      Object.keys(work).forEach(function (uid) {
        if (uid === 'ART02' && back === 3) return;           // a missing day to show defaulters
        if (uid === 'ART01' && back === 1) return;
        var left = 8;
        var list = work[uid];
        var k = 0;
        while (left > 0 && k < 3) {
          var h = k === 2 ? left : Math.min(left, [2, 3, 4, 5][Math.floor(rnd() * 4)]);
          var pid = rnd() < 0.12 ? 'NC-TRAIN' : list[Math.floor(rnd() * list.length)];
          var status = back > 4 ? 'Approved' : back > 1 ? 'Submitted' : 'Draft';
          n++;
          ts.push({ EntryID: 'TS-' + ('0000000' + n).slice(-7), UserID: uid, Date: d, ProjectID: pid, Type: pid.indexOf('NC-') === 0 ? 'NC' : 'CH', Hours: h,
            Task: pid === 'NC-TRAIN' ? 'In-house training session' : tasks[Math.floor(rnd() * tasks.length)], Status: status,
            ApprovedBy: status === 'Approved' ? (uid.indexOf('MGR') === 0 ? 'PRT01' : (uid === 'ART02' ? 'MGR02' : 'MGR01')) : '', ApprovedAt: status === 'Approved' ? now : '',
            Comment: '', CreatedAt: now, UpdatedAt: now });
          left -= h; k++;
        }
      });
    }
    PropertiesService.getScriptProperties().setProperty('SEQ_TS', String(n));
    insertMany_('Timesheets', ts, 'demo', true);

    insertMany_('OPE', [
      { ClaimID: nextId_('OPE', 6), UserID: 'SNR01', Date: addDays_(today, -6), ProjectID: 'ABC-SA-' + fy + '-01', Category: 'Travel', Amount: 1850, Description: 'Cab to Chakan plant for stock observation', Recoverable: 'Y', ReceiptURL: '', Status: 'Approved', ApprovedBy: 'MGR01', ApprovedAt: now, ReimbursedOn: '', ReimbRef: '', Comment: '', CreatedAt: now },
      { ClaimID: nextId_('OPE', 6), UserID: 'ART01', Date: addDays_(today, -3), ProjectID: 'KAV-ROC-' + fy + '-01', Category: 'Govt / Filing Fees', Amount: 600, Description: 'Additional fee – AOC-4', Recoverable: 'Y', ReceiptURL: '', Status: 'Claimed', ApprovedBy: '', ApprovedAt: '', ReimbursedOn: '', ReimbRef: '', Comment: '', CreatedAt: now },
      { ClaimID: nextId_('OPE', 6), UserID: 'ART02', Date: addDays_(today, -2), ProjectID: 'SUN-DT-' + fy + '-01', Category: 'Printing & Stationery', Amount: 320, Description: 'Printing of assessment submissions', Recoverable: 'N', ReceiptURL: '', Status: 'Claimed', ApprovedBy: '', ApprovedAt: '', ReimbursedOn: '', ReimbRef: '', Comment: '', CreatedAt: now }
    ], 'demo');
    insertMany_('Leaves', [
      { LeaveID: nextId_('LV', 5), UserID: 'ART01', Type: 'Exam/Study Leave', FromDate: addDays_(today, 10), ToDate: addDays_(today, 14), Days: leaveDays_(addDays_(today, 10), addDays_(today, 14)), Reason: 'CA Final exams', Status: 'Pending', ApprovedBy: '', Comment: '', CreatedAt: now },
      { LeaveID: nextId_('LV', 5), UserID: 'SNR01', Type: 'CL', FromDate: addDays_(today, 4), ToDate: addDays_(today, 4), Days: 1, Reason: 'Personal work', Status: 'Approved', ApprovedBy: 'MGR01', Comment: '', CreatedAt: now }
    ], 'demo');
    audit_('demo', 'DEMO_LOAD', 'System', 'demo', 'Demo data loaded');
    var msg = 'Demo data loaded. Demo logins (password Demo@1234): PRT01 (partner/admin), MGR01, MGR02 (managers), SNR01, ART01, ART02 (staff).';
    Logger.log(msg);
    return msg;
  });
}

/** Remove everything created by loadDemoData() */
function clearDemoData() {
  requireOwner_();
  _SS = SpreadsheetApp.getActiveSpreadsheet() || ss_();
  return withLock_(function () {
    var demoProjects = readAll_('Projects').filter(function (p) { return DEMO_CLIENTS.indexOf(p.ClientCode) >= 0; }).map(function (p) { return p.ProjectID; });
    rewrite_('Timesheets', function (r) { return DEMO_USERS.indexOf(r.UserID) < 0 && demoProjects.indexOf(r.ProjectID) < 0; });
    rewrite_('OPE', function (r) { return DEMO_USERS.indexOf(r.UserID) < 0 && demoProjects.indexOf(r.ProjectID) < 0; });
    rewrite_('Leaves', function (r) { return DEMO_USERS.indexOf(r.UserID) < 0; });
    rewrite_('Projects', function (r) { return demoProjects.indexOf(r.ProjectID) < 0; });
    rewrite_('Clients', function (r) { return DEMO_CLIENTS.indexOf(r.ClientCode) < 0; });
    rewrite_('Users', function (r) { return DEMO_USERS.indexOf(r.UserID) < 0; });
    audit_('setup', 'DEMO_CLEAR', 'System', 'demo', 'Demo data removed');
    return 'Demo data removed.';
  });
}

/** Rewrite a table keeping only rows where keep(row) is true. Inside withLock_. */
function rewrite_(table, keep) {
  var rows = readAll_(table);
  var kept = rows.filter(keep);
  if (kept.length === rows.length) return;
  var sh = sheet_(table), n = SCHEMA[table].length;
  if (sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, n).clearContent();
  if (kept.length) sh.getRange(2, 1, kept.length, n).setValues(kept.map(function (o) { return rowOf_(table, o); }));
  invalidate_(table);
}

/** If the admin password is lost: run this from the editor and read the log. */
function emergencyResetAdmin() {
  requireOwner_();
  _SS = SpreadsheetApp.getActiveSpreadsheet() || ss_();
  var r = adminResetPassword_({ UserID: 'setup' }, { UserID: 'ADMIN' });
  var msg = 'New temporary password for ADMIN: ' + r.TempPassword;
  Logger.log(msg);
  try { SpreadsheetApp.getUi().alert(msg); } catch (e) {}
  return msg;
}
