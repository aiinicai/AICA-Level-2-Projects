/* Statutory engine: TDS (Income-tax Act 1961 and the Income-tax Act 2025 section 393 references), challans, exceptions.
   Pure functions over the model built by engine.js. No screen code here. */
(function (root) {
  'use strict';
  const r0 = v => Math.round(v * 100) / 100, addD = (s, n) => { const d = new Date(s + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const dmy = s => s ? s.slice(8, 10) + '-' + MON[+s.slice(5, 7) - 1] + '-' + s.slice(0, 4) : '';

  // ---- the section catalogue. id = old section (used on returns up to FY 2025-26); ref = Income-tax Act 2025 reference (from 1 April 2026); code = payment code on Forms 140 / 138 / 144
  // rate = normal rate (%); rate2 = rate for individual / HUF where different; thr = threshold text; thrAmt = single payment threshold; thrYr = yearly aggregate threshold
  const SEC = [
    { id: '192', ref: '392', tbl: 'Form 138 (salary)', code: '', name: 'Salary', rate: 0, thr: 'As per slab / regime', kw: /\b(salary|salaries|wages? to staff|staff salary|bonus|leave encash)/i, form: '138' },
    { id: '194C-1', old: '194C', ref: '393(1) Sl. 6(i)', code: '1023', name: 'Contractor / sub-contractor: individual or HUF', rate: 1, thr: '30,000 single / 1,00,000 yearly', thrAmt: 30000, thrYr: 100000, form: '140' },
    { id: '194C', old: '194C', ref: '393(1) Sl. 6(i)', code: '1024', name: 'Contractor / sub-contractor: company, firm and others', rate: 2, thr: '30,000 single / 1,00,000 yearly', thrAmt: 30000, thrYr: 100000, kw: /contract|sub.?contract|labou?r (contract|payment|charges)|civil|erection|fabricat|transport|freight|carriage|cartage|loading|unloading|work done|job work|manpower|security (service|charges)|housekeeping|advertis/i, form: '140' },
    { id: '194J-a', old: '194J(a)', ref: '393(1) Sl. 6(iii)', code: '1026', name: 'Fees for technical services, call centre, film royalty', rate: 2, thr: '50,000 yearly', thrYr: 50000, kw: /technical (fee|service)|testing|call.?cent|calibration|inspection (fee|charges)/i, form: '140' },
    { id: '194J-b', old: '194J(b)', ref: '393(1) Sl. 6(iii)', code: '1027', name: 'Professional fees, other royalty, non-compete fee', rate: 10, thr: '50,000 yearly', thrYr: 50000, kw: /professional|legal|audit fee|auditor|consult|architect|advocate|engineer(ing)? fee|doctor|software (dev|fee)|accounting|retainer|cs fee|ca fee|valuation|design fee|liaison/i, form: '140' },
    { id: '194J-d', old: '194J', ref: '393(1) Sl. 6(iii)', code: '1028', name: "Director's fees / commission (not salary)", rate: 10, thr: 'Nil', thrYr: 0, kw: /director'?s? (fee|sitting|commission)/i, form: '140' },
    { id: '194I-a', old: '194I(a)', ref: '393(1) Sl. 2(ii)', code: '1008', name: 'Rent: plant, machinery, equipment', rate: 2, thr: '50,000 per month or part', thrMonth: 50000, kw: /(machin|plant|equipment|jcb|crane|vehicle|excavator|mixer|shuttering|scaffolding)[a-z ]*(hir|rent|lease)|hir(e|ing)[a-z ]*(charges)?[a-z ]*(machin|plant|equip|vehicle|crane)|machinery hiring|machine rent|equipment rent/i, form: '140' },
    { id: '194I-b', old: '194I(b)', ref: '393(1) Sl. 2(ii)', code: '1009', name: 'Rent: land, building, furniture, fittings', rate: 10, thr: '50,000 per month or part', thrMonth: 50000, kw: /\brent\b|lease rent|godown|office rent|shop rent|room rent|guest house|warehouse|hostel|accommodation/i, form: '140' },
    { id: '194H', old: '194H', ref: '393(1) Sl. 1(ii)', code: '1006', name: 'Commission or brokerage', rate: 2, thr: '20,000 yearly', thrYr: 20000, kw: /commission|brokerage|agency fee/i, form: '140' },
    { id: '194A-o', old: '194A', ref: '393(1) Sl. 5(iii)', code: '1022', name: 'Interest other than on securities (not bank)', rate: 10, thr: '10,000 yearly', thrYr: 10000, kw: /interest (on|paid)[a-z ]*(loan|unsecured|deposit|director|partner|capital|vendor|supplier|creditor|mobilisation|advance)|interest to (director|shareholder|party)/i, form: '140' },
    { id: '194Q', old: '194Q', ref: '393(1) Sl. 8(ii)', code: '1031', name: 'Purchase of goods (buyer turnover above 10 crore)', rate: 0.1, thr: '50 lakh per seller per year, on the excess', thrYr: 5000000, base: 'excess', form: '140' },
    { id: '194R', old: '194R', ref: '393(1) Sl. 8(iv)', code: '1033', name: 'Benefit or perquisite in business', rate: 10, thr: '20,000 yearly', thrYr: 20000, kw: /gift|incentive in kind|perquisite|freebie|business promotion/i, form: '140' },
    { id: '194D', old: '194D', ref: '393(1) Sl. 1(i)', code: '1005', name: 'Insurance commission', rate: 2, rate2: 2, thr: '20,000 yearly', thrYr: 20000, form: '140' },
    { id: '194M', old: '194M', ref: '393(1) Sl. 6(ii)', code: '', name: 'Contract / professional by individual or HUF (Form 141)', rate: 2, thr: '50 lakh yearly', thrYr: 5000000, form: '141' },
    { id: '194T', old: '194T', ref: '393(3) Sl. 7', code: '1067', name: 'Partner: salary, remuneration, commission, bonus, interest', rate: 10, thr: '20,000 yearly', thrYr: 20000, kw: /partner'?s? (salary|remuneration|interest|commission|bonus)|remuneration to partner|interest on partner/i, form: '140' },
    { id: '195', old: '195', ref: '393(2)', code: '', name: 'Payment to non-resident (Form 144)', rate: 0, thr: 'No threshold; rate by nature and treaty', kw: /foreign|non.?resident|overseas|import (fee|service)/i, form: '144' },
    { id: 'OTHER', old: '', ref: '', code: '', name: 'Not specified: choose the section', rate: 0, thr: '', form: '140' }
  ];
  const SECBYID = {}; SEC.forEach(s => { SECBYID[s.id] = s; });
  // every label shown to the user is the Income-tax Act 2025 reference; the 1961 section is kept only as sec.old for reference
  const NEWLAB = s => !s ? '' : s.id === 'OTHER' ? 'Section not specified' : s.id === '192' ? '392 (Form 138)' : s.id === '195' ? '393(2) (Form 144)' : (s.ref || s.id) + (s.code ? ' [' + s.code + ']' : '');
  const secLabel = NEWLAB;

  // ---- helpers
  const panType = p => { p = (p || '').toUpperCase(); return /^[A-Z]{5}\d{4}[A-Z]$/.test(p) ? p[3] : ''; };
  const panKind = t => ({ C: 'Company', P: 'Individual', H: 'HUF', F: 'Firm / LLP', A: 'AOP / BOI', T: 'Trust', B: 'AOP / BOI', L: 'Local authority', J: 'Artificial juridical person', G: 'Government' })[t] || '';
  const isIndHuf = t => t === 'P' || t === 'H';
  const fyOfDate = d => { const y = +d.slice(0, 4), m = +d.slice(5, 7); return m >= 4 ? y : y - 1; };
  const qtrOf = d => { const m = +d.slice(5, 7); return m >= 4 && m <= 6 ? 1 : m >= 7 && m <= 9 ? 2 : m >= 10 ? 3 : 4; };
  const qtrDue = (fy, q) => ({ 1: fy + '-07-31', 2: fy + '-10-31', 3: (fy + 1) + '-01-31', 4: (fy + 1) + '-05-31' })[q];
  // deposit due date: the 7th of the next month; for March the 30th of April
  const depositDue = d => { const y = +d.slice(0, 4), m = +d.slice(5, 7); if (m === 3) return y + '-04-30'; const ny = m === 12 ? y + 1 : y, nm = m === 12 ? 1 : m + 1; return ny + '-' + String(nm).padStart(2, '0') + '-07'; };
  const actAfter = d => d >= '2026-04-01' ? '2025' : '1961';   // the Income-tax Act 2025 applies from 1 April 2026

  function narrParty(narr) {
    const nm = (narr || '').match(/(?:paid\/payable to|paid or payable to|paid to|payable to|credited to|charges to|fee to|from|to)\s+(M\/s\.?\s+)?([A-Z][A-Za-z0-9.&' \-]{2,60}?)(?:,|\s+vide\b|\s+TDS\b|\s+against\b|\s+for\b|\s+towards\b|\s+being\b|$)/);
    return nm ? nm[2].trim().replace(/[.\s]+$/, '') : '';
  }
  function isTds(L) { return L && L.cls === 'tax' && L.gst === 'tds'; }
  function tdsKind(L) { return /\btcs\b|collected at source/i.test(L.name) ? 'TCS' : /receivable|\bon sales|deducted by|credit of|advance tax|tds (a\/c )?\(?asset/i.test(L.name) || (L.parent && /current assets|loans & advances|advance/i.test(L.parent) && !/payable/i.test(L.name)) ? 'RECEIVABLE' : 'PAYABLE'; }
  function secFromText(t) {
    t = t || '';
    const m = t.match(/\b(19[2-5][A-Z]{0,2}|194[\- ]?[A-Z]{1,2}|393|392)\b[\s\-]*\(?([abd]|[0-9])?\)?/i);
    if (!m) return null;
    let id = m[1].toUpperCase().replace(/[\- ]/g, ''), sub = (m[2] || '').toLowerCase();
    if (id === '194IA' || id === '194IB') return null;
    if (id === '194I') return SECBYID[sub === 'a' ? '194I-a' : '194I-b'];
    if (id === '194J') return SECBYID[sub === 'a' ? '194J-a' : sub === 'd' ? '194J-d' : '194J-b'];
    if (id === '194C') return SECBYID['194C'];
    if (id === '194A') return SECBYID['194A-o'];
    return SECBYID[id] || null;
  }
  function secFromName(name) { for (const s of SEC) if (s.kw && s.kw.test(name)) return s; return null; }
  function secFromRate(r, gross) { if (!gross) return null; const p = r / gross * 100; if (Math.abs(p - 0.1) < 0.03) return SECBYID['194Q']; if (Math.abs(p - 1) < 0.08) return SECBYID['194C-1']; if (Math.abs(p - 2) < 0.08) return SECBYID['194C']; if (Math.abs(p - 10) < 0.3) return SECBYID['194J-b']; return null; }

  const fam = id => { const s = SECBYID[id]; const o = (s && (s.old || s.id)) || id; return /^194I/.test(o) ? o : o.replace(/\(.*$/, ''); };
  // ---------------------------------------------------------------- the main TDS analysis
  function tds(M, per, S) {
    S = S || {}; const MAP = S.tdsMap || {}, PAN = S.tdsPan || {};
    const from = per.from, to = per.to, inP = d => d >= from && d <= to;
    const Lg = n => M.ledgers[n] || {};
    const rows = [], challans = [], ledgersT = {};
    Object.values(M.ledgers).forEach(L => { if (isTds(L)) ledgersT[L.name] = { name: L.name, kind: tdsKind(L), open: L.open || 0, close: L.close || 0, sec: secFromText(L.name) || null }; });
    const tdsLedgers = Object.keys(ledgersT);
    M.vouchers.forEach(V => {
      if (V.date < from || V.base === 'Contra') return;
      const tl = V.lines.filter(l => ledgersT[l.ledger] && ledgersT[l.ledger].kind === 'PAYABLE');
      if (!tl.length) return;
      // ---- deduction: TDS ledger credited
      const cr = tl.filter(l => l.amt < 0), dr = tl.filter(l => l.amt > 0);
      if (cr.length && V.date <= to) {
        const pl = V.lines.filter(l => { const L = Lg(l.ledger); return !isTds(L) && L.cls !== 'tax' && L.cls !== 'bank' && L.cls !== 'cash'; });
        const baseLines = pl.filter(l => { const c = Lg(l.ledger).cls; return l.amt > 0 && c !== 'creditor' && c !== 'debtor'; });
        const partyLn = V.lines.find(l => Lg(l.ledger).cls === 'creditor' || Lg(l.ledger).cls === 'debtor' || Lg(l.ledger).cls === 'other' && l.ledger === V.party) || null;
        let partyName = (partyLn && partyLn.ledger) || V.party || '';
        let partyFromNarr = false;
        if (!partyLn && (Lg(partyName).cls === 'bank' || Lg(partyName).cls === 'cash' || !partyName)) {
          const nm = (V.narr || '').match(/(?:paid\/payable to|paid or payable to|paid to|payable to|credited to|charges to|fee to|from|to)\s+(M\/s\.?\s+)?([A-Z][A-Za-z0-9.&' \-]{2,60}?)(?:,|\s+vide\b|\s+TDS\b|\s+against\b|\s+for\b|\s+towards\b|\s+being\b|$)/);
          if (nm) { partyName = nm[2].trim().replace(/[.\s]+$/,''); partyFromNarr = true; } else partyName = '(party not identified)';
        }
        let gross, nature, via = 'expense voucher';
        if (baseLines.length) { gross = baseLines.reduce((a, l) => a + l.amt, 0); nature = baseLines.slice().sort((a, b) => b.amt - a.amt).map(l => l.ledger).slice(0, 2).join(', '); }
        else { const pd = pl.filter(l => l.amt > 0); gross = pd.reduce((a, l) => a + l.amt, 0); nature = 'As per party (payment voucher, no expense ledger)'; via = 'payment voucher'; }
        const tdsTot = cr.reduce((a, l) => a - l.amt, 0);
        cr.forEach(l => {
          const share = tdsTot ? -l.amt / tdsTot : 1, g = gross * share, t = -l.amt, TL = ledgersT[l.ledger];
          
          const P = Lg(partyName), pan = (PAN[partyName] || P.pan || '').toUpperCase().trim(), pt = panType(pan);
          // section: your choice for the party, then your choice for the expense ledger, then the TDS ledger name, then the expense name, then the rate
          const baseName = baseLines.length ? baseLines.slice().sort((a, b) => b.amt - a.amt)[0].ledger : '';
          let sec = null, srcS = '';
          if (MAP['P:' + partyName]) { sec = SECBYID[MAP['P:' + partyName]]; srcS = 'your choice (party)'; }
          else if (baseName && MAP['L:' + baseName]) { sec = SECBYID[MAP['L:' + baseName]]; srcS = 'your choice (expense ledger)'; }
          else if (MAP['T:' + l.ledger]) { sec = SECBYID[MAP['T:' + l.ledger]]; srcS = 'your choice (TDS ledger)'; }
          else if ((sec = secFromText(l.ledger))) srcS = 'TDS ledger name';
          else if ((sec = secFromText(V.narr))) srcS = 'narration';
          else if (baseName && (sec = secFromName(baseName))) srcS = 'expense ledger name';
          else if ((sec = secFromName(partyName))) srcS = 'party name';
          else if ((sec = secFromRate(t, g))) srcS = 'rate of deduction';
          if (sec && sec.id === '194C' && isIndHuf(pt)) sec = SECBYID['194C-1'];
          if (sec && sec.id === '194C-1' && pt && !isIndHuf(pt)) sec = SECBYID['194C'];
          if (!sec) { sec = SECBYID.OTHER; srcS = 'not specified'; }
          if (sec.id === '192') partyName = 'Employees (salary: see Form 138)';
          const rate = g ? t / g * 100 : 0;
          const exp = sec.rate ? sec.rate : null;
          rows.push({ date: V.date, vtype: V.type, vno: V.no, ref: V.ref || '', key: V.key, party: partyName, pan, panKind: panKind(pt), gstin: P.gstin || '', nature, gross: r0(g), tds: r0(t), rate: Math.round(rate * 100) / 100, expRate: exp, sec: sec.id, secOld: NEWLAB(sec), sec1961: sec.old || sec.id, secRef: sec.ref || '', code: sec.code || '', secName: sec.name, secSrc: srcS, tdsLedger: l.ledger, via, form: sec.form, q: qtrOf(V.date), fy: fyOfDate(V.date), act: actAfter(V.date), narr: V.narr || '', partyFromNarr });
        });
      }
      // ---- challan: TDS ledger debited (paid to the government) from bank / cash, or adjusted
      dr.forEach(l => {
        const oth = V.lines.filter(x => x !== l && x.amt > 0 && !(ledgersT[x.ledger])), intr = oth.filter(x => /interest|penalt|late fee|fee u\/s|234e|201/i.test(x.ledger)).reduce((a, x) => a + x.amt, 0);
        const txt = (V.ref || '') + ' ' + (V.narr || ''), bsr = (txt.match(/\bbsr[^0-9]{0,12}(\d{7})\b/i) || txt.match(/\b(\d{7})\b/) || [])[1] || '', ser = (txt.match(/(?:challan|chl|serial|cin|ch\.?\s?no)[^0-9]{0,12}(\d{3,6})\b/i) || [])[1] || '';
        const bk = V.lines.find(x => x.amt < 0 && (Lg(x.ledger).cls === 'bank' || Lg(x.ledger).cls === 'cash'));
        const sec = secFromText(l.ledger) || secFromText(V.narr) || (ledgersT[l.ledger] && ledgersT[l.ledger].sec) || null;
        challans.push({ date: V.date, vtype: V.type, vno: V.no, key: V.key, ledger: l.ledger, sec: sec ? sec.id : '', secOld: sec ? NEWLAB(sec) : '', amount: r0(l.amt), interest: r0(intr), bank: bk ? bk.ledger : '', bsr, serial: ser, ref: V.ref || '', narr: V.narr || '', q: qtrOf(V.date), fy: fyOfDate(V.date) });
      });
    });
    rows.sort((a, b) => a.date < b.date ? -1 : 1); challans.sort((a, b) => a.date < b.date ? -1 : 1);
    // ---- match deposits to deductions, section by section, oldest first (a deposit made in a month can clear earlier months)
    const bySec = {};
    rows.forEach(r => { (bySec[fam(r.sec)] = bySec[fam(r.sec)] || { dd: [], ch: [] }).dd.push(r); });
    const unspecCh = challans.filter(c => !c.sec);
    challans.forEach(c => { if (c.sec) (bySec[fam(c.sec)] = bySec[fam(c.sec)] || { dd: [], ch: [] }).ch.push(c); });
    const openLiab = {}; Object.values(ledgersT).forEach(T => { if (T.kind === 'PAYABLE' && T.open < -0.5 && T.sec) openLiab[fam(T.sec.id)] = (openLiab[fam(T.sec.id)] || 0) - T.open; });
    const allPaid = challans.reduce((a, c) => a + c.amount, 0);
    // deposits without a section are applied oldest-first to whatever section is still outstanding
    let pool = unspecCh.slice().map(c => ({ date: c.date, left: c.amount }));
    Object.keys(bySec).forEach(k => {
      const g = bySec[k]; let ci = 0, cl = g.ch.map(c => ({ date: c.date, left: c.amount }));
      // deposits made in this period for TDS deducted in the previous year (opening balance of the TDS ledger) clear the old liability first
      let ol = (!M.booksFrom || from <= M.booksFrom) ? openLiab[k] || 0 : 0;
      while (ol > 0.5 && cl.length) { const c = cl[0], x = Math.min(c.left, ol); c.left -= x; ol -= x; if (c.left <= 0.5) cl.shift(); }
      g.dd.forEach(r => {
        let need = r.tds, lastDate = '';
        const take = arr => { while (need > 0.5 && arr.length) { const c = arr[0]; if (c.left <= 0.5) { arr.shift(); continue; } const x = Math.min(c.left, need); c.left -= x; need -= x; lastDate = c.date > lastDate ? c.date : lastDate; if (c.left <= 0.5) arr.shift(); } };
        take(cl); if (need > 0.5) take(pool);
        r.paid = r0(r.tds - Math.max(0, need)); r.unpaid = r0(Math.max(0, need)); r.paidOn = need <= 0.5 ? lastDate : ''; r.due = depositDue(r.date);
        r.lateDays = need <= 0.5 ? Math.max(0, Math.round((new Date(lastDate) - new Date(r.due)) / 864e5)) : (to > r.due ? Math.round((new Date(to) - new Date(r.due)) / 864e5) : 0);
        r.status = need > 0.5 ? (to > r.due ? 'Not deposited, overdue' : 'Not yet due') : (r.lateDays > 0 ? 'Deposited late' : 'Deposited on time');
        // interest u/s 201(1A): 1% per month from deduction to deposit; 1.5% per month for the period after the due date (month or part of a month)
        const ed = need <= 0.5 ? lastDate : to, mons = Math.max(1, Math.ceil((new Date(ed) - new Date(r.date)) / 2592e6));
        r.int201 = r.lateDays > 0 || need > 0.5 ? r0((need <= 0.5 ? r.tds : r.unpaid) * 0.015 * Math.max(1, Math.ceil((new Date(ed) - new Date(r.due)) / 2592e6))) : 0;
      });
    });
    // ---- exceptions
    const ex = [];
    const grp = (arr, f) => arr.reduce((o, r) => { const k = f(r); (o[k] = o[k] || []).push(r); return o; }, {});
    const s0 = r => SECBYID[r.sec];
    rows.forEach(r => {
      if (r.sec === '192') return;
      if (!r.pan) ex.push({ type: 'PAN not in Tally', sev: 'High', party: r.party, sec: r.secOld, amount: r.tds, detail: 'TDS ' + r.tds + ' deducted but no PAN on the party ledger. Without PAN the rate is the higher of the table rate or 20% (section 397(2)); purchases of goods under serial 8(ii) and some others are capped at 5%. Fill the PAN in the ledger or in the table below.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      else if (!/^[A-Z]{5}\d{4}[A-Z]$/.test(r.pan)) ex.push({ type: 'PAN format wrong', sev: 'High', party: r.party, sec: r.secOld, amount: r.tds, detail: 'PAN "' + r.pan + '" is not in the format AAAAA9999A.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      if (!r.pan && s0(r) && r.rate < Math.max(20, s0(r).rate)) ex.push({ type: 'Deducted below 20% (no PAN)', sev: 'High', party: r.party, sec: r.secOld, amount: r0(r.gross * 0.2 - r.tds), detail: 'No PAN, so tax must be deducted at the higher of the section rate or 20% (section 397(2) of the Income-tax Act 2025). Deducted ' + r.rate + '%.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      if (r.sec === 'OTHER') ex.push({ type: 'Section not specified', sev: 'High', party: r.party, sec: '-', amount: r.tds, detail: 'The section could not be found from the Tally entries. Choose it in the section table; the return cannot be prepared without it.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      const s = SECBYID[r.sec];
      if (s && s.rate && r.gross > 0 && s.base !== 'excess' && r.rate < s.rate * 0.97 && r.pan) ex.push({ type: 'Short deduction', sev: 'High', party: r.party, sec: r.secOld, amount: r0(r.gross * s.rate / 100 - r.tds), detail: 'Deducted at ' + r.rate + '% but the rate is ' + s.rate + '%. Shortfall ' + r0(r.gross * s.rate / 100 - r.tds) + '.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      if (s && s.rate && r.gross > 0 && r.rate > s.rate * 1.03 && r.pan) ex.push({ type: 'Higher rate than the section', sev: 'Info', party: r.party, sec: r.secOld, amount: r0(r.tds - r.gross * s.rate / 100), detail: 'Deducted at ' + r.rate + '% against ' + s.rate + '%. Check if a lower or higher rate applies (no PAN, section 206AA / 206AB).', date: r.date, voucher: r.vtype + ' ' + r.vno });
      if (r.status === 'Not deposited, overdue') ex.push({ type: 'TDS not deposited', sev: 'High', party: r.party, sec: r.secOld, amount: r.unpaid, detail: 'Deducted on ' + dmy(r.date) + ', due ' + dmy(r.due) + ', not deposited (' + r.lateDays + ' days). Interest under section 398 about ' + r.int201 + '.', date: r.date, voucher: r.vtype + ' ' + r.vno });
      if (r.status === 'Deposited late') ex.push({ type: 'Deposited late', sev: 'Medium', party: r.party, sec: r.secOld, amount: r.tds, detail: 'Deposited ' + r.lateDays + ' days after the due date ' + dmy(r.due) + '. Interest under section 398 about ' + r.int201 + '.', date: r.date, voucher: r.vtype + ' ' + r.vno });
    });
    // ---- possible non-deduction: expense ledgers that attract TDS by name, grouped by party, above the threshold with no TDS
    const cand = {};
    M.vouchers.forEach(V => {
      if (!inP(V.date) || V.base === 'Contra' || V.base === 'Receipt') return;
      if (V.lines.some(l => ledgersT[l.ledger] && ledgersT[l.ledger].kind === 'PAYABLE' && l.amt < 0)) return;      // TDS already deducted in this voucher
      const dl = V.lines.filter(l => l.amt > 0 && ['dexp', 'iexp', 'purchase'].indexOf(Lg(l.ledger).cls) >= 0);
      if (!dl.length) return;
      const pl = V.lines.find(l => l.amt < 0 && (Lg(l.ledger).cls === 'creditor' || Lg(l.ledger).cls === 'other'));
      let party = (pl && pl.ledger) || V.party || '';
      if (Lg(party).cls === 'bank' || Lg(party).cls === 'cash' || !party) party = narrParty(V.narr) || '(party not identified: paid from bank or cash)';
      dl.forEach(l => {
        const isPur = Lg(l.ledger).cls === 'purchase';
        let sec = MAP['L:' + l.ledger] ? SECBYID[MAP['L:' + l.ledger]] : (MAP['P:' + party] ? SECBYID[MAP['P:' + party]] : (isPur ? (S.tds194Q ? SECBYID['194Q'] : null) : secFromName(l.ledger)));
        if (!sec || sec.id === 'OTHER' || sec.id === '192' || sec.id === '195') return;
        if (/^194A/.test(sec.id) && /term loan|cc limit|cash credit|overdraft|\bOD\b|bank|financial institution|nbfc|housing finance|debenture/i.test(l.ledger + ' ' + party)) return;      // interest to a bank or financial institution is outside 194A (section 194A(3)(iii))
        const k = party + '|' + sec.id; const c = cand[k] = cand[k] || { party, sec: sec.id, gross: 0, months: {}, n: 0, ledgers: {} };
        c.gross += l.amt; c.n++; c.ledgers[l.ledger] = 1; const mk = V.date.slice(0, 7); c.months[mk] = (c.months[mk] || 0) + l.amt;
      });
    });
    const dedParty = {}; rows.forEach(r => { dedParty[r.party + '|' + r.sec] = 1; dedParty[r.party] = (dedParty[r.party] || 0) + r.gross; });
    const dedG = {}; rows.forEach(r => { dedG[r.party + '|' + r.sec] = (dedG[r.party + '|' + r.sec] || 0) + r.gross; });
    const nonDed = [];
    Object.values(cand).forEach(c => {
      const s = SECBYID[c.sec];
      const P = Lg(c.party), pt = panType(P.pan);
      let over = false;
      if (s.thrMonth) over = Object.keys(c.months).some(m => c.months[m] > s.thrMonth); else if (s.thrYr != null) over = (c.gross + (dedG[c.party + '|' + c.sec] || 0)) > s.thrYr; else over = true;
      if (!over) return;
      const base = s.base === 'excess' ? c.gross - s.thrYr : c.gross, rate = s.id === '194C' && isIndHuf(pt) ? 1 : s.rate;
      nonDed.push({ party: c.party, pan: P.pan || '', sec: NEWLAB(s), ref: s.ref, nature: Object.keys(c.ledgers).slice(0, 2).join(', '), gross: r0(c.gross), thr: s.thr, tds: r0(base * rate / 100), rate, n: c.n, note: s.id === '194Q' ? 'Applies only if your turnover in the last year was above 10 crore. Confirm before deducting.' : (/\(GST|gst/.test('') ? '' : 'Check exemptions (lower deduction certificate, declaration, payee not liable).') });
    });
    nonDed.sort((a, b) => b.tds - a.tds);
    nonDed.forEach(n => ex.push({ type: 'Possible TDS not deducted', sev: n.sec === '194Q' ? 'Medium' : 'High', party: n.party, sec: n.sec, amount: n.tds, detail: 'Paid or credited ' + n.gross + ' (' + n.nature + ') above ' + n.thr + ' with no TDS entry. TDS at ' + n.rate + '% would be about ' + n.tds + '. ' + n.note, date: '', voucher: n.n + ' entries' }));
    // ---- section summary
    const sum = {};
    const sk = k => (sum[k] = sum[k] || { sec: k, secOld: NEWLAB(SECBYID[k]) || k, ref: (SECBYID[k] || {}).ref || '', name: (SECBYID[k] || {}).name || '', gross: 0, tds: 0, paid: 0, unpaid: 0, n: 0, parties: {} });
    rows.forEach(r => { const s = sk(r.sec); s.gross += r.gross; s.tds += r.tds; s.paid += r.paid; s.unpaid += r.unpaid; s.n++; s.parties[r.party] = 1; });
    challans.forEach(c => { if (c.sec) { sk(c.sec); } });
    const secSum = Object.values(sum).map(s => ({ sec: s.sec, secOld: s.secOld, ref: s.ref, name: s.name, gross: r0(s.gross), tds: r0(s.tds), paid: r0(s.paid), unpaid: r0(s.unpaid), n: s.n, parties: Object.keys(s.parties).length, chPaid: r0(challans.filter(c => c.sec === s.sec).reduce((a, c) => a + c.amount, 0)) }));
    const tot = { deducted: r0(rows.reduce((a, r) => a + r.tds, 0)), gross: r0(rows.reduce((a, r) => a + r.gross, 0)), paid: r0(allPaid), unpaid: r0(rows.reduce((a, r) => a + r.unpaid, 0)), interest: r0(challans.reduce((a, c) => a + c.interest, 0)), int201: r0(rows.reduce((a, r) => a + r.int201, 0)) };
    const bal = tdsLedgers.map(n => ({ ledger: n, kind: ledgersT[n].kind, open: ledgersT[n].open, close: ledgersT[n].close }));
    // ---- party summary
    const ps = {};
    rows.forEach(r => { const k = r.party + '|' + r.sec; const p = ps[k] = ps[k] || { party: r.party, pan: r.pan, panKind: r.panKind, sec: r.secOld, ref: r.secRef, code: r.code, nature: r.nature, gross: 0, tds: 0, n: 0 }; p.gross += r.gross; p.tds += r.tds; p.n++; });
    const parties = Object.values(ps).map(p => Object.assign(p, { gross: r0(p.gross), tds: r0(p.tds), rate: p.gross ? Math.round(p.tds / p.gross * 10000) / 100 : 0 })).sort((a, b) => b.tds - a.tds);
    // notes about what cannot be done from the entries
    const notes = [];
    if (!tdsLedgers.length) notes.push('No TDS ledger (a ledger under Duties & Taxes with TDS in its name) was found, so no TDS report can be prepared from this data.');
    else if (!rows.length) notes.push('TDS ledgers exist but no entry in this period credits them, so nothing was deducted according to the books.');
    if (rows.length && rows.some(r => r.via === 'payment voucher')) notes.push('Some TDS is booked directly in payment vouchers. The expense ledger is then not available, so the nature of payment is taken from the party and the section must be confirmed.');
    if (tdsLedgers.length && !challans.length) notes.push('No payment of TDS (a voucher debiting a TDS ledger) was found. Challan details cannot be shown until the deposits are entered in Tally. Enter the challan serial and BSR code in the voucher narration or reference.');
    if (rows.length && !Object.keys(M.ledgers).some(n => M.ledgers[n].pan)) notes.push('No PAN is available in the Tally ledgers. In Tally open each party ledger and fill the PAN under Statutory details, or type it in the PAN column here; the return needs a PAN for every deductee.');
    if (challans.length && !challans.some(c => c.bsr || c.serial)) notes.push('The challan serial number and BSR code are not in the voucher reference or narration, so these columns are blank. Type them in the voucher narration (for example: Challan 00123, BSR 0510308) to see them here.');
    return { rows, challans, secSum, tot, bal, parties, exceptions: ex, nonDed, notes, ledgers: ledgersT, SEC };
  }

  // ---------------------------------------------------------------- statutory dues: every Duties & Taxes ledger with its balance and the normal due date
  function dues(M, per) {
    const out = [], to = per.to;
    Object.values(M.ledgers).forEach(L => {
      if (L.cls !== 'tax' && !/provident|\bpf\b|\besi|esic|professional tax|\bpt\b|labou?r welfare|gratuity|income tax|advance tax/i.test(L.name)) return;
      if (!/duties|tax|provident|esi|pf|statutory|liabilit/i.test((L.parent || '') + ' ' + L.name)) return;
      let kind = /tds|tcs/i.test(L.name) ? 'TDS / TCS' : /gst|igst|cgst|sgst|cess/i.test(L.name) ? 'GST' : /provident|\bpf\b|epf/i.test(L.name) ? 'Provident fund' : /esi|esic/i.test(L.name) ? 'ESIC' : /professional tax|\bpt\b/i.test(L.name) ? 'Professional tax' : /labou?r welfare|bocw|cess on construction/i.test(L.name) ? 'Labour welfare / BOCW cess' : /income tax|advance tax|provision for tax|self assessment/i.test(L.name) ? 'Income tax' : 'Other duties';
      let dueRule = kind === 'TDS / TCS' ? '7th of next month' : kind === 'GST' ? '20th of next month (GSTR-3B)' : kind === 'Provident fund' ? '15th of next month' : kind === 'ESIC' ? '15th of next month' : kind === 'Professional tax' ? 'As per state (usually monthly)' : kind === 'Income tax' ? 'Advance tax 15 Jun, 15 Sep, 15 Dec, 15 Mar' : '';
      out.push({ ledger: L.name, kind, side: 'ledger', open: L.open || 0, close: L.close || 0, rule: dueRule });
    });
    return out;
  }

  const api = { SEC, SECBYID, secLabel, tds, dues, panType, panKind, depositDue, qtrDue, qtrOf, fyOfDate, dmy, r0, addD, actAfter, secFromName, secFromText };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.TallyStat = api;
})(this);
