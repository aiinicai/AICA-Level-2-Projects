/* AuditPrism AI - Engagement milestones (progress from logged events only) and management responses.
   SIA 250 / SIA 260 (planning and supervision evidence), SIA 290 / SIA 310 (management responses). */
"use strict";

S.responses = S.responses || {}; S.msTargets = S.msTargets || {};
const MS = [
  { id: "setup", label: "Engagement set up", sia: "SIA 110, SIA 120", w: 5, go: "setup" },
  { id: "files", label: "Files received", sia: "SIA 230", w: 5, go: "files" },
  { id: "data", label: "Data prepared", sia: "SIA 230, SIA 240", w: 15, go: "mapping" },
  { id: "tests", label: "Tests run", sia: "SIA 240", w: 10, go: "tests" },
  { id: "review", label: "Red flags reviewed", sia: "SIA 260, SIA 280", w: 25, go: "reportD" },
  { id: "resp", label: "Management responses", sia: "SIA 290, SIA 310", w: 20, go: "reportD" },
  { id: "signoff", label: "Review & sign-off", sia: "SIA 260, QSIA 1", w: 10, go: "reports" },
  { id: "final", label: "Final reports issued", sia: "SIA 310", w: 10, go: "reports" },
];
const lastLog = re => { for (let i = S.log.length - 1; i >= 0; i--) if (re.test(S.log[i].event)) return S.log[i]; return null; };
const firstLog = re => S.log.find(e => re.test(e.event)) || null;
function respItems() { const D = S.results && S.results.D; return D ? D.all.filter(x => !x.explained && !x.f.restricted && x.recipients.includes("Department head")) : []; }
function milestones() {
  const out = [], D = S.results && S.results.A ? (S.results.D || (typeof buildReportD === "function" ? buildReportD() : null)) : null;
  const used = typeof usedFiles === "function" ? usedFiles() : [];
  const st = (id, frac, ev, note) => out.push({ ...MS.find(m => m.id === id), frac: Math.max(0, Math.min(1, frac)), done: frac >= 1, date: frac >= 1 && ev ? ev.time : null, note: note || "" });
  st("setup", S.eng.confirmed && S.eng.created ? 1 : 0, lastLog(/^Engagement (created|updated)/));
  st("files", S.files.length ? 1 : 0, firstLog(/^Files (added|replaced)/), S.files.length ? `${S.files.length} file(s)` : "");
  const conf = used.filter(f => f.prep && f.prep.confirmed).length;
  st("data", used.length ? conf / used.length : 0, lastLog(/^Mappings confirmed|^Data prepared/), used.length ? `${conf} of ${used.length} confirmed` : "");
  const fresh = S.results && S.results.A && S.results.prepVersion === S.prepVersion;
  st("tests", fresh ? 1 : 0, fresh ? { time: S.results.A.ran } : null);
  const all = D ? D.all : [], rev = all.filter(x => x.status !== "Open").length;
  st("review", all.length ? rev / all.length : (fresh ? 1 : 0), lastLog(/^Finding reviewed|^Bulk review/), all.length ? `${rev} of ${all.length}` : "");
  const ri = respItems(), done = ri.filter(x => (S.responses[x.f.key] || {}).response).length;
  st("resp", ri.length ? done / ri.length : (fresh ? 1 : 0), lastLog(/^Management response/), ri.length ? `${done} of ${ri.length}` : "");
  const so = typeof signoffChecks === "function" && S.results && S.results.A ? signoffChecks() : [];
  st("signoff", so.length && so.every(c => c.ok) && S.signoff.reviewDate ? 1 : so.filter(c => c.ok).length / Math.max(1, so.length + 1), lastLog(/^Review date set|^Reports issued as FINAL/));
  st("final", typeof pdfIsFinal === "function" && S.results && S.results.A && pdfIsFinal() ? 1 : 0, lastLog(/^Reports issued as FINAL/));
  return out;
}
const msPercent = ms => Math.round(ms.reduce((a, m) => a + m.w * m.frac, 0) / ms.reduce((a, m) => a + m.w, 0) * 100);
function renderStrip() {
  const el = $("#msStrip"); if (!el) return;
  let ms; try { ms = milestones(); } catch (e) { return; }
  const today = new Date().toISOString().slice(0, 10), pct = msPercent(ms);
  el.innerHTML = `<div class="ms">${ms.map(m => { const tgt = S.msTargets[m.id], late = !m.done && tgt && tgt < today, lateDays = late ? daysBetween(tgt, today) : 0;
    return `<a href="#" class="msi ${m.done ? "done" : m.frac > 0 ? "part" : ""} ${late ? "late" : ""}" data-ms="${m.go}" title="${esc(m.label)} (${m.sia})${tgt ? " · target " + fmtDate(tgt) : ""}">
      <span class="dot">${m.done ? "✓" : m.frac > 0 ? Math.round(m.frac * 100) + "%" : ""}</span><span class="lb">${esc(m.label)}</span>
      <span class="sub">${m.done ? fmtDate(m.date) : late ? `${lateDays} day(s) overdue` : esc(m.note || (tgt ? "target " + fmtDate(tgt) : ""))}</span></a>`; }).join("")}
    <span class="pct" title="Weighted: ${MS.map(m => m.label + " " + m.w + "%").join(", ")}">${pct}%<small>complete</small></span></div>`;
  el.querySelectorAll("[data-ms]").forEach(a => a.onclick = ev => { ev.preventDefault(); const g = a.dataset.ms; if (g === "reportD") { curReport = "D"; show("tests"); } else show(g); });
}
function targetsCardHtml() {
  return `<div class="card"><h3>Milestone target dates (optional)</h3><p class="note" style="margin:-6px 0 8px">Planned dates for each milestone. A milestone not reached by its date shows as overdue in the progress strip; planned against actual dates are printed in the Use of Tools Memorandum and Report D.</p>
    <div class="row" style="gap:10px;flex-wrap:wrap">${MS.map(m => `<div class="f"><span>${esc(m.label)}</span>${periodPicker("mst_" + m.id, S.msTargets[m.id] || "")}</div>`).join("")}</div></div>`;
}
function bindTargets(v) { MS.forEach(m => bindDateField("mst_" + m.id, val => { S.msTargets[m.id] = val; if (S.signoff && S.signoff.msAuto) S.signoff.msAuto = S.signoff.msAuto.filter(x => x !== m.id); logEvent("Milestone target set", `${m.label}: ${val ? fmtDate(val) : "cleared"}`); renderStrip(); })); }
// milestones with no planned date when the reports are issued as FINAL (the actual date is used and marked as such)
const msAuto = id => !!(S.signoff && (S.signoff.msAuto || []).includes(id)) && !S.msTargets[id];
const blankTargets = () => MS.filter(m => !S.msTargets[m.id]);
function timelineRows() { return milestones().map(m => [m.label, m.sia, S.msTargets[m.id] ? fmtDate(S.msTargets[m.id]) : msAuto(m.id) ? "Not set (actual date used)" : "", m.done ? fmtDate(m.date) : `${Math.round(m.frac * 100)}%`, m.done && S.msTargets[m.id] && m.date && m.date.slice(0, 10) > S.msTargets[m.id] ? `${daysBetween(S.msTargets[m.id], m.date.slice(0, 10))} day(s) late` : ""]); }

// ---------------------------------------------------------------- management responses (Report D tab)
const RESP_STATUS = ["", "Accepted – action planned", "Accepted – already implemented", "Not accepted – reasons given"];
function responsesCardHtml() {
  const items = respItems(); if (!items.length) return "";
  const done = items.filter(x => (S.responses[x.f.key] || {}).response).length;
  return `<div class="card" style="padding:0"><div class="row" style="padding:14px 16px 0"><h3 style="margin:0">Management responses (${done} of ${items.length})</h3><span class="spacer"></span><span class="note">Record each department's response from the returned action reports (SIA 290, SIA 310)</span></div>
  <table class="t"><thead><tr><th>Ref</th><th>Red flag</th><th>Area</th><th>Response</th><th>Root cause</th><th>Action owner</th><th>Target date</th><th>Status</th></tr></thead><tbody>
  ${items.map((x, ix) => { const r = S.responses[x.f.key] || {}; return `<tr><td class="note">${x.ref}</td><td style="max-width:280px">${esc(x.f.title)}</td><td class="note">${esc(x.f.dept)}</td>
    <td><textarea data-rsp="${esc(x.f.key)}" data-k="response" rows="2" style="min-width:220px">${esc(r.response || "")}</textarea></td>
    <td><input type="text" data-rsp="${esc(x.f.key)}" data-k="rootCause" value="${esc(r.rootCause || "")}" style="width:150px" placeholder="e.g. no three-way match in ERP"></td>
    <td><input type="text" data-rsp="${esc(x.f.key)}" data-k="owner" value="${esc(r.owner || "")}" style="width:120px"></td>
    <td>${periodPicker("rspT" + ix, r.target || "")}</td>
    <td><select data-rsp="${esc(x.f.key)}" data-k="status">${RESP_STATUS.map(o => `<option ${r.status === o ? "selected" : ""}>${o}</option>`).join("")}</select></td></tr>`; }).join("")}
  </tbody></table></div>`;
}
function bindResponses(v) {
  v.querySelectorAll("[data-rsp]").forEach(el => el.onchange = () => {
    const k = el.dataset.rsp, r = S.responses[k] = S.responses[k] || {}; r[el.dataset.k] = el.value; r.time = nowIso();
    logEvent("Management response recorded", `${k}: ${el.dataset.k} = ${String(el.value).slice(0, 120)}`); renderStrip();
  });
  respItems().forEach((x, ix) => bindDateField("rspT" + ix, val => { const r = S.responses[x.f.key] = S.responses[x.f.key] || {}; r.target = val; r.time = nowIso();
    logEvent("Management response recorded", `${x.f.key}: target = ${val ? fmtDate(val) : "cleared"}`); renderStrip(); }));
}
