'use strict';
const { DatabaseSync, backup: sqliteBackup } = require('node:sqlite'); // built into Node 22.13+; no native compile needed
const path = require('path');
const fs = require('fs');
const { DEFAULTS } = require('./engine');

const DATA_DIR = process.env.DATA_DIR || path.join(__dirname, 'data');
fs.mkdirSync(path.join(DATA_DIR, 'selfies'), { recursive: true });
fs.mkdirSync(path.join(DATA_DIR, 'backups'), { recursive: true });

const raw = new DatabaseSync(process.env.DB_FILE || path.join(DATA_DIR, 'hrms.db'));
raw.exec('PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;');
const db = {
  exec: (s) => raw.exec(s),
  prepare: (s) => raw.prepare(s),
  transaction: (fn) => (...a) => {
    raw.exec('BEGIN IMMEDIATE');
    try { const r = fn(...a); raw.exec('COMMIT'); return r; } catch (e) { try { raw.exec('ROLLBACK'); } catch { /* ignore */ } throw e; }
  },
  backup: (dest) => sqliteBackup(raw, dest),
};

db.exec(`
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','employee')),
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','active','rejected','disabled')),
  failed_logins INTEGER DEFAULT 0, locked_until TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE REFERENCES users(id), emp_code TEXT UNIQUE,
  name TEXT NOT NULL, phone TEXT, email TEXT, dob TEXT, doj TEXT, designation TEXT, uan TEXT,
  pf_applicable INTEGER DEFAULT 1, pf_on_actual INTEGER DEFAULT 0, eps_eligible INTEGER DEFAULT 1,
  leave_opening REAL DEFAULT 0, device_id TEXT, registered_at TEXT NOT NULL DEFAULT (datetime('now')),
  decided_at TEXT, decided_by INTEGER);
CREATE TABLE IF NOT EXISTS salary_structures(
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id), effective_from TEXT NOT NULL,
  basic REAL NOT NULL DEFAULT 0, da REAL NOT NULL DEFAULT 0, hra REAL NOT NULL DEFAULT 0, other_allow REAL NOT NULL DEFAULT 0,
  ot_rate_type TEXT, ot_rate_value REAL, note TEXT, created_by INTEGER, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locations(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL, radius_m INTEGER NOT NULL DEFAULT 100, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS holidays(date TEXT PRIMARY KEY, name TEXT NOT NULL, paid INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS working_days(month TEXT PRIMARY KEY, days REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attendance_logs(
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id), type TEXT NOT NULL CHECK(type IN ('IN','OUT')),
  server_time TEXT NOT NULL, local_date TEXT NOT NULL, lat REAL, lng REAL, accuracy REAL, location_id INTEGER, distance_m REAL,
  device_id TEXT, ip TEXT, user_agent TEXT, selfie TEXT, client_time TEXT, position_time TEXT, flags TEXT,
  prev_hash TEXT, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_att_emp_date ON attendance_logs(employee_id, local_date);
CREATE TRIGGER IF NOT EXISTS att_no_update BEFORE UPDATE ON attendance_logs BEGIN SELECT RAISE(ABORT,'attendance records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS att_no_delete BEFORE DELETE ON attendance_logs BEGIN SELECT RAISE(ABORT,'attendance records are immutable'); END;
CREATE TABLE IF NOT EXISTS attendance_adjustments(
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id), date TEXT NOT NULL, hours REAL NOT NULL,
  reason TEXT NOT NULL, created_by INTEGER, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS attendance_approvals(
  employee_id INTEGER NOT NULL, date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('approved','rejected')), note TEXT,
  decided_by INTEGER, decided_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY(employee_id,date));
CREATE TABLE IF NOT EXISTS ot_approvals(
  employee_id INTEGER NOT NULL, month TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('approved','rejected')), hours REAL, note TEXT,
  decided_by INTEGER, decided_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY(employee_id,month));
CREATE TABLE IF NOT EXISTS leave_requests(
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees(id), from_date TEXT NOT NULL, to_date TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'paid', reason TEXT, status TEXT NOT NULL DEFAULT 'pending', decided_by INTEGER, decided_at TEXT, decision_note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS leave_days(
  id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES leave_requests(id), employee_id INTEGER NOT NULL, date TEXT NOT NULL,
  paid INTEGER NOT NULL, UNIQUE(employee_id, date));
CREATE TABLE IF NOT EXISTS monthly_extras(
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, month TEXT NOT NULL, type TEXT NOT NULL CHECK(type IN ('earning','deduction')),
  label TEXT NOT NULL, amount REAL NOT NULL, created_by INTEGER, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS payroll_runs(
  month TEXT PRIMARY KEY, finalized_at TEXT NOT NULL, finalized_by INTEGER, settings_snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payroll_items(
  month TEXT NOT NULL REFERENCES payroll_runs(month), employee_id INTEGER NOT NULL, emp_code TEXT, name TEXT, uan TEXT, data TEXT NOT NULL,
  PRIMARY KEY(month, employee_id));
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL, detail TEXT, ip TEXT, at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY, sess TEXT NOT NULL, expires INTEGER NOT NULL);
`);

function getSettings() {
  const out = { ...DEFAULTS };
  for (const r of db.prepare('SELECT key,value FROM settings').all()) { try { out[r.key] = JSON.parse(r.value); } catch { /* ignore */ } }
  return out;
}
function setSettings(obj) {
  const st = db.prepare('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value');
  const tx = db.transaction((o) => { for (const [k, v] of Object.entries(o)) if (k in DEFAULTS) st.run(k, JSON.stringify(v)); });
  tx(obj);
}
function audit(userId, action, detail, ip) {
  db.prepare('INSERT INTO audit_log(user_id,action,detail,ip) VALUES(?,?,?,?)').run(userId || null, action, typeof detail === 'string' ? detail : JSON.stringify(detail || {}), ip || null);
}

module.exports = { db, getSettings, setSettings, audit, DATA_DIR };
