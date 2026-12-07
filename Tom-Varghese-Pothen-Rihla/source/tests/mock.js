// In-memory stand-in for supabase-js used only for browser tests.
(function () {
  const db = JSON.parse(JSON.stringify(window.FIXTURES));
  db.places = db.visited_places.map(function (v) { return { id: v.id, code: v.code, label: v.label, address: v.address, lat: v.lat, lon: v.lon, coordinator_id: v.coordinator_id }; });
  window.__calls = [];
  let nextId = 100;
  function view(name) {
    if (name === 'visited_places') {
      return db.visited_places.map(function (v) {
        const p = db.places.find(function (x) { return x.id === v.id; }) || {};
        const c = db.coordinators.find(function (x) { return x.id === p.coordinator_id; });
        return Object.assign({}, v, { label: p.label, coordinator_id: p.coordinator_id || null, coordinator: c ? c.name : null });
      });
    }
    if (name === 'report_rows') {
      return db.report_rows.map(function (r) {
        const p = db.places.find(function (x) { return x.id === r.place_id; });
        const tp = db.places.find(function (x) { return x.id === r.to_place_id; });
        const c = p && db.coordinators.find(function (x) { return x.id === p.coordinator_id; });
        return Object.assign({}, r, { place_label: p ? p.label : null, to_label: tp ? tp.label : null, coordinator: c ? c.name : null });
      });
    }
    return db[name] || [];
  }
  function Q(table, op, payload) {
    this.t = table; this.op = op; this.p = payload; this.f = []; this.o = []; this.r = null; this.one = false;
  }
  Q.prototype.select = function () { if (!this.op) this.op = 'select'; return this; };
  Q.prototype.eq = function (c, v) { this.f.push(function (r) { return r[c] === v; }); return this; };
  Q.prototype.gte = function (c, v) { this.f.push(function (r) { return r[c] >= v; }); return this; };
  Q.prototype.lte = function (c, v) { this.f.push(function (r) { return r[c] <= v; }); return this; };
  Q.prototype.order = function (c, o) { this.o.push([c, !o || o.ascending !== false]); return this; };
  Q.prototype.range = function (a, b) { this.r = [a, b]; return this; };
  Q.prototype.single = function () { this.one = true; return this; };
  Q.prototype.update = function (p) { this.op = 'update'; this.p = p; return this; };
  Q.prototype.insert = function (p) { this.op = 'insert'; this.p = p; return this; };
  Q.prototype.delete = function () { this.op = 'delete'; return this; };
  Q.prototype.run = function () {
    window.__calls.push([this.t, this.op, this.p]);
    const self = this;
    if (this.t === 'settings' && this.op === 'update') {
      Object.assign(db.settings, this.p, { updated_at: new Date().toISOString() });
      return { data: Object.assign({}, db.settings), error: null };
    }
    if (this.op === 'insert') {
      const row = Object.assign({ id: nextId++ }, this.p); db[this.t].push(row);
      return { data: row, error: null };
    }
    const table = this.t === 'places' ? db.places : db[this.t];
    if (this.op === 'update') {
      table.filter(function (r) { return self.f.every(function (f) { return f(r); }); })
        .forEach(function (r) { Object.assign(r, self.p); });
      return { data: null, error: null };
    }
    if (this.op === 'delete') {
      db[this.t] = table.filter(function (r) { return !self.f.every(function (f) { return f(r); }); });
      if (this.t === 'coordinators') db.places.forEach(function (p) { if (!db.coordinators.find(function (c) { return c.id === p.coordinator_id; })) p.coordinator_id = null; });
      return { data: null, error: null };
    }
    let rows = view(this.t).filter(function (r) { return self.f.every(function (f) { return f(r); }); });
    this.o.slice().reverse().forEach(function (o) {
      rows.sort(function (a, b) { return (a[o[0]] > b[o[0]] ? 1 : a[o[0]] < b[o[0]] ? -1 : 0) * (o[1] ? 1 : -1); });
    });
    if (this.r) rows = rows.slice(this.r[0], this.r[1] + 1);
    return { data: this.one ? rows[0] : rows, error: null };
  };
  Q.prototype.then = function (res, rej) { return Promise.resolve(this.run()).then(res, rej); };

  function RPC(name, args) { this.name = name; this.args = args; this.r = null; }
  RPC.prototype.range = function (a, b) { this.r = [a, b]; return this; };
  RPC.prototype.then = function (res, rej) {
    window.__calls.push(['rpc', this.name, this.args]);
    let out;
    if (this.name === 'my_settings') out = { data: Object.assign({}, db.settings), error: null };
    else if (this.name === 'register_device') out = window.__regAnswer
      ? window.__regAnswer(this.args) : { data: { status: 'ok', device_id: 'dev-new', secret: 'abc' }, error: null };
    else if (this.name === 'search_visits') {
      const q = this.args.q.toLowerCase();
      let rows = view('report_rows').filter(function (r) {
        return (r.kind === 'halt' || r.kind === 'pending') && r.place_id &&
          ((r.place_label || '').toLowerCase().indexOf(q) >= 0 || (r.place_code || '').toLowerCase().indexOf(q) >= 0 ||
           (r.coordinator || '').toLowerCase().indexOf(q) >= 0);
      });
      if (this.r) rows = rows.slice(this.r[0], this.r[1] + 1);
      out = { data: rows, error: null };
    }
    return Promise.resolve(out).then(res, rej);
  };

  const session = { user: { id: '11111111-1111-1111-1111-111111111111', email: 'me@finpro.om' } };
  let loggedIn = !!window.__startLoggedIn;
  window.supabase = {
    createClient: function () {
      return {
        auth: {
          getSession: function () { return Promise.resolve({ data: { session: loggedIn ? session : null } }); },
          signInWithPassword: function (c) {
            if (c.password === 'right') { loggedIn = true; return Promise.resolve({ data: session, error: null }); }
            return Promise.resolve({ data: null, error: { message: 'Invalid login credentials' } });
          },
          signOut: function () { loggedIn = false; return Promise.resolve({}); }
        },
        from: function (t) { return new Q(t); },
        rpc: function (n, a) { return new RPC(n, a); }
      };
    }
  };
  // fake OpenStreetMap answers
  const realFetch = window.fetch;
  window.fetch = function (url) {
    if (String(url).indexOf('nominatim') >= 0) {
      const lat = Number(/lat=([-0-9.]+)/.exec(url)[1]);
      const name = lat > 23.6 ? { name: '', address: { suburb: 'Al Qurum' }, display_name: 'Al Qurum, Muscat, Oman' }
        : lat > 23.585 ? { name: 'Al Khuwair Clinic', address: { suburb: 'Al Khuwair' }, display_name: 'Al Khuwair Clinic, Al Khuwair, Muscat, Oman' }
        : { name: '', address: { suburb: 'Ghala' }, display_name: 'Ghala, Bawshar, Muscat, Oman' };
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve(name); } });
    }
    return realFetch.apply(this, arguments);
  };
})();
