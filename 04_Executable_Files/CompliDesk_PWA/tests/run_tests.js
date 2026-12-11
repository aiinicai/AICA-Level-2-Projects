/* CompliDesk AI - automated tests.  Run:  node tests/run_tests.js
   1. Reference check: annual filings, Board meetings and director checks match 97 reference results.
   2. Provision-wise checks of the event rules.
   3. Every agenda item drafts notice, minutes and extract without error.
   4. Board's report (full and abridged), Word/Excel export, masking and local-only AI. */
const path = require("path"), fs = require("fs"), assert = require("assert");
const ROOT = path.resolve(__dirname, "..");
global.CD = {};
["util", "law", "agenda", "docs", "engine", "store", "export", "ai", "demo"].forEach((f) => require(path.join(ROOT, "js", f + ".js")));
const { U, ENGINE: E, DOCS: D, AGENDA: A, STORE: ST, EXPORT: X, AI } = CD;
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); pass++; console.log("  ok  " + name); } catch (e) { fail++; console.log("  FAIL " + name + "\n       " + e.message); } };

console.log("1. Reference results (annual filings, Board meetings, directors)");
const ref = JSON.parse(fs.readFileSync(path.join(__dirname, "reference_results.json"), "utf8"));
const refDb = ST.normalise(JSON.parse(fs.readFileSync(path.join(__dirname, "reference_input.json"), "utf8")));
const r1 = E.run(refDb, U.parse(ref.as_on), { coreOnly: true });
t("97 compliance items identical (due date, status, days late, fee)", () => {
  const js = r1.items.map((i) => [i.company, i.fy, i.key, U.fmt(i.due), i.status, i.daysLate, i.addlFee].join("|")).sort();
  const exp = ref.items.map((x) => x.join("|")).sort();
  assert.deepStrictEqual(js, exp);
});
t("22 director findings identical", () => assert.deepStrictEqual(r1.directors.map((f) => [f.director, f.check, f.status, U.fmt(f.due)].join("|")).sort(), ref.directors.map((x) => x.join("|")).sort()));
t("s.164(2) flags identical", () => assert.deepStrictEqual(Object.keys(r1.flagged).sort(), ref.flagged));

console.log("2. Event rules");
const db = CD.DEMO.build();
const asOn = U.parse("2026-12-10");
const r = E.run(db, asOn);
const find = (pred) => r.items.find(pred);
t("SH-7 due 30 days after EGM increasing capital (s.64(1)); overdue fee 2 x normal fee", () => { const i = find((x) => x.key === "SH-7"); assert.strictEqual(U.fmt(i.due), "05-12-2026"); assert.strictEqual(i.status, E.S.OVERDUE); assert.strictEqual(i.addlFee, 1200); });
t("DIR-12 due 30 days after appointment of additional director (s.170(2), Rule 18)", () => { const i = find((x) => x.key === "DIR-12" && /Kavya/.test(x.compliance)); assert.strictEqual(U.fmt(i.due), "30-12-2026"); });
t("MGT-14 for public company Board resolution to issue securities (s.117(3)(g), 179(3)(c))", () => assert.ok(find((x) => x.key === "MGT-14" && x.companyId === "C02")));
t("No MGT-14 for private company Board resolutions (exemption 05-06-2015)", () => assert.ok(!r.items.some((x) => x.key === "MGT-14" && x.companyId === "C01")));
t("Rights offer period below 15 days flagged (s.62(1)(a)(i))", () => assert.ok(find((x) => x.key === "CHK" && /14 days/.test(x.note))));
t("Additional director to be regularised by next AGM (s.161(1))", () => { const i = find((x) => x.key === "S161"); assert.strictEqual(U.fmt(i.due), "30-09-2027"); });
t("PAS-3: 15 days for private placement (s.42(9)), 30 days otherwise (s.39(4))", () => {
  const m = { id: "T1", companyId: "C01", type: "BM", date: "2026-11-01", agenda: [{ itemId: "bm_allotment", params: { basis: "Private placement (s.42 & 62(1)(c))", number: 100 } }, { itemId: "bm_allotment", params: { basis: "Rights issue (s.62(1)(a))", number: 100 } }], filed: {} };
  const it = E.meetingEventItems(db, db.companies[0], [m], asOn).filter((x) => x.key === "PAS-3");
  assert.deepStrictEqual(it.map((x) => U.fmt(x.due)), ["16-11-2026", "01-12-2026"]);
});
t("MR-1 within 60 days only for public companies (s.196(4))", () => {
  const d2 = U.clone(db);
  d2.positions.push({ id: "PX", companyId: "C02", personId: "D01", designation: "Whole-time Director", appointedOn: "2026-11-15", dir2: true, dir8: true, history: [], filed: {} });
  d2.positions.push({ id: "PY", companyId: "C01", personId: "D02", designation: "Managing Director", appointedOn: "2026-11-15", dir2: true, dir8: true, history: [], filed: {} });
  const items = E.run(d2, asOn).items.filter((x) => x.key === "MR-1");
  assert.strictEqual(items.length, 1); assert.strictEqual(U.fmt(items[0].due), "14-01-2027");
});
t("Change in designation keeps history and triggers DIR-12", () => {
  const d2 = U.clone(db);
  const p = d2.positions.find((x) => x.id === "P08");
  p.history.push({ date: "2026-12-01", from: "Additional Director", to: "Director" }); p.designation = "Director";
  assert.strictEqual(D.designationOn(p, "2026-11-30"), "Additional Director");
  assert.strictEqual(D.designationOn(p, "2026-12-02"), "Director");
  assert.ok(E.run(d2, asOn).items.some((x) => x.key === "DIR-12" && /to Director/.test(x.compliance)));
});
t("Minimum directors for a public company is 3 (s.149(1))", () => { const i = find((x) => x.companyId === "C02" && x.compliance === "Minimum number of directors"); assert.strictEqual(i.status, E.S.COMPLIANT); });
t("Multi-year selection: items filtered by financial year", () => { const fy = r.items.filter((i) => E.inFy(i, "2025-26")); assert.ok(fy.length > 0 && fy.every((i) => !/^\d{4}-\d{2}$/.test(i.fy) || i.fy === "2025-26")); });

console.log("3. Documents for every agenda item");
const SAMPLE = { person: "D02", persons: ["D01", "D02"], signatories: ["D01"], add: ["D01"], remove: [], statutes: CD.LAW.STATUTES.map((s) => s.id), fyEnd: "2026-03-31", gmDate: "2026-12-30", open: "2026-12-20", close: "2027-01-10", fromCap: 1000000, toCap: 5000000, number: 50000, fv: 10, price: 25, ratio: "1:1", firm: "Demo & Co", frn: "000000S", toFy: "2030-31", bank: "Demo Bank", allottees: "A - 100\nB - 200" };
A.ITEMS.forEach((it) => t(it.id + " (" + it.types.join("/") + ")", () => {
  const type = it.types[0];
  const p = Object.assign(A.defaults(it), SAMPLE);
  const m = { id: "TM", companyId: "C02", type, number: 5, date: "2026-12-01", chairId: "D05", presentIds: ["D02", "D03", "D05"], agenda: [{ itemId: it.id, params: p }], filed: {}, membersPresent: 7 };
  const n = D.notice(db, m), mi = D.minutes(db, m);
  assert.ok(n.length > 300 && mi.length > 300);
  assert.ok(!/undefined|NaN|\[object/.test(n + mi), "bad token in output");
  if (it.resolution) { const ex = D.extract(db, m, 0); assert.ok(/CERTIFIED TRUE COPY/.test(ex) && !/undefined|NaN/.test(ex)); }
}));

console.log("4. Board's report, export, privacy");
t("Full Board's report for public company includes 2025 POSH & Maternity Benefit disclosures", () => { const b = D.boardsReport(db, "C02", "2026-03-31"); assert.ok(/MATERNITY BENEFIT ACT/.test(b) && /pending for more than ninety days/.test(b) && !/undefined|NaN/.test(b)); });
t("Board's report states a gap over 120 days instead of asserting compliance (s.173(1))", () => { const b = D.boardsReport(db, "C02", "2027-03-31"); assert.ok(/130 days between 10-01-2026 and 20-05-2026 exceeded 120 days/.test(b)); });
t("Abridged Board's report (Rule 8A) for small company", () => { const b = D.boardsReport(db, "C01", "2026-03-31"); assert.ok(/Rule 8A/.test(b) && !/MATERNITY/.test(b)); });
t("Board's report picks up directors' changes and Board meetings from records", () => { const b = D.boardsReport(db, "C02", "2026-03-31"); assert.ok(/Priya Desai \(Demo\) was appointed as Chief Financial Officer/.test(b) && /met four \(4\) times/i.test(b)); });
t("Word export is a valid ZIP with document.xml", () => { const z = Buffer.from(X.docx("# T\n## H\n| a | b |\n| 1 | 2 |\nbody")); assert.strictEqual(z.readUInt32LE(0), 0x04034b50); assert.ok(z.includes(Buffer.from("word/document.xml"))); });
t("Excel export contains three sheets", () => { const z = Buffer.from(X.calendar(r, asOn, "Firm")); assert.ok(z.includes(Buffer.from("xl/worksheets/sheet3.xml"))); });
t("Amount in words (Indian system)", () => { assert.strictEqual(U.words(100000000), "Ten Crore"); assert.strictEqual(U.inr(46880000), "4,68,80,000"); });
t("PAN, CIN, e-mail and mobile masked before AI, restored after", () => { const s = "CIN U45200KA2015PLC000002 PAN ABCDE1234F a@b.com 9876543210"; const [m, k] = AI.mask(s); assert.ok(!/ABCDE1234F|U45200|a@b.com|9876543210/.test(m)); assert.strictEqual(AI.unmask(m, k), s); });
t("Cloud AI addresses refused; localhost allowed", () => { assert.strictEqual(AI.isLocal("https://api.example.com/v1/chat/completions"), false); assert.strictEqual(AI.isLocal("http://localhost:1234/v1/chat/completions"), true); });
t("Backup file restores every record (round trip)", () => { const d = ST.normalise(JSON.parse(JSON.stringify(db))); ["companies", "persons", "positions", "meetings", "fyRecords", "docs"].forEach((k) => assert.strictEqual(d[k].length, db[k].length, k)); });

console.log("\n" + pass + " passed, " + fail + " failed");
process.exit(fail ? 1 : 0);
