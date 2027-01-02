/* Turns a client's own sheet into ledger rows. Nothing is dropped silently:
   every row is either tested or listed with the reason. */
export type Cell = string | number;
export interface Table { headers: string[]; rows: { n: number; c: Cell[] }[] }

export const LEDGER_FIELDS: { key: string; label: string; need?: boolean; words: string[] }[] = [
  { key: "date", label: "Payment date", need: true, words: ["date", "payment date", "voucher date", "posting date", "doc date", "document date", "value date", "txn date", "vch date", "vch dt", "bill date", "paid on", "transaction date"] },
  { key: "vendor", label: "Vendor name", need: true, words: ["vendor", "vendor name", "party name", "party", "supplier", "supplier name", "payee", "beneficiary", "beneficiary name", "particulars", "ledger name", "paid to", "name of party", "account name"] },
  { key: "amount", label: "Amount", need: true, words: ["amount", "payment amount", "amount inr", "net amount", "amount paid", "paid amount", "net paid", "amt", "debit amount", "debit", "value"] },
  { key: "invoice", label: "Invoice number", words: ["invoice no", "invoice number", "invoice", "bill no", "bill number", "reference", "reference no", "ref no", "supplier invoice no", "supplier bill", "supplier bill no", "inv no"] },
  { key: "bank", label: "Vendor bank account paid", words: ["bank account", "bank account no", "account no", "account number", "beneficiary account", "beneficiary account no", "vendor bank account", "beneficiary a c", "beneficiary a c no", "a c no", "bank a c no"] },
  { key: "enteredBy", label: "Entered by (maker)", words: ["entered by", "prepared by", "created by", "maker", "maker id", "user", "user id", "posted by"] },
  { key: "approvedBy", label: "Approved by (checker)", words: ["approved by", "authorised by", "authorized by", "checker", "checker id", "authoriser", "authorizer", "approver", "released by", "passed by"] },
  { key: "narration", label: "Narration", words: ["narration", "description", "remarks", "text", "details"] },
  { key: "createdDate", label: "Vendor created on", words: ["vendor created date", "vendor created on", "vendor creation date"] },
  { key: "createdBy", label: "Vendor created by", words: ["vendor created by", "vendor creator", "vendor added by"] },
  { key: "gstin", label: "GSTIN", words: ["gstin", "vendor gstin", "gst no", "gst number", "gstin uin"] },
  { key: "pan", label: "PAN", words: ["pan", "vendor pan", "pan no", "pan number"] },
  { key: "gstStatus", label: "GSTIN status", words: ["gst status", "gstin status"] },
  { key: "bankChanged", label: "Bank account changed on", words: ["bank changed date", "bank changed on", "bank change date"] },
  { key: "prevBank", label: "Previous bank account", words: ["previous bank account", "old bank account"] },
  { key: "lastActive", label: "Vendor last active before period", words: ["last active date", "last transaction date", "last active"] },
];
export const STAFF_FIELDS: typeof LEDGER_FIELDS = [
  { key: "name", label: "Employee name", need: true, words: ["name", "employee name", "employee", "staff name"] },
  { key: "bank", label: "Bank account", need: true, words: ["bank account", "bank account no", "account no", "account number", "salary account"] },
  { key: "role", label: "Role", words: ["role", "designation", "department", "position"] },
];
const norm = (v: unknown) => String(v ?? "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
export function guess(headers: string[], fields: typeof LEDGER_FIELDS): Record<string, number> {
  const h = headers.map(norm), used = new Set<number>(), map: Record<string, number> = {};
  for (const f of fields) { map[f.key] = -1; for (const w of f.words) { const i = h.findIndex((x, n) => x === w && !used.has(n)); if (i >= 0) { map[f.key] = i; used.add(i); break; } } }
  return map;
}
export function toTable(grid: Cell[][]): Table {
  let hi = 0, best = 0;
  grid.slice(0, 15).forEach((r, i) => { const n = r.filter((c) => typeof c === "string" && c.trim() && !/^[\d₹]/.test(c)).length; if (n > best) { best = n; hi = i; } });
  const width = grid.reduce((w, r) => Math.max(w, r.length), 0);
  const headers = Array.from({ length: width }, (_, i) => String(grid[hi]?.[i] ?? "").trim() || `Column ${i + 1}`);
  const rows = grid.map((c, i) => ({ n: i + 1, c })).filter((r, i) => i > hi && r.c.some((x) => String(x ?? "").trim() !== ""));
  return { headers, rows };
}
/** Many exports print the company name above the headings. Offer it, and let the user correct it. */
export function guessCompany(grid: Cell[][]): string {
  const first = toTable(grid).rows[0]?.n ?? 1;
  for (const r of grid.slice(0, Math.max(0, first - 2))) {
    const t = r.map((c) => String(c ?? "").trim()).filter(Boolean);
    if (t.length === 1 && t[0]!.length <= 100 && /[A-Za-z]{3}/.test(t[0]!) && !/register|report|ledger|payment|statement|period|from .* to |as on|^date/i.test(t[0]!)) return t[0]!;
  }
  return "";
}
export function parseCsv(text: string): Cell[][] {
  const t = text.replace(/^\uFEFF/, ""), rows: string[][] = [[]]; let f = "", q = false;
  const first = t.split("\n")[0] ?? "", sep = [",", ";", "\t"].sort((a, b) => first.split(b).length - first.split(a).length)[0];
  const put = () => { rows[rows.length - 1]!.push(f.trim()); f = ""; };
  for (let i = 0; i < t.length; i++) { const c = t[i]!;
    if (q) { if (c === '"') { if (t[i + 1] === '"') { f += c; i++; } else q = false; } else f += c; }
    else if (c === '"') q = true; else if (c === sep) put(); else if (c === "\n") { put(); rows.push([]); } else if (c !== "\r") f += c; }
  put(); return rows;
}
const MON = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
/** Text dates are read the Indian way: day, month, year. Returns YYYY-MM-DD, or "" if it cannot be read. */
export function toIso(v: Cell | undefined): string {
  const mk = (y: number, m: number, d: number) => { if (y < 100) y += 2000; const t = new Date(Date.UTC(y, m - 1, d)); return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d ? t.toISOString().slice(0, 10) : ""; };
  if (typeof v === "number") return v > 20000 && v < 80000 ? new Date((Math.floor(v) - 25569) * 864e5).toISOString().slice(0, 10) : "";
  const t = String(v ?? "").trim(); let m;
  if ((m = t.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ].*)?$/))) return mk(+m[1]!, +m[2]!, +m[3]!);
  if ((m = t.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?: .*)?$/))) return mk(+m[3]!, +m[2]!, +m[1]!);
  if ((m = t.match(/^(\d{1,2})[-/. ]([A-Za-z]{3})[a-z]*[-/., ]+(\d{4}|\d{2})$/))) return mk(+m[3]!, MON.indexOf(m[2]!.toLowerCase()) + 1, +m[1]!);
  return "";
}
export function toAmount(v: Cell | undefined): number | null {
  if (typeof v === "number") return Number.isFinite(v) ? v : null;
  let t = String(v ?? "").replace(/[₹,\s]/g, "").replace(/^(rs\.?|inr)/i, "").replace(/\/-$/, "");
  if (/^\(.*\)$/.test(t)) t = `-${t.slice(1, -1)}`;
  return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : null;
}
/** "M/s. ABC Private Limited" and "abc pvt ltd" are the same vendor. */
export const vendorKey = (v: string) => v.toLowerCase().replace(/^m\/s\.?\s*/, "").replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").replace(/\bprivate\b/g, "pvt").replace(/\blimited\b/g, "ltd").trim().replace(/\s+/g, " ");
export const invoiceKey = (v: string) => (v === "—" ? "" : v.toUpperCase().replace(/[^A-Z0-9]+/g, " ").trim().split(" ").map((p) => p.replace(/^0+(?=\d)/, "")).join("").replace(/([A-Z])0+(?=\d)/g, "$1"));
const account = (v: Cell | undefined) => String(v ?? "").replace(/[\s'-]/g, "");

export interface ImportReport { read: number; tested: number; issues: { row: number; ref: string; reason: string }[]; notes: string[] }
export function readLedger(t: Table, map: Record<string, number>) {
  const txns: any[] = [], vendors = new Map<string, any>(), people = new Map<string, string>(), spell = new Map<string, Set<string>>();
  const rep: ImportReport = { read: t.rows.length, tested: 0, issues: [], notes: [] }; let badAcc = 0;
  for (const r of t.rows) {
    const g = (k: string) => (map[k] !== undefined && map[k]! >= 0 ? r.c[map[k]!] : ""), s = (k: string) => String(g(k) ?? "").trim();
    const name = s("vendor"), date = toIso(g("date")), amount = toAmount(g("amount")), ref = s("invoice") || name || "(blank)";
    const skip = (reason: string) => rep.issues.push({ row: r.n, ref, reason });
    if (/^(grand )?total/i.test(name) || (/^(grand )?total/i.test(s("date")))) { skip("Total line, not a payment"); continue; }
    if (!name) { skip("Vendor name is missing"); continue; }
    if (!date) { skip(s("date") ? `Date "${s("date")}" cannot be read` : "Date is missing"); continue; }
    if (amount === null) { skip(s("amount") ? `Amount "${s("amount")}" cannot be read` : "Amount is missing"); continue; }
    if (amount === 0) { skip("Amount is zero"); continue; }
    if (amount < 0) { skip("Negative amount (credit note or reversal)"); continue; }
    const person = (v: string) => { const k = v.toLowerCase().replace(/\s+/g, " "); if (!k) return ""; if (!people.has(k)) people.set(k, v.replace(/\s+/g, " ")); return people.get(k)!; };
    const k = vendorKey(name) || name.toLowerCase();
    let bank = account(g("bank")); if (/^\d(\.\d+)?E\+?\d+$/i.test(bank)) { bank = ""; badAcc++; }
    (spell.get(k) ?? spell.set(k, new Set()).get(k)!).add(name);
    const v = vendors.get(k) ?? { name, createdDate: "", createdBy: "", gstin: "", pan: "", gstStatus: "", bankAccount: "", previousBankAccount: "", bankChangedDate: "", lastActiveDate: "" };
    vendors.set(k, v);
    const keep = (f: string, x: string) => { if (x) v[f] = x; };
    keep("createdDate", toIso(g("createdDate"))); keep("createdBy", person(s("createdBy"))); keep("gstin", s("gstin")); keep("pan", s("pan")); keep("gstStatus", s("gstStatus")); keep("bankAccount", bank); keep("previousBankAccount", account(g("prevBank"))); keep("bankChangedDate", toIso(g("bankChanged"))); keep("lastActiveDate", toIso(g("lastActive")));
    txns.push({ date, vendor: v.name, invoiceNo: s("invoice") || "—", amount, bankAccount: bank || "—", paymentMode: "", enteredBy: person(s("enteredBy")), approvedBy: person(s("approvedBy")), narration: s("narration") });
  }
  rep.tested = txns.length;
  const merged = [...spell.values()].filter((x) => x.size > 1);
  if (merged.length) rep.notes.push(`${merged.length} vendor${merged.length > 1 ? "s were" : " was"} spelt in more than one way and treated as one, for example ${[...merged[0]!].slice(0, 2).map((x) => `"${x}"`).join(" and ")}.`);
  if (badAcc) rep.notes.push(`${badAcc} bank account number${badAcc > 1 ? "s were" : " was"} damaged by Excel (shown like 6.02E+13) and ignored. Format that column as Text and export again.`);
  return { txns, vendors: [...vendors.values()], rep };
}
