/* AuditPrism AI - Stage 1: engagement setup, folder upload, file inventory, hashing, auto-classification.
   Runs fully offline in the browser. No data leaves the computer. */
"use strict";

const APP_VERSION = "1.6 (final build)";
const S = {
  config: JSON.parse(JSON.stringify(window.AP_DEFAULT_CONFIG)),
  eng: {
    entity: "", periodFrom: "", periodTo: "", ref: "", area: "", preparedBy: "", reviewedBy: "",
    mode: "internal", scopes: [], objectives: "", confirmed: false, created: null
  },
  files: [],          // {id, file, path, name, ext, size, modified, hash, info, status, statusNote, docType, auto, confidence, scores}
  log: [],
  overrides: {},      // hash -> docType chosen by user (restored from a saved session)
};
if (window.pdfjsLib) { pdfjsLib.GlobalWorkerOptions.workerSrc = ""; }

// ------------------------------------------------------------------ helpers
const $ = (sel, el = document) => el.querySelector(sel);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nowIso = () => new Date().toISOString();
function fmtTime(iso) { const d = new Date(iso); return fmtDate(d) + " " + d.toLocaleTimeString("en-GB"); }
function fmtSize(b) { return b < 1024 ? b + " B" : b < 1048576 ? (b / 1024).toFixed(0) + " KB" : (b / 1048576).toFixed(1) + " MB"; }
function inr(n) { return Number(n).toLocaleString("en-IN"); }
// unsaved-work tracking: any recorded change marks the session unsaved until "Save session" is used
let unsaved = false;
function markUnsaved(v = true) { unsaved = v; const b = $("#btnSave"); if (!b) return; b.textContent = v ? "Save session •" : "Save session"; b.classList.toggle("unsaved", v); b.title = v ? "You have unsaved work: save the session before closing" : "Everything is saved in the session file"; }
function logEvent(event, detail = "") { S.log.push(chainLogEntry({ time: nowIso(), by: S.memberPack ? S.memberPack.member : (S.eng.preparedBy || ""), event, detail: String(detail) })); if (!/^Session (started|saved|loaded)/.test(event)) markUnsaved(true); renderLogIfVisible(); if (typeof renderStrip === "function") setTimeout(renderStrip, 0); }
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 3200); }
function profile(id) { return S.config.profiles.find(p => p.id === id); }
function docName(id) { if (id === "unknown") return "Not recognised"; if (id === "ignore") return "Not relevant (ignore)"; const p = profile(id); return p ? p.name : id; }
function download(name, blob) { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500); }

// ------------------------------------------------------------------ SHA-256 (Web Crypto, with a pure-JS fallback for file:// pages)
async function sha256(buf) {
  try {
    if (window.crypto && crypto.subtle && window.isSecureContext) {
      const h = await crypto.subtle.digest("SHA-256", buf);
      return [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, "0")).join("");
    }
  } catch (e) { /* fall through */ }
  return sha256js(new Uint8Array(buf));
}
function sha256js(bytes) {
  const K = new Uint32Array([0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);
  const H = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  const len = bytes.length, bitLenHi = Math.floor(len / 0x20000000), bitLenLo = (len << 3) >>> 0;
  const total = ((len + 9 + 63) >> 6) << 6;
  const m = new Uint8Array(total); m.set(bytes); m[len] = 0x80;
  const dv = new DataView(m.buffer); dv.setUint32(total - 8, bitLenHi); dv.setUint32(total - 4, bitLenLo);
  const W = new Uint32Array(64);
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));
  for (let off = 0; off < total; off += 64) {
    for (let i = 0; i < 16; i++) W[i] = dv.getUint32(off + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(W[i - 15], 7) ^ rotr(W[i - 15], 18) ^ (W[i - 15] >>> 3);
      const s1 = rotr(W[i - 2], 17) ^ rotr(W[i - 2], 19) ^ (W[i - 2] >>> 10);
      W[i] = (W[i - 16] + s0 + W[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25), ch = (e & f) ^ (~e & g);
      const t1 = (h + S1 + ch + K[i] + W[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22), mj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + mj) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
  }
  return [...H].map(x => x.toString(16).padStart(8, "0")).join("");
}

// ------------------------------------------------------------------ content extraction
const SUPPORTED = { xlsx: "Excel", xlsm: "Excel", xls: "Excel (old)", csv: "CSV", txt: "Text", tsv: "Text", pdf: "PDF", pptx: "PowerPoint", docx: "Word" };
const ADVICE = {
  doc: "Old Word format: save as .docx and add again.", ppt: "Old PowerPoint format: save as .pptx and add again.",
  jpg: "Image: convert the table to Excel outside the app, then add both files (converted source).",
  jpeg: "Image: convert the table to Excel outside the app, then add both files (converted source).",
  png: "Image: convert the table to Excel outside the app, then add both files (converted source).",
  zip: "Archive: extract it first, then add the folder.", msg: "Outlook message: save as PDF, or record it in the confirmation template (v2 reads emails).",
  eml: "Email: record it in the confirmation template (v2 reads emails).", xml: "XML export (e.g. Tally): planned for v2."
};

function detectDelimiter(lines) {
  const cands = [";", ",", "\t", "|"]; let best = ",", bestScore = -1;
  for (const c of cands) {
    const counts = lines.slice(0, 15).map(l => l.split(c).length - 1).filter(n => n > 0);
    if (!counts.length) continue;
    const mode = counts.sort((a, b) => counts.filter(x => x === b).length - counts.filter(x => x === a).length)[0];
    const score = counts.filter(x => x === mode).length * mode;
    if (score > bestScore) { bestScore = score; best = c; }
  }
  return best;
}

async function extract(rec) {
  const ext = rec.ext, buf = await rec.file.arrayBuffer();
  rec.hash = await sha256(buf);
  rec.text = "";
  try {
    if (ext === "csv" || ext === "txt" || ext === "tsv") {
      const txt = new TextDecoder("utf-8").decode(buf);
      const lines = txt.split(/\r?\n/);
      rec.text = lines.slice(0, 60).join("\n");
      const nonEmpty = lines.filter(l => l.trim()).length;
      if (ext === "csv") {
        const d = detectDelimiter(lines.filter(l => l.trim()).slice(0, 20));
        rec.info = `${inr(nonEmpty)} lines, separator "${d === "\t" ? "tab" : d}"`;
      } else {
        const pipes = lines.slice(0, 40).filter(l => (l.match(/\|/g) || []).length > 4).length;
        rec.info = `${inr(nonEmpty)} lines` + (pipes > 3 ? ", fixed-width columns with | separators" : "");
      }
    } else if (ext === "xlsx" || ext === "xlsm" || ext === "xls") {
      const wb = XLSX.read(buf, { type: "array", sheetRows: 30 });
      let rows = 0; const parts = [];
      for (const sn of wb.SheetNames.slice(0, 5)) {
        const ws = wb.Sheets[sn];
        const ref = ws["!fullref"] || ws["!ref"];
        if (ref) rows += XLSX.utils.decode_range(ref).e.r + 1;
        const aoa = XLSX.utils.sheet_to_json(ws, { header: 1, blankrows: false, defval: "" });
        parts.push("[sheet] " + sn + "\n" + aoa.slice(0, 25).map(r => r.join(" | ")).join("\n"));
      }
      rec.text = parts.join("\n");
      rec.info = `${wb.SheetNames.length} sheet${wb.SheetNames.length > 1 ? "s" : ""} (${wb.SheetNames.slice(0, 3).join(", ")}${wb.SheetNames.length > 3 ? ", ..." : ""}), ${inr(rows)} rows`;
    } else if (ext === "pdf") {
      await extractPdf(rec, buf, undefined);
    } else if (ext === "pptx") {
      const zip = await JSZip.loadAsync(buf);
      const slides = Object.keys(zip.files).filter(n => /^ppt\/slides\/slide\d+\.xml$/.test(n))
        .sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0]));
      let tables = 0, pics = 0, txt = [];
      for (const s of slides) {
        const x = await zip.file(s).async("string");
        tables += (x.match(/<a:tbl>/g) || []).length;
        pics += (x.match(/<p:pic>/g) || []).length;
        txt.push((x.match(/<a:t>([^<]*)<\/a:t>/g) || []).map(t => t.replace(/<\/?a:t>/g, "")).join(" "));
      }
      const charts = Object.keys(zip.files).filter(n => /^ppt\/charts\/chart\d+\.xml$/.test(n)).length;
      rec.text = txt.slice(0, 6).join("\n");
      rec.info = `${slides.length} slides: ${tables} table${tables !== 1 ? "s" : ""}, ${charts} chart${charts !== 1 ? "s" : ""}, ${pics} picture${pics !== 1 ? "s" : ""}`;
      rec.pptPictures = pics;
    } else if (ext === "docx") {
      const zip = await JSZip.loadAsync(buf);
      const x = await zip.file("word/document.xml").async("string");
      const t = (x.match(/<w:t[^>]*>([^<]*)<\/w:t>/g) || []).map(s => s.replace(/<[^>]+>/g, "")).join(" ");
      rec.text = t.slice(0, 4000);
      rec.info = `${inr(t.split(/\s+/).length)} words, ${(x.match(/<w:tbl>/g) || []).length} tables`;
    }
  } catch (e) {
    const msg = String(e && e.message || e);
    if (/password|encrypt/i.test(msg)) {
      rec.status = "password";
      rec.statusNote = ext === "pdf" ? "Password-protected PDF: click Unlock and type the password." : "Password-protected Excel file: save an unprotected copy (or export to CSV) and add it again.";
    } else {
      rec.status = "error"; rec.statusNote = "Could not read the file: " + msg.slice(0, 120);
    }
  }
}

async function extractPdf(rec, buf, password) {
  const task = pdfjsLib.getDocument({ data: new Uint8Array(buf.slice(0)), password, isEvalSupported: false });
  let pdf;
  try { pdf = await task.promise; }
  catch (e) {
    if (e && (e.name === "PasswordException" || /password/i.test(e.message))) {
      rec.status = "password";
      rec.statusNote = password ? "Wrong password. Click Unlock to try again." : "Password-protected PDF: click Unlock and type the password. The password is used only to open the file and is never saved.";
      rec.pdfLocked = true; return;
    }
    throw e;
  }
  const pages = pdf.numPages; let text = [];
  for (let p = 1; p <= Math.min(2, pages); p++) {
    const pg = await pdf.getPage(p);
    const tc = await pg.getTextContent();
    text.push(tc.items.map(i => i.str).join(" "));
  }
  rec.text = text.join("\n");
  rec.info = `${pages} page${pages > 1 ? "s" : ""}` + (rec.text.trim().length < 20 ? ", no text layer (scanned?)" : ", text-based");
  if (rec.text.trim().length < 20) { rec.status = "scanned"; rec.statusNote = "No readable text: looks scanned. Convert outside the app and add as a converted source."; }
  rec.pdfLocked = false;
  if (password) { rec.status = "ok"; rec.statusNote = "Unlocked with the password you typed (not saved)."; }
  await pdf.destroy();
}

// ------------------------------------------------------------------ classification
function norm(s) { return " " + String(s || "").toLowerCase().replace(/[_\-.()\[\],;:/\\]+/g, " ").replace(/\s+/g, " ") + " "; }
function classify(rec) {
  const fn = norm(rec.name.replace(/\.[^.]+$/, "")), body = String(rec.text || "").toLowerCase();
  const scores = [];
  for (const p of S.config.profiles) {
    let s = 0;
    let fh = 0;
    for (const w of p.fileWords || []) {
      const ww = norm(w);
      if (fn.includes(ww)) fh += ww.trim().split(" ").length;
    }
    s += Math.min(fh, 3) * 4;
    let ch = 0;
    for (const w of p.contentWords || []) if (body.includes(w)) ch++;
    s += ch;
    if (p.formats && p.formats.includes(rec.ext)) s += 5;
    if (p.mustAny && p.mustAny.length && !p.mustAny.some(w => (fn + " " + body).includes(w))) s *= 0.4;
    if (p.notWords && p.notWords.some(w => fn.includes(norm(w)) || body.includes(w))) s *= 0.3;
    scores.push({ id: p.id, s: Math.round(s * 10) / 10 });
  }
  scores.sort((a, b) => b.s - a.s);
  const top = scores[0], second = scores[1];
  rec.scores = scores.slice(0, 3);
  if (!top || top.s < 3) { rec.auto = "unknown"; rec.confidence = "None"; }
  else {
    rec.auto = top.id;
    rec.confidence = (top.s >= 8 && top.s - second.s >= 4) ? "High" : (top.s >= 5 && top.s - second.s >= 2) ? "Medium" : "Low";
  }
  rec.docType = S.overrides[rec.hash] || rec.auto;
  rec.userSet = !!S.overrides[rec.hash];
}

// ------------------------------------------------------------------ file intake
let nextId = 1;
function askChoice(title, text, buttons) {
  return new Promise(res => {
    $("#modalTitle").textContent = title; $("#modalText").textContent = text;
    const box = $("#modalBtns"); box.innerHTML = "";
    buttons.forEach(([label, val, cls]) => { const b = document.createElement("button"); b.className = "btn " + (cls || "ghost"); b.textContent = label; b.onclick = () => { $("#modal").classList.add("hidden"); res(val); }; box.appendChild(b); });
    $("#modal").classList.remove("hidden");
  });
}
async function addFilesAsk(list) {
  if (!list.length) return;
  if (S.files.length) {
    const ch = await askChoice("Files are already loaded", `${S.files.length} file(s) are already in this session. Replace them with the new selection, or add the new files to them?`,
      [["Cancel", "cancel"], ["Add to current files", "add"], ["Replace current files", "replace", "primary"]]);
    if (ch === "cancel") return;
    if (ch === "replace") { logEvent("Files replaced", `${S.files.length} file(s) removed before adding the new selection`); S.files = []; S.lastMsg = ""; }
  }
  await addFiles(list);
}
async function addFiles(list) {
  const fresh = [];
  for (const { file, path } of list) {
    if (file.name.startsWith("~$") || file.name.startsWith(".")) continue;   // Office lock files, hidden files
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (S.files.some(f => f.path === path && f.size === file.size && f.modified === file.lastModified)) continue;
    const rec = { id: nextId++, file, path, name: file.name, ext, size: file.size, modified: file.lastModified, status: "ok", statusNote: "", info: "" };
    if (!SUPPORTED[ext]) { rec.status = "unsupported"; rec.statusNote = ADVICE[ext] || "File type not read by AuditPrism AI."; }
    if (["md", "ini", "log", "db", "lnk", "url"].includes(ext) || /^(readme|desktop\.ini|thumbs\.db)/i.test(file.name)) { rec.status = "ignored"; rec.statusNote = "Notes or system file: marked Not relevant automatically."; }
    fresh.push(rec);
    S.files.push(rec);
  }
  if (!fresh.length) { toast("No new files found."); return; }
  const bar = $("#prog"), lbl = $("#progLabel");
  $("#progWrap").classList.remove("hidden");
  let k = 0;
  for (const rec of fresh) {
    lbl.textContent = `Reading ${rec.name} (${++k} of ${fresh.length})`;
    if (rec.status === "unsupported" || rec.status === "ignored") rec.hash = await sha256(await rec.file.arrayBuffer());
    else await extract(rec);
    classify(rec);
    if (rec.status === "unsupported") { rec.docType = S.overrides[rec.hash] || "unknown"; rec.confidence = "None"; }
    if (rec.status === "ignored") { rec.docType = S.overrides[rec.hash] || "ignore"; rec.confidence = "None"; }
    bar.style.width = (k / fresh.length * 100).toFixed(0) + "%";
    await new Promise(r => setTimeout(r, 0));
  }
  S.files.sort((a, b) => a.path.localeCompare(b.path, undefined, { numeric: true }));
  S.files.forEach((f, i) => f.id = i + 1);
  markDuplicates();
  S.prepVersion = (S.prepVersion || 0) + 1;
  S.lastMsg = `Done: ${fresh.length} file${fresh.length > 1 ? "s" : ""} read and fingerprinted.`;
  logEvent("Files added", `${fresh.length} file(s): ` + fresh.map(f => f.path).join("; "));
  renderFiles(); renderChecklist(); updateNav();
}
function markDuplicates() {
  const seen = {};
  for (const f of S.files) {
    if (f.status === "duplicate") f.status = "ok";
    if (seen[f.hash] && f.hash) { f.status = "duplicate"; f.statusNote = `Same content as #${seen[f.hash].id} ${seen[f.hash].name}`; }
    else seen[f.hash] = f;
  }
}
async function entriesFromDrop(items) {
  const out = [];
  async function walk(entry, prefix) {
    if (entry.isFile) {
      const file = await new Promise((res, rej) => entry.file(res, rej));
      out.push({ file, path: prefix + file.name });
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      let batch;
      do {
        batch = await new Promise((res, rej) => reader.readEntries(res, rej));
        for (const e of batch) await walk(e, prefix + entry.name + "/");
      } while (batch.length);
    }
  }
  for (const it of items) { const e = it.webkitGetAsEntry && it.webkitGetAsEntry(); if (e) await walk(e, ""); }
  return out;
}

// ------------------------------------------------------------------ views
function show(view) {
  document.querySelectorAll(".view").forEach(v => v.classList.add("hidden"));
  $("#view-" + view).classList.remove("hidden");
  document.querySelectorAll("#nav .nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === view));
  if (view === "log") renderLog();
  if (view === "checklist") renderChecklist();
  if (view === "mapping") renderMapping();
  if (view === "tests") renderTests();
  if (view === "reports") renderReports();
  if (view === "standards") renderStandards();
  if (view === "team") renderTeam();
  if (view === "followup") renderFollowup();
  window.scrollTo(0, 0);
  if (typeof renderStrip === "function") renderStrip();
}
function updateHeader() {
  const e = S.eng;
  $("#engName").textContent = e.entity ? e.entity + (e.area ? " – " + e.area : "") : "New engagement";
  const per = e.periodFrom && e.periodTo ? `${fmtDate(e.periodFrom)} to ${fmtDate(e.periodTo)}` : "Period not set";
  $("#engMeta").textContent = `${per}${e.ref ? " · Ref " + e.ref : ""}${e.preparedBy ? " · Prepared by " + e.preparedBy : ""}`;
  $("#modeBadge").textContent = "Internal Audit";
}
function updateNav() {
  const done = { setup: S.eng.confirmed, files: S.files.length > 0, mapping: typeof usedFiles === "function" && usedFiles().length > 0 && usedFiles().every(f => f.prep && f.prep.confirmed) };
  document.querySelectorAll("#nav .nav-item").forEach(b => b.classList.toggle("done", !!done[b.dataset.view] && !b.classList.contains("active")));
}

const DEFAULT_OBJ = { internal: "To analyse, using data analytics, the transactions of the areas in scope and to identify irregularities, fraud risk indicators and compliance exceptions for management action (SIA 230, SIA 280)." };

function renderSetup() {
  const e = S.eng, v = $("#view-setup");
  v.innerHTML = `
  <h2>Engagement</h2>
  <p class="lead">Set up the engagement before adding files. AuditPrism is an internal audit tool. These details print on every report cover.</p>
  ${standardsBanner()}
  ${letterCardHtml()}
  <div class="card"><h3>Engagement details</h3><div class="grid">
    <label class="f">Entity name<input type="text" id="e_entity" value="${esc(e.entity)}" placeholder="e.g. Shreeyash Engineering Pvt. Ltd."></label>
    <label class="f">Period from${periodPicker("e_from", e.periodFrom)}</label>
    <label class="f">Period to${periodPicker("e_to", e.periodTo)}</label>
    <label class="f">Engagement reference<input type="text" id="e_ref" value="${esc(e.ref)}" placeholder="e.g. IA/2025-26/07"></label>
    <label class="f">Assignment / area name<input type="text" id="e_area" value="${esc(e.area)}" placeholder="e.g. Year-end internal audit"></label>
    <label class="f">Prepared by<input type="text" id="e_prep" value="${esc(e.preparedBy)}"></label>
    <label class="f">Reviewed by<input type="text" id="e_rev" value="${esc(e.reviewedBy)}" placeholder="Someone other than the preparer (SIA 260, QSIA 1)"></label>
  </div><div id="periodMsg" class="note" style="margin-top:8px">${periodMsgHtml(e.periodFrom, e.periodTo, e)}</div><div>
  </div></div>
  <div class="card"><h3>Areas in scope</h3>
    <p class="note" style="margin:-6px 0 12px">The scope decides which documents are expected. Tests whose data is missing are reported as "Not performed", a limitation disclosed in the reports (SIA 240 para 4.5).</p>
    <div class="scopes">${S.config.scopes.map(sc => `<label class="chk ${e.scopes.includes(sc.id) ? "sel" : ""}"><input type="checkbox" data-scope="${sc.id}" ${e.scopes.includes(sc.id) ? "checked" : ""}><div>${esc(sc.name)}<small>Needs: ${sc.need.map(d => esc(docName(d))).join(", ")}</small></div></label>`).join("")}</div>
  </div>
  <div class="card"><h3>Engagement objectives</h3>
    <textarea id="e_obj">${esc(e.objectives || DEFAULT_OBJ.internal)}</textarea>
  </div>
  ${targetsCardHtml()}
  <div class="card"><h3>Independence and objectivity</h3>
    <label class="confirm"><input type="checkbox" id="e_conf" ${e.confirmed ? "checked" : ""}>
    <span id="confText">${confirmText()}</span></label>
  </div>
  <div class="row"><span class="note" id="setupMsg"></span><span class="spacer"></span><button class="btn primary" id="btnSetup">Save and continue to files</button></div>`;
  bindBanner(v); bindPeriod(v); bindLetter(v); bindTargets(v);
  v.querySelectorAll("[data-scope]").forEach(cb => cb.addEventListener("change", () => { readSetup(); renderSetup(); }));
  $("#btnSetup").addEventListener("click", saveSetup);
}
function confirmText() {
  return "I confirm that the internal audit team is independent and objective for this assignment (SIA 110, Basic Principles of Internal Audit), and that the scope and terms are agreed in the engagement letter or internal audit plan (SIA 120).";
}
function readSetup() {
  const e = S.eng, g = id => ($("#" + id) || {}).value;
  e.entity = g("e_entity") || ""; e.periodFrom = pickedDate("e_from"); e.periodTo = pickedDate("e_to"); e.ref = g("e_ref") || "";
  e.area = g("e_area") || ""; e.preparedBy = g("e_prep") || ""; e.reviewedBy = g("e_rev") || "";
  e.objectives = g("e_obj") || ""; e.confirmed = !!($("#e_conf") && $("#e_conf").checked);
  e.scopes = [...document.querySelectorAll("[data-scope]")].filter(c => c.checked).map(c => c.dataset.scope);
}
function saveSetup() {
  readSetup(); const e = S.eng, miss = [];
  if (!e.entity) miss.push("entity name");
  if (!e.periodFrom || !e.periodTo) miss.push("period");
  const pc = periodCheck(e.periodFrom, e.periodTo); pc.errors.forEach(x => miss.push(x));
  if (!e.preparedBy) miss.push("prepared by");
  if (!e.scopes.length) miss.push("at least one area in scope");
  if (!e.confirmed) miss.push("the independence confirmation");
  if (miss.length) { $("#setupMsg").textContent = "Please correct: " + miss.join("; ") + "."; $("#setupMsg").style.color = "var(--red)"; return; }
  if (pc.warnings.length) logEvent("Period warnings accepted", pc.warnings.join(" "));
  if (e.reviewedBy && e.preparedBy && e.reviewedBy.trim().toLowerCase() === e.preparedBy.trim().toLowerCase()) logEvent("Reviewer same as preparer", "Self-review noted (SIA 260, QSIA 1).");
  const first = !e.created; if (first) e.created = nowIso();
  logEvent(first ? "Engagement created" : "Engagement updated",
    `${e.entity}; Internal Audit; period ${fmtDate(e.periodFrom)} to ${fmtDate(e.periodTo)}; scope: ${e.scopes.map(s => S.config.scopes.find(x => x.id === s).name).join(", ")}; prepared by ${e.preparedBy}; independence confirmed`);
  updateHeader(); renderSetup(); updateNav(); renderChecklist(); show("files");
}

const STATUS_PILL = {
  ok: ["g", "Read"], password: ["a", "Password"], unsupported: ["n", "Not read"], error: ["r", "Error"],
  duplicate: ["a", "Duplicate"], scanned: ["a", "Scanned"], ignored: ["n", "Ignored"]
};
function renderFiles() {
  const v = $("#view-files");
  const n = S.files.length, read = S.files.filter(f => f.status === "ok").length;
  const rec = S.files.filter(f => !["unknown", "ignore"].includes(f.docType) && f.status !== "unsupported").length;
  const attn = S.files.filter(f => f.status !== "ok" || f.docType === "unknown" || f.confidence === "Low").length;
  const opts = [...S.config.profiles.map(p => [p.id, p.name + (p.version === "v2" ? " (v2)" : "")]), ["unknown", "Not recognised"], ["ignore", "Not relevant (ignore)"]];
  v.innerHTML = `
  <h2>Files received</h2>
  <p class="lead">Add the client's files: a whole folder (with subfolders) or individual files. Each file is read, fingerprinted with SHA-256 for the evidence log (SIA 250). Source files are read-only: nothing in them is ever changed and identified by its content. Check every row and correct any wrong type.</p>
  <div class="drop" id="drop">
    <div class="big">Drop a folder or files here</div>
    <div class="hint">Excel, CSV, text exports, PDF, PowerPoint and Word. Nothing is uploaded anywhere.</div>
    <div class="row" style="justify-content:center">
      <button class="btn primary" id="pickFolder">Choose folder</button>
      <button class="btn ghost" id="pickFiles">Choose files</button>
    </div>
    <input type="file" id="inFolder" webkitdirectory directory multiple hidden>
    <input type="file" id="inFiles" multiple hidden>
    <div id="progWrap" class="${S.lastMsg ? "" : "hidden"}"><div class="progress"><div id="prog" style="width:${S.lastMsg ? 100 : 0}%"></div></div><div class="note" id="progLabel">${esc(S.lastMsg || "")}</div></div>
  </div>
  ${n ? `
  <div class="stats" style="margin-top:18px">
    <div class="stat"><div class="n">${n}</div><div class="l">Files added</div></div>
    <div class="stat"><div class="n">${read}</div><div class="l">Read successfully</div></div>
    <div class="stat"><div class="n">${rec}</div><div class="l">Identified as a document type</div></div>
    <div class="stat"><div class="n" style="color:${attn ? "var(--amber)" : "var(--green)"}">${attn}</div><div class="l">Need your attention</div></div>
  </div>
  <div class="row" style="margin-bottom:10px"><b>List of files received</b><span class="spacer"></span>
    <button class="btn ghost small" id="btnExport">Download evidence log (Excel)</button>
    <button class="btn ghost small" id="btnClear">Remove all files</button></div>
  <div class="card" style="padding:0;overflow:visible">
  <table class="t"><thead><tr><th>#</th><th style="min-width:250px">File</th><th style="min-width:170px">Format &amp; contents</th><th>Size</th><th>Last modified</th><th>SHA-256</th><th>Identified as</th><th>Confidence</th><th>Status</th></tr></thead>
  <tbody>${S.files.map(f => {
    const [pc, pl] = STATUS_PILL[f.status] || ["n", f.status];
    const conf = f.userSet ? `<span class="pill b">Set by you</span>` : f.confidence === "High" ? `<span class="pill g">High</span>` : f.confidence === "Medium" ? `<span class="pill b">Medium</span>` : f.confidence === "Low" ? `<span class="pill a">Low – check</span>` : `<span class="pill n">–</span>`;
    const folder = f.path.includes("/") ? f.path.slice(0, f.path.lastIndexOf("/")) : "";
    return `<tr>
      <td class="num">${f.id}</td>
      <td><div class="fname">${esc(f.name)}</div>${folder ? `<div class="fpath">${esc(folder)}</div>` : ""}</td>
      <td>${esc(SUPPORTED[f.ext] || f.ext.toUpperCase())}<div class="note">${esc(f.info || "")}</div></td>
      <td class="num">${fmtSize(f.size)}</td>
      <td class="num">${new Date(f.modified).toLocaleDateString("en-GB")}</td>
      <td><span class="mono copy" title="${f.hash}" data-hash="${f.hash}">${(f.hash || "").slice(0, 12)}…</span></td>
      <td><select data-fid="${f.id}">${opts.map(([id, nm]) => `<option value="${id}" ${f.docType === id ? "selected" : ""}>${esc(nm)}</option>`).join("")}</select>
        ${!f.userSet && f.scores && f.scores[1] && f.confidence !== "High" && f.scores[1].s > 0 ? `<div class="note">Next best: ${esc(docName(f.scores[1].id))}</div>` : ""}</td>
      <td>${conf}</td>
      <td><span class="pill ${pc}">${pl}</span>${f.statusNote ? `<div class="note">${esc(f.statusNote)}</div>` : ""}
        ${f.pdfLocked ? `<button class="btn ghost small" data-unlock="${f.id}" style="margin-top:4px">Unlock</button>` : ""}</td></tr>`;
  }).join("")}</tbody></table></div>
  <div class="legend"><span>Confidence: <b>High</b> = clear match on file name and contents; <b>Low</b> = please confirm.</span><span>Click a fingerprint to copy the full SHA-256.</span></div>
  <div class="row" style="margin-top:16px"><span class="spacer"></span><button class="btn primary" id="toChecklist">Continue to document checklist</button></div>` : ""}`;
  const drop = $("#drop");
  $("#pickFolder").onclick = () => $("#inFolder").click();
  $("#pickFiles").onclick = () => $("#inFiles").click();
  $("#inFolder").onchange = ev => { const l = [...ev.target.files].map(f => ({ file: f, path: f.webkitRelativePath || f.name })); ev.target.value = ""; addFilesAsk(l); };
  $("#inFiles").onchange = ev => { const l = [...ev.target.files].map(f => ({ file: f, path: f.name })); ev.target.value = ""; addFilesAsk(l); };
  drop.ondragover = ev => { ev.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = async ev => { ev.preventDefault(); drop.classList.remove("over"); const list = await entriesFromDrop([...ev.dataTransfer.items]); addFilesAsk(list); };
  v.querySelectorAll("select[data-fid]").forEach(sel => sel.onchange = () => {
    const f = S.files.find(x => x.id == sel.dataset.fid), old = f.docType;
    f.docType = sel.value; f.userSet = sel.value !== f.auto; S.overrides[f.hash] = sel.value;
    if (!f.userSet) delete S.overrides[f.hash];
    logEvent("Document type changed by user", `#${f.id} ${f.path}: ${docName(old)} → ${docName(f.docType)} (auto-detected: ${docName(f.auto)})`);
    renderFiles(); renderChecklist();
  });
  v.querySelectorAll("[data-hash]").forEach(el => el.onclick = () => { navigator.clipboard && navigator.clipboard.writeText(el.dataset.hash); toast("SHA-256 copied"); });
  v.querySelectorAll("[data-unlock]").forEach(b => b.onclick = () => unlockPdf(S.files.find(x => x.id == b.dataset.unlock)));
  if ($("#btnExport")) $("#btnExport").onclick = exportEvidence;
  if ($("#btnClear")) $("#btnClear").onclick = () => { if (!confirm("Remove all files from this session? Your saved classifications are kept.")) return; logEvent("All files removed", `${S.files.length} file(s)`); S.files = []; renderFiles(); renderChecklist(); updateNav(); };
  if ($("#toChecklist")) $("#toChecklist").onclick = () => show("checklist");
}
async function unlockPdf(rec) {
  const pw = prompt(`Password for ${rec.name}\n(used only to open the file; it is not stored anywhere)`);
  if (!pw) return;
  await extractPdf(rec, await rec.file.arrayBuffer(), pw);
  if (!rec.pdfLocked) rec.pdfPassword = pw;   // kept in memory only, never saved
  classify(rec);
  logEvent("Password-protected PDF opened", `#${rec.id} ${rec.path}` + (rec.pdfLocked ? " - wrong password" : ""));
  renderFiles(); renderChecklist();
}

function checklistRows() {
  const scopes = S.eng.scopes.length ? S.eng.scopes : [];
  const need = new Set(), helpful = new Set(), why = {};
  for (const sid of scopes) {
    const sc = S.config.scopes.find(x => x.id === sid);
    sc.need.forEach(d => { need.add(d); (why[d] = why[d] || []).push(sc.name); });
    sc.helpful.forEach(d => { helpful.add(d); (why[d] = why[d] || []).push(sc.name); });
  }
  helpful.forEach(d => { if (need.has(d)) helpful.delete(d); });
  const rows = [];
  for (const p of S.config.profiles) {
    const files = S.files.filter(f => f.docType === p.id && f.status !== "unsupported");
    const level = need.has(p.id) ? "Needed" : helpful.has(p.id) ? "Helpful" : "";
    if (!level && !files.length) continue;
    rows.push({ p, files, level, why: [...new Set(why[p.id] || [])] });
  }
  const order = { Needed: 0, Helpful: 1, "": 2 };
  rows.sort((a, b) => order[a.level] - order[b.level]);
  return rows;
}
function renderChecklist() {
  const v = $("#view-checklist"); if (!v) return;
  if (!S.eng.scopes.length) { v.innerHTML = `<h2>Document checklist</h2><p class="lead">Choose the areas in scope on the Engagement page first.</p>`; return; }
  const rows = checklistRows();
  const missingNeeded = rows.filter(r => r.level === "Needed" && !r.files.length);
  const unrec = S.files.filter(f => f.docType === "unknown" && f.status !== "unsupported");
  const issues = S.files.filter(f => ["password", "error", "scanned"].includes(f.status));
  v.innerHTML = `
  <h2>Document checklist</h2>
  <p class="lead">What the engagement scope needs, against the files you added. Tests that need a missing document will be reported as "Not performed – data not provided" (SIA 240 para 4.5).</p>
  ${missingNeeded.length ? `<div class="warnbox"><b>${missingNeeded.length} needed document${missingNeeded.length > 1 ? "s" : ""} not provided:</b> ${missingNeeded.map(r => esc(r.p.name)).join(", ")}. You can continue; the coverage matrix will show these as limitations.</div>`
      : `<div class="okbox"><b>All needed documents are present</b> for the areas in scope.</div>`}
  ${issues.length ? `<div class="warnbox"><b>${issues.length} file${issues.length > 1 ? "s" : ""} could not be read fully:</b> ${issues.map(f => esc(f.name) + " (" + esc(STATUS_PILL[f.status][1]) + ")").join(", ")}. See the file inventory.</div>` : ""}
  ${unrec.length ? `<div class="warnbox"><b>${unrec.length} file${unrec.length > 1 ? "s" : ""} not recognised:</b> ${unrec.map(f => esc(f.name)).join(", ")}. Set their type in the file inventory, or mark them "Not relevant".</div>` : ""}
  <div class="card" style="padding:0"><table class="t"><thead><tr><th>Document</th><th>Needed for</th><th>Level</th><th>Status</th><th>Files</th></tr></thead><tbody>
  ${rows.map(r => `<tr><td><b>${esc(r.p.name)}</b>${r.p.version === "v2" ? `<div class="note">Recognised now; analysed in v2</div>` : ""}</td>
    <td>${r.why.length ? esc(r.why.join(", ")) : `<span class="note">Not in scope</span>`}</td>
    <td>${r.level ? `<span class="pill ${r.level === "Needed" ? "b" : "n"}">${r.level}</span>` : ""}</td>
    <td>${r.files.length ? `<span class="pill g">Provided</span>` : r.level === "Needed" ? `<span class="pill r">Missing</span>` : `<span class="pill n">Not provided</span>`}</td>
    <td>${r.files.map(f => `<div>${esc(f.name)}${f.status !== "ok" ? ` <span class="pill a">${esc(STATUS_PILL[f.status][1])}</span>` : ""}</div>`).join("") || "–"}</td></tr>`).join("")}
  </tbody></table></div>
  <div class="card"><h3>What happens next</h3><p class="note" style="font-size:13px">Next: open <b>Data preparation</b> to check how each file's columns were matched and cleaned. Stages 3–7 add the tests and the four reports.</p></div>`;
}

function renderSettings() {
  const v = $("#view-settings");
  v.innerHTML = `
  <h2>Settings</h2>
  <p class="lead">AuditPrism AI is configured with JSON files, so rules can change without changing code. Stage 1 uses the document profiles below to recognise files.</p>
  <div class="card"><div class="row"><h3 style="margin:0">Document profiles (documents.json)</h3><span class="spacer"></span>
    <button class="btn ghost small" id="cfgDown">Download documents.json</button>
    <button class="btn ghost small" id="cfgUp">Load a documents.json</button>
    <button class="btn ghost small" id="cfgReset">Reset to default</button>
    <input type="file" id="cfgFile" accept=".json" hidden></div>
    <p class="note">Add your clients' heading names to <i>contentWords</i> or file-name words to <i>fileWords</i>, then load the file here. Changes apply to files added from now on, and to all files when you click Re-identify.</p>
    <div class="row" style="margin:8px 0 12px"><button class="btn ghost small" id="cfgRe">Re-identify all files</button></div>
    <table class="t"><thead><tr><th>Profile</th><th>File-name words</th><th>Heading / content words</th><th>Version</th></tr></thead><tbody>
    ${S.config.profiles.map(p => `<tr><td><b>${esc(p.name)}</b><div class="mono">${p.id}</div></td><td>${esc((p.fileWords || []).join(", "))}</td><td>${esc((p.contentWords || []).join(", "))}</td><td>${p.version}</td></tr>`).join("")}
    </tbody></table></div>`;
  if (typeof thresholdsHtml === "function") { v.insertAdjacentHTML("beforeend", thresholdsHtml()); bindThresholds(); }
  $("#cfgDown").onclick = () => download("documents.json", new Blob([JSON.stringify(S.config, null, 2)], { type: "application/json" }));
  $("#cfgUp").onclick = () => $("#cfgFile").click();
  $("#cfgFile").onchange = async ev => {
    try {
      const c = JSON.parse(await ev.target.files[0].text());
      if (!c.profiles || !c.scopes) throw new Error("missing 'profiles' or 'scopes'");
      S.config = c; logEvent("Configuration loaded", ev.target.files[0].name); renderSettings(); renderSetup(); toast("Configuration loaded");
    } catch (e) { alert("This is not a valid documents.json: " + e.message); }
    ev.target.value = "";
  };
  $("#cfgReset").onclick = () => { S.config = JSON.parse(JSON.stringify(window.AP_DEFAULT_CONFIG)); logEvent("Configuration reset to default"); renderSettings(); toast("Default configuration restored"); };
  $("#cfgRe").onclick = () => { S.files.forEach(f => { if (f.status !== "unsupported") classify(f); }); logEvent("Files re-identified", "using current configuration"); renderFiles(); renderChecklist(); toast("Files re-identified"); };
}

function renderLog() {
  $("#view-log").innerHTML = `
  <h2>Run log</h2>
  <p class="lead">Every action in this session, with the time and the name of the person using this copy (the preparer, or the team member in team mode). It is part of the audit documentation (SIA 250) and is included in the evidence log download. Each entry is chained to the previous one by a SHA-256 hash, so any later change to the log is detected.</p>
  <div class="card" style="padding:0"><table class="t"><thead><tr><th style="width:170px">Time</th><th style="width:120px">By</th><th style="width:240px">Event</th><th>Detail</th></tr></thead><tbody>
  ${S.log.length ? S.log.slice().reverse().map(l => `<tr><td class="mono">${fmtTime(l.time)}</td><td class="note">${esc(l.by || "")}</td><td>${esc(l.event)}</td><td>${esc(l.detail)}</td></tr>`).join("") : `<tr><td colspan="4" class="note">No activity yet.</td></tr>`}
  </tbody></table></div>`;
}
function renderLogIfVisible() { if (!$("#view-log").classList.contains("hidden")) renderLog(); }

// ------------------------------------------------------------------ exports and sessions
function exportEvidence() {
  const e = S.eng, wb = XLSX.utils.book_new();
  const eng = [["AuditPrism AI - Evidence log"], [], ["Entity", e.entity], ["Engagement type", "Internal Audit"],
    ["Period", `${e.periodFrom} to ${e.periodTo}`], ["Engagement reference", e.ref], ["Assignment / area", e.area],
    ["Areas in scope", e.scopes.map(s => S.config.scopes.find(x => x.id === s).name).join(", ")], ["Objectives", e.objectives],
    ["Prepared by", e.preparedBy], ["Reviewed by", e.reviewedBy || "(not yet reviewed - DRAFT)"], ["Independence confirmed", e.confirmed ? "Yes" : "No"],
    ["Generated", fmtTime(nowIso())], ["AuditPrism AI version", APP_VERSION]];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(eng), "Engagement");
  const inv = [["#", "File name", "Folder path", "Format", "Contents", "Size (bytes)", "Last modified", "SHA-256", "Identified as", "Identified by", "Confidence", "Status", "Note"]];
  S.files.forEach(f => inv.push([f.id, f.name, f.path, SUPPORTED[f.ext] || f.ext, f.info || "", f.size, new Date(f.modified).toLocaleString("en-GB"), f.hash,
    docName(f.docType), f.userSet ? "User" : "AuditPrism AI", f.userSet ? "" : f.confidence, (STATUS_PILL[f.status] || [0, f.status])[1], f.statusNote || ""]));
  const ws = XLSX.utils.aoa_to_sheet(inv); ws["!cols"] = [{ wch: 4 }, { wch: 44 }, { wch: 50 }, { wch: 12 }, { wch: 40 }, { wch: 12 }, { wch: 20 }, { wch: 66 }, { wch: 36 }, { wch: 14 }, { wch: 11 }, { wch: 11 }, { wch: 50 }];
  XLSX.utils.book_append_sheet(wb, ws, "Files received");
  const cl = [["Document", "Needed for", "Level", "Status", "Files"]];
  checklistRows().forEach(r => cl.push([r.p.name, r.why.join(", "), r.level, r.files.length ? "Provided" : r.level === "Needed" ? "Missing" : "Not provided", r.files.map(f => f.name).join("; ")]));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(cl), "Document checklist");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(prepEvidenceRows()), "Data preparation");
  if (S.results && typeof allResults === "function" && allResults().length) {
    const fr = [["Test", "Status", "Severity", "Restricted", "Finding", "Detail", "Amount (Rs)", "Review status", "Review note"]];
    allResults().flatMap(R => R.tests).forEach(t => { if (!t.findings.length) fr.push([t.title, t.status + (t.reason ? ": " + t.reason : ""), "", "", "No red flags", "", "", "", ""]);
      t.findings.forEach(f => { const st = S.findingStatus[f.key] || {}; fr.push([t.title, t.status, f.sev, f.restricted ? "Yes" : "", f.title, f.detail, f.amount || "", st.status || "Open", st.reason || ""]); }); });
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(fr), "Findings");
  }
  const lg = [["Time", "By", "Event", "Detail"]]; S.log.forEach(l => lg.push([fmtTime(l.time), l.by || "", l.event, l.detail]));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(lg), "Run log");
  logEvent("Evidence log downloaded", `${S.files.length} file(s)`);
  XLSX.writeFile(wb, `AuditPrism_Evidence_Log_${(e.entity || "engagement").replace(/[^A-Za-z0-9]+/g, "_")}_${new Date().toISOString().slice(0, 10)}.xlsx`);
}
function saveSession() {
  readSetupIfVisible();
  const files = S.files.map(f => ({ name: f.name, path: f.path, size: f.size, hash: f.hash, docType: f.docType, userSet: !!f.userSet }));
  const data = { app: "AuditPrism AI", version: APP_VERSION, saved: nowIso(), engagement: S.eng, overrides: S.overrides, files, log: S.log, config: S.config, prep: prepSnapshot(), sourceChoice: S.sourceChoice || {}, thresholds: S.thresholds, findingStatus: S.findingStatus, reconItems: S.reconItems, sampleCfg: S.sampleCfg, signoff: S.signoff, evidence: S.evidence, experts: S.experts, responses: S.responses, msTargets: S.msTargets, team: S.team, prior: S.prior, obs: S.obs, notes: S.notes };
  logEvent("Session saved", `${files.length} file record(s)`);
  data.log = S.log;
  download(`AuditPrism_Session_${(S.eng.entity || "engagement").replace(/[^A-Za-z0-9]+/g, "_")}.json`, new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  markUnsaved(false);
}
function readSetupIfVisible() { if (!$("#view-setup").classList.contains("hidden") && $("#e_entity")) readSetup(); }
async function loadSession(file) {
  try {
    const d = JSON.parse(await file.text());
    if (d.app !== "AuditPrism AI") throw new Error("not an AuditPrism AI session file");
    if (S.files.length) {
      const ch = await askChoice("Clear the current files?", `${S.files.length} file(s) are loaded now. Loading a session works best on a clean start: clear them, then add the client folder again.`, [["Keep them", "keep"], ["Clear files", "clear", "primary"]]);
      if (ch === "clear") { S.files = []; S.lastMsg = ""; }
    }
    S.savedPrep = d.prep || {}; S.sourceChoice = d.sourceChoice || {};
    if (d.thresholds) S.thresholds = Object.assign(JSON.parse(JSON.stringify(window.AP_THRESHOLDS)), d.thresholds); S.findingStatus = d.findingStatus || {}; S.reconItems = d.reconItems || []; if (d.sampleCfg) S.sampleCfg = d.sampleCfg; if (d.signoff) S.signoff = d.signoff; S.evidence = d.evidence || {}; S.experts = d.experts || {}; S.responses = d.responses || {}; S.msTargets = d.msTargets || {}; S.team = d.team || { members: [], imports: [] }; S.prior = d.prior || { reports: [], items: [], learn: { cycles: {}, tests: {}, rejected: [] } }; S.obs = d.obs || []; S.notes = d.notes || {}; S.results = null;
    S.eng = Object.assign(S.eng, d.engagement); S.overrides = d.overrides || {}; S.log = d.log || []; S.logCheck = verifyLog(S.log); if (!S.logCheck.ok) alert("Warning: the run log in this session file has been changed after it was written (entry " + (S.logCheck.at + 1) + "). The session is loaded, but the log can no longer be relied on."); if (d.config) S.config = d.config;
    S.files.forEach(f => { if (f.status !== "unsupported") classify(f); else if (S.overrides[f.hash]) f.docType = S.overrides[f.hash]; });
    logEvent("Session loaded", `${file.name}; saved ${fmtTime(d.saved)}. Add the same folder again: files are matched by fingerprint and your document types are re-applied.`);
    renderSetup(); renderFiles(); renderChecklist(); updateHeader(); updateNav(); markUnsaved(false); toast("Session loaded. Add the files again to continue.");
  } catch (e) { alert("Could not load the session: " + e.message); }
}

// ------------------------------------------------------------------ init
function init() {
  document.querySelectorAll("#nav .nav-item[data-view]").forEach(b => b.addEventListener("click", () => { readSetupIfVisible(); show(b.dataset.view); }));
  $("#btnSave").onclick = saveSession;
  $("#btnLoad").onclick = () => $("#sessionFile").click();
  $("#sessionFile").onchange = ev => { if (ev.target.files[0]) loadSession(ev.target.files[0]); ev.target.value = ""; };
  renderSetup(); renderFiles(); renderChecklist(); renderSettings(); updateHeader();
  logEvent("Session started", `AuditPrism AI ${APP_VERSION}; ${window.isSecureContext && window.crypto && crypto.subtle ? "Web Crypto" : "built-in"} SHA-256`);
}
// typing in any field also counts as unsaved work
["input", "change"].forEach(t => document.addEventListener(t, ev => { if (ev.target && ev.target.id !== "sessionFile" && ev.target.closest && ev.target.closest("main, .main, #views, .content")) markUnsaved(true); }, true));
// closing the window or tab with unsaved work: the browser shows its own "Leave site? Changes may not be saved" box
window.addEventListener("beforeunload", e => { if (unsaved) { e.preventDefault(); e.returnValue = "You have unsaved work: save the session before closing."; return e.returnValue; } });
document.addEventListener("DOMContentLoaded", init);
