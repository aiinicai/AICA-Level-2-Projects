/* AuditPrism AI - Round 2b: more irregularity tests (Report A) and compliance suites (Report B):
   gap and sequence, near-duplicate vendors, price variance, narration keywords, duplicate payments,
   GST compliance, ITC vs GSTR-2B, MSME 45-day payments, and the expert report (gratuity actuarial valuation). */
"use strict";

const GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
function gstinCheck(g) {
  g = String(g || "").toUpperCase().replace(/\s/g, "");
  if (!/^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(g)) return "format";
  let t = 0; for (let i = 0; i < 14; i++) { const v = GST_CHARS.indexOf(g[i]) * (i % 2 ? 2 : 1); t += Math.floor(v / 36) + v % 36; }
  return GST_CHARS[(36 - t % 36) % 36] === g[14] ? "" : "check digit";
}
const STATE_CODES = { "27": "Maharashtra", "24": "Gujarat", "29": "Karnataka", "33": "Tamil Nadu", "07": "Delhi", "06": "Haryana", "09": "Uttar Pradesh", "19": "West Bengal", "36": "Telangana", "32": "Kerala", "23": "Madhya Pradesh", "08": "Rajasthan", "30": "Goa" };
function lev(a, b) { const m = a.length, n = b.length; if (!m || !n) return Math.max(m, n); let p = Array.from({ length: n + 1 }, (_, j) => j); for (let i = 1; i <= m; i++) { const c = [i]; for (let j = 1; j <= n; j++) c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); p = c; } return p[n]; }
const simil = (a, b) => 1 - lev(a, b) / Math.max(a.length, b.length, 1);
const nameKey = s => String(s || "").toLowerCase().replace(/\b(m\/s|pvt|private|ltd|limited|llp|co|company|the|and|&)\b/g, "").replace(/[^a-z0-9]/g, "");

const TESTS_A2 = [
  {
    id: "A-GAP", title: "Gaps in document number series", needs: [["sales_register", "bank_book"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Looks for numbers missing from series that should be continuous: sales invoices and cheque leaves. A missing number can mean an unrecorded or deleted document.",
    run() {
      const findings = [], info = [];
      const series = (vals, label, dept, key) => {
        const by = {}; vals.forEach(v => { const m = String(v).match(/^(.*?)(\d+)$/); if (m) (by[m[1]] = by[m[1]] || new Set()).add(+m[2]); });
        for (const [pre, set] of Object.entries(by)) {
          const ns = [...set].sort((a, b) => a - b); if (ns.length < 20) continue;
          const miss = []; for (let i = 1; i < ns.length; i++) for (let k = ns[i - 1] + 1; k < ns[i] && miss.length < 50; k++) miss.push(k);
          info.push(`${label} ${pre}${ns[0]} to ${pre}${ns[ns.length - 1]}: ${ns.length} numbers, ${miss.length} missing.`);
          if (miss.length) findings.push({ key: `gap:${key}:${pre}`, sev: "Medium", dept, title: `${label}: ${miss.length} number(s) missing from the series ${pre}…`, detail: `Missing: ${miss.slice(0, 12).map(n => pre + n).join(", ")}${miss.length > 12 ? " …" : ""}. Obtain the cancelled originals or an explanation; unaccounted numbers may hide unrecorded documents.`, amount: 0, rows: miss.slice(0, 50).map(n => ({ missing_number: pre + n })) });
        }
      };
      series(recordsOf("sales_register").filter(r => !r.is_credit_note && !/credit/i.test(r.voucher_type || "")).map(r => r.invoice_no).filter(Boolean), "Sales invoices", "Sales & Marketing", "sales");
      series(recordsOf("bank_book").map(r => r.cheque_no).filter(x => x && /\d{5,}/.test(x)), "Cheque numbers", "Treasury", "chq");
      return { findings, info };
    }
  },
  {
    id: "A-NDV", title: "Near-duplicate vendors", needs: [["vendor_master"]], dept: "Purchase", sens: "Normal",
    what: "Vendors whose names are almost the same or who share an address, which can mean the same supplier set up twice (risk of duplicate payments) or an unauthorised vendor.",
    run() {
      const vm = recordsOf("vendor_master"), t = TH(), findings = [];
      for (let i = 0; i < vm.length; i++) for (let j = i + 1; j < vm.length; j++) {
        const a = vm[i], b = vm[j], s = simil(nameKey(a.vendor_name), nameKey(b.vendor_name)), sameAddr = a.address && b.address && addrKey(a.address) === addrKey(b.address);
        if (s >= t.nearDupSimilarity || (sameAddr && s >= 0.6)) findings.push({ key: `ndv:${a.vendor_code}:${b.vendor_code}`, sev: sameAddr ? "Medium" : "Low", title: `Possible duplicate vendors: ${a.vendor_code} ${a.vendor_name} and ${b.vendor_code} ${b.vendor_name}`,
          detail: `Name similarity ${(s * 100).toFixed(0)}%${sameAddr ? "; same address" : ""}. ${b.created_on ? `${b.vendor_code} created ${fmtD(b.created_on)} by ${b.created_by || "-"}. ` : ""}PAN ${a.pan || "-"} / ${b.pan || "-"}. Confirm whether both are genuine and block the duplicate.`, amount: 0, rows: [a, b] });
      }
      return { findings, info: [`${vm.length} vendors compared pair-wise (${(vm.length * (vm.length - 1) / 2).toLocaleString("en-IN")} pairs).`] };
    }
  },
  {
    id: "A-PRC", title: "Price variance by item", needs: [["purchase_register"]], dept: "Purchase", sens: "Normal",
    what: "Compares each purchase rate with the usual (median) rate for the same item across the year. Large excesses can mean overpricing, wrong billing or favoured suppliers.",
    run() {
      const t = TH(), by = {};
      // item, quantity and rate from their own columns, or read from the description ("MS Plate 10mm 378 Kg") when the register has none
      const pr = recordsOf("purchase_register").map(r => { if (r.item && r.rate > 0 && r.qty > 0) return r; const m = String(r.description || "").match(/^(.+?)\s+(\d+(?:\.\d+)?)\s+([A-Za-z]{2,5})$/); return m && r.taxable ? { ...r, item: r.item || m[1], qty: +m[2], rate: Math.round(r.taxable / +m[2] * 100) / 100 } : null; }).filter(r => r && r.rate > 0 && r.qty > 0);
      pr.forEach(r => (by[r.item] = by[r.item] || []).push(r));
      const findings = [];
      for (const [item, rs_] of Object.entries(by)) {
        if (rs_.length < 4) continue; const med = median(rs_.map(r => r.rate));
        rs_.filter(r => r.rate >= med * (1 + t.priceVariancePct / 100) && (r.rate - med) * r.qty >= t.priceVarianceMinRs).forEach(r => findings.push({ key: `prc:${r.invoice_no}:${item}`, sev: (r.rate - med) * r.qty > 100000 ? "Medium" : "Low",
          title: `${vlabel(r.vendor_code, r.vendor_name)}: ${item} bought at ${rs(r.rate)}, ${((r.rate / med - 1) * 100).toFixed(0)}% above the usual rate`,
          detail: `Invoice ${r.invoice_no} dated ${fmtD(r.date)}: ${r.qty} at ${rs(r.rate)} against a median of ${rs(med)} over ${rs_.length} purchases. Excess about ${rs0((r.rate - med) * r.qty)}. Check the purchase order rate and approval.`, amount: (r.rate - med) * r.qty, rows: [r] }));
      }
      return { findings, info: [`${Object.keys(by).length} items with rates compared; flag at ${t.priceVariancePct}% above the median and at least ${rs0(t.priceVarianceMinRs)} excess.`] };
    }
  },
  {
    id: "A-KEY", title: "Journals with risky narrations", needs: [["gl_dump"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Searches ledger narrations (only the entity's accounting records) for words that often accompany irregular entries, such as 'personal', 'to be identified' or 'adjust later'. The word list is in Settings.",
    run() {
      const words = TH().narrationWords.map(w => w.toLowerCase()), docs = {};
      recordsOf("gl_dump").forEach(r => { const tx = String(r.text || "").toLowerCase(), w = words.find(x => tx.includes(x)); if (w) { const d = docs[r.doc_no] = docs[r.doc_no] || { doc: r.doc_no, date: r.date, user: r.user, text: r.text, word: w, amount: 0 }; d.amount = Math.max(d.amount, Math.abs(r.amount || 0)); } });
      const byUser = {}; Object.values(docs).forEach(d => (byUser[d.user + "|" + d.word] = byUser[d.user + "|" + d.word] || []).push(d));
      const findings = Object.entries(byUser).map(([k, ds]) => { const [u, w] = k.split("|"); const tot = ds.reduce((a, d) => a + d.amount, 0);
        return { key: `key:${u}:${w}`, sev: tot > 500000 ? "Medium" : "Low", title: `User ${u}: ${ds.length} journal(s) with the narration word "${w}"`, detail: ds.slice(0, 6).map(d => `${d.doc} ${fmtD(d.date)} ${rs0(d.amount)} "${d.text}"`).join("; ") + ". Obtain support and approval for each entry.", amount: tot, rows: ds }; });
      return { findings, info: [`${Object.keys(docs).length} document(s) matched ${words.length} watch words.`] };
    }
  },
  {
    id: "A-DPY", title: "Duplicate payments", needs: [["bank_book"]], dept: "Treasury", sens: "Normal",
    what: "Payments to the same party for the same amount within a few days, which may be a payment made twice.",
    run() {
      const t = TH(), p = recordsOf("bank_book").filter(r => r.payments > 0 && r.particulars), by = {}, findings = [];
      p.forEach(r => (by[dkey(r.particulars) + "|" + r.payments.toFixed(2)] = by[dkey(r.particulars) + "|" + r.payments.toFixed(2)] || []).push(r));
      Object.values(by).forEach(g => { g.sort((a, b) => a.date < b.date ? -1 : 1); for (let i = 1; i < g.length; i++) if (daysBetween(g[i - 1].date, g[i].date) <= t.dupPaymentDays)
        findings.push({ key: `dpy:${g[i].voucher_no || g[i].date}`, sev: g[i].payments > 100000 ? "High" : "Medium", title: `${g[i].particulars}: ${rs(g[i].payments)} paid twice within ${daysBetween(g[i - 1].date, g[i].date)} day(s)`, detail: `Vouchers ${g[i - 1].voucher_no || "-"} (${fmtD(g[i - 1].date)}) and ${g[i].voucher_no || "-"} (${fmtD(g[i].date)}). Confirm with the vendor statement and recover any excess.`, amount: g[i].payments, rows: [g[i - 1], g[i]] }); });
      return { findings, info: [`${p.length} payments checked; same party and amount within ${t.dupPaymentDays} days.`] };
    }
  },
];

const TESTS_B2 = [
  {
    id: "B-GST", title: "GST compliance: GSTINs and tax type", needs: [["vendor_master", "gst_register"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Checks each supplier GSTIN (format, check digit, state code, embedded PAN) and whether invoices carry the right tax: IGST for inter-state supplies and CGST + SGST within the state. A compliance red flag for management; the tool does not compute tax liability.",
    run() {
      const vm = recordsOf("vendor_master"), gr = recordsOf("gst_register"), home = TH().companyStateCode, findings = [];
      vm.filter(v => v.gstin).forEach(v => {
        const e = gstinCheck(v.gstin), sc = String(v.gstin).slice(0, 2), panIn = String(v.gstin).slice(2, 12).toUpperCase();
        if (e) findings.push({ key: `gstin:${v.vendor_code}`, sev: "Medium", title: `${vlabel(v.vendor_code, v.vendor_name)}: GSTIN ${v.gstin} fails the ${e} check`, detail: "An invalid GSTIN means input tax credit on this supplier's invoices may be denied. Obtain the registration certificate and correct the master.", amount: 0, rows: [v] });
        else if (v.pan && panIn !== String(v.pan).toUpperCase()) findings.push({ key: `gstpan:${v.vendor_code}`, sev: "Medium", title: `${vlabel(v.vendor_code, v.vendor_name)}: the PAN inside the GSTIN (${panIn}) differs from the vendor's PAN (${v.pan})`, detail: "The GSTIN may belong to another entity. Verify on the GST portal before further payments or credit.", amount: 0, rows: [v] });
        else if (v.state && STATE_CODES[sc] && dkey(STATE_CODES[sc]) !== dkey(v.state)) findings.push({ key: `gstst:${v.vendor_code}`, sev: "Low", title: `${vlabel(v.vendor_code, v.vendor_name)}: GSTIN state ${STATE_CODES[sc]} differs from the master state ${v.state}`, detail: "Check the place of supply and the tax charged.", amount: 0, rows: [v] });
      });
      const bad = gr.filter(r => { const sc = String(r.gstin || "").slice(0, 2); if (!sc) return false; const inter = sc !== home, hasI = (r.igst || 0) > 0, hasCS = (r.cgst || 0) + (r.sgst || 0) > 0; return inter ? hasCS && !hasI : hasI && !hasCS; });
      bad.forEach(r => { const inter = String(r.gstin).slice(0, 2) !== home; findings.push({ key: `gsttype:${r.gstin}:${r.invoice_no}`, sev: "Medium", title: `${r.vendor_name || r.gstin}: invoice ${r.invoice_no} charged ${inter ? "CGST + SGST on an inter-state" : "IGST on an intra-state"} purchase`, detail: `Supplier state ${STATE_CODES[String(r.gstin).slice(0, 2)] || String(r.gstin).slice(0, 2)}, company state ${STATE_CODES[home] || home}. Tax of ${rs((r.cgst || 0) + (r.sgst || 0) + (r.igst || 0))} is of the wrong type; credit is at risk until the supplier issues a corrected invoice.`, amount: (r.cgst || 0) + (r.sgst || 0) + (r.igst || 0), rows: [r] }); });
      const arith = gr.filter(r => r.taxable && r.rate && Math.abs((r.cgst || 0) + (r.sgst || 0) + (r.igst || 0) - r.taxable * r.rate / 100) > Math.max(5, r.taxable * r.rate / 10000));
      if (arith.length) findings.push({ key: "gstarith", sev: "Low", title: `${arith.length} invoice(s) where tax does not equal taxable value × rate`, detail: arith.slice(0, 5).map(r => `${r.invoice_no} (${r.vendor_name || r.gstin})`).join("; "), amount: 0, rows: arith.slice(0, 30) });
      return { findings, info: [`${vm.filter(v => v.gstin).length} supplier GSTINs validated${gr.length ? `; ${gr.length} invoices in the GST register checked for tax type and arithmetic` : "; GST register not provided, so tax type was not checked"}.`] };
    }
  },
  {
    id: "B-2B", title: "Input tax credit vs GSTR-2B", needs: [["gst_register"], ["gstr2b"]], dept: "Accounts & Finance", sens: "Normal",
    what: "Matches the GST purchase register with GSTR-2B. Credit taken on invoices that are missing from GSTR-2B, or reported at a lower value, is at risk of reversal.",
    run() {
      const gr = recordsOf("gst_register"), b2 = recordsOf("gstr2b"), tol = TH().gst2bTolerance, k = r => dkey(r.gstin) + "|" + dkey(r.invoice_no), idx = {};
      b2.forEach(r => idx[k(r)] = r);
      const tax = r => (r.cgst || 0) + (r.sgst || 0) + (r.igst || 0), missing = [], diff = [];
      gr.forEach(r => { const m = idx[k(r)]; if (!m) missing.push(r); else if (Math.abs(tax(r) - tax(m)) > tol) diff.push({ ...r, tax_books: tax(r), tax_2b: tax(m) }); });
      const findings = [], byV = {}; missing.forEach(r => (byV[r.gstin] = byV[r.gstin] || []).push(r));
      Object.entries(byV).forEach(([g, rs_]) => findings.push({ key: `2bmiss:${g}`, sev: rs_.reduce((a, r) => a + tax(r), 0) > 100000 ? "High" : "Medium", title: `${rs_[0].vendor_name || g}: ${rs_.length} invoice(s) not in GSTR-2B, credit ${rs0(rs_.reduce((a, r) => a + tax(r), 0))}`, detail: `Invoices ${rs_.slice(0, 8).map(r => r.invoice_no).join(", ")}${rs_.length > 8 ? " …" : ""} (${fmtD(rs_[0].date)} to ${fmtD(rs_[rs_.length - 1].date)}). The supplier may not have filed; follow up and consider holding payment of the tax portion.`, amount: rs_.reduce((a, r) => a + tax(r), 0), rows: rs_ }));
      diff.forEach(r => findings.push({ key: `2bdiff:${r.gstin}:${r.invoice_no}`, sev: "Low", title: `${r.vendor_name || r.gstin}: invoice ${r.invoice_no} tax ${rs(r.tax_books)} in books vs ${rs(r.tax_2b)} in GSTR-2B`, detail: "Ask the supplier to amend the return or restrict the credit to the GSTR-2B amount.", amount: Math.abs(r.tax_books - r.tax_2b), rows: [r] }));
      return { findings, info: [`${gr.length} register invoices matched against ${b2.length} GSTR-2B lines: ${gr.length - missing.length} found, ${missing.length} missing, ${diff.length} with value differences.`] };
    }
  },
  {
    id: "B-MSM", title: "MSME payments within the MSMED Act time limit (s.15)", needs: [["vendor_master"], ["creditors_ledger"]], dept: "Accounts & Finance", sens: "Normal",
    what: "For suppliers that are micro or small enterprises, works out how long each invoice took to be paid (first-in-first-out) and lists invoices paid after the time limit of MSMED Act s.15, or unpaid beyond it at the year end: the agreed period in writing, not more than 45 days, or 15 days where there is no agreement. The payment terms in the vendor master are taken as the agreed period. Medium enterprises are excluded, as s.43B(h) and MSMED ss.15-16 do not apply to them. Late payments risk disallowance under the Income-tax Act (s.43B(h) of the 1961 Act; s.37(2)(g) of the Income-tax Act, 2025 from 1 April 2026) and interest under MSMED Act s.16.",
    run() {
      const t = TH(), end = S.eng.periodTo, flagged = recordsOf("vendor_master").filter(v => /^(y|micro|small|medium)/i.test(String(v.msme || "").trim())), cl = recordsOf("creditors_ledger"), findings = [], info = [];
      const ms = flagged.filter(v => !/^medium/i.test(String(v.msme).trim()));
      flagged.filter(v => /^medium/i.test(String(v.msme).trim())).forEach(v => info.push(`${v.vendor_code} ${v.vendor_name}: medium enterprise, not tested (s.43B(h) and MSMED ss.15-16 apply only to micro and small enterprises).`));
      if (!ms.length) return { findings, info: info.length ? info : ["No vendor is flagged as MSME in the vendor master."], notPerformed: info.length ? "No micro or small enterprise in the vendor master" : "No MSME flag in the vendor master" };
      const rate = 3 * t.msmeBankRatePct / 100;
      ms.forEach(v => {
        const terms = +v.terms > 0 ? +v.terms : 0, lim = terms ? Math.min(terms, t.msmeDays) : 15, cat = /^micro/i.test(String(v.msme).trim()) ? "micro enterprise" : /^small/i.test(String(v.msme).trim()) ? "small enterprise" : "";
        const rows = cl.filter(r => (r.party_code || "") === v.vendor_code).sort((a, b) => a.date < b.date ? -1 : 1);
        const inv = rows.filter(r => (r.credit || 0) > 0 && !/open/i.test(r.voucher_type || "")).map(r => ({ date: r.date, ref: r.reference || r.voucher_no, left: r.credit, amount: r.credit, paid: null }));
        const late = [], open = [];
        rows.filter(r => (r.debit || 0) > 0).forEach(p => { let a = p.debit; for (const i of inv) { if (a <= 0.5) break; if (i.left <= 0.5 || i.date > p.date) continue; const take = Math.min(a, i.left); i.left -= take; a -= take; if (i.left <= 0.5) i.paid = p.date; } });
        inv.forEach(i => { if (i.paid) { const d = daysBetween(i.date, i.paid); if (d > lim) late.push({ ...i, days: d }); } else if (i.left > 0.5 && daysBetween(i.date, end) > lim) open.push({ ...i, days: daysBetween(i.date, end) }); });
        const interest = [...late, ...open].reduce((a, i) => a + (i.paid ? i.amount : i.left) * (Math.pow(1 + rate / 12, (i.days - lim) / 30.4) - 1), 0);
        if (late.length || open.length) findings.push({ key: `msme:${v.vendor_code}`, sev: open.length ? "High" : "Medium", title: `MSME vendor ${vlabel(v.vendor_code, v.vendor_name)}: ${late.length} invoice(s) paid after ${lim} days${open.length ? `, ${open.length} unpaid beyond ${lim} days at year end` : ""}`,
          detail: `Payment terms in the master: ${terms || "not recorded"}${terms ? " days" : ""}; time limit used: ${lim} days (MSMED Act s.15: the agreed period in writing, not more than ${t.msmeDays} days, or 15 days without an agreement; confirm the written agreement). ${cat ? `Recorded as a ${cat}. ` : "Category (micro, small or medium) not recorded in the master: s.43B(h) and MSMED ss.15-16 apply only to micro and small enterprises, so confirm the Udyam category. "}Average days to pay the late invoices: ${late.length ? Math.round(late.reduce((a, i) => a + i.days, 0) / late.length) : "-"}. ${open.length ? `Unpaid beyond ${lim} days at ${fmtD(end)}: ${rs(open.reduce((a, i) => a + i.left, 0))} (disallowance risk under ${itRef("43B(h)")}). ` : ""}Indicative MSMED Act s.16 interest (3 × bank rate of ${t.msmeBankRatePct}%, compounded monthly; an approximation, not a computation of the liability): ${rs0(interest)}.${v.udyam && !/^UDYAM-[A-Z]{2}-\d{2}-\d{7}$/.test(v.udyam) ? ` Udyam number ${v.udyam} is not in the standard format.` : ""}`,
          amount: open.reduce((a, i) => a + i.left, 0) + late.reduce((a, i) => a + i.amount, 0), rows: [...open, ...late].slice(0, 40).map(i => ({ invoice: i.ref, date: i.date, amount: i.amount, paid_on: i.paid || "unpaid", days: i.days })) });
        info.push(`${v.vendor_code} ${v.vendor_name}: limit ${lim} days; ${inv.length} invoices, ${late.length} paid late, ${open.length} unpaid beyond the limit.`);
      });
      return { findings, info };
    }
  },
];
TESTS_A.push(...TESTS_A2); TESTS_B.push(...TESTS_B2);
Object.assign(TEST_META, {
  "A-GAP": { sia: ["SIA 280", "SIA 230"], cycle: "Record-to-Report", nature: IRR },
  "A-NDV": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: IRR },
  "A-PRC": { sia: ["SIA 280", "SIA 230"], cycle: "Procure-to-Pay", nature: FRI },
  "A-KEY": { sia: ["SIA 280"], cycle: "Record-to-Report", nature: FRI },
  "A-DPY": { sia: ["SIA 280", "SIA 230"], cycle: "Treasury", nature: IRR },
  "B-GST": { sia: ["SIA 160", "SIA 230"], laws: "CGST / IGST Acts, 2017 (GSTIN, place of supply)", cycle: "Compliance" },
  "B-2B": { sia: ["SIA 160", "SIA 230"], laws: "CGST Act s.16(2)(aa), GSTR-2B", cycle: "Compliance" },
  "B-MSM": { sia: ["SIA 160"], get laws() { return `${itRef("43B(h)")}; MSMED Act 2006 ss.15-16`; }, cycle: "Compliance" },
});
