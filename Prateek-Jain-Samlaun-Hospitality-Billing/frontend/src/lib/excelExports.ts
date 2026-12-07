import { api } from "./api";
import { downloadExcel, num } from "./excel";

type Settings = Record<string, string>;
type Invoice = Record<string, string>;
type Line = Record<string, string>;
type Receipt = Record<string, string>;
type Adj = Record<string, string>;
type Guest = Record<string, string>;
type MenuItem = Record<string, string>;

async function settings(): Promise<Settings> {
  try {
    return await api<Settings>("/settings");
  } catch {
    return {};
  }
}

function biz(s: Settings) {
  return {
    "Business Name": s["Business Name"] || "",
    "GSTIN": s.GSTIN || "",
    "PAN": s.PAN || "",
    "Phone (Business)": s.Phone || "",
    "Email": s.Email || "",
    "SAC Code": s["SAC Code"] || "",
  };
}

/** Sales / all invoices — full accounting pack */
export async function exportSalesExcel() {
  const [s, invoices, allRc, allAdj] = await Promise.all([
    settings(),
    api<Invoice[]>("/invoices"),
    api<Receipt[]>("/receipts"),
    api<Adj[]>("/adjustments").catch(() => [] as Adj[]),
  ]);

  const summary = (invoices || []).map((inv, i) => {
    const grand = num(inv["Grand Total"]);
    const paid = num(inv["Paid/Adjusted"]);
    const bal = num(inv.Balance || grand - paid);
    const cgst = num(inv.CGST);
    const sgst = num(inv.SGST);
    return {
      "S.N.": i + 1,
      ...biz(s),
      "Invoice No": inv["Invoice No"] || "",
      "Date": inv.Date || "",
      "Time": inv.Time || "",
      "Party Name": inv["Guest Name"] || "",
      "Phone": inv.Mobile || "",
      "Guest ID": inv["Guest ID"] || "",
      "Bill Type": inv["Bill Type"] || "",
      "Sub Total (GST)": num(inv["Sub Total (GST Items)"]),
      "Sub Total (MRP)": num(inv["Sub Total (MRP Items)"]),
      "Discount %": num(inv["Discount %"]),
      "Discount Amt": num(inv["Discount Amt"]),
      "Taxable Value": num(inv["Taxable Value"]),
      "CGST %": num(s["CGST %"] || 2.5),
      "CGST Amt": cgst,
      "SGST %": num(s["SGST %"] || 2.5),
      "SGST Amt": sgst,
      "Total GST": cgst + sgst,
      "Round Off": num(inv["Round Off"]),
      "Grand Total": grand,
      "Paid / Adjusted": paid,
      "Balance": bal,
      "Payment Status": inv["Payment Status"] || "",
      "Invoice Status": inv.Status || "",
      "Total Qty": num(inv["Total Qty"]),
    };
  });

  const lines: Record<string, string | number>[] = [];
  let sn = 0;
  for (const inv of invoices || []) {
    try {
      const detail = await api<{ items: Line[] }>(`/invoices/${encodeURIComponent(inv["Invoice No"])}`);
      for (const it of detail.items || []) {
        sn += 1;
        lines.push({
          "S.N.": sn,
          "Invoice No": inv["Invoice No"] || "",
          "Invoice Date": inv.Date || "",
          "Party Name": inv["Guest Name"] || "",
          "Phone": inv.Mobile || "",
          "Item Code": it["Item Code"] || "",
          "Item Name": it["Item Name"] || "",
          "Qty": num(it.Qty),
          "Rate": num(it.Rate),
          "Amount": num(it.Amount),
          "Tax Type": it["Tax Type"] || "GST",
        });
      }
    } catch {
      /* skip */
    }
  }

  const payments = (allAdj || []).map((a, i) => ({
    "S.N.": i + 1,
    "Date": a.Date || "",
    "Receipt No": a["Receipt No"] || "",
    "Invoice No": a["Invoice No"] || "",
    "Party Name": a["Guest Name"] || "",
    "Method": a.Method || "",
    "Amount": num(a.Amount),
  }));

  const receipts = (allRc || []).map((r, i) => ({
    "S.N.": i + 1,
    "Receipt No": r["Receipt No"] || "",
    "Date": r.Date || "",
    "Time": r.Time || "",
    "Party Name": r["Guest Name"] || "",
    "Guest ID": r["Guest ID"] || "",
    "Type": r.Type || "",
    "Cash": num(r.Cash),
    "Bank": num(r.Bank),
    "Bank Mode": r["Bank Mode"] || "",
    "Total": num(r.Total),
    "Adjusted": num(r.Adjusted),
    "Unadjusted": num(r.Unadjusted),
    "Remarks": r.Remarks || "",
    "Received By": r["Received By"] || "",
  }));

  downloadExcel("Samlaun_Sales_Register", [
    { name: "Invoice Summary", rows: summary },
    { name: "Invoice Lines", rows: lines },
    { name: "Receipts", rows: receipts },
    { name: "Adjustments", rows: payments },
  ]);
}

/** Pending invoices only */
export async function exportPendingExcel() {
  const [s, invoices] = await Promise.all([settings(), api<Invoice[]>("/invoices")]);
  const pending = (invoices || []).filter(
    (i) =>
      i.Status !== "Cancelled" &&
      i["Payment Status"] !== "Paid" &&
      num(i.Balance || i["Grand Total"]) > 0
  );
  const rows = pending.map((inv, i) => {
    const grand = num(inv["Grand Total"]);
    const bal = num(inv.Balance || grand);
    const paid = num(inv["Paid/Adjusted"] || Math.max(grand - bal, 0));
    return {
      "S.N.": i + 1,
      ...biz(s),
      "Invoice No": inv["Invoice No"] || "",
      "Date": inv.Date || "",
      "Party Name": inv["Guest Name"] || "",
      "Phone": inv.Mobile || "",
      "Guest ID": inv["Guest ID"] || "",
      "Sub Total (GST)": num(inv["Sub Total (GST Items)"]),
      "Discount Amt": num(inv["Discount Amt"]),
      "Taxable Value": num(inv["Taxable Value"]),
      "CGST": num(inv.CGST),
      "SGST": num(inv.SGST),
      "Round Off": num(inv["Round Off"]),
      "Grand Total": grand,
      "Received": paid,
      "Balance Due": bal,
      "Payment Status": inv["Payment Status"] || "",
    };
  });
  downloadExcel("Samlaun_Pending_Invoices", [{ name: "Pending", rows }]);
}

/** Advances / unadjusted receipts */
export async function exportAdvanceExcel() {
  const [s, receipts, adjs] = await Promise.all([
    settings(),
    api<Receipt[]>("/receipts"),
    api<Adj[]>("/adjustments").catch(() => [] as Adj[]),
  ]);
  const adv = (receipts || []).filter((r) => r.Type !== "Refund");
  const rows = adv.map((r, i) => ({
    "S.N.": i + 1,
    ...biz(s),
    "Receipt No": r["Receipt No"] || "",
    "Date": r.Date || "",
    "Time": r.Time || "",
    "Party Name": r["Guest Name"] || "",
    "Guest ID": r["Guest ID"] || "",
    "Type": r.Type || "",
    "Cash": num(r.Cash),
    "Bank": num(r.Bank),
    "Bank Mode": r["Bank Mode"] || "",
    "Total": num(r.Total),
    "Adjusted": num(r.Adjusted),
    "Unadjusted": num(r.Unadjusted),
    "Remarks": r.Remarks || "",
    "Received By": r["Received By"] || "",
  }));
  const links = (adjs || [])
    .filter((a) => (a.Method || "").includes("Advance"))
    .map((a, i) => ({
      "S.N.": i + 1,
      "Date": a.Date || "",
      "Receipt No": a["Receipt No"] || "",
      "Invoice No": a["Invoice No"] || "",
      "Party Name": a["Guest Name"] || "",
      "Method": a.Method || "",
      "Amount": num(a.Amount),
    }));
  downloadExcel("Samlaun_Advance_Register", [
    { name: "Advances & Receipts", rows },
    { name: "Advance Adjustments", rows: links },
  ]);
}

/** Food menu */
export async function exportMenuExcel() {
  const [s, menu] = await Promise.all([
    settings(),
    api<MenuItem[]>("/menu?active_only=false"),
  ]);
  const rows = (menu || []).map((m, i) => ({
    "S.N.": i + 1,
    "Business Name": s["Business Name"] || "",
    "Item Code": m["Item Code"] || "",
    "Category": m.Category || "",
    "Item Name": m["Item Name"] || "",
    "Rate": num(m.Rate),
    "Tax Type": m["Tax Type"] || "GST",
    "HSN / SAC": s["SAC Code"] || "",
    "Active": m.Active || "Yes",
  }));
  downloadExcel("Samlaun_Food_Menu", [{ name: "Menu", rows }]);
}

/** Guest details — phone + party (+ id for accounts) */
export async function exportGuestsExcel() {
  const [s, guests] = await Promise.all([settings(), api<Guest[]>("/guests")]);
  const rows = [...(guests || [])]
    .filter((g) => (g["Guest Name"] || "").trim() && (g.Mobile || "").trim())
    .sort((a, b) => (a["Guest Name"] || "").localeCompare(b["Guest Name"] || ""))
    .map((g, i) => ({
      "S.N.": i + 1,
      "Phone": g.Mobile || "",
      "Party Name": g["Guest Name"] || "",
      "Guest ID": g["Guest ID"] || "",
      "Business Name": s["Business Name"] || "",
      "GSTIN": s.GSTIN || "",
    }));
  downloadExcel("Samlaun_Guest_Details", [{ name: "Guests", rows }]);
}
