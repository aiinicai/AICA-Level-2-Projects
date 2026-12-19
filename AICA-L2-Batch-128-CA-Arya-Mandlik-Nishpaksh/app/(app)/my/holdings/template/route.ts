import ExcelJS from "exceljs";
import { getCurrentPerson } from "@/lib/session";
import { loadIsinMaster } from "@/lib/data/isin";

/**
 * Excel template for uploading holdings (DEVELOPMENT_PLAN §9, Phase 3): pick the company
 * from a drop-down of the ISIN master and the ISIN fills in by look-up.
 */
export async function GET() {
  const me = await getCurrentPerson();
  if (!me) return new Response("Sign in first.", { status: 401 });
  const master = await loadIsinMaster();

  const wb = new ExcelJS.Workbook();
  wb.creator = "Nishpaksh";
  const ws = wb.addWorksheet("Holdings", { views: [{ state: "frozen", ySplit: 1 }] });
  const list = wb.addWorksheet("Companies");
  const help = wb.addWorksheet("How to fill");

  list.columns = [{ header: "Company", key: "c", width: 60 }, { header: "ISIN", key: "i", width: 16 }, { header: "NSE symbol", key: "s", width: 16 }];
  master.forEach((m) => list.addRow({ c: m.company_name, i: m.isin, s: m.symbol ?? "" }));
  list.getRow(1).font = { bold: true };
  list.state = "hidden";
  const last = master.length + 1;
  const names = `Companies!$A$2:$A$${last}`;
  const table = `Companies!$A$2:$B$${last}`;

  ws.columns = [
    { header: "Holder", key: "holder", width: 14 },
    { header: "Company", key: "company", width: 52 },
    { header: "ISIN", key: "isin", width: 16 },
    { header: "Quantity", key: "quantity", width: 12 },
    { header: "As of (DD/MM/YYYY)", key: "as_of", width: 20 },
  ];
  const head = ws.getRow(1);
  head.font = { bold: true, color: { argb: "FFFFFFFF" } };
  head.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FF1F3A5F" } };
  const today = new Date();
  for (let r = 2; r <= 501; r++) {
    ws.getCell(`A${r}`).dataValidation = { type: "list", allowBlank: true, formulae: ['"Self,Spouse,Dependant"'],
      showErrorMessage: true, errorTitle: "Holder", error: "Choose Self, Spouse or Dependant." };
    ws.getCell(`B${r}`).dataValidation = { type: "list", allowBlank: true, formulae: [names],
      showErrorMessage: true, errorTitle: "Company", error: "Pick the company from the list." };
    ws.getCell(`C${r}`).value = { formula: `IF(B${r}="","",IFERROR(VLOOKUP(B${r},${table},2,FALSE),"Not in list"))` };
    ws.getCell(`C${r}`).fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FFF1F5F9" } };
    ws.getCell(`D${r}`).dataValidation = { type: "decimal", operator: "greaterThan", formulae: [0], allowBlank: true,
      showErrorMessage: true, errorTitle: "Quantity", error: "Enter the number of shares (more than 0)." };
    ws.getCell(`E${r}`).numFmt = "dd/mm/yyyy";
    ws.getCell(`E${r}`).dataValidation = { type: "date", operator: "lessThanOrEqual", formulae: [today], allowBlank: true,
      showErrorMessage: true, errorTitle: "As of", error: "Enter a date that is not in the future." };
  }

  help.columns = [{ width: 110 }];
  [
    "How to fill the Nishpaksh holdings template",
    "",
    "1. One row per holding of listed equity shares held by you, your spouse or dependants.",
    "2. Holder: choose Self, Spouse or Dependant.",
    "3. Company: pick from the drop-down (the NSE list of companies). The ISIN fills in by itself; do not type it.",
    "4. Quantity: number of shares. As of: the date of your demat statement (not in the future).",
    "5. Mutual funds are not listed here. Answer the mutual fund question in your declaration instead.",
    "6. Save the file and upload it in My holdings, Upload Excel. You see which rows were accepted before anything is imported.",
  ].forEach((t, i) => { const row = help.addRow([t]); if (i === 0) row.font = { bold: true, size: 14 }; });

  const buf = await wb.xlsx.writeBuffer();
  return new Response(buf as ArrayBuffer, {
    headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "Content-Disposition": 'attachment; filename="nishpaksh-holdings-template.xlsx"',
      "Cache-Control": "no-store",
    },
  });
}
