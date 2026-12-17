/* AuditPrism AI - Stage 5: Report C, Audit Analytics & Data Mining.
   Analytics that describe the whole population and point the auditor to where risk sits. */
"use strict";

S.sampleCfg = S.sampleCfg || { population: "purchase_register", method: "MUS", size: 25, seed: 2026 };

const BANDS = [0, 10000, 50000, 100000, 500000, 1000000, 5000000];
const bandLabel = i => i === BANDS.length - 1 ? `Above ${rs0(BANDS[i])}` : `${rs0(BANDS[i])} – ${rs0(BANDS[i + 1])}`;
function stratify(values) {
  const rows = BANDS.map((b, i) => ({ band: bandLabel(i), count: 0, value: 0 }));
  values.forEach(v => { v = Math.abs(v || 0); let i = BANDS.length - 1; while (i > 0 && v < BANDS[i]) i--; rows[i].count++; rows[i].value += v; });
  const n = values.length, tot = rows.reduce((a, r) => a + r.value, 0);
  rows.forEach(r => { r.pct_count = n ? +(r.count / n * 100).toFixed(1) : 0; r.pct_value = tot ? +(r.value / tot * 100).toFixed(1) : 0; });
  return rows.filter(r => r.count);
}
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const median = a => { const s = a.slice().sort((x, y) => x - y); const n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 0; };

function fifoAgeing(records, sign, end, buckets) {
  // sign: +1 debtors (debits create the balance), -1 creditors (credits create the balance)
  const byP = {};
  records.forEach(r => (byP[r.party_code || r.party_name] = byP[r.party_code || r.party_name] || []).push(r));
  const out = [];
  for (const [p, rs_] of Object.entries(byP)) {
    rs_.sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
    const last = rs_[rs_.length - 1];
    let bal = (last.balance_signed ?? 0) * sign;
    const row = { party: vlabel(last.party_code, last.party_name), balance: bal, advance: 0 };
    buckets.forEach((b, i) => row[`b${i}`] = 0); row.over = 0;
    if (bal <= 0.5) { row.advance = -bal; row.balance = 0; out.push(row); continue; }
    // walk invoices from the latest backwards (FIFO: payments settle the oldest first)
    const items = [];
    const open = rs_.find(r => /opening/i.test(r.voucher_type || "") || (!r.debit && !r.credit && r.balance_signed != null));
    rs_.forEach(r => { const amt = sign > 0 ? (r.debit || 0) : (r.credit || 0); if (amt > 0) items.push({ date: r.date, amt }); });
    if (open && open.balance_signed * sign > 0) items.unshift({ date: open.date, amt: open.balance_signed * sign, opening: true });
    let left = bal;
    for (let i = items.length - 1; i >= 0 && left > 0.5; i--) {
      const take = Math.min(items[i].amt, left); left -= take;
      const age = daysBetween(items[i].date, end);
      let k = buckets.findIndex(b => age <= b);
      if (k < 0) row.over += take; else row[`b${k}`] += take;
      if (items[i].opening) row.fromOpening = (row.fromOpening || 0) + take;
    }
    if (left > 0.5) row.over += left;
    out.push(row);
  }
  return out;
}

const TESTS_C = [
  {
    id: "C-STR", title: "Stratification of transactions by value", needs: [["purchase_register", "sales_register", "gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Splits each population into value bands, showing how many items and how much value sit in each band. It tells you where testing effort should go and supports sample design.",
    run() {
      const tables = [], info = [];
      const pr = recordsOf("purchase_register"), sr = recordsOf("sales_register").filter(r => !r.is_credit_note && r.date <= S.eng.periodTo), gl = recordsOf("gl_dump");
      if (pr.length) { const t = stratify(pr.map(r => r.total)); tables.push({ title: `Purchase invoices (${pr.length.toLocaleString("en-IN")})`, rows: t, bars: t.map(r => ({ label: r.band, value: r.value })) }); }
      if (sr.length) { const t = stratify(sr.map(r => r.total)); tables.push({ title: `Sales invoices (${sr.length.toLocaleString("en-IN")})`, rows: t, bars: t.map(r => ({ label: r.band, value: r.value })) }); }
      if (gl.length) {
        const mj = {}; gl.filter(r => TH().manualJournalTypes.some(x => dkey(r.doc_type) === dkey(x))).forEach(r => { mj[r.doc_no] = Math.max(mj[r.doc_no] || 0, Math.abs(r.amount || 0)); });
        const v = Object.values(mj); if (v.length) tables.push({ title: `Manual journals (${v.length})`, rows: stratify(v) });
      }
      tables.forEach(t => { const top = t.rows.slice().sort((a, b) => b.pct_value - a.pct_value)[0]; info.push(`${t.title}: the band ${top.band} holds ${top.pct_value}% of the value in ${top.pct_count}% of the items.`); });
      return { findings: [], info, tables };
    }
  },
  {
    id: "C-PAR", title: "Pareto: concentration of vendors and customers", needs: [["purchase_register", "sales_register"]], dept: "Purchase", sens: "Normal",
    what: "Ranks vendors and customers by value with the cumulative share. Heavy dependence on one party is a business risk and can hide irregularities; the top parties are natural candidates for confirmation.",
    run() {
      const t = TH(), tables = [], findings = [], info = [];
      const rp = new Set(((S.results && S.results.A) ? (S.results.A.tests.find(x => x.id === "A-RPT") || { findings: [] }).findings : []).map(f => f.key.split(":")[1]));
      for (const [dt, codeF, nameF, label, dept] of [["purchase_register", "vendor_code", "vendor_name", "Vendors", "Purchase"], ["sales_register", "customer_code", "customer_name", "Customers", "Sales & Marketing"]]) {
        const R = recordsOf(dt).filter(r => !r.date || r.date <= S.eng.periodTo); if (!R.length) continue;
        const by = {}; R.forEach(r => { const k = r[codeF] || r[nameF]; by[k] = by[k] || { party: vlabel(r[codeF], r[nameF]), code: r[codeF], value: 0, count: 0 }; by[k].value += r.total || 0; by[k].count++; });
        const list = Object.values(by).sort((a, b) => b.value - a.value), tot = list.reduce((a, x) => a + x.value, 0);
        let cum = 0; list.forEach((x, i) => { cum += x.value; x.rank = i + 1; x.share_pct = +(x.value / tot * 100).toFixed(1); x.cumulative_pct = +(cum / tot * 100).toFixed(1); if (rp.has(x.code)) x.note = "Related party (Report A)"; });
        const n80 = list.findIndex(x => x.cumulative_pct >= 80) + 1;
        info.push(`${label}: ${list.length} parties; ${n80} make up 80% of the value (${(n80 / list.length * 100).toFixed(0)}% of parties). Largest: ${list[0].party}, ${list[0].share_pct}%.`);
        tables.push({ title: `${label} by value (top 15 of ${list.length})`, rows: list.slice(0, 15).map(x => ({ rank: x.rank, party: x.party, invoices: x.count, value: x.value, share_pct: x.share_pct, cumulative_pct: x.cumulative_pct, note: x.note || "" })), bars: list.slice(0, 15).map(x => ({ label: x.party, value: x.value })) });
        list.filter(x => x.share_pct >= t.paretoSinglePct).forEach(x => findings.push({ key: `par:${dt}:${x.code || x.party}`, sev: "Medium", dept, title: `${x.party} accounts for ${x.share_pct}% of ${label.toLowerCase().slice(0, -1)} value`, detail: `${rs(x.value)} across ${x.count} invoices. Dependence above ${t.paretoSinglePct}% of the total is a concentration risk.`, amount: x.value, rows: [x] }));
      }
      return { findings, info, tables };
    }
  },
  {
    id: "C-AGE", title: "Ageing of debtors and creditors", needs: [["debtors_ledger", "creditors_ledger"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Ages each party's closing balance on a first-in-first-out basis (payments settle the oldest invoices first). Old receivables point to recoverability and provisioning; old payables to disputes or unrecorded settlements.",
    run() {
      const t = TH(), end = S.eng.periodTo, B = t.ageingBuckets, findings = [], tables = [], info = [];
      const hdr = ["0–" + B[0], ...B.slice(1).map((b, i) => `${B[i] + 1}–${b}`)];
      for (const [dt, sign, label, dept] of [["debtors_ledger", 1, "Debtors", "Sales & Marketing"], ["creditors_ledger", -1, "Creditors", "Purchase"]]) {
        const R = recordsOf(dt); if (!R.length) continue;
        const rows = fifoAgeing(R, sign, end, B);
        const tot = { party: "TOTAL", balance: 0, advance: 0, over: 0 }; B.forEach((b, i) => tot[`b${i}`] = 0);
        rows.forEach(r => { tot.balance += r.balance; tot.advance += r.advance; tot.over += r.over; B.forEach((b, i) => tot[`b${i}`] += r[`b${i}`]); });
        const fmtRow = r => Object.assign({ party: r.party, balance: r.balance }, Object.fromEntries(hdr.map((h, i) => [h + " days", r[`b${i}`]])), { [`over ${B[B.length - 1]} days`]: r.over, "advance (opposite balance)": r.advance });
        tables.push({ title: `${label} ageing at ${fmtD(end)}`, rows: rows.filter(r => r.balance > 0.5 || r.advance > 0.5).sort((a, b) => b.balance - a.balance).map(fmtRow).concat([fmtRow(tot)]),
          bars: hdr.map((h, i) => ({ label: h + " d", value: tot[`b${i}`] })).concat([{ label: `>${B[B.length - 1]} d`, value: tot.over }]) });
        const oldIdx = B.findIndex(b => b >= t.ageingFlagDays);
        const oldAmt = r => r.over + B.reduce((a, b, i) => a + (i > oldIdx ? r[`b${i}`] : 0), 0);
        const old = rows.filter(r => oldAmt(r) > 1000);
        info.push(`${label}: total ${rs(tot.balance)}; ${rs(oldAmt(tot))} older than ${t.ageingFlagDays} days in ${old.length} account(s).`);
        old.forEach(r => findings.push({ key: `age:${dt}:${r.party}`, sev: oldAmt(r) > 500000 ? "High" : "Medium", dept, title: `${label.slice(0, -1)} ${r.party}: ${rs(oldAmt(r))} outstanding for more than ${t.ageingFlagDays} days`,
          detail: `Closing balance ${rs(r.balance)}.${r.fromOpening ? ` ${rs(r.fromOpening)} comes from the opening balance (original invoice dates not in this data).` : ""} ${sign > 0 ? "Assess recoverability and the need for a provision." : "Check for disputes, unrecorded payments or balances to write back."}`, amount: oldAmt(r), rows: [fmtRow(r)] }));
      }
      return { findings, info, tables };
    }
  },
  {
    id: "C-TRD", title: "Monthly trends and spikes", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Month-by-month revenue, purchases and gross margin, and a scan of every expense account for months far above its normal level.",
    run() {
      const t = TH(), gl = recordsOf("gl_dump"), M = booksModel(), from = S.eng.periodFrom, to = S.eng.periodTo, findings = [], tables = [], info = [];
      const months = from && to ? monthsBetween(from.slice(0, 7), to.slice(0, 7)) : [...new Set(gl.map(r => (r.date || "").slice(0, 7)))].sort();
      const line = a => hnorm(M.acc2line[String(a)] || "");
      const yearEnd = new Set(gl.filter(r => r.date === to && /closing stock|year.?end|provision/i.test(r.text || "")).map(r => r.doc_no));
      const rev = {}, pur = {};
      gl.forEach(r => { const m = (r.date || "").slice(0, 7), l = line(r.account);
        if (l === hnorm("Revenue from operations")) rev[m] = (rev[m] || 0) - (r.amount || 0);
        if (l === hnorm("Cost of materials consumed") && !/change/i.test(r.account_name || "")) pur[m] = (pur[m] || 0) + (r.amount || 0); });
      const rows = months.map(m => ({ month: MONS[+m.slice(5, 7) - 1] + "-" + m.slice(2, 4), revenue: rev[m] || 0, purchases: pur[m] || 0, margin_pct: rev[m] ? +((1 - (pur[m] || 0) / rev[m]) * 100).toFixed(1) : null }));
      tables.push({ title: "Revenue, purchases and margin by month (from the ledger)", rows, bars: rows.map(r => ({ label: r.month, value: r.revenue })) });
      const mr = rows.map(r => r.margin_pct).filter(x => x !== null), mm = Math.round(median(mr) * 10) / 10;
      info.push(`Median monthly revenue ${rs0(median(rows.map(r => r.revenue)))}; median material margin ${mm}%.`);
      // expense account spikes
      if (M.hasGrouping) {
        const by = {};
        gl.filter(r => M.isPL(String(r.account)) && !yearEnd.has(r.doc_no)).forEach(r => { const k = String(r.account); by[k] = by[k] || { name: r.account_name, m: {} }; const m = (r.date || "").slice(0, 7); by[k].m[m] = (by[k].m[m] || 0) + (r.amount || 0); });
        const spikes = [];
        for (const [a, o] of Object.entries(by)) {
          if (line(a) === hnorm("Revenue from operations") || /change|depreciation/i.test(o.name || "")) continue;
          const vals = months.map(m => o.m[m] || 0), act = vals.filter(v => Math.abs(v) > 0);
          if (act.length < 6) continue;
          const med = median(vals), mad = median(vals.map(v => Math.abs(v - med))) || Math.abs(med) * 0.1;
          months.forEach((m, i) => { const v = vals[i]; if (v > med + t.trendMadFactor * mad && v > t.trendRatio * med && v - med > t.trendMinRs) spikes.push({ account: `${a} ${o.name}`, month: rows[i].month, amount: v, normal: med, times: +(v / (med || 1)).toFixed(1), docs: gl.filter(r => String(r.account) === a && (r.date || "").startsWith(m) && !yearEnd.has(r.doc_no)).sort((x, y) => (y.amount || 0) - (x.amount || 0)).slice(0, 5) }); });
        }
        spikes.forEach(s => findings.push({ key: `trd:${s.account}:${s.month}`, sev: s.times >= 4 ? "Medium" : "Low", title: `${s.account}: ${s.month} is ${s.times} times the normal month`, detail: `${rs(s.amount)} against a normal (median) month of ${rs(s.normal)}. Largest entries: ${s.docs.map(d => `${d.doc_no} ${rs(d.amount)} "${d.text || ""}" by ${d.user || "-"}`).join("; ")}.`, amount: s.amount - s.normal, rows: s.docs }));
        info.push(`${Object.keys(by).length} income and expense accounts scanned for monthly spikes (year-end closing entries excluded).`);
      }
      const low = rows.filter(r => r.margin_pct !== null && mr.length > 3 && r.margin_pct < mm - t.marginDropPts);
      low.forEach(r => findings.push({ key: "trd:margin:" + r.month, sev: "Low", title: `Material margin in ${r.month} is ${r.margin_pct}% against a median of ${mm}%`, detail: `Revenue ${rs(r.revenue)}, purchases ${rs(r.purchases)}. Purchases bunched in one month or revenue held back can explain it; check against stock movements.`, amount: 0, rows: [r] }));
      return { findings, info, tables };
    }
  },
  {
    id: "C-SLO", title: "Slow-moving and non-moving stock", needs: [["stock_ledger"]], dept: "Materials / Stores", sens: "Normal",
    what: "Items with stock at the year end but no issues or dispatches for a long time: candidates for obsolescence and write-down to net realisable value.",
    run() {
      const t = TH(), st = recordsOf("stock_ledger"), end = S.eng.periodTo, by = {};
      st.forEach(r => { const o = by[r.item_code] = by[r.item_code] || { item: r.item_code, desc: r.description, cls: r.item_class, uom: r.uom, rate: r.rate || 0, q: 0, lastOut: null, lastIn: null, moves: 0 };
        o.q += (r.qty_in || 0) - (r.qty_out || 0); if (r.rate) o.rate = r.rate;
        if (!/open/i.test(r.txn_type || "")) { o.moves++; if (r.qty_out > 0 && (!o.lastOut || r.date > o.lastOut)) o.lastOut = r.date; if (r.qty_in > 0 && (!o.lastIn || r.date > o.lastIn)) o.lastIn = r.date; } });
      const items = Object.values(by).filter(o => o.q > 0);
      const non = items.filter(o => !o.moves), slow = items.filter(o => o.moves && (!o.lastOut || daysBetween(o.lastOut, end) > t.slowDays));
      const fmt = o => ({ item: o.item, description: o.desc, class: o.cls, closing_qty: o.q, uom: o.uom, value: o.q * o.rate, last_issue: o.lastOut || "none in the year", days_since_issue: o.lastOut ? daysBetween(o.lastOut, end) : null });
      const findings = [];
      if (non.length) findings.push({ key: "slo:non", sev: "Medium", dept: "Materials / Stores", title: `${non.length} non-moving item(s) worth ${rs(non.reduce((a, o) => a + o.q * o.rate, 0))}`, detail: `No receipt, issue or dispatch during the whole year: ${non.map(o => `${o.item} ${o.desc} (${rs(o.q * o.rate)})`).join("; ")}. Assess obsolescence and net realisable value.`, amount: non.reduce((a, o) => a + o.q * o.rate, 0), rows: non.map(fmt) });
      if (slow.length) findings.push({ key: "slo:slow", sev: "Low", dept: "Materials / Stores", title: `${slow.length} slow-moving item(s): no issue for over ${t.slowDays} days`, detail: slow.map(o => `${o.item} ${o.desc} (${rs(o.q * o.rate)})`).join("; ") + ".", amount: slow.reduce((a, o) => a + o.q * o.rate, 0), rows: slow.map(fmt) });
      const tot = items.reduce((a, o) => a + o.q * o.rate, 0);
      return { findings, info: [`${items.length} items in stock at the year end, value ${rs(tot)}. Non-moving: ${non.length}; slow-moving (no issue in ${t.slowDays} days): ${slow.length}.`], tables: [{ title: "Items by days since last issue", rows: items.map(fmt).sort((a, b) => (b.days_since_issue ?? 9999) - (a.days_since_issue ?? 9999)).slice(0, 15) }] };
    }
  },
  {
    id: "C-PV", title: "Physical verification: book vs counted, by class", needs: [["stock_ledger"], ["physical_verification"]], dept: "Materials / Stores", sens: "Normal",
    what: "Compares the counted quantity with the stock ledger, item by item, and totals the difference by class. CARO 2020 asks whether discrepancies of 10% or more in aggregate for each class were noticed and dealt with.",
    run() {
      const t = TH(), st = recordsOf("stock_ledger"), pv = recordsOf("physical_verification"), book = {};
      st.forEach(r => { const o = book[r.item_code] = book[r.item_code] || { q: 0, rate: r.rate || 0, cls: r.item_class || "All", desc: r.description, uom: r.uom }; o.q += (r.qty_in || 0) - (r.qty_out || 0); if (r.rate) o.rate = r.rate; });
      const cnt = {}; pv.forEach(r => cnt[r.item_code] = (cnt[r.item_code] || 0) + (r.counted_qty || 0));
      const items = Object.keys(Object.assign({}, book, cnt)).map(k => { const b = book[k] || { q: 0, rate: 0, cls: "Not in stock ledger" }; const c = cnt[k]; return { item: k, description: b.desc || "", class: b.cls, book_qty: b.q, counted_qty: c ?? null, difference_qty: c === undefined ? null : c - b.q, rate: b.rate, difference_value: c === undefined ? null : (c - b.q) * b.rate, book_value: b.q * b.rate }; });
      const cls = {};
      items.forEach(i => { const c = cls[i.class] = cls[i.class] || { class: i.class, book_value: 0, counted_value: 0, shortage: 0, excess: 0, not_counted: 0 }; c.book_value += i.book_value; if (i.counted_qty === null) { c.not_counted++; c.counted_value += i.book_value; return; } c.counted_value += i.counted_qty * i.rate; if (i.difference_value < 0) c.shortage -= i.difference_value; else c.excess += i.difference_value; });
      const rows = Object.values(cls).map(c => Object.assign(c, { net_difference: c.counted_value - c.book_value, difference_pct: c.book_value ? +((c.counted_value - c.book_value) / c.book_value * 100).toFixed(1) : 0 }));
      const findings = [];
      rows.filter(c => Math.abs(c.difference_pct) >= t.pvClassPct).forEach(c => findings.push({ key: "pv:" + c.class, sev: "High", title: `${c.class}: physical count ${c.difference_pct < 0 ? "short" : "in excess"} by ${Math.abs(c.difference_pct)}% of book value (${rs(Math.abs(c.net_difference))})`,
        detail: `Book ${rs(c.book_value)}; counted ${rs(c.counted_value)}; shortages ${rs(c.shortage)}, excesses ${rs(c.excess)}. The ${t.pvClassPct}% threshold of CARO 2020 clause 3(ii)(a) is crossed: report whether the discrepancies were properly dealt with in the books.${c.class === "Components" ? " See also the write-off three days before the count (Report A)." : ""}`, amount: Math.abs(c.net_difference), rows: items.filter(i => i.class === c.class && i.difference_qty).sort((a, b) => a.difference_value - b.difference_value) }));
      const miss = items.filter(i => i.counted_qty === null && i.book_qty > 0);
      return { findings, info: [`${pv.length} items counted against ${Object.keys(book).length} in the stock ledger.${miss.length ? ` ${miss.length} item(s) with book stock were not counted.` : " Every item with stock was counted."}`], tables: [{ title: "By class", rows }, { title: "Largest item differences", rows: items.filter(i => i.difference_qty).sort((a, b) => a.difference_value - b.difference_value).slice(0, 12) }] };
    }
  },
  {
    id: "C-SMP", title: "Sample selection for detailed testing", needs: [["purchase_register", "sales_register", "gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Draws a reproducible sample for vouching: monetary-unit sampling (larger amounts more likely to be picked, items above the interval always picked) or simple random. The seed is recorded, so anyone can re-draw the same sample.",
    run() {
      const c = S.sampleCfg;
      let pop = [], label = "";
      if (c.population === "sales_register") { pop = recordsOf("sales_register").filter(r => !r.is_credit_note && r.date <= S.eng.periodTo).map(r => ({ ref: r.invoice_no, date: r.date, party: vlabel(r.customer_code, r.customer_name), amount: r.total || 0, src: r._src })); label = "Sales invoices"; }
      else if (c.population === "gl_manual") { const d = {}; recordsOf("gl_dump").filter(r => TH().manualJournalTypes.some(x => dkey(r.doc_type) === dkey(x))).forEach(r => { d[r.doc_no] = d[r.doc_no] || { ref: r.doc_no, date: r.date, party: r.user || "", amount: 0, src: r.text }; d[r.doc_no].amount = Math.max(d[r.doc_no].amount, Math.abs(r.amount || 0)); }); pop = Object.values(d); label = "Manual journals"; }
      else { pop = recordsOf("purchase_register").map(r => ({ ref: r.invoice_no, date: r.date, party: vlabel(r.vendor_code, r.vendor_name), amount: r.total || 0, src: r._src })); label = "Purchase invoices"; }
      pop = pop.filter(p => p.amount > 0);
      if (!pop.length) return { findings: [], info: [`No ${label.toLowerCase()} available.`], notPerformed: `No ${label.toLowerCase()} available` };
      const rnd = mulberry32(Number(c.seed) || 1), n = Math.min(Number(c.size) || 25, pop.length), tot = pop.reduce((a, p) => a + p.amount, 0);
      let sel = [];
      if (c.method === "MUS") {
        const interval = tot / n, start = rnd() * interval;
        let cum = 0, next = start;
        pop.forEach(p => { const from = cum; cum += p.amount; let hit = false; while (next < cum) { if (next >= from) hit = true; next += interval; } if (hit || p.amount >= interval) sel.push(Object.assign({ reason: p.amount >= interval ? "Key item (above interval)" : "MUS selection" }, p)); });
        S.sampleInfo = `Monetary-unit sampling: population ${pop.length.toLocaleString("en-IN")} ${label.toLowerCase()} worth ${rs(tot)}; interval ${rs(interval)}; random start ${rs(start)}; seed ${c.seed}.`;
      } else {
        const idx = pop.map((p, i) => i); for (let i = idx.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
        sel = idx.slice(0, n).sort((a, b) => a - b).map(i => Object.assign({ reason: "Random selection" }, pop[i]));
        S.sampleInfo = `Simple random sampling: population ${pop.length.toLocaleString("en-IN")} ${label.toLowerCase()} worth ${rs(tot)}; seed ${c.seed}.`;
      }
      const cov = sel.reduce((a, s) => a + s.amount, 0);
      S.sample = { label, rows: sel.map((s, i) => ({ no: i + 1, reference: s.ref, date: s.date, party: s.party, amount: s.amount, reason: s.reason, source: s.src })) };
      return { findings: [], info: [S.sampleInfo, `${sel.length} items selected covering ${rs(cov)} (${(cov / tot * 100).toFixed(1)}% of the value).`], tables: [{ title: `Sample: ${label.toLowerCase()}`, rows: S.sample.rows, full: true }], sampler: true };
    }
  },
];
