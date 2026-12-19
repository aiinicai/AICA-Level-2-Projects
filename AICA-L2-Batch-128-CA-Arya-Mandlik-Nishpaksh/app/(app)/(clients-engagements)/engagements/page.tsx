import type { Metadata } from "next";
import Link from "next/link";
import { CEHeader } from "@/components/clients/CEHeader";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { Chip } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { engagementOverview } from "@/lib/data/engagements";
import { readinessFromCounts } from "@/lib/rules/engagements";
import { EngagementStatus } from "@/components/clients/EngagementStatus";
import { declarationsPending, notCleared } from "@/lib/rules/dashboard";

export const metadata: Metadata = { title: "Engagements" };

type Q = { q?: string; period?: string; status?: string; ready?: string; decl?: string };

export default async function EngagementsPage({ searchParams }: { searchParams: Promise<Q> }) {
  const { person } = await guardPage("/engagements");
  const q = await searchParams;
  const all = await engagementOverview();
  // "Engagements not cleared" on the dashboards opens this list with ?ready=not_cleared.
  const blocked = new Set(notCleared(all).map((e) => e.id));
  // "Engagement compliance" on the Admin dashboard opens it with ?decl=pending.
  const undeclared = new Set(declarationsPending(all).map((e) => e.id));
  const periods = [...new Set(all.map((e) => e.period))].sort().reverse();
  const s = (q.q ?? "").trim().toLowerCase();
  const rows = all.filter((e) =>
    (!s || [e.code, e.client_name, e.title, e.engagement_partner].some((v) => v.toLowerCase().includes(s))) &&
    (!q.period || q.period === "all" || e.period === q.period) &&
    (!q.status || q.status === "all" || (q.status === "awaiting" ? e.ep_status === "awaiting" : e.status === q.status)) &&
    (q.ready !== "not_cleared" || blocked.has(e.id)) &&
    (q.decl !== "pending" || undeclared.has(e.id)));
  const canCreate = ["admin", "partner", "manager"].includes(person.firm_role);
  const seesAll = person.firm_role === "admin" || person.is_risk_partner;

  return (
    <>
      <CEHeader role={person.firm_role} actions={canCreate && (
        <Link className="btn btn-primary" href="/engagements/new"><Icon name="plus" size={16} />New engagement</Link>
      )} />
      <section className="card flush">
        <div className="card-h">
          <h2>{rows.length} engagement{rows.length === 1 ? "" : "s"}</h2>
          <span className="small muted">{seesAll ? "Every engagement of the firm" : "Engagements you lead, review, created or work on"}</span>
        </div>
        <AutoFilter>
          <div className="field" style={{ minWidth: 260 }}>
            <label htmlFor="es">Search</label>
            <div style={{ position: "relative" }}>
              <span style={{ position: "absolute", left: 10, top: 9, color: "#5B6B7F" }}><Icon name="search" size={16} /></span>
              <input id="es" name="q" className="input" type="search" placeholder="Code, client, type or partner" defaultValue={q.q} style={{ paddingLeft: 32 }} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="ep">Period</label>
            <select id="ep" name="period" className="select" defaultValue={q.period ?? "all"}>
              <option value="all">All periods</option>
              {periods.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="est">Status</label>
            <select id="est" name="status" className="select" defaultValue={q.status ?? "all"}>
              <option value="all">All statuses</option><option value="draft">Draft</option><option value="awaiting">Awaiting partner</option>
              <option value="active">Active</option><option value="completed">Completed</option><option value="rejected">Rejected</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="erd">Readiness</label>
            <select id="erd" name="ready" className="select" defaultValue={q.ready ?? "all"}>
              <option value="all">Any readiness</option><option value="not_cleared">Not cleared (workspace locked)</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="edc">Declarations</label>
            <select id="edc" name="decl" className="select" defaultValue={q.decl ?? "all"}>
              <option value="all">Any</option><option value="pending">Declarations pending</option>
            </select>
          </div>
          <button type="submit" className="sr-only">Apply filters</button>
        </AutoFilter>
        <div className="t-scroll" role="region" aria-label="Engagements" tabIndex={0}>
        <table className="t t-fit">
          <thead>
            <tr>
              <th scope="col" style={{ width: "11%" }}>Engagement</th>
              <th scope="col" style={{ width: "15%" }}>Client</th>
              <th scope="col" style={{ width: "11%" }}>Type</th>
              <th scope="col" style={{ width: "9%" }}>Period</th>
              <th scope="col" style={{ width: "12%" }}>Engagement Partner</th>
              <th scope="col" style={{ width: "10%" }}>EQCR</th>
              <th scope="col" style={{ width: "8%" }}>Status</th>
              <th scope="col" style={{ width: "7%" }}>Declared</th>
              <th scope="col" style={{ width: "17%" }}>Readiness</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.id}>
                <td><Link href={`/engagements/${e.code}`} target="_blank" rel="noopener" style={{ fontWeight: 600, whiteSpace: "nowrap" }}>{e.code}</Link></td>
                <td>{e.client_name}{e.is_pie && <span className="tag" style={{ marginLeft: 6 }}>PIE</span>}</td>
                <td>{e.title}</td>
                <td>{e.period.replace(/-/g, "\u2011")}</td>
                <td>{e.engagement_partner}</td>
                <td>{e.eqcr ?? (e.is_pie ? <span style={{ color: "#B42318", fontWeight: 600 }}>Needed</span> : "—")}</td>
                <td><EngagementStatus e={e} /></td>
                <td>{e.team_size ? `${e.declared} of ${e.team_size}` : "—"}</td>
                <td><Chip chip={readinessFromCounts(e)} /></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={9} className="empty">No engagements match these filters.</td></tr>}
          </tbody>
        </table>
        </div>
      </section>
    </>
  );
}
