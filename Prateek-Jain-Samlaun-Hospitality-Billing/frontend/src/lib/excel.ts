import * as XLSX from "xlsx";

export type SheetSpec = {
  name: string;
  rows: Record<string, string | number | null | undefined>[];
};

function stamp() {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}`;
}

/** Download one or more sheets as .xlsx (Excel). */
export function downloadExcel(filenameBase: string, sheets: SheetSpec[]) {
  const wb = XLSX.utils.book_new();
  for (const s of sheets) {
    const safe = (s.name || "Sheet").slice(0, 31);
    const aoa: (string | number)[][] = [];
    if (!s.rows.length) {
      aoa.push(["(No data)"]);
    } else {
      const keys = Object.keys(s.rows[0]);
      aoa.push(keys);
      for (const row of s.rows) {
        aoa.push(keys.map((k) => {
          const v = row[k];
          if (v === null || v === undefined) return "";
          return typeof v === "number" ? v : String(v);
        }));
      }
    }
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    // Approximate column widths
    if (aoa[0]) {
      ws["!cols"] = aoa[0].map((h) => ({
        wch: Math.min(36, Math.max(12, String(h).length + 2)),
      }));
    }
    XLSX.utils.book_append_sheet(wb, ws, safe);
  }
  XLSX.writeFile(wb, `${filenameBase}_${stamp()}.xlsx`);
}

export function num(v: unknown): number {
  const n = Number(String(v ?? "").replace(/,/g, ""));
  return Number.isFinite(n) ? n : 0;
}
