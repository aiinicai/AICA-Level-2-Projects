"use strict";
/* Forecast tab and FY+1 budget build tab. */
const mnum = (v, dec = 2) => (v == null ? "" : String(Math.round(v * 10 ** dec) / 10 ** dec));
const toUnit = (v) => (v == null ? "" : mnum(v / U().div, U().dec + 1));

/* ================================================================= Forecast */
function projectionChart(el, ch, net) {
  const c = COL();
  const bl = ch.budget.map((r) => r.label); const al = ch.actual.map((r) => r.label);
  const fl = ch.forecast.map((r) => r.label); const lastA = ch.actual[ch.actual.length - 1];
  const fx = lastA ? [lastA.label, ...fl] : fl; const fy = lastA ? [sc(lastA.v), ...ch.forecast.map((r) => sc(r.v))] : ch.forecast.map((r) => sc(r.v));
  const all = [...ch.budget, ...ch.actual, ...ch.forecast].map((r) => sc(r.v)); const lo = Math.min(...all), hi = Math.max(...all), p = (hi - lo) * 0.25 || 1;
  const endF = ch.forecast[ch.forecast.length - 1] || lastA; const endB = ch.budget[ch.budget.length - 1];
  plot(el, [
    { type: "scatter", mode: "lines", name: "Budget", x: bl, y: ch.budget.map((r) => sc(r.v)), line: { color: "#9aa3af", width: 3 }, hovertemplate: "Budget %{y:,.1f}<extra></extra>" },
    { type: "scatter", mode: "lines", name: "Actual", x: al, y: ch.actual.map((r) => sc(r.v)), line: { color: c.blue, width: 3.2 }, hovertemplate: "Actual %{y:,.1f}<extra></extra>" },
    { type: "scatter", mode: "lines", name: "Projection", x: fx, y: fy, line: { color: c.blue, width: 3.2, dash: "dash" }, hovertemplate: "Projection %{y:,.1f}<extra></extra>" },
    { type: "scatter", mode: "markers", x: [endF.label], y: [sc(endF.v)], marker: { size: 13, color: "#fff", line: { color: c.blue, width: 3 } }, hoverinfo: "skip" },
    ...(lastA ? [{ type: "scatter", mode: "markers", x: [lastA.label], y: [sc(lastA.v)], marker: { size: 9, color: c.blue }, hoverinfo: "skip" }] : []),
  ], { height: 400, margin: { l: 60, r: 40, t: 30, b: 44 }, yaxis: { range: [lo - p, hi + p * 1.3], tickformat: axisFmt() }, hovermode: "x unified",
    xaxis: { categoryorder: "array", categoryarray: bl, tickfont: { size: 14 } },
    shapes: lastA ? [{ type: "line", xref: "x", yref: "paper", x0: lastA.label, x1: lastA.label, y0: 0, y1: 1, line: { color: "#9aa3af", width: 1.2, dash: "dot" } }] : [],
    annotations: [
      ...(lastA ? [{ x: lastA.label, y: 1, yref: "paper", xanchor: "left", xshift: 8, text: "projection", showarrow: false, font: { size: 16, color: "#6b7280" } }] : []),
      { x: endF.label, y: sc(endF.v), xanchor: "right", yanchor: "bottom", yshift: 16, xshift: -4, text: "<b>Actual / FYE</b>", showarrow: false, font: { size: 16, color: c.blue } },
      { x: endB.label, y: sc(endB.v), xanchor: "right", yanchor: "bottom", yshift: 10, text: "Budget", showarrow: false, font: { size: 16, color: "#6b7280" } },
    ] });
}

async function tabForecast(main, tok) {
  const d = await view("forecast"); if (stale(tok)) return;
  if (!d.available) { main.innerHTML = `<div class="pagehead"><h2>Forecast</h2></div>` + banner(esc(d.message || "Forecast unavailable."), ""); return; }
  const cfgm = ST.cfg.method; const k = d.kpi; const bt = d.backtest || [];
  const mape = {}; bt.forEach((r) => { mape[r.method] = r; });
  const firstSentence = (s) => (s || "").split(". ")[0].replace(/\.$/, "");
  const radios = d.methods.map((m) => m.method).concat(d.methods.length ? [] : []);
  const names = ["Run-rate", "Seasonal", "LY-growth", "Budget-remaining", "Blended"];
  const sel = ST.cfg.method;
  const blend = sel === "Blended" ? `<div class="slab">Blend weights (must total 100%)</div>${["Run-rate", "Seasonal", "LY-growth", "Budget-remaining"].map((m) => `<div class="field" style="grid-template-columns:1fr 90px;align-items:center;margin-bottom:6px"><label>${m}</label><input class="input" type="number" data-w="${m}" min="0" step="5" value="${ST.cfg.weights[m] ?? 25}"></div>`).join("")}${d.blend_bad ? `<div class="banner err">Weights do not total 100%. Showing Run-rate until fixed.</div>` : ""}` : "";
  const btHTML = bt.length ? `<div class="slab">Back-test (MAPE, 3 held-out months)</div><div class="bt">${bt.map((r) => `<div class="${r.best ? "best" : ""}"><span>${esc(r.method)}</span><span class="num">${fmtPct(r.line_mape, { sign: false })}</span></div>`).join("")}</div>` : `<div class="slab">Back-test</div><div class="note">${esc(d.backtest_msg || "Not enough actual months yet.")}</div>`;
  main.innerHTML = `
  <div class="pagehead"><h2>Forecast</h2><span class="pill est">Estimate</span><span class="sub">${d.n_actual} of 12 months actual · ${esc(sel)} method${ST.cfg.cost_centres.length || ST.cfg.groups.length ? " · filters applied" : ""}</span></div>
  <div class="grid g5">
    ${kpi("YTD actual", fmtK(k.ytd_actual), "", { })}${kpi("Remaining forecast", fmtK(k.remaining), "estimate")}${kpi("Full-year estimate", fmtK(k.fye), k.basis === "net result" ? "net result" : "estimate")}
    ${kpi("FYE vs budget", fmtK(k.abs, { sign: true }), `${esc(k.direction)} · ${fmtPct(k.pct)}`, { vcls: dirCls(k.direction), scls: dirCls(k.direction) })}${kpi("Manual overrides", fmtInt(k.overrides), k.overrides ? '<a href="#" id="clrOv">Clear all</a>' : "none")}
  </div>
  <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,3.2fr)">
    <div class="card"><h3 style="margin-bottom:14px">Forecast method</h3>
      <div class="rl" id="methods">${names.map((m) => `<label><input type="radio" name="fm" value="${m}" ${m === sel ? "checked" : ""}><span>${m}${m === "Run-rate" ? ` <span class="mute">(last ${ST.cfg.n_lookback} months)</span>` : ""}</span>${m === sel ? `<small>${esc(firstSentence(d.method_help[m]))}</small>` : ""}</label>`).join("")}</div>
      ${sel === "Run-rate" || sel === "Blended" ? `<div class="field" style="margin-top:14px;grid-template-columns:1fr 80px;align-items:center"><label>Run-rate lookback (months)</label><input class="input" type="number" min="1" max="12" data-lb value="${ST.cfg.n_lookback}"></div>` : ""}
      ${blend}${btHTML}</div>
    <div class="card"><div class="hd"><div class="grow"><h3>${k.basis === "net result" ? "Net result" : "Total"} — actual, budget and projection</h3><div class="sub">${U().lab} per month · dashed segment is an estimate</div></div></div><div id="plProj" class="plot h420"></div></div>
  </div>
  <div class="card" style="margin-bottom:18px"><div class="hd"><div class="grow"><h3>Full-year estimate by cost centre</h3><div class="sub">${k.overrides ? `${k.overrides} line${k.overrides > 1 ? "s" : ""} manually overridden · ` : ""}click a cost centre to see its lines and type an override</div></div></div><div id="fcCC"></div></div>
  <div class="card" id="fcLines" style="margin-bottom:18px"></div>
  <div class="grid g2"><div class="card"><div class="hd"><div class="grow"><h3>Method comparison</h3><div class="sub">Total full-year estimate under each method (same overrides)</div></div></div><div id="plMeth" class="plot h300"></div>
      ${tableHTML([{ k: "method", l: "Method" }, A("fye", "FYE"), A("fye_vs_budget_abs", "vs budget", { sign: true, dirk: "direction" }), P("fye_vs_budget_pct", "%", { dirk: "direction" })], d.methods, { id: "meth", name: "Methods", noExport: true })}</div>
    <div class="card"><div class="hd"><div class="grow"><h3>Back-test detail</h3><div class="sub">Mean absolute % error on the 3 most recent actual months, forecast from earlier months only. Lower is better.</div></div></div>
      ${bt.length ? `<div id="plBT" class="plot h300"></div>${tableHTML([{ k: "method", l: "Method" }, P("line_mape", "Line-level", { sign: false }), P("group_mape", "Group-level", { sign: false }), { k: "n_obs", l: "Obs", t: "int" }, { k: "best", l: "", f: (r) => (r.best ? '<span class="tag fav">Lowest error</span>' : "") }], bt, { id: "bt", name: "Back-test", noExport: true })}` : `<div class="empty">${esc(d.backtest_msg || "")}</div>`}</div></div>
  <div style="display:flex;justify-content:flex-end"><button class="btn" id="dlFc">Download forecast workbook</button></div>`;
  if (d.chart) projectionChart("plProj", d.chart, k.basis === "net result");
  const c = COL();
  simpleBars("plMeth", d.methods.map((r) => r.method), d.methods.map((r) => sc(r.fye)), { fmt: (v) => v.toLocaleString("en-IN", { maximumFractionDigits: 1 }), zero: false, colors: d.methods.map((r) => (r.method === sel ? c.blue : "#c3c9d2")) });
  if (bt.length) simpleBars("plBT", bt.map((r) => r.method), bt.map((r) => r.line_mape), { fmt: (v) => (v * 100).toFixed(1) + "%", tickfmt: ".0%", colors: bt.map((r) => (r.best ? c.fav : "#c3c9d2")) });

  const drawCC = () => {
    const rows = d.cc.map((r) => ({ ...r, nOv: d.lines.filter((l) => l.cost_centre === r.cost_centre && l.overridden).length }));
    $("#fcCC").innerHTML = tableHTML([{ k: "cost_centre", l: "Cost centre" }, A("fy_budget", "FY budget"), A("ytd_actual", "YTD actual"), A("remaining_forecast", "Remaining fcst"), A("fye", "FYE"),
      A("fye_vs_budget_abs", "FYE vs budget", { sign: true, dirk: "direction" }), P("achievement_pct", "Achievement", { sign: false }), { k: "nOv", l: "Override", f: (r) => (r.nOv ? `<span class="tag blue">${r.nOv} manual</span>` : '<span class="mute">—</span>') }], rows,
      { id: "fcc", name: "FYE by cost centre", selected: (r) => r.cost_centre === ST.fcSel, onRow: (r) => { ST.fcSel = ST.fcSel === r.cost_centre ? null : r.cost_centre; drawCC(); drawLines(); } });
  };
  const drawLines = () => {
    const el = $("#fcLines"); if (!ST.fcSel) { el.classList.add("hide"); return; }
    el.classList.remove("hide");
    const lines = d.lines.filter((l) => l.cost_centre === ST.fcSel);
    el.innerHTML = `<div class="hd"><div class="grow"><h3>Lines in ${esc(ST.fcSel)}</h3><div class="sub">Type a full-year estimate in ${U().lab} to override the automatic method for a line. Leave blank to use the automatic figure.</div></div></div>` +
      tableHTML([{ k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, A("ytd_actual", "YTD actual"), A("remaining_forecast", "Remaining"), A("auto_fye", "Automatic FYE"),
        { k: "fye", l: "FYE", num: true, f: (r) => `<span class="${r.overridden ? "tag blue" : ""}">${fmtAmt(r.fye)}</span>` }, A("fye_vs_budget_abs", "vs budget", { sign: true, dirk: "direction" }),
        { k: "ov", l: "Override FYE", num: true, nosort: true, f: (r) => `<input class="cellin ${r.overridden ? "mod" : ""}" data-ov="${esc(r.key)}" value="${r.overridden ? toUnit(r.fye) : ""}" placeholder="${toUnit(r.auto_fye)}">` }], lines, { id: "fcl", name: "FYE lines " + ST.fcSel });
  };
  drawCC(); drawLines();
  main.onchange = async (e) => {
    const t = e.target;
    if (t.name === "fm") { ST.cfg.method = t.value; saveCfg(); loadTab(); }
    else if (t.dataset.w) { ST.cfg.weights[t.dataset.w] = parseFloat(t.value) || 0; saveCfg(); loadTab(); }
    else if (t.hasAttribute("data-lb")) { ST.cfg.n_lookback = Math.max(1, parseInt(t.value) || 3); saveCfg(); loadTab(); }
    else if (t.dataset.ov) {
      const v = t.value.trim() === "" ? "" : parseFloat(t.value) * U().div;
      if (v !== "" && Number.isNaN(v)) { toast("Enter a number"); return; }
      await api("/api/overrides", { set: { [t.dataset.ov]: v } }); loadTab();
    }
  };
  main.onclick = async (e) => {
    if (e.target.id === "clrOv") { e.preventDefault(); await api("/api/overrides", { clear: true }); loadTab(); }
    if (e.target.id === "dlFc") download("/api/export/forecast", { s: srv() }, "forecast.xlsx");
  };
}

/* ================================================================= FY+1 */
const SUBS = [["build", "Build"], ["drivers", "Drivers"], ["assume", "Assumptions"], ["phase", "Monthly phasing"], ["review", "Review"], ["scen", "Scenarios"]];
async function tabFY1(main, tok) {
  const d = await view("fy1"); if (stale(tok)) return;
  if (!d.available) { main.innerHTML = `<div class="pagehead"><h2>FY+1 Budget Build</h2></div>` + banner(esc(d.message || "Unavailable")); return; }
  ST.fySub = ST.fySub || "build";
  const a = d.assumptions, h = d.hint, t = d.total;
  const pin = (key, label, val, hint) => `<div class="field"><label>${label}</label><div style="display:grid;grid-template-columns:130px 1fr;gap:14px;align-items:center"><input class="input" type="number" step="0.5" data-asm="${key}" value="${mnum(val, 3)}"><span class="note">${hint}</span></div></div>`;
  const hintTxt = {
    inflation: h.inflation != null ? `CY actual escalation ${fmtPct(h.inflation, { sign: false })}` : "CY escalation n/a",
    salary: (h.salary != null ? `CY payroll growth ${fmtPct(h.salary, { sign: false })}` : "") + (h.cost_per_head ? ` · cost/head ₹${fmtAmt(h.cost_per_head, { dec: 2 })} ${U().lab.replace("₹ ", "")}` : ""),
    revenue: h.revenue != null ? `CY revenue growth ${fmtPct(h.revenue, { sign: false })}` : "CY growth n/a",
    volume: h.cost_per_unit ? `Cost/unit ₹${h.cost_per_unit.toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : "Volume file not loaded" };
  const top = `<div class="pagehead"><h2>FY+1 Budget Build</h2><span class="sub">${esc(d.fy1_label)} · every line is built off the current-year landing estimate (FYE), not the CY budget</span></div>
    <div class="toolbar">${seg("segSub", SUBS, ST.fySub)}<span class="spacer"></span><span class="lab">Scenario</span>${seg("segScen", d.scenarios.map((s) => [s, s]), d.active)}</div>
    ${d.warnings.map((w) => banner(esc(w))).join("")}`;
  const tails = {
    build: () => `<div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,2.3fr)">
      <div class="card"><h3>FY+1 driver assumptions</h3><div class="sub mute" style="margin:2px 0 16px">Derived rate shown beside each input</div>
        ${pin("inflation", "General inflation %", a.inflation, hintTxt.inflation)}${pin("salary_increment", "Salary increment %", a.salary_increment, hintTxt.salary)}
        ${pin("revenue_growth", "Revenue growth %", a.revenue_growth, hintTxt.revenue)}${pin("volume_growth", "Volume growth %", a.volume_growth, hintTxt.volume)}
        <div class="note" style="margin-top:6px">Change FX rate, per-cost-centre rates and headcount under Assumptions.</div></div>
      <div class="card"><div class="hd"><div class="grow"><h3>FY+1 build — line level</h3><div class="sub">Built off CY FYE · every line carries its formula</div></div>
        <label class="note" style="display:flex;gap:7px;align-items:center;cursor:pointer"><input type="checkbox" id="showF" ${ST.showF ? "checked" : ""}> Show formulas</label></div>
        ${tableHTML([{ k: "gl_name", l: "GL / cost head", f: (r) => `${esc(r.gl_name)} <span class="mute" style="font-size:12px">${esc(r.cost_centre)}</span>` }, { k: "driver", l: "Driver", f: (r) => `<span class="mono">${esc(r.driver)}</span>` },
          A("cy_fye", "CY FYE"), A("fy1_annual", "FY+1"), P("growth_vs_fye_pct", "Growth", { sign: true }),
          { k: "flag", l: "Guardrail", f: (r) => (r.flag ? `<span class="tag warn">${esc(r.flag)}</span>` : '<span class="tag fav">OK</span>') },
          ...(ST.showF ? [{ k: "formula", l: "Formula", wrap: true, cls: "mono" }] : [])], d.lines, { id: "b1", name: "FY+1 build", maxH: 560 })}
        <div style="display:flex;gap:34px;align-items:flex-end;margin-top:18px;border-top:1px solid var(--line);padding-top:16px;flex-wrap:wrap">
          <div><div class="note">FY+1 total${t.basis === "net result" ? " (net result)" : ""}</div><div style="font-size:26px;font-weight:600">${fmtK(t.fy1)}</div></div>
          <div><div class="note">vs CY FYE</div><div style="font-size:26px;font-weight:600">${fmtPct(t.growth)}</div></div>
          <div><div class="note">Revenue growth assumed</div><div style="font-size:26px;font-weight:600">${fmtPct(a.revenue_growth / 100)}</div></div>
          <span class="spacer"></span><button class="btn" id="dlFy1">Download FY+1 Budget</button></div></div></div>
      ${d.guardrails.length ? `<div style="margin-top:18px">${d.guardrails.map((g) => banner("⚠ " + esc(g.message) + " (a warning only, nothing is blocked)")).join("")}</div>` : ""}`,
    drivers: () => `<div class="card"><div class="hd"><div class="grow"><h3>Driver per line</h3><div class="sub">Pre-selected from the account group and GL name. Change any cell. Driver types that need a missing file are not offered.</div></div></div>
      <div class="tw" style="max-height:640px"><table class="t"><thead><tr><th>Cost centre</th><th>GL</th><th>Driver</th><th>Derived from CY actuals</th><th class="num">Escalation %</th><th class="num">Step month</th><th class="num">Step %</th><th class="num">Manual / zero-based (${U().lab})</th><th>FX</th></tr></thead><tbody>
      ${d.grid.map((r) => `<tr data-key="${esc(r.key)}"><td>${esc(r.cost_centre)}</td><td>${esc(r.gl_name)}<div class="mono">${esc(r.gl_code)}</div></td>
        <td><select class="cellsel" data-g="driver">${d.drivers.map((x) => `<option ${x === r.driver ? "selected" : ""}>${x}</option>`).join("")}</select></td><td class="mute">${esc(r.derived || "")}</td>
        <td class="num"><input class="cellin" style="width:80px" type="number" step="0.5" data-g="esc_pct" placeholder="default" value="${r.esc_pct == null ? "" : mnum(r.esc_pct, 3)}"></td>
        <td class="num"><input class="cellin" style="width:64px" type="number" min="1" max="12" data-g="step_month" value="${r.step_month ?? 7}"></td>
        <td class="num"><input class="cellin" style="width:80px" type="number" step="0.5" data-g="step_pct" value="${mnum(r.step_pct || 0, 3)}"></td>
        <td class="num"><input class="cellin" data-g="manual_value" value="${toUnit(r.manual_value)}"></td><td><input type="checkbox" data-g="fx_exposed" ${r.fx_exposed ? "checked" : ""}></td></tr>`).join("")}</tbody></table></div>
      <div class="slab">What each driver does</div><ul class="com" style="gap:6px">${Object.entries(d.driver_help).map(([k2, v2]) => `<li><b>${esc(k2)}</b>: ${esc(v2)}</li>`).join("")}</ul></div>`,
    assume: () => `<div class="grid g2"><div class="card"><h3 style="margin-bottom:14px">Global assumptions · ${esc(d.active)}</h3>
        ${pin("inflation", "General inflation %", a.inflation, hintTxt.inflation)}${pin("salary_increment", "Salary increment %", a.salary_increment, hintTxt.salary)}${pin("revenue_growth", "Revenue growth %", a.revenue_growth, hintTxt.revenue)}${pin("volume_growth", "Volume growth %", a.volume_growth, hintTxt.volume)}
        ${pin("fx_rate_base", "FX rate: current-year basis", a.fx_rate_base, "Used for lines marked FX-exposed")}${pin("fx_rate_new", "FX rate: FY+1 assumption", a.fx_rate_new, "")}</div>
      <div class="card"><h3 style="margin-bottom:6px">Per cost-centre overrides</h3><div class="note" style="margin-bottom:10px">Percent. Leave blank to use the global rate.</div><div class="tw"><table class="t"><thead><tr><th>Cost centre</th>${d.global_rates.map((g) => `<th class="num">${g.replace(/_/g, " ")}</th>`).join("")}</tr></thead><tbody>
        ${d.cc_overrides.map((r) => `<tr data-cc="${esc(r.cost_centre)}"><td>${esc(r.cost_centre)}</td>${d.global_rates.map((g) => `<td class="num"><input class="cellin" style="width:76px" type="number" step="0.5" data-ccov="${g}" value="${r[g] == null ? "" : mnum(r[g], 3)}"></td>`).join("")}</tr>`).join("")}</tbody></table></div></div></div>
      ${d.have_headcount ? headcountCard(d) : `<div class="banner info" style="margin-top:18px">No headcount file: HEADCOUNT_LINKED lines fall back to a fixed salary increment.</div>`}
      <div class="card" style="margin-top:18px"><h3 style="margin-bottom:6px">Derived rates (CY actuals, year to date)</h3><div class="note" style="margin-bottom:8px">base % of revenue = CY cost / CY revenue · cost per unit = CY cost / CY units · cost per head = CY cost / average headcount, annualised.</div>
        ${tableHTML([{ k: "cost_centre", l: "Cost centre" }, { k: "gl_code", l: "GL code", t: "mono" }, { k: "gl_name", l: "GL name" }, P("base_pct_of_revenue", "% of revenue", { sign: false, dec: 3 }), { k: "cost_per_unit", l: "Per unit", num: true, f: (r) => (r.cost_per_unit == null ? "—" : r.cost_per_unit.toLocaleString("en-IN", { maximumFractionDigits: 2 })) }, { k: "cost_per_head", l: "Per head (annual)", num: true, f: (r) => (r.cost_per_head == null ? "—" : fmtAmt(r.cost_per_head, { dec: 2 })) }], d.rates, { id: "rates", name: "Derived rates", maxH: 320 })}</div>`,
    phase: () => `<div class="card"><div class="hd"><div class="grow"><h3>Monthly phasing</h3><div class="sub">Annual figure phased with the LY seasonality index (flat where there is no basis). Months always add back exactly to the annual figure.</div></div></div>
      ${tableHTML([{ k: "cost_centre", l: "Cost centre" }, { k: "gl_name", l: "GL name" }, ...d.month_labels.map((m) => A(m, m)), A("fy1_annual", "FY+1")], d.monthly, { id: "ph", name: "Monthly phasing", maxH: 600 })}</div>`,
    review: () => { const lv = ST.fyLevel || "Account group"; const rows = d.review[lv]; const keyCols = { "Account group": [{ k: "account_group", l: "Account group" }], "Cost centre": [{ k: "cost_centre", l: "Cost centre" }], "GL line": [{ k: "cost_centre", l: "Cost centre" }, { k: "gl_name", l: "GL name" }], Total: [{ k: "basis", l: "Basis" }] }[lv];
      return `<div class="toolbar">${seg("segLvl", ["Account group", "Cost centre", "GL line", "Total"].map((x) => [x, x]), lv)}<span class="lab">LY actual | CY budget | CY FYE | FY+1 budget, with growth. Mixed rows are net result (Revenue less costs).</span></div>
      <div class="card" style="margin-bottom:18px">${tableHTML([...keyCols, A("ly_actual", "LY actual"), A("cy_budget", "CY budget"), A("cy_fye", "CY FYE"), A("fy1_annual", "FY+1 budget"), P("growth_vs_fye_pct", "FY+1 vs FYE"), P("fye_vs_ly_pct", "FYE vs LY"), P("fy1_vs_budget_pct", "FY+1 vs CY budget")], rows, { id: "rv", name: "FY+1 review " + lv })}</div>
      ${d.guardrails.map((g) => `<div class="banner">⚠ ${esc(g.message)} <span class="mute">(warning only; nothing is blocked)</span>${g.rows.length ? `<details style="margin-top:8px"><summary style="cursor:pointer">Show lines</summary>${tableHTML([{ k: "cost_centre", l: "Cost centre" }, { k: "gl_name", l: "GL name" }, { k: "driver", l: "Driver", cls: "mono" }, A("cy_fye", "CY FYE"), A("fy1_annual", "FY+1"), P("growth_vs_fye_pct", "Growth")], g.rows, { noExport: true })}</details>` : ""}</div>`).join("")}`; },
    scen: () => `<div class="grid g2"><div class="card"><div class="hd"><div class="grow"><h3>Scenario comparison</h3><div class="sub">FY+1 totals by account group</div></div></div><div id="plScen" class="plot h300"></div>
        ${tableHTML([{ k: "scenario", l: "Scenario" }, A("Revenue", "Revenue"), A("COGS", "COGS"), A("OpEx", "OpEx"), A("Other", "Other"), A("net_result", "Net result"), P("net_vs_cy_fye_pct", "vs CY FYE")], d.scenario_cmp, { id: "sc", name: "Scenarios" })}</div>
      <div class="card"><h3 style="margin-bottom:12px">Manage scenarios</h3>
        <div class="field"><label>Save the active assumptions as a new scenario</label><div style="display:flex;gap:10px"><input class="input" id="newSc" placeholder="Scenario name"><button class="btn" id="saveSc">Save</button></div></div>
        <div class="field"><label>Delete the active scenario</label><div><button class="btn small" id="delSc" ${d.scenarios.length < 2 ? "disabled" : ""}>Delete “${esc(d.active)}”</button></div></div>
        <hr class="hr"><div style="display:flex;gap:10px;flex-wrap:wrap"><button class="btn" id="dlSc">Save scenarios (JSON)</button><button class="btn" id="upScBtn">Reload scenarios (JSON)</button><input type="file" id="upSc" class="hide" accept=".json"></div>
        <p class="note" style="margin-top:12px">A scenarios file stores the assumptions and the driver choices, so you can reload them in a later session.</p></div></div>`,
  };
  main.innerHTML = top + `<div id="fyBody">${tails[ST.fySub]()}</div>`;
  if (ST.fySub === "scen") { const c = COL(); plot("plScen", ["Revenue", "COGS", "OpEx", "Other"].map((g, i) => ({ type: "bar", name: g, x: d.scenario_cmp.map((r) => r.scenario), y: d.scenario_cmp.map((r) => sc(r[g])), marker: { color: ["#2379df", "#9aa3af", "#c3c9d2", "#7fb2ec"][i] } })),
    { height: 300, barmode: "group", showlegend: true, legend: { orientation: "h", y: 1.14, x: 0 }, yaxis: { tickformat: axisFmt() }, margin: { l: 56, r: 20, t: 30, b: 40 } }); }
  bindSeg("segSub", (x) => { ST.fySub = x; loadTab(); });
  bindSeg("segScen", async (x) => { await post("/api/fy1/scenario", { action: "select", name: x }); loadTab(); });
  bindSeg("segLvl", (x) => { ST.fyLevel = x; loadTab(); });
  main.onchange = async (e) => {
    const t = e.target;
    if (t.dataset.asm) { await post("/api/fy1/assumptions", { [t.dataset.asm]: parseFloat(t.value) }); loadTab(); }
    else if (t.dataset.ccov !== undefined) { collectCC(); }
    else if (t.dataset.hc) { collectHC(); }
    else if (t.id === "showF") { ST.showF = t.checked; loadTab(); }
    else if (t.dataset.g) { const tr = t.closest("tr"); const row = { key: tr.dataset.key };
      $$("[data-g]", tr).forEach((x) => { row[x.dataset.g] = x.type === "checkbox" ? x.checked : x.dataset.g === "driver" ? x.value : x.value === "" ? "" : parseFloat(x.value) * (x.dataset.g === "manual_value" ? U().div : 1); });
      await post("/api/fy1/grid", { rows: [row] }); loadTab(); }
    else if (t.id === "upSc" && t.files[0]) { const txt = await t.files[0].text(); try { await post("/api/fy1/scenario", { action: "upload", text: txt }); toast("Scenarios loaded"); loadTab(); } catch (err) { toast(err.message, 4500); } }
  };
  async function collectCC() { const o = {}; $$("tr[data-cc]", main).forEach((tr) => { o[tr.dataset.cc] = {}; $$("[data-ccov]", tr).forEach((i) => { if (i.value !== "") o[tr.dataset.cc][i.dataset.ccov] = parseFloat(i.value); }); }); await post("/api/fy1/assumptions", { cc_overrides: o }); loadTab(); }
  async function collectHC() { const open = {}, add = {}, attr = {};
    $$("input[data-hc]", main).forEach((i) => { const c = i.dataset.cc, v = parseFloat(i.value) || 0, k = i.dataset.hc;
      if (k === "open") open[c] = v; else if (k === "add") (add[c] = add[c] || []).push(v); else (attr[c] = attr[c] || []).push(v); });
    await post("/api/fy1/assumptions", { heads_open: open, heads_add: add, heads_attr: attr }); loadTab(); }
  main.onclick = async (e) => {
    const id = e.target.id;
    if (id === "dlFy1") download("/api/export/fy1", { s: srv() }, "fy1_budget.xlsx");
    else if (id === "saveSc") { const n = $("#newSc").value.trim(); if (!n) { toast("Give the scenario a name"); return; } await post("/api/fy1/scenario", { action: "save", name: n }); loadTab(); }
    else if (id === "delSc") { await post("/api/fy1/scenario", { action: "delete", name: d.active }); loadTab(); }
    else if (id === "dlSc") download("/api/export/scenarios", { s: srv() }, "scenarios.json");
    else if (id === "upScBtn") $("#upSc").click();
  };
}
function headcountCard(d) {
  const L = d.month_labels.map((m) => m.slice(0, 3));
  const row = (r, kind, vals) => vals.map((v) => `<td class="num"><input class="cellin" style="width:52px" type="number" data-hc="${kind}" data-cc="${esc(r.cost_centre)}" value="${v}"></td>`).join("");
  return `<div class="card" style="margin-top:18px"><h3 style="margin-bottom:6px">Headcount plan</h3><div class="note" style="margin-bottom:10px">Opening headcount, planned additions and attrition by cost centre and month. HEADCOUNT_LINKED lines use the planned average.</div>
    <div class="tw"><table class="t"><thead><tr><th>Cost centre</th><th class="num">Opening</th><th class="num">CY avg</th><th></th>${L.map((m) => `<th class="num">${m}</th>`).join("")}</tr></thead><tbody>
    ${d.heads.map((r) => `<tr><td rowspan="2">${esc(r.cost_centre)}</td><td class="num" rowspan="2"><input class="cellin" style="width:76px" type="number" data-hc="open" data-cc="${esc(r.cost_centre)}" value="${r.opening}"></td><td class="num" rowspan="2">${r.cy_avg == null ? "—" : mnum(r.cy_avg, 1)}</td>
      <td class="mute">Additions</td>${row(r, "add", r.add)}</tr><tr><td class="mute">Attrition</td>${row(r, "attr", r.attr)}</tr>`).join("")}</tbody></table></div></div>`;
}
