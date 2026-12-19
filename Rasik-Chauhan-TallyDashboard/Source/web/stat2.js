/* Statutory engine 2: depreciation (Companies Act and Income-tax), GSTR-2B reconciliation, PF / ESIC, Form 3CD clause data.
   Pure functions over the model built by engine.js. No screen code here. */
(function (root) {
  'use strict';
  const E = root.TallyEngine || (typeof require !== 'undefined' ? require('./engine.js') : null);
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const dmy = s => s ? s.slice(8, 10) + '-' + MON[+s.slice(5, 7) - 1] + '-' + s.slice(0, 4) : '';
  const r2 = v => Math.round((v + (v < 0 ? -1e-9 : 1e-9)) * 100) / 100;
  const r0 = v => Math.round(v);
  const addD = (s, n) => { const d = new Date(s + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const daysBetween = (a, b) => Math.round((new Date(b + 'T00:00:00Z') - new Date(a + 'T00:00:00Z')) / 86400000);
  const sum = (a, f) => a.reduce((s, x) => s + (f ? f(x) : x), 0);

  // ====================================================================== DEPRECIATION
  // Income-tax blocks (rates are those of Appendix I to the Income-tax Rules, carried into the Income-tax Rules 2026; every rate is editable on screen)
  const IT_BLOCKS = [
    { id: 'land', name: 'Land (not depreciable)', rate: 0, kw: /\bland\b|freehold|plot\b/i },
    { id: 'comp', name: 'Computers including computer software', rate: 40, kw: /computer|laptop|desktop|server|software|erp|tally|network|it equip|printer|scanner|projector\b/i },
    { id: 'intang', name: 'Intangible assets (patents, trade marks, licences, goodwill)', rate: 25, kw: /patent|trade ?mark|licen[cs]e|goodwill|copyright|franchise|know.?how/i },
    { id: 'veh-hire', name: 'Motor vehicles used for hire (trucks, tippers, buses)', rate: 30, kw: /truck|tipper|lorry|tanker|\bbus\b|taxi|trailer|transit mixer|commercial vehicle|tempo/i },
    { id: 'veh', name: 'Motor cars and two-wheelers (not for hire)', rate: 15, kw: /\bcar\b|motor ?car|bike|scooter|motor ?cycle|two.?wheeler|activa|actival|hero|honda|bajaj|tvs|platina|splendor|splender|glamour|royal enfield|bullet|fortuner|bolero|bolaro|innova|swift|dezire|desire|vehicle|jeep|tractor/i },
    { id: 'bld-res', name: 'Building: residential', rate: 5, kw: /residential|flat\b|quarters|staff colony/i },
    { id: 'bld', name: 'Building: other than residential', rate: 10, kw: /building|factory shed|\bshed\b|office premises|premises|godown|warehouse|civil work|boundary wall/i },
    { id: 'fur', name: 'Furniture and fittings', rate: 10, kw: /furniture|fixture|fitting|interior|almirah|rack|cabinet|partition/i },
    { id: 'pm', name: 'Plant and machinery (general)', rate: 15, kw: /plant|machin|equipment|tool|die\b|mould|generator|\bdg set|air.?condition|\bac\b|cctv|camera|electrical|installation|mobile|phone|fan\b|lift\b|cooler|television|\btv\b|jcb|crane|compressor|weigh|office eq|water/i }
  ];
  const BLOCKBY = {}; IT_BLOCKS.forEach(b => { BLOCKBY[b.id] = b; });
  const ACCUM = /accumulated|provision for dep|depreciation (reserve|fund)|dep\.? ?reserve/i;
  const DEPLED = /depreci|amorti[sz]/i;

  // Companies Act, Schedule II: useful life in years (editable on screen)
  function lifeFor(name, block) {
    if (/two.?wheeler|bike|scooter|motor ?cycle|hero|honda|bajaj|tvs|platina|splendor|splender|activa|actival|glamour|enfield|bullet/i.test(name)) return 10;
    if (/server|network/i.test(name)) return 6;
    if (/computer|laptop|desktop|printer|scanner|projector/i.test(name)) return 3;
    if (/software|erp|tally/i.test(name)) return 5;
    if (/office eq|mobile|phone|air.?condition|\bac\b|cctv|camera|cooler|television|\btv\b|fan\b/i.test(name)) return 5;
    if (/electrical|installation/i.test(name)) return 10;
    return ({ 'bld-res': 60, bld: 30, fur: 10, pm: 15, veh: 8, 'veh-hire': 6, comp: 3, intang: 5, land: 0 })[block] || 15;
  }
  function blockFor(name) { for (const b of IT_BLOCKS) if (b.kw.test(name)) return b.id; return 'pm'; }

  const isCB = (M, ln) => { const c = M.ledgers[ln.ledger].cls; return c === 'bank' || c === 'cash'; };

  function dep(M, per, S, opts) {
    S = S || {}; const D = S.dep || {};
    const from = per.from, to = per.to, P1 = addD(to, 1), nDays = daysBetween(from, to) + 1;
    const halfDays = +(D.halfDays || 180);                // statute: asset used for less than 180 days gets half the rate
    const taxRate = D.taxRate != null && D.taxRate !== '' ? +D.taxRate : 25.168;
    const basis = D.basis || 'ca';                        // 'ca' = Companies Act, 'it' = Income-tax
    const led = D.led || {}, blk = D.blk || {};
    const notes = [];
    const assets = Object.values(M.ledgers).filter(L => L.cls === 'fa' && !ACCUM.test(L.name));
    const accum = Object.values(M.ledgers).filter(L => L.cls === 'fa' && ACCUM.test(L.name));
    const rows = [], adds = [], sales = [];
    assets.forEach(L => {
      const o = led[L.name] || {};
      const block = o.block || blockFor(L.name), B = BLOCKBY[block] || BLOCKBY.pm;
      const itRate = o.itRate !== undefined && o.itRate !== '' ? +o.itRate : B.rate;
      const life = o.life !== undefined && o.life !== '' ? +o.life : lifeFor(L.name, block);
      const rv = o.rv !== undefined && o.rv !== '' ? +o.rv : 5;
      const method = o.method || D.method || 'WDV';
      const open = E.balanceAt(M, L, from), close = E.balanceAt(M, L, P1);
      let booked = 0, addAmt = 0, saleCost = 0, saleVal = 0;
      const myAdds = [], mySales = [];
      L.entries.forEach(e => {
        const V = e.v; if (V.date < from || V.date > to) return;
        const dl = V.lines.filter(x => DEPLED.test(x.ledger) && M.ledgers[x.ledger].cls !== 'fa');
        const isDepV = dl.length > 0 && e.l.amt < 0;
        if (isDepV) { booked += -e.l.amt; return; }
        if (e.l.amt > 0) {
          const used = daysBetween(V.date, to) + 1;
          const a = { ledger: L.name, block, date: V.date, vtype: V.type, vno: V.no, party: V.party || '', amt: e.l.amt, days: used, half: used < halfDays };
          myAdds.push(a); addAmt += e.l.amt; adds.push(a);
        } else if (e.l.amt < 0) {
          // sale or write-off: what came in for it (bank / cash / customer / other ledgers debited in the same voucher)
          let proceeds = 0; V.lines.forEach(x => { const c = M.ledgers[x.ledger].cls; if (x !== e.l && x.amt > 0 && c !== 'fa' && !PLish(c)) proceeds += x.amt; });
          const s = { ledger: L.name, block, date: V.date, vtype: V.type, vno: V.no, party: V.party || '', cost: -e.l.amt, proceeds, noProceeds: proceeds === 0 };
          mySales.push(s); saleCost += -e.l.amt; saleVal += proceeds; sales.push(s);
        }
      });
      // Companies Act depreciation for the period (pro rata by days)
      const rvAmt = rv / 100;
      let caRate;
      if (life > 0) caRate = method === 'SLM' ? (1 - rvAmt) / life * 100 : (1 - Math.pow(rvAmt, 1 / life)) * 100;
      else caRate = 0;
      const cost0 = o.cost !== undefined && o.cost !== '' ? +o.cost : open;
      let ca = 0;
      if (caRate > 0) {
        const openBase = Math.max(open, 0);
        ca = method === 'SLM' ? Math.min(Math.max(cost0, openBase) * (1 - rvAmt) / life, openBase) : openBase * caRate / 100;
        myAdds.forEach(a => { ca += a.amt * caRate / 100 * Math.min(a.days, nDays) / nDays; });
        mySales.forEach(s => { ca -= s.cost * caRate / 100 * daysBetween(s.date, to) / nDays; });
        ca = Math.max(ca, 0);
      }
      const sale = mySales.reduce((a, s) => a + s.cost, 0);
      const bookWdvBefore = open + addAmt - sale;
      rows.push({
        ledger: L.name, block, blockName: B.name, itRate, life, rv, method, caRate: r2(caRate), open, adds: addAmt, addN: myAdds.length, saleCost: sale, saleVal, sales: mySales.length,
        booked, ca: r2(ca), itDep: 0, close, bookClose: close,
        diff: r2(booked - ca), caClose: r2(bookWdvBefore - ca), note: ''
      });
    });
    function PLish(c) { return c === 'sales' || c === 'purchase' || c === 'dexp' || c === 'iexp' || c === 'dinc' || c === 'iinc' || c === 'tax'; }

    // ---- Income-tax block-wise (Annexure A of Form 3CD)
    const bmap = {};
    rows.forEach(r => {
      const b = bmap[r.block] = bmap[r.block] || { block: r.block, name: r.blockName, rate: r.itRate, bookOpen: 0, addF: 0, addH: 0, sale: 0, saleN: 0, items: [], ledgers: [] };
      b.bookOpen += r.open; b.ledgers.push(r.ledger);
    });
    adds.forEach(a => { const b = bmap[a.block]; if (!b) return; if (a.half) b.addH += a.amt; else b.addF += a.amt; });
    sales.forEach(s => { const b = bmap[s.block]; if (!b) return; b.sale += s.proceeds; b.saleN++; });
    const blocks = Object.values(bmap).map(b => {
      const ov = blk[b.block] || {};
      const rate = ov.rate !== undefined && ov.rate !== '' ? +ov.rate : b.rate;
      const opening = ov.open !== undefined && ov.open !== '' ? +ov.open : b.bookOpen;
      const fromBooks = !(ov.open !== undefined && ov.open !== '');
      let pool = opening + b.addF - b.sale, half = b.addH, stcg = 0;
      if (pool < 0) { half += pool; pool = 0; if (half < 0) { stcg = -half; half = 0; } }
      const dp = rate / 100 * pool + rate / 200 * half;
      const closing = Math.max(0, opening + b.addF + b.addH - b.sale - dp) * (stcg > 0 ? 0 : 1);
      return Object.assign(b, { rate, opening, fromBooks, dep: r2(dp), closing: r2(closing), stcg: r2(stcg), poolFull: pool, poolHalf: half, rateAdd: rate });
    }).sort((a, b) => b.rate - a.rate);
    // spread block depreciation back to ledgers in proportion (for the per-asset table)
    rows.forEach(r => { const b = bmap[r.block]; const blkRow = blocks.find(x => x.block === r.block); const w = b.bookOpen + b.addF + b.addH; r.itDep = blkRow && w ? r2(blkRow.dep * ((r.open + r.adds) / w)) : 0; });

    const T = {
      open: sum(rows, r => r.open), adds: sum(rows, r => r.adds), saleCost: sum(rows, r => r.saleCost), saleVal: sum(rows, r => r.saleVal),
      booked: sum(rows, r => r.booked), ca: sum(rows, r => r.ca), it: sum(blocks, b => b.dep), close: sum(rows, r => r.close),
      itOpen: sum(blocks, b => b.opening), itClose: sum(blocks, b => b.closing), stcg: sum(blocks, b => b.stcg), accum: sum(accum, L => E.balanceAt(M, L, P1))
    };
    T.bookCloseCA = T.open + T.adds - T.saleCost - T.ca;
    T.bookCloseActual = T.close;
    T.defTax = r2((T.itClose - (basis === 'ca' ? T.bookCloseCA : T.bookCloseActual)) * taxRate / 100);   // positive = deferred tax liability, per AS 22 style
    T.required = basis === 'ca' ? T.ca : T.it;
    T.shortfall = r2(T.required - T.booked);
    // profit or loss on each sale (books): proceeds less the cost removed from the asset account less depreciation not tracked here
    sales.forEach(s => { s.plBook = s.proceeds - s.cost; });
    if (!assets.length) notes.push('No fixed-asset ledgers (group Fixed Assets) were found in Tally. Depreciation cannot be worked out.');
    if (sales.some(s => s.noProceeds)) notes.push('A sale or write-off was found on an asset ledger but no sale amount was credited in the same voucher. Sale value is taken as nil. If the asset was sold, pass the sale entry as Bank Dr, Asset account Cr (and gain or loss to P&L).');
    if (blocks.some(b => b.fromBooks)) notes.push('The opening written down value for the Income-tax block is taken from the opening balances in Tally. If last year\'s Annexure A shows a different figure, type it in the block table (Set-up).');
    if (accum.length) notes.push('Accumulated depreciation ledgers found (' + accum.map(a => a.name).join(', ') + '). Net block = assets less these balances.');
    return { rows, blocks, adds, sales, T, notes, basis, taxRate, halfDays, accum, days: nDays, IT_BLOCKS, from, to };
  }

  // ====================================================================== GSTR-2B
  const normInv = (s, o) => { let x = String(s == null ? '' : s).toUpperCase().replace(/[^A-Z0-9]/g, ''); if (o && o.zeros) x = x.replace(/(^|[A-Z])0+(?=\d)/g, '$1'); return x; };
  const normGstin = g => String(g || '').toUpperCase().replace(/\s+/g, '');
  function parseDate(v) {
    if (v == null || v === '') return '';
    if (typeof v === 'number') { const d = new Date(Date.UTC(1899, 11, 30) + Math.round(v) * 86400000); return d.toISOString().slice(0, 10); }
    const s = String(v).trim();
    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})/); if (m) return m[1] + '-' + m[2] + '-' + m[3];
    m = s.match(/^(\d{1,2})[\/\-. ](\d{1,2})[\/\-. ](\d{2,4})/); if (m) { let y = +m[3]; if (y < 100) y += 2000; return y + '-' + String(m[2]).padStart(2, '0') + '-' + String(m[1]).padStart(2, '0'); }
    m = s.match(/^(\d{1,2})[\/\-. ]([A-Za-z]{3})[a-z]*[\/\-. ](\d{2,4})/); if (m) { const mi = MON.findIndex(x => x.toLowerCase() === m[2].toLowerCase()); if (mi >= 0) { let y = +m[3]; if (y < 100) y += 2000; return y + '-' + String(mi + 1).padStart(2, '0') + '-' + String(m[1]).padStart(2, '0'); } }
    return '';
  }
  const num = v => { if (typeof v === 'number') return v; const x = parseFloat(String(v == null ? '' : v).replace(/[₹,\s]/g, '')); return isFinite(x) ? x : 0; };
  // rows: array of arrays (one sheet) -> 2B records. Finds the header row by the supplier GSTIN heading.
  function from2BSheet(rows, kind) {
    let hi = rows.findIndex(r => r && r.some(c => /gstin of supplier|gstin of the supplier|supplier gstin|^gstin$/i.test(String(c || '').trim())));
    if (hi < 0) return [];
    // the portal sometimes spreads the header over two lines: merge the next line when it holds more column names
    const h1 = rows[hi].map(c => String(c == null ? '' : c).trim());
    const h2 = (rows[hi + 1] || []).map(c => String(c == null ? '' : c).trim());
    const two = h2.filter(Boolean).length > 3 && h2.some(x => /integrated|central|state|tax|value/i.test(x)) && !h2.some(x => /^\d{2}[A-Z0-9]{13}$/.test(x));
    const head = h1.map((x, i) => (two ? ((h2[i] || '') + ' ' + x) : x).trim());
    const ix = rx => head.findIndex(x => rx.test(x));
    const c = {
      gstin: ix(/gstin of supplier|supplier gstin|^gstin/i), name: ix(/trade|legal name|supplier name/i), inv: ix(/invoice number|invoice no|note number|document number|bill of entry number/i), type: ix(/invoice type|note type|document type/i), date: ix(/invoice date|note date|document date|bill of entry date/i),
      val: ix(/invoice value|note value|document value|bill of entry value/i), pos: ix(/place of supply/i), rcm: ix(/reverse charge/i), tx: ix(/taxable value/i), igst: ix(/integrated tax/i), cgst: ix(/central tax/i), sgst: ix(/state\/ut tax|state tax|state\/ut/i), cess: ix(/^cess|cess \(/i), per: ix(/return period|gstr-1.*period|period/i), itc: ix(/itc avail/i)
    };
    const out = [];
    rows.slice(hi + (two ? 2 : 1)).forEach(r => {
      if (!r) return; const g = normGstin(r[c.gstin]); if (!/^\d{2}[A-Z0-9]{13}$/.test(g)) return;
      const inv = String(r[c.inv] == null ? '' : r[c.inv]).trim(); if (!inv) return;
      const t = c.type >= 0 ? String(r[c.type] || '') : '';
      const sign = (/credit/i.test(t) || /^c$/i.test(t)) ? -1 : 1;
      out.push({ gstin: g, name: c.name >= 0 ? String(r[c.name] || '') : '', inv, type: t || (kind || 'Regular'), date: parseDate(c.date >= 0 ? r[c.date] : ''), value: sign * num(r[c.val]), pos: c.pos >= 0 ? String(r[c.pos] || '') : '', rcm: c.rcm >= 0 ? String(r[c.rcm] || '') : '', taxable: sign * num(r[c.tx]), igst: sign * num(r[c.igst]), cgst: sign * num(r[c.cgst]), sgst: sign * num(r[c.sgst]), cess: sign * num(r[c.cess]), period: c.per >= 0 ? String(r[c.per] || '') : '', itc: c.itc >= 0 ? String(r[c.itc] || '') : '', kind: kind || 'B2B' });
    });
    return out;
  }
  // portal JSON (GSTR-2B download): data.docdata.b2b / cdnr
  function from2BJson(j) {
    const out = []; const dd = (j && (j.data && j.data.docdata || j.docdata)) || {};
    const pn = n => num(n);
    (dd.b2b || []).forEach(s => (s.inv || []).forEach(i => {
      const it = i.items || []; const tx = i.txval != null ? pn(i.txval) : sum(it, x => pn(x.txval));
      const g = k => i[k] != null ? pn(i[k]) : sum(it, x => pn(x[k]));
      out.push({ gstin: normGstin(s.ctin), name: s.trdnm || '', inv: String(i.inum || ''), type: 'Regular', date: parseDate(i.dt), value: pn(i.val), pos: String(i.pos || ''), rcm: i.rev || '', taxable: tx, igst: g('igst'), cgst: g('cgst'), sgst: g('sgst'), cess: g('cess'), period: s.supprd || '', itc: i.itcavl || '', kind: 'B2B' });
    }));
    (dd.cdnr || []).forEach(s => (s.nt || []).forEach(i => {
      const it = i.items || []; const sg = /c/i.test(i.typ || i.ntty || 'C') ? -1 : 1; const g = k => i[k] != null ? pn(i[k]) : sum(it, x => pn(x[k]));
      out.push({ gstin: normGstin(s.ctin), name: s.trdnm || '', inv: String(i.ntnum || ''), type: sg < 0 ? 'Credit note' : 'Debit note', date: parseDate(i.dt), value: sg * pn(i.val), pos: String(i.pos || ''), rcm: i.rev || '', taxable: sg * (i.txval != null ? pn(i.txval) : sum(it, x => pn(x.txval))), igst: sg * g('igst'), cgst: sg * g('cgst'), sgst: sg * g('sgst'), cess: sg * g('cess'), period: s.supprd || '', itc: i.itcavl || '', kind: 'CDNR' });
    }));
    return out;
  }

  // purchases in the books: every voucher that carries input GST (or is a purchase / debit note voucher with a supplier that has a GSTIN)
  function booksPurchases(M, per) {
    const out = [];
    M.vouchers.forEach(V => {
      if (V.date < per.from || V.date > per.to) return;
      const base = V.base || V.type;
      if (!/purchase|debit note|journal|payment|credit note|contra|receipt/i.test(base)) return;
      const tax = { igst: 0, cgst: 0, sgst: 0, cess: 0 }; let any = false, taxable = 0, partyAmt = 0;
      V.lines.forEach(l => {
        const L = M.ledgers[l.ledger];
        if (L.cls === 'tax' && L.gst === 'input') { const t = /IGST/i.test(L.name) ? 'igst' : /CGST/i.test(L.name) ? 'cgst' : /SGST|UTGST/i.test(L.name) ? 'sgst' : /CESS/i.test(L.name) ? 'cess' : ''; if (t) { tax[t] += l.amt; any = true; } }
      });
      if (!any) return;
      let party = V.party && M.ledgers[V.party] && M.ledgers[V.party].cls === 'creditor' ? V.party : (V.lines.find(l => M.ledgers[l.ledger].cls === 'creditor') || {}).ledger;
      if (!party && V.party && M.ledgers[V.party] && M.ledgers[V.party].gstin && !/^(bank|cash)$/.test(M.ledgers[V.party].cls)) party = V.party;
      if (!party) return;
      const PL = M.ledgers[party];
      V.lines.forEach(l => { const L = M.ledgers[l.ledger]; if (l.ledger === party) { partyAmt += -l.amt; return; } if (l.amt < 0 && /\b(tds|tcs)\b/i.test(L.name) && (L.cls === 'tax' || L.gst === 'tds')) { partyAmt += -l.amt; return; } if (L.cls === 'tax' || L.cls === 'bank' || L.cls === 'cash' || L.cls === 'creditor' || L.cls === 'debtor') return; taxable += l.amt; });
      out.push({ key: V.key, vtype: V.type, vno: V.no, inv: (V.ref || '').trim() || String(V.no || ''), noRef: !(V.ref || '').trim(), date: V.date, party, gstin: normGstin(PL.gstin), state: PL.state, taxable: taxable, igst: tax.igst, cgst: tax.cgst, sgst: tax.sgst, cess: tax.cess, value: Math.abs(partyAmt) || (taxable + tax.igst + tax.cgst + tax.sgst + tax.cess), narr: V.narr || '' });
    });
    return out;
  }

  function rec2b(M, per, recs, S) {
    const o = (S && S.rec2b) || {};
    const tol = o.tol != null && o.tol !== '' ? +o.tol : 1;
    const nopt = { zeros: !!o.zeros };
    const inPer = d => !d || (d >= per.from && d <= per.to);
    const bk = booksPurchases(M, per);
    const gb = (o.allRows ? recs : recs.filter(r => inPer(r.date)));
    bk.forEach(b => { b.n = normInv(b.inv, nopt); });
    gb.forEach(r => { r.n = normInv(r.inv, nopt); });
    const used = new Set(), res = [];
    const byG = {}; gb.forEach((r, i) => { r.i = i; (byG[r.gstin + '|' + r.n] = byG[r.gstin + '|' + r.n] || []).push(r); });
    const diffTxt = (b, r) => {
      const d = [];
      const df = (lab, x, y) => { const z = r2(x - y); if (Math.abs(z) > tol) d.push(lab + ' differs by ' + fmt(Math.abs(z)) + ' (books ' + fmt(x) + ', 2B ' + fmt(y) + ')'); };
      if (b.date && r.date && b.date !== r.date) d.push('invoice date differs (books ' + dmy(b.date) + ', 2B ' + dmy(r.date) + ')');
      df('Taxable value', b.taxable, r.taxable); df('IGST', b.igst, r.igst); df('CGST', b.cgst, r.cgst); df('SGST', b.sgst, r.sgst); if (b.cess || r.cess) df('Cess', b.cess, r.cess);
      df('Invoice value', b.value, r.value);
      return d;
    };
    const fmt = v => Math.round(v).toLocaleString('en-IN');
    const mk = (b, r, status, remark, extra) => Object.assign({ status, remark, gstin: (b || r).gstin, party: b ? b.party : (r.name || ''), name2b: r ? r.name : '', invBooks: b ? b.inv : '', inv2b: r ? r.inv : '', dateBooks: b ? b.date : '', date2b: r ? r.date : '', valueBooks: b ? b.value : null, value2b: r ? r.value : null, taxBooks: b ? b.taxable : null, tax2b: r ? r.taxable : null, igstB: b ? b.igst : null, igst2: r ? r.igst : null, cgstB: b ? b.cgst : null, cgst2: r ? r.cgst : null, sgstB: b ? b.sgst : null, sgst2: r ? r.sgst : null, vch: b ? b.vtype + ' ' + b.vno : '', itc2b: r ? r.itc : '', period2b: r ? r.period : '', rcm: r ? r.rcm : '' }, extra || {});
    // pass 1: same GSTIN and same invoice number after removing space, dot, slash, hyphen and the like
    bk.forEach(b => {
      let c = (byG[b.gstin + '|' + b.n] || []).find(r => !used.has(r.i));
      if (b.n === '') c = null;
      if (c) {
        used.add(c.i); const d = diffTxt(b, c);
        res.push(mk(b, c, d.length ? 'Mismatch' : 'Match', d.length ? 'Mismatch: ' + d.join('; ') : (b.inv === c.inv ? 'Match' : 'Match (invoice number written differently: books ' + b.inv + ', 2B ' + c.inv + ')'), { diffs: d.length }));
        b.done = true;
      }
    });
    // pass 2: same supplier, different invoice number but same amounts (and close date)
    bk.filter(b => !b.done).forEach(b => {
      const c = gb.find(r => !used.has(r.i) && r.gstin === b.gstin && Math.abs(r.taxable - b.taxable) <= tol && Math.abs((r.igst + r.cgst + r.sgst) - (b.igst + b.cgst + b.sgst)) <= tol && (!r.date || !b.date || Math.abs(daysBetween(r.date, b.date)) <= 45));
      if (c) { used.add(c.i); b.done = true; res.push(mk(b, c, 'Mismatch', 'Mismatch: invoice number differs (books ' + b.inv + ', 2B ' + c.inv + ') but supplier, value and tax agree', { diffs: 1 })); }
    });
    // pass 3: same invoice number, different GSTIN
    bk.filter(b => !b.done).forEach(b => {
      if (b.n === '') return;
      const c = gb.find(r => !used.has(r.i) && r.n === b.n && Math.abs(r.taxable - b.taxable) <= tol);
      if (c) { used.add(c.i); b.done = true; res.push(mk(b, c, 'Mismatch', 'Mismatch: GSTIN differs (books ' + (b.gstin || 'none') + ', 2B ' + c.gstin + ')', { diffs: 1 })); }
    });
    bk.filter(b => !b.done).forEach(b => res.push(mk(b, null, 'Only in books', b.gstin ? 'In books, not in GSTR-2B (supplier has not filed, or invoice number is different): ITC at risk' + (b.noRef ? '. The supplier invoice number is not entered in Tally (voucher number ' + b.inv + ' shown): enter it in the Reference field' : '') : 'In books, supplier has no GSTIN in Tally (unregistered or GSTIN missing)', { atRisk: b.igst + b.cgst + b.sgst })));
    gb.filter(r => !used.has(r.i)).forEach(r => res.push(mk(null, r, 'Only in 2B', 'In GSTR-2B, not in books: enter this purchase in Tally to claim the credit', { unbooked: r.igst + r.cgst + r.sgst })));
    // flag duplicates in books
    const seen = {}; bk.forEach(b => { const k = b.gstin + '|' + b.n; if (b.n) { if (seen[k]) { const x = res.find(z => z.vch === b.vtype + ' ' + b.vno && z.invBooks === b.inv); if (x) x.remark += ' [duplicate invoice number in books]'; } seen[k] = 1; } });
    res.sort((a, b) => (a.status === b.status ? 0 : ord(a.status) - ord(b.status)) || ((a.dateBooks || a.date2b) < (b.dateBooks || b.date2b) ? -1 : 1));
    function ord(s) { return ({ Mismatch: 0, 'Only in books': 1, 'Only in 2B': 2, Match: 3 })[s]; }
    const cnt = k => res.filter(x => x.status === k).length;
    const T = {
      books: bk.length, gb: gb.length, match: cnt('Match'), mismatch: cnt('Mismatch'), onlyBooks: cnt('Only in books'), only2B: cnt('Only in 2B'),
      itcBooks: sum(bk, b => b.igst + b.cgst + b.sgst), itc2b: sum(gb, r => r.igst + r.cgst + r.sgst),
      itcMatched: sum(res.filter(x => x.status === 'Match'), x => (x.igstB + x.cgstB + x.sgstB)),
      atRisk: sum(res.filter(x => x.status === 'Only in books'), x => x.atRisk), unbooked: sum(res.filter(x => x.status === 'Only in 2B'), x => x.unbooked),
      mmDiff: sum(res.filter(x => x.status === 'Mismatch'), x => ((x.igstB || 0) + (x.cgstB || 0) + (x.sgstB || 0)) - ((x.igst2 || 0) + (x.cgst2 || 0) + (x.sgst2 || 0)))
    };
    const sup = {};
    res.forEach(x => { const k = x.gstin || x.party; const s = sup[k] = sup[k] || { gstin: x.gstin, party: x.party || x.name2b, n: 0, match: 0, mismatch: 0, onlyBooks: 0, only2B: 0, itcBooks: 0, itc2b: 0 }; s.n++; if (x.status === 'Match') s.match++; else if (x.status === 'Mismatch') s.mismatch++; else if (x.status === 'Only in books') s.onlyBooks++; else s.only2B++; s.itcBooks += (x.igstB || 0) + (x.cgstB || 0) + (x.sgstB || 0); s.itc2b += (x.igst2 || 0) + (x.cgst2 || 0) + (x.sgst2 || 0); });
    // ITC as per the books ledgers for the period (input GST ledgers)
    const itcLedger = {}; M.vouchers.forEach(V => { if (V.date < per.from || V.date > per.to) return; V.lines.forEach(l => { const L = M.ledgers[l.ledger]; if (L.cls === 'tax' && L.gst === 'input') { const t = /IGST/i.test(L.name) ? 'IGST' : /CGST/i.test(L.name) ? 'CGST' : /SGST|UTGST/i.test(L.name) ? 'SGST' : 'Other'; itcLedger[t] = (itcLedger[t] || 0) + l.amt; } }); });
    return { rows: res, T, suppliers: Object.values(sup).sort((a, b) => (b.onlyBooks + b.mismatch + b.only2B) - (a.onlyBooks + a.mismatch + a.only2B)), books: bk, gb, itcLedger };
  }

  // ====================================================================== PF / ESIC / PT (clause 20(b), 26 and 36(1)(va) / 43B(b) of Form 3CD)
  const FUND_RX = /\b(pf|epf|provident fund|ppf|esi|esic|e\.s\.i|employee'?s? state insurance|professional tax|\bp\.?t\.?\b|labou?r welfare|lwf|gratuity|superannuation)\b/i;
  function fundOf(n) { const s = String(n); return /\b(esi|esic|e\.s\.i|employee'?s? state insurance)\b/i.test(s) ? 'ESIC' : /professional tax|\bp\.?t\.?\b/i.test(s) ? 'Professional tax' : /labou?r welfare|lwf/i.test(s) ? 'Labour welfare fund' : /gratuity/i.test(s) ? 'Gratuity' : /superannuation/i.test(s) ? 'Superannuation' : 'Provident fund'; }
  function pfEsic(M, per, S) {
    const from = per.from, to = per.to, P1 = addD(to, 1);
    const fyEnd = per.to;
    const liab = Object.values(M.ledgers).filter(L => FUND_RX.test(L.name) && L.cls !== 'bank' && L.cls !== 'cash' && !/^(iexp|dexp|purchase|sales)$/.test(L.cls));
    const exp = Object.values(M.ledgers).filter(L => FUND_RX.test(L.name) && /^(iexp|dexp)$/.test(L.cls));
    const liabSet = new Set(liab.map(l => l.name)), expSet = new Set(exp.map(l => l.name));
    const accr = [];      // month accruals
    const pays = [];
    M.vouchers.forEach(V => {
      const ls = V.lines.filter(l => liabSet.has(l.ledger)); if (!ls.length) return;
      V.lines.forEach(l => { if (l.amt > 0 && !liabSet.has(l.ledger) && !expSet.has(l.ledger)) { } });
      const cr = sum(ls.filter(l => l.amt < 0), l => -l.amt), dr = sum(ls.filter(l => l.amt > 0), l => l.amt);
      const payBank = V.lines.some(l => M.ledgers[l.ledger].cls === 'bank' || M.ledgers[l.ledger].cls === 'cash');
      if (cr > 0 && !payBank) {
        // accrual: employer part = PF / ESIC expense ledger debited in the same voucher; the rest is deducted from employees
        const er = sum(V.lines.filter(l => expSet.has(l.ledger) && l.amt > 0), l => l.amt);
        ls.filter(l => l.amt < 0).forEach(l => {
          const f = fundOf(l.ledger), own = -l.amt;
          let employer = 0, employee = own;
          const hasEr = /employer|\ber\b|company'?s? contribution/i.test(l.ledger), hasEe = /employee|\bee\b|member|deduct/i.test(l.ledger);
          if (hasEr && !hasEe) { employer = own; employee = 0; }
          else if (hasEe && !hasEr) { employee = own; employer = 0; }
          else if (er > 0) { const share = sum(ls.filter(x => x.amt < 0), x => -x.amt); const e1 = Math.min(own, er * own / share); employer = e1; employee = own - e1; }
          accr.push({ date: V.date, month: V.date.slice(0, 7), fund: f, ledger: l.ledger, employee, employer, vch: V.type + ' ' + V.no, narr: V.narr || '' });
        });
      }
      if (dr > 0 && payBank) ls.filter(l => l.amt > 0).forEach(l => pays.push({ date: V.date, fund: fundOf(l.ledger), ledger: l.ledger, amt: l.amt, vch: V.type + ' ' + V.no, narr: V.narr || '' }));
    });
    // employer-only expense booked straight to bank (no payable ledger)
    const rows = [];
    const funds = Array.from(new Set(accr.map(a => a.fund).concat(pays.map(p => p.fund))));
    const dueDay = f => f === 'Professional tax' ? 0 : 15;     // PF and ESIC: 15th of the next month
    funds.forEach(f => {
      const months = Array.from(new Set(accr.filter(a => a.fund === f && a.date >= from && a.date <= to).map(a => a.month))).sort();
      const pool = pays.filter(p => p.fund === f).sort((a, b) => a.date < b.date ? -1 : 1).map(p => ({ date: p.date, left: p.amt, vch: p.vch }));
      // opening liability (paid first): the opening balance of the payable ledgers
      let openLiab = -sum(liab.filter(L => fundOf(L.name) === f), L => E.balanceAt(M, L, from));
      if (openLiab > 0.5) { for (const p of pool) { if (p.date < from) continue; const take = Math.min(p.left, openLiab); p.left -= take; openLiab -= take; if (openLiab <= 0.5) break; } }
      months.forEach(m => {
        const a = accr.filter(x => x.fund === f && x.month === m);
        const emp = sum(a, x => x.employee), er = sum(a, x => x.employer);
        const y = +m.slice(0, 4), mo = +m.slice(5, 7), ny = mo === 12 ? y + 1 : y, nm = mo === 12 ? 1 : mo + 1;
        const due = f === 'Professional tax' ? (ny + '-' + String(nm).padStart(2, '0') + '-' + '30') : (ny + '-' + String(nm).padStart(2, '0') + '-15');
        let need = emp + er, paidAmt = 0, lastDate = '', paidLate = 0, lastVch = '';
        for (const p of pool) { if (need <= 0.5) break; if (p.left <= 0.5) continue; const take = Math.min(p.left, need); p.left -= take; need -= take; paidAmt += take; if (!lastDate || p.date > lastDate) { lastDate = p.date; lastVch = p.vch; } if (p.date > due) paidLate += take; }
        rows.push({ fund: f, month: m, employee: r2(emp), employer: r2(er), total: r2(emp + er), due, paid: r2(paidAmt), paidOn: lastDate, vch: lastVch, unpaid: r2(Math.max(0, emp + er - paidAmt)), late: r2(paidLate), status: (emp + er - paidAmt > 1) ? 'Not paid' : (paidLate > 1 ? 'Paid late' : 'Paid on time') });
      });
    });
    const T = { employee: sum(rows, r => r.employee), employer: sum(rows, r => r.employer), paid: sum(rows, r => r.paid), unpaid: sum(rows, r => r.unpaid), late: sum(rows, r => r.late) };
    const closing = liab.map(L => ({ ledger: L.name, fund: fundOf(L.name), open: E.balanceAt(M, L, from), close: E.balanceAt(M, L, P1) }));
    return { rows, T, ledgers: liab.map(l => l.name), expLedgers: exp.map(l => l.name), closing, found: liab.length + exp.length > 0 };
  }


  // ====================================================================== read an .xlsx file in the browser (no libraries)
  async function inflateRaw(u8) {
    if (typeof DecompressionStream !== 'undefined') {
      const ds = new DecompressionStream('deflate-raw'); const w = ds.writable.getWriter(); w.write(u8); w.close();
      return new Uint8Array(await new Response(ds.readable).arrayBuffer());
    }
    if (typeof require !== 'undefined') return new Uint8Array(require('zlib').inflateRawSync(Buffer.from(u8)));
    throw new Error('This browser cannot open xlsx files. Save the sheet as CSV and import that.');
  }
  async function unzip(buf) {
    const u8 = new Uint8Array(buf), dv = new DataView(buf);
    let e = u8.length - 22; while (e >= 0 && dv.getUint32(e, true) !== 0x06054b50) e--;
    if (e < 0) throw new Error('Not a valid .xlsx file');
    const n = dv.getUint16(e + 10, true); let p = dv.getUint32(e + 16, true); const files = {};
    for (let i = 0; i < n; i++) {
      const method = dv.getUint16(p + 10, true), csz = dv.getUint32(p + 20, true), nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true), off = dv.getUint32(p + 42, true);
      const name = new TextDecoder().decode(u8.subarray(p + 46, p + 46 + nl)); p += 46 + nl + xl + cl;
      const lnl = dv.getUint16(off + 26, true), lxl = dv.getUint16(off + 28, true), ds = off + 30 + lnl + lxl;
      files[name] = { method, data: u8.subarray(ds, ds + csz) };
    }
    const get = async nm => { const f = files[nm]; if (!f) return null; const d = f.method === 0 ? f.data : await inflateRaw(f.data); return new TextDecoder('utf-8').decode(d); };
    return { get, names: Object.keys(files) };
  }
  const unx = s => String(s).replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&#(\d+);/g, (m, d) => String.fromCharCode(+d)).replace(/&amp;/g, '&');
  const colIx = ref => { const m = /^([A-Z]+)/.exec(ref); let n = 0; for (const ch of m[1]) n = n * 26 + ch.charCodeAt(0) - 64; return n - 1; };
  async function readXlsx(buf) {
    const z = await unzip(buf);
    const ss = []; const sx = await z.get('xl/sharedStrings.xml');
    if (sx) (sx.match(/<si[ >][\s\S]*?<\/si>|<si\/>/g) || []).forEach(si => { ss.push(unx((si.match(/<t[^>]*>[\s\S]*?<\/t>/g) || []).map(t => t.replace(/<[^>]+>/g, '')).join(''))); });
    const wb = await z.get('xl/workbook.xml'), rel = await z.get('xl/_rels/workbook.xml.rels');
    const rels = {}; (rel.match(/<Relationship [^>]*>/g) || []).forEach(r => { const id = /Id="([^"]+)"/.exec(r), t = /Target="([^"]+)"/.exec(r); if (id && t) rels[id[1]] = t[1]; });
    const out = [];
    for (const m of (wb.match(/<sheet [^>]*>/g) || [])) {
      const nm = unx((/name="([^"]*)"/.exec(m) || [])[1] || ''), rid = (/r:id="([^"]+)"/.exec(m) || [])[1];
      let tgt = rels[rid] || ''; tgt = tgt.replace(/^\//, ''); if (!/^xl\//.test(tgt)) tgt = 'xl/' + tgt;
      const x = await z.get(tgt); if (!x) continue;
      const rows = [];
      (x.match(/<row[ >][\s\S]*?<\/row>/g) || []).forEach(rw => {
        const ri = +((/ r="(\d+)"/.exec(rw) || [])[1] || rows.length + 1) - 1; const arr = rows[ri] = rows[ri] || [];
        (rw.match(/<c [^>]*?(?:\/>|>[\s\S]*?<\/c>)/g) || []).forEach(c => {
          const ref = (/ r="([A-Z]+\d+)"/.exec(c) || [])[1]; if (!ref) return; const t = (/ t="([^"]+)"/.exec(c) || [])[1];
          const v = (/<v>([\s\S]*?)<\/v>/.exec(c) || [])[1]; let val = null;
          if (t === 's') val = ss[+v]; else if (t === 'inlineStr') val = unx(((c.match(/<t[^>]*>[\s\S]*?<\/t>/g) || []).map(q => q.replace(/<[^>]+>/g, '')).join(''))); else if (t === 'str' || t === 'e') val = v == null ? null : unx(v); else if (t === 'b') val = v === '1'; else if (v != null && v !== '') val = parseFloat(v);
          arr[colIx(ref)] = val;
        });
      });
      for (let i = 0; i < rows.length; i++) if (!rows[i]) rows[i] = [];
      out.push({ name: nm, rows });
    }
    return out;
  }
  // a whole GSTR-2B workbook: B2B, B2BA and credit / debit note sheets
  async function read2BFile(file) {
    const nm = (file.name || '').toLowerCase(); let recs = [];
    if (/\.json$/.test(nm)) { recs = from2BJson(JSON.parse(await file.text())); }
    else if (/\.csv$/.test(nm)) { const t = await file.text(); const rows = t.replace(/^\uFEFF/, '').split(/\r?\n/).map(l => { const o = []; let cur = '', q = false; for (const ch of l) { if (ch === '"') q = !q; else if (ch === ',' && !q) { o.push(cur); cur = ''; } else cur += ch; } o.push(cur); return o; }); recs = from2BSheet(rows, 'B2B'); }
    else {
      const sheets = await readXlsx(await file.arrayBuffer());
      sheets.forEach(sh => { const k = /cdn/i.test(sh.name) ? 'CDNR' : /b2ba/i.test(sh.name) ? 'B2BA' : /b2b/i.test(sh.name) ? 'B2B' : ''; if (!k) return; recs = recs.concat(from2BSheet(sh.rows, k)); });
      if (!recs.length) sheets.forEach(sh => { recs = recs.concat(from2BSheet(sh.rows, 'B2B')); });
    }
    return recs;
  }

  const api = { readXlsx, read2BFile, dep, rec2b, from2BSheet, from2BJson, booksPurchases, normInv, parseDate, pfEsic, IT_BLOCKS, lifeFor, blockFor, dmy, r2, addD, daysBetween };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.TallyStat2 = api;
})(this);
