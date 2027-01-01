"use strict";
/* Motion helpers and the AI analyst avatar. Pure presentation: no numbers are computed here. */
let _aiN = 0;
function aiAvatar(size) {
  const n = ++_aiN, g = "ag" + n, h = "ah" + n;
  return `<span class="avatar ${size || ""}"><svg class="aiface" viewBox="0 0 64 64" role="img" aria-label="AI analyst">
    <defs><linearGradient id="${g}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7c3aed"/><stop offset="1" stop-color="#2379df"/></linearGradient>
    <linearGradient id="${h}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#dce8ff"/></linearGradient></defs>
    <circle cx="32" cy="32" r="32" fill="url(#${g})"/>
    <path d="M32 16V9" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><circle class="ant" cx="32" cy="7.5" r="3.4" fill="#ffd166"/>
    <rect x="12.5" y="27" width="5" height="12" rx="2.5" fill="#cfe0ff"/><rect x="46.5" y="27" width="5" height="12" rx="2.5" fill="#cfe0ff"/>
    <rect x="17" y="15.5" width="30" height="32" rx="12" fill="url(#${h})"/>
    <rect x="21" y="24" width="22" height="14" rx="7" fill="#1b2559"/>
    <circle class="eye" cx="27" cy="31" r="2.7" fill="#5eead4"/><circle class="eye" cx="37" cy="31" r="2.7" fill="#5eead4"/>
    <path d="M27 42.5q5 3.8 10 0" stroke="#2379df" stroke-width="2.4" fill="none" stroke-linecap="round"/>
    <path class="spark" d="M52 10l1.5 3.5L57 15l-3.5 1.5L52 20l-1.5-3.5L47 15l3.5-1.5z" fill="#fff"/>
    <path d="M19 52c3 4 8 6 13 6s10-2 13-6" stroke="#ffffff55" stroke-width="2" fill="none" stroke-linecap="round"/></svg></span>`;
}

/* Count a KPI value up from zero. Keeps prefix, suffix, decimals and Indian digit grouping. */
function countUp(el) {
  if (el.children.length || el.dataset.cu) return; el.dataset.cu = "1";
  const txt = el.textContent, m = txt.match(/(\d[\d,]*)(\.\d+)?/); if (!m) return;
  const target = parseFloat((m[1] + (m[2] || "")).replace(/,/g, "")); if (!isFinite(target) || target === 0) return;
  const dec = m[2] ? m[2].length - 1 : 0, comma = m[1].includes(",");
  const pre = txt.slice(0, m.index), post = txt.slice(m.index + m[0].length), t0 = performance.now(), dur = 900;
  const fmt = (x) => (comma ? x.toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec }) : x.toFixed(dec));
  const step = (now) => {
    const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    el.textContent = pre + fmt(target * e) + post;
    if (p < 1) requestAnimationFrame(step); else el.textContent = txt;
  };
  el.textContent = pre + fmt(0) + post; requestAnimationFrame(step);
}

const TAB_PATHS = {
  summary: "M4 5h7v7H4zM13 5h7v4h-7zM13 11h7v8h-7zM4 14h7v5H4z",
  cc: "M4 20V10M10 20V4M16 20v-8M22 20H2",
  gl: "M4 6h16M4 12h16M4 18h10",
  trend: "M3 17l6-6 4 4 8-8M15 7h6v6",
  forecast: "M3 12h4l3-8 4 16 3-8h4",
  fy1: "M12 3v18M17 7H9.5a3 3 0 000 6h5a3 3 0 010 6H6",
  ask: "M21 12a8 8 0 01-11.6 7.1L4 20l1-4.6A8 8 0 1121 12z",
  dq: "M9 12l2 2 4-4M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
  audit: "M9 3h6l1 2h3v16H5V5h3zM9 13l2 2 4-4",
};
function tabIcon(k) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${TAB_PATHS[k] || TAB_PATHS.gl}"/></svg>`;
}
/* Slide the highlight to the active tab in the left rail. */
let _markReady = false;
function moveMark() {
  const rail = $("#rail"), mark = $("#railmark"), on = rail && $(".tab.on", rail); if (!on) return;
  const was = mark._y, y = on.offsetTop;
  mark.style.height = on.offsetHeight + "px"; mark.style.transform = `translateY(${y}px)`;
  if (_markReady && was !== undefined && was !== y) {            // stretch the highlight while it travels, then let it spring back
    const far = Math.min(1, Math.abs(y - was) / 200);
    mark.style.setProperty("--st", (1.1 + far * 0.35).toFixed(2)); mark.classList.remove("go"); void mark.offsetWidth; mark.classList.add("go");
    rail.querySelectorAll(".tab").forEach((t) => t.classList.remove("ping")); on.classList.add("ping");
    setTimeout(() => { mark.classList.remove("go"); on.classList.remove("ping"); }, 900);
  }
  mark._y = y;
  if (!_markReady) { _markReady = true; requestAnimationFrame(() => mark.classList.add("ready")); }
}

(function motion() {
  let armed = false, timer = 0;
  let reduce = false; try { reduce = localStorage.getItem("noChartMotion") === "1"; } catch (e) {}
  const order = ["summary", "cc", "gl", "trend", "forecast", "fy1", "ask", "dq", "audit"];
  let last = null, dir = "down";
  const _load = loadTab;
  loadTab = function () {                       // eslint-disable-line no-global-assign
    armed = !reduce; const fw = $("#fabwrap"); if (fw) fw.classList.toggle("hide", ST.tab === "ask");
    if (ST.tab !== last) {                      // a real tab change: move the rail marker, replay the filter bar, set the direction
      dir = last && order.indexOf(ST.tab) < order.indexOf(last) ? "up" : "down"; last = ST.tab;
      const main = $("#main"); if (main) main.dataset.dir = dir;
      const sb = $("#side"); if (sb && !reduce) { sb.classList.remove("enter"); void sb.offsetWidth; sb.classList.add("enter"); setTimeout(() => sb.classList.remove("enter"), 1200); }
    }
    moveMark();
    return _load.apply(this, arguments);
  };
  window.addEventListener("resize", moveMark);
  new MutationObserver(() => {
    const main = $("#main"); if (!main || !armed || main.querySelector(".sk") || !main.children.length) return;
    armed = false; clearTimeout(timer);
    main.classList.remove("enter"); void main.offsetWidth; main.classList.add("enter");
    $$(".kpi .v", main).forEach(countUp);
    timer = setTimeout(() => main.classList.remove("enter"), 1900);
  }).observe(document.body, { childList: true, subtree: true });
})();

/* Heat map: cross-hair highlight on hover, and YTD totals count up once the wave has passed. */
document.addEventListener("mouseover", (e) => {
  const td = e.target.closest && e.target.closest("table.heat td.hc"); const tbl = td && td.closest("table.heat");
  tbl && tbl.querySelectorAll(".hot,.colhot").forEach((n) => n.classList.remove("hot", "colhot"));
  if (!td) { document.querySelectorAll("table.heat .hot,table.heat .colhot").forEach((n) => n.classList.remove("hot", "colhot")); return; }
  const tr = td.parentElement, idx = [...tr.children].indexOf(td);
  tr.classList.add("hot"); tbl.querySelectorAll("tbody tr").forEach((r) => { const c = r.children[idx]; if (c) c.classList.add("colhot"); });
});
document.addEventListener("mouseout", (e) => { if (e.target.closest && e.target.closest("table.heat") && !(e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest("table.heat"))) document.querySelectorAll("table.heat .hot,table.heat .colhot").forEach((n) => n.classList.remove("hot", "colhot")); });
new MutationObserver(() => { document.querySelectorAll("table.heat td.hy:not([data-cu])").forEach((el) => { const d = parseInt(getComputedStyle(el).getPropertyValue("--d")) || 0; setTimeout(() => countUp(el), d); }); }).observe(document.body, { childList: true, subtree: true });
