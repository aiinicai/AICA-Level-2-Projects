/**
 * File: Masters.gs
 * Users, Clients, Projects (Project ID generation), Rate Card, Non-chargeable
 * codes, Holidays, Compliance calendar and Settings.
 */

/* ================= USERS ================= */
function listUsers_(u) {
  var ids = visibleUserIds_(u);
  return readAll_('Users').filter(function (x) { return ids.indexOf(x.UserID) >= 0; }).map(publicUser_);
}

function validateUser_(r, isNew) {
  r.UserID = String(r.UserID || '').trim().toUpperCase();
  if (!/^[A-Z0-9._-]{2,20}$/.test(r.UserID)) throw new Error('User ID must be 2–20 letters/numbers (no spaces).');
  if (!String(r.Name || '').trim()) throw new Error('Name is required.');
  if (r.Email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(r.Email)) throw new Error('Invalid email for ' + r.UserID + '.');
  if (r.Role === 'ARTICLES') r.Role = ROLES.ARTICLE;
  if ([ROLES.ADMIN, ROLES.MANAGER, ROLES.STAFF, ROLES.ARTICLE].indexOf(r.Role) < 0) throw new Error('Role must be ADMIN, MANAGER, STAFF or ARTICLE.');
  var desigs = readAll_('RateCard').map(function (d) { return d.Designation; });
  if (desigs.indexOf(r.Designation) < 0) throw new Error('Designation "' + r.Designation + '" is not in the Rate Card.');
  r.ReportsTo = String(r.ReportsTo || '').trim().toUpperCase();
  if (r.ReportsTo) {
    if (r.ReportsTo === r.UserID) throw new Error('A user cannot report to themselves.');
    var boss = findBy_('Users', r.ReportsTo);
    if (!boss && !(r._batch && r._batch.indexOf(r.ReportsTo) >= 0)) throw new Error('ReportsTo user "' + r.ReportsTo + '" does not exist.');
    if (boss && isStaffLike_(boss.Role)) throw new Error(r.UserID + ' cannot report to a ' + boss.Role + ' user (' + r.ReportsTo + ').');
  }
}

/** Create or update a user. New users get a temporary password returned once. */
function saveUser_(admin, r) {
  return withLock_(function () {
    var isNew = !!r._new;
    validateUser_(r, isNew);
    var existing = findBy_('Users', r.UserID);
    if (isNew) {
      if (existing) throw new Error('User ID ' + r.UserID + ' already exists.');
      var temp = defaultPassword_(), salt = newSalt_();
      insert_('Users', {
        UserID: r.UserID, Name: r.Name.trim(), Email: (r.Email || '').trim(), Designation: r.Designation, Role: r.Role,
        ReportsTo: r.ReportsTo, Salt: salt, PwdHash: hash_(salt, temp), MustReset: 'Y', Active: 'Y',
        FailedCount: 0, LockedUntil: '', LastLogin: '', CreatedAt: nowStr_(), FillsTimesheet: r.FillsTimesheet === 'N' ? 'N' : 'Y'
      }, admin.UserID);
      return { UserID: r.UserID, Name: r.Name, TempPassword: temp };
    }
    if (!existing) throw new Error('User not found.');
    if (r.UserID === admin.UserID && (r.Active === 'N' || r.Role !== ROLES.ADMIN)) throw new Error('You cannot deactivate or demote your own account.');
    if (r.ReportsTo && createsCycle_(r.UserID, r.ReportsTo)) throw new Error('This ReportsTo would create a reporting loop.');
    update_('Users', r.UserID, {
      Name: r.Name.trim(), Email: (r.Email || '').trim(), Designation: r.Designation, Role: r.Role,
      ReportsTo: r.ReportsTo, Active: r.Active === 'N' ? 'N' : 'Y', FillsTimesheet: r.FillsTimesheet === 'N' ? 'N' : 'Y'
    }, admin.UserID);
    return { UserID: r.UserID };
  });
}

function createsCycle_(userId, bossId) {
  var seen = {}, cur = bossId, guard = 0;
  while (cur && guard++ < 50) {
    if (cur === userId) return true;
    if (seen[cur]) return true;
    seen[cur] = 1;
    var b = findBy_('Users', cur);
    cur = b ? b.ReportsTo : '';
  }
  return false;
}

/**
 * Bulk create users from an uploaded Excel template (p.file) or pasted CSV (p.csv) with header:
 * UserID, Name, Email, Designation, Role, ReportsTo [, FillsTimesheet]
 * All new users get the standard first-login password (DEFAULT_PASSWORD) and must change it.
 * Nothing is created if any row has an error.
 */
function bulkUsers_(admin, p) {
  var rows = rowsFromUpload_(p, ['UserID', 'Name', 'Designation', 'Role'], 'Users').map(function (g) {
    return { UserID: g('UserID').toUpperCase(), Name: g('Name'), Email: g('Email'), Designation: g('Designation'), Role: g('Role').toUpperCase(), ReportsTo: g('ReportsTo').toUpperCase(),
      FillsTimesheet: g('FillsTimesheet').toUpperCase() === 'N' ? 'N' : 'Y' };
  });
  return withLock_(function () {
    var batchIds = rows.map(function (r) { return r.UserID; });
    var errors = [];
    rows.forEach(function (r, i) {
      r._batch = batchIds;
      try {
        validateUser_(r, true);
        if (findBy_('Users', r.UserID)) throw new Error('already exists');
        if (batchIds.indexOf(r.UserID) !== i) throw new Error('duplicated in the CSV');
      } catch (e) { errors.push('Row ' + (i + 2) + ' (' + r.UserID + '): ' + e.message); }
    });
    if (errors.length) throw new Error('Nothing was created. Fix these rows:\n' + errors.join('\n'));
    var created = [], recs = [];
    rows.forEach(function (r) {
      var temp = defaultPassword_(), salt = newSalt_();
      recs.push({ UserID: r.UserID, Name: r.Name, Email: r.Email, Designation: r.Designation, Role: r.Role, ReportsTo: r.ReportsTo,
        Salt: salt, PwdHash: hash_(salt, temp), MustReset: 'Y', Active: 'Y', FailedCount: 0, LockedUntil: '', LastLogin: '', CreatedAt: nowStr_(), FillsTimesheet: r.FillsTimesheet });
      created.push({ UserID: r.UserID, Name: r.Name, TempPassword: temp });
    });
    insertMany_('Users', recs, admin.UserID);
    return created;
  });
}

function parseCsvLine_(line) {
  var out = [], cur = '', q = false;
  for (var i = 0; i < line.length; i++) {
    var ch = line.charAt(i);
    if (q) {
      if (ch === '"' && line.charAt(i + 1) === '"') { cur += '"'; i++; }
      else if (ch === '"') q = false;
      else cur += ch;
    } else if (ch === '"') q = true;
    else if (ch === ',' || ch === '\t') { out.push(cur); cur = ''; }
    else cur += ch;
  }
  out.push(cur);
  return out;
}

/* ================= BULK UPLOAD: EXCEL TEMPLATES ================= */
var BULK_MAX_ROWS = 500;

/**
 * Turn an upload into row getters. p.file = {name, mimeType, data(base64)} for .xlsx/.xls,
 * or p.csv = pasted / CSV text. Header names are matched ignoring case, spaces and '*'.
 */
function rowsFromUpload_(p, required, sheetName) {
  var grid;
  if (p.file && p.file.data) grid = gridFromExcel_(p.file, sheetName);
  else {
    var lines = String(p.csv || '').replace(/^\ufeff/, '').split(/\r?\n/).filter(function (l) { return l.trim(); });
    grid = lines.map(parseCsvLine_);
  }
  var norm = function (h) { return String(h || '').toLowerCase().replace(/[^a-z0-9]/g, ''); };
  grid = grid.filter(function (r) { return r.some(function (c) { return String(c).trim() !== ''; }); });
  if (grid.length < 2) throw new Error('The file needs the header row and at least one filled row.');
  var head = grid[0].map(norm);
  var idx = function (n) { return head.indexOf(norm(n)); };
  required.forEach(function (c) { if (idx(c) < 0) throw new Error('Column "' + c + '" is missing. Please use the downloaded template.'); });
  var body = grid.slice(1);
  if (body.length > BULK_MAX_ROWS) throw new Error('Please upload at most ' + BULK_MAX_ROWS + ' rows at a time.');
  return body.map(function (c) {
    return function (n) { var i = idx(n); return i >= 0 ? String(c[i] === null || c[i] === undefined ? '' : c[i]).trim() : ''; };
  });
}

/** Convert an uploaded Excel file to a temporary Google Sheet, read it as text, then trash the copy. */
function gridFromExcel_(file, sheetName) {
  var bytes = Utilities.base64Decode(file.data);
  if (bytes.length > 5 * 1024 * 1024) throw new Error('The file is larger than 5 MB.');
  if (!/\.(xlsx|xls|csv)$/i.test(file.name || '')) throw new Error('Please upload the .xlsx template (or a .csv file).');
  if (/\.csv$/i.test(file.name)) return Utilities.parseCsv(Utilities.newBlob(bytes).getDataAsString('UTF-8').replace(/^\ufeff/, ''));
  var b = 'tt' + Utilities.getUuid().replace(/-/g, '');
  var meta = { name: 'tmp_upload_' + Date.now(), mimeType: 'application/vnd.google-apps.spreadsheet' };
  var head = Utilities.newBlob('--' + b + '\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' + JSON.stringify(meta) + '\r\n--' + b +
    '\r\nContent-Type: ' + (file.mimeType || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') + '\r\n\r\n').getBytes();
  var tail = Utilities.newBlob('\r\n--' + b + '--').getBytes();
  var resp = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id', {
    method: 'post', contentType: 'multipart/related; boundary=' + b, payload: head.concat(bytes, tail),
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true
  });
  if (resp.getResponseCode() !== 200) throw new Error('Could not read the Excel file (' + resp.getResponseCode() + '). Save it as .xlsx and try again.');
  var id = JSON.parse(resp.getContentText()).id;
  try {
    var tmp = SpreadsheetApp.openById(id);
    var sh = tmp.getSheetByName(sheetName) || tmp.getSheets()[0];
    var last = sh.getLastRow(), lastC = sh.getLastColumn();
    return last && lastC ? sh.getRange(1, 1, last, lastC).getDisplayValues() : [];
  } finally {
    try { DriveApp.getFileById(id).setTrashed(true); } catch (e) {}
  }
}

/** Build and download the Excel template for 'users' or 'clients' (header row, dropdowns and an Instructions sheet). */
function bulkTemplate_(u, p) {
  var type = p.type === 'clients' ? 'clients' : 'users';
  if (type === 'users' && !isAdmin_(u)) throw new Error('Only admins can upload users.');
  if (type === 'clients' && !isSenior_(u)) throw new Error('Only admins, partners, directors and senior managers can add clients.');
  var desigs = readAll_('RateCard').sort(function (a, b) { return a.SortOrder - b.SortOrder; }).map(function (r) { return r.Designation; });
  var approvers = readAll_('Users').filter(function (x) { return !isStaffLike_(x.Role) && x.Active === 'Y'; }).map(function (x) { return x.UserID; });
  var partners = readAll_('Users').filter(function (x) { return x.Role === ROLES.ADMIN && x.Active === 'Y'; }).map(function (x) { return x.UserID; });
  var def = type === 'users' ? {
    sheet: 'Users', cols: ['UserID', 'Name', 'Email', 'Designation', 'Role', 'ReportsTo', 'FillsTimesheet'],
    lists: { Designation: desigs, Role: [ROLES.STAFF, ROLES.ARTICLE, ROLES.MANAGER, ROLES.ADMIN], ReportsTo: approvers, FillsTimesheet: ['Y', 'N'] },
    example: ['KC002', 'Example Associate', 'associate@example.com', 'Senior Associate', 'STAFF', approvers[0] || 'ADMIN', 'Y'],
    notes: [['UserID*', 'Login ID, 2–20 letters/numbers, no spaces. Must be new.'], ['Name*', 'Full name'], ['Email', 'For reminders (optional)'],
      ['Designation*', 'Must match the rate card: ' + desigs.join(', ')], ['Role*', 'STAFF (own entries), ARTICLE (article assistants, own entries), MANAGER (team & approvals) or ADMIN (partner, everything)'],
      ['ReportsTo', 'User ID of the approver (a MANAGER or ADMIN). Can be someone in the same file.'], ['FillsTimesheet', 'Y (default) or N for a pure admin login'],
      ['Password', 'Every new user gets the standard first-login password and must change it at first sign-in.']]
  } : {
    sheet: 'Clients', cols: CLIENT_UPLOAD_COLS,
    lists: { Partner: partners, Status: ['Active', 'Inactive'] },
    example: ['ABC', 'ABC Auto Components Pvt Ltd', 'AABCA1234F', '27AABCA1234F1Z5', 'U34300MH2010PTC123456', 'Mr. Desai', 'accounts@example.com', '9800000001', 'Pune', partners[0] || '', 'Active'],
    notes: [['ClientCode*', '2–10 letters/numbers, used in Project IDs. Must be new.'], ['Name*', 'Client name'], ['PAN', 'e.g. ABCDE1234F'], ['GSTIN', '15 characters'],
      ['CIN', 'CIN / LLPIN'], ['ContactPerson, Email, Phone, Address', 'Optional'], ['Partner', 'User ID of the assigned partner: ' + partners.join(', ')], ['Status', 'Active (default) or Inactive']]
  };
  var name = 'Bulk_upload_template_' + def.sheet;
  var tmp = SpreadsheetApp.create(name);
  var file = DriveApp.getFileById(tmp.getId());
  try {
    file.moveTo(subFolder_(rootFolder_(), 'Exports'));
    var sh = tmp.getSheets()[0];
    sh.setName(def.sheet);
    var n = def.cols.length;
    sh.getRange(1, 1, 500, n).setNumberFormat('@');
    sh.getRange(1, 1, 1, n).setValues([def.cols]).setFontWeight('bold').setBackground('#1F3A5F').setFontColor('#FFFFFF');
    sh.setFrozenRows(1);
    for (var c = 1; c <= n; c++) sh.setColumnWidth(c, 160);
    def.cols.forEach(function (col, i) {
      var list = def.lists[col];
      if (list && list.length) sh.getRange(2, i + 1, 499, 1).setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(list, true).setAllowInvalid(col === 'ReportsTo').build());
    });
    var ins = tmp.insertSheet('Instructions');
    var rows = [['How to use this template', ''], ['1. Fill one row per ' + (type === 'users' ? 'user' : 'client') + ' on the "' + def.sheet + '" sheet. Columns marked * are required.', ''],
      ['2. Do not rename or reorder the header row.', ''], ['3. Save as .xlsx and upload it with "Bulk upload" in the app. Nothing is created if any row has an error.', ''], ['', ''], ['Column', 'What to enter']]
      .concat(def.notes).concat([['', ''], ['Example row (do not copy into the data sheet as-is)', '']]);
    ins.getRange(1, 1, rows.length, 2).setValues(rows);
    ins.getRange(rows.length + 1, 1, 2, n).setNumberFormat('@').setValues([def.cols, def.example]);
    ins.getRange(1, 1).setFontWeight('bold').setFontSize(13);
    ins.getRange(6, 1, 1, 2).setFontWeight('bold');
    ins.getRange(rows.length + 1, 1, 1, n).setFontWeight('bold');
    ins.setColumnWidth(1, 260); ins.setColumnWidth(2, 520);
    SpreadsheetApp.flush();
    var resp = UrlFetchApp.fetch('https://docs.google.com/spreadsheets/d/' + tmp.getId() + '/export?format=xlsx', { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true });
    if (resp.getResponseCode() !== 200) throw new Error('Template download failed (' + resp.getResponseCode() + '). Please try again.');
    return { filename: name + '.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', data: Utilities.base64Encode(resp.getBlob().getBytes()) };
  } finally {
    try { file.setTrashed(true); } catch (e) {}
  }
}

/* ================= CLIENTS ================= */
function listClients_(u) { return readAll_('Clients'); }

/** Validate and normalise one client record (throws on error). */
function clientRec_(r) {
  r.ClientCode = String(r.ClientCode || '').trim().toUpperCase();
  if (!/^[A-Z0-9]{2,10}$/.test(r.ClientCode)) throw new Error('Client code must be 2–10 letters/numbers, e.g. ABC.');
  if (!String(r.Name || '').trim()) throw new Error('Client name is required.');
  if (r.PAN && !/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(String(r.PAN).toUpperCase())) throw new Error('PAN format looks wrong (e.g. ABCDE1234F).');
  if (r.GSTIN && !/^[0-9]{2}[A-Z0-9]{13}$/.test(String(r.GSTIN).toUpperCase())) throw new Error('GSTIN must be 15 characters.');
  if (r.Email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(r.Email)) throw new Error('Invalid client email.');
  if (r.Partner && !findBy_('Users', String(r.Partner).toUpperCase())) throw new Error('Partner user "' + r.Partner + '" not found.');
  var st = String(r.Status || 'Active');
  st = /^inactive$/i.test(st) ? 'Inactive' : 'Active';
  return {
    ClientCode: r.ClientCode, Name: String(r.Name).trim(), PAN: String(r.PAN || '').toUpperCase(), GSTIN: String(r.GSTIN || '').toUpperCase(),
    CIN: String(r.CIN || '').toUpperCase(), ContactPerson: r.ContactPerson || '', Email: r.Email || '', Phone: r.Phone || '',
    Address: r.Address || '', Partner: String(r.Partner || '').toUpperCase(), Status: st
  };
}

function saveClient_(admin, r) {
  if (!isSenior_(admin)) throw new Error('Only admins, partners, directors and senior managers can add or edit clients.');
  return withLock_(function () {
    var rec = clientRec_(r);
    if (r._new) {
      if (findBy_('Clients', rec.ClientCode)) throw new Error('Client code ' + rec.ClientCode + ' already exists.');
      rec.CreatedAt = nowStr_();
      insert_('Clients', rec, admin.UserID);
    } else update_('Clients', rec.ClientCode, rec, admin.UserID);
    return rec;
  });
}

/** Bulk create clients from the Excel template or CSV. Existing client codes are never overwritten. All-or-nothing. */
var CLIENT_UPLOAD_COLS = ['ClientCode', 'Name', 'PAN', 'GSTIN', 'CIN', 'ContactPerson', 'Email', 'Phone', 'Address', 'Partner', 'Status'];
function bulkClients_(u, p) {
  if (!isSenior_(u)) throw new Error('Only admins, partners, directors and senior managers can add clients.');
  var rows = rowsFromUpload_(p, ['ClientCode', 'Name'], 'Clients').map(function (g) {
    var o = {}; CLIENT_UPLOAD_COLS.forEach(function (c) { o[c] = g(c); }); return o;
  });
  return withLock_(function () {
    var errors = [], recs = [], seen = {};
    rows.forEach(function (r, i) {
      try {
        var rec = clientRec_(r);
        if (findBy_('Clients', rec.ClientCode)) throw new Error('already exists');
        if (seen[rec.ClientCode]) throw new Error('duplicated in the file');
        seen[rec.ClientCode] = 1;
        rec.CreatedAt = nowStr_();
        recs.push(rec);
      } catch (e) { errors.push('Row ' + (i + 2) + ' (' + (r.ClientCode || '?') + '): ' + e.message); }
    });
    if (errors.length) throw new Error('Nothing was created. Fix these rows:\n' + errors.join('\n'));
    insertMany_('Clients', recs, u.UserID);
    return { created: recs.length, codes: recs.map(function (r) { return r.ClientCode; }) };
  });
}

function deleteClient_(admin, p) {
  return withLock_(function () {
    var used = readAll_('Projects').some(function (x) { return x.ClientCode === p.ClientCode; });
    if (used) throw new Error('This client has projects. Mark it Inactive instead of deleting.');
    remove_('Clients', p.ClientCode, admin.UserID);
    return true;
  });
}

/* ================= PROJECTS ================= */
/** Hours booked per project (all non-rejected entries by users who fill timesheets) */
function hoursByProject_() {
  var m = {};
  var skip = nonFilers_();
  readAll_('Timesheets').forEach(function (t) {
    if (t.Type !== 'CH' || t.Status === 'Rejected' || skip[t.UserID]) return;
    m[t.ProjectID] = (m[t.ProjectID] || 0) + t.Hours;
  });
  return m;
}

function listProjects_(u, f) {
  f = f || {};
  var hrs = hoursByProject_();
  var clients = {};
  readAll_('Clients').forEach(function (c) { clients[c.ClientCode] = c.Name; });
  var today = today_();
  var amber = settingNum_('ALERT_AMBER_PCT') || 80, red = settingNum_('ALERT_RED_PCT') || 100;
  return visibleProjects_(u).filter(function (p) {
    if (f.status && p.Status !== f.status) return false;
    if (f.fy && p.FY !== f.fy) return false;
    if (f.service && p.Service !== f.service) return false;
    if (f.client && p.ClientCode !== f.client) return false;
    return true;
  }).map(function (p) {
    var actual = round2_(hrs[p.ProjectID] || 0);
    var pct = p.BudgetHours ? Math.round(actual / p.BudgetHours * 100) : 0;
    var o = {};
    SCHEMA.Projects.forEach(function (c) { o[c] = p[c]; });
    if (!isSenior_(u)) delete o.Fee;
    o.ClientName = clients[p.ClientCode] || '';
    o.ActualHours = actual;
    o.BudgetPct = pct;
    o.Flag = p.BudgetHours && pct >= red ? 'RED' : p.BudgetHours && pct >= amber ? 'AMBER' : 'OK';
    o.DaysLeft = p.Deadline ? diffDays_(today, p.Deadline) : '';
    return o;
  }).sort(function (a, b) { return a.ProjectID < b.ProjectID ? -1 : 1; });
}

/**
 * Create or edit a project.
 * Admins and senior designations: any project. Managers: new projects, and projects where they are the Manager.
 * Only seniors (admins, partners, directors, senior managers) may set the fee; for others the
 * existing fee is kept unchanged (or 0 for a new project).
 */
function saveProject_(admin, r) {
  var senior = isSenior_(admin);
  return withLock_(function () {
    var prior = (!r._new && r.ProjectID) ? findBy_('Projects', r.ProjectID) : null;
    if (!isAdmin_(admin) && !senior && prior && prior.Manager !== admin.UserID) throw new Error('You can only edit projects where you are the manager.');
    if (!isAdmin_(admin) && !senior && !prior && !r.Manager) r.Manager = admin.UserID;
    if (!senior) r.Fee = prior ? prior.Fee : 0;
    var client = findBy_('Clients', String(r.ClientCode || '').toUpperCase());
    if (!client) throw new Error('Select a valid client.');
    if (!SERVICES[r.Service]) throw new Error('Select a service line.');
    if (!/^FY\d{2}$/.test(r.FY || '')) throw new Error('FY must look like FY27 (for 2026-27).');
    ['Partner', 'Manager'].forEach(function (k) {
      r[k] = String(r[k] || '').toUpperCase();
      if (r[k] && !findBy_('Users', r[k])) throw new Error(k + ' user not found.');
    });
    if (!r.Partner) throw new Error('Responsible partner is required.');
    var staff = splitIds_(r.AssignedStaff);
    staff.forEach(function (s) { if (!findBy_('Users', s)) throw new Error('Assigned staff "' + s + '" not found.'); });
    if (r.StartDate && !isDate_(r.StartDate)) throw new Error('Invalid start date.');
    if (r.Deadline && !isDate_(r.Deadline)) throw new Error('Invalid deadline.');
    if (r.StartDate && r.Deadline && r.Deadline < r.StartDate) throw new Error('Deadline is before the start date.');
    if (num_(r.BudgetHours) < 0 || num_(r.Fee) < 0) throw new Error('Budget hours and fee cannot be negative.');
    if (PROJECT_STATUSES.indexOf(r.Status || 'Open') < 0) throw new Error('Invalid status.');
    var rec = {
      ClientCode: client.ClientCode, Service: r.Service, FY: r.FY, Description: r.Description || '', DeskFileRef: r.DeskFileRef || '',
      Partner: r.Partner, Manager: r.Manager, AssignedStaff: staff.join(','), StartDate: r.StartDate || '', Deadline: r.Deadline || '',
      BudgetHours: num_(r.BudgetHours), Fee: num_(r.Fee), Status: r.Status || 'Open'
    };
    if (r._new || !r.ProjectID) {
      var prefix = client.ClientCode + '-' + r.Service + '-' + r.FY + '-';
      var n = 0;
      readAll_('Projects').forEach(function (p) {
        if (p.ProjectID.indexOf(prefix) === 0) n = Math.max(n, Number(p.ProjectID.slice(prefix.length)) || 0);
      });
      rec.ProjectID = prefix + (n + 1 < 10 ? '0' : '') + (n + 1);
      rec.CreatedAt = nowStr_();
      insert_('Projects', rec, admin.UserID);
    } else {
      var ex = findBy_('Projects', r.ProjectID);
      if (!ex) throw new Error('Project not found.');
      // Client / service / FY are part of the ID and cannot change after creation.
      rec.ClientCode = ex.ClientCode; rec.Service = ex.Service; rec.FY = ex.FY;
      update_('Projects', r.ProjectID, rec, admin.UserID);
      rec.ProjectID = r.ProjectID;
    }
    return rec;
  });
}

/** Managers may move status of projects they manage; admins any project. */
function setProjectStatus_(u, p) {
  return withLock_(function () {
    var pr = findBy_('Projects', p.ProjectID);
    if (!pr) throw new Error('Project not found.');
    if (!isAdmin_(u) && pr.Manager !== u.UserID) throw new Error('Only the project manager or an admin can change status.');
    if (PROJECT_STATUSES.indexOf(p.Status) < 0) throw new Error('Invalid status.');
    update_('Projects', p.ProjectID, { Status: p.Status }, u.UserID);
    return true;
  });
}

/* ================= GENERIC MASTERS ================= */
var MASTER_TABLES = {
  RateCard:   { read: 'A' },
  NCCodes:    { read: 'AMS' },
  Holidays:   { read: 'AMS' },
  Compliance: { read: 'AMS' },
  Settings:   { read: 'A' }
};

function listMaster_(u, p) {
  var cfg = MASTER_TABLES[p.table];
  if (!cfg) throw new Error('Unknown master.');
  if (cfg.read.indexOf(roleCode_(u.Role)) < 0) throw new Error('You do not have permission to view this.');
  var rows = readAll_(p.table).slice();
  if (p.table === 'Settings') {
    var have = {};
    rows.forEach(function (r) { have[r.Key] = 1; });
    DEFAULT_SETTINGS.forEach(function (d) { if (!have[d[0]]) rows.push({ Key: d[0], Value: d[1], Description: d[2] }); });
  }
  if (p.table === 'Holidays') rows.sort(function (a, b) { return a.Date < b.Date ? -1 : 1; });
  if (p.table === 'Compliance') rows.sort(function (a, b) { return a.DueDate < b.DueDate ? -1 : 1; });
  if (p.table === 'RateCard') rows.sort(function (a, b) { return a.SortOrder - b.SortOrder; });
  return rows;
}

function saveMaster_(admin, p) {
  var t = p.table, r = p.record || {};
  if (!MASTER_TABLES[t]) throw new Error('Unknown master.');
  return withLock_(function () {
    if (t === 'Settings') return saveSetting_(r.Key, r.Value, admin.UserID);
    if (t === 'RateCard') {
      r.Designation = String(r.Designation || '').trim();
      if (!r.Designation) throw new Error('Designation is required.');
      if (num_(r.HourlyRate) < 0 || num_(r.DailyRate) < 0) throw new Error('Rate cannot be negative.');
      if (!num_(r.DailyRate) && !num_(r.HourlyRate)) throw new Error('Enter a daily cost rate.');
      // HourlyRate is the legacy column: keep whatever is stored unless a value is sent explicitly.
      if (r.HourlyRate !== undefined && r.HourlyRate !== '') r.HourlyRate = num_(r.HourlyRate); else delete r.HourlyRate;
      r.DailyRate = num_(r.DailyRate); r.SortOrder = num_(r.SortOrder);
    }
    if (t === 'NCCodes') {
      r.Code = String(r.Code || '').trim().toUpperCase();
      if (!/^NC-[A-Z0-9]{2,12}$/.test(r.Code)) throw new Error('Non-chargeable codes must look like NC-TRAIN.');
      r.Active = r.Active === 'N' ? 'N' : 'Y';
    }
    if (t === 'Holidays') {
      if (!isDate_(r.Date)) throw new Error('Enter a valid date.');
      if (!r.Name) throw new Error('Holiday name is required.');
    }
    if (t === 'Compliance') {
      if (!r.Title) throw new Error('Title is required.');
      if (!isDate_(r.DueDate)) throw new Error('Enter a valid due date.');
      if (r.ProjectID && !findBy_('Projects', r.ProjectID)) throw new Error('Linked Project ID not found.');
      if (!r.DueID) { r.DueID = nextId_('DUE', 5); r._new = true; }
    }
    var pk = SCHEMA[t][0];
    var exists = findBy_(t, r[pk]);
    var rec = {};
    SCHEMA[t].forEach(function (c) { if (r.hasOwnProperty(c)) rec[c] = r[c]; });
    if (r._new) {
      if (exists) throw new Error(r[pk] + ' already exists.');
      insert_(t, rec, admin.UserID);
    } else {
      if (!exists) throw new Error('Record not found.');
      update_(t, r[pk], rec, admin.UserID);
    }
    _SETTINGS = null;
    return rec;
  });
}

function deleteMaster_(admin, p) {
  if (!MASTER_TABLES[p.table] || p.table === 'Settings') throw new Error('This cannot be deleted.');
  return withLock_(function () {
    if (p.table === 'RateCard' && readAll_('Users').some(function (u) { return u.Designation === p.key; })) throw new Error('Users still have this designation.');
    if (p.table === 'NCCodes' && readAll_('Timesheets').some(function (t) { return t.ProjectID === p.key; })) throw new Error('Time has been booked to this code. Mark it inactive instead.');
    remove_(p.table, p.key, admin.UserID);
    return true;
  });
}

/** Insert or update a setting. Inside withLock_. */
function saveSetting_(key, value, actor) {
  var def = DEFAULT_SETTINGS.filter(function (d) { return d[0] === key; })[0];
  if (!def) throw new Error('Unknown setting ' + key);
  value = String(value === undefined ? '' : value).trim();
  if (key === 'EMAIL_MODE' && ['AUTO', 'INDIVIDUAL', 'DIGEST', 'OFF'].indexOf(value.toUpperCase()) < 0) throw new Error('EMAIL_MODE must be AUTO, INDIVIDUAL, DIGEST or OFF.');
  if (key === 'EMAIL_MODE') value = value.toUpperCase();
  if (['BACKDATE_DAYS', 'MAX_HOURS_DAY', 'WARN_HOURS_DAY', 'ALERT_AMBER_PCT', 'ALERT_RED_PCT', 'DEADLINE_ALERT_DAYS', 'SESSION_HOURS', 'MAX_RECEIPT_MB', 'STD_HOURS_DAY', 'MARGIN_ALERT_PCT'].indexOf(key) >= 0 && (isNaN(Number(value)) || Number(value) < 0)) throw new Error(key + ' must be a number.');
  if (key === 'DEFAULT_PASSWORD') checkPasswordPolicy_(value);
  if (key === 'STD_HOURS_DAY' && !(Number(value) > 0 && Number(value) <= 24)) throw new Error('STD_HOURS_DAY must be between 1 and 24.');
  if (findBy_('Settings', key)) update_('Settings', key, { Value: value }, actor);
  else insert_('Settings', { Key: key, Value: value, Description: def[2] }, actor);
  _SETTINGS = null;
  return { Key: key, Value: value };
}

/* ================= COMPLIANCE VIEW ================= */
function complianceView_(u, p) {
  var today = today_();
  var month = p.month || today.slice(0, 7);
  var horizon = addDays_(today, settingNum_('DEADLINE_ALERT_DAYS') || 7);
  var all = readAll_('Compliance');
  var projMap = {};
  readAll_('Projects').forEach(function (x) { projMap[x.ProjectID] = x; });
  var visible = isAdmin_(u) ? null : visibleProjects_(u).map(function (x) { return x.ProjectID; });
  var keep = function (c) { return !c.ProjectID || !visible || visible.indexOf(c.ProjectID) >= 0; };
  return {
    month: month,
    items: all.filter(function (c) { return c.DueDate.slice(0, 7) === month && keep(c); }).sort(function (a, b) { return a.DueDate < b.DueDate ? -1 : 1; }),
    upcoming: all.filter(function (c) { return c.DueDate >= today && c.DueDate <= horizon && keep(c); }).sort(function (a, b) { return a.DueDate < b.DueDate ? -1 : 1; }),
    projectDeadlines: visibleProjects_(u).filter(function (x) { return x.Deadline && x.Deadline.slice(0, 7) === month && x.Status !== 'Closed'; })
      .map(function (x) { return { ProjectID: x.ProjectID, Deadline: x.Deadline, Description: x.Description, Status: x.Status }; })
  };
}
