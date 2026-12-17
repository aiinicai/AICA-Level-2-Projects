/* AuditPrism AI - Machine-learning anomaly score for journal entries (isolation forest, unsupervised).
   Scores TRANSACTIONS, never people (forensic boundary). Deterministic: seeded, so a rerun gives the same result.
   SIA 240 (use of tools, AI/ML, validation) and SIA 280 para 4.3(a) (data analytics, machine learning). */
"use strict";

const ML_FEATURES = [
  ["logAmt", "Size of the entry"], ["round", "Round figure"], ["offDay", "Posted on a weekly off or holiday"], ["lag", "Days between posting and entry"],
  ["afterEnd", "Entered after the period end"], ["manual", "Manual journal"], ["pairRare", "Rare user–account combination"], ["acctRare", "Rarely used account"],
  ["monthEnd", "Last days of the month"], ["shortText", "Short or missing narration"]];
function mlFeatures(gl) {
  const t = TH(), docs = {}, end = S.eng.periodTo, hol = new Set(t.holidays || []), off = new Set(t.weekendDays || [0]);
  gl.forEach(r => { const d = docs[r.doc_no] = docs[r.doc_no] || { doc: r.doc_no, date: r.date, entry: r.entry_date || r.date, user: r.user || "", type: r.doc_type || "", text: r.text || "", amt: 0, accts: new Set() };
    d.amt = Math.max(d.amt, Math.abs(r.amount || 0)); if (r.account) d.accts.add(String(r.account)); });
  const list = Object.values(docs), pair = {}, acct = {};
  list.forEach(d => d.accts.forEach(a => { pair[d.user + "|" + a] = (pair[d.user + "|" + a] || 0) + 1; acct[a] = (acct[a] || 0) + 1; }));
  const manual = new Set((t.manualJournalTypes || []).map(dkey));
  list.forEach(d => {
    const dt = new Date(d.date + "T00:00:00"), last = new Date(dt.getFullYear(), dt.getMonth() + 1, 0).getDate(), a = Math.round(d.amt);
    const acc = [...d.accts];
    d.x = [Math.log10(d.amt + 1), a >= 10000 && a % 10000 === 0 ? (a % 100000 === 0 ? 2 : 1) : 0, off.has(dt.getDay()) || hol.has(d.date) ? 1 : 0, Math.max(0, daysBetween(d.date, d.entry)),
      d.entry > end ? 1 : 0, manual.has(dkey(d.type)) ? 1 : 0, Math.min(...acc.map(x => pair[d.user + "|" + x] || 1)) <= 2 ? 1 : 0, Math.min(...acc.map(x => acct[x] || 1)) <= 3 ? 1 : 0,
      last - dt.getDate() <= 1 ? 1 : 0, String(d.text).trim().length < 8 ? 1 : 0];
  });
  return list;
}
function isolationForest(X, nTrees = 150, sample = 256, seed = 2026) {
  const rnd = mulberry32(seed), n = X.length, m = X[0].length, psi = Math.min(sample, n);
  const cF = k => k <= 1 ? 0 : 2 * (Math.log(k - 1) + 0.5772156649) - 2 * (k - 1) / k, lim = Math.ceil(Math.log2(psi));
  const build = (idx, depth) => {
    if (depth >= lim || idx.length <= 1) return { size: idx.length };
    const cand = []; for (let f = 0; f < m; f++) { let lo = Infinity, hi = -Infinity; idx.forEach(i => { lo = Math.min(lo, X[i][f]); hi = Math.max(hi, X[i][f]); }); if (hi > lo) cand.push([f, lo, hi]); }
    if (!cand.length) return { size: idx.length };
    const [f, lo, hi] = cand[Math.floor(rnd() * cand.length)], s = lo + rnd() * (hi - lo);
    return { f, s, l: build(idx.filter(i => X[i][f] < s), depth + 1), r: build(idx.filter(i => X[i][f] >= s), depth + 1) };
  };
  const trees = []; for (let t = 0; t < nTrees; t++) { const idx = []; for (let k = 0; k < psi; k++) idx.push(Math.floor(rnd() * n)); trees.push(build(idx, 0)); }
  const path = (x, node, d) => node.size !== undefined ? d + cF(node.size) : path(x, x[node.f] < node.s ? node.l : node.r, d + 1);
  return X.map(x => Math.pow(2, -trees.reduce((a, tr) => a + path(x, tr, 0), 0) / nTrees / cF(psi)));
}
const TEST_ML = {
  id: "C-ML", title: "Unusual journal entries (machine-learning anomaly score)", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
  what: "An unsupervised machine-learning model (isolation forest) scores every journal document on ten features, such as size, round figures, weekly-off posting, posting-to-entry lag, entry after the period end, manual journals and rare account or user–account combinations. Documents that are easiest to isolate from the rest score highest. It scores transactions, not people, and needs no training data; the seed makes the result reproducible.",
  run() {
    const docs = mlFeatures(recordsOf("gl_dump")); if (docs.length < 50) return { findings: [], info: ["Too few documents for the model."], notPerformed: "Fewer than 50 journal documents" };
    const sc = isolationForest(docs.map(d => d.x)); docs.forEach((d, i) => d.score = sc[i]);
    const means = ML_FEATURES.map((_, f) => docs.reduce((a, d) => a + d.x[f], 0) / docs.length);
    const top = docs.slice().sort((a, b) => b.score - a.score).slice(0, TH().mlTopN || 20);
    const why = d => ML_FEATURES.map(([k, lbl], f) => [lbl, d.x[f] - means[f], d.x[f]]).filter(([, dv, v]) => dv > 0.5 && v > 0).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([l]) => l).join("; ");
    const rows = top.map((d, i) => ({ rank: i + 1, document: d.doc, date: d.date, entered: d.entry, type: d.type, amount: d.amt, accounts: [...d.accts].join(" "), narration: d.text, anomaly_score: Math.round(d.score * 1000) / 1000, main_reasons: why(d) }));
    return { findings: [{ key: "ml:top", sev: "Medium", title: `${top.length} most unusual journal documents out of ${docs.length.toLocaleString("en-IN")} (anomaly score ${rows[rows.length - 1].anomaly_score}–${rows[0].anomaly_score})`,
      detail: `Highest: ${rows.slice(0, 5).map(r => `${r.document} (${fmtD(r.date)}, ${rs0(r.amount)}; ${r.main_reasons || "combination of features"})`).join("; ")}. An unusual entry is not necessarily wrong: vouch these first.`, amount: top.reduce((a, d) => a + d.amt, 0), rows }],
      info: [`Isolation forest: 150 trees, sub-sample 256, seed 2026, ${ML_FEATURES.length} features. Scores above about 0.6 indicate clear outliers; ${docs.filter(d => d.score > 0.6).length} document(s) scored above 0.6.`, "Validated against scikit-learn's IsolationForest in the Colab notebook supplied with the tool (SIA 240 para A2)."],
      tables: [{ title: "Top documents by anomaly score", rows, full: true }] };
  }
};
TESTS_C.push(TEST_ML);
TEST_META["C-ML"] = { sia: ["SIA 240", "SIA 280"], cycle: "Record-to-Report" };
TEST_ML.refs = refText("C-ML"); TEST_ML.cycle = "Record-to-Report";
