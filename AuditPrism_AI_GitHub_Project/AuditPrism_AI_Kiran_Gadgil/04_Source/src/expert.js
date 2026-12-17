/* AuditPrism AI - Experts and specialist reports (SIA 270 when the internal auditor engages the expert;
   SIA 230 when the report is management's expert's work). Example: actuarial valuation of gratuity (AS 15 / Ind AS 19). */
"use strict";

S.experts = S.experts || {};
const ENGAGED = ["Company (management's expert)", "Internal auditor (SIA 270)"];
function parseActuarial(text) {
  const flat = text.replace(/\s+/g, " "), num = re => { const m = flat.match(re); return m ? parseFloat(m[1].replace(/,/g, "")) : null; }, P = {};
  const dt = (re) => { const m = flat.match(re); if (!m) return ""; const d = findDates(flat.slice(m.index, m.index + 60))[0]; return d ? d.iso : ""; };
  P.valuationDate = dt(/valuation date/i); P.dataDate = dt(/data[^.]{0,60}?as (?:at|on)/i);
  P.employees = num(/(?:number of )?employees (?:valued|covered)\s*[:\-]?\s*([\d,]+)/i);
  P.opening = num(/opening (?:defined benefit )?obligation\s*[:\-]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  P.service = num(/(?:current )?service cost\s*[:\-]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  P.interest = num(/interest cost\s*[:\-]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  P.paid = num(/benefits paid\s*[:\-]?\s*\(?(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  P.loss = num(/actuarial (?:loss|\(gain\)\s*\/\s*loss)\s*[:\-]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i); const gain = num(/actuarial gain\s*[:\-]?\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i); if (P.loss === null && gain !== null) P.loss = -gain;
  P.closing = num(/closing (?:defined benefit )?obligation[^:]{0,40}:\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i) ?? num(/liability to be recognised[^:]{0,40}:\s*(?:Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  P.discount = num(/discount rate\s*[:\-]?\s*([\d.]+)\s*%/i); P.escalation = num(/salary (?:escalation|increase)[^:]{0,10}[:\-]?\s*([\d.]+)\s*%/i); P.attrition = num(/(?:attrition|withdrawal) rate\s*[:\-]?\s*([\d.]+)\s*%/i);
  const a = flat.match(/Actuary\s*[:\-]\s*([^,]{3,60}),\s*([^,]{3,90}?)(?:,|$)/i); if (a) { P.actuary = a[1].trim(); P.qualification = a[2].trim(); }
  const lines_ = text.split("\n").map(x => x.trim()).filter(Boolean), firm = lines_.find(x => /actuar/i.test(x) && /consult|associates|services|llp/i.test(x)) || lines_[0]; if (firm) P.firm = firm.replace(/\s*\(fictitious\)\s*/i, "").trim();
  P.method = /projected unit credit/i.test(flat) ? "Projected Unit Credit" : "";
  return P;
}
function expertFormHtml() {
  const X = S.experts.gratuity || {}, P = X.parsed || {};
  const f = (k, lbl, v, w = 220) => `<label class="f">${lbl}<input type="text" data-xf="${k}" value="${esc(v ?? "")}" style="width:${w}px"></label>`;
  return `<div class="card" style="background:#fff;margin-top:10px"><h3>Expert report: actuarial valuation of gratuity</h3>
    <p class="note" style="margin:-6px 0 8px">Upload the actuary's report (PDF, Word or text). The figures are read from it; correct any that are wrong. Record who engaged the actuary: if the internal auditor engaged them, SIA 270 applies (independence, qualifications, scope, evaluation); if the company did, the report is evidence from management's expert (SIA 230).</p>
    <div class="row" style="gap:8px;margin-bottom:8px"><button class="btn ghost small" id="xPick">${X.file ? "Replace report" : "Choose actuarial report"}</button><input type="file" id="xFile" accept=".pdf,.docx,.txt" hidden>${X.file ? `<span class="note">${esc(X.file.name)} · SHA-256 ${esc(X.file.hash.slice(0, 16))}…</span>` : ""}</div>
    ${X.file ? `<div class="row" style="gap:10px;flex-wrap:wrap">
      ${f("actuary", "Actuary", X.actuary ?? P.actuary)}${f("firm", "Firm", X.firm ?? P.firm)}${f("qualification", "Qualification / membership", X.qualification ?? P.qualification, 300)}
      <label class="f">Engaged by<select data-xf="engagedBy">${ENGAGED.map(o => `<option ${X.engagedBy === o ? "selected" : ""}>${o}</option>`).join("")}</select></label>
      <label class="f">Independent of the company and its management?<select data-xf="independent">${["", "Yes", "No", "Not known"].map(o => `<option ${X.independent === o ? "selected" : ""}>${o}</option>`).join("")}</select></label>
      ${f("valuationDate", "Valuation date (yyyy-mm-dd)", X.valuationDate ?? P.valuationDate, 150)}${f("dataDate", "Employee data as at", X.dataDate ?? P.dataDate, 150)}${f("employees", "Employees valued", X.employees ?? P.employees, 100)}
      ${f("opening", "Opening obligation", X.opening ?? P.opening, 140)}${f("service", "Service cost", X.service ?? P.service, 120)}${f("interest", "Interest cost", X.interest ?? P.interest, 120)}${f("paid", "Benefits paid", X.paid ?? P.paid, 120)}${f("loss", "Actuarial loss (gain negative)", X.loss ?? P.loss, 120)}${f("closing", "Closing obligation", X.closing ?? P.closing, 140)}
      ${f("discount", "Discount rate %", X.discount ?? P.discount, 90)}${f("escalation", "Salary escalation %", X.escalation ?? P.escalation, 90)}${f("attrition", "Attrition %", X.attrition ?? P.attrition, 90)}
      <label class="f" style="flex:1 1 100%">Evaluation of the expert's work (SIA 270 para 4.5 / SIA 230)<textarea data-xf="evaluation" placeholder="Scope, data and assumptions reviewed; agreement with books; reliance decision">${esc(X.evaluation || "")}</textarea></label>
      <label class="f">Reliance<select data-xf="reliance">${["", "Relied on", "Relied on in part", "Not relied on"].map(o => `<option ${X.reliance === o ? "selected" : ""}>${o}</option>`).join("")}</select></label></div>
      <div class="row" style="margin-top:8px"><span class="spacer"></span><button class="btn primary small" id="xSave">Save and re-run the checks</button></div>` : ""}</div>`;
}
function bindExpert(v) {
  const pick = v.querySelector("#xPick"); if (!pick) return;
  [pick, v.querySelector("#xFile"), ...v.querySelectorAll("[data-xf]")].forEach(el => el && (el.onclick = ev => ev.stopPropagation()));
  pick.onclick = ev => { ev.stopPropagation(); $("#xFile").click(); };
  $("#xFile").onchange = async ev => { const file = ev.target.files[0]; if (!file) return; const buf = await file.arrayBuffer(), hash = await sha256(buf); let text = ""; try { text = await letterText({ name: file.name }, buf); } catch (e) { }
    S.experts.gratuity = { file: { name: file.name, hash, size: buf.byteLength }, text: text.slice(0, 40000), parsed: parseActuarial(text), engagedBy: ENGAGED[0] };
    logEvent("Expert report loaded", `${file.name}; SHA-256 ${hash}; ${Object.values(S.experts.gratuity.parsed).filter(x => x !== null && x !== "").length} value(s) read`); runReport("B"); buildReportD(); drawTests(); };
  const save = v.querySelector("#xSave"); if (save) save.onclick = ev => { ev.stopPropagation(); const X = S.experts.gratuity;
    v.querySelectorAll("[data-xf]").forEach(el => { const k = el.dataset.xf, val = el.value; X[k] = ["employees", "opening", "service", "interest", "paid", "loss", "closing", "discount", "escalation", "attrition"].includes(k) ? (val === "" ? null : parseFloat(String(val).replace(/,/g, ""))) : val; });
    logEvent("Expert details recorded", `${X.actuary || "-"} (${X.firm || "-"}); engaged by ${X.engagedBy}; independent: ${X.independent || "-"}; reliance: ${X.reliance || "-"}`); runReport("B"); buildReportD(); drawTests(); toast("Expert checks re-run"); };
}
const TEST_EXP = {
  id: "B-EXP", title: "Expert report: gratuity actuarial valuation", needs: [["trial_balance"], ["employee_master"]], dept: "Accounts & Finance", sens: "Normal", expertForm: true,
  what: "Evaluates the actuary's gratuity valuation: valuation date, completeness of employee data, agreement of the liability with the books, the movement in the obligation, the reasonableness of key assumptions, and the expert's details and independence.",
  run() {
    const X = S.experts.gratuity, t = TH(), findings = [], info = [];
    if (!X || !X.file) return { findings, info: ["Upload the actuary's report in the form below to run these checks."], notPerformed: "Actuarial valuation report not provided" };
    const g = k => X[k] !== undefined && X[k] !== null && X[k] !== "" ? X[k] : (X.parsed || {})[k];
    const tb = recordsOf("trial_balance").find(r => /gratuity/i.test(r.account_name || "") && !/expense|cost/i.test(r.account_name || "")), books = tb ? Math.abs(tb.closing || 0) : null;
    const emps = recordsOf("employee_master"), valued = +g("employees"), closing = +g("closing"), sia = (X.engagedBy || "").startsWith("Internal") ? "SIA 270" : "SIA 230";
    info.push(`Report: ${X.file.name}. Engaged by ${X.engagedBy}; evaluated under ${sia}. Actuary ${g("actuary") || "-"}, ${g("qualification") || "-"}.`);
    if (g("valuationDate") && g("valuationDate") !== S.eng.periodTo) findings.push({ key: "exp:date", sev: "Medium", title: `Valuation date ${fmtD(g("valuationDate"))} is not the period end ${fmtD(S.eng.periodTo)}`, detail: "The liability must be measured at the balance sheet date.", amount: 0, rows: [] });
    if (books !== null && closing && Math.abs(books - closing) > 1000) findings.push({ key: "exp:books", sev: Math.abs(books - closing) > (S.results && S.results.D ? S.results.D.mat.value * 0.1 : 200000) ? "High" : "Medium",
      title: `Gratuity provision in the books (${rs0(books)}) differs from the actuary's liability (${rs0(closing)}) by ${rs0(Math.abs(books - closing))}`, detail: `${books < closing ? "Under" : "Over"}-provided according to the valuation. Account ${tb.account} ${tb.account_name}. The provision should follow the valuation (AS 15 / Ind AS 19).`, amount: Math.abs(books - closing), rows: [tb] });
    if (!tb) info.push("No gratuity provision account found in the trial balance.");
    if (valued && emps.length && valued !== emps.length) findings.push({ key: "exp:count", sev: "Medium", title: `The valuation covers ${valued} employees; the employee master has ${emps.length}`, detail: `${g("dataDate") ? `Employee data used is as at ${fmtD(g("dataDate"))}. ` : ""}Employees missing from the valuation make the liability incomplete; give the actuary complete data as at the valuation date.${emps.length > valued ? ` Ask the actuary for the list of employees valued and compare it with the ${emps.length} in the master.` : ""}`, amount: 0, rows: [] });
    else if (g("dataDate") && g("dataDate") < S.eng.periodTo) findings.push({ key: "exp:data", sev: "Low", title: `Employee data used by the actuary is as at ${fmtD(g("dataDate"))}, before the valuation date`, detail: "Check for joiners, leavers and salary revisions after that date.", amount: 0, rows: [] });
    const mv = ["opening", "service", "interest", "paid", "loss", "closing"].map(k => +g(k));
    if (mv.every(x => !isNaN(x)) && Math.abs(mv[0] + mv[1] + mv[2] - mv[3] + mv[4] - mv[5]) > 10) findings.push({ key: "exp:recon", sev: "Medium", title: "The movement in the obligation does not add up", detail: `Opening ${rs0(mv[0])} + service ${rs0(mv[1])} + interest ${rs0(mv[2])} - paid ${rs0(mv[3])} + actuarial loss ${rs0(mv[4])} = ${rs0(mv[0] + mv[1] + mv[2] - mv[3] + mv[4])}, not ${rs0(mv[5])}.`, amount: 0, rows: [] });
    for (const [k, lbl, r] of [["discount", "Discount rate", t.gratDiscountRange], ["escalation", "Salary escalation", t.gratEscalationRange], ["attrition", "Attrition", t.gratAttritionRange]]) { const v = +g(k); if (!isNaN(v) && g(k) !== null && (v < r[0] || v > r[1])) findings.push({ key: "exp:" + k, sev: "Low", title: `${lbl} assumption ${v}% is outside the expected range ${r[0]}–${r[1]}%`, detail: "Ask the actuary to justify the assumption; ranges can be changed in Settings.", amount: 0, rows: [] }); }
    const nm = dkey(g("firm") || g("actuary") || ""); if (nm.length > 4) { const hit = [...recordsOf("employee_master").map(e => e.name), ...recordsOf("vendor_master").map(v => v.vendor_name)].find(n => simil(dkey(n), nm) > 0.8); if (hit) findings.push({ key: "exp:indep", sev: "Medium", title: `The actuary resembles "${hit}" in the company's masters`, detail: "Check the expert's independence (SIA 270 para A1).", amount: 0, rows: [] }); }
    if (!X.independent || !X.reliance || !X.evaluation) findings.push({ key: "exp:doc", sev: "Low", title: "The evaluation of the expert is not fully documented", detail: `Record ${[!X.independent && "independence", !X.reliance && "the reliance decision", !X.evaluation && "the evaluation of the work"].filter(Boolean).join(", ")} (${sia}${sia === "SIA 270" ? " paras 4.2, 4.3, 4.5, A5" : ""}).`, amount: 0, rows: [] });
    return { findings, info };
  }
};
TESTS_B.push(TEST_EXP);
TEST_META["B-EXP"] = { sia: ["SIA 270", "SIA 230"], laws: "AS 15 / Ind AS 19 (employee benefits)", cycle: "Record-to-Report" };
// apply standards metadata to the tests added in Round 2b and keep Report A grouped by cycle
[...TESTS_A, ...TESTS_B].forEach(t => { const m = TEST_META[t.id] || { sia: [] }; t.refs = refText(t.id); t.cycle = m.cycle || ""; t.nature = m.nature || ""; });
TESTS_A.sort((a, b) => CYCLES.indexOf(a.cycle) - CYCLES.indexOf(b.cycle));
