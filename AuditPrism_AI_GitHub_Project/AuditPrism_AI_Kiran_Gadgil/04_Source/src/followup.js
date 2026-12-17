/* AuditPrism AI - Prior audit reports and follow-up (SIA 210 para 4.3(a), SIA 290 para A5(e), SIA 310 para A2),
   auditor's observations (SIA 230 para 4.1), auditor's notes on red flags (SIA 250 para 4.2) and report-level remarks
   (limitations encountered: SIA 310 para 4.2; other matters: the auditor's choice).
   Reports are read offline from their text: points are found from the report's structure and cue words, classified by
   keyword lists in thresholds.json, and refined by what the auditor confirms, rejects or corrects ("learning file").
   There is no language model: every suggestion is confirmed by the auditor. */
"use strict";

S.prior = S.prior || { reports: [], items: [], learn: { cycles: {}, tests: {}, rejected: [] } };
S.obs = S.obs || []; S.notes = S.notes || {};
const PRIOR_TYPES = ["Internal audit", "Statutory auditor's report (incl. CARO)", "Cost audit", "Secretarial audit", "GST audit", "Tax audit", "Other"];
const PRIOR_STATUS = ["Open", "Partly implemented", "Closed"];
const OBS_METHODS = ["Walkthrough", "Inspection of documents", "Inquiry / interview", "Physical visit or count", "Observation of a process", "Other"];
const ALL_CYCLES = [...CYCLES, "Compliance"];
const CYCLE_DEPT = { "Procure-to-Pay": "Purchase", "Order-to-Cash": "Sales & Marketing", "Inventory": "Materials / Stores", "Treasury": "Treasury", "Record-to-Report": "Accounts & Finance", "Compliance": "Accounts & Finance" };
const PRIOR_STOP = new Set(("the and for with that this from were was are has have had not been which into their there than other such also any all its our out per under within upon over more less made make being some each only same these those they them were should would could shall will must may might company audit report reports observed observation noted noticed during year period amount amounts rupees lakh lakhs crore crores required ensure recommend recommended recommendation action target status responsible date management response comment comments point found further review reviewed process processes system systems control controls following relevant necessary appropriate time timely matter matters case cases instances instance where whether certain various total number details").split(" "));
const sigWords = s => [...new Set(String(s || "").toLowerCase().replace(/[^a-z0-9\s-]/g, " ").split(/\s+/).filter(w => w.length >= 4 && !PRIOR_STOP.has(w) && !/^\d+$/.test(w)))];
const jacc = (a, b) => { const A = new Set(a), B = new Set(b); const i = [...A].filter(x => B.has(x)).length; return A.size + B.size ? i / (A.size + B.size - i) : 0; };
const priorConfirmed = () => S.prior.items.filter(i => i.confirmed);
const PID = () => "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

// ---------------------------------------------------------------- reading a report
async function priorText(file, buf) {
  const ext = file.name.split(".").pop().toLowerCase();
  if (["txt", "md", "eml"].includes(ext)) return new TextDecoder().decode(buf);
  if (ext === "docx") { const z = await JSZip.loadAsync(buf); const x = await z.file("word/document.xml").async("string"); return x.replace(/<w:p[ >]/g, "\n$&").replace(/<w:tab\/>/g, " ").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'"); }
  if (ext === "pdf") {
    const pdf = await pdfjsLib.getDocument({ data: new Uint8Array(buf.slice(0)) }).promise; let out = "";
    priorText.pages = [Math.min(pdf.numPages, 200), pdf.numPages];
    for (let p = 1; p <= Math.min(pdf.numPages, 200); p++) { const tc = await (await pdf.getPage(p)).getTextContent(); let lastY = null; tc.items.forEach(it => { const y = Math.round(it.transform[5]); out += (lastY !== null && Math.abs(y - lastY) > 2 ? "\n" : " ") + it.str; lastY = y; }); out += "\n"; }
    return out;
  }
  if (["xlsx", "xls", "csv"].includes(ext)) { const wb = XLSX.read(buf, { type: "array", cellDates: true }); return wb.SheetNames.map(n => XLSX.utils.sheet_to_csv(wb.Sheets[n], { FS: " | " })).join("\n"); }
  return "";
}
function guessType(text, name) {
  const t = (text.slice(0, 4000) + " " + name).toLowerCase();
  if (/cost audit|cost auditor|cra-3|cost records/.test(t)) return "Cost audit";
  if (/secretarial audit|mr-3|company secretary in practice/.test(t)) return "Secretarial audit";
  if (/gst audit|gstr-9c|reconciliation statement under gst/.test(t)) return "GST audit";
  if (/tax audit|form 3cd|section 44ab/.test(t)) return "Tax audit";
  if (/independent auditor'?s report|caro|companies \(auditor'?s report\) order|statutory auditor|basis for (qualified|adverse) opinion/.test(t)) return "Statutory auditor's report (incl. CARO)";
  if (/internal audit/.test(t)) return "Internal audit";
  return "Other";
}
function guessYear(text, name) {
  const m = (name + " " + text.slice(0, 3000)).match(/(?:FY|F\.Y\.|financial year|year ended)\s*:?\s*(20\d{2})\s*[-–\/]\s*(\d{2,4})/i) || (name + " " + text.slice(0, 3000)).match(/\b(20\d{2})[-–](\d{2})\b/);
  return m ? `${m[1]}-${String(m[2]).slice(-2)}` : "";
}
// structured import: an Excel/CSV register (Action Taken Report) with an "observation" column
function priorFromSheet(buf, name) {
  let wb; try { wb = XLSX.read(buf, { type: "array", cellDates: true }); } catch (e) { return null; }
  const rows = XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, raw: false, defval: "" });
  const hi = rows.findIndex(r => r.filter(c => String(c).trim()).length >= 3 && r.some(c => /^\s*(observations?|findings?|issues?|audit points?)\b/i.test(String(c)))); if (hi < 0) return null;
  const H = rows[hi].map(c => String(c).toLowerCase()), col = re => H.findIndex(h => re.test(h));
  const C = { type: col(/type|source|report/), year: col(/year|fy\b|period/), ref: col(/ref|^no\b|sr|point no|s\.? ?no/), obs: col(/observation|finding|issue|audit point/), area: col(/area|cycle|process|function/), dept: col(/department|dept/), pri: col(/priority|rating|risk/), act: col(/action|response|comment/), owner: col(/owner|responsib/), target: col(/target|timeline|due/), status: col(/status/) };
  const g = (r, k) => C[k] >= 0 ? String(r[C[k]] || "").trim() : "";
  return rows.slice(hi + 1).filter(r => g(r, "obs").length > 5).map(r => {
    const text = g(r, "obs"), cyc = ALL_CYCLES.find(c => c.toLowerCase() === g(r, "area").toLowerCase()) || classifyPrior(text);
    const td = typeof findDates === "function" ? findDates(g(r, "target"))[0] : null;
    return { id: PID(), reportId: null, source: PRIOR_TYPES.find(t => t.toLowerCase().startsWith(g(r, "type").toLowerCase().slice(0, 6))) || g(r, "type") || "Internal audit", year: g(r, "year"), ref: g(r, "ref"), text, title: firstSentence(text),
      cycle: cyc, dept: g(r, "dept") || CYCLE_DEPT[cyc] || "", priority: /high|critical/i.test(g(r, "pri")) ? "High" : /low/i.test(g(r, "pri")) ? "Low" : "Medium", action: g(r, "act"), owner: g(r, "owner"), target: td ? td.iso : "",
      status: /closed|implemented|complied/i.test(g(r, "status")) && !/partly|partial|not/i.test(g(r, "status")) ? "Closed" : /partly|partial|progress/i.test(g(r, "status")) ? "Partly implemented" : "Open",
      codes: codesIn(text), tests: testsFor(text), origin: "Excel import (" + name + ")", confirmed: true };
  });
}
// the title of a point: its first sentence that reads like an observation (cue words), otherwise its first sentence
const firstSentence = s => { const t = String(s).replace(/\s+/g, " ").trim(), sents = t.split(/(?<=[.;])\s+(?=[A-Z(])/).filter(x => x.length >= 15), cues = TH().priorCueWords || [];
  const pick = sents.find(x => cues.some(c => x.toLowerCase().includes(c))) || sents[0] || t; return (pick.length > 170 ? pick.slice(0, 167) + "…" : pick).replace(/[.;]$/, ""); };
const codesIn = s => [...new Set((String(s).match(/\b[VCE]\d{4}\b|\b(?:RM|CMP|FG)-\d{3}\b|\b\d{6}\b/g) || []))];
function classifyPrior(text) {
  const t = " " + String(text).toLowerCase() + " ", W = TH().priorAreaWords || {}, L = S.prior.learn.cycles || {}, words = sigWords(text);
  const sc = ALL_CYCLES.map(c => [c, (W[c] || []).reduce((a, w) => a + (t.includes(w) ? 2 : 0), 0) + words.reduce((a, w) => a + ((L[c] || {})[w] || 0), 0)]).sort((a, b) => b[1] - a[1]);
  return sc[0][1] > 0 ? sc[0][0] : "Record-to-Report";
}
function testsFor(text) {
  const t = " " + String(text).toLowerCase() + " ", W = TH().priorTestWords || {}, L = S.prior.learn.tests || {}, words = new Set(sigWords(text));
  const fixed = Object.entries(W).filter(([, ws]) => ws.some(w => t.includes(w))).map(([id]) => id);
  const learned = Object.entries(L).filter(([, ws]) => Object.entries(ws).filter(([w, n]) => n >= 1 && words.has(w)).length >= 2).map(([id]) => id);
  return [...new Set([...fixed, ...learned])];
}
// split the text into numbered points; keep those that read like audit observations
function priorPoints(text, rep) {
  const lines = String(text).replace(/\r/g, "").split("\n").map(l => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  const START = /^(?:(?:observation|finding|point|issue|para(?:graph)?)\s*(?:no\.?)?\s*[:#-]?\s*\d+[.):-]?|\d{1,2}(?:\.\d{1,2}){0,2}[.)]|\(?[ivx]{1,5}\)(?:\s*\([a-h]\))?|\([a-h]\)|clause\s*(?:3\s*)?\(?[ivx]{1,5}\)?(?:\s*\([a-h]\))?)\s+/i;
  const FIELD = /^(management(?:'s)? (?:response|comments?|reply)|action (?:plan|taken)|agreed action|responsib(?:ility|le person)|owner|target date|timeline|due date|status|priority|risk rating|rating)\s*[:\-–]\s*(.*)$/i;
  const SECTION = /^(?:key )?(observations?|findings?|qualifications?|basis for (?:qualified|adverse) opinion|emphasis of matters?|audit (?:observations|comments)|detailed observations|deficienc(?:y|ies))\b/i;
  const END = /^(for and on behalf|for [A-Z][A-Za-z&.,' ]+(?:associates|& co|chartered|cost accountants|llp)|yours (?:faithfully|truly|sincerely)|place\s*:|signature|\(fictitious|annexure\b)/i;
  const blocks = []; let cur = null, inSection = false;
  lines.forEach(l => {
    if (END.test(l)) { cur = null; return; }
    if (SECTION.test(l) && l.length < 80) { inSection = true; return; }
    const st = l.match(START), fd = l.match(FIELD);
    if (st && !fd) { const lb = st[0].trim().replace(/[.:-]$/, ""), num = lb.match(/^(?:observation|finding|point|issue|para(?:graph)?)\D*(\d+)/i); cur = { label: num ? num[1] : /^\d/.test(lb) ? lb.replace(/\)$/, "") : lb, body: [l.slice(st[0].length)], fields: {}, inSection }; blocks.push(cur); }
    else if (cur && fd) cur.fields[fd[1].toLowerCase()] = fd[2];
    else if (cur) { const k = Object.keys(cur.fields).pop(); if (k && /response|comment|reply|action/.test(k) && !/[.;]$/.test(cur.fields[k]) && cur.fields[k].length < 400) cur.fields[k] += " " + l; else if (!k) cur.body.push(l); }
  });
  const cues = (TH().priorCueWords || []), rej = S.prior.learn.rejected || [];
  let skipped = 0, noCue = 0;
  const out = blocks.map(b => ({ ...b, text: b.body.join(" ").replace(/\s+/g, " ").trim() })).filter(b => b.text.length >= 40).map(b => {
    const low = b.text.toLowerCase(), hits = cues.filter(c => low.includes(c)).length;
    if (!(hits >= 1 || b.inSection)) { noCue++; return null; }
    const sig = sigWords(b.text); if (rej.some(r => jacc(sig, r) >= 0.6)) { skipped++; return null; }
    const f = b.fields, fv = re => { const k = Object.keys(f).find(x => re.test(x)); return k ? f[k].trim() : ""; };
    const td = typeof findDates === "function" ? findDates(fv(/target|timeline|due/))[0] : null, stt = fv(/status/), pri = fv(/priority|rating/) + " " + low.slice(0, 200);
    const text = b.text.slice(0, 1500), cyc = classifyPrior(text);
    return { id: PID(), reportId: rep.id, source: rep.type, year: rep.year, ref: b.label, text, title: firstSentence(text), cycle: cyc, dept: CYCLE_DEPT[cyc] || "",
      priority: /\b(high|critical|major)\b/i.test(pri) ? "High" : /\blow\b/i.test(fv(/priority|rating/)) ? "Low" : "Medium", action: fv(/response|comment|reply|action/), owner: fv(/responsib|owner/), target: td ? td.iso : "",
      status: /closed|implemented|complied/i.test(stt) && !/partly|partial|not|pending/i.test(stt) ? "Closed" : /partly|partial|progress/i.test(stt) ? "Partly implemented" : "Open",
      codes: codesIn(text), tests: testsFor(text), origin: "Suggested from " + rep.name, confirmed: false };
  }).filter(Boolean);
  rep.skipped = skipped; rep.noCue = noCue; rep.blocks = blocks.length; return out;
}
async function addPriorFiles(files) {
  for (const file of files) {
    const buf = await file.arrayBuffer(), hash = await sha256(buf);
    if (S.prior.reports.some(r => r.hash === hash)) { toast(`${file.name} is already loaded.`); continue; }
    const ext = file.name.split(".").pop().toLowerCase();
    const rows = ["xlsx", "xls", "csv"].includes(ext) ? priorFromSheet(buf, file.name) : null;
    let text = ""; priorText.pages = null; try { text = rows ? "" : await priorText(file, buf); } catch (e) { text = ""; }
    const rep = { id: PID(), name: file.name, hash, size: file.size, type: rows ? "Register (Excel)" : guessType(text, file.name), year: guessYear(text, file.name), added: nowIso(), by: S.eng.preparedBy || "" };
    let items = rows || (text.trim().length > 50 ? priorPoints(text, rep) : []);
    if (rows) items.forEach(i => i.reportId = rep.id);
    rep.points = items.length; rep.readable = !!rows || text.trim().length > 50; if (priorText.pages) { rep.pagesRead = priorText.pages[0]; rep.pages = priorText.pages[1]; }
    S.prior.reports.push(rep); S.prior.items.push(...items);
    logEvent("Prior audit report added", `${file.name} (${rep.type}${rep.year ? ", " + rep.year : ""}); SHA-256 ${hash.slice(0, 16)}; ${rows ? items.length + " point(s) imported from the register" : rep.readable ? items.length + " point(s) suggested" + (rep.skipped ? `, ${rep.skipped} skipped as similar to points rejected earlier` : "") + `; ${rep.noCue || 0} numbered paragraph(s) not suggested (no observation wording)` + (rep.pages ? `; pages read ${rep.pagesRead} of ${rep.pages}` : "") : "no readable text (a scan): add its points by hand"}`);
  }
  if (S.results && S.results.A) buildReportD(); renderFollowup();
}

// ---------------------------------------------------------------- learning (stays on this computer; exportable)
function learnCycle(item, to, from) {
  const L = S.prior.learn.cycles; sigWords(item.text).slice(0, 30).forEach(w => { (L[to] = L[to] || {})[w] = Math.min(5, ((L[to] || {})[w] || 0) + 1); if (from && from !== to) (L[from] = L[from] || {})[w] = Math.max(-3, ((L[from] || {})[w] || 0) - 0.5); });
}
function learnTests(item, added) { const L = S.prior.learn.tests; added.forEach(id => sigWords(item.text).slice(0, 20).forEach(w => { (L[id] = L[id] || {})[w] = Math.min(5, ((L[id] || {})[w] || 0) + 1); })); }
function learnReject(item) { S.prior.learn.rejected.push(sigWords(item.text).slice(0, 40)); if (S.prior.learn.rejected.length > 500) S.prior.learn.rejected.shift(); }
function exportLearning() {
  const L = S.prior.learn, n = Object.values(L.cycles).reduce((a, o) => a + Object.keys(o).length, 0) + Object.values(L.tests).reduce((a, o) => a + Object.keys(o).length, 0);
  download(`AuditPrism_Learning_${new Date().toISOString().slice(0, 10)}.json`, new Blob([JSON.stringify({ type: "auditprism-learning", version: APP_VERSION, saved: nowIso(), learn: L }, null, 1)], { type: "application/json" }));
  logEvent("Learning file exported", `${n} learned word weight(s), ${L.rejected.length} rejected pattern(s)`);
}
async function importLearning(file) {
  const d = JSON.parse(await file.text()); if (d.type !== "auditprism-learning") return alert("This is not an AuditPrism learning file.");
  const L = S.prior.learn; ["cycles", "tests"].forEach(k => Object.entries(d.learn[k] || {}).forEach(([c, ws]) => Object.entries(ws).forEach(([w, n]) => { (L[k][c] = L[k][c] || {})[w] = Math.max(-3, Math.min(5, (L[k][c][w] || 0) + n)); })));
  L.rejected.push(...(d.learn.rejected || [])); L.rejected = L.rejected.slice(-500);
  logEvent("Learning file loaded", file.name); toast("Learning file loaded: new suggestions will use it."); renderFollowup();
}

// ---------------------------------------------------------------- repeat observations (used by Report D)
function priorMatches(x) {
  const items = priorConfirmed(); if (!items.length) return [];
  const ftxt = `${x.f.title} ${x.f.detail}`, fcodes = new Set(codesIn(ftxt));
  if (x.f.obs) { const fw = sigWords(ftxt); return items.filter(i => i.cycle === x.f.cycle && sigWords(i.text).filter(w => fw.includes(w)).length >= 3).map(i => ({ item: i, why: "same area and wording" })); }
  return items.filter(i => (i.tests || []).includes(x.test)).map(i => { const same = (i.codes || []).filter(c => fcodes.has(c)); return { item: i, same: same.length > 0, why: same.length ? `same type of issue and the same ${same.join(", ")}` : "same type of issue; the earlier report does not name this party or item" }; });
}
function repeatText(x) {
  if (!x || !x.repeat || !x.repeat.length) return "";
  const one = m => { const i = m.item; return `${i.source}${i.year ? " " + i.year : ""}${i.ref ? ", point " + i.ref : ""}: "${i.title}"${i.action ? `; agreed action: ${i.action.replace(/[.;\s]+$/, "")}` : ""}${i.target ? `; target ${fmtDate(i.target)}` : ""}; status recorded: ${i.status}`; };
  return `Repeat of an earlier observation (${x.repeat[0].why}): reported in ${x.repeat.slice(0, 2).map(one).join(" | ")}${x.repeat.length > 2 ? ` and ${x.repeat.length - 2} more` : ""}.`;
}
const dFor = key => S.results && S.results.D ? S.results.D.all.find(x => x.f.key === key) : null;
// the text printed for a red flag: its detail, a repeat comment and the auditor's note if marked for printing
// short: the consolidated report prints the observation's root cause and recommendation on their own lines
function detailText(xOrF, short) {
  const x = xOrF.f ? xOrF : dFor(xOrF.key), f = xOrF.f || xOrF, n = S.notes[f.key], o = f.obs;
  const obsExtra = o && !short ? `${o.rootCause ? ` Root cause: ${o.rootCause}.` : ""}${o.recommendation ? ` Recommendation: ${o.recommendation}.` : ""}` : "";
  return [f.detail + obsExtra, repeatText(x), n && n.print && n.text ? `Auditor's note: ${n.text}` : ""].filter(Boolean).join(" ");
}

// ---------------------------------------------------------------- auditor's observations (become red flags in Report D)
function obsFindings() {
  return S.obs.map((o, i) => ({ key: "obs:" + o.id, sev: o.sev, restricted: !!o.restricted, title: o.title, amount: +o.amount || 0, rows: [], dept: o.dept, cycle: o.cycle, obs: o,
    detail: o.detail }));
}
function addObservation(o) {
  o.id = o.id || ("O" + (S.obs.reduce((m, x) => Math.max(m, +String(x.id).slice(1) || 0), 0) + 1)); o.by = o.by || (S.memberPack ? S.memberPack.member : S.eng.preparedBy || ""); o.time = nowIso();
  const i = S.obs.findIndex(x => x.id === o.id); if (i >= 0) S.obs[i] = o; else S.obs.push(o);
  if (!S.findingStatus["obs:" + o.id]) setFindingStatus("obs:" + o.id, FSTATUS.internal[1], "Auditor's own observation");
  logEvent(i >= 0 ? "Auditor's observation edited" : "Auditor's observation added", `${o.id} [${o.sev}] ${o.title} – ${o.cycle}; found by ${o.method}${o.restricted ? "; restricted" : ""}`);
  if (S.results && S.results.A) buildReportD();
}

// ---------------------------------------------------------------- notes on red flags (Tests & reports page)
function noteHtml(f) {
  if (f.obs) return "";
  const n = S.notes[f.key] || {}, x = dFor(f.key), rep = repeatText(x);
  return `${rep ? `<div class="warnbox" style="margin-top:8px;font-size:12.5px">↻ ${esc(rep)}</div>` : ""}
    <div style="margin-top:8px"><textarea data-note="${esc(f.key)}" rows="2" placeholder="Auditor's note (e.g. discussed with the purchase head; refund received in May)" style="font-size:12.5px;width:100%">${esc(n.text || "")}</textarea>
    <label class="note row" style="gap:6px"><input type="checkbox" data-noteprint="${esc(f.key)}" ${n.print ? "checked" : ""}> Print this note in the reports (otherwise it stays in the working papers)</label></div>`;
}
document.addEventListener("change", ev => {
  const t = ev.target; if (!t || !t.dataset) return;
  if (t.dataset.note !== undefined) { const k = t.dataset.note, n = S.notes[k] = S.notes[k] || {}; n.text = t.value.trim(); n.by = S.memberPack ? S.memberPack.member : S.eng.preparedBy || ""; n.time = nowIso(); logEvent("Auditor's note", `${k}: ${n.text.slice(0, 160)}`); }
  if (t.dataset.noteprint !== undefined) { const k = t.dataset.noteprint, n = S.notes[k] = S.notes[k] || {}; n.print = t.checked; logEvent("Auditor's note", `${k}: ${t.checked ? "to be printed in the reports" : "working papers only"}`); }
});

// ---------------------------------------------------------------- page
let priorShowAll = false, obsEdit = null;
function renderFollowup() {
  const v = $("#view-followup"); if (!v) return;
  const P = S.prior, sug = P.items.filter(i => !i.confirmed), conf = priorConfirmed(), D = S.results && S.results.D;
  const repeatsOf = i => D ? D.all.filter(x => (x.repeat || []).some(m => m.item.id === i.id)).map(x => x.ref) : [];
  const shown = priorShowAll ? P.items : P.items.slice(0, 60), cycOpt = c => ALL_CYCLES.map(o => `<option ${o === c ? "selected" : ""}>${o}</option>`).join("");
  const O = obsEdit ? S.obs.find(o => o.id === obsEdit) || {} : {};
  v.innerHTML = `<h2>Prior reports &amp; observations</h2>
  <p class="lead">Follow up what earlier audits reported, and add the team's own observations. Prior reports are read on this computer from their text: AuditPrism suggests the points and their area from the report's structure and keywords, and adjusts its keyword weights when you keep or reject a point, or change its area or tests. It does not use a language model, so confirm every suggestion.</p>
  <div class="card"><h3>1. Prior audit reports (SIA 210 para 4.3(a))</h3>
    <p class="note" style="margin:-6px 0 8px">Any type: internal, statutory (including CARO), cost, secretarial, GST or tax audit reports, as PDF, Word or text, or a register of points in Excel (an Action Taken Report). Scanned pictures cannot be read: add their points by hand.</p>
    <div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn primary small" id="prAdd">Add prior reports</button><input type="file" id="prFile" multiple hidden accept=".pdf,.docx,.txt,.xlsx,.xls,.csv">
      <button class="btn ghost small" id="prTpl">Download Excel template</button><span class="spacer"></span>
      <button class="btn ghost small" id="prLearnOut">Export learning file</button><button class="btn ghost small" id="prLearnIn">Load learning file</button><input type="file" id="prLearnFile" accept=".json" hidden></div>
    ${P.reports.length ? `<table class="t" style="margin-top:10px"><thead><tr><th>Report</th><th>Type</th><th>Year</th><th class="num">Points</th><th>SHA-256</th><th></th></tr></thead><tbody>
      ${P.reports.map(r => `<tr><td>${esc(r.name)}${r.readable ? "" : ` <span class="pill a">No readable text</span>`}</td><td><select data-prt="${r.id}">${[...PRIOR_TYPES, "Register (Excel)"].map(o => `<option ${o === r.type ? "selected" : ""}>${o}</option>`).join("")}</select></td>
        <td><input type="text" data-pry="${r.id}" value="${esc(r.year)}" placeholder="2024-25" style="width:80px"></td><td class="num">${P.items.filter(i => i.reportId === r.id).length}${r.noCue ? `<div class="note">${r.noCue} paragraph(s) not suggested</div>` : ""}${r.pages && r.pagesRead < r.pages ? `<div class="note" style="color:var(--red)">pages ${r.pagesRead} of ${r.pages} read</div>` : ""}</td><td class="note">${esc(r.hash.slice(0, 12))}…</td><td><a href="#" data-prdel="${r.id}" class="note">Remove</a></td></tr>`).join("")}</tbody></table>` : ""}</div>
  <div class="card" style="padding:0"><div class="row" style="padding:14px 16px 4px"><h3 style="margin:0">2. Register of prior observations (SIA 290 para A5(e), SIA 310 para A2)</h3><span class="spacer"></span>
      ${sug.length ? `<button class="btn ghost small" id="prKeepAll">Keep all ${sug.length} suggestion(s)</button>` : ""}<button class="btn ghost small" id="prNew">+ Add a point by hand</button></div>
    <p class="note" style="padding:0 16px">${conf.length} confirmed, ${sug.length} suggested. When a confirmed point is the same type of issue as one of this year's red flags (the same test), the red flag is marked as a <b>repeat of an earlier observation</b>: it gets +${TH().repeatScore || 10} on its risk score and a comment quoting the earlier report, saying whether the same party or item is named. "Tests" lists the AuditPrism tests that look for the same type of issue; add test IDs to teach the tool. The learning file holds words taken from client reports: treat it as confidential.</p>
    ${P.items.length ? `<div style="overflow-x:auto"><table class="t"><thead><tr><th></th><th>Source</th><th style="min-width:260px">Observation</th><th>Area</th><th>Priority</th><th style="min-width:160px">Agreed action</th><th>Owner</th><th>Target date</th><th>Status</th><th>Tests</th><th>This year</th></tr></thead><tbody>
      ${shown.map((i, ix) => { const reps = repeatsOf(i); return `<tr ${i.confirmed ? "" : 'style="background:#fffaeb"'}><td style="white-space:nowrap">${i.confirmed ? `<a href="#" data-prx="${i.id}" class="note" title="Remove this point">✕</a>` : `<button class="btn ghost small" data-prok="${i.id}">Keep</button> <button class="btn ghost small" data-prno="${i.id}">Reject</button>`}</td>
        <td class="note">${esc(i.source)}${i.year ? " " + esc(i.year) : ""}${i.ref ? `<br>Point ${esc(i.ref)}` : ""}</td>
        <td><textarea data-pi="${i.id}" data-k="text" rows="3" style="font-size:12px;min-width:260px">${esc(i.text)}</textarea>${i.confirmed ? "" : `<div class="note">${esc(i.origin)}</div>`}</td>
        <td><select data-pi="${i.id}" data-k="cycle">${cycOpt(i.cycle)}</select></td>
        <td><select data-pi="${i.id}" data-k="priority">${["High", "Medium", "Low"].map(o => `<option ${o === i.priority ? "selected" : ""}>${o}</option>`).join("")}</select></td>
        <td><textarea data-pi="${i.id}" data-k="action" rows="2" style="font-size:12px">${esc(i.action || "")}</textarea></td>
        <td><input type="text" data-pi="${i.id}" data-k="owner" value="${esc(i.owner || "")}" style="width:110px"></td>
        <td>${periodPicker("prT" + ix, i.target || "")}</td>
        <td><select data-pi="${i.id}" data-k="status">${PRIOR_STATUS.map(o => `<option ${o === i.status ? "selected" : ""}>${o}</option>`).join("")}</select></td>
        <td><input type="text" data-pi="${i.id}" data-k="tests" value="${esc((i.tests || []).join(", "))}" style="width:110px" placeholder="e.g. A-GRN"></td>
        <td>${reps.length ? `<span class="pill r">Repeat: ${esc(reps.join(", "))}</span>` : i.confirmed ? `<span class="note">${D ? "Not repeated" : "Run the tests"}</span>` : ""}</td></tr>`; }).join("")}</tbody></table></div>
      ${P.items.length > 60 && !priorShowAll ? `<p style="padding:0 16px"><a href="#" id="prMore">Show all ${P.items.length} points</a></p>` : ""}` : `<p class="note" style="padding:0 16px 12px">No points yet. Add prior reports above, import an Excel register, or add points by hand.</p>`}</div>
  <div class="card"><h3>3. Auditor's observations (SIA 230 para 4.1)</h3>
    <p class="note" style="margin:-6px 0 8px">Points found by the team outside the data tests: walkthroughs, document inspection, interviews, plant visits. They join the risk register, management responses and the reports, labelled "Auditor's observation".</p>
    <div class="row" style="gap:10px;flex-wrap:wrap">
      <label class="f" style="flex:2;min-width:260px">Title<input type="text" id="obTitle" value="${esc(O.title || "")}" placeholder="e.g. Scrap yard not fenced; scrap sold without weighment slips"></label>
      <label class="f">Area<select id="obCycle">${cycOpt(O.cycle || "Procure-to-Pay")}</select></label>
      <label class="f">Department<select id="obDept">${[...new Set([...Object.values(CYCLE_DEPT), ...Object.keys(DEPT_HEAD)])].map(d => `<option ${d === (O.dept || "") ? "selected" : ""}>${d}</option>`).join("")}</select></label>
      <label class="f">Priority<select id="obSev">${["High", "Medium", "Low"].map(o => `<option ${o === (O.sev || "Medium") ? "selected" : ""}>${o}</option>`).join("")}</select></label>
      <label class="f">Amount (Rs, optional)<input type="number" id="obAmt" value="${esc(O.amount || "")}" style="width:130px"></label>
      <label class="f">How it was found<select id="obMethod">${OBS_METHODS.map(o => `<option ${o === (O.method || "") ? "selected" : ""}>${o}</option>`).join("")}</select></label></div>
    <label class="f" style="margin-top:8px">Details<textarea id="obDetail" rows="2">${esc(O.detail || "")}</textarea></label>
    <div class="row" style="gap:10px;flex-wrap:wrap;margin-top:8px"><label class="f" style="flex:1;min-width:200px">Root cause<input type="text" id="obRoot" value="${esc(O.rootCause || "")}"></label>
      <label class="f" style="flex:1;min-width:200px">Risk implication<input type="text" id="obRisk" value="${esc(O.risk || "")}"></label>
      <label class="f" style="flex:1;min-width:200px">Recommendation<input type="text" id="obRec" value="${esc(O.recommendation || "")}"></label></div>
    <div class="row" style="gap:12px;margin-top:8px"><label class="row" style="gap:6px"><input type="checkbox" id="obRestr" ${O.restricted ? "checked" : ""}> Restricted (Audit Committee only)</label><span class="spacer"></span>
      ${obsEdit ? `<button class="btn ghost small" id="obCancel">Cancel</button>` : ""}<button class="btn primary small" id="obSave">${obsEdit ? "Save changes" : "Add observation"}</button></div>
    ${S.obs.length ? `<table class="t" style="margin-top:12px"><thead><tr><th>Ref</th><th>Observation</th><th>Area</th><th>Priority</th><th>How found</th><th>By</th><th></th></tr></thead><tbody>
      ${S.obs.map(o => `<tr><td>${esc(o.id)}</td><td><b>${esc(o.title)}</b>${o.restricted ? ` <span class="pill b">Restricted</span>` : ""}<div class="note">${esc(o.detail)}</div></td><td class="note">${esc(o.cycle)}</td><td>${esc(o.sev)}</td><td class="note">${esc(o.method)}</td><td class="note">${esc(o.by)}</td>
        <td style="white-space:nowrap"><a href="#" data-obed="${o.id}" class="note">Edit</a> · <a href="#" data-obdel="${o.id}" class="note">Delete</a></td></tr>`).join("")}</tbody></table>` : ""}</div>`;
  // bindings
  $("#prAdd").onclick = () => $("#prFile").click(); $("#prFile").onchange = ev => { addPriorFiles([...ev.target.files]); ev.target.value = ""; };
  $("#prTpl").onclick = priorTemplate; $("#prLearnOut").onclick = exportLearning; $("#prLearnIn").onclick = () => $("#prLearnFile").click();
  $("#prLearnFile").onchange = ev => { if (ev.target.files[0]) importLearning(ev.target.files[0]); ev.target.value = ""; };
  const redo = () => { if (S.results && S.results.A) buildReportD(); renderFollowup(); };
  v.querySelectorAll("[data-prt]").forEach(s => s.onchange = () => { const r = P.reports.find(x => x.id === s.dataset.prt); r.type = s.value; P.items.filter(i => i.reportId === r.id).forEach(i => i.source = s.value); logEvent("Prior report type", `${r.name}: ${s.value}`); renderFollowup(); });
  v.querySelectorAll("[data-pry]").forEach(s => s.onchange = () => { const r = P.reports.find(x => x.id === s.dataset.pry); r.year = s.value.trim(); P.items.filter(i => i.reportId === r.id).forEach(i => i.year = r.year); logEvent("Prior report year", `${r.name}: ${r.year}`); renderFollowup(); });
  v.querySelectorAll("[data-prdel]").forEach(a => a.onclick = ev => { ev.preventDefault(); const r = P.reports.find(x => x.id === a.dataset.prdel); if (!confirm(`Remove ${r.name} and its ${P.items.filter(i => i.reportId === r.id).length} point(s)?`)) return; P.reports = P.reports.filter(x => x !== r); P.items = P.items.filter(i => i.reportId !== r.id); logEvent("Prior report removed", r.name); redo(); });
  v.querySelectorAll("[data-prok]").forEach(b => b.onclick = () => { const i = P.items.find(x => x.id === b.dataset.prok); i.confirmed = true; learnCycle(i, i.cycle); logEvent("Prior point kept", `${i.source} ${i.year} ${i.ref}: ${i.title}`); redo(); });
  v.querySelectorAll("[data-prno]").forEach(b => b.onclick = () => { const i = P.items.find(x => x.id === b.dataset.prno); learnReject(i); P.items = P.items.filter(x => x !== i); logEvent("Prior point rejected", `${i.source} ${i.year} ${i.ref}: ${i.title}`); renderFollowup(); });
  v.querySelectorAll("[data-prx]").forEach(a => a.onclick = ev => { ev.preventDefault(); const i = P.items.find(x => x.id === a.dataset.prx); if (!confirm(`Remove this point from the register?\n\n${i.title}`)) return; P.items = P.items.filter(x => x !== i); logEvent("Prior point removed", i.title); redo(); });
  const kp = $("#prKeepAll"); if (kp) kp.onclick = () => { sug.forEach(i => { i.confirmed = true; learnCycle(i, i.cycle); }); logEvent("Prior points kept", `${sug.length} suggestion(s) kept in bulk`); redo(); };
  $("#prNew").onclick = () => { const t = prompt("The observation (paste or type it):"); if (!t || t.trim().length < 10) return; const cyc = classifyPrior(t);
    P.items.unshift({ id: PID(), reportId: null, source: "Internal audit", year: "", ref: "", text: t.trim(), title: firstSentence(t), cycle: cyc, dept: CYCLE_DEPT[cyc], priority: "Medium", action: "", owner: "", target: "", status: "Open", codes: codesIn(t), tests: testsFor(t), origin: "Added by hand", confirmed: true });
    logEvent("Prior point added by hand", firstSentence(t)); redo(); };
  const more = $("#prMore"); if (more) more.onclick = ev => { ev.preventDefault(); priorShowAll = true; renderFollowup(); };
  v.querySelectorAll("[data-pi]").forEach(el => el.onchange = () => {
    const i = P.items.find(x => x.id === el.dataset.pi), k = el.dataset.k, old = k === "tests" ? (i.tests || []) : i[k];
    if (k === "tests") { i.tests = el.value.split(/[,\s]+/).map(s => s.trim().toUpperCase()).filter(s => TEST_META[s]); const added = i.tests.filter(t => !old.includes(t)); if (added.length) learnTests(i, added); }
    else i[k] = el.value;
    if (k === "text") { i.title = firstSentence(i.text); i.codes = codesIn(i.text); }
    if (k === "cycle") { learnCycle(i, i.cycle, old); i.dept = CYCLE_DEPT[i.cycle] || i.dept; }
    logEvent("Prior point updated", `${i.title}: ${k} = ${k === "tests" ? i.tests.join(", ") : String(i[k]).slice(0, 100)}`); redo();
  });
  shown.forEach((i, ix) => bindDateField("prT" + ix, val => { i.target = val; logEvent("Prior point updated", `${i.title}: target = ${val ? fmtDate(val) : "cleared"}`); }));
  $("#obCycle").onchange = () => { $("#obDept").value = CYCLE_DEPT[$("#obCycle").value] || $("#obDept").value; };
  $("#obSave").onclick = () => {
    const o = { id: obsEdit || null, title: $("#obTitle").value.trim(), cycle: $("#obCycle").value, dept: $("#obDept").value, sev: $("#obSev").value, amount: +$("#obAmt").value || 0, method: $("#obMethod").value, detail: $("#obDetail").value.trim(), rootCause: $("#obRoot").value.trim(), risk: $("#obRisk").value.trim(), recommendation: $("#obRec").value.trim(), restricted: $("#obRestr").checked };
    if (o.title.length < 5 || o.detail.length < 5) return toast("Enter a title and the details of the observation.");
    if (obsEdit) { const prev = S.obs.find(x => x.id === obsEdit); o.by = prev.by; } addObservation(o); obsEdit = null; toast("Observation saved"); renderFollowup();
  };
  const oc = $("#obCancel"); if (oc) oc.onclick = () => { obsEdit = null; renderFollowup(); };
  v.querySelectorAll("[data-obed]").forEach(a => a.onclick = ev => { ev.preventDefault(); obsEdit = a.dataset.obed; renderFollowup(); $("#obTitle").scrollIntoView({ block: "center" }); });
  v.querySelectorAll("[data-obdel]").forEach(a => a.onclick = ev => { ev.preventDefault(); const o = S.obs.find(x => x.id === a.dataset.obdel); if (!confirm(`Delete observation ${o.id}: ${o.title}?`)) return; S.obs = S.obs.filter(x => x !== o); logEvent("Auditor's observation deleted", `${o.id} ${o.title}`); redo(); });
}
function priorTemplate() {
  const ws = XLSX.utils.aoa_to_sheet([["Report type", "Year", "Ref", "Observation", "Area", "Department", "Priority", "Agreed action", "Owner", "Target date", "Status"],
    ["Internal audit", "2024-25", "3", "Material invoices were processed without a goods receipt note (GRN) in 12 cases.", "Procure-to-Pay", "Purchase", "High", "Three-way match to be enforced in the ERP", "Head – Purchase", "30-Sep-2025", "Open"],
    ["Statutory auditor's report (incl. CARO)", "2024-25", "CARO 3(vii)(a)", "Delays in depositing TDS were noticed in a few months.", "Compliance", "Accounts & Finance", "Medium", "Monthly compliance calendar", "Head – Accounts", "30-Jun-2025", "Closed"]]);
  ws["!cols"] = [18, 8, 12, 60, 16, 18, 9, 40, 18, 12, 18].map(w => ({ wch: w }));
  const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, "Prior observations"); XLSX.writeFile(wb, "AuditPrism_Prior_Observations_Template.xlsx");
}
// table rows for the reports and the Excel annexure
function priorStatusRows() {
  const D = S.results && S.results.D;
  return priorConfirmed().map(i => { const reps = D ? D.all.filter(x => (x.repeat || []).some(m => m.item.id === i.id)).map(x => x.ref) : [];
    return [`${i.source}${i.year ? " " + i.year : ""}${i.ref ? " / " + i.ref : ""}`, i.title, i.action || "", i.owner || "", i.target ? fmtDate(i.target) : "", i.status, reps.length ? "Yes: " + reps.join(", ") : "No"]; });
}
