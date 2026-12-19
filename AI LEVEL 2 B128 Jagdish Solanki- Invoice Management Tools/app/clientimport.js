/* Client profile choices (shared by the client form and the Excel import) and
   "Import clients from Excel": template, safe reading (.xlsx / .csv only, no macros,
   formulas never run), preview with checks, corrections, duplicate handling, import, error report.
   The column spec + preview design can later be reused for supplier / customer lists. */
(function () {
  'use strict';
  const G = window.GST;
  const $ = s => document.querySelector(s);
  const esc = v => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // ---------------------------------------------------------------- choices (wording of the firm's template)
  const CHOICES = {
    regType: ['Regular', 'Composition', 'SEZ Unit', 'SEZ Developer', 'Casual Taxable Person', 'Non-Resident Taxable Person', 'Input Service Distributor', 'Unregistered'],
    constitution: ['Proprietorship', 'Partnership Firm', 'LLP', 'Private Limited Company', 'Public Limited Company', 'One Person Company', 'HUF', 'Trust', 'Society', 'AOP / BOI', 'Government Body', 'Others'],
    nature: ['Manufacturer', 'Trader – Wholesale', 'Trader – Retail', 'Service Provider', 'Manufacturer and Trader', 'Manufacturer and Service Provider', 'Trader and Service Provider', 'Works Contractor', 'Importer', 'Exporter', 'E-commerce Seller', 'Others'],
    msmeCat: ['Not Registered', 'Micro', 'Small', 'Medium'],
    udyamActivity: ['Manufacturing', 'Services', 'Trading']
  };
  const key = v => String(v === null || v === undefined ? '' : v).toLowerCase().replace(/&|\+/g, ' and ').replace(/[^a-z0-9]/g, '');
  // older wording (Phase 4 form) and common short forms
  const ALIAS = {
    regType: { casual: 'Casual Taxable Person', nonresident: 'Non-Resident Taxable Person', isd: 'Input Service Distributor', sez: 'SEZ Unit', normal: 'Regular' },
    constitution: { partnership: 'Partnership Firm', pvtltd: 'Private Limited Company', privatelimited: 'Private Limited Company', publicltd: 'Public Limited Company', publiclimited: 'Public Limited Company', ltd: 'Public Limited Company', opc: 'One Person Company', aopboi: 'AOP / BOI', aop: 'AOP / BOI', boi: 'AOP / BOI', proprietor: 'Proprietorship', soleproprietorship: 'Proprietorship', government: 'Government Body' },
    nature: { traderwholesale: 'Trader – Wholesale', wholesaletrader: 'Trader – Wholesale', wholesale: 'Trader – Wholesale', traderretail: 'Trader – Retail', retailtrader: 'Trader – Retail', retail: 'Trader – Retail', service: 'Service Provider', services: 'Service Provider', ecommerce: 'E-commerce Seller' },
    msmeCat: { notapplicable: 'Not Registered', na: 'Not Registered', no: 'Not Registered', none: 'Not Registered', unregistered: 'Not Registered' },
    udyamActivity: { manufacture: 'Manufacturing', service: 'Services', trade: 'Trading' }
  };
  /** The standard wording for a choice, '' for blank, or null when it is not in the list. */
  function norm(field, v) {
    const k = key(v); if (!k) return '';
    const hit = (CHOICES[field] || []).find(c => key(c) === k);
    return hit || (ALIAS[field] || {})[k] || null;
  }
  const normAato = v => { const k = key(v); if (!k) return ''; if (/upto|below|lessthan|^lt5/.test(k) || k === 'upto5') return 'upto5'; if (/above|morethan|over|^gt5/.test(k)) return 'above5'; return null; };

  // ---------------------------------------------------------------- template columns (exact order of the firm's template)
  const COLS = [
    { h: 'Sr No', k: 'sr' },
    { h: 'Client Legal Name*', k: 'name', req: 1, w: 220 },
    { h: 'Trade Name', k: 'tradeName', w: 160 },
    { h: 'GSTIN*', k: 'gstin', req: 1, w: 150, mono: 1 },
    { h: 'State*', k: 'state', req: 1, w: 150 },
    { h: 'Registration Type*', k: 'regType', req: 1, w: 150, list: 'regType' },
    { h: 'Constitution*', k: 'constitution', req: 1, w: 170, list: 'constitution' },
    { h: 'Nature of Business*', k: 'nature', req: 1, w: 180, list: 'nature' },
    { h: 'Business Description', k: 'businessDesc', w: 200 },
    { h: 'HSN Codes (Goods)', k: 'hsn', w: 130, mono: 1 },
    { h: 'SAC Codes (Services)', k: 'sac', w: 130, mono: 1 },
    { h: 'Turnover Slab (Previous FY)*', k: 'aato', req: 1, w: 130, list: 'aato' },
    { h: 'Udyam Registration No', k: 'udyamNo', w: 170, mono: 1 },
    { h: 'MSME Category', k: 'msmeCat', w: 120, list: 'msmeCat' },
    { h: 'Udyam Activity', k: 'udyamActivity', w: 120, list: 'udyamActivity' },
    { h: 'Financial Year*', k: 'fy', req: 1, w: 90, mono: 1 },
    { h: 'Business Address', k: 'address', w: 220 },
    { h: 'Pincode', k: 'pincode', w: 80, mono: 1 },
    { h: 'Tally Company Name', k: 'tallyCompany', w: 180 }
  ];
  const COL_BY_KEY = {}; COLS.forEach(c => { COL_BY_KEY[key(c.h.replace('*', ''))] = c; });
  const EXAMPLE = { name: 'ABC Industries Private Limited', gstin: '27AABCA1234F1Z9' };
  const MACRO_MSG = 'For security, files with macros are not accepted. Save as .xlsx and try again.';
  const LIST_HINT = { aato: ['Up to ₹5 crore', 'Above ₹5 crore'] };

  // ---------------------------------------------------------------- safe reading
  async function readFile(file) {
    const name = file.name || '';
    const ext = ((/\.([^.]+)$/.exec(name) || [])[1] || '').toLowerCase();
    if (/^(xlsm|xls|xlsb|xltm|xlt|xla|xlam)$/.test(ext)) throw new Error(MACRO_MSG);
    if (ext !== 'xlsx' && ext !== 'csv') throw new Error('Please choose an Excel workbook (.xlsx) or a .csv file.');
    if (file.size > 10 * 1024 * 1024) throw new Error('The file is larger than 10 MB. Please split it into smaller files.');
    const buf = new Uint8Array(await file.arrayBuffer());
    let wb;
    if (ext === 'xlsx') {
      if (!(buf[0] === 0x50 && buf[1] === 0x4B)) throw new Error('This file is not a real Excel workbook (.xlsx). Open it in Excel, choose Save As > Excel Workbook (.xlsx), and try again.');
      const names = new TextDecoder('latin1').decode(buf);
      if (/vbaProject|xl\/macrosheets\/|activeX/i.test(names)) throw new Error(MACRO_MSG);
      // values only: formulas are never calculated or run, and no macros are loaded
      wb = XLSX.read(buf, { type: 'array', cellFormula: false, cellHTML: false, cellStyles: false, bookVBA: false, cellDates: false });
    } else {
      const text = new TextDecoder('utf-8').decode(buf).replace(/^﻿/, '');
      wb = XLSX.read(text, { type: 'string', raw: true });
    }
    const pickSheet = () => {
      for (const sn of ['Clients'].concat(wb.SheetNames)) {
        const ws = wb.Sheets[sn]; if (!ws) continue;
        const aoa = XLSX.utils.sheet_to_json(ws, { header: 1, defval: '', raw: false, blankrows: false });
        const hi = aoa.slice(0, 10).findIndex(r => r.some(c => key(c) === 'gstin'));
        if (hi >= 0) return { sn, aoa, hi };
      }
      return null;
    };
    const s = pickSheet();
    if (!s) throw new Error('No "GSTIN" column was found. Please use the sample template (Download sample template).');
    const head = s.aoa[s.hi].map(h => COL_BY_KEY[key(String(h).replace('*', ''))] || null);
    const missing = COLS.filter(c => c.req && !head.includes(c)).map(c => c.h.replace('*', ''));
    if (missing.length) throw new Error('These compulsory columns are missing from the file: ' + missing.join(', ') + '. Please use the sample template.');
    const rows = []; let example = 0;
    s.aoa.slice(s.hi + 1).forEach((r, i) => {
      const v = {};
      head.forEach((c, j) => { if (c) v[c.k] = String(r[j] === undefined || r[j] === null ? '' : r[j]).trim(); });
      if (!COLS.some(c => c.k !== 'sr' && v[c.k])) return;                       // empty row
      if (v.name === EXAMPLE.name && (v.gstin || '').toUpperCase() === EXAMPLE.gstin) { example++; return; }   // example row left in
      rows.push({ rowNo: s.hi + 2 + i, v, action: '' });
    });
    return { fileName: name, sheet: s.sn, rows, example };
  }

  // ---------------------------------------------------------------- checks
  const PERSONAL = v => /[\w.+-]+@[\w-]+\.[\w.]+/.test(v) ? 'an e-mail address' : /(^|\D)[6-9]\d{9}(\D|$)|\+91\d{5}/.test(String(v).replace(/[\s-]/g, '')) ? 'a mobile number' : /(^|\D)\d{4}\s?\d{4}\s?\d{4}(\D|$)/.test(v) ? 'what looks like an Aadhaar number' : '';
  const splitCodes = s => [...new Set(String(s || '').split(/[\s,;/]+/).map(x => x.replace(/\D/g, '')).filter(Boolean))];
  function fyOk(fy) {
    const m = /^(\d{4})-(\d{2})$/.exec(fy || ''); if (!m) return false;
    const y = +m[1], now = new Date(), cur = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
    return (y + 1) % 100 === +m[2] && y >= 2017 && y <= cur + 1;
  }
  function stateCode(v) {
    const s = String(v || '').trim(); if (!s) return '';
    const m = /^(\d{1,2})\b/.exec(s); if (m) return m[1].padStart(2, '0');
    return (G.stateCodeByName && G.stateCodeByName(s.toLowerCase())) || Object.keys(G.STATES).find(c => key(G.STATES[c]) === key(s)) || null;
  }

  /** Check one row. existing = clients already in the tool; seen = map of 'GSTIN|FY' -> first row number in this file. */
  function check(row, existing, seen) {
    const v = row.v, E = [], W = [];
    const c = {};
    const fieldName = k => COLS.find(x => x.k === k).h.replace('*', '');
    for (const col of COLS) if (col.req && !v[col.k]) E.push('Compulsory column "' + fieldName(col.k) + '" is blank.');
    c.name = (v.name || '').replace(/\s+/g, ' ');
    c.tradeName = (v.tradeName || '').replace(/\s+/g, ' ');
    if (c.name.length > 150) { E.push('Client legal name is longer than 150 characters.'); }
    c.gstin = (v.gstin || '').toUpperCase().replace(/\s/g, '');
    if (c.gstin) {
      const g = G.checkGstin(c.gstin);
      if (!g.ok) E.push('GSTIN ' + c.gstin + ' is not correct: ' + g.problems[0]);
      else { c.state = g.state; c.pan = c.gstin.slice(2, 12); }
    }
    if (v.state && c.gstin.length >= 2) {
      const sc = stateCode(v.state);
      if (sc === null) E.push('State "' + v.state + '" is not a known state. Use the list, e.g. 27-Maharashtra.');
      else if (/^\d{2}$/.test(c.gstin.slice(0, 2)) && sc !== c.gstin.slice(0, 2)) E.push('State "' + v.state + '" does not match the GSTIN state code ' + c.gstin.slice(0, 2) + ' (' + (G.STATES[c.gstin.slice(0, 2)] || 'unknown') + ').');
    }
    for (const f of ['regType', 'constitution', 'nature']) {
      if (!v[f]) continue;
      const n = norm(f, v[f]);
      if (n === null) E.push(fieldName(f) + ' "' + v[f] + '" is not in the list. Choose one of: ' + CHOICES[f].join(', ') + '.');
      else c[f] = n;
    }
    if (v.aato) { const a = normAato(v.aato); if (!a) E.push('Turnover slab "' + v.aato + '" must be "Up to ₹5 crore" or "Above ₹5 crore".'); else c.aato = a; }
    c.fy = (v.fy || '').replace(/\s/g, '').replace(/–|—/g, '-');
    if (c.fy && !fyOk(c.fy)) E.push('Financial Year "' + v.fy + '" must be written like 2026-27 (from 2017-18 onwards).');
    c.businessDesc = (v.businessDesc || '').slice(0, 200);
    // HSN / SAC
    const hsn = splitCodes(v.hsn), sac = splitCodes(v.sac);
    c.hsnCodes = hsn.filter(h => /^(\d{4}|\d{6}|\d{8})$/.test(h));
    const badH = hsn.filter(h => !c.hsnCodes.includes(h));
    if (badH.length) W.push('HSN ' + badH.join(', ') + ' left out: HSN must have 4, 6 or 8 digits.');
    c.sacCodes = sac.filter(h => /^\d{6}$/.test(h));
    const badS = sac.filter(h => !c.sacCodes.includes(h));
    if (badS.length) W.push('SAC ' + badS.join(', ') + ' left out: SAC must have 6 digits.');
    const odd = c.sacCodes.filter(h => !/^99/.test(h));
    if (odd.length) W.push('SAC ' + odd.join(', ') + ' does not start with 99. Please check.');
    // MSME
    c.udyamNo = (v.udyamNo || '').toUpperCase().replace(/\s/g, '');
    if (c.udyamNo && !/^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/.test(c.udyamNo)) E.push('Udyam number "' + v.udyamNo + '" must look like UDYAM-MH-00-0000000 (or leave it blank).');
    let cat = v.msmeCat ? norm('msmeCat', v.msmeCat) : '';
    if (cat === null) { E.push('MSME category "' + v.msmeCat + '" must be Micro, Small, Medium or Not Registered.'); cat = ''; }
    let act = v.udyamActivity ? norm('udyamActivity', v.udyamActivity) : '';
    if (act === null) { if (key(v.udyamActivity) === 'notapplicable') act = ''; else { E.push('Udyam activity "' + v.udyamActivity + '" must be Manufacturing, Services or Trading.'); act = ''; } }
    if (!cat) cat = c.udyamNo ? '' : 'Not Registered';
    if (c.udyamNo && (!cat || cat === 'Not Registered')) W.push('Udyam number given, but the MSME category is not Micro, Small or Medium. Please fill it in later on the client profile.');
    if (!c.udyamNo && cat && cat !== 'Not Registered') W.push('MSME category is ' + cat + ', but the Udyam number is missing.');
    if (c.udyamNo && !act) W.push('Udyam activity (Manufacturing, Services or Trading) is missing.');
    c.msmeCat = cat || 'Not Registered'; c.udyamActivity = c.udyamNo ? act : '';
    // address, pincode, Tally
    c.address = (v.address || '').slice(0, 300);
    c.pincode = (v.pincode || '').replace(/\D/g, '');
    if (v.pincode && !/^[1-9]\d{5}$/.test(c.pincode)) { W.push('Pincode "' + v.pincode + '" is not a 6-digit pincode, so it was left blank.'); c.pincode = ''; }
    c.tallyCompany = (v.tallyCompany || '').slice(0, 150);
    // data minimisation
    for (const [f, label] of [['name', 'Client legal name'], ['tradeName', 'Trade name'], ['businessDesc', 'Business description'], ['address', 'Business address'], ['tallyCompany', 'Tally company name']]) {
      const what = v[f] ? PERSONAL(v[f]) : '';
      if (what) E.push(label + ' contains ' + what + '. Personal contact details are not stored (DPDP data minimisation). Please remove it.');
    }
    for (const col of COLS) if (col.k !== 'sr' && /^[=+@]/.test(v[col.k] || '')) E.push(col.h.replace('*', '') + ' starts with "' + v[col.k][0] + '" and looks like a spreadsheet formula. Type the plain value instead.');
    // duplicates
    let dup = null;
    if (!E.length) {
      const k = c.gstin + '|' + c.fy;
      const ex = existing.find(x => x.gstin === c.gstin && x.fy === c.fy);
      if (ex) dup = { client: ex, text: 'Already in the tool: ' + ex.name + ' (FY ' + ex.fy + ').' };
      else if (seen[k] && seen[k] !== row.rowNo) dup = { row: seen[k], text: 'Same GSTIN and year as row ' + seen[k] + ' of this file.' };
      if (!seen[k]) seen[k] = row.rowNo;
    }
    const status = E.length ? 'error' : dup ? 'duplicate' : W.length ? 'warning' : 'ready';
    return { status, errors: E, warnings: W, client: c, dup };
  }

  // ---------------------------------------------------------------- preview screen
  const st = { file: '', rows: [], example: 0, edited: false, last: null };
  let S, UI, hooks = {};
  function note(msg, bad) { const t = $('#toast'); if (!t) return; t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false; clearTimeout(note.t); note.t = setTimeout(() => { t.hidden = true; }, bad ? 7000 : 4000); }

  function recheck() {
    const existing = S.Clients.all(), seen = {};
    for (const r of st.rows) {
      r.res = check(r, existing, seen);
      if (r.res.status !== 'duplicate') r.action = '';
      else if (!r.action) r.action = 'skip';
      if (r.res.dup && r.res.dup.row && r.action === 'update') r.action = 'skip';
    }
  }
  const LABEL = { ready: '✔ Ready', warning: '⚠ Warning', error: '✖ Error', duplicate: '◆ Duplicate' };
  function statusHtml(r) {
    const x = r.res;
    const msgs = x.errors.map(m => '<div class="e">' + esc(m) + '</div>').concat(x.warnings.map(m => '<div class="w">' + esc(m) + '</div>'));
    if (x.dup) msgs.unshift('<div class="d">' + esc(x.dup.text) + '</div>');
    let act = '';
    if (x.status === 'duplicate') {
      act = '<select data-act="' + st.rows.indexOf(r) + '"><option value="skip"' + (r.action === 'skip' ? ' selected' : '') + '>Skip</option>' +
        (x.dup.client ? '<option value="update"' + (r.action === 'update' ? ' selected' : '') + '>Update existing client</option>' : '') +
        '<option value="newyear">Import as new year…</option></select>';
    }
    return '<span class="imp-st ' + x.status + '">' + LABEL[x.status] + '</span>' + act + (msgs.length ? '<div class="imp-msgs">' + msgs.join('') + '</div>' : '');
  }
  function counts() {
    const n = { ready: 0, warning: 0, error: 0, duplicate: 0 };
    st.rows.forEach(r => n[r.res.status]++);
    return n;
  }
  function renderCounts() {
    const n = counts();
    $('#impCounts').innerHTML = '<span class="imp-st ready">✔ Ready ' + n.ready + '</span> <span class="imp-st warning">⚠ Warning ' + n.warning + '</span> <span class="imp-st error">✖ Error ' + n.error + '</span> <span class="imp-st duplicate">◆ Duplicate ' + n.duplicate + '</span>';
    const upd = st.rows.filter(r => r.res.status === 'duplicate' && r.action === 'update').length;
    const go = n.ready + (($('#impWarn') || {}).checked ? n.warning : 0) + upd;
    $('#impGo').textContent = 'Import Ready rows (' + go + ')';
    $('#impGo').disabled = !go;
  }
  function render() {
    recheck();
    const dl = '<datalist id="dl-state">' + Object.keys(G.STATES).map(c => '<option value="' + c + '-' + esc(G.STATES[c]) + '">').join('') + '</datalist>' +
      Object.keys(CHOICES).map(f => '<datalist id="dl-' + f + '">' + CHOICES[f].map(o => '<option value="' + esc(o) + '">').join('') + '</datalist>').join('') +
      '<datalist id="dl-aato">' + LIST_HINT.aato.map(o => '<option value="' + esc(o) + '">').join('') + '</datalist>';
    $('#impDl').innerHTML = dl;
    $('#impTable thead').innerHTML = '<tr><th>Row</th><th style="min-width:260px">Status</th>' + COLS.filter(c => c.k !== 'sr').map(c => '<th' + (c.req ? ' class="req"' : '') + ' style="min-width:' + (c.w || 120) + 'px">' + esc(c.h) + '</th>').join('') + '</tr>';
    $('#impTable tbody').innerHTML = st.rows.map((r, i) => '<tr data-i="' + i + '" class="' + r.res.status + '"><td class="mono">' + r.rowNo + '</td><td class="imp-status">' + statusHtml(r) + '</td>' +
      COLS.filter(c => c.k !== 'sr').map(c => '<td><input data-k="' + c.k + '" value="' + esc(r.v[c.k] || '') + '"' + (c.mono ? ' class="mono"' : '') +
        (c.list ? ' list="dl-' + c.list + '"' : c.k === 'state' ? ' list="dl-state"' : '') + '></td>').join('') + '</tr>').join('') ||
      '<tr><td colspan="20" class="empty">No client rows were found in the file.</td></tr>';
    renderCounts();
  }
  function refreshStatus() {
    recheck();
    $$('#impTable tbody tr[data-i]').forEach(tr => { const r = st.rows[+tr.dataset.i]; tr.className = r.res.status; tr.querySelector('.imp-status').innerHTML = statusHtml(r); });
    renderCounts();
  }
  const $$ = s => Array.from(document.querySelectorAll(s));

  async function open(file) {
    let data;
    try { data = await readFile(file); } catch (e) { note(e.message, true); return; }
    st.file = data.fileName; st.rows = data.rows; st.example = data.example; st.edited = false;
    $('#importCard').hidden = false; $('#impResult').innerHTML = '';
    $('#impInfo').innerHTML = 'File <b>' + esc(st.file) + '</b>, sheet "' + esc(data.sheet) + '": ' + st.rows.length + ' client row(s)' + (st.example ? ' (the example row was ignored)' : '') +
      '. Values were read only: no formulas or macros from the file were run. You can correct any value in the table; the status updates as you type.';
    render();
    $('#importCard').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function close() { st.rows = []; st.edited = false; $('#importCard').hidden = true; }

  /** Pick the next financial year not used by this GSTIN (in the tool or in the file). */
  function nextFreeYear(r) {
    const used = new Set(S.Clients.all().filter(c => c.gstin === r.res.client.gstin).map(c => c.fy).concat(st.rows.filter(x => x !== r && (x.v.gstin || '').toUpperCase().replace(/\s/g, '') === r.res.client.gstin).map(x => x.v.fy)));
    const base = /^(\d{4})/.exec(r.v.fy || '');
    let y = base ? +base[1] : new Date().getFullYear();
    for (let k = 0; k < 30; k++) { const cand = (y + 1) + '-' + String((y + 2) % 100).padStart(2, '0'); y++; if (!used.has(cand)) return cand; }
    return '';
  }

  async function doImport() {
    const inclWarn = $('#impWarn').checked;
    const ok = r => !r.res.errors.length && (!r.res.warnings.length || inclWarn);
    const newRows = st.rows.filter(r => (r.res.status === 'ready' || r.res.status === 'warning') && ok(r));
    const updRows = st.rows.filter(r => r.res.status === 'duplicate' && r.action === 'update' && r.res.dup.client && ok(r));
    if (!newRows.length && !updRows.length) return note('There are no rows ready to import.', true);
    if (updRows.length && !await UI.confirm1(updRows.length + ' existing client(s) will be updated (overwritten) with the values in the file:\n\n' + updRows.slice(0, 8).map(r => '• ' + r.res.dup.client.name + ' (FY ' + r.res.dup.client.fy + ')').join('\n') + (updRows.length > 8 ? '\n• …' : '') +
      '\n\nBlank cells in the file keep the existing value. Ledger mapping, formats and invoices are not touched.', 'Yes, update them')) return;
    const all = S.Clients.all(), at = new Date().toISOString(), by = S.Settings.get().reviewerName || '';
    const src = 'Excel file "' + st.file + '"';
    for (const r of newRows) {
      all.push(Object.assign({ id: S.uid(), mapping: [], retentionMonths: 72, retentionNote: '', createdAt: at, updatedAt: at }, r.res.client,
        { history: [{ at, by, action: 'Client imported from ' + src + ' (row ' + r.rowNo + ')' }] }));
    }
    for (const r of updRows) {
      const i = all.findIndex(c => c.id === r.res.dup.client.id); if (i < 0) continue;
      const cur = all[i], nw = r.res.client, changed = [];
      for (const [k, val] of Object.entries(nw)) {
        const blank = val === '' || val === null || val === undefined || (Array.isArray(val) && !val.length) || (k === 'msmeCat' && val === 'Not Registered' && !r.v.msmeCat);
        if (blank) continue;
        if (JSON.stringify(cur[k]) !== JSON.stringify(val)) { changed.push(k); cur[k] = val; }
      }
      cur.updatedAt = at;
      cur.history = (cur.history || []).concat([{ at, by, action: 'Client updated from ' + src + ' (row ' + r.rowNo + ')' + (changed.length ? ': ' + changed.join(', ') + ' changed' : ': no values changed') }]).slice(-500);
    }
    S.Clients.saveAll(all);
    const done = new Set(newRows.concat(updRows));
    const left = st.rows.filter(r => !done.has(r));
    const nErr = left.filter(r => r.res.errors.length).length;
    const nSkip = left.length - nErr;
    const sum = { at, by, file: st.file, imported: newRows.length, updated: updRows.length, skipped: nSkip, errors: nErr };
    S.Settings.set({ importLog: (S.Settings.get().importLog || []).concat([sum]).slice(-200) });
    S.log('Clients imported from Excel: ' + sum.imported + ' imported, ' + sum.updated + ' updated, ' + sum.skipped + ' skipped, ' + sum.errors + ' with errors');
    st.last = left;
    st.rows = left; st.edited = false;
    if (left.length) render(); else { $('#impTable tbody').innerHTML = ''; $('#impCounts').innerHTML = ''; $('#impGo').disabled = true; }
    $('#impResult').innerHTML = '<div class="msg good"><b>' + sum.imported + ' imported, ' + sum.updated + ' updated, ' + sum.skipped + ' skipped, ' + sum.errors + ' error' + (sum.errors === 1 ? '' : 's') + '.</b>' +
      (left.length ? ' The rows not imported are still shown above. Correct them here, or ' : '') +
      (left.length ? '<button class="btn small" id="impErrRep">Download error report (Excel)</button>' : '') +
      '<div class="small" style="margin-top:6px">The Excel file still contains client data. Delete it or keep it in a secure folder.</div></div>';
    if (hooks.onImported) hooks.onImported(sum);
    note(sum.imported + ' imported, ' + sum.updated + ' updated, ' + sum.skipped + ' skipped, ' + sum.errors + ' error(s).');
    renderLog();
  }

  /** Rows (with their current values) as a workbook in the template's column order, plus a "Problem" column. */
  function rowsWorkbook(rows, withProblem) {
    const head = COLS.map(c => c.h).concat(withProblem ? ['Problem (delete this column before importing, or leave it: it is ignored)'] : []);
    const aoa = [head].concat(rows.map((r, i) => COLS.map(c => c.k === 'sr' ? (r.v.sr || i + 1) : (r.v[c.k] || '')).concat(withProblem ? [[].concat(r.res.dup && r.res.status === 'duplicate' ? ['Skipped – ' + r.res.dup.text] : [], r.res.errors, r.res.warnings).join(' | ')] : [])));
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    ws['!cols'] = head.map((h, i) => ({ wch: i === head.length - 1 && withProblem ? 80 : Math.max(12, h.length + 2) }));
    // keep codes, pincodes and years as text
    for (const k in ws) if (k[0] !== '!' && ws[k].t === 'n') { ws[k].t = 's'; ws[k].v = String(ws[k].v); }
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, 'Clients');
    return wb;
  }
  const stamp = () => { const d = new Date(); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear(); };
  function renderLog() {
    const log = (S.Settings.get().importLog || []).slice(-5).reverse();
    const el = $('#impLog'); if (!el) return;
    el.innerHTML = log.length ? '<div class="muted small"><b>Recent imports:</b> ' + log.map(x => { const d = new Date(x.at); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0') + ' – ' + esc(x.file) + ': ' + x.imported + ' imported, ' + x.updated + ' updated, ' + x.skipped + ' skipped, ' + x.errors + ' errors' + (x.by ? ' (by ' + esc(x.by) + ')' : ''); }).join('<br>') + '</div>' : '';
  }

  let tplBlob = null;
  function init(opts) {
    S = window.Store; UI = window.SaveUI; hooks = opts || {};
    fetch('templates/Client Import Template.xlsx').then(r => r.ok ? r.blob() : null).then(b => { tplBlob = b; }).catch(() => { });
    $('#btnClientTemplate').addEventListener('click', () => {
      if (!tplBlob) return note('The sample template could not be found in the tool folder (templates\\Client Import Template.xlsx).', true);
      UI.saveAs(tplBlob, 'Client Import Template.xlsx');
    });
    $('#btnImportClients').addEventListener('click', async () => {
      if (st.edited && !await UI.confirm1('The corrections you typed in the preview will be lost. Choose another file?', 'Yes, choose another file', true)) return;
      $('#fileImportClients').click();
    });
    $('#fileImportClients').addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; if (f) open(f); });
    $('#impReload').addEventListener('click', () => $('#btnImportClients').click());
    $('#impCancel').addEventListener('click', async () => {
      if (st.edited && !await UI.confirm1('Close the preview? The corrections you typed will be lost (nothing was imported).', 'Close preview', true)) return;
      close();
    });
    $('#impWarn').addEventListener('change', renderCounts);
    $('#impGo').addEventListener('click', doImport);
    $('#impSaveFix').addEventListener('click', () => {
      if (!st.rows.length) return note('There are no rows in the preview.', true);
      XLSX.writeFile(rowsWorkbook(st.rows, false), 'Client Import - corrected - ' + stamp() + '.xlsx');
      st.edited = false;
    });
    document.addEventListener('click', e => {
      if (e.target.id === 'impErrRep' && st.last && st.last.length) XLSX.writeFile(rowsWorkbook(st.last, true), 'Client Import - error report - ' + stamp() + '.xlsx');
    });
    $('#impTable').addEventListener('input', e => {
      const inp = e.target.closest('input[data-k]'); if (!inp) return;
      const r = st.rows[+inp.closest('tr').dataset.i]; r.v[inp.dataset.k] = inp.value; st.edited = true;
      clearTimeout(st.t); st.t = setTimeout(refreshStatus, 250);
    });
    $('#impTable').addEventListener('change', e => {
      const sel = e.target.closest('select[data-act]'); if (!sel) return;
      const r = st.rows[+sel.dataset.act];
      if (sel.value === 'newyear') {
        const fy = nextFreeYear(r);
        if (!fy) { note('No free financial year was found for this GSTIN.', true); sel.value = 'skip'; return; }
        r.v.fy = fy; r.action = ''; st.edited = true;
        const inp = sel.closest('tr').querySelector('input[data-k="fy"]'); if (inp) inp.value = fy;
        note('Row ' + r.rowNo + ' will be imported as FY ' + fy + '. Change the year in the table if needed.');
        refreshStatus();
      } else { r.action = sel.value; renderCounts(); }
    });
    renderLog();
  }

  window.ClientProfile = { CHOICES, norm };
  window.ClientImport = { init, readFile, check, COLS, open, renderLog, dirty: () => st.edited };
})();
