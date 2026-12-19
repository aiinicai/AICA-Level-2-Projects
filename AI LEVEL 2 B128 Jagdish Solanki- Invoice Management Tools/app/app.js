/* Screens and user actions. */
(function () {
  'use strict';
  const G = window.GST, S = window.Store, X = window.Extract, E = window.Excel, V = window.Validate;
  const $ = s => document.querySelector(s);
  const $$ = s => Array.from(document.querySelectorAll(s));
  const esc = v => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  let client = null;          // active client profile
  let invoices = [];          // invoices of active client (read successfully)
  let npList = [];            // files of the active client that could not be processed ("Not Processed")
  const imgIssue = {};        // invoice id -> {code} when its original file is missing or damaged
  let editingId = null;       // client being edited in the form
  let mapRows = [];           // mapping rows being edited
  let invFilter = 'all';
  let regTab = 'Sale';

  // ------------------------------------------------------------ GST checks
  function rules() {
    const r = S.Settings.get().rules;
    return r && r.blockedKeywords ? r : V.DEFAULT_RULES;
  }
  /** Run all checks for the active client and save invoices whose result changed. */
  async function revalidate() {
    if (!client) return;
    const changed = V.checkAll(invoices, client, rules());
    for (const inv of changed) await S.Invoices.put(inv);
  }
  const nowIso = () => new Date().toISOString();
  const UI = window.SaveUI;
  /** "10:32 am" */
  const clock = d => (d || new Date()).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true }).toLowerCase();
  /** Save status next to a Save button: '● Unsaved changes' or 'All changes saved at 10:32 am'. */
  function status(sel, state, extra) {
    const el = $(sel); if (!el) return;
    el.textContent = state === 'dirty' ? '● Unsaved changes' : state === 'saved' ? 'All changes saved at ' + clock() + (extra ? ' (' + extra + ')' : '') : (extra || '');
    el.className = 'save-status' + (state === 'dirty' ? ' dirty' : state === 'saved' ? ' saved' : '');
  }
  const showDT = iso => { if (!iso) return ''; const d = new Date(iso); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };

  // ------------------------------------------------------------ toast
  let toastT = null;
  function toast(msg, bad) {
    const t = $('#toast');
    t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false;
    clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, bad ? 6000 : 3000);
  }

  // ------------------------------------------------------------ navigation
  function show(view) {
    if (view !== 'setup' && view !== 'help' && view !== 'settings' && !client) { toast('Please choose or add a client first.', true); view = 'setup'; }
    $$('.tabs button').forEach(b => b.classList.toggle('active', b.dataset.view === view));
    $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + view));
    if (view === 'registers' || view === 'tally') scopeInfo();
    if (view === 'invoices') renderInvoices();
    if (view === 'registers') renderRegister();
    if (view === 'tally') renderTally();
    if (view === 'formats') renderFormats();
    window.scrollTo(0, 0);
  }
  $('#tabs').addEventListener('click', async e => { const b = e.target.closest('button'); if (b && await leaveSetupOk(b.dataset.view)) show(b.dataset.view); });
  document.addEventListener('click', async e => { const g = e.target.closest('[data-goto]'); if (g && await leaveSetupOk(g.dataset.goto)) show(g.dataset.goto); });

  // ------------------------------------------------------------ settings / header
  function applySettings() {
    const s = S.Settings.get();
    $('#firmName').textContent = G.BRAND;
    document.title = G.BRAND_TAB;
    $('#setFirm').value = s.firmName || '';
    $('#setReviewer').value = s.reviewerName || '';
    // Phase 24: simple view (default) or detailed explanations
    document.body.classList.toggle('simple', !s.showDetails);
    $('#setDetails').checked = !!s.showDetails;
    $('#setHw').checked = s.hwReader !== false;   // Phase 27: handwriting reader (on unless switched off)
    // Phase 23: the GST portal name check switch and the offline notice
    $('#setGstPortal').checked = !!s.gstPortalOn;
    const on = !!s.gstPortalOn;
    document.querySelectorAll('.offline-line, .offline-badge').forEach(el => {
      el.textContent = on ? '🔒 Offline – only the GST name check you start goes online' : '🔒 Offline mode – no data leaves this PC';
      if (el.classList.contains('offline-badge')) el.title = on ? 'The GST portal name check is switched on: when you click "Check name on GST portal" and type the captcha, only that GSTIN is sent to services.gst.gov.in. Nothing else leaves this PC.' : 'The tool does not use the internet. Your data is saved, encrypted, only on this computer.';
    });
  }
  $('#setHw').addEventListener('change', e => {
    S.Settings.set({ hwReader: e.target.checked }); S.log('Handwriting reader ' + (e.target.checked ? 'switched on' : 'switched off'));
    toast(e.target.checked ? 'The handwriting reader will help on handwritten bills.' : 'The handwriting reader is switched off. Only the normal reading is used.');
  });
  $('#setDetails').addEventListener('change', e => {
    S.Settings.set({ showDetails: e.target.checked }); applySettings();
    if (rv.draft) { document.querySelectorAll('.gst-hint').forEach(h => { h.dataset.key = ''; }); gstinHints(); }
    toast(e.target.checked ? 'Detailed explanations will be shown on the review screen.' : 'Simple view: only the important information is shown.');
  });
  document.addEventListener('click', e => { const w = e.target.closest('[data-why]'); if (!w) return; e.preventDefault(); const li = w.closest('li'); li.classList.toggle('open'); w.textContent = li.classList.contains('open') ? 'Hide' : 'How to fix?'; });
  $('#setGstPortal').addEventListener('change', async e => {
    if (e.target.checked) {
      const a = await UI.dialog('Switch on the GST portal name check?', 'When you click "Check name on GST portal" on the review screen and type the captcha, the tool will send ONLY that one GSTIN to the official GST portal (services.gst.gov.in) and bring back ONLY the legal name and trade name.\n\n• No other website is ever contacted.\n• No invoice, amount, client name or file is sent.\n• Nothing happens automatically: every check is started by you.\n• Each check is written in the security log.\n\nYou can switch it off here at any time.', [
        { label: 'Switch on', value: 'on', cls: 'primary' }, { label: 'Cancel', value: 'no', cancel: true }]);
      if (a !== 'on') { e.target.checked = false; return; }
      S.Settings.set({ gstPortalOn: true }); S.log('GST portal name check switched ON');
      toast('GST portal name check switched on.');
    } else {
      S.Settings.set({ gstPortalOn: false }); S.log('GST portal name check switched OFF');
      toast('GST portal name check switched off. The tool is fully offline again.');
    }
    applySettings();
    if (rv.draft) { document.querySelectorAll('.gst-hint').forEach(h => { h.dataset.key = ''; }); gstinHints(); }
  });
  let firmDirty = false;
  function saveFirm() {
    S.Settings.set({ firmName: $('#setFirm').value.trim(), reviewerName: $('#setReviewer').value.trim() });
    applySettings(); firmDirty = false; status('#setSaved', 'saved'); toast('Settings saved.');
    return true;
  }
  $('#btnSaveSettings').addEventListener('click', saveFirm);
  $('#btnCancelSettings').addEventListener('click', () => { applySettings(); firmDirty = false; status('#setSaved', ''); });
  ['#setFirm', '#setReviewer'].forEach(s => $(s).addEventListener('input', () => { firmDirty = true; status('#setSaved', 'dirty'); }));
  function updateChip() {
    $('#clientChip').innerHTML = client ? 'Client: <b>' + esc(client.name) + '</b> &nbsp;·&nbsp; ' + esc(client.gstin) + ' &nbsp;·&nbsp; FY ' + esc(client.fy) : 'No client selected';
    $('#invCount').textContent = invoices.length + npList.length;
    renderBand();
  }
  const profileGaps = c => [!c.regType && 'Registration type', !c.constitution && 'Constitution', !c.nature && 'Nature of business'].filter(Boolean);
  /** Coloured band under the menu: the selected client on every screen. */
  function renderBand() {
    const b = $('#clientBand'); if (!b) return;
    if (!client) {
      b.className = 'client-band none';
      b.innerHTML = 'No client selected. Choose a client on <b>Client Setup</b> before uploading, reviewing or exporting.';
    } else {
      const gaps = profileGaps(client);
      b.className = 'client-band';
      b.innerHTML = '<b>' + esc(client.name) + '</b>' + (client.tradeName ? ' (' + esc(client.tradeName) + ')' : '') +
        ' &nbsp;·&nbsp; GSTIN <span class="mono">' + esc(client.gstin) + '</span> &nbsp;·&nbsp; FY ' + esc(client.fy) + ' &nbsp;·&nbsp; ' + esc(client.state || '') +
        (client.regType ? ' &nbsp;·&nbsp; ' + esc(client.regType) : '') +
        (client.msmeCat && client.msmeCat !== 'Not Registered' ? ' &nbsp;·&nbsp; MSME: ' + esc(client.msmeCat) + (client.udyamActivity ? ' – ' + esc(client.udyamActivity) : '') + (client.udyamNo ? ' (<span class="mono">' + esc(client.udyamNo) + '</span>)' : '') : '') +
        (gaps.length ? ' &nbsp;·&nbsp; <span class="band-warn">Profile incomplete</span>' : '');
    }
    $$('#tabs button').forEach(x => x.classList.toggle('locked', !client && x.dataset.view !== 'setup' && x.dataset.view !== 'help' && x.dataset.view !== 'settings'));
  }

  // ------------------------------------------------------------ client setup
  function fyOptions() {
    const now = new Date();
    const cur = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
    const out = [];
    for (let y = cur + 1; y >= 2017; y--) out.push(y + '-' + String((y + 1) % 100).padStart(2, '0'));
    $('#cFy').innerHTML = out.map(v => '<option>' + v + '</option>').join('');
    $('#cFy').value = cur + '-' + String((cur + 1) % 100).padStart(2, '0');
  }
  // ---- searchable "Select Client" dropdown + Financial Year dropdown
  const clientLabel = c => c.name + ' – ' + c.gstin + ' – FY ' + c.fy;
  let pickItems = [], pickHi = -1;
  function renderClientList() {
    const inp = $('#clientSearch');
    if (document.activeElement !== inp) inp.value = client ? clientLabel(client) : '';
    const fySel = $('#clientFySel');
    if (client) {
      const yrs = S.Clients.all().filter(c => c.gstin === client.gstin).sort((a, b) => b.fy.localeCompare(a.fy));
      fySel.innerHTML = yrs.map(c => '<option value="' + esc(c.id) + '"' + (c.id === client.id ? ' selected' : '') + '>' + esc(c.fy) + '</option>').join('') + '<option value="__new">+ Add another year…</option>';
      fySel.disabled = false;
    } else { fySel.innerHTML = '<option value="">–</option>'; fySel.disabled = true; }
    $('#btnEditClient').disabled = !client;
    renderBand();
  }
  function openDrop(q) {
    const t = String(q || '').trim().toLowerCase();
    const list = S.Clients.all().sort((a, b) => a.name.localeCompare(b.name) || b.fy.localeCompare(a.fy));
    pickItems = t ? list.filter(c => (c.name + ' ' + (c.tradeName || '') + ' ' + c.gstin + ' ' + c.fy).toLowerCase().includes(t)) : list;
    pickHi = pickItems.length ? 0 : -1;
    drawDrop();
  }
  function drawDrop() {
    const d = $('#clientDrop');
    d.innerHTML = pickItems.length ? pickItems.slice(0, 200).map((c, i) =>
      '<div class="cpick-item' + (i === pickHi ? ' hi' : '') + (client && c.id === client.id ? ' cur' : '') + '" data-id="' + esc(c.id) + '"><b>' + esc(c.name) + '</b> – <span class="mono">' + esc(c.gstin) + '</span> – FY ' + esc(c.fy) +
      (c.tradeName ? ' <span class="muted small">(' + esc(c.tradeName) + ')</span>' : '') + '</div>').join('') +
      (pickItems.length > 200 ? '<div class="muted small cpick-more">' + (pickItems.length - 200) + ' more – type more of the name or GSTIN</div>' : '')
      : '<div class="muted small cpick-more">' + (S.Clients.all().length ? 'No client matches. ' : 'No clients yet. ') + 'Click "+ New client" to add one.</div>';
    d.hidden = false;
    const hi = d.querySelector('.hi'); if (hi) hi.scrollIntoView({ block: 'nearest' });
  }
  function closeDrop() { $('#clientDrop').hidden = true; }
  async function pickClient(id) {
    closeDrop(); $('#clientSearch').blur();
    if (client && id === client.id) { renderClientList(); return; }
    if (!await leaveSetupOk('switch')) { renderClientList(); return; }
    await selectClient(id);
    toast('Client selected: ' + client.name + ' (FY ' + client.fy + ').');
    show(invoices.length ? 'invoices' : 'upload');
  }
  $('#clientSearch').addEventListener('focus', e => { e.target.select(); openDrop(''); });
  $('#clientSearch').addEventListener('input', e => openDrop(e.target.value));
  $('#clientSearch').addEventListener('blur', () => setTimeout(() => { closeDrop(); renderClientList(); }, 150));
  $('#clientSearch').addEventListener('keydown', e => {
    if ($('#clientDrop').hidden && e.key === 'ArrowDown') { openDrop(e.target.value); return; }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!pickItems.length) return; pickHi = (pickHi + (e.key === 'ArrowDown' ? 1 : -1) + Math.min(pickItems.length, 200)) % Math.min(pickItems.length, 200); drawDrop(); }
    else if (e.key === 'Enter') { e.preventDefault(); if (pickHi >= 0 && pickItems[pickHi]) pickClient(pickItems[pickHi].id); }
    else if (e.key === 'Escape') { closeDrop(); e.target.blur(); }
  });
  $('#clientDrop').addEventListener('mousedown', e => { const it = e.target.closest('.cpick-item'); if (!it) return; e.preventDefault(); pickClient(it.dataset.id); });
  $('#clientFySel').addEventListener('change', async e => {
    const v = e.target.value;
    if (v !== '__new') return pickClient(v);
    renderClientList();
    if (!await leaveSetupOk('switch')) return;
    const base = client, used = S.Clients.all().filter(c => c.gstin === base.gstin).map(c => c.fy);
    const copy = Object.assign({}, base); delete copy.id;
    fillForm(null); fillFields(copy);
    const free = $$('#cFy option').map(o => o.value).find(fy => !used.includes(fy));
    if (free) $('#cFy').value = free;
    formDirty = true; status('#clientSaved', 'dirty');
    $('#clientFormTitle').textContent = 'New year for ' + base.name;
    $('#cFy').focus();
    toast('The profile was copied. Choose the financial year and click Save. Invoices and ledger mapping of the other year are not copied.');
  });
  $('#btnEditClient').addEventListener('click', () => { if (!client) return; showForm(true); $('#clientFormCard').scrollIntoView({ behavior: 'smooth', block: 'start' }); $('#cName').focus(); });
  function showForm(on) { $('#clientForm').hidden = !on; $('#clientFormEmpty').hidden = on; }

  // ---- client profile form
  const isIndividualPan = pan => /^[A-Z]{3}P[A-Z]\d{4}[A-Z]$/.test(pan || '');
  const maskPan = pan => isIndividualPan(pan) ? 'XXXXXX' + pan.slice(6) : (pan || '');
  let panShown = false;
  function showPan() {
    const g = $('#cGstin').value.toUpperCase().replace(/\s/g, '');
    const pan = /^\d{2}[A-Z]{5}\d{4}[A-Z]/.test(g) ? g.slice(2, 12) : '';
    $('#cPan').value = panShown ? pan : maskPan(pan);
    $('#btnShowPan').hidden = !isIndividualPan(pan) || panShown;
  }
  $('#btnShowPan').addEventListener('click', () => { panShown = true; showPan(); S.log('Show masked data: PAN of an individual (client profile)'); });
  const codeText = a => (a || []).join(', ');
  const CP = window.ClientProfile;
  [['#cRegType', 'regType', 1], ['#cConst', 'constitution', 1], ['#cNature', 'nature', 1], ['#cMsmeCat', 'msmeCat', 0], ['#cUdyamAct', 'udyamActivity', 2]].forEach(([sel, f, blank]) => {
    $(sel).innerHTML = (blank === 1 ? '<option value="">– choose –</option>' : blank === 2 ? '<option value="">–</option>' : '') + CP.CHOICES[f].map(o => '<option>' + esc(o) + '</option>').join('');
  });
  const choice = (f, v) => { const n = CP.norm(f, v); return n === null ? '' : n; };
  function fillFields(c) {
    $('#cName').value = c.name || '';
    $('#cTrade').value = c.tradeName || '';
    $('#cGstin').value = c.gstin || '';
    if (c.fy) $('#cFy').value = c.fy;
    $$('input[name=aato]').forEach(r => { r.checked = r.value === (c.aato || 'upto5'); });
    $('#cRegType').value = choice('regType', c.regType);
    $('#cConst').value = choice('constitution', c.constitution);
    $('#cNature').value = choice('nature', c.nature);
    $('#cDesc').value = c.businessDesc || '';
    $('#cHsn').value = codeText(c.hsnCodes);
    $('#cSac').value = codeText(c.sacCodes);
    $('#cUdyam').value = c.udyamNo || '';
    $('#cMsmeCat').value = choice('msmeCat', c.msmeCat) || 'Not Registered';
    $('#cUdyamAct').value = choice('udyamActivity', c.udyamActivity);
    $('#cAddr').value = c.address || '';
    $('#cPin').value = c.pincode || '';
    $('#cTally').value = c.tallyCompany || '';
    $('#cTallyPort').value = c.tallyPort || '9000'; $('#tallyTestMsg').innerHTML = '';
    $('#cRetention').value = c.retentionMonths || 72;
    $('#cRetNote').value = c.retentionNote || '';
    gstinLive();
  }
  function fillForm(c) {
    editingId = c ? c.id : null;
    $('#clientFormTitle').textContent = c ? 'Client details' : 'New client';
    fillFields(c || {});
    $('#codesMsg').textContent = ''; $('#udyamMsg').textContent = '';
    const gaps = c ? profileGaps(c) : [];
    $('#profileWarn').innerHTML = gaps.length ? '<div class="msg warn small">This client was added before the new profile fields. Please fill in: <b>' + gaps.join(', ') + '</b>, then click Save.</div>' : '';
    $('#btnDeleteClient').hidden = !c;
    if (c) showForm(true);
    mapRows = c ? JSON.parse(JSON.stringify(c.mapping || [])) : [];
    renderTl(); renderMap();
    formDirty = false; mapDirty = false; status('#clientSaved', ''); status('#mapSaved', '');
  }
  // ---- unsaved changes on the Client Setup page (client form, ledger mapping, check settings, firm settings)
  let formDirty = false, mapDirty = false, rulesDirty = false;
  const setupDirty = () => formDirty || mapDirty || rulesDirty || firmDirty;
  function setMapDirty() { mapDirty = true; status('#mapSaved', 'dirty'); }
  $('#clientForm').addEventListener('input', () => { formDirty = true; status('#clientSaved', 'dirty'); });
  $('#clientForm').addEventListener('change', () => { formDirty = true; status('#clientSaved', 'dirty'); });
  /** Before leaving the Client Setup page or switching client: Save / Don't save / Cancel. */
  async function leaveSetupOk(toView) {
    if (!setupDirty()) return true;
    const cur = ($('.view.active') || {}).id;
    if (toView === 'setup' && cur === 'view-setup') return true;
    if (toView === 'settings' && cur === 'view-settings') return true;
    const parts = [formDirty && 'client details (Client Setup)', mapDirty && 'ledger mapping (Client Setup)', rulesDirty && 'GST check settings (Settings)', firmDirty && 'firm settings (Settings)'].filter(Boolean);
    const a = await UI.ask('Changes to the ' + parts.join(', ') + ' are not saved.');
    if (a === 'cancel') return false;
    if (a === 'save') {
      if (formDirty) { if (!await saveClient()) return false; }
      else if (mapDirty && !saveMap()) return false;
      if (rulesDirty && !await saveRules()) return false;
      if (firmDirty) saveFirm();
      return true;
    }
    fillForm(client); showRules(); applySettings(); rulesDirty = firmDirty = false; status('#rulesSaved', ''); status('#setSaved', '');
    return true;
  }
  function gstinLive() {
    const g = $('#cGstin').value.toUpperCase().replace(/\s/g, '');
    const msg = $('#gstinMsg');
    if (!g) { msg.textContent = ''; msg.className = 'field-msg'; $('#cState').value = ''; $('#cPan').value = ''; $('#btnShowPan').hidden = true; return; }
    const r = G.checkGstin(g);
    $('#cState').value = r.state ? g.slice(0, 2) + '-' + r.state : '';
    panShown = false; showPan();
    if (g.length < 15) { msg.textContent = (15 - g.length) + ' more character(s) needed.'; msg.className = 'field-msg'; return; }
    msg.textContent = r.ok ? '✓ GSTIN format and check digit are correct.' : '✗ ' + r.problems.join(' ');
    msg.className = 'field-msg ' + (r.ok ? 'ok' : 'bad');
  }
  $('#cGstin').addEventListener('input', gstinLive);
  $('#btnNewClient').addEventListener('click', async () => { if (!await leaveSetupOk('switch')) return; fillForm(null); showForm(true); $('#cName').focus(); });
  /** Save the client form (details + ledger mapping). Returns true when saved. */
  async function saveClient() {
    const name = $('#cName').value.trim().replace(/\s+/g, ' ');
    const gstin = $('#cGstin').value.toUpperCase().replace(/\s/g, '');
    const chk = G.checkGstin(gstin);
    const bad = (msg, sel) => { toast(msg, true); const el = sel && $(sel); if (el) { el.focus(); el.scrollIntoView({ block: 'center' }); } return false; };
    if (!name) return bad('Please type the client legal name.', '#cName');
    if (!chk.ok) return bad('The GSTIN is not correct: ' + chk.problems[0], '#cGstin');
    if (!$('#cRegType').value) return bad('Please choose the registration type.', '#cRegType');
    if (!$('#cConst').value) return bad('Please choose the constitution.', '#cConst');
    if (!$('#cNature').value) return bad('Please choose the nature of business.', '#cNature');
    const dup = S.Clients.all().find(c => c.gstin === gstin && c.fy === $('#cFy').value && c.id !== editingId);
    if (dup) return bad('A client with this GSTIN and financial year already exists: ' + dup.name, '#cFy');
    // HSN / SAC lists
    const split = s => [...new Set(String(s || '').split(/[\s,;]+/).map(x => x.trim()).filter(Boolean))];
    const hsn = split($('#cHsn').value), sac = split($('#cSac').value);
    const badHsn = hsn.filter(h => !/^(\d{4}|\d{6}|\d{8})$/.test(h));
    if (badHsn.length) { $('#codesMsg').textContent = '✗ HSN must have 4, 6 or 8 digits: ' + badHsn.join(', '); $('#codesMsg').className = 'field-msg bad'; return bad('Please correct the HSN codes.', '#cHsn'); }
    const badSac = sac.filter(h => !/^\d{6}$/.test(h));
    if (badSac.length) { $('#codesMsg').textContent = '✗ SAC must have 6 digits: ' + badSac.join(', '); $('#codesMsg').className = 'field-msg bad'; return bad('Please correct the SAC codes.', '#cSac'); }
    const odd = sac.filter(h => !/^99/.test(h));
    $('#codesMsg').textContent = odd.length ? 'Note: SAC ' + odd.join(', ') + ' does not start with 99. Please check it.' : '';
    $('#codesMsg').className = 'field-msg' + (odd.length ? ' warn' : '');
    // Udyam
    const udyam = $('#cUdyam').value.toUpperCase().replace(/\s/g, '');
    const cat = $('#cMsmeCat').value, act = $('#cUdyamAct').value;
    const uBad = m => { $('#udyamMsg').textContent = '✗ ' + m; $('#udyamMsg').className = 'field-msg bad'; return bad(m, '#cUdyam'); };
    if (udyam && !/^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/.test(udyam)) return uBad('The Udyam number must look like UDYAM-MH-00-0000000.');
    if (udyam && cat === 'Not Registered') return uBad('Please choose the MSME category (Micro, Small or Medium) for this Udyam number.');
    if (!udyam && cat !== 'Not Registered') return uBad('Please type the Udyam registration number, or choose "Not Registered".');
    if (udyam && !act) return uBad('Please choose the Udyam activity (Manufacturing, Services or Trading).');
    $('#udyamMsg').textContent = '';
    // address, pincode, retention
    const pin = $('#cPin').value.trim();
    if (pin && !/^[1-9]\d{5}$/.test(pin)) return bad('The pincode must have 6 digits and cannot start with 0.', '#cPin');
    const ret = Math.round(Number($('#cRetention').value) || 72);
    if (ret < 72) return bad('The retention period cannot be less than 72 months (Section 36 of the CGST Act).', '#cRetention');
    if (ret > 600) return bad('Please enter a retention period of 600 months or less.', '#cRetention');
    // data minimisation: no personal contact details in free-text fields
    const free = [['#cTrade', 'Trade name'], ['#cDesc', 'Business description'], ['#cAddr', 'Business address'], ['#cRetNote', 'Retention reason'], ['#cTally', 'Tally company name']];
    for (const [sel, label] of free) {
      const v = $(sel).value;
      const what = /[\w.+-]+@[\w-]+\.[\w.]+/.test(v) ? 'an e-mail address' : /(^|\D)[6-9]\d{9}(\D|$)|\+91[\s-]?\d{5}/.test(v.replace(/[\s-]/g, '')) ? 'a mobile number' : /(^|\D)\d{4}\s?\d{4}\s?\d{4}(\D|$)/.test(v) ? 'what looks like an Aadhaar number' : '';
      if (what) return bad(label + ' contains ' + what + '. Personal contact details are not stored (DPDP data minimisation). Please remove it.', sel);
    }
    const old = editingId ? S.Clients.get(editingId) : null;
    const c = Object.assign({}, old || {}, {
      id: editingId || S.uid(), name, gstin, state: chk.state, fy: $('#cFy').value,
      aato: ($$('input[name=aato]').find(r => r.checked) || {}).value || 'upto5',
      tradeName: $('#cTrade').value.trim(), pan: gstin.slice(2, 12),
      regType: $('#cRegType').value, constitution: $('#cConst').value, nature: $('#cNature').value, businessDesc: $('#cDesc').value.trim(),
      hsnCodes: hsn, sacCodes: sac, udyamNo: udyam, msmeCat: cat, udyamActivity: udyam ? act : '',
      address: $('#cAddr').value.trim(), pincode: pin, tallyCompany: $('#cTally').value.trim(), tallyPort: /^\d{4,5}$/.test($('#cTallyPort').value.trim()) ? $('#cTallyPort').value.trim() : '9000',
      retentionMonths: ret, retentionNote: $('#cRetNote').value.trim(),
      mapping: mapRows, updatedAt: new Date().toISOString()
    });
    if (old) {
      const was = [];
      for (const [k, l] of [['name', 'Legal name'], ['tradeName', 'Trade name'], ['regType', 'Registration type'], ['constitution', 'Constitution'], ['nature', 'Nature of business'], ['aato', 'Turnover slab'], ['fy', 'Financial year'], ['msmeCat', 'MSME category'], ['retentionMonths', 'Retention period'], ['tallyCompany', 'Tally company']])
        if (String(old[k] === undefined ? '' : old[k]) !== String(c[k] === undefined ? '' : c[k])) was.push(l + ': "' + (old[k] === undefined ? '' : old[k]) + '" → "' + c[k] + '"');
      if (codeText(old.hsnCodes) !== codeText(c.hsnCodes) || codeText(old.sacCodes) !== codeText(c.sacCodes)) was.push('HSN/SAC list changed');
      c.historyDetail = was;
    }
    c.history = ((old && old.history) || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: old ? 'Client details saved' + (c.historyDetail && c.historyDetail.length ? ': ' + c.historyDetail.join('; ') : '') : 'Client created' }]).slice(-500);
    delete c.historyDetail;
    if (!S.Clients.upsert(c)) { toast('Could not save. The storage may be full or blocked.', true); return false; }
    await selectClient(c.id);
    status('#clientSaved', 'saved');
    toast('Client saved. You can now upload invoices.');
    return true;
  }
  $('#clientForm').addEventListener('submit', async e => { e.preventDefault(); await saveClient(); });
  $('#btnClientSaveNew').addEventListener('click', async () => {
    if (!await saveClient()) return;
    fillForm(null); $('#cName').focus();
    toast('Client saved. Now type the details of the next client.');
  });
  $('#btnClientCancel').addEventListener('click', async () => {
    if ((formDirty || mapDirty) && !await UI.confirm1('Throw away the changes to this client that are not saved?', 'Yes, throw them away', true)) return;
    fillForm(client); if (!client) showForm(false); toast('Changes cancelled.');
  });
  $('#btnDeleteClient').addEventListener('click', async () => {
    if (!editingId) return;
    const c = S.Clients.get(editingId);
    const n = c && client && c.id === client.id ? invoices.length : (await S.Invoices.byClient(c.id)).length;
    if (!await UI.confirm2('Delete client "' + c.name + '" and its ' + n + ' uploaded invoice(s) from this tool?\n\nThe original files on your computer are not touched.',
      'Last check: client "' + c.name + '" and its ' + n + ' invoice(s) will be removed permanently. Save an encrypted backup first if you may need them.\n\nDelete now?', 'Delete')) return;
    await S.Invoices.clearClient(c.id);
    S.log('Client deleted (with ' + n + ' invoice(s))');
    S.Clients.remove(c.id);
    if (client && client.id === c.id) { client = null; invoices = []; S.Settings.set({ activeClientId: '' }); }
    fillForm(null); showForm(false); renderClientList(); updateChip();
    toast('Client deleted.');
  });
  async function selectClient(id) {
    client = S.Clients.get(id);
    S.Settings.set({ activeClientId: client ? client.id : '' });
    const all = client ? await S.Invoices.byClient(client.id) : [];
    invoices = all.filter(i => !i.np); npList = all.filter(i => i.np);
    for (const k in imgIssue) delete imgIssue[k];
    await revalidate();
    loadView();
    fillForm(client); renderClientList(); updateChip();
    if (client) fileHealth(false);
  }

  // backup (encrypted backup and restore are in security.js)
  $('#btnImportBackup').addEventListener('click', () => $('#fileImportBackup').click());
  $('#fileImportBackup').addEventListener('change', async e => {
    const file = e.target.files[0]; e.target.value = '';
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (!Array.isArray(data.clients)) throw new Error('bad');
      const existing = S.Clients.all();
      let added = 0, updated = 0;
      for (const c of data.clients) {
        if (!c || !c.id || !c.gstin) continue;
        const i = existing.findIndex(x => x.id === c.id);
        if (i >= 0) { existing[i] = c; updated++; } else { existing.push(c); added++; }
      }
      S.Clients.saveAll(existing);
      if (data.settings && data.settings.firmName) S.Settings.set({ firmName: data.settings.firmName });
      applySettings(); renderClientList();
      toast('Backup imported: ' + added + ' new client(s), ' + updated + ' updated.');
    } catch (err) { toast('This file is not a valid backup file from this tool.', true); }
  });

  // ------------------------------------------------------------ ledger mapping
  function renderMap() {
    const tb = $('#mapTable tbody');
    if ($('#mapCount')) $('#mapCount').textContent = mapRows.length ? '(' + mapRows.length + ' rows)' : '(empty)';
    if (!mapRows.length) { tb.innerHTML = '<tr><td colspan="4" class="empty">No ledger mapping yet. Click "Fill standard tax ledgers" to start, then add your parties.</td></tr>'; return; }
    tb.innerHTML = mapRows.map((r, i) =>
      '<tr data-i="' + i + '"><td><select data-k="category">' + E.MAP_CATEGORIES.map(c => '<option' + (c === r.category ? ' selected' : '') + '>' + c + '</option>').join('') + '</select></td>' +
      '<td><input data-k="key" class="mono" value="' + esc(r.key) + '" placeholder="' + (r.category === 'Party' ? 'GSTIN' : 'Rate %') + '"></td>' +
      '<td><input data-k="ledger" list="tallyLedgerList" value="' + esc(r.ledger) + '" placeholder="Exact ledger name in Tally">' + ledMark(r.ledger, r.create) + '</td>' +
      '<td><button class="btn small danger" data-del="' + i + '" title="Remove row">✕</button></td></tr>').join('');
  }
  $('#mapTable').addEventListener('input', e => {
    const tr = e.target.closest('tr[data-i]'); if (!tr) return;
    const r = mapRows[+tr.dataset.i]; const k = e.target.dataset.k;
    if (r && k) r[k] = k === 'key' && r.category === 'Party' ? e.target.value.toUpperCase().trim() : e.target.value;
    setMapDirty();
  });
  $('#mapTable').addEventListener('change', e => { if (e.target.dataset.k === 'category' || e.target.dataset.k === 'ledger') renderMap(); });
  $('#mapTable').addEventListener('click', e => {
    const d = e.target.closest('[data-del]'); if (!d) return;
    mapRows.splice(+d.dataset.del, 1); renderMap(); setMapDirty();
  });
  $('#btnAddMap').addEventListener('click', () => { mapRows.push({ category: 'Party', key: '', ledger: '' }); renderMap(); setMapDirty(); });
  $('#btnStdMap').addEventListener('click', () => {
    let n = 0;
    for (const r of E.standardLedgers()) if (!mapRows.some(x => x.category === r.category && String(x.key) === r.key)) { mapRows.push(r); n++; }
    renderMap(); setMapDirty();
    toast(n + ' standard ledger rows added. Change the names to match your Tally ledgers, then click Save mapping.');
  });
  $('#btnPartiesMap').addEventListener('click', () => {
    if (!client) return toast('Please save the client first.', true);
    let n = 0;
    for (const inv of invoices) {
      const g = inv.kind === 'Sale' ? inv.f.recipientGstin : inv.kind === 'Purchase' ? inv.f.supplierGstin : '';
      const nm = inv.kind === 'Sale' ? inv.f.recipientName : inv.f.supplierName;
      if (g && !mapRows.some(x => x.category === 'Party' && x.key === g)) { mapRows.push({ category: 'Party', key: g, ledger: nm || '' }); n++; }
    }
    renderMap(); if (n) setMapDirty();
    toast(n ? n + ' parties added. Check the ledger names, then click Save mapping.' : 'No new parties found in the uploaded invoices.');
  });
  function saveMap() {
    if (!client) { toast('Please save the client details first.', true); return false; }
    const bad = mapRows.filter(r => r.category === 'Party' && r.key && !G.checkGstin(r.key).ok);
    mapRows = mapRows.filter(r => (r.ledger || '').trim() || (r.key || '').trim());
    client.mapping = mapRows;
    client.history = (client.history || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Ledger mapping saved (' + mapRows.length + ' rows)' }]).slice(-500);
    S.Clients.upsert(client);
    renderMap();
    mapDirty = false; status('#mapSaved', 'saved');
    $('#mapMsg').innerHTML = bad.length ? '<div class="msg warn">Saved, but these party GSTINs look wrong: ' + bad.map(b => esc(b.key)).join(', ') + '</div>' : '';
    return true;
  }
  $('#btnSaveMap').addEventListener('click', saveMap);

  // ------------------------------------------------------------ Tally connection and ledger list (Requirement 8)
  const LG = window.Ledgers;
  const dtShow = iso => { if (!iso) return ''; const d = new Date(iso); const p = n => String(n).padStart(2, '0'); return p(d.getDate()) + '-' + p(d.getMonth() + 1) + '-' + d.getFullYear() + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()); };
  function tlStore() { return client ? S.Tally.get(client.id) : null; }
  let tlNames = new Set();
  /** ✔ / ➕ next to a ledger name: does it exist in the imported Tally list? */
  function ledMark(name, create) {
    if (!name || !String(name).trim() || !tlNames.size) return '';
    if (create && !tlNames.has(String(name).trim().toUpperCase())) return ' <span class="led-new" title="You chose to create this ledger in Tally: it is created when you send to Tally">➕ will be created in Tally</span>';
    return tlNames.has(String(name).trim().toUpperCase()) ? ' <span class="led-ok" title="This ledger exists in Tally">✔ in Tally</span>' : ' <span class="led-new" title="Not in the imported Tally list: Tally will create a NEW ledger">➕ new</span>';
  }
  function findLedger(st, name) {
    const u = String(name || '').trim().toUpperCase();
    return ((st && st.ledgers) || []).find(l => l.name.toUpperCase() === u || (l.alias || []).some(a => String(a).toUpperCase() === u)) || null;
  }
  const tlPort = () => (client && /^\d{4,5}$/.test(client.tallyPort || '') ? client.tallyPort : '9000');
  async function tallyAsk(xml, port) {
    const r = LG.parse(await S.tallyRequest(xml, port));
    if (r.tallyError) throw new Error('TallyPrime says: ' + r.tallyError);
    return r;
  }
  function renderTl() {
    const st = tlStore();
    tlNames = window.Tally.tallyNames(st);
    $('#tlStatus').innerHTML = !client ? '<p class="muted">Select or save a client first.</p>' : st
      ? '<div class="msg good small">Last synced on <b>' + esc(dtShow(st.at)) + '</b> (' + (st.source === 'live' ? 'from TallyPrime on this PC' : 'from the file ' + esc(st.file)) + (st.company ? ', company "' + esc(st.company) + '"' : '') + '): <b>' + st.ledgers.length + '</b> ledgers, ' + st.groups.length + ' groups, ' + st.vtypes.length + ' voucher types' + (st.ledgers.some(l => l.udyam) ? ', ' + st.ledgers.filter(l => l.udyam).length + ' with Udyam (MSME) numbers' : '') + '.</div>'
      : '<div class="msg warn small">No Tally ledger list yet for this client. Until you import it, the tool cannot check whether a party ledger already exists in Tally.</div>';
    $('#btnTlImport').textContent = st && st.source === 'live' ? 'Refresh from Tally' : 'Import ledgers from Tally';
    ['#btnTlShow', '#btnTlDup', '#btnTlAuto', '#btnTlRemove'].forEach(id => { $(id).disabled = !st; });
    $('#tallyLedgerList').innerHTML = ((st && st.ledgers) || []).map(l => '<option value="' + esc(l.name) + '">' + esc(l.parent + (l.gstin ? ' · ' + l.gstin : '')) + '</option>').join('');
    $('#tallyVtList').innerHTML = ((st && st.vtypes) || []).map(v => '<option value="' + esc(v.name) + '">' + esc(v.parent) + '</option>').join('');
    $('#tlView').innerHTML = '';
  }
  // Test connection: list the companies open in TallyPrime
  $('#btnTallyTest').addEventListener('click', async () => {
    const port = $('#cTallyPort').value.trim() || '9000', m = $('#tallyTestMsg');
    if (!/^\d{4,5}$/.test(port)) { m.innerHTML = '<div class="msg bad small">The port must be a number, normally 9000.</div>'; return; }
    m.innerHTML = '<div class="msg small">Asking TallyPrime on this PC (localhost:' + esc(port) + ')…</div>';
    try {
      const r = await tallyAsk(LG.companiesXml(), port);
      m.innerHTML = r.companies.length
        ? '<div class="msg good small">✔ Connected to TallyPrime. Companies open now (click one to use it, then click Save):<br>' + r.companies.map(c => '<button type="button" class="btn small" data-pickco="' + esc(c) + '">' + esc(c) + '</button>').join(' ') + '</div>'
        : '<div class="msg warn small">TallyPrime answered on port ' + esc(port) + ', but no company is open in that TallyPrime.<br>' +
          '• Open the client\'s company in TallyPrime and click Test connection again.<br>' +
          '• <b>Two TallyPrime windows open</b> (for example TallyPrime and TallyPrime Edit Log)? Only the one opened first answers on port ' + esc(port) + '. ' +
          'Close the other TallyPrime, then close and reopen the one with the company. Or give the second one its own port ' +
          '(F1 Help &gt; Settings &gt; Connectivity, for example 9001), restart it, and type that port here.</div>';
    } catch (e) { m.innerHTML = '<div class="msg bad small">' + esc(e.message) + '</div>'; }
  });
  $('#tallyTestMsg').addEventListener('click', e => {
    const b = e.target.closest('[data-pickco]'); if (!b) return;
    $('#cTally').value = b.dataset.pickco; formDirty = true; status('#clientSaved', 'dirty');
    toast('Tally company set to "' + b.dataset.pickco + '". Click Save to keep it.');
  });
  async function saveTl(r, source, file, company) {
    const prev = tlStore();
    const rec = { at: nowIso(), source, file: file || '', company: company || '', ledgers: r.ledgers, groups: r.groups, vtypes: r.vtypes };
    await S.Tally.put(client.id, rec);
    let diff = '';
    if (prev) {
      const was = new Set(prev.ledgers.map(l => l.name)), now = new Set(rec.ledgers.map(l => l.name));
      const add = rec.ledgers.filter(l => !was.has(l.name)).length, gone = prev.ledgers.filter(l => !now.has(l.name)).length;
      diff = ' (' + add + ' new, ' + gone + ' no longer in Tally)';
    }
    client.history = (client.history || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Tally ledger list ' + (prev ? 'refreshed' : 'imported') + ' (' + rec.ledgers.length + ' ledgers, ' + (source === 'live' ? 'from TallyPrime' : 'from a file') + ')' + diff }]).slice(-500);
    S.Clients.upsert(client);
    S.log('Tally ledger list ' + (prev ? 'refreshed' : 'imported') + ' (' + rec.ledgers.length + ' ledgers, ' + source + ')');
    renderTl(); renderMap();
    if ($('#view-tally').classList.contains('active')) renderTally();
    return diff;
  }
  // Method A: live from TallyPrime on this PC
  $('#btnTlImport').addEventListener('click', async () => {
    if (!client) return toast('Please select or save the client first.', true);
    if (!client.tallyCompany) return toast('First enter the Tally company name in the client details (use "Test connection" to pick it) and click Save.', true);
    const b = $('#btnTlImport'); b.disabled = true; const old = b.textContent; b.textContent = 'Reading from Tally…';
    try {
      const port = tlPort();
      const co = await tallyAsk(LG.companiesXml(), port);
      const exact = co.companies.find(n => n.trim().toUpperCase() === client.tallyCompany.trim().toUpperCase());
      if (!exact) throw new Error('The company "' + client.tallyCompany + '" is not open in TallyPrime. ' + (co.companies.length ? 'Open now: ' + co.companies.join(', ') + '.' : 'No company is open in the TallyPrime on port ' + tlPort() + '. If two TallyPrime windows are open (e.g. TallyPrime and TallyPrime Edit Log), only the first one opened answers on this port: close the other one.') + ' Open it in Tally (or correct the name in the client details) and try again.');
      const gr = await tallyAsk(LG.mastersXml(exact, 'Groups'), port);
      const ld = await tallyAsk(LG.mastersXml(exact, 'Ledgers'), port);
      let vt = { vtypes: [] };
      try { vt = await tallyAsk(LG.mastersXml(exact, 'Voucher Types'), port); } catch (e) { console.warn(e); }
      if (!ld.ledgers.length) throw new Error('TallyPrime answered, but sent no ledgers for "' + exact + '".');
      const diff = await saveTl({ ledgers: ld.ledgers, groups: gr.groups.length ? gr.groups : ld.groups, vtypes: vt.vtypes.length ? vt.vtypes : ld.vtypes }, 'live', '', exact);
      toast(ld.ledgers.length + ' ledgers read from TallyPrime' + diff + '.');
    } catch (e) {
      $('#tlStatus').insertAdjacentHTML('beforeend', '<div class="msg bad small">' + esc(e.message) + '</div>');
      toast('Could not read the ledgers from TallyPrime. See the message on the page.', true);
    } finally { b.disabled = false; b.textContent = old; renderTlLabel(); }
  });
  function renderTlLabel() { const st = tlStore(); $('#btnTlImport').textContent = st && st.source === 'live' ? 'Refresh from Tally' : 'Import ledgers from Tally'; }
  // Method B: XML file exported from Tally on another PC
  $('#btnTlFile').addEventListener('click', () => { if (!client) return toast('Please select or save the client first.', true); $('#fileTl').click(); });
  $('#fileTl').addEventListener('change', async e => {
    const files = [...e.target.files]; e.target.value = '';
    if (!files.length) return;
    const all = { ledgers: [], groups: [], vtypes: [] }; let company = '';
    try {
      for (const f of files) {
        if (f.size > 60 * 1024 * 1024) throw new Error('The file "' + f.name + '" is too large (over 60 MB).');
        const buf = new Uint8Array(await f.arrayBuffer());
        const utf16 = buf.length > 1 && ((buf[0] === 0xFF && buf[1] === 0xFE) || (buf.length > 3 && buf[1] === 0 && buf[3] === 0));
        const r = LG.parse(new TextDecoder(utf16 ? 'utf-16le' : 'utf-8').decode(buf));
        company = company || r.company || '';
        for (const k of ['ledgers', 'groups', 'vtypes']) for (const x of r[k]) { const i = all[k].findIndex(y => y.name === x.name); if (i >= 0) all[k][i] = x; else all[k].push(x); }
      }
    } catch (err) { return toast(err.message, true); }
    if (!all.ledgers.length && !all.groups.length && !all.vtypes.length) return toast('No ledgers, groups or voucher types found. In Tally, export "List of Accounts" in XML (Data Interchange) format.', true);
    if (company && client.tallyCompany && company.toUpperCase() !== client.tallyCompany.toUpperCase() &&
      !(await UI.confirm1('This file is from the Tally company "' + company + '", but this client is linked to "' + client.tallyCompany + '". Import it anyway?'))) return;
    const prev = tlStore();
    if (!all.ledgers.length && prev) { all.ledgers = prev.ledgers; for (const k of ['groups', 'vtypes']) if (!all[k].length) all[k] = prev[k]; }
    else if (prev) { if (!all.groups.length) all.groups = prev.groups; if (!all.vtypes.length) all.vtypes = prev.vtypes; }
    const diff = await saveTl(all, 'file', files.map(f => f.name).join(', '), company || client.tallyCompany || '');
    toast(all.ledgers.length + ' ledgers, ' + all.groups.length + ' groups, ' + all.vtypes.length + ' voucher types imported' + diff + '. Please delete the copied XML file from this PC when done.');
  });
  // Ledger list with search
  $('#btnTlShow').addEventListener('click', () => {
    tlGroup = '';
    $('#tlView').innerHTML = '<div class="btn-row"><input id="tlSearch" type="search" placeholder="Search name, GSTIN, group…" style="min-width:260px"></div><div class="tl-groups" id="tlGroups"></div><div class="table-wrap"><table class="tbl" id="tlTable"><thead><tr><th>Ledger name</th><th>Alias</th><th>Group</th><th>GSTIN</th><th>Reg. type</th><th>State</th><th>PAN</th><th>Udyam</th><th class="r">Opening</th></tr></thead><tbody></tbody></table></div>';
    drawTl('');
  });
  let tlGroup = '';   // Phase 28: filter the ledger list by its main Tally group
  function drawTl(q) {
    const st = tlStore(); if (!st) return;
    const u = q.trim().toUpperCase();
    const rootOf = l => LG.rootGroup(l.parent, st.groups) || l.parent || '(no group)';
    const cnt = {}; for (const l of st.ledgers) { const g = rootOf(l); cnt[g] = (cnt[g] || 0) + 1; }
    $('#tlGroups').innerHTML = '<button class="chip' + (!tlGroup ? ' active' : '') + '" data-tlg="">All groups (' + st.ledgers.length + ')</button>' +
      Object.keys(cnt).sort((a, b) => cnt[b] - cnt[a] || a.localeCompare(b)).map(g => '<button class="chip' + (tlGroup === g ? ' active' : '') + '" data-tlg="' + esc(g) + '">' + esc(g) + ' (' + cnt[g] + ')</button>').join('');
    const rows = st.ledgers.filter(l => (!tlGroup || rootOf(l) === tlGroup) && (!u || [l.name, l.parent, l.gstin, l.pan].concat(l.alias || []).some(x => String(x || '').toUpperCase().includes(u))));
    $('#tlTable tbody').innerHTML = rows.slice(0, 500).map(l => '<tr><td>' + esc(l.name) + '</td><td class="small">' + esc((l.alias || []).join(', ')) + '</td><td>' + esc(l.parent) + '</td><td class="mono">' + esc(l.gstin) + '</td><td class="small">' + esc(l.regType) + '</td><td class="small">' + esc(l.state) + '</td><td class="mono">' + esc(l.pan) + '</td><td class="mono small">' + esc(l.udyam) + '</td><td class="r">' + (l.opening ? G.inr(Math.abs(l.opening)) + (l.opening < 0 ? ' Dr' : ' Cr') : '') + '</td></tr>').join('') +
      (rows.length > 500 ? '<tr><td colspan="9" class="muted">Showing 500 of ' + rows.length + '. Type in the search box to narrow down.</td></tr>' : '') + (!rows.length ? '<tr><td colspan="9" class="empty">No ledger found.</td></tr>' : '');
  }
  $('#tlView').addEventListener('input', e => { if (e.target.id === 'tlSearch') drawTl(e.target.value); });
  // Duplicate report
  let tlDups = [];
  $('#btnTlDup').addEventListener('click', () => {
    tlDups = LG.duplicates(tlStore());
    $('#tlView').innerHTML = !tlDups.length ? '<div class="msg good">No duplicate-looking ledgers found.</div>'
      : '<div class="msg warn">' + tlDups.length + ' set(s) of ledgers look like duplicates. Check them in TallyPrime and merge or rename them there. The tool never changes Tally ledgers by itself.</div>' +
      '<div class="btn-row"><button class="btn small" id="btnTlDupXls">Save this report to Excel</button></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Why</th><th>Ledgers (group, GSTIN)</th></tr></thead><tbody>' +
      tlDups.map(d => '<tr><td class="nw">' + esc(d.why) + '</td><td>' + d.ledgers.map(l => '<div>' + esc(l.name) + ' <span class="muted small">(' + esc(l.parent) + (l.gstin ? ', ' + esc(l.gstin) : '') + ')</span></div>').join('') + '</td></tr>').join('') + '</tbody></table></div>';
  });
  $('#tlView').addEventListener('click', e => {
    const g = e.target.closest('[data-tlg]');
    if (g) { tlGroup = g.dataset.tlg; drawTl(($('#tlSearch') || {}).value || ''); return; }
    if (e.target.id !== 'btnTlDupXls') return;
    const rows = []; tlDups.forEach((d, i) => d.ledgers.forEach(l => rows.push({ 'Set': i + 1, 'Why': d.why, 'Ledger Name': l.name, 'Group': l.parent, 'GSTIN/UIN': l.gstin, 'PAN': l.pan, 'State': l.state })));
    const ws = XLSX.utils.json_to_sheet(rows); ws['!cols'] = [6, 22, 40, 24, 18, 12, 16].map(w => ({ wch: w }));
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, 'Duplicate Ledgers'); G.brandWorkbook(wb, 'Tally Duplicate Ledger Report');
    XLSX.writeFile(wb, 'Tally Duplicate Ledgers - ' + String(client.name || '').replace(/[\\\/:*?"<>|]+/g, ' ').slice(0, 40) + '.xlsx');
  });
  // Fill the mapping from the Tally list (only where exactly one ledger fits)
  function guessLedger(st, row) {
    const L = st.ledgers, root = l => LG.rootGroup(l.parent, st.groups).toUpperCase();
    const c = row.category, rate = row.key === '' || row.key === undefined ? null : Number(String(row.key).replace('%', ''));
    const hasRate = n => rate === null || isNaN(rate) || new RegExp('(^|[^\\d.])' + String(+rate).replace('.', '\\.') + '(\\.0+)?\\s*%?($|[^\\d.])').test(n);
    let pool = [];
    if (c === 'Party') pool = row.key && /^\d{2}[A-Z]{5}/.test(row.key) ? L.filter(l => l.gstin === String(row.key).toUpperCase()) : [];
    else if (c === 'Sales' || c === 'Purchase') pool = L.filter(l => root(l) === (c === 'Sales' ? 'SALES ACCOUNTS' : 'PURCHASE ACCOUNTS') && hasRate(l.name));
    else if (c === 'Round Off') pool = L.filter(l => /ROUND/i.test(l.name));
    else if (c === 'TCS' || c === 'TDS') pool = L.filter(l => new RegExp('\\b' + c + '\\b', 'i').test(l.name));
    else {
      const io = c.split(' ')[0], tax = c.split(' ')[1];
      const taxRe = tax === 'SGST' ? /SGST|UTGST/i : new RegExp(tax, 'i');
      const ioRe = io === 'Output' ? /OUTPUT|PAYABLE/i : /INPUT|ITC|RECEIVABLE/i, otherRe = io === 'Output' ? /INPUT|ITC|RECEIVABLE/i : /OUTPUT|PAYABLE/i;
      pool = L.filter(l => taxRe.test(l.name) && !otherRe.test(l.name) && (tax === 'Cess' || hasRate(l.name)));
      const withIo = pool.filter(l => ioRe.test(l.name)); if (withIo.length) pool = withIo;
    }
    return pool.length === 1 ? pool[0].name : '';
  }
  $('#btnTlAuto').addEventListener('click', () => {
    const st = tlStore(); if (!st) return;
    if (!mapRows.some(r => r.category !== 'Party')) for (const r of E.standardLedgers()) mapRows.push(r);
    let fixed = 0, left = 0;
    for (const r of mapRows) {
      if (r.ledger && tlNames.has(String(r.ledger).trim().toUpperCase())) { const l = findLedger(st, r.ledger); if (l && l.name !== r.ledger) { r.ledger = l.name; fixed++; } continue; }
      const g = guessLedger(st, r);
      if (g) { r.ledger = g; fixed++; } else left++;
    }
    renderMap(); if (fixed) setMapDirty();
    toast(fixed + ' row(s) filled from the Tally list' + (left ? '; ' + left + ' row(s) still show "➕ new": pick them from the dropdown' : '') + '. Check, then click Save mapping.');
  });
  // ------------------------------------------------------------ Phase 28: "Match my Tally ledgers"
  const TALLY_GROUPS = { Sales: ['SALES ACCOUNTS'], Purchase: ['PURCHASE ACCOUNTS'], 'Fixed Asset': ['FIXED ASSETS'], 'Round Off': ['INDIRECT EXPENSES', 'INDIRECT INCOMES'], TDS: ['DUTIES & TAXES'], TCS: ['DUTIES & TAXES'] };
  const groupsFor = c => TALLY_GROUPS[c] || (/^(Output|Input) /.test(c) ? ['DUTIES & TAXES'] : null);
  /** A plain description of what a mapping row is for. */
  function needLabel(n) {
    const k = n.key, num = k !== '' && !isNaN(Number(k));
    const ntName = s => ({ 'NON-GST': 'Non-GST', EXEMPT: 'Exempt', 'NIL RATED': 'Nil rated' })[String(s).toUpperCase()] || s;
    if (n.category === 'Sales' || n.category === 'Purchase') return n.category + (num ? ' @ ' + k + '%' : k ? ' – ' + ntName(k) : ' (GST rate not given)');
    if (/CGST|SGST/.test(n.category)) return n.category + (num ? ' ' + k + '% (half of ' + (+k * 2) + '%)' : '');
    return n.category + (num ? ' ' + k + '%' : '');
  }
  /** Ledgers of the right Tally group, best first. score >= 4 = a good suggestion. */
  function rankLedgers(st, category, key) {
    if (!st || !st.ledgers) return [];
    const root = l => LG.rootGroup(l.parent, st.groups).toUpperCase();
    const gs = groupsFor(category);
    let pool = gs ? st.ledgers.filter(l => gs.includes(root(l))) : st.ledgers.filter(l => !/SUNDRY/i.test(root(l)));
    if (!pool.length) pool = st.ledgers.filter(l => !/SUNDRY|BANK|CASH/i.test(root(l)));
    const rate = key !== '' && !isNaN(Number(key)) ? Number(key) : null;
    const m = /^(Output|Input) (CGST|SGST|IGST|Cess)$/.exec(category);
    return pool.map(l => {
      const nm = [l.name].concat(l.alias || []).join(' ').toUpperCase();
      const nums = (nm.match(/\d+(\.\d+)?/g) || []).map(Number);
      let s = 1;
      if (rate !== null) {
        if (nums.includes(rate)) s += 5;
        else if (m && (m[2] === 'CGST' || m[2] === 'SGST') && nums.includes(rate * 2)) s += 3;
        else if (nums.some(x => x > 0 && x <= 40)) s -= 3;
      }
      if (m) {
        const words = { CGST: /CGST|CENTRAL/, SGST: /SGST|UTGST|STATE TAX/, IGST: /IGST|INTEGRATED/, CESS: /CESS/ }, tax = m[2].toUpperCase();
        if (words[tax].test(nm)) s += 4;
        if (Object.entries(words).some(([k2, re]) => k2 !== tax && re.test(nm))) s -= 8;
        const io = m[1] === 'Output' ? /OUTPUT|PAYABLE|SALES/ : /INPUT|ITC|RECEIVABLE|PURCHASE/, other = m[1] === 'Output' ? /INPUT|ITC|RECEIVABLE/ : /OUTPUT|PAYABLE/;
        if (io.test(nm)) s += 6;   // your own Input / Output ledger beats a shared one
        if (other.test(nm)) s -= 6;
      } else if ((category === 'Sales' || category === 'Purchase') && rate === null && key) {
        const k = String(key).toUpperCase();
        const want = /NIL/.test(k) ? /NIL/ : /EXEMPT/.test(k) ? /EXEMPT/ : /NON[\s-]?GST|NOT TAXABLE|NON TAXABLE|NO GST/;
        if (want.test(nm)) s += 5; else if (/EXEMPT|NIL|NON[\s-]?GST/.test(nm)) s += 2;
      } else if (category === 'Sales' || category === 'Purchase') {
        if (/EXEMPT|NIL|NON[\s-]?GST/.test(nm)) s -= 5;
        if (/GST|TAXABLE|LOCAL|INTER/.test(nm)) s += 1;
      } else if (category === 'Round Off') { if (/ROUND/.test(nm)) s += 5; }
      else if (category === 'TDS' || category === 'TCS') { if (new RegExp('\\b' + category + '\\b').test(nm)) s += 5; }
      return { name: l.name, parent: l.parent, score: s };
    }).sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  }
  let matchRows = [];
  function renderMatch() {
    const card = $('#matchCard'); if (!card) return;
    if (!client) { card.hidden = true; return; }
    card.hidden = false;
    const st = tlStore();
    if (!st) {
      $('#matchMsg').innerHTML = '<div class="msg warn">First bring in the ledger list of this client from Tally (step 1 above), so the tool can show your own ledgers here.</div>';
      $('#matchTable tbody').innerHTML = ''; matchRows = []; return;
    }
    tlNames = window.Tally.tallyNames(st);
    const cr = window.Tally.createIndex(client.mapping);
    const needs = window.Tally.ledgerNeeds(invoices, client, tallyOpts());
    matchRows = needs.map(n => {
      const cands = rankLedgers(st, n.category, n.key);
      const inT = n.ledger && tlNames.has(n.ledger.trim().toUpperCase());
      const create = !inT && n.ledger && cr[n.ledger.trim().toUpperCase()];
      const top = cands[0], unique = top && top.score >= 4 && !(cands[1] && cands[1].score === top.score);
      let pick = '', state;
      if (inT) { const l = findLedger(st, n.ledger); pick = l ? l.name : n.ledger; state = 'ok'; }
      else if (create) { pick = '__create__'; state = 'create'; }
      else if (unique) { pick = top.name; state = 'suggest'; }
      else state = 'choose';
      return Object.assign({}, n, { cands, pick, state, createName: n.ledger || n.suggestion || needLabel(n) });
    });
    drawMatch();
  }
  function matchStatus(r) {
    return r.state === 'ok' ? '<span class="led-ok">✔ In Tally</span>' : r.state === 'create' ? '<span class="led-new">➕ Will be created in Tally</span>'
      : r.state === 'suggest' ? '<span class="led-ask">★ Suggested – click "Save matches"</span>' : r.state === 'changed' ? '<span class="led-ask">Changed – click "Save matches"</span>' : '<span class="bad-t">❓ Please choose</span>';
  }
  function drawMatch() {
    const need = matchRows.filter(r => r.state === 'choose').length;
    $('#matchMsg').innerHTML = !matchRows.length ? '<div class="msg">No invoices that need ledgers yet.</div>'
      : need ? '<div class="msg warn"><b>' + need + '</b> of ' + matchRows.length + ' still need your choice. Pick your ledger from the list (★ = best guess), or "➕ Create it in Tally".</div>'
        : '<div class="msg good">Every ledger is matched' + (matchRows.some(r => r.state === 'suggest' || r.state === 'changed') ? ' – click <b>Save matches</b> to keep it' : '') + '.</div>';
    $('#matchTable tbody').innerHTML = matchRows.map((r, i) => {
      const good = r.cands.filter(c => c.score >= 4), rest = r.cands.filter(c => c.score < 4);
      const opt = c => '<option value="' + esc(c.name) + '"' + (c.name === r.pick ? ' selected' : '') + '>' + (c.score >= 4 ? '★ ' : '') + esc(c.name) + '</option>';
      const extra = r.pick && r.pick !== '__create__' && !r.cands.some(c => c.name === r.pick) ? '<option value="' + esc(r.pick) + '" selected>' + esc(r.pick) + '</option>' : '';
      return '<tr data-mi="' + i + '"><td><b>' + esc(needLabel(r)) + '</b><div class="muted small">' + esc(r.examples.slice(0, 3).join(', ')) + '</div></td><td class="r">' + r.count + '</td><td>' +
        '<select data-mpick class="match-sel"><option value="">– choose your Tally ledger –</option>' + extra +
        (good.length ? '<optgroup label="Suggested">' + good.map(opt).join('') + '</optgroup>' : '') +
        (rest.length ? '<optgroup label="Other ledgers in ' + esc((groupsFor(r.category) || ['your Tally'])[0].toLowerCase()) + '">' + rest.map(opt).join('') + '</optgroup>' : '') +
        '<option value="__create__"' + (r.pick === '__create__' ? ' selected' : '') + '>➕ Create it in Tally…</option></select>' +
        (r.pick === '__create__' ? '<div class="small">New ledger name: <input data-mcname value="' + esc(r.createName) + '"> <span class="muted">under "' + esc(window.Tally.ledgerGroupOf(r.category, r.key).parent) + '"</span></div>' : '') +
        '</td><td class="small">' + matchStatus(r) + '</td></tr>';
    }).join('');
  }
  if ($('#matchTable')) {
    $('#matchTable').addEventListener('change', e => {
      const tr = e.target.closest('tr[data-mi]'); if (!tr) return;
      const r = matchRows[+tr.dataset.mi];
      if (e.target.matches('[data-mpick]')) { r.pick = e.target.value; r.state = r.pick ? 'changed' : 'choose'; drawMatch(); $('#matchSaved').textContent = 'Not saved yet'; }
    });
    $('#matchTable').addEventListener('input', e => {
      const tr = e.target.closest('tr[data-mi]'); if (!tr || !e.target.matches('[data-mcname]')) return;
      matchRows[+tr.dataset.mi].createName = e.target.value; $('#matchSaved').textContent = 'Not saved yet';
    });
    $('#btnMatchSuggest').addEventListener('click', () => {
      let n = 0;
      for (const r of matchRows) if (r.state === 'choose' && r.cands[0] && r.cands[0].score >= 4) { r.pick = r.cands[0].name; r.state = 'changed'; n++; }
      drawMatch(); toast(n ? n + ' row(s) filled with the ★ suggestion. Check them, then click "Save matches".' : 'No more suggestions: please choose the remaining rows yourself, or "Create it in Tally".');
    });
    $('#btnMatchSave').addEventListener('click', async () => {
      if (!client) return;
      if (mapDirty && !(await UI.confirm1('The ledger mapping on Client Setup has unsaved changes. Saving the matches will replace them. Continue?'))) return;
      const todo = matchRows.filter(r => r.pick && (r.state === 'suggest' || r.state === 'changed'));
      if (!todo.length) return toast('Nothing to save: choose a ledger first.', true);
      const bad = todo.find(r => r.pick === '__create__' && !String(r.createName || '').trim());
      if (bad) return toast('Please type a name for the new ledger "' + needLabel(bad) + '".', true);
      client.mapping = (client.mapping || []).slice();
      const lines = [];
      const sameKey = (a, b) => String(a).trim().toUpperCase() === String(b).trim().toUpperCase() || (String(a).trim() !== '' && String(b).trim() !== '' && !isNaN(+a) && !isNaN(+b) && +a === +b);
      for (const r of todo) {
        const create = r.pick === '__create__', name = create ? String(r.createName).trim() : r.pick;
        const key = String(r.key);
        const keyless = r.category === 'Round Off' || /Cess$/.test(r.category) || r.category === 'Fixed Asset';
        const i = client.mapping.findIndex(m => m.category === r.category && (keyless || sameKey(m.key, key)));
        const row = { category: r.category, key, ledger: name };
        if (create) row.create = true;
        if (i >= 0) client.mapping[i] = row; else client.mapping.push(row);
        lines.push(needLabel(r) + ' → ' + name + (create ? ' (create in Tally)' : ''));
      }
      client.history = (client.history || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Tally ledgers matched: ' + lines.join('; ') }]).slice(-500);
      S.Clients.upsert(client);
      mapRows = JSON.parse(JSON.stringify(client.mapping)); mapDirty = false; renderMap();
      renderTally();
      if (!$('#xWrap').hidden) xCheck();
      $('#matchSaved').textContent = 'Saved';
      toast(todo.length + ' ledger match(es) saved.');
    });
  }
  // ------------------------------------------------------------ Phase 32: one-click Tally ledgers
  // One button: read the ledger list from TallyPrime, work out every ledger the invoices need,
  // use the ledgers that already exist, highlight possible duplicates, create only the missing ones.
  const squash = s => String(s || '').toUpperCase().replace(/&/g, ' AND ').replace(/\b(A\/C|AC|ACCOUNT|ACCOUNTS|LEDGER)\b/g, ' ').replace(/(\d)\.0+(?!\d)/g, '$1').replace(/[^A-Z0-9.]+/g, '');
  let oneRows = [], oneCid = null;
  /** Read groups + ledgers live from TallyPrime and keep them as this client's ledger list. */
  async function readTallyNow() {
    const port = tlPort();
    const co = await tallyAsk(LG.companiesXml(), port);
    const exact = co.companies.find(n => n.trim().toUpperCase() === client.tallyCompany.trim().toUpperCase());
    if (!exact) throw new Error('The company "' + client.tallyCompany + '" is not open in TallyPrime. ' + (co.companies.length ? 'Open now: ' + co.companies.join(', ') + '.' : 'No company is open in the TallyPrime on port ' + port + '.') + ' Open it in TallyPrime (or correct the company name on Client Setup) and click again.');
    const gr = await tallyAsk(LG.mastersXml(exact, 'Groups'), port);
    const ld = await tallyAsk(LG.mastersXml(exact, 'Ledgers'), port);
    let vt = { vtypes: [] };
    try { vt = await tallyAsk(LG.mastersXml(exact, 'Voucher Types'), port); } catch (e) { console.warn(e); }
    if (!ld.ledgers.length) throw new Error('TallyPrime answered, but sent no ledgers for "' + exact + '".');
    await saveTl({ ledgers: ld.ledgers, groups: gr.groups.length ? gr.groups : ld.groups, vtypes: vt.vtypes.length ? vt.vtypes : ld.vtypes }, 'live', '', exact);
    return { st: tlStore(), company: exact, port };
  }
  /** Every ledger the invoices need, compared with the Tally list. state: exists | similar | create */
  function planLedgers(st) {
    const rows = [], taken = new Set(st.ledgers.flatMap(l => [l.name].concat(l.alias || [])).map(n => n.trim().toUpperCase()));
    const sq = new Map();
    for (const l of st.ledgers) for (const n of [l.name].concat(l.alias || [])) { const k = squash(n); if (k && !sq.has(k)) sq.set(k, l); }
    const planned = new Set();
    const uniqueName = (name, extra) => { let n = String(name).trim(); if (planned.has(n.toUpperCase()) && extra) n += ' (' + extra + ')'; planned.add(n.toUpperCase()); return n; };
    const cr = window.Tally.createIndex(client.mapping);
    // 1. sales, purchase, GST, cess, round off, fixed asset
    for (const n of window.Tally.ledgerNeeds(invoices, client, tallyOpts())) {
      const g = window.Tally.ledgerGroupOf(n.category, n.key);
      const base = { type: 'ledger', category: n.category, key: String(n.key), label: needLabel(n), count: n.count, examples: n.examples, group: g };
      const mapped = n.ledger && findLedger(st, n.ledger);
      if (mapped) { rows.push(Object.assign(base, { state: 'exists', name: mapped.name, parent: mapped.parent, why: 'your saved ledger' })); continue; }
      let want = String(n.ledger || (n.category === 'Fixed Asset' ? 'Fixed Assets - New Purchases' : n.suggestion) || needLabel(n)).trim();
      if (n.ledger && cr[n.ledger.trim().toUpperCase()]) { rows.push(Object.assign(base, { state: 'create', name: uniqueName(want), why: 'you chose to create it' })); continue; }
      const same = findLedger(st, want) || sq.get(squash(want));
      if (same) { rows.push(Object.assign(base, { state: 'exists', name: same.name, parent: same.parent, why: 'same name already in Tally' })); continue; }
      const gs = groupsFor(n.category);   // only ledgers of the right Tally group (a sales ledger is never used for purchases)
      const cands = rankLedgers(st, n.category, n.key).filter(c => c.score >= 5 && (!gs || gs.includes(LG.rootGroup(c.parent, st.groups).toUpperCase())));
      if (cands.length === 1 || (cands.length > 1 && cands[0].score > cands[1].score)) {
        rows.push(Object.assign(base, { state: 'similar', name: cands[0].name, parent: cands[0].parent, newName: want, choice: 'use', options: cands.slice(0, 6), why: 'Tally already has a similar ledger – it is used, nothing new is created' }));
        continue;
      }
      if (cands.length > 1) { rows.push(Object.assign(base, { state: 'similar', name: '', newName: want, choice: '', options: cands.slice(0, 6), why: cands.length + ' similar ledgers in Tally – please choose one, or create a new one' })); continue; }
      rows.push(Object.assign(base, { state: 'create', name: uniqueName(want), why: 'not in Tally' }));
    }
    // 2. customers and suppliers
    const idx = window.Tally.mapIndex(client.mapping), byKey = {};
    for (const inv of invoices) {
      if (inv.np || inv.noTally || (inv.kind !== 'Sale' && inv.kind !== 'Purchase')) continue;
      const pk = window.Tally.partyKey(inv), key = String(pk.key).toUpperCase(), sale = inv.kind === 'Sale';
      const ex = inv.f.invoiceNo || inv.fileName;
      if (byKey[key]) { byKey[key].count++; if (byKey[key].examples.length < 5) byKey[key].examples.push(ex); continue; }
      const parent = sale ? 'Sundry Debtors' : 'Sundry Creditors';
      const base = byKey[key] = { type: 'party', category: 'Party', key, label: key === 'B2C' ? 'Sales without GSTIN (B2C / cash)' : (sale ? 'Customer: ' : 'Supplier: ') + (pk.name || pk.key) + (pk.gstin ? ' · ' + pk.gstin : ''), count: 1, examples: [ex],
        group: { parent }, gstin: pk.gstin, stateName: pk.gstin ? G.stateFromGstin(pk.gstin) : (G.STATES[inv.f.posCode] || ''), sale };
      rows.push(base);
      const mapRow = (client.mapping || []).find(r => r.category === 'Party' && String(r.key || '').trim().toUpperCase() === key);
      const mapped = idx['Party|' + key];
      if (mapped) {
        const l = findLedger(st, mapped);
        if (l) { Object.assign(base, { state: 'exists', name: l.name, parent: l.parent, why: 'your saved ledger' }); continue; }
        if (mapRow && mapRow.create) { Object.assign(base, { state: 'create', name: uniqueName(mapped, pk.gstin), why: 'you chose to create it' }); continue; }
      }
      if (key === 'B2C') {
        const cash = findLedger(st, 'Cash');
        Object.assign(base, cash ? { state: 'exists', name: cash.name, parent: cash.parent, why: 'B2C sales are posted to the Cash ledger' }
          : { state: 'similar', name: '', newName: 'Cash', choice: '', options: [], why: 'no "Cash" ledger in Tally – choose the ledger for B2C sales' });
        continue;
      }
      if (pk.gstin && !G.checkGstin(pk.gstin).ok) { Object.assign(base, { state: 'blocked', name: '', why: 'the GSTIN ' + pk.gstin + ' on the bill is not valid (check digit) – correct the bill first; no ledger is created' }); continue; }
      const m = LG.matchParty(pk, st, parent);
      if (m.how === 'gstin') { Object.assign(base, { state: 'exists', name: m.ledger.name, parent: m.ledger.parent, why: 'same GSTIN in Tally' }); continue; }
      const want = String(mapped || pk.name || pk.key).trim();
      if (m.how === 'choose') {
        Object.assign(base, { state: 'similar', name: '', newName: want, choice: '', options: m.candidates.slice(0, 6).map(c => ({ name: c.name, parent: c.parent, gstin: c.gstin })), why: 'possible duplicate: ' + m.why });
        continue;
      }
      let nm = want;
      if (taken.has(nm.toUpperCase())) nm += ' (' + (pk.gstin || 'new') + ')';
      Object.assign(base, { state: 'create', name: uniqueName(nm, pk.gstin), why: pk.gstin ? 'no ledger with GSTIN ' + pk.gstin + ' or a similar name' : 'no ledger with a similar name' });
    }
    return rows;
  }
  /** Save the ledger choices into the client's ledger mapping (create = still to be created in Tally). */
  function saveOneMapping(rows, how) {
    client.mapping = (client.mapping || []).slice();
    const lines = [];
    const sameKey = (a, b) => String(a).trim().toUpperCase() === String(b).trim().toUpperCase() || (String(a).trim() !== '' && String(b).trim() !== '' && !isNaN(+a) && !isNaN(+b) && +a === +b);
    for (const r of rows) {
      const keyless = r.category === 'Round Off' || /Cess$/.test(r.category) || r.category === 'Fixed Asset';
      const i = client.mapping.findIndex(m => m.category === r.category && (keyless || sameKey(m.key, r.key)));
      const row = { category: r.category, key: r.key, ledger: r.name };
      if (r.create) row.create = true;
      const old = i >= 0 ? client.mapping[i] : null;
      if (old && old.ledger === row.ledger && !!old.create === !!row.create) continue;
      if (i >= 0) client.mapping[i] = row; else client.mapping.push(row);
      lines.push(r.label + ' → ' + r.name + (r.create ? ' (to create)' : ''));
    }
    if (!lines.length) return 0;
    client.history = (client.history || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: how + ': ' + lines.join('; ') }]).slice(-500);
    S.Clients.upsert(client);
    mapRows = JSON.parse(JSON.stringify(client.mapping)); mapDirty = false;
    return lines.length;
  }
  function drawOne(extra) {
    const out = $('#oneOut'); if (!out) return;
    if (!oneRows.length) { out.innerHTML = extra || ''; return; }
    const n = s => oneRows.filter(r => r.state === s).length;
    const ask = oneRows.filter(r => r.state === 'similar' && !r.choice).length;
    const order = { blocked: 0, similar: 1, create: 2, exists: 3 };
    const rows = oneRows.map((r, i) => ({ r, i })).sort((a, b) => order[a.r.state] - order[b.r.state] || a.r.type.localeCompare(b.r.type) || a.r.label.localeCompare(b.r.label));
    const grp = r => r.parent || (r.group && r.group.parent) || '';
    out.innerHTML = (extra || '') +
      '<div class="one-sum"><span class="one-chip one-exists">✔ ' + n('exists') + ' already in Tally</span><span class="one-chip one-similar">⚠ ' + n('similar') + ' similar / possible duplicate' + (ask ? ' (' + ask + ' need your choice)' : '') + '</span><span class="one-chip one-create">➕ ' + n('create') + ' to create</span>' + (n('blocked') ? '<span class="one-chip one-blocked">✖ ' + n('blocked') + ' held back</span>' : '') + '</div>' +
      '<div class="table-wrap"><table class="tbl small" id="oneTable"><thead><tr><th>Needed for</th><th class="r">Bills</th><th>Tally ledger</th><th>Group</th><th>Status</th></tr></thead><tbody>' +
      rows.map(({ r, i }) => {
        let cell;
        if (r.state === 'similar') {
          const opts = (r.options || []).map(o => '<option value="use:' + esc(o.name) + '"' + (r.choice === 'use' && r.name === o.name ? ' selected' : '') + '>Use existing: ' + esc(o.name) + ' (' + esc(o.parent || '') + (o.gstin ? ', ' + esc(o.gstin) : '') + ')</option>').join('');
          cell = '<select data-onepick="' + i + '" class="match-sel">' + (r.choice ? '' : '<option value="">– please choose –</option>') + opts +
            '<option value="new"' + (r.choice === 'new' ? ' selected' : '') + '>➕ Create a NEW ledger "' + esc(r.newName) + '"</option></select>';
        } else cell = r.state === 'blocked' ? '<span class="muted">—</span>' : '<b>' + esc(r.name) + '</b>';
        const st = r.state === 'exists' ? '<span class="led-ok">✔ Already in Tally</span> <span class="muted">– ' + esc(r.why) + '</span>'
          : r.state === 'create' ? '<span class="led-new">➕ Will be created</span> <span class="muted">– ' + esc(r.why) + '</span>'
            : r.state === 'blocked' ? '<span class="bad-t">✖ Not created: ' + esc(r.why) + '</span>' : '<span class="led-ask">⚠ ' + esc(r.why) + '</span>';
        return '<tr class="one-' + r.state + '"><td>' + esc(r.label) + '<div class="muted small">' + esc(r.examples.slice(0, 3).join(', ')) + '</div></td><td class="r">' + r.count + '</td><td>' + cell + '</td><td>' + esc(grp(r)) + (r.type === 'party' && r.state !== 'exists' && (r.gstin || r.stateName) ? '<div class="muted">' + (r.gstin ? 'GSTIN ' + esc(r.gstin) + ', ' : 'Unregistered, ') + esc(r.stateName || '') + '</div>' : '') + '</td><td>' + st + '</td></tr>';
      }).join('') + '</tbody></table></div>';
  }
  if ($('#oneOut')) $('#oneOut').addEventListener('change', e => {
    const s = e.target.closest('[data-onepick]'); if (!s) return;
    const r = oneRows[+s.dataset.onepick], v = s.value;
    if (!v) { r.choice = ''; return; }
    if (v === 'new') { r.choice = 'new'; r.name = r.newName; }
    else { r.choice = 'use'; r.name = v.slice(4); const o = (r.options || []).find(x => x.name === r.name); r.parent = o ? o.parent : ''; }
    // remember the choice at once, so the next click goes straight on
    saveOneMapping([Object.assign({}, r, { create: r.choice === 'new' })], 'Tally ledger chosen (one-click ledgers)');
    renderMap();
    toast(r.choice === 'new' ? 'Noted: a new ledger "' + r.name + '" will be created when you click the button again.' : 'Noted: "' + r.name + '" will be used. Nothing new is created for it.');
  });
  async function oneClick() {
    if (!client) return toast('Please choose a client first.', true);
    const btn = $('#btnOneClick');
    if (!client.tallyCompany) {
      drawOne('<div class="msg warn">First tell the tool which TallyPrime company belongs to this client: <b>Client Setup → client details → Tally company → Test connection</b>, pick the company and click Save. Then click this button again. <button class="btn small" data-easy="setup">Go to Client Setup</button></div>');
      oneRows = []; return;
    }
    btn.disabled = true; const old = btn.textContent;
    try {
      btn.textContent = 'Reading the ledgers from TallyPrime…';
      let { st, company, port } = await readTallyNow();
      oneRows = planLedgers(st); oneCid = client.id;
      if (!oneRows.length) { drawOne('<div class="msg">No invoices need Tally ledgers yet. Upload and review invoices first.</div>'); return; }
      // existing ledgers are remembered (no separate "Save matches") – only after your OK
      const keep = () => saveOneMapping(oneRows.filter(r => r.state === 'exists' || (r.state === 'similar' && r.choice === 'use')).filter(r => r.type === 'ledger' || r.why !== 'same GSTIN in Tally'), 'Tally ledgers matched (one-click ledgers)');
      const todo = oneRows.filter(r => r.state === 'create' || (r.state === 'similar' && r.choice === 'new'));
      const ask = oneRows.filter(r => r.state === 'similar' && !r.choice);
      drawOne();
      if (!todo.length) {
        keep();
        drawOne('<div class="msg ' + (ask.length ? 'warn' : 'good') + '">' + (ask.length ? '<b>' + ask.length + '</b> highlighted row(s) look like ledgers you already have. Choose "Use existing" or "Create a NEW ledger" in each, then click the button again. ' : '✔ Every ledger your invoices need is already in Tally and has been matched. ') + 'Nothing was created.</div>');
        return;
      }
      const list = todo.slice(0, 15).map(r => '• ' + r.name + '  →  ' + (r.group.parent || '') + (r.gstin ? ' (GSTIN ' + r.gstin + ')' : '')).join('\n') + (todo.length > 15 ? '\n… and ' + (todo.length - 15) + ' more' : '');
      const okGo = await UI.confirm1('Create ' + todo.length + ' new ledger(s) in TallyPrime, company "' + company + '"?\n\n' + list +
        '\n\nAlready in Tally (used, not created again): ' + oneRows.filter(r => r.state === 'exists' || (r.state === 'similar' && r.choice === 'use')).length + '.' +
        (ask.length ? '\nHighlighted as possible duplicates (NOT created now, waiting for your choice): ' + ask.length + '.' : '') +
        (oneRows.some(r => r.state === 'blocked') ? '\nHeld back because the bill has an invalid GSTIN: ' + oneRows.filter(r => r.state === 'blocked').length + '.' : ''), 'Create ' + todo.length + ' ledger(s)');
      if (!okGo) { drawOne('<div class="msg">Nothing was created. The highlighted list below shows what would be created.</div>'); return; }
      keep();
      btn.textContent = 'Creating ' + todo.length + ' ledger(s) in TallyPrime…';
      const masters = todo.map(r => r.type === 'party'
        ? { name: r.name, parent: r.group.parent, gstin: r.gstin || '', state: r.stateName || '' }
        : Object.assign({ kind: 'ledger', name: r.name }, r.group));
      let res;
      try { res = window.Tally.importResult(await S.tallyRequest(window.Tally.mastersXml2(masters, company), port)); }
      catch (e) { throw new Error('The ledgers could not be sent to TallyPrime: ' + e.message); }
      btn.textContent = 'Checking the result in TallyPrime…';
      ({ st } = await readTallyNow());
      const made = todo.filter(r => findLedger(st, r.name)), failed = todo.filter(r => !findLedger(st, r.name));
      saveOneMapping(made.map(r => Object.assign({}, r, { create: false })), 'Ledgers created in Tally (one-click ledgers)');
      S.log('One-click ledgers: ' + made.length + ' created in Tally' + (failed.length ? ', ' + failed.length + ' failed' : ''));
      oneRows = planLedgers(st);
      drawOne('<div class="msg ' + (failed.length ? 'bad' : 'good') + '">' + (made.length ? '✔ <b>' + made.length + '</b> ledger(s) created in TallyPrime and matched. ' : '') +
        (failed.length ? '<b>' + failed.length + '</b> could not be created: ' + esc(failed.map(r => r.name).join(', ')) + (res.messages.length ? '. TallyPrime says: ' + esc(res.messages.join(' ')) : '') + '. ' : '') +
        (ask.length ? ask.length + ' highlighted row(s) still need your choice. ' : '') + '</div>');
      toast(made.length + ' ledger(s) created in TallyPrime.' + (failed.length ? ' ' + failed.length + ' failed – see the page.' : ''));
      renderMap();
    } catch (e) {
      console.error(e);
      drawOne('<div class="msg bad">' + esc(e.message) + '<br><span class="small">Check that TallyPrime is open on this PC with the company loaded, and that Connectivity (port ' + esc(tlPort()) + ') is on.</span></div>');
      toast('Could not finish: see the message on the page.', true);
    } finally {
      btn.disabled = false; btn.textContent = old;
      try { renderTally(); } catch (e) { console.error(e); }
    }
  }
  if ($('#btnOneClick')) $('#btnOneClick').addEventListener('click', oneClick);
  if ($('#oneOut')) $('#oneOut').addEventListener('click', e => { const b = e.target.closest('[data-easy="setup"]'); if (b) { show('setup'); const c = $('#tallyLedCard'); if (c) c.scrollIntoView({ block: 'start' }); } });
  // ---- the 4 steps at the top of the Tally Export page
  function renderEasy() {
    const box = $('#easySteps'); if (!box || !client) return;
    if (oneCid && oneCid !== client.id) { oneRows = []; oneCid = null; drawOne(); }   // Phase 32: another client
    const st = tlStore();
    const co = client.tallyCompany || '';
    const s1 = !!(co && st);
    const choose = matchRows.filter(r => r.state === 'choose').length, unsaved = matchRows.filter(r => r.state === 'suggest' || r.state === 'changed').length;
    const s2 = !!(s1 && matchRows.length && !choose && !unsaved);
    const live = invoices.filter(i => !i.np && !i.exported && !i.noTally && (i.kind === 'Sale' || i.kind === 'Purchase'));
    const fin = live.filter(i => window.Tally.isFinal(i)).length;
    const ready = live.filter(i => !window.Tally.isFinal(i) && !window.Tally.finalBlockers(i, { imgMissing: imgMiss }).length).length;
    const notRev = live.length - fin - ready;
    const step = (ok, title, text, btn) => '<li class="' + (ok ? 'done' : 'todo') + '"><span class="st-ico">' + (ok ? '✔' : '•') + '</span><div><b>' + title + '</b><div class="small">' + text + '</div>' + (btn ? '<div class="btn-row">' + btn + '</div>' : '') + '</div></li>';
    box.innerHTML =
      step(s1, '1. Connect this client to Tally', !co ? 'The Tally company name is not set (Client Setup → client details → Test connection).' : !st ? 'Company "' + esc(co) + '". The ledger list has not been brought in from Tally yet.' : 'Company "' + esc(co) + '". Ledger list from Tally: ' + st.ledgers.length + ' ledgers (taken on ' + esc(dtShow(st.at)) + ').',
        '<button class="btn small" data-easy="setup">' + (st ? 'Refresh ledgers from Tally…' : 'Go to Client Setup → Tally') + '</button>') +
      step(s2, '2. Match my Tally ledgers', !st ? 'Needs step 1.' : !matchRows.length ? 'No invoices yet.' : choose ? choose + ' ledger(s) still need your choice.' : unsaved ? unsaved + ' suggestion(s) to save.' : 'All ' + matchRows.length + ' ledgers are matched.',
        '<button class="btn small primary" data-easy="one">⚡ Check &amp; create missing ledgers (one click)</button>' + (st && matchRows.length && (choose || unsaved) ? ' <button class="btn small" data-easy="match">or match one by one</button>' : '')) +
      step(fin > 0 && !ready, '3. Finalise the reviewed invoices', fin + ' finalised and ready to send' + (ready ? '; ' + ready + ' reviewed invoice(s) can be finalised now' : '') + (notRev > 0 ? '; ' + notRev + ' still need review (Invoices page)' : '') + '.',
        ready ? '<button class="btn small primary" data-easy="final">Finalise ' + ready + ' reviewed invoice(s)</button>' : '') +
      step(false, '4. Send to Tally', 'Open the company "' + esc(co || '…') + '" in TallyPrime on this PC, then click. The tool checks everything, shows what will be sent and asks before sending. Invoices with a problem are left out and listed below with the reason.',
        '<button class="btn small primary" data-easy="send"' + (fin ? '' : ' disabled') + '>⇪ Send ' + fin + ' invoice(s) to Tally</button> <button class="btn small" data-easy="xml"' + (fin ? '' : ' disabled') + '>or save a Tally XML file</button>');
  }
  if ($('#easySteps')) $('#easySteps').addEventListener('click', e => {
    const b = e.target.closest('[data-easy]'); if (!b) return;
    const a = b.dataset.easy;
    if (a === 'setup') { show('setup'); const c = $('#tallyLedCard'); if (c) c.scrollIntoView({ block: 'start' }); }
    else if (a === 'match') $('#matchCard').scrollIntoView({ block: 'start' });
    else if (a === 'one') { $('#oneCard').scrollIntoView({ block: 'start' }); oneClick(); }
    else if (a === 'final') $('#btnFinaliseAll').click();
    else if (a === 'send') { $('#finalCard').scrollIntoView({ block: 'start' }); $('#btnXSend').click(); }
    else if (a === 'xml') { $('#finalCard').scrollIntoView({ block: 'start' }); $('#btnXXml').click(); }
  });
  $('#btnTlRemove').addEventListener('click', async () => {
    if (!client || !tlStore()) return;
    if (!(await UI.confirm1('Remove the imported Tally ledger list of ' + client.name + ' from this tool? Nothing in TallyPrime is changed, your ledger mapping is kept, and you can import the list again at any time.'))) return;
    await S.Tally.remove(client.id);
    client.history = (client.history || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Imported Tally ledger list removed' }]).slice(-500);
    S.Clients.upsert(client); renderTl(); renderMap(); toast('Imported Tally ledger list removed.');
  });

  // ---- party ledger on the review screen: existing Tally ledger, or a new one
  function ledgerBoxHtml(d) {
    if (!client || (d.kind !== 'Sale' && d.kind !== 'Purchase')) return '';
    const pk = window.Tally.partyKey(d);
    if (pk.key === 'B2C') return '';
    const st = tlStore();
    const mapped = window.Tally.mapIndex(client.mapping)['Party|' + String(pk.key).toUpperCase()];
    const desc = l => esc(l.name) + ' <span class="muted">(' + esc(l.parent) + ')</span>';
    let line = '', cands = [], sure = !!mapped;
    if (!st) line = mapped ? 'Tally ledger (from your ledger mapping): <b>' + esc(mapped) + '</b>. <span class="muted">Import the Tally ledger list (Client Setup) so the tool can check that it exists in Tally.</span>'
      : '<span class="muted">No Tally ledger list imported for this client yet (Client Setup &gt; Tally ledgers), so the tool cannot check whether this party already has a ledger.</span>';
    else if (mapped) {
      const l = findLedger(st, mapped);
      line = l ? '<span class="led-ok">✔ Existing ledger:</span> <b>' + desc(l) + '</b> <span class="muted small">– your saved choice</span>' : '<span class="led-new">➕ New ledger will be created:</span> <b>' + esc(mapped) + '</b> <span class="muted small">– your saved choice; not in the Tally list</span>';
    } else {
      const m = LG.matchParty(pk, st, d.kind === 'Sale' ? 'Sundry Debtors' : 'Sundry Creditors');
      cands = m.candidates;
      if (m.how === 'gstin') sure = true;
      if (m.how === 'gstin') line = '<span class="led-ok">✔ Existing ledger:</span> <b>' + desc(m.ledger) + '</b> <span class="muted small">– same GSTIN</span>';
      else if (m.how === 'choose') line = '<span class="led-ask">❓ Please choose the Tally ledger:</span> ' + esc(m.why) + '. Nothing will be created until you choose.';
      else line = '<span class="led-new">➕ New ledger will be created:</span> <b>' + esc(pk.name || pk.key) + '</b> <span class="muted small">– no ledger with this GSTIN or a similar name in Tally</span>';
    }
    const opts = cands.map(l => '<option value="' + esc(l.name) + '">' + esc(l.name + ' (' + l.parent + (l.gstin ? ', ' + l.gstin : '') + ')') + '</option>').join('');
    return '<div class="ledger-box" data-key="' + esc(pk.key) + '"><b>Tally party ledger</b> (' + esc(pk.gstin ? 'GSTIN ' + pk.gstin : 'party "' + pk.name + '"') + '): ' + line +
      (sure ? '<details class="led-more"><summary>Change ledger</summary>' : '') +
      '<div class="led-row">' + (opts ? '<select id="ledSel"><option value="">– choose a possible match –</option>' + opts + '</select>' : '') +
      '<input id="ledOther" list="tallyLedgerList" placeholder="' + (st ? 'or pick / type any Tally ledger' : 'Tally ledger name') + '" style="min-width:220px">' +
      '<button type="button" class="btn small" id="ledSave">Remember this ledger</button>' +
      (!sure ? ' <button type="button" class="btn small" id="ledNew" title="Use the party name as a NEW ledger in Tally">Create new: "' + esc((pk.name || pk.key).slice(0, 40)) + '"</button>' : '') + '</div>' + (sure ? '</details>' : '') + '</div>';
  }
  function refreshLedgerBox(force) {
    const lb = $('#ledgerBox'); if (!lb || !rv.draft) return;
    const pk = (rv.draft.kind === 'Sale' || rv.draft.kind === 'Purchase') ? window.Tally.partyKey(rv.draft).key : '';
    if (!force && lb.dataset.key === pk) return;
    lb.dataset.key = pk; lb.innerHTML = ledgerBoxHtml(rv.draft);
  }
  function rememberLedger(name) {
    const d = rv.draft; name = String(name || '').trim();
    if (!name) return toast('Choose a ledger from the list, or type a ledger name.', true);
    const pk = window.Tally.partyKey(d), key = String(pk.key).toUpperCase();
    client.mapping = (client.mapping || []).filter(r => !(r.category === 'Party' && String(r.key || '').trim().toUpperCase() === key));
    client.mapping.push({ category: 'Party', key: pk.gstin ? key : pk.key.trim().toUpperCase(), ledger: name });
    const exists = tlNames.has(name.toUpperCase());
    client.history = (client.history || []).concat([{ at: nowIso(), by: reviewerName(), action: 'Party ledger chosen: ' + (pk.gstin || pk.name) + ' → "' + name + '"' + (tlNames.size ? (exists ? ' (existing Tally ledger)' : ' (NEW ledger)') : '') }]).slice(-500);
    S.Clients.upsert(client);
    if (!mapDirty) { mapRows = JSON.parse(JSON.stringify(client.mapping)); renderMap(); }
    refreshLedgerBox(true);
    toast('Remembered: ' + (pk.name || pk.key) + ' → "' + name + '"' + (tlNames.size && !exists ? ' (a NEW ledger will be created in Tally)' : '') + '. Future invoices of this party will use it.');
  }
  $('#dFields').addEventListener('click', e => {
    if (e.target.id === 'ledSave') { e.preventDefault(); rememberLedger(($('#ledOther') && $('#ledOther').value.trim()) || ($('#ledSel') && $('#ledSel').value)); }
    else if (e.target.id === 'ledNew') { e.preventDefault(); const pk = window.Tally.partyKey(rv.draft); rememberLedger(pk.name || pk.key); }
  });
  $('#btnMapTemplate').addEventListener('click', () => E.downloadMappingTemplate(mapRows, client));
  $('#btnMapUpload').addEventListener('click', () => { if (!client) return toast('Please save the client details first.', true); $('#fileMapUpload').click(); });
  $('#fileMapUpload').addEventListener('change', async e => {
    const file = e.target.files[0]; e.target.value = '';
    if (!file) return;
    try {
      const { rows, problems } = await E.readMappingFile(file);
      let added = 0, changed = 0;
      for (const r of rows) {
        const i = mapRows.findIndex(x => x.category === r.category && String(x.key) === String(r.key));
        if (i >= 0) { if (mapRows[i].ledger !== r.ledger) { mapRows[i].ledger = r.ledger; changed++; } } else { mapRows.push(r); added++; }
      }
      renderMap();
      setMapDirty();
      $('#mapMsg').innerHTML = '<div class="msg ' + (problems.length ? 'warn' : 'good') + '">' + added + ' row(s) added and ' + changed + ' updated from the Excel file. Click <b>Save mapping</b> to keep them.' +
        (problems.length ? '<ul>' + problems.map(p => '<li>' + esc(p) + '</li>').join('') + '</ul>' : '') + '</div>';
    } catch (err) { $('#mapMsg').innerHTML = '<div class="msg bad">This Excel file could not be read. Please use the mapping template (click "Download mapping as Excel").</div>'; }
  });

  // ------------------------------------------------------------ upload
  const dz = $('#dropzone');
  $('#btnPick').addEventListener('click', e => { e.stopPropagation(); $('#filePick').click(); });
  $('#filePick').addEventListener('change', e => { addFiles(Array.from(e.target.files)); e.target.value = ''; });
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('over'); }));
  dz.addEventListener('drop', e => addFiles(Array.from(e.dataTransfer.files)));
  // stop the browser opening a file dropped outside the box
  window.addEventListener('dragover', e => e.preventDefault());
  window.addEventListener('drop', e => e.preventDefault());

  $('#btnCheckOcr').addEventListener('click', async () => {
    const b = $('#btnCheckOcr'); b.disabled = true; b.textContent = 'Checking OCR…';
    let r;
    try { r = await X.checkOcr(); } catch (e) { r = { ok: false, items: [{ ok: false, text: e.message }] }; }
    b.disabled = false; b.textContent = 'Check OCR Setup';
    S.log('OCR setup checked: ' + (r.ok ? 'working' : 'problem found'));
    await UI.dialog(r.ok ? 'OCR is working offline' : 'OCR has a problem', r.items.map(i => (i.ok ? '✓ ' : '✖ ') + i.text).join('\n') +
      (r.ok ? '\n\nScanned PDFs and photos are read on this PC only. Nothing is sent to the internet.' : '\n\nClose the tool and open it again with "Start Tool.bat". If the problem stays, the files in the "libs" folder may be damaged: copy the tool again from the Phase zip.'),
      [{ label: 'OK', value: true, cls: 'primary', cancel: true }]);
  });
  // ------------------------------------------------------------ Phase 31: invoices from Excel
  const XI = window.ExcelInv;
  let xlRead = null;   // the last sheet read, waiting for "Import"
  const xlSave = (kind) => {
    const wb = XI.template(kind, client);
    XLSX.writeFile(wb, (kind === 'Sale' ? 'Sales' : 'Purchase') + ' Invoices Template' + (client ? ' - ' + String(client.name || '').replace(/[\\\/:*?"<>|]+/g, ' ').slice(0, 40) : '') + '.xlsx');
  };
  if ($('#btnXlSalesTpl')) {
    $('#btnXlSalesTpl').addEventListener('click', () => xlSave('Sale'));
    $('#btnXlPurTpl').addEventListener('click', () => xlSave('Purchase'));
    $('#btnXlUpload').addEventListener('click', () => { if (!client) { toast('Please choose a client first.', true); return show('setup'); } $('#fileXl').value = ''; $('#fileXl').click(); });
    $('#fileXl').addEventListener('change', async e => {
      const file = e.target.files[0]; if (!file) return;
      try {
        const wb = XLSX.read(await file.arrayBuffer(), { type: 'array', cellDates: true });
        // the sheet tells whether it holds sales or purchases; else the choice on the page is used
        let kind = $('#xlKind').value;
        const names = wb.SheetNames.join(' ');
        const firstRows = wb.SheetNames.map(n => (XLSX.utils.sheet_to_json(wb.Sheets[n], { header: 1, defval: '' })[0] || []).join(' ')).join(' ');
        if (/purchase/i.test(names) || /supplier name/i.test(firstRows)) kind = 'Purchase';
        else if (/sales?\b/i.test(names) || /customer name/i.test(firstRows)) kind = 'Sale';
        $('#xlKind').value = kind;
        const r = XI.read(wb, kind, client);
        if (!r.sheets.length) { xlRead = null; $('#xlPreview').innerHTML = '<div class="msg bad">No sheet with the columns "Invoice No" and "Taxable Value" was found. Please use the template.</div>'; return; }
        const key = i => [i.kind, String(i.f.invoiceNo).toUpperCase(), i.f.invoiceDate, String((i.kind === 'Sale' ? i.f.recipientGstin || i.f.recipientName : i.f.supplierGstin || i.f.supplierName) || '').toUpperCase()].join('|');
        const have = new Set(invoices.map(key));
        r.invoices.forEach(i => { i.dup = have.has(key(i)); });
        xlRead = { file: file.name, kind, r };
        drawXl();
      } catch (err) { console.error(err); xlRead = null; $('#xlPreview').innerHTML = '<div class="msg bad">This file could not be read as Excel: ' + esc(err.message) + '</div>'; }
    });
    $('#xlPreview').addEventListener('click', e => {
      if (e.target.id === 'btnXlImport') xlImport();
      if (e.target.id === 'btnXlCancel') { xlRead = null; $('#xlPreview').innerHTML = ''; }
    });
  }
  function drawXl() {
    const { r, kind, file } = xlRead;
    const neu = r.invoices.filter(i => !i.dup), errs = r.errors.filter(x => !x.skip), skipped = r.errors.filter(x => x.skip);
    const party = i => kind === 'Sale' ? [i.f.recipientName, i.f.recipientGstin] : [i.f.supplierName, i.f.supplierGstin];
    $('#xlPreview').innerHTML =
      '<div class="msg ' + (errs.length ? 'warn' : 'good') + '"><b>' + esc(file) + '</b> (' + (kind === 'Sale' ? 'sales' : 'purchases') + '): <b>' + neu.length + '</b> invoice(s) ready to add' +
      (r.invoices.length - neu.length ? ', ' + (r.invoices.length - neu.length) + ' already in the tool (left out)' : '') + (errs.length ? ', <b>' + errs.length + '</b> row(s) with a mistake (left out – correct them in Excel and upload again)' : '') +
      (skipped.length ? ', ' + skipped.length + ' example row(s) left out' : '') + '.</div>' +
      (errs.length ? '<ul class="small bad-t">' + errs.slice(0, 30).map(x => '<li>Sheet "' + esc(x.sheet) + '", row ' + x.row + ': ' + esc(x.msg) + '</li>').join('') + '</ul>' : '') +
      '<div class="table-wrap"><table class="tbl small"><thead><tr><th>Type</th><th>Invoice No</th><th>Date</th><th>' + (kind === 'Sale' ? 'Customer' : 'Supplier') + '</th><th>GSTIN</th><th class="r">Taxable</th><th class="r">GST</th><th class="r">Total</th><th>Excel rows</th><th></th></tr></thead><tbody>' +
      r.invoices.map(i => { const [n, g] = party(i); return '<tr' + (i.dup ? ' class="muted"' : '') + '><td>' + esc(i.docType) + '</td><td>' + esc(i.f.invoiceNo) + '</td><td>' + esc(G.showDate(i.f.invoiceDate)) + '</td><td>' + esc(n) + '</td><td class="mono">' + esc(g || 'B2C') + '</td>' +
        '<td class="r">' + G.inr(i.f.taxable + (i.f.nonGst || 0)) + '</td><td class="r">' + G.inr(i.f.cgst + i.f.sgst + i.f.igst + i.f.cess) + '</td><td class="r">' + G.inr(i.f.total) + '</td><td class="small">' + esc(i.sheet) + ' ' + i.rows.join(', ') + '</td><td class="small">' + (i.dup ? 'already in the tool' : i.notes.length ? '<span title="' + esc(i.notes.join(' ')) + '">ⓘ worked out</span>' : '') + '</td></tr>'; }).join('') +
      '</tbody></table></div>' +
      '<div class="btn-row"><button class="btn primary" id="btnXlImport"' + (neu.length ? '' : ' disabled') + '>Add ' + neu.length + ' invoice(s) to ' + esc(client.name) + '</button> <button class="btn" id="btnXlCancel">Cancel</button></div>' +
      '<p class="muted small">The invoices are then checked like uploaded bills (GSTIN, rates, totals…). Open them on the Invoices page, verify, finalise and send to Tally as usual.</p>';
  }
  async function xlImport() {
    if (!xlRead || !client) return;
    const by = S.Settings.get().reviewerName || '', at = nowIso();
    const add = xlRead.r.invoices.filter(i => !i.dup);
    const FIELDS = ['invoiceNo', 'invoiceDate', 'supplierName', 'supplierGstin', 'recipientName', 'recipientGstin', 'posCode', 'hsn', 'taxable', 'cgst', 'sgst', 'igst', 'cess', 'roundOff', 'total'];
    const made = [];
    for (const x of add) {
      const conf = {}, src = {};
      FIELDS.forEach(k => { conf[k] = 'High'; src[k] = 'Excel'; });
      const inv = {
        id: S.uid(), clientId: client.id, fileName: xlRead.file + ' · ' + x.sheet + ' row ' + x.rows.join(', '), fileSize: 0, fileType: '', isPdf: false, createdAt: at,
        method: 'Excel upload', pages: 0, ocrConf: null, qr: null, docType: x.docType, kind: x.kind, kindSource: 'user', f: x.f, conf, src, items: [], rates: x.rates,
        notes: x.notes, status: '', rawText: '', userFields: [], reviewed: null, templateId: null, templateName: '', templateUsed: [], confPct: 100, amountWords: null,
        source: 'Excel', pageTypes: [], where: {}, viewRot: 0, handwritten: false, hwReason: '', hwSource: '',
        fromExcel: { file: xlRead.file, sheet: x.sheet, rows: x.rows, cells: x.cells, at, by },
        audit: [{ at, by, action: 'Entered from the Excel file "' + xlRead.file + '", sheet "' + x.sheet + '", row(s) ' + x.rows.join(', ') + '.' + (x.notes.length ? ' ' + x.notes.join(' ') : '') }]
      };
      if (x.itcEligible) { inv.itcEligible = x.itcEligible; inv.itcSource = 'user'; }
      try { applyDefaultsOnUpload(inv, client); } catch (e) { console.error(e); }
      made.push(inv);
    }
    invoices.push(...made);
    await revalidate();
    for (const inv of made) await S.Invoices.put(inv);
    client.history = (client.history || []).concat([{ at, by, action: made.length + ' invoice(s) added from the Excel file "' + xlRead.file + '"' }]).slice(-500);
    S.Clients.upsert(client);
    S.log('Excel invoices imported: ' + made.length);
    const errs = made.filter(i => (i.problems || []).some(p => p.level === 'error')).length;
    $('#xlPreview').innerHTML = '<div class="msg good">' + made.length + ' invoice(s) added' + (errs ? ', ' + errs + ' with errors to look at' : '') + '. <button class="btn small primary" data-goto="invoices">See the invoices →</button></div>';
    xlRead = null;
    updateChip(); renderInvoices();
    toast(made.length + ' invoice(s) added from Excel.');
  }
  /** Review screen: an invoice entered from Excel has no picture – show its Excel row(s) instead. */
  function excelPreview(inv) {
    const x = inv.fromExcel, cells = x.cells || [];
    const heads = [...new Set(cells.flatMap(c => Object.keys(c)))];
    $('#dPreview').innerHTML = '<div class="xl-prev"><p><b>Entered from Excel</b> – there is no invoice picture.</p><p class="small">File "' + esc(x.file) + '", sheet "' + esc(x.sheet) + '", row(s) ' + esc(x.rows.join(', ')) + ', added on ' + esc(showDT(x.at)) + (x.by ? ' by ' + esc(x.by) : '') + '.</p>' +
      '<table class="tbl small"><tbody>' + heads.map(h => '<tr><th>' + esc(h) + '</th>' + cells.map(c => '<td>' + esc(c[h] === undefined ? '' : c[h]) + '</td>').join('') + '</tr>').join('') + '</tbody></table>' +
      '<p class="small">Compare these values with the bill if you have it. Corrections made here are recorded in the history.</p></div>';
  }
  const queue = []; let running = false, qDone = 0, qTotal = 0;
  function addFiles(files) {
    if (!client) { toast('Please choose a client first.', true); return show('setup'); }
    for (const f of files) {
      const item = { file: f, id: S.uid(), state: 'waiting', step: 'Waiting', frac: 0 };
      const same = invoices.concat(npList).find(i => i.fileName === f.name && i.fileSize === f.size);
      if (same) { item.state = 'skipped'; item.step = 'Not added: this file is already uploaded as "' + same.fileName + '"' + (same.np ? ' (Not Processed: use "Try again" on the Invoices page).' : '.'); }
      else if (queue.some(q => q.file.name === f.name && q.file.size === f.size && q.state !== 'skipped')) { item.state = 'skipped'; item.step = 'Not added: this file is already in the list.'; }
      else item.preNp = preCheck(f);
      queue.push(item);
      if (item.state === 'waiting') qTotal++;
    }
    renderQueue();
    if (!running) runQueue();
  }
  function renderQueue() {
    $('#queue').innerHTML = queue.map(q => {
      const pill = q.state === 'done' ? '<span class="pill ' + (q.status === 'OK' ? 'ok' : q.status === 'Error' || q.status === 'Not Processed' ? 'err' : 'warn') + '">' + esc(q.status) + '</span>'
        : q.state === 'failed' ? '<span class="pill err">Could not read</span>'
          : q.state === 'skipped' ? '<span class="pill info">Skipped</span>'
            : q.state === 'working' ? '<span class="pill info">Reading…</span>' : '<span class="pill info">Waiting</span>';
      return '<div class="q-item" id="q-' + q.id + '"><div class="name" title="' + esc(q.file.name) + '">' + esc(q.file.name) + '</div>' +
        '<div><div class="bar"><div class="fill" style="width:' + Math.round((q.state === 'done' || q.state === 'failed' ? 1 : q.frac) * 100) + '%"></div></div><div class="step">' + esc(q.step) + '</div></div>' +
        '<div class="r">' + pill + '</div></div>';
    }).join('');
    const pct = qTotal ? Math.round(qDone / qTotal * 100) : 0;
    $('#overall').hidden = !qTotal;
    const notMineN = queue.filter(x => x.state === 'done' && /^⚠ NOT THIS CLIENT/.test(x.step || '')).length;
    $('#overallText').textContent = running ? 'Reading file ' + Math.min(qDone + 1, qTotal) + ' of ' + qTotal + '…' : 'Finished: ' + qDone + ' of ' + qTotal + ' file(s) processed.' + (notMineN ? ' ⚠ ' + notMineN + ' file(s) do not belong to this client – check them.' : '');
    $('#overallFill').style.width = pct + '%';
    $('#afterUpload').hidden = running || !qDone;
  }
  function updateQ(q) {
    const el = document.getElementById('q-' + q.id);
    if (!el) return renderQueue();
    el.querySelector('.fill').style.width = Math.round(q.frac * 100) + '%';
    el.querySelector('.step').textContent = q.step;
  }
  function partyMap() {
    const m = {};
    for (const r of (client && client.mapping) || []) if (r.category === 'Party' && r.key) m[r.key] = r.ledger;
    // Phase 21: names already on earlier invoices of the same GSTIN (newest first), used only when a name cannot be read
    const names = {};
    const own = client && client.gstin;
    for (const i of (invoices || []).slice().sort((x, y) => String(y.created || '').localeCompare(String(x.created || '')))) {
      const f = i.f || {};
      if (f.supplierGstin && f.supplierGstin !== own && f.supplierName && !names[f.supplierGstin]) names[f.supplierGstin] = f.supplierName;
      if (f.recipientGstin && f.recipientGstin !== own && f.recipientName && !names[f.recipientGstin]) names[f.recipientGstin] = f.recipientName;
    }
    Object.defineProperty(m, '__names', { value: names, enumerable: false });
    const led = {};
    const st = tlStore();
    for (const l of (st && st.ledgers) || []) if (l.gstin && l.gstin !== own && !led[l.gstin]) led[l.gstin] = l.name;
    Object.defineProperty(m, '__ledgerNames', { value: led, enumerable: false });
    // Phase 22: MSME registration of a supplier from its earlier invoices (newest first)
    const msme = {};
    for (const i of (invoices || []).slice().sort((x, y) => String(y.created || '').localeCompare(String(x.created || '')))) {
      const f = i.f || {};
      if (i.kind === 'Purchase' && f.supplierGstin && f.msmeUdyam && !msme[f.supplierGstin]) msme[f.supplierGstin] = { udyam: f.msmeUdyam, cat: f.msmeCategory || '', act: f.msmeActivity || '' };
    }
    Object.defineProperty(m, '__msme', { value: msme, enumerable: false });
    return m;
  }
  async function runQueue() {
    running = true; renderQueue();
    const cl = client;
    let q;
    while ((q = queue.find(x => x.state === 'waiting'))) {
      q.state = 'working'; q.step = 'Starting'; renderQueue();
      try {
        const res = await processFile(q.id, q.file, cl, (step, frac) => { q.step = step; q.frac = frac; updateQ(q); }, { storeFile: true, preNp: q.preNp });
        q.state = 'done';
        if (res.np) { q.status = 'Not Processed'; q.step = 'NOT PROCESSED: ' + npText(res.np); qDone++; updateChip(); renderQueue(); continue; }
        const inv = res.inv;
        q.status = inv.status;
        if (res.parts) {
          const P = res.parts, rank = st => ({ Error: 3, 'Needs Review': 2, OK: 1 }[st] || 2);
          q.status = P.map(i => i.status).sort((a, b) => rank(b) - rank(a))[0];
          const nm = P.filter(i => (i.problems || []).some(x => x.code === 'GST-39')).length;
          q.step = (nm ? '⚠ NOT THIS CLIENT\'S INVOICE (' + nm + ' of ' + P.length + ') – ' : '') + 'This PDF holds ' + P.length + ' invoices: ' + P.length + ' separate entries made – ' +
            P.map(i => (i.f.invoiceNo || 'no number') + ' ' + (i.f.total !== null && i.f.total !== undefined ? '₹' + G.inr(i.f.total) : '') + ' (' + pagesText(i.part) + ')').join(' · ') +
            (res.left.length ? ' · ' + res.left.map(g => pagesText(g)).join(', ') + ': not an invoice, left out' : '');
          qDone++; updateChip(); renderQueue(); continue;
        }
        const errs = (inv.problems || []).filter(x => x.level === 'error').length, warns = (inv.problems || []).filter(x => x.level === 'warning').length;
        const nm = (inv.problems || []).find(x => x.code === 'GST-39');
        q.step = (nm ? '⚠ NOT THIS CLIENT\'S INVOICE – ' : '') + (inv.kind === 'Unclassified' ? (nm ? 'neither sale nor purchase of ' + cl.name : 'Could not tell if sale or purchase') : inv.kind) + ' · ' + (inv.f.invoiceNo || 'no invoice number') + ' · ' + (inv.f.total !== null ? '₹' + G.inr(inv.f.total) : 'no total') + ' · read by ' + inv.method + (errs || warns ? ' · ' + [errs ? errs + ' error(s)' : '', warns ? warns + ' warning(s)' : ''].filter(Boolean).join(', ') : '');
      } catch (err) {
        console.error(err);
        q.state = 'failed'; q.step = 'Could not be saved: ' + (err && err.message ? err.message : 'unknown problem') + '. Please try again.';
      }
      qDone++; updateChip(); renderQueue();
    }
    running = false; renderQueue();
  }

  // ------------------------------------------------------------ "Not Processed" files (Phase 6)
  const MAX_MB = 25;
  /** Problems found before reading: wrong file type or too large. */
  function preCheck(f) {
    if (!/\.(pdf|jpe?g|png)$/i.test(f.name)) return 'type';
    if (f.size > MAX_MB * 1024 * 1024) return 'size';
    if (!f.size) return 'damaged';
    return null;
  }
  /** Plain-language reason and what to do, for a Not Processed record. */
  function npText(r) {
    const n = r.np || {};
    const ext = ((r.fileName || '').match(/\.[^.]+$/) || ['this'])[0].toLowerCase();
    switch (n.code) {
      case 'damaged': return 'This file is damaged and cannot be opened. Ask the client to send it again.';
      case 'password': return 'This PDF is locked with a password. Click "Try again" and type the password (it is used only once and not saved), or ask the client for an unlocked copy.';
      case 'badpassword': return 'The password typed for this PDF was not correct. Click "Try again" to type it again (it is not saved), or ask the client for an unlocked copy.';
      case 'type': return 'This file type (' + ext + ') is not supported. Save it as PDF or JPG and upload it again (use "Replace file").';
      case 'size': return 'This file is larger than ' + MAX_MB + ' MB, the limit. Save a smaller copy (for example a reduced-size PDF, or split it into parts) and use "Replace file".';
      case 'blank': return 'No text or image found on this page.';
      case 'unclear': return 'The image is too unclear to read. Ask for a better scan (at least 300 DPI) or a clearer photo, then use "Replace file".';
      case 'notinvoice': return 'This does not look like an invoice. Remove it or mark it as "Not an invoice".';
      case 'ocr': return 'The reading component (OCR) is not working. Click "Check OCR Setup" on the Upload page. If it is fine, click "Try again"; if not, close the tool and open it again with "Start Tool.bat".';
      case 'marked': return 'Marked as "Not an invoice"' + (n.by ? ' by ' + n.by : '') + ' on ' + showDT(n.at).slice(0, 10) + '. It is kept aside and is never exported.';
      default: return 'This file could not be read' + (n.detail ? ' (' + n.detail + ')' : '') + '. Click "Try again". If it fails again, ask the client for a fresh copy.';
    }
  }
  /** Decide from the reading result whether the file can be treated as an invoice. */
  function npCode(read, p) {
    if (read.blank) return 'blank';
    const text = (read.lines || []).join('\n');
    if (text.replace(/\s/g, '').length < 25 && !read.qr) return read.ocrFailed ? 'ocr' : 'unclear';
    const f = p.f || {};
    const found = f.invoiceNo || (f.total !== null && f.total !== undefined) || f.supplierGstin || f.recipientGstin || read.qr;
    if (found) return null;
    if (read.ocrConf !== null && read.ocrConf !== undefined && read.ocrConf < 45) return 'unclear';
    if (!/invoice|\bbill\b|cash\s*memo|credit\s*note|debit\s*note|voucher|receipt/i.test(text)) return 'notinvoice';
    return null;
  }
  /** Save a file that could not be processed, so it is never silently skipped. */
  async function saveNp(id, file, cl, code, detail, storeFile, prev) {
    const rec = {
      id, clientId: cl.id, fileName: file.name, fileSize: file.size, fileType: file.type || '', isPdf: /\.pdf$/i.test(file.name),
      createdAt: prev ? prev.createdAt : nowIso(), kind: '', status: 'Not Processed',
      f: {}, conf: {}, src: {}, items: [], rates: [], notes: [], problems: [], userFields: [], reviewed: null,
      np: { code, detail: String(detail || '').slice(0, 200), at: nowIso() },
      hasFile: code === 'type' || code === 'size' ? false : storeFile || !!(prev && prev.hasFile), audit: []
    };
    rec.audit = ((prev && prev.audit) || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Not processed: ' + npText(rec) }]);
    if (storeFile && rec.hasFile) await S.Files.put(id, file.name, file.type, file);
    await S.Invoices.put(rec);
    if (client && client.id === cl.id) { npList = npList.filter(x => x.id !== id).concat([rec]); invoices = invoices.filter(x => x.id !== id); }
    return rec;
  }
  /** Read one file and save it as an invoice, or as "Not Processed" with the reason. */
  async function processFile(id, file, cl, onStep, opts) {
    opts = opts || {};
    const prev = opts.prev || null;
    if (opts.preNp) return { np: await saveNp(id, file, cl, opts.preNp, '', opts.storeFile, prev) };
    let read;
    try { read = await X.readFile(file, onStep, { password: opts.password }); }
    catch (err) { console.error(err); return { np: await saveNp(id, file, cl, err.code || 'other', err.message, opts.storeFile, prev) }; }
    onStep('Understanding the invoice', 0.95);
    // Phase 20: one PDF with several invoices -> a separate entry for each invoice
    if (read.pages > 1 && !opts.noSplit) {
      let groups = null;
      try { groups = X.splitPages(read, cl, partyMap()); } catch (e) { console.error(e); groups = null; }
      if (groups) { const r = await processSplit(id, file, cl, read, groups, opts, onStep); if (r) return r; }
    }
    const p = X.parseInvoice(read, cl, partyMap());
    applyOcrFixes(p, cl, read);
    const code = npCode(read, p);
    if (code) return { np: await saveNp(id, file, cl, code, '', opts.storeFile, prev) };
    const inv = makeInv(id, file, cl, read, p, opts, null);
    if (opts.password) inv.locked = true;   // the PDF itself stays locked; the password is not kept
    if (p.templateId) S.Clients.upsert(cl);
    if (opts.storeFile) await S.Files.put(id, file.name, file.type, file);
    if (client && client.id === cl.id) { npList = npList.filter(x => x.id !== id); invoices = invoices.filter(x => x.id !== id); invoices.push(inv); await revalidate(); }
    await S.Invoices.put(inv);
    return { inv };
  }
  /** The saved record of one invoice. part = {k, n, from, to, pages, first} when it is one of several invoices in a PDF. */
  function makeInv(id, file, cl, read, p, opts, part) {
    const prev = opts.prev || null;
    const inv = {
      id, clientId: cl.id, fileName: file.name, fileSize: file.size, fileType: file.type || '',
      isPdf: /\.pdf$/i.test(file.name), createdAt: prev ? prev.createdAt : nowIso(),
      method: read.method, pages: read.pages, ocrConf: read.ocrConf, qr: read.qr,
      docType: p.docType, kind: p.kind, kindSource: 'auto', f: p.f, conf: p.conf, src: p.src, items: p.items, rates: p.rates,
      notes: p.notes, status: p.status, rawText: p.rawText, userFields: [], reviewed: null,
      templateId: p.templateId || null, templateName: p.templateName || '', templateUsed: p.templateUsed || [],
      confPct: p.confPct, amountWords: p.amountWords, source: read.source, pageTypes: read.pageTypes, where: p.where || {}, viewRot: read.rotate || 0,
      handwritten: !!p.hwReason, hwReason: p.hwReason || '', hwSource: p.hwReason ? 'auto' : '',
      audit: ((prev && prev.audit) || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: (prev ? 'Read again after "Not Processed"' : 'Uploaded and read') + ' (' + read.method + ')' +
        (part ? ' – invoice ' + part.k + ' of ' + part.n + ' in this PDF, ' + pagesText(part) : '') }])
    };
    if (part) inv.part = part;
    try { applyDefaultsOnUpload(inv, cl); } catch (e) { console.error(e); }   // Phase 30
    return inv;
  }
  const pagesText = pt => pt.from === pt.to ? 'page ' + pt.from : 'pages ' + pt.from + '–' + pt.to;
  /** Phase 20: make one entry per invoice of a PDF. Each entry keeps its own locked copy of the PDF and its page range. */
  async function processSplit(id, file, cl, read, groups, opts, onStep) {
    const made = [], left = [];
    const n = groups.length;
    for (let k = 0; k < n; k++) {
      const g = groups[k];
      onStep('Invoice ' + (k + 1) + ' of ' + n + ' in this PDF (' + pagesText(g) + ')', 0.95 + 0.05 * k / n);
      const sub = X.subRead(read, g.pages);
      const p = X.parseInvoice(sub, cl, partyMap());
      applyOcrFixes(p, cl, sub);
      if (npCode(sub, p)) { left.push(g); continue; }
      made.push({ g, sub, p, k: k + 1 });
    }
    if (made.length < 2) return null;   // not really several invoices: read it as one
    const out = [];
    for (let j = 0; j < made.length; j++) {
      const m = made[j], iid = j === 0 ? id : S.uid();
      const inv = makeInv(iid, file, cl, m.sub, m.p, opts, { k: j + 1, n: made.length, from: m.g.from, to: m.g.to, pages: m.g.pages, first: id });
      inv.pagesInFile = read.pages;
      if (opts.password) inv.locked = true;
      if (m.p.templateId) S.Clients.upsert(cl);
      if (opts.storeFile) await S.Files.put(iid, file.name, file.type, file);
      out.push(inv);
    }
    if (client && client.id === cl.id) {
      const ids = new Set(out.map(i => i.id));
      npList = npList.filter(x => x.id !== id); invoices = invoices.filter(x => !ids.has(x.id)).concat(out); await revalidate();
    }
    for (const inv of out) await S.Invoices.put(inv);
    return { inv: out[0], parts: out, left };
  }
  /** After a Sale / Purchase choice by hand: remember the other party for its next invoices. */
  function learnKind(inv) {
    if (!client || !window.Classify || !Classify.learn(inv, client)) return '';
    S.Clients.upsert(client);
    const other = inv.kind === 'Purchase' ? (inv.f.supplierName || inv.f.supplierGstin) : (inv.f.recipientName || inv.f.recipientGstin);
    return 'Remembered: future invoices ' + (inv.kind === 'Purchase' ? 'from ' : 'to ') + other + ' will be suggested as ' + inv.kind + ' (you still confirm).';
  }
  // ---- corrections remembered per supplier (Requirement 2.6): a name or GSTIN that OCR keeps misreading
  const FIX_FIELDS = ['supplierGstin', 'recipientGstin', 'supplierName', 'recipientName'];
  function applyOcrFixes(p, cl, read) {
    if (!cl || read.ocrConf === null || read.ocrConf === undefined) return;   // digital text is exact: nothing to correct
    const fixes = (cl.ocrFixes || []).slice().sort((a, b) => (/Gstin$/.test(b.field) ? 1 : 0) - (/Gstin$/.test(a.field) ? 1 : 0));
    for (const fx of fixes) {
      const cur = p.f[fx.field];
      if (!cur || String(cur).trim().toUpperCase() !== String(fx.from).trim().toUpperCase()) continue;
      const party = fx.field.startsWith('supplier') ? p.f.supplierGstin : p.f.recipientGstin;
      if (!/Gstin$/.test(fx.field) && fx.party && party && party !== fx.party) continue;
      p.f[fx.field] = fx.to;
      if (p.confPct) p.confPct[fx.field] = 90;   // still to be checked: shown in yellow
      p.notes.push((V.PCT_LABEL[fx.field] || fx.field) + ' was read as "' + fx.from + '" and changed to "' + fx.to + '", using your earlier correction for this supplier. Please check it.');
    }
  }
  function rememberFixes(o, d) {
    if (sourceOf(o) === 'Digital' || !client) return 0;
    const list = (client.ocrFixes || []).slice();
    let n = 0;
    for (const k of FIX_FIELDS) {
      const a = (o.f || {})[k], b = (d.f || {})[k];
      if (!a || !b || a === b) continue;
      const party = /Gstin$/.test(k) ? '' : (k.startsWith('supplier') ? d.f.supplierGstin : d.f.recipientGstin) || '';
      // never learn the client's own name or GSTIN: that would change the client's side on every scanned invoice
      const own = String(client.gstin || '').toUpperCase(), ownName = String(client.name || '').trim().toUpperCase();
      if ((own && (party.toUpperCase() === own || String(a).toUpperCase() === own || String(b).toUpperCase() === own)) || [String(a), String(b)].some(x => x.trim().toUpperCase() === ownName)) continue;
      const at = list.findIndex(x => x.field === k && x.from.toUpperCase() === String(a).toUpperCase() && x.party === party);
      const rec = { field: k, from: String(a), to: String(b), party, at: nowIso() };
      if (at >= 0) list[at] = rec; else list.push(rec);
      n++;
    }
    if (n) { client.ocrFixes = list.slice(-300); S.Clients.upsert(client); }
    return n;
  }
  /** Ask for a PDF password in a small window. The password is returned once and never stored. */
  function askPassword(name, wrong) {
    return new Promise(resolve => {
      const w = document.createElement('div');
      w.className = 'sdlg';
      w.innerHTML = '<div class="sdlg-box" role="dialog" aria-modal="true"><h3>PDF password</h3><div class="sdlg-text">' + (wrong ? '<b>The last password was not correct.</b><br>' : '') +
        'Type the password of "' + esc(name) + '".<br><span class="muted small">It is used only for this reading and is not saved anywhere.</span></div>' +
        '<input type="password" class="pw-in" autocomplete="off" style="width:100%;margin-bottom:14px"><div class="sdlg-btns"><button class="btn primary" data-ok>Open</button><button class="btn" data-no>Cancel</button></div></div>';
      document.body.appendChild(w);
      const inp = w.querySelector('.pw-in');
      const done = v => { inp.value = ''; w.remove(); resolve(v); };
      w.querySelector('[data-ok]').addEventListener('click', () => done(inp.value || null));
      w.querySelector('[data-no]').addEventListener('click', () => done(null));
      inp.addEventListener('keydown', e => { if (e.key === 'Enter') done(inp.value || null); if (e.key === 'Escape') { e.stopPropagation(); done(null); } });
      inp.focus();
    });
  }
  let npBusy = false;
  async function npAction(act, id, btn) {
    const rec = npList.find(x => x.id === id); if (!rec || npBusy) return;
    if (act === 'retry') {
      if (!rec.hasFile) return toast('This file was not kept because of its type or size. Use "Replace file" to upload a corrected copy.', true);
      let password;
      if (rec.np.code === 'password' || rec.np.code === 'badpassword') { password = await askPassword(rec.fileName, rec.np.code === 'badpassword'); if (!password) return; }
      let stored;
      try { stored = await S.Files.get(id); } catch (e) { stored = null; }
      if (!stored) return toast('The saved copy of this file is missing or damaged. Use "Replace file".', true);
      npBusy = true; if (btn) { btn.disabled = true; btn.textContent = 'Reading…'; }
      try {
        const file = new File([stored.blob], rec.fileName, { type: rec.fileType || stored.blob.type || '' });
        const res = await processFile(id, file, client, () => { }, { password, prev: rec });
        toast(res.np ? 'Still not processed: ' + npText(res.np) : 'Read successfully. "' + rec.fileName + '" is now in the list as ' + res.inv.status + '.', !!res.np);
      } catch (e) { console.error(e); toast('Could not try again: ' + e.message, true); }
      npBusy = false; password = null;
      updateChip(); renderInvoices();
    } else if (act === 'replace') {
      const inp = document.createElement('input');
      inp.type = 'file'; inp.accept = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png';
      inp.addEventListener('change', async () => {
        const f = inp.files[0]; if (!f) return;
        npBusy = true;
        const prev = Object.assign({}, rec, { audit: (rec.audit || []).concat([{ at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'File replaced: "' + rec.fileName + '" by "' + f.name + '"' }]) });
        try {
          const res = await processFile(id, f, client, () => { }, { storeFile: true, prev, preNp: preCheck(f) });
          toast(res.np ? 'The new file could not be processed either: ' + npText(res.np) : 'File replaced and read. It is now in the list as ' + res.inv.status + '.', !!res.np);
        } catch (e) { console.error(e); toast('The file could not be replaced: ' + e.message, true); }
        npBusy = false; updateChip(); renderInvoices();
      });
      inp.click();
    } else if (act === 'notinv') {
      if (!await UI.confirm1('Mark "' + rec.fileName + '" as "Not an invoice"?\n\nIt stays in the list under Not Processed and is never exported. You can still delete it later.', 'Mark as Not an invoice')) return;
      const by = S.Settings.get().reviewerName || '';
      rec.np = { code: 'marked', was: rec.np.code, by, at: nowIso() };
      rec.audit = (rec.audit || []).concat([{ at: nowIso(), by, action: 'Marked as "Not an invoice"' }]);
      await S.Invoices.put(rec);
      renderInvoices(); toast('Marked as Not an invoice.');
    }
  }

  // ------------------------------------------------------------ File Health Check (Phase 6)
  const IMG_TEXT = {
    missing: 'The original file has been moved, renamed or deleted from the data folder.',
    damaged: 'The original file is damaged and cannot be opened.',
    nopreview: 'This file type cannot be previewed.'
  };
  function looksRight(b, inv) {
    if (inv.isPdf) return new TextDecoder('latin1').decode(b).includes('%PDF');
    return (b[0] === 0xFF && b[1] === 0xD8) || (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4E && b[3] === 0x47);
  }
  /** Check that every invoice of the selected client still has its original file.
   *  full = false: quick check (file present). full = true: also open each file and check it. */
  async function fileHealth(full, onStep) {
    if (!client) return null;
    const cid = client.id, list = invoices.filter(i => !i.fromExcel);   // Excel invoices have no file
    let sizes = null;
    try { const r = await fetch('/api/fileinfo', { cache: 'no-store' }); if (r.ok) { sizes = {}; (await r.json()).forEach(x => { sizes[x.id] = x.size; }); } } catch (e) { sizes = null; }
    if (!sizes && !full) return null;   // older helper window: the quick check needs "Start Tool.bat" to be restarted
    const found = {};
    let n = 0;
    for (const inv of list) {
      if (!client || client.id !== cid) return null;
      if (sizes && !(inv.id in sizes)) { found[inv.id] = { code: 'missing' }; continue; }
      if (sizes && sizes[inv.id] === 0) { found[inv.id] = { code: 'damaged' }; continue; }
      if (!full) continue;
      if (onStep) onStep(++n, list.length);
      try {
        const rec = await S.Files.get(inv.id);
        if (!rec) found[inv.id] = { code: 'missing' };
        else if (!looksRight(new Uint8Array(await rec.blob.slice(0, 1024).arrayBuffer()), inv)) found[inv.id] = { code: 'damaged' };
      } catch (e) { found[inv.id] = { code: 'damaged' }; }
    }
    for (const k in imgIssue) delete imgIssue[k];
    Object.assign(imgIssue, found);
    const miss = Object.values(found).filter(x => x.code === 'missing').length, dam = Object.keys(found).length - miss;
    const el = $('#healthInfo');
    if (el) {
      el.className = 'health-info' + (miss + dam ? ' bad' : '');
      el.innerHTML = (miss + dam ? '⚠ File check: ' + [miss ? miss + ' original file(s) missing' : '', dam ? dam + ' damaged' : ''].filter(Boolean).join(', ') + '. Click the red <b>Image missing</b> tile to see them.'
        : '✓ File check: all ' + list.length + ' original files ' + (full ? 'found and opened' : 'found')) + ' <span class="muted">(' + showDT(nowIso()) + ')</span>';
    }
    if ($('#view-invoices').classList.contains('active')) renderInvoices();
    return { total: list.length, miss, dam, found };
  }
  $('#btnCheckFiles').addEventListener('click', async () => {
    if (!client) return;
    const b = $('#btnCheckFiles'); b.disabled = true;
    const r = await fileHealth(true, (n, t) => { b.textContent = 'Checking ' + n + ' of ' + t + '…'; });
    b.disabled = false; b.textContent = 'Check all files';
    if (!r) return;
    S.log('File health check: ' + r.total + ' checked, ' + r.miss + ' missing, ' + r.dam + ' damaged');
    const bad = invoices.filter(i => r.found[i.id]);
    await UI.dialog('File Health Check', bad.length
      ? bad.length + ' of ' + r.total + ' invoice(s) have a problem with the original file:\n\n' + bad.slice(0, 15).map(i => '• ' + i.fileName + ': ' + IMG_TEXT[r.found[i.id].code]).join('\n') + (bad.length > 15 ? '\n… and ' + (bad.length - 15) + ' more' : '') + '\n\nOpen each one and click "Re-attach original file".'
      : 'All ' + r.total + ' invoices still have their original file, and every file opened correctly.', [{ label: 'OK', value: true, cls: 'primary', cancel: true }]);
  });

  // ------------------------------------------------------------ invoices list
  function party(inv) {
    if (inv.kind === 'Sale') return { name: inv.f.recipientName, gstin: inv.f.recipientGstin };
    if (inv.kind === 'Purchase') return { name: inv.f.supplierName, gstin: inv.f.supplierGstin };
    const cg = client ? client.gstin : '';
    return inv.f.supplierGstin === cg ? { name: inv.f.recipientName, gstin: inv.f.recipientGstin } : { name: inv.f.supplierName, gstin: inv.f.supplierGstin };
  }
  // ---- document type badge and confidence % (Phase 7)
  const sourceOf = inv => V.sourceOf(inv);
  const SRC_TIP = { Excel: 'Entered from an Excel sheet (no invoice picture)', Handwritten: 'Handwritten (fully or partly): a person must check every field', Digital: 'Digital PDF: text read directly, no OCR needed', Scanned: 'Scanned: read with OCR', Photo: 'Photo: read with OCR after clean-up', Mixed: 'Mixed: some pages digital, some scanned' };
  const srcBadge = inv => { const s = sourceOf(inv); return '<span class="src-badge src-' + s + '" title="' + esc(SRC_TIP[s] || '') + '">' + esc(s) + '</span>'; };
  const pctOf = (inv, k) => V.pctOf(inv, k);
  /** Status shown in the list: "Needs Review – Handwritten" until a person has verified it. */
  const statusHtml = i => (i.handwritten && !i.hwVerified && i.status !== 'Error' ? '<span class="pill warn">Needs Review – Handwritten</span>' : statusPill(i.status)) +
    (i.handwritten && !i.hwVerified && i.status === 'Error' ? '<div><span class="pill warn hw-badge">HANDWRITTEN</span></div>' : '');
  const statusPill = s => '<span class="pill ' + (s === 'OK' ? 'ok' : s === 'Error' ? 'err' : 'warn') + '">' + esc(s) + '</span>';
  function problemSummary(inv) {
    const ps = inv.problems || [];
    const e = ps.filter(x => x.level === 'error'), w = ps.filter(x => x.level === 'warning');
    if (!e.length && !w.length) return '<span class="muted small">None</span>';
    const tip = ps.filter(x => x.level !== 'info').map(x => x.code + ': ' + x.msg).join('\n');
    return '<span title="' + esc(tip) + '">' + (e.length ? '<span class="pill err">' + e.length + ' error' + (e.length > 1 ? 's' : '') + '</span> ' : '') +
      (w.length ? '<span class="pill warn">' + w.length + ' warning' + (w.length > 1 ? 's' : '') + '</span>' : '') +
      '<div class="small muted cut" style="max-width:260px">' + esc((e[0] || w[0]).msg) + '</div></span>';
  }
  function sortInv(list) {
    return list.slice().sort((a, b) => (a.kind || '').localeCompare(b.kind || '') || (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9') || String(a.f.invoiceNo || '').localeCompare(String(b.f.invoiceNo || '')));
  }

  // ---- Excel-style column filters
  let listIds = [];
  const taxOf = i => G.round2((i.f.cgst || 0) + (i.f.sgst || 0) + (i.f.igst || 0) + (i.f.cess || 0));
  const BLANK = '(Blanks)';
  const COLS = [
    { k: 'status', label: 'Status', type: 'text', val: i => i.status },
    { k: 'match', label: 'Match %', type: 'num', val: i => i.match ? i.match.pct : 0, show: v => v + '%' },
    { k: 'reviewed', label: 'Reviewed', type: 'text', val: i => i.reviewed ? 'Reviewed by ' + i.reviewed.by : 'Not yet' },
    { k: 'kind', label: 'Sale / Purchase', type: 'text', val: i => i.kind },
    { k: 'invoiceNo', label: 'Invoice No', type: 'text', val: i => i.f.invoiceNo || '' },
    { k: 'date', label: 'Date', type: 'date', val: i => i.f.invoiceDate || '', show: v => v ? G.showDate(v) : BLANK },
    { k: 'party', label: 'Party', type: 'text', val: i => party(i).name || '' },
    { k: 'gstin', label: 'Party GSTIN', type: 'text', val: i => party(i).gstin || (i.kind === 'Sale' ? 'B2C (not found)' : '') },
    { k: 'taxable', label: 'Taxable', type: 'num', amt: true, val: i => i.f.taxable === null || i.f.taxable === undefined ? null : Number(i.f.taxable), show: v => v === null ? BLANK : G.inr(v) },
    { k: 'tax', label: 'Tax', type: 'num', amt: true, val: taxOf, show: v => G.inr(v) },
    { k: 'total', label: 'Total', type: 'num', amt: true, val: i => i.f.total === null || i.f.total === undefined ? null : Number(i.f.total), show: v => v === null ? BLANK : G.inr(v) },
    { k: 'problems', label: 'Problems', type: 'multi', val: i => { const ps = (i.problems || []).filter(x => x.level !== 'info'); return ps.length ? [...new Set(ps.map(x => x.code + ' ' + V.CODES[x.code].title))] : ['None']; } }
  ];
  const COL = Object.fromEntries(COLS.map(c => [c.k, c]));
  let colF = {}, colSort = null;           // {key: {sel:[...], from, to, min, max}}, {k, dir}
  /** The value(s) a column shows for one invoice, as used in the filter checklist. */
  function keysOf(c, i) {
    const v = c.val(i);
    if (c.type === 'multi') return v;
    if (c.type === 'num') return [v === null || v === undefined ? BLANK : c.show(v)];
    if (c.type === 'date') return [c.show(v)];
    return [v === null || v === undefined || v === '' ? BLANK : String(v)];
  }
  function saveView() {
    if (!client) return;
    const all = Object.assign({}, S.Settings.get().listView || {});
    all[client.id] = { colF, colSort, chip: invFilter, search: $('#invSearch').value };
    S.Settings.set({ listView: all });
  }
  function loadView() {
    const v = ((S.Settings.get().listView || {})[client ? client.id : '']) || {};
    colF = v.colF || {}; colSort = v.colSort || null; invFilter = v.chip || 'all';
    $('#invSearch').value = v.search || '';
    syncFilterUI();
  }
  // ---- summary tiles and filter buttons (Phase 6): both use the same keys, so they always agree
  const TILES = [
    ['Sale', 'Sales'], ['Purchase', 'Purchases'], ['Unclassified', 'Unclassified'],
    ['creditNote', 'Credit Notes', 'info'], ['debitNote', 'Debit Notes', 'info'],
    ['OK', 'OK (100%)', 'ok'], ['Needs Review', 'Needs review (80-99%)', 'warn'], ['Error', 'Errors (below 80%)', 'err'],
    ['reviewed', 'Reviewed'], ['notProcessed', 'Not Processed', 'err'], ['imageMissing', 'Image missing', 'err']
  ];
  const FILTER_LABEL = Object.assign(Object.fromEntries(TILES.map(t => [t[0], t[1]])), { notReviewed: 'Not reviewed' });
  function fPass(i, k) {
    if (k === 'notProcessed') return !!i.np;
    if (i.np) return false;
    if (k === 'Sale' || k === 'Purchase' || k === 'Unclassified') return i.kind === k;
    if (k === 'OK' || k === 'Needs Review' || k === 'Error') return i.status === k;
    if (k === 'creditNote') return i.docType === 'Credit Note';
    if (k === 'debitNote') return i.docType === 'Debit Note';
    if (k === 'reviewed') return !!i.reviewed;
    if (k === 'notReviewed') return !i.reviewed;
    if (k === 'imageMissing') return !!imgIssue[i.id];
    return true;
  }
  const fKeys = () => invFilter === 'all' ? [] : invFilter.split('+').filter(k => FILTER_LABEL[k]);
  function syncFilterUI() {
    const keys = fKeys();
    $$('#filters .chip').forEach(x => x.classList.toggle('active', x.dataset.f === 'all' ? !keys.length : keys.includes(x.dataset.f)));
    $$('#stats .tile').forEach(x => x.classList.toggle('sel', keys.includes(x.dataset.f)));
  }
  /** Click: show only this group (click again to show all). Ctrl+click: combine with the groups already chosen. */
  function pickFilter(k, ctrl, dbl) {
    let keys = fKeys();
    if (k === 'all') keys = [];
    else if (dbl) keys = ctrl ? [...new Set(keys.concat(k))] : [k];
    else if (ctrl) keys = keys.includes(k) ? keys.filter(x => x !== k) : keys.concat(k);
    else keys = keys.length === 1 && keys[0] === k ? [] : [k];
    invFilter = keys.length ? keys.join('+') : 'all';
    syncFilterUI(); saveView(); renderInvoices();
  }
  const allRows = () => npList.concat(invoices);
  function colPass(i, skipKey) {
    for (const [k, fl] of Object.entries(colF)) {
      if (k === skipKey || !fl) continue;
      const c = COL[k]; if (!c) continue;
      if (fl.sel && !keysOf(c, i).some(x => fl.sel.includes(x))) return false;
      const v = c.val(i);
      if (c.type === 'date') { if (fl.from && (!v || v < fl.from)) return false; if (fl.to && (!v || v > fl.to)) return false; }
      if (c.type === 'num') {
        if (fl.min !== undefined && fl.min !== '' && (v === null || v < Number(fl.min))) return false;
        if (fl.max !== undefined && fl.max !== '' && (v === null || v > Number(fl.max))) return false;
      }
    }
    return true;
  }
  function basePass(i) {
    if (!fKeys().every(k => fPass(i, k))) return false;
    const q = $('#invSearch').value.trim().toLowerCase();
    if (!q) return true;
    const p = party(i);
    return [i.fileName, i.f.invoiceNo, p.name, p.gstin].some(v => (v || '').toLowerCase().includes(q));
  }
  /** Invoices shown on the Invoices page: buttons + search + heading filters (+ heading sort). */
  function filteredList(skipKey) {
    let list = sortInv(allRows()).filter(i => basePass(i) && colPass(i, skipKey));
    if (colSort && COL[colSort.k] && skipKey === undefined) {
      const c = COL[colSort.k], d = colSort.dir === 'desc' ? -1 : 1;
      const sv = i => { const v = c.val(i); return Array.isArray(v) ? v.join(', ') : v; };
      list = list.slice().sort((a, b) => {
        const x = sv(a), y = sv(b);
        if (x === y) return 0;
        if (x === null || x === undefined || x === '') return 1;
        if (y === null || y === undefined || y === '') return -1;
        return (c.type === 'num' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * d;
      });
    }
    return list;
  }
  const anyColFilter = () => Object.values(colF).some(Boolean);
  function clearAllFilters() {
    colF = {}; colSort = null; invFilter = 'all'; $('#invSearch').value = '';
    syncFilterUI(); saveView(); renderInvoices();
  }

  function renderHead() {
    $('#invTable thead').innerHTML = '<tr><th>#</th>' + COLS.map(c =>
      '<th class="' + (c.amt ? 'r ' : '') + 'fth"><span class="fth-in">' + esc(c.label) +
      (colSort && colSort.k === c.k ? ' <span class="sort-ind">' + (colSort.dir === 'asc' ? '↑' : '↓') + '</span>' : '') +
      '<button class="fbtn' + (colF[c.k] ? ' on' : '') + '" data-fcol="' + c.k + '" title="Filter and sort ' + esc(c.label) + '">▼</button></span></th>').join('') +
      '<th>Read by</th><th>File</th><th></th></tr>';
  }
  function matchCell(i) {
    const m = i.match; if (!m) return '<span class="muted small">-</span>';
    const cls = i.status === 'OK' ? 'ok' : i.status === 'Error' ? 'err' : 'warn';
    return '<div class="mbar ' + cls + '" title="' + esc(V.matchText(m)) + '"><div class="mbar-t">' + m.pct + '%' + (i.reviewed ? ' <span class="tick">✓</span>' : '') + '</div><div class="mbar-b"><i style="width:' + m.pct + '%"></i></div></div>';
  }

  function renderInvoices() {
    try { renderSupFmt(); } catch (e) { console.error(e); }   // Phase 30
    const total = invoices.length + npList.length;
    const st = {};
    TILES.forEach(([k]) => { st[k] = allRows().filter(i => fPass(i, k)).length; });
    const keys = fKeys();
    $('#stats').innerHTML = TILES.map(([k, l, c]) => {
      if ((k === 'notProcessed' || k === 'imageMissing') && !st[k]) c = '';
      return '<button type="button" class="stat tile ' + (c || '') + (keys.includes(k) ? ' sel' : '') + '" data-f="' + esc(k) + '" title="Click to show only these invoices (click again to show all). Hold Ctrl and click to combine two tiles.">' +
        '<div class="v">' + st[k] + '</div><div class="l">' + esc(l) + (k === 'reviewed' ? ' (of ' + invoices.length + ')' : '') + '</div></button>';
    }).join('');
    // the counts must always add up
    const kSum = st.Sale + st.Purchase + st.Unclassified + st.notProcessed, sSum = st.OK + st['Needs Review'] + st.Error + st.notProcessed;
    $('#statWarn').innerHTML = kSum !== total || sSum !== total
      ? '<div class="msg bad">The tile counts do not add up: Sales + Purchases + Unclassified + Not Processed = ' + kSum + ', OK + Needs review + Errors + Not Processed = ' + sSum + ', but there are ' + total + ' invoices. Click "Read all files again", or check the Status and Sale / Purchase columns.</div>' : '';
    renderHead();
    const list = filteredList();
    listIds = list.filter(i => !i.np).map(i => i.id);
    const search = $('#invSearch').value.trim();
    const filtered = anyColFilter() || keys.length || search || colSort;
    $('#filterInfo').innerHTML = filtered
      ? 'Showing <b>' + list.length + '</b> of ' + total + ' invoices' + (keys.length ? ' – <b>' + esc(keys.map(k => FILTER_LABEL[k]).join(' + ')) + '</b>' : '') +
        (search ? ' – search "' + esc(search) + '"' : '') + (anyColFilter() ? ' – column filters' : '') + (colSort ? ' (sorted by ' + esc(COL[colSort.k].label) + ')' : '') +
        ' &nbsp;<a href="#" id="clearFilters" class="clear-f">✕ Clear filter</a>'
      : 'Showing all ' + total + ' invoices';
    const tb = $('#invTable tbody');
    if (!list.length) { tb.innerHTML = '<tr><td colspan="17" class="empty">' + (total ? 'No invoices match these filters.' : 'No invoices yet. Go to "2. Upload Invoices" to add some.') + '</td></tr>'; return; }
    tb.innerHTML = list.map((i, n) => {
      if (i.np) {
        const marked = i.np.code === 'marked';
        return '<tr class="st-NotProcessed np-row" data-id="' + esc(i.id) + '"><td>' + (n + 1) + '</td>' +
          '<td><span class="pill err np-badge">' + (marked ? 'NOT AN INVOICE' : 'NOT PROCESSED') + '</span></td><td class="muted">-</td><td class="muted">-</td><td class="muted">-</td>' +
          '<td colspan="8"><div class="np-why">' + esc(npText(i)) + '</div><div class="np-btns">' +
          (!marked && i.hasFile ? '<button class="btn small" data-npact="retry" data-id="' + esc(i.id) + '">Try again</button>' : '') +
          '<button class="btn small" data-npact="replace" data-id="' + esc(i.id) + '">Replace file</button>' +
          (!marked ? '<button class="btn small" data-npact="notinv" data-id="' + esc(i.id) + '">Mark as Not an invoice</button>' : '') +
          '<button class="btn small danger" data-delinv="' + esc(i.id) + '">Delete</button></div></td>' +
          '<td class="muted">-</td><td><span class="cut small" title="' + esc(G.fileLabel(i)) + '">' + esc(G.fileLabel(i)) + '</span></td>' +
          '<td><button class="btn small danger" data-delinv="' + esc(i.id) + '" title="Remove this file">✕</button></td></tr>';
      }
      const p = party(i);
      const tax = taxOf(i);
      const im = imgIssue[i.id];
      return '<tr class="st-' + i.status.replace(/\s/g, '') + '" data-id="' + esc(i.id) + '">' +
        '<td>' + (n + 1) + '</td><td>' + statusHtml(i) + stagePill(i) + (im ? '<div><span class="pill err im-badge" title="' + esc(IMG_TEXT[im.code]) + '">IMAGE MISSING</span></div>' : '') + '</td>' +
        '<td>' + matchCell(i) + '</td>' +
        '<td class="nw">' + (i.reviewed ? '<span class="pill ok" title="' + esc(showDT(i.reviewed.at)) + '">✓ ' + esc(i.reviewed.by) + '</span>' : '<span class="muted small">Not yet</span>') + '</td>' +
        '<td><select data-kind="' + esc(i.id) + '" class="kind-sel kind-' + esc(i.kind) + '" title="' + esc((i.kindWhy || '') + (i.kindConf ? '\nConfidence: ' + i.kindConf : '') + '\nChange if wrong.') + '">' + ['Sale', 'Purchase', 'Unclassified'].map(k => '<option' + (k === i.kind ? ' selected' : '') + '>' + k + '</option>').join('') + '</select>' +
          (i.kindSub === 'Branch' ? '<div><span class="pill warn" title="Same PAN: distinct persons, Section 25(4)">Branch transfer</span></div>' : i.kindSub === 'RCM' ? '<div><span class="pill info">RCM self invoice</span></div>' : i.kindConf && i.kindConf !== 'High' && i.kindSource !== 'user' && i.kind !== 'Unclassified' ? '<div><span class="conf ' + esc(i.kindConf) + '" title="' + esc(i.kindWhy || '') + '">' + esc(i.kindConf) + '</span></div>' : '') + '</td>' +
        '<td class="nw">' + esc(i.f.invoiceNo) + (i.docType !== 'Tax Invoice' ? ' <span class="pill info' + (V.isNote(i) ? ' note-pill' : '') + '"' + (V.isNote(i) ? ' title="' + esc(V.noteEffect(i) + (i.f.origInvNo ? '\nOriginal invoice: ' + i.f.origInvNo + (i.linkId ? ' (linked)' : ' (not in the tool)') : '\nOriginal invoice reference missing')) + '"' : '') + '>' + esc(V.noteLabel(i) || i.docType) + (i.linkId ? ' 🔗' : '') + '</span>' : '') + ((i.noteIds || []).length ? ' <span class="pill" title="Credit / debit notes are linked to this invoice">' + i.noteIds.length + ' note(s)</span>' : '') + '</td>' +
        '<td class="nw">' + esc(G.showDate(i.f.invoiceDate)) + '</td>' +
        '<td><span class="cut" title="' + esc(p.name) + '">' + esc(p.name) + '</span></td>' +
        '<td class="mono">' + (p.gstin ? esc(p.gstin) : (i.kind === 'Sale' ? '<span class="muted small" style="font-family:inherit">' + esc(B2C_TEXT) + '</span>' : '')) + '</td>' +
        '<td class="r">' + G.inr(i.f.taxable) + '</td><td class="r">' + G.inr(tax) + '</td><td class="r">' + G.inr(i.f.total) + '</td>' +
        '<td>' + problemSummary(i) + '</td>' +
        '<td class="small">' + srcBadge(i) + ' ' + esc(i.method) + (i.templateName ? '<div class="muted">Format: ' + esc(i.templateName) + '</div>' : '') + '</td>' +
        '<td><span class="cut small" title="' + esc(G.fileLabel(i)) + '">' + esc(G.fileLabel(i)) + '</span></td>' +
        '<td><button class="btn small danger" data-delinv="' + esc(i.id) + '" title="Remove this invoice">✕</button></td></tr>';
    }).join('');
  }

  // ---- the filter drop-down (like Excel's AutoFilter)
  let fpop = null;
  function closeFilterPop() { if (fpop) { fpop.remove(); fpop = null; } }
  function openFilterPop(k, btn) {
    closeFilterPop();
    const c = COL[k], cur = colF[k] || {};
    const pool = filteredList(k);
    const counts = new Map();
    for (const i of pool) {
      const v = c.val(i);
      const sk = c.type === 'num' ? (v === null || v === undefined ? Infinity : v) : c.type === 'date' ? (v || '9999') : null;
      keysOf(c, i).forEach(x => { const o = counts.get(x) || { n: 0, sk: sk === null ? x : sk }; o.n++; counts.set(x, o); });
    }
    if (cur.sel) cur.sel.forEach(x => { if (!counts.has(x)) counts.set(x, { n: 0, sk: x }); });
    const vals = [...counts.entries()].sort((a, b) => typeof a[1].sk === 'number' && typeof b[1].sk === 'number' ? a[1].sk - b[1].sk : String(a[1].sk).localeCompare(String(b[1].sk), undefined, { numeric: true }));
    const isNum = c.type === 'num';
    const el = document.createElement('div');
    el.className = 'fpop'; el.dataset.k = k;
    el.innerHTML =
      '<button class="fp-sort" data-dir="asc">' + (isNum ? '↑ Smallest to Largest' : c.type === 'date' ? '↑ Oldest to Newest' : '↑ Sort A to Z') + '</button>' +
      '<button class="fp-sort" data-dir="desc">' + (isNum ? '↓ Largest to Smallest' : c.type === 'date' ? '↓ Newest to Oldest' : '↓ Sort Z to A') + '</button>' +
      (c.type === 'date' ? '<div class="fp-range"><label>From <input type="date" class="fp-from" value="' + esc(cur.from || '') + '"></label><label>To <input type="date" class="fp-to" value="' + esc(cur.to || '') + '"></label></div>' : '') +
      (isNum ? '<div class="fp-range"><label>Minimum <input type="number" step="any" class="fp-min" value="' + esc(cur.min ?? '') + '"></label><label>Maximum <input type="number" step="any" class="fp-max" value="' + esc(cur.max ?? '') + '"></label></div>' : '') +
      '<input type="search" class="fp-search" placeholder="Search">' +
      '<div class="fp-list"><label class="fp-all"><input type="checkbox" class="fp-allcb"> <b>(Select All)</b></label>' +
      vals.map(([v, o]) => '<label class="fp-item"><input type="checkbox" value="' + esc(v) + '"' + (!cur.sel || cur.sel.includes(v) ? ' checked' : '') + '> ' + esc(v) + ' <span class="muted">(' + o.n + ')</span></label>').join('') + '</div>' +
      '<div class="fp-btns"><button class="btn small fp-clear">Clear filter</button><span style="flex:1"></span><button class="btn small primary fp-ok">OK</button><button class="btn small fp-cancel">Cancel</button></div>';
    document.body.appendChild(el); fpop = el;
    const r = btn.getBoundingClientRect();
    el.style.top = Math.max(8, Math.min(r.bottom + 4, window.innerHeight - el.offsetHeight - 8)) + 'px';
    el.style.left = Math.max(8, Math.min(r.left - 10, window.innerWidth - el.offsetWidth - 8)) + 'px';
    const items = () => [...el.querySelectorAll('.fp-item')];
    const visible = () => items().filter(x => x.style.display !== 'none');
    const syncAll = () => { const v = visible(); el.querySelector('.fp-allcb').checked = v.length > 0 && v.every(x => x.firstChild.checked); };
    syncAll();
    el.querySelector('.fp-allcb').addEventListener('change', e => { visible().forEach(x => { x.firstChild.checked = e.target.checked; }); });
    el.querySelector('.fp-list').addEventListener('change', e => { if (!e.target.classList.contains('fp-allcb')) syncAll(); });
    el.querySelector('.fp-search').addEventListener('input', e => {
      const q = e.target.value.trim().toLowerCase();
      items().forEach(x => { x.style.display = !q || x.textContent.toLowerCase().includes(q) ? '' : 'none'; });
      // like Excel: searching ticks only the matching values
      if (q) items().forEach(x => { x.firstChild.checked = x.style.display !== 'none'; });
      syncAll();
    });
    el.querySelectorAll('.fp-sort').forEach(b => b.addEventListener('click', () => { colSort = { k, dir: b.dataset.dir }; closeFilterPop(); saveView(); renderInvoices(); }));
    el.querySelector('.fp-cancel').addEventListener('click', closeFilterPop);
    el.querySelector('.fp-clear').addEventListener('click', () => { delete colF[k]; if (colSort && colSort.k === k) colSort = null; closeFilterPop(); saveView(); renderInvoices(); });
    el.querySelector('.fp-ok').addEventListener('click', () => {
      const all = items(), checked = all.filter(x => x.firstChild.checked).map(x => x.firstChild.value);
      const fl = {};
      if (checked.length < all.length) fl.sel = checked;
      const gv = s => { const i = el.querySelector(s); return i && i.value !== '' ? i.value : undefined; };
      if (c.type === 'date') { fl.from = gv('.fp-from'); fl.to = gv('.fp-to'); }
      if (isNum) { fl.min = gv('.fp-min'); fl.max = gv('.fp-max'); }
      Object.keys(fl).forEach(x => { if (fl[x] === undefined) delete fl[x]; });
      if (Object.keys(fl).length) colF[k] = fl; else delete colF[k];
      closeFilterPop(); saveView(); renderInvoices();
    });
    el.querySelector('.fp-search').focus();
  }
  document.addEventListener('mousedown', e => { if (fpop && !fpop.contains(e.target) && !e.target.closest('.fbtn')) closeFilterPop(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && fpop) { e.stopPropagation(); closeFilterPop(); } }, true);
  window.addEventListener('resize', closeFilterPop);
  $('#invTable').addEventListener('click', e => {
    const b = e.target.closest('.fbtn'); if (!b) return;
    e.stopPropagation(); e.preventDefault();
    if (fpop && fpop.dataset.k === b.dataset.fcol) { closeFilterPop(); return; }
    openFilterPop(b.dataset.fcol, b);
  }, true);
  $('#filterInfo').addEventListener('click', e => { if (e.target.id === 'clearFilters') { e.preventDefault(); clearAllFilters(); } });

  $('#filters').addEventListener('click', e => {
    const c = e.target.closest('.chip'); if (!c) return;
    pickFilter(c.dataset.f, e.ctrlKey || e.metaKey, false);
  });
  $('#stats').addEventListener('click', e => { const t = e.target.closest('.tile'); if (t) pickFilter(t.dataset.f, e.ctrlKey || e.metaKey, false); });
  $('#stats').addEventListener('dblclick', e => { const t = e.target.closest('.tile'); if (t) { window.getSelection().removeAllRanges(); pickFilter(t.dataset.f, e.ctrlKey || e.metaKey, true); } });
  let searchT = null;
  $('#invSearch').addEventListener('input', () => { renderInvoices(); clearTimeout(searchT); searchT = setTimeout(saveView, 600); });
  $('#invTable').addEventListener('change', async e => {
    const s = e.target.closest('select[data-kind]'); if (!s) return;
    const inv = invoices.find(i => i.id === s.dataset.kind);
    const old = inv.kind;
    inv.kind = s.value; inv.kindSource = 'user';
    inv.audit = inv.audit || [];
    inv.audit.push({ at: nowIso(), by: S.Settings.get().reviewerName || '', field: 'Sale / Purchase', old, new: inv.kind });
    const learned = learnKind(inv);
    await revalidate(); await S.Invoices.put(inv);
    renderInvoices(); toast('Marked as ' + inv.kind + '.' + (learned ? ' ' + learned : ''));
  });
  $('#invTable').addEventListener('click', async e => {
    if (e.target.closest('select')) return;
    const nb = e.target.closest('[data-npact]');
    if (nb) { e.stopPropagation(); return npAction(nb.dataset.npact, nb.dataset.id, nb); }
    const d = e.target.closest('[data-delinv]');
    if (d) {
      e.stopPropagation();
      const inv = invoices.find(i => i.id === d.dataset.delinv) || npList.find(i => i.id === d.dataset.delinv);
      if (!await UI.confirm2('Remove "' + inv.fileName + '" from this client\'s invoices?\n\nThe original file on your computer is not touched.',
        'Last check: "' + inv.fileName + '", its values and its change history will be removed permanently.\n\nRemove now?', 'Remove')) return;
      await S.Invoices.remove(inv.id, inv.clientId);
      S.Drafts.remove(inv.id); S.log('Invoice deleted (1)');
      invoices = invoices.filter(i => i.id !== inv.id); npList = npList.filter(i => i.id !== inv.id); delete imgIssue[inv.id];
      await revalidate();
      updateChip(); renderInvoices(); return;
    }
    const tr = e.target.closest('tr[data-id]');
    if (tr && tr.classList.contains('np-row')) return toast('This file was not processed, so there is nothing to review. Use the buttons in its row.', true);
    if (tr) openReview(tr.dataset.id);
  });
  $('#btnClearAll').addEventListener('click', async () => {
    if (!client || !(invoices.length + npList.length)) return;
    const n = invoices.length + npList.length;
    if (!await UI.confirm2('Remove ALL ' + n + ' invoices of ' + client.name + ' from this tool?\n\nThe original files on your computer are not touched.',
      'Last check: all ' + n + ' invoices of ' + client.name + ', with their values and change history, will be removed permanently. Save an encrypted backup first if you may need them.\n\nRemove all now?', 'Remove all')) return;
    await S.Invoices.clearClient(client.id);
    for (const i of invoices) if (S.Drafts.get(i.id)) S.Drafts.remove(i.id);
    S.log('All invoices of a client deleted (' + n + ')');
    invoices = []; npList = []; for (const k in imgIssue) delete imgIssue[k]; updateChip(); renderInvoices(); toast('All invoices for this client were removed.');
  });

  // ------------------------------------------------------------ review screen
  const FIELD_LABEL = {
    kind: 'Sale / Purchase', docType: 'Document type', supplierName: 'Supplier name', supplierGstin: 'Supplier GSTIN',
    recipientName: 'Recipient name', recipientGstin: 'Recipient GSTIN', invoiceNo: 'Invoice number', invoiceDate: 'Invoice date',
    posCode: 'Place of supply', supplyType: 'Supply type', reverseCharge: 'Reverse charge', irn: 'IRN', ewayBill: 'E-way bill no',
    hsn: 'HSN / SAC', roundOff: 'Round-off', total: 'Invoice total', itcEligible: 'ITC eligible', reviewNote: 'Review note', rates: 'Rate-wise amounts',
    supplierReg: 'Supplier GST registration', tds: 'TDS', fixedAsset: 'Fixed asset purchase', assetLedger: 'Asset ledger', msmeUdyam: 'MSME Udyam no.', msmeCategory: 'MSME category', msmeActivity: 'MSME activity',
    origInvNo: 'Original invoice number', origInvDate: 'Original invoice date', noteReason: 'Reason for the note'
  };
  const rv = { ids: [], idx: -1, draft: null, orig: null, zoom: 'fit', page: 1, pages: 1, canvas: null, dateText: '', dirty: false };

  const clone = o => JSON.parse(JSON.stringify(o));
  /** Phase 22: payment due dates for a Micro / Small supplier (Income-tax Act 2025 s. 37(2)(g), old s. 43B(h)). */
  function msmeDueHtml(d) {
    const m = G.msmeDue(d);
    if (!m) return '';
    if (m.covered === false) return '<p class="muted small">' + esc(m.why) + '</p>';
    if (!m.d45) return '<p class="muted small">Type the invoice date to see the MSME payment due dates.</p>';
    return '<div class="msme-due' + (m.covered ? '' : ' unknown') + '">' + (m.covered ? '<b>MSME supplier (' + esc(m.cat) + ')</b> – pay by <b>' + esc(G.showDate(m.d45)) + '</b> (45 days, if a written agreement allows it) or by <b>' + esc(G.showDate(m.d15)) + '</b> (15 days, if there is no agreement).'
      : '<b>MSME supplier – category not known.</b> If it is Micro or Small (and not a trader), pay by <b>' + esc(G.showDate(m.d45)) + '</b> (45 days with a written agreement) or <b>' + esc(G.showDate(m.d15)) + '</b> (15 days without).') +
      ' An amount still unpaid after that is allowed as expense only in the year it is paid (Income-tax Act 2025 s. 37(2)(g), old s. 43B(h)). Days are counted from the invoice date, or from the later date the goods / services were accepted.</div>';
  }
  const B2C_TEXT = 'Not found – possibly unregistered (B2C)';

  /** Match % breakdown on the review screen; updates as fields are corrected. */
  function renderMatchBox(d) {
    const el = document.getElementById('matchBox'); if (!el || !d.match) return;
    const m = d.match;
    const open = el.open;
    el.innerHTML = '<summary>Match ' + m.pct + '% · Fields ' + (Math.round(m.fields * 10) / 10) + '/' + m.fieldsMax + ' · Checks ' + m.checks + '/' + m.checksMax +
      (d.templateName ? ' · Format: ' + esc(d.templateName) : '') + '</summary><div class="mgrid"><div><b>Fields (60%)</b><ul>' +
      m.fieldDetail.map(x => '<li class="' + (x.s === 1 ? 'ok' : x.s ? 'warn' : 'err') + '">' + (x.s === 1 ? '✓' : x.s ? '½' : '✗') + ' ' + esc(x.name) + ' <span class="muted">(' + esc(x.why) + ')</span></li>').join('') +
      '</ul></div><div><b>Checks (40%)</b><ul>' + m.checkDetail.map(x => '<li class="' + (x.ok ? 'ok' : 'err') + '">' + (x.ok ? '✓' : '✗') + ' ' + esc(x.name) + '</li>').join('') + '</ul>' +
      '<p class="muted small">Green = 100%. Yellow = 80-99%. Red = below 80%, or wrong tax type, duplicate or a total that does not add up. Correct a value, or click its H / M / L letter to confirm it, to raise the score.</p></div></div>';
    el.open = open;
  }

  /** Supplier state, place of supply and how each was found, for the review panel. */
  function stateInfoHtml(d) {
    const f = d.f || {}, src = d.src || {}, uf = d.userFields || [];
    const row = (label, val, how) => '<div class="si-row"><span class="si-l">' + label + '</span> <b>' + val + '</b>' + (how ? ' <span class="muted">(' + how + ')</span>' : '') + '</div>';
    let h = '';
    const sc = (f.supplierGstin || '').slice(0, 2);
    if (G.STATES[sc]) {
      h += row('Supplier state:', esc(G.STATES[sc]) + ' (' + sc + ')', 'from GSTIN ' + esc(f.supplierGstin));
      const how = uf.includes('supplierGstin') ? 'typed or checked by the reviewer' : src.supplierGstin;
      if (how) h += '<div class="si-sub muted">Supplier GSTIN: ' + esc(how) + '</div>';
    } else h += row('Supplier state:', 'not known', 'there is no valid supplier GSTIN');
    if (f.posCode) h += row('Place of supply:', esc(G.STATES[f.posCode] || '') + ' (' + esc(f.posCode) + ')', uf.includes('posCode') ? (src.posCode && src.posCodeValue === f.posCode ? 'from ' + esc(src.posCode) + ', and confirmed by the reviewer' : 'chosen by the reviewer') : (src.posCode ? 'from ' + esc(src.posCode) : ''));
    else h += row('Place of supply:', 'not known', 'not printed and could not be worked out');
    if (d.kind === 'Sale' && !f.recipientGstin) h += row('Recipient GSTIN:', esc(B2C_TEXT), '');
    if (G.STATES[sc] && f.posCode) {
      const special = f.supplyType === 'SEZ' || f.supplyType === 'Export';
      h += '<div class="si-res">' + (special ? f.supplyType + ' supply → <b>IGST</b> is correct.'
        : sc !== f.posCode ? 'Different states (inter-state) → <b>IGST</b> is correct.'
          : 'Same state (intra-state) → <b>CGST + SGST</b> is correct.') + '</div>';
    }
    return h;
  }  function displayVal(inv, k) {
    const f = inv.f;
    if (k === 'kind') return inv.kind;
    if (k === 'docType') return inv.docType;
    if (k === 'itcEligible') return inv.itcEligible || '';
    if (k === 'tds') { const t = inv.tds; return !t || !t.decision ? '' : t.decision === 'Y' ? 'Deduct ₹' + G.inr(t.amount) + ' u/s 393(1) Sl. ' + t.section + ' @ ' + t.rate + '% on ₹' + G.inr(t.base) : 'Not deducted'; }
    if (k === 'reviewNote') return inv.reviewNote || '';
    if (k === 'invoiceDate') return G.showDate(f.invoiceDate);
    if (k === 'origInvDate') return G.showDate(f.origInvDate || '');
    if (k === 'posCode') return f.posCode ? (G.STATES[f.posCode] || '') + ' (' + f.posCode + ')' : '';
    if (k === 'hsn') return (f.hsnList || []).join(', ');
    if (k === 'roundOff' || k === 'total') return f[k] === null || f[k] === undefined ? '' : G.inr(f[k]);
    if (k === 'rates') return (inv.rates || []).map(r => (r.rate === '' ? '?' : r.rate) + '%: ' + G.inr(r.taxable) + ' / C ' + G.inr(r.cgst) + ' S ' + G.inr(r.sgst) + ' I ' + G.inr(r.igst) + (r.cess ? ' Cess ' + G.inr(r.cess) : '')).join('; ');
    return f[k] === null || f[k] === undefined ? '' : String(f[k]);
  }

  if ($('#supFmt')) $('#supFmt').addEventListener('click', e => { const b = e.target.closest('[data-supopen]'); if (b) { listIds = sortInv(invoices).map(i => i.id); openReview(b.dataset.supopen); } });
  function openReview(id) {
    const i = listIds.indexOf(id);
    rv.ids = i >= 0 ? listIds.slice() : sortInv(invoices).map(x => x.id);
    loadReview(rv.ids.indexOf(id));
    $('#detail').hidden = false;
  }
  function loadReview(idx) {
    const inv = invoices.find(x => x.id === rv.ids[idx]);
    if (!inv) return;
    rv.idx = idx; rv.orig = inv; rv.draft = clone(inv); rv.dirty = false; rv.page = inv.part ? inv.part.from : 1; rv.pw = null; rv.rot = inv.viewRot || 0; rv.pendingHl = null;
    rv.draft.userFields = rv.draft.userFields || [];
    $('#dReread').hidden = !!inv.fromExcel;   // Phase 31
    rv.dateText = G.showDate(inv.f.invoiceDate);
    renderReviewForm();
    renderPreview();
    liveCheck();
    status('#dDirty', '');
    const dr = S.Drafts.get(inv.id);
    if (dr) setTimeout(() => offerRecover(dr), 50);
    // Phase 17: ask once per opening about a possible Section 17(5) block, until you decide
    else if (inv.kind === 'Purchase' && inv.itcSource !== 'user') setTimeout(() => {
      rv.itcAsked = rv.itcAsked || new Set();
      if (rv.orig !== inv || rv.itcAsked.has(inv.id) || $('#detail').hidden || document.querySelector('.sdlg')) return;
      if (!V.blockCheck(rv.draft, rules()).length) return;
      rv.itcAsked.add(inv.id); itcAsk();
    }, 400);
    $('#dPrev').disabled = idx <= 0;
    $('#dNext').disabled = idx >= rv.ids.length - 1;
    $('#dPos').textContent = 'Invoice ' + (idx + 1) + ' of ' + rv.ids.length;
  }
  async function renderPreview() {
    const inv = rv.orig;
    if (inv.fromExcel) { rv.canvas = null; $('#pager').hidden = true; excelPreview(inv); return; }   // Phase 31
    $('#dPreview').innerHTML = '<div style="color:#fff">Loading preview…</div>';
    let rec = null;
    try { rec = await S.Files.get(inv.id); } catch (e) { return rv.orig === inv && previewProblem(inv, 'damaged'); }
    if (rv.orig !== inv) return;
    if (!rec) return previewProblem(inv, 'missing');
    try {
      const r = await X.renderPreview(rec.blob, inv.isPdf, rv.page, rv.pw);
      if (rv.orig !== inv) return; // user moved on
      if (rv.rot) r.canvas = X.rotateCanvas(r.canvas, rv.rot);
      // Phase 20: one invoice of a PDF with several invoices shows only its own pages
      const lo = inv.part ? inv.part.from : 1, hi = inv.part ? Math.min(inv.part.to, r.pages) : r.pages;
      rv.canvas = r.canvas; rv.pages = hi; rv.pageLo = lo;
      $('#dPreview').innerHTML = ''; $('#dPreview').appendChild(r.canvas);
      $('#pager').hidden = hi - lo < 1; $('#pgNo').textContent = rv.page - lo + 1; $('#pgCount').textContent = hi - lo + 1;
      applyZoom();
      if (imgIssue[inv.id]) { delete imgIssue[inv.id]; renderInvoices(); }
      if (rv.pendingHl) { const k = rv.pendingHl; rv.pendingHl = null; setTimeout(() => highlightField(k), 30); }
    } catch (e) {
      if (rv.orig !== inv) return;
      if (e && e.name === 'PasswordException') return previewLocked(inv, e.code === 2);
      let ok = false;
      try { ok = looksRight(new Uint8Array(await rec.blob.slice(0, 1024).arrayBuffer()), inv); } catch (x) { ok = false; }
      previewProblem(inv, ok ? 'nopreview' : 'damaged');
    }
  }
  /** The original cannot be shown: say why, mark it IMAGE MISSING and offer "Re-attach original file". */
  function previewProblem(inv, code) {
    imgIssue[inv.id] = { code };
    rv.canvas = null; $('#pager').hidden = true;
    $('#dPreview').innerHTML = '<div class="img-miss"><span class="pill err">IMAGE MISSING</span><p><b>' + esc(IMG_TEXT[code]) + '</b></p>' +
      '<p>File name when uploaded: <b>' + esc(inv.fileName) + '</b></p><p>Find the original file on your computer and attach it again. Until then, this invoice cannot be marked Verified.</p>' +
      '<button class="btn primary" id="btnReattach">Re-attach original file</button></div>';
    $('#btnReattach').addEventListener('click', () => reattach(inv));
    renderInvoices();
  }
  function previewLocked(inv, wrong) {
    rv.canvas = null; $('#pager').hidden = true;
    $('#dPreview').innerHTML = '<div class="img-miss"><p><b>This PDF is locked with a password.</b></p>' + (wrong ? '<p class="bad-t">The password typed was not correct.</p>' : '') +
      '<p>Type the password to view it. It is kept only while this invoice is open and is never saved.</p>' +
      '<input type="password" id="pvPw" autocomplete="off"> <button class="btn primary" id="pvPwGo">View</button></div>';
    const go = () => { rv.pw = $('#pvPw').value || null; $('#pvPw').value = ''; if (rv.pw) renderPreview(); };
    $('#pvPwGo').addEventListener('click', go);
    $('#pvPw').addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
  }
  function reattach(inv) {
    const inp = document.createElement('input');
    inp.type = 'file'; inp.accept = inv.isPdf ? '.pdf,application/pdf' : '.jpg,.jpeg,.png,image/jpeg,image/png';
    inp.addEventListener('change', async () => {
      const f = inp.files[0]; if (!f) return;
      if (inv.isPdf !== /\.pdf$/i.test(f.name) || !/\.(pdf|jpe?g|png)$/i.test(f.name)) return toast('Please choose a ' + (inv.isPdf ? 'PDF' : 'JPG or PNG') + ' file, like the original "' + inv.fileName + '".', true);
      if (f.size !== inv.fileSize && !await UI.confirm1('The file you chose ("' + f.name + '", ' + Math.round(f.size / 1024) + ' KB) is not the same size as the file first uploaded ("' + inv.fileName + '", ' + Math.round((inv.fileSize || 0) / 1024) + ' KB).\n\nIt may be a different document. Attach it anyway?', 'Attach anyway')) return;
      try {
        await S.Files.put(inv.id, f.name, f.type, f);
        const entry = { at: nowIso(), by: S.Settings.get().reviewerName || '', action: 'Original file re-attached ("' + f.name + '")' };
        const cur = invoices.find(x => x.id === inv.id) || inv;
        cur.audit = (cur.audit || []).concat([entry]);
        if (rv.draft && rv.draft.id === inv.id) rv.draft.audit = (rv.draft.audit || []).concat([entry]);
        await S.Invoices.put(cur);
        S.log('Original file re-attached (1)');
        delete imgIssue[inv.id];
        toast('Original file re-attached.');
        renderPreview(); renderInvoices();
      } catch (e) { console.error(e); toast('The file could not be attached: ' + e.message, true); }
    });
    inp.click();
  }
  function applyZoom() {
    if (!rv.canvas) return;
    if (rv.zoom === 'fit') { rv.canvas.style.width = '100%'; $('#zLevel').textContent = 'Fit'; }
    else { rv.canvas.style.width = rv.zoom + '%'; rv.canvas.style.maxWidth = 'none'; $('#zLevel').textContent = rv.zoom + '%'; }
    if (rv.zoom === 'fit') rv.canvas.style.maxWidth = '100%';
  }
  $('#zIn').addEventListener('click', () => { rv.zoom = Math.min(400, (rv.zoom === 'fit' ? 100 : rv.zoom) + 25); applyZoom(); });
  $('#zOut').addEventListener('click', () => { rv.zoom = Math.max(50, (rv.zoom === 'fit' ? 100 : rv.zoom) - 25); applyZoom(); });
  $('#zFit').addEventListener('click', () => { rv.zoom = 'fit'; applyZoom(); });
  const turnView = deg => { rv.rot = ((rv.rot || 0) + deg + 360) % 360; renderPreview(); if (rv.rot !== (rv.orig.viewRot || 0)) toast('Picture turned. If the values were read wrongly, click "Re-run OCR" to read it again this way.'); };
  $('#rotL').addEventListener('click', () => turnView(-90));
  $('#rotR').addEventListener('click', () => turnView(90));
  $('#pgPrev').addEventListener('click', () => { if (rv.page > (rv.pageLo || 1)) { rv.page--; renderPreview(); } });
  $('#pgNext').addEventListener('click', () => { if (rv.page < rv.pages) { rv.page++; renderPreview(); } });

  const conf = (inv, k) => {
    if ((inv.userFields || []).includes(k)) return '<span class="conf User" title="Entered or confirmed by you (100%)">✓</span>';
    const pc = pctOf(inv, k);
    if (pc !== null) {
      const band = pc >= 100 ? 'High' : pc >= 80 ? 'Medium' : 'Low';
      const why = pc >= 100 ? 'read exactly' : pc >= 80 ? 'please check (80-99%)' : 'doubtful, please check carefully (below 80%)';
      return '<span class="conf pct ' + band + ' confirmable" data-confirm="' + k + '" title="Confidence ' + pc + '%: ' + why + '. Click to confirm this value is correct.">' + pc + '%</span>';
    }
    const c = (k === 'posCode' ? inv.conf.posCode : inv.conf[k]) || (['kind', 'docType', 'supplyType', 'itcEligible'].includes(k) ? '' : 'Low');
    return c ? '<span class="conf ' + c + ' confirmable" data-confirm="' + k + '" title="' + c + ' confidence. Click to confirm this value is correct.">' + c[0] + '</span>' : '';
  };
  function fld(k, label, input, wide) {
    const pc = (rv.draft.userFields || []).includes(k) ? 100 : pctOf(rv.draft, k);
    const band = pc === null || pc >= 100 ? '' : pc >= 80 ? ' cf-warn' : ' cf-err';
    return '<div class="rf' + (wide ? ' wide' : '') + band + '" id="fw-' + k + '"><label for="in-' + k + '">' + label + ' ' + conf(rv.draft, k) + '</label>' + input + '<div class="fmsg"></div></div>';
  }
  const txt = (k, v, cls, ph) => '<input id="in-' + k + '" data-f="' + k + '" type="text" class="' + (cls || '') + '" value="' + esc(v) + '"' + (ph ? ' placeholder="' + esc(ph) + '"' : '') + '>';
  const sel = (k, v, opts) => '<select id="in-' + k + '" data-f="' + k + '">' + opts.map(o => { const [val, lab] = Array.isArray(o) ? o : [o, o]; return '<option value="' + esc(val) + '"' + (String(val) === String(v) ? ' selected' : '') + '>' + esc(lab) + '</option>'; }).join('') + '</select>';
  const amt = v => v === null || v === undefined || v === '' ? '' : String(G.round2(v));
  const NT_TYPES = [['Non-GST', 'Not taxable – Non-GST'], ['Exempt', 'Not taxable – Exempt'], ['Nil rated', 'Not taxable – Nil rated']];

  function renderReviewForm() {
    const d = rv.draft, f = d.f;
    $('#dTitle').textContent = (V.noteLabel(d) || (d.kind === 'Unclassified' ? 'Invoice' : d.kind)) + ' · ' + (f.invoiceNo || d.fileName);
    const stateOpts = [['', '— choose —']].concat(Object.entries(G.STATES).map(([c, n]) => [c, c + ' - ' + n]));
    const hwOpen = d.handwritten && !d.hwVerified;
    let h = '<div class="doubt-bar" id="doubtBar">' + doubtHtml(d) + '</div>' +
      '<label class="hw-tick' + (hwOpen ? ' on' : '') + '"><input type="checkbox" id="hwTick"' + (d.handwritten ? ' checked' : '') + '> This invoice is <b>handwritten</b> (fully or partly)' +
      (d.handwritten ? ' <span class="muted small">– ' + esc(d.hwSource === 'user' ? 'marked by the reviewer' : (d.hwReason || 'detected by the tool')) + (d.hwVerified ? '; verified' : '; every field must be checked') + '</span>' : '') + '</label>' +
      '<details class="matchbox" id="matchBox"></details><div class="fmtbox" id="fmtBox"></div><div id="issueBox"></div>';
    h += '<div class="kind-box kind-b-' + esc(d.kind) + '" id="kindBox">' + kindBoxHtml(d) + '</div>';
    h += '<h3>Invoice</h3><div class="rgrid">' +
      fld('kind', 'Sale or purchase', sel('kind', d.kind, ['Sale', 'Purchase', 'Unclassified'])) +
      fld('docType', 'Document type', sel('docType', d.docType, ['Tax Invoice', 'Bill of Supply', 'Export Invoice', 'Revised Invoice', 'Credit Note', 'Debit Note'])) +
      fld('invoiceNo', 'Invoice number', txt('invoiceNo', f.invoiceNo, 'mono')) +
      fld('invoiceDate', 'Invoice date', txt('invoiceDate', rv.dateText, '', 'DD-MM-YYYY')) +
      fld('posCode', 'Place of supply', sel('posCode', f.posCode || '', stateOpts)) +
      fld('supplyType', 'Supply type', sel('supplyType', f.supplyType || 'Regular', ['Regular', 'SEZ', 'Export'])) +
      fld('reverseCharge', 'Reverse charge', sel('reverseCharge', f.reverseCharge || 'No', ['No', 'Yes'])) +
      fld('hsn', 'HSN / SAC <span class="muted small">(optional; separate with commas)</span>', txt('hsn', (f.hsnList || []).join(', '), 'mono')) +
      fld('irn', 'IRN (e-invoice)', txt('irn', f.irn, 'mono small-in'), true) +
      fld('ewayBill', 'E-way bill no', txt('ewayBill', f.ewayBill, 'mono')) +
      '</div>';
    if (V.isNote(d)) {
      const o = d.linkId && invoices.find(i => i.id === d.linkId);
      h += '<h3>' + esc(V.noteLabel(d)) + '</h3><div class="note-box">' + esc(V.noteEffect(d)) + '<br>' +
        (o ? '🔗 Linked to the original invoice <a href="#" data-openinv="' + esc(o.id) + '"><b>' + esc(o.f.invoiceNo) + '</b> dated ' + esc(G.showDate(o.f.invoiceDate)) + ' (' + G.inr(o.f.total) + ')</a>'
          : d.f.origInvNo ? 'The original invoice ' + esc(d.f.origInvNo) + ' is not in the tool for this client and year (not linked).' : '<b>Original invoice reference missing.</b>') + '</div>' +
        '<div class="rgrid">' + fld('origInvNo', 'Original invoice number', txt('origInvNo', d.f.origInvNo || '', 'mono')) +
        fld('origInvDate', 'Original invoice date', txt('origInvDate', G.showDate(d.f.origInvDate || ''), '', 'DD-MM-YYYY')) +
        fld('noteReason', 'Reason (return, discount, price change…)', txt('noteReason', d.f.noteReason || ''), true) + '</div>';
    } else if ((d.noteIds || []).length) {
      h += '<div class="note-box">Notes against this invoice: ' + d.noteIds.map(id => { const n = invoices.find(i => i.id === id); return n ? '<a href="#" data-openinv="' + esc(n.id) + '">' + esc(n.docType + ' ' + (n.f.invoiceNo || '')) + ' (' + G.inr(n.f.total) + ')</a>' : ''; }).join(', ') + '</div>';
    }
    h += '<h3>Parties</h3><div class="stateinfo" id="stateInfo"></div>' +
      (f.consigneeName || f.consigneeGstin ? '<p class="muted small">Consignee (Ship To): <b>' + esc(f.consigneeName || '') + '</b> ' + esc(f.consigneeGstin || '') + ' – delivery address only; not used to decide Sale / Purchase.</p>' : '') +
      '<div class="rgrid">' +
      fld('supplierName', 'Supplier name', txt('supplierName', f.supplierName)) +
      fld('supplierGstin', 'Supplier GSTIN', txt('supplierGstin', f.supplierGstin, 'mono upper', d.kind === 'Purchase' ? 'Blank for an unregistered supplier' : '')) +
      (d.kind === 'Purchase' ? fld('supplierReg', 'Supplier registered under GST?', sel('supplierReg', V.supplierUnreg(d) ? 'URD' : 'REG', [['REG', 'Yes – registered (has GSTIN)'], ['URD', 'No – unregistered supplier (no GST, no ITC)']])) + '<div></div>' : '') +
      fld('recipientName', 'Recipient name', txt('recipientName', f.recipientName)) +
      fld('recipientGstin', 'Recipient GSTIN', txt('recipientGstin', f.recipientGstin, 'mono upper', d.kind === 'Sale' ? B2C_TEXT : 'Blank for an unregistered buyer')) +
      '</div><div id="ledgerBox"></div>';
    // Phase 22: the supplier's MSME (Udyam) registration – purchases only
    if (d.kind === 'Purchase') {
      const hasMsme = !!(f.msmeUdyam || f.msmeCategory || f.msmeActivity);
      h += '<details class="msme-sec"' + (hasMsme || !document.body.classList.contains('simple') ? ' open' : '') + '><summary><h3>Supplier MSME (Udyam)' + (hasMsme ? '' : ' <span class="muted small">– not printed on this bill (click to add)</span>') + '</h3></summary><div class="rgrid">' +
        fld('msmeUdyam', 'Udyam registration no.', txt('msmeUdyam', f.msmeUdyam || '', 'mono upper', 'Blank if the supplier is not MSME, e.g. UDYAM-MH-26-0012345')) +
        fld('msmeCategory', 'MSME category', sel('msmeCategory', f.msmeCategory || '', [['', '– not known –'], 'Micro', 'Small', 'Medium'])) +
        fld('msmeActivity', 'Activity', sel('msmeActivity', f.msmeActivity || '', [['', '– not known –'], 'Manufacturing', 'Services', 'Trading'])) +
        '</div><div id="msmeDue">' + msmeDueHtml(d) + '</div></details>';
    }
    h += '<h3>Amounts by GST rate ' + conf(d, 'taxable') + '</h3><div class="rf wide" id="fw-tax"><div class="table-wrap" style="max-height:none;margin-top:4px"><table class="tbl rates-tbl"><thead><tr><th>GST %</th><th class="r">Taxable value</th><th class="r" title="Amount on which GST is not applicable (non-GST, exempt or nil rated)">Not taxable</th><th class="r">CGST</th><th class="r">SGST</th><th class="r">IGST</th><th class="r">Cess</th><th></th></tr></thead><tbody>' +
      (d.rates || []).map((r, i) => {
        const inp = k => '<td><input data-r="' + i + '" data-k="' + k + '" value="' + esc(amt(r[k])) + '" class="num-in r"></td>';
        const del = '<td>' + (d.rates.length > 1 ? '<button class="btn small danger" data-rdel="' + i + '" title="Remove this row">✕</button>' : '') + '</td>';
        // Phase 25: a "not taxable" row – the amount sits in its own column, no GST on it
        if (r.nt) return '<tr id="fw-rate' + i + '" class="nt-row"><td><select data-r="' + i + '" data-k="nt" title="Why no GST">' + NT_TYPES.map(([v, l]) => '<option value="' + v + '"' + (r.nt === v ? ' selected' : '') + '>' + l + '</option>').join('') + '</select></td>' +
          '<td class="r muted">–</td>' + inp('taxable') + '<td class="r muted">–</td><td class="r muted">–</td><td class="r muted">–</td><td class="r muted">–</td>' + del + '</tr>';
        const noTax = Number(r.rate) === 0 && r.rate !== '' && !(Number(r.cgst) || Number(r.sgst) || Number(r.igst) || Number(r.cess));
        return '<tr id="fw-rate' + i + '"><td><input data-r="' + i + '" data-k="rate" value="' + esc(r.rate) + '" class="num-in"></td>' + inp('taxable') +
          '<td class="r">' + (noTax && Number(r.taxable) ? '<button class="btn small" data-rnt="' + i + '" title="Move this 0% amount to the Not taxable column">→ Not taxable</button>' : '<span class="muted">–</span>') + '</td>' +
          ['cgst', 'sgst', 'igst', 'cess'].map(inp).join('') + del + '</tr>';
      }).join('') +
      '</tbody><tfoot><tr><td>Total</td><td class="r" id="sum-taxable"></td><td class="r" id="sum-nontax"></td><td class="r" id="sum-cgst"></td><td class="r" id="sum-sgst"></td><td class="r" id="sum-igst"></td><td class="r" id="sum-cess"></td><td></td></tr></tfoot></table></div>' +
      '<button class="btn small" id="addRate" style="margin-top:6px">+ Add a GST rate row</button> <button class="btn small" id="addNt" style="margin-top:6px" title="An amount on which GST is not applicable (non-GST, exempt or nil rated)">+ Add a Not taxable amount</button><div class="fmsg"></div></div>';
    h += '<div class="rgrid">' +
      fld('roundOff', 'Round-off', txt('roundOff', amt(f.roundOff), 'r')) +
      fld('total', 'Invoice total (as printed)', txt('total', amt(f.total), 'r')) +
      '</div><div class="calc" id="calcLine"></div>';
    if (d.kind === 'Purchase') {
      // Phase 25: fixed asset (capital goods) purchase – chosen by you
      const fa = f.fixedAsset === 'Yes';
      h += '<h3>Purchase type</h3><div class="rgrid">' +
        fld('fixedAsset', 'Fixed asset purchase?', sel('fixedAsset', fa ? 'Yes' : '', [['', 'No – normal purchase / expense'], ['Yes', 'Yes – fixed asset (capital goods)']])) +
        (fa ? fld('assetLedger', 'Asset ledger in Tally <span class="muted small">(e.g. Computers, Plant &amp; Machinery)</span>', '<input id="in-assetLedger" data-f="assetLedger" list="tallyLedgerList" value="' + esc(f.assetLedger || '') + '" placeholder="Blank = use the Fixed Asset ledger mapping">') : '<div></div>') +
        '</div>' + (fa ? '<div class="muted small fa-note">The amount goes to the asset ledger in Tally (not to Purchase) and is listed in the "Fixed Assets" sheet of the register. ITC on capital goods is normally allowed – but not if depreciation is claimed on the GST part (Section 16(3)), or if Section 17(5) blocks it (e.g. motor car, building).</div>' : '');
      h += '<h3>Input tax credit</h3><div class="rgrid">' +
        fld('itcEligible', 'ITC eligible?', sel('itcEligible', d.itcEligible || 'Y', [['Y', 'Y - Yes, claim ITC'], ['N', 'N - No ITC']])) +
        '<div class="rf"><label>&nbsp;</label><div class="muted small">' + (d.itcSource === 'user' ? 'Set by you.' : 'Suggested by the tool. Choose Y or N to confirm.') + '</div></div></div>';
      // Phase 17: Section 17(5) blocked credit
      const bc = V.blockCheck(d, rules());
      if (bc.length) h += '<div class="itc175 ' + (d.itcBlock ? 'done' : '') + '">' +
        (d.itcBlock ? '✔ Section 17(5) checked: <b>' + (d.itcBlock.decided === 'blocked' ? 'Blocked – no ITC (GST is added to the cost in Tally)' : 'Not blocked – ITC claimed') + '</b>'
          : '⚠ <b>Section 17(5) block may apply:</b> ' + bc.map(b => esc(b.rule.clause) + ' ' + esc(b.rule.title)).join('; ') + '. Please decide.') +
        ' <button class="btn small" id="itc175Btn" type="button">Check Section 17(5)</button></div>';
      // Phase 26: TDS on this bill (Income-tax Act 2025, section 393)
      h += '<div id="tdsBox">' + tdsBoxHtml(d) + '</div>';
    }
    if (d.items && d.items.length) {
      h += '<details class="raw"><summary>Line items read from the invoice (' + d.items.length + ')</summary><div class="table-wrap" style="max-height:260px"><table class="tbl"><thead><tr><th>Description</th><th>HSN</th><th class="r">Qty</th><th>Unit</th><th class="r">Rate</th><th class="r">Discount</th><th class="r">Taxable</th><th class="r">GST %</th></tr></thead><tbody>' +
        d.items.map(it => '<tr><td>' + esc(it.description) + '</td><td class="mono">' + esc(it.hsn) + '</td><td class="r">' + esc(it.qty ?? '') + '</td><td>' + esc(it.unit) + '</td><td class="r">' + G.inr(it.rate) + '</td><td class="r">' + (it.discount ? G.inr(it.discount) : '') + '</td><td class="r">' + G.inr(it.taxable) + '</td><td class="r">' + (it.gstRate ?? '') + '</td></tr>').join('') + '</tbody></table></div></details>';
    }
    // review
    const s = S.Settings.get();
    h += '<h3>Review</h3><div class="review-box">' +
      (d.reviewed ? '<div class="msg good">✓ Reviewed by <b>' + esc(d.reviewed.by) + '</b> on ' + esc(showDT(d.reviewed.at)) + '. <button class="btn small" id="unReview">Remove review</button></div>' : '<div class="muted">Not reviewed yet.</div>') +
      finalHtml(d) +
      '<div class="rgrid">' +
      '<div class="rf"><label for="rvName">Reviewer name</label><input id="rvName" type="text" value="' + esc(s.reviewerName || '') + '" placeholder="Your name"></div>' +
      '<div class="rf wide"><label for="in-reviewNote">Review note (optional)</label><textarea id="in-reviewNote" data-f="reviewNote" rows="2" placeholder="e.g. Confirmed with client; supplier to issue corrected invoice">' + esc(d.reviewNote || '') + '</textarea></div>' +
      '</div></div>';
    if (d.notes && d.notes.length) h += '<details class="raw"><summary>Notes from reading the file (' + d.notes.length + ')</summary><ul class="small">' + d.notes.map(n => '<li>' + esc(n) + '</li>').join('') + '</ul></details>';
    if (d.qr) h += '<details class="raw"><summary>e-invoice QR code data</summary><pre>' + esc(JSON.stringify(d.qr, null, 2)) + '</pre></details>';
    h += '<details class="raw"><summary>Text read from the file</summary><pre>' + esc(d.rawText || '(no text)') + '</pre></details>';
    h += '<details class="raw" open><summary>History of this invoice (' + (d.audit || []).length + ')</summary><table class="tbl hist"><thead><tr><th>When</th><th>Who</th><th>What</th></tr></thead><tbody>' +
      (d.audit || []).slice().reverse().map(a => '<tr><td class="nw">' + esc(showDT(a.at)) + '</td><td>' + esc(a.by || '-') + '</td><td>' + (a.field ? '<b>' + esc(a.field) + '</b> changed from "' + esc(a.old) + '" to "' + esc(a.new) + '"' : esc(a.action)) + '</td></tr>').join('') +
      '</tbody></table></details>';
    h += '<p class="muted small">File: ' + esc(G.fileLabel(d)) + ' · Read by: ' + esc(d.method) + '</p>';
    $('#dFields').innerHTML = h;
    renderFmtBox(d);
    $('#dStatus').innerHTML = statusHtml(d) + (d.reviewed ? ' <span class="pill ok">✓ Reviewed</span>' : '');
    $('#dReview').textContent = hwOpen ? '✓ I have verified this invoice' : '✓ Save & Mark Verified';
    $('#dReview').title = hwOpen ? 'Handwritten: only after you have compared every field with the original (Alt+R)' : 'Save, mark as verified (reviewed) and open the next invoice not yet verified (Alt+R)';
  }
  // ---- Sale / Purchase box (Requirements 5 & 6)
  function kindBoxHtml(d) {
    const word = { Sale: 'SALES', Purchase: 'PURCHASE', Unclassified: 'UNCLASSIFIED' }[d.kind] || d.kind;
    const btn = k => '<button class="btn small kbtn kind-' + k + (d.kind === k ? ' on' : '') + '" data-setkind="' + k + '">' + k + '</button>';
    return '<div><span class="kind-badge kind-' + esc(d.kind) + '">' + word + '</span>' +
      (d.kindSub === 'Branch' ? ' <span class="pill warn">Branch / stock transfer</span>' : d.kindSub === 'RCM' ? ' <span class="pill info">RCM self invoice</span>' : d.kindSub === 'Other registration' ? ' <span class="pill warn">Same PAN, different GSTIN</span>' : '') +
      (d.kindConf ? ' <span class="conf ' + esc(d.kindConf) + '">' + esc(d.kindConf) + '</span>' : '') +
      ' <span class="kbtns">Change: ' + btn('Sale') + btn('Purchase') + btn('Unclassified') + '</span></div>' +
      '<div class="small kind-why" title="' + esc(d.kindWhy || (rv.orig && rv.orig.kindWhy) || '') + '">' + esc(d.kindWhy || (rv.orig && rv.orig.kindWhy) || '') + '</div>';
  }
  function setKind(k) {
    const d = rv.draft; if (!d || d.kind === k) return;
    d.kind = k; d.kindSource = 'user'; d.kindConf = 'High'; d.kindSub = '';
    d.kindWhy = ({ Sale: 'SALES', Purchase: 'PURCHASE', Unclassified: 'UNCLASSIFIED' })[k] + ' – chosen by hand (not saved yet).';
    markTouched('kind'); setDirty();
    const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck();
  }
  $('#dFields').addEventListener('click', async e => {
    const a = e.target.closest('[data-openinv]'); if (!a) return;
    e.preventDefault();
    if (!await reviewLeaveOk()) return;
    const id = a.dataset.openinv, k = rv.ids.indexOf(id);
    if (k >= 0) loadReview(k); else { rv.ids.push(id); loadReview(rv.ids.length - 1); }
  });
  $('#dFields').addEventListener('click', e => { if (e.target.closest('#itc175Btn')) { e.preventDefault(); itcAsk(); } });
  $('#dFields').addEventListener('click', e => { const b = e.target.closest('[data-setkind]'); if (b) { e.preventDefault(); setKind(b.dataset.setkind); } });
  // ---- review aids (Requirement 2.6)
  /** Doubtful fields, lowest confidence first. */
  function doubtful(d) {
    const uf = d.userFields || [];
    return V.PCT_FIELDS.map(k => [k, pctOf(d, k)]).filter(([k, v]) => v !== null && v < 100 && !uf.includes(k))
      .filter(([k]) => { const v = k === 'hsn' ? (d.f.hsnList || []).join('') : d.f[k]; return !(v === 0 && ['cgst', 'sgst', 'igst'].includes(k)); })
      .sort((a, b) => a[1] - b[1]);
  }
  function doubtHtml(d) {
    const list = doubtful(d);
    if (!list.length) return '';
    return '<b>Check these first:</b> ' + list.map(([k, v]) => '<a href="#" data-goField="' + k + '" class="' + (v < 80 ? 'dz-err' : 'dz-warn') + '">' + esc(V.PCT_LABEL[k]) + ' ' + v + '%</a>').join(' ') +
      ' <span class="muted small">(Tab moves to the next one. Click a field to see where it was read on the invoice.)</span>';
  }
  function fieldEl(k) {
    if (['taxable', 'cgst', 'sgst', 'igst'].includes(k)) return document.querySelector('#dFields input[data-r="0"][data-k="' + k + '"]');
    return document.getElementById('in-' + k);
  }
  function focusField(k) { const el = fieldEl(k); if (el) { el.scrollIntoView({ block: 'center' }); el.focus(); } }
  const keyOfEl = el => !el ? null : el.dataset && el.dataset.k && ['taxable', 'cgst', 'sgst', 'igst'].includes(el.dataset.k) ? el.dataset.k : (el.id && el.id.startsWith('in-') ? el.id.slice(3) : null);
  /** Show on the picture where a field was read. */
  // ------------------------------------------------------------ Pick from the picture (Phase 15)
  // Draw a box around a value on the invoice picture (or click it): the text is read (the PDF's own text,
  // or OCR of that part only), copied, and can be dragged into a field or sent with one click.
  const GST_PORTAL = 'https://services.gst.gov.in/services/searchtp';
  const PICK_FIELDS = [['invoiceNo', 'Invoice no.'], ['invoiceDate', 'Invoice date'], ['supplierName', 'Supplier name'], ['supplierGstin', 'Supplier GSTIN'],
    ['recipientName', 'Buyer name'], ['recipientGstin', 'Buyer GSTIN'], ['hsn', 'HSN / SAC'], ['taxable', 'Taxable value'], ['cgst', 'CGST'], ['sgst', 'SGST'],
    ['igst', 'IGST'], ['cess', 'Cess'], ['roundOff', 'Round off'], ['total', 'Invoice total']];
  const PICK_RATE = ['taxable', 'cgst', 'sgst', 'igst', 'cess', 'rate'];
  const PICK_AMT = PICK_RATE.concat(['roundOff', 'total']);
  const PICK_SUGGEST = { gstin: ['supplierGstin', 'recipientGstin'], date: ['invoiceDate'], amount: ['taxable', 'cgst', 'sgst', 'igst', 'total'], name: ['supplierName', 'recipientName'], other: ['invoiceNo', 'hsn'] };
  const PICK_DATE_RE = /([0-3]?\d[-\/. ](?:[01]?\d|[A-Za-z]{3,9})[-\/. ,']*\d{2,4}|\d{4}-\d{2}-\d{2})/;
  let pickDrag = null, pickRow = 0, pickCur = null;
  const normN = s => String(s || '').toUpperCase().replace(/PRIVATE/g, 'PVT').replace(/LIMITED/g, 'LTD').replace(/[^A-Z0-9]/g, '');
  function findGstinIn(t) {
    const u = String(t || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    for (let i = 0; i + 15 <= u.length; i++) { const c = u.slice(i, i + 15); if (G.checkGstin(c).ok) return c; }
    for (let i = 0; i + 15 <= u.length; i++) { const r = X.repairGstin(u.slice(i, i + 15)); if (r && G.checkGstin(r).ok) return r; }
    return '';
  }
  function pickKind(t) {
    t = String(t || '').trim();
    if (findGstinIn(t)) return 'gstin';
    if (PICK_DATE_RE.test(t) && G.parseDate(t.match(PICK_DATE_RE)[1].replace(/\./g, '-'))) return 'date';
    if (/^(rs\.?|inr|₹)?\s*-?[\d,]+(\.\d{1,2})?\s*(\/-)?$/i.test(t) && /\d/.test(t) && (/[.,]/.test(t) || t.replace(/\D/g, '').length >= 3)) return 'amount';
    if (/[A-Za-z]{3}/.test(t) && !/\d{3}/.test(t)) return 'name';
    return 'other';
  }
  const stripName = t => {
    for (let i = 0; i < 2; i++) t = t.replace(/^(m\/s\.?|messrs\.?)\s*/i, '')
      .replace(/^(bill(ed)?\s*to|ship(ped)?\s*to|sold\s*by|details\s+of\s+(buyer|receiver|consignee|supplier)[^:]*|buyer|consignee|seller|supplier|vendor|party(\s+name)?|name)\s*(\([^)]*\))?\s*[:\-]\s*/i, '')
      .replace(/^(bill(ed)?\s*to|ship(ped)?\s*to|sold\s*by)\s+/i, '');
    return t.replace(/^[:\-,\s]+|[,:\-\s]+$/g, '').trim();
  };
  /** Turn the picked text into the value a field needs (an amount, a GSTIN, a date …). '' = nothing usable. */
  function pickClean(k, raw) {
    const t = String(raw || '').replace(/\s+/g, ' ').trim();
    if (!t) return '';
    if (k === 'rate') { const m = t.match(/(\d+(?:\.\d+)?)\s*%/) || t.match(/\d+(?:\.\d+)?/); return m ? m[1] || m[0] : ''; }
    if (PICK_AMT.includes(k)) {
      const toks = t.replace(/\d+(?:\.\d+)?\s*%/g, ' ').replace(/(\d)\s+(?=\d{3}\b)/g, '$1').match(/-?\d[\d,]*(?:\.\d+)?/g) || [];
      if (!toks.length) return '';
      const n = G.num(toks[toks.length - 1]);
      return n === null ? '' : (Math.round(n * 100) / 100).toFixed(2);
    }
    if (k === 'supplierGstin' || k === 'recipientGstin') return findGstinIn(t) || t.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 15);
    if (k === 'invoiceDate' || k === 'origInvDate') { const m = t.match(PICK_DATE_RE); if (!m) return ''; const iso = G.parseDate(m[1].replace(/\./g, '-')); return iso ? G.showDate(iso) : m[1]; }
    if (k === 'invoiceNo' || k === 'origInvNo') {
      const r = t.replace(/^(tax\s+)?(invoice|inv|bill|doc(ument)?|voucher|credit\s+note|debit\s+note|cn|dn)\.?\s*(no|number|#)\.?\s*[:\-#.]?\s*/i, '').replace(/^[:#.\-\s]+/, '');
      const tok = r.split(/\s+/).find(x => /\d/.test(x)) || r.split(/\s+/)[0] || '';
      return tok.replace(/[.,;:]+$/, '');
    }
    if (k === 'hsn') return (t.match(/\b\d{4,8}\b/g) || []).join(', ');
    if (k === 'supplierName' || k === 'recipientName') return stripName(t);
    return t;
  }
  /** The input for a field. Amount fields of the tax table go to the row last used (normally the first row). */
  function pickTarget(k) {
    if (PICK_RATE.includes(k)) {
      const rows = $$('#dFields input[data-k="' + k + '"][data-r]');
      return rows.length ? (rows[Math.min(pickRow, rows.length - 1)] || rows[0]) : null;
    }
    return document.getElementById('in-' + k);
  }
  /** Put a value into a field exactly as if it was typed. meta = where it was picked (remembered for this supplier's format). */
  function applyPick(el, raw, meta, asIs) {
    const k = el && (el.dataset.f || el.dataset.k);
    if (!k || !rv.draft || el.tagName !== 'INPUT') return false;
    const v = asIs ? String(raw || '').trim() : pickClean(k, raw);
    if (!v) { toast('Nothing usable for "' + ((PICK_FIELDS.find(f => f[0] === k) || [k, k])[1]) + '" was found in: ' + String(raw).slice(0, 60), true); return false; }
    el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.classList.add('pick-flash'); setTimeout(() => el.classList.remove('pick-flash'), 1500);
    if (meta) (rv.draft.picks = rv.draft.picks || {})[k] = meta;
    if (/Gstin$|Name$/.test(k)) refreshLedgerBox(true);
    return true;
  }
  function closePick() {
    $$('#dPreview .pick-box, #dPreview .pick-chip').forEach(x => x.remove());
    pickCur = null;
  }
  /** Tally check for a picked party name or GSTIN (shown in the pop-up, before it is used). */
  function pickTallyHint(text, kind) {
    if (kind !== 'name' && kind !== 'gstin') return '';
    const st = tlStore();
    if (!st || !(st.ledgers || []).length) return '<span class="muted">Import the Tally ledger list (Client Setup) to check party names against Tally.</span>';
    const want = rv.draft && rv.draft.kind === 'Sale' ? 'Sundry Debtors' : 'Sundry Creditors';
    const party = kind === 'gstin' ? { gstin: findGstinIn(text), name: '' } : { gstin: '', name: stripName(text) };
    const m = LG.matchParty(party, st, want);
    if (m.how === 'gstin') return '<span class="led-ok">✔ In Tally:</span> <b>' + esc(m.ledger.name) + '</b> (same GSTIN)';
    let cands = (m.candidates || []).slice();
    if (kind === 'name') {
      // looser: one name contains the other ("XYZ Traders" / "XYZ Traders (Bhiwandi)")
      const n = normN(party.name);
      if (n.length >= 4) (st.ledgers || []).forEach(l => { const ln = normN(l.name); if (!cands.includes(l) && ln.length >= 4 && (ln.includes(n) || n.includes(ln))) cands.push(l); });
    }
    // the ledger that has this invoice's party GSTIN
    const d = rv.draft, pg = d ? String((d.kind === 'Sale' ? d.f.recipientGstin : d.f.supplierGstin) || '').toUpperCase() : '';
    const byG = kind === 'name' && G.checkGstin(pg).ok ? (st.ledgers || []).find(l => l.gstin === pg) : null;
    if (byG && cands.includes(byG)) return '<span class="led-ok">✔ In Tally:</span> <b>' + esc(byG.name) + '</b> (same GSTIN as this invoice\'s party)';
    const g2 = byG ? ' <span class="muted">Ledger with this invoice\'s party GSTIN: </span><b>' + esc(byG.name) + '</b>' : '';
    if (cands.length) return '<span class="led-ask">❓ Similar Tally ledger' + (cands.length > 1 ? 's' : '') + ':</span> ' + cands.slice(0, 3).map(l => '<b>' + esc(l.name) + '</b>').join(', ') + g2;
    return '<span class="led-new">➕ No Tally ledger with this name</span>' + (g2 || ' <span class="muted">(a new ledger would be created)</span>');
  }
  function placeInPreview(el, left, top) {
    const pv = $('#dPreview');
    el.style.left = Math.max(pv.scrollLeft + 4, Math.min(left, pv.scrollLeft + pv.clientWidth - el.offsetWidth - 8)) + 'px';
    el.style.top = top + 'px';
  }
  /** Phase 27: offer the handwriting reader's reading when a part of the bill is marked (setting on, reader files present) */
  const hwOn = () => S.Settings.get().hwReader !== false && !!window.HW && HW.available();
  async function runPick(req, chipLeft, chipTop) {
    const pv = $('#dPreview'), inv = rv.orig, cv = rv.canvas;
    const chip = document.createElement('div');
    chip.className = 'pick-chip';
    chip.innerHTML = '<span class="muted">Reading the marked part…</span>';
    pv.appendChild(chip); placeInPreview(chip, chipLeft, chipTop);
    let r;
    try {
      const rec = inv.isPdf && !rv.rot ? await S.Files.get(inv.id) : null;
      r = await X.pick(Object.assign({ canvas: cv, blob: rec && rec.blob, isPdf: inv.isPdf, page: rv.page, password: rv.pw, useText: !!rec, handwriting: !hwOn() ? false : (rv.draft && rv.draft.handwritten ? true : undefined) }, req));
    } catch (e) { console.error(e); chip.innerHTML = '<span class="bad-t">Could not read this part: ' + esc(e.message) + '</span> <button type="button" class="btn small" data-pclose>✕</button>'; return; }
    if (rv.orig !== inv || rv.canvas !== cv) { chip.remove(); return; }
    if (!r.text) { chip.innerHTML = 'No text found here. Draw a slightly larger box around the value, or zoom in first. <button type="button" class="btn small" data-pclose>✕</button>'; return; }
    // show exactly what was read
    $$('#dPreview .pick-box').forEach(x => x.remove());
    if (r.box) {
      const b = document.createElement('div'); b.className = 'pick-box';
      const sx = cv.clientWidth / cv.width, sy = cv.clientHeight / cv.height;
      b.style.left = (cv.offsetLeft + r.box.x0 * sx - 3) + 'px'; b.style.top = (cv.offsetTop + r.box.y0 * sy - 3) + 'px';
      b.style.width = ((r.box.x1 - r.box.x0) * sx + 6) + 'px'; b.style.height = ((r.box.y1 - r.box.y0) * sy + 6) + 'px';
      pv.appendChild(b);
    }
    const same = (rv.rot || 0) === (inv.viewRot || 0);
    const meta = r.box && same ? { p: rv.page, x0: +(r.box.x0 / cv.width).toFixed(4), y0: +(r.box.y0 / cv.height).toFixed(4), x1: +(r.box.x1 / cv.width).toFixed(4), y1: +(r.box.y1 / cv.height).toFixed(4) } : null;
    const kind = pickKind(r.text), sug = PICK_SUGGEST[kind] || [];
    pickCur = { text: r.text, meta, kind };
    try { await navigator.clipboard.writeText(r.text); } catch (e) { /* copying is a convenience only */ }
    const order = sug.concat(PICK_FIELDS.map(f => f[0]).filter(k => !sug.includes(k)));
    chip.innerHTML = '<div class="pick-head"><span class="pick-grip" draggable="true" title="Hold and drag into any field on the right">⠿ Drag</span>' +
      '<input class="pick-val" value="' + esc(r.text) + '" title="You can correct the text before using it">' +
      '<button type="button" class="btn small" data-pclose title="Close (Esc)">✕</button></div>' +
      '<div class="pick-tally">' + pickTallyHint(r.text, kind) + '</div>' +
      '<div class="pick-to">' + order.map(k => '<button type="button" class="btn small' + (sug.includes(k) ? ' primary' : '') + '" data-pto="' + k + '">' + esc(PICK_FIELDS.find(f => f[0] === k)[1]) + '</button>').join('') + '</div>' +
      (r.alt ? '<div class="pick-alt small">Other reading (' + (r.alt.via === 'handwriting reader' ? 'handwriting reader' : 'normal OCR') + '): <button type="button" class="btn small" data-palt title="Use this reading instead">' + esc(r.alt.text) + '</button></div>' : '') +
      '<div class="muted small">Copied (' + (r.via === 'pdf text' ? 'exact text from the PDF' : r.via === 'handwriting reader' ? 'read by the handwriting reader – please check it' : 'read by OCR, ' + r.conf + '% sure' + (r.hwSame ? '; the handwriting reader agrees' : '')) + '). Click a field name, drag it into a field, or press Ctrl+V in a field.</div>';
    placeInPreview(chip, chipLeft, chipTop);
    const altBtn = chip.querySelector('[data-palt]');
    if (altBtn) altBtn.addEventListener('click', async () => {
      const inp = chip.querySelector('.pick-val'), now = inp.value;
      inp.value = altBtn.textContent; altBtn.textContent = now;
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      try { await navigator.clipboard.writeText(inp.value); } catch (e) { /* convenience only */ }
    });
    chip.querySelector('.pick-val').addEventListener('input', e => {
      pickCur.text = e.target.value; pickCur.kind = pickKind(e.target.value);
      chip.querySelector('.pick-tally').innerHTML = pickTallyHint(e.target.value, pickCur.kind);
      const sg = PICK_SUGGEST[pickCur.kind] || [];
      chip.querySelectorAll('[data-pto]').forEach(b => b.classList.toggle('primary', sg.includes(b.dataset.pto)));
    });
  }
  (function () {
    const pv = $('#dPreview');
    const pvXY = (cx, cy) => { const r = pv.getBoundingClientRect(); return { x: cx - r.left - pv.clientLeft + pv.scrollLeft, y: cy - r.top - pv.clientTop + pv.scrollTop }; };
    pv.addEventListener('mousedown', e => {
      if (e.button !== 0 || !rv.canvas || e.target !== rv.canvas || $('#detail').hidden) return;
      e.preventDefault(); closePick();
      pickDrag = { sx: e.clientX, sy: e.clientY, r: rv.canvas.getBoundingClientRect(), box: null };
    });
    window.addEventListener('mousemove', e => {
      const d = pickDrag; if (!d) return;
      if (!d.box && Math.abs(e.clientX - d.sx) + Math.abs(e.clientY - d.sy) < 6) return;
      if (!d.box) { d.box = document.createElement('div'); d.box.className = 'pick-box drawing'; pv.appendChild(d.box); }
      const a = pvXY(Math.min(d.sx, e.clientX), Math.min(d.sy, e.clientY)), b = pvXY(Math.max(d.sx, e.clientX), Math.max(d.sy, e.clientY));
      Object.assign(d.box.style, { left: a.x + 'px', top: a.y + 'px', width: (b.x - a.x) + 'px', height: (b.y - a.y) + 'px' });
    });
    window.addEventListener('mouseup', e => {
      const d = pickDrag; if (!d) return;
      pickDrag = null;
      const cv = rv.canvas; if (!cv) return;
      const fx = cx => Math.max(0, Math.min(cv.width, (cx - d.r.left) * cv.width / d.r.width));
      const fy = cy => Math.max(0, Math.min(cv.height, (cy - d.r.top) * cv.height / d.r.height));
      const end = pvXY(Math.max(d.sx, e.clientX), Math.max(d.sy, e.clientY)), start = pvXY(Math.min(d.sx, e.clientX), 0);
      if (d.box) {
        const box = { x0: fx(Math.min(d.sx, e.clientX)), y0: fy(Math.min(d.sy, e.clientY)), x1: fx(Math.max(d.sx, e.clientX)), y1: fy(Math.max(d.sy, e.clientY)) };
        if (box.x1 - box.x0 < 4 || box.y1 - box.y0 < 4) { closePick(); return; }
        runPick({ box }, start.x, end.y + 8);
      } else runPick({ point: { x: fx(e.clientX), y: fy(e.clientY) } }, start.x - 40, end.y + 14);
    });
    pv.addEventListener('click', e => {
      if (e.target.closest('[data-pclose]')) { closePick(); return; }
      const b = e.target.closest('[data-pto]'); if (!b || !pickCur) return;
      const el = pickTarget(b.dataset.pto);
      if (!el) return toast('This field is not on the form for this invoice.', true);
      if (applyPick(el, pickCur.text, pickCur.meta)) { el.scrollIntoView({ block: 'center' }); closePick(); }
    });
    pv.addEventListener('dragstart', e => {
      if (!e.target.closest || !e.target.closest('.pick-grip') || !pickCur) return;
      e.dataTransfer.setData('text/plain', pickCur.text);
      e.dataTransfer.setData('application/x-im-pick', '1');
      e.dataTransfer.effectAllowed = 'copy';
    });
    const dropEl = e => e.target.closest && e.target.closest('#dFields input[data-f], #dFields input[data-r]');
    const isPick = e => [...(e.dataTransfer.types || [])].includes('application/x-im-pick');
    $('#dFields').addEventListener('dragover', e => { const el = dropEl(e); if (!el || !isPick(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; $$('#dFields .pick-over').forEach(x => x !== el && x.classList.remove('pick-over')); el.classList.add('pick-over'); });
    $('#dFields').addEventListener('dragleave', e => { const el = dropEl(e); if (el) el.classList.remove('pick-over'); });
    $('#dFields').addEventListener('drop', e => {
      const el = dropEl(e); if (!el || !isPick(e)) return;
      e.preventDefault(); el.classList.remove('pick-over');
      if (applyPick(el, e.dataTransfer.getData('text/plain') || (pickCur && pickCur.text), pickCur && pickCur.meta)) closePick();
    });
    $('#dFields').addEventListener('focusin', e => { if (e.target.dataset && e.target.dataset.r !== undefined) pickRow = +e.target.dataset.r; });
    ['zIn', 'zOut', 'zFit', 'rotL', 'rotR', 'pgPrev', 'pgNext'].forEach(id => { const b = document.getElementById(id); if (b) b.addEventListener('click', closePick); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && document.querySelector('#dPreview .pick-chip')) { e.stopPropagation(); e.preventDefault(); closePick(); } }, true);
  })();

  // ------------------------------------------------------------ Name for a GSTIN (offline) + GST portal button
  /** Name for a GSTIN from what is on this PC: Tally ledgers, the client list, earlier invoices of this client. */
  function nameForGstin(g) {
    g = String(g || '').toUpperCase();
    if (!G.checkGstin(g).ok) return null;
    const pn = (S.Settings.get().gstPortalNames || {})[g];
    if (pn && (pn.legal || pn.trade)) return { name: pn.legal || pn.trade, from: 'the GST portal (checked ' + G.showDate(String(pn.at).slice(0, 10)) + ')' + (pn.trade && pn.legal && pn.trade !== pn.legal ? '; trade name ' + pn.trade : '') };
    const st = tlStore();
    const tl = ((st && st.ledgers) || []).filter(l => l.gstin === g);
    if (tl.length) return { name: tl[0].name, from: 'the Tally ledger list' + (tl.length > 1 ? ' (' + tl.length + ' ledgers have this GSTIN)' : '') };
    const c = S.Clients.all().find(x => String(x.gstin || '').toUpperCase() === g);
    if (c) return { name: c.name, from: 'your client list' };
    const cnt = {};
    for (const i of invoices) {
      if (rv.draft && i.id === rv.draft.id) continue;
      for (const [gk, nk] of [['supplierGstin', 'supplierName'], ['recipientGstin', 'recipientName']]) {
        if (String(i.f[gk] || '').toUpperCase() === g && i.f[nk] && i.f[nk].trim()) { const n = i.f[nk].trim(); cnt[n] = (cnt[n] || 0) + (i.reviewed ? 3 : 1); }
      }
    }
    const best = Object.entries(cnt).sort((a, b) => b[1] - a[1])[0];
    return best ? { name: best[0], from: 'earlier invoices of this client' } : null;
  }
  function gstinHints() {
    if (!rv.draft) return;
    for (const k of ['supplierGstin', 'recipientGstin']) {
      const inp = document.getElementById('in-' + k); if (!inp) continue;
      let h = document.getElementById('gh-' + k);
      if (!h || h.previousElementSibling !== inp) { if (h) h.remove(); h = document.createElement('div'); h.id = 'gh-' + k; h.className = 'gst-hint'; inp.insertAdjacentElement('afterend', h); }
      const g = String(rv.draft.f[k] || '').toUpperCase(), nk = k.replace('Gstin', 'Name'), cur = String(rv.draft.f[nk] || '').trim();
      const key = g + '|' + cur + '|' + (tlStore() ? tlStore().at : '') + '|' + (((S.Settings.get().gstPortalNames || {})[g] || {}).at || '') + '|' + !!S.Settings.get().gstPortalOn + '|' + document.body.classList.contains('simple');
      if (h.dataset.key === key) continue;
      h.dataset.key = key;
      const parts = g.length < 12 ? '' : document.body.classList.contains('simple') ? gstinBadHtml(g) : gstinPartsHtml(g);
      if (!G.checkGstin(g).ok) { h.innerHTML = parts; continue; }
      const r = nameForGstin(g);
      const portal = S.Settings.get().gstPortalOn
        ? ' <button type="button" class="linkbtn" data-portal="' + esc(g) + '" data-nk="' + nk + '" title="After you type the captcha, only this GSTIN is sent to services.gst.gov.in; only the name comes back.">Check name on GST portal 🌐</button>'
        : ' <button type="button" class="linkbtn" data-portal="' + esc(g) + '" title="Copies the GSTIN and opens the GST portal Search Taxpayer page in your browser. The tool itself sends nothing.">Check on GST portal ↗</button>';
      if (!r) h.innerHTML = parts + '<span class="muted">Name for this GSTIN not found on this PC.</span>' + portal;
      else if (normN(r.name) === normN(cur)) h.innerHTML = parts + '<span class="led-ok">✔</span> <span class="muted">Same name as in ' + esc(r.from) + '.</span>' + portal;
      else h.innerHTML = parts + 'Name in ' + esc(r.from) + ': <b>' + esc(r.name) + '</b> <button type="button" class="btn small" data-usename="' + nk + '" data-name="' + esc(r.name) + '">Use this name</button>' + portal;
    }
  }
  /** Phase 24 (simple view): one short line for the wrong parts of a GSTIN only; nothing when it is correct. */
  function gstinBadHtml(g) {
    const bad = G.gstinParts(g).parts.filter(x => !x.ok);
    return bad.length ? '<div class="gst-bad">✗ ' + bad.map(x => esc(x.label) + ': ' + esc(x.note)).join(' · ') + '</div>' : '';
  }
  /** Phase 19: the GSTIN in its parts – state code · PAN · registration no. · Z · check character (wrong part in red). */
  function gstinPartsHtml(g) {
    const P = G.gstinParts(g);
    return '<div class="gst-parts">' + P.parts.map(x => '<span class="gp ' + (x.ok ? 'ok' : 'bad') + '" title="' + esc(x.label + ': ' + x.note) + '"><b class="mono">' + esc(x.value || '–') + '</b><i>' + esc(x.label) + '</i><small>' + esc(x.note) + '</small></span>').join('') + '</div>';
  }
  /**
   * Phase 23: GST portal name check inside the tool (only when switched on in Settings).
   * The helper on this PC loads the portal's captcha; after the user types it, ONLY the GSTIN is sent
   * to services.gst.gov.in and ONLY the legal / trade name comes back.
   */
  function portalCheck(g, nk) {
    const wrap = document.createElement('div');
    wrap.className = 'sdlg';
    wrap.innerHTML = '<div class="sdlg-box gstp" role="dialog" aria-modal="true"><h3>Check name on GST portal</h3>' +
      '<div class="sdlg-text">Only the GSTIN <b class="mono">' + esc(g) + '</b> will be sent to the official GST portal (services.gst.gov.in). Type the 6 digits shown in the picture and click <b>Search</b>.</div>' +
      '<div class="gstp-cap"><img id="gpImg" alt="Captcha picture from the GST portal"><button type="button" class="btn small" id="gpNew">New captcha</button></div>' +
      '<label class="field"><span>Captcha (6 digits)</span><input id="gpCap" inputmode="numeric" maxlength="6" class="mono" autocomplete="off"></label>' +
      '<div id="gpMsg" class="field-msg"></div><div id="gpRes"></div>' +
      '<div class="sdlg-btns"><button type="button" class="btn primary" id="gpGo">Search</button><button type="button" class="btn" id="gpClose">Close</button></div></div>';
    document.body.appendChild(wrap);
    const $w = s => wrap.querySelector(s);
    let url = '', busy = false;
    const msg = (t, bad) => { $w('#gpMsg').textContent = t || ''; $w('#gpMsg').className = 'field-msg' + (bad ? ' bad' : ''); };
    const close = () => { if (url) URL.revokeObjectURL(url); document.removeEventListener('keydown', key, true); wrap.remove(); };
    const key = e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); } else if (e.key === 'Enter' && e.target.id === 'gpCap') { e.preventDefault(); search(); } };
    document.addEventListener('keydown', key, true);
    async function loadCaptcha() {
      msg('Loading the captcha from the GST portal…'); $w('#gpCap').value = '';
      try {
        const r = await fetch('/api/gstportal/captcha', { method: 'POST', headers: { 'X-Invoice-Manager': '1' }, cache: 'no-store' });
        if (r.status === 404) throw new Error('This feature needs the new helper: please close the tool window and start the tool again with "Start Tool.bat".');
        if (!r.ok || !/^image\//.test(r.headers.get('Content-Type') || '')) { const j = await r.json().catch(() => ({})); throw new Error(j.message || j.error || 'The captcha could not be loaded.'); }
        if (url) URL.revokeObjectURL(url);
        url = URL.createObjectURL(await r.blob()); $w('#gpImg').src = url; msg(''); $w('#gpCap').focus();
      } catch (e) { msg(e.message, true); }
    }
    async function search() {
      if (busy) return;
      const cap = $w('#gpCap').value.trim();
      if (!/^\d{6}$/.test(cap)) { msg('Type the 6 digits shown in the picture.', true); return; }
      busy = true; msg('Asking the GST portal…');
      try {
        const r = await fetch('/api/gstportal/search', { method: 'POST', headers: { 'X-Invoice-Manager': '1', 'Content-Type': 'application/json' }, body: JSON.stringify({ gstin: g, captcha: cap }) });
        const j = await r.json().catch(() => ({}));
        if (j.ok) {
          const all = Object.assign({}, S.Settings.get().gstPortalNames || {});
          all[g] = { legal: j.legalName || '', trade: j.tradeName || '', at: nowIso() };
          S.Settings.set({ gstPortalNames: all });
          S.log('GST portal name check done (one GSTIN sent)');
          msg('');
          // Phase 24: the name is filled in by itself (legal name; trade name if there is no legal name)
          const first = j.legalName || j.tradeName || '';
          const el = nk ? document.getElementById('in-' + nk) : null;
          if (el && first) applyPick(el, first, null, true);
          const other = j.legalName && j.tradeName && j.tradeName !== j.legalName ? j.tradeName : '';
          $w('#gpRes').innerHTML = '<div class="gstp-res"><div>✔ ' + (el && first ? 'Filled in: <b>' + esc(first) + '</b> (' + (j.legalName ? 'legal name' : 'trade name') + ')' : 'Name: <b>' + esc(first || '–') + '</b>') + '</div>' +
            (other ? '<div>Trade name: <b>' + esc(other) + '</b> <button type="button" class="btn small" data-gpuse="' + esc(other) + '">Use trade name instead</button></div>' : '') +
            '<div class="muted small">Please save the invoice.</div></div>';
          $w('#gpClose').textContent = 'Done';
          if (rv.draft) { document.querySelectorAll('.gst-hint').forEach(h => { h.dataset.key = ''; }); gstinHints(); }
          $w('#gpGo').hidden = true; $w('#gpNew').hidden = true; $w('#gpCap').closest('label').hidden = true; $w('#gpImg').hidden = true;
          if (!other) setTimeout(close, 1500);
          return;
        }
        const m = j.message || j.error || 'The check did not work.';
        if (j.error === 'captcha' || /expired/.test(j.error || '')) await loadCaptcha();
        msg(m, true);
      } catch (e) { msg('The helper on this PC did not answer: ' + e.message, true); }
      finally { busy = false; }
    }
    wrap.addEventListener('click', e => {
      if (e.target.id === 'gpClose') return close();
      if (e.target.id === 'gpNew') return loadCaptcha();
      if (e.target.id === 'gpGo') return search();
      const u = e.target.closest('[data-gpuse]');
      if (u && nk) { const el = document.getElementById('in-' + nk); if (el) applyPick(el, u.dataset.gpuse, null, true); close(); toast('Name taken from the GST portal. Please save the invoice.'); }
    });
    loadCaptcha();
  }
  async function openGstPortal(g, nk) {
    if (S.Settings.get().gstPortalOn) return portalCheck(g, nk);
    try { await navigator.clipboard.writeText(g); } catch (e) { /* the GSTIN is shown in the message as well */ }
    if (!S.Settings.get().portalInfoSeen) {
      const a = await UI.dialog('Check this GSTIN on the GST portal', 'This opens the GST portal page "Search Taxpayer" in your internet browser.\n\n' +
        '• The tool itself sends nothing to the internet.\n• The GSTIN ' + g + ' has been copied. On the portal, click in the GSTIN box and press Ctrl+V, type the captcha and click Search.\n' +
        '• Select the Legal Name (or Trade Name) shown, copy it (Ctrl+C), come back here and paste it into the name field (Ctrl+V).', [
        { label: 'Open the GST portal', value: 'go', cls: 'primary' }, { label: 'Cancel', value: 'no', cancel: true }]);
      if (a !== 'go') return;
      S.Settings.set({ portalInfoSeen: true });
    }
    window.open(GST_PORTAL, '_blank', 'noopener,noreferrer');
    S.log('GST portal "Search Taxpayer" page opened in the browser for a GSTIN check (nothing sent by the tool)');
    toast('GSTIN ' + g + ' copied. On the GST portal page, paste it with Ctrl+V.');
  }
  $('#dFields').addEventListener('click', e => {
    const u = e.target.closest('[data-usename]');
    if (u) { const el = document.getElementById('in-' + u.dataset.usename); if (el) applyPick(el, u.dataset.name, null, true); return; }
    const p = e.target.closest('[data-portal]');
    if (p) { e.preventDefault(); openGstPortal(p.dataset.portal, p.dataset.nk); }
  });

  function highlightField(k) {
    $$('#dPreview .hl-box').forEach(x => x.remove());
    const w = k && rv.orig && (rv.orig.where || {})[k];
    if (!w || !w.y || (rv.rot || 0) !== (rv.orig.viewRot || 0)) return;
    if (w.p !== rv.page) { rv.page = w.p; rv.pendingHl = k; renderPreview(); return; }
    const cv = rv.canvas, host = $('#dPreview'); if (!cv) return;
    const cw = cv.clientWidth, ch = cv.clientHeight, lh = Math.max(14, ch * 0.014);
    const x0 = w.x1 > w.x0 ? w.x0 : 0, x1 = w.x1 > w.x0 ? w.x1 : 1;
    const b = document.createElement('div');
    b.className = 'hl-box';
    b.style.left = (cv.offsetLeft + x0 * cw - 6) + 'px'; b.style.width = ((x1 - x0) * cw + 12) + 'px';
    b.style.top = (cv.offsetTop + w.y * ch - lh) + 'px'; b.style.height = (lh * 2) + 'px';
    host.appendChild(b);
    host.scrollTop = Math.max(0, cv.offsetTop + w.y * ch - host.clientHeight / 3);
  }
  $('#dFields').addEventListener('focusin', e => highlightField(keyOfEl(e.target)));
  $('#dFields').addEventListener('click', e => { const g = e.target.closest('[data-goField]'); if (g) { e.preventDefault(); focusField(g.dataset.goField); } });
  $('#dFields').addEventListener('keydown', e => {
    if (e.key !== 'Tab' || e.shiftKey || !rv.draft) return;
    const list = doubtful(rv.draft).map(x => x[0]);
    if (!list.length) return;
    const cur = keyOfEl(document.activeElement), i = list.indexOf(cur);
    const next = list[i + 1];
    if (next === undefined && i >= 0) return;   // after the last doubtful field: normal Tab
    e.preventDefault(); focusField(next === undefined ? list[0] : next);
  });
  $('#dFields').addEventListener('change', e => {
    if (e.target.id !== 'hwTick' || !rv.draft) return;
    rv.draft.handwritten = e.target.checked; rv.draft.hwSource = 'user';
    if (!e.target.checked) rv.draft.hwVerified = false;
    setDirty(); const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck();
  });

  /** Phase 17: record your Section 17(5) decision on the draft (saved with the invoice when you click Save). */
  function setItcDecision(v, bc) {
    const d = rv.draft;
    d.itcEligible = v; d.itcSource = 'user';
    bc = bc || V.blockCheck(d, rules());
    d.itcBlock = bc.length ? { decided: v === 'N' ? 'blocked' : 'allowed', codes: [...new Set(bc.map(b => b.rule.clause))], titles: bc.map(b => b.rule.clause + ' ' + b.rule.title), at: nowIso() } : null;
    markTouched('itcEligible'); setDirty();
  }
  /** Phase 17: the "Section 17(5) block may apply" pop-up. You decide; nothing is changed if you choose "Decide later". */
  async function itcAsk() {
    const d = rv.draft;
    if (!d || d.kind !== 'Purchase') return;
    const bc = V.blockCheck(d, rules());
    if (!bc.length) { toast('No Section 17(5) item was found on this purchase.'); return; }
    const text = 'This purchase may include blocked input tax credit under Section 17(5) of the CGST Act.\n\n' +
      bc.map(b => '• ' + b.rule.clause + ' – ' + b.rule.title + '\n   Found: ' + b.why.slice(0, 5).join(', ') +
        (b.items.length ? '\n   Item: ' + b.items.slice(0, 3).join('; ') : '') + '\n   ITC is still allowed when: ' + b.rule.allowed).join('\n\n') +
      '\n\nInvoice GST: ₹' + G.inr((Number(d.f.cgst) || 0) + (Number(d.f.sgst) || 0) + (Number(d.f.igst) || 0) + (Number(d.f.cess) || 0)) +
      '\n\nIf you choose "Blocked", ITC Eligible becomes N, and in Tally the GST is added to the purchase cost (no input tax ledger).' +
      '\nIf only some items of this bill are blocked, choose what fits the larger part and note it in the review note.';
    const v = await UI.dialog('Section 17(5) block may apply', text, [
      { label: 'Blocked – no ITC', value: 'N', cls: 'danger' },
      { label: 'Not blocked – claim ITC', value: 'Y' },
      { label: 'Decide later', value: '', cancel: true }
    ]);
    if (!v || rv.draft !== d) return;
    setItcDecision(v, bc);
    const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck();
    toast('Noted: ' + (v === 'N' ? 'ITC blocked under ' + d.itcBlock.codes.join(', ') : 'ITC claimed (not blocked)') + '. Click Save to keep it.');
  }
  function markTouched(k) { if (!rv.draft.userFields.includes(k)) rv.draft.userFields.push(k); }
  function setDirty() { rv.dirty = true; status('#dDirty', 'dirty'); }
  /** Safety net: keep an encrypted draft of the unsaved review changes (every 2 minutes and when the tool locks). */
  function keepDraft() {
    if (!rv.dirty || !rv.draft || !rv.orig) return null;
    return S.Drafts.put(rv.draft.id, { at: nowIso(), clientId: rv.draft.clientId, fileName: rv.draft.fileName, baseUpdatedAt: rv.orig.updatedAt || '', dateText: rv.dateText, draft: rv.draft }).then(() => true);
  }
  window.__imKeepDraft = keepDraft;
  setInterval(() => { if (!$('#detail').hidden && rv.dirty && window.Vault && Vault.isUnlocked()) keepDraft(); }, 120000);
  async function offerRecover(dr) {
    if (!rv.orig || rv.orig.id !== dr.draft.id || $('#detail').hidden) return;
    const newer = dr.baseUpdatedAt !== (rv.orig.updatedAt || '');
    const a = await UI.dialog('Recover unsaved changes?', 'Changes to "' + (dr.fileName || 'this invoice') + '" were not saved. A draft was kept on ' + showDT(dr.at) + ' (' + clock(new Date(dr.at)) + '), for example because of a power cut, a crash or the automatic lock.\n\n' +
      (newer ? 'Note: this invoice was saved again after the draft was made. Recovering puts the draft values back on screen.\n\n' : '') +
      'Recover them? Nothing is saved until you click Save.', [
      { label: 'Recover changes', value: 'rec', cls: 'primary' }, { label: 'Throw away the draft', value: 'del' }, { label: 'Decide later', value: 'later', cancel: true }]);
    if (!rv.orig || rv.orig.id !== dr.draft.id) return;
    if (a === 'rec') {
      rv.draft = clone(dr.draft); rv.draft.userFields = rv.draft.userFields || [];
      rv.dateText = dr.dateText || G.showDate(rv.draft.f.invoiceDate);
      renderReviewForm(); liveCheck(); setDirty();
      toast('Unsaved changes recovered. Check them, then click Save.');
    } else if (a === 'del') { await S.Drafts.remove(dr.draft.id); toast('The draft was thrown away.'); }
  }
  /** Before leaving the invoice (close, Previous / Next, read again …): Save / Don't save / Cancel. */
  async function reviewLeaveOk() {
    if (!rv.dirty) return true;
    const a = await UI.ask('Changes on invoice "' + ((rv.orig && rv.orig.fileName) || '') + '" are not saved.');
    if (a === 'cancel') return false;
    if (a === 'save') { await saveDraft(true); return !rv.dirty; }
    if (rv.orig) S.Drafts.remove(rv.orig.id);
    rv.dirty = false; status('#dDirty', '');
    return true;
  }
  function recomputeTotals(d) {
    const s = k => G.round2((d.rates || []).reduce((a, r) => a + (Number(r[k]) || 0), 0));
    // Phase 25: "not taxable" rows are kept apart from the taxable value
    d.f.nonGst = G.round2((d.rates || []).filter(r => r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0));
    d.f.taxable = G.round2(s('taxable') - d.f.nonGst); d.f.cgst = s('cgst'); d.f.sgst = s('sgst'); d.f.igst = s('igst'); d.f.cess = s('cess');
  }

  $('#dFields').addEventListener('input', e => {
    const t = e.target, d = rv.draft;
    if (!d) return;
    if (t.dataset.r !== undefined) {
      const r = d.rates[+t.dataset.r], k = t.dataset.k;
      if (k === 'nt') { r.nt = t.value; markTouched('rates'); setDirty(); liveCheck(); return; }
      const v = t.value.trim().replace(/%/g, '');
      r[k] = v === '' ? (k === 'rate' ? '' : 0) : (G.num(v) ?? r[k]);
      // Phase 19: CGST and SGST are always equal – typing one fills the other
      if (k === 'cgst' || k === 'sgst') {
        const o = k === 'cgst' ? 'sgst' : 'cgst'; r[o] = r[k];
        const oe = document.querySelector('#dFields input[data-r="' + t.dataset.r + '"][data-k="' + o + '"]'); if (oe) oe.value = G.inr(r[o]);
      }
      markTouched('taxable'); markTouched('rates');
      recomputeTotals(d); setDirty(); liveCheck(); return;
    }
    const k = t.dataset.f; if (!k) return;
    let v = t.value;
    if (k === 'kind') { d.kind = ''; setKind(v); return; }
    else if (k === 'docType') d.docType = v;
    else if (k === 'itcEligible') { setItcDecision(v); }
    else if (k === 'reviewNote') d.reviewNote = v;
    else if (k === 'invoiceDate') { rv.dateText = v; d.f.invoiceDate = G.parseDate(v.replace(/\./g, '-')) || ''; }
    else if (k === 'posCode') { d.f.posCode = v; d.f.placeOfSupply = G.STATES[v] || ''; }
    else if (k === 'hsn') d.f.hsnList = v.split(/[,\s]+/).map(x => x.trim()).filter(Boolean);
    else if (k === 'supplierReg') {   // Phase 24: purchase from an unregistered supplier – no GSTIN, no ITC
      d.f.supplierReg = v;
      if (v === 'URD') { if (d.f.supplierGstin) { d.f.supplierGstin = ''; markTouched('supplierGstin'); } setItcDecision('N'); }
      markTouched(k); setDirty(); const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck(); return;
    }
    else if (k === 'supplierGstin' || k === 'recipientGstin') {
      v = v.toUpperCase().replace(/\s/g, ''); d.f[k] = v;
      if (k === 'supplierGstin' && v && d.f.supplierReg === 'URD') { d.f.supplierReg = 'REG'; const sr = $('#in-supplierReg'); if (sr) sr.value = 'REG'; }
    }
    else if (k === 'msmeUdyam' || k === 'msmeCategory' || k === 'msmeActivity') {
      d.f[k] = k === 'msmeUdyam' ? (G.normUdyam(v) || v.toUpperCase().replace(/\s/g, '')) : v;
      markTouched(k); setDirty(); const box = $('#msmeDue'); if (box) box.innerHTML = msmeDueHtml(d); liveCheck(); return;
    }
    else if (k === 'origInvDate') d.f.origInvDate = G.parseDate(v.trim().replace(/\./g, '-')) || '';
    else if (k === 'roundOff' || k === 'total') { const n = G.num(v.trim()); d.f[k] = v.trim() === '' ? (k === 'roundOff' ? 0 : null) : (n === null ? d.f[k] : n); }
    else d.f[k] = v.trim();
    markTouched(k); setDirty();
    if (k === 'kind' || k === 'itcEligible' || k === 'docType' || k === 'fixedAsset') { const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; }
    liveCheck();
  });
  $('#dFields').addEventListener('change', e => { if (e.target.tagName === 'SELECT') e.target.dispatchEvent(new Event('input', { bubbles: true })); });
  $('#dFields').addEventListener('click', async e => {
    const d = rv.draft;
    const cf = e.target.closest('[data-confirm]');
    if (cf) {
      e.preventDefault();
      const k = cf.dataset.confirm;
      markTouched(k); if (k === 'taxable') markTouched('rates');
      setDirty(); const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck(); return;
    }
    if (e.target.id === 'addNt') { d.rates.push({ rate: 0, taxable: 0, cgst: 0, sgst: 0, igst: 0, cess: 0, nt: 'Non-GST' }); markTouched('rates'); setDirty(); renderReviewForm(); liveCheck(); return; }
    const rnt = e.target.closest('[data-rnt]');
    if (rnt) { const r = d.rates[+rnt.dataset.rnt]; r.nt = 'Non-GST'; r.rate = 0; markTouched('rates'); recomputeTotals(d); setDirty(); const pos = $('#dFields').scrollTop; renderReviewForm(); $('#dFields').scrollTop = pos; liveCheck(); return; }
    if (e.target.id === 'addRate') { d.rates.push({ rate: '', taxable: 0, cgst: 0, sgst: 0, igst: 0, cess: 0 }); markTouched('rates'); setDirty(); renderReviewForm(); liveCheck(); return; }
    const del = e.target.closest('[data-rdel]');
    if (del) { d.rates.splice(+del.dataset.rdel, 1); markTouched('rates'); recomputeTotals(d); setDirty(); renderReviewForm(); liveCheck(); return; }
    if (e.target.id === 'doFinal' || e.target.id === 'unFinal') { e.preventDefault(); await toggleFinal(e.target.id === 'doFinal'); return; }
    if (e.target.id === 'doNoTally' || e.target.id === 'unNoTally') { e.preventDefault(); await toggleNoTally(e.target.id === 'doNoTally'); return; }
    if (e.target.id === 'unReview') {
      if (!confirm('Remove the review mark from this invoice?')) return;
      d.reviewed = null;
      d.audit = d.audit || []; d.audit.push({ at: nowIso(), by: reviewerName(), action: 'Review mark removed' });
      if (d.finalised && !d.exported) { d.finalised = null; d.audit.push({ at: nowIso(), by: reviewerName(), action: 'Finalised status removed (review mark removed)' }); }
      setDirty(); await saveDraft(true); return;
    }
    const pi = e.target.closest('[data-goto-field]');
    if (pi) { const el = document.getElementById('fw-' + pi.dataset.gotoField); if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); const inp = el.querySelector('input,select,textarea'); if (inp) setTimeout(() => inp.focus(), 300); } }
  });

  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-addhsn]'); if (!b || !client) return;
    e.stopPropagation(); e.preventDefault();
    const codes = b.dataset.addhsn.split(',').filter(Boolean);
    const c = S.Clients.get(client.id);
    c.hsnCodes = [...new Set([...(c.hsnCodes || []), ...codes.filter(x => !/^99/.test(x))])];
    c.sacCodes = [...new Set([...(c.sacCodes || []), ...codes.filter(x => /^99/.test(x))])];
    c.history = (c.history || []).concat([{ at: nowIso(), by: reviewerName(), action: 'HSN/SAC added to the client\'s list from invoice "' + ((rv.orig && rv.orig.fileName) || '') + '": ' + codes.join(', ') }]).slice(-500);
    S.Clients.upsert(c); client = c;
    if (!formDirty) fillForm(client);
    await revalidate(); liveCheck(); renderInvoices();
    toast('Added ' + codes.join(', ') + ' to ' + client.name + '\'s HSN/SAC list.');
  }, true);
  /** Run the checks on the draft and show problems next to the fields. */
  function liveCheck() {
    try { gstinHints(); } catch (e) { console.error(e); }
    const d = rv.draft;
    const others = invoices.map(x => x.id === d.id ? d : x);
    const r = V.check(d, client, others, rules());
    d.problems = r.problems; d.status = r.status; d.match = r.match;
    $$('#dFields .rf, #dFields tr[id^=fw-rate]').forEach(el => { el.classList.remove('has-error', 'has-warning'); const m = el.querySelector('.fmsg'); if (m) m.innerHTML = ''; });
    for (const p of r.problems) {
      if (p.level === 'info') continue;
      const el = document.getElementById('fw-' + p.field) || (/^rate\d+$/.test(p.field) ? document.getElementById('fw-tax') : null) || (p.field === 'taxable' ? document.getElementById('fw-tax') : null);
      if (!el) continue;
      el.classList.add(p.level === 'error' ? 'has-error' : 'has-warning');
      const row = /^rate\d+$/.test(p.field) && document.getElementById('fw-' + p.field);
      if (row) row.classList.add(p.level === 'error' ? 'has-error' : 'has-warning');
      const m = el.querySelector('.fmsg'); if (m) m.innerHTML += '<div class="' + p.level + '" title="' + esc(p.msg) + '">' + esc(p.msg) + '</div>';
    }
    const ps = r.problems;
    const order = { error: 0, warning: 1, info: 2 };
    $('#issueBox').innerHTML = ps.length
      ? '<div class="issues"><div class="issues-head">' + (r.status === 'OK' ? 'No problems. Some notes:' : 'Please check these ' + ps.filter(x => x.level !== 'info').length + ' point(s):') + '</div><ul>' +
      ps.slice().sort((a, b) => order[a.level] - order[b.level]).map(p => '<li class="' + p.level + '" data-goto-field="' + esc(/^rate\d+$/.test(p.field) ? 'tax' : p.field) + '"><span class="lvl">' + (p.level === 'error' ? 'Error' : p.level === 'warning' ? 'Check' : 'Note') + '</span> ' + esc(p.msg) +
        (p.addCodes && p.addCodes.length ? ' <button class="btn small" data-addhsn="' + esc(p.addCodes.join(',')) + '">Add ' + esc(p.addCodes.join(', ')) + ' to the client\'s list</button>' : '') +
        ' <a href="#" class="why-link" data-why="1">How to fix?</a><div class="fix"><span class="code">' + p.code + '</span> ' + esc(V.fixFor(p.code, rv.draft, client)) + '</div></li>').join('') + '</ul></div>'
      : '<div class="msg good">✓ All GST checks passed.</div>';
    $('#dStatus').innerHTML = statusPill(r.status) + ' ' + matchCell(d) + (d.reviewed ? ' <span class="pill ok">✓ Reviewed</span>' : '');
    renderMatchBox(d);
    const si = $('#stateInfo'); if (si) si.innerHTML = stateInfoHtml(d);
    refreshLedgerBox(false);
    for (const k of ['taxable', 'cgst', 'sgst', 'igst', 'cess']) { const el = document.getElementById('sum-' + k); if (el) el.textContent = G.inr(d.f[k] || 0); }
    const ntSum = G.round2((d.rates || []).filter(r => r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0));
    { const el = document.getElementById('sum-nontax'); if (el) el.textContent = G.inr(ntSum); }
    const calc = G.round2((d.f.taxable || 0) + ntSum + (d.f.cgst || 0) + (d.f.sgst || 0) + (d.f.igst || 0) + (d.f.cess || 0) + (Number(d.f.roundOff) || 0));
    const cl = $('#calcLine');
    if (cl) cl.innerHTML = 'Taxable + ' + (ntSum ? 'not taxable + ' : '') + 'tax + cess + round-off = <b>₹' + G.inr(calc) + '</b>' + (d.f.total !== null && d.f.total !== undefined ? (Math.abs(calc - d.f.total) <= 1 ? ' <span class="pill ok">matches the total</span>' : ' <span class="pill err">differs from the total by ₹' + G.inr(Math.abs(calc - d.f.total)) + '</span>') : '');
  }

  function reviewerName() { const el = $('#rvName'); return (el && el.value.trim()) || S.Settings.get().reviewerName || ''; }

  /** Save the draft: record every changed value in the history, then re-run all checks. */
  async function saveDraft(quiet) {
    const d = rv.draft, o = rv.orig;
    if (!d) return;
    const by = reviewerName();
    if (by && by !== S.Settings.get().reviewerName) S.Settings.set({ reviewerName: by });
    const changes = [];
    for (const k of Object.keys(FIELD_LABEL)) {
      const a = displayVal(o, k), b = displayVal(d, k);
      if (a !== b) changes.push({ at: nowIso(), by, field: FIELD_LABEL[k], old: a, new: b });
    }
    if (d.kind === 'Purchase' && d.itcSource === 'user' && o.itcSource !== 'user' && !changes.some(c => c.field === FIELD_LABEL.itcEligible))
      changes.push({ at: nowIso(), by, action: 'ITC eligibility confirmed as ' + d.itcEligible });
    if (d.kind === 'Purchase' && d.itcBlock && JSON.stringify([d.itcBlock.decided, d.itcBlock.codes]) !== JSON.stringify(o.itcBlock ? [o.itcBlock.decided, o.itcBlock.codes] : null))
      changes.push({ at: nowIso(), by, action: 'Section 17(5) decision: ' + (d.itcBlock.decided === 'blocked' ? 'blocked (' + d.itcBlock.codes.join(', ') + '), ITC N, GST added to cost' : 'not blocked (checked ' + d.itcBlock.codes.join(', ') + '), ITC Y') });
    for (const k of (d.userFields || [])) {
      if ((o.userFields || []).includes(k) || !FIELD_LABEL[k] || changes.some(c => c.field === FIELD_LABEL[k])) continue;
      if (k !== 'itcEligible' && k !== 'rates' && k !== 'reviewNote') changes.push({ at: nowIso(), by, action: FIELD_LABEL[k] + ' checked and kept as "' + displayVal(d, k) + '"' });
    }
    if (!!d.handwritten !== !!o.handwritten) changes.push({ at: nowIso(), by, action: d.handwritten ? 'Marked as handwritten by the reviewer (every field must be checked)' : 'Marked as NOT handwritten by the reviewer' });
    if (!changes.length && !rv.dirty) return false;
    d.audit = (d.audit || []).concat(changes);
    const learned = rememberFixes(o, d);
    const kindLearned = d.kind !== o.kind && d.kindSource === 'user' ? learnKind(d) : '';
    if (kindLearned) setTimeout(() => toast(kindLearned), 600);
    if (learned) setTimeout(() => toast('Correction remembered: future invoices of this supplier read by OCR will use it (you still check them).'), 1200);
    const dataChanged = changes.some(c => c.field !== 'Review note');
    if (dataChanged && d.finalised && !d.exported) {
      d.finalised = null;
      d.audit.push({ at: nowIso(), by, action: 'Finalised status removed because values were changed' });
    }
    if (dataChanged && d.exported) d.audit.push({ at: nowIso(), by, action: 'Changed AFTER export to Tally: the entry in Tally is NOT updated. Correct it in Tally too.' });
    if (dataChanged && d.reviewed && o.reviewed) {
      d.reviewed = null; d.hwVerified = false;
      d.audit.push({ at: nowIso(), by, action: 'Review mark removed because values were changed after the review' });
    }
    recomputeTotals(d);
    d.updatedAt = nowIso();
    const i = invoices.findIndex(x => x.id === d.id);
    invoices[i] = d;
    await revalidate();
    await S.Invoices.put(d);
    rv.orig = d; rv.draft = clone(d); rv.dirty = false;
    S.Drafts.remove(d.id);
    status('#dDirty', 'saved', changes.length ? changes.length + ' change(s)' : '');
    const pos = $('#dFields').scrollTop;
    renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos;
    renderInvoices();
    maybeAskLearn(changes);
    if (!quiet) toast(changes.length ? 'Saved ' + changes.length + ' change(s).' : 'Saved.');
    return true;
  }

  /** Fields a person has not yet confirmed or corrected (for handwritten invoices). */
  function unchecked(d) {
    const uf = d.userFields || [];
    return V.PCT_FIELDS.filter(k => {
      const v = k === 'hsn' ? (d.f.hsnList || []).join('') : d.f[k];
      if (v === null || v === undefined || v === '' || v === 0) return false;
      if (['taxable', 'cgst', 'sgst', 'igst'].includes(k)) return !uf.includes('rates') && !uf.includes(k);
      return !uf.includes(k);
    });
  }
  /** "Corrected: Invoice number (read "1O8", corrected to "108")." from the history, for the verification entry. */
  function correctionsText(d) {
    const first = {}, last = {};
    for (const a of d.audit || []) if (a.field && a.field !== 'Review note') { if (!(a.field in first)) first[a.field] = a.old; last[a.field] = a.new; }
    const list = Object.keys(first).filter(k => first[k] !== last[k]).map(k => k + ' (read "' + first[k] + '", corrected to "' + last[k] + '")');
    return list.length ? 'Fields corrected: ' + list.join('; ') + '. ' : 'No values corrected. ';
  }
  async function markReviewed() {
    const by = reviewerName();
    if (!by) { toast('Please type your name in "Reviewer name" first.', true); const el = $('#rvName'); if (el) { el.scrollIntoView({ block: 'center' }); el.focus(); } return; }
    const d = rv.draft;
    const im = imgIssue[d.id];
    if (im) {
      await UI.dialog('Cannot mark as Verified', 'The original file of this invoice cannot be shown:\n' + IMG_TEXT[im.code] + '\n\nClick "Re-attach original file" on the left, then mark it as Verified.', [{ label: 'OK', value: true, cls: 'primary', cancel: true }]);
      return;
    }
    // Handwritten: every field must have been checked (confirmed or corrected) by a person
    if (d.handwritten && !d.hwVerified) {
      const left = unchecked(d);
      if (left.length) {
        await UI.dialog('Please check every field first', 'This invoice is handwritten. Before "I have verified this invoice", compare each field with the original and confirm it (click its %) or correct it.\n\nNot checked yet:\n• ' + left.map(k => V.PCT_LABEL[k]).join('\n• '), [{ label: 'OK', value: true, cls: 'primary', cancel: true }]);
        focusField(left[0]);
        return;
      }
    }
    const hwNow = d.handwritten && !d.hwVerified;
    const errs = (d.problems || []).filter(p => p.level === 'error');
    const warns = (d.problems || []).filter(p => p.level === 'warning' && p.code !== 'GST-31');
    if (errs.length && !confirm('This invoice still has ' + errs.length + ' error(s):\n\n- ' + errs.map(e => e.msg).join('\n- ') + '\n\nMark it as reviewed anyway? The errors will stay on the exception report.')) return;
    await saveDraft(true);
    const cur = rv.draft;
    cur.reviewed = { by, at: nowIso() };
    if (hwNow) cur.hwVerified = true;
    cur.audit = (cur.audit || []).concat([{ at: nowIso(), by, action: (hwNow ? 'Handwritten invoice: "I have verified this invoice" (every field checked). ' : '') + correctionsText(cur) + 'Marked as reviewed' + (errs.length || warns.length ? ' with ' + [errs.length ? errs.length + ' error(s)' : '', warns.length ? warns.length + ' warning(s)' : ''].filter(Boolean).join(' and ') + ' open' : '') }]);
    const i = invoices.findIndex(x => x.id === cur.id);
    invoices[i] = cur;
    await revalidate();
    await S.Invoices.put(cur);
    rv.orig = cur; rv.draft = clone(cur); rv.dirty = false;
    S.Drafts.remove(cur.id);
    renderInvoices();
    toast('Saved and marked as verified (reviewed) by ' + by + '.');
    // go to the next invoice that is not reviewed yet
    const notRev = (id, k) => k !== rv.idx && !(invoices.find(x => x.id === id) || {}).reviewed;
    let nextIdx = rv.ids.findIndex((id, k) => k > rv.idx && notRev(id, k));
    if (nextIdx < 0) nextIdx = rv.ids.findIndex(notRev);
    if (nextIdx >= 0) loadReview(nextIdx);
    else { renderReviewForm(); liveCheck(); toast('All invoices in this list are reviewed.'); }
  }

  /** Read an invoice's saved file again with the current reading rules.
      Values typed or checked by the reviewer, the review mark and the history are kept. */
  async function rereadInvoice(inv, onStep, opts) {
    if (inv.fromExcel) throw new Error('This invoice was entered from Excel, so there is no file to read again.');
    const rec = await S.Files.get(inv.id);
    if (!rec || !rec.blob) throw new Error('The original file is missing.');
    const file = new File([rec.blob], inv.fileName, { type: inv.fileType || rec.blob.type || '' });
    const read = await X.readFile(file, onStep || (() => { }), { rotate: opts && opts.rotate, pageRange: inv.part ? [inv.part.from, inv.part.to] : null });
    const p = X.parseInvoice(inv.part ? X.subRead(read, inv.part.pages) : read, client, partyMap());
    applyOcrFixes(p, client, read);
    const keep = new Set(inv.userFields || []);
    const d = clone(inv);
    d.method = read.method; d.pages = read.pages; d.ocrConf = read.ocrConf; d.qr = read.qr;
    d.f = p.f; d.conf = p.conf; d.src = p.src; d.items = p.items; d.notes = p.notes; d.rawText = p.rawText;
    d.confPct = p.confPct; d.amountWords = p.amountWords; d.source = read.source; d.pageTypes = read.pageTypes; d.where = p.where || {}; d.viewRot = read.rotate || 0;
    if (inv.hwSource !== 'user') { d.handwritten = !!p.hwReason || (!!inv.handwritten && !!inv.hwVerified); d.hwReason = p.hwReason || inv.hwReason || ''; d.hwSource = d.handwritten ? 'auto' : ''; }
    d.templateId = p.templateId || null; d.templateName = p.templateName || ''; d.templateUsed = p.templateUsed || [];
    if (p.templateId) S.Clients.upsert(client);
    if (!keep.has('docType')) d.docType = p.docType;
    if (inv.kindSource !== 'user' && !keep.has('kind')) { d.kind = p.kind; d.kindSource = 'auto'; }
    for (const k of keep) {
      if (k === 'hsn') d.f.hsnList = inv.f.hsnList;
      else if (k === 'posCode') { d.f.posCode = inv.f.posCode; d.f.placeOfSupply = inv.f.placeOfSupply; }
      else if (inv.f && k in inv.f) d.f[k] = inv.f[k];
    }
    if (keep.has('rates') || keep.has('taxable')) { d.rates = inv.rates; recomputeTotals(d); } else d.rates = p.rates;
    const by = S.Settings.get().reviewerName || '', at = nowIso();
    const changes = [];
    for (const k of Object.keys(FIELD_LABEL)) { const a = displayVal(inv, k), b = displayVal(d, k); if (a !== b) changes.push({ at, by, field: FIELD_LABEL[k], old: a, new: b }); }
    d.audit = (d.audit || []).concat([{ at, by, action: 'File read again with the updated reading rules (' + read.method + ')' + (changes.length ? '' : '. No values changed.') }], changes);
    if (changes.length && d.finalised && !d.exported) { d.finalised = null; d.audit.push({ at, by, action: 'Finalised status removed because values changed when the file was read again' }); }
    d.updatedAt = at;
    return { d, changes };
  }
  $('#dReread').addEventListener('click', async () => {
    if (!await reviewLeaveOk()) return;
    const btn = $('#dReread'); btn.disabled = true;
    try {
      const { d, changes } = await rereadInvoice(rv.orig, step => { $('#dDirty').textContent = step; }, { rotate: rv.rot || 0 });
      invoices[invoices.findIndex(x => x.id === d.id)] = d;
      await revalidate(); await S.Invoices.put(d);
      loadReview(rv.idx); renderInvoices();
      $('#dDirty').textContent = '';
      toast('File read again. ' + (changes.length ? changes.length + ' value(s) changed. See the history at the bottom.' : 'No values changed.'));
    } catch (e) { console.error(e); toast('Could not read the file again: ' + e.message, true); }
    btn.disabled = false;
  });
  $('#btnRereadAll').addEventListener('click', async () => {
    if (!client || !invoices.length) return;
    if (!confirm('Read all ' + invoices.length + ' files of ' + client.name + ' again with the latest reading rules?\n\nValues you typed or checked, review marks and the history are kept. Each change is recorded in the history.')) return;
    const btn = $('#btnRereadAll'); btn.disabled = true;
    let n = 0, changed = 0, failed = 0;
    const done = [];
    for (const inv of invoices.slice()) {
      btn.textContent = 'Reading ' + (++n) + ' of ' + invoices.length + '…';
      if (inv.fromExcel) continue;   // Phase 31: nothing to read
      try {
        const { d, changes } = await rereadInvoice(inv);
        invoices[invoices.findIndex(x => x.id === d.id)] = d; done.push(d);
        if (changes.length) changed++;
      } catch (e) { console.error(e); failed++; }
    }
    await revalidate();
    for (const d of done) await S.Invoices.put(d);
    btn.disabled = false; btn.textContent = 'Read all files again';
    renderInvoices(); updateChip();
    toast('Read ' + done.length + ' file(s) again: ' + changed + ' with changed values' + (failed ? ', ' + failed + ' could not be read' : '') + '.', !!failed);
  });

  async function go(delta) {    const n = rv.idx + delta;
    if (n < 0 || n >= rv.ids.length) return;
    if (!await reviewLeaveOk()) return;
    loadReview(n);
  }
  async function closeReview() {
    if ($('#detail').hidden) return;
    if (!await reviewLeaveOk()) return;
    $('#detail').hidden = true; rv.draft = null;
    renderInvoices();
    if ($('#view-tally').classList.contains('active')) renderTally();
    if ($('#view-registers').classList.contains('active')) renderRegister();
  }
  $('#dPrev').addEventListener('click', () => go(-1));
  $('#dNext').addEventListener('click', () => go(1));
  $('#dClose').addEventListener('click', closeReview);
  $('#dSave').addEventListener('click', () => saveDraft(false));
  $('#dSaveNext').addEventListener('click', async () => {
    await saveDraft(true);
    if (rv.dirty) return;
    toast('Saved.');
    if (rv.idx >= rv.ids.length - 1) return toast('Saved. This is the last invoice in the list.');
    loadReview(rv.idx + 1);
  });
  $('#dReview').addEventListener('click', markReviewed);
  $('#dReject').addEventListener('click', async () => {
    const inv = rv.orig; if (!inv) return;
    if (!await UI.confirm1('Reject "' + inv.fileName + '" as not an invoice?\n\nIt moves to "Not Processed" (marked Not an invoice). It will not be in the registers or the Tally export. The file is kept, and you can delete it later.', 'Reject – not an invoice', true)) return;
    const by = reviewerName() || S.Settings.get().reviewerName || '';
    const rec = await saveNp(inv.id, { name: inv.fileName, size: inv.fileSize, type: inv.fileType }, client, 'marked', '', false, Object.assign({}, inv, { hasFile: true }));
    rec.np.by = by; rec.audit.push({ at: nowIso(), by, action: 'Rejected in the review screen: not an invoice' });
    await S.Invoices.put(rec);
    S.Drafts.remove(inv.id); rv.dirty = false;
    await revalidate(); updateChip(); renderInvoices();
    const idx = rv.idx; rv.ids = rv.ids.filter(x => x !== inv.id);
    toast('Rejected: moved to Not Processed.');
    if (rv.ids.length) loadReview(Math.min(idx, rv.ids.length - 1)); else $('#detail').hidden = true;
  });
  $('#dUndo').addEventListener('click', async () => {
    if (!rv.dirty) return toast('There are no unsaved changes on this invoice.');
    if (!await UI.confirm1('Throw away the changes on this invoice that are not saved?', 'Yes, discard them', true)) return;
    if (rv.orig) S.Drafts.remove(rv.orig.id);
    loadReview(rv.idx); toast('Changes discarded. The saved values are shown again.');
  });
  $('#detail').addEventListener('click', e => { if (e.target.id === 'detail') closeReview(); });
  document.addEventListener('keydown', e => {
    if ($('#detail').hidden || document.querySelector('.sdlg')) return;
    if (e.key === 'Escape') { e.preventDefault(); closeReview(); }
    else if (e.altKey && (e.key === 'n' || e.key === 'N')) { e.preventDefault(); go(1); }
    else if (e.altKey && (e.key === 'p' || e.key === 'P')) { e.preventDefault(); go(-1); }
    else if (e.altKey && (e.key === 'r' || e.key === 'R')) { e.preventDefault(); markReviewed(); }
    else if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) { e.preventDefault(); saveDraft(false); }
  });
  window.addEventListener('beforeunload', e => {
    if (window.__imLeaving) return;
    if (rv.dirty || setupDirty()) { try { keepDraft(); } catch (x) { } e.preventDefault(); e.returnValue = ''; }
  });
  // Ctrl + S on the Client Setup page saves what was changed there
  document.addEventListener('keydown', async e => {
    if (!$('#detail').hidden || document.querySelector('.sdlg') || document.body.classList.contains('gated')) return;
    if (!((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S'))) return;
    e.preventDefault();
    if (!$('#view-setup').classList.contains('active') && !$('#view-settings').classList.contains('active')) return toast('Nothing to save on this page. Changes here are saved as you make them.');
    if (!setupDirty()) return toast('Nothing to save: all changes are already saved.');
    if (formDirty) await saveClient(); else if (mapDirty) saveMap();
    if (rulesDirty) await saveRules();
    if (firmDirty) saveFirm();
  });

  // ------------------------------------------------------------ GST check settings
  function showRules() {
    const r = rules();
    $('#setKeywords').value = r.blockedKeywords.join('\n');
    $('#setRatesOld').value = r.ratesOld.join(', ');
    $('#setRatesNew').value = r.ratesNew.join(', ');
  }
  const parseRates = s => s.split(/[,\s]+/).map(x => parseFloat(x.replace('%', ''))).filter(x => !isNaN(x) && x >= 0 && x <= 100);
  async function saveRules() {
    const kw = $('#setKeywords').value.split(/[\n,]+/).map(x => x.trim().toLowerCase()).filter(Boolean);
    const ro = parseRates($('#setRatesOld').value), rn = parseRates($('#setRatesNew').value);
    if (!ro.length || !rn.length) { toast('Please enter at least one GST rate in each box.', true); return false; }
    S.Settings.set({ rules: { blockedKeywords: [...new Set(kw)], ratesOld: ro, ratesNew: rn } });
    showRules(); await revalidate(); rulesDirty = false; status('#rulesSaved', 'saved');
    toast('Check settings saved. All invoices were checked again.');
    return true;
  }
  $('#btnSaveRules').addEventListener('click', saveRules);
  $('#btnCancelRules').addEventListener('click', () => { showRules(); rulesDirty = false; status('#rulesSaved', ''); toast('Changes cancelled.'); });
  ['#setKeywords', '#setRatesOld', '#setRatesNew'].forEach(s => $(s).addEventListener('input', () => { rulesDirty = true; status('#rulesSaved', 'dirty'); }));
  $('#btnResetRules').addEventListener('click', async () => {
    if (!await UI.confirm1('Reset the blocked-credit words and GST rates to the defaults?\n\nYour own words and rates will be replaced.', 'Reset to defaults', true)) return;
    S.Settings.set({ rules: null }); showRules(); await revalidate(); rulesDirty = false; status('#rulesSaved', 'saved');
    toast('Check settings reset to defaults.');
  });
  function renderCodeTable() {
    $('#codeTable tbody').innerHTML = Object.entries(V.CODES).map(([c, x]) => '<tr><td class="mono nw">' + c + '</td><td>' + (x.level === 'error' ? '<span class="pill err">Error</span>' : x.level === 'warning' ? '<span class="pill warn">Check</span>' : '<span class="pill info">Note</span>') + '</td><td><b>' + esc(x.title) + '</b></td><td>' + esc(x.fix) + '</td></tr>').join('');
  }
  // ------------------------------------------------------------ registers
  function renderRegister() {
    const unc = invoices.filter(i => i.kind === 'Unclassified').length;
    const errs = invoices.filter(i => i.status === 'Error' && i.kind !== 'Unclassified').length;
    const notRev = invoices.filter(i => !i.reviewed && i.kind !== 'Unclassified').length;
    let w = '';
    if (unc) w += '<div class="msg warn">' + unc + ' invoice(s) are <b>Unclassified</b> and are not in either register. Go to <a href="#" data-goto="invoices">Invoices</a> and choose Sale or Purchase for them.</div>';
    if (errs) w += '<div class="msg bad">' + errs + ' invoice(s) in the registers have errors. See the Status column.</div>';
    if (notRev) w += '<div class="msg warn">' + notRev + ' invoice(s) in the registers have not been reviewed yet.</div>';
    $('#regWarn').innerHTML = w;
    const tbl = $('#regTable');
    if (regTab === 'summary') {
      const parts = ['Sale', 'Purchase'].map(k => ({ k, rows: E.rateSummary(E.registerRows(invoices, k)) }));
      const cols = ['GST Rate (%)', 'No. of Invoices', 'Taxable Value', 'Not Taxable Value', 'CGST', 'SGST', 'IGST', 'Cess', 'Total Tax'];
      tbl.querySelector('thead').innerHTML = '<tr><th>Register</th>' + cols.map(c => '<th class="' + (cols.indexOf(c) > 1 ? 'r' : '') + '">' + c + '</th>').join('') + '</tr>';
      tbl.querySelector('tbody').innerHTML = parts.map(p => p.rows.length ? p.rows.map(r => '<tr><td>' + (p.k === 'Sale' ? 'Sales' : 'Purchases') + '</td>' + cols.map((c, i) => '<td class="' + (i > 1 ? 'r' : '') + '">' + (i > 1 ? G.inr(r[c]) : esc(r[c]) + (i === 0 && r[c] !== 'Unknown' ? '%' : '')) + '</td>').join('') + '</tr>').join('') : '<tr><td>' + (p.k === 'Sale' ? 'Sales' : 'Purchases') + '</td><td colspan="8" class="muted">No invoices</td></tr>').join('');
      tbl.querySelector('tfoot').innerHTML = '';
      return;
    }
    const rows = E.registerRows(invoices, regTab);
    if (!rows.length) {
      tbl.querySelector('thead').innerHTML = ''; tbl.querySelector('tfoot').innerHTML = '';
      tbl.querySelector('tbody').innerHTML = '<tr><td class="empty">No ' + (regTab === 'Sale' ? 'sales invoices' : regTab === 'Notes' ? 'debit / credit notes' : 'purchase invoices') + ' yet.</td></tr>';
      return;
    }
    const cols = Object.keys(rows[0]);
    const amt = E.AMT_COLS;
    tbl.querySelector('thead').innerHTML = '<tr>' + cols.map(c => '<th class="' + (amt.includes(c) ? 'r' : '') + '">' + esc(c) + '</th>').join('') + '</tr>';
    tbl.querySelector('tbody').innerHTML = rows.map(r => '<tr>' + cols.map(c => {
      let v = r[c];
      if (amt.includes(c)) return '<td class="r">' + G.inr(v) + '</td>';
      if (c === 'Date' || c === 'Original Invoice Date') v = G.showDate(v);
      if (c === 'GST Rate' && v !== '' && typeof v === 'number') v = v + '%';
      if (c === 'Status') return '<td>' + statusPill(v) + '</td>';
      return '<td' + (c === 'GSTIN' ? ' class="mono"' : '') + '>' + esc(v) + '</td>';
    }).join('') + '</tr>').join('');
    tbl.querySelector('tfoot').innerHTML = '<tr>' + cols.map(c => amt.includes(c) ? '<td class="r">' + G.inr(rows.reduce((s, r) => s + r[c], 0)) + '</td>' : '<td>' + (c === 'Party Name' ? 'TOTAL' : '') + '</td>').join('') + '</tr>';
  }
  $('#regTabs').addEventListener('click', e => {
    const c = e.target.closest('.chip'); if (!c) return;
    regTab = c.dataset.k; $$('#regTabs .chip').forEach(x => x.classList.toggle('active', x === c)); renderRegister();
  });
  /** Rows for an Excel export: all invoices, or only those shown by the Invoices page filters. */
  function exportRows(name) {
    const el = document.querySelector('input[name=' + name + ']:checked');
    return el && el.value === 'filtered' ? filteredList().filter(i => !i.np) : invoices;   // Not Processed files are never exported
  }
  function scopeInfo() {
    const n = filteredList().filter(i => !i.np).length;
    $$('.scope-info').forEach(s => { s.textContent = n === invoices.length ? '(no filters on the Invoices page: both give all ' + n + ' invoices)' : '(filtered rows: ' + n + ' of ' + invoices.length + ' invoices, as shown on the Invoices page)'; });
  }
  $$('input[name=regScope], input[name=excScope]').forEach(r => r.addEventListener('change', () => { S.Settings.set({ exportScope: r.value }); $$('input[name=regScope], input[name=excScope]').forEach(x => { x.checked = x.value === r.value; }); }));
  function dl(kind) {
    const rows = exportRows('regScope');
    if (kind === 'Notes') {
      if (!rows.some(i => V.isNote(i) && i.kind !== 'Unclassified')) return toast('There are no debit / credit notes to export' + (rows !== invoices ? ' in the filtered rows' : '') + '.', true);
      try { const n = E.downloadRegister(rows, 'Notes', client); toast('Debit / Credit Notes Register with ' + n + ' note(s) prepared. Choose where to save it.'); } catch (e) { console.error(e); toast('The Excel file could not be created: ' + e.message, true); }
      return;
    }
    if (!rows.some(i => i.kind === kind)) return toast('There are no ' + (kind === 'Sale' ? 'sales' : 'purchase') + ' invoices to export' + (rows !== invoices ? ' in the filtered rows' : '') + '.', true);
    try { const n = E.downloadRegister(rows, kind, client); toast((kind === 'Sale' ? 'Sales' : 'Purchase') + ' Register with ' + n + ' invoice(s)' + (rows !== invoices ? ' (filtered rows only)' : '') + ' prepared. Choose where to save the file.'); }
    catch (e) { console.error(e); toast('The Excel file could not be created: ' + e.message, true); }
  }
  $('#btnDlSales').addEventListener('click', () => dl('Sale'));
  $('#btnDlPurch').addEventListener('click', () => dl('Purchase'));
  $('#btnDlNotes').addEventListener('click', () => dl('Notes'));

  // ------------------------------------------------------------ Tally export
  let tallyTab = 'sales';
  function tallyOpts() {
    const s = S.Settings.get().tally || {};
    return Object.assign({}, window.Tally.DEFAULT_OPTS, s, { vt: window.Tally.vtOf(s.vt) });
  }
  function showTallyOpts() {
    const o = tallyOpts();
    $('#vtSales').value = o.vt.sales; $('#vtPurchase').value = o.vt.purchase; $('#vtSalesCN').value = o.vt.salesCN; $('#vtSalesDN').value = o.vt.salesDN; $('#vtPurchCN').value = o.vt.purchaseCN; $('#vtPurchDN').value = o.vt.purchaseDN;
    $('#tCompany').value = o.company || ''; $('#optErrors').checked = !!o.includeErrors; $('#optReviewed').checked = !!o.onlyReviewed; $('#optRepeat').checked = !!o.repeatHeader;
  }
  function saveTallyOpts() {
    const v = (id, d) => $(id).value.trim() || d;
    const D = window.Tally.DEFAULT_OPTS.vt;
    S.Settings.set({ tally: { vt: { sales: v('#vtSales', D.sales), purchase: v('#vtPurchase', D.purchase), salesCN: v('#vtSalesCN', D.salesCN), salesDN: v('#vtSalesDN', D.salesDN), purchaseCN: v('#vtPurchCN', D.purchaseCN), purchaseDN: v('#vtPurchDN', D.purchaseDN) }, company: $('#tCompany').value.trim(), includeErrors: $('#optErrors').checked, onlyReviewed: $('#optReviewed').checked, repeatHeader: $('#optRepeat').checked } });
    renderTally();
  }
  ['#vtSales', '#vtPurchase', '#vtSalesCN', '#vtSalesDN', '#vtPurchCN', '#vtPurchDN', '#tCompany'].forEach(id => $(id).addEventListener('change', saveTallyOpts));
  ['#optErrors', '#optReviewed', '#optRepeat'].forEach(id => $(id).addEventListener('change', saveTallyOpts));

  let prep = null;
  const GROUP_LABEL = { sales: 'Sales', purchase: 'Purchases', salesNotes: 'Sales credit/debit notes', purchaseNotes: 'Purchase credit/debit notes' };
  function renderTally() {
    if (!client) return;
    prep = window.Tally.prepare(invoices, client, Object.assign(tallyOpts(), { ledgers: tlStore(), imgMissing: inv => !!imgIssue[inv.id] }));
    renderStages();
    const cnt = g => prep.vouchers.filter(v => v.group === g).length;
    const errs = invoices.filter(i => (i.problems || []).some(p => p.level === 'error')).length;
    const exc = invoices.filter(i => (i.problems || []).some(p => p.level === 'error' || (p.level === 'warning' && !i.reviewed))).length;
    $('#tallyStats').innerHTML = [['Sales vouchers', cnt('sales'), 'ok'], ['Purchase vouchers', cnt('purchase'), 'ok'], ['Credit / debit notes', cnt('salesNotes') + cnt('purchaseNotes')], ['Not exported', prep.excluded.length, prep.excluded.length ? 'err' : ''], ['Missing ledger names', prep.missing.length, prep.missing.length ? 'warn' : '']]
      .map(([l, v, c]) => '<div class="stat ' + (c || '') + '"><div class="v">' + v + '</div><div class="l">' + l + '</div></div>').join('');
    let w = '';
    if (prep.missing.length) w += '<div class="msg warn">' + prep.missing.length + ' Tally ledger name(s) are missing. Fill them in below before downloading.</div>';
    if (prep.excluded.length) w += '<div class="msg bad">' + prep.excluded.length + ' invoice(s) will not be exported. See the "Not exported" tab below, or the exception report.</div>';
    const notRev = prep.vouchers.filter(v => !v.inv.reviewed).length;
    if (notRev) w += '<div class="msg warn">' + notRev + ' of the vouchers being exported are not reviewed yet.</div>';
    $('#tallyWarn').innerHTML = w;
    $('#dlSalesInfo').textContent = cnt('sales') + ' voucher(s).';
    $('#dlPurchInfo').textContent = cnt('purchase') + ' voucher(s).' + (prep.vouchers.some(v => v.group === 'purchase' && v.inv.itcEligible === 'N') ? ' Where ITC Eligible is N, the tax is added to the purchase ledger.' : '');
    $('#dlNotesInfo').textContent = cnt('salesNotes') + ' sales note(s), ' + cnt('purchaseNotes') + ' purchase note(s).';
    $('#dlNotesBox').hidden = !(cnt('salesNotes') + cnt('purchaseNotes'));
    $('#dlExcInfo').textContent = exc + ' invoice(s) with errors or unreviewed warnings' + (errs ? ' (' + errs + ' with errors)' : '') + ', plus the list of invoices not exported.';
    // missing ledgers
    $('#missingCard').hidden = !prep.missing.length;
    $('#missingTable tbody').innerHTML = prep.missing.map((m, i) => {
      const forTxt = m.category === 'Party' ? (/^\d{2}[A-Z]{5}/.test(m.key) ? 'GSTIN ' + m.key : m.key === 'B2C' ? 'Sales/purchases with no GSTIN or name' : 'Party "' + m.key + '"') : (m.key !== '' ? (/CGST|SGST/.test(m.category) ? m.key + '% (half of ' + (m.key * 2) + '%)' : m.key + '%') : '');
      return '<tr><td>' + esc(m.category) + '</td><td class="small">' + esc(forTxt) + '</td><td><input data-mi="' + i + '" list="' + (m.choices && m.choices.length ? 'mlist' + i : 'tallyLedgerList') + '" value="' + esc(m.suggestion) + '">' +
        (m.choices && m.choices.length ? '<datalist id="mlist' + i + '">' + m.choices.map(c => '<option value="' + esc(c) + '">').join('') + '</datalist>' : '') +
        (m.note ? '<div class="small ' + (m.choices && m.choices.length ? 'led-ask' : 'led-new') + '">' + esc(m.note) + '</div>' : (tlNames.size ? ledMark(m.suggestion) : '')) + '</td><td class="small">' + esc(m.context.slice(0, 4).join(', ') + (m.context.length > 4 ? ' and ' + (m.context.length - 4) + ' more' : '')) + '</td></tr>';
    }).join('');
    renderTallyPreview();
    try { renderTdsCard(); } catch (e) { console.error(e); }
    try { renderMatch(); renderEasy(); } catch (e) { console.error(e); }
  }
  function renderTallyPreview() {
    const tbl = $('#tallyTable');
    if (tallyTab === 'excluded') {
      tbl.querySelector('thead').innerHTML = '<tr><th>Sale / Purchase</th><th>Invoice No</th><th>Date</th><th class="r">Total</th><th>Why not exported</th><th>File</th></tr>';
      tbl.querySelector('tbody').innerHTML = prep.excluded.length ? prep.excluded.map(e => '<tr class="clickable-row" data-open="' + esc(e.inv.id) + '"><td>' + esc(e.inv.kind) + '</td><td class="nw">' + esc(e.inv.f.invoiceNo) + '</td><td class="nw">' + esc(G.showDate(e.inv.f.invoiceDate)) + '</td><td class="r">' + G.inr(e.inv.f.total) + '</td><td style="white-space:normal">' + esc(e.reasons.join(' ')) + '</td><td class="small">' + esc(e.inv.fileName) + '</td></tr>').join('') : '<tr><td colspan="6" class="empty">All classified invoices are exported.</td></tr>';
      return;
    }
    const vs = prep.vouchers.filter(v => v.group === tallyTab);
    const rows = window.Tally.voucherRows(vs, prep.opts);
    tbl.querySelector('thead').innerHTML = '<tr>' + window.Tally.HEADERS.map(h => '<th' + (h === 'Ledger Amount' ? ' class="r"' : '') + '>' + esc(h) + '</th>').join('') + '</tr>';
    const sd = n => { if (n === null || n === '') return ''; const d = new Date(Date.UTC(1899, 11, 30) + n * 86400000); return String(d.getUTCDate()).padStart(2, '0') + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + d.getUTCFullYear(); };
    tbl.querySelector('tbody').innerHTML = rows.length ? rows.slice(0, 300).map(r => '<tr' + (r[0] !== null ? ' class="vch-first"' : '') + '>' + r.map((c, i) => {
      if (i === 0 || i === 4) return '<td class="nw">' + sd(c) + '</td>';
      if (i === 10 && !c) return '<td><span class="pill err">Missing ledger</span></td>';
      if (i === 11) return '<td class="r">' + G.inr(c) + '</td>';
      if (i === 13) return '<td class="small"><span class="cut" style="max-width:320px" title="' + esc(c) + '">' + esc(c) + '</span></td>';
      return '<td>' + esc(c) + '</td>';
    }).join('') + '</tr>').join('') : '<tr><td colspan="14" class="empty">No ' + GROUP_LABEL[tallyTab].toLowerCase() + ' to export.</td></tr>';
  }
  $('#tallyTabs').addEventListener('click', e => {
    const c = e.target.closest('.chip'); if (!c) return;
    tallyTab = c.dataset.g; $$('#tallyTabs .chip').forEach(x => x.classList.toggle('active', x === c)); renderTallyPreview();
  });
  $('#tallyTable').addEventListener('click', e => { const tr = e.target.closest('[data-open]'); if (tr) { listIds = sortInv(invoices).map(i => i.id); openReview(tr.dataset.open); } });
  $('#btnSaveMissing').addEventListener('click', () => {
    const inputs = $$('#missingTable input[data-mi]');
    const empty = inputs.filter(i => !i.value.trim());
    if (empty.length) { empty[0].focus(); return toast('Please fill in every ledger name.', true); }
    client.mapping = client.mapping || [];
    inputs.forEach(inp => {
      const m = prep.missing[+inp.dataset.mi];
      client.mapping.push({ category: m.category, key: m.category === 'Party' ? m.key : String(m.key), ledger: inp.value.trim() });
    });
    S.Clients.upsert(client);
    mapRows = JSON.parse(JSON.stringify(client.mapping)); renderMap();
    renderTally();
    toast(inputs.length + ' ledger name(s) saved to the ledger mapping.');
  });

  // ------------------------------------------------------------ Requirement 9: Finalised entries -> Tally
  const imgMiss = inv => !!imgIssue[inv.id];
  const STAGE_CLS = { 'Draft': '', 'Needs Review': 'warn', 'Errors': 'err', 'Reviewed': 'ok', 'Finalised': 'ok', 'Exported to Tally': 'ok', 'Not for Tally': '', 'Not Processed': 'err' };
  function stagePill(i) {
    const st = window.Tally.stage(i);
    if (st === 'Finalised') return ' <span class="pill ok stage-pill" title="Finalised by ' + esc(i.finalised.by) + ' on ' + esc(showDT(i.finalised.at)) + '">FINALISED</span>' + (i.exportErr ? ' <span class="pill err stage-pill" title="' + esc(i.exportErr.msg) + '">TALLY ERROR</span>' : '');
    if (st === 'Not for Tally') return ' <span class="pill stage-pill" title="Marked by ' + esc(i.noTally.by) + ' on ' + esc(showDT(i.noTally.at)) + '">NOT FOR TALLY</span>';
    if (st === 'Exported to Tally') return ' <span class="pill ok stage-pill" title="' + esc(i.exported.method + ' on ' + showDT(i.exported.at)) + '">⇪ IN TALLY</span>';
    if (i.exportErr) return ' <span class="pill err stage-pill" title="' + esc(i.exportErr.msg) + '">TALLY ERROR</span>';
    return '';
  }
  function finalHtml(d) {
    if (d.np) return '';
    if (d.exported) return '<div class="msg good">⇪ Exported to Tally on <b>' + esc(showDT(d.exported.at)) + '</b> (' + esc(d.exported.method) + (d.exported.company ? ', company "' + esc(d.exported.company) + '"' : '') + '). Changes made here are NOT sent to Tally again unless you re-export.</div>';
    if (d.noTally) return '<div class="msg warn small">⛔ <b>Do not send to Tally</b> – marked by ' + esc(d.noTally.by) + ' on ' + esc(showDT(d.noTally.at)) + '. This invoice stays in the registers only. <button class="btn small" id="unNoTally">Remove the mark</button></div>';
    const noBtn = ' <button class="btn small" id="doNoTally" title="Keep this invoice only in the registers; it is never sent to Tally">Do not send to Tally</button>';
    const errLine = d.exportErr ? '<div class="msg bad small">Last "Send to Tally" failed on ' + esc(showDT(d.exportErr.at)) + ': ' + esc(d.exportErr.msg) + '</div>' : '';
    if (window.Tally.isFinal(d)) return errLine + '<div class="msg good">🔒 Finalised by <b>' + esc(d.finalised.by) + '</b> on ' + esc(showDT(d.finalised.at)) + ' – ready for Tally. <button class="btn small" id="unFinal">Undo Finalise</button>' + noBtn + '</div>';
    const bl = window.Tally.finalBlockers(d, { imgMissing: imgMiss });
    return errLine + (bl.length ? '<div class="muted small">Not ready to finalise: ' + esc(bl.join(' ')) + noBtn + '</div>' : '<div><button class="btn small primary" id="doFinal">🔒 Finalise (ready for Tally)</button>' + noBtn + '</div>');
  }
  /** Phase 28: keep an invoice out of Tally (registers only), or undo that. */
  async function toggleNoTally(on) {
    const by = reviewerName();
    if (!by) return toast('Please type your name in "Reviewer name" first.', true);
    if (rv.dirty) return toast('Please save your changes first.', true);
    const cur = rv.orig;
    if (on && !(await UI.confirm1('Never send this invoice to Tally? It stays in the registers and reports. You can remove the mark later.'))) return;
    cur.noTally = on ? { by, at: nowIso() } : null;
    if (on) cur.finalised = null;
    cur.audit = (cur.audit || []).concat([{ at: nowIso(), by, action: on ? 'Marked "Do not send to Tally"' : 'Mark "Do not send to Tally" removed' }]);
    invoices[invoices.findIndex(x => x.id === cur.id)] = cur;
    await S.Invoices.put(cur);
    rv.orig = cur; rv.draft = clone(cur);
    const pos = $('#dFields').scrollTop; renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos;
    renderInvoices();
    toast(on ? 'This invoice will not be sent to Tally.' : 'The invoice can be finalised and sent to Tally again.');
  }
  async function toggleFinal(on) {
    const by = reviewerName();
    if (!by) return toast('Please type your name in "Reviewer name" first.', true);
    if (rv.dirty) return toast('Please save your changes first.', true);
    const cur = rv.orig;
    if (on) {
      const bl = window.Tally.finalBlockers(cur, { imgMissing: imgMiss });
      if (bl.length) return toast('Cannot finalise: ' + bl.join(' '), true);
      cur.finalised = { by, at: nowIso(), fp: window.Tally.fingerprint(cur) };
    } else cur.finalised = null;
    cur.audit = (cur.audit || []).concat([{ at: nowIso(), by, action: on ? 'Finalised (ready for Tally)' : 'Finalised status removed by hand' }]);
    invoices[invoices.findIndex(x => x.id === cur.id)] = cur;
    await S.Invoices.put(cur);
    rv.orig = cur; rv.draft = clone(cur);
    const pos = $('#dFields').scrollTop; renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos;
    renderInvoices();
    toast(on ? 'Finalised. It can now be exported to Tally.' : 'Finalised status removed.');
  }
  function renderStages() {
    const order = ['Draft', 'Needs Review', 'Errors', 'Reviewed', 'Finalised', 'Exported to Tally', 'Not for Tally', 'Not Processed'];
    const cnt = {}; for (const i of invoices.concat(npList)) { const st = window.Tally.stage(i); cnt[st] = (cnt[st] || 0) + 1; }
    $('#stageStats').innerHTML = order.map(k => '<div class="stat ' + (cnt[k] ? STAGE_CLS[k] : '') + '"><div class="v">' + (cnt[k] || 0) + '</div><div class="l">' + k + '</div></div>').join('');
  }
  $('#btnFinaliseAll').addEventListener('click', async () => {
    if (!client) return;
    const by = reviewerName();
    if (!by) return toast('Please type your name in "Reviewer name" (review screen) first.', true);
    const open = invoices.filter(i => !i.exported && !window.Tally.isFinal(i));
    const ready = open.filter(i => !window.Tally.finalBlockers(i, { imgMissing: imgMiss }).length);
    if (!ready.length) return toast('No invoice is ready. An invoice must be reviewed (verified), have no errors, be Sale or Purchase, and have its image.', true);
    if (!(await UI.confirm1('Finalise ' + ready.length + ' reviewed invoice(s) without errors? ' + (open.length - ready.length) + ' other invoice(s) are not ready and stay as they are. Finalised invoices can be exported to Tally; changing one later removes its Finalised status.'))) return;
    for (const i of ready) {
      i.finalised = { by, at: nowIso(), fp: window.Tally.fingerprint(i) };
      i.audit = (i.audit || []).concat([{ at: nowIso(), by, action: 'Finalised (ready for Tally) – Tally Export page' }]);
      await S.Invoices.put(i);
    }
    renderTally(); renderInvoices();
    toast(ready.length + ' invoice(s) finalised.');
  });
  // ---- export preparation
  let xprep = null;
  function xOptions() {
    const dt = id => { const v = $(id).value.trim(); if (!v) return ''; const iso = G.parseDate(v); if (!iso) throw new Error('The date "' + v + '" is not valid. Use DD-MM-YYYY.'); return iso; };
    const from = dt('#xFrom'), to = dt('#xTo');
    if (from && to && from > to) throw new Error('"From date" is after "To date".');
    const types = { sales: $('#xSales').checked, purchase: $('#xPurchase').checked, cn: $('#xCN').checked, dn: $('#xDN').checked };
    if (!Object.values(types).some(Boolean)) throw new Error('Tick at least one type (Sales, Purchase, Credit Note, Debit Note).');
    const company = client.tallyCompany || tallyOpts().company || '';
    return Object.assign(tallyOpts(), { from, to, types, reexport: $('#xReexport').checked, ledgers: tlStore(), imgMissing: imgMiss, company });
  }
  function xCheck() {
    if (!client) return null;
    let o; try { o = xOptions(); } catch (e) { toast(e.message, true); return null; }
    xprep = window.Tally.exportPrep(invoices, client, o);
    const ok = xprep.rows.filter(r => r.ok), bad = xprep.rows.filter(r => !r.ok);
    const blocked = xprep.skipped.filter(s => s.blocked), done = xprep.skipped.filter(s => s.exported), noT = xprep.skipped.filter(s => s.noTally), notFinal = xprep.skipped.filter(s => !s.blocked && !s.exported && !s.noTally);
    let m = '<div class="msg ' + (ok.length ? 'good' : 'warn') + '"><b>' + ok.length + '</b> voucher(s) ready' + (xprep.masters.length ? ', plus <b>' + xprep.masters.length + '</b> new ledger(s) to be created in Tally first' + (xprep.masters.some(m => m.kind === 'ledger') ? ' (' + xprep.masters.filter(m => m.kind === 'ledger').map(m => esc(m.name)).join(', ') + ')' : '') : '') + '.' +
      (bad.length ? ' <b>' + bad.length + '</b> failed the checks and will NOT be exported.' : '') + '</div>';
    if (!o.company) m += '<div class="msg bad">The Tally company name is missing. Enter it in the client details (Client Setup, "Test connection").</div>';
    if (notFinal.length) m += '<div class="msg warn small">' + notFinal.length + ' invoice(s) in this selection are not Finalised and are left out.</div>';
    if (noT.length) m += '<div class="msg small">' + noT.length + ' invoice(s) are marked "Do not send to Tally" and are left out.</div>';
    if (bad.length && bad.some(r => r.errors.some(x => /is not in Tally/.test(x)))) m += '<div class="msg bad small">Some ledgers are not in Tally. <button class="btn small primary" data-easy-match>Match my Tally ledgers</button></div>';
    if (done.length) m += '<div class="msg warn small">' + done.length + ' invoice(s) are already exported and are left out. Tick "Re-export" only if you are sure.</div>';
    if (blocked.length) m += '<div class="msg bad small">' + blocked.length + ' invoice(s) are blocked (handwritten not verified, or image missing).</div>';
    $('#xMsg').innerHTML = m;
    $('#xWrap').hidden = false;
    $('#xTable tbody').innerHTML = xprep.rows.map(r => '<tr class="clickable-row" data-open="' + esc(r.inv.id) + '"><td>' + (r.ok ? '<span class="pill ok">OK</span>' : '<span class="pill err">NOT EXPORTED</span>') + '</td><td>' + esc(r.voucher.vchType) + '</td><td class="nw">' + esc(r.voucher.number || r.voucher.refNo) + '</td><td class="nw">' + esc(G.showDate(r.voucher.date)) + '</td><td>' + esc(r.voucher.party.ledger || '–') + (r.voucher.party.ledger ? (r.partyNew ? ' <span class="led-new">➕ new</span>' : ' <span class="led-ok">✔</span>') : '') + '</td><td class="r">' + G.inr((r.voucher.lines.find(l => l.kind === 'party') || {}).amount || 0) + '</td><td class="small">' + esc(r.errors.concat(r.warnings).join(' ')) + '</td></tr>').join('') +
      xprep.skipped.map(s => '<tr class="clickable-row muted" data-open="' + esc(s.inv.id) + '"><td><span class="pill ' + (s.blocked ? 'err' : 'warn') + '">' + (s.blocked ? 'BLOCKED' : 'SKIPPED') + '</span></td><td>' + esc(s.inv.kind + (V.isNote(s.inv) ? ' ' + s.inv.docType : '')) + '</td><td class="nw">' + esc(s.inv.f.invoiceNo) + '</td><td class="nw">' + esc(G.showDate(s.inv.f.invoiceDate)) + '</td><td></td><td class="r">' + G.inr(s.inv.f.total || 0) + '</td><td class="small">' + esc(s.why) + '</td></tr>').join('') ||
      '<tr><td colspan="7" class="empty">No invoices in this selection.</td></tr>';
    return xprep;
  }
  $('#btnXCheck').addEventListener('click', xCheck);
  $('#xMsg').addEventListener('click', e => { if (e.target.closest('[data-easy-match]')) $('#matchCard').scrollIntoView({ block: 'start' }); });
  $('#xTable').addEventListener('click', e => { const tr = e.target.closest('[data-open]'); if (tr) { listIds = sortInv(invoices).map(i => i.id); openReview(tr.dataset.open); } });
  $('#btnXXls').addEventListener('click', () => {
    const p = xCheck(); if (!p) return;
    const rows = window.Tally.previewRows(p);
    if (!rows.length) return toast('Nothing to save: no invoices in this selection.', true);
    const ws = XLSX.utils.json_to_sheet(rows); ws['!cols'] = [14, 16, 22, 12, 30, 20, 18, 14, 70, 30].map(w => ({ wch: w }));
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, 'Tally Export Preview'); G.brandWorkbook(wb, 'Tally Export Preview');
    XLSX.writeFile(wb, 'Tally Export Preview - ' + safe(client.name) + ' - ' + fileStamp() + '.xlsx');
  });
  async function markExported(rows, method, company) {
    const by = reviewerName() || S.Settings.get().reviewerName || '', at = nowIso();
    for (const r of rows) {
      const i = r.inv;
      i.exported = { at, by, method, company };
      delete i.exportErr;
      i.audit = (i.audit || []).concat([{ at, by, action: 'Exported to Tally (' + method + (company ? ', company "' + company + '"' : '') + ')' + (r.warnings.length ? ' – RE-EXPORT' : '') }]);
      await S.Invoices.put(i);
    }
  }
  function xGuard(p) {
    if (!p) return false;
    if (!p.opts.company) { toast('The Tally company name is missing. Enter it in the client details first.', true); return false; }
    if (!p.vouchers.length) { toast('No voucher passed the checks, so nothing was exported. See the list below.', true); return false; }
    return true;
  }
  $('#btnXXml').addEventListener('click', async () => {
    await fileHealth(false).catch(() => { });
    const p = xCheck(); if (!xGuard(p)) return;
    const failed = p.rows.filter(r => !r.ok).length;
    if (!(await UI.confirm1('Export ' + p.vouchers.length + ' voucher(s)' + (p.masters.length ? ' and ' + p.masters.length + ' new ledger(s)' : '') + ' to Tally XML for the company "' + p.opts.company + '"?' + (failed ? ' ' + failed + ' voucher(s) failed the checks and are left out.' : '') + ' The XML file contains confidential data: save it in a folder you choose and delete it after importing into Tally.'))) return;
    // Phase 18: TDS on service bills in this export – asked every time
    const td = await tdsAskForExport(p.rows.filter(r => r.ok));
    if (!td) return toast('Export cancelled. Nothing was saved.');
    const base = safe(client.name) + ' - ' + fileStamp();
    if (p.masters.length) {
      const nm = await UI.saveAs(new Blob([window.Tally.mastersXml2(p.masters, p.opts.company)], { type: 'application/xml' }), 'Tally Masters (import FIRST) - ' + base + '.xml');
      if (!nm) return toast('Not saved. Nothing was marked as exported.', true);
    }
    const name = await UI.saveAs(new Blob([window.Tally.vouchersXml2(p.vouchers, p.opts.company)], { type: 'application/xml' }), 'Tally Vouchers - ' + base + '.xml');
    if (!name) return toast('Not saved. Nothing was marked as exported.', true);
    const okRows = p.rows.filter(r => r.ok);
    await markExported(okRows, 'XML file', p.opts.company);
    client.history = (client.history || []).concat([{ at: nowIso(), by: reviewerName(), action: 'Tally XML exported: ' + okRows.length + ' voucher(s)' + (p.masters.length ? ', ' + p.masters.length + ' new ledger(s)' : '') }]).slice(-500);
    S.Clients.upsert(client);
    S.log('Tally XML exported (' + okRows.length + ' vouchers)');
    renderTally(); renderInvoices(); xCheck();
    let tdsMsg = '';
    if (td.mode === 'tally') {
      const t = tdsJournals(td.rows);
      const n = t.journals.length ? await tdsSaveXml(t, p.opts.company) : 0;
      tdsMsg = n > 0 ? '\n\nTDS: ' + n + ' separate journal voucher(s) saved in "Tally TDS Journals" – import it AFTER the vouchers' + (t.newLedgers.length ? ' (and the "TDS Ledgers" file before it)' : '') + '.' : n < 0 ? '\n\nTDS journals were NOT saved (you cancelled).' : '';
      if (t.problems.length) tdsMsg += '\nTDS left out: ' + t.problems.join(' ');
    } else if (td.mode === 'excel') tdsMsg = '\n\nTDS: not passed in Tally; the separate TDS list was offered as an Excel file.';
    renderTdsCard();
    await UI.dialog('XML saved', okRows.length + ' voucher(s) were saved and marked "Exported to Tally".\n\nIn TallyPrime: ' + (p.masters.length ? 'Import > Masters (the Masters file) first, then ' : '') + 'Import > Transactions (the Vouchers file).\n\nIf Tally reports an error for a voucher, correct it, tick "Re-export" and export it again.\n\nPlease DELETE the XML file(s) after the import: they contain confidential client data.' + tdsMsg, [{ label: 'OK', value: 'ok' }]);
  });
  // ---- Option B: send directly to TallyPrime on this PC
  $('#btnXSend').addEventListener('click', async () => {
    await fileHealth(false).catch(() => { });
    const p = xCheck(); if (!xGuard(p)) return;
    const port = tlPort(), co = p.opts.company;
    const okRows = p.rows.filter(r => r.ok);
    $('#xMsg').insertAdjacentHTML('afterbegin', '<div class="msg small" id="xBusy">Talking to TallyPrime on this PC…</div>');
    const busy = () => { const b = $('#xBusy'); if (b) b.remove(); };
    // 1. the right company must be open
    try {
      const c = await tallyAsk(LG.companiesXml(), port);
      if (!c.companies.some(n => n.trim().toUpperCase() === co.trim().toUpperCase())) { busy(); return toast('The company "' + co + '" is not open in the TallyPrime on this port. Open it and try again. If two TallyPrime windows are open (e.g. TallyPrime and TallyPrime Edit Log), close the one without the company.', true); }
    } catch (e) { busy(); return toast(e.message, true); }
    // 2. warn about vouchers that seem to exist already (same party + number + date)
    let exist = [];
    try {
      const dates = okRows.map(r => r.voucher.date).filter(Boolean).sort();
      const have = await tallyAsk(LG.vouchersCheckXml(co, dates[0], dates[dates.length - 1]), port);
      const keys = new Set(have.vouchers.flatMap(v => [v.number, v.reference].filter(Boolean).map(n => [v.party.trim().toUpperCase(), n.trim().toUpperCase(), v.date].join('|'))));
      exist = okRows.filter(r => keys.has(window.Tally.dupKey(r.voucher)));
    } catch (e) {
      busy();
      if (!(await UI.confirm1('The tool could not check whether these vouchers already exist in Tally (' + e.message + '). Send anyway?'))) return;
    }
    let send = okRows;
    if (exist.length) {
      const ans = await UI.dialog('Possible duplicates in Tally', exist.length + ' voucher(s) seem to exist in Tally already (same party, number and date):\n\n' + exist.slice(0, 12).map(r => '• ' + (r.voucher.number || r.voucher.refNo) + ' dated ' + G.showDate(r.voucher.date) + ' – ' + r.voucher.party.ledger).join('\n') + (exist.length > 12 ? '\n… and ' + (exist.length - 12) + ' more' : '') + '\n\nWhat should the tool do?',
        [{ label: 'Skip these, send the rest', value: 'skip' }, { label: 'Send all (may duplicate)', value: 'all' }, { label: 'Cancel', value: 'cancel', cancel: true }]);
      if (ans === 'cancel' || !ans) { busy(); return; }
      if (ans === 'skip') send = okRows.filter(r => !exist.includes(r));
    }
    if (!send.length) { busy(); return toast('Nothing left to send.', true); }
    if (!(await UI.confirm1('Send ' + send.length + ' voucher(s)' + (p.masters.length ? ' and ' + p.masters.length + ' new ledger(s)' : '') + ' to TallyPrime, company "' + co + '"? This creates entries in Tally.'))) { busy(); return; }
    // Phase 18: TDS on service bills being sent – asked every time
    const td = await tdsAskForExport(send);
    if (!td) { busy(); return toast('Sending cancelled. Nothing was sent.'); }
    // 3. new party ledgers first
    const res = { created: 0, failed: [], mastersMsg: '' };
    if (p.masters.length) {
      const need = new Set(send.filter(r => r.partyNew).map(r => r.voucher.party.ledger.toUpperCase()).concat(send.flatMap(r => r.newLedgers || [])));
      const ms = p.masters.filter(m => need.has(m.name.toUpperCase()));
      if (ms.length) {
        try {
          const r = window.Tally.importResult(await S.tallyRequest(window.Tally.mastersXml2(ms, co), port));
          res.mastersMsg = 'New ledgers: ' + r.created + ' created' + (r.errors ? ', ' + r.errors + ' error(s): ' + r.messages.join(' ') : '') + '.';
        } catch (e) { busy(); return toast('The new ledgers could not be sent: ' + e.message, true); }
      }
    }
    // 4. one voucher at a time, so each reply belongs to one invoice
    const by = reviewerName() || S.Settings.get().reviewerName || '';
    for (let k = 0; k < send.length; k++) {
      const r = send[k];
      const b = $('#xBusy'); if (b) b.textContent = 'Sending ' + (k + 1) + ' of ' + send.length + '…';
      let out;
      try { out = window.Tally.importResult(await S.tallyRequest(window.Tally.vouchersXml2([r.voucher], co), port)); }
      catch (e) { out = { created: 0, altered: 0, errors: 1, messages: [e.message] }; }
      if (out.created + out.altered > 0 && !out.errors) { await markExported([r], 'Sent to Tally', co); res.created++; }
      else {
        const msg = out.messages.join(' ') || 'Tally did not create the voucher.';
        r.inv.exportErr = { at: nowIso(), msg };
        r.inv.audit = (r.inv.audit || []).concat([{ at: nowIso(), by, action: 'Send to Tally FAILED: ' + msg }]);
        await S.Invoices.put(r.inv);
        res.failed.push({ r, msg });
      }
    }
    let tdsOut = null;
    if (td.mode === 'tally') {
      const t = tdsJournals(td.rows.filter(r => r.inv.exported));   // only for bills whose purchase voucher is in Tally
      const b2 = $('#xBusy'); if (b2) b2.textContent = 'Sending TDS journals…';
      tdsOut = t.journals.length ? await tdsSend(t, co) : { created: 0, failed: [] };
      tdsOut.failed = tdsOut.failed.concat(t.problems);
    }
    busy();
    client.history = (client.history || []).concat([{ at: nowIso(), by, action: 'Sent to Tally: ' + res.created + ' created, ' + res.failed.length + ' error(s)' }]).slice(-500);
    S.Clients.upsert(client);
    S.log('Sent to Tally (' + res.created + ' created, ' + res.failed.length + ' errors)');
    renderTally(); renderInvoices(); xCheck();
    if (tdsOut) $('#xMsg').insertAdjacentHTML('afterbegin', '<div class="msg ' + (tdsOut.failed.length ? 'bad' : 'good') + '"><b>TDS journals:</b> ' + tdsOut.created + ' created in Tally' + (tdsOut.failed.length ? '<ul>' + tdsOut.failed.map(f => '<li>' + esc(f) + '</li>').join('') + '</ul>' : '.') + '</div>');
    else if (td.mode === 'excel') $('#xMsg').insertAdjacentHTML('afterbegin', '<div class="msg small">TDS was not passed in Tally; the separate TDS list was offered as an Excel file.</div>');
    $('#xMsg').insertAdjacentHTML('afterbegin', '<div class="msg ' + (res.failed.length ? 'bad' : 'good') + '"><b>TallyPrime\'s reply:</b> Created ' + res.created + ' · Errors ' + res.failed.length + (res.mastersMsg ? ' · ' + esc(res.mastersMsg) : '') +
      (res.failed.length ? '<ul>' + res.failed.map(f => '<li><b>' + esc(f.r.voucher.number || f.r.voucher.refNo) + '</b> (' + esc(f.r.inv.fileName) + '): ' + esc(f.msg) + '</li>').join('') + '</ul>Failed invoices stay <b>Finalised</b>; correct them and send again.' : '') + '</div>');
  });

  // ------------------------------------------------------------ Phase 18: TDS on purchases of services
  const tdsCustom = () => S.Settings.get().tdsRates || {};
  const tdsSecs = () => window.TDS.sections(tdsCustom());
  const tdsVt = () => (S.Settings.get().tally || {}).vtJournal || 'Journal';
  function tdsLedgerName(code) {
    const m = (client && client.tdsLedgers) || {};
    const s = tdsSecs().find(x => x.code === code);
    return m[code] || (s ? window.TDS.ledgerSuggest(s) : 'TDS Payable');
  }
  /** Party ledger of a purchase bill, as used in its purchase voucher. */
  function tdsPartyLedger(inv) {
    try { return window.Tally.buildVoucher(inv, window.Tally.mapIndex(client.mapping), Object.assign({}, tallyOpts(), { ledgers: tlStore() }), {}).party.ledger || ''; }
    catch (e) { console.error(e); return ''; }
  }
  /**
   * The TDS list: one row per service bill. You choose Yes / No for each bill and check section, rate and amount.
   * mode 'export' (asked while exporting to Tally) or 'page' (from the TDS card). Resolves {action, rows} or null.
   */
  function tdsDialog(rows, mode) {
    return new Promise(resolve => {
      const secs = tdsSecs();
      const wrap = document.createElement('div');
      wrap.className = 'sdlg';
      const secOpts = cur => secs.map(s => '<option value="' + esc(s.code) + '"' + (s.code === cur ? ' selected' : '') + '>' + esc(s.code + ' – ' + s.name + ' (old ' + s.old + ')') + '</option>').join('');
      const rowHtml = (r, i) => '<tr data-ti="' + i + '">' +
        '<td><select data-tk="decision"><option value="">– choose –</option><option value="Y"' + (r.decision === 'Y' ? ' selected' : '') + '>Yes, deduct</option><option value="N"' + (r.decision === 'N' ? ' selected' : '') + '>No TDS</option></select>' +
        (r.decision ? '' : '<div class="small muted">Suggested: ' + (r.suggest === 'Y' ? 'Yes' : 'No') + '</div>') + (r.posted ? '<div class="small tds-posted">Already in Tally (' + esc(r.posted.method) + ', ' + esc(G.showDate((r.posted.at || '').slice(0, 10))) + ')</div>' : '') + '</td>' +
        '<td><b>' + esc(r.inv.f.supplierName || '') + '</b><div class="small">' + esc(r.inv.f.invoiceNo || '') + ' · ' + esc(G.showDate(r.inv.f.invoiceDate)) + '</div><div class="small muted">PAN ' + esc(r.pan || 'not known') + (r.pan ? (window.TDS.isIndHuf(r.inv.f.supplierGstin) ? ' (individual / HUF)' : ' (firm / company / others)') : '') + '</div></td>' +
        '<td class="small">' + esc(r.chk.why.join('; ') || 'chosen earlier') + '</td>' +
        '<td><select data-tk="section" class="tds-sec">' + secOpts(r.sec.code) + '</select><div class="small muted" data-tlim>' + esc(r.lim.note) + '</div></td>' +
        '<td><input data-tk="base" class="r" size="10" value="' + esc(G.inr(r.base)) + '"></td>' +
        '<td><input data-tk="rate" class="r" size="4" value="' + esc(r.rate) + '"></td>' +
        '<td><input data-tk="amount" class="r" size="8" value="' + esc(r.amount) + '"></td></tr>';
      const btns = mode === 'export'
        ? [['tally', 'Pass TDS journals in Tally', 'primary'], ['excel', "Don't pass in Tally – save separate TDS list (Excel)", ''], ['cancel', 'Cancel the export', '']]
        : [['save', 'Save my choices', 'primary'], ['xml', 'TDS journals: Save XML as…', ''], ['send', 'TDS journals: Send to Tally', ''], ['excel', 'Save separate TDS list (Excel)', ''], ['cancel', 'Close', '']];
      wrap.innerHTML = '<div class="sdlg-box tds-box" role="dialog" aria-modal="true"><h3>TDS on purchases – ' + rows.length + ' bill(s) look like services</h3>' +
        '<div class="small muted">' + (mode === 'export' ? 'These purchase bills in this export look like services (SAC code starting with 99, or words like installation, service, labour, maintenance, management). ' : '') +
        'Choose <b>Yes</b> or <b>No</b> for each bill. TDS is worked out on the amount excluding GST and rounded to the rupee. Sections are from section 393(1) of the Income-tax Act, 2025 (old 1961 section in brackets). ' +
        'Each "Yes" becomes a <b>separate Journal voucher</b> in Tally: Dr the party, Cr the TDS payable ledger.</div>' +
        '<div class="table-wrap tds-wrap"><table class="tbl tds-tbl"><thead><tr><th>Deduct TDS?</th><th>Bill</th><th>Why a service</th><th>Section</th><th class="r">On amount ₹</th><th class="r">Rate %</th><th class="r">TDS ₹</th></tr></thead><tbody>' +
        rows.map(rowHtml).join('') + '</tbody></table></div>' +
        '<div class="btn-row"><button class="btn small" data-tsug type="button">Use the suggestion for bills not decided</button></div>' +
        '<div class="tds-led"></div>' +
        '<div class="msg small" data-tmsg hidden></div>' +
        '<div class="sdlg-btns">' + btns.map(b => '<button class="btn ' + b[2] + '" data-ta="' + b[0] + '" type="button">' + esc(b[1]) + '</button>').join('') + '</div></div>';
      const led = () => {   // Tally ledger names for the sections chosen "Yes"
        const used = [...new Set(rows.filter(r => r.decision === 'Y').map(r => r.sec.code))];
        wrap.querySelector('.tds-led').innerHTML = used.length ? '<h4>Tally ledgers (TDS payable)</h4><div class="rgrid">' + used.map(c => '<div class="rf"><label>' + esc(c) + '</label><input data-tl="' + esc(c) + '" list="tallyLedgerList" value="' + esc(tdsLedgerName(c)) + '">' + (tlNames.size ? ledMark(tdsLedgerName(c)) : '') + '</div>').join('') +
          '<div class="rf"><label>Voucher type</label><input data-tvt value="' + esc(tdsVt()) + '"></div></div>' : '';
      };
      led();
      const rowOf = el => rows[+el.closest('tr[data-ti]').dataset.ti];
      wrap.addEventListener('change', e => {
        const t = e.target, k = t.dataset.tk; if (!k) return;
        const r = rowOf(t), tr = t.closest('tr');
        if (k === 'decision') { r.decision = t.value; led(); }
        if (k === 'section') {
          r.sec = secs.find(s => s.code === t.value) || r.sec;
          r.rate = window.TDS.rateFor(r.sec, r.inv); r.lim = window.TDS.limitCheck(r.sec, r.inv, invoices);
          tr.querySelector('[data-tk="rate"]').value = r.rate; tr.querySelector('[data-tlim]').textContent = r.lim.note;
          r.amount = window.TDS.amountOf(r.base, r.rate); tr.querySelector('[data-tk="amount"]').value = r.amount; led();
        }
        if (k === 'base' || k === 'rate') {
          const n = G.num(t.value); if (n === null) { t.value = k === 'base' ? G.inr(r.base) : r.rate; return; }
          r[k] = n; r.amount = window.TDS.amountOf(r.base, r.rate); tr.querySelector('[data-tk="amount"]').value = r.amount;
        }
        if (k === 'amount') { const n = G.num(t.value); if (n === null) t.value = r.amount; else r.amount = Math.round(n); }
      });
      const done = v => { document.removeEventListener('keydown', key, true); wrap.remove(); resolve(v); };
      const key = e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); done(null); } };
      wrap.addEventListener('click', e => {
        if (e.target.closest('[data-tsug]')) {
          rows.forEach((r, i) => { if (!r.decision) { r.decision = r.suggest; const s = wrap.querySelector('tr[data-ti="' + i + '"] [data-tk="decision"]'); if (s) s.value = r.decision; } });
          led(); return;
        }
        const b = e.target.closest('[data-ta]'); if (!b) return;
        const a = b.dataset.ta;
        if (a === 'cancel') return done(null);
        const open = rows.filter(r => !r.decision).length;
        const msg = wrap.querySelector('[data-tmsg]');
        if (open && a !== 'save') { msg.hidden = false; msg.className = 'msg bad small'; msg.textContent = 'Please choose Yes or No for every bill (' + open + ' not chosen yet).'; return; }
        const ledgers = {}; wrap.querySelectorAll('[data-tl]').forEach(i => { if (i.value.trim()) ledgers[i.dataset.tl] = i.value.trim(); });
        const vtEl = wrap.querySelector('[data-tvt]');
        done({ action: a, rows, ledgers, vt: vtEl ? vtEl.value.trim() || 'Journal' : tdsVt() });
      });
      document.addEventListener('keydown', key, true);
      document.body.appendChild(wrap);
    });
  }
  /** Keep your choices on each bill (with a line in its history) and the ledger names on the client. */
  async function tdsSave(res) {
    const by = reviewerName() || S.Settings.get().reviewerName || '', at = nowIso();
    for (const r of res.rows) {
      if (!r.decision) continue;
      const o = r.inv.tds || {};
      const n = { decision: r.decision, section: r.sec.code, rate: r.rate, base: G.round2(r.base), amount: r.amount, at, by, posted: o.posted || null };
      if (JSON.stringify([o.decision, o.section, o.rate, o.base, o.amount]) === JSON.stringify([n.decision, n.section, n.rate, n.base, n.amount])) continue;
      r.inv.tds = n;
      r.inv.audit = (r.inv.audit || []).concat([{ at, by, action: n.decision === 'Y' ? 'TDS: deduct ₹' + G.inr(n.amount) + ' u/s 393(1) Sl. ' + n.section + ' @ ' + n.rate + '% on ₹' + G.inr(n.base) : 'TDS: not deducted (your choice)' }]);
      await S.Invoices.put(r.inv);
    }
    if (res.ledgers && Object.keys(res.ledgers).length) { client.tdsLedgers = Object.assign({}, client.tdsLedgers || {}, res.ledgers); S.Clients.upsert(client); }
    if (res.vt && res.vt !== tdsVt()) S.Settings.set({ tally: Object.assign({}, S.Settings.get().tally || {}, { vtJournal: res.vt }) });
  }
  /** Journal vouchers for the "Yes" bills not yet in Tally. Returns {journals, newLedgers, problems}. */
  function tdsJournals(rows) {
    const journals = [], problems = [], names = new Set();
    for (const r of rows.filter(x => x.decision === 'Y' && !x.posted)) {
      if (!(r.amount > 0)) { problems.push((r.inv.f.invoiceNo || r.inv.fileName) + ': the TDS amount is zero.'); continue; }
      const party = tdsPartyLedger(r.inv);
      if (!party) { problems.push((r.inv.f.invoiceNo || r.inv.fileName) + ': the party ledger is not chosen (ledger mapping).'); continue; }
      const tl = tdsLedgerName(r.sec.code); names.add(tl);
      journals.push({ inv: r.inv, date: r.inv.f.invoiceDate, vchType: tdsVt(), party, tdsLedger: tl, amount: r.amount,
        narration: 'TDS u/s 393(1) Sl. ' + r.sec.code + ' of the Income-tax Act, 2025 (old ' + r.sec.old + ') @ ' + r.rate + '% on ₹' + G.inr(r.base) + ' – bill ' + (r.inv.f.invoiceNo || '') + ' dated ' + G.showDate(r.inv.f.invoiceDate) + ' – ' + (r.inv.f.supplierName || '') + ' – Invoice Manager' });
    }
    const st = tlStore(), have = new Set(((st && st.ledgers) || []).map(l => String(l.name || l).trim().toUpperCase()));
    const newLedgers = have.size ? [...names].filter(n => !have.has(n.toUpperCase())) : [];
    return { journals, newLedgers, problems };
  }
  async function tdsMarkPosted(journals, method) {
    const by = reviewerName() || S.Settings.get().reviewerName || '', at = nowIso();
    for (const j of journals) {
      j.inv.tds = Object.assign({}, j.inv.tds, { posted: { at, by, method } });
      j.inv.audit = (j.inv.audit || []).concat([{ at, by, action: 'TDS journal ₹' + G.inr(j.amount) + ' passed in Tally (' + method + ')' }]);
      await S.Invoices.put(j.inv);
    }
  }
  /** The separate TDS list (Excel) for entries NOT passed in Tally. */
  async function tdsSaveList(rows) {
    const yes = rows.filter(r => r.decision === 'Y');
    if (!yes.length) { toast('No bill is marked "Yes, deduct", so there is no TDS list to save.', true); return false; }
    const data = window.TDS.ledgerRows(yes);
    const ws = XLSX.utils.json_to_sheet(data); ws['!cols'] = [6, 11, 16, 28, 17, 12, 40, 22, 12, 16, 8, 11, 12, 14, 30, 22, 30].map(w => ({ wch: w }));
    const sum = {};
    for (const r of yes) { const k = r.sec.code; sum[k] = sum[k] || { 'Section 393(1) Sl.': k, 'Old section': r.sec.old, 'Nature': r.sec.name, 'Bills': 0, 'Amount (excl. GST)': 0, 'TDS': 0 }; sum[k].Bills++; sum[k]['Amount (excl. GST)'] = G.round2(sum[k]['Amount (excl. GST)'] + r.base); sum[k].TDS += r.amount; }
    const ws2 = XLSX.utils.json_to_sheet(Object.values(sum)); ws2['!cols'] = [16, 12, 44, 8, 18, 12].map(w => ({ wch: w }));
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, 'TDS Entries'); XLSX.utils.book_append_sheet(wb, ws2, 'Section Summary'); G.brandWorkbook(wb, 'TDS on Purchases');
    const out = XLSX.write(wb, { bookType: 'xlsx', type: 'array' });
    const nm = await UI.saveAs(new Blob([out], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }), 'TDS List (not in Tally) - ' + safe(client.name) + ' - ' + fileStamp() + '.xlsx');
    if (nm) { client.history = (client.history || []).concat([{ at: nowIso(), by: reviewerName(), action: 'Separate TDS list saved (' + yes.length + ' entries, not passed in Tally)' }]).slice(-500); S.Clients.upsert(client); S.log('TDS list saved (' + yes.length + ')'); }
    return !!nm;
  }
  /** TDS journals as an XML file (with new TDS ledgers first, if any). */
  async function tdsSaveXml(t, company) {
    if (!t.journals.length) return 0;
    const base = safe(client.name) + ' - ' + fileStamp();
    if (t.newLedgers.length) {
      const n1 = await UI.saveAs(new Blob([window.Tally.tdsLedgerXml(t.newLedgers, company)], { type: 'application/xml' }), 'Tally TDS Ledgers (import FIRST) - ' + base + '.xml');
      if (!n1) return -1;
    }
    const nm = await UI.saveAs(new Blob([window.Tally.tdsJournalXml(t.journals, company)], { type: 'application/xml' }), 'Tally TDS Journals - ' + base + '.xml');
    if (!nm) return -1;
    await tdsMarkPosted(t.journals, 'XML file');
    S.log('TDS journals XML saved (' + t.journals.length + ')');
    return t.journals.length;
  }
  /** TDS journals sent straight to TallyPrime on this PC (localhost only, like the other vouchers). */
  async function tdsSend(t, company) {
    const port = tlPort();
    const out = { created: 0, failed: [] };
    if (t.newLedgers.length) {
      try { window.Tally.importResult(await S.tallyRequest(window.Tally.tdsLedgerXml(t.newLedgers, company), port)); }
      catch (e) { out.failed.push('TDS ledgers: ' + e.message); return out; }
    }
    for (const j of t.journals) {
      let r;
      try { r = window.Tally.importResult(await S.tallyRequest(window.Tally.tdsJournalXml([j], company), port)); }
      catch (e) { r = { created: 0, altered: 0, errors: 1, messages: [e.message] }; }
      if (r.created + r.altered > 0 && !r.errors) { await tdsMarkPosted([j], 'Sent to Tally'); out.created++; }
      else out.failed.push((j.inv.f.invoiceNo || j.inv.fileName) + ': ' + (r.messages.join(' ') || 'Tally did not create the journal.'));
    }
    S.log('TDS journals sent to Tally (' + out.created + ' created, ' + out.failed.length + ' errors)');
    return out;
  }
  /**
   * Asked during "Export to Tally XML" / "Send to Tally": the service bills among the purchase vouchers being exported.
   * Returns null if you cancel the export, else {rows, mode:'tally'|'excel'|'none'}.
   */
  // ---- Phase 26: TDS box on the review screen of a purchase bill
  /** The TDS row for the bill on screen: your saved choice, or the tool's suggestion. Always shown for purchases. */
  function tdsRowOf(d) {
    const T = window.TDS;
    const r = T.rowFor(d, invoices.map(x => x.id === d.id ? d : x), tdsCustom());
    if (r) return r;
    const secs = tdsSecs(), sec = secs[0];
    const base = T.valueOf(d);
    return { inv: d, chk: T.serviceCheck(d), sec, lim: T.limitCheck(sec, d, invoices), base, rate: T.rateFor(sec, d), amount: T.amountOf(base, T.rateFor(sec, d)), decision: '', suggest: 'N', pan: T.panOf(d.f.supplierGstin), posted: null, notService: true };
  }
  function tdsBoxHtml(d) {
    if (d.kind !== 'Purchase' || d.docType === 'Credit Note' || d.docType === 'Debit Note') return '';
    const r = tdsRowOf(d), t = d.tds || {};
    const dec = t.decision || '';
    const secOpts = tdsSecs().map(s => '<option value="' + esc(s.code) + '"' + (s.code === r.sec.code ? ' selected' : '') + '>' + esc('393(1) Sl. ' + s.code + ' – ' + s.name + ' (old ' + s.old + ')') + '</option>').join('');
    const head = r.notService && !dec
      ? '<b>TDS:</b> not suggested – no SAC starting with 99 and no service words on this bill.'
      : '<b>TDS</b> (Income-tax Act 2025, section 393): ' + (r.notService ? 'chosen by you.' : 'this looks like a <b>service</b> (' + esc(r.chk.why.join('; ')) + ').') +
        (dec ? '' : ' Tool suggests: <b>' + (r.suggest === 'Y' ? 'Deduct TDS' : 'No TDS') + '</b> – ' + esc(r.lim.note) + '.');
    const open = !r.notService || !!dec;
    const net = G.round2((Number(d.f.total) || 0) - (dec === 'Y' ? r.amount : 0));
    return '<details class="tds-box' + (dec === 'Y' ? ' tds-y' : '') + '"' + (open ? ' open' : '') + '><summary>' + head + '</summary>' +
      '<div class="rgrid">' +
      '<div class="rf"><label for="tdsDec">Deduct TDS on this bill?</label><select id="tdsDec" data-tds="decision">' +
        [['', 'Decide later (asked again at Tally export)'], ['Y', 'Yes – deduct TDS'], ['N', 'No – do not deduct']].map(([v, l]) => '<option value="' + v + '"' + (v === dec ? ' selected' : '') + '>' + l + '</option>').join('') + '</select></div>' +
      '<div class="rf"><label for="tdsSec">Section</label><select id="tdsSec" data-tds="section">' + secOpts + '</select></div>' +
      '<div class="rf"><label for="tdsBase">Amount on which TDS (without GST)</label><input id="tdsBase" data-tds="base" class="r" value="' + esc(String(G.round2(r.base))) + '"></div>' +
      '<div class="rf"><label for="tdsRate">TDS rate %</label><input id="tdsRate" data-tds="rate" class="r" value="' + esc(String(r.rate)) + '"></div>' +
      '</div><div class="tds-sum">TDS amount: <b id="tdsAmt">₹' + G.inr(r.amount) + '</b>' + (dec === 'Y' ? ' · Net payable to the party: <b>₹' + G.inr(net) + '</b>' : '') +
      (r.pan ? ' · PAN ' + esc(r.pan) + (window.TDS.isIndHuf(d.f.supplierGstin) ? ' (individual / HUF)' : '') : ' · <span class="warn-t">PAN not known (no GSTIN) – if the party has no PAN, TDS is at the higher rate (20%).</span>') +
      (t.posted ? ' · <span class="led-ok">✔ TDS journal already in Tally</span>' : '') + '</div>' +
      '<div class="muted small">Limits: ' + esc(r.lim.note) + '. The journal (Dr party, Cr TDS Payable) is made at Tally export. Rates and limits can be changed on the Tally Export page.</div></details>';
  }
  /** Your TDS choice on the review screen is kept on the draft and saved with the invoice. */
  function setTds(field, value) {
    const d = rv.draft; if (!d) return;
    const r = tdsRowOf(d), T = window.TDS;
    const t = Object.assign({ decision: '', section: r.sec.code, rate: r.rate, base: G.round2(r.base), amount: r.amount }, d.tds || {});
    if (field === 'decision') t.decision = value;
    if (field === 'section') { t.section = value; const sec = tdsSecs().find(s => s.code === value); if (sec) t.rate = T.rateFor(sec, d); }
    if (field === 'base') { const n = G.num(value); if (n === null) return; t.base = G.round2(n); }
    if (field === 'rate') { const n = G.num(String(value).replace('%', '')); if (n === null) return; t.rate = n; }
    t.amount = T.amountOf(t.base, t.rate);
    t.at = nowIso(); t.by = reviewerName();
    if (!t.decision && !(d.tds && d.tds.decision) && field !== 'decision') t.decision = '';
    d.tds = t;
    markTouched('tds'); setDirty();
    if (field === 'base' || field === 'rate') { const a = $('#tdsAmt'); if (a) a.textContent = '₹' + G.inr(t.amount); }
    else { const b = $('#tdsBox'); if (b) b.innerHTML = tdsBoxHtml(d); }
  }
  $('#dFields').addEventListener('input', e => { const k = e.target.dataset && e.target.dataset.tds; if (k) { e.stopImmediatePropagation(); setTds(k, e.target.value); } }, true);
  $('#dFields').addEventListener('change', e => { const k = e.target.dataset && e.target.dataset.tds; if (k === 'base' || k === 'rate') { const b = $('#tdsBox'); if (b && rv.draft) b.innerHTML = tdsBoxHtml(rv.draft); } });

  async function tdsAskForExport(okRows) {
    const invs = okRows.map(r => r.inv).filter(i => i.kind === 'Purchase');
    const rows = invs.map(i => window.TDS.rowFor(i, invoices, tdsCustom())).filter(Boolean);
    if (!rows.length) return { rows: [], mode: 'none' };
    const res = await tdsDialog(rows, 'export');
    if (!res) return null;
    await tdsSave(res);
    if (res.action === 'excel') { await tdsSaveList(res.rows); return { rows: res.rows, mode: 'excel' }; }
    return { rows: res.rows, mode: 'tally' };
  }
  /** The TDS card on the Tally Export page. */
  function tdsRowsInRange() {
    let from = '', to = '';
    try { from = G.parseDate($('#xFrom').value.trim()) || ''; to = G.parseDate($('#xTo').value.trim()) || ''; } catch (e) { }
    return window.TDS.list(invoices, tdsCustom(), i => { const d = i.f.invoiceDate || ''; return (!from || d >= from) && (!to || d <= to); });
  }
  function renderTdsCard() {
    const el = $('#tdsSummary'); if (!el || !client) return;
    const rows = tdsRowsInRange();
    const y = rows.filter(r => r.decision === 'Y'), n = rows.filter(r => r.decision === 'N'), open = rows.filter(r => !r.decision), posted = y.filter(r => r.posted);
    el.innerHTML = [['Service bills', rows.length, ''], ['TDS: Yes', y.length, 'ok'], ['TDS: No', n.length, ''], ['Not decided', open.length, open.length ? 'warn' : ''], ['TDS journals in Tally', posted.length, 'ok'], ['TDS amount (Yes)', '₹' + G.inr(y.reduce((s, r) => s + r.amount, 0)), '']]
      .map(([l, v, c]) => '<div class="stat ' + c + '"><div class="v">' + v + '</div><div class="l">' + l + '</div></div>').join('');
    const secs = tdsSecs();
    $('#tdsRates tbody').innerHTML = secs.map(s => '<tr data-tc="' + esc(s.code) + '"><td class="mono">393(1) Sl. ' + esc(s.code) + '</td><td>' + esc(s.old) + '</td><td>' + esc(s.name) + '</td><td>' +
      (s.rateInd !== undefined ? 'Individual / HUF <input data-tr="rateInd" size="3" class="r" value="' + s.rateInd + '">% · Others <input data-tr="rateOther" size="3" class="r" value="' + s.rateOther + '">%' : '<input data-tr="rate" size="3" class="r" value="' + s.rate + '">%') + '</td><td>' +
      (s.single !== undefined ? '₹<input data-tr="single" size="7" class="r" value="' + s.single + '"> per bill, ₹<input data-tr="yearly" size="8" class="r" value="' + s.yearly + '"> a year' : s.monthly !== undefined ? '₹<input data-tr="monthly" size="7" class="r" value="' + s.monthly + '"> a month' : '₹<input data-tr="yearly" size="8" class="r" value="' + s.yearly + '"> a year') + '</td></tr>').join('');
  }
  $('#btnTdsReview') && $('#btnTdsReview').addEventListener('click', async () => {
    if (!client) return;
    const rows = tdsRowsInRange();
    if (!rows.length) return toast('No purchase bill in this date range looks like a service.', true);
    const res = await tdsDialog(rows, 'page');
    if (!res) return;
    await tdsSave(res);
    const co = client.tallyCompany || tallyOpts().company || '';
    if (res.action === 'excel') await tdsSaveList(res.rows);
    if (res.action === 'xml' || res.action === 'send') {
      const t = tdsJournals(res.rows);
      if (!t.journals.length) { renderTdsCard(); return t.problems.length ? UI.dialog('TDS journals not made', 'These "Yes" bills were left out:\n\n• ' + t.problems.join('\n• ') + '\n\nChoose the party ledger on the Tally Export page ("Missing Tally ledger names") or in the client\'s ledger mapping, then try again.', [{ label: 'OK', value: 'ok' }]) : toast('No new TDS journal to pass (every "Yes" bill is already in Tally, or none is "Yes").', true); }
      if (t.problems.length) toast('Left out: ' + t.problems.join(' '), true);
      if (!co) { renderTdsCard(); return toast('The Tally company name is missing. Enter it in the client details first.', true); }
      if (!(await UI.confirm1('Pass ' + t.journals.length + ' separate TDS journal voucher(s) (total ₹' + G.inr(t.journals.reduce((s, j) => s + j.amount, 0)) + ') in Tally, company "' + co + '"?' + (t.newLedgers.length ? ' New ledger(s) under Duties & Taxes: ' + t.newLedgers.join(', ') + '.' : '')))) { renderTdsCard(); return; }
      if (res.action === 'xml') { const n = await tdsSaveXml(t, co); toast(n > 0 ? n + ' TDS journal(s) saved. In TallyPrime: Import > ' + (t.newLedgers.length ? 'Masters (TDS Ledgers file) first, then ' : '') + 'Transactions (TDS Journals file).' : 'Not saved.', n <= 0); }
      else { const o = await tdsSend(t, co); toast('TallyPrime: ' + o.created + ' TDS journal(s) created' + (o.failed.length ? ', ' + o.failed.length + ' error(s): ' + o.failed.join(' ') : '.'), !!o.failed.length); }
    }
    if (res.action === 'save') toast('Your TDS choices are saved.');
    renderTdsCard();
  });
  $('#btnTdsList') && $('#btnTdsList').addEventListener('click', async () => { if (client) await tdsSaveList(tdsRowsInRange()); });
  $('#btnTdsRates') && $('#btnTdsRates').addEventListener('click', () => {
    const cur = {};
    for (const tr of document.querySelectorAll('#tdsRates tbody tr[data-tc]')) {
      const o = {};
      for (const i of tr.querySelectorAll('[data-tr]')) { const n = G.num(i.value); if (n === null || n < 0) return toast('Please type a number for every rate and limit.', true); o[i.dataset.tr] = n; }
      cur[tr.dataset.tc] = o;
    }
    S.Settings.set({ tdsRates: cur }); S.log('TDS rates and limits changed'); renderTdsCard(); toast('TDS rates and limits saved. They are used for new suggestions; bills you already decided keep their rate.');
  });
  $('#btnTdsReset') && $('#btnTdsReset').addEventListener('click', async () => {
    if (!(await UI.confirm1('Go back to the tool\'s starting TDS rates and limits?'))) return;
    S.Settings.set({ tdsRates: {} }); renderTdsCard(); toast('Starting TDS rates and limits restored.');
  });

  function fileStamp() { const d = new Date(); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear(); }
  const safe = s => String(s || '').replace(/[\\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 40);
  function tallyGuard(list) {
    if (prep.missing.length && list.some(v => v.lines.some(l => !l.ledger) || !v.party.ledger)) {
      toast('Some Tally ledger names are missing. Fill them in under "Missing Tally ledger names" first.', true);
      $('#missingCard').scrollIntoView({ behavior: 'smooth' });
      return false;
    }
    if (!list.length) { toast('There are no vouchers of this kind to export.', true); return false; }
    return true;
  }
  function dlVouchers(group, label) {
    renderTally();
    const list = prep.vouchers.filter(v => v.group === group);
    if (!tallyGuard(list)) return;
    const wb = window.Tally.voucherWorkbook(list, prep.opts);
    XLSX.writeFile(wb, 'Tally ' + label + ' - ' + safe(client.name) + ' - FY ' + client.fy + ' - ' + fileStamp() + '.xlsx');
    toast(list.length + ' voucher(s) prepared. Choose where to save the file.');
  }
  $('#dlSales').addEventListener('click', () => dlVouchers('sales', 'Sales Vouchers'));
  $('#dlPurch').addEventListener('click', () => dlVouchers('purchase', 'Purchase Vouchers'));
  $('#dlSalesNotes').addEventListener('click', () => dlVouchers('salesNotes', 'Sales Credit-Debit Notes'));
  $('#dlPurchNotes').addEventListener('click', () => dlVouchers('purchaseNotes', 'Purchase Credit-Debit Notes'));
  $('#dlMasters').addEventListener('click', () => {
    renderTally();
    if (!tallyGuard(prep.vouchers)) return;
    const { wb, count } = window.Tally.ledgerMasters(prep.vouchers, client, tlStore());
    XLSX.writeFile(wb, 'Tally Ledger Masters - ' + safe(client.name) + ' - ' + fileStamp() + '.xlsx');
    toast(count + ' ledger(s) prepared. Choose where to save the file.');
  });
  $('#dlExc').addEventListener('click', () => {
    renderTally();
    const rows = exportRows('excScope');
    const { wb, count } = window.Tally.exceptionReport(rows, rows === invoices ? prep : Object.assign({}, prep, { excluded: prep.excluded.filter(x => rows.includes(x.inv)) }), client);
    XLSX.writeFile(wb, 'Exception Report - ' + safe(client.name) + ' - FY ' + client.fy + ' - ' + fileStamp() + '.xlsx');
    toast('Exception report with ' + count + ' problem(s) prepared. Choose where to save the file.');
  });

  // ------------------------------------------------------------ format learning (review screen)
  const FM = window.Formats;
  const LEARNABLE = ['Invoice number', 'Invoice date', 'Supplier name', 'Recipient name', 'Recipient GSTIN', 'Place of supply', 'HSN / SAC', 'Invoice total', 'Rate-wise amounts'];
  const declinedLearn = new Set();
  // ------------------------------------------------------------ Phase 30: known / new format, and "apply to the other bills"
  const isNoteDoc = d => /Credit Note|Debit Note/.test(d.docType || '');
  const supG = d => String((d.f && d.f.supplierGstin) || '').toUpperCase().trim();
  /** Is this bill's layout known? {state: 'known' | 'new' | 'noteNew' | 'nogstin', tpl} */
  function fmtState(d) {
    const g = supG(d);
    if (!g || !G.checkGstin(g).ok) return { state: 'nogstin', tpl: null };
    const tpl = client ? FM.forGstin(client, g) : null;
    if (!tpl) return { state: 'new', tpl: null };
    if (isNoteDoc(d) && !(tpl.noteFields && (tpl.noteFields.invoiceNo || tpl.noteFields.invoiceDate))) return { state: 'noteNew', tpl };
    return { state: 'known', tpl };
  }
  const docWord = d => isNoteDoc(d) ? (/Credit/.test(d.docType) ? 'credit note' : 'debit note') : d.kind === 'Sale' ? 'sales invoice' : 'bill';
  /** The other bills of the same supplier (same GSTIN) that are not exported. */
  function sameSupplier(d) {
    const g = supG(d);
    return g ? invoices.filter(i => i.id !== d.id && !i.np && !i.exported && !i.fromExcel && supG(i) === g) : [];
  }
  /** Choices on this bill that normally stay the same for every bill of the supplier. */
  function supplierChoices(d) {
    const f = d.f || {}, o = [];
    if (d.kind === 'Purchase' && !isNoteDoc(d)) {
      if (f.supplierReg) o.push({ k: 'supplierReg', label: 'Supplier is ' + (f.supplierReg === 'URD' ? 'unregistered (URD)' : 'registered'), v: f.supplierReg });
      if (d.itcEligible) o.push({ k: 'itcEligible', label: 'ITC eligible: ' + (d.itcEligible === 'N' ? 'No (N)' : 'Yes (Y)'), v: d.itcEligible });
      if (f.fixedAsset === 'Yes') o.push({ k: 'fixedAsset', label: 'Fixed asset purchase' + (f.assetLedger ? ' – ledger "' + f.assetLedger + '"' : ''), v: { fixedAsset: 'Yes', assetLedger: f.assetLedger || '' } });
      if (d.tds && d.tds.decision) o.push({ k: 'tds', label: d.tds.decision === 'Y' ? 'TDS: deduct – Sl. ' + d.tds.section + ' at ' + d.tds.rate + '%' : 'TDS: no TDS', v: { decision: d.tds.decision, section: d.tds.section, rate: d.tds.rate } });
    }
    return o;
  }
  /** Put the supplier choices on a bill. Returns the list of changes (for the history). */
  function applyChoices(inv, ch, by, from) {
    const at = nowIso(), out = [];
    if (inv.kind !== 'Purchase' || isNoteDoc(inv)) return out;
    const f = inv.f = inv.f || {};
    const say = (field, old, nw) => { if (String(old || '') !== String(nw || '')) out.push({ at, by, field, old: String(old || ''), new: String(nw || '') }); };
    if (ch.supplierReg && f.supplierReg !== ch.supplierReg) { say('Supplier GST registration', f.supplierReg, ch.supplierReg); f.supplierReg = ch.supplierReg; }
    if (ch.itcEligible && inv.itcEligible !== ch.itcEligible) { say('ITC eligible', inv.itcEligible, ch.itcEligible); inv.itcEligible = ch.itcEligible; inv.itcSource = 'user'; }
    if (ch.fixedAsset && f.fixedAsset !== 'Yes') { say('Fixed asset purchase', f.fixedAsset, 'Yes'); f.fixedAsset = 'Yes'; if (ch.fixedAsset.assetLedger && !f.assetLedger) f.assetLedger = ch.fixedAsset.assetLedger; }
    if (ch.tds && !(inv.tds && inv.tds.decision)) {
      const T = window.TDS, base = G.round2(T.valueOf(inv));
      inv.tds = { decision: ch.tds.decision, section: ch.tds.section, rate: ch.tds.rate, base, amount: ch.tds.decision === 'Y' ? T.amountOf(base, ch.tds.rate) : 0, at, by };
      say('TDS', '', ch.tds.decision === 'Y' ? 'Deduct – Sl. ' + ch.tds.section + ' at ' + ch.tds.rate + '%' : 'No TDS');
    }
    if (out.length) inv.audit = (inv.audit || []).concat([{ at, by, action: 'Supplier choices copied from ' + from }], out);
    return out;
  }
  function fmtBannerHtml(d) {
    const s = fmtState(d), w = docWord(d), others = sameSupplier(d), open = others.filter(i => !i.reviewed);
    const who = esc(d.f.supplierName || supG(d));
    let h;
    if (s.state === 'nogstin') h = '<div class="fmt-banner fmt-none">Format: <b>cannot be remembered</b> – a valid supplier GSTIN is needed first.</div>';
    else if (s.state === 'new') h = '<div class="fmt-banner fmt-new">★ <b>New format</b> – the tool has not seen a ' + w + ' from <b>' + who + '</b> before. Check the values, then click <b>Teach this format</b>' + (others.length ? ', and then <b>apply it to the other ' + others.length + ' bill(s)</b> of this supplier' : '') + '.</div>';
    else if (s.state === 'noteNew') h = '<div class="fmt-banner fmt-new">★ <b>New credit / debit note layout</b> – the invoice format of <b>' + who + '</b> is known, but not its ' + w + '. Check the number and date, then click <b>Teach this format</b>.</div>';
    else {
      const used = d.templateId === s.tpl.id;
      h = '<div class="fmt-banner fmt-known">✔ <b>Known format</b>: ' + esc(s.tpl.name) + ' – learned from ' + s.tpl.learnedFrom + ' bill(s)' +
        (used ? ' and used to read this one' + (d.templateUsed && d.templateUsed.length ? ' (' + d.templateUsed.length + ' fields)' : '') + '.' : '. <span class="muted">Not used when this file was read – click "Read file again".</span>') + '</div>';
    }
    if (others.length) h += '<div class="muted small">Other bills from this supplier: <b>' + others.length + '</b>' + (open.length ? ' (' + open.length + ' not verified yet)' : ' (all verified)') + '.</div>';
    return h;
  }
  function applyPanelHtml(d) {
    const others = sameSupplier(d).filter(i => !i.reviewed && !i.exported);
    const tpl = fmtState(d).tpl;
    if (!others.length || !tpl) return '';
    const ch = supplierChoices(d);
    return '<details class="apply-box" id="applyBox"><summary>Apply this bill to the other <b>' + others.length + '</b> unverified bill(s) of this supplier…</summary>' +
      '<div class="small">The tool reads them again with the learned format (your own entries on them are kept)' + (ch.length ? ' and copies these choices from this bill:' : '.') + '</div>' +
      ch.map((c, i) => '<label class="chk-line small"><input type="checkbox" data-ach="' + i + '" checked> ' + esc(c.label) + '</label>').join('') +
      '<label class="chk-line small"><input type="checkbox" id="applyVerify"> Also mark as verified the bills that then have <b>no problems</b> and a Match of 90% or more (not handwritten bills). Each one is recorded in its history with your name.</label>' +
      '<div class="muted small">Bills: ' + others.slice(0, 8).map(i => esc(i.f.invoiceNo || i.fileName)).join(', ') + (others.length > 8 ? ' …' : '') + '</div>' +
      '<button class="btn small primary" id="btnApplyOthers">Apply to ' + others.length + ' bill(s)</button> <span class="muted small" id="applyInfo"></span></details>';
  }
  async function applyToOthers() {
    const d = rv.orig; if (!d) return;
    if (rv.dirty) return toast('Please save your changes first.', true);
    const by = reviewerName();
    if (!by) return toast('Please type your name in "Reviewer name" first.', true);
    const targets = sameSupplier(d).filter(i => !i.reviewed && !i.exported);
    if (!targets.length) return;
    const all = supplierChoices(d), ch = {};
    document.querySelectorAll('#applyBox [data-ach]').forEach(x => { if (x.checked) { const c = all[+x.dataset.ach]; ch[c.k] = c.v; } });
    const verify = !!($('#applyVerify') && $('#applyVerify').checked);
    const btn = $('#btnApplyOthers'); btn.disabled = true;
    // remember the choices on the format, for the next bills of this supplier
    const tpl = fmtState(d).tpl;
    if (tpl && Object.keys(ch).length) { tpl.defaults = Object.assign({}, tpl.defaults || {}, ch); S.Clients.upsert(client); }
    const from = 'bill ' + (d.f.invoiceNo || d.fileName) + ' (format of ' + (tpl ? tpl.name : supG(d)) + ')';
    const done = []; let failed = 0, n = 0;
    for (const inv of targets) {
      $('#applyInfo').textContent = 'Reading ' + (++n) + ' of ' + targets.length + '…';
      try {
        const { d: nd } = await rereadInvoice(inv);
        applyChoices(nd, ch, by, from);
        invoices[invoices.findIndex(x => x.id === nd.id)] = nd; done.push(nd);
      } catch (e) { console.error(e); failed++; }
    }
    await revalidate();
    let verified = 0;
    const clean = [];
    for (const nd of done) {
      // only bills read with this supplier's known layout (a credit / debit note needs its own taught layout)
      const known = fmtState(nd).state === 'known' && tpl && nd.templateId === tpl.id;
      const ok = known && !(nd.problems || []).some(p => p.level === 'error' || p.level === 'warning') && nd.match && nd.match.pct >= 90 && !nd.handwritten && !imgIssue[nd.id];
      if (ok) clean.push(nd);
      if (ok && verify) {
        nd.reviewed = { by, at: nowIso(), how: 'format' };
        nd.audit = (nd.audit || []).concat([{ at: nowIso(), by, action: 'Marked as reviewed together with the other bills of this supplier, after checking ' + from + ': no problems and Match ' + nd.match.pct + '%.' }]);
        verified++;
      }
    }
    for (const nd of done) await S.Invoices.put(nd);
    renderInvoices(); updateChip();
    const msg = done.length + ' bill(s) read again with the format' + (Object.keys(ch).length ? ' and given the supplier choices' : '') + '. ' + clean.length + ' can be verified (no problems, known layout)' +
      (verify ? ', ' + verified + ' marked as verified' : '') + '.' + (done.length - clean.length ? ' ' + (done.length - clean.length) + ' still need a look (open them with Next).' : '') + (failed ? ' ' + failed + ' could not be read.' : '');
    const pos = $('#dFields').scrollTop; renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos;
    toast(msg, !!failed);
    await UI.dialog('Applied to the other bills', msg, [{ label: 'OK', value: true, cls: 'primary', cancel: true }]);
  }
  /** On upload: give a new bill the choices remembered for its supplier. */
  function applyDefaultsOnUpload(inv, cl) {
    const g = supG(inv);
    const tpl = g && cl ? FM.forGstin(cl, g) : null;
    if (!tpl || !tpl.defaults) return;
    const ch = applyChoices(inv, tpl.defaults, S.Settings.get().reviewerName || '', 'the learned format of ' + tpl.name);
    if (ch.length) (inv.notes = inv.notes || []).push('Supplier choices remembered for ' + tpl.name + ' were filled in: ' + FM.defaultsText(tpl.defaults) + '. Change them on this bill if needed.');
  }
  // ---- Invoices page: suppliers and their formats
  function renderSupFmt() {
    const box = $('#supFmt'); if (!box) return;
    const groups = {};
    for (const i of invoices) {
      if (i.np) continue;
      const g = supG(i), key = g || 'NOGSTIN:' + (i.f.supplierName || '?');
      const o = groups[key] || (groups[key] = { g, name: i.f.supplierName || g || '(no supplier GSTIN)', bills: [], kinds: {} });
      o.bills.push(i); const w = docWord(i); o.kinds[w] = (o.kinds[w] || 0) + 1;
    }
    const rows = Object.values(groups).map(o => {
      const first = o.bills[0], st = fmtState(first), noteNew = o.bills.some(b => fmtState(b).state === 'noteNew');
      return Object.assign(o, { st: st.state, tpl: st.tpl, noteNew, open: o.bills.filter(b => !b.reviewed).length });
    }).sort((a, b) => (a.st === 'known') - (b.st === 'known') || b.open - a.open || a.name.localeCompare(b.name));
    const known = rows.filter(r => r.st === 'known' && !r.noteNew).length;
    $('#supFmtSum').textContent = rows.length ? known + ' known, ' + (rows.length - known) + ' new or incomplete' : '';
    $('#supFmtTable tbody').innerHTML = rows.map(r => '<tr><td><b>' + esc(r.name) + '</b><div class="mono small">' + esc(r.g || '') + '</div></td><td class="small">' + Object.entries(r.kinds).map(([k, n]) => n + ' ' + k + (n > 1 ? 's' : '')).join(', ') + '</td>' +
      '<td class="r">' + r.open + '</td><td class="small">' + (r.st === 'known' ? '<span class="led-ok">✔ Known</span> – ' + esc(r.tpl.name) + (r.noteNew ? '<div class="led-new">★ note layout new</div>' : '') + (r.tpl.defaults ? '<div class="muted">' + esc(FM.defaultsText(r.tpl.defaults)) + '</div>' : '')
        : r.st === 'nogstin' ? '<span class="muted">No supplier GSTIN</span>' : '<span class="led-new">★ New – teach one bill</span>') + '</td>' +
      '<td>' + (r.open ? '<button class="btn small" data-supopen="' + esc(r.bills.find(b => !b.reviewed).id) + '">' + (r.st === 'nogstin' ? 'Open bill' : r.st === 'known' && !r.noteNew ? 'Check next bill' : 'Teach from one bill') + '</button>' : '<span class="muted small">all verified</span>') + '</td></tr>').join('') ||
      '<tr><td colspan="5" class="empty">No invoices yet.</td></tr>';
  }
  async function readSaved(inv, onStep) {
    const rec = await S.Files.get(inv.id);
    if (!rec || !rec.blob) throw new Error('The original file is missing.');
    const read = await X.readFile(new File([rec.blob], inv.fileName, { type: inv.fileType || rec.blob.type || '' }), onStep || (() => { }), { pageRange: inv.part ? [inv.part.from, inv.part.to] : null });
    return inv.part ? X.subRead(read, inv.part.pages) : read;
  }
  function renderFmtBox(d) {
    const el = document.getElementById('fmtBox'); if (!el) return;
    if (d.fromExcel) { el.innerHTML = '<div class="fmt-banner fmt-none">📄 <b>Entered from Excel</b> – there is no bill layout to learn. The Excel row is shown on the left.</div>'; return; }
    const g = d.f.supplierGstin;
    const tpl = client && g ? FM.forGstin(client, g) : null;
    let h = fmtBannerHtml(d);   // Phase 30
    if (g && G.checkGstin(g).ok) h += '<div class="btn-row tight" style="margin-top:6px"><button class="btn small primary" id="btnTeach">' + (fmtState(d).state === 'noteNew' ? 'Teach this note layout' : tpl ? 'Update the format from this ' + docWord(d) : 'Teach this format') + '</button> <button class="btn small" id="btnTeachTable">Mark item table columns</button></div>';
    h += '<div id="learnAsk" class="learn-ask" hidden></div><div id="tableTeach"></div>' + applyPanelHtml(d);
    el.innerHTML = h;
    if (rv.openApply) { rv.openApply = false; const a = document.getElementById('applyBox'); if (a) { a.open = true; a.scrollIntoView({ block: 'nearest' }); } }
  }
  function maybeAskLearn(changes) {
    const d = rv.draft; if (!d) return;
    const g = d.f.supplierGstin;
    if (!g || !G.checkGstin(g).ok || declinedLearn.has(g)) return;
    if (!changes.some(c => LEARNABLE.includes(c.field) || /checked and kept/.test(c.action || ''))) return;
    const box = document.getElementById('learnAsk'); if (!box) return;
    box.innerHTML = 'Remember this layout for <b>' + esc(d.f.supplierName || g) + '</b> (' + esc(g) + ')? The next invoice from this supplier will be read the same way. <button class="btn small primary" id="learnYes">Yes</button> <button class="btn small" id="learnNo">No</button>';
    box.hidden = false;
  }
  async function teachFormat() {
    if (!await reviewLeaveOk()) return;
    const d = rv.draft, inv = rv.orig;
    const btn = document.getElementById('btnTeach'); if (btn) btn.disabled = true;
    try {
      $('#dDirty').textContent = 'Learning the format…';
      const read = await readSaved(inv, step => { $('#dDirty').textContent = 'Learning the format: ' + step; });
      const { tpl, isNew, learned } = FM.learn(client, inv, read);
      S.Clients.upsert(client);
      // teaching = the user says these values are right
      const cur = clone(inv);
      const map = { invoiceNo: 'invoiceNo', invoiceDate: 'invoiceDate', taxable: 'taxable', total: 'total', supplierName: 'supplierName', recipientName: 'recipientName', recipientGstin: 'recipientGstin', posCode: 'posCode', hsn: 'hsn' };
      cur.userFields = [...new Set((cur.userFields || []).concat(learned.map(k => map[k]).filter(Boolean)).concat(learned.includes('taxable') ? ['rates'] : []))];
      cur.templateId = tpl.id; cur.templateName = tpl.name;
      cur.audit = (cur.audit || []).concat([{ at: nowIso(), by: reviewerName(), action: (isNew ? 'Format learned' : 'Format updated') + ' for ' + tpl.name + ' (' + learned.length + ' fields). These values were confirmed as correct.' }]);
      invoices[invoices.findIndex(x => x.id === cur.id)] = cur;
      await revalidate(); await S.Invoices.put(cur);
      rv.orig = cur; rv.draft = clone(cur); rv.dirty = false;
      const pos = $('#dFields').scrollTop; renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos;
      renderInvoices();
      $('#dDirty').textContent = '';
      toast((isNew ? 'Format learned' : 'Format updated') + ' for ' + tpl.name + ': ' + learned.length + ' fields. It will be used for the next invoice from this supplier.');
      if (sameSupplier(cur).some(i => !i.reviewed && !i.exported)) { rv.openApply = true; renderFmtBox(rv.draft); }
    } catch (e) { console.error(e); $('#dDirty').textContent = ''; toast('Could not learn the format: ' + e.message, true); }
    if (btn) btn.disabled = false;
  }
  let tableRead = null;
  async function teachTable() {
    const box = document.getElementById('tableTeach'); if (!box) return;
    box.innerHTML = '<div class="muted small">Reading the item table…</div>';
    try {
      tableRead = await readSaved(rv.orig);
      const hd = FM.tableHeader(tableRead);
      if (!hd) { box.innerHTML = '<div class="msg warn small">The heading row of the item table (with HSN/SAC and Qty, Rate or Amount) was not found on this invoice.</div>'; return; }
      const tpl = FM.forGstin(client, rv.draft.f.supplierGstin);
      const saved = tpl && tpl.table ? tpl.table.cols : null;
      hd.cols.forEach(c => { const s = saved && saved.find(x => x.label === c.label); if (s) c.role = s.role; });
      box.innerHTML = '<div class="table-teach"><div class="small">Tell the tool what each column of the item table holds, then click <b>Save columns</b>. This is needed only once per supplier. Items running over several pages are read too.</div>' +
        '<table class="tbl small"><thead><tr>' + hd.cols.map(c => '<th>' + esc(c.label) + '</th>').join('') + '</tr></thead><tbody><tr>' +
        hd.cols.map((c, i) => '<td><select data-tcol="' + i + '">' + FM.ROLES.map(([v, l]) => '<option value="' + v + '"' + (v === c.role ? ' selected' : '') + '>' + l + '</option>').join('') + '</select></td>').join('') +
        '</tr></tbody></table><button class="btn small primary" id="btnSaveCols">Save columns</button> <span class="muted small" id="colsInfo"></span></div>';
      box.dataset.cols = JSON.stringify(hd.cols);
    } catch (e) { box.innerHTML = '<div class="msg warn small">' + esc(e.message) + '</div>'; }
  }
  async function saveColumns() {
    const box = document.getElementById('tableTeach');
    const cols = JSON.parse(box.dataset.cols || '[]');
    box.querySelectorAll('select[data-tcol]').forEach(s => { cols[+s.dataset.tcol].role = s.value; });
    if (!cols.some(c => c.role === 'hsn' || c.role === 'amount')) return toast('Please mark at least the HSN/SAC or the Amount column.', true);
    try {
      if (!FM.forGstin(client, rv.draft.f.supplierGstin)) { FM.learn(client, rv.orig, tableRead || await readSaved(rv.orig)); }
      const tpl = FM.saveTable(client, rv.draft.f.supplierGstin, cols);
      S.Clients.upsert(client);
      const items = FM.parseTable(tableRead, tpl.table) || [];
      $('#colsInfo').textContent = 'Saved. ' + items.length + ' item line(s) read with these columns' + (items.length ? ': HSN ' + [...new Set(items.map(i => i.hsn).filter(Boolean))].join(', ') : '') + '.';
      const cur = clone(rv.orig);
      const hs = [...new Set(items.map(i => i.hsn).filter(Boolean))];
      let filled = '';
      if (items.length) { cur.items = items; if (!(cur.f.hsnList || []).length && hs.length) { cur.f.hsnList = hs; cur.conf = Object.assign({}, cur.conf, { hsn: 'High' }); filled = ' HSN/SAC filled in from the table: ' + hs.join(', ') + '.'; } }
      cur.audit = (cur.audit || []).concat([{ at: nowIso(), by: reviewerName(), action: 'Item table columns saved for the format of ' + tpl.name + ' (' + items.length + ' item lines read).' + filled }]);
      invoices[invoices.findIndex(x => x.id === cur.id)] = cur;
      await revalidate(); await S.Invoices.put(cur);
      rv.orig = cur; rv.draft = clone(cur); rv.dirty = false;
      const pos = $('#dFields').scrollTop; renderReviewForm(); liveCheck(); $('#dFields').scrollTop = pos; renderInvoices();
      const ci = document.getElementById('colsInfo') || document.getElementById('fmtBox');
      if (ci) ci.insertAdjacentHTML('beforeend', '<div class="msg good small">Columns saved. ' + items.length + ' item line(s) read.' + esc(filled) + '</div>');
      toast('Item table columns saved for ' + tpl.name + '.');
    } catch (e) { toast('Could not save the columns: ' + e.message, true); }
  }
  $('#dFields').addEventListener('click', e => {
    const id = e.target.id;
    if (id === 'btnTeach' || id === 'learnYes') { const b = document.getElementById('learnAsk'); if (b) b.hidden = true; teachFormat(); }
    else if (id === 'learnNo') { declinedLearn.add(rv.draft.f.supplierGstin); document.getElementById('learnAsk').hidden = true; }
    else if (id === 'btnTeachTable') teachTable();
    else if (id === 'btnSaveCols') saveColumns();
    else if (id === 'btnApplyOthers') applyToOthers();
  });

  // ------------------------------------------------------------ Formats page
  const fmtD = iso => iso ? showDT(iso).slice(0, 10) : '-';
  function renderFormats() {
    const tpls = (client && client.templates) || [];
    const tb = $('#tplTable tbody');
    tb.innerHTML = tpls.length ? tpls.map(t => {
      const used = invoices.filter(i => i.templateId === t.id);
      const avg = used.length ? Math.round(used.reduce((s, i) => s + (i.match ? i.match.pct : 0), 0) / used.length) : null;
      return '<tr><td><b>' + esc(t.name) + '</b></td><td class="mono">' + esc(t.gstin) + '</td><td class="r">' + used.length + '</td><td class="r">' + (avg === null ? '-' : avg + '%') + '</td><td class="r">' + (t.learnedFrom || 0) + '</td><td>' + (t.table ? 'Columns saved' : '<span class="muted">-</span>') + '</td><td class="nw">' + fmtD(t.lastUsed || t.updated) + '</td>' +
        '<td class="nw"><button class="btn small" data-tview="' + t.id + '">View</button> <button class="btn small" data-tren="' + t.id + '">Rename</button> <button class="btn small" data-tcopy="' + t.id + '">Copy to client</button> <button class="btn small danger" data-tdel="' + t.id + '">Delete</button></td></tr>';
    }).join('') : '<tr><td colspan="8" class="empty">' + (client ? 'No formats learned for ' + esc(client.name) + ' yet.' : 'Choose a client first.') + '</td></tr>';
    renderLabels();
  }
  $('#tplTable').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b || !client) return;
    const id = b.dataset.tview || b.dataset.tren || b.dataset.tcopy || b.dataset.tdel;
    const t = (client.templates || []).find(x => x.id === id); if (!t) return;
    const out = $('#tplView');
    if (b.dataset.tview) {
      out.innerHTML = '<h3>' + esc(t.name) + ' <span class="muted small">(' + esc(t.gstin) + ')</span></h3><table class="tbl small"><thead><tr><th>Field</th><th>How it is found</th><th class="r">Times confirmed</th></tr></thead><tbody>' +
        FM.describe(t).map(r => '<tr><td>' + esc(r.field) + '</td><td>' + esc(r.how) + '</td><td class="r">' + esc(r.hits) + '</td></tr>').join('') + '</tbody></table>';
    } else if (b.dataset.tren) {
      const n = prompt('New name for this format:', t.name);
      if (n && n.trim()) { t.name = n.trim(); invoices.filter(i => i.templateId === t.id).forEach(i => { i.templateName = t.name; }); S.Clients.upsert(client); renderFormats(); }
    } else if (b.dataset.tdel) {
      if (!confirm('Delete the learned format "' + t.name + '"? Invoices already read are not changed.')) return;
      client.templates = client.templates.filter(x => x.id !== t.id); S.Clients.upsert(client); out.innerHTML = ''; renderFormats();
    } else if (b.dataset.tcopy) {
      const others = S.Clients.all().filter(c => c.id !== client.id);
      if (!others.length) { toast('There is no other client profile to copy to.', true); return; }
      out.innerHTML = '<div class="msg">Copy "' + esc(t.name) + '" to: <select id="copyTo">' + others.map(c => '<option value="' + esc(c.id) + '">' + esc(c.name) + ' (' + esc(c.gstin) + ', FY ' + esc(c.fy) + ')</option>').join('') + '</select> <button class="btn small primary" id="copyGo" data-tid="' + t.id + '">Copy</button></div>';
    }
  });
  $('#tplView').addEventListener('click', e => {
    if (e.target.id !== 'copyGo') return;
    const t = client.templates.find(x => x.id === e.target.dataset.tid);
    const to = S.Clients.get($('#copyTo').value);
    if (!t || !to) return;
    to.templates = (to.templates || []).filter(x => x.gstin !== t.gstin);
    to.templates.push(Object.assign(clone(t), { id: S.uid(), learnedIds: [], copiedFrom: client.name }));
    S.Clients.upsert(to);
    $('#tplView').innerHTML = '';
    toast('Format "' + t.name + '" copied to ' + to.name + '.');
  });
  $('#btnTplExport').addEventListener('click', () => {
    if (!client || !(client.templates || []).length) return toast('There are no formats to export for this client.', true);
    const data = { app: G.BRAND_TAB, type: 'invoice-formats', version: 1, exportedAt: new Date().toISOString(), client: { name: client.name, gstin: client.gstin }, templates: client.templates };
    UI.saveAs(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), 'SHAHSOL Formats - ' + safe(client.name) + ' - ' + fileStamp() + '.json');
    toast(client.templates.length + ' format(s) prepared. Choose where to save the file.');
  });
  $('#btnTplImport').addEventListener('click', () => { if (!client) return toast('Choose a client first.', true); $('#fileTplImport').click(); });
  $('#fileTplImport').addEventListener('change', async e => {
    const file = e.target.files[0]; e.target.value = '';
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      const list = Array.isArray(data) ? data : data.templates;
      if (!Array.isArray(list) || !list.every(t => t && t.gstin && t.fields)) throw new Error('This is not a formats file exported from this tool.');
      client.templates = client.templates || [];
      let added = 0, replaced = 0;
      for (const t of list) {
        const i = client.templates.findIndex(x => x.gstin === t.gstin);
        const copy = Object.assign(clone(t), { id: i >= 0 ? client.templates[i].id : S.uid(), learnedIds: [] });
        if (i >= 0) { client.templates[i] = copy; replaced++; } else { client.templates.push(copy); added++; }
      }
      S.Clients.upsert(client); renderFormats();
      toast('Formats imported for ' + client.name + ': ' + added + ' new, ' + replaced + ' replaced.');
    } catch (err) { toast('Could not import: ' + err.message, true); }
  });

  // ---- label dictionary
  function currentLabels() { return S.Settings.get().labels || X.DEFAULT_LABELS; }
  function renderLabels() {
    const L = currentLabels();
    $('#lblGrid').innerHTML = Object.entries(X.LABEL_FIELDS).map(([k, name]) =>
      '<label class="lbl-box"><span>' + esc(name) + '</span><textarea data-lbl="' + k + '" rows="6">' + esc((L[k] || X.DEFAULT_LABELS[k]).join('\n')) + '</textarea></label>').join('');
  }
  $('#btnLblSave').addEventListener('click', () => {
    const labels = {};
    $$('#lblGrid textarea').forEach(t => { labels[t.dataset.lbl] = [...new Set(t.value.split('\n').map(x => x.trim()).filter(Boolean))]; });
    S.Settings.set({ labels }); X.setLabels(labels); renderLabels();
    toast('Labels saved. They are used for every invoice read from now on (use "Read all files again" for invoices already read).');
  });
  $('#btnLblReset').addEventListener('click', () => {
    if (!confirm('Go back to the built-in labels? Labels you added will be removed.')) return;
    S.Settings.set({ labels: null }); X.setLabels(null); renderLabels(); toast('Built-in labels restored.');
  });

  // ---- test formats
  const TEST_COLS = ['File Name', 'Invoice No', 'Invoice Date', 'Supplier GSTIN', 'Supplier Name', 'Recipient GSTIN', 'Recipient Name', 'Place of Supply', 'HSN/SAC', 'Taxable Value', 'Tax Amount', 'Invoice Total'];
  const TEST_FIELDS = [['invoiceNo', 'Invoice No'], ['invoiceDate', 'Invoice Date'], ['supplierGstin', 'Supplier GSTIN'], ['supplierName', 'Supplier Name'], ['recipientGstin', 'Recipient GSTIN'], ['recipientName', 'Recipient Name'], ['posCode', 'Place of Supply'], ['hsn', 'HSN/SAC'], ['taxable', 'Taxable Value'], ['tax', 'Tax Amount'], ['total', 'Invoice Total']];
  $('#btnTestTemplate').addEventListener('click', () => {
    const ws = XLSX.utils.aoa_to_sheet([TEST_COLS, ['DMW-101.pdf', 'DMW-101', '02-11-2026', '27AAAPD1234K1Z5', 'DEMO METAL WORKS', '23AABCT5678L1ZX', 'EXAMPLE TRADING CO', '23', '997313', 50000, 9000, 59000]]);
    ws['!cols'] = TEST_COLS.map(c => ({ wch: Math.max(14, c.length + 4) }));
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, 'Correct values'); G.brandWorkbook(wb, 'Test Formats sheet');
    XLSX.writeFile(wb, 'Test Formats - correct values.xlsx');
    toast('Test sheet template prepared. Choose where to save the file. Replace the example row with your own invoices.');
  });
  const tnorm = s => String(s === null || s === undefined ? '' : s).toUpperCase().replace(/[^A-Z0-9]+/g, ' ').trim();
  function cellDate(v) {
    if (v instanceof Date) return v.getFullYear() + '-' + String(v.getMonth() + 1).padStart(2, '0') + '-' + String(v.getDate()).padStart(2, '0');
    if (typeof v === 'number') { const d = new Date(Math.round((v - 25569) * 86400000)); return d.toISOString().slice(0, 10); }
    return G.parseDate(String(v || '').trim()) || '';
  }
  function compareOne(k, exp, got) {
    if (exp === null || exp === undefined || String(exp).trim() === '') return null; // not given: not counted
    if (k === 'invoiceDate') return cellDate(exp) === got;
    if (k === 'posCode') { const e = /^\d{1,2}$/.test(String(exp).trim()) ? String(exp).trim().padStart(2, '0') : G.stateCodeFromText(String(exp)); return e === got; }
    if (k === 'taxable' || k === 'tax' || k === 'total') { const e = typeof exp === 'number' ? exp : G.num(String(exp)); return e !== null && got !== null && got !== undefined && Math.abs(e - got) <= 1; }
    if (k === 'hsn') { const e = String(exp).split(/[,\s]+/).filter(Boolean); return e.length > 0 && e.every(x => (got || []).includes(x)); }
    if (k === 'supplierGstin' || k === 'recipientGstin') return tnorm(exp).replace(/\s/g, '') === tnorm(got).replace(/\s/g, '');
    return tnorm(exp) === tnorm(got);
  }
  const gotVal = (k, f) => k === 'hsn' ? (f.hsnList || []) : k === 'tax' ? G.round2((f.cgst || 0) + (f.sgst || 0) + (f.igst || 0)) : f[k];
  function showTest(results) {
    const byField = {}, bySup = {};
    for (const r of results) {
      const sk = r.supplier || '(unknown supplier)';
      bySup[sk] = bySup[sk] || { ok: 0, n: 0, files: 0 }; bySup[sk].files++;
      for (const [k] of TEST_FIELDS) {
        const c = r.cmp[k]; if (c === null || c === undefined) continue;
        byField[k] = byField[k] || { ok: 0, n: 0 }; byField[k].n++; if (c) byField[k].ok++;
        bySup[sk].n++; if (c) bySup[sk].ok++;
      }
    }
    const pctCell = (ok, n) => { const p = n ? Math.round(ok / n * 100) : null; return '<td class="r"><span class="pill ' + (p === null ? 'info' : p === 100 ? 'ok' : p >= 80 ? 'warn' : 'err') + '">' + (p === null ? '-' : p + '%') + '</span> <span class="muted small">' + ok + '/' + n + '</span></td>'; };
    const all = Object.values(byField).reduce((a, x) => ({ ok: a.ok + x.ok, n: a.n + x.n }), { ok: 0, n: 0 });
    $('#testOut').innerHTML = '<h3>Result: ' + results.length + ' invoice(s), overall accuracy ' + (all.n ? Math.round(all.ok / all.n * 100) : 0) + '%</h3><div class="grid-2"><div><b>By field</b><table class="tbl small"><thead><tr><th>Field</th><th class="r">Accuracy</th></tr></thead><tbody>' +
      TEST_FIELDS.filter(([k]) => byField[k]).map(([k, n]) => '<tr><td>' + n + '</td>' + pctCell(byField[k].ok, byField[k].n) + '</tr>').join('') + '</tbody></table></div>' +
      '<div><b>By supplier (format)</b><table class="tbl small"><thead><tr><th>Supplier</th><th class="r">Invoices</th><th class="r">Accuracy</th></tr></thead><tbody>' +
      Object.entries(bySup).map(([s, v]) => '<tr><td>' + esc(s) + '</td><td class="r">' + v.files + '</td>' + pctCell(v.ok, v.n) + '</tr>').join('') + '</tbody></table>' +
      '<p class="muted small">Below 100%: open one invoice of that supplier, correct the values and teach the format. Then test again.</p></div></div>' +
      '<details class="raw"><summary>Differences, invoice by invoice</summary><table class="tbl small"><thead><tr><th>File</th><th>Field</th><th>Correct value</th><th>Tool read</th></tr></thead><tbody>' +
      results.flatMap(r => r.err ? [['<tr><td>' + esc(r.file) + '</td><td colspan="3" class="err">' + esc(r.err) + '</td></tr>']] : TEST_FIELDS.filter(([k]) => r.cmp[k] === false).map(([k, n]) => '<tr><td>' + esc(r.file) + '</td><td>' + n + '</td><td>' + esc(r.exp[k]) + '</td><td>' + esc(Array.isArray(r.got[k]) ? r.got[k].join(', ') : r.got[k]) + '</td></tr>')).join('') + '</tbody></table></details>';
  }
  async function runTests(jobs) {
    const results = [];
    let n = 0;
    for (const j of jobs) {
      $('#testOut').innerHTML = '<div class="muted">Testing ' + (++n) + ' of ' + jobs.length + ': ' + esc(j.file.name) + '…</div>';
      try {
        const read0 = await X.readFile(j.file, () => { }, { pageRange: j.part ? [j.part.from, j.part.to] : null });
        const read = j.part ? X.subRead(read0, j.part.pages) : read0;
        const p = X.parseInvoice(read, client, partyMap());
        const cmp = {}, got = {};
        for (const [k] of TEST_FIELDS) { got[k] = gotVal(k, p.f); cmp[k] = compareOne(k, j.exp[k], got[k]); }
        results.push({ file: j.file.name, supplier: (p.templateName ? p.templateName + ' – ' : '') + (j.exp.supplierGstin || p.f.supplierGstin || ''), cmp, exp: j.exp, got });
      } catch (e) { results.push({ file: j.file.name, supplier: '', cmp: {}, exp: {}, got: {}, err: e.message }); }
    }
    showTest(results);
  }
  $('#btnTestRun').addEventListener('click', async () => {
    if (!client) return toast('Choose a client first.', true);
    const sheet = $('#fileTestSheet').files[0], files = [...$('#fileTestInv').files];
    if (!sheet || !files.length) return toast('Please choose the Excel sheet and the invoice files first.', true);
    try {
      const wb = XLSX.read(await sheet.arrayBuffer(), { cellDates: true });
      const rows = XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { defval: '' });
      const key = s => String(s || '').trim().toLowerCase().replace(/\.(pdf|jpe?g|png)$/, '');
      const map = { 'Invoice No': 'invoiceNo', 'Invoice Date': 'invoiceDate', 'Supplier GSTIN': 'supplierGstin', 'Supplier Name': 'supplierName', 'Recipient GSTIN': 'recipientGstin', 'Recipient Name': 'recipientName', 'Place of Supply': 'posCode', 'HSN/SAC': 'hsn', 'Taxable Value': 'taxable', 'Tax Amount': 'tax', 'Invoice Total': 'total' };
      const jobs = [], missing = [];
      for (const f of files) {
        const row = rows.find(r => key(r['File Name']) === key(f.name));
        if (!row) { missing.push(f.name); continue; }
        const exp = {}; for (const [col, k] of Object.entries(map)) exp[k] = row[col];
        jobs.push({ file: f, exp });
      }
      if (!jobs.length) return toast('None of the chosen files is listed in the sheet (column "File Name").', true);
      await runTests(jobs);
      if (missing.length) toast(missing.length + ' file(s) were not in the sheet and were skipped: ' + missing.slice(0, 3).join(', '), true);
    } catch (e) { console.error(e); toast('The test could not run: ' + e.message, true); }
  });
  $('#btnTestReviewed').addEventListener('click', async () => {
    if (!client) return toast('Choose a client first.', true);
    const rev = invoices.filter(i => i.reviewed);
    if (!rev.length) return toast('No reviewed invoices yet for ' + client.name + '. Review some invoices first.', true);
    const jobs = [];
    for (const inv of rev) {
      const rec = await S.Files.get(inv.id); if (!rec || !rec.blob) continue;
      const exp = {}; for (const [k] of TEST_FIELDS) exp[k] = k === 'hsn' ? (inv.f.hsnList || []).join(', ') : k === 'tax' ? G.round2((inv.f.cgst || 0) + (inv.f.sgst || 0) + (inv.f.igst || 0)) : k === 'invoiceDate' ? G.showDate(inv.f.invoiceDate) : inv.f[k];
      jobs.push({ file: new File([rec.blob], inv.fileName, { type: inv.fileType || rec.blob.type }), exp, part: inv.part || null });
    }
    await runTests(jobs);
  });

  async function init() {
    if (X.IS_FILE) $('#fileModeBanner').hidden = false;
    const missing = [['pdfjsLib', 'PDF reader'], ['Tesseract', 'OCR'], ['jsQR', 'QR reader'], ['XLSX', 'Excel writer']].filter(([g]) => !window[g]).map(x => x[1]);
    if (missing.length) toast('Some library files are missing from the "libs" folder: ' + missing.join(', ') + '. Please copy the full tool folder again.', true);
    fyOptions(); applySettings(); showRules(); renderCodeTable(); showTallyOpts();
    window.addEventListener('store-error', e => toast(e.detail, true));
    // password first: nothing is read until the data is unlocked
    const gate = await window.Security.start();
    window.__imUnsaved = () => !!((rv && rv.dirty) || setupDirty());
    const nDrafts = Object.keys(S.Drafts.all()).length;
    if (nDrafts) setTimeout(() => toast('Unsaved changes of ' + nDrafts + ' invoice(s) were kept as a draft. Open the invoice to recover them.'), 4000);
    $('#storageNote').innerHTML = 'Everything (clients, invoices, uploaded files, change history) is saved, <b>encrypted with your password</b>, in <span class="nw mono">' + esc(S.dataDir()) + '</span> on this computer. Save an encrypted backup regularly and keep it somewhere safe.';
    if (gate && gate.protectedNow) toast('Your data is now protected: ' + gate.protectedNow + ' item(s) were locked with your password.');
    applySettings();
    const s = S.Settings.get();
    X.setLabels(s.labels);
    $$('input[name=regScope], input[name=excScope]').forEach(x => { x.checked = x.value === (s.exportScope || 'all'); });
    window.ClientImport.init({ onImported: () => { renderClientList(); if (client) { client = S.Clients.get(client.id) || client; if (!formDirty) fillForm(client); updateChip(); } } });
    // Never pre-select the last client: the user chooses the client every time (avoids posting into the wrong client).
    fillForm(null); showForm(false); renderClientList(); updateChip();
    if (s.activeClientId) S.Settings.set({ activeClientId: '' });
  }
  init().catch(e => { console.error(e); toast('The tool could not start: ' + e.message, true); });
})();
