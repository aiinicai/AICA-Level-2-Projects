/**
 * File: Db.gs
 * Google Sheets as a database: read / insert / update / delete with locking,
 * per-execution caching, ID generation, audit logging and date helpers.
 */

var _CACHE = {};
var _SS = null;

function ss_() {
  if (_SS) return _SS;
  var id = PropertiesService.getScriptProperties().getProperty('SPREADSHEET_ID');
  _SS = id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
  if (!_SS) throw new Error('Database sheet not found. Run setup() from the Apps Script editor first.');
  return _SS;
}

var _HDR_OK = {};
function sheet_(table) {
  var sh = ss_().getSheetByName(table);
  if (!sh) throw new Error('Missing tab "' + table + '". Run setup() again.');
  if (!_HDR_OK[table]) { ensureHeader_(sh, table); _HDR_OK[table] = true; }
  return sh;
}

/**
 * Backward-compatible schema upgrade: if a newer version of the app added columns at the
 * end of a table, write the missing header cells to the right of the existing ones.
 * Existing rows and columns are never touched; new cells simply start out blank.
 */
function ensureHeader_(sh, table) {
  var cols = SCHEMA[table];
  if (!cols) return;
  var have = sh.getLastColumn();
  if (have >= cols.length) return;
  if (sh.getMaxColumns() < cols.length) sh.insertColumnsAfter(sh.getMaxColumns(), cols.length - sh.getMaxColumns());
  var start = Math.max(have, 0) + 1, n = cols.length - start + 1;
  sh.getRange(1, start, sh.getMaxRows(), n).setNumberFormat('@');
  sh.getRange(1, start, 1, n).setValues([cols.slice(start - 1)]).setFontWeight('bold').setBackground('#1F3A5F').setFontColor('#FFFFFF');
}

/** Run fn while holding the script lock (protects concurrent writes by many users). */
function withLock_(fn) {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) throw new Error('The system is busy. Please try again in a few seconds.');
  try { return fn(); } finally { lock.releaseLock(); }
}

/** Read every row of a table as objects (cached for the rest of this execution). */
function readAll_(table) {
  if (_CACHE[table]) return _CACHE[table];
  var sh = sheet_(table);
  var cols = SCHEMA[table];
  var last = sh.getLastRow();
  var out = [];
  if (last >= 2) {
    var vals = sh.getRange(2, 1, last - 1, cols.length).getValues();
    var nums = NUMERIC[table] || [];
    for (var i = 0; i < vals.length; i++) {
      if (vals[i][0] === '' || vals[i][0] === null) continue;
      var o = { _row: i + 2 };
      for (var c = 0; c < cols.length; c++) {
        var v = vals[i][c];
        if (v instanceof Date) v = Utilities.formatDate(v, APP.TZ, 'yyyy-MM-dd');
        if (nums.indexOf(cols[c]) >= 0) v = (v === '' || v === null) ? 0 : Number(v) || 0;
        else v = (v === null || v === undefined) ? '' : String(v);
        o[cols[c]] = v;
      }
      out.push(o);
    }
  }
  _CACHE[table] = out;
  return out;
}

function invalidate_(table) { delete _CACHE[table]; }

function findBy_(table, key) {
  var pk = SCHEMA[table][0];
  var rows = readAll_(table);
  for (var i = 0; i < rows.length; i++) if (String(rows[i][pk]) === String(key)) return rows[i];
  return null;
}

/** Convert a value to a safe string cell (prevents formula injection). */
function cell_(v) {
  if (v === null || v === undefined) return '';
  var s = String(v);
  if (/^[=+@]/.test(s)) s = "'" + s;
  return s;
}

function rowOf_(table, obj) {
  return SCHEMA[table].map(function (c) { return cell_(obj[c]); });
}

/** Make sure the sheet has room (and text formatting) for n more rows. */
function ensureRows_(sh, needed) {
  var max = sh.getMaxRows();
  if (needed > max) {
    var add = Math.max(500, needed - max);
    sh.insertRowsAfter(max, add);
    sh.getRange(max + 1, 1, add, sh.getMaxColumns()).setNumberFormat('@');
  }
}

/** Insert one or more records. Must be called inside withLock_. */
function insertMany_(table, objs, actor, skipAudit) {
  if (!objs.length) return;
  var sh = sheet_(table);
  var start = sh.getLastRow() + 1;
  ensureRows_(sh, start + objs.length - 1);
  var rows = objs.map(function (o) { return rowOf_(table, o); });
  sh.getRange(start, 1, rows.length, SCHEMA[table].length).setValues(rows);
  if (_CACHE[table]) {
    var nums = NUMERIC[table] || [];
    objs.forEach(function (o, i) {
      var c = { _row: start + i };
      SCHEMA[table].forEach(function (k) { c[k] = nums.indexOf(k) >= 0 ? num_(o[k]) : (o[k] === null || o[k] === undefined ? '' : String(o[k])); });
      _CACHE[table].push(c);
    });
  }
  if (!skipAudit) {
    var pk = SCHEMA[table][0];
    audits_(objs.map(function (o) {
      return [actor, 'CREATE', table, o[pk], '*', '', JSON.stringify(scrub_(table, o))];
    }));
  }
}

function insert_(table, obj, actor) { insertMany_(table, [obj], actor); return obj; }

/** Update fields of a record by primary key. Logs field-level changes. Inside withLock_. */
function update_(table, key, changes, actor) {
  var rec = findBy_(table, key);
  if (!rec) throw new Error(table + ' record not found: ' + key);
  var cols = SCHEMA[table];
  var logs = [];
  var row = cols.map(function (c) {
    if (changes.hasOwnProperty(c) && String(changes[c]) !== String(rec[c])) {
      if (c !== 'PwdHash' && c !== 'Salt') logs.push([actor, 'UPDATE', table, key, c, rec[c], changes[c]]);
      else logs.push([actor, 'UPDATE', table, key, c, '***', '***']);
      return cell_(changes[c]);
    }
    return cell_(rec[c]);
  });
  if (!logs.length) return rec;
  sheet_(table).getRange(rec._row, 1, 1, cols.length).setValues([row]);
  // Keep the cached copy in step instead of re-reading the whole sheet.
  var nums = NUMERIC[table] || [];
  Object.keys(changes).forEach(function (c) {
    if (cols.indexOf(c) < 0) return;
    rec[c] = nums.indexOf(c) >= 0 ? num_(changes[c]) : (changes[c] === null || changes[c] === undefined ? '' : String(changes[c]));
  });
  // Login bookkeeping fields are not worth an audit row each time.
  audits_(logs.filter(function (l) { return ['FailedCount', 'LockedUntil', 'LastLogin'].indexOf(l[4]) < 0; }));
  return rec;
}

/** Update many records at once: list of {key, changes}. Inside withLock_. */
function updateMany_(table, list, actor) {
  list.forEach(function (it) { update_(table, it.key, it.changes, actor); });
}

/** Delete a record by primary key. Inside withLock_. */
function remove_(table, key, actor) {
  var rec = findBy_(table, key);
  if (!rec) throw new Error(table + ' record not found: ' + key);
  sheet_(table).deleteRow(rec._row);
  invalidate_(table);
  audits_([[actor, 'DELETE', table, key, '*', JSON.stringify(scrub_(table, rec)), '']]);
}

function scrub_(table, o) {
  var c = {};
  SCHEMA[table].forEach(function (k) { if (k !== 'PwdHash' && k !== 'Salt') c[k] = o[k]; });
  return c;
}

/** Append audit rows: [actor, action, table, recordId, field, old, new] */
function audits_(rows) {
  if (!rows || !rows.length) return;
  var sh = sheet_('AuditLog');
  var ts = nowStr_();
  var data = rows.map(function (r) {
    return [ts, r[0] || 'system', r[1], r[2], r[3], r[4], trunc_(r[5]), trunc_(r[6])].map(cell_);
  });
  var start = sh.getLastRow() + 1;
  ensureRows_(sh, start + data.length - 1);
  sh.getRange(start, 1, data.length, SCHEMA.AuditLog.length).setValues(data);
  invalidate_('AuditLog');
}

function audit_(actor, action, table, id, detail) {
  audits_([[actor, action, table, id, '', '', detail || '']]);
}

function trunc_(v) { var s = v === null || v === undefined ? '' : String(v); return s.length > 2000 ? s.slice(0, 2000) + '…' : s; }

/** Sequential IDs such as TS-000123 (stored in Script Properties). Inside withLock_. */
function nextId_(prefix, width) {
  var props = PropertiesService.getScriptProperties();
  var k = 'SEQ_' + prefix;
  var n = Number(props.getProperty(k) || '0') + 1;
  props.setProperty(k, String(n));
  var s = String(n);
  while (s.length < (width || 6)) s = '0' + s;
  return prefix + '-' + s;
}

/* ---------------- Settings ---------------- */
var _SETTINGS = null;
function settings_() {
  if (_SETTINGS) return _SETTINGS;
  var m = {};
  DEFAULT_SETTINGS.forEach(function (d) { m[d[0]] = d[1]; });
  readAll_('Settings').forEach(function (r) { m[r.Key] = r.Value; });
  _SETTINGS = m;
  return m;
}
function setting_(k) { return settings_()[k]; }
function settingNum_(k) { return Number(settings_()[k]) || 0; }

/* ---------------- Date helpers (all dates are 'yyyy-MM-dd' strings, IST) ---------------- */
function nowStr_() { return Utilities.formatDate(new Date(), APP.TZ, 'yyyy-MM-dd HH:mm:ss'); }
function today_() { return Utilities.formatDate(new Date(), APP.TZ, 'yyyy-MM-dd'); }
function parseD_(s) { var p = String(s).split('-'); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])); }
function fmtD_(d) {
  var m = d.getUTCMonth() + 1, dd = d.getUTCDate();
  return d.getUTCFullYear() + '-' + (m < 10 ? '0' : '') + m + '-' + (dd < 10 ? '0' : '') + dd;
}
function addDays_(s, n) { var d = parseD_(s); d.setUTCDate(d.getUTCDate() + n); return fmtD_(d); }
function diffDays_(a, b) { return Math.round((parseD_(b) - parseD_(a)) / 86400000); }
/** 1 = Monday ... 7 = Sunday */
function dow_(s) { var d = parseD_(s).getUTCDay(); return d === 0 ? 7 : d; }
function isDate_(s) { return /^\d{4}-\d{2}-\d{2}$/.test(String(s)) && !isNaN(parseD_(s).getTime()); }
function dateRange_(from, to) {
  var out = [], d = from, guard = 0;
  while (d <= to && guard++ < 1000) { out.push(d); d = addDays_(d, 1); }
  return out;
}
/** Indian FY label for a date: 2026-12-17 -> FY27 (i.e. 2026-27) */
function fyOf_(s) {
  var y = +String(s).slice(0, 4), m = +String(s).slice(5, 7);
  var end = m >= 4 ? y + 1 : y;
  return 'FY' + String(end).slice(2);
}

function num_(v) { var n = Number(v); return isNaN(n) ? 0 : n; }
function round2_(n) { return Math.round(n * 100) / 100; }
