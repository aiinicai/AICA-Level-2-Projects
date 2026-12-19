/* Phase 31: sales / purchase invoices from an Excel sheet filled by the client.
   Templates to download, reading a filled sheet, and turning its rows into invoices.
   Works fully offline (SheetJS from the tool's own libs folder). */
(function () {
  'use strict';
  const G = window.GST;

  const COMMON_HEAD = ['Type', 'Invoice No', 'Invoice Date', 'PARTY NAME', 'PARTY GSTIN', 'Place of Supply', 'HSN/SAC', 'GST Rate %', 'Taxable Value',
    'IGST', 'CGST', 'SGST', 'Cess', 'Round Off', 'Invoice Total', 'Reverse Charge', 'Original Invoice No', 'Original Invoice Date'];
  function headers(kind) {
    const h = COMMON_HEAD.map(x => x === 'PARTY NAME' ? (kind === 'Sale' ? 'Customer Name' : 'Supplier Name') : x === 'PARTY GSTIN' ? (kind === 'Sale' ? 'Customer GSTIN' : 'Supplier GSTIN') : x);
    if (kind === 'Purchase') h.push('ITC Eligible', 'Fixed Asset');
    return h;
  }
  const HELP = {
    'Type': 'Tax Invoice, Credit Note, Debit Note or Bill of Supply. Blank = Tax Invoice.',
    'Invoice No': 'Required. Exactly as printed on the invoice.',
    'Invoice Date': 'Required. DD-MM-YYYY, for example 05-12-2026 (an Excel date also works).',
    'Customer Name': 'Required.',
    'Supplier Name': 'Required.',
    'Customer GSTIN': 'Leave blank for a sale to a person or business without GSTIN (B2C).',
    'Supplier GSTIN': 'Leave blank only for an unregistered supplier.',
    'Place of Supply': 'State code (27) or state name. Blank = taken from the GSTIN.',
    'HSN/SAC': 'Optional. Several codes may be separated by commas.',
    'GST Rate %': 'Required: 0, 0.25, 3, 5, 12, 18, 28, 40… or Exempt, Nil rated, Non-GST.',
    'Taxable Value': 'Required. The value at this GST rate.',
    'IGST': 'Optional: blank = worked out from the rate (IGST for another state, else CGST + SGST).',
    'CGST': 'Optional, as IGST.', 'SGST': 'Optional, as IGST.', 'Cess': 'Optional.',
    'Round Off': 'Optional, for example -0.40 or 0.25.',
    'Invoice Total': 'Optional: blank = taxable value + tax + cess + round off.',
    'Reverse Charge': 'Yes or No. Blank = No.',
    'Original Invoice No': 'For a credit / debit note: the invoice it adjusts.',
    'Original Invoice Date': 'For a credit / debit note.',
    'ITC Eligible': 'Y or N. Blank = the tool decides (Section 17(5) check).',
    'Fixed Asset': 'Yes if it is a capital good (machinery, computer…). Blank = No.'
  };

  /** The ready-made template for 'Sale' or 'Purchase', with 2 made-up example invoices. */
  function template(kind, client) {
    const XLSX = window.XLSX;
    const h = headers(kind);
    const own = String((client && client.gstin) || '27AAAAA0000A1Z5').slice(0, 2);
    const ex = kind === 'Sale'
      ? [['Tax Invoice', 'INV/26-27/001', '05-12-2026', 'Example Traders (delete this row)', own + 'AAAAA0000A1Z5', own, '7308', 18, 10000, '', '', '', '', '', '', 'No', '', ''],
        ['Tax Invoice', 'INV/26-27/002', '06-12-2026', 'Example Buyer, two rates (delete)', '', own, '7308', 18, 5000, '', '', '', '', '', '', 'No', '', ''],
        ['Tax Invoice', 'INV/26-27/002', '06-12-2026', 'Example Buyer, two rates (delete)', '', own, '8481', 12, 2000, '', '', '', '', '', '', 'No', '', '']]
      : [['Tax Invoice', 'S-145', '04-12-2026', 'Example Supplier (delete this row)', own + 'AAAAA0000A1Z5', own, '7214', 18, 20000, '', 1800, 1800, '', '', 23600, 'No', '', '', 'Y', ''],
        ['Credit Note', 'CN-07', '10-12-2026', 'Example Supplier (delete this row)', own + 'AAAAA0000A1Z5', own, '7214', 18, -1000, '', '', '', '', '', '', 'No', 'S-145', '04-12-2026', 'Y', '']];
    const ws = XLSX.utils.aoa_to_sheet([h].concat(ex));
    ws['!cols'] = h.map(x => ({ wch: Math.max(12, x.length + 2) }));
    ws['!cols'][3].wch = 34;
    const help = [['SHAHSOL INVOICE MANAGEMENT WORKFLOW – ' + (kind === 'Sale' ? 'Sales' : 'Purchase') + ' invoices in Excel'], [''],
      ['How to fill:'], ['1. One row per invoice. An invoice with several GST rates gets one row per rate, with the same Invoice No, Date and party.'],
      ['2. Delete the example rows. Do not change the column headings.'], ['3. Credit notes: Type = Credit Note, amounts as positive numbers (the tool treats them as a note), and the Original Invoice No / Date.'],
      ['4. Save the file and upload it in the tool: Upload Invoices > "Upload invoices from Excel".'], [''], ['Column', 'What to type']]
      .concat(h.map(x => [x, HELP[x] || '']));
    const wh = XLSX.utils.aoa_to_sheet(help);
    wh['!cols'] = [{ wch: 24 }, { wch: 100 }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, kind === 'Sale' ? 'Sales' : 'Purchases');
    XLSX.utils.book_append_sheet(wb, wh, 'How to fill');
    if (G.brandWorkbook) G.brandWorkbook(wb, (kind === 'Sale' ? 'Sales' : 'Purchase') + ' Invoice Template');
    return wb;
  }

  // ---------------------------------------------------------------- reading a filled sheet
  const norm = s => String(s == null ? '' : s).toLowerCase().replace(/[^a-z0-9%]+/g, ' ').trim();
  const COLS = {   // our field -> accepted heading words
    type: ['type', 'document type', 'invoice type', 'voucher type'],
    no: ['invoice no', 'invoice number', 'bill no', 'inv no', 'voucher no', 'note no', 'document no'],
    date: ['invoice date', 'date', 'bill date', 'inv date', 'voucher date'],
    name: ['customer name', 'supplier name', 'party name', 'party', 'name', 'buyer name', 'vendor name'],
    gstin: ['customer gstin', 'supplier gstin', 'party gstin', 'gstin', 'gstin uin', 'gst no'],
    pos: ['place of supply', 'pos', 'state code', 'state'],
    hsn: ['hsn sac', 'hsn', 'sac', 'hsn code'],
    rate: ['gst rate %', 'gst rate', 'rate %', 'rate', 'tax rate', 'gst %'],
    taxable: ['taxable value', 'taxable amount', 'taxable', 'assessable value', 'value'],
    igst: ['igst', 'igst amount'], cgst: ['cgst', 'cgst amount'], sgst: ['sgst', 'sgst amount', 'sgst utgst', 'utgst'], cess: ['cess', 'cess amount'],
    roundOff: ['round off', 'rounding', 'round off amount'],
    total: ['invoice total', 'invoice value', 'total', 'grand total', 'bill amount', 'total amount'],
    rcm: ['reverse charge', 'rcm'],
    origNo: ['original invoice no', 'original invoice number', 'against invoice no'],
    origDate: ['original invoice date', 'against invoice date'],
    itc: ['itc eligible', 'itc'], fa: ['fixed asset', 'capital goods']
  };
  function mapHeads(row) {
    const m = {};
    row.forEach((h, i) => {
      const n = norm(h);
      if (!n) return;
      for (const [k, words] of Object.entries(COLS)) if (m[k] === undefined && words.some(w => n === norm(w))) { m[k] = i; return; }
    });
    return m;
  }
  const isoDate = v => {
    if (v instanceof Date && !isNaN(v)) { const p = n => String(n).padStart(2, '0'); return v.getFullYear() + '-' + p(v.getMonth() + 1) + '-' + p(v.getDate()); }
    if (typeof v === 'number' && v > 20000 && v < 80000) { const d = new Date(Math.round((v - 25569) * 864e5)); return d.toISOString().slice(0, 10); }
    return G.parseDate(String(v || '')) || '';
  };
  const num = v => {
    if (v === '' || v === null || v === undefined) return null;
    if (typeof v === 'number') return v;
    const n = G.num ? G.num(String(v)) : Number(String(v).replace(/[₹,\s]/g, ''));
    return n === null || isNaN(n) ? NaN : n;
  };
  const NT = { exempt: 'Exempt', 'nil rated': 'Nil rated', nil: 'Nil rated', 'non gst': 'Non-GST', nongst: 'Non-GST', 'not taxable': 'Non-GST' };
  function stateCode(v, gstin) {
    const s = String(v == null ? '' : v).trim();
    if (/^\d{1,2}$/.test(s)) { const c = s.padStart(2, '0'); if (G.STATES[c]) return c; }
    if (s) { const c = G.stateCodeFromText ? G.stateCodeFromText(s) : ''; if (c) return c; const hit = Object.entries(G.STATES).find(([, n]) => n.toLowerCase() === s.toLowerCase()); if (hit) return hit[0]; }
    const g = String(gstin || '').slice(0, 2);
    return G.STATES[g] ? g : '';
  }
  function docTypeOf(v) {
    const n = norm(v);
    if (/credit/.test(n)) return 'Credit Note';
    if (/debit/.test(n)) return 'Debit Note';
    if (/bill of supply/.test(n)) return 'Bill of Supply';
    return 'Tax Invoice';
  }

  /**
   * Read a filled workbook. kind: 'Sale' | 'Purchase' (from the user's choice; the sheet name may confirm it).
   * Returns { invoices: [{kind, docType, f, rates, rows[], cells[], notes[], itcEligible, problems[]}], errors: [{sheet, row, msg}], sheets }
   */
  function read(wb, kind, client) {
    const XLSX = window.XLSX;
    const out = [], errors = [], used = [];
    const own = String(client.gstin || '').toUpperCase(), ownState = own.slice(0, 2);
    for (const sn of wb.SheetNames) {
      if (/how to fill|instruction|help/i.test(sn)) continue;
      const rows = XLSX.utils.sheet_to_json(wb.Sheets[sn], { header: 1, raw: true, defval: '' });
      let hi = rows.findIndex(r => { const m = mapHeads(r); return m.no !== undefined && m.taxable !== undefined; });
      if (hi < 0) continue;
      const m = mapHeads(rows[hi]);
      const heads = rows[hi].map(String);
      used.push(sn);
      const groups = new Map();
      for (let r = hi + 1; r < rows.length; r++) {
        const row = rows[r], rn = r + 1, cell = k => m[k] === undefined ? '' : row[m[k]];
        if (!row.some(v => String(v).trim() !== '')) continue;
        if (/\(delete/i.test(String(cell('name')))) { errors.push({ sheet: sn, row: rn, msg: 'Example row from the template – left out.', skip: true }); continue; }
        const no = String(cell('no')).trim(), date = isoDate(cell('date')), name = String(cell('name')).trim(), gstin = String(cell('gstin')).toUpperCase().replace(/\s/g, '');
        const bad = [];
        if (!no) bad.push('Invoice No is empty');
        if (!date) bad.push('Invoice Date "' + cell('date') + '" is not a date (use DD-MM-YYYY)');
        if (!name && !gstin) bad.push((kind === 'Sale' ? 'Customer' : 'Supplier') + ' name is empty');
        const rateTxt = String(cell('rate')).trim(), ntName = NT[norm(rateTxt)] || '';
        const rate = ntName ? 0 : num(String(rateTxt).replace('%', ''));
        if (!ntName && (rate === null || isNaN(rate))) bad.push('GST Rate % "' + rateTxt + '" is not a number');
        const taxable = num(cell('taxable'));
        if (taxable === null || isNaN(taxable)) bad.push('Taxable Value "' + cell('taxable') + '" is not a number');
        const amts = {};
        for (const k of ['igst', 'cgst', 'sgst', 'cess', 'roundOff', 'total']) { const v = num(cell(k)); if (v !== null && isNaN(v)) bad.push(k.toUpperCase() + ' "' + cell(k) + '" is not a number'); amts[k] = v; }
        if (bad.length) { errors.push({ sheet: sn, row: rn, msg: bad.join('; ') + '.' }); continue; }
        const key = [no.toUpperCase(), date, (gstin || name).toUpperCase()].join('|');
        let g = groups.get(key);
        if (!g) {
          g = { sheet: sn, no, date, name, gstin, docType: docTypeOf(cell('type')), pos: stateCode(cell('pos'), kind === 'Sale' ? (gstin || own) : own), hsn: [], lines: [], rows: [], cells: [],
            rcm: /^y/i.test(String(cell('rcm')).trim()) ? 'Yes' : 'No', origNo: String(cell('origNo')).trim(), origDate: isoDate(cell('origDate')),
            itc: /^[yn]$/i.test(String(cell('itc')).trim()) ? String(cell('itc')).trim().toUpperCase() : '', fa: /^y/i.test(String(cell('fa')).trim()), total: null, roundOff: null };
          groups.set(key, g);
        }
        String(cell('hsn')).split(/[,;\s]+/).map(x => x.trim()).filter(x => /^\d{2,8}$/.test(x)).forEach(x => { if (!g.hsn.includes(x)) g.hsn.push(x); });
        g.lines.push({ rate, ntName, taxable, igst: amts.igst, cgst: amts.cgst, sgst: amts.sgst, cess: amts.cess });
        if (amts.total !== null && g.total === null) g.total = amts.total;
        if (amts.roundOff !== null) g.roundOff = (g.roundOff || 0) + amts.roundOff;
        g.rows.push(rn);
        g.cells.push(heads.reduce((o, h, i) => { if (h && String(row[i]).trim() !== '') o[h] = row[i] instanceof Date ? isoDate(row[i]) : row[i]; return o; }, {}));
      }
      for (const g of groups.values()) out.push(build(g, kind, client, own, ownState));
    }
    return { invoices: out, errors, sheets: used };
  }

  function build(g, kind, client, own, ownState) {
    const notes = [];
    const note = /Credit Note|Debit Note/.test(g.docType);
    const partyState = (g.gstin || '').slice(0, 2);
    // inter-state: sale to another state (place of supply), or purchase from a supplier of another state
    const inter = kind === 'Sale' ? !!(g.pos && ownState && g.pos !== ownState) : !!(partyState && ownState && partyState !== ownState);
    let worked = false;
    const rates = g.lines.map(l => {
      const t = Math.abs(l.taxable) * (note && l.taxable < 0 ? 1 : 1);
      const r = { rate: l.rate, taxable: G.round2(note ? Math.abs(l.taxable) : l.taxable), cgst: 0, sgst: 0, igst: 0, cess: G.round2(Math.abs(l.cess || 0)) };
      if (l.ntName) { r.nt = l.ntName; return r; }
      const given = [l.igst, l.cgst, l.sgst].some(v => v !== null && v !== undefined);
      if (given) { r.igst = G.round2(Math.abs(l.igst || 0)); r.cgst = G.round2(Math.abs(l.cgst || 0)); r.sgst = G.round2(Math.abs(l.sgst || 0)); }
      else if (g.rcm !== 'Yes' && l.rate) {
        worked = true;
        const tax = G.round2(t * l.rate / 100);
        if (inter) r.igst = tax; else { r.cgst = G.round2(tax / 2); r.sgst = G.round2(tax / 2); }
      }
      return r;
    });
    if (worked) notes.push('GST amounts were not in the Excel row, so they were worked out from the rate (' + (inter ? 'IGST, another state' : 'CGST + SGST, same state') + ').');
    const s = k => G.round2(rates.reduce((a, r) => a + (Number(r[k]) || 0), 0));
    const nonGst = G.round2(rates.filter(r => r.nt).reduce((a, r) => a + r.taxable, 0));
    const taxSum = s('cgst') + s('sgst') + s('igst') + s('cess');
    const roundOff = g.roundOff === null ? 0 : G.round2(g.roundOff);
    let total = g.total === null ? null : G.round2(note ? Math.abs(g.total) : g.total);
    if (total === null) { total = G.round2(s('taxable') + taxSum + roundOff); notes.push('Invoice Total was not in the Excel row; it was worked out (taxable value + tax + round off).'); }
    const me = { name: client.name || '', gstin: own };
    const party = { name: g.name, gstin: g.gstin };
    const sup = kind === 'Sale' ? me : party, rec = kind === 'Sale' ? party : me;
    const f = {
      invoiceNo: g.no, invoiceDate: g.date, supplierName: sup.name, supplierGstin: sup.gstin, recipientName: rec.name, recipientGstin: rec.gstin,
      posCode: g.pos, placeOfSupply: G.STATES[g.pos] || '', hsnList: g.hsn, reverseCharge: g.rcm,
      taxable: G.round2(s('taxable') - nonGst), nonGst, cgst: s('cgst'), sgst: s('sgst'), igst: s('igst'), cess: s('cess'), roundOff, total,
      origInvNo: g.origNo, origInvDate: g.origDate, noteReason: ''
    };
    if (kind === 'Purchase') { f.supplierReg = g.gstin ? 'REG' : 'URD'; if (g.fa) f.fixedAsset = 'Yes'; }
    return { kind, docType: g.docType, f, rates, rows: g.rows, sheet: g.sheet, cells: g.cells, notes, itcEligible: g.itc };
  }

  window.ExcelInv = { template, read, headers };
})();
