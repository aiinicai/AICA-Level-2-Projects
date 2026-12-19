/* GST helpers: state codes, GSTIN check, number and date formatting. */
(function () {
  'use strict';

  const STATES = {
    '01': 'Jammu & Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh',
    '05': 'Uttarakhand', '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh',
    '10': 'Bihar', '11': 'Sikkim', '12': 'Arunachal Pradesh', '13': 'Nagaland', '14': 'Manipur',
    '15': 'Mizoram', '16': 'Tripura', '17': 'Meghalaya', '18': 'Assam', '19': 'West Bengal',
    '20': 'Jharkhand', '21': 'Odisha', '22': 'Chhattisgarh', '23': 'Madhya Pradesh', '24': 'Gujarat',
    '25': 'Daman & Diu', '26': 'Dadra & Nagar Haveli and Daman & Diu', '27': 'Maharashtra',
    '28': 'Andhra Pradesh (Old)', '29': 'Karnataka', '30': 'Goa', '31': 'Lakshadweep', '32': 'Kerala',
    '33': 'Tamil Nadu', '34': 'Puducherry', '35': 'Andaman & Nicobar Islands', '36': 'Telangana',
    '37': 'Andhra Pradesh', '38': 'Ladakh', '97': 'Other Territory', '99': 'Centre Jurisdiction'
  };

  // Extra spellings that appear on invoices
  const STATE_ALIASES = {
    'jammu and kashmir': '01', 'j&k': '01', 'new delhi': '07', 'nct of delhi': '07', 'up': '09',
    'orissa': '21', 'pondicherry': '34', 'andaman and nicobar': '35', 'dadra and nagar haveli': '26',
    'daman and diu': '26', 'uttaranchal': '05', 'chattisgarh': '22', 'tamilnadu': '33', 'west bengal': '19'
  };

  const B36 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

  function gstinCheckChar(first14) {
    let sum = 0;
    for (let i = 0; i < 14; i++) {
      const v = B36.indexOf(first14[i]);
      if (v < 0) return null;
      const prod = v * (i % 2 === 0 ? 1 : 2);
      sum += Math.floor(prod / 36) + (prod % 36);
    }
    return B36[(36 - (sum % 36)) % 36];
  }

  /** Returns {ok, problems: [plain-English sentences], state} */
  function checkGstin(g) {
    const problems = [];
    g = (g || '').toUpperCase().trim();
    if (!g) return { ok: false, problems: ['GSTIN is empty.'], state: '' };
    if (g.length !== 15) problems.push('A GSTIN must have exactly 15 characters. This one has ' + g.length + '.');
    else if (!GSTIN_RE.test(g)) problems.push('The GSTIN pattern is wrong. It should look like 27ABCDE1234F1Z5 (2 digits, 5 letters, 4 digits, 1 letter, 1 character, Z, 1 character).');
    const sc = g.slice(0, 2);
    if (g.length >= 2 && !STATES[sc]) problems.push('The first two digits (' + sc + ') are not a valid state code.');
    if (g.length === 15 && GSTIN_RE.test(g)) {
      const c = gstinCheckChar(g.slice(0, 14));
      if (c !== g[14]) problems.push('The last character (check digit) is wrong. It should be "' + c + '". The GSTIN may be mistyped or misread.');
    }
    return { ok: problems.length === 0, problems, state: STATES[sc] || '' };
  }

  // ---- Phase 19: the parts of a GSTIN, read on their own
  // 27 AAACZ9999Q 1 Z U = state code · PAN · registration number under that PAN in the state · 'Z' · check character
  const PAN_TYPES = { P: 'Individual', C: 'Company', H: 'HUF', F: 'Firm / LLP', A: 'Association of Persons', T: 'Trust', B: 'Body of Individuals', L: 'Local Authority', J: 'Artificial Juridical Person', G: 'Government' };
  const ordinal = n => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');
  /**
   * {stateCode, state, pan, panType, entity, entityNo, z, check, expected, parts:[{label, value, ok, note}], ok}
   * Works on a full or partly wrong GSTIN, so you can see WHICH part is wrong.
   */
  function gstinParts(g0) {
    const g = String(g0 || '').toUpperCase().replace(/[^0-9A-Z]/g, '');
    const parts = [];
    const sc = g.slice(0, 2), pan = g.slice(2, 12), ent = g[12] || '', z = g[13] || '', ck = g[14] || '';
    const scOk = /^\d{2}$/.test(sc) && !!STATES[sc];
    parts.push({ label: 'State code', value: sc, ok: scOk, note: scOk ? STATES[sc] : 'not a valid state code' });
    const panOk = /^[A-Z]{5}\d{4}[A-Z]$/.test(pan);
    const pt = panOk ? (PAN_TYPES[pan[3]] || 'unknown type "' + pan[3] + '"') : '';
    parts.push({ label: 'PAN', value: pan, ok: panOk, note: panOk ? pt + (pan[3] === 'P' ? ' (5th letter ' + pan[4] + ' = first letter of surname)' : ' (5th letter ' + pan[4] + ' = first letter of the name)') : 'PAN must be 5 letters, 4 digits, 1 letter' });
    const entOk = /^[1-9A-Z]$/.test(ent);
    const entityNo = !entOk ? null : /\d/.test(ent) ? +ent : ent.charCodeAt(0) - 55;   // A = 10th, B = 11th …
    parts.push({ label: 'Registration no.', value: ent, ok: entOk, note: entOk ? ordinal(entityNo) + ' GST registration of this PAN in ' + (STATES[sc] || 'this state') : 'must be 1–9 or A–Z' });
    parts.push({ label: 'Default', value: z, ok: z === 'Z', note: z === 'Z' ? 'always Z' : 'should be the letter Z' });
    const expected = g.length >= 14 ? gstinCheckChar(g.slice(0, 14)) : null;
    parts.push({ label: 'Check character', value: ck, ok: !!expected && ck === expected, note: !expected ? 'cannot be worked out' : ck === expected ? 'correct' : 'should be "' + expected + '" – a character is misread or mistyped' });
    return { stateCode: sc, state: STATES[sc] || '', pan: panOk ? pan : '', panType: pt, entity: ent, entityNo, z, check: ck, expected, parts, ok: g.length === 15 && parts.every(x => x.ok) };
  }
  /** Phase 20: file name, plus "invoice 2 of 9, pages 3–4" when the PDF holds several invoices. */
  const fileLabel = inv => !inv ? '' : (inv.fileName || '') + (inv.part ? ' [invoice ' + inv.part.k + ' of ' + inv.part.n + ', ' + (inv.part.from === inv.part.to ? 'page ' + inv.part.from : 'pages ' + inv.part.from + '–' + inv.part.to) + ']' : '');
  /** PAN inside a valid-looking GSTIN ('' if none). */
  const panOfGstin = g => { const m = /^\d{2}([A-Z]{5}\d{4}[A-Z])[1-9A-Z]Z[0-9A-Z]$/.exec(String(g || '').toUpperCase()); return m ? m[1] : ''; };

  /** Firm name for 'Prepared by' lines (blank if not set). */
  function preparedBy() {
    try { const n = (window.Store && Store.Settings.get().firmName || '').trim(); return /^\[.*\]$/.test(n) ? '' : n; } catch (e) { return ''; }
  }
  /** Brand every Excel file: file properties (Title, Company, Author). */
  function brandWorkbook(wb, title) {
    wb.Props = { Title: title || 'SHAHSOL Invoice Management Workflow', Subject: 'Sales & Purchase Invoice Manager', Company: 'SHAHSOL INVOICE MANAGEMENT WORKFLOW', Author: preparedBy() || 'SHAHSOL INVOICE MANAGEMENT WORKFLOW', CreatedDate: new Date() };
    return wb;
  }
  /** Top line for reports: brand name, plus 'Prepared by' when a firm name is set. */
  function brandLine() { const p = preparedBy(); return 'SHAHSOL INVOICE MANAGEMENT WORKFLOW' + (p ? '   |   Prepared by: ' + p : ''); }

  function stateFromGstin(g) { return STATES[(g || '').slice(0, 2)] || ''; }

  /** Find a state code from free text such as "Karnataka (29)" or "29-Karnataka". */
  function stateCodeFromText(t) {
    if (!t) return '';
    const s = String(t).toLowerCase();
    const m = s.match(/\b(0[1-9]|[1-3][0-9]|97|99)\b/);
    if (m && STATES[m[1]]) {
      // only trust the number if no conflicting state name
      const byName = stateCodeByName(s);
      return byName || m[1];
    }
    return stateCodeByName(s);
  }
  function stateCodeByName(s) {
    let best = '', bestLen = 0;
    for (const [code, name] of Object.entries(STATES)) {
      const n = name.toLowerCase().replace(' (old)', '');
      if (s.includes(n) && n.length > bestLen) { best = code; bestLen = n.length; }
    }
    for (const [alias, code] of Object.entries(STATE_ALIASES)) {
      const re = new RegExp('\\b' + alias.replace(/[.*+?^${}()|[\]\\&]/g, '\\$&') + '\\b');
      if (re.test(s) && alias.length > bestLen) { best = code; bestLen = alias.length; }
    }
    return best;
  }

  /** Indian number format: 1,23,456.00 */
  function inr(n, withSymbol) {
    if (n === null || n === undefined || n === '' || isNaN(n)) return '';
    const neg = n < 0;
    const fixed = Math.abs(Number(n)).toFixed(2);
    let [int, dec] = fixed.split('.');
    let last3 = int.slice(-3);
    let rest = int.slice(0, -3);
    if (rest) last3 = ',' + last3;
    rest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',');
    return (neg ? '-' : '') + (withSymbol ? '₹' : '') + rest + last3 + '.' + dec;
  }

  /** ISO yyyy-mm-dd -> DD-MM-YYYY */
  function showDate(iso) {
    if (!iso) return '';
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
    return m ? m[3] + '-' + m[2] + '-' + m[1] : iso;
  }

  const MONTHS = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12 };

  /** Parse many Indian invoice date styles; returns ISO yyyy-mm-dd or '' */
  function parseDate(s) {
    if (!s) return '';
    s = String(s).trim();
    let m, d, mo, y;
    if ((m = /\b(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})\b/.exec(s))) { y = +m[1]; mo = +m[2]; d = +m[3]; }
    else if ((m = /\b(\d{1,2})[-\/. ](\d{1,2})[-\/. ](\d{2,4})\b/.exec(s))) { d = +m[1]; mo = +m[2]; y = +m[3]; }
    else if ((m = /\b(\d{1,2})(?:st|nd|rd|th)?[-\/. ,]*([A-Za-z]{3,9})[-\/. ,']*(\d{2,4})\b/.exec(s))) {
      d = +m[1]; mo = MONTHS[m[2].toLowerCase().slice(0, m[2].toLowerCase().startsWith('sept') ? 4 : 3)]; y = +m[3];
    }
    else if ((m = /\b([A-Za-z]{3,9})[-\/. ]+(\d{1,2}),?[-\/. ]+(\d{4})\b/.exec(s))) {
      mo = MONTHS[m[1].toLowerCase().slice(0, 3)]; d = +m[2]; y = +m[3];
    } else return '';
    if (!mo) return '';
    if (y < 100) y += 2000;
    if (mo < 1 || mo > 12 || d < 1 || d > 31 || y < 2017 || y > 2100) return '';
    const dt = new Date(Date.UTC(y, mo - 1, d));
    if (dt.getUTCDate() !== d) return '';
    return y + '-' + String(mo).padStart(2, '0') + '-' + String(d).padStart(2, '0');
  }

  /** "2025-26" -> {start:'2025-04-01', end:'2026-03-31'} */
  function fyRange(fy) {
    const y = parseInt(fy, 10);
    if (!y) return null;
    return { start: y + '-04-01', end: (y + 1) + '-03-31' };
  }
  function fyOfDate(iso) {
    if (!iso) return '';
    const y = +iso.slice(0, 4), mo = +iso.slice(5, 7);
    const s = mo >= 4 ? y : y - 1;
    return s + '-' + String((s + 1) % 100).padStart(2, '0');
  }

  /** Parse "1,23,456.78" / "(1,234.00)" / "-12.5" to number, or null */
  function num(s) {
    if (s === null || s === undefined) return null;
    if (typeof s === 'number') return s;
    let t = String(s).replace(/[₹\s]|Rs\.?|INR/gi, '');
    let neg = false;
    if (/^\(.*\)$/.test(t)) { neg = true; t = t.slice(1, -1); }
    if (/^-/.test(t)) { neg = true; t = t.slice(1); }
    if (/(Dr|Cr)$/i.test(t)) t = t.replace(/(Dr|Cr)$/i, '');
    t = t.replace(/,/g, '');
    if (!/^\d+(\.\d+)?$/.test(t)) return null;
    const v = parseFloat(t);
    return neg ? -v : v;
  }

  function round2(n) { return Math.round((Number(n) + Number.EPSILON) * 100) / 100; }

  // GST rates in force. Rate rationalisation (GST 2.0) applies from 22-09-2025.
  const RATE_CHANGE_DATE = '2025-09-22';
  const RATES_OLD = [0, 0.1, 0.25, 1.5, 3, 5, 12, 18, 28];
  const RATES_NEW = [0, 0.1, 0.25, 1.5, 3, 5, 18, 28, 40];
  const ALL_RATES = [0, 0.1, 0.25, 1.5, 3, 5, 12, 18, 28, 40];

  function snapRate(r) {
    if (r === null || r === undefined || isNaN(r)) return null;
    let best = null, diff = Infinity;
    for (const v of ALL_RATES) { const d = Math.abs(v - r); if (d < diff) { diff = d; best = v; } }
    return diff <= Math.max(0.3, r * 0.03) ? best : null;
  }

  // ---------------------------------------------------------------- Phase 22: MSME (Udyam) of the supplier
  /** "UDYAM - MH - 26 - OO12345" -> "UDYAM-MH-26-0012345"; '' when it is not a Udyam number. */
  function normUdyam(s) {
    const fix = t => t.replace(/[Oo]/g, '0').replace(/[IlL|]/g, '1').replace(/S/g, '5').replace(/B/g, '8').replace(/Z/g, '2');
    const m = /U\s*D\s*Y\s*A\s*M\s*[-–—_:.\s]*([A-Z]{2})\s*[-–—_.\s]*([0-9OIlLSBZ|]{2})\s*[-–—_.\s]*([0-9OIlLSBZ|]{7})(?![0-9])/i.exec(String(s || ''));
    return m ? 'UDYAM-' + m[1].toUpperCase() + '-' + fix(m[2]) + '-' + fix(m[3]) : '';
  }
  const udyamOk = s => /^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/.test(String(s || ''));
  /**
   * Payment due dates for a purchase from a Micro or Small enterprise (Income-tax Act 2025 s. 37(2)(g),
   * old 1961 Act s. 43B(h); MSMED Act s. 15): 15 days without a written agreement, at most 45 days with one.
   * Medium enterprises and traders are not covered. Counted from the invoice date (or the later date of acceptance).
   */
  function addDaysIso(iso, n) { const d = new Date(iso + 'T00:00:00'); if (isNaN(d)) return ''; d.setDate(d.getDate() + n); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function msmeDue(inv) {
    const f = (inv && inv.f) || {};
    if (!inv || inv.kind !== 'Purchase' || !f.msmeUdyam) return null;
    const cat = f.msmeCategory || '', act = f.msmeActivity || '';
    if (cat === 'Medium') return { covered: false, why: 'Medium enterprise: the 45-day rule does not apply.' };
    if (/^Trad/.test(act)) return { covered: false, why: 'Trader (retail / wholesale): the 45-day rule does not apply.' };
    const d15 = f.invoiceDate ? addDaysIso(f.invoiceDate, 15) : '', d45 = f.invoiceDate ? addDaysIso(f.invoiceDate, 45) : '';
    return { covered: cat === 'Micro' || cat === 'Small' ? true : null, cat, act, d15, d45 };
  }

  window.GST = {
    normUdyam, udyamOk, msmeDue, addDaysIso,
    STATES, checkGstin, fileLabel, gstinParts, panOfGstin, PAN_TYPES, gstinCheckChar, stateFromGstin, stateCodeByName, preparedBy, brandWorkbook, brandLine, stateCodeFromText, inr, showDate, parseDate,
    fyRange, fyOfDate, num, round2, snapRate, RATES_OLD, RATES_NEW, ALL_RATES, RATE_CHANGE_DATE,
    BRAND: 'SHAHSOL INVOICE MANAGEMENT WORKFLOW',
    BRAND_TAB: 'SHAHSOL Invoice Management Workflow',
    PRODUCT: 'Sales & Purchase Invoice Manager',
    GSTIN_FIND_RE: /\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/g
  };
})();
