/* CompliDesk AI - demonstration data. ALL NAMES, CINs, DINs AND FIGURES ARE FICTITIOUS. */
(function (CD) {
  "use strict";
  CD.DEMO = {};
  CD.DEMO.build = function () {
    const db = CD.STORE.empty();
    db.settings.firmName = "Demo Firm, Chartered Accountants";
    db.settings.place = "Bengaluru";
    db.demo = true;
    db.companies = [
      { id: "C01", name: "Alpha Demo Agro Foods Private Limited", cin: "U01000KA2019PTC000001", category: "Private", small: true, incorporationDate: "2019-06-12", firstFyEnd: "2020-03-31", nominalCapital: 1000000, paidUpCapital: 1000000, turnover: 18500000, msme: true, dpt3: true, registeredOffice: "No. 1, Demo Road, Vijayanagar, Bengaluru - 560 040" },
      { id: "C02", name: "Beta Demo Infra Projects Limited", cin: "U45200KA2015PLC000002", category: "Public", small: false, incorporationDate: "2015-07-01", firstFyEnd: "2016-03-31", nominalCapital: 50000000, paidUpCapital: 40000000, turnover: 124560000, msme: true, dpt3: true, registeredOffice: "No. 2, Sample Layout, Jayanagar, Bengaluru - 560 041", members: 42 },
      { id: "C03", name: "Gamma Demo Tech Solutions (OPC) Private Limited", cin: "U72900KA2022OPC000003", category: "OPC", small: true, oneDirector: true, incorporationDate: "2022-08-01", firstFyEnd: "2023-03-31", nominalCapital: 100000, paidUpCapital: 100000, msme: false, dpt3: true, registeredOffice: "No. 3, Test Street, Hulimavu, Bengaluru - 560 076" },
      { id: "C04", name: "Delta Demo Traders Private Limited", cin: "U51900KA2017PTC000004", category: "Private", small: true, incorporationDate: "2017-04-20", firstFyEnd: "2018-03-31", nominalCapital: 100000, paidUpCapital: 100000, msme: false, dpt3: true, registeredOffice: "No. 4, Example Cross, Mandya - 571 401" },
    ];
    const fy = (id, companyId, fyEnd, o) => Object.assign({ id, companyId, fyEnd }, o || {});
    db.fyRecords = [
      fy("F01", "C01", "2023-03-31", { agmDate: "2023-09-28", auditorAppointedAtAgm: false, aoc4Filed: "2023-10-20", mgt7Filed: "2023-11-22", dpt3Filed: "2023-06-25" }),
      fy("F02", "C01", "2024-03-31", { agmDate: "2024-09-27", auditorAppointedAtAgm: true, adt1Filed: "2024-10-08", aoc4Filed: "2024-10-25", mgt7Filed: "2024-11-20", dpt3Filed: "2024-06-28" }),
      fy("F03", "C01", "2025-03-31", { agmDate: "2025-09-26", auditorAppointedAtAgm: false, aoc4Filed: "2025-10-24", mgt7Filed: "2025-11-21", dpt3Filed: "2025-06-30", msme1H1Filed: "2024-10-29", msme1H2Filed: "2025-04-25" }),
      fy("F04", "C01", "2026-03-31", { agmDate: "2026-09-29", auditorAppointedAtAgm: false, aoc4Filed: "", mgt7Filed: "", dpt3Filed: "2026-06-26", msme1H1Filed: "2025-10-30", msme1H2Filed: "2026-04-28",
        financials: { revenue: 18500000, otherIncome: 120000, expenses: 17150000, pbt: 1470000, tax: 380000, pat: 1090000, prev_revenue: 16200000, prev_otherIncome: 90000, prev_expenses: 15300000, prev_pbt: 990000, prev_tax: 250000, prev_pat: 740000 },
        br: { reportNo: 7, signatories: ["D01", "D02"], date: "2026-08-28", auditor: "M/s Demo Audit & Co, Chartered Accountants (FRN 000001S), were appointed at the AGM held on 27-09-2024 for a term of five years." } }),
      fy("F05", "C01", "2027-03-31", { msme1H1Filed: "" }),
      fy("F06", "C02", "2023-03-31", { agmDate: "2023-09-27", auditorAppointedAtAgm: false, aoc4Filed: "2023-10-18", mgt7Filed: "2023-11-20", dpt3Filed: "2023-06-20" }),
      fy("F07", "C02", "2024-03-31", { agmDate: "2024-09-25", auditorAppointedAtAgm: false, aoc4Filed: "2024-10-21", mgt7Filed: "2024-11-19", dpt3Filed: "2024-06-22" }),
      fy("F08", "C02", "2025-03-31", { agmDate: "2025-09-24", auditorAppointedAtAgm: true, adt1Filed: "2025-10-05", aoc4Filed: "2025-10-20", mgt7Filed: "2025-11-18", dpt3Filed: "2025-06-24" }),
      fy("F09", "C02", "2026-03-31", { agmDate: "2026-09-28", auditorAppointedAtAgm: false, aoc4Filed: "2026-10-22", mgt7Filed: "", dpt3Filed: "2026-07-15", msme1H1Filed: "2025-10-28", msme1H2Filed: "2026-04-29",
        financials: { revenue: 124560000, otherIncome: 1840000, expenses: 110230000, pbt: 16170000, tax: 4070000, pat: 12100000, prev_revenue: 102000000, prev_otherIncome: 1200000, prev_expenses: 92500000, prev_pbt: 10700000, prev_tax: 2700000, prev_pat: 8000000 },
        br: { reportNo: 11, signatories: ["D05", "D02"], date: "2026-08-25", auditor: "M/s Demo & Associates, Chartered Accountants (FRN 000000S), were appointed at the 10th Annual General Meeting held on 24-09-2025 for a term of five consecutive years, till the conclusion of the Annual General Meeting for the financial year 2029-30.", poshReceived: 0, poshDisposed: 0, poshPending: 0, rotation: "Suresh Kumar (Demo), Managing Director, retires by rotation at the 11th Annual General Meeting and, being eligible, offers himself for re-appointment." } }),
      fy("F10", "C02", "2027-03-31", { msme1H1Filed: "2026-10-30" }),
      fy("F11", "C03", "2023-03-31", { aoc4Filed: "2023-09-20", mgt7Filed: "2023-11-15", dpt3Filed: "2023-06-28" }),
      fy("F12", "C03", "2024-03-31", { aoc4Filed: "2024-09-25", mgt7Filed: "2024-11-25", dpt3Filed: "2024-06-27" }),
      fy("F13", "C03", "2025-03-31", { aoc4Filed: "2025-09-10", mgt7Filed: "2025-11-20", dpt3Filed: "2025-06-26" }),
      fy("F14", "C03", "2026-03-31", { aoc4Filed: "2026-11-15", mgt7Filed: "", dpt3Filed: "2026-06-29" }),
      fy("F15", "C04", "2022-03-31", { agmDate: "2022-09-30", auditorAppointedAtAgm: true, adt1Filed: "2022-10-12", aoc4Filed: "2022-10-28", mgt7Filed: "2022-11-28", dpt3Filed: "2022-06-30" }),
      fy("F16", "C04", "2023-03-31"), fy("F17", "C04", "2024-03-31"), fy("F18", "C04", "2025-03-31"), fy("F19", "C04", "2026-03-31"),
    ];
    db.persons = [
      { id: "D01", name: "Ramesh Gowda (Demo)", din: "00000001", kycLastDate: "2025-09-20", resident: true },
      { id: "D02", name: "Lakshmi Narayan (Demo)", din: "00000002", kycLastDate: "2023-09-15", resident: true, woman: true, otherDirectorships: [{ name: "Demo Holdings Pvt Ltd", type: "Private" }] },
      { id: "D03", name: "Arvind Hegde (Demo)", din: "00000003", kycLastDate: "2026-05-10", resident: true, otherDirectorships: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => ({ name: "Demo Public Co " + n + " Ltd", type: "Public" })).concat([{ name: "Demo Subsidiary Pvt Ltd", type: "Private (holding/subsidiary of public)" }, { name: "Demo Dormant Pvt Ltd", type: "Dormant" }]) },
      { id: "D04", name: "Meena Rao (Demo)", din: "00000004", kycLastDate: "", resident: true, woman: true },
      { id: "D05", name: "Suresh Kumar (Demo)", din: "00000005", kycLastDate: "2025-08-30", resident: true },
      { id: "D06", name: "Prakash Shetty (Demo)", din: "00000006", kycLastDate: "2025-09-28", resident: true },
      { id: "D07", name: "Priya Desai (Demo)", din: "", resident: true, woman: true },
      { id: "D08", name: "Kavya Rao (Demo)", din: "00000008", kycLastDate: "2026-11-10", resident: true, woman: true },
      { id: "D09", name: "Anand Kulkarni (Demo)", din: "00000009", kycLastDate: "2025-07-12", resident: true },
    ];
    const pos = (id, companyId, personId, designation, appointedOn, o) => Object.assign({ id, companyId, personId, designation, appointedOn, category: "", dir2: true, dir8: true, history: [], filed: {} }, o || {});
    db.positions = [
      pos("P01", "C01", "D01", "Director", "2019-06-12", { category: "Executive" }),
      pos("P02", "C01", "D02", "Director", "2019-06-12", { category: "Non-executive" }),
      pos("P03", "C01", "D09", "Director", "2021-04-01", { category: "Non-executive", ceasedOn: "2026-10-15", ceaseReason: "Resignation (s.168)", filed: { "DIR-12#cease": "2026-10-30" } }),
      pos("P04", "C02", "D02", "Director", "2015-07-01", { category: "Non-executive" }),
      pos("P05", "C02", "D03", "Independent Director", "2024-09-25", { category: "Independent" }),
      pos("P06", "C02", "D05", "Managing Director", "2015-07-01", { category: "Executive", history: [{ date: "2023-04-01", from: "Director", to: "Managing Director", note: "Approved at EGM" }] }),
      pos("P07", "C02", "D07", "Chief Financial Officer", "2025-06-01", { filed: { "DIR-12#appt": "2025-06-20" } }),
      pos("P08", "C02", "D08", "Additional Director", "2026-11-30", { category: "Non-executive" }),
      pos("P09", "C03", "D04", "Director", "2022-08-01", { category: "Executive" }),
      pos("P10", "C04", "D01", "Director", "2017-04-20", { dir8: false }),
      pos("P11", "C04", "D06", "Director", "2017-04-20"),
    ];
    const bm = (id, companyId, date, o) => Object.assign({ id, companyId, type: "BM", date, time: "11:00 A.M.", venue: "", agenda: [], presentIds: [], leaveIds: [], filed: {} }, o || {});
    const a = (itemId, params) => ({ itemId, params: params || {} });
    const C1 = ["D01", "D02"], C2 = ["D02", "D03", "D05"];
    db.meetings = [
      bm("M01", "C01", "2025-05-20", { number: 25, chairId: "D01", presentIds: C1.concat("D09"), agenda: [a("bm_disclosures")], minutesSigned: "2025-06-10" }),
      bm("M02", "C01", "2025-08-30", { number: 26, chairId: "D01", presentIds: C1, minutesSigned: "2025-09-15" }),
      bm("M03", "C01", "2025-11-25", { number: 27, chairId: "D01", presentIds: C1, minutesSigned: "2025-12-12" }),
      bm("M04", "C01", "2026-05-15", { number: 28, chairId: "D01", presentIds: C1, minutesSigned: "2026-06-05" }),
      bm("M05", "C01", "2026-08-28", { number: 29, chairId: "D01", presentIds: C1, minutesSigned: "2026-09-10", agenda: [a("bm_accounts", { fyEnd: "2026-03-31", signatories: ["D01", "D02"] })] }),
      bm("M06", "C01", "2026-11-20", { number: 30, chairId: "D01", presentIds: C1, noticeDate: "2026-11-12", agenda: [
        a("bm_prev_minutes", { prevDate: "2026-08-28" }),
        a("bm_director_resignation", { person: "D09", letterDate: "2026-10-10", effective: "2026-10-15" }),
        a("bm_bank_open", { bank: "Demo Bank Limited", branch: "Vijayanagar Branch, Bengaluru", acType: "Current Account", signatories: ["D01", "D02"], mode: "singly", limit: 500000 }),
        a("bm_registrations", { statutes: ["gst", "pf", "esi", "pt_ka", "shops_ka", "udyam"], persons: ["D01"], consultant: "Demo Firm, Chartered Accountants" }),
      ] }),
      bm("M07", "C02", "2025-02-10", { number: 38, chairId: "D05", presentIds: C2, minutesSigned: "2025-02-28" }),
      bm("M08", "C02", "2025-05-22", { number: 39, chairId: "D05", presentIds: C2, agenda: [a("bm_disclosures")], minutesSigned: "2025-06-12" }),
      bm("M09", "C02", "2025-08-28", { number: 40, chairId: "D05", presentIds: C2, minutesSigned: "2025-09-20", agenda: [
        a("bm_accounts", { fyEnd: "2025-03-31", signatories: ["D05", "D02"] }),
        a("bm_auditor_recommend", { action: "appointment", firm: "Demo & Associates", frn: "000000S", fromAgm: 10, toFy: "2029-30" }),
        a("bm_convene_gm", { gmType: "Annual General Meeting", gmNo: 10, gmDate: "2025-09-24", gmTime: "11:00 A.M.", authorised: "D05" }),
      ] }),
      bm("M10", "C02", "2025-11-14", { number: 41, chairId: "D05", presentIds: C2, minutesSigned: "2025-12-05" }),
      bm("M11", "C02", "2026-01-10", { number: 42, chairId: "D05", presentIds: C2, minutesSigned: "2026-01-30" }),
      bm("M12", "C02", "2026-05-20", { number: 43, chairId: "D05", presentIds: C2, agenda: [a("bm_prev_minutes", { prevDate: "2026-01-10" }), a("bm_disclosures")], minutesSigned: "2026-06-10" }),
      bm("M13", "C02", "2026-08-25", { number: 44, chairId: "D05", presentIds: C2, minutesSigned: "2026-09-12", agenda: [
        a("bm_accounts", { fyEnd: "2026-03-31", signatories: ["D05", "D02"] }),
        a("bm_convene_gm", { gmType: "Annual General Meeting", gmNo: 11, gmDate: "2026-09-28", gmTime: "11:00 A.M.", authorised: "D05" }),
      ] }),
      bm("M14", "C02", "2026-10-12", { number: 45, chairId: "D05", presentIds: C2, minutesSigned: "2026-10-30", agenda: [
        a("bm_capital_recommend", { fromCap: 50000000, toCap: 100000000, fv: 10 }),
        a("bm_convene_gm", { gmType: "Extra-ordinary General Meeting", gmDate: "2026-11-05", gmTime: "11:00 A.M.", authorised: "D05" }),
      ] }),
      bm("M15", "C02", "2026-11-30", { number: 46, chairId: "D05", presentIds: C2, noticeDate: "2026-11-21", agenda: [
        a("bm_prev_minutes", { prevDate: "2026-10-12" }),
        a("bm_additional_director", { person: "D08", category: "Non-executive" }),
        a("bm_rights_offer", { number: 1000000, fv: 10, premium: 15, ratio: "1:4", recordDate: "2026-12-15", open: "2026-12-21", close: "2027-01-04" }),
        a("bm_bank_signatory", { bank: "Sample Bank Limited, Jayanagar Branch", account: "4321", add: ["D07"], remove: [], mode: "jointly by any two" }),
        a("bm_registrations", { statutes: ["gst", "pan_tan", "income_tax", "iec"], persons: ["D05", "D07"] }),
      ] }),
      { id: "G01", companyId: "C02", type: "AGM", number: 10, date: "2025-09-24", time: "11:00 A.M.", venue: "", chairId: "D05", presentIds: C2, membersPresent: 9, proxies: 1, minutesSigned: "2025-10-10", filed: {}, agenda: [
        a("gm_accounts", { fyEnd: "2025-03-31" }), a("gm_rotation", { person: "D02" }),
        a("gm_auditor", { action: "appointment", firm: "Demo & Associates", frn: "000000S", toFy: "2029-30" }),
      ] },
      { id: "G02", companyId: "C02", type: "AGM", number: 11, date: "2026-09-28", time: "11:00 A.M.", venue: "", chairId: "D05", presentIds: C2, membersPresent: 11, minutesSigned: "2026-10-15", filed: {}, noticeDate: "2026-08-28", agenda: [
        a("gm_accounts", { fyEnd: "2026-03-31" }), a("gm_rotation", { person: "D05" }),
      ] },
      { id: "G03", companyId: "C02", type: "EGM", date: "2026-11-05", time: "11:00 A.M.", venue: "", chairId: "D05", presentIds: C2, membersPresent: 8, minutesSigned: "2026-11-20", filed: {}, noticeDate: "2026-10-13", agenda: [
        a("gm_capital", { fromCap: 50000000, toCap: 100000000, fv: 10 }),
      ] },
      bm("M16", "C04", "2025-06-15", { number: 12, chairId: "D01", presentIds: ["D01", "D06"] }),
    ];
    db.relaxations = [
      { id: "R01", fy: "2025-26", form: "AOC-4", relaxedUntil: "2026-12-31", reference: "MCA General Circular No. 05/2026 - verify on mca.gov.in" },
      { id: "R02", fy: "2025-26", form: "MGT-7", relaxedUntil: "2027-01-31", reference: "MCA General Circular No. 05/2026 - verify on mca.gov.in" },
    ];
    /* previous year's work kept in history ("memory of previous works") */
    const g1 = db.meetings.find((m) => m.id === "G01");
    [["Notice", CD.DOCS.notice(db, g1)], ["Minutes", CD.DOCS.minutes(db, g1)]].forEach(([kind, text]) =>
      db.docs.push({ id: CD.U.uid("DOC"), companyId: "C02", fy: "2025-26", kind, title: kind + " - 10th AGM - 24-09-2025", meetingId: "G01", createdAt: "2025-09-01T10:00:00.000Z", text, source: "Template" }));
    CD.STORE.logWork(db, { companyId: "C02", what: "Demo data loaded with previous year's AGM documents" });
    return db;
  };
})((globalThis.CD = globalThis.CD || {}));
