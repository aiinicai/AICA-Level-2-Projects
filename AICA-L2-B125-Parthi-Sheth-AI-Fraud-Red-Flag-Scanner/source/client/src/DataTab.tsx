import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import ExcelJS from "exceljs";
import { api } from "./api";
import { downloadTemplate, save } from "./excel";
import { exportStore, importStore } from "#runtime/client";
import { guess, guessCompany, LEDGER_FIELDS, parseCsv, STAFF_FIELDS, toAmount, toIso, toTable, type Cell } from "../../server/src/reader";

const card = "rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4";
const btn = "rounded-lg bg-[#0e1b2c] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 dark:bg-[#e8eff6] dark:text-[#0e1b2c]", btn2 = "rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-2 text-sm font-semibold text-[var(--text)]";
const plain = (v: any): Cell => (v === null || v === undefined ? "" : v instanceof Date ? (isNaN(+v) ? "" : v.toISOString().slice(0, 10)) : typeof v === "object" ? (v.error || (v.formula && v.result === undefined) ? "#ERROR" : v.richText ? v.richText.map((r: any) => r.text).join("") : "result" in v ? plain(v.result) : "text" in v ? plain(v.text) : "#ERROR") : typeof v === "boolean" ? String(v) : v);
const field = "mt-1 block w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm font-normal text-[var(--text)]";
interface Sheet { name: string; grid: Cell[][] }
async function readFile(f: File): Promise<Sheet[]> {
  if (/\.csv$/i.test(f.name)) return [{ name: f.name.replace(/\.csv$/i, ""), grid: parseCsv(await f.text()) }];
  if (!/\.xlsx$/i.test(f.name)) throw new Error("Please save the file as .xlsx or .csv first.");
  const wb = new ExcelJS.Workbook(), out: Sheet[] = [];
  try { await wb.xlsx.load(await f.arrayBuffer()); } catch { throw new Error("The file could not be opened. It may be damaged or password-protected."); }
  wb.eachSheet((ws) => { const grid: Cell[][] = []; ws.eachRow({ includeEmpty: true }, (row) => { const a: Cell[] = []; for (let c = 1; c <= ws.columnCount; c++) a.push(plain(row.getCell(c).value)); grid.push(a); }); if (grid.length > 1) out.push({ name: ws.name, grid }); });
  return out;
}
const MAPKEY = "fraudscan:";
function startMap(headers: string[], fields: typeof LEDGER_FIELDS) { try { const m = JSON.parse(localStorage.getItem(MAPKEY + headers.join("|").toLowerCase()) ?? "null"); if (m) return m; } catch { /* storage may be off */ } return guess(headers, fields); }

export function DataTab({ data, onDone }: { data: any; onDone: (msg: string, toDashboard?: boolean) => void }) {
  const qc = useQueryClient(), ledgerRef = useRef<HTMLInputElement>(null), staffRef = useRef<HTMLInputElement>(null), workRef = useRef<HTMLInputElement>(null);
  const [load, setLoad] = useState<null | { kind: "ledger" | "staff"; file: string; sheets: Sheet[]; i: number; map: Record<string, number>; company: string }>(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const fields = load?.kind === "staff" ? STAFF_FIELDS : LEDGER_FIELDS, table = load ? toTable(load.sheets[load.i]!.grid) : null;
  const pickFile = async (kind: "ledger" | "staff", f?: File) => {
    if (!f) return; setErr("");
    try { const sheets = await readFile(f); if (!sheets.length) throw new Error("No data was found in this file.");
      const fl = kind === "staff" ? STAFF_FIELDS : LEDGER_FIELDS, score = (s: Sheet) => Object.values(guess(toTable(s.grid).headers, fl)).filter((x) => x >= 0).length;
      const i = sheets.reduce((b, s, n) => (score(s) > score(sheets[b]!) ? n : b), 0);
      setLoad({ kind, file: f.name, sheets, i, map: startMap(toTable(sheets[i]!.grid).headers, fl), company: guessCompany(sheets[i]!.grid) });
    } catch (e: any) { setErr(e.message); }
  };
  const missing = load ? fields.filter((f) => f.need && !(load.map[f.key]! >= 0)) : [];
  const run = async () => {
    if (!load || !table) return; setBusy(true);
    try { localStorage.setItem(MAPKEY + table.headers.join("|").toLowerCase(), JSON.stringify(load.map)); } catch { /* fine */ }
    await new Promise((r) => setTimeout(r, 30));
    const grid = load.sheets[load.i]!.grid, r: any = load.kind === "ledger" ? await api.importLedger({ grid, map: load.map, datasetName: load.file.replace(/\.(csv|xlsx)$/i, ""), company: load.company }) : await api.importStaff({ grid, map: load.map });
    setBusy(false);
    if (!r.ok) { setErr(r.message); return; }
    const k = load.kind; setLoad(null); await qc.invalidateQueries({ queryKey: ["state"] }); onDone(r.message, k === "ledger" && !/not be tested/.test(r.message));
  };
  const sample = (key: string) => {
    const j = load!.map[key]!; if (!(j >= 0) || !table) return null;
    const v = table.rows.map((r) => r.c[j]).filter((x) => String(x ?? "").trim() !== ""), isDate = ["date", "createdDate", "bankChanged", "lastActive"].includes(key);
    const ok = (x: Cell | undefined) => (isDate ? !!toIso(x) : key === "amount" ? toAmount(x) !== null : true), bad = v.filter((x) => !ok(x)).length, f = v.find(ok) ?? v[0];
    return <span className="mt-1 block text-xs font-normal text-[var(--dim)]">{f === undefined ? "This column is empty" : `e.g. ${String(isDate && toIso(f) ? toIso(f).split("-").reverse().join("-") : f).slice(0, 28)}`}{bad > 0 && <b className="block text-[var(--accent)]">{bad} of {v.length} cannot be read</b>}</span>;
  };
  const rep = data.importReport;
  return (
    <div className="mt-4 grid gap-4">
      <section className={card}>
        <h2 className="text-lg font-bold text-[var(--text)]">Use your own ledger</h2>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-[var(--dim)]">Load a payment register in Excel or CSV. Only the date, vendor and amount are needed. Each extra column switches on more checks. The file is read on this computer and is not sent anywhere.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className={btn} onClick={() => ledgerRef.current?.click()}>↑ Load payment ledger</button>
          <button type="button" className={btn2} onClick={() => staffRef.current?.click()}>↑ Load staff list</button>
          <button type="button" className={btn2} onClick={downloadTemplate}>↓ Blank template</button>
          {[["ledger", ledgerRef], ["staff", staffRef]].map(([k, r]: any) => <input key={k} ref={r} type="file" accept=".csv,.xlsx" aria-label={k === "ledger" ? "Payment ledger file" : "Staff list file"} className="hidden" onChange={(e) => { void pickFile(k, e.target.files?.[0]); e.target.value = ""; }} />)}
        </div>
        {err && <p role="alert" className="mt-3 rounded-lg bg-[var(--red-bg)] px-3 py-2 text-sm text-[var(--accent)]">{err}</p>}
        {load && table && (
          <div className="mt-4 border-t border-[var(--border)] pt-4">
            <div className="flex flex-wrap items-end justify-between gap-3"><div><h3 className="font-bold text-[var(--text)]">Check the columns</h3><p className="text-sm text-[var(--dim)]">{load.file}, {table.rows.length} rows. Correct any column that looks wrong.</p></div>
              {load.sheets.length > 1 && <label className="text-xs text-[var(--dim)]">Sheet<select className="mt-1 block rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 text-sm text-[var(--text)]" value={load.i} onChange={(e) => { const i = +e.target.value; setLoad({ ...load, i, map: startMap(toTable(load.sheets[i]!.grid).headers, fields), company: guessCompany(load.sheets[i]!.grid) }); }}>{load.sheets.map((s, i) => <option key={i} value={i}>{s.name}</option>)}</select></label>}</div>
            {load.kind === "ledger" && <label className="mt-3 block max-w-md text-xs font-semibold text-[var(--dim)]">Company name (printed on the reports)
              <input value={load.company} maxLength={160} placeholder="Enter the client's name" onChange={(e) => setLoad({ ...load, company: e.target.value })} className={field} /></label>}
            <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">{fields.map((f) => (
              <label key={f.key} className="text-xs font-semibold text-[var(--dim)]">{f.label}{f.need ? " (needed)" : ""}
                <select value={load.map[f.key] ?? -1} onChange={(e) => setLoad({ ...load, map: { ...load.map, [f.key]: +e.target.value } })} className="mt-1 block w-full rounded-lg border bg-[var(--surface)] px-2 text-sm font-normal text-[var(--text)]" style={{ borderColor: f.need && !(load.map[f.key]! >= 0) ? "var(--accent)" : "var(--border)" }}>
                  <option value={-1}>Not available</option>{table.headers.map((h, i) => <option key={i} value={i}>{h}</option>)}</select>{sample(f.key)}</label>))}</div>
            <div className="mt-4 flex flex-wrap items-center gap-2"><button type="button" className={btn} disabled={busy || missing.length > 0} onClick={() => void run()}>{busy ? "Working…" : load.kind === "ledger" ? "Run the checks" : "Load the staff list"}</button><button type="button" className={btn2} onClick={() => setLoad(null)}>Cancel</button>{missing.length > 0 && <span className="text-sm text-[var(--accent)]">Choose: {missing.map((m) => m.label.toLowerCase()).join(", ")}</span>}</div>
          </div>)}
      </section>

      <Details key={`${data.company}|${data.firm}|${data.preparedBy}`} data={data} onSaved={async () => { await qc.invalidateQueries({ queryKey: ["state"] }); onDone("Report details saved."); }} />

      {rep && (
        <section className={card}>
          <h2 className="text-base font-bold text-[var(--text)]">What was read</h2>
          <p className="mt-1 text-sm text-[var(--text)]">{rep.read} rows read = {rep.tested} tested + {rep.issues.length} not tested</p>
          {rep.notes.map((n: string) => <p key={n} className="mt-1 text-sm text-[var(--dim)]">{n}</p>)}
          {rep.issues.length > 0 && <div className="mt-3 max-h-80 overflow-auto"><table className="w-full text-sm text-[var(--text)]"><thead><tr className="text-left text-xs text-[var(--dim)]"><th className="py-1 pr-3">Row</th><th className="pr-3">Reference</th><th>Why it was not tested</th></tr></thead><tbody>{rep.issues.slice(0, 200).map((x: any, i: number) => <tr key={i} className="border-t border-[var(--border)]"><td className="py-1.5 pr-3 font-mono">{x.row}</td><td className="pr-3">{x.ref}</td><td>{x.reason}</td></tr>)}</tbody></table>{rep.issues.length > 200 && <p className="mt-2 text-sm text-[var(--dim)]">First 200 shown. The Excel report lists them all.</p>}</div>}
        </section>)}

      <section className={card}>
        <h2 className="text-base font-bold text-[var(--text)]">Save and continue later</h2>
        <p className="mt-1 text-sm text-[var(--dim)]">Closing this page clears your ledger and review notes. Save a work file to keep them. It holds the full ledger, so store it safely.</p>
        <div className="mt-3 flex flex-wrap gap-2"><button type="button" className={btn2} onClick={() => save(new Blob([exportStore()], { type: "application/json" }), "fraud-scanner-work.json")}>↓ Save work</button><button type="button" className={btn2} onClick={() => workRef.current?.click()}>↑ Open saved work</button>
          <button type="button" className={btn2} onClick={async () => { if (!data.isDemo && !window.confirm("Replace your ledger and review notes with the demo data?")) return; await api.resetDemo({}); await qc.invalidateQueries({ queryKey: ["state"] }); onDone("Demo data restored."); }}>Load the demo data</button>
          <input ref={workRef} type="file" accept=".json" aria-label="Saved work file" className="hidden" onChange={async (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (!f) return; if (!importStore(await f.text())) { setErr("This is not a work file saved from this tool."); return; } await qc.invalidateQueries({ queryKey: ["state"] }); onDone("Saved work opened.", true); }} /></div>
      </section>

      <section className={card}>
        <h2 className="text-base font-bold text-[var(--text)]">Staff list ({data.employees.length})</h2>
        {data.employees.length ? <ul className="mt-1 grid gap-1 text-sm text-[var(--dim)] sm:grid-cols-2">{data.employees.slice(0, 40).map((e: any, i: number) => <li key={i}>{e.name}{e.role ? ` · ${e.role}` : ""} · <span className="font-mono">{e.bankAccount}</span></li>)}</ul> : <p className="mt-1 text-sm text-[var(--dim)]">None loaded, so vendor accounts are not being compared with staff accounts.</p>}
        <h2 className="mt-4 text-base font-bold text-[var(--text)]">Vendor details ({data.vendorMaster.length})</h2>
        <ul className="mt-1 grid gap-2 text-sm text-[var(--dim)] sm:grid-cols-2">{data.vendorMaster.slice(0, 60).map((v: any) => <li key={v.name} className="rounded-lg bg-[var(--bg)] px-3 py-2"><span className="font-medium text-[var(--text)]">{v.name}</span><span className="block text-xs">{[v.createdDate && `Created ${v.createdDate}`, v.createdBy && `by ${v.createdBy}`, v.bankAccount && `account ${v.bankAccount}`, v.bankChangedDate && `bank changed ${v.bankChangedDate}`, v.gstin && `GSTIN ${v.gstin}`, v.gstStatus].filter(Boolean).join(" · ") || "No details in the file"}</span></li>)}</ul>
        {data.vendorMaster.length > 60 && <p className="mt-2 text-sm text-[var(--dim)]">First 60 of {data.vendorMaster.length} shown.</p>}
      </section>
    </div>
  );
}

/* Names printed on the PDF and Excel reports. */
function Details({ data, onSaved }: { data: any; onSaved: () => void }) {
  const [v, setV] = useState({ company: data.company as string, firm: data.firm as string, preparedBy: data.preparedBy as string });
  return (
    <section className={card}>
      <h2 className="text-base font-bold text-[var(--text)]">Report details</h2>
      <p className="mt-1 text-sm text-[var(--dim)]">These names appear on the PDF cover and in the Excel report.</p>
      <div className="mt-3 grid gap-3 md:grid-cols-3">{([["company", "Company name", "Client's name"], ["firm", "Firm name", "Optional"], ["preparedBy", "Prepared by", "Optional"]] as const).map(([k, l, p]) => (
        <label key={k} className="text-xs font-semibold text-[var(--dim)]">{l}<input value={v[k]} maxLength={160} placeholder={p} onChange={(e) => setV({ ...v, [k]: e.target.value })} className={field} /></label>))}</div>
      <button type="button" className={`${btn2} mt-3`} onClick={async () => { await api.saveDetails(v); onSaved(); }}>Save details</button>
    </section>
  );
}
