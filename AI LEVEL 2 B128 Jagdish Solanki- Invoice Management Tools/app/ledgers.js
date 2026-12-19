/* Tally ledger masters (Requirement 8): requests to TallyPrime, reading Tally's XML,
   matching an invoice party to an existing ledger, and finding duplicate ledgers.
   Tally is reached only through the helper on this computer (127.0.0.1); nothing goes to the internet. */
(function () {
  'use strict';
  const G = window.GST;
  const xe = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  // ---------------- requests (Tally's XML-over-HTTP interface)
  function companiesXml() {
    return '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>IMCompanyList</ID></HEADER>' +
      '<BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>' +
      '<TDL><TDLMESSAGE><COLLECTION NAME="IMCompanyList" ISMODIFY="No"><TYPE>Company</TYPE><FETCH>NAME</FETCH></COLLECTION></TDLMESSAGE></TDL>' +
      '</DESC></BODY></ENVELOPE>';
  }
  /** The same "List of Accounts" export that Tally makes by hand (Method B), so one reader handles both. */
  function mastersXml(company, accountType) {
    return '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER><BODY><EXPORTDATA><REQUESTDESC>' +
      '<REPORTNAME>List of Accounts</REPORTNAME><STATICVARIABLES>' +
      (company ? '<SVCURRENTCOMPANY>' + xe(company) + '</SVCURRENTCOMPANY>' : '') +
      '<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><ACCOUNTTYPE>' + xe(accountType) + '</ACCOUNTTYPE>' +
      '</STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>';
  }

  /** Vouchers already in Tally between two dates (to warn before double posting). Read only. */
  function vouchersCheckXml(company, fromIso, toIso) {
    const d = iso => String(iso || '').replace(/-/g, '');
    return '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>IMVchCheck</ID></HEADER>' +
      '<BODY><DESC><STATICVARIABLES><SVCURRENTCOMPANY>' + xe(company) + '</SVCURRENTCOMPANY><SVFROMDATE>' + d(fromIso) + '</SVFROMDATE><SVTODATE>' + d(toIso) + '</SVTODATE>' +
      '<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>' +
      '<TDL><TDLMESSAGE><COLLECTION NAME="IMVchCheck" ISMODIFY="No"><TYPE>Voucher</TYPE><FETCH>DATE,VOUCHERNUMBER,REFERENCE,PARTYLEDGERNAME,VOUCHERTYPENAME</FETCH></COLLECTION></TDLMESSAGE></TDL>' +
      '</DESC></BODY></ENVELOPE>';
  }

  // ---------------- reading Tally's XML
  /** Tally sometimes sends control characters (e.g. &#4;) that are not allowed in XML. */
  function cleanXml(t) {
    return String(t || '').replace(/^﻿/, '')
      .replace(/&#(x[0-9a-f]+|\d+);/gi, (m, n) => { const c = n[0].toLowerCase() === 'x' ? parseInt(n.slice(1), 16) : +n; return c < 32 && c !== 9 && c !== 10 && c !== 13 ? '' : m; })
      .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  }
  function parseDoc(text) {
    const doc = new DOMParser().parseFromString(cleanXml(text), 'text/xml');
    const err = doc.getElementsByTagName('parsererror')[0];
    if (err) { console.warn(err.textContent); throw new Error('This is not a valid Tally XML file. In TallyPrime, export "List of Accounts" in XML (Data Interchange) format and upload that file.'); }
    return doc;
  }
  const kid = (el, tag) => { for (const c of el.children) if (c.tagName.toUpperCase() === tag) return c; return null; };
  const txt = (el, tag) => { const c = el && kid(el, tag); return c ? c.textContent.trim() : ''; };
  /** First matching tag anywhere inside el. */
  const deep = (el, tag) => { const c = el.getElementsByTagName(tag)[0]; return c ? c.textContent.trim() : ''; };
  function names(el) {
    const out = [];
    const a = el.getAttribute('NAME'); if (a) out.push(a.trim());
    for (const l of el.getElementsByTagName('NAME.LIST')) for (const n of l.getElementsByTagName('NAME')) { const v = n.textContent.trim(); if (v && !out.includes(v)) out.push(v); }
    const n0 = txt(el, 'NAME'); if (n0 && !out.includes(n0)) out.push(n0);
    return out;
  }
  const num = s => { const n = parseFloat(String(s || '').replace(/[^\d.\-]/g, '')); return isNaN(n) ? 0 : n; };
  /** Any tag whose name contains one of the words (Tally's MSME / Udyam field names differ between releases). */
  function tagLike(el, words) {
    for (const c of el.getElementsByTagName('*')) {
      const t = c.tagName.toUpperCase();
      if (words.some(w => t.includes(w)) && !c.children.length && c.textContent.trim()) return c.textContent.trim();
    }
    return '';
  }

  /** Read a Tally answer or exported file: {companies, ledgers, groups, vtypes, tallyError} */
  function parse(text) {
    const doc = parseDoc(text);
    const out = { companies: [], ledgers: [], groups: [], vtypes: [], vouchers: [], tallyError: '' };
    out.company = deep(doc.documentElement, 'SVCURRENTCOMPANY');
    const le = doc.getElementsByTagName('LINEERROR')[0];
    if (le) out.tallyError = le.textContent.trim();
    for (const c of doc.getElementsByTagName('COMPANY')) { const n = names(c)[0]; if (n && !out.companies.includes(n)) out.companies.push(n); }
    for (const l of doc.getElementsByTagName('LEDGER')) {
      const nm = names(l); if (!nm.length) continue;
      const gst = l.getElementsByTagName('LEDGSTREGDETAILS.LIST')[0], mail = l.getElementsByTagName('LEDMAILINGDETAILS.LIST')[0];
      const addr = [...(mail || l).getElementsByTagName('ADDRESS')].map(a => a.textContent.trim()).filter(Boolean).join(', ');
      const gstin = (txt(l, 'PARTYGSTIN') || (gst ? deep(gst, 'GSTIN') : '') || '').toUpperCase().replace(/\s+/g, '');
      out.ledgers.push({
        name: nm[0], alias: nm.slice(1), parent: txt(l, 'PARENT'),
        gstin, regType: txt(l, 'GSTREGISTRATIONTYPE') || (gst ? deep(gst, 'GSTREGISTRATIONTYPE') : ''),
        state: txt(l, 'LEDSTATENAME') || txt(l, 'STATENAME') || (mail ? deep(mail, 'STATE') : '') || (gst ? deep(gst, 'STATE') : ''),
        address: addr, pincode: txt(l, 'PINCODE') || (mail ? deep(mail, 'PINCODE') : ''),
        pan: (txt(l, 'INCOMETAXNUMBER') || '').toUpperCase(), opening: num(txt(l, 'OPENINGBALANCE')),
        udyam: (tagLike(l, ['UDYAM']) || '').toUpperCase(), msmeType: tagLike(l, ['MSMEENTERPRISE', 'ENTERPRISETYPE', 'MSMETYPE'])
      });
    }
    for (const g of doc.getElementsByTagName('GROUP')) { const n = names(g)[0]; if (n) out.groups.push({ name: n, parent: txt(g, 'PARENT') }); }
    for (const v of doc.getElementsByTagName('VOUCHER')) {
      const dt = txt(v, 'DATE');
      out.vouchers.push({ date: /^\d{8}$/.test(dt) ? dt.slice(0, 4) + '-' + dt.slice(4, 6) + '-' + dt.slice(6, 8) : dt, number: txt(v, 'VOUCHERNUMBER'), reference: txt(v, 'REFERENCE'), party: txt(v, 'PARTYLEDGERNAME'), type: txt(v, 'VOUCHERTYPENAME') });
    }
    for (const v of doc.getElementsByTagName('VOUCHERTYPE')) { const n = names(v)[0]; if (n) out.vtypes.push({ name: n, parent: txt(v, 'PARENT') }); }
    return out;
  }

  // ---------------- groups: is a ledger a debtor / creditor / tax / sales ...?
  /** The top group (Sundry Debtors, Duties & Taxes ...) of a group name, using the imported group tree. */
  function rootGroup(group, groups) {
    const by = {}; for (const g of groups || []) by[g.name.toUpperCase()] = g.parent;
    let g = group || '', n = 0;
    const BASE = /^(SUNDRY DEBTORS|SUNDRY CREDITORS|DUTIES & TAXES|SALES ACCOUNTS|PURCHASE ACCOUNTS|BRANCH \/ DIVISIONS|CASH-IN-HAND|BANK ACCOUNTS|DIRECT EXPENSES|INDIRECT EXPENSES|DIRECT INCOMES|INDIRECT INCOMES)$/i;
    while (g && !BASE.test(g) && by[g.toUpperCase()] && n++ < 20) { const p = by[g.toUpperCase()]; if (!p || /^primary$/i.test(p)) break; g = p; }
    return g;
  }

  // ---------------- matching an invoice party to a Tally ledger
  const normName = s => window.Classify ? window.Classify.normName(s) : String(s || '').toUpperCase();
  const sameName = (a, b) => window.Classify ? window.Classify.sameName(a, b) : normName(a) === normName(b);
  /**
   * party: {gstin, name}; store: {ledgers, groups}; wantGroup: 'Sundry Debtors' | 'Sundry Creditors' (preferred, not required)
   * Returns {how: 'gstin'|'name'|'choose'|'new', ledger, candidates[]}
   */
  function matchParty(party, store, wantGroup) {
    const L = (store && store.ledgers) || [];
    if (!L.length) return { how: 'none', candidates: [] };
    const g = String(party.gstin || '').toUpperCase();
    if (g) {
      const hits = L.filter(l => l.gstin === g);
      if (hits.length === 1) return { how: 'gstin', ledger: hits[0], candidates: hits };
      if (hits.length > 1) {
        const pref = hits.filter(l => rootGroup(l.parent, store.groups) === wantGroup);
        return pref.length === 1 ? { how: 'gstin', ledger: pref[0], candidates: hits } : { how: 'choose', candidates: hits, why: 'the same GSTIN is on ' + hits.length + ' ledgers' };
      }
    }
    if (party.name) {
      const exact = L.filter(l => [l.name].concat(l.alias || []).some(n => normName(n) === normName(party.name)));
      const fuzzy = L.filter(l => !exact.includes(l) && [l.name].concat(l.alias || []).some(n => sameName(n, party.name)));
      // a ledger with ANOTHER valid GSTIN is not the same party
      const ok = l => !(g && l.gstin && l.gstin !== g);
      const cands = exact.concat(fuzzy).filter(ok).slice(0, 8);
      if (cands.length) return { how: 'choose', candidates: cands, why: g ? 'no ledger has GSTIN ' + g + ', but ' + (cands.length === 1 ? 'a ledger has a similar name' : cands.length + ' ledgers have similar names') : (cands.length === 1 ? 'a ledger has a similar name' : cands.length + ' ledgers have similar names') };
    }
    return { how: 'new', candidates: [] };
  }

  // ---------------- duplicate report
  function duplicates(store) {
    const L = (store && store.ledgers) || [];
    const out = [];
    const byG = {};
    for (const l of L) if (l.gstin) (byG[l.gstin] = byG[l.gstin] || []).push(l);
    for (const [g, ls] of Object.entries(byG)) if (ls.length > 1) out.push({ why: 'Same GSTIN ' + g, ledgers: ls });
    // similar names: compare only within small buckets (first letters of the main name) to stay fast
    const core = n => normName(n).replace(/\b(PVT|LTD|LLP|CO|AND|THE|M S)\b/g, ' ').replace(/\s+/g, ' ').trim();
    const buckets = {};
    for (const l of L) { const c = core(l.name); if (c.length >= 3) (buckets[c.slice(0, 3)] = buckets[c.slice(0, 3)] || []).push(l); }
    const pairKey = (a, b) => [a.name, b.name].sort().join('|');
    const seen = new Set();
    for (const d of out) for (const a of d.ledgers) for (const b of d.ledgers) if (a !== b) seen.add(pairKey(a, b));
    const TAXY = /\b(CGST|SGST|IGST|UTGST|CESS|TDS|TCS|GST|VAT|ROUND)\b/i;
    const digits = n => (String(n).match(/\d+/g) || []).join(',');
    for (const ls of Object.values(buckets)) {
      for (let i = 0; i < ls.length; i++) for (let j = i + 1; j < ls.length; j++) {
        const a = ls[i], b = ls[j];
        if (a.gstin && b.gstin && a.gstin !== b.gstin) continue;      // different GSTINs: different parties
        if (seen.has(pairKey(a, b)) || TAXY.test(a.name) || TAXY.test(b.name) || digits(a.name) !== digits(b.name)) continue;
        if (core(a.name) === core(b.name) || sameName(a.name, b.name)) { out.push({ why: 'Very similar names', ledgers: [a, b] }); seen.add(pairKey(a, b)); }
      }
    }
    return out;
  }

  window.Ledgers = { companiesXml, mastersXml, vouchersCheckXml, parse, matchParty, duplicates, rootGroup, cleanXml };
})();
