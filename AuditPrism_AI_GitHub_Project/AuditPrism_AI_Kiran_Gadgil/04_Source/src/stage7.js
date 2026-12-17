/* AuditPrism AI - Stage 7: PDF reports, made in the browser with jsPDF (offline).
   Reports A, B, C; Report D for the Audit Committee; management and department action reports. */
"use strict";

S.signoff = S.signoff || { reviewDate: "", final: false };

const REC = {
  "A-BEN": "Vouch the largest entries in the over-represented digit bands and review how these amounts are set (estimates, fixed rates or manual entry).",
  "A-DUP": "Check whether both invoices were paid; recover any duplicate payment and add a duplicate-invoice check (vendor + invoice number + amount) in the ERP.",
  "A-RND": "Obtain supporting documents and approvals for round-sum manual journals; restrict manual journal rights and require maker-checker approval.",
  "A-SPL": "Review whether the purchases should have been one order; enforce approval on the cumulative value per vendor per period.",
  "A-WKD": "Confirm who posted on weekly offs and holidays and why; review user access and log-in records.",
  "A-VEN": "Verify the vendor's existence, ownership and bank account independently; block payments until verified and tighten vendor-master change controls.",
  "A-RPT": "Confirm the relationship, check approvals under section 188 / related-party policy and disclosure, and compare prices with other vendors.",
  "A-RTP": "Obtain the purpose and approval of the payment and refund, and confirm the counterparty's relationship with the company.",
  "A-GRN": "Match each invoice with goods receipt and gate entry; hold payment until receipt is proved and enforce three-way matching.",
  "A-NEG": "Investigate the timing of receipts and issues; correct the postings and block issues without available stock.",
  "A-WOF": "Obtain approval and the basis of the write-off; compare with the physical verification results and review authorisation limits.",
  "A-TOT": "Correct the totals and recompute the statements from the trial balance; lock report templates so totals are formula-driven.",
  "B-CHN": "Reconcile the reported figures with the books line by line and document every reconciling item with evidence.",
  "B-CUT": "Review the sales and their reversal after the year end; reverse revenue not earned in the period and strengthen cut-off checks.",
  "B-PCE": "Review the entries keyed after the books were closed and who approved them; lock periods after closing and require approval for reopening.",
  "B-REG": "Find why the document is missing from the register; reconcile the register with the ledger every month.",
  "B-SUS": "Identify and clear the suspense balance before closing; suspense accounts should be nil at the period end.",
  "B-SGN": "Review old opposite balances; adjust, recover or write back with approval.",
  "B-STK": "Reconcile the stock ledger with the general ledger and support any manual adjustment with count sheets and approvals.",
  "B-BRS": "Account for the unrecorded bank debit, write back stale cheques and correct the bank reconciliation; review BRS monthly.",
  "B-CRT": "Record the deposit and accrued interest, and reconcile all bank certificates with the books.",
  "B-CNF": "Reconcile the differences with the party and perform alternative procedures for non-responses.",
  "C-STR": "Use the strata to focus detailed testing on high-value bands.",
  "C-PAR": "Review dependence on the party and pricing; consider confirmations and alternate sources.",
  "C-AGE": "Review recoverability of old balances and the provisioning policy; follow up or write back with approval.",
  "C-TRD": "Obtain explanations for the unusual months and vouch the largest entries.",
  "C-SLO": "Assess obsolescence and write down to net realisable value; plan disposal or use of non-moving items.",
  "C-PV": "Investigate the class-level shortages and adjust the books with approval; discrepancies of 10% or more in a class are reportable by the statutory auditor under CARO 2020 clause 3(ii)(a).",
  "C-SMP": "Vouch the sample items and record exceptions."
};

function pdfText(s) {
  return String(s ?? "").replace(/₹/g, "Rs ").replace(/[–—]/g, "-").replace(/[“”]/g, '"').replace(/[‘’]/g, "'").replace(/…/g, "...").replace(/≥/g, ">=").replace(/≤/g, "<=").replace(/→/g, "->").replace(/•/g, "-").replace(/[^\x00-\xFF]/g, "?");
}
const PDF_BLUE = [31, 58, 110], PDF_GREY = [102, 112, 133];

function newPdf(title, reader) {
  const { jsPDF } = window.jspdf, doc = new jsPDF({ unit: "mm", format: "a4" });
  const P = { doc, y: 20, title, reader, W: 180, L: 15 };
  P.ensure = h => { if (P.y + h > 280) { doc.addPage(); P.y = 22; } };
  P.h1 = t => { P.ensure(16); doc.setFont("helvetica", "bold"); doc.setFontSize(14); doc.setTextColor(...PDF_BLUE); doc.text(pdfText(t), P.L, P.y); P.y += 3; doc.setDrawColor(...PDF_BLUE); doc.setLineWidth(0.4); doc.line(P.L, P.y, P.L + P.W, P.y); P.y += 6; doc.setTextColor(0); };
  P.h2 = t => { P.ensure(12); doc.setFont("helvetica", "bold"); doc.setFontSize(11); doc.setTextColor(...PDF_BLUE); const l = doc.splitTextToSize(pdfText(t), P.W); doc.text(l, P.L, P.y); P.y += l.length * 5 + 1.5; doc.setTextColor(0); };
  P.h3 = t => { P.ensure(10); doc.setFont("helvetica", "bold"); doc.setFontSize(9.5); const l = doc.splitTextToSize(pdfText(t), P.W); doc.text(l, P.L, P.y); P.y += l.length * 4.3 + 1; };
  P.para = (t, o = {}) => { doc.setFont("helvetica", o.bold ? "bold" : o.italic ? "italic" : "normal"); doc.setFontSize(o.size || 9.5); doc.setTextColor(...(o.color || [0, 0, 0]));
    const l = doc.splitTextToSize(pdfText(t), P.W - (o.indent || 0)); const lh = (o.size || 9.5) * 0.45;
    l.forEach(line => { P.ensure(lh + 1); doc.text(line, P.L + (o.indent || 0), P.y); P.y += lh; }); P.y += o.gap ?? 2; doc.setTextColor(0); };
  P.bullet = t => { doc.setFontSize(9.5); P.ensure(5); doc.text("-", P.L + 2, P.y); P.para(t, { indent: 6, gap: 1 }); };
  P.kv = rows => P.table(null, rows, { kv: true });
  P.table = (head, body, o = {}) => {
    if (!body.length) return;
    doc.autoTable({ startY: P.y, head: head ? [head.map(pdfText)] : undefined, body: body.map(r => r.map(c => pdfText(c))), margin: { left: P.L, right: P.L, top: 22, bottom: 18 }, theme: o.kv ? "plain" : "grid",
      styles: { fontSize: o.size || 8, cellPadding: 1.4, overflow: "linebreak", lineColor: [220, 224, 230], lineWidth: 0.1, valign: "top" },
      headStyles: { fillColor: PDF_BLUE, textColor: 255, fontStyle: "bold" }, alternateRowStyles: o.kv ? {} : { fillColor: [247, 249, 252] },
      columnStyles: o.cols || (o.kv ? { 0: { fontStyle: "bold", cellWidth: 45 } } : {}), didParseCell: o.didParseCell });
    P.y = doc.lastAutoTable.finalY + 5;
  };
  P.bars = (bars, title) => {
    const b = bars.slice(0, 15), h = 4.2, max = Math.max(...b.map(x => Math.abs(x.value)), 1); P.ensure(b.length * (h + 1) + 8);
    if (title) P.para(title, { size: 8, color: PDF_GREY, gap: 1 });
    doc.setFontSize(7.5); doc.setFont("helvetica", "normal");
    b.forEach(x => { const w = Math.abs(x.value) / max * 95; doc.setTextColor(52, 64, 84); doc.text(pdfText(String(x.label).slice(0, 34)), P.L + 52, P.y + 3, { align: "right" }); doc.setFillColor(91, 141, 239); doc.rect(P.L + 54, P.y, Math.max(w, 0.3), h, "F"); doc.setTextColor(...PDF_GREY); doc.text(pdfText(rs0(x.value)), P.L + 56 + w, P.y + 3); P.y += h + 1; });
    doc.setTextColor(0); P.y += 3;
  };
  P.benford = digits => {
    const ben = [1, 2, 3, 4, 5, 6, 7, 8, 9].map(d => Math.log10(1 + 1 / d)), H = 30, bw = 12; P.ensure(H + 12);
    const base = P.y + H, max = Math.max(...digits, ...ben);
    digits.forEach((p, i) => { const x = P.L + 10 + i * (bw + 4), h = p / max * H; doc.setFillColor(91, 141, 239); doc.rect(x, base - h, bw, h, "F"); doc.setFontSize(7); doc.setTextColor(...PDF_GREY); doc.text(String(i + 1), x + bw / 2, base + 4, { align: "center" }); });
    doc.setDrawColor(220, 104, 3); doc.setLineWidth(0.6);
    ben.forEach((e, i) => { if (i) doc.line(P.L + 10 + (i - 1) * (bw + 4) + bw / 2, base - ben[i - 1] / max * H, P.L + 10 + i * (bw + 4) + bw / 2, base - e / max * H); });
    doc.setFontSize(7); doc.text("Bars: actual first-digit share. Orange line: Benford expected.", P.L + 10, base + 9); doc.setTextColor(0); P.y = base + 13;
  };
  P.box = (label, h = 16) => { P.ensure(h + 6); doc.setFontSize(8.5); doc.setFont("helvetica", "bold"); doc.text(pdfText(label), P.L, P.y); doc.setDrawColor(180); doc.setLineWidth(0.2); doc.rect(P.L, P.y + 1.5, P.W, h); P.y += h + 6; doc.setFont("helvetica", "normal"); };
  return P;
}

const CONFORMANCE_TEXT = "The internal audit engagement was conducted in accordance with the Standards on Internal Audit issued by the Institute of Chartered Accountants of India.";
function conformanceStatement() { const s = S.signoff; return s.conformance === "full" ? CONFORMANCE_TEXT : s.conformance === "exceptions" ? `The internal audit engagement was conducted in accordance with the Standards on Internal Audit issued by the Institute of Chartered Accountants of India, except for the following: ${s.exceptions || "-"}` : "[Conformance statement to be confirmed by the reviewer before the report is issued.]"; }
function selfReview() { const e = S.eng; return !!(e.reviewedBy && e.preparedBy && e.reviewedBy.trim().toLowerCase() === e.preparedBy.trim().toLowerCase()); }
function pdfIsFinal() { return S.signoff.final && signoffChecks().every(c => c.ok); }
function signoffChecks() {
  const D = S.results && (S.results.D || buildReportD());
  const unconf = usedFiles().filter(f => !(f.prep && f.prep.confirmed)).length;
  const openHigh = D ? D.all.filter(x => x.priority === "High" && x.status === "Open").length : 0;
  return [
    { ok: !!S.eng.reviewedBy, go: "setup", text: S.eng.reviewedBy ? `Reviewer: ${S.eng.reviewedBy}` : "Enter the reviewer's name on the Engagement page", fix: "Open Engagement" },
    { ok: !unconf, go: "mapping", text: unconf ? `${unconf} file mapping(s) not confirmed on the Data preparation page` : "All file mappings confirmed", fix: "Open Data preparation" },
    { ok: !openHigh, go: "reportD", text: openHigh ? `${openHigh} high-priority red flag(s) still marked Open` : "Every high-priority red flag has been reviewed", fix: "Review them in the Report D risk register" },
    { ok: !!(S.signoff.partner || "").trim(), go: "reports", text: S.signoff.partner ? `Report to be signed by ${S.signoff.partner}` : "Enter the Chief Internal Auditor / Engagement Partner who signs the report (SIA 310 para 4.2)", fix: "See below" },
    { ok: !!S.signoff.conformance && (S.signoff.conformance === "full" || !!(S.signoff.exceptions || "").trim()), go: "reports", text: S.signoff.conformance ? "Conformance statement confirmed (SIA 310 para 4.6)" : "Confirm the conformance statement below (SIA 310 para 4.6)", fix: "See below" },
  ];
}

function cover(P, title, subtitle, audience) {
  const doc = P.doc, e = S.eng, fin = pdfIsFinal();
  doc.setFillColor(...PDF_BLUE); doc.rect(0, 0, 210, 70, "F");
  doc.setTextColor(255); doc.setFont("helvetica", "bold"); doc.setFontSize(11); doc.text("AuditPrism AI", 15, 18);
  doc.setFont("helvetica", "normal"); doc.setFontSize(9); doc.text("Internal audit analytics", 15, 24);
  doc.setFont("helvetica", "bold"); doc.setFontSize(20); doc.text(doc.splitTextToSize(pdfText(title), 180), 15, 42);
  doc.setFont("helvetica", "normal"); doc.setFontSize(11); doc.text(pdfText(subtitle), 15, 60);
  doc.setTextColor(0); P.y = 85;
  P.kv([["Entity", e.entity], ["Period", `${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)}`], ["Engagement", [e.ref, e.area].filter(Boolean).join(" - ") || "-"], ["Engagement type", "Internal audit"],
    ["Intended for", audience], ["Prepared by", e.preparedBy || "-"], ["Reviewed by", (e.reviewedBy || "Not yet reviewed") + (selfReview() ? " (self-review)" : "")], ["Status", fin ? `FINAL - review completed ${S.signoff.reviewDate ? fmtD(S.signoff.reviewDate) : ""}` : "DRAFT - not for circulation until reviewed"], ["Generated", fmtTime(nowIso())]]);
  P.y += 4;
  P.para(REDFLAG_TEXT + " All processing was done on the auditor's computer; no data was sent to any online service, including online AI services.", { size: 8.5, color: PDF_GREY, italic: true });
  doc.addPage(); P.y = 22;
}

function finishPdf(P, short) {
  const doc = P.doc, n = doc.getNumberOfPages(), fin = pdfIsFinal(), e = S.eng;
  for (let i = 1; i <= n; i++) {
    doc.setPage(i);
    if (!fin) { doc.saveGraphicsState(); doc.setGState(new doc.GState({ opacity: 0.09 })); doc.setFont("helvetica", "bold"); doc.setFontSize(90); doc.setTextColor(200, 30, 30); doc.text("DRAFT", 105, 170, { align: "center", angle: 40 }); doc.restoreGraphicsState(); }
    doc.setFont("helvetica", "normal"); doc.setFontSize(7.5); doc.setTextColor(...PDF_GREY);
    if (i > 1) { doc.text(pdfText(`${e.entity} - ${short}`), 15, 12); doc.text(pdfText(`${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)}`), 195, 12, { align: "right" }); doc.setDrawColor(225); doc.line(15, 14, 195, 14); }
    doc.text(pdfText(`AuditPrism AI ${APP_VERSION} - Confidential${fin ? "" : " - DRAFT"}`), 15, 289); doc.text(`Page ${i} of ${n}`, 195, 289, { align: "right" });
  }
  return doc;
}

function signBlock(P) {
  P.h2("Sign-off"); const e = S.eng;
  P.table(["", "Name", "Date", "Signature"], [["Prepared by", e.preparedBy || "", fmtD((S.results.A || {}).ran || ""), ""], ["Reviewed by", e.reviewedBy || "", S.signoff.reviewDate ? fmtD(S.signoff.reviewDate) : "", ""], ["Chief Internal Auditor / Engagement Partner", S.signoff.partner || "", S.signoff.reviewDate ? fmtD(S.signoff.reviewDate) : "", ""]], { size: 9, cols: { 0: { fontStyle: "bold", cellWidth: 35 }, 3: { cellWidth: 55, minCellHeight: 12 } } });
  if ((S.signoff.place || "").trim()) P.para(`Place: ${S.signoff.place.trim()}`, { size: 9, bold: true });
  if ((S.signoff.udin || "").trim()) P.para(`UDIN: ${S.signoff.udin.trim()}`, { size: 9, bold: true });
  P.para("Review per SIA 260 (Review and Supervision of Audit Assignments) and QSIA 1; documentation per SIA 250." + (selfReview() ? " Note: the reviewer is the same person as the preparer (self-review)." : ""), { size: 8, color: PDF_GREY });
}

function fmtCell(v) { if (v === null || v === undefined) return ""; if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); const s = String(v); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? fmtD(s) : s.length > 45 ? s.slice(0, 44) + "..." : s; }
function rowsTable(P, rows, max = 8) {
  if (!rows || !rows.length) return;
  const keys = Object.keys(rows[0]).filter(k => !k.startsWith("_") && k !== "digits").slice(0, 7);
  P.table(keys.map(k => k.replace(/_/g, " ")), rows.slice(0, max).map(r => keys.map(k => fmtCell(r[k]))), { size: 7 });
  if (rows.length > max) P.para(`${rows.length - max} more row(s) in the Excel annexure.`, { size: 7.5, color: PDF_GREY });
}
const findRef = () => { const m = {}; ["A", "B", "C"].filter(k => S.results[k]).forEach(k => S.results[k].tests.forEach((T, i) => T.findings.forEach((f, j) => m[f.key] = `${k}${String(i + 1).padStart(2, "0")}.${j + 1}`))); return m; };
const reviewText = f => { const s = S.findingStatus[f.key]; return s ? s.status + (s.reason ? ` - ${s.reason}` : "") : "Open"; };
const recLabel = () => "Recommendation";

function scopeSection(P, n, tests) {
  const e = S.eng;
  P.h1(`${n}. Engagement, scope and standards`);
  P.para(e.objectives || DEFAULT_OBJ.internal);
  if (S.eng.letter || S.eng.note) P.para(letterCitation(), { size: 8.5, italic: true });
  const scopes = S.config.scopes.filter(s => e.scopes.includes(s.id)).map(s => s.name);
  if (scopes.length) P.para("Areas in scope: " + scopes.join(", ") + ".");
  const std = [...new Set(tests.flatMap(t => String(modeRefs(t)).split(/,\s*/)))].filter(Boolean);
  P.para("Standards referred to: " + std.join(", ") + ".");
  P.h2("Data used");
  P.table(["#", "File", "Document type", "Rows used", "SHA-256 (first 16)"], usedFiles().map((f, i) => [i + 1, f.name, docName(f.docType), f.prep && f.prep.records ? f.prep.records.length.toLocaleString("en-IN") : f.prep && f.prep.kind === "mis" ? "MIS figures" : f.prep && f.prep.kind === "statement" ? "Statement lines" : "", (f.hash || "").slice(0, 16)]), { size: 7.5 });
  const conv = usedFiles().filter(f => f.docType === "converted_source");
  if (conv.length) P.para(`${conv.length} source(s) were converted from pictures or scans outside the tool and verified only by control totals: ${conv.map(f => f.name).join(", ")}.`, { size: 8.5, italic: true });
}

function corePdf(id) {
  const R = S.results[id], refs = findRef(), P = newPdf(`Report ${id}`), title = `Report ${id} - ${REPORT_TITLES[id]}`;
  cover(P, title, `${R.tests.filter(t => t.status === "Performed").length} of ${R.tests.length} tests performed`, "Engagement file and management (restricted matters reported only to the Audit Committee)");
  scopeSection(P, 1, R.tests);
  P.h1("2. Coverage");
  P.table(["Ref", "Test", "Standards", "Status", "Red flags"], R.tests.map((t, i) => [`${id}${String(i + 1).padStart(2, "0")}`, t.title, modeRefs(t), t.status + (t.reason ? ` - ${t.reason}` : ""), t.status === "Performed" ? t.findings.length : "-"]), { size: 7.5, cols: { 0: { cellWidth: 11 }, 4: { cellWidth: 15, halign: "right" } } });
  P.h1("3. Summary of red flags");
  const all = R.tests.flatMap(t => t.findings);
  if (!all.length) P.para("No red flags were raised by the tests performed.");
  else P.table(["Ref", "Red flag", "Severity", "Area", "Amount (Rs)", "Review status"], all.map(f => f.restricted ? [refs[f.key], "Restricted matter - reported separately to the Audit Committee", f.sev, "", "", ""] : [refs[f.key], f.title, f.sev, f.dept, f.amount ? rs0(f.amount).replace("Rs ", "") : "", fstatus(f)]), { size: 7.5, cols: { 0: { cellWidth: 13 }, 2: { cellWidth: 15 }, 4: { halign: "right", cellWidth: 24 } },
    didParseCell: d => { if (d.section === "body" && d.column.index === 2) d.cell.styles.textColor = d.cell.raw === "High" ? [180, 35, 24] : d.cell.raw === "Medium" ? [181, 71, 8] : [80, 80, 80]; } });
  P.h1("4. Results by test");
  R.tests.forEach((t, i) => {
    if (id === "A" && (i === 0 || R.tests[i - 1].cycle !== t.cycle)) { P.ensure(20); P.para(t.cycle.toUpperCase(), { bold: true, size: 10, color: PDF_GREY, gap: 1 }); }
    P.h2(`${id}${String(i + 1).padStart(2, "0")} ${t.title}${t.nature ? ` [${t.nature}]` : ""}`);
    P.para(`${modeRefs(t)}${t.cycle ? " - " + t.cycle : ""} - ${t.status}${t.reason ? ": " + t.reason : ""}`, { size: 8, color: PDF_GREY, gap: 1 });
    P.para(t.what, { size: 8.5 });
    (t.info || []).forEach(x => P.bullet(x));
    (t.tables || []).forEach(tb => { P.h3(tb.title); if (tb.bars) P.bars(tb.bars); rowsTable(P, tb.rows, tb.full ? 60 : 12); });
    if (t.status === "Performed" && !t.findings.length) P.para("No red flags.", { italic: true, color: [3, 122, 72] });
    t.findings.forEach(f => {
      if (f.restricted) { P.para(`${refs[f.key]} Restricted matter (${f.sev}) - reported separately to the Audit Committee.`, { bold: true }); return; }
      P.h3(`${refs[f.key]} [${f.sev}] ${f.title}`);
      P.para(detailText(f), { size: 8.5, gap: 1 });
      P.para(`${f.amount ? "Amount involved: " + rs(f.amount) + " - " : ""}Area: ${f.dept} - Review: ${reviewText(f)}`, { size: 8, color: PDF_GREY, gap: 1 });
      if (f.digits) P.benford(f.digits); else rowsTable(P, f.rows, 6);
      if (evidenceList(f.key).length) P.para("Evidence attached: " + evidenceList(f.key).join("; "), { size: 8, color: PDF_GREY });
      if (REC[t.id]) P.para(`${recLabel()}: ${REC[t.id]}`, { size: 8.5, italic: true });
    });
    P.y += 2;
  });
  P.h1("5. Limitations");
  const D = S.results.D || buildReportD(); D.summary.limitations.forEach(l => P.bullet(l));
  signBlock(P);
  return finishPdf(P, title);
}

function reportDPdf() {
  const D = buildReportD(), P = newPdf("Report D"), title = "Report D - Risk Ranking & Executive Summary", live = D.all.filter(x => !x.explained).sort((a, b) => b.score - a.score);
  cover(P, title, `Overall risk indication: ${D.overall}`, "Audit Committee (CONFIDENTIAL - includes restricted matters)");
  P.h1("1. Executive summary");
  D.summary.paras.slice(0, 2).forEach(p => P.para(p)); P.h3("Top risks"); D.summary.bullets.forEach((b, i) => P.para(`${i + 1}. ${b}`, { indent: 3, gap: 1 })); P.y += 2; D.summary.paras.slice(2).forEach(p => P.para(p));
  P.h1("2. Risk rating by area");
  P.table(["Area", "Rating", "High", "Medium", "Low", "Amount involved", "Tests performed"], D.areas.map(a => [a.area, a.rating, a.high || "", a.medium || "", a.low || "", a.amount ? rs0(a.amount) : "", a.tests]), { size: 8.5,
    didParseCell: d => { if (d.section === "body" && d.column.index === 1) d.cell.styles.textColor = d.cell.raw === "High" ? [180, 35, 24] : d.cell.raw === "Medium" ? [181, 71, 8] : [80, 80, 80]; } });
  P.para("Amounts can overlap where several tests flag the same transaction, so they are not added into one total.", { size: 8, color: PDF_GREY });
  P.h1("3. Risk register");
  P.table(["#", "Ref", "Red flag", "Score", "Priority", "Area", "Amount (Rs)", "Goes to"], live.map((x, i) => [i + 1, x.ref, (x.f.restricted ? "[Restricted] " : "") + x.f.title, x.score, x.priority, x.f.dept, x.f.amount ? rs0(x.f.amount).replace("Rs ", "") : "", x.recipients.join(", ")]), { size: 7, cols: { 0: { cellWidth: 7 }, 1: { cellWidth: 12 }, 3: { cellWidth: 11, halign: "right" }, 6: { halign: "right", cellWidth: 20 } } });
  P.h1("4. Linked red flags");
  P.para("Groups of red flags where different tests point to the same party, user, document, account or stock class. Independent tests corroborating each other raise the risk.", { size: 8.5 });
  D.clusters.forEach((c, i) => { P.h3(`Group ${i + 1}: ${c.shared.slice(0, 4).map(entLabel).join(", ")} - group score ${c.score}`); c.members.forEach(x => P.bullet(`${x.ref} ${x.f.title} (${x.explained ? "explained" : "score " + x.score})`)); P.y += 1; });
  P.h1("5. Matters escalated to the Audit Committee");
  const esc_ = live.filter(x => x.recipients.includes("Audit Committee"));
  P.table(["Ref", "Red flag", "Score", "Escalation note"], esc_.map(x => [x.ref, (x.f.restricted ? "[Restricted] " : "") + x.f.title, x.score, x.note || "High score."]), { size: 7.5 });
  P.h2("Restricted matters in detail");
  live.filter(x => x.f.restricted).forEach(x => { P.h3(`${x.ref} [${x.f.sev}] ${x.f.title}`); P.para(detailText(x), { size: 8.5, gap: 1 }); P.para(`${x.f.amount ? "Amount involved: " + rs(x.f.amount) + " - " : ""}Review: ${reviewText(x.f)}`, { size: 8, color: PDF_GREY, gap: 1 }); rowsTable(P, x.f.rows, 6); if (REC[x.test]) P.para(`${recLabel()}: ${REC[x.test]}`, { size: 8.5, italic: true }); });
  P.h1("6. Distribution of the reports");
  const depts = [...new Set(live.map(x => x.f.dept))];
  P.table(["Area", "Department head", "CFO", "CEO", "Audit Committee"], depts.map(d => { const fx = live.filter(x => x.f.dept === d); return [d, ...RECIPIENTS.map(r => fx.filter(x => x.recipients.includes(r)).length || "")]; }), { size: 8.5 });
  P.para("Department heads receive only their own area and never restricted matters. Matters naming a director or the CFO's user are not sent to that person.", { size: 8, color: PDF_GREY });
  P.h1("7. Coverage");
  P.table(["Report", "Performed", "Not performed", "Not performed - reason"], ["A", "B", "C"].filter(k => S.results[k]).map(k => { const T = S.results[k].tests; return [`${k} - ${REPORT_TITLES[k]}`, T.filter(t => t.status === "Performed").length, T.filter(t => t.status !== "Performed").length, T.filter(t => t.status !== "Performed").map(t => `${t.title}: ${t.reason}`).join("; ")]; }), { size: 8 });
  P.h2("Engagement timeline"); P.table(["Milestone", "Standards", "Target", "Achieved", "Delay"], timelineRows(), { size: 8 });
  P.h1("8. How the risk score works");
  const t = TH();
  P.para(`Score out of 100 = severity (High 40, Medium 25, Low 10) + amount against materiality of ${rs0(D.mat.value)} (${D.mat.basis}): at or above 25, half 18, a tenth 10, smaller 4 + corroboration (8 for each other test flagging the same party, user, document, account or stock class, up to 20) + restricted matter 10 + senior management involved 5 + around the year end 5 + repeat of an earlier observation (same type of issue) ${t.repeatScore || 10}. For the team's own observations, the priority is the internal auditor's rating, and the score is raised to that priority's threshold where needed. Priority High at ${t.highScore} or more, Medium at ${t.mediumScore} or more. Red flags explained on review drop out. The risk score is rule-based and explainable; it does not use the machine-learning score of Report C or any online AI service.`, { size: 8.5 });
  P.h1("9. Limitations"); D.summary.limitations.forEach(l => P.bullet(l));
  signBlock(P);
  return finishPdf(P, "Report D - Audit Committee");
}

function readerPdf(reader, dept) {
  const D = buildReportD(), live = D.all.filter(x => !x.explained && !x.f.restricted).sort((a, b) => b.score - a.score);
  const items = dept ? live.filter(x => x.f.dept === dept && x.recipients.includes("Department head")) : live.filter(x => x.recipients.includes(reader));
  const title = dept ? `Action report - ${dept}` : `Management report - ${reader}`, P = newPdf(title);
  cover(P, title, `${items.length} red flag(s) for action`, dept ? (DEPT_HEAD[dept] || "Head - " + dept) : reader);
  P.h1("1. Purpose");
  P.para(dept ? `This report lists the red flags from the data analytics that relate to ${dept}. Please review each item, record your response, the person responsible and a target date, and return it to the internal audit team.` : `This report summarises the red flags routed to the ${reader}. Detailed action reports have been issued to the department heads.`);
  if (!dept) {
    P.h2("Executive summary"); D.summary.paras.filter(p => !/restricted matter/i.test(p)).forEach(p => P.para(p));
    P.h2("Risk rating by area"); P.table(["Area", "Rating", "High", "Medium", "Low"], D.areas.map(a => [a.area, a.rating, a.high || "", a.medium || "", a.low || ""]), { size: 8.5 });
  }
  P.h1("2. Summary");
  if (!items.length) P.para("No red flags for this reader.");
  else P.table(["Ref", "Red flag", "Priority", "Score", "Amount (Rs)"], items.map(x => [x.ref, x.f.title, x.priority, x.score, x.f.amount ? rs0(x.f.amount).replace("Rs ", "") : ""]), { size: 7.5, cols: { 3: { halign: "right", cellWidth: 12 }, 4: { halign: "right", cellWidth: 24 } } });
  P.h1("3. Red flags and responses");
  items.forEach(x => {
    P.h2(`${x.ref} [${x.priority}, score ${x.score}] ${x.f.title}`);
    P.para(detailText(x), { size: 8.5, gap: 1 });
    P.para(`${x.f.amount ? "Amount involved: " + rs(x.f.amount) + " - " : ""}Area: ${x.f.dept} - Source: ${x.f.obs ? `auditor's observation (${x.f.obs.method.toLowerCase()})` : `Report ${x.report}, ${x.testTitle}`}`, { size: 8, color: PDF_GREY, gap: 1 });
    rowsTable(P, x.f.rows, 5);
    if (REC[x.test]) P.para(`${recLabel()}: ${REC[x.test]}`, { size: 8.5, italic: true });
    const rsp = S.responses[x.f.key];
    if (rsp && rsp.response) P.table(["Management response", "Action owner", "Target date", "Status"], [[rsp.response, rsp.owner || "", rsp.target ? fmtD(rsp.target) : "", rsp.status || ""]], { size: 8.5 });
    else if (dept) { P.box("Management response", 18); P.table(["Action owner", "Target date", "Status"], [["", "", ""]], { size: 9, cols: { 0: { minCellHeight: 8 } } }); }
  });
  signBlock(P);
  return finishPdf(P, title);
}

function pdfCatalogue() {
  if (!S.results || !S.results.A) return [];
  const D = buildReportD(), live = D.all.filter(x => !x.explained && !x.f.restricted), list = [];
  ["A", "B", "C"].filter(k => S.results[k]).forEach(k => list.push({ id: "core" + k, name: `Report ${k} - ${REPORT_TITLES[k]}`, to: "Engagement file / management", n: S.results[k].tests.reduce((a, t) => a + t.findings.length, 0), make: () => corePdf(k) }));
  list.unshift({ id: "memo", name: "Use of Tools Memorandum (SIA 240)", to: "Engagement file", make: toolMemoPdf });
  list.unshift({ id: "consM", name: "Internal Audit Report - Management (consolidated)", to: "CEO, CFO, heads of department", n: D.all.filter(x => !x.explained && !x.f.restricted).length, make: () => consolidatedPdf(false) });
  list.unshift({ id: "consB", name: "Internal Audit Report - Board / Audit Committee (consolidated)", to: "Board / Audit Committee (confidential)", n: D.all.filter(x => !x.explained).length, make: () => consolidatedPdf(true) });
  list.push({ id: "D", name: "Report D - Risk Ranking & Executive Summary", to: "Audit Committee (confidential)", n: D.all.filter(x => !x.explained).length, make: reportDPdf });
  ["CEO", "CFO"].forEach(r => list.push({ id: r, name: `Management report - ${r}`, to: r, n: live.filter(x => x.recipients.includes(r)).length, make: () => readerPdf(r) }));
  [...new Set(live.map(x => x.f.dept))].forEach(d => list.push({ id: "dept:" + d, name: `Action report - ${d}`, to: DEPT_HEAD[d] || "Head - " + d, n: live.filter(x => x.f.dept === d && x.recipients.includes("Department head")).length, make: () => readerPdf(null, d) }));
  return list;
}
const pdfFileName = it => `AuditPrism_${(S.eng.entity || "Engagement").replace(/[^A-Za-z0-9]+/g, "_").slice(0, 30)}_${it.name.replace(/[^A-Za-z0-9]+/g, "_").replace(/_+$/, "")}${pdfIsFinal() ? "" : "_DRAFT"}.pdf`;

function renderReports() {
  const v = $("#view-reports");
  if (!S.results || !S.results.A) { v.innerHTML = `<h2>PDF reports</h2><div class="warnbox">Run the tests first on the Tests &amp; reports page.</div>`; return; }
  const cat = pdfCatalogue(), checks = signoffChecks(), fin = pdfIsFinal();
  const bd = $("#draftBadge"); if (bd) { bd.textContent = fin ? "FINAL" : "DRAFT"; bd.title = fin ? "Reports issued as FINAL after Review & sign-off. Reopening a high-priority red flag returns them to DRAFT." : "Reports are drafts until Review & sign-off is completed and \"Issue as FINAL\" is chosen on the PDF reports page."; bd.style.background = fin ? "#e7f6ec" : ""; bd.style.color = fin ? "#067647" : ""; }
  v.innerHTML = `<h2>PDF reports</h2><p class="lead">Every report is made on this computer. Reports carry a DRAFT watermark until the review is complete and you choose to issue them as final.</p>
  <div class="card"><h3>Review and sign-off (SIA 260, QSIA 1)</h3>
    ${checks.map(c => `<div style="margin:4px 0">${c.ok ? "✅" : "❌"} ${esc(c.text)}${c.ok ? "" : ` <a href="#" data-gofix="${c.go}">${esc(c.fix)} →</a>`}</div>`).join("")}
    ${selfReview() ? `<div style="margin:4px 0;color:#b54708">⚠ The reviewer is the same person as the preparer. Allowed, but under SIA 260 para 4.1 the Chief Internal Auditor / Engagement Partner is responsible for review, so a separate reviewer is better practice; the reports will say "self-review".</div>` : ""}
    <div class="row" style="gap:14px;margin-top:10px"><div class="f"><span>Review date</span>${periodPicker("soDate", S.signoff.reviewDate || "")}</div>
      <label class="row" style="gap:6px;margin-top:16px"><input type="checkbox" id="soFinal" ${S.signoff.final ? "checked" : ""} ${checks.every(c => c.ok) ? "" : "disabled"}> Issue as FINAL (remove the DRAFT watermark)</label></div>
    <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap">
      <label class="f">Signed by: Chief Internal Auditor / Engagement Partner<input type="text" id="soPartner" value="${esc(S.signoff.partner || "")}" style="width:240px"></label>
      <label class="f">Place <span class="note">(optional, printed next to the report date)</span><input type="text" id="soPlace" value="${esc(S.signoff.place || "")}" placeholder="e.g. Pune" style="width:140px"></label>
      <label class="f">UDIN <span class="note">(optional; only if signed by a practising CA firm, not an in-house CIA)</span><input type="text" id="soUdin" value="${esc(S.signoff.udin || "")}" placeholder="e.g. 26123456ABCDEF1234" style="width:200px"></label>
      <div class="f"><span>Fieldwork completed on</span>${periodPicker("soField", S.signoff.fieldwork || "")}</div>
      <div class="f"><span>Draft circulated to management on</span>${periodPicker("soDraft", S.signoff.draftDate || "")}</div></div>
    ${S.signoff.fieldwork && S.signoff.reviewDate && daysBetween(S.signoff.fieldwork, S.signoff.reviewDate) > 30 ? `<div class="warnbox">The report date is ${daysBetween(S.signoff.fieldwork, S.signoff.reviewDate)} days after fieldwork was completed. SIA 310 para 4.5(a) expects issue within 30 days unless otherwise agreed in writing.</div>` : ""}
    <div style="margin-top:10px"><b>Conformance statement</b> <span class="note">(SIA 310 para 4.6; the reviewer's assertion, printed in the Internal Audit Report)</span>
      <label class="row" style="gap:6px;margin-top:4px"><input type="radio" name="conf" value="full" ${S.signoff.conformance === "full" ? "checked" : ""}> ${esc(CONFORMANCE_TEXT)}</label>
      <label class="row" style="gap:6px"><input type="radio" name="conf" value="exceptions" ${S.signoff.conformance === "exceptions" ? "checked" : ""}> Conducted in accordance with the Standards on Internal Audit, except for the following departures:</label>
      <textarea id="confExc" placeholder="Describe each departure and its reason" ${S.signoff.conformance === "exceptions" ? "" : "disabled"}>${esc(S.signoff.exceptions || "")}</textarea></div>
    <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap"><label class="f" style="flex:1;min-width:280px">Other matters for the report (optional; printed as a section of the Internal Audit Report)<textarea id="soOther" rows="2" placeholder="General remarks the internal auditor wants to report">${esc(S.signoff.otherMatters || "")}</textarea></label>
      <label class="f" style="flex:1;min-width:280px">Limitations encountered during the audit (SIA 310 para 4.2; printed under Limitations)<textarea id="soLimits" rows="2" placeholder="e.g. Fixed asset register not provided; plant visit not possible">${esc(S.signoff.limits || "")}</textarea></label></div>
    <div class="note">Status of the reports: <b>${fin ? "FINAL" : "DRAFT"}</b>${checks.every(c => c.ok) ? "" : ". All the checks above must be met before the reports can be issued as final."}</div></div>
  <div class="card" style="padding:0"><div class="row" style="padding:14px 16px 6px"><h3 style="margin:0">Reports</h3><span class="spacer"></span><button class="btn primary small" id="pdfAll">Download all (zip)</button></div>
  <table class="t"><thead><tr><th>Report</th><th>For</th><th class="num">Red flags</th><th></th></tr></thead><tbody>
  ${cat.map((it, i) => `<tr><td><b>${esc(it.name)}</b></td><td class="note">${esc(it.to)}</td><td class="num">${it.n ?? ""}</td><td style="text-align:right"><button class="btn ghost small" data-pdf="${i}">Download PDF</button></td></tr>`).join("")}
  </tbody></table><p class="note" style="padding:0 16px 12px">Restricted matters appear only in Report D. Department action reports leave space for the management response, action owner and target date.</p></div>`;
  v.querySelectorAll("[data-gofix]").forEach(a => a.onclick = ev => { ev.preventDefault(); const g = a.dataset.gofix; if (g === "reportD") { curReport = "D"; show("tests"); } else show(g); });
  [["soOther", "otherMatters", "Other matters"], ["soLimits", "limits", "Limitations encountered"]].forEach(([id, k, lbl]) => { const el = $("#" + id); if (el) el.onchange = () => { S.signoff[k] = el.value; logEvent(lbl, el.value.slice(0, 200)); if (S.results && S.results.D) buildReportD(); }; });
  { const el = $("#soPartner"); if (el) el.onchange = () => { S.signoff.partner = el.value; logEvent("Signing partner / CIA", el.value); renderReports(); }; }
  { const el = $("#soUdin"); if (el) el.onchange = () => { S.signoff.udin = el.value.trim(); logEvent("UDIN", el.value.trim() || "cleared"); renderReports(); }; }
  { const el = $("#soPlace"); if (el) el.onchange = () => { S.signoff.place = el.value.trim(); logEvent("Place", el.value.trim() || "cleared"); renderReports(); }; }
  [["soField", "fieldwork", "Fieldwork completed"], ["soDraft", "draftDate", "Draft circulated to management"]].forEach(([id, k, lbl]) => bindDateField(id, val => { if (val && val > nowIso().slice(0, 10)) { toast(`${lbl} cannot be a future date`); renderReports(); return; } S.signoff[k] = val; logEvent(lbl, val ? fmtDate(val) : "cleared"); renderReports(); }));
  v.querySelectorAll("[name=conf]").forEach(r => r.onchange = () => { S.signoff.conformance = r.value; logEvent("Conformance statement", r.value === "full" ? "Full conformance with the SIAs" : "Conformance with exceptions"); renderReports(); });
  if ($("#confExc")) $("#confExc").onchange = ev => { S.signoff.exceptions = ev.target.value; logEvent("Conformance exceptions recorded", ev.target.value.slice(0, 200)); renderReports(); };
  bindDateField("soDate", val => { if (val && val > nowIso().slice(0, 10)) { toast("Review date cannot be a future date"); renderReports(); return; } S.signoff.reviewDate = val; logEvent("Review date set", val ? fmtDate(val) : "cleared"); renderReports(); });
  $("#soFinal").onchange = ev => {
    if (ev.target.checked) { const bl = blankTargets();
      if (bl.length && !confirm(`${bl.length} milestone target date(s) are not filled in: ${bl.map(m => m.label).join(", ")}.\n\nOK: continue. Each blank is shown in the reports as "Planned: not set (actual date used)", so no milestone is shown as achieved on time without a plan.\nCancel: go back and fill in the dates on the Engagement page.`)) {
        ev.target.checked = false; show("setup"); setTimeout(() => { const c = $("#mst_" + bl[0].id + "_d"); if (c) { c.scrollIntoView({ block: "center" }); c.focus(); } }, 50); return; }
      S.signoff.msAuto = bl.map(m => m.id); if (bl.length) logEvent("Milestone targets not set", `Actual dates used for: ${bl.map(m => m.label).join(", ")}`); }
    if (ev.target.checked && !S.signoff.reviewDate) { S.signoff.reviewDate = new Date().toISOString().slice(0, 10); } S.signoff.final = ev.target.checked; logEvent(ev.target.checked ? "Reports issued as FINAL" : "Reports set back to DRAFT", `Reviewer ${S.eng.reviewedBy}`); renderReports(); };
  v.querySelectorAll("[data-pdf]").forEach(b => b.onclick = () => { const it = cat[+b.dataset.pdf]; b.disabled = true; b.textContent = "Making…";
    setTimeout(() => { try { const doc = it.make(); doc.save(pdfFileName(it)); logEvent("PDF downloaded", `${it.name} (${pdfIsFinal() ? "FINAL" : "DRAFT"}, ${doc.getNumberOfPages()} pages)`); } catch (e) { console.error(e); alert("Could not make the PDF: " + e.message); } b.disabled = false; b.textContent = "Download PDF"; }, 30); });
  $("#pdfAll").onclick = () => { const b = $("#pdfAll"); b.disabled = true; b.textContent = "Making the reports…";
    setTimeout(async () => { try { const z = new JSZip(); cat.forEach(it => z.file(pdfFileName(it), it.make().output("arraybuffer"))); const blob = await z.generateAsync({ type: "blob" });
      download(`AuditPrism_Reports_${(S.eng.entity || "Engagement").replace(/[^A-Za-z0-9]+/g, "_").slice(0, 30)}${pdfIsFinal() ? "" : "_DRAFT"}.zip`, blob); logEvent("All PDF reports downloaded", `${cat.length} reports (${pdfIsFinal() ? "FINAL" : "DRAFT"})`); }
      catch (e) { console.error(e); alert("Could not make the reports: " + e.message); } b.disabled = false; b.textContent = "Download all (zip)"; }, 30); };
}

function toolMemoPdf() {
  const P = newPdf("Use of Tools Memorandum"), e = S.eng, t = TH(), defs = window.AP_THRESHOLDS || {}, D = buildReportD(), c = standardsCount();
  cover(P, "Use of Tools Memorandum", "Use of AuditPrism AI in this internal audit (SIA 240, Use of Tools)", "Engagement file (SIA 240 paras 4.1 and 4.5)");
  P.h1("1. Purpose and planning (SIA 240 para 4.1)");
  P.para(`AuditPrism AI was used to run data analytics over the full populations provided for ${e.entity}, ${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)}, in line with the engagement objectives: ${e.objectives || DEFAULT_OBJ.internal}`);
  P.para("Tools are most useful where volumes are large and where automation can detect trends, anomalies and exceptions (SIA 240 para A1(b)). The tests were chosen according to the areas in scope and the data available; tests without data are reported as not performed.");
  P.h1("2. Tool identification");
  P.kv([["Tool", "AuditPrism AI - offline, single HTML file, no installation"], ["Version", APP_VERSION], ["Build", typeof BUILD_INFO !== "undefined" ? BUILD_INFO : "-"], ["Standards", SIA_COMPENDIUM], ["Standards helped with", `Specific requirements of ${c.sia} of ${c.siaTotal} SIAs and ${c.qsia.join(", ")} (see the Standards page); not addressed: ${STANDARDS.filter(s => !s.support).map(s => s.id).join(", ")}`], ["Bundled libraries", "SheetJS 0.18.5, JSZip 3.10.1, pdf.js 3.11.174, jsPDF 2.5.1, jsPDF-AutoTable 3.8.2"]]);
  P.h1("3. Data security and confidentiality (SIA 240 para 4.4)");
  ["All processing runs in the browser on the auditor's computer; no file or result is uploaded to any server or online AI service.", "Source files are read-only and fingerprinted with SHA-256, so any later change can be detected.", "Passwords for protected files are used only in memory and never stored.", "This supports compliance with data-protection requirements such as the Digital Personal Data Protection Act, 2023 (SIA 240 para A4).", "The learning file used to read earlier audit reports holds words taken from client reports; it is kept on this computer and should be treated as confidential if it is used for other engagements."].forEach(x => P.bullet(x));
  P.h1("4. Inputs (SIA 240 para A5)");
  if (S.eng.letter || S.eng.note) P.para(letterCitation(), { size: 8.5 });
  P.table(["#", "File", "Document type", "Rows used", "SHA-256 (first 16)"], usedFiles().map((f, i) => [i + 1, f.name, docName(f.docType), f.prep && f.prep.records ? f.prep.records.length.toLocaleString("en-IN") : "", (f.hash || "").slice(0, 16)]), { size: 7.5 });
  if (S.prior.reports.length) { P.para("Earlier audit reports read for the follow-up (points are suggested from each report's structure and keyword lists, and confirmed by the internal auditor):", { size: 8.5 });
    P.table(["#", "Report", "Type", "Year", "Points kept", "Pages read", "SHA-256 (first 16)"], S.prior.reports.map((r, i) => [i + 1, r.name, r.type, r.year || "", S.prior.items.filter(x => x.reportId === r.id && x.confirmed).length, r.pages ? `${r.pagesRead} of ${r.pages}` : "", (r.hash || "").slice(0, 16)]), { size: 7.5 });
    const L = S.prior.learn, nw = Object.values(L.cycles).reduce((a, o) => a + Object.keys(o).length, 0) + Object.values(L.tests).reduce((a, o) => a + Object.keys(o).length, 0);
    P.para(`Learning applied: ${nw} learned keyword weight(s) and ${L.rejected.length} rejected pattern(s)${S.log.some(l => l.event === "Learning file loaded") ? ", including a learning file loaded from an earlier engagement" : ""}.`, { size: 8.5 }); }
  P.h1("5. Configuration and test parameters (SIA 240 para 4.5)");
  P.para("Thresholds used in this run. Values changed from the defaults are marked.", { size: 8.5 });
  P.table(["Parameter", "Value used", "Changed?"], Object.entries(t).filter(([k]) => !k.startsWith("_")).map(([k, v]) => [k, typeof v === "object" ? JSON.stringify(v) : v, k in defs && JSON.stringify(defs[k]) !== JSON.stringify(v) ? "Changed" : ""]), { size: 7 });
  P.h1("6. Validation of the tool (SIA 240 para 4.2)");
  if (VALIDATION) P.para(`Before use, the build was validated against known outcomes (SIA 240 para A2(b)): on the synthetic data set "${VALIDATION.dataset}" with ${VALIDATION.planted} planted anomalies, it detected ${VALIDATION.detected} of ${VALIDATION.planted} (run ${VALIDATION.date}, version ${VALIDATION.version}). The alternate-format set gave: ${VALIDATION.setB}.`);
  else P.para("No validation results are bundled with this build.");
  const ctl = usedFiles().filter(f => f.prep && f.prep.checks).flatMap(f => f.prep.checks.map(k => [f.name, k.name || k.label || "", ({ ok: "Agreed", pass: "Passed", warn: "Warning", fail: "Failed", info: "Info" })[k.level] || k.level, k.detail || ""])).slice(0, 40);
  if (ctl.length) { P.para("Completeness and accuracy checks on this engagement's data (control totals, debits = credits, printed totals, opening and closing balances):", { size: 8.5 }); P.table(["File", "Check", "Result", "Detail"], ctl, { size: 7 }); }
  P.h1("7. Outcomes and professional judgement (SIA 240 para 4.6)");
  const all = D.all, st = s => all.filter(x => x.status === s).length;
  P.table(["", "Count"], [["Tests performed", `${D.coverage.performed} of ${D.coverage.tests.length}`], ["Red flags raised", all.length], ["Agreed - included in report", st(FSTATUS.internal[1])], ["Explained - not an issue", st(FSTATUS.internal[2])], ["Still open", st("Open")], ["Overall risk indication", D.overall]], { size: 8.5 });
  P.para("Automated outputs are not to be relied on alone: each red flag needs review with documents and explanations, followed up by sampling, walkthroughs or corroboration as the internal auditor judges necessary (SIA 240 para A6). The table above shows the review status of the red flags at the date of this memorandum; the tool records the auditor's decision and reason but cannot confirm what documents were examined.");
  P.h1("8. Limitations (SIA 240 para 4.5(b))");
  D.summary.limitations.forEach(l => P.bullet(l));
  D.coverage.tests.filter(x => x.status !== "Performed").forEach(x => P.bullet(`Not performed: ${x.title} - ${x.reason}`));
  P.h1("9. Engagement timeline (SIA 130 para 4.5)"); P.table(["Milestone", "Standards", "Target", "Achieved", "Delay"], timelineRows(), { size: 8 });
  const lc = verifyLog(); P.h1("10. Run log (SIA 250, SIA 240 para A7(b))");
  P.para(`${S.log.length} log entries. Integrity check of the hash-chained log: ${lc.ok ? "intact" : "BROKEN at entry " + (lc.at + 1)}. The full log is in the evidence download.`);
  signBlock(P);
  return finishPdf(P, "Use of Tools Memorandum (SIA 240)");
}

// ---------------------------------------------------------------- consolidated internal audit report (SIA 310)
// A clean front page for the Internal Audit Report (SIA 310 para 4.2: title and reference, addressee, date); preparer and reviewer details are on the sign-off page
function reportCover(P, ref, addressee, board) {
  const doc = P.doc, e = S.eng, fin = pdfIsFinal();
  doc.setFillColor(...PDF_BLUE); doc.rect(0, 0, 210, 8, "F");
  doc.setTextColor(...PDF_BLUE); doc.setFont("helvetica", "bold"); doc.setFontSize(12); doc.text(pdfText(e.entity || ""), 105, 60, { align: "center" });
  doc.setFontSize(26); doc.text("Internal Audit Report", 105, 82, { align: "center" });
  doc.setFont("helvetica", "normal"); doc.setFontSize(12); doc.setTextColor(60);
  doc.text(pdfText(e.area || "Internal audit"), 105, 94, { align: "center" });
  doc.text(pdfText(`for the period ${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)}`), 105, 102, { align: "center" });
  doc.setDrawColor(...PDF_BLUE); doc.setLineWidth(0.5); doc.line(60, 112, 150, 112);
  doc.setFontSize(10.5); doc.setTextColor(0);
  [["Report reference", ref], ["Report date", S.signoff.reviewDate && fin ? fmtD(S.signoff.reviewDate) : "Draft – to be dated on issue"]]
    .concat((S.signoff.place || "").trim() ? [["Place", S.signoff.place.trim()]] : [])
    .concat([["Addressed to", addressee], ["Issued by", S.signoff.partner ? `${S.signoff.partner}, Chief Internal Auditor / Engagement Partner` : "Chief Internal Auditor / Engagement Partner"]])
    .concat((S.signoff.udin || "").trim() ? [["UDIN", S.signoff.udin.trim()]] : [])
    .forEach(([k, v], i) => { doc.setFont("helvetica", "bold"); doc.text(pdfText(k), 40, 128 + i * 9); doc.setFont("helvetica", "normal"); doc.text(doc.splitTextToSize(pdfText(v), 110), 80, 128 + i * 9); });
  doc.setFont("helvetica", "bold"); doc.setFontSize(10); doc.setTextColor(180, 35, 24);
  doc.text(board ? "CONFIDENTIAL – Board and Audit Committee only" : "CONFIDENTIAL – for management use", 105, 185, { align: "center" });
  doc.setTextColor(0); doc.addPage(); P.y = 22;
}
function riskImplication(x) {
  if (x.f.obs) return x.f.obs.risk || "To be assessed by the internal auditor.";
  const m = TEST_META[x.test] || {};
  if (m.cycle === "Compliance") return "Disallowance, interest, penalty or loss of tax credit, and reputational risk with authorities.";
  if (m.nature === FRI) return "Possible loss of assets or misstatement through deliberate override or abuse of controls; needs verification with documents.";
  if (m.nature === IRR) return "May indicate a control breakdown that can lead to error, loss or leakage if it continues.";
  return { "Inventory": "Misstated inventory and cost of sales; possible loss of stock.", "Treasury": "Loss of funds or misstated bank and cash balances.", "Order-to-Cash": "Misstated revenue and receivables; recovery risk.", "Procure-to-Pay": "Overpayment, duplicate payment or misstated payables." }[m.cycle] || "Misstatement of the financial information reported to management and the Board.";
}
function consolidatedPdf(board) {
  const D = buildReportD(), e = S.eng, c = standardsCount(), title = "Internal Audit Report";
  const live = D.all.filter(x => !x.explained && (board || (!x.f.restricted && !/CFO's user/.test(x.note || "")))).sort((a, b) => b.score - a.score);
  const cyc = x => x.f.cycle || (TEST_META[x.test] || {}).cycle || "Other", isComp = x => cyc(x) === "Compliance" || !!(TEST_META[x.test] || {}).laws;
  const P = newPdf(title);
  const reportRef = `${e.ref || "IA"}/IAR/${board ? "B" : "M"}`, addressee = board ? "The Board of Directors and the Audit Committee" : "The Chief Executive Officer and the management";
  reportCover(P, reportRef, addressee, board);
  P.para(`Fieldwork completed: ${S.signoff.fieldwork ? fmtD(S.signoff.fieldwork) : "-"} · Draft circulated to management: ${S.signoff.draftDate ? fmtD(S.signoff.draftDate) : "-"}`, { size: 8.5, color: PDF_GREY });
  P.h1("Distribution");
  P.table(["Recipient", "Version", "Purpose"], (board ? [["Audit Committee / Board of Directors", "Board (this report)", "Oversight; restricted matters (SIA 290)"]] : []).concat([["Chief Executive Officer", "Management", "Action and monitoring"], ["Chief Financial Officer", "Management", "Action on finance, reporting and compliance matters"], ["Heads of department", "Department action reports", "Responses, owners and target dates"]]), { size: 8.5 });
  P.h1("1. Executive summary");
  D.summary.paras.filter(p => board || !/restricted matter/i.test(p)).forEach(p => P.para(p));
  if (!board) P.para("Restricted matters, and matters involving the CFO's own user ID, are reported separately to the Audit Committee (SIA 290) and are not included in this version.", { size: 8.5, italic: true });
  P.h3("Key messages"); live.slice(0, 6).forEach((x, i) => P.para(`${i + 1}. ${x.f.restricted ? "[Restricted] " : ""}${x.f.title} (${x.ref}, ${x.priority}, score ${x.score}${x.f.amount ? ", " + rs0(x.f.amount) : ""}).`, { indent: 3, gap: 1 }));
  P.h1("2. Scope, period and approach");
  P.para(`Period: ${fmtD(e.periodFrom)} to ${fmtD(e.periodTo)}. ${letterCitation()}`);
  P.para(`Areas in scope: ${S.config.scopes.filter(s => (e.scopes || []).includes(s.id)).map(s => s.name).join(", ")}.`);
  P.para(`Objective: ${e.objectives || DEFAULT_OBJ.internal}`);
  P.para(`Approach: data analytics over full populations of ${usedFiles().length} data files, using ${D.coverage.tests.length} analytics tests (${D.coverage.performed} performed), including an unsupervised machine-learning anomaly score${S.obs.length ? `, together with ${S.obs.length} observation(s) from the team's own procedures (walkthroughs, inspection, inquiry, visits)` : ""}. Each red flag was then reviewed by the internal auditor; status at the date of this report: ${D.all.filter(x => x.status === FSTATUS.internal[1]).length} agreed, ${D.all.filter(x => x.status === FSTATUS.internal[2]).length} explained, ${D.all.filter(x => x.status === "Open").length} still open.`);
  P.para("Criteria: the test thresholds documented in the Use of Tools Memorandum (for example the approval limit of " + rs0(TH().approvalLimit) + " and materiality of " + rs0(D.mat.value) + "), and the laws and accounting standards named in this report.");
  P.h3("Conformance with Standards on Internal Audit"); P.para(conformanceStatement(), { bold: S.signoff.conformance !== "full" && !S.signoff.conformance });
  P.h1("3. Overall and area-wise ratings");
  P.table(["Area", "Rating", "High", "Medium", "Low", "Amount involved"], D.areas.map(a => [a.area, a.rating, a.high || "", a.medium || "", a.low || "", a.amount ? rs0(a.amount) : ""]), { size: 8.5,
    didParseCell: d => { if (d.section === "body" && d.column.index === 1) d.cell.styles.textColor = d.cell.raw === "High" ? [180, 35, 24] : d.cell.raw === "Medium" ? [181, 71, 8] : [80, 80, 80]; } });
  P.h3("Overall conclusion"); P.para(`Based on the analytics performed and the review of red flags, the areas in scope indicate ${{ High: "a high", Medium: "a moderate", Low: "a low" }[D.overall]} level of risk. ${D.areas.filter(a => a.rating === "High").map(a => a.area).join(", ") || "No area"} require${D.areas.filter(a => a.rating === "High").length === 1 ? "s" : ""} priority attention. This is a conclusion on the risk indicators found, not an assurance opinion, and not an opinion on internal controls or risk management.`);
  P.h1("4. Key observations by business cycle");
  const key = live.filter(x => x.priority !== "Low" && !isComp(x));
  [...CYCLES, "Other"].forEach(cy => { const xs = key.filter(x => cyc(x) === cy); if (!xs.length) return; P.h2(cy);
    xs.forEach(x => { P.h3(`${x.ref} ${x.f.restricted ? "[Restricted] " : ""}${x.f.obs ? "Auditor's observation: " : ""}${x.f.title}`); P.para(`Priority ${x.priority} (score ${x.score}) - ${x.f.dept}${x.f.amount ? " - amount " + rs(x.f.amount) : ""}${x.f.obs ? " - found by " + x.f.obs.method.toLowerCase() : " - from data analytics"}${x.repeat && x.repeat.length ? " - REPEAT OF AN EARLIER OBSERVATION" : ""}`, { size: 8, color: PDF_GREY, gap: 1 });
      P.para(detailText(x, true), { size: 8.5, gap: 1 });
      const r = S.responses[x.f.key]; P.para(`Risk implication: ${riskImplication(x)}`, { size: 8.5, gap: 1 }); P.para(`Root cause: ${r && r.rootCause ? r.rootCause : x.f.obs && x.f.obs.rootCause ? x.f.obs.rootCause + " (internal auditor)" : "to be confirmed with management"}`, { size: 8.5, gap: 1 });
      if (x.f.obs && x.f.obs.recommendation) P.para(`Recommendation: ${x.f.obs.recommendation}`, { size: 8.5, italic: true, gap: 1 });
      if (!x.f.obs && REC[x.test]) P.para(`Recommendation: ${REC[x.test]}`, { size: 8.5, italic: true, gap: 1 }); P.table(["Management response", "Owner", "Target date", "Status"], [[r && r.response ? r.response : x.f.restricted ? "Reported to the Audit Committee" : "Response awaited", (r && r.owner) || "", r && r.target ? fmtD(r.target) : "", (r && r.status) || ""]], { size: 8 }); }); });
  P.h1("5. Compliance matters (SIA 160)");
  P.para(complianceStatement(), { size: 8.5 });
  const comp = live.filter(isComp);
  if (comp.length) P.table(["Ref", "Law / requirement", "Observation", "Amount", "Management response"], comp.map(x => [x.ref, (TEST_META[x.test] || {}).laws || "", x.f.title, x.f.amount ? rs0(x.f.amount) : "", (S.responses[x.f.key] || {}).response || "Response awaited"]), { size: 7.5 });
  else P.para("No compliance red flags in the provisions tested.", { italic: true });
  const dis = live.filter(x => /^Not accepted/.test((S.responses[x.f.key] || {}).status || ""));
  P.h1("6. Matters not accepted by management (SIA 310 para 4.1(e))");
  if (dis.length) P.table(["Ref", "Observation", "Management's position", "Internal auditor's comment"], dis.map(x => [x.ref, x.f.title, (S.responses[x.f.key] || {}).response || "", ((S.findingStatus[x.f.key] || {}).reason ? "Internal auditor's position: " + S.findingStatus[x.f.key].reason + ". " : "Internal auditor's position: (not recorded). ") + "Reported for the attention of " + (board ? "the Audit Committee" : "senior management") + "."]), { size: 7.5 });
  else P.para("None: management has not disagreed with any observation reported above.", { italic: true });
  P.h1("7. Status of prior audit observations (SIA 290 para A5(e), SIA 310 para A2)");
  const pr = priorStatusRows();
  if (pr.length) { const op = pr.filter(r => r[5] !== "Closed").length, rp = pr.filter(r => r[6] !== "No").length;
    P.para(`${pr.length} observation(s) from earlier audit reports are listed below, with their status as recorded by the internal auditor: ${pr.length - op} closed, ${op} open or partly implemented. ${rp} of them are the same type of issue as one or more of this year's red flags, which are marked above as repeats of an earlier observation.`, { size: 8.5 });
    P.table(["Source / ref", "Earlier observation", "Agreed action", "Owner", "Target", "Status (as recorded)", "Same issue this year"], pr, { size: 7 }); }
  else P.para("No earlier audit reports were provided for follow-up.", { italic: true });
  if ((S.signoff.otherMatters || "").trim()) { P.h1("8. Other matters"); P.para(S.signoff.otherMatters.trim()); }
  P.h1(`${(S.signoff.otherMatters || "").trim() ? 9 : 8}. Limitations`);
  D.summary.limitations.filter(l => !l.startsWith("Compliance coverage") && !l.startsWith("Statutory compliance was not")).forEach(l => P.bullet(l));
  P.h1("Annexure A - Coverage of tests");
  P.table(["Report", "Test", "Status", "Reason"], D.coverage.tests.map(x => [x.report, x.title, x.status, x.reason]), { size: 7 });
  P.h1("Annexure B - Other observations (low priority)");
  const low = live.filter(x => x.priority === "Low" && !isComp(x));
  if (low.length) P.table(["Ref", "Observation", "Area", "Amount"], low.map(x => [x.ref, x.f.title, x.f.dept, x.f.amount ? rs0(x.f.amount) : ""]), { size: 7.5 }); else P.para("None.");
  P.h1("Annexure C - Engagement timeline");
  P.table(["Milestone", "Standards", "Target", "Achieved", "Delay"], timelineRows(), { size: 8 });
  if (board) { P.h1("Annexure D - Standards on Internal Audit applied"); P.para(`AuditPrism helps the internal auditor apply specific requirements of ${c.sia} of ${c.siaTotal} SIAs and ${c.qsia.join(", ")} (${SIA_COMPENDIUM}). ${STD_CLAIM}`, { size: 8.5 });
    P.table(["Standard", "Title", "Paragraphs", "How applied"], STANDARDS.filter(s => s.support).map(s => [s.id, s.title, s.paras, s.support]), { size: 7 });
    P.para(`Not addressed by the tool: ${STANDARDS.filter(s => !s.support).map(s => `${s.id} ${s.title}`).join("; ")}. ${CONTROLS_TEXT}`, { size: 8 }); }
  signBlock(P);
  return finishPdf(P, board ? "Internal Audit Report - Board" : "Internal Audit Report - Management");
}
