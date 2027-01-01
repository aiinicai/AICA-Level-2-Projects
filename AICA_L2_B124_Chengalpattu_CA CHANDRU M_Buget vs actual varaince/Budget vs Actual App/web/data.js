"use strict";
/* Welcome screen, file cards, column-mapping dialog. */
const HELP = {
  budget: "Monthly budget by cost centre and GL line.", actual: "Actuals for the months closed so far this year.",
  ly: "Enables year-on-year and seasonality.", headcount: "Enables headcount-linked payroll in the FY+1 build.", volume: "Enables volume-linked costs in the FY+1 build.",
};
function dropCard(f) {
  const k = f.kind; const tag = f.required ? '<span class="req">Required</span>' : '<span class="opt">Optional</span>';
  if (!f.loaded) return `<div class="drop" data-pick="${k}" data-drop="${k}"><div class="t1">${esc(f.label)} ${tag}</div><div class="t2">${esc(HELP[k])}</div>
    <div class="t2" style="display:flex;gap:8px;align-items:center;margin-top:6px">${ICON.up}<span>Click to choose a file, or drop it here (.xlsx, .xls, .csv)</span></div></div>`;
  const bad = !!f.error; const ledger = ["budget", "actual", "ly"].includes(k);
  const warn = (f.warnings || []).length;
  return `<div class="drop ${bad ? "bad" : "ok"}" data-drop="${k}"><div class="t1"><span class="${bad ? "adv" : "fav"}">${bad ? ICON.warn : ICON.ok}</span> ${esc(f.label)} ${tag}</div>
    <div class="t2" title="${esc(f.name)}"><b style="color:var(--ink)">${esc(f.name)}</b>${f.sample ? " · sample" : ""}</div>
    <div class="t2">${bad ? `<span class="adv">${esc(f.error)}</span>` : `${fmtInt(f.accepted)} rows accepted${f.rejected ? ` · <span class="adv">${fmtInt(f.rejected)} rejected</span>` : ""}${warn ? ` · <span class="warn">${warn} note${warn > 1 ? "s" : ""}</span>` : ""}`}</div>
    <div class="row">${ledger || bad ? `<button class="btn small" data-map="${k}">Check columns</button>` : ""}<button class="btn small" data-pick="${k}">Replace</button><button class="btn small ghost" data-rm="${k}">Remove</button></div></div>`;
}
function cardsHTML() { return `<div class="grid g3" style="margin-bottom:0">${ST.state.files.map(dropCard).join("")}</div>`; }

function renderWelcome() {
  const s = ST.state; const got = (k) => { const f = s.files.find((x) => x.kind === k); return f && f.loaded && !f.error; };
  const step = !got("budget") || !got("actual") ? 1 : 2;
  $("#app").innerHTML = `<div class="welcome">
    <div class="brand" style="margin-bottom:26px"><div class="logo">${brandLogo()}</div><h1 style="font-size:18px">${esc(B.title || "FinLens")}</h1></div>
    <h1>Start with your files</h1>
    <p class="lead">Upload the Budget and Actuals you want to analyse. Add last year's actuals for year-on-year and seasonality, and headcount or volume files for the next-year budget drivers. Nothing leaves this computer.</p>
    <div class="steps"><div class="st ${step === 1 ? "on" : "done"}"><b>${step === 1 ? 1 : "✓"}</b> Add files</div><div class="bar"></div>
      <div class="st ${step === 2 ? "on" : ""}"><b>2</b> Check the columns</div><div class="bar"></div><div class="st"><b>3</b> Open the dashboard</div></div>
    <div id="cards">${cardsHTML()}</div>
    <div style="display:flex;gap:12px;margin-top:26px;align-items:center;flex-wrap:wrap">
      <button class="btn primary" id="goDash" ${s.ready ? "" : "disabled"} style="padding:12px 22px;font-size:15px">Open the dashboard</button>
      ${s.has_samples ? `<button class="btn" id="goSample" style="padding:12px 18px">Load sample data</button>` : ""}
      <span class="note" id="dataMsg">${s.ready ? "Both required files are loaded." : "Budget and Actuals are required."}</span></div>
    <input type="file" id="filePick" class="hide" accept=".xlsx,.xls,.csv">
  </div>`;
}
let _pickKind = null;
async function uploadFile(kind, file) {
  const fd = new FormData(); fd.append("file", file);
  try {
    const r = await fetch("/api/files/" + kind, { method: "POST", body: fd });
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || j.detail || r.statusText); }
    ST.state = await r.json(); await refreshState(); refreshCards();
    const f = ST.state.files.find((x) => x.kind === kind);
    if (f && f.error) toast(f.error, 4500);
    else if (["budget", "actual", "ly"].includes(kind) && f && f.rejected) toast(f.rejected + " rows were rejected. Open Check columns to see why.", 4500);
  } catch (e) { toast("Upload failed: " + e.message, 4500); }
}
function refreshCards() {
  const c = $("#cards"); if (c) c.innerHTML = cardsHTML();
  const mc = $("#modalCards"); if (mc) mc.innerHTML = cardsHTML();
  const g = $("#goDash"); if (g) { g.disabled = !ST.state.ready; const m = $("#dataMsg"); if (m) m.textContent = ST.state.ready ? "Both required files are loaded." : "Budget and Actuals are required."; }
}
document.addEventListener("click", async (e) => {
  const p = e.target.closest("[data-pick]");
  if (p) { _pickKind = p.dataset.pick; const fp = $("#filePick"); if (fp) fp.click(); return; }
  const rm = e.target.closest("[data-rm]");
  if (rm) { await fetch("/api/files/" + rm.dataset.rm, { method: "DELETE" }); await refreshState(); refreshCards(); return; }
  const mp = e.target.closest("[data-map]");
  if (mp) { openMapping(mp.dataset.map); return; }
  if (e.target.id === "goSample") {
    e.target.disabled = true; e.target.textContent = "Loading…";
    try { ST.state = await api("/api/sample", {}); await refreshState(); ST.forceData = false; renderRoot(); } catch (err) { toast(err.message, 4000); e.target.disabled = false; }
    return;
  }
  if (e.target.id === "clearAll") {
    if (!confirm("Remove all uploaded files, forecast overrides and saved scenarios from this computer? This cannot be undone.")) return;
    try { ST.state = await api("/api/clear", {}); ST.forceData = true; await refreshState(); document.querySelector(".scrim")?.remove(); renderRoot(); } catch (err) { toast(err.message, 4000); }
    return;
  }
  if (e.target.id === "goDash") { ST.forceData = false; renderRoot(); return; }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "filePick" && e.target.files[0] && _pickKind) { uploadFile(_pickKind, e.target.files[0]); e.target.value = ""; }
});
["dragover", "dragleave", "drop"].forEach((ev) => document.addEventListener(ev, (e) => {
  const d = e.target.closest && e.target.closest("[data-drop]"); if (!d) return;
  e.preventDefault();
  if (ev === "dragover") d.classList.add("over"); else d.classList.remove("over");
  if (ev === "drop" && e.dataTransfer.files[0]) uploadFile(d.dataset.drop, e.dataTransfer.files[0]);
}));

function modal(html, onClose) {
  const m = document.createElement("div"); m.className = "scrim"; m.innerHTML = `<div class="modal">${html}</div>`; document.body.appendChild(m);
  const close = () => { m.remove(); if (onClose) onClose(); };
  m.addEventListener("mousedown", (e) => { if (e.target === m) close(); });
  m.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", close));
  return { el: m, close };
}
function openDataModal() {
  modal(`<div class="mh"><h3>Data files</h3><button class="x" data-close>×</button></div>
    <div id="modalCards">${cardsHTML()}</div><input type="file" id="filePick" class="hide" accept=".xlsx,.xls,.csv">
    <div style="display:flex;align-items:center;gap:10px;margin-top:20px"><span class="note" style="flex:1">${ST.state.saved ? "Your files, forecast overrides and scenarios are saved on this computer (storage/workspace.db) and come back when you reopen the app." : "Saving to this computer is switched off, so everything is lost when the app stops."}</span>
      <button class="btn" id="clearAll">Clear all data</button><button class="btn primary" data-close>Done</button></div>`, () => { renderRoot(); });
}

async function openMapping(kind) {
  const f = ST.state.files.find((x) => x.kind === kind); if (!f) return;
  const ledger = ["budget", "actual", "ly"].includes(kind);
  const mo = modal("", null); const box = $(".modal", mo.el);
  const draw = () => {
    const f2 = ST.state.files.find((x) => x.kind === kind);
    box.innerHTML = `<div class="mh"><h3>${esc(f2.label)}: ${esc(f2.name)}</h3><button class="x" data-close>×</button></div>
      <p class="note" style="margin-top:-6px">Each column in your file is matched to the field the app needs. Change any that look wrong, then apply.</p>
      ${f2.sheets && f2.sheets.length > 1 ? `<div class="field" style="max-width:320px"><label>Sheet</label><select class="select" id="mapSheet">${f2.sheets.map((s) => `<option ${s === f2.sheet ? "selected" : ""}>${esc(s)}</option>`).join("")}</select></div>` : ""}
      ${ledger ? `<div class="grid g2" style="gap:6px 22px;margin-bottom:10px">${ST.state.fields.map((fl) => `<div class="field"><label>${esc(fl.label)}</label><select class="select" data-mapfield="${fl.key}">
        <option value="">(none)</option>${f2.columns.map((c) => `<option ${f2.mapping[fl.key] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></div>`).join("")}</div>` : `<p>${esc(f2.name)} was read as a table with ${f2.columns.length} columns.</p>`}
      ${f2.error ? `<div class="banner err">${esc(f2.error)}</div>` : `<div class="banner info"><b>${fmtInt(f2.accepted)}</b> rows accepted of ${fmtInt(f2.rows_in)}${f2.rejected ? `, <b>${fmtInt(f2.rejected)}</b> rejected (see Data Quality for the list and an error file)` : ""}.</div>`}
      ${(f2.warnings || []).map((w) => `<div class="banner">${esc(w)}</div>`).join("")}
      <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:8px">${ledger ? `<button class="btn primary" id="mapApply">Apply mapping</button>` : ""}<button class="btn" data-close>Close</button></div>`;
    box.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => { mo.close(); renderAfterMap(); }));
    const sh = $("#mapSheet", box);
    if (sh) sh.addEventListener("change", async () => { ST.state = await api("/api/files/" + kind + "/mapping", { mapping: {}, sheet: sh.value }); draw(); });
    const ap = $("#mapApply", box);
    if (ap) ap.addEventListener("click", async () => {
      const m = {}; $$("[data-mapfield]", box).forEach((s) => { m[s.dataset.mapfield] = s.value || null; });
      try { ST.state = await api("/api/files/" + kind + "/mapping", { mapping: m, sheet: ($("#mapSheet", box) || {}).value }); draw(); } catch (e) { toast(e.message, 4000); }
    });
  };
  draw();
}
async function renderAfterMap() { await refreshState(); if ($("#cards")) refreshCards(); else if ($("#modalCards")) refreshCards(); }
