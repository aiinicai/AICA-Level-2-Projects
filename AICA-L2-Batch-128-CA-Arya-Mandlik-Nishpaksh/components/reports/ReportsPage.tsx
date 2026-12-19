import "server-only";
import { Icon } from "@/components/icons";
import { GenerateButton } from "@/components/reports/GenerateButton";
import { createClient } from "@/lib/supabase/server";
import { fmtDateTime } from "@/lib/rules/certificates";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { REPORTS, fyOptions, type ReportKey } from "@/lib/rules/reports";
import type { Person } from "@/lib/rules/roles";

type Opt = { id: string; name: string };

/** Where "download again" rebuilds an export with the filters it was made with. */
function againHref(report: ReportKey, filters: Record<string, string>): string {
  const qs = new URLSearchParams(filters).toString();
  if (report === "audit_log") return `/settings/audit-log/export?${qs}`;
  if (report === "email_log") return `/settings/email-log/export?${qs}`;
  return `/reports/export/${report}?${qs}`;
}

/**
 * S25 Reports & exports, shared by the Admin (/compliance/reports) and partners (/reports).
 * A partner who is not the Risk Partner reports only on engagements they lead or review as EQCR;
 * the database applies the same limit whatever the form sends.
 */
export async function ReportsPage({ person, firmWide }: { person: Person; firmWide: boolean }) {
  const supabase = await createClient();
  const [{ data: engs }, { data: partners }, { data: recent }] = await Promise.all([
    supabase.from("engagements").select("id, code, period, status, engagement_partner_id, client_id, clients(name), engagement_members(user_id, engagement_role, removed_on)")
      .in("status", ["draft", "active", "completed"]).order("code"),
    supabase.from("profiles").select("id, full_name").eq("firm_role", "partner").order("full_name"),
    supabase.from("report_exports").select("id, report, filters, summary, at, by:profiles!report_exports_by_user_fkey(full_name)").order("at", { ascending: false }).limit(15),
  ]);
  type Eng = { id: string; code: string; period: string; status: string; engagement_partner_id: string; client_id: string;
    clients: { name: string } | null; engagement_members: { user_id: string; engagement_role: string; removed_on: string | null }[] };
  const mine = ((engs ?? []) as unknown as Eng[]).filter((g) => firmWide || g.engagement_partner_id === person.id
    || g.engagement_members.some((m) => m.user_id === person.id && m.engagement_role === "eqcr" && !m.removed_on));
  const fys = fyOptions(financialYearLabel(new Date()), mine.map((g) => g.period));
  const partnerOpts: Opt[] = firmWide
    ? (partners ?? []).map((p) => ({ id: p.id as string, name: p.full_name as string }))
    : [{ id: person.id, name: `${person.full_name} (engagements I lead)` }];
  const clientOpts: Opt[] = [...new Map(mine.map((g) => [g.client_id, { id: g.client_id, name: g.clients?.name ?? "Client" }])).values()]
    .sort((a, b) => a.name.localeCompare(b.name));
  type Rec = { id: string; report: ReportKey; filters: Record<string, string>; summary: string | null; at: string; by: { full_name: string } | null };
  const rows = (recent ?? []) as unknown as Rec[];

  const select = (id: string, name: string, label: string, all: string | null, opts: Opt[], required = false) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} name={name} className="select" defaultValue={all ? "" : opts[0]?.id} required={required}>
        {all && <option value="">{all}</option>}
        {opts.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
      </select>
    </div>
  );
  const fySelect = (id: string) => select(id, "fy", "FY", null, fys.map((f) => ({ id: f, name: f })));
  const card = (key: ReportKey, i: number, fields: React.ReactNode, slow = false) => {
    const r = REPORTS[key];
    return (
      <section className="card" aria-labelledby={`rp${i}`} key={key}>
        <form method="get" action={`/reports/export/${key}`} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
            <span style={{ width: 40, height: 40, borderRadius: 8, background: "#EAF0F7", color: "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
              <Icon name={r.icon} size={20} />
            </span>
            <div className="grow"><h2 id={`rp${i}`} style={{ fontSize: 16 }}>{r.title}</h2><p className="small muted">{r.description}</p></div>
            <span className="tag">{r.format}</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>{fields}</div>
          <div><GenerateButton slow={slow} /></div>
        </form>
      </section>
    );
  };
  const partnerAll = firmWide ? "All partners" : null;
  return (
    <>
      <div className="phead">
        <div>
          <h1>Reports &amp; exports</h1>
          <p className="pdesc">Registers and evidence packs for partners, peer reviewers and regulators. Every export is logged.{firmWide ? "" : " You can report on the engagements you lead or review as EQCR."}</p>
        </div>
      </div>
      <div className="grid2">
        {card("compliance_register", 0, <>{fySelect("rf0")}{select("rpp0", "partner", "Partner", partnerAll, partnerOpts)}{select("rc0", "client", "Client", "All clients", clientOpts)}</>)}
        {card("conflict_register", 1, <>{fySelect("rf1")}{select("rpp1", "partner", "Partner", partnerAll, partnerOpts)}{select("rc1", "client", "Client", "All clients", clientOpts)}</>)}
        {card("engagement_pack", 2, <>
          {fySelect("rf2")}
          {select("rpp2", "partner", "Partner", partnerAll, partnerOpts)}
          {mine.length
            ? select("rc2", "engagement", "Engagement", null, mine.map((g) => ({ id: g.id, name: `${g.code} ${g.clients?.name ?? ""}` })), true)
            : <div className="field"><label>Engagement</label><span className="small muted">No engagements to report on yet.</span></div>}
        </>)}
        {card("peer_review", 3, <>{fySelect("rf3")}{select("rpp3", "partner", "Partner", partnerAll, partnerOpts)}{select("rc3", "client", "Client", "All clients", clientOpts)}</>, true)}
      </div>
      <section className="card flush" aria-labelledby="re-h" style={{ marginTop: 16 }}>
        <div className="card-h"><h2 id="re-h">Recent exports</h2></div>
        <table className="t t-rec">
          <thead><tr>
            <th scope="col" style={{ width: "28%" }}>Export</th><th scope="col" style={{ width: "34%" }}>Filters</th>
            <th scope="col" style={{ width: "16%" }}>Generated</th><th scope="col" style={{ width: "14%" }}>By</th><th scope="col" style={{ width: "8%" }}></th>
          </tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={5}><span className="muted">Nothing exported yet.</span></td></tr>}
            {rows.map((x) => {
              const r = REPORTS[x.report];
              return (
                <tr key={x.id}>
                  <td><span style={{ fontWeight: 500 }}>{r?.title ?? x.report}</span> <span className="tag">{r?.format}</span></td>
                  <td className="small">{x.summary ?? "—"}</td>
                  <td className="small">{fmtDateTime(x.at)}</td>
                  <td>{x.by?.full_name ?? "—"}</td>
                  <td>
                    <div className="row-actions">
                      <a className="ib" href={againHref(x.report, x.filters ?? {})} aria-label={`Download ${r?.title ?? "export"} again`} title="Download again (built afresh with the same filters)">
                        <Icon name="download" size={16} />
                      </a>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="card-f"><span>Downloading again builds the file afresh with the same filters, so it shows today&apos;s data.</span></div>
      </section>
    </>
  );
}
