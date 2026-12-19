import type { Metadata } from "next";
import Link from "next/link";
import { CEHeader } from "@/components/clients/CEHeader";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { YesNo } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { applyClientFilters, groupLabel, loadDirectory, type ClientFilter as Q, type ClientRow } from "@/lib/data/directory";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Clients" };

const STATUS_STYLE: Record<ClientRow["status"], { cls: string; style?: React.CSSProperties; label: string }> = {
  active: { cls: "chip s-neutral", style: { background: "#E6F4EC", color: "#116A3A", borderColor: "#BFE3CD" }, label: "Active" },
  inactive: { cls: "chip s-neutral", label: "Inactive" },
  prospect: { cls: "chip s-notcleared", label: "Prospect" },
};

export default async function ClientsPage({ searchParams }: { searchParams: Promise<Q> }) {
  const { person } = await guardPage("/clients");
  const q = await searchParams;
  const supabase = await createClient();
  const [dir, { data: engs }] = await Promise.all([
    loadDirectory(),
    supabase.from("engagements").select("client_id").neq("status", "rejected"),
  ]);
  const engCount = new Map<string, number>();
  for (const e of engs ?? []) engCount.set(e.client_id, (engCount.get(e.client_id) ?? 0) + 1);

  const rows = applyClientFilters(dir.clients, q);
  const nClients = dir.clients.filter((c) => c.status !== "prospect").length;
  const nProspects = dir.clients.length - nClients;
  const canAdd = person.firm_role === "admin" || person.firm_role === "partner";
  const partners = dir.people.filter((p) => p.firm_role === "partner" && dir.clients.some((c) => c.client_partner_id === p.id));
  const exportHref = "/clients/export" + (Object.keys(q).length ? "?" + new URLSearchParams(q as Record<string, string>) : "");

  return (
    <>
      <CEHeader role={person.firm_role} actions={<>
        <a className="btn btn-secondary" href={exportHref}><Icon name="download" size={16} />Export</a>
        {canAdd && <Link className="btn btn-primary" href="/clients/new"><Icon name="plus" size={16} />Add client</Link>}
      </>} />

      <section className="card flush">
        <div className="card-h">
          <h2>{rows.length} {rows.length === 1 ? "client" : "clients"}{rows.length !== dir.clients.length && ` of ${dir.clients.length}`}</h2>
          <span className="small muted">{nClients} clients{nProspects > 0 && ` · ${nProspects} prospect${nProspects === 1 ? "" : "s"}`}</span>
        </div>
        <AutoFilter>
          <div className="field" style={{ minWidth: 240 }}>
            <label htmlFor="cs">Search</label>
            <div style={{ position: "relative" }}>
              <span style={{ position: "absolute", left: 10, top: 9, color: "#5B6B7F" }}><Icon name="search" size={16} /></span>
              <input id="cs" name="q" className="input" type="search" placeholder="Client name, CIN or PAN" defaultValue={q.q} style={{ paddingLeft: 32 }} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="fs">Status</label>
            <select id="fs" name="status" className="select" defaultValue={q.status ?? "all"}>
              <option value="all">All statuses</option><option value="active">Active</option>
              {nProspects > 0 && <option value="prospect">Prospect</option>}<option value="inactive">Inactive</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="fl">Listed</label>
            <select id="fl" name="listed" className="select" defaultValue={q.listed ?? "all"}>
              <option value="all">Any</option><option value="y">Listed</option><option value="n">Unlisted</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="fp">PIE</label>
            <select id="fp" name="pie" className="select" defaultValue={q.pie ?? "all"}>
              <option value="all">Any</option><option value="y">PIE</option><option value="n">Not PIE</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="fpa">Partner</label>
            <select id="fpa" name="partner" className="select" defaultValue={q.partner ?? "all"}>
              <option value="all">All partners</option>
              {partners.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="fg">Group</label>
            <select id="fg" name="group" className="select" defaultValue={q.group ?? "all"}>
              <option value="all">All groups</option>
              {dir.groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
            </select>
          </div>
          <button type="submit" className="sr-only">Apply filters</button>
        </AutoFilter>
        <div className="t-scroll" role="region" aria-label="Clients" tabIndex={0}>
        <table className="t t-fit">
          <thead>
            <tr>
              <th scope="col" style={{ width: "20%" }}>Name</th>
              <th scope="col" style={{ width: "17%" }}>CIN / LLPIN</th>
              <th scope="col" style={{ width: "7%" }}>Listed</th>
              <th scope="col" style={{ width: "7%" }}>PIE</th>
              <th scope="col" style={{ width: "15%" }}>Group</th>
              <th scope="col" style={{ width: "9%" }}><span style={{ display: "block", textAlign: "right" }}>Engagements</span></th>
              <th scope="col" style={{ width: "15%" }}>Partner</th>
              <th scope="col" style={{ width: "10%" }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => {
              const st = STATUS_STYLE[c.status];
              return (
                <tr key={c.id}>
                  <td><Link href={c.status === "prospect" ? `/prospects/${c.id}` : `/clients/${c.id}`} style={{ fontWeight: 600 }}>{c.name}</Link></td>
                  <td><span className="mono" style={{ fontSize: 12 }}>{c.cin ?? "—"}</span></td>
                  <td><YesNo value={c.is_listed} /></td>
                  <td><YesNo value={c.is_pie} /></td>
                  <td><span className="small">{groupLabel(c, dir.clients)}</span></td>
                  <td><span style={{ display: "block", textAlign: "right" }}>{engCount.get(c.id) ?? 0}</span></td>
                  <td>{c.client_partner_id ? dir.personName.get(c.client_partner_id) : "—"}</td>
                  <td><span className={st.cls} style={st.style}>{c.status === "prospect" && <Icon name="prospects" size={14} />}{st.label}</span></td>
                </tr>
              );
            })}
            {rows.length === 0 && <tr><td colSpan={8} className="empty">No clients match these filters.</td></tr>}
          </tbody>
        </table>
        </div>
        <div className="card-f"><span>CIN, PAN, ISIN and certificate values on this screen are illustrative.</span>
          {person.firm_role === "manager" && <span>Managers can view clients; the Admin and partners add them.</span>}</div>
      </section>
    </>
  );
}
