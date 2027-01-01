"use strict";
/* Ask tab (question library + chat) and the floating analyst drawer. */
const PCT_RE = /pct|share|mape/i;
const INT_RE = /(run|rank|count|months|^n$|n_obs|obs|year|persist|lines|codes)/i;
function qaCols(columns, rows) {
  return columns.map((k) => {
    const sample = rows.find((r) => r[k] != null);
    const isNum = sample && typeof sample[k] === "number";
    let t = "text";
    if (k === "direction" || /direction$/.test(k)) t = "dir";
    else if (isNum && PCT_RE.test(k)) t = "pct";
    else if (isNum && INT_RE.test(k)) t = "int";
    else if (isNum) t = "amt";
    const dirk = /yoy/.test(k) ? "yoy_direction" : /^(variance|fav_impact|fye_vs_budget)/.test(k) ? (columns.includes("direction") ? "direction" : undefined) : undefined;
    return { k, l: k.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()), t: t === "dir" ? "dir" : t, sign: /_abs|impact|growth/.test(k), dirk: t === "amt" || t === "pct" ? dirk : undefined, cls: k === "gl_code" ? "mono" : "" };
  });
}
const boldNums = (t) => esc(t).replace(/([+−-]?\d[\d,]*(?:\.\d+)?\s?(?:Lacs|Cr|K|M|%))/g, "<b>$1</b>");
function answerHTML(it, compact, idx) {
  const label = it.label === "computed" ? '<span class="pill">Computed</span>' : '<span class="pill ai">AI-assisted</span>';
  const filt = esc((it.filters || "").replace(/ \| /g, " · "));
  const ver = it.label !== "computed" ? (it.verified ? '<span class="tag">Verified against computed tables</span>' : '<span class="tag warn">Not verified</span>') : "";
  const body = it.label !== "computed" && !it.verified ? `<div class="banner">${esc(it.text)}</div>` : `<div class="body">${boldNums(it.text)}</div>`;
  const tbl = it.rows && it.rows.length ? tableHTML(qaCols(it.columns, it.rows), it.rows.slice(0, compact ? 6 : 200), { id: "qa" + idx + (compact ? "c" : ""), name: "Answer " + (idx + 1), noExport: compact, maxH: compact ? 220 : 380 }) : "";
  const chart = !compact && it.chart ? `<div class="plot h300" id="qaPlot${idx}"></div>` : "";
  const chk = it.check && it.verified ? `<div class="check"><span class="fav">${ICON.ok}</span><span>${esc(it.check)}</span></div>` : "";
  return `<div class="ubub">${esc(it.question)}</div><div class="card ans"><div class="meta">${label}<span>${filt}</span>${ver}</div>${body}${tbl}${chart}${chk}
    <div class="acts"><button class="btn small" data-addrep="${it.i}">Add to report</button>${it.open_tab ? `<button class="btn small" data-opentab="${it.open_tab}">Open in ${{ gl: "By GL", cc: "By Cost Centre", fy1: "FY+1", forecast: "Forecast" }[it.open_tab]} tab</button>` : ""}</div></div>`;
}
function paintCharts(items, root, fresh) {
  items.forEach((it, i) => { const el = $("#qaPlot" + i, root); if (el && fresh && i !== items.length - 1) el.dataset.noanim = "1"; if (el && it.chart) Plotly.newPlot(el, it.chart.data, { ...it.chart.layout, height: 300, title: undefined, margin: { l: 56, r: 20, t: 10, b: 50 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: PF }, { displayModeBar: false, responsive: true }); });
}
async function ensureLib() { if (!ST.lib) ST.lib = await api("/api/ask/library"); return ST.lib; }
function askSide() {
  if (!ST.lib) { ensureLib().then(() => { if (ST.tab === "ask") renderSide(); }); return '<div class="sh">Question library</div><div class="note">Loading…</div>'; }
  return `<div class="sh">Question library</div><div class="qlib">${(() => { let n = 0; return ST.lib.map((th, ti) => `<h4 style="--i:${ti}">${esc(th.theme)}</h4><div class="chips">${th.questions.map((q) => `<button class="chip" style="--i:${n++}" data-q="${q.qid}" data-qt="${esc(q.text || "")}">${esc(q.label)}</button>`).join("")}</div>`).join(""); })()}</div>
    <hr class="hr"><div class="note">Listed questions are answered by computation. Anything else is sent to the model with the computed tables, and every figure is verified back against them before it is shown.</div>`;
}
function filtersLine() {
  const c = ST.cfg; return ["Period " + periodTitle(), c.cost_centres.length ? c.cost_centres.join(", ") : "All cost centres", c.groups.length ? c.groups.join(", ") : "All groups"].join(" · ");
}
const THINK = ["Reading your data…", "Matching your question to the figures…", "Computing the answer…", "Checking every number…"];
const aSleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function runAsk(p, after) {
  const sel = ST.tab === "ask" ? $("#chatBox") : $("#drawerBody");
  if (sel) {
    sel.querySelector(".empty") && sel.querySelector(".empty").remove();
    sel.insertAdjacentHTML("beforeend", `<div class="ubub new">${esc(p.text || (ST.libFlat && ST.libFlat[p.qid]) || "…")}</div><div class="card ans think" id="pending"><div class="thinkrow">${aiAvatar("sm")}<div class="tcol"><div class="tstep" id="tstep">${THINK[0]}</div><div class="typing"><i></i><i></i><i></i></div></div></div><div class="tbar"><span></span></div></div>`);
    smoothTo($("#pending"));
    let k = 0; const iv = setInterval(() => { const t = $("#tstep"); if (!t) { clearInterval(iv); return; } k = Math.min(k + 1, THINK.length - 1); t.classList.remove("sw"); void t.offsetWidth; t.textContent = THINK[k]; t.classList.add("sw"); }, 700);
  }
  try { const [it] = await Promise.all([post("/api/ask", p), aSleep(sel ? 1500 : 0)]); ST.chat.push(it); ST.fresh = true; } catch (e) { toast(e.message, 4500); }
  const pend = $("#pending"); if (pend) { pend.classList.add("done"); await aSleep(160); pend.remove(); }
  if (after) after();
}
function smoothTo(el) { if (el && el.scrollIntoView) el.scrollIntoView({ behavior: "smooth", block: "end" }); }
/* Wrap each word so the answer text appears word by word. */
function revealWords(el) {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = []; while (w.nextNode()) nodes.push(w.currentNode);
  let i = 0;
  nodes.forEach((n) => { const f = document.createDocumentFragment(); n.textContent.split(/(\s+)/).forEach((t) => { if (!t.trim()) { f.appendChild(document.createTextNode(t)); return; } const sp = document.createElement("span"); sp.className = "w"; sp.style.animationDelay = (260 + Math.min(i++ * 26, 1500)) + "ms"; sp.textContent = t; f.appendChild(sp); }); n.parentNode.replaceChild(f, n); });
}
function revealAnswer(card) {
  if (!card) return;
  card.classList.add("new");
  const body = card.querySelector(".body"); if (body) revealWords(body);
  card.querySelectorAll("tbody tr").forEach((tr, i) => { tr.style.animationDelay = (420 + Math.min(i, 12) * 45) + "ms"; });
  card.querySelectorAll(".meta > *").forEach((n, i) => { n.style.animationDelay = (60 + i * 80) + "ms"; });
}
async function loadChat() { const r = await api("/api/chat"); ST.chat = r.items; ST.reportCount = r.report_count; }
function renderChat(box, compact) {
  const items = compact ? ST.chat.slice(-4) : ST.chat; const fresh = !!ST.fresh; ST.fresh = false;
  box.innerHTML = items.length ? items.map((it, n) => answerHTML(it, compact, it.i)).join("") : `<div class="empty">${compact ? "Ask about your variances, forecast or next-year budget." : "Pick a question from the library on the left, or type your own below. Curated questions are computed from your data. Others go to the language model, and every number it returns is checked against the data first."}</div>`;
  if (!compact) paintCharts(items.map((it) => ({ ...it })), box, fresh);
  if (fresh && items.length) { const a = box.querySelectorAll(".card.ans"), u = box.querySelectorAll(".ubub"); revealAnswer(a[a.length - 1]); if (u.length) u[u.length - 1].classList.add("new"); smoothTo(a[a.length - 1]); }
}
async function tabAsk(main, tok) {
  await Promise.all([ensureLib(), loadChat()]); if (stale(tok)) return;
  ST.libFlat = {}; ST.lib.forEach((t) => t.questions.forEach((q) => { ST.libFlat[q.qid] = q.label; }));
  renderSide();
  main.innerHTML = `<div class="askgrid"><aside class="qlibcol">${askSide()}</aside><div class="chatwrap"><div class="pagehead"><h2>${aiAvatar("md")}Ask — AI analyst</h2><span class="sub">Filters in force: ${esc(filtersLine())}</span><span class="spacer"></span>
      ${ST.reportCount ? `<button class="btn small" id="dlRep">Download report (${ST.reportCount})</button>` : ""}${ST.chat.length ? `<button class="btn small ghost" id="clrChat">Clear chat</button>` : ""}</div>
    ${ST.state.llm ? "" : `<div class="banner info">Ask in your own words: the analyst answers questions about any cost centre, GL line, month, forecast or FY+1 figure straight from your data, with no key needed. An API key is only needed for open-ended questions outside the data.</div>`}
    <div id="chatBox"></div>
    <div class="askbar"><input id="askIn" placeholder="Ask anything about the variance, forecast or next-year budget…" autocomplete="off"><button class="btn primary" id="askGo" style="padding:11px 22px">Ask</button></div></div></div>`;
  const box = $("#chatBox"); renderChat(box, false); bindAsk(main); $("#askIn").focus();
  window.scrollTo(0, document.body.scrollHeight);
}
function bindAsk(root) {
  const go = async () => {
    const inp = $("#askIn"); const t = inp.value.trim(); if (!t) return; inp.value = "";
    await runAsk({ text: t }, () => { const b = $("#chatBox"); renderChat(b, false); });
  };
  $("#askGo").onclick = go; $("#askIn").onkeydown = (e) => { if (e.key === "Enter") go(); };
}
document.addEventListener("click", async (e) => {
  const q = e.target.closest("[data-q]");
  if (q && ST.tab === "ask") { $$(".qlibcol .chip").forEach((c) => c.classList.toggle("on", c === q)); await runAsk(q.dataset.qt ? { text: q.dataset.qt } : { qid: q.dataset.q }, () => { renderChat($("#chatBox"), false); }); return; }
  const ad = e.target.closest("[data-addrep]");
  if (ad) { try { const r = await api("/api/report/add", { i: +ad.dataset.addrep }); ST.reportCount = r.count; toast("Added to report (" + r.count + ")"); const b = $("#dlRep"); if (b) b.textContent = `Download report (${r.count})`; } catch (err) { toast(err.message); } return; }
  const ot = e.target.closest("[data-opentab]");
  if (ot) { closeDrawer(); switchTab(ot.dataset.opentab); return; }
  if (e.target.id === "dlRep") { download("/api/export/report", {}, "analyst_report.xlsx"); return; }
  if (e.target.id === "clrChat") { await api("/api/chat/clear", {}); ST.chat = []; loadTab(); return; }
  if (e.target.closest("#drawerClose")) { closeDrawer(); return; }
  const dqq = e.target.closest("[data-dqq]");
  if (dqq) { ST.dmode = "chat"; drawerBody(); await runAsk((dqq.dataset.dqt ? { text: dqq.dataset.dqt } : { qid: dqq.dataset.dqq }), drawerBody); return; }
  const dm = e.target.closest("[data-dmode]");
  if (dm) { ST.dmode = dm.dataset.dmode; drawerBody(); return; }
});

/* ---------- floating AI analyst: click the avatar, pick a question, get the answer */
function drawerBody() {
  const b = $("#drawerBody"); if (!b) return;
  $$("[data-dmode]").forEach((x) => x.classList.toggle("on", x.dataset.dmode === ST.dmode));
  const n = $("#dcount"); if (n) n.textContent = ST.chat.length;
  if (ST.dmode === "chat") { renderChat(b, true); b.scrollTop = b.scrollHeight; return; }
  b.innerHTML = `<div class="greet">${aiAvatar("sm")}<div class="bubble">Hi, I'm your analyst. Tap any question and I'll work it out from your data. Every figure is computed and traceable.</div></div>` +
    ST.lib.map((th) => `<div class="qtheme"><h4>${esc(th.theme)}</h4><div class="qchips">${th.questions.map((q, i) => `<button class="qchip" style="animation-delay:${120 + i * 45}ms" data-dqq="${q.qid}" data-dqt="${esc(q.text || "")}">${esc(q.label)}</button>`).join("")}</div></div>`).join("");
}
async function openDrawer() {
  if ($("#drawer")) return;
  await Promise.all([ensureLib(), loadChat()]);
  ST.libFlat = {}; ST.lib.forEach((t) => t.questions.forEach((q) => { ST.libFlat[q.qid] = q.label; }));
  ST.dmode = "q";
  const d = document.createElement("div"); d.className = "drawer"; d.id = "drawer";
  d.innerHTML = `<div class="dh ai">${aiAvatar("md")}<div style="flex:1;min-width:0"><h3>AI Analyst</h3><div class="dsub">Computed from your data · figures verified</div></div><button class="x" id="drawerClose" aria-label="Close">×</button></div>
    <div class="dtabs"><button data-dmode="q" class="on">Questions</button><button data-dmode="chat">Answers <span class="cnt" id="dcount">0</span></button><span class="dfilt" title="${esc(filtersLine())}">${esc(filtersLine())}</span></div>
    <div class="db" id="drawerBody"></div>
    <div class="df"><div class="askbar" style="margin:0;position:static;padding:6px 6px 6px 14px"><input id="drawerIn" placeholder="Or type your own question" autocomplete="off"><button class="btn primary small" id="drawerGo">Ask</button></div></div>`;
  document.body.appendChild(d); $("#fabwrap").classList.add("hide");
  drawerBody();
  const go = async () => { const i = $("#drawerIn"); const t = i.value.trim(); if (!t) return; i.value = ""; ST.dmode = "chat"; drawerBody(); await runAsk({ text: t }, drawerBody); };
  $("#drawerGo").onclick = go; $("#drawerIn").onkeydown = (e) => { if (e.key === "Enter") go(); };
}
function closeDrawer() { const d = $("#drawer"); if (d) d.remove(); const f = $("#fabwrap"); if (f && ST.tab !== "ask") f.classList.remove("hide"); }
