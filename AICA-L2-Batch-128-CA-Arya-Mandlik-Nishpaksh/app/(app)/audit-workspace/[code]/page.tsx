import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Icon } from "@/components/icons";
import { Crumbs } from "@/components/ui/Chip";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { fmtDate } from "@/lib/data/directory";
import { explain, type Clearance } from "@/lib/rules/workspace";

export const metadata: Metadata = { title: "Audit Workspace" };
export const dynamic = "force-dynamic";

interface Access {
  engagement: { id: string; code: string; title: string; period: string; status: string; type: string; client: string; ep_name: string; ep_email: string | null };
  clearance: Clearance;
  admin_email: string | null;
  can_see_engagement: boolean;
}

const AREAS = [
  { title: "Planning", text: "Engagement letter, materiality, audit plan" },
  { title: "Risk assessment", text: "Understanding the entity, risks of material misstatement" },
  { title: "Fieldwork", text: "Tests of controls and substantive procedures" },
  { title: "Completion", text: "Review notes, representations, reporting" },
];

/**
 * The mock Audit Workspace (S20). The entry check (R1–R4) runs in the database every time
 * the page is opened, so access follows the person's clearance at that moment.
 */
export default async function WorkspacePage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const me = await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("workspace_access", { p_code: code });
  if (error || !data) notFound();
  const a = data as Access;
  const g = a.engagement;
  const c = a.clearance;
  const label = `${g.code} ${g.client} – ${g.title}`;
  const crumbs = me.firm_role === "staff"
    ? [{ label: "Home", href: "/home" }, { label: "Audit Workspace", href: "/audit-workspace" }, { label: g.code }]
    : [{ label: "Engagements", href: "/engagements" }, { label: g.code, href: `/engagements/${g.code}` }, { label: "Audit Workspace" }];

  if (c.status === "granted" || c.status === "override") {
    return (
      <>
        <div className="phead">
          <div>
            <Crumbs items={crumbs} />
            <h1>{label}</h1>
            <p className="pdesc">Audit workspace (mock). Working papers are out of scope for this prototype.</p>
          </div>
          <div className="actions">
            {c.status === "granted"
              ? <span className="chip s-cleared"><Icon name="check-circle" size={14} />Access granted</span>
              : <span className="chip s-safeguards"><Icon name="key" size={14} />Access granted by override</span>}
          </div>
        </div>
        {c.status === "granted" ? (
          <div className="banner green" role="status" style={{ padding: "12px 16px", alignItems: "center" }}>
            <span className="bi" style={{ width: 28, height: 28 }}><Icon name="unlock" size={16} /></span>
            <span>You are cleared for this engagement. Access is checked again each time someone opens the workspace.</span>
          </div>
        ) : (
          <div className="banner info" role="status" style={{ padding: "12px 16px", alignItems: "center" }}>
            <span className="bi" style={{ width: 28, height: 28 }}><Icon name="key" size={16} /></span>
            <span>{c.override_by} lifted your access block on {fmtDate(c.override_at)}: “{c.override_reason}”. The independence issue itself is still open.</span>
          </div>
        )}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 16 }}>
          {AREAS.map((x) => (
            <div key={x.title} className="card" style={{ color: "#0F1B2D", display: "flex", flexDirection: "column", gap: 10 }}>
              <span style={{ width: 40, height: 40, borderRadius: 8, background: "#EAF0F7", color: "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Icon name="workspace" size={20} />
              </span>
              <h3>{x.title}</h3>
              <p className="small muted">{x.text}</p>
              <span className="small muted">No working papers yet</span>
            </div>
          ))}
        </div>
      </>
    );
  }

  if (c.status === "not_member") {
    return (
      <>
        <Crumbs items={crumbs} />
        <section className="card" style={{ padding: 48, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 18, maxWidth: 760, margin: "0 auto", width: "100%" }}>
          <span style={{ width: 88, height: 88, borderRadius: "50%", background: "#2F3B4C", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center" }}><Icon name="lock" size={36} /></span>
          <span className="chip s-blocked"><Icon name="lock" size={14} />Not on the team</span>
          <h1>You are not on the {g.code} team</h1>
          <p className="muted" style={{ maxWidth: 520 }}>{label}. Only team members who are cleared can open its audit workspace.</p>
          {a.can_see_engagement && <Link className="btn btn-secondary" href={`/engagements/${g.code}`}><Icon name="arrow-left" size={16} />Back to {g.code}</Link>}
        </section>
      </>
    );
  }

  const ex = explain(c, g.ep_name);
  const holding = c.reasons.some((r) => r.source === "holding");
  return (
    <>
      <Crumbs items={crumbs} />
      <section className="card" style={{ padding: 48, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 18, maxWidth: 760, margin: "0 auto", width: "100%" }}>
        <span style={{ width: 88, height: 88, borderRadius: "50%", background: "#2F3B4C", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center" }}><Icon name="lock" size={36} /></span>
        <span className="chip s-blocked"><Icon name="lock" size={14} />Blocked</span>
        <h1>{ex.annual ? "You are blocked from all engagements" : `You can't open ${g.code} yet`}</h1>
        <p className="muted" style={{ maxWidth: 520 }}>{ex.annual ? `${ex.why[0]} You are blocked from all engagements.` : label}</p>
        <div style={{ width: "100%", textAlign: "left", display: "flex", flexDirection: "column", gap: 16, marginTop: 8 }}>
          <div style={{ padding: 16, borderRadius: 8, background: "#FDECEA", border: "1px solid #F5C2BC" }}>
            <h3 style={{ marginBottom: 8 }}>Why</h3>
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 6 }}>
              {ex.why.map((w) => <li key={w} style={{ display: "flex", gap: 10 }}><span style={{ color: "#B42318", display: "inline-flex" }}><Icon name="alert" size={18} /></span><span>{w}</span></li>)}
            </ul>
          </div>
          <div style={{ padding: 16, borderRadius: 8, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <h3 style={{ marginBottom: 8 }}>What to do next</h3>
            <ol style={{ margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 6 }}>
              {ex.next.map((n) => <li key={n}>{n}</li>)}
            </ol>
          </div>
        </div>
        <div className="actions" style={{ justifyContent: "center", marginTop: 4 }}>
          {ex.action && <Link className="btn btn-primary" href={ex.action.href}><Icon name="arrow-right" size={16} />{ex.action.label}</Link>}
          {ex.annual
            ? a.admin_email && <a className="btn btn-secondary" href={`mailto:${a.admin_email}?subject=${encodeURIComponent("Annual declaration")}`}><Icon name="email" size={16} />Contact HR</a>
            : g.ep_email && <a className={ex.action ? "btn btn-secondary" : "btn btn-primary"} href={`mailto:${g.ep_email}?subject=${encodeURIComponent(`${g.code} access`)}`}><Icon name="email" size={16} />Contact Engagement Partner</a>}
          {holding && <Link className="btn btn-secondary" href="/my/holdings"><Icon name="holdings" size={16} />Go to My holdings</Link>}
        </div>
      </section>
    </>
  );
}
