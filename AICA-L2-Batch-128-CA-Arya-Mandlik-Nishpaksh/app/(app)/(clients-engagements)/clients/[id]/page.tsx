import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { DeleteClientButton } from "@/components/clients/DeleteClientButton";
import { guardPage } from "@/lib/guard";
import { loadDirectory, type ClientRow } from "@/lib/data/directory";
import { engagementOverview, section144For } from "@/lib/data/engagements";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { initials } from "@/lib/rules/roles";
import { readinessFromCounts, SECTION_144_SERVICES, STATUS_CHIP } from "@/lib/rules/engagements";
import { getSettings } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Client" };

const CONFLICT_CHIP: Record<string, keyof typeof STATUS_CHIP> = {
  pending_review: "conflict", clarification_requested: "clarification", disqualified: "disqualified", recheck_required: "recheck",
};

export default async function ClientDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { person } = await guardPage("/clients");
  const { id } = await params;
  const dir = await loadDirectory();
  const c = dir.clients.find((x) => x.id === id);
  if (!c) notFound();
  if (c.status === "prospect") redirect(`/prospects/${id}`);

  const { fyStartMonth } = await getSettings();
  const fy = financialYearLabel(new Date(), fyStartMonth);
  const group = c.group_id ? dir.clients.filter((x) => x.group_id === c.group_id && x.status !== "prospect") : [c];
  const groupIds = new Set(group.map((x) => x.id));
  const parent = group.find((x) => x.group_relation === "parent");
  const others = group.filter((x) => x.id !== (parent ?? c).id);

  const supabase = await createClient();
  const [overview, s144, { data: conflicts }] = await Promise.all([
    engagementOverview(), section144For(c.id, fy),
    supabase.from("conflicts").select("id, user_id, client_id, source, status, opened_on")
      .in("client_id", [...groupIds]).in("status", ["pending_review", "clarification_requested", "disqualified", "recheck_required"])
      .order("opened_on"),
  ]);
  const engs = overview.filter((e) => groupIds.has(e.client_id) && e.status !== "rejected");
  const engCount = (cid: string) => engs.filter((e) => e.client_id === cid).length;
  const clientName = new Map(dir.clients.map((x) => [x.id, x.name]));
  const days = (d: string) => Math.max(0, Math.floor((Date.now() - new Date(d).getTime()) / 86_400_000));

  const canEdit = person.firm_role === "admin" || person.firm_role === "partner";
  const isins = dir.isinsOf.get(c.id) ?? [];
  const desc = [c.is_listed ? "Listed" : "Unlisted", c.is_pie ? "public interest entity" : null,
    c.group_relation ? `${c.group_relation} in the ${dir.groupName.get(c.group_id!)}` : null].filter(Boolean).join(" ");

  const entity = (x: ClientRow, isThis: boolean, top: boolean) => {
    const inner = (
      <>
        <Icon name={top ? "clients" : "branch"} size={20} />
        <div className="grow">
          <div style={{ fontWeight: 600 }}>{x.name}</div>
          <div className="small muted">
            {[x.group_relation ? x.group_relation[0].toUpperCase() + x.group_relation.slice(1) : "Single entity",
              isThis ? "this client" : `${x.is_listed ? "listed" : "unlisted"} · ${engCount(x.id)} engagement${engCount(x.id) === 1 ? "" : "s"}`].join(" · ")}
          </div>
        </div>
        {x.is_listed && <span className="tag">Listed</span>}
        {x.is_pie && <span className="tag">PIE</span>}
        {!isThis && <Icon name="chevron-right" size={16} />}
      </>
    );
    const style: React.CSSProperties = { padding: "12px 16px", border: isThis ? "2px solid #1F3A5F" : "1px solid #E2E8F0", borderRadius: 8 };
    return isThis ? <div className="cell" style={style}>{inner}</div>
      : <Link href={`/clients/${x.id}`} className="cell" style={{ ...style, textDecoration: "none", color: "#0F1B2D", flex: 1 }}>{inner}</Link>;
  };

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Clients & Engagements", href: "/clients" }, { label: c.name }]} />
          <h1>{c.name}</h1>
          <p className="pdesc">{desc[0].toUpperCase() + desc.slice(1)}.</p>
        </div>
        <div className="actions">
          {person.firm_role === "admin" && <DeleteClientButton id={c.id} name={c.name} />}
          {canEdit && <Link className="btn btn-secondary" href={`/clients/${c.id}/edit`}><Icon name="edit" size={16} />Edit client</Link>}
          {c.status === "active" && <Link className="btn btn-primary" href={`/engagements/new?client=${c.id}`}><Icon name="plus" size={16} />New engagement</Link>}
        </div>
      </div>

      <div className="split-1-1">
        <section className="card" aria-labelledby="pf-h">
          <div className="card-h" style={{ marginBottom: 16 }}>
            <h2 id="pf-h">Profile</h2>
            <div style={{ display: "flex", gap: 6 }}>
              {c.is_listed && <span className="tag">Listed</span>}
              {c.is_pie && <span className="tag">PIE</span>}
              {c.status === "active"
                ? <span className="chip s-neutral" style={{ background: "#E6F4EC", color: "#116A3A", borderColor: "#BFE3CD" }}>Active</span>
                : <span className="chip s-neutral">Inactive</span>}
            </div>
          </div>
          <div className="dl">
            <div><div className="k">CIN</div><div className="v mono">{c.cin ?? "—"}</div></div>
            <div><div className="k">PAN</div><div className="v mono">{c.pan ?? "—"}</div></div>
            <div><div className="k">ISIN (equity)</div><div className="v mono">{isins.length ? isins.join(", ") : "—"}</div></div>
            <div><div className="k">Client partner</div><div className="v">{c.client_partner_id ? dir.personName.get(c.client_partner_id) : "—"}</div></div>
            <div><div className="k">Listed</div><div className="v">{c.is_listed ? "Yes · NSE" : "No"}</div></div>
            <div><div className="k">Public interest entity</div><div className="v">{c.is_pie ? "Yes · EQCR mandatory" : "No"}</div></div>
          </div>
          <p className="small muted" style={{ marginTop: 16 }}>CIN, PAN, ISIN and certificate values on this screen are illustrative.</p>
        </section>

        <section className="card" aria-labelledby="gt-h">
          <div className="card-h" style={{ marginBottom: 16 }}>
            <h2 id="gt-h">Group</h2>
            <span className="small muted">{c.group_id ? "Checks apply to every entity" : "Not part of a group"}</span>
          </div>
          {entity(parent ?? c, (parent ?? c).id === c.id, true)}
          {others.map((x) => (
            <div key={x.id} style={{ display: "flex", paddingLeft: 24 }}>
              <div style={{ width: 20, borderLeft: "2px solid #CBD5E1", borderBottom: "2px solid #CBD5E1", height: 34, borderBottomLeftRadius: 6, flex: "none" }} />
              <div style={{ marginTop: 12, flex: 1, display: "flex" }}>{entity(x, x.id === c.id, false)}</div>
            </div>
          ))}
          {!c.group_id && <p className="small muted" style={{ marginTop: 12 }}>Add a group on Edit client to link a parent, subsidiaries or associates.</p>}
        </section>
      </div>

      <section className="card flush" aria-labelledby="ce-h">
        <div className="card-h">
          <h2 id="ce-h">{c.group_id ? "Engagements in this group" : "Engagements"}</h2>
          <span className="small muted">{person.firm_role === "admin" || person.is_risk_partner ? "All periods" : "Engagements you work on"}</span>
        </div>
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "13%" }}>Engagement</th><th scope="col" style={{ width: "23%" }}>Entity</th>
              <th scope="col" style={{ width: "16%" }}>Type</th><th scope="col" style={{ width: "10%" }}>Period</th>
              <th scope="col" style={{ width: "16%" }}>Engagement Partner</th><th scope="col" style={{ width: "22%" }}>Readiness</th>
            </tr>
          </thead>
          <tbody>
            {engs.map((e) => (
              <tr key={e.id}>
                <td><Link href={`/engagements/${e.code}`} target="_blank" rel="noopener" style={{ fontWeight: 600 }}>{e.code}</Link>{e.status === "draft" && <span className="tag" style={{ marginLeft: 6 }}>Draft</span>}</td>
                <td>{e.client_name}</td><td>{e.title}</td><td>{e.period}</td><td>{e.engagement_partner}</td>
                <td><Chip chip={readinessFromCounts(e)} /></td>
              </tr>
            ))}
            {engs.length === 0 && <tr><td colSpan={6} className="empty">No engagements yet.</td></tr>}
          </tbody>
        </table>
      </section>

      <div className="split-3-2">
        {s144.auditsBlocking.length > 0 ? (
          <section className="card" aria-labelledby="s144-h" style={{ borderColor: "#F5C2BC" }}>
            <div className="card-h" style={{ marginBottom: 8 }}>
              <h2 id="s144-h">Section 144 — prohibited non-audit services</h2>
              <span className="chip s-blocked"><Icon name="lock" size={14} />Blocked for this group</span>
            </div>
            <p className="muted" style={{ marginBottom: 14 }}>
              The firm is statutory auditor of {s144.auditsBlocking[0].client_name} ({s144.auditsBlocking.map((a) => a.code).join(", ")}, {fy}).
              Under Section 144 of the Companies Act, 2013 these services cannot be provided to the company or its group. New engagements of these types are blocked.
            </p>
            <ServiceList />
          </section>
        ) : (
          <section className="card" aria-labelledby="s144-h">
            <div className="card-h" style={{ marginBottom: 8 }}>
              <h2 id="s144-h">Section 144 — prohibited non-audit services</h2>
              {s144.servicesBlockingAudit.length > 0
                ? <span className="chip s-blocked"><Icon name="lock" size={14} />Audit blocked for {fy}</span>
                : <span className="chip s-neutral">No block for {fy}</span>}
            </div>
            <p className="muted" style={{ marginBottom: 14 }}>
              {s144.servicesBlockingAudit.length > 0
                ? `The firm provides ${s144.servicesBlockingAudit.map((s) => `${s.type_name} (${s.code})`).join(", ")} to this group in ${fy}, so a Statutory Audit or Limited Review cannot be accepted for the same period.`
                : `The firm is not this group's statutory auditor for ${fy}. If it becomes auditor, these services are blocked for the company and its group.`}
            </p>
            <ServiceList />
          </section>
        )}

        <section className="card flush" aria-labelledby="pc-h">
          <div className="card-h"><h2 id="pc-h">People with conflicts</h2><span className="small muted">Client and group</span></div>
          <div style={{ borderTop: "1px solid #E2E8F0" }}>
            {(conflicts ?? []).map((k) => (
              <div key={k.id} className="list-row">
                <div className="cell">
                  <span className="avatar soft">{initials(dir.personName.get(k.user_id) ?? "?")}</span>
                  <div className="cell-col">
                    <span style={{ fontWeight: 500 }}>{dir.personName.get(k.user_id)}</span>
                    <span className="small muted">{clientName.get(k.client_id)} · {k.source === "holding" ? "Holding" : "Answer"} · {days(k.opened_on)} days</span>
                  </div>
                </div>
                <div className="grow" />
                <Chip chip={STATUS_CHIP[CONFLICT_CHIP[k.status]]} />
                <Link className="btn btn-secondary btn-sm" href={`/conflicts/${k.id}`} target="_blank">Open</Link>
              </div>
            ))}
            {(conflicts ?? []).length === 0 && <div className="empty">No open conflicts on this client or its group.</div>}
          </div>
          <div className="card-f"><span>Open a conflict to see its history and decision.</span></div>
        </section>
      </div>
    </>
  );
}

function ServiceList() {
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "10px 20px" }}>
      {SECTION_144_SERVICES.map((s) => (
        <li key={s} style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
          <span style={{ color: "#B42318", marginTop: 1 }}><Icon name="ban" size={16} /></span><span>{s}</span>
        </li>
      ))}
    </ul>
  );
}
