/* CompliDesk AI - compliance engine.
   Annual filings, Board-meeting and director checks are verified against 97 reference
   results (tests/reference_results.json). Event filings from meetings (ADT-1, SH-7, MGT-14, PAS-3), director/KMP events
   (DIR-12, MR-1, s.161 regularisation), Board composition (s.149) and KMP (s.203). */
(function (CD) {
  "use strict";
  const U = CD.U, L = CD.LAW;
  const E = (CD.ENGINE = {});

  const S = (E.S = {
    FILED: "Filed", FILED_LATE: "Filed late", OVERDUE: "Overdue", RELAXED: "Within MCA relaxation",
    DUE_SOON: "Due within 30 days", UPCOMING: "Upcoming", NA: "Not applicable", CHECK: "Check",
    COMPLIANT: "Compliant", BREACH: "Non-compliant", HELD: "Held", HELD_LATE: "Held late",
  });
  E.ACTION = [S.OVERDUE, S.BREACH, S.RELAXED, S.DUE_SOON, S.CHECK];
  const DUE_SOON_DAYS = 30;
  const P = (d) => (d ? U.parse(d) : null);

  function item(o) {
    return Object.assign({ fy: "-", form: "-", due: null, filedOn: null, relaxedUntil: null, daysLate: 0, addlFee: 0, note: "", ref: null }, o);
  }

  /* ------------------------------------------------------------------ fees */
  E.normalFee = function (cap) {
    for (const [upto, fee] of L.NORMAL_FEE_SLABS) if (cap < upto) return fee;
    return L.NORMAL_FEE_SLABS[L.NORMAL_FEE_SLABS.length - 1][1];
  };
  E.additionalFee = function (key, late, cap) {
    if (late <= 0 || L.NO_FEE_FORMS[key]) return 0;
    if (L.PER_DAY_FEE_FORMS[key]) return late * L.PER_DAY_FEE_FORMS[key];
    const base = E.normalFee(cap);
    for (const [upto, mult] of L.MULTIPLE_SLABS) if (late <= upto) return base * mult;
    return base * 12;
  };

  /* ------------------------------------------------------------------ status of a filing */
  E.status = function (key, due, filed, asOn, relaxed, cap) {
    if (!due) return [S.CHECK, 0, 0];
    if (filed) {
      const late = U.diff(filed, due);
      if (late <= 0) return [S.FILED, 0, 0];
      if (relaxed && filed <= relaxed) return [S.FILED, 0, 0];
      return [S.FILED_LATE, late, E.additionalFee(key, late, cap)];
    }
    const late = U.diff(asOn, due);
    if (late > 0) {
      if (relaxed && asOn <= relaxed) return [S.RELAXED, late, 0];
      return [S.OVERDUE, late, E.additionalFee(key, late, cap)];
    }
    if (-late <= DUE_SOON_DAYS) return [S.DUE_SOON, 0, 0];
    return [S.UPCOMING, 0, 0];
  };
  function relaxation(rx, fy, form) {
    for (const r of rx || []) if (r.fy === fy && r.form === form) return [P(r.relaxedUntil), r.reference || ""];
    return [null, ""];
  }

  /* ------------------------------------------------------------------ annual compliances */
  E.financialYears = function (co, asOn) {
    const out = [];
    let e = P(co.firstFyEnd);
    while (e && e <= asOn) { out.push(e); e = U.date(e.getUTCFullYear() + 1, 3, 31); }
    return out;
  };

  E.companyItems = function (co, recs, asOn, rx) {
    const name = co.name, isOpc = co.category === "OPC", isSmall = !!co.small;
    const cap = +co.nominalCapital || 0;
    const first = P(co.firstFyEnd);
    const byEnd = {};
    recs.forEach((r) => (byEnd[r.fyEnd] = r));
    const items = [];
    let prevAgm = null;
    const ends = E.financialYears(co, asOn);
    const shown = new Set(ends.slice(-4).map(U.iso));
    const R = L.RULES;

    for (const e of ends) {
      const fy = U.fyLabel(e);
      const rec = byEnd[U.iso(e)] || {};
      const agm = P(rec.agmDate);
      const ext = +rec.agmExtMonths || 0;
      let agmDue;
      if (isOpc) agmDue = null;
      else if (+e === +first) agmDue = U.addMonths(e, 9);
      else {
        agmDue = U.addMonths(e, 6);
        if (prevAgm) agmDue = U.min(agmDue, U.addMonths(prevAgm, 15));
        if (ext) agmDue = U.addMonths(agmDue, Math.min(ext, 3));
      }
      const base = agm || agmDue;
      const ref = (field) => ({ table: "fyRecords", companyId: co.id, fyEnd: U.iso(e), field });

      if (shown.has(U.iso(e))) {
        if (isOpc) items.push(item({ company: name, companyId: co.id, fy, key: "AGM", compliance: R.AGM.title, provision: R.AGM.provision, status: S.NA, note: "One Person Company is not required to hold an AGM." }));
        else if (agm) {
          const late = U.diff(agm, agmDue);
          items.push(item({ company: name, companyId: co.id, fy, key: "AGM", compliance: R.AGM.title, provision: R.AGM.provision, due: agmDue, status: late <= 0 ? S.HELD : S.HELD_LATE, filedOn: agm, daysLate: Math.max(late, 0), note: "AGM held on " + U.fmt(agm) + "." + (late > 0 ? " " + late + " day(s) after due date - section 99 exposure." : "") }));
        } else {
          const [st, late] = E.status("AGM", agmDue, null, asOn, null, cap);
          let note = +e === +first ? "First AGM: 9 months from close of first FY." : "";
          if (ext) note += " Includes ROC extension of " + ext + " month(s).";
          items.push(item({ company: name, companyId: co.id, fy, key: "AGM", compliance: R.AGM.title, provision: R.AGM.provision, due: agmDue, status: st, daysLate: late, note: note.trim(), ref: ref("agmDate") }));
        }

        /* AOC-4 */
        let aocDue, aocNote;
        if (isOpc) { aocDue = U.addDays(e, 180); aocNote = "OPC: within 180 days from close of FY (third proviso to s.137(1))."; }
        else { aocDue = U.addDays(base, 30); aocNote = agm ? "30 days from AGM." : "AGM not held: 30 days from last date AGM should have been held."; }
        let filed = P(rec.aoc4Filed);
        let [relax, rref] = relaxation(rx, fy, "AOC-4");
        let [st, late, fee] = E.status("AOC-4", aocDue, filed, asOn, relax, cap);
        if (relax) aocNote += " Relaxation till " + U.fmt(relax) + " (" + rref + ").";
        items.push(item({ company: name, companyId: co.id, fy, key: "AOC-4", compliance: R["AOC-4"].title, form: "AOC-4", provision: R["AOC-4"].provision, due: aocDue, status: st, filedOn: filed, relaxedUntil: relax, daysLate: late, addlFee: fee, note: aocNote, ref: ref("aoc4Filed") }));

        /* MGT-7 / 7A */
        const form = isOpc || isSmall ? "MGT-7A" : "MGT-7";
        let mgtBase, mgtNote;
        if (isOpc) { mgtBase = U.addMonths(e, 6); mgtNote = "OPC holds no AGM; due date reckoned 60 days from the date the AGM would have fallen due (practice view - verify)."; }
        else { mgtBase = base; mgtNote = agm ? "60 days from AGM." : "AGM not held: 60 days from date AGM should have been held."; }
        const mgtDue = U.addDays(mgtBase, 60);
        filed = P(rec.mgt7Filed);
        [relax, rref] = relaxation(rx, fy, "MGT-7");
        [st, late, fee] = E.status("MGT-7", mgtDue, filed, asOn, relax, cap);
        if (relax) mgtNote += " Relaxation till " + U.fmt(relax) + " (" + rref + ").";
        items.push(item({ company: name, companyId: co.id, fy, key: "MGT-7", compliance: R["MGT-7"].title, form, provision: R["MGT-7"].provision, due: mgtDue, status: st, filedOn: filed, relaxedUntil: relax, daysLate: late, addlFee: fee, note: mgtNote, ref: ref("mgt7Filed") }));

        /* ADT-1 after AGM */
        const ap = rec.auditorAppointedAtAgm;
        const unknown = ap === undefined || ap === null || ap === "";
        if (isOpc) { /* tracked manually */ }
        else if (unknown && !agm) { /* no AGM yet */ }
        else if (unknown) items.push(item({ company: name, companyId: co.id, fy, key: "ADT-1", compliance: R["ADT-1"].title, form: "ADT-1", provision: R["ADT-1"].provision, due: U.addDays(agm, 15), status: S.CHECK, note: "Record whether the auditor was appointed / re-appointed at this AGM.", ref: ref("auditorAppointedAtAgm") }));
        else if (ap) {
          if (agm) {
            const adtDue = U.addDays(agm, 15);
            filed = P(rec.adt1Filed);
            [st, late, fee] = E.status("ADT-1", adtDue, filed, asOn, null, cap);
            items.push(item({ company: name, companyId: co.id, fy, key: "ADT-1", compliance: R["ADT-1"].title, form: "ADT-1", provision: R["ADT-1"].provision, due: adtDue, status: st, filedOn: filed, daysLate: late, addlFee: fee, note: "15 days from the AGM at which auditor appointed.", ref: ref("adt1Filed") }));
          } else items.push(item({ company: name, companyId: co.id, fy, key: "ADT-1", compliance: R["ADT-1"].title, form: "ADT-1", provision: R["ADT-1"].provision, status: S.CHECK, note: "Auditor appointment due at AGM, but AGM not yet held." }));
        }

        /* DPT-3 */
        if (co.dpt3 !== false) {
          const due = U.date(e.getUTCFullYear(), 6, 30);
          filed = P(rec.dpt3Filed);
          [st, late, fee] = E.status("DPT-3", due, filed, asOn, null, cap);
          items.push(item({ company: name, companyId: co.id, fy, key: "DPT-3", compliance: R["DPT-3"].title, form: "DPT-3", provision: R["DPT-3"].provision, due, status: st, filedOn: filed, daysLate: late, addlFee: fee, note: "Information as on 31 March; file NIL/outstanding-receipts return where applicable.", ref: ref("dpt3Filed") }));
        }
      }
      if (agm) prevAgm = agm;
      else if (agmDue) prevAgm = agmDue;
    }

    /* MSME-1 */
    if (co.msme) {
      const cur = U.fyEndFor(asOn);
      for (const e of [U.date(cur.getUTCFullYear() - 1, 3, 31), cur]) {
        if (e < first) continue;
        const fy = U.fyLabel(e);
        const rec = byEnd[U.iso(e)] || {};
        for (const [half, due, fld] of [["Apr-Sep", U.date(e.getUTCFullYear() - 1, 10, 31), "msme1H1Filed"], ["Oct-Mar", U.date(e.getUTCFullYear(), 4, 30), "msme1H2Filed"]]) {
          if (due > U.addDays(asOn, 200)) continue;
          const filed = P(rec[fld]);
          const [st, late, fee] = E.status("MSME-1", due, filed, asOn, null, cap);
          items.push(item({ company: name, companyId: co.id, fy, key: "MSME-1", compliance: L.RULES["MSME-1"].title + " (" + half + ")", form: "MSME-1", provision: L.RULES["MSME-1"].provision, due, status: st, filedOn: filed, daysLate: late, addlFee: fee, note: "Applicable only if dues to micro/small suppliers exceed 45 days.", ref: { table: "fyRecords", companyId: co.id, fyEnd: U.iso(e), field: fld } }));
        }
      }
    }
    return items;
  };

  /* ------------------------------------------------------------------ Board meetings */
  E.mbp1Noted = (m) => !!(m.mbp1 || (m.agenda || []).some((e) => CD.AGENDA && CD.AGENDA.byId[e.itemId] && CD.AGENDA.byId[e.itemId].mbp1));

  E.boardMeetingFindings = function (co, meetings, asOn) {
    const name = co.name;
    const relaxedRegime = co.category === "OPC" || co.small || co.dormant || co.startup;
    const bms = meetings.filter((m) => m.type === "BM" && m.date);
    const dates = bms.map((m) => P(m.date)).sort((a, b) => a - b);
    const byDate = {};
    bms.forEach((m) => (byDate[m.date] = m));
    const out = [];
    if (co.category === "OPC" && co.oneDirector)
      return [item({ company: name, companyId: co.id, key: "BM", compliance: "Board meetings", provision: "Proviso to section 173(5)", status: S.NA, note: "OPC with only one director: section 173 and 174 do not apply. Resolutions are entered in the minute book and signed (section 122(4))." })];

    const inc = P(co.incorporationDate);
    if (inc && U.diff(asOn, inc) <= 400) {
      const due = U.addDays(inc, 30);
      const first = dates[0] || null;
      const [st, late] = E.status("BM", due, first, asOn, null, 0);
      out.push(item({ company: name, companyId: co.id, key: "BM", compliance: "First Board meeting", provision: "Section 173(1)", due, status: st === S.FILED ? S.HELD : st, filedOn: first, daysLate: late, note: "Within 30 days of incorporation." }));
    }
    const Y = asOn.getUTCFullYear();
    for (const yr of [Y - 1, Y]) {
      const inYear = dates.filter((d) => d.getUTCFullYear() === yr);
      const prior = dates.filter((d) => d.getUTCFullYear() < yr);
      const seq = (prior.length ? [prior[prior.length - 1]] : []).concat(inYear);
      const gaps = [];
      for (let i = 1; i < seq.length; i++) gaps.push([U.diff(seq[i], seq[i - 1]), seq[i - 1], seq[i]]);
      const over = yr < Y;
      let label = "CY " + yr + (over ? "" : " (to date)");
      const problems = [];
      if (relaxedRegime) {
        const h1 = inYear.filter((d) => d.getUTCMonth() + 1 <= 6), h2 = inYear.filter((d) => d.getUTCMonth() + 1 >= 7);
        if (!h1.length && (over || asOn.getUTCMonth() + 1 > 6)) problems.push("no meeting in January-June");
        if (!h2.length && over) problems.push("no meeting in July-December");
        if (h1.length && h2.length && U.diff(h2[0], h1[h1.length - 1]) < 90) problems.push("gap between half-yearly meetings only " + U.diff(h2[0], h1[h1.length - 1]) + " days (minimum 90)");
        out.push(item({ company: name, companyId: co.id, fy: label, key: "BM", compliance: "Board meetings - frequency", provision: "Section 173(5)", status: problems.length ? S.BREACH : S.COMPLIANT, note: inYear.length + " meeting(s). Relaxed regime u/s 173(5). " + (problems.length ? problems.join("; ") : "One meeting in each half-year.") }));
      } else {
        const incYear = inc && inc.getUTCFullYear() === yr;
        if (over && inYear.length < 4 && !incYear) problems.push("only " + inYear.length + " meeting(s) held (minimum 4)");
        if (!over && seq.length && U.diff(asOn, seq[seq.length - 1]) > 120) problems.push("no meeting for " + U.diff(asOn, seq[seq.length - 1]) + " days since " + U.fmt(seq[seq.length - 1]) + " (maximum 120)");
        if (incYear) label += " - year of incorporation";
        gaps.filter((g) => g[0] > 120).forEach(([g, a, b]) => problems.push("gap of " + g + " days between " + U.fmt(a) + " and " + U.fmt(b) + " (maximum 120)"));
        out.push(item({ company: name, companyId: co.id, fy: label, key: "BM", compliance: "Board meetings - frequency and gap", provision: L.RULES.BM.provision, status: problems.length ? S.BREACH : S.COMPLIANT, note: inYear.length + " meeting(s). " + (problems.length ? problems.join("; ") : "Count and gaps in order.") }));
      }
    }
    if (dates.length && !relaxedRegime) {
      const last = dates[dates.length - 1];
      const nxt = U.addDays(last, 120);
      const [st, late] = E.status("BM", nxt, null, asOn, null, 0);
      out.push(item({ company: name, companyId: co.id, key: "BM", compliance: "Next Board meeting to be held by", provision: "Section 173(1)", due: nxt, status: st, daysLate: late, note: "Last meeting on " + U.fmt(last) + "; not more than 120 days to intervene." }));
    }
    const fys = {};
    dates.forEach((d) => { const k = U.iso(U.fyEndFor(d)); (fys[k] = fys[k] || []).push(d); });
    Object.keys(fys).sort().slice(-2).forEach((k) => {
      const first = fys[k][0];
      const m = byDate[U.iso(first)];
      const taken = E.mbp1Noted(m);
      out.push(item({ company: name, companyId: co.id, fy: U.fyLabel(P(k)), key: "MBP-1", compliance: "MBP-1 disclosures taken on record", form: "MBP-1", provision: L.RULES["MBP-1"].provision, due: first, status: taken ? S.COMPLIANT : S.BREACH, note: "First Board meeting of FY " + U.fyLabel(P(k)) + " on " + U.fmt(first) + ": " + (taken ? "MBP-1 noted." : "MBP-1 not recorded."), ref: { table: "meetings", id: m.id } }));
    });
    dates.forEach((d) => {
      if (U.diff(asOn, d) > 400) return;
      const m = byDate[U.iso(d)];
      out.push(minutesItem(co, m, d, asOn, "Board meeting"));
    });
    return out;
  };
  function minutesItem(co, m, d, asOn, what) {
    const signed = P(m.minutesSigned);
    const due = U.addDays(d, 30);
    let st, note;
    if (signed) { st = signed <= due ? S.COMPLIANT : S.BREACH; note = "Minutes signed " + U.fmt(signed) + "."; }
    else if (asOn > due) { st = S.BREACH; note = "Minutes not recorded as signed."; }
    else { st = S.DUE_SOON; note = "Minutes to be signed."; }
    return item({ company: co.name, companyId: co.id, fy: U.fmt(d), key: "MIN", compliance: "Minutes of " + what + " " + U.fmt(d), provision: "Section 118(1)", due, status: st, filedOn: signed, note, ref: { table: "meetings", id: m.id, field: "minutesSigned" } });
  }

  /* ------------------------------------------------------------------ event filings from meetings */
  E.meetingEventItems = function (db, co, meetings, asOn) {
    const out = [];
    const cap = +co.nominalCapital || 0;
    meetings.forEach((m) => {
      if (!m.date) return;
      const md = P(m.date);
      const fy = U.fyLabel(U.fyEndFor(md));
      if (m.type !== "BM" && U.diff(asOn, md) <= 400) out.push(minutesItem(co, m, md, asOn, (m.type === "AGM" ? "AGM" : "EGM")));
      (m.agenda || []).forEach((e, i) => {
        const it = CD.AGENDA.byId[e.itemId];
        if (!it) return;
        const c = CD.DOCS.ctx(db, m, e);
        (it.filings ? it.filings(c) : []).forEach((f) => {
          const key = f.form + "#" + i;
          const due = U.addDays(md, f.days);
          const filed = P((m.filed || {})[key]);
          const [st, late, fee] = E.status(f.form, due, filed, asOn, null, cap);
          if (U.diff(asOn, due) > 400 && filed) return;
          out.push(item({ company: co.name, companyId: co.id, fy, key: f.form, compliance: (L.RULES[f.form] ? L.RULES[f.form].title : f.form) + " - " + CD.AGENDA.heading(it, c), form: f.form, provision: f.provision, due, status: st, filedOn: filed, daysLate: late, addlFee: fee, note: f.days + " days from " + (m.type === "BM" ? "Board meeting" : m.type) + " on " + U.fmt(md) + ". " + (f.note || ""), ref: { table: "meetings", id: m.id, filedKey: key } }));
        });
        (it.checks ? it.checks(c) : []).forEach((msg) => out.push(item({ company: co.name, companyId: co.id, fy, key: "CHK", compliance: CD.AGENDA.heading(it, c), provision: it.provision, due: md, status: S.BREACH, note: msg, ref: { table: "meetings", id: m.id } })));
      });
    });
    return out;
  };

  /* ------------------------------------------------------------------ director and KMP events */
  E.nextAgmAfter = function (db, co, d) {
    const held = db.fyRecords.filter((r) => r.companyId === co.id && r.agmDate && P(r.agmDate) > d).map((r) => P(r.agmDate)).sort((a, b) => a - b);
    if (held.length) return [held[0], "next AGM held on " + U.fmt(held[0])];
    const fe = U.fyEndFor(d);
    const prevFyEnd = U.date(fe.getUTCFullYear() - 1, 3, 31);
    let due = U.addMonths(prevFyEnd, 6);
    if (d > due) due = U.addMonths(fe, 6);
    return [due, "last date for the next AGM (" + U.fmt(due) + ")"];
  };

  E.positionEventItems = function (db, co, asOn) {
    const out = [];
    const cap = +co.nominalCapital || 0;
    const isPublic = co.category === "Public";
    db.positions.filter((p) => p.companyId === co.id).forEach((p) => {
      const pr = db.persons.find((x) => x.id === p.personId);
      if (!pr) return;
      const filedMap = p.filed || {};
      const events = [];
      const firstDes = (p.history || []).length ? p.history[0].from || p.designation : p.designation;
      if (p.appointedOn) events.push({ key: "appt", date: P(p.appointedOn), what: "Appointment of " + pr.name + " as " + firstDes, des: firstDes });
      (p.history || []).forEach((h, i) => events.push({ key: "chg" + i, date: P(h.date), what: "Change in designation of " + pr.name + " to " + h.to, des: h.to }));
      if (p.ceasedOn) events.push({ key: "cease", date: P(p.ceasedOn), what: "Cessation of " + pr.name + " (" + (p.ceaseReason || "") + ")", des: null });
      events.forEach((ev) => {
        if (!ev.date || U.diff(asOn, ev.date) > 400) return;
        const fy = U.fyLabel(U.fyEndFor(ev.date));
        const k12 = "DIR-12#" + ev.key;
        const due = U.addDays(ev.date, 30);
        const filed = P(filedMap[k12]);
        const [st, late, fee] = E.status("DIR-12", due, filed, asOn, null, cap);
        out.push(item({ company: co.name, companyId: co.id, fy, key: "DIR-12", compliance: "DIR-12 - " + ev.what, form: "DIR-12", provision: L.RULES["DIR-12"].provision, due, status: st, filedOn: filed, daysLate: late, addlFee: fee, note: "30 days from " + U.fmt(ev.date) + ".", ref: { table: "positions", id: p.id, filedKey: k12 } }));
        if (ev.des && L.MANAGERIAL.includes(ev.des) && isPublic) {
          const kmr = "MR-1#" + ev.key;
          const due60 = U.addDays(ev.date, 60);
          const f60 = P(filedMap[kmr]);
          const [s2, l2, fee2] = E.status("MR-1", due60, f60, asOn, null, cap);
          out.push(item({ company: co.name, companyId: co.id, fy, key: "MR-1", compliance: "MR-1 - " + ev.what, form: "MR-1", provision: L.RULES["MR-1"].provision, due: due60, status: s2, filedOn: f60, daysLate: l2, addlFee: fee2, note: "60 days from appointment.", ref: { table: "positions", id: p.id, filedKey: kmr } }));
        }
        if (ev.key === "appt" && L.isDirector(firstDes) && !p.dir2)
          out.push(item({ company: co.name, companyId: co.id, fy, key: "DIR-2", compliance: "DIR-2 consent of " + pr.name, form: "DIR-2", provision: L.RULES["DIR-2"].provision, due: ev.date, status: S.BREACH, note: "Consent in DIR-2 not on record.", ref: { table: "positions", id: p.id } }));
      });
      /* additional director to be regularised at the next AGM */
      const curDes = CD.DOCS.designationOn(p, U.iso(asOn));
      if (curDes === "Additional Director" && !p.ceasedOn && p.appointedOn) {
        const [due, why] = E.nextAgmAfter(db, co, P(p.appointedOn));
        const late = U.diff(asOn, due);
        const st = late > 0 ? S.BREACH : -late <= DUE_SOON_DAYS ? S.DUE_SOON : S.UPCOMING;
        out.push(item({ company: co.name, companyId: co.id, fy: U.fyLabel(U.fyEndFor(due)), key: "S161", compliance: "Regularise additional director " + pr.name, provision: L.RULES.S161.provision, due, status: st, daysLate: Math.max(late, 0), note: "Holds office up to the " + why + ". " + (late > 0 ? "Office vacated if not regularised - record cessation or regularisation." : "Place before members for appointment as director."), ref: { table: "positions", id: p.id } }));
      }
    });
    return out;
  };

  /* ------------------------------------------------------------------ Board composition and KMP */
  E.compositionItems = function (db, co, asOn) {
    const out = [];
    const on = U.iso(asOn);
    const act = CD.DOCS.activePositions(db, co.id, on);
    const dirs = act.filter((p) => L.isDirector(CD.DOCS.designationOn(p, on)));
    const persons = (ps) => ps.map((p) => db.persons.find((x) => x.id === p.personId)).filter(Boolean);
    const min = co.category === "Public" ? 3 : co.category === "OPC" ? 1 : 2;
    const R = L.RULES.S149;
    const add = (comp, ok, note, prov) => out.push(item({ company: co.name, companyId: co.id, key: "S149", compliance: comp, provision: prov || R.provision, status: ok ? S.COMPLIANT : S.BREACH, note }));
    add("Minimum number of directors", dirs.length >= min, dirs.length + " director(s) in office; minimum " + min + " for a " + (co.category === "OPC" ? "One Person Company" : co.category.toLowerCase() + " company") + ".", "Section 149(1)(a)");
    add("Resident director", persons(dirs).some((p) => p.resident !== false), "At least one director who has stayed in India for 182 days or more in the financial year.", "Section 149(3)");
    const paid = +co.paidUpCapital || 0, turnover = +co.turnover || 0;
    if (co.category === "Public") {
      if (co.listed || paid >= 1e8 || turnover >= 1e9) {
        const ids = dirs.filter((p) => CD.DOCS.designationOn(p, on) === "Independent Director" || p.category === "Independent").length;
        add("Independent directors", ids >= 2, ids + " independent director(s); at least two required (Rule 4 thresholds: paid-up Rs. 10 crore / turnover Rs. 100 crore / borrowings Rs. 50 crore - verify).", "Section 149(4); Rule 4, Appointment Rules");
      }
      if (co.listed || paid >= 1e9 || turnover >= 3e9) add("Woman director", persons(dirs).some((p) => p.woman), "At least one woman director (Rule 3 thresholds: paid-up Rs. 100 crore / turnover Rs. 300 crore - verify).", "Second proviso to section 149(1); Rule 3");
    }
    const des = act.map((p) => CD.DOCS.designationOn(p, on));
    if (co.listed || (co.category === "Public" && paid >= 1e8)) {
      const miss = [];
      if (!des.some((d) => ["Managing Director", "Chief Executive Officer", "Manager", "Whole-time Director"].includes(d))) miss.push("MD/CEO/Manager or WTD");
      if (!des.includes("Company Secretary")) miss.push("Company Secretary");
      if (!des.includes("Chief Financial Officer")) miss.push("CFO");
      out.push(item({ company: co.name, companyId: co.id, key: "S203", compliance: "Whole-time KMP", provision: L.RULES.S203.provision, status: miss.length ? S.BREACH : S.COMPLIANT, note: miss.length ? "Not appointed: " + miss.join(", ") + "." : "MD/CEO, CS and CFO in office." }));
    } else if (paid >= 1e8) {
      out.push(item({ company: co.name, companyId: co.id, key: "S203", compliance: "Whole-time Company Secretary", provision: "Rule 8A, Managerial Personnel Rules", status: des.includes("Company Secretary") ? S.COMPLIANT : S.BREACH, note: "Paid-up capital Rs. 10 crore or more." }));
    }
    return out;
  };

  /* ------------------------------------------------------------------ directors (persons) */
  E.kycNextDue = (last) => U.date(U.fyEndFor(last).getUTCFullYear() + 2, 6, 30);

  E.directorFindings = function (db, person, asOn, flagged) {
    const nm = person.name, din = person.din || "";
    const out = [];
    const f = (check, provision, status, detail, due) => out.push({ director: nm, din, personId: person.id, check, provision, status, detail, due: due || null });
    const last = P(person.kycLastDate);
    const prov = L.RULES["DIR-3 KYC"].provision;
    if (!last) f("DIR-3 KYC", prov, S.CHECK, "No KYC date recorded. Check DIN status on MCA21.");
    else {
      const due = E.kycNextDue(last);
      if (asOn > due) f("DIR-3 KYC", prov, S.OVERDUE, "Last KYC " + U.fmt(last) + "; was due by " + U.fmt(due) + ". DIN liable to be marked deactivated; late filing fee Rs. " + U.inr(L.DIR3_KYC_LATE_FEE) + ".", due);
      else f("DIR-3 KYC", prov, U.diff(due, asOn) <= DUE_SOON_DAYS ? S.DUE_SOON : S.UPCOMING, "Last KYC " + U.fmt(last) + "; next due by " + U.fmt(due) + ".", due);
    }
    const on = U.iso(asOn);
    const pos = db.positions.filter((p) => p.personId === person.id && (!p.ceasedOn || P(p.ceasedOn) >= asOn) && L.isDirector(CD.DOCS.designationOn(p, on)));
    const coName = (id) => (db.companies.find((c) => c.id === id) || {}).name || "?";
    pos.forEach((p) => f("DIR-8 (" + coName(p.companyId) + ")", L.RULES["DIR-8"].provision, p.dir8 ? S.COMPLIANT : S.BREACH, p.dir8 ? "DIR-8 on record." : "DIR-8 not on record for appointment/re-appointment."));
    let total = 0, pub = 0;
    const types = pos.map((p) => { const c = db.companies.find((x) => x.id === p.companyId) || {}; return c.dormant ? "Dormant" : c.category === "Public" ? "Public" : "Private"; }).concat((person.otherDirectorships || []).map((o) => o.type || "Private"));
    types.forEach((t) => { if (t === "Dormant") return; total++; if (t === "Public" || t === "Private (holding/subsidiary of public)") pub++; });
    const probs = [];
    if (total > 20) probs.push(total + " directorships (limit 20)");
    if (pub > 10) probs.push(pub + " public-company directorships (limit 10)");
    f("Directorship limits", L.RULES.S165.provision, probs.length ? S.BREACH : S.COMPLIANT, probs.length ? probs.join("; ") : total + " counted directorship(s), " + pub + " public. Within limits.");
    const hits = pos.map((p) => coName(p.companyId)).filter((n) => flagged[n]);
    if (hits.length) f("Disqualification risk", L.RULES.S164.provision, S.BREACH, "Director of " + hits.join(", ") + ": " + hits.map((h) => flagged[h]).join("; "));
    return out;
  };

  E.s164Flag = function (items, asOn) {
    const per = {};
    items.forEach((it) => { if ((it.key === "AOC-4" || it.key === "MGT-7") && it.due && it.due < asOn) (per[it.fy] = per[it.fy] || {})[it.key] = !!it.filedOn; });
    const fys = Object.keys(per).sort();
    for (const [key, label] of [["AOC-4", "financial statements"], ["MGT-7", "annual returns"]]) {
      let run = 0;
      for (const fy of fys) {
        if (per[fy][key] === false) { run++; if (run >= 3) return label + " not filed for 3 continuous FYs (up to " + fy + ")"; }
        else run = 0;
      }
    }
    return null;
  };

  /* ------------------------------------------------------------------ whole portfolio */
  E.run = function (db, asOn, opts) {
    opts = opts || {};
    const items = [], flagged = {};
    db.companies.forEach((co) => {
      const recs = db.fyRecords.filter((r) => r.companyId === co.id);
      const mtgs = db.meetings.filter((m) => m.companyId === co.id);
      const annual = E.companyItems(co, recs, asOn, db.relaxations);
      const why = E.s164Flag(annual, asOn);
      if (why) flagged[co.name] = why;
      items.push(...annual, ...E.boardMeetingFindings(co, mtgs, asOn));
      if (!opts.coreOnly) items.push(...E.meetingEventItems(db, co, mtgs, asOn), ...E.positionEventItems(db, co, asOn), ...E.compositionItems(db, co, asOn));
    });
    const directors = [];
    db.persons.forEach((p) => {
      const isDir = db.positions.some((x) => x.personId === p.id && (L.isDirector(x.designation) || (x.history || []).some((h) => L.isDirector(h.to))));
      if (isDir || p.din) directors.push(...E.directorFindings(db, p, asOn, flagged));
    });
    return { items, directors, flagged };
  };

  E.summary = function (items) {
    const s = { [S.OVERDUE]: 0, [S.RELAXED]: 0, [S.DUE_SOON]: 0, [S.BREACH]: 0, [S.FILED_LATE]: 0, fee: 0 };
    items.forEach((i) => { if (i.status in s) s[i.status]++; if (i.status === S.OVERDUE) s.fee += i.addlFee; });
    return s;
  };

  /* multi-year selection: does an item belong to the selected FY? */
  E.inFy = function (it, label) {
    if (!label || label === "all") return true;
    if (/^\d{4}-\d{2}$/.test(it.fy)) return it.fy === label;
    const fe = U.fyEndFromLabel(label);
    const d = it.due || it.filedOn;
    if (d) return U.inFy(d, fe);
    return U.inFy(U.today(), fe);
  };
})((globalThis.CD = globalThis.CD || {}));
