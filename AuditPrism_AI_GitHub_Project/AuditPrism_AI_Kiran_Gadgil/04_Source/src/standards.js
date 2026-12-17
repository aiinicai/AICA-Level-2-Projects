/* AuditPrism AI - Standards layer (ICAI Compendium of Standards on Internal Audit, February 2026),
   test metadata (standards, laws, business cycle, nature), the forensic boundary, dates, the
   tamper-evident run log and the validation scorecard. */
"use strict";

const SIA_COMPENDIUM = "ICAI Compendium of Standards on Internal Audit, February 2026 (P4125, Revised)";
const SIA_STATUS = "Recommendatory from 1 April 2026; to become mandatory in a phased manner from dates notified by the ICAI Council.";
const BOUNDARY_TEXT = "AuditPrism helps the internal auditor identify and report red flags under SIA 280. It does not carry out forensic investigations, which the Standard does not require of the internal auditor (para 1.3). Suspected fraud is reported promptly to senior management and, where needed, the Audit Committee (para 4.4(a)), who may decide to appoint a forensic specialist under ICAI's Forensic Accounting and Investigation Standards."; // BOUNDARY
const REDFLAG_TEXT = "Red flags produced by the analytics are not conclusions. Only those the internal auditor has confirmed with documents and management explanations are reported as observations.";
const PROCESSING_TEXT = "All processing was done on the internal auditor's computer. No data was sent to any online service, including online AI services. Risk scores are rule-based and explainable, and the machine-learning anomaly score (Report C) was calculated offline on the same computer.";

const STANDARDS = [
  { id: "QSIA 1", title: "Internal Audit Quality Aspects", paras: "4.1 (last sentence: supervision by the CIA / Engagement Partner), 4.5(a) (a standardised file for the quality assessment of documentation)", support: "A reviewer must be named (if it is the preparer, the reports say \"self-review\"); reports stay DRAFT until the review checks pass; FINAL is issued under the Chief Internal Auditor / Engagement Partner's name; planning, execution and reporting are documented in one saved file.", where: "PDF reports: review and sign-off; saved session", outside: "The quality assurance and improvement programme, self-assessments, training, retention policy and ethics (paras 4.2-4.4, 4.6, 4.7) are the firm's own processes." },
  { id: "QSIA 2", title: "Peer Review and Third-Party Assessment", support: null, why: "Peer review of the internal audit function is outside the scope of an engagement tool." },
  { id: "SIA 110", title: "Basic Principles of Internal Audit", paras: "4.1 (independence), 4.4 (confidentiality), 4.7 (system and process focus: management's root cause is recorded), 4.12 (deploying technology)", support: "Independence and objectivity confirmed before work starts; data is processed only on the auditor's computer and team work packs are encrypted; management's root cause is recorded for each red flag; analytics run over full populations.", where: "Engagement, Team, management responses", outside: "Integrity, due professional care, competence and ethical behaviour (paras 4.2, 4.3, 4.5, 4.6) are personal to the internal auditor; the auditor's own root cause analysis and assessment of system controls (para 4.7) are outside the tool." },
  { id: "SIA 120", title: "Terms of Internal Audit Engagement", paras: "4.2 (engagement letter), 4.5 (time limits for reporting)", support: "Engagement reference, period, objectives and areas in scope are recorded (or read from the engagement letter) and printed on the reports; the fieldwork completion date is recorded so the reporting period agreed in writing can be monitored; a warning is shown beyond 30 days (SIA 310 para 4.5(a)).", where: "Engagement, PDF reports: sign-off", outside: "The internal audit charter, the list of deliverables and the level of assurance (paras 4.1, 4.3, 4.4) are agreed outside the tool." },
  { id: "SIA 130", title: "Managing the Internal Audit Function", paras: "4.3 (use of technology), 4.5 (monitoring progress)", support: "Data analytics and machine learning are applied to full populations; planned milestone dates are compared with actual dates and shown as progress; in team mode, areas are allocated and progress is tracked per team member.", where: "Progress strip, Team, Engagement timeline", outside: "The internal audit process manual, resource planning, training and the quality assurance programme of the function (paras 4.1, 4.2, 4.4, 4.6)." },
  { id: "SIA 140", title: "Internal Controls", support: null, why: "The tool analyses transactions; it does not evaluate the design, adequacy or operating effectiveness of internal controls and gives no assurance on them." },
  { id: "SIA 150", title: "Risk Management", support: null, why: "The tool ranks its own red flags by risk; it does not evaluate the entity's risk management framework and gives no assurance on it." },
  { id: "SIA 160", title: "Compliance with Laws and Regulations", paras: "6.4(a), 6.4(d) (laws tested and limitations listed), 6.5 (related party transactions), 6.8 (boundaries)", support: "Compliance red flags for the named provisions only (GST, GSTR-2B, MSME payments, s.188 related parties, stock valuation and physical verification); the reports list the provisions tested and those not tested; no compliance opinion is given; no tax or penalty is computed, and MSMED Act interest is shown only as an approximate indicator.", where: "Reports A, B and C; compliance coverage statement", outside: "Auditing the compliance framework and giving assurance on it (paras 6.1-6.3)." },
  { id: "SIA 210", title: "Knowledge of the Entity and its Environment", paras: "4.3(a), 4.3(d) (applying knowledge, including earlier audit reports, to focus the audit and recognise unusual items), 4.4 (documenting it)", support: "Earlier audit reports of any type are read and their observations kept in a register; stratification, Pareto concentration, ageing and monthly trends show where the money and the unusual items are; the results are kept in Report C and the register.", where: "Report C, Prior reports & observations", outside: "Preliminary knowledge before accepting the engagement, and acquiring detailed knowledge of the entity's business, ownership, strategy, industry and regulatory framework (paras 4.1, 4.2)." },
  { id: "SIA 220", title: "Internal Audit Planning", support: null, why: "The standard governs the internal audit plan of the function (audit universe, risk assessment, approval by the Audit Committee); the tool works within one engagement only." },
  { id: "SIA 230", title: "Internal Audit Evidence", paras: "4.1 (performing procedures), 4.2 (sampling and analytical procedures), 4.3 (evidence and documentation)", support: "Analytical procedures on full populations, re-performed reconciliations, third-party confirmations and certificates, reproducible samples and SHA-256 fingerprints of every source file; the team's own observations from walkthroughs, inspection and inquiry are recorded with how they were found.", where: "Reports B and C, Files received, Auditor's observations", outside: "Physical verification, inquiry and inspection of original documents are performed by the auditor." },
  { id: "SIA 240", title: "Use of Tools", paras: "4.1 (planning the use of the tool, in the Use of Tools Memorandum), 4.2 (validation), 4.4 (data security), 4.5 (documentation), 4.6 (professional judgement)", support: "Validated against data with known outcomes and control totals; runs offline with no upload; configuration, inputs and limitations are documented in the Use of Tools Memorandum; every red flag needs the auditor's review decision and reason.", where: "Whole tool, Use of Tools Memorandum, Standards page", outside: "Competency and training of users and the periodic review of the tool (paras 4.3, 4.7)." },
  { id: "SIA 250", title: "Internal Audit Documentation", paras: "4.2 (content and sufficiency), 4.4 (changes after completion: when and by whom made, through the run log; their review is the auditor's)", support: "Each red flag records its source rows, the review decision, the reason, the date and the auditor's note; source files are fingerprinted; each change is recorded in the run log with its time and the name of the person using this copy (the preparer, or the team member), and the log entries are hash-chained so an altered entry is detectable; the Excel annexure and saved session form the working file.", where: "Files, Run log, downloads", outside: "Assembly of the final file within 60 days and retention for at least seven years (para 4.4) are the auditor's responsibility." },
  { id: "SIA 260", title: "Review and Supervision of Audit Assignments", paras: "4.3 (review and supervision recorded in the workpapers)", support: "Review status and reason for every red flag; bulk reviews are logged; sign-off checks (reviewer, mappings, open high-priority items, partner, conformance) must pass before FINAL.", where: "Tests & reports, Report D, PDF reports", outside: "On-the-job supervision and direction of the team, and the written process for review and supervision (paras 4.1, 4.2, 4.4)." },
  { id: "SIA 270", title: "Experts and Third-Party Engagement", paras: "4.2 (independence), 4.3 (qualifications), 4.5 (evaluating the work)", support: "Where the internal auditor engages an expert: independence, qualifications, the evaluation of the work and the reliance decision are recorded, and the expert's report is tested against the books (example: gratuity actuarial valuation). A report of management's own expert is evaluated as evidence under SIA 230.", where: "Report B: expert report test", outside: "The decision to use an expert, defining the expert's scope of work, and whether the report refers to the expert (paras 4.1, 4.4, 4.6)." },
  { id: "SIA 280", title: "Irregularities and Fraud", paras: "4.3 (analytical procedures, data analysis, review of high-risk transactions), 4.4(a), 4.4(c) (prompt, factual, quantified reporting)", support: "Report A: irregularities and fraud risk indicators by business cycle, worded as red flags and never as conclusions; high-risk matters are escalated to the Audit Committee with amounts and source rows.", where: "Report A, Report D", outside: "Evaluating the fraud risk management framework and fraud risk assessment (para 4.2); the Standard does not require forensic work (SIA 280 para 1.3)." },
  { id: "SIA 290", title: "Communication with Management and Those Charged with Governance", paras: "4.3 (modes and channels), 4.5 with A5(e) (essential information, including the status of prior audit issues)", support: "Restricted matters and escalations are routed to the Audit Committee; a distribution matrix shows who receives which report; management responses and action plans are recorded; the status of earlier audit observations, as recorded by the auditor, is reported, and red flags of the same type of issue are marked as repeats.", where: "Report D, PDF reports", outside: "Meetings and discussions with management and the Audit Committee." },
  { id: "SIA 310", title: "Presentation and Communication of Internal Audit Report", paras: "4.2 (structure and minimum content), A2 (VI: status for follow-up reports), 4.5(a) (issue within 30 days of fieldwork), 4.5(b) and 4.5(d) (confidentiality, record of circulation), 4.6 (conformance statement)", support: "Consolidated report with title and reference, addressee, executive summary, objectives and scope, criteria, observations rated by significance with root cause and risk implication, management responses, conclusion, limitations, date and signature; status of earlier audit observations as recorded by the auditor; limitations encountered and other matters entered by the auditor; separate Board and management versions; fieldwork and draft-circulation dates with a warning beyond 30 days; conformance statement chosen by the reviewer.", where: "PDF reports", outside: "The auditor's judgement on tone, content and the conclusion." },
  { id: "SIA 320", title: "Issuing Assurance Reports", support: null, why: "The tool does not issue assurance reports or opinions." },
  { id: "SIA 330", title: "Special Purpose Reports", support: null, why: "Special purpose reports are outside the tool." },
];
// AuditPrism analyses transactions; it does not audit internal controls or risk management (SIA 140, SIA 150 not addressed)
const CONTROLS_TEXT = "AuditPrism analyses transactions to identify red flags. It does not evaluate the design, adequacy or operating effectiveness of internal controls or the entity's risk management framework, and gives no assurance or opinion on internal controls, internal financial controls or risk management (SIA 140, SIA 150). Where a red flag suggests a control weakness, this is recorded as the root cause in management's response.";
const STD_CLAIM = "Using AuditPrism does not by itself make an engagement compliant with any standard.";
const SIA_IDS = STANDARDS.map(s => s.id);
const standardsCount = () => ({ sia: STANDARDS.filter(s => s.id.startsWith("SIA") && s.support).length, siaTotal: STANDARDS.filter(s => s.id.startsWith("SIA")).length, qsia: STANDARDS.filter(s => s.id.startsWith("QSIA") && s.support).map(s => s.id) });

const CYCLES = ["Procure-to-Pay", "Order-to-Cash", "Inventory", "Treasury", "Record-to-Report"];
const IRR = "Irregularity", FRI = "Fraud risk indicator";
// standards, laws, business cycle and (Report A) nature of each test
const TEST_META = {
  "A-BEN": { sia: ["SIA 280", "SIA 240"], cycle: "Record-to-Report", nature: IRR },
  "A-DUP": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: IRR },
  "A-RND": { sia: ["SIA 280", "SIA 230"], cycle: "Record-to-Report", nature: FRI },
  "A-SPL": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: IRR },
  "A-WKD": { sia: ["SIA 280", "SIA 230"], cycle: "Record-to-Report", nature: IRR },
  "A-VEN": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: FRI },
  "A-RPT": { sia: ["SIA 280", "SIA 160"], laws: "Companies Act 2013 s.188; AS 18 / Ind AS 24", cycle: "Procure-to-Pay", nature: FRI },
  "A-RTP": { sia: ["SIA 280", "SIA 230"], cycle: "Treasury", nature: FRI },
  "A-GRN": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: IRR },
  "A-NEG": { sia: ["SIA 280", "SIA 230"], cycle: "Inventory", nature: IRR },
  "A-WOF": { sia: ["SIA 280", "SIA 230"], cycle: "Inventory", nature: FRI },
  "A-TOT": { sia: ["SIA 280", "SIA 230"], cycle: "Record-to-Report", nature: FRI },
  "B-CHN": { sia: ["SIA 230", "SIA 280"], cycle: "Record-to-Report" },
  "B-CUT": { sia: ["SIA 230", "SIA 280"], cycle: "Order-to-Cash" },
  "B-PCE": { sia: ["SIA 280", "SIA 230"], cycle: "Record-to-Report" },
  "B-REG": { sia: ["SIA 230"], cycle: "Procure-to-Pay" },
  "B-SUS": { sia: ["SIA 230"], cycle: "Record-to-Report" },
  "B-SGN": { sia: ["SIA 230"], cycle: "Record-to-Report" },
  "B-STK": { sia: ["SIA 230"], cycle: "Inventory" },
  "B-BRS": { sia: ["SIA 230"], cycle: "Treasury" },
  "B-CRT": { sia: ["SIA 230"], cycle: "Treasury" },
  "B-CNF": { sia: ["SIA 230"], cycle: "Record-to-Report" },
  "C-STR": { sia: ["SIA 230", "SIA 240"], cycle: "Record-to-Report" },
  "C-PAR": { sia: ["SIA 210", "SIA 230"], cycle: "Procure-to-Pay" },
  "C-AGE": { sia: ["SIA 230", "SIA 210"], cycle: "Record-to-Report" },
  "C-TRD": { sia: ["SIA 210", "SIA 240"], cycle: "Record-to-Report" },
  "C-SLO": { sia: ["SIA 230", "SIA 160"], laws: "AS 2 / Ind AS 2 (net realisable value)", cycle: "Inventory" },
  "C-PV": { sia: ["SIA 230", "SIA 160"], laws: "CARO 2020 clause 3(ii)(a)", cycle: "Inventory" },
  "C-SMP": { sia: ["SIA 230", "SIA 240"], cycle: "Record-to-Report" },
};
// Income-tax Act references follow the engagement period: the 1961 Act up to 31-Mar-2026, the Income-tax Act, 2025 from 1-Apr-2026
// (mapping per ICAI publication "Income Tax Act, 2025 ... Tabular Mapping vis-a-vis Income-tax Act, 1961", May 2026).
const ITA_MAP = { "43B(h)": "37(2)(g)", "40A(3)": "36", "194C": "393(1)", "194J": "393(1)" };
function itRef(old) {
  const e = S.eng, cut = "2026-04-01", a = `Income-tax Act, 1961 s.${old}`, b = `Income-tax Act, 2025 s.${ITA_MAP[old] || "(corresponding provision)"}`;
  if (!e.periodFrom || !e.periodTo || e.periodTo < cut) return a; if (e.periodFrom >= cut) return b; return `${a} (up to 31-Mar-2026); ${b} (from 1-Apr-2026)`;
}
// Compliance coverage statement (SIA 160): which laws the tool tests, and which it does not
const NOT_COVERED = ["Income-tax Act beyond the MSME payment rule: TDS/TCS, cash payment limits, tax audit and other provisions",
  "Maharashtra State Tax on Professions, Trades, Callings and Employments Act, 1975 (profession tax) and other state levies",
  "Labour and employment laws: provident fund, ESI, the Payment of Gratuity Act (the gratuity test covers only the accounting provision and the actuary's work), bonus, minimum wages, contract labour, and the Labour Codes where applicable",
  "Companies Act, 2013 beyond related-party (s.188) checks, including the audit-trail requirement of the Companies (Accounts) Rules (the back-dated entries test uses entry dates but does not test that rule); SEBI requirements",
  "FEMA, customs and foreign trade (export realisation, import payments)", "Environmental, factory, shops and establishments and other industry-specific laws"];
function coveredLaws() {
  const run = typeof allResults === "function" && S.results && S.results.A ? new Set(allResults().flatMap(R => R.tests || []).filter(t => t.status === "Performed").map(t => t.id)) : null;
  const seen = new Map(); Object.entries(TEST_META).forEach(([id, m]) => { if (m.laws && (!run || run.has(id))) seen.set(m.laws, (seen.get(m.laws) || []).concat(id)); }); return [...seen.entries()];
}
function complianceInScope() { const sc = S.eng.scopes || []; return sc.includes("compliance") || sc.includes("full"); }
function complianceStatement() {
  if (!complianceInScope()) return `Statutory compliance was not in the scope of this engagement, so the compliance tests (GST, GSTR-2B, MSME payments) were not performed. Compliance points that arise within the processes audited (${coveredLaws().map(([l]) => l).join("; ") || "none"}) are reported under those processes. This is not a compliance audit or opinion. Not tested: ${NOT_COVERED.join("; ")}.`;
  const c = coveredLaws();
  return `Compliance coverage: the analytics test only the following provisions: ${c.map(([l]) => l).join("; ") || "none in this run"}. They are compliance red flags for management, not a compliance audit or opinion; the tool does not compute tax or penalties, and MSMED Act interest is shown only as an approximate indicator. Not tested: ${NOT_COVERED.join("; ")}.`;
}
function refText(id) { const m = TEST_META[id]; if (!m) return ""; return m.sia.join(", ") + (m.laws ? " · " + m.laws : ""); }
function testsForStandard(sid) { return [...(typeof TESTS_A !== "undefined" ? TESTS_A : []), ...(typeof TESTS_B !== "undefined" ? TESTS_B : []), ...(typeof TESTS_C !== "undefined" ? TESTS_C : [])].filter(t => (TEST_META[t.id] || { sia: [] }).sia.includes(sid)); }
(function applyMeta() {
  [typeof TESTS_A !== "undefined" ? TESTS_A : [], typeof TESTS_B !== "undefined" ? TESTS_B : [], typeof TESTS_C !== "undefined" ? TESTS_C : []].forEach(list => list.forEach(t => {
    const m = TEST_META[t.id] || { sia: [] }; t.refs = refText(t.id); t.cycle = m.cycle || ""; t.nature = m.nature || "";
  }));
  if (typeof TESTS_A !== "undefined") TESTS_A.sort((a, b) => CYCLES.indexOf(a.cycle) - CYCLES.indexOf(b.cycle)); // stable: keeps order within a cycle
})();

// ---------------------------------------------------------------- dates: DD-MMM-YYYY everywhere
const MONS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function fmtDate(d) { if (!d) return ""; const x = d instanceof Date ? d : new Date(String(d).length === 10 ? d + "T00:00:00" : d); return isNaN(x) ? String(d) : `${String(x.getDate()).padStart(2, "0")}-${MONS[x.getMonth()]}-${x.getFullYear()}`; }
const DATE_TEXT_RE = /\b(\d{2})-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-(\d{4})\b/g;
const textDateToIso = (d, m, y) => `${y}-${String(MONS.indexOf(m) + 1).padStart(2, "0")}-${d}`;
// Excel downloads: ISO date strings become real Excel dates shown as dd-mmm-yyyy
(function patchSheets() {
  if (typeof XLSX === "undefined") return;
  const orig = XLSX.utils.aoa_to_sheet;
  XLSX.utils.aoa_to_sheet = function (aoa, opts) {
    const ws = orig.call(this, aoa, opts);
    for (const k of Object.keys(ws)) {
      if (k[0] === "!") continue; const c = ws[k];
      if (c.t === "s" && /^\d{4}-\d{2}-\d{2}$/.test(c.v)) { const [y, m, d] = c.v.split("-").map(Number); c.t = "n"; c.v = (Date.UTC(y, m - 1, d) - Date.UTC(1899, 11, 30)) / 86400000; c.z = "dd-mmm-yyyy"; delete c.w; }
    }
    return ws;
  };
})();

// ---------------------------------------------------------------- tamper-evident run log (hash chain)
const utf8 = s => new TextEncoder().encode(s);
function logEntryHash(e, prev) { return sha256js(utf8([prev || "", e.time, e.event, e.detail].concat(e.by !== undefined ? [e.by] : []).join("|"))); }
function chainLogEntry(e) { const prev = S.log.length ? S.log[S.log.length - 1].hash : "GENESIS"; e.prev = prev; e.hash = logEntryHash(e, prev); return e; }
function verifyLog(log = S.log) {
  let prev = "GENESIS", unchained = 0;
  for (let i = 0; i < log.length; i++) {
    const e = log[i];
    if (!e.hash) { unchained++; prev = null; continue; } // entries from sessions saved before the chain existed
    if (prev !== null && e.prev !== prev) return { ok: false, at: i, n: log.length };
    if (logEntryHash(e, e.prev) !== e.hash) return { ok: false, at: i, n: log.length };
    prev = e.hash;
  }
  return { ok: true, n: log.length, unchained };
}

// ---------------------------------------------------------------- review status (shared by every screen)
function setFindingStatus(key, val, reason) {
  S.findingStatus[key] = { status: val, reason: reason || "", by: S.eng.reviewedBy || S.eng.preparedBy, time: nowIso() };
  const f = allResults().flatMap(r => r.tests || []).flatMap(t => t.findings).find(x => x.key === key);
  logEvent("Finding reviewed", `${f ? f.title : key}: ${val}${reason ? " – " + reason : ""}`);
}
function askStatus(key, val, current) {
  if (val === "Open") return { ok: true, reason: "" };
  const reason = prompt(`Reason / evidence for "${val}":`, current || "");
  if (reason === null || !reason.trim()) { toast("Status not changed: a reason is needed to move a red flag out of Open."); return { ok: false }; }
  return { ok: true, reason: reason.trim() };
}

function bulkAgree(keys, where, redraw) {
  if (!keys.length) return;
  if (!confirm(`Mark ${keys.length} open red flag(s) in ${where} as "${FSTATUS.internal[1]}"?\n\nUse this only after you have reviewed them: each will carry the same reason, and the bulk action is recorded in the run log (SIA 260).`)) return;
  const a = askStatus("", FSTATUS.internal[1], "Reviewed – agreed to be reported"); if (!a.ok) return;
  keys.forEach(k => setFindingStatus(k, FSTATUS.internal[1], a.reason)); logEvent("Bulk review", `${keys.length} red flag(s) in ${where} marked "${FSTATUS.internal[1]}" – ${a.reason}`);
  if (typeof buildReportD === "function") buildReportD(); toast(`${keys.length} red flag(s) marked Agreed`); redraw();
}

// ---------------------------------------------------------------- validation scorecard (filled in by build.py from tests/validate.py)
const VALIDATION = /*VALIDATION*/null;

function standardsBanner() {
  const c = standardsCount();
  return `<div class="card stdbanner"><div class="row" style="gap:10px;align-items:flex-start"><div style="flex:1;min-width:0">
    <b>Mapped to the Standards on Internal Audit</b> <span class="note">· Compendium February 2026</span>
    <div style="margin:4px 0 8px">Helps the internal auditor apply specific requirements of <b>${c.sia} of ${c.siaTotal} SIAs</b> and <b>${c.qsia.join(", ")}</b>; the paragraphs are listed under "How each standard is supported". ${esc(SIA_STATUS)}</div>
    <div class="chips">${STANDARDS.map(s => `<a href="#" class="chip ${s.support ? "on" : "off"}" data-std="${s.id}" title="${esc(s.title)}${s.support ? " – paras " + esc(s.paras) : " – not addressed: " + esc(s.why || "")}">${s.id}</a>`).join("")}</div></div>
    <button class="btn ghost small" data-go="standards">How each standard is supported</button></div></div>`;
}
function bindBanner(v) {
  v.querySelectorAll("[data-std],[data-go='standards']").forEach(a => a.onclick = ev => { ev.preventDefault(); stdFocus = a.dataset.std || null; show("standards"); });
}
let stdFocus = null;
function renderStandards() {
  const v = $("#view-standards"), c = standardsCount();
  v.innerHTML = `<h2>Standards</h2>
  <p class="lead">AuditPrism is built for internal audit only and anchored in the ${esc(SIA_COMPENDIUM)}. ${esc(SIA_STATUS)}</p>
  <div class="stats"><div class="stat"><div class="n">${c.sia} / ${c.siaTotal}</div><div class="l">SIAs helped with (specific paragraphs)</div></div><div class="stat"><div class="n">${c.qsia.length} / 2</div><div class="l">Quality standards helped with</div></div>
    <div class="stat"><div class="n">${Object.keys(TEST_META).length}</div><div class="l">Analytics tests mapped</div></div>
    ${VALIDATION ? `<div class="stat"><div class="n" style="color:var(--green)">${VALIDATION.detected} / ${VALIDATION.planted}</div><div class="l">Planted anomalies detected in validation (SIA 240)</div></div>` : ""}</div>
  <div class="card" style="padding:0"><table class="t"><thead><tr><th>Standard</th><th>Title</th><th>Paragraphs helped with</th><th>How AuditPrism helps</th><th>Outside the tool</th><th>Tests</th></tr></thead><tbody>
  ${STANDARDS.map(s => { const ts = testsForStandard(s.id); return `<tr id="std-${s.id.replace(" ", "")}" ${stdFocus === s.id ? 'style="background:#fff8e6"' : ""}><td><b>${s.id}</b></td><td>${esc(s.title)}</td>
    ${s.support ? `<td>${esc(s.paras)}</td><td>${esc(s.support)}<div class="note">${esc(s.where)}</div></td><td class="note">${esc(s.outside)}</td>` : `<td><span class="pill n">Not addressed</span></td><td colspan="2" class="note">${esc(s.why || "")}</td>`}
    <td class="note">${ts.map(t => t.id).join(", ")}</td></tr>`; }).join("")}
  </tbody></table></div>
  <div class="card"><h3>Internal controls and risk management: not audited</h3><p style="line-height:1.6">${esc(CONTROLS_TEXT)}</p></div>
  <div class="card"><h3>Compliance coverage (SIA 160)</h3>
    <p class="note" style="font-size:13px;margin-bottom:6px"><b>Tested</b> (only these provisions; red flags for management, not a compliance audit or opinion; no tax or penalty is computed, and MSMED Act interest is only an approximate indicator):</p>
    <ul style="margin:0 0 8px 18px;line-height:1.6">${coveredLaws().map(([l, ids]) => `<li>${esc(l)} <span class="note">(${ids.join(", ")})</span></li>`).join("")}</ul>
    <p class="note" style="font-size:13px;margin-bottom:6px"><b>Not tested</b> by this tool:</p><ul style="margin:0 0 0 18px;line-height:1.6">${NOT_COVERED.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
  <div class="card"><h3>Boundary: internal audit, not a forensic engagement</h3><p style="line-height:1.6">${esc(BOUNDARY_TEXT)}</p>
    <p class="note">SIA 280 para 1.3 states that the Standard does not require the internal auditor to perform forensic investigations or criminal examinations. AuditPrism therefore does not scan emails or messages, profile individuals, decide intent, trace funds outside the entity or examine documents for forgery.</p></div>
  ${validationCard()}
  <p class="note">${esc(STD_CLAIM)} Professional judgement remains with the internal auditor (SIA 240 para 4.6).</p>`;
  if (stdFocus) { const r = $("#std-" + stdFocus.replace(" ", "")); if (r) r.scrollIntoView({ block: "center" }); }
}
function validationCard() {
  if (!VALIDATION) return `<div class="card"><h3>Validation of this version (SIA 240 para 4.2)</h3><p class="note">No validation results are bundled with this build.</p></div>`;
  const V = VALIDATION, n = V.other - V.otherExpected;
  return `<div class="card" style="padding:0"><h3 style="padding:14px 16px 0">Validation of this version (done before release, on synthetic test data; SIA 240 para 4.2 and A2(b))</h3>
    <p style="padding:0 16px;margin:6px 0"><b>These are not results for your engagement.</b> Your results appear on the Tests &amp; reports page after you load data.</p>
    <p class="note" style="padding:0 16px">Run on ${esc(V.date)} with build ${esc(V.version)} on the synthetic data set "${esc(V.dataset)}", which has ${V.planted} planted anomalies and an answer key. Found: <b>${V.detected} of ${V.planted}</b>. Other red flags raised: ${V.other}. Of these, ${V.otherExpected} are explainable: expected items listed in the answer key, side effects of a planted anomaly, or effects of the automated run (for example, the expert evaluation left blank). ${n === 1 ? "The other 1 is a statistical flag" : `The other ${n} are statistical flags`}, such as Benford's Law deviations in individual accounts, which the auditor reviews and closes. Alternate-format set: ${esc(V.setB)}.${V.prior ? ` Prior-report follow-up: ${esc(V.prior)}.` : ""}</p>
    <table class="t"><thead><tr><th>ID</th><th>Planted anomaly</th><th>Test</th><th>SIA ref.</th><th>Result in validation</th><th>Red flag no. (validation run)</th></tr></thead><tbody>
    ${V.rows.map(r => `<tr><td>${r.id}</td><td>${esc(r.anomaly)}</td><td class="note">${r.test}</td><td class="note">${esc(r.sia || "")}</td><td>${r.found ? `<span class="pill g">Found</span>` : `<span class="pill r">Missed</span>`}</td><td class="note">${esc(r.ref || "")}</td></tr>`).join("")}</tbody></table>
    <p class="note" style="padding:4px 16px 12px">Red flag no. A02.1 = Report A, test 2, red flag 1: AuditPrism's own reference, not a paragraph of a standard.</p></div>`;
}

// ---------------------------------------------------------------- period of assignment: Day / Month / Year pickers with realistic limits
function yearRange() { const t = new Date(), ahead = new Date(t.getFullYear(), t.getMonth() + (TH().maxMonthsAhead || 18), t.getDate()); const ys = []; for (let y = t.getFullYear() - 10; y <= ahead.getFullYear(); y++) ys.push(y); return ys; }
function periodPicker(id, iso) {
  const [y, m, d] = iso ? iso.split("-").map(Number) : [0, 0, 0];
  return `<div class="row dmy" style="gap:6px;flex-wrap:nowrap">
    <select id="${id}_d" aria-label="Day"><option value="">Day</option>${Array.from({ length: 31 }, (_, i) => `<option value="${i + 1}" ${d === i + 1 ? "selected" : ""}>${String(i + 1).padStart(2, "0")}</option>`).join("")}</select>
    <select id="${id}_m" aria-label="Month"><option value="">Month</option>${MONS.map((mn, i) => `<option value="${i + 1}" ${m === i + 1 ? "selected" : ""}>${mn}</option>`).join("")}</select>
    <select id="${id}_y" aria-label="Year"><option value="">Year</option>${yearRange().map(yy => `<option value="${yy}" ${y === yy ? "selected" : ""}>${yy}</option>`).join("")}</select></div>`;
}
// Day / Month / Year dropdowns for any single date: calls cb(iso) when complete, cb("") when cleared
function bindDateField(id, cb) {
  const parts = () => ["_d", "_m", "_y"].map(x => ($("#" + id + x) || {}).value);
  ["_d", "_m", "_y"].forEach(x => { const el = $("#" + id + x); if (el) el.onchange = () => { const p = parts(); if (p.every(v => !v)) return cb(""); if (p.some(v => !v)) return;
    const v = pickedDate(id); if (v.startsWith("invalid:")) { toast(`${v.slice(8)} is not a real date`); return; } cb(v); }; });
}
function pickedDate(id) {
  const d = +($("#" + id + "_d") || {}).value, m = +($("#" + id + "_m") || {}).value, y = +($("#" + id + "_y") || {}).value;
  if (!d || !m || !y) return "";
  const x = new Date(Date.UTC(y, m - 1, d)); if (x.getUTCMonth() !== m - 1) return "invalid:" + `${String(d).padStart(2, "0")}-${MONS[m - 1]}-${y}`;
  return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}
function monthsSpan(a, b) { const A = new Date(a + "T00:00:00"), B = new Date(b + "T00:00:00"); return (B.getFullYear() - A.getFullYear()) * 12 + (B.getMonth() - A.getMonth()) + (B.getDate() >= A.getDate() - 1 ? 1 : 0); }
function periodCheck(from, to) {
  const errors = [], warnings = [], t = TH(), today = new Date().toISOString().slice(0, 10);
  for (const [lbl, v] of [["Period from", from], ["Period to", to]]) if (String(v).startsWith("invalid:")) errors.push(`${lbl} ${v.slice(8)} is not a real date`);
  if (errors.length || !from || !to) return { errors, warnings };
  if (from >= to) errors.push("the period must end after it starts");
  const len = monthsSpan(from, to);
  if (len > (t.maxPeriodMonths || 15)) errors.push(`the period is ${len} months long; the limit is ${t.maxPeriodMonths || 15} months (change it in Settings if a longer first financial year is genuine)`);
  else if (len > 12) warnings.push(`The period is ${len} months long (more than 12). This is normal only for a first or changed financial year.`);
  const lim = new Date(); lim.setMonth(lim.getMonth() + (t.maxMonthsAhead || 18));
  if (to > lim.toISOString().slice(0, 10)) errors.push(`"Period to" is more than ${t.maxMonthsAhead || 18} months after today, which is not realistic`);
  else if (to > today) warnings.push("The period ends after today, so data for the rest of the period will not exist yet.");
  const old = new Date(); old.setFullYear(old.getFullYear() - 10);
  if (from < old.toISOString().slice(0, 10)) warnings.push("The period starts more than 10 years ago. Please check the year.");
  return { errors, warnings, months: len };
}
function periodMsgHtml(from, to, e) {
  const out = [];
  if (from && to && !from.startsWith("invalid") && !to.startsWith("invalid")) { const c = periodCheck(from, to); out.push(`Period: <b>${fmtDate(from)} to ${fmtDate(to)}</b>${c.months ? ` (${c.months} months)` : ""}`); c.errors.forEach(x => out.push(`<span style="color:var(--red)">✖ ${esc(x)}</span>`)); c.warnings.forEach(x => out.push(`<span style="color:#b54708">⚠ ${esc(x)}</span>`)); }
  else if (from || to) { const c = periodCheck(from, to); c.errors.forEach(x => out.push(`<span style="color:var(--red)">✖ ${esc(x)}</span>`)); }
  if (from && to && typeof letterPeriodWarning === "function" && letterPeriodWarning(from, to)) out.push(`<span style="color:#b54708">⚠ ${esc(letterPeriodWarning(from, to))}</span>`);
  if (e && e.reviewedBy && e.preparedBy && e.reviewedBy.trim().toLowerCase() === e.preparedBy.trim().toLowerCase()) out.push(`<span style="color:#b54708">⚠ The reviewer is the same person as the preparer. SIA 260 and QSIA 1 expect review by someone else; self-review will be shown on the reports.</span>`);
  return out.join("<br>");
}
function bindPeriod(v) {
  const upd = () => { const m = $("#periodMsg"); if (m) m.innerHTML = periodMsgHtml(pickedDate("e_from"), pickedDate("e_to"), { preparedBy: ($("#e_prep") || {}).value, reviewedBy: ($("#e_rev") || {}).value }); };
  v.querySelectorAll(".dmy select, #e_prep, #e_rev").forEach(el => el.addEventListener("change", upd));
}
