// Run with: npm test. Checks the demo, each difficult import case and the Connect the Dots logic.
import { Actions as A, ctx, R } from "../out/t.mjs";
let pass = 0, fail = 0; const J = JSON.stringify, L = [];
const ok = (n, got, want) => { const y = J(got) === J(want); y ? pass++ : fail++; L.push(`${y ? "PASS" : "FAIL"}  ${n}${y ? "" : `\n      expected ${J(want)}\n      got      ${J(got)}`}`); };
const state = () => A.getState.handler(ctx, {});
const H = "Voucher Date,Party Name,Bill No,Amount,Account No,Entered By,Approved By,Vendor Created By,GSTIN,PAN,GST Status,Bank Changed On,Vendor Created On,Last Active Date";
const load = async (rows, head = H) => { const grid = R.parseCsv([head, ...rows].join("\n")), r = await A.importLedger.handler(ctx, { grid, map: R.guess(R.toTable(grid).headers, R.LEDGER_FIELDS), datasetName: "Test", company: "" }); return { r, s: await state() }; };
const types = (s) => s.exceptions.map((e) => e.type).sort();
let s = await state();
L.push("DEMO DATA");
const demo = { bank_change: ["Vertex Components"], sod_conflict: ["Kavya Consultancy", "NexGen Traders"], self_approval: ["Crescent IT Services", "Kavya Consultancy", "NexGen Traders"], gstin_mismatch: ["Orbit Stationery", "QuickServe Manpower"], dormant_vendor: ["Sahara Trading Co"], vendor_created_same_day: ["NexGen Traders"], bank_match: ["Delta Office Supplies", "Kavya Consultancy"], duplicate: ["BrightLine Logistics", "Falcon Steel Traders", "GreenLeaf Catering"], round: ["Crescent IT Services", "EverNest Facilities", "Horizon Travels", "Kavya Consultancy"], weekend: ["Indigo Print Works", "Jain Hardware Co", "Kavya Consultancy", "Metro Courier"], unusual: ["Horizon Travels", "Kavya Consultancy", "Metro Courier", "NovaSoft Solutions"] };
for (const k in demo) ok(`${k}: exactly the planted vendors`, s.exceptions.filter((e) => e.type === k).map((e) => e.vendor).sort(), demo[k]);
ok("split: both planted vendors are found", ["Aarav Packaging", "Lotus Electricals"].every((v) => s.exceptions.some((e) => e.type === "split" && e.vendor === v)), true);
ok("Six ordinary vendors have no flag", s.vendors.filter((v) => !v.flags).length, 6);
ok("All 12 checks run", s.summary.rulesRun, 12);
ok("One person holds all four steps", s.dots.chains[0].person + "/" + s.dots.chains[0].vendor + "/" + s.dots.chains[0].links.length, "Rohit Verma/Kavya Consultancy/4");
ok("The pair who approve each other is found", s.dots.pairs.map((p) => p.a + "+" + p.b), ["Amit Desai+Vikram Singh"]);
ok("People behind payments add up to all payments", s.dots.hands.reduce((a, h) => a + h.payments, 0), s.summary.totalTxns);
const k0 = s.exceptions[0], v0 = s.summary; await A.setReview.handler(ctx, { key: k0.key, status: "false_positive", note: "x" }); s = await state();
ok("A false positive leaves the totals but stays in the list", [s.summary.exceptionCount, s.exceptions.length, s.summary.clearedCount], [v0.exceptionCount - 1, v0.exceptionCount, 1]);

L.push("", "IMPORTING REAL-LIFE FILES"); let x;
x = await load(["15-12-2026,Vendor A,1,50001,11111", "16/12/2026,Vendor B,2,\"1,25,001.00\",22222", "17-Dec-2026,Vendor C,3,₹ 900,33333"]);
ok("Indian dates and amounts are read", x.s.transactions.map((t) => [t.date, t.amount]), [["2026-12-15", 50001], ["2026-12-16", 125001], ["2026-12-17", 900]]);
ok("Demo staff are never used for a real ledger", [x.s.employees.length, x.s.byType.find((b) => b.type === "bank_match").notRun], [0, "no staff list loaded"]);
ok("Checks without data show as not run", x.s.byType.filter((b) => b.notRun).map((b) => b.type).sort(), ["bank_match", "gstin_mismatch", "self_approval", "sod_conflict", "vendor_created_same_day"]);
x = await load(["15-12-2026,Vendor A,1,50001,1", "31-02-2026,Vendor A,2,900,1", "16-12-2026,,3,700,1", "17-12-2026,Vendor A,4,,1", "18-12-2026,Vendor A,5,-45001,1", "Total,,,50001,"]);
ok("Every row is tested or listed with a reason", [x.s.importReport.read, x.s.importReport.tested, x.s.importReport.issues.map((i) => i.row)], [6, 1, [3, 4, 5, 6, 7]]);
ok("A file that cannot be read keeps the earlier data", [(await load(["x,y,z,w,v"])).r.ok, (await state()).summary.totalTxns], [false, 1]);
ok("Maker = checker is flagged, ignoring capitals", types((await load(["15-12-2026,Vendor A,1,45001,1,Ravi,RAVI"])).s), ["self_approval"]);
ok("Maker and checker different: nothing flagged", types((await load(["15-12-2026,Vendor A,1,45001,1,Ravi,Meena"])).s), []);
x = await load(["15-12-2026,M/s. ABC Private Limited,INV-009,45001,1", "17-12-2026,Abc Pvt Ltd,inv 9,45001,1"]);
ok("Same vendor and invoice written differently", [x.s.exceptions.map((e) => e.score), x.s.summary.vendorCount], [[90], 1]);
ok("ABC Ltd and ABC LLP stay separate", (await load(["15-12-2026,ABC Ltd,9,45001,1", "17-12-2026,ABC LLP,9,45001,1"])).s.summary.vendorCount, 2);
ok("Same invoice, slightly different amount", types((await load(["15-12-2026,A,INV9,45001,1", "17-12-2026,A,INV9,44900,1"])).s), ["duplicate"]);
ok("Same invoice paid in two halves is not flagged", types((await load(["15-12-2026,A,INV9,45001,1", "17-12-2026,A,INV9,25001,1"])).s), []);
ok("Same invoice paid again after 60 days", types((await load(["15-10-2026,A,INV9,45001,1", "14-12-2026,A,INV9,45001,1"])).s), ["duplicate"]);
ok("Equal amounts, no invoice number, far apart: not flagged", types((await load(["15-09-2026,A,,45001,1", "14-12-2026,A,,45001,1"])).s), []);
ok("Split over 3 days", types((await load(["15-12-2026,A,1,49001,1", "16-12-2026,A,2,48002,1", "18-12-2026,A,3,47003,1"])).s), ["split"]);
ok("Spread over 4 days or more: not a split", types((await load(["14-12-2026,A,1,49001,1", "16-12-2026,A,2,48002,1", "18-12-2026,A,3,47003,1"])).s), []);
x = await load(["15-12-2026,A,1,45001,1,,,,24AAECA4821F1Z5,ZZZZZ4821F"]);
ok("PAN mismatch with blank status is titled correctly", x.s.exceptions.map((e) => e.title), ["A — GSTIN/PAN mismatch"]);
x = await load(["15-12-2026,A,1,45001,6.02E+13"]); ok("Account numbers damaged by Excel are reported", x.s.importReport.notes.length, 1);
ok("Headings below title rows are found", R.toTable(R.parseCsv("My Company\nReport for Dec\n" + H + "\n15-12-2026,A,1,5,1")).headers[1], "Party Name");
x = await load(["15-12-2026,A,1,45001,50100111222333,Ravi,Meena,Ravi"]); const sg = [["Employee Name", "Designation", "Account Number"], ["Ravi", "Clerk", "50100111222333"]];
await A.importStaff.handler(ctx, { grid: sg, map: R.guess(sg[0], R.STAFF_FIELDS) }); s = await state();
ok("Your own staff list is matched", [types(s), s.dots.chains[0]?.links], [["bank_match"], ["created", "entered", "received"]]);
ok("An open Critical flag is never shown as low risk", s.summary.riskBand !== "Low risk", true);

ok("Company name is picked from the line above the headings", ["Sample Industries (fictional)\nPayment register for 2026\n\n", "Payment register for 2026\n", ""].map((t) => R.guessCompany(R.parseCsv(t + H + "\n15-12-2026,A,1,5,1"))), ["Sample Industries (fictional)", "", ""]);
{ const g = R.parseCsv(H + "\n15-12-2026,A,1,5,1"), m = R.guess(g[0], R.LEDGER_FIELDS), put = async (company) => { await A.importLedger.handler(ctx, { grid: g, map: m, datasetName: "File", company }); const z = await state(); return [z.title, z.firm]; };
  await A.saveDetails.handler(ctx, { company: "Old Client", firm: "My Firm", preparedBy: "" });
  ok("A new ledger never keeps the previous client's name; the firm name stays", [await put("New Client"), await put("")], [["New Client", "My Firm"], ["File", "My Firm"]]); }

L.push("", "SIZE");
const big = []; for (let i = 0; i < 10000; i++) { const d = new Date(Date.UTC(2026, 0, 5) + Math.floor(i / 500) * 14 * 864e5 + (i % 5) * 864e5); big.push(`${d.toISOString().slice(0, 10)},V${i % 500},I${i},${10013 + ((i * 7919) % 30000)},${100000 + (i % 500)}`); }
for (let i = 0; i < 40; i++) big.push(`2026-12-19,V${i},W${i},${20001 + i},${100000 + i}`);
const t0 = Date.now(); x = await load(big); const ms = Date.now() - t0;
 ok("10,040 ordinary payments do not score as high risk", [x.s.summary.totalTxns, x.s.summary.riskScore < 20], [10040, true]);
ok("10,040 payments finish within 10 seconds", ms < 10000, true);
const one = []; for (let i = 0; i < 5000; i++) one.push(`15-12-2026,Same Vendor,I${i},${30000 + i},1`); const t1 = Date.now(); await load(one); ok("5,000 payments to one vendor finish within 10 seconds", Date.now() - t1 < 10000, true);
L.push("", `RESULT: ${pass} passed, ${fail} failed`); console.log(L.join("\n")); process.exitCode = fail ? 1 : 0;
