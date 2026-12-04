/**
 * ============================================================================
 *  SAMLAUN HOSPITALITY – Room-Service / Restaurant Billing Telegram Bot
 *  Google Apps Script, bound to ONE Google Sheet (menu + all records live there)
 * ============================================================================
 *  SETUP (one time)
 *  1. Create a blank Google Sheet  ->  Extensions > Apps Script.
 *  2. Paste this whole file into Code.gs (replace everything). Save.
 *     (Optional) Project Settings > tick "Show appsscript.json" and paste the
 *     supplied appsscript.json so the time zone is Asia/Kolkata.
 *  3. Run  setup()  once from the editor and approve permissions.
 *     -> creates every sheet, loads the full menu, creates the Drive folder
 *        for invoice PDFs.
 *  4. Telegram: talk to @BotFather -> /newbot -> copy the token.
 *     Apps Script > Project Settings > Script Properties > add
 *        BOT_TOKEN   = <token from BotFather>
 *  5. Deploy > New deployment > Web app
 *        Execute as: Me      Who has access: Anyone
 *     Copy the Web app URL and add Script Property
 *        WEBAPP_URL  = <the /exec URL>
 *  6. (Desktop billing mirror) Also set Script Property:
 *        SYNC_SECRET = <same value as GAS_SYNC_SECRET in Samlaun .env>
 *     Put that /exec URL in Samlaun .env as GAS_WEBAPP_URL.
 *  7. Sheet edit password (optional; default Prateek@1234):
 *        SHEET_EDIT_PASSWORD = Prateek@1234
 *     Menu → 🤖 Billing Bot → Lock / Unlock sheet.
 *     Locked = tabs cannot be deleted by editors; cell edits are reverted
 *     until you Unlock with the password. Desktop Sync still works.
 *  8. Run  setWebhook()  once (Telegram only; skip if you only use desktop).
 *  9. Send /myid to the bot, put that number in Settings sheet ->
 *     "Allowed User IDs" (comma separated for staff) and "Admin User IDs".
 * 10. Send /start. Done.
 *  After editing this code later: Deploy > Manage deployments > Edit >
 *  Version: New version (the URL stays the same).
 * ============================================================================
 */

// ---------------------------------------------------------------- constants
const SH = {
  SET: 'Settings', MENU: 'Menu', GUEST: 'Guests', REF: 'References',
  INV: 'Invoices', ITEMS: 'InvoiceItems', RC: 'Receipts', ADJ: 'Adjustments'
};

const HDR = {
  Settings: ['Key', 'Value', 'Note'],
  Menu: ['Item Code', 'Category', 'Item Name', 'Rate', 'Tax Type', 'Active', 'Updated At'],
  Guests: ['Guest ID', 'Guest Name', 'Room No', 'Mobile', 'Check-in', 'Check-out', 'Status', 'Remarks', 'Updated At'],
  References: ['Reference Name', 'Commission %', 'Mobile', 'Active', 'Updated At'],
  Invoices: ['Invoice No', 'Date', 'Time', 'Guest ID', 'Guest Name', 'Room No', 'Table No', 'Total Qty',
    'Sub Total (GST Items)', 'Sub Total (MRP Items)', 'Discount %', 'Discount Amt', 'Taxable Value',
    'CGST', 'SGST', 'Round Off', 'Grand Total', 'Reference', 'Commission %', 'Commission Amt',
    'Status', 'Paid / Adjusted', 'Balance', 'Payment Status', 'Created By', 'PDF Link', 'Updated At'],
  InvoiceItems: ['Invoice No', 'Date', 'Guest Name', 'Item Code', 'Item Name', 'Category', 'Qty',
    'Rate', 'Amount', 'Tax Type', 'Status', 'Updated At'],
  Receipts: ['Receipt No', 'Date', 'Time', 'Guest ID', 'Guest Name', 'Room No', 'Table No', 'Type', 'Cash', 'Bank',
    'Bank Mode', 'Total', 'Remarks', 'Received By', 'Adjusted', 'Unadjusted', 'Updated At'],
  Adjustments: ['Adj ID', 'Date', 'Receipt No', 'Invoice No', 'Guest Name', 'Amount', 'Method', 'By', 'Updated At'],
  KOTs: ['KOT No', 'Date', 'Time', 'Guest ID', 'Guest Name', 'Room No', 'Table No', 'Mobile',
    'Status', 'Station', 'Created By', 'Delivered By', 'Delivered At', 'Invoice No', 'Remarks', 'Updated At'],
  KOTItems: ['KOT No', 'Date', 'Guest Name', 'Item Code', 'Item Name', 'Category', 'Qty',
    'Rate', 'Amount', 'Tax Type', 'Status', 'Updated At'],
  // Login recovery: edit Password here → next app pull updates all PCs
  Users: ['Username', 'Password', 'Role', 'Active', 'Password Hash', 'Updated At']
};

/** Primary key column (or composite) for multi-device merge */
const TAB_KEY = {
  Settings: 'Key',
  Menu: 'Item Code',
  Guests: 'Guest ID',
  References: 'Reference Name',
  Invoices: 'Invoice No',
  Receipts: 'Receipt No',
  Adjustments: 'Adj ID',
  KOTs: 'KOT No',
  Users: 'Username'
};

// live formulas so the sheet always shows correct balances ({r} = row number)
const INV_F = {
  'Paid / Adjusted': '=SUMIF(Adjustments!$D:$D,$A{r},Adjustments!$F:$F)',
  'Balance': '=IF($U{r}="Cancelled",0,ROUND($Q{r}-$V{r},2))',
  'Payment Status': '=IF($U{r}="Cancelled","Cancelled",IF($W{r}<=0,"Paid",IF($V{r}>0,"Partly Paid","Pending")))'
};
const RC_F = {
  'Adjusted': '=SUMIF(Adjustments!$C:$C,$A{r},Adjustments!$F:$F)',
  'Unadjusted': '=IF($H{r}="Refund",0,ROUND($L{r}-$O{r},2))'
};

const BTN = {
  BILL: '🧾 New Bill', ADV: '💰 Advance / Receipt', PAY: '💳 Collect Payment',
  OUT: '🏁 Checkout / Settle', PEND: '📋 Pending Bills', UNADJ: '📥 Unadjusted Receipts',
  GUESTS: '👤 Guests', TODAY: '📊 Today'
};
const MAIN_KB = {
  keyboard: [
    [{ text: BTN.BILL }, { text: BTN.ADV }],
    [{ text: BTN.PAY }, { text: BTN.OUT }],
    [{ text: BTN.PEND }, { text: BTN.UNADJ }],
    [{ text: BTN.GUESTS }, { text: BTN.TODAY }]
  ],
  resize_keyboard: true, is_persistent: true
};

// ---------------------------------------------------------------- basics
let _ss = null, _S = null, _menu = null;
function prop(k) { return PropertiesService.getScriptProperties().getProperty(k); }
function ss() {
  if (_ss) return _ss;
  const id = prop('SS_ID');
  _ss = id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
  return _ss;
}
function sh(name) { return ss().getSheetByName(name); }
function tz() { return Session.getScriptTimeZone() || 'Asia/Kolkata'; }
function r2(x) { return Math.round((Number(x) + Number.EPSILON) * 100) / 100; }
function esc(s) { return String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function inr(n) {
  n = r2(n);
  try { return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }); }
  catch (e) { return '₹' + n; }
}
function f2(n) { return r2(n).toFixed(2); }
function num(t) { const v = parseFloat(String(t).replace(/[₹,\s]/g, '')); return isFinite(v) ? v : NaN; }
function todayDate() {
  const p = Utilities.formatDate(new Date(), tz(), 'yyyy-MM-dd').split('-').map(Number);
  return new Date(p[0], p[1] - 1, p[2]);
}
function nowTime() { return Utilities.formatDate(new Date(), tz(), 'HH:mm'); }
function fmtD(d) { return d instanceof Date ? Utilities.formatDate(d, tz(), 'dd-MM-yyyy') : String(d || ''); }
function fy(d) {
  const y = Number(Utilities.formatDate(d, tz(), 'yyyy')), m = Number(Utilities.formatDate(d, tz(), 'M'));
  const s = m >= 4 ? y : y - 1;
  return s + '-' + String(s + 1).slice(2);
}

function S() {
  if (_S) return _S;
  const c = CacheService.getScriptCache().get('settings');
  if (c) return (_S = JSON.parse(c));
  _S = {};
  sh(SH.SET).getDataRange().getValues().slice(1).forEach(r => { if (r[0] !== '') _S[String(r[0]).trim()] = r[1]; });
  CacheService.getScriptCache().put('settings', JSON.stringify(_S), 300);
  return _S;
}
function clearCaches() { CacheService.getScriptCache().removeAll(['settings', 'menu']); _S = null; _menu = null; }

/** Edit guard + menu/settings cache. Locked sheet reverts unauthorized edits. */
function onEdit(e) {
  try {
    const cache = CacheService.getDocumentCache();
    if (cache.get('sheet_reverting') === '1') return;

    // Desktop sync / script writes temporarily unlock
    if (!isSheetUnlocked_()) {
      cache.put('sheet_reverting', '1', 10);
      try {
        if (e.oldValue !== undefined && e.oldValue !== null) {
          e.range.setValue(e.oldValue);
        } else if (e.range) {
          e.range.clearContent();
        }
        try {
          SpreadsheetApp.getActive().toast(
            'Sheet is locked. Menu → Billing Bot → Unlock sheet (password required).',
            'Samlaun',
            5
          );
        } catch (t) { }
      } catch (rev) { }
      finally {
        cache.remove('sheet_reverting');
      }
      return;
    }

    const n = e.range.getSheet().getName();
    if (n === SH.MENU || n === SH.SET) CacheService.getScriptCache().removeAll(['settings', 'menu']);
  } catch (err) { }
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('🤖 Billing Bot')
    .addItem('Setup / repair sheets', 'setup')
    .addItem('Set Telegram webhook', 'setWebhook')
    .addItem('Reload menu & settings in bot', 'clearCaches')
    .addSeparator()
    .addItem('Lock sheet (no edit / no delete tabs)', 'lockSheetUi')
    .addItem('Unlock sheet (password)…', 'unlockSheetUi')
    .addToUi();
  // Ensure protections exist when spreadsheet opens
  try { protectAllSheets_(); } catch (err) { }
}

function sheetEditPassword_() {
  return prop('SHEET_EDIT_PASSWORD') || 'Prateek@1234';
}

function isSheetUnlocked_() {
  try {
    return CacheService.getDocumentCache().get('sheet_unlocked') === '1';
  } catch (e) {
    return false;
  }
}

function setSheetUnlocked_(on, seconds) {
  const cache = CacheService.getDocumentCache();
  if (on) cache.put('sheet_unlocked', '1', seconds || 1800);
  else cache.remove('sheet_unlocked');
}

/** Remove other editors from sheet protections; blocks tab delete for shared editors. */
function protectAllSheets_() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  book.getSheets().forEach(function (s) {
    // Clear old Samlaun locks on this sheet
    s.getProtections(SpreadsheetApp.ProtectionType.SHEET).forEach(function (p) {
      if ((p.getDescription() || '').indexOf('Samlaun') === 0) {
        try { p.remove(); } catch (e) { }
      }
    });
    const p = s.protect().setDescription('Samlaun locked — Unlock via Billing Bot menu');
    p.setWarningOnly(false);
    try {
      const me = Session.getEffectiveUser();
      p.addEditor(me);
      p.getEditors().forEach(function (ed) {
        if (ed.getEmail() !== me.getEmail()) {
          try { p.removeEditor(ed); } catch (e2) { }
        }
      });
      if (p.canDomainEdit()) p.setDomainEdit(false);
    } catch (e3) { }
  });
}

function unprotectAllSheets_() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  book.getSheets().forEach(function (s) {
    s.getProtections(SpreadsheetApp.ProtectionType.SHEET).forEach(function (p) {
      if ((p.getDescription() || '').indexOf('Samlaun') === 0) {
        try { p.remove(); } catch (e) { }
      }
    });
  });
}

function lockSheetUi() {
  setSheetUnlocked_(false);
  protectAllSheets_();
  SpreadsheetApp.getUi().alert(
    'Sheet locked.\n\n' +
    '• Other people cannot edit or delete tabs.\n' +
    '• Your own cell edits are blocked until you Unlock with password.\n' +
    '• Desktop Sync still works (uses secret).'
  );
}

function unlockSheetUi() {
  const ui = SpreadsheetApp.getUi();
  const res = ui.prompt(
    'Unlock Google Sheet',
    'Enter password to allow edits for 30 minutes:',
    ui.ButtonSet.OK_CANCEL
  );
  if (res.getSelectedButton() !== ui.Button.OK) return;
  if (String(res.getResponseText() || '') !== sheetEditPassword_()) {
    ui.alert('Wrong password.');
    return;
  }
  setSheetUnlocked_(true, 1800);
  unprotectAllSheets_();
  ui.alert('Unlocked for 30 minutes. Use “Lock sheet” when finished.');
}

/** One-time: store default edit password in Script Properties */
function ensureSheetPasswordProp() {
  const sp = PropertiesService.getScriptProperties();
  if (!sp.getProperty('SHEET_EDIT_PASSWORD')) {
    sp.setProperty('SHEET_EDIT_PASSWORD', 'Prateek@1234');
  }
}

// ---------------------------------------------------------------- sheet I/O
function readAll(name) {
  const v = sh(name).getDataRange().getValues();
  if (v.length < 2) return [];
  const h = v[0].map(x => String(x).trim());
  const out = [];
  for (let i = 1; i < v.length; i++) {
    if (v[i][0] === '' || v[i][0] === null) continue;
    const o = { _row: i + 1 };
    h.forEach((k, j) => o[k] = v[i][j]);
    out.push(o);
  }
  return out;
}
function appendRows(name, objs, F) {
  if (!objs.length) return 0;
  const s = sh(name), h = HDR[name], start = s.getLastRow() + 1;
  const data = objs.map((o, i) => h.map(k => {
    if (F && F[k]) return F[k].replace(/\{r\}/g, start + i);
    const v = o[k];
    return v === undefined || v === null ? '' : v;
  }));
  s.getRange(start, 1, data.length, h.length).setValues(data);
  return start;
}
function setCell(name, row, header, value) {
  const c = HDR[name].indexOf(header) + 1;
  if (c > 0) sh(name).getRange(row, c).setValue(value);
}
function withLock(fn) {
  const l = LockService.getScriptLock();
  l.waitLock(30000);
  try { return fn(); } finally { SpreadsheetApp.flush(); l.releaseLock(); }
}
function nextNo(sheetName, prefix, date, start) {
  const pre = prefix + '/' + fy(date) + '/';
  const s = sh(sheetName), n = s.getLastRow();
  let max = (Number(start) || 1) - 1;
  if (n > 1) s.getRange(2, 1, n - 1, 1).getValues().forEach(r => {
    const v = String(r[0]);
    if (v.indexOf(pre) === 0) {
      // Single series: take trailing digits (supports SH/FY/0001 and legacy SH/FY/A-0001)
      const m = String(v.slice(pre.length)).match(/(\d+)\s*$/);
      const k = m ? parseInt(m[1], 10) : NaN;
      if (!isNaN(k) && k > max) max = k;
    }
  });
  return pre + String(max + 1).padStart(4, '0');
}

// ---------------------------------------------------------------- menu
function menu() {
  if (_menu) return _menu;
  const c = CacheService.getScriptCache().get('menu');
  if (c) return (_menu = JSON.parse(c));
  _menu = readAll(SH.MENU)
    .filter(r => !/^(no|n|false)$/i.test(String(r.Active).trim()) && r['Item Name'])
    .map(r => ({
      code: String(r['Item Code']).trim().toUpperCase(),
      cat: String(r.Category).trim(),
      name: String(r['Item Name']).trim(),
      rate: Number(r.Rate) || 0,
      tax: /mrp/i.test(String(r['Tax Type'])) ? 'MRP' : 'GST'
    }));
  try { CacheService.getScriptCache().put('menu', JSON.stringify(_menu), 300); } catch (e) { }
  return _menu;
}
function menuMap() { const m = {}; menu().forEach(i => m[i.code] = i); return m; }
function categories() { const c = []; menu().forEach(i => { if (c.indexOf(i.cat) < 0) c.push(i.cat); }); return c; }

// ---------------------------------------------------------------- bill maths
/** cart: [{c,n,k,q,r,t}]  disc: {type:'pct'|'amt', v} */
function calc(cart, disc) {
  const st = S();
  const cg = Number(st['CGST %']); const sg = Number(st['SGST %']);
  const CG = isFinite(cg) ? cg : 2.5, SG = isFinite(sg) ? sg : 2.5;
  let gstSub = 0, mrpSub = 0, qty = 0;
  cart.forEach(i => { const a = r2(i.q * i.r); if (i.t === 'MRP') mrpSub += a; else gstSub += a; qty += Number(i.q); });
  gstSub = r2(gstSub); mrpSub = r2(mrpSub);
  disc = disc || { type: 'pct', v: 0 };
  let discAmt = disc.type === 'amt' ? Math.min(Number(disc.v) || 0, gstSub) : r2(gstSub * (Number(disc.v) || 0) / 100);
  discAmt = r2(discAmt);
  const discPct = gstSub ? r2(discAmt / gstSub * 100) : 0;
  const taxable = r2(gstSub - discAmt);
  const cgst = r2(taxable * CG / 100), sgst = r2(taxable * SG / 100);
  const net = r2(taxable + cgst + sgst + mrpSub);
  const grand = Math.round(net);
  return { gstSub, mrpSub, qty: r2(qty), discAmt, discPct, taxable, CG, SG, cgst, sgst, net, roundOff: r2(grand - net), grand };
}

// ---------------------------------------------------------------- balances & FIFO adjustment
function balances() {
  const adj = readAll(SH.ADJ), bi = {}, br = {};
  adj.forEach(a => {
    const amt = Number(a.Amount) || 0;
    bi[a['Invoice No']] = r2((bi[a['Invoice No']] || 0) + amt);
    br[a['Receipt No']] = r2((br[a['Receipt No']] || 0) + amt);
  });
  const inv = readAll(SH.INV).map(i => {
    i.paid = bi[i['Invoice No']] || 0;
    i.bal = i.Status === 'Cancelled' ? 0 : r2(Number(i['Grand Total']) - i.paid);
    return i;
  });
  const rc = readAll(SH.RC).map(r => {
    r.used = br[r['Receipt No']] || 0;
    r.unadj = r.Type === 'Refund' ? 0 : r2(Number(r.Total) - r.used);
    return r;
  });
  return { inv, rc, adj };
}

/** Oldest receipt -> oldest invoice. Amounts need not match one-to-one. */
function allocate(rcs, invs, method, user, guestName) {
  const rows = [], d = todayDate();
  invs.forEach(iv => {
    let need = r2(iv.bal);
    rcs.forEach(rc => {
      if (need <= 0 || rc.unadj <= 0) return;
      const a = r2(Math.min(need, rc.unadj));
      rc.unadj = r2(rc.unadj - a); need = r2(need - a);
      rows.push({ 'Date': d, 'Receipt No': rc['Receipt No'], 'Invoice No': iv['Invoice No'], 'Guest Name': guestName, 'Amount': a, 'Method': method, 'By': user });
    });
    iv.bal = need;
  });
  if (rows.length) {
    const stamp = Utilities.formatDate(new Date(), tz(), 'yyMMddHHmmss');
    rows.forEach((r, i) => r['Adj ID'] = 'ADJ-' + stamp + '-' + (i + 1));
    appendRows(SH.ADJ, rows);
  }
  return rows;
}

function adjustGuest(gid, onlyInvoices, user) {
  return withLock(() => {
    const b = balances();
    const invs = b.inv.filter(i => String(i['Guest ID']) === String(gid) && i.bal > 0 &&
      (!onlyInvoices || onlyInvoices.indexOf(i['Invoice No']) >= 0));
    const rcs = b.rc.filter(r => String(r['Guest ID']) === String(gid) && r.unadj > 0);
    const name = (invs[0] || rcs[0] || {})['Guest Name'] || '';
    const rows = allocate(rcs, invs, 'Advance Adjusted', user, name);
    return { rows, total: r2(rows.reduce((s, r) => s + r.Amount, 0)) };
  });
}

function ledger(gid) {
  const b = balances();
  const invs = b.inv.filter(i => String(i['Guest ID']) === String(gid) && i.Status !== 'Cancelled');
  const rcs = b.rc.filter(r => String(r['Guest ID']) === String(gid));
  return {
    invs, rcs,
    billed: r2(invs.reduce((s, i) => s + Number(i['Grand Total']), 0)),
    received: r2(rcs.reduce((s, r) => s + Number(r.Total), 0)),
    due: r2(invs.reduce((s, i) => s + Math.max(0, i.bal), 0)),
    excess: r2(rcs.reduce((s, r) => s + Math.max(0, r.unadj), 0))
  };
}

// ---------------------------------------------------------------- telegram helpers
function api(method, payload) {
  const r = UrlFetchApp.fetch('https://api.telegram.org/bot' + prop('BOT_TOKEN') + '/' + method, {
    method: 'post', contentType: 'application/json', payload: JSON.stringify(payload), muteHttpExceptions: true
  });
  try { return JSON.parse(r.getContentText()); } catch (e) { return {}; }
}
function send(chat, text, markup) {
  const parts = [];
  let t = String(text);
  while (t.length > 3900) {
    let cut = t.lastIndexOf('\n', 3900); if (cut < 1000) cut = 3900;
    parts.push(t.slice(0, cut)); t = t.slice(cut);
  }
  parts.push(t);
  parts.forEach((p, i) => api('sendMessage', {
    chat_id: chat, text: p, parse_mode: 'HTML', disable_web_page_preview: true,
    reply_markup: i === parts.length - 1 ? markup : undefined
  }));
}
function edit(chat, mid, text, markup) {
  if (!mid) return send(chat, text, markup);
  const r = api('editMessageText', { chat_id: chat, message_id: mid, text: text, parse_mode: 'HTML', reply_markup: markup });
  if (!r.ok && !/not modified/.test(r.description || '')) send(chat, text, markup);
}
function sendDoc(chat, blob, caption) {
  UrlFetchApp.fetch('https://api.telegram.org/bot' + prop('BOT_TOKEN') + '/sendDocument', {
    method: 'post', muteHttpExceptions: true,
    payload: { chat_id: String(chat), document: blob, caption: caption || '', parse_mode: 'HTML' }
  });
}
function ik(rows) { return { inline_keyboard: rows }; }
function b(text, data) { return { text: text, callback_data: data }; }
const CANCEL_ROW = [{ text: '❌ Cancel', callback_data: 'x' }];

// state per chat (Script Properties, survives between messages)
function getSt(chat) { const v = prop('st_' + chat); return v ? JSON.parse(v) : null; }
function setSt(chat, st) { PropertiesService.getScriptProperties().setProperty('st_' + chat, JSON.stringify(st)); }
function clrSt(chat) { PropertiesService.getScriptProperties().deleteProperty('st_' + chat); }

function ids(key) { return String(S()[key] || '').split(/[,\s]+/).filter(Boolean); }
function isAllowed(uid) { return ids('Allowed User IDs').concat(ids('Admin User IDs')).indexOf(String(uid)) >= 0; }
function isAdmin(uid) { const a = ids('Admin User IDs'); return a.length ? a.indexOf(String(uid)) >= 0 : isAllowed(uid); }

// ---------------------------------------------------------------- webhook entry
function doPost(e) {
  try {
    const raw = e && e.postData && e.postData.contents;
    if (!raw) return jsonOut_({ ok: false, error: 'empty body' });
    const u = JSON.parse(raw);

    // Desktop Samlaun app → Sheet mirror (not Telegram)
    if (u && (u.action === 'mirror' || u.action === 'ping' || u.action === 'pull' || u.action === 'users' || u.action === 'reserveInvoiceNo')) {
      return handleDesktopMirror_(u);
    }

    const cache = CacheService.getScriptCache();
    if (u.update_id != null && cache.get('u' + u.update_id)) {
      return ContentService.createTextOutput('dup');
    }
    if (u.update_id != null) cache.put('u' + u.update_id, '1', 21600);
    if (u.callback_query) onCallback(u.callback_query);
    else if (u.message && typeof u.message.text === 'string') onMessage(u.message);
  } catch (err) {
    console.error(err && err.stack || err);
    try {
      const u = JSON.parse(e.postData.contents);
      if (u && (u.action === 'mirror' || u.action === 'ping' || u.action === 'pull' || u.action === 'users' || u.action === 'reserveInvoiceNo')) {
        return jsonOut_({ ok: false, error: String(err.message || err) });
      }
      const chat = (u.message && u.message.chat.id) || (u.callback_query && u.callback_query.message.chat.id);
      if (chat) send(chat, '⚠️ Error: ' + esc(err.message || err) + '\nUse /cancel and try again.');
    } catch (e2) { }
  }
  return ContentService.createTextOutput('ok');
}
function doGet() {
  return ContentService.createTextOutput(
    'Samlaun billing bot / desktop sync is running. POST action=mirror to push data.'
  );
}

function jsonOut_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

/** Replace tab contents with headers + rows from the desktop billing app. */
function handleDesktopMirror_(body) {
  const want = prop('SYNC_SECRET') || '';
  if (!want) {
    return jsonOut_({ ok: false, error: 'Set Script Property SYNC_SECRET first.' });
  }
  if (!body.secret || body.secret !== want) {
    return jsonOut_({ ok: false, error: 'Invalid sync secret.' });
  }
  if (body.action === 'ping') {
    return jsonOut_({ ok: true, ping: true, spreadsheet: SpreadsheetApp.getActiveSpreadsheet().getName() });
  }

  // PC single invoice series: lock + allocate next SH/FY/0001 from Sheet (internet required)
  if (body.action === 'reserveInvoiceNo') {
    return withLock(function () {
      const book = SpreadsheetApp.getActiveSpreadsheet();
      const settings = S();
      const prefix = (settings['Invoice Prefix'] || 'SH');
      const start = Number(settings['Invoice Start No']) || 1;
      const d = todayDate();
      const fyStr = fy(d);
      const pre = prefix + '/' + fyStr + '/';
      // Max from Sheet rows (incl. legacy STATION-0001) + claimed sequence property
      let max = start - 1;
      const s = sh(SH.INV);
      const n = s.getLastRow();
      if (n > 1) {
        s.getRange(2, 1, n - 1, 1).getValues().forEach(function (r) {
          const v = String(r[0]);
          if (v.indexOf(pre) !== 0) return;
          const m = String(v.slice(pre.length)).match(/(\d+)\s*$/);
          const k = m ? parseInt(m[1], 10) : NaN;
          if (!isNaN(k) && k > max) max = k;
        });
      }
      const props = PropertiesService.getScriptProperties();
      const seqKey = 'INV_SEQ_' + fyStr;
      const claimed = parseInt(props.getProperty(seqKey) || '0', 10);
      if (!isNaN(claimed) && claimed > max) max = claimed;
      const next = max + 1;
      props.setProperty(seqKey, String(next));
      const invoiceNo = pre + String(next).padStart(4, '0');
      return jsonOut_({
        ok: true,
        action: 'reserveInvoiceNo',
        invoice_no: invoiceNo,
        spreadsheet: book.getName(),
        spreadsheet_id: book.getId()
      });
    });
  }

  const book = SpreadsheetApp.getActiveSpreadsheet();
  // Adjustments/Receipts before Invoices so live formulas see payment rows
  const order = ['Settings', 'Menu', 'Guests', 'References', 'Receipts', 'Adjustments', 'Invoices', 'InvoiceItems', 'KOTs', 'KOTItems', 'Users'];

  function cellOut_(v) {
    if (v === null || v === undefined) return '';
    if (Object.prototype.toString.call(v) === '[object Date]' && !isNaN(v.getTime())) {
      return Utilities.formatDate(v, Session.getScriptTimeZone(), 'yyyy-MM-dd\'T\'HH:mm:ss');
    }
    return v;
  }
  function readTab_(name) {
    const s = book.getSheetByName(name);
    if (!s) return null;
    const values = s.getDataRange().getValues();
    if (!values.length) return null;
    const headers = values[0].map(function (h) { return String(h); });
    const rows = [];
    for (let i = 1; i < values.length; i++) {
      const row = values[i];
      if (row[0] === '' || row[0] === null) continue;
      const out = [];
      for (let c = 0; c < headers.length; c++) out.push(cellOut_(row[c]));
      rows.push(out);
    }
    return { headers: headers, rows: rows };
  }

  // Login recovery: return only Users (Username, Password, Role, Active)
  if (body.action === 'users') {
    const pack = readTab_('Users');
    const tabsOut = {};
    if (pack) tabsOut.Users = pack;
    return jsonOut_({
      ok: true,
      action: 'users',
      spreadsheet: book.getName(),
      spreadsheet_id: book.getId(),
      tabs: tabsOut
    });
  }

  // Pull: Sheet → desktop apps (works while locked; script can always read)
  if (body.action === 'pull') {
    const tabsOut = {};
    const pullNames = {};
    order.forEach(function (name) { pullNames[name] = true; });
    Object.keys(HDR).forEach(function (name) { pullNames[name] = true; });
    Object.keys(pullNames).forEach(function (name) {
      const pack = readTab_(name);
      if (pack) tabsOut[name] = pack;
    });
    return jsonOut_({
      ok: true,
      action: 'pull',
      spreadsheet: book.getName(),
      spreadsheet_id: book.getId(),
      tabs: tabsOut
    });
  }

  const tabs = body.tabs || {};
  const counts = {};
  const mergeMode = body.mode === 'merge' || body.merge === true;
  var formulaErr = '';

  // Allow script writes even when sheet is locked for humans
  setSheetUnlocked_(true, 300);
  unprotectAllSheets_();
  try {
    order.forEach(function (name) {
      if (!tabs[name]) return;
      const headers = tabs[name].headers || (HDR[name] || []);
      const rows = tabs[name].rows || [];
      counts[name] = mergeMode
        ? mergeTabFromDesktop_(book, name, headers, rows)
        : replaceTabFromDesktop_(book, name, headers, rows);
    });

    Object.keys(tabs).forEach(function (name) {
      if (counts[name] != null) return;
      const headers = tabs[name].headers || [];
      const rows = tabs[name].rows || [];
      counts[name] = mergeMode
        ? mergeTabFromDesktop_(book, name, headers, rows)
        : replaceTabFromDesktop_(book, name, headers, rows);
    });
    // Restore live balance formulas so Receipts/Adjustments always drive
    // Invoice Payment Status / Balance (static Pending from phones must not stick).
    try {
      reapplyLiveFormulas_(book);
    } catch (eF) {
      formulaErr = String(eF && eF.message ? eF.message : eF);
    }
  } finally {
    try { clearCaches(); } catch (e) { }
    setSheetUnlocked_(false);
    try { protectAllSheets_(); } catch (e2) { }
  }

  const out = {
    ok: true,
    spreadsheet: book.getName(),
    spreadsheet_id: book.getId(),
    counts: counts,
    mode: mergeMode ? 'merge' : 'replace'
  };
  if (formulaErr) out.formula_warning = formulaErr;
  return jsonOut_(out);
}

/** Re-write INV_F / RC_F on every data row after mirror setValues wiped them. */
function reapplyLiveFormulas_(book) {
  function apply_(sheetName, formulas) {
    const sh = book.getSheetByName(sheetName);
    if (!sh || sh.getLastRow() < 2) return;
    const headers = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(function (h) {
      return String(h || '');
    });
    const last = sh.getLastRow();
    Object.keys(formulas).forEach(function (colName) {
      const idx = headers.indexOf(colName);
      if (idx < 0) return;
      const col = idx + 1;
      const tpl = formulas[colName];
      const vals = [];
      for (let r = 2; r <= last; r++) {
        vals.push([tpl.replace(/\{r\}/g, String(r))]);
      }
      sh.getRange(2, col, last, col).setFormulas(vals);
    });
  }
  apply_('Invoices', INV_F);
  apply_('Receipts', RC_F);
}

function replaceTabFromDesktop_(book, name, headers, rows) {
  const body = Array.isArray(rows) ? rows : [];
  // Never wipe an existing tab with an empty upload (protects shared multi-phone data)
  let sh = book.getSheetByName(name);
  if (sh && body.length === 0) {
    const last = sh.getLastRow();
    if (last > 1) return last - 1;
  }
  if (!sh) sh = book.insertSheet(name);
  sh.clearContents();
  const hdr = headers && headers.length ? headers : (HDR[name] || ['Col1']);
  const data = [hdr].concat(body.map(function (r) {
    const out = [];
    for (let c = 0; c < hdr.length; c++) out.push(r[c] != null ? r[c] : '');
    return out;
  }));
  sh.getRange(1, 1, data.length, hdr.length).setValues(data);
  sh.getRange(1, 1, 1, hdr.length).setFontWeight('bold');
  sh.setFrozenRows(1);
  return body.length;
}

/** Union rows by key; keep newest Updated At (multi-phone safe). */
function mergeTabFromDesktop_(book, name, headers, rows) {
  const incoming = Array.isArray(rows) ? rows : [];
  let sh = book.getSheetByName(name);
  if (!sh) sh = book.insertSheet(name);

  // Empty incoming must never clear existing Sheet rows
  if (incoming.length === 0) {
    const last = sh.getLastRow();
    return last > 1 ? last - 1 : 0;
  }

  const hdr = headers && headers.length ? headers : (HDR[name] || ['Col1']);
  function cellMergeOut_(v) {
    if (v === null || v === undefined) return '';
    if (Object.prototype.toString.call(v) === '[object Date]' && !isNaN(v.getTime())) {
      return Utilities.formatDate(v, Session.getScriptTimeZone(), 'yyyy-MM-dd\'T\'HH:mm:ss');
    }
    return v;
  }
  const existingPack = (function () {
    const values = sh.getDataRange().getValues();
    if (!values.length) return { headers: hdr, rows: [] };
    const eh = values[0].map(function (h) { return String(h); });
    const er = [];
    for (let i = 1; i < values.length; i++) {
      if (values[i][0] === '' || values[i][0] === null) continue;
      const out = [];
      for (let c = 0; c < eh.length; c++) out.push(cellMergeOut_(values[i][c]));
      er.push(out);
    }
    return { headers: eh, rows: er };
  })();

  // Prefer union of headers (keep Sheet cols + new Updated At)
  const unionHdr = hdr.slice();
  existingPack.headers.forEach(function (h) {
    if (unionHdr.indexOf(h) < 0) unionHdr.push(h);
  });
  if (unionHdr.indexOf('Updated At') < 0) unionHdr.push('Updated At');

  function rowToObj(hlist, r) {
    const o = {};
    for (let i = 0; i < hlist.length; i++) o[hlist[i]] = r[i] != null ? r[i] : '';
    return o;
  }
  function objToRow(o) {
    return unionHdr.map(function (h) { return o[h] != null ? o[h] : ''; });
  }
  function rowKey(o) {
    if (name === 'InvoiceItems') {
      return [o['Invoice No'], o['Item Code'], o['Item Name'], o['Qty'], o['Rate']].join('|');
    }
    if (name === 'KOTItems') {
      return [o['KOT No'], o['Item Code'], o['Item Name'], o['Qty'], o['Rate']].join('|');
    }
    if (name === 'Settings') return String(o['Key'] || o[unionHdr[0]] || '');
    const k = TAB_KEY[name];
    if (k) return String(o[k] || '');
    return String(o[unionHdr[0]] || '');
  }
  function tsOf(o) {
    const u = String(o['Updated At'] || '').trim();
    if (u) return u;
    const d = String(o['Date'] || '').trim();
    const t = String(o['Time'] || '').trim();
    return d ? (d + ' ' + t) : '';
  }

  // Line items: per-parent replace so qty/rate edits don't leave orphan Sheet rows
  if (name === 'InvoiceItems' || name === 'KOTItems') {
    const parentField = name === 'InvoiceItems' ? 'Invoice No' : 'KOT No';
    const touched = {};
    incoming.forEach(function (r) {
      const o = rowToObj(hdr, r);
      const p = String(o[parentField] || '');
      if (p) touched[p] = true;
    });
    const kept = [];
    existingPack.rows.forEach(function (r) {
      const o = rowToObj(existingPack.headers, r);
      const p = String(o[parentField] || '');
      if (!touched[p]) kept.push(objToRow(o));
    });
    incoming.forEach(function (r) {
      kept.push(objToRow(rowToObj(hdr, r)));
    });
    sh.clearContents();
    const data = [unionHdr].concat(kept);
    sh.getRange(1, 1, data.length, unionHdr.length).setValues(data);
    sh.getRange(1, 1, 1, unionHdr.length).setFontWeight('bold');
    sh.setFrozenRows(1);
    return kept.length;
  }

  const map = {};
  function normalizeTs_(s) {
    s = String(s || '').trim();
    if (!s) return '';
    // dd-MM-yyyy[ HH:mm] → yyyy-MM-dd…
    const m = s.match(/^(\d{2})-(\d{2})-(\d{4})(.*)$/);
    if (m) return m[3] + '-' + m[2] + '-' + m[1] + (m[4] || '');
    return s;
  }
  function tsNorm_(o) { return normalizeTs_(tsOf(o)); }
  function ingest(hlist, rlist) {
    rlist.forEach(function (r) {
      const o = rowToObj(hlist, r);
      const key = rowKey(o);
      if (!key) return;
      const prev = map[key];
      if (!prev || tsNorm_(o) >= tsNorm_(prev)) map[key] = o;
    });
  }
  ingest(existingPack.headers, existingPack.rows);
  ingest(hdr, incoming);

  const merged = Object.keys(map).map(function (k) { return objToRow(map[k]); });
  sh.clearContents();
  const data = [unionHdr].concat(merged);
  sh.getRange(1, 1, data.length, unionHdr.length).setValues(data);
  sh.getRange(1, 1, 1, unionHdr.length).setFontWeight('bold');
  sh.setFrozenRows(1);
  return merged.length;
}

function setWebhook() {
  const url = prop('WEBAPP_URL');
  if (!url || !prop('BOT_TOKEN')) throw new Error('Add BOT_TOKEN and WEBAPP_URL in Project Settings > Script Properties first.');
  Logger.log(JSON.stringify(api('setWebhook', { url: url, drop_pending_updates: true, allowed_updates: ['message', 'callback_query'] })));
  Logger.log(JSON.stringify(api('setMyCommands', {
    commands: [
      { command: 'newbill', description: 'Create a new bill' },
      { command: 'advance', description: 'Record advance / ad-hoc payment' },
      { command: 'pay', description: 'Collect payment against bills' },
      { command: 'checkout', description: 'Settle guest at checkout' },
      { command: 'pending', description: 'Pending invoices' },
      { command: 'unadjusted', description: 'Unadjusted receipts' },
      { command: 'ledger', description: 'Guest statement' },
      { command: 'today', description: 'Today summary (or /today 12-11-2026)' },
      { command: 'invoice', description: 'Resend invoice: /invoice SH/2026-27/0001' },
      { command: 'void', description: 'Cancel invoice (admin)' },
      { command: 'refresh', description: 'Reload menu & settings' },
      { command: 'myid', description: 'Show my Telegram ID' },
      { command: 'cancel', description: 'Cancel current action' }
    ]
  })));
}

// ---------------------------------------------------------------- text messages
function onMessage(m) {
  const chat = m.chat.id, uid = m.from.id, text = m.text.trim();
  const user = [m.from.first_name, m.from.last_name].filter(Boolean).join(' ') || String(uid);
  const first = text.split(/\s+/)[0];
  const cmd = first.toLowerCase().replace(/@.*$/, '');
  const arg = text.slice(first.length).trim();

  if (cmd === '/myid') return send(chat, 'Your Telegram User ID: <code>' + uid + '</code>');
  if (!isAllowed(uid)) return send(chat, '⛔ Not authorised.\nYour ID: <code>' + uid + '</code>\nAsk the admin to add it in the <b>Settings</b> sheet → <b>Allowed User IDs</b>.');

  if (cmd === '/start' || cmd === '/help' || cmd === '/menu') { clrSt(chat); return help(chat); }
  if (cmd === '/cancel') { clrSt(chat); return send(chat, 'Cancelled.', MAIN_KB); }
  if (text === BTN.BILL || cmd === '/newbill') return pickGuest(chat, 'bill');
  if (text === BTN.ADV || cmd === '/advance') return pickGuest(chat, 'advance');
  if (text === BTN.PAY || cmd === '/pay') return pickGuest(chat, 'collect');
  if (text === BTN.OUT || cmd === '/checkout') return pickGuest(chat, 'checkout');
  if (text === BTN.PEND || cmd === '/pending') { clrSt(chat); return showPending(chat); }
  if (text === BTN.UNADJ || cmd === '/unadjusted') { clrSt(chat); return showUnadjusted(chat); }
  if (text === BTN.GUESTS || cmd === '/guests') { clrSt(chat); return showGuests(chat); }
  if (text === BTN.TODAY || cmd === '/today' || cmd === '/report') { clrSt(chat); return showDay(chat, arg); }
  if (cmd === '/ledger') return pickGuest(chat, 'ledger');
  if (cmd === '/invoice') return arg ? resendInvoice(chat, arg.toUpperCase()) : send(chat, 'Usage: <code>/invoice SH/2026-27/0001</code>');
  if (cmd === '/void') {
    if (!isAdmin(uid)) return send(chat, '⛔ Only admins can cancel invoices.');
    if (!arg) return send(chat, 'Usage: <code>/void SH/2026-27/0001</code>');
    return send(chat, 'Cancel invoice <b>' + esc(arg.toUpperCase()) + '</b>? Any advance/payment adjusted against it becomes unadjusted again.',
      ik([[b('🗑 Yes, cancel it', 'void:' + arg.toUpperCase())], CANCEL_ROW]));
  }
  if (cmd === '/refresh') { clearCaches(); return send(chat, '✅ Menu & settings reloaded from Google Sheet.'); }

  const st = getSt(chat);
  if (!st) return send(chat, 'Choose an option below 👇', MAIN_KB);
  return onInput(chat, user, st, text);
}

function help(chat) {
  const s = S();
  send(chat,
    '🙏 <b>' + esc(s['Business Name'] || 'Billing Bot') + '</b>\n\n' +
    '🧾 <b>New Bill</b> – pick guest → add items → discount → reference → save\n' +
    '💰 <b>Advance / Receipt</b> – advance or ad-hoc payment booked to a guest\n' +
    '💳 <b>Collect Payment</b> – receive against one or all pending bills\n' +
    '🏁 <b>Checkout</b> – auto-adjust advances, collect balance or refund excess\n' +
    '📋 Pending bills · 📥 Unadjusted receipts · 📊 Day summary\n\n' +
    'Quick add while billing: type <code>BF01 x2, SH03</code> or an item name.\n' +
    'MRP item with rate: <code>SH15 2 @20</code>\n' +
    '/invoice NO – resend PDF · /ledger – guest statement · /cancel – abort',
    MAIN_KB);
}

function onInput(chat, user, st, text) {
  const n = num(text);
  switch (st.step) {
    case 'ng_name': st.ng = { name: text }; st.step = 'ng_room'; setSt(chat, st);
      return send(chat, 'Room number for <b>' + esc(text) + '</b>?');
    case 'ng_room': st.ng.room = text; st.step = 'ng_mobile'; setSt(chat, st);
      return send(chat, 'Mobile number? (or Skip)', ik([[b('Skip', 'ngm:skip')]]));
    case 'ng_mobile': st.ng.mobile = text; return finishNewGuest(chat, st, user);
    case 'walk_name': return finishWalkin(chat, st, user, text);
    case 'g_search': return searchGuests(chat, st, text);
    case 'items': return quickAdd(chat, st, text);
    case 'rate':
      if (!(n > 0)) return send(chat, 'Please type a valid rate, e.g. 20');
      st.pend.r = r2(n);
      if (st.pend.q) return addItem(chat, st, st.pend.q);
      return askQty(chat, st);
    case 'qty':
      if (!(n > 0)) return send(chat, 'Please type a valid quantity, e.g. 2');
      return addItem(chat, st, r2(n));
    case 'disc_pct':
      if (!(n >= 0 && n <= 100)) return send(chat, 'Type a % between 0 and 100');
      st.disc = { type: 'pct', v: n }; return askRef(chat, st);
    case 'disc_amt':
      if (!(n >= 0)) return send(chat, 'Type a valid amount');
      st.disc = { type: 'amt', v: n }; return askRef(chat, st);
    case 'ref_name': st.newRef = { name: text }; st.step = 'ref_comm'; setSt(chat, st);
      return send(chat, 'Commission % for <b>' + esc(text) + '</b>? (type e.g. 10)', ik([[b('0% (no commission)', 'rc:0')]]));
    case 'ref_comm':
      if (!(n >= 0 && n <= 100)) return send(chat, 'Type a % between 0 and 100');
      return saveNewRef(chat, st, n);
    case 'pamt':
      if (!(n > 0)) return send(chat, 'Type a valid amount');
      return setAmount(chat, st, user, n);
    case 'split_cash':
      if (!(n >= 0)) return send(chat, 'Type a valid cash amount (0 if none)');
      st.pay.cash = r2(n); st.step = 'split_bank'; setSt(chat, st);
      const rest = r2((st.pay.due || 0) - st.pay.cash);
      return send(chat, 'Cash ' + inr(st.pay.cash) + ' noted.\nNow type the <b>BANK</b> amount:',
        rest > 0 ? ik([[b('✅ Balance ' + inr(rest), 'pa:rest')]]) : undefined);
    case 'split_bank':
      if (!(n >= 0)) return send(chat, 'Type a valid bank amount');
      st.pay.bank = r2(n); return askSplitBankMode(chat, st);
    case 'atype_remark':
      st.pay.remarks = text; setSt(chat, st); return startPayment(chat, st);
    default:
      return send(chat, 'Please use the buttons, or /cancel to start again.');
  }
}

// ---------------------------------------------------------------- callbacks
function onCallback(q) {
  const chat = q.message.chat.id, mid = q.message.message_id, uid = q.from.id;
  const user = [q.from.first_name, q.from.last_name].filter(Boolean).join(' ') || String(uid);
  api('answerCallbackQuery', { callback_query_id: q.id });
  if (!isAllowed(uid)) return;
  const d = q.data, i = d.indexOf(':');
  const k = i < 0 ? d : d.slice(0, i), v = i < 0 ? '' : d.slice(i + 1);
  let st = getSt(chat) || {};
  const expired = () => send(chat, '⌛ This step has expired. Please start again.', MAIN_KB);

  switch (k) {
    case 'x': clrSt(chat); return edit(chat, mid, '❌ Cancelled.');
    // ---- guest selection
    case 'g':
      if (!st.flow) return expired();
      if (v === 'NEW') { st.step = 'ng_name'; setSt(chat, st); return send(chat, 'Guest name?'); }
      if (v === 'WALK') { st.step = 'walk_name'; setSt(chat, st); return send(chat, 'Customer name?', ik([[b('Skip – "Walk-in Customer"', 'wk:skip')]])); }
      if (v === 'SEARCH') { st.step = 'g_search'; setSt(chat, st); return send(chat, 'Type guest name, room no. or mobile:'); }
      return onGuest(chat, st, findGuest(v), user);
    case 'wk': return finishWalkin(chat, st, user, 'Walk-in Customer');
    case 'ngm': return finishNewGuest(chat, st, user);
    case 'gn': setSt(chat, { flow: 'guests', step: 'ng_name' }); return send(chat, 'Guest name?');
    case 'gs': setSt(chat, { flow: 'guests', step: 'g_search' }); return send(chat, 'Type guest name, room no. or mobile:');
    case 'gc': clrSt(chat); return showGuestCard(chat, v);
    case 'gb': return onGuest(chat, { flow: 'bill' }, findGuest(v), user);
    case 'ga': return onGuest(chat, { flow: 'advance' }, findGuest(v), user);
    case 'gp': return onGuest(chat, { flow: 'collect' }, findGuest(v), user);
    case 'gx': return onGuest(chat, { flow: 'checkout' }, findGuest(v), user);
    // ---- items
    case 'cats': if (!st.cart) return expired(); return showCategories(chat, st, mid);
    case 'cat': { if (!st.cart) return expired(); const p = v.split(':'); return showCatItems(chat, st, Number(p[0]), Number(p[1]), mid); }
    case 'itm': if (!st.cart) return expired(); return selectItem(chat, st, v);
    case 'qty':
      if (!st.pend) return expired();
      if (v === 'o') { st.step = 'qty'; setSt(chat, st); return send(chat, 'Type quantity:'); }
      return addItem(chat, st, Number(v));
    case 'cart':
      if (!st.cart) return expired();
      if (v === 'add') { st.step = 'items'; setSt(chat, st); return showCategories(chat, st); }
      if (v === 'view') { st.step = 'items'; setSt(chat, st); return showCart(chat, st, '🛒 Current cart'); }
      if (v === 'del') {
        if (!st.cart.length) return send(chat, 'Cart is empty.');
        return send(chat, 'Tap the item to remove:', ik(st.cart.map((c, j) => [b('🗑 ' + c.q + ' × ' + c.n, 'del:' + j)]).concat([[b('⬅ Back', 'cart:view')]])));
      }
      if (v === 'done') { if (!st.cart.length) return send(chat, 'Cart is empty – add items first.'); return askDiscount(chat, st); }
      return;
    case 'del': if (!st.cart) return expired(); st.cart.splice(Number(v), 1); setSt(chat, st); return showCart(chat, st, '🗑 Item removed');
    // ---- discount / reference / save
    case 'disc':
      if (!st.cart) return expired();
      if (v === 'pct') { st.step = 'disc_pct'; setSt(chat, st); return send(chat, 'Type discount % (e.g. 12.5):'); }
      if (v === 'amt') { st.step = 'disc_amt'; setSt(chat, st); return send(chat, 'Type flat discount amount in ₹:'); }
      st.disc = { type: 'pct', v: Number(v) }; return askRef(chat, st);
    case 'ref':
      if (!st.cart) return expired();
      if (v === 'none') { st.ref = null; return preview(chat, st); }
      if (v === 'new') { st.step = 'ref_name'; setSt(chat, st); return send(chat, 'Reference / agent name?'); }
      { const r = readAll(SH.REF).filter(x => x._row === Number(v))[0];
        st.ref = r ? { name: String(r['Reference Name']), pct: Number(r['Commission %']) || 0 } : null; }
      return preview(chat, st);
    case 'rc': if (!st.newRef) return expired(); return saveNewRef(chat, st, 0);
    case 'bill':
      if (v === 'save') return saveBill(chat, user);
      if (v === 'edit') { if (!st.cart) return expired(); st.step = 'items'; setSt(chat, st); return showCart(chat, st, '✏️ Edit items'); }
      return;
    // ---- after bill saved
    case 'bp':
      if (st.flow !== 'billpay') return expired();
      if (v === 'pay') { st.pay = { purpose: 'invoice', invoices: [st.invoiceNo], due: invBal(st.invoiceNo) }; return startPayment(chat, st); }
      if (v === 'adv') {
        const r = adjustGuest(st.guest.id, [st.invoiceNo], user);
        send(chat, r.total > 0 ? '♻️ Adjusted ' + inr(r.total) + ' from advance against ' + esc(st.invoiceNo) : 'No unadjusted advance available.');
        const bal = invBal(st.invoiceNo);
        if (bal > 0) return askBillPayment(chat, st.guest, st.invoiceNo);
        clrSt(chat);
        return send(chat, '✅ Bill <b>' + esc(st.invoiceNo) + '</b> fully settled from advance.', ik([[b('📄 Updated invoice PDF', 'pdf:' + st.invoiceNo)]]));
      }
      if (v === 'pend') { clrSt(chat); return edit(chat, mid, '⏳ Bill <b>' + esc(st.invoiceNo) + '</b> kept <b>pending</b> – it will be settled at checkout / when payment comes.'); }
      return;
    // ---- payments
    case 'at':
      if (st.flow !== 'advance') return expired();
      st.pay = { purpose: 'advance', type: v, due: 0 }; return startPayment(chat, st);
    case 'pm':
      if (!st.pay) return expired();
      if (v === 'Split') { st.pay.split = true; st.step = 'split_cash'; setSt(chat, st); return send(chat, 'Type the <b>CASH</b> amount:'); }
      st.pay.mode = v; st.step = 'pamt'; setSt(chat, st);
      return send(chat, 'Type amount received by <b>' + esc(v) + '</b>' + (st.pay.due > 0 ? ' (part payment allowed), or tap Full:' : ':'),
        st.pay.due > 0 ? ik([[b('✅ Full ' + inr(st.pay.due), 'pa:full')]]) : undefined);
    case 'pa':
      if (!st.pay) return expired();
      if (v === 'full') return setAmount(chat, st, user, st.pay.due);
      if (v === 'rest') { st.pay.bank = r2(Math.max(0, st.pay.due - (st.pay.cash || 0))); return askSplitBankMode(chat, st); }
      return;
    case 'sbm': if (!st.pay) return expired(); st.pay.bankMode = v; setSt(chat, st); return finalizePayment(chat, user);
    case 'rmk':
      if (!st.pay) return expired();
      if (v === 'skip') return startPayment(chat, st);
      st.step = 'atype_remark'; setSt(chat, st); return send(chat, 'Type remark (e.g. "booking advance via OTA"):');
    // ---- collect
    case 'ci': {
      if (st.flow !== 'collect') return expired();
      const ledg = ledger(st.guest.id);
      if (v === 'ALL') st.pay = { purpose: 'collect', invoices: null, due: ledg.due };
      else st.pay = { purpose: 'collect', invoices: [v], due: invBal(v) };
      return startPayment(chat, st);
    }
    case 'adj': {
      const r = adjustGuest(v, null, user);
      send(chat, r.total > 0 ? '♻️ Adjusted ' + inr(r.total) + ' of advance against ' + r.rows.length + ' bill line(s).' : 'Nothing to adjust.');
      return onGuest(chat, { flow: 'collect' }, findGuest(v), user);
    }
    // ---- checkout
    case 'co':
      if (st.flow !== 'checkout' || !st.guest) return expired();
      if (v === 'pay') { st.pay = { purpose: 'settle', invoices: null, due: ledger(st.guest.id).due }; return startPayment(chat, st); }
      if (v === 'rfc' || v === 'rfb') { refundExcess(chat, st, user, v === 'rfc' ? 'Cash' : 'Bank'); return showCheckout(chat, st, user, false); }
      if (v === 'out') return checkOutGuest(chat, st);
      return;
    // ---- misc
    case 'pdf': return resendInvoice(chat, v);
    case 'void': if (!isAdmin(uid)) return; return voidInvoice(chat, v, user);
  }
}

// ---------------------------------------------------------------- guests
function findGuest(id) { return readAll(SH.GUEST).filter(g => String(g['Guest ID']) === String(id))[0]; }

function pickGuest(chat, flow) {
  const b0 = balances(), due = {}, adv = {};
  b0.inv.forEach(i => { if (i.bal > 0) due[i['Guest ID']] = r2((due[i['Guest ID']] || 0) + i.bal); });
  b0.rc.forEach(r => { if (r.unadj > 0) adv[r['Guest ID']] = r2((adv[r['Guest ID']] || 0) + r.unadj); });
  const money = flow === 'collect' || flow === 'checkout' || flow === 'ledger';
  const gs = readAll(SH.GUEST).filter(g => g.Status === 'In-House' || (money && (due[g['Guest ID']] || adv[g['Guest ID']]))).slice(0, 40);
  const rows = gs.map(g => {
    const id = g['Guest ID'];
    let t = g['Guest Name'] + ' • ' + (g['Room No'] || '-');
    if (due[id]) t += ' • Due ' + inr(due[id]);
    if (adv[id]) t += ' • Adv ' + inr(adv[id]);
    return [b(t, 'g:' + id)];
  });
  if (!money) rows.push([b('➕ New Guest (Check-in)', 'g:NEW')]);
  if (flow === 'bill') rows.push([b('🚶 Walk-in Customer', 'g:WALK')]);
  rows.push([b('🔎 Search other guest', 'g:SEARCH')]);
  rows.push(CANCEL_ROW);
  setSt(chat, { flow: flow, step: 'guest' });
  const title = { bill: '🧾 New bill – select guest:', advance: '💰 Receipt – select guest:', collect: '💳 Collect payment – select guest:', checkout: '🏁 Checkout – select guest:', ledger: '📒 Ledger – select guest:' }[flow];
  send(chat, title + (gs.length ? '' : '\n<i>(no guests listed yet)</i>'), ik(rows));
}

function searchGuests(chat, st, text) {
  const q = text.toLowerCase();
  const res = readAll(SH.GUEST).filter(g => [g['Guest Name'], g['Room No'], g.Mobile].join(' ').toLowerCase().indexOf(q) >= 0).slice(-20).reverse();
  if (!res.length) return send(chat, 'No guest found. Type again, or /cancel.');
  send(chat, 'Select guest:', ik(res.map(g => [b(g['Guest Name'] + ' • ' + (g['Room No'] || '-') + ' • ' + g.Status, 'g:' + g['Guest ID'])]).concat([CANCEL_ROW])));
}

function createGuest(name, room, mobile, status) {
  return withLock(() => {
    let max = 0;
    readAll(SH.GUEST).forEach(g => { const k = parseInt(String(g['Guest ID']).replace(/\D/g, ''), 10); if (k > max) max = k; });
    const g = { 'Guest ID': 'G' + String(max + 1).padStart(4, '0'), 'Guest Name': name, 'Room No': room, 'Mobile': mobile || '', 'Check-in': todayDate(), 'Status': status };
    appendRows(SH.GUEST, [g]);
    return g;
  });
}
function finishNewGuest(chat, st, user) {
  if (!st.ng) return send(chat, '⌛ Expired, start again.', MAIN_KB);
  const g = createGuest(st.ng.name, st.ng.room, st.ng.mobile, 'In-House');
  send(chat, '✅ Checked-in <b>' + esc(g['Guest Name']) + '</b> (Room ' + esc(g['Room No']) + ') – ID ' + g['Guest ID']);
  if (st.flow === 'guests') { clrSt(chat); return showGuestCard(chat, g['Guest ID']); }
  delete st.ng;
  return onGuest(chat, st, g, user);
}
function finishWalkin(chat, st, user, name) {
  if (st.flow !== 'bill') return send(chat, '⌛ Expired, start again.', MAIN_KB);
  const g = createGuest(name, 'Walk-in', '', 'Walk-in');
  return onGuest(chat, st, g, user);
}

function onGuest(chat, st, g, user) {
  if (!g) return send(chat, 'Guest not found.', MAIN_KB);
  st.guest = { id: String(g['Guest ID']), name: String(g['Guest Name']), room: String(g['Room No'] || '') };
  switch (st.flow) {
    case 'bill': st.cart = []; st.disc = { type: 'pct', v: 0 }; st.ref = null; st.step = 'items'; setSt(chat, st); return showCategories(chat, st);
    case 'advance': st.step = 'atype'; setSt(chat, st);
      return send(chat, '💰 Receipt from <b>' + esc(st.guest.name) + '</b> (Room ' + esc(st.guest.room) + ')\nType of receipt?',
        ik([[b('💰 Advance', 'at:Advance'), b('🔁 Ad-hoc Payment', 'at:Ad-hoc')], CANCEL_ROW]));
    case 'collect': return showCollect(chat, st);
    case 'checkout': return showCheckout(chat, st, user, true);
    case 'ledger': clrSt(chat); return showGuestCard(chat, st.guest.id);
    case 'guests': clrSt(chat); return showGuestCard(chat, st.guest.id);
  }
}

function showGuests(chat) {
  const gs = readAll(SH.GUEST).filter(g => g.Status === 'In-House');
  const rows = gs.map(g => [b(g['Guest Name'] + ' • Room ' + g['Room No'], 'gc:' + g['Guest ID'])]);
  rows.push([b('➕ Check-in New Guest', 'gn'), b('🔎 Search', 'gs')]);
  send(chat, '👤 In-house guests: <b>' + gs.length + '</b>', ik(rows));
}
function showGuestCard(chat, gid) {
  const g = findGuest(gid);
  if (!g) return send(chat, 'Guest not found.');
  send(chat, ledgerText(g, ledger(gid)), ik([
    [b('🧾 New Bill', 'gb:' + gid), b('💰 Advance', 'ga:' + gid)],
    [b('💳 Collect', 'gp:' + gid), b('🏁 Checkout', 'gx:' + gid)]
  ]));
}
function ledgerText(g, L) {
  let t = '👤 <b>' + esc(g['Guest Name']) + '</b> • Room ' + esc(g['Room No']) + ' • ' + esc(g.Status) + '\n';
  if (g.Mobile) t += '📞 ' + esc(g.Mobile) + '\n';
  t += '\n<b>Bills</b>\n';
  t += L.invs.length ? L.invs.map(i => (i.bal > 0 ? '⏳ ' : '✅ ') + esc(i['Invoice No']) + ' • ' + fmtD(i.Date) + ' • ' + inr(i['Grand Total']) + (i.bal > 0 ? ' • Bal ' + inr(i.bal) : '')).join('\n') : '—';
  t += '\n\n<b>Receipts</b>\n';
  t += L.rcs.length ? L.rcs.map(r => '• ' + esc(r['Receipt No']) + ' • ' + esc(r.Type) + ' • ' + inr(r.Total) + (r.unadj > 0 ? ' • Unadj ' + inr(r.unadj) : '')).join('\n') : '—';
  t += '\n\nTotal billed: <b>' + inr(L.billed) + '</b>\nTotal received (net): <b>' + inr(L.received) + '</b>\n';
  if (L.due > 0) t += '🔴 Balance due: <b>' + inr(L.due) + '</b>\n';
  if (L.excess > 0) t += '🟢 Unadjusted advance: <b>' + inr(L.excess) + '</b>\n';
  if (!(L.due > 0) && !(L.excess > 0)) t += '✅ Fully settled\n';
  return t;
}

// ---------------------------------------------------------------- item selection
function showCategories(chat, st, mid) {
  const cats = categories(), rows = [];
  for (let i = 0; i < cats.length; i += 2) rows.push(cats.slice(i, i + 2).map((c, j) => b(c, 'cat:' + (i + j) + ':0')));
  if (st.cart && st.cart.length) rows.push([b('🛒 View Cart (' + st.cart.length + ')', 'cart:view')]);
  rows.push([b('❌ Cancel Bill', 'x')]);
  edit(chat, mid, '🧾 Bill for <b>' + esc(st.guest.name) + '</b> (Room ' + esc(st.guest.room) + ')\nPick a category, or type item name / code.\n<i>Quick add: BF01 x2, SH03, SH15 2 @20</i>', ik(rows));
}
function showCatItems(chat, st, ci, pg, mid) {
  const cat = categories()[ci], items = menu().filter(i => i.cat === cat), PER = 10;
  const pages = Math.max(1, Math.ceil(items.length / PER));
  pg = Math.min(Math.max(0, pg), pages - 1);
  const rows = items.slice(pg * PER, pg * PER + PER).map(i => [b(i.name + ' – ' + (i.rate > 0 ? inr(i.rate) : 'MRP'), 'itm:' + i.code)]);
  const nav = [];
  if (pg > 0) nav.push(b('◀ Prev', 'cat:' + ci + ':' + (pg - 1)));
  if (pg < pages - 1) nav.push(b('Next ▶', 'cat:' + ci + ':' + (pg + 1)));
  if (nav.length) rows.push(nav);
  rows.push([b('⬅ Categories', 'cats')].concat(st.cart.length ? [b('🛒 Cart (' + st.cart.length + ')', 'cart:view')] : []));
  edit(chat, mid, '📂 <b>' + esc(cat) + '</b>' + (pages > 1 ? ' (' + (pg + 1) + '/' + pages + ')' : ''), ik(rows));
}
function selectItem(chat, st, code) {
  const it = menuMap()[code];
  if (!it) return send(chat, 'Item not found or inactive. /refresh if you just changed the menu.');
  st.pend = { c: it.code };
  if (!(it.rate > 0)) { st.step = 'rate'; setSt(chat, st); return send(chat, 'Type the rate (MRP) for <b>' + esc(it.name) + '</b>:'); }
  st.pend.r = it.rate;
  return askQty(chat, st);
}
function askQty(chat, st) {
  const it = menuMap()[st.pend.c];
  st.step = 'qty'; setSt(chat, st);
  send(chat, '<b>' + esc(it.name) + '</b> @ ' + inr(st.pend.r) + '\nQuantity? (tap or type)', ik([
    [1, 2, 3, 4].map(n => b(String(n), 'qty:' + n)),
    [5, 6, 8, 10].map(n => b(String(n), 'qty:' + n)),
    [b('✏️ Other', 'qty:o'), b('⬅ Back', 'cats')]
  ]));
}
function pushCart(st, it, q, r) {
  const ex = st.cart.filter(x => x.c === it.code && x.r === r)[0];
  if (ex) ex.q = r2(ex.q + q);
  else st.cart.push({ c: it.code, n: it.name, k: it.cat, q: q, r: r, t: it.tax });
}
function addItem(chat, st, q) {
  const it = menuMap()[st.pend.c];
  if (!it) return send(chat, 'Item not found.');
  pushCart(st, it, q, r2(st.pend.r));
  delete st.pend; st.step = 'items'; setSt(chat, st);
  return showCart(chat, st, '✅ Added ' + q + ' × ' + esc(it.name));
}
function quickAdd(chat, st, text) {
  const mm = menuMap();
  const re = /^([A-Za-z]{2}\d{2,3})\s*(?:[x×*]\s*)?(\d+(?:\.\d+)?)?\s*(?:@\s*(\d+(?:\.\d+)?))?$/;
  const toks = text.split(/[,\n;]+/).map(s => s.trim()).filter(Boolean);
  const parsed = toks.map(t => {
    const m = t.match(re);
    return m && mm[m[1].toUpperCase()] ? { it: mm[m[1].toUpperCase()], q: m[2] ? Number(m[2]) : 1, r: m[3] ? Number(m[3]) : null } : null;
  });
  if (parsed.length && parsed.every(Boolean)) {
    const added = []; let needRate = null;
    parsed.forEach(p => {
      const rate = p.r || p.it.rate;
      if (!(rate > 0)) { needRate = needRate || p; return; }
      pushCart(st, p.it, p.q, r2(rate)); added.push(p.q + ' × ' + esc(p.it.name));
    });
    if (needRate) {
      st.pend = { c: needRate.it.code, q: needRate.q }; st.step = 'rate'; setSt(chat, st);
      return send(chat, (added.length ? '✅ Added:\n' + added.join('\n') + '\n\n' : '') + 'Type the rate (MRP) for <b>' + esc(needRate.it.name) + '</b>:');
    }
    setSt(chat, st);
    return showCart(chat, st, '✅ Added:\n' + added.join('\n'));
  }
  const q = text.toLowerCase();
  const res = menu().filter(i => i.name.toLowerCase().indexOf(q) >= 0 || i.code.toLowerCase() === q).slice(0, 15);
  if (!res.length) return send(chat, '❓ No item matches “' + esc(text) + '”. Try another word or pick a category.', ik([[b('📂 Categories', 'cats')]]));
  send(chat, '🔎 Results for “' + esc(text) + '”:', ik(res.map(i => [b(i.name + ' – ' + (i.rate > 0 ? inr(i.rate) : 'MRP') + ' [' + i.code + ']', 'itm:' + i.code)]).concat([[b('📂 Categories', 'cats')]])));
}
function showCart(chat, st, head) {
  const c = calc(st.cart, { type: 'pct', v: 0 });
  let t = head + '\n\n🛒 <b>Cart – ' + esc(st.guest.name) + '</b>\n';
  t += st.cart.length ? st.cart.map((x, i) => (i + 1) + '. ' + esc(x.n) + ' — ' + x.q + ' × ' + inr(x.r) + ' = ' + inr(x.q * x.r) + (x.t === 'MRP' ? ' (MRP)' : '')).join('\n') : '<i>empty</i>';
  t += '\n\nItems total: <b>' + inr(c.gstSub + c.mrpSub) + '</b> (before discount & GST)';
  send(chat, t, ik([
    [b('➕ Add More', 'cart:add'), b('🗑 Remove', 'cart:del')],
    [b('✅ Done – Next', 'cart:done')],
    [b('❌ Cancel Bill', 'x')]
  ]));
}

// ---------------------------------------------------------------- discount, reference, preview, save
function askDiscount(chat, st) {
  st.step = 'disc'; setSt(chat, st);
  const q = String(S()['Quick Discount %'] || '5,10,15,20').split(',').map(s => s.trim()).filter(Boolean);
  send(chat, '🏷 Discount? (applies on food items, not on MRP items)', ik([
    [b('No Discount', 'disc:0')],
    q.map(p => b(p + '%', 'disc:' + p)),
    [b('✏️ Custom %', 'disc:pct'), b('₹ Flat Amount', 'disc:amt')]
  ]));
}
function askRef(chat, st) {
  st.step = 'ref'; setSt(chat, st);
  const refs = readAll(SH.REF).filter(r => r['Reference Name'] && !/^(no|n|false)$/i.test(String(r.Active).trim()));
  const rows = [[b('🚫 No Reference', 'ref:none')]];
  refs.slice(0, 30).forEach(r => rows.push([b(r['Reference Name'] + ' (' + (Number(r['Commission %']) || 0) + '%)', 'ref:' + r._row)]));
  rows.push([b('➕ New Reference', 'ref:new')]);
  send(chat, '🤝 Reference / agent for commission?', ik(rows));
}
function saveNewRef(chat, st, pct) {
  appendRows(SH.REF, [{ 'Reference Name': st.newRef.name, 'Commission %': pct, 'Active': 'Yes' }]);
  st.ref = { name: st.newRef.name, pct: pct }; delete st.newRef;
  return preview(chat, st);
}
function preview(chat, st) {
  const c = calc(st.cart, st.disc);
  st.step = 'confirm'; setSt(chat, st);
  const h = { no: 'PREVIEW', date: todayDate(), time: nowTime(), guest: st.guest.name, room: st.guest.room, ref: st.ref ? st.ref.name : '' };
  send(chat, '👀 <b>Check & confirm</b>\n' + billText(h, st.cart.map(x => ({ name: x.n, qty: x.q, rate: x.r, tax: x.t })), c) +
    (st.ref ? '\nCommission to ' + esc(st.ref.name) + ': ' + inr(c.taxable * st.ref.pct / 100) + ' (' + st.ref.pct + '% of taxable)' : ''),
    ik([[b('✅ Save Bill', 'bill:save')], [b('✏️ Edit Items', 'bill:edit'), b('❌ Cancel', 'x')]]));
}

function saveBill(chat, user) {
  const res = withLock(() => {
    const st = getSt(chat);
    if (!st || st.step !== 'confirm' || !st.cart || !st.cart.length) return null; // double-tap guard
    st.step = 'saving'; setSt(chat, st);
    const s = S(), d = todayDate(), c = calc(st.cart, st.disc);
    const no = nextNo(SH.INV, s['Invoice Prefix'] || 'SH', d, s['Invoice Start No']);
    const pct = st.ref ? Number(st.ref.pct) || 0 : 0;
    const row = appendRows(SH.INV, [{
      'Invoice No': no, 'Date': d, 'Time': nowTime(), 'Guest ID': st.guest.id, 'Guest Name': st.guest.name, 'Room No': st.guest.room,
      'Total Qty': c.qty, 'Sub Total (GST Items)': c.gstSub, 'Sub Total (MRP Items)': c.mrpSub, 'Discount %': c.discPct,
      'Discount Amt': c.discAmt, 'Taxable Value': c.taxable, 'CGST': c.cgst, 'SGST': c.sgst, 'Round Off': c.roundOff,
      'Grand Total': c.grand, 'Reference': st.ref ? st.ref.name : '', 'Commission %': pct, 'Commission Amt': r2(c.taxable * pct / 100),
      'Status': 'Active', 'Created By': user
    }], INV_F);
    appendRows(SH.ITEMS, st.cart.map(x => ({
      'Invoice No': no, 'Date': d, 'Guest Name': st.guest.name, 'Item Code': x.c, 'Item Name': x.n, 'Category': x.k,
      'Qty': x.q, 'Rate': x.r, 'Amount': r2(x.q * x.r), 'Tax Type': x.t, 'Status': 'Active'
    })));
    return { no: no, row: row, guest: st.guest };
  });
  if (!res) return;
  sendInvoice(chat, res.no, res.row);
  return askBillPayment(chat, res.guest, res.no);
}

function askBillPayment(chat, guest, no) {
  const b0 = balances();
  const inv = b0.inv.filter(i => i['Invoice No'] === no)[0];
  const adv = r2(b0.rc.filter(r => String(r['Guest ID']) === String(guest.id)).reduce((s, r) => s + Math.max(0, r.unadj), 0));
  setSt(chat, { flow: 'billpay', step: 'bp', guest: guest, invoiceNo: no });
  const rows = [[b('💵 Pay Now ' + inr(inv.bal), 'bp:pay')]];
  if (adv > 0) rows.push([b('♻️ Adjust from Advance (' + inr(adv) + ' available)', 'bp:adv')]);
  rows.push([b('⏳ Keep Pending – Pay at Checkout', 'bp:pend')]);
  send(chat, 'How is bill <b>' + esc(no) + '</b> (' + inr(inv.bal) + ' due) being settled?', ik(rows));
}
function invBal(no) { const i = balances().inv.filter(x => x['Invoice No'] === no)[0]; return i ? i.bal : 0; }

// ---------------------------------------------------------------- payment flow
function startPayment(chat, st) {
  if (st.pay.purpose === 'advance' && st.pay.remarks === undefined) {
    st.pay.remarks = ''; st.step = 'rmk'; setSt(chat, st);
    return send(chat, 'Add a remark for this ' + esc(st.pay.type) + '?', ik([[b('Skip', 'rmk:skip'), b('✏️ Add remark', 'rmk:add')]]));
  }
  st.step = 'pmode'; setSt(chat, st);
  send(chat, (st.pay.due > 0 ? 'Amount due: <b>' + inr(st.pay.due) + '</b>\n' : '') + 'Select payment mode:', ik([
    [b('💵 Cash', 'pm:Cash'), b('📱 UPI', 'pm:UPI')],
    [b('💳 Card', 'pm:Card'), b('🏦 Bank Transfer', 'pm:Bank Transfer')],
    [b('🔀 Split – part Cash + part Bank', 'pm:Split')],
    CANCEL_ROW
  ]));
}
function setAmount(chat, st, user, amt) {
  amt = r2(amt);
  if (st.pay.mode === 'Cash') { st.pay.cash = amt; st.pay.bank = 0; st.pay.bankMode = ''; }
  else { st.pay.cash = 0; st.pay.bank = amt; st.pay.bankMode = st.pay.mode; }
  setSt(chat, st);
  return finalizePayment(chat, user);
}
function askSplitBankMode(chat, st) {
  st.step = 'split_mode'; setSt(chat, st);
  send(chat, 'Cash ' + inr(st.pay.cash) + ' + Bank ' + inr(st.pay.bank) + ' = <b>' + inr(st.pay.cash + st.pay.bank) + '</b>\nBank part received via?',
    ik([[b('📱 UPI', 'sbm:UPI'), b('💳 Card', 'sbm:Card'), b('🏦 Transfer', 'sbm:Bank Transfer')]]));
}

function finalizePayment(chat, user) {
  const out = withLock(() => {
    const st = getSt(chat);
    if (!st || !st.pay || st.step === 'saving') return null;
    const p = st.pay, total = r2((p.cash || 0) + (p.bank || 0));
    if (!(total > 0)) return { err: 'Amount must be more than zero.' };
    st.step = 'saving'; setSt(chat, st);
    const s = S(), d = todayDate();
    const no = nextNo(SH.RC, s['Receipt Prefix'] || 'RC', d, 1);
    const type = p.purpose === 'advance' ? p.type : (p.purpose === 'settle' ? 'Checkout Payment' : 'Bill Payment');
    appendRows(SH.RC, [{
      'Receipt No': no, 'Date': d, 'Time': nowTime(), 'Guest ID': st.guest.id, 'Guest Name': st.guest.name, 'Room No': st.guest.room,
      'Type': type, 'Cash': p.cash || 0, 'Bank': p.bank || 0, 'Bank Mode': p.bankMode || '', 'Total': total,
      'Remarks': p.remarks || '', 'Received By': user
    }], RC_F);
    let rows = [];
    if (p.purpose !== 'advance') {
      const inv = balances().inv;
      const invs = p.invoices
        ? p.invoices.map(n => inv.filter(i => i['Invoice No'] === n)[0]).filter(i => i && i.bal > 0)
        : inv.filter(i => String(i['Guest ID']) === String(st.guest.id) && i.bal > 0);
      rows = allocate([{ 'Receipt No': no, unadj: total }], invs, 'Payment', user, st.guest.name);
    }
    return { st: st, no: no, type: type, total: total, rows: rows };
  });
  if (!out) return;
  if (out.err) return send(chat, out.err);
  const st = out.st, p = st.pay;
  const used = r2(out.rows.reduce((a, r) => a + r.Amount, 0)), left = r2(out.total - used);
  let t = '✅ <b>Receipt ' + esc(out.no) + '</b>\n' + esc(st.guest.name) + ' (Room ' + esc(st.guest.room) + ')\nType: ' + esc(out.type) + '\n';
  if (p.cash) t += 'Cash: ' + inr(p.cash) + '\n';
  if (p.bank) t += 'Bank (' + esc(p.bankMode) + '): ' + inr(p.bank) + '\n';
  t += 'Total: <b>' + inr(out.total) + '</b>\n';
  if (out.rows.length) t += '\nAdjusted against:\n' + out.rows.map(r => '• ' + esc(r['Invoice No']) + ' – ' + inr(r.Amount)).join('\n') + '\n';
  if (left > 0) t += '\n🟢 Unadjusted (kept as advance): <b>' + inr(left) + '</b>';
  const paidInv = {}; out.rows.forEach(r => paidInv[r['Invoice No']] = 1);
  const btns = Object.keys(paidInv).slice(0, 5).map(n => [b('📄 Invoice ' + n, 'pdf:' + n)]);
  if (S()['Send PDF'] && !/^no$/i.test(String(S()['Send PDF']))) sendReceiptPdf(chat, out.no);
  send(chat, t, btns.length ? ik(btns) : MAIN_KB);
  if (p.purpose === 'settle') { delete st.pay; st.step = 'co'; return showCheckout(chat, st, user, false); }
  clrSt(chat);
}

// ---------------------------------------------------------------- collect & checkout
function showCollect(chat, st) {
  const L = ledger(st.guest.id), pend = L.invs.filter(i => i.bal > 0);
  if (!pend.length) {
    clrSt(chat);
    return send(chat, '✅ No pending bills for <b>' + esc(st.guest.name) + '</b>.' + (L.excess > 0 ? '\nUnadjusted advance: ' + inr(L.excess) : ''), MAIN_KB);
  }
  st.step = 'collect'; setSt(chat, st);
  const rows = pend.slice(0, 30).map(i => [b(i['Invoice No'] + ' • ' + fmtD(i.Date) + ' • Bal ' + inr(i.bal), 'ci:' + i['Invoice No'])]);
  if (pend.length > 1) rows.unshift([b('💰 Pay ALL pending ' + inr(L.due), 'ci:ALL')]);
  if (L.excess > 0) rows.push([b('♻️ First adjust advance ' + inr(L.excess), 'adj:' + st.guest.id)]);
  rows.push(CANCEL_ROW);
  send(chat, '💳 <b>' + esc(st.guest.name) + '</b> – pending ' + inr(L.due) + '\nSelect bill(s) to collect against:', ik(rows));
}

function showCheckout(chat, st, user, doAdjust) {
  let head = '';
  if (doAdjust) {
    const r = adjustGuest(st.guest.id, null, user);
    if (r.total > 0) head = '♻️ Auto-adjusted advance <b>' + inr(r.total) + '</b> against pending bills (oldest first).\n\n';
  }
  const g = findGuest(st.guest.id), L = ledger(st.guest.id);
  st.flow = 'checkout'; st.step = 'co'; setSt(chat, st);
  const rows = [];
  if (L.due > 0) rows.push([b('💵 Collect Balance ' + inr(L.due), 'co:pay')]);
  if (L.excess > 0) rows.push([b('↩️ Refund ' + inr(L.excess) + ' Cash', 'co:rfc'), b('↩️ Refund via Bank', 'co:rfb')]);
  rows.push([b('✅ Mark Checked-out', 'co:out')]);
  rows.push([b('Close', 'x')]);
  send(chat, '🏁 <b>Checkout</b>\n' + head + ledgerText(g, L), ik(rows));
}

function refundExcess(chat, st, user, mode) {
  const out = withLock(() => {
    const rcs = balances().rc.filter(r => String(r['Guest ID']) === String(st.guest.id) && r.unadj > 0);
    const amt = r2(rcs.reduce((a, r) => a + r.unadj, 0));
    if (!(amt > 0)) return null;
    const no = nextNo(SH.RC, S()['Refund Prefix'] || 'RF', todayDate(), 1);
    appendRows(SH.RC, [{
      'Receipt No': no, 'Date': todayDate(), 'Time': nowTime(), 'Guest ID': st.guest.id, 'Guest Name': st.guest.name, 'Room No': st.guest.room,
      'Type': 'Refund', 'Cash': mode === 'Cash' ? -amt : 0, 'Bank': mode === 'Cash' ? 0 : -amt, 'Bank Mode': mode === 'Cash' ? '' : 'Bank',
      'Total': -amt, 'Remarks': 'Excess advance refunded', 'Received By': user
    }], RC_F);
    allocate(rcs, [{ 'Invoice No': no, bal: amt }], 'Refund', user, st.guest.name);
    return { no: no, amt: amt };
  });
  if (out) send(chat, '↩️ Refunded <b>' + inr(out.amt) + '</b> by ' + mode + ' – ' + esc(out.no));
}

function checkOutGuest(chat, st) {
  const L = ledger(st.guest.id), g = findGuest(st.guest.id);
  if (g) { setCell(SH.GUEST, g._row, 'Status', 'Checked-out'); setCell(SH.GUEST, g._row, 'Check-out', todayDate()); }
  clrSt(chat);
  send(chat, '✅ <b>' + esc(st.guest.name) + '</b> checked-out.' +
    (L.due > 0 ? '\n⚠️ Balance ' + inr(L.due) + ' is still pending – it stays in Pending Bills.' : '') +
    (L.excess > 0 ? '\nℹ️ Unadjusted advance ' + inr(L.excess) + ' still on record.' : ''), MAIN_KB);
}

// ---------------------------------------------------------------- reports in chat
function showPending(chat) {
  const b0 = balances(), pend = b0.inv.filter(i => i.bal > 0);
  if (!pend.length) return send(chat, '✅ No pending invoices.');
  const by = {};
  pend.forEach(i => { const k = i['Guest ID']; (by[k] = by[k] || []).push(i); });
  let t = '📋 <b>Pending invoices</b>\n', tot = 0;
  Object.keys(by).forEach(k => {
    const l = by[k], s = r2(l.reduce((a, i) => a + i.bal, 0)); tot += s;
    t += '\n👤 <b>' + esc(l[0]['Guest Name']) + '</b> (Room ' + esc(l[0]['Room No']) + ') – ' + inr(s) + '\n';
    t += l.map(i => '   ' + esc(i['Invoice No']) + ' • ' + fmtD(i.Date) + ' • ' + inr(i['Grand Total']) + ' • Bal ' + inr(i.bal)).join('\n') + '\n';
  });
  t += '\n<b>Total pending: ' + inr(tot) + '</b>';
  send(chat, t);
}
function showUnadjusted(chat) {
  const l = balances().rc.filter(r => r.unadj > 0);
  if (!l.length) return send(chat, '✅ No unadjusted receipts.');
  const tot = r2(l.reduce((a, r) => a + r.unadj, 0));
  send(chat, '📥 <b>Unadjusted receipts</b>\n\n' + l.map(r => '• ' + esc(r['Receipt No']) + ' • ' + fmtD(r.Date) + '\n   ' + esc(r['Guest Name']) + ' (Room ' + esc(r['Room No']) + ') • ' + esc(r.Type) + ' • Recd ' + inr(r.Total) + ' • <b>Unadj ' + inr(r.unadj) + '</b>').join('\n') +
    '\n\n<b>Total unadjusted: ' + inr(tot) + '</b>');
}
function showDay(chat, arg) {
  let day = todayDate();
  const m = String(arg || '').match(/^(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{4})$/);
  if (m) day = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  const key = fmtD(day), b0 = balances();
  const inv = b0.inv.filter(i => fmtD(i.Date) === key && i.Status !== 'Cancelled');
  const rc = b0.rc.filter(r => fmtD(r.Date) === key);
  const sum = (a, f) => r2(a.reduce((s, x) => s + (Number(x[f]) || 0), 0));
  send(chat, '📊 <b>Summary ' + key + '</b>\n\n' +
    '🧾 Bills: ' + inv.length + '\nFood sub-total: ' + inr(sum(inv, 'Sub Total (GST Items)')) + '\nMRP items: ' + inr(sum(inv, 'Sub Total (MRP Items)')) +
    '\nDiscount: ' + inr(sum(inv, 'Discount Amt')) + '\nTaxable: ' + inr(sum(inv, 'Taxable Value')) +
    '\nCGST: ' + inr(sum(inv, 'CGST')) + ' | SGST: ' + inr(sum(inv, 'SGST')) + '\n<b>Sales (Grand Total): ' + inr(sum(inv, 'Grand Total')) + '</b>' +
    '\nCommission payable: ' + inr(sum(inv, 'Commission Amt')) +
    '\n\n💰 Collections (net of refunds)\nCash: ' + inr(sum(rc, 'Cash')) + '\nBank: ' + inr(sum(rc, 'Bank')) + '\n<b>Total: ' + inr(sum(rc, 'Total')) + '</b>' +
    '\n\n📌 Overall pending bills: ' + inr(b0.inv.reduce((s, i) => s + Math.max(0, i.bal), 0)) +
    '\n📥 Overall unadjusted receipts: ' + inr(b0.rc.reduce((s, r) => s + Math.max(0, r.unadj), 0)));
}

function voidInvoice(chat, no, user) {
  const r = withLock(() => {
    const inv = readAll(SH.INV).filter(i => i['Invoice No'] === no)[0];
    if (!inv) return 'Invoice not found.';
    if (inv.Status === 'Cancelled') return 'Already cancelled.';
    setCell(SH.INV, inv._row, 'Status', 'Cancelled');
    readAll(SH.ITEMS).filter(x => x['Invoice No'] === no).forEach(x => setCell(SH.ITEMS, x._row, 'Status', 'Cancelled'));
    const adj = readAll(SH.ADJ).filter(a => a['Invoice No'] === no);
    const released = r2(adj.reduce((s, a) => s + Number(a.Amount), 0));
    adj.map(a => a._row).sort((a, b2) => b2 - a).forEach(rw => sh(SH.ADJ).deleteRow(rw));
    return '🗑 Invoice <b>' + esc(no) + '</b> cancelled by ' + esc(user) + '.' + (released > 0 ? '\n' + inr(released) + ' released back as unadjusted receipts.' : '');
  });
  send(chat, r, MAIN_KB);
}

// ---------------------------------------------------------------- invoice text & PDF
function billText(h, items, c, pay) {
  const W = 32, s = S();
  const lr = (l, r) => { l = String(l); r = String(r); return l + ' '.repeat(Math.max(1, W - l.length - r.length)) + r; };
  const L = [];
  L.push(String(s['Business Name'] || '').toUpperCase().slice(0, W));
  if (s.GSTIN) L.push('GSTIN: ' + s.GSTIN);
  L.push('-'.repeat(W));
  L.push('Bill : ' + h.no); L.push('Date : ' + fmtD(h.date) + ' ' + (h.time || ''));
  L.push('Guest: ' + String(h.guest).slice(0, W - 7)); L.push('Room : ' + h.room);
  L.push('-'.repeat(W));
  items.forEach((it, i) => {
    L.push((i + 1) + '. ' + String(it.name).slice(0, W - 4) + (it.tax === 'MRP' ? '*' : ''));
    L.push(lr('   ' + it.qty + ' x ' + f2(it.rate), f2(it.qty * it.rate)));
  });
  L.push('-'.repeat(W));
  if (c.mrpSub) L.push(lr('Sub Total (On MRP)*', f2(c.mrpSub)));
  L.push(lr('Sub Total', f2(c.gstSub)));
  if (c.discAmt) L.push(lr('Discount @' + c.discPct + '%', '-' + f2(c.discAmt)));
  L.push(lr('Taxable Value', f2(c.taxable)));
  L.push(lr('CGST @' + c.CG + '%', f2(c.cgst)));
  L.push(lr('SGST @' + c.SG + '%', f2(c.sgst)));
  if (c.roundOff) L.push(lr('Round Off', f2(c.roundOff)));
  L.push('='.repeat(W));
  L.push(lr('GRAND TOTAL  Rs.', f2(c.grand)));
  L.push('='.repeat(W));
  L.push('Total Qty: ' + c.qty);
  if (h.ref) L.push('Ref: ' + h.ref);
  if (pay) { L.push(lr('Paid / Adjusted', f2(pay.paid))); L.push(lr('Balance', f2(pay.bal))); }
  return '<pre>' + esc(L.join('\n')) + '</pre>';
}

function getInvoice(no) {
  const b0 = balances();
  const inv = b0.inv.filter(i => i['Invoice No'] === no)[0];
  if (!inv) return null;
  const items = readAll(SH.ITEMS).filter(x => x['Invoice No'] === no)
    .map(x => ({ name: x['Item Name'], qty: Number(x.Qty), rate: Number(x.Rate), tax: x['Tax Type'] }));
  const rcMap = {}; b0.rc.forEach(r => rcMap[r['Receipt No']] = r);
  const adj = b0.adj.filter(a => a['Invoice No'] === no).map(a => ({ no: a['Receipt No'], amt: Number(a.Amount), rc: rcMap[a['Receipt No']] || {} }));
  const c = {
    gstSub: Number(inv['Sub Total (GST Items)']), mrpSub: Number(inv['Sub Total (MRP Items)']), discPct: Number(inv['Discount %']),
    discAmt: Number(inv['Discount Amt']), taxable: Number(inv['Taxable Value']), cgst: Number(inv.CGST), sgst: Number(inv.SGST),
    CG: Number(S()['CGST %']) || 2.5, SG: Number(S()['SGST %']) || 2.5, roundOff: Number(inv['Round Off']),
    grand: Number(inv['Grand Total']), qty: Number(inv['Total Qty'])
  };
  return { inv: inv, items: items, adj: adj, c: c };
}

function sendInvoice(chat, no, row) {
  const X = getInvoice(no);
  if (!X) return send(chat, 'Invoice ' + esc(no) + ' not found.');
  const h = { no: no, date: X.inv.Date, time: X.inv.Time, guest: X.inv['Guest Name'], room: X.inv['Room No'], ref: X.inv.Reference };
  send(chat, (X.inv.Status === 'Cancelled' ? '🗑 <b>CANCELLED</b>\n' : '✅ <b>Invoice saved</b>\n') +
    billText(h, X.items, X.c, { paid: X.inv.paid, bal: X.inv.bal }));
  if (/^no$/i.test(String(S()['Send PDF'] || 'Yes'))) return;
  const blob = invoicePdf(X);
  try {
    const fid = S()['Invoice Folder ID'];
    if (fid && row) {
      const f = DriveApp.getFolderById(fid).createFile(blob);
      setCell(SH.INV, row, 'PDF Link', f.getUrl());
    }
  } catch (e) { console.error(e); }
  sendDoc(chat, blob, '🧾 ' + esc(no) + ' • ' + esc(X.inv['Guest Name']) + ' • ' + inr(X.c.grand));
}
function resendInvoice(chat, no) { return sendInvoice(chat, no, null); }

function pdfShell(title, body) {
  const s = S();
  return '<html><head><meta charset="utf-8"><style>' +
    'body{font-family:Arial,Helvetica,sans-serif;font-size:11px;color:#111;margin:0}' +
    '.w{width:560px;margin:0 auto;padding:18px}.c{text-align:center}.r{text-align:right}' +
    'h1{font-size:17px;margin:0 0 2px 0;text-align:center;letter-spacing:1px}' +
    'table{width:100%;border-collapse:collapse}th{border-top:1px solid #000;border-bottom:1px solid #000;padding:5px 3px;text-align:left}' +
    'td{padding:3px}.box{border:1px solid #000;padding:4px;margin:8px 0;font-weight:bold;text-align:center;letter-spacing:2px}' +
    '.g td{border-top:1.5px solid #000;border-bottom:1.5px solid #000;font-weight:bold;font-size:13px;padding:6px 3px}' +
    '.m{color:#555;font-size:10px}</style></head><body><div class="w">' +
    '<h1>' + esc(s['Business Name'] || '') + '</h1>' +
    '<div class="c">' + esc(s['Bill Title'] || '') + (s.Address ? '<br>' + esc(s.Address) : '') +
    '<br>Ph: ' + esc(s.Phone || '') + ' &nbsp;|&nbsp; ' + esc(s.Email || '') +
    '<br>GSTIN: ' + esc(s.GSTIN || '') + ' &nbsp;|&nbsp; PAN: ' + esc(s.PAN || '') + '</div>' +
    '<div class="box">' + title + '</div>' + body +
    '<p class="c m" style="margin-top:14px">' + esc(s.Footer || 'Thank You, Please Visit Again') + '<br>This is a computer generated document.</p></div></body></html>';
}

function invoicePdf(X) {
  const i = X.inv, c = X.c, s = S(), mo = n => 'Rs. ' + f2(n);
  const type = /walk/i.test(String(i['Room No'])) ? 'Dine-in / Walk-in' : 'Room Service (In-house)';
  let body = '<table><tr><td>Bill No: <b>' + esc(i['Invoice No']) + '</b></td><td class="r">Date: ' + fmtD(i.Date) + ' ' + esc(i.Time) + '</td></tr>' +
    '<tr><td>Guest: <b>' + esc(i['Guest Name']) + '</b></td><td class="r">Room: ' + esc(i['Room No']) + '</td></tr>' +
    '<tr><td>Type: ' + type + '</td><td class="r">SAC: ' + esc(s['SAC Code'] || '996331') + '</td></tr></table>' +
    '<table style="margin-top:8px"><tr><th>#</th><th>Description</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>';
  X.items.forEach((it, k) => {
    body += '<tr><td>' + (k + 1) + '</td><td>' + esc(it.name) + (it.tax === 'MRP' ? ' (MRP)' : '') + '</td><td class="r">' + it.qty +
      '</td><td class="r">' + f2(it.rate) + '</td><td class="r">' + f2(it.qty * it.rate) + '</td></tr>';
  });
  body += '</table><table style="margin-top:6px;border-top:1px dashed #000">';
  const row = (l, v) => { body += '<tr><td>' + l + '</td><td class="r">' + v + '</td></tr>'; };
  if (c.mrpSub) row('Sub Total (On MRP – GST inclusive)', f2(c.mrpSub));
  row('Sub Total', f2(c.gstSub));
  if (c.discAmt) row('Discount @ ' + c.discPct + '%', '- ' + f2(c.discAmt));
  row('Taxable Value', f2(c.taxable));
  row('CGST @ ' + c.CG + '%', f2(c.cgst));
  row('SGST @ ' + c.SG + '%', f2(c.sgst));
  if (c.roundOff) row('Round Off', f2(c.roundOff));
  body += '<tr class="g"><td>GRAND TOTAL &nbsp; (Total Qty: ' + c.qty + ')</td><td class="r">' + mo(c.grand) + '</td></tr></table>';
  body += '<p style="margin:6px 0"><b>Amount in words:</b> ' + words(c.grand) + ' Only</p>';
  if (i.Reference) body += '<p class="m" style="margin:2px 0">Reference: ' + esc(i.Reference) + '</p>';
  body += '<table style="margin-top:6px"><tr><th>Payment / Adjustment</th><th class="r">Amount</th></tr>';
  if (X.adj.length) X.adj.forEach(a => {
    const r = a.rc, how = r.Type === 'Advance' || r.Type === 'Ad-hoc' ? r.Type + ' adjusted' :
      [Number(r.Cash) ? 'Cash' : '', Number(r.Bank) ? (r['Bank Mode'] || 'Bank') : ''].filter(Boolean).join(' + ');
    body += '<tr><td>' + esc(a.no) + ' – ' + esc(how) + ' (' + fmtD(r.Date) + ')</td><td class="r">' + f2(a.amt) + '</td></tr>';
  });
  else body += '<tr><td colspan="2" class="m">No payment received yet</td></tr>';
  body += '<tr><td><b>Balance Payable</b></td><td class="r"><b>' + mo(i.bal) + '</b></td></tr></table>';
  const title = i.Status === 'Cancelled' ? 'TAX INVOICE – CANCELLED' : (i.bal <= 0 ? 'TAX INVOICE – PAID' : 'TAX INVOICE');
  return HtmlService.createHtmlOutput(pdfShell(title, body)).getBlob().getAs('application/pdf').setName(String(i['Invoice No']).replace(/\//g, '-') + '.pdf');
}

function sendReceiptPdf(chat, no) {
  try {
    const b0 = balances(), r = b0.rc.filter(x => x['Receipt No'] === no)[0];
    if (!r) return;
    const adj = b0.adj.filter(a => a['Receipt No'] === no);
    let body = '<table><tr><td>Receipt No: <b>' + esc(no) + '</b></td><td class="r">Date: ' + fmtD(r.Date) + ' ' + esc(r.Time) + '</td></tr>' +
      '<tr><td>Received from: <b>' + esc(r['Guest Name']) + '</b></td><td class="r">Room: ' + esc(r['Room No']) + '</td></tr>' +
      '<tr><td>Type: ' + esc(r.Type) + '</td><td class="r">' + esc(r.Remarks || '') + '</td></tr></table>' +
      '<table style="margin-top:8px"><tr><th>Mode</th><th class="r">Amount</th></tr>';
    if (Number(r.Cash)) body += '<tr><td>Cash</td><td class="r">' + f2(r.Cash) + '</td></tr>';
    if (Number(r.Bank)) body += '<tr><td>Bank – ' + esc(r['Bank Mode']) + '</td><td class="r">' + f2(r.Bank) + '</td></tr>';
    body += '<tr class="g"><td>TOTAL RECEIVED</td><td class="r">Rs. ' + f2(r.Total) + '</td></tr></table>' +
      '<p><b>Amount in words:</b> ' + words(Number(r.Total)) + ' Only</p>';
    if (adj.length) body += '<p><b>Adjusted against:</b> ' + adj.map(a => esc(a['Invoice No']) + ' (Rs. ' + f2(a.Amount) + ')').join(', ') + '</p>';
    body += '<p><b>Unadjusted balance:</b> Rs. ' + f2(r.unadj) + '</p>';
    const blob = HtmlService.createHtmlOutput(pdfShell('PAYMENT RECEIPT', body)).getBlob().getAs('application/pdf').setName(no.replace(/\//g, '-') + '.pdf');
    sendDoc(chat, blob, '🧾 Receipt ' + esc(no));
  } catch (e) { console.error(e); }
}

function words(n) {
  n = Math.round(Math.abs(Number(n) || 0));
  const a = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
  const t = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
  const two = x => x < 20 ? a[x] : t[Math.floor(x / 10)] + (x % 10 ? ' ' + a[x % 10] : '');
  const three = x => (x >= 100 ? a[Math.floor(x / 100)] + ' Hundred' + (x % 100 ? ' ' : '') : '') + (x % 100 ? two(x % 100) : '');
  if (n === 0) return 'Rupees Zero';
  let out = '';
  const cr = Math.floor(n / 10000000); n %= 10000000;
  const lk = Math.floor(n / 100000); n %= 100000;
  const th = Math.floor(n / 1000); n %= 1000;
  if (cr) out += three(cr) + ' Crore ';
  if (lk) out += two(lk) + ' Lakh ';
  if (th) out += two(th) + ' Thousand ';
  if (n) out += three(n);
  return 'Rupees ' + out.trim();
}

// ---------------------------------------------------------------- SETUP
function setup() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  PropertiesService.getScriptProperties().setProperty('SS_ID', book.getId());
  _ss = book;

  Object.keys(HDR).forEach(name => {
    let s = book.getSheetByName(name);
    if (!s) s = book.insertSheet(name);
    s.getRange(1, 1, 1, HDR[name].length).setValues([HDR[name]])
      .setFontWeight('bold').setBackground('#1f3864').setFontColor('#ffffff').setWrap(true);
    s.setFrozenRows(1);
  });

  // Settings
  const set = book.getSheetByName(SH.SET);
  if (set.getLastRow() < 2) {
    const rows = [
      ['Business Name', 'Samlaun Hospitality Pvt Ltd', 'Printed on invoice'],
      ['Bill Title', 'Samlaun Food & Beverages', ''],
      ['Address', '', 'Fill your address'],
      ['Phone', '9999699468', ''],
      ['Email', 'samlaunhospitality@gmail.com', ''],
      ['GSTIN', '05ABSCS8274L1ZF', 'Verify – read from scanned bill'],
      ['PAN', 'ABSCS8274L', ''],
      ['SAC Code', '996331', 'Restaurant service'],
      ['CGST %', 2.5, ''],
      ['SGST %', 2.5, ''],
      ['Invoice Prefix', 'SH', 'Invoice no = SH/2026-27/0001 (resets every financial year)'],
      ['Invoice Start No', 1, 'Change if you must continue an old series'],
      ['Receipt Prefix', 'RC', ''],
      ['Refund Prefix', 'RF', ''],
      ['Quick Discount %', '5,10,15,20', 'Buttons shown in bot'],
      ['Allowed User IDs', '', 'Telegram IDs (send /myid to the bot), comma separated'],
      ['Admin User IDs', '', 'Can cancel invoices'],
      ['Send PDF', 'Yes', 'Yes / No'],
      ['Invoice Folder ID', '', 'Auto-filled by setup'],
      ['Footer', 'Thank You, Please Visit Again', '']
    ];
    set.getRange(2, 1, rows.length, 3).setValues(rows);
  }
  // Drive folder for PDFs
  const sv = set.getDataRange().getValues();
  for (let i = 1; i < sv.length; i++) if (sv[i][0] === 'Invoice Folder ID' && !sv[i][1]) {
    const f = DriveApp.createFolder('Samlaun Invoices & Receipts');
    set.getRange(i + 1, 2).setValue(f.getId());
  }
  set.setColumnWidth(1, 170); set.setColumnWidth(2, 280); set.setColumnWidth(3, 380);

  // Menu
  const m = book.getSheetByName(SH.MENU);
  if (m.getLastRow() < 2) {
    const rows = seedMenu();
    m.getRange(2, 1, rows.length, 6).setValues(rows);
    m.getRange(2, 6, rows.length, 1).setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(['Yes', 'No']).build());
    m.getRange(2, 5, rows.length, 1).setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(['GST', 'MRP']).build());
  }
  m.setColumnWidth(2, 170); m.setColumnWidth(3, 230);

  // formats
  const money = (name, cols) => { const s = book.getSheetByName(name); cols.forEach(h => s.getRange(2, HDR[name].indexOf(h) + 1, 2000, 1).setNumberFormat('#,##0.00')); };
  const date = (name, cols) => { const s = book.getSheetByName(name); cols.forEach(h => s.getRange(2, HDR[name].indexOf(h) + 1, 2000, 1).setNumberFormat('dd-mm-yyyy')); };
  money(SH.INV, ['Sub Total (GST Items)', 'Sub Total (MRP Items)', 'Discount Amt', 'Taxable Value', 'CGST', 'SGST', 'Round Off', 'Grand Total', 'Commission Amt', 'Paid / Adjusted', 'Balance']);
  money(SH.RC, ['Cash', 'Bank', 'Total', 'Adjusted', 'Unadjusted']);
  money(SH.ADJ, ['Amount']); money(SH.ITEMS, ['Rate', 'Amount']);
  date(SH.INV, ['Date']); date(SH.RC, ['Date']); date(SH.ADJ, ['Date']); date(SH.ITEMS, ['Date']); date(SH.GUEST, ['Check-in', 'Check-out']);

  // Reports (live formulas)
  report(book, 'Pending Invoices', '=QUERY(Invoices!A:AA,"select A,B,E,F,Q,V,W,X,R where U = \'Active\' and W > 0 order by B label V \'Paid/Adjusted\', W \'Balance Due\'",1)');
  report(book, 'Final Invoices', '=QUERY(Invoices!A:AA,"select A,B,E,F,M,N,O,Q,V,R where X = \'Paid\' order by B",1)');
  report(book, 'Unadjusted Receipts', '=QUERY(Receipts!A:P,"select A,B,E,F,G,H,I,L,O,P where P > 0 order by B",1)');
  report(book, 'Payments Register', '=QUERY(Receipts!A:P,"select A,B,C,E,F,G,H,I,J,K,L,O,P,N where A is not null order by B",1)');
  report(book, 'Cash Bank Summary', '=QUERY(Receipts!A:P,"select B, sum(I), sum(J), sum(L) where A is not null group by B order by B label sum(I) \'Cash\', sum(J) \'Bank\', sum(L) \'Total (net of refunds)\'",1)');
  report(book, 'Sales Summary', '=QUERY(Invoices!A:AA,"select B, count(A), sum(I), sum(J), sum(L), sum(M), sum(N), sum(O), sum(Q) where U = \'Active\' group by B order by B label count(A) \'Bills\', sum(I) \'Food Sub Total\', sum(J) \'MRP Items\', sum(L) \'Discount\', sum(M) \'Taxable\', sum(N) \'CGST\', sum(O) \'SGST\', sum(Q) \'Grand Total\'",1)');
  report(book, 'Commission Report', '=QUERY(Invoices!A:AA,"select R, count(A), sum(M), sum(T) where U = \'Active\' and R is not null and R <> \'\' group by R label R \'Reference\', count(A) \'Bills\', sum(M) \'Taxable Value\', sum(T) \'Commission\'",1)');
  report(book, 'Item Sales', '=QUERY(InvoiceItems!A:K,"select E, F, sum(G), sum(I) where K = \'Active\' group by E, F order by sum(I) desc label E \'Item\', F \'Category\', sum(G) \'Qty\', sum(I) \'Amount\'",1)');
  const gl = report(book, 'Guest Ledger', '');
  gl.getRange(1, 1, 1, 8).setValues([['Guest ID', 'Guest Name', 'Room No', 'Mobile', 'Total Billed', 'Total Received (net)', 'Balance (+due / -advance)', 'Position']])
    .setFontWeight('bold').setBackground('#e2efda');
  gl.getRange('A2').setFormula('=IFERROR(FILTER(Guests!A2:D,Guests!A2:A<>""),"")');
  gl.getRange('E2').setFormula('=ARRAYFORMULA(IF(A2:A="","",SUMIFS(Invoices!P:P,Invoices!D:D,A2:A,Invoices!T:T,"Active")))');
  gl.getRange('F2').setFormula('=ARRAYFORMULA(IF(A2:A="","",SUMIFS(Receipts!K:K,Receipts!D:D,A2:A)))');
  gl.getRange('G2').setFormula('=ARRAYFORMULA(IF(A2:A="","",E2:E-F2:F))');
  gl.getRange('H2').setFormula('=ARRAYFORMULA(IF(A2:A="","",IF(G2:G>0.004,"Due",IF(G2:G<-0.004,"Advance","Settled"))))');

  const s1 = book.getSheetByName('Sheet1');
  if (s1 && s1.getLastRow() === 0 && book.getSheets().length > 1) book.deleteSheet(s1);
  clearCaches();
  try {
    ensureSheetPasswordProp();
    setSheetUnlocked_(false);
    protectAllSheets_();
  } catch (eLock) { }
  try {
    SpreadsheetApp.getUi().alert(
      '✅ Setup complete.\n\nSheet is LOCKED (password: see SHEET_EDIT_PASSWORD / default Prateek@1234).\n' +
      'Unlock via menu 🤖 Billing Bot → Unlock sheet.\n\n' +
      'Next: add BOT_TOKEN, deploy as Web App, add WEBAPP_URL / SYNC_SECRET, run setWebhook if using Telegram.'
    );
  } catch (e) { }
}
function report(book, name, formula) {
  let s = book.getSheetByName(name);
  if (!s) s = book.insertSheet(name);
  if (formula) { s.getRange('A1').setFormula(formula); s.getRange('1:1').setFontWeight('bold').setBackground('#e2efda'); }
  s.setFrozenRows(1); s.setTabColor('#70ad47');
  return s;
}

function seedMenu() {
  const M = [
    ['BF', 'Breakfast', [['Tea', 50], ['Black Coffee', 40], ['Coffee', 60], ['Poha', 150], ['Veg Grilled Sandwich', 160], ['Aloo Payaz Parantha', 140], ['Paneer Parantha', 160], ['Onion Parantha', 140], ['Mix Veg Parantha', 140], ['Egg Parantha', 140], ['Gobhi Parantha', 140], ['Aloo Puri', 160], ['Boiled Egg', 30], ['Bread Omellet', 120], ['Bread Toast', 60], ['Egg Bhurji', 180], ['Milk', 60], ['Bread Pakora', 60]]],
    ['SV', 'Starters – Veg', [['French Fries', 160], ['Honey Chilli Potatoes', 240], ['Peri-Peri Fries', 180], ['Corn Chaat', 180], ['Masala Soya Chaap', 320], ['Peanut Chaat', 180], ['Masala Papad', 60], ['Veg Seekh Kabab', 240], ['Plain Maggie', 60], ['Veg Maggie', 100], ['Crispy Corn', 320], ['Dahi K Kabab', 280]]],
    ['SN', 'Starters – Non-Veg', [['Egg Maggie', 140], ['Chilli Fish', 380], ['Fried Fish', 380], ['Fish Pakora', 420], ['Fried Chicken', 460], ['Chicken Seekh Kabab', 320], ['Chicken Popcorn', 280], ['Chilli Chicken', 480]]],
    ['TS', 'Tandoor Se', [['Tandoori Paneer Tikka', 380], ['Masala Soya Chaap (Tandoori)', 320], ['Afghani Malai Chaap', 360], ['Mushroom Tikka', 360], ['Afghani Veg Momo', 320], ['Afghani Chicken Momo', 360], ['Afghani Chicken Kabab', 380], ['Boti Tikka Chaap', 380], ['Tandoori Chicken', 580], ['Tandoori Chicken Tikka', 520], ['Chicken Lolypop', 480], ['Fish Tikka', 520]]],
    ['SP', 'Soups', [['Veg Manchow Soup', 120], ['Sweet Corn Soup', 140], ['Creamy Tomato Soup', 140], ['Vegetable Noodle Soup', 180], ['Hot N Sour Soup', 160], ['Veg Shorba', 200], ['Chicken Manchow Soup', 220], ['Chicken Shorba', 260], ['Chicken N Corn Soup', 160]]],
    ['MV', 'Main Course – Veg', [['Aloo Matar', 320], ['Aloo Gobhi', 320], ['Aloo Jeera', 280], ['Arbi Ki Sabzi', 280], ['Bhindi Masala', 260], ['Dal Fry', 320], ['Dal Tadka', 340], ['Dal Makhani', 380], ['Mix Veg', 260], ['Kadhi Pakora', 380], ['Kofta Curry', 360], ['Kadhai Paneer', 440], ['Matar Paneer', 420], ['Paneer Butter Masala', 460], ['Paneer Do Pyaaza', 480], ['Shahi Paneer', 460], ['Rajma Masala', 380], ['Pindi Chole', 380], ['Kadhai Chaap Masala', 420], ['Tawa Chaap', 460], ['Matar Mushroom', 460], ['Chainsoo', 320], ['Aloo K Gutke', 320], ['Aloo Ki Thechwani', 340]]],
    ['MN', 'Main Course – Non-Veg', [['Chicken Curry', 580], ['Butter Chicken', 560], ['Kadhai Chicken', 620], ['Chicken Lababdaar', 640], ['Mutton Roganjosh', 760], ['Mutton Masala', 740], ['Mutton Curry', 720], ['Fish Curry', 650]]],
    ['BR', 'Breads & Rice', [['Butter Naan', 65], ['Garlic Naan', 70], ['Mandwa (Millets) Roti', 30], ['Stuff Naan', 80], ['Tandoori Butter Roti', 40], ['Tandoori Plain Roti', 30], ['Tawa Roti', 30], ['Jeera Rice', 220], ['Steam Rice', 190], ['Veg Fried Rice', 320], ['Veg Pulao', 260], ['Dahi', 80], ['Mix Veg Raita', 160], ['Pahadi Raita', 160], ['Green Salad', 100]]],
    ['BP', 'Burger, Pizza & Pasta', [['Red Sauce Pasta', 260], ['White Sauce Pasta', 280], ['Veg Crispy Burger', 160], ['Chicken Burger', 180], ['Veggie Delight Pizza', 380], ['Cheese Corn Pizza', 360], ['Chicken Pizza', 420]]],
    ['RL', 'Rolls', [['Cheese Corn Roll', 280], ['Paneer Roll', 250], ['Veggie Spring Roll', 240], ['Chaap Roll', 160], ['Mushroom Roll', 160], ['Veg Shawrma', 220], ['Double Egg Roll', 180], ['Chicken Roll', 280], ['Chicken Shawrma', 320]]],
    ['MK', 'Mocktails', [['Pineapple Crush', 200], ['Pinacolada', 200], ['Virgin Black Current', 200], ['Green Apple', 200], ['Spiced Jamun', 200], ['Mojito Mint', 200], ['Passion Fruit', 200], ['Blue Lagoon', 200], ['Mint Lemonade', 200], ['Iced Lemon Tea', 180], ['Virgin Mojito', 200]]],
    ['SH', 'Shakes & Beverages', [['Hazelnut Shake', 220], ['Chocolate Shake', 240], ['Chocolate Oreo Shake', 240], ['Caramel Milk Shake', 240], ['Vanilla Shake', 220], ['Mix Fruit Juice', 160], ['Apple Juice', 160], ['Orange Juice', 160], ['Guava Juice', 160], ['Litchi Juice', 160], ['Sweet Lassi', 120], ['Salted Lassi', 120], ['Cold Coffee', 180], ['Cold Drink', 'MRP'], ['Water Bottle', 'MRP']]],
    ['DS', 'Desserts', [['Gulab Jamun (per pc)', 60], ['Moong Dal Halwa', 200], ['Suji Halwa', 180], ['Gajar Ka Halwa', 250]]]
  ];
  const out = [];
  M.forEach(g => g[2].forEach((it, i) => out.push([
    g[0] + String(i + 1).padStart(2, '0'), g[1], it[0], it[1] === 'MRP' ? '' : it[1], it[1] === 'MRP' ? 'MRP' : 'GST', 'Yes'
  ])));
  return out;
}
