/* AuditPrism AI - Engagement letter (SIA 120) and evidence attachments (SIA 230, SIA 250, SIA 240 para A5).
   The letter is read on this computer; values are suggested with the sentence they came from and applied only after confirmation. */
"use strict";

S.evidence = S.evidence || {};
const MONTHS_FULL = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
const monIdx = s => { s = s.toLowerCase().replace(/\.$/, ""); const i = MONTHS_FULL.findIndex(m => m.startsWith(s.slice(0, 3))); return i < 0 ? -1 : i; };
const isoOf = (y, m, d) => { const x = new Date(Date.UTC(y, m, d)); return x.getUTCMonth() === m && y > 1990 && y < 2100 ? `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}` : ""; };
const DATE_PATTERNS = [
  [/\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:day\s+of\s+)?(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?,?\s+(\d{4})\b/gi, m => isoOf(+m[3], monIdx(m[2]), +m[1])],
  [/\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b/gi, m => isoOf(+m[3], monIdx(m[1]), +m[2])],
  [/\b(\d{1,2})-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*-(\d{4})\b/gi, m => isoOf(+m[3], monIdx(m[2]), +m[1])],
  [/\b(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})\b/g, m => isoOf(+m[3], +m[2] - 1, +m[1])],   // Indian dd/mm/yyyy
];
function findDates(text) {
  const out = [];
  DATE_PATTERNS.forEach(([re, f]) => { for (const m of text.matchAll(re)) { const iso = f(m); if (iso) out.push({ iso, at: m.index, len: m[0].length, raw: m[0] }); } });
  return out.sort((a, b) => a.at - b.at);
}
function sentenceAt(text, at) { const s = text.lastIndexOf(".", at - 1), n1 = text.lastIndexOf("\n", at - 1); const st = Math.max(s, n1) + 1; let e = text.slice(at).search(/[.\n]/); e = e < 0 ? text.length : at + e + 1; return text.slice(st, e).replace(/\s+/g, " ").trim().slice(0, 240); }
const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const minusYearPlusDay = iso => { const d = new Date(iso + "T00:00:00Z"); d.setUTCFullYear(d.getUTCFullYear() - 1); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };

function srcLine(text, needle) {
  if (!needle) return ""; const lines = text.split("\n").map(l => l.replace(/\s+/g, " ").trim()), n = String(needle).slice(0, 25).toLowerCase();
  const i = lines.findIndex(l => l.toLowerCase().includes(n)); return i < 0 ? "" : lines[i].slice(0, 220);
}
function parseLetter(raw) {
  const text = raw.replace(/\r/g, "").replace(/[ \t]+/g, " "), flat = text.replace(/\s+/g, " "), S_ = {}, dates = findDates(flat);
  // period: explicit range, "year ended", or "financial year 2025-26"
  let m = flat.match(/\b(?:period|from)\b[^.]{0,40}?((?:\d|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[^.]{4,30}?)\s+(?:to|till|until|upto|up to|and|-|–)\s+((?:\d|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[^.,;)]{4,30})/i);
  if (m) { const a = findDates(m[1])[0], b = findDates(m[2])[0]; if (a && b && a.iso < b.iso) S_.period = { from: a.iso, to: b.iso, src: sentenceAt(flat, m.index + 5) }; }
  if (!S_.period) { const r = /(?:year|period|quarter|half[- ]year)\s+end(?:ed|ing)\s+(?:on\s+)?/gi; let mm; while ((mm = r.exec(flat))) { const d = findDates(flat.slice(mm.index + mm[0].length, mm.index + mm[0].length + 30))[0]; if (d) { const q = /quarter/i.test(mm[0]), h = /half/i.test(mm[0]); const from = q ? addDays(addDays(d.iso, 1).replace(/-(\d\d)-01$/, (x, mo) => x), -91) : null; S_.period = { from: q || h ? isoMonthsBack(d.iso, q ? 3 : 6) : minusYearPlusDay(d.iso), to: d.iso, src: sentenceAt(flat, mm.index) }; break; } } }
  if (!S_.period) { const f = flat.match(/\b(?:financial year|F\.?Y\.?)\s*(20\d\d)\s*[-–\/]\s*(\d{2,4})\b/i); if (f) S_.period = { from: `${f[1]}-04-01`, to: `${+f[1] + 1}-03-31`, src: sentenceAt(flat, f.index) }; }
  // entity
  const ent = flat.match(/\b(?:internal audit of|audit of|engaged by|appointed by|on behalf of)\s+(?:M\/s\.?\s+)?([A-Z][A-Za-z0-9&.,'\- ]{2,80}?(?:Private Limited|Pvt\.? Ltd\.?|Limited|Ltd\.?|LLP))/) ||
    text.match(/^\s*(?:M\/s\.?\s+)?([A-Z][A-Za-z0-9&.,'\- ]{2,80}?(?:Private Limited|Pvt\.? Ltd\.?|Limited|Ltd\.?|LLP))\s*$/m);
  if (ent) S_.entity = { value: ent[1].replace(/\s+/g, " ").replace(/,$/, "").trim(), src: sentenceAt(flat, Math.max(0, flat.indexOf(ent[1].split(" ")[0]))) };
  // reference and letter date
  const ref = flat.match(/\b(?:Our\s+)?Ref(?:erence)?\.?\s*(?:No\.?)?\s*[:\-]\s*([A-Z0-9][A-Za-z0-9\/\-._]{2,40})/i);
  if (ref) S_.ref = { value: ref[1].replace(/[.,]$/, ""), src: sentenceAt(flat, ref.index) };
  const dl = flat.match(/\bDate(?:d)?\s*[:\-]?\s*/i); if (dl) { const d = findDates(flat.slice(dl.index, dl.index + 40))[0]; if (d) S_.letterDate = { value: d.iso, src: sentenceAt(flat, dl.index) }; }
  if (!S_.letterDate && dates.length && dates[0].at < 400) S_.letterDate = { value: dates[0].iso, src: sentenceAt(flat, dates[0].at) };
  // subject -> assignment name
  const sub = text.match(/\b(?:Sub(?:ject)?|Re)\s*[:\-.]\s*(.{6,120})/i); if (sub) S_.area = { value: sub[1].replace(/\s+/g, " ").replace(/[.;]$/, "").trim(), src: sub[0].trim().slice(0, 200) };
  // addressee
  const to = text.match(/\bTo,?\s*\n\s*(?:The\s+)?([^\n]{3,80})/i); if (to) S_.addressee = { value: to[1].trim(), src: to[0].replace(/\s+/g, " ").trim() };
  // scope areas
  const scopeTxt = (flat.match(/\bscope\b.{0,1200}/i) || [flat])[0];
  const KW = { p2p: /procure|purchas|vendor|payable|supplier/i, o2c: /\bsales\b|order[- ]to[- ]cash|receivable|revenue|customer/i, treasury: /treasury|bank|cash management|fund|borrowing/i,
    inventory: /inventor|stock|stores|physical verification|warehouse/i, yearend: /year[- ]end|closing|financial reporting|trial balance|\bMIS\b|financial statements/i, compliance: /statutory compliance|compliance with (?:laws|statut)|\bGST\b|MSME|tax compliance/i };
  const hits = Object.entries(KW).filter(([, re]) => re.test(scopeTxt)).map(([k]) => k);
  if (/\b(?:all (?:areas|functions|processes)|comprehensive|entire operations)\b/i.test(scopeTxt) || hits.length >= 6) S_.scopes = { value: ["full"], src: sentenceAt(flat, flat.search(/\bscope\b/i)) };
  else if (hits.length) S_.scopes = { value: hits, src: sentenceAt(flat, flat.search(/\bscope\b/i)) };
  // objectives
  const ob = flat.match(/\b(?:objective|purpose)s?\b[^.]{0,20}?(?:is|are|of the (?:engagement|assignment)|:)\s*(?:to\s+)?([^.]{20,500}\.)/i);
  if (ob) { const v = ob[0].replace(/^(?:\d+\.\s*)?(?:objectives?|purpose)\s+(?=the\b)/i, "").trim(); S_.objectives = { value: v.charAt(0).toUpperCase() + v.slice(1), src: ob[0].slice(0, 200) }; }
  // show the source line of the original letter rather than a long run-on sentence
  const lineFor = { entity: S_.entity && S_.entity.value, ref: S_.ref && S_.ref.value, letterDate: S_.letterDate && (text.match(/Date(?:d)?\s*[:\-][^\n]*/i) || [""])[0].slice(0, 12),
    period: S_.period && (S_.period.src.match(/period|year ended|financial year/i) || [""])[0] };
  for (const [k, n] of Object.entries(lineFor)) if (S_[k] && n) { const l = srcLine(text, k === "period" ? S_.period.src.slice(0, 25) : n); if (l) S_[k].src = l; }
  if (S_.period) { const l = srcLine(text, "period") || srcLine(text, "year ended"); if (l && findDates(l).length) S_.period.src = l; }
  if (S_.scopes) { const l = text.split("\n").find(x => /scope covers|scope of (?:the )?(?:work|engagement)|scope includes/i.test(x)); if (l) S_.scopes.src = l.trim().slice(0, 400); }
  Object.values(S_).forEach(o => { if (o && o.src) o.src = o.src.replace(/^(?:\d+\.\s*)?(?:Period|Objectives?|Scope|Purpose)\s+(?=[A-Z])/, ""); });
  if (S_.area && S_.entity) S_.area.value = S_.area.value.replace(new RegExp("\\s+of\\s+(?:M\\/s\\.?\\s+)?" + S_.entity.value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i"), "");
  return S_;
}
function isoMonthsBack(iso, n) { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); d.setUTCMonth(d.getUTCMonth() - n); return d.toISOString().slice(0, 10); }

async function letterText(file, buf) {
  const ext = file.name.split(".").pop().toLowerCase();
  if (ext === "txt" || ext === "eml" || ext === "md") return new TextDecoder().decode(buf);
  if (ext === "docx") { const z = await JSZip.loadAsync(buf); const x = await z.file("word/document.xml").async("string"); return x.replace(/<w:p[ >]/g, "\n$&").replace(/<w:tab\/>/g, " ").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'"); }
  if (ext === "pdf") {
    const pdf = await pdfjsLib.getDocument({ data: new Uint8Array(buf.slice(0)) }).promise; let out = "";
    for (let p = 1; p <= Math.min(pdf.numPages, 10); p++) { const tc = await (await pdf.getPage(p)).getTextContent(); let lastY = null; tc.items.forEach(it => { const y = Math.round(it.transform[5]); out += (lastY !== null && Math.abs(y - lastY) > 2 ? "\n" : " ") + it.str; lastY = y; }); out += "\n"; }
    return out;
  }
  return "";
}
const LETTER_TYPES = ".pdf,.docx,.txt,.eml,.png,.jpg,.jpeg";
function letterCardHtml() {
  const L = S.eng.letter;
  return `<div class="card"><h3>Engagement letter / scope of work (SIA 120)</h3>
    <p class="note" style="margin:-6px 0 10px">Optional but recommended. Upload the signed engagement letter (PDF, Word, text, or an image) or paste its text. The entity, period, reference, assignment name, areas in scope and objectives are read from it and filled into any empty field automatically; anything you have already typed is kept, and Undo restores the earlier values. Prepared by and Reviewed by stay with you.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap"><b style="min-width:150px">1. Engagement letter</b><button class="btn ghost small" id="elPick">Choose letter file</button>
      <input type="file" id="elFile" accept="${LETTER_TYPES}" hidden>${L ? `<span class="note">Loaded: <b>${esc(L.name)}</b> · SHA-256 ${esc(L.hash.slice(0, 16))}…</span><a href="#" data-elremove="letter" class="note">Remove</a>` : ""}</div>
    <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:6px"><b style="min-width:150px">2. Supplementary note</b><button class="btn ghost small" id="elNotePick">Choose note file (Notepad .txt, PDF, Word)</button><button class="btn ghost small" id="elPasteBtn">Paste text</button>
      <input type="file" id="elNoteFile" accept="${LETTER_TYPES}" hidden>${S.eng.note ? `<span class="note">Loaded: <b>${esc(S.eng.note.name)}</b> · SHA-256 ${esc(S.eng.note.hash.slice(0, 16))}…</span><a href="#" data-elremove="note" class="note">Remove</a>` : `<span class="note">For details the letter does not give; it fills only fields that are still empty.</span>`}</div>
    <div id="elPaste" class="hidden" style="margin-top:8px"><textarea id="elText" placeholder="Paste the full text of the engagement letter here"></textarea><button class="btn primary small" id="elRead" style="margin-top:6px">Read this text</button></div>
    <div id="elOut">${L ? `<h4 style="margin:12px 0 0">From the engagement letter</h4>` + letterSuggestHtml(L, "letter") : ""}${S.eng.note ? `<h4 style="margin:12px 0 0">From the supplementary note</h4>` + letterSuggestHtml(S.eng.note, "note") : ""}</div></div>`;
}
const LETTER_FIELDS = [["entity", "Entity name"], ["period", "Period"], ["ref", "Engagement reference"], ["letterDate", "Date of the letter"], ["area", "Assignment / area name"], ["addressee", "Addressed to"], ["scopes", "Areas in scope"], ["objectives", "Engagement objectives"]];
function letterSuggestHtml(L, slot = "letter") {
  const sg = L.suggest || {}, img = L.dataUrl && /^data:image/.test(L.dataUrl);
  const shown = v => v.from ? `${fmtDate(v.from)} to ${fmtDate(v.to)}` : Array.isArray(v.value) ? v.value.map(s => (S.config.scopes.find(x => x.id === s) || { name: s }).name).join(", ") : /^\d{4}-\d{2}-\d{2}$/.test(v.value) ? fmtDate(v.value) : v.value;
  const st = L.applyState || {}, lbl = { applied: `<span class="pill g">Applied</span>`, same: `<span class="pill n">Already the same</span>`, kept: `<span class="pill a">Your entry kept</span>`, info: `<span class="note">For the report citation</span>` };
  const rows = LETTER_FIELDS.filter(([k]) => sg[k]).map(([k, label]) => `<tr><td><b>${label}</b></td><td>${esc(shown(sg[k]))}</td><td>${lbl[st[k]] || lbl.info}${st[k] === "kept" ? ` <a href="#" data-eluse="${slot}|${k}">Use this value</a>` : ""}</td><td class="note">“${esc(sg[k].src || "")}”</td></tr>`).join("");
  const miss = LETTER_FIELDS.filter(([k]) => !sg[k] && !["letterDate", "addressee"].includes(k)).map(([, l]) => l);
  return `${img ? `<div class="row" style="gap:14px;align-items:flex-start;margin-top:10px"><img src="${L.dataUrl}" style="max-width:420px;max-height:520px;border:1px solid var(--line);border-radius:6px"><div class="warnbox" style="flex:1">This letter is an image, so its text cannot be read yet. Please fill the engagement details below while looking at the letter. The image is kept with the engagement as evidence of the agreed scope.</div></div>` : ""}
    ${rows ? `<table class="t" style="margin-top:10px"><thead><tr><th>Field</th><th>Read from the letter</th><th>Status</th><th>Taken from</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="row" style="margin-top:8px"><span class="note">${slot === "note" ? "Fields that were still empty were filled from this note" : "Empty fields were filled from the letter"}; anything already filled was kept. Undo puts back only what ${slot === "note" ? "this note" : "the letter"} filled. Check the details below before saving.${miss.length ? ` Not found in the letter: ${miss.join(", ")}.` : ""}</span><span class="spacer"></span>${L.before ? `<button class="btn ghost small" data-elundo="${slot}">Undo the ${slot === "note" ? "note" : "letter"} values</button>` : ""}</div>` : !img ? `<div class="warnbox" style="margin-top:10px">No engagement details could be recognised in this letter. Please fill them yourself.</div>` : ""}`;
}
function bindLetter(v) {
  const pick = $("#elPick"); if (!pick) return;
  pick.onclick = () => $("#elFile").click();
  $("#elPasteBtn").onclick = () => $("#elPaste").classList.toggle("hidden");
  $("#elNotePick").onclick = () => $("#elNoteFile").click();
  $("#elFile").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; await loadLetter(f.name, await f.arrayBuffer(), f, null, "letter"); };
  $("#elNoteFile").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; await loadLetter(f.name, await f.arrayBuffer(), f, null, "note"); };
  $("#elRead").onclick = async () => { const t = $("#elText").value; if (t.trim().length < 15) { toast("Please paste the text."); return; } await loadLetter("Pasted note text.txt", new TextEncoder().encode(t).buffer, { name: "pasted.txt" }, t, "note"); };
  v.querySelectorAll("[data-elremove]").forEach(a => a.onclick = ev => { ev.preventDefault(); const sl = a.dataset.elremove; logEvent(sl === "note" ? "Supplementary note removed" : "Engagement letter removed", S.eng[sl].name); readSetup(); S.eng[sl] = null; renderSetup(); });
  v.querySelectorAll("[data-eluse]").forEach(a => a.onclick = ev => { ev.preventDefault(); const [sl, k] = a.dataset.eluse.split("|"); readSetup(); setFromLetter(k, sl); S.eng[sl].applyState[k] = "applied"; S.eng.confirmed = false; logEvent(`Engagement detail taken from the ${sl === "note" ? "supplementary note" : "letter"}`, k); renderSetup(); updateHeader(); });
  v.querySelectorAll("[data-elundo]").forEach(b => b.onclick = () => { const sl = b.dataset.elundo, X = S.eng[sl]; readSetup(); Object.entries(X.applyState).filter(([, st]) => st === "applied").forEach(([k]) => LETTER_KEYS[k].forEach(f => S.eng[f] = X.before[f])); X.before = null; X.applyState = {}; S.eng.confirmed = false; logEvent(`${sl === "note" ? "Note" : "Letter"} values undone`, "Engagement details restored to what they were before it was loaded"); renderSetup(); updateHeader(); });
}
async function loadLetter(name, buf, file, pasted, slot = "letter") {
  readSetup();
  const ext = name.split(".").pop().toLowerCase(), hash = await sha256(buf);
  let text = pasted || "", dataUrl = "";
  try { if (!pasted) text = await letterText({ name }, buf); } catch (e) { text = ""; }
  if (["png", "jpg", "jpeg"].includes(ext) || (ext === "pdf" && text.replace(/\s/g, "").length < 40)) {
    if (["png", "jpg", "jpeg"].includes(ext)) dataUrl = await new Promise(r => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(new Blob([buf], { type: ext === "png" ? "image/png" : "image/jpeg" })); });
    else dataUrl = await pdfFirstPageImage(buf);
  }
  S.eng[slot] = { name, hash, size: buf.byteLength, text: text.slice(0, 60000), dataUrl, suggest: text ? parseLetter(text) : {}, loaded: nowIso(), applied: null };
  logEvent(slot === "note" ? "Supplementary note loaded" : "Engagement letter loaded", `${name}; SHA-256 ${hash}; ${Object.keys(S.eng[slot].suggest).length} value(s) recognised${dataUrl ? "; image shown for manual entry" : ""}`);
  autoApplyLetter(slot); renderSetup(); updateHeader();
}
async function pdfFirstPageImage(buf) {
  try { const pdf = await pdfjsLib.getDocument({ data: new Uint8Array(buf.slice(0)) }).promise, pg = await pdf.getPage(1), vp = pg.getViewport({ scale: 1.3 }), c = document.createElement("canvas"); c.width = vp.width; c.height = vp.height; await pg.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise; return c.toDataURL("image/jpeg", 0.8); } catch (e) { return ""; }
}
const LETTER_KEYS = { entity: ["entity"], period: ["periodFrom", "periodTo"], ref: ["ref"], area: ["area"], scopes: ["scopes"], objectives: ["objectives"] };
function letterValue(k, slot = "letter") { const sg = S.eng[slot].suggest[k]; return k === "period" ? [sg.from, sg.to] : k === "scopes" ? [sg.value.slice()] : [sg.value]; }
function setFromLetter(k, slot = "letter") { LETTER_KEYS[k].forEach((f, i) => S.eng[f] = letterValue(k, slot)[i]); }
function autoApplyLetter(slot = "letter") {
  const e = S.eng, L = e[slot], used = [], kept = []; L.applyState = {}; L.before = {};
  Object.values(LETTER_KEYS).flat().forEach(f => L.before[f] = Array.isArray(e[f]) ? e[f].slice() : e[f]);
  const isEmpty = f => Array.isArray(e[f]) ? !e[f].length : !e[f] || (f === "objectives" && e[f] === DEFAULT_OBJ.internal);
  for (const k of Object.keys(LETTER_KEYS)) {
    if (!L.suggest[k]) continue;
    const fs = LETTER_KEYS[k], vals = letterValue(k, slot), same = fs.every((f, i) => JSON.stringify(e[f]) === JSON.stringify(vals[i]));
    if (same) L.applyState[k] = "same"; else if (fs.every(isEmpty)) { setFromLetter(k, slot); L.applyState[k] = "applied"; used.push(k); } else { L.applyState[k] = "kept"; kept.push(k); }
  }
  L.applied = nowIso(); if (used.length) e.confirmed = false;
  logEvent(`Engagement details filled from the ${slot === "note" ? "supplementary note" : "letter"}`, `${used.join(", ") || "nothing new"}${kept.length ? "; your entries kept for " + kept.join(", ") : ""}. To be checked before saving.`);
}
function letterPeriodWarning(from, to) {
  const L = S.eng.letter; if (!L || !L.suggest || !L.suggest.period || !from || !to) return "";
  const p = L.suggest.period; return p.from !== from || p.to !== to ? `The period differs from the engagement letter (${fmtDate(p.from)} to ${fmtDate(p.to)}).` : "";
}
function letterCitation() { const L = S.eng.letter, N = S.eng.note; if (!L) return N ? `Scope details as per note ${N.name} (SHA-256 ${N.hash.slice(0, 16)}).` : ""; const s = L.suggest || {}; return `Scope as per engagement letter${s.ref ? " ref. " + s.ref.value : S.eng.ref ? " ref. " + S.eng.ref : ""}${s.letterDate ? ", dated " + fmtDate(s.letterDate.value) : ""} (${L.name}, SHA-256 ${L.hash.slice(0, 16)})${N ? `, supplemented by note ${N.name} (SHA-256 ${N.hash.slice(0, 16)})` : ""}.`; }

// ---------------------------------------------------------------- evidence attachments on a red flag
const EVIDENCE_MAX = 8 * 1024 * 1024;
function evidenceHtml(f) {
  const list = S.evidence[f.key] || [];
  return `<div class="evid">${list.map((a, i) => `<span class="evchip" title="SHA-256 ${esc(a.hash)}\nAttached by ${esc(a.by)} on ${fmtTime(a.time)}">${/^image\//.test(a.type) ? `<img src="${a.dataUrl}">` : "📎"}<a href="#" data-evopen="${esc(f.key)}|${i}">${esc(a.caption || a.name)}</a><a href="#" class="note" data-evdel="${esc(f.key)}|${i}" title="Remove">✕</a></span>`).join("")}
    <a href="#" class="note" data-evadd="${esc(f.key)}">+ Attach evidence (screenshot, PDF, email)</a></div>`;
}
function bindEvidence(v, redraw) {
  let inp = $("#evFile"); if (!inp) { inp = document.createElement("input"); inp.type = "file"; inp.id = "evFile"; inp.multiple = true; inp.hidden = true; document.body.appendChild(inp); }
  v.querySelectorAll("[data-evadd]").forEach(a => a.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); inp.dataset.key = a.dataset.evadd; inp.value = ""; inp.click(); });
  inp.onchange = async () => {
    const key = inp.dataset.key;
    for (const f of inp.files) {
      if (f.size > EVIDENCE_MAX) { toast(`${f.name} is larger than 8 MB and was not attached.`); continue; }
      const buf = await f.arrayBuffer(), hash = await sha256(buf), caption = prompt(`Caption for ${f.name} (what does it show?)`, f.name.replace(/\.[^.]+$/, "")) || f.name;
      const dataUrl = await new Promise(r => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(new Blob([buf], { type: f.type || "application/octet-stream" })); });
      (S.evidence[key] = S.evidence[key] || []).push({ name: f.name, type: f.type || "", size: f.size, hash, caption, by: S.eng.preparedBy || "", time: nowIso(), dataUrl });
      logEvent("Evidence attached", `${key}: ${f.name} – ${caption}; SHA-256 ${hash}`);
    }
    redraw();
  };
  v.querySelectorAll("[data-evopen]").forEach(a => a.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); const [k, i] = a.dataset.evopen.split("|"), x = S.evidence[k][+i]; fetch(x.dataUrl).then(r => r.blob()).then(b => window.open(URL.createObjectURL(b), "_blank")); });
  v.querySelectorAll("[data-evdel]").forEach(a => a.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); const [k, i] = a.dataset.evdel.split("|"), x = S.evidence[k][+i]; if (!confirm(`Remove the attachment "${x.caption}"? The run log keeps a record that it was attached.`)) return; S.evidence[k].splice(+i, 1); logEvent("Evidence removed", `${k}: ${x.name}; SHA-256 ${x.hash}`); redraw(); });
}
const evidenceList = key => (S.evidence[key] || []).map(a => `${a.caption || a.name} (${a.name}, SHA-256 ${a.hash.slice(0, 16)})`);
