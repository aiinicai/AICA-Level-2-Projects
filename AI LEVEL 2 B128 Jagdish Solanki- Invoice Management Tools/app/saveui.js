/* Save options shared by every screen:
   - ask(): "You have unsaved changes. Save / Don't save / Cancel"
   - confirm2(): double confirmation for permanent actions (delete, clear all)
   - saveAs(): "Save as…" – you choose the folder and file name (falls back to Downloads)
   - Excel exports are protected against formula injection (a cell starting with = + - @ is kept as text). */
(function () {
  'use strict';
  const esc = v => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /** A small pop-up with up to three buttons. Resolves with the value of the button clicked. */
  function dialog(title, text, buttons) {
    return new Promise(resolve => {
      const wrap = document.createElement('div');
      wrap.className = 'sdlg';
      wrap.innerHTML = '<div class="sdlg-box" role="dialog" aria-modal="true"><h3>' + esc(title) + '</h3><div class="sdlg-text">' + esc(text).replace(/\n/g, '<br>') + '</div><div class="sdlg-btns">' +
        buttons.map((b, i) => '<button class="btn ' + (b.cls || '') + '" data-i="' + i + '">' + esc(b.label) + '</button>').join('') + '</div></div>';
      const done = v => { document.removeEventListener('keydown', key, true); wrap.remove(); resolve(v); };
      const cancelVal = (buttons.find(b => b.cancel) || buttons[buttons.length - 1]).value;
      const key = e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); done(cancelVal); } };
      wrap.addEventListener('click', e => { const b = e.target.closest('button[data-i]'); if (b) done(buttons[+b.dataset.i].value); });
      document.addEventListener('keydown', key, true);
      document.body.appendChild(wrap);
      const def = wrap.querySelector('.btn.primary') || wrap.querySelector('button'); if (def) def.focus();
    });
  }

  /** Unsaved changes: resolves 'save', 'discard' or 'cancel'. */
  function ask(what) {
    return dialog('You have unsaved changes', (what ? what + '\n\n' : '') + 'Do you want to save them?', [
      { label: 'Save', value: 'save', cls: 'primary' },
      { label: "Don't save", value: 'discard' },
      { label: 'Cancel', value: 'cancel', cancel: true }
    ]);
  }

  /** Double confirmation for anything permanent. Resolves true only if both are confirmed. */
  async function confirm2(first, second, okLabel) {
    const a = await dialog('Please confirm', first, [{ label: okLabel || 'Yes, continue', value: true, cls: 'danger' }, { label: 'Cancel', value: false, cancel: true, cls: 'primary' }]);
    if (!a) return false;
    return dialog('Are you sure? This is the second confirmation', second || 'This cannot be undone.', [{ label: okLabel || 'Yes, I am sure', value: true, cls: 'danger' }, { label: 'Cancel', value: false, cancel: true, cls: 'primary' }]);
  }
  /** Single confirmation in the same style. */
  function confirm1(text, okLabel, danger) {
    return dialog('Please confirm', text, [{ label: okLabel || 'OK', value: true, cls: danger ? 'danger' : 'primary' }, { label: 'Cancel', value: false, cancel: true }]);
  }

  const TYPES = {
    xlsx: { description: 'Excel workbook', accept: { 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'] } },
    xml: { description: 'Tally XML file', accept: { 'application/xml': ['.xml'] } },
    json: { description: 'JSON file', accept: { 'application/json': ['.json'] } },
    zip: { description: 'Encrypted backup', accept: { 'application/zip': ['.zip'] } },
    pdf: { description: 'PDF file', accept: { 'application/pdf': ['.pdf'] } }
  };
  function note(msg, bad) { const t = document.getElementById('toast'); if (!t) return; t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false; clearTimeout(note.t); note.t = setTimeout(() => { t.hidden = true; }, bad ? 6000 : 4000); }

  /** "Save as…": you choose the folder and the name. Returns the saved file name, or '' if cancelled.
      Must be called straight from a button click. */
  async function saveAs(blob, name) {
    const ext = (/\.([a-z0-9]+)$/i.exec(name) || [])[1] || '';
    if (window.showSaveFilePicker) {
      try {
        const h = await window.showSaveFilePicker({ suggestedName: name, types: TYPES[ext.toLowerCase()] ? [TYPES[ext.toLowerCase()]] : undefined });
        const w = await h.createWritable(); await w.write(blob); await w.close();
        note('Saved as "' + h.name + '" in the folder you chose.');
        return h.name;
      } catch (e) {
        if (e && e.name === 'AbortError') { note('Not saved (you cancelled).'); return ''; }
        console.error(e);   // e.g. the picker is not allowed here: fall back to Downloads
      }
    }
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
    note('Saved as "' + name + '" in your Downloads folder.');
    return name;
  }

  /** Formula-injection protection: text cells that start with = + - @ (or a tab / line break) are
      prefixed with an apostrophe so Excel shows them as text and never runs them as a formula. */
  const RISKY = /^[=+@\t\r]|^-[^0-9.\s]/;
  function protectWorkbook(wb) {
    for (const sn of wb.SheetNames || []) {
      const ws = wb.Sheets[sn]; if (!ws) continue;
      for (const ref in ws) {
        if (ref[0] === '!') continue;
        const c = ws[ref];
        if (c && c.t === 's' && typeof c.v === 'string' && RISKY.test(c.v) && !c.f) { c.v = "'" + c.v; delete c.w; delete c.h; }
      }
    }
    return wb;
  }

  // Every Excel file the tool makes goes through "Save as…" and the formula protection.
  function hookXlsx() {
    if (!window.XLSX || XLSX.__saveAsHooked) return;
    XLSX.writeFile = function (wb, name, opts) {
      protectWorkbook(wb);
      const data = XLSX.write(wb, Object.assign({ bookType: 'xlsx', type: 'array', compression: true }, opts || {}, { type: 'array' }));
      return saveAs(new Blob([data], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }), name);
    };
    XLSX.__saveAsHooked = true;
  }
  hookXlsx();

  window.SaveUI = { dialog, ask, confirm1, confirm2, saveAs, protectWorkbook };
})();
