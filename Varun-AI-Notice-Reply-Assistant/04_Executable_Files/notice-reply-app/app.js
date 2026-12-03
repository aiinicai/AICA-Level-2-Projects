(function () {
"use strict";
var KEY = "aica-nrw-v3", P = window.NoticeParser, PH = "Page No. __ to __ of this reply";
var DEF_AUTH = "Additional/Joint/Deputy/Assistant Commissioner of Income Tax";
var DEF_CLOSE = "I hope above will satisfy your good self\u2019s queries and in case if your good self are not satisfied with any part of the reply then the same may kindly be intimated for further onward submissions.";
var STATUS = ["Draft", "Information required", "Approved"];
var state = { meta: { name: "", hearing: "", section: "", ay: "", date: "", due: "", pan: "", din: "", issuer: "", authority: "", office: "", city: "", sigName: "", sigDesig: "", closing: "" }, queries: [], nextAnnex: 1, engine: "" };
var lastText = "", lastImgs = [];

function $(id) { return document.getElementById(id); }
function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
function uid() { return Math.random().toString(36).slice(2, 9); }
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
function stClass(s) { return s === "Approved" ? "r" : s === "Draft" ? "p" : "i"; }
function autosize(t) { t.style.height = "auto"; t.style.height = Math.max((t.classList.contains("sm") || t.classList.contains("rs")) ? 60 : 120, t.scrollHeight + 4) + "px"; }
function setMsg(t) { $("intakeMsg").textContent = t || ""; }
function pageText(p) { p = (p || "").trim(); return p ? "Notice " + p.replace(/^Page/i, "page") : ""; }

/* ---------- normalising stored or loaded data ---------- */
function blankRow(n) { var r = []; for (var i = 0; i < n; i++) r.push(""); return r; }
function newQuery(q) {
  var cols = (q.cols || q.table_columns || []).map(String).filter(Boolean);
  var reply = q.reply != null && q.reply !== "" ? q.reply : P.skeleton({ no: q.no, stem: q.stem || "", wording: q.wording || "", cols: cols });
  var tbl = q.table && q.table.cols ? q.table : (cols.length ? { cols: cols.slice(), rows: [blankRow(cols.length)], fromNotice: true, raw: (q.rawHead || []).join("\n") } : null);
  return {
    id: q.id || uid(), no: String(q.no), page: q.page || "", wording: q.wording || "", stem: q.stem || "",
    reply: reply, wantsEnc: q.wantsEnc != null ? !!q.wantsEnc : reply.indexOf("[Enclosure statement]") > -1,
    enc_auto: q.enc_auto || "", table: tbl,
    needsTable: !tbl && /following format|in the format/i.test((q.wording || "") + " " + (q.stem || "")),
    attachments: (q.attachments || []).map(function (a) { return { id: a.id || uid(), name: a.name || "", size: a.size || 0, annexure: a.annexure || "", pages: a.pages || "" }; }),
    how: q.how === "enclosed" ? "enclosed" : "detail", prevDetail: q.prevDetail != null ? q.prevDetail : null,
    mode: ["applicable", "na", "later"].indexOf(q.mode) > -1 ? q.mode : "applicable", naReason: q.naReason || "",
    notes: q.notes || "", status: STATUS.indexOf(q.status) > -1 ? q.status : "Draft"
  };
}
function normalizeState(s) {
  var m = s.meta || {};
  return {
    meta: { name: m.name || "", hearing: m.hearing || "", section: m.section || "", ay: m.ay || m.assessment_year || "", date: m.date || m.notice_date || "", due: m.due || m.due_date || "", pan: m.pan || "", din: m.din || "",
      issuer: m.issuer || "", authority: m.authority != null ? m.authority : DEF_AUTH, office: m.office || "", city: m.city || "", sigName: m.sigName || "", sigDesig: m.sigDesig != null ? m.sigDesig : "Authorised Representative", closing: m.closing != null ? m.closing : DEF_CLOSE },
    queries: (s.queries || []).map(newQuery), nextAnnex: s.nextAnnex || 1, engine: s.engine || ""
  };
}

/* ---------- reading the notice ---------- */
function loadScript(src) {
  return new Promise(function (res, rej) {
    var s = document.createElement("script"); s.src = src; s.onload = res;
    s.onerror = function () { rej(new Error("Could not load " + src)); }; document.head.appendChild(s);
  });
}
async function pdfToText(file) {
  if (!window.pdfjsLib) {
    var base = "lib/";   // a local copy (see lib/README.txt) keeps everything offline; otherwise the public copy is fetched
    try { await loadScript(base + "pdf.min.js"); }
    catch (e0) { base = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/"; await loadScript(base + "pdf.min.js"); }
    window.pdfjsLib.GlobalWorkerOptions.workerSrc = base + "pdf.worker.min.js";
  }
  var doc = await window.pdfjsLib.getDocument({ data: await file.arrayBuffer() }).promise, out = "";
  for (var p = 1; p <= doc.numPages; p++) {
    var tc = await (await doc.getPage(p)).getTextContent(), rows = [];
    tc.items.forEach(function (it) {
      if (!it.str || !it.str.trim()) return;
      var y = it.transform[5], x = it.transform[4], row = null;
      for (var i = 0; i < rows.length; i++) { if (Math.abs(rows[i].y - y) < 3) { row = rows[i]; break; } }
      if (!row) { row = { y: y, its: [] }; rows.push(row); }
      row.its.push({ x: x, w: it.width, s: it.str.trim() });
    });
    rows.sort(function (a, b) { return b.y - a.y; });
    out += "[Page " + p + "]\n";
    rows.forEach(function (r) {
      r.its.sort(function (a, b) { return a.x - b.x; });
      var s = r.its[0].s, prev = r.its[0].x + r.its[0].w;
      for (var k = 1; k < r.its.length; k++) { s += (r.its[k].x - prev > 14 ? " | " : " ") + r.its[k].s; prev = r.its[k].x + r.its[k].w; }
      out += s + "\n";
    });
  }
  return out;
}
async function handleFiles(files) {
  var text = "", imgs = [], names = [];
  setMsg("Reading the file ...");
  for (var i = 0; i < files.length; i++) {
    var f = files[i], n = f.name.toLowerCase();
    names.push(f.name);
    try {
      if (/\.pdf$/.test(n)) {
        var t = await pdfToText(f);
        if (t.replace(/\[Page \d+\]|\s/g, "").length < 60) { setMsg(f.name + " has no readable text (a scan?). Upload photos of the pages and use AI reading, or paste the text."); continue; }
        text += (text ? "\n" : "") + t;
      } else if (/^image\//.test(f.type)) { imgs.push(f); }
      else { text += (text ? "\n" : "") + await f.text(); }
    } catch (e) { setMsg("Could not read " + f.name + ": " + e.message + ". You can paste the text instead."); return; }
  }
  if (!text && !imgs.length) return;
  await processNotice(text, imgs, names.join(", "), false);
}

var AI_RULES = "You are a drafting assistant to a Chartered Accountant in India. Read the notice below and return ONLY a JSON object (no commentary, no code fences) with these keys: " +
"meta {assessee_name, section, assessment_year, notice_date, due_date, pan, din, office (the issuing office as printed in the notice header), city}; queries: an array with one entry for every question and every sub-question, in the original order. " +
"Each entry has: no (the notice's own numbering, e.g. \"7\", \"2(a)\", \"24(b)(i)\"), page (the PDF page where it appears, e.g. \"Page 3\"), wording (the question text exactly as written; for a sub-question give only the sub-question text), stem (the main question text if this is a sub-question, else an empty string), " +
"table_columns (the column headings of any table format the notice asks to be filled in for this query, else an empty array) and proposed_reply. " +
"If numbering or text is unclear, keep the notice's own numbering and add \"[numbering unclear]\" at the end of wording. " +
"proposed_reply is a courteous, firm starter reply for the Chartered Accountant to edit. Do NOT state any fact, figure, date, name, amount or legal citation that is not in the notice. Use [square-bracket placeholders] for everything the Chartered Accountant must supply; " +
"write \"[Applicable / Not applicable: reviewer to confirm]\" for conditional queries; write \"[Enclosure statement]\" where a document is to be enclosed; say that the details are furnished in the table below where a table is required. " +
"Treat assertions in the notice as the Department's assertions. Make no admission on the assessee's behalf.";
function aiPrompt(text) { return AI_RULES + "\n\n=== NOTICE ===\n" + (text || "(see the attached images of the notice pages, in order)"); }
function extractJson(t) {
  t = (t || "").replace(/```(?:json)?/gi, "");
  var a = t.indexOf("{"), b = t.lastIndexOf("}");
  if (a < 0 || b < a) throw new Error("no JSON in the answer");
  return JSON.parse(t.slice(a, b + 1));
}
function fromAI(j) {
  var qs = (j.queries || []).map(function (q) {
    return { no: String(q.no), page: q.page || "", wording: q.wording || "", stem: q.stem || "", cols: q.table_columns || [], reply: q.proposed_reply || "" };
  });
  var m = j.meta || {};
  return { meta: { name: m.name || m.assessee_name, hearing: m.hearing, section: m.section, ay: m.assessment_year, date: m.notice_date, due: m.due_date, pan: m.pan, din: m.din, office: m.office, city: m.city }, queries: qs };
}
function toB64(f) { return new Promise(function (res, rej) { var r = new FileReader(); r.onload = function () { res(String(r.result).split(",")[1]); }; r.onerror = rej; r.readAsDataURL(f); }); }
async function askAI(prompt, imgs) {
  try {
    if (typeof claude !== "undefined" && claude && claude.use) {
      var sample = await claude.use("sample");
      if (sample) {
        var opts = { cache: false, modelTier: "complex" };
        if (imgs.length) { var lim = await sample.limits(); if (lim && lim.images) opts.images = imgs; }
        var out = await sample(prompt, opts);
        return { text: out.text, truncated: !!out.truncated, engine: "Claude AI" };
      }
    }
  } catch (e) { if (e && e.code === "not_granted") throw new Error("permission to use AI was not granted"); throw e; }
  var key = $("apiKey").value.trim(), model = $("modelId").value.trim();
  if (!key || !model) return null;
  try { if ($("remember").checked) { localStorage.setItem("aica-nrw-key", key); localStorage.setItem("aica-nrw-model", model); } else localStorage.removeItem("aica-nrw-key"); } catch (e) {}
  var content = [];
  for (var i = 0; i < imgs.length; i++) content.push({ type: "image", source: { type: "base64", media_type: imgs[i].type || "image/jpeg", data: await toB64(imgs[i]) } });
  content.push({ type: "text", text: prompt });
  var res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" },
    body: JSON.stringify({ model: model, max_tokens: 32000, messages: [{ role: "user", content: content }] })
  });
  if (!res.ok) throw new Error("API error " + res.status);
  var j = await res.json();
  return { text: (j.content || []).map(function (b) { return b.text || ""; }).join(""), truncated: j.stop_reason === "max_tokens", engine: "API AI" };
}

async function processNotice(text, imgs, label, forceBuiltin) {
  lastText = text; lastImgs = imgs;
  var mode = forceBuiltin ? "builtin" : $("engine").value, result = null, engine = "Built-in reader", aiTried = false;
  setMsg("Reading the notice ...");
  async function tryAI() {
    aiTried = true;
    try {
      var ai = await askAI(aiPrompt(text), imgs);
      if (!ai) return;
      if (ai.truncated) throw new Error("the AI answer was cut off");
      var r = fromAI(extractJson(ai.text));
      if (!r.queries.length) throw new Error("no queries returned");
      result = r; engine = ai.engine;
    } catch (e) { result = null; setMsg("AI reading failed (" + (e.message || e) + ")."); }
  }
  // text notices: the deterministic built-in reader goes first; AI is for photos, for "AI" mode, or when nothing was found
  if (mode === "ai" || (mode === "auto" && !text)) await tryAI();
  if (!result && text) {
    var r0 = P.parseAndDraft(text);
    if (!/\[Page \d+\]/i.test(text)) r0.queries.forEach(function (q) { q.page = ""; });
    if (r0.queries.length) { result = r0; engine = "Built-in reader"; }
  }
  if (!result && mode !== "builtin" && !aiTried) await tryAI();
  if (!result) {
    if (!text && mode === "builtin") setMsg("Photos need AI reading. Choose Automatic or AI under \"Reading engine\", or paste the text.");
    else if (!text) setMsg("Photos need AI reading, and AI is not available here. Use a text PDF, paste the text, or add an API key under \"Reading engine\".");
    else setMsg("No numbered queries were found. Check the text, or paste it with each query starting on a new line as 1., 2., 3.");
    return;
  }
  state = normalizeState({ meta: result.meta, queries: result.queries, nextAnnex: 1, engine: engine + (label ? " \u00B7 " + label : "") });
  save(); showWork();
}

/* ---------- enclosure statement from attachments ---------- */
function attName(a) {
  var n = a.name.replace(/\.[a-z0-9]{2,5}$/i, "").replace(/[_]+/g, " ").replace(/\s+/g, " ").trim();
  if (n.length > 1 && n[0] === n[0].toUpperCase() && n[1] === n[1].toLowerCase()) n = n[0].toLowerCase() + n.slice(1);
  return n;
}
function encSentence(q) {
  if (!q.attachments.length) return "";
  return q.attachments.map(function (a, i) {
    return "The " + attName(a) + " is enclosed as " + (a.annexure.trim() || "Annexure __") + " at " + (a.pages.trim() || PH) + ".";
  }).join(" ");
}
function encFirst(q) {
  var lead = "In response to Query No. " + q.no + ", the assessee would like to submit that ";
  if (!q.attachments.length) return lead + "[Enclosure statement]";
  var l = q.attachments.map(function (a) { return (a.annexure.trim() || "Annexure __") + " at " + (a.pages.trim() || PH); });
  return lead + "the details are enclosed as " + (l.length > 1 ? l.slice(0, -1).join(", ") + " and " + l[l.length - 1] : l[0]) + ".";
}
function syncEnc(q, ta) {
  if (q.how === "enclosed") { var pr = ta.value.split(/\n\n/); pr[0] = encFirst(q); ta.value = pr.join("\n\n"); q.reply = ta.value; return; }
  var s = encSentence(q), v = ta.value;
  if (s) {
    if (v.indexOf("[Enclosure statement]") > -1) v = v.replace("[Enclosure statement]", s);
    else if (q.enc_auto && v.indexOf(q.enc_auto) > -1) v = v.replace(q.enc_auto, s);
    else v = (v.trim() ? v.replace(/\s+$/, "") + "\n\n" : "") + s;
    q.enc_auto = s;
  } else if (q.enc_auto && v.indexOf(q.enc_auto) > -1) {
    v = v.replace(q.enc_auto, q.wantsEnc ? "[Enclosure statement]" : "").replace(/\n{3,}/g, "\n\n").trim();
    q.enc_auto = "";
  }
  ta.value = v; q.reply = v;
}

/* ---------- tables ---------- */
function parseGrid(text) {
  var first = text.split(/\r?\n/)[0] || "", d = first.indexOf("\t") > -1 ? "\t" : (first.indexOf(",") > -1 ? "," : (first.indexOf(";") > -1 ? ";" : "\t"));
  var rows = [], row = [], cell = "", inQ = false;
  for (var i = 0; i < text.length; i++) {
    var c = text[i];
    if (inQ) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else inQ = false; } else cell += c; }
    else if (c === '"' && !cell) inQ = true;
    else if (c === d) { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); cell = ""; rows.push(row); row = []; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter(function (r) { return r.some(function (x) { return String(x).trim(); }); }).map(function (r) { return r.map(function (x) { return String(x).trim(); }); });
}
function applyGrid(q, grid, headerFirst) {
  if (!grid.length) return;
  var width = Math.max.apply(null, grid.map(function (r) { return r.length; }));
  if (!q.table) q.table = { cols: [], rows: [], fromNotice: false };
  var t = q.table;
  if (headerFirst) { t.cols = grid[0].slice(); grid = grid.slice(1); t.fromNotice = false; }
  while (t.cols.length < width) t.cols.push("Column " + (t.cols.length + 1));
  if (t.rows.length === 1 && t.rows[0].every(function (c) { return !c; })) t.rows = [];
  grid.forEach(function (r) { var row = []; for (var i = 0; i < t.cols.length; i++) row.push(r[i] || ""); t.rows.push(row); });
  t.rows.forEach(function (r) { while (r.length < t.cols.length) r.push(""); });
}
function tableEmpty(t) { return !t || !t.rows.length || t.rows.every(function (r) { return r.every(function (c) { return !String(c).trim(); }); }); }

/* ---------- flags ---------- */
function flags(q) {
  var w = [], r = q.reply || "";
  if (q.mode === "later") return w;
  if (q.mode === "na") { if (!q.naReason.trim()) w.push({ m: "Give the reason why this query is not applicable to the assessee.", b: true }); return w; }
  if (/\[[^\]]+\]/.test(r)) w.push({ m: "The answer still contains [bracketed placeholders] to complete.", b: true });
  if (q.how === "enclosed") {
    if (!q.attachments.length) w.push({ m: "Details are to be enclosed: attach the document below.", b: true });
    q.attachments.forEach(function (x) { if (/__/.test(x.pages)) w.push({ m: "Fill the page numbers for \"" + x.name + "\".", b: true }); });
  }
  if (/enclosed/i.test(r) && !q.attachments.length) w.push({ m: "The answer says \"enclosed\" but no attachment is added.", b: true });
  if (q.attachments.length && !/enclosed/i.test(r)) w.push({ m: "Attachments are added but not mentioned in the answer. Use \"Insert enclosure statement\".", b: false });
  q.attachments.forEach(function (a) { if (!a.annexure.trim()) w.push({ m: "\"" + a.name + "\" has no annexure number.", b: true }); });
  if (/table below/i.test(r) && !q.table) w.push({ m: "The answer refers to a table below but no table is inserted.", b: true });
  if (/table below/i.test(r) && q.table && tableEmpty(q.table)) w.push({ m: "The table is still empty.", b: false });
  return w;
}

/* ---------- web research on one issue (only the issue text leaves the device) ---------- */
var RESEARCH_RULES = "You are assisting an Indian chartered accountant with an income-tax / GST / company-law point. Research ONLY the issue below. Use web search and rely only on what the sources say. " +
  "Report: (1) the governing provision and what it provides, with the section number; (2) any CBDT / CBIC circular, notification or instruction, only if found; (3) case laws ONLY if found in the sources: case name, court, year and citation exactly as shown, with a one-line holding. " +
  "Give the URL for each point. Write \"not verified\" for anything you could not confirm. Never invent a case, citation, section or figure. Do not draft facts about any assessee. Keep it under 300 words.";
function cleanIssue(t) { return String(t || "").replace(/\b[A-Z]{5}\d{4}[A-Z]\b/g, "").replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, "").replace(/\d[\d,]{6,}/g, "").replace(/\s+/g, " ").trim(); }
function issueRisk(t) {
  var m = state.meta, risks = [];
  if (/\b[A-Z]{5}\d{4}[A-Z]\b/i.test(t)) risks.push("a PAN");
  if (/[\w.+-]+@[\w-]+\.[\w.]+/.test(t)) risks.push("an e-mail address");
  if (/\d[\d,]{6,}/.test(t)) risks.push("a long number");
  [m.name, m.pan, m.din].forEach(function (x) { x = String(x || "").trim(); if (x.length > 4 && t.toLowerCase().indexOf(x.toLowerCase()) > -1) risks.push("the assessee\u2019s name or an identifier"); });
  return risks;
}
async function webResearch(issue) {
  var key = $("apiKey").value.trim(), model = $("modelId").value.trim();
  if (!key || !model) throw new Error("This needs an Anthropic API key (Reading engine \u2192 API key). Use the search buttons or \u201CCopy research prompt\u201D instead.");
  var res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" },
    body: JSON.stringify({ model: model, max_tokens: 2000, tools: [{ type: "web_search_20250305", name: "web_search", max_uses: 4 }], messages: [{ role: "user", content: RESEARCH_RULES + "\n\nIssue: " + issue }] })
  });
  if (!res.ok) { var em = ""; try { em = (await res.json()).error.message; } catch (e) {} throw new Error("API error " + res.status + (em ? ": " + em : "")); }
  var j = await res.json(), txt = "", src = [], seen = {};
  (j.content || []).forEach(function (b) {
    if (b.type === "text") txt += b.text;
    if (b.type === "web_search_tool_result" && Array.isArray(b.content)) b.content.forEach(function (r) { if (r.url && !seen[r.url]) { seen[r.url] = 1; src.push((r.title || "source") + " \u2013 " + r.url); } });
  });
  if (!txt.trim()) throw new Error("no answer returned");
  return txt.trim() + (src.length ? "\n\nSources searched:\n" + src.join("\n") : "");
}
function researchPanel(q, addNote) {
  var d = el("details", "ctx"); d.appendChild(el("summary", null, "Research this issue on the web (optional)"));
  d.appendChild(el("div", "pg", "Only the text in the box below is sent. Keep client names, PAN, amounts and notice numbers out of it. Results are for you to verify; nothing is added to the reply automatically."));
  var box = el("input"); box.type = "text"; box.setAttribute("aria-label", "Issue to research");
  var seed = cleanIssue(((q.stem ? q.stem + " " : "") + q.wording)).slice(0, 170);
  box.value = "Income tax India " + seed;
  d.appendChild(box);
  var row = el("div", "row"), msg = el("div", "info"); msg.hidden = true;
  var out = el("div", "q"); out.hidden = true; out.style.whiteSpace = "pre-wrap";
  function note(t, bad) { msg.hidden = false; msg.className = bad ? "warn" : "info"; msg.textContent = t; }
  function check() {
    var r = issueRisk(box.value);
    if (r.length) { note("Remove " + r.join(", ") + " from the box before sending it anywhere.", true); return false; }
    if (!box.value.trim()) { note("Type the issue to research.", true); return false; }
    if (navigator.onLine === false) { note("No internet connection. Connect and try again, or use \u201CCopy research prompt\u201D later.", true); return false; }
    return true;
  }
  function open(url) {
    var w = null; try { w = window.open(url, "_blank", "noopener,noreferrer"); } catch (e) {}
    msg.hidden = false; msg.className = "info"; msg.textContent = (w ? "Opened in a new tab. " : "The browser did not open a tab. ") + "If the tab says \u201Cblocked\u201D (this happens when the page runs inside claude.ai), copy the link and paste it into a new browser tab. ";
    var cb = el("button", null, "Copy search link"); cb.onclick = function () { copy(url, cb); }; msg.appendChild(cb);
  }
  function b(label, fn) { var x = el("button", null, label); x.onclick = fn; row.appendChild(x); return x; }
  b("Search Google", function () { if (check()) open("https://www.google.com/search?q=" + encodeURIComponent(box.value)); });
  b("Search Indian Kanoon", function () { if (check()) open("https://indiankanoon.org/search/?formInput=" + encodeURIComponent(box.value)); });
  b("Search incometax.gov.in", function () { if (check()) open("https://www.google.com/search?q=" + encodeURIComponent(box.value + " site:incometaxindia.gov.in")); });
  var ai = b("Ask AI with web search", async function () {
    if (!check()) return;
    ai.disabled = true; note("Searching and reading sources \u2026"); out.hidden = true;
    try { var t = await webResearch(box.value); out.textContent = t; out.hidden = false; addB.hidden = false; note("Done. Verify every point against the source before using it."); }
    catch (e) { note(e.message, true); }
    ai.disabled = false;
  });
  b("Copy research prompt", function () { if (check()) copy(RESEARCH_RULES + "\n\nIssue: " + box.value, this); });
  d.appendChild(row); d.appendChild(msg); d.appendChild(out);
  var addB = el("button", null, "Add to reviewer notes"); addB.hidden = true; addB.onclick = function () { addNote("Research on: " + box.value + "\n" + out.textContent); note("Added to reviewer notes (not part of the reply)."); };
  d.appendChild(addB);
  return d;
}

/* ---------- cards ---------- */
function renderCard(q) {
  var card = el("div", "card"); card.id = "card-" + q.id; card.dataset.id = q.id;
  var head = el("div", "head"), left = el("div", "l");
  var tog = el("button", "tog", "▾"); tog.title = "Collapse or expand";
  tog.onclick = function () { card.classList.toggle("collapsed"); tog.textContent = card.classList.contains("collapsed") ? "▸" : "▾"; };
  left.appendChild(tog); left.appendChild(el("span", "qn", "Query " + q.no));
  if (q.page) left.appendChild(el("span", "pg", " · " + pageText(q.page)));
  var sel = el("select", "st");
  STATUS.forEach(function (s) { var o = el("option", null, s); o.value = s; sel.appendChild(o); });
  head.appendChild(left); head.appendChild(sel); card.appendChild(head);

  var body = el("div", "cbody"); card.appendChild(body);
  if (q.stem) { var d = el("details", "ctx"); d.appendChild(el("summary", null, "Main query this belongs to")); d.appendChild(el("div", null, q.stem)); body.appendChild(d); }
  body.appendChild(el("div", "lbl", "Notice query"));
  body.appendChild(el("div", "q", "“" + q.wording + "”"));

  body.appendChild(el("div", "lbl", "Is this query applicable to the assessee?"));
  var ap = el("select", "ap");
  [["applicable", "Applicable \u2013 reply now"], ["na", "Not applicable \u2013 give reason"], ["later", "Reply at the next hearing"]].forEach(function (o) { var op = el("option", null, o[1]); op.value = o[0]; ap.appendChild(op); });
  ap.value = q.mode; body.appendChild(ap);
  var nabox = el("div"); nabox.appendChild(el("div", "lbl", "Reason why this query is not applicable (will appear in the reply)"));
  var rs = el("textarea", "rs"); rs.value = q.naReason; rs.placeholder = "State the reason, e.g. the assessee has no such transaction or the provision is not attracted ..."; nabox.appendChild(rs);
  var latbox = el("div", "info", "This query will not be answered now. The letter will state that the reply to it will be furnished at the next hearing, together with the other queries marked in the same way.");
  var main = el("div"); body.appendChild(main);
  main.appendChild(el("div", "lbl", "How will this query be answered?"));
  var hw = el("select", "hw");
  [["detail", "Details submitted in the reply (type below)"], ["enclosed", "Details enclosed as annexure (attach below)"]].forEach(function (o) { var op = el("option", null, o[1]); op.value = o[0]; hw.appendChild(op); });
  hw.value = q.how; main.appendChild(hw); body.appendChild(nabox); body.appendChild(latbox);
  main.appendChild(el("div", "lbl", "Proposed answer (editable)"));
  var ta = el("textarea"); ta.value = q.reply; main.appendChild(ta);
  var row = el("div", "row");
  var ins = el("button", null, "Insert enclosure statement"), cp = el("button", null, "Copy this answer");
  var rd = el("button", null, "Redraft from query"); rd.title = "Rebuild the starter answer from the wording of the query"; row.appendChild(ins); row.appendChild(rd); row.appendChild(cp); main.appendChild(row);
  var bm = el("div", "info"); bm.hidden = true; main.appendChild(bm);
  var bmT = 0;
  function say2(t, bad, undo) {
    bm.hidden = false; bm.className = bad ? "warn" : "info"; bm.textContent = t + " ";
    if (undo) { var u = el("button", null, "Undo"); u.onclick = function () { undo(); bm.hidden = true; }; bm.appendChild(u); }
    clearTimeout(bmT); bmT = setTimeout(function () { bm.hidden = true; }, 9000);
  }
  var fl = el("div"); body.insertBefore(fl, main);

  main.appendChild(researchPanel(q, function (t) { q.notes = (q.notes ? q.notes + "\n\n" : "") + t; nt.value = q.notes; autosize(nt); save(); }));
  main.appendChild(el("div", "lbl", "Table"));
  var tbox = el("div"); main.appendChild(tbox);
  main.appendChild(el("div", "lbl", "Attachments"));
  var abox = el("div"); main.appendChild(abox);
  body.appendChild(el("div", "lbl", "Reviewer notes (not part of the reply)"));
  var nt = el("textarea", "sm"); nt.value = q.notes; nt.placeholder = "Documents to collect, queries for the client, points to verify ..."; body.appendChild(nt);

  function setStatus(s) { q.status = s; sel.value = s; sel.className = "st " + stClass(s); }
  function refresh() {
    fl.innerHTML = "";
    flags(q).forEach(function (f) { fl.appendChild(el("div", f.b ? "warn" : "info", f.m)); });
    updateSummary(); applyFilter();
  }
  function showMode() { main.hidden = q.mode !== "applicable"; nabox.hidden = q.mode !== "na"; latbox.hidden = q.mode !== "later"; }
  hw.onchange = function () {
    if (hw.value === "enclosed") { q.prevDetail = q.reply; q.how = "enclosed"; q.reply = encFirst(q); q.enc_auto = ""; }
    else { q.how = "detail"; q.reply = q.prevDetail != null ? q.prevDetail : P.skeleton({ no: q.no, stem: q.stem, wording: q.wording, cols: q.table && q.table.fromNotice ? q.table.cols : [] }); q.prevDetail = null; q.enc_auto = ""; }
    ta.value = q.reply; if (q.how === "detail" && q.attachments.length) syncEnc(q, ta); autosize(ta); changed();
  };
  ap.onchange = function () { q.mode = ap.value; showMode(); changed(); };
  rs.oninput = function () { q.naReason = rs.value; autosize(rs); changed(); };
  showMode();
  function changed() { if (q.status === "Approved") setStatus("Draft"); refresh(); save(); }

  ta.oninput = function () { q.reply = ta.value; autosize(ta); changed(); };
  nt.oninput = function () { q.notes = nt.value; autosize(nt); save(); };
  rd.onclick = function () {
    if (q.how === "enclosed") { say2("This query is set to \u201CDetails enclosed\u201D. Change it to \u201CDetails submitted in the reply\u201D first.", true); return; }
    var fresh = P.skeleton({ no: q.no, stem: q.stem, wording: q.wording, cols: q.table && q.table.fromNotice ? q.table.cols : [] }), prev = q.reply, prevAuto = q.enc_auto;
    q.reply = fresh; q.enc_auto = ""; ta.value = fresh; if (q.attachments.length) syncEnc(q, ta); autosize(ta); changed();
    say2(prev === q.reply ? "The answer is already the starter answer for this query." : "Starter answer rebuilt from the query.", false, prev === q.reply ? null : function () { q.reply = prev; q.enc_auto = prevAuto; ta.value = prev; autosize(ta); changed(); });
  };
  cp.onclick = function () { copy(ta.value, cp, ta); };
  ins.onclick = function () {
    if (!q.attachments.length) { say2("No attachment yet. Add the document under \u201CAttachments\u201D below (Attach documents); the enclosure statement is then written from its annexure number and page numbers.", true); abox.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    var before = ta.value; syncEnc(q, ta); autosize(ta); changed();
    say2(before === ta.value ? "The enclosure statement is already in the answer." : "Enclosure statement added to the answer.", false);
  };
  sel.onchange = function () {
    if (sel.value === "Approved") {
      var blocking = flags(q).filter(function (f) { return f.b; });
      if (blocking.length) { sel.value = q.status; refresh(); fl.insertBefore(el("div", "warn", "Cannot mark Approved: resolve the red flags first."), fl.firstChild); return; }
    }
    setStatus(sel.value); updateSummary(); applyFilter(); save();
  };

  /* table area */
  function drawTable() {
    tbox.innerHTML = "";
    var t = q.table;
    if (!t) {
      if (q.needsTable) tbox.appendChild(el("div", "info", "The notice asks for a table format in this query, but its columns could not be read automatically. Insert a table and type the column headings from the notice."));
      var r = el("div", "row");
      var b1 = el("button", q.needsTable ? "pri" : null, "Insert table"); b1.onclick = function () { q.table = { cols: ["Column 1", "Column 2", "Column 3"], rows: [blankRow(3)], fromNotice: false }; drawTable(); changed(); };
      r.appendChild(b1); tbox.appendChild(r); return;
    }
    if (t.fromNotice) tbox.appendChild(el("div", "pg", "Columns taken from the notice. Check them against the notice and edit if needed."));
    if (t.raw) {
      var dt = el("details", "ctx"); dt.appendChild(el("summary", null, "Heading lines as printed in the notice"));
      var pre = el("div", null, t.raw.replace(/\s*\|\s*/g, "  |  ")); pre.style.whiteSpace = "pre-wrap"; dt.appendChild(pre); tbox.appendChild(dt);
    }
    var hr0 = el("div", "row"), hin = el("input"); hin.type = "text"; hin.placeholder = "Type all column headings separated by ;  e.g.  Sr. No.; Name; Complete address; PAN; Phone number"; hin.style.flex = "1"; hin.setAttribute("aria-label", "Column headings");
    var hb = el("button", null, "Set headings");
    hb.onclick = function () { var c = hin.value.split(/\s*[;\t]\s*/).map(function (x) { return x.trim(); }).filter(Boolean); if (!c.length) return; t.cols = c; t.rows = t.rows.map(function (r) { var n = c.map(function (_, i) { return r[i] || ""; }); return n; }); if (!t.rows.length) t.rows = [blankRow(c.length)]; t.fromNotice = false; drawTable(); changed(); };
    hr0.appendChild(hin); hr0.appendChild(hb); tbox.appendChild(hr0);
    var wrap = el("div", "tbl-wrap"), tb = el("table", "t"), hr = el("tr");
    t.cols.forEach(function (c, ci) {
      var th = el("th"), inp = el("input"); inp.type = "text"; inp.value = c; inp.setAttribute("aria-label", "Column heading");
      inp.oninput = function () { t.cols[ci] = inp.value; changed(); }; th.appendChild(inp); hr.appendChild(th);
    });
    hr.appendChild(el("th")); tb.appendChild(hr);
    t.rows.forEach(function (rw, ri) {
      var tr = el("tr");
      t.cols.forEach(function (c, ci) {
        var td = el("td"), inp = el("input"); inp.type = "text"; inp.value = rw[ci] || ""; inp.setAttribute("aria-label", "Cell");
        inp.oninput = function () { rw[ci] = inp.value; changed(); }; td.appendChild(inp); tr.appendChild(td);
      });
      var tx = el("td", "x"), xb = el("button", null, "✕"); xb.title = "Delete row";
      xb.onclick = function () { t.rows.splice(ri, 1); drawTable(); changed(); }; tx.appendChild(xb); tr.appendChild(tx); tb.appendChild(tr);
    });
    wrap.appendChild(tb); tbox.appendChild(wrap);
    var r2 = el("div", "row");
    function btn(label, fn) { var b = el("button", null, label); b.onclick = fn; r2.appendChild(b); return b; }
    btn("+ Row", function () { t.rows.push(blankRow(t.cols.length)); drawTable(); changed(); });
    btn("+ Column", function () { t.cols.push("Column " + (t.cols.length + 1)); t.rows.forEach(function (x) { x.push(""); }); drawTable(); changed(); });
    btn("− Column", function () { if (t.cols.length > 1) { t.cols.pop(); t.rows.forEach(function (x) { x.pop(); }); drawTable(); changed(); } });
    var pasteBtn = btn("Paste from Excel", function () { pbox.hidden = !pbox.hidden; });
    var lab = el("label", "btn", "Import CSV / Excel"), fi = el("input"); fi.type = "file"; fi.accept = ".csv,.tsv,.txt,.xlsx,.xls"; fi.hidden = true; lab.appendChild(fi); r2.appendChild(lab);
    btn("Remove table", function () { q.table = null; drawTable(); changed(); });
    tbox.appendChild(r2);
    var pbox = el("div"); pbox.hidden = true;
    var pt = el("textarea", "sm"); pt.placeholder = "Copy cells in Excel and paste them here";
    var pr = el("div", "row"), hc = el("label", "inc"), hk = el("input"); hk.type = "checkbox"; hc.appendChild(hk); hc.appendChild(document.createTextNode(" First row is the heading"));
    var pa = el("button", "pri", "Add to table"); pa.onclick = function () { applyGrid(q, parseGrid(pt.value), hk.checked); pt.value = ""; drawTable(); changed(); };
    pr.appendChild(pa); pr.appendChild(hc); pbox.appendChild(pt); pbox.appendChild(pr); tbox.appendChild(pbox);
    fi.onchange = async function () {
      var f = fi.files[0]; if (!f) return; var grid;
      try {
        if (/\.xlsx?$/i.test(f.name)) {
          if (!window.XLSX) await loadScript("https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js");
          var wb = window.XLSX.read(await f.arrayBuffer(), { type: "array" });
          grid = window.XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, defval: "" }).map(function (r) { return r.map(String); });
        } else grid = parseGrid(await f.text());
        applyGrid(q, grid, true); drawTable(); changed();
      } catch (e) { tbox.insertBefore(el("div", "warn", "Could not import the file: " + e.message), tbox.firstChild); }
    };
  }

  /* attachments */
  function drawAtt() {
    abox.innerHTML = "";
    q.attachments.forEach(function (a, i) {
      var r = el("div", "arow");
      r.appendChild(el("span", "nm", a.name + (a.size ? " (" + Math.max(1, Math.round(a.size / 1024)) + " KB)" : "")));
      var an = el("input"); an.type = "text"; an.value = a.annexure; an.placeholder = "Annexure no."; an.setAttribute("aria-label", "Annexure number");
      var ap = el("input"); ap.type = "text"; ap.value = a.pages; ap.placeholder = PH; ap.setAttribute("aria-label", "Page range");
      an.oninput = function () { a.annexure = an.value; syncEnc(q, ta); autosize(ta); changed(); };
      ap.oninput = function () { a.pages = ap.value; syncEnc(q, ta); autosize(ta); changed(); };
      var x = el("button", null, "✕"); x.title = "Remove attachment";
      x.onclick = function () { q.attachments.splice(i, 1); syncEnc(q, ta); autosize(ta); drawAtt(); changed(); };
      r.appendChild(an); r.appendChild(ap); r.appendChild(x); abox.appendChild(r);
    });
    var r2 = el("div", "row");
    var lab = el("label", "btn", "Attach documents"), fi = el("input"); fi.type = "file"; fi.multiple = true; fi.hidden = true; lab.appendChild(fi); r2.appendChild(lab);
    var nm = el("input"); nm.type = "text"; nm.placeholder = "or type a document name"; nm.setAttribute("aria-label", "Document name");
    var add = el("button", null, "Add name");
    function addAtt(name, size) { q.attachments.push({ id: uid(), name: name, size: size, annexure: "Annexure " + state.nextAnnex++, pages: "" }); }
    fi.onchange = function () { Array.prototype.forEach.call(fi.files, function (f) { addAtt(f.name, f.size); }); syncEnc(q, ta); autosize(ta); drawAtt(); changed(); };
    add.onclick = function () { var v = nm.value.trim(); if (!v) return; addAtt(v, 0); syncEnc(q, ta); autosize(ta); drawAtt(); changed(); };
    r2.appendChild(nm); r2.appendChild(add); abox.appendChild(r2);
    if (!q.attachments.length) abox.appendChild(el("div", "pg", "Attached files are not uploaded anywhere; only the names are kept here. Annexure numbers are assigned in order and can be edited."));
  }

  setStatus(q.status); drawTable(); drawAtt();
  return { card: card, ta: ta, nt: nt, refresh: refresh };
}

var views = {};
function renderAll() {
  var list = $("list"); list.innerHTML = ""; views = {};
  state.queries.forEach(function (q) { var v = renderCard(q); views[q.id] = v; list.appendChild(v.card); });
  state.queries.forEach(function (q) { var v = views[q.id]; autosize(v.ta); autosize(v.nt); v.refresh(); });
  var j = $("jump"); j.innerHTML = '<option value="">Go to query ...</option>';
  state.queries.forEach(function (q) { var o = el("option", null, "Query " + q.no); o.value = q.id; j.appendChild(o); });
}
function updateSummary() {
  var n = state.queries.length, a = state.queries.filter(function (q) { return q.status === "Approved"; }).length;
  var ir = state.queries.filter(function (q) { return q.status === "Information required"; }).length;
  $("summary").textContent = n + " queries and sub-queries · " + a + " approved · " + ir + " need information";
}
function applyFilter() {
  var f = $("filter").value;
  state.queries.forEach(function (q) {
    var v = views[q.id]; if (!v) return;
    var show = f === "all" || (f === "ph" ? /\[[^\]]+\]/.test(q.reply) : q.status === f);
    v.card.style.display = show ? "" : "none";
  });
}

function showWork() {
  $("intake").hidden = true; $("work").hidden = false;
  ["name", "hearing", "section", "ay", "date", "due", "pan", "din", "issuer", "authority", "office", "city", "sigName", "sigDesig", "closing"].forEach(function (k) { $("m_" + k).value = state.meta[k] || ""; });
  $("engNote").textContent = state.engine ? "Notice read by: " + state.engine + ". Check each query against the notice." : "";
  $("full").hidden = true; renderAll(); updateSummary(); window.scrollTo(0, 0);
}
function showIntake() { $("work").hidden = true; $("intake").hidden = false; setMsg(""); }

/* ---------- copy, export ---------- */
function copy(text, btn, src) {
  var done = function () { var o = btn.textContent; btn.textContent = "Copied"; setTimeout(function () { btn.textContent = o; }, 1400); };
  function fb() { try { var t = src; if (!t) { t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); } t.select(); document.execCommand("copy"); if (!src) document.body.removeChild(t); done(); } catch (e) { btn.textContent = "Select and copy manually"; } }
  try { navigator.clipboard.writeText(text).then(done, fb); } catch (e) { fb(); }
}
function tableText(t) {
  if (!t || !t.cols.length) return "";
  return [t.cols.join("\t")].concat(t.rows.map(function (r) { return r.join("\t"); })).join("\n");
}
function dh(d) { return String(d || "").replace(/\//g, "-"); }
function toLines() {
  var m = state.meta, l = [m.authority || "[Designation of the issuing authority]", m.office || "[Office of the issuing authority]"];
  if (m.city) l.push(m.city);
  return l;
}
function kindAttn() { var n = (state.meta.issuer || "").trim(); return n ? "Kind Attn: " + n : ""; }
function hdrLines() {
  var m = state.meta;
  return { rows: [["Name", m.name || "[Name of assessee]"], ["Asst Year", m.ay || "[A.Y.]"], ["PAN", m.pan || "[PAN]"], ["Date of Hearing", m.hearing || "[Date of hearing]"]],
    subject: "Subject: - Reply to query raised under section " + (m.section || "[section]") + " of the Act dated " + (dh(m.date) || "[date of notice]") };
}
function joinNos(a) { return a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1]; }
function replyOf(q) {
  if (q.mode === "na") return "In response to Query No. " + q.no + ", the assessee would like to submit that this query is not applicable to the assessee for the following reason: " + (q.naReason.trim() || "[reason to be stated]");
  return q.reply || "[To be provided]";
}
function laterSentence() {
  var l = state.queries.filter(function (q) { return q.mode === "later"; }).map(function (q) { return q.no; });
  if (!l.length) return "";
  return "Further, the assessee would like to submit that the reply to Query No. " + joinNos(l) + " will be furnished at the next hearing.";
}
function sigLines() { var m = state.meta; return [m.sigName || "[Name of signatory]", m.sigDesig || "[Designation]"]; }
function fullText() {
  var h = hdrLines(), out = "To,\n" + toLines().join("\n") + "\n\nSir,\n\n";
  h.rows.forEach(function (r) { out += r[0] + "\t: " + r[1] + "\n"; });
  out += "\n" + (kindAttn() ? kindAttn() + "\n\n" : "") + h.subject + "\n\n";
  state.queries.forEach(function (q) {
    if (q.mode === "later") return;
    out += q.no + ".\t" + replyOf(q).replace(/\n+/g, "\n\t") + "\n";
    var tt = q.mode === "applicable" ? tableText(q.table) : ""; if (tt) out += "\n" + tt + "\n";
    out += "\n";
  });
  var ls = laterSentence(); if (ls) out += ls + "\n\n";
  if (state.meta.closing.trim()) out += state.meta.closing.trim() + "\n\n";
  return out + "Yours faithfully,\n\n\n" + sigLines().join("\n") + "\n";
}
function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
function docHtml() {
  var hd = hdrLines(), h = "<html><head><meta charset='utf-8'></head><body style='font-family:Cambria,Times New Roman;font-size:12pt'>";
  h += "<p>To,<br>" + toLines().map(esc).join("<br>") + "</p><p>Sir,</p>";
  h += "<table style='margin-left:60pt;border-collapse:collapse'>" + hd.rows.map(function (r) { return "<tr><td style='padding:3pt 20pt 3pt 0'>" + r[0] + "</td><td style='padding:3pt 6pt'>:</td><td>" + esc(r[1]) + "</td></tr>"; }).join("") + "</table>";
  h += "<hr>" + (kindAttn() ? "<p><b>" + esc(kindAttn()) + "</b></p>" : "") + "<p style='text-align:center'><b><u>" + esc(hd.subject) + "</u></b></p>";
  function para(t) { return "<p style='text-align:justify;margin:0 0 6pt'>" + esc(t) + "</p>"; }
  state.queries.forEach(function (q) {
    if (q.mode === "later") return;
    h += "<table style='width:100%;border-collapse:collapse'><tr><td style='width:42pt;vertical-align:top'><b>" + esc(q.no) + ".</b></td><td style='vertical-align:top'>";
    h += replyOf(q).split(/\n+/).map(para).join("");
    if (q.mode === "applicable" && q.table && q.table.cols.length) {
      h += "<table border='1' cellspacing='0' cellpadding='4' style='border-collapse:collapse;width:100%;font-size:10pt'><tr>" + q.table.cols.map(function (c) { return "<th>" + esc(c) + "</th>"; }).join("") + "</tr>" +
        q.table.rows.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + esc(c) + "</td>"; }).join("") + "</tr>"; }).join("") + "</table><p></p>";
    }
    h += "</td></tr></table>";
  });
  var ls = laterSentence(); if (ls) h += "<p style='text-align:justify'>" + esc(ls) + "</p>";
  if (state.meta.closing.trim()) h += "<p style='text-align:justify;text-indent:36pt;line-height:1.6'>" + esc(state.meta.closing.trim()) + "</p>";
  h += "<p>Yours faithfully,</p><p>&nbsp;</p><p>" + sigLines().map(esc).join("<br>") + "</p>";
  var ann = [];
  state.queries.forEach(function (q) { if (q.mode !== "applicable") return; q.attachments.forEach(function (a) { ann.push([a.annexure, a.name, "Query " + q.no, a.pages || PH]); }); });
  if (ann.length) {
    ann.sort(function (a, b) { return a[0].localeCompare(b[0], undefined, { numeric: true }); });
    h += "<p><b>Index of annexures</b></p><table border='1' cellspacing='0' cellpadding='4' style='border-collapse:collapse;width:100%;font-size:10pt'><tr><th>Annexure</th><th>Document</th><th>Query</th><th>Pages</th></tr>" +
      ann.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + esc(c) + "</td>"; }).join("") + "</tr>"; }).join("") + "</table>";
  }
  return h + "</body></html>";
}
function docxBlob() {
  var D = window.DX, hd = hdrLines(), m = state.meta, x = "";
  x += D.p("To,", { after: 0 }) + toLines().map(function (l) { return D.p(l, { after: 0 }); }).join("") + D.p("", { after: 60 }) + D.p("Sir,", { after: 120 });
  x += D.table(null, hd.rows.map(function (r) { return [r[0], ":  " + r[1]]; }), 7000, { grid: false, sz: 24, widths: [2400, 4600] });
  x += D.p("", { rule: true, after: 120 }) + (kindAttn() ? D.p(kindAttn(), { b: true, after: 120 }) : "") + D.p(hd.subject, { jc: "center", b: true, u: true, after: 200 });
  state.queries.forEach(function (q) {
    if (q.mode === "later") return;
    x += D.reply(q.no, replyOf(q).split(/\n+/), q.mode === "applicable" ? q.table : null, D.W);
  });
  var ls = laterSentence(); if (ls) x += D.p(ls, { jc: "both", before: 120 });
  if (m.closing.trim()) x += D.p(m.closing.trim(), { jc: "both", first: 720, line: 360, before: 120 });
  x += D.p("Yours faithfully,", { before: 120, after: 600 }) + sigLines().map(function (l) { return D.p(l, { after: 0 }); }).join("");
  var ann = [];
  state.queries.forEach(function (q) { if (q.mode !== "applicable") return; q.attachments.forEach(function (a) { ann.push([a.annexure, a.name, "Query " + q.no, a.pages || PH]); }); });
  if (ann.length) {
    ann.sort(function (a, b) { return a[0].localeCompare(b[0], undefined, { numeric: true }); });
    x += D.p("Index of annexures", { b: true, before: 360 }) + D.table(["Annexure", "Document", "Query", "Pages"], ann, D.W, { sz: 20 });
  }
  return D.pack(x);
}
function say(t, bad) { var s = $("saveMsg"); if (s) { s.textContent = t; s.className = bad ? "warn" : "info"; } }
/* Save through the host (claude.ai artifact) when available, otherwise a normal browser download. direct = skip the host. */
async function saveFile(name, data, type, direct) {
  var blob = data instanceof Blob ? data : new Blob([data], { type: type });
  if (!direct) {
    try {
      if (typeof claude !== "undefined" && claude && claude.use) {
        var dl = await claude.use("downloads");
        if (dl) { await dl.save({ filename: name, data: blob }); say("Saved: " + name); return; }
      }
    } catch (e) {
      if (e && e.code === "declined") { say("Save cancelled."); return; }
      say("The host could not save the file (" + ((e && (e.code || e.message)) || "error") + "). Trying a normal download.", true);
    }
  }
  try {
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
    say("Download started: " + name + ". If nothing arrives, use Save, or copy the full reply.");
  } catch (e2) { say("Download is blocked here: " + e2.message + ". Use Copy full reply instead.", true); }
}

/* ---------- wiring ---------- */
$("noticeFile").onchange = function () { if (this.files.length) handleFiles(this.files); this.value = ""; };
var drop = $("drop");
["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("over"); }); });
["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("over"); }); });
drop.addEventListener("drop", function (e) { if (e.dataTransfer && e.dataTransfer.files.length) handleFiles(e.dataTransfer.files); });
$("pasteBtn").onclick = function () { $("pasteBox").hidden = !$("pasteBox").hidden; };
$("readTxt").onclick = function () { var t = $("noticeTxt").value.trim(); if (!t) { setMsg("Paste the notice text first."); return; } processNotice(t, [], "pasted text", false); };
$("demoBtn").onclick = function () { processNotice(DEMO_NOTICE_TEXT, [], "demo notice (fictitious)", true); };
$("demoBtn2").onclick = function () { processNotice(DEMO2_NOTICE_TEXT, [], "demo notice 2 (fictitious)", true); };
$("promptBtn").onclick = function () {
  if (!lastText) { setMsg("Upload or paste the notice first, then copy the prompt."); $("eng").open = true; return; }
  copy(aiPrompt(lastText), $("promptBtn"));
};
$("loadJson").onclick = function () {
  try {
    var j = extractJson($("aiJson").value), r = fromAI(j);
    if (!r.queries.length) throw new Error("no queries in the answer");
    state = normalizeState({ meta: r.meta, queries: r.queries, nextAnnex: 1, engine: "AI tool (pasted answer)" }); save(); showWork();
  } catch (e) { setMsg("Could not load the answer: " + e.message); }
};
["name", "hearing", "section", "ay", "date", "due", "pan", "din", "issuer", "authority", "office", "city", "sigName", "sigDesig", "closing"].forEach(function (k) { $("m_" + k).oninput = function () { state.meta[k] = this.value; save(); }; });
$("filter").onchange = applyFilter;
$("jump").onchange = function () {
  var v = views[this.value]; if (!v) return;
  $("filter").value = "all"; applyFilter(); v.card.classList.remove("collapsed"); v.card.scrollIntoView({ behavior: "smooth", block: "start" }); this.value = "";
};
function setAll(c) { state.queries.forEach(function (q) { var v = views[q.id]; v.card.classList.toggle("collapsed", c); v.card.querySelector(".tog").textContent = c ? "▸" : "▾"; }); }
$("collapseAll").onclick = function () { setAll(true); };
$("expandAll").onclick = function () { setAll(false); };
$("copyAll").onclick = function () { var t = fullText(); $("fullTxt").value = t; $("full").hidden = false; copy(t, $("copyAll"), $("fullTxt")); };
$("saveDoc").onclick = function () { saveFile(workName(".docx"), docxBlob(), ""); };
$("dlDoc").onclick = function () { saveFile(workName(".docx"), docxBlob(), "", true); };
$("dlTxt").onclick = function () { saveFile(workName(".txt"), fullText(), "text/plain"); };
function workName(ext) {
  var m = state.meta;
  var parts = [m.pan, m.ay, m.section, m.date].map(function (x) { return String(x || "").trim().replace(/[\/\\:*?"<>|\s]+/g, "-").replace(/^-+|-+$/g, ""); });
  var s = parts.filter(Boolean).join("_");
  return (s || "notice_reply_work") + (ext || ".json");
}
$("saveJson").onclick = function () { saveFile(workName(), JSON.stringify(state, null, 1), "application/json"); };
$("jsonFile").onchange = async function () {
  var f = this.files[0]; this.value = ""; if (!f) return;
  try { var s = JSON.parse(await f.text()); if (!Array.isArray(s.queries) || !s.queries.length) throw new Error("not a saved work file"); state = normalizeState(s); save(); showWork(); }
  catch (e) { $("summary").textContent = "Could not load: " + e.message; }
};
var armed = false;
$("newNotice").onclick = function () {
  if (!armed) { armed = true; this.textContent = "Click again to discard this work"; var b = this; setTimeout(function () { armed = false; b.textContent = "Upload a different notice"; }, 4000); return; }
  armed = false; this.textContent = "Upload a different notice"; state = normalizeState({ queries: [] }); save(); showIntake();
};

try { var k = localStorage.getItem("aica-nrw-key"); if (k) { $("apiKey").value = k; $("remember").checked = true; } var mo = localStorage.getItem("aica-nrw-model"); if (mo) $("modelId").value = mo; } catch (e) {}
try { var s0 = JSON.parse(localStorage.getItem(KEY) || "null"); if (s0 && Array.isArray(s0.queries) && s0.queries.length) { state = normalizeState(s0); showWork(); } } catch (e) {}
})();
