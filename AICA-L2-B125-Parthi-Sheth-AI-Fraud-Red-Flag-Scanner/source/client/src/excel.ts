/* Excel report and blank template. */
import ExcelJS from "exceljs";
import { LEDGER_FIELDS, STAFF_FIELDS } from "../../server/src/reader";
export function save(blob: Blob, name: string) { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }
const XL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", F = "Calibri";
const AM = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0", DT = "dd-mmm-yyyy", day = (s: string) => (s ? new Date(`${s}T00:00:00Z`) : "");
type Col = [string, number, string?];
function sheet(wb: ExcelJS.Workbook, name: string, cols: Col[], rows: any[][]) {
  const w = wb.addWorksheet(name, { views: [{ state: "frozen", ySplit: 1 }] }); w.columns = cols.map((c) => ({ width: c[1] }));
  cols.forEach((c, i) => { const x = w.getCell(1, i + 1); x.value = c[0]; x.font = { name: F, bold: true, color: { argb: "FFFFFFFF" } }; x.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FF0E1B2C" } }; x.alignment = { wrapText: true, vertical: "middle" }; });
  rows.forEach((r, k) => r.forEach((v, i) => { const x = w.getCell(k + 2, i + 1); x.value = v; x.font = { name: F, size: 11, ...(v === "Critical" ? { bold: true, color: { argb: "FFD92D20" } } : v === "High" ? { bold: true, color: { argb: "FFB96A00" } } : {}) }; x.alignment = { vertical: "top", wrapText: rows.length < 3000, indent: typeof v === "string" ? 1 : 0 }; if (cols[i]![2]) x.numFmt = cols[i]![2]!; }));
  if (rows.length) w.autoFilter = { from: { row: 1, column: 1 }, to: { row: rows.length + 1, column: cols.length } };
  w.pageSetup = { orientation: "landscape", fitToPage: true, fitToWidth: 1, fitToHeight: 0, paperSize: 9 }; return w;
}
export async function exportExcel(data: any) {
  const wb = new ExcelJS.Workbook(), s = data.summary, d = data.dots, yes = (c: any, l: string) => (c.links.includes(l) ? "Yes" : "");
  const w = wb.addWorksheet("Summary", { views: [{ showGridLines: false }] }); w.columns = [{ width: 42 }, { width: 24 }, { width: 22 }, { width: 50 }];
  const rep = data.importReport, lines: any[][] = [["AI Fraud Red-Flag Scanner"], [data.title], [], ...(data.firm ? [["Firm", data.firm]] : []), ...(data.preparedBy ? [["Prepared by", data.preparedBy]] : []), ["Ledger", data.datasetName], ["Period", `${s.periodFrom} to ${s.periodTo}`], ...(rep ? [["Rows read", rep.read], ["Rows not tested (see Not Tested)", rep.issues.length]] : []), ["Payments tested", s.totalTxns], ["Value tested (₹)", s.totalValue], ["Risk score out of 100", s.riskScore, s.riskBand], ["Open red flags", s.exceptionCount], ["Marked false positive (left out of totals)", s.clearedCount], ["Payments with a red flag", s.flaggedTxns], ["Value of those payments (₹)", s.flaggedValue], [], ["Check", "Open red flags", "Value (₹)", "Status"], ...data.byType.map((b: any) => [b.label, b.notRun ? "" : b.count, b.notRun ? "" : b.amount, b.notRun ? `Not run: ${b.notRun}` : "Run"]), [], ["A payment can appear under more than one check, so the values above must not be added."], ["A red flag is a reason to look further. It is not proof of fraud."]];
  const head = lines.findIndex((l) => l[0] === "Check") + 1;
  lines.forEach((l, i) => l.forEach((v, j) => { const c = w.getCell(i + 1, j + 1); c.value = v; c.font = { name: F, size: i === 0 ? 16 : 11, bold: i === 0 || i + 1 === head, color: { argb: i + 1 === head ? "FFFFFFFF" : "FF0E1B2C" } }; if (i + 1 === head) c.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FF0E1B2C" } }; if (typeof v === "number") { c.numFmt = AM; c.alignment = { horizontal: "right" }; } }));
  const tx = new Map<number, any>(data.transactions.map((t: any) => [t.id, t]));
  w.pageSetup = { orientation: "landscape", fitToPage: true, fitToWidth: 1, fitToHeight: 0, paperSize: 9 };
  sheet(wb, "Red Flags", [["No.", 6], ["Risk", 10], ["Score", 8], ["Check", 32], ["Finding", 46], ["Vendor", 26], ["Date", 13, DT], ["Value (₹)", 15, AM], ["Invoices", 26], ["Why it was flagged", 66], ["Suggested audit procedure", 66], ["Status", 15], ["Auditor note", 34]], data.exceptions.map((e: any, i: number) => [i + 1, e.severity, e.score, e.typeLabel, e.title, e.vendor, day(e.date), e.amount, e.txnIds.slice(0, 30).map((x: number) => tx.get(x)?.invoiceNo).join(", "), e.reason, e.procedure, e.status === "false_positive" ? "False positive" : e.status === "reviewed" ? "Reviewed" : "Open", e.note]));
  sheet(wb, "Connect the Dots", [["Person", 24], ["Vendor", 28], ["Created the vendor", 13], ["Entered payments", 13], ["Approved payments", 13], ["Owns the account paid", 14], ["Steps held", 10], ["Payments", 11], ["Value (₹)", 16, AM]], d.chains.map((c: any) => [c.person, c.vendor, yes(c, "created"), yes(c, "entered"), yes(c, "approved"), yes(c, "received"), c.links.length, c.payments, c.amount]));
  sheet(wb, "Mutual Approvals", [["Person A", 24], ["Person B", 24], ["A entered, B approved", 16], ["B entered, A approved", 16], ["Value (₹)", 16, AM], ["Vendors paid both ways", 50]], d.pairs.map((p: any) => [p.a, p.b, p.aEntered, p.bEntered, p.amount, p.sharedVendors.join(", ")]));
  sheet(wb, "Ledger", [["Date", 13, DT], ["Vendor", 28], ["Invoice", 16], ["Amount (₹)", 15, AM], ["Bank account", 14], ["Entered by", 18], ["Approved by", 18], ["Narration", 36], ["Risk", 8], ["Red flags", 50]], data.transactions.map((t: any) => [day(t.date), t.vendor, t.invoiceNo, t.amount, t.bankAccount, t.enteredBy, t.approvedBy, t.narration, t.risk, t.flagTypes.join("; ")]));
  if (rep) sheet(wb, "Not Tested", [["Row in your file", 12], ["Reference", 30], ["Why it was not tested", 60]], rep.issues.map((x: any) => [x.row, x.ref, x.reason]));
  save(new Blob([await wb.xlsx.writeBuffer()], { type: XL }), "Fraud_Red_Flag_Report.xlsx");
}
export async function downloadTemplate() {
  const wb = new ExcelJS.Workbook(); sheet(wb, "Payments", LEDGER_FIELDS.map((f) => [f.label + (f.need ? " *" : ""), 20] as Col), []); sheet(wb, "Staff", STAFF_FIELDS.map((f) => [f.label, 22] as Col), []);
  save(new Blob([await wb.xlsx.writeBuffer()], { type: XL }), "Fraud_Scanner_Template.xlsx");
}
