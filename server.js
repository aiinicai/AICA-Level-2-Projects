'use strict';
const express = require('express');
const session = require('express-session');
const helmet = require('helmet');
const { rateLimit } = require('express-rate-limit');
const bcrypt = require('bcryptjs');
const crypto = require('crypto');
const path = require('path');
const fs = require('fs');
const { db, getSettings, setSettings, audit, DATA_DIR } = require('./db');
const E = require('./engine');
const P = require('./payroll');
const R = require('./reports');

const app = express();
app.set('trust proxy', process.env.TRUST_PROXY ? 1 : false);
app.use(helmet({
  contentSecurityPolicy: { directives: { defaultSrc: ["'self'"], imgSrc: ["'self'", 'data:', 'blob:'], styleSrc: ["'self'", "'unsafe-inline'"], scriptSrc: ["'self'"], mediaSrc: ["'self'", 'blob:'], connectSrc: ["'self'"] } },
  hsts: !!process.env.HTTPS_ONLY,
}));
app.use(express.json({ limit: '1mb' }));

// ---- session store in SQLite ----
class SqliteStore extends session.Store {
  get(sid, cb) { try { const r = db.prepare('SELECT sess,expires FROM sessions WHERE sid=?').get(sid); if (!r || r.expires < Date.now()) return cb(null, null); cb(null, JSON.parse(r.sess)); } catch (e) { cb(e); } }
  set(sid, sess, cb) { try { const exp = sess.cookie && sess.cookie.expires ? new Date(sess.cookie.expires).getTime() : Date.now() + 864e5; db.prepare('INSERT INTO sessions(sid,sess,expires) VALUES(?,?,?) ON CONFLICT(sid) DO UPDATE SET sess=excluded.sess, expires=excluded.expires').run(sid, JSON.stringify(sess), exp); cb && cb(null); } catch (e) { cb && cb(e); } }
  destroy(sid, cb) { try { db.prepare('DELETE FROM sessions WHERE sid=?').run(sid); cb && cb(null); } catch (e) { cb && cb(e); } }
}
let secret = process.env.SESSION_SECRET;
if (!secret) {
  const f = path.join(DATA_DIR, '.session_secret');
  if (fs.existsSync(f)) secret = fs.readFileSync(f, 'utf8'); else { secret = crypto.randomBytes(32).toString('hex'); fs.writeFileSync(f, secret, { mode: 0o600 }); }
}
app.use(session({
  store: new SqliteStore(), secret, name: 'hrms.sid', resave: false, saveUninitialized: false, rolling: true,
  cookie: { httpOnly: true, sameSite: 'strict', secure: !!process.env.HTTPS_ONLY, maxAge: 8 * 3600 * 1000 },
}));
setInterval(() => { try { db.prepare('DELETE FROM sessions WHERE expires<?').run(Date.now()); } catch { /* ignore */ } }, 3600e3).unref();

// CSRF defence: state-changing requests must carry a custom header (cannot be sent cross-site without CORS).
app.use((req, res, next) => {
  if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method) && req.get('X-Requested-With') !== 'hrms') return res.status(403).json({ error: 'Bad request origin' });
  next();
});

const ah = (fn) => (req, res, next) => Promise.resolve().then(() => fn(req, res, next)).catch((e) => { if (e.status) return res.status(e.status).json({ error: e.message }); console.error(e); res.status(500).json({ error: 'Server error' }); });
const fail = (status, message) => { const e = new Error(message); e.status = status; return e; };
const need = (req, role) => {
  const u = req.session.user;
  if (!u) throw fail(401, 'Please sign in');
  if (role && u.role !== role) throw fail(403, 'Not allowed');
  return u;
};
const admin = (req, res, next) => { try { need(req, 'admin'); next(); } catch (e) { res.status(e.status || 500).json({ error: e.message }); } };
const employee = (req, res, next) => { try { need(req, 'employee'); next(); } catch (e) { res.status(e.status || 500).json({ error: e.message }); } };
const isMonth = (m) => /^\d{4}-(0[1-9]|1[0-2])$/.test(m || '');
const isDate = (d) => /^\d{4}-\d{2}-\d{2}$/.test(d || '') && !isNaN(new Date(d + 'T00:00:00Z'));
const str = (v, max = 200) => (v == null ? null : String(v).trim().slice(0, max));
const num = (v, d = 0) => (v === '' || v == null || isNaN(+v) ? d : +v);
const ip = (req) => req.ip;
const meEmp = (req) => db.prepare('SELECT * FROM employees WHERE user_id=?').get(req.session.user.id);

function passwordOk(p) { return typeof p === 'string' && p.length >= 8 && /[A-Za-z]/.test(p) && /\d/.test(p); }

// ================= AUTH =================
const authLimiter = rateLimit({ windowMs: 15 * 60 * 1000, limit: 40, standardHeaders: true, legacyHeaders: false, message: { error: 'Too many attempts, try again later' } });
const hasAdmin = () => !!db.prepare("SELECT 1 FROM users WHERE role='admin' LIMIT 1").get();

app.get('/api/state', ah((req, res) => {
  const u = req.session.user; const s = getSettings();
  res.json({ needsSetup: !hasAdmin(), user: u || null, company: s.company_name });
}));

app.post('/api/setup', authLimiter, ah((req, res) => {
  if (hasAdmin()) throw fail(403, 'Setup already completed');
  const { username, password, company } = req.body;
  if (!username || !passwordOk(password)) throw fail(400, 'Username required; password needs 8+ characters with letters and numbers');
  db.prepare("INSERT INTO users(username,password_hash,role,status) VALUES(?,?, 'admin','active')").run(str(username, 50).toLowerCase(), bcrypt.hashSync(password, 11));
  if (company) setSettings({ company_name: str(company, 100) });
  audit(null, 'setup', 'admin created', ip(req));
  res.json({ ok: true });
}));

app.post('/api/register', authLimiter, ah((req, res) => {
  const b = req.body;
  if (!b.username || !b.name) throw fail(400, 'Name and username are required');
  if (!passwordOk(b.password)) throw fail(400, 'Password needs 8+ characters with letters and numbers');
  const uname = str(b.username, 50).toLowerCase();
  if (!/^[a-z0-9._-]{3,50}$/.test(uname)) throw fail(400, 'Username: 3-50 letters, numbers, . _ -');
  if (db.prepare('SELECT 1 FROM users WHERE username=?').get(uname)) throw fail(409, 'Username already taken');
  if (b.uan && !/^\d{12}$/.test(String(b.uan))) throw fail(400, 'UAN must be 12 digits');
  const tx = db.transaction(() => {
    const u = db.prepare("INSERT INTO users(username,password_hash,role,status) VALUES(?,?, 'employee','pending')").run(uname, bcrypt.hashSync(b.password, 11));
    db.prepare('INSERT INTO employees(user_id,name,phone,email,dob,designation,uan) VALUES(?,?,?,?,?,?,?)')
      .run(u.lastInsertRowid, str(b.name, 100), str(b.phone, 20), str(b.email, 100), isDate(b.dob) ? b.dob : null, str(b.designation, 80), b.uan ? String(b.uan) : null);
  });
  tx();
  audit(null, 'register', uname, ip(req));
  res.json({ ok: true, message: 'Registration submitted. You can sign in after the employer approves your account.' });
}));

app.post('/api/login', authLimiter, ah((req, res) => {
  const uname = str(req.body.username, 50).toLowerCase();
  const u = db.prepare('SELECT * FROM users WHERE username=?').get(uname);
  const bad = () => { audit(null, 'login_failed', uname, ip(req)); throw fail(401, 'Invalid username or password'); };
  if (!u) { bcrypt.compareSync('x', '$2a$11$abcdefghijklmnopqrstuuYhJcZ0JrA1o4Q8yX3G5lKxk7mUo6K2a'); return bad(); }
  if (u.locked_until && new Date(u.locked_until) > new Date()) throw fail(423, 'Account temporarily locked after repeated failures. Try again in 15 minutes.');
  if (!bcrypt.compareSync(String(req.body.password || ''), u.password_hash)) {
    const n = (u.failed_logins || 0) + 1;
    db.prepare('UPDATE users SET failed_logins=?, locked_until=? WHERE id=?').run(n >= 5 ? 0 : n, n >= 5 ? new Date(Date.now() + 15 * 60e3).toISOString() : null, u.id);
    return bad();
  }
  if (u.status === 'pending') throw fail(403, 'Your registration is awaiting employer approval');
  if (u.status === 'rejected') throw fail(403, 'Your registration was not approved. Contact your employer.');
  if (u.status === 'disabled') throw fail(403, 'Your account has been deactivated. Contact your employer.');
  db.prepare('UPDATE users SET failed_logins=0, locked_until=NULL WHERE id=?').run(u.id);
  req.session.regenerate((err) => {
    if (err) return res.status(500).json({ error: 'Session error' });
    req.session.user = { id: u.id, role: u.role, username: u.username };
    audit(u.id, 'login', '', ip(req));
    res.json({ ok: true, user: req.session.user });
  });
}));

app.post('/api/logout', (req, res) => { req.session.destroy(() => res.json({ ok: true })); });

app.post('/api/change-password', ah((req, res) => {
  const u = need(req); const row = db.prepare('SELECT * FROM users WHERE id=?').get(u.id);
  if (!bcrypt.compareSync(String(req.body.current || ''), row.password_hash)) throw fail(400, 'Current password is incorrect');
  if (!passwordOk(req.body.next)) throw fail(400, 'New password needs 8+ characters with letters and numbers');
  db.prepare('UPDATE users SET password_hash=? WHERE id=?').run(bcrypt.hashSync(req.body.next, 11), u.id);
  audit(u.id, 'password_change', '', ip(req)); res.json({ ok: true });
}));

// ================= ADMIN: EMPLOYEES =================
const empList = (status) => db.prepare(`SELECT e.*, u.username, u.status,
  (SELECT basic+da+hra+other_allow FROM salary_structures s WHERE s.employee_id=e.id ORDER BY effective_from DESC,id DESC LIMIT 1) AS gross
  FROM employees e JOIN users u ON u.id=e.user_id ${status ? 'WHERE u.status=?' : ''} ORDER BY e.id DESC`).all(...(status ? [status] : []));

app.get('/api/admin/employees', admin, ah((req, res) => res.json(empList(req.query.status))));

app.get('/api/admin/employees/:id', admin, ah((req, res) => {
  const e = db.prepare('SELECT e.*,u.username,u.status FROM employees e JOIN users u ON u.id=e.user_id WHERE e.id=?').get(req.params.id);
  if (!e) throw fail(404, 'Not found');
  e.structures = db.prepare('SELECT * FROM salary_structures WHERE employee_id=? ORDER BY effective_from DESC,id DESC').all(e.id);
  e.leave = P.leaveBalance(e.id, P.todayIST());
  res.json(e);
}));

app.post('/api/admin/employees/:id/status', admin, ah((req, res) => {
  const e = db.prepare('SELECT * FROM employees WHERE id=?').get(req.params.id); if (!e) throw fail(404, 'Not found');
  const st = req.body.status;
  if (!['active', 'rejected', 'disabled'].includes(st)) throw fail(400, 'Invalid status');
  const tx = db.transaction(() => {
    db.prepare('UPDATE users SET status=? WHERE id=?').run(st, e.user_id);
    if (st === 'active' && !e.emp_code) {
      let n = db.prepare('SELECT COUNT(*) c FROM employees WHERE emp_code IS NOT NULL').get().c + 1;
      while (db.prepare('SELECT 1 FROM employees WHERE emp_code=?').get('E' + String(n).padStart(4, '0'))) n++;
      const code = 'E' + String(n).padStart(4, '0');
      db.prepare('UPDATE employees SET emp_code=?, doj=COALESCE(doj,?), decided_at=?, decided_by=? WHERE id=?').run(code, P.todayIST(), new Date().toISOString(), req.session.user.id, e.id);
    } else db.prepare('UPDATE employees SET decided_at=?, decided_by=? WHERE id=?').run(new Date().toISOString(), req.session.user.id, e.id);
  });
  tx();
  audit(req.session.user.id, 'employee_' + st, e.name, ip(req)); res.json({ ok: true });
}));

app.put('/api/admin/employees/:id', admin, ah((req, res) => {
  const e = db.prepare('SELECT * FROM employees WHERE id=?').get(req.params.id); if (!e) throw fail(404, 'Not found');
  const b = req.body;
  if (b.uan && !/^\d{12}$/.test(String(b.uan))) throw fail(400, 'UAN must be 12 digits');
  if (b.doj && !isDate(b.doj)) throw fail(400, 'Invalid date of joining');
  db.prepare(`UPDATE employees SET name=?,phone=?,email=?,dob=?,doj=?,designation=?,uan=?,pf_applicable=?,pf_on_actual=?,eps_eligible=?,leave_opening=? WHERE id=?`)
    .run(str(b.name, 100) || e.name, str(b.phone, 20), str(b.email, 100), isDate(b.dob) ? b.dob : null, b.doj || e.doj, str(b.designation, 80), b.uan ? String(b.uan) : null,
      b.pf_applicable ? 1 : 0, b.pf_on_actual ? 1 : 0, b.eps_eligible ? 1 : 0, num(b.leave_opening), e.id);
  audit(req.session.user.id, 'employee_update', { id: e.id }, ip(req)); res.json({ ok: true });
}));

app.post('/api/admin/employees/:id/reset-device', admin, ah((req, res) => {
  db.prepare('UPDATE employees SET device_id=NULL WHERE id=?').run(req.params.id);
  audit(req.session.user.id, 'device_reset', { id: req.params.id }, ip(req)); res.json({ ok: true });
}));

app.post('/api/admin/employees/:id/reset-password', admin, ah((req, res) => {
  if (!passwordOk(req.body.password)) throw fail(400, 'Password needs 8+ characters with letters and numbers');
  const e = db.prepare('SELECT user_id FROM employees WHERE id=?').get(req.params.id); if (!e) throw fail(404, 'Not found');
  db.prepare('UPDATE users SET password_hash=?, failed_logins=0, locked_until=NULL WHERE id=?').run(bcrypt.hashSync(req.body.password, 11), e.user_id);
  audit(req.session.user.id, 'password_reset', { id: req.params.id }, ip(req)); res.json({ ok: true });
}));

app.post('/api/admin/employees/:id/salary', admin, ah((req, res) => {
  const b = req.body;
  if (!isDate(b.effective_from)) throw fail(400, 'Effective-from date required');
  for (const k of ['basic', 'da', 'hra', 'other_allow']) if (num(b[k]) < 0) throw fail(400, 'Amounts cannot be negative');
  const t = ['multiplier', 'fixed'].includes(b.ot_rate_type) ? b.ot_rate_type : null;
  db.prepare('INSERT INTO salary_structures(employee_id,effective_from,basic,da,hra,other_allow,ot_rate_type,ot_rate_value,note,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)')
    .run(req.params.id, b.effective_from, num(b.basic), num(b.da), num(b.hra), num(b.other_allow), t, t ? num(b.ot_rate_value) : null, str(b.note, 200), req.session.user.id);
  audit(req.session.user.id, 'salary_set', { id: req.params.id, ...b }, ip(req)); res.json({ ok: true });
}));

// ================= ADMIN: SETTINGS / LOCATIONS / CALENDAR =================
app.get('/api/admin/settings', admin, ah((req, res) => res.json({
  settings: getSettings(), locations: db.prepare('SELECT * FROM locations ORDER BY id').all(),
  holidays: db.prepare('SELECT * FROM holidays ORDER BY date DESC LIMIT 200').all(), workingDays: db.prepare('SELECT * FROM working_days ORDER BY month DESC LIMIT 36').all(),
})));
app.put('/api/admin/settings', admin, ah((req, res) => {
  const s = req.body || {}; const clean = {};
  const numeric = ['full_day_hours', 'std_daily_hours', 'ot_daily_threshold', 'ot_multiplier', 'sunday_min_days', 'paid_leave_per_year', 'leave_year_start_month', 'pf_ceiling', 'ee_rate', 'er_rate', 'eps_rate', 'eps_max_wage', 'edli_rate', 'edli_max_wage', 'admin_rate', 'admin_min', 'max_accuracy_m', 'max_speed_kmh', 'position_max_age_s', 'min_punch_gap_s'];
  for (const k of numeric) if (k in s) { const v = +s[k]; if (!isFinite(v) || v < 0) throw fail(400, `Invalid ${k}`); clean[k] = v; }
  for (const k of ['ot_cap_potential', 'leave_count_sundays', 'device_binding', 'selfie_required', 'require_day_approval', 'ot_approval_required']) if (k in s) clean[k] = !!s[k];
  if ('sunday_policy' in s) { if (!['paid', 'unpaid', 'conditional'].includes(s.sunday_policy)) throw fail(400, 'Invalid Sunday policy'); clean.sunday_policy = s.sunday_policy; }
  if ('ot_base' in s) { if (!['basic_da', 'gross'].includes(s.ot_base)) throw fail(400, 'Invalid OT base'); clean.ot_base = s.ot_base; }
  if ('attendance_mode' in s) { if (!['simple', 'strict'].includes(s.attendance_mode)) throw fail(400, 'Invalid attendance mode'); clean.attendance_mode = s.attendance_mode; }
  if ('geofence_mode' in s) { if (!['block', 'flag'].includes(s.geofence_mode)) throw fail(400, 'Invalid geofence mode'); clean.geofence_mode = s.geofence_mode; }
  for (const k of ['company_name', 'establishment_code']) if (k in s) clean[k] = str(s[k], 100);
  const cur = getSettings(); const finalized = db.prepare('SELECT COUNT(*) c FROM payroll_runs').get().c;
  setSettings(clean); audit(req.session.user.id, 'settings_update', clean, ip(req));
  res.json({ ok: true, note: finalized ? 'Finalized months keep the settings they were finalized with.' : '', changedFrom: Object.keys(clean).filter((k) => cur[k] !== clean[k]) });
}));
app.post('/api/admin/locations', admin, ah((req, res) => {
  const b = req.body; if (!b.name || !isFinite(+b.lat) || !isFinite(+b.lng) || Math.abs(+b.lat) > 90 || Math.abs(+b.lng) > 180) throw fail(400, 'Name and valid latitude/longitude required');
  db.prepare('INSERT INTO locations(name,lat,lng,radius_m) VALUES(?,?,?,?)').run(str(b.name, 80), +b.lat, +b.lng, Math.max(20, Math.min(5000, num(b.radius_m, 100))));
  audit(req.session.user.id, 'location_add', b.name, ip(req)); res.json({ ok: true });
}));
app.post('/api/admin/locations/:id/toggle', admin, ah((req, res) => { db.prepare('UPDATE locations SET active=1-active WHERE id=?').run(req.params.id); res.json({ ok: true }); }));
app.post('/api/admin/holidays', admin, ah((req, res) => {
  if (!isDate(req.body.date) || !req.body.name) throw fail(400, 'Date and name required');
  db.prepare('INSERT INTO holidays(date,name,paid) VALUES(?,?,?) ON CONFLICT(date) DO UPDATE SET name=excluded.name, paid=excluded.paid').run(req.body.date, str(req.body.name, 80), req.body.paid === false || req.body.paid === 0 ? 0 : 1);
  audit(req.session.user.id, 'holiday_set', req.body, ip(req)); res.json({ ok: true });
}));
app.delete('/api/admin/holidays/:date', admin, ah((req, res) => { if (P.getRun(req.params.date.slice(0, 7))) throw fail(409, 'Month is finalized'); db.prepare('DELETE FROM holidays WHERE date=?').run(req.params.date); res.json({ ok: true }); }));
app.post('/api/admin/working-days', admin, ah((req, res) => {
  if (!isMonth(req.body.month)) throw fail(400, 'Invalid month');
  if (P.getRun(req.body.month)) throw fail(409, 'Month is finalized');
  if (req.body.days === '' || req.body.days == null) db.prepare('DELETE FROM working_days WHERE month=?').run(req.body.month);
  else { const d = +req.body.days; if (!(d > 0 && d <= 31)) throw fail(400, 'Working days must be 1-31'); db.prepare('INSERT INTO working_days(month,days) VALUES(?,?) ON CONFLICT(month) DO UPDATE SET days=excluded.days').run(req.body.month, d); }
  audit(req.session.user.id, 'working_days', req.body, ip(req)); res.json({ ok: true });
}));

// ================= ATTENDANCE =================
const haversine = (a, b, c, d) => { const R6 = 6371000, t = (x) => x * Math.PI / 180; const dl = t(c - a), dg = t(d - b); const h = Math.sin(dl / 2) ** 2 + Math.cos(t(a)) * Math.cos(t(c)) * Math.sin(dg / 2) ** 2; return 2 * R6 * Math.asin(Math.sqrt(h)); };
const lastHash = () => (db.prepare('SELECT hash FROM attendance_logs ORDER BY id DESC LIMIT 1').get() || {}).hash || 'GENESIS';
const rowHash = (prev, r) => crypto.createHash('sha256').update([prev, r.employee_id, r.type, r.server_time, r.lat, r.lng, r.accuracy, r.device_id, r.selfie || ''].join('|')).digest('hex');

app.get('/api/attendance/today', employee, ah((req, res) => {
  const e = meEmp(req); const today = P.todayIST(); const s = getSettings(); const strict = s.attendance_mode === 'strict';
  const logs = db.prepare('SELECT id,type,server_time,distance_m,flags FROM attendance_logs WHERE employee_id=? AND local_date=? ORDER BY id').all(e.id, today);
  const last = db.prepare('SELECT type,server_time FROM attendance_logs WHERE employee_id=? ORDER BY id DESC LIMIT 1').get(e.id);
  res.json({ today, logs, mode: s.attendance_mode, next: last && last.type === 'IN' ? 'OUT' : 'IN', openSince: last && last.type === 'IN' ? last.server_time : null,
    approval: db.prepare('SELECT status FROM attendance_approvals WHERE employee_id=? AND date=?').get(e.id, today) || null,
    rules: { selfie: strict && s.selfie_required, maxAccuracy: s.max_accuracy_m }, locations: db.prepare('SELECT COUNT(*) c FROM locations WHERE active=1').get().c });
}));

app.post('/api/attendance/punch', employee, ah((req, res) => {
  const e = meEmp(req); const s = getSettings(); const b = req.body || {}; const now = new Date(); const strict = s.attendance_mode === 'strict';
  const given = (v) => v !== undefined && v !== null && v !== '';
  let lat = given(b.lat) ? +b.lat : NaN, lng = given(b.lng) ? +b.lng : NaN, acc = given(b.accuracy) ? +b.accuracy : NaN;
  const hasGps = isFinite(lat) && isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180;
  if (!hasGps) { lat = null; lng = null; acc = null; }
  const flags = []; let selfie = null; let loc = null, dist = null; const posT = +b.positionTimestamp;
  const devId = b.deviceId && String(b.deviceId).length >= 16 ? String(b.deviceId) : null;

  if (strict) {
    if (!hasGps) throw fail(400, 'Live GPS location is required. Allow location access and try again.');
    if (!isFinite(acc) || acc > s.max_accuracy_m) throw fail(422, `GPS accuracy is too low (${isFinite(acc) ? Math.round(acc) + ' m' : 'unknown'}). Move to open sky/enable high-accuracy location (limit ${s.max_accuracy_m} m).`);
    if (!isFinite(posT) || Math.abs(now.getTime() - posT) > s.position_max_age_s * 1000) throw fail(422, 'Location reading is stale. Please retry to capture a fresh live location.');
    if (!devId) throw fail(400, 'Device identity missing');
    if (s.device_binding) {
      if (!e.device_id) db.prepare('UPDATE employees SET device_id=? WHERE id=?').run(devId, e.id);
      else if (e.device_id !== devId) { audit(req.session.user.id, 'punch_blocked_device', { emp: e.id }, ip(req)); throw fail(403, 'This device is not registered for your account. Use your registered phone or ask the employer to reset your device.'); }
    }
    if (s.selfie_required) {
      const m = /^data:image\/jpeg;base64,([A-Za-z0-9+/=]+)$/.exec(b.selfie || '');
      if (!m) throw fail(400, 'A live selfie photo is required to mark attendance.');
      const buf = Buffer.from(m[1], 'base64'); if (buf.length < 2000 || buf.length > 600000 || buf[0] !== 0xff || buf[1] !== 0xd8) throw fail(400, 'Invalid selfie image');
      selfie = `${e.id}_${now.getTime()}.jpg`; fs.writeFileSync(path.join(DATA_DIR, 'selfies', selfie), buf);
    }
  }
  const last = db.prepare('SELECT type,server_time,lat,lng FROM attendance_logs WHERE employee_id=? ORDER BY id DESC LIMIT 1').get(e.id);
  const type = last && last.type === 'IN' ? 'OUT' : 'IN';
  if (b.expected && b.expected !== type) throw fail(409, `You are currently ${type === 'OUT' ? 'checked in' : 'checked out'}. Refresh and retry.`);
  if (last) {
    const dt = (now - new Date(last.server_time)) / 1000;
    if (dt < s.min_punch_gap_s) throw fail(429, `Please wait ${Math.ceil(s.min_punch_gap_s - dt)} seconds between punches.`);
    if (strict && last.lat != null && hasGps) {
      const km = haversine(last.lat, last.lng, lat, lng) / 1000; const kmh = km / (dt / 3600);
      if (km > 1 && kmh > s.max_speed_kmh) { audit(req.session.user.id, 'punch_blocked_travel', { emp: e.id, km, kmh }, ip(req)); throw fail(422, 'Location jump between punches is physically impossible; attendance rejected and reported to the employer.'); }
    }
    if (type === 'IN' && dt > 86400 * 2) flags.push('long_gap');
    if (type === 'OUT' && dt > 16 * 3600) flags.push('shift_over_16h');
  }
  if (strict) {
    const locs = db.prepare('SELECT * FROM locations WHERE active=1').all();
    if (!locs.length) flags.push('no_geofence_configured');
    else {
      for (const l of locs) { const d = haversine(lat, lng, l.lat, l.lng); if (dist == null || d < dist) { dist = d; loc = l; } }
      if (dist > loc.radius_m + Math.min(acc, 50)) {
        if (s.geofence_mode === 'block') { audit(req.session.user.id, 'punch_blocked_geofence', { emp: e.id, dist }, ip(req)); throw fail(422, `You are ${Math.round(dist)} m from ${loc.name}. Attendance can only be marked within ${loc.radius_m} m of an authorised location.`); }
        flags.push('outside_geofence');
      }
    }
    if (Number.isInteger(lat) && Number.isInteger(lng)) flags.push('suspicious_coordinates');
  }
  const row = { employee_id: e.id, type, server_time: now.toISOString(), lat, lng, accuracy: acc, device_id: devId, selfie };
  const tx = db.transaction(() => {
    const prev = lastHash(); const hash = rowHash(prev, row);
    db.prepare(`INSERT INTO attendance_logs(employee_id,type,server_time,local_date,lat,lng,accuracy,location_id,distance_m,device_id,ip,user_agent,selfie,client_time,position_time,flags,prev_hash,hash)
      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`).run(e.id, type, row.server_time, E.localDate(row.server_time), lat, lng, acc, loc ? loc.id : null, dist, devId, ip(req), str(req.get('user-agent'), 250), selfie, str(b.clientTime, 40), isFinite(posT) ? new Date(posT).toISOString() : null, flags.join(',') || null, prev, hash);
  });
  tx();
  res.json({ ok: true, type, time: row.server_time, distance: dist == null ? null : Math.round(dist), location: loc ? loc.name : null, flags });
}));

app.get('/api/attendance/month', employee, ah((req, res) => {
  const m = isMonth(req.query.month) ? req.query.month : P.todayIST().slice(0, 7);
  const r = P.computeOne(meEmp(req).id, m); res.json(r);
}));

app.get('/api/admin/attendance/live', admin, ah((req, res) => {
  const date = isDate(req.query.date) ? req.query.date : P.todayIST();
  const rows = db.prepare(`SELECT l.id,l.type,l.server_time,l.lat,l.lng,l.accuracy,l.distance_m,l.flags,l.selfie,l.ip,e.name,e.emp_code,e.id employee_id,loc.name loc
    FROM attendance_logs l JOIN employees e ON e.id=l.employee_id LEFT JOIN locations loc ON loc.id=l.location_id WHERE l.local_date=? ORDER BY l.id DESC`).all(date);
  const active = db.prepare(`SELECT e.id FROM employees e JOIN users u ON u.id=e.user_id WHERE u.status='active'`).all().length;
  const present = new Set(rows.map((r) => r.employee_id)).size;
  res.json({ date, rows, summary: { active, present, absent: active - present } });
}));
app.get('/api/admin/attendance/selfie/:id', admin, ah((req, res) => {
  const r = db.prepare('SELECT selfie FROM attendance_logs WHERE id=?').get(req.params.id);
  if (!r || !r.selfie || !/^[\d_]+\.jpg$/.test(r.selfie)) throw fail(404, 'Not found');
  res.type('jpeg').set('Cache-Control', 'private, max-age=3600').sendFile(path.join(DATA_DIR, 'selfies', r.selfie));
}));
app.get('/api/admin/attendance/verify', admin, ah((req, res) => {
  let prev = 'GENESIS', n = 0;
  for (const r of db.prepare('SELECT * FROM attendance_logs ORDER BY id').iterate()) {
    if (r.prev_hash !== prev || rowHash(prev, r) !== r.hash) return res.json({ ok: false, brokenAt: r.id, checked: n });
    prev = r.hash; n++;
  }
  res.json({ ok: true, checked: n });
}));
app.post('/api/admin/attendance/adjust', admin, ah((req, res) => {
  const b = req.body; const emp = db.prepare('SELECT id FROM employees WHERE id=?').get(b.employee_id);
  if (!emp || !isDate(b.date) || !isFinite(+b.hours) || +b.hours < 0 || +b.hours > 24) throw fail(400, 'Employee, date and hours (0-24) required');
  if (!b.reason || String(b.reason).trim().length < 5) throw fail(400, 'A reason of at least 5 characters is required');
  if (P.getRun(b.date.slice(0, 7))) throw fail(409, 'Month is finalized');
  db.prepare('INSERT INTO attendance_adjustments(employee_id,date,hours,reason,created_by) VALUES(?,?,?,?,?)').run(emp.id, b.date, +b.hours, str(b.reason, 300), req.session.user.id);
  audit(req.session.user.id, 'attendance_adjust', b, ip(req)); res.json({ ok: true });
}));
app.get('/api/admin/attendance/adjustments', admin, ah((req, res) => res.json(db.prepare(`SELECT a.*,e.name,e.emp_code FROM attendance_adjustments a JOIN employees e ON e.id=a.employee_id ORDER BY a.id DESC LIMIT 100`).all())));

// ================= APPROVALS (employer) =================
app.get('/api/admin/day-approvals', admin, ah((req, res) => {
  const m = req.query.month; if (!isMonth(m)) throw fail(400, 'Invalid month');
  const want = req.query.status || 'pending'; const rows = [];
  const emps = db.prepare("SELECT e.id,e.name,e.emp_code FROM employees e JOIN users u ON u.id=e.user_id WHERE u.role='employee' AND u.status IN ('active','disabled')").all();
  const apr = new Map(db.prepare('SELECT * FROM attendance_approvals WHERE date LIKE ?').all(`${m}-%`).map((a) => [a.employee_id + '|' + a.date, a]));
  const adj = new Map(db.prepare('SELECT employee_id,date,hours FROM attendance_adjustments WHERE date LIKE ? ORDER BY id').all(`${m}-%`).map((a) => [a.employee_id + '|' + a.date, a.hours]));
  for (const emp of emps) {
    const logs = db.prepare('SELECT type,server_time FROM attendance_logs WHERE employee_id=? AND local_date LIKE ? ORDER BY server_time').all(emp.id, `${m}-%`);
    if (!logs.length) continue;
    const { sessions, issues } = E.sessionsFromLogs(logs); const days = {};
    for (const l of logs) { const d = E.localDate(l.server_time); (days[d] = days[d] || { ins: [], outs: [], hours: 0, issue: '' }); (l.type === 'IN' ? days[d].ins : days[d].outs).push(l.server_time); }
    for (const x of sessions) days[x.date].hours += x.hours;
    for (const x of issues) if (days[x.date]) days[x.date].issue = x.issue;
    for (const [date, d] of Object.entries(days)) {
      const a = apr.get(emp.id + '|' + date); const adjusted = adj.get(emp.id + '|' + date);
      const status = adjusted !== undefined ? 'approved' : (a ? a.status : 'pending');
      if (want !== 'all' && status !== want) continue;
      rows.push({ employee_id: emp.id, emp_code: emp.emp_code, name: emp.name, date, first_in: d.ins[0] || null, last_out: d.outs[d.outs.length - 1] || null, punches: d.ins.length + d.outs.length,
        hours: E.r2(adjusted !== undefined ? adjusted : d.hours), punched_hours: E.r2(d.hours), issue: d.issue, status, adjusted: adjusted !== undefined, note: a ? a.note : null });
    }
  }
  rows.sort((x, y) => (x.date < y.date ? 1 : x.date > y.date ? -1 : x.name.localeCompare(y.name)));
  res.json(rows);
}));
app.post('/api/admin/day-approvals', admin, ah((req, res) => {
  const b = req.body; const items = Array.isArray(b.items) ? b.items : [b];
  if (!['approved', 'rejected'].includes(b.decision)) throw fail(400, 'Decision must be approved or rejected');
  if (items.length > 500) throw fail(400, 'Too many items');
  const tx = db.transaction(() => {
    for (const it of items) {
      if (!db.prepare('SELECT 1 FROM employees WHERE id=?').get(it.employee_id) || !isDate(it.date)) throw fail(400, 'Invalid employee or date');
      if (P.getRun(it.date.slice(0, 7))) throw fail(409, 'Month is finalized');
      if (b.decision === 'approved' && it.hours != null && it.hours !== '') {
        const h = +it.hours; if (!isFinite(h) || h < 0 || h > 24) throw fail(400, 'Hours must be 0-24');
        const cur = db.prepare('SELECT hours FROM attendance_adjustments WHERE employee_id=? AND date=? ORDER BY id DESC LIMIT 1').get(it.employee_id, it.date);
        const punched = E.r2(E.sessionsFromLogs(db.prepare('SELECT type,server_time FROM attendance_logs WHERE employee_id=? AND local_date=?').all(it.employee_id, it.date)).sessions.reduce((a, x) => a + x.hours, 0));
        if ((cur ? cur.hours : punched) !== E.r2(h)) db.prepare('INSERT INTO attendance_adjustments(employee_id,date,hours,reason,created_by) VALUES(?,?,?,?,?)').run(it.employee_id, it.date, h, str(b.note, 300) || 'Hours edited by employer during approval', req.session.user.id);
      }
      db.prepare(`INSERT INTO attendance_approvals(employee_id,date,status,note,decided_by,decided_at) VALUES(?,?,?,?,?,?)
        ON CONFLICT(employee_id,date) DO UPDATE SET status=excluded.status,note=excluded.note,decided_by=excluded.decided_by,decided_at=excluded.decided_at`).run(it.employee_id, it.date, b.decision, str(b.note, 200), req.session.user.id, new Date().toISOString());
    }
  });
  tx(); audit(req.session.user.id, 'day_' + b.decision, { n: items.length, first: items[0] }, ip(req)); res.json({ ok: true, count: items.length });
}));
app.post('/api/admin/ot-approval', admin, ah((req, res) => {
  const b = req.body;
  if (!isMonth(b.month) || !db.prepare('SELECT 1 FROM employees WHERE id=?').get(b.employee_id)) throw fail(400, 'Invalid employee or month');
  if (!['approved', 'rejected'].includes(b.decision)) throw fail(400, 'Decision must be approved or rejected');
  if (P.getRun(b.month)) throw fail(409, 'Month is finalized');
  let hours = null;
  if (b.decision === 'approved' && b.hours != null && b.hours !== '') { hours = +b.hours; if (!isFinite(hours) || hours < 0 || hours > 400) throw fail(400, 'Invalid hours'); }
  db.prepare(`INSERT INTO ot_approvals(employee_id,month,status,hours,note,decided_by,decided_at) VALUES(?,?,?,?,?,?,?)
    ON CONFLICT(employee_id,month) DO UPDATE SET status=excluded.status,hours=excluded.hours,note=excluded.note,decided_by=excluded.decided_by,decided_at=excluded.decided_at`)
    .run(b.employee_id, b.month, b.decision, hours, str(b.note, 200), req.session.user.id, new Date().toISOString());
  audit(req.session.user.id, 'ot_' + b.decision, b, ip(req)); res.json({ ok: true });
}));

// ================= LEAVE =================
const leaveDates = (from, to, s) => {
  const out = []; const hol = new Set(db.prepare('SELECT date FROM holidays WHERE date>=? AND date<=?').all(from, to).map((h) => h.date));
  for (let d = from; d <= to; d = E.addDays(d, 1)) { if (hol.has(d)) continue; if (E.dow(d) === 0 && !s.leave_count_sundays) continue; out.push(d); }
  return out;
};
app.post('/api/leave', employee, ah((req, res) => {
  const b = req.body; const e = meEmp(req);
  if (!isDate(b.from_date) || !isDate(b.to_date) || b.to_date < b.from_date) throw fail(400, 'Valid from/to dates required');
  if (E.addDays(b.from_date, 60) < b.to_date) throw fail(400, 'Leave period too long');
  if (!['paid', 'unpaid'].includes(b.kind)) throw fail(400, 'Choose paid or unpaid leave');
  if (P.getRun(b.from_date.slice(0, 7)) || P.getRun(b.to_date.slice(0, 7))) throw fail(409, 'That month is already finalized');
  const overlap = db.prepare("SELECT 1 FROM leave_requests WHERE employee_id=? AND status IN ('pending','approved') AND from_date<=? AND to_date>=?").get(e.id, b.to_date, b.from_date);
  if (overlap) throw fail(409, 'You already have a leave request overlapping these dates');
  db.prepare('INSERT INTO leave_requests(employee_id,from_date,to_date,kind,reason) VALUES(?,?,?,?,?)').run(e.id, b.from_date, b.to_date, b.kind, str(b.reason, 300));
  res.json({ ok: true });
}));
app.get('/api/leave', employee, ah((req, res) => {
  const e = meEmp(req); const s = getSettings();
  res.json({ balance: P.leaveBalance(e.id, P.todayIST(), s), requests: db.prepare('SELECT * FROM leave_requests WHERE employee_id=? ORDER BY id DESC LIMIT 100').all(e.id), policy: { sundays: s.leave_count_sundays, sundayPolicy: s.sunday_policy } });
}));
app.post('/api/leave/:id/cancel', employee, ah((req, res) => {
  const e = meEmp(req); const r = db.prepare('SELECT * FROM leave_requests WHERE id=? AND employee_id=?').get(req.params.id, e.id);
  if (!r || r.status !== 'pending') throw fail(400, 'Only pending requests can be cancelled');
  db.prepare("UPDATE leave_requests SET status='cancelled' WHERE id=?").run(r.id); res.json({ ok: true });
}));
app.get('/api/admin/leave', admin, ah((req, res) => {
  const rows = db.prepare(`SELECT r.*,e.name,e.emp_code FROM leave_requests r JOIN employees e ON e.id=r.employee_id ${req.query.status ? 'WHERE r.status=?' : ''} ORDER BY r.id DESC LIMIT 200`).all(...(req.query.status ? [req.query.status] : []));
  const s = getSettings();
  for (const r of rows) { r.days = leaveDates(r.from_date, r.to_date, s).length; r.balance = P.leaveBalance(r.employee_id, r.from_date, s).balance; }
  res.json(rows);
}));
app.post('/api/admin/leave/:id/decide', admin, ah((req, res) => {
  const r = db.prepare('SELECT * FROM leave_requests WHERE id=?').get(req.params.id);
  if (!r || r.status !== 'pending') throw fail(400, 'Request not pending');
  const s = getSettings(); const approve = req.body.decision === 'approve';
  const tx = db.transaction(() => {
    if (approve) {
      if (P.getRun(r.from_date.slice(0, 7)) || P.getRun(r.to_date.slice(0, 7))) throw fail(409, 'Month already finalized');
      const dates = leaveDates(r.from_date, r.to_date, s); let bal = P.leaveBalance(r.employee_id, r.from_date, s).balance;
      const asPaid = req.body.as === 'unpaid' ? false : r.kind === 'paid';
      const ins = db.prepare('INSERT OR IGNORE INTO leave_days(request_id,employee_id,date,paid) VALUES(?,?,?,?)');
      for (const d of dates) { const paid = asPaid && bal >= 1 ? 1 : 0; if (paid) bal -= 1; ins.run(r.id, r.employee_id, d, paid); }
    }
    db.prepare('UPDATE leave_requests SET status=?, decided_by=?, decided_at=?, decision_note=? WHERE id=?').run(approve ? 'approved' : 'rejected', req.session.user.id, new Date().toISOString(), str(req.body.note, 200), r.id);
  });
  tx(); audit(req.session.user.id, 'leave_' + (approve ? 'approve' : 'reject'), { id: r.id }, ip(req)); res.json({ ok: true });
}));

// ================= PAYROLL & REPORTS =================
app.get('/api/admin/payroll', admin, ah((req, res) => {
  if (!isMonth(req.query.month)) throw fail(400, 'Invalid month');
  const d = P.computeAll(req.query.month);
  res.json({ ...d, items: d.items.map((i) => ({ ...i, days: undefined })) });
}));
app.post('/api/admin/payroll/finalize', admin, ah((req, res) => {
  if (!isMonth(req.body.month)) throw fail(400, 'Invalid month');
  const n = P.finalize(req.body.month, req.session.user.id); audit(req.session.user.id, 'payroll_finalize', { month: req.body.month, n }, ip(req)); res.json({ ok: true, employees: n });
}));
app.post('/api/admin/extras', admin, ah((req, res) => {
  const b = req.body; if (!isMonth(b.month) || !['earning', 'deduction'].includes(b.type) || !b.label || !(+b.amount > 0)) throw fail(400, 'Month, type, label and positive amount required');
  if (P.getRun(b.month)) throw fail(409, 'Month is finalized');
  db.prepare('INSERT INTO monthly_extras(employee_id,month,type,label,amount,created_by) VALUES(?,?,?,?,?,?)').run(b.employee_id, b.month, b.type, str(b.label, 80), +b.amount, req.session.user.id);
  audit(req.session.user.id, 'extra_add', b, ip(req)); res.json({ ok: true });
}));
app.get('/api/admin/extras', admin, ah((req, res) => res.json(db.prepare('SELECT x.*,e.name FROM monthly_extras x JOIN employees e ON e.id=x.employee_id WHERE month=? ORDER BY x.id DESC').all(req.query.month))));
app.delete('/api/admin/extras/:id', admin, ah((req, res) => {
  const x = db.prepare('SELECT * FROM monthly_extras WHERE id=?').get(req.params.id); if (!x) throw fail(404, 'Not found');
  if (P.getRun(x.month)) throw fail(409, 'Month is finalized'); db.prepare('DELETE FROM monthly_extras WHERE id=?').run(x.id); res.json({ ok: true });
}));
app.get('/api/admin/months', admin, ah((req, res) => res.json(db.prepare('SELECT month,finalized_at FROM payroll_runs ORDER BY month DESC').all())));

async function sendReport(res, rep, format, name) {
  if (format === 'xlsx') { res.set({ 'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'Content-Disposition': `attachment; filename="${name}.xlsx"` }); return res.send(await R.toXlsx(rep)); }
  if (format === 'pdf') { res.set({ 'Content-Type': 'application/pdf', 'Content-Disposition': `attachment; filename="${name}.pdf"` }); return res.send(await R.toPdf(rep)); }
  res.json(rep);
}
app.get('/api/admin/reports/:type', admin, ah(async (req, res) => {
  if (!isMonth(req.query.month)) throw fail(400, 'Invalid month');
  const type = req.params.type;
  if (type === 'ecr') { const rep = R.build('epf', req.query.month); res.set({ 'Content-Type': 'text/plain', 'Content-Disposition': `attachment; filename="ECR_${req.query.month}.txt"` }); return res.send(R.ecrText(rep)); }
  if (!['attendance', 'hours', 'salary', 'overtime', 'leave', 'payroll', 'epf'].includes(type)) throw fail(404, 'Unknown report');
  const rep = R.build(type, req.query.month, { employeeId: req.query.employee_id });
  audit(req.session.user.id, 'report_' + (req.query.format || 'view'), { type, month: req.query.month }, ip(req));
  await sendReport(res, rep, req.query.format, `${type}_${req.query.month}${req.query.employee_id ? '_emp' + req.query.employee_id : ''}`);
}));
app.get('/api/me/payslip', employee, ah(async (req, res) => {
  if (!isMonth(req.query.month)) throw fail(400, 'Invalid month');
  const e = meEmp(req); const one = P.computeOne(e.id, req.query.month);
  if (!one) throw fail(404, 'No payroll data');
  if (!req.query.format) return res.json(one);
  const rep = R.build('payroll', req.query.month, { employeeId: e.id }); rep.title = 'Payslip';
  await sendReport(res, rep, req.query.format, `payslip_${req.query.month}`);
}));
app.get('/api/me/profile', employee, ah((req, res) => { const e = meEmp(req); delete e.device_id; res.json(e); }));

// ================= BACKUP & AUDIT =================
const backupDir = path.join(DATA_DIR, 'backups');
async function makeBackup(tag) {
  const name = `hrms_${new Date().toISOString().replace(/[:.]/g, '-')}${tag ? '_' + tag : ''}.db`;
  await db.backup(path.join(backupDir, name)); return name;
}
app.post('/api/admin/backup', admin, ah(async (req, res) => { const name = await makeBackup('manual'); audit(req.session.user.id, 'backup', name, ip(req)); res.json({ ok: true, name }); }));
app.get('/api/admin/backups', admin, ah((req, res) => res.json(fs.readdirSync(backupDir).filter((f) => f.endsWith('.db')).sort().reverse().slice(0, 60).map((f) => ({ name: f, size: fs.statSync(path.join(backupDir, f)).size })))));
app.get('/api/admin/backups/:name', admin, ah((req, res) => {
  if (!/^hrms_[\w.-]+\.db$/.test(req.params.name)) throw fail(400, 'Bad name');
  const f = path.join(backupDir, req.params.name); if (!fs.existsSync(f)) throw fail(404, 'Not found');
  audit(req.session.user.id, 'backup_download', req.params.name, ip(req)); res.download(f);
}));
app.get('/api/admin/audit', admin, ah((req, res) => res.json(db.prepare('SELECT a.*,u.username FROM audit_log a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 200').all())));

app.use('/api', (req, res) => res.status(404).json({ error: 'Not found' }));
app.use(express.static(path.join(__dirname, 'public'), { maxAge: 0 }));
app.use((err, req, res, next) => { void next; if (err.type === 'entity.too.large') return res.status(413).json({ error: 'Payload too large' }); console.error(err); res.status(500).json({ error: 'Server error' }); });

const PORT = process.env.PORT || 3000;
if (require.main === module) {
  app.listen(PORT, () => console.log(`EPFO HRMS running on http://localhost:${PORT}`));
  // automatic daily backup, keep last 30 automatic copies
  const auto = async () => { try { await makeBackup('auto'); const f = fs.readdirSync(backupDir).filter((x) => x.endsWith('_auto.db')).sort(); f.slice(0, Math.max(0, f.length - 30)).forEach((x) => fs.unlinkSync(path.join(backupDir, x))); } catch (e) { console.error('backup failed', e.message); } };
  setTimeout(auto, 5000).unref(); setInterval(auto, 24 * 3600e3).unref();
}
module.exports = app;
