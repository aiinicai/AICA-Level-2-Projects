/* Tally Business Dashboard - analytics engine.
   Pure JavaScript, no libraries, works offline.  Runs in the browser and in node (for testing).
   Sign convention inside the engine: amount > 0 = Debit, amount < 0 = Credit. */
(function (root) {
  'use strict';

  // ------------------------------------------------------------ utilities
  function parseCSV(text) {
    if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
    const rows = []; let row = []; let f = ''; let q = false; let i = 0; const n = text.length;
    while (i < n) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { f += '"'; i += 2; continue; } q = false; i++; continue; }
        f += c; i++; continue;
      }
      if (c === '"') { q = true; i++; continue; }
      if (c === ',') { row.push(f); f = ''; i++; continue; }
      if (c === '\r') { i++; continue; }
      if (c === '\n') { row.push(f); rows.push(row); row = []; f = ''; i++; continue; }
      f += c; i++;
    }
    if (f !== '' || row.length) { row.push(f); rows.push(row); }
    if (!rows.length) return [];
    const head = rows[0];
    const out = [];
    for (let r = 1; r < rows.length; r++) {
      if (rows[r].length === 1 && rows[r][0] === '') continue;
      const o = {};
      for (let k = 0; k < head.length; k++) o[head[k]] = rows[r][k] === undefined ? '' : rows[r][k];
      out.push(o);
    }
    return out;
  }
  const num = s => { const v = parseFloat(s); return isFinite(v) ? v : 0; };
  const r2 = v => Math.round((v + 0) * 100) / 100 + 0;
  function dnum(iso) { const p = iso.split('-'); return Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000; }
  function addDays(iso, d) { const t = new Date((dnum(iso) + d) * 86400000); return t.toISOString().slice(0, 10); }
  const daysBetween = (a, b) => dnum(b) - dnum(a);
  const sum = (arr, f) => arr.reduce((s, x) => s + (f ? f(x) : x), 0);
  function bump(obj, key, v) { obj[key] = (obj[key] || 0) + v; }
  function bump2(obj, k1, k2, v) { (obj[k1] = obj[k1] || {}); obj[k1][k2] = (obj[k1][k2] || 0) + v; }
  function monthKey(iso) { return iso.slice(0, 7); }
  function fyOf(iso, startMonth) {
    const y = +iso.slice(0, 4), m = +iso.slice(5, 7);
    const fy = m >= startMonth ? y : y - 1;
    const pad = x => String(x).padStart(2, '0');
    const from = fy + '-' + pad(startMonth) + '-01';
    const to = addDays((fy + 1) + '-' + pad(startMonth) + '-01', -1);
    return { label: 'FY ' + fy + '-' + String(fy + 1).slice(2), from, to };
  }

  // ------------------------------------------------------------ ledger classes
  const RESERVED_CLASS = {
    'Sales Accounts': 'sales', 'Purchase Accounts': 'purchase', 'Direct Expenses': 'dexp', 'Indirect Expenses': 'iexp',
    'Direct Incomes': 'dinc', 'Indirect Incomes': 'iinc', 'Sundry Debtors': 'debtor', 'Sundry Creditors': 'creditor',
    'Bank Accounts': 'bank', 'Bank OD A/c': 'bank', 'Cash-in-Hand': 'cash', 'Duties & Taxes': 'tax', 'Stock-in-Hand': 'stock',
    'Fixed Assets': 'fa', 'Secured Loans': 'loan', 'Unsecured Loans': 'loan', 'Loans (Liability)': 'loan',
    'Capital Account': 'capital', 'Reserves & Surplus': 'capital', 'Investments': 'invest',
    'Loans & Advances (Asset)': 'advance', 'Deposits (Asset)': 'advance', 'Provisions': 'provision',
    'Current Liabilities': 'otherliab', 'Current Assets': 'otherasset', 'Suspense A/c': 'other', 'Branch / Divisions': 'other',
    'Misc. Expenses (ASSET)': 'otherasset'
  };
  const RESERVED_LC = {}; Object.keys(RESERVED_CLASS).forEach(k => { RESERVED_LC[k.toLowerCase()] = RESERVED_CLASS[k]; });
  const PL = { sales: 1, purchase: 1, dexp: 1, iexp: 1, dinc: 1, iinc: 1 };
  const EXPENSE = { purchase: 1, dexp: 1, iexp: 1 };

  function ledgerClass(l) {
    let c = RESERVED_CLASS[l.ReservedGroup] || RESERVED_CLASS[l.PrimaryGroup];
    if (!c || c === 'otherasset' || c === 'otherliab') {
      // a group renamed in this company (e.g. "Stock-in-hand"): match the path case-insensitively, deepest first
      const segs = String(l.GroupPath || '').split('>').map(x => x.trim().toLowerCase()).reverse();
      if (l.ParentGroup) segs.unshift(String(l.ParentGroup).toLowerCase());
      for (const sgm of segs) { const k = RESERVED_LC[sgm]; if (k && k !== 'otherasset' && k !== 'otherliab') { c = k; break; } }
    }
    if (!c) {
      if (l.Nature === 'Income') c = 'iinc';
      else if (l.Nature === 'Expense') c = 'iexp';
      else if (/profit\s*&\s*loss/i.test(l.LedgerName)) c = 'pl';
      else c = 'other';
    }
    return c;
  }
  function gstKind(name) {
    if (/\b(tds|tcs)\b/i.test(name)) return 'tds';
    if (!/gst|cgst|sgst|igst|utgst|cess/i.test(name)) return '';
    if (/input|itc|receivable|credit/i.test(name)) return 'input';
    if (/output|payable|liabilit/i.test(name)) return 'output';
    return 'gst';
  }
  function gstType(name) {
    const m = /(CGST|SGST|UTGST|IGST|CESS)/i.exec(name);
    return m ? m[1].toUpperCase() : 'GST';
  }

  // ------------------------------------------------------------ default mappings
  const SALES_TYPES = ['Contract Receipts', 'Material Sales'];
  function autoSalesType(name) {
    return /contract|work|service|labou?r|r\.?\s?a\.?\s*bill|running|erection|installation|civil|job/i.test(name) ? 'Contract Receipts' : 'Material Sales';
  }
  const HEADS = ['Purchase / Material', 'Contractor & Sub-contract', 'Labour & Wages', 'Staff Salary', 'Machinery, Power & Fuel',
    'Repairs & Maintenance', 'Freight & Transport', 'Rent', 'Site Expenses', 'Finance Cost', 'Depreciation',
    'Professional Fees', 'Admin & Office', 'Selling & Marketing', 'Other Direct Expenses', 'Other Expenses'];
  function autoHead(name, cls) {
    const n = name.toLowerCase();
    if (cls === 'purchase') return 'Purchase / Material';
    if (/sub[\s-]?contract|contractor|job\s?work|piece\s?rate|labour contract/.test(n)) return 'Contractor & Sub-contract';
    if (/salar|bonus|staff|director.*remun|remuneration|pf\b|esi\b|gratuity/.test(n) && !/labou?r|mazdoor/.test(n)) return 'Staff Salary';
    if (/wage|labou?r|mazdoor|majdoor/.test(n)) return 'Labour & Wages';
    if (/machine|hire|power|fuel|diesel|petrol|electric|generator|jcb|crane/.test(n)) return /repair|mainten/.test(n) ? 'Repairs & Maintenance' : 'Machinery, Power & Fuel';
    if (/repair|mainten/.test(n)) return 'Repairs & Maintenance';
    if (/freight|transport|cartage|carriage|loading|unloading|vehicle running/.test(n)) return 'Freight & Transport';
    if (/\brent\b|lease/.test(n)) return 'Rent';
    if (/site|camp|security|watch/.test(n)) return 'Site Expenses';
    if (/interest|bank charge|finance|processing fee|loan charge/.test(n)) return 'Finance Cost';
    if (/depreciation|amorti/.test(n)) return 'Depreciation';
    if (/legal|professional|consult|audit|account/.test(n)) return 'Professional Fees';
    if (/advert|marketing|commission|discount allowed|business promotion|sales promotion|freight outward/.test(n)) return 'Selling & Marketing';
    if (/office|printing|stationery|telephone|mobile|internet|travel|conveyance|insurance|general|misc|welfare|postage|courier|fees|rates/.test(n)) return 'Admin & Office';
    if (cls === 'dexp') return 'Other Direct Expenses';
    return 'Other Expenses';
  }
  const SITE_WORDS = /\b(site|project|proj|work\s?order|contract|unit|branch|plant)\b/i;
  function autoSiteFromText(name) {
    let m = /^(?:site|project)\s*[:\-]?\s*(.+)$/i.exec(name);
    if (m) return m[1].trim();
    m = /\b(?:site|project)\s*[:\-]\s*(.+)$/i.exec(name);
    if (m) return m[1].trim();
    m = /\((?:site|project)?\s*:?\s*([^()]+)\)\s*$/i.exec(name);
    if (m && SITE_WORDS.test(name)) return m[1].trim();
    return '';
  }

  // ------------------------------------------------------------ model
  function buildModel(t) {
    const comp = (t.Company && t.Company[0]) || {};
    const M = {
      company: comp.Company || '', extractFrom: comp.FromDate || '', extractTo: comp.ToDate || '',
      booksFrom: comp.BooksFrom || '', extractedAt: comp.ExtractedAt || '',
      ledgers: {}, vouchers: [], byKey: {}, groups: {}, costCentres: (t.CostCentres || []).map(r => r.CostCentre)
    };
    (t.Groups || []).forEach(g => { M.groups[g.GroupName] = g; });
    (t.Ledgers || []).forEach(l => {
      const L = {
        name: l.LedgerName, parent: l.ParentGroup, primary: l.PrimaryGroup, reserved: l.ReservedGroup, nature: l.Nature,
        gp: l.AffectsGrossProfit === 'Yes', open: num(l.OpeningBalance), close: num(l.ClosingBalance), gstin: l.GSTIN || '', state: l.State || '', msme: l.MSME || '', pan: l.PAN || '',
        entries: []
      };
      L.cls = ledgerClass(l);
      L.gst = L.cls === 'tax' ? gstKind(L.name) : '';
      M.ledgers[L.name] = L;
    });
    (t.Vouchers || []).forEach(v => {
      const V = { key: v.VoucherKey, date: v.Date, type: v.VoucherType, base: v.BaseType, no: v.VoucherNumber, ref: v.Reference,
        party: v.PartyLedger, narr: v.Narration, lines: [] };
      M.byKey[V.key] = V; M.vouchers.push(V);
    });
    const lineIdx = {};
    (t.LedgerEntries || []).forEach((e, i) => {
      let V = M.byKey[e.VoucherKey];
      if (!V) { V = { key: e.VoucherKey, date: e.Date, type: e.VoucherType, base: e.BaseType, no: e.VoucherNumber, party: e.PartyLedger, narr: '', lines: [] }; M.byKey[V.key] = V; M.vouchers.push(V); }
      const ln = { ledger: e.LedgerName, amt: num(e.Amount), lineNo: e.LineNo ? +e.LineNo : (V.lines.length + 1), cc: [], bills: [] };
      V.lines.push(ln);
      lineIdx[V.key + '|' + ln.lineNo] = ln;
      if (!M.ledgers[ln.ledger]) {
        M.ledgers[ln.ledger] = { name: ln.ledger, parent: '', primary: '', reserved: '', nature: '', open: 0, close: 0, cls: 'other', gst: '', entries: [] };
      }
    });
    (t.CostAllocations || []).forEach(c => {
      const ln = lineIdx[c.VoucherKey + '|' + c.LineNo];
      if (ln) ln.cc.push({ cc: c.CostCentre, cat: c.CostCategory, amt: num(c.Amount) });
    });
    (t.BillAllocations || []).forEach(b => {
      const ln = lineIdx[b.VoucherKey + '|' + b.LineNo];
      if (ln) ln.bills.push({ name: b.BillName, type: b.BillType, amt: num(b.Amount) });
    });
    M.vouchers.sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
    M.vouchers.forEach(V => {
      V.hasCB = V.lines.some(l => { const c = M.ledgers[l.ledger].cls; return c === 'bank' || c === 'cash'; });
      V.lines.forEach(l => M.ledgers[l.ledger].entries.push({ v: V, l }));
    });
    // ---- ledgers whose group is not recognised as income / expense (custom group names): use the group's nature,
    // and find sales ledgers by how they are used (credited when a customer is debited)
    const NOCHG = { debtor: 1, creditor: 1, bank: 1, cash: 1, tax: 1, stock: 1, pl: 1 };
    const SALESISH = /contract|sales|work\s*done|r\.?\s?a\.?\s*bill|running\s*bill|turnover|revenue/i;
    const NOTSALES = /interest|discount|scrap|commission|rent|misc|dividend|profit on|gain|refund|insurance claim|written back|round/i;
    M.autoSales = [];
    Object.values(M.ledgers).forEach(L => {
      if (PL[L.cls] || NOCHG[L.cls]) return;
      if (L.nature === 'Income') { L.cls = SALESISH.test(L.name + ' ' + L.parent) && !NOTSALES.test(L.name) ? 'sales' : (L.gp ? 'dinc' : 'iinc'); L.auto = 'group nature'; }
      else if (L.nature === 'Expense') { L.cls = L.gp ? 'dexp' : 'iexp'; L.auto = 'group nature'; }
    });
    Object.values(M.ledgers).forEach(L => {
      if ((L.cls === 'dinc' || L.cls === 'iinc') && /contract\s*(receipt|income|revenue|bill)|work\s*done|r\.?\s?a\.?\s*bill|running\s*bill|turnover/i.test(L.name) && !NOTSALES.test(L.name)) { L.cls = 'sales'; L.auto = 'name'; }
    });
    const cand = {};
    M.vouchers.forEach(V => {
      if (!V.lines.some(l => (M.ledgers[l.ledger].cls === 'debtor' || M.ledgers[l.ledger].cls === 'bank' || M.ledgers[l.ledger].cls === 'cash') && l.amt > 0)) return;
      V.lines.forEach(l => {
        const L = M.ledgers[l.ledger];
        if (l.amt < 0 && (L.cls === 'other' || L.cls === 'otherasset' || L.cls === 'otherliab' || L.cls === 'provision') && SALESISH.test(L.name + ' ' + L.parent) && !NOTSALES.test(L.name)) cand[L.name] = (cand[L.name] || 0) - l.amt;
      });
    });
    if (!Object.values(M.ledgers).some(L => L.cls === 'sales') && !Object.keys(cand).length) {
      // still no sales anywhere: any credit-side account used on customer invoices that is not tax, retention, advance etc.
      M.vouchers.forEach(V => {
        if (!V.lines.some(l => M.ledgers[l.ledger].cls === 'debtor' && l.amt > 0)) return;
        V.lines.forEach(l => { const L = M.ledgers[l.ledger]; if (l.amt < 0 && (L.cls === 'other' || L.cls === 'otherliab' || L.cls === 'otherasset') && !/gst|tax|tds|tcs|retention|advance|deposit|security|round|cess|discount/i.test(L.name)) cand[L.name] = (cand[L.name] || 0) - l.amt; });
      });
    }
    Object.keys(cand).forEach(n => { M.ledgers[n].cls = 'sales'; M.ledgers[n].auto = 'used on customer invoices'; M.autoSales.push({ ledger: n, amount: cand[n], group: M.ledgers[n].parent }); });
    Object.values(M.ledgers).forEach(L => { L.clsAuto = L.cls; });
    M.ccMaintained = (t.CostAllocations || []).length > 0;
    M.stockItems = (t.StockItems || []).map(r => ({ date: r.Date, item: r.Item, parent: r.Parent || '', category: r.Category || '', unit: r.Unit || '', qty: num(r.Qty), value: num(r.Value) })).filter(r => r.date && r.item);
    M.moves = (t.StockMoves || []).map(r => ({ date: r.Date, base: r.BaseType, item: r.Item, qty: num(r.Qty), amt: num(r.Amount) })).filter(r => r.date && r.item);
    M.stock = (t.Stock || []).map(r => ({ date: r.Date, value: num(r.Value) })).filter(r => r.date).sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
    M.minDate = M.vouchers.length ? M.vouchers[0].date : M.extractFrom;
    M.maxDate = M.vouchers.length ? M.vouchers[M.vouchers.length - 1].date : M.extractTo;
    M.ledgerList = Object.keys(M.ledgers).sort();
    return M;
  }

  function balanceAt(M, L, date) { // balance at start of `date` (Dr+)
    let b = L.open;
    for (const e of L.entries) { if (e.v.date >= date) break; b += e.l.amt; }
    return b;
  }

  function fyList(M, startMonth) {
    const out = []; if (!M.extractFrom) return out;
    let f = fyOf(M.extractFrom, startMonth);
    const last = M.maxDate > M.extractTo ? M.maxDate : M.extractTo;
    while (f.from <= last) {
      const cnt = M.vouchers.filter(v => v.date >= f.from && v.date <= f.to).length;
      out.push(Object.assign({ vouchers: cnt }, f));
      f = fyOf(addDays(f.to, 1), startMonth);
    }
    return out;
  }
  function defaultPeriod(M, startMonth) {
    const list = fyList(M, startMonth).filter(f => f.vouchers >= 20);
    if (!list.length) return { from: M.extractFrom, to: M.maxDate };
    const f = list[list.length - 1];
    return { from: f.from < M.extractFrom ? M.extractFrom : f.from, to: f.to, label: f.label };
  }

  // ------------------------------------------------------------ mapping
  function suggestMappings(M) {
    const ledgerSite = {}, partySite = {}, salesType = {}, expenseHead = {};
    M.ledgerList.forEach(n => {
      const L = M.ledgers[n];
      if (L.cls === 'sales') salesType[n] = autoSalesType(n);
      if (EXPENSE[L.cls]) expenseHead[n] = autoHead(n, L.cls);
      if (PL[L.cls] || L.cls === 'debtor' || L.cls === 'creditor') {
        let s = autoSiteFromText(n);
        if (!s && L.parent && !RESERVED_CLASS[L.parent] && SITE_WORDS.test(L.parent)) s = L.parent.replace(/\b(expenses?|sales|purchases?|debtors|creditors|a\/c)\b/ig, '').replace(/\s{2,}/g, ' ').replace(/^[\s\-:]+|[\s\-:]+$/g, '');
        if (s) { if (PL[L.cls]) ledgerSite[n] = s; else partySite[n] = s; }
      }
    });
    return { ledgerSite, partySite, salesType, expenseHead };
  }
  function effectiveMap(M, S) {
    const a = suggestMappings(M);
    const pick = (auto, user) => { const o = Object.assign({}, auto); Object.keys(user || {}).forEach(k => { if (user[k] === '' || user[k] === null) delete o[k]; else o[k] = user[k]; }); return o; };
    return {
      ledgerSite: pick(a.ledgerSite, S.ledgerSite), partySite: pick(a.partySite, S.partySite),
      salesType: pick(a.salesType, S.salesType), expenseHead: pick(a.expenseHead, S.expenseHead)
    };
  }

  // ------------------------------------------------------------ states
  const STATES = [['01', 'Jammu and Kashmir'], ['02', 'Himachal Pradesh'], ['03', 'Punjab'], ['04', 'Chandigarh'], ['05', 'Uttarakhand'], ['06', 'Haryana'], ['07', 'Delhi'],
    ['08', 'Rajasthan'], ['09', 'Uttar Pradesh'], ['10', 'Bihar'], ['11', 'Sikkim'], ['12', 'Arunachal Pradesh'], ['13', 'Nagaland'], ['14', 'Manipur'], ['15', 'Mizoram'],
    ['16', 'Tripura'], ['17', 'Meghalaya'], ['18', 'Assam'], ['19', 'West Bengal'], ['20', 'Jharkhand'], ['21', 'Odisha'], ['22', 'Chhattisgarh'], ['23', 'Madhya Pradesh'],
    ['24', 'Gujarat'], ['26', 'Dadra and Nagar Haveli and Daman and Diu'], ['27', 'Maharashtra'], ['29', 'Karnataka'], ['30', 'Goa'], ['31', 'Lakshadweep'], ['32', 'Kerala'],
    ['33', 'Tamil Nadu'], ['34', 'Puducherry'], ['35', 'Andaman and Nicobar Islands'], ['36', 'Telangana'], ['37', 'Andhra Pradesh'], ['38', 'Ladakh']];
  const STATE_ALIASES = { 'orissa': 'Odisha', 'chattisgarh': 'Chhattisgarh', 'chhatisgarh': 'Chhattisgarh', 'pondicherry': 'Puducherry', 'new delhi': 'Delhi', 'uttaranchal': 'Uttarakhand',
    'jammu & kashmir': 'Jammu and Kashmir', 'j&k': 'Jammu and Kashmir', 'daman and diu': 'Dadra and Nagar Haveli and Daman and Diu', 'dadra and nagar haveli': 'Dadra and Nagar Haveli and Daman and Diu',
    'andaman & nicobar islands': 'Andaman and Nicobar Islands', 'tamilnadu': 'Tamil Nadu', 'madhya pradesh': 'Madhya Pradesh', 'uttar pradesh': 'Uttar Pradesh' };
  const STATE_BY_CODE = {}; STATES.forEach(([c, n]) => { STATE_BY_CODE[c] = n; });
  const STATE_RX = STATES.map(([, n]) => [new RegExp('(^|[^a-z])' + n.toLowerCase().replace(/ and /g, ' (?:and|&) ').replace(/ /g, '\\s*') + '([^a-z]|$)'), n])
    .concat(Object.keys(STATE_ALIASES).map(a => [new RegExp('(^|[^a-z])' + a.replace(/[&]/g, '\\s*&\\s*').replace(/ /g, '\\s*') + '([^a-z]|$)'), STATE_ALIASES[a]]));
  function stateName(s) {
    s = String(s || '').trim(); if (!s) return '';
    const l = s.toLowerCase().replace(/\s+/g, ' ');
    if (l === 'not applicable' || l === 'any' || l === '-') return '';
    for (const [, n] of STATES) if (n.toLowerCase() === l) return n;
    if (STATE_ALIASES[l]) return STATE_ALIASES[l];
    return stateOfText(s) || s;
  }
  function stateOfText(t) {
    const l = String(t || '').toLowerCase(); if (!l) return '';
    for (const [rx, n] of STATE_RX) if (rx.test(l)) return n;
    return '';
  }
  function stateFromGSTIN(g) { g = String(g || '').trim(); return /^\d{2}[A-Z0-9]{13}$/i.test(g) ? (STATE_BY_CODE[g.slice(0, 2)] || '') : ''; }

  // ------------------------------------------------------------ analysis
  const UNALLOC = 'Unallocated (common)';

  function analyse(M, settings) {
    const S = Object.assign({ fyStartMonth: 4, overdueDays: 180, basis: 'auto', apportion: true }, settings || {});
    const per = (S.from && S.to) ? { from: S.from, to: S.to } : defaultPeriod(M, S.fyStartMonth);
    const P0 = per.from < M.extractFrom ? M.extractFrom : per.from, P1 = per.to;
    const days = daysBetween(P0, P1) + 1;
    const OV = S.classOverride || {};
    Object.values(M.ledgers).forEach(L => { L.cls = OV[L.name] === 'sales' ? 'sales' : OV[L.name] === 'notsales' ? 'other' : (L.clsAuto || L.cls); });
    const AGE = (() => { const e = (M.extractedAt || '').slice(0, 10); return e && e < P1 ? e : P1; })();
    const map = effectiveMap(M, S);
    const basis = S.basis === 'auto' ? (M.ccMaintained ? 'cc' : 'ledger') : (S.basis === 'cc' && !M.ccMaintained ? 'ledger' : S.basis);
    const Lg = n => M.ledgers[n];
    const inP = v => v.date >= P0 && v.date <= P1;
    const head = n => map.expenseHead[n] || autoHead(n, Lg(n).cls);
    const stype = n => map.salesType[n] || autoSalesType(n);

    // site split of one line -> [[site, amt], ...]
    function lineSites(V, ln) {
      if (basis === 'cc' && ln.cc.length) {
        const out = []; let used = 0;
        ln.cc.forEach(c => { out.push([c.cc, c.amt]); used += c.amt; });
        const rest = ln.amt - used;
        if (Math.abs(rest) > 0.005) out.push([ledgerSiteOf(V, ln.ledger), rest]);
        return out;
      }
      return [[ledgerSiteOf(V, ln.ledger), ln.amt]];
    }
    function ledgerSiteOf(V, ledger) {
      if (map.ledgerSite[ledger]) return map.ledgerSite[ledger];
      if (V && V.party && map.partySite[V.party]) return map.partySite[V.party];
      if (V) for (const l of V.lines) { const c = Lg(l.ledger).cls; if ((c === 'debtor' || c === 'creditor') && map.partySite[l.ledger]) return map.partySite[l.ledger]; }
      return UNALLOC;
    }
    // dominant site of a voucher (by its P&L lines), for invoices / GST
    function voucherSiteSplit(V, classes) {
      const acc = {}; let tot = 0;
      V.lines.forEach(ln => {
        if (!classes[Lg(ln.ledger).cls]) return;
        lineSites(V, ln).forEach(([s, a]) => { bump(acc, s, Math.abs(a)); tot += Math.abs(a); });
      });
      if (!tot) return null;
      return Object.keys(acc).map(s => [s, acc[s] / tot]);
    }

    function stockAt(d) {
      let v = null;
      for (const r of M.stock) { if (r.date <= d) v = r.value; else break; }
      return v == null ? (M.stock.length ? M.stock[0].value : 0) : v;
    }
    // ---------- P&L by site and head
    function plFor(a, b) {
      const R = { sales: {}, salesType: {}, salesLedger: {}, otherInc: {}, exp: {}, expLedger: {}, bySite: {}, months: {} };
      M.vouchers.forEach(V => {
        if (V.date < a || V.date > b) return;
        V.lines.forEach(ln => {
          const L = Lg(ln.ledger); if (!PL[L.cls]) return;
          lineSites(V, ln).forEach(([site, amt]) => {
            const st = R.bySite[site] = R.bySite[site] || { sales: 0, contract: 0, material: 0, otherInc: 0, exp: 0, heads: {} };
            const mk = monthKey(V.date); const mo = R.months[mk] = R.months[mk] || { sales: 0, exp: 0, otherInc: 0 };
            if (L.cls === 'sales') {
              const v = -amt, t = stype(ln.ledger);
              st.sales += v; if (t === 'Contract Receipts') st.contract += v; else st.material += v;
              bump(R.salesType, t, v); bump(R.salesLedger, ln.ledger, v); mo.sales += v;
            } else if (L.cls === 'dinc' || L.cls === 'iinc') {
              st.otherInc += -amt; bump(R.otherInc, ln.ledger, -amt); mo.otherInc += -amt;
            } else {
              const h = head(ln.ledger);
              st.exp += amt; bump(st.heads, h, amt); bump(R.exp, h, amt); bump(R.expLedger, ln.ledger, amt); mo.exp += amt;
            }
          });
        });
      });
      R.totalSales = sum(Object.values(R.bySite), s => s.sales);
      R.totalOtherInc = sum(Object.values(R.bySite), s => s.otherInc);
      R.totalExp = sum(Object.values(R.bySite), s => s.exp);
      // stock change: item-wise stock values from Tally when kept, else Stock-in-Hand ledgers
      let stockChange = 0, os = 0, cs = 0;
      if (M.stock.length) {
        os = stockAt(addDays(a, -1)); cs = stockAt(b); stockChange = cs - os; R.stockSource = 'items';
      } else {
        Object.values(M.ledgers).forEach(L => { if (L.cls === 'stock') { const o = balanceAt(M, L, a), c = balanceAt(M, L, addDays(b, 1)); os += o; cs += c; stockChange += c - o; } });
        R.stockSource = 'ledgers';
      }
      R.openingStock = os; R.closingStock = cs;
      R.stockChange = stockChange;
      // Tally P&L lines
      R.byClass = {};
      Object.keys(R.expLedger).forEach(n => bump(R.byClass, Lg(n).cls, R.expLedger[n]));
      Object.keys(R.salesLedger).forEach(n => bump(R.byClass, 'sales', R.salesLedger[n]));
      Object.keys(R.otherInc).forEach(n => bump(R.byClass, Lg(n).cls, R.otherInc[n]));
      R.profit = R.totalSales + R.totalOtherInc - R.totalExp + stockChange;
      return R;
    }
    const pl = plFor(P0, P1);
    // previous comparable period
    let prev = null;
    const prevFrom = addDays(P0, -days), prevTo = addDays(P0, -1);
    if (prevFrom >= M.extractFrom || M.vouchers.some(v => v.date >= prevFrom && v.date <= prevTo)) {
      if (prevTo >= M.extractFrom) prev = plFor(prevFrom < M.extractFrom ? M.extractFrom : prevFrom, prevTo);
      if (prev && !prev.totalSales && !prev.totalExp) prev = null;
    }

    // ---------- site P&L with apportionment of common costs
    const siteNames = Object.keys(pl.bySite).filter(s => s !== UNALLOC);
    const turnover = {}; siteNames.forEach(s => { turnover[s] = pl.bySite[s].sales; });
    const totTurn = sum(siteNames, s => Math.max(0, turnover[s]));
    const common = pl.bySite[UNALLOC] || { sales: 0, contract: 0, material: 0, otherInc: 0, exp: 0, heads: {} };
    const canApportion = S.apportion && totTurn > 0;
    const sitePL = [];
    siteNames.forEach(s => {
      const st = pl.bySite[s]; const ratio = canApportion ? Math.max(0, turnover[s]) / totTurn : 0;
      const heads = {}; Object.keys(st.heads).forEach(h => heads[h] = st.heads[h]);
      const apHeads = {}; Object.keys(common.heads).forEach(h => apHeads[h] = common.heads[h] * ratio);
      const apExp = common.exp * ratio, apInc = common.otherInc * ratio, apStock = pl.stockChange * ratio;
      const apSales = common.sales * ratio;
      const totalExp = st.exp + apExp;
      sitePL.push({ site: s, ratio, contract: st.contract, material: st.material, sales: st.sales,
        commonSales: apSales, otherInc: st.otherInc + apInc, directExp: st.exp, apportionedExp: apExp, totalExp, heads, apHeads,
        stock: apStock, profit: st.sales + apSales + st.otherInc + apInc - totalExp + apStock });
    });
    sitePL.sort((a, b) => b.sales - a.sales);
    if (!canApportion && (common.exp || common.sales || common.otherInc || pl.stockChange)) {
      sitePL.push({ site: siteNames.length ? UNALLOC : 'Whole company', ratio: 1, contract: common.contract, material: common.material, sales: common.sales,
        commonSales: 0, otherInc: common.otherInc, directExp: common.exp, apportionedExp: 0, totalExp: common.exp, heads: common.heads, apHeads: {},
        stock: pl.stockChange, profit: common.sales + common.otherInc - common.exp + pl.stockChange });
    }

    // ---------- party analysis (FIFO with bill-wise matching)
    function partyAnalysis(kind) {
      const sgn = kind === 'debtor' ? 1 : -1;
      const billBase = kind === 'debtor' ? { Sales: 1, 'Debit Note': 0 } : { Purchase: 1 };
      const plClasses = kind === 'debtor' ? { sales: 1, dinc: 1, iinc: 1 } : { purchase: 1, dexp: 1, iexp: 1 };
      const parties = [];
      Object.values(M.ledgers).forEach(L => {
        if (L.cls !== kind) return;
        const open = []; let advance = []; // advance = unapplied credits [{date, amt, inP}]
        const apps = []; let snap = null;
        let opening0 = L.open * sgn;
        const partyDefaultSite = map.partySite[L.name] || null;
        if (Math.abs(opening0) > 0.005) {
          const d = addDays(M.extractFrom, -1);
          if (opening0 > 0) open.push({ date: d, amt: opening0, orig: opening0, name: 'Opening balance', site: partyDefaultSite, opening: true });
          else advance.push({ date: d, amt: -opening0 });
        }
        const per = { opening: 0, invoices: 0, otherDr: 0, received: 0, adjusted: 0, closing: 0, grossBilled: 0, netSales: 0,
          appliedPY: 0, appliedCY: 0, wDays: 0, wAmt: 0, siteOpen: {}, siteInv: {}, siteRec: {}, siteClose: {}, txns: [] };
        function takeSnap() {
          snap = open.map(o => Object.assign({}, o));
          snap.adv = sum(advance, a => a.amt);
        }
        function applyCredit(amount, date, inPeriod, isCash, billRefs, V) {
          let rest = amount;
          const applyTo = (it, a) => {
            it.amt -= a; rest -= a;
            const rec = { payDate: date, itemDate: it.date, amt: a, site: it.site || UNALLOC, py: it.date < P0, cash: isCash, inP: inPeriod, opening: !!it.opening };
            apps.push(rec);
          };
          (billRefs || []).forEach(br => {
            if (rest <= 0.005) return;
            const it = open.find(o => o.name === br.name && o.amt > 0.005 && !o.opening);
            if (it) applyTo(it, Math.min(it.amt, br.amt, rest));
          });
          for (const it of open) { if (rest <= 0.005) break; if (it.amt > 0.005) applyTo(it, Math.min(it.amt, rest)); }
          for (let k = open.length - 1; k >= 0; k--) if (open[k].amt <= 0.005) open.splice(k, 1);
          if (rest > 0.005) advance.push({ date, amt: rest, inP: inPeriod });
        }
        let snapped = false;
        for (const e of L.entries) {
          const V = e.v; if (V.date > P1) break;
          if (!snapped && V.date >= P0) { takeSnap(); snapped = true; }
          const x = e.l.amt * sgn;
          const inPeriod = V.date >= P0;
          if (Math.abs(x) < 0.005) continue;
          if (x > 0) {
            const site = (() => { const sp = voucherSiteSplit(V, plClasses); if (!sp) return partyDefaultSite || UNALLOC; sp.sort((a, b) => b[1] - a[1]); return sp[0][0]; })();
            const nb = e.l.bills.find(b => /new/i.test(b.type));
            const it = { date: V.date, amt: x, orig: x, name: nb ? nb.name : (V.type + ' ' + V.no), site, vtype: V.type, vno: V.no };
            // adjust earlier advances first
            let a = x;
            while (a > 0.005 && advance.length) {
              const ad = advance[0]; const use = Math.min(ad.amt, a);
              ad.amt -= use; a -= use;
              apps.push({ payDate: V.date, itemDate: V.date, amt: use, site, py: false, cash: true, inP: inPeriod, fromAdvance: true });
              if (ad.amt <= 0.005) advance.shift();
            }
            it.amt = a;
            if (a > 0.005) open.push(it);
            if (inPeriod) {
              const isBill = !!billBase[V.base] || (kind === 'creditor' && V.lines.some(l => EXPENSE[Lg(l.ledger).cls]) && !V.hasCB);
              if (isBill) { per.invoices += x; bump(per.siteInv, site, x); } else { per.otherDr += x; bump(per.siteInv, site, x); }
              per.grossBilled += isBill ? x : 0;
              per.txns.push({ date: V.date, type: V.type, no: V.no, dr: x, cr: 0, narr: V.narr, site });
            }
          } else {
            const isCash = V.hasCB;
            const refs = e.l.bills.filter(b => /agst/i.test(b.type)).map(b => ({ name: b.name, amt: Math.abs(b.amt) }));
            const before = apps.length;
            applyCredit(-x, V.date, inPeriod, isCash, refs, V);
            if (inPeriod) {
              if (isCash) per.received += -x; else per.adjusted += -x;
              per.txns.push({ date: V.date, type: V.type, no: V.no, dr: 0, cr: -x, narr: V.narr });
            }
            for (let k = before; k < apps.length; k++) { /* recorded */ }
          }
        }
        if (!snapped) takeSnap();
        // net sales / purchase with this party (P&L lines of vouchers where party is involved)
        L.entries.forEach(e => {
          const V = e.v; if (!inP(V)) return;
          V.lines.forEach(ln => { const c = Lg(ln.ledger).cls; if (kind === 'debtor' && c === 'sales') per.netSales += -ln.amt; if (kind === 'creditor' && (c === 'purchase' || ((c === 'dexp' || c === 'iexp') && V.base === 'Purchase'))) per.netSales += ln.amt; });
        });
        // opening & closing
        per.opening = sum(snap, o => o.amt) - snap.adv;
        snap.forEach(o => bump(per.siteOpen, o.site || UNALLOC, o.amt));
        if (snap.adv) bump(per.siteOpen, 'Advance / on account', -snap.adv);
        const advEnd = sum(advance, a => a.amt);
        per.closing = sum(open, o => o.amt) - advEnd;
        open.forEach(o => bump(per.siteClose, o.site || UNALLOC, o.amt));
        if (advEnd) bump(per.siteClose, 'Advance / on account', -advEnd);
        apps.forEach(a => {
          if (!a.inP) return;
          if (a.py) per.appliedPY += a.amt; else per.appliedCY += a.amt;
          bump(per.siteRec, a.fromAdvance ? 'Advance / on account' : a.site, a.amt);
          if (a.cash && !a.fromAdvance) { const d = Math.max(0, daysBetween(a.itemDate, a.payDate)); per.wDays += d * a.amt; per.wAmt += a.amt; }
        });
        // advances received in period that remain unapplied
        per.advanceInPeriod = sum(advance.filter(a => a.inP), a => a.amt);
        per.realDays = per.wAmt ? per.wDays / per.wAmt : null;
        // ageing at P1
        const ag = { b30: 0, b60: 0, b90: 0, b180: 0, over: 0 };
        const overItems = [];
        open.forEach(o => {
          const d = daysBetween(o.date, AGE);
          o.age = d;
          if (d <= 30) ag.b30 += o.amt; else if (d <= 60) ag.b60 += o.amt; else if (d <= 90) ag.b90 += o.amt; else if (d <= S.overdueDays) ag.b180 += o.amt; else { ag.over += o.amt; overItems.push(o); }
        });
        per.ageing = ag; per.overItems = overItems; per.openItems = open;
        per.advEnd = advEnd;
        per.oldest = open.length ? Math.max.apply(null, open.map(o => o.age)) : 0;
        if (Math.abs(per.opening) < 0.005 && Math.abs(per.closing) < 0.005 && !per.txns.length) return;
        const bal = balanceAt(M, L, addDays(P1, 1)) * sgn;
        per.check = r2(bal - per.closing);
        parties.push(Object.assign({ party: L.name, gstin: L.gstin, group: L.parent }, per));
      });
      const T = {
        opening: sum(parties, p => p.opening), invoices: sum(parties, p => p.invoices), otherDr: sum(parties, p => p.otherDr),
        received: sum(parties, p => p.received), adjusted: sum(parties, p => p.adjusted), closing: sum(parties, p => p.closing),
        appliedPY: sum(parties, p => p.appliedPY), appliedCY: sum(parties, p => p.appliedCY), netSales: sum(parties, p => p.netSales),
        grossBilled: sum(parties, p => p.grossBilled), advEnd: sum(parties, p => p.advEnd),
        wDays: sum(parties, p => p.wDays), wAmt: sum(parties, p => p.wAmt)
      };
      T.realDays = T.wAmt ? T.wDays / T.wAmt : null;
      T.turnoverDays = T.grossBilled ? (T.closing / T.grossBilled) * days : null;
      T.ageing = ['b30', 'b60', 'b90', 'b180', 'over'].reduce((o, k) => (o[k] = sum(parties, p => p.ageing[k]), o), {});
      const sites = {};
      parties.forEach(p => {
        ['siteOpen', 'siteInv', 'siteRec', 'siteClose'].forEach(k => Object.keys(p[k]).forEach(s => bump2(sites, s, k, p[k][s])));
      });
      T.sites = Object.keys(sites).map(s => ({ site: s, opening: sites[s].siteOpen || 0, billed: sites[s].siteInv || 0, settled: sites[s].siteRec || 0, closing: sites[s].siteClose || 0 }))
        .sort((a, b) => b.closing - a.closing);
      parties.forEach(p => {
        p.sharePct = T.netSales ? p.netSales / T.netSales * 100 : 0;
        const billedAll = p.invoices + p.otherDr;
        p.receivedPct = billedAll ? p.received / billedAll * 100 : null;
        p.cyCollectedPct = billedAll ? p.appliedCY / billedAll * 100 : null;
        p.over = p.ageing.over;
      });
      const sa = {};
      const bk = d => d <= 30 ? 'b30' : d <= 60 ? 'b60' : d <= 90 ? 'b90' : d <= S.overdueDays ? 'b180' : 'over';
      parties.forEach(p => (p.openItems || []).forEach(o => bump2(sa, o.site || UNALLOC, bk(o.age), o.amt)));
      T.siteAgeing = sa;
      parties.sort((a, b) => b.netSales - a.netSales || b.closing - a.closing);
      return { parties, T };
    }
    const debtors = partyAnalysis('debtor');
    const creditors = partyAnalysis('creditor');
    // contractors = creditors who are paid for contract / sub-contract work (by group name or by what their bills are booked to)
    const contractorSet = {};
    M.vouchers.forEach(V => {
      const hasC = V.lines.some(l => { const L = Lg(l.ledger); return (L.cls === 'dexp' || L.cls === 'iexp' || L.cls === 'purchase') && l.amt > 0 && head(l.ledger) === 'Contractor & Sub-contract'; });
      if (!hasC) return;
      V.lines.forEach(l => { if (Lg(l.ledger).cls === 'creditor' && l.amt < 0) contractorSet[l.ledger] = 1; });
    });
    Object.values(M.ledgers).forEach(L => { if (L.cls === 'creditor' && /contract/i.test((L.parent || '') + ' ' + (L.groupPath || ''))) contractorSet[L.name] = 1; });
    const splitParty = (src, inSet) => {
      const parties = src.parties.filter(p => !!contractorSet[p.party] === inSet);
      const sm = k => sum(parties, p => p[k] || 0), ag = { b30: 0, b60: 0, b90: 0, b180: 0, over: 0 };
      parties.forEach(p => Object.keys(ag).forEach(k => { ag[k] += (p.ageing || {})[k] || 0; }));
      const wA = sum(parties, p => p.wAmt || 0);
      return { parties, T: { opening: sm('opening'), invoices: sm('invoices'), otherDr: sm('otherDr'), received: sm('received'), adjusted: sm('adjusted'), closing: sm('closing'), advEnd: sm('advEnd'), ageing: ag, realDays: wA ? sum(parties, p => p.wDays || 0) / wA : null } };
    };
    const contractors = splitParty(creditors, true), suppliersOnly = splitParty(creditors, false);

    // ---------- cash & bank flow
    const cbLedgers = Object.values(M.ledgers).filter(L => L.cls === 'bank' || L.cls === 'cash').map(L => L.name);
    function cfCategory(cpL, inflow, myCls) {
      const c = cpL.cls;
      if (c === 'debtor') return inflow ? ['Operating', 'Received from customers'] : ['Operating', 'Refunds / advances to customers'];
      if (c === 'creditor') return inflow ? ['Operating', 'Refunds / advances from suppliers'] : ['Operating', contractorSet[cpL.name] ? 'Paid to contractors' : 'Paid to suppliers'];
      if (c === 'sales') return ['Operating', 'Direct sales (' + (myCls === 'cash' ? 'cash' : 'bank') + ')'];
      if (c === 'purchase') return ['Operating', 'Direct purchases'];
      if (c === 'dexp' || c === 'iexp') return ['Operating', 'Expense: ' + head(cpL.name)];
      if (c === 'dinc' || c === 'iinc') return ['Operating', 'Other income'];
      if (c === 'tax') { const g = cpL.gst; if (g === 'tds') return ['Operating', 'TDS / TCS']; if (g) return ['Operating', inflow ? 'GST refund' : 'GST paid']; return ['Operating', 'Other duties & taxes']; }
      if (c === 'provision' || c === 'otherliab') return ['Operating', inflow ? 'Other receipts' : 'Outstanding expenses paid'];
      if (c === 'advance' || c === 'otherasset') return ['Operating', inflow ? 'Advances / deposits recovered' : 'Advances / deposits given'];
      if (c === 'fa') return ['Investing', inflow ? 'Sale of fixed assets' : 'Purchase of fixed assets'];
      if (c === 'invest') return ['Investing', inflow ? 'Investments / FD encashed' : 'Investments / FD made'];
      if (c === 'loan') return ['Financing', inflow ? 'Loans received' : 'Loans repaid'];
      if (c === 'capital') return ['Financing', inflow ? 'Capital introduced' : 'Capital withdrawn / drawings'];
      return ['Operating', 'Other: ' + (cpL.reserved || cpL.parent || cpL.name)];
    }
    const cf = { accounts: {}, rows: [], cats: {} };
    cbLedgers.forEach(n => {
      const L = Lg(n);
      cf.accounts[n] = { name: n, cls: L.cls, opening: balanceAt(M, L, P0), closing: balanceAt(M, L, addDays(P1, 1)), inflow: 0, outflow: 0, cat: {} };
    });
    M.vouchers.forEach(V => {
      if (!inP(V) || !V.hasCB) return;
      V.lines.forEach(ln => {
        const L = Lg(ln.ledger); if (L.cls !== 'bank' && L.cls !== 'cash') return;
        const A = ln.amt; if (Math.abs(A) < 0.005) return;
        const inflow = A > 0;
        const cps = V.lines.filter(o => o !== ln && o.ledger !== ln.ledger && (inflow ? o.amt < 0 : o.amt > 0));
        const tot = sum(cps, o => Math.abs(o.amt));
        const parts = [];
        if (!tot) parts.push([null, Math.abs(A)]);
        else cps.forEach(o => parts.push([o, Math.abs(A) * Math.abs(o.amt) / tot]));
        parts.forEach(([o, amt]) => {
          let grp, cat, cp = o ? o.ledger : '';
          if (!o) { grp = 'Operating'; cat = 'Unclassified'; }
          else {
            const oL = Lg(o.ledger);
            if (oL.cls === 'bank' || oL.cls === 'cash') {
              grp = 'Transfers';
              if (L.cls === 'cash' && oL.cls === 'bank') cat = inflow ? 'Cash withdrawn from bank' : 'Cash deposited in bank';
              else if (L.cls === 'bank' && oL.cls === 'cash') cat = inflow ? 'Cash deposited in bank' : 'Cash withdrawn from bank';
              else cat = 'Transfer between banks';
            } else {[grp, cat] = cfCategory(oL, inflow, L.cls);}
          }
          const acc = cf.accounts[ln.ledger];
          if (inflow) acc.inflow += amt; else acc.outflow += amt;
          bump2(acc.cat, cat, inflow ? 'in' : 'out', amt);
          cf.cats[cat] = grp;
          const party = (o && (Lg(o.ledger).cls === 'debtor' || Lg(o.ledger).cls === 'creditor')) ? o.ledger : (V.party && V.party !== ln.ledger ? V.party : '');
          cf.rows.push({ date: V.date, type: V.type, no: V.no, account: ln.ledger, accCls: L.cls, counter: cp, party, group: grp, category: cat,
            inflow: inflow ? amt : 0, outflow: inflow ? 0 : amt, narr: V.narr, key: V.key });
        });
      });
    });
    const accs = Object.values(cf.accounts);
    cf.total = { opening: sum(accs, a => a.opening), closing: sum(accs, a => a.closing), inflow: sum(accs, a => a.inflow), outflow: sum(accs, a => a.outflow) };
    // receipts & payments excluding transfers between own accounts
    const ext = cf.rows.filter(r => r.group !== 'Transfers');
    const rp = { receipts: {}, payments: {} };
    ext.forEach(r => { if (r.inflow) bump(rp.receipts, r.category, r.inflow); if (r.outflow) bump(rp.payments, r.category, r.outflow); });
    rp.totalReceipts = sum(Object.values(rp.receipts)); rp.totalPayments = sum(Object.values(rp.payments));
    rp.opening = cf.total.opening; rp.closing = cf.total.closing;
    rp.byGroup = {};
    ext.forEach(r => bump2(rp.byGroup, r.group, r.inflow ? 'in' : 'out', r.inflow || r.outflow));
    rp.deposits = sum(cf.rows.filter(r => r.accCls === 'cash' && r.category === 'Cash deposited in bank'), r => r.outflow);
    rp.withdrawals = sum(cf.rows.filter(r => r.accCls === 'cash' && r.category === 'Cash withdrawn from bank'), r => r.inflow);
    rp.months = {};
    ext.forEach(r => { const m = monthKey(r.date); bump2(rp.months, m, 'in', r.inflow); bump2(rp.months, m, 'out', r.outflow); });

    // ---------- cash control
    const cashRows = cf.rows.filter(r => r.accCls === 'cash');
    const cashHeads = {};
    cashRows.forEach(r => { if (r.outflow) bump2(cashHeads, r.category, monthKey(r.date), r.outflow); });
    const cashFlags = [];
    const byDayParty = {};
    cashRows.forEach(r => {
      if (!r.outflow || r.group === 'Transfers') return;
      if (/^Expense: (Finance|Depreciation)/.test(r.category)) return;
      const who = r.party || r.counter;
      const k = r.date + '|' + who; byDayParty[k] = byDayParty[k] || { date: r.date, who, amt: 0, vouchers: [] };
      byDayParty[k].amt += r.outflow; byDayParty[k].vouchers.push(r.type + ' ' + r.no);
    });
    Object.values(byDayParty).forEach(x => { if (x.amt > 10000) cashFlags.push({ rule: 'Cash payment over Rs 10,000 in a day (Sec 40A(3))', date: x.date, who: x.who, amt: x.amt, ref: x.vouchers.join(', ') }); });
    const recDay = {};
    cashRows.forEach(r => { if (r.inflow && r.group !== 'Transfers') { const who = r.party || r.counter; const k = r.date + '|' + who; recDay[k] = recDay[k] || { date: r.date, who, amt: 0, refs: [] }; recDay[k].amt += r.inflow; recDay[k].refs.push(r.type + ' ' + r.no); } });
    Object.values(recDay).forEach(x => { if (x.amt >= 200000) cashFlags.push({ rule: 'Cash receipt of Rs 2 lakh or more (Sec 269ST)', date: x.date, who: x.who, amt: x.amt, ref: x.refs.join(', ') }); });
    // negative cash balance days
    cbLedgers.filter(n => Lg(n).cls === 'cash').forEach(n => {
      const L = Lg(n); let b = balanceAt(M, L, P0); let lastDate = null; let flagged = 0;
      L.entries.forEach(e => {
        if (!inP(e.v)) return;
        b += e.l.amt;
        if (b < -0.5 && flagged < 20 && e.v.date !== lastDate) { cashFlags.push({ rule: 'Negative cash balance', date: e.v.date, who: n, amt: b, ref: e.v.type + ' ' + e.v.no }); flagged++; lastDate = e.v.date; }
      });
    });
    cashFlags.sort((a, b) => a.date < b.date ? -1 : 1);
    const cashExpTotal = sum(cashRows.filter(r => /^Expense:/.test(r.category)), r => r.outflow);

    // ---------- GST
    const gst = { sites: {}, types: {}, paidCredit: 0, paidCash: 0, paidOther: 0, rows: [], months: {} };
    const gstSideOf = (L) => {
      if (L.gst === 'input' || L.gst === 'output') return L.gst;
      if (L.gst === 'gst') return (L.close > 0 ? 'input' : 'output');
      return '';
    };
    gst.states = {};
    const gStateOf = (V, site, kind) => {
      let st = stateOfText(site) || stateName((S.siteState || {})[site]); if (st) return st;
      const order = [V.party].concat(V.lines.map(l => l.ledger));
      for (const n of order) { const L = n && M.ledgers[n]; if (L && L.cls === kind) { const x = stateName(L.state) || stateFromGSTIN(L.gstin); if (x) return x; } }
      return 'State not known';
    };
    M.vouchers.forEach(V => {
      if (!inP(V)) return;
      const gl = V.lines.filter(ln => { const L = Lg(ln.ledger); return L.cls === 'tax' && L.gst && L.gst !== 'tds'; });
      if (!gl.length) return;
      const hasInputCr = V.lines.some(ln => { const L = Lg(ln.ledger); return gstSideOf(L) === 'input' && ln.amt < 0; });
      const isSale = V.lines.some(ln => Lg(ln.ledger).cls === 'sales') || V.base === 'Sales' || V.base === 'Credit Note';
      const isPurch = V.lines.some(ln => EXPENSE[Lg(ln.ledger).cls]);
      gl.forEach(ln => {
        const L = Lg(ln.ledger); const side = gstSideOf(L); const typ = gstType(L.name);
        const mk = monthKey(V.date);
        if (side === 'output' && (ln.amt < 0 || isSale)) {
          // tax charged (Cr) or reversed via credit note (Dr on sales/credit note voucher)
          const v = -ln.amt;
          const split = voucherSiteSplit(V, { sales: 1, dinc: 1, iinc: 1 }) || [[ledgerSiteOf(V, ln.ledger), 1]];
          split.forEach(([s, f]) => { bump2(gst.sites, s, 'output', v * f); bump2(gst.states, gStateOf(V, s, 'debtor'), 'output', v * f); });
          bump2(gst.types, typ, 'output', v); bump2(gst.months, mk, 'output', v);
        } else if (side === 'input' && (ln.amt > 0 || isPurch) && !(ln.amt < 0 && V.lines.some(o => gstSideOf(Lg(o.ledger)) === 'output' && o.amt > 0))) {
          const v = ln.amt;
          const split = voucherSiteSplit(V, EXPENSE) || [[ledgerSiteOf(V, ln.ledger), 1]];
          split.forEach(([s, f]) => { bump2(gst.sites, s, 'input', v * f); bump2(gst.states, gStateOf(V, s, 'creditor'), 'input', v * f); });
          bump2(gst.types, typ, 'input', v); bump2(gst.months, mk, 'input', v);
        } else if (side === 'output' && ln.amt > 0) {
          // set-off / payment of liability
          let how = 'other';
          if (V.hasCB) how = 'cash'; else if (hasInputCr) how = 'credit';
          if (how === 'cash') gst.paidCash += ln.amt; else if (how === 'credit') gst.paidCredit += ln.amt; else gst.paidOther += ln.amt;
          bump2(gst.types, typ, how === 'cash' ? 'cash' : how === 'credit' ? 'credit' : 'otherAdj', ln.amt);
          bump2(gst.months, mk, how, ln.amt);
          gst.rows.push({ date: V.date, type: V.type, no: V.no, ledger: L.name, how, amt: ln.amt, narr: V.narr });
        }
      });
      // direct cash payment to a generic GST payable or electronic cash ledger
    });
    const gstSites = Object.keys(gst.sites).map(s => ({ site: s, output: gst.sites[s].output || 0, input: gst.sites[s].input || 0 }));
    gstSites.forEach(r => r.net = r.output - r.input);
    // apportion unallocated input / output to sites by turnover when sites exist
    const posNet = sum(gstSites, r => Math.max(0, r.net));
    gstSites.forEach(r => {
      const share = posNet ? Math.max(0, r.net) / posNet : 0;
      r.paidCredit = gst.paidCredit * share; r.paidCash = gst.paidCash * share; r.share = share;
    });
    gstSites.sort((a, b) => b.output - a.output);
    gst.siteRows = gstSites;
    gst.totalOutput = sum(gstSites, r => r.output); gst.totalInput = sum(gstSites, r => r.input);
    gst.netLiability = gst.totalOutput - gst.totalInput;
    gst.stateRows = Object.keys(gst.states).map(k => ({ state: k, output: gst.states[k].output || 0, input: gst.states[k].input || 0 }));
    gst.stateRows.forEach(r => r.net = r.output - r.input);
    const gPos = sum(gst.stateRows, r => Math.max(0, r.net));
    gst.stateRows.forEach(r => { const sh = gPos ? Math.max(0, r.net) / gPos : 0; r.paidCredit = gst.paidCredit * sh; r.paidCash = gst.paidCash * sh; r.balance = r.net - r.paidCredit - r.paidCash; });
    gst.stateRows.sort((a, b) => b.output - a.output);
    // GST ledger balances at end
    gst.balances = Object.values(M.ledgers).filter(L => L.cls === 'tax' && L.gst && L.gst !== 'tds').map(L => ({ ledger: L.name, side: gstSideOf(L), opening: balanceAt(M, L, P0), closing: balanceAt(M, L, addDays(P1, 1)) }));

    // ---------- state-wise sales, purchases, expenses and profit
    const siteState = S.siteState || {};
    const partyStateOf = L => stateName(L.state) || stateFromGSTIN(L.gstin);
    function voucherPartyState(V, kinds) {
      const order = [V.party].concat(V.lines.map(l => l.ledger));
      for (const n of order) { const L = n && M.ledgers[n]; if (L && kinds[L.cls]) { const s = partyStateOf(L); if (s) return s; } }
      return '';
    }
    const NOSTATE = 'State not known';
    const stt = {}; const und = { sales: 0, purchase: 0, exp: 0, otherInc: 0, heads: {} };
    const sRow = s => stt[s] = stt[s] || { state: s, sales: 0, contract: 0, material: 0, purchase: 0, exp: 0, otherInc: 0, heads: {} };
    M.vouchers.forEach(V => {
      if (!inP(V)) return;
      let pDeb = null, pCred = null;
      V.lines.forEach(ln => {
        const L = Lg(ln.ledger); if (!PL[L.cls]) return;
        const isInc = L.cls === 'sales' || L.cls === 'dinc' || L.cls === 'iinc';
        lineSites(V, ln).forEach(([site, amt]) => {
          let s = stateOfText(ln.ledger) || stateName(siteState[site]) || stateOfText(site);
          if (!s) {
            if (isInc) { if (pDeb === null) pDeb = voucherPartyState(V, { debtor: 1 }); s = pDeb; }
            else { if (pCred === null) pCred = voucherPartyState(V, { creditor: 1 }); s = pCred; }
          }
          if (L.cls === 'sales') {
            const r = sRow(s || NOSTATE), v = -amt;
            r.sales += v; if (stype(ln.ledger) === 'Contract Receipts') r.contract += v; else r.material += v;
            return;
          }
          const tgt = s ? sRow(s) : und;
          if (isInc) tgt.otherInc += -amt;
          else if (L.cls === 'purchase') { tgt.purchase += amt; bump(tgt.heads, head(ln.ledger), amt); }
          else { tgt.exp += amt; bump(tgt.heads, head(ln.ledger), amt); }
        });
      });
    });
    // a state with costs but no sales (usually only the supplier's state) is not a place of work:
    // its costs are treated as not linked to a state
    Object.keys(stt).forEach(k => {
      const r = stt[k];
      if (Math.abs(r.sales) > 0.5) return;
      und.purchase += r.purchase; und.exp += r.exp; und.otherInc += r.otherInc;
      Object.keys(r.heads).forEach(h => bump(und.heads, h, r.heads[h]));
      und.movedFrom = (und.movedFrom || []).concat(k);
      delete stt[k];
    });
    const stateRows = Object.values(stt);
    const stSales = sum(stateRows, r => Math.max(0, r.sales));
    const totPurch = sum(stateRows, r => r.purchase) + und.purchase;
    stateRows.forEach(r => {
      const k = stSales ? Math.max(0, r.sales) / stSales : (stateRows.length ? 1 / stateRows.length : 0);
      r.ratio = k;
      r.purShare = und.purchase * k; r.expShare = und.exp * k; r.oiShare = und.otherInc * k; r.stock = pl.stockChange * k;
      r.purTotal = r.purchase + r.purShare; r.expTotal = r.exp + r.expShare; r.otherIncTotal = r.otherInc + r.oiShare;
      r.allHeads = {}; Object.keys(r.heads).forEach(h => bump(r.allHeads, h, r.heads[h])); Object.keys(und.heads).forEach(h => bump(r.allHeads, h, und.heads[h] * k));
      r.profit = r.sales + r.otherIncTotal - r.purTotal - r.expTotal + r.stock;
      r.salesPct = pl.totalSales ? r.sales / pl.totalSales * 100 : null;
      r.purPct = totPurch ? r.purTotal / totPurch * 100 : null;
      r.purToSales = r.sales ? r.purTotal / r.sales * 100 : null;
      r.margin = r.sales ? r.profit / r.sales * 100 : null;
      r.profitPct = pl.profit ? r.profit / pl.profit * 100 : null;
    });
    stateRows.sort((a, b) => (a.state === NOSTATE) - (b.state === NOSTATE) || b.sales - a.sales);
    const states = { rows: stateRows, undefined: und, totalPurchase: totPurch, noState: NOSTATE };

    // ---------- expense heads: mode of payment (cash / bank / credit or journal)
    const expMode = {};
    Object.keys(pl.exp).forEach(h => { expMode[h] = { head: h, amt: pl.exp[h], cash: 0, bank: 0 }; });
    cf.rows.forEach(r => {
      if (!r.outflow || r.inflow) return;
      let h = null;
      if (/^Expense: /.test(r.category)) h = r.category.slice(9);
      else if (r.category === 'Direct purchases') h = 'Purchase / Material';
      if (!h) return;
      const e = expMode[h] = expMode[h] || { head: h, amt: 0, cash: 0, bank: 0 };
      if (r.accCls === 'cash') e.cash += r.outflow; else e.bank += r.outflow;
    });
    Object.values(expMode).forEach(e => { e.credit = e.amt - e.cash - e.bank; e.pctSales = pl.totalSales ? e.amt / pl.totalSales * 100 : null; e.cashPct = e.amt ? e.cash / e.amt * 100 : null; });
    // creditors paid by cash / bank (purchases and expenses booked through suppliers)
    const credPaid = { cash: 0, bank: 0 };
    cf.rows.forEach(r => { if (r.category === 'Paid to suppliers') { if (r.accCls === 'cash') credPaid.cash += r.outflow; else credPaid.bank += r.outflow; } });

    // ---------- ratios
    const sales = pl.totalSales;
    const pct = (a, b) => b ? a / b * 100 : null;
    const ratios = [];
    ratios.push({ group: 'Profitability', name: 'Purchase to sales', value: pct(pl.exp['Purchase / Material'] || 0, sales), unit: '%', note: 'Material purchased per Rs 100 of sales' });
    Object.keys(pl.exp).sort((a, b) => pl.exp[b] - pl.exp[a]).forEach(h => { if (h !== 'Purchase / Material') ratios.push({ group: 'Expense to sales', name: h, value: pct(pl.exp[h], sales), unit: '%' }); });
    ratios.push({ group: 'Profitability', name: 'Total expenses to sales', value: pct(pl.totalExp, sales), unit: '%' });
    ratios.push({ group: 'Profitability', name: 'Net profit margin', value: pct(pl.profit, sales), unit: '%' });
    const directExp = sum(Object.values(M.ledgers).filter(L => (L.cls === 'purchase' || L.cls === 'dexp')), L => pl.expLedger[L.name] || 0);
    ratios.push({ group: 'Profitability', name: 'Gross margin (after direct costs)', value: pct(sales - directExp + pl.stockChange, sales), unit: '%' });
    ratios.push({ group: 'Working capital', name: 'Average realisation period (debtors)', value: debtors.T.realDays, unit: 'days', note: 'Weighted days from invoice to receipt' });
    ratios.push({ group: 'Working capital', name: 'Debtor days (closing debtors / billing)', value: debtors.T.turnoverDays, unit: 'days' });
    ratios.push({ group: 'Working capital', name: 'Average payment period (creditors)', value: creditors.T.realDays, unit: 'days' });
    ratios.push({ group: 'Working capital', name: 'Creditor days (closing creditors / bills)', value: creditors.T.turnoverDays, unit: 'days' });
    ratios.push({ group: 'Working capital', name: 'Collection efficiency (received / billed)', value: pct(debtors.T.received, debtors.T.invoices + debtors.T.otherDr), unit: '%' });
    ratios.push({ group: 'Working capital', name: 'Debtors over ' + S.overdueDays + ' days to total debtors', value: pct(debtors.T.ageing.over, Math.max(debtors.T.closing, 0)), unit: '%' });
    ratios.push({ group: 'Cash', name: 'Cash expenses to total expenses', value: pct(cashExpTotal, pl.totalExp - (pl.exp['Depreciation'] || 0)), unit: '%' });
    ratios.push({ group: 'Tax', name: 'GST paid by ITC credit (share of liability settled)', value: pct(gst.paidCredit, gst.paidCredit + gst.paidCash), unit: '%' });
    const siteRatios = sitePL.map(s => ({ site: s.site, salesShare: pct(s.sales, sales), purchase: pct((s.heads['Purchase / Material'] || 0) + (s.apHeads['Purchase / Material'] || 0), s.sales + s.commonSales),
      exp: pct(s.totalExp, s.sales + s.commonSales), margin: pct(s.profit, s.sales + s.commonSales) }));

    // ---------- monthly trend
    const months = {};
    Object.keys(pl.months).forEach(m => { months[m] = Object.assign({ sales: 0, exp: 0, otherInc: 0, in: 0, out: 0 }, pl.months[m]); });
    Object.keys(rp.months).forEach(m => { months[m] = months[m] || { sales: 0, exp: 0, otherInc: 0 }; months[m].in = rp.months[m].in || 0; months[m].out = rp.months[m].out || 0; });
    const monthList = Object.keys(months).sort().map(m => Object.assign({ month: m }, months[m]));

    // ---------- suggestions
    const sug = [];
    const fmtL = v => 'Rs ' + (Math.abs(v) >= 1e7 ? (v / 1e7).toFixed(2) + ' Cr' : Math.abs(v) >= 1e5 ? (v / 1e5).toFixed(2) + ' L' : Math.round(v).toLocaleString('en-IN'));
    if (prev && prev.totalSales) {
      const g = (sales - prev.totalSales) / prev.totalSales * 100;
      sug.push({ level: g < -5 ? 'high' : g < 5 ? 'medium' : 'good', area: 'Sales', text: 'Sales are ' + (g >= 0 ? 'up ' : 'down ') + Math.abs(g).toFixed(1) + '% against the previous comparable period (' + fmtL(prev.totalSales) + ' to ' + fmtL(sales) + ').' + (g < 0 ? ' Review order book and pending billing.' : '') });
      Object.keys(pl.exp).forEach(h => {
        const a = pl.exp[h], b = prev.exp[h] || 0;
        if (b > 0 && sales && prev.totalSales) {
          const ra = a / sales * 100, rb = b / prev.totalSales * 100;
          if (ra - rb > 2 && a > 0.02 * pl.totalExp) sug.push({ level: 'medium', area: 'Expenses', text: h + ' rose to ' + ra.toFixed(1) + '% of sales from ' + rb.toFixed(1) + '% last period. Check rates and usage.' });
        }
      });
    }
    if (pl.profit < 0) sug.push({ level: 'high', area: 'Profit', text: 'The business made a loss of ' + fmtL(-pl.profit) + ' in this period. Review pricing and the largest cost heads first.' });
    sitePL.forEach(s => { if (s.profit < 0 && s.site !== UNALLOC && s.site !== 'Whole company') sug.push({ level: 'high', area: 'Sites', text: 'Site "' + s.site + '" is running at a loss of ' + fmtL(-s.profit) + ' after its share of common costs. Review its budget, billing and contractor rates.' }); });
    const purR = pct(pl.exp['Purchase / Material'] || 0, sales);
    if (purR !== null && purR > 65) sug.push({ level: 'medium', area: 'Purchases', text: 'Purchases are ' + purR.toFixed(1) + '% of sales. Negotiate rates with the top suppliers and check material wastage and unbilled work.' });
    if (debtors.T.ageing.over > 0) {
      const sh = pct(debtors.T.ageing.over, Math.max(1, debtors.T.closing));
      const top = debtors.parties.filter(p => p.over > 0).sort((a, b) => b.over - a.over).slice(0, 3).map(p => p.party + ' (' + fmtL(p.over) + ')').join(', ');
      sug.push({ level: sh > 25 ? 'high' : 'medium', area: 'Debtors', text: fmtL(debtors.T.ageing.over) + ' (' + sh.toFixed(0) + '% of debtors) is outstanding for more than ' + S.overdueDays + ' days. Follow up first with: ' + top + '. Consider interest on delayed payment or stopping further supply.' });
    }
    if (debtors.T.realDays && debtors.T.realDays > 90) sug.push({ level: 'medium', area: 'Debtors', text: 'Customers take ' + Math.round(debtors.T.realDays) + ' days on average to pay. Tighter credit terms or milestone billing would free cash.' });
    if (debtors.T.appliedPY > 0 && debtors.T.received > 0) {
      const s2 = debtors.T.appliedPY / (debtors.T.appliedPY + debtors.T.appliedCY) * 100;
      if (s2 > 40) sug.push({ level: 'medium', area: 'Debtors', text: s2.toFixed(0) + '% of this period\'s collections went to clear old (previous-year) dues. Current billing is being collected slowly.' });
    }
    if (debtors.T.realDays && creditors.T.realDays && debtors.T.realDays > creditors.T.realDays + 15) sug.push({ level: 'medium', area: 'Working capital', text: 'You collect from customers in about ' + Math.round(debtors.T.realDays) + ' days but pay suppliers in about ' + Math.round(creditors.T.realDays) + ' days. This gap is funded from your own cash or borrowings.' });
    if (creditors.T.ageing.over > 0) sug.push({ level: 'medium', area: 'Creditors', text: fmtL(creditors.T.ageing.over) + ' payable to suppliers is older than ' + S.overdueDays + ' days. Settle or confirm these balances; under MSMED Act dues to micro/small suppliers beyond 45 days attract interest and are disallowed under Sec 43B(h).' });
    const topCust = debtors.parties[0];
    if (topCust && topCust.sharePct > 30) sug.push({ level: 'medium', area: 'Customers', text: topCust.party + ' alone gives ' + topCust.sharePct.toFixed(0) + '% of sales. High dependence on one customer is a risk.' });
    const c40 = cashFlags.filter(f => /40A/.test(f.rule));
    if (c40.length) sug.push({ level: 'high', area: 'Cash control', text: c40.length + ' cash payment(s) exceed Rs 10,000 to one party in a day, totalling ' + fmtL(sum(c40, f => f.amt)) + '. These can be disallowed under Sec 40A(3). Pay by bank instead.' });
    const c269 = cashFlags.filter(f => /269ST/.test(f.rule));
    if (c269.length) sug.push({ level: 'high', area: 'Cash control', text: c269.length + ' cash receipt(s) of Rs 2 lakh or more found. Sec 269ST penalty equals the amount received.' });
    const neg = cashFlags.filter(f => /Negative/.test(f.rule));
    if (neg.length) sug.push({ level: 'high', area: 'Cash control', text: 'Cash book goes negative on ' + neg.length + ' occasion(s) - entries are missing or posted on the wrong date.' });
    const cashPct = pct(cashExpTotal, pl.totalExp);
    if (cashPct !== null && cashPct > 10) sug.push({ level: 'medium', area: 'Cash control', text: cashPct.toFixed(1) + '% of expenses are paid in cash. Move regular payments (wages, fuel, petty purchases) to bank or UPI for better control.' });
    if (siteNames.length && common.exp > 0) {
      const sh = pct(common.exp, pl.totalExp);
      if (sh > 20) sug.push({ level: 'low', area: 'Sites', text: sh.toFixed(0) + '% of expenses are not linked to any site and were shared by turnover. Booking them with a cost centre gives truer site profit.' });
    }
    if (!siteNames.length) sug.push({ level: 'low', area: 'Sites', text: 'No site information found: cost centres are not used and no ledger is mapped to a site. Create cost centres for each site in Tally, or map ledgers to sites in Settings, to get site-wise reports.' });
    if (gst.paidCash > 0 && gst.paidCredit + gst.paidCash > 0) {
      const sh = gst.paidCash / (gst.paidCredit + gst.paidCash) * 100;
      if (sh > 30) sug.push({ level: 'low', area: 'GST', text: sh.toFixed(0) + '% of GST was paid in cash. Check that all eligible input tax credit is being booked and claimed (match with GSTR-2B).' });
    }
    const inGst = gst.balances.filter(b => b.side === 'input'); const inBal = sum(inGst, b => b.closing);
    if (inBal > 0 && gst.totalOutput && inBal > 0.25 * gst.totalOutput) sug.push({ level: 'low', area: 'GST', text: 'Input GST ledgers still show ' + fmtL(inBal) + ' unadjusted. Pass the monthly GST set-off journal so books match the returns.' });
    if (cf.total.closing < 0) sug.push({ level: 'high', area: 'Cash flow', text: 'Combined cash and bank balance is negative at period end (' + fmtL(cf.total.closing) + ').' });
    const opIn = (rp.byGroup.Operating || {}).in || 0, opOut = (rp.byGroup.Operating || {}).out || 0;
    if (opIn - opOut < 0) sug.push({ level: 'high', area: 'Cash flow', text: 'Operations used more cash than they brought in (net ' + fmtL(opIn - opOut) + '). Profit is being blocked in debtors or stock.' });
    else sug.push({ level: 'good', area: 'Cash flow', text: 'Operations generated net cash of ' + fmtL(opIn - opOut) + ' in this period.' });
    const order = { high: 0, medium: 1, low: 2, good: 3 };
    sug.sort((a, b) => order[a.level] - order[b.level]);

    // ---------- management extras: ledger-wise, bank interest, material consumption
    const KIND = { sales: 'Sales', purchase: 'Purchase', dexp: 'Expense', iexp: 'Expense', dinc: 'Other income', iinc: 'Other income' };
    const lw = {};
    M.vouchers.forEach(V => {
      if (!inP(V)) return;
      V.lines.forEach(ln => {
        const L = Lg(ln.ledger); if (!PL[L.cls]) return;
        const inc = L.cls === 'sales' || L.cls === 'dinc' || L.cls === 'iinc';
        lineSites(V, ln).forEach(([site, amt]) => {
          const v = inc ? -amt : amt;
          const r = lw[ln.ledger] = lw[ln.ledger] || { ledger: ln.ledger, group: L.parent || '', kind: KIND[L.cls], head: L.cls === 'sales' ? stype(ln.ledger) : (inc ? 'Other income' : head(ln.ledger)), total: 0, sites: {} };
          r.total += v; bump(r.sites, site, v);
        });
      });
    });
    const ledgerWise = Object.values(lw).filter(r => Math.abs(r.total) > 0.005).sort((a, b) => a.kind.localeCompare(b.kind) || b.total - a.total);
    const ccNames = Array.from(new Set([].concat.apply([], ledgerWise.map(r => Object.keys(r.sites)))));
    // material consumption
    const matPurchase = (pl.byClass.purchase || 0);
    const material = { opening: pl.openingStock, purchase: matPurchase, closing: pl.closingStock, consumed: pl.openingStock + matPurchase - pl.closingStock };
    material.pctSales = pl.totalSales ? material.consumed / pl.totalSales * 100 : null;
    material.purPctSales = pl.totalSales ? matPurchase / pl.totalSales * 100 : null;
    // bank interest and charges
    const bankAcc = Object.values(M.ledgers).filter(L => L.cls === 'bank' || L.cls === 'loan');
    const tok = n => n.toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(w => w.length > 2 && !/^(bank|ltd|limited|pvt|private|a\/c|account|loan|cc|od|term|the|and|current|interest|charges|charge|payable|paid|on)$/.test(w));
    const bankTok = {}; bankAcc.forEach(L => { bankTok[L.name] = tok(L.name); });
    const isInt = /interest/i, isChg = /bank\s*(charge|comm|fee)|processing\s*(fee|charge)|penal|guarantee\s*(comm|charge|fee)|\blc\s*(charge|comm)|forex|renewal\s*fee|foreclosure|\bcc\s*charge|ecs|neft|rtgs|cheque\s*(return|book)|cash\s*handling|demat/i;
    const bi = {}; const BI = n => bi[n] = bi[n] || { account: n, interest: 0, charges: 0, avgUtilised: 0, rate: null, closing: 0 };
    const NOBANK = 'Not linked to a bank account';
    M.vouchers.forEach(V => {
      if (!inP(V)) return;
      V.lines.forEach(ln => {
        const L = Lg(ln.ledger); if (!EXPENSE[L.cls] || ln.amt <= 0) return;
        const nm = L.name; const interest = isInt.test(nm) && !/discount|received|income/i.test(nm), charge = !interest && isChg.test(nm) && !/gst/i.test(nm);
        if (!interest && !charge) return;
        let target = null;
        const bl = V.lines.filter(o => o.amt < 0 && (Lg(o.ledger).cls === 'bank' || Lg(o.ledger).cls === 'loan'));
        const ld = V.lines.filter(o => o.amt > 0 && Lg(o.ledger).cls === 'loan');      // instalment voucher: interest belongs to the loan being repaid, not to the bank account that paid it
        if (ld.length) target = ld[0].ledger; else if (bl.length) target = bl[0].ledger;
        if (!target) { const t = tok(nm); let best = 0; bankAcc.forEach(b => { const n = bankTok[b.name].filter(w => t.indexOf(w) >= 0).length; if (n > best) { best = n; target = b.name; } }); }
        const r = BI(target || NOBANK);
        if (interest) r.interest += ln.amt; else r.charges += ln.amt;
      });
    });
    const dayMs = 86400000; const dN = Math.max(1, daysBetween(P0, AGE) + 1);
    bankAcc.forEach(L => {
      const ev = {}; L.entries = L.entries || [];
      M.vouchers.forEach(V => { if (V.date < P0 || V.date > AGE) return; V.lines.forEach(o => { if (o.ledger === L.name) ev[V.date] = (ev[V.date] || 0) + o.amt; }); });
      let bal = balanceAt(M, L, P0), util = 0, last = P0; const ds = Object.keys(ev).sort();
      ds.forEach(d => { const span = daysBetween(last, d); if (span > 0) util += Math.max(0, -bal) * span; bal += ev[d]; last = d; });
      util += Math.max(0, -bal) * (daysBetween(last, AGE) + 1);
      const r = bi[L.name]; if (r || util > 0) { const rr = BI(L.name); rr.avgUtilised = util / dN; rr.closing = bal; }
    });
    const bankInt = Object.values(bi).map(r => { r.rate = r.avgUtilised > 0 && r.interest ? r.interest / r.avgUtilised * 365 / dN * 100 : null; return r; }).sort((a, b) => b.interest - a.interest);
    const bankCharges = { interest: sum(bankInt, r => r.interest), charges: sum(bankInt, r => r.charges) };
    const asOnAge = AGE;
    // ---------- month-wise MIS (like the company's own MIS format)
    const misMonths = []; { let y = +P0.slice(0, 4), mo = +P0.slice(5, 7); const end = P1.slice(0, 7); for (let i = 0; i < 24; i++) { const k = y + '-' + String(mo).padStart(2, '0'); if (k > end) break; misMonths.push(k); mo++; if (mo > 12) { mo = 1; y++; } } }
    const misRows = {}; const mAdd = (k, m, v) => { (misRows[k] = misRows[k] || {})[m] = ((misRows[k] || {})[m] || 0) + v; };
    M.vouchers.forEach(V => {
      if (!inP(V)) return; const m = V.date.slice(0, 7);
      V.lines.forEach(ln => { const L = Lg(ln.ledger); if (!PL[L.cls]) return;
        if (L.cls === 'sales') mAdd('Sales', m, -ln.amt); else if (L.cls === 'dinc' || L.cls === 'iinc') mAdd('Other income', m, -ln.amt); else if (L.cls === 'purchase') mAdd('Purchase / Material', m, ln.amt); else mAdd(head(ln.ledger), m, ln.amt); });
    });
    const DIRECT = ['Purchase / Material', 'Contractor & Sub-contract', 'Labour & Wages', 'Machinery, Power & Fuel', 'Freight & Transport', 'Rent', 'Site Expenses', 'Other Direct Expenses', 'Repairs & Maintenance'];
    const INDIRECT = ['Staff Salary', 'Finance Cost', 'Depreciation', 'Professional Fees', 'Admin & Office', 'Selling & Marketing', 'Other Expenses'];
    const mStock = {}; { const mEnd = (m, i) => misMonths[i + 1] ? addDays(misMonths[i + 1] + '-01', -1) : P1; misMonths.forEach((m, i) => { const prev = i ? mEnd(misMonths[i - 1], i - 1) : addDays(P0, -1); mStock[m] = stockAt(mEnd(m, i)) - stockAt(prev); }); }
    const mis = { months: misMonths, rows: misRows, direct: DIRECT, indirect: INDIRECT, stock: mStock };
    // ledger-wise month table in the layout of the company's own P&L report (sales, purchases, expenses, each by month)
    const plm = { months: misMonths, sales: {}, purchase: {}, expense: {}, other: {}, head: {} };
    M.vouchers.forEach(V => {
      if (!inP(V)) return; const mk = V.date.slice(0, 7);
      V.lines.forEach(ln => { const L = Lg(ln.ledger); if (!PL[L.cls]) return;
        const tgt = L.cls === 'sales' ? plm.sales : (L.cls === 'dinc' || L.cls === 'iinc') ? plm.other : L.cls === 'purchase' ? plm.purchase : plm.expense;
        if (tgt === plm.expense) plm.head[L.name] = head(ln.ledger); const v = (tgt === plm.sales || tgt === plm.other) ? -ln.amt : ln.amt; const r = tgt[L.name] = tgt[L.name] || {}; r[mk] = (r[mk] || 0) + v; });
    });
    plm.stock = mStock;

    return {
      company: M.company, period: { from: P0, to: P1, days, label: per.label || '' }, basis, ccMaintained: M.ccMaintained,
      extractedAt: M.extractedAt, map, pl, prev, sitePL, common, siteNames, debtors, creditors, cf, rp, cash: { rows: cashRows, heads: cashHeads, flags: cashFlags, expTotal: cashExpTotal },
      gst, ratios, siteRatios, states, contractors, suppliersOnly, mis, plm, ledgerWise, ccNames, material, bankInt, bankCharges, asOn: asOnAge, autoSales: M.autoSales, unclassified: [], expMode: Object.values(expMode).sort((a, b) => b.amt - a.amt), credPaid, months: monthList, suggestions: sug, unalloc: UNALLOC, overdueDays: S.overdueDays
    };
  }


  // ------------------------------------------------------------ MSOD / drawing power
  function msod(M, S, p) {
    p = p || {};
    const date = p.date || M.maxDate;
    const sm = p.stockMargin == null ? 25 : +p.stockMargin, dm = p.debtorMargin == null ? 40 : +p.debtorMargin, cut = p.debtorDays == null ? 90 : +p.debtorDays;
    const over = p.over || {};
    const fy = fyOf(date, S.fyStartMonth || 4);
    if (!(M._mR && M._mR.date === date && M._mR.k === M.extractedAt)) M._mR = { date, k: M.extractedAt, R: analyse(M, Object.assign({}, S, { from: fy.from < M.extractFrom ? M.extractFrom : fy.from, to: date })) };
    const R = M._mR.R;
    // ---- stock
    const snaps = Array.from(new Set(M.stockItems.map(r => r.date))).sort();
    let snap = null; snaps.forEach(d => { if (d <= date) snap = d; });
    if (!snap && snaps.length) snap = snaps[0];
    const rows = [];
    const d30 = addDays(date, -29);
    const bySales = {}, byPur = {}, lastSale = {};
    M.moves.forEach(m => {
      if (m.date > date || m.date < fy.from) return;
      const tgt = m.base === 'Sales' ? bySales : byPur;
      (tgt[m.item] = tgt[m.item] || { q30: 0, a30: 0, q: 0, a: 0 });
      const o = tgt[m.item]; o.q += m.qty; o.a += m.amt; if (m.date >= d30) { o.q30 += m.qty; o.a30 += m.amt; }
    });
    const RM = /raw|material|\brm\b|consum|packing|store|spare|chemical|component/i, FGR = /finish|\bfg\b|manufactur|product/i, TR = /trad|goods|merchand|resale|accessor/i;
    M.stockItems.filter(r => r.date === snap).forEach(r => {
      const sl = bySales[r.item] || { q30: 0, a30: 0, q: 0, a: 0 }, pu = byPur[r.item] || { q30: 0, a30: 0, q: 0, a: 0 };
      const txt = r.parent + ' ' + r.category;
      let cat = RM.test(txt) ? 'Raw material' : FGR.test(txt) ? 'Finished goods' : TR.test(txt) ? 'Trading' : (sl.q > 0 && pu.q > 0) ? 'Trading' : sl.q > 0 ? 'Finished goods' : (pu.q > 0 || r.value > 0) ? 'Raw material' : 'Other';
      const o = over[r.item] || {};
      if (o.cat) cat = o.cat;
      const qty = o.qty != null && o.qty !== '' ? +o.qty : r.qty;
      const costRate = r.qty > 0 && r.value > 0 ? r.value / r.qty : (pu.q > 0 ? pu.a / pu.q : 0);
      const purRate = pu.q > 0 ? pu.a / pu.q : 0;
      const s30 = sl.q30 > 0 ? sl.a30 / sl.q30 : 0, sAll = sl.q > 0 ? sl.a / sl.q : 0;
      const setBasis = o.basis || (cat === 'Finished goods' ? 'Sales 30 days' : 'Cost');
      let basis = setBasis, auto = 0;
      if (basis === 'Cost') { auto = costRate; if (!auto) { auto = s30 || sAll; if (auto) basis = 'Sales rate (no cost)'; } }
      else if (basis === 'Sales 30 days') { auto = s30; if (!auto) { auto = sAll; if (sAll) basis = 'Sales rate (year)'; } if (!auto) { auto = costRate; if (auto) basis = 'Cost (no sale)'; } }
      else if (basis === 'Purchase rate') { auto = purRate; if (!auto) { auto = costRate; if (auto) basis = 'Cost (no purchase)'; } }
      if (!auto) { auto = costRate || purRate || s30 || sAll || 0; basis = auto ? 'Any available rate' : 'No rate found'; }
      const manual = o.rate != null && o.rate !== '';
      const rate = manual ? +o.rate : auto;
      const grpOff = !!(p.exclGroups && p.exclGroups[r.parent || '(no group)']) || !!(p.exclCats && p.exclCats[cat]);
      const inc = o.include != null ? o.include !== false : !grpOff;
      const pot = qty * rate;
      rows.push({ item: r.item, parent: r.parent || '(no group)', unit: r.unit, cat, qty, tallyQty: r.qty, tallyValue: r.value, costRate, s30, purRate, basis: manual ? 'Manual rate' : basis, setBasis, rate, potential: pot, value: inc ? pot : 0, include: inc, noRate: !rate && qty > 0, edited: !!(o.qty != null && o.qty !== '' || manual) });
    });
    rows.sort((a, b) => b.potential - a.potential);
    let ledgerStock = 0; const ledgerRows = [];
    Object.values(M.ledgers).forEach(L => { if (L.cls === 'stock') { const b = balanceAt(M, L, addDays(date, 1)); ledgerStock += b; ledgerRows.push({ ledger: L.name, value: b }); } });
    const itemStock = rows.reduce((a, r) => a + r.value, 0);
    const mode = p.stockMode || (rows.length ? 'items' : 'ledger');
    const stockUsed = mode === 'items' && rows.length ? itemStock : ledgerStock;
    const catTot = {}; rows.forEach(r => { catTot[r.cat] = (catTot[r.cat] || 0) + r.value; });
    const grp = {}; rows.forEach(r => { const g = grp[r.parent] = grp[r.parent] || { group: r.parent, items: 0, on: 0, total: 0, counted: 0 }; g.items++; g.total += r.potential; if (r.include) { g.on++; g.counted += r.value; } });
    const groups = Object.values(grp).sort((a, b) => b.total - a.total);
    const cgp = {}; rows.forEach(r => { const g = cgp[r.cat] = cgp[r.cat] || { cat: r.cat, items: 0, on: 0, total: 0, counted: 0 }; g.items++; g.total += r.potential; if (r.include) { g.on++; g.counted += r.value; } });
    const cats = Object.values(cgp).sort((a, b) => b.total - a.total);
    const excl = { count: rows.filter(r => !r.include).length, value: rows.filter(r => !r.include).reduce((a, r) => a + r.potential, 0), noRate: rows.filter(r => r.noRate).length, all: rows.reduce((a, r) => a + r.potential, 0) };
    // ---- debtors
    const D = R.debtors, dRows = [];
    let dTot = 0, dElig = 0, dOver = 0, dAdv = 0;
    D.parties.forEach(pt => {
      const items = pt.openItems || [];
      const elig = items.filter(o => o.age <= cut).reduce((a, o) => a + o.amt, 0), ov = items.filter(o => o.age > cut).reduce((a, o) => a + o.amt, 0);
      const adv = pt.advEnd || 0;
      if (Math.abs(elig) + Math.abs(ov) + Math.abs(adv) < 0.5) return;
      dRows.push({ party: pt.party, total: elig + ov, eligible: elig, over: ov, advance: adv, oldest: pt.oldest || 0 });
      dTot += elig + ov; dElig += elig; dOver += ov; dAdv += adv;
    });
    dRows.sort((a, b) => b.total - a.total);
    const advDeduct = p.deductAdvance !== false ? dAdv : 0;
    const debtorsUsed = dElig - advDeduct + (p.debtorAdj || 0);
    // ---- bank facilities
    const FAC = /\bcc\b|cash\s*credit|\bo\.?d\b|overdraft|occ\b|od\s*a\/c/i;
    const banks = Object.values(R.cf.accounts).filter(a => a.cls === 'bank').map(a => {
      const L = M.ledgers[a.name] || {}, bal = balanceAt(M, L, addDays(date, 1));
      const auto = FAC.test(a.name) || FAC.test(L.parent || '');
      const on = p.fac && p.fac[a.name] != null ? p.fac[a.name] : auto;
      const lim = p.limits && p.limits[a.name] ? +p.limits[a.name] : 0;
      return { name: a.name, group: L.parent || '', balance: bal, facility: on, auto, limit: lim, used: on ? Math.max(0, -bal) : 0 };
    });
    const used = banks.reduce((a, b) => a + b.used, 0), limitSum = banks.filter(b => b.facility).reduce((a, b) => a + b.limit, 0);
    const limit = p.limit ? +p.limit : limitSum;
    const stockElig = stockUsed + (p.stockAdj || 0);
    const stockAdv = stockElig * (100 - sm) / 100, debtAdv = debtorsUsed * (100 - dm) / 100;
    const dp = stockAdv + debtAdv, allowed = limit > 0 ? Math.min(dp, limit) : dp;
    return { date, snap, fy, params: { sm, dm, cut }, rows, itemStock, ledgerStock, ledgerRows, mode, stockUsed, stockElig, catTot, groups, cats, excl, itemsAvailable: rows.length > 0,
      debtors: { rows: dRows, total: dTot, eligible: dElig, over: dOver, advance: dAdv, advDeduct, used: debtorsUsed }, banks, used, limit, limitSum,
      stockAdv, debtAdv, dp, allowed, available: allowed - used, shortfall: used > allowed ? used - allowed : 0, asOn: R.asOn, extractedAt: M.extractedAt };
  }

  function payables(M, S, p) {
    p = p || {};
    const date = p.date || M.maxDate;
    const days = p.days == null || p.days === '' ? 90 : +p.days, mdays = p.msmeDays == null || p.msmeDays === '' ? 45 : +p.msmeDays, rate = p.rate == null || p.rate === '' ? 6.5 : +p.rate;
    const fy = fyOf(date, S.fyStartMonth || 4);
    if (!(M._mR && M._mR.date === date && M._mR.k === M.extractedAt)) M._mR = { date, k: M.extractedAt, R: analyse(M, Object.assign({}, S, { from: fy.from < M.extractFrom ? M.extractFrom : fy.from, to: date })) };
    const R = M._mR.R, man = p.msme || {}, no = p.notMsme || {};
    const over = [], msme = [], parties = [], pickList = [];
    let tot = 0, adv = 0;
    R.creditors.parties.forEach(pt => {
      const L = M.ledgers[pt.party] || {};
      const num = man[pt.party] ? String(man[pt.party]).trim() : (L.msme || '');
      const isM = !no[pt.party] && !!num;
      const items = pt.openItems || [];
      const out = items.reduce((a, o) => a + o.amt, 0), ad = pt.advEnd || 0;
      pickList.push({ party: pt.party, group: pt.group || L.parent || '', tally: L.msme || '', entered: man[pt.party] || '', msme: isM, outstanding: out, gstin: L.gstin || '', pan: L.pan || '' });
      if (Math.abs(out) < 0.5 && Math.abs(ad) < 0.5) return;
      tot += out; adv += ad;
      let od = 0, mb = 0, mi = 0, oldest = 0;
      items.forEach(o => {
        const it = { party: pt.party, bill: o.name, date: o.opening ? '' : o.date, age: o.age, amt: o.amt, msme: isM, number: num };
        if (o.age > days) { over.push(it); od += o.amt; }
        if (isM) {
          const beyond = Math.max(0, o.age - mdays), intr = o.amt * (3 * rate / 100) * beyond / 365;
          msme.push(Object.assign({}, it, { beyond, interest: intr, status: beyond > 0 ? 'Beyond ' + mdays + ' days' : 'Within ' + mdays + ' days' }));
          if (beyond > 0) { mb += o.amt; mi += intr; }
        }
        oldest = Math.max(oldest, o.age);
      });
      parties.push({ party: pt.party, msme: isM, number: num, outstanding: out, advance: ad, overdue: od, msmeBeyond: mb, interest: mi, oldest, bills: items.length });
    });
    over.sort((a, b) => b.age - a.age); msme.sort((a, b) => b.age - a.age);
    const ms = parties.filter(x => x.msme);
    const overP = parties.filter(x => x.overdue > 0.5).sort((a, b) => b.overdue - a.overdue);
    return { date, days, mdays, rate, over, overP, overTotal: over.reduce((a, o) => a + o.amt, 0), overMsme: over.filter(o => o.msme).reduce((a, o) => a + o.amt, 0),
      msme, msmeP: ms.sort((a, b) => b.outstanding - a.outstanding), msmeTotal: ms.reduce((a, x) => a + x.outstanding, 0), msmeBeyond: ms.reduce((a, x) => a + x.msmeBeyond, 0), msmeInterest: ms.reduce((a, x) => a + x.interest, 0),
      parties, pickList, total: tot, advance: adv, detected: pickList.filter(x => x.tally).length };
  }

  // ------------------------------------------------------------ ratios needed for bank finance
  function bankRatios(M, S, p) {
    p = p || {};
    const date = p.date || M.maxDate, fy = fyOf(date, S.fyStartMonth || 4);
    if (!(M._mR && M._mR.date === date && M._mR.k === M.extractedAt)) M._mR = { date, k: M.extractedAt, R: analyse(M, Object.assign({}, S, { from: fy.from < M.extractFrom ? M.extractFrom : fy.from, to: date })) };
    const R = M._mR.R, pl = R.pl, d1 = addDays(date, 1), days = Math.max(1, R.period.days), f = 365 / days;
    const n = x => (x == null || x === '' || isNaN(+x)) ? 0 : +x;
    const FAC = /\bcc\b|cash\s*credit|\bo\.?d\b|overdraft|occ\b|od\s*a\/c|working\s*capital|packing\s*credit|bill\s*discount/i;
    const B = { stock: 0, debtors: 0, custAdv: 0, cashbank: 0, advances: 0, otherCA: 0, taxAsset: 0, supAdv: 0, fa: 0, invest: 0, creditors: 0, bankBorrow: 0, wcLoan: 0, termLoan: 0, unsecured: 0, taxLiab: 0, provisions: 0, otherCL: 0, capital: 0 };
    Object.values(M.ledgers).forEach(L => {
      const b = balanceAt(M, L, d1);
      switch (L.cls) {
        case 'stock': B.stock += b; break;
        case 'debtor': if (b >= 0) B.debtors += b; else B.custAdv += -b; break;
        case 'creditor': if (b <= 0) B.creditors += -b; else B.supAdv += b; break;
        case 'cash': B.cashbank += b; break;
        case 'bank': if (b >= 0) B.cashbank += b; else B.bankBorrow += -b; break;
        case 'fa': B.fa += b; break;
        case 'invest': B.invest += b; break;
        case 'advance': B.advances += b; break;
        case 'tax': if (b >= 0) B.taxAsset += b; else B.taxLiab += -b; break;
        case 'loan': { const v = -b, t = (L.parent || '') + ' ' + L.name; if (FAC.test(t)) B.wcLoan += v; else if (/unsecured|director|partner|promoter|relative|friend|inter.?corporate/i.test(t)) B.unsecured += v; else B.termLoan += v; break; }
        case 'provision': B.provisions += -b; break;
        case 'otherliab': B.otherCL += -b; break;
        case 'otherasset': B.otherCA += b; break;
        case 'capital': case 'pl': B.capital += -b; break;
      }
    });
    const stockAuto = pl.closingStock != null && Math.abs(pl.closingStock) > 0.5 ? pl.closingStock : B.stock;
    const stock = p.stock !== undefined && p.stock !== '' ? n(p.stock) : stockAuto;
    const chg = R.bankCharges.charges || 0;
    const interest = R.bankCharges.interest || Math.max(0, (pl.exp['Finance Cost'] || 0) - chg);
    const purchases = pl.byClass.purchase || 0, cons = (R.material && R.material.consumed) || purchases;
    const avgUsed = sum(R.bankInt, r => r.avgUtilised);
    const Z = ratioCore(B, { stock, profit: pl.profit, dep: pl.exp['Depreciation'] || 0, interest, charges: chg, sales: pl.totalSales, purchases, cons, days, avgUsed, capitalExProfit: true }, p);
    return Object.assign(Z, { date, fy, stockAuto, bankInt: R.bankInt, purchases, cons, otherInc: pl.totalOtherInc || 0 });
  }
  // the ratio calculation itself: works from balance-sheet figures B and profit-and-loss figures X (also used for imported figures)
  function ratioCore(B, X, p) {
    const n = x => (x == null || x === '' || isNaN(+x)) ? 0 : +x;
    const days = Math.max(1, X.days), f = 365 / days, stock = X.stock;
    const curMat = Math.min(n(p.curMat), B.termLoan);
    const CA = stock + B.debtors + B.cashbank + B.advances + B.otherCA + B.taxAsset + B.supAdv;
    const bankBor = B.bankBorrow + B.wcLoan;
    const CLother = B.creditors + B.custAdv + B.taxLiab + B.provisions + B.otherCL + curMat;
    const CL = CLother + bankBor;
    const ltDebt = B.termLoan - curMat;
    const TOL = CL + ltDebt + B.unsecured;
    const profit = X.profit, dep = X.dep, chg = X.charges, interest = X.interest, avgUsed = X.avgUsed || 0;
    const profitIn = X.capitalExProfit ? profit : 0;
    const TNWraw = B.capital + profitIn;
    const TNW = TNWraw - n(p.intang) - n(p.related) + (p.quasi ? B.unsecured : 0);
    const assets = CA + B.fa + B.invest;
    const gap = assets - (TOL + B.capital + profitIn);
    const sales = X.sales, aSales = sales * f, ebit = profit + interest, ebitda = ebit + dep;
    const purchases = X.purchases, cons = X.cons;
    const div = (a, b) => b ? a / b : null, pc = (a, b) => b ? a / b * 100 : null;
    const termAll = B.termLoan + B.unsecured, debtAll = termAll + bankBor;
    const inst = n(p.instalment);
    const inv = cons ? stock / (cons * f) * 365 : null;
    const dd = aSales ? B.debtors / aSales * 365 : null;
    const cd = purchases ? B.creditors / (purchases * f) * 365 : null;
    const limit = n(p.limit);
    const rs = [];
    const add = (group, name, value, unit, norm, test, how) => rs.push({ group, name, value, unit, norm, how, ok: value == null || !test ? null : test(value) });
    add('Liquidity', 'Current ratio', div(CA, CL), 'x', 'Not less than 1.33', v => v >= 1.33, 'Current assets ÷ current liabilities (bank borrowings included in liabilities)');
    add('Liquidity', 'Quick ratio', div(CA - stock, CL), 'x', 'Not less than 1.00', v => v >= 1, '(Current assets − stock) ÷ current liabilities');
    add('Liquidity', 'Net working capital', CA - CL, '₹', 'Positive', v => v > 0, 'Current assets − current liabilities');
    add('Leverage', 'Total outside liabilities ÷ tangible net worth (TOL/TNW)', div(TOL, TNW), 'x', 'Not more than 3.00', v => v >= 0 && v <= 3, 'All liabilities to outsiders ÷ tangible net worth');
    add('Leverage', 'Debt ÷ equity (long-term)', div(ltDebt + B.unsecured + curMat, TNW), 'x', 'Not more than 2.00', v => v >= 0 && v <= 2, 'Term loans and unsecured loans ÷ tangible net worth');
    add('Leverage', 'Total debt ÷ tangible net worth', div(debtAll, TNW), 'x', 'Not more than 3.00', v => v >= 0 && v <= 3, 'Term loans + unsecured loans + bank borrowings ÷ tangible net worth');
    add('Leverage', 'Tangible net worth', TNW, '₹', 'Positive', v => v > 0, 'Capital and reserves + profit of the year − intangibles and loans to related parties');
    add('Coverage', 'Interest coverage ratio (ICR)', div(ebit, interest), 'x', 'Not less than 2.00', v => v >= 2, '(Profit + interest) ÷ interest');
    add('Coverage', 'Debt service coverage ratio (DSCR)', interest + inst ? (profit + dep + interest) * f / (interest * f + inst) : null, 'x', 'Not less than 1.25', v => v >= 1.25, '(Profit + depreciation + interest) ÷ (interest + term-loan instalments of the year). Enter the yearly instalment in the box below.');
    add('Coverage', 'Asset coverage (net fixed assets ÷ term loans)', div(B.fa, B.termLoan), 'x', 'Not less than 1.25', v => v >= 1.25, 'Net block of fixed assets ÷ term loans');
    add('Profitability', 'Net profit margin', pc(profit, sales), '%', 'Positive', v => v > 0, 'Profit ÷ sales');
    add('Profitability', 'EBITDA margin', pc(ebitda, sales), '%', 'As high as possible', null, '(Profit + interest + depreciation) ÷ sales');
    add('Profitability', 'Return on capital employed', pc(ebit * f, TNW + debtAll), '%', 'Above the interest rate', null, 'Annualised (profit + interest) ÷ (net worth + debt)');
    add('Profitability', 'Return on net worth', pc(profit * f, TNW), '%', 'As high as possible', null, 'Annualised profit ÷ tangible net worth');
    add('Turnover', 'Debtor days', dd, 'days', 'Up to 90 days', v => v <= 90, 'Debtors ÷ annualised sales × 365');
    add('Turnover', 'Creditor days', cd, 'days', 'For information', null, 'Creditors ÷ annualised purchases × 365');
    add('Turnover', 'Inventory days', inv, 'days', 'For information', null, 'Stock ÷ annualised material used × 365');
    add('Turnover', 'Operating cycle', inv != null && dd != null ? inv + dd - (cd || 0) : null, 'days', 'For information', null, 'Inventory days + debtor days − creditor days');
    add('Turnover', 'Fixed asset turnover', div(aSales, B.fa), 'x', 'For information', null, 'Annualised sales ÷ net fixed assets');
    add('Cost of finance', 'Interest as % of sales', pc(interest, sales), '%', 'Lower is better', null, 'Interest paid to banks ÷ sales');
    add('Cost of finance', 'Bank charges as % of sales', pc(chg, sales), '%', 'Lower is better', null, 'Charges taken by banks ÷ sales');
    add('Cost of finance', 'Bank charges as % of interest', pc(chg, interest), '%', 'Lower is better', null, 'Bank charges ÷ interest paid');
    const eff = avgUsed > 0 ? interest / avgUsed * 365 / days * 100 : (X.rate != null ? X.rate : null);
    add('Cost of finance', 'Effective average rate of interest', eff, '%', 'For information', null, 'Total interest ÷ average amount borrowed during the period, per year');
    add('Cost of finance', 'Effective rate including bank charges', avgUsed > 0 ? (interest + chg) / avgUsed * 365 / days * 100 : null, '%', 'For information', null, '(Interest + bank charges) ÷ average amount borrowed, per year');
    const gapWC = CA - CLother;
    const wc = { turnover: { sales: aSales, need: aSales * 0.25, bank: aSales * 0.20, margin: aSales * 0.05 }, tandon2: { ca: CA, clOther: CLother, gap: gapWC, mpbf: 0.75 * CA - CLother }, used: bankBor, limit, utilisation: limit ? bankBor / limit * 100 : null };
    return { days, factor: f, B, stock, CA, CL, CLother, bankBor, TOL, TNW, TNWraw, ltDebt, curMat, assets, gap, profit, dep, interest, charges: chg, ebit, ebitda, sales, aSales, ratios: rs, wc, avgUsed, eff };
  }
  // figures typed or imported from Excel for a previous period -> the same ratios
  function ratiosFromFigs(F, p) {
    const g = k => +F[k] || 0;
    const B = { stock: 0, debtors: g('debtors'), custAdv: 0, cashbank: g('cashbank'), advances: 0, otherCA: g('otherCA'), taxAsset: 0, supAdv: 0, fa: g('fa'), invest: 0, creditors: g('creditors'), bankBorrow: g('bankBor'), wcLoan: 0, termLoan: g('termLoan'), unsecured: g('unsecured'), taxLiab: 0, provisions: 0, otherCL: g('otherCL'), capital: g('networth') };
    const purchases = g('purchases');
    return ratioCore(B, { stock: g('stock'), profit: g('profit'), dep: g('dep'), interest: g('interest'), charges: g('charges'), sales: g('sales'), purchases, cons: g('consumed') || purchases, days: +F.days || 365, avgUsed: 0, rate: F.rate != null && F.rate !== '' ? +F.rate : null }, p || {});
  }

  // ------------------------------------------------------------ CMA: projected operating statement, balance sheet, assessment, DP and ratios
  function figsFromBooks(M, S, date) {
    const Z = bankRatios(M, S, { date }), B = Z.B;
    return { figs: { sales: Z.sales, purchases: Z.purchases, consumed: Z.cons, otherInc: Z.otherInc, profit: Z.profit, dep: Z.dep, interest: Z.interest, charges: Z.charges, stock: Z.stock, debtors: B.debtors, creditors: B.creditors, cashbank: B.cashbank, fa: B.fa + B.invest,
      otherCA: B.advances + B.otherCA + B.taxAsset + B.supAdv, networth: Z.TNWraw, termLoan: B.termLoan, unsecured: B.unsecured, bankBor: Z.bankBor, otherCL: B.custAdv + B.taxLiab + B.provisions + B.otherCL }, days: Z.days, Z };
  }
  // A = { base: figures of the last financial year, ytd: {sales, days}, ltd: sales of the same part of last year (or null), ... assumptions }
  function cma(A) {
    const N = 6, g = k => (A.base[k] == null || A.base[k] === '' || isNaN(+A.base[k])) ? 0 : +A.base[k];
    const ov = A.ov || {}, yr = A.yr || {};
    const num = v => (v == null || v === '' || isNaN(+v)) ? null : +v;
    const pick = (key, i, calc) => { const o = ov[key] && num(ov[key][i]); return o != null ? { v: o, man: true } : { v: calc, man: false }; };
    const yv = (key, i, dflt) => { const o = yr[key] && num(yr[key][i]); return o != null ? o : dflt; };
    const L = { sales: g('sales'), purchases: g('purchases'), cons: g('consumed') || g('purchases'), otherInc: g('otherInc'), profit: g('profit'), dep: g('dep'), interest: g('interest'), stock: g('stock'), debtors: g('debtors'), creditors: g('creditors'), cash: g('cashbank'), fa: g('fa'), otherCA: g('otherCA'), nw: g('networth'), tl: g('termLoan'), un: g('unsecured'), cc: g('bankBor'), ocl: g('otherCL') };
    // balancing difference of the last year is carried in other items so that the projection starts from a balanced sheet
    const aSet = L.fa + L.stock + L.debtors + L.cash + L.otherCA, fSet = L.nw + L.tl + L.un + L.cc + L.creditors + L.ocl, gap = aSet - fSet;
    if (gap > 0) L.ocl += gap; else L.otherCA += -gap;
    const exp0 = A.base.otherExp != null && A.base.otherExp !== '' && !L.profit ? g('otherExp') : (L.sales + L.otherInc - L.cons - L.dep - L.interest - L.profit);
    const d0 = {
      stockDays: L.cons ? L.stock / L.cons * 365 : 0, debDays: L.sales ? L.debtors / L.sales * 365 : 0, credDays: L.purchases || L.cons ? L.creditors / (L.purchases || L.cons) * 365 : 0,
      cogsPct: L.sales ? L.cons / L.sales * 100 : 0, expPct: L.sales ? exp0 / L.sales * 100 : 0, incPct: L.sales ? L.otherInc / L.sales * 100 : 0,
      depRate: L.fa + L.dep ? L.dep / (L.fa + L.dep) * 100 : 0, ccRate: (L.cc + L.tl) > 0 && L.interest ? Math.min(14, Math.max(8, Math.round(L.interest / (L.cc + L.tl) * 200) / 2)) : 10.5
    };
    const T = Object.assign({}, d0, A.rates || {});
    ['stockDays', 'debDays', 'credDays', 'cogsPct', 'expPct', 'incPct', 'depRate', 'ccRate'].forEach(k => { const v = num((A.rates || {})[k]); T[k] = v != null ? v : d0[k]; });
    const tlRate = num(A.tlRate) != null ? +A.tlRate : T.ccRate, tax = num(A.tax) != null ? +A.tax : 0, gAll = num(A.growth) != null ? +A.growth : 10, cashLevel = num(A.cashLevel) != null ? +A.cashLevel : L.cash;
    const sm = num(A.sm) != null ? +A.sm : 25, dm = num(A.dm) != null ? +A.dm : 40, cut = num(A.cut) != null ? +A.cut : 90;
    const cols = [];
    // year 0: last year actual
    cols.push({ i: 0, sales: L.sales, cogs: L.cons, purchases: L.purchases || L.cons, gp: L.sales - L.cons, exp: exp0, otherInc: L.otherInc, dep: L.dep, interestCC: L.interest, interestTL: 0, interest: L.interest, pbt: L.profit, tax: 0, pat: L.profit,
      fa: L.fa, stock: L.stock, debtors: L.debtors, otherCA: L.otherCA, cash: L.cash, nw: L.nw, tl: L.tl, un: L.un, creditors: L.creditors, ocl: L.ocl, cc: L.cc, growth: null, stockDays: d0.stockDays, debDays: d0.debDays, credDays: d0.credDays, capex: 0, repay: 0, drawings: 0, newCap: 0, man: {} });
    const ytd = A.ytd || null; let salesNote = null;
    for (let i = 1; i < N; i++) {
      const P = cols[i - 1], c = { i, man: {} };
      const gr = yv('growth', i, gAll); c.growth = gr;
      let sCalc = P.sales * (1 + gr / 100);
      if (i === 1 && ytd && ytd.sales > 0) {
        const ann = ytd.sales / Math.max(0.01, ytd.days / 365), ly = L.sales * (1 + gr / 100);
        salesNote = { annualised: ann, lastYearPlus: ly };
        if (A.basis === 'ytd') sCalc = ann; else if (A.basis === 'lower') sCalc = Math.min(ann, ly); else if (A.basis === 'higher') sCalc = Math.max(ann, ly); else sCalc = ly;
      }
      const sp = pick('sales', i, sCalc); c.sales = sp.v; c.man.sales = sp.man;
      if (sp.man && P.sales) c.growth = (c.sales / P.sales - 1) * 100;
      c.stockDays = yv('stockDays', i, T.stockDays); c.debDays = yv('debDays', i, T.debDays); c.credDays = yv('credDays', i, T.credDays);
      const cg = pick('cogs', i, c.sales * yv('cogsPct', i, T.cogsPct) / 100); c.cogs = cg.v; c.man.cogs = cg.man; c.gp = c.sales - c.cogs;
      const ex = pick('exp', i, c.sales * yv('expPct', i, T.expPct) / 100); c.exp = ex.v; c.man.exp = ex.man;
      const oi = pick('otherInc', i, c.sales * yv('incPct', i, T.incPct) / 100); c.otherInc = oi.v; c.man.otherInc = oi.man;
      c.capex = yv('capex', i, 0); c.repay = yv('repay', i, 0); c.drawings = yv('drawings', i, 0); c.newCap = yv('newCap', i, 0);
      const dp = pick('dep', i, P.fa * yv('depRate', i, T.depRate) / 100); c.dep = dp.v; c.man.dep = dp.man;
      c.fa = P.fa + c.capex - c.dep;
      const st0 = pick('stock', i, c.cogs * c.stockDays / 365); c.stock = st0.v; c.man.stock = st0.man;
      const de = pick('debtors', i, c.sales * c.debDays / 365); c.debtors = de.v; c.man.debtors = de.man;
      c.purchases = Math.max(0, c.cogs + c.stock - P.stock);
      const cr = pick('creditors', i, c.purchases * c.credDays / 365); c.creditors = cr.v; c.man.creditors = cr.man;
      c.otherCA = P.otherCA; c.ocl = P.ocl; c.un = P.un; c.tl = Math.max(0, P.tl - c.repay);
      // interest and the cash credit need depend on each other: work them out in a few rounds
      let cc = P.cc, intCC = 0, intTL = 0, pbt = 0, taxv = 0, pat = 0, nw = 0, cash = cashLevel;
      for (let it = 0; it < 30; it++) {
        intCC = T.ccRate / 100 * (P.cc + cc) / 2; intTL = tlRate / 100 * (P.tl + c.tl) / 2;
        const ip = pick('interest', i, intCC + intTL); const interest = ip.v;
        pbt = c.sales + c.otherInc - c.cogs - c.exp - c.dep - interest; taxv = pbt > 0 ? pbt * tax / 100 : 0; pat = pbt - taxv;
        nw = P.nw + pat - c.drawings + c.newCap;
        const need = (c.fa + c.stock + c.debtors + c.otherCA + cashLevel) - (nw + c.tl + c.un + c.creditors + c.ocl);
        const ncc = Math.max(0, need); cash = cashLevel + Math.max(0, -need);
        if (Math.abs(ncc - cc) < 0.5 && it > 1) { cc = ncc; c.interest = interest; c.man.interest = ip.man; break; }
        cc = ncc; c.interest = interest; c.man.interest = ip.man;
      }
      const cashp = pick('cash', i, cash); if (cashp.man) { cash = cashp.v; }
      c.interestCC = intCC; c.interestTL = intTL; c.pbt = pbt; c.tax = taxv; c.pat = pat; c.nw = nw; c.cc = cc; c.cash = cash; c.man.cash = cashp.man;
      cols.push(c);
    }
    // assessment, DP, ratios for every year
    cols.forEach((c, i) => {
      const nxt = cols[i + 1], curMat = nxt ? Math.min(c.tl, nxt.repay) : 0;
      c.curMat = curMat;
      c.CA = c.stock + c.debtors + c.otherCA + c.cash; c.CLother = c.creditors + c.ocl + curMat;
      c.totalAssets = c.CA + c.fa; c.totalLiab = c.nw + c.tl + c.un + c.creditors + c.ocl + c.cc; c.diff = c.totalAssets - c.totalLiab;
      c.wcGapTrade = c.stock + c.debtors - c.creditors;
      c.gap = c.CA - c.CLother;
      c.mpbf1 = 0.75 * c.gap; c.mpbf2 = 0.75 * c.CA - c.CLother; c.mpbfT = 0.20 * c.sales;
      const m = A.method === 'tandon1' ? c.mpbf1 : A.method === 'turnover' ? c.mpbfT : c.mpbf2;
      c.assessed = Math.max(0, m); c.ccNeed = c.cc;
      c.limit = c.assessed; c.ownFundShort = Math.max(0, c.ccNeed - c.assessed); c.ebitda = c.gp - c.exp + c.otherInc;
      const debDays = c.sales ? c.debtors / c.sales * 365 : 0;
      c.debEligible = debDays > cut && debDays > 0 ? c.debtors * cut / debDays : c.debtors;
      c.dpStock = c.stock * (1 - sm / 100); c.dpDeb = c.debEligible * (1 - dm / 100); c.dp = c.dpStock + c.dpDeb;
      c.dpAllowed = Math.min(c.dp, c.assessed || c.dp); c.dpHead = c.dpAllowed - c.ccNeed;
      const stockDaysA = c.cogs ? c.stock / c.cogs * 365 : null, credA = c.purchases ? c.creditors / c.purchases * 365 : null;
      c.chkStock = stockDaysA; c.chkDeb = debDays; c.chkCred = credA;
      const inst = i === 0 ? 0 : c.repay, intr = c.interest;
      c.dscr = (intr + inst) ? (c.pat + c.dep + intr) / (intr + inst) : null; c.icr = intr ? (c.pat + intr + c.tax) / intr : null;
      const TOL = c.CLother + c.cc + (c.tl - curMat) + c.un, TNW = c.nw;
      c.cr = (c.cc + c.CLother) ? c.CA / (c.cc + c.CLother) : null; c.qr = (c.cc + c.CLother) ? (c.CA - c.stock) / (c.cc + c.CLother) : null; c.tol = TNW > 0 ? TOL / TNW : null;
      c.de = TNW > 0 ? (c.tl + c.un) / TNW : null; c.npm = c.sales ? c.pat / c.sales * 100 : null; c.gpm = c.sales ? c.gp / c.sales * 100 : null;
      c.roce = (c.nw + c.tl + c.un + c.cc) ? (c.pat + c.interest + c.tax) / (c.nw + c.tl + c.un + c.cc) * 100 : null; c.nwc = c.CA - (c.cc + c.CLother);
    });
    return { cols, L, T, tlRate, tax, gAll, cashLevel, sm, dm, cut, gap, salesNote, d0, exp0 };
  }
  const api = { cma, figsFromBooks, ratiosFromFigs, bankRatios, payables, msod, stateName, stateOfText, stateFromGSTIN, STATES, parseCSV, buildModel, analyse, fyList, defaultPeriod, suggestMappings, effectiveMap, balanceAt, HEADS, SALES_TYPES, UNALLOC, fyOf, addDays };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.TallyEngine = api;
})(this);
