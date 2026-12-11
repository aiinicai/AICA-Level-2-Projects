/* CompliDesk AI - utilities (dates, Indian number format, amount in words, DOM helper).
   All dates are ISO strings "YYYY-MM-DD" handled in UTC so results never shift with time zone. */
(function (CD) {
  "use strict";
  const U = (CD.U = {});

  U.parse = function (v) {
    if (v === null || v === undefined || v === "" || v === "-") return null;
    if (v instanceof Date) return v;
    const s = String(v).trim();
    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (m) return mk(+m[1], +m[2], +m[3], s);
    m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);
    if (m) return mk(+m[3], +m[2], +m[1], s);
    throw new Error("Unrecognised date: " + s + " (use DD-MM-YYYY)");
  };
  function mk(y, mo, d, s) {
    const dt = new Date(Date.UTC(y, mo - 1, d));
    if (dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) throw new Error("Invalid date: " + s);
    return dt;
  }
  U.iso = (d) => (d ? d.toISOString().slice(0, 10) : "");
  U.date = (y, m, d) => new Date(Date.UTC(y, m - 1, d));
  U.fmt = function (d) {
    if (!d) return "";
    if (!(d instanceof Date)) d = U.parse(d);
    if (!d) return "";
    return String(d.getUTCDate()).padStart(2, "0") + "-" + String(d.getUTCMonth() + 1).padStart(2, "0") + "-" + d.getUTCFullYear();
  };
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  U.longDate = function (d, withDay = true) {
    if (!d) return "[date]";
    if (!(d instanceof Date)) d = U.parse(d);
    const s = d.getUTCDate() + " " + MONTHS[d.getUTCMonth()] + " " + d.getUTCFullYear();
    return withDay ? DAYS[d.getUTCDay()] + ", " + s : s;
  };
  U.addDays = (d, n) => new Date(d.getTime() + n * 86400000);
  U.diff = (a, b) => Math.round((a.getTime() - b.getTime()) / 86400000); // a - b in days
  U.lastDay = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate(); // m is 1-12
  U.addMonths = function (d, months) {
    const y0 = d.getUTCFullYear(), m0 = d.getUTCMonth(), day = d.getUTCDate();
    let m = m0 + months;
    const y = y0 + Math.floor(m / 12);
    m = ((m % 12) + 12) % 12;
    const last = U.lastDay(y, m + 1);
    if (day === U.lastDay(y0, m0 + 1)) return U.date(y, m + 1, last); // month end in, month end out
    return U.date(y, m + 1, Math.min(day, last));
  };
  U.fyEndFor = (d) => (d.getUTCMonth() <= 2 ? U.date(d.getUTCFullYear(), 3, 31) : U.date(d.getUTCFullYear() + 1, 3, 31));
  U.fyLabel = (fyEnd) => {
    if (!(fyEnd instanceof Date)) fyEnd = U.parse(fyEnd);
    const y = fyEnd.getUTCFullYear();
    return y - 1 + "-" + String(y).slice(-2);
  };
  U.fyEndFromLabel = (label) => U.date(+label.slice(0, 4) + 1, 3, 31);
  U.fyStart = (fyEnd) => U.date(fyEnd.getUTCFullYear() - 1, 4, 1);
  U.inFy = (d, fyEnd) => d && d >= U.fyStart(fyEnd) && d <= fyEnd;
  U.min = (a, b) => (a < b ? a : b);
  U.today = () => {
    const n = new Date();
    return U.date(n.getFullYear(), n.getMonth() + 1, n.getDate());
  };

  /* Indian digit grouping: 46940000 -> 4,69,40,000 */
  U.inr = function (n) {
    n = Math.round(Number(n || 0));
    const neg = n < 0;
    let s = String(Math.abs(n));
    if (s.length > 3) {
      const tail = s.slice(-3);
      let head = s.slice(0, -3);
      const parts = [];
      while (head.length > 2) {
        parts.unshift(head.slice(-2));
        head = head.slice(0, -2);
      }
      if (head) parts.unshift(head);
      s = parts.join(",") + "," + tail;
    }
    return (neg ? "-" : "") + s;
  };

  /* Amount in words, Indian system: 100000000 -> "Ten Crore" */
  const ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"];
  const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];
  function two(n) { return n < 20 ? ONES[n] : TENS[Math.floor(n / 10)] + (n % 10 ? " " + ONES[n % 10] : ""); }
  function three(n) { return (n >= 100 ? ONES[Math.floor(n / 100)] + " Hundred" + (n % 100 ? " " : "") : "") + (n % 100 ? two(n % 100) : ""); }
  U.words = function (num) {
    num = Math.round(Number(num || 0));
    if (num === 0) return "Zero";
    const out = [];
    const crore = Math.floor(num / 10000000); num %= 10000000;
    const lakh = Math.floor(num / 100000); num %= 100000;
    const thousand = Math.floor(num / 1000); num %= 1000;
    if (crore) out.push((crore > 999 ? U.words(crore) : three(crore)) + " Crore");
    if (lakh) out.push(two(lakh) + " Lakh");
    if (thousand) out.push(two(thousand) + " Thousand");
    if (num) out.push(three(num));
    return out.join(" ");
  };
  U.rupees = (n) => "Rs. " + U.inr(n) + "/- (Rupees " + U.words(n) + " only)";

  U.ordinal = (n) => {
    n = Number(n);
    if (!n) return "[__]";
    const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th";
    return n + s;
  };
  U.uid = (p) => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  U.esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  U.clone = (o) => JSON.parse(JSON.stringify(o));

  /* Tiny DOM builder: h("div", {class:"x", onclick:fn}, child1, "text") */
  U.h = function (tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs)
      for (const k in attrs) {
        const v = attrs[k];
        if (v === false || v == null) continue;
        if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
        else if (k === "class") el.className = v;
        else if (k === "html") el.innerHTML = v;
        else if (k === "value") el.value = v;
        else if (k === "checked") el.checked = !!v;
        else el.setAttribute(k, v === true ? "" : v);
      }
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false) continue;
      el.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
    }
    return el;
  };
})((globalThis.CD = globalThis.CD || {}));
