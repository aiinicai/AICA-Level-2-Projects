/* Protecting the data with a password (encryption).
   Uses only the encryption built into Chrome / Edge (Web Crypto: AES-256-GCM, PBKDF2-SHA-256).
   Nothing is downloaded and nothing leaves this computer.

   How it works, in plain words:
   - A random "data key" locks every client, invoice and uploaded file.
   - The data key itself is stored locked twice in vault.json: once with your password and
     once with your printed recovery key. Without one of the two, the data cannot be read.
   - The password and the data key are never written to disk; they live only in this tab
     while the tool is unlocked. */
(function () {
  'use strict';
  const C = window.crypto && window.crypto.subtle;
  const te = new TextEncoder(), td = new TextDecoder();
  const ITER = 600000;
  const FILE_MAGIC = [73, 77, 69, 70, 1];   // "IMEF" + version 1

  let dataKey = null;          // CryptoKey, only in memory
  let vault = null;

  const rnd = n => window.crypto.getRandomValues(new Uint8Array(n));
  function b64(bytes) {
    bytes = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    let s = ''; const CH = 0x8000;
    for (let i = 0; i < bytes.length; i += CH) s += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
    return btoa(s);
  }
  function unb64(s) { const b = atob(s); const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; }

  // Recovery key: 20 random bytes shown as 32 letters/digits in groups of 4 (no 0/O/1/I confusion)
  const B32 = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  function makeRecoveryKey() {
    const b = rnd(20); let bits = '', out = '';
    b.forEach(x => { bits += x.toString(2).padStart(8, '0'); });
    for (let i = 0; i + 5 <= bits.length; i += 5) out += B32[parseInt(bits.slice(i, i + 5), 2)];
    return out.match(/.{4}/g).join('-');
  }
  const normRk = s => String(s || '').toUpperCase().replace(/[^A-HJ-NP-Z2-9]/g, '');

  async function kek(secret, salt, iter) {
    const base = await C.importKey('raw', te.encode(secret), 'PBKDF2', false, ['deriveKey']);
    return C.deriveKey({ name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  async function wrap(secret, raw) {
    const salt = rnd(16), iv = rnd(12);
    const k = await kek(secret, salt, ITER);
    const ct = await C.encrypt({ name: 'AES-GCM', iv }, k, raw);
    return { salt: b64(salt), iv: b64(iv), ct: b64(ct), iter: ITER };
  }
  async function unwrap(secret, w) {
    const k = await kek(secret, unb64(w.salt), w.iter || ITER);
    return new Uint8Array(await C.decrypt({ name: 'AES-GCM', iv: unb64(w.iv) }, k, unb64(w.ct)));
  }
  const useKey = raw => C.importKey('raw', raw, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt']);

  function checkPassword(pw) {
    if (!pw || pw.length < 12) return 'The password must have at least 12 characters (for example 3 words and a number: "Ganesh-Office-Desk-2026").';
    if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return 'Use letters and at least one number in the password.';
    return '';
  }

  const Vault = {
    available: () => !!C,
    isUnlocked: () => !!dataKey,
    load(v) { vault = v && v.pw ? v : null; return !!vault; },
    get data() { return vault; },
    checkPassword,
    /** First time: make the data key, lock it with the password and a new recovery key. */
    async create(pw) {
      const err = checkPassword(pw); if (err) throw new Error(err);
      const raw = rnd(32), rk = makeRecoveryKey();
      vault = { v: 1, cipher: 'AES-256-GCM', kdf: 'PBKDF2-SHA-256', created: new Date().toISOString(), pw: await wrap(pw, raw), rk: await wrap(normRk(rk), raw) };
      dataKey = await useKey(raw); raw.fill(0);
      return { vault, recoveryKey: rk };
    },
    async unlock(pw) {
      if (!vault) throw new Error('No password has been set up yet.');
      let raw;
      try { raw = await unwrap(pw, vault.pw); } catch (e) { throw new Error('The password is not correct.'); }
      dataKey = await useKey(raw); raw.fill(0);
    },
    /** Forgot password: open with the recovery key and choose a new password. */
    async recover(rk, newPw) {
      const err = checkPassword(newPw); if (err) throw new Error(err);
      let raw;
      try { raw = await unwrap(normRk(rk), vault.rk); } catch (e) { throw new Error('The recovery key is not correct.'); }
      vault = Object.assign({}, vault, { pw: await wrap(newPw, raw), changed: new Date().toISOString() });
      dataKey = await useKey(raw); raw.fill(0);
      return vault;
    },
    async changePassword(oldPw, newPw) {
      const err = checkPassword(newPw); if (err) throw new Error(err);
      let raw;
      try { raw = await unwrap(oldPw, vault.pw); } catch (e) { throw new Error('The current password is not correct.'); }
      vault = Object.assign({}, vault, { pw: await wrap(newPw, raw), changed: new Date().toISOString() });
      raw.fill(0);
      return vault;
    },
    /** A new recovery key; the old one stops working. */
    async newRecoveryKey(pw) {
      let raw;
      try { raw = await unwrap(pw, vault.pw); } catch (e) { throw new Error('The password is not correct.'); }
      const rk = makeRecoveryKey();
      vault = Object.assign({}, vault, { rk: await wrap(normRk(rk), raw), rkChanged: new Date().toISOString() });
      raw.fill(0);
      return { vault, recoveryKey: rk };
    },
    lock() { dataKey = null; },

    // ---- records (JSON). "where" ties the record to its place, so locked records cannot be swapped.
    async sealJSON(where, id, obj) {
      const iv = rnd(12);
      const ct = await C.encrypt({ name: 'AES-GCM', iv, additionalData: te.encode(where + ':' + id) }, dataKey, te.encode(typeof obj === 'string' ? obj : JSON.stringify(obj)));
      return '{"enc":"v1","id":' + JSON.stringify(id) + ',"iv":"' + b64(iv) + '","ct":"' + b64(ct) + '"}';
    },
    isSealed: o => !!(o && typeof o === 'object' && o.enc === 'v1' && o.ct),
    async openJSON(where, env) {
      const pt = await C.decrypt({ name: 'AES-GCM', iv: unb64(env.iv), additionalData: te.encode(where + ':' + env.id) }, dataKey, unb64(env.ct));
      return JSON.parse(td.decode(pt));
    },
    // ---- uploaded files (PDF / photo): bytes = magic + iv + locked( type length + type + file )
    async sealFile(id, type, bytes) {
      const tb = te.encode(type || '');
      const pt = new Uint8Array(1 + tb.length + bytes.byteLength);
      pt[0] = tb.length; pt.set(tb, 1); pt.set(new Uint8Array(bytes), 1 + tb.length);
      const iv = rnd(12);
      const ct = new Uint8Array(await C.encrypt({ name: 'AES-GCM', iv, additionalData: te.encode('file:' + id) }, dataKey, pt));
      const out = new Uint8Array(FILE_MAGIC.length + 12 + ct.length);
      out.set(FILE_MAGIC, 0); out.set(iv, FILE_MAGIC.length); out.set(ct, FILE_MAGIC.length + 12);
      return out;
    },
    isSealedFile: u8 => u8.length > 17 && FILE_MAGIC.every((x, i) => u8[i] === x),
    async openFile(id, u8) {
      const iv = u8.subarray(FILE_MAGIC.length, FILE_MAGIC.length + 12), ct = u8.subarray(FILE_MAGIC.length + 12);
      const pt = new Uint8Array(await C.decrypt({ name: 'AES-GCM', iv, additionalData: te.encode('file:' + id) }, dataKey, ct));
      const n = pt[0];
      return { type: td.decode(pt.subarray(1, 1 + n)), bytes: pt.subarray(1 + n) };
    }
  };
  window.Vault = Vault;
})();
