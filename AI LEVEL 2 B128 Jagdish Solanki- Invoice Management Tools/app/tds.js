/* Phase 18 – TDS on purchases of services (Income-tax Act, 2025, section 393).
   The tool only SUGGESTS. You decide for every bill, each time you export to Tally.
   Rates and limits below are the tool's starting values (checked 11-12-2026 from published
   commentaries on section 393(1), not from the official Gazette text). You can change them on the
   Tally Export page if the law or your reading of it differs. */
(function () {
  'use strict';
  const G = window.GST;

  // ---- sections (section 393(1) Table, payments to residents)
  const SECTIONS = [
    { code: '6(i)', old: '194C', name: 'Contractor / sub-contractor (work, labour, job work, repairs, transport)', rateInd: 1, rateOther: 2, single: 30000, yearly: 100000 },
    { code: '6(iii)(a)', old: '194J', name: 'Fees for professional services', rate: 10, yearly: 50000 },
    { code: '6(iii)(b)', old: '194J', name: 'Fees for technical services', rate: 2, yearly: 50000 },
    { code: '2(ii)(a)', old: '194-I', name: 'Rent – plant, machinery or equipment', rate: 2, monthly: 50000 },
    { code: '2(ii)(b)', old: '194-I', name: 'Rent – land, building or furniture', rate: 10, monthly: 50000 },
    { code: '1(ii)', old: '194H', name: 'Commission or brokerage', rate: 2, yearly: 20000 }
  ];
  /** Sections with your changes (Settings) applied over the starting values. */
  function sections(custom) {
    return SECTIONS.map(s => Object.assign({}, s, (custom || {})[s.code] || {}));
  }
  const label = s => 'Sec 393(1) Sl. ' + s.code + ' (old ' + s.old + ')';

  // ---- is this purchase a service?
  // SAC codes start with 99. Without a SAC code, words like installation, service, labour, maintenance,
  // management also mean a service (as you asked).
  const SERVICE_WORDS = ['installation', 'install', 'installing', 'service', 'services', 'servicing', 'labour', 'labor', 'labour charges', 'job work', 'jobwork',
    'maintenance', 'maintance', 'maintainance', 'amc', 'annual maintenance', 'management', 'consultancy', 'consulting', 'consultant', 'professional', 'technical',
    'repair', 'repairs', 'repairing', 'fabrication', 'erection', 'commissioning', 'contract', 'contractor', 'works contract', 'commission', 'brokerage',
    'rent', 'rental', 'lease', 'hire', 'hiring', 'hire charges', 'freight', 'transport', 'transportation', 'cartage', 'manpower', 'security', 'housekeeping',
    'cleaning', 'audit fees', 'legal', 'advocate', 'architect', 'designing', 'printing charges', 'advertisement', 'advertising', 'courier', 'testing charges', 'calibration'];
  const wre = w => new RegExp('\\b' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b', 'i');
  const WORD_RES = SERVICE_WORDS.map(w => [w, wre(w)]);

  function serviceCheck(inv) {
    const why = [];
    let strong = false;
    const items = (inv.items || []).filter(i => i && (i.description || i.hsn));
    const sacs = new Set();
    for (const it of items) { const h = String(it.hsn || '').replace(/\D/g, ''); if (/^99/.test(h)) sacs.add(h); }
    for (const h0 of (inv.f && inv.f.hsnList) || []) { const h = String(h0).replace(/\D/g, ''); if (/^99/.test(h)) sacs.add(h); }
    if (sacs.size) { why.push('SAC ' + [...sacs].join(', ')); strong = true; }
    const text = items.length ? items.map(i => i.description || '').join(' \n ') : '';
    const words = [];
    for (const [w, re] of WORD_RES) if (text && re.test(text)) words.push(w);
    if (words.length) { why.push('words: ' + words.slice(0, 4).join(', ')); strong = true; }
    if (!items.length && !sacs.size && inv.rawText) {   // no line items read: look at the page text (weaker)
      const w2 = WORD_RES.filter(([w, re]) => w.length > 4 && re.test(inv.rawText)).map(([w]) => w);
      if (w2.length) why.push('page text: ' + w2.slice(0, 4).join(', '));
    }
    return { service: why.length > 0, strong, why, sacs: [...sacs], words };
  }

  // ---- which section is most likely
  function suggestSection(inv, chk) {
    const sac = chk.sacs[0] || '';
    const t = ((inv.items || []).map(i => i.description || '').join(' ') + ' ' + ((inv.items || []).length ? '' : (inv.rawText || '').slice(0, 3000))).toLowerCase();
    const has = re => re.test(t);
    if (has(/\b(commission|brokerage)\b/)) return '1(ii)';
    if (has(/\b(rent|rental|lease)\b/) && has(/\b(office|premises|building|shop|godown|warehouse|flat|land|furniture)\b/)) return '2(ii)(b)';
    if (has(/\b(hire|hiring|rent|rental)\b/) && has(/\b(machine|machinery|equipment|crane|jcb|generator|dg set|plant)\b/)) return '2(ii)(a)';
    if (/^9972/.test(sac)) return '2(ii)(b)';
    if (/^9973/.test(sac)) return '2(ii)(a)';
    if (/^9961|^9962/.test(sac)) return '1(ii)';
    if (/^9982/.test(sac) || has(/\b(professional|legal|advocate|audit fees|architect|chartered accountant|ca fees|consultancy|consulting|consultant)\b/)) return '6(iii)(a)';
    if (/^9983/.test(sac) || has(/\btechnical\b/)) return '6(iii)(b)';
    return '6(i)';
  }

  /** Individual or HUF (4th letter of the PAN inside the GSTIN is P or H): lower contractor rate. */
  const panOf = g => (g && /^\d{2}[A-Z]{5}\d{4}[A-Z]/.test(g)) ? g.slice(2, 12) : '';
  const isIndHuf = g => { const p = panOf(g); return !!p && /[PH]/.test(p[3]); };
  const partyKey = inv => (inv.f.supplierGstin || (inv.f.supplierName || '').trim().toUpperCase());

  function rateFor(sec, inv) {
    if (sec.rateInd !== undefined) return isIndHuf(inv.f.supplierGstin) ? sec.rateInd : sec.rateOther;
    return sec.rate;
  }

  /** Phase 26: the value of the bill without GST – taxable value plus any "not taxable" amount (Phase 25). */
  const valueOf = inv => G.round2((Number(inv.f.taxable) || 0) + (Number(inv.f.nonGst) || 0));
  /** The limits: is this bill (or this year's bills from the same party) above them? */
  function limitCheck(sec, inv, allInvoices) {
    const base = valueOf(inv);
    const key = partyKey(inv);
    // the limits are for one financial year (April to March) – the year of this bill
    const fy = d => { const m = /^(\d{4})-(\d{2})/.exec(d || ''); return m ? (+m[2] >= 4 ? +m[1] : +m[1] - 1) : null; };
    const myFy = fy(inv.f.invoiceDate);
    const year = (allInvoices || []).filter(o => o.kind === 'Purchase' && !o.np && partyKey(o) === key && o.docType !== 'Credit Note' && o.docType !== 'Debit Note' && (myFy === null || fy(o.f.invoiceDate) === myFy))
      .reduce((s, o) => s + valueOf(o), 0);
    const notes = [];
    let above = false;
    if (sec.single !== undefined) {
      if (base > sec.single) { above = true; notes.push('this bill is above ₹' + G.inr(sec.single)); }
      if (year > sec.yearly) { above = true; notes.push('bills from this party this year total ₹' + G.inr(year) + ', above ₹' + G.inr(sec.yearly)); }
      if (!above) notes.push('below the limits (₹' + G.inr(sec.single) + ' per bill, ₹' + G.inr(sec.yearly) + ' a year; this year so far ₹' + G.inr(year) + ')');
    } else if (sec.monthly !== undefined) {
      if (base > sec.monthly) { above = true; notes.push('this bill is above ₹' + G.inr(sec.monthly) + ' (monthly limit)'); }
      else notes.push('below the monthly limit of ₹' + G.inr(sec.monthly) + ' (check if this bill is for more than one month)');
    } else {
      if (year > sec.yearly) { above = true; notes.push('bills from this party this year total ₹' + G.inr(year) + ', above ₹' + G.inr(sec.yearly)); }
      else notes.push('below the yearly limit of ₹' + G.inr(sec.yearly) + ' (this year so far ₹' + G.inr(year) + ')');
    }
    return { above, year, note: notes.join('; ') };
  }

  /**
   * One row of the TDS list for a purchase bill, or null if it does not look like a service.
   * Your earlier decision (inv.tds) is kept; otherwise the tool suggests.
   */
  function rowFor(inv, allInvoices, custom) {
    if (!inv || inv.kind !== 'Purchase' || inv.np) return null;
    if (inv.docType === 'Credit Note' || inv.docType === 'Debit Note') return null;
    const chk = serviceCheck(inv);
    if (!chk.service && !inv.tds) return null;
    const secs = sections(custom);
    const saved = inv.tds || null;
    const code = saved && saved.section ? saved.section : suggestSection(inv, chk);
    const sec = secs.find(s => s.code === code) || secs[0];
    const lim = limitCheck(sec, inv, allInvoices);
    const base = saved && saved.base !== undefined ? Number(saved.base) : valueOf(inv);
    const rate = saved && saved.rate !== undefined && saved.rate !== '' ? Number(saved.rate) : rateFor(sec, inv);
    return {
      inv, chk, sec, lim, base, rate,
      amount: saved && saved.amount !== undefined ? Number(saved.amount) : amountOf(base, rate),
      decision: saved ? saved.decision : '',              // 'Y', 'N' or '' (not decided)
      suggest: lim.above ? 'Y' : 'N',
      pan: panOf(inv.f.supplierGstin),
      posted: saved && saved.posted ? saved.posted : null
    };
  }
  /** TDS is rounded to the nearest rupee. */
  const amountOf = (base, rate) => Math.round((Number(base) || 0) * (Number(rate) || 0) / 100);

  function list(invoices, custom, filter) {
    return invoices.filter(i => !filter || filter(i)).map(i => rowFor(i, invoices, custom)).filter(Boolean)
      .sort((a, b) => (a.inv.f.invoiceDate || '9').localeCompare(b.inv.f.invoiceDate || '9'));
  }

  /** Suggested Tally ledger for the TDS payable of a section. */
  const ledgerSuggest = s => 'TDS Payable - ' + s.code + ' ' + ({ '6(i)': 'Contractor', '6(iii)(a)': 'Professional', '6(iii)(b)': 'Technical', '2(ii)(a)': 'Rent Machinery', '2(ii)(b)': 'Rent Building', '1(ii)': 'Commission' }[s.code] || '');

  /** Rows of the separate TDS ledger / list (Excel), when the entries are NOT passed in Tally. */
  function ledgerRows(rows) {
    return rows.map((r, n) => ({
      'Sr No': n + 1, 'Bill Date': G.showDate(r.inv.f.invoiceDate), 'Bill No': r.inv.f.invoiceNo || '', 'Party': r.inv.f.supplierName || '',
      'GSTIN': r.inv.f.supplierGstin || '', 'PAN': r.pan || '(not known)', 'Nature of payment': r.sec.name,
      'Section (Income-tax Act 2025)': '393(1) Sl. ' + r.sec.code, 'Old section (1961 Act)': r.sec.old,
      'Amount on which TDS (excl. GST)': G.round2(r.base), 'TDS Rate %': r.rate, 'TDS Amount': r.amount,
      'Bill Total': Number(r.inv.f.total) || 0, 'Net payable to party': G.round2((Number(r.inv.f.total) || 0) - r.amount),
      'Why a service': r.chk.why.join('; '), 'In Tally?': r.posted ? 'Yes (' + r.posted.method + ')' : 'No – not passed in Tally', 'Source File': r.inv.fileName
    }));
  }

  window.TDS = { valueOf, SECTIONS, sections, label, serviceCheck, suggestSection, rateFor, limitCheck, rowFor, list, amountOf, panOf, isIndHuf, ledgerSuggest, ledgerRows };
})();
