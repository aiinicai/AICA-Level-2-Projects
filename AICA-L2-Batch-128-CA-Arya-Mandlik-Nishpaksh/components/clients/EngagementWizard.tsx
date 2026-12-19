"use client";

import { Fragment, useEffect, useMemo, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import {
  createEngagementAction, section144Check, teamCandidates, type Candidate,
} from "@/app/(app)/(clients-engagements)/engagements/actions";
import type { Section144Hit } from "@/lib/data/engagements";
import { defaultEngagementRole, periodDates, ROLE_LABEL } from "@/lib/rules/engagements";
import { initials } from "@/lib/rules/roles";

export interface WizardClient { id: string; name: string; is_listed: boolean; is_pie: boolean }
export interface WizardType { id: number; name: string; is_prohibited_nas_for_audit_clients: boolean }
export interface WizardPartner { id: string; full_name: string }

interface Props {
  me: { id: string; firm_role: string; full_name: string; is_risk_partner: boolean };
  clients: WizardClient[];
  types: WizardType[];
  partners: WizardPartner[];
  periods: string[];
  fyStartMonth: number;
  initialClient: string | null;
}

const STEPS = ["Client", "Type & period", "Engagement Partner", "Team", "EQCR", "Review"];
const ANNUAL_LABEL: Record<string, string> = { cleared: "annual cleared", pending: "annual pending", overdue: "annual overdue", not_requested: "annual not requested yet" };

/** Create engagement wizard (design S16): six steps, Section 144 check, team picker with greyed-out people. */
export function EngagementWizard({ me, clients, types, partners, periods, fyStartMonth, initialClient }: Props) {
  const router = useRouter();
  const isManager = me.firm_role === "manager";
  const [step, setStep] = useState(initialClient ? 1 : 0);
  const [clientId, setClientId] = useState(initialClient ?? "");
  const [typeId, setTypeId] = useState<number | "">("");
  const [period, setPeriod] = useState(periods[0]);
  const [title, setTitle] = useState("");
  const [ep, setEp] = useState(me.firm_role === "partner" ? me.id : "");
  const [startYear, setStartYear] = useState<string>(periods[0].slice(3, 7));
  const [cands, setCands] = useState<Candidate[]>([]);
  const [team, setTeam] = useState<Record<string, string>>({}); // user_id → role
  const [eqcr, setEqcr] = useState("");
  const [search, setSearch] = useState("");
  const [desig, setDesig] = useState("");
  const [override, setOverride] = useState("");
  const [s144, setS144] = useState<Section144Hit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const client = clients.find((c) => c.id === clientId);
  const type = types.find((t) => t.id === typeId);
  const epName = partners.find((p) => p.id === ep)?.full_name;

  useEffect(() => {
    if (!clientId || !typeId) { setS144([]); return; }
    section144Check(clientId, Number(typeId), period).then(setS144);
  }, [clientId, typeId, period]);

  useEffect(() => {
    if (!clientId) return;
    teamCandidates(clientId).then(setCands);
    setTeam({}); setEqcr("");
  }, [clientId]);

  const byId = useMemo(() => new Map(cands.map((c) => [c.user_id, c])), [cands]);
  const fixed = [ep, isManager ? me.id : null].filter(Boolean) as string[];
  const blockedChosen = [...Object.keys(team), eqcr].filter((id) => id && byId.get(id)?.block_reason);
  const needsOverride = (s144.length > 0) || blockedChosen.length > 0;
  const overrideOk = override.trim().length >= 20;

  const canNext = [
    Boolean(clientId),
    Boolean(typeId) && (s144.length === 0 || (me.is_risk_partner && overrideOk)),
    Boolean(ep),
    blockedChosen.length === 0 || (me.is_risk_partner && overrideOk),
    !client?.is_pie || Boolean(eqcr),
    true,
  ][step];

  const pickable = cands.filter((c) => c.firm_role !== "partner" && !fixed.includes(c.user_id));
  const designations = [...new Set(pickable.map((c) => c.designation).filter((d): d is string => Boolean(d)))].sort();
  const visible = pickable.filter((c) => (!desig || c.designation === desig)
    && (!search.trim() || `${c.full_name} ${c.designation}`.toLowerCase().includes(search.trim().toLowerCase())));
  const eqcrChoices = cands.filter((c) => c.firm_role === "partner" && c.is_eqcr_eligible && c.user_id !== ep && !team[c.user_id]);

  function create() {
    if (!client || !type) return;
    setError(null);
    start(async () => {
      const r = await createEngagementAction({
        client_id: client.id, type_id: type.id, period, title: title.trim() || type.name, engagement_partner_id: ep,
        partner_start_year: startYear ? Number(startYear) : null,
        team: Object.entries(team).map(([user_id, role]) => ({ user_id, role })), eqcr_id: eqcr || null,
        override_reason: needsOverride && me.is_risk_partner ? override.trim() : null,
      });
      if (!r.ok) { setError(r.error); return; }
      const n = Object.keys(team).length + fixed.length + (eqcr ? 1 : 0);
      router.push(`/engagements/${r.data}?msg=${encodeURIComponent(`${r.data} created. Declaration requests sent to ${n} ${n === 1 ? "person" : "people"}.`)}`);
    });
  }

  const overrideField = me.is_risk_partner && needsOverride && (
    <div className="field">
      <label htmlFor="ovr">Risk Partner override reason <span className="req">*</span></label>
      <textarea id="ovr" className="textarea" value={override} onChange={(e) => setOverride(e.target.value)}
        placeholder="Why the override is justified (at least 20 characters). It is recorded in the overrides register and the audit log." />
      <span className="small muted">{override.trim().length} / 20 characters minimum</span>
    </div>
  );

  return (
    <>
      <section className="card" style={{ padding: "20px 24px" }}>
        <nav className="stepper" aria-label="Wizard steps">
          {STEPS.map((s, i) => (
            <Fragment key={s}>
              {i > 0 && <span className="step-line" aria-hidden="true" />}
              <span className={`step ${i < step ? "done" : i === step ? "cur" : ""}`} aria-current={i === step ? "step" : undefined}>
                <span className="dot">{i < step ? <Icon name="check" size={14} /> : i + 1}</span>{s}
              </span>
            </Fragment>
          ))}
        </nav>
      </section>

      <div className="wizard">
        <aside className="card" aria-label="Choices so far" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <h3>So far</h3>
          {client && <div><div className="small muted">Client</div><div style={{ fontWeight: 600 }}>{[client.name, client.is_listed && "Listed", client.is_pie && "PIE"].filter(Boolean).join(" · ")}</div></div>}
          {type && step > 1 && <div><div className="small muted">Type &amp; period</div><div style={{ fontWeight: 600 }}>{title.trim() || type.name} · {period}</div></div>}
          {epName && step > 2 && <div><div className="small muted">Engagement Partner</div><div style={{ fontWeight: 600 }}>{epName}{isManager && " · will be notified"}</div></div>}
          {step > 3 && <div><div className="small muted">Team</div><div style={{ fontWeight: 600 }}>{Object.keys(team).length + fixed.length} people</div></div>}
          {step > 4 && <div><div className="small muted">EQCR</div><div style={{ fontWeight: 600 }}>{eqcr ? byId.get(eqcr)?.full_name : "None"}</div></div>}
          {!client && <p className="small muted">Your choices appear here as you go.</p>}
          {isManager && (
            <div className="small muted" style={{ display: "flex", gap: 6, alignItems: "flex-start", paddingTop: 12, borderTop: "1px solid #EEF1F5" }}>
              <Icon name="info" size={16} /><span>As a Manager you must name an Engagement Partner. The partner will be notified.</span>
            </div>
          )}
        </aside>

        <section className="card" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {step === 0 && (
            <>
              <h2>Client</h2>
              <div className="field">
                <label htmlFor="wc">Client <span className="req">*</span></label>
                <select id="wc" className="select" value={clientId} onChange={(e) => setClientId(e.target.value)}>
                  <option value="">Choose a client</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.name}{c.is_pie ? " · PIE" : ""}</option>)}
                </select>
                <span className="small muted">Only active clients are listed. Convert a prospect first to engage it.</span>
              </div>
              {client?.is_pie && <div className="banner info" style={{ padding: "12px 14px" }}><Icon name="info" size={18} /><span className="small"><b>Public interest entity.</b> An EQCR is mandatory and must be cleared before the engagement can be activated.</span></div>}
            </>
          )}

          {step === 1 && (
            <>
              <h2>Type &amp; period</h2>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
                <div className="field">
                  <label htmlFor="wt">Engagement type <span className="req">*</span></label>
                  <select id="wt" className={`select${s144.length ? " invalid" : ""}`} value={typeId} aria-invalid={s144.length > 0 || undefined}
                    aria-describedby={s144.length ? "wt-err" : undefined} onChange={(e) => setTypeId(e.target.value ? Number(e.target.value) : "")}>
                    <option value="">Choose a type</option>
                    {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="wfy">Financial year <span className="req">*</span></label>
                  <select id="wfy" className="select" value={period} onChange={(e) => { setPeriod(e.target.value); setStartYear(e.target.value.slice(3, 7)); }}>
                    {periods.map((p) => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
              </div>
              {s144.length > 0 && type && (
                <div id="wt-err" className="err" role="alert">
                  <Icon name="ban" size={18} />
                  <div>
                    <div style={{ fontWeight: 600 }}>
                      {type.is_prohibited_nas_for_audit_clients
                        ? `Blocked under Section 144: the group has an active ${s144[0].type_name} for ${period}.`
                        : `Blocked under Section 144: the group already receives ${s144[0].type_name} for ${period}.`}
                    </div>
                    <p className="small" style={{ marginTop: 2 }}>
                      {s144.map((h) => `${h.code} ${h.client_name} – ${h.type_name}`).join("; ")}.{" "}
                      {type.is_prohibited_nas_for_audit_clients
                        ? `${type.name} cannot be provided to an audit client or its group.`
                        : "The firm cannot audit a company to which it provides a prohibited service in the same period."}{" "}
                      {me.is_risk_partner ? "As Risk Partner you may override with a recorded reason." : "Choose another type, or ask the Risk Partner about an override."}
                    </p>
                  </div>
                </div>
              )}
              {s144.length > 0 && overrideField}
              <div className="field">
                <label htmlFor="wtt">Title</label>
                <input id="wtt" className="input" type="text" value={title} placeholder={type ? `${type.name} (or e.g. "${type.name} Q3")` : "e.g. Limited Review Q3"}
                  onChange={(e) => setTitle(e.target.value)} />
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
                <div className="field"><label htmlFor="wps">Period from</label><input id="wps" className="input ro" readOnly value={periodDates(period, fyStartMonth).from} /></div>
                <div className="field"><label htmlFor="wpe">Period to</label><input id="wpe" className="input ro" readOnly value={periodDates(period, fyStartMonth).to} /></div>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <h2>Engagement Partner</h2>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
                <div className="field">
                  <label htmlFor="wep">Engagement Partner <span className="req">*</span></label>
                  <select id="wep" className="select" value={ep} onChange={(e) => { setEp(e.target.value); if (eqcr === e.target.value) setEqcr(""); }}>
                    <option value="">Choose a partner</option>
                    {partners.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
                  </select>
                  {isManager && <span className="small muted">The partner is emailed straight away and can accept or reject the engagement.</span>}
                </div>
                <div className="field">
                  <label htmlFor="wsy">Partner start year</label>
                  <input id="wsy" className="input" type="number" min={1990} max={2100} value={startYear} onChange={(e) => setStartYear(e.target.value)} />
                  <span className="small muted">First financial year this partner signed for the client (for rotation).</span>
                </div>
              </div>
              {ep && byId.get(ep)?.block_reason && (
                <div className="err" role="alert"><Icon name="lock" size={18} /><div><b>{epName}: {byId.get(ep)?.block_reason}.</b> <span className="small">The partner can still be named, but will not be cleared until the conflict is decided.</span></div></div>
              )}
            </>
          )}

          {step === 3 && (
            <>
              <div className="card-h">
                <h2>Team</h2>
                <span className="small muted">{isManager ? "Engagement Partner and Manager are already on the team" : "The Engagement Partner is already on the team"}</span>
              </div>
              <div className="split-3-2" style={{ gap: 20 }}>
                <div className="picker">
                  <div style={{ padding: 12, borderBottom: "1px solid #E2E8F0", display: "flex", gap: 8 }}>
                    <div style={{ position: "relative", flex: 1 }}>
                      <label className="sr-only" htmlFor="tp">Search people</label>
                      <span style={{ position: "absolute", left: 12, top: 11, color: "#5B6B7F" }}><Icon name="search" size={16} /></span>
                      <input id="tp" className="input" type="search" placeholder="Search by name…" value={search}
                        onChange={(e) => setSearch(e.target.value)} style={{ paddingLeft: 34 }} />
                    </div>
                    <label className="sr-only" htmlFor="tpd">Designation</label>
                    <select id="tpd" className="select" value={desig} onChange={(e) => setDesig(e.target.value)} style={{ width: 190 }}>
                      <option value="">All designations</option>
                      {designations.map((d) => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </div>
                  <div className="picker-list">
                    {visible.map((c) => {
                      const blocked = Boolean(c.block_reason);
                      const checked = Boolean(team[c.user_id]);
                      const canPick = !blocked || me.is_risk_partner;
                      const toggle = (on: boolean) => {
                        const next = { ...team };
                        if (on) next[c.user_id] = defaultEngagementRole(c.firm_role, c.designation); else delete next[c.user_id];
                        setTeam(next);
                      };
                      return blocked ? (
                        <label key={c.user_id} className="list-row" style={{ padding: "12px 16px", background: "#F8FAFC", color: "#5B6B7F", cursor: canPick ? "pointer" : "not-allowed" }} aria-disabled={!canPick}>
                          <input type="checkbox" disabled={!canPick} checked={checked} onChange={(e) => toggle(e.target.checked)}
                            aria-label={canPick ? `Override and add ${c.full_name}` : `${c.full_name} cannot be selected`} style={{ width: 18, height: 18 }} />
                          <span className="avatar soft" style={{ opacity: 0.6 }}>{initials(c.full_name)}</span>
                          <div className="grow">
                            <div style={{ fontWeight: 500 }}>{c.full_name}</div>
                            <div className="small">{c.designation}</div>
                            <div className="small" style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 4, color: "#2F3B4C" }}>
                              <Icon name="lock" size={14} /><b>{c.block_reason}</b> · {me.is_risk_partner ? "You can override as Risk Partner." : "Only the Risk Partner can override."}
                            </div>
                          </div>
                          <span className="chip s-blocked"><Icon name="lock" size={14} />Blocked</span>
                        </label>
                      ) : (
                        <label key={c.user_id} className="list-row" style={{ padding: "12px 16px", cursor: "pointer" }}>
                          <input type="checkbox" checked={checked} onChange={(e) => toggle(e.target.checked)} style={{ width: 18, height: 18, accentColor: "#1F3A5F" }} />
                          <span className="avatar soft">{initials(c.full_name)}</span>
                          <div className="grow">
                            <div style={{ fontWeight: 500 }}>{c.full_name}</div>
                            <div className="small muted">{c.designation} · {ANNUAL_LABEL[c.annual_status] ?? c.annual_status}</div>
                          </div>
                          {c.annual_status === "cleared" ? <span className="chip s-cleared"><Icon name="check-circle" size={14} />Cleared</span>
                            : c.annual_status === "overdue" ? <span className="chip s-overdue"><Icon name="clock" size={14} />Overdue</span>
                            : c.annual_status === "pending" ? <span className="chip s-pending"><Icon name="clock" size={14} />Pending</span> : null}
                        </label>
                      );
                    })}
                    {visible.length === 0 && <div className="empty">Nobody matches{search ? ` “${search}”` : ""}{desig ? ` in ${desig}` : ""}.</div>}
                  </div>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  <h3>Selected · {Object.keys(team).length + fixed.length}</h3>
                  <div style={{ border: "1px solid #E2E8F0", borderRadius: 8 }}>
                    {fixed.map((id, i) => (
                      <div key={id} className="list-row" style={{ padding: "10px 14px" }}>
                        <div className="cell"><span className="avatar soft">{initials(byId.get(id)?.full_name ?? me.full_name)}</span>
                          <div className="cell-col"><span style={{ fontWeight: 500 }}>{byId.get(id)?.full_name ?? me.full_name}</span>
                            <span className="small muted">{i === 0 ? "Engagement Partner" : "Manager"}</span></div></div>
                      </div>
                    ))}
                    {Object.entries(team).map(([id, role]) => (
                      <div key={id} className="list-row" style={{ padding: "10px 14px" }}>
                        <div className="cell grow"><span className="avatar soft">{initials(byId.get(id)?.full_name ?? "?")}</span>
                          <div className="cell-col"><span style={{ fontWeight: 500 }}>{byId.get(id)?.full_name}</span>
                            <select aria-label={`Role of ${byId.get(id)?.full_name}`} className="select" style={{ height: 30, width: 130, fontSize: 12, marginTop: 2 }}
                              value={role} onChange={(e) => setTeam({ ...team, [id]: e.target.value })}>
                              <option value="manager">Manager</option><option value="senior">Senior</option><option value="article">Article</option>
                            </select></div></div>
                        <button className="ib" type="button" aria-label={`Remove ${byId.get(id)?.full_name}`} title={`Remove ${byId.get(id)?.full_name}`}
                          onClick={() => { const n = { ...team }; delete n[id]; setTeam(n); }}><Icon name="x" size={16} /></button>
                      </div>
                    ))}
                  </div>
                  <p className="small muted">Each person gets an engagement declaration request when you finish.</p>
                </div>
              </div>
              {blockedChosen.length > 0 && overrideField}
            </>
          )}

          {step === 4 && (
            <>
              <div className="card-h">
                <h2>Engagement Quality Control Reviewer (EQCR)</h2>
                <span className="small muted">{client?.is_pie ? "Mandatory: this client is a public interest entity" : "Optional for this client"}</span>
              </div>
              <div className="picker">
                {!client?.is_pie && (
                  <label className="list-row" style={{ padding: "12px 16px", cursor: "pointer" }}>
                    <input type="radio" name="eqcr" checked={!eqcr} onChange={() => setEqcr("")} style={{ width: 18, height: 18, accentColor: "#1F3A5F" }} />
                    <div className="grow"><div style={{ fontWeight: 500 }}>No EQCR</div><div className="small muted">Not required for a non-PIE client</div></div>
                  </label>
                )}
                {eqcrChoices.map((c) => {
                  const blocked = Boolean(c.block_reason) && !me.is_risk_partner;
                  return (
                    <label key={c.user_id} className="list-row" style={{ padding: "12px 16px", cursor: blocked ? "not-allowed" : "pointer", background: c.block_reason ? "#F8FAFC" : undefined }}>
                      <input type="radio" name="eqcr" disabled={blocked} checked={eqcr === c.user_id} onChange={() => setEqcr(c.user_id)} style={{ width: 18, height: 18, accentColor: "#1F3A5F" }} />
                      <span className="avatar soft">{initials(c.full_name)}</span>
                      <div className="grow">
                        <div style={{ fontWeight: 500 }}>{c.full_name}</div>
                        <div className="small muted">Partner · EQCR-eligible</div>
                        {c.block_reason && <div className="small" style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 4, color: "#2F3B4C" }}><Icon name="lock" size={14} /><b>{c.block_reason}</b></div>}
                      </div>
                      {c.block_reason && <span className="chip s-blocked"><Icon name="lock" size={14} />Blocked</span>}
                    </label>
                  );
                })}
                {eqcrChoices.length === 0 && <div className="empty">No EQCR-eligible partner is free for this engagement. The Admin marks partners EQCR-eligible.</div>}
              </div>
              <p className="small muted" style={{ display: "flex", gap: 6, alignItems: "center" }}><Icon name="info" size={14} />The EQCR cannot also be on the engagement team. They get their own engagement declaration request.</p>
              {eqcr && byId.get(eqcr)?.block_reason && overrideField}
            </>
          )}

          {step === 5 && client && type && (
            <>
              <h2>Review</h2>
              <div className="dl">
                <div><div className="k">Client</div><div className="v">{client.name}{client.is_pie && " · PIE"}</div></div>
                <div><div className="k">Engagement</div><div className="v">{title.trim() || type.name} · {period}</div></div>
                <div><div className="k">Period</div><div className="v">{periodDates(period, fyStartMonth).from} – {periodDates(period, fyStartMonth).to}</div></div>
                <div><div className="k">Engagement Partner</div><div className="v">{epName}{isManager && " (will be asked to accept)"}</div></div>
                <div><div className="k">Team</div><div className="v">{[...fixed.map((id, i) => `${byId.get(id)?.full_name ?? me.full_name} (${i === 0 ? "EP" : "Manager"})`),
                  ...Object.entries(team).map(([id, r]) => `${byId.get(id)?.full_name} (${ROLE_LABEL[r]})`)].join(", ")}</div></div>
                <div><div className="k">EQCR</div><div className="v">{eqcr ? byId.get(eqcr)?.full_name : "None"}</div></div>
              </div>
              <div className="banner info" style={{ padding: "12px 14px" }}>
                <Icon name="info" size={18} />
                <span className="small">The engagement is saved as a <b>draft</b>. Everyone on it gets an engagement declaration request (due in 3 days).
                  {client.is_pie ? " It can be activated once the EQCR is cleared." : " Activate it from the engagement page."}
                  {needsOverride && " Your override and its reason are recorded."}</span>
              </div>
            </>
          )}

          {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}

          <div style={{ display: "flex", justifyContent: "space-between", paddingTop: 16, borderTop: "1px solid #EEF1F5" }}>
            <button className="btn btn-secondary" type="button" disabled={step === 0} onClick={() => { setError(null); setStep(step - 1); }}>
              <Icon name="arrow-left" size={16} />Back
            </button>
            {step < 5 ? (
              <button className="btn btn-primary" type="button" disabled={!canNext} onClick={() => setStep(step + 1)}>Next<Icon name="arrow-right" size={16} /></button>
            ) : (
              <button className="btn btn-primary" type="button" disabled={pending} onClick={create}>
                <Icon name="check" size={16} />{pending ? "Creating…" : "Create engagement"}
              </button>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
