// Turns the outstanding-report PDF (or the CSV it was printed from) into client rows.
// Pure functions so they can be tested outside the browser.

const HEADERS = [
  { key: 'name', match: /^client/i },
  { key: 'mobile', match: /^mobile/i },
  { key: 'file', match: /^file/i },
  { key: 'group', match: /^group/i },
  { key: 'amount', match: /amount|outstanding|balance/i },
];

function clean(s) {
  return (s || '').replace(/\s+/g, ' ').trim();
}

function toAmount(s) {
  const n = parseFloat(String(s || '').replace(/[₹,\s]/g, '').replace(/^Rs\.?/i, ''));
  return isFinite(n) ? n : 0;
}

function toMobile(s) {
  let d = String(s || '').replace(/\D/g, '');
  if (d.length === 12 && d.startsWith('91')) d = d.slice(2);
  if (d.length === 11 && d.startsWith('0')) d = d.slice(1);
  return d;
}

// "SAMPLE - Don't call only whatsapp" -> name "SAMPLE", note "Don't call only whatsapp"
function splitNote(raw) {
  const m = raw.match(/^(.*?)\s+[-–]\s+(.+)$/);
  if (m && /call|whatsapp|note|only|don/i.test(m[2])) return { name: clean(m[1]), note: clean(m[2]) };
  return { name: clean(raw), note: '' };
}

function makeRow(rec) {
  const { name, note } = splitNote(clean(rec.name));
  return {
    name,
    note,
    mobile: toMobile(rec.mobile),
    group: clean(rec.group),
    file: clean(rec.file),
    amount: toAmount(rec.amount),
  };
}

function isJunk(row) {
  if (!row.name) return true;
  if (/^(grand\s*)?total\b/i.test(row.name)) return true;
  if (/^client$/i.test(row.name)) return true;
  return false;
}

// items: [{ str, x, y, page }] from pdf.js getTextContent (x/y = transform[4]/[5])
export function parsePdfItems(items) {
  const lines = [];
  const sorted = items
    .filter((it) => it.str && it.str.trim())
    .sort((a, b) => a.page - b.page || b.y - a.y || a.x - b.x);
  for (const it of sorted) {
    const last = lines[lines.length - 1];
    if (last && last.page === it.page && Math.abs(last.y - it.y) < 3) last.items.push(it);
    else lines.push({ page: it.page, y: it.y, items: [it] });
  }

  let cols = null;
  const rows = [];
  for (const line of lines) {
    const texts = line.items.map((i) => clean(i.str));
    const isHeader = texts.some((t) => /^client$/i.test(t)) && texts.some((t) => /mobile/i.test(t));
    if (isHeader) {
      cols = [];
      for (const it of line.items) {
        const h = HEADERS.find((h) => h.match.test(clean(it.str)));
        if (h && !cols.find((c) => c.key === h.key)) cols.push({ key: h.key, x: it.x });
      }
      cols.sort((a, b) => a.x - b.x);
      continue;
    }
    if (!cols) continue;
    const rec = {};
    for (const it of line.items) {
      let col = cols[0];
      for (const c of cols) if (it.x >= c.x - 6) col = c;
      rec[col.key] = rec[col.key] ? rec[col.key] + ' ' + it.str : it.str;
    }
    // Safety net: if columns drifted, recover mobile/amount by pattern.
    if (!rec.mobile || toMobile(rec.mobile).length !== 10) {
      const mob = line.items.find((i) => /^\s*(\+?91)?[6-9]\d{9}\s*$/.test(i.str));
      if (mob) rec.mobile = mob.str;
    }
    const row = makeRow(rec);
    if (!isJunk(row)) rows.push(row);
  }
  if (!cols) throw new Error('Could not find the header row (Client / Mobile No. / Outstanding Amount) in this PDF.');
  return rows;
}

function splitCsvLine(line) {
  const out = [];
  let cur = '', q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') q = false;
      else cur += ch;
    } else if (ch === '"') q = true;
    else if (ch === ',') { out.push(cur); cur = ''; }
    else cur += ch;
  }
  out.push(cur);
  return out;
}

export function parseCsv(text) {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim());
  const hi = lines.findIndex((l) => /client|name/i.test(l) && /mobile|phone/i.test(l));
  if (hi < 0) throw new Error('Could not find a header row with Client and Mobile columns in this CSV.');
  const head = splitCsvLine(lines[hi]).map(clean);
  const idx = {};
  head.forEach((h, i) => {
    if (idx.name === undefined && /^(client|name|party)/i.test(h)) idx.name = i;
    else if (idx.mobile === undefined && /mobile|phone|contact/i.test(h)) idx.mobile = i;
    else if (idx.file === undefined && /^file/i.test(h)) idx.file = i;
    else if (idx.group === undefined && /^group/i.test(h)) idx.group = i;
    else if (idx.amount === undefined && /amount|outstanding|balance|due/i.test(h)) idx.amount = i;
  });
  const rows = [];
  for (const l of lines.slice(hi + 1)) {
    const c = splitCsvLine(l);
    const rec = {};
    for (const k of Object.keys(idx)) rec[k] = c[idx[k]];
    const row = makeRow(rec);
    if (!isJunk(row)) rows.push(row);
  }
  return rows;
}

// Clients sharing one mobile number get one combined message.
export function groupByMobile(rows) {
  const out = [];
  const byMobile = new Map();
  for (const r of rows) {
    if (r.mobile && byMobile.has(r.mobile)) {
      byMobile.get(r.mobile).parts.push(r);
      continue;
    }
    const g = { mobile: r.mobile, parts: [r] };
    out.push(g);
    if (r.mobile) byMobile.set(r.mobile, g);
  }
  return out;
}

export function titleCase(s) {
  return s
    .toLowerCase()
    .replace(/(^|[\s(\/&.-])([a-z])/g, (m, p, c) => p + c.toUpperCase())
    .replace(/\b(Huf|Llp|Pvt|Ltd|Mr|Ms|Mrs)\b/g, (w) => (w === 'Huf' || w === 'Llp' ? w.toUpperCase() : w));
}

export function inr(n) {
  return '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });
}

export function buildMessage(template, entry, firm) {
  const parts = entry.parts.filter((p) => p.include !== false);
  const total = parts.reduce((s, p) => s + p.amount, 0);
  const name = entry.displayName || parts.map((p) => titleCase(p.name)).join(' / ');
  let amount = inr(total);
  if (parts.length > 1) amount += ' (' + parts.map((p) => `${titleCase(p.name)}: ${inr(p.amount)}`).join(', ') + ')';
  // With no firm name set, drop any template line that mentions {firm}.
  if (!firm) template = template.split('\n').filter((l) => !l.includes('{firm}')).join('\n');
  return template
    .replace(/\{name\}/g, name)
    .replace(/\{amount\}/g, amount)
    .replace(/\{group\}/g, titleCase(parts[0]?.group || ''))
    .replace(/\{firm\}/g, firm || '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}
