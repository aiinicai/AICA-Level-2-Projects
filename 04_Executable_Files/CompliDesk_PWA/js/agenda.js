/* CompliDesk AI - agenda item library.
   Each item drafts the agenda heading, the minute narrative, the resolution and,
   for special business at general meetings, the explanatory statement (s.102).
   filings() returns the ROC filings that the item triggers.
   Drafted on the Companies Act, 2013, the Rules and SS-1 / SS-2. Review every draft. */
(function (CD) {
  "use strict";
  const U = CD.U;
  const A = (CD.AGENDA = {});

  const nm = (c, id) => (c.person(id) ? c.person(id).name : "[name]");
  const din = (c, id) => (c.person(id) && c.person(id).din ? c.person(id).din : "[DIN]");
  const withDin = (c, id) => nm(c, id) + " (DIN: " + din(c, id) + ")";
  const names = (c, ids) => { const a = (ids || []).map((id) => nm(c, id)); return a.length ? (a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a[0]) : "[names]"; };
  const d = (v) => (v ? U.fmt(v) : "[date]");
  const amt = (v) => (v ? U.rupees(v) : "Rs. [amount]");
  const authorise = (c, ids) =>
    "RESOLVED FURTHER THAT " + (ids && ids.length ? names(c, ids) + ", " + (ids.length > 1 ? "Directors of the Company, be and are hereby severally" : "Director of the Company, be and is hereby") : "any Director of the Company be and is hereby") +
    " authorised to sign and file the necessary forms with the Registrar of Companies, to issue certified copies of this resolution and to do all such acts, deeds and things as may be necessary to give effect to this resolution.";
  const shares = (n, fv) => U.inr(n || 0) + " (" + U.words(n || 0) + ") equity shares of Rs. " + U.inr(fv || 10) + "/- each";
  const isPvt = (c) => c.co.category !== "Public";

  const ITEMS = [
    /* ------------------------------------------------------------- Board: routine */
    {
      id: "bm_prev_minutes", types: ["BM"], resType: "Noting", title: "Confirmation of minutes of the previous meeting", provision: "Section 118; SS-1",
      fields: [{ k: "prevDate", label: "Date of previous meeting", type: "date" }],
      minute: (c) => "The minutes of the previous meeting of the Board held on " + d(c.p.prevDate) + ", as circulated to all the directors, were taken as read, confirmed and signed by the Chairperson.",
    },
    {
      id: "bm_disclosures", types: ["BM"], resType: "Noting", title: "Noting of disclosures by directors (MBP-1 and DIR-8)", provision: "Sections 184(1) and 164(2); Rule 9(1), Meetings of Board Rules; Rule 14(1), Appointment Rules", mbp1: true,
      fields: [],
      minute: () => "The Board noted the disclosures of concern or interest in Form MBP-1 under section 184(1) of the Companies Act, 2013 and the intimations in Form DIR-8 under section 164(2) received from all the directors for the financial year, and took them on record.",
    },
    {
      id: "bm_accounts", types: ["BM"], resType: "Board", title: "Approval of audited financial statements and Board's report", provision: "Section 134(1), 134(3), 134(6)",
      fields: [
        { k: "fyEnd", label: "Financial year ended on", type: "date" },
        { k: "signatories", label: "Directors authorised to sign", type: "persons" },
      ],
      minute: (c) => "The audited financial statements of the Company for the financial year ended " + d(c.p.fyEnd) + ", together with the Auditors' Report thereon and the draft Board's Report, were placed before the Board. After discussion, the following resolution was passed:",
      resolution: (c) =>
        "RESOLVED THAT pursuant to section 134 and other applicable provisions, if any, of the Companies Act, 2013, the audited financial statements of the Company for the financial year ended " + d(c.p.fyEnd) + ", comprising the Balance Sheet as at that date, the Statement of Profit and Loss and the Cash Flow Statement (where applicable) for the year then ended and the notes thereto, together with the Auditors' Report thereon, as placed before the Board, be and are hereby approved.\n\n" +
        "RESOLVED FURTHER THAT the Board's Report for the said financial year, as placed before the meeting, be and is hereby approved, and that " + names(c, c.p.signatories) + ", Directors, be and are hereby authorised to sign the financial statements and the Board's Report on behalf of the Board in terms of section 134(1) and 134(6) of the Companies Act, 2013.",
    },
    {
      id: "bm_convene_gm", types: ["BM"], resType: "Board", title: "Convening of general meeting and approval of notice", provision: "Sections 96, 100, 101 and 102",
      fields: [
        { k: "gmType", label: "Meeting", type: "select", options: ["Annual General Meeting", "Extra-ordinary General Meeting"], def: "Annual General Meeting" },
        { k: "gmNo", label: "AGM number (e.g. 11)", type: "number" },
        { k: "gmDate", label: "Date of general meeting", type: "date" },
        { k: "gmTime", label: "Time", type: "text", def: "11:00 A.M." },
        { k: "gmVenue", label: "Venue (blank = registered office)", type: "text" },
        { k: "authorised", label: "Director authorised to issue notice", type: "person" },
      ],
      minute: (c) => "The Chairperson informed the Board that the " + (c.p.gmType || "general meeting") + " of the Company is required to be convened. The draft notice, together with the explanatory statement for special business, was placed before the Board.",
      resolution: (c) => {
        const gm = c.p.gmType === "Extra-ordinary General Meeting" ? "an Extra-ordinary General Meeting" : "the " + U.ordinal(c.p.gmNo) + " Annual General Meeting";
        return "RESOLVED THAT pursuant to sections " + (c.p.gmType === "Extra-ordinary General Meeting" ? "100" : "96") + ", 101 and 102 and other applicable provisions, if any, of the Companies Act, 2013, " + gm + " of the members of the Company be held on " + U.longDate(c.p.gmDate) + " at " + (c.p.gmTime || "[time]") + " at " + (c.p.gmVenue || c.co.registeredOffice || "[venue]") + ", and the draft notice convening the meeting together with the explanatory statement, as placed before the Board, be and is hereby approved.\n\n" +
          "RESOLVED FURTHER THAT " + (c.p.authorised ? withDin(c, c.p.authorised) + ", Director of the Company, be and is hereby" : "any Director of the Company be and is hereby") + " authorised to sign and issue the notice to the members, directors and auditors of the Company and to do all acts necessary to give effect to this resolution.";
      },
    },
    /* ------------------------------------------------------------- Board: auditors */
    {
      id: "bm_auditor_recommend", types: ["BM"], resType: "Board", title: "Recommendation for appointment / re-appointment of statutory auditors", provision: "Section 139(1), 139(2); Rule 3 & 4, Companies (Audit and Auditors) Rules, 2014",
      fields: [
        { k: "action", label: "Action", type: "select", options: ["appointment", "re-appointment"], def: "re-appointment" },
        { k: "firm", label: "Auditor firm name", type: "text" }, { k: "frn", label: "Firm Registration No.", type: "text" },
        { k: "fromAgm", label: "From conclusion of AGM no.", type: "number" }, { k: "toFy", label: "Till AGM for FY (e.g. 2030-31)", type: "text" },
      ],
      minute: (c) => "The Board was informed that M/s " + (c.p.firm || "[firm]") + ", Chartered Accountants (FRN " + (c.p.frn || "[FRN]") + "), have given their written consent and a certificate under section 139(1) read with Rule 4 of the Companies (Audit and Auditors) Rules, 2014 confirming their eligibility for " + (c.p.action || "appointment") + ".",
      resolution: (c) => "RESOLVED THAT the written consent and the eligibility certificate received from M/s " + (c.p.firm || "[firm]") + ", Chartered Accountants (FRN " + (c.p.frn || "[FRN]") + "), be and are hereby taken on record, and the Board hereby recommends to the members their " + (c.p.action || "appointment") + " as Statutory Auditors of the Company for a term of five consecutive years, from the conclusion of the " + U.ordinal(c.p.fromAgm) + " Annual General Meeting till the conclusion of the Annual General Meeting to be held for the financial year " + (c.p.toFy || "[FY]") + ", at such remuneration as may be mutually agreed.",
    },
    {
      id: "bm_auditor_casual", types: ["BM"], resType: "Board", title: "Appointment of statutory auditors to fill casual vacancy", provision: "Section 139(8); Rule 4(2), Companies (Audit and Auditors) Rules, 2014",
      fields: [
        { k: "prevFirm", label: "Outgoing auditor", type: "text" }, { k: "reason", label: "Reason for vacancy", type: "select", options: ["resignation", "death", "disqualification"], def: "resignation" },
        { k: "vacancyDate", label: "Date of vacancy", type: "date" }, { k: "firm", label: "New auditor firm", type: "text" }, { k: "frn", label: "FRN", type: "text" },
      ],
      minute: (c) => "The Board noted that a casual vacancy has arisen in the office of the Statutory Auditors on " + d(c.p.vacancyDate) + " by reason of the " + (c.p.reason || "resignation") + " of M/s " + (c.p.prevFirm || "[firm]") + ". The consent and eligibility certificate of M/s " + (c.p.firm || "[firm]") + " (FRN " + (c.p.frn || "[FRN]") + ") were placed before the Board.",
      resolution: (c) => "RESOLVED THAT pursuant to section 139(8) and other applicable provisions, if any, of the Companies Act, 2013 read with the Companies (Audit and Auditors) Rules, 2014, M/s " + (c.p.firm || "[firm]") + ", Chartered Accountants (FRN " + (c.p.frn || "[FRN]") + "), be and are hereby appointed as the Statutory Auditors of the Company to fill the casual vacancy caused by the " + (c.p.reason || "resignation") + " of M/s " + (c.p.prevFirm || "[firm]") + ", to hold office till the conclusion of the next Annual General Meeting" + (c.p.reason === "resignation" ? ", subject to the approval of the members at a general meeting to be convened within three months of this recommendation" : "") + ".\n\n" + authorise(c),
      filings: (c) => [{ form: "ADT-1", days: 15, provision: "Rule 4(2), Audit and Auditors Rules", note: "Casual vacancy appointment." }],
    },
    /* ------------------------------------------------------------- Board: directors and KMP */
    {
      id: "bm_additional_director", types: ["BM"], resType: "Board", title: "Appointment of additional director", provision: "Section 161(1), 152(5); Rule 8 & 14, Appointment Rules",
      fields: [{ k: "person", label: "Person appointed", type: "person" }, { k: "category", label: "Category", type: "select", options: ["Non-executive", "Executive", "Independent"], def: "Non-executive" }],
      minute: (c) => "The Board was informed that " + nm(c, c.p.person) + " has given consent to act as a director in Form DIR-2, an intimation in Form DIR-8 that he/she is not disqualified, and a disclosure of interest in Form MBP-1.",
      resolution: (c) => "RESOLVED THAT pursuant to section 161(1) and other applicable provisions, if any, of the Companies Act, 2013 and the Articles of Association of the Company, " + withDin(c, c.p.person) + " be and is hereby appointed as an Additional Director (" + (c.p.category || "Non-executive") + ") of the Company with effect from " + d(c.m.date) + ", to hold office up to the date of the next Annual General Meeting or the last date on which the Annual General Meeting should have been held, whichever is earlier.\n\n" + authorise(c),
    },
    {
      id: "bm_director_resignation", types: ["BM"], resType: "Noting", title: "Resignation of director", provision: "Section 168; Rule 15, Appointment Rules",
      fields: [{ k: "person", label: "Director resigning", type: "person" }, { k: "letterDate", label: "Date of resignation letter", type: "date" }, { k: "effective", label: "Effective date", type: "date" }],
      minute: (c) => "The Board took note of the letter dated " + d(c.p.letterDate) + " received from " + withDin(c, c.p.person) + " tendering resignation from the office of director with effect from " + d(c.p.effective) + ". The Board placed on record its appreciation of the services rendered by him/her during the tenure.",
      resolution: (c) => "RESOLVED THAT the resignation of " + withDin(c, c.p.person) + " from the office of director of the Company be and is hereby noted, effective from " + d(c.p.effective) + " in terms of section 168(2) of the Companies Act, 2013.\n\n" + authorise(c),
    },
    {
      id: "bm_designation_change", types: ["BM"], resType: "Board", title: "Change in designation of director", provision: "Sections 196, 197, 203 and Schedule V",
      fields: [
        { k: "person", label: "Director", type: "person" },
        { k: "from", label: "From designation", type: "select", options: CD.LAW.DESIGNATIONS, def: "Director" },
        { k: "to", label: "To designation", type: "select", options: CD.LAW.DESIGNATIONS, def: "Managing Director" },
        { k: "effective", label: "Effective date", type: "date" }, { k: "years", label: "Term (years, max 5)", type: "number", def: 5 },
        { k: "remuneration", label: "Remuneration (Rs. per annum)", type: "number" },
      ],
      minute: (c) => "The Chairperson proposed that " + nm(c, c.p.person) + ", presently " + (c.p.from || "Director") + ", be designated as " + (c.p.to || "[designation]") + " of the Company. " + nm(c, c.p.person) + ", being interested, did not participate in the discussion on this item.",
      resolution: (c) => {
        const mg = CD.LAW.MANAGERIAL.includes(c.p.to);
        return "RESOLVED THAT pursuant to " + (mg ? "sections 196, 197 and 203 read with Schedule V" : "the applicable provisions") + " of the Companies Act, 2013 and the Articles of Association of the Company, and subject to the approval of the members " + (mg ? "where required" : "if required") + ", " + withDin(c, c.p.person) + " be and is hereby re-designated from " + (c.p.from || "Director") + " to " + (c.p.to || "[designation]") + " of the Company with effect from " + d(c.p.effective || c.m.date) +
          (mg ? ", for a period of " + (c.p.years || 5) + " years" + (c.p.remuneration ? ", on a remuneration of " + U.rupees(c.p.remuneration) + " per annum, within the limits of section 197 read with Schedule V" : "") : "") + ".\n\n" + authorise(c);
      },
    },
    {
      id: "bm_kmp_appoint", types: ["BM"], resType: "Board", title: "Appointment of key managerial personnel", provision: "Section 203; Rule 8, Managerial Personnel Rules; Section 179(3) & Rule 8, Meetings of Board Rules",
      fields: [
        { k: "person", label: "Person", type: "person" },
        { k: "designation", label: "Designation", type: "select", options: ["Chief Financial Officer", "Company Secretary", "Chief Executive Officer", "Manager"], def: "Chief Financial Officer" },
        { k: "effective", label: "Effective date", type: "date" }, { k: "remuneration", label: "Remuneration (Rs. per annum)", type: "number" },
      ],
      minute: (c) => "The Board considered the appointment of " + nm(c, c.p.person) + " as " + (c.p.designation || "[designation]") + " and Key Managerial Personnel of the Company.",
      resolution: (c) => "RESOLVED THAT pursuant to section 203 and other applicable provisions, if any, of the Companies Act, 2013 read with the Companies (Appointment and Remuneration of Managerial Personnel) Rules, 2014, " + nm(c, c.p.person) + " be and is hereby appointed as the " + (c.p.designation || "[designation]") + " (Key Managerial Personnel) of the Company with effect from " + d(c.p.effective || c.m.date) + (c.p.remuneration ? " on a remuneration of " + U.rupees(c.p.remuneration) + " per annum" : "") + ".\n\n" + authorise(c),
      filings: (c) => (isPvt(c) ? [] : [{ form: "MGT-14", days: 30, provision: "Section 117(3)(g), 179(3); Rule 8, Meetings of Board Rules", note: "Public company: Board resolution for appointment of KMP." }]),
    },
    /* ------------------------------------------------------------- Board: bank and registrations */
    {
      id: "bm_bank_open", types: ["BM"], resType: "Board", title: "Opening and operation of bank account", provision: "Section 179 (general powers of the Board)",
      fields: [
        { k: "bank", label: "Bank name", type: "text" }, { k: "branch", label: "Branch", type: "text" },
        { k: "acType", label: "Account type", type: "select", options: ["Current Account", "Cash Credit Account", "Overdraft Account", "Fixed Deposit", "Escrow Account", "Separate bank account for private placement (s.42(6))"], def: "Current Account" },
        { k: "signatories", label: "Authorised signatories", type: "persons" },
        { k: "mode", label: "Mode of operation", type: "select", options: ["singly", "jointly by any two"], def: "singly" },
        { k: "limit", label: "Limit per transaction (Rs., blank = no limit)", type: "number" },
      ],
      minute: (c) => "The Board considered the need to open a " + (c.p.acType || "bank account") + " with " + (c.p.bank || "[bank]") + ", " + (c.p.branch || "[branch]") + " for the business of the Company.",
      resolution: (c) => "RESOLVED THAT a " + (c.p.acType || "Current Account") + " in the name of the Company be opened with " + (c.p.bank || "[bank]") + ", " + (c.p.branch || "[branch]") + " (the \"Bank\"), and that the Bank be and is hereby authorised to honour cheques, bills of exchange, promissory notes and other instruments, and to act on instructions for internet banking, fund transfers and other transactions, signed or authorised by " + names(c, c.p.signatories) + " " + (c.p.mode || "singly") + (c.p.limit ? ", up to a limit of " + U.rupees(c.p.limit) + " per transaction" : "") + ", whether the account is in credit or overdrawn.\n\n" +
        "RESOLVED FURTHER THAT the Bank's standard form of resolution, as placed before the Board, be and is hereby adopted, and the Bank be furnished with certified copies of the Memorandum and Articles of Association, the Certificate of Incorporation and the list of directors, as required.\n\n" +
        "RESOLVED FURTHER THAT the said signatories be and are hereby authorised to sign the account opening form, KYC documents and other papers, and that any Director be authorised to furnish a certified copy of this resolution to the Bank.",
    },
    {
      id: "bm_bank_signatory", types: ["BM"], resType: "Board", title: "Change in authorised signatories of bank account", provision: "Section 179",
      fields: [
        { k: "bank", label: "Bank and branch", type: "text" }, { k: "account", label: "Account no. (last 4 digits)", type: "text" },
        { k: "add", label: "Signatories to be added", type: "persons" }, { k: "remove", label: "Signatories to be removed", type: "persons" },
        { k: "mode", label: "Mode of operation", type: "select", options: ["singly", "jointly by any two"], def: "singly" },
      ],
      minute: (c) => "The Board considered the change in the authorised signatories of the account of the Company with " + (c.p.bank || "[bank]") + ".",
      resolution: (c) => "RESOLVED THAT in partial modification of the earlier resolution(s) of the Board, the authorised signatories for operating the account of the Company ending " + (c.p.account || "[xxxx]") + " with " + (c.p.bank || "[bank]") + " be changed as follows with immediate effect:" + (c.p.add && c.p.add.length ? " (i) " + names(c, c.p.add) + " be added as authorised signatory(ies);" : "") + (c.p.remove && c.p.remove.length ? " (ii) " + names(c, c.p.remove) + " shall cease to be authorised signatory(ies);" : "") + " and the account shall henceforth be operated " + (c.p.mode || "singly") + " by the authorised signatories.\n\n" +
        "RESOLVED FURTHER THAT the Bank be requested to update its records accordingly and any Director be authorised to furnish a certified copy of this resolution to the Bank.",
    },
    {
      id: "bm_registrations", types: ["BM"], resType: "Board", title: "Authorisation for registrations and compliances under various statutes", provision: "Section 179; respective statutes",
      fields: [
        { k: "statutes", label: "Statutes / registrations", type: "statutes" },
        { k: "persons", label: "Authorised persons (directors / employees)", type: "persons" },
        { k: "consultant", label: "Professional authorised to represent (optional)", type: "text" },
      ],
      minute: (c) => "The Board was informed that the Company is required to obtain registrations and carry out compliances under various laws, and that it is necessary to authorise persons for the purpose.",
      resolution: (c) => {
        const list = CD.LAW.STATUTES.filter((s) => (c.p.statutes || []).includes(s.id));
        const items = list.length ? list.map((s, i) => "(" + String.fromCharCode(97 + i) + ") " + s.text + (i === list.length - 1 ? "." : ";")).join("\n") : "(a) [select statutes];";
        return "RESOLVED THAT " + names(c, c.p.persons) + " be and are hereby severally authorised, for and on behalf of the Company, to make applications, sign and file declarations, returns, forms, replies, undertakings and other documents, to verify them electronically using digital signature or EVC, and to appear before the authorities concerned, in connection with:\n" + items + "\n\n" +
          (c.p.consultant ? "RESOLVED FURTHER THAT " + c.p.consultant + " be and is hereby authorised to represent the Company before the said authorities and to file documents on its behalf.\n\n" : "") +
          "RESOLVED FURTHER THAT any Director be authorised to furnish a certified copy of this resolution to the authorities concerned.";
      },
    },
    /* ------------------------------------------------------------- Board: share capital */
    {
      id: "bm_capital_recommend", types: ["BM"], resType: "Board", title: "Increase in authorised share capital - recommendation to members", provision: "Sections 13 and 61",
      fields: [
        { k: "fromCap", label: "Existing authorised capital (Rs.)", type: "number" }, { k: "toCap", label: "Proposed authorised capital (Rs.)", type: "number" },
        { k: "fv", label: "Face value per share (Rs.)", type: "number", def: 10 },
      ],
      minute: (c) => "The Chairperson informed the Board that the present authorised share capital of " + amt(c.p.fromCap) + " is required to be increased to facilitate further issue of shares.",
      resolution: (c) => "RESOLVED THAT subject to the approval of the members, the authorised share capital of the Company be increased from " + amt(c.p.fromCap) + " to " + amt(c.p.toCap) + " divided into " + shares((c.p.toCap || 0) / (c.p.fv || 10), c.p.fv) + ", and Clause V of the Memorandum of Association be altered accordingly, and that the matter be placed before the members at the ensuing general meeting.",
    },
    {
      id: "bm_rights_offer", types: ["BM"], resType: "Board", title: "Rights issue of equity shares - approval of offer", provision: "Section 62(1)(a), 62(2); Section 179(3)(c)",
      fields: [
        { k: "number", label: "Number of shares offered", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 }, { k: "premium", label: "Premium per share (Rs.)", type: "number", def: 0 },
        { k: "ratio", label: "Ratio (e.g. 1:2 = 1 for every 2 held)", type: "text" }, { k: "recordDate", label: "Record date", type: "date" },
        { k: "open", label: "Offer opens on", type: "date" }, { k: "close", label: "Offer closes on", type: "date" },
        { k: "consent90", label: "Private company: 90% members consented to shorter period", type: "check" },
      ],
      minute: (c) => "The Board considered raising funds by a rights issue of equity shares to the existing members in proportion to their holdings.",
      resolution: (c) => "RESOLVED THAT pursuant to section 62(1)(a) and other applicable provisions, if any, of the Companies Act, 2013 and the Articles of Association of the Company, the Board hereby approves the offer of " + shares(c.p.number, c.p.fv) + " at a price of Rs. " + U.inr((+c.p.fv || 10) + (+c.p.premium || 0)) + "/- per share (including a premium of Rs. " + U.inr(c.p.premium || 0) + "/-) to the equity shareholders whose names appear in the Register of Members as on " + d(c.p.recordDate) + ", in the ratio of " + (c.p.ratio || "[ratio]") + ".\n\n" +
        "RESOLVED FURTHER THAT the offer shall be made by a letter of offer, open from " + d(c.p.open) + " to " + d(c.p.close) + ", and shall include the right of the members to renounce the shares offered in favour of any other person; and the letter of offer be dispatched through registered post, speed post or electronic mode " + (isPvt(c) && c.p.consent90 ? "as per the consent of ninety per cent of the members" : "so as to reach the members at least three days before the opening of the issue") + ".\n\n" +
        "RESOLVED FURTHER THAT any Director be authorised to sign the letter of offer, to decide the manner of disposal of unsubscribed shares in a manner not disadvantageous to the members and the Company, and to do all acts necessary to give effect to this resolution.",
      filings: (c) => (isPvt(c) ? [] : [{ form: "MGT-14", days: 30, provision: "Section 117(3)(g), 179(3)(c)", note: "Public company: Board resolution to issue securities." }]),
      checks: (c) => {
        const o = c.p.open && U.parse(c.p.open), cl = c.p.close && U.parse(c.p.close);
        if (!o || !cl) return [];
        const days = U.diff(cl, o);
        if (days > 30) return ["Offer period of " + days + " days exceeds 30 days (s.62(1)(a)(i))."];
        if (days < 15 && !(isPvt(c) && c.p.consent90)) return ["Offer period of " + days + " days is less than 15 days (s.62(1)(a)(i)); verify any lesser period prescribed or the 90% consent route for private companies."];
        return [];
      },
    },
    {
      id: "bm_pp_offer", types: ["BM"], resType: "Board", title: "Private placement / preferential offer - approval and recommendation", provision: "Sections 42 and 62(1)(c); Rule 14, PAS Rules; Rule 13, Share Capital Rules",
      fields: [
        { k: "number", label: "Number of shares", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 }, { k: "price", label: "Issue price per share (Rs.)", type: "number" },
        { k: "allottees", label: "Identified persons (names, one per line)", type: "textarea" }, { k: "valuer", label: "Registered valuer (report date)", type: "text" },
      ],
      minute: (c) => "The Board considered the proposal to issue equity shares on a private placement / preferential basis to identified persons, the valuation report of the registered valuer and the draft offer letter in Form PAS-4.",
      resolution: (c) => "RESOLVED THAT subject to the approval of the members by special resolution and pursuant to sections 42 and 62(1)(c) of the Companies Act, 2013 read with Rule 14 of the Companies (Prospectus and Allotment of Securities) Rules, 2014 and Rule 13 of the Companies (Share Capital and Debentures) Rules, 2014, the Board hereby approves the offer of " + shares(c.p.number, c.p.fv) + " at a price of Rs. " + U.inr(c.p.price || 0) + "/- per share, as determined by the valuation report of " + (c.p.valuer || "[registered valuer]") + ", to the following identified persons: " + String(c.p.allottees || "[names]").split(/\n+/).filter(Boolean).join("; ") + ".\n\n" +
        "RESOLVED FURTHER THAT the offer letter in Form PAS-4 be approved, the application money be received only through banking channels in a separate bank account, the record of the offer be maintained in Form PAS-5, and the matter be placed before the members for approval by special resolution.",
      filings: (c) => (isPvt(c) ? [] : [{ form: "MGT-14", days: 30, provision: "Section 117(3)(g), 179(3)(c)", note: "Public company: Board resolution to issue securities." }]),
    },
    {
      id: "bm_bonus_recommend", types: ["BM"], resType: "Board", title: "Recommendation of bonus issue", provision: "Section 63; Rule 14, Share Capital Rules",
      fields: [
        { k: "ratio", label: "Ratio (e.g. 1:1)", type: "text" }, { k: "number", label: "Number of bonus shares", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 },
        { k: "source", label: "Source", type: "select", options: ["free reserves", "securities premium account", "capital redemption reserve account"], def: "free reserves" },
        { k: "recordDate", label: "Record date", type: "date" },
      ],
      minute: (c) => "The Board noted that the Articles of Association authorise capitalisation of reserves, that the Company has not defaulted in payment of interest or principal on fixed deposits or debt securities, or in payment of statutory dues of employees, and that all partly paid-up shares, if any, are fully paid-up (section 63(2)).",
      resolution: (c) => "RESOLVED THAT subject to the approval of the members, the Board recommends the issue of " + shares(c.p.number, c.p.fv) + " as fully paid-up bonus shares in the ratio of " + (c.p.ratio || "[ratio]") + " to the members whose names appear in the Register of Members as on " + d(c.p.recordDate) + ", by capitalising a sum of " + amt((c.p.number || 0) * (c.p.fv || 10)) + " out of the " + (c.p.source || "free reserves") + " of the Company, not being reserves created by revaluation of assets, and that the bonus shares shall not be issued in lieu of dividend.\n\n" +
        "RESOLVED FURTHER THAT the Board, having announced this recommendation, shall not withdraw it (Rule 14 of the Companies (Share Capital and Debentures) Rules, 2014).",
    },
    {
      id: "bm_allotment", types: ["BM"], resType: "Board", title: "Allotment of equity shares", provision: "Sections 39, 42, 56 and 62/63; Rule 12 & 14, PAS Rules",
      fields: [
        { k: "basis", label: "Basis", type: "select", options: ["Rights issue (s.62(1)(a))", "Private placement (s.42 & 62(1)(c))", "Bonus issue (s.63)"], def: "Rights issue (s.62(1)(a))" },
        { k: "number", label: "Number of shares allotted", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 }, { k: "premium", label: "Premium per share (Rs.)", type: "number", def: 0 },
        { k: "allottees", label: "Allottees (name - no. of shares, one per line)", type: "textarea" },
        { k: "mode", label: "Form of securities", type: "select", options: ["Dematerialised", "Physical"], def: "Dematerialised" },
      ],
      minute: (c) => "The Board was informed of the applications and consideration received against the " + String(c.p.basis || "issue").replace(/ \(.*\)/, "").toLowerCase() + " and the list of allottees was placed before the Board.",
      resolution: (c) => "RESOLVED THAT pursuant to " + (/Bonus/.test(c.p.basis) ? "section 63" : /Private/.test(c.p.basis) ? "sections 42 and 62(1)(c)" : "section 62(1)(a)") + " and other applicable provisions, if any, of the Companies Act, 2013 and the rules made thereunder, " + shares(c.p.number, c.p.fv) + (+c.p.premium ? " at a premium of Rs. " + U.inr(c.p.premium) + "/- per share" : "") + (/Bonus/.test(c.p.basis) ? " be and are hereby allotted as fully paid-up bonus shares" : " be and are hereby allotted as fully paid-up") + " to the following persons, ranking pari passu with the existing equity shares:\n" + String(c.p.allottees || "[allottees]").split(/\n+/).filter(Boolean).map((x, i) => "  " + (i + 1) + ". " + x).join("\n") + "\n\n" +
        "RESOLVED FURTHER THAT " + (c.p.mode === "Physical" ? "share certificates be issued under the common seal, if any, or signed by two directors, within two months from the date of allotment in terms of section 56(4)(a)" : "the shares be credited to the demat accounts of the allottees through the depositories") + ", and the Register of Members be updated.\n\n" + authorise(c),
      filings: (c) => {
        const pp = /Private/.test(c.p.basis);
        const out = [{ form: "PAS-3", days: pp ? 15 : 30, provision: pp ? "Section 42(9)" : "Section 39(4); Rule 12, PAS Rules", note: pp ? "Private placement: 15 days." : "Return of allotment." }];
        if (!isPvt(c)) out.push({ form: "MGT-14", days: 30, provision: "Section 117(3)(g), 179(3)(c)", note: "Public company: Board resolution for allotment of securities." });
        return out;
      },
    },
    {
      id: "bm_custom", types: ["BM"], resType: "Board", title: "Other business (custom resolution)", provision: "As applicable",
      fields: [{ k: "heading", label: "Agenda heading", type: "text" }, { k: "minute", label: "Minute narrative", type: "textarea" }, { k: "text", label: "Resolution text (blank = noting only)", type: "textarea" }],
      heading: (c) => c.p.heading || "Other business",
      minute: (c) => c.p.minute || "",
      resolution: (c) => (c.p.text ? c.p.text.replace(/^"|"$/g, "") : null),
    },

    /* ------------------------------------------------------------- General meetings */
    {
      id: "gm_accounts", types: ["AGM"], business: "ordinary", resType: "Ordinary", title: "Adoption of audited financial statements", provision: "Sections 102(2), 129, 134",
      fields: [{ k: "fyEnd", label: "Financial year ended on", type: "date" }],
      resolution: (c) => "RESOLVED THAT the audited financial statements of the Company for the financial year ended " + d(c.p.fyEnd) + ", together with the Reports of the Board of Directors and the Auditors thereon, as circulated to the members, be and are hereby received, considered and adopted.",
    },
    {
      id: "gm_auditor", types: ["AGM", "EGM"], business: "ordinary", resType: "Ordinary", title: "Appointment / re-appointment of statutory auditors", provision: "Sections 139, 142; Rule 3 & 4, Audit and Auditors Rules",
      fields: [
        { k: "action", label: "Action", type: "select", options: ["appointment", "re-appointment", "appointment in casual vacancy (s.139(8))"], def: "appointment" },
        { k: "firm", label: "Auditor firm", type: "text" }, { k: "frn", label: "FRN", type: "text" }, { k: "toFy", label: "Till AGM for FY (e.g. 2030-31)", type: "text" },
      ],
      resolution: (c) => {
        const casual = /casual/.test(c.p.action || "");
        return "RESOLVED THAT pursuant to sections 139" + (casual ? "(8)" : "") + ", 142 and other applicable provisions, if any, of the Companies Act, 2013 read with the Companies (Audit and Auditors) Rules, 2014, M/s " + (c.p.firm || "[firm]") + ", Chartered Accountants (FRN " + (c.p.frn || "[FRN]") + "), be and are hereby " + (casual ? "appointed as Statutory Auditors of the Company to fill the casual vacancy, to hold office till the conclusion of the next Annual General Meeting" : (c.p.action === "re-appointment" ? "re-appointed" : "appointed") + " as Statutory Auditors of the Company for a term of five consecutive years, to hold office from the conclusion of this Annual General Meeting till the conclusion of the Annual General Meeting to be held for the financial year " + (c.p.toFy || "[FY]")) + ", at such remuneration as may be fixed by the Board of Directors in consultation with the Auditors.";
      },
      /* ADT-1 after an AGM is tracked through the annual calendar; an EGM appointment is tracked here */
      filings: (c) => (c.m.type === "EGM" ? [{ form: "ADT-1", days: 15, provision: "Rule 4(2), Audit and Auditors Rules", note: "Auditor appointed at EGM." }] : []),
      onSave: (c) => ({ auditorAppointed: true }),
    },
    {
      id: "gm_rotation", types: ["AGM"], business: "ordinary", resType: "Ordinary", title: "Re-appointment of director retiring by rotation", provision: "Section 152(6)",
      fields: [{ k: "person", label: "Director retiring by rotation", type: "person" }],
      resolution: (c) => "RESOLVED THAT pursuant to section 152 and other applicable provisions, if any, of the Companies Act, 2013, " + withDin(c, c.p.person) + ", who retires by rotation at this meeting and, being eligible, has offered himself/herself for re-appointment, be and is hereby re-appointed as a Director of the Company, liable to retire by rotation.",
    },
    {
      id: "gm_regularise", types: ["AGM", "EGM"], business: "special", resType: "Ordinary", title: "Regularisation of additional director", provision: "Sections 152, 160 and 161(1)",
      fields: [{ k: "person", label: "Additional director", type: "person" }, { k: "apptDate", label: "Appointed as additional director on", type: "date" }],
      resolution: (c) => "RESOLVED THAT pursuant to sections 152, 160 and other applicable provisions, if any, of the Companies Act, 2013, " + withDin(c, c.p.person) + ", who was appointed as an Additional Director with effect from " + d(c.p.apptDate) + " under section 161(1) and who holds office up to the date of this meeting" + (isPvt(c) ? "" : ", and in respect of whom the Company has received a notice in writing under section 160 proposing his/her candidature") + ", be and is hereby appointed as a Director of the Company" + (isPvt(c) ? "." : ", liable to retire by rotation."),
      explanatory: (c) => nm(c, c.p.person) + " was appointed as an Additional Director by the Board with effect from " + d(c.p.apptDate) + " under section 161(1) of the Companies Act, 2013 and holds office up to the date of this meeting. He/She has given consent in Form DIR-2 and is not disqualified under section 164. The Board recommends the resolution for approval of the members as an Ordinary Resolution. Except " + nm(c, c.p.person) + ", none of the directors or KMP or their relatives is concerned or interested in the resolution.",
    },
    {
      id: "gm_md", types: ["AGM", "EGM"], business: "special", resType: "Ordinary", title: "Appointment of Managing Director / Whole-time Director", provision: "Sections 196, 197, 203 and Schedule V",
      fields: [
        { k: "person", label: "Director", type: "person" }, { k: "designation", label: "Designation", type: "select", options: ["Managing Director", "Whole-time Director"], def: "Managing Director" },
        { k: "from", label: "Term from", type: "date" }, { k: "years", label: "Years (max 5)", type: "number", def: 5 }, { k: "remuneration", label: "Remuneration (Rs. p.a.)", type: "number" },
        { k: "over70", label: "Appointee is over 70 years (special resolution)", type: "check" },
      ],
      resType2: (c) => (c.p.over70 ? "Special" : "Ordinary"),
      resolution: (c) => "RESOLVED THAT pursuant to sections 196, 197 and 203 read with Schedule V and other applicable provisions, if any, of the Companies Act, 2013 and the rules made thereunder, the approval of the members be and is hereby accorded to the appointment of " + withDin(c, c.p.person) + " as " + (c.p.designation || "Managing Director") + " of the Company for a period of " + (c.p.years || 5) + " years with effect from " + d(c.p.from) + (c.p.remuneration ? ", on a remuneration of " + U.rupees(c.p.remuneration) + " per annum" : "") + ", on the terms and conditions set out in the explanatory statement.\n\n" + authorise(c),
      explanatory: (c) => "The Board, at its meeting, appointed " + nm(c, c.p.person) + " as " + (c.p.designation || "Managing Director") + " for a period of " + (c.p.years || 5) + " years from " + d(c.p.from) + ", subject to the approval of the members." + (c.p.over70 ? " As the appointee has attained the age of seventy years, the appointment requires a special resolution under section 196(3)(a)." : "") + " Except " + nm(c, c.p.person) + " and his/her relatives, none of the directors or KMP is concerned or interested in the resolution.",
    },
    {
      id: "gm_capital", types: ["AGM", "EGM"], business: "special", resType: "Ordinary", title: "Increase in authorised share capital and alteration of Clause V of MoA", provision: "Sections 13, 61 and 64",
      fields: [
        { k: "fromCap", label: "Existing authorised capital (Rs.)", type: "number" }, { k: "toCap", label: "New authorised capital (Rs.)", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 },
        { k: "special", label: "Articles require special resolution", type: "check" },
      ],
      resType2: (c) => (c.p.special ? "Special" : "Ordinary"),
      resolution: (c) => {
        const fv = +c.p.fv || 10;
        return "RESOLVED THAT pursuant to sections 13, 61 and 64 and other applicable provisions, if any, of the Companies Act, 2013 and the rules made thereunder, the authorised share capital of the Company be and is hereby increased from " + amt(c.p.fromCap) + " divided into " + shares((c.p.fromCap || 0) / fv, fv) + " to " + amt(c.p.toCap) + " divided into " + shares((c.p.toCap || 0) / fv, fv) + ", by creation of " + shares(((c.p.toCap || 0) - (c.p.fromCap || 0)) / fv, fv) + " ranking pari passu with the existing equity shares.\n\n" +
          "RESOLVED FURTHER THAT the existing Clause V of the Memorandum of Association of the Company be substituted by the following:\n'V. The Authorised Share Capital of the Company is " + amt(c.p.toCap) + " divided into " + shares((c.p.toCap || 0) / fv, fv) + ".'\n\n" + authorise(c);
      },
      explanatory: (c) => "To facilitate further issue of shares, the Board at its meeting recommended increasing the authorised share capital from " + amt(c.p.fromCap) + " to " + amt(c.p.toCap) + " and consequential alteration of Clause V of the Memorandum of Association under sections 13 and 61. None of the directors or KMP or their relatives is concerned or interested in the resolution except to the extent of their shareholding.",
      filings: (c) => {
        const out = [{ form: "SH-7", days: 30, provision: "Section 64(1)", note: "Increase in authorised capital." }];
        if (c.p.special) out.push({ form: "MGT-14", days: 30, provision: "Section 117(1), 117(3)(a)", note: "Special resolution." });
        return out;
      },
    },
    {
      id: "gm_pp", types: ["AGM", "EGM"], business: "special", resType: "Special", title: "Issue of shares on private placement / preferential basis", provision: "Sections 42 and 62(1)(c); Rule 14(1), PAS Rules; Rule 13, Share Capital Rules",
      fields: [
        { k: "number", label: "Number of shares", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 }, { k: "price", label: "Issue price (Rs.)", type: "number" },
        { k: "allottees", label: "Identified persons (one per line)", type: "textarea" }, { k: "purpose", label: "Object of the issue", type: "text" },
      ],
      resolution: (c) => "RESOLVED THAT pursuant to sections 42 and 62(1)(c) and other applicable provisions, if any, of the Companies Act, 2013 read with Rule 14 of the Companies (Prospectus and Allotment of Securities) Rules, 2014 and Rule 13 of the Companies (Share Capital and Debentures) Rules, 2014, the consent of the members be and is hereby accorded to offer, issue and allot " + shares(c.p.number, c.p.fv) + " at a price of Rs. " + U.inr(c.p.price || 0) + "/- per share on a private placement / preferential basis to the following identified persons: " + String(c.p.allottees || "[names]").split(/\n+/).filter(Boolean).join("; ") + ", for the object of " + (c.p.purpose || "[state the object]") + ".\n\n" + authorise(c),
      explanatory: (c) => "Disclosures under Rule 13(2)(d) of the Companies (Share Capital and Debentures) Rules, 2014 and Rule 14 of the Companies (Prospectus and Allotment of Securities) Rules, 2014: (a) object of the issue: " + (c.p.purpose || "[state the object]") + "; (b) number of shares: " + U.inr(c.p.number || 0) + "; (c) price: Rs. " + U.inr(c.p.price || 0) + " per share, based on the valuation report of a registered valuer; (d) proposed allottees: " + String(c.p.allottees || "[names]").split(/\n+/).filter(Boolean).join("; ") + "; (e) the allotment shall be completed within the period prescribed; (f) change in control, if any: [state]. [Complete the remaining disclosures required by Rule 13(2)(d).] The Board recommends the resolution as a Special Resolution.",
      filings: () => [{ form: "MGT-14", days: 30, provision: "Section 117(1), 117(3)(a)", note: "Special resolution for private placement." }],
    },
    {
      id: "gm_bonus", types: ["AGM", "EGM"], business: "special", resType: "Ordinary", title: "Issue of bonus shares", provision: "Section 63",
      fields: [
        { k: "ratio", label: "Ratio", type: "text" }, { k: "number", label: "Number of bonus shares", type: "number" }, { k: "fv", label: "Face value (Rs.)", type: "number", def: 10 },
        { k: "source", label: "Source", type: "select", options: ["free reserves", "securities premium account", "capital redemption reserve account"], def: "free reserves" }, { k: "recordDate", label: "Record date", type: "date" },
      ],
      resolution: (c) => "RESOLVED THAT pursuant to section 63 and other applicable provisions, if any, of the Companies Act, 2013 and the Articles of Association of the Company, and on the recommendation of the Board, a sum of " + amt((c.p.number || 0) * (c.p.fv || 10)) + " out of the " + (c.p.source || "free reserves") + " be capitalised and applied in paying up in full " + shares(c.p.number, c.p.fv) + " to be allotted as bonus shares to the members whose names appear in the Register of Members as on " + d(c.p.recordDate) + ", in the ratio of " + (c.p.ratio || "[ratio]") + ", ranking pari passu with the existing equity shares.\n\nRESOLVED FURTHER THAT the bonus shares shall not be issued in lieu of dividend.\n\n" + authorise(c),
      explanatory: (c) => "The Board has recommended a bonus issue in the ratio of " + (c.p.ratio || "[ratio]") + " by capitalising " + (c.p.source || "free reserves") + ". The conditions of section 63(2) are satisfied: the Articles authorise the issue, there is no default in respect of deposits, debt securities or statutory dues of employees, and the partly paid-up shares, if any, are fully paid-up. All the directors are interested to the extent of their shareholding.",
    },
    {
      id: "gm_custom", types: ["AGM", "EGM"], business: "special", resType: "Ordinary", title: "Other business (custom resolution)", provision: "As applicable",
      fields: [
        { k: "heading", label: "Agenda heading", type: "text" }, { k: "kind", label: "Resolution type", type: "select", options: ["Ordinary", "Special"], def: "Ordinary" },
        { k: "text", label: "Resolution text", type: "textarea" }, { k: "explain", label: "Explanatory statement", type: "textarea" },
      ],
      heading: (c) => c.p.heading || "Other business",
      resType2: (c) => c.p.kind || "Ordinary",
      resolution: (c) => String(c.p.text || "[resolution]").replace(/^"|"$/g, ""),
      explanatory: (c) => c.p.explain || "",
      filings: (c) => (c.p.kind === "Special" ? [{ form: "MGT-14", days: 30, provision: "Section 117(1)", note: "Special resolution." }] : []),
    },
  ];

  A.ITEMS = ITEMS;
  A.byId = {};
  ITEMS.forEach((i) => (A.byId[i.id] = i));
  A.forType = (type) => ITEMS.filter((i) => i.types.includes(type));
  A.resType = (item, c) => (item.resType2 ? item.resType2(c) : item.resType);
  A.heading = (item, c) => (item.heading ? item.heading(c) : item.title);
  A.defaults = (item) => {
    const p = {};
    item.fields.forEach((f) => { if (f.def !== undefined) p[f.k] = f.def; });
    return p;
  };
})((globalThis.CD = globalThis.CD || {}));
