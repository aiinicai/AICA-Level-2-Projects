/* AuditPrism AI - Stage 6: Report D, Risk Ranking & Executive Summary.
   Explainable, rule-based risk scoring over every finding from Reports A, B and C.
   Nothing leaves the computer: the "AI" here is transparent scoring, linking and template wording. */
"use strict";

const DEPT_HEAD = { "Purchase": "Head – Purchase", "Sales & Marketing": "Head – Sales & Marketing", "Treasury": "Head – Treasury", "Materials / Stores": "Head – Stores", "Accounts & Finance": "Head – Accounts", "Import Purchase": "Head – Imports" };
const RECIPIENTS = ["Department head", "CFO", "CEO", "Audit Committee"];
const CLASS_OF = { RM: "Raw Materials", CMP: "Components", FG: "Finished Goods" };

function materiality() {
  const t = TH();
  if (t.materialityRs > 0) return { value: t.materialityRs, basis: "set in Settings" };
  let rev = 0, basis = "";
  try { const M = booksModel(); const v = M.byLine[hnorm("Revenue from operations")]; if (v) { rev = Math.abs(v); basis = "revenue per trial balance"; } } catch (e) { }
  if (!rev) { rev = recordsOf("sales_register").reduce((a, r) => a + (r.total || 0), 0); basis = "sales register total"; }
  return rev ? { value: rev * t.materialityPct / 100, basis: `${t.materialityPct}% of ${basis}, ${rs0(rev)}`, revenue: rev } : { value: 1000000, basis: "default Rs 10,00,000 (no revenue data)" };
}

function findingEntities(f, accounts) {
  const txt = `${f.key} ${f.title} ${f.detail}`, ent = new Set();
  (txt.match(/\b[VCE]\d{3,4}\b/g) || []).forEach(x => ent.add("party:" + x));
  const items = txt.match(/\b(RM|CMP|FG)-\d{3}\b/g) || [], cls = new Set(items.map(x => CLASS_OF[x.split("-")[0]]));
  items.forEach(x => ent.add("item:" + x));
  if (cls.size === 1) ent.add("class:" + [...cls][0]); // a finding spread over several classes does not link whole classes together
  Object.values(CLASS_OF).forEach(c => { if (new RegExp(`^${c}\\b|\\b${c}:`, "i").test(f.title)) ent.add("class:" + c); });
  for (const m of txt.matchAll(/\b(?:User|by|keyed on \S+ by)\s+([A-Z][A-Z0-9_]{3,})\b/g)) ent.add("user:" + m[1]);
  (txt.match(/\b(?:1000\d{5}|51\d{8})\b/g) || []).forEach(x => ent.add("doc:" + x));
  (txt.match(/\b\d{6}\b/g) || []).forEach(x => { if (accounts.has(x)) ent.add("acct:" + x); });
  return ent;
}
const entLabel = e => { const [k, v] = e.split(/:(.+)/); return { party: "Party", item: "Item", class: "Stock class", user: "Entries by user ID", doc: "Document", acct: "Account" }[k] + " " + v; };

function buildReportD() {
  if (!S.results) return null;
  const t = TH(), mat = materiality(), end = S.eng.periodTo;
  const senior = new RegExp(`\\b(${t.seniorWords.join("|")})`, "i");
  const accounts = new Set(recordsOf("gl_dump").map(r => String(r.account || "")).concat(recordsOf("trial_balance").map(r => String(r.account || ""))));
  const all = [];
  ["A", "B", "C"].filter(k => S.results[k]).forEach(k => S.results[k].tests.forEach((T, i) => T.findings.forEach((f, j) => all.push({ f, report: k, test: T.id, testTitle: T.title, ref: `${k}${String(i + 1).padStart(2, "0")}.${j + 1}` }))));
  if (typeof obsFindings === "function") obsFindings().forEach(f => all.push({ f, report: "O", test: "O-OBS", testTitle: "Auditor's observation", ref: f.obs.id }));
  all.forEach(x => { x.ent = findingEntities(x.f, accounts); x.status = fstatus(x.f); });
  // corroboration: other tests sharing an entity
  const byEnt = {};
  all.forEach((x, i) => x.ent.forEach(e => (byEnt[e] = byEnt[e] || []).push(i)));
  all.forEach((x, i) => {
    const f = x.f, txt = `${f.title} ${f.detail}`, parts = [];
    const sevP = { High: 40, Medium: 25, Low: 10 }[f.sev] || 10; parts.push(["Severity " + f.sev, sevP]);
    const a = Math.abs(f.amount || 0), r = a / mat.value;
    const amtP = !a ? 0 : r >= 1 ? 25 : r >= 0.5 ? 18 : r >= 0.1 ? 10 : 4; if (amtP) parts.push([`Amount ${r >= 1 ? "at or above" : (r * 100).toFixed(0) + "% of"} materiality`, amtP]);
    const others = new Set(); x.ent.forEach(e => byEnt[e].forEach(j => { if (all[j].test !== x.test) others.add(all[j].test); }));
    x.links = [...others];
    const corP = Math.min(20, others.size * 8); if (corP) parts.push([`Corroborated by ${others.size} other test(s)`, corP]);
    if (f.restricted) parts.push(["Restricted matter", 10]);
    x.senior = senior.test(txt) || [...x.ent].some(e => e.startsWith("user:") && senior.test(e.slice(5)));
    if (x.senior) parts.push(["Senior management involved", 5]);
    const dates = [...txt.matchAll(DATE_TEXT_RE)].map(m => textDateToIso(m[1], m[2], m[3]));
    x.yearEnd = dates.some(d => d > end || daysBetween(d, end) <= t.cutoffDays) || ["B-CUT", "B-PCE"].includes(x.test);
    if (x.yearEnd) parts.push(["Around the year end", 5]);
    x.repeat = typeof priorMatches === "function" ? priorMatches(x) : [];
    if (x.repeat.length) parts.push(["Repeat of a prior audit observation", t.repeatScore || 10]);
    x.parts = parts; x.score = Math.min(100, parts.reduce((s, p) => s + p[1], 0));
    if (x.status === FSTATUS.internal[2]) { x.explained = true; }
    if (f.obs && !x.explained) { const floor = { High: t.highScore, Medium: t.mediumScore, Low: 0 }[f.sev] || 0; if (x.score < floor) { parts.push([`Priority ${f.sev} set by the internal auditor`, floor - x.score]); x.score = floor; } }
    x.priority = x.explained ? "Explained" : f.obs ? f.sev : x.score >= t.highScore ? "High" : x.score >= t.mediumScore ? "Medium" : "Low";
  });
  // clusters (connected findings across tests)
  const parent = all.map((_, i) => i), find = i => parent[i] === i ? i : (parent[i] = find(parent[i]));
  Object.values(byEnt).forEach(ix => ix.slice(1).forEach(j => { parent[find(j)] = find(ix[0]); }));
  const groups = {}; all.forEach((x, i) => (groups[find(i)] = groups[find(i)] || []).push(x));
  const clusters = Object.values(groups).filter(g => new Set(g.map(x => x.test)).size >= 2 && g.some(x => !x.explained)).map(g => {
    const cnt = {}; g.forEach(x => x.ent.forEach(e => cnt[e] = (cnt[e] || 0) + 1));
    const shared = Object.entries(cnt).filter(([, n]) => n >= 2).sort((a, b) => b[1] - a[1]).map(([e]) => e);
    const live = g.filter(x => !x.explained);
    return { members: g.sort((a, b) => b.score - a.score), shared, score: Math.min(100, Math.max(...live.map(x => x.score)) + 5 * (live.length - 1)), tests: [...new Set(g.map(x => x.test))], restricted: g.some(x => x.f.restricted) };
  }).sort((a, b) => b.score - a.score);
  // distribution and escalation
  all.forEach(x => {
    const f = x.f, txt = `${f.title} ${f.detail}`, rec = new Set(), notes = [];
    const cfoInv = /\bCFO/i.test(txt), mdInv = /managing director|\bMD\b|director/i.test(txt);
    if (x.explained) { x.recipients = []; x.note = "Explained on review: no distribution."; return; }
    if (f.restricted || mdInv) { rec.add("Audit Committee"); notes.push(mdInv ? "Names a director or the MD: report to the Audit Committee only." : "Restricted: report to the Audit Committee only; do not circulate to the department."); }
    else {
      rec.add("Department head");
      if (x.priority !== "Low") { if (cfoInv) { rec.add("Audit Committee"); notes.push("Involves the CFO's user: route to the CEO and Audit Committee, not the CFO."); rec.add("CEO"); } else rec.add("CFO"); }
      if (x.priority === "High") rec.add("CEO");
      if (x.score >= t.acScore) { rec.add("Audit Committee"); notes.push(`Score ${x.score} is at or above ${t.acScore}: escalate to the Audit Committee.`); }
    }
    x.recipients = RECIPIENTS.filter(r => rec.has(r)); x.note = notes.join(" ");
  });
  // area ratings
  const depts = [...new Set(["A", "B", "C"].filter(k => S.results[k]).flatMap(k => S.results[k].tests.map(T => T.dept)).concat(all.map(x => x.f.dept)))];
  const areas = depts.map(d => {
    const fx = all.filter(x => x.f.dept === d && !x.explained), tests = ["A", "B", "C"].filter(k => S.results[k]).flatMap(k => S.results[k].tests).filter(T => T.dept === d);
    const perf = tests.filter(T => T.status === "Performed").length;
    const rating = !perf && !fx.length ? "Not assessed" : fx.some(x => x.priority === "High") ? "High" : fx.some(x => x.priority === "Medium") ? "Medium" : "Low";
    return { area: d, rating, high: fx.filter(x => x.priority === "High").length, medium: fx.filter(x => x.priority === "Medium").length, low: fx.filter(x => x.priority === "Low").length, amount: fx.reduce((s, x) => s + Math.abs(x.f.amount || 0), 0), top: fx.sort((a, b) => b.score - a.score)[0], tests: `${perf} of ${tests.length}` };
  }).sort((a, b) => ["High", "Medium", "Low", "Not assessed"].indexOf(a.rating) - ["High", "Medium", "Low", "Not assessed"].indexOf(b.rating) || b.amount - a.amount);
  const highAreas = areas.filter(a => a.rating === "High").length;
  const overall = highAreas >= 2 || all.some(x => x.priority === "High" && x.f.restricted) ? "High" : highAreas || areas.some(a => a.rating === "Medium") ? "Medium" : "Low";
  // coverage
  const tests = ["A", "B", "C"].filter(k => S.results[k]).flatMap(k => S.results[k].tests.map(T => ({ report: k, id: T.id, title: T.title, status: T.status, reason: T.reason || "" })));
  const D = { id: "D", ran: nowIso(), tests: [], all, clusters, areas, overall, mat, coverage: { tests, performed: tests.filter(x => x.status === "Performed").length } };
  D.summary = execSummary(D);
  S.results.D = D;
  return D;
}

const andList = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
function execSummary(D) {
  const e = S.eng, live = D.all.filter(x => !x.explained), hi = live.filter(x => x.priority === "High"), rest = live.filter(x => x.f.restricted);
  const np = D.coverage.tests.filter(x => x.status !== "Performed"), conv = usedFiles().filter(f => f.docType === "converted_source").length, unconf = usedFiles().filter(f => !(f.prep && f.prep.confirmed)).length;
  const word = { High: "a high", Medium: "a moderate", Low: "a low" }[D.overall];
  const mode = "to support the internal audit under the ICAI Standards on Internal Audit (SIA 230, SIA 240, SIA 280)";
  const P = [];
  P.push(`We analysed ${usedFiles().length} data files of ${e.entity} for the period ${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)} ${mode}. ${D.coverage.performed} of ${D.coverage.tests.length} planned analytics tests were performed${np.filter(x => x.status === "Not performed").length ? `; ${np.filter(x => x.status === "Not performed").length} could not be performed because the data was not provided` : ""}${np.filter(x => x.status === "Outside scope").length ? `; ${np.filter(x => x.status === "Outside scope").length} compliance test(s) were outside the agreed scope` : ""}.${S.obs.length ? ` The team also recorded ${S.obs.length} observation(s) from its own procedures (walkthroughs, inspection, inquiry, visits), which are included below.` : ""}`);
  const nObs = live.filter(x => x.f.obs).length;
  P.push(`The ${nObs ? "analytics and the team's observations" : "analytics"} indicate ${word} level of risk overall. ${live.length} matter(s) remain open or agreed${nObs ? ` (${live.length - nObs} red flag(s) from the analytics and ${nObs} auditor's observation(s))` : ""}, of which ${hi.length} are high priority. ${andList(D.areas.filter(a => a.rating === "High").map(a => a.area)) || "No area"} ${D.areas.filter(a => a.rating === "High").length === 1 ? "is" : "are"} rated high. Materiality for scoring was ${rs0(D.mat.value)} (${D.mat.basis}).`);
  const top = live.filter(x => !x.f.restricted).sort((a, b) => b.score - a.score).slice(0, 5);
  const bullets = top.map(x => `${x.f.title} (${x.ref}, score ${x.score}${x.f.amount ? `, ${rs0(x.f.amount)}` : ""}).`);
  if (D.clusters.length) P.push(`${D.clusters.length} group(s) of linked red flags were found, where different tests point to the same party, user, document, account or stock class. Linked findings deserve priority because independent tests corroborate each other.`);
  if (rest.length) P.push(`${rest.length} restricted matter(s) involving possible related parties, employees or senior management are reported separately to the Audit Committee and are not included in department reports.`);
  const lim = [REDFLAG_TEXT];
  if (unconf) lim.push(`${unconf} file mapping(s) were not confirmed by the reviewer, so the results are provisional.`);
  if (conv) lim.push(`${conv} source(s) were converted from pictures or scans outside the tool and checked only by control totals.`);
  if ((S.signoff.limits || "").trim()) lim.push(`Limitations encountered during the audit: ${S.signoff.limits.trim()}`);
  lim.push(PROCESSING_TEXT);
  lim.push(BOUNDARY_TEXT);
  lim.push(CONTROLS_TEXT);
  lim.push(complianceStatement());
  return { paras: P, bullets, limitations: lim };
}

function prioPill(p) { return `<span class="pill ${{ High: "r", Medium: "a", Low: "n", Explained: "g", "Not assessed": "n" }[p]}">${p}</span>`; }
let showAllRisks = false;
function drawReportD() {
  const v = $("#view-tests"), D = buildReportD(), t = TH();
  const tabs = ["A", "B", "C", "D"].filter(k => S.results[k]);
  const live = D.all.filter(x => !x.explained).sort((a, b) => b.score - a.score), rest = live.filter(x => x.f.restricted), esc_ = live.filter(x => x.recipients.includes("Audit Committee"));
  const list = showAllRisks ? live : live.slice(0, 15);
  const depts = [...new Set(live.map(x => x.f.dept))];
  v.innerHTML = `
  <div class="row" style="gap:6px;margin-bottom:14px">${tabs.map(k => `<button class="btn ${k === "D" ? "primary" : "ghost"} small" data-rep="${k}">Report ${k} – ${REPORT_TITLES[k]} ${k === "D" ? `(${D.overall})` : `(${S.results[k].tests.reduce((a, x) => a + x.findings.length, 0)})`}</button>`).join("")}</div>
  <h2>Report D – ${REPORT_TITLES.D}</h2>
  <p class="lead">Every red flag from Reports A, B and C, scored for risk, linked where tests point to the same thing, rated by area and routed to the right reader. The scoring is rule-based and shown openly below; nothing leaves this computer.</p>
  <div class="stats">
    <div class="stat"><div class="n" style="color:${D.overall === "High" ? "var(--red)" : D.overall === "Medium" ? "#b54708" : "inherit"}">${D.overall}</div><div class="l">Overall risk indication</div></div>
    <div class="stat"><div class="n">${live.length}</div><div class="l">Open red flags (${D.all.length - live.length} explained)</div></div>
    <div class="stat"><div class="n" style="color:var(--red)">${live.filter(x => x.priority === "High").length}</div><div class="l">High priority</div></div>
    <div class="stat"><div class="n">${D.clusters.length}</div><div class="l">Linked groups</div></div>
    <div class="stat"><div class="n">${D.coverage.performed} / ${D.coverage.tests.length}</div><div class="l">Tests performed</div></div>
    <div class="stat"><div class="n">${rest.length}</div><div class="l">Restricted (Audit Committee only)</div></div>
  </div>
  <div class="row toolbar"><span class="note grow">Scored ${fmtTime(D.ran)} · materiality ${rs0(D.mat.value)} (${esc(D.mat.basis)}) · change in Settings</span>
    <span class="btnrow"><button class="btn ghost small" id="btnAnnex">Download findings and risk register (Excel)</button><button class="btn primary small" id="btnRun">Run tests again</button></span></div>
  <div class="card"><h3>Executive summary <span class="pill a" style="margin-left:6px">DRAFT</span></h3>
    ${D.summary.paras.slice(0, 2).map(p => `<p style="line-height:1.6;margin:6px 0">${esc(p)}</p>`).join("")}
    <p style="margin:10px 0 4px"><b>Top risks</b> (restricted matters excluded)</p><ol style="margin:0 0 6px 18px;line-height:1.6">${D.summary.bullets.map(b => `<li>${esc(b)}</li>`).join("")}</ol>
    ${D.summary.paras.slice(2).map(p => `<p style="line-height:1.6;margin:6px 0">${esc(p)}</p>`).join("")}
    <p class="note" style="margin-top:8px"><b>Limitations.</b> ${esc(D.summary.limitations.join(" "))}</p></div>
  <div class="card" style="padding:0"><h3 style="padding:14px 16px 0">Risk rating by area</h3><table class="t"><thead><tr><th>Area</th><th>Rating</th><th class="num">High</th><th class="num">Medium</th><th class="num">Low</th><th class="num">Amount involved</th><th>Tests performed</th><th>Highest-scoring red flag</th></tr></thead><tbody>
    ${D.areas.map(a => `<tr><td><b>${esc(a.area)}</b></td><td>${prioPill(a.rating)}</td><td class="num">${a.high || ""}</td><td class="num">${a.medium || ""}</td><td class="num">${a.low || ""}</td><td class="num">${a.amount ? rs0(a.amount) : ""}</td><td class="note">${a.tests}</td><td class="note">${a.top ? esc(a.top.f.restricted ? "Restricted matter (see below)" : a.top.f.title) + ` (${a.top.score})` : ""}</td></tr>`).join("")}
  </tbody></table><p class="note" style="padding:0 16px 12px">Amounts can overlap where several tests flag the same transaction, so they are not added into one total.</p></div>
  <div class="card" style="padding:0"><div class="row" style="padding:14px 16px 0;gap:10px"><h3 style="margin:0">Risk register (${live.length})</h3><span class="spacer"></span>${live.filter(x => x.priority === "High" && x.status === "Open").length ? `<button class="btn ghost small" id="dBulk">Mark all ${live.filter(x => x.priority === "High" && x.status === "Open").length} open high-priority as Agreed</button>` : ""}${live.filter(x => x.status === "Open").length ? `<button class="btn ghost small" id="dBulkAll">Mark all ${live.filter(x => x.status === "Open").length} open as Agreed</button>` : ""}${live.length > 15 ? `<a href="#" id="dAll">${showAllRisks ? "Show top 15" : "Show all " + live.length}</a>` : ""}</div>
  <table class="t"><thead><tr><th class="num">#</th><th>Ref</th><th>Red flag</th><th class="num">Score</th><th>Priority</th><th>Area</th><th class="num">Amount</th><th>Goes to</th><th>Review status</th></tr></thead><tbody>
    ${list.map((x, i) => `<tr><td class="num">${i + 1}</td><td class="note">${x.ref}</td><td>${x.f.restricted ? `<span class="pill b">Restricted</span> ` : ""}${x.f.obs ? `<span class="pill n">Auditor's observation</span> ` : ""}${x.repeat && x.repeat.length ? `<span class="pill r" title="${esc(repeatText(x))}">Repeat</span> ` : ""}${esc(x.f.title)}<div class="note">${x.parts.map(p => `${esc(p[0])} +${p[1]}`).join(" · ")}${x.links.length ? ` · linked to ${x.links.join(", ")}` : ""}</div></td>
      <td class="num"><b>${x.score}</b></td><td>${prioPill(x.priority)}</td><td class="note">${esc(x.f.dept)}</td><td class="num">${x.f.amount ? rs0(x.f.amount) : ""}</td><td class="note">${x.recipients.join(", ")}</td><td><select data-dst="${esc(x.f.key)}" style="max-width:170px">${FSTATUS.internal.map(o => `<option ${x.status === o ? "selected" : ""}>${o}</option>`).join("")}</select></td></tr>`).join("")}
  </tbody></table></div>
  ${responsesCardHtml()}
  <div class="card"><h3>Linked red flags (${D.clusters.length})</h3><p class="note">Different tests pointing to the same party, user, document, account or stock class. Corroboration from independent tests raises the risk.</p>
    ${D.clusters.map((c, i) => `<div class="card" style="padding:10px 14px;margin:8px 0 0;background:#fbfcfe"><div class="row"><b>Group ${i + 1}: ${esc(c.shared.slice(0, 4).map(entLabel).join(" · ") || "linked entries")}</b>${c.restricted ? `<span class="pill b">Restricted</span>` : ""}<span class="spacer"></span><span class="note">tests ${c.tests.join(", ")} · group score</span> <b>${c.score}</b></div>
      <ul style="margin:6px 0 0 18px;line-height:1.55">${c.members.map(x => `<li>${x.ref} ${esc(x.f.title)} <span class="note">(${x.explained ? "explained" : "score " + x.score})</span></li>`).join("")}</ul></div>`).join("") || `<div class="note">No linked groups.</div>`}</div>
  <div class="card"><h3>Escalation to the Audit Committee (${esc_.length})</h3><p class="note">Restricted matters, matters involving directors or the CFO's user, and red flags scoring ${t.acScore} or more.</p>
    <table class="t"><thead><tr><th>Ref</th><th>Red flag</th><th class="num">Score</th><th>Escalation note</th></tr></thead><tbody>
    ${esc_.map(x => `<tr><td class="note">${x.ref}</td><td>${x.f.restricted ? `<span class="pill b">Restricted</span> ` : ""}${esc(x.f.title)}</td><td class="num">${x.score}</td><td class="note">${esc(x.note || "High score.")}</td></tr>`).join("")}</tbody></table></div>
  <div class="card" style="padding:0"><h3 style="padding:14px 16px 0">Distribution matrix: how many red flags each reader receives</h3><table class="t"><thead><tr><th>Area</th><th>Department head</th>${RECIPIENTS.slice(1).map(r => `<th class="num">${r}</th>`).join("")}</tr></thead><tbody>
    ${depts.map(d => { const fx = live.filter(x => x.f.dept === d); return `<tr><td><b>${esc(d)}</b></td><td>${esc(DEPT_HEAD[d] || "Head – " + d)}: ${fx.filter(x => x.recipients.includes("Department head")).length}</td>${RECIPIENTS.slice(1).map(r => `<td class="num">${fx.filter(x => x.recipients.includes(r)).length || ""}</td>`).join("")}</tr>`; }).join("")}
    <tr><td><b>Total</b></td><td>${live.filter(x => x.recipients.includes("Department head")).length}</td>${RECIPIENTS.slice(1).map(r => `<td class="num"><b>${live.filter(x => x.recipients.includes(r)).length}</b></td>`).join("")}</tr>
  </tbody></table><p class="note" style="padding:0 16px 12px">Department heads get only their own area and never restricted matters. Stage 7 turns this into one PDF per reader.</p></div>
  <div class="card" style="padding:0"><h3 style="padding:14px 16px 0">Coverage: tests performed and not performed</h3><table class="t"><thead><tr><th>Report</th><th>Test</th><th>Status</th><th>Reason</th></tr></thead><tbody>
    ${D.coverage.tests.map(x => `<tr><td>${x.report}</td><td>${esc(x.title)}</td><td><span class="pill ${x.status === "Performed" ? "g" : x.status === "Error" ? "r" : "n"}">${x.status}</span></td><td class="note">${esc(x.reason)}</td></tr>`).join("")}</tbody></table></div>
  <div class="card"><h3>How the risk score works</h3><p class="note" style="font-size:13px;line-height:1.6">
    Score out of 100 = severity (High 40, Medium 25, Low 10) + amount against materiality (at or above 25, half 18, a tenth 10, smaller 4) + corroboration (8 for each other test that flags the same party, user, document, account or stock class, up to 20) + restricted matter 10 + senior management involved 5 + around the year end 5.
    ${esc(BOUNDARY_TEXT)}<br><br>Priority: High at ${t.highScore} or more, Medium at ${t.mediumScore} or more, otherwise Low. A red flag marked "Explained – not an issue" on review drops out of the score and the ratings.
    An area is rated High if it has any open high-priority red flag. The overall indication is High if two or more areas are High or a restricted matter is high priority.</p></div>`;
  $("#btnRun").onclick = async () => { $("#btnRun").disabled = true; await prepareAll(false); runAllReports(); drawTests(); toast("All tests run again"); };
  $("#btnAnnex").onclick = exportFindings;
  v.querySelectorAll("[data-dst]").forEach(sel => sel.onchange = () => { const key = sel.dataset.dst, a = askStatus(key, sel.value, (S.findingStatus[key] || {}).reason); if (!a.ok) { sel.value = fstatus({ key }); return; } setFindingStatus(key, sel.value, a.reason); drawReportD(); });
  if ($("#dBulk")) $("#dBulk").onclick = () => { const items = live.filter(x => x.priority === "High" && x.status === "Open"); const a = askStatus("", FSTATUS.internal[1], "Agreed – to be reported"); if (!a.ok) return;
    items.forEach(x => setFindingStatus(x.f.key, FSTATUS.internal[1], a.reason)); logEvent("Bulk review", `${items.length} high-priority red flag(s) marked "${FSTATUS.internal[1]}" – ${a.reason}`); toast(`${items.length} red flag(s) marked Agreed`); drawReportD(); };
  bindResponses(v);
  if ($("#dBulkAll")) $("#dBulkAll").onclick = () => bulkAgree(live.filter(x => x.status === "Open").map(x => x.f.key), "Report D (all reports)", drawReportD);
  if ($("#dAll")) $("#dAll").onclick = ev => { ev.preventDefault(); showAllRisks = !showAllRisks; drawReportD(); };
  v.querySelectorAll("[data-rep]").forEach(b => b.onclick = () => { curReport = b.dataset.rep; openTest = null; drawTests(); });
}

function exportReportD(wb) {
  const D = S.results && S.results.D; if (!D) return;
  const s = D.summary, ex = [["AuditPrism AI – Report D: executive summary (DRAFT)"], [], ["Overall risk indication", D.overall], ["Materiality used", D.mat.value, D.mat.basis], [], ...s.paras.map(p => [p]), [], ["Top risks"], ...s.bullets.map((b, i) => [`${i + 1}. ${b}`]), [], ["Limitations"], ...s.limitations.map(l => [l]), [], ["Area", "Rating", "High", "Medium", "Low", "Amount involved (Rs)", "Tests performed"], ...D.areas.map(a => [a.area, a.rating, a.high, a.medium, a.low, Math.round(a.amount), a.tests])];
  const w1 = XLSX.utils.aoa_to_sheet(ex); w1["!cols"] = [{ wch: 110 }, { wch: 12 }, { wch: 40 }]; XLSX.utils.book_append_sheet(wb, w1, "Executive summary");
  const rr = [["Rank", "Ref", "Report", "Red flag", "Score", "Priority", "Score build-up", "Linked tests", "Area", "Amount (Rs)", "Restricted", "Goes to", "Escalation note", "Review status", "Management response", "Action owner", "Target date", "Response status", "Source", "Repeat of earlier observation", "Auditor's note", "Note printed"]];
  D.all.slice().sort((a, b) => b.score - a.score).forEach((x, i) => rr.push([i + 1, x.ref, x.report, x.f.title, x.score, x.priority, x.parts.map(p => `${p[0]} +${p[1]}`).join("; "), x.links.join(", "), x.f.dept, x.f.amount ? Math.round(x.f.amount * 100) / 100 : "", x.f.restricted ? "Yes" : "", x.recipients.join(", "), x.note, x.status, (S.responses[x.f.key] || {}).response || "", (S.responses[x.f.key] || {}).owner || "", (S.responses[x.f.key] || {}).target || "", (S.responses[x.f.key] || {}).status || "", x.f.obs ? "Auditor's observation (" + x.f.obs.method + ")" : "Data analytics", repeatText(x), (S.notes[x.f.key] || {}).text || "", (S.notes[x.f.key] || {}).print ? "Yes" : ""]));
  const w2 = XLSX.utils.aoa_to_sheet(rr); w2["!cols"] = [{ wch: 5 }, { wch: 7 }, { wch: 6 }, { wch: 60 }, { wch: 6 }, { wch: 9 }, { wch: 60 }, { wch: 18 }, { wch: 18 }, { wch: 14 }, { wch: 9 }, { wch: 36 }, { wch: 50 }, { wch: 20 }]; XLSX.utils.book_append_sheet(wb, w2, "Risk register");
  const cl = [["Group", "Shared", "Group score", "Ref", "Red flag", "Score"]];
  D.clusters.forEach((c, i) => c.members.forEach(x => cl.push([i + 1, c.shared.slice(0, 4).map(entLabel).join("; "), c.score, x.ref, x.f.title, x.score])));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(cl), "Linked red flags");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["Milestone", "Standards", "Target date", "Achieved", "Delay"], ...timelineRows()]), "Engagement timeline");
  if (S.prior.items.length) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([["Source / ref", "Earlier observation", "Agreed action", "Owner", "Target", "Status", "Repeated this year"], ...priorStatusRows()]), "Prior observations");
}
