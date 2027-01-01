"use strict";
/* Core: state, api, formatting, tables, charts, app shell. */
const B = window.BRAND || {};
/* The logo: ascending bars (budget vs actual), a trend line and a lens (analysis). Set BRAND.logoText only to use letters instead. */
function brandLogo() {
  if (B.logoText) return esc(B.logoText);
  return `<svg viewBox="0 0 32 32" width="22" height="22" fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="17" width="4" height="9" rx="1" fill="#fff" stroke="none" opacity=".75"/><rect x="11.5" y="13" width="4" height="13" rx="1" fill="#fff" stroke="none" opacity=".88"/><rect x="18" y="9" width="4" height="17" rx="1" fill="#fff" stroke="none"/><path d="M4 12 L11 7 L16 10 L25 3" stroke-width="2.2"/><path d="M20.5 3 H25 V7.5" stroke-width="2.2"/><circle cx="25" cy="22" r="4.2" stroke-width="2"/><path d="M28.2 25.2 L30 27" stroke-width="2.2"/></svg>`;
}
const TABS = [["summary", "Executive Summary"], ["cc", "By Cost Centre"], ["gl", "By GL"], ["trend", "Trend & YoY"],
  ["forecast", "Forecast"], ["fy1", "FY+1 Budget Build"], ["ask", "Ask"], ["dq", "Data Quality"], ["audit", "Audit"]];
const UNITS = { lacs: { div: 1e5, dec: 1, lab: "₹ Lacs", sh: "L" }, crores: { div: 1e7, dec: 2, lab: "₹ Crores", sh: "Cr" },
  thousands: { div: 1e3, dec: 1, lab: "₹ thousands", sh: "K" }, plain: { div: 1, dec: 0, lab: "₹", sh: "" } };
const DEF_CFG = { period: null, fy_start_month: 4, abs_threshold_lacs: 1, pct_threshold: 10, comparison: "Actual vs Budget", method: "Run-rate",
  n_lookback: 3, weights: { "Run-rate": 25, "Seasonal": 25, "LY-growth": 25, "Budget-remaining": 25 }, entities: [], cost_centres: [], groups: [],
  unit: "lacs", colourblind: false, show: "All" };
const ST = { state: null, tab: "summary", cfg: loadCfg(), tok: 0, tbl: {}, chat: [] };

function loadCfg() {
  let c = {};
  try { c = JSON.parse(localStorage.getItem("fva.cfg") || "{}"); } catch (e) { c = {}; }
  const out = { ...DEF_CFG, ...c, period: null, entities: [], cost_centres: [], groups: [] };
  return out;
}
function saveCfg() { try { localStorage.setItem("fva.cfg", JSON.stringify({ ...ST.cfg, period: null, entities: [], cost_centres: [], groups: [] })); } catch (e) { /* storage may be blocked */ } }

/* ---------- small helpers */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const css = (v) => getComputedStyle(document.body).getPropertyValue(v).trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ICON = {
  ok: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  off: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="8.5"/></svg>',
  warn: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#9a6700" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5L2.8 19.5h18.4z"/><path d="M12 10v4.5M12 17.2v.1"/></svg>',
  up: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V5M7.5 9.5L12 5l4.5 4.5M5 19h14"/></svg>',
};

async function api(url, body, raw) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(url, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = j.error || j.detail || msg; } catch (e) { /* not json */ }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return raw ? r : r.json();
}
function srv() {
  const c = ST.cfg;
  return { period: c.period, fy_start_month: c.fy_start_month, abs_threshold_lacs: c.abs_threshold_lacs, pct_threshold: c.pct_threshold,
    comparison: c.comparison, method: c.method, n_lookback: c.n_lookback, weights: c.weights, entities: c.entities, cost_centres: c.cost_centres,
    groups: c.groups, unit: c.unit };
}
const view = (name, p) => api("/api/view/" + name, { s: srv(), p: p || {} });
const post = (url, p) => api(url, { s: srv(), p: p || {} });
function toast(msg, ms = 2600) {
  const t = document.createElement("div"); t.className = "toast"; t.textContent = msg; document.body.appendChild(t);
  setTimeout(() => t.remove(), ms);
}
async function download(url, body, fallback) {
  try {
    const r = await api(url, body, true);
    const cd = r.headers.get("Content-Disposition") || ""; const m = /filename="?([^";]+)"?/.exec(cd);
    const blob = await r.blob(); const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = m ? m[1] : fallback; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  } catch (e) { toast("Download failed: " + e.message, 4000); }
}

/* ---------- number formats */
function U() { return UNITS[ST.cfg.unit] || UNITS.lacs; }
const sc = (v) => (v == null ? null : v / U().div);
function fmtAmt(v, o = {}) {
  if (v == null || Number.isNaN(v)) return "n/m";
  const u = U(); const x = v / u.div; const dec = o.dec ?? u.dec;
  const body = Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  const zero = Number(Math.abs(x).toFixed(dec)) === 0;
  const txt = (o.cur ? "₹" : "") + body + (o.unit && u.sh ? " " + u.sh : "");   // cur: rupee sign, unit: L / Cr / K suffix
  if (x < 0 && !zero) return "−" + txt;
  if (o.sign && x > 0 && !zero) return "+" + txt;
  return txt;
}
const fmtK = (v, o = {}) => fmtAmt(v, { ...o, cur: 1, unit: 1 });   // headline figures: ₹741.7 L
function fmtPct(v, o = {}) {
  if (v == null || Number.isNaN(v)) return "n/m";
  const d = o.dec ?? 1; const x = v * 100;
  const body = Math.abs(x).toFixed(d);
  if (x < 0 && Number(body) !== 0) return "−" + body + "%";
  if (o.sign !== false && x > 0 && Number(body) !== 0) return "+" + body + "%";
  return body + "%";
}
const fmtInt = (v) => (v == null ? "—" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 }));
const dirCls = (d) => (d === "Adverse" ? "adv" : d === "Favourable" ? "fav" : "ont");
const NO = (s) => String(s ?? "");
function shortLabel(s, n = 12) { s = NO(s); return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s; }
function periodTitle() { const p = (ST.state.periods || []).find((x) => x.value === ST.cfg.period); return p ? p.label : ""; }

/* ---------- tables */
let _tid = 0;
function tableHTML(cols, rows, o = {}) {
  const id = o.id || "t" + ++_tid;
  ST.tbl[id] = { cols, rows, o, sort: null };
  return `<div class="tbl" id="tbl_${id}">${tableInner(id)}</div>` + (o.noExport ? "" : `<div class="tact"><button class="btn small" data-export="${id}">Download Excel</button></div>`);
}
function cell(c, r) {
  if (c.f) return c.f(r);
  const v = r[c.k];
  switch (c.t) {
    case "amt": return fmtAmt(v, { sign: c.sign });
    case "pct": return fmtPct(v, { sign: c.sign !== false });
    case "int": return fmtInt(v);
    case "dir": return `<span class="${dirCls(v)}">${esc(v ?? "")}</span>`;
    case "mono": return `<span class="mono">${esc(v ?? "")}</span>`;
    default: return esc(v ?? "");
  }
}
function tableInner(id) {
  const T = ST.tbl[id]; let rows = T.rows.slice();
  if (T.sort) {
    const { k, dir } = T.sort; const col = T.cols.find((c) => c.k === k);
    rows.sort((a, b) => {
      const x = a[k], y = b[k];
      if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
      const r = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
      return r * dir;
    });
  }
  T.view = rows;
  const head = T.cols.map((c) => {
    const num = ["amt", "pct", "int"].includes(c.t) || c.num;
    const arrow = T.sort && T.sort.k === c.k ? (T.sort.dir > 0 ? " ▲" : " ▼") : "";
    return `<th class="${num ? "num " : ""}${c.k && !c.nosort ? "sort" : ""}" ${c.k && !c.nosort ? `data-sort="${id}|${c.k}"` : ""}>${esc(c.l)}${c.t === "amt" && !/₹/.test(c.l) ? ` <span class="unitl">(₹ ${U().sh || ""})</span>`.replace("(₹ )", "(₹)") : ""}${arrow}</th>`;
  }).join("");
  const body = rows.map((r, i) => {
    const sel = T.o.selected && T.o.selected(r) ? " sel" : "";
    const tds = T.cols.map((c) => {
      const num = ["amt", "pct", "int"].includes(c.t) || c.num;
      let cls = (num ? "num " : "") + (c.cls || "");
      if (c.dirk && r[c.dirk]) cls += " " + dirCls(r[c.dirk]);
      if (c.wrap) cls += " wrap";
      return `<td class="${cls}">${cell(c, r)}</td>`;
    }).join("");
    return `<tr class="${T.o.onRow ? "click" : ""}${sel}" data-row="${id}|${i}">${tds}</tr>`;
  }).join("");
  const foot = T.o.foot ? `<tfoot>${T.o.foot}</tfoot>` : "";
  if (!rows.length) return `<div class="empty">${esc(T.o.empty || "No rows for the current selection.")}</div>`;
  return `<div class="tw" style="${T.o.maxH ? `max-height:${T.o.maxH}px` : ""}"><table class="t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody>${foot}</table></div>`;
}
document.addEventListener("click", (e) => {
  const s = e.target.closest("[data-sort]");
  if (s) {
    const [id, k] = s.dataset.sort.split("|"); const T = ST.tbl[id];
    T.sort = T.sort && T.sort.k === k ? { k, dir: -T.sort.dir } : { k, dir: 1 };
    $("#tbl_" + id).innerHTML = tableInner(id); return;
  }
  const x = e.target.closest("[data-export]");
  if (x) {
    const T = ST.tbl[x.dataset.export]; const cols = T.cols.filter((c) => c.k);
    const rows = (T.view || T.rows).map((r) => Object.fromEntries(cols.map((c) => [c.l, r[c.k]])));
    download("/api/export/table", { name: T.o.name || "Data", rows }, (T.o.name || "Data") + ".xlsx"); return;
  }
  const r = e.target.closest("tr[data-row]");
  if (r && !e.target.closest("input,select,button,a")) {
    const [id, i] = r.dataset.row.split("|"); const T = ST.tbl[id];
    if (T && T.o.onRow) T.o.onRow(T.view[+i], +i);
  }
});

/* ---------- charts (Plotly, styled to match the board-pack look) */
const PF = { family: '"Inter","Segoe UI",system-ui,sans-serif', size: 13, color: "#4b5563" };
function plot(el, data, layout = {}, extra = {}) {
  if (typeof el === "string") el = document.getElementById(el);
  if (!el) return;
  const L = { font: PF, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", margin: { l: 56, r: 24, t: 24, b: 44 }, showlegend: false,
    hoverlabel: { font: PF, bgcolor: "#fff", bordercolor: "#d3d7dd" }, xaxis: { showgrid: false, zeroline: false, linecolor: "#cfd4db", ticks: "" },
    yaxis: { gridcolor: "#e8eaee", zeroline: false, linecolor: "rgba(0,0,0,0)", ticks: "" }, ...layout };
  L.xaxis = { ...{ showgrid: false, zeroline: false, linecolor: "#cfd4db", ticks: "" }, ...(layout.xaxis || {}) };
  L.yaxis = { ...{ gridcolor: "#e8eaee", zeroline: false, linecolor: "rgba(0,0,0,0)", ticks: "" }, ...(layout.yaxis || {}) };
  Plotly.react(el, data, L, { displayModeBar: false, responsive: true, ...extra });
}
const COL = () => ({ blue: css("--blue") || "#2379df", adv: css("--adv"), fav: css("--fav"), ont: "#9aa3af", grey: "#9aa3af", ly: "#c3c9d2" });
const dirCol = (d) => { const c = COL(); return d === "Adverse" ? c.adv : d === "Favourable" ? c.fav : c.ont; };
const axisFmt = () => (U().dec >= 2 ? ",.2f" : ",.0f");
function pad(lo, hi) { const span = hi - lo; return Math.max(span * 0.35, Math.abs(hi) * 0.01, 1e-6); }

function bridgeChart(el, br, mode) {
  const c = COL(); const net = br.net;
  let labels, levels, bars = [];
  if (mode === "lba") {
    const d1 = br.budget - br.ly, d2 = br.actual - br.budget;
    const up1 = net ? (d1 >= 0 ? c.fav : c.adv) : (d1 >= 0 ? c.adv : c.fav);
    const up2 = net ? (d2 >= 0 ? c.fav : c.adv) : (d2 >= 0 ? c.adv : c.fav);
    labels = ["LY actual", "Budget vs LY", "Budget", "Actual vs budget", "Actual"];
    bars = [{ t: br.ly, tot: 1 }, { s: br.ly, d: d1, col: up1 }, { t: br.budget, tot: 1 }, { s: br.budget, d: d2, col: up2 }, { t: br.actual, tot: 1 }];
  } else {
    labels = [br.startLabel || "Budget", ...br.steps.map((s) => s.label), br.endLabel || "Actual"];
    bars = [{ t: br.budget, tot: 1 }]; let run = br.budget;
    br.steps.forEach((s) => { bars.push({ s: run, d: s.value, col: dirCol(s.direction) }); run += s.value; });
    bars.push({ t: br.actual, tot: 1 });
  }
  levels = bars.flatMap((b) => (b.tot ? [b.t] : [b.s, b.s + b.d])).map(sc);
  const lo = Math.min(...levels), hi = Math.max(...levels), p = pad(lo, hi);
  const base = bars.map((b) => sc(b.tot ? 0 : b.s)); const y = bars.map((b) => sc(b.tot ? b.t : b.d));
  const text = bars.map((b) => (b.tot ? fmtAmt(b.t, { cur: 1 }) : fmtAmt(b.d, { sign: true, cur: 1 })));
  const color = bars.map((b) => (b.tot ? c.blue : b.col));
  const shapes = [];
  for (let i = 0; i < bars.length - 1; i++) {
    const end = bars[i].tot ? bars[i].t : bars[i].s + bars[i].d;
    shapes.push({ type: "line", xref: "x", yref: "y", x0: i + 0.42, x1: i + 0.58 + 0.0, y0: sc(end), y1: sc(end), line: { color: "#b8bec7", width: 1, dash: "dot" } });
  }
  plot(el, [{ type: "bar", x: labels, y, base, marker: { color }, text, textposition: "outside", cliponaxis: false, textfont: { size: 14, color: "#1b1f24" },
    hovertemplate: "%{x}<br>%{text}<extra></extra>", width: 0.64 }],
    { height: 440, margin: { l: 64, r: 24, t: 30, b: 44 }, yaxis: { range: [lo - p * 0.8, hi + p * 1.1], tickformat: axisFmt(), title: { text: U().lab, font: { size: 12, color: "#7b8490" } } }, shapes, bargap: 0.28 });
}

function divergingChart(el, rows, o = {}) {
  const c = COL(); const key = o.key || "cost_centre";
  const vals = rows.map((r) => sc(r.adverse)); const ext = Math.max(...vals.map(Math.abs), 0.0001);
  plot(el, [{ type: "bar", orientation: "h", y: rows.map((r) => r.label || r[key]), x: vals, marker: { color: rows.map((r) => (r.adverse > 0 ? c.adv : c.fav)) },
    text: vals.map((v) => fmtAmt(Math.abs(v) * U().div, { cur: 1 })), textposition: "outside", cliponaxis: false, textfont: { size: 13, color: "#1b1f24" },
    customdata: rows.map((r) => r.direction), hovertemplate: "%{y}: %{x:,.1f} (%{customdata})<extra></extra>", width: 0.55 }],
    { height: o.height || Math.max(220, 46 * rows.length + 40), margin: { l: o.left || 120, r: 60, t: 10, b: 20 },
      xaxis: { range: [-ext * 1.7, ext * 1.45], showgrid: false, zeroline: true, zerolinecolor: "#9aa3af", zerolinewidth: 1.3, showticklabels: false },
      yaxis: { autorange: "reversed", gridcolor: "rgba(0,0,0,0)", automargin: true, tickfont: { size: 13 } } });
}

function paretoChart(el, rows) {
  const c = COL(); const xs = rows.map((_, i) => i);
  const ticks = rows.map((r) => shortLabel(r.gl_name, 13) + "<br>" + shortLabel(r.cost_centre, 13));
  plot(el, [{ type: "bar", x: xs, y: rows.map((r) => sc(r.adverse_amt)), marker: { color: c.adv }, width: 0.64,
    text: rows.map((r) => fmtAmt(r.adverse_amt, { cur: 1 })), textposition: "outside", cliponaxis: false, textfont: { size: 13, color: "#1b1f24" },
    customdata: rows.map((r) => r.gl_name + " (" + r.cost_centre + ")"), hovertemplate: "%{customdata}: %{y:,.1f}<extra></extra>" },
    { type: "scatter", mode: "lines+markers+text", x: xs, y: rows.map((r) => r.cum_share), yaxis: "y2",
      line: { color: c.blue, width: 2.4 }, marker: { size: 8, color: "#fff", line: { color: c.blue, width: 2.4 } },
      text: rows.map((r, i) => (i === rows.length - 1 ? fmtPct(r.cum_share, { dec: 0, sign: false }) : "")), textposition: "top center", textfont: { color: c.blue, size: 13 },
      hovertemplate: "Cumulative %{y:.0%}<extra></extra>" }],
    { height: 330, margin: { l: 48, r: 20, t: 20, b: 56 }, xaxis: { tickmode: "array", tickvals: xs, ticktext: ticks, tickfont: { size: 12 } }, yaxis: { rangemode: "tozero", tickformat: axisFmt() }, yaxis2: { overlaying: "y", range: [0, 1.15], showgrid: false, showticklabels: false, zeroline: false } });
}

function lineChart(el, rows, series, o = {}) {
  const c = COL(); const x = rows.map((r) => r.label);
  const tr = series.map((s) => ({ type: "scatter", mode: "lines+markers", name: s.name, x, y: rows.map((r) => (r[s.k] == null ? null : sc(r[s.k]))),
    line: { color: s.col || c.blue, width: s.w || 2.6, dash: s.dash || "solid" }, marker: { size: 6, color: s.col || c.blue }, connectgaps: false, fill: s.fill,
    hovertemplate: s.name + ": %{y:,.1f}<extra></extra>" }));
  plot(el, tr, { height: o.height || 320, showlegend: true, legend: { orientation: "h", y: 1.12, x: 0 }, margin: { l: 56, r: 20, t: 30, b: 40 }, yaxis: { tickformat: axisFmt() }, hovermode: "x unified" });
}

function simpleBars(el, labels, values, o = {}) {
  const c = COL(); const colors = o.colors || values.map(() => c.blue);
  plot(el, [{ type: "bar", x: labels, y: values, marker: { color: colors }, width: 0.56, text: values.map(o.fmt || ((v) => v)), textposition: "outside", cliponaxis: false, textfont: { size: 13, color: "#1b1f24" } }],
    { height: o.height || 280, margin: { l: 52, r: 20, t: 24, b: 44 }, yaxis: { tickformat: o.tickfmt || axisFmt(), rangemode: o.zero === false ? "normal" : "tozero" } });
}

function purgePlots(root = document) { $$(".js-plotly-plot", root).forEach((n) => { try { Plotly.purge(n); } catch (e) { /* ignore */ } }); }

/* ---------- app shell */
function boot() {
  document.body.classList.toggle("cb", !!ST.cfg.colourblind);
  if (B.accent) document.documentElement.style.setProperty("--blue", B.accent);
  document.title = B.title || "FinLens";
  refreshState().then(renderRoot).catch((e) => { $("#app").innerHTML = `<div class="welcome"><div class="banner err">Could not reach the app server: ${esc(e.message)}</div></div>`; });
}
async function refreshState() {
  ST.state = await api("/api/state");
  const s = ST.state;
  if (s.ready) {
    const vals = s.periods.map((p) => p.value);
    if (!ST.cfg.period || !vals.includes(ST.cfg.period)) ST.cfg.period = vals[vals.length - 1];
    ST.cfg.cost_centres = ST.cfg.cost_centres.filter((x) => s.cost_centres.includes(x));
    ST.cfg.entities = ST.cfg.entities.filter((x) => s.entities.includes(x));
  }
}
function renderRoot() {
  purgePlots();
  if (!ST.state.ready || ST.forceData) { renderWelcome(); return; }
  const s = ST.state;
  const company = B.company || (s.entities && s.entities.length ? s.entities.join(", ") : "");
  const fy = fyLabel();
  $("#app").innerHTML = `
  <header class="topbar">
    <div class="brand"><div class="logo">${brandLogo()}</div>
      <div style="min-width:0"><h1>${esc(B.title || "FinLens")}</h1></div>
      <div class="sub">${esc([company, fy, B.tagline].filter(Boolean).join(" · "))}</div></div>
    <div class="spacer"></div>
    <div class="toolbar" style="margin:0;gap:10px"><span class="lab">Period</span>
      <select class="select" style="width:auto;min-width:130px" data-cfg="period">${s.periods.map((p) => `<option value="${p.value}" ${p.value === ST.cfg.period ? "selected" : ""}>${p.label}</option>`).join("")}</select>
      <button class="btn" id="btnXls">Download Excel</button>
      <button class="btn primary" id="btnPpt" title="Board-ready PowerPoint (19 slides)">Board pack (PPT)</button>
      <button class="btn ghost" id="btnData">Manage data</button></div>
  </header>
  <div class="layout" id="layout">
    <nav class="tabs" id="rail" aria-label="Sections"><span class="railmark" id="railmark"></span>${TABS.map(([k, l]) => `<button class="tab ${k === ST.tab ? "on" : ""}" data-tab="${k}">${tabIcon(k)}<span>${l}</span></button>`).join("")}</nav>
    <div class="content"><div class="side fbar" id="side"></div><main class="main" id="main"></main></div>
  </div>
  <div class="fabwrap" id="fabwrap"><span class="fabtip">Ask the AI analyst</span><button class="fab" id="fab" aria-label="Ask the AI analyst">${aiAvatar()}</button></div>`;
  renderSide(); loadTab();
}
function fyLabel() {
  const p = (ST.state.periods || []).find((x) => x.value === ST.cfg.period); if (!p) return "";
  const [y, m] = p.value.split("-").map(Number); const fm = ST.cfg.fy_start_month;
  const start = m >= fm ? y : y - 1; const end = fm === 1 ? start : start + 1;
  return "FY " + start + "-" + String(end).slice(2);
}
function renderSide() {
  const s = ST.state, c = ST.cfg; const side = $("#side"), layout = $("#layout");
  side.classList.toggle("nofv", ST.tab === "forecast" || ST.tab === "fy1");   // comparison and materiality only apply to variance pages
  const files = s.files.map((f) => `<div class="f"><span class="${f.loaded && !f.error ? "ico-ok" : "ico-off"}">${f.loaded && !f.error ? ICON.ok : ICON.off}</span>
    <span class="n" title="${esc(f.name || "")}">${f.loaded ? esc(f.name) : esc(f.label.replace(/ \(.*/, ""))}${!f.loaded && !f.required ? " <span class='mute'>(optional)</span>" : ""}</span></div>`).join("");
  const okN = s.files.filter((f) => f.loaded && !f.error).length;
  const names = s.files.map((f) => (f.loaded ? f.name : f.label.replace(/ \(.*/, "") + " (missing)")).join("\n");
  const mths = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  side.innerHTML = `
    <div class="ffiles" title="${esc(names)}"><span class="ico-ok">${ICON.ok}</span><div><b>${okN} of ${s.files.length} files</b><a href="#" id="lnkData">Manage data</a></div></div>
    <div class="field"><label>Cost centre</label>${msel("cost_centres", s.cost_centres, c.cost_centres, "All")}</div>
    ${s.entities.length > 1 ? `<div class="field"><label>Entity</label>${msel("entities", s.entities, c.entities, "All")}</div>` : ""}
    <div class="field"><label>Account group</label>${msel("groups", s.groups, c.groups, "All")}</div>
    <div class="field only-var"><label>Comparison</label><select class="select" data-cfg="comparison">${["Actual vs Budget", "Actual vs LY", "Budget vs LY", "All three"].map((x) => `<option ${x === c.comparison ? "selected" : ""}>${x}</option>`).join("")}</select></div>
    <div class="field narrow only-var"><label>Material ₹ L</label><input class="input" type="number" min="0" step="0.5" data-cfg="abs_threshold_lacs" data-num="1" value="${c.abs_threshold_lacs}"></div>
    <div class="field narrow only-var"><label>Material %</label><input class="input" type="number" min="0" step="1" data-cfg="pct_threshold" data-num="1" value="${c.pct_threshold}"></div>
    <div class="field"><label>Numbers shown in</label><select class="select" data-cfg="unit">${Object.entries(UNITS).map(([k, u]) => `<option value="${k}" ${k === c.unit ? "selected" : ""}>${u.lab}</option>`).join("")}</select></div>
    <div class="field narrow"><label>FY starts in</label><select class="select" data-cfg="fy_start_month" data-num="1">${mths.map((m, i) => `<option value="${i + 1}" ${i + 1 === c.fy_start_month ? "selected" : ""}>${m}</option>`).join("")}</select></div>
    <div class="frow"><label class="cbt"><input type="checkbox" id="cbToggle" ${c.colourblind ? "checked" : ""}> <span>Colourblind-safe colours</span></label>
    <div class="fnote">Figures in ${U().lab}. Revenue above budget is favourable; costs above budget are adverse.</div></div>`;
}
function msel(key, all, sel, allLabel) {
  const lab = sel.length ? (sel.length <= 2 ? sel.join(", ") : sel.length + " selected") : `${allLabel} (${all.length})`;
  return `<div class="msel" data-msel="${key}"><button type="button" class="msel-btn">${esc(lab)}</button>
    <div class="msel-pop hide">${all.map((x) => `<label><input type="checkbox" value="${esc(x)}" ${sel.includes(x) ? "checked" : ""}> <span>${esc(x)}</span></label>`).join("")}
    <label style="border-top:1px solid #eee;margin-top:4px"><a href="#" data-clear="${key}">Clear selection</a></label></div></div>`;
}

let _deb = null;
function reloadSoon() { clearTimeout(_deb); _deb = setTimeout(() => { renderSide(); loadTab(); }, 350); }
document.addEventListener("change", (e) => {
  const el = e.target.closest("[data-cfg]");
  if (el) {
    const k = el.dataset.cfg; let v = el.value; if (el.dataset.num) v = parseFloat(v) || 0;
    ST.cfg[k] = v; saveCfg();
    if (k === "unit") { renderSide(); loadTab(); return; }
    if (k === "period" || k === "fy_start_month") { if (k === "fy_start_month") renderRoot(); else loadTab(); return; }
    reloadSoon(); return;
  }
  if (e.target.id === "cbToggle") { ST.cfg.colourblind = e.target.checked; document.body.classList.toggle("cb", ST.cfg.colourblind); saveCfg(); loadTab(); return; }
  const ms = e.target.closest("[data-msel]");
  if (ms) {
    const key = ms.dataset.msel; ST.cfg[key] = $$("input:checked", ms).map((i) => i.value);
    $(".msel-btn", ms).textContent = ST.cfg[key].length ? (ST.cfg[key].length <= 2 ? ST.cfg[key].join(", ") : ST.cfg[key].length + " selected") : "All (" + ($$("input", ms).length) + ")";
    loadTab();
  }
});
document.addEventListener("input", (e) => {
  const el = e.target.closest("[data-cfg][type=number]");
  if (el) { ST.cfg[el.dataset.cfg] = parseFloat(el.value) || 0; saveCfg(); reloadSoon(); }
});
document.addEventListener("click", (e) => {
  const mb = e.target.closest(".msel-btn");
  if (mb) { const pop = mb.nextElementSibling; const open = pop.classList.contains("hide"); $$(".msel-pop").forEach((p) => p.classList.add("hide")); if (open) pop.classList.remove("hide"); return; }
  if (!e.target.closest(".msel")) $$(".msel-pop").forEach((p) => p.classList.add("hide"));
  const cl = e.target.closest("[data-clear]");
  if (cl) { e.preventDefault(); ST.cfg[cl.dataset.clear] = []; renderSide(); loadTab(); return; }
  const tb = e.target.closest("[data-tab]");
  if (tb) { switchTab(tb.dataset.tab); return; }
  if (e.target.id === "btnPpt") { const b = e.target; b.disabled = true; const t = b.textContent; b.textContent = "Preparing slides…";
    download("/api/export/boardpack", { s: srv(), unit: ST.cfg.unit, brand: { title: (window.BRAND || {}).title, company: (window.BRAND || {}).company, accent: (window.BRAND || {}).accent } }, "Board_pack.pptx").finally(() => { b.disabled = false; b.textContent = t; }); return; }
  if (e.target.id === "btnXls") { download("/api/export/workbook", { s: srv() }, "variance.xlsx"); return; }
  if (e.target.id === "btnData" || e.target.id === "lnkData") { e.preventDefault(); openDataModal(); return; }
  if (e.target.closest("#fab")) { openDrawer(); return; }
});
function switchTab(k) {
  ST.tab = k; $$(".tab").forEach((t) => t.classList.toggle("on", t.dataset.tab === k)); renderSide(); loadTab(); window.scrollTo(0, 0);
}
async function loadTab() {
  const main = $("#main"); if (!main) return;
  const tok = ++ST.tok; purgePlots(main); main.onchange = null; main.onclick = null;
  main.innerHTML = `<div class="grid g3"><div class="sk"></div><div class="sk"></div><div class="sk"></div></div><div class="sk" style="height:300px"></div>`;
  try {
    const fn = { summary: tabSummary, cc: tabCC, gl: tabGL, trend: tabTrend, forecast: tabForecast, fy1: tabFY1, ask: tabAsk, dq: tabDQ, audit: tabAudit }[ST.tab];
    await fn(main, tok);
  } catch (e) {
    if (tok === ST.tok) main.innerHTML = `<div class="banner err"><b>Could not build this view.</b> ${esc(e.message)}</div>`;
  }
}
const stale = (tok) => tok !== ST.tok;
