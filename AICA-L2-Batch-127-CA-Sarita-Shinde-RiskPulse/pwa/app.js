/* RiskPulse pocket dashboard (Day 4 web app: HTML front end, runs offline, installable).
   Python is the back end: it runs the engine and writes data/riskpulse_data.js. This app reads that file and lets the
   approver record decisions on the device (browser storage). No server, no cloud database, no data leaves the device. */
(function () {
  'use strict';
  var D = window.RISKPULSE_DATA, R = window.RP, main = document.getElementById('main');
  if (!D || !R) { main.innerHTML = '<div class="card"><b>Data file missing.</b> Run <code>python export_pwa_data.py</code> and reload.</div>'; return; }
  var esc = R.esc, CUR = D.meta.currency || 'USD', KEY = 'riskpulse.decisions.v1', mem = {};
  var S = { cycle: D.cycles.length, tab: 'overview', caseId: null }, deferredInstall = null, swState = 'checking';

  /* ---------------------------------------------------------------- storage (decisions live on this device) */
  function loadAll() { try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return JSON.parse(JSON.stringify(mem)); } }
  function saveAll(o) { mem = o; try { localStorage.setItem(KEY, JSON.stringify(o)); } catch (e) { /* private mode: keep in memory */ } }
  function bucket() { var all = loadAll(), k = 'c' + S.cycle; all[k] = all[k] || { reg: {}, aud: {} }; all.approver = all.approver || ''; return { all: all, v: all[k] }; }
  function setDecision(kind, id, val) { var b = bucket(); b.v[kind][id] = val; saveAll(b.all); render(); }

  function cy() { return D.cycles[S.cycle - 1]; }
  function money(x) { return CUR + ' ' + R.fmt(x); }
  function chipKind(k) { return k === 'Control signal' ? '<span class="chip ctl">control signal</span>' : '<span class="chip for">forensic indicator</span>'; }
  function chipSev(s) { return '<span class="chip s' + s + '">severity ' + s + '</span>'; }
  function rate(r) { return '<span class="chip ' + r + '">' + r + '</span>'; }

  /* ---------------------------------------------------------------- what the approved decisions do */
  function effective() {
    var c = cy(), d = bucket().v.reg, out = {};
    c.register.forEach(function (r) {
      var p = c.proposals.filter(function (x) { return x.risk_id === r.id; })[0];
      var moved = p && (p.action === 'Raise' || p.action === 'Cool') && d[r.id] === 'Approved';
      out[r.id] = moved ? { L: p.new_L, score: p.new_score, rating: p.new_rating, moved: true } : { L: r.L, score: r.score, rating: r.rating, moved: false };
    });
    return out;
  }
  function heatItems() {
    var eff = effective();
    return cy().register.map(function (r) { var e = eff[r.id];
      return { id: r.id, I: r.I, L: r.L, rating: r.rating, toL: e.moved ? e.L : null, toRating: e.moved ? e.rating : null }; });
  }
  function programme() {
    var c = cy(), eff = effective(), d = bucket().v.aud, rows = [], now = 0, after = 0;
    c.audit.forEach(function (a) {
      now += a.hrs_from;
      if (a.special) { rows.push({ kind: 'keep', a: a }); after += a.hrs_from; return; }
      var rating = eff[a.risk_id].rating, o = a.outcomes[rating];
      var changed = o.q !== a.q_from || o.p !== a.prio_from || o.h !== a.hrs_from, dec = d[a.audit_id] || 'Pending';
      rows.push({ kind: 'row', a: a, o: o, rating: rating, changed: changed, dec: dec });
      after += (changed && dec === 'Approved') ? o.h : a.hrs_from;
    });
    c.special.forEach(function (s) { var dec = d[s.audit_id] || 'Pending'; rows.push({ kind: 'new', a: s, dec: dec }); if (dec === 'Approved') after += s.hrs_to; });
    return { rows: rows, now: now, after: after };
  }
  function decButtons(kind, id, dec) {
    return '<div class="btns">' + ['Approved', 'Rejected', 'Pending'].map(function (v) {
      return '<button class="btn' + (dec === v ? (v === 'Approved' ? ' ok' : v === 'Rejected' ? ' no' : ' on') : '') + '" data-act="' + kind + '" data-id="' + esc(id) + '" data-val="' + v + '">' + v + '</button>';
    }).join('') + '</div>';
  }

  /* ---------------------------------------------------------------- views */
  function kpi(label, value, sub) { return '<div class="kpi"><small>' + esc(label) + '</small><b>' + esc(value) + '</b>' + (sub ? '<i>' + esc(sub) + '</i>' : '') + '</div>'; }

  function vOverview() {
    var c = cy(), k = c.kpi, h = '';
    h += '<div class="kpis">' + kpi('Tests that ran', k.tests_ran + ' of ' + k.tests_total) + kpi('Findings flagged', k.flagged, k.control + ' control · ' + k.forensic + ' forensic') +
      kpi('Cleared with a reason', k.cleared) + kpi('Connected cases', k.cases) + kpi('Money exposure', money(k.exposure)) + kpi('Personal records', R.fmt(k.records)) + '</div>';
    h += '<div class="card"><h2>The loop, cycle by cycle</h2>' + D.cycles.map(function (x) {
      return '<div class="row"><span><b>Cycle ' + x.n + '</b> · ' + x.kpi.tests_ran + '/' + x.kpi.tests_total + ' tests · ' + x.kpi.flagged + ' flagged · ' + x.kpi.cases + ' cases</span><span>' + money(x.kpi.exposure) + '</span></div>';
    }).join('') + '<p class="mute">The register sets how deep the tests go. Approved changes unlock deeper tests in the next cycle, which reveal more and clear false alarms.</p></div>';
    h += '<div class="card"><h2>Risk heat map</h2><div class="chart">' + R.heatSVG(heatItems()) + '</div><p class="mute">Open the <b>Register</b> tab and approve proposals: the risks move, with an arrow from the old position.</p></div>';
    var top = c.alerts.filter(function (a) { return a.level === 'CRITICAL' || a.level === 'HIGH'; }).slice(0, 4);
    if (top.length) h += '<div class="card"><h2>Top alerts</h2>' + top.map(function (a) { return '<p><span class="chip s3">' + esc(a.level) + '</span>' + esc(a.message) + '</p>'; }).join('') + '</div>';
    h += '<p class="dis">' + esc(D.meta.disclaimer) + '</p>';
    return h;
  }

  function vCases() {
    var c = cy();
    if (S.caseId) return vCase(c.cases.filter(function (x) { return x.id === S.caseId; })[0]);
    var h = '<p class="mute">Findings that share an account, vendor or acting person are connected into one case. Tap a case for the story.</p>';
    c.cases.forEach(function (x) {
      h += '<button class="case' + (x.sev >= 3 ? ' hi' : '') + '" data-act="case" data-id="' + esc(x.id) + '"><span class="amt">' + (x.exposure ? esc(money(x.exposure)) : esc(R.fmt(x.records) + ' records')) + '</span>' +
        '<b>' + esc(x.id) + ' · ' + esc(x.title) + '</b><br>' + chipSev(x.sev) + '<span class="chip pat">' + esc(x.pattern) + '</span><span class="chip">risks ' + esc(x.risks.join(', ')) + '</span>' +
        '<div class="mute">' + esc(x.headline) + '</div></button>';
    });
    return h;
  }
  function vCase(x) {
    var h = '<button class="back" data-act="back">‹ All cases</button><div class="card"><h2>' + esc(x.id) + ' · ' + esc(x.title) + '</h2>' + chipSev(x.sev) +
      '<span class="chip pat">' + esc(x.pattern) + '</span>';
    h += '<p><b>' + (x.exposure ? esc(money(x.exposure)) : '') + '</b>' + (x.exposure && x.records ? ' · ' : '') + (x.records ? '<b>' + esc(R.fmt(x.records)) + ' personal records</b>' : '') + '</p><p class="mute">' + esc(x.summary) + '</p></div>';
    h += '<div class="card"><h2>What the evidence says</h2><ul class="tight">' + x.items.map(function (i) {
      return '<li><span class="chip lv">' + esc(i.test) + ' · ' + esc(i.depth) + '</span>' + chipKind(i.kind) + ' ' + esc(i.detail) + '</li>'; }).join('') + '</ul></div>';
    h += '<div class="card"><h2>Who and what is connected</h2><div class="chart">' + R.networkSVG(x) + '</div></div>';
    var tl = R.timelineSVG(x);
    if (tl) h += '<div class="card"><h2>Timeline: activity against approver leave</h2><div class="chart">' + tl + '</div></div>';
    h += '<div class="card"><h2>Questions for management</h2><ol class="tight">' + x.questions.map(function (q) { return '<li>' + esc(q) + '</li>'; }).join('') + '</ol>' +
      '<h3>Next audit steps</h3><ol class="tight">' + x.steps.map(function (q) { return '<li>' + esc(q) + '</li>'; }).join('') + '</ol></div>';
    return h;
  }

  function vRegister() {
    var c = cy(), b = bucket(), d = b.v.reg, changed = c.proposals.filter(function (p) { return p.action === 'Raise' || p.action === 'Cool'; });
    var h = '<div class="card"><h2>Risk register: proposals</h2><p class="mute"><b>Independence:</b> RiskPulse proposes; it never rewrites the register. The risk owner and the Head of Internal Audit decide, with the reason and evidence. Decisions are saved on this device.</p>' +
      '<p><b>Approver</b></p><input type="text" id="approver" placeholder="Name or role recorded with your decisions" value="' + esc(b.all.approver || '') + '">' +
      '<div class="btns"><button class="btn primary" data-act="regall">Approve all ' + changed.length + ' proposed changes</button></div></div>';
    h += '<div class="card"><h2>Heat map after approved changes</h2><div class="chart">' + R.heatSVG(heatItems()) + '</div></div>';
    c.proposals.forEach(function (p) {
      var move = p.action === 'Raise' || p.action === 'Cool', dec = d[p.risk_id] || 'Pending';
      h += '<div class="card"><b>' + esc(p.risk_id) + ' · ' + esc(p.risk) + '</b><div class="mute">Owner: ' + esc(p.owner) + '</div>' +
        '<p>' + rate(p.rating) + ' ' + p.score + (move ? ' → <b>' + p.new_score + '</b> ' + rate(p.new_rating) + ' <span class="lv ' + (p.action === 'Raise' ? 'up' : 'down') + '">' + (p.action === 'Raise' ? '▲ raise' : '▼ cool') + '</span>' : ' · ' + esc(p.action.toLowerCase())) + '</p>' +
        '<p class="mute">Depth ' + esc(p.depth) + (move ? ' → ' + esc(p.new_depth) : '') + '</p><p class="mute">' + esc(p.reasons.join('; ')) + '</p>' + (move ? decButtons('reg', p.risk_id, dec) : '') + '</div>';
    });
    return h;
  }

  function vProgramme() {
    var P = programme(), h = '<div class="card"><h2>Audit programme refresh</h2><p class="mute">Priority, quarter and hours follow the approved risk ratings (decide on the Register tab first). Low-risk areas move later but are never dropped.</p>' +
      '<div class="kpis">' + kpi('Hours now', R.fmt(P.now)) + kpi('Hours after approved changes', R.fmt(P.after), (P.after - P.now >= 0 ? '+' : '') + R.fmt(P.after - P.now)) + '</div>' +
      '<div class="btns"><button class="btn primary" data-act="audall">Approve all changes</button></div></div>';
    P.rows.forEach(function (r) {
      var a = r.a;
      if (r.kind === 'keep') { h += '<div class="card"><b>' + esc(a.audit_id) + ' · ' + esc(a.title) + '</b><div class="mute">Special review already in the programme · ' + esc(a.q_from) + ' · ' + a.hrs_from + ' h</div></div>'; return; }
      if (r.kind === 'new') { h += '<div class="card"><b>➕ ' + esc(a.audit_id) + ' · ' + esc(a.title) + '</b><div class="mute">' + esc(a.reason) + '</div><p>' + esc(a.q_to) + ' · priority ' + esc(a.prio_to) + ' · <b>' + a.hrs_to + ' h</b></p>' + decButtons('aud', a.audit_id, r.dec) + '</div>'; return; }
      h += '<div class="card"><b>' + esc(a.audit_id) + ' · ' + esc(a.title) + '</b><div class="mute">' + esc(a.risk_id) + ' is ' + esc(r.rating) + '</div>' +
        (r.changed ? '<p>Quarter ' + esc(a.q_from) + ' → <b>' + esc(r.o.q) + '</b> · priority ' + esc(a.prio_from) + ' → <b>' + esc(r.o.p) + '</b> · hours ' + a.hrs_from + ' → <b>' + r.o.h + '</b></p>' + decButtons('aud', a.audit_id, r.dec)
          : '<p class="mute">No change · ' + esc(a.q_from) + ' · ' + esc(a.prio_from) + ' · ' + a.hrs_from + ' h</p>') + '</div>';
    });
    return h;
  }

  function vAlerts() {
    var c = cy(), cs = { CRITICAL: 's3', HIGH: 's2', DUE: 'lv', GAP: 's1' };
    return '<p class="mute">Alerts are kept locally. They are never emailed.</p>' + c.alerts.map(function (a) {
      return '<div class="card"><span class="chip ' + (cs[a.level] || '') + '">' + esc(a.level) + '</span><span class="chip">' + esc(a.risk) + '</span><div>' + esc(a.message) + '</div></div>'; }).join('');
  }

  function vExport() {
    var b = bucket(), nReg = Object.keys(b.v.reg).length, nAud = Object.keys(b.v.aud).length;
    var h = '<div class="card"><h2>Your decisions (cycle ' + S.cycle + ')</h2><p class="mute">' + nReg + ' risk decision(s) and ' + nAud + ' programme decision(s) are saved on this device.</p>' +
      '<div class="btns"><button class="btn primary" data-act="dl-json">Download decisions (JSON)</button><button class="btn" data-act="dl-csv">Download decisions (CSV)</button><button class="btn no" data-act="reset">Clear this cycle’s decisions</button></div></div>';
    h += '<div class="card"><h2>How this app fits</h2><ul class="tight"><li><b>Back end (Python, on the laptop):</b> runs the 32 forensic tests, builds the cases and proposals, and writes <code>data/riskpulse_data.js</code>.</li>' +
      '<li><b>Front end (this app):</b> plain HTML, CSS and JavaScript. No libraries, no cloud database, no network calls.</li><li><b>Offline:</b> ' +
      (swState === 'ready' ? 'the app files are saved on this device, so it works without a connection.' : 'once hosted on https or localhost, the app saves itself for offline use.') + '</li>' +
      '<li><b>Install:</b> use your browser’s “Install app” or “Add to Home screen”.</li></ul>' +
      (deferredInstall ? '<div class="btns"><button class="btn primary" data-act="install">Install this app</button></div>' : '') + '</div>';
    h += '<div class="card"><h2>Data</h2><div class="row"><span>Company</span><span>' + esc(D.meta.company) + '</span></div><div class="row"><span>Review date</span><span>' + esc(D.meta.as_of) + '</span></div>' +
      '<div class="row"><span>Generated</span><span>' + esc(D.meta.generated) + '</span></div><div class="row"><span>Currency label</span><span>' + esc(CUR) + '</span></div></div><p class="dis">' + esc(D.meta.disclaimer) + '</p>';
    return h;
  }

  /* ---------------------------------------------------------------- shell */
  var VIEWS = { overview: vOverview, cases: vCases, register: vRegister, programme: vProgramme, alerts: vAlerts, export: vExport };
  function render() {
    document.getElementById('cycles').innerHTML = D.cycles.map(function (c) { return '<button class="seg' + (c.n === S.cycle ? ' on' : '') + '" data-act="cycle" data-n="' + c.n + '">Cycle ' + c.n + '</button>'; }).join('');
    Array.prototype.forEach.call(document.querySelectorAll('nav button'), function (b) { b.classList.toggle('on', b.getAttribute('data-tab') === S.tab); });
    main.innerHTML = VIEWS[S.tab]();
  }
  function download(name, text, type) {
    var blob = new Blob([text], { type: type }), a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 600);
  }
  function exportRows() {
    var b = bucket(), c = cy(), rows = [];
    c.proposals.forEach(function (p) { if (b.v.reg[p.risk_id]) rows.push({ type: 'Risk rating', id: p.risk_id, item: p.risk, from: p.score + ' ' + p.rating, to: p.new_score + ' ' + p.new_rating, decision: b.v.reg[p.risk_id] }); });
    c.audit.concat(c.special.map(function (s) { return { audit_id: s.audit_id, title: s.title, special: true }; })).forEach(function (a) {
      if (b.v.aud[a.audit_id]) rows.push({ type: 'Audit programme', id: a.audit_id, item: a.title, from: '', to: '', decision: b.v.aud[a.audit_id] }); });
    return rows;
  }

  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-act],[data-tab]');
    if (!t) return;
    var tab = t.getAttribute('data-tab'), a = t.getAttribute('data-act'), id = t.getAttribute('data-id'), val = t.getAttribute('data-val');
    if (tab) { S.tab = tab; S.caseId = null; render(); window.scrollTo(0, 0); return; }
    if (a === 'cycle') { S.cycle = +t.getAttribute('data-n'); S.caseId = null; render(); }
    else if (a === 'case') { S.caseId = id; render(); window.scrollTo(0, 0); }
    else if (a === 'back') { S.caseId = null; render(); }
    else if (a === 'reg' || a === 'aud') { setDecision(a, id, val); }
    else if (a === 'regall') { var b = bucket(); cy().proposals.forEach(function (p) { if (p.action === 'Raise' || p.action === 'Cool') b.v.reg[p.risk_id] = 'Approved'; }); saveAll(b.all); render(); }
    else if (a === 'audall') { var b2 = bucket(), P = programme(); P.rows.forEach(function (r) { if ((r.kind === 'row' && r.changed) || r.kind === 'new') b2.v.aud[r.a.audit_id] = 'Approved'; }); saveAll(b2.all); render(); }
    else if (a === 'dl-json') {
      var bb = bucket();
      download('riskpulse_decisions_cycle' + S.cycle + '.json', JSON.stringify({ app: 'RiskPulse pocket dashboard', company: D.meta.company, cycle: S.cycle, approver: bb.all.approver || '', exported: new Date().toISOString(), decisions: exportRows() }, null, 2), 'application/json');
    }
    else if (a === 'dl-csv') {
      var bc = bucket(), q = function (s) { return '"' + String(s == null ? '' : s).replace(/"/g, '""') + '"'; };
      var lines = ['cycle,type,id,item,from,to,decision,approver,exported'].concat(exportRows().map(function (r) { return [S.cycle, r.type, r.id, r.item, r.from, r.to, r.decision, bc.all.approver || '', new Date().toISOString()].map(q).join(','); }));
      download('riskpulse_decisions_cycle' + S.cycle + '.csv', lines.join('\r\n'), 'text/csv');
    }
    else if (a === 'reset') { var br = bucket(); br.v.reg = {}; br.v.aud = {}; saveAll(br.all); render(); }
    else if (a === 'install' && deferredInstall) { deferredInstall.prompt(); deferredInstall = null; render(); }
  });
  document.addEventListener('change', function (e) { if (e.target && e.target.id === 'approver') { var b = bucket(); b.all.approver = e.target.value; saveAll(b.all); } });
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferredInstall = e; if (S.tab === 'export') render(); });

  if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) {
    navigator.serviceWorker.register('./sw.js').then(function () { return navigator.serviceWorker.ready; })
      .then(function () { swState = 'ready'; document.getElementById('sub').textContent = 'Works offline · fictional demo data'; if (S.tab === 'export') render(); }).catch(function () { swState = 'off'; });
  }
  render();
})();
