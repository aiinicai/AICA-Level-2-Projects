/* PeerReady Tracker – offline PWA
 * Imports the plan file exported by PeerReady (schema peerready.plan.v1), keeps it on this device
 * (localStorage), lets owners update status/comments, and exports progress (peerready.progress.v1)
 * that PeerReady reads back.  No server, no account, no API credits.
 */
(() => {
  const $ = id => document.getElementById(id);
  const KEY = "peerready_plan";
  const store = {
    get() { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } },
    set(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); return true; } catch { return false; } },
    del() { try { localStorage.removeItem(KEY); } catch { /* ignore */ } },
  };
  const today = new Date().toISOString().slice(0, 10);
  let plan = null, filter = "all", owner = "";

  // ---------------------------------------------------------------- helpers
  const late = a => a.status !== "Done" && a.target_date < today;
  const fmt = d => new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  function toast(msg) { const t = $("toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 2600); }
  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  function validate(doc) {
    if (!doc || doc.schema !== "peerready.plan.v1") throw new Error("This is not a PeerReady plan file (schema peerready.plan.v1).");
    if (!Array.isArray(doc.actions) || !doc.actions.length) throw new Error("The plan has no actions.");
    for (const a of doc.actions) {
      if (!a.id || !a.action || !/^\d{4}-\d{2}-\d{2}$/.test(a.target_date || "")) throw new Error("A plan action is missing id, action or target date.");
      if (!["Open", "In progress", "Done"].includes(a.status)) a.status = "Open";
    }
    return doc;
  }

  // ---------------------------------------------------------------- calendar (.ics)
  const icsEsc = s => String(s ?? "").replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n");
  function fold(line) {                       // RFC 5545: max 75 octets per line
    const out = []; let cur = "", n = 0;
    for (const ch of line) {
      const b = new TextEncoder().encode(ch).length;
      if (n + b > (out.length ? 74 : 75)) { out.push(cur); cur = ""; n = 0; }
      cur += ch; n += b;
    }
    out.push(cur); return out.join("\r\n ");
  }
  function ics(actions) {
    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
    const L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PeerReady//Tracker//EN", "CALSCALE:GREGORIAN"];
    for (const a of actions) {
      const d = a.target_date.replace(/-/g, "");
      const next = new Date(a.target_date + "T00:00:00Z"); next.setUTCDate(next.getUTCDate() + 1);
      L.push("BEGIN:VEVENT", `UID:${plan.plan_id}-${a.id}@peerready.local`, `DTSTAMP:${stamp}`,
        `DTSTART;VALUE=DATE:${d}`, `DTEND;VALUE=DATE:${next.toISOString().slice(0, 10).replace(/-/g, "")}`,
        `SUMMARY:${icsEsc(`[${a.priority}] ${a.check_id} ${a.scope} – ${a.action}`)}`,
        `DESCRIPTION:${icsEsc(`Gap: ${a.gap}\nOwner: ${a.owner}\nPlan: ${plan.plan_id}`)}`,
        "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${icsEsc("Due in 3 days: " + a.check_id)}`, "TRIGGER:-P3D", "END:VALARM", "END:VEVENT");
    }
    L.push("END:VCALENDAR");
    return L.map(fold).join("\r\n") + "\r\n";
  }

  // ---------------------------------------------------------------- render
  function render() {
    $("start").hidden = !!plan; $("app").hidden = !plan;
    if (!plan) return;
    const A = plan.actions;
    $("planRef").textContent = `Plan ${plan.plan_id}`;
    $("firm").textContent = plan.firm_name;
    const as = plan.assessment || {};
    $("asof").textContent = `Readiness ${as.overall ?? "–"}/100 (${as.band ?? ""}) · assessed ${as.as_of ? fmt(as.as_of) : ""}`;

    const done = A.filter(a => a.status === "Done").length, prog = A.filter(a => a.status === "In progress").length;
    const pct = A.length ? Math.round((100 * done) / A.length) : 0;
    $("pct").textContent = pct + "%";
    const C = 2 * Math.PI * 52, bar = $("ringBar");
    bar.style.strokeDasharray = C; bar.style.strokeDashoffset = C * (1 - pct / 100);
    $("nDone").textContent = done; $("nProg").textContent = prog; $("nLate").textContent = A.filter(late).length;
    const highOpen = A.filter(a => a.priority === "High" && a.status !== "Done").length;
    $("band").textContent = pct === 100 ? "All actions complete" : `${A.length - done} of ${A.length} actions to go`;
    $("highNote").textContent = highOpen ? `${highOpen} high-priority action(s) still open` : "No high-priority actions open";

    const sel = $("ownerSel"), owners = [...new Set(A.map(a => a.owner))];
    if (sel.options.length !== owners.length + 1) {
      sel.replaceChildren(new Option("All owners", ""), ...owners.map(o => new Option(o.replace(" (SAMPLE)", ""), o)));
      sel.value = owner;
    }

    const show = A.filter(a => (!owner || a.owner === owner) &&
      (filter === "all" ? true : filter === "late" ? late(a) : a.status === filter));
    const tpl = $("cardTpl");
    $("list").replaceChildren(...show.map(a => {
      const n = tpl.content.firstElementChild.cloneNode(true);
      if (a.status === "Done") n.classList.add("Done");
      const pill = n.querySelector(".pill"); pill.textContent = a.priority; pill.classList.add(a.priority);
      n.querySelector(".code").textContent = `${a.check_id} · ${a.scope}`;
      const due = n.querySelector(".due"); due.textContent = `Due ${fmt(a.target_date)}`; if (late(a)) due.classList.add("late");
      n.querySelector(".text").textContent = a.action;
      n.querySelector(".gap").textContent = a.gap || "";
      const s = n.querySelector("select"), c = n.querySelector("input"), b = n.querySelector(".save");
      s.value = a.status; c.value = a.comment || "";
      n.querySelector(".meta").textContent = `${(a.owner || "").replace(" (SAMPLE)", "")}` + (a.updated_at ? ` · updated ${new Date(a.updated_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}` : "");
      b.addEventListener("click", () => {
        Object.assign(a, { status: s.value, comment: c.value.trim(), updated_at: new Date().toISOString() });
        if (!store.set(plan)) return toast("Could not save on this device");
        toast(`Saved – ${a.check_id} is ${a.status}`); render();
      });
      n.querySelector(".cal").addEventListener("click", () => download(`${a.check_id}_${a.scope}.ics`, ics([a]), "text/calendar"));
      return n;
    }));
    if (!show.length) { const p = document.createElement("p"); p.className = "fine center"; p.textContent = "No actions in this view."; $("list").append(p); }
  }

  // ---------------------------------------------------------------- actions
  function load(doc, how) {
    plan = validate(doc);
    store.set(plan); filter = "all"; owner = "";
    [...$("filters").children].forEach(x => x.classList.toggle("on", x.dataset.f === "all"));
    render(); toast(`${how}: ${plan.actions.length} actions`);
  }
  $("planFile").addEventListener("change", async e => {
    const f = e.target.files[0]; if (!f) return;
    $("startMsg").textContent = "";
    try { load(JSON.parse(await f.text()), "Plan imported"); }
    catch (err) { $("startMsg").textContent = err.message; }
    e.target.value = "";
  });
  $("sampleBtn").addEventListener("click", async () => {
    try { load(await (await fetch("sample_plan.json")).json(), "Sample plan loaded"); }
    catch (err) { $("startMsg").textContent = "Sample not available offline yet – open once while online."; }
  });
  $("exportBtn").addEventListener("click", () => {
    const out = { schema: "peerready.progress.v1", plan_id: plan.plan_id, firm_name: plan.firm_name,
                  exported_at: new Date().toISOString(), actions: plan.actions };
    download(`PeerReady_progress_${plan.plan_id}.json`, JSON.stringify(out, null, 1), "application/json");
    $("menu").hidden = true; toast("Progress exported – load it in PeerReady tab 7");
  });
  $("calAllBtn").addEventListener("click", () => {
    const open = plan.actions.filter(a => a.status !== "Done");
    download(`PeerReady_${plan.plan_id}_open_actions.ics`, ics(open), "text/calendar");
    $("menu").hidden = true;
  });
  $("replaceBtn").addEventListener("click", () => {
    if (!confirm("Remove this plan from the device and import another? Export progress first if you need it.")) return;
    store.del(); plan = null; $("menu").hidden = true; render();
  });
  $("menuBtn").addEventListener("click", () => ($("menu").hidden = !$("menu").hidden));
  $("filters").addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    filter = b.dataset.f; [...$("filters").children].forEach(x => x.classList.toggle("on", x === b)); render();
  });
  $("ownerSel").addEventListener("change", e => { owner = e.target.value; render(); });

  // install prompt (Chrome / Edge / Android)
  let deferred;
  window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); deferred = e; $("installBtn").hidden = $("installBtn0").hidden = false; });
  const install = async () => { if (!deferred) return; deferred.prompt(); deferred = null; $("installBtn").hidden = $("installBtn0").hidden = true; };
  $("installBtn").addEventListener("click", install); $("installBtn0").addEventListener("click", install);

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  try { plan = store.get() && validate(store.get()); } catch { plan = null; }
  render();
})();
