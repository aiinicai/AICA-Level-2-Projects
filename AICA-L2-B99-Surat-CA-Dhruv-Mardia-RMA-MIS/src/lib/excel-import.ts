import * as XLSX from "xlsx";

export type Row = Record<string, unknown>;
/** Read a named sheet whose header sits on row `headerRow` (1-based). */
export function readSheet(buf: ArrayBuffer, sheet: string, headerRow: number): Row[] {
  const wb = XLSX.read(buf, { type: "array" });
  const ws = wb.Sheets[sheet];
  if (!ws) throw new Error(`Sheet "${sheet}" not found`);
  return XLSX.utils.sheet_to_json<Row>(ws, { range: headerRow - 1, defval: null });
}
const s = (v: unknown) => (v == null ? "" : String(v).trim());
const n = (v: unknown) => { const x = Number(String(v ?? "").replace(/[₹,\s]/g, "")); return s(v) === "" || !Number.isFinite(x) ? null : x; };

export type PlanRow<T> = { kind: "new" | "update" | "error"; label: string; note: string; data?: T };

export type StdData = { table: "compliance"; id: string; hours: number } | { table: "adhoc"; id?: string; name: string; team_id: string; task_type: string; hours: number };
export function planStandards(rows: Row[], items: { id: string; code: string }[], adhoc: { id: string; name: string }[], teams: { id: string; name: string }[]): PlanRow<StdData>[] {
  const out: PlanRow<StdData>[] = [];
  for (const r of rows) {
    const code = s(r["Code"]), task = s(r["Task"]), type = s(r["Type"]).toLowerCase(), hours = n(r["Base hours (Medium)"]);
    if (!code && !task) continue;
    const label = code ? `${code} – ${task}` : task;
    if (hours == null || hours <= 0) { out.push({ kind: "error", label, note: "Base hours missing" }); continue; }
    if (type === "compliance") {
      const it = items.find((i) => i.code.toLowerCase() === code.toLowerCase());
      out.push(it ? { kind: "update", label, note: `${hours} h`, data: { table: "compliance", id: it.id, hours } } : { kind: "error", label, note: "Unknown compliance code" });
    } else if (type === "ad-hoc" || type === "adhoc") {
      const team = teams.find((t) => t.name.toLowerCase() === s(r["Team"]).toLowerCase());
      if (!team) { out.push({ kind: "error", label, note: `Unknown team "${s(r["Team"])}"` }); continue; }
      if (task.length < 3) { out.push({ kind: "error", label, note: "Task name missing" }); continue; }
      const ex = adhoc.find((a) => a.name.toLowerCase() === task.toLowerCase());
      out.push({ kind: ex ? "update" : "new", label, note: `${team.name} · ${hours} h`, data: { table: "adhoc", ...(ex ? { id: ex.id } : {}), name: task, team_id: team.id, task_type: "general", hours } });
    } else out.push({ kind: "error", label, note: `Type must be Compliance or Ad-hoc` });
  }
  return out;
}

export type ClientData = { id?: string; row: { name: string; constitution: string; pan: string | null; gstin: string | null; industry: string | null; prev_year_turnover: number | null; turnover_fy: string | null } };
export function planClients(rows: Row[], existing: { id: string; name: string; pan: string | null }[], constitutions: string[]): PlanRow<ClientData>[] {
  const out: PlanRow<ClientData>[] = [];
  for (const r of rows) {
    const name = s(r["Client name"]);
    if (!name && Object.values(r).every((v) => s(v) === "")) continue;
    if (!name) { out.push({ kind: "error", label: "(no name)", note: "Client name missing" }); continue; }
    const pan = s(r["PAN"]).toUpperCase() || null;
    if (pan && !/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(pan)) { out.push({ kind: "error", label: name, note: `Invalid PAN ${pan}` }); continue; }
    const cRaw = s(r["Constitution"]);
    const constitution = constitutions.find((c) => c.toLowerCase() === cRaw.toLowerCase());
    if (!constitution) { out.push({ kind: "error", label: name, note: `Unknown constitution "${cRaw}"` }); continue; }
    const tRaw = r["Prev-year turnover (₹)"], t = n(tRaw);
    if (s(tRaw) !== "" && t == null) { out.push({ kind: "error", label: name, note: "Turnover is not a number" }); continue; }
    const ex = (pan && existing.find((e) => e.pan?.toUpperCase() === pan)) || existing.find((e) => e.name === name);
    out.push({ kind: ex ? "update" : "new", label: name, note: pan ?? "no PAN", data: { ...(ex ? { id: ex.id } : {}), row: {
      name, constitution, pan, gstin: s(r["GSTIN"]).toUpperCase() || null, industry: s(r["Industry / nature"]) || null,
      prev_year_turnover: t, turnover_fy: s(r["Financial year of turnover"]) || null } } });
  }
  return out;
}
