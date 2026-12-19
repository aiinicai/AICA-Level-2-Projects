import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { DecisionPanel, type DecisionProps } from "@/components/conflicts/DecisionPanel";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { HOLDER_LABEL, fmtQty } from "@/lib/data/declarations";
import { fmtDate } from "@/lib/data/directory";
import { CONFLICT_CHIP, EVENT_LOOK, ageDays, ageText, isOpen, type ConflictStatus } from "@/lib/rules/conflicts";
import { initials } from "@/lib/rules/roles";

export const metadata: Metadata = { title: "Conflict" };

interface Detail {
  conflict: { id: string; user_id: string; client_id: string; engagement_id: string | null; source: "holding" | "answer"; isin: string | null; status: ConflictStatus; opened_on: string; closed_on: string | null; declaration_id: string | null };
  person: { id: string; name: string; designation: string | null; office: string | null; firm_role: string; is_risk_partner: boolean; is_eqcr_eligible: boolean; email: string };
  client: { id: string; name: string; status: string; is_pie: boolean };
  engagements: { id: string; code: string; title: string; client: string; ep: string }[];
  holding: { company: string; isin: string; quantity: number; holder: string; status: string; divestment_status: string | null; sold_on: string | null; sold_quantity: number | null; proof_path: string | null } | null;
  question: { code: string; text: string; section: string; answer: unknown; details: unknown } | null;
  declaration: { id: string; submitted_at: string; version_no: number; kind: string; engagement: string | null } | null;
  events: { action: string; at: string; notes: string | null; safeguards: string[] | null; proof_path: string | null; by: string | null; by_role: string | null }[];
  proof_pending: boolean;
  can: { decide: boolean; clarify: boolean; is_subject: boolean; decide_prospect: boolean };
  routed_to: "engagement_partner" | "risk_partner" | "managing_partner";
  risk_partner: string | null;
  managing_partner: string | null;
}

const TIME = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
const when = (d: string) => TIME.format(new Date(d)).replace(" at ", ", ");
const ANSWER: Record<string, string> = { yes: "Yes", no: "No", na: "Not applicable" };

export default async function ConflictPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const me = await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("conflict_detail", { p_conflict: id });
  if (error || !data) notFound();
  const d = data as Detail;
  const k = d.conflict;
  const prospect = d.client.status === "prospect";
  const open = isOpen(k.status);

  // Signed links (10 minutes) to proof files the viewer may read (Storage policies decide).
  const paths = [...new Set([d.holding?.proof_path, ...d.events.map((e) => e.proof_path)].filter(Boolean) as string[])];
  const links = new Map<string, string>();
  await Promise.all(paths.map(async (p) => {
    const { data: s } = await supabase.storage.from("evidence").createSignedUrl(p, 600);
    if (s?.signedUrl) links.set(p, s.signedUrl);
  }));

  // The timeline as drawn: detection, then the block or routing the system applied, then the events.
  const ep = d.engagements[0]?.ep;
  const routedName = d.routed_to === "managing_partner" ? d.managing_partner : d.risk_partner;
  const timeline: { key: string; look: keyof typeof EVENT_LOOK; title?: string; at: string; by: string; notes: string | null; safeguards?: string[] | null; proof?: string | null }[] = [];
  d.events.forEach((e, i) => {
    timeline.push({ key: `e${i}`, look: e.action, at: e.at, by: e.by ? `${e.by}${e.by_role ? ` · ${e.by_role}` : ""}` : "System", notes: e.notes, safeguards: e.safeguards, proof: e.proof_path });
    if (e.action === "opened") {
      if (d.routed_to !== "engagement_partner") {
        timeline.push({ key: "routed", look: "routed", at: e.at, by: "System · self-review guard",
          title: d.routed_to === "managing_partner" ? "Routed to Managing Partner" : "Routed to Risk Partner",
          notes: `The conflict concerns ${prospect && d.person.firm_role !== "partner" ? "a prospect" : "a partner"}, so it was routed to ${routedName ?? "the Risk Partner"} (${d.routed_to === "managing_partner" ? "Managing Partner" : "Risk Partner"}).` });
      }
      if (d.engagements.length > 0) {
        timeline.push({ key: "blocked", look: "blocked", at: e.at, by: "System",
          notes: `${d.person.name} blocked from the ${d.engagements.map((g) => g.code).join(", ")} audit workspace${d.engagements.length === 1 ? "" : "s"}.` });
      }
    }
  });

  const crumbs = d.can.is_subject ? [{ label: "My declarations", href: "/my/declarations" }]
    : me.is_risk_partner ? [{ label: "Conflict Register", href: "/conflicts" }]
      : me.firm_role === "admin" ? [{ label: "Compliance", href: "/compliance/conflicts" }]
        : me.firm_role === "partner" && !prospect ? [{ label: "Conflicts awaiting me", href: "/conflicts/awaiting-me" }]
          : prospect ? [{ label: "Prospects", href: "/prospects" }] : [{ label: "Engagements", href: "/engagements" }];
  const second = prospect ? { label: d.client.name, href: `/prospects/${d.client.id}` }
    : d.engagements[0] ? { label: d.engagements[0].code, href: `/engagements/${d.engagements[0].code}` } : { label: d.client.name };
  const days = ageDays(k.opened_on, k.closed_on);
  const first = d.person.name.replace(/^CA\s+/, "").split(" ")[0];

  const decision: DecisionProps = {
    id: k.id, status: k.status, subjectFirst: first, subjectName: d.person.name, clientName: d.client.name,
    can: d.can, prospectId: prospect ? d.client.id : null, isHolding: k.source === "holding",
    proofPending: d.proof_pending, proofLink: d.holding?.proof_path ? links.get(d.holding.proof_path) ?? null : null,
    sold: d.holding?.divestment_status === "submitted" ? { on: d.holding.sold_on, qty: d.holding.sold_quantity, held: d.holding.quantity } : null,
    company: d.holding?.company ?? null,
    engagements: d.engagements.map((g) => g.code), routedTo: d.routed_to, riskPartner: d.risk_partner, managingPartner: d.managing_partner,
    ep: ep ?? null, subjectIsPartner: d.person.firm_role === "partner",
    lastDecision: [...d.events].reverse().find((e) => ["safeguard_approved", "disqualified", "divested"].includes(e.action)) ?? null,
    viewerIsManager: me.firm_role === "manager",
  };

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[...crumbs, second, { label: "Conflict" }]} />
          <h1>Conflict — {d.person.name} · {d.client.name}</h1>
          <p className="pdesc">{k.source === "holding" ? "A declared holding matches a listed audit client."
            : prospect ? "Raised from an answer in the partner declaration for this prospect."
              : `Raised from an answer in the ${d.declaration?.kind === "engagement" ? "engagement" : "annual"} declaration.`}</p>
        </div>
        <div className="actions">
          <Chip chip={CONFLICT_CHIP[k.status]} />
          <span className="small muted">{open ? `Open ${ageText(days)}` : `Closed ${fmtDate(k.closed_on)}`}</span>
        </div>
      </div>

      <div className="conflict-3">
        <section className="card" aria-labelledby="pd-h">
          <h2 id="pd-h" style={{ marginBottom: 16 }}>Details</h2>
          <div className="cell">
            <span className="avatar">{initials(d.person.name)}</span>
            <div className="cell-col">
              <span style={{ fontWeight: 500 }}>{d.person.name}</span>
              <span className="small muted">
                {d.person.firm_role === "partner" ? `Partner${d.person.is_risk_partner ? " · Risk Partner" : d.person.is_eqcr_eligible ? " · EQCR-eligible" : ""}`
                  : `${d.person.designation ?? d.person.firm_role}${d.person.office ? ` · ${d.person.office}` : ""}`}
              </span>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 18 }}>
            <div>
              {prospect ? (
                <>
                  <div className="small muted">Affects</div>
                  <div style={{ fontWeight: 600 }}>Prospect: {d.client.name}</div>
                  <div style={{ marginTop: 6 }}><span className="chip s-notcleared"><Icon name="x-circle" size={14} />Not cleared (prospect)</span></div>
                </>
              ) : (
                <>
                  <div className="small muted">Engagement{d.engagements.length === 1 ? "" : "s"} affected</div>
                  {d.engagements.length === 0 && <div style={{ fontWeight: 600 }}>{d.client.name} (no live engagement)</div>}
                  {d.engagements.map((g) => (
                    <div style={{ fontWeight: 600 }} key={g.id}><Link href={`/engagements/${g.code}`} target="_blank">{g.code}</Link> {g.client} – {g.title}</div>
                  ))}
                  {d.engagements.length > 0 && (
                    <div style={{ marginTop: 6 }}>
                      {open || k.status === "disqualified"
                        ? <span className="chip s-blocked"><Icon name="lock" size={14} />{k.status === "disqualified" ? "Disqualified" : "Blocked — 1 conflict"}</span>
                        : <Chip chip={CONFLICT_CHIP[k.status]} />}
                    </div>
                  )}
                </>
              )}
            </div>
            <div>
              <div className="small muted">Source</div>
              <div style={{ fontWeight: 600 }}>{k.source === "holding" ? "Holding detected" : "Answer"}</div>
            </div>
            {d.holding && (
              <div style={{ padding: 12, borderRadius: 6, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
                <div className="small muted" style={{ marginBottom: 8 }}>Matched holding</div>
                <div className="dl" style={{ gap: "10px 16px" }}>
                  <div><div className="k">Company</div><div className="v">{d.holding.company}</div></div>
                  <div><div className="k">ISIN</div><div className="v mono">{d.holding.isin}</div></div>
                  <div><div className="k">Quantity</div><div className="v">{fmtQty(d.holding.quantity)}</div></div>
                  <div><div className="k">Holder</div><div className="v">{HOLDER_LABEL[d.holding.holder]}</div></div>
                </div>
              </div>
            )}
            {d.question && (
              <div style={{ padding: 12, borderRadius: 6, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
                <div className="small muted">Question {d.question.code} · {d.question.section}</div>
                <p style={{ marginTop: 4 }}>{d.question.text}</p>
                <p style={{ marginTop: 8 }}>
                  <b>Answer: {ANSWER[String(d.question.answer)] ?? String(d.question.answer ?? "—")}.</b>{" "}
                  {d.question.details ? String(d.question.details) : null}
                </p>
              </div>
            )}
            <div>
              <div className="small muted">Date detected</div>
              <div style={{ fontWeight: 600 }}>{when(k.opened_on)}</div>
            </div>
            {d.declaration && (
              <Link href={`/declarations/${d.declaration.id}`} target="_blank" style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                <Icon name="file" size={16} />
                {prospect ? `Prospect declaration snapshot · ${fmtDate(d.declaration.submitted_at)}`
                  : `Declaration snapshot · ${d.declaration.engagement ?? (d.declaration.kind === "change" ? "Update" : "Annual")} · v${d.declaration.version_no}`}
              </Link>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="tl-h">
          <div className="card-h" style={{ marginBottom: 18 }}>
            <h2 id="tl-h">History</h2>
            <span className="small muted" style={{ display: "flex", gap: 6, alignItems: "center" }}><Icon name="lock" size={14} />Append-only</span>
          </div>
          <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {timeline.map((t, i) => {
              const look = EVENT_LOOK[t.look] ?? EVENT_LOOK.notified;
              return (
                <li key={t.key} style={{ position: "relative", display: "flex", gap: 14, paddingBottom: 22 }}>
                  {i < timeline.length - 1 && <div style={{ position: "absolute", left: 15, top: 34, bottom: -6, width: 2, background: "#E2E8F0" }} />}
                  <span style={{ width: 32, height: 32, borderRadius: "50%", background: look.bg, color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", flex: "none", position: "relative" }}>
                    <Icon name={look.icon} size={16} />
                  </span>
                  <div className="grow">
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <span style={{ fontWeight: 600 }}>{t.title ?? look.title}</span>
                      <span className="small muted" style={{ whiteSpace: "nowrap" }}>{when(t.at)}</span>
                    </div>
                    <div className="small muted">{t.by}</div>
                    {t.notes && <p style={{ marginTop: 6 }}>{t.notes}</p>}
                    {t.safeguards && t.safeguards.length > 0 && (
                      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{t.safeguards.map((s) => <li key={s}>{s}</li>)}</ul>
                    )}
                    {t.proof && links.get(t.proof) && (
                      <a href={links.get(t.proof)} target="_blank" rel="noopener" style={{ display: "inline-flex", gap: 6, alignItems: "center", marginTop: 6 }}>
                        <Icon name="file" size={16} />View proof
                      </a>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
          <p className="small muted" style={{ borderTop: "1px solid #EEF1F5", paddingTop: 12 }}>Entries cannot be edited or deleted.</p>
        </section>

        <DecisionPanel {...decision} />
      </div>
    </>
  );
}
