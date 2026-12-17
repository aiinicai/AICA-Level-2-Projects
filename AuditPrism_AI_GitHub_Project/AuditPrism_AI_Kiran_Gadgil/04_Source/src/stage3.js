/* AuditPrism AI - Stage 3: Report A, Irregularities and Fraud Risk Indicators (12 tests, SIA 280).
   Each test reads the clean rows prepared in Stage 2 and returns findings (red flags, not conclusions). */
"use strict";

S.thresholds = S.thresholds || JSON.parse(JSON.stringify(window.AP_THRESHOLDS));
S.findingStatus = S.findingStatus || {};
S.results = null;

const TH = () => S.thresholds;
function recordsOf(docType) {
  const out = [];
  usedFiles().filter(f => f.docType === docType && f.prep && f.prep.records).forEach(f => f.prep.records.forEach(r => out.push(Object.assign({ _file: f.name }, r))));
  return out;
}
function filesOf(docType) { return usedFiles().filter(f => f.docType === docType && f.prep); }
function hasDoc(dt) { return filesOf(dt).some(f => (f.prep.records && f.prep.records.length) || (f.prep.items && f.prep.items.length)); }
const dkey = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
const fmtD = d => fmtDate(d);
const daysBetween = (a, b) => Math.round((new Date(b + "T00:00:00") - new Date(a + "T00:00:00")) / 864e5);
const dow = d => new Date(d + "T00:00:00").getDay();
const rs = n => "Rs " + fmtAmt(n);
const rs0 = n => "Rs " + Math.round(n).toLocaleString("en-IN");
const vlabel = (code, name) => code && name && code !== name ? `${code} ${name}` : (name || code || "");
function addrKey(a) { return String(a || "").toLowerCase().replace(/\b(pune|maharashtra|india)\b/g, "").replace(/[^a-z0-9]/g, ""); }

// ------------------------------------------------------------------ test definitions
const TESTS_A = [
  {
    id: "A-BEN", title: "Benford's Law (first digit)", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Compares the first digits of amounts with the pattern natural transaction data follows. Fabricated or manipulated amounts often break the pattern.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump"), ben = [1, 2, 3, 4, 5, 6, 7, 8, 9].map(d => Math.log10(1 + 1 / d));
      const fd = arr => { const c = new Array(9).fill(0); let n = 0; arr.forEach(a => { a = Math.abs(a); if (a >= 10) { c[+String(Math.floor(a))[0] - 1]++; n++; } }); return { n, p: c.map(x => n ? x / n : 0) }; };
      const mad = p => p.reduce((s, x, i) => s + Math.abs(x - ben[i]), 0) / 9;
      // MAD expected by chance for a sample of n (small samples deviate more): flag only beyond both limits
      const expMad = n => ben.reduce((s, p) => s + Math.sqrt(2 * p * (1 - p) / (Math.PI * n)), 0) / 9;
      const limit = n => Math.max(t.benfordMadNonconform, (t.benfordExpectedFactor || 2) * expMad(n));
      const pop = fd(gl.filter(r => r.amount > 0).map(r => r.amount));
      const popMad = mad(pop.p);
      const findings = [], info = [`Whole ledger: ${pop.n.toLocaleString("en-IN")} debit lines, MAD ${popMad.toFixed(4)} (${madLabel(popMad)}).`];
      const byAcc = {};
      gl.forEach(r => { if (r.amount) (byAcc[r.account || r.account_name] = byAcc[r.account || r.account_name] || { name: r.account_name, v: [] }).v.push(r.amount); });
      let tested = 0;
      for (const [acc, o] of Object.entries(byAcc)) {
        const d = fd(o.v); if (d.n < t.benfordMinCount) continue; tested++;
        const m = mad(d.p);
        if (m > limit(d.n)) findings.push(benFinding(`GL ${acc} ${o.name || ""}`.trim(), d, m, ben, `acc:${acc}`, limit(d.n)));
      }
      info.push(`${tested} GL accounts with at least ${t.benfordMinCount} entries tested.`);
      const pr = recordsOf("purchase_register");
      if (pr.length) {
        const byV = {};
        pr.forEach(r => { const k = r.vendor_code || r.vendor_name; (byV[k] = byV[k] || { name: r.vendor_name || "", v: [] }).v.push(r.taxable ?? r.total); });
        let tv = 0;
        for (const [v, o] of Object.entries(byV)) {
          const d = fd(o.v); if (d.n < t.benfordVendorMinCount) continue; tv++;
          const m = mad(d.p);
          if (m > limit(d.n)) findings.push(benFinding(`Vendor ${vlabel(v, o.name)}`, d, m, ben, `ven:${v}`, limit(d.n)));
        }
        info.push(`${tv} vendors with at least ${t.benfordVendorMinCount} invoices tested.`);
      }
      return { findings, info, chart: { label: "Whole ledger", p: pop.p, ben } };
    }
  },
  {
    id: "A-DUP", title: "Duplicate vendor invoices", needs: [["purchase_register"]], dept: "Purchase", sens: "Normal",
    what: "Same vendor and same invoice number (exact or differing only in punctuation), or same vendor, same amount and same date under a different number.",
    run() {
      const pr = recordsOf("purchase_register"), findings = [];
      const g = {};
      pr.forEach(r => { const k = (r.vendor_code || dkey(r.vendor_name)) + "|" + dkey(r.invoice_no); if (r.invoice_no) (g[k] = g[k] || []).push(r); });
      for (const [k, rs_] of Object.entries(g)) if (rs_.length > 1) {
        const exact = new Set(rs_.map(r => r.invoice_no)).size === 1;
        findings.push({ key: "dup:" + k, sev: "High", title: `${exact ? "Same invoice number" : "Invoice numbers differ only in punctuation"}: ${vlabel(rs_[0].vendor_code, rs_[0].vendor_name)}`,
          detail: `${rs_.length} invoices: ${rs_.map(r => `'${r.invoice_no}' dated ${fmtD(r.date)} for ${rs(r.total)}`).join("; ")}.`, amount: rs_.slice(1).reduce((a, r) => a + (r.total || 0), 0), rows: rs_ });
      }
      const seen = new Set(Object.values(g).filter(x => x.length > 1).flat());
      const g2 = {};
      pr.forEach(r => { if (seen.has(r)) return; const k = (r.vendor_code || dkey(r.vendor_name)) + "|" + r.date + "|" + Math.round((r.total || 0) * 100); (g2[k] = g2[k] || []).push(r); });
      for (const [k, rs_] of Object.entries(g2)) if (rs_.length > 1 && rs_[0].total) {
        findings.push({ key: "dup2:" + k, sev: "Medium", title: `Same amount on the same day: ${vlabel(rs_[0].vendor_code, rs_[0].vendor_name)}`,
          detail: `${rs_.length} invoices on ${fmtD(rs_[0].date)} for ${rs(rs_[0].total)} each, numbers ${rs_.map(r => `'${r.invoice_no}'`).join(", ")}.`, amount: rs_.slice(1).reduce((a, r) => a + (r.total || 0), 0), rows: rs_ });
      }
      return { findings, info: [`${pr.length.toLocaleString("en-IN")} invoices compared.`] };
    }
  },
  {
    id: "A-RND", title: "Round-sum manual journals", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Manual journals for round amounts (e.g. exact lakhs) often reflect estimates or entries without support. Grouped by user.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump");
      const manual = r => t.manualJournalTypes.some(x => dkey(r.doc_type) === dkey(x));
      const docs = {};
      gl.filter(manual).forEach(r => { const d = docs[r.doc_no] = docs[r.doc_no] || { doc: r.doc_no, date: r.date, user: r.user || "(blank)", amt: 0, text: r.text, accts: new Set() }; if (r.amount > d.amt) d.amt = r.amount; d.accts.add(r.account_name || r.account); });
      const round = Object.values(docs).filter(d => d.amt >= t.roundMin && Math.abs(d.amt % t.roundMultiple) < 0.005);
      const byUser = {};
      round.forEach(d => (byUser[d.user] = byUser[d.user] || []).push(d));
      const findings = Object.entries(byUser).filter(([, ds]) => ds.length >= t.roundUserMin).map(([u, ds]) => ({
        key: "rnd:" + u, sev: ds.length >= 6 ? "High" : "Medium", title: `User ${u}: ${ds.length} round-sum manual journals`,
        detail: ds.sort((a, b) => a.date < b.date ? -1 : 1).map(d => `${d.doc} ${fmtD(d.date)} ${rs0(d.amt)} (${d.text})`).join("; ") + ".", amount: ds.reduce((a, d) => a + d.amt, 0),
        rows: ds.map(d => ({ doc_no: d.doc, date: d.date, user: d.user, amount: d.amt, text: d.text, accounts: [...d.accts].join(", ") }))
      }));
      return { findings, info: [`${Object.keys(docs).length.toLocaleString("en-IN")} manual journals checked; ${round.length} are round sums of ${rs0(t.roundMin)} or more in multiples of ${rs0(t.roundMultiple)}. Users with ${t.roundUserMin}+ are reported.`] };
    }
  },
  {
    id: "A-SPL", title: "Invoice splitting below the approval limit", needs: [["purchase_register"]], dept: "Purchase", sens: "Normal",
    what: "Several invoices from one vendor just below the approval limit within a short period suggest a purchase split to avoid approval.",
    run() {
      const t = TH(), pr = recordsOf("purchase_register"), lo = t.approvalLimit * (1 - t.splitBandPct / 100);
      const near = pr.filter(r => r.total >= lo && r.total < t.approvalLimit && r.date);
      const byV = {}; near.forEach(r => (byV[r.vendor_code || r.vendor_name] = byV[r.vendor_code || r.vendor_name] || []).push(r));
      const findings = [];
      for (const [v, rs_] of Object.entries(byV)) {
        rs_.sort((a, b) => a.date < b.date ? -1 : 1);
        let best = [];
        for (let i = 0; i < rs_.length; i++) { const w = rs_.filter(r => r.date >= rs_[i].date && daysBetween(rs_[i].date, r.date) <= t.splitWindowDays); if (w.length > best.length) best = w; }
        if (best.length >= t.splitMinCount) findings.push({ key: "spl:" + v, sev: "High", title: `${vlabel(best[0].vendor_code, best[0].vendor_name)}: ${best.length} invoices just below ${rs0(t.approvalLimit)}`,
          detail: `${best.length} invoices between ${rs0(Math.min(...best.map(r => r.total)))} and ${rs0(Math.max(...best.map(r => r.total)))} from ${fmtD(best[0].date)} to ${fmtD(best[best.length - 1].date)} (total ${rs0(best.reduce((a, r) => a + r.total, 0))}): ${best.map(r => r.invoice_no).join(", ")}.`,
          amount: best.reduce((a, r) => a + r.total, 0), rows: best });
      }
      return { findings, info: [`Approval limit ${rs0(t.approvalLimit)}; band ${t.splitBandPct}% below it; window ${t.splitWindowDays} days; ${t.splitMinCount}+ invoices. ${near.length} invoices fall in the band.`] };
    }
  },
  {
    id: "A-WKD", title: "Postings on weekly offs and holidays", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Entries posted or entered on a weekly off or a national holiday, when review controls are weakest.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump"), hol = new Set(t.holidays), names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
      const off = d => d && (t.weekendDays.includes(dow(d)) || hol.has(d));
      const docs = {};
      gl.forEach(r => { if (off(r.date) || (t.checkEntryDate && off(r.entry_date))) { const d = docs[r.doc_no] = docs[r.doc_no] || { r, amt: 0, lines: [] }; d.amt = Math.max(d.amt, r.amount || 0); d.lines.push(r); } });
      const findings = Object.values(docs).map(({ r, amt, lines }) => {
        const why = off(r.date) ? `posted on ${names[dow(r.date)]} ${fmtD(r.date)}${hol.has(r.date) ? " (holiday)" : ""}` : `entered on ${names[dow(r.entry_date)]} ${fmtD(r.entry_date)}${hol.has(r.entry_date) ? " (holiday)" : ""}`;
        return { key: "wkd:" + r.doc_no, sev: "Medium", title: `Document ${r.doc_no} ${why}`, detail: `User ${r.user || "-"}; ${rs(amt)}; ${r.text || ""}.`, amount: amt, rows: lines };
      });
      return { findings, info: [`Weekly off: ${t.weekendDays.map(d => names[d]).join(", ")}. Holidays: ${t.holidays.map(fmtD).join(", ")} (edit in Settings). Checks the posting date${t.checkEntryDate ? " and the entry date" : ""}.`] };
    }
  },
  {
    id: "A-VEN", title: "Vendor master red flags", needs: [["vendor_master"]], dept: "Purchase", sens: "Mixed",
    what: "Vendors whose bank account or address matches an employee's in the entity's own master data (a conflict-of-interest indicator), and vendors sharing a bank account, PAN or GSTIN.",
    run() {
      const vm = recordsOf("vendor_master"), em = recordsOf("employee_master"), findings = [], kmp = TH().kmpWords;
      const isKmp = e => kmp.some(w => String(e.designation || "").toLowerCase().includes(w));
      const empBank = {}, empAddr = {};
      em.forEach(e => { if (e.bank_account) empBank[dkey(e.bank_account)] = e; if (e.address) empAddr[addrKey(e.address)] = e; });
      vm.forEach(v => {
        const eb = v.bank_account && empBank[dkey(v.bank_account)], ea = v.address && empAddr[addrKey(v.address)];
        if (eb || (ea && !isKmp(ea))) {
          const e = eb || ea;
          const paid = recordsOf("purchase_register").filter(r => (r.vendor_code || "") === v.vendor_code).reduce((a, r) => a + (r.total || 0), 0);
          findings.push({ key: "coi:" + v.vendor_code, sev: "High", restricted: true, title: `Vendor ${v.vendor_code} ${v.vendor_name}: ${eb ? "bank account" : "address"} matches an employee – conflict-of-interest indicator`,
            detail: `Vendor's ${[eb ? "bank account" : "", ea && !isKmp(ea) ? "address" : ""].filter(Boolean).join(" and ")} matches employee ${e.emp_code} ${e.name} (${e.designation || ""}, ${e.department || ""}).${v.created_on ? ` Vendor created ${fmtD(v.created_on)} by ${v.created_by || "-"}.` : ""}${v.terms ? ` Payment terms ${v.terms} days.` : ""}${paid ? ` Invoices in the period: ${rs(paid)}.` : ""}`,
            amount: paid, rows: [v, e] });
        }
      });
      for (const [fld, lbl] of [["bank_account", "bank account"], ["pan", "PAN"], ["gstin", "GSTIN"]]) {
        const g = {}; vm.forEach(v => { if (v[fld]) (g[dkey(v[fld])] = g[dkey(v[fld])] || []).push(v); });
        Object.entries(g).filter(([, vs]) => vs.length > 1).forEach(([k, vs]) => findings.push({ key: `share:${fld}:${k}`, sev: "Medium", title: `${vs.length} vendors share one ${lbl}: ${vs.map(v => v.vendor_code).join(", ")}`,
          detail: `${vs.map(v => `${v.vendor_code} ${v.vendor_name}`).join(" and ")} have the same ${lbl} (${vs[0][fld]}).`, amount: 0, rows: vs }));
      }
      return { findings, info: [`${vm.length} vendors checked${em.length ? ` against ${em.length} employees` : "; employee master not provided, so the employee match was not performed"}.`] };
    }
  },
  {
    id: "A-RPT", title: "Related-party vendors", needs: [["vendor_master"], ["employee_master"]], dept: "Accounts & Finance", sens: "Restricted",
    what: "Vendors whose address or bank account matches a director or key managerial person: possible undisclosed related party.",
    run() {
      const vm = recordsOf("vendor_master"), em = recordsOf("employee_master"), kmp = TH().kmpWords;
      const k = em.filter(e => kmp.some(w => String(e.designation || "").toLowerCase().includes(w)));
      const findings = [];
      vm.forEach(v => k.forEach(e => {
        const a = v.address && e.address && addrKey(v.address) === addrKey(e.address), b = v.bank_account && e.bank_account && dkey(v.bank_account) === dkey(e.bank_account);
        if (a || b) {
          const val = recordsOf("purchase_register").filter(r => (r.vendor_code || "") === v.vendor_code).reduce((s, r) => s + (r.total || 0), 0);
          findings.push({ key: `rpt:${v.vendor_code}:${e.emp_code}`, sev: "High", restricted: true, title: `${v.vendor_code} ${v.vendor_name} linked to ${e.designation} ${e.name}`,
            detail: `Same ${a ? "address" : "bank account"} as ${e.name} (${e.designation}).${val ? ` Purchases in the period: ${rs(val)}.` : ""} Check the related-party register and approvals.`, amount: val, rows: [v, e] });
        }
      }));
      return { findings, info: [`${k.length} directors / key managerial persons identified by designation.`] };
    }
  },
  {
    id: "A-RTP", title: "Round-tripping of funds", needs: [["bank_book", "bank_statement"]], dept: "Treasury", sens: "Normal",
    what: "Money paid to a party and received back from the same party for the same amount within a few days.",
    run() {
      const t = TH(); let rows = recordsOf("bank_book").map(r => ({ d: r.date, party: r.particulars, out: r.payments || 0, in: r.receipts || 0, r }));
      if (!rows.length) rows = recordsOf("bank_statement").map(r => ({ d: r.date, party: String(r.description || "").replace(/^(neft|rtgs|imps)\s*(dr|cr)\s*-?/i, "").replace(/^chq (paid|dep)-?\d*-?/i, ""), out: r.withdrawal || 0, in: r.deposit || 0, r }));
      const outs = rows.filter(x => x.out > 0 && x.party), ins = rows.filter(x => x.in > 0 && x.party), findings = [];
      outs.forEach(o => ins.forEach(i => {
        if (dkey(o.party) && dkey(o.party) === dkey(i.party) && Math.abs(o.out - i.in) <= o.out * t.roundTripTolerancePct / 100 && i.d >= o.d && daysBetween(o.d, i.d) <= t.roundTripWindowDays)
          findings.push({ key: `rtp:${dkey(o.party)}:${o.d}`, sev: "High", title: `${o.party}: ${rs0(o.out)} out on ${fmtD(o.d)}, ${rs0(i.in)} back on ${fmtD(i.d)}`,
            detail: `Paid and received back within ${daysBetween(o.d, i.d)} days. Narrations: "${o.r.narration || o.r.description || ""}" / "${i.r.narration || i.r.description || ""}".`, amount: o.out, rows: [o.r, i.r] });
      }));
      return { findings, info: [`${outs.length} payments matched against ${ins.length} receipts; window ${t.roundTripWindowDays} days, tolerance ${t.roundTripTolerancePct}%.`] };
    }
  },
  {
    id: "A-GRN", title: "Material invoices without goods receipt", needs: [["purchase_register"]], dept: "Purchase", sens: "Normal",
    what: "Invoices for goods (with item or quantity) that carry no GRN/MRN number, i.e. no evidence the goods were received.",
    run() {
      const pr = recordsOf("purchase_register"), st = recordsOf("stock_ledger");
      const grnCol = filesOf("purchase_register").some(f => f.prep.map.grn !== undefined);
      if (!grnCol) return { findings: [], info: ["The purchase register has no GRN column, so this test could not be performed."], notPerformed: "No GRN column in the purchase register" };
      const refs = new Set(st.map(r => String(r.reference || "")));
      const withGrn = {}; pr.forEach(r => { const k = r.vendor_code || r.vendor_name; withGrn[k] = withGrn[k] || [0, 0]; withGrn[k][1]++; if (r.grn) withGrn[k][0]++; });
      const qtyUnit = /\b\d[\d,.]*\s*(kg|kgs|nos|no|pcs|ltr|litre|mtr|cyl|cft|ton|mt|set|box)\b/i;
      const goods = pr.filter(r => r.item || r.qty || qtyUnit.test(r.description || "") || (withGrn[r.vendor_code || r.vendor_name][0] / withGrn[r.vendor_code || r.vendor_name][1] > 0.5));
      const findings = goods.filter(r => !r.grn).map(r => ({ key: `grn:${r.vendor_code}:${r.invoice_no}`, sev: "High", title: `${vlabel(r.vendor_code, r.vendor_name)}: invoice ${r.invoice_no} of ${fmtD(r.date)} has no GRN`,
        detail: `${r.description || r.item || ""}; ${rs(r.total)}.${st.length ? " No matching receipt in the stock ledger." : ""}`, amount: r.total || 0, rows: [r] }));
      const missingInStock = st.length ? goods.filter(r => r.grn && !refs.has(String(r.grn))).length : 0;
      return { findings, info: [`${goods.length.toLocaleString("en-IN")} goods invoices checked.${st.length ? ` ${missingInStock} GRN number(s) quoted on invoices were not found in the stock ledger.` : ""}`] };
    }
  },
  {
    id: "A-NEG", title: "Negative stock", needs: [["stock_ledger"]], dept: "Materials / Stores", sens: "Normal",
    what: "Items whose running quantity goes below zero: issues recorded before receipts, back-dated entries or missing receipts.",
    run() {
      const st = recordsOf("stock_ledger"), by = {};
      st.forEach(r => (by[r.item_code] = by[r.item_code] || []).push(r));
      const findings = [];
      for (const [it, rs_] of Object.entries(by)) {
        rs_.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : (b.qty_in || 0) - (a.qty_in || 0)));
        let q = 0, first = null, min = 0, minD = null;
        rs_.forEach(r => { q += (r.qty_in || 0) - (r.qty_out || 0); if (q < -1e-6) { if (!first) first = r; if (q < min) { min = q; minD = r.date; } } });
        if (first) findings.push({ key: "neg:" + it, sev: "Medium", title: `${it} ${rs_[0].description || ""} goes negative`,
          detail: `First negative on ${fmtD(first.date)} (${first.txn_type || ""} ${first.reference || ""}); lowest ${min.toLocaleString("en-IN")} ${rs_[0].uom || ""} on ${fmtD(minD)}.`, amount: -min * (rs_[0].rate || 0), rows: rs_.filter(r => r.date >= first.date).slice(0, 12) });
      }
      return { findings, info: [`${Object.keys(by).length} items, ${st.length.toLocaleString("en-IN")} movements checked.`] };
    }
  },
  {
    id: "A-WOF", title: "Stock write-offs just before physical verification", needs: [["stock_ledger"]], dept: "Materials / Stores", sens: "Normal",
    what: "Write-offs or adjustments shortly before the physical count can hide shortages from the count.",
    run() {
      const t = TH(), st = recordsOf("stock_ledger"), pv = recordsOf("physical_verification");
      const cd = pv.map(r => r.count_date).filter(Boolean).sort().pop() || S.eng.periodTo;
      const from = new Date(new Date(cd + "T00:00:00").getTime() - t.writeoffWindowDays * 864e5).toISOString().slice(0, 10);
      const adj = st.filter(r => r.date >= from && r.date <= cd && t.writeoffWords.some(w => String(r.txn_type || "").toLowerCase().includes(w) || String(r.reference || "").toLowerCase().includes(w)) && (r.qty_out || 0) > 0);
      const g = {}; adj.forEach(r => (g[r.reference || r.date] = g[r.reference || r.date] || []).push(r));
      const findings = Object.entries(g).map(([ref, rs_]) => {
        const val = rs_.reduce((a, r) => a + (r.value_out || (r.qty_out || 0) * (r.rate || 0)), 0);
        return { key: "wof:" + ref, sev: val >= 100000 ? "High" : "Medium", title: `Write-off ${ref} on ${fmtD(rs_[0].date)}: ${rs(val)}`,
          detail: `${rs_.length} item(s): ${rs_.map(r => `${r.item_code} ${r.qty_out} ${r.uom || ""}`).join(", ")}; ${daysBetween(rs_[0].date, cd)} day(s) before the count on ${fmtD(cd)}.`, amount: val, rows: rs_ };
      });
      return { findings, info: [`Count date ${fmtD(cd)}${pv.length ? " (from the PV sheets)" : " (period end; PV sheets not provided)"}; window ${t.writeoffWindowDays} days.`] };
    }
  },
  {
    id: "A-TOT", title: "Manipulated totals (footing and typed-in totals)", needs: [["financial_statements", "trial_balance", "converted_source", "mis_presentation", "purchase_register"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Re-adds every total row in the files and flags totals that do not equal their lines; in Excel workbooks that use formulas, flags totals typed in as values; checks the P&L profit against the trial balance and the movement in equity.",
    run() {
      const t = TH(), findings = [], info = [];
      let checked = 0, typed = 0;
      // statement files (financial statements, converted sources)
      usedFiles().filter(f => f.prep && f.prep.items && f.prep.kind === "statement").forEach(f => {
        const P = f.prep, byT = {};
        P.items.forEach(i => (byT[i.ti] = byT[i.ti] || []).push(i));
        for (const [ti, items] of Object.entries(byT)) {
          const T = P.tables[ti], heads = new Set(P.headings[ti] || []), hasF = T.formulas && T.formulas.size > 0;
          items.sort((a, b) => a.row - b.row);
          for (const [vk, fk] of [["value", "isFormula"], ["prev", "prevIsFormula"]]) {
            let lastTotalIdx = -1;
            items.forEach((it, k) => {
              if (!/total/i.test(it.label) || it[vk] === null || it[vk] === undefined) return;
              checked++;
              const lines = items.slice(lastTotalIdx + 1, k).filter(x => !/total|profit|loss for/i.test(x.label) && x[vk] !== null);
              const block = []; for (let j = k - 1; j > lastTotalIdx; j--) { const x = items[j]; if (/total/i.test(x.label)) break; if ([...heads].some(h => h > x.row && h < (items[j + 1] || it).row)) { block.unshift(x); break; } block.unshift(x); }
              const sumAll = lines.reduce((a, x) => a + x[vk], 0), sumBlock = block.filter(x => x[vk] !== null).reduce((a, x) => a + x[vk], 0);
              const tol = Math.max(t.footingToleranceRs / UNIT[it.unit], 0.006 * lines.length);
              const ok = Math.abs(it[vk] - sumAll) <= tol || Math.abs(it[vk] - sumBlock) <= tol;
              const typedIn = hasF && it[fk] === false;
              if (typedIn) typed++;
              if (!ok || typedIn) {
                const diff = it[vk] - (Math.abs(it[vk] - sumBlock) < Math.abs(it[vk] - sumAll) ? sumBlock : sumAll);
                const exp = it[vk] - diff;
                findings.push({ key: `tot:${f.hash}:${ti}:${it.row}:${vk}`, sev: !ok ? "High" : "Medium",
                  title: `${f.name} – ${T.name}: '${it.label}'${vk === "prev" ? " (previous year)" : ""} ${!ok ? "does not equal its lines" : "is typed in, not a formula"}`,
                  detail: `${!ok ? `Shown as ${fmtAmt(it[vk])} ${it.unit}; the lines add up to ${fmtAmt(exp)}, so the total is ${diff < 0 ? "lower" : "higher"} by ${fmtAmt(Math.abs(diff))} ${it.unit} (${rs0(Math.abs(diff) * UNIT[it.unit])}). ` : ""}${typedIn ? `The cell holds a typed value while ${T.formulas.size} other cells in this sheet use formulas.` : hasF ? "The cell uses a formula." : "The file has no formulas (system export)."}`,
                  amount: Math.abs(diff * UNIT[it.unit]), rows: lines.map(x => ({ line: x.label, amount: x[vk], unit: x.unit, source: x._src })).concat([{ line: it.label + " (as shown)", amount: it[vk], unit: it.unit, source: it._src }]) });
              }
              lastTotalIdx = k;
            });
          }
        }
        // P&L arithmetic: profit before tax = total income - total expenses
        if (f.docType === "financial_statements") {
          const find = re => P.items.find(i => re.test(i.label));
          const ti = find(/^total income/i), te = find(/^total expenses/i), pbt = find(/^profit before tax/i);
          if (ti && te && pbt) { checked++; if (Math.abs(ti.value - te.value - pbt.value) > 0.011) findings.push({ key: `pbt:${f.hash}`, sev: "High", title: `${f.name}: profit before tax does not equal total income less total expenses`, detail: `${fmtAmt(ti.value)} − ${fmtAmt(te.value)} = ${fmtAmt(ti.value - te.value)}, shown ${fmtAmt(pbt.value)} ${pbt.unit}.`, amount: Math.abs(ti.value - te.value - pbt.value) * UNIT[pbt.unit], rows: [ti, te, pbt] }); }
          // cross-checks with the trial balance and other equity
          const tb = recordsOf("trial_balance"), plAcc = new Set();
          const glr = recordsOf("gl_dump");
          if (pbt && tb.length) {
            const pl = filesOf("financial_statements")[0];
            // P&L accounts = income/expense accounts: identify via GL grouping sheet if present, else by account code range (4xxxxx-9xxxxx)
            let tbProfit = null;
            const grp = (pl.prep.tables.find(T => /group/i.test(T.name)) || {}).rows;
            const bsLabels = new Set(P.items.filter(i => /balance sheet/i.test(i.table)).map(i => hnorm(i.label)));
            if (grp && bsLabels.size) {
              const accPL = new Set(grp.filter(r => r && r[0] && /^\d{3,}$/.test(String(r[1]).trim()) && !bsLabels.has(hnorm(r[0]))).map(r => String(r[1]).trim()));
              if (accPL.size) tbProfit = -tb.filter(r => accPL.has(String(r.account))).reduce((a, r) => a + (r.closing || 0), 0);
            }
            if (tbProfit === null) tbProfit = -tb.filter(r => /^[4-9]/.test(String(r.account))).reduce((a, r) => a + (r.closing || 0), 0);
            checked++;
            const fsProfit = pbt.value * UNIT[pbt.unit], d = fsProfit - tbProfit;
            info.push(`Profit before tax: financial statements ${rs0(fsProfit)}, trial balance ${rs0(tbProfit)}.`);
            if (Math.abs(d) > Math.max(1000, UNIT[pbt.unit] * 0.011)) findings.push({ key: `pbttb:${f.hash}`, sev: "High", title: `Profit in the P&L is ${d > 0 ? "higher" : "lower"} than the trial balance by ${rs0(Math.abs(d))}`,
              detail: `P&L profit before tax ${fmtAmt(pbt.value)} ${pbt.unit} (${rs0(fsProfit)}); trial balance income less expenses ${rs0(tbProfit)}. The P&L ${d > 0 ? "overstates" : "understates"} profit by ${rs0(Math.abs(d))}.`, amount: Math.abs(d), rows: [{ line: "P&L profit before tax", amount: fsProfit }, { line: "Trial balance profit", amount: tbProfit }] });
          }
          const oe = P.items.find(i => /^other equity$/i.test(i.label)), pfy = find(/^profit for the year/i) || pbt;
          if (oe && oe.prev !== null && pfy) {
            checked++;
            const mov = oe.value - oe.prev, d = pfy.value - mov;
            if (Math.abs(d) > 0.011) findings.push({ key: `oe:${f.hash}`, sev: "High", title: `Profit for the year does not agree with the movement in other equity`,
              detail: `Other equity moved by ${fmtAmt(mov)} ${oe.unit} (${fmtAmt(oe.prev)} → ${fmtAmt(oe.value)}) but the P&L shows profit of ${fmtAmt(pfy.value)}: a gap of ${fmtAmt(Math.abs(d))} ${oe.unit} (${rs0(Math.abs(d) * UNIT[oe.unit])}), with no dividends or other movements shown.`, amount: Math.abs(d * UNIT[oe.unit]), rows: [oe, pfy] });
          }
        }
      });
      // MIS tables
      usedFiles().filter(f => f.prep && f.prep.items && f.prep.kind === "mis").forEach(f => {
        const byT = {}; f.prep.items.filter(i => i.source === "Table").forEach(i => (byT[i.table] = byT[i.table] || []).push(i));
        Object.values(byT).forEach(items => items.forEach((it, k) => {
          if (!/^total/i.test(it.label)) return; checked++;
          const lines = items.slice(0, k).filter(x => x.column === it.column && !/total/i.test(x.label));
          const sum = lines.reduce((a, x) => a + x.value, 0);
          if (Math.abs(sum - it.value) > 0.011 * Math.max(1, lines.length)) findings.push({ key: `mist:${f.hash}:${it.table}:${k}`, sev: "High", title: `${f.name} slide ${it.slide}: '${it.label}' does not equal its lines`, detail: `Shown ${fmtAmt(it.value)}, lines add up to ${fmtAmt(sum)} ${it.unit}.`, amount: Math.abs(sum - it.value) * UNIT[it.unit], rows: lines.concat([it]) });
        }));
      });
      // table files with total rows (e.g. trial balance TOTAL, PDF page totals)
      usedFiles().filter(f => f.prep && f.prep.records && f.prep.kind === "table").forEach(f => {
        const P = f.prep, def = FIELDS.types[f.docType];
        const numF = def.fields.filter(x => x.type === "number" && P.map[x.id] !== undefined && !/balance|rate/.test(x.id));
        (P.foundTotals || []).forEach(tr => {
          numF.forEach(x => {
            const shown = parseNum(tr.cells[P.map[x.id]]); if (shown === null) return; checked++;
            const sum = P.records.reduce((a, r) => a + (r[x.id] || 0), 0);
            if (Math.abs(shown - sum) > t.footingToleranceRs) findings.push({ key: `tbt:${f.hash}:${tr.src}:${x.id}`, sev: "High", title: `${f.name}: total of '${x.label}' does not equal the rows`, detail: `Total row shows ${fmtAmt(shown)}; the rows add up to ${fmtAmt(sum)}.`, amount: Math.abs(shown - sum), rows: [{ line: tr.line, shown, sum }] });
          });
        });
        if (f.ext === "pdf" && P.pdfTotals && P.pdfTotals.length) {
          const pages = P.pdfTotals.filter(x => x.kind === "page");
          const byPage = {}; P.records.forEach(r => { const pg = parseInt(String(r._src).replace(/\D/g, "")); (byPage[pg] = byPage[pg] || []).push(r); });
          const pgNums = Object.keys(byPage).map(Number).sort((a, b) => a - b);
          pages.forEach((pt, k) => {
            const pg = pgNums[k]; if (pg === undefined) return;
            numF.forEach(x => {
              const shown = parseNum(pt.cells[P.map[x.id]]); if (shown === null) return; checked++;
              const sum = byPage[pg].reduce((a, r) => a + (r[x.id] || 0), 0);
              if (Math.abs(shown - sum) > t.footingToleranceRs) findings.push({ key: `pgt:${f.hash}:${pg}:${x.id}`, sev: "High", title: `${f.name} page ${pg}: page total of '${x.label}' does not equal the rows`, detail: `Page total ${fmtAmt(shown)}; rows ${fmtAmt(sum)}.`, amount: Math.abs(shown - sum), rows: [] });
            });
          });
        }
      });
      info.unshift(`${checked} totals and profit figures re-checked; ${typed} total(s) typed in where the workbook otherwise uses formulas.`);
      return { findings, info };
    }
  },
];

function madLabel(m) { const t = TH(); return m < 0.006 ? "close conformity" : m < t.benfordMadMarginal ? "acceptable conformity" : m <= t.benfordMadNonconform ? "marginal conformity" : "nonconformity"; }
function benFinding(label, d, m, ben, key, lim) {
  const over = d.p.map((x, i) => ({ dg: i + 1, x, e: ben[i] })).filter(o => o.x - o.e > 0.05).map(o => `${o.dg} (${(o.x * 100).toFixed(0)}% vs ${(o.e * 100).toFixed(0)}% expected)`);
  return { key: "ben:" + key, sev: m > 0.05 ? "High" : "Medium", title: `${label}: amounts do not follow Benford's Law`, detail: `${d.n} amounts, MAD ${m.toFixed(4)} against a limit of ${lim.toFixed(4)} for this sample size (${madLabel(m)}).${over.length ? " Over-represented first digits: " + over.join(", ") + "." : ""}`,
    amount: 0, rows: d.p.map((x, i) => ({ digit: i + 1, actual_pct: +(x * 100).toFixed(1), expected_pct: +(ben[i] * 100).toFixed(1) })), digits: d.p };
}

function reportTests(id) { return id === "A" ? TESTS_A : id === "B" && typeof TESTS_B !== "undefined" ? TESTS_B : id === "C" && typeof TESTS_C !== "undefined" ? TESTS_C : []; }
const REPORT_TITLES = { A: "Irregularities & Fraud Risk Indicators", B: "Reporting Integrity", C: "Audit Analytics & Data Mining", D: "Risk Ranking & Executive Summary" };
function runReport(id) {
  const res = { id, ran: nowIso(), thresholds: JSON.parse(JSON.stringify(TH())), tests: [] };
  S.results = S.results || {};
  S.results[id] = res;
  for (const T of reportTests(id)) {
    const missing = T.needs.filter(g => !g.some(hasDoc)).map(g => g.map(docName).join(" or "));
    const r = { id: T.id, title: T.title, what: T.what, refs: T.refs, cycle: T.cycle, nature: T.nature, dept: T.dept, sens: T.sens, findings: [], info: [] };
    const outScope = T.cycle === "Compliance" && !complianceInScope();
    if (outScope) { r.status = "Outside scope"; r.reason = "Statutory compliance is not in the scope of this engagement"; }
    else if (missing.length) { r.status = "Not performed"; r.reason = "Data not provided: " + missing.join("; "); }
    else {
      try { const out = T.run(); Object.assign(r, out); r.status = out.notPerformed ? "Not performed" : "Performed"; if (out.notPerformed) r.reason = out.notPerformed; }
      catch (e) { r.status = "Error"; r.reason = String(e.message || e); console.error(e); }
    }
    r.findings.forEach(f => { f.test = T.id; f.dept = f.dept || T.dept; f.restricted = f.restricted || T.sens === "Restricted"; });
    res.tests.push(r);
  }
  const n = res.tests.reduce((a, t) => a + t.findings.length, 0);
  logEvent(`Report ${id} tests run`, `${res.tests.filter(t => t.status === "Performed").length} of ${res.tests.length} tests performed; ${n} finding(s).`);
  return res;
}
function runAllReports() { S.results = { prepVersion: S.prepVersion }; ["A", "B", "C"].forEach(id => { if (reportTests(id).length) runReport(id); }); S.results.prepVersion = S.prepVersion; if (typeof buildReportD === "function") { buildReportD(); logEvent("Report D scored", `Overall ${S.results.D.overall}; ${S.results.D.all.length} red flag(s) scored; ${S.results.D.clusters.length} linked group(s).`); } }
function allResults() { return S.results ? ["A", "B", "C", "D"].filter(k => S.results[k]).map(k => S.results[k]) : []; }
