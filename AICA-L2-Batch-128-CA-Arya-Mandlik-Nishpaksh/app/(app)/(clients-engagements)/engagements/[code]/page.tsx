import type { Metadata } from "next";
import Link from "next/link";
import { RowLink } from "@/components/ui/RowLink";
import { notFound } from "next/navigation";
import { EngagementStatus } from "@/components/clients/EngagementStatus";
import { EqcrButton, HeaderActions, MemberActions, PartnerResponse, TeamButtons, ViewDeclaration, type EngRef } from "@/components/clients/EngagementActions";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { fmtDate } from "@/lib/data/directory";
import type { TeamMember } from "@/lib/data/engagements";
import { blockedText, nextFy, partnerTenure, periodDates, readiness, ROLE_LABEL, STATUS_CHIP, type AnnualStatus } from "@/lib/rules/engagements";
import { initials } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Engagement" };

const ANNUAL: Record<AnnualStatus, keyof typeof STATUS_CHIP> = { cleared: "cleared", pending: "pending", overdue: "overdue", not_requested: "not_requested" };

export default async function EngagementPage({ params }: { params: Promise<{ code: string }> }) {
  const { person } = await guardPage("/engagements");
  const { code } = await params;
  const supabase = await createClient();
  const { data: e } = await supabase.from("engagements")
    .select("id, code, client_id, type_id, period, title, engagement_partner_id, partner_start_year, status, created_by, rolled_forward_from, ep_status, ep_rejection_reason, created_at")
    // Emails link by engagement id; the app links by code (ENG-0142).
    .eq(/^[0-9a-f-]{36}$/i.test(code) ? "id" : "code", decodeURIComponent(code)).maybeSingle();
  if (!e) notFound();

  const [{ data: client }, { data: type }, { data: teamRows }, { data: names }, { data: prev }, { data: next }, { data: linkRows }, { data: reqRows }] = await Promise.all([
    supabase.from("clients").select("id, name, is_listed, is_pie").eq("id", e.client_id).single(),
    supabase.from("engagement_types").select("name").eq("id", e.type_id).single(),
    supabase.rpc("engagement_team", { p_engagement: e.id }),
    supabase.from("profiles").select("id, full_name").in("id", [e.engagement_partner_id, e.created_by].filter(Boolean)),
    e.rolled_forward_from ? supabase.from("engagements").select("code, period").eq("id", e.rolled_forward_from).maybeSingle() : Promise.resolve({ data: null }),
    supabase.from("engagements").select("code, period").eq("rolled_forward_from", e.id).neq("status", "rejected").maybeSingle(),
    supabase.rpc("engagement_team_links", { p_engagement: e.id }),
    // Why a member is "Re-check required" (R8): their holdings or annual answers changed after they declared.
    supabase.from("declaration_requests").select("user_id, recheck_since, recheck_reason, created_at")
      .eq("engagement_id", e.id).eq("kind", "engagement").neq("status", "cancelled").order("created_at", { ascending: false }),
  ]);
  // Each member's latest engagement declaration and the conflict that blocks them (Phase 3).
  const links = new Map(((linkRows ?? []) as { user_id: string; declaration_id: string | null; conflict_id: string | null }[]).map((l) => [l.user_id, l]));
  const recheckOf = new Map<string, { since: string; reason: string | null }>();
  for (const r of (reqRows ?? []) as { user_id: string; recheck_since: string | null; recheck_reason: string | null }[]) {
    // Rows are newest first: only a member's latest request counts.
    if (recheckOf.has(r.user_id)) continue;
    recheckOf.set(r.user_id, r.recheck_since ? { since: r.recheck_since, reason: r.recheck_reason } : { since: "", reason: null });
  }
  const recheckNote = (userId: string) => {
    const r = recheckOf.get(userId);
    return r?.since ? `${r.reason ?? "Declaration changed"} on ${fmtDate(r.since.slice(0, 10))}` : null;
  };
  const { fyStartMonth } = await getSettings();
  const all = (teamRows ?? []) as TeamMember[];
  const team = all.filter((m) => m.engagement_role !== "eqcr");
  const eqcr = all.find((m) => m.engagement_role === "eqcr");
  const nameOf = new Map((names ?? []).map((p) => [p.id, p.full_name]));
  const epName = nameOf.get(e.engagement_partner_id) ?? "—";

  const isAdminOrRp = person.firm_role === "admin" || person.is_risk_partner;
  const canManage = isAdminOrRp || e.engagement_partner_id === person.id || e.created_by === person.id
    || team.some((m) => m.user_id === person.id && m.engagement_role === "manager");
  const isDraft = e.status === "draft";
  const rejected = e.status === "rejected";
  const ready = readiness({ status: e.status, team: all.map((m) => m.engagement_status) });
  // An open conflict on this client or its group blocks the member; so does a re-check (R8), which is
  // not a conflict here: the person changed their holdings or annual answers and must re-confirm.
  const conflicted = all.filter((m) => m.engagement_status === "conflict" || m.engagement_status === "disqualified");
  const rechecking = all.filter((m) => m.engagement_status === "recheck");
  const blockers = [...conflicted, ...rechecking];
  const nameList = (ms: TeamMember[]) => ms.map((b) => b.full_name).join(", ");
  const reviewConflictId = conflicted.map((m) => links.get(m.user_id)?.conflict_id).find(Boolean);
  const due = all.map((m) => m.due_on).filter(Boolean).sort().at(-1);
  const pd = periodDates(e.period, fyStartMonth);
  const eng: EngRef = { id: e.id, code: e.code, clientId: e.client_id, clientName: client!.name, label: e.title, nextPeriod: nextFy(e.period) };
  const ringColor = ready.tone === "red" ? "#B42318" : ready.tone === "green" ? "#1E7B4A" : "#1F3A5F";
  const frac = ready.total ? ready.cleared / ready.total : 0;
  const pendingCount = all.filter((m) => m.engagement_status === "pending" || m.engagement_status === "overdue").length;
  const unrequested = all.filter((m) => m.engagement_status === "not_requested").length;
  const memberIds = all.map((m) => m.user_id);
  const eqcrCleared = eqcr && (eqcr.engagement_status === "cleared" || eqcr.engagement_status === "safeguards");

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Engagements", href: "/engagements" }, { label: e.code }]} />
          <h1>{e.code} {client!.name} – {e.title} {e.period}</h1>
          <p className="pdesc">Independence readiness for the engagement team. The audit workspace opens when everyone is cleared.</p>
        </div>
        <div className="actions">
          <HeaderActions eng={eng} canManage={canManage && !next} isDraft={isDraft} canActivate={e.ep_status === "accepted"} rejected={rejected}
            canDelete={person.firm_role === "admin"} />
        </div>
      </div>

      {e.ep_status === "awaiting" && e.engagement_partner_id === person.id && <PartnerResponse eng={eng} createdBy={nameOf.get(e.created_by) ?? "A manager"} />}
      {e.ep_status === "awaiting" && e.engagement_partner_id !== person.id && (
        <div className="banner purple" role="status"><span className="bi"><Icon name="clock" size={20} /></span>
          <div><div className="bt">Waiting for {epName} to accept</div><p style={{ marginTop: 4 }}>{epName} was emailed when the engagement was created and can accept or reject it here.</p></div></div>
      )}
      {rejected && (
        <div className="banner slate" role="status"><span className="bi"><Icon name="x-circle" size={20} /></span>
          <div><div className="bt">Rejected by {epName}</div><p style={{ marginTop: 4 }}>{e.ep_rejection_reason ?? "No reason recorded."} All pending declaration requests on it were cancelled.</p></div></div>
      )}

      {!rejected && blockers.length > 0 && (
        <div className="banner red" role="alert">
          <span className="bi"><Icon name="lock" size={20} /></span>
          <div className="grow">
            <div className="bt">Blocked — {blockedText(conflicted.length, rechecking.length)}</div>
            {conflicted.length > 0 && (
              <p style={{ marginTop: 4 }}>{nameList(conflicted)} {conflicted.length === 1 ? "has" : "have"} an open conflict on {client!.name} or its group, and cannot open the audit workspace until it is decided.</p>
            )}
            {rechecking.length > 0 && (
              <p style={{ marginTop: 4 }}>
                {nameList(rechecking)} changed their declaration after clearing this engagement
                ({rechecking.map((m) => recheckNote(m.user_id)).filter(Boolean).join("; ") || "declaration changed"}).
                {" "}This is not a conflict on {client!.name}; {rechecking.length === 1 ? "they need" : "each needs"} to re-confirm the engagement declaration from My declarations before the audit workspace opens.
              </p>
            )}
          </div>
          {reviewConflictId && (
            <Link className="btn btn-primary btn-sm" href={`/conflicts/${reviewConflictId}`} target="_blank"><Icon name="arrow-right" size={16} />Review conflict</Link>
          )}
        </div>
      )}
      {!rejected && blockers.length === 0 && ready.tone === "green" && (
        <div className="banner green" role="status">
          <span className="bi"><Icon name="unlock" size={20} /></span>
          <div className="grow"><div className="bt">Cleared — audit workspace open</div><p style={{ marginTop: 4 }}>All {ready.total} people are cleared.</p></div>
        </div>
      )}
      {!rejected && isDraft && e.ep_status === "accepted" && (
        <div className="banner info" role="status">
          <Icon name="info" size={20} />
          <div className="grow small">
            <b>Draft.</b> {client!.is_pie
              ? eqcr ? (eqcrCleared ? "The EQCR is cleared: you can activate the engagement." : `It can be activated once the EQCR (${eqcr.full_name}) has submitted a cleared engagement declaration.`)
                : "This client is a public interest entity: assign an EQCR before the engagement can be activated."
              : "Activate the engagement when you are ready to start."}
          </div>
        </div>
      )}

      <section className="card" aria-label="Engagement summary">
        <div style={{ display: "flex", gap: 32, alignItems: "center", flexWrap: "wrap" }}>
          <div className="grow" style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: "18px 24px" }}>
            <div><div className="small muted">Client</div><div style={{ fontWeight: 600, marginTop: 2 }}><Link href={`/clients/${client!.id}`}>{client!.name}</Link></div></div>
            <div><div className="small muted">Engagement type</div><div style={{ fontWeight: 600, marginTop: 2 }}>{type?.name}</div></div>
            <div><div className="small muted">Period</div><div style={{ fontWeight: 600, marginTop: 2 }}>{pd.from} – {pd.to}</div></div>
            <div><div className="small muted">Client category</div><div style={{ display: "flex", gap: 6, marginTop: 4 }}>
              {client!.is_pie && <span className="tag">PIE</span>}{client!.is_listed && <span className="tag">Listed</span>}
              {!client!.is_pie && !client!.is_listed && <span className="tag" style={{ background: "#F1F5F9", color: "#334155" }}>Unlisted</span>}</div></div>
            <div><div className="small muted">Engagement Partner</div><div style={{ fontWeight: 600, marginTop: 2 }}>{epName}</div></div>
            <div><div className="small muted">Partner start year</div><div style={{ fontWeight: 600, marginTop: 2 }}>{partnerTenure(e.partner_start_year, e.period)}</div></div>
            <div><div className="small muted">Readiness</div><div style={{ marginTop: 4, display: "flex", gap: 6, flexWrap: "wrap" }}><Chip chip={ready} /><EngagementStatus e={e} /></div></div>
            <div><div className="small muted">Declarations due</div><div style={{ fontWeight: 600, marginTop: 2 }}>{due ? fmtDate(due) : "No requests sent"}</div></div>
            {(prev || next) && (
              <div style={{ gridColumn: "span 4" }} className="small muted">
                {prev && <>Rolled forward from <Link href={`/engagements/${prev.code}`}>{prev.code}</Link> ({prev.period}). </>}
                {next && <>Rolled forward to <Link href={`/engagements/${next.code}`}>{next.code}</Link> ({next.period}).</>}
              </div>
            )}
          </div>
          <div style={{ position: "relative", width: 88, height: 88, flex: "none" }}>
            <svg width="88" height="88" viewBox="0 0 88 88" aria-hidden="true">
              <circle cx="44" cy="44" r="34" fill="none" stroke="#E2E8F0" strokeWidth="8" />
              <circle cx="44" cy="44" r="34" fill="none" stroke={ringColor} strokeWidth="8" strokeLinecap="round" strokeDasharray="213.6"
                strokeDashoffset={(213.6 * (1 - frac)).toFixed(1)} transform="rotate(-90 44 44)" />
            </svg>
            <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
              <span className="num" style={{ fontSize: 20, lineHeight: "24px", fontWeight: 600, color: "#1F3A5F" }}>{ready.cleared}/{ready.total}</span>
              <span style={{ fontSize: 11, color: "#5B6B7F" }}>cleared</span>
            </div>
          </div>
        </div>
      </section>

      <section className="card flush" aria-labelledby="team-h">
        <div className="card-h">
          <div>
            <h2 id="team-h">Team</h2>
            <p className="small muted" style={{ marginTop: 2 }}>{team.length} member{team.length === 1 ? "" : "s"} · {team.filter((m) => m.engagement_status === "cleared" || m.engagement_status === "safeguards").length} cleared</p>
          </div>
          {!rejected && <TeamButtons eng={eng} canManage={canManage} pendingCount={pendingCount} unrequestedCount={unrequested} isRiskPartner={person.is_risk_partner} memberIds={memberIds} />}
        </div>
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "24%" }}>Name</th><th scope="col" style={{ width: "15%" }}>Engagement role</th>
              <th scope="col" style={{ width: "15%" }}>Annual status</th><th scope="col" style={{ width: "20%" }}>Engagement declaration</th>
              <th scope="col" style={{ width: "11%" }}>Due date</th><th scope="col" style={{ width: "15%" }}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {team.map((m) => {
              const link = links.get(m.user_id);
              const showConflict = !!link?.conflict_id && ["conflict", "clarification", "disqualified", "safeguards", "recheck"].includes(m.engagement_status);
              const href = showConflict ? `/conflicts/${link!.conflict_id}` : link?.declaration_id ? `/declarations/${link.declaration_id}` : null;
              const cells = (<>
                <td><div className="cell"><span className="avatar soft">{initials(m.full_name)}</span><div className="cell-col"><span style={{ fontWeight: 500 }}>{m.full_name}</span></div></div></td>
                <td>{ROLE_LABEL[m.engagement_role] ?? m.engagement_role}</td>
                <td><Chip chip={STATUS_CHIP[ANNUAL[m.annual_status]]} /></td>
                <td><Chip chip={STATUS_CHIP[m.engagement_status]} />
                  {m.engagement_status === "recheck" && recheckNote(m.user_id) && <div className="small muted" style={{ marginTop: 2 }}>{recheckNote(m.user_id)}</div>}</td>
                <td>{fmtDate(m.due_on)}</td>
                <td><MemberActions eng={eng} member={m} canManage={canManage && !rejected} isEp={m.engagement_role === "engagement_partner"}
                  isPending={m.engagement_status === "pending" || m.engagement_status === "overdue"} declarationId={links.get(m.user_id)?.declaration_id} /></td>
              </>);
              return href
                ? <RowLink key={m.user_id} href={href} newTab label={showConflict ? `Open ${m.full_name}'s conflict` : `Open ${m.full_name}'s declaration`}>{cells}</RowLink>
                : <tr key={m.user_id}>{cells}</tr>;
            })}
          </tbody>
        </table>
      </section>

      <section className="card" aria-labelledby="eqcr-h">
        <div className="card-h">
          <div>
            <h2 id="eqcr-h">Engagement Quality Control Reviewer (EQCR)</h2>
            <p className="small muted" style={{ marginTop: 2, display: "flex", gap: 6, alignItems: "center" }}>
              <Icon name="info" size={14} />{client!.is_pie ? "EQCR is mandatory for PIE clients." : "Optional for this client; required for PIE clients."}
            </p>
          </div>
          {canManage && !rejected && <EqcrButton eng={eng} hasEqcr={Boolean(eqcr)} epId={e.engagement_partner_id} memberIds={team.map((m) => m.user_id)} isRiskPartner={person.is_risk_partner} />}
        </div>
        {eqcr ? (
          <div className="list-row" style={{ padding: "16px 0 0", borderTop: 0 }}>
            <div className="cell"><span className="avatar soft">{initials(eqcr.full_name)}</span>
              <div className="cell-col"><span style={{ fontWeight: 500 }}>{eqcr.full_name}</span><span className="small muted">Partner · EQCR-eligible</span></div></div>
            <div className="grow" />
            <div style={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-end" }}><span className="small muted">Annual</span><Chip chip={STATUS_CHIP[ANNUAL[eqcr.annual_status]]} /></div>
            <div style={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-end" }}><span className="small muted">Engagement declaration</span><Chip chip={STATUS_CHIP[eqcr.engagement_status]} />
              {eqcr.engagement_status === "recheck" && recheckNote(eqcr.user_id) && <span className="small muted">{recheckNote(eqcr.user_id)}</span>}</div>
            <ViewDeclaration id={links.get(eqcr.user_id)?.declaration_id} name={eqcr.full_name} />
          </div>
        ) : (
          <div className={client!.is_pie ? "err" : "banner info"} style={{ marginTop: 16, padding: "12px 14px" }} role={client!.is_pie ? "alert" : undefined}>
            <Icon name={client!.is_pie ? "alert" : "info"} size={18} />
            <span>{client!.is_pie ? <><b>No EQCR assigned.</b> This engagement cannot be activated until an EQCR is assigned and cleared.</> : "No EQCR assigned."}</span>
          </div>
        )}
      </section>
    </>
  );
}
