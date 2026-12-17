/* AuditPrism AI - Stage 2: table extraction, header detection, column mapping, cleaning,
   period coverage, control checks, MIS figures, bank certificate confirmation, converted-source control totals. */
"use strict";

const FIELDS = window.AP_FIELDS;
const UNIT = { "Rs": 1, "Rs thousand": 1e3, "Rs lakh": 1e5, "Rs crore": 1e7 };

// ------------------------------------------------------------------ value cleaning
function hnorm(s) { return String(s ?? "").toLowerCase().replace(/[_\-.()\[\],;:/\\]+/g, " ").replace(/\s+/g, " ").trim(); }
function parseNum(v) {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "number") return isFinite(v) ? v : null;
  let s = String(v).trim();
  if (!s || s === "-" || s === "–") return null;
  let sign = 1;
  const drcr = s.match(/\s*(dr|cr)\.?$/i) || s.match(/^(dr|cr)\.?\s*/i);
  if (drcr) { if (drcr[1].toLowerCase() === "cr") sign = -1; s = s.replace(/\s*(dr|cr)\.?$/i, "").replace(/^(dr|cr)\.?\s*/i, ""); }
  if (/^\(.*\)$/.test(s)) { sign *= -1; s = s.slice(1, -1); }
  if (/-$/.test(s)) { sign *= -1; s = s.slice(0, -1); }
  s = s.replace(/₹|rs\.?|inr/ig, "").replace(/[,\s]/g, "");
  if (/^-/.test(s)) { sign *= -1; s = s.slice(1); }
  if (!/^\d*\.?\d+(e[+-]?\d+)?$/i.test(s)) return null;
  return sign * parseFloat(s);
}
const MON = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12 };
function ymd(y, m, d) {
  if (y < 100) y += 2000;
  if (m < 1 || m > 12 || d < 1 || d > 31 || y < 1990 || y > 2100) return null;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCMonth() !== m - 1) return null;
  return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}
function parseDate(v) {
  if (v === null || v === undefined || v === "") return null;
  if (v instanceof Date) { const d = new Date(v.getTime() + 6 * 3600e3); return ymd(d.getFullYear(), d.getMonth() + 1, d.getDate()); }
  if (typeof v === "number") {
    if (v > 20000 && v < 80000) { const d = new Date(Date.UTC(1899, 11, 30) + Math.round(v) * 864e5); return ymd(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate()); }
    return null;
  }
  const s = String(v).trim();
  let m;
  if ((m = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/))) return ymd(+m[1], +m[2], +m[3]);
  if ((m = s.match(/^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})(\s|$)/))) return ymd(+m[3], +m[2], +m[1]);
  if ((m = s.match(/^(\d{1,2})[-/ ]([A-Za-z]{3,4})[a-z]*[-/ ,]+(\d{2,4})/))) { const mo = MON[m[2].toLowerCase()]; return mo ? ymd(+m[3], mo, +m[1]) : null; }
  if ((m = s.match(/^([A-Za-z]{3,4})[a-z]* (\d{1,2}),? (\d{4})/))) { const mo = MON[m[1].toLowerCase()]; return mo ? ymd(+m[3], mo, +m[2]) : null; }
  return null;
}
function cleanText(v) { if (v instanceof Date) return parseDate(v); return String(v ?? "").replace(/\s+/g, " ").trim(); }

// ------------------------------------------------------------------ CSV
function parseCSV(text, delim) {
  const rows = []; let row = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; }
    else if (c === '"') q = true;
    else if (c === delim) { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += c;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

// ------------------------------------------------------------------ table sources per format
// returns [{name, rows: [[...]], kind:'grid'|'pdf', pdfLines?}]
async function readTables(rec) {
  const buf = await rec.file.arrayBuffer(), ext = rec.ext;
  if (ext === "xlsx" || ext === "xlsm" || ext === "xls") {
    const wb = XLSX.read(buf, { type: "array", cellDates: true, cellFormula: true });
    return wb.SheetNames.map(sn => {
      const ws = wb.Sheets[sn], formulas = new Set();
      const r0 = ws["!ref"] ? XLSX.utils.decode_range(ws["!ref"]).s : { r: 0, c: 0 };
      for (const k of Object.keys(ws)) if (k[0] !== "!" && ws[k] && ws[k].f) { const a = XLSX.utils.decode_cell(k); formulas.add(`${a.r - r0.r},${a.c - r0.c}`); }
      return { name: sn, kind: "grid", formulas, rows: XLSX.utils.sheet_to_json(ws, { header: 1, raw: true, defval: "", blankrows: true }) };
    });
  }
  if (ext === "csv" || ext === "tsv") {
    const txt = new TextDecoder("utf-8").decode(buf).replace(/^﻿/, "");
    const d = detectDelimiter(txt.split(/\r?\n/).filter(l => l.trim()).slice(0, 20));
    return [{ name: "CSV", kind: "grid", rows: parseCSV(txt, d), delim: d }];
  }
  if (ext === "txt") {
    const lines = new TextDecoder("utf-8").decode(buf).split(/\r?\n/);
    const pipeLines = lines.filter(l => (l.match(/\|/g) || []).length >= 4).length;
    if (pipeLines > 5) {
      const rows = lines.map(l => (l.match(/\|/g) || []).length >= 2 ? l.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map(c => c.trim()) : [l.trim()]);
      return [{ name: "Text report", kind: "grid", rows }];
    }
    const d = detectDelimiter(lines.filter(l => l.trim()).slice(0, 20));
    return [{ name: "Text", kind: "grid", rows: lines.map(l => l.split(d)) }];
  }
  if (ext === "pdf") return [await readPdfTable(rec, buf)];
  if (ext === "pptx") return await readPptxTables(buf);
  return [];
}

async function readPdfTable(rec, buf) {
  const pdf = await pdfjsLib.getDocument({ data: new Uint8Array(buf), password: rec.pdfPassword, isEvalSupported: false }).promise;
  const lines = [];
  for (let p = 1; p <= pdf.numPages; p++) {
    const pg = await pdf.getPage(p);
    const tc = await pg.getTextContent();
    const items = tc.items.filter(i => i.str && i.str.trim()).map(i => ({ s: i.str.trim(), x: i.transform[4], y: i.transform[5], w: i.width }));
    items.sort((a, b) => b.y - a.y || a.x - b.x);
    let cur = null;
    for (const it of items) {
      if (!cur || Math.abs(cur.y - it.y) > 2.5) { cur = { page: p, y: it.y, items: [] }; lines.push(cur); }
      cur.items.push(it);
    }
    lines.filter(l => l.page === p).forEach(l => l.items.sort((a, b) => a.x - b.x));
  }
  await pdf.destroy();
  return { name: `PDF (${lines.length} text lines)`, kind: "pdf", pdfLines: lines, rows: lines.map(l => l.items.map(i => i.s)) };
}

async function readPptxTables(buf) {
  const zip = await JSZip.loadAsync(buf);
  const slides = Object.keys(zip.files).filter(n => /^ppt\/slides\/slide\d+\.xml$/.test(n)).sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0]));
  const out = [];
  for (const s of slides) {
    const no = parseInt(s.match(/\d+/)[0]);
    const x = await zip.file(s).async("string");
    const texts = (x.match(/<p:sp>[\s\S]*?<\/p:sp>/g) || []).map(sp => (sp.match(/<a:p>[\s\S]*?<\/a:p>/g) || []).map(p => (p.match(/<a:t>([^<]*)<\/a:t>/g) || []).map(t => t.replace(/<\/?a:t>/g, "")).join("")).filter(Boolean));
    const title = texts.length ? texts[0][0] : "";
    (x.match(/<a:tbl>[\s\S]*?<\/a:tbl>/g) || []).forEach((tbl, ti) => {
      const rows = (tbl.match(/<a:tr[\s>][\s\S]*?<\/a:tr>/g) || []).map(tr => (tr.match(/<a:tc[\s>][\s\S]*?<\/a:tc>/g) || []).map(tc => (tc.match(/<a:t>([^<]*)<\/a:t>/g) || []).map(t => t.replace(/<\/?a:t>/g, "")).join(" ").trim()));
      out.push({ name: `Slide ${no} table ${ti + 1}`, kind: "ppt-table", slide: no, title, rows });
    });
    const rels = zip.file(`ppt/slides/_rels/slide${no}.xml.rels`) ? await zip.file(`ppt/slides/_rels/slide${no}.xml.rels`).async("string") : "";
    for (const m of rels.matchAll(/Target="\.\.\/charts\/(chart\d+\.xml)"/g)) {
      const cx = await zip.file("ppt/charts/" + m[1]).async("string");
      const cats = [...(cx.match(/<c:cat>[\s\S]*?<\/c:cat>/) || [""])[0].matchAll(/<c:v>([^<]*)<\/c:v>/g)].map(v => v[1]);
      const sers = (cx.match(/<c:ser>[\s\S]*?<\/c:ser>/g) || []).map(se => ({
        name: ((se.match(/<c:tx>[\s\S]*?<c:v>([^<]*)<\/c:v>/) || [])[1]) || "Series",
        vals: [...(se.match(/<c:val>[\s\S]*?<\/c:val>/) || [""])[0].matchAll(/<c:v>([^<]*)<\/c:v>/g)].map(v => parseFloat(v[1]))
      }));
      sers.forEach(se => out.push({ name: `Slide ${no} chart`, kind: "ppt-chart", slide: no, title, rows: [["Category", se.name], ...cats.map((c, i) => [c, se.vals[i]])] }));
    }
    const pics = (x.match(/<p:pic>/g) || []).length;
    const bodyText = texts.slice(1).flat();
    out.push({ name: `Slide ${no} text`, kind: "ppt-text", slide: no, title, lines: bodyText, pictures: pics, rows: bodyText.map(t => [t]) });
  }
  return out;
}

// ------------------------------------------------------------------ header detection and mapping
function synMatch(cell, syn) {
  const c = " " + hnorm(cell) + " ", s = " " + hnorm(syn) + " ";
  if (c.trim() === "" || s.trim() === "") return 0;
  if (c === s) return 3;
  if (c.includes(s)) return 2;
  return 0;
}
function headerScore(row, def) {
  let n = 0;
  for (const cell of row) {
    if (cell === null || cell === undefined || String(cell).trim() === "" || typeof cell === "number" || cell instanceof Date) continue;
    if (def.fields.some(f => f.syn.some(s => synMatch(cell, s) === 3))) n += 1;
    else if (def.fields.some(f => f.syn.some(s => synMatch(cell, s) === 2))) n += 0.5;
  }
  return n;
}
function findHeader(rows, def) {
  let best = -1, bestScore = 0;
  for (let i = 0; i < Math.min(rows.length, 60); i++) {
    const sc = headerScore(rows[i] || [], def);
    if (sc > bestScore + 0.01) { best = i; bestScore = sc; }
  }
  return bestScore >= 2 ? best : -1;
}
function autoMap(headers, def) {
  const cands = [];
  def.fields.forEach(f => headers.forEach((h, ci) => {
    let sc = 0;
    f.syn.forEach((s, si) => { const m = synMatch(h, s); if (m) sc = Math.max(sc, m * 10 - si * 0.1); });
    if (sc) cands.push({ f: f.id, ci, sc });
  }));
  cands.sort((a, b) => b.sc - a.sc);
  const map = {}, used = new Set();
  for (const c of cands) if (!(c.f in map) && !used.has(c.ci)) { map[c.f] = c.ci; used.add(c.ci); }
  return map;
}
function needsMet(map, def) { return (def.need || []).every(g => g.some(f => map[f] !== undefined && map[f] !== null && map[f] !== "")); }
function missingNeeds(map, def) { return (def.need || []).filter(g => !g.some(f => map[f] !== undefined && map[f] !== null && map[f] !== "")).map(g => g.map(f => def.fields.find(x => x.id === f).label).join(" or ")); }

// PDF: build a grid from text positions using header item spans as column bands
function pdfGrid(lines, headerIdx) {
  const head = lines[headerIdx].items;
  const cols = head.map(h => ({ x0: h.x, x1: h.x + h.w, name: h.s }));
  const headerKey = head.map(h => h.s).join("|");
  const rows = [], totals = [];
  for (let i = headerIdx + 1; i < lines.length; i++) {
    const ln = lines[i];
    if (ln.items.map(t => t.s).join("|") === headerKey) continue;
    const cells = new Array(cols.length).fill("");
    for (const it of ln.items) {
      let bi = 0, bo = -Infinity;
      cols.forEach((c, ci) => {
        const ov = Math.min(c.x1, it.x + it.w) - Math.max(c.x0, it.x);
        const score = ov > 0 ? ov : -Math.abs((c.x0 + c.x1) / 2 - (it.x + it.w / 2));
        if (score > bo) { bo = score; bi = ci; }
      });
      cells[bi] = cells[bi] ? cells[bi] + " " + it.s : it.s;
    }
    const joined = ln.items.map(t => t.s).join(" ");
    if (/grand total/i.test(joined)) { totals.push({ kind: "grand", cells, line: joined }); continue; }
    if (/page total/i.test(joined)) { totals.push({ kind: "page", cells, line: joined }); continue; }
    rows.push({ cells, page: ln.page, text: joined });
  }
  return { headers: cols.map(c => c.name), rows, totals };
}

// ------------------------------------------------------------------ prepare one file
async function prepareFile(rec, opts = {}) {
  S.prepVersion = (S.prepVersion || 0) + 1;
  const def = FIELDS.types[rec.docType];
  rec.prep = rec.prep || {};
  const P = rec.prep;
  P.error = ""; P.checks = []; P.records = []; P.stats = {}; P.foundTotals = []; P.kind = def ? def.kind : "none";
  if (!def) { P.status = "skip"; return; }
  if (!P.tables || opts.reload) {
    try { P.tables = await readTables(rec); }
    catch (e) { P.error = "Could not read the file: " + (e.message || e); P.status = "error"; return; }
  }
  if (def.kind === "mis" || def.kind === "statement") { delete P.records; return def.kind === "mis" ? prepareMis(rec) : prepareStatement(rec); }
  // choose table (sheet) and header row
  if (P.tableIdx === undefined || P.tableIdx >= P.tables.length) {
    let bestT = 0, bestS = -1;
    P.tables.forEach((t, ti) => { const h = findHeader(t.rows, def); const s = h >= 0 ? headerScore(t.rows[h], def) : 0; if (s > bestS) { bestS = s; bestT = ti; } });
    P.tableIdx = bestT; P.headerRow = undefined;
  }
  const T = P.tables[P.tableIdx];
  if (P.headerRow === undefined) P.headerRow = findHeader(T.rows, def);
  if (P.headerRow < 0) { P.status = "attention"; P.error = "No header row found. Choose the header row number below."; P.headers = []; return; }
  let headers, dataRows, totals = [];
  if (T.kind === "pdf") {
    const g = pdfGrid(T.pdfLines, P.headerRow);
    headers = g.headers; dataRows = g.rows.map(r => ({ cells: r.cells, src: `page ${r.page}` })); totals = g.totals;
  } else {
    headers = (T.rows[P.headerRow] || []).map(h => cleanText(h));
    dataRows = T.rows.slice(P.headerRow + 1).map((r, i) => ({ cells: r, src: `row ${P.headerRow + i + 2}` }));
  }
  P.headers = headers;
  if (!P.map || opts.remap) P.map = autoMap(headers, def);
  cleanRecords(rec, def, dataRows, headers, totals);
}

function cleanRecords(rec, def, dataRows, headers, totals) {
  const P = rec.prep, map = P.map, st = { read: dataRows.length, kept: 0, blank: 0, header: 0, total: 0, issues: {} };
  const headerKey = headers.map(hnorm).join("|");
  const textFields = def.fields.filter(f => f.type === "text" && map[f.id] !== undefined);
  const recs = [];
  for (const dr of dataRows) {
    const cells = dr.cells || [];
    if (cells.every(c => c === "" || c === null || c === undefined || String(c).trim() === "")) { st.blank++; continue; }
    if (cells.map(hnorm).join("|") === headerKey) { st.header++; continue; }
    if (/^[-=\s|*]+$/.test(cells.join(""))) { st.blank++; continue; }
    const o = { _src: dr.src }, rowIssues = [];
    for (const f of def.fields) {
      const ci = map[f.id];
      if (ci === undefined || ci === null || ci === "") continue;
      const raw = cells[ci];
      let v;
      if (f.type === "number") v = parseNum(raw);
      else if (f.type === "date") v = parseDate(raw);
      else v = cleanText(raw);
      if ((f.type !== "text") && v === null && raw !== "" && raw !== null && raw !== undefined && String(raw).trim() !== "") rowIssues.push([f.id, raw]);
      o[f.id] = v;
    }
    // drop total / sub-total lines (no date where a date is expected, and wording says total)
    const words = cells.filter(c => typeof c === "string").join(" ");
    if (/(^|\s|\*)(grand total|sub ?total|page total|total)\b/i.test(words) && (def.periodField ? !o[def.periodField] : true) && !/opening/i.test(words)) {
      st.total++; (P.foundTotals = P.foundTotals || []).push({ cells, line: words.trim(), src: dr.src }); continue;
    }
    // every required group must have a value in this row (drops titles, footers, section headings)
    const has = f => map[f] !== undefined && o[f] !== null && o[f] !== undefined && o[f] !== "";
    if (!(def.need || []).every(g => g.some(has))) { st.blank++; continue; }
    for (const [fid, raw] of rowIssues) {
      (st.issues[fid] = st.issues[fid] || { n: 0, sample: [] }).n++;
      if (st.issues[fid].sample.length < 3) st.issues[fid].sample.push(String(raw).slice(0, 30));
    }
    derive(rec.docType, o);
    recs.push(o);
  }
  // re-count issues only on kept rows is not needed: issues counted before total filtering are removed below
  st.kept = recs.length;
  P.records = recs; P.stats = st; P.pdfTotals = totals;
  runChecks(rec, def);
}

function derive(type, o) {
  const sub = (a, b) => (a || 0) - (b || 0);
  if (type === "gl_dump") {
    if ((o.amount === undefined || o.amount === null) && (o.debit !== undefined || o.credit !== undefined)) o.amount = sub(o.debit, o.credit);
    if (!o.account && o.account_name) { const m = String(o.account_name).match(/\((\d{4,})\)\s*$/); if (m) { o.account = m[1]; o.account_name = o.account_name.replace(/\s*\(\d{4,}\)\s*$/, ""); } }
    if (!o.party) o.party = o.vendor || o.customer || "";
  }
  if (type === "trial_balance") {
    if ((o.opening === undefined || o.opening === null) && (o.opening_dr !== undefined || o.opening_cr !== undefined)) o.opening = sub(o.opening_dr, o.opening_cr);
    if ((o.closing === undefined || o.closing === null) && (o.closing_dr !== undefined || o.closing_cr !== undefined)) o.closing = sub(o.closing_dr, o.closing_cr);
  }
  if (type === "purchase_register" || type === "sales_register") {
    if ((o.gst === undefined || o.gst === null) && (o.cgst != null || o.sgst != null || o.igst != null)) o.gst = (o.cgst || 0) + (o.sgst || 0) + (o.igst || 0);
    if ((o.total === undefined || o.total === null) && o.taxable != null) o.total = o.taxable + (o.gst || 0);
  }
  if (type === "sales_register") o.is_credit_note = /credit/i.test(o.voucher_type || "") || (o.total || 0) < 0;
  if (type === "creditors_ledger" || type === "debtors_ledger") {
    if (o.balance != null && o.drcr) o.balance_signed = /cr/i.test(o.drcr) ? -Math.abs(o.balance) : Math.abs(o.balance);
  }
  if (type === "bank_certificate" && o.balance != null && o.drcr) o.balance_signed = /dr/i.test(o.drcr) ? -Math.abs(o.balance) : Math.abs(o.balance);
}

// ------------------------------------------------------------------ checks
const fmtAmt = n => (n === null || n === undefined || isNaN(n)) ? "–" : (Math.abs(n) < 0.005 ? 0 : Number(n)).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
function addCheck(P, level, name, detail) { P.checks.push({ level, name, detail }); }
function monthsBetween(a, b) { const out = []; let [y, m] = a.split("-").map(Number); const [yb, mb] = b.split("-").map(Number); while (y < yb || (y === yb && m <= mb)) { out.push(`${y}-${String(m).padStart(2, "0")}`); m++; if (m > 12) { m = 1; y++; } } return out; }

function runChecks(rec, def) {
  const P = rec.prep, R = P.records, st = P.stats, map = P.map;
  const miss = missingNeeds(map, def);
  if (miss.length) addCheck(P, "fail", "Required columns", "Not mapped: " + miss.join("; "));
  else addCheck(P, "pass", "Required columns", "All required fields are mapped.");
  const issues = Object.entries(st.issues).filter(([k]) => k !== "_");
  if (issues.length) addCheck(P, "warn", "Values that could not be read", issues.map(([f, v]) => `${def.fields.find(x => x.id === f).label}: ${v.n} (e.g. ${v.sample.join(", ")})`).join("; "));
  else if (R.length) addCheck(P, "pass", "Values read", `All numbers and dates in ${R.length.toLocaleString("en-IN")} rows were read.`);
  // period coverage
  const pf = def.periodField;
  P.period = null;
  if (pf && map[pf] !== undefined && R.length) {
    const ds = R.map(r => r[pf]).filter(Boolean).sort();
    if (ds.length) {
      const from = S.eng.periodFrom, to = S.eng.periodTo;
      const first = ds[0], last = ds[ds.length - 1];
      const before = from ? ds.filter(d => d < from).length : 0, after = to ? ds.filter(d => d > to).length : 0;
      const inMonths = new Set(ds.filter(d => (!from || d >= from) && (!to || d <= to)).map(d => d.slice(0, 7)));
      const expMonths = from && to ? monthsBetween(from.slice(0, 7), to.slice(0, 7)) : [];
      const gaps = expMonths.filter(m => !inMonths.has(m));
      P.period = { first, last, before, after, gaps, n: ds.length };
      const fmt = d => fmtDate(d);
      if (!from || !to) addCheck(P, "warn", "Period coverage", `Data runs ${fmt(first)} to ${fmt(last)}. Set the engagement period to check coverage.`);
      else {
        let lvl = "pass", parts = [`Data runs ${fmt(first)} to ${fmt(last)}.`];
        if (gaps.length) { lvl = "warn"; parts.push(`No entries in ${gaps.length} month(s) of the period: ${gaps.map(m => new Date(m + "-01T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "numeric" })).join(", ")}.`); }
        if (first > from && !gaps.length) { lvl = "warn"; parts.push(`Starts after the period start.`); }
        if (before) { lvl = "warn"; parts.push(`${before} row(s) before the period start.`); }
        if (after) parts.push(`${after} row(s) after the period end are treated as subsequent period (used for cut-off and bank reconciliation tests).`);
        if (!gaps.length && !before && last >= to.slice(0, 7)) parts.unshift("Covers the full engagement period.");
        addCheck(P, lvl, "Period coverage", parts.join(" "));
      }
    }
  }
  const sum = f => R.reduce((a, r) => a + (r[f] || 0), 0);
  const t = rec.docType;
  P.totals = {};
  if (t === "gl_dump") {
    const dr = R.reduce((a, r) => a + Math.max(r.amount || 0, 0), 0), cr = R.reduce((a, r) => a + Math.max(-(r.amount || 0), 0), 0);
    P.totals = { "Total debits": dr, "Total credits": cr, "Entries": R.length, "Documents": new Set(R.map(r => r.doc_no)).size };
    addCheck(P, Math.abs(dr - cr) < 1 ? "pass" : "fail", "Debits equal credits", `Debits ${fmtAmt(dr)}, credits ${fmtAmt(cr)}, difference ${fmtAmt(dr - cr)}.`);
  }
  if (t === "trial_balance") {
    const net = sum("closing"), dr = R.reduce((a, r) => a + Math.max(r.closing || 0, 0), 0);
    P.totals = { "Accounts": R.length, "Closing debit balances": dr, "Closing credit balances": dr - net };
    addCheck(P, Math.abs(net) < 1 ? "pass" : "fail", "Trial balance agrees", `Closing debits ${fmtAmt(dr)} and credits ${fmtAmt(dr - net)}; difference ${fmtAmt(net)}.`);
  }
  if (t === "purchase_register" || t === "sales_register") {
    P.totals = { "Rows": R.length, "Taxable value": sum("taxable"), "GST": sum("gst"), "Total": sum("total") };
  }
  if (t === "bank_statement" || t === "bank_book") {
    const inF = t === "bank_statement" ? "deposit" : "receipts", outF = t === "bank_statement" ? "withdrawal" : "payments";
    P.totals = { "Rows": R.length, [t === "bank_statement" ? "Deposits" : "Receipts"]: sum(inF), [t === "bank_statement" ? "Withdrawals" : "Payments"]: sum(outF) };
    if (map.balance !== undefined) {
      let breaks = 0, prev = null, firstBreak = "";
      for (const r of R) {
        if (r.balance === null || r.balance === undefined) continue;
        if (prev !== null) { const exp = prev + (r[inF] || 0) - (r[outF] || 0); if (Math.abs(exp - r.balance) > 0.5) { breaks++; if (!firstBreak) firstBreak = r._src; } }
        else P.totals["Opening (derived)"] = r.balance - (r[inF] || 0) + (r[outF] || 0);
        prev = r.balance;
      }
      P.totals["Closing balance"] = prev;
      addCheck(P, breaks ? "warn" : "pass", "Running balance continuity", breaks ? `${breaks} row(s) where the balance does not follow from the previous row (first at ${firstBreak}). Rows may be missing or out of order.` : "Every balance follows from the previous row: no rows missing.");
    }
  }
  if ((t === "creditors_ledger" || t === "debtors_ledger") && map.balance !== undefined) {
    let breaks = 0, prevParty = null, prev = null;
    const sign = t === "creditors_ledger" ? -1 : 1;
    for (const r of R) {
      const party = r.party_code || r.party_name;
      if (party !== prevParty) { prevParty = party; prev = r.balance_signed ?? null; continue; }
      if (prev !== null && r.balance_signed != null) { const exp = prev + (r.debit || 0) - (r.credit || 0); if (Math.abs(exp - r.balance_signed) > 0.5) breaks++; }
      prev = r.balance_signed ?? prev;
    }
    const closing = {}; R.forEach(r => { closing[r.party_code || r.party_name] = r.balance_signed; });
    const tot = Object.values(closing).reduce((a, b) => a + (b || 0), 0);
    P.totals = { "Parties": Object.keys(closing).length, "Rows": R.length, "Total closing balance": sign * tot };
    addCheck(P, breaks ? "warn" : "pass", "Running balance continuity", breaks ? `${breaks} row(s) where a party's balance does not follow from its previous row.` : "Each party's running balance follows row by row.");
  }
  if (t === "stock_ledger") P.totals = { "Rows": R.length, "Items": new Set(R.map(r => r.item_code)).size, "Qty in": sum("qty_in"), "Qty out": sum("qty_out") };
  if (t === "physical_verification") P.totals = { "Items counted": R.length };
  if (t === "vendor_master") P.totals = { "Vendors": R.length };
  if (t === "employee_master") P.totals = { "Employees": R.length };
  if (t === "balance_confirmations") P.totals = { "Parties": R.length, "Received": R.filter(r => /receiv/i.test(r.status || "")).length };
  if (t === "brs") P.totals = { "Lines": R.length };
  // printed totals in PDFs
  if (rec.ext === "pdf" && P.pdfTotals && P.pdfTotals.length) {
    const g = P.pdfTotals.filter(x => x.kind === "grand").pop();
    if (g) {
      const res = [];
      def.fields.filter(f => f.type === "number" && map[f.id] !== undefined).forEach(f => {
        const printed = parseNum(g.cells[map[f.id]]);
        if (printed !== null) res.push({ f: f.label, printed, got: sum(f.id) });
      });
      const bad = res.filter(r => Math.abs(r.printed - r.got) > 1);
      if (res.length) addCheck(P, bad.length ? "fail" : "pass", "Printed grand total vs rows read", res.map(r => `${r.f}: printed ${fmtAmt(r.printed)}, rows read ${fmtAmt(r.got)}`).join("; ") + (bad.length ? ". Some rows were not read: check the file." : ". Every row was read."));
    }
  }
  if (rec.ext === "pdf" && t === "bank_statement") {
    const T = P.tables[P.tableIdx]; const all = T.pdfLines.map(l => l.items.map(i => i.s).join(" ")).join("\n");
    const ob = all.match(/opening balance[^0-9]*([\d,]+\.\d{2})/i), cb = all.match(/closing balance[^0-9]*?(\d{2}-\d{2}-\d{4})?[^0-9]*([\d,]+\.\d{2})/i);
    if (ob && cb && P.totals["Closing balance"] !== undefined) {
      const o = parseNum(ob[1]), c = parseNum(cb[2]);
      const calc = o + (P.totals.Deposits || 0) - (P.totals.Withdrawals || 0);
      addCheck(P, Math.abs(calc - c) < 1 ? "pass" : "fail", "Printed opening and closing balances", `Opening ${fmtAmt(o)} + deposits − withdrawals = ${fmtAmt(calc)}; printed closing ${fmtAmt(c)}.`);
    }
  }
  P.status = P.checks.some(c => c.level === "fail") ? "attention" : P.checks.some(c => c.level === "warn") ? "warn" : "ok";
}

// ------------------------------------------------------------------ statements (financial statements, converted sources)
function detectUnit(text) {
  const s = String(text || "").toLowerCase();
  if (/crore|\bcr\b/.test(s) && !/dr\s*\/\s*cr/.test(s)) return "Rs crore";
  if (/lakh|lac/.test(s)) return "Rs lakh";
  if (/thousand|'000|000s/.test(s)) return "Rs thousand";
  return "Rs";
}
function prepareStatement(rec) {
  const P = rec.prep; P.items = []; P.headings = {};
  P.tables.forEach((T, ti) => {
    const rowsI = T.rows.map((r, i) => ({ r, i })).filter(x => x.r && x.r.some(c => String(c ?? "").trim() !== ""));
    if (!rowsI.length) return;
    const rows = rowsI.map(x => x.r);
    // header row: first row with 2+ text cells followed by rows containing numbers
    let h = rows.findIndex((r, i) => r.filter(c => typeof c === "string" && c.trim()).length >= 2 && rows.slice(i + 1, i + 4).some(rr => rr.some(c => parseNum(c) !== null)));
    if (h < 0) return;
    const headers = rows[h].map(cleanText);
    const titleText = rows.slice(0, h).flat().join(" ") + " " + headers.join(" ");
    const bodyI = rowsI.slice(h + 1), body = bodyI.map(x => x.r);
    const ncol = Math.max(...body.map(r => r.length));
    let labelCol = 0, valueCols = [];
    for (let c = 0; c < ncol; c++) {
      const vals = body.map(r => r[c]).filter(v => String(v ?? "").trim() !== "");
      const nums = vals.filter(v => parseNum(v) !== null && !/%/.test(String(v))).length;
      if (vals.length && nums / vals.length >= 0.6 && !/note|\bsr\b|%|account|code/.test(hnorm(headers[c] || ""))) valueCols.push(c);
    }
    let bestText = -1;
    for (let c = 0; c < ncol; c++) { if (valueCols.includes(c)) continue; const t = body.filter(r => typeof r[c] === "string" && r[c].trim().length > 2).length; if (t > bestText) { bestText = t; labelCol = c; } }
    if (!valueCols.length) return;
    const unit = P.units && P.units[ti] ? P.units[ti] : detectUnit(titleText + " " + headers.join(" "));
    P.headings[ti] = [];
    bodyI.forEach(({ r, i }, k) => {
      const label = cleanText(r[labelCol]);
      const v = parseNum(r[valueCols[0]]);
      if (label && v === null) { P.headings[ti].push(i); return; }
      if (!label || v === null) return;
      P.items.push({ table: T.name, ti, row: i, col: valueCols[0], label, column: headers[valueCols[0]] || "Value", value: v, unit, inr: v * UNIT[unit],
        prev: valueCols[1] !== undefined ? parseNum(r[valueCols[1]]) : null, prevCol: valueCols[1], isFormula: T.formulas ? T.formulas.has(`${i},${valueCols[0]}`) : null,
        prevIsFormula: T.formulas && valueCols[1] !== undefined ? T.formulas.has(`${i},${valueCols[1]}`) : null, _src: `${T.name} row ${i + 1}` });
    });
    (P.tableUnits = P.tableUnits || {})[ti] = unit;
  });
  P.checks = [];
  if (!P.items.length) { addCheck(P, "fail", "Figures", "No label-and-amount rows found."); P.status = "attention"; return; }
  addCheck(P, "pass", "Figures read", `${P.items.length} figures read from ${new Set(P.items.map(i => i.table)).size} table(s). Units: ${[...new Set(Object.values(P.tableUnits))].join(", ")}.`);
  if (rec.docType === "financial_statements") {
    const ta = P.items.find(i => /^total assets$/i.test(i.label)), tl = P.items.find(i => /^total equity and liabilities$/i.test(i.label));
    if (ta && tl) addCheck(P, Math.abs(ta.value - tl.value) < 0.02 ? "pass" : "fail", "Balance sheet balances", `Total assets ${fmtAmt(ta.value)} vs total equity and liabilities ${fmtAmt(tl.value)} (${ta.unit}).`);
  }
  if (rec.docType === "converted_source") {
    const C = rec.conv = rec.conv || {};
    const items = P.items, totalRow = items.find(i => /total/i.test(i.label));
    const detail = items.filter(i => !/total/i.test(i.label));
    const sumDetail = detail.reduce((a, i) => a + i.value, 0);
    P.totals = { "Rows (excluding total)": detail.length, "Sum of rows": sumDetail };
    if (totalRow) addCheck(P, Math.abs(totalRow.value - sumDetail) < 0.02 ? "pass" : "fail", "Rows add up to the total row", `Sum ${fmtAmt(sumDetail)} vs total row ${fmtAmt(totalRow.value)}.`);
    if (!C.source) addCheck(P, "warn", "Original file", "Link the original file this table was converted from.");
    else addCheck(P, "pass", "Original file", `Converted from ${C.source}` + (C.slide ? `, ${C.slide}` : "") + ".");
    if (C.ctlTotal === undefined || C.ctlTotal === "" || C.ctlTotal === null) addCheck(P, "warn", "Control totals", "Key the total and number of rows from the original to complete the control-total check.");
    else {
      const okT = Math.abs(Number(C.ctlTotal) - (totalRow ? totalRow.value : sumDetail)) < 0.02, okN = C.ctlRows === undefined || C.ctlRows === "" || Number(C.ctlRows) === detail.length;
      addCheck(P, okT && okN ? "pass" : "fail", "Control totals vs original", `Total per original ${fmtAmt(Number(C.ctlTotal))} vs converted ${fmtAmt(totalRow ? totalRow.value : sumDetail)}; rows per original ${C.ctlRows || "–"} vs converted ${detail.length}.` + (okT && okN ? " Conversion accepted." : " Findings based on this source will carry a stronger caveat."));
      C.result = okT && okN ? "accepted" : "mismatch";
    }
  }
  P.status = P.checks.some(c => c.level === "fail") ? "attention" : P.checks.some(c => c.level === "warn") ? "warn" : "ok";
}

// ------------------------------------------------------------------ MIS presentation
function prepareMis(rec) {
  const P = rec.prep; P.items = []; P.checks = []; P.pictureSlides = [];
  for (const T of P.tables) {
    const unit = (P.units && P.units[T.name]) || detectUnit(T.title);
    if (T.kind === "ppt-table") {
      const rows = T.rows; const hdr = rows[0] || [];
      rows.slice(1).forEach((r, i) => {
        for (let c = 1; c < r.length; c++) {
          const v = parseNum(r[c]);
          if (r[0] && v !== null && !/%/.test(r[c])) P.items.push({ slide: T.slide, source: "Table", table: T.name, title: T.title, label: r[0], column: hdr[c] || "", value: v, unit, inr: v * UNIT[unit] });
        }
      });
    } else if (T.kind === "ppt-chart") {
      T.rows.slice(1).forEach(r => { if (r[1] !== undefined && !isNaN(r[1])) P.items.push({ slide: T.slide, source: "Chart", table: T.name, title: T.title, label: r[0], column: T.rows[0][1], value: r[1], unit, inr: r[1] * UNIT[unit] }); });
    } else if (T.kind === "ppt-text") {
      if (T.pictures) P.pictureSlides.push({ slide: T.slide, title: T.title, n: T.pictures });
      (T.lines || []).forEach(line => {
        const m = line.match(/^[•\-\s]*([A-Za-z][A-Za-z &/()-]{2,40}):\s*(?:Rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(Cr|crore|lakh|L)?/i);
        if (m) {
          const isDays = /^\s*days/i.test(line.slice(line.indexOf(m[2]) + m[2].length));
          const u = isDays ? "days" : /cr/i.test(m[3] || "") ? "Rs crore" : /l/i.test(m[3] || "") ? "Rs lakh" : "Rs";
          const v = parseNum(m[2]); P.items.push({ slide: T.slide, source: "Text", table: T.name, title: T.title, label: m[1].trim(), column: "", value: v, unit: u, inr: isDays ? null : v * UNIT[u] });
        }
      });
    }
  }
  if (P.items.length) addCheck(P, "pass", "Figures read", `${P.items.length} figures read from ${new Set(P.items.map(i => i.slide)).size} slide(s): tables, charts and text.`);
  else addCheck(P, "fail", "Figures read", "No figures found in tables, charts or text.");
  P.pictureSlides.forEach(ps => {
    const conv = S.files.find(f => f.docType === "converted_source" && f.conv && f.conv.source === rec.name && (!f.conv.slide || f.conv.slide === `slide ${ps.slide}`));
    addCheck(P, conv ? "pass" : "warn", `Slide ${ps.slide}: picture`, conv ? `Converted source linked: ${conv.name}.` : `"${ps.title}" contains ${ps.n} picture(s) that cannot be read. If it is a table, convert it outside the app and add it as a converted source.`);
  });
  if (!rec.misConfirmed) addCheck(P, "warn", "Your confirmation", "Check the extracted figures against the deck and confirm them.");
  else addCheck(P, "pass", "Your confirmation", `Figures confirmed by ${S.eng.preparedBy || "user"} on ${fmtTime(rec.misConfirmed)}.`);
  P.status = P.checks.some(c => c.level === "fail") ? "attention" : P.checks.some(c => c.level === "warn") ? "warn" : "ok";
}
