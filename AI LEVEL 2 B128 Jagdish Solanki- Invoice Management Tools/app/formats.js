/* Format learning: remembers where each value sits on one supplier's invoices.
   A template belongs to one client profile and one supplier GSTIN. It is learned from
   invoices the user has corrected or checked, and is used first on the next invoice
   from the same supplier. Everything stays on this computer. */
(function () {
  'use strict';
  const G = window.GST, X = window.Extract, T = window.Extract._fmt;

  const norm = s => String(s || '').toLowerCase().replace(/[^a-z0-9#%]+/g, ' ').trim();
  const escRe = s => String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const r4 = n => Math.round(n * 10000) / 10000;

  // ---------------------------------------------------------------- layout helpers
  /** All lines of a read file with positions: letterhead (OCR) first, then the page text. */
  function lay(read) {
    const out = [];
    (read.headerLayout || []).forEach(m => out.push({ p: m.p || 1, y: m.y, segs: m.segs || [], hdr: true }));
    (read.layout || []).forEach(m => out.push({ p: m.p || 1, y: m.y, segs: m.segs || [] }));
    return out;
  }
  const xc = s => (s.x0 + s.x1) / 2;

  // ---------------------------------------------------------------- value tests
  const DATE_TOK = /([0-3]?\d[-\/. ](?:[01]?\d|[A-Za-z]{3,9})[-\/. ,']*\d{2,4}|\d{4}-\d{2}-\d{2})/g;
  const NUM_TOK = /\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+\.\d{1,2}|\d+/g;
  function dateFormat(tok) {
    const m = /^(\d{1,2})([-\/. ])(\d{1,2}|[A-Za-z]{3,9})[-\/. ,']*(\d{2,4})$/.exec(tok.trim());
    if (!m) return /^\d{4}-\d{2}-\d{2}$/.test(tok) ? 'YYYY-MM-DD' : '';
    return (m[1].length === 2 ? 'DD' : 'D') + m[2] + (/\d/.test(m[3]) ? 'MM' : (m[3].length === 3 ? 'Mon' : 'Month')) + m[2] + (m[4].length === 4 ? 'YYYY' : 'YY');
  }
  function numFormat(tok) {
    if (/\d{1,2},\d{2},\d{3}/.test(tok)) return 'Indian commas (1,23,456.00)';
    if (/\d,\d{3}/.test(tok)) return 'Commas (123,456.00)';
    return 'No commas (123456.00)';
  }
  const invPattern = v => String(v).toUpperCase().replace(/\d/g, '#');
  const patternRe = p => new RegExp('^' + escRe(p).replace(/#+/g, '\\d+') + '$', 'i');

  /** Extractors: given some text, return the value (or null). */
  const EXTRACT = {
    invoiceNo: (txt, fld) => {
      const toks = String(txt).split(/\s+/).map(x => x.replace(/^[:#.\-]+|[.,;:]+$/g, '')).filter(x => /\d/.test(x) && /^[A-Z0-9][A-Z0-9\/\-_.]{0,29}$/i.test(x));
      if (fld && fld.pattern) { const re = patternRe(fld.pattern); const hit = toks.find(x => re.test(x)); if (hit) return hit; }
      return toks[0] || null;
    },
    invoiceDate: txt => { DATE_TOK.lastIndex = 0; let m; while ((m = DATE_TOK.exec(String(txt)))) { const d = G.parseDate(m[1]); if (d) return d; } return null; },
    amount: txt => { const ms = String(txt).replace(/₹|Rs\.?|INR/gi, ' ').match(NUM_TOK); if (!ms) return null; const v = G.num(ms[ms.length - 1]); return v === null ? null : v; }
  };
  EXTRACT.taxable = EXTRACT.amount; EXTRACT.total = EXTRACT.amount;

  /** Where does this exact value appear? Returns {li, si, tok}. */
  function locate(L, field, value) {
    // page text first, the letterhead (read by OCR) last
    // amounts: search from the bottom, so the totals line wins over an item line with the same amount
    const order = L.map((l, i) => i).sort((a, b) => (L[a].hdr ? 1 : 0) - (L[b].hdr ? 1 : 0) || (field === 'taxable' || field === 'total' ? b - a : a - b));
    for (const li of order) {
      for (let si = 0; si < L[li].segs.length; si++) {
        const t = L[li].segs[si].t;
        if (field === 'invoiceNo') {
          const tok = t.split(/\s+/).map(x => x.replace(/^[:#.\-]+|[.,;:]+$/g, '')).find(x => x.toUpperCase() === String(value).toUpperCase());
          if (tok) return { li, si, tok };
        } else if (field === 'invoiceDate') {
          DATE_TOK.lastIndex = 0; let m;
          while ((m = DATE_TOK.exec(t))) if (G.parseDate(m[1]) === value) return { li, si, tok: m[1] };
        } else {
          const ms = t.match(NUM_TOK) || [];
          const tok = ms.find(x => { const v = G.num(x); return v !== null && Math.abs(v - value) < 0.01; });
          if (tok && (ms.length < 4 || field !== 'taxable')) return { li, si, tok };
        }
      }
    }
    return null;
  }
  const cleanLabel = s => {
    s = String(s || '').replace(/[|\[\]{}]+/g, ' ');
    // keep only the words after the last value (a token with a digit), e.g. "No: 103-ABC-11 Invoice Date:" -> "Invoice Date"
    const parts = s.split(/\s+/); let k = parts.length; while (k > 0 && !/\d/.test(parts[k - 1])) k--;
    s = parts.slice(k).join(' ').replace(/[:\-.=\s]+$/g, '').replace(/^[:\-.#\s]+/, '').trim().slice(-40).trim();
    return /[A-Za-z]{2}/.test(s) ? s : '';
  };
  /** The words printed just before a value: same box, the box to its left, or the box above. */
  function labelFor(L, hit) {
    const line = L[hit.li], seg = line.segs[hit.si];
    const before = cleanLabel(seg.t.slice(0, seg.t.indexOf(hit.tok)));
    if (before) return before;
    if (hit.si > 0) { const prev = cleanLabel(line.segs[hit.si - 1].t); if (prev && prev.length <= 40) return prev; }
    for (let k = 1; k <= 2 && hit.li - k >= 0; k++) {
      const up = L[hit.li - k];
      if (up.p !== line.p) break;
      const s = up.segs.find(u => u.x0 < seg.x1 && u.x1 > seg.x0);
      if (s && cleanLabel(s.t)) return cleanLabel(s.t);
    }
    return '';
  }

  /** Find a value using the learned label, then the learned position. Returns {value, how}. */
  function findField(L, field, fld) {
    const ex = EXTRACT[field];
    if (fld.label) {
      const nl = norm(fld.label);
      for (let li = 0; li < L.length; li++) {
        const segs = L[li].segs;
        for (let si = 0; si < segs.length; si++) {
          const ns = norm(segs[si].t);
          const at = ns.indexOf(nl);
          if (at < 0) continue;
          // text after the label in the same box
          const raw = segs[si].t;
          const m = new RegExp(nl.split(' ').map(escRe).join('[^A-Za-z0-9#%]*'), 'i').exec(raw);
          const rest = m ? raw.slice(m.index + m[0].length) : '';
          let v = rest ? ex(rest, fld) : null;
          if (v === null && segs[si + 1]) v = ex(segs[si + 1].t, fld);
          if (v === null && L[li + 1] && L[li + 1].p === L[li].p) {
            const below = L[li + 1].segs.find(u => u.x0 < segs[si].x1 + 0.02 && u.x1 > segs[si].x0 - 0.02);
            if (below) v = ex(below.t, fld);
          }
          if (v !== null && v !== '') return { value: v, how: 'label "' + fld.label + '"' };
        }
      }
    }
    if (fld.y !== undefined) {
      let best = null, bd = 1e9;
      for (const ln of L) {
        if (ln.p !== (fld.p || 1) || Math.abs(ln.y - fld.y) > 0.03) continue;
        for (const s of ln.segs) {
          const d = Math.abs(ln.y - fld.y) * 3 + Math.abs(xc(s) - fld.x);
          if (Math.abs(xc(s) - fld.x) > 0.15 || d >= bd) continue;
          const v = ex(s.t, fld);
          if (v !== null && v !== '') { best = v; bd = d; }
        }
      }
      if (best !== null) return { value: best, how: 'position on the page' };
    }
    return null;
  }

  // ---------------------------------------------------------------- recipient name & place of supply
  function learnRecipientName(L, name) {
    const n = norm(name); if (!n) return null;
    for (let li = 0; li < L.length; li++) {
      const si = L[li].segs.findIndex(s => norm(s.t) === n || (norm(s.t).includes(n) && n.length > 6));
      if (si < 0) continue;
      const seg = L[li].segs[si];
      for (let k = 0; k <= 4 && li - k >= 0; k++) {
        const up = L[li - k];
        const hs = up.segs.find(s => T.isBuyerHeading(s.t) && (k > 0 || s !== seg) && (k === 0 || (s.x0 < seg.x1 + 0.05 && s.x1 > seg.x0 - 0.05)));
        if (hs) return { heading: cleanLabel(hs.t) || hs.t.trim(), below: k, x: r4(xc(seg)) };
      }
      return { p: L[li].p, y: r4(L[li].y), x: r4(xc(seg)) };
    }
    return null;
  }
  function findRecipientName(L, fld) {
    if (fld.heading) {
      const nh = norm(fld.heading);
      for (let li = 0; li < L.length; li++) {
        const hs = L[li].segs.find(s => norm(s.t).startsWith(nh));
        if (!hs) continue;
        const tl = L[li + fld.below]; if (!tl) continue;
        let best = null, bd = 1e9;
        for (const s of tl.segs) {
          if (fld.below === 0 && s === hs) continue;
          const d = Math.abs(xc(s) - fld.x);
          if (d < bd && d < 0.2) { bd = d; best = s; }
        }
        const v = best ? T.cleanName(best.t) : '';
        if (v) return v;
      }
    }
    return null;
  }
  const POS_RULES = { field: 'the "Place of Supply" field', shipping: 'the "Shipping To" address', recipientGstin: 'the first 2 digits of the recipient GSTIN', billing: 'the "Billing To" address', fixed: 'always the same state' };
  function posCandidates(read, f) {
    const lines = read.lines || [];
    const c = {};
    const pl = T.labelValue(lines, /place\s*of\s*supply\s*[:\-]?/i, /^[\s:\-]*([A-Za-z0-9 &().\-]{2,40})/) || (T.posLabel() ? T.labelValue(lines, T.posLabel(), /^[\s:\-]*([A-Za-z0-9 &().\-]{2,40})/) : null);
    c.field = pl ? G.stateCodeFromText(pl.value) : '';
    c.shipping = T.addressState(T.sectionBlock(lines, /\b(ship(ped|ping)?\s*to|consignee|deliver(y|ed)?\s*(to|at|address))\b/i));
    c.recipientGstin = f.recipientGstin && G.STATES[f.recipientGstin.slice(0, 2)] ? f.recipientGstin.slice(0, 2) : '';
    c.billing = T.addressState(T.sectionBlock(lines, /\b(bill(ed|ing)?\s*to|buyer|sold\s*to|customer)\b/i));
    return c;
  }

  // ---------------------------------------------------------------- item table
  const ROLES = [['', '(ignore)'], ['srno', 'Sr No'], ['description', 'Description'], ['hsn', 'HSN/SAC'], ['qty', 'Qty'], ['unit', 'Unit'], ['rate', 'Rate'], ['discount', 'Discount'], ['gstRate', 'GST %'], ['amount', 'Amount (taxable)']];
  function guessRole(label) {
    const l = label.toLowerCase();
    if (/hsn|sac/.test(l)) return 'hsn';
    if (/^(sr|s\.?\s?no|sl|#)/.test(l)) return 'srno';
    if (/desc|particular|item|product|service|discr|goods/.test(l)) return 'description';
    if (/qty|quantity/.test(l)) return 'qty';
    if (/unit|uom/.test(l)) return 'unit';
    if (/disc/.test(l)) return 'discount';
    if (/gst|tax\s*%|rate\s*%|%/.test(l)) return 'gstRate';
    if (/rate|price/.test(l)) return 'rate';
    if (/amount|value|total|taxable/.test(l)) return 'amount';
    return '';
  }
  /** The heading row of the item table, as boxes with suggested column roles. */
  function tableHeader(read) {
    const L = lay(read);
    const li = L.findIndex(l => !l.hdr && /\b(hsn|sac)\b/i.test(l.segs.map(s => s.t).join(' ')) && /(qty|quantity|rate|amount|value|price)/i.test(l.segs.map(s => s.t).join(' ')));
    if (li < 0) return null;
    // some layouts print "HSN/SAC Qty" in one box: split it on single spaces when it holds 2 known headings
    const cols = [];
    for (const s of L[li].segs) {
      const words = s.t.split(/\s+/);
      const known = words.filter(w => guessRole(w));
      if (words.length > 1 && words.length <= 3 && known.length === words.length && new Set(words.map(guessRole)).size === words.length && !words.some(w => w === '%')) {
        const w = (s.x1 - s.x0) / s.t.length; let pos = s.x0;
        for (const wd of words) { cols.push({ label: wd, x0: r4(pos), x1: r4(pos + w * wd.length) }); pos += w * (wd.length + 1); }
      } else cols.push({ label: s.t.trim(), x0: r4(s.x0), x1: r4(s.x1) });
    }
    cols.forEach(c => { c.role = guessRole(c.label); });
    return { li, cols };
  }
  const STOP = /^(sub\s*-?\s*total|total\b|taxable\s*value|amount\s*in\s*words|in\s*words|basic\s*val|bank|grand|round|less|add\s*:|declaration|terms|cgst|sgst|igst|output)/i;
  const SKIP = /continued|page\s*\d+\s*(of\s*\d+)?|carried\s*(forward|over)|brought\s*forward|\bc\/f\b|\bb\/f\b/i;
  /** Read the item table with the learned columns. Works across pages. */
  function parseTable(read, table) {
    const L = lay(read).filter(l => !l.hdr);
    const hdrKey = table.cols.map(c => norm(c.label)).filter(Boolean);
    const isHeader = l => { const t = norm(l.segs.map(s => s.t).join(' ')); return hdrKey.filter(k => t.includes(k)).length >= Math.max(2, Math.ceil(hdrKey.length / 2)); };
    let li = L.findIndex(isHeader);
    if (li < 0) return null;
    const items = [];
    const cols = table.cols.filter(c => c.role);
    const colFor = s => {
      let best = null, bo = -1;
      for (const c of cols) { const ov = Math.min(s.x1, c.x1 + 0.01) - Math.max(s.x0, c.x0 - 0.01); if (ov > bo) { bo = ov; best = c; } }
      if (bo > 0) return best;
      let bd = 1e9; for (const c of cols) { const d = Math.abs(xc(s) - (c.x0 + c.x1) / 2); if (d < bd) { bd = d; best = c; } }
      return bd < 0.12 ? best : null;
    };
    for (let i = li + 1; i < L.length; i++) {
      const l = L[i], text = l.segs.map(s => s.t).join(' ').trim();
      if (!text) continue;
      if (isHeader(l) || SKIP.test(text)) continue;
      if (STOP.test(text)) {
        // the table may carry on after the next page heading
        const next = L.findIndex((x, k) => k > i && x.p > l.p && isHeader(x));
        if (next > 0) { i = next; continue; }
        break;
      }
      const row = {};
      for (const s of l.segs) {
        const c = colFor(s); if (!c) continue;
        if (c.role === 'description') row.description = ((row.description || '') + ' ' + s.t).trim();
        else if (c.role === 'hsn' || c.role === 'unit' || c.role === 'srno') row[c.role] = s.t.trim();
        else row[c.role] = ((row[c.role] || '') + ' ' + s.t).trim();
      }
      const num = k => { if (!row[k]) return null; const v = G.num(String(row[k]).replace(/%/g, '').split(/\s+/).pop()); return v; };
      const hsnTok = row.hsn ? (String(row.hsn).match(/\b\d{4,8}\b/) || [])[0] : '';
      const amount = num('amount');
      if (hsnTok || (amount !== null && row.description)) {
        items.push({
          description: (row.description || '').replace(/\s{2,}/g, ' '), hsn: hsnTok || '', qty: num('qty'), unit: row.unit || '',
          rate: num('rate'), discount: num('discount') || 0, taxable: amount, gstRate: row.gstRate ? G.snapRate(num('gstRate')) : null
        });
      } else if (items.length && row.description && /[A-Za-z]{3}/.test(row.description)) items[items.length - 1].description += ' ' + row.description;
    }
    return items;
  }

  // ---------------------------------------------------------------- templates on the client profile
  const list = client => (client && client.templates) || [];
  const forGstin = (client, g) => list(client).find(t => t.gstin && g && t.gstin.toUpperCase() === String(g).toUpperCase()) || null;

  /** Use the client's template for this supplier on a freshly read invoice (called by the reader). */
  function applyTo(read, res, client) {
    const f = res.f, conf = res.conf, src = res.src || (res.src = {});
    const tpl = forGstin(client, f.supplierGstin);
    if (!tpl) return;
    const L = lay(read);
    const used = [];
    const fl = tpl.fields || {};
    // a format learned on tax invoices does not fit the same supplier's credit / debit notes (another layout):
    // their number and date are left to the general reading
    // Phase 30: credit / debit notes have their own number and date layout (tpl.noteFields), learned from a note
    const noteDoc = /Credit Note|Debit Note/.test(res.docType || '');
    const nf = tpl.noteFields || {};
    if (noteDoc && !nf.invoiceNo && !nf.invoiceDate) res.notes.push('Learned format "' + (tpl.name || '') + '" was made from invoices, so the number and date of this ' + res.docType.toLowerCase() + ' were read with the general rules. Teach the format from this note to remember its layout too.');
    for (const k of ['invoiceNo', 'invoiceDate', 'taxable', 'total']) {
      const rule = noteDoc && (k === 'invoiceNo' || k === 'invoiceDate') ? nf[k] : fl[k];
      if (!rule) continue;
      const hit = findField(L, k, rule);
      if (!hit) continue;
      const had = f[k] !== null && f[k] !== '' && f[k] !== undefined;
      if (had && hit.how === 'position on the page' && f[k] !== hit.value) { res.notes.push('Learned format: ' + k + ' at the usual place shows "' + hit.value + '", but the invoice reading found "' + f[k] + '". Please check.'); continue; }
      if (f[k] !== hit.value && f[k] !== null && f[k] !== '' && f[k] !== undefined) res.notes.push('Learned format: ' + k + ' read as "' + hit.value + '" (general reading gave "' + f[k] + '").');
      f[k] = hit.value; conf[k] = 'High'; src[k] = 'learned format (' + hit.how + ')'; used.push(k);
    }
    if (fl.supplierName && fl.supplierName.value) { f.supplierName = fl.supplierName.value; conf.supplierName = 'High'; src.supplierName = 'learned format'; used.push('supplierName'); }
    if (G.checkGstin(f.supplierGstin).ok && !/^assumed/.test(src.supplierGstin || '')) { conf.supplierGstin = 'High'; used.push('supplierGstin'); }
    if (fl.recipientName) {
      const v = findRecipientName(L, fl.recipientName);
      if (v) { f.recipientName = v; conf.recipientName = 'High'; src.recipientName = 'learned format (under "' + fl.recipientName.heading + '")'; used.push('recipientName'); }
    }
    if (fl.recipientGstin) {
      if (fl.recipientGstin.b2c && !f.recipientGstin) { conf.recipientGstin = 'High'; used.push('recipientGstin'); }
      else if (f.recipientGstin && G.checkGstin(f.recipientGstin).ok) { conf.recipientGstin = 'High'; used.push('recipientGstin'); }
    }
    if (fl.posCode && fl.posCode.rule) {
      const c = posCandidates(read, f);
      const rule = fl.posCode.rule === 'fixed' ? 'fixed' : (fl.posCode.rules || [fl.posCode.rule]).find(r => c[r]) || fl.posCode.rule;
      const v = rule === 'fixed' ? fl.posCode.value : c[rule];
      if (v) {
        f.posCode = v; f.placeOfSupply = G.STATES[v] || ''; conf.posCode = 'High';
        src.posCode = (POS_RULES[rule] || 'the learned rule') + ' (learned format)'; src.posCodeValue = v; used.push('posCode');
      }
    }
    if (tpl.table && tpl.table.cols && tpl.table.cols.some(c => c.role)) {
      const items = parseTable(read, tpl.table);
      if (items && items.length) {
        res.items = items;
        const hs = [...new Set(items.map(i => i.hsn).filter(Boolean))];
        if (hs.length) { f.hsnList = hs; conf.hsn = 'High'; used.push('hsn'); }
      }
    } else if (fl.hsn && f.hsnList && f.hsnList.length) { conf.hsn = 'High'; used.push('hsn'); }
    res.templateId = tpl.id; res.templateName = tpl.name;
    res.templateUsed = used;
    res.templateNote = noteDoc ? (nf.invoiceNo || nf.invoiceDate ? 'known' : 'new') : '';
    tpl.lastUsed = new Date().toISOString();
  }

  /** Learn (or update) the template for this invoice's supplier from its checked values. */
  function learn(client, inv, read) {
    const f = inv.f;
    if (!f.supplierGstin || !G.checkGstin(f.supplierGstin).ok) throw new Error('The supplier GSTIN is missing or not valid, so the format cannot be linked to a supplier.');
    client.templates = client.templates || [];
    let tpl = forGstin(client, f.supplierGstin);
    const isNew = !tpl;
    if (!tpl) { tpl = { id: uid(), gstin: f.supplierGstin, name: f.supplierName || f.supplierGstin, created: new Date().toISOString(), learnedFrom: 0, learnedIds: [], fields: {} }; client.templates.push(tpl); }
    const L = lay(read);
    const fl = tpl.fields;
    const learned = [];
    const isNote = /Credit Note|Debit Note/.test(inv.docType || '');
    if (isNote) tpl.noteFields = tpl.noteFields || {};
    // number and date of a credit / debit note go to the note layout; everything else is shared
    const box = k => isNote && (k === 'invoiceNo' || k === 'invoiceDate') ? tpl.noteFields : fl;
    const bump = (k, rec, same) => { const b = box(k), old = b[k]; rec.hits = old && same(old) ? (old.hits || 1) + 1 : 1; b[k] = rec; learned.push(k); };
    tpl.docs = tpl.docs || {};
    const dk = isNote ? (/Credit/.test(inv.docType) ? 'creditNote' : 'debitNote') : inv.kind === 'Sale' ? 'sale' : 'purchase';
    for (const k of ['invoiceNo', 'invoiceDate', 'taxable', 'total']) {
      const v = f[k];
      if (v === null || v === undefined || v === '') continue;
      const hit = locate(L, k, v);
      const pk = inv.picks && inv.picks[k];   // where the user picked this value on the picture (Phase 15)
      if (!hit) {
        // the reading did not find the value as text: remember the spot the user picked it from
        if (pk && pk.y1 > pk.y0) {
          const rec = { label: '', p: pk.p || 1, y: r4((pk.y0 + pk.y1) / 2), x: r4((pk.x0 + pk.x1) / 2), picked: true };
          if (k === 'invoiceNo') rec.pattern = invPattern(v);
          bump(k, rec, o => !!o.picked && Math.abs(o.y - rec.y) < 0.03);
        }
        continue;
      }
      const ln = L[hit.li], seg = ln.segs[hit.si];
      let lab = labelFor(L, hit);
      // an amount is learned only from a labelled line (e.g. "Taxable Value", "Grand Total"); a bare number could be an item line,
      // unless the user picked it from the picture
      if ((k === 'taxable' || k === 'total') && !pk && !/total|taxable|value|amount|amt|payable|assessable|net/i.test(lab)) continue;
      const rec = { label: lab, p: ln.p, y: r4(ln.y), x: r4(xc(seg)) };
      if (k === 'invoiceNo') rec.pattern = invPattern(v);
      if (k === 'invoiceDate') rec.dateFormat = dateFormat(hit.tok);
      if (k === 'taxable' || k === 'total') rec.numFormat = numFormat(hit.tok);
      bump(k, rec, o => norm(o.label) === norm(rec.label) && (k !== 'invoiceNo' || o.pattern === rec.pattern));
    }
    if (f.supplierName) bump('supplierName', { value: f.supplierName }, o => o.value === f.supplierName);
    if (f.recipientName) { const r = learnRecipientName(L, f.recipientName); if (r && r.heading) bump('recipientName', r, o => norm(o.heading) === norm(r.heading)); }
    if (inv.kind === 'Sale' && !f.recipientGstin) bump('recipientGstin', { b2c: true }, o => !!o.b2c);
    else if (f.recipientGstin) bump('recipientGstin', { fromSection: true }, o => !!o.fromSection);
    if (f.posCode) {
      const c = posCandidates(read, f);
      // every source that gave the right state is kept, in order; the first one found on the next invoice is used
      const rules = ['field', 'shipping', 'recipientGstin', 'billing'].filter(r => c[r] === f.posCode);
      const rule = rules[0] || 'fixed';
      bump('posCode', rule === 'fixed' ? { rule, value: f.posCode } : { rule, rules }, o => o.rule === rule || (o.rules || []).includes(rule));
    }
    if (f.hsnList && f.hsnList.length) bump('hsn', { fromItems: true }, () => true);
    if (!tpl.learnedIds.includes(inv.id)) { tpl.learnedIds.push(inv.id); tpl.learnedFrom = tpl.learnedIds.length; tpl.docs[dk] = (tpl.docs[dk] || 0) + 1; }
    tpl.updated = new Date().toISOString();
    if (!tpl.name || tpl.name === tpl.gstin) tpl.name = f.supplierName || tpl.gstin;
    return { tpl, isNew, learned };
  }

  /** Save the item-table columns for this supplier's template. */
  function saveTable(client, gstin, cols) {
    const tpl = forGstin(client, gstin);
    if (!tpl) throw new Error('Teach the format first (it links the table to the supplier).');
    tpl.table = { cols: cols.map(c => ({ label: c.label, role: c.role || '', x0: c.x0, x1: c.x1 })), saved: new Date().toISOString() };
    tpl.updated = tpl.table.saved;
    return tpl;
  }

  const FIELD_TEXT = { invoiceNo: 'Invoice No', invoiceDate: 'Invoice Date', taxable: 'Taxable Value', total: 'Invoice Total', supplierName: 'Supplier Name', recipientName: 'Recipient Name', recipientGstin: 'Recipient GSTIN', posCode: 'Place of Supply', hsn: 'HSN/SAC' };
  /** Phase 30: the choices remembered for a supplier (ITC, fixed asset, TDS…), in words. */
  function defaultsText(df) {
    const o = [];
    if (!df) return '';
    if (df.supplierReg) o.push(df.supplierReg === 'URD' ? 'unregistered supplier' : 'registered supplier');
    if (df.itcEligible) o.push('ITC ' + (df.itcEligible === 'N' ? 'not eligible (N)' : 'eligible (Y)'));
    if (df.fixedAsset) o.push('fixed asset' + (df.assetLedger ? ' – ledger "' + df.assetLedger + '"' : ''));
    if (df.tds) o.push(df.tds.decision === 'Y' ? 'TDS: deduct (Sl. ' + df.tds.section + ', ' + df.tds.rate + '%)' : 'TDS: no');
    return o.join('; ');
  }
  /** Plain-English rows describing a template, for the Format Library. */
  function describe(tpl) {
    const rows = [];
    for (const [k, v] of Object.entries(tpl.fields || {})) {
      let how = '';
      if (v.label !== undefined || v.y !== undefined) how = (v.label ? 'next to "' + v.label + '"' : 'no label') + (v.y !== undefined ? ', at ' + Math.round(v.x * 100) + '% across and ' + Math.round(v.y * 100) + '% down page ' + (v.p || 1) : '') +
        (v.pattern ? ', looks like ' + v.pattern : '') + (v.dateFormat ? ', date format ' + v.dateFormat : '') + (v.numFormat ? ', ' + v.numFormat : '');
      else if (v.value) how = 'always "' + v.value + '"';
      else if (v.heading) how = (v.below ? v.below + ' line(s) under' : 'next to') + ' "' + v.heading + '"';
      else if (v.rule) how = 'from ' + (v.rules && v.rules.length > 1 ? v.rules.map(r => POS_RULES[r] || r).join(', or else ') : (POS_RULES[v.rule] || v.rule)) + (v.value ? ' (' + (G.STATES[v.value] || v.value) + ')' : '');
      else if (v.b2c) how = 'no buyer GSTIN (B2C sale)';
      else if (v.fromSection) how = 'buyer GSTIN from the buyer section';
      else if (v.fromItems) how = 'from the item table';
      rows.push({ field: FIELD_TEXT[k] || k, how, hits: v.hits || 1 });
    }
    for (const [k, v] of Object.entries(tpl.noteFields || {})) rows.push({ field: (FIELD_TEXT[k] || k) + ' (credit / debit notes)', how: (v.label ? 'next to "' + v.label + '"' : 'no label') + (v.y !== undefined ? ', at ' + Math.round(v.x * 100) + '% across and ' + Math.round(v.y * 100) + '% down page ' + v.p : '') + (v.pattern ? ', looks like ' + v.pattern : '') + (v.dateFormat ? ', date format ' + v.dateFormat : ''), hits: v.hits || 1 });
    if (tpl.defaults) rows.push({ field: 'Supplier choices', how: defaultsText(tpl.defaults), hits: '' });
    if (tpl.table) rows.push({ field: 'Item table columns', how: tpl.table.cols.filter(c => c.role).map(c => c.label + ' = ' + (ROLES.find(r => r[0] === c.role) || ['', c.role])[1]).join(', '), hits: '' });
    return rows;
  }

  window.Formats = { defaultsText, applyTo, learn, saveTable, tableHeader, parseTable, describe, forGstin, ROLES, guessRole, lay, posCandidates };
})();
