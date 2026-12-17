/* AuditPrism AI - Stage 2 screen: Data preparation */
"use strict";
const CONV_TOOLS = ["Excel – Data from Picture", "Google Lens / phone text capture", "PDF converter (Adobe or similar)", "Typed in manually by staff", "Other OCR software"];

S.savedPrep = S.savedPrep || {};   // hash -> saved mapping choices (from a loaded session)
const FORMAT_PREF = { xlsx: 1, xlsm: 1, xls: 2, csv: 2, txt: 3, pdf: 4, pptx: 5, docx: 6 };
const LEVEL_PILL = { pass: ["g", "Pass"], warn: ["a", "Check"], fail: ["r", "Fix"], info: ["b", "Info"] };
const PREP_PILL = { ok: ["g", "Ready"], warn: ["a", "Ready – check notes"], attention: ["r", "Needs your attention"], error: ["r", "Error"], skip: ["n", "Not analysed in v1"] };
let openCard = null;

function activeFiles() {
  return S.files.filter(f => !["unknown", "ignore"].includes(f.docType) && !["unsupported", "duplicate", "ignored", "error", "scanned"].includes(f.status) && !(f.status === "password" && f.pdfLocked));
}
function sourceGroups() {
  const g = {};
  activeFiles().forEach(f => { if (FIELDS.types[f.docType]) (g[f.docType] = g[f.docType] || []).push(f); });
  return Object.entries(g).filter(([, fs]) => fs.length > 1);
}
function applyDefaultSourceChoice() {
  S.sourceChoice = S.sourceChoice || {};
  for (const [dt, fs] of sourceGroups()) {
    if (S.sourceChoice[dt] && (S.sourceChoice[dt] === "all" || fs.some(f => f.hash === S.sourceChoice[dt]))) continue;
    const best = fs.slice().sort((a, b) => (FORMAT_PREF[a.ext] || 9) - (FORMAT_PREF[b.ext] || 9))[0];
    S.sourceChoice[dt] = best.hash;
    S.sourceAuto = S.sourceAuto || {}; S.sourceAuto[dt] = true;
  }
  activeFiles().forEach(f => { const c = S.sourceChoice[f.docType]; f.excluded = !!(c && c !== "all" && c !== f.hash); });
}
function usedFiles() { return activeFiles().filter(f => !f.excluded); }

async function prepareAll(force) {
  applyDefaultSourceChoice();
  const todo = usedFiles().filter(f => FIELDS.types[f.docType] && (force || !f.prep || f.prep.docType !== f.docType || f.prep.hash !== f.hash));
  const lbl = $("#mapProgress");
  let k = 0;
  for (const f of todo) {
    if (lbl) lbl.textContent = `Preparing ${f.name} (${++k} of ${todo.length})…`;
    await new Promise(r => setTimeout(r, 0));
    const saved = S.savedPrep[f.hash];
    if (!f.prep || f.prep.docType !== f.docType || f.prep.hash !== f.hash) {
      f.prep = { docType: f.docType, hash: f.hash };
      if (saved && saved.docType === f.docType) Object.assign(f.prep, { tableIdx: saved.tableIdx, headerRow: saved.headerRow, map: saved.map, units: saved.units, confirmed: saved.confirmed });
      if (saved) { if (saved.conv) f.conv = saved.conv; if (saved.misConfirmed) f.misConfirmed = saved.misConfirmed; if (saved.certEdits) f.certEdits = saved.certEdits; }
    }
    try { await prepareFile(f, {}); applyCertEdits(f); }
    catch (e) { f.prep.status = "error"; f.prep.error = String(e.message || e); f.prep.checks = []; }
  }
  // MIS depends on converted sources being prepared first
  usedFiles().filter(f => f.docType === "mis_presentation" && f.prep && f.prep.tables).forEach(f => prepareMis(f));
  if (lbl) lbl.textContent = todo.length ? `Prepared ${todo.length} file(s).` : "";
  if (todo.length) logEvent("Data prepared", todo.map(f => `${f.name}: ${f.prep.records ? f.prep.records.length + " rows" : (f.prep.items || []).length + " figures"}`).join("; "));
}
function applyCertEdits(f) {
  if (f.docType !== "bank_certificate" || !f.certEdits || !f.prep.records) return;
  f.prep.records.forEach((r, i) => { const e = f.certEdits[i]; if (e) { if (e.balance !== undefined) r.balance = e.balance; if (e.drcr !== undefined) r.drcr = e.drcr; derive("bank_certificate", r); } });
}

function fmtCell(v, type) {
  if (v === null || v === undefined || v === "") return "";
  if (type === "number") return fmtAmt(v);
  if (type === "date") return fmtDate(v);
  return esc(String(v).slice(0, 40));
}

async function renderMapping(force) {
  const v = $("#view-mapping");
  if (!S.files.length) { v.innerHTML = `<h2>Data preparation</h2><p class="lead">Add files on the Files received page first.</p>`; return; }
  v.innerHTML = `<h2>Data preparation</h2><p class="lead">Preparing the data…</p><div class="note" id="mapProgress"></div>`;
  await prepareAll(force);
  drawMapping();
}

function drawMapping() {
  const v = $("#view-mapping");
  const used = usedFiles(), groups = sourceGroups();
  const ready = used.filter(f => f.prep && ["ok", "warn"].includes(f.prep.status)).length;
  const attn = used.filter(f => f.prep && ["attention", "error"].includes(f.prep.status)).length;
  const rows = used.reduce((a, f) => a + (f.prep && f.prep.records ? f.prep.records.length : 0), 0);
  const v2 = activeFiles().filter(f => !FIELDS.types[f.docType]);
  const order = S.config.profiles.map(p => p.id);
  used.sort((a, b) => order.indexOf(a.docType) - order.indexOf(b.docType) || a.name.localeCompare(b.name));
  v.innerHTML = `
  <h2>Data preparation</h2>
  <p class="lead"><b>Match columns → clean values → check completeness → confirm.</b> Each file's columns are matched to the fields the tests use, values are cleaned (Indian number formats, Dr/Cr, brackets, trailing minus, date styles), total and heading rows are removed, and dates are checked against the engagement period. Open each file, check the mapping and confirm it.</p>
  <div class="stats">
    <div class="stat"><div class="n">${used.length}</div><div class="l">Files used for analysis</div></div>
    <div class="stat"><div class="n" style="color:var(--green)">${ready}</div><div class="l">Ready</div></div>
    <div class="stat"><div class="n" style="color:${attn ? "var(--red)" : "var(--green)"}">${attn}</div><div class="l">Need your attention</div></div>
    <div class="stat"><div class="n">${rows.toLocaleString("en-IN")}</div><div class="l">Clean rows available</div></div>
    <div class="stat"><div class="n">${used.filter(f => f.prep && f.prep.confirmed).length} / ${used.length}</div><div class="l">Mappings confirmed by you</div></div>
  </div>
  ${groups.length ? `<div class="card"><h3>More than one file for the same document</h3>
    <p class="note" style="margin:-6px 0 10px">Using two copies of the same data would double-count it. Choose the file to use for each document; choose "Use all" only if the files cover different periods or bank accounts.</p>
    ${groups.map(([dt, fs]) => `<div style="margin-bottom:12px"><b>${esc(docName(dt))}</b>${S.sourceAuto && S.sourceAuto[dt] ? ` <span class="pill b">Chosen automatically – please confirm</span>` : ""}
      ${fs.map(f => `<label class="row" style="margin:6px 0 0 4px;gap:8px"><input type="radio" name="src_${dt}" value="${f.hash}" ${S.sourceChoice[dt] === f.hash ? "checked" : ""}>${esc(f.name)} <span class="note" style="margin:0">${esc(SUPPORTED[f.ext] || f.ext)} · ${esc(f.info || "")}</span></label>`).join("")}
      <label class="row" style="margin:6px 0 0 4px;gap:8px"><input type="radio" name="src_${dt}" value="all" ${S.sourceChoice[dt] === "all" ? "checked" : ""}>Use all (different periods or accounts)</label></div>`).join("")}
  </div>` : ""}
  ${v2.length ? `<div class="warnbox">${v2.map(f => esc(f.name)).join(", ")}: recognised as ${[...new Set(v2.map(f => docName(f.docType)))].join(", ")}, analysed in v2.</div>` : ""}
  <div class="row" style="margin:6px 0 10px"><b>Files</b><span class="spacer"></span>
    <button class="btn ghost small" id="btnConfirmAll">Confirm all ready files</button>
    <button class="btn ghost small" id="btnReprep">Re-prepare all</button></div>
  ${used.map(cardHtml).join("")}
  <div class="row" style="margin-top:16px"><span class="note">Next: Stages 3–7 run the tests on these clean rows.</span><span class="spacer"></span></div>`;
  groups.forEach(([dt]) => v.querySelectorAll(`input[name="src_${dt}"]`).forEach(r => r.onchange = async () => {
    S.sourceChoice[dt] = r.value; if (S.sourceAuto) delete S.sourceAuto[dt];
    logEvent("Source file chosen", `${docName(dt)}: ${r.value === "all" ? "use all files" : S.files.find(f => f.hash === r.value).name}`);
    await renderMapping();
  }));
  $("#btnReprep").onclick = async () => { usedFiles().forEach(f => { if (f.prep) { f.prep.hash = null; } }); await renderMapping(true); };
  $("#btnConfirmAll").onclick = () => {
    const ok = usedFiles().filter(f => f.prep && f.prep.status === "ok" && !f.prep.confirmed && f.docType !== "mis_presentation");
    ok.forEach(f => f.prep.confirmed = nowIso());
    if (ok.length) logEvent("Mappings confirmed", ok.map(f => f.name).join("; "));
    toast(ok.length ? `${ok.length} mapping(s) confirmed. Files with notes or issues need individual review.` : "No unconfirmed files without notes.");
    drawMapping();
  };
  v.querySelectorAll("[data-card]").forEach(h => h.onclick = () => { openCard = openCard === h.dataset.card ? null : h.dataset.card; drawMapping(); if (openCard) setTimeout(() => { const el = document.getElementById("card-" + openCard); el && el.scrollIntoView({ block: "start" }); window.scrollBy(0, -80); }, 0); });
  bindCard(v);
  updateNav();
}

function shortPeriod(P) {
  if (!P.period) return "";
  const f = d => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "2-digit" });
  return `${f(P.period.first)} – ${f(P.period.last)}`;
}

function cardHtml(f) {
  const P = f.prep || {}, def = FIELDS.types[f.docType];
  const [pc, pl] = PREP_PILL[P.status] || ["n", "Not prepared"];
  const n = P.records ? `${P.records.length.toLocaleString("en-IN")} rows` : P.items ? `${P.items.length} figures` : "";
  const open = openCard === f.hash;
  return `<div class="card" id="card-${f.hash}" style="padding:0">
    <div class="row" data-card="${f.hash}" style="padding:13px 16px;cursor:pointer">
      <span style="width:16px;color:var(--muted)">${open ? "▾" : "▸"}</span>
      <div style="min-width:230px"><b>${esc(docName(f.docType))}</b><div class="fpath">${esc(f.name)}</div></div>
      <span class="note" style="margin:0;min-width:110px">${n}</span>
      <span class="note" style="margin:0;min-width:150px">${shortPeriod(P)}</span>
      <span class="spacer"></span>
      ${P.confirmed ? `<span class="pill b">Confirmed</span>` : ""}
      ${f.docType === "mis_presentation" && f.misConfirmed ? `<span class="pill b">Figures confirmed</span>` : ""}
      <span class="pill ${pc}">${pl}</span>
    </div>
    ${open ? `<div style="border-top:1px solid var(--line);padding:14px 16px">${def.kind === "table" ? tableCardBody(f) : def.kind === "mis" ? misCardBody(f) : statementCardBody(f)}</div>` : ""}
  </div>`;
}

function checksHtml(P) {
  return `<table class="t" style="margin:4px 0 14px"><tbody>${(P.checks || []).map(c => `<tr><td style="width:70px"><span class="pill ${LEVEL_PILL[c.level][0]}">${LEVEL_PILL[c.level][1]}</span></td><td style="width:220px"><b>${esc(c.name)}</b></td><td>${esc(c.detail)}</td></tr>`).join("")}</tbody></table>`;
}
function totalsHtml(P) {
  const t = P.totals || {};
  if (!Object.keys(t).length) return "";
  return `<div class="stats" style="margin:4px 0 14px">${Object.entries(t).map(([k, v]) => `<div class="stat"><div class="n" style="font-size:16px">${typeof v === "number" ? (Number.isInteger(v) && Math.abs(v) < 1e6 && !/balance|value|total|gst|debit|credit|deposit|withdraw|receipt|payment/i.test(k) ? v.toLocaleString("en-IN") : fmtAmt(v)) : esc(v)}</div><div class="l">${esc(k)}</div></div>`).join("")}</div>`;
}

function tableCardBody(f) {
  const P = f.prep, def = FIELDS.types[f.docType];
  if (P.error && !P.headers) return `<div class="warnbox">${esc(P.error)}</div>`;
  const T = P.tables[P.tableIdx];
  const colOpts = (P.headers || []).map((h, i) => [i, h || `(column ${i + 1})`]);
  const samples = fid => (P.records || []).map(r => r[fid]).filter(x => x !== null && x !== undefined && x !== "").slice(0, 3).map(x => fmtCell(x, def.fields.find(z => z.id === fid).type)).join(" · ");
  const reqSet = new Set((def.need || []).flat());
  const st = P.stats || {};
  const shown = def.fields.filter(fl => P.map[fl.id] !== undefined || reqSet.has(fl.id));
  const preview = (P.records || []).slice(0, 6);
  return `
  ${P.tables.length > 1 ? `<label class="f" style="max-width:380px;margin-bottom:10px">Sheet / table<select data-sheet="${f.hash}">${P.tables.map((t, i) => `<option value="${i}" ${i === P.tableIdx ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></label>` : ""}
  <div class="row" style="margin-bottom:12px"><label class="f" style="flex-direction:row;align-items:center;gap:8px">Header is on ${T.kind === "pdf" ? "text line" : "row"} <input type="text" data-hdr="${f.hash}" value="${P.headerRow >= 0 ? P.headerRow + 1 : ""}" style="width:70px"></label>
    <span class="note" style="margin:0">Found automatically. Change it if the column names look wrong.</span></div>
  ${P.error ? `<div class="warnbox">${esc(P.error)}</div>` : ""}
  <h3 style="font-size:13.5px;margin:6px 0">Checks</h3>${checksHtml(P)}
  ${totalsHtml(P)}
  <h3 style="font-size:13.5px;margin:6px 0">Column mapping</h3>
  <p class="note" style="margin:0 0 8px">Required fields are marked ●. Fields shown: mapped or required. <a href="#" data-showall="${f.hash}">${P.showAll ? "Hide unmapped optional fields" : "Show all fields"}</a></p>
  <table class="t"><thead><tr><th style="width:250px">Field used by the tests</th><th style="width:300px">Column in this file</th><th>Sample cleaned values</th><th style="width:150px">Could not read</th></tr></thead><tbody>
  ${(P.showAll ? def.fields : shown).map(fl => `<tr><td>${reqSet.has(fl.id) ? "● " : ""}${esc(fl.label)}<div class="note" style="margin:0">${fl.type}</div></td>
    <td><select data-map="${f.hash}" data-field="${fl.id}"><option value="">— not mapped —</option>${colOpts.map(([i, h]) => `<option value="${i}" ${P.map[fl.id] === i ? "selected" : ""}>${esc(h)}</option>`).join("")}</select></td>
    <td class="note" style="margin:0">${P.map[fl.id] !== undefined ? samples(fl.id) : ""}</td>
    <td>${st.issues && st.issues[fl.id] ? `<span class="pill a">${st.issues[fl.id].n}</span> <span class="note">e.g. ${esc(st.issues[fl.id].sample.join(", "))}</span>` : ""}</td></tr>`).join("")}
  </tbody></table>
  <p class="note">Rows read ${(st.read || 0).toLocaleString("en-IN")} · kept ${(st.kept || 0).toLocaleString("en-IN")} · removed: ${st.blank || 0} blank or title rows, ${st.header || 0} repeated headings, ${st.total || 0} total rows.</p>
  ${f.docType === "bank_certificate" ? certForm(f) : ""}
  <h3 style="font-size:13.5px;margin:14px 0 6px">Preview of clean data</h3>
  <div style="overflow-x:auto"><table class="t"><thead><tr><th>Source</th>${shown.filter(fl => P.map[fl.id] !== undefined).map(fl => `<th>${esc(fl.label)}</th>`).join("")}</tr></thead><tbody>
  ${preview.map(r => `<tr><td class="note">${esc(r._src)}</td>${shown.filter(fl => P.map[fl.id] !== undefined).map(fl => `<td class="${fl.type === "number" ? "num" : ""}">${fmtCell(r[fl.id], fl.type)}</td>`).join("")}</tr>`).join("")}
  </tbody></table></div>
  <div class="row" style="margin-top:12px"><span class="note">${P.confirmed ? `Confirmed on ${fmtTime(P.confirmed)}.` : "Check the mapping and the preview, then confirm."}</span><span class="spacer"></span>
    <button class="btn ${P.confirmed ? "ghost" : "primary"} small" data-confirm="${f.hash}">${P.confirmed ? "Withdraw confirmation" : "Confirm mapping"}</button></div>`;
}

function certForm(f) {
  const R = f.prep.records || [];
  return `<div class="card" style="background:#fbfcfe"><h3>Figures as per the certificate</h3>
  <p class="note" style="margin:-6px 0 10px">Read from the certificate. Correct any figure against the signed original; your corrections are logged.</p>
  <table class="t"><thead><tr><th>Account</th><th>Account no.</th><th style="width:180px">Balance</th><th style="width:90px">Dr / Cr</th><th>Remarks</th></tr></thead><tbody>
  ${R.map((r, i) => `<tr><td>${esc(r.account)}</td><td>${esc(r.account_no || "")}</td><td><input type="text" data-cert="${f.hash}" data-i="${i}" data-k="balance" value="${r.balance ?? ""}" style="width:160px;text-align:right"></td>
    <td><input type="text" data-cert="${f.hash}" data-i="${i}" data-k="drcr" value="${esc(r.drcr || "")}" style="width:60px"></td><td>${esc(r.remarks || "")}</td></tr>`).join("")}
  </tbody></table></div>`;
}

function statementCardBody(f) {
  const P = f.prep;
  const units = Object.entries(P.tableUnits || {});
  const others = S.files.filter(x => x !== f && ["pptx", "pdf", "png", "jpg", "jpeg", "docx", "xlsx"].includes(x.ext) && x.docType !== "converted_source");
  const C = f.conv || {};
  return `
  <h3 style="font-size:13.5px;margin:0 0 6px">Checks</h3>${checksHtml(P)}
  ${totalsHtml(P)}
  ${f.docType === "converted_source" ? `<div class="card" style="background:#fbfcfe"><h3>Converted source: link to the original and control totals</h3>
    <p class="note" style="margin:-6px 0 10px">This table was converted outside the app (e.g. Excel "Data from Picture"). Link it to the original and key two figures from the original to prove the conversion is complete (SIA 230, SIA 240 para 4.2).</p>
    <div class="grid">
      <label class="f">Original file<select id="cv_src"><option value="">— choose —</option>${others.map(o => `<option ${C.source === o.name ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select></label>
      <label class="f">Slide / page in the original<input type="text" id="cv_slide" value="${esc(C.slide || "")}" placeholder="e.g. slide 6"></label>
      <label class="f">Total as shown in the original<input type="text" id="cv_tot" value="${C.ctlTotal ?? ""}" placeholder="same unit as the table"></label>
      <label class="f">Number of rows in the original (excluding total)<input type="text" id="cv_rows" value="${C.ctlRows ?? ""}"></label>
      <label class="f">Conversion method <span style="color:var(--red)">*</span><select id="cv_tool">${CONV_TOOLS.map(t => `<option ${(C.tool || CONV_TOOLS[0]) === t ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label class="f">Converted by <span style="color:var(--red)">*</span><input type="text" id="cv_by" value="${esc(C.by || S.eng.preparedBy || "")}" placeholder="Name of the person who converted it"></label>
    </div><div class="row" style="margin-top:10px"><span class="spacer"></span><button class="btn primary small" data-convsave="${f.hash}">Save and check</button></div></div>` : ""}
  ${units.length ? `<div class="row" style="margin:6px 0 10px;gap:16px">${units.map(([ti, u]) => `<label class="f" style="flex-direction:row;align-items:center;gap:6px">${esc(P.tables[ti].name)}: amounts in <select data-unit="${f.hash}" data-ti="${ti}">${Object.keys(UNIT).map(k => `<option ${k === u ? "selected" : ""}>${k}</option>`).join("")}</select></label>`).join("")}</div>` : ""}
  <div style="max-height:420px;overflow:auto"><table class="t"><thead><tr><th>Table</th><th>Line</th><th>Column</th><th class="num">Amount</th><th>Unit</th><th class="num">In rupees</th></tr></thead><tbody>
  ${(P.items || []).map(i => `<tr><td class="note">${esc(i.table)}</td><td>${esc(i.label)}</td><td class="note">${esc(i.column)}</td><td class="num">${fmtAmt(i.value)}</td><td class="note">${i.unit}</td><td class="num">${fmtAmt(i.inr)}</td></tr>`).join("")}
  </tbody></table></div>
  <div class="row" style="margin-top:12px"><span class="note">${P.confirmed ? `Confirmed on ${fmtTime(P.confirmed)}.` : ""}</span><span class="spacer"></span>
    <button class="btn ${P.confirmed ? "ghost" : "primary"} small" data-confirm="${f.hash}">${P.confirmed ? "Withdraw confirmation" : "Confirm figures"}</button></div>`;
}

function misCardBody(f) {
  const P = f.prep;
  const bySlide = {};
  (P.items || []).forEach(i => (bySlide[i.slide] = bySlide[i.slide] || []).push(i));
  return `
  <h3 style="font-size:13.5px;margin:0 0 6px">Checks</h3>${checksHtml(P)}
  <p class="note">Figures read from the deck's tables, charts and text. Units are taken from each slide title; change them if wrong. Check the figures against the deck before confirming (SIA 230, SIA 240 para 4.2).</p>
  ${Object.entries(bySlide).map(([sl, items]) => `<div class="card" style="padding:10px 14px;margin-bottom:10px"><b>Slide ${sl}: ${esc(items[0].title)}</b>
    <table class="t" style="margin-top:6px"><thead><tr><th>Source</th><th>Line</th><th>Column</th><th class="num">Value</th><th>Unit</th><th class="num">In rupees</th></tr></thead><tbody>
    ${items.map(i => `<tr><td class="note">${i.source}</td><td>${esc(i.label)}</td><td class="note">${esc(i.column)}</td><td class="num">${i.unit === "days" ? i.value : fmtAmt(i.value)}</td>
      <td>${i.source === "Text" ? `<span class="note">${i.unit}</span>` : `<select data-misunit="${f.hash}" data-tname="${esc(i.table)}">${Object.keys(UNIT).map(k => `<option ${k === i.unit ? "selected" : ""}>${k}</option>`).join("")}</select>`}</td>
      <td class="num">${i.inr === null ? "–" : fmtAmt(i.inr)}</td></tr>`).join("")}</tbody></table></div>`).join("")}
  <div class="row" style="margin-top:12px"><span class="spacer"></span>
    <button class="btn ${f.misConfirmed ? "ghost" : "primary"} small" data-misconf="${f.hash}">${f.misConfirmed ? "Withdraw confirmation" : "I have checked these figures against the deck"}</button></div>`;
}

function fileByHash(h) { return S.files.find(f => f.hash === h); }
function bindCard(v) {
  v.querySelectorAll("[data-map]").forEach(sel => sel.onchange = async () => {
    const f = fileByHash(sel.dataset.map), fid = sel.dataset.field, P = f.prep, def = FIELDS.types[f.docType];
    const old = P.map[fid] !== undefined ? P.headers[P.map[fid]] : "not mapped";
    if (sel.value === "") delete P.map[fid];
    else { const ci = +sel.value; for (const k of Object.keys(P.map)) if (P.map[k] === ci) delete P.map[k]; P.map[fid] = ci; }
    P.confirmed = null;
    logEvent("Column mapping changed", `${f.name}: ${def.fields.find(x => x.id === fid).label}: ${old} → ${sel.value === "" ? "not mapped" : P.headers[+sel.value]}`);
    await prepareFile(f, {}); drawMapping();
  });
  v.querySelectorAll("[data-sheet]").forEach(sel => sel.onchange = async () => {
    const f = fileByHash(sel.dataset.sheet); f.prep.tableIdx = +sel.value; f.prep.headerRow = undefined; f.prep.confirmed = null;
    logEvent("Sheet changed", `${f.name}: ${f.prep.tables[+sel.value].name}`);
    await prepareFile(f, { remap: true }); drawMapping();
  });
  v.querySelectorAll("[data-hdr]").forEach(inp => inp.onchange = async () => {
    const f = fileByHash(inp.dataset.hdr), n = parseInt(inp.value);
    if (!(n >= 1)) { toast("Enter a row number"); return; }
    f.prep.headerRow = n - 1; f.prep.confirmed = null;
    logEvent("Header row changed", `${f.name}: row ${n}`);
    await prepareFile(f, { remap: true }); drawMapping();
  });
  v.querySelectorAll("[data-showall]").forEach(a => a.onclick = ev => { ev.preventDefault(); const f = fileByHash(a.dataset.showall); f.prep.showAll = !f.prep.showAll; drawMapping(); });
  v.querySelectorAll("[data-confirm]").forEach(b => b.onclick = () => {
    const f = fileByHash(b.dataset.confirm), P = f.prep;
    if (!P.confirmed && P.status === "attention" && !confirm("This file still has items marked 'Fix'. Confirm the mapping anyway?")) return;
    P.confirmed = P.confirmed ? null : nowIso();
    logEvent(P.confirmed ? "Mapping confirmed" : "Mapping confirmation withdrawn", `${f.name} (${docName(f.docType)}), ${P.records ? P.records.length + " rows" : (P.items || []).length + " figures"}`);
    drawMapping();
  });
  v.querySelectorAll("[data-cert]").forEach(inp => inp.onchange = () => {
    const f = fileByHash(inp.dataset.cert), i = +inp.dataset.i, k = inp.dataset.k;
    f.certEdits = f.certEdits || {}; f.certEdits[i] = f.certEdits[i] || {};
    const val = k === "balance" ? parseNum(inp.value) : inp.value.trim();
    const r = f.prep.records[i], old = r[k];
    f.certEdits[i][k] = val; r[k] = val; derive("bank_certificate", r); f.prep.confirmed = null;
    logEvent("Certificate figure corrected by user", `${f.name}: ${r.account} ${k}: ${old} → ${val}`);
    drawMapping();
  });
  v.querySelectorAll("[data-unit]").forEach(sel => sel.onchange = () => {
    const f = fileByHash(sel.dataset.unit); f.prep.units = f.prep.units || {}; f.prep.units[sel.dataset.ti] = sel.value; f.prep.confirmed = null;
    logEvent("Unit changed", `${f.name}: ${f.prep.tables[sel.dataset.ti].name} → ${sel.value}`);
    prepareStatement(f); drawMapping();
  });
  v.querySelectorAll("[data-misunit]").forEach(sel => sel.onchange = () => {
    const f = fileByHash(sel.dataset.misunit); f.prep.units = f.prep.units || {}; f.prep.units[sel.dataset.tname] = sel.value; f.misConfirmed = null;
    logEvent("Unit changed", `${f.name}: ${sel.dataset.tname} → ${sel.value}`);
    prepareMis(f); drawMapping();
  });
  v.querySelectorAll("[data-misconf]").forEach(b => b.onclick = () => {
    const f = fileByHash(b.dataset.misconf);
    f.misConfirmed = f.misConfirmed ? null : nowIso(); f.prep.confirmed = f.misConfirmed;
    logEvent(f.misConfirmed ? "MIS figures confirmed" : "MIS confirmation withdrawn", `${f.name}: ${(f.prep.items || []).length} figures`);
    prepareMis(f); drawMapping();
  });
  v.querySelectorAll("[data-convsave]").forEach(b => b.onclick = () => {
    const f = fileByHash(b.dataset.convsave);
    if (!$("#cv_by").value.trim()) { toast("Please enter who converted the table."); return; }
    f.conv = { source: $("#cv_src").value, slide: $("#cv_slide").value.trim().toLowerCase(), ctlTotal: parseNum($("#cv_tot").value), ctlRows: $("#cv_rows").value.trim(), by: $("#cv_by").value.trim(), tool: $("#cv_tool").value };
    if (f.conv.ctlTotal === null) f.conv.ctlTotal = undefined;
    prepareStatement(f);
    logEvent("Converted source linked and control totals keyed", `${f.name} ← ${f.conv.source || "?"} ${f.conv.slide}; total ${f.conv.ctlTotal ?? "-"}, rows ${f.conv.ctlRows || "-"}; result: ${f.conv.result || "incomplete"}; converted by ${f.conv.by || "-"} using ${f.conv.tool || "-"}`);
    usedFiles().filter(x => x.docType === "mis_presentation" && x.prep && x.prep.tables).forEach(x => prepareMis(x));
    drawMapping();
  });
}

function prepSnapshot() {
  const out = {};
  S.files.forEach(f => {
    if (!f.hash) return;
    const P = f.prep || {};
    out[f.hash] = { docType: f.docType, tableIdx: P.tableIdx, headerRow: P.headerRow, map: P.map, units: P.units, confirmed: P.confirmed, conv: f.conv, misConfirmed: f.misConfirmed, certEdits: f.certEdits };
  });
  return Object.assign({}, S.savedPrep, out);
}
function prepEvidenceRows() {
  const rows = [["File", "Identified as", "Used for analysis", "Sheet / table", "Header row", "Fields mapped", "Rows read", "Rows kept", "Rows removed", "Period from", "Period to", "Checks", "Confirmed by user"]];
  activeFiles().forEach(f => {
    const P = f.prep || {}, def = FIELDS.types[f.docType];
    const mapped = def && def.fields ? Object.entries(P.map || {}).map(([k, ci]) => `${def.fields.find(x => x.id === k).label} ← ${P.headers[ci]}`).join("; ") : "";
    const st = P.stats || {};
    rows.push([f.name, docName(f.docType), f.excluded ? "No (another file chosen)" : def ? "Yes" : "v2", P.tables && P.tableIdx !== undefined ? P.tables[P.tableIdx].name : "", P.headerRow >= 0 ? P.headerRow + 1 : "",
      mapped, st.read ?? (P.items ? P.items.length : ""), st.kept ?? "", st.read !== undefined ? st.read - st.kept : "", P.period ? P.period.first : "", P.period ? P.period.last : "",
      (P.checks || []).map(c => `[${LEVEL_PILL[c.level][1]}] ${c.name}: ${c.detail}`).join(" | "), P.confirmed ? fmtTime(P.confirmed) : "No"]);
  });
  return rows;
}
