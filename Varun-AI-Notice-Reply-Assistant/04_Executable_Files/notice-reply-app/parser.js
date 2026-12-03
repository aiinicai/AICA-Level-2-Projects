/* Notice reader: turns notice text into one record per query / sub-query.
   Input text uses "[Page n]" markers; cells of a table row are separated by " | ".
   Pure functions, no DOM: usable in the browser and in node tests. */
(function (root) {
  "use strict";
  function norm(s) { return s.replace(/ /g, " ").replace(/[ \t]+/g, " ").trim(); }
  /* Bilingual notices: drop the Hindi (Devanagari) lines and keep the English ones. */
  var DEV = /[\u0900-\u097F\uFFFD]/g;
  function cleanLine(l) {
    var dev = (l.match(DEV) || []).length;
    if (!dev) return /[A-Za-z0-9]/.test(l) || /^\s*\[Page/i.test(l) ? l : "";
    if (/annexure/i.test(l)) return "ANNEXURE";
    var lat = (l.match(/[A-Za-z]/g) || []).length;
    return dev >= lat ? "" : l.replace(DEV, " ").replace(/\s{2,}/g, " ");
  }
  function plainOf(s) { return norm(s.replace(/\s*\|\s*/g, " ")); }
  function pipes(s) { return (s.match(/ \| /g) || []).length; }
  function pageLabel(a, b) { return a === b ? "Page " + a : "Pages " + a + "-" + b; }

  var ITEM = /^(\d{1,2})\s*[.)]\s*(.*)$/;
  var SUB = /^\(?([a-z])[.)]\s*(.*)$/;
  var ROM = /^\(?(i{1,3}|iv|v)[.)]\s*(.*)$/;
  var ROMS = ["i", "ii", "iii", "iv", "v"];
  var STOP = /^(you are requested to submit the requisite|yours faithfully|note: if digitally signed|\(in case the document is digitally signed)/i;

  function tcase(s) { return s && s === s.toUpperCase() && /[A-Z]/.test(s) ? s.toLowerCase().replace(/(^|[\s(\/-])([a-z])/g, function (m, a, b) { return a + b.toUpperCase(); }) : s; }

  function extractMeta(text) {
    var rows = text.split(/\r?\n/).map(cleanLine).map(plainOf).filter(Boolean), cut = rows.length;
    for (var k = 0; k < rows.length; k++) { if (/^annexure\b/i.test(rows[k])) { cut = k; break; } }
    var all = rows.slice(0, cut).join("\n");   // header part only, so item text cannot leak into the meta
    function g(re) { var m = all.match(re); return m ? m[1] : ""; }
    var due0 = g(/on or before\s+(\d{2}\/\d{2}\/\d{4})/i), dates = all.match(/\b\d{2}\/\d{2}\/\d{4}\b/g) || [], date0 = g(/Dated:?\s*(\d{2}\/\d{2}\/\d{4})/i);
    if (!date0) { for (var d = 0; d < dates.length; d++) { if (dates[d] !== due0) { date0 = dates[d]; break; } } }
    var nm = g(/^\s*Name\s*[:\-]\s*([^\n|]{3,80})$/im).trim();
    var R = all.split("\n"), toI = -1, depI = -1, k2;
    for (k2 = 0; k2 < R.length; k2++) { if (toI < 0 && /^to,?$/i.test(R[k2])) toI = k2; if (depI < 0 && /^income tax department/i.test(R[k2])) depI = k2; }
    if (toI >= 0) {   // addressee: lines after "To," up to the first line carrying a digit (the address)
      var nl = [];
      for (k2 = toI + 1; k2 < R.length && nl.length < 3; k2++) { if (/\d|^\*|,/.test(R[k2]) || !R[k2]) break; nl.push(R[k2]); }
      if (nl.length) nm = nl.join(" ");
    }
    var office = "", city = "";
    if (depI >= 0 && depI + 1 < R.length && !/^to,?$/i.test(R[depI + 1])) {
      var ol = R[depI + 1].replace(/\(.*?\)/g, "").trim(), cm = ol.split(/\s*,\s*/);
      office = tcase(cm[0] || ""); city = tcase(cm.slice(1).join(", "));
    }
    var issuer = "";
    var tail = rows.slice(0, cut), fi = -1;
    for (k2 = 0; k2 < tail.length; k2++) { if (/^yours faithfully/i.test(tail[k2])) { fi = k2; break; } }
    if (fi >= 0 && fi + 1 < tail.length) issuer = tcase(tail[fi + 1].replace(/\(.*?\)/g, "").trim());
    var res = {
      name: (/\s/.test(nm) ? tcase(nm) : nm), hearing: g(/Date of Hearing\s*[:\-]?\s*(\d{2}[\/-]\d{2}[\/-]\d{4})/i), office: office, city: city, issuer: issuer,
      pan: g(/\b([A-Z]{5}(?:\d{4}|X{4})[A-Z])\b/),
      ay: g(/(?:A\.?\s?Y\.?|Assessment year)[\s:]*(20\d\d\s?-\s?\d{2,4})/i).replace(/\s/g, ""),
      date: date0, due: g(/on or before\s+(\d{2}\/\d{2}\/\d{4})/i),
      din: g(/(ITBA\/[A-Z]+\/[A-Z]\/\d+\(\d+\)\/\d{4}-\d{2}\/\d+\(\d+\))/) || g(/Notice No\s*:?\s*(\S+)/i),
      section: (function(){var m=all.match(/sub-section\s*\((\d+)\)\s*of\s*Section\s*(\d+[A-Z]*)/i);if(m)return m[2]+"("+m[1]+")";return g(/Section\s+(\d+[A-Z]*(?:\(\d+\))?)/i);})()
    };
    if (/\bunit\b/i.test(res.issuer)) res.issuer = "";   // "Assessment Unit/Verification Unit/..." is not a name
    if (/officer|commissioner|income.?tax|director/i.test(res.issuer)) { res.authority = res.issuer; res.issuer = ""; }   // a designation, not a name
    return res;
  }
  function parseNotice(text) {
    var page = 1, lines = [];
    text.split(/\r?\n/).forEach(function (l) {
      var m = l.match(/^\s*\[Page (\d+)\]\s*$/i);
      if (m) { page = +m[1]; return; }
      var t = norm(cleanLine(l));
      if (t) lines.push({ t: t, p: page });
    });
    // drop running headers and footers (long lines repeated on 3+ pages) and "Page n of m"
    var seen = {};
    lines.forEach(function (o) { var k = plainOf(o.t).toLowerCase(); (seen[k] = seen[k] || {})[o.p] = 1; });
    lines = lines.filter(function (o) {
      var k = plainOf(o.t).toLowerCase();
      if (/^page \d+ of \d+$/.test(k)) return false;
      return !(k.length >= 12 && Object.keys(seen[k]).length >= 3);
    });

    var meta = extractMeta(text);
    var start = 0;
    for (var s = 0; s < lines.length; s++) { if (/^annexure\b/i.test(plainOf(lines[s].t))) { start = s + 1; break; } }

    var mains = [], cur = null, curSub = null, curRom = null, exp = 1, numSub = 0;

    function openNode() { return curRom || curSub || cur; }
    function textOf(n) { return n.text.join(" "); }

    for (var i = start; i < lines.length; i++) {
      var o = lines[i], t = o.t, plain = plainOf(t), m;
      if (STOP.test(plain)) break;

      // 1. new main item
      m = plain.match(ITEM);
      if (m) {
        var n = +m[1];
        if (n === 1 && exp === 2 && cur && cur.no === 1 && !cur.subs.length && !cur.nums.length && m[2].length >= 8 && /[:\-\u2013]\s*$|in this regard|sought under|following/i.test(textOf(cur))) {
          // item 1 was only a preamble ("The following ... is sought: ...") and the real numbered queries restart at 1
          var pre = textOf(cur); mains.pop();
          cur = { no: 1, p1: o.p, p2: o.p, text: [m[2]], subs: [], nums: [], cols: null, pre: pre };
          mains.push(cur); curSub = null; curRom = null; exp = 2; numSub = 0;
          continue;
        }
        if (n === exp || (n > exp && n <= exp + 2 && m[2].length > 15)) {
          cur = { no: n, p1: o.p, p2: o.p, text: m[2] ? [m[2]] : [], subs: [], nums: [], cols: null };
          mains.push(cur); curSub = null; curRom = null; exp = n + 1; numSub = 0;
          continue;
        }
        // numbered list under a short stem, e.g. "Reconciliation statements between" 1. 2. 3.
        if (cur && !cur.subs.length && textOf(cur).length <= 60 && n === numSub + 1 && m[2].length >= 8) {
          var nn = { no: String(n), p1: o.p, p2: o.p, text: [m[2].replace(/^\d+\s*[.)]\s*/, "")], cols: null };
          cur.nums.push(nn); numSub = n; curSub = nn; curRom = null;
          continue;
        }
        if (cur && !m[2]) continue; // stray list number on its own line
      }
      if (!cur) continue;

      // 2. roman sub-sub item (only after a sub that ends with ":" or already has children)
      var isIe = /^[a-z]\.[a-z]\./i.test(plain);
      if (!isIe && curSub && curSub.kids && (curSub.kids.length || /:\s*$/.test(textOf(curSub)))) {
        m = plain.match(ROM);
        if (m && m[1].toLowerCase() === ROMS[curSub.kids.length]) {
          curRom = { no: m[1].toLowerCase(), p1: o.p, p2: o.p, text: m[2] ? [m[2]] : [], cols: null };
          curSub.kids.push(curRom);
          continue;
        }
      }

      // 3. letter sub item
      if (!isIe && !cur.nums.length) {
        m = plain.match(SUB);
        if (m && m[1] === String.fromCharCode(97 + cur.subs.length)) {
          curSub = { no: m[1], p1: o.p, p2: o.p, text: m[2] ? [m[2]] : [], kids: [], cols: null };
          cur.subs.push(curSub); curRom = null;
          continue;
        }
      }

      // 4. continuation, table header or table body
      var node = openNode(), full = (cur.text.join(" ") + " " + (curSub ? textOf(curSub) : "") + " " + textOf(node)).toLowerCase();
      var pc = pipes(t);
      if (node.cols) {
        if (pc >= 1 || (plain.length < 40 && !/[.:]$/.test(plain))) { if (node.head && node.head.length < 6) node.head.push(t); node.p2 = Math.max(node.p2, o.p); continue; } // table body (or wrapped heading)
      } else if (pc >= 2 && /format|following/.test(full)) {
        var cells = t.split(" | ").map(norm).filter(Boolean);
        if (cells.length >= 3 && cells.every(function (c) { return c.length <= 45; })) {
          node.cols = cells; node.head = [t]; node.p2 = Math.max(node.p2, o.p); continue;
        }
      }
      node.text.push(plain); node.p2 = Math.max(node.p2, o.p);
      cur.p2 = Math.max(cur.p2, o.p);
    }

    // build one record per query / sub-query
    var out = [];
    function rec(no, node, stem) {
      out.push({
        no: no, page: pageLabel(node.p1, node.p2), wording: norm(textOf(node)), stem: norm(stem || ""),
        cols: node.cols || [], rawHead: node.head || []
      });
    }
    mains.forEach(function (mn) {
      var key = String(mn.no);
      if (mn.nums.length) {
        mn.nums.forEach(function (x) { rec(key + "(" + x.no + ")", x, textOf(mn)); });
      } else if (mn.subs.length) {
        mn.subs.forEach(function (sb) {
          if (sb.kids.length) sb.kids.forEach(function (k) { rec(key + "(" + sb.no + ")(" + k.no + ")", k, textOf(mn) + " " + textOf(sb)); });
          else rec(key + "(" + sb.no + ")", sb, textOf(mn));
        });
      } else rec(key, mn, mn.pre || "");
    });
    return { meta: meta, queries: out };
  }

  /* What the query asks for, named from the query's own words (never a fact about the assessee). */
  var TOPICS = [
    [/postal address|head office|branch offices?/i, "address of head office and branch offices"],
    [/bank statements?|pass ?book/i, "bank statements"],
    [/bank accounts?|bank details/i, "bank accounts"],
    [/\bfdr?s?\b|fixed deposits?/i, "fixed deposits"],
    [/trust deed|deed of (?:trust|society)|bye.?laws|memorandum of association|articles of association/i, "trust deed / bye-laws"],
    [/12a{1,2}\b|10\(23c\)|registration (?:certificate|no)|certificate of registration|80g\b/i, "registration certificate"],
    [/audit report|form no\.? ?10b|form 10b|form 10bb|form 3c[a-z]*/i, "audit report"],
    [/balance sheet/i, "balance sheet"],
    [/income (?:and|&) expenditure/i, "income and expenditure account"],
    [/receipts? (?:and|&) payments?/i, "receipts and payments account"],
    [/return of income|acknowledg(?:e)?ment|\bitr\b/i, "return of income"],
    [/donations?|corpus/i, "donations"],
    [/\btds\b|tax deducted|form 26q|form 24q|form 16/i, "TDS"],
    [/salary|salaries|remuneration/i, "salary and remuneration"],
    [/trustees?|governing body/i, "trustees / governing body"],
    [/\bloans?\b|borrow/i, "loans"],
    [/interest (?:income|received)|244a/i, "interest"],
    [/\brent\b|\blease\b/i, "rent / lease"],
    [/vehicles?/i, "vehicles"],
    [/depreciation/i, "depreciation"],
    [/fixed assets?|capital assets?/i, "fixed assets"],
    [/\bgst\b|sales tax/i, "GST"],
    [/cash book|cash (?:deposit|payment|receipt)/i, "cash transactions"]
  ];
  function joinList(a) { return a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1]; }
  function topicOf(q) {
    var own = (q.wording || ""), hits = [];
    TOPICS.forEach(function (t) { if (hits.length < 3 && t[0].test(own) && hits.indexOf(t[1]) < 0) hits.push(t[1]); });
    if (hits.length) return joinList(hits);
    var low = function (x) { x = x.replace(/\byour\b/gi, "the assessee\u2019s").replace(/\bby you\b/gi, "by the assessee").replace(/\byou\b/gi, "the assessee"); return /^[A-Z][a-z]/.test(x) ? x.charAt(0).toLowerCase() + x.slice(1) : x; };
    var BAD = /^(?:that|whether|if|how|why|what|which|under|when|where|in case)\b/i;
    var CUT = /\s+(?:in the following|as under|in the format|during the|for the (?:year|period)|along with|alongwith|so that|then|it may)\b|\s[-\u2013\u2014]\s|[:;,?]|(?<=[a-z]{3})\.\s+(?=[A-Z])|\.$/i;
    function tidy(x) {
      return x.split(CUT)[0].replace(/^(?:an?\s+|the\s+)/i, "").replace(/^(?:complete\s+|full\s+)?(?:details? of|copy of|copies of|list of|evidence (?:to show|of)|particulars of)\s+/i, "").replace(/^(?:an?\s+|the\s+)/i, "").trim();
    }
    var m = own.replace(/^\s*(?:\(?[a-z0-9]+[.)]\s*)+/i, "").match(/(?:furnish|submit|provide|produce|state|explain|give|file|specify|justify|reconcile|clarify|mention)\s+(.*)$/i);
    if (m && !BAD.test(m[1])) { var ph = tidy(m[1]); if (ph.length > 3 && ph.length <= 80 && !BAD.test(ph)) return low(ph); }
    var bare = tidy(own);   // a short noun phrase such as "Total sale consideration"
    if (bare.length >= 4 && bare.length <= 70 && !BAD.test(bare) && !/\b(?:was|were|is|are|have|has|did|do|will|would|can|should|how|which|what|why|whether|if|in case)\b/i.test(bare)) return low(bare);
    return "";
  }

  /* Starter answer. Never states facts: only courteous framing, the subject the query asks about, and [placeholders]. */
  function skeleton(q) {
    var no = q.no, w = (q.stem + " " + q.wording).toLowerCase();
    var lead = (q.stem || q.wording).trim().toLowerCase();
    var cond = /^(in case|if )/.test(lead) || /^(in case|if )/.test(q.wording.toLowerCase());
    var hasTable = (q.cols && q.cols.length > 0) || /following format|in the format/.test(w);
    var wantsDoc = /\b(copy|copies|certificate|deed|evidence|confirmation|bye.?laws|statements?|return|form 10|resolutions?|registration|memorandum|bank statements?)\b/.test(w);
    var topic = topicOf(q), of = topic ? " of " + topic : "", re = topic ? " relating to " + topic : "";
    var head = "In response to Query No. " + no + ", the assessee would like to submit that ";
    var s;
    if (cond) {
      s = head + "[Applicable / Not applicable: reviewer to confirm]" + (topic ? " in respect of " + topic : "") + ".\n\n[Details to be inserted.]";
      if (hasTable) s += "\n\nThe details" + of + " are furnished in the table below.";
      if (wantsDoc) s += "\n\n[Enclosure statement]";
    } else if (hasTable) {
      s = head + "the details" + of + " called for are furnished in the table below.\n\n[Explanation, if any, to be inserted.]";
      if (wantsDoc) s += "\n\n[Enclosure statement]";
    } else if (wantsDoc) {
      s = head + "the details" + re + " are as under: [Details to be inserted.]\n\n[Enclosure statement]";
    } else {
      s = head + (topic ? "with regard to " + topic + ", " : "") + "[Details to be inserted.]";
    }
    return s;
  }

  function parseAndDraft(text) {
    var r = parseNotice(text);
    r.queries.forEach(function (q) { q.reply = skeleton(q); q.wantsEnc = q.reply.indexOf("[Enclosure statement]") > -1; });
    return r;
  }

  var api = { parseNotice: parseNotice, parseAndDraft: parseAndDraft, skeleton: skeleton, extractMeta: extractMeta };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.NoticeParser = api;
})(typeof window !== "undefined" ? window : this);
