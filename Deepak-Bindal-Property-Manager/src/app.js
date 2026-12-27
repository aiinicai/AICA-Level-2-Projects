import { STR } from './i18n.js';
import * as X from './logic.js';

/* ---------- state ---------- */
const COLLS = ['properties', 'units', 'tenants', 'leases', 'payments', 'inquiries', 'expenses'];
const CLEAR_ORDER = ['payments', 'leases', 'inquiries', 'expenses', 'tenants', 'units', 'properties'];
const DEFAULTS = { currency: 'SAR', alertDays: 60, owner: '' };
const ROUTES = ['overview', 'units', 'agreements', 'rent', 'inquiries', 'expenses'];
const UNIT_TYPES = ['apartment', 'studio', 'shop', 'office', 'warehouse', 'other'];
const METHODS = ['cash', 'transfer', 'cheque', 'card', 'other', 'waiver'];
const SOURCES = ['phone', 'walkin', 'whatsapp', 'referral', 'listing', 'signboard', 'other'];
const INQ = ['new', 'contacted', 'viewing', 'converted', 'lost'];
const CATS = ['maintenance', 'utilities', 'cleaning', 'security', 'insurance', 'fees', 'management', 'other'];

const S = { properties: [], units: [], tenants: [], leases: [], payments: [], inquiries: [], expenses: [], settings: { ...DEFAULTS } };
const V = { uProp: '', uStatus: 'all', q: '', agTab: 'agreements', agFilter: 'current', rentTab: 'roll', month: '', inqFilter: 'open', xProp: '', xYear: '', attAll: false };
const ui = { form: null, exportable: null, route: 'overview', barKey: '' };
let D = null, db = null, dl = null, memory = false, ready = false, slow = false, lang = 'en', pendingForm = null, clearing = null;
const got = new Set(), fresh = new Set();
let waiters = [];

try { const l = localStorage.getItem('pm.lang'); if (l === 'ar' || l === 'en') lang = l; } catch { /* no storage */ }

/* ---------- small helpers ---------- */
const $ = (s, r = document) => r.querySelector(s);
function add(e, kids) { for (const k of kids.flat(Infinity)) { if (k == null || k === false || k === '') continue; e.append(k.nodeType ? k : document.createTextNode(String(k))); } return e; }
function h(tag, a, ...kids) {
  const e = document.createElement(tag);
  if (a) for (const [k, v] of Object.entries(a)) {
    if (v == null || v === false || k === 'value') continue;
    if (k === 'class') e.className = v;
    else if (k === 'style') e.style.cssText = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? '' : v);
  }
  add(e, kids);
  if (a && a.value != null) e.value = a.value;
  return e;
}
function sv(tag, a, ...kids) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  if (a) for (const [k, v] of Object.entries(a)) if (v != null) e.setAttribute(k, v);
  return add(e, kids);
}
function t(k, ...a) {
  let s = (STR[lang] && STR[lang][k]) ?? STR.en[k] ?? k;
  a.forEach((v, i) => { s = s.split('{' + i + '}').join(v); });
  return s;
}
const nf = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const amt = n => nf.format(Math.round(X.num(n) * 100) / 100);
const money = n => { const c = S.settings.currency || ''; return lang === 'ar' ? `${amt(n)} ${c}`.trim() : `${c} ${amt(n)}`.trim(); };
const pct = (a, b) => b ? Math.round(a / b * 100) + '%' : '—';
const dfmt = (o, l = lang) => new Intl.DateTimeFormat(l === 'ar' ? 'ar-u-nu-latn-ca-gregory' : 'en-GB', { timeZone: 'UTC', ...o });
const fmtDate = (iso, l) => iso ? dfmt({ day: 'numeric', month: 'short', year: 'numeric' }, l).format(new Date(iso + 'T00:00:00Z')) : '—';
const fmtMonth = ym => dfmt({ month: 'long', year: 'numeric' }).format(new Date(ym + '-01T00:00:00Z'));
const fmtMon = ym => dfmt({ month: 'short' }).format(new Date(ym + '-01T00:00:00Z'));
const keep = o => { if (!o) return {}; const { id, ...r } = o; return r; };
const clean = o => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== '' && v !== false));
const sampleOf = (...xs) => xs.some(x => x && x.sample) || undefined;
const byUnit = (a, b) => (X.num(a.floor) - X.num(b.floor)) || String(a.number).localeCompare(String(b.number), undefined, { numeric: true });
const byName = (a, b) => String(a.name || '').localeCompare(String(b.name || ''));
const floorShort = f => { f = X.num(f); return f === 0 ? t('gShort') : f < 0 ? 'B' + (-f) : String(f); };
const floorName = f => { f = X.num(f); return f === 0 ? t('ground') : f < 0 ? t('basementN', -f) : t('floorN', f); };
const tenantName = id => (D.tenant.get(id) || {}).name || t('unknown');
const unitPlace = u => { const p = u && D.prop.get(u.propertyId); return (p ? p.name : '—') + ' · ' + (u ? u.number : '—'); };
const placeOf = l => unitPlace(D.unit.get(l.unitId));
const opts = (keys, prefix) => keys.map(k => [k, t(prefix + k)]);
const pill = (tone, text) => h('span', { class: 'pill ' + tone }, text);
const btn = (label, on, cls = '') => h('button', { type: 'button', class: 'btn ' + cls, onclick: on }, label);
const link = (label, on) => h('button', { type: 'button', class: 'link', onclick: on }, label);
const fact = (label, value) => h('div', { class: 'fact' }, label, h('b', null, value));
const stat = (label, value) => h('div', { class: 'cstat' }, h('b', null, value), label);
const tile = (label, value, sub, tone) => h('div', { class: 'tile' + (tone ? ' ' + tone : '') }, h('span', { class: 'tl' }, label), h('strong', { class: 'tv' }, value), sub && h('span', { class: 'ts' }, sub));
function chips(options, current, onPick) {
  return h('div', { class: 'chips', role: 'group' }, options.map(([v, l, n]) =>
    h('button', { type: 'button', class: 'chip' + (v === current ? ' on' : ''), 'aria-pressed': String(v === current), onclick: () => onPick(v) }, l, n != null && h('span', { class: 'n' }, n))));
}
function table(cols, rows, foot) {
  return h('div', { class: 'tw' }, h('table', null,
    h('thead', null, h('tr', null, cols.map(c => h('th', { class: c.num ? 'num' : null, scope: 'col' }, c.h)))),
    h('tbody', null, rows.map(r => h('tr', null, cols.map(c =>
      h('td', { class: [c.num && 'num', c.wrap && 'wrap', c.tone && c.tone(r)].filter(Boolean).join(' ') || null }, c.cell ? c.cell(r) : c.v(r)))))),
    foot && h('tfoot', null, foot)));
}
function toCSV(cols, rows) {
  const q = v => { let s = String(v ?? ''); if (typeof v !== 'number' && /^[=+\-@]/.test(s)) s = "'" + s; return '"' + s.replace(/"/g, '""') + '"'; };
  const cs = cols.filter(c => c.v || c.raw);
  return '\ufeff' + [cs.map(c => q(c.h)).join(','), ...rows.map(r => cs.map(c => q(c.raw ? c.raw(r) : c.v(r))).join(','))].join('\r\n');
}
function toast(text, tone) {
  const el = h('div', { class: 'toast' + (tone ? ' ' + tone : '') }, text);
  $('#toast').append(el); setTimeout(() => el.remove(), tone ? 6000 : 3200);
}
const balText = b => b > 0.005 ? t('owes', money(b)) : b < -0.005 ? t('inAdvance', money(-b)) : t('settled');
const balTone = b => b > 0.005 ? 'crit' : b < -0.005 ? 'good' : null;
function statusPill(l) {
  const st = D.L.get(l.id).status, end = l.endedOn || l.end;
  if (st === 'active') return pill('good', t('ls_active'));
  if (st === 'expiring') return pill('warn', t('endsInDays', X.diffDays(D.today, end)));
  if (st === 'expired') return pill('crit', t('ls_expired'));
  if (st === 'upcoming') return pill('info', t('startsOn', fmtDate(l.start)));
  return pill('', t('ls_ended'));
}

/* ---------- storage ---------- */
function errText(e) {
  const c = e && e.code;
  if (c === 'invalid_argument') return t('errReadOnly');
  if (c === 'quota_exceeded') return t('errFull');
  return t('errSave');
}
async function put(coll, id, data) {
  data = clean(data);
  if (db) { const ref = id ? db.collection(coll).doc(id) : db.collection(coll).doc(); await ref.set(data); return ref.id; }
  id = id || 'm' + Math.random().toString(36).slice(2, 10);
  const i = S[coll].findIndex(x => x.id === id);
  if (i >= 0) S[coll][i] = { id, ...data }; else S[coll].push({ id, ...data });
  onData(); return id;
}
async function del(coll, id) {
  if (db) await db.collection(coll).doc(id).delete();
  else { S[coll] = S[coll].filter(x => x.id !== id); onData(); }
}
async function saveSettings(patch) {
  const next = clean({ ...S.settings, ...patch });
  if (db) await db.doc('settings/main').set(next);
  else { S.settings = { ...DEFAULTS, ...next }; onData(); }
}
const nextRender = () => new Promise(res => { waiters.push(res); setTimeout(res, 1500); });

/* ---------- dialogs ---------- */
function openDialog(title, cls = '') {
  const dlg = h('dialog', { class: 'dlg ' + cls });
  const body = h('div', { class: 'dbody' });
  dlg.append(h('header', null, h('h2', null, title), h('button', { type: 'button', class: 'x', 'aria-label': t('close'), onclick: () => dlg.close() }, '×')), body);
  dlg.addEventListener('close', () => { dlg.remove(); if (ui.form && ui.form.dlg === dlg) ui.form = null; });
  $('#modal-root').append(dlg); dlg.showModal();
  return { dlg, body: { append: (...kids) => add(body, kids) }, close: () => dlg.close() };
}
function confirmBox(text, okLabel) {
  return new Promise(res => {
    const d = openDialog(t('pleaseConfirm'), 'small'); let ans = false;
    d.dlg.addEventListener('close', () => res(ans));
    d.body.append(h('p', null, text), h('div', { class: 'factions' }, h('span', { class: 'grow' }), btn(t('cancel'), d.close), btn(okLabel, () => { ans = true; d.close(); }, 'danger')));
  });
}
function form(kind, id, title, fields, values, onSave, o = {}) {
  const d = openDialog(title);
  const err = h('p', { class: 'ferr', role: 'alert', hidden: true });
  const inputs = {}, grid = h('div', { class: 'fgrid' });
  const optEl = ([v, l]) => h('option', { value: v }, l);
  for (const f of fields) {
    if (!f) continue;
    if (f.type === 'note') { grid.append(h('p', { class: 'fnote' }, f.text)); continue; }
    const fid = `f-${kind}-${f.id}`, v = values[f.id] ?? f.def ?? '';
    let el;
    if (f.type === 'select') el = h('select', { id: fid }, f.options.map(x => x.group ? h('optgroup', { label: x.group }, x.items.map(optEl)) : optEl(x)));
    else if (f.type === 'textarea') el = h('textarea', { id: fid, rows: 3 });
    else el = h('input', { id: fid, type: f.type || 'text', step: f.type === 'number' ? 'any' : null, inputmode: f.type === 'number' ? 'decimal' : null, placeholder: f.ph, autocomplete: 'off' });
    el.value = v;
    if (f.onChange) el.addEventListener('change', () => f.onChange(el.value, inputs));
    inputs[f.id] = el;
    grid.append(h('div', { class: 'field' + (f.full ? ' full' : ''), id: fid + '-wrap' },
      h('label', { for: fid }, f.label, f.required && h('span', { class: 'req', 'aria-hidden': 'true' }, ' *')), el, f.hint && h('small', null, f.hint)));
  }
  const fail = msg => { err.textContent = msg; err.hidden = false; };
  const saveBtn = h('button', { type: 'submit', class: 'btn primary' }, o.saveLabel || t('save'));
  const delBtn = o.onDelete && btn(t('delete'), async () => {
    if (!(await confirmBox(o.deleteText || t('confirmDelete'), t('delete')))) return;
    try { const msg = await o.onDelete(); if (msg) return fail(msg); d.close(); toast(t('deleted')); } catch (e) { fail(errText(e)); }
  }, 'danger');
  const fm = h('form', { novalidate: true, onsubmit: async e => {
    e.preventDefault(); err.hidden = true;
    const vals = {};
    for (const f of fields) {
      if (!f || f.type === 'note') continue;
      const raw = inputs[f.id].value.trim();
      const hidden = $(`#f-${kind}-${f.id}-wrap`, grid).hidden;
      if (f.required && !hidden && raw === '') { inputs[f.id].focus(); return fail(t('errRequired', f.label)); }
      vals[f.id] = f.type === 'number' ? (raw === '' ? null : Number(raw)) : raw;
      if (f.type === 'number' && raw !== '' && !Number.isFinite(vals[f.id])) { inputs[f.id].focus(); return fail(t('errNumber', f.label)); }
    }
    saveBtn.disabled = true;
    try { const msg = await onSave(vals); if (typeof msg === 'string') { saveBtn.disabled = false; return fail(msg); } d.close(); if (!o.quiet) toast(t('saved')); if (typeof msg === 'function') msg(); }
    catch (e2) { saveBtn.disabled = false; fail(errText(e2)); }
  } }, grid, err, h('div', { class: 'factions' }, delBtn, h('span', { class: 'grow' }), btn(t('cancel'), d.close), saveBtn));
  d.body.append(fm);
  if (o.extra) d.body.append(o.extra(d));
  ui.form = { kind, id: id || null, preset: o.preset || null, inputs, dlg: d.dlg };
  if (o.after) o.after(inputs, grid);
  return d;
}

/* ---------- forms ---------- */
const propOptions = any => [...(any ? [['', any]] : []), ...[...S.properties].sort(byName).map(p => [p.id, p.name])];

function fProperty(id) {
  const p = id ? D.prop.get(id) : null;
  form('property', id, p ? t('editProperty') : t('addProperty'), [
    { id: 'name', label: t('propName'), required: true, full: true },
    { id: 'address', label: t('address'), full: true },
    { id: 'type', label: t('propType'), type: 'select', options: opts(['residential', 'commercial', 'mixed'], 'pt_') },
    { id: 'notes', label: t('notes'), type: 'textarea', full: true },
  ], p || { type: 'residential' }, async v => { await put('properties', id, { ...keep(p), ...v }); }, {
    onDelete: p && (async () => { if (S.units.some(u => u.propertyId === id)) return t('errPropHasUnits'); await del('properties', id); }),
  });
}
function fUnit(id, preset) {
  const u = id ? D.unit.get(id) : null;
  if (!S.properties.length) return fProperty();
  form('unit', id, u ? t('editUnit') : t('addUnit'), [
    { id: 'propertyId', label: t('property'), type: 'select', options: propOptions(), required: true },
    { id: 'number', label: t('unitNo'), required: true, ph: '101' },
    { id: 'floor', label: t('floor'), type: 'number', required: true, hint: t('floorHint') },
    { id: 'type', label: t('unitType'), type: 'select', options: opts(UNIT_TYPES, 'ut_') },
    { id: 'beds', label: t('bedrooms'), type: 'number' },
    { id: 'area', label: t('areaM2'), type: 'number' },
    { id: 'askingRent', label: t('askingRent'), type: 'number', hint: t('perMonth') },
    { id: 'notes', label: t('notes'), type: 'textarea', full: true },
  ], u || { propertyId: (preset && preset.propertyId) || S.properties[0].id, type: 'apartment', floor: 1 }, async v => {
    if (S.units.some(x => x.id !== id && x.propertyId === v.propertyId && String(x.number).toLowerCase() === v.number.toLowerCase())) return t('errUnitExists', v.number);
    await put('units', id, { ...keep(u), ...v, sample: sampleOf(D.prop.get(v.propertyId)) });
  }, { preset, onDelete: u && (async () => { if (S.leases.some(l => l.unitId === id)) return t('errUnitHasLeases'); await del('units', id); }) });
}
function fBulk(_, preset) {
  if (!S.properties.length) return fProperty();
  form('bulk', null, t('addManyUnits'), [
    { type: 'note', text: t('bulkNote') },
    { id: 'propertyId', label: t('property'), type: 'select', options: propOptions(), required: true, full: true },
    { id: 'from', label: t('floorFrom'), type: 'number', required: true, hint: t('floorHint') },
    { id: 'to', label: t('floorTo'), type: 'number', required: true },
    { id: 'per', label: t('unitsPerFloor'), type: 'number', required: true },
    { id: 'type', label: t('unitType'), type: 'select', options: opts(UNIT_TYPES, 'ut_') },
    { id: 'askingRent', label: t('askingRent'), type: 'number', hint: t('perMonth') },
  ], { propertyId: (preset && preset.propertyId) || S.properties[0].id, from: 1, to: 4, per: 4, type: 'apartment' }, async v => {
    const a = Math.round(Math.min(v.from, v.to)), b = Math.round(Math.max(v.from, v.to)), per = Math.round(v.per);
    if (per < 1 || per > 60 || (b - a + 1) * per > 300) return t('errBulkSize');
    const have = new Set(S.units.filter(x => x.propertyId === v.propertyId).map(x => String(x.number).toLowerCase()));
    const sample = sampleOf(D.prop.get(v.propertyId)); let n = 0;
    for (let f = a; f <= b; f++) for (let i = 1; i <= per; i++) {
      const number = (f === 0 ? 'G' : f < 0 ? 'B' + (-f) : String(f)) + X.pad(i);
      if (have.has(number.toLowerCase())) continue;
      await put('units', null, { propertyId: v.propertyId, floor: f, number, type: v.type, askingRent: v.askingRent, sample }); n++;
    }
    return () => toast(t('unitsAdded', n));
  }, { preset, saveLabel: t('createUnits'), quiet: true });
}
function fTenant(id) {
  const x = id ? D.tenant.get(id) : null;
  form('tenant', id, x ? t('editTenant') : t('addTenant'), [
    { id: 'name', label: t('tenantName'), required: true, full: true },
    { id: 'phone', label: t('phone'), type: 'tel' },
    { id: 'email', label: t('email'), type: 'email' },
    { id: 'idNo', label: t('idNo') },
    { id: 'notes', label: t('notes'), type: 'textarea', full: true },
  ], x || {}, async v => { await put('tenants', id, { ...keep(x), ...v }); }, {
    onDelete: x && (async () => { if (S.leases.some(l => l.tenantId === id)) return t('errTenantHasLeases'); await del('tenants', id); }),
  });
}
function unitOptions() {
  return [['', t('choose')], ...[...S.properties].sort(byName).map(p => ({ group: p.name, items: S.units.filter(u => u.propertyId === p.id).sort(byUnit)
    .map(u => [u.id, `${u.number} · ${t('ut_' + (u.type || 'other'))}${D.liveBy.get(u.id) ? ' — ' + t('occupied') : ''}`]) }))];
}
const nextAg = () => 'AG-' + D.today.slice(0, 4) + '-' + X.pad(X.nextNumber(S.leases, 'agreementNo'), 3);
function fLease(id, preset) {
  const l = id ? D.lease.get(id) : null, pr = preset || {};
  const ren = pr.renewOf ? D.lease.get(pr.renewOf) : null;
  if (!S.units.length) return toast(t('errNoUnits'), 'crit');
  let init;
  if (l) init = { ...l };
  else if (ren) { const s = X.addDays(ren.end, 1); init = { unitId: ren.unitId, tenantId: ren.tenantId, start: s, end: X.addDays(X.addMonths(s, 12), -1), rent: ren.rent, deposit: ren.deposit, agreementNo: nextAg() }; }
  else {
    const u = pr.unitId && D.unit.get(pr.unitId);
    init = { unitId: pr.unitId || '', tenantId: pr.tenantId || (pr.name ? '__new' : ''), newName: pr.name, newPhone: pr.phone, start: D.today, end: X.addDays(X.addMonths(D.today, 12), -1), rent: u ? u.askingRent : '', agreementNo: nextAg() };
  }
  const showNew = (v, inputs) => { for (const k of ['newName', 'newPhone']) inputs[k].closest('.field').hidden = v !== '__new'; };
  form('lease', id, l ? t('editAgreement') : ren ? t('renewAgreement') : t('newAgreement'), [
    ren && { type: 'note', text: t('renewNote', fmtDate(ren.end)) },
    { id: 'unitId', label: t('unit'), type: 'select', options: unitOptions(), required: true, full: true,
      onChange: (v, inputs) => { const u = D.unit.get(v); if (u && u.askingRent && !inputs.rent.value) inputs.rent.value = u.askingRent; } },
    { id: 'tenantId', label: t('tenant'), type: 'select', required: true, full: true, onChange: showNew,
      options: [['', t('choose')], ['__new', t('newTenantOpt')], ...[...S.tenants].sort(byName).map(x => [x.id, x.name + (x.phone ? ' · ' + x.phone : '')])] },
    { id: 'newName', label: t('tenantName'), required: true },
    { id: 'newPhone', label: t('phone'), type: 'tel' },
    { id: 'start', label: t('startDate'), type: 'date', required: true },
    { id: 'end', label: t('endDate'), type: 'date', required: true },
    { id: 'rent', label: t('monthlyRent'), type: 'number', required: true, hint: t('rentHint') },
    { id: 'deposit', label: t('deposit'), type: 'number' },
    { id: 'agreementNo', label: t('agreementNo') },
    l && { id: 'endedOn', label: t('movedOutOn'), type: 'date', hint: t('movedOutHint') },
    { id: 'notes', label: t('notes'), type: 'textarea', full: true },
  ], init, async v => {
    if (v.end < v.start) return t('errEndBeforeStart');
    if (!(v.rent > 0)) return t('errRent');
    if (v.endedOn && v.endedOn < v.start) return t('errEndBeforeStart');
    const doc = { ...keep(l), unitId: v.unitId, start: v.start, end: v.end, rent: v.rent, deposit: v.deposit, agreementNo: v.agreementNo, notes: v.notes, endedOn: v.endedOn || undefined };
    const others = S.leases.map(x => ren && x.id === ren.id ? { ...x, endedOn: x.endedOn || x.end } : x);
    const c = X.clash({ ...doc, id: id || '__new' }, others);
    if (c) return t('errClash', tenantName(c.tenantId), fmtDate(c.start), fmtDate(c.endedOn || c.end));
    const unit = D.unit.get(v.unitId);
    let tenantId = v.tenantId;
    if (tenantId === '__new') tenantId = await put('tenants', null, { name: v.newName, phone: v.newPhone, sample: sampleOf(unit) });
    doc.tenantId = tenantId; doc.sample = sampleOf(unit, l);
    await put('leases', id, doc);
    if (ren && !ren.endedOn) await put('leases', ren.id, { ...keep(ren), endedOn: ren.end });
    const q = pr.inquiryId && S.inquiries.find(x => x.id === pr.inquiryId);
    if (q) await put('inquiries', q.id, { ...keep(q), status: 'converted' });
  }, { preset, after: inputs => showNew(inputs.tenantId.value, inputs),
    deleteText: l && t('confirmDeleteLease', (D.paysBy.get(id) || []).length),
    onDelete: l && (async () => { for (const p of D.paysBy.get(id) || []) await del('payments', p.id); await del('leases', id); }) });
}
function fEnd(id) {
  const l = D.lease.get(id); if (!l) return;
  form('end', id, t('endAgreement'), [
    { type: 'note', text: t('endNote', tenantName(l.tenantId), placeOf(l)) },
    { id: 'endedOn', label: t('movedOutOn'), type: 'date', required: true },
  ], { endedOn: D.today }, async v => {
    if (v.endedOn < l.start) return t('errEndBeforeStart');
    await put('leases', id, { ...keep(l), endedOn: v.endedOn });
  }, { saveLabel: t('endAgreement') });
}
function fPayment(id, preset) {
  const p = id ? S.payments.find(x => x.id === id) : null, pr = preset || {};
  const pool = S.leases.filter(l => { const i = D.L.get(l.id); return i.status !== 'ended' || i.balance > 0.005 || (p && p.leaseId === l.id) || pr.leaseId === l.id; })
    .sort((a, b) => tenantName(a.tenantId).localeCompare(tenantName(b.tenantId)));
  if (!pool.length) return toast(t('errNoLeases'), 'crit');
  const suggest = lid => { const l = D.lease.get(lid); if (!l) return ''; const b = D.L.get(lid).balance; return b > 0.005 ? b : l.rent; };
  let touched = !!p;
  form('payment', id, p ? t('editPayment') : t('recordPayment'), [
    { id: 'leaseId', label: t('receivedFrom'), type: 'select', required: true, full: true,
      options: [['', t('choose')], ...pool.map(l => { const b = D.L.get(l.id).balance; return [l.id, `${tenantName(l.tenantId)} — ${placeOf(l)}${b > 0.005 ? ' (' + t('owes', money(b)) + ')' : ''}`]; })],
      onChange: (v, inputs) => { if (!touched) inputs.amount.value = suggest(v); } },
    { id: 'date', label: t('date'), type: 'date', required: true },
    { id: 'amount', label: t('amount'), type: 'number', required: true },
    { id: 'method', label: t('method'), type: 'select', options: opts(METHODS, 'm_') },
    { id: 'ref', label: t('reference'), ph: t('refPh') },
    { id: 'note', label: t('notes'), type: 'textarea', full: true },
  ], p || { leaseId: pr.leaseId || '', date: D.today, amount: pr.leaseId ? suggest(pr.leaseId) : '', method: 'cash' }, async v => {
    if (!(v.amount > 0)) return t('errAmount');
    const l = D.lease.get(v.leaseId);
    const receiptNo = (p && p.receiptNo) || 'R-' + X.pad(X.nextNumber(S.payments, 'receiptNo'), 4);
    const newId = await put('payments', id, { ...keep(p), ...v, receiptNo, sample: sampleOf(l, p) });
    if (!p) { await nextRender(); return () => receiptDialog(newId); }
  }, { preset, after: inputs => inputs.amount.addEventListener('input', () => { touched = true; }),
    onDelete: p && (async () => { await del('payments', id); }) });
}
function fInquiry(id, preset) {
  const q = id ? S.inquiries.find(x => x.id === id) : null, pr = preset || {};
  form('inquiry', id, q ? t('editInquiry') : t('logInquiry'), [
    { id: 'name', label: t('inqName'), required: true },
    { id: 'phone', label: t('phone'), type: 'tel' },
    { id: 'date', label: t('date'), type: 'date', required: true },
    { id: 'source', label: t('source'), type: 'select', options: opts(SOURCES, 'src_') },
    { id: 'propertyId', label: t('property'), type: 'select', options: propOptions(t('anyProperty')) },
    { id: 'unitType', label: t('unitType'), type: 'select', options: [['', t('anyType')], ...opts(UNIT_TYPES, 'ut_')] },
    { id: 'budget', label: t('budget'), type: 'number', hint: t('perMonth') },
    { id: 'moveIn', label: t('moveIn'), type: 'date' },
    { id: 'status', label: t('status'), type: 'select', options: opts(INQ, 'iq_') },
    { id: 'followUp', label: t('followUp'), type: 'date' },
    { id: 'notes', label: t('notes'), type: 'textarea', full: true },
  ], q || { date: D.today, status: 'new', source: 'phone', propertyId: pr.propertyId || '', unitType: pr.unitType || '' }, async v => {
    await put('inquiries', id, { ...keep(q), ...v, sample: q ? q.sample : undefined });
  }, { preset, onDelete: q && (async () => { await del('inquiries', id); }) });
}
function fExpense(id) {
  const x = id ? S.expenses.find(e => e.id === id) : null;
  if (!S.properties.length) return fProperty();
  form('expense', id, x ? t('editExpense') : t('addExpense'), [
    { id: 'date', label: t('date'), type: 'date', required: true },
    { id: 'propertyId', label: t('property'), type: 'select', options: propOptions(), required: true },
    { id: 'category', label: t('category'), type: 'select', options: opts(CATS, 'cat_') },
    { id: 'amount', label: t('amount'), type: 'number', required: true },
    { id: 'vendor', label: t('vendor'), full: true },
    { id: 'note', label: t('notes'), type: 'textarea', full: true },
  ], x || { date: D.today, propertyId: V.xProp || S.properties[0].id, category: 'maintenance' }, async v => {
    if (!(v.amount > 0)) return t('errAmount');
    await put('expenses', id, { ...keep(x), ...v, sample: sampleOf(D.prop.get(v.propertyId)) && (!x || x.sample) || undefined });
  }, { onDelete: x && (async () => { await del('expenses', id); }) });
}
function fSettings() {
  form('prefs', null, t('prefs'), [
    { id: 'owner', label: t('ownerName'), full: true, hint: t('ownerHint') },
    { id: 'currency', label: t('currency'), hint: t('currencyHint') },
    { id: 'alertDays', label: t('alertDays'), type: 'number', hint: t('alertHint') },
  ], S.settings, async v => {
    await saveSettings({ owner: v.owner, currency: v.currency.toUpperCase().slice(0, 6), alertDays: Math.min(365, Math.max(1, Math.round(v.alertDays || 60))) });
  }, { extra: d => h('div', { class: 'row wrap' },
    dl && btn(t('backup'), () => saveFile('property-manager-backup.json', JSON.stringify({ exported: D.today, ...S }, null, 1))),
    hasSample() && btn(t('clearSample'), () => { d.close(); clearSample(); }, 'danger')) });
}
const openers = { property: fProperty, unit: fUnit, bulk: fBulk, tenant: fTenant, lease: fLease, end: fEnd, payment: fPayment, inquiry: fInquiry, expense: fExpense, prefs: fSettings };

/* ---------- detail dialogs ---------- */
function unitDialog(uid) {
  const u = D.unit.get(uid); if (!u) return;
  const l = D.liveBy.get(uid), nx = D.nextBy.get(uid), d = openDialog(unitPlace(u));
  const go = fn => () => { d.close(); fn(); };
  const since = D.lastEnd.get(uid);
  d.body.append(h('div', { class: 'facts' },
    fact(t('floor'), floorName(u.floor)), fact(t('unitType'), t('ut_' + (u.type || 'other'))),
    u.area > 0 && fact(t('areaM2'), amt(u.area)), u.beds > 0 && u.type !== 'shop' && u.type !== 'office' && fact(t('bedrooms'), String(u.beds)),
    fact(t('askingRent'), u.askingRent ? money(u.askingRent) : '—')));
  if (l) {
    const i = D.L.get(l.id), tn = D.tenant.get(l.tenantId) || {};
    d.body.append(h('div', { class: 'facts' },
      fact(t('tenant'), tn.name || t('unknown')), fact(t('phone'), tn.phone || '—'), fact(t('monthlyRent'), money(l.rent)),
      fact(t('term'), fmtDate(l.start) + ' – ' + fmtDate(l.end)), fact(t('status'), statusPill(l)), fact(t('balance'), balText(i.balance))),
    h('div', { class: 'row wrap' }, btn(t('recordPayment'), go(() => fPayment(null, { leaseId: l.id })), 'primary'), btn(t('openAgreement'), go(() => leaseDialog(l.id))), btn(t('editUnit'), go(() => fUnit(uid)))));
  } else {
    d.body.append(h('div', { class: 'facts' },
      fact(t('status'), nx ? pill('info', t('bookedFrom', fmtDate(nx.start))) : pill('warn', t('vacant'))),
      fact(t('vacantSince'), since ? `${fmtDate(since)} (${t('nDays', X.diffDays(since, D.today))})` : t('neverLet')),
      nx && fact(t('tenant'), tenantName(nx.tenantId))),
    h('div', { class: 'row wrap' }, !nx && btn(t('newAgreement'), go(() => fLease(null, { unitId: uid })), 'primary'), nx && btn(t('openAgreement'), go(() => leaseDialog(nx.id)), 'primary'),
      btn(t('logInquiry'), go(() => fInquiry(null, { propertyId: u.propertyId, unitType: u.type }))), btn(t('editUnit'), go(() => fUnit(uid)))));
  }
}
function leaseDialog(id) {
  const l = D.lease.get(id); if (!l) return;
  const i = D.L.get(id), tn = D.tenant.get(l.tenantId) || {}, live = X.isLive(i.status);
  const d = openDialog(`${tn.name || t('unknown')} · ${placeOf(l)}`, 'wide');
  const go = fn => () => { d.close(); fn(); };
  const rows = [];
  for (const c of i.periods) rows.push({ date: c.due, ord: 0, text: t('rentFor', fmtDate(c.due), fmtDate(c.to)), debit: c.amount });
  for (const p of D.paysBy.get(id) || []) rows.push({ date: p.date, ord: 1, text: p.method === 'waiver' ? t('m_waiver') : t('paymentBy', t('m_' + (p.method || 'other'))), credit: X.num(p.amount), pay: p });
  rows.sort((a, b) => a.date.localeCompare(b.date) || a.ord - b.ord);
  let run = 0; for (const r of rows) { run += (r.debit || 0) - (r.credit || 0); r.run = run; }
  d.body.append(
    h('div', { class: 'facts' }, fact(t('agreementNo'), l.agreementNo || '—'), fact(t('status'), statusPill(l)), fact(t('term'), fmtDate(l.start) + ' – ' + fmtDate(l.end)),
      l.endedOn && fact(t('movedOutOn'), fmtDate(l.endedOn)), fact(t('monthlyRent'), money(l.rent)), fact(t('deposit'), l.deposit ? money(l.deposit) : '—'),
      fact(t('phone'), tn.phone || '—'), fact(t('balance'), balText(i.balance))),
    l.notes && h('p', { class: 'muted' }, l.notes),
    h('div', { class: 'row wrap' }, btn(t('recordPayment'), go(() => fPayment(null, { leaseId: id })), 'primary'), live && btn(t('renew'), go(() => fLease(null, { renewOf: id }))),
      live && btn(t('endAgreement'), go(() => fEnd(id))), btn(t('edit'), go(() => fLease(id)))),
    h('h3', null, t('statement')),
    rows.length ? table([
      { h: t('date'), v: r => fmtDate(r.date) },
      { h: t('details'), cell: r => r.pay ? [r.text + ' · ', link(r.pay.receiptNo || t('receipt'), go(() => receiptDialog(r.pay.id)))] : r.text },
      { h: t('charged'), num: true, v: r => r.debit ? amt(r.debit) : '' },
      { h: t('paid'), num: true, v: r => r.credit ? amt(r.credit) : '' },
      { h: t('balance'), num: true, v: r => amt(r.run), tone: r => r.run > 0.005 ? 'crit' : null },
    ], rows) : h('p', { class: 'empty' }, t('noChargesYet')));
}
const bi = k => STR.en[k] + ' / ' + STR.ar[k];
function receiptInfo(p) {
  const l = D.lease.get(p.leaseId); if (!l) return null;
  const cov = X.paymentCoverage(l, D.paysBy.get(l.id) || [], p.id);
  let period = '—';
  if (cov.length > 3) period = `${fmtDate(cov[0].from)} – ${fmtDate(cov[cov.length - 1].to)}`;
  else if (cov.length) period = cov.map(c => `${fmtDate(c.from)} – ${fmtDate(c.to)}${c.full ? '' : ' (' + t('partPayment') + ')'}`).join('; ');
  const b = D.L.get(l.id).balance;
  return { owner: S.settings.owner || '', no: p.receiptNo || '', rows: [
    [bi('date'), fmtDate(p.date)], [bi('receivedFrom'), tenantName(l.tenantId)], [bi('unit'), placeOf(l)], [bi('agreementNo'), l.agreementNo || '—'],
    [bi('rentPeriod'), period], [bi('method'), STR.en['m_' + (p.method || 'other')] + ' / ' + STR.ar['m_' + (p.method || 'other')] + (p.ref ? ' · ' + p.ref : '')],
    [bi('balanceToday'), balText(b)],
  ], amount: money(p.amount) };
}
function receiptDialog(pid) {
  const p = S.payments.find(x => x.id === pid), r = p && receiptInfo(p); if (!r) return;
  const d = openDialog(t('receipt') + ' ' + r.no);
  const text = [r.owner, bi('receipt') + ' ' + r.no, ...r.rows.map(([k, v]) => `${k}: ${v}`), `${bi('amount')}: ${r.amount}`].filter(Boolean).join('\n');
  d.body.append(h('div', { class: 'rcpt' },
    h('div', { class: 'rh' }, h('div', null, h('strong', null, bi('receipt')), r.owner && h('p', null, r.owner)), h('div', { class: 'num' }, r.no)),
    h('dl', null, r.rows.map(([k, v]) => [h('dt', null, k), h('dd', null, v)])),
    h('div', null, h('span', { class: 'muted' }, bi('amount')), h('div', { class: 'big num' }, r.amount))),
    h('div', { class: 'row wrap' },
      dl && btn(t('downloadReceipt'), () => saveFile(`receipt-${r.no || 'payment'}.html`, receiptHTML(r)), 'primary'),
      btn(t('copyText'), async () => { try { await navigator.clipboard.writeText(text); toast(t('copied')); } catch { toast(t('errCopy'), 'crit'); } }),
      h('span', { class: 'grow' }), btn(t('edit'), () => { d.close(); fPayment(pid); })),
    dl && h('p', { class: 'muted' }, t('receiptHint')));
}
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function receiptHTML(r) {
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Receipt ${esc(r.no)}</title>
<style>body{font:15px/1.5 "Segoe UI",Tahoma,Arial,sans-serif;color:#111;margin:0;padding:32px;background:#f3f3f3}
.r{max-width:640px;margin:auto;background:#fff;border:1.5px solid #111;padding:28px}
.h{display:flex;justify-content:space-between;gap:16px;border-bottom:1.5px solid #111;padding-bottom:12px;margin-bottom:16px}
h1{font-size:22px;margin:0}table{width:100%;border-collapse:collapse}td{padding:7px 0;border-bottom:1px solid #ddd;vertical-align:top}
td:first-child{color:#555;width:46%;padding-inline-end:12px}.a{font-size:26px;font-weight:700;margin-top:18px}
.s{display:flex;justify-content:space-between;gap:24px;margin-top:56px}.s div{flex:1;border-top:1px solid #111;padding-top:6px;color:#555;font-size:13px}
button{margin:16px auto;display:block;padding:10px 22px;font:inherit;cursor:pointer}@media print{body{background:#fff;padding:0}button{display:none}.r{border:0}}</style></head>
<body><div class="r"><div class="h"><div><h1>${esc(bi('receipt'))}</h1><div>${esc(r.owner)}</div></div><div><b>${esc(r.no)}</b></div></div>
<table>${r.rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td dir="auto">${esc(v)}</td></tr>`).join('')}</table>
<div class="a">${esc(bi('amount'))}: ${esc(r.amount)}</div>
<div class="s"><div>${esc(bi('receivedBy'))}</div><div>${esc(bi('signature'))}</div></div></div>
<button onclick="print()">${esc(bi('print'))}</button></body></html>`;
}
async function saveFile(filename, data) {
  if (!dl) return toast(t('errNoDownload'), 'crit');
  try { await dl.save({ filename, data }); } catch (e) { if (!e || e.code !== 'declined') toast(t('errDownload'), 'crit'); }
}

/* ---------- sample data ---------- */
const hasSample = () => COLLS.some(c => S[c].some(x => x.sample));
async function clearSample() {
  if (clearing) return;
  if (!(await confirmBox(t('confirmClear'), t('clearSample')))) return;
  const jobs = []; for (const c of CLEAR_ORDER) for (const x of S[c]) if (x.sample) jobs.push([c, x.id]);
  clearing = { done: 0, total: jobs.length }; renderNotice();
  let failed = 0;
  const worker = async () => {
    for (let j; (j = jobs.shift());) {
      for (let tries = 0; ; tries++) {
        try { await del(j[0], j[1]); break; }
        catch (e) { if (tries >= 4 || (e && e.code === 'invalid_argument')) { failed++; break; } await new Promise(r => setTimeout(r, 800 * (tries + 1))); }
      }
      clearing.done++; renderNotice();
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  clearing = null; renderNotice();
  toast(failed ? t('clearPartly', failed) : t('clearDone'), failed ? 'crit' : '');
}

/* ---------- views ---------- */
const views = {}, bars = {};
function emptyStart() {
  return h('section', { class: 'card start' }, h('h2', null, t('startTitle')),
    h('ol', null, h('li', null, t('start1')), h('li', null, t('start2')), h('li', null, t('start3'))),
    h('div', { class: 'row wrap' }, btn(t('addProperty'), () => fProperty(), 'primary'), S.properties.length > 0 && btn(t('addManyUnits'), () => fBulk())));
}
function unitMark(u) {
  const l = D.liveBy.get(u.id); if (!l) return D.nextBy.get(u.id) ? 'booked' : 'vacant';
  const i = D.L.get(l.id);
  return i.balance > 0.005 ? 'due' : (i.status === 'expired' || i.status === 'expiring') ? 'ending' : 'ok';
}
function plan(p) {
  const us = S.units.filter(u => u.propertyId === p.id), st = D.P.get(p.id);
  const floors = [...new Set(us.map(u => X.num(u.floor)))].sort((a, b) => b - a);
  return h('article', { class: 'bldg' },
    h('header', null, h('h3', null, p.name), h('span', null, t('occOf', st.occupied, st.units))),
    us.length ? h('div', { class: 'stack' }, floors.map(f => h('div', { class: 'floor' }, h('span', { class: 'fl', title: floorName(f) }, floorShort(f)),
      h('div', { class: 'cells' }, us.filter(u => X.num(u.floor) === f).sort(byUnit).map(u => {
        const m = unitMark(u), l = D.liveBy.get(u.id), tip = `${u.number} · ${t('mk_' + m)}${l ? ' · ' + tenantName(l.tenantId) : ''}`;
        return h('button', { type: 'button', class: 'cell ' + m, title: tip, 'aria-label': tip, onclick: () => unitDialog(u.id) }, u.number);
      }))))) : h('p', { class: 'muted' }, t('noUnitsYet')),
    h('div', { class: 'ground' }));
}
function attention() {
  const items = [];
  const dues = S.leases.map(l => [l, D.L.get(l.id)]).filter(([, i]) => i.balance > 0.005).sort((a, b) => b[1].balance - a[1].balance);
  for (const [l, i] of dues) items.push({ tone: 'crit', who: tenantName(l.tenantId), what: `${placeOf(l)} · ${t('daysOverdue', i.daysOverdue)}`, amt: money(i.balance), act: [t('recordPayment'), () => fPayment(null, { leaseId: l.id })] });
  for (const l of S.leases) {
    const st = D.L.get(l.id).status, end = l.endedOn || l.end;
    if (st === 'expired') items.push({ tone: 'warn', who: tenantName(l.tenantId), what: `${placeOf(l)} · ${t('expiredOn', fmtDate(end))}`, amt: t('ls_expired'), act: [t('renew'), () => fLease(null, { renewOf: l.id })] });
    if (st === 'expiring') items.push({ tone: 'warn', who: tenantName(l.tenantId), what: `${placeOf(l)} · ${t('endsOn', fmtDate(end))}`, amt: t('nDays', X.diffDays(D.today, end)), act: [t('renew'), () => fLease(null, { renewOf: l.id })] });
  }
  for (const q of S.inquiries) {
    if (!['new', 'contacted', 'viewing'].includes(q.status)) continue;
    if (q.status !== 'new' && !(q.followUp && q.followUp <= D.today)) continue;
    items.push({ tone: '', who: q.name, what: `${t('inquiry')} · ${q.followUp ? t('followUpOn', fmtDate(q.followUp)) : t('receivedOn', fmtDate(q.date))}`, amt: t('iq_' + q.status), act: [t('open'), () => fInquiry(q.id)] });
  }
  const shown = V.attAll ? items : items.slice(0, 6);
  return h('section', { class: 'card' }, h('div', { class: 'chead' }, h('h2', null, t('needsAttention')), h('span', { class: 'muted' }, t('nItems', items.length))),
    items.length ? h('ul', { class: 'att' }, shown.map(x => h('li', { class: x.tone }, h('i', { class: 'bar-i' }), h('span', { class: 'who' }, x.who), h('span', { class: 'amt' }, x.amt),
      h('span', { class: 'what' }, x.what), h('span', { class: 'act' }, link(x.act[0], x.act[1]))))) : h('p', { class: 'muted' }, t('allClear')),
    items.length > 6 && btn(V.attAll ? t('showFewer') : t('showAll', items.length), () => { V.attAll = !V.attAll; refresh(); }, 'sm ghost'));
}
function chartCard() {
  const data = X.series(S, D, D.month, 6), max = Math.max(1, ...data.map(d => Math.max(d.billed, d.cash)));
  const W = 560, H = 210, L = 44, R = 8, T = 14, B = 26, gw = (W - L - R) / data.length, bw = Math.min(30, gw / 2 - 6), ph = H - T - B;
  const y = v => T + ph - v / max * ph, short = v => v >= 1000 ? Math.round(v / 100) / 10 + 'k' : String(Math.round(v));
  const g = sv('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': t('chartTitle') });
  for (const f of [0, 0.5, 1]) g.append(sv('line', { class: 'grid', x1: L, x2: W - R, y1: y(max * f), y2: y(max * f) }), sv('text', { x: L - 6, y: y(max * f) + 4, 'text-anchor': 'end' }, short(max * f)));
  data.forEach((d, i) => {
    const cx = L + gw * i + gw / 2;
    g.append(sv('rect', { class: 'b', x: cx - bw - 1, y: y(d.billed), width: bw, height: Math.max(0, y(0) - y(d.billed)) }, sv('title', null, `${fmtMonth(d.ym)} · ${t('billed')}: ${money(d.billed)}`)),
      sv('rect', { class: 'c' + (i === data.length - 1 ? ' last' : ''), x: cx + 1, y: y(d.cash), width: bw, height: Math.max(0, y(0) - y(d.cash)) }, sv('title', null, `${fmtMonth(d.ym)} · ${t('received')}: ${money(d.cash)}`)),
      sv('text', { x: cx, y: H - 8, 'text-anchor': 'middle' }, fmtMon(d.ym)));
  });
  return h('section', { class: 'card' }, h('div', { class: 'chead' }, h('h2', null, t('chartTitle')),
    h('div', { class: 'legend' }, h('span', null, h('i', { class: 'booked', style: 'border-style:solid' }), t('billed')), h('span', null, h('i'), t('received')))), g);
}
views.overview = body => {
  if (!S.properties.length) return body.replaceChildren(emptyStart());
  const T = D.T, m = fmtMonth(D.month);
  const propRows = S.properties.map(p => ({ p, s: D.P.get(p.id) }));
  const occ = s => [h('span', { class: 'occbar' }, h('i', { style: `width:${s.units ? s.occupied / s.units * 100 : 0}%` })), pct(s.occupied, s.units)];
  body.replaceChildren(
    h('section', { class: 'tiles' },
      tile(t('occupancy'), pct(T.occupied, T.units), t('occOf', T.occupied, T.units)),
      tile(t('vacantUnits'), String(T.vacant), T.vacant ? t('vacLoss', money(T.vacantAsk)) : t('fullyLet'), T.vacant ? 'warn' : 'good'),
      tile(t('avgRent'), money(Math.round(T.avgRent)), t('acrossTenants', T.occupied)),
      tile(t('rentCollected', m), pct(T.mPaid, T.mBilled), t('ofBilled', money(T.mPaid), money(T.mBilled))),
      tile(t('totalDue'), money(T.due), T.due > 0 ? t('fromTenants', T.dueCount) : t('nothingDue'), T.due > 0 ? 'crit' : 'good')),
    h('section', { class: 'card' }, h('div', { class: 'chead' }, h('h2', null, t('stackingPlan')),
      h('div', { class: 'legend' }, ['ok', 'due', 'ending', 'booked', 'vacant'].map(k => h('span', null, h('i', { class: k }), t('mk_' + k))))),
      h('div', { class: 'plans' }, S.properties.map(plan))),
    h('div', { class: 'two' }, attention(), chartCard()),
    table([
      { h: t('property'), cell: r => link(r.p.name, () => { V.uProp = r.p.id; location.hash = 'units'; }) },
      { h: t('units'), num: true, v: r => r.s.units },
      { h: t('occupied'), num: true, v: r => r.s.occupied },
      { h: t('vacant'), num: true, v: r => r.s.vacant, tone: r => r.s.vacant ? 'crit' : null },
      { h: t('occupancy'), cell: r => occ(r.s) },
      { h: t('avgRent'), num: true, v: r => amt(Math.round(r.s.avgRent)) },
      { h: t('rentRoll'), num: true, v: r => amt(r.s.roll) },
      { h: t('receivedIn', fmtMon(D.month)), num: true, v: r => amt(r.s.mCash) },
      { h: t('due'), num: true, v: r => amt(r.s.due), tone: r => r.s.due > 0 ? 'crit' : null },
    ], propRows, h('tr', null, h('td', null, t('total')), h('td', { class: 'num' }, T.units), h('td', { class: 'num' }, T.occupied), h('td', { class: 'num' }, T.vacant), h('td', null, occ(T)),
      h('td', { class: 'num' }, amt(Math.round(T.avgRent))), h('td', { class: 'num' }, amt(T.roll)), h('td', { class: 'num' }, amt(T.mCash)), h('td', { class: 'num' }, amt(T.due)))));
};
bars.overview = () => [btn(t('logInquiry'), () => fInquiry()), btn(t('recordPayment'), () => fPayment(), 'primary')];

function searchBox() { return h('input', { class: 'search', type: 'search', id: 'q', placeholder: t('search'), 'aria-label': t('search'), value: V.q, oninput: e => { V.q = e.target.value; refresh(); } }); }
bars.units = () => [searchBox(), btn(t('addProperty'), () => fProperty()), btn(t('addManyUnits'), () => fBulk(null, { propertyId: V.uProp })), btn(t('addUnit'), () => fUnit(null, { propertyId: V.uProp }), 'primary')];
views.units = body => {
  if (!S.properties.length) return body.replaceChildren(emptyStart());
  const q = V.q.trim().toLowerCase(), T = D.T;
  const cols = [
    { h: t('unit'), cell: u => link(u.number, () => unitDialog(u.id)) },
    { h: t('floor'), v: u => floorName(u.floor) },
    { h: t('unitType'), cell: u => [t('ut_' + (u.type || 'other')), (u.area || u.beds) ? h('small', null, [u.beds ? t('nBeds', u.beds) : null, u.area ? `${amt(u.area)} m²` : null].filter(Boolean).join(' · ')) : null] },
    { h: t('status'), cell: u => { const l = D.liveBy.get(u.id), nx = D.nextBy.get(u.id), e = D.lastEnd.get(u.id);
      if (l) return statusPill(l);
      return [pill(nx ? 'info' : 'warn', nx ? t('bookedFrom', fmtDate(nx.start)) : t('vacant')), h('small', null, e ? t('vacantFor', X.diffDays(e, D.today)) : t('neverLet'))]; } },
    { h: t('tenant'), cell: u => { const l = D.liveBy.get(u.id); return l ? link(tenantName(l.tenantId), () => leaseDialog(l.id)) : '—'; } },
    { h: t('monthlyRent'), num: true, v: u => { const l = D.liveBy.get(u.id); return l ? amt(l.rent) : '—'; } },
    { h: t('askingRent'), num: true, v: u => u.askingRent ? amt(u.askingRent) : '—' },
    { h: t('endDate'), v: u => { const l = D.liveBy.get(u.id); return l ? fmtDate(l.endedOn || l.end) : '—'; } },
    { h: t('balance'), num: true, v: u => { const l = D.liveBy.get(u.id); return l ? amt(D.L.get(l.id).balance) : '—'; }, tone: u => { const l = D.liveBy.get(u.id); return l ? balTone(D.L.get(l.id).balance) : null; } },
    { h: '', cell: u => btn(t('edit'), () => fUnit(u.id), 'sm ghost') },
  ];
  const kids = [h('div', { class: 'filters' },
    chips([['', t('allProperties')], ...S.properties.map(p => [p.id, p.name])], V.uProp, v => { V.uProp = v; refresh(); }),
    chips([['all', t('all'), T.units], ['occupied', t('occupied'), T.occupied], ['vacant', t('vacant'), T.vacant]], V.uStatus, v => { V.uStatus = v; refresh(); }))];
  if (V.uStatus === 'vacant' && T.vacant) kids.push(h('p', { class: 'muted' }, t('vacLossLong', T.vacant, money(T.vacantAsk))));
  for (const p of S.properties) {
    if (V.uProp && V.uProp !== p.id) continue;
    const all = S.units.filter(u => u.propertyId === p.id).sort(byUnit), st = D.P.get(p.id);
    const us = all.filter(u => {
      const l = D.liveBy.get(u.id);
      if (V.uStatus === 'occupied' && !l) return false;
      if (V.uStatus === 'vacant' && l) return false;
      return !q || [u.number, t('ut_' + (u.type || 'other')), l ? tenantName(l.tenantId) : ''].join(' ').toLowerCase().includes(q);
    });
    if ((q || V.uStatus !== 'all') && !us.length && all.length) continue;
    kids.push(h('section', { class: 'card flush' },
      h('div', { class: 'chead' }, h('div', null, h('h2', null, p.name), h('p', { class: 'muted' }, [t('pt_' + (p.type || 'residential')), p.address].filter(Boolean).join(' · '))),
        h('div', { class: 'cstats' }, stat(t('occupancy'), pct(st.occupied, st.units)), stat(t('vacant'), st.vacant), stat(t('avgRent'), money(Math.round(st.avgRent))), stat(t('due'), money(st.due))),
        h('div', { class: 'row' }, btn(t('addUnit'), () => fUnit(null, { propertyId: p.id }), 'sm'), btn(t('editProperty'), () => fProperty(p.id), 'sm ghost'))),
      us.length ? table(cols, us) : h('p', { class: 'empty' }, t('noUnitsYet'))));
  }
  if (kids.length === 1 + (V.uStatus === 'vacant' && T.vacant ? 1 : 0)) kids.push(h('p', { class: 'empty' }, t('noMatch')));
  body.replaceChildren(...kids);
};

bars.agreements = () => [searchBox(), btn(t('addTenant'), () => fTenant()), btn(t('newAgreement'), () => fLease(), 'primary')];
views.agreements = body => {
  const q = V.q.trim().toLowerCase();
  const tabs = chips([['agreements', t('agreements'), S.leases.length], ['tenants', t('tenants'), S.tenants.length]], V.agTab, v => { V.agTab = v; refresh(); });
  if (V.agTab === 'tenants') {
    const rows = [...S.tenants].sort(byName).filter(x => !q || [x.name, x.phone, x.email, x.idNo].join(' ').toLowerCase().includes(q)).map(x => {
      const ls = S.leases.filter(l => l.tenantId === x.id);
      return { x, places: ls.filter(l => X.isLive(D.L.get(l.id).status)).map(placeOf), bal: ls.reduce((s, l) => s + D.L.get(l.id).balance, 0) };
    });
    return body.replaceChildren(h('div', { class: 'filters' }, tabs), rows.length ? table([
      { h: t('tenantName'), cell: r => link(r.x.name, () => fTenant(r.x.id)) },
      { h: t('phone'), v: r => r.x.phone || '—' }, { h: t('email'), v: r => r.x.email || '—' }, { h: t('idNo'), v: r => r.x.idNo || '—' },
      { h: t('rentsNow'), wrap: true, v: r => r.places.join(', ') || t('noCurrentUnit') },
      { h: t('balance'), num: true, v: r => amt(r.bal), tone: r => balTone(r.bal) },
      { h: '', cell: r => btn(t('newAgreement'), () => fLease(null, { tenantId: r.x.id }), 'sm ghost') },
    ], rows) : h('p', { class: 'empty' }, S.tenants.length ? t('noMatch') : t('noTenantsYet')));
  }
  const inF = (st, f) => f === 'all' || (f === 'current' && X.isLive(st)) || (f === 'ending' && (st === 'expiring' || st === 'expired')) || f === st;
  const count = f => S.leases.filter(l => inF(D.L.get(l.id).status, f)).length;
  const rank = { expired: 0, expiring: 1, active: 2, upcoming: 3, ended: 4 };
  const rows = S.leases.filter(l => inF(D.L.get(l.id).status, V.agFilter) && (!q || [l.agreementNo, tenantName(l.tenantId), placeOf(l)].join(' ').toLowerCase().includes(q)))
    .sort((a, b) => rank[D.L.get(a.id).status] - rank[D.L.get(b.id).status] || (a.endedOn || a.end).localeCompare(b.endedOn || b.end));
  body.replaceChildren(h('div', { class: 'filters' }, tabs,
    chips([['current', t('f_current')], ['ending', t('f_ending')], ['upcoming', t('f_upcoming')], ['ended', t('f_ended')], ['all', t('all')]].map(([k, l]) => [k, l, count(k)]), V.agFilter, v => { V.agFilter = v; refresh(); })),
    rows.length ? table([
      { h: t('agreementNo'), cell: l => link(l.agreementNo || t('open'), () => leaseDialog(l.id)) },
      { h: t('tenant'), cell: l => [tenantName(l.tenantId), h('small', null, (D.tenant.get(l.tenantId) || {}).phone || '')] },
      { h: t('unit'), v: placeOf }, { h: t('startDate'), v: l => fmtDate(l.start) }, { h: t('endDate'), v: l => fmtDate(l.endedOn || l.end) },
      { h: t('monthlyRent'), num: true, v: l => amt(l.rent) }, { h: t('deposit'), num: true, v: l => l.deposit ? amt(l.deposit) : '—' },
      { h: t('status'), cell: statusPill },
      { h: t('balance'), num: true, v: l => amt(D.L.get(l.id).balance), tone: l => balTone(D.L.get(l.id).balance) },
      { h: '', cell: l => { const st = D.L.get(l.id).status; return st === 'expired' || st === 'expiring' ? btn(t('renew'), () => fLease(null, { renewOf: l.id }), 'sm') : btn(t('open'), () => leaseDialog(l.id), 'sm ghost'); } },
    ], rows) : h('p', { class: 'empty' }, S.leases.length ? t('noMatch') : t('noAgreementsYet')));
};

bars.rent = () => [dl && btn(t('exportCsv'), () => { const x = ui.exportable; if (x) saveFile(x.name + '.csv', toCSV(x.cols, x.rows)); }), btn(t('recordPayment'), () => fPayment(), 'primary')];
views.rent = body => {
  const ym = V.month || D.month, roll = X.monthRoll(S, D, ym);
  const billed = roll.reduce((s, r) => s + r.amount, 0), paid = roll.reduce((s, r) => s + r.paid, 0);
  const pays = S.payments.filter(p => String(p.date).slice(0, 7) === ym);
  const cash = pays.filter(p => p.method !== 'waiver').reduce((s, p) => s + X.num(p.amount), 0);
  const dues = S.leases.map(l => ({ l, i: D.L.get(l.id) })).filter(r => r.i.balance > 0.005).sort((a, b) => b.i.balance - a.i.balance);
  const who = l => [tenantName(l.tenantId), h('small', null, (D.tenant.get(l.tenantId) || {}).phone || '')];
  const payBtn = l => btn(t('recordPayment'), () => fPayment(null, { leaseId: l.id }), 'sm');
  let cols, rows, name, empty;
  if (V.rentTab === 'roll') {
    name = 'rent-roll-' + ym; rows = roll; empty = t('noRentDue');
    cols = [
      { h: t('tenant'), v: r => tenantName(r.lease.tenantId), cell: r => link(tenantName(r.lease.tenantId), () => leaseDialog(r.lease.id)) },
      { h: t('unit'), v: r => placeOf(r.lease) }, { h: t('dueDate'), v: r => fmtDate(r.due), raw: r => r.due },
      { h: t('rent'), num: true, v: r => amt(r.amount), raw: r => r.amount }, { h: t('paid'), num: true, v: r => amt(r.paid), raw: r => r.paid },
      { h: t('due'), num: true, v: r => amt(r.open), raw: r => r.open, tone: r => r.open > 0.005 ? 'crit' : null },
      { h: t('status'), v: r => r.open <= 0.005 ? t('rs_paid') : r.paid > 0.005 ? t('rs_part') : t('rs_unpaid'),
        cell: r => r.open <= 0.005 ? pill('good', t('rs_paid')) : pill(r.paid > 0.005 ? 'warn' : 'crit', (r.paid > 0.005 ? t('rs_part') : t('rs_unpaid')) + ' · ' + t('nDays', X.diffDays(r.due, D.today))) },
      { h: '', cell: r => r.open > 0.005 ? payBtn(r.lease) : '' },
    ];
  } else if (V.rentTab === 'dues') {
    name = 'dues-' + D.today; rows = dues; empty = t('nothingDue');
    cols = [
      { h: t('tenant'), v: r => tenantName(r.l.tenantId), cell: r => [link(tenantName(r.l.tenantId), () => leaseDialog(r.l.id)), h('small', null, (D.tenant.get(r.l.tenantId) || {}).phone || '')] },
      { h: t('phone'), raw: r => (D.tenant.get(r.l.tenantId) || {}).phone || '' },
      { h: t('unit'), v: r => placeOf(r.l), cell: r => [placeOf(r.l), r.i.status === 'ended' ? h('small', null, t('formerTenant')) : null] },
      { h: t('monthsBehind'), num: true, v: r => r.i.monthsBehind }, { h: t('oldestDue'), v: r => fmtDate(r.i.oldestDue), raw: r => r.i.oldestDue },
      { h: t('daysLate'), num: true, v: r => r.i.daysOverdue }, { h: t('due'), num: true, v: r => amt(r.i.balance), raw: r => r.i.balance, tone: () => 'crit' },
      { h: '', cell: r => payBtn(r.l) },
    ].filter(c => c.v || c.cell || c.raw);
  } else {
    name = 'payments-' + ym; rows = X.sortPays(pays).reverse(); empty = t('noPayments');
    const L = p => D.lease.get(p.leaseId);
    cols = [
      { h: t('date'), v: p => fmtDate(p.date), raw: p => p.date },
      { h: t('receiptNo'), v: p => p.receiptNo || '', cell: p => link(p.receiptNo || t('receipt'), () => receiptDialog(p.id)) },
      { h: t('tenant'), v: p => L(p) ? tenantName(L(p).tenantId) : '—' }, { h: t('unit'), v: p => L(p) ? placeOf(L(p)) : '—' },
      { h: t('method'), v: p => t('m_' + (p.method || 'other')) }, { h: t('reference'), v: p => p.ref || '' },
      { h: t('amount'), num: true, v: p => amt(p.amount), raw: p => X.num(p.amount) },
      { h: '', cell: p => btn(t('edit'), () => fPayment(p.id), 'sm ghost') },
    ];
  }
  ui.exportable = { name, cols, rows };
  const shown = cols.filter(c => c.v || c.cell);
  body.replaceChildren(
    h('div', { class: 'filters' },
      h('div', { class: 'monthnav' }, btn(h('span', { class: 'flip' }, '‹'), () => { V.month = X.addMonthYM(ym, -1); refresh(); }, 'sm'), h('strong', null, fmtMonth(ym)),
        btn(h('span', { class: 'flip' }, '›'), () => { V.month = X.addMonthYM(ym, 1); refresh(); }, 'sm'), ym !== D.month && btn(t('thisMonth'), () => { V.month = ''; refresh(); }, 'sm ghost'))),
    h('section', { class: 'tiles' },
      tile(t('billedFor', fmtMon(ym)), money(billed), t('nAgreements', roll.length)),
      tile(t('paidToward', fmtMon(ym)), money(paid), billed ? t('pctOfBilled', pct(paid, billed)) : '', billed && paid >= billed - 0.005 ? 'good' : ''),
      tile(t('receivedIn', fmtMon(ym)), money(cash), t('nPayments', pays.length)),
      tile(t('totalDue'), money(D.T.due), D.T.due > 0 ? t('fromTenants', D.T.dueCount) : t('nothingDue'), D.T.due > 0 ? 'crit' : 'good')),
    h('div', { class: 'filters' }, chips([['roll', t('rentRollTab'), roll.length], ['dues', t('duesTab'), dues.length], ['payments', t('paymentsTab'), pays.length]], V.rentTab, v => { V.rentTab = v; refresh(); })),
    rows.length ? table(shown, rows) : h('p', { class: 'empty' }, empty));
};

bars.inquiries = () => [btn(t('logInquiry'), () => fInquiry(), 'primary')];
function fits(q) {
  return S.units.filter(u => !D.liveBy.get(u.id) && !D.nextBy.get(u.id) && (!q.propertyId || u.propertyId === q.propertyId) && (!q.unitType || u.type === q.unitType) && (!q.budget || !u.askingRent || u.askingRent <= q.budget * 1.1)).sort(byUnit);
}
views.inquiries = body => {
  const open = s => s === 'new' || s === 'contacted' || s === 'viewing';
  const inF = (s, f) => f === 'all' || (f === 'open' ? open(s) : f === s);
  const count = f => S.inquiries.filter(x => inF(x.status, f)).length;
  const rows = S.inquiries.filter(x => inF(x.status, V.inqFilter)).sort((a, b) => String(b.date).localeCompare(String(a.date)));
  body.replaceChildren(
    h('div', { class: 'filters' }, chips([['open', t('f_open')], ['converted', t('iq_converted')], ['lost', t('iq_lost')], ['all', t('all')]].map(([k, l]) => [k, l, count(k)]), V.inqFilter, v => { V.inqFilter = v; refresh(); })),
    rows.length ? table([
      { h: t('date'), v: x => fmtDate(x.date) },
      { h: t('inqName'), cell: x => [link(x.name, () => fInquiry(x.id)), h('small', null, x.phone || '')] },
      { h: t('lookingFor'), cell: x => [x.unitType ? t('ut_' + x.unitType) : t('anyType'), h('small', null, [x.propertyId && (D.prop.get(x.propertyId) || {}).name, x.moveIn && t('moveInBy', fmtDate(x.moveIn))].filter(Boolean).join(' · '))] },
      { h: t('budget'), num: true, v: x => x.budget ? amt(x.budget) : '—' },
      { h: t('source'), v: x => t('src_' + (x.source || 'other')) },
      { h: t('followUp'), v: x => x.followUp ? fmtDate(x.followUp) : '—', tone: x => open(x.status) && x.followUp && x.followUp <= D.today ? 'crit' : null },
      { h: t('vacantFits'), cell: x => { if (!open(x.status)) return '—'; const f = fits(x); return f.length ? [f.slice(0, 2).map(u => unitPlace(u)).join(', '), f.length > 2 ? h('small', null, t('nMore', f.length - 2)) : null] : h('span', { class: 'muted' }, t('noFit')); } },
      { h: t('status'), cell: x => h('select', { 'aria-label': t('status'), id: 'iq-' + x.id, value: x.status || 'new', onchange: async e => { try { await put('inquiries', x.id, { ...keep(x), status: e.target.value }); } catch (er) { toast(errText(er), 'crit'); } } }, opts(INQ, 'iq_').map(([v, l]) => h('option', { value: v }, l))) },
      { h: '', cell: x => open(x.status) ? btn(t('newAgreement'), () => { const f = fits(x); fLease(null, { name: x.name, phone: x.phone, inquiryId: x.id, unitId: f.length === 1 ? f[0].id : '' }); }, 'sm') : '' },
    ], rows) : h('p', { class: 'empty' }, S.inquiries.length ? t('noMatch') : t('noInquiriesYet')));
};

bars.expenses = () => [btn(t('addExpense'), () => fExpense(), 'primary')];
views.expenses = body => {
  const years = [...new Set([D.today.slice(0, 4), ...S.expenses.map(x => String(x.date).slice(0, 4))])].sort().reverse();
  const yr = years.includes(V.xYear) ? V.xYear : D.today.slice(0, 4);
  const inProp = pid => !V.xProp || pid === V.xProp;
  const list = S.expenses.filter(x => String(x.date).slice(0, 4) === yr && inProp(x.propertyId)).sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const spent = list.reduce((s, x) => s + X.num(x.amount), 0);
  const mSpent = list.filter(x => String(x.date).slice(0, 7) === D.month).reduce((s, x) => s + X.num(x.amount), 0);
  const propOfPay = p => { const l = D.lease.get(p.leaseId), u = l && D.unit.get(l.unitId); return u ? u.propertyId : null; };
  const income = new Map(S.properties.map(p => [p.id, 0]));
  for (const p of S.payments) { if (p.method === 'waiver' || String(p.date).slice(0, 4) !== yr) continue; const pid = propOfPay(p); if (income.has(pid)) income.set(pid, income.get(pid) + X.num(p.amount)); }
  const cost = new Map(S.properties.map(p => [p.id, 0]));
  for (const x of S.expenses) if (String(x.date).slice(0, 4) === yr && cost.has(x.propertyId)) cost.set(x.propertyId, cost.get(x.propertyId) + X.num(x.amount));
  const netRows = S.properties.filter(p => inProp(p.id)).map(p => ({ p, inc: income.get(p.id), exp: cost.get(p.id) }));
  const inc = netRows.reduce((s, r) => s + r.inc, 0);
  const cats = CATS.map(c => [c, list.filter(x => (x.category || 'other') === c).reduce((s, x) => s + X.num(x.amount), 0)]).filter(c => c[1] > 0).sort((a, b) => b[1] - a[1]);
  const top = cats.length ? cats[0][1] : 1;
  body.replaceChildren(
    h('div', { class: 'filters' }, chips([['', t('allProperties')], ...S.properties.map(p => [p.id, p.name])], V.xProp, v => { V.xProp = v; refresh(); }),
      chips(years.map(y => [y, y]), yr, v => { V.xYear = v; refresh(); })),
    h('section', { class: 'tiles' },
      tile(t('spentIn', fmtMon(D.month)), money(mSpent)), tile(t('spentInYear', yr), money(spent), t('nItems', list.length)),
      tile(t('receivedInYear', yr), money(inc)), tile(t('netIncome', yr), money(inc - spent), t('netHint'), inc - spent >= 0 ? 'good' : 'crit')),
    h('div', { class: 'two' },
      h('section', { class: 'card' }, h('h2', null, t('byCategory')), cats.length ? h('div', { class: 'hbars' }, cats.map(([c, v]) =>
        h('div', { class: 'hbar' }, h('span', null, t('cat_' + c)), h('span', { class: 'track' }, h('i', { style: `width:${v / top * 100}%` })), h('span', { class: 'num' }, amt(v))))) : h('p', { class: 'muted' }, t('noExpensesYet'))),
      table([
        { h: t('property'), v: r => r.p.name }, { h: t('received'), num: true, v: r => amt(r.inc) }, { h: t('expenses'), num: true, v: r => amt(r.exp) },
        { h: t('net'), num: true, v: r => amt(r.inc - r.exp), tone: r => r.inc - r.exp < 0 ? 'crit' : 'good' },
      ], netRows)),
    list.length ? table([
      { h: t('date'), v: x => fmtDate(x.date) }, { h: t('property'), v: x => (D.prop.get(x.propertyId) || {}).name || '—' },
      { h: t('category'), v: x => t('cat_' + (x.category || 'other')) }, { h: t('vendor'), v: x => x.vendor || '—' },
      { h: t('notes'), wrap: true, v: x => x.note || '' }, { h: t('amount'), num: true, v: x => amt(x.amount) },
      { h: '', cell: x => btn(t('edit'), () => fExpense(x.id), 'sm ghost') },
    ], list) : h('p', { class: 'empty' }, t('noExpensesYet')));
};

/* ---------- shell ---------- */
function renderNav() {
  const badge = { units: [D.T.vacant, ''], agreements: [S.leases.filter(l => ['expiring', 'expired'].includes(D.L.get(l.id).status)).length, ''], rent: [D.T.dueCount, 'crit'],
    inquiries: [S.inquiries.filter(q => q.status === 'new').length, ''] };
  $('#nav').replaceChildren(...ROUTES.map(r => h('a', { href: '#' + r, 'aria-current': r === ui.route ? 'page' : null }, t('nav_' + r),
    badge[r] && badge[r][0] > 0 && h('span', { class: 'badge ' + badge[r][1] }, badge[r][0]))));
  $('#brand-name').textContent = t('appName');
  $('#sidefoot').replaceChildren(btn(lang === 'en' ? 'العربية' : 'English', () => setLang(lang === 'en' ? 'ar' : 'en'), 'ghost'), btn(t('prefs'), () => fSettings(), 'ghost'));
}
function renderNotice() {
  const out = [];
  if (memory) out.push(h('div', { class: 'note warn' }, h('span', null, t('noteMemory'))));
  else if (slow && !ready) out.push(h('div', { class: 'note warn' }, h('span', null, t('noteSlow'))));
  else if (slow && fresh.size < COLLS.length + 1) out.push(h('div', { class: 'note warn' }, h('span', null, t('noteStale'))));
  if (clearing) out.push(h('div', { class: 'note sample' }, h('span', null, t('clearing', clearing.done, clearing.total))));
  else if (ready && hasSample()) out.push(h('div', { class: 'note sample' }, h('span', null, h('b', null, t('sampleTitle')), ' ', t('sampleText')), btn(t('clearSample'), clearSample, 'sm')));
  $('#notice').replaceChildren(...out);
}
function renderBar() {
  ui.barKey = ui.route + lang + (dl ? 1 : 0);
  $('#bar').replaceChildren(h('h1', null, t('nav_' + ui.route)), ...(bars[ui.route] ? bars[ui.route]().filter(Boolean) : []), h('p', { class: 'sub' }, t('sub_' + ui.route, fmtDate(D.today))));
}
function refresh() { if (ready && D) views[ui.route]($('#view')); }
function render() {
  D = X.derive(S, X.todayISO());
  renderNotice();
  if (!ready) return;
  renderNav();
  if (ui.barKey !== ui.route + lang + (dl ? 1 : 0)) renderBar();
  refresh();
  if (pendingForm) {
    const f = pendingForm; pendingForm = null;
    try { if (openers[f.kind]) { openers[f.kind](f.id, f.preset); if (ui.form) for (const [k, v] of Object.entries(f.vals || {})) if (ui.form.inputs[k]) { ui.form.inputs[k].value = v; ui.form.inputs[k].dispatchEvent(new Event('change')); } } } catch { /* stale draft */ }
  }
  const w = waiters; waiters = []; w.forEach(fn => fn());
}
let queued = false;
function onData() { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; render(); }); }
function setLang(l) {
  lang = l;
  try { localStorage.setItem('pm.lang', l); } catch { /* no storage */ }
  document.documentElement.lang = l; document.documentElement.dir = l === 'ar' ? 'rtl' : 'ltr';
  document.title = t('appName'); $('#loading') && ($('#loading').textContent = t('loading'));
  ui.barKey = ''; if (D) render();
}
function route() {
  const r = location.hash.slice(1);
  ui.route = ROUTES.includes(r) ? r : 'overview'; V.q = ''; ui.barKey = '';
  if (D) { render(); $('#main').scrollTop = 0; }
}
addEventListener('hashchange', route);

async function boot() {
  setLang(lang); route();
  const slowTimer = setTimeout(() => { slow = true; renderNotice(); }, 10000);
  const use = window.claude && window.claude.use;
  if (use) use('downloads').then(x => { dl = x || null; if (D) render(); }, () => {});
  try { db = use ? await use('db') : null; } catch { db = null; }
  if (!db) { memory = true; ready = true; clearTimeout(slowTimer); slow = false; return render(); }
  const arrived = (name, isFresh) => {
    got.add(name); if (isFresh) fresh.add(name);
    if (got.size === COLLS.length + 1) ready = true;
    if (fresh.size === COLLS.length + 1) { clearTimeout(slowTimer); slow = false; }
    onData();
  };
  const dead = () => { clearTimeout(slowTimer); slow = true; ready = got.size === COLLS.length + 1; renderNotice(); };
  for (const c of COLLS) db.collection(c).onSnapshot(snap => { S[c] = snap.docs.map(d => ({ id: d.id, ...d.data() })); arrived(c, !snap.metadata.fromCache); }, dead);
  db.doc('settings/main').onSnapshot(snap => {
    if (snap.exists) S.settings = { ...DEFAULTS, ...snap.data() };
    arrived('settings', !snap.metadata.fromCache);
  }, dead);
}

/* Keep an open form and the current filters across a page update. */
const hot = window.claude && window.claude.hot;
if (hot && hot.snapshot) hot.snapshot(() => ({
  V: { ...V },
  form: ui.form ? { kind: ui.form.kind, id: ui.form.id, preset: ui.form.preset, vals: Object.fromEntries(Object.entries(ui.form.inputs).map(([k, el]) => [k, el.value])) } : null,
}));
function start(d) { if (d && d.V) Object.assign(V, d.V); pendingForm = (d && d.form) || null; boot(); }
if (hot && hot.ready) hot.ready(start); else start((hot && hot.data) || {});
