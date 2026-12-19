/* GST RULES - the only file that decides tax. No AI is used here.
   Basis: CBIC Circular 72/46/2018-GST; section 34(2) CGST Act.
   Dates are text in the form YYYY-MM-DD, so they compare correctly as text. */
(function (root) {
  "use strict";
  const DEFAULTS = { compRate: 1, cutDay: 30, cutMonth: 11, nearDays: 45, ewayLimit: 50000, gstToday: 5 };
  const CATS = {
    1: { name: "Category 1 - Unregistered dealer", doc: "Commercial Document" },
    2: { name: "Category 2 - Doctor dispensing to own patients", doc: "Commercial Document" },
    3: { name: "Category 3 - Composition dealer", doc: "Bill of Supply" },
    4: { name: "Category 4 - Regular dealer", doc: "Tax Invoice" }
  };
  const STATES = { "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh" };

  const r2 = n => Math.round((n + Number.EPSILON) * 100) / 100;
  const iso = (y, m, d) => y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0");
  const validYMD = (y, m, d) => { const t = new Date(Date.UTC(y, m - 1, d)); return y > 1990 && y < 2100 && t.getUTCMonth() === m - 1 && t.getUTCDate() === d; };
  const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);

  /* Reads 31-03-2026, 31/3/26, 2026-03-31, 31-Mar-2026, Excel date numbers,
     and month-only expiry dates such as 03/2026 or Mar-2026 (last day of the month). */
  function parseDate(v) {
    if (v === null || v === undefined || v === "") return "";
    if (typeof v === "number" || /^\d{5}(\.\d+)?$/.test(String(v).trim())) {
      const t = new Date(Math.round((Math.floor(Number(v)) - 25569) * 864e5));
      const y = t.getUTCFullYear(); return y > 1990 && y < 2100 ? iso(y, t.getUTCMonth() + 1, t.getUTCDate()) : "";
    }
    const M = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
    const p = String(v).trim().toLowerCase().replace(/[T ]\d{2}:\d{2}.*$/i, "").split(/[-\/. ]+/).map(x => M[x.slice(0, 3)] && /[a-z]/.test(x) ? M[x.slice(0, 3)] : Number(x));
    if (p.some(isNaN)) return "";
    const yr = y => y < 100 ? 2000 + y : y;
    let y, m, d;
    if (p.length === 3) { if (p[0] > 31) [y, m, d] = p; else { [d, m, y] = p; y = yr(y); } }
    else if (p.length === 2) { m = p[0]; y = yr(p[1]); if (m < 1 || m > 12) return ""; d = new Date(Date.UTC(y, m, 0)).getUTCDate(); }
    else return "";
    return validYMD(y, m, d) ? iso(y, m, d) : "";
  }

  function gstinOk(g) {
    g = String(g || "").toUpperCase();
    if (!/^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$/.test(g) || !STATES[g.slice(0, 2)]) return false;
    const C = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"; let s = 0;
    for (let i = 0; i < 14; i++) { const x = C.indexOf(g[i]) * (i % 2 ? 2 : 1); s += Math.floor(x / 36) + x % 36; }
    return C[(36 - s % 36) % 36] === g[14];
  }

  const category = p => p.gst === "regular" ? 4 : p.gst === "composition" ? 3 : p.doctor ? 2 : 1;

  function fyOf(d) { const y = +d.slice(0, 4), s = +d.slice(5, 7) >= 4 ? y : y - 1; return s + "-" + String(s + 1).slice(2); }
  function cutOff(invDate, annualReturn, st) {
    st = Object.assign({}, DEFAULTS, st);
    const base = iso(+fyOf(invDate).slice(0, 4) + 1, st.cutMonth, st.cutDay);
    return annualReturn && annualReturn < base ? annualReturn : base;
  }
  function tax(value, rate, inter) {
    if (inter) { const i = r2(value * rate / 100); return { igst: i, cgst: 0, sgst: 0, total: i }; }
    const h = r2(value * rate / 200); return { igst: 0, cgst: h, sgst: h, total: r2(h * 2) };
  }

  /* Checks one row. Errors stop the row; warnings do not. */
  function check(r, returnDate, all) {
    const e = [], w = [], num = v => typeof v === "number" && isFinite(v);
    if (!r.medicine) e.push("Medicine name is missing");
    if (!r.batch) e.push("Batch number is missing");
    if (!r.supplier) e.push("Supplier is missing");
    if (!num(r.qty) || r.qty <= 0) e.push("Quantity must be more than zero");
    if (!num(r.rate) || r.rate <= 0) e.push("Rate must be more than zero");
    if (!r.invNo) e.push("Purchase invoice number is missing");
    if (!r.invDate) e.push("Purchase invoice date is missing or not valid");
    else if (r.invDate > returnDate) e.push("Purchase invoice date is after the return date");
    if (!r.expiry) e.push("Expiry date is missing or not valid");
    else if (r.expiry > returnDate) w.push("Not yet expired on the return date");
    [["gstPurchase", "GST at purchase"], ["gstNow", "GST today"]].forEach(([k, n]) => {
      if (!num(r[k]) || r[k] < 0 || r[k] > 28) e.push(n + " must be between 0 and 28");
      else if (![0, 5, 12, 18].includes(r[k])) w.push(n + " of " + r[k] + "% is unusual for medicines");
    });
    if (r.supplierGstin && !gstinOk(r.supplierGstin)) w.push("Supplier GSTIN is not valid");
    const key = x => [x.supplier, x.invNo, x.medicine, x.batch].join("|").toLowerCase();
    if (r.invNo && all && all.filter(x => key(x) === key(r)).length > 1) w.push("Possible repeat: same invoice, medicine and batch");
    return { errors: e, warnings: w };
  }

  /* Works out both routes for one checked row.
     ctx = { profile, supplier:{state, annual:{fy:date}}, returnDate, settings } */
  function work(r, ctx) {
    const st = Object.assign({}, DEFAULTS, ctx.settings), p = ctx.profile, cat = category(p), sup = ctx.supplier || {};
    const V = r2(r.qty * r.rate), inter = !!(sup.state && p.state && sup.state !== p.state);
    const T = tax(V, r.gstPurchase, inter).total, now = tax(V, r.gstNow, inter), itc = cat === 4 && r.itc !== "No";
    const fy = fyOf(r.invDate), cut = cutOff(r.invDate, (sup.annual || {})[fy], st);
    const left = days(ctx.returnDate, cut), inTime = left >= 0, flags = [];
    const CN = { allowed: true, doc: "Delivery Challan", receive: inTime ? r2(V + T) : V, pay: 0, reverse: 0 };
    const FS = { allowed: true, doc: CATS[cat].doc, receive: V, pay: 0, reverse: 0, tax: { igst: 0, cgst: 0, sgst: 0, total: 0 } };
    if (cat === 4) {
      if (itc && inTime) CN.reverse = T;
      FS.tax = now; FS.receive = r2(V + now.total); FS.pay = now.total;
      if (itc && r.gstNow === 0 && T > 0) { FS.reverse = T; flags.push("Nil rate today: credit reversal under a fresh supply needs CA review"); }
      if (itc && !inTime) CN.review = true;
      if (CN.review && r.route === "CN") flags.push("Time limit over: under a credit note the tax cannot be adjusted and the credit position needs CA review");
    }
    if (cat === 3) {
      FS.pay = r2(V * st.compRate / 100);
      if (inter) { FS.allowed = false; flags.push("Composition dealer cannot make an inter-State supply, so a bill of supply is blocked"); }
    }
    if (cat <= 2 && inter) flags.push("Supplier is in another State: check compulsory GST registration before a fresh supply");
    if (p.doctor && cat > 2) flags.push("Doctor registered under GST: CA review needed");
    if (r.gstPurchase !== r.gstNow) flags.push("Rate changed: " + (inTime ? "credit note uses " + r.gstPurchase + "%, " : "bought at " + r.gstPurchase + "%, ") + "fresh supply uses " + r.gstNow + "%");
    if (inTime && left <= st.nearDays) flags.push("Urgent: " + left + " day(s) left for the credit note");
    [CN, FS].forEach(x => x.net = r2(x.receive - x.pay - x.reverse));
    let suggested, reason;
    if (inTime) {
      suggested = "CN";
      reason = cat === 4 ? (itc ? "In time: supplier adjusts the tax and you reverse the credit taken" : "In time: no credit was taken, so the tax also comes back to you")
        : "In time: supplier can adjust the tax, so you recover the tax paid at purchase";
    } else if (cat === 4) { suggested = "FS"; reason = "Time limit over: a registered person returns by tax invoice at today's rate"; }
    else if (cat === 3) { suggested = "CN"; reason = "Time limit over: a credit note for the value avoids composition tax on a bill of supply"; }
    else { suggested = "CN"; reason = "Time limit over: value only; no GST under either route"; }
    const route = (r.route === "CN" || r.route === "FS") && { CN, FS }[r.route].allowed ? r.route : suggested;
    return { cat, V, T, N: now.total, inter, itc, fy, cut, left, inTime, flags, CN, FS, suggested, reason, route, chosen: { CN, FS }[route] };
  }

  root.Rules = { DEFAULTS, CATS, STATES, r2, days, parseDate, gstinOk, category, fyOf, cutOff, tax, check, work };
})(typeof window === "undefined" ? globalThis : window);
