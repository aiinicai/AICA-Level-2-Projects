import type { Metadata } from "next";
import Link from "next/link";
import { Icon, type IconName } from "@/components/icons";
import { Chip } from "@/components/ui/Chip";
import { UpdateDeclarationButton } from "@/components/declarations/UpdateButton";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { fmtDate } from "@/lib/data/directory";
import { holdingFlags, loadMyEngagements, loadMyHoldings, loadMyRequests, publishedQuestions, type MyRequest } from "@/lib/data/declarations";
import { ACTION_STATES, KIND_TITLE, STATE_CHIP, dueText } from "@/lib/rules/declarations";
import { explain, type Clearance } from "@/lib/rules/workspace";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { greeting } from "@/lib/rules/greeting";
import { progress, sections } from "@/lib/rules/questionnaire";
import { firstName } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";
import { certificateTitle } from "@/lib/rules/certificates";

export const metadata: Metadata = { title: "Home" };

const TODO_STYLE: Record<string, { bg: string; fg: string; icon: IconName }> = {
  overdue: { bg: "#FDEBDD", fg: "#A13A00", icon: "file" },
  pending: { bg: "#EAF0F7", fg: "#1F3A5F", icon: "file" },
  clarification: { bg: "#F1ECFB", fg: "#5B3BA8", icon: "help" },
  recheck: { bg: "#FFF4D6", fg: "#8A5A00", icon: "refresh" },
};

const BLOCK_PHRASE: Record<string, string> = {
  conflict: "conflict under review", clarification: "clarification requested", disqualified: "disqualified",
  recheck: "re-check required", pending: "declaration not submitted", overdue: "declaration overdue", not_requested: "not requested yet",
};

function requestLabel(r: MyRequest): string {
  if (r.kind === "engagement") return `${r.engagement_code} ${r.client_name ?? ""} – ${r.engagement_title ?? ""}`.trim();
  return `${KIND_TITLE[r.kind].replace(/ independence/, "")} ${r.fy}`;
}

export default async function HomePage() {
  const { person } = await guardPage("/home");
  const settings = await getSettings();
  const now = new Date();
  const supabase0 = await createClient();
  const [requests, engagements, holdings, questions, certRes] = await Promise.all([
    loadMyRequests(), loadMyEngagements(), loadMyHoldings(person.id), publishedQuestions(), supabase0.rpc("my_certificates"),
  ]);
  const certs = ((certRes.data ?? []) as { declaration_id: string; certificate_id: string; submitted_at: string; kind: string; fy: string;
    engagement_code: string | null; client_name: string | null; status: string }[]).filter((c) => c.status === "cleared" || c.status === "safeguards");
  const held = holdings.filter((h) => h.status === "held");
  const flags = await holdingFlags(person.id, held.map((h) => h.isin));
  // A holding cleared with safeguards is no longer counted as flagged.
  const flagged = held.filter((h) => {
    const f = flags.get(h.isin);
    return f?.clients.length && f.conflict?.status !== "approved_with_safeguards";
  }).length;
  const lastUpdated = holdings.reduce<string | null>((m, h) => (!m || h.updated_at > m ? h.updated_at : m), null);

  const live = requests.filter((r) => r.state !== "closed");
  const todo = live.filter((r) => ACTION_STATES.includes(r.state));
  const openAnnual = live.find((r) => (r.kind === "annual" || r.kind === "new_joiner") && r.req_status === "pending");

  // The first engagement the person is blocked from, explained (banner, as drawn).
  const blocked = engagements.find((e) => e.access === "blocked");
  let banner: { title: string; text: string; href: string } | null = null;
  if (blocked) {
    const supabase = await createClient();
    const { data } = await supabase.rpc("workspace_access", { p_code: blocked.code });
    const c = (data as { clearance: Clearance } | null)?.clearance;
    if (c) {
      const ex = explain(c, blocked.ep_name);
      const label = `${blocked.code} ${blocked.client_name} – ${blocked.title}`;
      banner = ex.annual
        ? { title: "You are blocked from all engagements until your annual declaration is submitted.", text: ex.why[0] ?? "", href: `/audit-workspace/${blocked.code}` }
        : {
          title: `You are blocked from ${label}: ${BLOCK_PHRASE[c.reasons[0]?.code ?? ""] ?? "not cleared yet"}.`,
          text: `${ex.why[0] ?? ""} ${c.reasons[0]?.code === "conflict" ? `${blocked.ep_name} (Engagement Partner) is reviewing it. ` : ""}You can still work on your other engagements.`,
          href: `/audit-workspace/${blocked.code}`,
        };
    }
  }

  const sectionsDone = (r: MyRequest) => {
    const qs = questions[r.kind === "engagement" ? "engagement" : "annual"] ?? [];
    const s = sections(qs, r.kind !== "engagement");
    return progress(s, r.draft_answers ?? {}, r.kind !== "engagement");
  };

  return (
    <>
      <div className="phead">
        <div>
          <h1>{greeting(now)}, {firstName(person.full_name)}</h1>
          <p className="pdesc">Your independence status for {financialYearLabel(now, settings.fyStartMonth)}. Tell us straight away if anything changes.</p>
        </div>
        <div className="actions">
          <UpdateDeclarationButton openRequestId={openAnnual?.id} />
        </div>
      </div>

      {banner && (
        <div className="banner slate" role="alert">
          <span className="bi"><Icon name="lock" size={20} /></span>
          <div className="grow">
            <div className="bt">{banner.title}</div>
            <p style={{ color: "#D5DDE8", marginTop: 4 }}>{banner.text}</p>
          </div>
          <Link className="btn btn-sm" href={banner.href} style={{ background: "#fff", color: "#1F3A5F" }}>View details</Link>
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 2fr) minmax(0, 1fr)", gap: 24, alignItems: "start" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <section className="card flush" aria-labelledby="todo-h">
            <div className="card-h">
              <h2 id="todo-h">To do</h2>
              <span className="small muted">{todo.length} open</span>
            </div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {todo.length === 0 && (
                <div className="list-row" style={{ padding: "18px 24px" }}>
                  <span style={{ color: "#116A3A", display: "inline-flex" }}><Icon name="check-circle" size={20} /></span>
                  <div className="grow muted">Nothing to do. You are up to date.</div>
                </div>
              )}
              {todo.map((r) => {
                const st = TODO_STYLE[r.state] ?? TODO_STYLE.pending;
                const pr = sectionsDone(r);
                const chip = STATE_CHIP[r.state];
                const title = r.kind === "engagement"
                  ? `Engagement declaration — ${r.engagement_code} ${r.client_name ?? ""}`
                  : `${KIND_TITLE[r.kind]} — ${r.fy}`;
                const sub = r.state === "clarification" ? "The reviewer asked a question. Reply and resubmit."
                  : r.state === "recheck" ? "Your circumstances changed. Re-confirm your answers."
                    : `${r.kind === "engagement" ? `${r.engagement_title?.replace(/ FY.*$/, "") ?? ""} · ` : ""}due ${fmtDate(r.due_on)} · ${pr.done} of ${pr.total} sections done`;
                return (
                  <div className="list-row" style={{ padding: "18px 24px" }} key={r.id}>
                    <span style={{ width: 40, height: 40, borderRadius: 8, background: st.bg, color: st.fg, display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
                      <Icon name={st.icon} size={20} />
                    </span>
                    <div className="grow">
                      <div style={{ fontWeight: 600 }}>{title}</div>
                      <div className="small muted">{sub}</div>
                    </div>
                    {r.due_on && (r.state === "overdue" || r.state === "pending")
                      ? <Chip chip={chip} label={dueText(r.due_on)} />
                      : <Chip chip={chip} />}
                    <Link className="btn btn-primary btn-sm" href={`/my/declarations/request/${r.id}`}>{r.state === "clarification" ? "Reply" : "Continue"}</Link>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="card flush" aria-labelledby="st-h">
            <div className="card-h">
              <h2 id="st-h">My status</h2>
              <Link className="btn btn-secondary btn-sm" href="/my/declarations">My declarations</Link>
            </div>
            <table className="t t-status">
              <thead>
                <tr>
                  <th scope="col" style={{ width: "52%" }}>Declaration</th>
                  <th scope="col" style={{ width: "20%" }}>Submitted</th>
                  <th scope="col" style={{ width: "28%" }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {live.length === 0 && <tr><td colSpan={3} className="muted">No declarations requested yet.</td></tr>}
                {live.map((r) => (
                  <tr key={r.id}>
                    <td><span style={{ fontWeight: 500 }}>{requestLabel(r)}</span></td>
                    <td>{r.submitted_at ? fmtDate(r.submitted_at) : "Not submitted"}</td>
                    <td><Chip chip={STATE_CHIP[r.state]} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <section className="card" aria-labelledby="mh-h">
            <div className="card-h">
              <h2 id="mh-h">My holdings</h2>
              <span style={{ color: "#5B6B7F" }}><Icon name="holdings" size={18} /></span>
            </div>
            <div className="dl" style={{ margin: "16px 0 20px" }}>
              <div><div className="k">Holdings</div><div className="v num" style={{ fontSize: 24, lineHeight: "30px" }}>{held.length}</div></div>
              <div><div className="k">Flagged</div><div className="v num" style={{ fontSize: 24, lineHeight: "30px", color: flagged ? "#B42318" : undefined }}>{flagged}</div></div>
              <div style={{ gridColumn: "span 2" }}><div className="k">Last updated</div><div className="v">{lastUpdated ? fmtDate(lastUpdated) : "—"}</div></div>
            </div>
            <Link className="btn btn-secondary" href="/my/holdings"><Icon name="edit" size={16} />Update holdings</Link>
          </section>

          <section className="card flush" aria-labelledby="mc-h">
            <div className="card-h"><h2 id="mc-h">My certificates</h2></div>
            <div style={{ borderTop: "1px solid #E2E8F0" }}>
              {certs.length === 0 && <div className="list-row muted small">Your certificates appear here once a declaration is cleared.</div>}
              {certs.slice(0, 3).map((c) => (
                <div className="list-row" key={c.declaration_id}>
                  <span style={{ color: "#1F3A5F" }}><Icon name="certificates" size={18} /></span>
                  <div className="grow">
                    <div style={{ fontWeight: 500 }}>{certificateTitle(c)}</div>
                    <div className="small muted">Filed {fmtDate(c.submitted_at)} · <span className="mono">{c.certificate_id}</span></div>
                  </div>
                  <a className="ib" href={`/certificates/${c.declaration_id}`} download aria-label={`Download ${certificateTitle(c)} certificate (PDF)`} title="Download certificate (PDF)"><Icon name="download" size={16} /></a>
                </div>
              ))}
            </div>
            <div className="card-f"><span>Engagement certificates appear once cleared.</span><Link className="btn btn-secondary btn-sm" href="/my/declarations">My declarations</Link></div>
          </section>
        </div>
      </div>
    </>
  );
}
