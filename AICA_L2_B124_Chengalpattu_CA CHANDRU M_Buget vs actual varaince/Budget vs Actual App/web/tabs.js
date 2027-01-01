"use strict";
/* Executive Summary, By Cost Centre, By GL, Trend & YoY, Data Quality. */
const A = (k, l, o = {}) => ({ k, l, t: "amt", ...o });
const P = (k, l, o = {}) => ({ k, l, t: "pct", ...o });
function cmpCols(mode) {
  if (mode === "Actual vs LY") return { dir: "yoy_direction", impact: "yoy_fav_impact", cols: [A("ly_actual", "LY actual"), A("actual_lfl", "Actual (like-for-like)"),
    A("yoy_abs", "YoY ₹", { sign: true, dirk: "yoy_direction" }), P("yoy_pct", "YoY %", { dirk: "yoy_direction" }), { k: "yoy_direction", l: "Direction", t: "dir" }] };
  if (mode === "Budget vs LY") return { dir: "bud_vs_ly_direction", impact: "bud_vs_ly_fav_impact", cols: [A("ly_actual", "LY actual"), A("budget", "Budget"),
    A("bud_vs_ly_abs", "Budget vs LY ₹", { sign: true, dirk: "bud_vs_ly_direction" }), P("bud_vs_ly_pct", "Budget vs LY %", { dirk: "bud_vs_ly_direction" }), { k: "bud_vs_ly_direction", l: "Direction", t: "dir" }] };
  if (mode === "All three") return { dir: "direction", impact: "fav_impact", cols: [A("budget", "Budget"), A("actual", "Actual"), A("ly_actual", "LY actual"),
    A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }), P("variance_pct", "Var %", { dirk: "direction" }), A("yoy_abs", "YoY ₹", { sign: true, dirk: "yoy_direction" }), P("yoy_pct", "YoY %", { dirk: "yoy_direction" }), { k: "direction", l: "Direction", t: "dir" }] };
  return { dir: "direction", impact: "fav_impact", cols: [A("budget", "Budget"), A("actual", "Actual"), A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }),
    P("variance_pct", "Var %", { dirk: "direction" }), { k: "direction", l: "Direction", t: "dir" }] };
}
function dirFilter(rows, key) { const s = ST.cfg.show; return s === "Adverse" ? rows.filter((r) => r[key] === "Adverse") : s === "Favourable" ? rows.filter((r) => r[key] === "Favourable") : rows; }
const kpi = (label, value, sub, o = {}) => `<div class="kpi ${o.border || ""}"><div class="k">${label}</div><div class="v ${o.vcls || ""}">${value}</div><div class="s ${o.scls || ""}">${sub || "&nbsp;"}</div></div>`;
const seg = (id, opts, cur) => `<div class="seg" id="${id}">${opts.map(([v, l]) => `<button data-v="${esc(v)}" class="${v === cur ? "on" : ""}">${esc(l)}</button>`).join("")}</div>`;
function bindSeg(id, fn) { const s = document.getElementById(id); if (s) s.addEventListener("click", (e) => { const b = e.target.closest("button[data-v]"); if (b) fn(b.dataset.v); }); }
const showSeg = () => seg("segShow", [["All", "All"], ["Adverse", "Adverse only"], ["Favourable", "Favourable only"]], ST.cfg.show);
const flagCls = (f) => (/mths/.test(f) ? "adv" : f === "No budget" ? "warn" : "mute");
const banner = (t, c = "") => `<div class="banner ${c}">${t}</div>`;

/* ================================================================= Executive Summary */
async function tabSummary(main, tok) {
  ST.sumView = ST.sumView || "YTD";
  const [d, fcv] = await Promise.all([view("summary", { view: ST.sumView }), view("forecast").catch(() => null)]); if (stale(tok)) return;
  if (d.empty) { main.innerHTML = banner("No data for the selected period and filters."); return; }
  const k = d.kpi, v = k.view, net = k.basis === "net result";
  const varCls = dirCls(k.direction);
  const fy = k.fye;
  let cmp = ST.cfg.comparison, cmpNote = "";
  if (!k.has_ly && cmp !== "Actual vs Budget") { cmp = "Actual vs Budget"; cmpNote = "Comparisons with last year need a last-year file, so this page shows Actual vs Budget."; }
  const ALY = cmp === "Actual vs LY", BLY = cmp === "Budget vs LY", ALL = cmp === "All three", AB = !ALY && !BLY && !ALL;
  const bor = (dd) => (dd === "Adverse" ? "adv-b" : dd === "Favourable" ? "fav-b" : "");
  const vk = (label, a, p, dd) => kpi(label, fmtK(a, { sign: true }), `${esc(dd)} · ${fmtPct(p)}`, { border: bor(dd), vcls: dirCls(dd), scls: dirCls(dd) });
  const sub = net ? "Net result (Revenue less costs)" : "";
  const cBud = kpi("Budget " + v, fmtK(k.budget), sub), cAct = kpi("Actual " + v, fmtK(k.actual), sub);
  const cLy = kpi("Last year " + v, fmtK(k.ly), "Same months last year" + (net ? " · net result" : ""));
  const cLfl = kpi("Actual " + v, fmtK(k.actual_lfl), "Months with last-year data" + (net ? " · net result" : ""));
  const cMat = kpi("Material adverse lines", fmtInt(k.material), `of ${fmtInt(k.lines)} GL lines · vs budget`);
  const cFy = fy ? kpi("Projected FY variance", fmtK(fy.abs, { sign: true }), `${esc(k.method)} method · estimate`, { border: bor(fy.direction), vcls: dirCls(fy.direction) })
    : kpi("Projected FY variance", "n/a", esc(k.forecast_msg || "Forecast unavailable"));
  const cYoy = k.has_ly ? kpi("YoY cost growth", fmtPct(k.yoy_cost), `Revenue ${fmtPct(k.yoy_rev)}`) : kpi("YoY cost growth", "n/a", "Add a last-year file");
  const cards = AB ? [cBud, cAct, vk("Net variance", k.variance_abs, k.variance_pct, k.direction), cMat, cFy, cYoy]
    : ALY ? [cLy, cLfl, vk("Variance vs last year", k.yoy_abs, k.yoy_pct, k.yoy_direction), cMat, cFy, cYoy]
    : BLY ? [cLy, cBud, vk("Budget vs last year", k.bl_abs, k.bl_pct, k.bl_direction), cMat, cFy, cYoy]
    : [cBud, cAct, cLy, vk("Variance vs budget", k.variance_abs, k.variance_pct, k.direction), vk("Variance vs last year", k.yoy_abs, k.yoy_pct, k.yoy_direction), cFy];
  let br = d.bridge; const brLy = (a, sk, dk) => ({ net: br.net, budget: br.ly, actual: a, startLabel: "LY actual", steps: br.steps.map((x) => ({ label: x.label, value: x[sk], direction: x[dk] })) });
  if (ALY) br = { ...brLy(br.lfl, "yoy", "yoy_dir"), endLabel: "Actual" };
  if (BLY) br = { ...brLy(br.budget, "bl", "bl_dir"), endLabel: "Budget" };
  const brTitle = ALY ? "Last year to Actual bridge" : BLY ? "Last year to Budget bridge" : "Budget to Actual bridge";
  const bnote = AB ? "" : " · vs budget";
  const ccRows = d.cc.map((r) => (ALY ? { ...r, adverse: -(r.yoy_fav_impact ?? 0), direction: r.yoy_direction } : BLY ? { ...r, adverse: -(r.bud_vs_ly_fav_impact ?? 0), direction: r.bud_vs_ly_direction } : { ...r }));
  main.innerHTML = `
  <div class="toolbar">${seg("segView", [["YTD", "Year to date"], ["MTD", "Month"]], v)}<span class="lab">${v === "YTD" ? "Fiscal year to " : ""}${esc(d.period_label)} · ${esc(cmp)}${net ? " · totals are Revenue less costs because the selection mixes account groups" : ""}</span></div>
  ${cmpNote ? banner(esc(cmpNote), "info") : ""}
  ${(d.notes || []).map((n) => banner(esc(n), "info")).join("")}
  <div class="grid g3">${cards.join("")}</div>
  <div class="grid g21">
    <div class="card"><div class="hd"><div class="grow"><h3 id="brTitle">${brTitle} — ${v}</h3><div class="sub">By account group, ${U().lab} · axis zoomed to the bars, not from zero${net ? " · net result" : ""}</div></div>
      ${(AB || ALL) && d.bridge.ly != null ? seg("segBr", [["ba", "Budget → Actual"], ["lba", "LY → Budget → Actual"]], "ba") : ""}</div><div id="plBridge" class="plot" style="height:440px"></div></div>
    <div class="card"><div class="hd"><h3>Commentary</h3><span class="pill">Computed</span><span class="sub" style="flex-basis:100%;margin:-6px 0 0">Latest month: ${esc(d.period_label)}</span></div>
      <ul class="com">${d.commentary.length ? d.commentary.map((c) => `<li>${c.lead ? `<b>${esc(c.lead)}</b>${esc(c.text.slice(c.lead.length))}` : esc(c.text)}</li>`).join("") : "<li>No adverse or favourable lines this month.</li>"}</ul>
      <p class="note" style="margin-top:16px">Template-driven from the data only. Causes are never asserted.</p></div>
  </div>
  <div class="grid g2">
    <div class="card"><div class="hd"><div class="grow"><h3>Variance by cost centre — ${v}</h3><div class="sub">Adverse right, favourable left · ${esc(cmp)}</div></div></div>
      <div class="note" style="display:flex;gap:16px;margin:-6px 0 4px"><span><span class="adv">■</span> Adverse</span><span><span class="fav">■</span> Favourable</span></div><div id="plCC" class="plot"></div></div>
    <div class="card"><div class="hd"><div class="grow"><h3>Top adverse GL lines — Pareto</h3><div class="sub">Bars ${U().lab} · line cumulative share of adverse variance${bnote}</div></div></div>
      ${d.pareto.length ? `<div id="plPareto" class="plot h340"></div>` : `<div class="empty">No adverse variances in this view.</div>`}</div>
  </div>
  <div class="grid g2">
    <div class="card"><div class="hd"><div class="grow"><h3>Monthly trend</h3><div class="sub">Budget, actual${k.has_ly ? " and last year" : ""} (top) · monthly variance to budget (bottom) · fiscal year to date${net ? " · net result" : ""}</div></div></div><div id="plTrend" class="plot" style="height:380px"></div></div>
    <div class="card"><div class="hd"><div class="grow"><h3>Mix by account group</h3><div class="sub">Year to date, ${U().lab}, absolute amounts</div></div></div><div id="plMix" class="plot" style="height:380px"></div></div>
  </div>
  <div class="card" style="margin-bottom:18px"><div class="hd"><div class="grow"><h3>Heat map: when each cost centre slipped</h3><div class="sub">Favourable / (adverse) impact on profit by month, ${U().lab} · red is adverse, green is favourable, deeper means larger · click a cost centre to open it</div></div></div>${heatHTML(d.heat)}</div>
  <div class="grid g2">
    <div class="card"><div class="hd"><div class="grow"><h3>Full-year outlook</h3><div class="sub">${fcv && fcv.available ? `${esc(fcv.method)} method · ${fcv.n_actual} months of actuals · ${net ? "net result" : "total"} by month` : "Needs at least two months of actuals in the fiscal year"}</div></div></div>
      ${fcv && fcv.available ? `<div id="plOutlook" class="plot" style="height:340px"></div>` : `<div class="empty">${esc(k.forecast_msg || "Forecast unavailable.")}</div>`}</div>
    <div class="card"><div class="hd"><div class="grow"><h3>Watch-list: adverse three months or more</h3><div class="sub">${d.watch.length ? "Persistent lines rarely correct themselves · click a row to drill down" : "No line has been adverse for three consecutive months."}</div></div></div>
      <div id="watchTbl"></div></div>
  </div>
  <div class="card" style="margin-bottom:18px"><div class="hd"><div class="grow"><h3>Material adverse lines — ${esc(v === "MTD" ? d.period_label : "year to " + d.period_label)}</h3>
    <div class="sub">${d.material.length} line${d.material.length === 1 ? "" : "s"} breaching the threshold${bnote} · click a row to drill down</div></div></div>
    <div id="matTbl"></div></div>
  ${attentionHTML(d.insights)}
`;
  bindSeg("segView", (x) => { ST.sumView = x; loadTab(); });
  const drawBr = (m) => bridgeChart("plBridge", m === "lba" ? d.bridge : br, m);
  drawBr("ba"); bindSeg("segBr", (m) => { $$("#segBr button").forEach((b) => b.classList.toggle("on", b.dataset.v === m)); drawBr(m); });
  divergingChart("plCC", ccRows, { key: "cost_centre" });
  if (d.pareto.length) paretoChart("plPareto", d.pareto);
  trendChart("plTrend", d.trend, k.has_ly); mixChart("plMix", d.mix, k.has_ly);
  if (fcv && fcv.available && $("#plOutlook")) outlookChart("plOutlook", fcv.chart);
  $$("[data-goto]").forEach((el) => el.addEventListener("click", () => switchTab(el.dataset.goto)));
  $$("[data-heatcc]").forEach((el) => el.addEventListener("click", () => { ST.ccSel = el.dataset.heatcc; switchTab("cc"); }));
  if ($("#watchTbl")) $("#watchTbl").innerHTML = d.watch.length ? tableHTML([{ k: "gl_name", l: "Line" }, { k: "cost_centre", l: "Cost centre" }, { k: "run_months", l: "Months", f: (r) => r.run_months + " mths" }, A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }), { k: "material", l: "Material", f: (r) => (r.material ? '<span class="tag adv">Yes</span>' : "") }], d.watch, { id: "watch", name: "Watch-list", onRow: openLine }) : "";
  const cols = [{ k: "gl_name", l: "GL / cost head" }, { k: "cost_centre", l: "Cost centre" }, A("budget", "Budget"), A("actual", "Actual"), A("ly_actual", "LY"),
    A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }), P("variance_pct", "Var %", { dirk: "direction" }), { k: "flag", l: "Flag", f: (r) => `<span class="tag ${flagCls(r.flag)}">${esc(r.flag)}</span>` }];
  $("#matTbl").innerHTML = tableHTML(cols, d.material, { id: "mat", name: "Material adverse lines", onRow: openLine, empty: "No lines breach the thresholds." });
}
function stripHTML(s) {
  const it = [];
  if (s.phantom) it.push(`<div class="it">${ICON.warn}<span><b>${s.phantom} GL code${s.phantom > 1 ? "s" : ""}</b> in actuals but not in budget</span></div>`);
  if (s.no_season) it.push(`<div class="it">${ICON.warn}<span><b>${s.no_season} line${s.no_season > 1 ? "s" : ""}</b> with no LY seasonality basis</span></div>`);
  if (s.duplicates && s.duplicates.length) it.push(`<div class="it">${ICON.warn}<span><b>Duplicate keys</b> were combined by summing (see Data Quality)</span></div>`);
  else it.push(`<div class="it"><span class="fav">${ICON.ok}</span><span>No duplicate keys</span></div>`);
  it.push(`<div class="it"><span class="${s.rejected ? "warn" : "fav"}">${s.rejected ? ICON.warn : ICON.ok}</span><span>${fmtInt(s.accepted)} rows accepted${s.rejected ? `, <b>${fmtInt(s.rejected)} rejected</b>` : ""}</span></div>`);
  return it.join("");
}
async function openLine(r) {
  const mo = modal(`<div class="mh"><h3>${esc(r.gl_name)} (${esc(r.cost_centre)})</h3><button class="x" data-close>×</button></div><div class="spin">Loading…</div>`);
  try {
    const d = await api("/api/line", { s: srv(), p: { entity: r.entity, cost_centre: r.cost_centre, gl_code: r.gl_code } });
    const box = $(".modal", mo.el);
    box.innerHTML = `<div class="mh"><h3>${esc(d.title)}</h3><span class="tag">GL ${esc(d.gl_code)}</span><button class="x" data-close>×</button></div>
      <div id="plLine" class="plot h300"></div><div style="margin-top:12px">${tableHTML([{ k: "label", l: "Month" }, A("budget", "Budget"), A("actual", "Actual"), A("ly_actual", "LY"), A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }), P("variance_pct", "Var %", { dirk: "direction" })], d.rows, { name: d.title })}</div>`;
    $$("[data-close]", box).forEach((b) => b.addEventListener("click", mo.close));
    const c = COL(); lineChart("plLine", d.rows, [{ name: "Budget", k: "budget", col: c.grey, dash: "dash" }, { name: "Actual", k: "actual", col: c.blue }, { name: "Last year", k: "ly_actual", col: c.ly, w: 2 }]);
  } catch (e) { $(".modal", mo.el).innerHTML += banner(esc(e.message), "err"); }
}

/* ================================================================= By Cost Centre */
async function tabCC(main, tok) {
  ST.ccMode = ST.ccMode || "YTD";
  const [cc, gl] = await Promise.all([view("costcentre", { mode: ST.ccMode }), view("gl", { mode: ST.ccMode })]); if (stale(tok)) return;
  const draw = () => {
    const cm = cmpCols(ST.cfg.comparison); let rows = dirFilter(cc.rows, cm.dir);
    const sel = ST.ccSel && rows.find((r) => r.cost_centre === ST.ccSel) ? ST.ccSel : null;
    const cols = [{ k: "cost_centre", l: "Cost centre" }, { k: "basis", l: "Basis", cls: "mute" }, ...cm.cols, { k: "material", l: "Material", f: (r) => (r.material ? '<span class="tag adv">Yes</span>' : "") }];
    const chartRows = rows.map((r) => ({ ...r, adverse: -(r[cm.impact] ?? 0) })).sort((a, b) => b.adverse - a.adverse);
    purgePlots(main);
    main.innerHTML = `<div class="pagehead"><h2>By cost centre</h2><span class="sub">${esc(ST.cfg.comparison)} · ${esc(periodTitle())}</span></div>
      <div class="toolbar">${seg("segMode", [["YTD", "Year to date"], ["MTD", "Month"]], ST.ccMode)}${showSeg()}<span class="lab">Cost centres that carry both Revenue and costs are shown as net result (Revenue less costs).</span></div>
      <div class="grid g21"><div class="card"><div class="hd"><h3>Cost centres</h3></div><div id="ccTbl"></div></div>
        <div class="card"><div class="hd"><div class="grow"><h3>Variance by cost centre</h3><div class="sub">${esc(ST.cfg.comparison)} · adverse right, favourable left</div></div></div><div id="plCC2" class="plot"></div></div></div>
      <div class="card" id="ccDrill"></div>`;
    $("#ccTbl").innerHTML = tableHTML(cols, rows, { id: "cc", name: "By cost centre", selected: (r) => r.cost_centre === sel, empty: "No cost centres in this view.",
      onRow: (r) => { ST.ccSel = ST.ccSel === r.cost_centre ? null : r.cost_centre; draw(); } });
    if (chartRows.length) divergingChart("plCC2", chartRows, { key: "cost_centre" });
    const dr = $("#ccDrill");
    if (sel) {
      const lines = dirFilter(gl.rows.filter((r) => r.cost_centre === sel), cm.dir);
      dr.innerHTML = `<div class="hd"><div class="grow"><h3>GL lines in ${esc(sel)}</h3><div class="sub">Click a line to see its month-by-month trend</div></div></div>` +
        tableHTML([{ k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, { k: "account_group", l: "Group" }, ...cm.cols], lines, { id: "ccd", name: sel, onRow: openLine });
    } else dr.innerHTML = `<div class="note">Select a cost centre above to see its GL lines.</div>`;
    bindSeg("segMode", (x) => { ST.ccMode = x; loadTab(); });
    bindSeg("segShow", (x) => { ST.cfg.show = x; saveCfg(); draw(); });
  };
  draw();
}

/* ================================================================= By GL */
async function tabGL(main, tok) {
  ST.glMode = ST.glMode || "YTD";
  const gl = await view("gl", { mode: ST.glMode }); if (stale(tok)) return;
  const cm = cmpCols(ST.cfg.comparison);
  const draw = () => {
    const rows = dirFilter(gl.rows, cm.dir);
    const cols = [{ k: "cost_centre", l: "Cost centre" }, { k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, { k: "account_group", l: "Group" }, ...cm.cols,
      { k: "run_months", l: "Run", t: "int" }, { k: "persistent", l: "Persistent", f: (r) => (r.persistent ? '<span class="tag adv">3+ mths</span>' : "") }, { k: "material", l: "Material", f: (r) => (r.material ? '<span class="tag adv">Yes</span>' : "") }];
    const top = rows.map((r) => ({ ...r, adverse: -(r[cm.impact] ?? 0) })).sort((a, b) => Math.abs(b.adverse) - Math.abs(a.adverse)).slice(0, 15);
    const par = gl.rows.filter((r) => r.pareto_rank != null).sort((a, b) => a.pareto_rank - b.pareto_rank).slice(0, 12);
    purgePlots(main);
    main.innerHTML = `<div class="pagehead"><h2>By GL / cost head</h2><span class="sub">${esc(ST.cfg.comparison)} · ${esc(periodTitle())}</span></div>
      <div class="toolbar">${seg("segMode", [["YTD", "Year to date"], ["MTD", "Month"]], ST.glMode)}${showSeg()}</div>
      <div class="card" style="margin-bottom:18px"><div class="hd"><div class="grow"><h3>GL lines</h3><div class="sub">${rows.length} lines · click a column heading to sort, click a row for its monthly trend</div></div></div><div id="glTbl"></div></div>
      <div class="grid g2"><div class="card"><div class="hd"><div class="grow"><h3>Largest variances</h3><div class="sub">Top 15 by size · adverse right, favourable left</div></div></div><div id="plGL" class="plot"></div></div>
        <div class="card"><div class="hd"><div class="grow"><h3>Pareto of adverse variance</h3><div class="sub">Actual vs Budget · cumulative share of total adverse variance</div></div></div>${par.length ? `<div id="plGLP" class="plot h380"></div>` : `<div class="empty">No adverse variances.</div>`}</div></div>`;
    $("#glTbl").innerHTML = tableHTML(cols, rows, { id: "gl", name: "By GL", onRow: openLine, maxH: 520 });
    if (top.length) divergingChart("plGL", top.map((r) => ({ ...r, label: shortLabel(r.gl_name, 22) + " (" + r.cost_centre + ")" })), { left: 220, height: Math.max(260, 38 * top.length + 40) });
    if (par.length) paretoChart("plGLP", par.map((r) => ({ ...r, adverse_amt: r.adverse_amt })));
    bindSeg("segMode", (x) => { ST.glMode = x; loadTab(); });
    bindSeg("segShow", (x) => { ST.cfg.show = x; saveCfg(); draw(); });
  };
  draw();
}

/* ================================================================= Trend & YoY */
async function tabTrend(main, tok) {
  ST.scope = ST.scope || "All";
  const d = await view("trend", { scope: ST.scope }); if (stale(tok)) return;
  const rows = d.rows, c = COL();
  let cumB = 0, cumA = 0, cumL = 0;
  const cum = rows.map((r) => { cumB += r.budget || 0; cumL += r.ly_actual || 0; if (r.has_actual) cumA += r.actual || 0; return { label: r.label, budget: cumB, ly_actual: r.ly_actual != null ? cumL : null, actual: r.has_actual ? cumA : null }; });
  const tc = cmpCols(ST.cfg.comparison);
  const cols = ST.cfg.comparison !== "Actual vs Budget" ? [{ k: "label", l: "Month" }, ...tc.cols] : [{ k: "label", l: "Month" }, A("budget", "Budget"), A("actual", "Actual"), A("ly_actual", "LY actual"), A("variance_abs", "Var ₹", { sign: true, dirk: "direction" }), P("variance_pct", "Var %", { dirk: "direction" }),
    A("yoy_abs", "YoY ₹", { sign: true, dirk: "yoy_direction" }), P("yoy_pct", "YoY %", { dirk: "yoy_direction" }), { k: "direction", l: "Direction", t: "dir" }];
  main.innerHTML = `<div class="pagehead"><h2>Trend &amp; year-on-year</h2><span class="sub">Fiscal year · ${esc(ST.cfg.comparison)}</span></div>
    <div class="toolbar"><span class="lab">Scope</span><select class="select" id="scopeSel" style="width:auto">${["All", "Revenue", "COGS", "OpEx", "Other"].map((x) => `<option value="${x}" ${x === ST.scope ? "selected" : ""}>${x === "All" ? "All (net result)" : x}</option>`).join("")}</select></div>
    ${!rows.length ? banner("No data for this scope.") : `
    <div class="card" style="margin-bottom:18px"><div class="hd"><div class="grow"><h3>Monthly trend</h3><div class="sub">${U().lab} · budget, actual and last year by month</div></div></div><div id="plTr" class="plot h340"></div></div>
    <div class="grid g2"><div class="card"><div class="hd"><div class="grow"><h3>Cumulative: budget vs actual</h3><div class="sub">Year to date build-up</div></div></div><div id="plCum" class="plot"></div></div>
      <div class="card"><div class="hd"><div class="grow"><h3>Year-on-year</h3><div class="sub">Actual against the same month last year</div></div></div>${d.has_ly ? `<div id="plYoY" class="plot"></div>` : `<div class="empty">Add a last-year file to see the overlay.</div>`}</div></div>
    <div class="card"><div class="hd"><h3>Monthly detail</h3></div>${tableHTML(cols, rows, { id: "trend", name: "Trend", noExport: false })}</div>`}`;
  $("#scopeSel").addEventListener("change", (e) => { ST.scope = e.target.value; loadTab(); });
  if (!rows.length) return;
  lineChart("plTr", rows, [{ name: "Budget", k: "budget", col: c.grey, dash: "dash", w: 2.2 }, { name: "Actual", k: "actual", col: c.blue }, { name: "Last year", k: "ly_actual", col: c.ly, w: 2 }], { height: 340 });
  lineChart("plCum", cum, [{ name: "Budget", k: "budget", col: c.grey, dash: "dash", w: 2.2 }, { name: "Actual", k: "actual", col: c.blue }], { height: 300 });
  if (d.has_ly) {
    const m = rows.filter((r) => r.has_actual);
    plot("plYoY", [{ type: "bar", name: "Last year", x: m.map((r) => r.month), y: m.map((r) => sc(r.ly_actual)), marker: { color: c.ly } }, { type: "bar", name: "Actual", x: m.map((r) => r.month), y: m.map((r) => sc(r.actual)), marker: { color: c.blue } }],
      { height: 300, barmode: "group", showlegend: true, legend: { orientation: "h", y: 1.14, x: 0 }, margin: { l: 56, r: 20, t: 30, b: 40 }, yaxis: { tickformat: axisFmt() }, bargap: 0.3 });
  }
}

/* ================================================================= Data Quality */
async function tabDQ(main, tok) {
  const d = await view("dq"); if (stale(tok)) return;
  const rep = d.reports.map((r) => `<div class="card" style="margin-bottom:14px"><div class="hd"><div class="grow"><h3>${esc(r.label)}</h3><div class="sub">${fmtInt(r.accepted)} accepted · ${fmtInt(r.rejected)} rejected of ${fmtInt(r.rows_in)} rows</div></div>
      ${r.rejected ? `<a class="btn small" href="/api/dq/errors/${r.kind}">Download error CSV</a>` : `<span class="tag fav">${ICON.ok.replace("18", "14").replace("18", "14")} No rows rejected</span>`}</div>
    ${r.warnings.map((w) => banner(esc(w))).join("")}
    ${r.rejected ? tableHTML(Object.keys(r.rejected_rows[0] || {}).map((k) => ({ k, l: k.replace(/_/g, " "), cls: k === "reject_reason" || k === "reason" ? "adv" : "" })), r.rejected_rows, { id: "rej" + r.kind, name: r.label + " rejected", maxH: 280 }) : ""}</div>`).join("");
  main.innerHTML = `<div class="pagehead"><h2>Data quality</h2><span class="sub">Every number in the app traces back to these files.</span></div>
    <div class="slab" style="margin-top:0">Validation report</div>${rep || banner("No ledger files loaded.")}
    ${d.ly_cov ? `<div class="slab">Last-year matching</div><div class="card" style="margin-bottom:18px">${d.ly_cov.message ? banner(esc(d.ly_cov.message)) : `<div class="banner info" style="margin-bottom:12px">Last-year data lines up with every actual month.</div>`}
      ${tableHTML([{ k: "k", l: "Item" }, { k: "v", l: "Value" }], [
        { k: "Last-year file covers", v: d.ly_cov.ly_from + " to " + d.ly_cov.ly_to }, { k: "Compared with (shifted forward one year)", v: d.ly_cov.compared_from + " to " + d.ly_cov.compared_to },
        { k: "Actuals cover", v: d.ly_cov.actual_from + " to " + d.ly_cov.actual_to }, { k: "Actual months with last-year data", v: d.ly_cov.matched_months + " of " + d.ly_cov.actual_months },
        { k: "Lines in last-year file", v: String(d.ly_cov.lines_in_ly) }], { id: "lycov", noExport: true })}</div>` : ""}
    <div class="slab">GL codes present in one file but not another</div>
    <div class="card" style="margin-bottom:18px"><div class="sub" style="margin-bottom:8px;color:var(--mute)">A common cause of phantom variances.</div>${tableHTML([{ k: "finding", l: "Finding" }, { k: "cost_centre", l: "Cost centre" }, { k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }], d.presence, { id: "pres", name: "GL presence", empty: "Every GL code appears in all loaded files." })}</div>
    <div class="grid g2"><div><div class="slab" style="margin-top:0">Zero-budget lines</div><div class="card">${tableHTML([{ k: "cost_centre", l: "Cost centre" }, { k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, A("fy_budget", "FY budget")], d.zero_budget, { id: "zb", name: "Zero budget", empty: "No zero-budget lines." })}</div></div>
      <div><div class="slab" style="margin-top:0">Lines with no seasonality basis</div><div class="card"><div class="note" style="margin-bottom:8px">A flat index of 1.0 is used for these.</div>${tableHTML([{ k: "cost_centre", l: "Cost centre" }, { k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, { k: "note", l: "Note", cls: "mute" }], d.no_seasonality, { id: "ns", name: "No seasonality", empty: "All lines have a seasonality basis." })}</div></div></div>
    <div class="slab">Duplicate keys</div><div class="card">${d.duplicates.length ? d.duplicates.map((w) => banner(esc(w))).join("") : `<span class="fav">${ICON.ok}</span> No duplicate (period, cost centre, GL code) keys were found.`}</div>
    <div class="slab">Environment</div><div class="card"><div class="note">${Object.entries(d.libs).map(([k, v]) => `${esc(k)} ${v ? esc(v) : "<span class='mute'>not installed</span>"}`).join(" · ")}</div></div>`;
}

/* ---------- Audit: independent re-computation of every key number, input fingerprints and the activity log */
async function tabAudit(main, tok) {
  const d = await view("audit"); if (stale(tok)) return;
  const sm = d.summary, ok = sm.failed === 0;
  const fmtV = (c, v) => (v == null ? "—" : c.kind === "amt" ? fmtAmt(v, { cur: true, unit: true }) : c.kind === "ratio" ? (v * 100).toFixed(4) + "%" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: 6 }));
  const rows = d.controls.map((c) => ({ ...c, e: fmtV(c, c.expected), a: fmtV(c, c.actual), df: c.diff == null ? "—" : c.kind === "amt" ? c.diff.toFixed(2) : String(Number(c.diff.toPrecision(3))) }));
  const st = (r) => `<span class="tag ${r.status === "PASS" ? "fav" : r.status === "FAIL" ? "adv" : "warn"}"><b>${r.status}</b></span>`;
  const cols = [{ k: "id", l: "ID", t: "mono" }, { k: "area", l: "Area" }, { k: "check", l: "What is checked" }, { k: "how", l: "How the independent value was obtained", cls: "mute" },
    { k: "e", l: "Independent value" }, { k: "a", l: "Value in the app" }, { k: "df", l: "Difference" }, { k: "status", l: "Result", f: st }];
  const files = d.files.map((f) => ({ ...f, sha: f.sha256.slice(0, 16), kb: (f.bytes / 1024).toFixed(1) + " KB" }));
  const log = d.log.map((e) => ({ ts: e.ts.replace("T", " "), event: e.event, detail: Object.entries(e.detail).filter(([, v]) => v != null && v !== "" && !(typeof v === "object" && !Object.keys(v).length)).map(([k, v]) => k + ": " + (typeof v === "object" ? JSON.stringify(v) : v)).join(" · ") }));
  main.innerHTML = `<div class="pagehead"><h2>Audit</h2><span class="sub">Every headline number is re-computed a second way, straight from the accepted ledger rows, and compared with the app.</span>
      <button class="btn primary" id="btnAudit" style="margin-left:auto">Download audit workbook</button></div>
    <div class="grid g3" style="margin-bottom:18px">
      <div class="card"><div class="note">Checks passed</div><div style="font-size:30px;font-weight:800;color:var(--${ok ? "fav" : "ink"})">${sm.passed} <span class="mute" style="font-size:15px;font-weight:500">of ${sm.passed + sm.failed}</span></div></div>
      <div class="card"><div class="note">Checks that disagree</div><div style="font-size:30px;font-weight:800;color:var(--${ok ? "fav" : "adv"})">${sm.failed}</div></div>
      <div class="card"><div class="note">Information only · run at</div><div style="font-size:30px;font-weight:800">${sm.info} <span class="mute" style="font-size:13px;font-weight:500">${esc(sm.run_at.replace("T", " "))}</span></div></div></div>
    ${ok ? `<div class="banner info" style="margin-bottom:16px">All checks agree within ₹0.50 (ratios within one part in a billion) for the settings below.</div>` : banner("Some checks disagree. Do not circulate the numbers until the differences are explained. See the rows marked FAIL.")}
    <div class="slab" style="margin-top:0">Controls</div>
    <div class="card" style="margin-bottom:18px">${tableHTML(cols, rows, { id: "audctl", name: "Audit controls", maxH: 520 })}</div>
    <div class="grid g2"><div><div class="slab" style="margin-top:0">Settings used for this run</div><div class="card">${tableHTML([{ k: "name", l: "Setting" }, { k: "value", l: "Value" }], d.settings, { id: "audset", noExport: true })}</div></div>
      <div><div class="slab" style="margin-top:0">Input files (fingerprints)</div><div class="card">${tableHTML([{ k: "kind", l: "Input" }, { k: "file", l: "File" }, { k: "rows_in", l: "Rows" }, { k: "accepted", l: "Accepted" }, { k: "rejected", l: "Rejected" }, { k: "sha", l: "SHA-256", t: "mono" }], files, { id: "audfil", noExport: true })}
        <div class="note" style="margin-top:8px">The fingerprint changes if even one character of the file changes.</div></div></div></div>
    <div class="slab">Activity log</div><div class="card"><div class="note" style="margin-bottom:8px">Append-only record of uploads, mapping changes, overrides, assumption edits, questions and downloads. Kept when data is cleared.</div>
      ${tableHTML([{ k: "ts", l: "Time", t: "mono" }, { k: "event", l: "Event" }, { k: "detail", l: "Detail", cls: "mute" }], log, { id: "audlog", name: "Activity log", maxH: 380, empty: "Nothing recorded yet." })}</div>`;
  const b = $("#btnAudit"); if (b) b.onclick = () => download("/api/export/audit", { s: srv() }, "audit.xlsx");
}

/* ---------- Executive Summary extras: attention panel, heat map, trend / mix / outlook charts */
function attentionHTML(items) {
  if (!items || !items.length) return "";
  const ic = { risk: "!", warn: "!", good: "✓", info: "i" };
  return `<div class="card attn"><div class="hd"><div class="grow"><h3>What needs your attention</h3><div class="sub">Rule-based flags from the figures · sorted by urgency · computed, not interpreted</div></div><span class="pill">Computed</span></div>
    <div class="insgrid">${items.map((i) => `<div class="ins ${i.level}" ${i.tab && i.tab !== "summary" ? `data-goto="${i.tab}" role="button" tabindex="0"` : ""}><span class="insdot">${ic[i.level]}</span>
      <div><div class="instt">${esc(i.title)}</div><div class="instx">${esc(i.text)}</div>${i.tab && i.tab !== "summary" ? `<div class="inslink">Open →</div>` : ""}</div></div>`).join("")}</div></div>`;
}
function heatHTML(h) {
  if (!h || !h.rows.length) return `<div class="empty">No data.</div>`;
  const lim = Math.max(...h.rows.flatMap((r) => r.values.map(Math.abs)), 1);
  const cell = (v, d, mon, cc) => { const a = Math.round(Math.min(Math.abs(v) / lim, 1) * 78); const w = Math.abs(v) < 1 ? "" : `background:color-mix(in srgb, var(${v >= 0 ? "--fav" : "--adv"}) ${a}%, #fff);${a > 52 ? "color:#fff;" : ""}`;
    return `<td class="hc" style="${w}--d:${d}ms" title="${esc(cc)} · ${esc(mon)}: ${v < 0 ? "adverse" : v > 0 ? "favourable" : "on budget"}">${fmtAmt(v)}</td>`; };
  return `<div class="tbl"><table class="heat"><thead><tr><th>Cost centre</th>${h.months.map((m) => `<th>${esc(m)}</th>`).join("")}<th>YTD</th></tr></thead><tbody>
    ${h.rows.map((r, ri) => `<tr style="--r:${ri}"><th class="hr" data-heatcc="${esc(r.cost_centre)}">${esc(r.cost_centre)}<span class="hm">${r.adverse_months} adverse month${r.adverse_months === 1 ? "" : "s"}</span></th>${r.values.map((v, j) => cell(v, 120 + (ri + j) * 55, h.months[j], r.cost_centre)).join("")}<td class="hc hy ${r.total < 0 ? "adv" : "fav"}" style="--d:${120 + (ri + r.values.length) * 55}ms">${fmtAmt(r.total, { sign: true })}</td></tr>`).join("")}</tbody></table></div>`;
}
function trendChart(el, rows, hasLy) {
  const c = COL(); const x = rows.map((r) => r.label);
  const tr = [
    { type: "scatter", mode: "lines+markers", name: "Budget", x, y: rows.map((r) => sc(r.budget)), line: { color: c.grey, width: 2.2, dash: "dash" }, marker: { size: 5 }, hovertemplate: "Budget: %{y:,.1f}<extra></extra>" },
    { type: "scatter", mode: "lines+markers", name: "Actual", x, y: rows.map((r) => sc(r.actual)), line: { color: c.blue, width: 3 }, marker: { size: 7 }, hovertemplate: "Actual: %{y:,.1f}<extra></extra>" }];
  if (hasLy) tr.push({ type: "scatter", mode: "lines", name: "Last year", x, y: rows.map((r) => (r.ly_actual == null ? null : sc(r.ly_actual))), line: { color: c.ly, width: 2.2 }, hovertemplate: "Last year: %{y:,.1f}<extra></extra>" });
  tr.push({ type: "bar", name: "Variance", x, y: rows.map((r) => sc(r.impact)), yaxis: "y2", marker: { color: rows.map((r) => (r.impact >= 0 ? c.fav : c.adv)) }, hovertemplate: "Variance: %{y:,.1f}<extra></extra>", width: 0.5 });
  plot(el, tr, { height: 380, showlegend: true, legend: { orientation: "h", y: 1.1, x: 0 }, margin: { l: 56, r: 16, t: 28, b: 36 }, hovermode: "x unified",
    yaxis: { domain: [0.34, 1], tickformat: axisFmt() }, yaxis2: { domain: [0, 0.24], zeroline: true, zerolinecolor: "#9aa3af", gridcolor: "rgba(0,0,0,0)", tickformat: axisFmt() } });
}
function mixChart(el, rows, hasLy) {
  const c = COL(); const x = rows.map((r) => r.label);
  const t = (n, k, col) => ({ type: "bar", name: n, x, y: rows.map((r) => (r[k] == null ? null : sc(r[k]))), marker: { color: col }, hovertemplate: n + ": %{y:,.1f}<extra></extra>" });
  const tr = [t("Budget", "budget", c.grey), t("Actual", "actual", c.blue)]; if (hasLy) tr.push(t("Last year", "ly_actual", c.ly));
  plot(el, tr, { height: 380, barmode: "group", bargap: 0.25, showlegend: true, legend: { orientation: "h", y: 1.1, x: 0 }, margin: { l: 56, r: 16, t: 28, b: 36 }, yaxis: { tickformat: axisFmt() },
    annotations: rows.map((r, i) => ({ x: r.label, y: sc(Math.max(r.budget, r.actual, r.ly_actual || 0)), yshift: 14, showarrow: false, text: fmtAmt(r.fav_impact, { sign: true }), font: { size: 12, color: dirCol(r.direction) } })) });
}
function outlookChart(el, ch) {
  const c = COL(); const labels = ch.budget.map((x) => x.label); const na = ch.actual.length;
  const pad = (a, front) => (front ? Array(na).fill(null).concat(a.map((x) => sc(x.v))).concat(Array(labels.length - na - a.length).fill(null)) : a.map((x) => sc(x.v)).concat(Array(labels.length - a.length).fill(null)));
  const fc = pad(ch.forecast, true); if (na) fc[na - 1] = sc(ch.actual[na - 1].v);          // join the forecast to the last actual month
  plot(el, [{ type: "scatter", mode: "lines+markers", name: "Budget", x: labels, y: ch.budget.map((x) => sc(x.v)), line: { color: c.grey, width: 2.2, dash: "dash" }, marker: { size: 5 } },
    { type: "scatter", mode: "lines+markers", name: "Actual", x: labels, y: pad(ch.actual, false), line: { color: c.blue, width: 3 }, marker: { size: 7 } },
    { type: "scatter", mode: "lines+markers", name: "Forecast", x: labels, y: fc, line: { color: "#7c3aed", width: 3, dash: "dot" }, marker: { size: 6, symbol: "diamond" } }],
    { height: 340, showlegend: true, legend: { orientation: "h", y: 1.12, x: 0 }, margin: { l: 56, r: 16, t: 28, b: 36 }, hovermode: "x unified", yaxis: { tickformat: axisFmt() } });
}
