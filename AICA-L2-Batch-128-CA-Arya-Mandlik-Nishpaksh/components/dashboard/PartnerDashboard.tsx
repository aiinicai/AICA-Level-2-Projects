import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip } from "@/components/ui/Chip";
import { RemindButton } from "./RemindControls";
import { requestSub, requestTitle, type OverdueRow, type PendingVersion } from "@/lib/data/dashboard";
import type { EngagementOverview } from "@/lib/data/engagements";
import { CONFLICT_CHIP, ageDays, ageText, isOpen, type ConflictRow } from "@/lib/rules/conflicts";
import { PROSPECT_CHIP, readinessFromCounts, type ProspectState } from "@/lib/rules/engagements";
import { monthLabel, notCleared, todayIst } from "@/lib/rules/dashboard";
import { initials, type Person } from "@/lib/rules/roles";

export interface ProspectCard {
  id: string; name: string; is_listed: boolean | null; is_pie: boolean | null; proposed_services: string[] | null;
  state: string | null; cleared: number | null; pending: number | null; conflicts: number | null; safeguards: number | null;
}

function EngagementRow({ e }: { e: EngagementOverview }) {
  const r = readinessFromCounts(e);
  const pctDeclared = e.team_size ? Math.round((100 * e.declared) / e.team_size) : 0;
  return (
    <div className="list-row">
      <div className="grow">
        <div style={{ fontWeight: 600 }}>{e.code} · {e.client_name}</div>
        <div className="small muted">{e.type_name} · {e.period}</div>
      </div>
      <div style={{ width: 170, flex: "none", display: "flex", flexDirection: "column", gap: 6 }}>
        <span className="small"><b>{e.declared} of {e.team_size}</b> declared{e.cleared + e.safeguards < e.declared ? ` · ${e.cleared + e.safeguards} cleared` : ""}</span>
        <div className="bar"><span style={{ width: `${pctDeclared}%` }} /></div>
      </div>
      <div style={{ flex: "none" }}><Chip chip={r} /></div>
      <Link className="btn btn-secondary btn-sm" href={`/engagements/${e.code}`}>Open</Link>
    </div>
  );
}

function ConflictDecision({ c }: { c: ConflictRow }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="cell"><span className="avatar soft">{initials(c.person)}</span>
        <div className="cell-col"><span style={{ fontWeight: 500 }}>{c.person}</span>
          <span className="small muted">{c.designation ?? c.firm_role}{c.engagements ? ` · ${c.engagements}` : ""}</span></div></div>
      <div className="dl" style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))" }}>
        <div><div className="k">Client</div><div className="v">{c.client_name}{c.client_status === "prospect" ? " (prospect)" : ""}</div></div>
        <div><div className="k">Source</div><div className="v">{c.source === "holding" ? "Holding detected" : "Declaration answer"}</div></div>
        <div><div className="k">Waiting</div><div className="v">{ageText(ageDays(c.opened_on, null))}</div></div>
        <div><div className="k">Status</div><div className="v"><Chip chip={CONFLICT_CHIP[c.status]} label={c.status === "pending_review" ? "Review needed" : undefined} /></div></div>
      </div>
      <Link className="btn btn-primary" href={`/conflicts/${c.id}`}>Review</Link>
    </div>
  );
}

function OverdueList({ rows, empty }: { rows: OverdueRow[]; empty: string }) {
  const today = todayIst();
  return (
    <div style={{ borderTop: "1px solid #E2E8F0" }}>
      {rows.length === 0 && <div className="list-row muted">{empty}</div>}
      {rows.map((r) => (
        <div className="list-row" key={r.id}>
          <div className="cell"><span className="avatar soft">{initials(r.name)}</span>
            <div className="cell-col"><span style={{ fontWeight: 500 }}>{r.name}</span>
              <span className="small muted">{requestTitle(r)} · {requestSub(r)}</span></div></div>
          <div className="grow" />
          <span className="chip s-overdue">{ageText(r.days)}</span>
          <RemindButton requestId={r.id} remindedToday={r.last_reminded_on === today} />
        </div>
      ))}
    </div>
  );
}

function EmptyDecisions({ text }: { text: string }) {
  return (
    <div style={{ borderTop: "1px solid #E2E8F0", padding: "36px 24px", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 10 }}>
      <span style={{ width: 48, height: 48, borderRadius: "50%", background: "#E6F4EC", color: "#116A3A", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Icon name="check-circle" size={24} />
      </span>
      <h3>No conflicts awaiting your decision</h3>
      <p className="muted small" style={{ maxWidth: 320 }}>{text}</p>
    </div>
  );
}

/**
 * S04 Partner dashboard (Engagement Partner and Risk Partner variants) and the Manager
 * dashboard adapted from it (agreed with Arya in Phase 1).
 */
export function PartnerDashboard({ person, title, desc, engagements, awaiting, teamConflicts, overdue, prospects, pending, overrides, toDeclare = [] }: {
  person: Person; title: string; desc: string;
  engagements: EngagementOverview[]; awaiting: ConflictRow[]; teamConflicts: ConflictRow[]; overdue: OverdueRow[];
  prospects: ProspectCard[]; pending: PendingVersion[]; overrides: number;
  /** Prospects waiting for this partner's own declaration (R24). */
  toDeclare?: { id: string; name: string }[];
}) {
  const isRisk = person.firm_role === "partner" && person.is_risk_partner;
  const isManager = person.firm_role === "manager";
  const live = engagements.filter((e) => e.status === "draft" || e.status === "active");
  const mine = live.filter((e) => isManager || e.engagement_partner === person.full_name || e.eqcr === person.full_name);
  const myOverdue = overdue.filter((r) => r.user_id !== person.id);

  const head = (
    <div className="phead">
      <div><h1>{title}</h1><p className="pdesc">{desc}</p></div>
      <div className="actions">
        {isRisk ? <>
          <Link className="btn btn-secondary" href="/conflicts"><Icon name="conflicts" size={16} />Conflict Register</Link>
          <Link className="btn btn-secondary" href="/overrides"><Icon name="overrides" size={16} />New override</Link>
        </> : <>
          <Link className="btn btn-secondary" href="/engagements/new"><Icon name="plus" size={16} />New engagement</Link>
          {!isManager && <Link className="btn btn-secondary" href="/prospects/new"><Icon name="prospects" size={16} />New prospect</Link>}
        </>}
      </div>
    </div>
  );
  // Added in Phase 6: without it a partner asked to declare on a prospect had to find it in Prospects.
  const declareBanner = toDeclare.length > 0 && (
    <div className="banner info" role="status" style={{ marginBottom: 20, alignItems: "center" }}>
      <span className="bi"><Icon name="prospects" size={20} /></span>
      <div className="grow">
        <div className="bt">Your independence declaration is needed on {toDeclare.length === 1 ? "a prospect" : `${toDeclare.length} prospects`}</div>
        <div className="small">{toDeclare.map((p) => p.name).join(", ")}. Every partner declares before a prospect can become a client.</div>
      </div>
      <Link className="btn btn-primary btn-sm" href={toDeclare.length === 1 ? `/prospects/${toDeclare[0].id}` : "/prospects"}>Declare now</Link>
    </div>
  );

  if (isRisk) {
    const firmOpen = teamConflicts.filter((c) => isOpen(c.status));
    const oldest = firmOpen.reduce((m, c) => Math.max(m, ageDays(c.opened_on, null)), 0);
    const blocked = notCleared(engagements);
    const escalated = awaiting.filter((c) => c.firm_role === "partner" || c.client_status === "prospect");
    const myDecisions = awaiting.filter((c) => !escalated.includes(c));
    const overdue10 = overdue.filter((r) => r.escalation_level >= 2);
    return (
      <>
        {head}
        {declareBanner}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 16 }}>
          <Link className="card kpi" href="/conflicts"><span className="lbl">Open conflicts firm-wide</span><span className="num">{firmOpen.length}</span>
            <span className="sub">{firmOpen.length ? `Oldest open ${ageText(oldest)}` : "Nothing open"}</span></Link>
          <Link className="card kpi" href="/engagements?ready=not_cleared"><span className="lbl">Engagements not cleared</span><span className="num">{blocked.length}</span>
            <span className="sub">{blocked.slice(0, 3).map((e) => e.code).join(", ") || "Every team is cleared"}{blocked.length > 3 ? "…" : ""}</span></Link>
          <Link className="card kpi" href="#escalations"><span className="lbl">Overdue declarations</span><span className="num">{overdue.length}</span>
            <span className="sub">{overdue10.length} escalated to you</span></Link>
        </div>
        <div className="grid2">
          <section className="card flush" aria-labelledby="esc-h" id="escalations" style={{ borderColor: escalated.length ? "#F5C2BC" : undefined }}>
            <div className="card-h">
              <div><h2 id="esc-h">Partner conflicts escalated to me</h2>
                <p className="small muted" style={{ marginTop: 2 }}>Conflicts concerning a partner are routed here, never to that partner.</p></div>
              <span className={`chip ${escalated.length ? "s-conflict" : "s-neutral"}`}>{escalated.length}</span>
            </div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {escalated.length === 0 && <div className="list-row muted">No partner conflicts are waiting.</div>}
              {escalated.map((c) => (
                <div className="list-row" key={c.id}>
                  <div className="cell"><span className="avatar soft">{initials(c.person)}</span>
                    <div className="cell-col"><span style={{ fontWeight: 500 }}>{c.person}</span>
                      <span className="small muted">{c.client_name}{c.client_status === "prospect" ? " (prospect)" : ""} · {c.source === "holding" ? "Holding" : "Answer"} · {ageText(ageDays(c.opened_on, null))}</span></div></div>
                  <div className="grow" /><Link className="btn btn-primary btn-sm" href={`/conflicts/${c.id}`}>Review</Link>
                </div>
              ))}
            </div>
            <div style={{ padding: "14px 24px 6px", borderTop: "1px solid #E2E8F0" }}>
              <h3 style={{ fontSize: 13, color: "#5B6B7F" }}>Overdue escalations (+10 days)</h3>
            </div>
            <OverdueList rows={overdue10} empty="Nobody is more than 10 days overdue." />
          </section>
          <section className="card flush" aria-labelledby="awm-h">
            <div className="card-h"><h2 id="awm-h">Conflicts awaiting my decision</h2><span className="small muted">My engagements</span></div>
            {myDecisions.length === 0
              ? <EmptyDecisions text="New conflicts on your engagements will appear here and in your email." />
              : <div style={{ borderTop: "1px solid #E2E8F0", padding: "20px 24px", display: "flex", flexDirection: "column", gap: 24 }}>
                  {myDecisions.slice(0, 3).map((c) => <ConflictDecision key={c.id} c={c} />)}
                </div>}
          </section>
        </div>
        <div className="grid3">
          <section className="card flush" aria-labelledby="mye-h">
            <div className="card-h"><h2 id="mye-h">My engagements</h2><Link className="btn btn-secondary btn-sm" href="/engagements">All engagements</Link></div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {mine.length === 0 && <div className="list-row muted">You lead no live engagements.</div>}
              {mine.slice(0, 4).map((e) => (
                <div key={e.id} style={{ padding: "18px 24px", display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid #EEF1F5" }}>
                  <div style={{ fontWeight: 600 }}>{e.code} · {e.client_name}</div>
                  <div className="small muted">{e.type_name} · {e.period}</div>
                  <div><Chip chip={readinessFromCounts(e)} /></div>
                  <div><Link className="btn btn-secondary btn-sm" href={`/engagements/${e.code}`}>Open</Link></div>
                </div>
              ))}
            </div>
          </section>
          <section className="card flush" aria-labelledby="qa-h">
            <div className="card-h"><h2 id="qa-h">Questionnaire awaiting approval</h2></div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {pending.length === 0 && <div className="list-row muted">No questionnaire version is waiting for you.</div>}
              {pending.map((v) => (
                <div key={v.id} style={{ padding: "18px 24px", display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid #EEF1F5" }}>
                  <div style={{ fontWeight: 600 }}>{v.title} · v{v.version_no}</div>
                  <div className="small muted">Submitted by {v.submitted_by ?? "—"}{v.replaces ? ` · replaces published v${v.replaces}` : ""}</div>
                  <div><span className="chip s-pending"><Icon name="clock" size={14} />Awaiting your approval</span></div>
                  <div><Link className="btn btn-primary btn-sm" href={`/questionnaire-approvals/${v.id}`}>Review changes</Link></div>
                </div>
              ))}
            </div>
          </section>
          <section className="card flush" aria-labelledby="ovr-h">
            <div className="card-h"><h2 id="ovr-h">Overrides this month</h2></div>
            <div style={{ borderTop: "1px solid #E2E8F0", padding: "18px 24px", display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="num" style={{ fontSize: 32, lineHeight: "38px", fontWeight: 600, color: "#1F3A5F" }}>{overrides}</div>
              <div className="small muted">{overrides === 0 ? `No overrides recorded in ${monthLabel()}.` : `${overrides} override${overrides === 1 ? "" : "s"} recorded in ${monthLabel()}.`} Every override needs a written reason.</div>
              <div><Link className="btn btn-secondary btn-sm" href="/overrides">View overrides</Link></div>
            </div>
          </section>
        </div>
      </>
    );
  }

  // Engagement Partner, or Manager.
  const decisions = isManager ? teamConflicts.filter((c) => isOpen(c.status)) : awaiting;
  return (
    <>
      {head}
      {declareBanner}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)", gap: 24, alignItems: "start" }}>
        <section className="card flush" aria-labelledby="me-h">
          <div className="card-h"><h2 id="me-h">{isManager ? "Engagements I manage" : "My engagements"}</h2><Link className="btn btn-secondary btn-sm" href="/engagements">All engagements</Link></div>
          <div style={{ borderTop: "1px solid #E2E8F0" }}>
            {mine.length === 0 && <div className="list-row muted">{isManager ? "You are not on any live engagement yet." : "You lead no live engagements yet."}</div>}
            {mine.map((e) => <EngagementRow key={e.id} e={e} />)}
          </div>
        </section>
        <section className="card flush" aria-labelledby="aw-h" style={{ borderColor: decisions.length ? "#F5C2BC" : undefined }}>
          <div className="card-h">
            <h2 id="aw-h">{isManager ? "Conflicts on my teams" : "Conflicts awaiting my decision"}</h2>
            <span className={`chip ${decisions.length ? "s-conflict" : "s-neutral"}`}>{decisions.length}</span>
          </div>
          {decisions.length === 0
            ? <EmptyDecisions text={isManager ? "Conflicts of people on your engagements appear here. You can ask for clarification and add a recommendation; the partner decides."
              : "New conflicts on your engagements will appear here and in your email."} />
            : <div style={{ borderTop: "1px solid #E2E8F0", padding: "20px 24px", display: "flex", flexDirection: "column", gap: 24 }}>
                {decisions.slice(0, 3).map((c) => <ConflictDecision key={c.id} c={c} />)}
                {decisions.length > 3 && <Link className="btn btn-secondary btn-sm" style={{ alignSelf: "flex-start" }} href={isManager ? "/engagements" : "/conflicts/awaiting-me"}>View {decisions.length - 3} more</Link>}
              </div>}
        </section>
      </div>
      <div className="grid2">
        <section className="card flush" aria-labelledby="ov-h">
          <div className="card-h"><h2 id="ov-h">Overdue on my teams</h2><span className="small muted">{myOverdue.length} {myOverdue.length === 1 ? "person" : "people"}</span></div>
          <OverdueList rows={myOverdue} empty="Nobody on your teams is overdue." />
        </section>
        {!isManager && (
          <section className="card flush" aria-labelledby="pr-h">
            <div className="card-h"><h2 id="pr-h">My prospects</h2><Link className="btn btn-secondary btn-sm" href="/prospects">All prospects</Link></div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {prospects.length === 0 && <div className="list-row muted">You have not brought in a prospect. Use New prospect to ask every partner to declare.</div>}
              {prospects.slice(0, 3).map((p) => {
                const st = (p.state ?? "pending") as ProspectState;
                return (
                  <div key={p.id} style={{ padding: "20px 24px", display: "flex", flexDirection: "column", gap: 14, borderTop: "1px solid #EEF1F5" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "flex-start" }}>
                      <div>
                        <div style={{ fontWeight: 600 }}>{p.name}</div>
                        <div className="small muted">{[p.is_listed ? "Listed" : null, p.is_pie ? "PIE" : null, p.proposed_services?.length ? `Proposed: ${p.proposed_services.join(", ")}` : null].filter(Boolean).join(" · ")}</div>
                      </div>
                      <Chip chip={PROSPECT_CHIP[st] ?? PROSPECT_CHIP.pending} />
                    </div>
                    <div>
                      <div className="small muted" style={{ marginBottom: 8 }}>Partner declarations</div>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <Link href={`/prospects/${p.id}`} style={{ textDecoration: "none" }}><span className="chip s-cleared">{(p.cleared ?? 0) + (p.safeguards ?? 0)} Cleared</span></Link>
                        <Link href={`/prospects/${p.id}`} style={{ textDecoration: "none" }}><span className="chip s-pending">{p.pending ?? 0} Pending</span></Link>
                        <Link href={`/prospects/${p.id}`} style={{ textDecoration: "none" }}><span className="chip s-conflict">{p.conflicts ?? 0} Conflict</span></Link>
                      </div>
                    </div>
                    <div><Link className="btn btn-secondary btn-sm" href={`/prospects/${p.id}`}>Open prospect</Link></div>
                  </div>
                );
              })}
            </div>
          </section>
        )}
      </div>
    </>
  );
}
