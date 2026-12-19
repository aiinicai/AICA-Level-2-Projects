/* TallyPrime export: vouchers (Excel, multiple rows per voucher), Tally XML, ledger masters,
   and the exception report. Ledger names come from the client's ledger mapping. */
(function () {
  'use strict';
  const G = window.GST, V = window.Validate;

  const DEFAULT_OPTS = {
    // one voucher type per kind of note (Requirement 7); creditNote / debitNote kept for older saved settings
    vt: { sales: 'Sales', purchase: 'Purchase', creditNote: 'Credit Note', debitNote: 'Debit Note', salesCN: 'Credit Note', purchaseCN: 'Debit Note', salesDN: 'Debit Note', purchaseDN: 'Credit Note' },
    includeErrors: false, onlyReviewed: false, repeatHeader: false, company: ''
  };

  // ---------------- ledger mapping lookups
  const numKey = k => { const n = parseFloat(String(k).replace('%', '')); return isNaN(n) ? String(k).trim().toUpperCase() : String(n); };
  function mapIndex(mapping) {
    const idx = {};
    for (const r of mapping || []) {
      if (!r.ledger || !String(r.ledger).trim()) continue;
      const key = r.category === 'Party' ? String(r.key || '').trim().toUpperCase() : (['Round Off', 'Output Cess', 'Input Cess'].includes(r.category) ? '' : numKey(r.key));
      idx[r.category + '|' + key] = String(r.ledger).trim();
    }
    return idx;
  }
  /** Party key: GSTIN, else the party name, else B2C. */
  function partyKey(inv) {
    const g = inv.kind === 'Sale' ? inv.f.recipientGstin : inv.f.supplierGstin;
    const n = inv.kind === 'Sale' ? inv.f.recipientName : inv.f.supplierName;
    if (g) return { key: g.toUpperCase(), gstin: g, name: n || '' };
    if (n) return { key: n.trim().toUpperCase(), gstin: '', name: n };
    return { key: 'B2C', gstin: '', name: 'Cash' };
  }
  const fmtRate = r => String(+Number(r).toFixed(3));

  /** Ledger needed for a line; returns name or records a missing one. */
  let needLog = null;   // Phase 28: set by ledgerNeeds() to collect every ledger an invoice uses
  function need(idx, missing, category, key, suggestion, context) {
    const k = category === 'Party' ? String(key).toUpperCase() : (key === '' ? '' : numKey(key));
    const name = idx[category + '|' + k];
    if (needLog && category !== 'Party') needLog(category, k, name || '', suggestion, context);
    if (name) return name;
    const mk = category + '|' + k;
    if (!missing[mk]) missing[mk] = { category, key: category === 'Party' ? key : (k === '' ? '' : k), suggestion, context: [] };
    if (context && !missing[mk].context.includes(context)) missing[mk].context.push(context);
    return null;
  }
  function suggest(category, key) {
    const r = fmtRate(key || 0);
    switch (category) {
      case 'Sales': return 'Sales @ ' + r + '%';
      case 'Purchase': return 'Purchase @ ' + r + '%';
      case 'Output CGST': case 'Output SGST': case 'Input CGST': case 'Input SGST': case 'Output IGST': case 'Input IGST': return category + ' ' + r + '%';
      default: return category;
    }
  }

  // ---------------- vouchers
  /**
   * Build one voucher for an invoice. Returns
   * {inv, group, vchType, date, number, refNo, refDate, party, lines:[{ledger, amount, dr}], ok, reasons[], missing}
   */
  function buildVoucher(inv, idx, opts, missing) {
    const f = inv.f, vt = opts.vt;
    const sale = inv.kind === 'Sale';
    const doc = inv.docType || 'Tax Invoice';
    const cn = doc === 'Credit Note', dn = doc === 'Debit Note';
    const reversed = cn; // a credit note reverses the original entry (sales return / purchase return)
    let vchType, group;
    if (sale) { vchType = cn ? vt.salesCN : dn ? vt.salesDN : vt.sales; group = cn || dn ? 'salesNotes' : 'sales'; }
    else { vchType = cn ? vt.purchaseCN : dn ? vt.purchaseDN : vt.purchase; group = cn || dn ? 'purchaseNotes' : 'purchase'; }
    const partyDr = sale !== reversed;
    const ctx = (inv.f.invoiceNo || inv.fileName);
    const reasons = [];
    const pk = partyKey(inv);
    // Party ledger: (1) my saved mapping/choice, (2) the client's Tally ledger with the same GSTIN, else ask (never a silent new ledger)
    let partyLedger = idx['Party|' + String(pk.key).toUpperCase()] || null, partyHow = partyLedger ? 'mapped' : '';
    const store = opts.ledgers;
    if (!partyLedger && store && store.ledgers && store.ledgers.length && pk.key !== 'B2C' && window.Ledgers) {
      const m = window.Ledgers.matchParty(pk, store, sale ? 'Sundry Debtors' : 'Sundry Creditors');
      if (m.how === 'gstin') { partyLedger = m.ledger.name; partyHow = 'existing'; }
      else {
        need(idx, missing, 'Party', pk.key, m.candidates.length === 1 ? m.candidates[0].name : m.candidates.length ? '' : (pk.name || pk.key), ctx);
        const mk = 'Party|' + String(pk.key).toUpperCase();
        missing[mk].choices = m.candidates.map(c => c.name);
        missing[mk].note = m.how === 'choose' ? 'Possible existing ledger: ' + m.why + '. Choose one, or type a new name.' : 'Not found in the Tally ledger list: a NEW ledger will be created with the name you type.';
      }
    }
    if (!partyLedger && !partyHow) partyLedger = need(idx, missing, 'Party', pk.key, pk.name || pk.key, ctx);

    const lines = [];
    const addLine = (ledger, amount, dr, kind) => {
      amount = G.round2(amount);
      if (!amount) return;
      if (amount < 0) { amount = -amount; dr = !dr; }
      const ex = lines.find(l => l.ledger === ledger && l.dr === dr && l.kind === kind);
      if (ex && ledger) ex.amount = G.round2(ex.amount + amount); else lines.push({ ledger, amount, dr, kind });
    };
    const total = Number(f.total) || 0;
    addLine(partyLedger, total, partyDr, 'party');

    const itcNo = !sale && inv.itcEligible === 'N';
    const io = sale ? 'Output' : 'Input';
    // Phase 25: a fixed asset purchase goes to the asset ledger (typed on the review screen, or the "Fixed Asset" mapping)
    const asset = !sale && f.fixedAsset === 'Yes';
    const assetLedger = asset ? ((f.assetLedger || '').trim() || need(idx, missing, 'Fixed Asset', '', 'Fixed Assets', ctx)) : null;
    for (const r of inv.rates || []) {
      const rate = r.rate === '' || r.rate === null || r.rate === undefined ? null : Number(r.rate);
      if (rate === null && !r.nt) reasons.push('The GST rate is not known, so the sales/purchase ledger cannot be chosen.');
      const base = sale ? 'Sales' : 'Purchase';
      // Phase 25: a "not taxable" amount uses its own ledger (mapping key Non-GST / Exempt / Nil rated)
      const bl = asset ? assetLedger : r.nt ? need(idx, missing, base, r.nt, base + ' - ' + r.nt, ctx) : need(idx, missing, base, rate ?? '', suggest(base, rate ?? 0), ctx);
      let baseAmt = Number(r.taxable) || 0;
      const taxes = [['CGST', r.cgst, rate / 2], ['SGST', r.sgst, rate / 2], ['IGST', r.igst, rate]];
      if (itcNo) {
        // ITC not eligible: tax becomes part of the cost
        baseAmt += (Number(r.cgst) || 0) + (Number(r.sgst) || 0) + (Number(r.igst) || 0) + (Number(r.cess) || 0);
      }
      addLine(bl, baseAmt, !partyDr, 'base');
      if (!itcNo) {
        for (const [t, amt, kr] of taxes) {
          if (!Number(amt)) continue;
          const tl = need(idx, missing, io + ' ' + t, kr, suggest(io + ' ' + t, kr), ctx);
          addLine(tl, amt, !partyDr, 'tax');
        }
        if (Number(r.cess)) addLine(need(idx, missing, io + ' Cess', '', io + ' Cess', ctx), r.cess, !partyDr, 'tax');
      }
    }
    const ro = Number(f.roundOff) || 0;
    if (ro) addLine(need(idx, missing, 'Round Off', '', 'Round Off', ctx), ro, !partyDr, 'roundoff');

    const dr = G.round2(lines.filter(l => l.dr).reduce((s, l) => s + l.amount, 0));
    const cr = G.round2(lines.filter(l => !l.dr).reduce((s, l) => s + l.amount, 0));
    if (Math.abs(dr - cr) > 0.009) reasons.push('Debits (₹' + G.inr(dr) + ') and credits (₹' + G.inr(cr) + ') do not match, by ₹' + G.inr(Math.abs(dr - cr)) + '. Check the amounts on the review screen.');
    if (!total) reasons.push('The invoice total is zero or missing.');
    if (!f.invoiceDate) reasons.push('The invoice date is missing.');
    if (lines.some(l => !l.ledger)) reasons.push('Some Tally ledger names are missing in the ledger mapping.');

    const partyState = pk.gstin ? G.stateFromGstin(pk.gstin) : (sale ? (G.STATES[f.posCode] || '') : '');
    return {
      inv, group, vchType, date: f.invoiceDate,
      number: sale ? (f.invoiceNo || '') : '',
      refNo: sale ? '' : (f.invoiceNo || ''), refDate: sale ? '' : f.invoiceDate,
      party: { ledger: partyLedger, how: partyHow, name: pk.name, gstin: pk.gstin, state: partyState, pos: G.STATES[f.posCode] || '', regType: pk.gstin ? 'Regular' : 'Unregistered/Consumer' },
      lines: lines.sort((a, b) => (a.kind === 'party' ? -1 : 0) - (b.kind === 'party' ? -1 : 0)),
      narration: (cn || dn ? (sale ? 'Sales ' : 'Purchase ') + doc + (sale ? ' ' : ' received ') + (f.invoiceNo || '') + (f.origInvNo ? ' against invoice ' + f.origInvNo + (f.origInvDate ? ' dated ' + G.showDate(f.origInvDate) : '') : '') + (f.noteReason ? ' | Reason: ' + f.noteReason : '') : (sale ? 'Sales invoice ' : 'Purchase invoice ') + (f.invoiceNo || '')) + (f.irn ? ' | IRN ' + f.irn : '') + (itcNo ? ' | ITC not eligible' + (inv.itcBlock && inv.itcBlock.decided === 'blocked' ? ' (blocked u/s ' + inv.itcBlock.codes.join(', ') + ' CGST Act)' : '') + ': tax added to cost' : '') + (f.reverseCharge === 'Yes' ? ' | Reverse charge' : '') + ' | File: ' + inv.fileName,
      ok: reasons.length === 0, reasons
    };
  }

  /** Decide which invoices go to Tally and build their vouchers. */
  /** Voucher type names; a name customised before Phase 10 (Credit Note / Debit Note) still applies to the matching notes. */
  function vtOf(user) {
    const u = user || {}, D = DEFAULT_OPTS.vt;
    const cn = u.creditNote || D.creditNote, dn = u.debitNote || D.debitNote;
    return Object.assign({}, D, { creditNote: cn, debitNote: dn, salesCN: cn, purchaseCN: dn, salesDN: dn, purchaseDN: cn }, Object.fromEntries(Object.entries(u).filter(([, v]) => v)));
  }
  function prepare(invoices, client, opts) {
    opts = Object.assign({}, DEFAULT_OPTS, opts || {});
    opts.vt = vtOf(opts.vt);
    const idx = mapIndex(client.mapping);
    const missing = {};
    const vouchers = [], excluded = [];
    const sorted = invoices.slice().sort((a, b) => (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9') || String(a.f.invoiceNo).localeCompare(String(b.f.invoiceNo)));
    for (const inv of sorted) {
      if (inv.noTally) { excluded.push({ inv, reasons: ['Marked "Do not send to Tally" (registers only).'] }); continue; }
      if (inv.kind === 'Unclassified') { excluded.push({ inv, reasons: ['Not marked as Sale or Purchase.'] }); continue; }
      // Sale / Purchase guessed with low confidence (name only): a person must confirm it first
      if (inv.kindSource !== 'user' && inv.kindConf === 'Low' && !inv.reviewed) { excluded.push({ inv, reasons: ['Sale / Purchase not confirmed (' + (inv.kindWhy || 'matched by name only') + '). Click Sale or Purchase in the review screen, or mark it verified.'] }); continue; }
      // a handwritten invoice is never exported until a person has verified it (even with "include errors")
      if (opts.imgMissing && opts.imgMissing(inv)) { excluded.push({ inv, reasons: ['The original file (image) is missing or damaged. Re-attach it first.'] }); continue; }
      if (inv.handwritten && !inv.hwVerified) { excluded.push({ inv, reasons: ['Handwritten invoice not yet verified: open it, check every field and click "I have verified this invoice".'] }); continue; }
      const errProbs = (inv.problems || []).filter(p => p.level === 'error');
      if ((inv.status === 'Error' || errProbs.length) && !opts.includeErrors) {
        excluded.push({ inv, reasons: [errProbs.length ? 'The invoice has errors: ' + errProbs.map(p => p.msg).join(' ') : 'Match % is ' + (inv.match ? inv.match.pct : 0) + '% (below 80%). Check the invoice on the review screen.'] });
        continue;
      }
      if (opts.onlyReviewed && !inv.reviewed) { excluded.push({ inv, reasons: ['Not reviewed yet (the "Only reviewed invoices" option is on).'] }); continue; }
      const vm = {};
      const v = buildVoucher(inv, idx, opts, vm);
      if (v.reasons.some(r => !/ledger names are missing/.test(r))) { excluded.push({ inv, reasons: v.reasons, voucher: v }); continue; }
      for (const [k, m] of Object.entries(vm)) {
        if (!missing[k]) missing[k] = m;
        else for (const c of m.context) if (!missing[k].context.includes(c)) missing[k].context.push(c);
      }
      vouchers.push(v);
    }
    return { vouchers, excluded, missing: Object.values(missing), opts };
  }

  /** After the user fills the missing ledgers, apply them to the vouchers. */
  function hasMissing(prep) { return prep.vouchers.some(v => v.lines.some(l => !l.ledger) || !v.party.ledger); }

  // ---------------- Excel (voucher in multiple rows)
  const HEADERS = ['Voucher Date', 'Voucher Type Name', 'Voucher Number', 'Reference No.', 'Reference Date', 'Party Name', 'Party GSTIN/UIN', 'GST Registration Type', 'Party State', 'Place of Supply', 'Ledger Name', 'Ledger Amount', 'Ledger Amount Dr/Cr', 'Narration'];
  function serial(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    return m ? (Date.UTC(+m[1], +m[2] - 1, +m[3]) - Date.UTC(1899, 11, 30)) / 86400000 : null;
  }
  function voucherRows(vouchers, opts) {
    const rows = [];
    for (const v of vouchers) {
      v.lines.forEach((l, i) => {
        const head = i === 0 || opts.repeatHeader;
        rows.push([
          head ? serial(v.date) : null, head ? v.vchType : '', head ? v.number : '', head ? v.refNo : '', head ? serial(v.refDate) : null,
          head ? v.party.ledger : '', head ? v.party.gstin : '', head ? v.party.regType : '', head ? v.party.state : '', head ? v.party.pos : '',
          l.ledger, l.amount, l.dr ? 'Dr' : 'Cr', head ? v.narration : ''
        ]);
      });
    }
    return rows;
  }
  function voucherWorkbook(vouchers, opts) {
    const rows = voucherRows(vouchers, opts);
    const ws = XLSX.utils.aoa_to_sheet([HEADERS].concat(rows.map(r => r.map(c => c === null ? '' : c))));
    rows.forEach((r, i) => {
      for (const c of [0, 4]) { const cell = ws[XLSX.utils.encode_cell({ r: i + 1, c })]; if (cell && typeof cell.v === 'number') cell.z = 'dd-mm-yyyy'; }
      const a = ws[XLSX.utils.encode_cell({ r: i + 1, c: 11 })]; if (a) a.z = '0.00';
    });
    ws['!cols'] = [12, 14, 18, 18, 12, 32, 18, 20, 16, 16, 28, 14, 10, 60].map(w => ({ wch: w }));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Vouchers');
    // Only file properties here: an extra title row would break the Tally import
    G.brandWorkbook(wb, 'Tally Vouchers');
    return wb;
  }

  // ---------------- Tally XML
  const xe = s => String(s === null || s === undefined ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&apos;');
  const tdate = iso => (iso || '').replace(/-/g, '');
  function voucherXml(vouchers, opts) {
    const out = [];
    out.push('<ENVELOPE>', ' <HEADER>', '  <TALLYREQUEST>Import Data</TALLYREQUEST>', ' </HEADER>', ' <BODY>', '  <IMPORTDATA>', '   <REQUESTDESC>', '    <REPORTNAME>Vouchers</REPORTNAME>');
    if (opts.company) out.push('    <STATICVARIABLES>', '     <SVCURRENTCOMPANY>' + xe(opts.company) + '</SVCURRENTCOMPANY>', '    </STATICVARIABLES>');
    out.push('   </REQUESTDESC>', '   <REQUESTDATA>');
    for (const v of vouchers) {
      out.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">');
      out.push('     <VOUCHER VCHTYPE="' + xe(v.vchType) + '" ACTION="Create" OBJVIEW="Accounting Voucher View">');
      out.push('      <DATE>' + tdate(v.date) + '</DATE>');
      out.push('      <VOUCHERTYPENAME>' + xe(v.vchType) + '</VOUCHERTYPENAME>');
      if (v.number) out.push('      <VOUCHERNUMBER>' + xe(v.number) + '</VOUCHERNUMBER>');
      if (v.refNo) out.push('      <REFERENCE>' + xe(v.refNo) + '</REFERENCE>', '      <REFERENCEDATE>' + tdate(v.refDate) + '</REFERENCEDATE>');
      out.push('      <PARTYLEDGERNAME>' + xe(v.party.ledger) + '</PARTYLEDGERNAME>');
      if (v.party.gstin) out.push('      <PARTYGSTIN>' + xe(v.party.gstin) + '</PARTYGSTIN>');
      out.push('      <GSTREGISTRATIONTYPE>' + xe(v.party.regType) + '</GSTREGISTRATIONTYPE>');
      if (v.party.state) out.push('      <STATENAME>' + xe(v.party.state) + '</STATENAME>');
      if (v.party.pos) out.push('      <PLACEOFSUPPLY>' + xe(v.party.pos) + '</PLACEOFSUPPLY>');
      out.push('      <NARRATION>' + xe(v.narration) + '</NARRATION>');
      out.push('      <PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW>');
      for (const l of v.lines) {
        out.push('      <ALLLEDGERENTRIES.LIST>');
        out.push('       <LEDGERNAME>' + xe(l.ledger) + '</LEDGERNAME>');
        out.push('       <ISDEEMEDPOSITIVE>' + (l.dr ? 'Yes' : 'No') + '</ISDEEMEDPOSITIVE>');
        if (l.kind === 'party') out.push('       <ISPARTYLEDGER>Yes</ISPARTYLEDGER>');
        out.push('       <AMOUNT>' + (l.dr ? '-' : '') + l.amount.toFixed(2) + '</AMOUNT>');
        out.push('      </ALLLEDGERENTRIES.LIST>');
      }
      out.push('     </VOUCHER>', '    </TALLYMESSAGE>');
    }
    out.push('   </REQUESTDATA>', '  </IMPORTDATA>', ' </BODY>', '</ENVELOPE>');
    return out.join('\r\n');
  }

  // ---------------- ledger masters
  /** Ledger names (and aliases) already in the client's Tally company, upper case. */
  function tallyNames(store) {
    const set = new Set();
    for (const l of (store && store.ledgers) || []) [l.name].concat(l.alias || []).forEach(n => set.add(String(n).trim().toUpperCase()));
    return set;
  }
  function ledgerMasters(vouchers, client, store) {
    const map = {};
    const inTally = tallyNames(store);
    const cats = {};
    for (const r of client.mapping || []) cats[String(r.ledger).trim()] = r;
    for (const v of vouchers) {
      const p = v.party;
      if (p.ledger && !map[p.ledger] && !inTally.has(p.ledger.toUpperCase())) {
        const sale = v.inv.kind === 'Sale';
        map[p.ledger] = { Name: p.ledger, Under: p.ledger.toLowerCase() === 'cash' ? 'Cash-in-Hand' : sale ? 'Sundry Debtors' : 'Sundry Creditors', 'GST Registration Type': p.regType, 'GSTIN/UIN': p.gstin, State: p.state, Country: 'India', 'Type of Duty/Tax': '', 'Tax Type': '', 'Rate (%)': '' };
      }
      for (const l of v.lines) {
        if (!l.ledger || map[l.ledger] || l.kind === 'party' || inTally.has(l.ledger.toUpperCase())) continue;
        const m = cats[l.ledger] || {};
        const c = m.category || '';
        let under = 'Indirect Expenses', duty = '', taxType = '', rate = '';
        if (/^Sales$/.test(c) || (!c && l.kind === 'base' && v.inv.kind === 'Sale')) under = 'Sales Accounts';
        else if (/^Purchase$/.test(c) || (!c && l.kind === 'base')) under = 'Purchase Accounts';
        else if (/CGST|SGST|IGST|Cess/.test(c) || l.kind === 'tax') {
          under = 'Duties & Taxes'; duty = 'GST';
          taxType = /CGST/.test(c) ? 'Central Tax' : /SGST/.test(c) ? 'State Tax' : /IGST/.test(c) ? 'Integrated Tax' : /Cess/.test(c) ? 'Cess' : '';
          rate = m.key !== undefined && m.key !== '' ? Number(m.key) : '';
        }
        map[l.ledger] = { Name: l.ledger, Under: under, 'GST Registration Type': '', 'GSTIN/UIN': '', State: '', Country: '', 'Type of Duty/Tax': duty, 'Tax Type': taxType, 'Rate (%)': rate };
      }
    }
    const rows = Object.values(map);
    const ws = XLSX.utils.json_to_sheet(rows, { header: ['Name', 'Under', 'GST Registration Type', 'GSTIN/UIN', 'State', 'Country', 'Type of Duty/Tax', 'Tax Type', 'Rate (%)'] });
    ws['!cols'] = [34, 18, 22, 18, 18, 10, 16, 14, 9].map(w => ({ wch: w }));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Ledgers');
    G.brandWorkbook(wb, 'Tally Ledger Masters');
    return { wb, count: rows.length };
  }

  // ---------------- exception report
  function exceptionReport(invoices, prep, client) {
    const showDT = iso => { if (!iso) return ''; const d = new Date(iso); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear(); };
    const partyOf = i => i.kind === 'Sale' ? [i.f.recipientName, i.f.recipientGstin] : [i.f.supplierName, i.f.supplierGstin];
    const rows = [];
    for (const inv of invoices) {
      const probs = (inv.problems || []).filter(p => p.level === 'error' || (p.level === 'warning' && !inv.reviewed));
      for (const p of probs) {
        const [pn, pg] = partyOf(inv);
        rows.push({
          'Type': p.level === 'error' ? 'Error' : 'Needs review', 'Code': p.code, 'Problem': p.msg, 'What to do': V.fixFor ? V.fixFor(p.code, inv, client) : V.CODES[p.code].fix,
          'Sale / Purchase': inv.kind, 'Invoice No': inv.f.invoiceNo || '', 'Date': G.showDate(inv.f.invoiceDate), 'Party': pn || '', 'GSTIN': pg || '',
          'Total': inv.f.total ?? '', 'Status': inv.status, 'Reviewed By': inv.reviewed ? inv.reviewed.by + ' (' + showDT(inv.reviewed.at) + ')' : 'Not reviewed', 'Review note': inv.reviewNote || '', 'Source File': inv.fileName
        });
      }
    }
    rows.sort((a, b) => (a.Type === 'Error' ? 0 : 1) - (b.Type === 'Error' ? 0 : 1) || a['Source File'].localeCompare(b['Source File']));
    const wb = XLSX.utils.book_new();
    const title = [[G.brandLine()], ['Exception Report - ' + client.name + ' (' + client.gstin + ') - FY ' + client.fy], ['Invoices with errors, and invoices with warnings that are not reviewed yet.']];
    const ws = XLSX.utils.aoa_to_sheet(title);
    const hdr = ['Type', 'Code', 'Problem', 'What to do', 'Sale / Purchase', 'Invoice No', 'Date', 'Party', 'GSTIN', 'Total', 'Status', 'Reviewed By', 'Review note', 'Source File'];
    XLSX.utils.sheet_add_json(ws, rows.length ? rows : [{ Type: 'No exceptions. All invoices are OK or reviewed.' }], { header: hdr, origin: 'A5' });
    ws['!cols'] = [12, 8, 60, 50, 10, 16, 11, 28, 17, 12, 12, 24, 30, 32].map(w => ({ wch: w }));
    XLSX.utils.book_append_sheet(wb, ws, 'Exceptions');
    if (prep) {
      const ex = prep.excluded.map(e => ({ 'Sale / Purchase': e.inv.kind, 'Invoice No': e.inv.f.invoiceNo || '', 'Date': G.showDate(e.inv.f.invoiceDate), 'Total': e.inv.f.total ?? '', 'Why not exported': e.reasons.join(' '), 'Source File': e.inv.fileName }));
      const ws2 = XLSX.utils.json_to_sheet(ex.length ? ex : [{ 'Why not exported': 'All invoices were exported to Tally.' }], { header: ['Sale / Purchase', 'Invoice No', 'Date', 'Total', 'Why not exported', 'Source File'] });
      ws2['!cols'] = [12, 18, 11, 12, 80, 34].map(w => ({ wch: w }));
      XLSX.utils.book_append_sheet(wb, ws2, 'Not exported to Tally');
    }
    G.brandWorkbook(wb, 'Exception Report - ' + client.name);
    return { wb, count: rows.length };
  }

  // ================= Requirement 9: Finalised -> Exported to Tally =================
  /** A short fingerprint of the values that go to Tally. If any of them changes after finalising, the invoice is no longer Finalised. */
  function fingerprint(inv) {
    const f = inv.f || {};
    const vals = [inv.kind, inv.docType, f.invoiceNo, f.invoiceDate, f.supplierName, f.supplierGstin, f.recipientName, f.recipientGstin, f.total, f.roundOff, f.posCode,
      f.origInvNo, f.origInvDate, inv.itcEligible, (inv.rates || []).map(r => [r.rate, r.taxable, r.cgst, r.sgst, r.igst, r.cess].join('/') + (r.nt ? '/' + r.nt : '')).join(';')].concat(f.fixedAsset === 'Yes' ? ['FA:' + (f.assetLedger || '')] : []);
    const str = JSON.stringify(vals);
    let h = 5381; for (let i = 0; i < str.length; i++) h = ((h * 33) ^ str.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }
  const isNote = inv => /credit note|debit note/i.test(inv.docType || '');
  /** Reasons why an invoice cannot be Finalised / exported. ctx.imgMissing(inv) -> true when the original file is missing. */
  function finalBlockers(inv, ctx) {
    const r = [];
    if (inv.np) r.push('It is a "Not Processed" file.');
    if (inv.noTally) r.push('It is marked "Do not send to Tally".');
    if (ctx && ctx.imgMissing && ctx.imgMissing(inv)) r.push('The original file (image) is missing or damaged.');
    if (inv.kind !== 'Sale' && inv.kind !== 'Purchase') r.push('Not marked as Sale or Purchase.');
    if (inv.handwritten && !inv.hwVerified) r.push('Handwritten invoice without "I have verified this invoice".');
    if (!inv.reviewed) r.push('Not reviewed (verified) yet.');
    const errs = (inv.problems || []).filter(p => p.level === 'error');
    if (errs.length) r.push('It has ' + errs.length + ' error(s): ' + errs.map(p => p.code).join(', ') + '.');
    return r;
  }
  function isFinal(inv) { return !!(inv.finalised && inv.reviewed && inv.finalised.fp === fingerprint(inv)); }
  /** Status flow: Draft -> Needs Review / Errors -> Reviewed -> Finalised -> Exported to Tally */
  function stage(inv) {
    if (inv.np) return 'Not Processed';
    if (inv.exported) return 'Exported to Tally';
    if (inv.noTally) return 'Not for Tally';
    if (isFinal(inv)) return 'Finalised';
    if (inv.reviewed) return 'Reviewed';
    if ((inv.problems || []).some(p => p.level === 'error')) return 'Errors';
    if (inv.status && inv.status !== 'OK') return 'Needs Review';
    return 'Draft';
  }
  const typeOf = inv => isNote(inv) ? (/credit/i.test(inv.docType) ? 'cn' : 'dn') : inv.kind === 'Sale' ? 'sales' : 'purchase';
  const upper = s => String(s || '').trim().toUpperCase();
  /** Same party + invoice number + date (the key used to spot double posting). */
  const dupKey = v => [upper(v.party.ledger), upper(v.number || v.refNo), v.date || ''].join('|');

  /**
   * Prepare the export of finalised entries.
   * opts: {from, to (ISO), types:{sales,purchase,cn,dn}, reexport, ledgers (imported Tally list), imgMissing(inv), vt, company}
   * Returns {rows:[{inv, voucher, ok, errors[], warnings[], partyNew}], vouchers (ok only), masters (new party ledgers), skipped:[{inv, why}]}
   */
  function exportPrep(invoices, client, opts) {
    opts = Object.assign({}, DEFAULT_OPTS, opts || {});
    opts.vt = vtOf(opts.vt);
    const idx = mapIndex(client.mapping);
    const store = opts.ledgers;
    const inTally = tallyNames(store);
    const toCreate = createIndex(client.mapping);   // Phase 28: ledgers you chose to create in Tally
    const rows = [], skipped = [];
    const seen = {};
    const sorted = invoices.slice().sort((a, b) => (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9') || String(a.f.invoiceNo).localeCompare(String(b.f.invoiceNo)));
    for (const inv of sorted) {
      if (inv.np) continue;
      if (inv.kind !== 'Sale' && inv.kind !== 'Purchase') continue;
      const t = typeOf(inv);
      if (opts.types && !opts.types[t]) continue;
      const d = inv.f.invoiceDate || '';
      if ((opts.from && (!d || d < opts.from)) || (opts.to && (!d || d > opts.to))) continue;
      // blocked even when someone tries to force it
      const hard = [];
      if (opts.imgMissing && opts.imgMissing(inv)) hard.push('Image missing: the original file is missing or damaged.');
      if (inv.handwritten && !inv.hwVerified) hard.push('Handwritten invoice without "I have verified this invoice".');
      if (hard.length) { skipped.push({ inv, why: hard.join(' '), blocked: true }); continue; }
      if (inv.noTally && !inv.exported) { skipped.push({ inv, why: 'Marked "Do not send to Tally" (kept only in the registers). Remove the mark on the review screen to send it.', noTally: true }); continue; }
      if (!isFinal(inv)) {
        skipped.push({ inv, why: inv.finalised && !isFinal(inv) ? 'Changed after it was finalised: check it and finalise it again.' : 'Not Finalised (status: ' + stage(inv) + ').' });
        continue;
      }
      if (inv.exported && !opts.reexport) { skipped.push({ inv, why: 'Already exported to Tally on ' + G.showDate((inv.exported.at || '').slice(0, 10)) + ' (' + inv.exported.method + '). Tick "Re-export" only if you are sure.', exported: true }); continue; }
      const missing = {};
      const v = buildVoucher(inv, idx, Object.assign({}, opts, { ledgers: store }), missing);
      const nar = String(v.narration || '').replace(/\s*\|\s*File:.*$/, '');
      v.narration = 'Auto-posted from Invoice Manager - ' + G.fileLabel(inv) + (nar ? '. ' + nar : '');
      const errors = v.reasons.filter(r => !/ledger names are missing/.test(r)), warnings = [];
      // GST amount = taxable value x rate (Rs 1 allowed for rounding)
      for (const r of inv.rates || []) {
        if (r.rate === '' || r.rate === null || r.rate === undefined || r.nt) continue;
        const exp = (Number(r.taxable) || 0) * Number(r.rate) / 100;
        const got = (Number(r.cgst) || 0) + (Number(r.sgst) || 0) + (Number(r.igst) || 0);
        if (Math.abs(exp - got) > 1) errors.push('GST at ' + r.rate + '% should be ₹' + G.inr(G.round2(exp)) + ' on ₹' + G.inr(r.taxable) + ', but the invoice has ₹' + G.inr(G.round2(got)) + '.');
      }
      // every ledger must exist in Tally, or (parties only) be created first in the masters file
      if (!store || !store.ledgers || !store.ledgers.length) errors.push('The Tally ledger list of this client is not imported, so the tool cannot check that the ledgers exist in Tally. Import it on Client Setup (Tally ledgers).');
      let partyNew = false;
      const r0 = {};
      if (!v.party.ledger) errors.push('Party ledger not chosen' + (Object.values(missing).find(m => m.category === 'Party' && m.note) ? ' (' + Object.values(missing).find(m => m.category === 'Party').note + ')' : '') + '. Choose it on the review screen or under "Missing Tally ledger names".');
      else if (inTally.size && !inTally.has(upper(v.party.ledger))) partyNew = true;
      for (const l of v.lines) {
        if (l.kind === 'party') continue;
        if (!l.ledger) { errors.push('A ledger name is missing in the ledger mapping (' + Object.values(missing).filter(m => m.category !== 'Party').map(m => m.category + (m.key !== '' ? ' ' + m.key + '%' : '')).join(', ') + ').'); break; }
        if (inTally.size && !inTally.has(upper(l.ledger))) {
          if (toCreate[upper(l.ledger)]) { (r0.newLedgers = r0.newLedgers || []).push(upper(l.ledger)); continue; }
          errors.push('Ledger "' + l.ledger + '" is not in Tally. Fix: Tally Export > "Match my Tally ledgers": choose your existing ledger, or choose "Create it in Tally".');
        }
      }
      if (!v.number && !v.refNo) errors.push('The invoice number is missing.');
      // the same party + number + date twice in this export
      const k = dupKey(v);
      if (seen[k]) errors.push('Same party, invoice number and date as ' + (seen[k].f.invoiceNo || seen[k].fileName) + ' (' + seen[k].fileName + ') in this export: possible duplicate upload.');
      else seen[k] = inv;
      if (inv.exported) warnings.push('Re-export: this invoice was already exported on ' + G.showDate((inv.exported.at || '').slice(0, 10)) + '. It may create a duplicate in Tally.');
      rows.push({ inv, voucher: v, ok: !errors.length, errors: [...new Set(errors)], warnings, partyNew, newLedgers: [...new Set(r0.newLedgers || [])], type: t });
    }
    const vouchers = rows.filter(r => r.ok).map(r => r.voucher);
    const masters = [], mseen = new Set();
    for (const r of rows) if (r.ok && r.partyNew && !mseen.has(upper(r.voucher.party.ledger))) {
      mseen.add(upper(r.voucher.party.ledger));
      const p = r.voucher.party, sale = r.inv.kind === 'Sale';
      masters.push({ name: p.ledger, parent: sale ? 'Sundry Debtors' : 'Sundry Creditors', gstin: p.gstin, regType: p.regType, state: p.state || p.pos || '', fromInv: r.inv });
    }
    // Phase 28: sales / purchase / tax ledgers you chose to create (only those used by vouchers that pass)
    for (const r of rows) if (r.ok) for (const n of r.newLedgers) if (!mseen.has(n)) {
      mseen.add(n);
      const m = toCreate[n];
      masters.push(Object.assign({ kind: 'ledger', name: m.ledger }, ledgerGroupOf(m.category, m.key)));
    }
    return { rows, vouchers, masters, skipped, opts };
  }

  function envelope(report, company, body) {
    return ['<ENVELOPE>', ' <HEADER>', '  <TALLYREQUEST>Import Data</TALLYREQUEST>', ' </HEADER>', ' <BODY>', '  <IMPORTDATA>', '   <REQUESTDESC>', '    <REPORTNAME>' + report + '</REPORTNAME>',
      '    <STATICVARIABLES>', '     <SVCURRENTCOMPANY>' + xe(company) + '</SVCURRENTCOMPANY>', '    </STATICVARIABLES>', '   </REQUESTDESC>', '   <REQUESTDATA>']
      .concat(body, ['   </REQUESTDATA>', '  </IMPORTDATA>', ' </BODY>', '</ENVELOPE>']).join('\r\n');
  }
  /** New party ledgers, created before the vouchers. */
  /** Phase 28: mapping rows marked "create in Tally", by upper-case ledger name. */
  function createIndex(mapping) {
    const o = {};
    for (const r of mapping || []) if (r.create && r.ledger && String(r.ledger).trim() && r.category !== 'Party') o[upper(r.ledger)] = { ledger: String(r.ledger).trim(), category: r.category, key: r.key };
    return o;
  }
  /** Tally group (and GST details) for a new ledger of a mapping category. */
  function ledgerGroupOf(category, key) {
    const c = String(category || '');
    if (c === 'Sales') return { parent: 'Sales Accounts', category: c };
    if (c === 'Purchase') return { parent: 'Purchase Accounts', category: c };
    if (c === 'Fixed Asset') return { parent: 'Fixed Assets', category: c };
    if (c === 'Round Off') return { parent: 'Indirect Expenses', category: c };
    const m = /^(Output|Input) (CGST|SGST|IGST|Cess)$/.exec(c);
    if (m) return { parent: 'Duties & Taxes', category: c, taxType: 'GST', dutyHead: { CGST: 'Central Tax', SGST: 'State Tax', IGST: 'Integrated Tax', Cess: 'Cess' }[m[2]], rate: key === '' || key === undefined || isNaN(Number(key)) ? '' : Number(key) };
    if (c === 'TDS' || c === 'TCS') return { parent: 'Duties & Taxes', category: c };
    return { parent: 'Indirect Expenses', category: c };
  }
  /**
   * Phase 28: every non-party ledger the invoices need, with the mapped name (or '').
   * Returns [{category, key, ledger, suggestion, count, examples[]}].
   */
  function ledgerNeeds(invoices, client, opts) {
    opts = Object.assign({}, DEFAULT_OPTS, opts || {});
    opts.vt = vtOf(opts.vt);
    const idx = mapIndex(client.mapping), out = {};
    needLog = (category, key, ledger, suggestion, ctx) => {
      const k = category + '|' + key;
      const o = out[k] || (out[k] = { category, key, ledger, suggestion, count: 0, examples: [] });
      o.count++; if (ctx && o.examples.length < 5 && !o.examples.includes(ctx)) o.examples.push(ctx);
    };
    try {
      for (const inv of invoices) {
        if (inv.np || inv.noTally || (inv.kind !== 'Sale' && inv.kind !== 'Purchase')) continue;
        try { buildVoucher(inv, idx, opts, {}); } catch (e) { console.warn(e); }
      }
    } finally { needLog = null; }
    return Object.values(out).sort((a, b) => a.category.localeCompare(b.category) || String(a.key).localeCompare(String(b.key), undefined, { numeric: true }));
  }

  function mastersXml2(masters, company) {
    const body = [];
    for (const m of masters) {
      if (m.kind === 'ledger') {   // Phase 28: a sales / purchase / tax ledger
        body.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">', '     <LEDGER NAME="' + xe(m.name) + '" ACTION="Create">',
          '      <NAME.LIST TYPE="String"><NAME>' + xe(m.name) + '</NAME></NAME.LIST>',
          '      <PARENT>' + xe(m.parent) + '</PARENT>', '      <ISBILLWISEON>No</ISBILLWISEON>');
        if (m.taxType) body.push('      <TAXTYPE>' + xe(m.taxType) + '</TAXTYPE>');
        if (m.dutyHead) body.push('      <GSTDUTYHEAD>' + xe(m.dutyHead) + '</GSTDUTYHEAD>');
        if (m.rate !== '' && m.rate !== undefined) body.push('      <RATEOFTAXCALCULATION>' + xe(String(m.rate)) + '</RATEOFTAXCALCULATION>');
        body.push('     </LEDGER>', '    </TALLYMESSAGE>');
        continue;
      }
      body.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">', '     <LEDGER NAME="' + xe(m.name) + '" ACTION="Create">',
        '      <NAME.LIST TYPE="String"><NAME>' + xe(m.name) + '</NAME></NAME.LIST>',
        '      <PARENT>' + xe(m.parent) + '</PARENT>', '      <ISBILLWISEON>Yes</ISBILLWISEON>', '      <COUNTRYNAME>India</COUNTRYNAME>',
        '      <GSTREGISTRATIONTYPE>' + xe(m.gstin ? 'Regular' : 'Unregistered') + '</GSTREGISTRATIONTYPE>');
      if (m.gstin) body.push('      <PARTYGSTIN>' + xe(m.gstin) + '</PARTYGSTIN>');
      if (m.state) body.push('      <LEDSTATENAME>' + xe(m.state) + '</LEDSTATENAME>');
      body.push('     </LEDGER>', '    </TALLYMESSAGE>');
    }
    return envelope('All Masters', company, body);
  }
  /** Vouchers in accounting-invoice mode (ledger-wise). */
  function vouchersXml2(vouchers, company) {
    const body = [];
    for (const v of vouchers) {
      const view = 'Invoice Voucher View';
      body.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">', '     <VOUCHER VCHTYPE="' + xe(v.vchType) + '" ACTION="Create" OBJVIEW="' + view + '">',
        '      <DATE>' + tdate(v.date) + '</DATE>', '      <EFFECTIVEDATE>' + tdate(v.date) + '</EFFECTIVEDATE>',
        '      <VOUCHERTYPENAME>' + xe(v.vchType) + '</VOUCHERTYPENAME>');
      if (v.number) body.push('      <VOUCHERNUMBER>' + xe(v.number) + '</VOUCHERNUMBER>');
      if (v.refNo) body.push('      <REFERENCE>' + xe(v.refNo) + '</REFERENCE>', '      <REFERENCEDATE>' + tdate(v.refDate) + '</REFERENCEDATE>');
      body.push('      <PARTYLEDGERNAME>' + xe(v.party.ledger) + '</PARTYLEDGERNAME>', '      <PARTYNAME>' + xe(v.party.ledger) + '</PARTYNAME>');
      if (v.party.gstin) body.push('      <PARTYGSTIN>' + xe(v.party.gstin) + '</PARTYGSTIN>');
      body.push('      <GSTREGISTRATIONTYPE>' + xe(v.party.gstin ? 'Regular' : 'Unregistered/Consumer') + '</GSTREGISTRATIONTYPE>');
      if (v.party.state) body.push('      <STATENAME>' + xe(v.party.state) + '</STATENAME>');
      if (v.party.pos) body.push('      <PLACEOFSUPPLY>' + xe(v.party.pos) + '</PLACEOFSUPPLY>');
      body.push('      <NARRATION>' + xe(v.narration) + '</NARRATION>', '      <ISINVOICE>Yes</ISINVOICE>', '      <PERSISTEDVIEW>' + view + '</PERSISTEDVIEW>');
      for (const l of v.lines) {
        body.push('      <LEDGERENTRIES.LIST>', '       <LEDGERNAME>' + xe(l.ledger) + '</LEDGERNAME>',
          '       <ISDEEMEDPOSITIVE>' + (l.dr ? 'Yes' : 'No') + '</ISDEEMEDPOSITIVE>');
        if (l.kind === 'party') body.push('       <ISPARTYLEDGER>Yes</ISPARTYLEDGER>');
        body.push('       <AMOUNT>' + (l.dr ? '-' : '') + l.amount.toFixed(2) + '</AMOUNT>', '      </LEDGERENTRIES.LIST>');
      }
      body.push('     </VOUCHER>', '    </TALLYMESSAGE>');
    }
    return envelope('Vouchers', company, body);
  }
  /**
   * Phase 18: separate TDS journal vouchers (one per purchase bill): Dr party, Cr TDS payable ledger.
   * j = {date, vchType, party, tdsLedger, amount, narration}
   */
  function tdsJournalXml(journals, company) {
    const body = [];
    for (const j of journals) {
      const view = 'Accounting Voucher View';
      body.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">', '     <VOUCHER VCHTYPE="' + xe(j.vchType) + '" ACTION="Create" OBJVIEW="' + view + '">',
        '      <DATE>' + tdate(j.date) + '</DATE>', '      <EFFECTIVEDATE>' + tdate(j.date) + '</EFFECTIVEDATE>',
        '      <VOUCHERTYPENAME>' + xe(j.vchType) + '</VOUCHERTYPENAME>',
        '      <NARRATION>' + xe(j.narration) + '</NARRATION>', '      <PERSISTEDVIEW>' + view + '</PERSISTEDVIEW>',
        '      <ALLLEDGERENTRIES.LIST>', '       <LEDGERNAME>' + xe(j.party) + '</LEDGERNAME>', '       <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>',
        '       <ISPARTYLEDGER>Yes</ISPARTYLEDGER>', '       <AMOUNT>-' + Number(j.amount).toFixed(2) + '</AMOUNT>', '      </ALLLEDGERENTRIES.LIST>',
        '      <ALLLEDGERENTRIES.LIST>', '       <LEDGERNAME>' + xe(j.tdsLedger) + '</LEDGERNAME>', '       <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>',
        '       <AMOUNT>' + Number(j.amount).toFixed(2) + '</AMOUNT>', '      </ALLLEDGERENTRIES.LIST>',
        '     </VOUCHER>', '    </TALLYMESSAGE>');
    }
    return envelope('Vouchers', company, body);
  }
  /** Phase 18: new TDS payable ledgers (under Duties & Taxes), created before the journals. */
  function tdsLedgerXml(names, company) {
    const body = [];
    for (const n of names) body.push('    <TALLYMESSAGE xmlns:UDF="TallyUDF">', '     <LEDGER NAME="' + xe(n) + '" ACTION="Create">',
      '      <NAME.LIST TYPE="String"><NAME>' + xe(n) + '</NAME></NAME.LIST>', '      <PARENT>Duties &amp; Taxes</PARENT>', '     </LEDGER>', '    </TALLYMESSAGE>');
    return envelope('All Masters', company, body);
  }
  /** Tally's answer to an import: {created, altered, errors, ignored, messages[]} */
  function importResult(text) {
    const t = String(text || '');
    const n = tag => { const m = new RegExp('<' + tag + '>\\s*(-?\\d+)\\s*</' + tag + '>', 'i').exec(t); return m ? +m[1] : 0; };
    const messages = [...t.matchAll(/<LINEERROR>([\s\S]*?)<\/LINEERROR>/gi)].map(m => m[1].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&apos;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&').trim()).filter(Boolean);
    const known = /<(CREATED|ALTERED|ERRORS)>/i.test(t);
    return { created: n('CREATED'), altered: n('ALTERED'), errors: n('ERRORS') + n('EXCEPTIONS') + (known ? 0 : 1), ignored: n('IGNORED'), messages: known || messages.length ? messages : ['TallyPrime gave an answer the tool does not understand.'] };
  }
  function previewRows(prep) {
    return prep.rows.map(r => ({ 'Result': r.ok ? 'OK' : 'NOT EXPORTED', 'Voucher Type': r.voucher.vchType, 'Voucher No / Supplier Inv No': r.voucher.number || r.voucher.refNo,
      'Date': G.showDate(r.voucher.date), 'Party Ledger': r.voucher.party.ledger || '', 'Party Ledger in Tally': r.voucher.party.ledger ? (r.partyNew ? 'NEW - will be created' : 'Existing') : '',
      'GSTIN': r.voucher.party.gstin, 'Amount': (r.voucher.lines.find(l => l.kind === 'party') || {}).amount || 0, 'Problems': r.errors.concat(r.warnings).join(' '), 'File': r.inv.fileName }))
      .concat(prep.skipped.map(s => ({ 'Result': s.blocked ? 'BLOCKED' : 'SKIPPED', 'Voucher Type': '', 'Voucher No / Supplier Inv No': s.inv.f.invoiceNo, 'Date': G.showDate(s.inv.f.invoiceDate), 'Party Ledger': '', 'Party Ledger in Tally': '', 'GSTIN': '', 'Amount': s.inv.f.total || 0, 'Problems': s.why, 'File': s.inv.fileName })));
  }

  window.Tally = { ledgerNeeds, createIndex, ledgerGroupOf, tdsJournalXml, tdsLedgerXml, fingerprint, finalBlockers, isFinal, stage, exportPrep, mastersXml2, vouchersXml2, importResult, previewRows, dupKey, typeOf, vtOf, DEFAULT_OPTS, prepare, buildVoucher, mapIndex, hasMissing, voucherWorkbook, voucherRows, voucherXml, ledgerMasters, exceptionReport, HEADERS, partyKey, tallyNames };
})();
