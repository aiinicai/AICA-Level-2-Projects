/* GST checks. Every check adds a problem with a code, a level and one plain-English sentence.
   Checks never stop processing.
   Status comes from the Match % (fields 60% + checks 40%):
   OK = 100% with no open warning; Needs Review = 80-99% (or 100% with a warning);
   Error = below 80%, or a serious error (wrong tax type GST-03, duplicate GST-09, total does not add up GST-07). */
(function () {
  'use strict';
  const G = window.GST;

  // Error code list: shown in the help page and next to each problem.
  const CODES = {
    'GST-01': { level: 'error', title: 'GSTIN is not valid', fix: 'Compare the GSTIN with the invoice. If the invoice itself is wrong, ask the party for a corrected invoice. You can check a GSTIN on the GST portal (Search Taxpayer).' },
    'GST-02': { level: 'warning', title: 'Place of supply missing or unclear', fix: 'Choose the place of supply from the invoice. If it is not printed, use the state where the goods are delivered or the recipient\'s state.' },
    'GST-03': { level: 'error', title: 'Wrong type of tax (IGST vs CGST + SGST)', fix: 'Inter-state supplies attract IGST; supplies within the same state attract CGST + SGST. If the supplier charged the wrong tax, ask for a corrected invoice; tax paid under the wrong head cannot simply be used.' },
    'GST-04': { level: 'warning', title: 'GST rate is not a valid rate on the invoice date', fix: 'Check the rate. From 22-09-2025 most goods moved to 5%, 18% or 40%. Correct the rate if it was misread, or ask the supplier about it.' },
    'GST-05': { level: 'error', title: 'Tax amount does not match taxable value × rate', fix: 'Check the taxable value, rate and tax amount against the invoice. A difference of up to ₹1 is allowed.' },
    'GST-06': { level: 'error', title: 'CGST and SGST are not equal', fix: 'CGST and SGST (or UTGST) are always equal, because both rates are half of the GST rate. Check both amounts against the invoice. Typing one on the review screen fills the other.' },
    'GST-07': { level: 'error', title: 'Invoice total does not add up', fix: 'Taxable value + all taxes + cess + round-off should equal the invoice total (₹1 difference allowed). Check each amount.' },
    'GST-08': { level: 'warning', title: 'Round-off is ₹1 or more', fix: 'Round-off is normally less than ₹1. Check the round-off and total.' },
    'GST-09': { level: 'error', title: 'Duplicate invoice', fix: 'The same supplier GSTIN and invoice number appear twice in this financial year. Remove the extra copy.' },
    'GST-10': { level: 'warning', title: 'Possible duplicate', fix: 'Another invoice from this party has the same date and amount. Check that they are really two different invoices.' },
    'GST-11': { level: 'info', title: 'HSN/SAC code missing or short (optional – note only)', fix: 'HSN digits required on invoices (Notification No. 78/2020–Central Tax): 4 digits up to ₹5 crore aggregate turnover, 6 digits above ₹5 crore.' },
    'GST-12': { level: 'warning', title: 'Invoice date is outside the financial year', fix: 'Check the date. If the invoice belongs to another year, upload it under that year\'s client profile.' },
    'GST-13': { level: 'error', title: 'Invoice date is in the future', fix: 'The date is after today. It was probably misread. Correct the date.' },
    'GST-14': { level: 'warning', title: 'Possible blocked credit under Section 17(5)', fix: 'Section 17(5) of the CGST Act blocks credit on items like motor vehicles for people, food and catering, beauty and health services, club membership, life and health insurance, employee holiday travel, building construction, CSR and gifts. Open the invoice and click "Check Section 17(5)": choose "Blocked – no ITC" (GST is added to the cost in Tally) or "Not blocked – claim ITC".' },
    'GST-15': { level: 'warning', title: 'Tax charged on a reverse charge invoice', fix: 'Under reverse charge the recipient pays the tax, so the supplier should not charge GST. Check the invoice.' },
    'GST-16': { level: 'info', title: 'Reverse charge applies', fix: 'Pay the tax under reverse charge and make the RCM entry in Tally.' },
    'GST-17': { level: 'error', title: 'A required detail is missing', fix: 'Fill in the missing detail from the invoice.' },
    'GST-18': { level: 'warning', title: 'Value was hard to read', fix: 'Compare this value with the invoice image and correct it if needed. Once you save it, it counts as checked.' },
    'GST-19': { level: 'warning', title: 'Not marked as Sale or Purchase', fix: 'Choose Sale or Purchase. Invoices that are neither are left out of the registers.' },
    'GST-20': { level: 'warning', title: 'Invoice number format (Rule 46)', fix: 'A tax invoice number can have up to 16 characters: letters, digits, hyphen (-) and slash (/) only.' },
    'GST-21': { level: 'warning', title: 'No IRN on a B2B sale', fix: 'E-invoicing is mandatory when turnover (AATO) is above ₹5 crore. Generate an e-invoice (IRN) for this sale.' },
    'GST-22': { level: 'warning', title: 'No supplier GSTIN on a purchase', fix: 'ITC cannot be claimed without the supplier\'s GSTIN. If the supplier is unregistered, set "ITC Eligible" to N.' },
    'GST-39': { level: 'error', title: 'Invoice does not belong to this client', fix: 'Neither the supplier nor the buyer on this invoice is this client (GSTIN and PAN checked). It may have been uploaded under the wrong client by mistake. Delete it here and upload it under the right client. If a GSTIN was misread, correct it.' },
    'GST-40': { level: 'warning', title: 'PAN on the invoice does not match the GSTIN', fix: 'Characters 3 to 12 of a GSTIN are the PAN. The PAN printed on the invoice is different from the PAN inside the supplier and buyer GSTINs. Check both against the invoice.' },
    'MSME-01': { level: 'warning', title: 'MSME number is not a Udyam number', fix: 'Since the Udyam system, an MSME registration number looks like UDYAM-MH-26-0012345. Old Udyog Aadhaar (UAM) and EM-II numbers are no longer valid. Check the number on the invoice and correct it, or ask the supplier for the Udyam certificate.' },
    'MSME-02': { level: 'info', title: 'Purchase from an MSME supplier: pay within 45 days', fix: 'For a Micro or Small supplier (not a trader), pay within 15 days, or within 45 days if a written agreement allows it. An amount unpaid after that is allowed as expense only in the year it is paid (Income-tax Act 2025 s. 37(2)(g), old 1961 Act s. 43B(h)). Companies also report MSME dues over 45 days in Form MSME-1.' },
    'MSME-03': { level: 'info', title: 'MSME supplier: category not known', fix: 'The supplier has a Udyam number but its category (Micro, Small or Medium) and activity are not printed. Check the Udyam certificate and choose them on the review screen: the 45-day payment rule applies only to Micro and Small enterprises that are not traders.' },
    'GST-41': { level: 'warning', title: 'Unregistered supplier has charged GST', fix: 'An unregistered person cannot collect GST. Check the bill: if the supplier is registered, choose "Yes – registered" and type the GSTIN; if not, ask the supplier for a corrected bill. No ITC is claimed.' },
    'GST-38': { level: 'info', title: 'Purchase from an unregistered party', fix: 'The supplier has no GSTIN and charged no GST, so there is no input tax credit. The purchase is shown in the "Purchase from Unregistered party" column of the Purchase Register. Reverse charge on such purchases applies only in the cases notified under Section 9(4). If the supplier is in fact registered, type their GSTIN.' },
    'GST-23': { level: 'info', title: 'Credit / debit note', fix: 'This is a credit or debit note. It adjusts an earlier invoice and is shown separately in Tally.' },
    'GST-24': { level: 'warning', title: 'Client GSTIN not on the invoice', fix: 'Check that this invoice belongs to this client.' },
    'GST-25': { level: 'warning', title: 'Buyer GSTIN not found (possibly B2C)', fix: 'Check the invoice. If the buyer is registered, type their GSTIN in Recipient GSTIN. If the buyer is unregistered, this is a B2C sale and no change is needed.' },
    'GST-26': { level: 'warning', title: 'New item or service for this client', fix: 'This HSN/SAC is not in the client\'s list (Client Setup). If the client really sells it, click "Add to the client\'s list"; otherwise correct the HSN/SAC.' },
    'GST-27': { level: 'error', title: 'GST charged by a composition taxpayer', fix: 'A composition taxpayer issues a Bill of Supply and cannot charge GST on its sales (Section 10(4) and Section 31(3)(c) of the CGST Act). Check the invoice, or the client\'s registration type.' },
    'GST-28': { level: 'info', title: 'No ITC for a composition taxpayer', fix: 'A composition taxpayer cannot take input tax credit (Section 10(4) of the CGST Act), so ITC Eligible is suggested as N.' },
    'GST-29': { level: 'warning', title: 'Unusual for the client\'s business', fix: 'The HSN/SAC on this sale does not fit the client\'s nature of business (for example goods HSN on a service provider\'s sale). Please check. This is only a flag; nothing is blocked.' },
    'GST-31': { level: 'warning', title: 'Handwritten invoice – a person must check every field', fix: 'Open the invoice, compare every field with the original, confirm or correct each one, then click "I have verified this invoice". Until then it cannot be exported to Tally.' },
    'GST-32': { level: 'error', title: 'Doubtful values read by OCR', fix: 'These values were read from a scan or photo with low confidence (below 80%). Compare each one with the original and correct it, or click its % to confirm it.' },
    'GST-33': { level: 'warning', title: 'Branch / stock transfer', fix: 'Both GSTINs have the same PAN, so these are distinct persons under Section 25(4) of the CGST Act (branch or stock transfer). Check that GST is charged correctly and that it is recorded the way you want in Tally.' },
    'GST-34': { level: 'warning', title: 'Sale / Purchase not certain', fix: 'The client was matched by name only, by a GSTIN that looks misread, or from an earlier correction. Check the invoice and choose Sale or Purchase (one click in the review screen).' },
    'GST-35': { level: 'info', title: 'RCM self invoice', fix: 'A self invoice is issued by the recipient under reverse charge (Section 31(3)(f) of the CGST Act). It is treated as a PURCHASE; pay the tax under RCM.' },
    'GST-36': { level: 'warning', title: 'Original invoice reference missing', fix: 'Rule 53 of the CGST Rules: a credit / debit note must show the number and date of the original invoice. Type them in the review screen if they are printed; otherwise ask the issuer.' },
    'GST-37': { level: 'warning', title: 'Credit note after the Section 34(2) time limit', fix: 'A credit note must be declared by 30 November following the end of the financial year of the original supply (Section 34(2), as amended by the Finance Act, 2022). Check the dates. This is a warning, not a block.' },
    'GST-30': { level: 'warning', title: 'Amount in words does not match the total', fix: 'The total written in words on the invoice is different from the total in figures. One of them was misread or is wrong on the invoice. Compare both with the original and correct the total.' }
  };

  const DEFAULT_RULES = {
    blockedKeywords: ['motor vehicle', 'motor car', 'car', 'vehicle', 'two wheeler', 'food', 'catering', 'caterer', 'restaurant', 'meal', 'meals', 'lunch', 'dinner', 'breakfast', 'canteen', 'beverage', 'outdoor catering', 'club', 'membership', 'beauty', 'salon', 'spa', 'cosmetic', 'plastic surgery', 'health', 'medical', 'fitness', 'gym', 'life insurance', 'health insurance', 'travel', 'tour', 'holiday', 'leave travel', 'construction', 'civil work', 'works contract', 'gift', 'gifts'],
    ratesOld: G.RATES_OLD.slice(),
    ratesNew: G.RATES_NEW.slice()
  };

  function today() { const d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  const normNo = s => String(s || '').toUpperCase().replace(/\s+/g, '');
  const STATE = c => G.STATES[c] || ('state code ' + c);
  const add = (list, code, field, msg) => list.push({ code, level: CODES[code].level, field, msg });

  function blockedHits(inv, kw) {
    let text = (inv.items || []).map(i => i.description).join(' \n ');
    text += ' \n ' + (inv.f.supplierName || '');
    if (!(inv.items || []).length) text += ' \n ' + (inv.rawText || '');
    const t = text.toLowerCase();
    const hits = [];
    for (const k of kw) {
      const w = String(k).trim().toLowerCase();
      if (!w) continue;
      const re = new RegExp('\\b' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b');
      if (re.test(t)) hits.push(w);
    }
    return hits;
  }

  /**
   * Phase 17: Section 17(5) of the CGST Act, clause by clause. Each rule has the words and the HSN/SAC
   * codes (start of the code) that suggest it, and when ITC is still allowed. The tool only ASKS: you decide.
   */
  const BLOCK_RULES = [
    { id: 'a', clause: '17(5)(a)', title: 'Motor vehicle for carrying people (13 seats or fewer, including the driver)',
      words: ['motor car', 'car', 'cars', 'sedan', 'suv', 'hatchback', 'jeep', 'scooter', 'scooty', 'motorcycle', 'motor cycle', 'motorbike', 'two wheeler', 'two-wheeler', 'motor vehicle'], hsn: ['8703', '8711'],
      allowed: 'ITC is allowed if the client sells such vehicles, carries passengers for hire with them, or runs a driving school. Vehicles with more than 13 seats and goods vehicles are not blocked.' },
    { id: 'aa', clause: '17(5)(aa)', title: 'Vessel or aircraft',
      words: ['yacht', 'boat', 'aircraft', 'helicopter'], hsn: ['8802', '8901', '8903'],
      allowed: 'ITC is allowed if the client sells them, carries passengers or goods with them, or uses them for training.' },
    { id: 'ab', clause: '17(5)(ab)', title: 'Insurance, servicing, repair or maintenance of such a vehicle, vessel or aircraft',
      words: ['car insurance', 'motor insurance', 'vehicle insurance', 'car service', 'car servicing', 'vehicle service', 'vehicle servicing', 'car repair', 'vehicle repair', 'car wash', 'car maintenance', 'vehicle maintenance'], hsn: ['997134', '998714'],
      allowed: 'ITC is allowed if the vehicle itself is used for an allowed purpose (clause (a) or (aa)), or the client makes such vehicles or insures them.' },
    { id: 'b1food', clause: '17(5)(b)(i)', title: 'Food and beverages, outdoor catering',
      words: ['food', 'catering', 'caterer', 'caterers', 'outdoor catering', 'canteen', 'restaurant', 'meal', 'meals', 'lunch', 'dinner', 'breakfast', 'snacks', 'refreshment', 'refreshments', 'beverage', 'beverages', 'tiffin'], hsn: ['99633'],
      allowed: 'ITC is allowed if the client itself supplies food or catering, or must provide it to employees under a law.' },
    { id: 'b1beauty', clause: '17(5)(b)(i)', title: 'Beauty treatment, health services, cosmetic and plastic surgery',
      words: ['beauty', 'salon', 'parlour', 'parlor', 'spa', 'cosmetic surgery', 'plastic surgery', 'medical treatment', 'hospital', 'health check', 'health checkup', 'health check-up', 'clinic'], hsn: ['9993', '999721', '999722'],
      allowed: 'ITC is allowed if the client itself supplies the same kind of service, or must provide it to employees under a law.' },
    { id: 'b1rent', clause: '17(5)(b)(i)', title: 'Renting or hiring of motor vehicles, vessels or aircraft',
      words: ['cab hire', 'car hire', 'car rental', 'cab rental', 'cab service', 'cab services', 'taxi', 'vehicle hire', 'vehicle hiring', 'car lease', 'vehicle lease'], hsn: ['996601', '997311'],
      allowed: 'ITC is allowed if the vehicle itself would qualify under clause (a), the client provides the same service, or a law requires it for employees.' },
    { id: 'b1ins', clause: '17(5)(b)(i)', title: 'Life insurance and health insurance',
      words: ['life insurance', 'health insurance', 'mediclaim', 'group health', 'group mediclaim', 'term insurance', 'group term'], hsn: ['997132', '997133'],
      allowed: 'ITC is allowed if a law requires the client to provide this cover to its employees, or the client itself provides insurance.' },
    { id: 'b2', clause: '17(5)(b)(ii)', title: 'Membership of a club, health or fitness centre',
      words: ['club', 'club membership', 'membership fee', 'gym', 'fitness centre', 'fitness center', 'health club'], hsn: [],
      allowed: 'Generally not allowed, unless a law requires it for employees.' },
    { id: 'b3', clause: '17(5)(b)(iii)', title: 'Travel benefits to employees on vacation (leave or home travel concession)',
      words: ['leave travel', 'ltc', 'home travel', 'holiday package', 'tour package', 'vacation', 'holiday', 'tour operator', 'sightseeing', 'honeymoon package'], hsn: [],
      allowed: 'Generally not allowed, unless a law requires it for employees. Ordinary business travel is NOT blocked.' },
    { id: 'c', clause: '17(5)(c)', title: 'Works contract for building an immovable property (not plant and machinery)',
      words: ['works contract', 'construction of building', 'building construction', 'civil work', 'civil works', 'construction work'], hsn: ['9954'],
      allowed: 'ITC is allowed for plant and machinery, or if the client itself supplies works contract services. Repairs charged to profit and loss (not capitalised) are not blocked.' },
    { id: 'd', clause: '17(5)(d)', title: 'Goods or services for building an immovable property on own account',
      words: ['cement', 'tmt bar', 'tmt bars', 'bricks', 'sand', 'aggregate', 'ready mix concrete', 'rmc', 'construction material', 'building material'], hsn: ['2523', '6810', '6901', '7214'],
      allowed: 'Blocked only when used to build a building or civil structure that is capitalised. ITC is allowed for plant and machinery, for repairs charged to profit and loss, and if the client sells these goods.' },
    { id: 'fa', clause: '17(5)(fa)', title: 'Goods or services for Corporate Social Responsibility (CSR)',
      words: ['csr', 'corporate social responsibility'], hsn: [],
      allowed: 'Not allowed for CSR spending under Section 135 of the Companies Act.' },
    { id: 'h', clause: '17(5)(h)', title: 'Gifts and free samples',
      words: ['gift', 'gifts', 'diwali gift', 'festival gift', 'free sample', 'free samples', 'giveaway', 'gift hamper', 'gift voucher', 'dry fruit box', 'sweet box'], hsn: [],
      allowed: 'Goods given away as gifts or free samples: ITC is not allowed (or must be reversed). Goods bought for sale are not blocked.' }
  ];
  const wordRe = w => new RegExp('\\b' + String(w).trim().toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b');
  /**
   * Which 17(5) clauses may apply to this purchase. Returns [{rule, why:[...], items:[...], strong}].
   * strong = found by HSN/SAC code or by a word in a line item (not only somewhere on the page).
   */
  function blockCheck(inv, rules) {
    const items = (inv.items || []).filter(i => i && (i.description || i.hsn));
    const userKw = ((rules && rules.blockedKeywords) || []).map(k => String(k).trim().toLowerCase()).filter(Boolean);
    const out = [];
    const hit = (rule, why, item, strong) => {
      let o = out.find(x => x.rule === rule);
      if (!o) { o = { rule, why: [], items: [], strong: false }; out.push(o); }
      if (!o.why.includes(why)) o.why.push(why);
      if (item && !o.items.includes(item)) o.items.push(item);
      o.strong = o.strong || strong;
    };
    const look = (text, item, strong) => {
      const t = String(text || '').toLowerCase();
      if (!t) return;
      for (const r of BLOCK_RULES) for (const w of r.words) if (wordRe(w).test(t)) hit(r, '"' + w + '"', item, strong);
    };
    for (const it of items) {
      const h = String(it.hsn || '').replace(/\D/g, '');
      const label = (it.description || '(no description)') + (h ? ' (HSN/SAC ' + h + ')' : '');
      if (h) for (const r of BLOCK_RULES) if (r.hsn.some(p => h.startsWith(p))) hit(r, 'HSN/SAC ' + h, label, true);
      look(it.description, label, true);
    }
    const hsnList = (inv.f && inv.f.hsnList) || [];
    for (const h0 of hsnList) { const h = String(h0).replace(/\D/g, ''); for (const r of BLOCK_RULES) if (h && r.hsn.some(p => h.startsWith(p))) hit(r, 'HSN/SAC ' + h, '', true); }
    if (!items.length) look(inv.rawText, '', false);
    // the client's own extra words (Settings): shown as a general 17(5) point
    // the tool's own starting list is covered by the clause rules above; only words YOU added count here
    const known = new Set(BLOCK_RULES.flatMap(r => r.words).concat(DEFAULT_RULES.blockedKeywords));
    const extra = userKw.filter(k => !known.has(k));
    if (extra.length) {
      const text = (items.length ? items.map(i => i.description).join(' \n ') : (inv.rawText || '')).toLowerCase();
      const found = extra.filter(k => wordRe(k).test(text));
      if (found.length) out.push({ rule: { id: 'user', clause: '17(5)', title: 'A word from your own list (Settings)', allowed: 'Decide from the nature of the purchase.' }, why: found.map(w => '"' + w + '"'), items: [], strong: !!items.length });
    }
    return out;
  }

  /** Check one invoice. others = the client's other invoices (for duplicates). */
  /**
   * Phase 19: is this an invoice of ANOTHER company? (neither supplier nor buyer is the client)
   * Same PAN (another branch of the client) does not count. Returns {field, msg} or null.
   */
  function notMine(inv, client) {
    if (!client || !client.gstin || !inv || inv.np) return null;
    const f = inv.f || {}, cg = String(client.gstin).toUpperCase(), cp = G.panOfGstin(cg);
    const ok = g => !!g && G.checkGstin(g).ok;
    const other = g => ok(g) && g.toUpperCase() !== cg && G.panOfGstin(g) !== cp;
    const sg = String(f.supplierGstin || '').toUpperCase(), rg = String(f.recipientGstin || '').toUpperCase();
    const nm = (n, g) => (n ? n + ' (' + g + ')' : g);
    const tail = ' This invoice does not belong to ' + client.name + ' (' + cg + '). Was it uploaded under the wrong client?';
    if (other(sg) && other(rg)) return { field: 'recipientGstin', msg: 'Supplier is ' + nm(f.supplierName, sg) + ' and buyer is ' + nm(f.recipientName, rg) + ': neither is the client.' + tail };
    if (inv.kind === 'Purchase' && other(rg)) return { field: 'recipientGstin', msg: 'Marked as Purchase, but the buyer on the invoice is ' + nm(f.recipientName, rg) + '.' + tail };
    if (inv.kind === 'Sale' && other(sg)) return { field: 'supplierGstin', msg: 'Marked as Sale, but the seller on the invoice is ' + nm(f.supplierName, sg) + '.' + tail };
    if (inv.kind === 'Unclassified' && /^NOT RELATED TO THIS CLIENT/.test(inv.kindWhy || '')) return { field: 'kind', msg: inv.kindWhy };
    return null;
  }

  function check(inv, client, others, rules) {
    rules = rules || DEFAULT_RULES;
    const p = [];
    const f = inv.f || {};
    const conf = inv.conf || {};
    const touched = new Set(inv.userFields || []);
    const kind = inv.kind;

    // ---- classification
    if (kind === 'Unclassified' && !notMine(inv, client)) add(p, 'GST-19', 'kind', inv.kindWhy ? inv.kindWhy : 'The tool could not tell whether this is a sale or a purchase for ' + (client ? client.name : 'this client') + '. Please choose one.');
    if (inv.kindSub === 'Branch') add(p, 'GST-33', 'kind', inv.kindWhy);
    if (inv.kindSub === 'RCM') add(p, 'GST-35', 'kind', inv.kindWhy);
    if (kind !== 'Unclassified' && inv.kindSource !== 'user' && (inv.kindConf === 'Low' || inv.kindConf === 'Medium')) add(p, 'GST-34', 'kind', 'Sale / Purchase needs your confirmation: ' + inv.kindWhy);
    // Phase 19: an invoice of another company (wrong client chosen, wrong folder) must stand out
    const nb = notMine(inv, client);
    if (nb) add(p, 'GST-39', nb.field, nb.msg);
    // Phase 19: the PAN printed on the invoice should be the PAN inside one of the GSTINs
    { const pans = [...String(inv.rawText || '').matchAll(/\bPAN\s*(?:no\.?|number|card)?\s*[:\-.]?\s*([A-Z]{5}[0-9]{4}[A-Z])\b/gi)].map(m => m[1].toUpperCase());
      const inG = [G.panOfGstin(f.supplierGstin), G.panOfGstin(f.recipientGstin)].filter(Boolean);
      const odd = [...new Set(pans)].filter(x => inG.length && !inG.includes(x) && !(client && G.panOfGstin(client.gstin) === x));
      if (odd.length) add(p, 'GST-40', 'supplierGstin', 'PAN ' + odd.join(', ') + ' is printed on the invoice, but the GSTIN' + (inG.length > 1 ? 's contain ' : ' contains ') + inG.join(' and ') + '.'); }
    if (!nb && client && client.gstin && kind !== 'Unclassified' && f.supplierGstin !== client.gstin && f.recipientGstin !== client.gstin)
      add(p, 'GST-24', kind === 'Sale' ? 'supplierGstin' : 'recipientGstin', 'The client\'s GSTIN (' + client.gstin + ') is not on this invoice as ' + (kind === 'Sale' ? 'supplier' : 'recipient') + '.');

    // ---- required fields
    if (!f.invoiceNo) add(p, 'GST-17', 'invoiceNo', 'The invoice number is missing.');
    if (!f.invoiceDate) add(p, 'GST-17', 'invoiceDate', 'The invoice date is missing or not a valid date (use DD-MM-YYYY).');
    if (f.total === null || f.total === undefined || f.total === '') add(p, 'GST-17', 'total', 'The invoice total is missing.');

    // ---- GSTINs
    for (const [k, label] of [['supplierGstin', 'Supplier'], ['recipientGstin', 'Recipient']]) {
      if (!f[k]) continue;
      const c = G.checkGstin(f[k]);
      if (!c.ok) add(p, 'GST-01', k, label + ' GSTIN ' + f[k] + ' is not valid. ' + c.problems[0]);
    }
    if (kind === 'Sale' && !f.recipientGstin && f.supplyType !== 'Export') add(p, 'GST-25', 'recipientGstin', 'Recipient GSTIN: Not found – possibly unregistered (B2C).');
    if (kind === 'Purchase' && f.supplierReg === 'URD' && (Number(f.cgst) || 0) + (Number(f.sgst) || 0) + (Number(f.igst) || 0) > 0)
      add(p, 'GST-41', 'supplierReg', 'You marked the supplier as unregistered, but GST is charged on this bill. An unregistered person cannot charge GST – check the bill. No ITC is claimed.');
    else if (kind === 'Purchase' && f.supplierReg === 'URD') add(p, 'GST-38', 'supplierReg', 'Purchase from an unregistered supplier (marked by you). No GST, no input tax credit.');
    else if (kind === 'Purchase' && !f.supplierGstin) {
      // Phase 16: no GSTIN and no GST charged = a normal purchase from an unregistered party (not a reading problem)
      const gstCharged = (Number(f.cgst) || 0) + (Number(f.sgst) || 0) + (Number(f.igst) || 0) + (Number(f.cess) || 0) > 0;
      if (f.supplierReg === 'REG') add(p, 'GST-22', 'supplierGstin', 'You marked the supplier as registered. Type the supplier GSTIN from the bill; without it input tax credit cannot be claimed.');
      else if (gstCharged) add(p, 'GST-22', 'supplierGstin', 'GST is charged on this purchase but no supplier GSTIN was found. Type the supplier GSTIN from the invoice; without it input tax credit cannot be claimed.');
      else add(p, 'GST-38', 'supplierGstin', 'Purchase from an unregistered party: no supplier GSTIN and no GST charged. No input tax credit.');
    }

    // ---- Phase 22: MSME (Udyam) of the supplier
    if (kind === 'Purchase' && f.msmeUdyam) {
      if (!G.udyamOk(f.msmeUdyam)) add(p, 'MSME-01', 'msmeUdyam', 'MSME number "' + f.msmeUdyam + '" is not in the Udyam format (UDYAM-XX-00-0000000).');
      const m = G.msmeDue(inv);
      if (m && m.covered === true && m.d45) add(p, 'MSME-02', 'msmeUdyam', 'Supplier is a ' + m.cat + ' enterprise (' + f.msmeUdyam + '). Pay by ' + G.showDate(m.d45) + ' (45 days, with a written agreement) or ' + G.showDate(m.d15) + ' (15 days, without).');
      else if (m && m.covered === null) add(p, 'MSME-03', 'msmeCategory', (G.udyamOk(f.msmeUdyam) ? 'Supplier has Udyam number ' : 'Supplier has MSME number ') + f.msmeUdyam + ', but its category is not known. Choose Micro, Small or Medium.');
    }

    // ---- low confidence values (until the user edits or confirms them)
    const LOWF = { supplierGstin: 'Supplier GSTIN', recipientGstin: 'Recipient GSTIN', invoiceNo: 'Invoice number', invoiceDate: 'Invoice date', taxable: 'Taxable value', total: 'Invoice total', posCode: 'Place of supply', supplierName: 'Supplier name', recipientName: 'Recipient name' };
    for (const [k, label] of Object.entries(LOWF)) {
      if (conf[k] === 'Low' && !touched.has(k) && !inv.reviewed && !p.some(x => x.field === k)) {
        const v = f[k];
        if (v === '' || v === null || v === undefined) continue; // missing values are reported elsewhere
        add(p, 'GST-18', k, label + ' was hard to read. Please compare it with the invoice.');
      }
    }

    // ---- dates
    if (f.invoiceDate) {
      if (f.invoiceDate > today()) add(p, 'GST-13', 'invoiceDate', 'The invoice date ' + G.showDate(f.invoiceDate) + ' is after today.');
      const fy = client && G.fyRange(client.fy);
      if (fy && (f.invoiceDate < fy.start || f.invoiceDate > fy.end)) add(p, 'GST-12', 'invoiceDate', 'The invoice date ' + G.showDate(f.invoiceDate) + ' is not in FY ' + client.fy + ' (' + G.showDate(fy.start) + ' to ' + G.showDate(fy.end) + ').');
    }

    // ---- place of supply and tax type
    const supCode = f.supplierGstin ? f.supplierGstin.slice(0, 2) : (kind === 'Sale' && client ? client.gstin.slice(0, 2) : '');
    const pos = f.posCode;
    const rates = inv.rates || [];
    const sumK = k => G.round2(rates.reduce((s, r) => s + (Number(r[k]) || 0), 0));
    const T = { taxable: sumK('taxable'), cgst: sumK('cgst'), sgst: sumK('sgst'), igst: sumK('igst'), cess: sumK('cess') };
    const anyTax = T.cgst + T.sgst + T.igst > 0;
    if (!pos) add(p, 'GST-02', 'posCode', 'The place of supply is missing. It decides whether IGST or CGST + SGST applies.');
    else if (supCode && f.reverseCharge !== 'Yes' && anyTax) {
      const special = f.supplyType === 'SEZ' || f.supplyType === 'Export';
      const inter = special || supCode !== pos;
      if (inter && (T.cgst > 0 || T.sgst > 0))
        add(p, 'GST-03', 'tax', special
          ? 'This is a ' + f.supplyType + ' supply, so IGST should be charged, but CGST + SGST is charged.'
          : 'The supplier is in ' + STATE(supCode) + ' and the place of supply is ' + STATE(pos) + ' (different states), so IGST should be charged, but CGST + SGST is charged.');
      if (!inter && T.igst > 0)
        add(p, 'GST-03', 'tax', 'The supplier and the place of supply are both in ' + STATE(pos) + ' (same state), so CGST + SGST should be charged, but IGST is charged.');
    }

    // ---- rates and arithmetic
    const rateList = f.invoiceDate && f.invoiceDate < G.RATE_CHANGE_DATE ? rules.ratesOld : rules.ratesNew;
    rates.forEach((r, i) => {
      const n = rates.length > 1 ? ' (rate row ' + (i + 1) + ')' : '';
      // Phase 25: a "not taxable" amount (non-GST / exempt / nil rated) carries no GST
      if (r.nt) { if ((Number(r.cgst) || 0) + (Number(r.sgst) || 0) + (Number(r.igst) || 0) + (Number(r.cess) || 0) > 0) add(p, 'GST-05', 'rate' + i, 'GST is entered on a "not taxable" amount' + n + '. Remove the tax, or make it a normal GST rate row.'); return; }
      const rate = r.rate === '' || r.rate === null || r.rate === undefined ? null : Number(r.rate);
      if (rate === null || isNaN(rate)) { if (anyTax) add(p, 'GST-04', 'rate' + i, 'The GST rate is not known' + n + '. Please enter it.'); return; }
      if (!rateList.map(Number).includes(rate))
        add(p, 'GST-04', 'rate' + i, rate + '% is not a valid GST rate ' + (f.invoiceDate && f.invoiceDate < G.RATE_CHANGE_DATE ? 'before' : 'on or after') + ' 22-09-2025' + n + '. Valid rates: ' + rateList.join(', ') + '%.');
      if (f.reverseCharge === 'Yes' && !(r.cgst || r.sgst || r.igst)) return;
      const expected = (Number(r.taxable) || 0) * rate / 100;
      const charged = (Number(r.cgst) || 0) + (Number(r.sgst) || 0) + (Number(r.igst) || 0);
      if (Math.abs(expected - charged) > 1)
        add(p, 'GST-05', 'rate' + i, 'Tax should be ₹' + G.inr(expected) + ' (₹' + G.inr(r.taxable) + ' × ' + rate + '%), but ₹' + G.inr(charged) + ' is charged' + n + '.');
      if (Math.abs((Number(r.cgst) || 0) - (Number(r.sgst) || 0)) > 0.05)
        add(p, 'GST-06', 'rate' + i, 'CGST (₹' + G.inr(r.cgst) + ') and SGST (₹' + G.inr(r.sgst) + ') are not equal' + n + '.');
    });
    if (f.total !== null && f.total !== undefined && f.total !== '') {
      const calc = T.taxable + T.cgst + T.sgst + T.igst + T.cess + (Number(f.roundOff) || 0);
      if (Math.abs(calc - f.total) > 1)
        add(p, 'GST-07', 'total', 'Taxable value + tax + cess + round-off = ₹' + G.inr(calc) + ', but the invoice total is ₹' + G.inr(f.total) + ' (difference ₹' + G.inr(Math.abs(f.total - calc)) + ').');
    }
    if (inv.amountWords !== null && inv.amountWords !== undefined && f.total !== null && f.total !== undefined && f.total !== '' && Math.abs(inv.amountWords - Number(f.total)) > 1)
      add(p, 'GST-30', 'total', 'The amount in words is ₹' + G.inr(inv.amountWords) + ', but the invoice total in figures is ₹' + G.inr(f.total) + '.');
    if (Math.abs(Number(f.roundOff) || 0) >= 1) add(p, 'GST-08', 'roundOff', 'The round-off is ₹' + G.inr(f.roundOff) + '. It is normally less than ₹1.');

    // ---- reverse charge
    if (f.reverseCharge === 'Yes') {
      if (anyTax) add(p, 'GST-15', 'reverseCharge', 'Reverse charge is "Yes", but the supplier has also charged GST of ₹' + G.inr(T.cgst + T.sgst + T.igst) + '.');
      else add(p, 'GST-16', 'reverseCharge', 'Reverse charge applies. ' + (kind === 'Purchase' ? 'The client must pay the GST and make an RCM entry.' : 'The recipient pays the GST.'));
    }

    // ---- HSN digits
    const hsns = f.hsnList || [];
    const b2b = kind === 'Sale' ? !!f.recipientGstin : true;
    if (kind === 'Sale') {
      const need = client && client.aato === 'above5' ? 6 : 4;
      if (!hsns.length && b2b) add(p, 'GST-11', 'hsn', 'No HSN/SAC on this sale invoice (optional in the tool; ' + need + '-digit HSN is required on B2B invoices by Notification 78/2020).');
      const short = hsns.filter(h => String(h).replace(/\D/g, '').length < need);
      if (short.length && (b2b || need === 6)) add(p, 'GST-11', 'hsn', 'HSN ' + short.join(', ') + ' has fewer than ' + need + ' digits. The client\'s turnover is ' + (need === 6 ? 'above' : 'up to') + ' ₹5 crore, so ' + need + ' digits are required.');
    } else if (kind === 'Purchase' && (f.supplierGstin || anyTax)) {   // Phase 16: an unregistered party's bill need not show HSN
      const short = hsns.filter(h => String(h).replace(/\D/g, '').length < 4);
      if (!hsns.length) add(p, 'GST-11', 'hsn', 'No HSN/SAC on the supplier\'s bill (optional – note only).');
      else if (short.length) add(p, 'GST-11', 'hsn', 'The supplier\'s invoice shows HSN ' + short.join(', ') + ' with fewer than 4 digits. Notification No. 78/2020–Central Tax requires 4 digits (supplier turnover up to ₹5 crore) or 6 digits (above). Warning only: the supplier\'s turnover is not known.');
    }

    // ---- client profile: own HSN/SAC list, nature of business, composition scheme
    const reg = client && client.regType;
    const digits = h => String(h).replace(/\D/g, '');
    if (kind === 'Sale' && client) {
      const own = [].concat(client.hsnCodes || [], client.sacCodes || []).map(String);
      if (own.length && hsns.length) {
        const fresh = [...new Set(hsns.map(digits).filter(x => x && !own.some(o => x.startsWith(o) || o.startsWith(x))))];
        if (fresh.length) { add(p, 'GST-26', 'hsn', 'New item/service – please confirm: HSN/SAC ' + fresh.join(', ') + ' is not in the client\'s list.'); p[p.length - 1].addCodes = fresh; }
      }
      const nat = client.nature || '';
      if (hsns.length) {
        const svc = hsns.filter(h => /^99/.test(digits(h))), goods = hsns.filter(h => !/^99/.test(digits(h)));
        if (nat === 'Service Provider' && goods.length) add(p, 'GST-29', 'hsn', 'The client is a service provider, but this sale shows goods HSN ' + goods.join(', ') + ' (services normally use SAC codes starting with 99).');
        else if (/^(Manufacturer|Trader – Wholesale|Trader – Retail|Manufacturer and Trader)$/.test(nat) && svc.length && !goods.length) add(p, 'GST-29', 'hsn', 'The client is a ' + nat.toLowerCase() + ', but this sale shows only service codes (SAC ' + svc.join(', ') + ').');
      }
      if (reg === 'Composition' && anyTax) add(p, 'GST-27', 'tax', 'The client is registered under the composition scheme, but GST of ₹' + G.inr(T.cgst + T.sgst + T.igst) + ' is charged on this sale. A composition taxpayer issues a Bill of Supply without GST.');
    }
    if (kind === 'Purchase' && reg === 'Composition') add(p, 'GST-28', 'itcEligible', 'The client is a composition taxpayer, so input tax credit is not available on this purchase.');

    // ---- invoice number (Rule 46) and e-invoice, for the client's own sales
    if (kind === 'Sale' && f.invoiceNo) {
      if (String(f.invoiceNo).length > 16 || /[^A-Za-z0-9\-\/]/.test(f.invoiceNo))
        add(p, 'GST-20', 'invoiceNo', 'Invoice number "' + f.invoiceNo + '" ' + (String(f.invoiceNo).length > 16 ? 'has ' + String(f.invoiceNo).length + ' characters (maximum 16).' : 'has characters other than letters, digits, - and /.'));
      if (client && client.aato === 'above5' && f.recipientGstin && !f.irn && inv.docType !== 'Bill of Supply')
        add(p, 'GST-21', 'irn', 'This is a B2B sale with no IRN. The client\'s turnover is above ₹5 crore, so an e-invoice is required.');
    }

    // ---- blocked credit (purchases)
    if (kind === 'Purchase') {
      const bc = blockCheck(inv, rules);
      if (bc.length && inv.itcSource !== 'user')
        add(p, 'GST-14', 'itcEligible', 'Section 17(5) block may apply: ' + bc.map(b => b.rule.clause + ' ' + b.rule.title + ' (' + b.why.slice(0, 3).join(', ') + ')').join('; ') + '. Please decide: ITC Eligible Y or N.');
    }

    // ---- credit / debit notes
    if (isNote(inv)) {
      add(p, 'GST-23', 'docType', 'This is a ' + (noteLabel(inv) || inv.docType.toLowerCase()) + '. ' + noteEffect(inv));
      if (!f.origInvNo) add(p, 'GST-36', 'origInvNo', 'The original invoice number is missing. Rule 53 of the CGST Rules requires a credit / debit note to refer to the original invoice.');
      // Section 34(2): a credit note must be issued by 30 November following the end of the financial year of the original supply
      const orig = inv.linkId && others ? others.find(o => o.id === inv.linkId) : null;
      const od = f.origInvDate || (orig && orig.f.invoiceDate) || '';
      if (inv.docType === 'Credit Note' && od && f.invoiceDate) {
        const [y, m] = od.split('-').map(Number), endY = m >= 4 ? y + 1 : y, last = endY + '-11-30';
        if (f.invoiceDate > last) add(p, 'GST-37', 'invoiceDate', 'This credit note is dated ' + G.showDate(f.invoiceDate) + ', after ' + G.showDate(last) + ' (30 November following the end of FY ' + (endY - 1) + '-' + String(endY).slice(2) + ', the year of the original supply dated ' + G.showDate(od) + '). The time limit of Section 34(2) may have passed. Warning only.');
      }
    }

    // ---- duplicates
    if (f.invoiceNo && (others || []).length) {
      const fy = G.fyOfDate(f.invoiceDate);
      const party = f.supplierGstin || f.supplierName || '';
      for (const o of others) {
        if (o.id === inv.id || !o.f) continue;
        const oParty = o.f.supplierGstin || o.f.supplierName || '';
        if (party && oParty === party && normNo(o.f.invoiceNo) === normNo(f.invoiceNo) && G.fyOfDate(o.f.invoiceDate) === fy && o.docType === inv.docType) {
          add(p, 'GST-09', 'invoiceNo', 'Invoice ' + f.invoiceNo + ' from this supplier is also in file "' + o.fileName + '".');
          break;
        }
      }
      for (const o of others) {
        if (o.id === inv.id || !o.f) continue;
        if (party && (o.f.supplierGstin || o.f.supplierName) === party && normNo(o.f.invoiceNo) !== normNo(f.invoiceNo) && o.f.invoiceDate === f.invoiceDate && o.f.total !== null && Math.abs((o.f.total || 0) - (f.total || 0)) < 0.01 && f.total) {
          add(p, 'GST-10', 'invoiceNo', 'File "' + o.fileName + '" has the same party, date and total (₹' + G.inr(f.total) + ') with a different invoice number.');
          break;
        }
      }
    }

    // ---- Match %: field extraction (60%) + validation checks (40%)
    const match = matchScore(inv, client, p);
    const has = c => p.some(x => x.code === c);
    const serious = has('GST-03') || has('GST-09') || has('GST-07') || has('GST-27') || has('GST-39') || has('GST-06');
    const openWarn = p.some(x => x.level === 'warning');
    let status = serious || match.pct < 80 ? 'Error' : (match.pct === 100 && !openWarn ? 'OK' : 'Needs Review');
    // ---- compulsory review rules for scans, photos and handwritten invoices (Requirement 2.5)
    const src = sourceOf(inv);
    if (src !== 'Digital') {
      const keys = KEY_PCT.filter(k => !(k === 'recipientGstin' && kind === 'Sale' && !f.recipientGstin));
      const low = keys.map(k => [k, pctOf(inv, k)]).filter(([, v]) => v !== null && v < 100);
      const bad = low.filter(([, v]) => v < 80);
      if (bad.length) {
        add(p, 'GST-32', bad[0][0], 'Doubtful values read by OCR: ' + bad.map(([k, v]) => PCT_LABEL[k] + ' (' + v + '%)').join(', ') + '. Compare them with the original.');
        status = 'Error';
      } else if (low.length && status === 'OK') status = 'Needs Review';
    }
    if (inv.handwritten && !inv.hwVerified) {
      add(p, 'GST-31', 'invoiceNo', 'This invoice is handwritten' + (inv.hwSource === 'user' ? ' (marked by the reviewer)' : ' (' + (inv.hwReason || 'detected by the tool') + ')') + '. A person must check every field and click "I have verified this invoice".');
      if (status === 'OK') status = 'Needs Review';
    }
    return { problems: p, status, match };
  }

  // ---- document type and confidence % of a field (shared with the review screen)
  const KEY_PCT = ['invoiceNo', 'invoiceDate', 'supplierGstin', 'recipientGstin', 'taxable', 'total'];
  const PCT_FIELDS = ['supplierName', 'supplierGstin', 'recipientName', 'recipientGstin', 'invoiceNo', 'invoiceDate', 'taxable', 'cgst', 'sgst', 'igst', 'total', 'hsn'];
  const PCT_LABEL = { supplierName: 'Supplier name', supplierGstin: 'Supplier GSTIN', recipientName: 'Recipient name', recipientGstin: 'Recipient GSTIN', invoiceNo: 'Invoice number', invoiceDate: 'Invoice date', taxable: 'Taxable value', cgst: 'CGST', sgst: 'SGST', igst: 'IGST', total: 'Invoice total', hsn: 'HSN / SAC' };
  function sourceOf(inv) {
    if (inv.handwritten) return 'Handwritten';
    if (inv.source) return inv.source;
    const m = inv.method || '';
    if (/PDF text \+ OCR/.test(m)) return 'Mixed';
    if (/PDF text/.test(m)) return 'Digital';
    return inv.isPdf ? 'Scanned' : 'Photo';
  }
  /** 100 = read exactly or confirmed by the reviewer; 80-99 = check; below 80 = doubtful. */
  /** Phase 24: purchase from an unregistered supplier – marked by you, or no supplier GSTIN and no GST charged. */
  function supplierUnreg(inv) {
    const f = inv.f || {};
    if (inv.kind !== 'Purchase') return false;
    if (f.supplierReg) return f.supplierReg === 'URD';
    return !f.supplierGstin && !((Number(f.cgst) || 0) + (Number(f.sgst) || 0) + (Number(f.igst) || 0) > 0);
  }
  function pctOf(inv, k) {
    if (!PCT_FIELDS.includes(k)) return null;
    if (k === 'hsn' && !((inv.f || {}).hsnList || []).length) return null;   // Phase 24: HSN/SAC is optional – an empty box is not a doubt
    const uf = inv.userFields || [];
    if (uf.includes(k) || (['taxable', 'cgst', 'sgst', 'igst'].includes(k) && uf.includes('rates'))) return 100;
    if (inv.confPct && inv.confPct[k] !== undefined) return inv.confPct[k];
    const lvl = (inv.conf || {})[k]; if (!lvl) return null;
    const ocr = sourceOf(inv) !== 'Digital';
    return lvl === 'High' ? (ocr ? 95 : 100) : lvl === 'Medium' ? (ocr ? 85 : 90) : 60;
  }
  /** "What to do" text that fits the document: sales advice on sales, purchase advice on purchases. */
  function fixFor(code, inv, client) {
    const base = CODES[code] ? CODES[code].fix : '';
    if (!inv) return base;
    if (code === 'GST-11') {
      if (inv.kind === 'Purchase') return 'The supplier\'s invoice should show HSN/SAC as required by Notification No. 78/2020–Central Tax (4 digits up to ₹5 crore aggregate turnover of the supplier, 6 digits above). Ask the supplier to show it on future invoices. Correct the HSN here only if it was misread.';
      if (inv.kind === 'Sale') { const six = client && client.aato === 'above5'; return 'Correct the HSN on the client\'s own sales invoice. The client\'s Turnover Slab (Client Setup) is ' + (six ? 'above ₹5 crore, so 6 digits are required' : 'up to ₹5 crore, so 4 digits are required (B2B)') + ' (Notification No. 78/2020–Central Tax).'; }
    }
    if (code === 'GST-23' && isNote(inv)) return noteLabel(inv) + ': ' + noteEffect(inv) + ' In Tally it is posted with the voucher type set for this kind of note (Tally Export page).';
    if (code === 'GST-01' && inv.kind === 'Purchase') return base + ' On a purchase, a wrong supplier GSTIN means the credit may not appear in GSTR-2B: ask the supplier to confirm it.';
    if (code === 'GST-07' && inv.kind === 'Sale') return base + ' If the client\'s own invoice really does not add up, it should be corrected before filing.';
    if (code === 'GST-07' && inv.kind === 'Purchase') return base + ' If the supplier\'s invoice really does not add up, ask the supplier for a corrected invoice.';
    return base;
  }

  const LEVEL_SCORE = { High: 1, Medium: 0.5, Low: 0 };
  const FIELD_NAMES = [
    ['invoiceNo', 'Invoice No'], ['invoiceDate', 'Invoice Date'], ['supplierName', 'Supplier Name'], ['supplierGstin', 'Supplier GSTIN'],
    ['recipientName', 'Recipient Name'], ['recipientGstin', 'Recipient GSTIN'], ['posCode', 'Place of Supply'], ['hsn', 'HSN/SAC'],
    ['taxable', 'Taxable Value'], ['rate', 'GST Rate'], ['tax', 'Tax Amount'], ['total', 'Invoice Total']
  ];
  const CHECK_NAMES = [
    ['GST-01', 'GSTIN format and check digit'], ['GST-03', 'IGST vs CGST + SGST'], ['GST-05', 'Taxable × Rate = Tax'],
    ['GST-07', 'Taxable + Tax + Round-off = Total'], ['GST-09', 'Not a duplicate'], ['GST-12', 'Date within the financial year'],
    ['GST-11', 'HSN digits'], ['GST-24', 'Client GSTIN is the supplier or recipient']
  ];

  /** Score one invoice. Returns {pct, fields, fieldsMax, checks, checksMax, detail:[...]} */
  function matchScore(inv, client, p) {
    const f = inv.f || {}, conf = inv.conf || {};
    const uf = new Set(inv.userFields || []);
    const rates = inv.rates || [];
    const has = c => p.some(x => x.code === c);
    const empty = v => v === '' || v === null || v === undefined || (Array.isArray(v) && !v.length);
    const lvl = (k, v) => {
      if (empty(v)) return { s: 0, why: 'missing' };
      if (uf.has(k)) return { s: 1, why: 'confirmed by you' };
      const c = conf[k] || 'Low';
      return { s: LEVEL_SCORE[c] === undefined ? 0 : LEVEL_SCORE[c], why: c + ' confidence' };
    };
    const ratesTouched = uf.has('rates') || uf.has('taxable');
    const amtLvl = k => ratesTouched ? { s: 1, why: 'confirmed by you' } : lvl(k, f[k]);
    const tdetail = {};
    tdetail.invoiceNo = lvl('invoiceNo', f.invoiceNo);
    tdetail.invoiceDate = lvl('invoiceDate', f.invoiceDate);
    tdetail.supplierName = lvl('supplierName', f.supplierName);
    // Phase 16: purchase from an unregistered party (no supplier GSTIN, no GST): a blank GSTIN, rate, tax and HSN are correct
    const unreg = supplierUnreg(inv);
    const UNREG = { s: 1, why: 'purchase from an unregistered party' };
    tdetail.supplierGstin = unreg ? UNREG : lvl('supplierGstin', f.supplierGstin);
    tdetail.recipientName = lvl('recipientName', f.recipientName);
    if (inv.kind === 'Sale' && empty(f.recipientGstin))
      tdetail.recipientGstin = uf.has('recipientGstin') ? { s: 1, why: 'B2C confirmed by you' } : conf.recipientGstin === 'High' ? { s: 1, why: 'B2C, as in the learned format' } : { s: 0.5, why: 'not found, possibly B2C (not confirmed)' };
    else tdetail.recipientGstin = lvl('recipientGstin', f.recipientGstin);
    tdetail.posCode = lvl('posCode', f.posCode);
    tdetail.hsn = unreg && empty(f.hsnList) ? UNREG : uf.has('hsn') && !empty(f.hsnList) ? { s: 1, why: 'confirmed by you' } : (empty(f.hsnList) ? { s: 1, why: 'optional – not on the bill' } : { s: LEVEL_SCORE[conf.hsn || 'Low'] || 0, why: (conf.hsn || 'Low') + ' confidence' });
    tdetail.taxable = f.taxable === null || f.taxable === undefined ? { s: 0, why: 'missing' } : amtLvl('taxable');
    const rateOk = rates.length && rates.every(r => r.rate !== '' && r.rate !== null && r.rate !== undefined && !isNaN(Number(r.rate)));
    tdetail.rate = !rateOk ? { s: 0, why: 'missing' } : has('GST-04') ? { s: 0, why: 'not a valid rate' } : (ratesTouched ? { s: 1, why: 'confirmed by you' } : { s: LEVEL_SCORE[conf.taxable || 'Low'] || 0, why: (conf.taxable || 'Low') + ' confidence' });
    const taxKey = (Number(f.igst) || 0) > 0 ? 'igst' : 'cgst';
    const anyTax = (Number(f.cgst) || 0) + (Number(f.sgst) || 0) + (Number(f.igst) || 0) > 0;
    const zeroRated = rateOk && rates.every(r => Number(r.rate) === 0);
    if (unreg) tdetail.rate = UNREG;
    tdetail.tax = unreg ? UNREG : !anyTax && !zeroRated ? (f.reverseCharge === 'Yes' ? { s: 1, why: 'reverse charge' } : { s: 0, why: 'missing' }) : amtLvl(taxKey);
    tdetail.total = f.total === null || f.total === undefined || f.total === '' ? { s: 0, why: 'missing' } : amtLvl('total');
    const fields = FIELD_NAMES.reduce((s, [k]) => s + tdetail[k].s, 0);
    const checks = CHECK_NAMES.map(([code, name]) => {
      let ok = !has(code);
      if (code === 'GST-12') ok = ok && !has('GST-13') && !!f.invoiceDate;
      if (code === 'GST-05') ok = ok && (rateOk || unreg);
      if (code === 'GST-07') ok = ok && !(f.total === null || f.total === undefined || f.total === '');
      if (code === 'GST-24') ok = ok && inv.kind !== 'Unclassified';
      return { code, name, ok };
    });
    const passed = checks.filter(c => c.ok).length;
    const pct = Math.round((fields / FIELD_NAMES.length) * 60 + (passed / CHECK_NAMES.length) * 40);
    return {
      pct, fields, fieldsMax: FIELD_NAMES.length, checks: passed, checksMax: CHECK_NAMES.length,
      fieldDetail: FIELD_NAMES.map(([k, name]) => ({ k, name, s: tdetail[k].s, why: tdetail[k].why })),
      checkDetail: checks
    };
  }
  /** One-line breakdown for tooltips. */
  function matchText(m) {
    if (!m) return '';
    const f = Math.round(m.fields * 10) / 10;
    const weak = m.fieldDetail.filter(x => x.s < 1).map(x => x.name + ' (' + x.why + ')');
    const failed = m.checkDetail.filter(x => !x.ok).map(x => x.name);
    return 'Match ' + m.pct + '%: Fields ' + f + '/' + m.fieldsMax + ', Checks ' + m.checks + '/' + m.checksMax +
      (weak.length ? '\nFields not fully sure: ' + weak.join('; ') : '') + (failed.length ? '\nChecks failed: ' + failed.join('; ') : '');
  }

  /** Suggested ITC eligibility for a purchase (only when the user has not chosen). */
  function suggestItc(inv, rules, client) {
    if (inv.kind !== 'Purchase') return '';
    if (inv.itcSource === 'user') return inv.itcEligible;
    if (client && client.regType === 'Composition') return 'N';
    if (!inv.f.supplierGstin) return 'N';
    // Phase 17: a possible 17(5) block is suggested as N (the safe side) until you decide
    return blockCheck(inv, rules || DEFAULT_RULES).length ? 'N' : 'Y';
  }

  /** Check every invoice of a client; updates problems/status/itc in place. Returns list of changed invoices. */
  // ---- credit / debit notes (Requirement 7)
  const isNote = inv => inv && (inv.docType === 'Credit Note' || inv.docType === 'Debit Note');
  /** "Sales – Credit Note", "Purchase – Credit Note received", ... ('' for an invoice) */
  function noteLabel(inv) {
    if (!isNote(inv)) return '';
    if (inv.kind === 'Sale') return 'Sales – ' + inv.docType;
    if (inv.kind === 'Purchase') return 'Purchase – ' + inv.docType + ' received';
    return inv.docType + ' (not classified)';
  }
  function noteEffect(inv) {
    const cn = inv.docType === 'Credit Note';
    if (inv.kind === 'Sale') return cn ? 'It reduces the client\'s output tax (Section 34(1)); report it in GSTR-1 Table 9B.' : 'It increases the client\'s output tax (Section 34(3)); report it in GSTR-1 Table 9B.';
    if (inv.kind === 'Purchase') return cn ? 'The client\'s input tax credit must be reduced (purchase return / discount from the supplier).' : 'Additional input tax credit for the client, subject to the time limit of Section 16(4).';
    return 'Choose Sale or Purchase to know its GST effect.';
  }
  /** Link each note to its original invoice when that invoice is in the tool (same party, same invoice number). */
  function linkNotes(list) {
    const party = i => i.kind === 'Sale' ? (i.f.recipientGstin || i.f.recipientName || '') : (i.f.supplierGstin || i.f.supplierName || '');
    const invs = list.filter(i => !i.np && !isNote(i));
    for (const n of list) {
      if (n.np) continue;
      let id = '';
      if (isNote(n) && n.f.origInvNo && n.kind !== 'Unclassified') {
        const o = invs.find(i => i.kind === n.kind && normNo(i.f.invoiceNo) === normNo(n.f.origInvNo) && String(party(i)).toUpperCase() === String(party(n)).toUpperCase());
        if (o) id = o.id;
      }
      n.linkId = id;
    }
    for (const i of list) if (!i.np) i.noteIds = isNote(i) ? [] : list.filter(n => n.linkId === i.id).map(n => n.id);
  }
  /** Sale / Purchase decided by the classification rules (Requirements 5 & 6). A choice made by hand is never changed. */
  function classifyInto(inv, client) {
    if (!window.Classify || !client || inv.np) return;
    const c = window.Classify.classify(inv, client);
    inv.kindAuto = { kind: c.kind, conf: c.conf, why: c.why, sub: c.sub };
    if (inv.kindSource === 'user') {
      inv.kindConf = 'High';
      inv.kindSub = inv.kind === c.kind ? c.sub : '';
      inv.kindWhy = (inv.kind === 'Unclassified' ? 'UNCLASSIFIED' : inv.kind === 'Sale' ? 'SALES' : 'PURCHASE') + ' – chosen by hand' + (inv.kind === c.kind ? (/\(learned\)/.test(c.why) ? ' (remembered for this party).' : ' (the tool agrees).') : '. The tool would say: ' + c.why);
    } else { inv.kind = c.kind; inv.kindConf = c.conf; inv.kindWhy = c.why; inv.kindSub = c.sub; }
  }
  function checkAll(list, client, rules) {
    const changed = [];
    const links0 = new Map(list.map(i => [i.id, JSON.stringify([i.linkId || '', i.noteIds || []])]));
    const kinds0 = new Map(list.map(i => [i.id, JSON.stringify([i.kind, i.kindConf, i.kindWhy, i.kindSub])]));
    for (const inv of list) classifyInto(inv, client);
    linkNotes(list);
    for (const inv of list) {
      const kindChanged = JSON.stringify([inv.kind, inv.kindConf, inv.kindWhy, inv.kindSub]) !== kinds0.get(inv.id);
      const itc = suggestItc(inv, rules, client);
      const r = check(inv, client, list, rules);
      const before = JSON.stringify([inv.status, inv.problems, inv.itcEligible, inv.match && inv.match.pct]);
      inv.problems = r.problems; inv.status = r.status; inv.match = r.match;
      if (inv.kind === 'Purchase') { inv.itcEligible = itc; if (!inv.itcSource) inv.itcSource = 'auto'; } else { inv.itcEligible = ''; }
      const linkChanged = links0.get(inv.id) !== JSON.stringify([inv.linkId || '', inv.noteIds || []]);
      if (kindChanged || linkChanged || JSON.stringify([inv.status, inv.problems, inv.itcEligible, inv.match && inv.match.pct]) !== before) changed.push(inv);
    }
    return changed;
  }

  window.Validate = { notMine, supplierUnreg, CODES, DEFAULT_RULES, BLOCK_RULES, blockCheck, check, checkAll, suggestItc, blockedHits, matchScore, matchText, FIELD_NAMES, CHECK_NAMES, sourceOf, pctOf, fixFor, PCT_LABEL, KEY_PCT, PCT_FIELDS, isNote, noteLabel, noteEffect };
})();
