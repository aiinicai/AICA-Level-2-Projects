/* AuditPrism AI - Stage 4: Report B, Reporting Integrity.
   Do the reported numbers agree with the books, and do the books agree with outside evidence? */
"use strict";

S.reconItems = S.reconItems || [];   // known reconciling items between MIS and books: {mis, amount, desc}

function booksModel() {
  const tb = recordsOf("trial_balance");
  const fsF = filesOf("financial_statements")[0];
  const grpRows = fsF && fsF.prep && fsF.prep.tables ? (fsF.prep.tables.find(T => /group/i.test(T.name)) || {}).rows : null;
  const acc2line = {};
  if (grpRows) grpRows.forEach(r => { if (r && r[0] && /^\d{3,}$/.test(String(r[1]).trim())) acc2line[String(r[1]).trim()] = cleanText(r[0]); });
  const bsLabels = new Set(fsF && fsF.prep && fsF.prep.items ? fsF.prep.items.filter(i => /balance sheet/i.test(i.table)).map(i => hnorm(i.label)) : []);
  const isPL = acc => acc2line[acc] ? !bsLabels.has(hnorm(acc2line[acc])) : /^[4-9]/.test(acc);
  const byLine = {}, byAcc = {};
  tb.forEach(r => { const a = String(r.account || ""); byAcc[a] = r; const l = acc2line[a]; if (l) byLine[hnorm(l)] = (byLine[hnorm(l)] || 0) + (r.closing || 0); });
  const plNet = tb.filter(r => isPL(String(r.account || ""))).reduce((a, r) => a + (r.closing || 0), 0);
  return { tb, fsF, acc2line, isPL, byLine, byAcc, pbt: -plNet, hasGrouping: !!Object.keys(acc2line).length };
}
function misFile() { return filesOf("mis_presentation")[0]; }
function misValue(label) {
  const f = misFile(); if (!f || !f.prep || !f.prep.items) return null;
  const items = f.prep.items, n = hnorm(label);
  const it = items.find(i => i.source === "Table" && hnorm(i.label) === n) || items.find(i => i.source === "Text" && hnorm(i.label) === n);
  return it ? { value: it.inr, it } : null;
}
const MON3 = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
function monthKey(label) { const m = String(label).match(/([A-Za-z]{3})[a-z]*[-\s']*(\d{2,4})/); if (!m || !MON3[m[1].toLowerCase()]) return null; let y = +m[2]; if (y < 100) y += 2000; return `${y}-${String(MON3[m[1].toLowerCase()]).padStart(2, "0")}`; }

const TESTS_B = [
  {
    id: "B-CHN", title: "Books chain: ledger → trial balance → financial statements → MIS", needs: [["trial_balance"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Ties each link of the chain: the ledger dump to the trial balance, the trial balance to the financial statements, and the books to the MIS presented to management. Known reconciling items (e.g. regrouping in the MIS) are matched first; only unexplained differences are reported.",
    run() {
      const t = TH(), M = booksModel(), findings = [], info = [], tol = t.reconToleranceRs;
      // 1. ledger dump vs trial balance
      const gl = recordsOf("gl_dump");
      if (gl.length) {
        const mov = {}; gl.forEach(r => { const a = String(r.account || ""); mov[a] = mov[a] || { dr: 0, cr: 0 }; if (r.amount > 0) mov[a].dr += r.amount; else mov[a].cr -= r.amount || 0; });
        let bad = [];
        M.tb.forEach(r => { const a = String(r.account || ""), m = mov[a] || { dr: 0, cr: 0 };
          const tbMov = r.debit !== undefined && r.debit !== null ? (r.debit || 0) - (r.credit || 0) : (r.closing || 0) - (r.opening || 0);
          if (Math.abs((m.dr - m.cr) - tbMov) > 1) bad.push({ account: a, name: r.account_name, ledger_movement: m.dr - m.cr, tb_movement: tbMov }); });
        Object.keys(mov).filter(a => !M.byAcc[a]).forEach(a => bad.push({ account: a, name: "(not in trial balance)", ledger_movement: mov[a].dr - mov[a].cr, tb_movement: 0 }));
        info.push(bad.length ? `Ledger vs trial balance: ${bad.length} account(s) differ.` : `Ledger vs trial balance: all ${M.tb.length} accounts agree (movement in the ledger dump = movement in the trial balance).`);
        if (bad.length) findings.push({ key: "chn:gltb", sev: "High", title: `Ledger dump does not agree with the trial balance for ${bad.length} account(s)`, detail: bad.slice(0, 5).map(b => `${b.account} ${b.name}: ledger ${rs(b.ledger_movement)}, TB ${rs(b.tb_movement)}`).join("; ") + ".", amount: bad.reduce((a, b) => a + Math.abs(b.ledger_movement - b.tb_movement), 0), rows: bad });
      } else info.push("Ledger vs trial balance: not performed (ledger dump not provided).");
      // 2. trial balance vs financial statements (line by line, using the client's GL grouping)
      if (M.fsF && M.hasGrouping) {
        const fsItems = M.fsF.prep.items.filter(i => !/total|profit|^tax/i.test(i.label));
        const diffs = [];
        fsItems.forEach(i => {
          const k = hnorm(i.label); let books = M.byLine[k];
          if (books === undefined) { const alt = Object.keys(M.byLine).find(x => k.startsWith(x) || x.startsWith(k)); if (alt) books = M.byLine[alt]; }
          if (books === undefined) return;
          const fsRs = i.value * UNIT[i.unit], tbRs = books;
          const d = Math.abs(fsRs) - Math.abs(tbRs);   // statements show credits as positive figures: compare magnitudes
          if (!/other equity/i.test(i.label) && Math.abs(d) > Math.max(tol, UNIT[i.unit] * 0.011)) diffs.push({ line: i.label, sheet: i.table, fs: fsRs, books: Math.abs(tbRs), diff: d });
        });
        const pbtFs = M.fsF.prep.items.find(i => /^profit before tax/i.test(i.label));
        if (pbtFs) { const d = pbtFs.value * UNIT[pbtFs.unit] - M.pbt; if (Math.abs(d) > Math.max(tol, UNIT[pbtFs.unit] * 0.011)) diffs.push({ line: "Profit before tax", sheet: pbtFs.table, fs: pbtFs.value * UNIT[pbtFs.unit], books: M.pbt, diff: d, note: "also reported in Report A (manipulated totals)" }); }
        info.push(diffs.length ? `Trial balance vs financial statements: ${diffs.length} line(s) differ.` : "Trial balance vs financial statements: every line agrees with the grouped trial balance.");
        diffs.forEach(d => findings.push({ key: `chn:tbfs:${hnorm(d.line)}`, sev: "High", title: `Financial statements vs trial balance: '${d.line}' differs by ${rs0(Math.abs(d.diff))}`, detail: `Financial statements ${rs0(d.fs)}; trial balance (grouped) ${rs0(d.books)}.${d.note ? " " + d.note[0].toUpperCase() + d.note.slice(1) + "." : ""}`, amount: Math.abs(d.diff), rows: [d] }));
      } else info.push("Trial balance vs financial statements: not performed (financial statements or their GL grouping not provided).");
      // 3. MIS vs books, with known reconciling items
      const mf = misFile();
      if (mf && mf.prep && mf.prep.items) {
        const rows = [];
        t.misLineMap.forEach(mp => {
          const mv = misValue(mp.mis); if (!mv) return;
          let books;
          if (mp.fs.includes("*PL")) books = M.pbt;
          else { const ks = mp.fs.map(hnorm); books = mp.sign * Object.entries(M.byLine).filter(([k]) => ks.includes(k)).reduce((a, [, v]) => a + v, 0); if (!Object.keys(M.byLine).some(k => ks.includes(k))) return; }
          const explained = S.reconItems.filter(r => hnorm(r.mis) === hnorm(mp.mis)).reduce((a, r) => a + Number(r.amount || 0), 0);
          const diff = mv.value - books, unexpl = diff - explained;
          const unitTol = UNIT[mv.it.unit] * 0.006 + tol;
          rows.push({ mis_line: mp.mis, mis: mv.value, books, difference: diff, explained, unexplained: unexpl, flag: Math.abs(unexpl) > unitTol });
        });
        P_mis = rows;
        const bad = rows.filter(r => r.flag);
        info.push(`MIS vs books: ${rows.length} MIS line(s) compared; ${bad.length} with unexplained differences; ${S.reconItems.length} known reconciling item(s) entered.`);
        // monthly revenue from the MIS chart vs the ledger
        const chart = mf.prep.items.filter(i => i.source === "Chart" && monthKey(i.label));
        let monthly = [];
        if (chart.length && gl.length && M.hasGrouping) {
          const revAcc = new Set(Object.entries(M.acc2line).filter(([, l]) => hnorm(l) === hnorm("Revenue from operations")).map(([a]) => a));
          const byM = {}; gl.filter(r => revAcc.has(String(r.account))).forEach(r => { const k = (r.date || "").slice(0, 7); byM[k] = (byM[k] || 0) - (r.amount || 0); });
          monthly = chart.map(c => { const k = monthKey(c.label); return { month: c.label, mis: c.inr, books: byM[k] || 0, difference: c.inr - (byM[k] || 0) }; });
          const diffs = monthly.map(m => Math.abs(m.difference)).sort((a, b) => a - b), med = diffs[Math.floor(diffs.length / 2)] || 0;
          const peak = monthly.filter(m => Math.abs(m.difference) > Math.max(3 * med, 5 * UNIT[chart[0].unit] * 0.006 + tol, 100000));
          monthly.forEach(m => m.flag = peak.includes(m));
        }
        bad.forEach(r => {
          const peaks = monthly.filter(m => m.flag);
          findings.push({ key: `chn:mis:${hnorm(r.mis_line)}`, sev: Math.abs(r.unexplained) > 1000000 ? "High" : "Medium", title: `MIS '${r.mis_line}' ${r.unexplained > 0 ? "exceeds" : "is below"} the books by ${rs0(Math.abs(r.unexplained))} (unexplained)`,
            detail: `MIS ${rs0(r.mis)}; books ${rs0(r.books)}; difference ${rs0(r.difference)}${r.explained ? `, of which ${rs0(r.explained)} is explained by known reconciling items` : ""}.${/revenue/i.test(r.mis_line) && peaks.length ? ` Monthly MIS revenue shows the gap in ${peaks.map(m => m.month + " (" + rs0(m.difference) + ")").join(", ")}.` : ""}`,
            amount: Math.abs(r.unexplained), rows: /revenue/i.test(r.mis_line) && monthly.length ? rows.concat(monthly) : rows });
        });
        return { findings, info, misRows: rows, monthly };
      } else info.push("MIS vs books: not performed (MIS presentation not provided).");
      return { findings, info };
    }
  },
  {
    id: "B-CUT", title: "Year-end cut-off (sales reversed after year end)", needs: [["sales_register"]], dept: "Sales & Marketing", sens: "Normal",
    what: "Sales invoiced in the last days of the year and cancelled by credit notes soon after the year end may have been booked to inflate revenue.",
    run() {
      const t = TH(), sr = recordsOf("sales_register"), end = S.eng.periodTo;
      const lo = new Date(new Date(end + "T00:00:00").getTime() - (t.cutoffDays - 1) * 864e5).toISOString().slice(0, 10);
      const hi = new Date(new Date(end + "T00:00:00").getTime() + 30 * 864e5).toISOString().slice(0, 10);
      const inv = sr.filter(r => !r.is_credit_note && r.date >= lo && r.date <= end);
      const cns = sr.filter(r => r.is_credit_note && r.date > end && r.date <= hi);
      const byNo = {}; inv.forEach(r => byNo[dkey(r.invoice_no)] = r);
      const hits = [];
      cns.forEach(c => { const o = c.ref_invoice ? byNo[dkey(c.ref_invoice)] : inv.find(r => (r.customer_code || r.customer_name) === (c.customer_code || c.customer_name) && Math.abs(Math.abs(c.total) - r.total) < 1); if (o) hits.push({ inv: o, cn: c }); });
      const byC = {}; hits.forEach(h => (byC[h.inv.customer_code || h.inv.customer_name] = byC[h.inv.customer_code || h.inv.customer_name] || []).push(h));
      const findings = Object.entries(byC).map(([c, hs]) => {
        const tot = hs.reduce((a, h) => a + h.inv.total, 0), tx = hs.reduce((a, h) => a + (h.inv.taxable || 0), 0), full = hs.every(h => Math.abs(Math.abs(h.cn.total) - h.inv.total) < 1);
        return { key: "cut:" + c, sev: "High", title: `${vlabel(hs[0].inv.customer_code, hs[0].inv.customer_name)}: ${hs.length} late-March invoice(s) ${full ? "fully " : ""}reversed after year end`,
          detail: `${hs.map(h => `${h.inv.invoice_no} (${fmtD(h.inv.date)}, ${rs(h.inv.total)}) reversed by ${h.cn.invoice_no} on ${fmtD(h.cn.date)}`).join("; ")}. Revenue of ${rs(tx)} (taxable) booked in the year was cancelled after the year end.${h0remark(hs)}`,
          amount: tot, rows: hs.flatMap(h => [h.inv, h.cn]) };
      });
      const after = sr.filter(r => r.date > end).length;
      return { findings, info: [`Invoices in the last ${t.cutoffDays} days of the year: ${inv.length}; credit notes in the 30 days after: ${cns.length}. ${after ? `${after} subsequent-period row(s) available.` : "No subsequent-period data provided: add the next month's sales register to complete this test."}`] };
    }
  },
  {
    id: "B-PCE", title: "Post-closing and back-dated entries", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Restricted",
    what: "Entries dated within the year but keyed after the books were closed, especially those that change profit.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump"), end = S.eng.periodTo, M = booksModel();
      const closed = new Date(new Date(end + "T00:00:00").getTime() + t.postClosingDays * 864e5).toISOString().slice(0, 10);
      if (!gl.some(r => r.entry_date)) return { findings: [], info: ["The ledger dump has no entry (keying) date column."], notPerformed: "No entry date in the ledger dump" };
      const docs = {};
      gl.filter(r => r.date && r.date <= end && r.entry_date && r.entry_date > closed).forEach(r => { const d = docs[r.doc_no] = docs[r.doc_no] || { lines: [], profit: 0 }; d.lines.push(r); if (M.isPL(String(r.account || ""))) d.profit -= r.amount || 0; });
      const list = Object.entries(docs);
      const findings = list.map(([doc, d]) => { const r = d.lines[0];
        return { key: "pce:" + doc, sev: Math.abs(d.profit) > 100000 ? "High" : "Medium", restricted: true, title: `Document ${doc} dated ${fmtD(r.date)} keyed on ${fmtD(r.entry_date)} by ${r.user || "-"}`,
          detail: `${r.text || ""}. ${daysBetween(end, r.entry_date)} days after the year end. Effect on profit: ${d.profit >= 0 ? "increase" : "decrease"} of ${rs(Math.abs(d.profit))}.`, amount: Math.abs(d.profit) || Math.max(...d.lines.map(x => Math.abs(x.amount || 0))), rows: d.lines }; });
      const tot = list.reduce((a, [, d]) => a + d.profit, 0);
      return { findings, info: [`Books treated as closed on ${fmtD(closed)} (period end + ${t.postClosingDays} days, change in Settings). ${list.length} document(s) keyed after that${list.length ? `; together they ${tot >= 0 ? "increase" : "decrease"} profit by ${rs(Math.abs(tot))}` : ""}.`] };
    }
  },
  {
    id: "B-REG", title: "Registers vs ledger", needs: [["gl_dump"], ["purchase_register", "sales_register"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Every purchase and sales invoice in the ledger should appear in the register, and the reverse.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump"), end = S.eng.periodTo, findings = [], info = [];
      const isType = (r, list) => list.some(x => dkey(r.doc_type) === dkey(x));
      for (const [dt, types, label, partyF] of [["purchase_register", t.purchaseDocTypes, "purchase", "vendor"], ["sales_register", t.salesDocTypes, "sales", "customer"]]) {
        const reg = recordsOf(dt).filter(r => !r.date || r.date <= end); if (!reg.length) continue;
        const glDocs = {}; gl.filter(r => isType(r, types)).forEach(r => { const d = glDocs[r.doc_no] = glDocs[r.doc_no] || { doc: r.doc_no, date: r.date, ref: r.reference, party: r[partyF] || r.party, amt: 0, text: r.text }; d.amt = Math.max(d.amt, Math.abs(r.amount || 0)); });
        const regDocs = new Set(reg.map(r => String(r.doc_no || "")).filter(Boolean)), regInv = new Set(reg.map(r => dkey(r.invoice_no))), regInvP = new Set(reg.map(r => dkey(r.invoice_no) + "|" + dkey(r[partyF + "_code"] || "")));
        const missing = Object.values(glDocs).filter(d => !regDocs.has(String(d.doc)) && !(d.party ? regInvP.has(dkey(d.ref) + "|" + dkey(d.party)) : regInv.has(dkey(d.ref))));
        const glRefs = new Set(Object.values(glDocs).map(d => dkey(d.ref))), glNos = new Set(Object.keys(glDocs));
        const notInGl = Object.keys(glDocs).length ? reg.filter(r => !(r.doc_no && glNos.has(String(r.doc_no))) && !glRefs.has(dkey(r.invoice_no))) : [];
        info.push(`${label[0].toUpperCase() + label.slice(1)}: ${Object.keys(glDocs).length.toLocaleString("en-IN")} ledger documents vs ${reg.length.toLocaleString("en-IN")} register rows in the period.`);
        missing.forEach(d => findings.push({ key: `reg:${label}:${d.doc}`, sev: "High", title: `${label === "purchase" ? "Purchase" : "Sales"} document ${d.doc} is in the ledger but not in the ${label} register`, detail: `Dated ${fmtD(d.date)}, party ${d.party || "-"}, reference ${d.ref || "-"}, ${rs(d.amt)}. ${d.text || ""}`, amount: d.amt, rows: gl.filter(r => r.doc_no === d.doc) }));
        if (notInGl.length) findings.push({ key: `reg:${label}:notgl`, sev: "High", title: `${notInGl.length} ${label} register row(s) not found in the ledger`, detail: notInGl.slice(0, 5).map(r => `${r.invoice_no} ${fmtD(r.date)} ${rs(r.total)}`).join("; "), amount: notInGl.reduce((a, r) => a + Math.abs(r.total || 0), 0), rows: notInGl });
      }
      return { findings, info };
    }
  },
  {
    id: "B-SUS", title: "Suspense and clearing balances at year end", needs: [["trial_balance"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Suspense, clearing or unidentified accounts should be nil at the year end. A balance means something was not accounted for properly.",
    run() {
      const t = TH(), tb = recordsOf("trial_balance"), gl = recordsOf("gl_dump");
      const sus = tb.filter(r => t.suspenseWords.some(w => String(r.account_name || "").toLowerCase().includes(w)) && Math.abs(r.closing || 0) > 1);
      return { findings: sus.map(r => ({ key: "sus:" + r.account, sev: Math.abs(r.closing) > 100000 ? "High" : "Medium", title: `${r.account} ${r.account_name}: ${rs(Math.abs(r.closing))} ${r.closing > 0 ? "Dr" : "Cr"} at year end`,
        detail: gl.filter(g => String(g.account) === String(r.account)).slice(0, 5).map(g => `${fmtD(g.date)} ${g.doc_no} ${rs(g.amount)} "${g.text || ""}" by ${g.user || "-"}`).join("; ") || "No ledger detail available.", amount: Math.abs(r.closing), rows: gl.filter(g => String(g.account) === String(r.account)) })),
        info: [`${tb.length} accounts checked for: ${t.suspenseWords.join(", ")}.`] };
    }
  },
  {
    id: "B-SGN", title: "Creditors with debit balances and debtors with credit balances", needs: [["creditors_ledger", "debtors_ledger"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Supplier accounts in debit (advances, overpayments) and customer accounts in credit (advances, unadjusted receipts), especially old ones with no movement.",
    run() {
      const findings = [], info = [];
      for (const [dt, wrong, label, dept] of [["creditors_ledger", 1, "Creditor", "Purchase"], ["debtors_ledger", -1, "Debtor", "Sales & Marketing"]]) {
        const R = recordsOf(dt); if (!R.length) continue;
        const by = {}; R.forEach(r => (by[r.party_code || r.party_name] = by[r.party_code || r.party_name] || []).push(r));
        let n = 0;
        Object.entries(by).forEach(([p, rs_]) => {
          const last = rs_[rs_.length - 1], bal = last.balance_signed; if (bal === undefined || bal === null || Math.sign(bal) !== wrong || Math.abs(bal) < 1) return;
          n++;
          const moved = rs_.some(r => (r.debit || 0) + (r.credit || 0) > 0);
          findings.push({ key: `sgn:${dt}:${p}`, sev: Math.abs(bal) > 100000 ? "Medium" : "Low", dept, title: `${label} ${vlabel(last.party_code, last.party_name)} shows a ${wrong > 0 ? "debit" : "credit"} balance of ${rs(Math.abs(bal))}`,
            detail: `${moved ? "The account had movements during the year." : "No movement during the whole year: an old, unadjusted balance."} Check whether it is an advance, an overpayment or an error, and whether it should be reclassified.`, amount: Math.abs(bal), rows: rs_.slice(-5) });
        });
        info.push(`${Object.keys(by).length} ${label.toLowerCase()} accounts checked; ${n} with the opposite balance.`);
      }
      return { findings, info };
    }
  },
  {
    id: "B-STK", title: "Stock ledger vs trial balance", needs: [["stock_ledger"], ["trial_balance"]], dept: "Accounts & Finance", sens: "Normal",
    what: "The closing value of stock in the stock ledger should equal the inventory balances in the trial balance, class by class.",
    run() {
      const st = recordsOf("stock_ledger"), tb = recordsOf("trial_balance");
      const val = {}, cls = {};
      st.forEach(r => { const k = r.item_class || "All"; val[k] = (val[k] || 0) + (r.value_in != null || r.value_out != null ? (r.value_in || 0) - (r.value_out || 0) : ((r.qty_in || 0) - (r.qty_out || 0)) * (r.rate || 0)); cls[k] = 1; });
      const inv = tb.filter(r => /inventor|stock/i.test(r.account_name || "") && !/change|write|adjust/i.test(r.account_name || ""));
      const rows = [], findings = [];
      let tSt = 0, tTb = 0;
      Object.keys(val).forEach(c => {
        const acc = inv.filter(r => hnorm(r.account_name).includes(hnorm(c)) || hnorm(c).split(" ").every(w => hnorm(r.account_name).includes(w)));
        const b = acc.reduce((a, r) => a + (r.closing || 0), 0);
        rows.push({ class: c, stock_ledger: val[c], trial_balance: acc.length ? b : null, accounts: acc.map(r => r.account).join(", "), difference: acc.length ? b - val[c] : null });
        tSt += val[c];
      });
      tTb = inv.reduce((a, r) => a + (r.closing || 0), 0);
      rows.filter(r => r.difference !== null && Math.abs(r.difference) > 1).forEach(r => findings.push({ key: "stk:" + r.class, sev: Math.abs(r.difference) > 100000 ? "High" : "Medium", title: `${r.class}: trial balance ${r.difference > 0 ? "exceeds" : "is below"} the stock ledger by ${rs(Math.abs(r.difference))}`,
        detail: `Stock ledger closing value ${rs(r.stock_ledger)}; trial balance (${r.accounts}) ${rs(r.trial_balance)}. Look for manual journals to the inventory account.${postClosingHint(r.accounts)}`, amount: Math.abs(r.difference), rows }));
      if (!findings.length && Math.abs(tTb - tSt) > 1) findings.push({ key: "stk:total", sev: "High", title: `Total inventory: trial balance differs from the stock ledger by ${rs(tTb - tSt)}`, detail: `Stock ledger ${rs(tSt)}; trial balance ${rs(tTb)}.`, amount: Math.abs(tTb - tSt), rows });
      return { findings, info: [`Stock ledger closing value ${rs(tSt)}; inventory in the trial balance ${rs(tTb)} (${inv.length} account(s)).`] };
    }
  },
  {
    id: "B-BRS", title: "Bank reconciliation re-performed", needs: [["bank_book"], ["bank_statement"]], dept: "Treasury", sens: "Normal",
    what: "Matches the bank book with the bank statement entry by entry, rebuilds the reconciliation at the year end and compares it with the company's BRS: stale cheques, debits never recorded in the books, and BRS lines that do not match the evidence.",
    run() {
      const t = TH(), end = S.eng.periodTo, bb = recordsOf("bank_book").filter(r => (r.receipts || 0) + (r.payments || 0) > 0), st = recordsOf("bank_statement");
      const brs = recordsOf("brs"), findings = [], info = [];
      // match by direction + amount, statement date within window after book date
      const pool = {}; st.forEach((s, i) => { s._i = i; const k = (s.withdrawal ? "o" : "i") + Math.round((s.withdrawal || s.deposit || 0) * 100); (pool[k] = pool[k] || []).push(s); });
      const used = new Set(), unmatchedBook = [];
      bb.sort((a, b) => a.date < b.date ? -1 : 1).forEach(b => {
        const k = (b.payments ? "o" : "i") + Math.round((b.payments || b.receipts || 0) * 100);
        const c = (pool[k] || []).filter(s => !used.has(s._i) && daysBetween(b.date, s.date) >= -3 && daysBetween(b.date, s.date) <= t.bankMatchDays + 30)
          .sort((x, y) => Math.abs(daysBetween(b.date, x.date)) - Math.abs(daysBetween(b.date, y.date)))[0];
        if (c) { used.add(c._i); b._clear = c.date; } else unmatchedBook.push(b);
      });
      const bookFY = bb.filter(r => r.date <= end);
      const unpresented = bookFY.filter(b => b.payments && (!b._clear || b._clear > end));
      const transit = bookFY.filter(b => b.receipts && (!b._clear || b._clear > end));
      const notInBooks = st.filter(s => s.date <= end && !used.has(s._i));
      const stale = unpresented.filter(b => daysBetween(b.date, end) > t.staleChequeDays);
      const bookBal = (bb.length ? recordsOf("bank_book").filter(r => r.date <= end && r.balance != null).pop() : null);
      const stBal = st.filter(s => s.date <= end && s.balance != null).pop();
      const sum = (a, f) => a.reduce((x, r) => x + (r[f] || 0), 0);
      const nibDr = notInBooks.filter(s => s.withdrawal), nibCr = notInBooks.filter(s => s.deposit);
      const rebuilt = bookBal ? bookBal.balance + sum(unpresented, "payments") - sum(transit, "receipts") - sum(nibDr, "withdrawal") + sum(nibCr, "deposit") : null;
      info.push(`${bb.length.toLocaleString("en-IN")} bank book entries matched with ${st.length.toLocaleString("en-IN")} statement lines; ${used.size.toLocaleString("en-IN")} matched.`);
      if (bookBal && stBal) info.push(`At ${fmtD(end)}: bank book ${rs(bookBal.balance)}; statement ${rs(stBal.balance)}. Rebuilt reconciliation: book + unpresented ${rs(sum(unpresented, "payments"))} − in transit ${rs(sum(transit, "receipts"))} − debits not in books ${rs(sum(nibDr, "withdrawal"))} + credits not in books ${rs(sum(nibCr, "deposit"))} = ${rs(rebuilt)} ${Math.abs(rebuilt - stBal.balance) < 1 ? "(agrees with the statement)" : `(differs from the statement by ${rs(rebuilt - stBal.balance)})`}.`);
      stale.forEach(b => findings.push({ key: "brs:stale:" + (b.cheque_no || b.voucher_no), sev: "Medium", title: `Stale cheque ${b.cheque_no || ""} of ${fmtD(b.date)} for ${rs(b.payments)} still unpresented`,
        detail: `${b.particulars || ""}: issued ${daysBetween(b.date, end)} days before the year end and not presented${b._clear ? ` until ${fmtD(b._clear)}` : " at all"}. A cheque is valid for 3 months; it should be written back or reissued.`, amount: b.payments, rows: [b] }));
      nibDr.forEach(s => {
        const charge = /charge|fee|commission|gst on/i.test(s.description || "");
        const inBrs = brs.find(r => Math.abs(Math.abs(r.amount || 0) - s.withdrawal) < 1);
        if (charge && s.withdrawal < 25000) return;   // routine bank charges: shown in info only
        findings.push({ key: "brs:nib:" + s._i, sev: "High", title: `Statement debit of ${rs(s.withdrawal)} on ${fmtD(s.date)} is not recorded in the books`,
          detail: `"${s.description}". ${charge ? "Described as charges." : "Not a bank charge: a payment out of the account that the books do not show."}${inBrs ? "" : " The company's BRS does not show it separately."}`, amount: s.withdrawal, rows: [s] });
      });
      if (nibDr.length) info.push(`Statement debits not in the books: ${nibDr.map(s => `${fmtD(s.date)} ${rs(s.withdrawal)} "${s.description}"`).join("; ")}.`);
      // compare with the company's BRS lines
      if (brs.length) {
        const amtAbs = r => Math.abs(r.amount || 0);
        const expected = [...unpresented.map(b => ({ kind: "unpresented", amt: b.payments, d: b })), ...transit.map(b => ({ kind: "transit", amt: b.receipts, d: b })), ...nibDr.map(s => ({ kind: "debit not in books", amt: s.withdrawal, d: s })), ...nibCr.map(s => ({ kind: "credit not in books", amt: s.deposit, d: s }))];
        const lines = brs.filter(r => !/balance as per/i.test(r.particulars || ""));
        const unsup = lines.filter(r => !expected.some(e => Math.abs(e.amt - amtAbs(r)) < 1));
        unsup.forEach(r => {
          const combo = expected.filter(e => e.kind === "debit not in books");
          const comboSum = combo.reduce((a, e) => a + e.amt, 0);
          const disguised = Math.abs(comboSum - amtAbs(r)) < 1 && combo.length > 1;
          findings.push({ key: "brs:line:" + hnorm(r.particulars), sev: "High", title: `BRS line '${r.particulars}' (${rs(amtAbs(r))}) is not supported by the statement`,
            detail: disguised ? `The amount equals ${combo.map(e => `"${e.d.description}" ${rs(e.amt)}`).join(" + ")}. ${combo.filter(e => !/charge/i.test(e.d.description)).map(e => `"${e.d.description}" (${rs(e.amt)}) is a payment to a party, not a bank charge`).join("; ")}: the BRS hides it under bank charges.` : "No matching item was found in the re-performed reconciliation.",
            amount: amtAbs(r), rows: [r].concat(combo.map(e => e.d)) });
        });
        const top = brs.find(r => /as per bank book|as per books/i.test(r.particulars || "")), bot = brs.find(r => /as per bank statement|as per statement|as per pass ?book/i.test(r.particulars || ""));
        if (top && bookBal && Math.abs(top.amount - bookBal.balance) > 1) findings.push({ key: "brs:top", sev: "High", title: "BRS opening figure does not equal the bank book balance", detail: `BRS ${rs(top.amount)}; bank book ${rs(bookBal.balance)}.`, amount: Math.abs(top.amount - bookBal.balance), rows: [top] });
        if (bot && stBal && Math.abs(bot.amount - stBal.balance) > 1) findings.push({ key: "brs:bot", sev: "High", title: "BRS closing figure does not equal the bank statement balance", detail: `BRS ${rs(bot.amount)}; statement ${rs(stBal.balance)}.`, amount: Math.abs(bot.amount - stBal.balance), rows: [bot] });
        info.push(`Company BRS: ${lines.length} reconciling line(s); ${unsup.length} not supported by the re-performed reconciliation.`);
      } else info.push("Company BRS not provided: reconciliation re-performed without comparison.");
      return { findings, info };
    }
  },
  {
    id: "B-CRT", title: "Bank balance certificate vs books", needs: [["bank_certificate"]], dept: "Treasury", sens: "Normal",
    what: "Every account on the bank's certificate should agree with the statement or the books, and every account the bank reports should be in the books.",
    run() {
      const M = booksModel(), cert = recordsOf("bank_certificate"), tb = recordsOf("trial_balance").filter(r => !M.isPL(String(r.account || "")) && !/interest|charges/i.test(r.account_name || "")), st = recordsOf("bank_statement"), end = S.eng.periodTo, findings = [], rows = [];
      const stBal = st.filter(s => s.date <= end && s.balance != null).pop();
      const KW = [["current", /bank|current a/i], ["cash credit", /cash credit|\bcc\b|overdraft/i], ["term loan", /term loan/i], ["fixed deposit", /fixed deposit|\bfd\b|deposit/i]];
      cert.forEach(c => {
        const kind = KW.find(([k]) => String(c.account || "").toLowerCase().includes(k.split(" ")[0]));
        let books = null, src = "";
        if (kind && kind[0] === "current" && stBal) { books = stBal.balance; src = "bank statement balance at year end"; }
        else if (kind) { const acc = tb.filter(r => kind[1].test(r.account_name || "") && !(kind[0] !== "fixed deposit" && /deposit/i.test(r.account_name || ""))); if (acc.length) { books = Math.abs(acc.reduce((a, r) => a + (r.closing || 0), 0)); src = acc.map(r => `${r.account} ${r.account_name}`).join(", "); } }
        rows.push({ account: c.account, certificate: c.balance, books, compared_with: src || "not found" });
        if (books === null) findings.push({ key: "crt:" + hnorm(c.account), sev: "High", title: `${c.account} of ${rs(c.balance)} on the bank certificate is not in the books`,
          detail: `${c.account_no ? c.account_no + ". " : ""}${c.remarks ? c.remarks + ". " : ""}No matching account in the trial balance. An unrecorded ${/deposit/i.test(c.account) ? "deposit (and the interest on it)" : "account"} must be investigated and recorded.`, amount: c.balance || 0, rows: [c] });
        else if (Math.abs(Math.abs(books) - Math.abs(c.balance || 0)) > 1) findings.push({ key: "crt:" + hnorm(c.account), sev: "High", title: `${c.account}: certificate ${rs(c.balance)} vs ${rs(books)}`, detail: `Compared with ${src}.`, amount: Math.abs(Math.abs(books) - Math.abs(c.balance)), rows: [c] });
      });
      return { findings, info: [`${cert.length} account(s) on the certificate compared.`], table: rows };
    }
  },
  {
    id: "B-CNF", title: "Balance confirmations vs books", needs: [["balance_confirmations"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Differences between the balance a supplier or customer confirms and the books, confirmations not received, and the books' figure on the confirmation not matching the ledger.",
    run() {
      const cf = recordsOf("balance_confirmations"), findings = [];
      const led = {}; ["creditors_ledger", "debtors_ledger"].forEach(dt => recordsOf(dt).forEach(r => { led[r.party_code || r.party_name] = Math.abs(r.balance_signed ?? 0); }));
      const cutHits = (S.results && S.results.B ? (S.results.B.tests.find(t => t.id === "B-CUT") || { findings: [] }).findings : []).map(f => f.key.replace("cut:", ""));
      cf.forEach(r => {
        const p = r.party_code || r.party_name, lab = vlabel(r.party_code, r.party_name);
        if (led[p] !== undefined && Math.abs(led[p] - Math.abs(r.book_balance || 0)) > 1) findings.push({ key: "cnf:led:" + p, sev: "Medium", title: `${lab}: balance sent for confirmation differs from the ledger`, detail: `Confirmation request ${rs(r.book_balance)}; ledger ${rs(led[p])}.`, amount: Math.abs(led[p] - Math.abs(r.book_balance || 0)), rows: [r] });
        if (r.confirmed_balance === null || r.confirmed_balance === undefined) {
          if (/no response|not received|pending/i.test(r.status || "") || !r.status) findings.push({ key: "cnf:nr:" + p, sev: "Medium", title: `${lab}: no response to the balance confirmation`, detail: `Balance as per books ${rs(r.book_balance)}. Perform alternative procedures (subsequent payments/receipts, invoices, delivery documents).`, amount: Math.abs(r.book_balance || 0), rows: [r] });
          return;
        }
        const d = r.confirmed_balance - r.book_balance;
        if (Math.abs(d) > 1) findings.push({ key: "cnf:diff:" + p, sev: Math.abs(d) > 100000 ? "High" : "Medium", title: `${lab} confirms ${rs(Math.abs(d))} ${d > 0 ? "more" : "less"} than the books`,
          detail: `Books ${rs(r.book_balance)}; confirmed ${rs(r.confirmed_balance)}.${r.remarks ? ` Party says: "${r.remarks}".` : ""}${cutHits.includes(p) ? " The difference relates to the year-end cut-off finding for this customer." : ""}`, amount: Math.abs(d), rows: [r] });
      });
      return { findings, info: [`${cf.length} confirmation(s): ${cf.filter(r => r.confirmed_balance != null).length} received.`] };
    }
  },
];

let P_mis = [];
function h0remark(hs) { return ""; }
function postClosingHint(accounts) {
  const gl = recordsOf("gl_dump"), end = S.eng.periodTo, cl = new Date(new Date(end + "T00:00:00").getTime() + TH().postClosingDays * 864e5).toISOString().slice(0, 10);
  const accs = String(accounts).split(/,\s*/);
  const late = gl.filter(r => accs.includes(String(r.account)) && r.entry_date && r.entry_date > cl);
  return late.length ? ` ${late.length} post-closing entr${late.length > 1 ? "ies" : "y"} to this account: ${late.map(r => `${r.doc_no} ${rs(r.amount)} "${r.text || ""}" keyed ${fmtD(r.entry_date)}`).join("; ")}.` : "";
}
