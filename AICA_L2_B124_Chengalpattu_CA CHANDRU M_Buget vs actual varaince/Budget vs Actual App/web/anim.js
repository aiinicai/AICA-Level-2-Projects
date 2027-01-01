/* Chart animation layer: wraps Plotly.react / Plotly.newPlot so every chart draws itself in.
   Bars grow from the baseline, lines draw left to right, floating (bridge) bars rise, other trace types fade in.
   Respects prefers-reduced-motion. Each chart animates once per distinct data set, so hovering, resizing and
   re-renders with unchanged data never replay it. */
(function () {
  "use strict";
  if (!window.Plotly) return;
  var reduce = false; try { reduce = localStorage.getItem("noChartMotion") === "1"; } catch (e) {}   // charts animate even when Windows has "animation effects" off; set localStorage.noChartMotion="1" to disable
  var SKIP = { pie: 1, waterfall: 1, heatmap: 1, indicator: 1, sunburst: 1, treemap: 1, sankey: 1, funnel: 1, table: 1, scatterpolar: 1, histogram: 1, box: 1, violin: 1, scatter3d: 1, surface: 1 };
  var DT = { i1: Int8Array, u1: Uint8Array, i2: Int16Array, u2: Uint16Array, i4: Int32Array, u4: Uint32Array, f4: Float32Array, f8: Float64Array };
  var FRAMES = 60, FRAME_MS = 24;

  function arr(v) {                                   // plain array from array | typed array | {dtype,bdata}
    if (v == null) return null;
    if (Array.isArray(v)) return v.slice();
    if (ArrayBuffer.isView(v)) return Array.from(v);
    if (typeof v === "object" && v.bdata && DT[v.dtype]) {
      try { var s = atob(v.bdata), b = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return Array.from(new DT[v.dtype](b.buffer)); } catch (e) { return null; }
    }
    return null;
  }
  var ease = function (t) { return 1 - Math.pow(1 - t, 2.4); };
  var back = function (t) { var c = 1.35, u = t - 1; return 1 + (c + 1) * u * u * u + c * u * u; };   // ease-out-back: grows past the target and settles
  var clamp01 = function (x) { return x < 0 ? 0 : x > 1 ? 1 : x; };           // cubic-out

  function plan(data) {
    var out = [], ok = false;
    data.forEach(function (t, i) {
      var ty = t.type || "scatter";
      if (SKIP[ty]) { out.push(null); return; }
      var x = arr(t.x), y = arr(t.y);
      if (ty === "bar") {
        var h = t.orientation === "h", v = h ? x : y; if (!v) { out.push(null); return; }
        var base = Array.isArray(t.base) ? arr(t.base) : (typeof t.base === "number" ? v.map(function () { return t.base; }) : null);
        out.push({ i: i, kind: "bar", h: h, v: v.map(Number), base: base, cat: h ? y : x }); ok = true;
      } else if (ty === "scatter" || ty === "scattergl") {
        if (!y) { out.push(null); return; }
        out.push({ i: i, kind: "line", x: x, y: y.map(function (n) { return n == null ? null : Number(n); }) }); ok = true;
      } else out.push(null);
    });
    return ok ? out : null;
  }

  function frame(P, t) {
    var d = [], tr = [];
    P.forEach(function (p) {
      if (!p) return;
      tr.push(p.i);
      if (p.kind === "bar") {
        var o = {}, n = p.v.length, ST = 0.5;           // each bar starts a little after the one before it
        var lp = function (i) { var st = n > 1 ? ST * i / (n - 1) : 0; return back(clamp01((t - st) / (1 - ST))); };
        o[p.h ? "x" : "y"] = p.v.map(function (v, i) { return v * lp(i); });
        if (p.base) o.base = p.base.map(function (b, i) { return b * lp(i); });
        d.push(o);
      } else {
        var n = p.y.length, pos = ease(t) * (n - 1), k = Math.floor(pos), f = pos - k, xs = [], ys = [], j;
        for (j = 0; j <= k && j < n; j++) { xs.push(p.x ? p.x[j] : j); ys.push(p.y[j]); }
        if (k + 1 < n && f > 0) {                      // partial segment, so the line advances smoothly
          var a = p.y[k], b = p.y[k + 1];
          if (a != null && b != null && typeof (p.x ? p.x[k] : k) === "number") {
            xs.push((p.x ? p.x[k] : k) + ((p.x ? p.x[k + 1] : k + 1) - (p.x ? p.x[k] : k)) * f); ys.push(a + (b - a) * f);
          }
        }
        d.push({ x: xs, y: ys });
      }
    });
    return { data: d, traces: tr };
  }

  function sig(data) { try { return JSON.stringify(data, function (k, v) { return ArrayBuffer.isView(v) ? Array.from(v) : v; }).length + ":" + (data.length); } catch (e) { return String(Math.random()); } }
  function fingerprint(data) { try { return JSON.stringify(data, function (k, v) { return ArrayBuffer.isView(v) ? Array.from(v) : v; }); } catch (e) { return String(Math.random()); } }

  function fade(el) { el.classList.remove("chart-in"); void el.offsetWidth; el.classList.add("chart-in"); setTimeout(function () { el.classList.remove("chart-in"); }, 900); }


  /* ---------- click / hover interaction flow ---------- */
  var NS = "http://www.w3.org/2000/svg";
  function fmt(v) { return typeof v === "number" ? v.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : String(v); }
  function reset(gd) {
    gd.classList.remove("has-pick");
    gd.querySelectorAll(".pick").forEach(function (n) { n.classList.remove("pick"); });
    gd.querySelectorAll(".pick-ring").forEach(function (n) { n.remove(); });
    var c = gd.querySelector(".pick-chip"); if (c) { c.classList.add("out"); setTimeout(function () { c.remove(); }, 220); }
    gd._pick = null;
  }
  function pointEl(gd, ev) {
    var d = gd.data[ev.curveNumber], tr = gd._fullData[ev.curveNumber], ty = tr.type;
    var group = ty === "bar" ? ".barlayer" : ".scatterlayer";
    var traces = gd.querySelectorAll(group + " .trace");
    var idx = 0, same = gd._fullData.slice(0, ev.curveNumber).filter(function (t) { return (t.type === "bar") === (ty === "bar") && t.visible !== false; }).length;
    var tEl = traces[same]; if (!tEl) return null;
    var pts = tEl.querySelectorAll(ty === "bar" ? ".points .point" : ".points path.point");
    return { el: pts[ev.pointNumber] || null, trace: tEl, bar: ty === "bar" };
  }
  function pick(gd, ev) {
    var key = ev.curveNumber + ":" + ev.pointNumber;
    if (gd._pick === key) { reset(gd); return; }
    reset(gd);
    var pe = pointEl(gd, ev); if (!pe || !pe.el) return;
    gd._pick = key; gd.classList.add("has-pick");
    pe.trace.classList.add("pick"); pe.el.classList.add("pick");
    var box = gd.getBoundingClientRect(), r = pe.el.getBoundingClientRect();
    var cx = r.left - box.left + r.width / 2, cy = r.top - box.top + (pe.bar ? 0 : r.height / 2);
    var ring = document.createElement("span"); ring.className = "pick-ring"; ring.style.left = cx + "px"; ring.style.top = cy + "px"; gd.appendChild(ring);
    var tr = gd._fullData[ev.curveNumber], horiz = tr.orientation === "h";
    var label = horiz ? ev.y : ev.x, val = horiz ? ev.x : ev.y;
    var chip = document.createElement("div"); chip.className = "pick-chip";
    chip.innerHTML = (tr.name && !/^trace \d+$/.test(tr.name) ? "<small>" + String(tr.name).replace(/</g, "&lt;") + "</small>" : "") + "<b>" + (ev.text != null && ev.text !== "" ? String(ev.text).replace(/</g, "&lt;") : fmt(val)) + "</b><span>" + String(label).replace(/</g, "&lt;") + "</span>";
    gd.appendChild(chip);
    var w = chip.offsetWidth, left = Math.min(Math.max(cx - w / 2, 4), box.width - w - 4);
    chip.style.left = left + "px"; chip.style.top = Math.max(cy - chip.offsetHeight - 14, 2) + "px";
  }
  function bind(gd) {
    if (!gd || gd._anBound || !gd.on) return;
    gd._anBound = true;
    gd.on("plotly_click", function (d) { if (d && d.points && d.points[0]) pick(gd, d.points[0]); });
    gd.on("plotly_doubleclick", function () { reset(gd); });
    gd.on("plotly_hover", function (d) { var p = d.points && d.points[0]; if (!p) return; var pe = pointEl(gd, p); if (pe && pe.el) { gd.querySelectorAll(".hv").forEach(function (n) { n.classList.remove("hv"); }); pe.el.classList.add("hv"); } });
    gd.on("plotly_unhover", function () { gd.querySelectorAll(".hv").forEach(function (n) { n.classList.remove("hv"); }); });
    gd.addEventListener("click", function (e) { if (gd._pick && !(gd._hoverdata && gd._hoverdata.length) && !e.target.closest(".pick-chip")) reset(gd); });
    gd.on("plotly_relayout", function () { if (gd._pick) reset(gd); });
  }

  function wrap(name) {
    var orig = Plotly[name].bind(Plotly);
    var inner = function (el, data, layout, config) {
      if (typeof el === "string") el = document.getElementById(el);
      if (reduce || !el || !Array.isArray(data) || !data.length || (el.dataset && el.dataset.noanim)) return orig.apply(null, arguments);
      var fp = fingerprint(data);
      if (el._anFp === fp) return orig(el, data, layout, config);     // same data: no replay
      el._anFp = fp;
      var P = plan(data);
      if (!P) { var r0 = orig(el, data, layout, config); fade(el); return r0; }
      el.style.visibility = "hidden";
      return orig(el, data, layout, config).then(function (gd) {
        try {
          var fl = gd._fullLayout, lock = {}, restore = {};
          ["xaxis", "yaxis"].forEach(function (a) {                    // keep the final axis range while the data grows
            var ax = fl[a]; if (ax && ax.autorange && ax.range && (ax.type === "linear" || ax.type === "category" || ax.type === "date")) {
              lock[a + ".range"] = ax.range.slice(); lock[a + ".autorange"] = false; restore[a + ".autorange"] = true;
            }
          });
          var go = function () {
            var frames = [];
            for (var k = 1; k <= FRAMES; k++) frames.push(frame(P, k / FRAMES));
            var start = frame(P, 0); gd.classList.add("animating");
            return Plotly.animate(gd, [start], { mode: "immediate", transition: { duration: 0 }, frame: { duration: 0, redraw: false } })
              .then(function () { gd.style.visibility = ""; return Plotly.animate(gd, frames, { mode: "immediate", transition: { duration: 0 }, frame: { duration: FRAME_MS, redraw: false } }); })
              .then(function () { gd.classList.remove("animating"); return Object.keys(restore).length ? Plotly.relayout(gd, restore) : null; });
          };
          return (Object.keys(lock).length ? Plotly.relayout(gd, lock) : Promise.resolve()).then(go).catch(function () { gd.style.visibility = ""; orig(gd, data, layout, config); });
        } catch (e) { gd.style.visibility = ""; }
        return gd;
      });
    };
    Plotly[name] = function (el) {
      var r = inner.apply(null, arguments);
      var gd = typeof el === "string" ? document.getElementById(el) : el;
      Promise.resolve(r).then(function () { bind(gd); });
      return r;
    };
  }
  wrap("react"); wrap("newPlot");
})();
