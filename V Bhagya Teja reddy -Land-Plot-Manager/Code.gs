/**
 * LAND & PLOT MANAGER  –  Google Apps Script backend
 * ------------------------------------------------------------------
 * Stores all data in a Google Sheet ("database") and all purchase /
 * sale documents in a Google Drive folder, both inside the Google
 * account that owns this script (your dedicated Gmail).
 *
 * The dashboard (index.html) is the ONLY place where data is entered
 * or changed. The Sheet is the storage layer – do not edit it by hand
 * except in an emergency.
 *
 * ACCESS CONTROL (version 4)
 *   Deploy as:  Execute as = "User accessing the web app"
 *               Who has access = "Anyone with Google account"
 *   Roles (Settings > Users & access in the dashboard):
 *     Admin  – everything, incl. settings and users (owner is always Admin)
 *     Editor – add / edit / delete entries and upload documents
 *     Viewer – read-only
 *   Anyone not listed gets "No access". Saving the user list also shares
 *   the database Sheet and the Drive folder with each person (Viewer or
 *   Editor), so Google itself blocks viewers from writing.
 *
 * Files in this Apps Script project:
 *   Code.gs     – this file
 *   index.html  – the dashboard (File > New > HTML, name it "index")
 * ------------------------------------------------------------------
 */

var APP_NAME = 'Land & Plot Manager';
var ROOT_FOLDER_NAME = 'Land Plot Manager - Documents';

/* ---------- DATABASE SCHEMA ----------
 * Each table = one sheet tab. Field types:
 *   t = text, n = number, d = date (stored as yyyy-mm-dd text)
 */
var SCHEMA = {
  Settings: { key: 't', value: 't' },
  Lands: {
    id: 't', name: 't', location: 't', surveyNo: 't', khata: 't',
    area: 'n', areaUnit: 't', purchaseDate: 'd', seller: 't', deedNo: 't',
    sro: 't', shareA: 'n', shareB: 'n', shares: 't', status: 't', notes: 't',
    createdAt: 't', updatedAt: 't'
  },
  Plots: {
    id: 't', landId: 't', plotNo: 't', areaSqft: 'n', dimensions: 't',
    facing: 't', corner: 't', rate: 'n', status: 't', notes: 't',
    createdAt: 't', updatedAt: 't'
  },
  Sales: {
    id: 't', plotId: 't', landId: 't', buyer: 't', buyerPan: 't', phone: 't',
    address: 't', bookingDate: 'd', agreementDate: 'd', regDate: 'd',
    consideration: 'n', sdv: 'n', docNo: 't',
    tdsDeducted: 'n', status: 't', notes: 't', createdAt: 't', updatedAt: 't'
  },
  Receipts: {
    id: 't', saleId: 't', landId: 't', date: 'd', amount: 'n', mode: 't',
    receivedBy: 't', bankAccount: 't', reference: 't', notes: 't', createdAt: 't', updatedAt: 't'
  },
  Expenses: {
    id: 't', landId: 't', date: 'd', category: 't', description: 't',
    amount: 'n', paidBy: 't', mode: 't', bankAccount: 't', reference: 't', notes: 't',
    createdAt: 't', updatedAt: 't'
  },
  Transfers: {
    id: 't', landId: 't', date: 'd', fromPartner: 't', toPartner: 't',
    amount: 'n', mode: 't', bankAccount: 't', notes: 't', createdAt: 't', updatedAt: 't'
  },
  Documents: {
    id: 't', landId: 't', linkType: 't', linkId: 't', docType: 't',
    docDate: 'd', title: 't', fileName: 't', mimeType: 't', fileId: 't',
    url: 't', sizeKB: 'n', notes: 't', createdAt: 't', updatedAt: 't'
  },
  Log: {
    timestamp: 't', user: 't', action: 't', table: 't', recordId: 't', summary: 't', changes: 't'
  }
};
/* who created / last changed each record */
['Lands', 'Plots', 'Sales', 'Receipts', 'Expenses', 'Transfers', 'Documents'].forEach(function (t) {
  SCHEMA[t].createdBy = 't';
  SCHEMA[t].updatedBy = 't';
});
var ROLES = ['admin', 'editor', 'viewer'];

/* Records that cannot be deleted while child records exist */
var CHILDREN = {
  Lands: [['Plots', 'landId'], ['Expenses', 'landId'], ['Sales', 'landId'],
          ['Receipts', 'landId'], ['Transfers', 'landId'], ['Documents', 'landId']],
  Plots: [['Sales', 'plotId']],
  Sales: [['Receipts', 'saleId']]
};

var ID_PREFIX = { Lands: 'L', Plots: 'P', Sales: 'S', Receipts: 'R',
                  Expenses: 'E', Transfers: 'T', Documents: 'D' };

/* ================= WEB APP ENTRY ================= */
function doGet() {
  try { ensureSchema_(); } catch (e) { /* viewers cannot change the sheet – ignore */ }
  return HtmlService.createHtmlOutputFromFile('index')
    .setTitle(APP_NAME)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/** Run this ONCE from the editor (Run > setup) to create the database
 *  and Drive folder and to grant permissions. */
function setup() {
  db_(true);
  rootFolder_(true);
  ensureSchema_();
  var me = Session.getEffectiveUser().getEmail();
  if (me) PropertiesService.getScriptProperties().setProperty('OWNER_EMAIL', me.toLowerCase());
  var info = meta_();
  Logger.log('Owner / Admin   : ' + me);
  Logger.log('Database sheet : ' + info.sheetUrl);
  Logger.log('Document folder: ' + info.folderUrl);
  return info;
}

/** Single entry point used by the dashboard via google.script.run */
function api(reqJson) {
  try {
    var req = JSON.parse(reqJson);
    var who = currentUser_();
    var role = roleOf_(who);
    if (role === 'none') {
      throw new Error('ACCESS_DENIED:' + (who || 'unknown') +
        (who ? '' : ' (deployment must be "Execute as: User accessing the web app")'));
    }
    var need = { getAll: 'viewer', getLog: 'viewer', save: 'editor', saveMany: 'editor', remove: 'editor',
                 upload: 'editor', saveSettings: 'admin', saveUsers: 'admin' }[req.action];
    if (!need) throw new Error('Unknown action: ' + req.action);
    if (ROLES.indexOf(role) > ROLES.indexOf(need)) {
      throw new Error('Not allowed: your access is "' + role + '". Only ' + need +
        (need === 'admin' ? '' : ' or admin') + ' can do this.');
    }
    var out;
    switch (req.action) {
      case 'getAll':       out = getAll_(role); break;
      case 'getLog':       out = getLog_(req.limit); break;
      case 'save':         out = withLock_(function () { return save_(req.table, req.record); }); break;
      case 'saveMany':     out = withLock_(function () { return saveMany_(req.table, req.records); }); break;
      case 'remove':       out = withLock_(function () { return remove_(req.table, req.id); }); break;
      case 'saveSettings': out = withLock_(function () { return saveSettings_(req.settings); }); break;
      case 'upload':       out = withLock_(function () { return upload_(req.record, req.file); }); break;
      case 'saveUsers':    out = withLock_(function () { return saveUsers_(req.users); }); break;
    }
    return JSON.stringify({ ok: true, data: out });
  } catch (e) {
    return JSON.stringify({ ok: false, error: String(e && e.message ? e.message : e) });
  }
}

/* ================= CORE ================= */
var _SS = null;
function db_(allowCreate) {
  if (_SS) return _SS;
  _SS = openDb_(allowCreate);
  return _SS;
}
function openDb_(allowCreate) {
  var props = PropertiesService.getScriptProperties();
  var id = props.getProperty('DB_ID');
  if (id) {
    try { return SpreadsheetApp.openById(id); } catch (e) {
      if (!allowCreate) throw new Error('You do not have access to the database Sheet. Ask the admin to add your email in Users & access.');
    }
  }
  if (!allowCreate) {
    var act = null;
    try { act = SpreadsheetApp.getActiveSpreadsheet(); } catch (e) {}
    if (act) { props.setProperty('DB_ID', act.getId()); return act; }
    throw new Error('Database not set up. The owner must run "setup" once from the Apps Script editor.');
  }
  var ss = null;
  try { ss = SpreadsheetApp.getActiveSpreadsheet(); } catch (e) { ss = null; }
  if (!ss) {
    ss = SpreadsheetApp.create('Land Plot Manager - DATABASE');
    try { DriveApp.getFileById(ss.getId()).moveTo(rootFolder_()); } catch (e) {}
  }
  props.setProperty('DB_ID', ss.getId());
  return ss;
}

function rootFolder_(allowCreate) {
  var props = PropertiesService.getScriptProperties();
  var id = props.getProperty('ROOT_FOLDER_ID');
  if (id) {
    try {
      var f = DriveApp.getFolderById(id);
      if (!f.isTrashed()) return f;
    } catch (e) {
      if (!allowCreate) throw new Error('You do not have access to the documents folder. Ask the admin to save Users & access again.');
    }
  }
  if (!allowCreate) throw new Error('Documents folder not set up. The owner must run "setup" once from the Apps Script editor.');
  var it = DriveApp.getFoldersByName(ROOT_FOLDER_NAME);
  var folder = it.hasNext() ? it.next() : DriveApp.createFolder(ROOT_FOLDER_NAME);
  props.setProperty('ROOT_FOLDER_ID', folder.getId());
  return folder;
}

function subFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}

function ensureSchema_() {
  var ss = db_();
  Object.keys(SCHEMA).forEach(function (table) {
    var fields = Object.keys(SCHEMA[table]);
    var sh = ss.getSheetByName(table);
    if (!sh) {
      sh = ss.insertSheet(table);
      sh.getRange(1, 1, 1, fields.length).setValues([fields])
        .setFontWeight('bold').setBackground('#1f3a5f').setFontColor('#ffffff');
      sh.setFrozenRows(1);
    } else {
      var lastCol = Math.max(sh.getLastColumn(), 1);
      var head = sh.getRange(1, 1, 1, lastCol).getValues()[0];
      fields.forEach(function (f) {
        if (head.indexOf(f) === -1) {
          var c = sh.getLastColumn() + 1;
          sh.getRange(1, c).setValue(f).setFontWeight('bold')
            .setBackground('#1f3a5f').setFontColor('#ffffff');
        }
      });
    }
  });
  var def = ss.getSheetByName('Sheet1');
  if (def && ss.getSheets().length > 1 && def.getLastRow() === 0) ss.deleteSheet(def);
}

function headers_(sh) {
  return sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
}

function readTable_(table) {
  var sh = db_().getSheetByName(table);
  if (!sh || sh.getLastRow() < 2) return [];
  var tz = db_().getSpreadsheetTimeZone();
  var values = sh.getRange(1, 1, sh.getLastRow(), sh.getLastColumn()).getValues();
  var head = values[0];
  var rows = [];
  for (var r = 1; r < values.length; r++) {
    var row = values[r];
    if (row.join('') === '') continue;
    var o = {};
    for (var c = 0; c < head.length; c++) {
      var v = row[c];
      if (v instanceof Date) v = Utilities.formatDate(v, tz, 'yyyy-MM-dd');
      o[head[c]] = v;
    }
    rows.push(o);
  }
  return rows;
}

function getAll_(role) {
  if (role !== 'viewer') { try { ensureSchema_(); } catch (e) {} }
  var out = {};
  Object.keys(SCHEMA).forEach(function (t) {
    if (t !== 'Log') out[t] = readTable_(t);
  });
  out.meta = meta_();
  return out;
}

function meta_() {
  var user = currentUser_();
  var folderUrl = '';
  try { folderUrl = rootFolder_().getUrl(); } catch (e) {}
  return {
    sheetUrl: db_().getUrl(),
    folderUrl: folderUrl,
    user: user,
    role: roleOf_(user),
    owner: ownerEmail_(),
    serverTime: new Date().toISOString()
  };
}

function cleanValue_(type, v) {
  if (v === null || v === undefined) return '';
  if (type === 'n') {
    if (v === '') return '';
    var n = Number(String(v).replace(/,/g, ''));
    return isNaN(n) ? '' : n;
  }
  if (type === 'd') {
    var s = String(v).trim();
    if (!s) return '';
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) throw new Error('Invalid date: ' + s);
    return s;
  }
  return String(v).trim();
}

function newId_(table) {
  var p = ID_PREFIX[table] || 'X';
  return p + Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyMMdd') + '-' +
         Utilities.getUuid().replace(/-/g, '').slice(0, 6).toUpperCase();
}

function findRow_(sh, id) {
  var last = sh.getLastRow();
  if (last < 2) return -1;
  var ids = sh.getRange(2, 1, last - 1, 1).getValues();
  for (var i = 0; i < ids.length; i++) {
    if (String(ids[i][0]) === String(id)) return i + 2;
  }
  return -1;
}

function writeRow_(sh, rowIdx, table, rec) {
  var head = headers_(sh);
  var types = SCHEMA[table];
  var vals = [], fmts = [];
  head.forEach(function (h) {
    var type = types[h] || 't';
    vals.push(rec.hasOwnProperty(h) ? rec[h] : '');
    fmts.push(type === 'n' ? '#,##0.00' : '@');
  });
  var rng = sh.getRange(rowIdx, 1, 1, head.length);
  rng.setNumberFormats([fmts]);
  rng.setValues([vals]);
}

function save_(table, record) {
  if (!SCHEMA[table] || table === 'Log' || table === 'Settings') throw new Error('Invalid table');
  var types = SCHEMA[table];
  var sh = db_().getSheetByName(table);
  var now = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd HH:mm:ss');
  var rec = {};
  Object.keys(types).forEach(function (f) {
    if (record.hasOwnProperty(f)) rec[f] = cleanValue_(types[f], record[f]);
  });
  validate_(table, rec);

  ['createdAt', 'updatedAt', 'createdBy', 'updatedBy'].forEach(function (k) { delete rec[k]; });
  var who = currentUser_();
  var rowIdx = rec.id ? findRow_(sh, rec.id) : -1;
  var action, changes = '';
  if (rowIdx > 0) {
    // merge with existing values so untouched columns are preserved
    var head = headers_(sh);
    var existing = sh.getRange(rowIdx, 1, 1, head.length).getValues()[0];
    var merged = {}, diffs = [];
    var tz0 = db_().getSpreadsheetTimeZone();
    head.forEach(function (h, i) { merged[h] = existing[i]; });
    Object.keys(rec).forEach(function (k) {
      var oldV = merged[k];
      if (oldV instanceof Date) oldV = Utilities.formatDate(oldV, tz0, 'yyyy-MM-dd');
      if (String(oldV === undefined ? '' : oldV) !== String(rec[k])) {
        diffs.push(k + ': ' + (oldV === '' || oldV === undefined ? '(blank)' : oldV) + ' → ' + (rec[k] === '' ? '(blank)' : rec[k]));
      }
      merged[k] = rec[k];
    });
    if (!diffs.length) return cleanDates_(merged);           // nothing changed
    merged.updatedAt = now;
    merged.updatedBy = who;
    writeRow_(sh, rowIdx, table, merged);
    rec = merged;
    action = 'UPDATE';
    changes = diffs.join(' | ');
  } else {
    rec.id = rec.id || newId_(table);
    rec.createdAt = now;
    rec.updatedAt = now;
    rec.createdBy = who;
    rec.updatedBy = who;
    writeRow_(sh, sh.getLastRow() + 1, table, rec);
    action = 'CREATE';
  }
  log_(action, table, rec.id, summary_(table, rec), changes);
  return cleanDates_(rec);
}

function cleanDates_(rec) {
  var tz = db_().getSpreadsheetTimeZone();
  Object.keys(rec).forEach(function (k) {
    if (rec[k] instanceof Date) rec[k] = Utilities.formatDate(rec[k], tz, 'yyyy-MM-dd');
  });
  return rec;
}

function saveMany_(table, records) {
  if (!records || !records.length) return [];
  if (records.length > 500) throw new Error('Maximum 500 records at a time');
  return records.map(function (r) { return save_(table, r); });
}

function validate_(table, r) {
  function req(f, label) { if (r.hasOwnProperty(f) && r[f] === '') throw new Error(label + ' is required'); }
  if (table === 'Lands') {
    req('name', 'Land name');
    if (r.hasOwnProperty('shares') && r.shares !== '') {
      var sh;
      try { sh = JSON.parse(r.shares); } catch (e) { throw new Error('Invalid partner shares'); }
      var s = 0;
      Object.keys(sh).forEach(function (k) {
        var v = Number(sh[k]);
        if (isNaN(v) || v < 0) throw new Error('Invalid share for partner ' + k);
        s += v;
      });
      s = Math.round(s * 100) / 100;
      if (Math.abs(s - 100) > 0.01) throw new Error('Partner shares must total 100% (now ' + s + '%)');
    } else if (r.hasOwnProperty('shareA') || r.hasOwnProperty('shareB')) {
      var s2 = Number(r.shareA || 0) + Number(r.shareB || 0);
      if (Math.abs(s2 - 100) > 0.001) throw new Error('Partner shares must total 100% (now ' + s2 + '%)');
    }
  }
  if (table === 'Plots') { req('landId', 'Land'); req('plotNo', 'Plot number'); }
  if (table === 'Sales') { req('plotId', 'Plot'); req('buyer', 'Buyer name'); }
  if (table === 'Receipts') { req('saleId', 'Sale'); req('amount', 'Amount'); req('date', 'Date'); }
  if (table === 'Expenses') { req('landId', 'Land'); req('amount', 'Amount'); req('date', 'Date'); }
  if (table === 'Transfers') { req('landId', 'Land'); req('amount', 'Amount'); }
}

function remove_(table, id) {
  if (!SCHEMA[table] || table === 'Log' || table === 'Settings') throw new Error('Invalid table');
  (CHILDREN[table] || []).forEach(function (c) {
    var kids = readTable_(c[0]).filter(function (x) { return String(x[c[1]]) === String(id); });
    if (kids.length) throw new Error('Cannot delete: ' + kids.length + ' linked record(s) exist in ' +
      c[0] + '. Delete those first.');
  });
  var sh = db_().getSheetByName(table);
  var rowIdx = findRow_(sh, id);
  if (rowIdx < 0) throw new Error('Record not found');
  var head = headers_(sh);
  var existing = sh.getRange(rowIdx, 1, 1, head.length).getValues()[0];
  var rec = {};
  head.forEach(function (h, i) { rec[h] = existing[i]; });
  if (table === 'Documents' && rec.fileId) {
    try { DriveApp.getFileById(rec.fileId).setTrashed(true); } catch (e) {}
  }
  sh.deleteRow(rowIdx);
  var tz = db_().getSpreadsheetTimeZone();
  var snap = {};
  Object.keys(rec).forEach(function (k) {
    var v = rec[k]; if (v instanceof Date) v = Utilities.formatDate(v, tz, 'yyyy-MM-dd');
    if (v !== '' && v !== null) snap[k] = v;
  });
  log_('DELETE', table, id, summary_(table, rec), 'Deleted record: ' + JSON.stringify(snap));
  return { id: id };
}

function saveSettings_(settings) {
  var sh = db_().getSheetByName('Settings');
  var rows = readTable_('Settings');
  var map = {}, changed = [];
  rows.forEach(function (r) { map[r.key] = r.value; });
  Object.keys(settings || {}).forEach(function (k) {
    if (k === 'users') return;                       // users are changed only via saveUsers
    if (String(map[k] || '') !== String(settings[k])) changed.push(k);
    map[k] = String(settings[k]);
  });
  if (sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, sh.getLastColumn()).clearContent();
  var keys = Object.keys(map);
  if (keys.length) {
    var rng = sh.getRange(2, 1, keys.length, 2);
    rng.setNumberFormat('@');
    rng.setValues(keys.map(function (k) { return [k, map[k]]; }));
  }
  log_('UPDATE', 'Settings', '-', 'Settings saved', changed.length ? 'Changed: ' + changed.join(', ') : 'No change');
  return map;
}

function writeSettingsMap_(map) {
  var sh = db_().getSheetByName('Settings');
  if (sh.getLastRow() > 1) sh.getRange(2, 1, sh.getLastRow() - 1, sh.getLastColumn()).clearContent();
  var keys = Object.keys(map);
  if (keys.length) {
    var rng = sh.getRange(2, 1, keys.length, 2);
    rng.setNumberFormat('@');
    rng.setValues(keys.map(function (k) { return [k, map[k]]; }));
  }
}

/* ================= USERS & ACCESS ================= */
function currentUser_() {
  var e = '';
  try { e = Session.getActiveUser().getEmail(); } catch (x) {}
  return String(e || '').trim().toLowerCase();
}

function ownerEmail_() {
  var props = PropertiesService.getScriptProperties();
  var o = props.getProperty('OWNER_EMAIL');
  if (o) return o;
  try {
    o = DriveApp.getFileById(db_().getId()).getOwner().getEmail().toLowerCase();
    if (o) props.setProperty('OWNER_EMAIL', o);
  } catch (e) { o = ''; }
  return o || '';
}

function usersList_() {
  var rows = readTable_('Settings').filter(function (r) { return r.key === 'users'; });
  if (!rows.length || !rows[0].value) return [];
  try { var u = JSON.parse(rows[0].value); return Array.isArray(u) ? u : []; } catch (e) { return []; }
}

function roleOf_(email) {
  if (!email) return 'none';
  if (email === ownerEmail_()) return 'admin';
  var u = usersList_().filter(function (x) { return String(x.email).toLowerCase() === email; })[0];
  if (!u || u.active === false) return 'none';
  return ROLES.indexOf(u.role) >= 0 ? u.role : 'none';
}

function saveUsers_(users) {
  if (!Array.isArray(users)) throw new Error('Invalid user list');
  var owner = ownerEmail_();
  var seen = {}, clean = [];
  users.forEach(function (u) {
    var email = String(u.email || '').trim().toLowerCase();
    if (!email) return;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error('Invalid email: ' + email);
    if (email === owner) return;                       // owner is always admin
    if (seen[email]) throw new Error('Duplicate email: ' + email);
    if (ROLES.indexOf(u.role) < 0) throw new Error('Invalid role for ' + email);
    seen[email] = 1;
    clean.push({ email: email, name: String(u.name || '').trim(), role: u.role });
  });
  var before = usersList_();
  var map = {};
  readTable_('Settings').forEach(function (r) { map[r.key] = r.value; });
  map.users = JSON.stringify(clean);
  writeSettingsMap_(map);

  // keep Google sharing in step with the roles
  var file = DriveApp.getFileById(db_().getId()), folder = rootFolder_();
  var report = [];
  clean.forEach(function (u) {
    var res = { email: u.email, role: u.role, ok: true, msg: '' };
    try {
      if (u.role === 'viewer') {
        try { file.removeEditor(u.email); } catch (e) {}
        try { folder.removeEditor(u.email); } catch (e) {}
        file.addViewer(u.email); folder.addViewer(u.email);
      } else {
        file.addEditor(u.email); folder.addEditor(u.email);
      }
      res.msg = 'Shared as ' + (u.role === 'viewer' ? 'Viewer' : 'Editor');
    } catch (e) { res.ok = false; res.msg = String(e.message || e); }
    report.push(res);
  });
  before.forEach(function (b) {
    var em = String(b.email).toLowerCase();
    if (seen[em]) return;
    var res = { email: em, role: 'removed', ok: true, msg: 'Access removed' };
    try { file.removeEditor(em); } catch (e) {}
    try { file.removeViewer(em); } catch (e) {}
    try { folder.removeEditor(em); } catch (e) {}
    try { folder.removeViewer(em); } catch (e) {}
    report.push(res);
  });
  log_('UPDATE', 'Users', '-', clean.length + ' users',
    clean.map(function (u) { return u.email + '=' + u.role; }).join(', ') +
    (report.some(function (r) { return r.role === 'removed'; }) ? ' | removed: ' +
      report.filter(function (r) { return r.role === 'removed'; }).map(function (r) { return r.email; }).join(', ') : ''));
  return { users: clean, report: report };
}

function getLog_(limit) {
  var sh = db_().getSheetByName('Log');
  if (!sh || sh.getLastRow() < 2) return [];
  limit = Math.min(Number(limit) || 1000, 5000);
  var last = sh.getLastRow(), n = Math.min(limit, last - 1);
  var head = headers_(sh);
  var vals = sh.getRange(last - n + 1, 1, n, head.length).getDisplayValues();
  return vals.reverse().map(function (r) {
    var o = {}; head.forEach(function (h, i) { o[h] = r[i]; }); return o;
  });
}

/* ================= DOCUMENT UPLOAD ================= */
var LINK_FOLDER = {
  Land: '01 Purchase & Title', Plot: '02 Plot Documents', Sale: '03 Sale Documents',
  Expense: '04 Expense Bills', Approval: '05 Approvals & Conversion', Other: '06 Others'
};

function upload_(record, file) {
  if (!file || !file.base64) throw new Error('No file received');
  if (!record.landId) throw new Error('Land is required for a document');
  var lands = readTable_('Lands');
  var land = lands.filter(function (l) { return String(l.id) === String(record.landId); })[0];
  if (!land) throw new Error('Land not found');

  var landFolder = subFolder_(rootFolder_(), safeName_(land.name + ' [' + land.id + ']'));
  var folder = subFolder_(landFolder, LINK_FOLDER[record.linkType] || LINK_FOLDER.Other);

  var bytes = Utilities.base64Decode(file.base64);
  var prefix = (record.docDate || '') + ' ' + (record.docType || '');
  var name = safeName_((prefix.trim() ? prefix.trim() + ' - ' : '') + file.name);
  var blob = Utilities.newBlob(bytes, file.mimeType || 'application/octet-stream', name);
  var f = folder.createFile(blob);

  var rec = {};
  Object.keys(record).forEach(function (k) { rec[k] = record[k]; });
  rec.fileName = name;
  rec.mimeType = file.mimeType || '';
  rec.fileId = f.getId();
  rec.url = f.getUrl();
  rec.sizeKB = Math.round(bytes.length / 1024);
  try {
    return save_('Documents', rec);
  } catch (e) {
    f.setTrashed(true);
    throw e;
  }
}

function safeName_(s) {
  return String(s).replace(/[\\\/:*?"<>|#%]/g, '-').replace(/\s+/g, ' ').trim().slice(0, 150);
}

/* ================= HELPERS ================= */
function withLock_(fn) {
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try { return fn(); } finally { lock.releaseLock(); }
}

function summary_(table, r) {
  switch (table) {
    case 'Lands': return r.name + ' | shares ' + (r.shares || (r.shareA + '/' + r.shareB));
    case 'Plots': return 'Plot ' + r.plotNo + ' | ' + r.areaSqft + ' sqft | ' + r.status;
    case 'Sales': return r.buyer + ' | ₹' + r.consideration + ' | ' + r.status;
    case 'Receipts': return '₹' + r.amount + ' | ' + r.mode + ' | ' + (r.bankAccount || '-') + ' | ' + r.date;
    case 'Expenses': return r.category + ' | ₹' + r.amount + ' | ' + r.paidBy;
    case 'Transfers': return r.fromPartner + ' → ' + r.toPartner + ' ₹' + r.amount;
    case 'Documents': return r.docType + ' | ' + r.fileName;
    default: return '';
  }
}

function log_(action, table, id, summary, changes) {
  try {
    var sh = db_().getSheetByName('Log');
    var head = headers_(sh);
    var o = {
      timestamp: Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd HH:mm:ss'),
      user: currentUser_() || '(unknown)', action: action, table: table, recordId: String(id),
      summary: String(summary || ''), changes: String(changes || '').slice(0, 45000)
    };
    var rng = sh.getRange(sh.getLastRow() + 1, 1, 1, head.length);
    rng.setNumberFormat('@');
    rng.setValues([head.map(function (h) { return o.hasOwnProperty(h) ? o[h] : ''; })]);
  } catch (e) {}
}
