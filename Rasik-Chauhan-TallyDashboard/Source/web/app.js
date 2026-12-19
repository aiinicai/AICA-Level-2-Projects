/* Tally Business Dashboard - user interface. Offline, no libraries. */
(function () {
  'use strict';
  const E = window.TallyEngine;
  const TABLES = ['Company', 'Groups', 'Ledgers', 'VoucherTypes', 'Vouchers', 'LedgerEntries', 'CostCentres', 'CostAllocations', 'BillAllocations', 'Stock', 'StockItems', 'StockMoves'];
  const TABS = [
    ['summary', 'MD report (2 pages)'], ['compare', 'Compare periods'], ['mgmt', 'Management report + annexures'], ['msod', 'MSOD / Drawing power'], ['health', 'Ratio sheet (business health)'], ['bankrep', 'Bank ratios & interest'], ['cma', 'CMA data (projection)'], ['mpl', 'Monthly P&L report'], ['mis', 'MIS report'], ['tds', 'TDS (income tax)'], ['cd3', 'Form 3CD (tax audit)'], ['dep', 'Depreciation'], ['g2b', 'GSTR-2B reconciliation'], ['ceo', 'CEO summary'], ['inputs', 'Input sheet (all variables)'], ['pay', 'Payments due + MSME'], ['states', 'State-wise sales & parties'], ['sales', 'Sales'], ['expenses', 'Expenses'], ['sites', 'Site-wise profit'], ['ledgers', 'Ledger & cost-centre wise'],
    ['debtors', 'Debtors'], ['creditors', 'Creditors'], ['cashbank', 'Cash & bank flow'], ['cash', 'Cash control'],
    ['rp', 'Receipts & payments'], ['gst', 'GST report'], ['ratios', 'Other ratios'], ['advice', 'Suggestions'], ['settings', 'Settings'], ['backup', 'Backup & restore']
  ];

  const GROUPS = [
    ['Management', ['summary', 'health', 'ceo', 'mis', 'mgmt', 'compare', 'sites', 'ledgers', 'expenses', 'cashbank', 'cash', 'rp', 'ratios', 'advice']],
    ['Sales & Debtors', ['states', 'sales', 'debtors']],
    ['Creditors', ['creditors', 'pay']],
    ['Financial', ['health', 'msod', 'bankrep', 'cma', 'mpl', 'inputs']],
    ['GST', ['gst']],
    ['Statutory', ['tds', 'cd3', 'dep', 'g2b']],
    ['Setup', ['settings', 'backup']]
  ];
  const groupOf = k => { for (const g of GROUPS) if (g[1].indexOf(k) >= 0) return g; return GROUPS[0]; };
  function renderTabs() {
    let gb = $('#gbar');
    if (!gb) { gb = document.createElement('div'); gb.id = 'gbar'; const sb = document.createElement('div'); sb.id = 'sbar'; const m = document.querySelector('main'); m.insertBefore(sb, m.firstChild); m.insertBefore(gb, m.firstChild); }
    const g = groupOf(st.tab), name = k => (TABS.find(t => t[0] === k) || [k, k])[1];
    st.lastIn = st.lastIn || {}; st.lastIn[g[0]] = st.tab;
    gb.innerHTML = GROUPS.map(x => '<button data-tab="' + (st.lastIn[x[0]] || x[1][0]) + '" class="' + (x === g ? 'on' : '') + '">' + x[0] + '</button>').join('');
    $('#sbar').innerHTML = g[1].length > 1 ? g[1].map(k => '<button data-tab="' + k + '" class="' + (k === st.tab ? 'on' : '') + '">' + esc(name(k)) + '</button>').join('') : '';
    $('#sbar').style.display = g[1].length > 1 ? '' : 'none';
  }
  const st = { M: null, R: null, settings: {}, tab: 'summary', server: true, refreshing: false, S: null, gate: null, link: null };
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // ------------------------------------------------------------ formatting
  const inr0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  const inr2 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  function money(v) { if (v == null || v === '') return ''; if (!isFinite(v)) return '-'; const r = Math.round(v); return r === 0 ? '0' : (r < 0 ? '(' + inr0.format(-r) + ')' : inr0.format(r)); }
  function short(v) {
    if (v == null || !isFinite(v)) return '-';
    const a = Math.abs(v), s = v < 0 ? '-' : '';
    if (a >= 1e7) return s + '₹' + (a / 1e7).toFixed(2) + ' Cr';
    if (a >= 1e5) return s + '₹' + (a / 1e5).toFixed(2) + ' L';
    return s + '₹' + inr0.format(a);
  }
  const pct = v => v == null || !isFinite(v) ? '-' : v.toFixed(1) + '%';
  const days = v => v == null || !isFinite(v) ? '-' : Math.round(v) + ' d';
  const dmy = iso => iso ? iso.slice(8, 10) + '-' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+iso.slice(5, 7) - 1] + '-' + iso.slice(2, 4) : '';
  const mon = m => ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m.slice(5, 7) - 1] + ' ' + m.slice(2, 4);
  const FMT = { rnum: x => x, money, pct, days, date: dmy, text: x => x, int: v => v == null ? '' : inr0.format(v) };
  const sum = (a, f) => sumBy(a, f);
  const sumBy = (a, f) => a.reduce((s, x) => s + (f(x) || 0), 0);
  const P = (a, b) => b ? a / b * 100 : null;

  // ------------------------------------------------------------ data access
  async function getText(url) { const r = await fetch(url, { cache: 'no-store' }); if (!r.ok) throw new Error(r.status); return r.text(); }
  async function loadData() {
    const t = {};
    await Promise.all(TABLES.map(async n => { try { t[n] = E.parseCSV(await getText('data/' + n + '.csv')); } catch (e) { t[n] = []; } }));
    if (!t.Ledgers.length) throw new Error('No Tally data found yet. Click "Refresh from Tally".');
    st.M = E.buildModel(t);
  }
  async function loadSettings() {
    try { st.settings = JSON.parse(await getText('api/settings')) || {}; st.server = true; }
    catch (e) { st.server = false; try { st.settings = JSON.parse(localStorage.getItem('tallyDashSettings') || '{}'); } catch (x) { st.settings = {}; } }
  }
  async function saveSettings() {
    const body = JSON.stringify(st.settings, null, 1);
    try { localStorage.setItem('tallyDashSettings', body); } catch (e) { }
    if (st.server) { try { await fetch('api/settings', { method: 'POST', body, headers: { 'Content-Type': 'application/json' } }); } catch (e) { } }
  }

  function compute() {
    const s = st.settings;
    const opts = { fyStartMonth: +(s.fyStartMonth || 4), overdueDays: +(s.overdueDays || 180), basis: s.basis || 'auto', apportion: s.apportion !== false,
      ledgerSite: s.ledgerSite, partySite: s.partySite, salesType: s.salesType, expenseHead: s.expenseHead, siteState: s.siteState, classOverride: s.classOverride };
    if (s.from && s.to) { opts.from = s.from; opts.to = s.to; }
    st.R = E.analyse(st.M, opts);
  }

  // ------------------------------------------------------------ header
  function renderHeader() {
    const M = st.M, R = st.R;
    $('#company').textContent = M.company || 'Tally company';
    $('#asof').textContent = 'Tally data read ' + (M.extractedAt ? dmy(M.extractedAt.slice(0, 10)) + ' ' + M.extractedAt.slice(11) : '-');
    const fys = E.fyList(M, +(st.settings.fyStartMonth || 4));
    const sel = $('#period');
    const cur = R.period.from + '|' + R.period.to;
    let html = fys.map(f => { const v = (f.from < M.extractFrom ? M.extractFrom : f.from) + '|' + f.to; return '<option value="' + v + '">' + f.label + (f.vouchers ? '' : ' (no entries)') + '</option>'; }).join('');
    const known = fys.some(f => ((f.from < M.extractFrom ? M.extractFrom : f.from) + '|' + f.to) === cur);
    if (!known) html += '<option value="' + cur + '">' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + '</option>';
    html += '<option value="custom">Custom dates…</option>';
    sel.innerHTML = html; sel.value = cur;
    $('#from').value = R.period.from; $('#to').value = R.period.to;
    const b = $('#basis');
    b.innerHTML = '<option value="cc">Sites by cost centre</option><option value="ledger">Sites by ledger mapping</option>';
    b.value = R.basis;
    b.disabled = !M.ccMaintained;
    b.title = M.ccMaintained ? 'Cost centres are maintained: switch between cost-centre and ledger-wise site reporting' : 'Cost centres are not used in this company, so sites come from ledger mapping (Settings)';
    $('#nav').innerHTML = TABS.map(([k, l]) => (k === 'summary' ? '<div class="navh">Part 1 · Summary</div>' : k === 'states' ? '<div class="navh">Part 2 · Details</div>' : k === 'settings' ? '<div class="navh">Setup</div>' : '') +
      '<button data-tab="' + k + '" class="' + (k === st.tab ? 'on' : '') + '">' + l + '</button>').join('');
  }

  // ------------------------------------------------------------ blocks
  let TBL = {};
  function kpis(items) {
    return '<div class="kpis">' + items.map(k => '<div class="kpi ' + (k.status || '') + '"><div class="kl">' + esc(k.label) + '</div><div class="kv">' + (k.html || esc(k.value)) +
      '</div>' + (k.sub ? '<div class="ks">' + k.sub + '</div>' : '') + '</div>').join('') + '</div>';
  }
  function card(title, inner, cls) { return '<section class="card ' + (cls || '') + '">' + (title ? '<h3>' + esc(title) + '</h3>' : '') + inner + '</section>'; }
  function grid(...cards) { return '<div class="grid">' + cards.join('') + '</div>'; }

  // table spec: {id, title, cols:[{k,h,f,sum}], rows, total, note, limit}
  function table(spec) {
    TBL[spec.id] = spec;
    const cols = spec.cols;
    let rows = spec.rows.slice();
    if (spec.sortK) { const k = spec.sortK, d = spec.sortD || -1; rows.sort((a, b) => { const x = a[k], y = b[k]; return (typeof x === 'number' || typeof y === 'number') ? ((x || 0) - (y || 0)) * d : String(x || '').localeCompare(String(y || '')) * d; }); }
    if (spec.filter) { const f = spec.filter.toLowerCase(); rows = rows.filter(r => cols.some(c => String(r[c.k] == null ? '' : r[c.k]).toLowerCase().indexOf(f) >= 0)); }
    const limit = spec.showAll ? rows.length : (spec.limit || 300);
    let h = '<div class="tbl" data-id="' + spec.id + '"><div class="tbar"><h3>' + esc(spec.title) + '</h3><span class="sp"></span>';
    if (spec.rows.length > 12) h += '<input class="tf" placeholder="Search…" value="' + esc(spec.filter || '') + '" data-id="' + spec.id + '">';
    h += '<button class="mini" data-x="xlsx" data-id="' + spec.id + '">Excel</button><button class="mini" data-x="csv" data-id="' + spec.id + '">CSV</button></div>';
    if (spec.note) h += '<p class="note">' + spec.note + '</p>';
    cols.forEach(c => { if (c.w == null && !isNum(c) && c.f !== 'date') { let mx = 0; rows.slice(0, 60).forEach(r => { const l = String(r[c.k] == null ? '' : r[c.k]).length; if (l > mx) mx = l; }); c.w = mx > 70 ? 360 : mx > 40 ? 220 : 0; } });
    const wst = c => c.w ? ' style="min-width:' + c.w + 'px"' : '';
    h += '<div class="tw"><table><thead><tr>' + cols.map(c => '<th data-k="' + c.k + '" data-id="' + spec.id + '" class="' + (isNum(c) ? 'n' : '') + '"' + wst(c) + '>' + esc(c.h) + (spec.sortK === c.k ? (spec.sortD > 0 ? ' ▲' : ' ▼') : '') + '</th>').join('') + '</tr></thead><tbody>';
    rows.slice(0, limit).forEach(r => {
      h += '<tr class="' + (r._cls || '') + '">' + cols.map(c => { const v = r[c.k]; const f = FMT[c.f || 'text'] || FMT.text; const neg = typeof v === 'number' && v < -0.5 && c.f === 'money'; return '<td class="' + (isNum(c) ? 'n' : '') + (neg ? ' neg' : '') + '"' + wst(c) + '>' + esc(f(v)) + '</td>'; }).join('') + '</tr>';
    });
    if (!rows.length) h += '<tr><td colspan="' + cols.length + '" class="empty">No entries for this period.</td></tr>';
    h += '</tbody>';
    if (spec.total !== false && rows.length > 1 && cols.some(c => c.f === 'money' && c.sum !== false)) {
      h += '<tfoot><tr>' + cols.map((c, i) => '<td class="' + (isNum(c) ? 'n' : '') + '">' + (i === 0 ? 'Total' : (c.f === 'money' && c.sum !== false) ? money(sumBy(rows, r => r[c.k])) : '') + '</td>').join('') + '</tr></tfoot>';
    }
    h += '</table></div>';
    if (rows.length > limit) h += '<button class="more" data-more="' + spec.id + '">Show all ' + rows.length + ' rows</button>';
    return h + '</div>';
  }
  const isNum = c => ['money', 'pct', 'days', 'int', 'rnum'].indexOf(c.f) >= 0;

  // ------------------------------------------------------------ charts (SVG, hover tooltips)
  const COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
  function barH(items, opt) {
    opt = opt || {};
    items = items.filter(i => i.value && isFinite(i.value)).slice(0, opt.max || 12);
    if (!items.length) return '<p class="empty">Nothing to show for this period.</p>';
    const W = 560, lw = 170, rh = 26, H = items.length * rh + 8, vw = 80;
    const mx = Math.max(...items.map(i => Math.max(0, i.value))), mn = Math.min(0, ...items.map(i => i.value));
    const span = (mx - mn) || 1, pw = W - lw - vw - 10;
    const x0 = lw + (-mn / span) * pw;
    let s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" role="img">';
    items.forEach((it, i) => {
      const y = 4 + i * rh, w = Math.abs(it.value) / span * pw, x = it.value >= 0 ? x0 : x0 - w;
      const col = it.color || (it.value < 0 ? '#ec4647' : (opt.color || COLORS[0]));
      const tip = esc(it.label) + ': ' + (opt.fmt === 'pct' ? pct(it.value) : short(it.value)) + (it.tip ? ' · ' + esc(it.tip) : '');
      s += '<g class="hv" data-tip="' + tip + '"><rect x="0" y="' + y + '" width="' + W + '" height="' + rh + '" fill="transparent"/>';
      s += '<text x="' + (lw - 8) + '" y="' + (y + 17) + '" text-anchor="end" class="lab">' + esc(it.label.length > 26 ? it.label.slice(0, 25) + '…' : it.label) + '</text>';
      s += '<rect x="' + x + '" y="' + (y + 5) + '" width="' + Math.max(1, w) + '" height="' + (rh - 10) + '" rx="3" fill="' + col + '"/>';
      s += '<text x="' + (W - 4) + '" y="' + (y + 17) + '" text-anchor="end" class="val">' + (opt.fmt === 'pct' ? pct(it.value) : short(it.value)) + '</text></g>';
    });
    if (mn < 0) s += '<line x1="' + x0 + '" x2="' + x0 + '" y1="0" y2="' + H + '" stroke="#999" stroke-width="1"/>';
    return s + '</svg>';
  }
  function cols(cats, series, opt) {
    opt = opt || {};
    if (!cats.length) return '<p class="empty">Nothing to show for this period.</p>';
    const W = 620, H = 230, L = 58, B = 26, T = 10, pw = W - L - 8, ph = H - B - T, ff = opt.fmt === 'pct' ? (v => v.toFixed(1) + '%') : short;
    const all = series.flatMap(s => s.values);
    const mx = Math.max(0, ...all), mn = Math.min(0, ...all), span = (mx - mn) || 1;
    const y = v => T + (mx - v) / span * ph;
    const gw = pw / cats.length, bw = Math.max(2, Math.min(22, (gw - 6) / series.length - 2));
    let s = '<div class="legend">' + series.map((se, i) => '<span><i style="background:' + (se.color || COLORS[i]) + '"></i>' + esc(se.name) + '</span>').join('') + '</div>';
    s += '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '">';
    for (let k = 0; k <= 4; k++) { const v = mn + span * k / 4; s += '<line x1="' + L + '" x2="' + W + '" y1="' + y(v) + '" y2="' + y(v) + '" class="grid"/><text x="' + (L - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end" class="ax">' + (opt.fmt === 'pct' ? v.toFixed(0) + '%' : short(v).replace('₹', '')) + '</text>'; }
    cats.forEach((c, ci) => {
      const gx = L + ci * gw;
      const tip = esc(opt.catLabel ? opt.catLabel(c) : c) + ' — ' + series.map(se => esc(se.name) + ': ' + ff(se.values[ci] || 0)).join(' · ');
      s += '<g class="hv" data-tip="' + tip + '"><rect x="' + gx + '" y="' + T + '" width="' + gw + '" height="' + ph + '" fill="transparent"/>';
      series.forEach((se, si) => {
        const v = se.values[ci] || 0; const x = gx + (gw - series.length * (bw + 2)) / 2 + si * (bw + 2);
        s += '<rect x="' + x + '" y="' + Math.min(y(v), y(0)) + '" width="' + bw + '" height="' + Math.max(0.5, Math.abs(y(v) - y(0))) + '" rx="2" fill="' + (se.color || COLORS[si]) + '"/>';
      });
      if (cats.length <= 14 || ci % 2 === 0) s += '<text x="' + (gx + gw / 2) + '" y="' + (H - 8) + '" text-anchor="middle" class="ax">' + esc(opt.catLabel ? opt.catLabel(c) : c) + '</text>';
      s += '</g>';
    });
    s += '<line x1="' + L + '" x2="' + W + '" y1="' + y(0) + '" y2="' + y(0) + '" stroke="#888"/>';
    return s + '</svg>';
  }

  // donut chart with a legend of value and share
  function donut(items, opt) {
    opt = opt || {};
    items = items.filter(i => i.value > 0.5);
    const tot = items.reduce((a, i) => a + i.value, 0);
    if (!tot) return '<p class="empty">Nothing to show for this period.</p>';
    const R0 = 70, R1 = 42, C = 80; let a0 = -Math.PI / 2;
    let svg = '<svg class="donut" viewBox="0 0 160 160">';
    items.forEach((it, i) => {
      const f = it.value / tot, a1 = a0 + f * 2 * Math.PI, big = f > 0.5 ? 1 : 0, col = it.color || COLORS[i % COLORS.length];
      const p = (r, a) => (C + r * Math.cos(a)).toFixed(2) + ' ' + (C + r * Math.sin(a)).toFixed(2);
      if (f > 0.9999) svg += '<circle cx="80" cy="80" r="56" fill="none" stroke="' + col + '" stroke-width="28"/>';
      else svg += '<path d="M' + p(R0, a0) + ' A' + R0 + ' ' + R0 + ' 0 ' + big + ' 1 ' + p(R0, a1) + ' L' + p(R1, a1) + ' A' + R1 + ' ' + R1 + ' 0 ' + big + ' 0 ' + p(R1, a0) + 'Z" fill="' + col + '" stroke="#fff" stroke-width="1.5"><title>' + esc(it.label) + ': ' + short(it.value) + ' (' + pct(f * 100) + ')</title></path>';
      a0 = a1;
    });
    svg += '<text x="80" y="76" text-anchor="middle" class="dc1">' + esc(opt.center || 'Total') + '</text><text x="80" y="94" text-anchor="middle" class="dc2">' + short(tot).replace('₹', '₹') + '</text></svg>';
    const leg = '<table class="dleg">' + items.map((it, i) => '<tr><td><i style="background:' + (it.color || COLORS[i % COLORS.length]) + '"></i>' + esc(it.label) + '</td><td class="n">' + short(it.value) + '</td><td class="n">' + pct(it.value / tot * 100) + '</td></tr>').join('') + '</table>';
    return '<div class="dwrap">' + svg + leg + '</div>';
  }

  // line chart with markers and hover tooltips (growth / trend)
  function lineChart(cats, series, opt) {
    opt = opt || {};
    if (!cats.length) return '<p class="empty">Nothing to show for this period.</p>';
    const W = 620, H = 230, L = 58, B = 26, T = 12, pw = W - L - 14, ph = H - B - T, f = opt.fmt === 'pct' ? (v => pct(v)) : short;
    const all = series.flatMap(s => s.values.map(v => v || 0));
    let mx = Math.max(0, ...all), mn = Math.min(0, ...all); const span = (mx - mn) || 1;
    const y = v => T + (mx - v) / span * ph, x = i => L + (cats.length === 1 ? pw / 2 : i * pw / (cats.length - 1));
    let s = '<div class="legend">' + series.map((se, i) => '<span><i style="background:' + (se.color || COLORS[i]) + '"></i>' + esc(se.name) + '</span>').join('') + '</div><svg class="chart" viewBox="0 0 ' + W + ' ' + H + '">';
    for (let k = 0; k <= 4; k++) { const v = mn + span * k / 4; s += '<line x1="' + L + '" x2="' + W + '" y1="' + y(v) + '" y2="' + y(v) + '" class="grid"/><text x="' + (L - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end" class="ax">' + (opt.fmt === 'pct' ? v.toFixed(0) + '%' : short(v).replace('₹', '')) + '</text>'; }
    if (mn < 0) s += '<line x1="' + L + '" x2="' + W + '" y1="' + y(0) + '" y2="' + y(0) + '" stroke="#888"/>';
    series.forEach((se, si) => {
      const col = se.color || COLORS[si];
      s += '<polyline fill="none" stroke="' + col + '" stroke-width="2.2" stroke-linejoin="round" points="' + se.values.map((v, i) => x(i).toFixed(1) + ',' + y(v || 0).toFixed(1)).join(' ') + '"/>';
      se.values.forEach((v, i) => { s += '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(v || 0).toFixed(1) + '" r="3" fill="' + col + '" stroke="#fff" stroke-width="1.2"/>'; });
    });
    const gw = pw / Math.max(1, cats.length - 1);
    cats.forEach((cn, i) => {
      const lab = opt.catLabel ? opt.catLabel(cn) : cn;
      s += '<g class="hv" data-tip="' + esc(lab) + ' — ' + series.map(se => esc(se.name) + ': ' + f(se.values[i] || 0)).join(' · ') + '"><rect x="' + (x(i) - gw / 2) + '" y="' + T + '" width="' + gw + '" height="' + ph + '" fill="transparent"/>';
      if (cats.length <= 14 || i % 2 === 0) s += '<text x="' + x(i) + '" y="' + (H - 8) + '" text-anchor="middle" class="ax">' + esc(lab) + '</text>';
      s += '</g>';
    });
    return s + '</svg>';
  }
  // 100% stacked horizontal bars: rows = [{label, parts:[{name, value, color}]}], each row scaled to its own total
  function stack100(rows, names) {
    rows = rows.filter(r => r.parts.some(p => p.value > 0));
    if (!rows.length) return '<p class="empty">Nothing to show for this period.</p>';
    const W = 620, lw = 130, rh = 28, H = rows.length * rh + 6, pw = W - lw - 8;
    let s = '<div class="legend">' + names.map((n, i) => '<span><i style="background:' + COLORS[i] + '"></i>' + esc(n) + '</span>').join('') + '</div><svg class="chart" viewBox="0 0 ' + W + ' ' + H + '">';
    rows.forEach((r, i) => {
      const y = 3 + i * rh, tot = r.parts.reduce((a, p) => a + Math.max(0, p.value), 0) || 1; let x = lw;
      s += '<text x="' + (lw - 8) + '" y="' + (y + 17) + '" text-anchor="end" class="lab">' + esc(r.label.length > 20 ? r.label.slice(0, 19) + '…' : r.label) + '</text>';
      r.parts.forEach((p, k) => { const w = Math.max(0, p.value) / tot * pw; if (w <= 0) return; s += '<g class="hv" data-tip="' + esc(r.label) + ' — ' + esc(names[k]) + ': ' + pct(p.value / tot * 100) + ' of sales"><rect x="' + x.toFixed(1) + '" y="' + (y + 3) + '" width="' + Math.max(0.5, w - 1).toFixed(1) + '" height="' + (rh - 8) + '" fill="' + COLORS[k] + '"/>' + (w > 34 ? '<text x="' + (x + w / 2).toFixed(1) + '" y="' + (y + 17) + '" text-anchor="middle" style="font-size:9.5px;fill:#fff">' + (p.value / tot * 100).toFixed(0) + '%</text>' : '') + '</g>'; x += w; });
    });
    return s + '</svg>';
  }
  // top N rows + one "Others" row
  function topN(rows, n, key, mk) {
    const sorted = rows.slice().sort((a, b) => (b[key] || 0) - (a[key] || 0));
    const top = sorted.slice(0, n), rest = sorted.slice(n);
    if (rest.length) top.push(mk(rest));
    return top;
  }

  // ------------------------------------------------------------ views
  const V = {};
  const siteLbl = s => s;

  const AGE_ROWS = R => [['0-30 days', 'b30'], ['31-60 days', 'b60'], ['61-90 days', 'b90'], ['91-' + R.overdueDays + ' days', 'b180'], ['Over ' + R.overdueDays + ' days', 'over']];
  function asOnDate(R) { const x = (st.M.extractedAt || '').slice(0, 10); return x && x < R.period.to ? x : R.period.to; }
  function focusAreas(R) {
    const pl = R.pl, d = R.debtors.T, c = R.creditors.T, out = [];
    const accs = Object.values(R.cf.accounts);
    if (pl.profit < 0) out.push({ level: 'high', area: 'Profit', text: 'The business made a loss of ' + short(-pl.profit) + ' in this period.' });
    else if (pl.totalSales && pl.profit / pl.totalSales < 0.05) out.push({ level: 'medium', area: 'Profit', text: 'Net margin is only ' + pct(pl.profit / pl.totalSales * 100) + ' of sales (' + short(pl.profit) + ').' });
    R.states.rows.filter(r => r.profit < 0 && r.sales > 0).forEach(r => out.push({ level: 'high', area: 'State', text: r.state + ' shows a loss of ' + short(-r.profit) + ' on sales of ' + short(r.sales) + ' (after its share of common costs).' }));
    if (d.ageing.over > 0.5) out.push({ level: d.ageing.over > 0.2 * Math.max(d.closing, 1) ? 'high' : 'medium', area: 'Debtors', text: short(d.ageing.over) + ' of debtors (' + pct(P(d.ageing.over, d.closing)) + ') is outstanding for more than ' + R.overdueDays + ' days. Average realisation period is ' + days(d.realDays) + '.' });
    if (c.ageing.over > 0.5) out.push({ level: 'medium', area: 'Creditors', text: short(c.ageing.over) + ' payable to suppliers is older than ' + R.overdueDays + ' days (' + pct(P(c.ageing.over, c.closing)) + ' of creditors). Check disputes and MSME 45-day limits.' });
    const negB = accs.filter(a => a.closing < -0.5);
    if (negB.length) out.push({ level: 'high', area: 'Cash & bank', text: negB.length + ' account(s) are in overdraft / negative as on ' + dmy(asOnDate(R)) + ': ' + negB.map(a => a.name + ' ' + short(a.closing)).join(', ') + '.' });
    if (R.cash.flags.length) out.push({ level: 'high', area: 'Cash', text: R.cash.flags.length + ' cash transactions need review (Sec 40A(3) / 269ST / negative cash). See Cash control in the detailed report.' });
    const topC = R.debtors.parties[0];
    if (topC && topC.sharePct > 25) out.push({ level: 'medium', area: 'Concentration', text: topC.party + ' alone gives ' + pct(topC.sharePct) + ' of sales.' });
    R.suggestions.filter(x => x.level === 'high' || x.level === 'medium').forEach(x => { if (out.length < 10 && !out.some(o => o.text === x.text)) out.push(x); });
    if (!out.length) out.push({ level: 'good', area: 'Overall', text: 'No major issue found in this period.' });
    return out.slice(0, 10);
  }

  // ---- plain-language helpers for the management summary
  const plainCat = c => c.replace(/^Expense: /, 'Paid for: ').replace('Direct purchases', 'Paid for: materials bought directly').replace('Received from customers', 'Received from customers (debtors)').replace('Paid to suppliers', 'Paid to suppliers (creditors)')
    .replace('GST paid', 'GST paid in cash to government').replace('TDS / TCS', 'TDS / TCS paid');
  const GROUP_PLAIN = { Operating: 'Day-to-day business', Investing: 'Assets and investments', Financing: 'Loans and owners\' money', Transfers: 'Moved between cash and bank' };
  const sec = (n, t, sub) => '<h2 class="sec"><span>' + n + '</span>' + esc(t) + '</h2>' + (sub ? '<p class="plain">' + sub + '</p>' : '');
  const lakh = v => short(v);
  function siteCols(R, rows, kfn) {
    // choose up to 7 cost centres/sites by size; the rest go into one column
    const tot = {}; rows.forEach(r => Object.keys(r.sites).forEach(s => { tot[s] = (tot[s] || 0) + Math.abs(r.sites[s]); }));
    const names = Object.keys(tot).sort((a, b) => tot[b] - tot[a]);
    return { top: names.slice(0, 7), rest: names.slice(7) };
  }
  function ledgerTable(R, kinds, id, title) {
    const rows = R.ledgerWise.filter(r => kinds.indexOf(r.kind) >= 0);
    if (!rows.length) return '';
    const sc = siteCols(R, rows);
    const data = rows.map(r => { const o = { ledger: r.ledger, group: r.group, head: r.head, total: r.total, pct: P(r.total, R.pl.totalSales) }; sc.top.forEach((s, i) => { o['s' + i] = r.sites[s] || 0; }); if (sc.rest.length) o.sOther = sumBy(sc.rest, s => r.sites[s] || 0); return o; });
    const cols = [{ k: 'ledger', h: 'Ledger account' }, { k: 'group', h: 'Group' }, { k: 'head', h: 'Type' }, { k: 'total', h: 'Total', f: 'money' }, { k: 'pct', h: '% of sales', f: 'pct', sum: false }]
      .concat(sc.top.map((s, i) => ({ k: 's' + i, h: s === R.unalloc ? 'Not linked to a site' : s, f: 'money' }))).concat(sc.rest.length ? [{ k: 'sOther', h: 'Other sites (' + sc.rest.length + ')', f: 'money' }] : []);
    return table({ id, title, cols, rows: data, sortK: 'total', sortD: -1, note: 'Each ledger account with the amount booked under every cost centre / site.' });
  }
  function partySheet(R, kind) {
    const isD = kind === 'debtors', T = R[kind].T, P_ = R[kind].parties;
    const W = isD ? { who: 'Customer', n: 'Debtors', s1: 'Bills issued', s2: 'Amount received', cap: 'money to receive from customers', sales: 'Sales', os: 'Outstanding' } :
      { who: 'Supplier', n: 'Creditors', s1: 'Purchases booked', s2: 'Amount paid', cap: 'money to pay to suppliers', sales: 'Purchases', os: 'Outstanding' };
    let h = '';
    h += kpis([{ label: 'Opening balance (1st day)', value: short(T.opening) }, { label: W.s1, value: short(T.invoices + T.otherDr) }, { label: W.s2, value: short(T.received + T.adjusted), status: 'good' },
      { label: 'Outstanding as on ' + dmy(R.asOn), value: short(T.closing), status: isD && T.ageing.over > 0.25 * T.closing ? 'bad' : '' }]);
    h += '<p class="plain">Amounts received/paid are matched to the <b>oldest bill first</b> (FIFO), so the age of what is still outstanding is true to the bills. Age is counted up to <b>' + dmy(R.asOn) + '</b>, the date your Tally data was taken.' +
      (T.realDays ? ' On average ' + (isD ? 'customers take' : 'you take') + ' about <b>' + Math.round(T.realDays) + ' days</b> ' + (isD ? 'to pay.' : 'to pay suppliers.') : '') + '</p>';
    const AC = ['#00b894', '#257de0', '#f2a600', '#f47230', '#ec4647'];
    const ageRows = AGE_ROWS(R).map(([l, k]) => ({ b: l, amt: T.ageing[k], p: P(T.ageing[k], T.closing + T.advEnd) }));
    if (Math.abs(T.advEnd) > 0.5) ageRows.push({ b: 'Less: advance / on account', amt: -T.advEnd, p: null });
    ageRows.push({ b: 'Net outstanding', amt: T.closing, p: null, _cls: 'b' });
    h += grid(card('How old is the outstanding?', donut(AGE_ROWS(R).map(([l, k], i) => ({ label: l, value: T.ageing[k], color: AC[i] })), { center: W.n })),
      table({ id: kind + 'Age', title: 'Outstanding by age (period of outstanding)', total: false, cols: [{ k: 'b', h: 'Age of bill' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'p', h: '% of total', f: 'pct' }], rows: ageRows }));
    // site wise
    const sa = T.siteAgeing || {};
    const srows = (T.sites || []).map(s => { const a = sa[s.site] || {}; return { site: s.site === R.unalloc ? 'Not linked to a site' : s.site, opening: s.opening, billed: s.billed, settled: s.settled, closing: s.closing, b30: a.b30 || 0, b60: a.b60 || 0, b90: a.b90 || 0, b180: a.b180 || 0, over: a.over || 0 }; });
    h += table({ id: kind + 'Site', title: 'Site-wise: opening, ' + W.s1.toLowerCase() + ', ' + W.s2.toLowerCase() + ' and outstanding with age', sortK: 'closing', sortD: -1,
      cols: [{ k: 'site', h: 'Site / cost centre' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'billed', h: W.s1, f: 'money' }, { k: 'settled', h: W.s2, f: 'money' }, { k: 'closing', h: W.os, f: 'money' },
        { k: 'b30', h: '0-30 days', f: 'money' }, { k: 'b60', h: '31-60', f: 'money' }, { k: 'b90', h: '61-90', f: 'money' }, { k: 'b180', h: '91-' + R.overdueDays, f: 'money' }, { k: 'over', h: 'Over ' + R.overdueDays, f: 'money' }], rows: srows });
    // party wise
    const prow = P_.filter(p => Math.abs(p.closing) > 0.5 || p.netSales > 0.5).map(p => ({ party: p.party, opening: p.opening, billed: p.invoices + p.otherDr, settled: p.received + p.adjusted, closing: p.closing, sales: p.netSales, b30: p.ageing.b30, b60: p.ageing.b60, b90: p.ageing.b90, b180: p.ageing.b180, over: p.ageing.over, days: p.realDays }));
    h += table({ id: kind + 'Party', title: 'Party-wise: ' + W.sales.toLowerCase() + ', ' + W.s2.toLowerCase() + ' and outstanding with age', sortK: 'closing', sortD: -1, limit: 40,
      cols: [{ k: 'party', h: W.who }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'billed', h: W.s1, f: 'money' }, { k: 'settled', h: W.s2, f: 'money' }, { k: 'closing', h: W.os, f: 'money' }, { k: 'sales', h: W.sales + ' (without GST)', f: 'money' },
        { k: 'b30', h: '0-30', f: 'money' }, { k: 'b60', h: '31-60', f: 'money' }, { k: 'b90', h: '61-90', f: 'money' }, { k: 'b180', h: '91-' + R.overdueDays, f: 'money' }, { k: 'over', h: 'Over ' + R.overdueDays, f: 'money' }, { k: 'days', h: isD ? 'Avg days to pay' : 'Avg days taken', f: 'days', sum: false }], rows: prow });
    const ps = []; P_.forEach(p => Object.keys(p.siteInv || {}).concat(Object.keys(p.siteClose || {})).filter((x, i, a) => a.indexOf(x) === i).forEach(s => { const sl = (p.siteInv || {})[s] || 0, cl = (p.siteClose || {})[s] || 0; if (Math.abs(sl) > 0.5 || Math.abs(cl) > 0.5) ps.push({ party: p.party, site: s === R.unalloc ? 'Not linked to a site' : s, sales: sl, closing: cl }); }));
    h += table({ id: kind + 'PS', title: 'Party-wise and site-wise: ' + W.sales.toLowerCase() + ' and outstanding', sortK: 'sales', sortD: -1, limit: 40,
      cols: [{ k: 'party', h: W.who }, { k: 'site', h: 'Site / cost centre' }, { k: 'sales', h: W.s1, f: 'money' }, { k: 'closing', h: W.os, f: 'money' }], rows: ps });
    return h;
  }

  // ---------------------------------------------------------- MD report: two pages, decisions first
  V.summary = R => {
    const pl = R.pl, pv = R.prev, d = R.debtors, c = R.creditors, dT = d.T, cT = c.T, B = pl.byClass || {};
    const accs = Object.values(R.cf.accounts), bankA = accs.filter(a => a.cls === 'bank'), cashA = accs.filter(a => a.cls === 'cash');
    const bankBal = sumBy(bankA, a => a.closing), cashBal = sumBy(cashA, a => a.closing);
    const sales = pl.totalSales, asOn = dmy(R.asOn), od = R.overdueDays;
    const otherExp = pl.totalExp - (B.purchase || 0);
    const chg = (a, b) => (b && isFinite(b)) ? (a - b) / Math.abs(b) * 100 : null;
    const arrow = (v, goodUp) => v == null ? '' : '<span class="' + ((v >= 0) === (goodUp !== false) ? 'okc' : 'badc') + '">' + (v >= 0 ? '▲ ' : '▼ ') + Math.abs(v).toFixed(1) + '%</span>';
    const vs = pv ? ' vs earlier period' : '';
    const margin = P(pl.profit, sales), overPct = P(dT.ageing.over, Math.max(dT.closing, 1)), credOverPct = P(cT.ageing.over, Math.max(cT.closing, 1));
    const od_banks = bankA.filter(a => a.closing < -1), odTot = sumBy(od_banks, a => -a.closing);
    const net = bankBal + cashBal + dT.closing - cT.closing; // cash + what we are owed - what we owe
    const rag = (ok, warn) => ok ? 'good' : warn ? '' : 'bad';
    let h = '<div class="cover"><div class="cv1">' + esc(R.company) + '</div><div class="cv2">MD report · ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + '</div><div class="cv3">Tally data up to ' + asOn + ' · Amounts in ₹ (Cr = crore, L = lakh)</div></div>';
    if (!sales) h += card('', '<p class="warnbox"><b>No sales were found.</b> Open <b>Settings</b> → <i>Is any sales missing?</i> and mark the sales ledgers as <b>Count as sales</b>.</p>');
    // 1. scorecard
    h += kpis([
      { label: 'Sales', value: short(sales), sub: pv ? arrow(chg(sales, pv.totalSales)) + vs : '', status: '' },
      { label: 'Profit', value: short(pl.profit), sub: 'Margin ' + pct(margin) + (pv && pv.totalSales ? ' (before ' + pct(P(pv.profit, pv.totalSales)) + ')' : ''), status: rag(margin >= 10, margin >= 0) },
      { label: 'Cash + bank (net)', value: short(bankBal + cashBal), sub: od_banks.length ? 'Overdraft used ' + short(odTot) : 'No overdraft', status: rag(bankBal + cashBal > 0, false) },
      { label: 'Customers owe us', value: short(dT.closing), sub: pct(overPct) + ' older than ' + od + ' days', status: rag(overPct < 20, overPct < 40) },
      { label: 'We owe suppliers', value: short(cT.closing), sub: pct(credOverPct) + ' older than ' + od + ' days', status: rag(credOverPct < 20, credOverPct < 40) },
      { label: 'Interest to banks', value: short(R.bankCharges.interest), sub: pct(P(R.bankCharges.interest, sales)) + ' of sales' }]);
    // 2. health lines
    const L = (ok, warn, text) => '<li><span class="dot ' + (ok ? 'g' : warn ? 'a' : 'r') + '"></span>' + text + '</li>';
    const health = [
      L(margin >= 10, margin >= 0, '<b>Profit</b>: ' + (pl.profit >= 0 ? 'earned ' + short(pl.profit) : 'loss of ' + short(-pl.profit)) + ', ' + pct(margin) + ' of sales. Material takes ' + pct(R.material.pctSales) + ' of sales and other costs ' + pct(P(otherExp, sales)) + '.'),
      L(bankBal + cashBal > 0, false, '<b>Cash</b>: bank and cash together ' + (bankBal + cashBal >= 0 ? 'hold ' + short(bankBal + cashBal) : 'are short by ' + short(-(bankBal + cashBal)) + ' (overdraft in use)') + ' on ' + asOn + '.'),
      L(overPct < 20, overPct < 40, '<b>Collections</b>: customers owe ' + short(dT.closing) + '; ' + short(dT.ageing.over) + ' (' + pct(overPct) + ') is older than ' + od + ' days. Customers take about ' + Math.round(dT.realDays || 0) + ' days to pay.'),
      L(credOverPct < 20, credOverPct < 40, '<b>Supplier dues</b>: we owe ' + short(cT.closing) + '; ' + short(cT.ageing.over) + ' is older than ' + od + ' days.'),
      L(net > 0, false, '<b>Overall position</b>: cash plus money to receive, less money to pay, is ' + (net >= 0 ? short(net) + ' in our favour.' : short(-net) + ' against us.'))];
    h += card('Is the business healthy?', '<ul class="health">' + health.join('') + '</ul>');
    // 3. attention list
    const A = [];
    const topP = (rows, k, n) => rows.filter(p => p[k] > 0.5).sort((a, b) => b[k] - a[k]).slice(0, n);
    const tpo = topP(d.parties.map(p => ({ party: p.party, v: p.ageing.over })), 'v', 3);
    if (dT.ageing.over > 0.1 * Math.max(dT.closing, 1) && tpo.length) A.push({ s: dT.ageing.over, t: '<b>Recover overdue money:</b> ' + short(dT.ageing.over) + ' is older than ' + od + ' days. Biggest: ' + tpo.map(p => esc(p.party) + ' ' + short(p.v)).join(', ') + '.', a: 'Ask the team for a recovery plan with dates for these parties.' });
    if (od_banks.length) { const ir = R.bankInt.filter(b => b.rate).sort((a, b) => b.interest - a.interest)[0]; A.push({ s: odTot, t: '<b>Overdraft:</b> ' + od_banks.map(a => esc(a.name) + ' ' + short(-a.closing)).join(', ') + ' overdrawn. Interest paid ' + short(R.bankCharges.interest) + (ir ? ', about ' + ir.rate.toFixed(1) + '% a year on ' + esc(ir.account) : '') + '.', a: 'Use collections to cut the overdraft; check whether the rate can be negotiated.' }); }
    const loss = R.states.rows.filter(r => r.profit < -0.5 && r.sales > 0.5).sort((a, b) => a.profit - b.profit).slice(0, 3);
    if (loss.length) A.push({ s: -sumBy(loss, r => r.profit), t: '<b>Loss-making states:</b> ' + loss.map(r => esc(r.state) + ' ' + short(r.profit)).join(', ') + '.', a: 'Review pricing, costs and billing in these states.' });
    const sl = R.sitePL.filter(r => r.profit < -0.5 && (r.sales + r.commonSales) > 0.5).sort((a, b) => a.profit - b.profit).slice(0, 3);
    if (sl.length) A.push({ s: -sumBy(sl, r => r.profit) * 0.8, t: '<b>Loss-making sites:</b> ' + sl.map(r => esc(r.site) + ' ' + short(r.profit)).join(', ') + '.', a: 'Ask the project heads to explain the loss and the recovery plan.' });
    const hs = R.expMode.filter(e => e.head !== 'Purchase / Material').map(e => { const pe = pv && pv.exp ? pv.exp[e.head] || 0 : 0, g = pv && pv.totalSales && sales && pe > 0 ? chg(e.amt / sales, pe / pv.totalSales) : null; return { head: e.head, amt: e.amt, p: e.pctSales, g }; });
    hs.filter(x => x.g != null && x.g > 25 && x.amt > 0.01 * sales).slice(0, 2).forEach(x => A.push({ s: x.amt * 0.5, t: '<b>' + esc(x.head) + ' is rising:</b> ' + short(x.amt) + ', ' + pct(x.p) + ' of sales (' + Math.round(x.g) + '% higher share than the earlier period).', a: 'Ask for the reason and a limit.' }));
    if (pv && pv.totalSales && sales < pv.totalSales * 0.95) A.push({ s: pv.totalSales - sales, t: '<b>Sales are down</b> ' + Math.abs(chg(sales, pv.totalSales)).toFixed(1) + '% (' + short(pv.totalSales) + ' to ' + short(sales) + ').', a: 'Check order book and pending billing.' });
    if (credOverPct > 30) A.push({ s: cT.ageing.over, t: '<b>Supplier payments are late:</b> ' + short(cT.ageing.over) + ' older than ' + od + ' days.', a: 'Decide which suppliers must be paid first; risk to material supply.' });
    if (R.gst.paidCash > 0) A.push({ s: R.gst.paidCash * 0.3, t: '<b>GST paid in cash:</b> ' + short(R.gst.paidCash) + ' (credit used ' + short(R.gst.paidCredit) + ').', a: 'Check that all supplier invoices are in GST returns so credit is not lost.' });
    A.sort((a, b) => b.s - a.s);
    h += card('What needs your attention', A.length ? '<ol class="attn">' + A.slice(0, 6).map(x => '<li>' + x.t + '<div class="act">→ ' + x.a + '</div></li>').join('') + '</ol>' : '<p class="okc">Nothing unusual to report for this period.</p>');
    // chart
    const m = R.months.filter(x => x.month >= R.period.from.slice(0, 7) && x.month <= R.period.to.slice(0, 7));
    h += card('Month by month: sales and expenses', cols(m.map(x => x.month), [{ name: 'Sales', values: m.map(x => x.sales), color: COLORS[2] }, { name: 'Expenses', values: m.map(x => x.exp), color: COLORS[1] }], { catLabel: mon }));
    // page 2
    h += '<h2 class="sec"><span>2</span>Where profit is made and lost</h2>';
    const stRows = R.states.rows.filter(r => Math.abs(r.sales) > 0.5 || Math.abs(r.profit) > 0.5).sort((a, b) => b.sales - a.sales);
    const top = (rows, n) => rows.slice(0, n).concat(rows.length > n ? [{ state: 'All others (' + (rows.length - n) + ')', sales: sumBy(rows.slice(n), r => r.sales), profit: sumBy(rows.slice(n), r => r.profit), margin: P(sumBy(rows.slice(n), r => r.profit), sumBy(rows.slice(n), r => r.sales)) }] : []);
    const simple = (id, title, rows, k, first) => table({ id, title, total: false, cols: [{ k, h: first }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'profit', h: 'Profit', f: 'money' }, { k: 'margin', h: 'Profit %', f: 'pct', sum: false }], rows });
    h += simple('mdSt', 'By state (largest first)', top(stRows, 6), 'state', 'State');
    const sRows = R.sitePL.map(r => ({ site: r.site === R.unalloc ? 'Not linked to a site' : r.site, sales: r.sales + r.commonSales, profit: r.profit })).filter(r => Math.abs(r.sales) > 0.5).sort((a, b) => b.profit - a.profit);
    sRows.forEach(r => { r.margin = P(r.profit, r.sales); });
    const best = sRows.slice(0, 4), worst = sRows.length > 8 ? sRows.slice(-4) : sRows.slice(4);
    h += simple('mdSite', 'Best sites', best, 'site', 'Site / cost centre') + (worst.length ? simple('mdSiteW', 'Weakest sites', worst, 'site', 'Site / cost centre') : '');
    h += '<h2 class="sec2">Money: cash, bank, customers and suppliers</h2>';
    const mrows = bankA.map(a => ({ k: a.name, v: a.closing, n: a.closing < 0 ? 'Overdrawn' : '' })).sort((a, b) => a.v - b.v);
    mrows.push({ k: 'Cash in hand', v: cashBal, n: '' }, { k: 'Cash + bank (net)', v: bankBal + cashBal, n: '', _cls: 'b' }, { k: '+ Customers owe us', v: dT.closing, n: pct(overPct) + ' overdue' }, { k: '− We owe suppliers', v: -cT.closing, n: pct(credOverPct) + ' overdue' }, { k: '= Net position', v: net, n: '', _cls: 'b' });
    h += table({ id: 'mdMoney', title: 'Where we stand on ' + asOn, total: false, cols: [{ k: 'k', h: 'Item' }, { k: 'v', h: 'Amount', f: 'money' }, { k: 'n', h: 'Note' }], rows: mrows });
    h += '<h2 class="sec2">Costs: where the money goes</h2>';
    const crow = [{ k: 'Material purchased', amt: B.purchase || 0, p: P(B.purchase || 0, sales), pp: pv && pv.totalSales ? P(pv.byClass ? pv.byClass.purchase : (pv.exp['Purchase / Material'] || 0), pv.totalSales) : null }]
      .concat(hs.slice(0, 5).map(x => ({ k: x.head, amt: x.amt, p: x.p, pp: pv && pv.totalSales && pv.exp ? P(pv.exp[x.head] || 0, pv.totalSales) : null })));
    h += table({ id: 'mdCost', title: 'Biggest costs as % of sales', total: false, cols: [{ k: 'k', h: 'Cost' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'p', h: '% of sales', f: 'pct', sum: false }].concat(pv ? [{ k: 'pp', h: 'Earlier period %', f: 'pct', sum: false }] : []), rows: crow });
    h += '<p class="note">Full detail (state, site, ledger, party and bank wise) is in <b>Management schedules</b> and Part 2. To compare months or years, use <b>Compare periods</b>.</p>';
    return h;
  };

  // ---------------------------------------------------------- Management report in the company's own format (with annexures)
  V.mgmt = R => {
    const pl = R.pl, sales = pl.totalSales, ex = pl.exp || {}, asOn = dmy(R.asOn), od = R.overdueDays;
    const accs = Object.values(R.cf.accounts), bankA = accs.filter(a => a.cls === 'bank'), cashA = accs.filter(a => a.cls === 'cash');
    const mat = ex['Purchase / Material'] || 0, con = ex['Contractor & Sub-contract'] || 0, lab = ex['Labour & Wages'] || 0, other = pl.totalExp - mat - con - lab;
    const sp = v => P(v, sales);
    let h = '<div class="cover"><div class="cv1">' + esc(R.company) + '</div><div class="cv2">Management report with annexures</div><div class="cv3">Period ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + ' · Tally data up to ' + asOn + '</div></div>';
    h += card('Contents', '<table class="mini-t"><tr><td><b>Dashboard</b></td><td>Profit and loss summary · Cash summary · Growth charts · Money position</td></tr><tr><td><b>Part 1</b></td><td>A Turnover and profit · B Debtors · C Creditors · D Contractors · E Cash and bank · F Interest and bank charges · G State-wise profit and loss</td></tr><tr><td><b>Annexures</b></td><td>1 Month-wise MIS · 2 State and expense head (amount) · 3 State and expense head (% of sales) · 4 Bill-wise debtors · 5 Bill-wise suppliers · 6 Bill-wise contractors · 7 Cash and bank head-wise · 8 Ledger and cost-centre wise · 9 GST state-wise</td></tr></table>');
    // ---- dashboard: P&L summary, cash summary, growth
    const mlist = R.months.filter(x => x.month >= R.period.from.slice(0, 7) && x.month <= R.period.to.slice(0, 7));
    const mProfit = mlist.map(x => (x.sales || 0) + (x.otherInc || 0) - (x.exp || 0));
    let cum = 0; const mCum = mlist.map(x => (cum += (x.sales || 0)));
    const mGrow = mlist.map((x, i) => i && mlist[i - 1].sales > 0 ? (x.sales - mlist[i - 1].sales) / mlist[i - 1].sales * 100 : 0);
    const pv = R.prev, chg = (a, b) => (b && Math.abs(b) > 0.5) ? (a - b) / Math.abs(b) * 100 : null;
    h += '<h2 class="sec"><span>★</span>Management dashboard</h2><p class="plain">One-page view: how the business earned, where the cash stands and how it is growing.</p>';
    h += kpis([{ label: 'Total turnover', value: short(sales), sub: pv ? (chg(sales, pv.totalSales) >= 0 ? '▲ ' : '▼ ') + pct(Math.abs(chg(sales, pv.totalSales) || 0)) + ' vs previous period' : '' },
      { label: 'Net profit', value: short(pl.profit), sub: pct(sp(pl.profit)) + ' of sales', status: pl.profit < 0 ? 'bad' : 'good' },
      { label: 'Cash and bank today', value: short(sumBy(accs, a => a.closing)), sub: 'on ' + asOn, status: sumBy(accs, a => a.closing) < 0 ? 'bad' : '' },
      { label: 'To receive (debtors)', value: short(R.debtors.T.closing), sub: 'older than ' + od + ' days: ' + short(R.debtors.T.ageing.over), status: R.debtors.T.ageing.over > 0.25 * Math.max(R.debtors.T.closing, 1) ? 'bad' : '' },
      { label: 'To pay (suppliers + contractors)', value: short(R.suppliersOnly.T.closing + R.contractors.T.closing) }]);
    const plRows = [{ l: 'Turnover (sales)', a: sales, b: pv && pv.totalSales, _cls: 'b' }, { l: 'Other income', a: pl.totalOtherInc, b: pv && pv.totalOtherInc }];
    Object.keys(ex).filter(k => Math.abs(ex[k]) > 0.5).sort((a, b) => ex[b] - ex[a]).forEach(k => plRows.push({ l: '   ' + k, a: ex[k], b: pv && (pv.exp || {})[k] || 0 }));
    plRows.push({ l: 'Total expenses', a: pl.totalExp, b: pv && pv.totalExp, _cls: 'b' }, { l: 'Net profit / (loss)', a: pl.profit, b: pv && pv.profit, _cls: 'b' });
    plRows.forEach(r => { r.pa = sp(r.a); r.pb = pv && pv.totalSales ? P(r.b, pv.totalSales) : null; r.g = pv ? chg(r.a, r.b) : null; });
    h += table({ id: 'mgPL', title: 'Profit and loss summary' + (pv ? ' (against previous comparable period)' : ''), total: false, cols: [{ k: 'l', h: 'Particulars' }, { k: 'a', h: 'This period', f: 'money' }, { k: 'pa', h: '% of sales', f: 'pct', sum: false }].concat(pv ? [{ k: 'b', h: 'Previous period', f: 'money' }, { k: 'pb', h: '% of sales', f: 'pct', sum: false }, { k: 'g', h: 'Change %', f: 'pct', sum: false }] : []), rows: plRows });
    h += grid(card('Sales, expenses and profit, month by month', lineChart(mlist.map(x => x.month), [{ name: 'Sales', values: mlist.map(x => x.sales), color: COLORS[2] }, { name: 'Expenses', values: mlist.map(x => x.exp), color: COLORS[1] }, { name: 'Profit', values: mProfit, color: COLORS[0] }], { catLabel: mon })),
      card('Growth: sales added each month vs the month before (%)', cols(mlist.map(x => x.month), [{ name: 'Month-on-month sales growth %', values: mGrow, color: COLORS[6] }], { fmt: 'pct', catLabel: mon })));
    h += grid(card('Cumulative sales through the year', lineChart(mlist.map(x => x.month), [{ name: 'Cumulative sales', values: mCum, color: COLORS[2] }], { catLabel: mon })),
      card('Expense heads as % of sales', barH(Object.keys(ex).map(k => ({ label: k, value: sp(ex[k]) })).sort((a, b) => b.value - a.value), { fmt: 'pct', color: COLORS[1], max: 10 })));
    // cash summary
    const noTr = k => !/^transfer/i.test(k);
    const allK = Array.from(new Set([].concat.apply([], accs.map(a => Object.keys(a.cat))))).filter(noTr);
    const cIn = sumBy(accs, a => sumBy(allK, k => (a.cat[k] || {}).in || 0)), cOut = sumBy(accs, a => sumBy(allK, k => (a.cat[k] || {}).out || 0));
    const cOp = sumBy(accs, a => a.opening), cCl = sumBy(accs, a => a.closing);
    h += '<h3 class="sub">Cash summary (cash in hand and all banks together)</h3>';
    h += kpis([{ label: 'Opening cash + bank', value: short(cOp) }, { label: 'Received in the period', value: short(cIn), status: 'good' }, { label: 'Paid in the period', value: short(cOut) }, { label: 'Closing cash + bank', value: short(cCl), status: cCl < 0 ? 'bad' : '' }]);
    const cashPaid = sumBy(cashA, a => sumBy(allK, k => (a.cat[k] || {}).out || 0)), bankPaid = sumBy(bankA, a => sumBy(allK, k => (a.cat[k] || {}).out || 0));
    h += grid(card('Money received and paid, month by month', cols(mlist.map(x => x.month), [{ name: 'Received', values: mlist.map(x => x.in || 0), color: COLORS[2] }, { name: 'Paid', values: mlist.map(x => x.out || 0), color: COLORS[1] }], { catLabel: mon })),
      card('Balance in each account on ' + asOn, barH(accs.map(a => ({ label: a.name, value: a.closing })).sort((x, y) => y.value - x.value), { max: 12 })));
    h += card('', '<p class="plain">Of all payments made, <b>' + pct(P(cashPaid, cashPaid + bankPaid)) + '</b> went out in cash and <b>' + pct(P(bankPaid, cashPaid + bankPaid)) + '</b> through bank.</p>');
    // ---- A
    h += '<h2 class="sec"><span>A</span>Turnover, cost and profit</h2>';
    h += kpis([{ label: 'Total turnover', value: short(sales) }, { label: 'Material', value: short(mat), sub: pct(sp(mat)) + ' of sales' }, { label: 'Contractors', value: short(con), sub: pct(sp(con)) + ' of sales' }, { label: 'Labour', value: short(lab), sub: pct(sp(lab)) + ' of sales' },
      { label: 'All other expenses', value: short(other), sub: pct(sp(other)) + ' of sales' }, { label: 'Net profit', value: short(pl.profit), sub: pct(sp(pl.profit)) + ' of sales', status: pl.profit < 0 ? 'bad' : 'good' }]);
    h += grid(card('Where every ₹100 of sales goes', donut([{ label: 'Material', value: mat }, { label: 'Contractors', value: con }, { label: 'Labour', value: lab }, { label: 'Other expenses', value: Math.max(0, other) }, { label: 'Net profit', value: Math.max(0, pl.profit), color: '#008a17' }], { center: 'Sales' })),
      table({ id: 'mgA', title: 'Turnover and cost structure', total: false, cols: [{ k: 'l', h: 'Particulars' }, { k: 'v', h: 'Amount', f: 'money' }, { k: 'p', h: '% of sales', f: 'pct' }], rows: [{ l: 'Total turnover (sales)', v: sales, p: 100, _cls: 'b' }, { l: 'Total material', v: mat, p: sp(mat) }, { l: 'Total contractor', v: con, p: sp(con) }, { l: 'Total labour', v: lab, p: sp(lab) }, { l: 'Other expenses', v: other, p: sp(other) }, { l: 'Other income', v: pl.totalOtherInc, p: sp(pl.totalOtherInc) }, { l: 'Change in stock', v: pl.stockChange, p: sp(pl.stockChange) }, { l: 'Net profit / (loss)', v: pl.profit, p: sp(pl.profit), _cls: 'b' }] }));
    h += grid(card('Cost structure as % of sales, month by month', lineChart(mlist.map(x => x.month), [{ name: 'Total expenses %', values: mlist.map(x => P(x.exp, x.sales)), color: COLORS[1] }, { name: 'Profit %', values: mlist.map((x, i) => P(mProfit[i], x.sales)), color: COLORS[2] }], { fmt: 'pct', catLabel: mon })),
      card('Share of every expense head', donut(Object.keys(ex).map(k => ({ label: k, value: ex[k] })).sort((a, b) => b.value - a.value), { center: 'Expenses' })));
    // ---- B C D
    const pcols = [{ k: 'party', h: 'Party' }, { k: 'opening', h: 'Opening balance', f: 'money' }, { k: 'billed', h: 'Bills in the period', f: 'money' }, { k: 'settled', h: 'Received / paid', f: 'money' }, { k: 'closing', h: 'Outstanding', f: 'money' }, { k: 'oldest', h: 'Days outstanding (oldest bill)', f: 'days', sum: false }, { k: 'avg', h: 'Average age of dues (days)', f: 'days', sum: false },
      { k: 'b30', h: '0-30', f: 'money' }, { k: 'b60', h: '31-60', f: 'money' }, { k: 'b90', h: '61-90', f: 'money' }, { k: 'b180', h: '91-' + od, f: 'money' }, { k: 'over', h: 'Over ' + od, f: 'money' }];
    const prow = L => L.filter(p => Math.abs(p.closing) > 0.5 || Math.abs(p.opening) > 0.5 || p.invoices > 0.5).map(p => { const ag = p.ageing || {}; const oi = p.openItems || []; const tot = sum(oi, o => o.amt); return { party: p.party, opening: p.opening, billed: p.invoices + p.otherDr, settled: p.received + p.adjusted, closing: p.closing, oldest: p.oldest, avg: tot ? sum(oi, o => (o.age || 0) * o.amt) / tot : null, b30: ag.b30, b60: ag.b60, b90: ag.b90, b180: ag.b180, over: ag.over }; });
    const partySec = (key, letter, title, who, L, T, note) => {
      let x = '<h2 class="sec"><span>' + letter + '</span>' + title + '</h2><p class="plain">' + note + ' Payments are matched to the oldest bill first (FIFO) when Tally has no bill-wise allocation. Age is counted up to ' + asOn + '.</p>';
      x += kpis([{ label: 'Opening', value: short(T.opening) }, { label: 'Bills in the period', value: short(T.invoices + T.otherDr) }, { label: who === 'Customer' ? 'Received' : 'Paid', value: short(T.received + T.adjusted), status: 'good' }, { label: 'Outstanding', value: short(T.closing) }, { label: 'Older than ' + od + ' days', value: short(T.ageing.over), status: T.ageing.over > 0.25 * Math.max(T.closing, 1) ? 'bad' : '' }]);
      x += grid(card('Age of dues', barH(AGE_ROWS(R).map(([l, k]) => ({ label: l, value: T.ageing[k], color: k === 'over' ? '#ec4647' : COLORS[0] })))), card('Largest ' + who.toLowerCase() + 's by outstanding', barH(L.map(p => ({ label: p.party, value: p.closing })).sort((a, b) => b.value - a.value), { max: 10, color: COLORS[3] })));
      const rows = prow(L); x += rows.length ? table({ id: key, title: title + ': party-wise', sortK: 'closing', sortD: -1, limit: 30, cols: pcols.map(c => c.k === 'party' ? Object.assign({}, c, { h: who }) : c), rows }) : '<p class="note">No ' + title.toLowerCase() + ' found in this period.</p>';
      return x;
    };
    h += partySec('mgB', 'B', 'Debtors', 'Customer', R.debtors.parties, R.debtors.T, 'Money customers owe us.');
    h += partySec('mgC', 'C', 'Creditors (suppliers)', 'Supplier', R.suppliersOnly.parties, R.suppliersOnly.T, 'Money we owe suppliers of material and services (contractors are shown separately).');
    h += partySec('mgD', 'D', 'Contractors', 'Contractor', R.contractors.parties, R.contractors.T, 'Money we owe contractors. A contractor is a creditor whose bills are booked to contract / sub-contract expenses.');
    // ---- E cash & bank
    h += '<h2 class="sec"><span>E</span>Cash and bank</h2>';
    const bal = a => ({ name: a.name, type: a.cls === 'cash' ? 'Cash' : 'Bank', opening: a.opening, inflow: a.inflow, outflow: a.outflow, closing: a.closing });
    h += table({ id: 'mgE', title: 'Balances on ' + asOn + ': cash and each bank', note: 'A negative bank balance means the account is overdrawn.', cols: [{ k: 'name', h: 'Account' }, { k: 'type', h: 'Type' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'inflow', h: 'Received', f: 'money' }, { k: 'outflow', h: 'Paid', f: 'money' }, { k: 'closing', h: 'Balance', f: 'money' }], rows: bankA.map(bal).concat(cashA.map(bal)) });
    const catSum = (list, k, key) => sumBy(list, a => (a.cat[k] || {})[key] || 0);
    const allCats = Array.from(new Set([].concat.apply([], accs.map(a => Object.keys(a.cat)))));
    const outRows = allCats.map(k => ({ head: plainCat(k), cash: catSum(cashA, k, 'out'), bank: catSum(bankA, k, 'out') })).filter(r => r.cash + r.bank > 0.5).map(r => Object.assign(r, { total: r.cash + r.bank, pc: P(r.cash, r.cash + r.bank) })).sort((a, b) => b.total - a.total);
    const exOnly = outRows.filter(r => /^Paid for:|salary|wages/i.test(r.head));
    h += card('Top payments: cash vs bank', stack100(outRows.slice(0, 10).map(r => ({ label: r.head.replace('Paid for: ', ''), parts: [{ value: r.cash }, { value: r.bank }] })), ['Cash', 'Bank']));
    h += table({ id: 'mgPay', title: 'Payments head-wise: how much in cash and how much through bank', note: 'Includes payments to suppliers and contractors, salary, site and all expense heads.', limit: 30, cols: [{ k: 'head', h: 'Paid for' }, { k: 'cash', h: 'Cash', f: 'money' }, { k: 'bank', h: 'Bank', f: 'money' }, { k: 'total', h: 'Total', f: 'money' }, { k: 'pc', h: '% paid in cash', f: 'pct', sum: false }], rows: outRows });
    const inRows = allCats.map(k => ({ head: plainCat(k), cash: catSum(cashA, k, 'in'), bank: catSum(bankA, k, 'in') })).filter(r => r.cash + r.bank > 0.5).map(r => Object.assign(r, { total: r.cash + r.bank })).sort((a, b) => b.total - a.total);
    h += table({ id: 'mgRec', title: 'Money received: head-wise', cols: [{ k: 'head', h: 'Received from' }, { k: 'cash', h: 'Cash', f: 'money' }, { k: 'bank', h: 'Bank', f: 'money' }, { k: 'total', h: 'Total', f: 'money' }], rows: inRows });
    const expOut = sumBy(exOnly, r => r.total), expCash = sumBy(exOnly, r => r.cash);
    h += card('', '<p class="plain">Of expenses paid (without suppliers and contractors), <b>' + pct(P(expCash, expOut)) + '</b> was paid in cash and <b>' + pct(P(expOut - expCash, expOut)) + '</b> through bank.</p>');
    // ---- F interest
    h += '<h2 class="sec"><span>F</span>Interest and bank charges</h2>';
    h += kpis([{ label: 'Interest paid', value: short(R.bankCharges.interest), sub: pct(sp(R.bankCharges.interest)) + ' of sales' }, { label: 'Bank charges', value: short(R.bankCharges.charges), sub: pct(sp(R.bankCharges.charges)) + ' of sales' }]);
    h += grid(card('Interest paid, by account', barH(R.bankInt.map(r => ({ label: r.account, value: r.interest })).sort((a, b) => b.value - a.value), { color: COLORS[7], max: 8 })), card('Average interest rate, by account (% a year)', barH(R.bankInt.filter(r => r.rate).map(r => ({ label: r.account, value: r.rate })), { fmt: 'pct', color: COLORS[3], max: 8 })));
    h += table({ id: 'mgF', title: 'Interest paid, bank-wise, with average rate', note: 'Average rate = interest ÷ average amount used in the overdraft / cash credit, for a year. Account names are shown as in Tally.', cols: [{ k: 'account', h: 'Bank / loan account' }, { k: 'interest', h: 'Interest paid', f: 'money' }, { k: 'avgUtilised', h: 'Average amount used', f: 'money' }, { k: 'rate', h: 'Average rate % a year', f: 'pct', sum: false }, { k: 'charges', h: 'Bank charges', f: 'money' }], rows: R.bankInt });
    // ---- G state-wise P&L
    h += '<h2 class="sec"><span>G</span>State-wise profit and loss</h2><p class="plain">Costs that cannot be tied to a state are shared among states in the ratio of their sales.</p>';
    const SR = R.states.rows.filter(r => Math.abs(r.sales) > 0.5 || Math.abs(r.profit) > 0.5);
    const hv = (r, k) => (r.allHeads || {})[k] || 0;
    const srow = r => { const c = hv(r, 'Contractor & Sub-contract'), l = hv(r, 'Labour & Wages'), si = hv(r, 'Site Expenses'), rn = hv(r, 'Rent'), m = r.purTotal; return { state: r.state, sales: r.sales, mat: m, con: c, lab: l, site: si, rent: rn, other: r.expTotal - c - l - si - rn, profit: r.profit }; };
    const srows = SR.map(srow);
    h += grid(card('Sales by state', barH(srows.map(r => ({ label: r.state, value: r.sales })).sort((a, b) => b.value - a.value), { color: COLORS[2], max: 14 })), card('Net profit by state', barH(srows.map(r => ({ label: r.state, value: r.profit })).sort((a, b) => b.value - a.value), { max: 14 })));
    h += card('Where each state\'s sales go (material, contractor, labour, site and rent, other, profit)', stack100(srows.map(r => ({ label: r.state, parts: [{ value: r.mat }, { value: r.con }, { value: r.lab }, { value: r.site + r.rent }, { value: r.other }, { value: r.profit }] })), ['Material', 'Contractor', 'Labour', 'Site + rent', 'Other', 'Profit']));
    h += table({ id: 'mgG', title: 'State-wise amounts', cols: [{ k: 'state', h: 'State' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'mat', h: 'Material', f: 'money' }, { k: 'con', h: 'Contractor', f: 'money' }, { k: 'lab', h: 'Labour', f: 'money' }, { k: 'site', h: 'Site expenses', f: 'money' }, { k: 'rent', h: 'Room rent', f: 'money' }, { k: 'other', h: 'Other expenses', f: 'money' }, { k: 'profit', h: 'Net profit', f: 'money' }], rows: srows });
    const pr = srows.map(r => ({ state: r.state, mat: P(r.mat, r.sales), con: P(r.con, r.sales), lab: P(r.lab, r.sales), site: P(r.site, r.sales), rent: P(r.rent, r.sales), other: P(r.other, r.sales), profit: P(r.profit, r.sales) }));
    pr.push({ state: 'Total company', mat: sp(mat), con: sp(con), lab: sp(lab), site: sp(ex['Site Expenses'] || 0), rent: sp(ex['Rent'] || 0), other: sp(other - (ex['Site Expenses'] || 0) - (ex['Rent'] || 0)), profit: sp(pl.profit), _cls: 'b' });
    h += table({ id: 'mgGp', title: 'State-wise: every cost as % of that state\'s sales (sales = 100%)', total: false, cols: [{ k: 'state', h: 'State' }, { k: 'mat', h: 'Material %', f: 'pct', sum: false }, { k: 'con', h: 'Contractor %', f: 'pct', sum: false }, { k: 'lab', h: 'Labour %', f: 'pct', sum: false }, { k: 'site', h: 'Site exp. %', f: 'pct', sum: false }, { k: 'rent', h: 'Room rent %', f: 'pct', sum: false }, { k: 'other', h: 'Other %', f: 'pct', sum: false }, { k: 'profit', h: 'Net profit %', f: 'pct', sum: false }], rows: pr });
    // ================= annexures
    h += '<h2 class="sec"><span>1</span>Annexure 1: Month-wise MIS</h2>';
    const MS = R.mis, mm = MS.months, g = (k, m) => (MS.rows[k] || {})[m] || 0;
    const qOf = i => Math.floor(i / 3);
    const lines = [];
    const addLine = (label, fn, cls, pctRow) => { const vals = mm.map((m, i) => fn(m, i)); const q = [0, 1, 2, 3].map(qi => sum(vals.filter((_, i) => qOf(i) === qi), x => x)); const o = { label, _cls: cls || '' }; mm.forEach((m, i) => { o['m' + i] = vals[i]; }); q.forEach((v, i) => { o['q' + i] = mm.length > i * 3 ? v : null; }); o.tot = sum(vals, x => x); lines.push(o); return vals; };
    const mSales = addLine('Sales', m => g('Sales', m), 'b');
    addLine('Other income', m => g('Other income', m));
    const dRows = MS.direct.filter(k => MS.rows[k]); dRows.forEach(k => addLine('   ' + k, m => g(k, m)));
    const stockV = addLine('Change in stock', m => MS.stock[m] || 0);
    const gp = addLine('Gross profit', (m, i) => g('Sales', m) + (MS.stock[m] || 0) - sum(dRows, k => g(k, m)), 'b');
    const iRows = MS.indirect.filter(k => MS.rows[k]); iRows.forEach(k => addLine('   ' + k, m => g(k, m)));
    const np = addLine('Net profit / (loss)', m => g('Sales', m) + g('Other income', m) + (MS.stock[m] || 0) - sum(dRows, k => g(k, m)) - sum(iRows, k => g(k, m)), 'b');
    addLine('EBITDA', m => g('Sales', m) + g('Other income', m) + (MS.stock[m] || 0) - sum(dRows, k => g(k, m)) - sum(iRows.filter(k => k !== 'Finance Cost' && k !== 'Depreciation'), k2 => g(k2, m)), 'b');
    const mcols = [{ k: 'label', h: 'Particulars' }].concat(mm.map((m, i) => ({ k: 'm' + i, h: mon(m), f: 'money' })), [0, 1, 2, 3].filter(i => mm.length > i * 3).map(i => ({ k: 'q' + i, h: 'Qtr ' + (i + 1), f: 'money' })), [{ k: 'tot', h: 'Total', f: 'money' }]);
    h += grid(card('Net profit % and gross profit % by month', lineChart(mm, [{ name: 'Gross profit %', values: gp.map((v, i) => P(v, mSales[i])), color: COLORS[2] }, { name: 'Net profit %', values: np.map((v, i) => P(v, mSales[i])), color: COLORS[0] }], { fmt: 'pct', catLabel: mon })), card('Sales and net profit by month', cols(mm, [{ name: 'Sales', values: mSales, color: COLORS[2] }, { name: 'Net profit', values: np, color: COLORS[0] }], { catLabel: mon })));
    h += table({ id: 'mgMis', title: 'Month-wise profit and loss with quarter totals', total: false, cols: mcols, rows: lines });
    const pc2 = lines.filter(l => /Gross profit|Net profit|EBITDA/.test(l.label)).map(l => { const o = { label: l.label + ' (% of sales)' }; mm.forEach((m, i) => { o['m' + i] = P(l['m' + i], mSales[i]); }); o.tot = P(l.tot, sum(mSales, x => x)); return o; });
    h += table({ id: 'mgMisP', title: 'Profit percentages of sales, month by month', total: false, cols: [{ k: 'label', h: 'Particulars' }].concat(mm.map((m, i) => ({ k: 'm' + i, h: mon(m), f: 'pct', sum: false })), [{ k: 'tot', h: 'Total', f: 'pct', sum: false }]), rows: pc2 });
    // 2, 3 state x head
    const heads = HEAD_ORDER(R);
    h += '<h2 class="sec"><span>2</span>Annexure 2: State-wise expenses by head</h2>';
    const mat2 = SR.map(r => { const o = { state: r.state, sales: r.sales }; heads.forEach((k, i) => { o['h' + i] = hv(r, k); }); o.profit = r.profit; return o; });
    h += table({ id: 'mgX2', title: 'State and expense head (amount)', note: 'Expenses not tagged to a state are shared in the ratio of sales.', cols: [{ k: 'state', h: 'State' }, { k: 'sales', h: 'Sales', f: 'money' }].concat(heads.map((k, i) => ({ k: 'h' + i, h: k, f: 'money' })), [{ k: 'profit', h: 'Net profit', f: 'money' }]), rows: mat2 });
    h += '<h2 class="sec"><span>3</span>Annexure 3: State-wise expenses as % of sales</h2>';
    const mat3 = SR.map(r => { const o = { state: r.state }; heads.forEach((k, i) => { o['h' + i] = P(hv(r, k), r.sales); }); o.profit = P(r.profit, r.sales); return o; });
    mat3.push(Object.assign({ state: 'Total company', _cls: 'b' }, ...heads.map((k, i) => ({ ['h' + i]: sp(ex[k] || 0) })), { profit: sp(pl.profit) }));
    h += table({ id: 'mgX3', title: 'State and expense head (% of state sales)', total: false, cols: [{ k: 'state', h: 'State' }].concat(heads.map((k, i) => ({ k: 'h' + i, h: k, f: 'pct', sum: false })), [{ k: 'profit', h: 'Net profit', f: 'pct', sum: false }]), rows: mat3 });
    // 4-6 bill-wise
    const billSec = (n, key, title, L) => {
      let x = '<h2 class="sec"><span>' + n + '</span>Annexure ' + n + ': ' + title + '</h2>';
      const rows = []; L.forEach(p => (p.openItems || []).forEach(o => rows.push({ party: p.party, bill: o.name, date: o.date, amt: o.amt, age: o.age, site: o.site === R.unalloc ? '' : (o.site || '') })));
      x += rows.length ? table({ id: key, title: 'Unpaid bills, oldest first', sortK: 'age', sortD: -1, limit: 60, cols: [{ k: 'party', h: 'Party' }, { k: 'bill', h: 'Bill / reference' }, { k: 'date', h: 'Bill date', f: 'date' }, { k: 'amt', h: 'Balance', f: 'money' }, { k: 'age', h: 'Days outstanding', f: 'days', sum: false }, { k: 'site', h: 'Site' }], rows }) : '<p class="note">No unpaid bills.</p>';
      return x;
    };
    h += billSec(4, 'mgBd', 'Bill-wise debtors', R.debtors.parties) + billSec(5, 'mgBs', 'Bill-wise suppliers', R.suppliersOnly.parties) + billSec(6, 'mgBc', 'Bill-wise contractors', R.contractors.parties);
    h += '<h2 class="sec"><span>7</span>Annexure 7: Cash and bank, head-wise</h2>';
    [].concat(bankA, cashA).forEach((a, i) => { const hr = Object.keys(a.cat).map(k => ({ head: plainCat(k), in: a.cat[k].in || 0, out: a.cat[k].out || 0 })).sort((x, y) => (y.in + y.out) - (x.in + x.out)); if (hr.length) h += table({ id: 'mgH' + i, title: a.name, limit: 25, cols: [{ k: 'head', h: 'Head' }, { k: 'in', h: 'Received', f: 'money' }, { k: 'out', h: 'Paid', f: 'money' }], rows: hr }); });
    h += '<h2 class="sec"><span>8</span>Annexure 8: Ledger and cost-centre wise</h2>';
    h += ledgerTable(R, ['Sales'], 'mgLs', 'Sales ledgers') + ledgerTable(R, ['Purchase'], 'mgLp', 'Purchase ledgers') + ledgerTable(R, ['Expense'], 'mgLe', 'Expense ledgers');
    h += '<h2 class="sec"><span>9</span>Annexure 9: GST state-wise</h2>';
    h += table({ id: 'mgGst', title: 'GST liability, credit and payment', note: 'Credit and cash payments are split in proportion to each state\'s liability.', cols: [{ k: 'state', h: 'State' }, { k: 'output', h: 'GST collected', f: 'money' }, { k: 'input', h: 'GST credit (ITC)', f: 'money' }, { k: 'net', h: 'Net to pay', f: 'money' }, { k: 'paidCredit', h: 'Paid by credit', f: 'money' }, { k: 'paidCash', h: 'Paid in cash', f: 'money' }, { k: 'balance', h: 'Still to pay', f: 'money' }], rows: R.gst.stateRows });
    return h;
  };
  function HEAD_ORDER(R) { const t = {}; R.states.rows.forEach(r => Object.keys(r.allHeads || {}).forEach(k => { t[k] = (t[k] || 0) + Math.abs(r.allHeads[k]); })); return Object.keys(t).filter(k => t[k] > 0.5).sort((a, b) => t[b] - t[a]); }

  V.schedules = R => {
    const pl = R.pl, d = R.debtors.T, c = R.creditors.T, B = pl.byClass || {};
    const accs = Object.values(R.cf.accounts);
    const cashA = accs.filter(a => a.cls === 'cash'), bankA = accs.filter(a => a.cls === 'bank');
    const clC = sumBy(cashA, a => a.closing), clB = sumBy(bankA, a => a.closing);
    const asOn = dmy(R.asOn);
    const SR = R.states.rows, und = R.states.undefined;
    const mat = R.material;
    let h = '';
    // ===== cover summary
    h += '<div class="cover"><div class="cv1">' + esc(R.company) + '</div><div class="cv2">Management summary</div><div class="cv3">Financial year period ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + ' · Figures as per Tally data up to ' + asOn + '</div></div>';
    if (!pl.totalSales) h += card('', '<p class="warnbox"><b>No sales were found.</b> Your sales may be booked under a group (for example <i>Contract Receipts</i>) that Tally does not treat as Sales Accounts. Open <b>Settings</b>, find the box <i>"Is any sales missing?"</i>, mark those ledgers as <b>Count as sales</b> and save. The profit shown below is not correct until sales are picked up.</p>');
    else if (R.autoSales && R.autoSales.length) h += card('', '<p class="note">These ledgers are not in Sales Accounts in Tally, but were counted as sales because they are credited on customer bills: <b>' + esc(R.autoSales.map(x => x.ledger).join(', ')) + '</b>. You can change this in Settings.</p>');
    h += kpis([
      { label: 'Total sales', value: short(pl.totalSales), sub: 'Contract ' + short(pl.salesType['Contract Receipts'] || 0) + '<br>Material ' + short(pl.salesType['Material Sales'] || 0) },
      { label: 'Material purchased', value: short(B.purchase || 0), sub: pct(P(B.purchase || 0, pl.totalSales)) + ' of sales' },
      { label: 'All expenses', value: short(pl.totalExp - (B.purchase || 0)), sub: pct(P(pl.totalExp - (B.purchase || 0), pl.totalSales)) + ' of sales' },
      { label: 'Profit / (loss)', value: short(pl.profit), sub: 'Margin ' + pct(P(pl.profit, pl.totalSales)), status: pl.profit < 0 ? 'bad' : 'good' },
      { label: 'To receive from customers', value: short(d.closing), sub: 'Over ' + R.overdueDays + ' days old: ' + short(d.ageing.over), status: d.ageing.over > 0.25 * d.closing ? 'bad' : '' },
      { label: 'To pay to suppliers', value: short(c.closing), sub: 'Over ' + R.overdueDays + ' days old: ' + short(c.ageing.over) },
      { label: 'Bank balance on ' + asOn, value: short(clB), sub: bankA.length + ' bank account(s)', status: clB < 0 ? 'bad' : '' },
      { label: 'Cash in hand on ' + asOn, value: short(clC), sub: 'Cash paid in the period ' + short(sumBy(cashA, a => a.outflow)), status: clC < 0 ? 'bad' : '' }]);
    const m = R.months.filter(x => x.month >= R.period.from.slice(0, 7) && x.month <= R.period.to.slice(0, 7));
    h += grid(card('Month by month: sales and expenses', cols(m.map(x => x.month), [{ name: 'Sales', values: m.map(x => x.sales), color: COLORS[2] }, { name: 'Expenses', values: m.map(x => x.exp), color: COLORS[1] }], { catLabel: mon })),
      card('Where the sales money went', donut([{ label: 'Material purchased', value: B.purchase || 0 }, { label: 'Other expenses', value: Math.max(0, pl.totalExp - (B.purchase || 0)) }, { label: 'Profit', value: Math.max(0, pl.profit), color: '#00b894' }], { center: 'Sales' })));
    const read = [];
    read.push('You sold <b>' + lakh(pl.totalSales) + '</b>' + (pl.salesType['Contract Receipts'] ? ' (contract work ' + lakh(pl.salesType['Contract Receipts']) + ', material ' + lakh(pl.salesType['Material Sales'] || 0) + ')' : '') + '.');
    read.push('Material consumed was <b>' + lakh(mat.consumed) + '</b>, which is <b>' + pct(mat.pctSales) + '</b> of sales.');
    read.push('Other expenses were <b>' + lakh(pl.totalExp - (B.purchase || 0)) + '</b> (' + pct(P(pl.totalExp - (B.purchase || 0), pl.totalSales)) + ' of sales).');
    read.push(pl.profit >= 0 ? 'After all costs you earned a profit of <b>' + lakh(pl.profit) + '</b> (' + pct(P(pl.profit, pl.totalSales)) + ' of sales).' : 'After all costs there is a loss of <b>' + lakh(-pl.profit) + '</b>.');
    read.push('Customers still owe <b>' + lakh(d.closing) + '</b> and you owe suppliers <b>' + lakh(c.closing) + '</b>.');
    h += card('In simple words', '<ul class="plainlist">' + read.map(x => '<li>' + x + '</li>').join('') + '</ul>');

    // ===== 1 sales
    h += sec('1', 'Sales', 'How much was sold, in which state and at which site.');
    h += kpis([{ label: 'Total sales', value: short(pl.totalSales) }, { label: 'Contract receipts', value: short(pl.salesType['Contract Receipts'] || 0), sub: pct(P(pl.salesType['Contract Receipts'] || 0, pl.totalSales)) }, { label: 'Material sales', value: short(pl.salesType['Material Sales'] || 0), sub: pct(P(pl.salesType['Material Sales'] || 0, pl.totalSales)) }]);
    h += grid(card('Sales by state', donut(SR.map(r => ({ label: r.state, value: r.sales })), { center: 'Sales' })), card('Sales month by month', cols(m.map(x => x.month), [{ name: 'Sales', values: m.map(x => x.sales), color: COLORS[2] }], { catLabel: mon })));
    h += table({ id: 'sm1State', title: 'State-wise sales', cols: [{ k: 'state', h: 'State' }, { k: 'contract', h: 'Contract receipts', f: 'money' }, { k: 'material', h: 'Material sales', f: 'money' }, { k: 'sales', h: 'Total sales', f: 'money' }, { k: 'salesPct', h: '% of total', f: 'pct', sum: false }], rows: SR });
    h += table({ id: 'sm1Site', title: 'Site-wise sales', cols: [{ k: 'site', h: 'Site / cost centre' }, { k: 'contract', h: 'Contract receipts', f: 'money' }, { k: 'material', h: 'Material sales', f: 'money' }, { k: 'sales', h: 'Total sales', f: 'money' }, { k: 'pct', h: '% of total', f: 'pct', sum: false }],
      rows: R.sitePL.filter(r => Math.abs(r.sales) > 0.5).map(r => ({ site: r.site === R.unalloc ? 'Not linked to a site' : r.site, contract: r.contract, material: r.material, sales: r.sales, pct: P(r.sales, pl.totalSales) })) });
    h += ledgerTable(R, ['Sales'], 'sm1Led', 'Ledger-wise sales (with cost centres)');

    // ===== 2 purchases
    h += sec('2', 'Purchases and material used', 'How much material was bought, and how much of every ₹100 of sales it takes.');
    h += kpis([{ label: 'Material purchased', value: short(mat.purchase), sub: pct(mat.purPctSales) + ' of sales' }, { label: 'Material used (consumed)', value: short(mat.consumed), sub: pct(mat.pctSales) + ' of sales', status: mat.pctSales > 75 ? 'bad' : '' }, { label: 'Stock at end', value: short(mat.closing), sub: 'Stock at start ' + short(mat.opening) }]);
    h += table({ id: 'sm2Mat', title: 'Material consumption in comparison with sales', total: false, cols: [{ k: 'l', h: 'Particulars' }, { k: 'v', h: 'Amount', f: 'money' }, { k: 'p', h: '% of sales', f: 'pct' }],
      rows: [{ l: 'Stock of material at the start', v: mat.opening, p: P(mat.opening, pl.totalSales) }, { l: 'Add: material purchased', v: mat.purchase, p: P(mat.purchase, pl.totalSales) }, { l: 'Less: stock of material at the end', v: -mat.closing, p: P(-mat.closing, pl.totalSales) }, { l: 'Material used (consumed)', v: mat.consumed, p: mat.pctSales, _cls: 'b' }, { l: 'Total sales', v: pl.totalSales, p: 100 }] });
    const pr = SR.map(r => ({ state: r.state, sales: r.sales, purchase: r.purTotal, purToSales: r.purToSales, share: r.purPct }));
    h += grid(card('Purchases by state', donut(pr.map(r => ({ label: r.state, value: r.purchase })), { center: 'Purchases' })), card('Purchases as % of sales, state-wise', barH(pr.filter(r => r.purToSales != null).map(r => ({ label: r.state, value: r.purToSales })), { fmt: 'pct', color: COLORS[1] })));
    h += table({ id: 'sm2State', title: 'State-wise purchases', cols: [{ k: 'state', h: 'State' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'purchase', h: 'Purchases', f: 'money' }, { k: 'purToSales', h: 'Purchases as % of sales', f: 'pct', sum: false }, { k: 'share', h: '% of total purchases', f: 'pct', sum: false }], rows: pr });
    h += ledgerTable(R, ['Purchase'], 'sm2Led', 'Ledger-wise purchases (with cost centres)');

    // ===== 3 expenses
    h += sec('3', 'Expenses', 'Every expense head, how much of sales it takes, and where it was spent.');
    const exH = R.expMode.filter(e => e.head !== 'Purchase / Material');
    const exTot = sumBy(exH, e => e.amt);
    h += kpis([{ label: 'Total expenses (without material)', value: short(exTot), sub: pct(P(exTot, pl.totalSales)) + ' of sales' }, { label: 'Biggest expense', value: exH[0] ? esc(exH[0].head) : '-', sub: exH[0] ? short(exH[0].amt) + ' · ' + pct(exH[0].pctSales) + ' of sales' : '' }]);
    h += grid(card('Expense heads as % of sales', barH(exH.map(e => ({ label: e.head, value: e.pctSales })), { fmt: 'pct', color: COLORS[1], max: 14 })), card('Share of total expenses', donut(exH.map(e => ({ label: e.head, value: e.amt })), { center: 'Expenses' })));
    h += table({ id: 'sm3Head', title: 'Head-wise expenses', cols: [{ k: 'head', h: 'Expense head' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'pctSales', h: '% of total sales', f: 'pct', sum: false }, { k: 'pctExp', h: '% of total expenses', f: 'pct', sum: false }, { k: 'cash', h: 'Paid in cash', f: 'money' }, { k: 'bank', h: 'Paid by bank', f: 'money' }, { k: 'credit', h: 'Not yet paid / adjusted', f: 'money' }],
      rows: exH.map(e => Object.assign({}, e, { pctExp: P(e.amt, exTot) })) });
    const siteList = Object.keys(pl.bySite).sort((a, b) => pl.bySite[b].exp - pl.bySite[a].exp);
    const topS = siteList.slice(0, 7), restS = siteList.slice(7);
    const hm = exH.map(e => { const o = { head: e.head, total: e.amt, pct: e.pctSales }; topS.forEach((s, i) => { o['s' + i] = (pl.bySite[s].heads || {})[e.head] || 0; }); if (restS.length) o.sOther = sumBy(restS, s => (pl.bySite[s].heads || {})[e.head] || 0); return o; });
    h += table({ id: 'sm3Site', title: 'Head-wise and site-wise expenses', note: 'Expenses booked to a cost centre / site appear in that site\'s column. Expenses not tagged to any site are in "Not linked to a site".', cols: [{ k: 'head', h: 'Expense head' }, { k: 'total', h: 'Total', f: 'money' }, { k: 'pct', h: '% of sales', f: 'pct', sum: false }]
      .concat(topS.map((s, i) => ({ k: 's' + i, h: s === R.unalloc ? 'Not linked to a site' : s, f: 'money' }))).concat(restS.length ? [{ k: 'sOther', h: 'Other sites (' + restS.length + ')', f: 'money' }] : []), rows: hm });
    h += table({ id: 'sm3SiteTot', title: 'Site-wise total expenses against sales', cols: [{ k: 'site', h: 'Site / cost centre' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'exp', h: 'Expenses (without material)', f: 'money' }, { k: 'p', h: 'Expenses as % of sales', f: 'pct', sum: false }],
      rows: siteList.map(s => { const x = pl.bySite[s]; const e = x.exp - ((x.heads || {})['Purchase / Material'] || 0); return { site: s === R.unalloc ? 'Not linked to a site' : s, sales: x.sales, exp: e, p: P(e, x.sales) }; }).filter(r => Math.abs(r.exp) > 0.5 || Math.abs(r.sales) > 0.5) });
    h += ledgerTable(R, ['Expense'], 'sm3Led', 'Ledger-wise expenses (with cost centres)');

    // ===== 4 profit
    h += sec('4', 'Profit', 'How much was earned in each state and at each site after all costs.');
    const bridge = [{ l: 'Sales', v: pl.totalSales }, { l: 'Add: other income', v: pl.totalOtherInc }, { l: 'Less: material purchased', v: -(B.purchase || 0) }, { l: 'Less: other expenses', v: -(pl.totalExp - (B.purchase || 0)) }, { l: 'Add / (less): change in stock', v: pl.stockChange }, { l: 'Profit / (loss)', v: pl.profit, _cls: 'b' }];
    h += grid(card('How profit is worked out', '<table class="mini-t">' + bridge.map(r => '<tr class="' + (r._cls || '') + '"><td>' + esc(r.l) + '</td><td class="n">' + money(r.v) + '</td></tr>').join('') + '</table>'), card('Profit by state', barH(SR.map(r => ({ label: r.state, value: r.profit, tip: 'Margin ' + pct(r.margin) })))));
    h += table({ id: 'sm4State', title: 'State-wise profit', note: 'Costs that cannot be tied to a state (head office costs) are shared among states in the ratio of their sales.', cols: [{ k: 'state', h: 'State' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'purTotal', h: 'Material purchased', f: 'money' }, { k: 'expTotal', h: 'Other expenses', f: 'money' }, { k: 'otherIncTotal', h: 'Other income', f: 'money' }, { k: 'profit', h: 'Profit', f: 'money' }, { k: 'margin', h: 'Profit % of sales', f: 'pct', sum: false }], rows: SR });
    h += table({ id: 'sm4Site', title: 'Site-wise profit', cols: [{ k: 'site', h: 'Site / cost centre' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'totalExp', h: 'Expenses (with share of common costs)', f: 'money' }, { k: 'profit', h: 'Profit', f: 'money' }, { k: 'margin', h: 'Profit % of sales', f: 'pct', sum: false }],
      rows: R.sitePL.map(r => ({ site: r.site === R.unalloc ? 'Not linked to a site' : r.site, sales: r.sales + r.commonSales, totalExp: r.totalExp, profit: r.profit, margin: P(r.profit, r.sales + r.commonSales) })) });

    // ===== 5 cash and bank
    h += sec('5', 'Cash and bank', 'Money at the start, money received, money paid and money left, for cash and for every bank separately.');
    const flow = a => ({ name: a.name, type: a.cls === 'cash' ? 'Cash' : 'Bank', opening: a.opening, inflow: a.inflow, outflow: a.outflow, closing: a.closing });
    const bal = bankA.map(flow).sort((x, y) => y.closing - x.closing).concat(cashA.map(flow));
    const tt = (n, l) => ({ name: n, type: '', opening: sumBy(l, a => a.opening), inflow: sumBy(l, a => a.inflow), outflow: sumBy(l, a => a.outflow), closing: sumBy(l, a => a.closing), _cls: 'b' });
    h += kpis([{ label: 'Total at the start', value: short(R.cf.total.opening) }, { label: 'Total received', value: short(R.cf.total.inflow), status: 'good' }, { label: 'Total paid', value: short(R.cf.total.outflow) }, { label: 'Total on ' + asOn, value: short(R.cf.total.closing), status: R.cf.total.closing < 0 ? 'bad' : '' }]);
    h += table({ id: 'sm5Acc', title: 'Cash and each bank account', total: false, note: 'A negative bank balance means the account is overdrawn (cash credit / overdraft used).', cols: [{ k: 'name', h: 'Account' }, { k: 'type', h: 'Type' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'inflow', h: 'Received', f: 'money' }, { k: 'outflow', h: 'Paid', f: 'money' }, { k: 'closing', h: 'Balance', f: 'money' }],
      rows: bal.concat([tt('Total of all banks', bankA), tt('Cash in hand', cashA), tt('Total cash and bank', accs)]) });
    // head-wise per account
    const heads = a => Object.keys(a.cat).map(k => ({ head: plainCat(k), group: GROUP_PLAIN[R.cf.cats[k]] || R.cf.cats[k], in: a.cat[k].in || 0, out: a.cat[k].out || 0 })).sort((x, y) => (y.in + y.out) - (x.in + x.out));
    bal.forEach((b, i) => { const a = R.cf.accounts[b.name]; const hr = heads(a); if (!hr.length) return;
      h += table({ id: 'sm5H' + i, title: b.name + ': received and paid, head-wise', limit: 25, cols: [{ k: 'head', h: 'Head' }, { k: 'group', h: 'Kind of money' }, { k: 'in', h: 'Received', f: 'money' }, { k: 'out', h: 'Paid', f: 'money' }], rows: hr }); });
    // cash flow statement in simple words
    const fr = flowSummaryRows(R); const catOf = (list, cat, k) => sumBy(list, a => (a.cat[cat] || {})[k] || 0);
    const opC = sumBy(cashA, a => a.opening), opB = sumBy(bankA, a => a.opening);
    const cfRows = [{ head: 'Money at the start', cash: opC, bank: opB, _cls: 'b' }];
    ['Operating', 'Investing', 'Financing', 'Transfers'].forEach(g => {
      const rr = fr.filter(r => r.group === g); if (!rr.length) return;
      cfRows.push({ head: GROUP_PLAIN[g], _cls: 'grp' });
      rr.forEach(r => cfRows.push({ head: '   ' + plainCat(r.category), cash: catOf(cashA, r.category, 'in') - catOf(cashA, r.category, 'out'), bank: catOf(bankA, r.category, 'in') - catOf(bankA, r.category, 'out') }));
      cfRows.push({ head: 'Net ' + GROUP_PLAIN[g].toLowerCase(), cash: sumBy(rr, r => catOf(cashA, r.category, 'in') - catOf(cashA, r.category, 'out')), bank: sumBy(rr, r => catOf(bankA, r.category, 'in') - catOf(bankA, r.category, 'out')), _cls: 'b' });
    });
    cfRows.push({ head: 'Money at the end', cash: clC, bank: clB, _cls: 'b' });
    h += table({ id: 'sm5CF', title: 'Cash flow statement in simple words: cash and bank separately', total: false, note: 'Plus (+) means money came in, minus (−) means money went out.', cols: [{ k: 'head', h: 'Particulars' }, { k: 'cash', h: 'Cash', f: 'money' }, { k: 'bank', h: 'All banks together', f: 'money' }], rows: cfRows });
    h += card('Money received and paid, month by month', cols(m.map(x => x.month), [{ name: 'Received', values: m.map(x => x.in), color: COLORS[2] }, { name: 'Paid', values: m.map(x => x.out), color: COLORS[1] }], { catLabel: mon }));

    // ===== 6 bank interest
    h += sec('6', 'Bank interest and bank charges', 'What the banks have charged, and the average rate of interest paid.');
    h += kpis([{ label: 'Interest paid to banks', value: short(R.bankCharges.interest) }, { label: 'Charges taken by banks', value: short(R.bankCharges.charges) }, { label: 'Interest as % of sales', value: pct(P(R.bankCharges.interest, pl.totalSales)) }]);
    h += table({ id: 'sm6', title: 'Bank-wise interest, average rate and charges', note: 'Average rate = interest ÷ average amount used in the overdraft / cash credit × 365 ÷ days. It is shown only for accounts that were overdrawn; interest on term loans has no rate here.', cols: [{ k: 'account', h: 'Bank account' }, { k: 'interest', h: 'Interest paid', f: 'money' }, { k: 'avgUtilised', h: 'Average amount used', f: 'money' }, { k: 'rate', h: 'Average rate % a year', f: 'pct', sum: false }, { k: 'charges', h: 'Bank charges', f: 'money' }, { k: 'closing', h: 'Balance on ' + asOn, f: 'money' }], rows: R.bankInt });

    // ===== 7 debtors, 8 creditors
    h += sec('7', 'Debtors: money to receive from customers', 'Opening, bills issued, amount received and what is still outstanding (oldest bill adjusted first).');
    h += partySheet(R, 'debtors');
    h += sec('8', 'Creditors: money to pay to suppliers', 'Opening, purchases, amount paid and what is still payable (oldest bill adjusted first).');
    h += partySheet(R, 'creditors');

    // ===== 9 GST
    h += sec('9', 'GST', 'GST collected from customers, GST paid to suppliers (credit), and what was paid to government in cash.');
    const g = R.gst;
    h += kpis([{ label: 'GST collected on sales', value: short(g.totalOutput) }, { label: 'GST paid on purchases (credit)', value: short(g.totalInput) }, { label: 'To be paid to government', value: short(g.netLiability), status: g.netLiability > 0 ? '' : 'good' },
      { label: 'Set off with credit', value: short(g.paidCredit) }, { label: 'Paid in cash', value: short(g.paidCash) }]);
    h += table({ id: 'sm9', title: 'State-wise GST', note: 'Credit and cash payments are shown state-wise in proportion to each state\'s liability, because Tally records payments for the whole company.', cols: [{ k: 'state', h: 'State' }, { k: 'output', h: 'GST collected (liability)', f: 'money' }, { k: 'input', h: 'GST credit (ITC)', f: 'money' }, { k: 'net', h: 'Net to pay', f: 'money' }, { k: 'paidCredit', h: 'Paid by credit', f: 'money' }, { k: 'paidCash', h: 'Paid in cash', f: 'money' }, { k: 'balance', h: 'Still to pay', f: 'money' }], rows: g.stateRows });
    return h;
  };

  // Part 2: full state-wise and party-wise contribution
  V.states = R => {
    const pl = R.pl, SR = R.states.rows, U = R.states.undefined;
    let h = '';
    h += table({ id: 'sumState', title: 'State-wise sales, purchases and profit', total: true,
      note: 'Purchases, expenses, other income and stock change that cannot be linked to a state (' + short(U.purchase) + ' purchases, ' + short(U.exp) + ' expenses) are shared among states in the ratio of state sales' + (U.movedFrom ? ' (this includes costs from suppliers in ' + U.movedFrom.join(', ') + ', where there are no sales)' : '') + '. State comes from the ledger name, the site\'s state in Settings, or the customer / supplier\'s state or GSTIN.',
      cols: [{ k: 'state', h: 'State' }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'salesPct', h: '% of total sales', f: 'pct' }, { k: 'contract', h: 'Contract', f: 'money' }, { k: 'material', h: 'Material', f: 'money' },
        { k: 'purTotal', h: 'Purchases', f: 'money' }, { k: 'purPct', h: '% of total purchases', f: 'pct' }, { k: 'purToSales', h: 'Purchase % of state sales', f: 'pct' },
        { k: 'expTotal', h: 'Expenses', f: 'money' }, { k: 'expToSales', h: 'Exp. % of state sales', f: 'pct' }, { k: 'otherIncTotal', h: 'Other income', f: 'money' }, { k: 'stock', h: 'Stock change', f: 'money' },
        { k: 'profit', h: 'Profit', f: 'money' }, { k: 'margin', h: 'Margin', f: 'pct' }, { k: 'profitPct', h: '% of total profit', f: 'pct' }],
      rows: SR.map(r => Object.assign({}, r, { expToSales: P(r.expTotal, r.sales) })) });
    if (SR.length > 1) {
      const heads = Object.keys(pl.exp).sort((a, b) => pl.exp[b] - pl.exp[a]);
      const hr = heads.map(hd => { const o = { head: hd }; SR.forEach((r, i) => { o['a' + i] = r.allHeads[hd] || 0; o['p' + i] = P(r.allHeads[hd] || 0, r.sales); }); o.total = pl.exp[hd]; o.tp = P(pl.exp[hd], pl.totalSales); return o; });
      const cl = [{ k: 'head', h: 'Expense head' }];
      SR.forEach((r, i) => { cl.push({ k: 'a' + i, h: r.state, f: 'money' }); cl.push({ k: 'p' + i, h: '% of ' + r.state + ' sales', f: 'pct' }); });
      cl.push({ k: 'total', h: 'Total', f: 'money' }, { k: 'tp', h: '% of total sales', f: 'pct' });
      h += table({ id: 'sumExpState', title: 'Head-wise expenses state-wise (with share of common costs)', cols: cl, rows: hr });
    }
    h += table({ id: 'sumClient', title: 'Client-wise sales and contribution (all clients)',
      cols: [{ k: 'party', h: 'Client' }, { k: 'state', h: 'State' }, { k: 'netSales', h: 'Sales (net of GST)', f: 'money' }, { k: 'sharePct', h: '% of total sales', f: 'pct' }, { k: 'received', h: 'Received', f: 'money' }, { k: 'closing', h: 'Outstanding', f: 'money' }, { k: 'realDays', h: 'Avg realisation', f: 'days' }],
      rows: R.debtors.parties.filter(p => p.netSales || p.invoices).map(p => ({ party: p.party, state: E.stateName(st.M.ledgers[p.party].state) || E.stateFromGSTIN(p.gstin), netSales: p.netSales, sharePct: p.sharePct, received: p.received, closing: p.closing, realDays: p.realDays })) });
    h += table({ id: 'sumSupp', title: 'Supplier-wise purchases and contribution (all suppliers)',
      cols: [{ k: 'party', h: 'Supplier' }, { k: 'state', h: 'State' }, { k: 'netSales', h: 'Purchases (net of GST)', f: 'money' }, { k: 'sharePct', h: '% of total purchases', f: 'pct' }, { k: 'paid', h: 'Paid', f: 'money' }, { k: 'closing', h: 'Outstanding', f: 'money' }, { k: 'realDays', h: 'Avg payment', f: 'days' }],
      rows: R.creditors.parties.filter(p => p.netSales || p.invoices).map(p => ({ party: p.party, state: E.stateName(st.M.ledgers[p.party].state) || E.stateFromGSTIN(p.gstin), netSales: p.netSales, sharePct: p.sharePct, paid: p.received, closing: p.closing, realDays: p.realDays })) });
    return h;
  };

  function sugList(items) {
    const ic = { high: '⚠', medium: '●', low: 'ℹ', good: '✓' };
    const lb = { high: 'Act now', medium: 'Review', low: 'Note', good: 'Good' };
    return '<ul class="sug">' + items.map(s => '<li class="' + s.level + '"><span class="tag">' + ic[s.level] + ' ' + lb[s.level] + '</span><b>' + esc(s.area) + ':</b> ' + esc(s.text) + '</li>').join('') + '</ul>';
  }

  V.sales = R => {
    const pl = R.pl;
    let h = kpis([
      { label: 'Total sales', value: short(pl.totalSales) },
      { label: 'Contract receipts', value: short(pl.salesType['Contract Receipts'] || 0), sub: pct(P(pl.salesType['Contract Receipts'] || 0, pl.totalSales)) },
      { label: 'Material sales', value: short(pl.salesType['Material Sales'] || 0), sub: pct(P(pl.salesType['Material Sales'] || 0, pl.totalSales)) },
      { label: 'Other income', value: short(pl.totalOtherInc) }
    ]);
    const tot = pl.totalSales;
    h += grid(card('Sales by site', barH(R.sitePL.map(s => ({ label: s.site, value: s.sales })))),
      card('Sales by month', cols(R.months.map(x => x.month).filter(m => m >= R.period.from.slice(0, 7) && m <= R.period.to.slice(0, 7)), [{ name: 'Sales', values: R.months.filter(x => x.month >= R.period.from.slice(0, 7) && x.month <= R.period.to.slice(0, 7)).map(x => x.sales) }], { catLabel: mon })));
    h += table({ id: 'salesSite', title: 'Site-wise sales', cols: [{ k: 'site', h: 'Site' }, { k: 'contract', h: 'Contract receipts', f: 'money' }, { k: 'material', h: 'Material sales', f: 'money' }, { k: 'sales', h: 'Total sales', f: 'money' }, { k: 'share', h: '% of total', f: 'pct' }],
      rows: R.sitePL.filter(s => s.sales || s.contract || s.material).map(s => ({ site: s.site, contract: s.contract, material: s.material, sales: s.sales, share: P(s.sales, tot) })) });
    h += table({ id: 'salesLedger', title: 'Sales ledger-wise', note: 'Contract / material split comes from Settings → Sales ledgers.', cols: [{ k: 'ledger', h: 'Sales ledger' }, { k: 'type', h: 'Type' }, { k: 'site', h: 'Site (ledger mapping)' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'share', h: '% of total', f: 'pct' }],
      rows: Object.keys(pl.salesLedger).map(l => ({ ledger: l, type: R.map.salesType[l] || '', site: R.map.ledgerSite[l] || '', amt: pl.salesLedger[l], share: P(pl.salesLedger[l], tot) })).sort((a, b) => b.amt - a.amt) });
    h += table({ id: 'salesParty', title: 'Party-wise sales and contribution', cols: [{ k: 'party', h: 'Customer' }, { k: 'netSales', h: 'Sales (net of GST)', f: 'money' }, { k: 'sharePct', h: '% of total sales', f: 'pct' }, { k: 'billed', h: 'Billed incl. GST', f: 'money' }, { k: 'received', h: 'Received', f: 'money' }, { k: 'receivedPct', h: 'Received % of billed', f: 'pct' }],
      rows: R.debtors.parties.filter(p => p.netSales || p.invoices).map(p => ({ party: p.party, netSales: p.netSales, sharePct: p.sharePct, billed: p.invoices + p.otherDr, received: p.received, receivedPct: p.receivedPct })) });
    h += table({ id: 'otherInc', title: 'Other income', cols: [{ k: 'l', h: 'Ledger' }, { k: 'a', h: 'Amount', f: 'money' }], rows: Object.keys(pl.otherInc).map(l => ({ l, a: pl.otherInc[l] })).filter(r => Math.abs(r.a) > 0.5) });
    return h;
  };

  V.expenses = R => {
    const pl = R.pl, tot = pl.totalSales;
    const heads = Object.keys(pl.exp).sort((a, b) => pl.exp[b] - pl.exp[a]);
    let h = kpis([{ label: 'Total expenses', value: short(pl.totalExp), sub: pct(P(pl.totalExp, tot)) + ' of sales' },
      { label: 'Purchases / material', value: short(pl.exp['Purchase / Material'] || 0), sub: pct(P(pl.exp['Purchase / Material'] || 0, tot)) + ' of sales' },
      { label: 'Common (not site-linked)', value: short(R.common.exp), sub: R.siteNames.length ? 'Shared to sites in turnover ratio' : 'No site split available' }]);
    h += table({ id: 'expMode', title: 'Head-wise expenses: % of sales and mode of payment',
      note: '"Paid in cash" and "Paid by bank" are entries made straight from a cash or bank account to the expense. The rest was booked through suppliers, journals or provisions; suppliers were paid ' + short((R.credPaid || {}).bank || 0) + ' by bank and ' + short((R.credPaid || {}).cash || 0) + ' in cash in this period.',
      cols: [{ k: 'head', h: 'Expense head' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'pctSales', h: '% of sales', f: 'pct' }, { k: 'cash', h: 'Paid in cash', f: 'money' }, { k: 'bank', h: 'Paid by bank', f: 'money' }, { k: 'credit', h: 'Through suppliers / journal', f: 'money' }, { k: 'cashPct', h: 'Cash % of head', f: 'pct' }], rows: R.expMode });
    h += card('Expenses by head', barH(heads.map(k => ({ label: k, value: pl.exp[k], tip: pct(P(pl.exp[k], tot)) + ' of sales' })), { color: COLORS[1], max: 16 }));
    h += table({ id: 'expHead', title: 'Head-wise expenses', cols: [{ k: 'h', h: 'Expense head' }, { k: 'a', h: 'Amount', f: 'money' }, { k: 's', h: '% of sales', f: 'pct' }, { k: 'e', h: '% of expenses', f: 'pct' }, { k: 'p', h: 'Previous period', f: 'money' }],
      rows: heads.map(k => ({ h: k, a: pl.exp[k], s: P(pl.exp[k], tot), e: P(pl.exp[k], pl.totalExp), p: R.prev ? (R.prev.exp[k] || 0) : null })) });
    // site x head with apportionment
    const siteRows = R.sitePL.map(s => {
      const r = { site: s.site, direct: s.directExp, ap: s.apportionedExp, total: s.totalExp };
      heads.forEach(hd => r['h_' + hd] = (s.heads[hd] || 0) + (s.apHeads[hd] || 0));
      return r;
    });
    h += table({ id: 'expSite', title: 'Site-wise expenses (direct + share of common)', note: R.siteNames.length ? 'Expenses not booked to any site are shared among sites in the ratio of their turnover.' : 'No sites found. Use cost centres in Tally or map ledgers to sites in Settings.',
      cols: [{ k: 'site', h: 'Site' }, { k: 'direct', h: 'Booked to site', f: 'money' }, { k: 'ap', h: 'Share of common', f: 'money' }, { k: 'total', h: 'Total', f: 'money' }].concat(heads.map(hd => ({ k: 'h_' + hd, h: hd, f: 'money' }))), rows: siteRows });
    h += table({ id: 'expLedger', title: 'Ledger-wise expenses', cols: [{ k: 'l', h: 'Ledger' }, { k: 'hd', h: 'Head' }, { k: 'site', h: 'Site (ledger mapping)' }, { k: 'a', h: 'Amount', f: 'money' }, { k: 's', h: '% of sales', f: 'pct' }],
      rows: Object.keys(pl.expLedger).map(l => ({ l, hd: R.map.expenseHead[l] || '', site: R.map.ledgerSite[l] || '', a: pl.expLedger[l], s: P(pl.expLedger[l], tot) })).sort((a, b) => b.a - a.a) });
    return h;
  };

  V.sites = R => {
    const rows = R.sitePL.map(s => ({ site: s.site, contract: s.contract, material: s.material, sales: s.sales + s.commonSales, oi: s.otherInc, direct: s.directExp, ap: s.apportionedExp, stock: s.stock, profit: s.profit, margin: P(s.profit, s.sales + s.commonSales), ratio: s.ratio * 100 }));
    let h = '<p class="lead">Sites are taken from <b>' + (R.basis === 'cc' ? 'cost centres' : 'ledger / party mapping') + '</b>' + (R.ccMaintained ? ' (switch at the top to compare with the other method)' : '') + '. Common expenses are shared in the turnover ratio.</p>';
    h += grid(card('Profit by site', barH(rows.map(r => ({ label: r.site, value: r.profit })))), card('Net margin by site', barH(rows.map(r => ({ label: r.site, value: r.margin })), { fmt: 'pct', color: COLORS[2] })));
    h += table({ id: 'sitePL', title: 'Site-wise profit and loss', cols: [{ k: 'site', h: 'Site' }, { k: 'contract', h: 'Contract receipts', f: 'money' }, { k: 'material', h: 'Material sales', f: 'money' }, { k: 'sales', h: 'Total sales', f: 'money' }, { k: 'oi', h: 'Other income', f: 'money' }, { k: 'direct', h: 'Site expenses', f: 'money' }, { k: 'ap', h: 'Share of common exp.', f: 'money' }, { k: 'stock', h: 'Stock change', f: 'money' }, { k: 'profit', h: 'Profit', f: 'money' }, { k: 'margin', h: 'Margin', f: 'pct' }, { k: 'ratio', h: 'Turnover ratio', f: 'pct' }], rows });
    return h;
  };

  function partyView(R, kind) {
    const D = R[kind], T = D.T, isD = kind === 'debtors';
    const nm = isD ? 'Customer' : 'Supplier';
    let h = kpis([
      { label: 'Opening balance', value: short(T.opening) },
      { label: isD ? 'Invoices raised' : 'Bills received', value: short(T.invoices + T.otherDr) },
      { label: isD ? 'Amount received' : 'Amount paid', value: short(T.received), sub: (isD ? 'Credit notes / adjustments ' : 'Debit notes / adjustments ') + short(T.adjusted) },
      { label: 'Closing balance', value: short(T.closing), sub: T.advEnd ? 'Includes advances ' + short(-T.advEnd) : '' },
      { label: (isD ? 'Received' : 'Paid') + ' against previous-year dues', value: short(T.appliedPY), sub: 'Against current-year ' + (isD ? 'invoices ' : 'bills ') + short(T.appliedCY) },
      { label: isD ? 'Average collection period' : 'Average payment period', value: days(T.realDays), sub: (isD ? 'Debtor' : 'Creditor') + ' days ' + days(T.turnoverDays) },
      { label: 'Outstanding over ' + R.overdueDays + ' days', value: short(T.ageing.over), status: T.ageing.over > 0 ? 'bad' : 'good', sub: pct(P(T.ageing.over, T.closing)) + ' of balance' }
    ]);
    h += '<p class="note">Bills are matched by reference where Tally has bill-wise details; everything else is settled oldest-first (FIFO). Opening balances are treated as the oldest dues.</p>';
    h += grid(card((isD ? 'Debtors' : 'Creditors') + ' ageing', barH([['0-30 days', 'b30'], ['31-60 days', 'b60'], ['61-90 days', 'b90'], ['91-' + R.overdueDays + ' days', 'b180'], ['Over ' + R.overdueDays + ' days', 'over']].map(([l, k]) => ({ label: l, value: T.ageing[k], color: k === 'over' ? '#ec4647' : COLORS[0] })))),
      card((isD ? 'Sales' : 'Purchase') + ' share by party', barH(D.parties.slice(0, 10).map(p => ({ label: p.party, value: p.sharePct })), { fmt: 'pct', color: COLORS[2] })));
    h += table({ id: kind + 'Rec', title: (isD ? 'Debtors' : 'Creditors') + ' reconciliation (party-wise)', cols: [
      { k: 'party', h: nm }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'billed', h: isD ? 'Invoices' : 'Bills', f: 'money' }, { k: 'received', h: isD ? 'Received' : 'Paid', f: 'money' },
      { k: 'adjusted', h: 'Adjustments', f: 'money' }, { k: 'closing', h: 'Closing', f: 'money' }, { k: 'appliedPY', h: 'Settled: old dues', f: 'money' }, { k: 'appliedCY', h: 'Settled: this year', f: 'money' },
      { k: 'receivedPct', h: (isD ? 'Received' : 'Paid') + ' % of billed', f: 'pct' }, { k: 'realDays', h: isD ? 'Avg realisation' : 'Avg payment', f: 'days' }, { k: 'over', h: '> ' + R.overdueDays + ' days', f: 'money' }],
    rows: D.parties.map(p => ({ party: p.party, opening: p.opening, billed: p.invoices + p.otherDr, received: p.received, adjusted: p.adjusted, closing: p.closing, appliedPY: p.appliedPY, appliedCY: p.appliedCY, receivedPct: p.receivedPct, realDays: p.realDays, over: p.over })) });
    h += table({ id: kind + 'Share', title: (isD ? 'Revenue' : 'Purchase') + ' and turnover analysis (party-wise)', cols: [
      { k: 'party', h: nm }, { k: 'netSales', h: isD ? 'Sales (net of GST)' : 'Purchases (net of GST)', f: 'money' }, { k: 'sharePct', h: isD ? '% of total sales' : '% of total purchases', f: 'pct' },
      { k: 'billed', h: 'Billed incl. GST', f: 'money' }, { k: 'received', h: isD ? 'Received' : 'Paid', f: 'money' }, { k: 'receivedPct', h: (isD ? 'Received' : 'Paid') + ' % of billed', f: 'pct' }, { k: 'cy', h: 'Settled % of this year\'s billing', f: 'pct' }],
    rows: D.parties.map(p => ({ party: p.party, netSales: p.netSales, sharePct: p.sharePct, billed: p.invoices + p.otherDr, received: p.received, receivedPct: p.receivedPct, cy: p.cyCollectedPct })) });
    h += table({ id: kind + 'Site', title: 'Site-wise ' + (isD ? 'debtors' : 'creditors'), note: 'Site of each bill comes from the ' + (isD ? 'sales' : 'purchase / expense') + ' lines of that voucher.', cols: [{ k: 'site', h: 'Site' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'billed', h: isD ? 'Invoices' : 'Bills', f: 'money' }, { k: 'settled', h: isD ? 'Received / adjusted' : 'Paid / adjusted', f: 'money' }, { k: 'closing', h: 'Closing', f: 'money' }], rows: T.sites });
    h += table({ id: kind + 'Age', title: 'Ageing (party-wise)', cols: [{ k: 'party', h: nm }, { k: 'b30', h: '0-30', f: 'money' }, { k: 'b60', h: '31-60', f: 'money' }, { k: 'b90', h: '61-90', f: 'money' }, { k: 'b180', h: '91-' + R.overdueDays, f: 'money' }, { k: 'over', h: '> ' + R.overdueDays, f: 'money' }, { k: 'adv', h: 'Advance', f: 'money' }, { k: 'closing', h: 'Balance', f: 'money' }, { k: 'oldest', h: 'Oldest', f: 'days' }],
      rows: D.parties.map(p => Object.assign({ party: p.party, adv: -p.advEnd, closing: p.closing, oldest: p.oldest }, p.ageing)) });
    if (isD) {
      const sm = {}, SN = 'State not known';
      D.parties.forEach(p => { const L = st.M.ledgers[p.party] || {}; const s = E.stateName(L.state) || E.stateFromGSTIN(L.gstin) || SN; const o = sm[s] = sm[s] || { state: s, closing: 0, b30: 0, b60: 0, b90: 0, b180: 0, over: 0, parties: 0, sales: 0 }; o.closing += p.closing; ['b30', 'b60', 'b90', 'b180', 'over'].forEach(k => { o[k] += p.ageing[k]; }); o.parties++; o.sales += p.netSales; });
      const sr = Object.values(sm).sort((x, y) => y.closing - x.closing); sr.forEach(r => { r.days = r.sales ? r.closing / r.sales * (R.period.days || 365) : null; });
      h += table({ id: 'debState', title: 'State-wise debtors with ageing and collection period', note: 'State comes from the party ledger (state or GSTIN). Collection period = closing debtors of the state ÷ its sales × days in the period.', cols: [{ k: 'state', h: 'State' }, { k: 'parties', h: 'Parties', f: 'rnum', sum: false }, { k: 'sales', h: 'Sales', f: 'money' }, { k: 'closing', h: 'Debtors', f: 'money' }, { k: 'b30', h: '0-30', f: 'money' }, { k: 'b60', h: '31-60', f: 'money' }, { k: 'b90', h: '61-90', f: 'money' }, { k: 'b180', h: '91-' + R.overdueDays, f: 'money' }, { k: 'over', h: 'Over ' + R.overdueDays, f: 'money' }, { k: 'days', h: 'Collection period (days)', f: 'days', sum: false }], rows: sr });
      if (sr.length > 1) h += card('Debtors by state', barH(sr.slice(0, 10).map(r => ({ label: r.state, value: r.closing }))));
    }
    const over = []; D.parties.forEach(p => p.overItems.forEach(o => over.push({ party: p.party, bill: o.name, date: o.opening ? '' : o.date, age: o.age, amt: o.amt, orig: o.orig, site: o.site || R.unalloc })));
    h += table({ id: kind + 'Over', title: (isD ? 'Debtors' : 'Creditors') + ' outstanding more than ' + R.overdueDays + ' days', cols: [{ k: 'party', h: nm }, { k: 'bill', h: 'Bill / reference' }, { k: 'date', h: 'Bill date', f: 'date' }, { k: 'age', h: 'Age', f: 'days' }, { k: 'orig', h: 'Bill amount', f: 'money', sum: false }, { k: 'amt', h: 'Pending', f: 'money' }, { k: 'site', h: 'Site' }], rows: over.sort((a, b) => b.age - a.age) });
    return h;
  }
  V.debtors = R => partyView(R, 'debtors');
  V.creditors = R => partyView(R, 'creditors');

  function flowSummaryRows(R, accFilter) {
    const accs = Object.values(R.cf.accounts).filter(accFilter || (() => true));
    const cats = {};
    accs.forEach(a => Object.keys(a.cat).forEach(c => { cats[c] = cats[c] || { group: R.cf.cats[c], category: c, in: 0, out: 0 }; cats[c].in += a.cat[c].in || 0; cats[c].out += a.cat[c].out || 0; accs.forEach(() => { }); }));
    const order = { Operating: 0, Investing: 1, Financing: 2, Transfers: 3 };
    return Object.values(cats).map(c => Object.assign(c, { net: c.in - c.out })).sort((a, b) => (order[a.group] - order[b.group]) || (b.in + b.out - a.in - a.out));
  }
  V.cashbank = R => {
    const accs = Object.values(R.cf.accounts);
    let h = kpis([{ label: 'Opening cash & bank', value: short(R.cf.total.opening) }, { label: 'Total inflow', value: short(R.cf.total.inflow) }, { label: 'Total outflow', value: short(R.cf.total.outflow) }, { label: 'Closing cash & bank', value: short(R.cf.total.closing) },
      { label: 'Cash deposited in bank', value: short(R.rp.deposits) }, { label: 'Cash withdrawn from bank', value: short(R.rp.withdrawals) }]);
    {
      const cashA = accs.filter(a => a.cls === 'cash'), bankA = accs.filter(a => a.cls === 'bank');
      const fr = flowSummaryRows(R);
      const catOf = (list, cat, k) => sumBy(list, a => (a.cat[cat] || {})[k] || 0);
      const opC = sumBy(cashA, a => a.opening), opB = sumBy(bankA, a => a.opening), clC = sumBy(cashA, a => a.closing), clB = sumBy(bankA, a => a.closing);
      const cfRows = [{ group: '', category: 'Opening balance', cIn: opC, bIn: opB, net: opC + opB, _cls: 'b' }];
      fr.forEach(r => cfRows.push({ group: r.group, category: r.category, cIn: catOf(cashA, r.category, 'in'), cOut: catOf(cashA, r.category, 'out'), bIn: catOf(bankA, r.category, 'in'), bOut: catOf(bankA, r.category, 'out'), net: r.net }));
      const secs = {}; fr.forEach(r => { secs[r.group] = (secs[r.group] || 0) + r.net; });
      Object.keys(secs).forEach(g => cfRows.push({ group: g, category: 'Net ' + g.toLowerCase() + ' cash flow', net: secs[g], _cls: 'b' }));
      cfRows.push({ group: '', category: 'Closing balance', cIn: clC, bIn: clB, net: clC + clB, _cls: 'b' });
      h += table({ id: 'cfCB', title: 'Cash flow statement: cash-wise and bank-wise', total: false, note: 'Opening and closing rows show balances: cash under "Cash received", bank under "Bank received".',
        cols: [{ k: 'group', h: 'Section' }, { k: 'category', h: 'Head' }, { k: 'cIn', h: 'Cash received', f: 'money' }, { k: 'cOut', h: 'Cash paid', f: 'money' }, { k: 'bIn', h: 'Bank received', f: 'money' }, { k: 'bOut', h: 'Bank paid', f: 'money' }, { k: 'net', h: 'Net', f: 'money' }], rows: cfRows });
    }
    h += table({ id: 'cfAcc', title: 'Account-wise summary', cols: [{ k: 'name', h: 'Account' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'inflow', h: 'Inflow', f: 'money' }, { k: 'outflow', h: 'Outflow', f: 'money' }, { k: 'closing', h: 'Closing', f: 'money' }], rows: accs, total: true });
    const rows = flowSummaryRows(R);
    h += table({ id: 'cfSum', title: 'Cash flow summary (all accounts)', note: 'Operating = day-to-day business; Investing = fixed assets and investments; Financing = loans and capital; Transfers = deposits, withdrawals and bank-to-bank (not real income or spending).', cols: [{ k: 'group', h: 'Section' }, { k: 'category', h: 'Head' }, { k: 'in', h: 'Received', f: 'money' }, { k: 'out', h: 'Paid', f: 'money' }, { k: 'net', h: 'Net', f: 'money' }], rows });
    // matrix head x account (net)
    const mrows = rows.map(r => { const o = { group: r.group, category: r.category }; accs.forEach(a => { const c = a.cat[r.category]; o['a_' + a.name] = c ? (c.in || 0) - (c.out || 0) : 0; }); o.net = r.net; return o; });
    h += table({ id: 'cfMatrix', title: 'Head-wise flow in each account (net: + received, − paid)', cols: [{ k: 'group', h: 'Section' }, { k: 'category', h: 'Head' }].concat(accs.map(a => ({ k: 'a_' + a.name, h: a.name, f: 'money' }))).concat([{ k: 'net', h: 'Total', f: 'money' }]), rows: mrows });
    return h;
  };

  V.cash = R => {
    const cashAccs = Object.values(R.cf.accounts).filter(a => a.cls === 'cash');
    const op = sumBy(cashAccs, a => a.opening), cl = sumBy(cashAccs, a => a.closing);
    const rows = R.cash.rows;
    const rec = sumBy(rows.filter(r => r.group !== 'Transfers'), r => r.inflow), paid = sumBy(rows.filter(r => r.group !== 'Transfers'), r => r.outflow);
    let h = kpis([{ label: 'Opening cash', value: short(op) }, { label: 'Cash received', value: short(rec) }, { label: 'Withdrawn from bank', value: short(R.rp.withdrawals) }, { label: 'Cash paid', value: short(paid) }, { label: 'Deposited in bank', value: short(R.rp.deposits) }, { label: 'Closing cash', value: short(cl), status: cl < 0 ? 'bad' : '' },
      { label: 'Alerts', value: String(R.cash.flags.length), status: R.cash.flags.length ? 'bad' : 'good', sub: 'Sec 40A(3), 269ST, negative cash' }]);
    const sr = flowSummaryRows(R, a => a.cls === 'cash');
    h += grid(card('Cash spent by head', barH(sr.filter(r => r.out && r.group !== 'Transfers').map(r => ({ label: r.category.replace(/^Expense: /, ''), value: r.out })).sort((a, b) => b.value - a.value), { color: COLORS[1] })),
      card('Cash summary', '<table class="mini-t"><tr><td>Opening cash</td><td class="n">' + money(op) + '</td></tr>' + sr.map(r => '<tr><td>' + esc(r.category) + '</td><td class="n">' + money(r.net) + '</td></tr>').join('') + '<tr class="b"><td>Closing cash</td><td class="n">' + money(cl) + '</td></tr></table>'));
    const months = Array.from(new Set(rows.map(r => r.date.slice(0, 7)))).sort();
    const hm = Object.keys(R.cash.heads).map(hd => { const o = { head: hd, total: 0 }; months.forEach(m => { o['m' + m] = R.cash.heads[hd][m] || 0; o.total += o['m' + m]; }); return o; }).sort((a, b) => b.total - a.total);
    h += table({ id: 'cashHeadMonth', title: 'Cash payments: head-wise by month', cols: [{ k: 'head', h: 'Head' }].concat(months.map(m => ({ k: 'm' + m, h: mon(m), f: 'money' }))).concat([{ k: 'total', h: 'Total', f: 'money' }]), rows: hm });
    h += table({ id: 'cashFlags', title: 'Cash alerts', note: 'Sec 40A(3): cash payment over Rs 10,000 to one person in a day is disallowed. Sec 269ST: cash receipt of Rs 2 lakh or more attracts equal penalty.', cols: [{ k: 'rule', h: 'Alert' }, { k: 'date', h: 'Date', f: 'date' }, { k: 'who', h: 'Party / ledger' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'ref', h: 'Vouchers' }], rows: R.cash.flags, total: false });
    return h;
  };

  V.rp = R => {
    const rp = R.rp;
    const recs = Object.keys(rp.receipts).sort((a, b) => rp.receipts[b] - rp.receipts[a]);
    const pays = Object.keys(rp.payments).sort((a, b) => rp.payments[b] - rp.payments[a]);
    let h = kpis([{ label: 'Opening cash & bank', value: short(rp.opening) }, { label: 'Total receipts', value: short(rp.totalReceipts) }, { label: 'Total payments', value: short(rp.totalPayments) }, { label: 'Closing cash & bank', value: short(rp.closing) }]);
    const n = Math.max(recs.length, pays.length) + 1;
    const rows = [{ r: 'Opening balance (cash & bank)', ra: rp.opening, p: '', pa: null, _cls: 'b' }];
    for (let i = 0; i < n - 1; i++) rows.push({ r: recs[i] || '', ra: recs[i] ? rp.receipts[recs[i]] : null, p: pays[i] || '', pa: pays[i] ? rp.payments[pays[i]] : null });
    rows.push({ r: 'Total receipts', ra: rp.totalReceipts, p: 'Total payments', pa: rp.totalPayments, _cls: 'b' });
    rows.push({ r: '', ra: null, p: 'Closing balance (cash & bank)', pa: rp.closing, _cls: 'b' });
    rows.push({ r: 'Grand total', ra: rp.opening + rp.totalReceipts, p: 'Grand total', pa: rp.totalPayments + rp.closing, _cls: 'b' });
    h += table({ id: 'rpStmt', title: 'Receipts and payments statement', note: 'Deposits, withdrawals and bank-to-bank transfers are left out because they move money between your own accounts.', cols: [{ k: 'r', h: 'Receipts' }, { k: 'ra', h: 'Amount', f: 'money' }, { k: 'p', h: 'Payments' }, { k: 'pa', h: 'Amount', f: 'money' }], rows, total: false });
    const m = R.months.filter(x => x.in || x.out);
    h += card('Monthly receipts and payments', cols(m.map(x => x.month), [{ name: 'Receipts', values: m.map(x => x.in), color: COLORS[2] }, { name: 'Payments', values: m.map(x => x.out), color: COLORS[1] }], { catLabel: mon }));
    h += table({ id: 'rpMonth', title: 'Month-wise receipts and payments', cols: [{ k: 'm', h: 'Month' }, { k: 'in', h: 'Receipts', f: 'money' }, { k: 'out', h: 'Payments', f: 'money' }, { k: 'net', h: 'Net', f: 'money' }], rows: m.map(x => ({ m: mon(x.month), in: x.in, out: x.out, net: x.in - x.out })) });
    return h;
  };

  V.gst = R => {
    const g = R.gst;
    let h = kpis([{ label: 'Output GST (on sales)', value: short(g.totalOutput) }, { label: 'Input GST (on purchases)', value: short(g.totalInput) }, { label: 'Net GST liability', value: short(g.netLiability) },
      { label: 'Paid by ITC (credit)', value: short(g.paidCredit) }, { label: 'Paid in cash', value: short(g.paidCash) }, { label: 'Other adjustments', value: short(g.paidOther) }]);
    h += table({ id: 'gstState', title: 'State-wise GST: payable, input credit and cash paid', note: 'Output and input GST follow the state of the party. Payment by credit and by cash is shared among states in proportion to their net liability.', cols: [{ k: 'state', h: 'State' }, { k: 'output', h: 'GST on sales (output)', f: 'money' }, { k: 'input', h: 'Input tax credit available', f: 'money' }, { k: 'net', h: 'Net GST payable', f: 'money' }, { k: 'paidCredit', h: 'Paid by credit', f: 'money' }, { k: 'paidCash', h: 'Paid in cash', f: 'money' }, { k: 'balance', h: 'Balance', f: 'money' }], rows: g.stateRows });
    if (g.stateRows.length > 1) h += grid(card('GST payable by state', barH(g.stateRows.slice(0, 10).map(r => ({ label: r.state, value: r.net })))), card('How the GST was paid', donut([{ label: 'By input credit', value: Math.max(0, g.paidCredit) }, { label: 'In cash', value: Math.max(0, g.paidCash) }, { label: 'Other', value: Math.max(0, g.paidOther) }].filter(r => r.value > 0), { center: 'GST paid' })));
    h += table({ id: 'gstSite', title: 'Site-wise GST', note: 'Output GST follows the site of the sales lines; input GST the site of the purchase/expense lines. Payment by credit and by cash is shared among sites in proportion to their net liability.', cols: [{ k: 'site', h: 'Site' }, { k: 'output', h: 'Output GST', f: 'money' }, { k: 'input', h: 'Input GST', f: 'money' }, { k: 'net', h: 'Net liability', f: 'money' }, { k: 'paidCredit', h: 'Paid by credit', f: 'money' }, { k: 'paidCash', h: 'Paid in cash', f: 'money' }], rows: g.siteRows });
    h += table({ id: 'gstType', title: 'Tax-wise summary', cols: [{ k: 't', h: 'Tax' }, { k: 'output', h: 'Output', f: 'money' }, { k: 'input', h: 'Input', f: 'money' }, { k: 'net', h: 'Net', f: 'money' }, { k: 'credit', h: 'Paid by credit', f: 'money' }, { k: 'cash', h: 'Paid in cash', f: 'money' }],
      rows: Object.keys(g.types).map(t => { const x = g.types[t]; return { t, output: x.output || 0, input: x.input || 0, net: (x.output || 0) - (x.input || 0), credit: x.credit || 0, cash: x.cash || 0 }; }) });
    const ms = Object.keys(g.months).sort();
    h += table({ id: 'gstMonth', title: 'Month-wise GST', cols: [{ k: 'm', h: 'Month' }, { k: 'output', h: 'Output', f: 'money' }, { k: 'input', h: 'Input', f: 'money' }, { k: 'net', h: 'Net', f: 'money' }, { k: 'credit', h: 'Paid by credit', f: 'money' }, { k: 'cash', h: 'Paid in cash', f: 'money' }],
      rows: ms.map(m => { const x = g.months[m]; return { m: mon(m), output: x.output || 0, input: x.input || 0, net: (x.output || 0) - (x.input || 0), credit: x.credit || 0, cash: x.cash || 0 }; }) });
    h += table({ id: 'gstPay', title: 'GST set-off and payment entries', cols: [{ k: 'date', h: 'Date', f: 'date' }, { k: 'type', h: 'Voucher' }, { k: 'no', h: 'No.' }, { k: 'ledger', h: 'Ledger' }, { k: 'how', h: 'Paid by' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'narr', h: 'Narration' }], rows: g.rows });
    h += table({ id: 'gstBal', title: 'GST ledger balances (Dr + / Cr −)', cols: [{ k: 'ledger', h: 'Ledger' }, { k: 'side', h: 'Type' }, { k: 'opening', h: 'Opening', f: 'money' }, { k: 'closing', h: 'Closing', f: 'money' }], rows: g.balances });
    return h;
  };

  V.ratios = R => {
    const f = r => r.unit === '%' ? pct(r.value) : days(r.value);
    let h = table({ id: 'ratios', title: 'Key ratios', cols: [{ k: 'group', h: 'Area' }, { k: 'name', h: 'Ratio' }, { k: 'v', h: 'Value' }, { k: 'note', h: 'Meaning' }], rows: R.ratios.map(r => ({ group: r.group, name: r.name, v: f(r), note: r.note || '' })), total: false });
    h += card('Expense heads as % of sales', barH(R.ratios.filter(r => r.group === 'Expense to sales' || r.name === 'Purchase to sales').map(r => ({ label: r.name, value: r.value })), { fmt: 'pct', color: COLORS[1], max: 16 }));
    h += table({ id: 'siteRatios', title: 'Site-wise ratios', cols: [{ k: 'site', h: 'Site' }, { k: 'salesShare', h: 'Share of total sales', f: 'pct' }, { k: 'purchase', h: 'Purchase to sales', f: 'pct' }, { k: 'exp', h: 'Expenses to sales', f: 'pct' }, { k: 'margin', h: 'Net margin', f: 'pct' }], rows: R.siteRatios, total: false });
    return h;
  };

  V.advice = R => card('Suggestions for management', '<p class="note">Generated from the figures for ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + '. Use them as pointers for review, not as final conclusions.</p>' + sugList(R.suggestions));

  V.settings = R => {
    const M = st.M, s = st.settings, map = R.map;
    const ledgersOf = cls => M.ledgerList.filter(n => M.ledgers[n].cls === cls || (Array.isArray(cls) && cls.indexOf(M.ledgers[n].cls) >= 0));
    const sites = Array.from(new Set(Object.values(map.ledgerSite).concat(Object.values(map.partySite)).concat(M.costCentres))).sort();
    let h = '<datalist id="siteList">' + sites.map(x => '<option value="' + esc(x) + '">').join('') + '</datalist>';
    h += card('Linked Tally companies', companiesTable() + '<p><button class="btn" id="addComp">+ Link another company</button></p><p class="note">Reports change only when you click <b>Refresh from Tally</b>. To change the <b>Tally path, port or computer</b>, click <b>+ Link another company</b>: the <i>Tally connection</i> box is at the bottom of that screen.</p>');
    h += card('General', '<div class="form"><label>Overdue limit (days) <input id="s_over" type="number" min="30" value="' + esc(s.overdueDays || 180) + '"></label>' +
      '<label>Financial year starts in month <input id="s_fy" type="number" min="1" max="12" value="' + esc(s.fyStartMonth || 4) + '"></label>' +
      '<label><input id="s_ap" type="checkbox" ' + (s.apportion !== false ? 'checked' : '') + '> Share common expenses among sites in turnover ratio</label>' + '</div>' +
      '<p class="note">Cost centres in Tally: <b>' + (M.ccMaintained ? 'used (' + M.costCentres.length + ')' : 'not used') + '</b>. ' + (M.ccMaintained ? 'Reports can be switched between cost-centre and ledger-wise sites at the top.' : 'Sites come only from the ledger and party mapping below.') + ' Values suggested automatically are shown; change any and click Save.</p>');
    const selRow = (n, opts, val, kind) => '<select data-map="' + kind + '" data-l="' + esc(n) + '">' + opts.map(o => '<option' + (o === val ? ' selected' : '') + '>' + esc(o) + '</option>').join('') + '</select>';
    const siteIn = (n, val, kind) => '<input list="siteList" data-map="' + kind + '" data-l="' + esc(n) + '" value="' + esc(val || '') + '" placeholder="(none)">';
    const rows = (list, fn) => list.length ? '<div class="tw"><table class="set">' + list.map(fn).join('') + '</table></div>' : '<p class="empty">None.</p>';
    {
      const ov = s.classOverride || {};
      const cand = M.ledgerList.filter(n => { const L = M.ledgers[n]; return ['other', 'otherliab', 'otherasset', 'provision', 'advance'].indexOf(L.clsAuto || L.cls) >= 0 || (L.clsAuto === 'sales' && L.auto); }).slice(0, 250);
      const row = n => '<tr><td>' + esc(n) + '</td><td class="note">' + esc(M.ledgers[n].parent) + (M.ledgers[n].auto ? ' · found automatically (' + esc(M.ledgers[n].auto) + ')' : '') + '</td><td><select data-map="classOverride" data-l="' + esc(n) + '"><option value="">Automatic</option><option value="sales"' + (ov[n] === 'sales' ? ' selected' : '') + '>Count as sales</option><option value="notsales"' + (ov[n] === 'notsales' ? ' selected' : '') + '>Not sales</option></select></td></tr>';
      h += card('Is any sales missing? Tell the software which ledgers are sales', '<p class="note">If total sales look too low, your sales may be booked under a group such as Contract Receipts that Tally does not treat as Sales Accounts. Choose <b>Count as sales</b> for those ledgers and save.</p>' + rows(cand, row));
    }
    h += card('Sales ledgers: type and site', rows(ledgersOf('sales'), n => '<tr><td>' + esc(n) + '</td><td>' + selRow(n, E.SALES_TYPES, map.salesType[n], 'salesType') + '</td><td>' + siteIn(n, map.ledgerSite[n], 'ledgerSite') + '</td></tr>'));
    h += card('Expense and purchase ledgers: head and site', rows(ledgersOf(['purchase', 'dexp', 'iexp']), n => '<tr><td>' + esc(n) + '</td><td>' + selRow(n, E.HEADS, map.expenseHead[n], 'expenseHead') + '</td><td>' + siteIn(n, map.ledgerSite[n], 'ledgerSite') + '</td></tr>'));
    h += card('Income ledgers: site', rows(ledgersOf(['dinc', 'iinc']), n => '<tr><td>' + esc(n) + '</td><td>' + siteIn(n, map.ledgerSite[n], 'ledgerSite') + '</td></tr>'));
    h += card('Customers and suppliers: default site', '<p class="note">Used when a voucher\'s own ledgers do not show a site (for example a purchase from a supplier who only supplies one site).</p>' + rows(ledgersOf(['debtor', 'creditor']), n => '<tr><td>' + esc(n) + '</td><td>' + (M.ledgers[n].cls === 'debtor' ? 'Customer' : 'Supplier') + '</td><td>' + siteIn(n, map.partySite[n], 'partySite') + '</td></tr>'));
    const stList = '<datalist id="stateList">' + E.STATES.map(x => '<option value="' + esc(x[1]) + '">').join('') + '</datalist>';
    const siteNames = Array.from(new Set(R.sitePL.map(x => x.site).concat(M.costCentres))).filter(x => x && x !== R.unalloc).sort();
    h += card('Sites: state (for state-wise reports)', stList + '<p class="note">The state of each sale or expense is taken from: the ledger name (for example "Sales Rajasthan"), then the state you give a site here, then the state or GSTIN of the customer / supplier in the voucher. Anything still without a state is shared among states in the ratio of their sales.</p>' +
      rows(siteNames, n => '<tr><td>' + esc(n) + '</td><td><input list="stateList" data-map="siteState" data-l="' + esc(n) + '" value="' + esc((s.siteState || {})[n] || '') + '" placeholder="(from ledger / party)"></td></tr>'));
    h += '<div class="savebar"><button id="saveSet" class="primary">Save settings and recalculate</button> <button id="resetSet">Reset to automatic</button></div>';
    return h;
  };

  V.ledgers = R => {
    let h = '<p class="note">Every income and expense ledger account with the amount under each cost centre / site, for the period ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + '.</p>';
    h += ledgerTable(R, ['Sales'], 'ldS', 'Sales ledgers') + ledgerTable(R, ['Purchase'], 'ldP', 'Purchase ledgers') + ledgerTable(R, ['Expense'], 'ldE', 'Expense ledgers') + ledgerTable(R, ['Other income'], 'ldI', 'Other income ledgers');
    return h || '<p class="empty">No entries.</p>';
  };
  // ---------------------------------------------------------- compare periods (and consolidated)
  const iso = d => d.toISOString().slice(0, 10);
  const mkD = (y, m, d) => new Date(Date.UTC(y, m, d));
  function presetList() {
    const R = st.R, ref = (R.asOn && R.asOn < R.period.to) ? R.asOn : R.period.to, D = new Date(ref + 'T00:00:00Z');
    const y = D.getUTCFullYear(), m = D.getUTCMonth(), fm = (+(st.settings.fyStartMonth || 4)) - 1;
    const mon = (yy, mm, clip) => { const a = mkD(yy, mm, 1), b = mkD(yy, mm + 1, 0), e = clip && iso(b) > ref ? ref : iso(b); return { from: iso(a), to: e }; };
    const nm = n => { const d = mkD(y, m - n, 1); return { y: d.getUTCFullYear(), m: d.getUTCMonth() }; };
    const fyY = m >= fm ? y : y - 1, qStartOff = ((m - fm) % 12 + 12) % 12, qOff = qStartOff - qStartOff % 3;
    const q = n => { const s = mkD(y, m - qOff - 3 * n, 1), e = mkD(y, m - qOff - 3 * n + 3, 0); return { from: iso(s), to: iso(e) > ref ? ref : iso(e) }; };
    const L = (a, t) => Object.assign({ label: a }, t);
    return [
      ['This month (to ' + dmy(ref) + ')', () => L('This month', mon(y, m, true))],
      ['Last month', () => { const x = nm(1); return L('Last month', mon(x.y, x.m)); }],
      ['2 months ago', () => { const x = nm(2); return L('2 months ago', mon(x.y, x.m)); }],
      ['Same month last year', () => L('Same month last year', mon(y - 1, m))],
      ['This quarter', () => L('This quarter', q(0))],
      ['Last quarter', () => L('Last quarter', q(1))],
      ['This financial year (to date)', () => L('This FY to date', { from: iso(mkD(fyY, fm, 1)), to: ref })],
      ['Last financial year', () => L('Last FY', { from: iso(mkD(fyY - 1, fm, 1)), to: iso(mkD(fyY, fm, 0)) })],
      ['Same period last year', () => L('Same period last year', { from: iso(mkD(fyY - 1, fm, 1)), to: iso(mkD(y - 1, m, D.getUTCDate())) })]
    ];
  }

  function shiftYear(ds) {
    const D = new Date(ds + 'T00:00:00Z'), y = D.getUTCFullYear() - 1, m = D.getUTCMonth(), eom = mkD(D.getUTCFullYear(), m + 1, 0).getUTCDate() === D.getUTCDate();
    const last = mkD(y, m + 1, 0).getUTCDate();
    return iso(mkD(y, m, eom ? last : Math.min(D.getUTCDate(), last)));
  }
  // build N consecutive months / quarters / half-years / years (financial-year aligned), the newest one ending at the report date
  function buildPeriods(unit, n) {
    const R = st.R, ref = (R.asOn && R.asOn < R.period.to) ? R.asOn : R.period.to, D = new Date(ref + 'T00:00:00Z');
    const y = D.getUTCFullYear(), m = D.getUTCMonth(), fm = (+(st.settings.fyStartMonth || 4)) - 1;
    const k = ((m - fm) % 12 + 12) % 12, back = k % unit, out = [];
    const fyLabel = (d) => { const yy = d.getUTCMonth() >= fm ? d.getUTCFullYear() : d.getUTCFullYear() - 1; return fm === 0 ? String(yy) : yy + '-' + String(yy + 1).slice(2); };
    for (let i = n - 1; i >= 0; i--) {
      const s = mkD(y, m - back - unit * i, 1), e = mkD(y, m - back - unit * i + unit, 0);
      const to = iso(e) > ref ? ref : iso(e), kk = ((s.getUTCMonth() - fm) % 12 + 12) % 12;
      let label;
      if (unit === 1) label = s.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' }) + ' ' + s.getUTCFullYear();
      else if (unit === 3) label = 'Q' + (Math.floor(kk / 3) + 1) + ' FY ' + fyLabel(s);
      else if (unit === 6) label = (kk < 6 ? 'H1' : 'H2') + ' FY ' + fyLabel(s);
      else label = 'FY ' + fyLabel(s);
      if (to < iso(e)) label += ' (to date)';
      out.push({ label, from: iso(s), to });
    }
    return out;
  }

  // ---------- previous-year data (another linked company or imported figures)
  const IMPKEYS = [['sales', 'Sales (net of GST)'], ['purchases', 'Material purchased'], ['consumed', 'Material used'], ['otherExp', 'Other expenses'], ['otherInc', 'Other income'], ['profit', 'Net profit'], ['dep', 'Depreciation'], ['interest', 'Interest paid to banks'], ['charges', 'Bank charges'],
    ['stock', 'Closing stock'], ['debtors', 'Sundry debtors'], ['creditors', 'Sundry creditors'], ['cashbank', 'Cash and bank balance'], ['fa', 'Fixed assets (net)'], ['otherCA', 'Other current assets (loans, advances, GST credit)'], ['networth', 'Net worth (capital + reserves + profit)'],
    ['termLoan', 'Term loans'], ['unsecured', 'Unsecured loans'], ['bankBor', 'Bank borrowings (CC / OD)'], ['otherCL', 'Other current liabilities']];
  const IMPRE = [['unsecured', /unsecured|director.*loan|loan.*director/i], ['charges', /bank\s*(charge|comm)/i], ['interest', /interest/i], ['dep', /depreciation/i], ['bankBor', /overdraft|cash\s*credit|bank\s*od|\bcc\b|bank\s*borrowing|working\s*capital\s*loan/i], ['termLoan', /term\s*loan|secured\s*loan|loans?\s*\(liab/i],
    ['consumed', /material.*(used|consumed)|cost\s*of\s*(goods|material)/i], ['purchases', /purchase/i], ['otherInc', /other\s*income|indirect\s*income/i], ['otherExp', /other\s*expense|indirect\s*expense/i], ['profit', /net\s*profit|profit\s*(for|after)|^profit|nett\s*profit/i], ['sales', /^(total\s*|net\s*)?sales|sales\s*accounts|turnover|revenue\s*from/i],
    ['stock', /closing\s*stock|stock.?in.?hand|inventor/i], ['debtors', /debtor|receivable/i], ['creditors', /creditor|payable/i], ['cashbank', /cash.*bank|bank.*cash|cash.?in.?hand|bank\s*accounts/i], ['fa', /fixed\s*asset/i], ['networth', /net\s*worth|capital\s*account|capital\s*and\s*reserve|reserves/i], ['otherCL', /current\s*liabilit|duties|provision/i], ['otherCA', /loans?\s*&?\s*advances|deposits|current\s*assets/i]];
  const impKey = () => 'imp:' + ((cur() || {}).id || '');
  const prevKey = () => 'prevco:' + ((cur() || {}).id || '');
  function getImp() { try { return JSON.parse(localStorage.getItem(impKey()) || 'null'); } catch (e) { return null; } }
  function setImp(v) { try { if (v) localStorage.setItem(impKey(), JSON.stringify(v)); else localStorage.removeItem(impKey()); } catch (e) { } }
  async function ensurePrev() {
    let id = ''; try { id = localStorage.getItem(prevKey()) || ''; } catch (e) { }
    if (!id || (cur() && id === cur().id)) { st.PM = null; st.PMid = ''; return; }
    if (st.PMid === id && st.PM) return;
    const t = {};
    await Promise.all(TABLES.map(async n => { try { t[n] = E.parseCSV(await getText('data2/' + encodeURIComponent(id) + '/' + n + '.csv')); } catch (e) { t[n] = []; } }));
    if (!t.Ledgers || !t.Ledgers.length) { st.PM = null; st.PMid = ''; return; }
    st.PM = E.buildModel(t); st.PMid = id;
  }
  function parseNum(x) { if (x == null) return null; let s = String(x).trim(); if (!s || /[A-Za-z]{3,}/.test(s.replace(/\b(Dr|Cr)\b/i, ''))) return null; const neg = /^\(.*\)$/.test(s) || /-/.test(s.charAt(0)) || /\bCr\b/i.test(s) && false; s = s.replace(/\b(Dr|Cr)\b\.?/i, '').replace(/[(),₹\s-]/g, '').replace(/,/g, ''); if (!/^\d+(\.\d+)?$/.test(s)) return null; return neg ? -parseFloat(s) : parseFloat(s); }
  function scanImport(rows) {
    const got = {}, src = {};
    IMPKEYS.forEach(([k, l]) => { got[k] = null; });
    const exact = {}; IMPKEYS.forEach(([k, l]) => { exact[l.toLowerCase()] = k; });
    rows.forEach(r => {
      for (let i = 0; i < r.length; i++) {
        const c = String(r[i] || '').trim(); if (!c || parseNum(c) != null) continue;
        let key = exact[c.toLowerCase()];
        if (!key) { const hit = IMPRE.find(x => x[1].test(c)); key = hit && hit[0]; }
        if (!key || got[key] != null) continue;
        for (let j = i + 1; j < r.length; j++) { const v = parseNum(r[j]); if (v != null) { got[key] = v; src[key] = c; break; } }
        break;
      }
    });
    return { got, src };
  }
  function prevCard() {
    const cs = (st.S && st.S.companies || []).filter(c => cur() && c.id !== cur().id && c.hasData);
    let id = ''; try { id = localStorage.getItem(prevKey()) || ''; } catch (e) { }
    const imp = getImp(), P = st.impDraft;
    let h = '<div class="card"><h3>Compare with an earlier year</h3><p class="note">This dashboard holds the Tally data of one year. To compare with an earlier year, choose one of the two ways below.</p>';
    h += '<h4>1. Link the earlier year\'s Tally data (the dashboard then reads it by itself)</h4>';
    h += '<p>' + (cs.length ? 'Use the data of <select id="pvSel"><option value="">(none)</option>' + cs.map(c => '<option value="' + esc(c.id) + '"' + (c.id === id ? ' selected' : '') + '>' + esc(c.name) + '</option>').join('') + '</select> <button class="btn" id="pvUse">Use it for comparison</button>' : 'No other company is linked yet.') + '</p>';
    h += '<p>Add the earlier year from a folder of its Tally CSV files: <input id="pvPath" size="52" placeholder="C:\\Data\\Previous year\\TallyData"> <button class="btn" id="pvAdd">Add folder</button> <span id="pvMsg" class="note"></span></p>';
    h += '<p class="note">To read it straight from TallyPrime instead: open the earlier year\'s company in Tally, use <b>Add a company</b> in Setup, then choose it here. ' + (st.PM ? 'Now using <b>' + esc(st.PM.company) + '</b> (data ' + dmy(st.PM.extractFrom) + ' to ' + dmy(st.PM.maxDate) + ').' : '') + '</p>';
    h += '<h4>2. Import the earlier year\'s figures from Excel or CSV</h4>';
    h += '<p><input type="file" id="impFile" accept=".xlsx,.xlsm,.csv,.xls,.pdf"> <button class="btn ghost" id="impTpl">Download the Excel form to fill</button></p>';
    h += '<p class="note">Use the form, or a Trial Balance, Profit &amp; Loss or Balance Sheet exported from Tally to Excel (TallyPrime: Alt+E, Excel). The program finds the lines it knows and shows them for you to check. A PDF cannot be read without an internet service, so export the same report to Excel instead.</p>';
    if (P) {
      h += '<div class="tw"><table class="plain"><thead><tr><th>Item</th><th class="n">Amount (₹)</th><th>Found in file as</th></tr></thead><tbody>' + IMPKEYS.map(([k, l]) => '<tr><td>' + esc(l) + '</td><td class="n"><input type="number" step="any" data-imp="' + k + '" value="' + (P.got[k] == null ? '' : P.got[k]) + '" style="width:140px"></td><td>' + esc(P.src[k] || '') + '</td></tr>').join('') + '</tbody></table></div>' +
        '<p><label>Name of the period <input id="impLbl" value="' + esc(P.label || '') + '" size="22"></label> <label>Days in the period <input id="impDays" type="number" value="' + (P.days || 365) + '" style="width:70px"></label> <button class="btn primary" id="impSave">Save as previous period</button> <button class="btn ghost" id="impCancel">Cancel</button></p>';
    }
    if (imp) h += '<p class="okc">Saved previous period: <b>' + esc(imp.label || 'Previous period') + '</b>. It appears in the comparison below and in the bank ratios. <button class="btn mini2 ghost" id="impDel">Remove it</button></p>';
    return h + '</div>';
  }
  function impTable(res) {
    const imp = getImp(); if (!imp || !res.length) return '';
    const last = res.filter(r => !r.consol).slice(-1)[0]; if (!last) return '';
    const g = { sales: R => R.pl.totalSales, purchases: R => R.pl.byClass.purchase || 0, consumed: R => R.material.consumed, otherExp: R => R.pl.totalExp - (R.pl.byClass.purchase || 0), otherInc: R => R.pl.totalOtherInc, profit: R => R.pl.profit, dep: R => R.pl.exp['Depreciation'] || 0, interest: R => R.bankCharges.interest, charges: R => R.bankCharges.charges, stock: R => R.pl.closingStock, debtors: R => R.debtors.T.closing, creditors: R => R.creditors.T.closing, cashbank: R => R.cf.total.closing };
    const rows = IMPKEYS.filter(([k]) => g[k] && imp.figs[k] != null && imp.figs[k] !== '').map(([k, l]) => { const c = g[k](last.R) || 0, p = +imp.figs[k]; return { label: l, cur: c, prev: p, chg: c - p, chgp: p ? (c - p) / Math.abs(p) * 100 : null }; });
    return table({ id: 'cmpImp', title: 'Against the imported previous period: ' + (imp.label || ''), total: false, cols: [{ k: 'label', h: 'Particulars' }, { k: 'cur', h: last.label + '\n' + dmy(last.from) + ' - ' + dmy(last.to), f: 'money' }, { k: 'prev', h: (imp.label || 'Previous period') + ' (imported)', f: 'money' }, { k: 'chg', h: 'Change', f: 'money' }, { k: 'chgp', h: 'Change %', f: 'pct', sum: false }], rows });
  }
  function cmpRun() {
    const s = st.settings, C = st.cmp;
    const base = { fyStartMonth: +(s.fyStartMonth || 4), overdueDays: +(s.overdueDays || 180), basis: s.basis || 'auto', apportion: s.apportion !== false, ledgerSite: s.ledgerSite, partySite: s.partySite, salesType: s.salesType, expenseHead: s.expenseHead, siteState: s.siteState, classOverride: s.classOverride };
    const per = C.periods.filter(p => p.from && p.to && p.from <= p.to);
    const res = per.map(p => ({ label: p.label || (dmy(p.from) + ' to ' + dmy(p.to)), from: p.from, to: p.to, R: E.analyse(st.M, Object.assign({}, base, { from: p.from, to: p.to })) }));
    C.lyMissing = false;
    const lyM = st.PM || st.M;
    if (C.yoy) res.forEach(r => { const f = shiftYear(r.from), t = shiftYear(r.to); if (f < (lyM.extractFrom || '0000') || f > (lyM.maxDate || '9999')) C.lyMissing = true; r.ly = { from: f, to: t, R: E.analyse(lyM, Object.assign({}, base, { from: f, to: t })) }; });
    if (C.consol && res.length > 1) {
      const from = per.map(p => p.from).sort()[0], to = per.map(p => p.to).sort().slice(-1)[0];
      res.push({ label: 'Consolidated', from, to, R: E.analyse(st.M, Object.assign({}, base, { from, to })), consol: true });
    }
    C.res = res;
  }
  function cmpHTML() {
    const C = st.cmp, res = C.res || [];
    let h = '<p class="plain">Compare any months, quarters or years side by side, and see the <b>consolidated</b> total of all of them. Pick a ready period or type your own dates, then press <b>Compare</b>.</p>';
    h += '<div class="card"><h3>Quick compare</h3><p>Compare <select id="qn">' + [2, 3, 4, 5, 6].map(x => '<option' + (x === (C.qn || 3) ? ' selected' : '') + '>' + x + '</option>').join('') + '</select> ' +
      '<select id="qu">' + [[1, 'months (monthly)'], [3, 'quarters (quarterly)'], [6, 'half-years (half-yearly)'], [12, 'financial years (yearly)']].map(x => '<option value="' + x[0] + '"' + (x[0] === (C.qu || 1) ? ' selected' : '') + '>' + x[1] + '</option>').join('') + '</select> ending with the latest period ' +
      '<label class="note"><input type="checkbox" id="qy"' + (C.yoy ? ' checked' : '') + '> Also compare each with the same period of the last financial year</label> <button class="btn primary" id="qgo">Compare now</button></p></div>';
    h += prevCard();
    const pl = presetList();
    h += '<div class="card"><div class="cmpform">' + C.periods.map((p, i) => '<div class="cmprow"><input data-cl="' + i + '" value="' + esc(p.label) + '" size="22" placeholder="Name"> <input type="date" data-cf="' + i + '" value="' + p.from + '"> to <input type="date" data-ct="' + i + '" value="' + p.to + '"> <button class="btn ghost" data-crm="' + i + '">Remove</button></div>').join('') + '</div>' +
      '<p><select id="cpre">' + pl.map((x, i) => '<option value="' + i + '">' + esc(x[0]) + '</option>').join('') + '</select> <button class="btn" id="cadd">+ Add this period</button> ' +
      '<label class="note"><input type="checkbox" id="ccons"' + (C.consol ? ' checked' : '') + '> Also show consolidated (all periods together)</label> <button class="btn primary" id="crun">Compare</button></p></div>';
    if (!res.length) return h + '<p class="note">' + (C.busy ? 'Calculating…' : 'Add at least one period and press Compare.') + '</p>';
    const cols = res.map((r, i) => ({ k: 'p' + i, h: r.label + '\n' + dmy(r.from) + ' - ' + dmy(r.to), f: 'money' }));
    const plain = res.filter(r => !r.consol), n = plain.length;
    const chg = n >= 2 ? [{ k: 'chg', h: 'Change: ' + plain[n - 1].label + ' vs ' + plain[n - 2].label, f: 'money' }, { k: 'chgp', h: 'Change %', f: 'pct', sum: false }] : [];
    const withChg = (row, vals) => { vals.forEach((v, i) => { row['p' + i] = v; }); if (n >= 2) { const a = vals[n - 1], b = vals[n - 2]; row.chg = a - b; row.chgp = b ? (a - b) / Math.abs(b) * 100 : null; } return row; };
    const M = (label, fn, cls) => withChg({ label, _cls: cls || '' }, res.map(r => fn(r.R) || 0));
    const rows = [
      M('Total sales', R => R.pl.totalSales, 'b'), M('   Contract receipts', R => R.pl.salesType['Contract Receipts']), M('   Material sales', R => R.pl.salesType['Material Sales']),
      M('Material purchased', R => R.pl.byClass.purchase), M('Material used (consumed)', R => R.material.consumed),
      M('Other expenses', R => R.pl.totalExp - (R.pl.byClass.purchase || 0)), M('Other income', R => R.pl.totalOtherInc), M('Profit / (loss)', R => R.pl.profit, 'b'),
      M('Money received (cash + bank)', R => R.cf.total.inflow), M('Money paid (cash + bank)', R => R.cf.total.outflow), M('Cash + bank balance at end', R => R.cf.total.closing, 'b'),
      M('Debtors outstanding at end', R => R.debtors.T.closing), M('   of which overdue', R => R.debtors.T.ageing.over), M('Creditors outstanding at end', R => R.creditors.T.closing), M('   of which overdue', R => R.creditors.T.ageing.over),
      M('Interest paid to banks', R => R.bankCharges.interest), M('Bank charges', R => R.bankCharges.charges), M('GST collected on sales', R => R.gst.totalOutput), M('GST credit on purchases', R => R.gst.totalInput), M('GST payable (net)', R => R.gst.netLiability)
    ];
    h += impTable(res);
    h += table({ id: 'cmpMain', title: 'Period comparison: key figures', total: false, cols: [{ k: 'label', h: 'Particulars' }].concat(cols, chg), rows });
    if (C.yoy) {
      if (C.lyMissing) h += '<p class="note badc">The data used for last year ' + (st.PM ? '(' + esc(st.PM.company) + ')' : '') + ' does not cover every period shown, so some last-year figures are incomplete. Link the previous-year data or import its figures below.</p>';
      const ys = res.filter(r => r.ly);
      const defs = [['Total sales', R => R.pl.totalSales, 'b'], ['Material purchased', R => R.pl.byClass.purchase], ['Material used (consumed)', R => R.material.consumed], ['Other expenses', R => R.pl.totalExp - (R.pl.byClass.purchase || 0)], ['Profit / (loss)', R => R.pl.profit, 'b'], ['Money received', R => R.cf.total.inflow], ['Money paid', R => R.cf.total.outflow], ['Cash + bank balance at end', R => R.cf.total.closing], ['Debtors at end', R => R.debtors.T.closing], ['Creditors at end', R => R.creditors.T.closing], ['Interest paid to banks', R => R.bankCharges.interest]];
      const yc = [{ k: 'label', h: 'Particulars' }];
      ys.forEach((r, i) => { yc.push({ k: 'c' + i, h: r.label + '\n' + dmy(r.from) + ' - ' + dmy(r.to), f: 'money' }, { k: 'l' + i, h: 'Last year\n' + dmy(r.ly.from) + ' - ' + dmy(r.ly.to), f: 'money' }, { k: 'g' + i, h: 'Growth %', f: 'pct', sum: false }); });
      const yr = defs.map(d => { const o = { label: d[0], _cls: d[2] || '' }; ys.forEach((r, i) => { const c = d[1](r.R) || 0, l = d[1](r.ly.R) || 0; o['c' + i] = c; o['l' + i] = l; o['g' + i] = l ? (c - l) / Math.abs(l) * 100 : null; }); return o; });
      h += table({ id: 'cmpYoy', title: 'Against the same period of the last financial year', total: false, cols: yc, rows: yr });
      h += card('Sales and profit: this year and last year', yoyChart(ys.map(r => r.label), [{ name: 'Sales', values: ys.map(r => r.R.pl.totalSales), color: COLORS[2] }, { name: 'Sales last year', values: ys.map(r => r.ly.R.pl.totalSales), color: '#9aa7b4' }, { name: 'Profit', values: ys.map(r => r.R.pl.profit), color: COLORS[0] }, { name: 'Profit last year', values: ys.map(r => r.ly.R.pl.profit), color: '#b7c9ad' }], { catLabel: x => x }));
    }
    const pc = (a, b) => b ? a / b * 100 : null;
    const pr = [['Material purchased as % of sales', R => pc(R.pl.byClass.purchase || 0, R.pl.totalSales)], ['Material used as % of sales', R => R.material.pctSales], ['Other expenses as % of sales', R => pc(R.pl.totalExp - (R.pl.byClass.purchase || 0), R.pl.totalSales)], ['Profit as % of sales', R => pc(R.pl.profit, R.pl.totalSales)], ['Interest as % of sales', R => pc(R.bankCharges.interest, R.pl.totalSales)]];
    h += table({ id: 'cmpPct', title: 'Percentages of sales', total: false, cols: [{ k: 'label', h: 'Particulars' }].concat(res.map((r, i) => ({ k: 'p' + i, h: r.label, f: 'pct', sum: false }))), rows: pr.map(([l, f]) => { const o = { label: l }; res.forEach((r, i) => { o['p' + i] = f(r.R); }); return o; }) });
    h += card('Sales, expenses and profit by period', cols_chart(res));
    // state-wise
    const keyed = (title, id, getter, extraNote) => {
      const keys = []; res.forEach(r => (getter(r.R) || []).forEach(x => { if (keys.indexOf(x.k) < 0) keys.push(x.k); }));
      const rr = keys.map(k => { const vals = res.map(r => { const x = (getter(r.R) || []).find(y => y.k === k); return x ? x.v : 0; }); return withChg({ label: k }, vals); });
      return table({ id, title, note: extraNote, cols: [{ k: 'label', h: 'Name' }].concat(cols, chg), rows: rr, sortK: 'p' + (res.length - 1), sortD: -1 });
    };
    h += keyed('State-wise sales by period', 'cmpSt', R => R.states.rows.map(r => ({ k: r.state, v: r.sales })));
    h += keyed('State-wise profit by period', 'cmpStP', R => R.states.rows.map(r => ({ k: r.state, v: r.profit })));
    h += keyed('Expense heads by period (without material)', 'cmpEx', R => R.expMode.filter(e => e.head !== 'Purchase / Material').map(e => ({ k: e.head, v: e.amt })));
    h += keyed('Site / cost-centre sales by period', 'cmpSite', R => R.sitePL.map(r => ({ k: r.site === R.unalloc ? 'Not linked to a site' : r.site, v: r.sales + r.commonSales })));
    h += keyed('Site / cost-centre profit by period', 'cmpSiteP', R => R.sitePL.map(r => ({ k: r.site === R.unalloc ? 'Not linked to a site' : r.site, v: r.profit })));
    h += keyed('Bank interest by bank', 'cmpBank', R => R.bankInt.map(b => ({ k: b.account, v: b.interest })));
    h += keyed('GST by state: net payable', 'cmpGst', R => R.gst.stateRows.map(r => ({ k: r.state, v: r.net })));
    h += keyed('Ledger-wise sales, purchases and expenses', 'cmpLed', R => R.ledgerWise.map(r => ({ k: r.kind + ': ' + r.ledger, v: r.total })));
    return h;
  }
  function yoyChart(labels, series, opts) { return cols(labels, series, opts); }
  function cols_chart(res) {
    return cols(res.map(r => r.label), [{ name: 'Sales', values: res.map(r => r.R.pl.totalSales), color: COLORS[2] }, { name: 'Expenses (with material)', values: res.map(r => r.R.pl.totalExp), color: COLORS[1] }, { name: 'Profit', values: res.map(r => r.R.pl.profit), color: COLORS[0] }], { catLabel: x => x });
  }
  V.compare = R => {
    if (!st.cmp) { st.cmp = { periods: [], consol: true, res: null }; const p = presetList(); [1, 0].forEach(i => st.cmp.periods.push(p[i][1]())); }
    if (!st.cmp.res && !st.cmp.busy) { st.cmp.busy = true; setTimeout(async () => { try { await ensurePrev(); cmpRun(); } catch (e) { st.cmp.err = e.message; } st.cmp.busy = false; if (st.tab === 'compare') render(); }, 30); }
    return cmpHTML();
  };

  // ------------------------------------------------------------ MSOD / drawing power
  function msodState() {
    if (!st.msod) { try { st.msod = JSON.parse(localStorage.getItem('msod:' + st.M.company) || 'null'); } catch (e) { st.msod = null; } }
    if (!st.msod) st.msod = { date: '', stockMargin: 25, debtorMargin: 40, debtorDays: 90, deductAdvance: true, stockMode: '', limit: '', limits: {}, fac: {}, over: {}, stockAdj: 0, debtorAdj: 0, exclGroups: {}, exclCats: {}, showAll: false, pay: { days: 90, msmeDays: 45, rate: 6.5, msme: {}, notMsme: {} } };
    if (!st.msod.pay) st.msod.pay = { days: 90, msmeDays: 45, rate: 6.5, msme: {}, notMsme: {} };
    if (!st.msod.exclGroups) { st.msod.exclGroups = {}; st.msod.exclCats = {}; }
    return st.msod;
  }
  function msodSave() { try { localStorage.setItem('msod:' + st.M.company, JSON.stringify(st.msod)); } catch (e) { } }
  V.msod = R => {
    const m = msodState(); if (!m.date) { const md = st.M.maxDate; const eom = (d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))(new Date(+md.slice(0, 4), +md.slice(5, 7), 0)); const pm = new Date(+md.slice(0, 4), +md.slice(5, 7) - 1, 0); const pmIso = pm.getFullYear() + '-' + String(pm.getMonth() + 1).padStart(2, '0') + '-' + String(pm.getDate()).padStart(2, '0'); m.date = md === eom ? md : pmIso; }
    const X = E.msod(st.M, st.settings, { date: m.date, stockMargin: m.stockMargin, debtorMargin: m.debtorMargin, debtorDays: m.debtorDays, deductAdvance: m.deductAdvance, stockMode: m.stockMode || undefined, limit: m.limit, limits: m.limits, fac: m.fac, over: m.over, stockAdj: +m.stockAdj || 0, debtorAdj: +m.debtorAdj || 0, exclGroups: m.exclGroups, exclCats: m.exclCats });
    const inp = (k, v, w, t) => '<input data-ms="' + k + '" type="' + (t || 'number') + '" value="' + esc(v == null ? '' : v) + '" style="width:' + (w || 90) + 'px">';
    let h = '<p class="plain">Monthly Stock and Outstanding Debtors statement (MSOD) for the bank. Everything below recalculates when you change a date, margin, quantity, rate or limit. Your changes stay saved on this computer.</p>';
    h += '<div class="card"><h3>Statement settings</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end">' +
      '<label>Statement date ' + inp('date', X.date, 140, 'date') + '</label>' +
      '<label>Margin on stock % ' + inp('stockMargin', X.params.sm, 70) + '</label>' +
      '<label>Margin on debtors % ' + inp('debtorMargin', X.params.dm, 70) + '</label>' +
      '<label>Debtors counted up to (days) ' + inp('debtorDays', X.params.cut, 70) + '</label>' +
      '<label>Stock taken from <select data-ms="stockMode"><option value="items"' + (X.mode === 'items' ? ' selected' : '') + '>Item-wise stock list</option><option value="ledger"' + (X.mode === 'ledger' ? ' selected' : '') + '>Stock-in-Hand ledger</option></select></label>' +
      '<label>Sanctioned limit, CC + OD (₹) ' + inp('limit', m.limit || (X.limitSum || ''), 130) + '</label>' +
      '<label>Other adjustment to stock (₹) ' + inp('stockAdj', m.stockAdj, 110) + '</label>' +
      '<label>Other adjustment to debtors (₹) ' + inp('debtorAdj', m.debtorAdj, 110) + '</label>' +
      '<label><input type="checkbox" data-ms="deductAdvance"' + (m.deductAdvance ? ' checked' : '') + '> Deduct advances received from debtors</label></div>' +
      '<p class="note">' + (X.itemsAvailable ? 'Item-wise stock as on ' + dmy(X.snap) + (X.snap > X.date ? ' (Tally has no stock reading on or before the statement date, so the nearest one is used; change quantities below if needed).' : ' (latest Tally month-end on or before the statement date).') : 'No item-wise stock found in the data read from Tally, so the Stock-in-Hand ledger balance is used. Click Refresh from Tally to read item-wise stock.') + '</p></div>';
    // statement
    const st1 = [];
    const A = (l, a, n, cls) => st1.push({ l, a, n, _cls: cls });
    A('A. STOCK', null, null, 'b');
    if (X.mode === 'items' && X.itemsAvailable) {
      ['Raw material', 'Finished goods', 'Trading'].forEach(cn => A('   ' + cn + (cn === 'Raw material' ? ' (at cost)' : cn === 'Finished goods' ? ' (average sales rate, last 30 days)' : ' (at cost / purchase)'), X.catTot[cn] || 0, null));
    } else A('   Stock-in-Hand as per ledger', X.ledgerStock, null);
    if (+m.stockAdj) A('   Other adjustment', +m.stockAdj, null);
    A('Total stock', X.stockElig, null, 'b');
    A('   Less: margin ' + X.params.sm + '%', -(X.stockElig - X.stockAdv), null);
    A('Net stock eligible (A)', null, X.stockAdv, 'b');
    A('B. DEBTORS', null, null, 'b');
    A('   Total outstanding', X.debtors.total, null);
    A('   Less: older than ' + X.params.cut + ' days (not counted)', -X.debtors.over, null);
    if (X.debtors.advDeduct) A('   Less: advances received', -X.debtors.advDeduct, null);
    if (+m.debtorAdj) A('   Other adjustment', +m.debtorAdj, null);
    A('Debtors up to ' + X.params.cut + ' days', X.debtors.used, null, 'b');
    A('   Less: margin ' + X.params.dm + '%', -(X.debtors.used - X.debtAdv), null);
    A('Net debtors eligible (B)', null, X.debtAdv, 'b');
    A('DRAWING POWER (A + B)', null, X.dp, 'b');
    A('Sanctioned limit (CC + overdraft)', null, X.limit || null);
    A('Drawing power allowed (lower of the two)', null, X.allowed, 'b');
    X.banks.filter(b => b.facility).forEach(b => A('   Used: ' + b.name, b.used, null));
    A('Total used', null, X.used, 'b');
    A(X.shortfall > 0 ? 'EXCESS DRAWN over drawing power' : 'AVAILABLE for withdrawal', null, X.shortfall > 0 ? -X.shortfall : X.available, 'b');
    h += table({ id: 'msodDP', title: 'MSOD statement as on ' + dmy(X.date), total: false, cols: [{ k: 'l', h: 'Particulars' }, { k: 'a', h: 'Amount (₹)', f: 'money', sum: false }, { k: 'n', h: 'Eligible / result (₹)', f: 'money', sum: false }], rows: st1 });
    const good = X.available >= 0;
    h += kpis([{ label: 'Drawing power', value: short(X.dp), sub: 'stock ' + short(X.stockAdv) + ' + debtors ' + short(X.debtAdv) }, { label: 'Allowed', value: short(X.allowed), sub: X.limit ? 'limit ' + short(X.limit) : 'no limit entered' },
      { label: 'Used (CC + OD)', value: short(X.used) }, { label: good ? 'Available' : 'Excess drawn', value: short(good ? X.available : X.shortfall), status: good ? 'good' : 'bad' }]);
    h += grid(card('How the drawing power is made', barH([{ label: 'Stock eligible', value: X.stockAdv, color: COLORS[0] }, { label: 'Debtors eligible', value: X.debtAdv, color: COLORS[2] }, { label: 'Drawing power', value: X.dp, color: COLORS[3] }, { label: 'Limit', value: X.limit || 0, color: '#8a8a8a' }, { label: 'Used', value: X.used, color: COLORS[1] }])),
      card('Stock by type', donut(Object.keys(X.catTot).map(k => ({ label: k, value: X.catTot[k] })).filter(r => r.value > 0), { center: 'Stock' })));
    // banks
    h += '<div class="card"><h3>Bank accounts: tick the cash credit / overdraft accounts and enter their limits</h3><table class="plain"><thead><tr><th>Account</th><th>Group in Tally</th><th class="n">Balance on date</th><th>CC / OD facility</th><th class="n">Limit (₹)</th><th class="n">Used (₹)</th></tr></thead><tbody>' +
      X.banks.map(b => '<tr><td>' + esc(b.name) + '</td><td>' + esc(b.group) + '</td><td class="n">' + money(b.balance) + '</td><td><input type="checkbox" data-fac="' + esc(b.name) + '"' + (b.facility ? ' checked' : '') + '></td><td class="n"><input type="number" data-lim="' + esc(b.name) + '" value="' + (b.limit || '') + '" style="width:120px"></td><td class="n">' + money(b.used) + '</td></tr>').join('') + '</tbody></table></div>';
    // items
    if (X.itemsAvailable) {
      const catSel = (r) => '<select data-mi="' + esc(r.item) + '" data-f="cat">' + ['Raw material', 'Finished goods', 'Trading', 'Other'].map(o => '<option' + (o === r.cat ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>';
      const bSel = (r) => '<select data-mi="' + esc(r.item) + '" data-f="basis">' + ['Cost', 'Sales 30 days', 'Purchase rate'].map(o => '<option' + (o === r.setBasis ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>';
      const shown = m.showAll ? X.rows : X.rows.slice(0, 400);
      h += '<div class="card"><h3>Stock not eligible for the bank: tick what to leave out</h3><p class="note">Every item in Tally is counted unless you leave it out here. Left out so far: ' + X.excl.count + ' item(s), worth ' + money(X.excl.value) + (X.excl.noRate ? '. ' + X.excl.noRate + ' item(s) have no rate in Tally; enter one below' : '') + '.</p>' +
        '<div class="tw"><table class="plain"><thead><tr><th>Leave out</th><th>Stock group</th><th class="n">Items</th><th class="n">Value at rate (₹)</th><th class="n">Counted (₹)</th></tr></thead><tbody>' + X.groups.map(g => '<tr><td><input type="checkbox" data-xg="' + esc(g.group) + '"' + (g.on === 0 ? ' checked' : '') + '></td><td>' + esc(g.group) + '</td><td class="n">' + g.on + ' of ' + g.items + '</td><td class="n">' + money(g.total) + '</td><td class="n">' + money(g.counted) + '</td></tr>').join('') + '</tbody></table></div>' +
        '<p class="note">By type: ' + X.cats.map(c => '<label style="margin-right:14px"><input type="checkbox" data-xc="' + esc(c.cat) + '"' + (c.on === 0 ? ' checked' : '') + '> leave out all <b>' + esc(c.cat) + '</b> (' + money(c.total) + ')</label>').join('') + '</p>' +
        '<p><button class="btn" id="msAll">Count every item</button> <button class="btn" id="msNoRate">Leave out items with no rate</button> <button class="btn" id="msZero">Leave out items with zero quantity</button></p></div>';
      h += '<div class="card"><div class="tbar"><h3>Item-wise stock (change quantity, rate, type or basis; untick to leave an item out)</h3></div><div class="tw"><table class="plain"><thead><tr><th>Count</th><th>Item</th><th>Stock group</th><th>Type</th><th>Unit</th><th class="n">Qty</th><th>Rate basis</th><th class="n">Rate (₹)</th><th class="n">Value (₹)</th><th class="n">Tally cost rate</th><th class="n">Sales rate 30 d</th></tr></thead><tbody>' +
        shown.map(r => '<tr' + (r.include ? '' : ' style="opacity:.45"') + '><td><input type="checkbox" data-mi="' + esc(r.item) + '" data-f="include"' + (r.include ? ' checked' : '') + '></td><td>' + esc(r.item) + '</td><td>' + esc(r.parent) + '</td><td>' + catSel(r) + '</td><td>' + esc(r.unit) + '</td><td class="n"><input type="number" step="any" data-mi="' + esc(r.item) + '" data-f="qty" value="' + (+r.qty.toFixed(3)) + '" style="width:90px"></td><td>' + bSel(r) + '<br><small>' + esc(r.basis) + '</small></td><td class="n"><input type="number" step="any" data-mi="' + esc(r.item) + '" data-f="rate" value="' + (+r.rate.toFixed(2)) + '" style="width:90px"></td><td class="n">' + money(r.value) + '</td><td class="n">' + (r.costRate ? money(r.costRate) : '-') + '</td><td class="n">' + (r.s30 ? money(r.s30) : '-') + '</td></tr>').join('') +
        '</tbody></table></div>' + (X.rows.length > 400 ? '<p class="note">' + (m.showAll ? 'Showing all ' : 'Showing the 400 largest of ') + X.rows.length + ' items. <button class="btn mini2 ghost" id="msMore">' + (m.showAll ? 'Show fewer' : 'Show all items') + '</button></p>' : '') + '<p><button class="btn" id="msReset">Clear all my item changes</button></p></div>';
      h += table({ id: 'msodItems', title: 'Item-wise stock for export', total: true, cols: [{ k: 'item', h: 'Item' }, { k: 'cat', h: 'Type' }, { k: 'unit', h: 'Unit' }, { k: 'qty', h: 'Qty', f: 'rnum', sum: false }, { k: 'basis', h: 'Rate basis' }, { k: 'rate', h: 'Rate', f: 'money', sum: false }, { k: 'value', h: 'Value', f: 'money' }], rows: X.rows.filter(r => r.include), limit: 20 });
      h += table({ id: 'msodOut', title: 'Items left out of the drawing power', total: true, cols: [{ k: 'item', h: 'Item' }, { k: 'parent', h: 'Stock group' }, { k: 'cat', h: 'Type' }, { k: 'qty', h: 'Qty', f: 'rnum', sum: false }, { k: 'rate', h: 'Rate', f: 'money', sum: false }, { k: 'potential', h: 'Value left out', f: 'money' }], rows: X.rows.filter(r => !r.include), limit: 20 });
    }
    h += table({ id: 'msodDeb', title: 'Debtors party-wise: counted and not counted', cols: [{ k: 'party', h: 'Party' }, { k: 'eligible', h: 'Up to ' + X.params.cut + ' days', f: 'money' }, { k: 'over', h: 'Older than ' + X.params.cut + ' days (not counted)', f: 'money' }, { k: 'total', h: 'Total outstanding', f: 'money' }, { k: 'advance', h: 'Advance received', f: 'money' }, { k: 'oldest', h: 'Oldest bill (days)', f: 'rnum', sum: false }], rows: X.debtors.rows, limit: 15 });
    return h;
  }

  function msodDate(m) { if (!m.date) { const md = st.M.maxDate; const eom = (d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))(new Date(+md.slice(0, 4), +md.slice(5, 7), 0)); const pm = new Date(+md.slice(0, 4), +md.slice(5, 7) - 1, 0); m.date = md === eom ? md : pm.getFullYear() + '-' + String(pm.getMonth() + 1).padStart(2, '0') + '-' + String(pm.getDate()).padStart(2, '0'); } return m.date; }
  function payRun(m) { msodDate(m); return E.payables(st.M, st.settings, { date: m.date, days: m.pay.days, msmeDays: m.pay.msmeDays, rate: m.pay.rate, msme: m.pay.msme, notMsme: m.pay.notMsme }); }
  V.inputs = R => {
    const m = msodState(); msodDate(m); const pay = m.pay, Y = payRun(m);
    const inp = (k, v, w, t) => '<input data-ms="' + k + '" type="' + (t || 'number') + '" value="' + esc(v == null ? '' : v) + '" style="width:' + (w || 90) + 'px">';
    const pin = (k, v, w) => '<input data-pay="' + k + '" type="number" step="any" value="' + esc(v == null ? '' : v) + '" style="width:' + (w || 80) + 'px">';
    let h = '<p class="plain">One place for every number you may want to change. The MSOD report and the payment reports below use these values, and they recalculate at once. Your entries stay saved on this computer for this company.</p>';
    h += '<div class="card"><h3>1. Date</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end"><label>Report as on ' + inp('date', m.date, 140, 'date') + '</label></div></div>';
    h += '<div class="card"><h3>2. MSOD (bank drawing power)</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end">' +
      '<label>Margin on stock % ' + inp('stockMargin', m.stockMargin, 70) + '</label><label>Margin on debtors % ' + inp('debtorMargin', m.debtorMargin, 70) + '</label>' +
      '<label>Debtors counted up to (days) ' + inp('debtorDays', m.debtorDays, 70) + '</label>' +
      '<label>Stock taken from <select data-ms="stockMode"><option value=""' + (!m.stockMode ? ' selected' : '') + '>Automatic</option><option value="items"' + (m.stockMode === 'items' ? ' selected' : '') + '>Item-wise stock list</option><option value="ledger"' + (m.stockMode === 'ledger' ? ' selected' : '') + '>Stock-in-Hand ledger</option></select></label>' +
      '<label>Sanctioned limit, CC + OD (₹) ' + inp('limit', m.limit, 130) + '</label><label>Other adjustment to stock (₹) ' + inp('stockAdj', m.stockAdj, 110) + '</label><label>Other adjustment to debtors (₹) ' + inp('debtorAdj', m.debtorAdj, 110) + '</label>' +
      '<label><input type="checkbox" data-ms="deductAdvance"' + (m.deductAdvance ? ' checked' : '') + '> Deduct advances received from debtors</label></div>' +
      '<p class="note">Item quantities, rates, stock to leave out and the cash credit / overdraft limits per bank account are set on the MSOD tab.</p></div>';
    h += '<div class="card"><h3>3. Payments to suppliers</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end">' +
      '<label>Show suppliers overdue more than (days) ' + pin('days', pay.days, 70) + '</label>' +
      '<label>MSME payment limit (days) ' + pin('msmeDays', pay.msmeDays, 70) + '</label>' +
      '<label>Bank rate for MSME interest % ' + pin('rate', pay.rate, 70) + '</label></div>' +
      '<p class="note">The MSMED Act asks for payment to a micro or small supplier within the agreed time, and not later than 45 days (15 days if there is no written agreement). Interest is 3 times the bank rate. The interest shown is an estimate on simple interest.</p></div>';
    h += '<div class="card"><h3>4. MSME suppliers</h3><p class="note">' + (Y.detected ? Y.detected + ' supplier(s) have an MSME / Udyam number in Tally.' : 'No MSME number was found in Tally.') + ' Type the Udyam number against any supplier to treat it as MSME. Tick "Not MSME" to override Tally.</p><div class="tw"><table class="plain"><thead><tr><th>Supplier</th><th>Group</th><th>MSME no. in Tally</th><th>Udyam no. (enter)</th><th>Not MSME</th><th class="n">Outstanding (₹)</th></tr></thead><tbody>' +
      Y.pickList.filter(x => Math.abs(x.outstanding) > 0.5 || x.tally || x.entered).sort((a, b) => b.outstanding - a.outstanding).map(x => '<tr><td>' + esc(x.party) + (x.msme ? ' <span class="okc">MSME</span>' : '') + '</td><td>' + esc(x.group) + '</td><td>' + esc(x.tally) + '</td><td><input data-pm="' + esc(x.party) + '" value="' + esc(x.entered) + '" style="width:170px"></td><td><input type="checkbox" data-pn="' + esc(x.party) + '"' + (pay.notMsme[x.party] ? ' checked' : '') + '></td><td class="n">' + money(x.outstanding) + '</td></tr>').join('') + '</tbody></table></div></div>';
    const vr = [['Report as on', m.date], ['MSOD: margin on stock %', m.stockMargin], ['MSOD: margin on debtors %', m.debtorMargin], ['MSOD: debtors counted up to (days)', m.debtorDays], ['MSOD: stock taken from', m.stockMode || 'Automatic'], ['MSOD: sanctioned limit', m.limit || ''], ['MSOD: other adjustment to stock', m.stockAdj], ['MSOD: other adjustment to debtors', m.debtorAdj], ['Payments: overdue more than (days)', pay.days], ['MSME: payment limit (days)', pay.msmeDays], ['MSME: bank rate %', pay.rate]];
    h += table({ id: 'inputSheet', title: 'Input sheet (all variables, for printing or Excel)', total: false, cols: [{ k: 'v', h: 'Variable' }, { k: 'x', h: 'Value' }], rows: vr.map(r => ({ v: r[0], x: String(r[1] == null ? '' : r[1]) })) });
    return h;
  }
  V.pay = R => {
    const m = msodState(), Y = payRun(m);
    let h = '<p class="plain">Suppliers to pay, as on <b>' + dmy(Y.date) + '</b>. Change the days or the MSME list on the <b>Input sheet</b> tab.</p>';
    h += kpis([{ label: 'Total payable', value: short(Y.total), sub: Y.advance ? 'advances paid ' + short(-Y.advance) : '' }, { label: 'Overdue more than ' + Y.days + ' days', value: short(Y.overTotal), status: Y.overTotal > 0 ? 'bad' : 'good', sub: Y.overP.length + ' supplier(s)' },
      { label: 'MSME suppliers outstanding', value: short(Y.msmeTotal), sub: Y.msmeP.length + ' supplier(s)' }, { label: 'MSME beyond ' + Y.mdays + ' days', value: short(Y.msmeBeyond), status: Y.msmeBeyond > 0 ? 'bad' : 'good', sub: 'interest about ' + short(Y.msmeInterest) }]);
    if (Y.overP.length) h += grid(card('Largest overdue suppliers', barH(Y.overP.slice(0, 10).map(x => ({ label: x.party, value: x.overdue })))), card('Overdue: MSME and others', donut([{ label: 'MSME suppliers', value: Math.max(0, Y.overMsme) }, { label: 'Other suppliers', value: Math.max(0, Y.overTotal - Y.overMsme) }].filter(r => r.value > 0), { center: 'Overdue' })));
    h += table({ id: 'payP', title: 'Suppliers overdue more than ' + Y.days + ' days: to be paid', cols: [{ k: 'party', h: 'Supplier' }, { k: 'tag', h: 'MSME' }, { k: 'outstanding', h: 'Total outstanding', f: 'money' }, { k: 'overdue', h: 'Overdue > ' + Y.days + ' days', f: 'money' }, { k: 'oldest', h: 'Oldest bill (days)', f: 'rnum', sum: false }], rows: Y.overP.map(x => Object.assign({ tag: x.msme ? 'MSME' : '' }, x)) });
    h += table({ id: 'payB', title: 'Bill-wise: overdue more than ' + Y.days + ' days', cols: [{ k: 'party', h: 'Supplier' }, { k: 'tag', h: 'MSME' }, { k: 'bill', h: 'Bill / reference' }, { k: 'date', h: 'Bill date', f: 'date' }, { k: 'age', h: 'Age (days)', f: 'rnum', sum: false }, { k: 'amt', h: 'Pending', f: 'money' }], rows: Y.over.map(o => Object.assign({ tag: o.msme ? 'MSME' : '' }, o)) });
    h += '<h3 class="sub">MSME suppliers (separate report)</h3>';
    if (!Y.msmeP.length) h += '<p class="note">No supplier is marked MSME. Add the Udyam number in the ledger in Tally and refresh, or enter it on the Input sheet tab.</p>';
    else {
      h += table({ id: 'msmeP', title: 'MSME outstanding: supplier-wise', cols: [{ k: 'party', h: 'Supplier' }, { k: 'number', h: 'Udyam / MSME no.' }, { k: 'outstanding', h: 'Outstanding', f: 'money' }, { k: 'msmeBeyond', h: 'Beyond ' + Y.mdays + ' days', f: 'money' }, { k: 'interest', h: 'Interest (estimate)', f: 'money' }, { k: 'oldest', h: 'Oldest bill (days)', f: 'rnum', sum: false }], rows: Y.msmeP });
      h += table({ id: 'msmeB', title: 'MSME outstanding: bill-wise', cols: [{ k: 'party', h: 'Supplier' }, { k: 'bill', h: 'Bill / reference' }, { k: 'date', h: 'Bill date', f: 'date' }, { k: 'age', h: 'Age (days)', f: 'rnum', sum: false }, { k: 'status', h: 'Status' }, { k: 'beyond', h: 'Days beyond limit', f: 'rnum', sum: false }, { k: 'amt', h: 'Pending', f: 'money' }, { k: 'interest', h: 'Interest (estimate)', f: 'money' }], rows: Y.msme });
      h += '<p class="note">Under Sec 43B(h) of the Income Tax Act, an amount owed to a micro or small enterprise and unpaid after the legal limit is allowed as an expense only in the year it is paid. Check the classification with your tax adviser.</p>';
    }
    return h;
  }


  // ------------------------------------------------------------ ratio sheet: the health check of the business in one place
  function healthIn() { let o = null; try { o = JSON.parse(localStorage.getItem('health:' + st.M.company) || 'null'); } catch (e) { } return Object.assign({ shares: '', price: '', emp: '' }, o || {}); }
  function bindHealth() {
    document.querySelectorAll('[data-hl]').forEach(el => {
      el.onchange = () => {
        if (el.dataset.hl === 'date') { const m = msodState(); m.date = el.value; try { localStorage.setItem('msod:' + st.M.company, JSON.stringify(m)); } catch (e) { } }
        else { const o = healthIn(); o[el.dataset.hl] = el.value; try { localStorage.setItem('health:' + st.M.company, JSON.stringify(o)); } catch (e) { } }
        render();
      };
    });
  }
  V.health = R => {
    const m = msodState(); msodDate(m); m.br = m.br || { curMat: '', instalment: '', intang: '', related: '', quasi: false, stock: '' };
    const Z = E.bankRatios(st.M, st.settings, { date: m.date, limit: m.limit, curMat: m.br.curMat, instalment: m.br.instalment, intang: m.br.intang, related: m.br.related, quasi: m.br.quasi, stock: m.br.stock });
    const Rz = (st.M._mR && st.M._mR.R) || R, pl = Rz.pl, B = Z.B, f = Z.factor, hi = healthIn();
    const num = x => (x === '' || x == null || isNaN(+x)) ? 0 : +x;
    const dv = (a, b) => b ? a / b : null, pc = (a, b) => b ? a / b * 100 : null;
    const zr = nm => { const r = Z.ratios.find(x => x.name.indexOf(nm) === 0); return r ? r.value : null; };
    const rr = nm => { const r = Rz.ratios.find(x => x.name.indexOf(nm) === 0); return r ? r.value : null; };
    const debtAll = B.termLoan + B.unsecured + Z.bankBor, capEmp = Z.assets - Z.CL, aSales = Z.aSales, eAss = Z.assets;
    const gpPct = rr('Gross margin'), staff = (pl.exp['Staff Salary'] || 0), lab = (pl.exp['Labour & Wages'] || 0);
    const shares = num(hi.shares), price = num(hi.price), emp = num(hi.emp);
    const eps = shares ? Z.profit * f / shares : null, bvps = shares ? Z.TNW / shares : null;
    const rows = [];
    // status: 'g' good, 'w' watch, 'p' poor, '' information only
    const add = (group, name, value, unit, how, bench, status, meaning) => rows.push({ group, name, value, unit, how, bench, status: value == null ? '' : status, meaning });
    const hiBetter = (v, g, w) => v >= g ? 'g' : v >= w ? 'w' : 'p', loBetter = (v, g, w) => v <= g ? 'g' : v <= w ? 'w' : 'p';
    const cur = dv(Z.CA, Z.CL), qk = dv(Z.CA - Z.stock, Z.CL);
    add('1. Liquidity', 'Current ratio', cur, 'x', 'Current assets ÷ current liabilities', '1.33 or more', cur == null ? '' : hiBetter(cur, 1.33, 1), 'Can short-term assets pay the short-term dues? Below 1 means dues are more than assets that turn into cash within a year.');
    add('1. Liquidity', 'Quick (acid test) ratio', qk, 'x', '(Current assets − stock) ÷ current liabilities', '1.00 or more', qk == null ? '' : hiBetter(qk, 1, 0.7), 'Same test without stock, which is slow to turn into cash.');
    add('1. Liquidity', 'Cash ratio', dv(B.cashbank, Z.CL), 'x', '(Cash + bank balances) ÷ current liabilities', 'For information (0.2 is comfortable)', '', 'How much of the dues could be paid today from cash and bank.');
    add('1. Liquidity', 'Net working capital', Z.CA - Z.CL, '₹', 'Current assets − current liabilities', 'Positive', Z.CA - Z.CL > 0 ? 'g' : 'p', 'Money of the owners and long-term lenders locked in day-to-day operations.');
    add('1. Liquidity', 'Net working capital as % of annual sales', pc(Z.CA - Z.CL, aSales), '%', 'Net working capital ÷ annualised sales', 'For information', '', 'How much working capital the business needs for each rupee of sales.');
    add('2. Profitability', 'Gross profit margin', gpPct, '%', '(Sales − material and direct costs ± stock change) ÷ sales', 'Compare with last year; depends on the industry', '', 'What is left of each rupee of sales after the cost of making the goods.');
    add('2. Profitability', 'EBITDA margin', pc(Z.ebitda, Z.sales), '%', '(Profit + interest + depreciation) ÷ sales', '8% or more is comfortable in manufacturing', pc(Z.ebitda, Z.sales) == null ? '' : hiBetter(pc(Z.ebitda, Z.sales), 8, 4), 'Operating earning power before finance cost and depreciation.');
    add('2. Profitability', 'Operating profit (EBIT) margin', pc(Z.ebit, Z.sales), '%', '(Profit + interest) ÷ sales', 'Positive', pc(Z.ebit, Z.sales) == null ? '' : (pc(Z.ebit, Z.sales) > 0 ? 'g' : 'p'), 'Earning before interest and tax.');
    add('2. Profitability', 'Net profit margin', pc(Z.profit, Z.sales), '%', 'Profit ÷ sales', '3% or more (above 5% is strong)', pc(Z.profit, Z.sales) == null ? '' : hiBetter(pc(Z.profit, Z.sales), 3, 0.0001), 'Profit left for the owners from each rupee of sales.');
    add('2. Profitability', 'Cash profit', Z.profit + Z.dep, '₹', 'Profit + depreciation', 'Positive', Z.profit + Z.dep > 0 ? 'g' : 'p', 'Profit before the non-cash charge of depreciation.');
    add('2. Profitability', 'Return on capital employed (ROCE)', pc(Z.ebit * f, capEmp), '%', 'Annualised EBIT ÷ capital employed', 'Above the cost of borrowing' + (Z.eff != null ? ' (' + Z.eff.toFixed(1) + '%)' : ''), pc(Z.ebit * f, capEmp) == null ? '' : (Z.eff != null ? (pc(Z.ebit * f, capEmp) > Z.eff ? 'g' : 'p') : (pc(Z.ebit * f, capEmp) > 12 ? 'g' : 'w')), 'Return the business earns on all the money put into it by owners and lenders.');
    add('2. Profitability', 'Return on net worth (ROE)', pc(Z.profit * f, Z.TNW), '%', 'Annualised profit ÷ tangible net worth', '15% or more', pc(Z.profit * f, Z.TNW) == null ? '' : hiBetter(pc(Z.profit * f, Z.TNW), 15, 8), 'Return earned on the owners\' own money.');
    add('2. Profitability', 'Return on total assets', pc(Z.profit * f, eAss), '%', 'Annualised profit ÷ total assets', 'For information', '', 'Profit earned from every rupee of assets.');
    add('3. Capital and structure', 'Capital employed', capEmp, '₹', 'Total assets − current liabilities (= net worth + long-term debt + bank borrowings that are not current)', 'For information', '', 'Total long-term money working in the business.');
    add('3. Capital and structure', 'Tangible net worth (owners\' capital)', Z.TNW, '₹', 'Capital + reserves + profit of the year − intangibles − loans to related parties', 'Positive and growing', Z.TNW > 0 ? 'g' : 'p', 'The owners\' own stake after deducting assets that bring no cash.');
    add('3. Capital and structure', 'Total debt', debtAll, '₹', 'Term loans + unsecured loans + CC / OD borrowings', 'For information', '', 'All money borrowed on interest or as loans.');
    const de = dv(debtAll, Z.TNW), de2 = dv(Z.ltDebt + B.unsecured + Z.curMat, Z.TNW), tol = dv(Z.TOL, Z.TNW);
    add('3. Capital and structure', 'Debt ÷ equity ratio (total debt)', de, 'x', 'Total debt ÷ tangible net worth', '2.00 or less is comfortable (bank limit 3.00)', de == null ? '' : (de < 0 ? 'p' : loBetter(de, 2, 3)), 'How much is borrowed for every rupee of the owners\' money.');
    add('3. Capital and structure', 'Debt ÷ equity ratio (long-term debt only)', de2, 'x', '(Term loans + unsecured loans) ÷ tangible net worth', '2.00 or less', de2 == null ? '' : (de2 < 0 ? 'p' : loBetter(de2, 2, 3)), 'Same test without CC / OD working-capital borrowing.');
    add('3. Capital and structure', 'Total outside liabilities ÷ net worth (TOL/TNW)', tol, 'x', 'All liabilities to outsiders ÷ tangible net worth', '3.00 or less', tol == null ? '' : (tol < 0 ? 'p' : loBetter(tol, 3, 4)), 'The ratio banks use to judge how much of the business is financed by outsiders.');
    add('3. Capital and structure', 'Proprietary (equity) ratio', pc(Z.TNW, eAss), '%', 'Tangible net worth ÷ total assets', '30% or more', pc(Z.TNW, eAss) == null ? '' : hiBetter(pc(Z.TNW, eAss), 30, 20), 'Share of the assets paid for by the owners.');
    add('3. Capital and structure', 'Fixed assets ÷ net worth', dv(B.fa, Z.TNW), 'x', 'Net fixed assets ÷ tangible net worth', '1.25 or less', dv(B.fa, Z.TNW) == null ? '' : (dv(B.fa, Z.TNW) < 0 ? 'p' : loBetter(dv(B.fa, Z.TNW), 1.25, 1.75)), 'A high figure means the owners have tied their money in fixed assets and working capital is funded by borrowing.');
    const icr = zr('Interest coverage'), dscr = zr('Debt service');
    add('4. Coverage of interest and loans', 'Interest coverage ratio (ICR)', icr, 'x', '(Profit + interest) ÷ interest', '2.00 or more', icr == null ? '' : hiBetter(icr, 2, 1.5), 'How many times the interest is covered by earnings. Below 1.5 is a warning sign.');
    add('4. Coverage of interest and loans', 'Debt service coverage ratio (DSCR)', dscr, 'x', '(Profit + depreciation + interest) ÷ (interest + yearly instalments)', '1.25 or more (enter the yearly instalment in the Bank ratios tab)', dscr == null ? '' : hiBetter(dscr, 1.25, 1), 'Whether the year\'s cash earnings can pay interest and the loan instalments.');
    add('4. Coverage of interest and loans', 'Asset coverage (net fixed assets ÷ term loans)', zr('Asset coverage'), 'x', 'Net block ÷ term loans', '1.25 or more', zr('Asset coverage') == null ? '' : hiBetter(zr('Asset coverage'), 1.25, 1), 'Security available behind the term loans.');
    add('4. Coverage of interest and loans', 'Interest as % of sales', pc(Z.interest, Z.sales), '%', 'Interest ÷ sales', 'Lower is better', '', 'Cost of finance as a share of sales.');
    const dd = zr('Debtor days'), cd = zr('Creditor days'), inv = zr('Inventory days'), oc = zr('Operating cycle');
    add('5. Efficiency and holding periods', 'Debtors holding period (debtor days)', dd, 'days', 'Debtors ÷ annualised sales × 365', 'Up to 90 days (30–60 is strong)', dd == null ? '' : loBetter(dd, 60, 90), 'Average days the customers take to pay. A long period locks up cash.');
    add('5. Efficiency and holding periods', 'Creditors holding period (creditor days)', cd, 'days', 'Creditors ÷ annualised purchases × 365', 'Compare with debtor days; MSME dues must be paid within 45 days', '', 'Average days taken to pay suppliers. Longer helps cash, but too long hurts credit standing and MSME rules.');
    add('5. Efficiency and holding periods', 'Inventory holding period (stock days)', inv, 'days', 'Stock ÷ annualised material used × 365', 'Lower is better; depends on the industry', '', 'Days of production covered by stock held.');
    add('5. Efficiency and holding periods', 'Operating (cash conversion) cycle', oc, 'days', 'Stock days + debtor days − creditor days', 'Lower is better (below 90 days is comfortable)', oc == null ? '' : loBetter(oc, 90, 120), 'Days between paying for material and getting the cash from the customer.');
    add('5. Efficiency and holding periods', 'Credit given less credit taken', dd != null && cd != null ? dd - cd : null, 'days', 'Debtor days − creditor days', 'Near zero or negative', dd != null && cd != null ? ((dd - cd) <= 30 ? 'g' : (dd - cd) <= 60 ? 'w' : 'p') : '', 'If positive, the business finances its customers out of its own pocket or bank limit.');
    add('5. Efficiency and holding periods', 'Debtors turnover', dv(aSales, B.debtors), 'x', 'Annualised sales ÷ debtors', 'For information', '', 'How many times a year the debtors are collected.');
    add('5. Efficiency and holding periods', 'Creditors turnover', dv(Z.purchases * f, B.creditors), 'x', 'Annualised purchases ÷ creditors', 'For information', '', 'How many times a year the suppliers are paid.');
    add('5. Efficiency and holding periods', 'Inventory turnover', dv(Z.cons * f, Z.stock), 'x', 'Annualised material used ÷ stock', 'For information', '', 'How many times the stock is used and replaced in a year.');
    add('5. Efficiency and holding periods', 'Fixed asset turnover', dv(aSales, B.fa), 'x', 'Annualised sales ÷ net fixed assets', 'For information', '', 'Sales earned from each rupee of plant, building and equipment.');
    add('5. Efficiency and holding periods', 'Total asset turnover', dv(aSales, eAss), 'x', 'Annualised sales ÷ total assets', 'For information', '', 'Sales earned from each rupee of assets.');
    add('5. Efficiency and holding periods', 'Working capital turnover', dv(aSales, Z.CA - Z.CL), 'x', 'Annualised sales ÷ net working capital', 'For information', '', 'Sales produced by each rupee of working capital.');
    add('6. Employees and cost', 'Staff salary as % of sales', pc(staff, Z.sales), '%', 'Staff salary and director remuneration ÷ sales', 'For information', '', 'Share of sales spent on salaried staff.');
    add('6. Employees and cost', 'Labour and wages as % of sales', pc(lab, Z.sales), '%', 'Labour and wages ÷ sales', 'For information', '', 'Share of sales spent on wages.');
    add('6. Employees and cost', 'Sales for each ₹1 of staff and labour cost', dv(Z.sales, staff + lab), 'x', 'Sales ÷ (staff salary + labour and wages)', 'For information', '', 'Productivity of the people cost.');
    add('6. Employees and cost', 'Sales per employee (yearly)', emp ? aSales / emp : null, '₹', 'Annualised sales ÷ number of employees (enter below)', 'For information', '', 'Productivity per person.');
    add('6. Employees and cost', 'Profit per employee (yearly)', emp ? Z.profit * f / emp : null, '₹', 'Annualised profit ÷ number of employees (enter below)', 'For information', '', 'Profit earned per person.');
    add('6. Employees and cost', 'Staff and labour cost per employee (yearly)', emp ? (staff + lab) * f / emp : null, '₹', 'Annualised staff and labour cost ÷ employees (enter below)', 'For information', '', 'Average cost of one person.');
    add('7. Value of the share (P/E)', 'Earnings per share (EPS)', eps, '₹', 'Annualised profit ÷ number of shares (enter below)', 'For information', '', 'Profit for each share.');
    add('7. Value of the share (P/E)', 'Book value per share', bvps, '₹', 'Tangible net worth ÷ number of shares', 'For information', '', 'Owners\' money behind each share.');
    add('7. Value of the share (P/E)', 'Price to earnings ratio (P/E)', eps && price && eps > 0 ? price / eps : null, 'x', 'Price per share ÷ EPS (enter the price below)', 'For information', '', 'Years of profit the price represents. A private company has no market price: use the value of a share fixed for a sale, a fund raising or a valuation report.');
    add('7. Value of the share (P/E)', 'Price to book value (P/B)', bvps && price && bvps > 0 ? price / bvps : null, 'x', 'Price per share ÷ book value per share', 'For information', '', 'Price compared with the owners\' money behind the share.');
    add('7. Value of the share (P/E)', 'Earnings yield', eps && price ? eps / price * 100 : null, '%', 'EPS ÷ price per share', 'For information', '', 'Return on the price paid, before dividend.');
    // DuPont: why the return on net worth is what it is
    const nm = dv(Z.profit, Z.sales), at = dv(aSales, eAss), lev = dv(eAss, Z.TNW);
    add('8. Why the return on net worth is what it is (DuPont)', 'Net profit margin × asset turnover × leverage', nm != null && at != null && lev != null ? nm * at * lev * 100 : null, '%', 'Profit ÷ sales × sales ÷ assets × assets ÷ net worth', 'Equals the return on net worth', '', 'A low result comes from a thin margin, slow use of assets, or little borrowing. A high one from too much borrowing is risky.');
    const fmt = r => r.value == null ? 'n.a.' : r.unit === 'x' ? r.value.toFixed(2) + ' x' : r.unit === '%' ? r.value.toFixed(1) + '%' : r.unit === 'days' ? Math.round(r.value) + ' days' : money(r.value);
    const lab3 = { g: 'Good', w: 'Watch', p: 'Poor', '': '' };
    const cnt = { g: 0, w: 0, p: 0 }; rows.forEach(r => { if (r.status) cnt[r.status]++; });
    const tested = cnt.g + cnt.w + cnt.p, score = tested ? Math.round((cnt.g + cnt.w * 0.5) / tested * 100) : 0;
    const verdict = score >= 75 ? 'Healthy' : score >= 50 ? 'Needs attention' : 'Weak';
    let h = '<p class="plain">One sheet of the ratios that show the health of the business, as on <b>' + dmy(Z.date) + '</b> (balance-sheet ratios) and for the financial year to that date (profit ratios, annualised where needed). Good / Watch / Poor follow the usual bank and management norms; they are a general guide and every industry differs, so compare with the same ratios of earlier years.</p>';
    h += '<div class="card"><div class="row" style="display:flex;gap:14px;flex-wrap:wrap;align-items:end"><label>As on date <input type="date" data-hl="date" value="' + esc(Z.date) + '"></label>' +
      '<label>Number of shares <input type="number" step="any" data-hl="shares" value="' + esc(hi.shares) + '" style="width:120px"></label>' +
      '<label>Price per share (₹) <input type="number" step="any" data-hl="price" value="' + esc(hi.price) + '" style="width:120px"></label>' +
      '<label>Number of employees <input type="number" step="any" data-hl="emp" value="' + esc(hi.emp) + '" style="width:100px"></label></div>' +
      '<p class="note">Shares, price and employees are not kept in Tally. Enter them to get EPS, P/E, P/B and the per-employee figures. Intangibles, related-party loans and the yearly instalment are entered in the Bank ratios tab and used here too.</p></div>';
    const g = k => rows.filter(r => r.status === k).map(r => r.name);
    h += kpis([{ label: 'Health score', value: score + ' / 100', sub: verdict, status: score >= 75 ? 'good' : score < 50 ? 'bad' : '' },
      { label: 'Good', value: String(cnt.g), status: 'good' }, { label: 'Watch', value: String(cnt.w) }, { label: 'Poor', value: String(cnt.p), status: cnt.p ? 'bad' : '' },
      { label: 'Current ratio', value: cur == null ? 'n.a.' : cur.toFixed(2) + ' x' }, { label: 'Net profit margin', value: pc(Z.profit, Z.sales) == null ? 'n.a.' : pc(Z.profit, Z.sales).toFixed(1) + '%' }]);
    if (cnt.p) h += '<p class="badc"><b>Needs action:</b> ' + esc(g('p').join('; ')) + '.</p>';
    if (cnt.w) h += '<p class="note"><b>Keep an eye on:</b> ' + esc(g('w').join('; ')) + '.</p>';
    if (cnt.g) h += '<p class="okc"><b>Strong:</b> ' + esc(g('g').join('; ')) + '.</p>';
    h += table({ id: 'healthRatios', title: 'Ratio sheet', total: false, note: 'Score = Good counts 1, Watch counts half, Poor counts nil, over the ratios that have a test. Balance-sheet figures use the ledger balances on the date; the closing stock follows the Bank ratios tab.',
      cols: [{ k: 'group', h: 'Area' }, { k: 'name', h: 'Ratio' }, { k: 'val', h: 'Result' }, { k: 'bench', h: 'Usual benchmark' }, { k: 'st', h: 'Status' }, { k: 'how', h: 'How it is worked out' }, { k: 'meaning', h: 'What it tells you' }],
      rows: rows.map(r => ({ group: r.group, name: r.name, val: fmt(r), bench: r.bench, st: lab3[r.status], how: r.how, meaning: r.meaning, _cls: r.status === 'p' ? 'rowbad' : '' })) });
    h += '<p class="note">If total assets and liabilities differ (see "Balance sheet figures used" in the Bank ratios tab), some ledgers are not in a recognised group or the closing stock is not booked: the ratios then carry that error.</p>';
    return h;
  };

  V.bankrep = R => {
    const m = msodState(); msodDate(m); m.br = m.br || { curMat: '', instalment: '', intang: '', related: '', quasi: false, stock: '' };
    const Z = E.bankRatios(st.M, st.settings, { date: m.date, limit: m.limit, curMat: m.br.curMat, instalment: m.br.instalment, intang: m.br.intang, related: m.br.related, quasi: m.br.quasi, stock: m.br.stock });
    const bin = (k, v, w) => '<input data-br="' + k + '" type="number" step="any" value="' + esc(v == null ? '' : v) + '" style="width:' + (w || 120) + 'px">';
    const fv = r => r.value == null ? 'n.a.' : r.unit === 'x' ? r.value.toFixed(2) + ' x' : r.unit === '%' ? r.value.toFixed(1) + '%' : r.unit === 'days' ? Math.round(r.value) + ' days' : money(r.value);
    let Zp = null, pLbl = '';
    try { const sid = localStorage.getItem(prevKey()) || ''; if (sid && st.PMid !== sid && !st.PMbusy) { st.PMbusy = true; ensurePrev().then(() => { st.PMbusy = false; if (st.tab === 'bankrep') render(); }); } } catch (e) { }
    if (st.PM) { try { Zp = E.bankRatios(st.PM, st.settings, { date: shiftYear(m.date) }); pLbl = st.PM.company; } catch (e) { Zp = null; } }
    else { const im = getImp(); if (im) { Zp = E.ratiosFromFigs(Object.assign({ days: im.days }, im.figs), {}); pLbl = im.label || 'Imported period'; } }
    const pv = nm => Zp ? (Zp.ratios.find(r => r.name === nm) || {}) : {};
    const get = nm => Z.ratios.find(r => r.name.indexOf(nm) === 0) || {};
    const ks = ['Current ratio', 'Total outside liabilities', 'Interest coverage', 'Debt service'].map(get);
    let h = '<p class="plain">Ratios banks look at when they sanction or renew finance. Figures are as on <b>' + dmy(Z.date) + '</b>, from the start of the financial year (' + Z.days + ' days). Annual figures are scaled to 365 days. Change the date on the Input sheet tab.</p>';
    h += kpis(ks.map(r => { const q = pv(r.name); return { label: r.name.replace(/ \(.*\)/, ''), value: fv(r), status: r.ok == null ? undefined : r.ok ? 'good' : 'bad', sub: r.norm + (q.name ? ' · previous ' + fv(q) : '') }; }));
    h += '<div class="card"><h3>Details the books do not show (enter if they apply)</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end">' +
      '<label>Term loan repayable within 12 months (₹) ' + bin('curMat', m.br.curMat) + '</label><label>Term-loan instalments in a year (₹) ' + bin('instalment', m.br.instalment) + '</label>' +
      '<label>Intangible assets / deferred expenses (₹) ' + bin('intang', m.br.intang) + '</label><label>Loans to directors / related parties (₹) ' + bin('related', m.br.related) + '</label>' +
      '<label>Closing stock if different (₹) ' + bin('stock', m.br.stock) + '</label><label><input type="checkbox" data-br="quasi"' + (m.br.quasi ? ' checked' : '') + '> Treat unsecured loans from promoters as net worth</label></div>' +
      '<p class="note">Closing stock used: ' + money(Z.stock) + '. Sanctioned limit for the utilisation figure comes from the MSOD tab or the Input sheet.</p></div>';
    h += table({ id: 'bkRatios', title: 'Ratios for bank finance', total: false, cols: [{ k: 'group', h: 'Group' }, { k: 'name', h: 'Ratio' }, { k: 'val', h: 'Result' }, { k: 'norm', h: 'Usual bank norm' }, { k: 'res', h: 'Meets norm?' }].concat(Zp ? [{ k: 'pv', h: 'Previous: ' + pLbl }, { k: 'pr', h: 'Previous meets norm?' }] : [], [{ k: 'how', h: 'How it is worked out' }]),
      rows: Z.ratios.map(r => { const q = pv(r.name); return { group: r.group, name: r.name, val: fv(r), norm: r.norm, res: r.ok == null ? '' : r.ok ? 'Yes' : 'No', pv: q.name ? fv(q) : '', pr: q.ok == null ? '' : q.ok ? 'Yes' : 'No', how: r.how }; }) });
    const B = Z.B, bs = [['ASSETS', null, 'b'], ['Fixed assets (net)', B.fa], ['Investments', B.invest], ['Stock', Z.stock], ['Debtors', B.debtors], ['Cash and bank', B.cashbank], ['Loans, advances, GST credit and others', B.advances + B.otherCA + B.taxAsset + B.supAdv], ['Total assets', Z.assets, 'b'],
      ['LIABILITIES', null, 'b'], ['Capital and reserves', B.capital], ['Profit of the year to date', Z.profit], ['Term loans (long-term part)', Z.ltDebt], ['Unsecured loans', B.unsecured], ['Term loan due within 12 months', Z.curMat], ['Bank borrowings (CC / OD)', Z.bankBor], ['Creditors', B.creditors], ['Customer advances', B.custAdv], ['GST, provisions and other liabilities', B.taxLiab + B.provisions + B.otherCL], ['Total liabilities', B.capital + Z.profit + Z.TOL, 'b'], ['Difference (should be nil)', Z.gap, 'b'], ['Tangible net worth', Z.TNW, 'b'], ['Current assets', Z.CA, 'b'], ['Current liabilities', Z.CL, 'b']];
    h += table({ id: 'bkBS', title: 'Balance sheet figures used', total: false, note: 'Taken from the ledger balances on the date. A difference means some ledgers are not in a recognised group, or the closing stock is not booked in Tally.', cols: [{ k: 'l', h: 'Particulars' }, { k: 'a', h: 'Amount (₹)', f: 'money', sum: false }], rows: bs.map(x => ({ l: x[0], a: x[1], _cls: x[2] || '' })) });
    const W = Z.wc, tm = W.turnover, t2 = W.tandon2;
    h += table({ id: 'bkWC', title: 'Working capital assessment', total: false, note: 'Turnover method: working capital need is 25% of annual turnover; the bank finances 20% and the owner brings 5%. Second method: the bank finances the working capital gap less 25% from long-term funds.', cols: [{ k: 'l', h: 'Particulars' }, { k: 'a', h: 'Amount (₹)', f: 'money', sum: false }], rows: [
      { l: 'A. Turnover method', _cls: 'b' }, { l: '   Annual sales', a: tm.sales }, { l: '   Working capital need (25%)', a: tm.need }, { l: '   Bank finance (20%)', a: tm.bank, _cls: 'b' }, { l: '   Owner margin (5%)', a: tm.margin },
      { l: 'B. Second method (Tandon)', _cls: 'b' }, { l: '   Current assets', a: t2.ca }, { l: '   Current liabilities other than bank borrowings', a: t2.clOther }, { l: '   Working capital gap', a: t2.gap }, { l: '   Maximum bank finance (75% of current assets − other current liabilities)', a: t2.mpbf, _cls: 'b' },
      { l: 'C. Present position', _cls: 'b' }, { l: '   Bank borrowings now', a: W.used }, { l: '   Sanctioned limit', a: W.limit || null }, { l: '   Limit used %', a: W.utilisation == null ? null : Math.round(W.utilisation * 10) / 10 }] });
    const rows = Z.bankInt.map(r => ({ account: r.account, interest: r.interest, charges: r.charges, avg: r.avgUtilised, rate: r.rate, eff: r.avgUtilised > 0 ? (r.interest + r.charges) / r.avgUtilised * 365 / Z.days * 100 : null, chPct: r.interest ? r.charges / r.interest * 100 : null, sPct: Z.sales ? (r.interest + r.charges) / Z.sales * 100 : null }));
    h += grid(card('Interest paid, account-wise', barH(rows.filter(r => r.interest > 0).map(r => ({ label: r.account, value: r.interest })))), card('Bank charges, account-wise', barH(rows.filter(r => r.charges > 0).map(r => ({ label: r.account, value: r.charges })))));
    h += table({ id: 'bkInt', title: 'Interest, bank charges and effective rate: account-wise', note: 'Effective rate = interest ÷ average amount used during the period, per year. The second rate adds bank charges.', cols: [{ k: 'account', h: 'Bank / loan account' }, { k: 'interest', h: 'Interest paid', f: 'money' }, { k: 'charges', h: 'Bank charges', f: 'money' }, { k: 'avg', h: 'Average amount used', f: 'money', sum: false }, { k: 'rate', h: 'Interest rate % a year', f: 'pct', sum: false }, { k: 'eff', h: 'Rate with charges %', f: 'pct', sum: false }, { k: 'chPct', h: 'Charges as % of interest', f: 'pct', sum: false }, { k: 'sPct', h: 'Interest + charges as % of sales', f: 'pct', sum: false }], rows });
    h += '<p class="note">Overall effective average rate: <b>' + (Z.eff == null ? 'not available' : Z.eff.toFixed(2) + '% a year') + '</b> on an average of ' + short(Z.avgUsed) + ' borrowed. The MSOD (drawing power) statement is on the next tab.</p>';
    return h;
  };

  // ------------------------------------------------------------ CMA data
  function cmaState(m) { if (!m.cma) m.cma = { growth: 10, basis: 'ly', method: 'tandon2', tax: '', tlRate: '', cashLevel: '', sm: 25, dm: 40, cut: 90, rates: {}, yr: {}, ov: {}, baseOv: {} }; const c = m.cma; ['rates', 'yr', 'ov', 'baseOv'].forEach(k => { if (!c[k]) c[k] = {}; }); return c; }
  function cmaRun(m) {
    const c = cmaState(m), S = st.settings, date = m.date;
    const fyS = E.fyOf(date, +(S.fyStartMonth || 4)).from, lyEnd = E.addDays(fyS, -1);
    let src = '', base = null, lyNote = '';
    if (st.PM) { const e = lyEnd > st.PM.maxDate ? st.PM.maxDate : lyEnd; try { base = Object.assign({}, E.figsFromBooks(st.PM, S, e).figs); src = 'Tally data of ' + st.PM.company + ' as on ' + dmy(e); } catch (x) { base = null; } }
    if (!base) { const im = getImp(); if (im) { base = Object.assign({}, im.figs); src = 'Imported figures: ' + (im.label || 'previous period'); } }
    const yo = c.baseOv || {}; if (base) Object.keys(yo).forEach(k => { if (yo[k] !== '' && yo[k] != null) base[k] = +yo[k]; });
    const cur = E.figsFromBooks(st.M, S, date);
    let ltd = null; if (st.PM) { try { ltd = E.bankRatios(st.PM, S, { date: shiftYear(date) }).sales; } catch (x) { } }
    const y0 = +lyEnd.slice(0, 4) - (+lyEnd.slice(5, 7) >= (+(S.fyStartMonth || 4)) ? 0 : 1), lab = k => { const y = y0 + k; return y + '-' + String((y + 1) % 100).padStart(2, '0'); };
    if (!base) return { none: true, cur, lab, date, lyEnd };
    const A = { base, growth: c.growth, basis: c.basis, method: c.method, tax: c.tax, tlRate: c.tlRate, cashLevel: c.cashLevel, sm: c.sm, dm: c.dm, cut: c.cut, rates: c.rates, yr: c.yr, ov: c.ov, ytd: { sales: cur.figs.sales, days: cur.days } };
    const X = E.cma(A);
    return { X, cur, src, ltd, lab, date, lyEnd, base };
  }
  const cmaYearNames = (lab) => ['Last year (actual) ' + lab(0), 'Current year (estimate) ' + lab(1), 'Projected ' + lab(2), 'Projected ' + lab(3), 'Projected ' + lab(4), 'Projected ' + lab(5)];
  function V_cma_html(m, Q) {
    const c = cmaState(m), X = Q.X, cols = X.cols, nm = cmaYearNames(Q.lab);
    const fm = v => v == null || !isFinite(v) ? '' : money(v), f2 = v => v == null || !isFinite(v) ? 'n.a.' : v.toFixed(2), f1 = v => v == null || !isFinite(v) ? 'n.a.' : v.toFixed(1), fd = v => v == null || !isFinite(v) ? 'n.a.' : Math.round(v) + ' d';
    const head = '<tr><th>Particulars (₹)</th>' + nm.map(n => '<th class="n">' + esc(n) + '</th>').join('') + '</tr>';
    const row = (label, key, fmt, ovr, cls) => '<tr' + (cls ? ' class="' + cls + '"' : '') + '><td>' + esc(label) + '</td>' + cols.map((cl, i) => {
      const v = cl[key]; if (ovr && i > 0) return '<td class="n"><input data-cov="' + key + '|' + i + '" type="number" step="any" value="' + (v == null ? '' : Math.round(v)) + '" style="width:112px;text-align:right' + (cl.man && cl.man[key] ? ';background:#fff3c4' : '') + '"></td>';
      return '<td class="n">' + (fmt || fm)(v) + '</td>'; }).join('') + '</tr>';
    const tab = (title, note, rows) => '<div class="card"><h3>' + esc(title) + '</h3>' + (note ? '<p class="note">' + note + '</p>' : '') + '<div class="tw"><table class="plain"><thead>' + head + '</thead><tbody>' + rows + '</tbody></table></div></div>';
    const ok = (v, test, fmt) => v == null || !isFinite(v) ? 'n.a.' : '<span class="' + (test(v) ? 'okc' : 'badc') + '">' + fmt(v) + '</span>';
    let h = '';
    // P&L
    h += tab('Operating statement (profit and loss projection)', 'Yellow cells are figures you changed by hand. Everything below them recalculates.',
      row('Sales (net of GST)', 'sales', fm, true, 'b') + row('Growth over the previous year %', 'growth', f1) + row('Cost of goods sold (material used)', 'cogs', fm, true) + row('Gross profit', 'gp', fm, false, 'b') + row('Gross profit %', 'gpm', f1) +
      row('Other expenses (without depreciation and interest)', 'exp', fm, true) + row('Other income', 'otherInc', fm, true) + row('EBITDA', 'ebitda', fm, false, 'b') + row('Depreciation', 'dep', fm, true) + row('Interest', 'interest', fm, true) + row('Profit before tax', 'pbt', fm, false, 'b') + row('Tax', 'tax', fm) + row('Net profit (after tax)', 'pat', fm, false, 'b') + row('Net profit %', 'npm', f1));
    // balance sheet
    h += tab('Balance sheet projection', 'Bank borrowing is the balancing figure: what the business needs from the bank after its own funds. If the business has surplus funds, the surplus shows as cash.',
      '<tr class="b"><td colspan="7">LIABILITIES</td></tr>' + row('Capital and reserves (net worth)', 'nw') + row('Term loans', 'tl') + row('Unsecured loans', 'un') + row('Bank borrowing needed (CC / OD)', 'cc', fm, false, 'b') + row('Creditors', 'creditors', fm, true) + row('Other current liabilities', 'ocl') + row('Total liabilities', 'totalLiab', fm, false, 'b') +
      '<tr class="b"><td colspan="7">ASSETS</td></tr>' + row('Fixed assets (net)', 'fa') + row('Closing stock', 'stock', fm, true) + row('Debtors', 'debtors', fm, true) + row('Cash and bank', 'cash', fm, true) + row('Other current assets', 'otherCA') + row('Total assets', 'totalAssets', fm, false, 'b') + row('Difference (should be nil)', 'diff'));
    // holding periods
    const chk = (cl, a, b) => cl[a] == null ? 'n.a.' : (Math.abs(cl[a] - cl[b]) < 0.6 ? '<span class="okc">' + Math.round(cl[b]) + ' d ✓</span>' : '<span class="badc">' + Math.round(cl[b]) + ' d (set ' + Math.round(cl[a]) + ')</span>');
    const hp = (label, setK, chkK) => '<tr><td>' + label + '</td>' + cols.map(cl => '<td class="n">' + (cl[setK] == null ? 'n.a.' : Math.round(cl[setK]) + ' d') + '</td>').join('') + '</tr><tr><td>&nbsp;&nbsp;found again from the projected statement</td>' + cols.map(cl => '<td class="n">' + chk(cl, setK, chkK) + '</td>').join('') + '</tr>';
    h += tab('Holding periods matched in every year', 'The stock, debtors and creditors of each year are worked out from these periods, so the periods stay the same in every year. A tick means the period found again from the projected balance sheet equals the period set. A figure changed by hand breaks the match and is shown in red.',
      hp('Stock holding period (days of cost of goods sold)', 'stockDays', 'chkStock') + hp('Debtors realisable period (days of sales)', 'debDays', 'chkDeb') + hp('Creditors payment period (days of purchases)', 'credDays', 'chkCred'));
    // working capital assessment
    h += tab('Working capital assessment and bank finance', 'First four lines follow the model sheet. Method I: bank finances 75% of the working capital gap. Method II: 75% of current assets less other current liabilities. Turnover method: 20% of sales. The method you choose above sets the limit proposed.',
      row('Stock', 'stock') + row('Debtors', 'debtors') + row('Less: creditors', 'creditors') + row('Working capital gap (stock + debtors − creditors)', 'wcGapTrade', fm, false, 'b') +
      row('Total current assets', 'CA') + row('Current liabilities other than bank borrowing', 'CLother') + row('Working capital gap (all current assets)', 'gap', fm, false, 'b') + row('Bank finance, Method I (Tandon)', 'mpbf1') + row('Bank finance, Method II (Tandon)', 'mpbf2') + row('Bank finance, turnover method (20% of sales)', 'mpbfT') +
      row('Limit proposed (method chosen)', 'assessed', fm, false, 'b') + row('Bank borrowing the business needs', 'ccNeed') + row('Own funds to be brought in (shortfall)', 'ownFundShort'));
    // DP
    h += tab('Drawing power in each year', 'Drawing power = stock after margin + eligible debtors after margin. Debtors older than the cut-off are left out in proportion to the debtors period: if the period is 120 days and the cut-off is 90, three-quarters of the debtors count.',
      row('Stock', 'stock') + row('Less: margin on stock', 'dpStockLess') + row('Net stock eligible', 'dpStock', fm, false, 'b') + row('Debtors', 'debtors') + row('Debtors counted (up to ' + c.cut + ' days)', 'debEligible') + row('Less: margin on debtors', 'dpDebLess') + row('Net debtors eligible', 'dpDeb', fm, false, 'b') +
      row('DRAWING POWER', 'dp', fm, false, 'b') + row('Limit proposed', 'limit') + row('Drawing power allowed (lower of the two)', 'dpAllowed', fm, false, 'b') + row('Bank borrowing the business needs', 'ccNeed') + row('Headroom / (shortfall)', 'dpHead', fm, false, 'b'));
    // DSCR
    h += tab('Debt service coverage', 'DSCR = (net profit + depreciation + interest) ÷ (interest + term-loan instalment). The model sheet shows (net profit + interest) ÷ interest, which is the interest coverage line below.',
      row('Net profit (after tax)', 'pat') + row('Depreciation', 'dep') + row('Interest', 'interest') + row('Cash available for debt service', 'cads') + row('Term-loan instalment', 'repay') + row('DSCR', 'dscrS', (v) => v) + row('Interest coverage (net profit + tax + interest) ÷ interest', 'icrS', (v) => v));
    // ratios vs norms
    h += tab('Ratios against bank norms', 'Green meets the usual norm, red does not.',
      row('Current ratio (norm 1.33 or more)', 'crS') + row('Quick ratio (norm 1.00 or more)', 'qrS') + row('TOL / TNW (norm 3.00 or less)', 'tolS') + row('Debt / equity (norm 2.00 or less)', 'deS') + row('DSCR (norm 1.25 or more)', 'dscrS') + row('Interest coverage (norm 2.00 or more)', 'icrS') + row('Net profit % (should be positive)', 'npmS') + row('Return on capital employed %', 'roceS') + row('Net working capital (should be positive)', 'nwcS') + row('Norms not met', 'failS', (v) => v));
    return h;
  }
  V.cma = R => {
    const m = msodState(); msodDate(m); const c = cmaState(m);
    try { const sid = localStorage.getItem(prevKey()) || ''; if (sid && st.PMid !== sid && !st.PMbusy) { st.PMbusy = true; ensurePrev().then(() => { st.PMbusy = false; if (st.tab === 'cma') render(); }); } } catch (e) { }
    const Q = cmaRun(m);
    let h = '<p class="plain">Credit Monitoring Arrangement (CMA) data for the bank: last year, this year\'s estimate and the next four years. Sales grow by the percentage you set, and the stock, debtors and creditors periods stay the same in every year, so the projected figures are consistent. Every figure can be changed by hand.</p>';
    h += prevCard();
    if (Q.none) return h + '<div class="card"><h3>Last year\'s balance sheet is needed</h3><p>Import last year\'s balance sheet and profit and loss account above (Excel or CSV), or link last year\'s Tally data. The CMA is built from it.</p>' +
      '<p class="note">Current year so far (to ' + dmy(Q.date) + '): sales ' + money(Q.cur.figs.sales) + '.</p></div>';
    const X = Q.X, cols = X.cols;
    // decorate for display
    cols.forEach(cl => { cl.dpStockLess = -(cl.stock - cl.dpStock); cl.dpDebLess = -(cl.debEligible - cl.dpDeb); cl.cads = cl.pat + cl.dep + cl.interest; cl.dscrS = cl.dscr == null ? 'n.a.' : '<span class="' + (cl.dscr >= 1.25 ? 'okc' : 'badc') + '">' + cl.dscr.toFixed(2) + '</span>'; cl.icrS = cl.icr == null ? 'n.a.' : '<span class="' + (cl.icr >= 2 ? 'okc' : 'badc') + '">' + cl.icr.toFixed(2) + '</span>';
      const t = (v, ok, d) => v == null || !isFinite(v) ? 'n.a.' : '<span class="' + (ok ? 'okc' : 'badc') + '">' + v.toFixed(d == null ? 2 : d) + '</span>';
      cl.crS = t(cl.cr, cl.cr >= 1.33); cl.qrS = t(cl.qr, cl.qr >= 1); cl.tolS = t(cl.tol, cl.tol != null && cl.tol >= 0 && cl.tol <= 3); cl.deS = t(cl.de, cl.de != null && cl.de >= 0 && cl.de <= 2); cl.npmS = t(cl.npm, cl.npm > 0, 1); cl.roceS = cl.roce == null ? 'n.a.' : cl.roce.toFixed(1); cl.nwcS = '<span class="' + (cl.nwc > 0 ? 'okc' : 'badc') + '">' + money(cl.nwc) + '</span>';
      cl.fail = [cl.cr >= 1.33, cl.qr >= 1, cl.tol != null && cl.tol >= 0 && cl.tol <= 3, cl.de == null || (cl.de >= 0 && cl.de <= 2), cl.dscr == null || cl.dscr >= 1.25, cl.icr == null || cl.icr >= 2, cl.npm > 0, cl.nwc > 0].filter(x => !x).length; cl.failS = cl.fail ? '<span class="badc">' + cl.fail + '</span>' : '<span class="okc">None</span>'; });
    const sn = X.salesNote, cur = Q.cur;
    const ytdG = Q.ltd ? (cur.figs.sales / Q.ltd - 1) * 100 : null;
    h += kpis([{ label: 'Last year sales', value: short(cols[0].sales), sub: Q.src }, { label: 'This year (estimate)', value: short(cols[1].sales), sub: 'growth ' + pct(cols[1].growth) }, { label: 'Sales to ' + dmy(Q.date), value: short(cur.figs.sales), sub: cur.days + ' days' + (ytdG != null ? ' · ' + pct(ytdG) + ' against the same days last year' : '') },
      { label: 'Limit proposed, this year', value: short(cols[1].limit), sub: 'drawing power ' + short(cols[1].dp) }, { label: 'Norms not met, this year', value: String(cols[1].fail), status: cols[1].fail ? 'bad' : 'good' }]);
    if (X.gap) h += '<p class="note">Last year\'s balance sheet differs by ' + money(X.gap) + ' (assets against liabilities). The difference is carried in other current ' + (X.gap > 0 ? 'liabilities' : 'assets') + ' so the projection starts balanced. Correct the figures below if it is a missing item.</p>';
    // assumptions
    const gi = (k, v, w, ph) => '<input data-cg="' + k + '" type="number" step="any" value="' + esc(v == null ? '' : v) + '" placeholder="' + esc(ph == null ? '' : ph) + '" style="width:' + (w || 80) + 'px">';
    const T = X.T, rt = k => (c.rates[k] == null || c.rates[k] === '') ? '' : c.rates[k];
    h += '<div class="card"><h3>Assumptions</h3><div class="form" style="display:flex;flex-wrap:wrap;gap:12px;align-items:end">' +
      '<label>Sales growth every year % ' + gi('growth', c.growth, 70) + '</label><button class="btn mini2" id="cgApply">Use for all years</button>' +
      '<label>Current-year sales based on <select data-cg="basis"><option value="ly"' + (c.basis === 'ly' ? ' selected' : '') + '>Last year + growth</option><option value="ytd"' + (c.basis === 'ytd' ? ' selected' : '') + '>This year so far, for the full year</option><option value="lower"' + (c.basis === 'lower' ? ' selected' : '') + '>Lower of the two</option><option value="higher"' + (c.basis === 'higher' ? ' selected' : '') + '>Higher of the two</option></select></label>' +
      '<label>Bank finance method <select data-cg="method"><option value="tandon2"' + (c.method === 'tandon2' ? ' selected' : '') + '>Method II (Tandon)</option><option value="tandon1"' + (c.method === 'tandon1' ? ' selected' : '') + '>Method I (Tandon)</option><option value="turnover"' + (c.method === 'turnover' ? ' selected' : '') + '>Turnover method (20%)</option></select></label>' +
      '<label>Tax % ' + gi('tax', c.tax, 60, '0') + '</label><label>Interest rate, working capital % ' + gi('ccRate', rt('ccRate'), 70, T.ccRate) + '</label><label>Interest rate, term loan % ' + gi('tlRate', c.tlRate, 70, X.tlRate) + '</label><label>Cash kept (₹) ' + gi('cashLevel', c.cashLevel, 110, Math.round(X.cashLevel)) + '</label>' +
      '<label>Margin on stock % ' + gi('sm', c.sm, 60) + '</label><label>Margin on debtors % ' + gi('dm', c.dm, 60) + '</label><label>Debtors counted up to (days) ' + gi('cut', c.cut, 60) + '</label></div>' +
      '<p class="note">' + (sn ? 'Current year: last year + growth gives ' + money(sn.lastYearPlus) + '; this year so far, for the full year, gives ' + money(sn.annualised) + '. ' : '') + 'Interest and tax are worked out by the program; type your own rates here. The business is assumed to keep all its profit, so enter the drawings or dividend and the capital spending below if they apply.</p>';
    const YK = [['growth', 'Sales growth %'], ['stockDays', 'Stock holding period (days)'], ['debDays', 'Debtors realisable period (days)'], ['credDays', 'Creditors payment period (days)'], ['cogsPct', 'Material used as % of sales'], ['expPct', 'Other expenses as % of sales'], ['incPct', 'Other income as % of sales'], ['depRate', 'Depreciation % of opening fixed assets'], ['capex', 'New fixed assets bought (₹)'], ['repay', 'Term-loan instalments paid (₹)'], ['drawings', 'Drawings / dividend (₹)'], ['newCap', 'Fresh capital brought in (₹)']];
    const dflt = { growth: c.growth, stockDays: T.stockDays, debDays: T.debDays, credDays: T.credDays, cogsPct: T.cogsPct, expPct: T.expPct, incPct: T.incPct, depRate: T.depRate, capex: 0, repay: 0, drawings: 0, newCap: 0 };
    h += '<div class="tw"><table class="plain"><thead><tr><th>Change for a particular year (leave empty to use the default)</th>' + [1, 2, 3, 4, 5].map(i => '<th class="n">' + esc(cmaYearNames(Q.lab)[i]) + '</th>').join('') + '</tr></thead><tbody>' +
      YK.map(([k, l]) => '<tr><td>' + esc(l) + '</td>' + [1, 2, 3, 4, 5].map(i => '<td class="n"><input data-cy="' + k + '|' + i + '" type="number" step="any" value="' + esc((c.yr[k] && c.yr[k][i] != null) ? c.yr[k][i] : '') + '" placeholder="' + (Math.round(dflt[k] * 10) / 10) + '" style="width:105px"></td>').join('') + '</tr>').join('') + '</tbody></table></div>' +
      '<p><button class="btn" id="cgClear">Clear all my changes</button> <button class="btn primary" id="cmaXl">Download CMA workbook (Excel)</button></p></div>';
    // last-year figures (editable)
    h += '<div class="card"><h3>Last year\'s figures used as the starting point</h3><p class="note">Source: ' + esc(Q.src) + '. Change any figure if it is wrong or missing; the change applies to this CMA only.</p><div class="tw"><table class="plain"><tbody>' +
      IMPKEYS.map(([k, l]) => '<tr><td>' + esc(l) + '</td><td class="n"><input data-cb="' + k + '" type="number" step="any" value="' + (Q.base[k] == null ? '' : Math.round(Q.base[k])) + '" style="width:140px' + (c.baseOv[k] != null && c.baseOv[k] !== '' ? ';background:#fff3c4' : '') + '"></td></tr>').join('') + '</tbody></table></div></div>';
    h += V_cma_html(m, Q);
    h += cmaFormsHtml(Q);
    h += grid(card('Sales and net profit', cols_chart2(cols, Q)), card('Bank borrowing needed, limit proposed and drawing power', cols3(cols, Q)));
    st.cmaQ = Q;
    return h;
  };
  function cols_chart2(cols, Q) { const nm = cmaYearNames(Q.lab).map(x => x.replace(/^(Last year \(actual\)|Current year \(estimate\)|Projected) /, '')); return cols_fn(nm, [{ name: 'Sales', values: cols.map(c => c.sales), color: COLORS[2] }, { name: 'Net profit', values: cols.map(c => c.pat), color: COLORS[0] }]); }
  function cols3(cols, Q) { const nm = cmaYearNames(Q.lab).map(x => x.replace(/^(Last year \(actual\)|Current year \(estimate\)|Projected) /, '')); return cols_fn(nm, [{ name: 'Bank borrowing needed', values: cols.map(c => c.ccNeed), color: COLORS[1] }, { name: 'Limit proposed', values: cols.map(c => c.limit), color: COLORS[2] }, { name: 'Drawing power', values: cols.map(c => c.dp), color: COLORS[0] }]); }
  function cols_fn(labels, series) { return cols(labels, series, { catLabel: x => x }); }
  function cmaWorkbook() {
    const Q = st.cmaQ; if (!Q || !Q.X) return alert('Open the CMA tab with last year\'s figures first.');
    const cols = Q.X.cols, nm = cmaYearNames(Q.lab), m = msodState(), c = cmaState(m);
    const R = (label, key, f) => [label].concat(cols.map(cl => cl[key] == null ? '' : (f ? f(cl[key]) : Math.round(cl[key]))));
    const H = ['Particulars'].concat(nm), co = st.M.company;
    const t = (n, rows, note) => ({ name: n, rows: [[co + ' - ' + n], [note || ('As on ' + dmy(Q.date))], H].concat(rows), headRow: 2, totals: [] });
    const r1 = v => Math.round(v * 100) / 100;
    const sheets = [];
    sheets.push({ name: 'Summary', rows: [['CMA data - ' + co], ['As on ' + dmy(Q.date)], [], ['Basis of last year', Q.src], ['Sales growth % each year', c.growth], ['Current-year sales based on', { ly: 'Last year + growth', ytd: 'This year so far, annualised', lower: 'Lower of the two', higher: 'Higher of the two' }[c.basis]], ['Bank finance method', { tandon1: 'Method I (Tandon)', tandon2: 'Method II (Tandon)', turnover: 'Turnover method 20%' }[c.method]], ['Margin on stock %', c.sm], ['Margin on debtors %', c.dm], ['Debtors counted up to (days)', c.cut], [], ['Sheets: P&L Projection, Balance Sheet, DSCR, WC Assessment, Holding Periods, Drawing Power, Ratios, then the bank format: Form II to VI, Fin Indicators, Bank Limit, Key Financial, Net Worth']], headRow: 0, totals: [] });
    sheets.push(t('P&L Projection', [R('Sales', 'sales'), R('Growth %', 'growth', r1), R('COGS', 'cogs'), R('Gross Profit', 'gp'), R('Other expenses', 'exp'), R('Other income', 'otherInc'), R('EBITDA', 'ebitda'), R('Depreciation', 'dep'), R('Interest', 'interest'), R('Profit before tax', 'pbt'), R('Tax', 'tax'), R('Net Profit', 'pat')]));
    sheets.push(t('Balance Sheet', [['LIABILITIES'], R('Capital', 'nw'), R('Term loans', 'tl'), R('Unsecured loans', 'un'), R('CC Limit (borrowing)', 'cc'), R('Creditors', 'creditors'), R('Other current liabilities', 'ocl'), R('Total liabilities', 'totalLiab'), ['ASSETS'], R('Fixed assets', 'fa'), R('Closing Stock', 'stock'), R('Debtors', 'debtors'), R('Cash', 'cash'), R('Other current assets', 'otherCA'), R('Total assets', 'totalAssets')]));
    sheets.push(t('DSCR', [R('Net Profit', 'pat'), R('Depreciation', 'dep'), R('Interest on CC', 'interest'), R('Instalment', 'repay'), R('DSCR', 'dscr', r1), R('Interest coverage', 'icr', r1)]));
    sheets.push(t('WC Assessment', [R('Stock', 'stock'), R('Debtors', 'debtors'), R('Creditors', 'creditors'), R('Working Capital Gap', 'wcGapTrade'), R('Current assets', 'CA'), R('Current liabilities (excl. bank)', 'CLother'), R('Method I bank finance', 'mpbf1'), R('Method II bank finance', 'mpbf2'), R('Turnover method (20%)', 'mpbfT'), R('Limit proposed', 'assessed'), R('Bank borrowing needed', 'ccNeed'), R('Own funds shortfall', 'ownFundShort')]));
    sheets.push(t('Holding Periods', [R('Stock holding period (days)', 'stockDays', r1), R('Debtors realisable period (days)', 'debDays', r1), R('Creditors payment period (days)', 'credDays', r1), R('Check: stock days from statement', 'chkStock', r1), R('Check: debtor days from statement', 'chkDeb', r1), R('Check: creditor days from statement', 'chkCred', r1)]));
    sheets.push(t('Drawing Power', [R('Stock', 'stock'), R('Net stock eligible', 'dpStock'), R('Debtors', 'debtors'), R('Debtors counted', 'debEligible'), R('Net debtors eligible', 'dpDeb'), R('Drawing power', 'dp'), R('Limit proposed', 'limit'), R('Drawing power allowed', 'dpAllowed'), R('Bank borrowing needed', 'ccNeed'), R('Headroom / (shortfall)', 'dpHead')]));
    sheets.push(t('Ratios', [R('Current ratio', 'cr', r1), R('Quick ratio', 'qr', r1), R('TOL / TNW', 'tol', r1), R('Debt / equity', 'de', r1), R('DSCR', 'dscr', r1), R('Interest coverage', 'icr', r1), R('Net profit %', 'npm', r1), R('Gross profit %', 'gpm', r1), R('Return on capital employed %', 'roce', r1), R('Net working capital', 'nwc')]));
    cmaFormSheets(Q).forEach(x => sheets.push(x));
    download(XLSX.workbook(sheets), 'CMA data - ' + (co || 'Tally').replace(/[^A-Za-z0-9 _-]+/g, '').trim().slice(0, 40) + ' ' + Q.date + '.xlsx');
  }
  // ------------------------------------------------------------ CMA in the bank's own format (Forms II to VI, financial indicators), amounts in lakhs
  function cmaForms(Q) {
    const cols = Q.X.cols, P = i => cols[i - 1];
    const R = (label, fn, o) => ({ label, f: (o && o.f) || 'L', b: !!(o && o.b), v: cols.map((c, i) => { const x = fn(c, i); return x == null || !isFinite(x) ? null : x; }) });
    const Hd = label => ({ label, head: true });
    const dv = (a, b) => b ? a / b : null, pc = (a, b) => b ? a / b * 100 : null;
    const tcl = c => c.cc + c.CLother, tol = c => tcl(c) + (c.tl - c.curMat) + c.un, ttw = c => c.nw, pbdit = c => c.pbt + c.interest + c.dep, opbi = c => c.sales - c.cogs - c.dep - c.exp;
    const F = [];
    F.push({ id: 'f2', name: 'Form II', title: 'Form II - Operating statement (profit and loss account)', rows: [
      Hd('INCOME'), R('Net sales (revenue from operations, net of GST)', c => c.sales, { b: 1 }), R('% rise (+) or fall (-) in net sales over the previous year', (c, i) => i ? pc(c.sales - P(i).sales, P(i).sales) : null, { f: 'p' }),
      Hd('COST OF SALES'), R('Raw material / goods consumed (opening stock + purchases - closing stock)', c => c.cogs), R('Depreciation', c => c.dep), R('Total cost of sales', c => c.cogs + c.dep, { b: 1 }),
      R('Gross profit (after depreciation)', c => c.sales - c.cogs - c.dep, { b: 1 }), R('Gross profit %', c => pc(c.sales - c.cogs - c.dep, c.sales), { f: 'p' }),
      R('Selling, general and administration and other expenses', c => c.exp), R('Operating profit before interest', opbi, { b: 1 }),
      R('Interest and bank charges', c => c.interest), R('   of which interest on working capital (CC / OD)', c => c.interestCC || (c.i === 0 ? c.interest : 0)), R('   of which interest on term loan', c => c.interestTL || 0),
      R('Operating profit after interest', c => opbi(c) - c.interest, { b: 1 }), R('Add: other non-operating income', c => c.otherInc), R('Profit / (loss) before tax', c => c.pbt, { b: 1 }), R('PBT %', c => pc(c.pbt, c.sales), { f: 'p' }),
      R('Provision for taxes', c => c.tax), R('Net profit / (loss) after tax', c => c.pat, { b: 1 }), R('Net profit %', c => pc(c.pat, c.sales), { f: 'p' }),
      R('Dividend / drawings', c => c.drawings || 0), R('Retained profit', c => c.pat - (c.drawings || 0), { b: 1 }), R('Cash accruals (net profit + depreciation)', c => c.pat + c.dep, { b: 1 }),
      R('PBDIT (profit before depreciation, interest and tax)', pbdit), R('PBDIT %', c => pc(pbdit(c), c.sales), { f: 'p' })] });
    F.push({ id: 'f3', name: 'Form III', title: 'Form III - Analysis of balance sheet', rows: [
      Hd('LIABILITIES - CURRENT LIABILITIES'), R('1. Short-term borrowings from banks (cash credit / overdraft)', c => c.cc, { b: 1 }), R('2. Sundry creditors (goods)', c => c.creditors), R('3. Other current liabilities and provisions', c => c.ocl), R('4. Instalments of term loans due within one year', c => c.curMat),
      R('5. TOTAL CURRENT LIABILITIES', tcl, { b: 1 }), Hd('TERM LIABILITIES'), R('6. Term loans (excluding instalments due within one year)', c => c.tl - c.curMat), R('7. Unsecured loans', c => c.un), R('8. TOTAL TERM LIABILITIES', c => c.tl - c.curMat + c.un, { b: 1 }),
      R('9. TOTAL OUTSIDE LIABILITIES (5 + 8)', tol, { b: 1 }), Hd('NET WORTH'), R('10. Net worth (capital and reserves)', c => c.nw, { b: 1 }), R('11. TOTAL LIABILITIES (9 + 10)', c => tol(c) + c.nw, { b: 1 }),
      Hd('ASSETS - CURRENT ASSETS'), R('12. Cash and bank balances', c => c.cash), R('13. Receivables (debtors)', c => c.debtors), R('14. Inventory (stock)', c => c.stock), R('15. Other current assets (advances, deposits, taxes)', c => c.otherCA), R('16. TOTAL CURRENT ASSETS', c => c.CA, { b: 1 }),
      Hd('FIXED ASSETS'), R('17. Net block of fixed assets', c => c.fa, { b: 1 }), R('18. TOTAL ASSETS (16 + 17)', c => c.totalAssets, { b: 1 }), R('Difference (should be nil)', c => c.totalAssets - (tol(c) + c.nw)),
      R('19. Tangible net worth', ttw, { b: 1 }), R('20. Net working capital (current assets - current liabilities)', c => c.CA - tcl(c), { b: 1 }), R('21. Current ratio', c => dv(c.CA, tcl(c)), { f: 'x' }), R('22. Total outside liabilities / tangible net worth', c => c.nw > 0 ? tol(c) / c.nw : null, { f: 'x' }), R('23. Total term liabilities / tangible net worth', c => c.nw > 0 ? (c.tl - c.curMat + c.un) / c.nw : null, { f: 'x' })] });
    F.push({ id: 'f4', name: 'Form IV', title: 'Form IV - Comparative statement of current assets and current liabilities', rows: [
      Hd('I. CURRENT ASSETS'), R('1. Raw materials / stock: amount', c => c.stock, { b: 1 }), R('    months\' consumption', c => c.cogs ? c.stock / (c.cogs / 12) : null, { f: 'x' }),
      R('2. Receivables: amount', c => c.debtors, { b: 1 }), R('    months\' domestic sales', c => c.sales ? c.debtors / (c.sales / 12) : null, { f: 'x' }),
      R('3. Cash and bank balances', c => c.cash), R('4. Other current assets', c => c.otherCA), R('5. TOTAL CURRENT ASSETS', c => c.CA, { b: 1 }),
      Hd('II. CURRENT LIABILITIES (other than bank borrowing for working capital)'), R('6. Creditors for purchases: amount', c => c.creditors, { b: 1 }), R('    months\' purchases', c => c.purchases ? c.creditors / (c.purchases / 12) : null, { f: 'x' }),
      R('7. Other current liabilities and provisions', c => c.ocl), R('8. Instalments of term loans due within one year', c => c.curMat), R('9. TOTAL (other than bank borrowing)', c => c.CLother, { b: 1 })] });
    F.push({ id: 'f5', name: 'Form V', title: 'Form V - Computation of assessed bank finance for working capital', rows: [
      Hd('ASSESSED BANK FINANCE'), R('1. Total current assets', c => c.CA), R('2. Other current liabilities (other than bank borrowing)', c => c.CLother), R('3. Working capital gap (1 - 2)', c => c.gap, { b: 1 }),
      R('4. Minimum net working capital (25% of current assets)', c => 0.25 * c.CA), R('5. Item 3 minus item 4 (Method I is 75% of item 3)', c => c.gap - 0.25 * c.CA), R('   Method I: 75% of the working capital gap', c => c.mpbf1), R('   Method II: 75% of current assets less other current liabilities', c => c.mpbf2), R('   Turnover method: 20% of sales', c => c.mpbfT),
      R('6. ASSESSED BANK FINANCE (method chosen)', c => c.assessed, { b: 1 }), R('7. Bank borrowing the business needs', c => c.ccNeed), R('8. Net working capital to total current assets %', c => pc(c.CA - tcl(c), c.CA), { f: 'p' }), R('9. Bank finance to total current assets %', c => pc(c.assessed, c.CA), { f: 'p' }),
      R('10. Sundry creditors to total current assets %', c => pc(c.creditors, c.CA), { f: 'p' }), R('11. Other current liabilities to total current assets %', c => pc(c.CLother - c.creditors, c.CA), { f: 'p' }),
      R('12. Inventory to net sales (days)', c => pc(c.stock, c.sales) == null ? null : c.stock / c.sales * 365, { f: 'd' }), R('13. Receivables to net sales (days)', c => c.sales ? c.debtors / c.sales * 365 : null, { f: 'd' }), R('14. Sundry creditors to purchases (days)', c => c.purchases ? c.creditors / c.purchases * 365 : null, { f: 'd' })] });
    const up = (c, i, f) => i ? f(c, P(i)) : null;
    F.push({ id: 'f6', name: 'Form VI', title: 'Form VI - Fund flow statement', note: 'Worked from the change in each balance between two years, so the first column (last year, actual) is blank.', rows: [
      Hd('1. SOURCES'), R('a) Net profit (after tax)', c => c.pat), R('b) Depreciation', c => c.dep), R('c) Increase in capital', c => c.newCap || 0), R('d) Increase in term liabilities', (c, i) => up(c, i, (c, p) => Math.max(0, c.tl + c.un - p.tl - p.un)), {}),
      R('e) TOTAL SOURCES', (c, i) => up(c, i, (c, p) => c.pat + c.dep + (c.newCap || 0) + Math.max(0, c.tl + c.un - p.tl - p.un)), { b: 1 }),
      Hd('2. USES'), R('a) Decrease in term liabilities (repayments)', (c, i) => up(c, i, (c, p) => Math.max(0, p.tl + p.un - c.tl - c.un))), R('b) Increase in fixed assets (new purchases)', c => c.capex || 0), R('c) Dividend / drawings', c => c.drawings || 0),
      R('d) TOTAL USES', (c, i) => up(c, i, (c, p) => Math.max(0, p.tl + p.un - c.tl - c.un) + (c.capex || 0) + (c.drawings || 0)), { b: 1 }),
      R('3. Long-term surplus / (deficit)', (c, i) => up(c, i, (c, p) => c.pat + c.dep + (c.newCap || 0) + Math.max(0, c.tl + c.un - p.tl - p.un) - Math.max(0, p.tl + p.un - c.tl - c.un) - (c.capex || 0) - (c.drawings || 0)), { b: 1 }),
      R('4. Increase / (decrease) in current assets', (c, i) => up(c, i, (c, p) => c.CA - p.CA)), R('5. Increase / (decrease) in current liabilities other than bank borrowing', (c, i) => up(c, i, (c, p) => c.CLother - p.CLother)), R('6. Increase / (decrease) in working capital gap (4 - 5)', (c, i) => up(c, i, (c, p) => (c.CA - p.CA) - (c.CLother - p.CLother)), { b: 1 }),
      R('7. Net surplus (+) / deficit (-) (3 - 6)', (c, i) => up(c, i, (c, p) => (c.pat + c.dep + (c.newCap || 0) + Math.max(0, c.tl + c.un - p.tl - p.un) - Math.max(0, p.tl + p.un - c.tl - c.un) - (c.capex || 0) - (c.drawings || 0)) - ((c.CA - p.CA) - (c.CLother - p.CLother))), { b: 1 }),
      R('8. Increase / (decrease) in bank borrowings', (c, i) => up(c, i, (c, p) => c.cc - p.cc), { b: 1 }), R('Increase / (decrease) in net sales', (c, i) => up(c, i, (c, p) => c.sales - p.sales)),
      Hd('Break-up of 4'), R('(i) Stock', (c, i) => up(c, i, (c, p) => c.stock - p.stock)), R('(ii) Receivables', (c, i) => up(c, i, (c, p) => c.debtors - p.debtors)), R('(iii) Cash and other current assets', (c, i) => up(c, i, (c, p) => c.cash + c.otherCA - p.cash - p.otherCA))] });
    F.push({ id: 'fi', name: 'Fin Indicators', title: 'Financial indicators', rows: [
      Hd('PROFITABILITY'), R('Net sales', c => c.sales), R('Operating profit (before interest)', opbi), R('Profit before tax', c => c.pbt), R('PBT / net sales %', c => pc(c.pbt, c.sales), { f: 'p' }), R('Profit after tax', c => c.pat), R('Cash accruals', c => c.pat + c.dep), R('PBDIT', pbdit),
      R('PBDIT / sales %', c => pc(pbdit(c), c.sales), { f: 'p' }), R('Operating profit / net sales %', c => pc(opbi(c), c.sales), { f: 'p' }), R('Cost of sales / net sales %', c => pc(c.cogs + c.dep, c.sales), { f: 'p' }), R('Operating expenses / net sales %', c => pc(c.exp, c.sales), { f: 'p' }),
      Hd('SOLVENCY'), R('Tangible net worth', ttw), R('Total outside liabilities', tol), R('TOL / TNW', c => c.nw > 0 ? tol(c) / c.nw : null, { f: 'x' }), R('Total term liabilities / TNW', c => c.nw > 0 ? (c.tl - c.curMat + c.un) / c.nw : null, { f: 'x' }), R('Net working capital', c => c.CA - tcl(c)),
      Hd('LIQUIDITY AND COVERAGE'), R('Current ratio (CA / CL)', c => dv(c.CA, tcl(c)), { f: 'x' }), R('Quick ratio', c => dv(c.CA - c.stock, tcl(c)), { f: 'x' }), R('Interest', c => c.interest), R('PBDIT / interest', c => dv(pbdit(c), c.interest), { f: 'x' }), R('DSCR', c => c.dscr, { f: 'x' }), R('Assessed bank finance', c => c.assessed), R('Bank finance / total current assets %', c => pc(c.assessed, c.CA), { f: 'p' }),
      Hd('RETURN AND EFFICIENCY'), R('Total tangible assets (total assets)', c => c.totalAssets), R('PBT / total assets %', c => pc(c.pbt, c.totalAssets), { f: 'p' }), R('PBDIT / total assets (ROCE) %', c => pc(pbdit(c), c.totalAssets), { f: 'p' }), R('Net sales / total assets (times)', c => dv(c.sales, c.totalAssets), { f: 'x' }), R('Gross sales / total current assets (times)', c => dv(c.sales, c.CA), { f: 'x' }),
      R('Inventory + receivables, in days of sales', c => c.sales ? (c.stock + c.debtors) / c.sales * 365 : null, { f: 'd' }), R('Operating profit / total assets %', c => pc(opbi(c), c.totalAssets), { f: 'p' }), R('Operating profit / net worth %', c => pc(opbi(c), c.nw), { f: 'p' }), R('Operating profit / net block %', c => pc(opbi(c), c.fa), { f: 'p' })] });
    return F;
  }
  const FFMT = { L: v => (v / 1e5).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }), x: v => v.toFixed(2), p: v => v.toFixed(1) + '%', d: v => Math.round(v) + ' d' };
  const cmaStatus = i => i === 0 ? 'Actual' : i === 1 ? 'Estimated' : 'Projected';
  function cmaFormsHtml(Q) {
    const F = cmaForms(Q), lab = Q.lab;
    const head = '<tr><th>Particulars (₹ in lakhs)</th>' + [0, 1, 2, 3, 4, 5].map(i => '<th class="n">' + lab(i) + '<br><small>' + cmaStatus(i) + '</small></th>').join('') + '</tr>';
    let h = '<div class="card"><h3>CMA in the bank\'s format (Forms II to VI)</h3><p class="note">The same figures as above, arranged as in the bank\'s CMA sheets. All amounts are in lakhs. The Excel download carries each form on its own sheet, together with the Bank Limit, Key Financials and Net Worth sheets.</p>';
    F.forEach((f, k) => { h += '<details' + (k === 0 ? ' open' : '') + ' style="margin:8px 0"><summary style="cursor:pointer;font-weight:600;padding:6px 0">' + esc(f.title) + '</summary>' + (f.note ? '<p class="note">' + f.note + '</p>' : '') + '<div class="tw"><table class="plain"><thead>' + head + '</thead><tbody>' +
      f.rows.map(r => r.head ? '<tr class="b"><td colspan="7">' + esc(r.label) + '</td></tr>' : '<tr' + (r.b ? ' class="b"' : '') + '><td>' + esc(r.label) + '</td>' + r.v.map(v => '<td class="n">' + (v == null ? '' : FFMT[r.f](v)) + '</td>').join('') + '</tr>').join('') + '</tbody></table></div></details>'; });
    return h + '</div>';
  }
  function cmaFormSheets(Q) {
    const co = st.M.company, lab = Q.lab, H = ['Particulars (Rs. in lakhs)'].concat([0, 1, 2, 3, 4, 5].map(i => lab(i) + ' ' + cmaStatus(i)));
    const cv = (r, v) => v == null ? '' : r.f === 'L' ? Math.round(v / 1e3) / 100 : Math.round(v * 100) / 100;
    const out = cmaForms(Q).map(f => ({ name: f.name, rows: [[co + ' - ' + f.title], ['As on ' + dmy(Q.date) + ' (amounts in lakhs)'], H].concat(f.rows.map(r => r.head ? [r.label] : [r.label].concat(r.v.map(v => cv(r, v))))), headRow: 2, totals: [] }));
    const cols = Q.X.cols, c1 = cols[1], L0 = cols[0], m = msodState(), c = cmaState(m), l = v => Math.round(v / 1e3) / 100;
    out.push({ name: 'Bank Limit', rows: [[co + ' - Bank limits (Rs. in lakhs)'], ['As on ' + dmy(Q.date)], ['Facility'].concat([0, 1, 2, 3, 4, 5].map(i => lab(i))),
      ['Fund based: cash credit / overdraft - limit proposed'].concat(cols.map(x => l(x.limit))), ['Drawing power'].concat(cols.map(x => l(x.dp))), ['Bank borrowing the business needs'].concat(cols.map(x => l(x.ccNeed))), ['Term loans outstanding'].concat(cols.map(x => l(x.tl))), ['Total fund based limits'].concat(cols.map(x => l(x.limit + x.tl))),
      ['Non fund based (LC / BG)'].concat(cols.map(() => 0)), ['Margin on stock % / debtors %', c.sm + ' / ' + c.dm]], headRow: 2, totals: [] });
    const kf = (label, fn) => [label].concat(cols.map(x => l(fn(x))));
    out.push({ name: 'Key Financial', rows: [[co + ' - Key financials (Rs. in lakhs)'], ['As on ' + dmy(Q.date)], H, ['Capital and reserves (tangible net worth)'].concat(cols.map(x => l(x.nw))), kf('Unsecured loans', x => x.un), kf('Term loans', x => x.tl), kf('Cash credit', x => x.cc), kf('Total loans', x => x.tl + x.un + x.cc), kf('Fixed assets', x => x.fa),
      kf('Sales', x => x.sales), kf('PAT', x => x.pat), kf('Depreciation', x => x.dep), kf('Cash accruals', x => x.pat + x.dep), kf('EBITDA', x => x.ebitda), ['PAT %'].concat(cols.map(x => x.sales ? Math.round(x.pat / x.sales * 1e4) / 100 : '')), ['EBITDA %'].concat(cols.map(x => x.sales ? Math.round(x.ebitda / x.sales * 1e4) / 100 : '')),
      kf('Current assets', x => x.CA), kf('Current liabilities', x => x.cc + x.CLother), ['Current ratio'].concat(cols.map(x => x.cr == null ? '' : Math.round(x.cr * 100) / 100)), ['TOL / TNW'].concat(cols.map(x => x.tol == null ? '' : Math.round(x.tol * 100) / 100)), ['DSCR'].concat(cols.map(x => x.dscr == null ? '' : Math.round(x.dscr * 100) / 100)), ['ICR'].concat(cols.map(x => x.icr == null ? '' : Math.round(x.icr * 100) / 100))], headRow: 2, totals: [] });
    out.push({ name: 'Net Worth', rows: [[co + ' - Net worth statement as on ' + dmy(Q.lyEnd) + ' (last year, Rs. in lakhs)'], ['Particulars', 'Book value'], ['A) ASSETS'], ['Fixed assets (net block)', l(L0.fa)], ['Stock', l(L0.stock)], ['Debtors', l(L0.debtors)], ['Cash and bank balance', l(L0.cash)], ['Other current assets', l(L0.otherCA)], ['Total assets [X]', l(L0.totalAssets)],
      ['B) LIABILITIES'], ['Loans and borrowings (bank, term and unsecured)', l(L0.cc + L0.tl + L0.un)], ['Creditors', l(L0.creditors)], ['Other current liabilities', l(L0.ocl)], ['Total liabilities [Y]', l(L0.cc + L0.tl + L0.un + L0.creditors + L0.ocl)], ['Net worth [X - Y]', l(L0.totalAssets - (L0.cc + L0.tl + L0.un + L0.creditors + L0.ocl))]], headRow: 1, totals: [] });
    return out;
  }

  // ------------------------------------------------------------ MIS report (company's own monthly MIS format) with every head as a ratio to sales
  const MIS_DIRECT = ['Contractor & Sub-contract', 'Labour & Wages', 'Machinery, Power & Fuel', 'Freight & Transport', 'Rent', 'Site Expenses', 'Repairs & Maintenance', 'Other Direct Expenses'];
  function misBuild(R) {
    const P = R.plm; if (!P || !P.months.length) return null;
    const mm = P.months, tot = o => mm.reduce((a, m) => a + (o[m] || 0), 0);
    const addTo = (o, r) => { Object.keys(r).forEach(m => { o[m] = (o[m] || 0) + r[m]; }); return o; };
    const sec = (map, filt) => { const rows = []; Object.keys(map).forEach(n => { if (filt && !filt(n)) return; if (Math.abs(tot(map[n])) > 0.5) rows.push({ name: n, m: map[n], t: tot(map[n]) }); }); rows.sort((a, b) => b.t - a.t); return rows; };
    const sumRows = rows => rows.reduce((o, r) => addTo(o, r.m), {});
    const sub = (a, b) => { const o = {}; mm.forEach(m => { o[m] = (a[m] || 0) - (b[m] || 0); }); return o; };
    const plus = (...xs) => { const o = {}; mm.forEach(m => { o[m] = xs.reduce((s, x) => s + (x[m] || 0), 0); }); return o; };
    const stock = P.stock || {};
    const headOf = n => P.head[n] || 'Other Expenses';
    const byHead = {}; Object.keys(P.expense).forEach(n => { const h = headOf(n); (byHead[h] = byHead[h] || { name: h, m: {}, items: [] }); addTo(byHead[h].m, P.expense[n]); if (Math.abs(tot(P.expense[n])) > 0.5) byHead[h].items.push({ name: n, m: P.expense[n], t: tot(P.expense[n]) }); });
    Object.values(byHead).forEach(h => { h.t = tot(h.m); h.items.sort((a, b) => b.t - a.t); });
    const hv = names => names.map(n => byHead[n]).filter(h => h && Math.abs(h.t) > 0.5);
    const direct = hv(MIS_DIRECT), emp = hv(['Staff Salary']), fin = hv(['Finance Cost']), dep = hv(['Depreciation']);
    const used = new Set(MIS_DIRECT.concat(['Staff Salary', 'Finance Cost', 'Depreciation', 'Purchase / Material']));
    const other = Object.values(byHead).filter(h => !used.has(h.name) && Math.abs(h.t) > 0.5).sort((a, b) => b.t - a.t);
    const purch = sec(P.purchase), sales = sec(P.sales), oinc = sec(P.other);
    const mkP = (name, rows) => ({ name, m: sumRows(rows), items: rows });
    const sSales = sumRows(sales), sOth = sumRows(oinc), sPur = sumRows(purch), sDir = sumRows(direct), sEmp = sumRows(emp), sFin = sumRows(fin), sDep = sumRows(dep), sOtherI = sumRows(other);
    const income = plus(sSales, sOth), gp = sub(plus(sSales, stock), plus(sPur, sDir)), indirect = plus(sEmp, sFin, sDep, sOtherI), np = plus(sub(gp, indirect), sOth);
    const ebitda = plus(np, sFin, sDep);
    const L = [];   // rows: {label, m, cls, kind (cost|inc|pl), items}
    const hdr = t => L.push({ head: t });
    const row = (label, m, cls, kind, items) => L.push({ label, m, t: tot(m), cls: cls || '', kind: kind || 'cost', items: items || [] });
    hdr('Revenue from operations'); row('Sales / work contract income', sSales, 'b', 'inc', sales);
    hdr('Other income'); row('Other income', sOth, '', 'inc', oinc); row('Total income', income, 'b', 'inc');
    hdr('Purchase of goods'); row('Purchase of goods / material', sPur, 'b', 'cost', purch);
    hdr('Construction and direct expenses'); direct.forEach(h => row(h.name, h.m, '', 'cost', h.items)); row('Total direct expenses', sDir, 'b', 'cost');
    row('Change in inventory (closing less opening stock)', stock, '', 'pl'); row('Gross profit (trading activity)', gp, 'b', 'pl');
    hdr('Employee benefit expenses'); emp.forEach(h => row(h.name, h.m, '', 'cost', h.items));
    hdr('Finance cost'); fin.forEach(h => row(h.name, h.m, '', 'cost', h.items));
    if (dep.length) { hdr('Depreciation'); dep.forEach(h => row(h.name, h.m, '', 'cost', h.items)); }
    hdr('Other indirect expenses'); other.forEach(h => row(h.name, h.m, '', 'cost', h.items));
    row('Total indirect expenses', indirect, 'b', 'cost'); row('Net profit / (loss)', np, 'b', 'pl'); row('EBITDA (profit before interest, depreciation and tax)', ebitda, 'b', 'pl');
    // quarters, aligned with the financial year
    const fs = +(st.settings.fyStartMonth || 4), qOf = m => Math.floor((((+m.slice(5, 7)) - fs + 12) % 12) / 3) + 1, qs = [];
    mm.forEach(m => { const q = qOf(m); let g = qs.find(x => x.q === q); if (!g) qs.push(g = { q, months: [] }); g.months.push(m); });
    qs.sort((a, b) => a.q - b.q);
    return { mm, L, qs, sSales, tSales: tot(sSales) };
  }
  // control points: every cost head against sales, month by month
  function misControl(B) {
    const mm = B.mm, sm = B.sSales; const act = mm.filter(m => sm[m] > 0), last = act[act.length - 1];
    const out = [];
    B.L.forEach(r => { if (r.head || r.kind !== 'cost' || r.cls === 'b' || !r.t) return;
      const avg = r.t / B.tSales * 100; let hi = null, lo = null;
      act.forEach(m => { const p = (r.m[m] || 0) / sm[m] * 100; if (hi == null || p > hi.p) hi = { p, m }; if (lo == null || p < lo.p) lo = { p, m }; });
      const lp = last ? (r.m[last] || 0) / sm[last] * 100 : null;
      const flag = lp != null && avg > 0.15 && lp > avg * 1.25 ? 'Above its average: check' : (hi && avg > 0.15 && hi.p > avg * 2 ? 'Spiked in ' + monLab(hi.m) : '');
      out.push({ name: r.label, t: r.t, avg, hi, lo, lp, flag }); });
    out.sort((a, b) => b.avg - a.avg); return { rows: out, last };
  }
  V.mis = R => {
    const B = misBuild(R); if (!B) return '<p class="plain">No profit and loss entries for this period.</p>';
    const mm = B.mm, sm = B.sSales, det = !!st.misDetail, T = B.tSales;
    const pc = (v, s) => s ? v / s * 100 : null, f1 = v => v == null ? '' : v.toFixed(1);
    const val = (r, ms) => ms.reduce((a, m) => a + (r.m[m] || 0), 0), salesOf = ms => ms.reduce((a, m) => a + (sm[m] || 0), 0);
    const colSet = mm.map(m => ({ lab: monLab(m), ms: [m] })).concat(B.qs.map(g => ({ lab: 'Quarter ' + g.q, ms: g.months, q: 1 })), [{ lab: 'Total', ms: mm, tot: 1 }]);
    const ctl = misControl(B), avgOf = r => r.t / T * 100;
    const heat = (r, p, ms) => { if (r.kind !== 'cost' || p == null || ms.length > 1 || r.cls === 'b') return ''; const a = avgOf(r); return a > 0.15 && p > a * 1.25 ? ' style="background:#fde2e1"' : (a > 0.15 && p < a * 0.75 ? ' style="background:#e1f5ea"' : ''); };
    const rowsHtml = (pctMode) => B.L.map(r => {
      if (r.head) return '<tr class="b"><td colspan="' + (colSet.length + 2) + '">' + esc(r.head) + '</td></tr>';
      const line = (lab, o, cls, ind) => '<tr' + (cls ? ' class="' + cls + '"' : '') + '><td' + (ind ? ' style="padding-left:22px;color:#556"' : '') + '>' + esc(lab) + '</td>' + colSet.map(c => { const v = val(o, c.ms), s = salesOf(c.ms); if (pctMode) { const p = pc(v, s); return '<td class="n"' + (ind ? '' : heat(o, p, c.ms)) + '>' + (p == null || !v ? '' : f1(p)) + '</td>'; } return '<td class="n">' + (v ? money(v) : '') + '</td>'; }).join('') + '<td class="n"><b>' + f1(pc(o.t, T)) + '</b></td></tr>';
      let h = line(r.label, r, r.cls);
      if (det && r.items && r.items.length > 1) r.items.forEach(it => { h += line(it.name, it, '', true); });
      return h;
    }).join('');
    const head = '<tr><th>Particulars</th>' + colSet.map(c => '<th class="n"' + (c.q || c.tot ? ' style="background:#e8eef7"' : '') + '>' + esc(c.lab) + '</th>').join('') + '<th class="n">% of sales</th></tr>';
    const L = k => B.L.find(x => x.label === k), pcT = r => r ? pc(r.t, T) : null;
    const dirT = pcT(L('Total direct expenses')), purT = pcT(L('Purchase of goods / material')), gpT = pcT(L('Gross profit (trading activity)')), npT = pcT(L('Net profit / (loss)')), ebT = pcT(L('EBITDA (profit before interest, depreciation and tax)'));
    let h = '<p class="plain">The company\'s monthly MIS: every head by month and quarter, with its percentage of sales at the right. The second table shows the same heads as a percentage of each month\'s sales, so you can see at once where a cost is running above its own average (red) and where it is well below (green).</p>';
    h += kpis([{ label: 'Sales', value: short(T) }, { label: 'Purchase of goods', value: short(L('Purchase of goods / material').t), sub: f1(purT) + '% of sales' }, { label: 'Direct expenses', value: short(L('Total direct expenses').t), sub: f1(dirT) + '% of sales' }, { label: 'Gross profit', value: short(L('Gross profit (trading activity)').t), sub: f1(gpT) + '% of sales' }, { label: 'EBITDA', value: short(L('EBITDA (profit before interest, depreciation and tax)').t), sub: f1(ebT) + '% of sales' }, { label: 'Net profit', value: short(L('Net profit / (loss)').t), sub: f1(npT) + '% of sales', status: npT > 0 ? 'good' : 'bad' }]);
    h += '<div class="card"><div class="tbar"><h3>Control points: cost heads against sales</h3></div><p class="note">Sorted by the share of sales each head takes. "Latest month" is ' + (ctl.last ? monLab(ctl.last) : '-') + '. A head is flagged when its latest month is 25% above its own period average, or when one month was more than double the average.</p><div class="tw"><table class="plain"><thead><tr><th>Head</th><th class="n">Amount</th><th class="n">% of sales</th><th class="n">Latest month %</th><th class="n">Highest month</th><th class="n">Lowest month</th><th>Control</th></tr></thead><tbody>' +
      ctl.rows.map(c => '<tr><td>' + esc(c.name) + '</td><td class="n">' + money(c.t) + '</td><td class="n"><b>' + f1(c.avg) + '</b></td><td class="n">' + f1(c.lp) + '</td><td class="n">' + (c.hi ? f1(c.hi.p) + '% (' + monLab(c.hi.m) + ')' : '') + '</td><td class="n">' + (c.lo ? f1(c.lo.p) + '% (' + monLab(c.lo.m) + ')' : '') + '</td><td>' + (c.flag ? '<span class="badc">' + esc(c.flag) + '</span>' : '<span class="okc">In line</span>') + '</td></tr>').join('') + '</tbody></table></div></div>';
    h += card('Where every ₹100 of sales goes', barH(ctl.rows.slice(0, 12).map(c => ({ label: c.name, value: c.avg })), { max: 12, fmt: 'pct' }));
    h += '<p><label><input type="checkbox" id="misDet"' + (det ? ' checked' : '') + '> Show the ledgers under each head</label> <button class="btn" id="misXl">Download MIS (Excel)</button></p>';
    h += '<div class="card"><h3>Monthly MIS (₹)</h3><div class="tw"><table class="plain mpl"><thead>' + head + '</thead><tbody>' + rowsHtml(false) + '</tbody></table></div></div>';
    h += '<div class="card"><h3>The same MIS as a percentage of sales</h3><p class="note">Each figure is that head divided by the sales of the same month or quarter. Red: above 1.25 times the head\'s own average. Green: below 0.75 times.</p><div class="tw"><table class="plain mpl"><thead>' + head + '</thead><tbody>' + rowsHtml(true) + '</tbody></table></div></div>';
    st.misB = B; return h;
  };
  function misWorkbook() {
    const B = st.misB; if (!B) return;
    const mm = B.mm, sm = B.sSales, T = B.tSales, co = st.M.company, r2 = v => Math.round(v * 10) / 10;
    const cs = mm.map(m => ({ lab: monLab(m), ms: [m] })).concat(B.qs.map(g => ({ lab: 'Quarter ' + g.q, ms: g.months })), [{ lab: 'Total', ms: mm }]);
    const val = (r, ms) => ms.reduce((a, m) => a + (r.m[m] || 0), 0), sOf = ms => ms.reduce((a, m) => a + (sm[m] || 0), 0);
    const mk = pctMode => { const rows = [[co + ' - Monthly MIS report' + (pctMode ? ' (% of sales)' : '')], [dmy(st.R.period.from) + ' to ' + dmy(st.R.period.to)], ['Particulars'].concat(cs.map(c => c.lab), ['% of sales'])];
      B.L.forEach(r => { if (r.head) { rows.push([r.head]); return; } const line = (lab, o) => [lab].concat(cs.map(c => { const v = val(o, c.ms); if (pctMode) { const s = sOf(c.ms); return s && v ? r2(v / s * 100) : ''; } return v ? Math.round(v) : ''; }), [T ? r2(o.t / T * 100) : '']); rows.push(line(r.label, r)); (r.items || []).forEach(it => { if (r.items.length > 1) rows.push(line('   ' + it.name, it)); }); });
      return { name: pctMode ? 'MIS % of sales' : 'MIS', rows, headRow: 2, totals: [] }; };
    const ctl = misControl(B), cr = [[co + ' - Control points'], ['Head', 'Amount', '% of sales', 'Latest month %', 'Highest month', 'Lowest month', 'Control']].concat(ctl.rows.map(c => [c.name, Math.round(c.t), r2(c.avg), c.lp == null ? '' : r2(c.lp), c.hi ? r2(c.hi.p) + '% ' + monLab(c.hi.m) : '', c.lo ? r2(c.lo.p) + '% ' + monLab(c.lo.m) : '', c.flag || 'In line']));
    download(XLSX.workbook([mk(false), mk(true), { name: 'Control points', rows: cr, headRow: 1, totals: [] }]), 'MIS report - ' + fileBase() + '.xlsx');
  }
  // ------------------------------------------------------------ Monthly P&L report (ledger-wise by month, in the company's own layout)
  const monLab = k => ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+k.slice(5, 7) - 1] + '-' + k.slice(2, 4);
  function mplBuild(R) {
    const P = R.plm; if (!P || !P.months.length) return null;
    const mm = P.months, tot = o => mm.reduce((a, m) => a + (o[m] || 0), 0);
    const grp = o => Object.keys(o).map(n => ({ name: n, m: o[n], t: tot(o[n]) })).filter(r => Math.abs(r.t) > 0.5).sort((a, b) => b.t - a.t);
    const sum = rows => { const s = {}; mm.forEach(m => { s[m] = rows.reduce((a, r) => a + (r.m[m] || 0), 0); }); return s; };
    const S = grp(P.sales), Pu = grp(P.purchase), Ex = grp(P.expense), Ot = grp(P.other);
    const sS = sum(S), sP = sum(Pu), sE = sum(Ex), sO = sum(Ot), st0 = P.stock || {};
    const comb = f => { const o = {}; mm.forEach(m => { o[m] = f(m); }); return o; };
    const gp = comb(m => sS[m] + (st0[m] || 0) - sP[m]), np = comb(m => gp[m] - sE[m] + sO[m]);
    const rows = [];
    const line = (label, o, cls, pctBase) => rows.push({ label, m: o, t: tot(o), cls: cls || '', pctBase });
    rows.push({ head: 'Sale' }); S.forEach(r => line(r.name, r.m)); line('Total sale', sS, 'b');
    rows.push({ head: 'Purchase' }); Pu.forEach(r => line(r.name, r.m)); line('Total purchase', sP, 'b');
    line('Increase / (decrease) in stock', comb(m => st0[m] || 0)); line('Gross profit', gp, 'b');
    rows.push({ head: 'Expenses' }); Ex.forEach(r => line(r.name, r.m)); line('Total expenses', sE, 'b');
    if (Ot.length) { rows.push({ head: 'Other income' }); Ot.forEach(r => line(r.name, r.m)); line('Total other income', sO, 'b'); }
    line('Net profit / (loss)', np, 'b');
    return { mm, rows, sS };
  }
  V.mpl = R => {
    const B = mplBuild(R);
    if (!B) return '<p class="plain">No profit and loss entries for this period.</p>';
    const mm = B.mm, pc1 = (v, s) => s ? (v / s * 100).toFixed(1) : '';
    let h = '<p class="plain">Month-wise profit and loss in the layout of your own P&amp;L report: every sales, purchase and expense ledger by month, with its share of that month\'s sales beside it. The period is the one chosen at the top.</p>';
    h += '<div class="card"><div class="tbar"><h3>Monthly profit and loss</h3><span class="sp"></span><button class="mini" id="mplXl">Excel</button></div><div class="tw"><table class="plain mpl"><thead><tr><th>Particulars</th>' + mm.map(m => '<th class="n" colspan="2">' + monLab(m) + '</th>').join('') + '<th class="n" colspan="2">Total</th></tr><tr><th></th>' + mm.map(() => '<th class="n">Amount</th><th class="n">%</th>').join('') + '<th class="n">Amount</th><th class="n">%</th></tr></thead><tbody>' +
      B.rows.map(r => r.head ? '<tr class="b"><td colspan="' + (mm.length * 2 + 3) + '">' + esc(r.head) + '</td></tr>' :
        '<tr' + (r.cls ? ' class="' + r.cls + '"' : '') + '><td>' + esc(r.label) + '</td>' + mm.map(m => '<td class="n">' + (r.m[m] ? money(r.m[m]) : '') + '</td><td class="n">' + (r.m[m] ? pc1(r.m[m], B.sS[m]) : '') + '</td>').join('') + '<td class="n"><b>' + money(r.t) + '</b></td><td class="n">' + pc1(r.t, B.rows.find(x => x.label === 'Total sale').t) + '</td></tr>').join('') + '</tbody></table></div></div>';
    return h;
  };
  function mplWorkbook() {
    const B = mplBuild(st.R); if (!B) return;
    const mm = B.mm, tS = B.rows.find(x => x.label === 'Total sale').t, pc1 = (v, s) => s ? Math.round(v / s * 1000) / 10 : '';
    const hd = ['Particulars'], hd2 = [''];
    mm.forEach(m => { hd.push(monLab(m), ''); hd2.push('Amount', 'Per %'); }); hd.push('Total', ''); hd2.push('Amount', 'Per %');
    const rows = [[st.M.company + ' - Monthly profit and loss'], [dmy(st.R.period.from) + ' to ' + dmy(st.R.period.to)], hd, hd2];
    B.rows.forEach(r => { if (r.head) rows.push([r.head]); else { const x = [r.label]; mm.forEach(m => { x.push(r.m[m] ? Math.round(r.m[m]) : '', r.m[m] ? pc1(r.m[m], B.sS[m]) : ''); }); x.push(Math.round(r.t), pc1(r.t, tS)); rows.push(x); } });
    download(XLSX.workbook([{ name: 'Monthly P&L', rows, headRow: 2, totals: [] }]), 'Monthly P&L - ' + fileBase() + '.xlsx');
  }
  // ------------------------------------------------------------ STATUTORY: TDS
  const ST = window.TallyStat;
  const tdsState = () => (st.tdsUi = st.tdsUi || { view: 'sum', q: '', act: 'auto' });
  function tdsData() {
    const key = st.R.period.from + st.R.period.to + JSON.stringify(st.settings.tdsMap || {}) + JSON.stringify(st.settings.tdsPan || {}) + (st.settings.tds194Q ? 'q' : '') + (st.M.extractedAt || '');
    if (st.tdsCache && st.tdsCache.key === key) return st.tdsCache.d;
    const d = ST.tds(st.M, st.R.period, st.settings); st.tdsCache = { key, d }; return d;
  }
  const secOpts = sel => ST.SEC.map(s => '<option value="' + s.id + '"' + (s.id === sel ? ' selected' : '') + '>' + esc((s.id === 'OTHER' ? 'Not specified: choose' : s.id === '192' ? '392 · Salary (Form 138)' : s.id === '195' ? '393(2) · Non-resident (Form 144)' : s.ref + (s.code ? ' [' + s.code + ']' : '')) + '  ·  ' + s.name + (s.rate ? '  (' + s.rate + '%)' : '')) + '</option>').join('');
  const sevPill = s => '<span class="pill ' + (s === 'High' ? 'bad' : s === 'Medium' ? 'warn' : '') + '">' + esc(s) + '</span>';
  function tdsRowsReturn(D) {
    // deductee-wise lines laid out like the TDS return (Form 140 for residents, Form 138 salary and Form 144 non-residents are filed from their own data)
    return D.rows.map((r, i) => ({ sl: i + 1, party: r.party, pan: r.pan || 'PANNOTAVBL', kind: r.panKind, sec: r.secOld, ref: r.secRef, code: r.code, date: r.date, gross: r.gross, tds: r.tds, rate: r.rate, deducted: r.date, dep: r.paidOn, paid: r.paid, bal: r.unpaid, status: r.status, nature: r.nature, vch: r.vtype + ' ' + r.vno, q: 'Q' + r.q, form: r.form === '141' ? 'Form 141' : 'Form ' + r.form }));
  }
  V.tds = R => {
    const U = tdsState(), D = tdsData(); const M = st.M;
    const tabs = [['sum', 'Summary'], ['ret', 'Return format (deductee-wise)'], ['dd', 'TDS deducted: voucher-wise'], ['ch', 'Challans paid'], ['pay', 'TDS payable'], ['ex', 'Exceptions (' + D.exceptions.length + ')'], ['set', 'Section and PAN set-up']];
    let h = '<div class="subpills">' + tabs.map(t => '<button class="mini' + (U.view === t[0] ? ' on' : '') + '" data-tdsv="' + t[0] + '">' + esc(t[1]) + '</button>').join('') + '<span class="sp"></span><button class="mini" id="tdsXl">Excel: all TDS sheets</button></div>';
    const per = R.period;
    const newAct = per.to >= '2026-04-01';
    h += '<p class="plain">Tax deducted at source from the entries in Tally: every voucher where a TDS ledger is credited, with the party, PAN, nature of payment, amount paid or credited and tax deducted, then matched to the challans paid. ' + ('Reporting is under the <b>Income-tax Act, 2025</b>: tax deducted under section 393 (table serial and payment code), salary under section 392, defaults and interest under section 398, higher rate for no PAN under section 397(2).' + (newAct ? '' : ' Note: for periods before 1 April 2026 the returns were filed on the old forms; this screen restates them in 2025 Act terms for comparison.')) + '</p>';
    D.notes.forEach(n => { h += '<div class="warnbox">' + esc(n) + '</div>'; });
    const money0 = v => money(v);
    if (U.view === 'sum') {
      const bQ = [1, 2, 3, 4].map(q => ({ label: 'Q' + q + ' · due ' + ST.dmy(ST.qtrDue(ST.fyOfDate(per.from), q)).slice(0, 6), value: D.rows.filter(r => r.q === q).reduce((a, r) => a + r.tds, 0) }));
      h += kpis([{ label: 'TDS deducted', value: short(D.tot.deducted) }, { label: 'On payments of', value: short(D.tot.gross) }, { label: 'Deposited', value: short(D.tot.paid), status: 'good' }, { label: 'Not deposited', value: short(D.tot.unpaid), status: D.tot.unpaid > 1 ? 'bad' : 'good' }, { label: 'Interest under section 398 (estimate)', value: short(D.tot.int201), status: D.tot.int201 > 1 ? 'bad' : '' }, { label: 'Exceptions to fix', value: D.exceptions.filter(e => e.sev === 'High').length, status: D.exceptions.some(e => e.sev === 'High') ? 'bad' : 'good' }]);
      h += grid(card('TDS deducted by section', barH(D.secSum.map(s => ({ label: s.secOld, value: s.tds })).sort((a, b) => b.value - a.value), { max: 10 })), card('TDS by quarter of the return', barH(bQ, { max: 4 })));
      h += table({ id: 'tdssec', title: 'Section-wise summary', cols: [{ k: 'secOld', h: 'Section (Income-tax Act 2025) [payment code]' }, { k: 'name', h: 'Nature of payment' }, { k: 'parties', h: 'Parties', f: 'int', sum: false }, { k: 'gross', h: 'Paid / credited', f: 'money' }, { k: 'tds', h: 'TDS deducted', f: 'money' }, { k: 'paid', h: 'Deposited', f: 'money' }, { k: 'unpaid', h: 'Not deposited', f: 'money' }], rows: D.secSum, sortK: 'tds', sortD: -1 });
      h += table({ id: 'tdsparty', title: 'Party-wise summary', cols: [{ k: 'party', h: 'Name of party' }, { k: 'pan', h: 'PAN' }, { k: 'sec', h: 'Section (2025 Act)' }, { k: 'nature', h: 'Nature of transaction (debited in P&L)' }, { k: 'gross', h: 'Gross amount', f: 'money' }, { k: 'tds', h: 'TDS deducted', f: 'money' }, { k: 'rate', h: 'Rate %', f: 'rnum', sum: false }], rows: D.parties, sortK: 'tds', sortD: -1, limit: 25 });
    } else if (U.view === 'ret') {
      h += '<p class="note">One line for each deduction, in the order the TDS return asks for it: deductee, PAN, section and payment code, date of payment or credit, amount paid, tax deducted, date of deposit. Section codes are those of Form 140 (new Act). A party with no PAN shows PANNOTAVBL; it must be fixed before filing.</p>';
      h += table({ id: 'tdsret', title: 'TDS return: deductee-wise detail', cols: [{ k: 'sl', h: 'Sl', f: 'int', sum: false }, { k: 'q', h: 'Qtr' }, { k: 'party', h: 'Name of deductee' }, { k: 'pan', h: 'PAN' }, { k: 'kind', h: 'Deductee type' }, { k: 'sec', h: 'Section (Income-tax Act 2025)' }, { k: 'code', h: 'Payment code' }, { k: 'date', h: 'Date of payment / credit', f: 'date' }, { k: 'gross', h: 'Amount paid / credited', f: 'money' }, { k: 'rate', h: 'Rate %', f: 'rnum', sum: false }, { k: 'tds', h: 'Tax deducted', f: 'money' }, { k: 'dep', h: 'Date of deposit', f: 'date' }, { k: 'status', h: 'Deposit status' }], rows: tdsRowsReturn(D), showAll: true, limit: 500 });
    } else if (U.view === 'dd') {
      h += table({ id: 'tdsdd', title: 'TDS deducted: voucher-wise', cols: [{ k: 'date', h: 'Date', f: 'date' }, { k: 'vtype', h: 'Voucher' }, { k: 'vno', h: 'No.' }, { k: 'party', h: 'Name of party' }, { k: 'pan', h: 'PAN' }, { k: 'nature', h: 'Nature of transaction (debited in P&L)' }, { k: 'secOld', h: 'Section (2025 Act)' }, { k: 'secSrc', h: 'Section found from' }, { k: 'gross', h: 'Gross amount', f: 'money' }, { k: 'rate', h: 'Rate %', f: 'rnum', sum: false }, { k: 'tds', h: 'TDS deducted', f: 'money' }, { k: 'paid', h: 'Challan paid', f: 'money' }, { k: 'unpaid', h: 'Balance payable', f: 'money' }, { k: 'status', h: 'Status' }, { k: 'tdsLedger', h: 'TDS ledger' }], rows: D.rows, sortK: 'date', sortD: 1, limit: 400 });
    } else if (U.view === 'ch') {
      h += table({ id: 'tdsch', title: 'TDS challans paid', cols: [{ k: 'date', h: 'Date of deposit', f: 'date' }, { k: 'vtype', h: 'Voucher' }, { k: 'vno', h: 'No.' }, { k: 'ledger', h: 'TDS ledger' }, { k: 'secOld', h: 'Section (2025 Act)' }, { k: 'amount', h: 'TDS paid', f: 'money' }, { k: 'interest', h: 'Interest / fee paid', f: 'money' }, { k: 'bank', h: 'Paid from' }, { k: 'bsr', h: 'BSR code' }, { k: 'serial', h: 'Challan serial no.' }, { k: 'narr', h: 'Narration' }], rows: D.challans, sortK: 'date', sortD: 1, limit: 300, note: 'A challan is a voucher that debits a TDS ledger. BSR code and challan serial are read from the voucher reference or narration; if they are blank, type them there in Tally (for example: Challan 00123, BSR 0510308).' });
    } else if (U.view === 'pay') {
      const pr = []; const byL = {};
      D.rows.forEach(r => { const b = byL[r.tdsLedger] = byL[r.tdsLedger] || { ledger: r.tdsLedger, ded: 0, paid: 0 }; b.ded += r.tds; b.paid += r.paid; });
      D.bal.forEach(b => { const x = byL[b.ledger] || { ledger: b.ledger, ded: 0, paid: 0 }; pr.push({ ledger: b.ledger, kind: b.kind === 'PAYABLE' ? 'TDS payable' : 'TDS receivable / asset', open: b.open, ded: x.ded, paid: D.challans.filter(c => c.ledger === b.ledger).reduce((a, c) => a + c.amount, 0), close: b.close }); });
      h += table({ id: 'tdspay', title: 'TDS payable: ledger-wise (as per Tally)', cols: [{ k: 'ledger', h: 'TDS ledger' }, { k: 'kind', h: 'Type' }, { k: 'open', h: 'Opening balance', f: 'money' }, { k: 'ded', h: 'Deducted in the period', f: 'money' }, { k: 'paid', h: 'Challans paid', f: 'money' }, { k: 'close', h: 'Closing balance', f: 'money' }], rows: pr, note: 'Balances are as in Tally (a credit balance is shown negative). They should equal opening + deducted - paid.' });
      const mo = {}; D.rows.forEach(r => { const k = r.date.slice(0, 7); const o = mo[k] = mo[k] || { month: k, ded: 0, paid: 0, bal: 0, due: ST.depositDue(k + '-15') }; o.ded += r.tds; o.paid += r.paid; o.bal += r.unpaid; });
      h += table({ id: 'tdsmon', title: 'TDS payable by month of deduction', cols: [{ k: 'month', h: 'Month' }, { k: 'due', h: 'Deposit due date', f: 'date' }, { k: 'ded', h: 'Deducted', f: 'money' }, { k: 'paid', h: 'Deposited', f: 'money' }, { k: 'bal', h: 'Still payable', f: 'money' }], rows: Object.values(mo).sort((a, b) => a.month < b.month ? -1 : 1), total: true, sortK: 'month', sortD: 1 });
    } else if (U.view === 'ex') {
      h += table({ id: 'tdsex', title: 'TDS exceptions and what to correct', cols: [{ k: 'sevH', h: 'Severity' }, { k: 'type', h: 'Issue' }, { k: 'party', h: 'Party' }, { k: 'sec', h: 'Section (2025 Act)' }, { k: 'amount', h: 'Amount', f: 'money' }, { k: 'voucher', h: 'Voucher' }, { k: 'detail', h: 'What is wrong' }], rows: D.exceptions.map(e => Object.assign({ sevH: e.sev }, e)), sortK: 'sevH', sortD: 1, limit: 200, note: 'Ordered High first. Fix these in Tally (PAN in the party ledger, short deduction, missing deposits) so the return matches the books.' });
    } else if (U.view === 'set') {
      const parties = {}; D.rows.forEach(r => { const p = parties[r.party] = parties[r.party] || { party: r.party, pan: r.pan, sec: r.sec, tds: 0, gross: 0 }; p.tds += r.tds; p.gross += r.gross; if (!p.pan && r.pan) p.pan = r.pan; });
      D.nonDed.forEach(n => { if (!parties[n.party]) parties[n.party] = { party: n.party, pan: n.pan, sec: '', tds: 0, gross: n.gross }; });
      const MAP = st.settings.tdsMap || {}, PANS = st.settings.tdsPan || {};
      h += '<p class="note">Where Tally does not say under which section tax is deducted, choose it here. Your choice is saved for the party and used for every entry. PAN typed here is used if the ledger in Tally has none (also fix it in Tally so it stays correct). </p>';
      h += '<label class="chk"><input type="checkbox" data-tdsq ' + (st.settings.tds194Q ? 'checked' : '') + '> Our turnover was above 10 crore last year: check purchases of goods under section 393(1) Sl. 8(ii) (0.1% above 50 lakh per supplier)</label>';
      h += '<div class="tw"><table class="ltab"><thead><tr><th>Party</th><th class="n">Paid / credited</th><th class="n">TDS</th><th>PAN</th><th>Section</th></tr></thead><tbody>' + Object.values(parties).sort((a, b) => b.gross - a.gross).slice(0, 150).map(p => {
        const cur = MAP['P:' + p.party] || p.sec || 'OTHER';
        return '<tr><td>' + esc(p.party) + '</td><td class="n">' + money(p.gross) + '</td><td class="n">' + money(p.tds) + '</td><td><input class="in" style="width:120px;text-transform:uppercase" data-tdspan="' + esc(p.party) + '" value="' + esc(PANS[p.party] || p.pan || '') + '" placeholder="AAAAA9999A" maxlength="10"></td><td><select data-tdssec="' + esc(p.party) + '">' + secOpts(cur) + '</select></td></tr>';
      }).join('') + '</tbody></table></div>';
      h += '<details><summary>Section master used (Income-tax Act 2025: section 393 table serial, payment code, rate, threshold)</summary>' + table({ id: 'tdsmaster', title: 'Section master', total: false, cols: [{ k: 'ref', h: 'Section (Income-tax Act 2025)' }, { k: 'code', h: 'Payment code' }, { k: 'name', h: 'Nature' }, { k: 'rate', h: 'Rate %', f: 'rnum', sum: false }, { k: 'thr', h: 'Threshold' }, { k: 'old', h: 'Earlier section (1961 Act, reference only)' }, { k: 'form', h: 'Form' }], rows: ST.SEC.map(s => ({ ref: s.ref || s.id, old: s.old || s.id, code: s.code, name: s.name, rate: s.rate, thr: s.thr, form: s.form })) }) + '</details>';
    }
    return h;
  };
  function tdsWorkbook() {
    const D = tdsData(), R = st.R;
    const head = t => [[st.M.company + ' - ' + t], [dmy(R.period.from) + ' to ' + dmy(R.period.to)], []];
    const S = [];
    const ret = tdsRowsReturn(D);
    S.push({ name: 'TDS return format', headRow: 4, totals: [9, 11], rows: head('TDS deducted: return format (Form 140 layout)').concat([['Sl', 'Quarter', 'Name of deductee', 'PAN', 'Deductee type', 'Section (Income-tax Act 2025)', 'Section 393 table serial', 'Payment code', 'Date of payment / credit', 'Amount paid / credited', 'Rate %', 'Tax deducted', 'Date of deposit', 'Deposit status', 'Nature of payment', 'Voucher']]).concat(ret.map(r => [r.sl, r.q, r.party, r.pan, r.kind, r.sec, r.ref, r.code, dmy(r.date), r.gross, r.rate, r.tds, dmy(r.dep), r.status, r.nature, r.vch])) });
    S.push({ name: 'TDS deducted voucher-wise', headRow: 4, totals: [8, 10, 11, 12], rows: head('TDS deducted: voucher-wise').concat([['Date', 'Voucher', 'No.', 'Name of party', 'PAN', 'Nature of transaction (debited in P&L)', 'Section (2025 Act)', 'Section found from', 'Gross amount', 'Rate %', 'TDS deducted', 'Challan paid', 'Balance payable', 'Status', 'TDS ledger', 'Narration']]).concat(D.rows.map(r => [dmy(r.date), r.vtype, r.vno, r.party, r.pan, r.nature, r.secOld, r.secSrc, r.gross, r.rate, r.tds, r.paid, r.unpaid, r.status, r.tdsLedger, r.narr])) });
    S.push({ name: 'TDS payable', headRow: 4, totals: [2, 3, 4], rows: head('TDS payable (month and section wise)').concat([['Section (2025 Act)', 'Table serial', 'Deducted', 'Deposited', 'Still payable', 'Parties']]).concat(D.secSum.map(s => [s.secOld, s.ref, s.tds, s.paid, s.unpaid, s.parties])).concat([[], ['Ledger balances in Tally'], ['TDS ledger', 'Type', 'Opening', 'Closing']]).concat(D.bal.map(b => [b.ledger, b.kind, b.open, b.close])) });
    S.push({ name: 'TDS challans paid', headRow: 4, totals: [6, 7], rows: head('TDS challans paid').concat([['Date of deposit', 'Voucher', 'No.', 'TDS ledger', 'Section (2025 Act)', 'Amount', 'Interest / fee', 'Paid from', 'BSR code', 'Challan serial', 'Narration']]).concat(D.challans.map(c => [dmy(c.date), c.vtype, c.vno, c.ledger, c.secOld, c.amount, c.interest, c.bank, c.bsr, c.serial, c.narr])) });
    S.push({ name: 'Party-wise', headRow: 4, totals: [5, 6], rows: head('Party-wise TDS').concat([['Name of party', 'PAN', 'Section (2025 Act)', 'Table serial', 'Nature of transaction', 'Gross amount', 'TDS deducted', 'Rate %']]).concat(D.parties.map(p => [p.party, p.pan, p.sec, p.ref, p.nature, p.gross, p.tds, p.rate])) });
    S.push({ name: 'Exceptions', headRow: 4, totals: [], rows: head('TDS exceptions').concat([['Severity', 'Issue', 'Party', 'Section (2025 Act)', 'Amount', 'Voucher', 'What is wrong']]).concat(D.exceptions.map(e => [e.sev, e.type, e.party, e.sec, e.amount, e.voucher, e.detail])) });
    download(XLSX.workbook(S), 'TDS report - ' + fileBase() + '.xlsx');
  }
  function bindTds() {
    const v = $('#view'), U = tdsState();
    v.querySelectorAll('[data-tdsv]').forEach(b => b.onclick = () => { U.view = b.dataset.tdsv; render(); });
    const x = $('#tdsXl'); if (x) x.onclick = tdsWorkbook;
    const set = (map, k, val) => { st.settings[map] = st.settings[map] || {}; if (val) st.settings[map][k] = val; else delete st.settings[map][k]; saveSettings(); st.tdsCache = null; render(); };
    v.querySelectorAll('[data-tdssec]').forEach(el => el.onchange = () => set('tdsMap', 'P:' + el.dataset.tdssec, el.value));
    v.querySelectorAll('[data-tdspan]').forEach(el => el.onchange = () => set('tdsPan', el.dataset.tdspan, el.value.trim().toUpperCase()));
    const q = v.querySelector('[data-tdsq]'); if (q) q.onchange = () => { st.settings.tds194Q = q.checked; saveSettings(); st.tdsCache = null; render(); };
  }
  // ------------------------------------------------------------ STATUTORY 2: Form 3CD, depreciation, GSTR-2B, CEO summary
  const S2 = window.TallyStat2, CD3 = window.TallyCD3;
  const stUi = k => { st.stUi = st.stUi || {}; return (st.stUi[k] = st.stUi[k] || {}); };
  const setPath = (root, path, val) => { const p = path.split('.'); let o = root; p.slice(0, -1).forEach(k => { o[k] = o[k] || {}; o = o[k]; }); if (val === '' || val == null || val === false) delete o[p[p.length - 1]]; else o[p[p.length - 1]] = val; };
  const getPath = (root, path) => path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), root);
  const chip = (cls, t) => '<span class="pill ' + cls + '">' + esc(t) + '</span>';
  const fmtN = v => v == null || v === '' ? '' : money(v);
  function depData() { return S2.dep(st.M, st.R.period, st.settings); }
  function pfData() { return S2.pfEsic(st.M, st.R.period, st.settings); }
  function prevFyR() {
    const per = st.R.period, f = E.fyOf(per.from, +(st.settings.fyStartMonth || 4)); const pf = E.addDays(f.from, -1), pfm = E.fyOf(pf, +(st.settings.fyStartMonth || 4));
    if (pfm.to < (st.M.extractFrom || '0000')) return null;
    const s = st.settings;
    try { const r = E.analyse(st.M, { fyStartMonth: +(s.fyStartMonth || 4), overdueDays: +(s.overdueDays || 180), basis: s.basis || 'auto', apportion: s.apportion !== false, ledgerSite: s.ledgerSite, partySite: s.partySite, salesType: s.salesType, expenseHead: s.expenseHead, siteState: s.siteState, classOverride: s.classOverride, from: pfm.from < st.M.extractFrom ? st.M.extractFrom : pfm.from, to: pfm.to }); return r.pl.totalSales || r.pl.totalExp ? r : null; } catch (e) { return null; }
  }
  const F26 = { 1: 'i. General information', 2: 'i', 3: 'i', 4: 'x. Indirect taxation', 5: 'i', 6: 'i', 7: 'i', 8: 'i', '8a': 'i', 9: 'i', 10: 'i', 11: 'ii. Books of account and method of accounting', 12: 'iii. Receipt / income', 13: 'ii', 14: 'ii', 15: 'iii', 16: 'iii', 17: 'iii', 18: 'vi. Losses, depreciation and deductions', 19: 'vi', 20: 'iv. Expenses', 21: 'iv', 22: 'iv', 23: 'iv', 24: 'vi', 25: 'iii', 26: 'iv', 27: 'x', 28: 'iii', 29: 'iii', 30: 'iii', '30A': 'vii. International taxation', '30B': 'vii', '30C': 'vii', 31: 'iv', 32: 'vi', 33: 'vi', 34: 'ix. TDS / TCS', 35: 'xi. Quantitative details', 36: 'viii. Other key parameters', 37: 'viii', 38: 'x', 39: 'x', 40: 'viii', 41: 'viii', 42: 'viii', 43: 'vii', 44: 'x' };
  const f26tag = no => { const v = F26[no] || ''; if (!v) return ''; if (v.length < 5) { const full = Object.values(F26).find(x => x.indexOf(v + '.') === 0); return full || v; } return v; };

  // ---------------------------------------------------------------- depreciation
  V.dep = R => {
    const U = stUi('dep'); U.view = U.view || 'sum'; const DP = depData(), Dset = st.settings.dep || {};
    const tabs = [['sum', 'Summary and journal'], ['ast', 'Asset-wise'], ['blk', 'Income-tax blocks (Annexure A)'], ['mv', 'Additions and sales'], ['set', 'Set-up (rates, life, opening WDV)']];
    let h = '<div class="subpills">' + tabs.map(t => '<button class="mini' + (U.view === t[0] ? ' on' : '') + '" data-stv="dep:' + t[0] + '">' + esc(t[1]) + '</button>').join('') + '<span class="sp"></span><button class="mini" id="depXl">Excel: all depreciation sheets</button></div>';
    h += '<p class="plain">Depreciation worked out two ways from the fixed-asset ledgers in Tally: <b>Companies Act</b> (useful life in Schedule II, straight-line or written-down value, pro rata from the date of addition) and <b>Income-tax</b> (block of assets, written-down-value method, <b>half the rate for an asset used for less than ' + DP.halfDays + ' days</b>, sale value reduces the block). Choose which one you want to book. Every rate, life and opening value can be changed in Set-up.</p>';
    h += '<div class="subpills"><label class="chk">Basis to book: <select data-stset="dep.basis"><option value="ca"' + (DP.basis === 'ca' ? ' selected' : '') + '>Companies Act (Schedule II)</option><option value="it"' + (DP.basis === 'it' ? ' selected' : '') + '>Income-tax Act (blocks)</option></select></label> <label class="chk">Companies Act method: <select data-stset="dep.method"><option value="WDV"' + ((Dset.method || 'WDV') === 'WDV' ? ' selected' : '') + '>Written down value</option><option value="SLM"' + (Dset.method === 'SLM' ? ' selected' : '') + '>Straight line</option></select></label> <label class="chk">Half rate if used for less than <input class="in" style="width:56px" type="number" data-stset="dep.halfDays" value="' + DP.halfDays + '"> days</label> <label class="chk">Tax rate for deferred tax % <input class="in" style="width:70px" type="number" step="0.001" data-stset="dep.taxRate" value="' + DP.taxRate + '"></label></div>';
    DP.notes.forEach(n => { h += '<div class="warnbox">' + esc(n) + '</div>'; });
    const T = DP.T;
    if (U.view === 'sum') {
      const req = T.required, basisL = DP.basis === 'ca' ? 'Companies Act' : 'Income-tax';
      h += kpis([{ label: 'Depreciation booked in Tally', value: short(T.booked) }, { label: 'As per Companies Act', value: short(T.ca) }, { label: 'As per Income-tax Act', value: short(T.it) }, { label: 'To book now (' + basisL + ')', value: short(T.shortfall), sub: T.shortfall > 0 ? 'short in the books' : T.shortfall < 0 ? 'excess in the books' : 'books agree', status: Math.abs(T.shortfall) > 1 ? 'bad' : 'good' }, { label: T.defTax >= 0 ? 'Deferred tax liability' : 'Deferred tax asset', value: short(Math.abs(T.defTax)), sub: 'at ' + DP.taxRate + '% on the difference in closing values' }]);
      h += grid(card('Depreciation: booked, Companies Act and Income-tax', barH([{ label: 'Booked in Tally', value: T.booked, color: COLORS[3] }, { label: 'Companies Act', value: T.ca, color: COLORS[0] }, { label: 'Income-tax Act', value: T.it, color: COLORS[1] }], { max: 3 })),
        card('Closing value of assets', barH([{ label: 'Books as now in Tally', value: T.close, color: COLORS[3] }, { label: 'Books after Companies Act depreciation', value: T.bookCloseCA, color: COLORS[0] }, { label: 'Income-tax written down value', value: T.itClose, color: COLORS[1] }], { max: 3 })));
      const jr = DP.rows.map(r => { const want = DP.basis === 'ca' ? r.ca : r.itDep; return { ledger: r.ledger, block: r.blockName, want: Math.round(want), booked: Math.round(r.booked), diff: Math.round(want - r.booked) }; });
      h += table({ id: 'depjrnl', title: 'Depreciation to book as per ' + basisL + ' (suggested journal: Depreciation A/c Dr, each asset ledger Cr, for the difference)', cols: [{ k: 'ledger', h: 'Asset ledger (Cr)' }, { k: 'block', h: 'Block' }, { k: 'want', h: 'Depreciation required', f: 'money' }, { k: 'booked', h: 'Already booked', f: 'money' }, { k: 'diff', h: 'Pass journal for (short / (excess))', f: 'money' }], rows: jr, note: 'Pass the journal in Tally only after the auditor agrees. The difference between the Companies Act and the Income-tax figure is the timing difference that creates deferred tax.' });
      h += DP.sales.length ? table({ id: 'depsale', title: 'Effect of assets sold or written off', cols: [{ k: 'date', h: 'Date', f: 'date' }, { k: 'ledger', h: 'Asset' }, { k: 'cost', h: 'Value removed from the asset ledger', f: 'money' }, { k: 'proceeds', h: 'Sale amount', f: 'money' }, { k: 'plBook', h: 'Profit / (loss) in books', f: 'money' }, { k: 'vch', h: 'Voucher' }], rows: DP.sales.map(s => Object.assign({ vch: s.vtype + ' ' + s.vno }, s)), note: 'For Income-tax the sale amount is deducted from the block, so there is no profit or loss on one asset: depreciation of the block falls instead. If the sale amount is more than the whole block, the excess is short-term capital gain (shown in the block table).' }) : '<p class="note">No asset was sold or written off in the period.</p>';
    } else if (U.view === 'ast') {
      h += table({ id: 'depast', title: 'Asset-wise depreciation', cols: [{ k: 'ledger', h: 'Asset ledger' }, { k: 'blockName', h: 'Income-tax block' }, { k: 'open', h: 'Opening value', f: 'money' }, { k: 'adds', h: 'Additions', f: 'money' }, { k: 'saleCost', h: 'Sold / removed', f: 'money' }, { k: 'life', h: 'Useful life (years)', f: 'rnum', sum: false }, { k: 'caRate', h: 'Companies Act rate %', f: 'rnum', sum: false }, { k: 'ca', h: 'Companies Act depreciation', f: 'money' }, { k: 'itRate', h: 'Income-tax rate %', f: 'rnum', sum: false }, { k: 'itDep', h: 'Income-tax depreciation (share of block)', f: 'money' }, { k: 'booked', h: 'Booked in Tally', f: 'money' }, { k: 'diff', h: 'Booked less Companies Act', f: 'money' }, { k: 'close', h: 'Closing value in Tally', f: 'money' }], rows: DP.rows, showAll: true });
    } else if (U.view === 'blk') {
      h += '<p class="note">Layout of Annexure A of Form 3CD: block of assets, rate, opening written down value, additions (used for the full period / for less than ' + DP.halfDays + ' days), sale amounts deducted, depreciation and closing written down value. The opening value is the Tally opening balance unless you type last year\'s closing figure in Set-up.</p>';
      h += table({ id: 'depblk', title: 'Annexure A: depreciation as per the Income-tax Act', cols: [{ k: 'name', h: 'Block of assets' }, { k: 'rate', h: 'Rate %', f: 'rnum', sum: false }, { k: 'opening', h: 'Written down value at start of year', f: 'money' }, { k: 'addF', h: 'Additions: used ' + DP.halfDays + ' days or more', f: 'money' }, { k: 'addH', h: 'Additions: used less than ' + DP.halfDays + ' days (half rate)', f: 'money' }, { k: 'sale', h: 'Deduction: sale amount', f: 'money' }, { k: 'dep', h: 'Depreciation allowable', f: 'money' }, { k: 'closing', h: 'Written down value at end of year', f: 'money' }, { k: 'stcg', h: 'Short-term capital gain (block sold out)', f: 'money' }], rows: DP.blocks, showAll: true });
    } else if (U.view === 'mv') {
      h += table({ id: 'depadd', title: 'Additions during the year (days used decides full or half rate)', cols: [{ k: 'date', h: 'Date put to use (voucher date)', f: 'date' }, { k: 'ledger', h: 'Asset' }, { k: 'party', h: 'Supplier / party' }, { k: 'amt', h: 'Cost', f: 'money' }, { k: 'days', h: 'Days used in the year', f: 'days', sum: false }, { k: 'rate', h: 'Rate applied' }, { k: 'vch', h: 'Voucher' }], rows: DP.adds.map(a => ({ date: a.date, ledger: a.ledger, party: a.party, amt: a.amt, days: a.days, rate: a.half ? 'Half rate (less than ' + DP.halfDays + ' days)' : 'Full rate', vch: a.vtype + ' ' + a.vno })), showAll: true });
      h += table({ id: 'depsale2', title: 'Sales and write-offs', cols: [{ k: 'date', h: 'Date', f: 'date' }, { k: 'ledger', h: 'Asset' }, { k: 'party', h: 'Buyer' }, { k: 'cost', h: 'Removed from asset ledger', f: 'money' }, { k: 'proceeds', h: 'Sale amount', f: 'money' }, { k: 'plBook', h: 'Profit / (loss) in books', f: 'money' }], rows: DP.sales });
    } else if (U.view === 'set') {
      const led = Dset.led || {}, blk = Dset.blk || {};
      h += '<p class="note">Change any value and the whole screen, the Excel and the Form 3CD Annexure A follow. Leave a box empty to use the standard. Rates of the Income-tax blocks are those of the Income-tax Rules (Appendix I); useful lives are those of Schedule II to the Companies Act; residual value is 5% unless changed.</p>';
      h += '<div class="tw"><table class="ltab"><thead><tr><th>Asset ledger</th><th>Income-tax block</th><th class="n">IT rate %</th><th class="n">Useful life (yrs)</th><th class="n">Residual %</th><th>CA method</th><th class="n">Original cost (SLM)</th></tr></thead><tbody>' + DP.rows.map(r => { const o = led[r.ledger] || {}; return '<tr><td>' + esc(r.ledger) + '</td><td><select data-stset="dep.led.' + esc(r.ledger) + '.block">' + S2.IT_BLOCKS.map(b => '<option value="' + b.id + '"' + (b.id === r.block ? ' selected' : '') + '>' + esc(b.name + ' (' + b.rate + '%)') + '</option>').join('') + '</select></td><td><input class="in" style="width:64px" type="number" step="0.01" data-stset="dep.led.' + esc(r.ledger) + '.itRate" value="' + (o.itRate != null ? o.itRate : '') + '" placeholder="' + r.itRate + '"></td><td><input class="in" style="width:64px" type="number" step="0.5" data-stset="dep.led.' + esc(r.ledger) + '.life" value="' + (o.life != null ? o.life : '') + '" placeholder="' + r.life + '"></td><td><input class="in" style="width:56px" type="number" step="0.5" data-stset="dep.led.' + esc(r.ledger) + '.rv" value="' + (o.rv != null ? o.rv : '') + '" placeholder="' + r.rv + '"></td><td><select data-stset="dep.led.' + esc(r.ledger) + '.method"><option value="">Default</option><option value="WDV"' + (o.method === 'WDV' ? ' selected' : '') + '>WDV</option><option value="SLM"' + (o.method === 'SLM' ? ' selected' : '') + '>SLM</option></select></td><td><input class="in" style="width:100px" type="number" data-stset="dep.led.' + esc(r.ledger) + '.cost" value="' + (o.cost != null ? o.cost : '') + '" placeholder="' + Math.round(r.open) + '"></td></tr>'; }).join('') + '</tbody></table></div>';
      h += '<h3>Income-tax blocks: rate and opening written down value (from last year\'s Annexure A)</h3><div class="tw"><table class="ltab"><thead><tr><th>Block</th><th class="n">Rate %</th><th class="n">Opening WDV</th><th class="n">Tally opening balance</th></tr></thead><tbody>' + DP.blocks.map(b => { const o = blk[b.block] || {}; return '<tr><td>' + esc(b.name) + '</td><td><input class="in" style="width:64px" type="number" step="0.01" data-stset="dep.blk.' + b.block + '.rate" value="' + (o.rate != null ? o.rate : '') + '" placeholder="' + b.rate + '"></td><td><input class="in" style="width:120px" type="number" data-stset="dep.blk.' + b.block + '.open" value="' + (o.open != null ? o.open : '') + '" placeholder="' + Math.round(b.opening) + '"></td><td class="n">' + money(b.bookOpen) + '</td></tr>'; }).join('') + '</tbody></table></div>';
    }
    return h;
  };
  function depWorkbook() {
    const DP = depData(), R = st.R, head = t => [[st.M.company + ' - ' + t], [dmy(R.period.from) + ' to ' + dmy(R.period.to)], []];
    const S = [];
    S.push({ name: 'Summary', headRow: 3, totals: [], rows: head('Depreciation summary').concat([['Item', 'Amount'], ['Depreciation booked in Tally', DP.T.booked], ['As per Companies Act', DP.T.ca], ['As per Income-tax Act', DP.T.it], ['Basis chosen', DP.basis === 'ca' ? 'Companies Act' : 'Income-tax'], ['To book (short) / excess', DP.T.shortfall], ['Closing value in Tally', DP.T.close], ['Closing value after Companies Act depreciation', DP.T.bookCloseCA], ['Income-tax written down value at end', DP.T.itClose], ['Deferred tax liability / (asset)', DP.T.defTax], ['Half rate if used less than (days)', DP.halfDays]]) });
    S.push({ name: 'Asset-wise', headRow: 3, totals: [], rows: head('Asset-wise depreciation').concat([['Asset ledger', 'Income-tax block', 'Opening', 'Additions', 'Sold / removed', 'Life (years)', 'Companies Act rate %', 'Companies Act depreciation', 'Income-tax rate %', 'Income-tax depreciation (share)', 'Booked in Tally', 'Booked less CA', 'Closing in Tally']]).concat(DP.rows.map(r => [r.ledger, r.blockName, r.open, r.adds, r.saleCost, r.life, r.caRate, r.ca, r.itRate, r.itDep, r.booked, r.diff, r.close])) });
    S.push({ name: 'Annexure A blocks', headRow: 3, totals: [], rows: head('Annexure A: Income-tax depreciation by block').concat([['Block of assets', 'Rate %', 'WDV at start', 'Additions full', 'Additions less than ' + DP.halfDays + ' days', 'Sale deducted', 'Depreciation', 'WDV at end', 'Short-term capital gain']]).concat(DP.blocks.map(b => [b.name, b.rate, b.opening, b.addF, b.addH, b.sale, b.dep, b.closing, b.stcg])) });
    S.push({ name: 'Additions', headRow: 3, totals: [], rows: head('Additions').concat([['Date', 'Asset', 'Party', 'Cost', 'Days used', 'Rate applied', 'Voucher']]).concat(DP.adds.map(a => [dmy(a.date), a.ledger, a.party, a.amt, a.days, a.half ? 'Half' : 'Full', a.vtype + ' ' + a.vno])) });
    S.push({ name: 'Sales', headRow: 3, totals: [], rows: head('Sales and write-offs').concat([['Date', 'Asset', 'Buyer', 'Removed from ledger', 'Sale amount', 'Profit / (loss)']]).concat(DP.sales.map(s => [dmy(s.date), s.ledger, s.party, s.cost, s.proceeds, s.plBook])) });
    S.push({ name: 'Journal to pass', headRow: 3, totals: [], rows: head('Depreciation journal').concat([['Asset ledger (Cr)', 'Required', 'Booked', 'Journal for']]).concat(DP.rows.map(r => { const w = DP.basis === 'ca' ? r.ca : r.itDep; return [r.ledger, Math.round(w), Math.round(r.booked), Math.round(w - r.booked)]; })) });
    download(XLSX.workbook(S), 'Depreciation - ' + fileBase() + '.xlsx');
  }

  // ---------------------------------------------------------------- GSTR-2B
  function g2bRecs() { const g = st.settings.g2b; return g && g.rows ? g.rows : []; }
  function g2bData() {
    const key = st.R.period.from + st.R.period.to + JSON.stringify(st.settings.rec2b || {}) + (st.settings.g2b ? st.settings.g2b.at : '') + (st.M.extractedAt || '');
    if (st.g2bCache && st.g2bCache.key === key) return st.g2bCache.d;
    const d = S2.rec2b(st.M, st.R.period, g2bRecs().map(r => Object.assign({}, r)), st.settings); st.g2bCache = { key, d }; return d;
  }
  const g2bCols = [{ k: 'gstin', h: 'GSTIN of supplier' }, { k: 'party', h: 'Supplier' }, { k: 'status', h: 'Result' }, { k: 'remark', h: 'Remark' }, { k: 'invBooks', h: 'Invoice no. (books)' }, { k: 'inv2b', h: 'Invoice no. (GSTR-2B)' }, { k: 'dateBooks', h: 'Date (books)', f: 'date' }, { k: 'date2b', h: 'Date (2B)', f: 'date' }, { k: 'valueBooks', h: 'Invoice value (books)', f: 'money' }, { k: 'value2b', h: 'Invoice value (2B)', f: 'money' }, { k: 'taxBooks', h: 'Taxable (books)', f: 'money' }, { k: 'tax2b', h: 'Taxable (2B)', f: 'money' }, { k: 'igstB', h: 'IGST (books)', f: 'money' }, { k: 'igst2', h: 'IGST (2B)', f: 'money' }, { k: 'cgstB', h: 'CGST (books)', f: 'money' }, { k: 'cgst2', h: 'CGST (2B)', f: 'money' }, { k: 'sgstB', h: 'SGST (books)', f: 'money' }, { k: 'sgst2', h: 'SGST (2B)', f: 'money' }];
  V.g2b = R => {
    const U = stUi('g2b'); U.view = U.view || 'sum'; const recs = g2bRecs(), O = st.settings.rec2b || {};
    let h = '<div class="subpills"><label class="mini" style="cursor:pointer">Import GSTR-2B file (Excel, JSON or CSV)<input type="file" id="g2bFile" accept=".xlsx,.json,.csv" style="display:none"></label>' + (recs.length ? '<button class="mini" id="g2bClear">Remove imported 2B</button>' : '') + '<span class="sp"></span>' + (recs.length ? '<button class="mini" id="g2bXl">Excel: reconciliation sheets</button>' : '') + '</div>';
    h += '<p class="plain">Download GSTR-2B from the GST portal (Returns, GSTR-2B, Download Excel or JSON) and import it here. Every purchase voucher in Tally that carries input GST is matched to GSTR-2B on supplier GSTIN and invoice number. In the invoice number, spaces, dots, slashes, hyphens and all other symbols are ignored, and capital or small letters do not matter, so "SST/2025-26/0101" and "SST 2025-26 0101" are the same invoice. The supplier invoice number should be typed in the Reference field of the Tally purchase voucher.</p>';
    if (!recs.length) return h + '<div class="warnbox">No GSTR-2B has been imported yet. Choose the file above. Nothing leaves this computer: the file is read here and kept in this dashboard only.</div>';
    h += '<div class="subpills"><span class="note">Imported: ' + esc(st.settings.g2b.name) + ' (' + recs.length + ' lines, ' + esc(new Date(st.settings.g2b.at).toLocaleString()) + ')</span> <label class="chk">Allowed difference Rs <input class="in" style="width:56px" type="number" data-stset="rec2b.tol" value="' + (O.tol != null ? O.tol : 1) + '"></label> <label class="chk"><input type="checkbox" data-stset="rec2b.zeros"' + (O.zeros ? ' checked' : '') + '> also ignore zeros in front of the number (INV-001 = INV-1)</label> <label class="chk"><input type="checkbox" data-stset="rec2b.allRows"' + (O.allRows ? ' checked' : '') + '> use every 2B line, whatever its date</label></div>';
    const G = g2bData(), T = G.T;
    const tabs = [['sum', 'Summary'], ['all', 'All invoices (' + G.rows.length + ')'], ['mm', 'Mismatch (' + T.mismatch + ')'], ['ob', 'Only in books (' + T.onlyBooks + ')'], ['o2', 'Only in 2B (' + T.only2B + ')'], ['ok', 'Matched (' + T.match + ')'], ['sup', 'Supplier-wise']];
    h += '<div class="subpills">' + tabs.map(t => '<button class="mini' + (U.view === t[0] ? ' on' : '') + '" data-stv="g2b:' + t[0] + '">' + esc(t[1]) + '</button>').join('') + '</div>';
    if (U.view === 'sum') {
      h += kpis([{ label: 'Purchase invoices in books', value: T.books }, { label: 'Lines in GSTR-2B', value: T.gb }, { label: 'Matched', value: T.match, status: 'good' }, { label: 'Mismatch', value: T.mismatch, status: T.mismatch ? 'bad' : 'good' }, { label: 'In books, not in 2B: ITC at risk', value: short(T.atRisk), sub: T.onlyBooks + ' invoices', status: T.atRisk > 1 ? 'bad' : 'good' }, { label: 'In 2B, not in books', value: short(T.unbooked), sub: T.only2B + ' invoices', status: T.unbooked > 1 ? 'bad' : 'good' }]);
      h += grid(card('ITC: books against GSTR-2B', barH([{ label: 'ITC claimed in books (invoices)', value: T.itcBooks, color: COLORS[0] }, { label: 'ITC shown in GSTR-2B', value: T.itc2b, color: COLORS[2] }, { label: 'Matched ITC', value: T.itcMatched, color: COLORS[5] }, { label: 'At risk: in books only', value: T.atRisk, color: COLORS[7] }, { label: 'Not yet booked: in 2B only', value: T.unbooked, color: COLORS[3] }], { max: 6 })), card('Invoices by result', donut([{ label: 'Matched', value: T.match, color: COLORS[2] }, { label: 'Mismatch', value: T.mismatch, color: COLORS[3] }, { label: 'Only in books', value: T.onlyBooks, color: COLORS[7] }, { label: 'Only in 2B', value: T.only2B, color: COLORS[1] }], {})));
      const il = Object.keys(G.itcLedger).map(k => ({ head: k, books: Math.round(G.itcLedger[k]) }));
      h += table({ id: 'g2bsum', title: 'Suppliers needing attention', cols: [{ k: 'party', h: 'Supplier' }, { k: 'gstin', h: 'GSTIN' }, { k: 'n', h: 'Invoices', f: 'int', sum: false }, { k: 'match', h: 'Matched', f: 'int', sum: false }, { k: 'mismatch', h: 'Mismatch', f: 'int', sum: false }, { k: 'onlyBooks', h: 'Only in books', f: 'int', sum: false }, { k: 'only2B', h: 'Only in 2B', f: 'int', sum: false }, { k: 'itcBooks', h: 'ITC in books', f: 'money' }, { k: 'itc2b', h: 'ITC in 2B', f: 'money' }], rows: G.suppliers.filter(s => s.mismatch + s.onlyBooks + s.only2B > 0), limit: 20, total: false });
      h += '<p class="note">Input GST posted to the input ledgers in the period (all vouchers): ' + il.map(x => x.head + ' ' + money(x.books)).join(' · ') + '. The difference from the invoice list above is credit entered through journals, expense payments without a supplier, reverse charge and opening balances.</p>';
    } else {
      const f = { all: () => true, mm: r => r.status === 'Mismatch', ob: r => r.status === 'Only in books', o2: r => r.status === 'Only in 2B', ok: r => r.status === 'Match' }[U.view];
      if (U.view === 'sup') h += table({ id: 'g2bsup', title: 'Supplier-wise reconciliation', cols: [{ k: 'party', h: 'Supplier' }, { k: 'gstin', h: 'GSTIN' }, { k: 'n', h: 'Invoices', f: 'int', sum: false }, { k: 'match', h: 'Matched', f: 'int', sum: false }, { k: 'mismatch', h: 'Mismatch', f: 'int', sum: false }, { k: 'onlyBooks', h: 'Only in books', f: 'int', sum: false }, { k: 'only2B', h: 'Only in 2B', f: 'int', sum: false }, { k: 'itcBooks', h: 'ITC in books', f: 'money' }, { k: 'itc2b', h: 'ITC in 2B', f: 'money' }], rows: G.suppliers, showAll: true });
      else h += table({ id: 'g2b_' + U.view, title: 'GSTR-2B reconciliation', cols: g2bCols, rows: G.rows.filter(f), limit: 500, note: 'Result "Match" means GSTIN, invoice number (after removing spaces and symbols), date, taxable value and each tax agree within Rs ' + (O.tol != null ? O.tol : 1) + '. Otherwise the remark says exactly what differs.' });
    }
    return h;
  };
  function g2bWorkbook() {
    const G = g2bData(), R = st.R, head = t => [[st.M.company + ' - ' + t], [dmy(R.period.from) + ' to ' + dmy(R.period.to)], []];
    const H = g2bCols.map(c => c.h);
    const body = rows => rows.map(r => g2bCols.map(c => { const v = r[c.k]; return c.f === 'date' ? dmy(v) : (v == null ? '' : (typeof v === 'number' ? Math.round(v * 100) / 100 : v)); }));
    const S = [];
    S.push({ name: 'Summary', headRow: 3, totals: [], rows: head('GSTR-2B reconciliation summary').concat([['Item', 'Number', 'ITC amount'], ['Purchase invoices in books', G.T.books, G.T.itcBooks], ['Lines in GSTR-2B', G.T.gb, G.T.itc2b], ['Matched', G.T.match, G.T.itcMatched], ['Mismatch', G.T.mismatch, G.T.mmDiff], ['In books, not in 2B (ITC at risk)', G.T.onlyBooks, G.T.atRisk], ['In 2B, not in books', G.T.only2B, G.T.unbooked]]) });
    S.push({ name: 'All invoices', headRow: 3, totals: [], rows: head('Reconciliation: all invoices').concat([H]).concat(body(G.rows)) });
    S.push({ name: 'Mismatch', headRow: 3, totals: [], rows: head('Mismatch').concat([H]).concat(body(G.rows.filter(r => r.status === 'Mismatch'))) });
    S.push({ name: 'Only in books', headRow: 3, totals: [], rows: head('In books, not in GSTR-2B').concat([H]).concat(body(G.rows.filter(r => r.status === 'Only in books'))) });
    S.push({ name: 'Only in 2B', headRow: 3, totals: [], rows: head('In GSTR-2B, not in books').concat([H]).concat(body(G.rows.filter(r => r.status === 'Only in 2B'))) });
    S.push({ name: 'Matched', headRow: 3, totals: [], rows: head('Matched').concat([H]).concat(body(G.rows.filter(r => r.status === 'Match'))) });
    S.push({ name: 'Supplier-wise', headRow: 3, totals: [], rows: head('Supplier-wise').concat([['Supplier', 'GSTIN', 'Invoices', 'Matched', 'Mismatch', 'Only in books', 'Only in 2B', 'ITC in books', 'ITC in 2B']]).concat(G.suppliers.map(s => [s.party, s.gstin, s.n, s.match, s.mismatch, s.onlyBooks, s.only2B, Math.round(s.itcBooks), Math.round(s.itc2b)])) });
    download(XLSX.workbook(S), 'GSTR-2B reconciliation - ' + fileBase() + '.xlsx');
  }

  // ---------------------------------------------------------------- Form 3CD
  function cd3Data() {
    const R = st.R, per = R.period, S = st.settings;
    const D = tdsData(), P_ = depData(), PF = pfData();
    const clauses = CD3.build({ M: st.M, R, per, S, D, P: P_, PF });
    return { clauses, D, P: P_, PF, annexB: CD3.annexB(R, prevFyR()) };
  }
  const STAT_LAB = { auto: ['good', 'From the books'], nil: ['', 'Nil in the books'], input: ['', 'Entered by auditor'], na: ['bad', 'Report not possible due to data entry'] };
  const IN_OK = { '9': 1, '12': 1, '15': 1, '16': 1, '17': 1, '19': 1, '21': 1, '22': 1, '24': 1, '25': 1, '28': 1, '29': 1, '30A': 1, '30B': 1, '30C': 1, '32': 1, '33': 1, '36': 1, '37': 1, '38': 1, '39': 1, '41': 1, '42': 1, '43': 1 };
  function cdBlock(b, id) {
    if (b.t === 'text') return '<p class="plain">' + esc(b.text) + '</p>';
    return table({ id: 'cd_' + id + '_' + (b.title || '').replace(/[^A-Za-z0-9]/g, '').slice(0, 12), title: b.title, cols: b.cols, rows: b.rows, total: b.total === true ? undefined : false, showAll: true, limit: 400 });
  }
  V.cd3 = R => {
    const U = stUi('cd3'); U.view = U.view || 'cl'; const CDs = (st.settings.cd3 = st.settings.cd3 || {}), A = CDs.a || {};
    const X = cd3Data(), cnt = k => X.clauses.filter(c => c.status === k).length, per = R.period, newAct = per.to >= '2026-04-01';
    const tabs = [['cl', 'Clause-wise report (1 to 44)'], ['need', 'Data still to enter (' + cnt('na') + ')'], ['pf', 'PF, ESIC and professional tax'], ['aa', 'Annexure A: depreciation'], ['ab', 'Annexure B: turnover and profit']];
    let h = '<div class="subpills">' + tabs.map(t => '<button class="mini' + (U.view === t[0] ? ' on' : '') + '" data-stv="cd3:' + t[0] + '">' + esc(t[1]) + '</button>').join('') + '<span class="sp"></span><button class="mini" id="cdXl">Excel: whole report</button><button class="mini" id="cdPrint">Print / PDF</button></div>';
    h += '<p class="plain">Report of particulars for the tax audit, clause by clause, filled from the Tally books for ' + dmy(per.from) + ' to ' + dmy(per.to) + '. Each clause says where its figures came from. Where the books cannot answer, the clause says <b>"' + CD3.NA + '"</b> and tells you what to enter. ' + (newAct ? 'For this tax year the audit report is <b>Form 26 under section 63 of the Income-tax Act, 2025</b> (it replaces Forms 3CA, 3CB and 3CD).' : 'For this year the report is Form 3CD under section 44AB of the 1961 Act (section 63 of the Income-tax Act, 2025 from 1 April 2026).') + ' Clause numbers follow Form 3CD; the Form 26 part (by subject) is shown beside each clause.</p>';
    h += '<p class="note">Section numbers of the Income-tax Act, 2025 shown here: 44AB is 63, 44AA is 62, 32 is 33, 43B is 37, 40A is 36, 43 is 41, TDS is 393 and 398, 269ST is 186(1). Other sections are shown by the number printed in Form 3CD until the new number is confirmed.</p>';
    h += kpis([{ label: 'Clauses filled from books', value: cnt('auto') + cnt('nil'), status: 'good' }, { label: 'Entered by auditor', value: cnt('input') }, { label: 'Data still to enter', value: cnt('na'), status: cnt('na') ? 'bad' : 'good' }]);
    if (U.view === 'cl' || U.view === 'need') h += '<details' + (U.view === 'need' ? ' open' : '') + '><summary><b>Assessee details and related parties (click to type once: used in clauses 1 to 14, 23 and 34)</b></summary><div class="tw"><table class="ltab"><tbody>' +
      [['name', 'Name of the assessee', M => st.M.company], ['addr', 'Address (clause 2)'], ['pan', 'PAN (clause 3)'], ['tan', 'TAN (clause 34)'], ['gstin', 'GSTIN (clause 4)'], ['status', 'Status (clause 5), e.g. Company / Firm / LLP'], ['opt', 'Section opted for (clause 8a), e.g. Yes, section 115BAA'], ['nature', 'Nature of business (clause 10)'], ['booksAt', 'Address where books are kept (clause 11)'], ['method', 'Method of accounting (clause 13)'], ['valuation', 'Method of valuation of closing stock (clause 14)'], ['fi', 'Clause 31: lenders that are banks / financial institutions (names, comma-separated; names with bank, finance, NBFC etc. are left out automatically)']].map(r => '<tr><td style="width:340px">' + esc(r[1]) + '</td><td><input class="in" style="width:100%" data-stset="cd3.a.' + r[0] + '" value="' + esc(A[r[0]] || '') + '"' + (r[0] === 'name' ? ' placeholder="' + esc(st.M.company) + '"' : '') + '></td></tr>').join('') + '</tbody></table></div>' +
      '<p class="note">Related parties for clause 23: one per line as <b>ledger name | relation</b> (the name must be a ledger in Tally).</p><textarea class="in" rows="3" style="width:100%" data-stset="cd3.relText">' + esc(CDs.relText || (CDs.rel || []).map(r => r.name + ' | ' + (r.relation || '')).join('\n')) + '</textarea>' +
      '<p class="note">Date on which the TDS statements were furnished (clause 34(b)):</p><div class="subpills">' + [1, 2, 3, 4].map(q => '<label class="chk">Q' + q + ' <input class="in" type="date" data-stset="cd3.filed.Q' + q + '" value="' + esc(((CDs.filed || {})['Q' + q]) || '') + '"></label>').join('') + '</div></details>';
    if (U.view === 'cl' || U.view === 'need') {
      X.clauses.filter(c => U.view === 'cl' || c.status === 'na').forEach(c => {
        const sl = STAT_LAB[c.status];
        h += '<section class="card cdc"><h3><span class="cdn">' + (c.part === 'A' ? 'Part A · ' : 'Part B · ') + 'Clause ' + esc(c.no) + '</span> ' + esc(c.title) + '</h3><div class="cdt">' + chip(sl[0], sl[1]) + (f26tag(c.no) ? ' <span class="note">Form 26 part: ' + esc(f26tag(c.no)) + '</span>' : '') + '</div>' + c.blocks.map(b => cdBlock(b, c.id)).join('');
        if (IN_OK[c.id]) h += '<details><summary class="note">Auditor\'s entry for clause ' + esc(c.no) + (c.status === 'input' ? ' (entered)' : '') + '</summary><textarea class="in" rows="3" style="width:100%" data-stset="cd3.in.' + c.id + '" placeholder="Type the answer, Nil, or No">' + esc((CDs.in || {})[c.id] || '') + '</textarea></details>';
        h += '</section>';
      });
    } else if (U.view === 'pf') {
      const PF = X.PF;
      h += '<p class="plain">Employees\' contribution deducted from salary (PF, ESIC, professional tax) is allowed as a business expense only if deposited by its due date (clause 20(b), section 36(1)(va) of the 1961 Act). The employer\'s own share is allowed if paid by the due date of the return of income (clause 26, section 43B(b) of the 1961 Act; section 37 of the Income-tax Act, 2025). Due dates used: PF and ESIC the 15th of the next month; professional tax the 30th of the next month. Check the due date for your state.</p>';
      if (!PF.found) h += '<div class="warnbox">' + CD3.NA + ': no PF, ESIC or professional-tax ledger found in the books. Name the ledgers with the words PF, Provident Fund, ESIC or Professional Tax.</div>';
      else {
        h += kpis([{ label: 'Employees\' share deducted', value: short(PF.T.employee) }, { label: 'Employer\'s share booked', value: short(PF.T.employer) }, { label: 'Deposited', value: short(PF.T.paid), status: 'good' }, { label: 'Not deposited', value: short(PF.T.unpaid), status: PF.T.unpaid > 1 ? 'bad' : 'good' }, { label: 'Deposited after due date', value: short(PF.T.late), status: PF.T.late > 1 ? 'bad' : 'good' }]);
        h += table({ id: 'pfrows', title: 'Month-wise: deduction, due date and deposit', cols: [{ k: 'fund', h: 'Fund' }, { k: 'month', h: 'Month' }, { k: 'employee', h: 'Employees\' share', f: 'money' }, { k: 'employer', h: 'Employer\'s share', f: 'money' }, { k: 'total', h: 'Total due', f: 'money' }, { k: 'due', h: 'Due date', f: 'date' }, { k: 'paid', h: 'Deposited', f: 'money' }, { k: 'paidOn', h: 'Last deposit date', f: 'date' }, { k: 'late', h: 'Of which after due date', f: 'money' }, { k: 'unpaid', h: 'Not deposited', f: 'money' }, { k: 'status', h: 'Status' }], rows: PF.rows, showAll: true, note: 'Deposits are matched to months oldest first. The opening balance of the payable ledger is cleared before the new months.' });
        h += table({ id: 'pfbal', title: 'Ledger balances', cols: [{ k: 'ledger', h: 'Ledger' }, { k: 'fund', h: 'Fund' }, { k: 'open', h: 'Opening (credit is negative)', f: 'money' }, { k: 'close', h: 'Closing', f: 'money' }], rows: PF.closing, total: false });
        h += '<p class="note">Employee and employer shares are told apart by the ledger names (Employee / Employer) or, if one ledger holds both, by the employer-expense ledger debited in the same voucher. If the split looks wrong, use separate ledgers for the two shares.</p>';
      }
    } else if (U.view === 'aa') {
      const DP = X.P;
      h += '<p class="plain">Particulars of depreciation allowable as per the Income-tax Act (Form 3CD clause 18, Annexure A), by block of assets. Change rates and opening values on the Depreciation tab (Set-up).</p>';
      h += table({ id: 'cdaa', title: 'Annexure A', cols: [{ k: 'name', h: 'Description of asset / block of assets' }, { k: 'rate', h: 'Rate of depreciation %', f: 'rnum', sum: false }, { k: 'opening', h: 'Actual cost or written down value at start of year', f: 'money' }, { k: 'addF', h: 'Additions: used ' + DP.halfDays + ' days or more', f: 'money' }, { k: 'addH', h: 'Additions: used less than ' + DP.halfDays + ' days', f: 'money' }, { k: 'sale', h: 'Deductions: sale amount', f: 'money' }, { k: 'dep', h: 'Depreciation allowable', f: 'money' }, { k: 'closing', h: 'Written down value at end of year', f: 'money' }], rows: DP.blocks, showAll: true });
      DP.blocks.forEach(b => {
        const ad = DP.adds.filter(a => a.block === b.block).map((a, i) => ({ sl: i + 1, particulars: a.ledger, more: a.half ? 0 : a.amt, less: a.half ? a.amt : 0, put: a.date, party: a.party, total: a.amt }));
        if (ad.length) h += table({ id: 'cdaa_' + b.block, title: 'Addition / deduction in fixed assets during the year: block ' + b.name + ' (' + b.rate + '%)', cols: [{ k: 'sl', h: 'S.No.', f: 'int', sum: false }, { k: 'particulars', h: 'Particulars' }, { k: 'party', h: 'Supplier' }, { k: 'more', h: 'Used ' + DP.halfDays + ' days or more', f: 'money' }, { k: 'less', h: 'Used less than ' + DP.halfDays + ' days', f: 'money' }, { k: 'put', h: 'Date of put to use', f: 'date' }, { k: 'total', h: 'Total', f: 'money' }], rows: ad, showAll: true });
      });
    } else if (U.view === 'ab') {
      const B = X.annexB; const fm = (v, f) => v == null ? 'n.a.' : (f === 'pct' ? v.toFixed(2) + '%' : Math.round(v).toLocaleString('en-IN'));
      h += table({ id: 'cdab', title: 'Annexure B (clause 40): turnover, gross profit etc.', cols: [{ k: 'p', h: 'Particulars' }, { k: 'a', h: 'Current year (' + dmy(per.from) + ' to ' + dmy(per.to) + ')' }, { k: 'b', h: 'Preceding year' }], rows: B.rows.map(r => ({ p: r.p, a: fm(r.a, r.f), b: r.b == null ? 'Not in the Tally data extracted' : fm(r.b, r.f) })), total: false, note: 'Gross profit is sales plus change in stock less purchases and direct expenses. The preceding year is read from the same Tally data; if Tally holds only one year, that column shows "Not in the Tally data extracted".' });
    }
    return h;
  };
  function cd3Workbook() {
    const X = cd3Data(), R = st.R, head = t => [[st.M.company + ' - ' + t], [dmy(R.period.from) + ' to ' + dmy(R.period.to)], []];
    const S = [];
    const cl = [['Part', 'Clause', 'Particulars', 'Status', 'Form 26 part (by subject)', 'Answer / details']];
    X.clauses.forEach(c => { const det = c.blocks.map(b => b.t === 'text' ? b.text : b.title + ' (' + b.rows.length + ' rows: see sheet "Cl ' + c.no + '")').join(' | '); cl.push([c.part, c.no, c.title, STAT_LAB[c.status][1], f26tag(c.no), det]); });
    S.push({ name: 'Clauses', headRow: 3, totals: [], rows: head('Form 3CD clause-wise report').concat(cl) });
    const used = {};
    X.clauses.forEach(c => c.blocks.filter(b => b.t === 'table').forEach(b => { const nm = ('Cl ' + c.no).slice(0, 28); let n = nm, i = 2; while (used[n]) n = nm + ' ' + (i++); used[n] = 1; S.push({ name: n, headRow: 3, totals: [], rows: head('Clause ' + c.no + ': ' + b.title).concat([b.cols.map(x => x.h)]).concat(b.rows.map(r => b.cols.map(x => { const v = r[x.k]; return x.f === 'date' ? dmy(v) : (v == null ? '' : v); }))) }); }));
    S.push({ name: 'PF ESIC', headRow: 3, totals: [], rows: head('PF, ESIC and professional tax').concat([['Fund', 'Month', 'Employee share', 'Employer share', 'Total', 'Due date', 'Deposited', 'Last deposit', 'After due date', 'Not deposited', 'Status']]).concat(X.PF.rows.map(r => [r.fund, r.month, r.employee, r.employer, r.total, dmy(r.due), r.paid, dmy(r.paidOn), r.late, r.unpaid, r.status])) });
    S.push({ name: 'Annexure A', headRow: 3, totals: [], rows: head('Annexure A').concat([['Block', 'Rate %', 'WDV at start', 'Additions full', 'Additions less than ' + X.P.halfDays + ' days', 'Sale', 'Depreciation', 'WDV at end']]).concat(X.P.blocks.map(b => [b.name, b.rate, b.opening, b.addF, b.addH, b.sale, b.dep, b.closing])) });
    S.push({ name: 'Annexure B', headRow: 3, totals: [], rows: head('Annexure B').concat([['Particulars', 'Current year', 'Preceding year']]).concat(X.annexB.rows.map(r => [r.p, r.a == null ? '' : Math.round(r.a * 100) / 100, r.b == null ? 'Not in data' : Math.round(r.b * 100) / 100])) });
    download(XLSX.workbook(S), 'Form 3CD report - ' + fileBase() + '.xlsx');
  }

  // ---------------------------------------------------------------- CEO summary
  function ceoNums(R) {
    const pl = R.pl, M = st.M, per = R.period, P1 = E.addDays(per.to, 1), sales = pl.totalSales, days = Math.max(1, R.period.days || 365);
    const bal = cls => Object.values(M.ledgers).filter(L => L.cls === cls).reduce((a, L) => a + E.balanceAt(M, L, P1), 0);
    const cash = bal('cash') + bal('bank'), debtors = R.debtors.T.closing, cred = R.suppliersOnly.T.closing + R.contractors.T.closing;
    const stock = Object.values(M.ledgers).filter(L => L.cls === 'stock').reduce((a, L) => a + E.balanceAt(M, L, P1), 0) || pl.closingStock;
    const loans = bal('loan'), bankOD = Object.values(M.ledgers).filter(L => L.cls === 'bank' && E.balanceAt(M, L, P1) < 0).reduce((a, L) => a - E.balanceAt(M, L, P1), 0);
    const advance = bal('advance') + bal('otherasset'), otherLiab = -(bal('otherliab') + bal('provision')), tax = -Object.values(M.ledgers).filter(L => L.cls === 'tax').reduce((a, L) => a + E.balanceAt(M, L, P1), 0);
    const CA = Math.max(cash, 0) + debtors + stock + Math.max(advance, 0), CL = cred + Math.max(otherLiab, 0) + Math.max(tax, 0) + bankOD;
    const cls = pl.byClass || {}, direct = (cls.purchase || 0) + (cls.dexp || 0), gp = sales + (pl.closingStock - pl.openingStock) - direct;
    const intr = Object.values(M.ledgers).filter(L => /^(iexp|dexp)$/.test(L.cls) && /interest|finance|bank charge/i.test(L.name)).reduce((a, L) => a + L.entries.filter(e => e.v.date >= per.from && e.v.date <= per.to).reduce((x, e) => x + e.l.amt, 0), 0);
    const nw = -(bal('capital')) + pl.profit, d2 = (Math.max(loans * -1, 0) + bankOD);
    return { sales, gp, gpm: P(gp, sales), npm: P(pl.profit, sales), cash, debtors, cred, stock, CA, CL, cr: CL ? CA / CL : null, qr: CL ? (CA - stock) / CL : null, dd: R.debtors.T.turnoverDays, cd: R.creditors.T.turnoverDays, intr, ic: intr > 0 ? (pl.profit + intr) / intr : null, nw, de: nw > 0 ? d2 / nw : null, d2, days };
  }
  V.ceo = R => {
    const pl = R.pl, N = ceoNums(R), pv = R.prev, chg = (a, b) => (b && Math.abs(b) > 0.5) ? (a - b) / Math.abs(b) * 100 : null;
    const accs = Object.values(R.cf.accounts), ex = pl.exp || {}, mlist = R.months.filter(x => x.month >= R.period.from.slice(0, 7) && x.month <= R.period.to.slice(0, 7));
    let TD = null, DP = null, PF = null; try { TD = tdsData(); DP = depData(); PF = pfData(); } catch (e) { }
    const G = g2bRecs().length ? g2bData() : null;
    let h = '<p class="plain">One page for the owner or CEO: how the business is doing, where the money is, what needs a decision and what statutory items are pending. Everything is from the Tally data for ' + dmy(R.period.from) + ' to ' + dmy(R.period.to) + '.</p>';
    h += kpis([
      { label: 'Turnover', value: short(N.sales), sub: pv ? (chg(N.sales, pv.totalSales) >= 0 ? '▲ ' : '▼ ') + pct(Math.abs(chg(N.sales, pv.totalSales) || 0)) + ' vs previous period' : '' },
      { label: 'Gross profit', value: short(N.gp), sub: pct(N.gpm) + ' of sales' },
      { label: 'Net profit', value: short(pl.profit), sub: pct(N.npm) + ' of sales', status: pl.profit < 0 ? 'bad' : 'good' },
      { label: 'Cash and bank', value: short(N.cash), status: N.cash < 0 ? 'bad' : '' },
      { label: 'Customers owe', value: short(N.debtors), sub: 'over ' + R.overdueDays + ' days: ' + short(R.debtors.T.ageing.over), status: R.debtors.T.ageing.over > 0.25 * Math.max(N.debtors, 1) ? 'bad' : '' },
      { label: 'We owe suppliers and contractors', value: short(N.cred) }]);
    h += grid(card('Sales, expenses and profit by month', lineChart(mlist.map(x => x.month), [{ name: 'Sales', values: mlist.map(x => x.sales), color: COLORS[2] }, { name: 'Expenses', values: mlist.map(x => x.exp), color: COLORS[1] }, { name: 'Profit', values: mlist.map(x => (x.sales || 0) + (x.otherInc || 0) - (x.exp || 0)), color: COLORS[0] }], { catLabel: mon })),
      card('Where each Rs 100 of sales goes', barH(Object.keys(ex).map(k => ({ label: k, value: P(ex[k], N.sales) })).filter(x => x.value).sort((a, b) => b.value - a.value), { fmt: 'pct', color: COLORS[1], max: 9 })));
    h += grid(card('Money to receive: age of customer dues', donut([{ label: '0-30 days', value: R.debtors.T.ageing.b30, color: COLORS[2] }, { label: '31-60 days', value: R.debtors.T.ageing.b60, color: COLORS[0] }, { label: '61-90 days', value: R.debtors.T.ageing.b90, color: COLORS[3] }, { label: '91-180 days', value: R.debtors.T.ageing.b180, color: COLORS[1] }, { label: 'Over 180 days', value: R.debtors.T.ageing.over, color: COLORS[7] }], {})),
      card('Bank and cash balances today', barH(accs.map(a => ({ label: a.name, value: a.closing })).sort((a, b) => b.value - a.value), { max: 8 })));
    const rag = (v, good, ok, inv) => v == null ? '' : (inv ? (v <= good ? 'good' : v <= ok ? 'warn' : 'bad') : (v >= good ? 'good' : v >= ok ? 'warn' : 'bad'));
    const rows = [
      { r: 'Gross profit margin', v: N.gpm, f: pct, s: '', m: 'Gross profit as % of sales' },
      { r: 'Net profit margin', v: N.npm, f: pct, s: rag(N.npm, 8, 3), m: 'Profit left from each Rs 100 of sales (8% or more is healthy, below 3% is thin)' },
      { r: 'Current ratio', v: N.cr, f: x => x.toFixed(2) + 'x', s: rag(N.cr, 1.33, 1), m: 'Short-term assets against short-term dues (banks like 1.33 or more)' },
      { r: 'Quick ratio', v: N.qr, f: x => x.toFixed(2) + 'x', s: rag(N.qr, 1, 0.75), m: 'As above without stock' },
      { r: 'Customer collection period', v: N.dd, f: x => Math.round(x) + ' days', s: rag(N.dd, 60, 90, true), m: 'Closing debtors against billing: days of billing lying with customers' },
      { r: 'Supplier payment period', v: N.cd, f: x => Math.round(x) + ' days', s: '', m: 'Closing creditors against bills: days of purchases owed' },
      { r: 'Interest cover', v: N.ic, f: x => x.toFixed(1) + 'x', s: rag(N.ic, 3, 1.5), m: '(Profit + interest) / interest; below 1.5 means interest takes most of the profit' },
      { r: 'Debt to net worth', v: N.de, f: x => x.toFixed(2) + 'x', s: rag(N.de, 1, 2, true), m: 'Borrowings per Rs 1 of owners funds' }
    ].filter(x => x.v != null && isFinite(x.v));
    h += '<div class="card"><h3>Key ratios</h3><div class="tw"><table class="plain"><thead><tr><th>Ratio</th><th class="n">Value</th><th>Reading</th><th>What it means</th></tr></thead><tbody>' + rows.map(x => '<tr><td>' + esc(x.r) + '</td><td class="n"><b>' + x.f(x.v) + '</b></td><td>' + (x.s ? chip(x.s, x.s === 'good' ? 'Good' : x.s === 'warn' ? 'Watch' : 'Weak') : '') + '</td><td>' + esc(x.m) + '</td></tr>').join('') + '</tbody></table></div></div>';
    // compliance snapshot
    const gstNet = R.gst && R.gst.netLiability;
    const comp = [];
    if (TD) comp.push({ a: 'TDS', t: 'Deducted ' + short(TD.tot.deducted) + ', deposited ' + short(TD.tot.paid) + (TD.tot.unpaid > 1 ? ', not deposited ' + short(TD.tot.unpaid) : ''), s: TD.tot.unpaid > 1 || TD.exceptions.some(e => e.sev === 'High') ? 'bad' : 'good', tab: 'tds', n: TD.exceptions.length + ' exceptions to check' });
    if (gstNet != null) comp.push({ a: 'GST', t: 'Net GST liability for the period ' + short(gstNet) + ' (output less input)', s: '', tab: 'gst', n: '' });
    if (PF && PF.found) comp.push({ a: 'PF / ESIC', t: 'Deposited ' + short(PF.T.paid) + ' of ' + short(PF.T.employee + PF.T.employer) + (PF.T.unpaid > 1 ? ', not deposited ' + short(PF.T.unpaid) : '') + (PF.T.late > 1 ? ', late ' + short(PF.T.late) : ''), s: PF.T.unpaid > 1 || PF.T.late > 1 ? 'bad' : 'good', tab: 'cd3', n: '' });
    if (DP && DP.rows.length) comp.push({ a: 'Depreciation', t: 'Booked ' + short(DP.T.booked) + ', required as per ' + (DP.basis === 'ca' ? 'Companies Act' : 'Income-tax Act') + ' ' + short(DP.T.required), s: Math.abs(DP.T.shortfall) > 1 ? 'warn' : 'good', tab: 'dep', n: '' });
    comp.push(G ? { a: 'GSTR-2B', t: G.T.match + ' invoices matched, ' + G.T.mismatch + ' mismatch, ' + G.T.onlyBooks + ' only in books (ITC at risk ' + short(G.T.atRisk) + ')', s: G.T.atRisk > 1 || G.T.mismatch ? 'bad' : 'good', tab: 'g2b', n: '' } : { a: 'GSTR-2B', t: 'Not imported yet. Import the file to check input credit.', s: 'warn', tab: 'g2b', n: '' });
    try { const c3 = cd3Data(); comp.push({ a: 'Form 3CD', t: c3.clauses.filter(c => c.status === 'na').length + ' of ' + c3.clauses.length + ' clauses still need data entry', s: c3.clauses.some(c => c.status === 'na') ? 'warn' : 'good', tab: 'cd3', n: '' }); } catch (e) { }
    h += '<div class="card"><h3>Statutory and compliance snapshot</h3><div class="tw"><table class="plain"><tbody>' + comp.map(c => '<tr><td><b>' + esc(c.a) + '</b></td><td>' + esc(c.t) + (c.n ? ' · ' + esc(c.n) : '') + '</td><td>' + (c.s ? chip(c.s, c.s === 'good' ? 'In order' : c.s === 'warn' ? 'Pending' : 'Attention') : '') + '</td><td><button class="mini" data-goto="' + c.tab + '">Open</button></td></tr>').join('') + '</tbody></table></div></div>';
    const sg = (R.suggestions || []).slice(0, 6);
    if (sg.length) h += '<div class="card"><h3>Decisions and follow-ups</h3><ul class="adv">' + sg.map(s => '<li>' + chip(s.level === 'high' ? 'bad' : s.level === 'medium' ? 'warn' : '', s.area) + ' ' + esc(s.text) + '</li>').join('') + '</ul></div>';
    return h;
  };

  // ---------------------------------------------------------------- bindings for the four screens
  function bindStat() {
    const v = $('#view');
    v.querySelectorAll('[data-stv]').forEach(b => b.onclick = () => { const p = b.dataset.stv.split(':'); stUi(p[0]).view = p[1]; render(); });
    v.querySelectorAll('[data-goto]').forEach(b => b.onclick = () => { st.tab = b.dataset.goto; render(); });
    v.querySelectorAll('[data-stset]').forEach(el => el.onchange = () => {
      const path = el.dataset.stset; let val = el.type === 'checkbox' ? el.checked : el.value;
      if (el.type === 'number' && val !== '') val = +val;
      if (path === 'cd3.relText') { setPath(st.settings, 'cd3.relText', val); const rel = String(val).split(/\r?\n/).map(l => l.split('|')).filter(p => p[0] && p[0].trim()).map(p => ({ name: p[0].trim(), relation: (p[1] || '').trim() })); st.settings.cd3.rel = rel; }
      else setPath(st.settings, path, val);
      st.g2bCache = null; saveSettings(); render();
    });
    const dx = $('#depXl'); if (dx) dx.onclick = depWorkbook;
    const gx = $('#g2bXl'); if (gx) gx.onclick = g2bWorkbook;
    const cx = $('#cdXl'); if (cx) cx.onclick = cd3Workbook;
    const cp = $('#cdPrint'); if (cp) cp.onclick = () => { try { printReport('page'); } catch (e) { window.print(); } };
    const gc = $('#g2bClear'); if (gc) gc.onclick = () => { delete st.settings.g2b; st.g2bCache = null; saveSettings(); render(); };
    const gf = $('#g2bFile'); if (gf) gf.onchange = async () => {
      const f = gf.files && gf.files[0]; if (!f) return;
      try { const rows = await S2.read2BFile(f); if (!rows.length) { alert('No GSTR-2B lines were found in this file. Please use the Excel or JSON downloaded from the GST portal (the B2B sheet must have the heading "GSTIN of supplier").'); return; } st.settings.g2b = { name: f.name, at: Date.now(), rows }; st.g2bCache = null; saveSettings(); render(); }
      catch (e) { alert('Could not read the file: ' + (e && e.message ? e.message : e)); }
    };
  }

  function bindMsod() {
    const v = $('#view'), m = msodState();
    const redo = () => { msodSave(); render(); };
    v.querySelectorAll('[data-ms]').forEach(el => el.addEventListener('change', () => { const k = el.dataset.ms; m[k] = el.type === 'checkbox' ? el.checked : el.value; if (k === 'stockMode') m.stockMode = el.value; redo(); }));
    v.querySelectorAll('[data-fac]').forEach(el => el.addEventListener('change', () => { m.fac[el.dataset.fac] = el.checked; redo(); }));
    v.querySelectorAll('[data-lim]').forEach(el => el.addEventListener('change', () => { m.limits[el.dataset.lim] = el.value; if (m.limit === '' || m.limit == null) { } redo(); }));
    v.querySelectorAll('[data-mi]').forEach(el => el.addEventListener('change', () => { const it = el.dataset.mi, f = el.dataset.f; const o = m.over[it] = m.over[it] || {}; if (f === 'include') o.include = el.checked; else if (f === 'qty' || f === 'rate') o[f] = el.value; else o[f] = el.value; if (f === 'basis') delete o.rate; redo(); }));
    v.querySelectorAll('[data-xg]').forEach(el => el.addEventListener('change', () => { m.exclGroups[el.dataset.xg] = el.checked; Object.keys(m.over).forEach(k => { if (m.over[k]) delete m.over[k].include; }); redo(); }));
    v.querySelectorAll('[data-xc]').forEach(el => el.addEventListener('change', () => { m.exclCats[el.dataset.xc] = el.checked; Object.keys(m.over).forEach(k => { if (m.over[k]) delete m.over[k].include; }); redo(); }));
    const X0 = E.msod(st.M, st.settings, { date: m.date, over: m.over });
    const setInc = (fn, val) => { X0.rows.forEach(r => { if (fn(r)) (m.over[r.item] = m.over[r.item] || {}).include = val; }); redo(); };
    const b1 = $('#msAll'); if (b1) b1.addEventListener('click', () => { m.exclGroups = {}; m.exclCats = {}; Object.keys(m.over).forEach(k => { if (m.over[k]) delete m.over[k].include; }); redo(); });
    const b2 = $('#msNoRate'); if (b2) b2.addEventListener('click', () => { const X1 = E.msod(st.M, st.settings, { date: m.date, over: m.over, stockMargin: m.stockMargin }); X1.rows.forEach(r => { if (r.noRate) (m.over[r.item] = m.over[r.item] || {}).include = false; }); redo(); });
    const b3 = $('#msZero'); if (b3) b3.addEventListener('click', () => { X0.rows.forEach(r => { if (!(r.qty > 0)) (m.over[r.item] = m.over[r.item] || {}).include = false; }); redo(); });
    const b4 = $('#msMore'); if (b4) b4.addEventListener('click', () => { m.showAll = !m.showAll; redo(); });
    v.querySelectorAll('[data-br]').forEach(el => el.addEventListener('change', () => { m.br = m.br || {}; m.br[el.dataset.br] = el.type === 'checkbox' ? el.checked : el.value; redo(); }));
    v.querySelectorAll('[data-pay]').forEach(el => el.addEventListener('change', () => { m.pay[el.dataset.pay] = el.value; redo(); }));
    v.querySelectorAll('[data-pm]').forEach(el => el.addEventListener('change', () => { const k = el.dataset.pm; if (el.value.trim()) m.pay.msme[k] = el.value.trim(); else delete m.pay.msme[k]; redo(); }));
    v.querySelectorAll('[data-pn]').forEach(el => el.addEventListener('change', () => { const k = el.dataset.pn; if (el.checked) m.pay.notMsme[k] = true; else delete m.pay.notMsme[k]; redo(); }));
    if (st.tab === 'cma') {
      const c = cmaState(m), rn = () => { msodSave(); render(); };
      bindPrev(rn, {});
      v.querySelectorAll('[data-cg]').forEach(el => el.addEventListener('change', () => { const k = el.dataset.cg; if (k === 'ccRate') { if (el.value === '') delete c.rates.ccRate; else c.rates.ccRate = +el.value; } else c[k] = el.value; rn(); }));
      const ap = $('#cgApply'); if (ap) ap.onclick = () => { delete c.yr.growth; rn(); };
      v.querySelectorAll('[data-cy]').forEach(el => el.addEventListener('change', () => { const [k, i] = el.dataset.cy.split('|'); c.yr[k] = c.yr[k] || {}; if (el.value === '') delete c.yr[k][i]; else c.yr[k][i] = +el.value; rn(); }));
      v.querySelectorAll('[data-cov]').forEach(el => el.addEventListener('change', () => { const [k, i] = el.dataset.cov.split('|'); c.ov[k] = c.ov[k] || {}; if (el.value === '') delete c.ov[k][i]; else c.ov[k][i] = +el.value; rn(); }));
      v.querySelectorAll('[data-cb]').forEach(el => el.addEventListener('change', () => { if (el.value === '') delete c.baseOv[el.dataset.cb]; else c.baseOv[el.dataset.cb] = +el.value; rn(); }));
      const cl = $('#cgClear'); if (cl) cl.onclick = () => { c.yr = {}; c.ov = {}; c.baseOv = {}; c.rates = {}; rn(); };
      const xl = $('#cmaXl'); if (xl) xl.onclick = cmaWorkbook;
    }
    const rs = $('#msReset'); if (rs) rs.addEventListener('click', () => { m.over = {}; m.exclGroups = {}; m.exclCats = {}; redo(); });
  }

  function bindPrev(again, C) {
    const pvu = $('#pvUse'); if (pvu) pvu.onclick = () => { try { const v = $('#pvSel').value; if (v) localStorage.setItem(prevKey(), v); else localStorage.removeItem(prevKey()); } catch (e) { } st.PM = null; st.PMid = ''; if ($('#pvSel').value) C.yoy = true; again(); };
    const pva = $('#pvAdd'); if (pva) pva.onclick = async () => { const m = $('#pvMsg'); m.textContent = 'Reading folder…'; let j; try { j = await api('api/company/folder', { path: $('#pvPath').value.trim(), keepCurrent: true }); } catch (e) { j = { ok: false, message: e.message }; } if (!j.ok) { m.className = 'badc'; m.textContent = j.message; return; } await loadState(); try { localStorage.setItem(prevKey(), j.id); } catch (e) { } st.PM = null; st.PMid = ''; C.yoy = true; again(); };
    const imf = $('#impFile'); if (imf) imf.onchange = async () => {
      const f = imf.files[0]; if (!f) return; setStatus('Reading ' + f.name + '…');
      let j; try { const r = await fetch('api/import/parse?name=' + encodeURIComponent(f.name), { method: 'POST', body: f }); j = await r.json(); } catch (e) { j = { ok: false, message: e.message }; }
      if (!j.ok) { setStatus(st.statusText || '', 'ok'); return alert(j.message); }
      const sc = scanImport(j.rows); st.impDraft = { got: sc.got, src: sc.src, label: f.name.replace(/\.[^.]+$/, ''), days: 365 };
      setStatus(st.statusText || '', 'ok'); render();
      if (!Object.values(sc.got).some(v => v != null)) alert('No known lines were found in this file. Fill the figures in the table below by hand, or use the Excel form.');
    };
    const tpl = $('#impTpl'); if (tpl) tpl.onclick = () => download(XLSX.workbook([{ name: 'Previous period', rows: [['Particulars', 'Amount (₹)']].concat(IMPKEYS.map(([k, l]) => [l, ''])), headRow: 0, totals: [] }]), 'Previous period figures form.xlsx');
    document.querySelectorAll('[data-imp]').forEach(el => el.onchange = () => { if (st.impDraft) st.impDraft.got[el.dataset.imp] = el.value === '' ? null : +el.value; });
    const isv = $('#impSave'); if (isv) isv.onclick = () => { const P = st.impDraft; document.querySelectorAll('[data-imp]').forEach(el => { P.got[el.dataset.imp] = el.value === '' ? null : +el.value; }); setImp({ label: $('#impLbl').value.trim() || 'Previous period', days: +$('#impDays').value || 365, figs: P.got }); st.impDraft = null; again(); };
    const ic = $('#impCancel'); if (ic) ic.onclick = () => { st.impDraft = null; render(); };
    const idl = $('#impDel'); if (idl) idl.onclick = () => { setImp(null); again(); };
  }
  function bindCompare() {
    const C = st.cmp; if (!C) return;
    const rd = () => { document.querySelectorAll('[data-cl]').forEach(e => { C.periods[+e.dataset.cl].label = e.value; }); document.querySelectorAll('[data-cf]').forEach(e => { C.periods[+e.dataset.cf].from = e.value; }); document.querySelectorAll('[data-ct]').forEach(e => { C.periods[+e.dataset.ct].to = e.value; }); C.consol = $('#ccons').checked; };
    const again = () => { C.res = null; render(); };
    $('#cadd').onclick = () => { rd(); if (C.periods.length >= 6) return alert('Up to 6 periods can be compared at a time.'); C.periods.push(presetList()[+$('#cpre').value][1]()); again(); };
    $('#crun').onclick = () => { rd(); again(); };
    $('#qgo').onclick = () => { C.qn = +$('#qn').value; C.qu = +$('#qu').value; C.yoy = $('#qy').checked; C.periods = buildPeriods(C.qu, C.qn); again(); };
    $('#qy').onchange = () => { rd(); C.yoy = $('#qy').checked; again(); };
    bindPrev(again, C);
    document.querySelectorAll('[data-crm]').forEach(b => { b.onclick = () => { rd(); C.periods.splice(+b.dataset.crm, 1); again(); }; });
  }
  V.backup = R => '<div id="bkbox"><p class="note">Loading…</p></div>';
  async function loadBackup() {
    const box = $('#bkbox'); if (!box) return;
    let j; try { j = await api('api/backup/info'); } catch (e) { box.innerHTML = '<p class="badc">Could not read backup settings.</p>'; return; }
    const c = j.cfg, fl = (list, t) => list.length ? '<div class="tw"><table><thead><tr><th>File</th><th>Date</th><th class="n">MB</th><th></th></tr></thead><tbody>' + list.map(f => '<tr><td>' + esc(f.name) + '</td><td>' + esc(f.time) + '</td><td class="n">' + (f.size / 1048576).toFixed(1) + '</td><td><button class="btn mini2 ghost" data-rest="' + esc(f.path) + '">Restore</button></td></tr>').join('') + '</tbody></table></div>' : '<p class="empty">No backups here yet.</p>';
    let h = card('Back up all data', '<p>A backup is one zip file with every linked company, its saved Tally data and your settings. Use <b>Back up now</b> any time; with automatic backup on, one is made each day the program is open.</p>' +
      '<div class="form"><label>Local folder <input id="b_local" size="52" value="' + esc(c.localDir) + '"></label>' +
      '<label>Google Drive folder <input id="b_drive" size="52" value="' + esc(c.driveDir) + '" placeholder="(not used)"></label>' +
      '<label><input id="b_auto" type="checkbox" ' + (c.auto ? 'checked' : '') + '> Back up automatically once a day</label>' +
      '<label>Keep the latest <input id="b_keep" type="number" min="1" max="365" value="' + esc(c.keep) + '" style="width:70px"> backups in each folder</label></div>' +
      (j.detected.length ? '<p class="note">Google Drive found on this computer: ' + j.detected.map(d => '<button class="btn mini2 ghost" data-usedrive="' + esc(d) + '">Use ' + esc(d) + '</button>').join(' ') + '</p>' : '<p class="note">To back up to Google Drive, install <b>Google Drive for desktop</b> (drive.google.com/drive/download) and sign in, then enter a folder inside "My Drive" above, for example <code>G:\\My Drive\\TallyDashboard Backup</code>. Drive uploads the files by itself.</p>') +
      '<p><button class="btn primary" id="bkSave">Save settings</button> <button class="btn" id="bkRun">Back up now</button> <a class="btn" href="api/backup/download" id="bkDl">Download a backup file</a></p><p id="bkmsg" class="note">' + (c.last ? 'Last backup: ' + esc(c.last) : 'No backup made yet.') + '</p>');
    h += card('Restore', '<p class="note">Restore replaces the data on this computer with the backup (the current data is saved first). Use this to move to another computer: install the program there, then restore the backup file.</p><div class="form"><label>Backup file <input id="b_file" size="60" placeholder="C:\\...\\TallyDashboard_Backup_....zip"></label></div><p><button class="btn" id="bkRestoreFile">Restore from this file</button></p>');
    h += card('Local backups (' + esc(c.localDir) + ')', fl(j.local)) + (c.driveDir ? card('Google Drive backups (' + esc(c.driveDir) + ')', fl(j.drive)) : '');
    box.innerHTML = h;
    const msg = (t, bad) => { const m = $('#bkmsg'); m.textContent = t; m.className = bad ? 'badc' : 'okc'; };
    const save = async () => api('api/backup/settings', { localDir: $('#b_local').value, driveDir: $('#b_drive').value, auto: $('#b_auto').checked, keep: +$('#b_keep').value || 15 });
    $('#bkSave').onclick = async () => { const r = await save(); r.ok ? (msg('Saved.'), loadBackup()) : msg(r.message, true); };
    $('#bkRun').onclick = async () => { msg('Backing up…'); let r = await save(); if (!r.ok) return msg(r.message, true); r = await api('api/backup/run', {}); if (!r.ok) return msg(r.message || 'Backup failed.', true); await loadBackup(); const m = $('#bkmsg'); m.className = r.message ? 'badc' : 'okc'; m.textContent = r.message || ('Backup saved: ' + r.result.local + (r.result.drive ? ' and ' + r.result.drive : '')); };
    const restore = async p => { if (!p) return msg('Enter or choose a backup file.', true); if (!confirm('Replace the data on this computer with this backup?\n\n' + p + '\n\nThe current data is saved first.')) return; const r = await api('api/backup/restore', { path: p }); if (!r.ok) return msg(r.message, true); alert('Backup restored. The dashboard will reload.'); location.reload(); };
    $('#bkRestoreFile').onclick = () => restore($('#b_file').value.trim());
    box.querySelectorAll('[data-rest]').forEach(b => b.onclick = () => restore(b.dataset.rest));
    box.querySelectorAll('[data-usedrive]').forEach(b => b.onclick = () => { const d = b.dataset.usedrive; $('#b_drive').value = d.replace(/[\\\/]$/, '') + '\\TallyDashboard Backup'; });
  }

  // ------------------------------------------------------------ render
  function render() {
    TBL = {};
    const R = st.R;
    $('#ptitle').textContent = TABS.find(t => t[0] === st.tab)[1];
    $('#psub').textContent = dmy(R.period.from) + ' to ' + dmy(R.period.to) + (st.tab !== 'settings' && R.siteNames.length ? ' · Sites by ' + (R.basis === 'cc' ? 'cost centre' : 'ledger mapping') : '');
    $('#view').innerHTML = V[st.tab](R);
    if (st.tab === 'backup') loadBackup();
    if (st.tab === 'compare') bindCompare();
    { const mx = $('#mplXl'); if (mx) mx.onclick = mplWorkbook; const mi = $('#misXl'); if (mi) mi.onclick = misWorkbook; const md = $('#misDet'); if (md) md.onchange = () => { st.misDetail = md.checked; render(); }; }
    if (st.tab === 'tds') bindTds();
    if (st.tab === 'cd3' || st.tab === 'dep' || st.tab === 'g2b' || st.tab === 'ceo') bindStat();
    if (st.tab === 'health') bindHealth();
    if (st.tab === 'msod' || st.tab === 'inputs' || st.tab === 'pay' || st.tab === 'bankrep' || st.tab === 'cma') bindMsod();
    renderTabs();
  }
  function rerenderTable(id) {
    const spec = TBL[id]; const el = document.querySelector('.tbl[data-id="' + id + '"]');
    if (!spec || !el) return;
    const tmp = document.createElement('div'); tmp.innerHTML = table(spec); el.replaceWith(tmp.firstChild);
  }

  // ------------------------------------------------------------ export
  function specRows(spec, rows) {
    const out = [spec.cols.map(c => c.h)];
    rows.forEach(r => out.push(spec.cols.map(c => { const v = r[c.k]; if (v == null) return ''; if (typeof v === 'number') return c.f === 'days' ? Math.round(v) : v; if (c.f === 'date') return dmy(v); return String(v); })));
    return out;
  }
  function download(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000); }
  const fileBase = () => (st.M.company || 'Tally').replace(/[^A-Za-z0-9 _-]+/g, '').trim().slice(0, 40) + ' ' + st.R.period.from + ' to ' + st.R.period.to;
  function sheetFrom(spec) {
    const head = [[spec.title], [st.M.company + ' · ' + dmy(st.R.period.from) + ' to ' + dmy(st.R.period.to)], []];
    const body = specRows(spec, spec.rows);
    const rows = head.concat(body); const totals = [];
    if (spec.total !== false && spec.rows.length > 1 && spec.cols.some(c => c.f === 'money' && c.sum !== false)) {
      rows.push(spec.cols.map((c, i) => i === 0 ? 'Total' : (c.f === 'money' && c.sum !== false) ? sumBy(spec.rows, r => r[c.k]) : '')); totals.push(rows.length - 1);
    }
    return { name: spec.title, rows, headRow: 3, totals };
  }
  function exportTable(id, kind) {
    const spec = TBL[id]; if (!spec) return;
    if (kind === 'csv') {
      const rows = specRows(spec, spec.rows);
      const csv = rows.map(r => r.map(v => { const s = typeof v === 'number' ? v.toFixed(2) : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',')).join('\r\n');
      download(new Blob(['﻿' + csv], { type: 'text/csv' }), spec.title + ' - ' + fileBase() + '.csv');
    } else download(XLSX.workbook([sheetFrom(spec)]), spec.title + ' - ' + fileBase() + '.xlsx');
  }
  function allSpecs() {
    const keep = TBL, list = [];
    TABS.forEach(([k]) => { if (k === 'settings' || k === 'advice' || k === 'backup' || k === 'compare' || k === 'mgmt' || k === 'msod' || k === 'inputs' || k === 'pay' || k === 'bankrep' || k === 'cma' || k === 'mpl' || k === 'mis' || k === 'tds' || k === 'cd3' || k === 'dep' || k === 'g2b' || k === 'ceo') return; TBL = {}; V[k](st.R); Object.values(TBL).forEach(s => list.push(s)); });
    TBL = keep; return list;
  }
  function exportAll() {
    const R = st.R;
    const sum = { name: 'Summary', headRow: 3, totals: [], rows: [['Management summary'], [st.M.company + ' · ' + dmy(R.period.from) + ' to ' + dmy(R.period.to)], [], ['Item', 'Amount'],
      ['Total sales', R.pl.totalSales], ['  Contract receipts', R.pl.salesType['Contract Receipts'] || 0], ['  Material sales', R.pl.salesType['Material Sales'] || 0], ['Other income', R.pl.totalOtherInc], ['Total expenses', R.pl.totalExp], ['Opening stock', R.pl.openingStock], ['Closing stock', R.pl.closingStock], ['Change in stock', R.pl.stockChange], ['Net profit', R.pl.profit],
      ['Debtors outstanding', R.debtors.T.closing], ['  of which over ' + R.overdueDays + ' days', R.debtors.T.ageing.over], ['Creditors outstanding', R.creditors.T.closing], ['  of which over ' + R.overdueDays + ' days', R.creditors.T.ageing.over],
      ['Cash & bank balance', R.cf.total.closing], ['Total receipts', R.rp.totalReceipts], ['Total payments', R.rp.totalPayments], ['Net GST liability', R.gst.netLiability], ['GST paid by credit', R.gst.paidCredit], ['GST paid in cash', R.gst.paidCash], [], ['Suggestions']].concat(R.suggestions.map(s => [s.area, s.text])) };
    const sheets = [sum].concat(allSpecs().map(sheetFrom));
    download(XLSX.workbook(sheets), 'Management report - ' + fileBase() + '.xlsx');
  }
  // the report as page HTML: scope 'all' = full management report, 'page' = the open tab
  const REPORT_NAME = { summary: 'Management summary report', detail: 'Detailed report', all: 'Management report (summary and details)' };
  function reportHTML(scope) {
    const keep = TBL; const per = dmy(st.R.period.from) + ' to ' + dmy(st.R.period.to);
    let html;
    const cover = (t, sub) => '<div class="print-cover"><h1>' + esc(st.M.company) + '</h1><h2>' + esc(t) + '</h2><p>' + per + '</p>' + (sub ? '<p>' + esc(sub) + '</p>' : '') + '<p class="small">Prepared ' + dmy(new Date().toISOString().slice(0, 10)) + ' from Tally data read ' + esc(st.M.extractedAt || '') + '</p></div>';
    const detailTabs = TABS.filter(([k]) => k !== 'summary' && k !== 'compare' && k !== 'mgmt' && k !== 'msod' && k !== 'inputs' && k !== 'pay' && k !== 'bankrep' && k !== 'cma' && k !== 'mpl' && k !== 'mis' && k !== 'tds' && k !== 'cd3' && k !== 'dep' && k !== 'g2b' && k !== 'ceo' && k !== 'settings' && k !== 'backup');
    if (scope === 'page') {
      const l = TABS.find(t => t[0] === st.tab)[1];
      TBL = {}; html = '<div class="print-head"><h1>' + esc(st.M.company) + '</h1><p>' + esc(l) + ' · ' + per + '</p></div><div class="print-sec first"><h2>' + esc(l) + '</h2>' + V[st.tab](st.R) + '</div>';
    } else {
      html = '';
      if (scope === 'summary' || scope === 'all') {
        html += cover(scope === 'all' ? REPORT_NAME.all : 'Part 1 - Management summary report', 'Scorecard, what needs attention, where profit is made, money position and costs');
        TBL = {}; html += '<div class="print-sec first summary-print"><h2>Part 1 - Management summary</h2>' + V.summary(st.R) + '</div>';
        TBL = {}; html += '<div class="print-sec summary-print"><h2>Management report and annexures</h2>' + V.mgmt(st.R) + '</div>';
      }
      if (scope === 'detail' || scope === 'all') {
        if (scope === 'detail') html += cover('Part 2 - Detailed report', 'Supporting schedules for the management summary');
        html += '<div class="print-sec"><h2>Part 2 - Detailed report: contents</h2><ol class="toc">' + detailTabs.map(([, l]) => '<li>' + esc(l) + '</li>').join('') + '</ol></div>';
        detailTabs.forEach(([k, l], i) => { TBL = {}; html += '<div class="print-sec"><h2>2.' + (i + 1) + ' ' + esc(l) + '</h2>' + V[k](st.R) + '</div>'; });
      }
    }
    TBL = keep;
    const d = document.createElement('div'); d.innerHTML = html;
    d.querySelectorAll('.tbar input, .tbar button, .more, .mini, .more-link, .savebar').forEach(e => e.remove());
    return d;
  }
  // ------------------------------------------------------------ EXECUTIVE REPORT: fixed A4 pages, summary first, details after, page numbers and page references
  const PGH = 640;          // usable height of a page body in px (A4 landscape, 12 mm margins, header and footer taken out)
  const PGW = 1032;
  function rptTable(cols, rows, o) {
    o = o || {};
    let h = '<table class="ct"><thead><tr>' + cols.map(c => '<th class="' + (c.n === false ? '' : 'n') + (c.cls ? ' ' + c.cls : '') + '">' + esc(c.h) + '</th>').join('') + '</tr></thead><tbody>';
    rows.forEach(r => { h += '<tr class="' + (r._cls || '') + '">' + cols.map((c, i) => { const v = r[c.k]; const f = c.f === 'p' ? pct(v) : c.f === 'd' ? (v == null ? '' : Math.round(v)) : c.f === 't' || i === 0 && c.n === false ? esc(v == null ? '' : v) : money(v); const neg = typeof v === 'number' && v < -0.5 && c.f !== 'p' ? ' neg' : ''; return '<td class="' + (c.n === false ? '' : 'n') + neg + '">' + f + '</td>'; }).join('') + '</tr>'; });
    return h + '</tbody></table>';
  }
  function detRef(keys) { return '<span class="dref" data-dref="' + keys + '"></span>'; }
  const secHead = (t, keys, sub) => '<div class="sh"><h2>' + esc(t) + '</h2>' + (keys ? '<div class="dr">' + detRef(keys) + '</div>' : '') + '</div>' + (sub ? '<p class="shs">' + sub + '</p>' : '');
  function summaryPages(R) {
    const pl = R.pl, S = [], sales = pl.totalSales, accs = Object.values(R.cf.accounts), bankA = accs.filter(a => a.cls === 'bank'), cashA = accs.filter(a => a.cls === 'cash');
    const sp = v => P(v, sales), ex = pl.exp || {};
    const heads = Object.keys(ex).sort((a, b) => ex[b] - ex[a]);
    // 1 scorecard
    { const t = document.createElement('div'); TBL = {}; t.innerHTML = V.summary(R);
      let h = secHead('1. Business scorecard: is the business healthy?', 'ledgers,mis,expenses', 'Overall picture first. The pages that follow give sales, state-wise cost, cash, banks, customers, suppliers, TDS and GST; the detail behind each is on the pages shown on the right of every heading.');
      const k = t.querySelector('.kpis'); if (k) h += k.outerHTML;
      h += '<div class="two">' + Array.from(t.querySelectorAll('section.card')).filter(c => /healthy|attention/i.test((c.querySelector('h3') || {}).textContent || '')).map(c => c.outerHTML).join('') + '</div>';
      S.push({ key: 's1', title: 'Business scorecard', html: h }); }
    // 2 profit
    { const rows = [{ k: 'Turnover (sales)', a: sales, p: 100, _cls: 'b' }].concat(heads.map(x => ({ k: x, a: ex[x], p: sp(ex[x]) }))).concat([{ k: 'Other income', a: pl.totalOtherInc, p: sp(pl.totalOtherInc) }, { k: 'Net profit / (loss)', a: pl.profit, p: sp(pl.profit), _cls: 'b' }]);
      const ms = R.months.filter(m => m.sales || m.exp);
      let h = secHead('2. Profit and performance', 'mis,mpl,ledgers,expenses,summary2', 'How much was sold, what each cost head took out of every 100 of sales, and what was left as profit.');
      h += '<div class="two"><div>' + '<div class="card"><h3>Profit and loss summary</h3>' + rptTable([{ h: 'Particulars', k: 'k', n: false }, { h: 'Amount', k: 'a' }, { h: '% of sales', k: 'p', f: 'p' }], rows) + '</div></div><div>' +
        card('Sales, expenses and profit by month', cols(ms.map(m => m.month), [{ name: 'Sales', values: ms.map(m => m.sales), color: COLORS[2] }, { name: 'Expenses', values: ms.map(m => m.exp), color: COLORS[1] }], { catLabel: mon })) +
        card('Where every Rs 100 of sales goes', barH(heads.map(x => ({ label: x, value: sp(ex[x]) })).concat([{ label: 'Net profit', value: sp(pl.profit) }]), { fmt: 'pct', max: 10, color: COLORS[1] })) + '</div></div>';
      S.push({ key: 's2', title: 'Profit and performance', html: h }); }
    // 3 states
    { const SR = R.states.rows; const key = ['Purchase / Material', 'Contractor & Sub-contract', 'Labour & Wages', 'Site Expenses', 'Rent'];
      const mk = r => { const o = { state: r.state, sales: r.sales, profit: r.profit, m: r.margin }; let used = 0; key.forEach((kk, i) => { o['h' + i] = (r.allHeads || {})[kk] || 0; used += o['h' + i]; }); const tot = Object.keys(r.allHeads || {}).reduce((a, x) => a + r.allHeads[x], 0); o.oth = Math.max(0, tot - used); return o; };
      let rows = SR.map(mk); const top = rows.slice(0, 11), rest = rows.slice(11);
      if (rest.length) { const o = { state: 'All other (' + rest.length + ')', sales: 0, profit: 0 }; ['h0', 'h1', 'h2', 'h3', 'h4', 'oth'].forEach(k => o[k] = 0); rest.forEach(r => Object.keys(o).forEach(k => { if (k !== 'state') o[k] += r[k]; })); top.push(o); }
      const tt = { state: 'Total', _cls: 'b', sales: 0, profit: 0 }; ['h0', 'h1', 'h2', 'h3', 'h4', 'oth'].forEach(k => tt[k] = 0); rows.forEach(r => Object.keys(tt).forEach(k => { if (k !== 'state' && k !== '_cls') tt[k] += r[k]; })); top.push(tt);
      top.forEach(r => { ['h0', 'h1', 'h2', 'h3', 'h4', 'oth'].forEach(k => r[k + 'p'] = P(r[k], r.sales)); r.mp = P(r.profit, r.sales); });
      const cl = [{ h: 'State', k: 'state', n: false }, { h: 'Sales', k: 'sales' }, { h: 'Material', k: 'h0' }, { h: '%', k: 'h0p', f: 'p' }, { h: 'Contractor', k: 'h1' }, { h: '%', k: 'h1p', f: 'p' }, { h: 'Labour', k: 'h2' }, { h: '%', k: 'h2p', f: 'p' }, { h: 'Site exp.', k: 'h3' }, { h: '%', k: 'h3p', f: 'p' }, { h: 'Rent', k: 'h4' }, { h: '%', k: 'h4p', f: 'p' }, { h: 'Other exp.', k: 'oth' }, { h: '%', k: 'othp', f: 'p' }, { h: 'Profit', k: 'profit' }, { h: '%', k: 'mp', f: 'p' }];
      let h = secHead('3. State-wise sales, cost and profit (with % of state sales)', 'states,sites,summary2', 'Material purchase, contractor, labour, site expense, rent and other expense of each state with its share of that state\'s sales: this shows where cost control is needed. Costs that cannot be tied to a state are shared in the ratio of sales.');
      h += '<div class="card">' + rptTable(cl, top) + '</div>';
      h += '<div class="two">' + card('Profit % by state', barH(SR.map(r => ({ label: r.state, value: r.margin })).filter(x => x.value != null), { fmt: 'pct', max: 10 })) + card('Material purchase % of sales by state', barH(rows.map(r => ({ label: r.state, value: r.h0p = P(r.h0, r.sales) })), { fmt: 'pct', max: 10, color: COLORS[1] })) + '</div>';
      S.push({ key: 's3', title: 'State-wise sales, cost and profit', html: h }); }
    // 4 cash and banks
    { const op = a => a.opening, cashOp = sumBy(cashA, op), cashCl = sumBy(cashA, a => a.closing);
      const sr = flowSummaryRows(R, a => a.cls === 'cash'); const rec = sumBy(sr.filter(r => r.group !== 'Transfers'), r => r.in), paid = sumBy(sr.filter(r => r.group !== 'Transfers'), r => r.out);
      const brow = bankA.map(a => ({ k: a.name, o: a.opening, i: a.inflow, u: a.outflow, c: a.closing, s: a.closing < -1 ? 'Overdrawn' : '' }));
      brow.push({ k: 'Total bank', o: sumBy(bankA, a => a.opening), i: sumBy(bankA, a => a.inflow), u: sumBy(bankA, a => a.outflow), c: sumBy(bankA, a => a.closing), _cls: 'b' });
      let h = secHead('4. Cash and bank position on ' + dmy(R.asOn), 'cashbank,cash,rp,bankrep', 'Opening balance, money received, money paid and balance outstanding on the report date, account by account. A negative balance is an overdraft in use.');
      h += '<div class="card"><h3>Bank-wise</h3>' + rptTable([{ h: 'Bank account', k: 'k', n: false }, { h: 'Opening', k: 'o' }, { h: 'Inflow (received)', k: 'i' }, { h: 'Outflow (paid)', k: 'u' }, { h: 'Closing on ' + dmy(R.asOn), k: 'c' }, { h: 'Note', k: 's', f: 't', n: false }], brow) + '</div>';
      h += '<div class="card"><h3>Cash in hand</h3>' + rptTable([{ h: 'Opening cash', k: 'a' }, { h: 'Received', k: 'b' }, { h: 'Withdrawn from bank', k: 'c' }, { h: 'Paid', k: 'd' }, { h: 'Deposited in bank', k: 'e' }, { h: 'Closing cash', k: 'f' }], [{ a: cashOp, b: rec, c: R.rp.withdrawals, d: paid, e: R.rp.deposits, f: cashCl }]) + '</div>';
      h += '<div class="two">' + card('Closing balance of each account', barH(accs.map(a => ({ label: a.name, value: a.closing })), { max: 10 })) + card('Money received and paid by month', cols(R.months.filter(m => m.in || m.out).map(m => m.month), [{ name: 'Received', values: R.months.filter(m => m.in || m.out).map(m => m.in), color: COLORS[2] }, { name: 'Paid', values: R.months.filter(m => m.in || m.out).map(m => m.out), color: COLORS[1] }], { catLabel: mon })) + '</div>';
      S.push({ key: 's4', title: 'Cash and bank position', html: h }); }
    // 5 debtors and creditors
    { const ag = (T, nm) => ({ k: nm, b1: T.ageing.b30, b2: T.ageing.b60, b3: T.ageing.b90, b4: T.ageing.b180, b5: T.ageing.over, t: T.closing });
      const rowsA = [ag(R.debtors.T, 'Debtors (customers owe us)'), ag(R.suppliersOnly.T, 'Creditors: suppliers'), ag(R.contractors.T, 'Creditors: contractors')];
      const cl = [{ h: '', k: 'k', n: false }, { h: '0-30 days', k: 'b1' }, { h: '31-60 days', k: 'b2' }, { h: '61-90 days', k: 'b3' }, { h: '91-180 days', k: 'b4' }, { h: 'Over 180 days', k: 'b5' }, { h: 'Total outstanding', k: 't' }];
      const top = (D, n) => D.parties.filter(p => p.ageing && p.ageing.over > 0.5).sort((a, b) => b.ageing.over - a.ageing.over).slice(0, n).map(p => ({ k: p.party, o: p.ageing.over, t: p.closing }));
      let h = secHead('5. Customers and suppliers: outstanding with age-wise break-up', 'debtors,creditors,pay,mgmtB', 'Age is counted from the bill date, oldest bill first. Money in the last two columns needs follow-up.');
      h += '<div class="card"><h3>Age-wise outstanding as on ' + dmy(R.asOn) + '</h3>' + rptTable(cl, rowsA) + '</div>';
      h += '<div class="two">' + card('Debtors by age', donut([{ label: '0-30', value: R.debtors.T.ageing.b30 }, { label: '31-60', value: R.debtors.T.ageing.b60 }, { label: '61-90', value: R.debtors.T.ageing.b90 }, { label: '91-180', value: R.debtors.T.ageing.b180 }, { label: 'Over 180', value: R.debtors.T.ageing.over }])) + card('Creditors (suppliers and contractors) by age', donut(['b30', 'b60', 'b90', 'b180', 'over'].map((b, i) => ({ label: ['0-30', '31-60', '61-90', '91-180', 'Over 180'][i], value: (R.suppliersOnly.T.ageing[b] || 0) + (R.contractors.T.ageing[b] || 0) })))) + '</div>';
      h += '<div class="two"><div class="card"><h3>Largest debtors over 180 days</h3>' + rptTable([{ h: 'Customer', k: 'k', n: false }, { h: 'Over 180 days', k: 'o' }, { h: 'Total due', k: 't' }], top(R.debtors, 8)) + '</div><div class="card"><h3>Largest suppliers and contractors over 180 days</h3>' + rptTable([{ h: 'Party', k: 'k', n: false }, { h: 'Over 180 days', k: 'o' }, { h: 'Total due', k: 't' }], top({ parties: R.suppliersOnly.parties.concat(R.contractors.parties) }, 8)) + '</div></div>';
      S.push({ key: 's5', title: 'Customers and suppliers outstanding', html: h }); }
    // 6 statutory: TDS and GST
    { let D = null; try { D = ST.tds(st.M, R.period, st.settings); } catch (e) { }
      const g = R.gst, bal = g.netLiability - g.paidCredit - g.paidCash - g.paidOther;
      let h = secHead('6. TDS and GST: what was deducted, what was paid, what is still due', 'tds,gst', 'TDS is shown under the Income-tax Act 2025 (section 393). GST shows liability, how it was paid and what is left to pay.');
      if (D && D.secSum.length) { const rr = D.secSum.map(s => ({ k: s.secOld + ' ' + s.name, a: s.gross, d: s.tds, p: s.paid, b: s.unpaid })); rr.push({ k: 'Total TDS', a: D.tot.gross, d: D.tot.deducted, p: D.tot.paid, b: D.tot.unpaid, _cls: 'b' });
        h += '<div class="card"><h3>TDS deducted and TDS paid</h3>' + rptTable([{ h: 'Section (Income-tax Act 2025) and nature', k: 'k', n: false }, { h: 'Paid / credited', k: 'a' }, { h: 'TDS deducted', k: 'd' }, { h: 'TDS paid (challan)', k: 'p' }, { h: 'Still to pay', k: 'b' }], rr) + '</div>'; }
      else h += '<div class="card"><h3>TDS deducted and TDS paid</h3><p class="empty">No TDS deduction was found in the Tally entries for this period.</p></div>';
      h += '<div class="card"><h3>GST liability</h3>' + rptTable([{ h: 'Output GST on sales', k: 'a' }, { h: 'Input GST on purchases', k: 'b' }, { h: 'Net GST liability', k: 'c' }, { h: 'Paid by input credit', k: 'd' }, { h: 'Paid in cash', k: 'e' }, { h: 'Other adjustment', k: 'f' }, { h: 'Balance to pay', k: 'g' }], [{ a: g.totalOutput, b: g.totalInput, c: g.netLiability, d: g.paidCredit, e: g.paidCash, f: g.paidOther, g: bal }]) + '</div>';
      h += '<div class="two">' + card('GST payable by state', barH(g.stateRows.slice(0, 8).map(r => ({ label: r.state, value: r.net })), { max: 8 })) + card('How the GST was paid', donut([{ label: 'By input credit', value: Math.max(0, g.paidCredit) }, { label: 'In cash', value: Math.max(0, g.paidCash) }, { label: 'Other', value: Math.max(0, g.paidOther) }])) + '</div>';
      S.push({ key: 's6', title: 'TDS and GST', html: h }); }
    return S;
  }
  function measureBox() { const m = document.createElement('div'); m.className = 'rpt rptm'; m.style.cssText = 'position:absolute;left:-99999px;top:0;width:' + PGW + 'px'; document.body.appendChild(m); return m; }
  const hOf = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return r.height + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0); };
  // split one section (html) into page bodies, each a list of html blocks that fit PGH
  function paginateHtml(html) {
    const m = measureBox(); m.innerHTML = html;
    m.querySelectorAll('.tbar input, .tbar button, .more, .mini, .more-link, .savebar, .cover').forEach(e => e.remove());
    m.querySelectorAll('section.card').forEach(c => { const h3 = c.querySelector('h3'); if (h3 && /^Contents$/i.test(h3.textContent.trim())) c.remove(); });
    const flat = []; const walk = el => Array.from(el.children).forEach(c => { if (/^(DIV|SECTION)$/.test(c.tagName) && ((!c.matches('.tbl,.card,.grid,.kpis,.kpi,.two,.sh,.chart,svg') && c.children.length && !c.querySelector(':scope > table')) || (c.matches('section.card') && c.querySelector('.tbl') && !c.querySelector('svg')))) walk(c); else flat.push(c); }); walk(m);
    // wide tables are shrunk to the page width
    flat.forEach(e => { e.querySelectorAll('.tw').forEach(tw => { tw.style.overflow = 'visible'; tw.style.maxHeight = 'none'; }); e.querySelectorAll('table').forEach(t => { if (t.classList.contains('mini-t')) return; const room = (t.parentElement.clientWidth || PGW) - 2; t.style.width = 'auto'; const w = t.getBoundingClientRect().width; if (w > room) t.style.zoom = Math.max(0.5, room / w).toFixed(3); else t.style.width = ''; }); });
    // headings stay with what follows them
    const grp = []; let pend = [];
    flat.forEach(e => { if (/^H[1-6]$/.test(e.tagName) || e.matches('.sh') || (e.tagName === 'P' && pend.length) || (e.matches('.tbar') && pend.length === 0 && false)) pend.push(e); else { grp.push(pend.concat([e])); pend = []; } });
    if (pend.length) grp.push(pend);
    const pages = []; let cur = [], used = 0;
    const push = () => { if (cur.length) pages.push(cur); cur = []; used = 0; };
    const add = (htmlStr, h) => { if (used + h > PGH && cur.length) push(); cur.push(htmlStr); used += h; };
    grp.forEach(G => {
      const e = G[G.length - 1], pre = G.slice(0, -1), preH = pre.reduce((s, x) => s + hOf(x), 0), preHtml = pre.map(x => x.outerHTML).join('');
      const h = hOf(e) + preH;
      if (e.matches('.tbl') && h > PGH * 0.9) {
        if (pre.length) { if (used + preH + 120 > PGH && cur.length) push(); cur.push(preHtml); used += preH; } // long table: repeat the header on every page
        const t = e.querySelector('table'), z = t.style.zoom || '', head = t.querySelector('thead'), body = Array.from(t.querySelectorAll('tbody tr')), foot = t.querySelector('tfoot');
        const title = (e.querySelector('.tbar h3') || {}).textContent || '', note = e.querySelector('.note');
        const hh = head.getBoundingClientRect().height, fh = foot ? foot.getBoundingClientRect().height : 0, rh = body.map(r => r.getBoundingClientRect().height);
        let i = 0, first = true;
        while (i < body.length) {
          const room = Math.max(60, PGH - used - 34 - hh - fh); let acc = 0, j = i;
          if (used > PGH - 120) { push(); continue; }
          while (j < body.length && (acc + rh[j] <= room || j === i)) { acc += rh[j]; j++; }
          const last = j >= body.length;
          const blk = '<div class="tbl"><div class="tbar"><h3>' + esc(title) + (first ? '' : ' (continued)') + '</h3></div>' + (first && note ? note.outerHTML : '') + '<div class="tw"><table' + (z ? ' style="zoom:' + z + '"' : '') + '>' + head.outerHTML + '<tbody>' + body.slice(i, j).map(r => r.outerHTML).join('') + '</tbody>' + (last && foot ? foot.outerHTML : '') + '</table></div></div>';
          cur.push(blk); used += acc + hh + 34 + (last ? fh : 0); i = j; first = false;
          if (!last) push();
        }
      } else add(preHtml + e.outerHTML, h);
    });
    push(); m.remove(); return pages;
  }
  function reportDoc(scope) {
    const R = st.R, per = dmy(R.period.from) + ' to ' + dmy(R.period.to), co = esc(st.M.company);
    const wantS = scope !== 'detail', wantD = scope !== 'summary';
    // ---- detail sections
    const dt = TABS.filter(([k]) => ['summary', 'compare', 'msod', 'inputs', 'pay', 'bankrep', 'cma', 'mpl', 'settings', 'backup', 'mgmt', 'mis', 'tds', 'cd3', 'dep', 'g2b', 'ceo'].indexOf(k) < 0);
    const secs = [{ key: 'mgmtB', title: 'Management report: dashboard, schedules and annexures', fn: () => V.mgmt(R) }, { key: 'mis', title: 'MIS report (month-wise, with % of sales)', fn: () => V.mis(R) }].concat(dt.map(([k, l]) => ({ key: k, title: l, fn: () => V[k](R) }))).concat([{ key: 'tds', title: 'TDS (income tax, Income-tax Act 2025)', fn: () => V.tds(R) }]);
    // the pages named in the summary headings
    const alias = { summary2: 'mgmtB', ledgers: 'ledgers', expenses: 'expenses' };
    const detail = []; // {key,title,pages:[[html..]]}
    if (wantD) secs.forEach(s => { let h; TBL = {}; try { h = s.fn(); } catch (e) { return; } const pg = paginateHtml(h); if (pg.length) detail.push({ key: s.key, title: s.title, pages: pg }); });
    const sum = wantS ? summaryPages(R) : [];
    // ---- page numbers: 1 cover, 2 contents, then summary, then detail
    let n = 2; const sumNo = {}; sum.forEach(s => { n++; sumNo[s.key] = n; });
    const detNo = {}; detail.forEach(d => { detNo[d.key] = [n + 1, n + d.pages.length]; n += d.pages.length; });
    const total = n;
    const rng = keys => { const out = []; String(keys).split(',').forEach(k => { k = alias[k] || k; if (detNo[k]) out.push(detNo[k]); }); if (!out.length) return ''; out.sort((a, b) => a[0] - b[0]); const one = out.length === 1 && out[0][0] === out[0][1]; return 'Details: ' + (one ? 'page ' : 'pages ') + out.map(r => r[0] === r[1] ? r[0] : r[0] + '-' + r[1]).join(', '); };
    const page = (title, body, no, cls) => '<section class="pg ' + (cls || '') + '"><div class="pgh"><span>' + co + '</span><span>' + esc(title) + '</span></div><div class="pgb">' + body + '</div><footer class="pgf"><span>' + per + '</span><span>Page ' + no + ' of ' + total + '</span></footer></section>';
    const out = [];
    // cover
    out.push('<section class="pg cover-pg"><div class="cvr"><h1>' + co + '</h1><h2>' + (scope === 'detail' ? 'Detailed report' : scope === 'summary' ? 'Management summary report' : 'Management report: summary first, details after') + '</h2><p>' + per + '</p><p class="small">Prepared ' + dmy(new Date().toISOString().slice(0, 10)) + ' from Tally data read ' + esc(st.M.extractedAt || '') + '</p></div></section>');
    // contents
    let toc = '<div class="sh"><h2>Contents</h2></div>';
    toc += '<div class="two">'; if (sum.length) toc += '<div class="card"><h3>Part 1: Management summary (read this first)</h3><table class="ct toc">' + sum.map(s => '<tr><td>' + esc(s.title) + '</td><td class="n">Page ' + sumNo[s.key] + '</td></tr>').join('') + '</table></div>';
    if (detail.length) toc += '<div class="card"><h3>Part 2: Details behind the summary</h3><table class="ct toc">' + detail.map(d => '<tr><td>' + esc(d.title) + '</td><td class="n">' + (detNo[d.key][0] === detNo[d.key][1] ? 'Page ' + detNo[d.key][0] : 'Pages ' + detNo[d.key][0] + ' to ' + detNo[d.key][1]) + '</td></tr>').join('') + '</table></div>';
    toc += '</div>';
    out.push(page('Contents', toc, 2));
    sum.forEach(s => { const body = s.html.replace(/<span class="dref" data-dref="([^"]*)"><\/span>/, (m0, k) => rng(k)); out.push(page('Part 1: Management summary', body, sumNo[s.key], 'sumpg')); });
    detail.forEach(d => d.pages.forEach((blocks, i) => out.push(page('Part 2: ' + d.title + (d.pages.length > 1 ? ' (' + (i + 1) + '/' + d.pages.length + ')' : ''), (i === 0 ? '<div class="sh"><h2>' + esc(d.title) + '</h2></div>' : '') + blocks.join(''), detNo[d.key][0] + i, 'detpg'))));
    const d = document.createElement('div'); d.className = 'rpt'; d.innerHTML = out.join('');
    return d;
  }
  window.__reportDoc = scope => reportDoc(scope);
  function printReport(scope) {
    const pv = $('#printview'); pv.innerHTML = ''; pv.appendChild(scope === 'page' ? reportHTML(scope) : reportDoc(scope));
    document.body.classList.add('printing');
    setTimeout(() => { window.print(); document.body.classList.remove('printing'); pv.innerHTML = ''; }, 300);
  }
  function pageSheets() {
    const keep = TBL; TBL = {}; V[st.tab](st.R); const list = Object.values(TBL); TBL = keep; return list.map(sheetFrom);
  }
  function busy(on, msg) { const o = $('#busy'); o.hidden = !on; if (msg) o.querySelector('span').textContent = msg; }
  async function exportPDF(scope) {
    const d = scope === 'page' ? reportHTML(scope) : reportDoc(scope);
    const css = Array.from(document.querySelectorAll('style')).map(x => x.textContent).join('\n');
    const doc = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>' + esc(st.M.company) + '</title><style>' + css + '\n#printview{display:block!important}body{background:#fff}</style></head><body><div id="printview">' + (scope === 'page' ? d.innerHTML : d.outerHTML) + '</div></body></html>';
    busy(true, 'Making the PDF…');
    try {
      const r = await fetch('api/pdf', { method: 'POST', body: doc, headers: { 'Content-Type': 'text/html' } });
      const ct = r.headers.get('Content-Type') || '';
      if (!r.ok || ct.indexOf('pdf') < 0) { let m = ''; try { m = (await r.json()).message; } catch (e) { } throw new Error(m || 'PDF failed'); }
      download(await r.blob(), (scope === 'page' ? TABS.find(t => t[0] === st.tab)[1] : REPORT_NAME[scope]) + ' - ' + fileBase() + '.pdf');
    } catch (e) { busy(false); if (confirm('The PDF could not be made directly (' + e.message + ').\n\nOpen the print window instead? Choose "Save as PDF" there.')) printReport(scope); }
    busy(false);
  }
  async function exportWord(scope) {
    busy(true, 'Making the Word file…');
    try {
      const d = reportHTML(scope); d.style.cssText = 'position:absolute;left:-99999px;top:0;width:1200px'; document.body.appendChild(d);
      const blob = await DOCX.build(d, { title: st.M.company + ' - report', footer: st.M.company + ' · ' + dmy(st.R.period.from) + ' to ' + dmy(st.R.period.to) });
      d.remove();
      download(blob, (scope === 'page' ? TABS.find(t => t[0] === st.tab)[1] : REPORT_NAME[scope]) + ' - ' + fileBase() + '.docx');
    } catch (e) { alert('The Word file could not be made: ' + e.message); }
    busy(false);
  }
  function doExport(kind, scope) {
    if (!st.R) return;
    if (kind === 'xlsx') { if (scope === 'page') { const sh = pageSheets(); if (!sh.length) return alert('This page has no tables to export. Use PDF or Word.'); download(XLSX.workbook(sh), TABS.find(t => t[0] === st.tab)[1] + ' - ' + fileBase() + '.xlsx'); } else exportAll(); }
    if (kind === 'pdf') exportPDF(scope);
    if (kind === 'docx') exportWord(scope);
    if (kind === 'print') printReport(scope);
  }

  // ------------------------------------------------------------ companies, licences (one key per company) and the one-time Tally link
  async function api(url, body) {
    const r = await fetch(url, body === undefined ? { cache: 'no-store' } : { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } });
    return r.json();
  }
  const fmtD = iso => iso ? dmy(iso.slice(0, 10)) : '-';
  const STATE_TXT = { valid: 'Active', expired: 'Expired', blocked: 'Blocked', none: 'Not activated', clock: 'Date problem', noserver: 'Not set up' };
  const cur = () => (st.S && st.S.companies.find(c => c.id === st.S.current)) || null;
  function licInfo(L) {
    L = L || {};
    return '<table class="kv">' +
      '<tr><td>Company</td><td><b>' + esc(L.company || '-') + '</b></td></tr>' +
      '<tr><td>Licence</td><td><b class="' + (L.state === 'valid' ? 'okc' : 'badc') + '">' + (STATE_TXT[L.state] || '-') + '</b></td></tr>' +
      (L.customer ? '<tr><td>Licensed to</td><td>' + esc(L.customer) + '</td></tr>' : '') +
      (L.key ? '<tr><td>Key</td><td>' + esc(L.key) + '</td></tr>' : '') +
      (L.activated ? '<tr><td>Activated on</td><td>' + fmtD(L.activated) + '</td></tr>' : '') +
      (L.validTill ? '<tr><td>Valid till</td><td>' + fmtD(L.validTill) + (L.state === 'valid' ? ' (' + L.daysLeft + ' day' + (L.daysLeft === 1 ? '' : 's') + ' left)' : '') + '</td></tr>' : '') +
      (L.lastOnline ? '<tr><td>Last verified online</td><td>' + esc(L.lastOnline) + '</td></tr>' : '') +
      '<tr><td>This computer\'s ID</td><td><code>' + esc((st.S && st.S.machine) || L.machine || '') + '</code></td></tr></table>';
  }
  function companiesTable() {
    const S = st.S; if (!S || !S.companies.length) return '<p>No company linked yet.</p>';
    return '<div class="tw"><table><thead><tr><th>Company</th><th>Tally</th><th>Last refresh</th><th></th></tr></thead><tbody>' +
      S.companies.map(c => { return '<tr><td><b>' + esc(c.name) + '</b>' + (c.id === S.current ? ' <span class="pill">open</span>' : '') + '</td><td>' + esc(c.host + ':' + c.port) + '</td><td>' + esc(c.lastSync || '-') + '</td>' +
        '<td class="acts">' + (c.id !== S.current ? '<button class="btn mini2" data-open="' + c.id + '">Open</button>' : '') + '<button class="btn mini2 ghost" data-unlink="' + c.id + '">Remove</button></td></tr>'; }).join('') + '</tbody></table></div>';
  }
  function licBadge() {
    const b = $('#lic'), c = cur(); b.hidden = true; b.style.display = 'none';
    const sel = $('#compSel');
    if (st.S) sel.innerHTML = st.S.companies.map(x => '<option value="' + x.id + '"' + (x.id === st.S.current ? ' selected' : '') + '>' + esc(x.name) + (x.licence.state === 'valid' ? '' : ' (' + (STATE_TXT[x.licence.state] || '').toLowerCase() + ')') + '</option>').join('') + '<option value="__add">+ Link another company…</option><option value="__rm">− Remove the open company…</option>';
    sel.hidden = !(st.S && st.S.companies.length);
    if (!c) { b.textContent = 'Licence'; b.className = 'licb'; return; }
    const L = c.licence;
    if (L.state !== 'valid') { b.textContent = 'Licence: ' + (STATE_TXT[L.state] || 'check').toLowerCase(); b.className = 'licb bad'; return; }
    b.textContent = 'Licence: ' + L.daysLeft + ' day' + (L.daysLeft === 1 ? '' : 's') + ' left';
    b.className = 'licb' + (L.daysLeft <= 30 ? ' warn' : '');
    b.title = c.name + ' · valid till ' + fmtD(L.validTill);
  }
  function gate(name, title, html) {
    st.gate = name; document.body.classList.add('gated');
    setStatus(name === 'licence' ? 'Licence needed' : 'Link a Tally company', 'err');
    $('#asof').textContent = title; $('#company').textContent = (cur() && name !== 'link') ? cur().name : 'Tally Business Dashboard';
    $('#ptitle').textContent = title; $('#psub').textContent = '';
    $('#view').innerHTML = html;
  }
  function ungate() { st.gate = null; document.body.classList.remove('gated'); }

  // licence screen for one company (renew / verify)
  function showLicence(id, msg) {
    const c = (st.S.companies.find(x => x.id === id)) || cur(); if (!c) { st.found = null; return showLink(); }
    const L = c.licence; st.licFor = c;
    const valid = L.state === 'valid';
    let h = '';
    if (L.state === 'noserver') h = card('Licence', '<p class="badc"><b>' + esc(L.message) + '</b></p>' + licInfo(L));
    else {
      h = card(valid ? 'Renew licence - ' + c.name : 'Licence needed - ' + c.name,
        (L.message ? '<p class="' + (valid ? '' : 'badc') + '"><b>' + esc(L.message) + '</b></p>' : '') +
        '<p>Each Tally company has its own licence key. Enter the ' + (L.state === 'none' ? 'licence' : 'renewal') + ' key for <b>' + esc(c.name) + '</b>. ' +
        (L.state === 'none' ? '' : 'A renewal adds its period after the current end date. ') + 'Internet is needed only for this step.</p>' +
        '<div class="form"><label>Licence key <input id="lkey" size="30" placeholder="TD-XXXX-XXXX-XXXX-XXXX" autocomplete="off" spellcheck="false"></label>' +
        '<button class="btn primary" id="lgo">' + (L.state === 'none' ? 'Activate' : 'Renew') + '</button> <button class="btn" data-verify="' + c.id + '">Verify online</button>' +
        (valid ? ' <button class="btn ghost" id="lback">Back to reports</button>' : '') + '</div>' +
        '<p id="lmsg" class="' + (msg && msg.err ? 'badc' : 'okc') + '">' + esc(msg ? msg.text : '') + '</p>');
      h += card('Licence details', licInfo(L));
    }
    const others = st.S.companies.filter(x => x.id !== c.id);
    h += card('Other companies', (others.length ? companiesTable() : '<p>No other company linked.</p>') + '<p><button class="btn" id="addComp">+ Link another company</button></p>');
    gate('licence', 'Licence', h);
    const k = $('#lkey'); if (k) { k.focus(); k.addEventListener('keydown', e => { if (e.key === 'Enter') $('#lgo').click(); }); }
  }
  async function licGo() {
    const c = st.licFor, key = $('#lkey').value.trim();
    if (!key) { $('#lmsg').textContent = 'Enter the key.'; $('#lmsg').className = 'badc'; return; }
    $('#lgo').disabled = true; $('#lmsg').className = ''; $('#lmsg').textContent = 'Checking the key online…';
    let j; try { j = await api('api/license/renew', { key, company: c.name }); } catch (e) { j = { ok: false, message: 'The program is not responding. Close the window and start it again.' }; }
    await loadState();
    if (!j.ok) { showLicence(c.id, { err: true, text: j.message }); $('#lkey').value = key; return; }
    alert('Licence for ' + c.name + ' is active.\n\nValid till ' + fmtD(j.licence.validTill) + ' (' + j.licence.daysLeft + ' days).');
    boot();
  }
  async function licVerify(id) {
    const c = st.S.companies.find(x => x.id === id); if (!c) return;
    setStatus('Verifying licence online…', 'busy');
    let j; try { j = await api('api/license/check', { company: c.name }); } catch (e) { j = { ok: false, message: e.message }; }
    await loadState();
    setStatus(j.ok ? 'Licence verified online' : 'Could not verify: ' + j.message, j.ok ? 'ok' : 'err');
    if (st.gate === 'licence') return showLicence(id, j.ok ? { text: 'Verified online.' } : { err: true, text: j.message });
    if (id === st.S.current && j.licence && j.licence.state !== 'valid') return showLicence(id, { err: true, text: j.message || j.licence.message });
    if (st.tab === 'settings' && !st.gate) render();
  }

  // link wizard: 1 find Tally, 2 choose company, 3 key for that company
  // Link screen: finds every TallyPrime on this computer by itself (any port) and lists
  // its open companies. A company with a valid licence opens straight away; any other
  // needs its own key.
  function showLink(info) {
    if (!st.tcfg) { st.tcfg = { host: 'localhost', port: '', path: '' }; loadTally().then(() => showLink(info)); }
    const L = st.link || (st.link = { host: 'localhost', port: '' });
    const linked = st.S && st.S.companies.length;
    const F = st.found;
    let body = '<p>The program looks for TallyPrime on this computer by itself, on any port. Click <b>Open dashboard</b> for a company; its data is read once and kept on this computer.</p>';
    if (!F) body += '<p class="note" id="cmsg">Searching TallyPrime on this computer…</p>';
    else {
      if (F.companies.length) {
        body += '<div class="tw"><table class="kv ltab"><thead><tr><th>Company open in TallyPrime</th><th>Tally port</th><th>Licence</th><th>Action</th></tr></thead><tbody>' +
          F.companies.map((x, i) => {
            const s = st.S && st.S.companies.find(c => c.id === x.id), lic = s ? s.licence : null;
            let status, act;
            if (x.state === 'valid') {
              status = '<span class="pill ok">Active' + (lic ? ' till ' + fmtD(lic.validTill) : '') + '</span>';
              act = '<button class="btn primary" data-act="' + i + '">Open dashboard</button>';
            } else {
              status = '<span class="pill ' + (x.state === 'expired' ? 'warn' : 'bad') + '">' + (x.state === 'expired' ? 'Expired' : x.state === 'blocked' ? 'Blocked' : 'Key needed') + '</span>';
              act = '<input id="k_' + i + '" size="24" placeholder="Licence key" autocomplete="off" spellcheck="false"> <button class="btn primary" data-act="' + i + '">' + (x.state === 'expired' ? 'Renew and open' : 'Activate and open') + '</button>';
            }
            return '<tr><td><b>' + esc(x.name) + '</b></td><td>' + x.port + '</td><td>' + status + '</td><td class="acts">' + act + '</td></tr>';
          }).join('') + '</tbody></table></div>';
      }
      const closed = (st.S ? st.S.companies : []).filter(c => !F.companies.some(x => x.id === c.id));
      if (closed.length) body += '<h4>Linked, but not open in TallyPrime now</h4><p class="note">Their dashboards show the last data read. To update, open the company in TallyPrime and click Refresh.</p><div class="acts">' +
        closed.map(c => '<button class="btn" data-open="' + c.id + '">' + esc(c.name) + '</button>').join(' ') + '</div>';
      body += '<p id="cmsg" class="' + (info && info.err ? 'badc' : F.message ? 'badc' : 'okc') + '">' + esc(info ? info.text : F.message || ('TallyPrime found on port ' + F.ports.join(', ') + ' · ' + F.companies.length + ' compan' + (F.companies.length === 1 ? 'y' : 'ies') + ' open.')) + '</p>';
      body += '<p><button class="btn" id="cscan">Search again</button>' + (linked ? ' <button class="btn ghost" id="cback">Cancel</button>' : '') + '</p>';
      body += tallyForm();
    }
    body += folderForm();
    gate('link', 'Tally companies', card(linked ? 'Open or link a Tally company' : 'Welcome - link your Tally company', body));
    if (!F) linkScan();
  }
  function folderForm() {
    const last = (st.S && st.S.companies.find(c => c.source)) || {};
    return '<h4>No Tally? Open data from a folder</h4><p class="note">The dashboard opens and works without any Tally link. Type the folder that holds the Tally CSV files (Company.csv, Ledgers.csv, Vouchers.csv, LedgerEntries.csv …), for example <b>C:\\TallyToPowerBI\\TallyData</b>. Refresh then reads that folder again.</p>' +
      '<div class="form"><label>Data folder (path) <input id="fpath" value="' + esc(last.source || '') + '" size="52" placeholder="C:\\TallyToPowerBI\\TallyData"></label></div><p><button class="btn primary" id="fgo">Open data from this folder</button> <span id="fmsg" class="note"></span></p>';
  }
  function tallyForm() {
    const T = st.tcfg || { host: 'localhost', port: '', path: '' };
    return '<h4>Tally connection (change only if Tally is not found)</h4><p class="note">Normally nothing needs to be typed. If TallyPrime is not found, type where it is (the program folder, or your data folder). The reading itself goes through the Tally port, so TallyPrime must be open with <b>F1 Help &gt; Settings &gt; Connectivity &gt; TallyPrime acts as: Both</b>.</p>' +
      '<div class="form"><label>Tally computer <input id="chost" value="' + esc(T.host || 'localhost') + '" size="16"></label><label>Tally port <input id="cport" type="number" placeholder="automatic" value="' + esc(T.port || '') + '"></label>' +
      '<label>Tally folder (path) <input id="cpath" value="' + esc(T.path || '') + '" size="44" placeholder="C:\\Program Files\\TallyPrime"></label></div>' +
      '<p><button class="btn" id="csave">Save and search</button> <button class="btn" id="cstart">Start TallyPrime</button> <span id="cpmsg" class="note">' + (T.kind === 'missing' ? '<span class="badc">This folder does not exist on this computer. Check the path.</span>' : T.kind === 'data' ? '<span class="okc">Folder accepted: it looks like your Tally <b>data</b> folder. Nothing more is needed for reading: keep Tally open with the company loaded, then click Search. (To use the Start TallyPrime button, type the folder that contains TallyPrime.exe instead.)</span>' : T.exe ? 'Found: ' + esc(T.exe) : '') + '</span></p>';
  }
  async function loadTally() { try { st.tcfg = await api('api/tally/config'); } catch (e) { } }
  async function tallySave() {
    const body = { host: $('#chost').value.trim() || 'localhost', port: +$('#cport').value || 0, path: $('#cpath').value.trim() };
    try { st.tcfg = await api('api/tally/config', body); } catch (e) { }
    st.link = { host: body.host, port: body.port || '' };
  }
  async function linkScan(useForm) {
    if (useForm) { await tallySave(); }
    st.found = null;
    const L = st.link || { host: 'localhost' };
    let j; try { j = await api('api/tally/scan', { host: L.host, port: +L.port || 0 }); } catch (e) { j = { ok: false, companies: [], ports: [], message: e.message }; }
    st.found = j; showLink();
  }
  async function linkGo(i) {
    const x = st.found.companies[i], k = $('#k_' + i), key = k ? k.value.trim() : '';
    const s = st.S && st.S.companies.find(c => c.id === x.id);
    if (x.state === 'valid' && s) { st.found = null; return selectCompany(s.id); }
    if (x.state !== 'valid' && !key) { $('#cmsg').className = 'badc'; $('#cmsg').textContent = 'Enter the licence key for ' + x.name + '.'; if (k) k.focus(); return; }
    document.querySelectorAll('[data-act]').forEach(b => b.disabled = true);
    $('#cmsg').className = '';
    $('#cmsg').textContent = (key ? 'Checking the key, then reading' : 'Reading') + ' all data of "' + x.name + '" from Tally. This can take a minute…';
    let j; try { j = await api('api/company/link', { company: x.name, key, host: x.host, port: x.port }); } catch (e) { j = { ok: false, message: e.message }; }
    if (!j.ok && !j.linked) { document.querySelectorAll('[data-act]').forEach(b => b.disabled = false); $('#cmsg').className = 'badc'; $('#cmsg').textContent = j.message; return; }
    if (j.licence && key) alert('Licence activated for ' + x.name + '.\n\nValid till ' + fmtD(j.licence.validTill) + ' (' + j.licence.daysLeft + ' days).');
    if (!j.ok) alert('The company is linked, but its data could not be read now:\n\n' + j.message + '\n\nClick "Refresh from Tally" later.');
    st.link = null; st.found = null; boot(j.ok ? 'Opened ' + x.name + ' · ' + j.message : null);
  }
  // After start: if the company shown is not open in Tally but another licensed one is, switch to it.
  async function autoPick() {
    if (cur() && cur().source) return; // working from a data folder: no Tally needed
    let j; try { j = await api('api/tally/scan', {}); } catch (e) { return; }
    if (!j.companies || !j.companies.length) return;
    const c = cur(), open = j.companies;
    if (c && open.some(x => x.id === c.id)) { const n = open.filter(x => x.id !== c.id && x.state !== 'valid').length; if (n) setStatus(st.statusText + ' · ' + n + ' other compan' + (n === 1 ? 'y is' : 'ies are') + ' open in Tally without a licence - choose "+ Link another company"', 'ok'); return; }
    const ok = open.find(x => x.state === 'valid' && st.S.companies.some(s => s.id === x.id));
    if (ok) { await api('api/company/select', { id: ok.id }); return boot('Opened ' + ok.name + ' - the company open in TallyPrime now'); }
    const any = open.find(x => x.state === 'valid');
    if (any) { st.found = j; return showLink(); }
    if (c) setStatus(st.statusText + ' · TallyPrime has ' + open.map(x => x.name).join(', ') + ' open, which needs a licence key - choose "+ Link another company"', 'ok');
  }
  async function selectCompany(id) {
    await api('api/company/select', { id }); st.tab = st.tab === 'settings' ? 'summary' : st.tab; boot();
  }
  async function unlinkCompany(id) {
    const c = st.S.companies.find(x => x.id === id);
    if (!c || !confirm('Remove "' + c.name + '" from this dashboard?')) return;
    const del = confirm('Also delete everything this dashboard saved for "' + c.name + '"?\n\nOK = delete the saved data, backups and your saved choices for this company (cannot be undone; your Tally data and files are not touched)\nCancel = keep the saved data, so linking the company again is quick');
    await api('api/company/remove', { id, deleteData: del });
    if (del) { try { Object.keys(localStorage).filter(k => k.indexOf(c.name) >= 0).forEach(k => localStorage.removeItem(k)); } catch (e) { } }
    boot();
  }
  function gateClick(t) {
    if (t.id === 'lgo') { licGo(); return true; }
    if (t.id === 'lback' || t.id === 'cback') { boot(); return true; }
    if (t.id === 'fgo') { (async () => { const m = $('#fmsg'); m.className = 'note'; m.textContent = 'Reading folder…'; let j; try { j = await api('api/company/folder', { path: $('#fpath').value }); } catch (e) { j = { ok: false, message: e.message }; } if (!j.ok) { m.className = 'badc'; m.textContent = j.message; return; } st.link = null; st.found = null; boot('Opened ' + j.name + ' from folder · ' + j.message); })(); return true; }
    if (t.id === 'cscan') { st.found = null; showLink(); return true; }
    if (t.id === 'cscan2' || t.id === 'csave') { linkScan(true); return true; }
    if (t.id === 'cstart') { (async () => { await tallySave(); const j = await api('api/tally/start', {}); $('#cpmsg').className = j.ok ? 'okc' : 'badc'; $('#cpmsg').textContent = j.message; })(); return true; }
    if (t.dataset.act) { linkGo(+t.dataset.act); return true; }
    if (t.id === 'addComp') { st.link = null; st.found = null; showLink(); return true; }
    if (t.dataset.open) { selectCompany(t.dataset.open); return true; }
    if (t.dataset.renew) { showLicence(t.dataset.renew); return true; }
    if (t.dataset.verify) { licVerify(t.dataset.verify); return true; }
    if (t.dataset.unlink) { unlinkCompany(t.dataset.unlink); return true; }
    return false;
  }

  // ------------------------------------------------------------ refresh
  async function refresh(silent) {
    if (st.refreshing) return;
    st.refreshing = true; setStatus('Reading data from Tally…', 'busy'); $('#refresh').disabled = true;
    try {
      const j = await api('api/refresh', {});
      if (j.licence) { st.refreshing = false; $('#refresh').disabled = false; return boot(); }
      if (j.needCompany) { st.refreshing = false; $('#refresh').disabled = false; st.found = null; return showLink(); }
      if (!j.ok) throw new Error(j.message || 'Refresh failed');
      await loadData(); compute(); renderHeader(); render();
      setStatus('Updated from Tally at ' + new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }), 'ok');
    } catch (e) { setStatus('Could not read Tally: ' + e.message, 'err'); if (!silent) alert('Could not read Tally:\n\n' + e.message); }
    st.refreshing = false; $('#refresh').disabled = false;
  }
  function setStatus(t, cls) { const el = $('#status'); el.textContent = t; el.className = cls || ''; }

  // ------------------------------------------------------------ events
  function bind() {
    document.addEventListener('click', e => {
      const t = e.target.closest('button, a, th');
      if (!t) return;
      if (t.dataset.tab) { st.tab = t.dataset.tab; render(); window.scrollTo(0, 0); return; }
      if (t.dataset.goto) { e.preventDefault(); st.tab = t.dataset.goto; render(); return; }
      if (t.dataset.x) { exportTable(t.dataset.id, t.dataset.x); return; }
      if (t.dataset.more) { TBL[t.dataset.more].showAll = true; rerenderTable(t.dataset.more); return; }
      if (t.tagName === 'TH' && t.dataset.id) { const sp = TBL[t.dataset.id]; if (sp.sortK === t.dataset.k) sp.sortD = -(sp.sortD || -1); else { sp.sortK = t.dataset.k; sp.sortD = -1; } rerenderTable(t.dataset.id); return; }
      if (t.id === 'refresh') refresh();
      if (t.dataset.exp) { $('#dlmenu').hidden = true; doExport(t.dataset.exp, t.dataset.scope); return; }
      if (t.id === 'dlbtn') { $('#dlmenu').hidden = !$('#dlmenu').hidden; return; }
      if (t.id === 'lic') { if (cur()) showLicence(cur().id); return; }
      if (gateClick(t)) return;
      if (t.id === 'applyDates') { st.settings.from = $('#from').value; st.settings.to = $('#to').value; saveSettings(); compute(); renderHeader(); render(); $('#custom').hidden = true; }
      if (t.id === 'saveSet') {
        const s = st.settings;
        s.overdueDays = +$('#s_over').value || 180; s.fyStartMonth = +$('#s_fy').value || 4; s.apportion = $('#s_ap').checked;
        ['ledgerSite', 'partySite', 'salesType', 'expenseHead', 'siteState', 'classOverride'].forEach(k => { s[k] = s[k] || {}; });
        const auto = E.suggestMappings(st.M);
        document.querySelectorAll('[data-map]').forEach(el => {
          const k = el.dataset.map, l = el.dataset.l, v = el.value.trim();
          if (((auto[k] || {})[l] || '') === v) delete s[k][l]; else s[k][l] = v;
        });
        saveSettings(); compute(); renderHeader(); render(); setStatus('Settings saved', 'ok');
      }
      if (t.id === 'resetSet') { if (confirm('Remove all your site, head and sales-type choices and go back to automatic values?')) { ['ledgerSite', 'partySite', 'salesType', 'expenseHead', 'siteState', 'classOverride'].forEach(k => delete st.settings[k]); saveSettings(); compute(); render(); } }
    });
    document.addEventListener('mousedown', e => { if (!e.target.closest('#dl')) { const m = $('#dlmenu'); if (m) m.hidden = true; } });
    document.addEventListener('input', e => {
      const el = e.target;
      if (el.classList.contains('tf')) { const id = el.dataset.id; TBL[id].filter = el.value; const pos = el.selectionStart; rerenderTable(id); const n = document.querySelector('.tf[data-id="' + id + '"]'); if (n) { n.focus(); n.setSelectionRange(pos, pos); } }
    });
    $('#period').addEventListener('change', e => {
      if (e.target.value === 'custom') { $('#custom').hidden = false; return; }
      const [a, b] = e.target.value.split('|'); st.settings.from = a; st.settings.to = b; saveSettings(); compute(); renderHeader(); render();
    });
    $('#basis').addEventListener('change', e => { st.settings.basis = e.target.value; saveSettings(); compute(); render(); });
    const tip = $('#tip');
    document.addEventListener('mousemove', e => {
      const g = e.target.closest && e.target.closest('[data-tip]');
      if (!g) { tip.style.display = 'none'; return; }
      tip.textContent = g.getAttribute('data-tip'); tip.style.display = 'block';
      const x = Math.min(window.innerWidth - tip.offsetWidth - 10, e.clientX + 14); tip.style.left = x + 'px'; tip.style.top = (e.clientY + 16) + 'px';
    });
  }

  // start-up: company list -> licence of the open company -> stored data. Tally is read again only by the Refresh button.
  async function loadState() { st.S = await api('api/state'); const vb = $('#ver'); if (vb) vb.textContent = 'Version ' + st.S.version; licBadge(); return st.S; }
  async function boot(msg) {
    try { await loadState(); } catch (e) { $('#view').innerHTML = '<div class="card"><h3>The program is not running</h3><p>Close this window and start <b>Tally Business Dashboard</b> again.</p></div>'; return; }
    const c = cur();
    if (!c) { st.found = null; return showLink(); }
    if (c.licence.state !== 'valid') return showLicence(c.id);
    ungate();
    st.M = null; st.R = null;
    await loadSettings();
    try { await loadData(); }
    catch (e) { gate('nodata', c.name, card('No data yet for ' + c.name, '<p>' + esc(e.message) + '</p><p>Open the company in TallyPrime and click <b>Refresh from Tally</b> at the top.</p>')); document.body.classList.remove('gated'); $('#dl').style.display = 'none'; return; }
    $('#dl').style.display = '';
    compute(); renderHeader(); render();
    const L = c.licence;
    st.statusText = msg || ('Showing data read ' + (st.M.extractedAt || '') + ' · click Refresh to update');
    setStatus(st.statusText, 'ok');
    if (L.daysLeft <= 15 && !st.warned) { st.warned = true; setTimeout(() => alert('The licence for ' + c.name + ' ends on ' + fmtD(L.validTill) + ' (' + L.daysLeft + ' day' + (L.daysLeft === 1 ? '' : 's') + ' left).\nAsk your software provider for a renewal key.'), 400); }
  }
  async function start() {
    bind();
    $('#compSel').addEventListener('change', e => { const v = e.target.value; if (v === '__rm') { licBadge(); if (st.S && st.S.current) unlinkCompany(st.S.current); return; } if (v === '__add') { licBadge(); st.link = null; st.found = null; showLink(); return; } selectCompany(v); });
    setInterval(() => { fetch('api/ping', { cache: 'no-store' }).catch(() => { }); }, 60000);
    fetch('api/ping').catch(() => { });
    setInterval(async () => { try { const was = cur() && cur().licence.state; await loadState(); if (was === 'valid' && cur() && cur().licence.state !== 'valid') showLicence(cur().id); } catch (e) { } }, 30 * 60000);
    await boot();
    if (cur() && !document.body.classList.contains('gated')) autoPick();
  }
  window.addEventListener('DOMContentLoaded', start);
})();
