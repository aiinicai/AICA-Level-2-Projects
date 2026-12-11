/* CompliDesk AI - document builders.
   Output is plain text with light markup, editable by the user and exported to Word:
     "# "  centred bold title        "## "  bold heading         "^ "  centred line
     "**...**" whole line bold       "| a | b |" table row        blank line = paragraph gap */
(function (CD) {
  "use strict";
  const U = CD.U, A = CD.AGENDA, L = CD.LAW;
  const D = (CD.DOCS = {});

  /* ---------------------------------------------------------------- context helpers */
  D.company = (db, id) => db.companies.find((c) => c.id === id);
  D.person = (db, id) => db.persons.find((p) => p.id === id);

  /* positions of a company active on a date */
  D.activePositions = function (db, coId, on) {
    const day = on ? U.parse(on) : U.today();
    return db.positions.filter((p) => p.companyId === coId && p.appointedOn && U.parse(p.appointedOn) <= day && (!p.ceasedOn || U.parse(p.ceasedOn) >= day));
  };
  /* designation of a position on a date, using its history of changes */
  D.designationOn = function (pos, on) {
    const day = on ? U.parse(on) : U.today();
    let des = pos.designation;
    const hist = (pos.history || []).slice().sort((a, b) => (a.date < b.date ? -1 : 1));
    if (hist.length) {
      des = hist[0].from || des;
      hist.forEach((h) => { if (U.parse(h.date) <= day) des = h.to; });
    }
    return des;
  };
  D.directorsOn = (db, coId, on) => D.activePositions(db, coId, on).filter((p) => L.isDirector(D.designationOn(p, on)));

  D.ctx = function (db, m, entry) {
    const co = D.company(db, m.companyId);
    return {
      db, co, m, p: (entry && entry.params) || {}, U,
      person: (id) => {
        const pr = D.person(db, id);
        if (!pr) return null;
        const pos = db.positions.find((x) => x.personId === id && x.companyId === m.companyId);
        return { name: pr.name, din: pr.din, woman: !!pr.woman, designation: pos ? D.designationOn(pos, m.date) : "" };
      },
    };
  };
  /* he/she wording from the person named in the item */
  D.pron = function (c, text) {
    if (!text) return text;
    const pid = c.p.person;
    const pr = pid && c.person(pid);
    if (!pr) return text;
    const w = pr.woman;
    return text.replace(/himself\/herself/g, w ? "herself" : "himself").replace(/him\/her/g, w ? "her" : "him").replace(/his\/her/g, w ? "her" : "his").replace(/He\/She/g, w ? "She" : "He").replace(/he\/she/g, w ? "she" : "he");
  };
  D.res = (it, c) => (it.resolution ? D.pron(c, it.resolution(c)) : null);
  D.min = (it, c) => (it.minute ? D.pron(c, it.minute(c)) : "");
  D.expl = (it, c) => (it.explanatory ? D.pron(c, it.explanatory(c)) : "");
  const head = (co) => ["# " + co.name.toUpperCase(), "^ CIN: " + (co.cin || "[CIN]"), "^ Registered Office: " + (co.registeredOffice || "[address]"), ""];
  const venue = (m, co) => m.venue || co.registeredOffice || "[venue]";
  const gmName = (m) => (m.type === "AGM" ? U.ordinal(m.number) + " ANNUAL GENERAL MEETING" : "EXTRA-ORDINARY GENERAL MEETING");
  const bmName = (m) => (m.number ? U.ordinal(m.number) + " " : "") + "MEETING OF THE BOARD OF DIRECTORS";
  const signBlock = (db, co, id, place, date) => {
    const p = D.person(db, id);
    return ["", "For " + co.name.toUpperCase(), "", "", (p ? p.name : "[Name]"), D.desigLabel(db, co.id, id, date), "DIN: " + ((p && p.din) || "[DIN]"), "Place: " + (place || "[place]"), "Date: " + (date ? U.fmt(date) : "[date]")];
  };
  D.desigLabel = function (db, coId, personId, on) {
    const pos = db.positions.find((x) => x.personId === personId && x.companyId === coId);
    return pos ? D.designationOn(pos, on) : "Director";
  };

  /* ---------------------------------------------------------------- notices */
  D.notice = function (db, m) {
    const co = D.company(db, m.companyId);
    const set = db.settings || {};
    const out = head(co);
    if (m.type === "BM") {
      out.push("# NOTICE OF " + bmName(m));
      out.push("To,", "The Board of Directors,", co.name, "");
      out.push("NOTICE is hereby given, pursuant to section 173(3) of the Companies Act, 2013 and Secretarial Standard SS-1, that the " + bmName(m).toLowerCase() + " of " + co.name + " will be held on " + U.longDate(m.date) + " at " + (m.time || "[time]") + " at " + venue(m, co) + (m.vc ? ", with the facility to participate through video conferencing (section 173(2))" : "") + ", to transact the business set out in the agenda below.", "");
      out.push("## AGENDA");
      (m.agenda || []).forEach((e, i) => {
        const it = A.byId[e.itemId];
        if (it) out.push((i + 1) + ". " + A.heading(it, D.ctx(db, m, e)) + (A.resType(it, D.ctx(db, m, e)) === "Noting" ? " (to note)" : " (to consider and approve)"));
      });
      out.push("", "The notes on agenda and draft resolutions are enclosed. Directors are requested to attend the meeting or convey leave of absence.");
      out.push(...signBlock(db, co, m.signatoryId || m.chairId, set.place, m.noticeDate));
      const nd = m.noticeDate && U.parse(m.noticeDate);
      if (nd && m.date && U.diff(U.parse(m.date), nd) < 7) out.push("", "[Internal - delete before sending] Notice is less than 7 days: the meeting can be called at shorter notice only to transact urgent business, with at least one independent director present, if any (proviso to section 173(3)).");
      return out.join("\n");
    }
    out.push("# NOTICE");
    out.push("NOTICE is hereby given that the " + (m.type === "AGM" ? U.ordinal(m.number) + " Annual General Meeting" : "Extra-ordinary General Meeting") + " of the Members of " + co.name + " will be held on " + U.longDate(m.date) + " at " + (m.time || "[time]") + " at " + venue(m, co) + " to transact the following business:", "");
    const ord = [], spl = [];
    (m.agenda || []).forEach((e) => {
      const it = A.byId[e.itemId];
      if (!it) return;
      (it.business === "ordinary" && m.type === "AGM" ? ord : spl).push(e);
    });
    let n = 1;
    const one = (e) => {
      const it = A.byId[e.itemId], c = D.ctx(db, m, e);
      out.push(n++ + ". " + A.heading(it, c) + ":");
      out.push("To consider and, if thought fit, to pass with or without modification(s), the following resolution as an " + A.resType(it, c) + " Resolution:");
      out.push("\"" + D.res(it, c) + "\"", "");
    };
    if (ord.length) { out.push("## ORDINARY BUSINESS"); ord.forEach(one); }
    if (spl.length) { out.push("## SPECIAL BUSINESS"); spl.forEach(one); }
    out.push("By Order of the Board of Directors");
    out.push(...signBlock(db, co, m.signatoryId || m.chairId, set.place, m.noticeDate));
    out.push("", "## NOTES");
    const notes = [
      "A member entitled to attend and vote at the meeting is entitled to appoint a proxy to attend and vote instead of himself/herself, and the proxy need not be a member of the Company (section 105). The instrument appointing a proxy in Form MGT-11 must be deposited at the registered office not less than 48 hours before the commencement of the meeting.",
      "Corporate members intending to send their authorised representatives are requested to send a certified copy of the Board resolution under section 113.",
    ];
    if (spl.length) notes.push("The explanatory statement under section 102(1) of the Companies Act, 2013 in respect of the special business is annexed.");
    notes.push("Members are requested to bring the attendance slip duly filled in. A route map to the venue is annexed (Secretarial Standard SS-2).");
    if (m.shortNotice) notes.push("This meeting is called at shorter notice with the consent of members as required by the proviso to section 101(1).");
    notes.forEach((t, i) => out.push(i + 1 + ". " + t));
    if (spl.length) {
      out.push("", "## EXPLANATORY STATEMENT PURSUANT TO SECTION 102(1) OF THE COMPANIES ACT, 2013");
      let k = ord.length + 1;
      spl.forEach((e) => {
        const it = A.byId[e.itemId], c = D.ctx(db, m, e);
        out.push("**Item No. " + k++ + "**", D.expl(it, c) || "[Explanatory statement - material facts, nature of concern or interest of directors and KMP.]", "");
      });
    }
    const nd = m.noticeDate && U.parse(m.noticeDate);
    if (nd && m.date) {
      const by = U.addDays(U.parse(m.date), -22);
      out.push("", "[Internal - delete before sending] Section 101(1): 21 clear days. Send by e-mail on or before " + U.fmt(by) + "; by post on or before " + U.fmt(U.addDays(by, -2)) + "." + (nd > by && !m.shortNotice ? " The notice date entered is later than this - obtain consent for shorter notice (95% of members entitled to vote)." : ""));
    }
    return out.join("\n");
  };

  /* ---------------------------------------------------------------- minutes */
  function quorumLine(db, m, co) {
    if (m.type === "BM") {
      const board = D.directorsOn(db, co.id, m.date).filter((p) => p.appointedOn < m.date);
      const strength = board.length;
      const q = Math.max(2, Math.ceil(strength / 3));
      const present = (m.presentIds || []).filter((id) => board.some((p) => p.personId === id)).length;
      return { ok: present >= q, text: "The requisite quorum being present in terms of section 174 of the Companies Act, 2013 (" + present + " of " + strength + " directors present; quorum " + q + "), the Chairperson called the meeting to order." };
    }
    const need = co.category === "Public" ? (m.members > 5000 ? 30 : m.members > 1000 ? 15 : 5) : 2;
    const present = +m.membersPresent || 0;
    return { ok: present >= need, text: "The Chairperson ascertained that the requisite quorum under section 103 of the Companies Act, 2013 was present (" + present + " members present in person; quorum " + need + "), and called the meeting to order." };
  }
  D.quorumOk = (db, m) => quorumLine(db, m, D.company(db, m.companyId)).ok;

  D.minutes = function (db, m) {
    const co = D.company(db, m.companyId);
    const set = db.settings || {};
    const out = head(co);
    const chair = D.person(db, m.chairId);
    const title = (m.type === "BM" ? "MINUTES OF THE " + bmName(m) : "MINUTES OF THE " + gmName(m) + " OF THE MEMBERS") + " OF " + co.name.toUpperCase() + " HELD ON " + U.longDate(m.date).toUpperCase() + " AT " + (m.time || "[TIME]").toUpperCase() + " AT " + venue(m, co).toUpperCase();
    out.push("**" + title + "**", "");
    out.push("## PRESENT");
    const present = (m.presentIds || []).slice().sort((a, b) => (a === m.chairId ? -1 : b === m.chairId ? 1 : 0)).map((id) => D.person(db, id)).filter(Boolean);
    present.forEach((p, i) => out.push(i + 1 + ". " + p.name + " - " + D.desigLabel(db, co.id, p.id, m.date) + (p.id === m.chairId ? " (Chairperson)" : "")));
    if (m.type !== "BM") out.push("Members present in person: " + (m.membersPresent || "[__]") + "; by proxy: " + (m.proxies || 0) + "; authorised representatives: " + (m.reps || 0) + ".");
    if (m.inAttendance) out.push("", "## IN ATTENDANCE", m.inAttendance);
    out.push("");
    let n = 1;
    out.push("## " + n++ + ". CHAIRPERSON");
    out.push((chair ? chair.name : "[Chairperson]") + " took the Chair" + (m.type === "BM" ? "" : " in terms of section 104 and the Articles of Association") + ". " + quorumLine(db, m, co).text, "");
    if (m.type === "BM") {
      out.push("## " + n++ + ". LEAVE OF ABSENCE");
      const lv = (m.leaveIds || []).map((id) => D.person(db, id)).filter(Boolean);
      out.push(lv.length ? "Leave of absence was granted to " + lv.map((p) => p.name).join(", ") + ", who had requested for the same." : "All the directors were present; no leave of absence was sought.", "");
    } else {
      out.push("## " + n++ + ". NOTICE");
      const hasSpecial = (m.agenda || []).some((e) => A.byId[e.itemId] && !(A.byId[e.itemId].business === "ordinary" && m.type === "AGM"));
      out.push(hasSpecial ? "With the consent of the members present, the notice convening the meeting and the explanatory statement under section 102 were taken as read." : "With the consent of the members present, the notice convening the meeting was taken as read.");
      if (m.type === "AGM") out.push("The Auditors' Report on the financial statements was taken as read, there being no qualification, observation or comment requiring to be read under section 145.");
      out.push("");
    }
    (m.agenda || []).forEach((e) => {
      const it = A.byId[e.itemId];
      if (!it) return;
      const c = D.ctx(db, m, e);
      out.push("## " + n++ + ". " + A.heading(it, c).toUpperCase());
      const narrative = D.min(it, c);
      if (narrative) out.push(narrative);
      const res = D.res(it, c);
      if (res) {
        if (m.type === "BM") out.push("After discussion, the Board passed the following resolution unanimously:");
        out.push("\"" + res + "\"");
        if (m.type !== "BM") out.push("The resolution was put to vote by show of hands and was declared carried " + (e.voteNote || "unanimously") + " as an " + A.resType(it, c) + " Resolution.");
      }
      out.push("");
    });
    out.push("## " + n++ + ". VOTE OF THANKS");
    out.push("There being no other business to transact, the meeting concluded at " + (m.endTime || "[time]") + " with a vote of thanks to the Chair.", "");
    out.push("", "", "CHAIRPERSON", "Date of entry in minute book: " + (m.minutesSigned ? U.fmt(m.minutesSigned) : "[within 30 days of the meeting - section 118(1)]"), "Place: " + (set.place || "[place]"));
    return out.join("\n");
  };

  /* ---------------------------------------------------------------- extract / certified true copy */
  D.extract = function (db, m, idx, signatoryId) {
    const co = D.company(db, m.companyId);
    const e = (m.agenda || [])[idx];
    const it = e && A.byId[e.itemId];
    if (!it || !it.resolution) return "";
    const c = D.ctx(db, m, e);
    const out = head(co);
    const body = m.type === "BM" ? "THE BOARD OF DIRECTORS" : "THE MEMBERS";
    const mt = m.type === "BM" ? bmName(m) : gmName(m);
    out.push("**CERTIFIED TRUE COPY OF THE " + (m.type === "BM" ? "RESOLUTION" : A.resType(it, c).toUpperCase() + " RESOLUTION") + " PASSED BY " + body + " OF " + co.name.toUpperCase() + " AT THE " + mt + (m.type === "BM" ? "" : " OF THE MEMBERS") + " HELD ON " + U.longDate(m.date).toUpperCase() + " AT " + venue(m, co).toUpperCase() + "**", "");
    out.push("**" + A.heading(it, c).toUpperCase() + "**");
    out.push("\"" + D.res(it, c) + "\"", "");
    out.push("Certified to be true");
    out.push(...signBlock(db, co, signatoryId || m.signatoryId || m.chairId, (db.settings || {}).place, null).slice(0, 8));
    out.push("Date: [date]");
    return out.join("\n");
  };

  /* ---------------------------------------------------------------- Board's report */
  D.reportMode = (co) => (co.category === "OPC" || co.small ? "abridged" : "full");

  D.boardsReport = function (db, coId, fyEndIso) {
    const co = D.company(db, coId);
    const fyEnd = U.parse(fyEndIso);
    const fy = U.fyLabel(fyEnd);
    const rec = db.fyRecords.find((r) => r.companyId === coId && r.fyEnd === fyEndIso) || {};
    const br = rec.br || {};
    const fin = rec.financials || {};
    const mode = D.reportMode(co);
    const set = db.settings || {};
    const out = [];
    out.push("# BOARD'S REPORT", "^ " + co.name.toUpperCase(), "");
    out.push("To,", "The Members,", co.name, "");
    out.push("Your Directors present the " + (br.reportNo ? U.ordinal(br.reportNo) + " " : "") + "Board's Report of the Company together with the audited financial statements for the financial year ended " + U.fmt(fyEnd) + (mode === "abridged" ? ". As the Company is " + (co.category === "OPC" ? "a One Person Company" : "a small company") + ", this report contains the abridged particulars prescribed by Rule 8A of the Companies (Accounts) Rules, 2014 under the proviso to section 134(3)." : "."), "");
    let s = 1;
    const sec = (t) => out.push("## " + s++ + ". " + t);

    sec("FINANCIAL SUMMARY / HIGHLIGHTS");
    out.push("(Amount in Rs.)");
    const rows = [["Revenue from operations", "revenue"], ["Other income", "otherIncome"], ["Total expenses", "expenses"], ["Profit / (loss) before tax", "pbt"], ["Tax expense", "tax"], ["Profit / (loss) for the year", "pat"]];
    out.push("| Particulars | FY " + fy + " | FY " + U.fyLabel(U.date(fyEnd.getUTCFullYear() - 1, 3, 31)) + " |");
    rows.forEach(([lab, k]) => out.push("| " + lab + " | " + (fin[k] != null && fin[k] !== "" ? U.inr(fin[k]) : "-") + " | " + (fin["prev_" + k] != null && fin["prev_" + k] !== "" ? U.inr(fin["prev_" + k]) : "-") + " |"));
    out.push("");

    sec("STATE OF THE COMPANY'S AFFAIRS");
    out.push(br.affairs || "During the year under review, the Company's revenue from operations was Rs. " + U.inr(fin.revenue || 0) + " as against Rs. " + U.inr(fin.prev_revenue || 0) + " in the previous year, and the profit after tax was Rs. " + U.inr(fin.pat || 0) + " as against Rs. " + U.inr(fin.prev_pat || 0) + ". [Describe operations and outlook.]", "");

    if (mode === "full") {
      sec("DIVIDEND AND TRANSFER TO RESERVES");
      out.push((br.dividend ? "The Board recommends a dividend of " + br.dividend + "." : "The Board does not recommend any dividend for the year.") + " " + (br.reserves ? br.reserves : "No amount is proposed to be transferred to reserves."), "");
    }
    sec("CHANGE IN THE NATURE OF BUSINESS");
    out.push(br.natureChange || "There was no change in the nature of business of the Company during the year.", "");
    sec("MATERIAL CHANGES AND COMMITMENTS AFTER THE END OF THE YEAR");
    out.push(br.materialChanges || "No material changes and commitments affecting the financial position of the Company have occurred between the end of the financial year and the date of this report.", "");

    /* directors and KMP: automatic from the register */
    sec("DIRECTORS AND KEY MANAGERIAL PERSONNEL");
    const ev = [];
    db.positions.filter((p) => p.companyId === coId).forEach((p) => {
      const pr = D.person(db, p.personId);
      if (!pr) return;
      const ap = p.appointedOn && U.parse(p.appointedOn);
      if (U.inFy(ap, fyEnd)) ev.push([ap, pr.name + " was appointed as " + ((p.history || []).length ? p.history[0].from || p.designation : p.designation) + " with effect from " + U.fmt(ap) + "."]);
      (p.history || []).forEach((h) => { const hd = U.parse(h.date); if (U.inFy(hd, fyEnd)) ev.push([hd, pr.name + " was re-designated from " + h.from + " to " + h.to + " with effect from " + U.fmt(hd) + "."]); });
      const cd = p.ceasedOn && U.parse(p.ceasedOn);
      if (U.inFy(cd, fyEnd)) ev.push([cd, pr.name + " ceased to be " + D.designationOn(p, p.ceasedOn) + " with effect from " + U.fmt(cd) + (p.ceaseReason ? " (" + p.ceaseReason.replace(/ \(.*\)/, "").toLowerCase() + ")" : "") + "."]);
    });
    ev.sort((a, b) => a[0] - b[0]);
    const cur = D.activePositions(db, coId, fyEndIso).map((p) => D.person(db, p.personId).name + " (" + D.designationOn(p, fyEndIso) + ")");
    out.push("As on " + U.fmt(fyEnd) + ", the Board and KMP comprised: " + (cur.join(", ") || "[list]") + ".");
    out.push(ev.length ? "Changes during the year: " + ev.map((x) => x[1]).join(" ") : "There was no change in the directors or key managerial personnel during the year.");
    if (mode === "full" && co.category === "Public") out.push(br.rotation || "[Director(s) retiring by rotation at the ensuing AGM under section 152(6).]");
    out.push("");

    /* meetings: automatic from the meetings register */
    sec("NUMBER OF MEETINGS OF THE BOARD");
    const bms = db.meetings.filter((m) => m.companyId === coId && m.type === "BM" && U.inFy(U.parse(m.date), fyEnd)).sort((a, b) => (a.date < b.date ? -1 : 1));
    const allBm = db.meetings.filter((m) => m.companyId === coId && m.type === "BM" && m.date).map((m) => U.parse(m.date)).sort((a, b) => a - b);
    const longGaps = [];
    for (let i = 1; i < allBm.length; i++) if (U.inFy(allBm[i], fyEnd) && U.diff(allBm[i], allBm[i - 1]) > 120) longGaps.push(U.diff(allBm[i], allBm[i - 1]) + " days between " + U.fmt(allBm[i - 1]) + " and " + U.fmt(allBm[i]));
    const relaxed = co.category === "OPC" || co.small || co.dormant || co.startup;
    const gapText = co.category === "OPC" && co.oneDirector ? "" : relaxed ? "At least one meeting was required in each half of the calendar year under section 173(5)." : longGaps.length ? "The gap of " + longGaps.join("; ") + " exceeded 120 days prescribed under section 173(1). [State reasons / corrective action.]" : "The intervening gap between meetings did not exceed 120 days as prescribed under section 173(1) of the Companies Act, 2013.";
    out.push("The Board met " + U.words(bms.length).toLowerCase() + " (" + bms.length + ") times during the financial year" + (bms.length ? ", on " + bms.map((m) => U.fmt(m.date)).join(", ") : "") + ". " + gapText, "");

    sec("ANNUAL RETURN");
    out.push(br.webLink ? "The annual return referred to in section 92(3) is placed on the website of the Company at " + br.webLink + "." : "The Company does not have a website; hence the requirement of placing the annual return under section 92(3) on the website is not applicable. [Verify]", "");

    sec("DIRECTORS' RESPONSIBILITY STATEMENT");
    out.push("Pursuant to section 134(5) of the Companies Act, 2013, the Board of Directors, to the best of their knowledge and ability, confirm that:");
    out.push("(a) in the preparation of the annual accounts, the applicable accounting standards had been followed along with proper explanation relating to material departures;");
    out.push("(b) the directors had selected such accounting policies and applied them consistently and made judgments and estimates that are reasonable and prudent so as to give a true and fair view of the state of affairs of the Company at the end of the financial year and of the profit and loss of the Company for that period;");
    out.push("(c) the directors had taken proper and sufficient care for the maintenance of adequate accounting records in accordance with the provisions of the Act for safeguarding the assets of the Company and for preventing and detecting fraud and other irregularities;");
    out.push("(d) the directors had prepared the annual accounts on a going concern basis; and");
    if (co.listed) out.push("(e) the directors had laid down internal financial controls to be followed by the Company and that such internal financial controls are adequate and were operating effectively; and");
    out.push("(" + (co.listed ? "f" : "e") + ") the directors had devised proper systems to ensure compliance with the provisions of all applicable laws and that such systems were adequate and operating effectively.", "");

    sec("STATUTORY AUDITORS AND AUDITORS' REPORT");
    out.push((br.auditor || "M/s [firm], Chartered Accountants (FRN [FRN]), are the Statutory Auditors of the Company.") + " " + (br.qualifications || "The Auditors' Report does not contain any qualification, reservation, adverse remark or disclaimer."), "");
    sec("FRAUDS REPORTED BY AUDITORS");
    out.push(br.fraud || "No fraud has been reported by the auditors under section 143(12) of the Companies Act, 2013.", "");
    sec("RELATED PARTY TRANSACTIONS");
    out.push(br.rpt || "There were no contracts or arrangements with related parties referred to in section 188(1) during the year; hence disclosure in Form AOC-2 is not applicable.", "");
    sec("SIGNIFICANT AND MATERIAL ORDERS");
    out.push(br.orders || "No significant and material orders were passed by the regulators, courts or tribunals impacting the going concern status and the Company's operations in future.", "");

    if (mode === "full") {
      sec("LOANS, GUARANTEES AND INVESTMENTS");
      out.push(br.loans || "The Company has not given any loan or guarantee or made any investment covered under section 186 during the year.", "");
      sec("DEPOSITS");
      out.push(br.deposits || "The Company has not accepted any deposits within the meaning of Chapter V of the Companies Act, 2013.", "");
      sec("SUBSIDIARIES, JOINT VENTURES AND ASSOCIATES");
      out.push(br.subsidiaries || "The Company does not have any subsidiary, joint venture or associate company, and no company became or ceased to be one during the year.", "");
      sec("CONSERVATION OF ENERGY, TECHNOLOGY ABSORPTION, FOREIGN EXCHANGE");
      out.push(br.energy || "The particulars under section 134(3)(m) read with Rule 8(3) of the Companies (Accounts) Rules, 2014: [conservation of energy and technology absorption - state steps taken]. Foreign exchange earnings: Rs. " + U.inr(br.fxEarn || 0) + "; outgo: Rs. " + U.inr(br.fxOut || 0) + ".", "");
      sec("RISK MANAGEMENT");
      out.push(br.risk || "The Board has identified the elements of risk which may threaten the existence of the Company and has put in place a risk management framework.", "");
      sec("CORPORATE SOCIAL RESPONSIBILITY");
      out.push(br.csr || "The provisions of section 135 relating to Corporate Social Responsibility are not applicable to the Company. [Verify thresholds.]", "");
      if (co.category === "Public") {
        sec("DECLARATION BY INDEPENDENT DIRECTORS AND BOARD EVALUATION");
        out.push(br.idDeclaration || "[If applicable: statement on declarations under section 149(6) and on annual evaluation under section 134(3)(p).]", "");
      }
      sec("INTERNAL FINANCIAL CONTROLS");
      out.push(br.ifc || "The Company has adequate internal financial controls with reference to the financial statements.", "");
      sec("COST RECORDS");
      out.push(br.cost || "The maintenance of cost records specified by the Central Government under section 148(1) is not applicable to the Company.", "");
      sec("PREVENTION OF SEXUAL HARASSMENT OF WOMEN AT WORKPLACE");
      out.push("The Company has complied with the provisions relating to the constitution of the Internal Complaints Committee under the Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013. Number of complaints received during the year: " + (br.poshReceived || 0) + "; disposed of during the year: " + (br.poshDisposed || 0) + "; cases pending for more than ninety days: " + (br.poshPending || 0) + ".", "");
      sec("COMPLIANCE WITH THE MATERNITY BENEFIT ACT, 1961");
      out.push(br.maternity || "The Company has complied with the provisions relating to the Maternity Benefit Act, 1961.", "");
      sec("INSOLVENCY AND ONE-TIME SETTLEMENT");
      out.push(br.ibc || "No application has been made and no proceeding is pending under the Insolvency and Bankruptcy Code, 2016 during the year. There was no one-time settlement with banks or financial institutions.", "");
      sec("SECRETARIAL STANDARDS");
      out.push("The Company has complied with the applicable Secretarial Standards SS-1 and SS-2 issued by the Institute of Company Secretaries of India.", "");
    }
    sec("ACKNOWLEDGEMENT");
    out.push("Your Directors place on record their appreciation for the support received from the members, bankers, customers, suppliers, employees and the government authorities.", "");
    out.push("For and on behalf of the Board of Directors");
    const sig = (br.signatories || []).length ? br.signatories : D.directorsOn(db, coId, fyEndIso).slice(0, 2).map((p) => p.personId);
    sig.forEach((id) => { const p = D.person(db, id); if (p) out.push("", "", p.name, D.desigLabel(db, coId, id, br.date || fyEndIso), "DIN: " + (p.din || "[DIN]")); });
    out.push("", "Place: " + (set.place || "[place]"), "Date: " + (br.date ? U.fmt(br.date) : "[date]"));
    out.push("", "[Internal - delete before signing] " + (mode === "abridged" ? "Abridged report under Rule 8A, Companies (Accounts) Rules, 2014 (Rule 8(5) does not apply - Rule 8(6))." : "Full report under section 134(3) and Rule 8, Companies (Accounts) Rules, 2014, including the POSH and Maternity Benefit disclosures inserted w.e.f. 14-07-2025.") + " Signed by the chairperson authorised by the Board or by two directors (section 134(6)). Attach Form AOC-2 where related party contracts exist.");
    return out.join("\n");
  };

  /* ---------------------------------------------------------------- markup -> HTML preview */
  D.toHtml = function (text) {
    const esc = U.esc;
    const lines = String(text || "").split("\n");
    const out = [];
    let table = null;
    const flush = () => { if (table) { out.push("<table class='doc-table'>" + table.map((r, i) => "<tr>" + r.map((c) => (i ? "<td>" : "<th>") + esc(c) + (i ? "</td>" : "</th>")).join("") + "</tr>").join("") + "</table>"); table = null; } };
    lines.forEach((l) => {
      if (/^\|.*\|\s*$/.test(l)) { (table = table || []).push(l.trim().slice(1, -1).split("|").map((x) => x.trim())); return; }
      flush();
      if (l.startsWith("# ")) out.push("<h3 class='doc-title'>" + esc(l.slice(2)) + "</h3>");
      else if (l.startsWith("## ")) out.push("<h4>" + esc(l.slice(3)) + "</h4>");
      else if (l.startsWith("^ ")) out.push("<p class='c'>" + esc(l.slice(2)) + "</p>");
      else if (/^\*\*.*\*\*$/.test(l)) out.push("<p><b>" + esc(l.slice(2, -2)) + "</b></p>");
      else if (l.trim() === "") out.push("<p class='gap'></p>");
      else if (/^\[Internal/.test(l)) out.push("<p class='internal'>" + esc(l) + "</p>");
      else out.push("<p>" + esc(l) + "</p>");
    });
    flush();
    return out.join("");
  };
})((globalThis.CD = globalThis.CD || {}));
