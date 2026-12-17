/* AuditPrism AI - Stage 3 screen: Tests & reports (Report A) and threshold settings */
"use strict";

let openTest = null, openEvidence = new Set(), curReport = "A";
const SEV_PILL = { High: "r", Medium: "a", Low: "n" };
const FSTATUS = { internal: ["Open", "Agreed – include in report", "Explained – not an issue"] };

function fstatus(f) { return (S.findingStatus[f.key] || {}).status || "Open"; }
function modeRefs(T) { return refText(T.id) || T.refs; }

async function renderTests() {
  const v = $("#view-tests");
  if (!S.files.length && !S.memberPack) { v.innerHTML = `<h2>Tests and reports</h2><p class="lead">Add files and complete Data preparation first.</p>`; return; }
  if (!S.memberPack && (!S.results || S.results.prepVersion !== S.prepVersion || !S.results.A)) {
    v.innerHTML = `<h2>Tests and reports</h2><p class="lead">Preparing data and running the tests…</p><div class="note" id="mapProgress"></div>`;
    await prepareAll(false);
    runAllReports();
  }
  drawTests();
}

function drawTests() {
  if (curReport === "D" && S.results.D) return drawReportD();
  const v = $("#view-tests"), R = S.results[curReport] || S.results.A;
  const all = R.tests.flatMap(t => t.findings);
  const unconf = usedFiles().filter(f => !(f.prep && f.prep.confirmed)).length;
  const perf = R.tests.filter(t => t.status === "Performed").length;
  const high = all.filter(f => f.sev === "High" && fstatus(f) !== FSTATUS.internal[2]).length;
  const tabs = ["A", "B", "C", "D"].filter(k => S.results[k]);
  const LEAD = { A: "Irregularities and fraud risk indicators across the business cycles (SIA 280). An irregularity is a deviation from policy that may signal a control breakdown; a fraud risk indicator calls for further review. Neither is a conclusion.",
    B: "Do the reported numbers agree with the books, and do the books agree with outside evidence: the bank, suppliers, customers and the physical count?",
    C: "Analytics over whole populations: where value and risk concentrate, how balances age, how the year trended, what stock is not moving, what the count showed, and a reproducible sample for detailed testing." };
  v.innerHTML = `
  <div class="row" style="gap:6px;margin-bottom:14px">${tabs.map(k => `<button class="btn ${k === R.id ? "primary" : "ghost"} small" data-rep="${k}">Report ${k} – ${REPORT_TITLES[k]} (${k === "D" ? S.results.D.overall : S.results[k].tests.reduce((a, t) => a + t.findings.length, 0)})</button>`).join("")}</div>
  <h2>Report ${R.id} – ${REPORT_TITLES[R.id]}</h2>
  <p class="lead">${LEAD[R.id]} Findings are red flags for review, not conclusions. Mark each one after review; serious items are escalated in Report D.</p>
  ${unconf ? `<div class="warnbox">${unconf} file mapping(s) are not yet confirmed on the Data preparation page. Results are provisional until every mapping is confirmed.</div>` : ""}
  <div class="stats">
    <div class="stat"><div class="n">${perf} / ${R.tests.length}</div><div class="l">Tests performed</div></div>
    <div class="stat"><div class="n">${all.length}</div><div class="l">Findings</div></div>
    <div class="stat"><div class="n" style="color:var(--red)">${high}</div><div class="l">High-risk findings not explained</div></div>
    <div class="stat"><div class="n">${all.filter(f => fstatus(f) === "Open").length}</div><div class="l">Awaiting your review</div></div>
    <div class="stat"><div class="n">${all.filter(f => f.restricted).length}</div><div class="l">Restricted (Audit Committee only)</div></div>
  </div>
  <div class="row toolbar"><span class="note grow">Last run ${fmtTime(R.ran)} · approval limit ${rs0(R.thresholds.approvalLimit)} · change thresholds in Settings</span>
    <span class="btnrow">${all.filter(f => fstatus(f) === "Open").length ? `<button class="btn ghost small" id="btnBulkR">Mark all ${all.filter(f => fstatus(f) === "Open").length} open as Agreed</button>` : ""}<button class="btn ghost small" id="btnAnnex">Download findings (Excel)</button><button class="btn primary small" id="btnRun">Run tests again</button></span></div>
  <div class="card" style="padding:0"><table class="t"><thead><tr><th style="width:28px"></th><th>Test</th><th>Standards</th><th>Status</th><th class="num">Findings</th><th class="num">Open</th><th>Department</th></tr></thead><tbody>
  ${R.tests.map((t, i) => `${R.id === "A" && (i === 0 || R.tests[i - 1].cycle !== t.cycle) ? `<tr class="grp"><td></td><td colspan="6">${esc(t.cycle)}</td></tr>` : ""}<tr data-test="${t.id}" style="cursor:pointer"><td>${openTest === t.id ? "▾" : "▸"}</td><td><b>${R.id}${String(i + 1).padStart(2, "0")} ${esc(t.title)}</b>${t.nature ? ` <span class="pill ${t.nature === "Irregularity" ? "n" : "a"}" style="font-weight:500">${t.nature}</span>` : ""}${R.id !== "A" && t.cycle ? `<div class="note">${esc(t.cycle)}</div>` : ""}</td><td class="note">${esc(modeRefs(t))}</td>
    <td><span class="pill ${t.status === "Performed" ? "g" : t.status === "Error" ? "r" : "n"}">${t.status}</span>${t.reason ? `<div class="note">${esc(t.reason)}</div>` : ""}</td>
    <td class="num">${t.status === "Performed" ? t.findings.length : "–"}</td><td class="num">${t.findings.filter(f => fstatus(f) === "Open").length || ""}</td><td class="note">${esc(t.dept)}</td></tr>
    ${openTest === t.id ? `<tr><td></td><td colspan="6" style="background:#fbfcfe">${testDetail(t)}</td></tr>` : ""}`).join("")}
  </tbody></table></div>
  <div class="card"><h3>Coverage</h3><p class="note" style="font-size:13px">${perf} of ${R.tests.length} Report ${R.id} tests performed. ${R.tests.filter(t => t.status !== "Performed").map(t => `${t.title}: ${t.reason}`).join("; ") || "All tests had the data they need."} The PDF reports are on the PDF reports page.</p></div>`;
  $("#btnRun").onclick = async () => { $("#btnRun").disabled = true; await prepareAll(false); runAllReports(); drawTests(); toast("All tests run again"); };
  v.querySelectorAll("[data-rep]").forEach(b => b.onclick = () => { curReport = b.dataset.rep; openTest = null; drawTests(); });
  bindRecon(v); bindSampler(v); bindEvidence(v, drawTests); bindExpert(v);
  $("#btnAnnex").onclick = exportFindings;
  if ($("#btnBulkR")) $("#btnBulkR").onclick = () => bulkAgree(all.filter(f => fstatus(f) === "Open").map(f => f.key), `Report ${R.id}`, drawTests);
  v.querySelectorAll("[data-test]").forEach(r => r.onclick = () => { openTest = openTest === r.dataset.test ? null : r.dataset.test; drawTests(); });
  v.querySelectorAll("[data-fst]").forEach(sel => sel.onclick = ev => ev.stopPropagation());
  v.querySelectorAll("[data-fst]").forEach(sel => sel.onchange = () => {
    const key = sel.dataset.fst, val = sel.value;
    const a = askStatus(key, val, (S.findingStatus[key] || {}).reason);
    if (!a.ok) { sel.value = fstatus({ key }); return; }
    setFindingStatus(key, val, a.reason);
    if (typeof buildReportD === "function") buildReportD();
    drawTests();
  });
  v.querySelectorAll("[data-ev]").forEach(a => a.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); const k = a.dataset.ev; openEvidence.has(k) ? openEvidence.delete(k) : openEvidence.add(k); drawTests(); });
}

function benChart(p, ben) {
  const W = 360, H = 150, bw = 30, max = Math.max(...p, ...ben) * 1.1;
  const bars = p.map((x, i) => `<rect x="${30 + i * 36}" y="${H - 20 - x / max * (H - 30)}" width="${bw}" height="${x / max * (H - 30)}" fill="#5b8def" opacity=".85"/>`).join("");
  const line = ben.map((x, i) => `${30 + i * 36 + bw / 2},${H - 20 - x / max * (H - 30)}`).join(" ");
  const lbl = p.map((x, i) => `<text x="${30 + i * 36 + bw / 2}" y="${H - 6}" font-size="11" text-anchor="middle" fill="#667085">${i + 1}</text>`).join("");
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="background:#fff;border:1px solid var(--line);border-radius:8px">${bars}<polyline points="${line}" fill="none" stroke="#d1586b" stroke-width="2"/>${ben.map((x, i) => `<circle cx="${30 + i * 36 + bw / 2}" cy="${H - 20 - x / max * (H - 30)}" r="2.5" fill="#d1586b"/>`).join("")}${lbl}</svg>
  <div class="legend"><span><span style="display:inline-block;width:10px;height:10px;background:#5b8def"></span> actual first digits</span><span><span style="display:inline-block;width:10px;height:2px;background:#d1586b;vertical-align:middle"></span> Benford's Law</span></div>`;
}

function evidenceTable(rows, cap = 20) {
  if (!rows || !rows.length) return "";
  const cols = [...new Set(rows.flatMap(r => Object.keys(r || {})))].filter(c => !c.startsWith("_") || c === "_src" || c === "_file").slice(0, 12);
  const fmt = v => typeof v === "number" ? fmtAmt(v) : /^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? fmtD(v) : esc(String(v ?? "").slice(0, 40));
  return `<div style="overflow-x:auto;margin-top:6px"><table class="t"><thead><tr>${cols.map(c => `<th>${esc(c.replace(/^_/, ""))}</th>`).join("")}</tr></thead><tbody>${rows.slice(0, cap).map(r => `<tr>${cols.map(c => `<td class="${typeof r[c] === "number" ? "num" : ""}">${fmt(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table>${rows.length > cap ? `<div class="note">${rows.length - cap} more row(s) in the Excel download.</div>` : ""}</div>`;
}

function testDetail(t) {
  const opts = FSTATUS.internal;
  return `<p class="note" style="font-size:13px;margin:4px 0 8px">${esc(t.what)}</p>
  ${(t.info || []).map(i => `<div class="note">• ${esc(i)}</div>`).join("")}
  ${t.chart ? `<div style="margin:10px 0">${benChart(t.chart.p, t.chart.ben)}<div class="note">${esc(t.chart.label)}</div></div>` : ""}
  ${t.misRows ? misTable(t) : ""}
  ${t.table ? `<div style="margin-top:8px">${evidenceTable(t.table)}</div>` : ""}
  ${t.sampler ? samplerForm() : ""}${t.expertForm || t.id === "B-EXP" ? expertFormHtml() : ""}
  ${(t.tables || []).map(tb => `<h3 style="font-size:13.5px;margin:14px 0 4px">${esc(tb.title)}</h3>${tb.bars ? barChart(tb.bars) : ""}${evidenceTable(tb.rows, tb.full ? 1000 : 20)}`).join("")}
  ${t.status !== "Performed" ? `<div class="warnbox" style="margin-top:8px">${esc(t.reason || "")}</div>` : !t.findings.length ? `<div class="okbox" style="margin-top:8px">No red flags found.</div>` : ""}
  ${t.findings.map(f => {
    const st = S.findingStatus[f.key] || {};
    return `<div class="card" style="padding:12px 14px;margin:10px 0 0">
      <div class="row" style="align-items:flex-start"><span class="pill ${SEV_PILL[f.sev]}">${f.sev}</span>${f.restricted ? `<span class="pill b" title="Shown only in Report D for the Audit Committee">Restricted</span>` : ""}
        <b style="flex:1">${esc(f.title)}</b>
        <select data-fst="${esc(f.key)}">${opts.map(o => `<option ${fstatus(f) === o ? "selected" : ""}>${o}</option>`).join("")}</select></div>
      <div style="margin:6px 0 0;line-height:1.5">${esc(f.detail)}</div>
      ${f.digits ? `<div style="margin-top:8px">${benChart(f.digits, [1, 2, 3, 4, 5, 6, 7, 8, 9].map(d => Math.log10(1 + 1 / d)))}</div>` : ""}
      <div class="row note" style="margin-top:6px">${f.amount ? `Amount involved: <b>${rs(f.amount)}</b> ·` : ""} Department: ${esc(f.dept)}${st.reason ? ` · Review note: ${esc(st.reason)} (${fmtTime(st.time)})` : ""}
        <span class="spacer"></span>${f.rows && f.rows.length && !f.digits ? `<a href="#" data-ev="${esc(f.key)}">${openEvidence.has(f.key) ? "Hide" : "Show"} supporting rows (${f.rows.length})</a>` : ""}</div>
      ${openEvidence.has(f.key) ? evidenceTable(f.rows) : ""}
      ${evidenceHtml(f)}
      ${typeof noteHtml === "function" ? noteHtml(f) : ""}
    </div>`;
  }).join("")}`;
}

function barChart(bars) {
  const W = 760, bh = 18, gap = 5, lw = 190, max = Math.max(...bars.map(b => Math.abs(b.value)), 1), H = bars.length * (bh + gap) + 6;
  return `<svg width="100%" viewBox="0 0 ${W} ${H}" style="max-width:${W}px;background:#fff;border:1px solid var(--line);border-radius:8px;margin:4px 0 6px">${bars.map((b, i) => {
    const w = Math.abs(b.value) / max * (W - lw - 120), y = 3 + i * (bh + gap);
    return `<text x="${lw - 8}" y="${y + 13}" font-size="11" text-anchor="end" fill="#344054">${esc(String(b.label).slice(0, 30))}</text><rect x="${lw}" y="${y}" width="${Math.max(w, 1)}" height="${bh}" rx="3" fill="#5b8def"/><text x="${lw + w + 6}" y="${y + 13}" font-size="11" fill="#667085">${rs0(b.value)}</text>`;
  }).join("")}</svg>`;
}
function samplerForm() {
  const c = S.sampleCfg;
  return `<div class="card" style="background:#fff;margin-top:10px"><h3>Draw a sample</h3><div class="row" style="gap:12px">
    <label class="f">Population<select id="smPop">${[["purchase_register", "Purchase invoices"], ["sales_register", "Sales invoices"], ["gl_manual", "Manual journals"]].map(([v, l]) => `<option value="${v}" ${c.population === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="f">Method<select id="smMeth"><option value="MUS" ${c.method === "MUS" ? "selected" : ""}>Monetary-unit sampling</option><option value="RANDOM" ${c.method === "RANDOM" ? "selected" : ""}>Simple random</option></select></label>
    <label class="f">Sample size<input type="text" id="smSize" value="${c.size}" style="width:90px"></label>
    <label class="f">Seed<input type="text" id="smSeed" value="${c.seed}" style="width:90px"></label>
    <span class="spacer"></span><button class="btn primary small" id="smDraw">Draw sample</button><button class="btn ghost small" id="smDown">Download sample (Excel)</button></div></div>`;
}
function bindSampler(v) {
  const d = v.querySelector("#smDraw"); if (!d) return;
  v.querySelectorAll("#smPop,#smMeth,#smSize,#smSeed").forEach(el => el.onclick = ev => ev.stopPropagation());
  d.onclick = ev => { ev.stopPropagation(); S.sampleCfg = { population: $("#smPop").value, method: $("#smMeth").value, size: parseInt($("#smSize").value) || 25, seed: parseInt($("#smSeed").value) || 1 };
    runReport("C"); if (typeof buildReportD === "function") buildReportD(); logEvent("Sample drawn", S.sampleInfo || ""); drawTests(); };
  $("#smDown").onclick = ev => { ev.stopPropagation(); if (!S.sample) return; const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["AuditPrism AI – sample for detailed testing"], [S.sampleInfo], ["Entity", S.eng.entity], ["Drawn by", S.eng.preparedBy], ["Drawn on", fmtTime(nowIso())], []]
      .concat([["No", "Reference", "Date", "Party", "Amount (Rs)", "Selection reason", "Source", "Vouched (Y/N)", "Exception noted", "Tested by"]]).concat(S.sample.rows.map(r => [r.no, r.reference, r.date, r.party, r.amount, r.reason, r.source, "", "", ""]))), "Sample");
    logEvent("Sample downloaded", S.sampleInfo || ""); XLSX.writeFile(wb, `AuditPrism_Sample_${S.sample.label.replace(/\s+/g, "_")}_seed${S.sampleCfg.seed}.xlsx`); };
}
function exportFindings() {
  const wb = XLSX.utils.book_new(), e = S.eng, reps = allResults(), R0 = reps[0];
  const head = [["AuditPrism AI – findings annexure"], [], ["Entity", e.entity], ["Period from", e.periodFrom], ["Period to", e.periodTo], ["Engagement type", "Internal Audit"], ["Standards", SIA_COMPENDIUM],
    ["Run", fmtTime(R0.ran)], ["Prepared by", e.preparedBy], ["Reviewed by", e.reviewedBy || "(not yet reviewed – DRAFT)"], [], ["Known reconciling items (MIS vs books)"], ...S.reconItems.map(r => [r.mis, r.amount, r.desc]), [], ["Thresholds used"],
    ...Object.entries(R0.thresholds).filter(([k]) => !k.startsWith("_")).map(([k, v]) => [k, typeof v === "object" ? JSON.stringify(v) : v])];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(head), "Run details");
  const cov = [["Ref", "Report", "Test", "Business cycle", "Standards", "Status", "Reason", "Findings", "Information"]];
  const fr = [["Ref", "Report", "Test", "Business cycle", "Nature", "Severity", "Restricted", "Finding", "Detail", "Amount (Rs)", "Department", "Review status", "Review note", "Reviewed on", "Finding key"]];
  const ev = [["Finding key", "Row data"]];
  reps.forEach(R => R.tests.forEach((t, i) => {
    const ref = `${R.id}${String(i + 1).padStart(2, "0")}`;
    cov.push([ref, R.id + " " + REPORT_TITLES[R.id], t.title, t.cycle || "", modeRefs(t), t.status, t.reason || "", t.findings.length, (t.info || []).join(" ")]);
    t.findings.forEach((f, k) => {
      const st = S.findingStatus[f.key] || {};
      fr.push([`${ref}.${k + 1}`, R.id, t.title, t.cycle || "", t.nature || "", f.sev, f.restricted ? "Yes" : "", f.title, f.detail, f.amount ? Math.round(f.amount * 100) / 100 : "", f.dept, st.status || "Open", st.reason || "", st.time ? fmtTime(st.time) : "", f.key]);
      (f.rows || []).forEach(r => ev.push([f.key, JSON.stringify(Object.fromEntries(Object.entries(r || {}).filter(([kk]) => !["digits"].includes(kk))))]));
    });
  }));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(cov), "Coverage");
  const ws = XLSX.utils.aoa_to_sheet(fr); ws["!cols"] = [{ wch: 7 }, { wch: 6 }, { wch: 30 }, { wch: 8 }, { wch: 9 }, { wch: 50 }, { wch: 90 }, { wch: 14 }, { wch: 18 }, { wch: 22 }, { wch: 40 }, { wch: 18 }, { wch: 30 }];
  XLSX.utils.book_append_sheet(wb, ws, "Findings");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(ev), "Supporting rows");
  const att = [["Finding key", "Caption", "File", "Type", "Size (bytes)", "SHA-256", "Attached by", "Attached on"]];
  Object.entries(S.evidence).forEach(([k, l]) => l.forEach(a => att.push([k, a.caption, a.name, a.type, a.size, a.hash, a.by, fmtTime(a.time)])));
  if (att.length > 1) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(att), "Evidence attachments");
  if (S.eng.letter) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["Engagement letter"], ["File", S.eng.letter.name], ["SHA-256", S.eng.letter.hash], ["Loaded", fmtTime(S.eng.letter.loaded)], ["Values applied", S.eng.letter.applied ? fmtTime(S.eng.letter.applied) : "No"], [], ["Text read from the letter"], ...S.eng.letter.text.split("\n").filter(x => x.trim()).map(x => [x])]), "Engagement letter");
  if (S.eng.note) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["Supplementary note"], ["File", S.eng.note.name], ["SHA-256", S.eng.note.hash], ["Loaded", fmtTime(S.eng.note.loaded)], ["Values applied", S.eng.note.applied ? fmtTime(S.eng.note.applied) : "No"], [], ["Text read from the letter"], ...S.eng.note.text.split("\n").filter(x => x.trim()).map(x => [x])]), "Supplementary note");
  if (typeof exportReportD === "function") { buildReportD(); exportReportD(wb); }
  logEvent("Findings downloaded", `${fr.length - 1} finding(s) from Report(s) ${reps.map(r => r.id).join(", ")}`);
  XLSX.writeFile(wb, `AuditPrism_Findings_${(e.entity || "engagement").replace(/[^A-Za-z0-9]+/g, "_")}_${new Date().toISOString().slice(0, 10)}.xlsx`);
}

function misTable(t) {
  const fm = n => n === null || n === undefined ? "–" : rs0(n);
  const lines = TH().misLineMap.map(m => m.mis);
  return `<h3 style="font-size:13.5px;margin:12px 0 6px">MIS vs books</h3>
  <table class="t"><thead><tr><th>MIS line</th><th class="num">MIS</th><th class="num">Books</th><th class="num">Difference</th><th class="num">Explained</th><th class="num">Unexplained</th></tr></thead><tbody>
  ${t.misRows.map(r => `<tr><td>${esc(r.mis_line)}</td><td class="num">${fm(r.mis)}</td><td class="num">${fm(r.books)}</td><td class="num">${fm(r.difference)}</td><td class="num">${r.explained ? fm(r.explained) : ""}</td><td class="num" style="${r.flag ? "color:var(--red);font-weight:600" : ""}">${fm(r.unexplained)}</td></tr>`).join("")}</tbody></table>
  ${t.monthly && t.monthly.length ? `<h3 style="font-size:13.5px;margin:12px 0 6px">Monthly revenue: MIS chart vs ledger</h3><table class="t"><thead><tr><th>Month</th><th class="num">MIS</th><th class="num">Ledger</th><th class="num">Difference</th></tr></thead><tbody>
    ${t.monthly.map(m => `<tr><td>${esc(m.month)}</td><td class="num">${fm(m.mis)}</td><td class="num">${fm(m.books)}</td><td class="num" style="${m.flag ? "color:var(--red);font-weight:600" : ""}">${fm(m.difference)}</td></tr>`).join("")}</tbody></table>` : ""}
  <div class="card" style="margin-top:12px;background:#fff"><h3>Known reconciling items</h3>
    <p class="note" style="margin:-6px 0 8px">Differences that management has explained with evidence (e.g. regrouping between MIS lines). Positive = MIS higher than the books.</p>
    ${S.reconItems.length ? `<table class="t"><thead><tr><th>MIS line</th><th class="num">Amount (Rs)</th><th>Explanation</th><th></th></tr></thead><tbody>${S.reconItems.map((r, i) => `<tr><td>${esc(r.mis)}</td><td class="num">${rs0(r.amount)}</td><td>${esc(r.desc)}</td><td><a href="#" data-rcdel="${i}">Remove</a></td></tr>`).join("")}</tbody></table>` : ""}
    <div class="row" style="margin-top:8px"><select id="rcLine">${lines.map(l => `<option>${esc(l)}</option>`).join("")}</select>
      <input type="text" id="rcAmt" placeholder="Amount, e.g. 1000000 or -1000000" style="width:220px"><input type="text" id="rcDesc" placeholder="Explanation and evidence" style="flex:1;min-width:240px">
      <button class="btn primary small" id="rcAdd">Add item</button></div></div>`;
}
function bindRecon(v) {
  const add = v.querySelector("#rcAdd");
  if (add) add.onclick = ev => {
    ev.stopPropagation();
    const amt = parseNum($("#rcAmt").value), desc = $("#rcDesc").value.trim();
    if (amt === null || !desc) { toast("Enter an amount and an explanation"); return; }
    S.reconItems.push({ mis: $("#rcLine").value, amount: amt, desc });
    logEvent("Reconciling item added", `${$("#rcLine").value}: ${rs0(amt)} – ${desc}`);
    runReport("B"); drawTests();
  };
  v.querySelectorAll("[data-rcdel]").forEach(a => a.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); const r = S.reconItems.splice(+a.dataset.rcdel, 1)[0]; logEvent("Reconciling item removed", `${r.mis}: ${rs0(r.amount)}`); runReport("B"); drawTests(); });
  v.querySelectorAll("#rcLine,#rcAmt,#rcDesc").forEach(el => el.onclick = ev => ev.stopPropagation());
}

// ------------------------------------------------------------------ thresholds in Settings
const TH_FIELDS = [
  ["approvalLimit", "Purchase approval limit (Rs)"], ["splitBandPct", "Split test: band below the limit (%)"], ["splitWindowDays", "Split test: window (days)"], ["splitMinCount", "Split test: minimum invoices"],
  ["roundMin", "Round sum: minimum amount (Rs)"], ["roundMultiple", "Round sum: multiple of (Rs)"], ["roundUserMin", "Round sum: report users with at least"],
  ["benfordMinCount", "Benford: minimum entries per account"], ["benfordVendorMinCount", "Benford: minimum invoices per vendor"], ["benfordMadNonconform", "Benford: MAD limit (nonconformity)"],
  ["roundTripWindowDays", "Round-tripping: window (days)"], ["roundTripTolerancePct", "Round-tripping: amount tolerance (%)"], ["writeoffWindowDays", "Write-off before count: window (days)"], ["footingToleranceRs", "Footing tolerance (Rs)"],
  ["cutoffDays", "Cut-off: last days of the year"], ["maxPeriodMonths", "Period: longest allowed (months)"], ["maxMonthsAhead", "Period: latest end after today (months)"], ["ageingFlagDays", "Ageing: report balances older than (days)"], ["paretoSinglePct", "Concentration: one party above (%)"], ["slowDays", "Slow-moving: no issue for (days)"], ["pvClassPct", "Physical verification: class difference (%)"], ["materialityPct", "Materiality: % of revenue"], ["materialityRs", "Materiality: fixed amount (Rs, 0 = use %)"], ["highScore", "Risk score: High priority from"], ["mediumScore", "Risk score: Medium priority from"], ["acScore", "Risk score: escalate to Audit Committee from"], ["postClosingDays", "Books closed: days after period end"], ["staleChequeDays", "Stale cheque after (days)"], ["reconToleranceRs", "MIS / books tolerance (Rs)"]
];
function thresholdsHtml() {
  const t = S.thresholds, days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  return `<div class="card"><div class="row"><h3 style="margin:0">Test thresholds (thresholds.json)</h3><span class="spacer"></span>
    <button class="btn ghost small" id="thDown">Download thresholds.json</button><button class="btn ghost small" id="thUp">Load a thresholds.json</button>
    <button class="btn ghost small" id="thReset">Reset to default</button><input type="file" id="thFile" accept=".json" hidden></div>
    <p class="note">Set these to the client's own limits and calendar. Every run records the values used.</p>
    <div class="grid" style="margin-top:10px">${TH_FIELDS.map(([k, l]) => `<label class="f">${l}<input type="text" data-th="${k}" value="${t[k]}"></label>`).join("")}</div>
    <label class="row" style="margin-top:10px;gap:8px;font-size:13px"><input type="checkbox" id="thEntry" ${t.checkEntryDate ? "checked" : ""}> Also flag entries keyed (entry date) on weekly offs and holidays</label>
    <div class="grid" style="margin-top:12px"><label class="f">Weekly off days<span class="row" style="gap:10px">${days.map((d, i) => `<label style="font-weight:400"><input type="checkbox" data-wk="${i}" ${t.weekendDays.includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</span></label>
      <label class="f">Holidays (one date per line, YYYY-MM-DD)<textarea id="thHol">${t.holidays.join("\n")}</textarea></label></div>
    <div class="row" style="margin-top:10px"><span class="spacer"></span><button class="btn primary small" id="thSave">Save thresholds</button></div></div>`;
}
function bindThresholds() {
  if (!$("#thSave")) return;
  $("#thSave").onclick = () => {
    const t = S.thresholds, changes = [];
    document.querySelectorAll("[data-th]").forEach(i => { const v = parseFloat(i.value); if (!isNaN(v) && v !== t[i.dataset.th]) { changes.push(`${i.dataset.th}: ${t[i.dataset.th]} → ${v}`); t[i.dataset.th] = v; } });
    const wk = [...document.querySelectorAll("[data-wk]")].filter(c => c.checked).map(c => +c.dataset.wk);
    if (wk.join() !== t.weekendDays.join()) { changes.push(`weekly off: ${wk.join(",")}`); t.weekendDays = wk; }
    if ($("#thEntry").checked !== !!t.checkEntryDate) { t.checkEntryDate = $("#thEntry").checked; changes.push(`entry date check: ${t.checkEntryDate}`); }
    const hol = $("#thHol").value.split(/\s+/).map(x => parseDate(x)).filter(Boolean);
    if (hol.join() !== t.holidays.join()) { changes.push(`holidays: ${hol.length}`); t.holidays = hol; }
    if (changes.length) { logEvent("Thresholds changed", changes.join("; ")); S.results = null; toast("Thresholds saved. Run the tests again to apply them."); } else toast("No changes");
    renderSettings();
  };
  $("#thDown").onclick = () => download("thresholds.json", new Blob([JSON.stringify(S.thresholds, null, 2)], { type: "application/json" }));
  $("#thUp").onclick = () => $("#thFile").click();
  $("#thFile").onchange = async ev => { try { const c = JSON.parse(await ev.target.files[0].text()); if (c.approvalLimit === undefined) throw new Error("no approvalLimit"); S.thresholds = c; S.results = null; logEvent("Thresholds loaded", ev.target.files[0].name); renderSettings(); } catch (e) { alert("Not a valid thresholds.json: " + e.message); } ev.target.value = ""; };
  $("#thReset").onclick = () => { S.thresholds = JSON.parse(JSON.stringify(window.AP_THRESHOLDS)); S.results = null; logEvent("Thresholds reset to default"); renderSettings(); };
}
