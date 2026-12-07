/* =====================================================================
   RIHLA - web application (also shown inside the Android app)
   The web application NEVER reads the GPS. All movement data comes from
   the registered Android phone through the database.
   ===================================================================== */
(function () {
  'use strict';

  // ---- Option lists: the ONLY place where these choices are defined ----
  const DISTANCES = [
    { v: 500, t: '500 Metres' },
    { v: 1000, t: '1 Kilometre' },
    { v: 2000, t: '2 Kilometres' }
  ];
  const HALTS = [5, 10, 15, 30].map(function (v) { return { v: v, t: v + ' Minutes' }; });
  const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const DAY_NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const MODE_HINT = {
    business: 'Sunday to Thursday, 8:00 AM to 5:00 PM.',
    non_business: 'Sunday to Thursday 5:00 PM to 8:00 AM, plus all day Friday and Saturday.',
    all_day: '24 hours a day, 7 days a week.',
    custom: 'Your own days and times, chosen below.'
  };
  const TYPE_LABEL = {
    halt: 'Halt', transit: 'In Transit', stop: 'Short Stop',
    pending: 'Arrived (qualifying)', unavailable: 'No Location Data'
  };

  const CFG = window.APP_CONFIG || {};
  const bridge = window.AndroidBridge || null;
  const $ = function (id) { return document.getElementById(id); };

  if (!CFG.supabaseUrl || !CFG.supabaseKey || !window.supabase) {
    document.body.innerHTML = '<div style="padding:30px;font:14px Arial;color:#0F2B53">' +
      '<b>Setup is not finished.</b><br><br>The database address and key have not been added yet. ' +
      'Please follow the User Guide, step "Add the secrets to GitHub", then run the build again.</div>';
    return;
  }
  const sb = window.supabase.createClient(CFG.supabaseUrl, CFG.supabaseKey,
    { auth: { persistSession: true, autoRefreshToken: true } });

  let user = null;
  let settings = null;
  let holidays = {};
  let reportRows = [];
  let searchMode = null;          // search text when showing search results
  let visited = [];
  let coordinators = [];
  let activeTab = 'config';

  // ------------------------------------------------------------------ helpers
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function toast(msg) {
    const t = $('toast'); t.textContent = msg; t.classList.remove('hidden');
    clearTimeout(toast.h); toast.h = setTimeout(function () { t.classList.add('hidden'); }, 2200);
  }
  function ask(text, withInput, value) {
    return new Promise(function (resolve) {
      const box = $('modal'); const p = $('modalText');
      p.innerHTML = esc(text) + (withInput ? '<br><input id="modalInput" style="width:100%;margin-top:8px;padding:6px">' : '');
      box.classList.remove('hidden');
      if (withInput) { $('modalInput').value = value || ''; $('modalInput').focus(); }
      function done(ok) {
        const v = withInput && ok ? $('modalInput').value.trim() : ok;
        box.classList.add('hidden'); $('modalYes').onclick = null; $('modalNo').onclick = null;
        resolve(v);
      }
      $('modalYes').onclick = function () { done(true); };
      $('modalNo').onclick = function () { done(false); };
    });
  }
  function hhmm(t) { return (t || '').slice(0, 5); }
  function isoDate(d) {
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }
  function addDays(iso, n) {
    const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function fmtTime(ts, tz) {
    try {
      return new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', hour12: true, timeZone: tz || undefined })
        .format(new Date(ts));
    } catch (e) {
      return new Date(ts).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    }
  }
  function fmtDuration(a, b) {
    const m = Math.round((new Date(b) - new Date(a)) / 60000);
    if (m < 1) return 'Less than 1 Minute';
    const h = Math.floor(m / 60), mm = m % 60, out = [];
    if (h) out.push(h + (h === 1 ? ' Hour' : ' Hours'));
    if (mm) out.push(mm + (mm === 1 ? ' Minute' : ' Minutes'));
    return out.join(' ');
  }
  function ago(ts) {
    if (!ts) return 'never';
    const m = Math.round((Date.now() - new Date(ts)) / 60000);
    if (m < 1) return 'just now';
    if (m < 60) return m + ' min ago';
    if (m < 1440) return Math.round(m / 60) + ' hours ago';
    return new Date(ts).toLocaleString();
  }
  function dayHeading(iso) {
    const p = iso.split('-');
    const wd = DAY_NAMES[new Date(iso + 'T00:00:00Z').getUTCDay()];
    const occ = holidays[iso] ? ' (' + holidays[iso] + ')' : '';
    return p[2] + '-' + p[1] + '-' + p[0] + ', ' + wd + occ;
  }
  function coordsLink(lat, lon) {
    if (lat == null || lon == null) return '';
    const s = Number(lat).toFixed(5) + ', ' + Number(lon).toFixed(5);
    return '<a href="https://www.google.com/maps?q=' + lat + ',' + lon + '" target="_blank" rel="noopener">' + s + '</a>';
  }
  async function fetchAll(makeQuery) {
    const out = []; let from = 0; const size = 1000;
    for (;;) {
      const res = await makeQuery().range(from, from + size - 1);
      if (res.error) throw res.error;
      out.push.apply(out, res.data || []);
      if (!res.data || res.data.length < size) return out;
      from += size;
    }
  }

  // ------------------------------------------------------------------ login
  async function start() {
    const res = await sb.auth.getSession();
    const session = res && res.data && res.data.session;
    if (session) enter(session.user); else $('login').classList.remove('hidden');
  }
  $('loginForm').addEventListener('submit', async function (e) {
    e.preventDefault();
    $('loginErr').textContent = 'Signing in…';
    const res = await sb.auth.signInWithPassword({ email: $('email').value.trim(), password: $('password').value });
    if (res.error) { $('loginErr').textContent = 'Email or password is not correct.'; return; }
    $('loginErr').textContent = '';
    enter(res.data.user);
  });
  $('signOut').addEventListener('click', async function () {
    const ok = await ask(bridge
      ? 'Sign out of the screens on this phone? Tracking on this phone continues in the background.'
      : 'Sign out?');
    if (!ok) return;
    await sb.auth.signOut(); location.reload();
  });

  async function enter(u) {
    user = u;
    $('login').classList.add('hidden'); $('app').classList.remove('hidden');
    $('whoEmail').textContent = u.email || '';
    await loadSettings();
    loadHolidays();
    await deviceStatus();
    setInterval(periodicRefresh, 60000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) periodicRefresh(); });
  }
  window.onAppResume = periodicRefresh;   // called by the Android app when it comes to the front

  async function periodicRefresh() {
    if (!user) return;
    if (activeTab === 'config') { await loadSettings(true); deviceStatus(); }
    if (activeTab === 'report' && !searchMode && $('rTo').value >= isoDate(new Date())) loadReport(true);
  }

  // ------------------------------------------------------------------ tabs
  document.querySelectorAll('nav button').forEach(function (b) {
    b.addEventListener('click', function () { showTab(b.dataset.tab); });
  });
  function showTab(name) {
    activeTab = name;
    document.querySelectorAll('nav button').forEach(function (b) { b.classList.toggle('on', b.dataset.tab === name); });
    ['config', 'report', 'coord'].forEach(function (t) { $('tab-' + t).classList.toggle('hidden', t !== name); });
    if (name === 'report' && !$('rFrom').value) {
      const today = isoDate(new Date());
      $('rTo').value = today; $('rFrom').value = addDays(today, -6);
      loadReport();
    } else if (name === 'report') {
      if (!searchMode) loadReport(true);
    }
    if (name === 'coord') loadCoordinators();
    if (name === 'config') { loadSettings(true); deviceStatus(); }
  }

  // ------------------------------------------------------------------ configuration tab
  async function loadSettings(quiet) {
    const res = await sb.rpc('my_settings');
    if (res.error) { if (!quiet) toast('Could not load settings. Check the internet connection.'); return; }
    settings = res.data;
    renderConfig();
  }
  function cfgForPhone(s) {
    return {
      mode: s.mode, custom_days: s.custom_days, custom_start: hhmm(s.custom_start), custom_end: hhmm(s.custom_end),
      custom_all_day: s.custom_all_day, distance_m: s.distance_m, halt_min: s.halt_min, updated_at: s.updated_at
    };
  }
  function renderConfig() {
    if (!settings) return;
    const s = settings;
    document.querySelectorAll('#modes .opt').forEach(function (b) { b.classList.toggle('on', b.dataset.mode === s.mode); });
    $('modeHint').textContent = MODE_HINT[s.mode] || '';
    $('customBox').classList.toggle('hidden', s.mode !== 'custom');
    $('days').innerHTML = DAYS.map(function (d, i) {
      return '<button class="opt' + (s.custom_days.indexOf(i) >= 0 ? ' on' : '') + '" data-day="' + i + '">' + d + '</button>';
    }).join('');
    if (document.activeElement !== $('cStart')) $('cStart').value = hhmm(s.custom_start);
    if (document.activeElement !== $('cEnd')) $('cEnd').value = hhmm(s.custom_end);
    $('cStart').disabled = $('cEnd').disabled = s.custom_all_day;
    $('cAllDay').classList.toggle('on', s.custom_all_day);
    let hint = '';
    if (!s.custom_days.length) hint = 'No day is selected, so tracking is off in Custom mode.';
    else if (s.custom_all_day) hint = 'Tracking all day on the selected days.';
    else if (hhmm(s.custom_end) <= hhmm(s.custom_start)) hint = 'The end time is earlier than the start time, so tracking runs overnight and ends the next morning.';
    $('customHint').textContent = hint;
    $('dists').innerHTML = DISTANCES.map(function (o) {
      return '<button class="opt' + (o.v === s.distance_m ? ' on' : '') + '" data-dist="' + o.v + '">' + o.t + '</button>';
    }).join('');
    $('halts').innerHTML = HALTS.map(function (o) {
      return '<button class="opt' + (o.v === s.halt_min ? ' on' : '') + '" data-halt="' + o.v + '">' + o.t + '</button>';
    }).join('');
  }
  async function save(patch) {
    const before = settings;
    settings = Object.assign({}, settings, patch);
    renderConfig();
    const res = await sb.from('settings').update(patch).eq('user_id', user.id).select().single();
    if (res.error) {
      settings = before; renderConfig();
      toast('Not saved. Check the internet connection and try again.');
      return;
    }
    settings = res.data; renderConfig();
    if (bridge && bridge.configChanged) bridge.configChanged(JSON.stringify(cfgForPhone(settings)));
    toast('Applied');
    deviceStatus();
  }
  $('modes').addEventListener('click', function (e) {
    const m = e.target.dataset && e.target.dataset.mode;
    if (m && m !== settings.mode) save({ mode: m });
  });
  $('days').addEventListener('click', function (e) {
    const d = e.target.dataset && e.target.dataset.day;
    if (d == null) return;
    const i = Number(d);
    let list = settings.custom_days.slice();
    list = list.indexOf(i) >= 0 ? list.filter(function (x) { return x !== i; }) : list.concat([i]);
    list.sort();
    save({ custom_days: list });
  });
  $('cStart').addEventListener('change', function () {
    if (this.value && this.value !== hhmm(settings.custom_start)) save({ custom_start: this.value });
  });
  $('cEnd').addEventListener('change', function () {
    if (this.value && this.value !== hhmm(settings.custom_end)) save({ custom_end: this.value });
  });
  $('cAllDay').addEventListener('click', function () { save({ custom_all_day: !settings.custom_all_day }); });
  $('dists').addEventListener('click', function (e) {
    const v = e.target.dataset && e.target.dataset.dist;
    if (v && Number(v) !== settings.distance_m) save({ distance_m: Number(v) });
  });
  $('halts').addEventListener('click', function (e) {
    const v = e.target.dataset && e.target.dataset.halt;
    if (v && Number(v) !== settings.halt_min) save({ halt_min: Number(v) });
  });

  // ------------------------------------------------------------------ device (phone) status
  async function activeDevice() {
    const res = await sb.from('devices').select('id,name,active,registered_at,last_seen_at').eq('active', true);
    if (res.error) return null;
    return (res.data && res.data[0]) || null;
  }
  async function deviceStatus() {
    const el = $('devStatus');
    const dev = await activeDevice();
    if (!bridge) {
      el.innerHTML = dev
        ? 'Tracking phone: <b>' + esc(dev.name) + '</b> · last contact ' + esc(ago(dev.last_seen_at)) +
          '<br>This web page only shows and changes settings. Location is recorded by the phone only.'
        : '<span class="bad">No tracking phone is registered yet.</span> Install the Android app and sign in on the phone.';
      return;
    }
    let info = {};
    try { info = JSON.parse(bridge.getDeviceInfo()); } catch (e) { info = {}; }
    if (!info.registered) {
      if (info.rejected || deviceStatus.asked) {
        el.innerHTML = '<span class="bad">This phone is not recording' + (info.rejected ? ' (another phone was registered)' : '') +
          '.</span> <a id="takeOver">Make this phone the tracking device</a>';
        $('takeOver').onclick = function () { registerPhone(true); };
        return;
      }
      deviceStatus.asked = true;          // ask automatically only once per opening
      await registerPhone(false);
      return;
    }
    if (!dev || dev.id !== info.deviceId) {
      el.innerHTML = '<span class="bad">This phone is no longer the registered tracking device</span>' +
        (dev ? ' (now: ' + esc(dev.name) + ').' : '.') + ' <a id="takeOver">Make this phone the tracking device</a>';
      $('takeOver').onclick = function () { registerPhone(true); };
      return;
    }
    const warn = [];
    if (info.permLocation === false) warn.push('Location permission is missing');
    if (info.permBackground === false) warn.push('Location must be set to "Allow all the time"');
    if (info.permNotifications === false) warn.push('Notifications are switched off');
    if (info.batteryOptimised === true) warn.push('Battery optimisation is still on');
    el.innerHTML = 'This phone (<b>' + esc(dev.name) + '</b>) is the tracking device.<br>' +
      'Tracking now: <b>' + (info.trackingNow ? 'ON' : 'Paused') + '</b>' +
      (info.nextChange ? ' · ' + (info.trackingNow ? 'stops' : 'starts') + ' ' + esc(info.nextChange) : '') +
      ' · waiting to upload: ' + (info.queued || 0) + ' · last upload ' + esc(ago(info.lastUpload)) +
      (warn.length ? '<br><span class="bad">' + esc(warn.join('; ')) + '.</span> <a id="fixPerm">Fix now</a>' : '');
    if (warn.length) $('fixPerm').onclick = function () { bridge.fixPermissions(); };
  }
  async function registerPhone(replace) {
    let info = {};
    try { info = JSON.parse(bridge.getDeviceInfo()); } catch (e) { info = {}; }
    let res = await sb.rpc('register_device', { p_name: info.model || 'Android phone', p_replace: replace });
    if (res.error) { toast('Could not register this phone. Check the internet connection.'); return; }
    if (res.data.status === 'another_device') {
      const ok = await ask('Another phone ("' + res.data.name + '") is registered as your tracking device. ' +
        'Only one phone can record locations. Replace it with THIS phone? The old phone will stop recording.');
      if (!ok) { $('devStatus').innerHTML = '<span class="bad">This phone is not recording.</span> <a id="takeOver">Make this phone the tracking device</a>'; $('takeOver').onclick = function () { registerPhone(true); }; return; }
      res = await sb.rpc('register_device', { p_name: info.model || 'Android phone', p_replace: true });
      if (res.error) { toast('Could not register this phone.'); return; }
    }
    bridge.saveDevice(res.data.device_id, res.data.secret, CFG.supabaseUrl, CFG.supabaseKey);
    if (settings) bridge.configChanged(JSON.stringify(cfgForPhone(settings)));
    toast('This phone is now the tracking device');
    setTimeout(deviceStatus, 800);
  }

  // ------------------------------------------------------------------ report tab
  async function loadHolidays() {
    const res = await sb.from('holidays').select('day,name');
    if (res.error || !res.data) return;
    holidays = {};
    res.data.forEach(function (h) { holidays[h.day] = holidays[h.day] ? holidays[h.day] + ' / ' + h.name : h.name; });
  }
  async function loadReport(quiet) {
    const from = $('rFrom').value, to = $('rTo').value;
    if (!from || !to || from > to) { toast('Choose a valid From and To date.'); return; }
    const span = (new Date(to) - new Date(from)) / 86400000;
    if (span > 92) { toast('Please choose up to 3 months at a time.'); return; }
    searchMode = null; $('rBanner').classList.add('hidden');
    if (!quiet) $('rBody').innerHTML = '<div class="banner">Loading…</div>';
    try {
      reportRows = await fetchAll(function () {
        return sb.from('report_rows').select('*').gte('day', from).lte('day', to)
          .order('day', { ascending: true }).order('start_at', { ascending: true });
      });
    } catch (e) { $('rBody').innerHTML = '<div class="banner">Could not load the report. Check the internet connection.</div>'; return; }
    const days = []; for (let d = from; d <= to; d = addDays(d, 1)) days.push(d);
    renderReport(days, reportRows, 'No movement recorded for this date.');
  }
  async function runSearch() {
    const q = $('rQ').value.trim();
    if (!q) { loadReport(); return; }
    $('rBody').innerHTML = '<div class="banner">Searching…</div>';
    let rows;
    try { rows = await fetchAll(function () { return sb.rpc('search_visits', { q: q }); }); }
    catch (e) { $('rBody').innerHTML = '<div class="banner">Search failed. Check the internet connection.</div>'; return; }
    searchMode = q; reportRows = rows;
    const days = []; rows.forEach(function (r) { if (days.indexOf(r.day) < 0) days.push(r.day); });
    $('rBanner').innerHTML = rows.length + ' visit' + (rows.length === 1 ? '' : 's') + ' found for "<b>' + esc(q) +
      '</b>" on ' + days.length + ' date' + (days.length === 1 ? '' : 's') + '. <a id="clearSearch" style="color:#B85A2E;cursor:pointer;text-decoration:underline">Clear search</a>';
    $('rBanner').classList.remove('hidden');
    $('clearSearch').onclick = function () { $('rQ').value = ''; loadReport(); };
    renderReport(days, rows, '');
  }
  $('rShow').addEventListener('click', function () { $('rQ').value = ''; loadReport(); });
  $('rSearch').addEventListener('click', runSearch);
  $('rQ').addEventListener('keydown', function (e) { if (e.key === 'Enter') runSearch(); });

  function placeCell(name, code, lat, lon) {
    return esc(name) + '<small>' + (code ? esc(code) + ' · ' : '') + coordsLink(lat, lon) + '</small>';
  }
  function rowHtml(r, i) {
    const start = fmtTime(r.start_at, r.tz) + (r.continued ? ' (cont.)' : '');
    const end = fmtTime(r.end_at, r.tz) + (r.ongoing ? ' (now)' : '');
    const here = r.place_id ? placeCell(r.place_label || r.place_code, r.place_code, r.place_lat, r.place_lon)
      : (r.lat != null ? placeCell('Unnamed location', '', r.lat, r.lon) : '—');
    let loc = here, coord = '', dest = '';
    if (r.kind === 'halt' || r.kind === 'pending') coord = r.coordinator || '';
    if (r.kind === 'transit') {
      dest = r.to_place_id ? placeCell(r.to_label || r.to_code, r.to_code, r.to_place_lat, r.to_place_lon)
        : (r.ongoing ? 'Travelling…' : (r.to_lat != null ? placeCell('Not yet identified', '', r.to_lat, r.to_lon) : '—'));
    }
    if (r.kind === 'unavailable') loc = '—';
    if (r.kind === 'stop' && !r.place_id) loc = placeCell('Short stop', '', r.lat, r.lon);
    return '<tr class="r' + (i % 2) + ' k-' + r.kind + '"><td>' + esc(start) + '</td><td>' + esc(end) + '</td>' +
      '<td class="loc">' + loc + '</td><td>' + esc(coord) + '</td><td class="type">' + esc(TYPE_LABEL[r.kind] || r.kind) +
      (r.kind === 'halt' && r.bridged ? '<small>phone asleep at times</small>' : '') + '</td><td class="dest">' + dest + '</td><td>' + esc(fmtDuration(r.start_at, r.end_at)) + '</td></tr>';
  }
  function renderReport(days, rows, emptyText) {
    const byDay = {};
    rows.forEach(function (r) { (byDay[r.day] = byDay[r.day] || []).push(r); });
    const head = '<tr><th>Start Time</th><th>Destination Time</th><th>Location</th><th>Location Co-ordinator</th>' +
      '<th>Type</th><th>Transit Destination</th><th>Halt or Transport Time</th></tr>';
    if (!days.length) { $('rBody').innerHTML = '<div class="banner">Nothing found.</div>'; return; }
    $('rBody').innerHTML = days.map(function (d) {
      const list = byDay[d] || [];
      return '<div class="day"><div class="dayhead">' + esc(dayHeading(d)) + '</div>' +
        (list.length ? '<div class="scroll"><table><thead>' + head + '</thead><tbody>' + list.map(rowHtml).join('') +
          '</tbody></table></div>' : '<div class="empty">' + esc(emptyText) + '</div>') + '</div>';
    }).join('');
    queueNames(rows);
  }

  // ------------------------------------------------------------------ readable names (free OpenStreetMap service)
  const geoTried = {};
  const geoQueue = [];
  let geoBusy = false;
  function queueNames(rows) {
    rows.forEach(function (r) {
      if (r.place_id && !r.place_label) addGeo(r.place_id, r.place_lat, r.place_lon);
      if (r.to_place_id && !r.to_label) addGeo(r.to_place_id, r.to_place_lat, r.to_place_lon);
    });
    runGeo();
  }
  function addGeo(id, lat, lon) {
    if (geoTried[id] || lat == null) return;
    geoTried[id] = true; geoQueue.push({ id: id, lat: lat, lon: lon });
  }
  function nameFrom(j) {
    const a = j.address || {};
    const area = a.suburb || a.neighbourhood || a.quarter || a.city_district || a.village || a.town || a.city || a.state || '';
    let name = j.name || '';
    if (name && area && name !== area) name = name + ', ' + area;
    return name || area || a.road || String(j.display_name || '').split(',')[0] || null;
  }
  async function runGeo() {
    if (geoBusy) return; geoBusy = true;
    let changed = false;
    while (geoQueue.length) {
      const g = geoQueue.shift();
      try {
        const resp = await fetch('https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=18&addressdetails=1&accept-language=en&lat=' +
          g.lat + '&lon=' + g.lon);
        if (resp.ok) {
          const j = await resp.json();
          const label = nameFrom(j);
          if (label) {
            const up = await sb.from('places').update({ label: label.slice(0, 120), address: String(j.display_name || '').slice(0, 300) }).eq('id', g.id);
            if (!up.error) {
              changed = true;
              reportRows.forEach(function (r) { if (r.place_id === g.id) r.place_label = label; if (r.to_place_id === g.id) r.to_label = label; });
              visited.forEach(function (v) { if (v.id === g.id) v.label = label; });
            }
          }
        }
      } catch (e) { /* no internet or service busy: the identifier (LOC-0001) is shown instead */ }
      await new Promise(function (r) { setTimeout(r, 1100); });   // be polite: max 1 request per second
    }
    geoBusy = false;
    if (changed) {
      if (activeTab === 'report') { if (searchMode) runSearch(); else loadReport(true); }
      if (activeTab === 'coord') renderCoordinators();
    }
  }

  // ------------------------------------------------------------------ coordinator tab
  async function loadCoordinators() {
    const a = await sb.from('visited_places').select('*').order('last_visit', { ascending: false });
    const b = await sb.from('coordinators').select('id,name').order('name');
    if (a.error || b.error) { toast('Could not load co-ordinators. Check the internet connection.'); return; }
    visited = a.data || []; coordinators = b.data || [];
    renderCoordinators();
    visited.forEach(function (v) { if (!v.label) addGeo(v.id, v.lat, v.lon); });
    runGeo();
  }
  function placeName(v) { return (v.label || v.code) + (v.label ? ' (' + v.code + ')' : ''); }
  function renderCoordinators() {
    const sel = $('cPlace'); const keep = sel.value;
    sel.innerHTML = '<option value="">— choose a destination —</option>' + visited.map(function (v) {
      return '<option value="' + v.id + '">' + esc(placeName(v)) + '</option>';
    }).join('');
    sel.value = keep;
    $('cNames').innerHTML = coordinators.map(function (c) { return '<option value="' + esc(c.name) + '">'; }).join('');
    $('cTable').innerHTML = visited.length ? visited.map(function (v, i) {
      return '<tr class="r' + (i % 2) + '"><td class="loc">' + esc(v.label || v.code) + '<small>' + esc(v.code) + ' · ' +
        coordsLink(v.lat, v.lon) + '</small></td><td>' + esc(v.coordinator || '') + '</td><td>' + v.visits + '</td><td>' +
        '<span class="lnk" data-rename-place="' + v.id + '">Rename</span>' +
        '<span class="lnk" data-edit="' + v.id + '">Co-ordinator</span>' +
        (v.coordinator_id ? '<span class="lnk" data-remove="' + v.id + '">Remove</span>' : '') + '</td></tr>';
    }).join('') : '<tr><td colspan="4" class="empty">No destinations yet. They appear after the phone records a halt.</td></tr>';
    $('cPeople').innerHTML = coordinators.length ? coordinators.map(function (c, i) {
      const places = visited.filter(function (v) { return v.coordinator_id === c.id; }).map(function (v) { return v.label || v.code; });
      return '<tr class="r' + (i % 2) + '"><td class="loc">' + esc(c.name) + '</td><td class="dest">' +
        esc(places.join(', ') || '—') + '</td><td><span class="lnk" data-rename="' + c.id + '">Edit name</span>' +
        '<span class="lnk" data-delete="' + c.id + '">Delete</span></td></tr>';
    }).join('') : '<tr><td colspan="3" class="empty">No co-ordinators yet.</td></tr>';
  }
  $('cSave').addEventListener('click', async function () {
    const pid = Number($('cPlace').value); const name = $('cName').value.trim();
    if (!pid) { toast('Choose a destination.'); return; }
    if (!name) { toast('Type the co-ordinator name.'); return; }
    let c = coordinators.find(function (x) { return x.name.toLowerCase() === name.toLowerCase(); });
    if (!c) {
      const ins = await sb.from('coordinators').insert({ name: name }).select().single();
      if (ins.error) { toast('Not saved. Check the internet connection.'); return; }
      c = ins.data;
    }
    const up = await sb.from('places').update({ coordinator_id: c.id }).eq('id', pid);
    if (up.error) { toast('Not saved. Check the internet connection.'); return; }
    $('cName').value = ''; $('cPlace').value = '';
    toast('Saved'); loadCoordinators();
  });
  $('cTable').addEventListener('click', async function (e) {
    const d = e.target.dataset || {};
    if (d.renamePlace) {
      const v = visited.find(function (x) { return x.id === Number(d.renamePlace); });
      const name = await ask('New name for ' + (v ? v.code : 'this place') + ' (for example "Home, Darsait"):', true, v && v.label);
      if (!name) return;
      const up = await sb.from('places').update({ label: name.slice(0, 120) }).eq('id', Number(d.renamePlace));
      if (up.error) { toast('Not saved. Check the internet connection.'); return; }
      toast('Renamed. The new name shows on every visit.'); loadCoordinators();
      return;
    }
    if (d.edit) {
      const v = visited.find(function (x) { return x.id === Number(d.edit); });
      $('cPlace').value = d.edit; $('cName').value = (v && v.coordinator) || ''; $('cName').focus();
    }
    if (d.remove) {
      if (!(await ask('Remove the co-ordinator from this destination?'))) return;
      const up = await sb.from('places').update({ coordinator_id: null }).eq('id', Number(d.remove));
      if (up.error) toast('Not saved.'); else { toast('Removed'); loadCoordinators(); }
    }
  });
  $('cPeople').addEventListener('click', async function (e) {
    const d = e.target.dataset || {};
    if (d.rename) {
      const c = coordinators.find(function (x) { return x.id === Number(d.rename); });
      const v = await ask('New name for this co-ordinator:', true, c && c.name);
      if (!v) return;
      const up = await sb.from('coordinators').update({ name: v }).eq('id', Number(d.rename));
      if (up.error) toast('Not saved.'); else { toast('Saved'); loadCoordinators(); }
    }
    if (d.delete) {
      if (!(await ask('Delete this co-ordinator? Their destinations will have no co-ordinator.'))) return;
      const del = await sb.from('coordinators').delete().eq('id', Number(d.delete));
      if (del.error) toast('Not deleted.'); else { toast('Deleted'); loadCoordinators(); }
    }
  });

  start();
})();
