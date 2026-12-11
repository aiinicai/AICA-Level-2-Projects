/* CompliDesk AI - user interface (single-page app, works offline). */
(function (CD) {
  "use strict";
  const U = CD.U, L = CD.LAW, A = CD.AGENDA, D = CD.DOCS, E = CD.ENGINE, ST = CD.STORE, X = CD.EXPORT, h = U.h;
  const S = { db: null, asOn: U.today(), co: "all", fy: "all", onlyAction: true, filter: null, search: "", draft: null, result: null, installEvt: null };
  CD.APPSTATE = S;
  const $ = (id) => document.getElementById(id);

  /* ------------------------------------------------------------ persistence & feedback */
  let timer;
  function save(msg) {
    clearTimeout(timer);
    timer = setTimeout(() => ST.save(S.db), 120);
    if (msg) toast(msg);
  }
  function toast(t) {
    const el = $("toast");
    el.textContent = t;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 2600);
  }
  function pref(k, v) {
    try { if (v === undefined) return localStorage.getItem("cd-" + k); localStorage.setItem("cd-" + k, v); } catch (e) { return null; }
  }

  /* ------------------------------------------------------------ lookups */
  const company = (id) => S.db.companies.find((c) => c.id === id);
  const person = (id) => S.db.persons.find((p) => p.id === id);
  const meeting = (id) => S.db.meetings.find((m) => m.id === id);
  const position = (id) => S.db.positions.find((p) => p.id === id);
  const selCos = () => (S.co === "all" ? S.db.companies : S.db.companies.filter((c) => c.id === S.co));
  const nextId = (arr, p) => { let n = arr.length + 1; while (arr.some((x) => x.id === p + String(n).padStart(2, "0"))) n++; return p + String(n).padStart(2, "0"); };
  const companyPersons = (coId) => {
    const ids = new Set(S.db.positions.filter((p) => p.companyId === coId).map((p) => p.personId));
    const a = S.db.persons.filter((p) => ids.has(p.id)), b = S.db.persons.filter((p) => !ids.has(p.id));
    return a.concat(b);
  };
  function compute() { S.result = E.run(S.db, S.asOn); }

  /* ------------------------------------------------------------ small UI helpers */
  const GOOD = [E.S.FILED, E.S.HELD, E.S.COMPLIANT], BAD = [E.S.OVERDUE, E.S.BREACH], WARN = [E.S.RELAXED, E.S.DUE_SOON, E.S.CHECK, E.S.FILED_LATE, E.S.HELD_LATE];
  const cls = (s) => (BAD.includes(s) ? "bad" : WARN.includes(s) ? "warn" : GOOD.includes(s) ? "ok" : "na");
  const chip = (s) => h("span", { class: "chip " + cls(s) }, s);
  const btn = (label, onclick, c) => h("button", { class: "btn " + (c || ""), onclick, type: "button" }, label);
  const view = (...kids) => { const v = $("view"); v.innerHTML = ""; kids.flat().forEach((k) => k && v.appendChild(k)); window.scrollTo(0, 0); };
  const go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };
  const cell = (c) => h("td", null, c && c.nodeType ? c : c == null ? "" : String(c));
  const trow = (r, i, onRow) => h("tr", { class: onRow ? "click" : "", onclick: onRow ? (ev) => { if (!ev.target.closest("button")) onRow(i); } : null }, r.map(cell));
  const table = (head, rows, onRow) => {
    const body = rows.length ? rows.map((r, i) => trow(r, i, onRow)) : [h("tr", null, h("td", { colspan: head.length, class: "empty" }, "Nothing to show"))];
    return h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" }, h("thead", null, h("tr", null, head.map((x) => h("th", null, x)))), h("tbody", null, body)));
  };
  const card = (...k) => h("div", { class: "card" }, k);
  const fyOf = (iso) => U.fyLabel(U.fyEndFor(U.parse(iso)));

  /* ------------------------------------------------------------ modal */
  function modal(title, body, buttons) {
    const root = $("modal");
    const close = () => { root.innerHTML = ""; document.body.style.overflow = ""; };
    const bg = h("div", { class: "modal-bg", onclick: (e) => { if (e.target === bg) close(); } },
      h("div", { class: "modal", role: "dialog", "aria-label": title },
        h("header", null, title, h("button", { class: "x", onclick: close, "aria-label": "Close" }, "×")),
        h("div", { class: "body" }, body),
        h("footer", null, (buttons || []).map((b) => btn(b.label, () => b.onclick(close), b.cls)), btn("Cancel", close))));
    root.innerHTML = "";
    root.appendChild(bg);
    document.body.style.overflow = "hidden";
    return close;
  }
  function confirmBox(text, onYes, label) {
    modal("Please confirm", h("p", null, text), [{ label: label || "Yes, continue", cls: "pri danger", onclick: (close) => { close(); onYes(); } }]);
  }

  /* ------------------------------------------------------------ generic form */
  function form(fields, values, ctx) {
    values = values || {};
    const get = {};
    const el = h("div", { class: "form" });
    fields.forEach((f) => {
      const v = values[f.k] !== undefined ? values[f.k] : f.def;
      const id = "f_" + f.k + "_" + Math.random().toString(36).slice(2, 7);
      let input;
      if (f.type === "check") {
        input = h("input", { type: "checkbox", id, checked: !!v });
        el.appendChild(h("div", { class: "f chk" + (f.wide ? " wide" : "") }, input, h("label", { for: id }, f.label)));
        get[f.k] = () => input.checked;
        return;
      }
      if (f.type === "select") {
        input = h("select", { id }, (f.options || []).map((o) => { const [val, lab] = Array.isArray(o) ? o : [o, o]; return h("option", { value: val, selected: String(val) === String(v == null ? "" : v) }, lab); }));
        get[f.k] = () => input.value;
      } else if (f.type === "textarea") {
        input = h("textarea", { id }, v == null ? "" : String(v));
        get[f.k] = () => input.value;
      } else if (f.type === "person") {
        const ps = ctx && ctx.coId ? companyPersons(ctx.coId) : S.db.persons;
        input = h("select", { id }, h("option", { value: "" }, "- select -"), ps.map((p) => h("option", { value: p.id, selected: p.id === v }, p.name + (p.din ? " (DIN " + p.din + ")" : ""))));
        get[f.k] = () => input.value;
      } else if (f.type === "persons" || f.type === "statutes") {
        const sel = new Set(v || []);
        const boxes = [];
        input = h("div", { class: "multi", id });
        if (f.type === "persons") {
          (ctx && ctx.coId ? companyPersons(ctx.coId) : S.db.persons).forEach((p) => { const b = h("input", { type: "checkbox", value: p.id, checked: sel.has(p.id) }); boxes.push(b); input.appendChild(h("label", null, b, p.name)); });
        } else {
          let grp = "";
          L.STATUTES.forEach((s) => {
            if (s.group !== grp) { grp = s.group; input.appendChild(h("div", { class: "grp" }, grp)); }
            const b = h("input", { type: "checkbox", value: s.id, checked: sel.has(s.id) }); boxes.push(b); input.appendChild(h("label", null, b, s.label));
          });
        }
        get[f.k] = () => boxes.filter((b) => b.checked).map((b) => b.value);
      } else {
        input = h("input", { id, type: f.type === "number" ? "number" : f.type === "date" ? "date" : "text", value: v == null ? "" : v, step: f.type === "number" ? "any" : null, placeholder: f.ph || null });
        get[f.k] = () => (f.type === "number" ? (input.value === "" ? "" : Number(input.value)) : input.value.trim());
      }
      el.appendChild(h("div", { class: "f" + (f.wide || f.type === "textarea" || f.type === "persons" || f.type === "statutes" ? " wide" : "") }, h("label", { for: id }, f.label), input, f.help ? h("span", { class: "muted small" }, f.help) : null));
    });
    return { el, read: () => { const o = {}; Object.keys(get).forEach((k) => (o[k] = get[k]())); return o; } };
  }

  /* ------------------------------------------------------------ header & navigation */
  const NAV = [["dash", "▦", "Dashboard"], ["companies", "🏢", "Companies"], ["people", "👥", "Directors & KMP"], ["meetings", "🗓", "Meetings & minutes"], ["report", "📄", "Board's report"], ["history", "🗂", "Works history"], ["rules", "⚖", "Rule book"], ["settings", "⚙", "Settings"]];
  const BOTTOM = [["dash", "▦", "Home"], ["companies", "🏢", "Companies"], ["meetings", "🗓", "Meetings"], ["report", "📄", "Report"], ["more", "☰", "More"]];
  function fillNav(r) {
    const side = $("side");
    side.innerHTML = "";
    NAV.forEach(([k, ic, lab], i) => {
      if (i === 6) side.appendChild(h("div", { class: "sep" }));
      side.appendChild(h("a", { href: "#/" + k, class: r === k ? "on" : "" }, h("span", { class: "ic" }, ic), lab));
    });
    const b = $("bottom");
    b.innerHTML = "";
    BOTTOM.forEach(([k, ic, lab]) => b.appendChild(h("a", { href: "#/" + k, class: r === k || (k === "more" && ["people", "history", "rules", "settings"].includes(r)) ? "on" : "" }, h("span", { class: "ic" }, ic), lab)));
  }
  function fyOptions() {
    let first = U.fyEndFor(S.asOn);
    S.db.companies.forEach((c) => { const f = c.firstFyEnd && U.parse(c.firstFyEnd); if (f && f < first) first = f; });
    const last = U.date(U.fyEndFor(S.asOn).getUTCFullYear() + 1, 3, 31);
    const out = [];
    for (let y = last.getUTCFullYear(); y >= Math.max(first.getUTCFullYear(), last.getUTCFullYear() - 10); y--) out.push(U.fyLabel(U.date(y, 3, 31)));
    return out;
  }
  function fillHeader() {
    const cs = $("coSel");
    cs.innerHTML = "";
    cs.appendChild(h("option", { value: "all" }, "All companies (" + S.db.companies.length + ")"));
    S.db.companies.forEach((c) => cs.appendChild(h("option", { value: c.id, selected: c.id === S.co }, c.name)));
    if (S.co !== "all" && !company(S.co)) S.co = "all";
    cs.value = S.co;
    const fs = $("fySel");
    fs.innerHTML = "";
    fs.appendChild(h("option", { value: "all" }, "All years"));
    fyOptions().forEach((f) => fs.appendChild(h("option", { value: f }, "FY " + f)));
    fs.value = S.fy;
    $("asOn").value = U.iso(S.asOn);
  }

  /* ------------------------------------------------------------ router */
  function render() {
    const parts = (location.hash || "#/dash").replace(/^#\/?/, "").split("/");
    const r = parts[0] || "dash";
    fillNav(r);
    compute();
    const V = { dash: viewDash, companies: viewCompanies, company: () => viewCompany(parts[1], parts[2] || "overview"), people: viewPeople, meetings: viewMeetings, meeting: () => viewMeeting(parts[1]), doc: viewDoc, report: viewReport, history: viewHistory, rules: viewRules, settings: viewSettings, more: viewMore };
    try { (V[r] || viewDash)(); } catch (e) { console.error(e); view(card(h("b", null, "Something went wrong: "), String(e.message || e))); }
  }

  /* ------------------------------------------------------------ marking items as filed */
  function fyRecord(coId, fyEnd, create) {
    let r = S.db.fyRecords.find((x) => x.companyId === coId && x.fyEnd === fyEnd);
    if (!r && create) { r = { id: nextId(S.db.fyRecords, "F"), companyId: coId, fyEnd }; S.db.fyRecords.push(r); }
    return r;
  }
  function actionFor(it) {
    const ref = it.ref;
    if (!ref) return null;
    if (ref.table === "fyRecords" && ref.field === "auditorAppointedAtAgm")
      return btn("Record", () => modal("Auditor appointed at AGM? - " + it.company + " FY " + it.fy, h("p", null, "Was the statutory auditor appointed or re-appointed at this AGM?"), [
        { label: "Yes", cls: "pri", onclick: (c) => { fyRecord(ref.companyId, ref.fyEnd, true).auditorAppointedAtAgm = true; c(); save("Recorded"); render(); } },
        { label: "No", onclick: (c) => { fyRecord(ref.companyId, ref.fyEnd, true).auditorAppointedAtAgm = false; c(); save("Recorded"); render(); } }]), "sm");
    if (ref.table === "fyRecords" || ref.field || ref.filedKey) {
      const label = ref.field === "agmDate" ? "Record AGM" : ref.field === "minutesSigned" ? "Mark signed" : "Mark filed";
      return btn(label, () => askDate(label + " - " + it.compliance, (d) => {
        if (ref.table === "fyRecords") fyRecord(ref.companyId, ref.fyEnd, true)[ref.field] = d;
        else if (ref.table === "meetings") { const m = meeting(ref.id); if (ref.field) m[ref.field] = d; else (m.filed = m.filed || {})[ref.filedKey] = d; }
        else if (ref.table === "positions") { const p = position(ref.id); (p.filed = p.filed || {})[ref.filedKey] = d; }
        ST.logWork(S.db, { companyId: it.companyId, what: label + ": " + it.compliance + " (" + it.fy + ") on " + U.fmt(d) });
        save("Saved");
        render();
      }), "sm");
    }
    if (ref.table === "meetings") return btn("Open", () => go("#/meeting/" + ref.id), "sm");
    if (ref.table === "positions") return btn("Open", () => go("#/company/" + it.companyId + "/directors"), "sm");
    return null;
  }
  function askDate(title, cb) {
    const f = form([{ k: "d", label: "Date", type: "date", def: U.iso(S.asOn) }]);
    modal(title, f.el, [{ label: "Save", cls: "pri", onclick: (close) => { const v = f.read().d; if (!v) return toast("Enter a date"); close(); cb(v); } }]);
  }

  /* ------------------------------------------------------------ DASHBOARD */
  function viewDash() {
    const cos = new Set(selCos().map((c) => c.id));
    let items = S.result.items.filter((i) => cos.has(i.companyId) && E.inFy(i, S.fy));
    const s = E.summary(items);
    const flagged = Object.keys(S.result.flagged).filter((n) => selCos().some((c) => c.name === n));
    const tile = (n, lab, c, f) => h("div", { class: "tile " + c + (S.filter === f ? " on" : ""), onclick: () => { S.filter = S.filter === f ? null : f; S.onlyAction = !!S.filter || S.onlyAction; render(); }, title: "Filter" }, h("b", null, n), h("span", null, lab));
    const order = { [E.S.OVERDUE]: 0, [E.S.BREACH]: 1, [E.S.RELAXED]: 2, [E.S.DUE_SOON]: 3, [E.S.CHECK]: 4 };
    if (S.filter) items = items.filter((i) => (S.filter === "fee" ? i.status === E.S.OVERDUE && i.addlFee > 0 : S.filter === "dq" ? flagged.includes(i.company) && ["AOC-4", "MGT-7"].includes(i.key) : i.status === S.filter));
    else if (S.onlyAction) items = items.filter((i) => E.ACTION.includes(i.status));
    if (S.search) { const q = S.search.toLowerCase(); items = items.filter((i) => (i.company + " " + i.compliance + " " + i.form + " " + i.note).toLowerCase().includes(q)); }
    items.sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9) || (a.due || 0) - (b.due || 0));
    const search = h("input", { type: "text", placeholder: "Search...", value: S.search, class: "", style: "border:1px solid #cfd7e3;border-radius:7px;padding:6px 9px;min-width:140px", oninput: (e) => { S.search = e.target.value; clearTimeout(search._t); search._t = setTimeout(render, 350); } });
    const only = h("input", { type: "checkbox", id: "onlyAct", checked: S.onlyAction && !S.filter, onchange: (e) => { S.onlyAction = e.target.checked; S.filter = null; render(); } });
    const dirs = S.result.directors.filter((f) => S.db.positions.some((p) => p.personId === f.personId && cos.has(p.companyId)) && (!S.onlyAction || E.ACTION.includes(f.status)));
    view(
      h("h1", null, "Compliance dashboard"),
      h("p", { class: "sub" }, "Status as on " + U.fmt(S.asOn) + " · " + (S.co === "all" ? "all companies" : company(S.co).name) + " · " + (S.fy === "all" ? "all years" : "FY " + S.fy)),
      S.db.demo ? h("div", { class: "banner" }, "You are viewing fictitious demo data. To start with your own clients: Settings → Clear all data.") : null,
      h("div", { class: "tiles" }, tile(s[E.S.OVERDUE], "Overdue", "bad", E.S.OVERDUE), tile(s[E.S.RELAXED], "Within MCA relaxation", "warn", E.S.RELAXED), tile(s[E.S.DUE_SOON], "Due in 30 days", "warn", E.S.DUE_SOON), tile(s[E.S.BREACH], "Non-compliant", "bad", E.S.BREACH), tile("₹" + U.inr(s.fee), "Additional fee running", "navy", "fee"), tile(flagged.length, "Companies with s.164(2) risk", "bad", "dq")),
      h("div", { class: "row", style: "margin-bottom:10px" }, h("label", { class: "row small", for: "onlyAct" }, only, "Only items needing action"), S.filter ? btn("Clear filter: " + S.filter, () => { S.filter = null; render(); }, "sm") : null, h("span", { class: "spacer" }), search,
        btn("⬇ Excel", () => { X.download(X.calendar({ items: S.result.items.filter((i) => cos.has(i.companyId) && E.inFy(i, S.fy)), directors: S.result.directors, flagged: S.result.flagged }, S.asOn, S.db.settings.firmName), "Compliance_Calendar_" + U.fmt(S.asOn) + ".xlsx", X.MIME.xlsx); ST.logWork(S.db, { companyId: S.co, what: "Exported compliance calendar to Excel" }); save(); }, "pri")),
      h("div", { class: "wide-only" }, table(["Status", "Company", "FY / period", "Compliance", "Form", "Due", "Late", "Est. fee (₹)", "Provision / remarks", ""], items.map((i) => [chip(i.status), i.company, h("span", { class: "nowrap" }, i.fy), i.compliance, h("span", { class: "nowrap" }, i.form), h("span", { class: "nowrap" }, U.fmt(i.due)), i.daysLate || "", i.addlFee ? U.inr(i.addlFee) : "", h("span", { class: "small" }, h("b", null, i.provision), h("br"), i.note), actionFor(i)]))),
      h("div", { class: "items" }, items.length ? items.map((i) => h("div", { class: "item " + cls(i.status) }, h("div", { class: "row" }, chip(i.status), h("span", { class: "spacer" }), actionFor(i)), h("div", { class: "t" }, i.compliance + (i.form !== "-" ? " (" + i.form + ")" : "")), h("div", { class: "m" }, i.company + " · " + i.fy + (i.due ? " · due " + U.fmt(i.due) : "") + (i.addlFee ? " · fee ₹" + U.inr(i.addlFee) : "")), h("div", { class: "m" }, i.note))) : h("div", { class: "empty" }, "Nothing pending here.")),
      h("h2", null, "Director checks - DIR-3 KYC, DIR-8, s.165 limits, s.164(2)"),
      table(["Status", "Director", "DIN", "Check", "Detail"], dirs.map((f) => [chip(f.status), f.director, f.din, f.check, h("span", { class: "small" }, f.detail)])),
      h("p", { class: "foot" }, "Law as on " + L.AS_ON + ". " + L.FEE_NOTE + " Data stays on this device. Review every output before advising a client.")
    );
  }

  /* ------------------------------------------------------------ COMPANIES */
  const CO_FIELDS = [
    { k: "name", label: "Company name", type: "text", wide: true }, { k: "cin", label: "CIN", type: "text" },
    { k: "category", label: "Category", type: "select", options: ["Private", "Public", "OPC"], def: "Private" },
    { k: "incorporationDate", label: "Date of incorporation", type: "date" }, { k: "firstFyEnd", label: "First financial year ended on", type: "date" },
    { k: "nominalCapital", label: "Authorised (nominal) capital ₹", type: "number" }, { k: "paidUpCapital", label: "Paid-up capital ₹", type: "number" },
    { k: "turnover", label: "Turnover (last FY) ₹", type: "number" }, { k: "members", label: "Number of members", type: "number" },
    { k: "small", label: "Small company (s.2(85))", type: "check" }, { k: "oneDirector", label: "OPC with only one director", type: "check" },
    { k: "dormant", label: "Dormant company (s.455)", type: "check" }, { k: "startup", label: "Start-up private company", type: "check" },
    { k: "listed", label: "Listed company", type: "check" }, { k: "msme", label: "MSME dues over 45 days (MSME-1)", type: "check" },
    { k: "dpt3", label: "DPT-3 applicable", type: "check", def: true },
    { k: "registeredOffice", label: "Registered office", type: "text", wide: true }, { k: "email", label: "E-mail", type: "text" }, { k: "website", label: "Website", type: "text" },
  ];
  function editCompany(c) {
    const f = form(CO_FIELDS, c || { category: "Private", dpt3: true });
    modal(c ? "Edit company" : "Add company", f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.name || !v.firstFyEnd) return toast("Company name and first financial year end are required");
      if (c) Object.assign(c, v);
      else { c = Object.assign({ id: nextId(S.db.companies, "C") }, v); S.db.companies.push(c); }
      ST.logWork(S.db, { companyId: c.id, what: "Company master saved" });
      close(); save("Company saved"); fillHeader(); go("#/company/" + c.id);
    } }]);
  }
  function viewCompanies() {
    const pend = (id) => S.result.items.filter((i) => i.companyId === id && E.ACTION.includes(i.status)).length;
    view(
      h("div", { class: "row" }, h("h1", null, "Companies"), h("span", { class: "spacer" }), btn("+ Add company", () => editCompany(null), "pri")),
      h("p", { class: "sub" }, "Client companies, their filings by year, directors & KMP, meetings and previous works."),
      table(["Company", "CIN", "Category", "Incorporated", "Pending items"], S.db.companies.map((c) => [h("b", null, c.name), c.cin, c.category + (c.small ? " · small" : ""), U.fmt(c.incorporationDate), pend(c.id) ? h("span", { class: "chip bad" }, pend(c.id)) : h("span", { class: "chip ok" }, "0")]), (i) => go("#/company/" + S.db.companies[i].id))
    );
  }

  const FY_FIELDS = [
    { k: "fyEnd", label: "Financial year ended on", type: "date" }, { k: "agmDate", label: "AGM held on", type: "date" },
    { k: "agmExtMonths", label: "ROC extension of AGM (months, max 3)", type: "number" },
    { k: "auditorAppointedAtAgm", label: "Auditor appointed / re-appointed at this AGM", type: "select", options: [["", "Not recorded"], ["yes", "Yes"], ["no", "No"]] },
    { k: "aoc4Filed", label: "AOC-4 filed on", type: "date" }, { k: "mgt7Filed", label: "MGT-7 / 7A filed on", type: "date" },
    { k: "adt1Filed", label: "ADT-1 filed on", type: "date" }, { k: "dpt3Filed", label: "DPT-3 filed on", type: "date" },
    { k: "msme1H1Filed", label: "MSME-1 Apr-Sep filed on", type: "date" }, { k: "msme1H2Filed", label: "MSME-1 Oct-Mar filed on", type: "date" },
  ];
  function editFy(c, r) {
    const vals = Object.assign({}, r || { fyEnd: U.iso(U.date(U.fyEndFor(S.asOn).getUTCFullYear() - 1, 3, 31)) });
    vals.auditorAppointedAtAgm = vals.auditorAppointedAtAgm === true ? "yes" : vals.auditorAppointedAtAgm === false ? "no" : "";
    const f = form(FY_FIELDS, vals);
    modal((r ? "Edit" : "Add") + " financial year - " + c.name, f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.fyEnd) return toast("Financial year end is required");
      v.auditorAppointedAtAgm = v.auditorAppointedAtAgm === "yes" ? true : v.auditorAppointedAtAgm === "no" ? false : "";
      v.agmExtMonths = +v.agmExtMonths || 0;
      const rec = r || fyRecord(c.id, v.fyEnd, true);
      Object.assign(rec, v);
      ST.logWork(S.db, { companyId: c.id, what: "Filing record for FY " + U.fyLabel(v.fyEnd) + " updated" });
      close(); save("Saved"); render();
    } }]);
  }

  function viewCompany(id, tab) {
    const c = company(id);
    if (!c) return go("#/companies");
    const tabs = [["overview", "Overview"], ["filings", "Filings by year"], ["directors", "Directors & KMP"], ["meetings", "Meetings"], ["works", "Previous works"]];
    const items = S.result.items.filter((i) => i.companyId === id);
    const pend = items.filter((i) => E.ACTION.includes(i.status));
    const body = [];
    if (tab === "overview") {
      body.push(h("div", { class: "tiles", style: "grid-template-columns:repeat(4,minmax(0,1fr))" },
        ["Overdue", "Non-compliant", "Due within 30 days", "Within MCA relaxation"].map((st) => h("div", { class: "tile " + (BAD.includes(st) ? "bad" : "warn"), onclick: () => { S.co = id; S.filter = st; go("#/dash"); } }, h("b", null, items.filter((i) => i.status === st).length), h("span", null, st)))));
      body.push(card(h("div", { class: "row" }, h("b", null, "Company master"), h("span", { class: "spacer" }), btn("Edit", () => editCompany(c), "sm"), btn("Delete", () => confirmBox("Delete " + c.name + " and all its records (filings, meetings, positions, documents)?", () => {
        ["fyRecords", "meetings", "positions", "docs"].forEach((t) => (S.db[t] = S.db[t].filter((x) => x.companyId !== id)));
        S.db.companies = S.db.companies.filter((x) => x.id !== id);
        if (S.co === id) S.co = "all";
        save("Company deleted"); fillHeader(); go("#/companies");
      }, "Delete"), "sm danger")),
        table(["Field", "Value"], [["CIN", c.cin], ["Category", c.category + (c.small ? " (small company)" : "") + (c.oneDirector ? " (one director)" : "") + (c.listed ? " (listed)" : "")], ["Incorporated", U.fmt(c.incorporationDate)], ["First FY ended", U.fmt(c.firstFyEnd)], ["Authorised capital", "₹" + U.inr(c.nominalCapital)], ["Paid-up capital", "₹" + U.inr(c.paidUpCapital)], ["Registered office", c.registeredOffice], ["Board's report format", D.reportMode(c) === "abridged" ? "Abridged - Rule 8A" : "Full - s.134(3) and Rule 8"]])));
      body.push(h("h2", null, "Items needing action (" + pend.length + ")"), table(["Status", "FY", "Compliance", "Due", ""], pend.map((i) => [chip(i.status), i.fy, i.compliance, U.fmt(i.due), actionFor(i)])));
    }
    if (tab === "filings") {
      const recs = S.db.fyRecords.filter((r) => r.companyId === id).sort((a, b) => (a.fyEnd < b.fyEnd ? 1 : -1));
      const yn = (v) => (v === true ? "Yes" : v === false ? "No" : "-");
      body.push(h("div", { class: "row" }, h("span", { class: "sub" }, "Dates of AGM and annual filings for each financial year. Due dates and statuses are worked out on the dashboard."), h("span", { class: "spacer" }), btn("+ Add financial year", () => editFy(c, null), "pri")));
      body.push(table(["FY", "AGM", "Auditor at AGM", "AOC-4", "MGT-7/7A", "ADT-1", "DPT-3", "MSME-1 H1", "MSME-1 H2", ""], recs.map((r) => [h("b", null, U.fyLabel(r.fyEnd)), U.fmt(r.agmDate) || "-", yn(r.auditorAppointedAtAgm), U.fmt(r.aoc4Filed), U.fmt(r.mgt7Filed), U.fmt(r.adt1Filed), U.fmt(r.dpt3Filed), U.fmt(r.msme1H1Filed), U.fmt(r.msme1H2Filed), btn("Edit", () => editFy(c, r), "sm")]), (i) => editFy(c, recs[i])));
    }
    if (tab === "directors") body.push(...directorsTab(c));
    if (tab === "meetings") {
      const ms = S.db.meetings.filter((m) => m.companyId === id && (S.fy === "all" || fyOf(m.date) === S.fy)).sort((a, b) => (a.date < b.date ? 1 : -1));
      body.push(h("div", { class: "row" }, h("span", { class: "sub" }, S.fy === "all" ? "All years" : "FY " + S.fy), h("span", { class: "spacer" }), btn("+ New meeting", () => editMeeting(null, id), "pri")));
      body.push(meetingTable(ms));
    }
    if (tab === "works") {
      const docs = S.db.docs.filter((d) => d.companyId === id).sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1));
      body.push(h("p", { class: "sub" }, "Everything prepared for this company is kept here, year by year, so last year's work can be reopened and reused."));
      body.push(docsTable(docs));
      const byFy = {};
      S.db.meetings.filter((m) => m.companyId === id).forEach((m) => { const f = fyOf(m.date); byFy[f] = byFy[f] || { BM: 0, AGM: 0, EGM: 0 }; byFy[f][m.type]++; });
      body.push(h("h2", null, "Meetings held, year by year"), table(["FY", "Board meetings", "AGM", "EGM"], Object.keys(byFy).sort().reverse().map((f) => [f, byFy[f].BM, byFy[f].AGM, byFy[f].EGM])));
      body.push(h("h2", null, "Work log"), table(["When", "What"], S.db.log.filter((l) => l.companyId === id).slice(0, 60).map((l) => [new Date(l.at).toLocaleString("en-IN"), l.what])));
    }
    view(h("h1", null, c.name), h("p", { class: "sub" }, (c.cin || "") + " · " + c.category + (c.small ? " · small company" : "")),
      h("div", { class: "tabs" }, tabs.map(([k, lab]) => h("button", { class: tab === k ? "on" : "", onclick: () => go("#/company/" + id + "/" + k) }, lab))), body);
  }

  /* ------------------------------------------------------------ DIRECTORS & KMP (per company) */
  function directorsTab(c) {
    const on = U.iso(S.asOn);
    const ps = S.db.positions.filter((p) => p.companyId === c.id).sort((a, b) => (!!a.ceasedOn - !!b.ceasedOn) || (a.appointedOn < b.appointedOn ? -1 : 1));
    const rows = ps.map((p) => {
      const pr = person(p.personId) || {};
      const hist = (p.history || []).map((x) => U.fmt(x.date) + ": " + x.from + " → " + x.to).join("; ");
      return [h("b", null, pr.name || "?"), pr.din || "-", h("span", null, D.designationOn(p, on), hist ? h("div", { class: "muted small" }, hist) : null), p.category || "", U.fmt(p.appointedOn), p.ceasedOn ? h("span", null, U.fmt(p.ceasedOn), h("div", { class: "muted small" }, p.ceaseReason || "")) : h("span", { class: "chip ok" }, "In office"),
        (p.dir2 ? "DIR-2 ✓ " : "DIR-2 ✗ ") + (p.dir8 ? "DIR-8 ✓" : "DIR-8 ✗"),
        h("div", { class: "row" }, p.ceasedOn ? null : btn("Change role", () => changeRole(c, p), "sm"), p.ceasedOn ? null : btn("Cessation", () => ceasePos(c, p), "sm"), btn("Edit", () => appointPos(c, p), "sm"), btn("Delete", () => confirmBox("Delete this position record (no history kept)?", () => { S.db.positions = S.db.positions.filter((x) => x.id !== p.id); save("Deleted"); render(); }, "Delete"), "sm danger"))];
    });
    const comp = S.result.items.filter((i) => i.companyId === c.id && ["S149", "S203", "DIR-12", "MR-1", "S161", "DIR-2"].includes(i.key));
    return [
      h("div", { class: "row" }, h("span", { class: "sub" }, "Register of directors and KMP with appointments, changes in designation and cessations. Each event creates its DIR-12 / MR-1 tracking."), h("span", { class: "spacer" }), btn("+ Appoint director / KMP", () => appointPos(c, null), "pri")),
      table(["Name", "DIN", "Designation", "Category", "Appointed", "Status", "Consents", ""], rows),
      h("h2", null, "Board composition, KMP and event filings"),
      table(["Status", "Check", "Due", "Remarks", ""], comp.map((i) => [chip(i.status), i.compliance, U.fmt(i.due), h("span", { class: "small" }, i.note, h("br"), h("i", null, i.provision)), actionFor(i)])),
    ];
  }
  function bmChoices(c) {
    return [["", "- do not add to a meeting -"]].concat(S.db.meetings.filter((m) => m.companyId === c.id && m.type === "BM").sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 12).map((m) => [m.id, "Board meeting " + U.fmt(m.date)]));
  }
  function addToMeeting(mid, itemId, params) {
    const m = mid && meeting(mid);
    if (!m) return;
    m.agenda = m.agenda || [];
    m.agenda.push({ itemId, params });
  }
  function appointPos(c, p) {
    const fields = [
      { k: "personId", label: "Existing person", type: "person" },
      { k: "newName", label: "...or new person: name", type: "text" }, { k: "newDin", label: "New person: DIN (blank for KMP without DIN)", type: "text" },
      { k: "designation", label: "Designation", type: "select", options: L.DESIGNATIONS, def: "Director" },
      { k: "category", label: "Category", type: "select", options: ["", "Promoter", "Executive", "Non-executive", "Independent", "Nominee"] },
      { k: "appointedOn", label: "Date of appointment", type: "date" },
      { k: "dir2", label: "Consent in DIR-2 received", type: "check" }, { k: "dir8", label: "DIR-8 received", type: "check" },
    ];
    if (!p) fields.push({ k: "meeting", label: "Also add the appointment resolution to the agenda of", type: "select", options: bmChoices(c), wide: true });
    const f = form(fields, p || { designation: "Additional Director", dir2: true, dir8: true, appointedOn: U.iso(S.asOn) }, { coId: c.id });
    modal(p ? "Edit position" : "Appoint director / KMP - " + c.name, f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      let pid = v.personId;
      if (!pid && v.newName) { pid = nextId(S.db.persons, "D"); S.db.persons.push({ id: pid, name: v.newName, din: v.newDin, resident: true }); }
      if (!pid) return toast("Choose a person or enter a new name");
      if (!v.appointedOn) return toast("Enter the date of appointment");
      const rec = p || { id: nextId(S.db.positions, "P"), companyId: c.id, history: [], filed: {} };
      Object.assign(rec, { personId: pid, designation: v.designation, category: v.category, appointedOn: v.appointedOn, dir2: v.dir2, dir8: v.dir8 });
      if (!p) S.db.positions.push(rec);
      if (v.meeting) addToMeeting(v.meeting, L.isDirector(v.designation) ? "bm_additional_director" : "bm_kmp_appoint", L.isDirector(v.designation) ? { person: pid, category: v.category === "Independent" ? "Independent" : v.category === "Executive" ? "Executive" : "Non-executive" } : { person: pid, designation: v.designation, effective: v.appointedOn });
      ST.logWork(S.db, { companyId: c.id, what: (p ? "Position edited: " : "Appointed ") + (person(pid) || {}).name + " as " + v.designation + " from " + U.fmt(v.appointedOn) });
      close(); save("Saved"); render();
    } }]);
  }
  function changeRole(c, p) {
    const cur = D.designationOn(p, U.iso(S.asOn));
    const f = form([{ k: "date", label: "Effective date", type: "date", def: U.iso(S.asOn) }, { k: "to", label: "New designation (currently " + cur + ")", type: "select", options: L.DESIGNATIONS.filter((d) => d !== cur), def: cur === "Additional Director" ? "Director" : "Managing Director" }, { k: "note", label: "Note (e.g. regularised at AGM)", type: "text" }, { k: "meeting", label: "Also add the resolution to the agenda of", type: "select", options: bmChoices(c), wide: true }]);
    modal("Change in designation - " + (person(p.personId) || {}).name, f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.date) return toast("Enter the effective date");
      p.history = p.history || [];
      p.history.push({ date: v.date, from: cur, to: v.to, note: v.note });
      p.history.sort((a, b) => (a.date < b.date ? -1 : 1));
      p.designation = p.history[p.history.length - 1].to;
      if (v.meeting) addToMeeting(v.meeting, "bm_designation_change", { person: p.personId, from: cur, to: v.to, effective: v.date, years: 5 });
      ST.logWork(S.db, { companyId: c.id, what: "Designation of " + (person(p.personId) || {}).name + " changed from " + cur + " to " + v.to + " w.e.f. " + U.fmt(v.date) });
      close(); save("Change recorded - DIR-12 tracking added"); render();
    } }]);
  }
  function ceasePos(c, p) {
    const f = form([{ k: "ceasedOn", label: "Date of cessation", type: "date", def: U.iso(S.asOn) }, { k: "ceaseReason", label: "Reason", type: "select", options: L.CESSATION_REASONS }, { k: "letterDate", label: "Date of resignation letter (if resignation)", type: "date" }, { k: "meeting", label: "Also note the resignation at", type: "select", options: bmChoices(c), wide: true }]);
    modal("Cessation - " + (person(p.personId) || {}).name, f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.ceasedOn) return toast("Enter the date");
      p.ceasedOn = v.ceasedOn; p.ceaseReason = v.ceaseReason;
      if (v.meeting && /Resignation/.test(v.ceaseReason)) addToMeeting(v.meeting, "bm_director_resignation", { person: p.personId, letterDate: v.letterDate, effective: v.ceasedOn });
      ST.logWork(S.db, { companyId: c.id, what: "Cessation of " + (person(p.personId) || {}).name + " w.e.f. " + U.fmt(v.ceasedOn) + " (" + v.ceaseReason + ")" });
      close(); save("Cessation recorded - DIR-12 tracking added"); render();
    } }]);
  }

  /* ------------------------------------------------------------ PEOPLE (all directors and KMP) */
  function editPerson(p) {
    const vals = Object.assign({}, p || { resident: true });
    vals.others = (vals.otherDirectorships || []).map((o) => o.name + " | " + (o.type || "Private")).join("\n");
    const f = form([
      { k: "name", label: "Full name", type: "text" }, { k: "din", label: "DIN", type: "text" }, { k: "pan", label: "PAN (kept on this device only)", type: "text" },
      { k: "email", label: "E-mail", type: "text" }, { k: "mobile", label: "Mobile", type: "text" }, { k: "kycLastDate", label: "Last DIR-3 KYC filed on", type: "date" },
      { k: "resident", label: "Resident in India (182 days, s.149(3))", type: "check" }, { k: "woman", label: "Woman director (s.149(1) proviso)", type: "check" },
      { k: "others", label: "Other directorships outside CompliDesk - one per line: Company name | Public / Private / Private (holding/subsidiary of public) / Dormant", type: "textarea" },
    ], vals);
    modal(p ? "Edit person" : "Add director / KMP", f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.name) return toast("Name is required");
      v.otherDirectorships = v.others.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const [n, t] = l.split("|").map((x) => x.trim()); return { name: n, type: t || "Private" }; });
      delete v.others;
      if (p) Object.assign(p, v); else S.db.persons.push(Object.assign({ id: nextId(S.db.persons, "D") }, v));
      close(); save("Saved"); render();
    } }]);
  }
  function viewPeople() {
    const cos = new Set(selCos().map((c) => c.id));
    const list = S.db.persons.filter((p) => S.co === "all" || S.db.positions.some((x) => x.personId === p.id && cos.has(x.companyId)));
    const kyc = (p) => S.result.directors.find((f) => f.personId === p.id && f.check === "DIR-3 KYC");
    view(
      h("div", { class: "row" }, h("h1", null, "Directors & KMP"), h("span", { class: "spacer" }), btn("+ Add person", () => editPerson(null), "pri")),
      h("p", { class: "sub" }, "One record per person across all companies. Appoint, change role or record cessation from the company's Directors & KMP tab."),
      table(["Name", "DIN", "DIR-3 KYC", "Positions", ""], list.map((p) => {
        const k = kyc(p);
        const pos = S.db.positions.filter((x) => x.personId === p.id).map((x) => h("span", { class: "tag" }, ((company(x.companyId) || {}).name || "?").replace(/ (Private )?Limited$/, "") + ": " + D.designationOn(x, U.iso(S.asOn)) + (x.ceasedOn ? " (ceased)" : "")));
        return [h("b", null, p.name), p.din || "-", k ? h("span", null, chip(k.status), h("div", { class: "muted small" }, k.detail)) : "-", h("div", null, pos), h("div", { class: "row" }, btn("Edit", () => editPerson(p), "sm"), btn("Delete", () => {
          if (S.db.positions.some((x) => x.personId === p.id)) return toast("Remove this person's positions first");
          confirmBox("Delete " + p.name + "?", () => { S.db.persons = S.db.persons.filter((x) => x.id !== p.id); save("Deleted"); render(); }, "Delete");
        }, "sm danger"))];
      }))
    );
  }

  /* ------------------------------------------------------------ MEETINGS */
  function meetingTable(ms) {
    return table(["Date", "Company", "Meeting", "Agenda", "Minutes", "Pending filings"], ms.map((m) => {
      const pend = S.result.items.filter((i) => i.ref && i.ref.table === "meetings" && i.ref.id === m.id && E.ACTION.includes(i.status) && i.key !== "MIN").length;
      const minIt = S.result.items.find((i) => i.ref && i.ref.id === m.id && i.key === "MIN");
      return [h("b", { class: "nowrap" }, U.fmt(m.date)), (company(m.companyId) || {}).name, (m.type === "BM" ? "Board meeting" : m.type) + (m.number ? " #" + m.number : ""), (m.agenda || []).length + " item(s)", m.minutesSigned ? h("span", { class: "chip ok" }, "Signed " + U.fmt(m.minutesSigned)) : minIt ? chip(minIt.status) : h("span", { class: "chip na" }, "-"), pend ? h("span", { class: "chip bad" }, pend) : ""];
    }), (i) => go("#/meeting/" + ms[i].id));
  }
  function viewMeetings() {
    const cos = new Set(selCos().map((c) => c.id));
    const ms = S.db.meetings.filter((m) => cos.has(m.companyId) && (S.fy === "all" || fyOf(m.date) === S.fy)).sort((a, b) => (a.date < b.date ? 1 : -1));
    view(
      h("div", { class: "row" }, h("h1", null, "Meetings & minutes"), h("span", { class: "spacer" }), btn("+ New meeting", () => editMeeting(null, S.co !== "all" ? S.co : null), "pri")),
      h("p", { class: "sub" }, "Board meetings, AGMs and EGMs with agenda, notice, minutes and certified extracts. " + (S.fy === "all" ? "All years." : "FY " + S.fy + ".") + " Use the year selector at the top to switch years."),
      meetingTable(ms)
    );
  }
  function meetingFields(type, coId) {
    const f = [{ k: "date", label: "Date of meeting", type: "date" }, { k: "time", label: "Time", type: "text", def: "11:00 A.M." }, { k: "endTime", label: "Concluded at", type: "text" },
      { k: "number", label: type === "BM" ? "Serial number of Board meeting" : type === "AGM" ? "AGM number (e.g. 11)" : "Serial number (optional)", type: "number" },
      { k: "venue", label: "Venue (blank = registered office)", type: "text", wide: true },
      { k: "chairId", label: "Chairperson", type: "person" }, { k: "noticeDate", label: "Date of notice", type: "date" },
      { k: "presentIds", label: type === "BM" ? "Directors present" : "Directors present", type: "persons" }];
    if (type === "BM") f.push({ k: "leaveIds", label: "Leave of absence granted to", type: "persons" }, { k: "vc", label: "Participation through video conferencing available", type: "check" });
    else f.push({ k: "membersPresent", label: "Members present in person", type: "number" }, { k: "proxies", label: "Proxies", type: "number" }, { k: "reps", label: "Authorised representatives", type: "number" }, { k: "shortNotice", label: "Called at shorter notice (consent obtained)", type: "check" });
    f.push({ k: "inAttendance", label: "In attendance (KMP, auditors, invitees)", type: "text", wide: true }, { k: "minutesSigned", label: "Minutes signed on", type: "date" });
    return f;
  }
  function editMeeting(m, coId) {
    if (!m) {
      const f0 = form([{ k: "companyId", label: "Company", type: "select", options: S.db.companies.map((c) => [c.id, c.name]), def: coId || (S.db.companies[0] || {}).id }, { k: "type", label: "Type of meeting", type: "select", options: [["BM", "Board meeting"], ["AGM", "Annual General Meeting"], ["EGM", "Extra-ordinary General Meeting"]] }]);
      return modal("New meeting", f0.el, [{ label: "Next", cls: "pri", onclick: (close) => {
        const v = f0.read();
        if (!v.companyId) return toast("Add a company first");
        close();
        const prev = S.db.meetings.filter((x) => x.companyId === v.companyId && x.type === v.type && x.number).sort((a, b) => b.number - a.number)[0];
        const dirs = D.directorsOn(S.db, v.companyId, U.iso(S.asOn)).map((p) => p.personId);
        editMeeting({ id: null, companyId: v.companyId, type: v.type, date: U.iso(S.asOn), time: "11:00 A.M.", number: prev ? prev.number + 1 : "", chairId: dirs[0] || "", presentIds: dirs, agenda: [], filed: {} });
      } }]);
    }
    const f = form(meetingFields(m.type, m.companyId), m, { coId: m.companyId });
    modal((m.id ? "Edit " : "New ") + (m.type === "BM" ? "Board meeting" : m.type) + " - " + (company(m.companyId) || {}).name, f.el, [{ label: "Save", cls: "pri", onclick: (close) => {
      const v = f.read();
      if (!v.date) return toast("Enter the date of the meeting");
      Object.assign(m, v);
      if (!m.id) {
        m.id = nextId(S.db.meetings, m.type === "BM" ? "M" : "G");
        if (m.type === "BM") m.agenda = [{ itemId: "bm_prev_minutes", params: {} }];
        if (m.type === "AGM") m.agenda = [{ itemId: "gm_accounts", params: { fyEnd: U.iso(U.date(U.fyEndFor(U.parse(m.date)).getUTCFullYear() - 1, 3, 31)) } }];
        S.db.meetings.push(m);
      }
      syncAgm(m);
      ST.logWork(S.db, { companyId: m.companyId, what: "Meeting saved: " + m.type + " on " + U.fmt(m.date) });
      close(); save("Meeting saved"); go("#/meeting/" + m.id);
    } }]);
  }
  /* an AGM in the register also updates the annual filing record for that FY */
  function syncAgm(m) {
    if (m.type !== "AGM") return;
    const acc = (m.agenda || []).find((e) => e.itemId === "gm_accounts");
    if (!acc || !acc.params.fyEnd) return;
    const r = fyRecord(m.companyId, acc.params.fyEnd, true);
    r.agmDate = m.date;
    r.auditorAppointedAtAgm = (m.agenda || []).some((e) => e.itemId === "gm_auditor");
  }
  function paramSummary(it, e, m) {
    const c = D.ctx(S.db, m, e);
    const bits = [];
    it.fields.forEach((f) => {
      const v = e.params[f.k];
      if (v === undefined || v === "" || (Array.isArray(v) && !v.length) || f.type === "textarea") return;
      let s = v;
      if (f.type === "person") s = (person(v) || {}).name;
      else if (f.type === "persons") s = v.map((id) => (person(id) || {}).name).join(", ");
      else if (f.type === "statutes") s = v.length + " statute(s)";
      else if (f.type === "date") s = U.fmt(v);
      else if (f.type === "check") s = v ? "yes" : "";
      else if (f.type === "number" && +v >= 1000) s = U.inr(v);
      if (s) bits.push(f.label.replace(/ \(.*\)$/, "") + ": " + s);
    });
    return bits.join(" · ") || "Tap Edit to fill in details";
  }
  function editAgendaItem(m, idx, itemId) {
    const e = idx != null ? m.agenda[idx] : { itemId, params: A.defaults(A.byId[itemId]) };
    const it = A.byId[e.itemId];
    const f = form(it.fields, e.params, { coId: m.companyId });
    modal(it.title, h("div", null, h("p", { class: "muted small" }, it.provision), it.fields.length ? f.el : h("p", null, "No inputs needed for this item.")), [{ label: idx != null ? "Save" : "Add to agenda", cls: "pri", onclick: (close) => {
      e.params = Object.assign(e.params || {}, f.read());
      if (idx == null) m.agenda.push(e);
      syncAgm(m);
      close(); save("Agenda updated"); render();
    } }]);
  }
  function pickAgendaItem(m) {
    const items = A.forType(m.type);
    const groups = m.type === "BM" ? [["Routine", /prev_minutes|disclosures|accounts|convene/], ["Auditors", /auditor/], ["Directors & KMP", /director|designation|kmp/], ["Bank & registrations", /bank|registrations/], ["Share capital", /capital|rights|pp_|bonus|allotment/], ["Other", /custom/]] : [["Ordinary business", /accounts|rotation|gm_auditor/], ["Special business", /regularise|gm_md|capital|gm_pp|bonus|custom/]];
    const body = h("div", null, groups.map(([g, rx]) => h("div", null, h("h2", { style: "margin:10px 0 6px" }, g), items.filter((i) => rx.test(i.id)).map((i) => h("div", { class: "agenda-item", style: "cursor:pointer", onclick: () => { close(); editAgendaItem(m, null, i.id); } }, h("div", { class: "b" }, h("b", null, i.title), h("div", { class: "muted small" }, i.provision)))))));
    const close = modal("Add agenda item", body, []);
  }
  function openDraft(d) { S.draft = d; go("#/doc"); }

  function viewMeeting(id) {
    const m = meeting(id);
    if (!m) return go("#/meetings");
    const c = company(m.companyId);
    const label = (m.type === "BM" ? "Board meeting" : m.type === "AGM" ? "Annual General Meeting" : "Extra-ordinary General Meeting") + (m.number ? " #" + m.number : "");
    const q = D.quorumOk(S.db, m);
    const evItems = S.result.items.filter((i) => i.ref && i.ref.table === "meetings" && i.ref.id === m.id);
    const warn = [];
    const nd = m.noticeDate && U.parse(m.noticeDate);
    if (nd && m.type === "BM" && U.diff(U.parse(m.date), nd) < 7) warn.push("Notice of " + U.diff(U.parse(m.date), nd) + " days is less than 7 days (section 173(3)).");
    if (nd && m.type !== "BM" && U.diff(U.parse(m.date), nd) < 22 && !m.shortNotice) warn.push("Notice is less than 21 clear days (section 101(1)); record shorter-notice consent if obtained.");
    if (!q) warn.push("Quorum not met on the attendance entered.");
    const fy = fyOf(m.date);
    const draft = (kind, text, extra) => openDraft(Object.assign({ title: kind + " - " + label + " - " + U.fmt(m.date), text, companyId: m.companyId, fy, kind, meetingId: m.id, back: "#/meeting/" + m.id }, extra || {}));
    view(
      h("div", { class: "row" }, h("h1", null, label), h("span", { class: "spacer" }), btn("Edit details", () => editMeeting(m), "sm"), btn("Copy to next year", () => cloneMeeting(m), "sm"), btn("Delete", () => confirmBox("Delete this meeting and its agenda?", () => { S.db.meetings = S.db.meetings.filter((x) => x.id !== m.id); save("Deleted"); go("#/meetings"); }, "Delete"), "sm danger")),
      h("p", { class: "sub" }, c.name + " · " + U.longDate(m.date) + " · " + (m.time || "") + " · FY " + fy),
      warn.map((w) => h("div", { class: "banner" }, w)),
      card(h("div", { class: "row" }, h("b", null, "Documents"), h("span", { class: "spacer" }),
        btn("Notice & agenda", () => draft("Notice", D.notice(S.db, m)), "pri"), btn("Minutes", () => draft("Minutes", D.minutes(S.db, m)), "pri")),
        h("p", { class: "muted small", style: "margin:8px 0 0" }, "Certified true copies (extracts) of each resolution are available against the agenda items below.")),
      card(h("div", { class: "row" }, h("b", null, "Attendance"), h("span", { class: "spacer" }), chip(q ? "Compliant" : "Non-compliant"), h("span", { class: "small muted" }, "Quorum")),
        h("p", { class: "small", style: "margin:6px 0 0" }, "Chair: " + ((person(m.chairId) || {}).name || "-") + " · Present: " + ((m.presentIds || []).map((x) => (person(x) || {}).name).join(", ") || "-") + (m.type !== "BM" ? " · Members present: " + (m.membersPresent || 0) : "") + " · Minutes signed: " + (U.fmt(m.minutesSigned) || "not yet"))),
      h("div", { class: "row" }, h("h2", null, "Agenda (" + (m.agenda || []).length + ")"), h("span", { class: "spacer" }), btn("+ Add item", () => pickAgendaItem(m), "pri")),
      (m.agenda || []).length ? (m.agenda || []).map((e, i) => {
        const it = A.byId[e.itemId];
        if (!it) return null;
        const c2 = D.ctx(S.db, m, e);
        return h("div", { class: "agenda-item" }, h("div", { class: "n" }, i + 1), h("div", { class: "b" }, h("b", null, A.heading(it, c2)), " ", h("span", { class: "tag" }, A.resType(it, c2) + (it.resType === "Noting" ? "" : " resolution")), h("div", { class: "muted small" }, paramSummary(it, e, m)), h("div", { class: "muted small" }, h("i", null, it.provision))),
          h("div", { class: "acts" }, btn("Edit", () => editAgendaItem(m, i), "sm"), it.resolution && D.res(it, c2) ? btn("Extract", () => draft("Extract", D.extract(S.db, m, i), { title: "Extract - " + A.heading(it, c2) + " - " + U.fmt(m.date) }), "sm") : null,
            i > 0 ? btn("↑", () => { m.agenda.splice(i - 1, 0, m.agenda.splice(i, 1)[0]); save(); render(); }, "sm") : null,
            btn("✕", () => { m.agenda.splice(i, 1); syncAgm(m); save("Removed"); render(); }, "sm danger")));
      }) : h("div", { class: "empty" }, "No agenda items yet. Add items from the library."),
      h("h2", null, "Filings and checks arising from this meeting"),
      table(["Status", "Compliance", "Due", "Remarks", ""], evItems.map((i) => [chip(i.status), i.compliance, U.fmt(i.due), h("span", { class: "small" }, i.note), actionFor(i)]))
    );
  }
  function cloneMeeting(m) {
    const shift = (iso) => { try { const d = U.parse(iso); return d ? U.iso(U.addMonths(d, 12)) : iso; } catch (e) { return iso; } };
    const n = JSON.parse(JSON.stringify(m));
    n.id = nextId(S.db.meetings, m.type === "BM" ? "M" : "G");
    n.date = shift(m.date); n.noticeDate = m.noticeDate ? shift(m.noticeDate) : ""; n.minutesSigned = ""; n.filed = {};
    if (n.number) n.number = +n.number + 1;
    n.agenda.forEach((e) => Object.keys(e.params || {}).forEach((k) => {
      const v = e.params[k];
      if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v)) e.params[k] = shift(v);
      if (["gmNo", "fromAgm"].includes(k) && v) e.params[k] = +v + 1;
    }));
    S.db.meetings.push(n);
    syncAgm(n);
    ST.logWork(S.db, { companyId: m.companyId, what: "Meeting of " + U.fmt(m.date) + " copied to " + U.fmt(n.date) + " (roll forward from previous year)" });
    save("Copied to next year - review dates and details");
    go("#/meeting/" + n.id);
  }

  /* ------------------------------------------------------------ DOCUMENT EDITOR */
  function viewDoc() {
    const d = S.draft;
    if (!d) return go("#/history");
    const ta = h("textarea", { spellcheck: "true", "aria-label": "Document text" }, d.text);
    const paper = h("div", { class: "paper", html: D.toHtml(d.text) });
    ta.addEventListener("input", () => { d.text = ta.value; clearTimeout(ta._t); ta._t = setTimeout(() => (paper.innerHTML = D.toHtml(d.text)), 250); });
    const title = h("input", { type: "text", value: d.title, style: "flex:1;min-width:220px;border:1px solid #cfd7e3;border-radius:7px;padding:7px 9px;font-weight:600", oninput: (e) => (d.title = e.target.value) });
    const aiBtn = S.db.settings.useAi ? btn("✨ Polish with local AI", async () => {
      aiBtn.disabled = true; aiBtn.textContent = "Working...";
      try { const t = await CD.AI.polish(S.db.settings, d.text); d.text = t; d.source = "AI (local)"; ta.value = t; paper.innerHTML = D.toHtml(t); toast("Polished by local AI - review carefully"); }
      catch (e) { toast("AI not available: " + e.message); }
      aiBtn.disabled = false; aiBtn.textContent = "✨ Polish with local AI";
    }) : null;
    let mode = "edit";
    const grid = h("div", { class: "doc-grid" }, ta, paper);
    const phoneTabs = h("div", { class: "tabs phone-only" }, h("button", { class: "on", onclick: (e) => setMode("edit", e) }, "Edit"), h("button", { onclick: (e) => setMode("preview", e) }, "Preview"));
    function setMode(k, ev) {
      mode = k;
      [...phoneTabs.children].forEach((b) => b.classList.remove("on"));
      ev.target.classList.add("on");
      if (window.innerWidth <= 860) { ta.style.display = k === "edit" ? "" : "none"; paper.style.display = k === "preview" ? "" : "none"; }
    }
    if (window.innerWidth <= 860) paper.style.display = "none";
    view(
      h("div", { class: "row no-print" }, btn("← Back", () => go(d.back || "#/history"), "sm"), title),
      h("p", { class: "sub no-print", style: "margin-top:8px" }, ((company(d.companyId) || {}).name || "") + " · FY " + (d.fy || "-") + " · Edit on the left; the formatted preview is on the right. Markup: '# ' title, '## ' heading, '| a | b |' table."),
      h("div", { class: "row no-print", style: "margin-bottom:10px" },
        btn("💾 Save to works history", () => {
          const existing = d.id && S.db.docs.find((x) => x.id === d.id);
          if (existing) Object.assign(existing, { title: d.title, text: d.text, updatedAt: new Date().toISOString() });
          else { d.id = U.uid("DOC"); S.db.docs.unshift({ id: d.id, companyId: d.companyId, fy: d.fy, kind: d.kind, title: d.title, meetingId: d.meetingId || null, createdAt: new Date().toISOString(), text: d.text, source: d.source || "Template" }); }
          ST.logWork(S.db, { companyId: d.companyId, what: "Saved document: " + d.title });
          save("Saved to works history");
        }, "pri"),
        btn("⬇ Word (.docx)", () => { X.download(X.docx(d.text, d.title), X.safeName(d.title) + ".docx", X.MIME.docx); ST.logWork(S.db, { companyId: d.companyId, what: "Downloaded Word: " + d.title }); save(); }),
        btn("📋 Copy", async () => { try { await navigator.clipboard.writeText(d.text); toast("Copied"); } catch (e) { ta.select(); document.execCommand("copy"); toast("Copied"); } }),
        btn("🖨 Print / PDF", () => { paper.style.display = ""; window.print(); }), aiBtn),
      phoneTabs, grid,
      h("p", { class: "foot" }, "Draft for professional review. Verify provisions with the bare Act and MCA notifications before use.")
    );
  }

  /* ------------------------------------------------------------ BOARD'S REPORT */
  function viewReport() {
    const coId = S.reportCo && company(S.reportCo) ? S.reportCo : S.co !== "all" ? S.co : (S.db.companies[0] || {}).id;
    if (!coId) return view(h("h1", null, "Board's report"), h("div", { class: "empty" }, "Add a company first."));
    const c = company(coId);
    const fyLabel = S.reportFy || (S.fy !== "all" ? S.fy : U.fyLabel(U.date(U.fyEndFor(S.asOn).getUTCFullYear() - 1, 3, 31)));
    const fyEnd = U.iso(U.fyEndFromLabel(fyLabel));
    const rec = fyRecord(coId, fyEnd, false) || { financials: {}, br: {} };
    const mode = D.reportMode(c);
    const fin = form([["revenue", "Revenue from operations"], ["otherIncome", "Other income"], ["expenses", "Total expenses"], ["pbt", "Profit before tax"], ["tax", "Tax expense"], ["pat", "Profit after tax"]].flatMap(([k, lab]) => [{ k, label: lab + " - FY " + fyLabel, type: "number" }, { k: "prev_" + k, label: lab + " - previous year", type: "number" }]), rec.financials || {});
    const narr = [
      { k: "reportNo", label: "Report number (e.g. 11)", type: "number" }, { k: "date", label: "Date of Board's report", type: "date" },
      { k: "signatories", label: "Signed by (chairperson or two directors - s.134(6))", type: "persons" },
      { k: "affairs", label: "State of the company's affairs", type: "textarea" }, { k: "natureChange", label: "Change in nature of business", type: "textarea" },
      { k: "materialChanges", label: "Material changes after year end", type: "textarea" }, { k: "auditor", label: "Statutory auditors", type: "textarea" },
      { k: "qualifications", label: "Auditor qualifications and Board's comments", type: "textarea" }, { k: "fraud", label: "Frauds reported by auditors (s.143(12))", type: "textarea" },
      { k: "rpt", label: "Related party transactions (AOC-2)", type: "textarea" }, { k: "orders", label: "Significant orders of regulators / courts", type: "textarea" },
      { k: "webLink", label: "Web link of annual return (s.92(3)), if website", type: "text" },
    ];
    if (mode === "full") narr.push(
      { k: "dividend", label: "Dividend recommended (blank = none)", type: "text" }, { k: "reserves", label: "Transfer to reserves", type: "text" },
      { k: "loans", label: "Loans, guarantees, investments (s.186)", type: "textarea" }, { k: "deposits", label: "Deposits", type: "textarea" },
      { k: "subsidiaries", label: "Subsidiaries / JV / associates", type: "textarea" }, { k: "energy", label: "Energy, technology absorption", type: "textarea" },
      { k: "fxEarn", label: "Foreign exchange earnings ₹", type: "number" }, { k: "fxOut", label: "Foreign exchange outgo ₹", type: "number" },
      { k: "risk", label: "Risk management", type: "textarea" }, { k: "csr", label: "CSR (s.135)", type: "textarea" }, { k: "ifc", label: "Internal financial controls", type: "textarea" },
      { k: "cost", label: "Cost records (s.148)", type: "textarea" }, { k: "poshReceived", label: "POSH complaints received", type: "number" },
      { k: "poshDisposed", label: "POSH complaints disposed", type: "number" }, { k: "poshPending", label: "POSH cases pending > 90 days", type: "number" },
      { k: "maternity", label: "Maternity Benefit Act statement", type: "textarea" }, { k: "ibc", label: "IBC proceedings / one-time settlement", type: "textarea" },
      { k: "rotation", label: "Directors retiring by rotation", type: "textarea" }, { k: "idDeclaration", label: "Independent directors / board evaluation", type: "textarea" });
    const nf = form(narr, rec.br || {}, { coId });
    const store = () => { const r = fyRecord(coId, fyEnd, true); r.financials = fin.read(); r.br = Object.assign(r.br || {}, nf.read()); return r; };
    const coSel = h("select", { onchange: (e) => { S.reportCo = e.target.value; render(); }, style: "padding:6px;border-radius:7px;border:1px solid #cfd7e3" }, S.db.companies.map((x) => h("option", { value: x.id, selected: x.id === coId }, x.name)));
    const fySel = h("select", { onchange: (e) => { S.reportFy = e.target.value; render(); }, style: "padding:6px;border-radius:7px;border:1px solid #cfd7e3" }, fyOptions().map((f) => h("option", { value: f, selected: f === fyLabel }, "FY " + f)));
    const prevRec = fyRecord(coId, U.iso(U.date(+fyEnd.slice(0, 4) - 1, 3, 31)), false);
    view(
      h("h1", null, "Board's report"),
      h("p", { class: "sub" }, "Section 134(3) and Rule 8 of the Companies (Accounts) Rules, 2014 - or the abridged report under Rule 8A for OPC and small companies. Directors' changes, Board meetings and the Directors' Responsibility Statement are filled in automatically from your records."),
      h("div", { class: "row", style: "margin-bottom:10px" }, coSel, fySel, h("span", { class: "chip " + (mode === "full" ? "warn" : "ok") }, mode === "full" ? "Full report - s.134(3) & Rule 8" : "Abridged - Rule 8A"), h("span", { class: "spacer" }),
        prevRec && prevRec.br ? btn("↺ Reuse last year's text", () => { const r = store(); const keep = { reportNo: r.br.reportNo, date: r.br.date }; r.br = Object.assign({}, prevRec.br, keep); if (prevRec.br.reportNo && !keep.reportNo) r.br.reportNo = +prevRec.br.reportNo + 1; save("Last year's narrative copied - review it"); render(); }) : null,
        btn("Save inputs", () => { store(); save("Saved"); }), btn("Generate report", () => { store(); save(); openDraft({ title: "Board's Report - " + c.name + " - FY " + fyLabel, text: D.boardsReport(S.db, coId, fyEnd), companyId: coId, fy: fyLabel, kind: "Board's Report", back: "#/report" }); }, "pri")),
      card(h("b", null, "Financial highlights (₹)"), h("div", { style: "margin-top:10px" }, fin.el)),
      card(h("b", null, "Narrative and disclosures - leave blank to use the standard wording"), h("div", { style: "margin-top:10px" }, nf.el))
    );
  }

  /* ------------------------------------------------------------ WORKS HISTORY */
  function docsTable(docs) {
    return table(["Date", "Company", "FY", "Document", "Source", ""], docs.map((d) => [new Date(d.createdAt).toLocaleDateString("en-IN"), ((company(d.companyId) || {}).name || "-").replace(/ (Private )?Limited$/, ""), d.fy || "-", h("b", null, d.title), d.source || "",
      h("div", { class: "row" }, btn("Open", () => openDraft(Object.assign({}, d, { back: location.hash })), "sm"), btn("Reuse", () => openDraft({ title: d.title + " (copy)", text: d.text, companyId: d.companyId, fy: d.fy, kind: d.kind, back: location.hash }), "sm"), btn("Word", () => X.download(X.docx(d.text, d.title), X.safeName(d.title) + ".docx", X.MIME.docx), "sm"),
        btn("✕", () => confirmBox("Delete this document from history?", () => { S.db.docs = S.db.docs.filter((x) => x.id !== d.id); save("Deleted"); render(); }, "Delete"), "sm danger"))]));
  }
  function viewHistory() {
    const cos = new Set(selCos().map((c) => c.id));
    const docs = S.db.docs.filter((d) => cos.has(d.companyId) && (S.fy === "all" || d.fy === S.fy)).sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1));
    view(
      h("h1", null, "Works history"),
      h("p", { class: "sub" }, "Memory of previous works: every notice, minutes, extract and Board's report you save, by company and year. Open to edit, Reuse to start next year's draft from it."),
      docsTable(docs),
      h("h2", null, "Work log"),
      table(["When", "Company", "What"], S.db.log.filter((l) => S.co === "all" || l.companyId === S.co).slice(0, 100).map((l) => [new Date(l.at).toLocaleString("en-IN"), ((company(l.companyId) || {}).name || "-"), l.what]))
    );
  }

  /* ------------------------------------------------------------ RULE BOOK */
  function viewRules() {
    const rx = form([{ k: "fy", label: "FY (e.g. 2025-26)", type: "text" }, { k: "form", label: "Form", type: "select", options: ["AOC-4", "MGT-7"] }, { k: "relaxedUntil", label: "Relaxed until", type: "date" }, { k: "reference", label: "Circular reference", type: "text" }]);
    view(
      h("h1", null, "Rule book"),
      h("p", { class: "sub" }, "Provisions applied by CompliDesk AI - law as on " + L.AS_ON + ". The Corporate Laws (Amendment) Bill, 2026 is pending and not reflected. Verify with the bare Act (indiacode.nic.in) and MCA (mca.gov.in)."),
      table(["Compliance", "Form", "Provision", "What the law requires"], Object.values(L.RULES).map((r) => [h("b", null, r.title), r.form, r.provision, h("span", { class: "small" }, r.basis)])),
      h("h2", null, "MCA relaxations (fee waivers / extensions) - edit when a new circular is issued"),
      table(["FY", "Form", "Relaxed until", "Reference", ""], S.db.relaxations.map((r) => [r.fy, r.form, U.fmt(r.relaxedUntil), r.reference, btn("✕", () => { S.db.relaxations = S.db.relaxations.filter((x) => x !== r); save("Removed"); render(); }, "sm danger")])),
      card(rx.el, h("div", { style: "margin-top:10px" }, btn("Add relaxation", () => { const v = rx.read(); if (!v.fy || !v.relaxedUntil) return toast("FY and date are required"); S.db.relaxations.push(Object.assign({ id: U.uid("R") }, v)); save("Added"); render(); }, "pri"))),
      h("h2", null, "Agenda library (" + A.ITEMS.length + " items)"),
      table(["Item", "Meeting", "Resolution", "Provision"], A.ITEMS.map((i) => [h("b", null, i.title), i.types.join(", "), i.resType, h("span", { class: "small" }, i.provision)])),
      h("h2", null, "Statutes covered by the registrations / authorisation resolution"),
      table(["Registration", "Group", "Clause"], L.STATUTES.map((s) => [h("b", null, s.label), s.group, h("span", { class: "small" }, s.text)]))
    );
  }

  /* ------------------------------------------------------------ SETTINGS */
  function viewSettings() {
    const st = S.db.settings;
    const f = form([{ k: "firmName", label: "Firm name (used in e-mails, reports and Excel)", type: "text", wide: true }, { k: "place", label: "Place (for documents)", type: "text" },
      { k: "useAi", label: "Enable offline AI (LM Studio / Ollama on this device)", type: "check" }, { k: "llmUrl", label: "Local AI address", type: "text", wide: true }, { k: "llmModel", label: "Model name", type: "text" }], st);
    const file = h("input", { type: "file", accept: ".json,application/json", style: "display:none", onchange: async (e) => {
      const fl = e.target.files[0];
      if (!fl) return;
      try {
        const j = JSON.parse(await fl.text());
        const db = ST.normalise(j);
        confirmBox("Replace all current data with " + db.companies.length + " companies from '" + fl.name + "'?", () => { S.db = db; ST.logWork(S.db, { companyId: "all", what: "Data restored from " + fl.name }); save("Data restored"); fillHeader(); go("#/dash"); }, "Replace data");
      } catch (err) { toast("Could not read the file: " + err.message); }
      e.target.value = "";
    } });
    const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent);
    const standalone = window.matchMedia && window.matchMedia("(display-mode: standalone)").matches;
    view(
      h("h1", null, "Settings"),
      card(h("b", null, "Install CompliDesk AI as an app"), h("p", { class: "small" }, standalone ? "Running as an installed app." : S.installEvt ? "Install it on this device to open it like any other app, even without internet." : isIos ? "On iPhone/iPad: tap Share, then 'Add to Home Screen'." : "In Chrome or Edge: use the install icon in the address bar, or menu → 'Install CompliDesk AI'. On Android: menu → 'Add to Home screen' / 'Install app'."),
        S.installEvt ? btn("Install app", async () => { S.installEvt.prompt(); await S.installEvt.userChoice; S.installEvt = null; render(); }, "pri") : null),
      card(h("b", null, "Firm and AI"), h("div", { style: "margin-top:10px" }, f.el), h("div", { class: "row", style: "margin-top:10px" },
        btn("Save settings", () => { const v = f.read(); if (v.llmUrl && !CD.AI.isLocal(v.llmUrl)) return toast("Blocked: the AI address must be localhost - client data never leaves this device"); Object.assign(st, v); save("Settings saved"); }, "pri"),
        btn("Test local AI", async () => toast((await CD.AI.available(f.read().llmUrl)) ? "Local AI model is reachable" : "No local model found - templates will be used")))),
      card(h("b", null, "Your data"), h("p", { class: "small" }, "Stored only in this browser on this device (" + S.db.companies.length + " companies, " + S.db.meetings.length + " meetings, " + S.db.docs.length + " saved documents). Take a backup regularly; restore it on another device to move your data."),
        h("div", { class: "row" }, btn("⬇ Backup (JSON)", () => { X.download(JSON.stringify(S.db, null, 1), "CompliDesk_backup_" + U.fmt(U.today()) + ".json", X.MIME.json); }), btn("⬆ Restore backup", () => file.click()), file,
          btn("Load demo data", () => confirmBox("Replace current data with the fictitious demo companies?", () => { S.db = CD.DEMO.build(); save("Demo data loaded"); fillHeader(); go("#/dash"); }, "Load demo")),
          btn("Clear all data", () => confirmBox("Delete ALL companies, meetings, people and documents from this device? Take a backup first.", () => { const keep = S.db.settings; S.db = ST.empty(); S.db.settings = keep; S.co = "all"; save("All data cleared"); fillHeader(); go("#/companies"); }, "Delete everything"), "danger"))),
      card(h("b", null, "Privacy and the DPDP Act, 2023"), h("p", { class: "small" }, "CompliDesk AI has no server and no account. Client data is processed and stored only on this device. The optional AI works only with a model running on this device; any other address is refused, and PAN, CIN, e-mail, mobile and Aadhaar-like numbers are masked before text is given to the model. Nothing is used to train any model.")),
      h("p", { class: "foot" }, L.APP + " " + L.VERSION + " · law as on " + L.AS_ON + " · AICA Level 2 capstone by CA SHIVARAJU K R")
    );
  }
  function viewMore() {
    view(h("h1", null, "More"), NAV.filter(([k]) => !["dash", "companies", "meetings", "report"].includes(k)).map(([k, ic, lab]) => h("a", { href: "#/" + k, class: "card", style: "display:flex;gap:12px;align-items:center;text-decoration:none;color:inherit;font-weight:600" }, h("span", { class: "ic", style: "font-size:20px" }, ic), lab)));
  }

  /* ------------------------------------------------------------ start */
  async function start() {
    S.db = (await ST.load()) || CD.DEMO.build();
    const c = pref("co"), f = pref("fy");
    if (c) S.co = c;
    if (f) S.fy = f;
    fillHeader();
    $("coSel").onchange = (e) => { S.co = e.target.value; pref("co", S.co); S.filter = null; render(); };
    $("fySel").onchange = (e) => { S.fy = e.target.value; pref("fy", S.fy); render(); };
    $("asOn").onchange = (e) => { try { S.asOn = U.parse(e.target.value) || U.today(); } catch (x) { S.asOn = U.today(); } render(); };
    window.addEventListener("hashchange", render);
    const net = () => document.body.classList.toggle("offline", !navigator.onLine);
    window.addEventListener("online", net); window.addEventListener("offline", net); net();
    window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); S.installEvt = e; });
    if ("serviceWorker" in navigator && location.protocol !== "file:") navigator.serviceWorker.register("sw.js").catch(() => {});
    save();
    render();
  }
  CD.APP = { render, start, state: S };
  if (typeof document !== "undefined") document.addEventListener("DOMContentLoaded", start);
})((globalThis.CD = globalThis.CD || {}));
