/* CompliDesk AI - local storage.
   Everything is kept in this browser's IndexedDB on this device. Nothing is uploaded.
   Backup/restore is a JSON file the user controls. */
(function (CD) {
  "use strict";
  const U = CD.U;
  const ST = (CD.STORE = {});
  const DB_NAME = "complidesk-ai", STORE = "kv", KEY = "db";

  ST.empty = () => ({
    version: 2,
    settings: { firmName: "", place: "Bengaluru", llmUrl: "http://localhost:1234/v1/chat/completions", llmModel: "local-model", useAi: false },
    companies: [], fyRecords: [], persons: [], positions: [], meetings: [], relaxations: [], docs: [], log: [],
  });

  ST.normalise = function (db) {
    const e = ST.empty();
    const out = Object.assign(e, db || {});
    out.settings = Object.assign(ST.empty().settings, (db && db.settings) || {});
    ["companies", "fyRecords", "persons", "positions", "meetings", "relaxations", "docs", "log"].forEach((k) => (out[k] = Array.isArray(out[k]) ? out[k] : []));
    return out;
  };

  function idb() {
    return new Promise((res, rej) => {
      if (!globalThis.indexedDB) return rej(new Error("IndexedDB not available"));
      const r = indexedDB.open(DB_NAME, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(STORE);
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
  }
  ST.load = async function () {
    try {
      const d = await idb();
      return await new Promise((res) => {
        const t = d.transaction(STORE, "readonly").objectStore(STORE).get(KEY);
        t.onsuccess = () => res(t.result ? ST.normalise(t.result) : null);
        t.onerror = () => res(null);
      });
    } catch (e) {
      try { const s = localStorage.getItem(DB_NAME); return s ? ST.normalise(JSON.parse(s)) : null; } catch (e2) { return null; }
    }
  };
  ST.save = async function (db) {
    try {
      const d = await idb();
      await new Promise((res, rej) => {
        const t = d.transaction(STORE, "readwrite");
        t.objectStore(STORE).put(JSON.parse(JSON.stringify(db)), KEY);
        t.oncomplete = res; t.onerror = () => rej(t.error);
      });
      return true;
    } catch (e) {
      try { localStorage.setItem(DB_NAME, JSON.stringify(db)); return true; } catch (e2) { return false; }
    }
  };

  /* append to the work log ("memory of previous works") */
  ST.logWork = function (db, entry) {
    db.log.unshift(Object.assign({ id: U.uid("L"), at: new Date().toISOString() }, entry));
    if (db.log.length > 500) db.log.length = 500;
  };

})((globalThis.CD = globalThis.CD || {}));
