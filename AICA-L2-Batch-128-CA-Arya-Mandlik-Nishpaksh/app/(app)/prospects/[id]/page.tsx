import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Icon } from "@/components/icons";
import { ConvertButton, DecisionForm, DeclareForm, RemindButton, type PQuestion } from "@/components/prospects/ProspectActions";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { DeleteClientButton } from "@/components/clients/DeleteClientButton";
import { fmtDate } from "@/lib/data/directory";
import { section144For } from "@/lib/data/engagements";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { myProspectChip, PROSPECT_CHIP, SECTION_144_SERVICES, STATUS_CHIP, type ProspectState } from "@/lib/rules/engagements";
import { initials } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Prospect" };

interface Overview { id: string; name: string; brought_by: string; created_at: string; can_see: boolean; is_owner: boolean;
  my_status: string | null; is_listed: boolean | null; is_pie: boolean | null; proposed_services: string[] | null; state: ProspectState | null }

/** The published prospect questionnaire, for the declaration form. */
async function prospectQuestions(supabase: Awaited<ReturnType<typeof createClient>>): Promise<PQuestion[]> {
  const { data: v } = await supabase.from("questionnaire_versions").select("id, questionnaires!inner(kind)").eq("status", "published").eq("questionnaires.kind", "prospect").maybeSingle();
  if (!v) return [];
  const { data: qs } = await supabase.from("questions").select("id, code, text, type, help_text, parent_question_id, show_if_answer, code_of_ethics_ref").eq("version_id", v.id).order("order_no");
  const code = new Map((qs ?? []).map((q) => [q.id, q.code]));
  return (qs ?? []).filter((q) => q.type !== "file_upload").map((q) => ({ ...q, parent_code: q.parent_question_id ? code.get(q.parent_question_id) ?? null : null }));
}

interface Tracker { user_id: string; full_name: string; is_managing_partner: boolean; is_risk_partner: boolean; is_eqcr_eligible: boolean;
  is_creator: boolean; status: "pending" | "conflict" | "clarification" | "safeguards" | "cleared"; submitted_at: string | null; due_on: string }

const TRACK_CHIP = { pending: STATUS_CHIP.pending, conflict: STATUS_CHIP.conflict, clarification: STATUS_CHIP.clarification,
  safeguards: STATUS_CHIP.safeguards, cleared: STATUS_CHIP.cleared } as const;
const DECISION_LABEL: Record<string, string> = {
  accept_with_safeguards: "Accepted with safeguards", decline: "Declined", request_clarification: "Clarification requested",
};

export default async function ProspectPage({ params }: { params: Promise<{ id: string }> }) {
  const { person } = await guardPage("/prospects");
  const { id } = await params;
  const supabase = await createClient();
  const [{ data: ovRows }, { data: myReqs }, { fyStartMonth, riskPartnerLabel }] = await Promise.all([
    supabase.rpc("prospect_overview"),
    supabase.from("declaration_requests").select("id, due_on, status, declarations(submitted_at)").eq("client_id", id)
      .eq("user_id", person.id).eq("kind", "prospect").neq("status", "cancelled").order("created_at", { ascending: false }).limit(1),
    getSettings(),
  ]);
  const c = ((ovRows ?? []) as Overview[]).find((r) => r.id === id);
  if (!c) {
    // Converted prospects live on the client page; anything else is not this person's to see.
    const { data: cl } = await supabase.from("clients").select("status").eq("id", id).maybeSingle();
    if (cl && cl.status !== "prospect") redirect(`/clients/${id}`);
    notFound();
  }
  const myLatest = (myReqs ?? [])[0] as { id: string; due_on: string; status: string; declarations: { submitted_at: string }[] } | undefined;
  const myReq = { data: myLatest?.status === "pending" ? myLatest : null };
  const mySubmitted = myLatest?.declarations?.map((d) => d.submitted_at).sort().at(-1) ?? null;
  const fy = financialYearLabel(new Date(), fyStartMonth);
  const questions = myReq.data ? await prospectQuestions(supabase) : [];

  if (!c.can_see) {
    const mine = myProspectChip(c.my_status);
    return (
      <>
        <div className="phead">
          <div>
            <Crumbs items={[{ label: "Prospects", href: "/prospects" }, { label: c.name }]} />
            <h1>{c.name}</h1>
            <p className="pdesc">Prospect · brought by {c.brought_by} on {fmtDate(c.created_at)}</p>
          </div>
          <div className="actions">
            {person.firm_role === "admin" && <DeleteClientButton id={id} name={c.name} returnTo="/prospects" label="Delete prospect" />}
            {mine && <Chip chip={mine.chip} label={mine.label} />}
          </div>
        </div>
        <div className="banner info" role="note">
          <span className="bi"><Icon name="info" size={20} /></span>
          <div><div className="bt">You only need to declare your independence</div>
            <p style={{ marginTop: 4 }}>The prospect&apos;s details and the other partners&apos; declarations are visible only to {c.brought_by}, who brought it, and to the {riskPartnerLabel}.</p></div>
        </div>
        <div style={{ maxWidth: 960 }}>
          {myReq.data ? (
            <section className="card" aria-labelledby="my-h" style={{ borderColor: "#C9D3E0" }}>
              <div className="card-h" style={{ marginBottom: 12 }}>
                <h2 id="my-h">Your declaration on {c.name}</h2>
                <span className="chip s-pending"><Icon name="clock" size={14} />Due {fmtDate(myReq.data.due_on)}</span>
              </div>
              <DeclareForm id={id} name={c.name} questions={questions} />
            </section>
          ) : (
            <section className="card">
              <h2 style={{ marginBottom: 6 }}>Your declaration on {c.name}</h2>
              <p className="muted">{mySubmitted ? `You submitted your declaration on ${fmtDate(mySubmitted)}. Nothing more is needed from you.` : "You have not been asked to declare on this prospect."}</p>
            </section>
          )}
        </div>
      </>
    );
  }

  const [tr, dec, users, conflicts, s144, types] = await Promise.all([
    supabase.rpc("prospect_tracker", { p_client: id }),
    supabase.from("prospect_decisions").select("decision, notes, by_user, at").eq("client_id", id).order("at", { ascending: false }).limit(1),
    supabase.from("profiles").select("id", { count: "exact", head: true }).eq("status", "active"),
    supabase.from("conflicts").select("id, user_id, status, question_id, questions(code, section_title, text)").eq("client_id", id).order("opened_on"),
    section144For(id, fy),
    supabase.from("engagement_types").select("name, is_statutory_audit"),
  ]);
  const tracker = (tr.data ?? []) as Tracker[];
  const state = (c.state ?? "pending") as ProspectState;
  const decision = dec.data?.[0];
  const counts = { cleared: 0, safeguards: 0, pending: 0, conflict: 0, clarification: 0 };
  for (const t of tracker) counts[t.status]++;
  const conflicted = tracker.filter((t) => t.status === "conflict" || t.status === "clarification");
  const openForDecision = tracker.filter((t) => t.status === "conflict");
  const rpConflicted = tracker.some((t) => t.is_risk_partner && (t.status === "conflict" || t.status === "clarification"));
  const meConflicted = conflicted.some((t) => t.user_id === person.id);
  const canDecide = !meConflicted && ((person.is_risk_partner && !rpConflicted) || (person.is_managing_partner && rpConflicted));
  const deciderLabel = rpConflicted ? "Managing Partner" : riskPartnerLabel;
  const decidedByName = decision ? tracker.find((t) => t.user_id === decision.by_user)?.full_name ?? "" : "";

  const auditTypes = new Set((types.data ?? []).filter((t) => t.is_statutory_audit).map((t) => t.name));
  const proposesAudit = (c.proposed_services ?? []).some((s: string) => auditTypes.has(s));
  const convertable = state === "cleared" || state === "cleared_with_safeguards";
  const notConvertReason = state === "pending" ? "Every partner must declare first" : state === "declined" ? "The prospect was declined" : "A partner conflict needs the Risk Partner's decision";
  const desc = ["Prospect", c.is_listed ? "Listed" : "Unlisted", c.is_pie && "PIE", `brought by ${c.brought_by} on ${fmtDate(c.created_at)}`].filter(Boolean).join(" · ");

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Prospects", href: "/prospects" }, { label: c.name }]} />
          <h1>{c.name}</h1>
          <p className="pdesc">{desc}</p>
        </div>
        <div className="actions">
          <Chip chip={PROSPECT_CHIP[state]} />
          {person.firm_role === "admin" && <DeleteClientButton id={id} name={c.name} returnTo="/prospects" label="Delete prospect" />}
          {c.is_owner && <Link className="btn btn-secondary" href={`/clients/${id}/edit`}><Icon name="edit" size={16} />Edit</Link>}
          {c.is_owner && <ConvertButton id={id} name={c.name} enabled={convertable} users={users.count ?? 0} reason={notConvertReason} />}
        </div>
      </div>

      {state === "not_cleared" && (
        <div className="banner red" role="alert">
          <span className="bi"><Icon name="x-circle" size={20} /></span>
          <div><div className="bt">Not cleared — a partner has a conflict on this prospect</div>
            <p style={{ marginTop: 4 }}>Convert to client stays disabled until every partner has declared and the {deciderLabel} has decided. Pitching is not blocked.</p></div>
        </div>
      )}
      {state === "declined" && (
        <div className="banner slate" role="status"><span className="bi"><Icon name="ban" size={20} /></span>
          <div><div className="bt">Declined by the {deciderLabel}</div><p style={{ marginTop: 4 }}>{decision?.notes}</p></div></div>
      )}

      <div className="split-3-2">
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          {myReq.data && (
            <section className="card" aria-labelledby="my-h" style={{ borderColor: "#C9D3E0" }}>
              <div className="card-h" style={{ marginBottom: 12 }}>
                <h2 id="my-h">Your declaration on {c.name}</h2>
                <span className="chip s-pending"><Icon name="clock" size={14} />Due {fmtDate(myReq.data.due_on)}</span>
              </div>
              <DeclareForm id={id} name={c.name} questions={questions} />
            </section>
          )}

          <section className="card flush" aria-labelledby="tr-h">
            <div className="card-h">
              <h2 id="tr-h">Partner declarations</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {counts.cleared > 0 && <span className="chip s-cleared"><Icon name="check-circle" size={14} />{counts.cleared} Cleared</span>}
                {counts.safeguards > 0 && <span className="chip s-safeguards"><Icon name="shield-check" size={14} />{counts.safeguards} With safeguards</span>}
                {counts.pending > 0 && <span className="chip s-pending"><Icon name="clock" size={14} />{counts.pending} Pending</span>}
                {counts.conflict + counts.clarification > 0 && <span className="chip s-conflict"><Icon name="alert" size={14} />{counts.conflict + counts.clarification} Conflict</span>}
              </div>
            </div>
            <table className="t">
              <thead><tr><th scope="col" style={{ width: "50%" }}>Partner</th><th scope="col" style={{ width: "28%" }}>Declaration</th><th scope="col" style={{ width: "22%" }}>Submitted</th></tr></thead>
              <tbody>
                {tracker.map((t) => (
                  <tr key={t.user_id}>
                    <td><div className="cell"><span className="avatar soft">{initials(t.full_name)}</span><div className="cell-col">
                      <span style={{ fontWeight: 500 }}>{t.full_name}{t.user_id === person.id && " (you)"}</span>
                      <span className="small muted">{[t.is_managing_partner && "Managing Partner", t.is_risk_partner && riskPartnerLabel, t.is_creator && "Brought this prospect", t.is_eqcr_eligible && "EQCR-eligible"].filter(Boolean).join(" · ") || "Partner"}</span>
                    </div></div></td>
                    <td><Chip chip={TRACK_CHIP[t.status]} /></td>
                    <td>{t.status === "pending" ? <span className="muted">Not submitted · due {fmtDate(t.due_on)}</span> : fmtDate(t.submitted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="card-f"><span>Every partner declares; only {c.brought_by} and the {riskPartnerLabel} see this list.</span><RemindButton id={id} pendingCount={counts.pending} /></div>
          </section>

          <section className="card" aria-labelledby="ps-h">
            <h2 id="ps-h" style={{ marginBottom: 12 }}>Proposed services</h2>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {(c.proposed_services ?? []).map((s: string) => <span key={s} className="tag">{s} {fy}</span>)}
            </div>
            {proposesAudit ? (
              <div className={s144.servicesBlockingAudit.length ? "err" : "banner info"} style={{ marginTop: 16, padding: "12px 14px", alignItems: "flex-start" }}>
                <Icon name={s144.servicesBlockingAudit.length ? "alert" : "info"} size={18} />
                <div className="small">
                  <b>Section 144 warning.</b> Once the firm is statutory auditor, these services are blocked for {c.name} and its group.{" "}
                  {s144.servicesBlockingAudit.length
                    ? `The firm provides ${s144.servicesBlockingAudit.map((s) => `${s.type_name} (${s.code})`).join(", ")} to the group today: these would have to stop.`
                    : "The firm provides none of them today."}
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                    {SECTION_144_SERVICES.slice(0, 4).map((s) => <span key={s} className="tag" style={{ background: "#F1F5F9", color: "#334155" }}>{s}</span>)}
                    <span className="tag" style={{ background: "#F1F5F9", color: "#334155" }} title={SECTION_144_SERVICES.slice(4).join(", ")}>+{SECTION_144_SERVICES.length - 4} more</span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="small muted" style={{ marginTop: 12 }}>No audit is proposed, so Section 144 does not restrict these services. If the firm later audits this company, prohibited services will be blocked.</p>
            )}
          </section>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <section className="card" aria-labelledby="rp-h" style={canDecide && openForDecision.length ? { borderColor: "#C9D3E0" } : undefined}>
            <h2 id="rp-h" style={{ marginBottom: 4 }}>{deciderLabel} decision</h2>
            {decision && (
              <div className={`banner ${decision.decision === "accept_with_safeguards" ? "green" : decision.decision === "decline" ? "slate" : "purple"}`} style={{ padding: "12px 14px", marginTop: 8, marginBottom: openForDecision.length ? 14 : 0 }}>
                <span className="bi" style={{ width: 28, height: 28 }}><Icon name={decision.decision === "accept_with_safeguards" ? "shield-check" : decision.decision === "decline" ? "ban" : "help"} size={16} /></span>
                <div><div style={{ fontWeight: 600 }}>{DECISION_LABEL[decision.decision]} · {decidedByName || "Risk Partner"} · {fmtDate(decision.at)}</div>
                  <p className="small" style={{ marginTop: 2 }}>{decision.notes}</p></div>
              </div>
            )}
            {openForDecision.length > 0 ? (
              canDecide ? (
                <>
                  <p className="small muted" style={{ margin: "8px 0 14px" }}>Only the {deciderLabel} decides on prospects with partner conflicts.</p>
                  <DecisionForm id={id} conflicted={openForDecision.map((t) => t.full_name)} pendingCount={counts.pending} />
                </>
              ) : (
                <p className="small muted" style={{ marginTop: 8 }}>{meConflicted ? "You have a conflict on this prospect, so you cannot decide on it." : `Waiting for the ${deciderLabel} to decide on ${openForDecision.map((t) => t.full_name).join(", ")}'s conflict.`}</p>
              )
            ) : !decision && (
              <p className="small muted" style={{ marginTop: 8 }}>{counts.clarification ? "Waiting for the partner's clarification." : "No partner conflict so far: no decision is needed."}</p>
            )}
          </section>

          <section className="card" aria-labelledby="pc2-h">
            <h2 id="pc2-h" style={{ marginBottom: 12 }}>Conflicts on this prospect</h2>
            {conflicted.length === 0 && <p className="small muted">None declared.</p>}
            {conflicted.map((t) => {
              const k = (conflicts.data ?? []).find((x) => x.user_id === t.user_id);
              const q = k?.questions as unknown as { code: string; section_title: string; text: string } | null;
              return (
                <div key={t.user_id} className="list-row" style={{ padding: "8px 0", borderTop: 0 }}>
                  <div className="cell"><span className="avatar soft">{initials(t.full_name)}</span>
                    <div className="cell-col"><span style={{ fontWeight: 500 }}>{t.full_name}</span>
                      <span className="small muted">Answer{q ? ` · ${q.code} ${q.text.length > 60 ? q.text.slice(0, 60) + "…" : q.text}` : ""}</span></div></div>
                  <div className="grow" />
                  <Chip chip={TRACK_CHIP[t.status]} />
                  {k && <Link className="btn btn-secondary btn-sm" href={`/conflicts/${k.id}`} target="_blank">Open</Link>}
                </div>
              );
            })}
            {conflicted.length > 0 && <p className="small muted" style={{ marginTop: 8 }}>Open a conflict to see the answer and its history. The decision is recorded above.</p>}
          </section>
        </div>
      </div>
    </>
  );
}
