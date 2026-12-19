import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { auditLookups, loadAudit } from "@/lib/data/audit";
import { ACTION_FILTER, ENTITY_LABEL, RANGES, describeAudit, type AuditFilter } from "@/lib/rules/audit";
import { fmtDateTime } from "@/lib/rules/certificates";
import { initials } from "@/lib/rules/roles";

export const metadata: Metadata = { title: "Audit Log" };

const KEYS = ["actor", "action", "entity", "range", "person", "client", "engagement"] as const;

/** S27: a read-only record of every change, filterable and exportable (R34). */
export default async function AuditLogPage({ searchParams }: { searchParams: Promise<AuditFilter> }) {
  await guardPage("/settings/audit-log");
  const f = await searchParams;
  const limit = Math.min(2000, Math.max(100, Number(f.limit ?? 100) || 100));
  const supabase = await createClient();
  const [lk, { data: chain }, result] = await Promise.all([
    auditLookups(),
    supabase.rpc("audit_chain_check"),
    loadAudit(f, limit).then((r) => ({ ...r, error: null as string | null }), (e: Error) => ({ entries: [], more: false, error: e.message })),
  ]);
  const c = chain as { ok: boolean; checked: number; broken_at?: number } | null;
  const filters = new URLSearchParams(KEYS.filter((k) => f[k]).map((k) => [k, f[k] as string]));
  const older = new URLSearchParams(filters); older.set("limit", String(limit + 200));
  const sel = (id: string, name: keyof AuditFilter, label: string, all: string, opts: [string, string][], width?: number) => (
    <div className="field" style={width ? { minWidth: width } : undefined}>
      <label htmlFor={id}>{label}</label>
      <select id={id} name={name} className="select" defaultValue={(f[name] as string) ?? (name === "range" ? "30" : "all")}>
        {all && <option value="all">{all}</option>}
        {opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );
  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div>
          <h2>Audit Log</h2>
          <p className="small muted">A read-only record of every change in Nishpaksh.</p>
        </div>
        <div className="actions">
          <a className="btn btn-secondary" href={`/settings/audit-log/export?${filters}`} download><Icon name="download" size={16} />Export</a>
        </div>
      </div>
      {c && c.ok ? (
        <div className="banner info" role="note" style={{ alignItems: "center" }}><Icon name="lock" size={20} />
          <span><b>Entries cannot be edited or deleted.</b> Each entry is chained to the one before it, so any tampering is detectable. Chain checked just now: all {c.checked.toLocaleString("en-IN")} entries intact.</span>
        </div>
      ) : c ? (
        <div className="banner red" role="alert"><Icon name="alert" size={20} />
          <span><b>The chain of fingerprints is broken at entry {c.broken_at}.</b> An entry may have been changed outside Nishpaksh. Keep this export and contact the person who maintains Nishpaksh.</span>
        </div>
      ) : null}
      <section className="card flush">
        <AutoFilter>
          {sel("aa", "actor", "Actor", "Anyone", [["system", "System"], ...lk.peopleList.map((p): [string, string] => [p.id, p.name])], 180)}
          {sel("ac", "action", "Action", "All actions", Object.entries(ACTION_FILTER))}
          {sel("ar", "entity", "Record type", "All records", Object.entries(ENTITY_LABEL).sort((a, b) => a[1].localeCompare(b[1])))}
          {sel("ad", "range", "Date range", "", RANGES)}
          {sel("ap", "person", "Person", "Any person", lk.peopleList.map((p) => [p.id, p.name]), 180)}
          {sel("acl", "client", "Client", "Any client", lk.clientList.map((p) => [p.id, p.name]), 180)}
          {sel("ae", "engagement", "Engagement", "Any engagement", lk.engagementList.map((p) => [p.id, p.name]), 180)}
          <button type="submit" className="sr-only">Apply filters</button>
        </AutoFilter>
        {result.error && <div className="banner red" role="alert" style={{ margin: 16 }}><div>{result.error}</div></div>}
        <table className="t t-audit">
          <thead><tr>
            <th scope="col" style={{ width: "13%" }}>Time</th><th scope="col" style={{ width: "17%" }}>Actor</th>
            <th scope="col" style={{ width: "24%" }}>Action</th><th scope="col" style={{ width: "21%" }}>Record</th>
            <th scope="col" style={{ width: "25%" }}>Before → after</th>
          </tr></thead>
          <tbody>
            {result.entries.length === 0 && <tr><td colSpan={5}><span className="muted">No entries match these filters.</span></td></tr>}
            {result.entries.map((e) => {
              const v = describeAudit(e, lk);
              const actor = e.actor_id ? lk.people.get(e.actor_id) ?? "Former user" : "System";
              return (
                <tr key={e.id}>
                  <td><span className="small">{fmtDateTime(e.at)}</span></td>
                  <td>
                    <div className="cell">
                      <span className="avatar soft">{e.actor_id ? initials(actor) : <Icon name="settings" size={14} />}</span>
                      <span style={{ fontWeight: 500 }}>{actor}</span>
                    </div>
                  </td>
                  <td>{v.action}</td>
                  <td>{v.record.href ? <Link className="small" href={v.record.href}>{v.record.label}</Link> : <span className="small">{v.record.label}</span>}</td>
                  <td>
                    <span className="small">
                      <span className="muted">{v.before ?? "—"}</span> <Icon name="arrow-right" size={12} /> <b>{v.after ?? "—"}</b>
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="card-f"><span>Newest first · {result.entries.length} shown</span>{result.more && <a className="btn btn-secondary btn-sm" href={`?${older}`}>Load older</a>}</div>
      </section>
    </>
  );
}
