/**
 * Ind AS Workings: reminders driven from a Google Sheet.
 * Sheets used: Settings, Leases, Deposits, Reminder log.
 * Run "Ind AS Reminders > Set up sheets" once, fill in your data, then "Install daily trigger".
 * Reminders are a prompt to act. They contain no calculations; the numbers come from the Python workings.
 */

var SHEETS = { settings: 'Settings', leases: 'Leases', deposits: 'Deposits', log: 'Reminder log' };

var DEFAULT_SETTINGS = [
  ['recipients', 'finance.head@example.com', 'Comma-separated e-mail addresses that receive the daily digest'],
  ['lease_payment_lead_days', '3', 'Remind this many days before each monthly lease payment is due'],
  ['lease_expiry_lead_days', '90,30,7', 'Remind at these days before lease expiry (renew, modify or terminate)'],
  ['deposit_lead_days', '30,7', 'Remind at these days before deposit maturity'],
  ['quarter_end_lead_days', '15,7,3', 'Remind at these days before each quarter end (30 Jun, 30 Sep, 31 Dec, 31 Mar)']
];
var LEASE_HEADERS = ['Lease name', 'Commencement date', 'Term (months)', 'Monthly payment', 'Payment day of month', 'Notice period for renewal or exit (days)', 'Status (Active/Closed)'];
var DEPOSIT_HEADERS = ['Deposit name', 'Amount', 'Date paid', 'Maturity date', 'Status (Active/Closed)'];
var LOG_HEADERS = ['Sent on', 'Key', 'Type', 'Item', 'Due date', 'Message'];

// ------------------------------------------------------------------ pure logic (testable)

function startOfDay_(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
function daysBetween_(from, to) { return Math.round((startOfDay_(to) - startOfDay_(from)) / 86400000); }
function iso_(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
function addMonths_(d, n) {
  var t = new Date(d.getFullYear(), d.getMonth() + n, 1), last = new Date(t.getFullYear(), t.getMonth() + 1, 0).getDate();
  return new Date(t.getFullYear(), t.getMonth(), Math.min(d.getDate(), last));
}
function parseDays_(s) {
  return String(s == null ? '' : s).split(',').map(function (x) { return parseInt(x, 10); })
    .filter(function (x) { return !isNaN(x) && x >= 0; }).sort(function (a, b) { return a - b; });
}
function money_(n) { return 'Rs ' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 }); }
function asDate_(v) {
  if (Object.prototype.toString.call(v) === '[object Date]' && !isNaN(v)) return startOfDay_(v);
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v)) { var p = v.split('-'); return new Date(+p[0], +p[1] - 1, +p[2].slice(0, 2)); }
  return null;
}
function isActive_(status) { var s = String(status || 'Active').trim().toLowerCase(); return s === '' || s === 'active'; }

/** Smallest lead (in days) that has been reached, or null. Sending once per lead, even if a day was missed. */
function reachedLead_(daysTo, leads) {
  if (daysTo < 0) return null;
  for (var i = 0; i < leads.length; i++) if (daysTo <= leads[i]) return leads[i];
  return null;
}

function nextPaymentDate_(today, payDay) {
  var d = Math.min(Math.max(parseInt(payDay, 10) || 1, 1), 31), out = null;
  for (var m = 0; m <= 1 && !out; m++) {
    var t = new Date(today.getFullYear(), today.getMonth() + m, 1), last = new Date(t.getFullYear(), t.getMonth() + 1, 0).getDate();
    var c = new Date(t.getFullYear(), t.getMonth(), Math.min(d, last));
    if (c >= today) out = c;
  }
  return out;
}

function nextQuarterEnd_(today) {
  var ends = [];
  for (var y = today.getFullYear() - 1; y <= today.getFullYear() + 1; y++) {
    ends.push(new Date(y, 2, 31), new Date(y, 5, 30), new Date(y, 8, 30), new Date(y, 11, 31));
  }
  ends.sort(function (a, b) { return a - b; });
  for (var i = 0; i < ends.length; i++) if (ends[i] >= today) return ends[i];
}
function quarterLabel_(d) {
  var m = d.getMonth(), y = d.getFullYear(), q = { 5: 1, 8: 2, 11: 3, 2: 4 }[m], fy = m === 2 ? (y - 1) + '-' + String(y).slice(2) : y + '-' + String(y + 1).slice(2);
  return 'Q' + q + ' FY ' + fy;
}

/**
 * data: {settings:{key:value}, leases:[row objects], deposits:[row objects]}, today: Date.
 * Returns reminders: {key, type, item, due (Date), daysTo, text}
 */
function buildReminders_(data, today) {
  today = startOfDay_(today);
  var s = data.settings || {}, out = [];
  function add(type, item, due, lead, text) {
    out.push({ key: [type, item, iso_(due), lead].join('|'), type: type, item: item, due: due, daysTo: daysBetween_(today, due), text: text });
  }
  var payLead = parseDays_(s.lease_payment_lead_days || '3'), expLeads = parseDays_(s.lease_expiry_lead_days || '90,30,7'),
      depLeads = parseDays_(s.deposit_lead_days || '30,7'), qLeads = parseDays_(s.quarter_end_lead_days || '15,7,3');

  (data.leases || []).forEach(function (L) {
    var name = L['Lease name'], start = asDate_(L['Commencement date']), term = parseInt(L['Term (months)'], 10);
    if (!name || !start || !term || !isActive_(L['Status (Active/Closed)'])) return;
    var expiry = new Date(addMonths_(start, term).getTime() - 86400000);
    // monthly payment
    var pd = nextPaymentDate_(today, L['Payment day of month']);
    if (pd && pd >= start && pd <= expiry) {
      var lead = reachedLead_(daysBetween_(today, pd), payLead.length ? [payLead[payLead.length - 1]] : [3]);
      if (lead !== null) add('Lease payment', name, pd, lead, 'Lease payment of ' + money_(L['Monthly payment']) + ' for ' + name + ' is due on ' + iso_(pd) + '.');
    }
    // expiry and renewal notice
    var ld = reachedLead_(daysBetween_(today, expiry), expLeads);
    if (ld !== null) add('Lease expiry', name, expiry, ld, name + ' expires on ' + iso_(expiry) + '. Decide on renewal, modification or termination; a change needs a remeasurement under Ind AS 116.');
    var notice = parseInt(L['Notice period for renewal or exit (days)'], 10);
    if (notice > 0) {
      var nd = new Date(expiry.getTime() - notice * 86400000), nl = reachedLead_(daysBetween_(today, nd), [30, 7, 0]);
      if (nl !== null) add('Lease notice date', name, nd, nl, 'Last date to give notice of renewal or exit for ' + name + ' is ' + iso_(nd) + ' (' + notice + ' days before expiry).');
    }
  });

  (data.deposits || []).forEach(function (D) {
    var name = D['Deposit name'], mat = asDate_(D['Maturity date']);
    if (!name || !mat || !isActive_(D['Status (Active/Closed)'])) return;
    var l = reachedLead_(daysBetween_(today, mat), depLeads);
    if (l !== null) add('Deposit maturity', name, mat, l, 'Deposit ' + name + ' (' + money_(D['Amount']) + ') matures on ' + iso_(mat) + '. Confirm refund or renewal and update the amortisation.');
  });

  var qe = nextQuarterEnd_(today), ql = reachedLead_(daysBetween_(today, qe), qLeads);
  if (ql !== null) add('Quarter-end close', quarterLabel_(qe), qe, ql, quarterLabel_(qe) + ' ends on ' + iso_(qe) + '. Run the lease roll-forward, ECL provision and investment valuation, and get them reviewed.');
  return out;
}

// ------------------------------------------------------------------ sheet plumbing

function readTable_(sheet, headers) {
  var v = sheet.getDataRange().getValues(), rows = [];
  for (var i = 1; i < v.length; i++) {
    var o = {};
    headers.forEach(function (h, j) { o[h] = v[i][j]; });
    rows.push(o);
  }
  return rows;
}
function readData_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet(), st = ss.getSheetByName(SHEETS.settings), settings = {};
  if (!st) throw new Error('Run "Set up sheets" first.');
  st.getDataRange().getValues().slice(1).forEach(function (r) { if (r[0]) settings[String(r[0])] = r[1]; });
  return { settings: settings, leases: readTable_(ss.getSheetByName(SHEETS.leases), LEASE_HEADERS), deposits: readTable_(ss.getSheetByName(SHEETS.deposits), DEPOSIT_HEADERS) };
}

function pending_(data, today) {
  var log = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEETS.log), done = {};
  log.getDataRange().getValues().slice(1).forEach(function (r) { done[String(r[1])] = true; });
  return buildReminders_(data, today).filter(function (r) { return !done[r.key]; });
}

/** Sends one digest e-mail with everything new, then records it so nothing is sent twice. */
function sendReminders() {
  var data = readData_(), list = pending_(data, new Date());
  if (!list.length) return;
  var to = String(data.settings.recipients || '').trim();
  if (!to) throw new Error('Add at least one e-mail address to "recipients" on the Settings sheet.');
  var body = list.map(function (r) { return '- [' + r.type + '] ' + r.text + ' (' + (r.daysTo === 0 ? 'today' : r.daysTo + ' days') + ')'; }).join('\n');
  MailApp.sendEmail(to, 'Ind AS reminders: ' + list.length + ' item(s) need attention', body + '\n\nSent from the Ind AS Workings reminder sheet.');
  var log = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEETS.log), now = new Date();
  list.forEach(function (r) { log.appendRow([now, r.key, r.type, r.item, r.due, r.text]); });
}

function previewReminders() {
  var list = pending_(readData_(), new Date());
  SpreadsheetApp.getUi().alert(list.length ? list.map(function (r) { return r.type + ': ' + r.text; }).join('\n\n') : 'Nothing to send today.');
}

function installDailyTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'sendReminders') ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('sendReminders').timeBased().everyDays(1).atHour(8).create();
  SpreadsheetApp.getUi().alert('Daily trigger installed: reminders are checked every day around 8 am.');
}

function setupSheets() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  function ensure(name, headers, rows) {
    var sh = ss.getSheetByName(name) || ss.insertSheet(name);
    if (sh.getLastRow() === 0) {
      sh.getRange(1, 1, 1, headers.length).setValues([headers]).setFontWeight('bold').setBackground('#dde6f3');
      if (rows && rows.length) sh.getRange(2, 1, rows.length, rows[0].length).setValues(rows);
      sh.setFrozenRows(1); sh.autoResizeColumns(1, headers.length);
    }
  }
  ensure(SHEETS.settings, ['Setting', 'Value', 'What it does'], DEFAULT_SETTINGS);
  ensure(SHEETS.leases, LEASE_HEADERS, [['Head office', new Date(2026, 3, 1), 36, 100000, 1, 90, 'Active'], ['Warehouse', new Date(2025, 9, 1), 60, 250000, 5, 60, 'Active']]);
  ensure(SHEETS.deposits, DEPOSIT_HEADERS, [['Head office deposit', 1000000, new Date(2026, 3, 1), new Date(2031, 2, 31), 'Active']]);
  ensure(SHEETS.log, LOG_HEADERS, []);
  SpreadsheetApp.getUi().alert('Sheets are ready. Replace the sample rows, set the recipients, then use "Preview today\'s reminders".');
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Ind AS Reminders')
    .addItem('Set up sheets', 'setupSheets').addItem("Preview today's reminders", 'previewReminders')
    .addItem('Send reminders now', 'sendReminders').addItem('Install daily trigger', 'installDailyTrigger').addToUi();
}
