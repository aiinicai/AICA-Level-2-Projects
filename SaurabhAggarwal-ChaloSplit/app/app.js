'use strict';

/* ============ Storage & helpers ============ */
const KEY = 'tripsplit.v1';
const CATS = [
  ['food', '🍽️', 'Food'], ['stay', '🏨', 'Stay'], ['travel', '🚕', 'Travel'], ['fuel', '⛽', 'Fuel'],
  ['activity', '🎟️', 'Activities'], ['drinks', '🍻', 'Drinks'], ['shopping', '🛍️', 'Shopping'], ['other', '📦', 'Other'],
];
const COLORS = ['#0f766e', '#7c3aed', '#db2777', '#ea580c', '#2563eb', '#65a30d', '#0891b2', '#c026d3', '#b45309', '#4f46e5'];
const catOf = id => CATS.find(c => c[0] === id) || CATS[CATS.length - 1];

let state = load();
const ui = { view: 'home', tripId: null, tab: 'expenses', lastPayer: null, whoAsked: {} };

function load() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY));
    if (s && Array.isArray(s.trips)) return s;
  } catch (e) { /* ignore */ }
  return { trips: [] };
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); }
  catch (e) { toast('Could not save — storage full?'); }
}
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const nf0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Money is stored as integer paise to avoid rounding errors. */
function fmt(p) {
  const neg = p < 0; p = Math.abs(p);
  return (neg ? '-' : '') + '₹' + (p % 100 === 0 ? nf0.format(p / 100) : nf2.format(p / 100));
}
function toPaise(v) {
  const n = parseFloat(String(v ?? '').replace(/[,₹\s]/g, ''));
  return isFinite(n) ? Math.round(n * 100) : NaN;
}
const paiseToInput = p => (p % 100 === 0 ? String(p / 100) : (p / 100).toFixed(2));
const plain = p => (p / 100).toFixed(2);
function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function fmtDate(s) {
  const [y, m, d] = String(s).split('-').map(Number);
  if (!y) return s;
  return new Date(y, m - 1, d).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
}

const curTrip = () => state.trips.find(t => t.id === ui.tripId);
const nameOf = (t, id) => (t.members.find(m => m.id === id) || { name: '(removed)' }).name;
function colorOf(t, id) { const i = t.members.findIndex(m => m.id === id); return COLORS[(i < 0 ? 0 : i) % COLORS.length]; }
const initials = n => n.trim().split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase() || '?';
const avatar = (t, id) => `<span class="avatar" style="background:${colorOf(t, id)}">${esc(initials(nameOf(t, id)))}</span>`;

/* ============ Core calculations ============ */
/** Returns { memberId: paise } — how much of this expense each person consumed. */
function shareMap(e) {
  const out = {};
  const amt = e.amount;
  if (e.splitMode === 'exact') {
    for (const [k, v] of Object.entries(e.split)) if (v > 0) out[k] = v;
    return out;
  }
  const w = Object.entries(e.split).filter(([, v]) => v > 0).map(([k, v]) => [k, e.splitMode === 'equal' ? 1 : v]);
  const W = w.reduce((s, [, v]) => s + v, 0);
  if (!W || !(amt > 0)) return out;
  let used = 0;
  const frac = [];
  for (const [k, v] of w) {
    const raw = amt * v / W;
    const f = Math.floor(raw + 1e-9);
    out[k] = f; used += f; frac.push([k, raw - f]);
  }
  // hand out leftover paise to the largest fractional parts
  let r = amt - used;
  frac.sort((a, b) => b[1] - a[1]);
  for (let i = 0; r > 0; i = (i + 1) % frac.length) { out[frac[i][0]]++; r--; }
  return out;
}

function computeTrip(t) {
  const paid = {}, share = {}, net = {}, cat = {};
  t.members.forEach(m => { paid[m.id] = 0; share[m.id] = 0; net[m.id] = 0; });
  let total = 0;
  for (const e of t.expenses) {
    total += e.amount;
    paid[e.paidBy] = (paid[e.paidBy] || 0) + e.amount;
    for (const [k, v] of Object.entries(shareMap(e))) share[k] = (share[k] || 0) + v;
    cat[e.category] = (cat[e.category] || 0) + e.amount;
  }
  for (const id of Object.keys(paid)) net[id] = (net[id] || 0) + paid[id] - (share[id] || 0);
  for (const id of Object.keys(share)) if (!(id in paid)) net[id] = (net[id] || 0) - share[id];
  for (const p of t.payments) {
    net[p.from] = (net[p.from] || 0) + p.amount;
    net[p.to] = (net[p.to] || 0) - p.amount;
  }
  return { paid, share, net, cat, total };
}

/** Greedy: biggest debtor pays biggest creditor — gives at most (n-1) payments. */
function settleUp(net) {
  const cr = [], dr = [];
  for (const [k, v] of Object.entries(net)) { if (v > 0) cr.push([k, v]); else if (v < 0) dr.push([k, -v]); }
  const res = [];
  while (cr.length && dr.length) {
    cr.sort((a, b) => b[1] - a[1]); dr.sort((a, b) => b[1] - a[1]);
    const c = cr[0], d = dr[0], x = Math.min(c[1], d[1]);
    res.push({ from: d[0], to: c[0], amount: x });
    c[1] -= x; d[1] -= x;
    if (!c[1]) cr.shift();
    if (!d[1]) dr.shift();
  }
  return res;
}

function isUsed(t, mid) {
  return t.expenses.some(e => e.paidBy === mid || (e.split[mid] > 0)) ||
    t.payments.some(p => p.from === mid || p.to === mid);
}

/* ============ Cloud sync (Firebase) ============ */
// Shared trips live in Firestore at trips/{tripId} with sub-collections expenses/ and payments/.
// The trip id is a long random code: whoever has the invite link (code) can open the trip.
// Everything is also cached in localStorage so the app opens instantly and works offline.
const FB_SDK = 'https://www.gstatic.com/firebasejs/13.4.0/';
const Cloud = {
  configured: !!window.FIREBASE_CONFIG,
  ok: false, uid: null, db: null, subs: {}, sdkLoaded: false,
};
let readyResolve;
Cloud.ready = Cloud.configured ? new Promise(r => { readyResolve = r; }) : Promise.resolve(false);

function loadScript(src) {
  return new Promise((res, rej) => {
    const s = document.createElement('script');
    s.src = src; s.onload = res; s.onerror = () => rej(new Error('load ' + src));
    document.head.appendChild(s);
  });
}

async function cloudInit() {
  if (!Cloud.configured || Cloud.ok) return;
  try {
    if (!Cloud.sdkLoaded) {
      await loadScript(FB_SDK + 'firebase-app-compat.js');
      await Promise.all([loadScript(FB_SDK + 'firebase-auth-compat.js'), loadScript(FB_SDK + 'firebase-firestore-compat.js')]);
      firebase.initializeApp(window.FIREBASE_CONFIG);
      Cloud.db = firebase.firestore();
      try { await Cloud.db.enablePersistence({ synchronizeTabs: true }); } catch (e) { /* private mode etc. */ }
      Cloud.sdkLoaded = true;
    }
    const auth = firebase.auth();
    let user = await new Promise(res => { const un = auth.onAuthStateChanged(u => { un(); res(u); }); });
    if (!user) user = (await auth.signInAnonymously()).user;
    Cloud.uid = user.uid;
    Cloud.ok = true;
    state.trips.filter(t => t.cloud).forEach(t => subscribeTrip(t.id));
  } catch (e) {
    console.warn('Cloud init failed', e);
  }
  readyResolve(Cloud.ok);
  if (!Cloud.ok) {
    Cloud.ready = new Promise(r => { readyResolve = r; });
    window.addEventListener('online', cloudInit, { once: true });
  }
  render();
}

const tripRef = id => Cloud.db.collection('trips').doc(id);
const plainObj = o => JSON.parse(JSON.stringify(o));
function randomCode(n = 22) {
  const abc = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789';
  const b = crypto.getRandomValues(new Uint8Array(n));
  return Array.from(b, x => abc[x % abc.length]).join('');
}

function ensureTrip(id) {
  let t = state.trips.find(x => x.id === id);
  if (!t) {
    t = { id, name: 'Loading…', cloud: true, createdAt: Date.now(), members: [], expenses: [], payments: [] };
    state.trips.push(t);
  }
  return t;
}

let changeTimer;
function cloudChanged() {
  clearTimeout(changeTimer);
  changeTimer = setTimeout(() => { save(); render(); maybeAskWho(); }, 60);
}

function subscribeTrip(id) {
  if (!Cloud.ok || Cloud.subs[id]) return;
  const ref = tripRef(id);
  const onErr = err => {
    console.warn('sync error', id, err);
    if (err.code === 'permission-denied') toast('No access to a shared trip — check the link');
  };
  const u1 = ref.onSnapshot(snap => {
    if (!snap.exists) {
      if (!snap.metadata.fromCache) {
        const t = state.trips.find(x => x.id === id);
        removeTripLocally(id);
        toast(t && t.loaded ? `"${t.name}" was deleted by its creator` : 'Trip not found — check the invite link');
      }
      return;
    }
    const d = snap.data(), t = ensureTrip(id);
    t.name = d.name; t.members = d.members || []; t.ownerUid = d.ownerUid;
    t.createdAt = d.createdAt || t.createdAt; t.cloud = true; t.loaded = true;
    cloudChanged();
  }, onErr);
  const u2 = ref.collection('expenses').onSnapshot(qs => {
    ensureTrip(id).expenses = qs.docs.map(d => ({ ...d.data(), id: d.id }));
    cloudChanged();
  }, onErr);
  const u3 = ref.collection('payments').onSnapshot(qs => {
    ensureTrip(id).payments = qs.docs.map(d => ({ ...d.data(), id: d.id }));
    cloudChanged();
  }, onErr);
  Cloud.subs[id] = [u1, u2, u3];
}

function unsubscribeTrip(id) {
  (Cloud.subs[id] || []).forEach(u => u());
  delete Cloud.subs[id];
}

function removeTripLocally(id) {
  unsubscribeTrip(id);
  state.trips = state.trips.filter(x => x.id !== id);
  if (ui.tripId === id && ui.view === 'trip') { hideSheet(); ui.view = 'home'; }
  save(); render();
}

/** Run a Firestore write once connected; errors are reported but the UI never waits on the network. */
async function cloudWrite(fn) {
  const ok = await Promise.race([Cloud.ready, new Promise(r => setTimeout(() => r(Cloud.ok), 8000))]);
  if (!ok) { toast('Not connected — change saved on this phone only for now'); return; }
  try { await fn(); } catch (e) {
    console.warn('write failed', e);
    toast(e.code === 'permission-denied' ? 'Not allowed — this change was not saved' : 'Sync failed — will retry when online');
  }
}

/** Data layer: every change goes through here so local and shared trips behave the same. */
const Data = {
  put(t, kind, obj) { // kind = 'expenses' | 'payments'
    const i = t[kind].findIndex(x => x.id === obj.id);
    if (i >= 0) t[kind][i] = obj; else t[kind].push(obj);
    save();
    if (t.cloud) cloudWrite(() => tripRef(t.id).collection(kind).doc(obj.id).set(plainObj(obj)));
  },
  remove(t, kind, id) {
    t[kind] = t[kind].filter(x => x.id !== id);
    save();
    if (t.cloud) cloudWrite(() => tripRef(t.id).collection(kind).doc(id).delete());
  },
  saveMeta(t) {
    save();
    if (t.cloud) cloudWrite(() => tripRef(t.id).set(plainObj({ name: t.name, members: t.members, updatedAt: Date.now() }), { merge: true }));
  },
  addMember(t, m) {
    save();
    if (t.cloud) cloudWrite(() => tripRef(t.id).update({ members: firebase.firestore.FieldValue.arrayUnion(m), updatedAt: Date.now() }));
  },
};

/** Upload a trip (new or existing local one) to the cloud under a fresh random code. */
async function makeShared(t) {
  const ok = await Promise.race([Cloud.ready, new Promise(r => setTimeout(() => r(Cloud.ok), 8000))]);
  if (!ok) { toast('Needs internet to share a trip'); return false; }
  const oldId = t.id;
  t.id = randomCode(); t.cloud = true; t.ownerUid = Cloud.uid; t.loaded = true;
  if (ui.tripId === oldId) ui.tripId = t.id;
  save();
  const ref = tripRef(t.id);
  const ops = [b => b.set(ref, plainObj({ name: t.name, members: t.members, ownerUid: Cloud.uid, createdAt: t.createdAt, updatedAt: Date.now() }))];
  t.expenses.forEach(e => ops.push(b => b.set(ref.collection('expenses').doc(e.id), plainObj(e))));
  t.payments.forEach(p => ops.push(b => b.set(ref.collection('payments').doc(p.id), plainObj(p))));
  commitInChunks(ops).catch(e => { console.warn(e); toast('Upload failed — check internet and try again'); });
  subscribeTrip(t.id);
  return true;
}

function commitInChunks(ops) {
  let p = Promise.resolve();
  for (let i = 0; i < ops.length; i += 450) {
    const chunk = ops.slice(i, i + 450);
    p = p.then(() => { const b = Cloud.db.batch(); chunk.forEach(f => f(b)); return b.commit(); });
  }
  return p;
}

function deleteSharedTrip(t) {
  const ref = tripRef(t.id);
  const ops = [];
  t.expenses.forEach(e => ops.push(b => b.delete(ref.collection('expenses').doc(e.id))));
  t.payments.forEach(p => ops.push(b => b.delete(ref.collection('payments').doc(p.id))));
  ops.push(b => b.delete(ref)); // trip document last
  cloudWrite(() => commitInChunks(ops));
}

function parseJoinCode(s) {
  s = String(s || '').trim();
  const m = s.match(/[#?&]join=([A-Za-z0-9]{16,40})/);
  if (m) return m[1];
  return /^[A-Za-z0-9]{16,40}$/.test(s) ? s : null;
}

function joinTrip(code) {
  if (!Cloud.configured) { toast("Shared trips aren't set up in this copy of the app"); return; }
  const existing = state.trips.find(x => x.id === code);
  if (!existing) { ensureTrip(code); save(); }
  ui.tripId = code; ui.tab = 'expenses';
  if (ui.view !== 'trip') { ui.view = 'trip'; history.pushState({ v: 'trip' }, ''); }
  render();
  Cloud.ready.then(ok => { if (ok) subscribeTrip(code); else toast('Needs internet to join a trip'); });
  if (existing) maybeAskWho();
}

const inviteLink = t => `${location.origin}${location.pathname}#join=${t.id}`;

/* ============ Rendering ============ */
const app = $('#app');

function render() {
  if (ui.view === 'trip' && !curTrip()) ui.view = 'home';
  app.innerHTML = ui.view === 'trip' ? renderTrip() : renderHome();
}

function renderHome() {
  const trips = [...state.trips].sort((a, b) => b.createdAt - a.createdAt);
  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const standalone = navigator.standalone || matchMedia('(display-mode: standalone)').matches;
  const showBanner = !standalone && !localStorage.getItem('tripsplit.bannerClosed');
  const banner = showBanner ? `<div class="banner"><span>📲</span><span>${isIOS
    ? 'Install this app: tap the <b>Share</b> button in Safari, then <b>Add to Home Screen</b>.'
    : 'Install this app: open the browser menu <b>⋮</b> and tap <b>Install app</b> / <b>Add to Home screen</b>.'}</span><button class="x" data-act="close-banner" aria-label="Dismiss">✕</button></div>` : '';

  const list = trips.length ? trips.map(t => {
    const c = computeTrip(t);
    return `<button class="card trip" data-act="open-trip" data-id="${t.id}">
      <div class="trip-name">${esc(t.name)}</div>
      <div class="trip-total">${fmt(c.total)}</div>
      <div class="muted small">${t.cloud ? '<span class="tag">👥 Shared</span> ' : ''}${t.members.length} people · ${t.expenses.length} expense${t.expenses.length === 1 ? '' : 's'}</div>
    </button>`;
  }).join('') + (Cloud.configured ? '<button class="btn outline block" data-act="join">🔗 Join a friend\'s trip</button>' : '')
    : `<div class="empty"><div class="big">🧳</div><h2>No trips yet</h2>
      <p>Create a trip, add your friends, and start logging expenses.</p>
      <button class="btn primary" data-act="new-trip">＋ Create your first trip</button>
      ${Cloud.configured ? '<p style="margin-top:14px">Got an invite from a friend?</p><button class="btn outline" data-act="join">🔗 Join a friend\'s trip</button>' : ''}</div>`;

  return `<header class="bar"><h1>🧳 ChaloSplit</h1><button class="icon" data-act="home-menu" aria-label="Menu">⋯</button></header>
    <main class="content">${banner}${list}</main>
    ${trips.length ? '<button class="fab" data-act="new-trip">＋ New trip</button>' : ''}`;
}

function renderTrip() {
  const t = curTrip();
  const c = computeTrip(t);
  const tabs = [['expenses', 'Expenses'], ['balances', 'Balances'], ['summary', 'Summary'], ['report', 'Report']]
    .map(([k, l]) => `<button class="${ui.tab === k ? 'on' : ''}" data-act="tab" data-tab="${k}">${l}</button>`).join('');
  const body = ui.tab === 'balances' ? tabBalances(t, c) : ui.tab === 'summary' ? tabSummary(t, c)
    : ui.tab === 'report' ? tabReport(t, c) : tabExpenses(t, c);
  return `<header class="bar"><button class="icon" data-act="back" aria-label="Back">‹</button>
      <h1>${esc(t.name)}</h1><button class="icon" data-act="trip-menu" aria-label="Menu">⋯</button></header>
    <nav class="tabs">${tabs}</nav>
    <main class="content">${body}</main>
    ${ui.tab === 'expenses' ? '<button class="fab" data-act="add-expense">＋ Expense</button>' : ''}`;
}

function shareBar(t) {
  if (t.cloud) {
    const me = t.members.find(m => m.id === t.me);
    const status = !navigator.onLine ? ' · <span class="neg-t">offline, will sync</span>' : (!Cloud.ok ? ' · connecting…' : '');
    return `<div class="sharebar"><span>👥 Shared trip${me ? ` · you are <b>${esc(me.name)}</b>` : ''}${status}</span>
      <button class="btn small outline" data-act="invite">Invite</button></div>`;
  }
  if (Cloud.configured) {
    return `<div class="sharebar"><span>📱 Only on this phone</span>
      <button class="btn small outline" data-act="share-cloud">Share with friends</button></div>`;
  }
  return '';
}

function tabExpenses(t, c) {
  const stats = shareBar(t) + `<div class="stats">
    <div class="stat"><div class="v">${fmt(c.total)}</div><div class="l">Total spent</div></div>
    <div class="stat"><div class="v">${t.members.length ? fmt(Math.round(c.total / t.members.length)) : '—'}</div><div class="l">Avg. per person</div></div></div>`;
  if (t.cloud && !t.loaded) {
    return shareBar(t) + `<div class="empty"><div class="big">⏳</div><p>Loading the shared trip…<br>Make sure you're connected to the internet.</p></div>`;
  }
  if (t.members.length < 2) {
    return stats + `<div class="empty"><div class="big">👥</div><p>Add the people on this trip to start splitting.</p>
      <button class="btn primary" data-act="edit-trip">Add people</button></div>`;
  }
  const items = [
    ...t.expenses.map(e => ({ k: 'e', d: e.date, c: e.createdAt, x: e })),
    ...t.payments.map(p => ({ k: 'p', d: p.date, c: p.createdAt, x: p })),
  ].sort((a, b) => (a.d < b.d ? 1 : a.d > b.d ? -1 : b.c - a.c));
  if (!items.length) {
    return stats + `<div class="empty"><div class="big">🧾</div><p>No expenses yet.<br>Tap <b>＋ Expense</b> to add the first one.</p></div>`;
  }
  let html = stats, day = null, open = false;
  for (const it of items) {
    if (it.d !== day) {
      if (open) html += '</div>';
      day = it.d;
      html += `<div class="day">${esc(fmtDate(day))}</div><div class="list">`;
      open = true;
    }
    if (it.k === 'e') {
      const e = it.x, [, emo] = catOf(e.category);
      const n = Object.keys(shareMap(e)).length;
      const how = e.splitMode === 'equal' ? (n === t.members.length ? 'split equally' : `split among ${n}`)
        : e.splitMode === 'shares' ? 'split by ratio' : 'exact split';
      html += `<button class="item" data-act="edit-expense" data-id="${e.id}"><span class="emoji">${emo}</span>
        <span class="main"><div class="t">${esc(e.desc)}</div><div class="s">${esc(nameOf(t, e.paidBy))} paid · ${how}</div></span>
        <span class="a">${fmt(e.amount)}</span></button>`;
    } else {
      const p = it.x;
      html += `<button class="item pay" data-act="edit-payment" data-id="${p.id}"><span class="emoji">💸</span>
        <span class="main"><div class="t">${esc(nameOf(t, p.from))} paid ${esc(nameOf(t, p.to))}</div><div class="s">Settlement${p.note ? ' · ' + esc(p.note) : ''}</div></span>
        <span class="a">${fmt(p.amount)}</span></button>`;
    }
  }
  if (open) html += '</div>';
  return html;
}

function tabBalances(t, c) {
  if (!t.members.length) return '<div class="empty"><p>No people on this trip yet.</p></div>';
  const rows = [...t.members].sort((a, b) => c.net[b.id] - c.net[a.id]).map(m => {
    const v = c.net[m.id];
    const pill = v > 0 ? `<span class="pill pos">gets ${fmt(v)}</span>` : v < 0 ? `<span class="pill neg">owes ${fmt(-v)}</span>` : '<span class="pill zero">settled</span>';
    return `<div class="bal-row">${avatar(t, m.id)}<span class="nm">${esc(m.name)}${t.cloud && t.me === m.id ? ' <span class="muted small">(you)</span>' : ''}</span>${pill}</div>`;
  }).join('');
  const plan = settleUp(c.net);
  const settle = plan.length ? plan.map(s => `<div class="settle-row">${avatar(t, s.from)}
      <span class="txt"><b>${esc(nameOf(t, s.from))}</b> pays <b>${esc(nameOf(t, s.to))}</b><br><span class="muted">${fmt(s.amount)}</span></span>
      <button class="btn outline small" data-act="settle" data-from="${s.from}" data-to="${s.to}" data-amount="${s.amount}">Mark paid</button></div>`).join('')
    : '<div class="settled">🎉 Everyone is settled up!</div>';
  return `<div class="card"><h3>Who owes what</h3>${rows}</div>
    <div class="card"><h3>Settle up (${plan.length} payment${plan.length === 1 ? '' : 's'})</h3>${settle}</div>
    <div class="btn-row"><button class="btn primary" data-act="share-summary">Share on WhatsApp</button>
      <button class="btn" data-act="add-payment">Record payment</button></div>`;
}

function tabSummary(t, c) {
  if (!t.expenses.length) return '<div class="empty"><div class="big">📊</div><p>The summary shows up once you add expenses.</p></div>';
  const cats = Object.entries(c.cat).sort((a, b) => b[1] - a[1]);
  const max = cats[0][1];
  const catHtml = cats.map(([k, v]) => {
    const [, emo, label] = catOf(k);
    return `<div class="cat-row"><div class="top"><span>${emo} ${label}</span><span><b>${fmt(v)}</b> <span class="muted small">${Math.round(v * 100 / c.total)}%</span></span></div>
      <div class="barbg"><div class="barfg" style="width:${(v * 100 / max).toFixed(1)}%"></div></div></div>`;
  }).join('');
  const rows = t.members.map(m => {
    const n = c.net[m.id];
    return `<tr><td>${esc(m.name)}</td><td>${fmt(c.paid[m.id])}</td><td>${fmt(c.share[m.id])}</td>
      <td class="${n > 0 ? 'pos-t' : n < 0 ? 'neg-t' : ''}">${n > 0 ? '+' : ''}${fmt(n)}</td></tr>`;
  }).join('');
  return `<div class="stats"><div class="stat"><div class="v">${fmt(c.total)}</div><div class="l">Trip total</div></div>
      <div class="stat"><div class="v">${t.expenses.length}</div><div class="l">Expenses</div></div></div>
    <div class="card"><h3>By category</h3>${catHtml}</div>
    <div class="card"><h3>By person</h3><table class="tbl"><thead><tr><th>Name</th><th>Paid</th><th>Share</th><th>Balance</th></tr></thead><tbody>${rows}</tbody></table>
      <p class="muted small">Paid = money they spent for the group. Share = their part of the expenses. Balance includes settlement payments.</p></div>`;
}

/* ============ Report ============ */
function fmtShort(s) {
  const [y, m, d] = String(s).split('-').map(Number);
  if (!y) return s;
  return new Date(y, m - 1, d).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).replace(/ /g, '-');
}
function natureOf(e) { const cat = catOf(e.category)[2]; return e.desc === cat ? cat : `${e.desc} (${cat})`; }
const byDateAsc = (a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : a.createdAt - b.createdAt);

/** All numbers the report needs, shared by the screen, print and Excel export. */
function reportData(t) {
  const c = computeTrip(t);
  const rows = [...t.expenses].sort(byDateAsc).map(e => ({ e, sm: shareMap(e) }));
  const settled = {};
  t.members.forEach(m => { settled[m.id] = 0; });
  t.payments.forEach(p => { settled[p.from] += p.amount; settled[p.to] -= p.amount; });
  return { c, rows, settled, payments: [...t.payments].sort(byDateAsc) };
}

function tabReport(t) {
  if (!t.expenses.length) return '<div class="empty"><div class="big">📋</div><p>The report shows up once you add expenses.</p></div>';
  const ms = t.members;
  const { c, rows, settled, payments } = reportData(t);
  const range = rows.length ? `${fmtShort(rows[0].e.date)} to ${fmtShort(rows[rows.length - 1].e.date)}` : '';
  const signed = v => (v > 0 ? '+' : '') + fmt(v);
  const cls = v => (v > 0 ? 'pos-t' : v < 0 ? 'neg-t' : '');

  const body = rows.map(({ e, sm }) => `<tr><td>${esc(fmtShort(e.date))}</td><td class="nature">${esc(natureOf(e))}</td>
    <td class="num">${fmt(e.amount)}</td><td>${esc(nameOf(t, e.paidBy))}</td>
    ${ms.map(m => `<td class="num">${sm[m.id] ? fmt(sm[m.id]) : '–'}</td>`).join('')}</tr>`).join('');

  const foot = `<tr class="tot"><td colspan="2">Total</td><td class="num">${fmt(c.total)}</td><td></td>${ms.map(m => `<td class="num">${fmt(c.share[m.id])}</td>`).join('')}</tr>
    <tr><td colspan="4">Amount paid by each person</td>${ms.map(m => `<td class="num">${fmt(c.paid[m.id])}</td>`).join('')}</tr>
    ${payments.length ? `<tr><td colspan="4">Settlements paid (+) / received (−)</td>${ms.map(m => `<td class="num">${settled[m.id] ? signed(settled[m.id]) : '–'}</td>`).join('')}</tr>` : ''}
    <tr class="tot"><td colspan="4">Balance: gets back (+) / owes (−)</td>${ms.map(m => `<td class="num ${cls(c.net[m.id])}">${signed(c.net[m.id])}</td>`).join('')}</tr>`;

  const payTable = payments.length ? `<h3 style="margin-top:18px">Settlement payments</h3><div class="report-wrap"><table class="rpt">
    <thead><tr><th>Date</th><th>Paid by</th><th>Paid to</th><th class="num">Amount</th><th>Note</th></tr></thead>
    <tbody>${payments.map(p => `<tr><td>${esc(fmtShort(p.date))}</td><td>${esc(nameOf(t, p.from))}</td><td>${esc(nameOf(t, p.to))}</td><td class="num">${fmt(p.amount)}</td><td>${esc(p.note || '')}</td></tr>`).join('')}</tbody></table></div>` : '';

  const plan = settleUp(c.net);
  const planHtml = `<h3 style="margin-top:18px">Still to settle</h3>${plan.length
    ? `<ul class="plan">${plan.map(s => `<li>${esc(nameOf(t, s.from))} pays ${esc(nameOf(t, s.to))} <b>${fmt(s.amount)}</b></li>`).join('')}</ul>`
    : '<p class="pos-t">Everyone is settled up.</p>'}`;

  return `<div class="btn-row no-print"><button class="btn primary" data-act="export-csv">Export to Excel</button>
      <button class="btn" data-act="print-report">Print / Save PDF</button></div>
    <div class="card report">
      <div class="report-title"><h2>${esc(t.name)} — Expense report</h2><div class="muted small">${esc(range)} · ${ms.length} people · ${rows.length} expenses</div></div>
      <div class="report-wrap"><table class="rpt">
        <thead><tr><th>Date</th><th>Nature of expense</th><th class="num">Total amount</th><th>Amount paid by</th>${ms.map(m => `<th class="num">${esc(m.name)}</th>`).join('')}</tr></thead>
        <tbody>${body}</tbody><tfoot>${foot}</tfoot></table></div>
      ${payTable}${planHtml}
      <p class="muted small no-print">Tip: swipe the table sideways to see everyone's share.</p>
    </div>`;
}

/* ============ Bottom sheet, toast, navigation ============ */
const sheet = $('#sheet'), sheetBody = $('#sheetBody');

function openSheet(html, onMount) {
  const wasOpen = !sheet.hidden;
  sheetBody.innerHTML = html;
  sheet.hidden = false;
  sheet.querySelector('.sheet').scrollTop = 0;
  if (!wasOpen) history.pushState({ sheet: 1 }, '');
  if (onMount) onMount(sheetBody);
}
function closeSheet() { if (!sheet.hidden) history.back(); }
function hideSheet() { sheet.hidden = true; sheetBody.innerHTML = ''; }

window.addEventListener('popstate', () => {
  if (!sheet.hidden) { hideSheet(); return; }
  if (ui.view === 'trip') { ui.view = 'home'; render(); window.scrollTo(0, 0); }
});

let toastTimer;
function toast(msg) {
  const el = $('#toast');
  el.textContent = msg; el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
}

function confirmSheet(title, msg, okLabel, onOk) {
  openSheet(`<h2>${esc(title)}</h2><p class="muted">${esc(msg)}</p>
    <div class="sheet-actions"><button class="btn ghost" data-close>Cancel</button><button class="btn danger" id="cOk">${esc(okLabel)}</button></div>`,
    root => { $('#cOk', root).onclick = onOk; });
}

/* ============ Trip editor ============ */
function tripSheet(trip) {
  const draft = { name: trip ? trip.name : '', members: trip ? trip.members.map(m => ({ ...m })) : [] };
  openSheet(`<h2>${trip ? 'Edit trip' : 'New trip'}</h2>
    <label class="field"><span>Trip name</span><input id="tName" placeholder="e.g. Goa 2026" maxlength="60"></label>
    <div class="field"><span>People on this trip</span><div id="mList"></div>
      <div class="row"><input id="mNew" placeholder="Add name (or several, comma separated)" enterkeyhint="enter" maxlength="200">
      <button class="btn primary small" id="mAdd" type="button">Add</button></div></div>
    ${!trip && Cloud.configured ? `<label class="check-row"><input type="checkbox" id="tShared" checked>
      <span><b>Share with friends</b><br><span class="muted small">Everyone can add expenses from their own phone. Needs internet to set up.</span></span></label>` : ''}
    <div class="sheet-actions"><button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="tSave">Save</button></div>`,
    root => {
      const nameIn = $('#tName', root), newIn = $('#mNew', root), list = $('#mList', root);
      nameIn.value = draft.name;
      const draw = () => {
        list.innerHTML = draft.members.length ? draft.members.map((m, i) =>
          `<div class="member-row"><input data-i="${i}" value="${esc(m.name)}" maxlength="40"><button class="icon danger" data-rm="${i}" type="button" aria-label="Remove">✕</button></div>`).join('')
          : '<p class="muted small">No one added yet.</p>';
      };
      draw();
      list.addEventListener('input', e => { const i = e.target.dataset.i; if (i != null) draft.members[i].name = e.target.value; });
      list.addEventListener('click', e => {
        const i = e.target.closest('[data-rm]')?.dataset.rm;
        if (i == null) return;
        const m = draft.members[i];
        if (trip && isUsed(trip, m.id)) { toast(`${m.name} is part of expenses, so can't be removed`); return; }
        draft.members.splice(i, 1); draw();
      });
      const add = () => {
        newIn.value.split(',').map(s => s.trim()).filter(Boolean).forEach(n => draft.members.push({ id: uid(), name: n.slice(0, 40) }));
        newIn.value = ''; draw();
      };
      $('#mAdd', root).onclick = () => { add(); newIn.focus(); };
      newIn.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); add(); } });
      if (!trip) setTimeout(() => nameIn.focus(), 250);

      $('#tSave', root).onclick = () => {
        add();
        const name = nameIn.value.trim();
        draft.members.forEach(m => { m.name = m.name.trim(); });
        if (!name) { toast('Give the trip a name'); nameIn.focus(); return; }
        if (draft.members.some(m => !m.name)) { toast('A person has an empty name'); return; }
        const lower = draft.members.map(m => m.name.toLowerCase());
        if (new Set(lower).size !== lower.length) { toast('Two people have the same name'); return; }
        if (trip) {
          trip.name = name; trip.members = draft.members;
          Data.saveMeta(trip);
          closeSheet(); render(); toast('Saved');
          return;
        }
        const shared = !!$('#tShared', root)?.checked;
        const t = { id: uid(), name, createdAt: Date.now(), members: draft.members, expenses: [], payments: [] };
        state.trips.push(t);
        ui.tripId = t.id; ui.tab = 'expenses';
        save();
        // close the sheet (replacing its history entry) and move into the new trip
        hideSheet();
        ui.view = 'trip';
        history.replaceState({ v: 'trip' }, '');
        render();
        if (shared) {
          toast('Setting up shared trip…');
          makeShared(t).then(ok => { render(); if (ok && t.members.length) whoSheet(t, true); });
        } else toast('Trip created');
      };
    });
}

/* ============ Shared-trip sheets: who are you, invite, join ============ */
function stamp(t, old) {
  const me = t.members.some(m => m.id === t.me) ? t.me : null;
  return old ? { addedBy: old.addedBy ?? null, editedBy: me, updatedAt: Date.now() } : { addedBy: me, updatedAt: Date.now() };
}

function whoLine(t, x) {
  if (!x || !t.cloud) return '';
  const parts = [];
  if (x.addedBy) parts.push(`Added by ${esc(nameOf(t, x.addedBy))}`);
  if (x.editedBy) parts.push(`last edited by ${esc(nameOf(t, x.editedBy))}`);
  return parts.length ? `<p class="muted small" style="margin:-8px 0 12px">${parts.join(' · ')}</p>` : '';
}

function maybeAskWho() {
  const t = curTrip();
  if (ui.view !== 'trip' || !t || !t.cloud || !t.loaded || !sheet.hidden) return;
  if (t.members.some(m => m.id === t.me) || ui.whoAsked[t.id]) return;
  whoSheet(t, false);
}

function whoSheet(t, thenInvite) {
  ui.whoAsked[t.id] = true;
  const done = msg => {
    save(); render(); toast(msg);
    if (thenInvite) inviteSheet(t); else closeSheet();
  };
  openSheet(`<h2>Who are you?</h2>
    <p class="muted small" style="margin-top:-8px">Pick your name in "${esc(t.name)}". It's used to show your balance and who added each expense.</p>
    ${t.members.map(m => `<button class="menu-item who" data-me="${m.id}">${avatar(t, m.id)}<span>${esc(m.name)}</span>${t.me === m.id ? '<span class="pos-t" style="margin-left:auto">✓</span>' : ''}</button>`).join('')}
    <div class="field" style="margin-top:14px"><span>Not on the list?</span>
      <div class="row"><input id="wNew" placeholder="Your name" maxlength="40"><button class="btn primary small" id="wAdd" type="button">Add me</button></div></div>
    <div class="sheet-actions"><button class="btn ghost" data-close>Later</button></div>`,
    root => {
      root.querySelectorAll('[data-me]').forEach(b => { b.onclick = () => { t.me = b.dataset.me; done(`Hi ${nameOf(t, t.me)}!`); }; });
      $('#wAdd', root).onclick = () => {
        const n = $('#wNew', root).value.trim();
        if (!n) { toast('Type your name'); return; }
        if (t.members.some(m => m.name.toLowerCase() === n.toLowerCase())) { toast('That name is already on the list — tap it above'); return; }
        const m = { id: uid(), name: n.slice(0, 40) };
        t.members.push(m); t.me = m.id;
        Data.addMember(t, m);
        done(`Welcome, ${n}!`);
      };
    });
}

function inviteSheet(t) {
  const link = inviteLink(t);
  const msg = `Join our trip "${t.name}" on ChaloSplit to add and see expenses:\n${link}\n\n` +
    `iPhone: open the link in Safari → Share → Add to Home Screen, then open the app → Join a friend's trip → paste this link.\n` +
    `Android: open the link in Chrome → ⋮ → Install app.`;
  openSheet(`<h2>Invite friends</h2>
    <p class="muted small" style="margin-top:-8px">Anyone with this link can see and edit "${esc(t.name)}". Share it only with your group.</p>
    <div class="linkbox">${esc(link)}</div>
    <div class="btn-row" style="margin-top:12px"><button class="btn primary" id="iShare">Send on WhatsApp</button><button class="btn" id="iCopy">Copy link</button></div>
    <div class="sheet-actions"><button class="btn ghost" data-close>Done</button></div>`,
    root => {
      $('#iShare', root).onclick = () => shareText(msg);
      $('#iCopy', root).onclick = async () => {
        try { await navigator.clipboard.writeText(link); toast('Link copied'); } catch (e) { toast('Press and hold the link to copy it'); }
      };
    });
}

function joinSheet() {
  openSheet(`<h2>Join a friend's trip</h2>
    <p class="muted small" style="margin-top:-8px">Paste the invite link (or code) your friend sent you.</p>
    <label class="field"><input id="jCode" placeholder="https://…#join=… or code" autocomplete="off" autocapitalize="off" spellcheck="false"></label>
    <div class="sheet-actions"><button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="jGo">Join</button></div>`,
    root => {
      const inp = $('#jCode', root);
      setTimeout(() => inp.focus(), 250);
      $('#jGo', root).onclick = () => {
        const code = parseJoinCode(inp.value);
        if (!code) { toast("That doesn't look like an invite link"); return; }
        hideSheet();
        history.replaceState({ v: 'trip' }, '');
        ui.view = 'trip';
        joinTrip(code);
      };
    });
}

/* ============ Expense editor ============ */
function expenseSheet(eid) {
  const t = curTrip();
  const ms = t.members;
  const e = eid ? t.expenses.find(x => x.id === eid) : null;
  const d = {
    amount: e ? paiseToInput(e.amount) : '',
    desc: e ? e.desc : '',
    category: e ? e.category : 'food',
    paidBy: e ? e.paidBy : (ms.some(m => m.id === ui.lastPayer) ? ui.lastPayer : ms.some(m => m.id === t.me) ? t.me : ms[0].id),
    date: e ? e.date : today(),
    mode: e ? e.splitMode : 'equal',
    eq: {}, shares: {}, exact: {},
  };
  ms.forEach(m => { d.eq[m.id] = true; d.shares[m.id] = '1'; d.exact[m.id] = ''; });
  if (e) {
    if (e.splitMode === 'equal') ms.forEach(m => { d.eq[m.id] = !!e.split[m.id]; });
    else if (e.splitMode === 'shares') ms.forEach(m => { d.shares[m.id] = e.split[m.id] ? String(e.split[m.id]) : '0'; });
    else ms.forEach(m => { d.exact[m.id] = e.split[m.id] ? paiseToInput(e.split[m.id]) : ''; });
  }

  const build = () => {
    let amount = toPaise(d.amount);
    const split = {};
    let exactSum = 0;
    if (d.mode === 'equal') ms.forEach(m => { if (d.eq[m.id]) split[m.id] = 1; });
    else if (d.mode === 'shares') ms.forEach(m => { const v = parseFloat(d.shares[m.id]); if (v > 0) split[m.id] = Math.round(v * 100) / 100; });
    else {
      ms.forEach(m => { const v = toPaise(d.exact[m.id]); if (v > 0) { split[m.id] = v; exactSum += v; } });
      if (!(amount > 0) && exactSum > 0) amount = exactSum;
    }
    return { amount, split, exactSum };
  };

  openSheet(`<h2>${e ? 'Edit expense' : 'Add expense'}</h2>${whoLine(t, e)}
    <div class="amount-input"><span>₹</span><input id="eAmt" inputmode="decimal" placeholder="0" autocomplete="off"></div>
    <label class="field"><span>What was it for?</span><input id="eDesc" placeholder="e.g. Dinner at the beach shack" maxlength="80"></label>
    <div class="field"><span>Category</span><div class="chips" id="eCat">${CATS.map(c =>
      `<button type="button" class="chip" data-cat="${c[0]}">${c[1]} ${c[2]}</button>`).join('')}</div></div>
    <div class="grid2"><label class="field"><span>Paid by</span><select id="ePaid">${ms.map(m =>
      `<option value="${m.id}">${esc(m.name)}</option>`).join('')}</select></label>
      <label class="field"><span>Date</span><input type="date" id="eDate"></label></div>
    <div class="field"><span>Split</span><div class="seg" id="eMode">
      <button type="button" data-mode="equal">Equally</button><button type="button" data-mode="shares">By ratio</button><button type="button" data-mode="exact">Exact ₹</button></div></div>
    <div id="eSplit"></div><div class="split-foot" id="eFoot"></div>
    <div class="sheet-actions">${e ? '<button class="btn danger-ghost" id="eDel" type="button">Delete</button>' : ''}
      <button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="eSave">Save</button></div>`,
    root => {
      const amtIn = $('#eAmt', root), descIn = $('#eDesc', root), split = $('#eSplit', root), foot = $('#eFoot', root);
      amtIn.value = d.amount; descIn.value = d.desc;
      $('#ePaid', root).value = d.paidBy;
      $('#eDate', root).value = d.date;

      const paintCats = () => root.querySelectorAll('#eCat .chip').forEach(b => b.classList.toggle('on', b.dataset.cat === d.category));
      const paintMode = () => root.querySelectorAll('#eMode button').forEach(b => b.classList.toggle('on', b.dataset.mode === d.mode));
      paintCats(); paintMode();

      const drawSplit = () => {
        let h = '';
        if (d.mode === 'equal') {
          h = `<div class="split-head"><button type="button" data-all="1">Select all</button><button type="button" data-all="0">None</button></div>` +
            ms.map(m => `<label class="split-row"><input type="checkbox" data-m="${m.id}" ${d.eq[m.id] ? 'checked' : ''}>
              <span class="nm">${esc(m.name)}</span><span class="amt" data-p="${m.id}"></span></label>`).join('');
        } else if (d.mode === 'shares') {
          h = `<p class="muted small" style="margin:0 0 4px">Set how many shares each person pays. E.g. a couple = 2, one person = 1, not included = 0.</p>` +
            ms.map(m => `<div class="split-row"><span class="nm">${esc(m.name)}</span>
              <div class="stepper"><button type="button" data-step="-1" data-for="${m.id}">−</button>
              <input data-m="${m.id}" inputmode="decimal" value="${esc(d.shares[m.id])}">
              <button type="button" data-step="1" data-for="${m.id}">+</button></div><span class="amt" data-p="${m.id}"></span></div>`).join('');
        } else {
          h = `<p class="muted small" style="margin:0 0 4px">Enter each person's amount. Leave blank for people not included.</p>` +
            ms.map(m => `<div class="split-row"><span class="nm">${esc(m.name)}</span>
              <div class="money"><span>₹</span><input data-m="${m.id}" inputmode="decimal" placeholder="0" value="${esc(d.exact[m.id])}"></div></div>`).join('');
        }
        split.innerHTML = h;
        update();
      };

      const update = () => {
        const b = build();
        const sm = b.amount > 0 ? shareMap({ amount: b.amount, split: b.split, splitMode: d.mode }) : {};
        split.querySelectorAll('[data-p]').forEach(el => { const v = sm[el.dataset.p]; el.textContent = v ? fmt(v) : ''; });
        foot.className = 'split-foot';
        const n = Object.keys(b.split).length;
        if (d.mode === 'equal') {
          foot.textContent = !n ? 'Select at least one person' : b.amount > 0 ? `${fmt(Math.round(b.amount / n))} each · ${n} ${n === 1 ? 'person' : 'people'}` : `${n} ${n === 1 ? 'person' : 'people'} selected`;
          if (!n) foot.classList.add('bad');
        } else if (d.mode === 'shares') {
          const W = Object.values(b.split).reduce((s, v) => s + v, 0);
          foot.textContent = n ? `Total ${Math.round(W * 100) / 100} shares among ${n} ${n === 1 ? 'person' : 'people'}` : 'Give at least one person a share';
          if (!n) foot.classList.add('bad');
        } else {
          const total = toPaise(d.amount);
          if (!(total > 0)) foot.textContent = b.exactSum ? `Total will be ${fmt(b.exactSum)}` : 'Enter amounts per person';
          else {
            const left = total - b.exactSum;
            foot.textContent = left === 0 ? `✓ Adds up to ${fmt(total)}` : left > 0 ? `${fmt(left)} left to assign (of ${fmt(total)})` : `Over by ${fmt(-left)} (total is ${fmt(total)})`;
            foot.classList.add(left === 0 ? 'good' : 'bad');
          }
        }
      };

      amtIn.addEventListener('input', () => { d.amount = amtIn.value; update(); });
      descIn.addEventListener('input', () => { d.desc = descIn.value; });
      $('#ePaid', root).addEventListener('change', ev => { d.paidBy = ev.target.value; });
      $('#eDate', root).addEventListener('change', ev => { d.date = ev.target.value; });
      $('#eCat', root).addEventListener('click', ev => { const c = ev.target.closest('[data-cat]'); if (c) { d.category = c.dataset.cat; paintCats(); } });
      $('#eMode', root).addEventListener('click', ev => { const b = ev.target.closest('[data-mode]'); if (b) { d.mode = b.dataset.mode; paintMode(); drawSplit(); } });

      split.addEventListener('input', ev => {
        const id = ev.target.dataset.m; if (!id) return;
        if (d.mode === 'equal') d.eq[id] = ev.target.checked;
        else if (d.mode === 'shares') d.shares[id] = ev.target.value;
        else d.exact[id] = ev.target.value;
        update();
      });
      split.addEventListener('change', ev => { if (d.mode === 'equal' && ev.target.dataset.m) { d.eq[ev.target.dataset.m] = ev.target.checked; update(); } });
      split.addEventListener('click', ev => {
        const all = ev.target.closest('[data-all]');
        if (all) { ms.forEach(m => { d.eq[m.id] = all.dataset.all === '1'; }); drawSplit(); return; }
        const st = ev.target.closest('[data-step]');
        if (st) {
          const id = st.dataset.for;
          const v = Math.max(0, (parseFloat(d.shares[id]) || 0) + Number(st.dataset.step));
          d.shares[id] = String(v);
          split.querySelector(`input[data-m="${id}"]`).value = d.shares[id];
          update();
        }
      });
      drawSplit();
      if (!e) setTimeout(() => amtIn.focus(), 250);

      if (e) $('#eDel', root).onclick = () => confirmSheet('Delete expense?', `"${e.desc}" (${fmt(e.amount)}) will be removed.`, 'Delete', () => {
        Data.remove(t, 'expenses', e.id);
        closeSheet(); render(); toast('Expense deleted');
      });

      $('#eSave', root).onclick = () => {
        const b = build();
        if (!(b.amount > 0)) { toast('Enter the amount'); amtIn.focus(); return; }
        if (b.amount > 1e11) { toast('That amount looks too large'); return; }
        if (!Object.keys(b.split).length) { toast('Choose who shares this expense'); return; }
        if (d.mode === 'exact' && b.exactSum !== b.amount) {
          const left = b.amount - b.exactSum;
          toast(left > 0 ? `Exact amounts are ${fmt(left)} short of the total` : `Exact amounts are ${fmt(-left)} over the total`);
          return;
        }
        const obj = {
          id: e ? e.id : uid(),
          desc: d.desc.trim() || catOf(d.category)[2],
          amount: b.amount, category: d.category, paidBy: d.paidBy,
          date: d.date || today(), splitMode: d.mode, split: b.split,
          createdAt: e ? e.createdAt : Date.now(),
          ...stamp(t, e),
        };
        ui.lastPayer = d.paidBy;
        Data.put(t, 'expenses', obj);
        closeSheet(); render(); toast(e ? 'Expense updated' : 'Expense added');
      };
    });
}

/* ============ Payment (settlement) editor ============ */
function paymentSheet(pid, preset) {
  const t = curTrip();
  const ms = t.members;
  const p = pid ? t.payments.find(x => x.id === pid) : null;
  const opts = ms.map(m => `<option value="${m.id}">${esc(m.name)}</option>`).join('');
  openSheet(`<h2>${p ? 'Edit payment' : 'Record a payment'}</h2>${whoLine(t, p)}
    <p class="muted small" style="margin-top:-8px">Use this when someone pays back a friend (cash, UPI, etc.).</p>
    <div class="grid2"><label class="field"><span>Who paid</span><select id="pFrom">${opts}</select></label>
      <label class="field"><span>To whom</span><select id="pTo">${opts}</select></label></div>
    <div class="amount-input"><span>₹</span><input id="pAmt" inputmode="decimal" placeholder="0" autocomplete="off"></div>
    <div class="grid2"><label class="field"><span>Date</span><input type="date" id="pDate"></label>
      <label class="field"><span>Note (optional)</span><input id="pNote" placeholder="e.g. UPI" maxlength="60"></label></div>
    <div class="sheet-actions">${p ? '<button class="btn danger-ghost" id="pDel" type="button">Delete</button>' : ''}
      <button class="btn ghost" data-close>Cancel</button><button class="btn primary" id="pSave">Save</button></div>`,
    root => {
      const src = p || preset || {};
      $('#pFrom', root).value = src.from || ms[0].id;
      $('#pTo', root).value = src.to || (ms[1] || ms[0]).id;
      $('#pAmt', root).value = src.amount ? paiseToInput(Number(src.amount)) : '';
      $('#pDate', root).value = (p && p.date) || today();
      $('#pNote', root).value = (p && p.note) || '';
      if (p) $('#pDel', root).onclick = () => confirmSheet('Delete payment?', `${nameOf(t, p.from)} → ${nameOf(t, p.to)} (${fmt(p.amount)}) will be removed.`, 'Delete', () => {
        Data.remove(t, 'payments', p.id);
        closeSheet(); render(); toast('Payment deleted');
      });
      $('#pSave', root).onclick = () => {
        const from = $('#pFrom', root).value, to = $('#pTo', root).value, amount = toPaise($('#pAmt', root).value);
        if (from === to) { toast('Payer and receiver must be different'); return; }
        if (!(amount > 0)) { toast('Enter the amount'); return; }
        const obj = { id: p ? p.id : uid(), from, to, amount, date: $('#pDate', root).value || today(), note: $('#pNote', root).value.trim(), createdAt: p ? p.createdAt : Date.now(), ...stamp(t, p) };
        Data.put(t, 'payments', obj);
        closeSheet(); render(); toast('Payment recorded');
      };
    });
}

/* ============ Sharing & export ============ */
function summaryText(t) {
  const c = computeTrip(t);
  const lines = [`*${t.name}* — trip expenses`, `Total: *${fmt(c.total)}* (${t.expenses.length} expenses)`, ''];
  if (c.total > 0) {
    lines.push('*Category-wise*');
    Object.entries(c.cat).sort((a, b) => b[1] - a[1]).forEach(([k, v]) => lines.push(`${catOf(k)[1]} ${catOf(k)[2]}: ${fmt(v)}`));
    lines.push('');
  }
  lines.push('*Each person — paid / share*');
  t.members.forEach(m => lines.push(`• ${m.name}: ${fmt(c.paid[m.id])} / ${fmt(c.share[m.id])}`));
  lines.push('');
  const plan = settleUp(c.net);
  if (plan.length) {
    lines.push('*To settle up*');
    plan.forEach(s => lines.push(`➡️ ${nameOf(t, s.from)} pays ${nameOf(t, s.to)} *${fmt(s.amount)}*`));
  } else lines.push('✅ Everyone is settled up!');
  return lines.join('\n');
}

async function shareText(text) {
  if (navigator.share) {
    try { await navigator.share({ text }); return; } catch (e) { if (e.name === 'AbortError') return; }
  }
  try { await navigator.clipboard.writeText(text); toast('Summary copied — paste it in WhatsApp'); return; } catch (e) { /* fall through */ }
  openSheet(`<h2>Trip summary</h2><p class="muted small">Copy this text and paste it in WhatsApp.</p>
    <textarea style="width:100%;height:300px;font:inherit;font-size:14px;padding:10px;border-radius:12px;border:1.5px solid var(--line);background:var(--bg);color:var(--text)">${esc(text)}</textarea>
    <div class="sheet-actions"><button class="btn primary" data-close>Done</button></div>`);
}

async function shareFile(name, content, mime) {
  const blob = new Blob([content], { type: mime });
  const touch = matchMedia('(pointer: coarse)').matches;
  if (touch && navigator.canShare) {
    try {
      const file = new File([blob], name, { type: mime });
      if (navigator.canShare({ files: [file] })) { await navigator.share({ files: [file], title: name }); return; }
    } catch (e) { if (e.name === 'AbortError') return; }
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  toast('File downloaded');
}

const fileSafe = s => s.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '_') || 'trip';
const csvCell = v => { const s = String(v ?? ''); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };

function exportCSV(t) {
  const ms = t.members;
  const { c, rows: lines, settled, payments } = reportData(t);
  const rows = [[`${t.name} - Expense report`], []];
  rows.push(['Date', 'Nature of expense', 'Total amount', 'Amount paid by', ...ms.map(m => m.name)]);
  lines.forEach(({ e, sm }) => rows.push([fmtShort(e.date), natureOf(e), plain(e.amount), nameOf(t, e.paidBy),
    ...ms.map(m => (sm[m.id] ? plain(sm[m.id]) : '0.00'))]));
  rows.push(['Total', '', plain(c.total), '', ...ms.map(m => plain(c.share[m.id]))]);
  rows.push([]);
  rows.push(['Amount paid by each person', '', '', '', ...ms.map(m => plain(c.paid[m.id]))]);
  if (payments.length) rows.push(['Settlements paid (+) / received (-)', '', '', '', ...ms.map(m => plain(settled[m.id]))]);
  rows.push(['Balance: gets back (+) / owes (-)', '', '', '', ...ms.map(m => plain(c.net[m.id]))]);
  if (payments.length) {
    rows.push([], ['Settlement payments'], ['Date', 'Paid by', 'Paid to', 'Amount', 'Note']);
    payments.forEach(p => rows.push([fmtShort(p.date), nameOf(t, p.from), nameOf(t, p.to), plain(p.amount), p.note || '']));
  }
  rows.push([], ['Still to settle']);
  const plan = settleUp(c.net);
  if (plan.length) plan.forEach(s => rows.push([`${nameOf(t, s.from)} pays ${nameOf(t, s.to)}`, '', plain(s.amount)]));
  else rows.push(['Everyone is settled up']);
  const csv = '﻿' + rows.map(r => r.map(csvCell).join(',')).join('\r\n');
  shareFile(`${fileSafe(t.name)}_report.csv`, csv, 'text/csv');
}

function backupTrip(t) {
  shareFile(`${fileSafe(t.name)}_backup.json`, JSON.stringify({ app: 'tripsplit', version: 1, exportedAt: new Date().toISOString(), trip: t }, null, 1), 'application/json');
}

function validTrip(t) {
  const isInt = n => Number.isInteger(n) && n >= 0;
  if (!t || typeof t.name !== 'string' || !Array.isArray(t.members) || !Array.isArray(t.expenses)) return false;
  if (!t.members.every(m => m && typeof m.id === 'string' && typeof m.name === 'string')) return false;
  const ids = new Set(t.members.map(m => m.id));
  if (!t.expenses.every(e => e && isInt(e.amount) && ids.has(e.paidBy) && e.split && typeof e.split === 'object' &&
    ['equal', 'shares', 'exact'].includes(e.splitMode) && Object.entries(e.split).every(([k, v]) => ids.has(k) && typeof v === 'number' && v >= 0))) return false;
  t.payments = Array.isArray(t.payments) ? t.payments : [];
  return t.payments.every(p => p && isInt(p.amount) && ids.has(p.from) && ids.has(p.to));
}

$('#importFile').addEventListener('change', async ev => {
  const f = ev.target.files[0]; ev.target.value = '';
  if (!f) return;
  try {
    const data = JSON.parse(await f.text());
    const t = data.trip || data;
    if (!validTrip(t)) throw new Error('bad');
    t.expenses.forEach(e => { e.id = e.id || uid(); e.desc = String(e.desc || 'Expense'); e.category = catOf(e.category)[0]; e.date = String(e.date || today()); e.createdAt = Number(e.createdAt) || Date.now(); });
    t.payments.forEach(p => { p.id = p.id || uid(); p.date = String(p.date || today()); p.note = String(p.note || ''); p.createdAt = Number(p.createdAt) || Date.now(); });
    t.cloud = false; delete t.ownerUid; delete t.me; delete t.loaded;
    if (state.trips.some(x => x.id === t.id) || !t.id) { t.id = uid(); t.name += ' (imported)'; }
    t.createdAt = Date.now();
    state.trips.push(t); save(); render(); toast(`Imported "${t.name}"`);
  } catch (e) { toast('That file is not a valid ChaloSplit backup'); }
});

/* ============ Menus ============ */
function tripMenu() {
  const t = curTrip();
  const owner = !t.cloud || t.ownerUid === Cloud.uid;
  const shareItems = t.cloud
    ? `<button class="menu-item" data-act="invite"><span class="ic">🔗</span>Invite friends</button>
       <button class="menu-item" data-act="change-me"><span class="ic">🙋</span>Change who I am</button>`
    : Cloud.configured ? '<button class="menu-item" data-act="share-cloud"><span class="ic">👥</span>Share with friends (live)</button>' : '';
  openSheet(`<h2>${esc(t.name)}</h2>${shareItems}
    <button class="menu-item" data-act="edit-trip"><span class="ic">✏️</span>Edit trip name & people</button>
    <button class="menu-item" data-act="share-summary"><span class="ic">💬</span>Share summary (WhatsApp)</button>
    <button class="menu-item" data-act="export-csv"><span class="ic">📊</span>Export to Excel (CSV)</button>
    <button class="menu-item" data-act="backup"><span class="ic">💾</span>Backup this trip (to move to another phone)</button>
    <button class="menu-item danger" data-act="delete-trip"><span class="ic">🗑️</span>${owner ? 'Delete trip' : 'Remove trip from this phone'}</button>`);
}

function homeMenu() {
  openSheet(`<h2>ChaloSplit</h2>
    ${Cloud.configured ? '<button class="menu-item" data-act="join"><span class="ic">🔗</span>Join a friend\'s trip</button>' : ''}
    <button class="menu-item" data-act="import"><span class="ic">📥</span>Import a trip backup</button>
    <button class="menu-item" data-act="help"><span class="ic">❓</span>How to use & install</button>`);
}

function helpSheet() {
  openSheet(`<h2>How to use</h2><div class="help">
    <ol><li>Create a trip and add everyone's names.</li>
    <li>Add each expense: amount, who paid, and how to split it:
      <ul><li><b>Equally</b> among the people you tick</li><li><b>By ratio</b>, e.g. a couple = 2 shares</li><li><b>Exact ₹</b> for each person</li></ul></li>
    <li>Open <b>Balances</b> to see who owes whom, in the fewest payments. Tap <b>Mark paid</b> when someone pays.</li>
    <li>Share the summary on WhatsApp or export to Excel.</li></ol>
    <p><b>Install on iPhone:</b> open the link in Safari → Share → Add to Home Screen.<br>
    <b>Install on Android:</b> open in Chrome → menu ⋮ → Install app.</p>
    <p class="muted small">Your data is saved only on this phone (works offline). Use <b>Backup this trip</b> to keep a copy or move it to another phone.</p></div>
    <div class="sheet-actions"><button class="btn primary" data-close>Got it</button></div>`);
}

/* ============ Actions (event delegation) ============ */
const ACTIONS = {
  'new-trip': () => tripSheet(null),
  'open-trip': d => { ui.tripId = d.id; ui.view = 'trip'; ui.tab = 'expenses'; history.pushState({ v: 'trip' }, ''); render(); window.scrollTo(0, 0); maybeAskWho(); },
  'back': () => history.back(),
  'tab': d => { ui.tab = d.tab; render(); window.scrollTo(0, 0); },
  'add-expense': () => {
    const t = curTrip();
    if (t.members.length < 1) { tripSheet(t); toast('Add people first'); return; }
    expenseSheet(null);
  },
  'edit-expense': d => expenseSheet(d.id),
  'edit-payment': d => paymentSheet(d.id),
  'add-payment': () => { if (curTrip().members.length < 2) { toast('Need at least 2 people'); return; } paymentSheet(null); },
  'settle': d => paymentSheet(null, { from: d.from, to: d.to, amount: d.amount }),
  'trip-menu': tripMenu,
  'home-menu': homeMenu,
  'edit-trip': () => tripSheet(curTrip()),
  'share-summary': () => { const t = curTrip(); if (!sheet.hidden) closeSheet(); shareText(summaryText(t)); },
  'export-csv': () => { const t = curTrip(); if (!sheet.hidden) closeSheet(); exportCSV(t); },
  'backup': () => { const t = curTrip(); if (!sheet.hidden) closeSheet(); backupTrip(t); },
  'delete-trip': () => {
    const t = curTrip();
    const owner = !t.cloud || t.ownerUid === Cloud.uid;
    const leave = msg => {
      removeTripLocally(t.id); // hides the sheet and goes home
      ui.tripId = null;
      history.go(-2); // pop sheet + trip entries
      toast(msg);
    };
    if (!owner) {
      confirmSheet('Remove from this phone?', `"${t.name}" stays shared with your friends. You can join again with the invite link.`, 'Remove', () => leave('Removed from this phone'));
      return;
    }
    confirmSheet('Delete trip?', `"${t.name}" and all its ${t.expenses.length} expenses will be permanently deleted${t.cloud ? ' for everyone in the trip' : ' from this phone'}.`, 'Delete trip', () => {
      if (t.cloud) deleteSharedTrip(t);
      leave('Trip deleted');
    });
  },
  'join': () => joinSheet(),
  'invite': () => inviteSheet(curTrip()),
  'change-me': () => whoSheet(curTrip(), false),
  'share-cloud': () => {
    const t = curTrip();
    if (t.members.length < 2) { toast('Add people to the trip first'); return; }
    toast('Setting up shared trip…');
    makeShared(t).then(ok => {
      if (!ok) return;
      render();
      if (t.members.some(m => m.id === t.me)) inviteSheet(t); else whoSheet(t, true);
    });
  },
  'import': () => { if (!sheet.hidden) closeSheet(); $('#importFile').click(); },
  'help': helpSheet,
  'print-report': () => window.print(),
  'close-banner': () => { localStorage.setItem('tripsplit.bannerClosed', '1'); render(); },
};

document.addEventListener('click', ev => {
  if (ev.target.closest('[data-close]')) { closeSheet(); return; }
  const el = ev.target.closest('[data-act]');
  if (!el) return;
  const fn = ACTIONS[el.dataset.act];
  if (fn) fn(el.dataset, el);
});

/* ============ Boot ============ */
const joinFromLink = parseJoinCode(location.hash);
history.replaceState({ v: 'home' }, '', location.pathname + location.search); // drop #join=… from the address
render();
if (joinFromLink) joinTrip(joinFromLink);
cloudInit();
window.addEventListener('online', render);
window.addEventListener('offline', render);
if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
}
