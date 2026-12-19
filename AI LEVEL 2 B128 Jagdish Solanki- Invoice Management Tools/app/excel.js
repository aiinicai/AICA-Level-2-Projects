/* Excel output: Sales/Purchase registers, ledger mapping template and import. Uses SheetJS. */
(function () {
  'use strict';
  const G = window.GST;
  const INR_FMT = '[>=10000000]##\\,##\\,##\\,##0.00;[>=100000]##\\,##\\,##0.00;#,##0.00';

  function localDate(iso) {
    const d = new Date(iso);
    return isNaN(d) ? '' : String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear();
  }
  function serial(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    if (!m) return null;
    return (Date.UTC(+m[1], +m[2] - 1, +m[3]) - Date.UTC(1899, 11, 30)) / 86400000;
  }

  /** One row per invoice per GST rate. Round-off goes on the first row of each invoice. */
  /** Debit / Credit Notes register: one row per note per GST rate, amounts as printed on the note. */
  function noteRows(invoices) {
    const V = window.Validate;
    const list = invoices.filter(i => V.isNote(i) && i.kind !== 'Unclassified' && !i.np)
      .sort((a, b) => (a.kind || '').localeCompare(b.kind || '') || (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9'));
    const rows = [];
    list.forEach((inv, n) => {
      const f = inv.f, sale = inv.kind === 'Sale';
      const orig = inv.linkId ? invoices.find(o => o.id === inv.linkId) : null;
      const rates = inv.rates && inv.rates.length ? inv.rates : [{ rate: '', taxable: f.taxable || 0, cgst: f.cgst, sgst: f.sgst, igst: f.igst, cess: f.cess }];
      rates.forEach((r, k) => {
        const ro = k === 0 ? (f.roundOff || 0) : 0;
        const pg = sale ? f.recipientGstin : f.supplierGstin;
        rows.push({
          'Sr No': n + 1, 'Note Type': V.noteLabel(inv), 'Date': f.invoiceDate || '', 'Note No': f.invoiceNo || '',
          'Original Invoice No': f.origInvNo || '', 'Original Invoice Date': f.origInvDate || (orig ? orig.f.invoiceDate : '') || '',
          'Original in Tool': orig ? 'Yes (linked)' : (f.origInvNo ? 'No' : 'Reference missing'),
          'Reason': f.noteReason || '', 'Party Name': (sale ? f.recipientName : f.supplierName) || '', 'GSTIN': pg || '',
          'State': pg ? G.stateFromGstin(pg) : '', 'Place of Supply': f.placeOfSupply || '',
          'Taxable Value': r.nt ? 0 : G.round2(r.taxable || 0), 'Not Taxable Value': r.nt ? G.round2(r.taxable || 0) : 0, 'GST Rate': r.nt ? r.nt : r.rate === '' || r.rate === null ? '' : r.rate,
          'CGST': G.round2(r.cgst || 0), 'SGST': G.round2(r.sgst || 0), 'IGST': G.round2(r.igst || 0), 'Cess': G.round2(r.cess || 0),
          'Round-off': G.round2(ro), 'Total': G.round2((r.taxable || 0) + (r.cgst || 0) + (r.sgst || 0) + (r.igst || 0) + (r.cess || 0) + ro),
          'GST Effect': V.noteEffect(inv), 'Status': inv.status,
          'Reviewed By': inv.reviewed ? inv.reviewed.by + ' (' + localDate(inv.reviewed.at) + ')' : '', 'Source File': G.fileLabel(inv)
        });
      });
    });
    return rows;
  }
  function registerRows(invoices, kind) {
    if (kind === 'Notes') return noteRows(invoices);
    const list = invoices.filter(i => i.kind === kind)
      .sort((a, b) => (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9') || String(a.f.invoiceNo).localeCompare(String(b.f.invoiceNo)));
    const rows = [];
    list.forEach((inv, n) => {
      const f = inv.f;
      const partyGstin = kind === 'Sale' ? f.recipientGstin : f.supplierGstin;
      const partyName = kind === 'Sale' ? f.recipientName : f.supplierName;
      const rates = inv.rates && inv.rates.length ? inv.rates : [{ rate: '', taxable: f.taxable || 0, cgst: f.cgst, sgst: f.sgst, igst: f.igst, cess: f.cess }];
      // a credit note reduces sales / purchases, so its amounts are shown as minus figures
      const sg = inv.docType === 'Credit Note' ? -1 : 1;
      rates.forEach((r0, k) => {
        const r = { rate: r0.rate, nt: r0.nt || '', taxable: sg * (r0.taxable || 0), cgst: sg * (r0.cgst || 0), sgst: sg * (r0.sgst || 0), igst: sg * (r0.igst || 0), cess: sg * (r0.cess || 0) };
        const ro = k === 0 ? sg * (f.roundOff || 0) : 0;
        const tot = G.round2((r.taxable || 0) + (r.cgst || 0) + (r.sgst || 0) + (r.igst || 0) + (r.cess || 0) + ro);
        const row = {
          'Sr No': n + 1,
          'Date': f.invoiceDate || '',
          'Invoice No': f.invoiceNo || '',
          'Document Type': inv.docType || 'Tax Invoice',
          'Party Name': partyName || (kind === 'Sale' && !partyGstin ? 'Cash / B2C customer' : ''),
          'GSTIN': partyGstin || 'Unregistered',
          'State': partyGstin ? G.stateFromGstin(partyGstin) : '',
          'Place of Supply': f.placeOfSupply || '',
          'HSN': (f.hsnList || []).join(', '),
          'Taxable Value': r.nt ? 0 : G.round2(r.taxable || 0),
          'Not Taxable Value': r.nt ? G.round2(r.taxable || 0) : 0,   // Phase 25: GST not applicable (non-GST / exempt / nil rated)
          'GST Rate': r.nt ? r.nt : r.rate === '' || r.rate === null ? '' : r.rate,
          'CGST': G.round2(r.cgst || 0),
          'SGST': G.round2(r.sgst || 0),
          'IGST': G.round2(r.igst || 0),
          'Cess': G.round2(r.cess || 0),
          'Round-off': G.round2(ro),
          'Total': tot,
          'Reverse Charge': f.reverseCharge || 'No'
        };
        // Phase 16: purchases from a supplier with no GSTIN are also shown in a column of their own
        if (kind === 'Purchase') row['Purchase from Unregistered party'] = partyGstin ? 0 : tot;
        if (kind === 'Purchase') row['ITC Eligible'] = inv.itcEligible || '';
        // Phase 25: fixed asset (capital goods) purchase
        if (kind === 'Purchase') { row['Fixed Asset'] = f.fixedAsset === 'Yes' ? 'Yes' : ''; row['Asset Ledger'] = f.fixedAsset === 'Yes' ? (f.assetLedger || '') : ''; }
        // Phase 26: TDS (Income-tax Act 2025, s. 393) – on the first row of the bill only, so totals are not doubled
        if (kind === 'Purchase') {
          const t = inv.tds && inv.tds.decision === 'Y' && inv.docType !== 'Credit Note' && inv.docType !== 'Debit Note' ? inv.tds : null;
          row['TDS Section'] = k === 0 && t ? '393(1) Sl. ' + t.section : (k === 0 && inv.tds && inv.tds.decision === 'N' ? 'Not deducted' : '');
          row['TDS Amount'] = k === 0 && t ? Number(t.amount) || 0 : 0;
          row['Net Payable'] = k === 0 ? G.round2(sg * (Number(f.total) || 0) - (t ? Number(t.amount) || 0 : 0)) : 0;
        }
        // Phase 17: why ITC is N (or that a possible 17(5) block was checked)
        if (kind === 'Purchase') row['ITC Note'] = inv.itcBlock && inv.itcBlock.decided === 'blocked' ? 'Blocked u/s ' + inv.itcBlock.codes.join(', ')
          : inv.itcBlock && inv.itcBlock.decided === 'allowed' ? 'Checked u/s ' + inv.itcBlock.codes.join(', ') + ': not blocked'
          : (inv.problems || []).some(x => x.code === 'GST-14') ? 'Possible 17(5) block: not yet decided'
          : !partyGstin ? 'No supplier GSTIN' : '';
        // Phase 22: the supplier's MSME (Udyam) registration and the payment due date
        if (kind === 'Purchase') {
          const md = G.msmeDue(inv);
          row['MSME Udyam No'] = f.msmeUdyam || '';
          row['MSME Category'] = f.msmeUdyam ? [f.msmeCategory, f.msmeActivity].filter(Boolean).join(' – ') || 'Not known' : '';
          row['MSME Pay By (45 days)'] = md && md.covered !== false && md.d45 ? md.d45 : '';
        }
        row['Status'] = inv.status;
        row['Reviewed By'] = inv.reviewed ? inv.reviewed.by + ' (' + localDate(inv.reviewed.at) + ')' : '';
        row['Source File'] = G.fileLabel(inv);
        rows.push(row);
      });
    });
    return rows;
  }

  const AMT_COLS = ['Taxable Value', 'Not Taxable Value', 'CGST', 'SGST', 'IGST', 'Cess', 'Round-off', 'Total', 'Purchase from Unregistered party', 'TDS Amount', 'Net Payable'];

  function rateSummary(rows) {
    const g = {};
    for (const r of rows) {
      const k = r['GST Rate'] === '' ? 'Unknown' : r['GST Rate'];
      g[k] = g[k] || { 'GST Rate (%)': k, 'No. of Invoices': new Set(), 'Taxable Value': 0, 'Not Taxable Value': 0, 'CGST': 0, 'SGST': 0, 'IGST': 0, 'Cess': 0, 'Total Tax': 0 };
      const x = g[k];
      x['No. of Invoices'].add((r['Invoice No'] || r['Note No']) + '|' + r['Source File']);
      for (const c of ['Taxable Value', 'Not Taxable Value', 'CGST', 'SGST', 'IGST', 'Cess']) x[c] = G.round2(x[c] + (r[c] || 0));
      x['Total Tax'] = G.round2(x.CGST + x.SGST + x.IGST + x.Cess);
    }
    const out = Object.values(g).map(x => ({ ...x, 'No. of Invoices': x['No. of Invoices'].size }))
      .sort((a, b) => { const o = x => x === 'Unknown' ? 2 : typeof x === 'number' ? 0 : 1; return o(a['GST Rate (%)']) - o(b['GST Rate (%)']) || (Number(a['GST Rate (%)']) || 0) - (Number(b['GST Rate (%)']) || 0); });
    return out;
  }

  function styleSheet(ws, headers, amountCols, dateCols, widths) {
    const range = XLSX.utils.decode_range(ws['!ref']);
    for (let R = 1; R <= range.e.r; R++) {
      headers.forEach((h, C) => {
        const cell = ws[XLSX.utils.encode_cell({ r: R, c: C })];
        if (!cell) return;
        if (amountCols.includes(h) && typeof cell.v === 'number') cell.z = cell.v < 0 ? '#,##0.00' : INR_FMT;
        if (dateCols.includes(h)) {
          const s = serial(cell.v);
          if (s !== null) { cell.t = 'n'; cell.v = s; cell.z = 'dd-mm-yyyy'; }
        }
      });
    }
    ws['!cols'] = headers.map(h => ({ wch: widths[h] || Math.max(10, h.length + 2) }));
    ws['!autofilter'] = { ref: XLSX.utils.encode_range({ s: { r: 0, c: 0 }, e: { r: Math.max(0, range.e.r - 1), c: headers.length - 1 } }) };
  }

  const WIDTHS = { 'MSME Udyam No': 21, 'MSME Category': 20, 'MSME Pay By (45 days)': 14, 'Purchase from Unregistered party': 18, 'ITC Note': 30, 'Note Type': 30, 'Note No': 16, 'Original Invoice No': 18, 'Original Invoice Date': 14, 'Original in Tool': 16, 'Reason': 28, 'GST Effect': 50, 'Sr No': 6, 'Date': 12, 'Invoice No': 18, 'Document Type': 14, 'Party Name': 34, 'GSTIN': 18, 'State': 16, 'Place of Supply': 16, 'HSN': 12, 'Taxable Value': 15, 'GST Rate': 9, 'CGST': 12, 'SGST': 12, 'IGST': 12, 'Cess': 10, 'Round-off': 10, 'Total': 15, 'Reverse Charge': 9, 'ITC Eligible': 9, 'Status': 13, 'Reviewed By': 14, 'Source File': 30 };

  function buildRegisterWorkbook(invoices, kind, client) {
    const rows = registerRows(invoices, kind);
    const wb = XLSX.utils.book_new();
    const headers = rows.length ? Object.keys(rows[0]) : Object.keys(registerRows([{ kind: kind === 'Notes' ? 'Sale' : kind, docType: kind === 'Notes' ? 'Credit Note' : 'Tax Invoice', f: {}, rates: [{}], fileName: '' }], kind)[0]);
    const regName = kind === 'Sale' ? 'Sales Register' : kind === 'Notes' ? 'Debit - Credit Notes Register' : 'Purchase Register';
    const totals = {};
    headers.forEach(h => { totals[h] = ''; });
    totals['Party Name'] = 'TOTAL';
    for (const c of AMT_COLS) totals[c] = G.round2(rows.reduce((s, r) => s + (r[c] || 0), 0));
    const title = [[G.brandLine()], [regName + ' - ' + (client.name || '') + ' (' + (client.gstin || '') + ') - FY ' + (client.fy || '')]];
    const ws = XLSX.utils.aoa_to_sheet(title);
    XLSX.utils.sheet_add_json(ws, rows.concat(rows.length ? [totals] : []), { header: headers, origin: 'A3' });
    // shift styling: data starts row 4 (index 3)
    const range = XLSX.utils.decode_range(ws['!ref']);
    for (let R = 3; R <= range.e.r; R++) {
      headers.forEach((h, C) => {
        const cell = ws[XLSX.utils.encode_cell({ r: R, c: C })];
        if (!cell) return;
        if (AMT_COLS.includes(h) && typeof cell.v === 'number') cell.z = cell.v < 0 ? '#,##0.00' : INR_FMT;
        if (h === 'Date' || h === 'Original Invoice Date' || h === 'MSME Pay By (45 days)') { const s = serial(cell.v); if (s !== null) { cell.t = 'n'; cell.v = s; cell.z = 'dd-mm-yyyy'; } }
      });
    }
    ws['!cols'] = headers.map(h => ({ wch: WIDTHS[h] || 12 }));
    if (rows.length) ws['!autofilter'] = { ref: XLSX.utils.encode_range({ s: { r: 2, c: 0 }, e: { r: 2 + rows.length, c: headers.length - 1 } }) };
    XLSX.utils.book_append_sheet(wb, ws, regName);

    const sum = rateSummary(rows);
    const sh = ['GST Rate (%)', 'No. of Invoices', 'Taxable Value', 'Not Taxable Value', 'CGST', 'SGST', 'IGST', 'Cess', 'Total Tax'];
    const st = { 'GST Rate (%)': 'TOTAL', 'No. of Invoices': new Set(rows.map(r => (r['Invoice No'] || r['Note No']) + '|' + r['Source File'])).size };
    for (const c of sh.slice(2)) st[c] = G.round2(sum.reduce((s, r) => s + r[c], 0));
    const ws2 = XLSX.utils.json_to_sheet(sum.concat(sum.length ? [st] : []), { header: sh });
    styleSheet(ws2, sh, sh.slice(2), [], { 'GST Rate (%)': 12, 'No. of Invoices': 15, 'Taxable Value': 16, 'Total Tax': 15 });
    delete ws2['!autofilter'];
    XLSX.utils.book_append_sheet(wb, ws2, 'Rate-wise Summary');
    // Phase 22: MSME suppliers and payment due dates (Income-tax Act 2025 s. 37(2)(g), old s. 43B(h))
    if (kind === 'Purchase') {
      const ms = invoices.filter(i => i.kind === 'Purchase' && i.f && i.f.msmeUdyam)
        .sort((a, b) => (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9'));
      if (ms.length) {
        const mh = ['Supplier', 'Supplier GSTIN', 'Udyam No', 'Category', 'Activity', 'Invoice No', 'Invoice Date', 'Invoice Total', 'Pay By (15 days, no agreement)', 'Pay By (45 days, with agreement)', '45-day rule'];
        const mrows = ms.map(i => { const m = G.msmeDue(i) || {}; const f = i.f; return {
          'Supplier': f.supplierName || '', 'Supplier GSTIN': f.supplierGstin || '', 'Udyam No': f.msmeUdyam, 'Category': f.msmeCategory || 'Not known', 'Activity': f.msmeActivity || 'Not known',
          'Invoice No': f.invoiceNo || '', 'Invoice Date': f.invoiceDate || '', 'Invoice Total': (i.docType === 'Credit Note' ? -1 : 1) * (Number(f.total) || 0),
          'Pay By (15 days, no agreement)': m.covered === false ? '' : m.d15 || '', 'Pay By (45 days, with agreement)': m.covered === false ? '' : m.d45 || '',
          '45-day rule': m.covered === true ? 'Applies (' + m.cat + ')' : m.covered === false ? 'Does not apply – ' + String(m.why || '').replace(/:.*$/, '') : 'Check the category' }; });
        const ws3 = XLSX.utils.aoa_to_sheet([[G.brandLine()], ['MSME Suppliers - ' + (client.name || '') + ' - FY ' + (client.fy || '') + '  (pay Micro / Small suppliers in time: Income-tax Act 2025 s. 37(2)(g), old s. 43B(h))']]);
        XLSX.utils.sheet_add_json(ws3, mrows, { header: mh, origin: 'A3' });
        const r3 = XLSX.utils.decode_range(ws3['!ref']);
        for (let R = 3; R <= r3.e.r; R++) mh.forEach((h, C) => {
          const cell = ws3[XLSX.utils.encode_cell({ r: R, c: C })]; if (!cell) return;
          if (h === 'Invoice Total' && typeof cell.v === 'number') cell.z = cell.v < 0 ? '#,##0.00' : INR_FMT;
          if (/Date|Pay By/.test(h)) { const sv = serial(cell.v); if (sv !== null) { cell.t = 'n'; cell.v = sv; cell.z = 'dd-mm-yyyy'; } }
        });
        ws3['!cols'] = mh.map(h => ({ wch: { 'Supplier': 30, 'Supplier GSTIN': 17, 'Udyam No': 21, '45-day rule': 30, 'Pay By (15 days, no agreement)': 16, 'Pay By (45 days, with agreement)': 16 }[h] || 13 }));
        ws3['!autofilter'] = { ref: XLSX.utils.encode_range({ s: { r: 2, c: 0 }, e: { r: 2 + mrows.length, c: mh.length - 1 } }) };
        XLSX.utils.book_append_sheet(wb, ws3, 'MSME Suppliers');
      }
      // Phase 25: fixed asset purchases (for the asset register / depreciation)
      const fa = invoices.filter(i => i.kind === 'Purchase' && i.f && i.f.fixedAsset === 'Yes')
        .sort((a, b) => (a.f.invoiceDate || '9').localeCompare(b.f.invoiceDate || '9'));
      if (fa.length) {
        const fh = ['Date', 'Invoice No', 'Supplier', 'Supplier GSTIN', 'Description', 'Asset Ledger', 'Taxable Value', 'Not Taxable Value', 'GST', 'ITC Eligible', 'Cost of Asset', 'Invoice Total'];
        const frows = fa.map(i => {
          const f = i.f, sg = i.docType === 'Credit Note' ? -1 : 1, rs = i.rates || [];
          const nt = rs.filter(r => r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0);
          const tx = rs.filter(r => !r.nt).reduce((a, r) => a + (Number(r.taxable) || 0), 0) || (rs.length ? 0 : Number(f.taxable) || 0);
          const gst = (Number(f.cgst) || 0) + (Number(f.sgst) || 0) + (Number(f.igst) || 0) + (Number(f.cess) || 0);
          return { 'Date': f.invoiceDate || '', 'Invoice No': f.invoiceNo || '', 'Supplier': f.supplierName || '', 'Supplier GSTIN': f.supplierGstin || '',
            'Description': (i.items || []).map(x => x.description).filter(Boolean).join('; ').slice(0, 200), 'Asset Ledger': f.assetLedger || '',
            'Taxable Value': G.round2(sg * tx), 'Not Taxable Value': G.round2(sg * nt), 'GST': G.round2(sg * gst), 'ITC Eligible': i.itcEligible || '',
            'Cost of Asset': G.round2(sg * (tx + nt + (i.itcEligible === 'N' ? gst : 0))), 'Invoice Total': G.round2(sg * (Number(f.total) || 0)) };
        });
        const ws4 = XLSX.utils.aoa_to_sheet([[G.brandLine()], ['Fixed Asset Purchases - ' + (client.name || '') + ' - FY ' + (client.fy || '') + '  (Cost of Asset = value + GST where ITC is N)']]);
        XLSX.utils.sheet_add_json(ws4, frows, { header: fh, origin: 'A3' });
        const r4 = XLSX.utils.decode_range(ws4['!ref']);
        for (let R = 3; R <= r4.e.r; R++) fh.forEach((h, C) => {
          const cell = ws4[XLSX.utils.encode_cell({ r: R, c: C })]; if (!cell) return;
          if (['Taxable Value', 'Not Taxable Value', 'GST', 'Cost of Asset', 'Invoice Total'].includes(h) && typeof cell.v === 'number') cell.z = cell.v < 0 ? '#,##0.00' : INR_FMT;
          if (h === 'Date') { const sv = serial(cell.v); if (sv !== null) { cell.t = 'n'; cell.v = sv; cell.z = 'dd-mm-yyyy'; } }
        });
        ws4['!cols'] = fh.map(h => ({ wch: { 'Supplier': 30, 'Supplier GSTIN': 17, 'Description': 40, 'Asset Ledger': 22 }[h] || 14 }));
        XLSX.utils.book_append_sheet(wb, ws4, 'Fixed Assets');
      }
    }
    G.brandWorkbook(wb, regName + ' - ' + (client.name || ''));
    return { wb, count: new Set(rows.map(r => r['Sr No'])).size };
  }

  function safeName(s) { return String(s || '').replace(/[\\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 40); }
  function todayStamp() { const d = new Date(); return String(d.getDate()).padStart(2, '0') + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + d.getFullYear(); }

  function downloadRegister(invoices, kind, client) {
    const { wb, count } = buildRegisterWorkbook(invoices, kind, client);
    const fname = (kind === 'Sale' ? 'Sales Register' : kind === 'Notes' ? 'Debit - Credit Notes Register' : 'Purchase Register') + ' - ' + safeName(client.name) + ' - FY ' + client.fy + ' - ' + todayStamp() + '.xlsx';
    XLSX.writeFile(wb, fname, { compression: true });
    return count;
  }

  // ---------------- ledger mapping
  const MAP_HEADERS = ['Category', 'Key (GSTIN or Rate %)', 'Tally Ledger Name'];
  const MAP_CATEGORIES = ['Party', 'Sales', 'Purchase', 'Output CGST', 'Output SGST', 'Output IGST', 'Input CGST', 'Input SGST', 'Input IGST', 'Output Cess', 'Input Cess', 'Round Off', 'TCS', 'TDS', 'Fixed Asset'];

  function downloadMappingTemplate(rows, client) {
    const data = (rows && rows.length ? rows : [
      { category: 'Party', key: '29AABCU9603R1ZJ', ledger: 'ABC Customer Pvt Ltd' },
      { category: 'Sales', key: '18', ledger: 'Sales @ 18%' },
      { category: 'Output CGST', key: '9', ledger: 'Output CGST 9%' },
      { category: 'Round Off', key: '', ledger: 'Round Off' }
    ]).map(r => ({ [MAP_HEADERS[0]]: r.category, [MAP_HEADERS[1]]: r.key, [MAP_HEADERS[2]]: r.ledger }));
    const ws = XLSX.utils.json_to_sheet(data, { header: MAP_HEADERS });
    ws['!cols'] = [{ wch: 16 }, { wch: 22 }, { wch: 36 }];
    const help = XLSX.utils.aoa_to_sheet([
      ['How to fill the Ledger Mapping sheet'],
      [''],
      ['Category', 'What to put in Key', 'Example'],
      ['Party', 'The party\'s GSTIN', '27AAACR5055K1Z7  ->  Reliance Traders'],
      ['Sales / Purchase', 'GST rate, e.g. 18', '18  ->  Sales @ 18%'],
      ['Output CGST / Output SGST / Input CGST / Input SGST', 'Half of the GST rate, e.g. 9 for 18%', '9  ->  Output CGST 9%'],
      ['Output IGST / Input IGST', 'Full GST rate, e.g. 18', '18  ->  Input IGST 18%'],
      ['Output Cess / Input Cess / Round Off', 'Leave blank', '->  Round Off'],
      [''],
      ['Allowed categories: ' + MAP_CATEGORIES.join(', ')],
      ['Ledger names must match the ledger names in TallyPrime exactly (spelling and spaces).']
    ]);
    help['!cols'] = [{ wch: 48 }, { wch: 34 }, { wch: 40 }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Ledger Mapping');
    XLSX.utils.book_append_sheet(wb, help, 'Instructions');
    G.brandWorkbook(wb, 'Ledger Mapping');
    XLSX.writeFile(wb, 'Ledger Mapping - ' + safeName(client && client.name || 'Template') + '.xlsx');
  }

  /** Read mapping rows from an uploaded Excel file. Returns {rows, problems} */
  async function readMappingFile(file) {
    const wb = XLSX.read(await file.arrayBuffer(), { type: 'array' });
    const ws = wb.Sheets['Ledger Mapping'] || wb.Sheets[wb.SheetNames[0]];
    const raw = XLSX.utils.sheet_to_json(ws, { defval: '', raw: false });
    const rows = [], problems = [];
    raw.forEach((r, i) => {
      const keys = Object.keys(r);
      const pick = re => { const k = keys.find(k => re.test(k)); return k ? String(r[k]).trim() : ''; };
      let category = pick(/categ/i), key = pick(/key|gstin|rate/i), ledger = pick(/ledger/i);
      if (!category && !key && !ledger) return;
      const cat = MAP_CATEGORIES.find(c => c.toLowerCase() === category.toLowerCase());
      if (!cat) { problems.push('Row ' + (i + 2) + ': "' + category + '" is not a known category. Row skipped.'); return; }
      if (!ledger) { problems.push('Row ' + (i + 2) + ': the Tally ledger name is empty. Row skipped.'); return; }
      if (cat === 'Party') {
        key = key.toUpperCase().replace(/\s/g, '');
        const c = G.checkGstin(key);
        if (!c.ok) problems.push('Row ' + (i + 2) + ': GSTIN ' + key + ' looks wrong. ' + c.problems[0] + ' Row kept; please check it.');
      } else key = key.replace(/%/g, '').trim();
      rows.push({ category: cat, key, ledger });
    });
    return { rows, problems };
  }

  /** Standard tax ledger rows, using common Tally naming. */
  function standardLedgers() {
    const rows = [];
    for (const r of [5, 12, 18, 28, 40]) {
      rows.push({ category: 'Sales', key: String(r), ledger: 'Sales @ ' + r + '%' });
      rows.push({ category: 'Purchase', key: String(r), ledger: 'Purchase @ ' + r + '%' });
      rows.push({ category: 'Output CGST', key: String(r / 2), ledger: 'Output CGST ' + (r / 2) + '%' });
      rows.push({ category: 'Output SGST', key: String(r / 2), ledger: 'Output SGST ' + (r / 2) + '%' });
      rows.push({ category: 'Output IGST', key: String(r), ledger: 'Output IGST ' + r + '%' });
      rows.push({ category: 'Input CGST', key: String(r / 2), ledger: 'Input CGST ' + (r / 2) + '%' });
      rows.push({ category: 'Input SGST', key: String(r / 2), ledger: 'Input SGST ' + (r / 2) + '%' });
      rows.push({ category: 'Input IGST', key: String(r), ledger: 'Input IGST ' + r + '%' });
    }
    rows.push({ category: 'Output Cess', key: '', ledger: 'Output Cess' });
    rows.push({ category: 'Input Cess', key: '', ledger: 'Input Cess' });
    rows.push({ category: 'Round Off', key: '', ledger: 'Round Off' });
    return rows;
  }

  window.Excel = { registerRows, rateSummary, buildRegisterWorkbook, downloadRegister, downloadMappingTemplate, readMappingFile, standardLedgers, MAP_CATEGORIES, AMT_COLS };
})();
