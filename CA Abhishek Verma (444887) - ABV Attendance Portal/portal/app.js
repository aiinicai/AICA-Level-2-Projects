/* =====================================================================
   ABV & Co. Employee Attendance Portal — v4
   Multiple admins, project locations, profile photos, dashboards.
   Requires Supabase migrations 001–004.
   ===================================================================== */
'use strict';

const FALLBACK_OFFICE = { lat: 30.3165, lng: 78.0322, radius: 100, name: 'Office' }; // used only if no office location is configured
const PHOTO_BUCKET = 'employee-photos';
const JSZIP_URL = 'https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js';

const $ = id => document.getElementById(id);
let sb = null, user = null, profile = null, authMode = 'login', authListenerRegistered = false;
let regOptions = [];                // [{project_id, project_name, admin_id, admin_name, admin_role}]
let projects = [];                  // office_locations visible to the user
let projectAdmins = [];             // [{project_id, admin_id}]
let contacts = {};                  // project_id -> {owner_name, owner_email, owner_phone} (admins only)
let emps = [], attendanceCache = [], shownAttendance = [], requests = [], todayRows = [];
let monthlyRows = [];
let photoUrls = {};                 // photo_path -> signed URL
let editingProjectId = null;

const sections = ['setup', 'auth', 'profileSetup', 'pending', 'rejected', 'employee', 'admin'];
function show(id) { sections.forEach(x => $(x).classList.toggle('hidden', x !== id)); $('logoutBtn').classList.toggle('hidden', !user); }
function msg(id, s, cls = 'muted') { const e = $(id); e.className = cls; e.textContent = s; }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
const isSuper = () => profile?.role === 'admin';
const isAnyAdmin = () => profile?.role === 'admin' || profile?.role === 'project_admin';
const todayIST = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

/* ---------------- Connection ---------------- */
function cfg() {
  const c = window.ABV_CONFIG || {};
  const embeddedKey = c.SUPABASE_PUBLISHABLE_KEY && !c.SUPABASE_PUBLISHABLE_KEY.startsWith('PASTE_') ? c.SUPABASE_PUBLISHABLE_KEY : null;
  const rawUrl = c.SUPABASE_URL || localStorage.getItem('abv_sb_url');
  // tolerate a pasted REST/Auth URL: keep only https://<project>.supabase.co
  return { url: rawUrl ? String(rawUrl).trim().replace(/\/(rest|auth)\/v1\/?$/, '').replace(/\/+$/, '') : rawUrl, key: embeddedKey || localStorage.getItem('abv_sb_key') };
}
function init() {
  const c = cfg();
  if (!c.url || !c.key || !window.supabase) { show('setup'); return; }
  sb = window.supabase.createClient(c.url, c.key);
  $('setup').classList.add('hidden');
  if (!authListenerRegistered) {
    sb.auth.onAuthStateChange((event, session) => {
      if (event === 'SIGNED_IN' && session?.user) { user = session.user; setTimeout(() => loadProfile(), 0); }
      else if (event === 'SIGNED_OUT') { user = null; profile = null; showAuth(); }
    });
    authListenerRegistered = true;
  }
  restore();
}
$('saveConfig').onclick = () => { localStorage.setItem('abv_sb_url', $('sbUrl').value.trim()); localStorage.setItem('abv_sb_key', $('sbKey').value.trim()); init(); };
$('changeConfig').onclick = () => { const c = cfg(); $('sbUrl').value = c.url || ''; $('sbKey').value = c.key || ''; show('setup'); };

/* ---------------- Sign in / registration ---------------- */
async function loadRegOptions() {
  if (!sb) return [];
  const { data, error } = await sb.rpc('registration_options');
  if (error) { console.warn('registration_options', error.message); return []; }
  regOptions = data || [];
  return regOptions;
}
function uniqueProjects(opts) {
  const m = new Map(); opts.forEach(o => { if (!m.has(o.project_id)) m.set(o.project_id, o.project_name); });
  return [...m.entries()].map(([id, name]) => ({ id, name }));
}
function fillRegProjects() {
  const ps = uniqueProjects(regOptions);
  $('regProject').innerHTML = '<option value="">— Select your project —</option>' + ps.map(p => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');
  fillRegAdmins();
}
function fillRegAdmins() {
  const pid = $('regProject').value;
  const admins = regOptions.filter(o => o.project_id === pid);
  $('regAdmin').innerHTML = pid
    ? '<option value="">— Select your admin —</option>' + admins.map(a => `<option value="${esc(a.admin_id)}">${esc(a.admin_name)}${a.admin_role === 'admin' ? ' (Super Administrator)' : ''}</option>`).join('')
    : '<option value="">Select a project first</option>';
}
$('regProject').onchange = fillRegAdmins;
async function showAuth() { show('auth'); if (authMode === 'register') { await loadRegOptions(); fillRegProjects(); } }
async function setAuthMode(mode) {
  authMode = mode;
  $('loginMode').classList.toggle('active', mode === 'login'); $('registerMode').classList.toggle('active', mode === 'register');
  $('loginFields').classList.toggle('hidden', mode !== 'login'); $('registerFields').classList.toggle('hidden', mode !== 'register');
  $('sendMagicLink').textContent = mode === 'login' ? 'Email me a sign-in link' : 'Send registration link';
  msg('authMsg', '');
  if (mode === 'register') { await loadRegOptions(); fillRegProjects(); }
}
$('loginMode').onclick = () => setAuthMode('login'); $('registerMode').onclick = () => setAuthMode('register');
$('sendMagicLink').onclick = async () => {
  if (!sb) { msg('authMsg', 'Database is not connected.', 'bad'); return; }
  const email = (authMode === 'login' ? $('loginEmail').value : $('regEmail').value).trim().toLowerCase();
  if (!/^\S+@\S+\.\S+$/.test(email)) { msg('authMsg', 'Enter a valid email address.', 'bad'); return; }
  const currentOrigin = (location.protocol === 'http:' || location.protocol === 'https:') ? location.origin + location.pathname : '';
  const options = { emailRedirectTo: currentOrigin || (window.ABV_CONFIG?.APP_URL || undefined), shouldCreateUser: authMode === 'register' };
  if (authMode === 'register') {
    const full_name = $('regName').value.trim(), mobile = $('regMobile').value.trim(), designation = $('regDesignation').value.trim();
    const project_id = $('regProject').value, reporting_admin_id = $('regAdmin').value;
    if (!full_name || !mobile || !designation) { msg('authMsg', 'Name, mobile number and designation are required for registration.', 'bad'); return; }
    if (!project_id || !reporting_admin_id) { msg('authMsg', 'Please select the project you are joining and the admin you work with.', 'bad'); return; }
    options.data = { full_name, mobile, designation, employee_code: $('regEmpCode').value.trim() || null, date_of_joining: $('regDoj').value || null, project_id, reporting_admin_id };
  }
  $('sendMagicLink').disabled = true; msg('authMsg', 'Sending secure email link…');
  try {
    const { error } = await sb.auth.signInWithOtp({ email, options }); if (error) throw error;
    msg('authMsg', authMode === 'register'
      ? 'Registration link sent. Open the email and click the link on this device. Your account will then be submitted to your admin for approval.'
      : 'Sign-in link sent. Open the email and click the link on this device to access the portal.', 'ok');
  } catch (e) { msg('authMsg', e.message || String(e), 'bad'); } finally { $('sendMagicLink').disabled = false; }
};
async function restore() {
  const { data, error } = await sb.auth.getSession();
  if (error) { showAuth(); msg('authMsg', error.message, 'bad'); return; }
  if (data.session) { user = data.session.user; await loadProfile(); } else showAuth();
}
async function loadProfile() {
  const { data, error } = await sb.from('profiles').select('*').eq('id', user.id).maybeSingle();
  if (error) { showAuth(); msg('authMsg', 'Profile lookup failed: ' + error.message, 'bad'); return; }
  if (!data) { show('profileSetup'); msg('profileMsg', 'No profile row was created. Ask the administrator to check the Auth user trigger and profile table.', 'bad'); return; }
  profile = data;
  if (data.approval_status === 'pending') { show('pending'); return; }
  if (data.approval_status === 'rejected' || data.approval_status === 'inactive') { show('rejected'); return; }
  if (data.approval_status !== 'approved') { show('pending'); return; }
  await Promise.all([loadProjects(), loadRegOptions()]);
  if (isAnyAdmin()) { show('admin'); await loadAdmin(); } else { show('employee'); await loadEmployee(); }
}
$('logoutBtn').onclick = async () => { await sb.auth.signOut(); user = null; profile = null; showAuth(); };

/* ---------------- Shared data helpers ---------------- */
async function loadProjects() {
  const { data } = await sb.from('office_locations').select('*').order('created_at', { ascending: true });
  projects = data || [];
  if (isAnyAdmin()) {
    const [{ data: pa }, { data: pc }] = await Promise.all([sb.from('project_admins').select('*'), sb.from('project_contacts').select('*')]);
    projectAdmins = pa || []; contacts = {}; (pc || []).forEach(c => contacts[c.project_id] = c);
  }
}
const projectById = id => projects.find(p => p.id === id);
const projectName = id => projectById(id)?.location_name || regOptions.find(o => o.project_id === id)?.project_name || '—';
function adminName(id) {
  if (!id) return '—';
  return emps.find(e => e.id === id)?.full_name || regOptions.find(o => o.admin_id === id)?.admin_name || '—';
}
function myOffice() {
  const p = projectById(profile?.project_id) || projects.find(x => x.is_default && x.is_active);
  return p ? { lat: p.latitude, lng: p.longitude, radius: p.radius_metres, name: p.location_name } : FALLBACK_OFFICE;
}
async function signPhotos(paths) {
  const need = [...new Set(paths.filter(p => p && !photoUrls[p]))];
  if (!need.length) return;
  const { data } = await sb.storage.from(PHOTO_BUCKET).createSignedUrls(need, 3600);
  (data || []).forEach(d => { if (d.signedUrl) photoUrls[d.path] = d.signedUrl; });
}
function initials(name) { return String(name || '?').trim().split(/\s+/).slice(0, 2).map(w => w[0]?.toUpperCase() || '').join(''); }
function avatar(person, size = 32) {
  const url = person?.photo_path && photoUrls[person.photo_path];
  return url
    ? `<img class="avatar" style="width:${size}px;height:${size}px" src="${esc(url)}" alt="">`
    : `<span class="avatar avatar-ph" style="width:${size}px;height:${size}px;font-size:${Math.round(size / 2.6)}px">${esc(initials(person?.full_name))}</span>`;
}
function downloadBlob(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); }
function csvDownload(rows, name) { const csv = rows.map(r => r.map(v => '"' + String(v ?? '').replaceAll('"', '""') + '"').join(',')).join('\r\n'); downloadBlob(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }), name); }

/* ---------------- Formatting ---------------- */
function haversine(a, b) { const R = 6371000, p = Math.PI / 180, dlat = (b.lat - a.lat) * p, dlon = (b.lng - a.lng) * p; const x = Math.sin(dlat / 2) ** 2 + Math.cos(a.lat * p) * Math.cos(b.lat * p) * Math.sin(dlon / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); }
function distText(m) { return m >= 1000 ? (m / 1000).toFixed(1) + ' km' : Math.round(m) + ' m'; }
function fmt(t) { return t ? new Date(t).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' }) : '—'; }
function dateFmt(d) { return d ? new Date(d + 'T00:00:00+05:30').toLocaleDateString('en-IN') : '—'; }
function mins(m) { if (m == null) return '—'; return `${Math.floor(m / 60)}h ${m % 60}m`; }
function lateFmt(m) { return m > 0 ? `<span class="warn">${m < 60 ? m + ' min' : mins(m)}</span>` : '—'; }
function hours(r) { if (r && !r.check_in_at) return '—'; return r?.net_work_minutes != null ? mins(r.net_work_minutes) : (r?.check_in_at && r?.check_out_at ? mins(Math.max(0, Math.round((new Date(r.check_out_at) - new Date(r.check_in_at)) / 60000) - 30)) : '—'); }
function istStamp(t) { return t ? new Date(t).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''; }
function mapUrl(lat, lng) { return lat != null && lng != null ? `https://www.google.com/maps?q=${lat},${lng}` : ''; }
function mapLink(lat, lng) { return lat != null && lng != null ? `<a href="${mapUrl(Number(lat), Number(lng))}" target="_blank" rel="noopener">View on map</a>` : ''; }
function isOutside(r) { return !!(r.check_in_outside_geofence || r.check_out_outside_geofence); }
function locLine(label, lat, lng, dist, acc, outside) { if (lat == null) return ''; const d = dist != null ? distText(dist) : '?'; return `<div class="loc"><small>${label}</small> <span class="pill ${outside ? 'pill-bad' : 'pill-ok'}">${outside ? 'Outside' : 'Office'} · ${d}</span> ${mapLink(lat, lng)}${acc != null ? ` <small class="muted">±${Math.round(acc)} m</small>` : ''}</div>`; }
function locCell(r) { const s = locLine('In', r.check_in_latitude, r.check_in_longitude, r.check_in_distance_metres, r.check_in_accuracy_metres, r.check_in_outside_geofence) + locLine('Out', r.check_out_latitude, r.check_out_longitude, r.check_out_distance_metres, r.check_out_accuracy_metres, r.check_out_outside_geofence) + (r.outside_remarks ? `<small class="muted">Reason: ${esc(r.outside_remarks)}</small>` : ''); return s || '—'; }
function statusCell(r) { const st = r.status || 'present'; const lbl = { present: 'present', leave: '<span class="pill pill-leave">On leave</span>', half_day: '<span class="pill pill-half">Half day</span>', official_duty: '<span class="pill pill-duty">Official duty</span>', absent: '<span class="pill pill-bad">Absent</span>', regularised: 'regularised', holiday: '<span class="pill pill-hol">Holiday</span>' }[st] || esc(st); return lbl + (r.is_overtime ? ' <span class="pill pill-ot">Overtime</span>' : '') + (isOutside(r) ? ' <span class="pill pill-bad">Outside</span>' : '') + (r.admin_note ? `<br><small class="muted">${esc(r.admin_note)}</small>` : ''); }
function roleLabel(r) { return r === 'admin' ? 'Super Administrator' : r === 'project_admin' ? 'Project Admin' : 'Employee'; }

/* ---------------- GPS attendance ---------------- */
function getPosition() { return new Promise((resolve, reject) => { if (!navigator.geolocation) return reject(new Error('This device/browser does not support GPS.')); navigator.geolocation.getCurrentPosition(p => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy }), e => reject(new Error(e.message)), { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }); }); }
let pendingOutside = null;
function hideOutside() { pendingOutside = null; $('outsideBox').classList.add('hidden'); }
async function mark(kind) {
  hideOutside(); msg('attMsg', 'Checking GPS location…');
  try {
    const pos = await getPosition(), office = myOffice(), dist = haversine(pos, office);
    if (dist > office.radius) {
      pendingOutside = { kind, pos, dist, t: Date.now() };
      const act = kind === 'in' ? 'check in' : 'check out';
      $('outsideText').textContent = `You are approximately ${distText(dist)} from your project location (${office.name}), GPS accuracy ${Math.round(pos.accuracy)} m. You can still ${act}, but it will be recorded as OUTSIDE and your admin will see this location on the map. Please enter the reason.`;
      $('outsideReason').value = ''; $('outsideConfirmBtn').textContent = kind === 'in' ? 'Check in from this location' : 'Check out from this location';
      $('outsideBox').classList.remove('hidden'); msg('attMsg', `Outside the ${office.radius} m project area — reason required.`, 'warn'); $('outsideReason').focus();
      return;
    }
    await submitMark(kind, pos, dist, null, office);
  } catch (e) { msg('attMsg', e.message || String(e), 'bad'); }
}
async function submitMark(kind, pos, dist, remarks, office) {
  const { error } = await sb.rpc('mark_attendance', { p_action: kind === 'in' ? 'check_in' : 'check_out', p_latitude: pos.lat, p_longitude: pos.lng, p_accuracy: pos.accuracy, p_remarks: remarks });
  if (error) throw error;
  const where = dist > office.radius ? `Recorded as outside (${distText(dist)} away) and flagged for your admin.` : `Distance from project location: ${Math.round(dist)} m.`;
  msg('attMsg', `${kind === 'in' ? 'Check-in' : 'Check-out'} recorded successfully. ${where}`, 'ok'); await loadEmployee();
}
$('outsideConfirmBtn').onclick = async () => {
  const p = pendingOutside; if (!p) return;
  if (Date.now() - p.t > 120000) { hideOutside(); msg('attMsg', 'That location reading is more than 2 minutes old. Please tap the button again to take a fresh reading.', 'bad'); return; }
  const r = $('outsideReason').value.trim(); if (r.length < 5) { msg('attMsg', 'Please enter the reason (at least 5 characters).', 'bad'); return; }
  $('outsideConfirmBtn').disabled = true;
  try { await submitMark(p.kind, p.pos, p.dist, r, myOffice()); hideOutside(); } catch (e) { msg('attMsg', e.message || String(e), 'bad'); } finally { $('outsideConfirmBtn').disabled = false; }
};
$('outsideCancelBtn').onclick = () => { hideOutside(); msg('attMsg', 'Cancelled. Nothing was recorded.', 'muted'); };
$('checkInBtn').onclick = () => mark('in'); $('checkOutBtn').onclick = () => mark('out');

/* ---------------- Employee dashboard ---------------- */
async function loadEmployee() {
  $('welcome').textContent = 'Welcome, ' + profile.full_name;
  $('todayText').textContent = new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric', timeZone: 'Asia/Kolkata' });
  const office = myOffice();
  $('geoNotice').textContent = `Attendance is recorded within ${office.radius} metres of your project location: ${office.name}. If you are outside (e.g. client visit), you must give a reason and your location is shown to your admin. GPS permission must be enabled. Sunday is a weekly off: working on a Sunday needs an approved "Sunday Work (Overtime)" request.`;
  // profile card
  await signPhotos([profile.photo_path]);
  $('myAvatar').innerHTML = avatar(profile, 84);
  $('myName').textContent = profile.full_name;
  $('myDesignation').textContent = profile.designation || 'Employee';
  $('myProject').textContent = projectName(profile.project_id);
  $('myAdmin').textContent = adminName(profile.reporting_admin_id);

  const today = todayIST();
  const { data } = await sb.from('attendance').select('*').eq('employee_id', user.id).eq('work_date', today).maybeSingle();
  $('checkInTime').textContent = fmt(data?.check_in_at); $('checkOutTime').textContent = fmt(data?.check_out_at); $('netHours').textContent = hours(data);
  if (data?.status === 'leave' && !data?.check_in_at) msg('attMsg', 'You are on approved full-day leave today.', 'warn');
  else if (data?.status === 'official_duty' && !data?.check_in_at) msg('attMsg', 'You are marked on official duty today' + (data.admin_note ? ': ' + data.admin_note : '') + '. Please check in from the site — official duty is counted as a paid day only after you check in.', 'warn');
  else if (data?.status === 'holiday' && !data?.check_in_at) msg('attMsg', 'Today is marked as a holiday' + (data.admin_note ? ': ' + data.admin_note : '') + '.', 'ok');
  const { data: rows } = await sb.from('attendance').select('*').eq('employee_id', user.id).order('work_date', { ascending: false }).limit(30);
  $('myAttendanceRows').innerHTML = (rows || []).map(r => `<tr><td>${dateFmt(r.work_date)}</td><td>${fmt(r.check_in_at)}</td><td>${fmt(r.check_out_at)}</td><td>${hours(r)}</td><td>${statusCell(r)}</td></tr>`).join('') || '<tr><td colspan="5">No records yet.</td></tr>';
  const { data: req } = await sb.from('regularisation_requests').select('*').eq('employee_id', user.id).order('created_at', { ascending: false }).limit(50);
  if (window.ABVDocs) ABVDocs.loadMine();
  $('myRequestRows').innerHTML = (req || []).map(r => `<tr><td>${esc(r.request_type)}</td><td>${dateFmt(r.attendance_date)}</td><td>${esc(r.reason)}</td><td>${esc(r.status)}</td><td>${esc(r.admin_remarks || '')}</td></tr>`).join('') || '<tr><td colspan="5">No requests yet.</td></tr>';
}

/* Photo upload: resized in the browser to max 640 px JPEG before upload */
function resizeImage(file, max = 640) {
  return new Promise((resolve, reject) => {
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const s = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement('canvas'); c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
      c.toBlob(b => b ? resolve(b) : reject(new Error('Could not process the photo.')), 'image/jpeg', 0.85);
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('This file is not a readable image.')); };
    img.src = url;
  });
}
$('photoBtn').onclick = () => $('photoInput').click();
$('photoInput').onchange = async () => {
  const f = $('photoInput').files[0]; if (!f) return;
  if (!/^image\//.test(f.type)) { msg('photoMsg', 'Please choose an image file (JPG or PNG).', 'bad'); return; }
  msg('photoMsg', 'Uploading photo…');
  try {
    const blob = await resizeImage(f);
    const path = `${user.id}/profile-${Date.now()}.jpg`, old = profile.photo_path;
    const { error: upErr } = await sb.storage.from(PHOTO_BUCKET).upload(path, blob, { contentType: 'image/jpeg', upsert: true });
    if (upErr) throw upErr;
    const { error } = await sb.rpc('set_my_photo', { p_path: path }); if (error) throw error;
    if (old && old !== path) await sb.storage.from(PHOTO_BUCKET).remove([old]);
    profile.photo_path = path; await signPhotos([path]); $('myAvatar').innerHTML = avatar(profile, 84);
    msg('photoMsg', 'Photo updated.', 'ok');
  } catch (e) { msg('photoMsg', e.message || String(e), 'bad'); } finally { $('photoInput').value = ''; }
};

/* Requests */
function syncReqTimes() { const full = ['Full-day Leave', 'Sunday Work (Overtime)'].includes($('reqType').value); $('reqTimes').classList.toggle('hidden', full); if (full) { $('reqIn').value = ''; $('reqOut').value = ''; } }
$('reqType').onchange = syncReqTimes; syncReqTimes();
$('submitRequest').onclick = async () => {
  if ($('reqType').value === 'Sunday Work (Overtime)' && $('reqDate').value && new Date($('reqDate').value + 'T12:00:00+05:30').getUTCDay() !== 0) { msg('reqMsg', 'Sunday Work (Overtime) can only be requested for a Sunday date.', 'bad'); return; }
  if ($('reqIn').value && $('reqOut').value && $('reqOut').value <= $('reqIn').value) { msg('reqMsg', 'Check-out time must be later than check-in time. For 5 PM select 05:00 PM (17:00), not 05:00 AM.', 'bad'); return; }
  const types = { 'Missed Check-in': 'missed_check_in', 'Missed Check-out': 'missed_check_out', 'Official Field Visit': 'official_field_visit', 'GPS Issue': 'gps_issue', 'Internet Issue': 'internet_issue', 'Half-day Leave': 'half_day_leave', 'Full-day Leave': 'full_day_leave', 'Sunday Work (Overtime)': 'sunday_overtime', 'Other Reason': 'other' };
  const date = $('reqDate').value;
  const p = { employee_id: user.id, request_type: types[$('reqType').value], attendance_date: date, requested_check_in: date && $('reqIn').value ? new Date(date + 'T' + $('reqIn').value + ':00+05:30').toISOString() : null, requested_check_out: date && $('reqOut').value ? new Date(date + 'T' + $('reqOut').value + ':00+05:30').toISOString() : null, reason: $('reqReason').value.trim() };
  if (!p.attendance_date || !p.reason) { msg('reqMsg', 'Date and reason are required.', 'bad'); return; }
  const { error } = await sb.from('regularisation_requests').insert(p);
  if (error) { msg('reqMsg', error.message, 'bad'); return; }
  msg('reqMsg', 'Request submitted for administrator review.', 'ok'); $('reqReason').value = ''; await loadEmployee();
};

/* ---------------- Admin dashboard ---------------- */
async function loadAdmin() {
  const first = (profile.full_name || '').replace(/^(CA|FCA|Mr\.?|Ms\.?|Mrs\.?)\s+/i, '').split(/\s+/)[0] || 'there';
  $('adminGreeting').textContent = `Good day, ${first}.`;
  $('adminRolePill').textContent = roleLabel(profile.role);
  $('superCard').classList.toggle('hidden', !isSuper());
  document.querySelectorAll('.super-only').forEach(e => e.classList.toggle('hidden', !isSuper()));

  const today = todayIST();
  const [r1, r2, r3, r4] = await Promise.all([
    sb.from('profiles').select('*').order('created_at', { ascending: false }),
    sb.from('attendance').select('*,profiles!attendance_employee_id_fkey(full_name,photo_path,project_id)').order('work_date', { ascending: false }).limit(1000),
    sb.from('regularisation_requests').select('*,profiles!regularisation_requests_employee_id_fkey(full_name)').order('created_at', { ascending: false }).limit(300),
    sb.from('attendance').select('*').eq('work_date', today)
  ]);
  const err = r1.error || r2.error || r3.error || r4.error; if (err) { alert(err.message); return; }
  emps = r1.data || []; attendanceCache = r2.data || []; requests = r3.data || []; todayRows = r4.data || [];
  await signPhotos(emps.map(e => e.photo_path));

  const staff = emps.filter(e => e.role !== 'admin');
  $('statEmployees').textContent = staff.filter(e => e.approval_status === 'approved').length;
  $('statPending').textContent = emps.filter(e => e.approval_status === 'pending').length;
  $('statToday').textContent = todayRows.filter(x => x.check_in_at).length;
  $('statRequests').textContent = requests.filter(x => x.status === 'pending').length;
  $('statOutside').textContent = todayRows.filter(isOutside).length;

  renderOverview(); renderEmployees(); renderAttendance(attendanceCache); renderRequests(); renderProjects(); renderMail(); renderBulk();
  if (isSuper()) { loadPayrollBase().then(() => window.ABVDocs && ABVDocs.loadAdmin()); }
  if (!$('monthPick').value) { $('monthPick').value = today.slice(0, 7); $('monthFrom').value = today.slice(0, 7) === '2026-11' ? '2026-11-26' : today.slice(0, 7) + '-01'; }
}

/* Overview: project cards + today's lists */
function renderOverview() {
  const today = todayIST(), sunday = new Date(today + 'T12:00:00+05:30').getUTCDay() === 0;
  const staff = emps.filter(e => e.role !== 'admin' && e.approval_status === 'approved');
  const byEmp = new Map(todayRows.map(r => [r.employee_id, r]));
  const visibleProjects = projects.filter(p => isSuper() || projectAdmins.some(pa => pa.project_id === p.id && pa.admin_id === user.id) || staff.some(s => s.project_id === p.id));
  $('projectCards').innerHTML = visibleProjects.map(p => {
    const people = staff.filter(s => s.project_id === p.id);
    const rows = people.map(s => byEmp.get(s.id)).filter(Boolean);
    const present = rows.filter(r => r.check_in_at).length, late = rows.filter(r => r.late_minutes > 0).length;
    const leave = rows.filter(r => ['leave', 'half_day', 'official_duty', 'holiday'].includes(r.status)).length, outside = rows.filter(isOutside).length;
    const absent = sunday ? 0 : people.filter(s => !byEmp.has(s.id)).length;
    return `<div class="proj-card${p.is_active ? '' : ' inactive'}"><div class="proj-head"><strong>${esc(p.location_name)}</strong>${p.is_active ? '' : ' <span class="pill">Inactive</span>'}</div>
      <div class="proj-stats"><span><b>${people.length}</b> staff</span><span class="ok"><b>${present}</b> present</span><span class="warn"><b>${late}</b> late</span><span><b>${leave}</b> leave/duty</span><span class="bad"><b>${absent}</b> absent</span><span><b>${outside}</b> outside</span></div>
      <small class="muted">Radius ${p.radius_metres} m · ${mapLink(p.latitude, p.longitude)}</small></div>`;
  }).join('') || '<p class="muted">No projects yet.</p>';

  const person = id => emps.find(e => e.id === id) || { full_name: '?' };
  const item = (s, extra) => `<li>${avatar(s, 28)}<span><b>${esc(s.full_name)}</b><br><small class="muted">${esc(projectName(s.project_id))}${extra ? ' · ' + extra : ''}</small></span></li>`;
  const presentRows = todayRows.filter(r => r.check_in_at).sort((a, b) => a.check_in_at.localeCompare(b.check_in_at));
  $('todayPresent').innerHTML = presentRows.map(r => item(person(r.employee_id), `in ${fmt(r.check_in_at)}${r.check_out_at ? ', out ' + fmt(r.check_out_at) : ''}${isOutside(r) ? ' · <span class="bad">outside</span>' : ''}`)).join('') || '<li class="muted">Nobody yet</li>';
  $('todayLate').innerHTML = presentRows.filter(r => r.late_minutes > 0).map(r => item(person(r.employee_id), `<span class="warn">${r.late_minutes} min late</span>`)).join('') || '<li class="muted">Nobody late</li>';
  const awayLbl = { leave: 'leave', half_day: 'half day', official_duty: 'official duty', holiday: 'holiday' };
  $('todayLeave').innerHTML = todayRows.filter(r => awayLbl[r.status]).map(r => item(person(r.employee_id), awayLbl[r.status] + (r.admin_note ? ' · ' + esc(r.admin_note) : ''))).join('') || '<li class="muted">Nobody on leave, duty or holiday</li>';
  $('todayAbsent').innerHTML = sunday ? '<li class="muted">Sunday — weekly off</li>' : (staff.filter(s => !byEmp.has(s.id)).map(s => item(s, 'not checked in')).join('') || '<li class="muted">Everyone accounted for</li>');
  $('countPresent').textContent = presentRows.length; $('countLate').textContent = presentRows.filter(r => r.late_minutes > 0).length;
  $('countLeave').textContent = todayRows.filter(r => ['leave', 'half_day', 'official_duty', 'holiday'].includes(r.status)).length;
  $('countAbsent').textContent = sunday ? 0 : staff.filter(s => !byEmp.has(s.id)).length;
}

/* Employees */
function adminChoices(selected) {
  const admins = emps.filter(e => (e.role === 'admin' || e.role === 'project_admin') && e.approval_status === 'approved');
  return '<option value="">— none —</option>' + admins.map(a => `<option value="${esc(a.id)}"${a.id === selected ? ' selected' : ''}>${esc(a.full_name)} (${roleLabel(a.role)})</option>`).join('');
}
function projectChoices(selected) { return '<option value="">— none —</option>' + projects.map(p => `<option value="${esc(p.id)}"${p.id === selected ? ' selected' : ''}>${esc(p.location_name)}${p.is_active ? '' : ' (inactive)'}</option>`).join(''); }
function renderEmployees() {
  const q = ($('empSearch').value || '').toLowerCase();
  const showFormer = $('empShowFormer') && $('empShowFormer').checked;
  const formerCount = emps.filter(e => e.date_of_leaving).length;
  if ($('empFormerCount')) $('empFormerCount').textContent = formerCount ? ` (${formerCount})` : '';
  const list = emps.filter(e => (showFormer || !e.date_of_leaving) && (!q || [e.full_name, e.email, e.mobile, e.designation, projectName(e.project_id)].join(' ').toLowerCase().includes(q)));
  $('employeeRows').innerHTML = list.map(e => {
    let actions = '—';
    if (e.id !== user.id && e.role !== 'admin') {
      const b = [];
      if (e.date_of_leaving) { if (isSuper()) b.push(`<button class="secondary" onclick="undoLeft('${e.id}')">Undo — rejoin</button>`); }
      else if (e.approval_status === 'pending') b.push(`<button onclick="setApproval('${e.id}','approved')">Approve</button><button class="danger" onclick="setApproval('${e.id}','rejected')">Reject</button>`);
      else if (e.approval_status === 'approved') b.push(`<button class="secondary" onclick="setApproval('${e.id}','inactive')">Deactivate</button>`);
      else b.push(`<button class="secondary" onclick="setApproval('${e.id}','approved')">Re-activate</button>`);
      if (isSuper() && !e.date_of_leaving && e.approval_status !== 'pending') b.push(`<button class="danger" onclick="markLeft('${e.id}')">Mark as left</button>`);
      if (isSuper()) b.push(`<button class="secondary" onclick="editEmployee('${e.id}')">Edit</button>`);
      if (e.photo_path) b.push(`<button class="secondary" onclick="downloadPhoto('${e.id}')">Photo</button>`);
      actions = `<div class="actions">${b.join('')}</div>`;
    } else if (e.photo_path) actions = `<div class="actions"><button class="secondary" onclick="downloadPhoto('${e.id}')">Photo</button></div>`;
    return `<tr><td class="who">${avatar(e, 34)}<span><b>${esc(e.full_name)}</b><br><small class="muted">${esc(e.designation || '')}${e.employee_code ? ' · ' + esc(e.employee_code) : ''}</small></span></td>
      <td>${esc(e.mobile || '')}<br><small class="muted">${esc(e.email || '')}</small></td>
      <td>${esc(projectName(e.project_id))}</td><td>${esc(adminName(e.reporting_admin_id))}</td>
      <td>${roleLabel(e.role)}</td><td>${e.date_of_leaving ? `<span class="pill pill-bad">Left</span><br><small class="muted">Last day ${dateFmt(e.date_of_leaving)}${e.leaving_reason ? '<br>' + esc(e.leaving_reason) : ''}</small>` : esc(e.approval_status)}</td><td>${actions}</td></tr>
      <tr id="edit-${e.id}" class="hidden edit-row"><td colspan="7"></td></tr>`;
  }).join('') || '<tr><td colspan="7">No registrations.</td></tr>';
}
$('empSearch').oninput = renderEmployees;
$('empShowFormer').onchange = renderEmployees;
window.markLeft = id => {
  const e = emps.find(x => x.id === id); if (!e) return;
  const dlg = document.createElement('dialog'); dlg.className = 'decide-dlg';
  dlg.innerHTML = `<h3>Mark as left — ${esc(e.full_name)}</h3>
    <p class="muted">${esc(e.full_name)} will no longer be able to sign in and will be removed from the dashboard, employee lists, mail lists and future payroll. All attendance, payslips and letters are <b>kept</b>. You can undo this later.</p>
    <div class="row" style="gap:10px"><div><label>Last working day</label><input type="date" id="lvDate" value="${todayIST()}" max="${todayIST()}"${e.date_of_joining ? ` min="${e.date_of_joining}"` : ''}></div>
    <div><label>Reason</label><select id="lvReason"><option>Resigned</option><option>Terminated</option><option>Contract / assignment ended</option><option>Left without notice</option><option>Other</option></select></div></div>
    <label>Note (optional)</label><input id="lvNote" placeholder="e.g. Resignation accepted, notice served">
    <p class="muted" style="font-size:13px">Salary for the leaving month is paid up to the last working day; later days are unpaid.</p>
    <p id="lvMsg" class="bad" style="min-height:1em"></p>
    <div class="actions" style="gap:8px"><button id="lvOk" class="danger">Mark as left</button><button id="lvCancel" class="secondary">Cancel</button></div>`;
  document.body.appendChild(dlg); dlg.showModal();
  const close = () => { dlg.close(); dlg.remove(); };
  dlg.querySelector('#lvCancel').onclick = close;
  dlg.querySelector('#lvOk').onclick = async () => {
    const d = dlg.querySelector('#lvDate').value, note = dlg.querySelector('#lvNote').value.trim();
    const reason = dlg.querySelector('#lvReason').value + (note ? ' — ' + note : '');
    if (!d) { dlg.querySelector('#lvMsg').textContent = 'Please choose the last working day.'; return; }
    const { error } = await sb.rpc('admin_mark_left', { p_user: id, p_leaving: d, p_reason: reason });
    if (error) { dlg.querySelector('#lvMsg').textContent = error.message; return; }
    close(); msg('empMsg', `${e.full_name} marked as left (last working day ${dateFmt(d)}). Tick "Show former employees" to see them.`, 'ok'); loadAdmin();
  };
};
window.undoLeft = async id => {
  const e = emps.find(x => x.id === id); if (!e) return;
  if (!confirm(`Restore ${e.full_name} as an active employee? The leaving date will be removed and they can sign in again.`)) return;
  const { error } = await sb.rpc('admin_undo_left', { p_user: id });
  if (error) alert(error.message); else { msg('empMsg', `${e.full_name} restored as an active employee.`, 'ok'); loadAdmin(); }
};
window.setApproval = async (id, status) => {
  const label = { approved: 'approve', rejected: 'reject', inactive: 'deactivate' }[status];
  if (status !== 'approved' && !confirm(`Are you sure you want to ${label} this person?`)) return;
  const { error } = await sb.rpc('admin_set_approval', { p_user: id, p_status: status });
  if (error) alert(error.message); else loadAdmin();
};
window.editEmployee = id => {
  const e = emps.find(x => x.id === id), row = $('edit-' + id); if (!e || !row) return;
  if (!row.classList.contains('hidden')) { row.classList.add('hidden'); return; }
  row.querySelector('td').innerHTML = `<div class="edit-grid">
    <div><label>Full name</label><input id="en-${id}" value="${esc(e.full_name || '')}"></div>
    <div><label>Employee ID</label><input id="ec-${id}" value="${esc(e.employee_code || '')}" placeholder="e.g. ABV-001"></div>
    <div><label>Designation</label><input id="ed-${id}" value="${esc(e.designation || '')}"></div>
    <div><label>Mobile</label><input id="em-${id}" value="${esc(e.mobile || '')}" inputmode="tel"></div>
    <div><label>Date of joining</label><input id="ej-${id}" type="date" value="${esc(e.date_of_joining || '')}"></div>
    <div><label>Project</label><select id="ep-${id}">${projectChoices(e.project_id)}</select></div>
    <div><label>Reporting admin</label><select id="ea-${id}">${adminChoices(e.reporting_admin_id)}</select></div>
    <div><label>Role</label><select id="er-${id}" ${e.approval_status !== 'approved' ? 'disabled' : ''}><option value="employee"${e.role === 'employee' ? ' selected' : ''}>Employee</option><option value="project_admin"${e.role === 'project_admin' ? ' selected' : ''}>Project Admin</option></select></div>
    <div style="align-self:end" class="actions"><button onclick="saveEmployee('${id}')">Save</button><button class="secondary" onclick="editEmployee('${id}')">Cancel</button></div></div>
    <small class="muted">Date of joining is used for salary: a mid-month joiner is paid from that date. Project Admins can approve and see only their own project's employees; assign them to projects in the Projects tab.</small>`;
  row.classList.remove('hidden');
};
window.saveEmployee = async id => {
  const e = emps.find(x => x.id === id);
  const p = $('ep-' + id).value || null, a = $('ea-' + id).value || null, role = $('er-' + id).value;
  const name = $('en-' + id).value.trim(); if (!name) { alert('Name is required.'); return; }
  const { error: e0 } = await sb.rpc('admin_update_employee', { p_user: id, p_full_name: name, p_employee_code: $('ec-' + id).value.trim() || null, p_designation: $('ed-' + id).value.trim() || null, p_mobile: $('em-' + id).value.trim() || null, p_date_of_joining: $('ej-' + id).value || null });
  if (e0) { alert(e0.message); return; }
  const { error } = await sb.rpc('assign_employee', { p_user: id, p_project: p, p_admin: a });
  if (error) { alert(error.message); return; }
  if (role !== e.role) { const { error: e2 } = await sb.rpc('set_user_role', { p_user: id, p_role: role }); if (e2) { alert(e2.message); return; } }
  await loadProjects(); loadAdmin();
};
window.downloadPhoto = async id => {
  const e = emps.find(x => x.id === id); if (!e?.photo_path) return;
  const { data, error } = await sb.storage.from(PHOTO_BUCKET).download(e.photo_path);
  if (error) { alert(error.message); return; }
  downloadBlob(data, safeName(e) + '.jpg');
};
function safeName(e) { return (e.full_name || 'employee').replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '_') + (e.employee_code ? '_' + String(e.employee_code).replace(/[^\w-]/g, '') : ''); }
$('exportEmployees').onclick = () => {
  csvDownload([['Name', 'Email', 'Mobile', 'Designation', 'Employee ID', 'Date of joining', 'Last working day', 'Leaving reason', 'Project', 'Reporting admin', 'Role', 'Status', 'Has photo', 'Registered on'],
    ...emps.map(e => [e.full_name, e.email, e.mobile, e.designation, e.employee_code, e.date_of_joining, e.date_of_leaving || '', e.leaving_reason || '', projectName(e.project_id), adminName(e.reporting_admin_id), roleLabel(e.role), e.date_of_leaving ? 'left' : e.approval_status, e.photo_path ? 'Yes' : 'No', istStamp(e.created_at)])],
    'ABV_Employees_' + todayIST() + '.csv');
};
function loadScript(src) { return new Promise((res, rej) => { const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = () => rej(new Error('Could not load ' + src)); document.head.appendChild(s); }); }
$('exportPhotos').onclick = async () => {
  const withPhotos = emps.filter(e => e.photo_path);
  if (!withPhotos.length) { msg('empMsg', 'No employee has uploaded a photo yet.', 'warn'); return; }
  try {
    $('exportPhotos').disabled = true; msg('empMsg', `Preparing ${withPhotos.length} photo(s)…`);
    if (!window.JSZip) await loadScript(JSZIP_URL);
    const zip = new window.JSZip(), used = new Set();
    for (const e of withPhotos) {
      const { data, error } = await sb.storage.from(PHOTO_BUCKET).download(e.photo_path);
      if (error) continue;
      let n = safeName(e), i = 2; while (used.has(n)) n = safeName(e) + '_' + i++; used.add(n);
      zip.file(n + '.jpg', data);
    }
    downloadBlob(await zip.generateAsync({ type: 'blob' }), 'ABV_Employee_Photos_' + todayIST() + '.zip');
    msg('empMsg', 'Photos downloaded.', 'ok');
  } catch (e) { msg('empMsg', e.message || String(e), 'bad'); } finally { $('exportPhotos').disabled = false; }
};

/* Attendance */
function renderAttendance(rows) {
  shownAttendance = rows;
  $('attendanceRows').innerHTML = rows.map(r => `<tr${isOutside(r) ? ' class="row-outside"' : ''}><td>${dateFmt(r.work_date)}</td><td class="who">${avatar(r.profiles, 26)}<span>${esc(r.profiles?.full_name || '')}<br><small class="muted">${esc(projectName(r.project_id || r.profiles?.project_id))}</small></span></td><td>${fmt(r.check_in_at)}</td><td>${fmt(r.check_out_at)}</td><td>${hours(r)}</td><td>${lateFmt(r.late_minutes)}</td><td>${statusCell(r)}</td><td>${locCell(r)}</td></tr>`).join('') || '<tr><td colspan="8">No attendance records.</td></tr>';
}
$('filterAttendance').onclick = () => { const f = $('fromDate').value, t = $('toDate').value, pj = $('attProject').value; renderAttendance(attendanceCache.filter(x => (!f || x.work_date >= f) && (!t || x.work_date <= t) && (!pj || (x.project_id || x.profiles?.project_id) === pj))); };
$('exportCsv').onclick = () => {
  const src = shownAttendance.length ? shownAttendance : attendanceCache;
  csvDownload([['Date', 'Employee', 'Project', 'Check-in (IST)', 'Check-out (IST)', 'Net minutes', 'Late minutes', 'Early departure minutes', 'Status', 'Overtime', 'Check-in location', 'Check-in distance (m)', 'Check-in map', 'Check-out location', 'Check-out distance (m)', 'Check-out map', 'Outside reason', 'Admin note'],
    ...src.map(r => [r.work_date, r.profiles?.full_name || '', projectName(r.project_id || r.profiles?.project_id), istStamp(r.check_in_at), istStamp(r.check_out_at), r.net_work_minutes ?? '', r.late_minutes ?? '', r.early_departure_minutes ?? '', r.status || 'present', r.is_overtime ? 'Yes' : '', r.check_in_at ? (r.check_in_outside_geofence ? 'Outside' : 'Office') : '', r.check_in_distance_metres != null ? Math.round(r.check_in_distance_metres) : '', mapUrl(r.check_in_latitude, r.check_in_longitude), r.check_out_at ? (r.check_out_outside_geofence ? 'Outside' : 'Office') : '', r.check_out_distance_metres != null ? Math.round(r.check_out_distance_metres) : '', mapUrl(r.check_out_latitude, r.check_out_longitude), r.outside_remarks || '', r.admin_note || ''])],
    'ABV_Attendance_' + todayIST() + '.csv');
};

/* Requests */
function renderRequests() {
  $('requestRows').innerHTML = requests.map(r => `<tr><td>${esc(r.profiles?.full_name || '')}</td><td>${esc(r.request_type)}</td><td>${dateFmt(r.attendance_date)}</td><td>${esc(r.reason)}${r.request_type !== 'full_day_leave' && (r.requested_check_in || r.requested_check_out) ? `<br><small>Requested: ${fmt(r.requested_check_in)} / ${fmt(r.requested_check_out)}</small>` : ''}</td><td>${esc(r.status)}${r.admin_remarks ? '<br>' + esc(r.admin_remarks) : ''}</td><td>${r.status === 'pending' && r.employee_id !== user.id ? `<div class="actions"><button onclick="decideRequest('${r.id}','approved')">Approve</button><button class="danger" onclick="decideRequest('${r.id}','rejected')">Reject</button></div>` : '—'}</td></tr>`).join('') || '<tr><td colspan="6">No requests.</td></tr>';
}
const CORRECTION_TYPES = ['missed_check_in', 'missed_check_out', 'gps_issue', 'internet_issue', 'official_field_visit', 'other'];
const istHM = ts => ts ? new Date(ts).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' }) : '';
async function callDecide(id, status, remarks, mode, inTs, outTs) {
  const { data, error } = await sb.rpc('admin_decide_request_ext', { p_request: id, p_status: status, p_remarks: remarks, p_mode: mode || 'as_requested', p_check_in: inTs || null, p_check_out: outTs || null });
  if (error) { alert(error.message); return false; }
  return data;
}
window.decideRequest = async (id, status) => {
  const r = requests.find(x => x.id === id); if (!r) return;
  if (status === 'rejected' || !CORRECTION_TYPES.includes(r.request_type)) {
    const remarks = prompt('Enter administrator remarks (required):'); if (remarks === null) return;
    if (!remarks.trim()) { alert('Remarks are required.'); return; }
    if (await callDecide(id, status, remarks.trim())) loadAdmin();
    return;
  }
  // Correction request: show what will happen to attendance before approving
  const { data: att } = await sb.from('attendance').select('check_in_at,check_out_at,status').eq('employee_id', r.employee_id).eq('work_date', r.attendance_date).maybeSingle();
  const inV = istHM(r.requested_check_in) || istHM(att?.check_in_at), outV = istHM(r.requested_check_out) || istHM(att?.check_out_at);
  const noCheckin = !att?.check_in_at && !r.requested_check_in;
  const dlg = document.createElement('dialog'); dlg.className = 'decide-dlg';
  dlg.innerHTML = `<h3>Approve request — ${esc(r.profiles?.full_name || '')}</h3>
    <p><b>${esc(r.request_type.replace(/_/g, ' '))}</b> for <b>${dateFmt(r.attendance_date)}</b><br><span class="muted">Reason: ${esc(r.reason || '—')}</span></p>
    ${noCheckin ? `<div class="warn-box">⚠ <b>No check-in is recorded for this day</b> and the employee gave no time. Approving it as filed will <b>not</b> change attendance — the day stays absent.<br>If the employee was on leave, use <b>Approve as full-day leave</b>. If they were at work, enter the times below.</div>` : `<p class="muted">Recorded now: ${att?.check_in_at ? 'in ' + istHM(att.check_in_at) : 'no check-in'}${att?.check_out_at ? ', out ' + istHM(att.check_out_at) : ''}${att?.status ? ' (' + esc(att.status) + ')' : ''}.</p>`}
    <div class="row" style="gap:10px"><div><label>Check-in (IST)</label><input type="time" id="dIn" value="${inV}"></div><div><label>Check-out (IST)</label><input type="time" id="dOut" value="${outV}"></div></div>
    <label>Administrator remarks (required)</label><textarea id="dRem" rows="2"></textarea>
    <p id="dMsg" class="muted" style="min-height:1em"></p>
    <div class="actions" style="flex-wrap:wrap;gap:8px"><button id="dTimes">Approve with these times</button><button id="dLeave" class="secondary">Approve as full-day leave</button><button id="dCancel" class="secondary">Cancel</button></div>`;
  document.body.appendChild(dlg); dlg.showModal();
  const close = () => { dlg.close(); dlg.remove(); };
  const ts = v => v ? new Date(`${r.attendance_date}T${v}:00+05:30`).toISOString() : null;
  const rem = () => { const v = dlg.querySelector('#dRem').value.trim(); if (!v) { dlg.querySelector('#dMsg').textContent = 'Please enter remarks.'; dlg.querySelector('#dMsg').className = 'bad'; } return v; };
  dlg.querySelector('#dCancel').onclick = close;
  dlg.querySelector('#dLeave').onclick = async () => { const v = rem(); if (!v) return; if (!confirm(`Mark ${r.profiles?.full_name || 'the employee'} on FULL-DAY LEAVE for ${dateFmt(r.attendance_date)}?`)) return; if (await callDecide(id, 'approved', v, 'as_leave')) { close(); loadAdmin(); } };
  dlg.querySelector('#dTimes').onclick = async () => {
    const v = rem(); if (!v) return;
    const i = dlg.querySelector('#dIn').value, o = dlg.querySelector('#dOut').value;
    if (!i && !o && noCheckin && !confirm('No times entered — attendance will stay ABSENT for this day. Approve anyway?')) return;
    if (await callDecide(id, 'approved', v, 'as_requested', ts(i), ts(o))) { close(); loadAdmin(); }
  };
};

/* Monthly summary */
function workingDates(month, uptoISO, fromISO) {
  const [y, m] = month.split('-').map(Number), out = [];
  for (let d = 1; d <= new Date(Date.UTC(y, m, 0)).getUTCDate(); d++) {
    const iso = `${month}-${String(d).padStart(2, '0')}`;
    if (iso > uptoISO || (fromISO && iso < fromISO)) continue;
    if (new Date(iso + 'T12:00:00Z').getUTCDay() !== 0) out.push(iso);
  }
  return out;
}
$('runMonthly').onclick = async () => {
  const month = $('monthPick').value; if (!month) { msg('monthMsg', 'Choose a month.', 'bad'); return; }
  const [y, m] = month.split('-').map(Number), start = month + '-01', countFrom = ($('monthFrom').value && $('monthFrom').value.startsWith(month)) ? $('monthFrom').value : start, end = `${month}-${String(new Date(Date.UTC(y, m, 0)).getUTCDate()).padStart(2, '0')}`;
  msg('monthMsg', 'Calculating…');
  const { data, error } = await sb.from('attendance').select('*').gte('work_date', start).lte('work_date', end);
  if (error) { msg('monthMsg', error.message, 'bad'); return; }
  const today = todayIST(), upto = end < today ? end : today;
  const pj = $('monthProject').value;
  const staff = emps.filter(e => e.role !== 'admin' && e.approval_status === 'approved' && (!pj || e.project_id === pj));
  monthlyRows = staff.map(e => {
    const from = e.date_of_joining && e.date_of_joining > countFrom ? e.date_of_joining : countFrom;
    const rows = (data || []).filter(r => r.employee_id === e.id && r.work_date >= from && r.work_date <= upto);
    const holidays = new Set(rows.filter(r => r.status === 'holiday' && !r.check_in_at).map(r => r.work_date));
    const wd = workingDates(month, upto, from).filter(d => !holidays.has(d));
    const accounted = new Set(rows.filter(r => !r.is_overtime).map(r => r.work_date));
    const present = rows.filter(r => r.check_in_at && !r.is_overtime && (r.status === 'present' || r.status === 'regularised')).length;
    const half = rows.filter(r => r.status === 'half_day').length, leave = rows.filter(r => r.status === 'leave').length, duty = rows.filter(r => r.status === 'official_duty').length, hol = holidays.size;
    const ot = rows.filter(r => r.is_overtime).length, late = rows.filter(r => r.late_minutes > 0);
    const lateMin = late.reduce((s, r) => s + (r.late_minutes || 0), 0), outside = rows.filter(isOutside).length;
    const net = rows.reduce((s, r) => s + (r.net_work_minutes || 0), 0);
    const absent = wd.filter(d => !accounted.has(d)).length;
    return { e, wd: wd.length, present, half, leave, duty, hol, absent, late: late.length, lateMin, ot, outside, net };
  });
  $('monthlyRows').innerHTML = monthlyRows.map(x => `<tr><td class="who">${avatar(x.e, 26)}<span>${esc(x.e.full_name)}<br><small class="muted">${esc(projectName(x.e.project_id))}</small></span></td><td>${x.wd}</td><td class="ok">${x.present}</td><td>${x.half}</td><td>${x.leave}</td><td class="bad">${x.absent}</td><td class="warn">${x.late}${x.lateMin ? ` <small>(${mins(x.lateMin)})</small>` : ''}</td><td>${x.duty}</td><td>${x.hol}</td><td>${x.ot}</td><td>${x.outside}</td><td>${mins(x.net)}</td></tr>`).join('') || '<tr><td colspan="12">No employees.</td></tr>';
  msg('monthMsg', `Holidays marked in the portal are excluded from working days; official duty counts as paid. Working days counted Monday–Saturday from ${dateFmt(countFrom)} (or the joining date, if later) up to ${dateFmt(upto)}. Public holidays are not yet excluded.`, 'muted');
};
$('exportMonthly').onclick = () => {
  if (!monthlyRows.length) { msg('monthMsg', 'Click "Show summary" first.', 'warn'); return; }
  csvDownload([['Employee', 'Project', 'Working days', 'Present', 'Half days', 'Leave', 'Absent', 'Late days', 'Late minutes', 'Official duty days', 'Holidays', 'Sunday overtime days', 'Outside check-ins', 'Net hours'],
    ...monthlyRows.map(x => [x.e.full_name, projectName(x.e.project_id), x.wd, x.present, x.half, x.leave, x.absent, x.late, x.lateMin, x.duty, x.hol, x.ot, x.outside, (x.net / 60).toFixed(2)])],
    `ABV_Monthly_Summary_${$('monthPick').value}.csv`);
};

/* ---------------- Bulk marking (leave / official duty / holiday) ---------------- */
function bmTargets() {
  const pj = $('bmProject').value;
  return emps.filter(e => e.role !== 'admin' && e.approval_status === 'approved' && (!pj || e.project_id === pj));
}
function bmWorkingDays() {
  const f = $('bmFrom').value, t = $('bmTo').value; if (!f || !t || t < f) return [];
  const out = []; for (let d = new Date(f + 'T12:00:00Z'); d <= new Date(t + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + 1)) if (d.getUTCDay() !== 0) out.push(d.toISOString().slice(0, 10));
  return out;
}
function renderBulk() {
  const mine = projects.filter(p => isSuper() || projectAdmins.some(pa => pa.project_id === p.id && pa.admin_id === user.id) || emps.some(e => e.project_id === p.id && e.role !== 'admin'));
  const keep = $('bmProject').value;
  $('bmProject').innerHTML = '<option value="">All my projects</option>' + mine.map(p => `<option value="${esc(p.id)}">${esc(p.location_name)}</option>`).join('');
  $('bmProject').value = mine.some(p => p.id === keep) ? keep : '';
  const t = bmTargets();
  $('bmPeople').innerHTML = t.map(e => `<label><input type="checkbox" value="${esc(e.id)}" checked> ${esc(e.full_name)} <small class="muted">${esc(projectName(e.project_id))}</small></label>`).join('') || '<span class="muted">No approved employees in this selection.</span>';
  bmPreview();
}
function bmChosen() { return document.querySelector('input[name=bmWho]:checked').value === 'some' ? [...$('bmPeople').querySelectorAll('input:checked')].map(c => c.value) : null; }
function bmPreview() {
  const days = bmWorkingDays(), people = bmChosen() ? bmChosen().length : bmTargets().length;
  const lbl = { official_duty: 'Official duty', holiday: 'Holiday', leave: 'Leave' }[$('bmStatus').value];
  $('bmPreview').textContent = days.length
    ? `${lbl}: ${people} employee(s) × ${days.length} working day(s) (${dateFmt(days[0])} to ${dateFmt(days[days.length - 1])}, Sundays skipped).`
    : 'Choose the dates to see how many working days will be marked.';
}
['bmFrom', 'bmTo', 'bmStatus'].forEach(id => $(id).onchange = bmPreview);
$('bmProject').onchange = renderBulk; $('bmPeople').onchange = bmPreview;
document.querySelectorAll('input[name=bmWho]').forEach(r => r.onchange = () => { $('bmPeople').classList.toggle('hidden', r.value !== 'some' || !r.checked); bmPreview(); });
$('bmApply').onclick = async () => {
  const days = bmWorkingDays(), chosen = bmChosen(), note = $('bmNote').value.trim();
  if (!days.length) { msg('bmMsg', 'Choose a valid From and To date (at least one Monday–Saturday).', 'bad'); return; }
  if (!note) { msg('bmMsg', 'Please enter a reason / note.', 'bad'); return; }
  if (chosen && !chosen.length) { msg('bmMsg', 'Tick at least one employee.', 'bad'); return; }
  if (!confirm($('bmPreview').textContent + '\n\nContinue?')) return;
  $('bmApply').disabled = true;
  try {
    const { data, error } = await sb.rpc('admin_bulk_mark', { p_from: $('bmFrom').value, p_to: $('bmTo').value, p_status: $('bmStatus').value, p_note: note, p_project: $('bmProject').value || null, p_employees: chosen });
    if (error) throw error;
    msg('bmMsg', `Done: ${data.marked} day(s) marked for ${data.people} employee(s) over ${data.working_days} working day(s).` + (data.skipped_checked_in ? ` ${data.skipped_checked_in} day(s) were left unchanged because the employee had already checked in.` : ''), 'ok');
    loadAdmin();
  } catch (e) { msg('bmMsg', e.message || String(e), 'bad'); } finally { $('bmApply').disabled = false; }
};
$('bmUndo').onclick = async () => {
  if (!bmWorkingDays().length) { msg('bmMsg', 'Choose the From and To dates to undo.', 'bad'); return; }
  if (!confirm(`Remove bulk markings (leave / official duty / holiday) between ${dateFmt($('bmFrom').value)} and ${dateFmt($('bmTo').value)} for the selected employees? Days with a check-in are not touched.`)) return;
  const { data, error } = await sb.rpc('admin_bulk_unmark', { p_from: $('bmFrom').value, p_to: $('bmTo').value, p_project: $('bmProject').value || null, p_employees: bmChosen() });
  if (error) msg('bmMsg', error.message, 'bad'); else { msg('bmMsg', `${data} marked day(s) removed.`, 'ok'); loadAdmin(); }
};

/* ---------------- Projects ---------------- */
function parseMapLink(raw) {
  let s = String(raw || '').trim(); if (!s) return { error: 'Paste a Google Maps link or coordinates.' };
  try { s = decodeURIComponent(s); } catch (_) { /* keep as typed */ }
  const num = '(-?\\d{1,3}(?:\\.\\d+)?)';
  const tries = [
    new RegExp('!3d' + num + '!4d' + num),                                                  // place pin
    new RegExp('[?&](?:q|query|ll|destination|daddr|center|sll)=\\s*' + num + '\\s*,\\s*\\+?' + num), // ?q=lat,lng
    new RegExp('@' + num + ',' + num),                                                      // map centre
    new RegExp('^\\s*' + num + '\\s*,\\s*' + num + '\\s*$')                                 // plain "lat, lng"
  ];
  for (const re of tries) {
    const m = s.match(re);
    if (m) { const lat = +m[1], lng = +m[2]; if (Math.abs(lat) <= 90 && Math.abs(lng) <= 180) return { lat, lng }; }
  }
  if (/goo\.gl|maps\.app/i.test(s)) return { error: 'Short links (maps.app.goo.gl) cannot be read directly. Open the link in your browser, then copy the full address from the address bar and paste it here — or in Google Maps press and hold the exact spot and copy the numbers shown (e.g. 28.61390, 77.20900).' };
  return { error: 'Could not find a location in this link. Paste the full Google Maps link, or coordinates like 28.61390, 77.20900.' };
}
function previewProject() {
  const lat = parseFloat($('pjLat').value), lng = parseFloat($('pjLng').value);
  if (isNaN(lat) || isNaN(lng)) { $('pjPreview').innerHTML = ''; return; }
  $('pjPreview').innerHTML = `<iframe title="Map preview" loading="lazy" src="https://maps.google.com/maps?q=${lat},${lng}&z=17&output=embed"></iframe><small class="muted">Check the pin is the exact entrance / reporting point. ${mapLink(lat, lng)}</small>`;
}
$('pjRead').onclick = () => {
  const r = parseMapLink($('pjLink').value);
  if (r.error) { msg('pjMsg', r.error, 'bad'); return; }
  $('pjLat').value = r.lat.toFixed(7); $('pjLng').value = r.lng.toFixed(7); msg('pjMsg', 'Location read from link. Check the map preview below.', 'ok'); previewProject();
};
$('pjLat').oninput = previewProject; $('pjLng').oninput = previewProject;
function renderProjects() {
  const projAdminOpts = emps.filter(e => e.role === 'project_admin' && e.approval_status === 'approved');
  $('pjAdmins').innerHTML = projAdminOpts.map(a => `<label class="check"><input type="checkbox" value="${esc(a.id)}"> ${esc(a.full_name)}</label>`).join('') || '<small class="muted">No Project Admins yet. Make an approved employee a Project Admin in the Employees tab (Edit).</small>';
  const staff = emps.filter(e => e.role !== 'admin');
  $('projectRows').innerHTML = projects.map(p => {
    const admins = projectAdmins.filter(pa => pa.project_id === p.id).map(pa => adminName(pa.admin_id)).join(', ') || '—';
    const canEdit = isSuper() || projectAdmins.some(pa => pa.project_id === p.id && pa.admin_id === user.id);
    return `<tr><td><b>${esc(p.location_name)}</b>${p.is_default ? ' <span class="pill">Default</span>' : ''}${p.notes ? `<br><small class="muted">${esc(p.notes)}</small>` : ''}</td><td>${Number(p.latitude).toFixed(5)}, ${Number(p.longitude).toFixed(5)}<br>${mapLink(p.latitude, p.longitude)}</td><td>${p.radius_metres} m</td><td>${contacts[p.id]?.owner_name || contacts[p.id]?.owner_email ? `${esc(contacts[p.id].owner_name || '')}<br><small class="muted">${esc(contacts[p.id].owner_email || '')}${contacts[p.id].owner_phone ? ' · ' + esc(contacts[p.id].owner_phone) : ''}</small>` : '—'}</td><td>${esc(admins)}</td><td>${staff.filter(s => s.project_id === p.id).length}</td><td>${p.is_active ? '<span class="pill pill-ok">Active</span>' : '<span class="pill">Inactive</span>'}</td><td>${canEdit ? `<button class="secondary" onclick="editProject('${p.id}')">Edit</button>` : '—'}</td></tr>`;
  }).join('') || '<tr><td colspan="8">No projects.</td></tr>';
  const opts = '<option value="">All projects</option>' + projects.map(p => `<option value="${esc(p.id)}">${esc(p.location_name)}</option>`).join('');
  const keepA = $('attProject').value, keepM = $('monthProject').value;
  $('attProject').innerHTML = opts; $('monthProject').innerHTML = opts; $('attProject').value = keepA; $('monthProject').value = keepM;
}
function resetProjectForm() {
  editingProjectId = null; ['pjName', 'pjLink', 'pjLat', 'pjLng', 'pjNotes', 'pjOwnerName', 'pjOwnerEmail', 'pjOwnerPhone'].forEach(i => $(i).value = ''); $('pjRadius').value = 100; $('pjActive').checked = true;
  $('pjAdmins').querySelectorAll('input').forEach(c => c.checked = false); $('pjFormTitle').textContent = 'Add a project location'; $('pjCancel').classList.add('hidden'); $('pjPreview').innerHTML = ''; msg('pjMsg', '');
}
window.editProject = id => {
  const p = projectById(id); if (!p) return; editingProjectId = id;
  $('pjName').value = p.location_name; $('pjLink').value = p.map_link || ''; $('pjLat').value = p.latitude; $('pjLng').value = p.longitude;
  $('pjRadius').value = p.radius_metres; $('pjNotes').value = p.notes || ''; $('pjActive').checked = p.is_active;
  const c = contacts[id] || {}; $('pjOwnerName').value = c.owner_name || ''; $('pjOwnerEmail').value = c.owner_email || ''; $('pjOwnerPhone').value = c.owner_phone || '';
  $('pjAdmins').querySelectorAll('input').forEach(c => c.checked = projectAdmins.some(pa => pa.project_id === id && pa.admin_id === c.value));
  $('pjFormTitle').textContent = 'Edit project: ' + p.location_name; $('pjCancel').classList.remove('hidden'); previewProject(); msg('pjMsg', '');
  $('pjForm').scrollIntoView({ behavior: 'smooth', block: 'start' });
};
$('pjCancel').onclick = resetProjectForm;
$('pjSave').onclick = async () => {
  const name = $('pjName').value.trim(), lat = parseFloat($('pjLat').value), lng = parseFloat($('pjLng').value), radius = parseInt($('pjRadius').value, 10);
  if (!name) { msg('pjMsg', 'Project name is required.', 'bad'); return; }
  if (isNaN(lat) || isNaN(lng)) { msg('pjMsg', 'Read the location from a map link first (or type the coordinates).', 'bad'); return; }
  if (!(radius >= 25 && radius <= 1000)) { msg('pjMsg', 'Radius must be between 25 and 1000 metres.', 'bad'); return; }
  const badOwner = splitEmails($('pjOwnerEmail').value).filter(e => !EMAIL_RE.test(e));
  if (badOwner.length) { msg('pjMsg', 'Owner email not valid: ' + badOwner.join(', '), 'bad'); return; }
  if (editingProjectId && projectById(editingProjectId)?.is_default && !$('pjActive').checked && !confirm('This is the default office. Deactivating it will stop check-in for everyone assigned to it. Continue?')) return;
  $('pjSave').disabled = true;
  try {
    const { data: id, error } = await sb.rpc('save_project', { p_id: editingProjectId, p_name: name, p_latitude: lat, p_longitude: lng, p_radius: radius, p_map_link: $('pjLink').value.trim() || null, p_notes: $('pjNotes').value.trim() || null, p_active: $('pjActive').checked, p_owner_name: $('pjOwnerName').value.trim() || null, p_owner_email: $('pjOwnerEmail').value.trim() || null, p_owner_phone: $('pjOwnerPhone').value.trim() || null });
    if (error) throw error;
    if (isSuper()) {
      const admins = [...$('pjAdmins').querySelectorAll('input:checked')].map(c => c.value);
      const { error: e2 } = await sb.rpc('set_project_admins', { p_project: id, p_admins: admins }); if (e2) throw e2;
    }
    msg('pjMsg', 'Project saved.', 'ok'); await loadProjects(); await loadRegOptions(); resetProjectForm(); loadAdmin();
  } catch (e) { msg('pjMsg', e.message || String(e), 'bad'); } finally { $('pjSave').disabled = false; }
};

/* ---------------- Send mail (via the admin's own mailbox) ---------------- */
const EMAIL_RE = /^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/;
function splitEmails(t) { return String(t || '').split(/[\s,;]+/).map(x => x.trim()).filter(Boolean); }
function mailProjects() {
  const pj = $('mailProject').value;
  const mine = projects.filter(p => isSuper() || projectAdmins.some(pa => pa.project_id === p.id && pa.admin_id === user.id) || emps.some(e => e.project_id === p.id && e.role !== 'admin'));
  return pj ? mine.filter(p => p.id === pj) : mine;
}
function mailCandidates() {
  const pids = new Set(mailProjects().map(p => p.id)), out = [], noEmail = [], seen = new Set();
  const add = (email, name, kind) => { const k = String(email || '').toLowerCase(); if (!k || seen.has(k)) return; seen.add(k); out.push({ email, name, kind }); };
  if ($('mailEmp').checked) emps.filter(e => e.role === 'employee' && e.id !== user.id && (!$('mailProject').value || pids.has(e.project_id))
      && (e.approval_status === 'approved' || ($('mailPending').checked && e.approval_status === 'pending')))
    .forEach(e => e.email ? add(e.email, e.full_name, 'employee') : noEmail.push(e.full_name));
  if ($('mailOwners').checked) mailProjects().forEach(p => { const c = contacts[p.id]; splitEmails(c?.owner_email).forEach(m => add(m, (c.owner_name || 'Owner') + ' — ' + p.location_name, 'owner')); });
  if ($('mailAdmins').checked) projectAdmins.filter(pa => pids.has(pa.project_id) && pa.admin_id !== user.id).forEach(pa => { const a = emps.find(e => e.id === pa.admin_id); if (a?.email) add(a.email, a.full_name, 'admin'); });
  splitEmails($('mailExtra').value).forEach(m => add(m, 'Extra address', 'extra'));
  return { list: out, noEmail };
}
function renderMail() {
  const mine = projects.filter(p => isSuper() || projectAdmins.some(pa => pa.project_id === p.id && pa.admin_id === user.id) || emps.some(e => e.project_id === p.id && e.role !== 'admin'));
  const keep = $('mailProject').value;
  $('mailProject').innerHTML = '<option value="">All my projects</option>' + mine.map(p => `<option value="${esc(p.id)}">${esc(p.location_name)}</option>`).join('');
  $('mailProject').value = mine.some(p => p.id === keep) ? keep : '';
  if (!$('mailBody').value) $('mailBody').value = `\n\nRegards,\n${profile.full_name}\nAnand Behl Verma & Co., Chartered Accountants`;
  renderMailList();
}
const KIND_LABEL = { employee: 'Employee', owner: 'Owner', admin: 'Admin', extra: 'Extra' };
function renderMailList() {
  const { list, noEmail } = mailCandidates();
  $('mailList').innerHTML = list.map(r => `<label><input type="checkbox" value="${esc(r.email)}" data-kind="${r.kind}" checked${r.kind === 'extra' && !EMAIL_RE.test(r.email) ? ' disabled' : ''}> <span class="kind kind-${r.kind}">${KIND_LABEL[r.kind]}</span> ${esc(r.name)} <small class="${r.kind === 'extra' && !EMAIL_RE.test(r.email) ? 'bad' : 'muted'}">${esc(r.email)}${r.kind === 'extra' && !EMAIL_RE.test(r.email) ? ' (not a valid address)' : ''}</small></label>`).join('') || '<span class="muted">Nobody selected yet — tick who should receive the mail above.</span>';
  const missingOwners = $('mailOwners').checked ? mailProjects().filter(p => !contacts[p.id]?.owner_email).map(p => p.location_name) : [];
  $('mailNoEmail').textContent = [noEmail.length ? `No email address on file for: ${noEmail.join(', ')}.` : '', missingOwners.length ? `No owner email saved for: ${missingOwners.join(', ')} (add it in the Projects tab).` : ''].filter(Boolean).join(' ');
  updateMailCount();
}
function selectedRecipients() { return [...$('mailList').querySelectorAll('input:checked:not(:disabled)')].map(c => ({ email: c.value, kind: c.dataset.kind })); }
function updateMailCount() { $('mailCount').textContent = `(${selectedRecipients().length} selected)`; }
['mailProject', 'mailEmp', 'mailPending', 'mailOwners', 'mailAdmins'].forEach(id => $(id).onchange = renderMailList);
$('mailExtra').oninput = renderMailList;
$('mailList').onchange = updateMailCount;
$('mailAll').onclick = () => { $('mailList').querySelectorAll('input:not(:disabled)').forEach(c => c.checked = true); updateMailCount(); };
$('mailNone').onclick = () => { $('mailList').querySelectorAll('input').forEach(c => c.checked = false); updateMailCount(); };
function mailReady() {
  const sel = selectedRecipients(), subject = $('mailSubject').value.trim(), body = $('mailBody').value;
  if (!sel.length) { msg('mailMsg', 'Select at least one recipient.', 'bad'); return null; }
  if (!subject) { msg('mailMsg', 'Please enter a subject.', 'bad'); return null; }
  if (!body.trim()) { msg('mailMsg', 'Please type a message.', 'bad'); return null; }
  const visible = $('mailOwnersTo').checked;
  const to = sel.filter(r => visible && (r.kind === 'owner' || r.kind === 'extra')).map(r => r.email);
  const bcc = sel.filter(r => !to.includes(r.email)).map(r => r.email);
  return { to, bcc, subject, body, n: sel.length };
}
$('mailGmail').onclick = () => {
  const m = mailReady(); if (!m) return;
  const url = 'https://mail.google.com/mail/?view=cm&fs=1' + (m.to.length ? '&to=' + encodeURIComponent(m.to.join(',')) : '') + (m.bcc.length ? '&bcc=' + encodeURIComponent(m.bcc.join(',')) : '') + '&su=' + encodeURIComponent(m.subject) + '&body=' + encodeURIComponent(m.body);
  window.open(url, '_blank', 'noopener');
  msg('mailMsg', `Gmail opened with ${m.n} recipient(s)${m.to.length ? ` (${m.to.length} in To, ${m.bcc.length} in BCC)` : ' in BCC'}. Check the email there and press Send. (Sign in to Gmail first if asked.)`, 'ok');
};
$('mailApp').onclick = () => {
  const m = mailReady(); if (!m) return;
  const url = 'mailto:' + m.to.map(encodeURIComponent).join(',') + '?' + (m.bcc.length ? 'bcc=' + encodeURIComponent(m.bcc.join(',')) + '&' : '') + 'subject=' + encodeURIComponent(m.subject) + '&body=' + encodeURIComponent(m.body);
  if (url.length > 1900) { msg('mailMsg', 'This email is too long for the email-app link. Use "Open in Gmail", or "Copy email addresses" and paste them yourself.', 'warn'); return; }
  location.href = url;
  msg('mailMsg', `Your email app should open with ${m.n} recipient(s). Check it there and press Send.`, 'ok');
};
$('mailCopy').onclick = async () => {
  const sel = selectedRecipients().map(r => r.email); if (!sel.length) { msg('mailMsg', 'Select at least one recipient.', 'bad'); return; }
  try { await navigator.clipboard.writeText(sel.join(', ')); msg('mailMsg', `${sel.length} email address(es) copied. Paste them into the BCC field of your email.`, 'ok'); }
  catch (_) { prompt('Copy these addresses:', sel.join(', ')); }
};

/* ---------------- Salary (Super Administrator only) ---------------- */
const pay = { settings: null, salaries: [], holidays: [], adjustments: [], attendance: [], result: null, month: null, ready: false, locks: [], lockedView: null };
const inr = (n, dp = 0) => '₹' + Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp });
const minsText = m => m ? (m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m} min`) : '—';
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const monthLabel = m => { const [y, mo] = m.split('-').map(Number); return `${MONTHS[mo - 1]} ${y}`; };
function payDateFor(month, st) { const [y, m] = month.split('-').map(Number); const d = new Date(Date.UTC(y, m, (st || pay.settings)?.pay_day_of_next_month || 7)); return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }); }
function latestSalary(id) { return pay.salaries.filter(x => x.employee_id === id).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0]; }
function payStaff() { return emps.filter(e => e.role !== 'admin' && e.approval_status === 'approved').sort((a, b) => a.full_name.localeCompare(b.full_name)); }

async function loadPayrollBase() {
  if (!isSuper()) return;
  const [a, b, c, d] = await Promise.all([
    sb.from('payroll_settings').select('*').eq('id', 1).maybeSingle(),
    sb.from('employee_salaries').select('*'),
    sb.from('firm_holidays').select('*').order('holiday_date'),
    sb.from('payroll_locks').select('pay_month,locked_at,locked_by,employees,total_net')
  ]);
  pay.locks = d.error ? [] : (d.data || []);
  const err = a.error || b.error || c.error;
  if (err) { msg('salMsg', 'Payroll is not set up yet (run Migration 006): ' + err.message, 'bad'); pay.ready = false; return; }
  pay.settings = a.data || {}; pay.salaries = b.data || []; pay.holidays = c.data || []; pay.ready = true;
  if (!$('salMonth').value) $('salMonth').value = todayIST().slice(0, 7);
  renderRules(); renderSalaryMaster(); renderHolidays(); renderAdjustments();
}

/* Pay rules */
function renderRules() {
  const s = pay.settings || {};
  $('ruleBasis').value = s.per_day_basis || '26'; $('ruleLeave').value = s.paid_leave_per_month ?? 0; $('ruleLate').value = s.late_treatment || 'report_only';
  $('ruleN').value = s.late_every_n ?? 3; $('ruleGrace').value = s.grace_minutes ?? 0; $('ruleOT').value = s.sunday_ot_multiplier ?? 1.5;
  $('ruleAbsent').value = s.absent_multiplier ?? 1; $('rulePF').value = s.pf_rate != null ? +(s.pf_rate * 100).toFixed(2) : ''; $('ruleESI').value = s.esi_rate != null ? +(s.esi_rate * 100).toFixed(2) : '';
  $('rulePayDay').value = s.pay_day_of_next_month ?? 7;
}
$('ruleSave').onclick = async () => {
  const num = id => $(id).value === '' ? null : Number($(id).value);
  const row = { id: 1, per_day_basis: $('ruleBasis').value, paid_leave_per_month: num('ruleLeave') ?? 0, late_treatment: $('ruleLate').value, late_every_n: num('ruleN') ?? 3,
    grace_minutes: num('ruleGrace') ?? 0, sunday_ot_multiplier: num('ruleOT') ?? 1.5, absent_multiplier: num('ruleAbsent') ?? 1,
    pf_rate: num('rulePF') == null ? null : num('rulePF') / 100, esi_rate: num('ruleESI') == null ? null : num('ruleESI') / 100,
    pay_day_of_next_month: num('rulePayDay') ?? 7, updated_at: new Date().toISOString(), updated_by: user.id };
  const { error } = await sb.from('payroll_settings').upsert(row);
  if (error) { msg('ruleMsg', error.message, 'bad'); return; }
  pay.settings = row; msg('ruleMsg', 'Pay rules saved. Click Calculate to refresh the salary.', 'ok');
};

/* Salary master */
function renderSalaryMaster() {
  const firstOfNext = (() => { const t = todayIST(); const [y, m] = t.split('-').map(Number); return m === 12 ? `${y + 1}-01-01` : `${y}-${String(m + 1).padStart(2, '0')}-01`; })();
  $('salMasterRows').innerHTML = payStaff().map(e => {
    const s = latestSalary(e.id) || {}, id = e.id;
    return `<tr><td class="who">${avatar(e, 26)}<span><b>${esc(e.full_name)}</b><br><small class="muted">${esc(e.designation || '')}${s.effective_from ? ' · since ' + dateFmt(s.effective_from) : ' · <span class="bad">no salary set</span>'}</small></span></td>
      <td><input class="money-in" type="number" min="0" id="sg-${id}" value="${s.monthly_gross ?? ''}"></td><td><input class="money-in" type="number" min="0" id="sb-${id}" value="${s.basic ?? ''}"></td>
      <td><input class="money-in" type="number" min="0" id="sa-${id}" value="${s.allowances ?? 0}"></td>
      <td><input type="checkbox" id="sp-${id}" ${s.pf_applicable ? 'checked' : ''} style="width:auto"></td><td><input type="checkbox" id="se-${id}" ${s.esi_applicable ? 'checked' : ''} style="width:auto"></td>
      <td><input class="money-in" type="number" min="0" id="st-${id}" value="${s.tds_monthly ?? 0}"></td>
      <td><select id="sm-${id}">${['Bank transfer', 'UPI', 'Cheque', 'Cash'].map(o => `<option${(s.payment_mode || 'Bank transfer') === o ? ' selected' : ''}>${o}</option>`).join('')}</select></td>
      <td><input type="date" id="sf-${id}" value="${s.effective_from || firstOfNext}"></td>
      <td><button class="secondary" onclick="saveSalary('${id}')">Save</button></td></tr>`;
  }).join('') || '<tr><td colspan="10">No approved employees.</td></tr>';
}
window.saveSalary = async id => {
  const g = $('sg-' + id).value, eff = $('sf-' + id).value;
  if (g === '' || Number(g) < 0) { msg('masterMsg', 'Enter the monthly gross salary (0 or more).', 'bad'); return; }
  if (!eff || !eff.endsWith('-01')) { msg('masterMsg', 'Effective date must be the 1st of a month.', 'bad'); return; }
  const row = { employee_id: id, effective_from: eff, monthly_gross: Number(g), basic: $('sb-' + id).value === '' ? null : Number($('sb-' + id).value), allowances: Number($('sa-' + id).value || 0),
    pf_applicable: $('sp-' + id).checked, esi_applicable: $('se-' + id).checked, tds_monthly: Number($('st-' + id).value || 0), payment_mode: $('sm-' + id).value, updated_at: new Date().toISOString(), updated_by: user.id };
  const { error } = await sb.from('employee_salaries').upsert(row);
  if (error) { msg('masterMsg', error.message, 'bad'); return; }
  const name = emps.find(e => e.id === id)?.full_name || '';
  msg('masterMsg', `Saved: ${name} — ${inr(row.monthly_gross)} per month from ${dateFmt(eff)}.`, 'ok');
  await loadPayrollBase();
};

/* Holidays */
function renderHolidays() {
  $('holRows').innerHTML = pay.holidays.map(h => `<tr><td>${dateFmt(h.holiday_date)}</td><td>${new Date(h.holiday_date + 'T12:00:00Z').toLocaleDateString('en-IN', { weekday: 'long', timeZone: 'UTC' })}</td><td>${esc(h.name)}</td>
    <td><div class="actions"><button class="secondary" onclick="markHoliday('${h.holiday_date}')">Mark in attendance</button><button class="danger" onclick="deleteHoliday('${h.holiday_date}')">Remove</button></div></td></tr>`).join('') || '<tr><td colspan="4">No holidays added.</td></tr>';
}
$('holAdd').onclick = async () => {
  const d = $('holDate').value, n = $('holName').value.trim();
  if (!d || !n) { msg('holMsg', 'Enter the date and the occasion.', 'bad'); return; }
  if (new Date(d + 'T12:00:00Z').getUTCDay() === 0) { msg('holMsg', 'That date is a Sunday (already a weekly off).', 'warn'); return; }
  const { error } = await sb.from('firm_holidays').upsert({ holiday_date: d, name: n, is_paid: true, created_by: user.id });
  if (error) { msg('holMsg', error.message, 'bad'); return; }
  $('holDate').value = ''; $('holName').value = ''; msg('holMsg', 'Holiday added. Use "Mark in attendance" so it shows for every employee.', 'ok'); await loadPayrollBase();
};
window.markHoliday = async d => {
  const h = pay.holidays.find(x => x.holiday_date === d); if (!h) return;
  if (!confirm(`Mark ${dateFmt(d)} (${h.name}) as Holiday in attendance for all employees? Anyone who has already checked in that day is not changed.`)) return;
  const { data, error } = await sb.rpc('admin_bulk_mark', { p_from: d, p_to: d, p_status: 'holiday', p_note: h.name, p_project: null, p_employees: null });
  if (error) msg('holMsg', error.message, 'bad'); else { msg('holMsg', `${dateFmt(d)} marked as holiday for ${data.people} employee(s).`, 'ok'); loadAdmin(); }
};
window.deleteHoliday = async d => {
  if (!confirm(`Remove ${dateFmt(d)} from the paid holiday list? (Attendance markings, if any, stay — undo them in Leave / corrections.)`)) return;
  const { error } = await sb.from('firm_holidays').delete().eq('holiday_date', d);
  if (error) msg('holMsg', error.message, 'bad'); else { msg('holMsg', 'Holiday removed.', 'ok'); await loadPayrollBase(); }
};

/* Adjustments */
function renderAdjustments() {
  const by = new Map(pay.adjustments.map(a => [a.employee_id, a]));
  $('adjRows').innerHTML = payStaff().map(e => { const a = by.get(e.id) || {}, id = e.id;
    return `<tr><td>${esc(e.full_name)}</td><td><input class="money-in" type="number" min="0" id="aa-${id}" value="${a.advance_recovery || ''}"></td><td><input class="money-in" type="number" min="0" id="ad-${id}" value="${a.other_deductions || ''}"></td><td><input class="money-in" type="number" min="0" id="ap-${id}" value="${a.other_additions || ''}"></td><td><input id="an-${id}" value="${esc(a.note || '')}" placeholder="optional"></td></tr>`; }).join('');
}
$('adjSave').onclick = async () => {
  const month = $('salMonth').value; if (!month) { msg('adjMsg', 'Choose the month at the top first.', 'bad'); return; }
  const rows = payStaff().map(e => ({ employee_id: e.id, pay_month: month + '-01', advance_recovery: Number($('aa-' + e.id).value || 0), other_deductions: Number($('ad-' + e.id).value || 0), other_additions: Number($('ap-' + e.id).value || 0), note: $('an-' + e.id).value.trim() || null, updated_at: new Date().toISOString(), updated_by: user.id }))
    .filter(r => r.advance_recovery || r.other_deductions || r.other_additions || r.note || pay.adjustments.some(a => a.employee_id === r.employee_id));
  if (!rows.length) { msg('adjMsg', 'Nothing to save.', 'muted'); return; }
  const { error } = await sb.from('payroll_adjustments').upsert(rows);
  if (error) { msg('adjMsg', error.message, 'bad'); return; }
  msg('adjMsg', `Adjustments saved for ${monthLabel(month)}.`, 'ok'); await runPayroll();
};

/* Calculate */
async function runPayroll() {
  if (!pay.ready) { await loadPayrollBase(); if (!pay.ready) return; }
  const month = $('salMonth').value; if (!month) { msg('salMsg', 'Choose a month.', 'bad'); return; }
  const { start, end } = ABVPayroll.monthBounds(month);
  if (pay.locks.some(l => l.pay_month === start)) {
    msg('salMsg', 'Loading the locked salary register…');
    const { data, error } = await sb.from('payroll_locks').select('*').eq('pay_month', start).maybeSingle();
    if (error || !data) { msg('salMsg', (error && error.message) || 'Could not load the locked register.', 'bad'); return; }
    pay.result = data.snapshot.result; pay.lockedView = data; pay.month = month;
    pay.adjustments = []; renderAdjustments(); renderPayroll(); return;
  }
  pay.lockedView = null;
  msg('salMsg', 'Calculating…');
  const [a, b] = await Promise.all([
    sb.from('attendance').select('employee_id,work_date,check_in_at,status,late_minutes,is_overtime,net_work_minutes').gte('work_date', start).lte('work_date', end),
    sb.from('payroll_adjustments').select('*').eq('pay_month', start)
  ]);
  if (a.error || b.error) { msg('salMsg', (a.error || b.error).message, 'bad'); return; }
  pay.attendance = a.data || []; pay.adjustments = b.data || []; pay.month = month;
  pay.result = ABVPayroll.computePayroll({ month, today: todayIST(), employees: emps, salaries: pay.salaries, settings: pay.settings, holidays: pay.holidays, attendance: pay.attendance, adjustments: pay.adjustments });
  pay.result.rows.forEach(r => { r.projectName = projectName(r.employee.project_id); });
  pay.result.settings = Object.assign({}, pay.settings);
  renderAdjustments(); renderPayroll();
}
$('salRun').onclick = runPayroll;
$('salMonth').onchange = () => { pay.result = null; $('salRows').innerHTML = '<tr><td colspan="16" class="muted">Click Calculate.</td></tr>'; $('salFoot').innerHTML = ''; runPayroll(); };
function renderPayroll() {
  const R = pay.result; if (!R) return;
  const missing = payStaff().filter(e => !R.rows.some(r => r.employee.id === e.id)).map(e => e.full_name);
  const over = R.rows.filter(r => r.grossEarned - r.totalDeductions < 0).map(r => `${r.employee.full_name} (short by ${inr(r.totalDeductions - r.grossEarned)})`);
  $('salRows').innerHTML = R.rows.map(r => `<tr><td class="who">${avatar(r.employee, 26)}<span><b>${esc(r.employee.full_name)}</b><br><small class="muted">${esc(r.employee.designation || '')}</small></span></td>
    <td>${inr(r.gross)}</td><td>${inr(r.perDay, 2)}</td><td>${r.workingDays}${r.holidays ? ` <small class="muted">(+${r.holidays} hol)</small>` : ''}</td><td>${r.present}${r.future ? ` <small class="muted">+${r.future}*</small>` : ''}</td><td>${r.duty || '—'}</td><td>${r.half || '—'}</td><td>${r.leave || '—'}</td>
    <td class="${r.absent ? 'bad' : ''}">${r.absent || '—'}${r.dutyNoCheckin ? ` <small class="muted">(${r.dutyNoCheckin} duty, no check-in)</small>` : ''}</td><td class="${r.lateDays ? 'warn' : ''}">${r.lateDays || '—'}</td><td class="${r.lateMinutesTotal ? 'warn' : ''}">${minsText(r.lateMinutesTotal)}</td><td>${r.otDays || '—'}</td>
    <td>${r.lopDays || '—'}${r.preJoinDays ? ` <small class="muted">(${r.preJoinDays} before joining)</small>` : ''}</td><td>${inr(r.grossEarned)}</td><td>${r.totalDeductions ? inr(r.totalDeductions) : '—'}</td><td><b>${inr(r.net)}</b></td></tr>`).join('') || '<tr><td colspan="16">No employees with a salary for this month.</td></tr>';
  const T = R.totals;
  $('salFoot').innerHTML = R.rows.length ? `<tr><td>Total (${R.rows.length})</td><td>${inr(T.gross)}</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>${minsText(T.lateMinutesTotal)}</td><td></td><td></td><td>${inr(T.grossEarned)}</td><td>${inr(T.totalDeductions)}</td><td>${inr(T.net)}</td></tr>` : '';
  const L = pay.lockedView, m0 = R.start.slice(0, 7), monthEnded = R.end < todayIST();
  $('salLock').classList.toggle('hidden', !!L || !monthEnded || R.provisional);
  $('salUnlock').classList.toggle('hidden', !L);
  ['adjSave'].forEach(id => { $(id).disabled = !!L; });
  if (L) { msg('salMsg', `🔒 ${monthLabel(m0)} is LOCKED (salary paid) — locked on ${istStamp(L.locked_at)}. This is the frozen register as paid: ${R.rows.length} employees, net ${inr(L.total_net)}. Attendance, adjustments and holidays of this month cannot be changed until it is unlocked.`, 'ok'); return; }
  msg('salMsg', `${monthLabel(R.start.slice(0, 7))}: ${R.monthWorkingDays} working days (Mon–Sat minus paid holidays). Salary payable on ${payDateFor(R.start.slice(0, 7))}.` + (R.provisional ? ' PROVISIONAL — the month has not ended; * days still to come are assumed worked.' : ' Final.') + (missing.length ? ` No salary set for: ${missing.join(', ')}.` : '') + (over.length ? ` ⚠ Deductions exceed earnings for: ${over.join('; ')} — net shown as ₹0; reduce the advance / deduction in Adjustments.` : ''), R.provisional || over.length ? 'warn' : 'ok');
}

/* Lock / unlock a paid month */
$('salLock').onclick = async () => {
  const R = pay.result; if (!R || pay.lockedView) return;
  const m = R.start.slice(0, 7);
  if (R.provisional) { msg('salMsg', 'A month can be locked only after it has ended.', 'warn'); return; }
  if (!confirm(`Lock ${monthLabel(m)}?\n\nNet salary ${inr(R.totals.net)} for ${R.rows.length} employees will be frozen exactly as shown, and no attendance, leave, adjustment or holiday of ${monthLabel(m)} can be changed afterwards (unless you unlock it with a reason).\n\nLock only after the salary has been paid.`)) return;
  const snapshot = JSON.parse(JSON.stringify({ result: R, locked_from: 'ABV portal', generated_at: new Date().toISOString() }));
  const { error } = await sb.rpc('lock_payroll_month', { p_month: R.start, p_snapshot: snapshot, p_total: R.totals.net, p_employees: R.rows.length });
  if (error) { msg('salMsg', error.message, 'bad'); return; }
  await loadPayrollBase(); await runPayroll();
};
$('salUnlock').onclick = async () => {
  const L = pay.lockedView; if (!L) return;
  const reason = prompt(`Reason for unlocking ${monthLabel(L.pay_month.slice(0, 7))} (kept in the audit log):`);
  if (reason === null) return; if (!reason.trim()) { alert('A reason is required.'); return; }
  const { error } = await sb.rpc('unlock_payroll_month', { p_month: L.pay_month, p_reason: reason.trim() });
  if (error) { msg('salMsg', error.message, 'bad'); return; }
  pay.lockedView = null; await loadPayrollBase(); await runPayroll();
};

/* Full backup (Super Administrator) */
async function fetchAllRows(table, order) {
  const out = []; let from = 0; const size = 1000;
  for (;;) {
    let q = sb.from(table).select('*').range(from, from + size - 1); if (order) q = q.order(order);
    const { data, error } = await q; if (error) throw new Error(table + ': ' + error.message);
    out.push(...(data || [])); if (!data || data.length < size) break; from += size;
  }
  return out;
}
$('backupBtn').onclick = async () => {
  const tables = [['profiles', 'created_at'], ['office_locations', 'created_at'], ['project_admins', null], ['project_contacts', null], ['attendance', 'work_date'], ['regularisation_requests', 'created_at'], ['leave_requests', 'created_at'], ['employee_salaries', 'effective_from'], ['payroll_settings', null], ['payroll_adjustments', 'pay_month'], ['firm_holidays', 'holiday_date'], ['payroll_locks', 'pay_month'], ['audit_logs', 'created_at']];
  $('backupBtn').disabled = true; msg('backupMsg', 'Preparing backup…');
  try {
    const out = { firm: 'Anand Behl Verma & Co.', created_at: new Date().toISOString(), created_by: profile.full_name, note: 'Full data backup of the ABV attendance portal. Employee photos are not included (use Employees > Download photos).', tables: {} };
    for (const [t, o] of tables) { msg('backupMsg', `Reading ${t}…`); out.tables[t] = await fetchAllRows(t, o); }
    const counts = Object.entries(out.tables).map(([t, r]) => `${t}: ${r.length}`).join(', ');
    downloadBlob(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' }), `ABV_Portal_Backup_${todayIST()}.json`);
    msg('backupMsg', `Backup downloaded (${counts}). Keep it in a safe place — it contains salary and personal data.`, 'ok');
  } catch (e) { msg('backupMsg', 'Backup failed: ' + (e.message || e), 'bad'); } finally { $('backupBtn').disabled = false; }
};

/* Indian-format amount in words */
function amountInWords(n) {
  n = Math.round(n); if (n === 0) return 'Zero';
  const a = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
  const b = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
  const two = x => x < 20 ? a[x] : b[Math.floor(x / 10)] + (x % 10 ? ' ' + a[x % 10] : '');
  const three = x => (x >= 100 ? a[Math.floor(x / 100)] + ' Hundred' + (x % 100 ? ' ' : '') : '') + (x % 100 ? two(x % 100) : '');
  const parts = []; const cr = Math.floor(n / 1e7), lk = Math.floor(n / 1e5) % 100, th = Math.floor(n / 1e3) % 100, rest = n % 1000;
  if (cr) parts.push(three(cr) + ' Crore'); if (lk) parts.push(two(lk) + ' Lakh'); if (th) parts.push(two(th) + ' Thousand'); if (rest) parts.push(three(rest));
  return parts.join(' ');
}

/* Printable documents */
const PRINT_CSS = `body{font-family:Arial,Helvetica,sans-serif;color:#1d2733;margin:24px}h1{font-size:18px;margin:0;color:#1f3a5f;letter-spacing:.5px}.sub{font-size:11px;color:#555}
.head{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:3px solid #c9a227;padding-bottom:8px;margin-bottom:12px}.title{font-size:15px;font-weight:700;color:#1f3a5f;margin:10px 0 2px}
table{border-collapse:collapse;width:100%;font-size:10.5px}th{background:#1f3a5f;color:#fff;padding:5px 4px;text-align:right;font-weight:600}th:first-child,td:first-child{text-align:left}
td{border-bottom:1px solid #d9dee5;padding:4px;text-align:right;white-space:nowrap}tfoot td{font-weight:700;border-top:2px solid #1f3a5f;background:#eef2f7}.meta{font-size:11px;margin:4px 0 10px}
.note{font-size:9.5px;color:#444;margin-top:10px;line-height:1.45}.sign{display:flex;justify-content:space-between;margin-top:46px;font-size:11px}.sign div{width:30%;border-top:1px solid #333;padding-top:4px;text-align:center}
.prov{color:#a12a1f;font-weight:700}.pdfhint{font-family:Arial,sans-serif;font-size:13px;background:#fff8e1;border:1px solid #e0c36a;border-radius:8px;padding:10px 14px;margin:10px auto 14px;max-width:780px;line-height:1.5;color:#3d3420}.pdfhint button{margin-left:8px;padding:5px 12px;font-size:13px;cursor:pointer}@media print{.pdfhint{display:none!important}}.slip{page-break-after:always;max-width:720px;margin:0 auto 30px}.slip:last-child{page-break-after:auto}.grid2{display:flex;gap:14px}.grid2>div{flex:1}
.letter{max-width:700px;margin:0 auto;font-family:Georgia,'Times New Roman',serif;font-size:12.5px;line-height:1.55;color:#111}.letter p{margin:0 0 9px}.letter ol{padding-left:20px}.letter ol li{margin-bottom:7px}.letter .acc{border-top:1px dashed #888;margin-top:26px;padding-top:10px}.letter .refline{display:flex;justify-content:space-between;font-size:12px;margin:6px 0 14px}.annual td,.annual th{font-size:10px}.kv td{text-align:left}.kv td:last-child{text-align:right}.net{font-size:14px;font-weight:700;background:#eef2f7;padding:8px;margin-top:10px;border-left:4px solid #c9a227}
@media print{body{margin:10mm}button{display:none}}@page{size:A4 landscape;margin:10mm}`;
function firmHead(title, right) {
  return `<div class="head"><div style="display:flex;align-items:center;gap:10px"><img src="${new URL('ca-logo.png', location.href).href}" alt="" style="height:40px"><div><h1>ANAND BEHL VERMA &amp; CO.</h1><div class="sub">Chartered Accountants<br>G-346, Nehru Colony, Dehradun, Uttarakhand, India 248001<br>anandbehlverma.in</div></div></div><div class="sub" style="text-align:right">${right || ''}</div></div><div class="title">${title}</div>`;
}
function rulesNote(st) {
  const s = st || (pay.result && pay.result.settings) || pay.settings || {}, late = { report_only: 'reported only (no deduction)', every_n: `every ${s.late_every_n} late days = ½ day's pay deducted`, per_minute: 'deducted per minute (per-day rate ÷ 390 net minutes)' }[s.late_treatment] || '';
  return `Basis: per-day rate = monthly gross ÷ ${s.per_day_basis === 'actual' ? 'actual working days' : s.per_day_basis}; paid leave ${s.paid_leave_per_month || 0} day(s)/month; half day = 0.5 day; unapproved absence = ${s.absent_multiplier || 1} day's pay; late-coming (after 10:00${s.grace_minutes ? ' + ' + s.grace_minutes + ' min grace' : ''}) ${late}; approved Sunday overtime paid at ${s.sunday_ot_multiplier}× per-day rate; official duty is paid only when the employee checks in (no check-in = absent); paid holidays are paid. Working days = Monday–Saturday less paid holidays. Attendance source: ABV attendance portal (GPS check-in/out, approved leave and admin markings).`;
}
function openPrint(html, title, portraitPage) {
  const w = window.open('', '_blank'); if (!w) { alert('Please allow pop-ups for this site to print.'); return; }
  w.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>${portraitPage ? portrait(PRINT_CSS) : PRINT_CSS}</style></head><body><div class="pdfhint"><b>To save as PDF:</b> in the print window set <b>Destination</b> to <b>“Save as PDF”</b> — not “Microsoft Print to PDF”, which saves the pages as pictures (text cannot be selected, file is large). Turn off <b>Headers and footers</b> under More settings. <button onclick="print()">Print / Save as PDF</button></div>${html}</body></html>`);
  w.document.close(); w.focus();
  const go = () => setTimeout(() => w.print(), 300);
  const imgs = [...w.document.images].filter(i => !i.complete);
  if (!imgs.length) go(); else { let n = imgs.length; const done = () => { if (--n === 0) go(); }; imgs.forEach(i => { i.onload = i.onerror = done; }); setTimeout(() => { if (n > 0) { n = 0; go(); } }, 4000); }
}
function needResult() { if (!pay.result) { msg('salMsg', 'Click Calculate first.', 'warn'); return false; } return true; }
$('salPrint').onclick = () => {
  if (!needResult()) return; const R = pay.result, m = R.start.slice(0, 7);
  const body = R.rows.map((r, i) => `<tr><td>${i + 1}. ${esc(r.employee.full_name)}<br><span style="color:#666">${esc(r.employee.designation || '')}</span></td><td>${inr(r.gross)}</td><td>${inr(r.perDay, 2)}</td><td>${r.workingDays}</td><td>${r.present}${r.future ? '+' + r.future + '*' : ''}</td><td>${r.duty}</td><td>${r.half}</td><td>${r.leave}</td><td>${r.absent}</td><td>${r.holidays}</td><td>${r.lateDays}</td><td>${minsText(r.lateMinutesTotal)}</td><td>${r.otDays}</td><td>${r.lopDays}</td><td>${inr(r.lossOfPay + r.lateDeduction)}</td><td>${inr(r.otPay + r.additions + r.allowances)}</td><td>${inr(r.grossEarned)}</td><td>${inr(r.totalDeductions)}</td><td><b>${inr(r.net)}</b></td><td style="text-align:left">${esc(r.salary.payment_mode || '')}</td></tr>`).join('');
  const T = R.totals;
  const html = firmHead(`Salary Register — ${monthLabel(m)}`, `Prepared on ${new Date().toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })}<br>Pay date: ${payDateFor(m)}`) +
    `<div class="meta">Working days in month: <b>${R.monthWorkingDays}</b> · Employees: <b>${R.rows.length}</b> · Status: ${R.provisional ? '<span class="prov">PROVISIONAL (month not ended — * remaining days assumed worked)</span>' : '<b>FINAL</b>'}</div>
    <table><thead><tr><th>Employee</th><th>Gross</th><th>Per day</th><th>Work days</th><th>Present</th><th>Official duty</th><th>Half days</th><th>Leave</th><th>Absent</th><th>Holidays</th><th>Late days</th><th>Total late time</th><th>Sun OT</th><th>LOP days</th><th>LOP / late ded.</th><th>OT &amp; additions</th><th>Earned</th><th>Deductions</th><th>Net payable</th><th>Mode</th></tr></thead>
    <tbody>${body}</tbody><tfoot><tr><td>TOTAL</td><td>${inr(T.gross)}</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td>${minsText(T.lateMinutesTotal)}</td><td></td><td></td><td>${inr(T.lossOfPay + T.lateDeduction)}</td><td>${inr(T.otPay + T.additions + T.allowances)}</td><td>${inr(T.grossEarned)}</td><td>${inr(T.totalDeductions)}</td><td>${inr(T.net)}</td><td></td></tr></tfoot></table>
    <div class="meta" style="margin-top:8px">Total net salary payable for ${monthLabel(m)}: <b>${inr(T.net)}</b> (Rupees ${amountInWords(T.net)} only)</div>
    <div class="note">${rulesNote()}</div>
    <div class="sign"><div>Prepared by</div><div>Checked by</div><div>Approved by<br>FCA Abhishek Verma, Managing Partner</div></div>`;
  openPrint(html, `ABV Salary Register ${monthLabel(m)}`);
};
/* One payslip (used by the Salary tab, the annual pack and the employee's "My documents") */
function slipHtml(r, m, o = {}) {
  const st = o.settings || (pay.result && pay.result.settings) || pay.settings || {}, prov = !!o.provisional;
  const kv = rows => `<table class="kv">${rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('')}</table>`;
  return `<div class="slip">${firmHead(`Payslip — ${monthLabel(m)}`, `Pay date: ${payDateFor(m, st)}${prov ? '<br><span class="prov">PROVISIONAL</span>' : ''}${o.lockedAt ? '<br>Paid · locked ' + istStamp(o.lockedAt) : ''}`)}
    ${kv([['Employee', `<b>${esc(r.employee.full_name)}</b>`], ['Designation', esc(r.employee.designation || '—')], ['Employee ID', esc(r.employee.employee_code || '—')], ['Project', esc(r.projectName || projectName(r.employee.project_id))], ['Payment mode', esc(r.salary?.payment_mode || '—')], ...(r.leftOn ? [['Last working day', dateFmt(r.leftOn) + (r.postLeaveDays ? ` (${r.postLeaveDays} later day(s) unpaid)` : '')]] : [])])}
    <div class="grid2" style="margin-top:10px"><div><div class="title" style="font-size:12px">Attendance</div>${kv([['Working days', r.workingDays], ['Present', r.present + (r.future ? ` (+${r.future} to come)` : '')], ['Official duty', r.duty], ['Paid holidays', r.holidays], ['Half days', r.half], ['Leave', r.leave], ['Absent', r.absent + (r.dutyNoCheckin ? ` (incl. ${r.dutyNoCheckin} official-duty day(s) without check-in)` : '')], ['Late days', r.lateDays], ['Total late time', minsText(r.lateMinutesTotal)], ['Sunday overtime days', r.otDays], ['Loss-of-pay days', r.lopDays]])}</div>
    <div><div class="title" style="font-size:12px">Earnings</div>${kv([['Monthly gross salary', inr(r.gross, 2)], ['Allowances', inr(r.allowances, 2)], ['Sunday overtime pay', inr(r.otPay, 2)], ['Other additions', inr(r.additions, 2)], ['Less: loss of pay', '−' + inr(r.lossOfPay, 2)], ['Less: late-coming deduction', '−' + inr(r.lateDeduction, 2)], ['<b>Gross earned</b>', '<b>' + inr(r.grossEarned, 2) + '</b>']])}
    <div class="title" style="font-size:12px">Deductions</div>${kv([['PF', inr(r.pf, 2)], ['ESI', inr(r.esi, 2)], ['TDS', inr(r.tds, 2)], ['Advance recovery', inr(r.advance, 2)], ['Other deductions', inr(r.otherDed, 2)], ['<b>Total deductions</b>', '<b>' + inr(r.totalDeductions, 2) + '</b>']])}</div></div>
    <div class="net">Net pay: ${inr(r.net)} &nbsp;·&nbsp; Rupees ${amountInWords(r.net)} only</div>${r.adjustmentNote ? `<div class="note">Note: ${esc(r.adjustmentNote)}</div>` : ''}${r.grossEarned - r.totalDeductions < 0 ? `<div class="note prov">Deductions exceed earnings by ${inr(r.totalDeductions - r.grossEarned, 2)}; the balance is to be recovered later.</div>` : ''}
    <div class="note">Per-day rate ${inr(r.perDay, 2)}. ${rulesNote(st)}</div><div class="note" style="text-align:center;font-style:italic">This is a computer-generated payslip and does not require a signature.</div></div>`;
}
const portrait = html => html.replace(/size:A4 landscape/, 'size:A4 portrait');
$('salSlips').onclick = () => {
  if (!needResult()) return; const R = pay.result, m = R.start.slice(0, 7);
  const html = R.rows.map(r => slipHtml(r, m, { settings: R.settings, provisional: R.provisional, lockedAt: pay.lockedView?.locked_at })).join('');
  openPrint(html, `ABV Payslips ${monthLabel(m)}`, true);
};
$('salCsv').onclick = () => {
  if (!needResult()) return; const R = pay.result, m = R.start.slice(0, 7);
  csvDownload([[`Salary register — ${monthLabel(m)} — ${R.provisional ? 'PROVISIONAL' : 'FINAL'}`], ['Employee', 'Designation', 'Employee ID', 'Monthly gross', 'Per-day rate', 'Working days', 'Present', 'Days still to come', 'Official duty', 'Half days', 'Leave', 'Absent', 'Paid holidays', 'Late days', 'Total late minutes', 'Sunday OT days', 'Loss-of-pay days', 'Loss of pay (₹)', 'Late deduction (₹)', 'Allowances (₹)', 'Sunday OT pay (₹)', 'Other additions (₹)', 'Gross earned (₹)', 'PF (₹)', 'ESI (₹)', 'TDS (₹)', 'Advance recovery (₹)', 'Other deductions (₹)', 'Total deductions (₹)', 'Net payable (₹)', 'Payment mode', 'Note'],
    ...R.rows.map(r => [r.employee.full_name, r.employee.designation, r.employee.employee_code, r.gross, r.perDay, r.workingDays, r.present, r.future, r.duty, r.half, r.leave, r.absent, r.holidays, r.lateDays, r.lateMinutesTotal, r.otDays, r.lopDays, r.lossOfPay, r.lateDeduction, r.allowances, r.otPay, r.additions, r.grossEarned, r.pf, r.esi, r.tds, r.advance, r.otherDed, r.totalDeductions, r.net, r.salary.payment_mode, r.adjustmentNote]),
    ['TOTAL', '', '', R.totals.gross, '', '', '', '', '', '', '', '', '', '', R.totals.lateMinutesTotal, '', '', R.totals.lossOfPay, R.totals.lateDeduction, R.totals.allowances, R.totals.otPay, R.totals.additions, R.totals.grossEarned, '', '', '', '', '', R.totals.totalDeductions, R.totals.net]],
    `ABV_Salary_${m}.csv`);
};

/* ---------------- Tabs & start ---------------- */
document.querySelectorAll('.tabs button[data-tab]').forEach(b => b.onclick = () => { const parent = b.closest('section'); parent.querySelectorAll('.tabs button[data-tab]').forEach(x => x.classList.toggle('active', x === b)); parent.querySelectorAll('.tabPanel').forEach(x => x.classList.toggle('hidden', x.id !== b.dataset.tab)); });
if ('serviceWorker' in navigator) window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js').catch(() => { }));
init();
$('monthPick').onchange = () => { $('monthFrom').value = $('monthPick').value ? $('monthPick').value + '-01' : ''; };
