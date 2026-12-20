/**
 * File: Reports.gs
 * Dashboard, report tables (staff utilisation, project budget vs actual,
 * profitability, OPE, timesheet detail, defaulters), Excel/PDF export, audit log.
 */

function rangeOf_(f) {
  var to = f && f.to && isDate_(f.to) ? f.to : today_();
  var from = f && f.from && isDate_(f.from) ? f.from : to.slice(0, 7) + '-01';
  if (from > to) throw new Error('"From" date is after "To" date.');
  if (diffDays_(from, to) > 400) throw new Error('Please choose a period of 13 months or less.');
  return { from: from, to: to };
}

/**
 * Cost per hour for each user, from the rate card.
 * Daily rate ÷ STD_HOURS_DAY (default 8), e.g. ₹10,000 a day ÷ 8 = ₹1,250 an hour, so 5 hours = ₹6,250.
 * Falls back to the older HourlyRate column when a designation has no daily rate yet.
 */
function rateOfUser_() {
  var hrsDay = settingNum_('STD_HOURS_DAY') || 8;
  var rate = {};
  readAll_('RateCard').forEach(function (r) { rate[r.Designation] = r.DailyRate > 0 ? r.DailyRate / hrsDay : r.HourlyRate; });
  var m = {};
  readAll_('Users').forEach(function (u) { m[u.UserID] = rate[u.Designation] || 0; });
  return m;
}

function projectFilter_(f) {
  return function (p) {
    if (!p) return false;
    if (f.client && p.ClientCode !== f.client) return false;
    if (f.service && p.Service !== f.service) return false;
    if (f.partner && p.Partner !== f.partner) return false;
    if (f.fy && p.FY !== f.fy) return false;
    return true;
  };
}

/* ---------- Staff utilisation ---------- */
function staffReport_(u, f) {
  var r = rangeOf_(f), today = today_();
  var ids = visibleUserIds_(u);
  if (f.userId) ids = ids.filter(function (x) { return x === f.userId; });
  var users = readAll_('Users').filter(function (x) { return ids.indexOf(x.UserID) >= 0 && x.Active === 'Y' && fillsTimesheet_(x) && (!f.role || x.Role === f.role); });
  var hol = {};
  readAll_('Holidays').forEach(function (h) { hol[h.Date] = 1; });
  var workDays = dateRange_(r.from, r.to < today ? r.to : today).filter(function (d) { return dow_(d) !== 7 && !hol[d]; });
  var agg = {};
  users.forEach(function (x) { agg[x.UserID] = { ch: 0, nc: 0, dates: {} }; });
  readAll_('Timesheets').forEach(function (t) {
    var a = agg[t.UserID];
    if (!a || t.Status === 'Rejected' || t.Date < r.from || t.Date > r.to) return;
    if (t.Type === 'CH') a.ch += t.Hours; else a.nc += t.Hours;
    a.dates[t.Date] = 1;
  });
  var leaves = readAll_('Leaves').filter(function (l) { return l.Status === 'Approved'; });
  var cols = ['UserID', 'Name', 'Designation', 'Chargeable Hrs', 'Non-chargeable Hrs', 'Total Hrs', 'Utilisation %', 'Days Filled', 'Leave Days', 'Days Missing', 'Role'];
  var rows = users.map(function (x) {
    var a = agg[x.UserID];
    var total = a.ch + a.nc;
    var myLeaves = leaves.filter(function (l) { return l.UserID === x.UserID; });
    var onLeave = function (d) { return myLeaves.some(function (l) { return l.FromDate <= d && l.ToDate >= d; }); };
    var joined = String(x.CreatedAt || '').slice(0, 10);
    var myDays = workDays.filter(function (d) { return !joined || d >= joined; });
    var leaveDays = myDays.filter(onLeave).length;
    var missing = myDays.filter(function (d) { return !a.dates[d] && !onLeave(d); }).length;
    return [x.UserID, x.Name, x.Designation, round2_(a.ch), round2_(a.nc), round2_(total), total ? Math.round(a.ch / total * 100) : 0,
      Object.keys(a.dates).length, leaveDays, missing, ROLE_LABELS[x.Role] || x.Role];
  }).sort(function (a, b) { return b[5] - a[5]; });
  return { title: 'Staff-wise Hours & Utilisation', period: r, columns: cols, rows: rows };
}

/* ---------- Project budget vs actual ---------- */
function projectReport_(u, f) {
  var list = listProjects_(u, { status: f.status, fy: f.fy, service: f.service, client: f.client })
    .filter(function (p) { return !f.partner || p.Partner === f.partner; });
  var cols = ['Project ID', 'Client', 'Service', 'FY', 'Description', 'Desk File Ref', 'Partner', 'Manager', 'Deadline', 'Days Left', 'Budget Hrs', 'Actual Hrs', '% Used', 'Flag', 'Status'];
  var rows = list.map(function (p) {
    return [p.ProjectID, p.ClientName, SERVICES[p.Service] || p.Service, p.FY, p.Description, p.DeskFileRef, p.Partner, p.Manager,
      p.Deadline, p.DaysLeft, p.BudgetHours, p.ActualHours, p.BudgetPct, p.Flag, p.Status];
  });
  return { title: 'Project-wise Budget vs Actual (life-to-date)', columns: cols, rows: rows };
}

/* ---------- Profitability (admin only – uses cost rates) ---------- */
function profitData_(u, f) {
  if (!isAdmin_(u)) throw new Error('Profitability is visible to partners/admins only.');
  var rate = rateOfUser_();
  var skip = nonFilers_();
  var projects = readAll_('Projects').filter(projectFilter_(f));
  var pmap = {};
  projects.forEach(function (p) { pmap[p.ProjectID] = { p: p, hours: 0, cost: 0, opeRec: 0, opeNon: 0 }; });
  readAll_('Timesheets').forEach(function (t) {
    var m = pmap[t.ProjectID];
    if (!m || t.Status === 'Rejected' || skip[t.UserID]) return;
    m.hours += t.Hours;
    m.cost += t.Hours * (rate[t.UserID] || 0);
  });
  readAll_('OPE').forEach(function (c) {
    var m = pmap[c.ProjectID];
    if (!m || (c.Status !== 'Approved' && c.Status !== 'Reimbursed')) return;
    if (c.Recoverable === 'Y') m.opeRec += c.Amount; else m.opeNon += c.Amount;
  });
  return pmap;
}

function profitReport_(u, f) {
  var pmap = profitData_(u, f);
  var by = f.groupBy || 'project';
  var clients = {};
  readAll_('Clients').forEach(function (c) { clients[c.ClientCode] = c.Name; });
  var groups = {};
  Object.keys(pmap).forEach(function (id) {
    var m = pmap[id], p = m.p;
    var key = by === 'client' ? p.ClientCode + ' – ' + (clients[p.ClientCode] || '') : by === 'service' ? (SERVICES[p.Service] || p.Service) : by === 'fy' ? p.FY : by === 'partner' ? p.Partner : id;
    var g = groups[key] || (groups[key] = { fee: 0, hours: 0, cost: 0, opeRec: 0, opeNon: 0, n: 0 });
    g.fee += p.Fee; g.hours += m.hours; g.cost += m.cost; g.opeRec += m.opeRec; g.opeNon += m.opeNon; g.n++;
  });
  var label = { project: 'Project ID', client: 'Client', service: 'Service Line', fy: 'FY', partner: 'Partner' }[by] || 'Group';
  var cols = [label, 'Projects', 'Fee (₹)', 'Hours', 'Time Cost (₹)', 'Non-recoverable OPE (₹)', 'Margin (₹)', 'Margin %', 'Recoverable OPE to bill (₹)', 'Realisation ₹/hr'];
  var rows = Object.keys(groups).map(function (k) {
    var g = groups[k];
    var margin = g.fee - g.cost - g.opeNon;
    return [k, g.n, round2_(g.fee), round2_(g.hours), Math.round(g.cost), round2_(g.opeNon), Math.round(margin),
      g.fee ? Math.round(margin / g.fee * 100) : 0, round2_(g.opeRec), g.hours ? Math.round(g.fee / g.hours) : 0];
  }).sort(function (a, b) { return b[2] - a[2]; });
  return { title: 'Profitability by ' + label + ' (life-to-date)', columns: cols, rows: rows };
}

/* ---------- Project fee vs actual cost (admin only) ---------- */
/**
 * One row per project, life-to-date: fixed agreed fee (the value budget) against actual cost
 * = time cost (hours × daily rate ÷ STD_HOURS_DAY) + non-recoverable OPE.
 * Flags: NO FEE (fee not entered), LOSS (cost above fee), RENEGOTIATE (margin below MARGIN_ALERT_PCT), OK.
 */
var PROJECT_PROFIT_COLS = ['Project ID', 'Client', 'Service', 'Partner', 'Manager', 'Status', 'Fee (₹)', 'Hours', 'Time Cost (₹)', 'Non-recoverable OPE (₹)',
  'Total Cost (₹)', 'Fee Used %', 'Margin (₹)', 'Margin %', 'Recoverable OPE to bill (₹)', 'Flag'];
function projectProfitReport_(u, f) {
  f = f || {};
  var pmap = profitData_(u, f);
  var clients = {};
  readAll_('Clients').forEach(function (c) { clients[c.ClientCode] = c.Name; });
  var alertPct = settingNum_('MARGIN_ALERT_PCT');
  var rows = Object.keys(pmap).filter(function (id) {
    var p = pmap[id].p;
    return !f.status || p.Status === f.status;
  }).map(function (id) {
    var m = pmap[id], p = m.p;
    var cost = m.cost + m.opeNon;
    var margin = p.Fee - cost;
    var mPct = p.Fee ? Math.round(margin / p.Fee * 100) : 0;
    var flag = !p.Fee ? (cost ? 'NO FEE' : 'OK') : margin < 0 ? 'LOSS' : mPct < alertPct ? 'RENEGOTIATE' : 'OK';
    return [id, clients[p.ClientCode] || p.ClientCode, SERVICES[p.Service] || p.Service, p.Partner, p.Manager, p.Status,
      round2_(p.Fee), round2_(m.hours), Math.round(m.cost), round2_(m.opeNon), Math.round(cost),
      p.Fee ? Math.round(cost / p.Fee * 100) : 0, Math.round(margin), mPct, round2_(m.opeRec), flag];
  }).sort(function (a, b) {
    var rank = { LOSS: 0, RENEGOTIATE: 1, 'NO FEE': 2, OK: 3 };
    return (rank[a[15]] - rank[b[15]]) || (a[13] - b[13]);
  });
  return { title: 'Project-wise Fee vs Actual Cost & Profitability (life-to-date)', columns: PROJECT_PROFIT_COLS, rows: rows };
}

/* ---------- OPE ---------- */
function opeReport_(u, f) {
  var r = rangeOf_(f);
  var pf = projectFilter_(f);
  var pm = {};
  readAll_('Projects').forEach(function (p) { pm[p.ProjectID] = p; });
  var list = listClaims_(u, { status: f.status, from: r.from, to: r.to }).filter(function (c) {
    return (!f.userId || c.UserID === f.userId) && pf(pm[c.ProjectID]);
  });
  var cols = ['Claim ID', 'Date', 'Staff', 'Project ID', 'Category', 'Description', 'Amount (₹)', 'Recoverable', 'Status', 'Approved By', 'Reimbursed On', 'Reference', 'Receipt'];
  var rows = list.map(function (c) {
    return [c.ClaimID, c.Date, c.Name, c.ProjectID, c.Category, c.Description, c.Amount, c.Recoverable, c.Status, c.ApprovedBy, c.ReimbursedOn, c.ReimbRef, c.ReceiptURL];
  });
  return { title: 'Out-of-Pocket Expenses', period: r, columns: cols, rows: rows };
}

/* ---------- Timesheet detail ---------- */
function timesheetReport_(u, f) {
  var r = rangeOf_(f);
  var ids = visibleUserIds_(u);
  var users = {};
  readAll_('Users').forEach(function (x) { users[x.UserID] = x.Name; });
  var pm = {};
  readAll_('Projects').forEach(function (p) { pm[p.ProjectID] = p; });
  var pf = projectFilter_(f);
  var anyProjectFilter = f.client || f.service || f.partner || f.fy;
  var rows = readAll_('Timesheets').filter(function (t) {
    if (ids.indexOf(t.UserID) < 0 || t.Date < r.from || t.Date > r.to) return false;
    if (f.userId && t.UserID !== f.userId) return false;
    if (f.status && t.Status !== f.status) return false;
    if (anyProjectFilter && !pf(pm[t.ProjectID])) return false;
    return true;
  }).sort(function (a, b) { return a.Date < b.Date ? -1 : a.Date > b.Date ? 1 : (a.UserID < b.UserID ? -1 : 1); })
    .map(function (t) {
      var p = pm[t.ProjectID];
      return [t.Date, t.UserID, users[t.UserID] || '', t.ProjectID, p ? p.ClientCode : '', t.Type === 'CH' ? 'Chargeable' : 'Non-chargeable', t.Hours, t.Task, t.Status, t.ApprovedBy, t.Comment];
    });
  return { title: 'Timesheet Detail', period: r, columns: ['Date', 'UserID', 'Name', 'Project / Code', 'Client', 'Type', 'Hours', 'Task', 'Status', 'Approved By', 'Comment'], rows: rows };
}

/* ---------- Defaulters for a date ---------- */
function defaulters_(u, date, ids) {
  ids = ids || visibleUserIds_(u);
  if (dow_(date) === 7 || holidayOn_(date)) return [];
  var filled = {};
  readAll_('Timesheets').forEach(function (t) { if (t.Date === date && t.Status !== 'Rejected') filled[t.UserID] = 1; });
  return readAll_('Users').filter(function (x) {
    return ids.indexOf(x.UserID) >= 0 && x.Active === 'Y' && fillsTimesheet_(x) && !filled[x.UserID] && String(x.CreatedAt || '').slice(0, 10) <= date && !leaveOn_(x.UserID, date, ['Approved']);
  }).map(function (x) { return { UserID: x.UserID, Name: x.Name, Designation: x.Designation, ReportsTo: x.ReportsTo, Email: x.Email }; });
}

/** Previous working day (skips Sundays and holidays) */
function prevWorkingDay_(date) {
  var d = addDays_(date, -1), g = 0;
  while ((dow_(d) === 7 || holidayOn_(d)) && g++ < 10) d = addDays_(d, -1);
  return d;
}

/* ---------- Dashboard ---------- */
function dashboard_(u, f) {
  f = f || {};
  var r = rangeOf_(f);
  var staff = staffReport_(u, f);
  var projects = projectReport_(u, { fy: f.fy, service: f.service, client: f.client, partner: f.partner });
  var open = projects.rows.filter(function (p) { return p[14] !== 'Closed'; });
  var ch = 0, nc = 0;
  staff.rows.forEach(function (x) { ch += x[3]; nc += x[4]; });
  var pend = pendingApprovals_(u);
  var defDate = f.defaultersDate && isDate_(f.defaultersDate) ? f.defaultersDate : prevWorkingDay_(today_());

  // hours by service line in the period
  var pm = {};
  readAll_('Projects').forEach(function (p) { pm[p.ProjectID] = p; });
  var ids = visibleUserIds_(u);
  var bySvc = {};
  var skip = nonFilers_();
  readAll_('Timesheets').forEach(function (t) {
    if (t.Status === 'Rejected' || t.Date < r.from || t.Date > r.to || ids.indexOf(t.UserID) < 0 || skip[t.UserID]) return;
    var k = t.Type === 'NC' ? 'Non-chargeable' : (pm[t.ProjectID] ? (SERVICES[pm[t.ProjectID].Service] || 'Other') : 'Other');
    bySvc[k] = (bySvc[k] || 0) + t.Hours;
  });

  var opePending = listClaims_(u, {}).filter(function (c) { return c.Status === 'Claimed' || c.Status === 'Approved'; });
  var out = {
    period: r,
    kpis: {
      totalHours: round2_(ch + nc), chargeableHours: round2_(ch), utilisation: ch + nc ? Math.round(ch / (ch + nc) * 100) : 0,
      openProjects: open.length,
      amber: open.filter(function (p) { return p[13] === 'AMBER'; }).length,
      red: open.filter(function (p) { return p[13] === 'RED'; }).length,
      overdue: open.filter(function (p) { return p[9] !== '' && p[9] < 0; }).length,
      pendingApprovals: pend.timesheets.length + pend.claims.length + pend.leaves.length,
      opePendingAmount: round2_(opePending.reduce(function (s, c) { return s + c.Amount; }, 0)),
      staffCount: staff.rows.length
    },
    staff: staff,
    watchlist: open.filter(function (p) { return p[13] !== 'OK' || (p[9] !== '' && p[9] <= 7); })
      .sort(function (a, b) { return b[12] - a[12]; }).slice(0, 15),
    hoursByService: Object.keys(bySvc).map(function (k) { return { label: k, hours: round2_(bySvc[k]) }; }).sort(function (a, b) { return b.hours - a.hours; }),
    defaulters: { date: defDate, list: defaulters_(u, defDate) },
    projectColumns: projects.columns
  };
  if (isAdmin_(u)) {
    var prof = profitReport_(u, { groupBy: 'service', fy: f.fy, client: f.client, partner: f.partner });
    out.profitByService = prof;
    var pp = projectProfitReport_(u, { fy: f.fy, service: f.service, client: f.client, partner: f.partner });
    var t = { fee: 0, cost: 0, margin: 0, loss: 0, reneg: 0 };
    pp.rows.forEach(function (x) {
      t.fee += x[6]; t.cost += x[10]; t.margin += x[12];
      if (x[15] === 'LOSS') t.loss++;
      if (x[15] === 'RENEGOTIATE') t.reneg++;
    });
    out.projectProfit = pp;
    out.profitTotals = { fee: Math.round(t.fee), cost: Math.round(t.cost), margin: Math.round(t.margin),
      marginPct: t.fee ? Math.round(t.margin / t.fee * 100) : 0, loss: t.loss, renegotiate: t.reneg, alertPct: settingNum_('MARGIN_ALERT_PCT') };
  }
  return out;
}

/* ---------- Generic report dispatcher ---------- */
function report_(u, p) {
  var f = p.filters || {};
  switch (p.type) {
    case 'staff': return staffReport_(u, f);
    case 'projects': return projectReport_(u, f);
    case 'profitability': return profitReport_(u, f);
    case 'projectProfit': return projectProfitReport_(u, f);
    case 'ope': return opeReport_(u, f);
    case 'timesheets': return timesheetReport_(u, f);
    case 'defaulters':
      var d = f.date && isDate_(f.date) ? f.date : today_();
      return { title: 'Timesheet Defaulters – ' + d, columns: ['UserID', 'Name', 'Designation', 'Reports To'],
        rows: defaulters_(u, d).map(function (x) { return [x.UserID, x.Name, x.Designation, x.ReportsTo]; }) };
    default: throw new Error('Unknown report.');
  }
}

/* ---------- Export to Excel / PDF ---------- */
function exportReport_(u, p) {
  var fmt = p.format === 'pdf' ? 'pdf' : 'xlsx';
  var rep = report_(u, p);
  var firm = setting_('FIRM_NAME');
  var folder = subFolder_(rootFolder_(), 'Exports');
  var name = rep.title.replace(/[^\w\s-]/g, '').replace(/\s+/g, '_') + '_' + today_();
  var tmp = SpreadsheetApp.create(name);
  var file = DriveApp.getFileById(tmp.getId());
  try {
    file.moveTo(folder);
    var sh = tmp.getSheets()[0];
    sh.setName('Report');
    var ncol = rep.columns.length;
    var meta = [firm, rep.title, (rep.period ? 'Period: ' + rep.period.from + ' to ' + rep.period.to + '   ' : '') + 'Generated: ' + nowStr_() + ' by ' + u.Name];
    sh.getRange(1, 1, 3, 1).setValues(meta.map(function (m) { return [m]; }));
    sh.getRange(1, 1).setFontSize(14).setFontWeight('bold').setFontColor('#1F3A5F');
    sh.getRange(2, 1).setFontSize(12).setFontWeight('bold');
    sh.getRange(3, 1).setFontColor('#666666');
    sh.getRange(5, 1, 1, ncol).setValues([rep.columns]).setFontWeight('bold').setBackground('#1F3A5F').setFontColor('#FFFFFF').setWrap(true);
    if (rep.rows.length) {
      sh.getRange(6, 1, rep.rows.length, ncol).setValues(rep.rows.map(function (r) {
        return r.map(function (v) { return v === null || v === undefined ? '' : (typeof v === 'string' && /^[=+@]/.test(v) ? "'" + v : v); });
      }));
      sh.getRange(6, 1, rep.rows.length, ncol).setBorder(true, true, true, true, true, true, '#DDDDDD', SpreadsheetApp.BorderStyle.SOLID);
    } else {
      sh.getRange(6, 1).setValue('No records for the selected filters.');
    }
    sh.setFrozenRows(5);
    for (var c = 1; c <= ncol; c++) sh.setColumnWidth(c, 120);
    SpreadsheetApp.flush();
    var url = 'https://docs.google.com/spreadsheets/d/' + tmp.getId() + '/export?format=' + fmt +
      (fmt === 'pdf' ? '&size=A4&portrait=false&fitw=true&gridlines=false&sheetnames=false&printtitle=false&pagenumbers=true&top_margin=0.5&bottom_margin=0.5&left_margin=0.4&right_margin=0.4' : '');
    var resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true });
    if (resp.getResponseCode() !== 200) throw new Error('Export failed (' + resp.getResponseCode() + '). Please try again.');
    var blob = resp.getBlob();
    audit_(u.UserID, 'EXPORT', 'Reports', p.type, fmt);
    return {
      filename: name + '.' + fmt,
      mimeType: fmt === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      data: Utilities.base64Encode(blob.getBytes())
    };
  } finally {
    try { file.setTrashed(true); } catch (e) {}
  }
}

/* ---------- Audit log viewer ---------- */
function auditLog_(u, f) {
  f = f || {};
  var limit = Math.min(Number(f.limit) || 500, 2000);
  var sh = sheet_('AuditLog');
  var last = sh.getLastRow();
  if (last < 2) return [];
  // Read only the newest block of rows to stay fast on large logs.
  var n = Math.min(last - 1, 20000);
  var vals = sh.getRange(last - n + 1, 1, n, SCHEMA.AuditLog.length).getValues();
  var out = [];
  for (var i = vals.length - 1; i >= 0 && out.length < limit; i--) {
    var r = vals[i].map(function (v) { return v instanceof Date ? Utilities.formatDate(v, APP.TZ, 'yyyy-MM-dd HH:mm:ss') : String(v); });
    if (f.userId && r[1] !== f.userId) continue;
    if (f.table && r[3] !== f.table) continue;
    if (f.from && r[0].slice(0, 10) < f.from) continue;
    if (f.to && r[0].slice(0, 10) > f.to) continue;
    if (f.q && r.join(' ').toLowerCase().indexOf(String(f.q).toLowerCase()) < 0) continue;
    out.push({ Timestamp: r[0], UserID: r[1], Action: r[2], Table: r[3], RecordID: r[4], Field: r[5], OldValue: r[6], NewValue: r[7] });
  }
  return out;
}
