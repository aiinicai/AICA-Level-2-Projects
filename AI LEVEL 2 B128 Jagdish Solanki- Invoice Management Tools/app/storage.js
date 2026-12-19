/* Storage.
   Everything is saved as files in the data folder (C:\InvoiceManagerData) by the helper
   program started with "Start Tool.bat". Every client, invoice and uploaded file is
   encrypted (locked) with your password before it is saved (see crypto.js).
   There is no other place where data is kept: the tool does not keep copies inside the
   browser, and nothing ever leaves this computer. */
(function () {
  'use strict';
  const V = window.Vault;
  let cache = { clients: [], settings: {} };
  let info = { dataDir: '', hasVault: false };
  const clientOf = {};            // invoice id -> client id

  function storeError(msg) { window.dispatchEvent(new CustomEvent('store-error', { detail: msg })); }

  async function api(method, path, body, type) {
    const opt = { method, headers: { 'X-Invoice-Manager': '1' }, cache: 'no-store' };
    if (body !== undefined) { opt.body = body; opt.headers['Content-Type'] = type || 'application/json'; }
    const r = await fetch('/api/' + path, opt);
    if (!r.ok) {
      let msg = 'The helper window answered ' + r.status;
      try { const j = await r.json(); if (j && j.error) msg = j.error; } catch (e) { }
      throw new Error(msg);
    }
    return r;
  }
  // Keep saves in order, and report failures clearly
  let chain = Promise.resolve();
  function queue(fn, what) {
    const p = chain.then(fn);
    chain = p.catch(e => {
      console.error(e);
      storeError('Could not save ' + what + '. Is the black helper window still open? (' + e.message + ')');
    });
    return p;
  }
  const mustBeOpen = () => { if (!V.isUnlocked()) throw new Error('The tool is locked. Please log in again.'); };

  async function readKv(name) {
    const v = await (await api('GET', 'kv/' + name)).json();
    if (V.isSealed(v)) return V.openJSON('kv', v);
    return v;                     // not protected yet (old data): it is locked by encryptLeftovers()
  }
  function putKv(name, val) {
    const snap = JSON.stringify(val);
    return queue(async () => { mustBeOpen(); await api('PUT', 'kv/' + name, await V.sealJSON('kv', name, snap)); }, name === 'clients' ? 'the client list' : name === 'tally' ? 'the Tally ledger list' : name === 'drafts' ? 'the unsaved-changes draft' : 'your settings');
  }

  function extOf(name, type) {
    const m = /\.([a-z0-9]+)$/i.exec(name || '');
    let e = m ? m[1].toLowerCase() : '';
    if (!/^(pdf|jpg|jpeg|png)$/.test(e)) e = /pdf/.test(type) ? 'pdf' : /png/.test(type) ? 'png' : /jpe?g/.test(type) ? 'jpg' : 'bin';
    return e;
  }
  const TYPE_OF = { pdf: 'application/pdf', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png' };
  const clone = o => JSON.parse(JSON.stringify(o));

  // ---------- public API ----------
  const Clients = {
    all() { return clone(cache.clients); },
    saveAll(list) { cache.clients = clone(list); putKv('clients', cache.clients); return true; },
    get(id) { return this.all().find(c => c.id === id) || null; },
    upsert(c) {
      const list = this.all();
      const i = list.findIndex(x => x.id === c.id);
      if (i >= 0) list[i] = c; else list.push(c);
      return this.saveAll(list);
    },
    remove(id) { this.saveAll(this.all().filter(c => c.id !== id)); }
  };

  const Settings = {
    get() { return Object.assign({ firmName: '', activeClientId: '', reviewerName: '', lockMinutes: 15 }, clone(cache.settings || {})); },
    set(patch) {
      const s = Object.assign(this.get(), patch);
      cache.settings = s; putKv('settings', s);
      return s;
    }
  };

  // Unsaved changes of the review screen, kept (encrypted) every 2 minutes and when the tool locks,
  // only to recover them after a crash, power cut or automatic lock. Never replaces saved data by itself.
  const Drafts = {
    all() { return clone(cache.drafts || {}); },
    get(id) { return cache.drafts && cache.drafts[id] ? clone(cache.drafts[id]) : null; },
    put(id, rec) { cache.drafts = Object.assign({}, cache.drafts || {}, { [id]: rec }); return putKv('drafts', cache.drafts); },
    remove(id) {
      if (!cache.drafts || !cache.drafts[id]) return Promise.resolve();
      const d = Object.assign({}, cache.drafts); delete d[id]; cache.drafts = d;
      return putKv('drafts', d);
    }
  };

  // Ledger, group and voucher-type lists imported from each client's Tally company (encrypted like everything else)
  const Tally = {
    get(clientId) { return cache.tally && cache.tally[clientId] ? clone(cache.tally[clientId]) : null; },
    put(clientId, rec) { cache.tally = Object.assign({}, cache.tally || {}, { [clientId]: rec }); return putKv('tally', cache.tally); },
    remove(clientId) {
      if (!cache.tally || !cache.tally[clientId]) return Promise.resolve();
      const d = Object.assign({}, cache.tally); delete d[clientId]; cache.tally = d;
      return putKv('tally', d);
    }
  };
  /** Send an XML request to TallyPrime on this computer, through the helper. Returns Tally's XML answer as text. */
  async function tallyRequest(xml, port) {
    mustBeOpen();
    return (await api('POST', 'tally' + (port ? '?port=' + encodeURIComponent(port) : ''), xml, 'text/xml; charset=utf-8')).text();
  }

  const Invoices = {
    put(inv) {
      clientOf[inv.id] = inv.clientId;
      const body = JSON.stringify(inv);
      return queue(async () => { mustBeOpen(); await api('PUT', 'invoice/' + inv.clientId + '/' + inv.id, await V.sealJSON('inv', inv.id, body)); }, 'invoice "' + (inv.fileName || inv.id) + '"');
    },
    async byClient(clientId) {
      await chain; mustBeOpen();
      const raw = await (await api('GET', 'invoices/' + clientId)).json();
      const list = [];
      for (const r of raw) {
        try { list.push(V.isSealed(r) ? await V.openJSON('inv', r) : r); }
        catch (e) { console.error(e); storeError('One invoice record could not be opened (it may be damaged or locked with another password).'); }
      }
      list.forEach(i => { clientOf[i.id] = i.clientId; });
      return list;
    },
    remove(id, clientId) {
      const cid = clientId || clientOf[id];
      return queue(() => api('DELETE', 'invoice/' + cid + '/' + id), 'the removal of an invoice');
    },
    async clearClient(clientId) {
      const list = await this.byClient(clientId);
      for (const inv of list) await this.remove(inv.id, clientId);
    }
  };

  const Files = {
    put(id, name, type, blob) {
      const t = type || TYPE_OF[extOf(name, type)] || '';
      return queue(async () => {
        mustBeOpen();
        const sealed = await V.sealFile(id, t, await blob.arrayBuffer());
        await api('PUT', 'file/' + id + '?ext=enc', sealed, 'application/octet-stream');
      }, 'the file "' + name + '"');
    },
    async get(id) {
      await chain; mustBeOpen();
      const r = await fetch('/api/file/' + id, { cache: 'no-store' });
      if (!r.ok) return null;
      const u8 = new Uint8Array(await r.arrayBuffer());
      if (V.isSealedFile(u8)) {
        const f = await V.openFile(id, u8);
        return { id, name: '', type: f.type, blob: new Blob([f.bytes], { type: f.type }) };
      }
      const type = r.headers.get('Content-Type') || '';
      return { id, name: '', type, blob: new Blob([u8], { type }) };
    }
  };

  /** Lock (encrypt) anything that is still stored without protection. Returns how many were done. */
  async function encryptLeftovers(onStep) {
    mustBeOpen();
    const scan = await (await api('GET', 'scan')).json();
    const kv = [].concat(scan.kv || []), invs = [].concat(scan.invoices || []), fls = [].concat(scan.files || []);
    const total = kv.length + invs.length + fls.length;
    let n = 0;
    const step = what => { n++; if (onStep) onStep(n, total, what); };
    for (const name of kv) {
      const v = await (await api('GET', 'kv/' + name)).json();
      if (!V.isSealed(v)) await api('PUT', 'kv/' + name, await V.sealJSON('kv', name, v));
      step('settings');
    }
    for (const x of invs) {
      const v = await (await api('GET', 'invoice/' + x.cid + '/' + x.id)).json();
      if (v && !V.isSealed(v)) await api('PUT', 'invoice/' + x.cid + '/' + x.id, await V.sealJSON('inv', x.id, v));
      step('invoice');
    }
    for (const x of fls) {
      const r = await fetch('/api/file/' + x.id, { cache: 'no-store' });
      if (r.ok) {
        const u8 = new Uint8Array(await r.arrayBuffer());
        if (!V.isSealedFile(u8)) {
          const sealed = await V.sealFile(x.id, TYPE_OF[(x.ext || '').toLowerCase()] || r.headers.get('Content-Type') || '', u8);
          await api('PUT', 'file/' + x.id + '?ext=enc', sealed, 'application/octet-stream');
        }
      }
      step('file');
    }
    const after = await (await api('GET', 'scan')).json();
    if (after.total) throw new Error(after.total + ' item(s) could not be protected. Please close the tool and try again.');
    return total;
  }

  /** Is the helper running, and has a password been set up? (no data is read here) */
  async function status() {
    if (location.protocol !== 'http:') return { ok: false, why: 'file' };
    try {
      const ping = await (await api('GET', 'ping')).json();
      info = { dataDir: ping.dataDir, hasVault: !!ping.hasVault };
      let vault = null;
      if (ping.hasVault) { vault = await (await api('GET', 'kv/vault')).json(); V.load(vault); }
      return { ok: true, dataDir: ping.dataDir, hasVault: !!ping.hasVault };
    } catch (e) { console.error(e); return { ok: false, why: 'helper', error: e.message }; }
  }
  async function saveVault(v) { await api('PUT', 'kv/vault', JSON.stringify(v)); info.hasVault = true; }

  /** Load clients and settings after the password was given. */
  async function ready() {
    mustBeOpen();
    const [cl, st, dr, tl] = await Promise.all([readKv('clients'), readKv('settings'), readKv('drafts').catch(() => null), readKv('tally').catch(() => null)]);
    cache.tally = tl && typeof tl === 'object' && !Array.isArray(tl) ? tl : {};
    cache.clients = Array.isArray(cl) ? cl : [];
    cache.settings = st && typeof st === 'object' ? st : {};
    cache.drafts = dr && typeof dr === 'object' && !Array.isArray(dr) ? dr : {};
    return { mode: 'folder', dataDir: info.dataDir };
  }

  // ---- security log (who did what, when: no client data)
  function log(event) { return api('POST', 'log', event, 'text/plain').catch(e => console.error(e)); }
  async function readLog() { try { return await (await api('GET', 'log')).json(); } catch (e) { return []; } }

  // ---- backup / restore / old copy
  async function backupBlob() { return (await api('GET', 'backup')).blob(); }
  async function restore(file) { return (await api('POST', 'restore', file, 'application/zip')).json(); }
  async function oldData() { return (await api('GET', 'olddata')).json(); }
  async function deleteOldData() { return (await api('DELETE', 'olddata')).json(); }

  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 8); }

  window.Store = {
    Clients, Settings, Invoices, Files, Drafts, Tally, tallyRequest, uid, ready, status, saveVault, encryptLeftovers, log, readLog,
    backupBlob, restore, oldData, deleteOldData, flush: () => chain, mode: () => 'folder', dataDir: () => info.dataDir
  };
})();
