/* RiskPulse pocket app: chart renderers (pure functions: data in, SVG text out).
   No libraries and no network: everything is drawn here. */
(function (root) {
  'use strict';
  var COL = { Low: '#14A38B', Medium: '#E5A823', High: '#EE7B30', Critical: '#D6293E' };
  var NAVY = '#0F4C81';

  function esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function fmt(n) { return Math.round(n).toLocaleString('en-US'); }
  function short(s, n) { s = String(s); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function ratingOf(score) { return score <= 7 ? 'Low' : score <= 14 ? 'Medium' : score <= 19 ? 'High' : 'Critical'; }
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function dstr(ms, withYear) {
    var d = new Date(ms);
    return d.getUTCDate() + ' ' + MONTHS[d.getUTCMonth()] + (withYear ? ' ' + d.getUTCFullYear() : '');
  }
  function ts(s) { return Date.parse(String(s).length <= 10 ? s + 'T00:00:00Z' : s + 'Z'); }

  /* ------------------------------------------------------------------ risk heat map
     items: [{id, I, L, rating, toL, toRating}]  (toL set when an approved change moves the risk) */
  function heatSVG(items) {
    var gx = 62, gy = 14, cell = 86, W = 520, H = 508;
    var bandFill = { Low: '#D6F0EA', Medium: '#FFF3C8', High: '#FFE0C2', Critical: '#F8C9CF' };
    var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Risk heat map">';
    s += '<defs><marker id="ah" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="' + NAVY + '"/></marker></defs>';
    for (var l = 1; l <= 5; l++) {
      for (var i = 1; i <= 5; i++) {
        var x = gx + (i - 1) * cell, y = gy + (5 - l) * cell;
        s += '<rect x="' + (x + 1.5) + '" y="' + (y + 1.5) + '" width="' + (cell - 3) + '" height="' + (cell - 3) + '" rx="4" fill="' + bandFill[ratingOf(l * i)] + '"/>';
        s += '<text x="' + (x + cell - 8) + '" y="' + (y + 16) + '" font-size="11" fill="#8a97a3" text-anchor="end">' + (l * i) + '</text>';
      }
      s += '<text x="' + (gx - 12) + '" y="' + (gy + (5 - l) * cell + cell / 2 + 4) + '" font-size="13" fill="#5b6670" text-anchor="end">' + l + '</text>';
    }
    for (var k = 1; k <= 5; k++) {
      s += '<text x="' + (gx + (k - 1) * cell + cell / 2) + '" y="' + (gy + 5 * cell + 18) + '" font-size="13" fill="#5b6670" text-anchor="middle">' + k + '</text>';
    }
    s += '<text x="' + (gx + 2.5 * cell) + '" y="' + (H - 8) + '" font-size="13" fill="#5b6670" text-anchor="middle" font-weight="bold">Impact</text>';
    s += '<text transform="translate(16,' + (gy + 2.5 * cell) + ') rotate(-90)" font-size="13" fill="#5b6670" text-anchor="middle" font-weight="bold">Likelihood</text>';
    var jit = [[-27, -25], [27, -25], [-27, 25], [27, 25], [0, 0], [0, -36], [0, 36]];
    function place(map, I, L) { var key = I + ',' + L, n = map[key] || 0; map[key] = n + 1; var j = jit[n % jit.length];
      return [gx + (I - 0.5) * cell + j[0], gy + (5 - L + 0.5) * cell + j[1]]; }
    var A = {}, B = {}, start = {}, end = {};
    items.forEach(function (it) { start[it.id] = place(A, it.I, it.L); });
    items.forEach(function (it) { end[it.id] = place(B, it.I, it.toL != null ? it.toL : it.L); });
    items.forEach(function (it) {
      if (it.toL != null && it.toL !== it.L) {
        var a = start[it.id], b = end[it.id];
        s += '<circle cx="' + a[0] + '" cy="' + a[1] + '" r="15" fill="#fff" stroke="#9aa3ad" stroke-width="1.5"/>';
        s += '<text x="' + a[0] + '" y="' + (a[1] + 3.5) + '" font-size="10" fill="#7a8793" text-anchor="middle">' + esc(it.id) + '</text>';
        var dx = b[0] - a[0], dy = b[1] - a[1], len = Math.sqrt(dx * dx + dy * dy) || 1;
        s += '<line x1="' + (a[0] + dx / len * 17) + '" y1="' + (a[1] + dy / len * 17) + '" x2="' + (b[0] - dx / len * 21) + '" y2="' + (b[1] - dy / len * 21) +
          '" stroke="' + NAVY + '" stroke-width="2.4" marker-end="url(#ah)"/>';
      }
    });
    items.forEach(function (it) {
      var p = end[it.id], rating = it.toRating || it.rating;
      s += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="15" fill="' + COL[rating] + '" stroke="#fff" stroke-width="2"><title>' +
        esc(it.id + ' · ' + rating) + '</title></circle>';
      s += '<text x="' + p[0] + '" y="' + (p[1] + 3.5) + '" font-size="10" font-weight="bold" fill="#fff" text-anchor="middle">' + esc(it.id) + '</text>';
    });
    return s + '</svg>';
  }

  /* ------------------------------------------------------------------ relationship network for one case */
  var KORDER = ['emp', 'vendor', 'acct', 'cust', 'sys', 'data', 'incident', 'event'];
  var KCOL = { emp: NAVY, vendor: '#E5A823', acct: '#D6293E', cust: '#14A38B', sys: '#0E9AA7', data: '#7a8793', incident: '#7a8793', event: '#7a8793' };
  function shape(kind, x, y, dim) {
    var c = dim ? '#7f93b8' : (KCOL[kind] || '#7a8793'), st = ' stroke="#fff" stroke-width="2"';
    if (kind === 'vendor') return '<rect x="' + (x - 11) + '" y="' + (y - 11) + '" width="22" height="22" rx="3" fill="' + c + '"' + st + '/>';
    if (kind === 'acct') return '<polygon points="' + x + ',' + (y - 14) + ' ' + (x + 14) + ',' + y + ' ' + x + ',' + (y + 14) + ' ' + (x - 14) + ',' + y + '" fill="' + c + '"' + st + '/>';
    if (kind === 'sys') { var p = []; for (var i = 0; i < 6; i++) { var a = Math.PI / 3 * i; p.push((x + 13 * Math.cos(a)).toFixed(1) + ',' + (y + 13 * Math.sin(a)).toFixed(1)); }
      return '<polygon points="' + p.join(' ') + '" fill="' + c + '"' + st + '/>'; }
    if (kind === 'cust') return '<polygon points="' + x + ',' + (y - 13) + ' ' + (x + 13) + ',' + (y + 11) + ' ' + (x - 13) + ',' + (y + 11) + '" fill="' + c + '"' + st + '/>';
    if (kind === 'data' || kind === 'incident' || kind === 'event') return '<rect x="' + (x - 9) + '" y="' + (y - 9) + '" width="18" height="18" rx="2" fill="#fff" stroke="' + c + '" stroke-width="2.2"/>';
    return '<circle cx="' + x + '" cy="' + y + '" r="12" fill="' + c + '"' + st + '/>';
  }
  function networkSVG(c) {
    var ents = c.entities || {}, keys = Object.keys(ents), n = keys.length;
    if (!n) return '';
    keys.sort(function (a, b) {
      return KORDER.indexOf(a.split(':')[0]) - KORDER.indexOf(b.split(':')[0]) || String(ents[a].label).localeCompare(String(ents[b].label));
    });
    var W = 720, H = 470, cx = W / 2, cy = H / 2, R = n < 4 ? 105 : 150, pos = {};
    keys.forEach(function (k, i) { var a = -Math.PI / 2 + 2 * Math.PI * i / n; pos[k] = [cx + R * Math.cos(a), cy + R * Math.sin(a), a]; });
    var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Who and what is connected">';
    var seen = {};
    (c.edges || []).forEach(function (e) {
      var a = e[0], b = e[1], lab = e[2], id = a + '|' + b + '|' + lab;
      if (!pos[a] || !pos[b] || seen[id]) return;
      seen[id] = 1;
      var red = /salary|payments/.test(lab), dash = /approved/.test(lab) ? ' stroke-dasharray="5 4"' : '';
      s += '<line x1="' + pos[a][0] + '" y1="' + pos[a][1] + '" x2="' + pos[b][0] + '" y2="' + pos[b][1] + '" stroke="' + (red ? '#D6293E' : '#8a97a3') + '" stroke-width="2.4"' + dash + '/>';
      s += '<circle cx="' + (pos[a][0] + pos[b][0]) / 2 + '" cy="' + (pos[a][1] + pos[b][1]) / 2 + '" r="5" fill="#fff" stroke="#8a97a3" stroke-width="1.5"><title>' + esc(lab) + '</title></circle>';
    });
    keys.forEach(function (k) {
      var kind = k.split(':')[0], e = ents[k], p = pos[k], dim = kind === 'emp' && e.roles.length === 1 && (e.roles[0] === 'approver' || e.roles[0] === 'primary');
      if (kind === 'acct' || e.n >= 3) s += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="27" fill="' + (kind === 'acct' ? 'rgba(214,41,62,0.13)' : 'rgba(15,76,129,0.10)') + '"/>';
      s += '<g>' + shape(kind, p[0], p[1], dim) + '<title>' + esc(e.label + ' · ' + e.roles.join(', ') + ' · in ' + e.n + ' finding(s)') + '</title></g>';
      var cs = Math.cos(p[2]), sn = Math.sin(p[2]), lx = p[0] + (cs > 0.25 ? 20 : cs < -0.25 ? -20 : 0), ly = p[1] + (sn > 0.55 ? 28 : sn < -0.55 ? -20 : 4);
      s += '<text x="' + lx + '" y="' + ly + '" font-size="12" fill="#33404d" text-anchor="' + (cs > 0.25 ? 'start' : cs < -0.25 ? 'end' : 'middle') + '">' + esc(short(kind === 'emp' || kind === 'sys' ? String(e.label).split(' (')[0] : e.label, 30)) + '</text>';
    });
    return s + '</svg>';
  }

  /* ------------------------------------------------------------------ timeline: activity against approver leave */
  var LANES = ['Procurement Manager on leave', 'POs just below the limit', 'Finance Manager on leave', 'Login from a new location', 'Bank-detail change',
    'Payments to new account', 'Credit-limit overrides', 'Credit notes', 'Night-time write-offs', 'Stock count', 'Duplicate payments', 'Owner on leave',
    'Failed-login burst', 'Login after the burst', 'Login while owner on leave', 'Bulk export', 'Incident detected', 'Regulator notified', 'Leaver exit date',
    'Login after leaving', 'Request deadline missed'];
  var REDLANE = /new account|Night|new location|Bulk export|Failed|after leaving|owner on leave|burst/;
  function timelineSVG(c) {
    var ev = c.events || [], bars = c.bars || [];
    if (!ev.length && !bars.length) return '';
    var lanes = LANES.filter(function (l) { return ev.some(function (e) { return e.lane === l; }) || bars.some(function (b) { return b.lane === l; }); });
    var extra = []; ev.concat(bars).forEach(function (e) { if (lanes.indexOf(e.lane) < 0 && extra.indexOf(e.lane) < 0) extra.push(e.lane); });
    lanes = lanes.concat(extra);
    var all = [];
    ev.forEach(function (e) { all.push(ts(e.date)); });
    bars.forEach(function (b) { all.push(ts(b.start)); all.push(ts(b.end) + 86400000); });
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all), pad = Math.max(3 * 86400000, (hi - lo) * 0.06);
    lo -= pad; hi += pad;
    var W = 760, lm = 200, rm = 46, top = 18, lh = 54, H = top + lanes.length * lh + 46, pw = W - lm - rm;
    function X(ms) { return lm + (ms - lo) / (hi - lo) * pw; }
    function Y(lane) { return top + lanes.indexOf(lane) * lh + lh / 2; }
    var maxAmt = Math.max.apply(null, ev.map(function (e) { return e.amount || 0; }).concat([1]));
    var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Timeline of activity against leave">';
    lanes.forEach(function (l, i) {
      var y = top + i * lh;
      s += '<rect x="' + lm + '" y="' + y + '" width="' + pw + '" height="' + lh + '" fill="' + (i % 2 ? '#f6f8fa' : '#ffffff') + '"/>';
      s += '<text x="' + (lm - 10) + '" y="' + (y + lh / 2 + 4) + '" font-size="12" fill="#33404d" text-anchor="end">' + esc(short(l, 30)) + '</text>';
    });
    var span = hi - lo, longSpan = span > 400 * 86400000;
    for (var t = 0; t <= 4; t++) {
      var ms = lo + span * t / 4, x = X(ms);
      s += '<line x1="' + x + '" y1="' + top + '" x2="' + x + '" y2="' + (top + lanes.length * lh) + '" stroke="#e3e8ed" stroke-width="1"/>';
      s += '<text x="' + x + '" y="' + (top + lanes.length * lh + 20) + '" font-size="11" fill="#7a8793" text-anchor="middle">' + dstr(ms, longSpan || t === 0 || t === 4) + '</text>';
    }
    var seenBar = {};
    bars.forEach(function (b) {
      var id = b.lane + b.start + b.end; if (seenBar[id]) return; seenBar[id] = 1;
      var x0 = X(ts(b.start)), x1 = X(ts(b.end) + 86400000), y = Y(b.lane);
      s += '<rect x="' + x0 + '" y="' + (y - 17) + '" width="' + Math.max(3, x1 - x0) + '" height="34" rx="4" fill="rgba(229,168,35,0.30)" stroke="rgba(229,168,35,0.95)"><title>' + esc(b.label) + '</title></rect>';
      s += '<text x="' + (x0 + 4) + '" y="' + (y - 21) + '" font-size="10" fill="#8a5f00">' + esc(short(b.label, 36)) + '</text>';
    });
    var seenEv = {};
    ev.forEach(function (e) {
      var id = e.lane + e.date + e.label; if (seenEv[id]) return; seenEv[id] = 1;
      var x = X(ts(e.date)), y = Y(e.lane), r = e.amount > 0 ? 5 + 9 * Math.sqrt(e.amount / maxAmt) : 6, col = REDLANE.test(e.lane) ? '#D6293E' : NAVY;
      var tip = '<title>' + esc(e.label + ' · ' + dstr(ts(e.date), true) + (e.amount ? ' · ' + fmt(e.amount) : '')) + '</title>';
      if (/change|stock count|Incident|Regulator/i.test(e.lane)) s += '<polygon points="' + x + ',' + (y - r - 2) + ' ' + (x + r + 2) + ',' + y + ' ' + x + ',' + (y + r + 2) + ' ' + (x - r - 2) + ',' + y + '" fill="' + col + '" stroke="#fff" stroke-width="1.5">' + tip + '</polygon>';
      else s += '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="' + col + '" fill-opacity="0.9" stroke="#fff" stroke-width="1.5">' + tip + '</circle>';
    });
    return s + '</svg>';
  }

  var api = { esc: esc, fmt: fmt, short: short, ratingOf: ratingOf, heatSVG: heatSVG, networkSVG: networkSVG, timelineSVG: timelineSVG, dstr: dstr, ts: ts, COL: COL };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.RP = api;
})(typeof window !== 'undefined' ? window : this);
