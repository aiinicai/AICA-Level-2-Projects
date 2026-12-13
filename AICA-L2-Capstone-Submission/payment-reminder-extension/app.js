import * as pdfjsLib from './lib/pdf.min.js';
import { parsePdfItems, parseCsv, groupByMobile, buildMessage, titleCase, inr } from './parser.js';

pdfjsLib.GlobalWorkerOptions.workerSrc = new URL('./lib/pdf.worker.min.js', import.meta.url).href;

const DEFAULT_TEMPLATE = `Dear {name},

Greetings from {firm}.

This is a gentle reminder that {amount} is pending towards our professional fees.

Kindly arrange the payment at your earliest convenience. If you have already made the payment, please share the details so we can update our records.

Thank you.`;

const DEFAULT_SETTINGS = { firm: '', template: DEFAULT_TEMPLATE, mode: 'app', gap: 20 };

// ---------- storage (chrome.storage.local, with localStorage fallback for testing) ----------
const hasChrome = typeof chrome !== 'undefined' && chrome.storage && chrome.storage.local;
async function load(key, fallback) {
  try {
    if (hasChrome) {
      const r = await chrome.storage.local.get(key);
      return r[key] ?? fallback;
    }
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
}
async function save(key, value) {
  try {
    if (hasChrome) await chrome.storage.local.set({ [key]: value });
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {}
}

// ---------- state ----------
let settings = { ...DEFAULT_SETTINGS };
let contacts = {}; // { CLIENT NAME: { mobile, callAs } } remembered between uploads
let sent = {};     // { entryKey: ISO timestamp }
let entries = [];
let cooldownUntil = 0;
let waTabId = null;

const $ = (id) => document.getElementById(id);
const clientKey = (name) => name.toUpperCase().replace(/\s+/g, ' ').trim();
const entryKey = (e) => e.parts.map((p) => clientKey(p.name)).sort().join('|');
const validMobile = (m) => /^[6-9]\d{9}$/.test(m);

function fmtDate(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) + ', ' +
    d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
}
function sentRecently(e) {
  const t = sent[entryKey(e)];
  return t && Date.now() - new Date(t).getTime() < 7 * 24 * 3600 * 1000; // within this cycle
}

// ---------- settings panel ----------
async function initSettings() {
  settings = { ...DEFAULT_SETTINGS, ...(await load('settings', {})) };
  contacts = await load('contacts', {});
  sent = await load('sent', {});
  $('firm').value = settings.firm;
  $('mode').value = settings.mode;
  $('gap').value = settings.gap;
  $('template').value = settings.template;
  if (!settings.firm) $('settings').hidden = false;

  const onChange = () => {
    settings.firm = $('firm').value.trim();
    settings.mode = $('mode').value;
    settings.gap = Math.max(0, Number($('gap').value) || 0);
    settings.template = $('template').value;
    save('settings', settings);
    render();
  };
  ['firm', 'mode', 'gap', 'template'].forEach((id) => $(id).addEventListener('input', onChange));
  $('settingsBtn').onclick = () => ($('settings').hidden = !$('settings').hidden);
  $('resetTemplate').onclick = () => { $('template').value = DEFAULT_TEMPLATE; onChange(); };
  $('clearSent').onclick = () => {
    if (!confirm('Clear the "sent" mark from every client? Use this when you start a new reminder round.')) return;
    sent = {};
    save('sent', sent);
    render();
  };
}

// ---------- file loading ----------
async function readPdf(buf) {
  const doc = await pdfjsLib.getDocument({ data: new Uint8Array(buf) }).promise;
  const items = [];
  for (let p = 1; p <= doc.numPages; p++) {
    const tc = await (await doc.getPage(p)).getTextContent();
    for (const it of tc.items) items.push({ str: it.str, x: it.transform[4], y: it.transform[5], page: p });
  }
  return parsePdfItems(items);
}

async function handleFile(file) {
  $('error').hidden = true;
  try {
    const isCsv = /\.csv$/i.test(file.name) || file.type === 'text/csv';
    const rows = isCsv ? parseCsv(await file.text()) : await readPdf(await file.arrayBuffer());
    if (!rows.length) throw new Error('No client rows found in this file.');
    // Fill in numbers/names remembered from earlier rounds.
    for (const r of rows) {
      const c = contacts[clientKey(r.name)];
      if (!r.mobile && c?.mobile) { r.mobile = c.mobile; r.mobileRemembered = true; }
      r.include = true;
    }
    entries = groupByMobile(rows).map((e) => ({ ...e, customMsg: null, skipped: false }));
    for (const e of entries) {
      if (e.parts.length === 1) e.displayName = contacts[clientKey(e.parts[0].name)]?.callAs || '';
    }
    $('drop').classList.add('compact');
    $('drop').querySelector('strong').textContent = `Loaded: ${file.name}`;
    $('drop').querySelector('span').innerHTML = 'Drop a new file to replace, or <button id="pick2" class="link">choose another</button>';
    $('pick2').onclick = () => $('file').click();
    render();
  } catch (err) {
    console.error(err);
    $('error').textContent = 'Could not read this file: ' + err.message;
    $('error').hidden = false;
  }
}

function initDrop() {
  const drop = $('drop');
  $('pick').onclick = () => $('file').click();
  $('file').onchange = (e) => e.target.files[0] && handleFile(e.target.files[0]);
  drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
  drop.addEventListener('dragleave', () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    drop.classList.remove('over');
    const f = e.dataTransfer.files[0];
    if (f) handleFile(f);
  });
  // Don't let a missed drop open the PDF in the tab.
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());
}

// ---------- sending ----------
function messageFor(e) {
  return e.customMsg ?? buildMessage(settings.template, e, settings.firm);
}

async function openChat(mobile, text) {
  const phone = '91' + mobile;
  const enc = encodeURIComponent(text);
  if (settings.mode === 'app') {
    const a = document.createElement('a');
    a.href = `whatsapp://send?phone=${phone}&text=${enc}`;
    a.click();
    return;
  }
  const url = `https://web.whatsapp.com/send?phone=${phone}&text=${enc}`;
  if (hasChrome && chrome.tabs) {
    try {
      if (waTabId !== null) {
        await chrome.tabs.update(waTabId, { url, active: true });
        return;
      }
    } catch { waTabId = null; }
    const t = await chrome.tabs.create({ url, active: true });
    waTabId = t.id;
  } else {
    window.open(url, 'whatsapp');
  }
}

async function send(e) {
  if (Date.now() < cooldownUntil) return;
  const mobile = e.parts[0].mobile;
  if (!validMobile(mobile)) { alert('Please enter a valid 10-digit mobile number first.'); return; }
  if (!e.parts.some((p) => p.include)) { alert('No client is selected in this reminder.'); return; }
  await openChat(mobile, messageFor(e));
  sent[entryKey(e)] = new Date().toISOString();
  save('sent', sent);
  if (settings.gap > 0) cooldownUntil = Date.now() + settings.gap * 1000;
  render();
  tickCooldown();
}

let cdTimer = null;
function tickCooldown() {
  clearInterval(cdTimer);
  const update = () => {
    const left = Math.ceil((cooldownUntil - Date.now()) / 1000);
    const n = $('gapNotice');
    if (left > 0) {
      n.hidden = false;
      n.textContent = `Press Send in WhatsApp now. The next reminder unlocks in ${left}s.`;
      document.querySelectorAll('button.send, #sendNext').forEach((b) => (b.disabled = true));
    } else {
      n.hidden = true;
      clearInterval(cdTimer);
      render();
    }
  };
  update();
  cdTimer = setInterval(update, 1000);
}

function nextUnsent() {
  return entries.find((e) => !e.skipped && !sentRecently(e) && validMobile(e.parts[0].mobile));
}

// ---------- rendering ----------
function render() {
  const list = $('list');
  list.innerHTML = '';
  if (!entries.length) { $('summary').hidden = true; return; }
  $('summary').hidden = false;

  const total = entries.reduce((s, e) => s + e.parts.reduce((a, p) => a + (p.include ? p.amount : 0), 0), 0);
  const done = entries.filter(sentRecently).length;
  const noMobile = entries.filter((e) => !validMobile(e.parts[0].mobile)).length;
  const clients = entries.reduce((s, e) => s + e.parts.length, 0);
  $('stats').innerHTML = `
    <div><b>${clients}</b><span>clients</span></div>
    <div><b>${entries.length}</b><span>messages</span></div>
    <div><b>${inr(total)}</b><span>outstanding</span></div>
    <div><b>${done}/${entries.length}</b><span>sent</span></div>
    ${noMobile ? `<div class="bad"><b>${noMobile}</b><span>need a mobile no.</span></div>` : ''}`;

  const cooling = Date.now() < cooldownUntil;
  $('sendNext').disabled = cooling || !nextUnsent();
  $('sendNext').textContent = nextUnsent() ? 'Send next reminder' : 'All reminders done';

  const tpl = $('cardTpl');
  for (const e of entries) {
    const isSent = sentRecently(e);
    if ($('hideSent').checked && (isSent || e.skipped)) continue;
    const card = tpl.content.firstElementChild.cloneNode(true);
    if (isSent) card.classList.add('sent');
    if (e.skipped) card.classList.add('skipped');

    // names (with include toggles when several clients share one number)
    const names = card.querySelector('.names');
    if (e.parts.length === 1) {
      names.textContent = titleCase(e.parts[0].name);
    } else {
      for (const p of e.parts) {
        const l = document.createElement('label');
        l.className = 'part';
        l.innerHTML = `<input type="checkbox"> <span></span> <em></em>`;
        l.querySelector('input').checked = p.include;
        l.querySelector('span').textContent = titleCase(p.name);
        l.querySelector('em').textContent = inr(p.amount);
        l.querySelector('input').onchange = (ev) => { p.include = ev.target.checked; e.customMsg = null; render(); };
        names.appendChild(l);
      }
    }
    const groups = [...new Set(e.parts.map((p) => p.group).filter(Boolean))];
    const notes = e.parts.map((p) => p.note).filter(Boolean);
    card.querySelector('.meta').textContent = [groups.length ? 'Group: ' + groups.map(titleCase).join(', ') : '', ...notes.map((n) => 'Note: ' + n)].filter(Boolean).join('  ·  ');
    card.querySelector('.amt').textContent = inr(e.parts.reduce((a, p) => a + (p.include ? p.amount : 0), 0));

    const warn = card.querySelector('.warn');
    const warnings = [];
    if (e.parts.length > 1) {
      warnings.push(groups.length > 1
        ? `These ${e.parts.length} clients share one mobile number but are in different groups. Please check the number is right before sending. Untick anyone who shouldn't be in this message.`
        : `These ${e.parts.length} clients share one mobile number, so they're combined into one message.`);
    }
    if (e.parts.some((p) => p.mobileRemembered)) warnings.push('Mobile number filled in from what you entered last time.');
    if (warnings.length) { warn.hidden = false; warn.textContent = warnings.join(' '); if (groups.length > 1) warn.classList.add('strong'); }

    // mobile
    const mob = card.querySelector('.mobile');
    mob.value = e.parts[0].mobile;
    if (!validMobile(mob.value)) card.classList.add('nomobile');
    mob.onchange = () => {
      const v = mob.value.replace(/\D/g, '').slice(-10);
      for (const p of e.parts) {
        p.mobile = v;
        contacts[clientKey(p.name)] = { ...(contacts[clientKey(p.name)] || {}), mobile: v };
      }
      save('contacts', contacts);
      render();
    };

    // call-as name
    const callas = card.querySelector('.callas');
    callas.value = e.displayName || '';
    callas.placeholder = e.parts.filter((p) => p.include).map((p) => titleCase(p.name)).join(' / ');
    callas.onchange = () => {
      e.displayName = callas.value.trim();
      e.customMsg = null;
      if (e.parts.length === 1) {
        const k = clientKey(e.parts[0].name);
        contacts[k] = { ...(contacts[k] || {}), callAs: e.displayName };
        save('contacts', contacts);
      }
      render();
    };

    // message
    const ta = card.querySelector('.msgtext');
    ta.value = messageFor(e);
    const resetMsg = card.querySelector('.resetMsg');
    resetMsg.hidden = e.customMsg === null;
    if (e.customMsg !== null) card.querySelector('details').open = true;
    ta.oninput = () => { e.customMsg = ta.value; resetMsg.hidden = false; };
    resetMsg.onclick = () => { e.customMsg = null; render(); };

    // status + buttons
    const status = card.querySelector('.status');
    if (isSent) status.innerHTML = `✓ Sent ${fmtDate(sent[entryKey(e)])} <button class="link undo">undo</button>`;
    else if (e.skipped) status.textContent = 'Skipped this round';
    else if (!validMobile(mob.value)) status.textContent = 'Add a mobile number to send';
    const undo = status.querySelector('.undo');
    if (undo) undo.onclick = () => { delete sent[entryKey(e)]; save('sent', sent); render(); };

    card.querySelector('.copy').onclick = async (ev) => {
      await navigator.clipboard.writeText(messageFor(e));
      ev.target.textContent = 'Copied';
      setTimeout(() => (ev.target.textContent = 'Copy'), 1200);
    };
    const skip = card.querySelector('.skip');
    skip.textContent = e.skipped ? 'Unskip' : 'Skip';
    skip.onclick = () => { e.skipped = !e.skipped; render(); };

    const sendBtn = card.querySelector('.send');
    sendBtn.textContent = isSent ? 'Send again' : 'Send on WhatsApp';
    if (isSent) sendBtn.classList.replace('primary', 'ghost');
    sendBtn.disabled = cooling || e.skipped || !validMobile(mob.value);
    sendBtn.onclick = () => send(e);

    list.appendChild(card);
  }
}

$('sendNext').onclick = () => {
  const e = nextUnsent();
  if (e) send(e);
};
$('hideSent').onchange = render;

await initSettings();
initDrop();
render();
