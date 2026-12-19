/* Sale / Purchase classification (Requirements 5 & 6), done the way an accountant does it.
   The selected client is the "Books Owner". If it is the Supplier (issuer) the document is a SALE;
   if it is the Recipient (buyer, "Bill To") it is a PURCHASE. Tests, strongest first:
   1. GSTIN match (check digit verified)   2. PAN match (same PAN, other GSTIN = another registration)
   3. Name match (fuzzy: case, punctuation, M/s, Pvt Ltd / Private Limited ...)   4. learned parties.
   Works fully offline; nothing leaves this PC. */
(function () {
  'use strict';
  const G = window.GST;

  /** Company name in a standard form: "M/s. A.B.C. Private Limited" -> "ABC PVT LTD". */
  function normName(s) {
    let t = ' ' + String(s || '').toUpperCase().replace(/&/g, ' AND ') + ' ';
    t = t.replace(/\bM\s*\/\s*S\b\.?/g, ' ').replace(/\bMESSRS\b/g, ' ');
    t = t.replace(/\bPRIVATE\b/g, 'PVT').replace(/\bLIMITED\b/g, 'LTD').replace(/\bP\.?\s*LTD\b/g, 'PVT LTD').replace(/\bPVT\.?\s*LTD\b/g, 'PVT LTD');
    t = t.replace(/\bL\.\s*L\.\s*P\.?/g, 'LLP').replace(/\bCO\b\.?/g, 'CO').replace(/\bCOMPANY\b/g, 'CO');
    t = t.replace(/\b([A-Z])\.(?=[A-Z]\.)/g, '$1').replace(/\b([A-Z])\.(?=\s|$)/g, '$1');   // A.B.C. -> ABC
    t = t.replace(/[^A-Z0-9 ]+/g, ' ').replace(/\b([A-Z]) (?=[A-Z]\b)/g, '$1').replace(/\s+/g, ' ').trim();
    return t;
  }
  const CORE_DROP = /\b(PVT|LTD|LLP|CO|AND|THE|INDIA|INC|CORP|CORPORATION|ENTERPRISES?|INDUSTRIES|TRADERS?|INDIAN)\b/g;
  /** Same company name? true / false (ignores Pvt Ltd etc. and small OCR differences). */
  function sameName(a, b) {
    const x = normName(a), y = normName(b);
    if (!x || !y) return false;
    if (x === y) return true;
    const cx = x.replace(CORE_DROP, ' ').replace(/\s+/g, ' ').trim(), cy = y.replace(CORE_DROP, ' ').replace(/\s+/g, ' ').trim();
    if (!cx || !cy || Math.min(cx.length, cy.length) < 3) return false;
    if (cx === cy) return true;
    // the shorter name is the start of the longer one ("ABC" vs "ABC POWER")? only when the short one is distinctive
    const [s, l] = cx.length <= cy.length ? [cx, cy] : [cy, cx];
    if (s.length >= 6 && (l + ' ').startsWith(s + ' ')) return true;
    if (editDist(cx, cy) <= Math.floor(Math.max(cx.length, cy.length) / 8)) return true;   // a few misread letters
    // short form made of initials: "ABC" = "Asha Bharat Chemicals"
    const legal = v => v.replace(/\b(PVT|LTD|LLP|CO|INC)\b/g, ' ').replace(/\s+/g, ' ').trim();
    const words = v => legal(v).split(' ').filter(w => w && !/\d/.test(w));
    const ini = (v, n) => words(v).slice(0, n).map(w => w[0]).join('');
    const lx = legal(x), ly = legal(y);
    const shortOk = (sh, long) => /^[A-Z]{3,6}$/.test(sh) && words(long).length >= sh.length && ini(long, sh.length) === sh && words(long)[0].length >= 3;
    return shortOk(lx, y) || shortOk(ly, x);
  }
  function editDist(a, b) {
    if (Math.abs(a.length - b.length) > 3) return 99;
    const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[a.length][b.length];
  }
  const clean = g => String(g || '').toUpperCase().replace(/\s+/g, '');
  const pan = g => (g && g.length === 15 ? g.slice(2, 12) : '');
  /** GSTINs differing in 1 or 2 characters (typical OCR misreading) */
  const nearOff = (a, b) => { if (a.length !== 15 || b.length !== 15) return 0; const n = [...a].filter((c, i) => c !== b[i]).length; return n >= 1 && n <= 2 ? n : 0; };

  /** Key for a learned party: its GSTIN, or its name when no GSTIN. */
  const partyKey = (g, n) => (clean(g) && clean(g).length === 15 ? clean(g) : (normName(n) ? 'N:' + normName(n) : ''));

  /**
   * inv: {f: {supplierGstin, recipientGstin, supplierName, recipientName, consigneeGstin}, src, rawText, docType}
   * client: {gstin, name, hsnCodes, sacCodes, partyTypes}
   * Returns {kind: Sale|Purchase|Unclassified, sub: ''|Branch|RCM|Other registration, conf: High|Medium|Low, why}
   */
  function classify(inv, client) {
    const f = inv.f || {}, src = inv.src || {};
    const cg = clean(client && client.gstin), cn = client && client.name;
    const names = [client && client.name, client && client.tradeName].filter(Boolean);
    const nameHit = v => names.find(n => sameName(v, n));
    const sg = clean(f.supplierGstin), rg = clean(f.recipientGstin);
    const sWhere = src.supplierGstin ? ': ' + src.supplierGstin : '';
    const rWhere = src.recipientGstin && !/^Not found/.test(src.recipientGstin) ? ': ' + src.recipientGstin : '';
    const cgOk = cg && G.checkGstin(cg).ok;
    const text = String(inv.rawText || '');
    const selfInv = /\bself[\s\-]*(?:generated\s*)?invoice\b/i.test(text) || /\binvoice\s*(?:issued\s*)?by\s*(?:the\s*)?recipient\b/i.test(text);
    const out = (kind, conf, why, sub) => ({ kind, conf, why, sub: sub || '' });
    const hsnNote = () => {
      const list = [].concat(client && client.hsnCodes || [], client && client.sacCodes || []).map(String);
      const hit = (f.hsnList || []).filter(h => list.some(c => String(h).startsWith(c) || c.startsWith(String(h))));
      return hit.length ? ' Supporting: HSN/SAC ' + hit.join(', ') + ' is in the client\'s list.' : '';
    };
    const consNote = f.consigneeGstin || f.consigneeName ? ' "Ship To / Consignee" (' + (f.consigneeName || f.consigneeGstin) + ') is only the delivery address and was not used.' : '';

    // ---- 1. GSTIN match (strongest)
    if (cg && sg === cg) {
      if (selfInv) return out('Purchase', 'High', 'PURCHASE (RCM self invoice) – the client\'s GSTIN ' + cg + ' is at the top, but this is a self invoice issued by the recipient under reverse charge (Section 31(3)(f) of the CGST Act).', 'RCM');
      if (rg && rg !== cg && pan(rg) === pan(cg)) return out('Sale', 'High', 'BRANCH / STOCK TRANSFER – client GSTIN ' + cg + ' is the supplier and ' + rg + ' (same PAN, another state) is the recipient. Distinct persons under Section 25(4) of the CGST Act: please review.', 'Branch');
      return out('Sale', 'High', 'SALES – client GSTIN ' + cg + ' found in the Supplier block' + sWhere + '.' + hsnNote() + consNote);
    }
    if (cg && rg === cg) {
      if (sg && sg !== cg && pan(sg) === pan(cg)) return out('Purchase', 'High', 'BRANCH / STOCK TRANSFER – ' + sg + ' (same PAN, another state) is the supplier and client GSTIN ' + cg + ' is the recipient. Distinct persons under Section 25(4) of the CGST Act: please review.', 'Branch');
      return out('Purchase', 'High', 'PURCHASE – client GSTIN ' + cg + ' found in the Buyer / Bill To block' + rWhere + '.' + consNote);
    }
    // a GSTIN that differs from the client's in one character only: probably misread (check digit fails)
    const near = (g, n) => n + ' character' + (n > 1 ? 's' : '');
    if (cgOk && sg && sg !== rg && nearOff(sg, cg) && !G.checkGstin(sg).ok) return out('Sale', 'Medium', 'SALES (probably) – supplier GSTIN ' + sg + ' differs from the client\'s ' + cg + ' in ' + near(sg, nearOff(sg, cg)) + ' and its check digit is wrong, so it was probably misread. Please check the GSTIN.');
    if (cgOk && rg && nearOff(rg, cg) && !G.checkGstin(rg).ok) return out('Purchase', 'Medium', 'PURCHASE (probably) – buyer GSTIN ' + rg + ' differs from the client\'s ' + cg + ' in ' + near(rg, nearOff(rg, cg)) + ' and its check digit is wrong, so it was probably misread. Please check the GSTIN.');

    // ---- 2. PAN match: another registration of the same business
    if (cg && sg && pan(sg) === pan(cg)) return out('Unclassified', 'Low', 'Same PAN, different GSTIN – the supplier ' + sg + ' is another registration of the client (not ' + cg + '). This invoice belongs to that registration\'s books. Choose Sale or Purchase only if it really belongs here.', 'Other registration');
    if (cg && rg && pan(rg) === pan(cg)) return out('Unclassified', 'Low', 'Same PAN, different GSTIN – the buyer ' + rg + ' is another registration of the client (not ' + cg + '). This invoice belongs to that registration\'s books. Choose Sale or Purchase only if it really belongs here.', 'Other registration');

    // ---- Phase 19: both GSTINs valid and neither is the client (nor the client's PAN) = another company's invoice
    const otherG = g => g && g !== cg && G.checkGstin(g).ok && pan(g) !== pan(cg);
    if (cgOk && otherG(sg) && otherG(rg)) return out('Unclassified', 'High', 'NOT RELATED TO THIS CLIENT – the supplier GSTIN ' + sg + ' and the buyer GSTIN ' + rg + ' are both other businesses; the client\'s GSTIN ' + cg + ' and PAN are not on the invoice. It is never posted automatically. Was it uploaded under the wrong client?');

    // ---- 3. name match (weaker: needs review)
    const clientGstinPrinted = cg && (sg === cg || rg === cg);
    if (!clientGstinPrinted && cn) {
      const sN = !(sg && sg !== cg && G.checkGstin(sg).ok) ? nameHit(f.supplierName) : null;
      const rN = !(rg && rg !== cg && G.checkGstin(rg).ok) ? nameHit(f.recipientName) : null;
      if (sN && !rN) return out('Sale', 'Low', 'SALES (name only) – the client\'s name "' + sN + '" matches the supplier name "' + f.supplierName + '", but the client\'s GSTIN is not on the invoice. Please review.' + hsnNote());
      if (rN && !sN) return out('Purchase', 'Low', 'PURCHASE (name only) – the client\'s name "' + rN + '" matches the buyer name "' + f.recipientName + '", but the client\'s GSTIN is not on the invoice. Please review.' + consNote);
    }

    // ---- 4. learned from earlier corrections (the other party)
    const mem = (client && client.partyTypes) || {};
    const sk = partyKey(sg, f.supplierName), rk = partyKey(rg, f.recipientName);
    if (sk && mem[sk] === 'vendor' && !(cgOk && otherG(rg))) return out('Purchase', 'Medium', 'PURCHASE (learned) – earlier you marked invoices from ' + (f.supplierName || sg) + ' as Purchase. The client itself was not found on this invoice, so please review.');
    if (rk && mem[rk] === 'customer' && !(cgOk && otherG(sg))) return out('Sale', 'Medium', 'SALES (learned) – earlier you marked invoices to ' + (f.recipientName || rg) + ' as Sale. The client itself was not found on this invoice, so please review.');

    if (names.length) {
      const lines = text.split('\n');
      for (let i = 0; i < lines.length; i++) {
        const seg = lines[i].split(/\s{3,}|\|/).map(x => x.trim()).find(x => x && names.some(n => sameName(x, n)));
        if (!seg) continue;
        const sgOther = sg && sg !== cg && G.checkGstin(sg).ok;
        const heading = lines.slice(Math.max(0, i - 3), i + 1).some(l => /\b(to|bill(ed|ing)?\s*to|buyer|customer|m\s*\/\s*s|recipient|receiver)\b/i.test(l));
        if (heading || sgOther) return out('Purchase', 'Low', 'PURCHASE (name only) – the client\'s name was found in the invoice text ("' + seg + '")' + (heading ? ' under a buyer heading ("To", "Bill To", "Buyer"…)' : '') + (sgOther ? ', and the supplier is another business (GSTIN ' + sg + ')' : '') + '. The client\'s GSTIN could not be read. Please review.');
        if (i < 4) return out('Sale', 'Low', 'SALES (name only) – the client\'s name is at the top of the invoice ("' + seg + '"), but its GSTIN could not be read. Please review.');
        return out('Unclassified', 'Low', 'NOT DECIDED – the client\'s name appears on the invoice ("' + seg + '"), but the tool cannot tell whether as supplier or buyer. Please choose Sale or Purchase.');
      }
    }
    const readNothing = !sg && !rg && !(f.recipientName || '').trim();
    if (readNothing) return out('Unclassified', 'Low', 'NOT DECIDED – the supplier and buyer details could not be read clearly (no GSTIN found), so the tool cannot tell whether the client is the supplier or the buyer. Please check the invoice and choose Sale or Purchase.');
    return out('Unclassified', 'High', 'NOT RELATED TO THIS CLIENT – neither the client\'s GSTIN' + (cg ? ' (' + cg + ')' : '') + ', PAN nor name was found in the Supplier or Buyer block. It is never posted automatically.');
  }

  /** Remember the other party after a manual Sale / Purchase choice. Returns true if something new was saved. */
  function learn(inv, client) {
    if (!client || !inv || (inv.kind !== 'Sale' && inv.kind !== 'Purchase')) return false;
    const f = inv.f || {};
    const other = inv.kind === 'Purchase' ? partyKey(f.supplierGstin, f.supplierName) : partyKey(f.recipientGstin, f.recipientName);
    if (!other || other === clean(client.gstin) || other === 'N:' + normName(client.name)) return false;
    const role = inv.kind === 'Purchase' ? 'vendor' : 'customer';
    client.partyTypes = client.partyTypes || {};
    if (client.partyTypes[other] === role) return false;
    client.partyTypes[other] = role;
    return true;
  }

  window.Classify = { classify, learn, normName, sameName, partyKey };
})();
