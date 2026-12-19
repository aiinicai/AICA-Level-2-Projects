/* Login, recovery key, automatic lock, encrypted backup and the "Security" card.
   Nothing here uses the internet. */
(function () {
  'use strict';
  const S = window.Store, V = window.Vault, G = window.GST;
  const $ = s => document.querySelector(s);
  const esc = v => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const LOCK_MSG = 'imLockMsg';

  let toastT = null;
  function toast(msg, bad) {
    const t = $('#toast'); if (!t) return;
    t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false;
    clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, bad ? 7000 : 3500);
  }
  function showStep(name) { document.querySelectorAll('#gate [data-g]').forEach(s => { s.hidden = s.dataset.g !== name; }); const f = document.querySelector('#gate [data-g="' + name + '"] input'); if (f) setTimeout(() => f.focus(), 50); }
  function gmsg(text, good) { const m = $('#gMsg'); m.textContent = text || ''; m.className = 'msg ' + (good ? 'good' : 'warn'); m.hidden = !text; }
  const busy = (btn, on, label) => { if (!btn) return; if (on) { btn.dataset.label = btn.textContent; btn.textContent = label || 'Please wait…'; } else if (btn.dataset.label) btn.textContent = btn.dataset.label; btn.disabled = on; };
  const dmy = d => String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear();

  // ------------------------------------------------------------ recovery key printing
  function printKey(rk) {
    const d = new Date();
    $('#printArea').innerHTML = '<h1>SHAHSOL INVOICE MANAGEMENT WORKFLOW</h1><h2>Recovery key</h2>' +
      '<p class="rk-print">' + esc(rk) + '</p>' +
      '<p>Printed on ' + dmy(d) + '. Data folder: ' + esc(S.dataDir()) + '</p>' +
      '<p>If you forget the password of the Invoice Manager, open the tool, click <b>"Forgot your password? Use the recovery key"</b>, type this key and choose a new password.</p>' +
      '<p><b>Keep this page in a safe place, away from the computer.</b> Anyone who has this key and a copy of the data folder can open your clients\' data. Do not save it on this computer, in e-mail or in the cloud.</p>';
    window.print();
  }

  // ------------------------------------------------------------ start / login
  let done = null;
  let fails = 0;
  async function start() {
    $('#gate').hidden = false;
    document.body.classList.add('gated');
    if (!V.available()) { showStep('nocrypto'); return new Promise(() => { }); }
    const st = await S.status();
    if (!st.ok) { showStep(st.why === 'file' ? 'file' : 'helper'); return new Promise(() => { }); }
    const why = sessionStorage.getItem(LOCK_MSG);
    if (why) { gmsg(why, true); sessionStorage.removeItem(LOCK_MSG); }
    showStep(st.hasVault ? 'login' : 'setup');
    return new Promise(res => { done = res; });
  }

  async function afterUnlock(isFirst) {
    showStep('work');
    gmsg('');
    $('#gWorkTitle').textContent = isFirst ? 'Protecting your data…' : 'Opening…';
    const n = await S.encryptLeftovers((i, total) => {
      $('#gWorkTitle').textContent = 'Protecting your data…';
      $('#gBar').style.width = Math.round(i / total * 100) + '%';
      $('#gWorkText').textContent = 'Locking item ' + i + ' of ' + total + ' with your password.';
    });
    if (n) S.log('Data protected (encrypted): ' + n + ' item(s)');
    await S.ready();
    // Very early versions also kept an unprotected copy inside the browser. It was moved into the
    // data folder long ago (marked "migrated"), so the leftover browser copy is removed here.
    try {
      if (localStorage.getItem('sim.migratedToFolder.v1') === 'true') {
        ['sim.clients.v1', 'sim.settings.v1', 'sim.migratedToFolder.v1'].forEach(k => localStorage.removeItem(k));
        if (window.indexedDB) indexedDB.deleteDatabase('sim-db');
        S.log('Old unprotected copy inside the browser removed');
      }
    } catch (e) { console.error(e); }
    $('#gate').hidden = true;
    document.body.classList.remove('gated');
    startIdleLock();
    renderCard();
    done({ protectedNow: n });
  }

  async function checkFailedLogins() {
    const lines = await S.readLog();
    let n = 0, last = '';
    for (let i = lines.length - 1; i >= 0; i--) {
      if (/\tLogin OK|\tPassword reset with recovery key/.test(lines[i])) break;
      if (/\tLogin failed/.test(lines[i])) { n++; if (!last) { const d = lines[i].split('\t')[0]; last = d.slice(8, 10) + '-' + d.slice(5, 7) + '-' + d.slice(0, 4) + d.slice(10, 16); } }
    }
    return { n, last };
  }

  // Clean-up phase: the wait after wrong passwords is worked out from the security log, so reloading the page does not reset it.
  // 5 wrong = 30 seconds, 10 wrong = 1 minute, 15 = 2 minutes … up to 15 minutes.
  async function loginWait() {
    const lines = await S.readLog();
    let n = 0, last = null;
    for (let i = lines.length - 1; i >= 0; i--) {
      if (/\tLogin OK|\tPassword reset with recovery key/.test(lines[i])) break;
      if (/\tLogin failed/.test(lines[i])) { n++; if (!last) last = new Date(lines[i].split('\t')[0].replace(' ', 'T')); }
    }
    if (n < 5 || !last || isNaN(last)) return 0;
    const wait = Math.min(900, 30 * Math.pow(2, Math.floor(n / 5) - 1)) * 1000;
    return Math.max(0, last.getTime() + wait - Date.now());
  }
  $('#gLogin').addEventListener('click', async () => {
    const pw = $('#gPw').value, btn = $('#gLogin');
    if (!pw) return gmsg('Please type your password.');
    try {
      const w = await loginWait();
      if (w > 0) { gmsg('Too many wrong passwords. Please wait ' + Math.ceil(w / 1000) + ' seconds before trying again. If you forgot the password, use the recovery key.'); return; }
    } catch (e) { console.error(e); }
    busy(btn, true, 'Checking…');
    try {
      await V.unlock(pw);
      $('#gPw').value = '';
      const f = await checkFailedLogins();
      S.log('Login OK');
      if (pw.length < 12) setTimeout(() => toast('Your password is shorter than 12 characters. For better safety, please change it to a longer one (for example 3 words and a number) in ⚙ Settings > Security.', true), f.n >= 3 ? 9000 : 2000);
      if (f.n >= 3) setTimeout(() => toast('Warning: ' + f.n + ' wrong password attempts since your last login (latest ' + f.last + '). If this was not you, someone may have tried to open the tool. See ⚙ Settings > Security.', true), 1500);
      await afterUnlock(false);
    } catch (e) {
      busy(btn, false);
      if (V.isUnlocked()) { console.error(e); showStep('login'); gmsg('The tool could not open your data: ' + e.message); V.lock(); return; }
      fails++;
      S.log('Login failed (wrong password)');
      $('#gPw').value = '';
      const w = await loginWait().catch(() => 0);
      if (w > 0) gmsg('Too many wrong passwords. Please wait ' + Math.ceil(w / 1000) + ' seconds before trying again. If you forgot the password, use the recovery key.');
      else gmsg('The password is not correct. Please try again.');
    }
  });
  $('#gPw').addEventListener('keydown', e => { if (e.key === 'Enter') $('#gLogin').click(); });

  // first time: create the password
  let pendingRk = '';
  $('#gCreate').addEventListener('click', async () => {
    const a = $('#gNew1').value, b = $('#gNew2').value, btn = $('#gCreate');
    const err = V.checkPassword(a);
    if (err) return gmsg(err);
    if (a !== b) return gmsg('The two passwords are not the same. Please type them again.');
    busy(btn, true, 'Setting up…');
    try {
      const r = await V.create(a);
      await S.saveVault(r.vault);
      S.log('Password set up');
      $('#gNew1').value = ''; $('#gNew2').value = '';
      pendingRk = r.recoveryKey;
      $('#gRk').textContent = pendingRk;
      gmsg('');
      showStep('rk');
    } catch (e) { gmsg(e.message); }
    busy(btn, false);
  });
  $('#gNew2').addEventListener('keydown', e => { if (e.key === 'Enter') $('#gCreate').click(); });
  $('#gPrint').addEventListener('click', () => printKey(pendingRk));
  $('#gRkOk').addEventListener('change', e => { $('#gRkDone').disabled = !e.target.checked; });
  $('#gRkDone').addEventListener('click', async () => {
    pendingRk = ''; $('#gRk').textContent = '';
    try { await afterUnlock(true); } catch (e) { console.error(e); showStep('work'); $('#gWorkTitle').textContent = 'Problem'; $('#gWorkText').textContent = e.message; }
  });

  // forgot password
  $('#gForgotLink').addEventListener('click', e => { e.preventDefault(); gmsg(''); showStep('forgot'); });
  $('#gBackLogin').addEventListener('click', e => { e.preventDefault(); gmsg(''); showStep('login'); });
  $('#gRecover').addEventListener('click', async () => {
    const rk = $('#gRkIn').value, a = $('#gF1').value, b = $('#gF2').value, btn = $('#gRecover');
    if (a !== b) return gmsg('The two new passwords are not the same.');
    busy(btn, true, 'Checking…');
    try {
      const v = await V.recover(rk, a);
      await S.saveVault(v);
      const f = await checkFailedLogins();
      S.log('Password reset with recovery key');
      $('#gRkIn').value = $('#gF1').value = $('#gF2').value = '';
      await afterUnlock(false);
      toast('New password set. Your recovery key still works; you can make a new one under ⚙ Settings > Security.');
      if (f.n >= 3) setTimeout(() => toast('Warning: ' + f.n + ' wrong password attempts before this reset (latest ' + f.last + '). If this was not you, someone may have tried to open the tool.', true), 3800);
    } catch (e) { busy(btn, false); S.log('Recovery key failed'); gmsg(e.message); }
  });
  $('#gRetry').addEventListener('click', () => location.reload());

  // ------------------------------------------------------------ automatic lock
  let lastAct = Date.now(), idleT = null;
  function startIdleLock() {
    ['mousemove', 'mousedown', 'keydown', 'wheel', 'touchstart', 'scroll'].forEach(ev => window.addEventListener(ev, () => { lastAct = Date.now(); }, { passive: true, capture: true }));
    clearInterval(idleT);
    idleT = setInterval(() => {
      const mins = Number(S.Settings.get().lockMinutes) || 15;
      if (Date.now() - lastAct > mins * 60000) lockNow('auto', mins);
    }, 15000);
  }
  async function lockNow(how, mins) {
    clearInterval(idleT);
    const unsaved = typeof window.__imUnsaved === 'function' && window.__imUnsaved();
    let kept = false;
    try { if (typeof window.__imKeepDraft === 'function') kept = !!(await window.__imKeepDraft()); } catch (e) { console.error(e); }
    try { await Promise.race([S.flush(), new Promise(r => setTimeout(r, 4000))]); } catch (e) { }
    await S.log(how === 'auto' ? 'Locked automatically after ' + mins + ' minutes without use' : 'Locked by user');
    V.lock();
    sessionStorage.setItem(LOCK_MSG, (how === 'auto' ? 'The tool was locked after ' + mins + ' minutes without use.' : 'The tool is locked.') +
      (kept ? ' Your unsaved changes on the open invoice were kept as a draft: open that invoice again to recover them.' : '') +
      (unsaved && !kept ? ' Changes that were not saved could not be kept.' : '') + ' Enter your password to continue.');
    window.__imLeaving = true;
    location.reload();
  }
  $('#btnLock').addEventListener('click', () => lockNow('user'));

  // ------------------------------------------------------------ Security card (Settings page)
  async function renderCard() {
    if (!V.isUnlocked()) return;
    const s = S.Settings.get();
    $('#secDir').textContent = S.dataDir();
    $('#secLock').value = String(s.lockMinutes || 15);
    const v = V.data || {};
    $('#secInfo').innerHTML = 'Password set up on ' + (v.created ? dmy(new Date(v.created)) : '-') + (v.changed ? ', last changed on ' + dmy(new Date(v.changed)) : '') + '.' + (v.rkChanged ? ' Recovery key last renewed on ' + dmy(new Date(v.rkChanged)) + '.' : '');
    try {
      const od = await S.oldData();
      const box = $('#secOld');
      if (od.exists) {
        box.hidden = false;
        box.innerHTML = '<b>An old, unprotected copy of your data is still here:</b><br><span class="mono small">' + esc(od.path) + '</span><br>This folder is inside OneDrive, so it may be copied to the cloud. Your data has already been copied to the protected folder above and locked with your password. ' +
          '<div class="btn-row tight" style="margin-top:8px"><button class="btn small danger" id="secOldDel">Delete the old unprotected copy</button></div>';
      } else box.hidden = true;
    } catch (e) { console.error(e); }
  }
  document.addEventListener('click', async e => {
    const id = e.target && e.target.id;
    if (id === 'secOldDel') {
      if (!confirm('Delete the old, unprotected copy of your data inside the tool folder?\n\nYour protected data in ' + S.dataDir() + ' is NOT touched.')) return;
      if (!confirm('Please confirm again: delete the old unprotected copy permanently? This cannot be undone.')) return;
      try { await S.deleteOldData(); S.log('Old unprotected data copy deleted'); toast('The old unprotected copy was deleted.'); renderCard(); }
      catch (err) { toast('Could not delete it: ' + err.message, true); }
    }
  });
  $('#secLock').addEventListener('change', e => {
    S.Settings.set({ lockMinutes: Number(e.target.value) });
    S.log('Auto-lock time changed to ' + e.target.value + ' minutes');
    toast('The tool will lock after ' + e.target.value + ' minutes without use.');
  });
  $('#secChange').addEventListener('click', async () => {
    const o = $('#secOldPw').value, a = $('#secNew1').value, b = $('#secNew2').value, btn = $('#secChange');
    if (a !== b) return toast('The two new passwords are not the same.', true);
    busy(btn, true);
    try {
      const v = await V.changePassword(o, a);
      await S.saveVault(v);
      S.log('Password changed');
      $('#secOldPw').value = $('#secNew1').value = $('#secNew2').value = '';
      toast('Password changed. Use the new password from now on. Backups made earlier still open with the old password.');
      renderCard();
    } catch (e) { if (/current password/.test(e.message)) S.log('Password change failed (wrong current password)'); toast(e.message, true); }
    busy(btn, false);
  });
  $('#secNewRk').addEventListener('click', async () => {
    const pw = $('#secRkPw').value, btn = $('#secNewRk');
    if (!pw) return toast('Please type your password first.', true);
    if (!confirm('Make a new recovery key? The old recovery key will stop working.')) return;
    busy(btn, true);
    try {
      const r = await V.newRecoveryKey(pw);
      await S.saveVault(r.vault);
      S.log('New recovery key made');
      $('#secRkPw').value = '';
      $('#secRkOut').innerHTML = '<div class="msg good">Your new recovery key:<div class="rk">' + esc(r.recoveryKey) + '</div>Print it or write it down now and keep it in a safe place. It will not be shown again. <button class="btn small" id="secRkPrint">Print</button></div>';
      $('#secRkOut').dataset.rk = r.recoveryKey;
      renderCard();
    } catch (e) { toast(e.message, true); }
    busy(btn, false);
  });
  $('#secRkOut').addEventListener('click', e => { if (e.target.id === 'secRkPrint') printKey($('#secRkOut').dataset.rk); });
  $('#secLogShow').addEventListener('toggle', async e => {
    if (!e.target.open) return;
    const lines = (await S.readLog()).slice(-60).reverse();
    $('#secLog').innerHTML = lines.length ? '<table class="tbl small"><thead><tr><th>Date and time</th><th>Event</th></tr></thead><tbody>' +
      lines.map(l => { const [d, t] = l.split('\t'); const dd = d ? d.slice(8, 10) + '-' + d.slice(5, 7) + '-' + d.slice(0, 4) + d.slice(10) : ''; return '<tr' + (/failed/i.test(t) ? ' class="err"' : '') + '><td class="nw">' + esc(dd) + '</td><td>' + esc(t) + '</td></tr>'; }).join('') + '</tbody></table>' : '<p class="muted">No events yet.</p>';
  });

  // ------------------------------------------------------------ encrypted backup / restore
  $('#btnBackup').addEventListener('click', async () => {
    const btn = $('#btnBackup'); busy(btn, true, 'Preparing backup…');
    try {
      await S.flush();
      const blob = await S.backupBlob();
      const name = 'SHAHSOL Invoice Manager backup (encrypted) ' + dmy(new Date()) + '.zip';
      let where = 'your Downloads folder';
      if (window.showSaveFilePicker) {
        let h;
        try { h = await window.showSaveFilePicker({ suggestedName: name, types: [{ description: 'Encrypted backup', accept: { 'application/zip': ['.zip'] } }] }); }
        catch (err) { busy(btn, false); return; }        // cancelled
        const w = await h.createWritable(); await w.write(blob); await w.close();
        where = '"' + h.name + '"';
      } else {
        const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      }
      S.log('Encrypted backup saved (' + Math.round(blob.size / 1024) + ' KB)');
      toast('Encrypted backup saved as ' + where + '. It opens only with your current password or recovery key.');
    } catch (e) { toast('The backup could not be made: ' + e.message, true); }
    busy(btn, false);
  });
  $('#btnRestore').addEventListener('click', () => $('#fileRestore').click());
  $('#fileRestore').addEventListener('change', async e => {
    const file = e.target.files[0]; e.target.value = '';
    if (!file) return;
    if (!confirm('Restore the backup "' + file.name + '"?\n\nALL clients and invoices now in the tool will be replaced by the ones in the backup. Your current data is not deleted: it is kept aside in a separate folder next to the data folder.')) return;
    if (!confirm('Please confirm again: replace the current data with this backup?')) return;
    try {
      await S.flush();
      const r = await S.restore(file);
      S.log('Backup restored from "' + file.name.slice(0, 80) + '"; previous data kept in ' + r.aside);
      V.lock();
      sessionStorage.setItem(LOCK_MSG, 'The backup was restored. Your previous data was kept in ' + r.aside + '. Log in with the password that was in use when the backup was made.');
      location.reload();
    } catch (err) { toast('The backup could not be restored: ' + err.message, true); }
  });

  window.Security = { start, renderCard, lockNow, toast };
})();
