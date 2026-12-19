import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip } from "@/components/ui/Chip";
import { AllCheck, RemindButton, RemindSelected, RowCheck, SelectionProvider } from "./RemindControls";
import { fmtDate } from "@/lib/data/directory";
import { requestSub, requestTitle, type OverdueRow } from "@/lib/data/dashboard";
import type { EngagementOverview } from "@/lib/data/engagements";
import { CONFLICT_CHIP, ageDays, ageText, isOpen, type ConflictRow } from "@/lib/rules/conflicts";
import { readinessFromCounts } from "@/lib/rules/engagements";
import { initials } from "@/lib/rules/roles";
import { adminKpis, notCleared, todayIst } from "@/lib/rules/dashboard";
import { declarationState, emailState, needsAttention, sourceLabel, type NewJoinerRow } from "@/lib/rules/new-joiners";
import { RowLink } from "@/components/ui/RowLink";

/** S03 Admin dashboard: five clickable KPIs, overdue people with reminders, conflicts and engagements not cleared. */
export function AdminDashboard({ fy, people, annualSubmitted, overdue, conflicts, engagements, newJoiners, showAll }: {
  fy: string; people: number; annualSubmitted: number; overdue: OverdueRow[]; conflicts: ConflictRow[];
  engagements: EngagementOverview[]; newJoiners: NewJoinerRow[]; showAll: boolean;
}) {
  const k = adminKpis({ people, annualSubmitted, overdue: overdue.length, conflicts, engagements });
  const open = conflicts.filter((c) => isOpen(c.status)).sort((a, b) => a.opened_on.localeCompare(b.opened_on));
  const blocked = notCleared(engagements);
  const shown = showAll ? overdue : overdue.slice(0, 5);
  const today = todayIst();

  return (
    <>
      <div className="phead">
        <div><h1>Dashboard</h1><p className="pdesc">Firm-wide independence compliance for {fy}. Click any number to see the records behind it.</p></div>
      </div>

      <div className="kpis">
        <Link className="card kpi" href="/compliance/annual-campaign">
          <span className="lbl">Annual compliance</span><span className="num">{k.annualPct}%</span>
          <div className="bar"><span style={{ width: `${k.annualPct}%` }} /></div>
          <span className="sub">{annualSubmitted} of {people} people</span>
        </Link>
        <Link className="card kpi" href="/engagements?decl=pending">
          <span className="lbl">Engagement compliance</span><span className="num">{k.engagementPct}%</span>
          <div className="bar"><span style={{ width: `${k.engagementPct}%` }} /></div>
          <span className="sub">{k.completedEngagements} of {k.liveEngagements} engagements fully declared</span>
        </Link>
        <Link className="card kpi" href="/compliance/conflicts">
          <span className="lbl">Open conflicts</span><span className="num">{k.openConflicts}</span>
          <span className="sub">{k.openConflicts ? `Oldest open ${ageText(k.oldestOpenDays)}` : "Nothing waiting"}</span>
        </Link>
        <Link className="card kpi" href="/dashboard?all=1#needs-action">
          <span className="lbl">Overdue declarations</span><span className="num">{overdue.length}</span>
          <span className="sub">Past their due date</span>
        </Link>
        <Link className="card kpi" href="/engagements?ready=not_cleared">
          <span className="lbl">Engagements not cleared</span><span className="num">{blocked.length}</span>
          <span className="sub">Audit workspace locked</span>
        </Link>
      </div>

      <SelectionProvider>
        <section className="card flush" aria-labelledby="na-h" id="needs-action">
          <div className="card-h">
            <div>
              <h2 id="na-h">Needs action</h2>
              <p className="small muted" style={{ marginTop: 2 }}>Overdue declarations, oldest first. Reminders follow the schedule in Settings.</p>
            </div>
            <RemindSelected />
          </div>
          <table className="t t-needs">
            <thead>
              <tr>
                <th scope="col" style={{ width: "4%" }}><AllCheck ids={shown.map((r) => r.id)} /></th>
                <th scope="col" style={{ width: "22%" }}>Person</th>
                <th scope="col" style={{ width: "24%" }}>Request</th>
                <th scope="col" style={{ width: "11%" }}>Due date</th>
                <th scope="col" style={{ width: "12%" }}>Overdue by</th>
                <th scope="col" style={{ width: "12%" }}>Last reminder</th>
                <th scope="col" style={{ width: "15%" }}><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {shown.length === 0 && <tr><td colSpan={7} className="muted">Nobody is overdue. Everyone has declared on time.</td></tr>}
              {shown.map((r) => (
                <tr key={r.id}>
                  <td><RowCheck id={r.id} label={r.name} /></td>
                  <td>
                    <div className="cell"><span className="avatar soft">{initials(r.name)}</span>
                      <div className="cell-col"><span style={{ fontWeight: 500 }}>{r.name}</span>
                        <span className="small muted">{[r.designation, r.office].filter(Boolean).join(" · ")}</span></div></div>
                  </td>
                  <td>{requestTitle(r)}<div className="small muted">{requestSub(r)}</div></td>
                  <td>{fmtDate(r.due_on)}</td>
                  <td><span className="chip s-overdue">{ageText(r.days)}</span></td>
                  <td>{r.last_reminded_on ? fmtDate(r.last_reminded_on) : "—"}</td>
                  <td>
                    <div className="row-actions">
                      <RemindButton requestId={r.id} label="Send reminder" remindedToday={r.last_reminded_on === today} />
                      <Link className="btn btn-link btn-sm" href={r.engagement_code ? `/engagements/${r.engagement_code}` : `/users?q=${encodeURIComponent(r.name)}`}>Open</Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="card-f">
            <span>Showing {shown.length} of {overdue.length} overdue declaration{overdue.length === 1 ? "" : "s"}</span>
            {!showAll && overdue.length > shown.length && <Link className="btn btn-secondary btn-sm" href="/dashboard?all=1#needs-action">View all {overdue.length}</Link>}
            {showAll && overdue.length > 5 && <Link href="/dashboard#needs-action">Show fewer</Link>}
          </div>
        </section>
      </SelectionProvider>

      <NewJoiners rows={newJoiners} today={today} />

      <div className="grid2">
        <section className="card flush" aria-labelledby="oc-h">
          <div className="card-h"><h2 id="oc-h">Open conflicts by age</h2>
            <span className="small muted">{open.length} open{open.length ? ` · oldest ${ageText(k.oldestOpenDays)}` : ""}</span></div>
          <div style={{ borderTop: "1px solid #E2E8F0" }}>
            {open.length === 0 && <div className="list-row muted">No open conflicts.</div>}
            {open.slice(0, 3).map((c) => (
              <div className="list-row" key={c.id}>
                <span className="avatar soft">{initials(c.person)}</span>
                <div className="grow">
                  <div style={{ fontWeight: 500 }}>{c.person}</div>
                  <div className="small muted">{c.client_name}{c.client_status === "prospect" ? " (prospect)" : ""} · Source: {c.source === "holding" ? "Holding" : "Answer"}</div>
                </div>
                <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
                  <Chip chip={CONFLICT_CHIP[c.status]} /><span className="small muted">Open {ageText(ageDays(c.opened_on, null))}</span>
                </div>
                <Link className="btn btn-secondary btn-sm" href={`/conflicts/${c.id}`}>Open</Link>
              </div>
            ))}
          </div>
          <div className="card-f"><span>Showing {Math.min(3, open.length)} of {open.length}</span><Link className="btn btn-secondary btn-sm" href="/compliance/conflicts">Open Conflict Register</Link></div>
        </section>

        <section className="card flush" aria-labelledby="enc-h">
          <div className="card-h"><h2 id="enc-h">Engagements not cleared</h2><span className="small muted">{blocked.length} engagement{blocked.length === 1 ? "" : "s"}</span></div>
          <div style={{ borderTop: "1px solid #E2E8F0" }}>
            {blocked.length === 0 && <div className="list-row muted">Every engagement team is cleared.</div>}
            {blocked.slice(0, 3).map((e) => (
              <div className="list-row" key={e.id}>
                <div className="grow">
                  <div style={{ fontWeight: 600 }}>{e.code} <span style={{ fontWeight: 500 }}>{e.client_name}</span></div>
                  <div className="small muted">Engagement Partner: {e.engagement_partner}</div>
                  <div style={{ marginTop: 6 }}><Chip chip={readinessFromCounts(e)} /></div>
                </div>
                <Link className="btn btn-secondary btn-sm" href={`/engagements/${e.code}`}>Open</Link>
              </div>
            ))}
          </div>
          <div className="card-f"><span>Workspace opens when every team member is cleared</span><Link className="btn btn-secondary btn-sm" href="/engagements?ready=not_cleared">All engagements</Link></div>
        </section>
      </div>
    </>
  );
}

/** New joiners from Microsoft 365 (R28): was the declaration sent, did the welcome email go out, have they declared. */
function NewJoiners({ rows, today }: { rows: NewJoinerRow[]; today: string }) {
  const sorted = [...rows].sort((a, b) => Number(needsAttention(b, today)) - Number(needsAttention(a, today)));
  const attention = rows.filter((r) => needsAttention(r, today)).length;
  return (
    <SelectionProvider>
      <section className="card flush" aria-labelledby="nj-h" id="new-joiners">
        <div className="card-h">
          <div>
            <h2 id="nj-h">New joiners</h2>
            <p className="small muted" style={{ marginTop: 2 }}>
              People added from Microsoft 365 or who joined in the last 90 days: when their declaration was sent, the welcome email, and whether they have declared.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {attention > 0 && <span className="chip s-blocked">{attention} need{attention === 1 ? "s" : ""} attention</span>}
            <Link className="btn btn-secondary btn-sm" href="/users"><Icon name="users" size={14} />Users &amp; Roles</Link>
          </div>
        </div>
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "24%" }}>Person</th>
              <th scope="col" style={{ width: "12%" }}>Joined</th>
              <th scope="col" style={{ width: "14%" }}>Declaration sent</th>
              <th scope="col" style={{ width: "17%" }}>Welcome email</th>
              <th scope="col" style={{ width: "10%" }}>Due</th>
              <th scope="col" style={{ width: "13%" }}>Declaration</th>
              <th scope="col" style={{ width: "10%" }}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {sorted.length === 0 && <tr><td colSpan={7} className="muted">No new joiners in the last 90 days.</td></tr>}
            {sorted.map((r) => {
              const d = declarationState(r, today);
              const e = emailState(r);
              return (
                <RowLink key={r.user_id} href={`/users?q=${encodeURIComponent(r.name)}`} label={`Open ${r.name} in Users & Roles`}>
                  <td>
                    <div className="cell"><span className="avatar soft">{initials(r.name)}</span>
                      <div className="cell-col"><span style={{ fontWeight: 500 }}>{r.name}</span>
                        <span className="small muted">{sourceLabel(r.source)}{r.designation ? ` · ${r.designation}` : ""}</span></div></div>
                  </td>
                  <td>{fmtDate(r.joined_on)}</td>
                  <td>{r.sent_at ? fmtDate(r.sent_at) : "—"}{r.request_kind === "annual" && <div className="small muted">Annual campaign</div>}</td>
                  <td><span className={`chip ${e.cls}`} title={r.email_error ?? undefined}>{e.label}</span>
                    {r.email_sent_at && <div className="small muted">{fmtDate(r.email_sent_at)}</div>}</td>
                  <td>{fmtDate(r.due_on)}</td>
                  <td><span className={`chip ${d.cls}`}>{d.label}</span></td>
                  <td>
                    {r.request_id && r.request_status === "pending"
                      ? <RemindButton requestId={r.request_id} label="Remind" remindedToday={r.last_reminded_on === today} />
                      : null}
                  </td>
                </RowLink>
              );
            })}
          </tbody>
        </table>
      </section>
    </SelectionProvider>
  );
}
