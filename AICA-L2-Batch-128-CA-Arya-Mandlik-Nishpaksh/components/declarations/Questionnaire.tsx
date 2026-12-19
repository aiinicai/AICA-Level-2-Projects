"use client";

import { Fragment, useMemo, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon, type IconName } from "@/components/icons";
import { Crumbs } from "@/components/ui/Chip";
import { saveDraftAction, submitDeclarationAction } from "@/app/(app)/my/actions";
import {
  canSubmit, cleanAnswers, clientKey, groupWording, isTriggered, isVisible, progress, questionCount, sectionState, sections,
  type Answers, type Question, type Section, type SectionState,
} from "@/lib/rules/questionnaire";
import { KIND_LABEL, KIND_TITLE, daysUntil, dueText, type RequestKind } from "@/lib/rules/declarations";

export interface QuestionnaireProps {
  requestId: string;
  userId: string;
  kind: RequestKind;
  fy: string;
  dueOn: string | null;
  status: string;
  versionNo: number;
  questions: Question[];
  initial: Answers;
  lastSubmittedAt: string | null;
  clarifications: { conflict_id: string; question_code: string | null; question_text: string | null; source: string; by: string; at: string; text: string }[];
  recheckReason: string | null;
  annualSubmitted: boolean;
  annualRequestId: string | null;
  personal: { name: string; designation: string; office: string; email: string; role: string; fy: string } | null;
  holdings: { holder: string; company: string; isin: string; quantity: number; as_of: string }[];
  clients: { id: string; name: string }[];
  engagement: { code: string; title: string; ep: string } | null;
  group: { id: string; name: string; is_listed: boolean; is_pie: boolean; relation: string | null; is_client: boolean }[];
  heldCount: number;
  groupMatches: number;
}

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const fmt = (d: string | null) => (d ? DATE.format(new Date(d)) : "—");
const HOLDER: Record<string, string> = { self: "Self", spouse: "Spouse", dependant: "Dependant" };
const SEG: { v: string; label: string }[] = [{ v: "yes", label: "Yes" }, { v: "no", label: "No" }, { v: "na", label: "Not applicable" }];

const STATE_ICON: Record<SectionState | "flagged", { icon: IconName; color: string; label: string }> = {
  complete: { icon: "check-circle", color: "#116A3A", label: "Complete" },
  in_progress: { icon: "half-circle", color: "#1D63D8", label: "In progress" },
  not_started: { icon: "circle", color: "#94A3B8", label: "Not started" },
  locked: { icon: "lock", color: "#5B6B7F", label: "Locked until all sections are complete" },
  flagged: { icon: "help", color: "#5B3BA8", label: "Clarification requested" },
};

const isUndertakingSection = (s: Section) => s.questions.length > 0 && s.questions.every((q) => q.type === "undertaking" || q.type === "affirmation");

export function Questionnaire(p: QuestionnaireProps) {
  const router = useRouter();
  const [answers, setAnswers] = useState<Answers>(p.initial);
  const [reply, setReply] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [uploading, setUploading] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const needsClient = p.kind !== "engagement";
  const groupNames = p.group.map((g) => g.name);
  const all = useMemo(
    () => sections(p.questions, p.personal !== null).map((s) => ({
      ...s, questions: s.questions.map((q) => ({ ...q, text: groupWording(q.text, groupNames) })),
    })),
    [p.questions, p.personal], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const flaggedCodes = new Set(p.clarifications.map((c) => c.question_code).filter(Boolean) as string[]);
  const flaggedSection = (s: Section) => s.questions.some((q) => flaggedCodes.has(q.code));
  const clarifying = p.clarifications.length > 0;
  const resubmit = clarifying || (p.kind === "engagement" && p.status === "submitted");
  const blockedByAnnual = p.kind === "engagement" && !p.annualSubmitted;

  const state = (s: Section) => sectionState(s, answers, needsClient, all);
  const firstOpen = all.find((s) => !isUndertakingSection(s) && state(s) !== "complete") ?? all[0];
  const [open, setOpen] = useState<Set<number>>(() => new Set([
    all[0]?.no, firstOpen?.no,
    ...all.filter((s) => s.questions.some((q) => q.type === "holdings_table")).map((s) => s.no),
    ...all.filter(flaggedSection).map((s) => s.no),
  ].filter((n) => n !== undefined) as number[]));
  const [active, setActive] = useState<number>(all.find(flaggedSection)?.no ?? firstOpen?.no ?? 1);

  const prog = progress(all, answers, needsClient);
  const ready = canSubmit(all, answers, needsClient) && (!clarifying || reply.trim().length >= 5) && !blockedByAnnual;
  const undertaking = all.find(isUndertakingSection);
  const undertakingLocked = undertaking ? state(undertaking) === "locked" : false;

  const set = (code: string, v: unknown) => { setSaved(null); setAnswers((a) => ({ ...a, [code]: v })); };
  const goTo = (no: number) => {
    setOpen((o) => new Set(o).add(no));
    setActive(no);
    requestAnimationFrame(() => document.getElementById(`sec-${no}`)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  const saveDraft = () => start(async () => {
    setError(null);
    const r = await saveDraftAction(p.requestId, answers);
    if (!r.ok) setError(r.error);
    else setSaved(`Draft saved at ${new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}`);
  });
  const submit = () => start(async () => {
    setError(null);
    const r = await submitDeclarationAction(p.requestId, cleanAnswers(p.questions, answers), clarifying ? reply.trim() : null);
    if (!r.ok) { setError(r.error); return; }
    const d = r.data;
    const msg = d.conflicts_opened > 0
      ? `Declaration submitted. ${d.conflicts_opened} answer${d.conflicts_opened === 1 ? " was" : "s were"} raised for review.`
      : clarifying ? "Declaration resubmitted. The reviewer has been told." : d.has_conflict
        ? "Declaration submitted. It is with the reviewer." : "Declaration submitted.";
    router.replace(`/my/declarations?msg=${encodeURIComponent(msg)}`);
  });

  const onFile = async (code: string, f: File | undefined) => {
    if (!f) return;
    setUploading(code);
    const r = await (await import("@/lib/supabase/client")).uploadEvidence(p.userId, "declaration", f);
    setUploading(null);
    if ("error" in r) setError(r.error); else set(code, r.path);
  };

  const title = p.kind === "engagement" && p.engagement ? `${KIND_TITLE.engagement} — ${p.engagement.code}` : KIND_TITLE[p.kind];
  const crumb = p.kind === "engagement" ? p.engagement?.code ?? "Engagement" : `${KIND_LABEL[p.kind]} ${p.fy}`;
  const days = p.dueOn ? daysUntil(p.dueOn) : null;
  const submitLabel = resubmit ? "Update & resubmit" : "Submit declaration";

  // Group consecutive collapsed sections into one card, as drawn.
  const blocks: ({ type: "open"; s: Section } | { type: "collapsed"; list: Section[] })[] = [];
  for (const s of all) {
    if (isUndertakingSection(s)) continue;
    if (open.has(s.no)) blocks.push({ type: "open", s });
    else {
      const last = blocks.at(-1);
      if (last?.type === "collapsed") last.list.push(s); else blocks.push({ type: "collapsed", list: [s] });
    }
  }

  const renderQuestion = (q: Question, s: Section) => {
    const children = s.questions.filter((c) => c.parent_code === q.code);
    const visibleChildren = children.filter((c) => isVisible(c, answers));
    const flagged = flaggedCodes.has(q.code);
    const clar = p.clarifications.find((c) => c.question_code === q.code);
    const triggered = isTriggered(q, answers);
    const id = `q-${q.code.replace(/\./g, "-")}`;
    const longs = visibleChildren.filter((c) => c.type === "long_text" || c.type === "short_text");
    const smalls = visibleChildren.filter((c) => c.type === "dropdown" || c.type === "file_upload");
    const showClient = needsClient && triggered;
    const hasReveal = longs.length + smalls.length > 0 || showClient || triggered || (flagged && clarifying);
    return (
      <div key={q.code} className="q" id={flagged ? "q-flag" : undefined}
        style={flagged ? { border: "2px solid #5B3BA8", borderRadius: 8, padding: 18, margin: "8px 0", background: "#FBF9FE" } : undefined}>
        {flagged && clar && (
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <span className="chip s-clarification"><Icon name="help" size={14} />Flagged by {clar.by}</span>
          </div>
        )}
        <div id={id} className="qtext">{q.code} {q.text}</div>
        {q.type === "yes_no_na" && (
          <div className="seg" role="group" aria-labelledby={id}>
            {SEG.map((o) => (
              <button key={o.v} type="button" aria-pressed={answers[q.code] === o.v} onClick={() => set(q.code, o.v)}>{o.label}</button>
            ))}
          </div>
        )}
        {(q.type === "short_text" || q.type === "long_text") && (
          <div className="field">
            <label className="sr-only" htmlFor={`${id}-t`}>{q.text}</label>
            <textarea id={`${id}-t`} className="textarea" value={String(answers[q.code] ?? "")} onChange={(e) => set(q.code, e.target.value)} />
          </div>
        )}
        {q.type === "date" && (
          <div className="field" style={{ maxWidth: 280 }}>
            <label htmlFor={`${id}-d`}>{q.help_text ?? "Date"} {q.is_required && <span className="req">*</span>}</label>
            <input id={`${id}-d`} className="input" type="date" value={String(answers[q.code] ?? "")} max={new Date().toISOString().slice(0, 10)}
              onChange={(e) => set(q.code, e.target.value)} aria-required={q.is_required} />
          </div>
        )}
        {q.type === "dropdown" && (
          <div className="field" style={{ maxWidth: 360 }}>
            <select className="select" aria-labelledby={id} value={String(answers[q.code] ?? "")} onChange={(e) => set(q.code, e.target.value)}>
              <option value="">Select</option>
              {(q.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
        )}
        {q.type === "yes_no_na" && q.help_text && <p className="small muted">{q.help_text}</p>}
        {hasReveal && (longs.length + smalls.length > 0 || showClient || triggered || flagged) && (
          <div className="reveal" style={flagged ? { marginLeft: 0, background: "#fff" } : undefined}>
            {longs.map((c) => (
              <div className="field" key={c.code}>
                <label htmlFor={`f-${c.code}`}>{c.text} {c.is_required && <span className="req">*</span>}</label>
                <textarea id={`f-${c.code}`} className="textarea" aria-required={c.is_required} style={flagged ? { height: 80 } : undefined}
                  placeholder="Name the client, the nature of the interest or relationship, who it concerns and since when."
                  value={String(answers[c.code] ?? "")} onChange={(e) => set(c.code, e.target.value)} />
                {c.help_text && !flagged && <span className="small muted">{c.help_text}</span>}
              </div>
            ))}
            {flagged && clar && (
              <div className="field">
                <label htmlFor="reply">Your reply to the partner <span className="req">*</span></label>
                <textarea id="reply" className="textarea" style={{ height: 80 }} value={reply} onChange={(e) => setReply(e.target.value)}
                  placeholder="Answer the reviewer's question in full." aria-required="true" />
              </div>
            )}
            {(smalls.length > 0 || showClient) && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
                {showClient && (
                  <div className="field">
                    <label htmlFor={`c-${q.code}`}>Client concerned <span className="req">*</span></label>
                    <select id={`c-${q.code}`} className="select" value={String(answers[clientKey(q.code)] ?? "")}
                      onChange={(e) => set(clientKey(q.code), e.target.value)} aria-required="true">
                      <option value="">Select client</option>
                      {p.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </div>
                )}
                {smalls.map((c) => c.type === "dropdown" ? (
                  <div className="field" key={c.code}>
                    <label htmlFor={`f-${c.code}`}>{c.text} {c.is_required && <span className="req">*</span>}</label>
                    <select id={`f-${c.code}`} className="select" value={String(answers[c.code] ?? "")} onChange={(e) => set(c.code, e.target.value)}>
                      <option value="">Select holder</option>
                      {(c.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
                    </select>
                  </div>
                ) : (
                  <div className="field" key={c.code}>
                    <label htmlFor={`f-${c.code}`}>{c.text.replace(/ \(optional\)$/, "")} {!c.is_required && <span className="muted" style={{ fontWeight: 400 }}>(optional)</span>}</label>
                    {answers[c.code] ? (
                      <div className="cell" style={{ padding: "8px 12px", border: "1px solid #E2E8F0", borderRadius: 6, height: 40 }}>
                        <Icon name="file" size={16} />
                        <span className="grow small" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {String(answers[c.code]).split("/").pop()?.replace(/^declaration-\d+-/, "")}
                        </span>
                        <button className="ib danger" type="button" aria-label="Remove file" title="Remove file" onClick={() => set(c.code, "")}><Icon name="trash" size={16} /></button>
                      </div>
                    ) : (
                      <>
                        <label className="drop" htmlFor={`f-${c.code}`} style={{ height: 40, padding: "0 12px" }}>
                          <Icon name="paperclip" size={16} /><span className="small">{uploading === c.code ? "Uploading…" : c.help_text ?? "Attach PDF or image, max 10 MB"}</span>
                        </label>
                        <input id={`f-${c.code}`} className="sr-only" type="file" accept="application/pdf,image/png,image/jpeg"
                          onChange={(e) => onFile(c.code, e.target.files?.[0])} />
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
            {triggered && (
              <div className="warnline" role="status">
                <Icon name="alert" size={16} />
                <span><b>This answer will be reviewed by your Engagement Partner / Risk Partner.</b> Submitting it raises a conflict for review; you may be blocked from the related engagement until it is decided.</span>
              </div>
            )}
          </div>
        )}
        {q.code_of_ethics_ref && <div className="ref">{q.code_of_ethics_ref}</div>}
      </div>
    );
  };

  const renderSection = (s: Section, i: number) => {
    const st = state(s);
    const count = questionCount(s, answers, needsClient);
    const nFlagged = s.questions.filter((q) => flaggedCodes.has(q.code)).length;
    const hid = `sh-${s.no}`;
    const card = (
      <section className="card" aria-labelledby={hid} id={`sec-${s.no}`} key={s.no} style={{ scrollMarginTop: 80 }}>
        <div className="card-h" style={{ marginBottom: 8 }}>
          <h2 id={hid}>{s.no}. {s.title}</h2>
          {nFlagged > 0 ? <span className="chip s-clarification"><Icon name="help" size={14} />{nFlagged} question{nFlagged === 1 ? "" : "s"} flagged</span>
            : st === "complete" ? <span className="chip s-cleared"><Icon name="check-circle" size={14} />Complete</span>
              : <span className="small muted">{count.total} question{count.total === 1 ? "" : "s"} · {count.answered} answered</span>}
        </div>
        {s.synthetic && p.personal && (
          <>
            <div className="dl" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))", marginTop: 8 }}>
              <div><div className="k">Name</div><div className="v">{p.personal.name}</div></div>
              <div><div className="k">Designation</div><div className="v">{p.personal.designation}</div></div>
              <div><div className="k">Office</div><div className="v">{p.personal.office}</div></div>
              <div><div className="k">Email</div><div className="v" style={{ overflowWrap: "anywhere" }}>{p.personal.email}</div></div>
              <div><div className="k">Firm role</div><div className="v">{p.personal.role}</div></div>
              <div><div className="k">Financial year</div><div className="v">{p.personal.fy}</div></div>
            </div>
            <p className="small muted" style={{ marginTop: 14 }}>Pre-filled from Microsoft 365. Ask the Admin to correct anything wrong.</p>
          </>
        )}
        {p.kind === "engagement" && i === 0 && (
          p.groupMatches > 0 ? (
            <div className="banner red" style={{ padding: "12px 16px", alignItems: "center" }}>
              <span className="bi" style={{ width: 28, height: 28 }}><Icon name="alert" size={16} /></span>
              <span>{p.groupMatches} of your {p.heldCount} declared holdings match{p.groupMatches === 1 ? "es" : ""} this group&apos;s ISINs. It is reviewed as a conflict.</span>
            </div>
          ) : (
            <div className="banner green" style={{ padding: "12px 16px", alignItems: "center" }}>
              <span className="bi" style={{ width: 28, height: 28 }}><Icon name="check" size={16} /></span>
              <span>Your {p.heldCount} declared holding{p.heldCount === 1 ? " was" : "s were"} checked against the group&apos;s ISINs. No match.</span>
            </div>
          )
        )}
        {s.questions.filter((q) => !q.parent_code).map((q) => q.type === "holdings_table" ? (
          <Fragment key={q.code}>
            <p className="muted" style={{ marginBottom: 14 }}>{q.text} {q.help_text}</p>
            <div style={{ border: "1px solid #E2E8F0", borderRadius: 8, overflow: "hidden" }}>
              <table className="t t-hmini">
                <thead>
                  <tr>
                    <th scope="col" style={{ width: "12%" }}>Holder</th><th scope="col" style={{ width: "28%" }}>Company</th>
                    <th scope="col" style={{ width: "20%" }}>ISIN</th><th scope="col" style={{ width: "12%" }}>Quantity</th>
                    <th scope="col" style={{ width: "14%" }}>As of</th><th scope="col" style={{ width: "14%" }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {p.holdings.length === 0 && <tr><td colSpan={6} className="muted">No listed holdings declared.</td></tr>}
                  {p.holdings.map((h) => (
                    <tr key={h.isin + h.holder}>
                      <td>{HOLDER[h.holder]}</td><td><span style={{ fontWeight: 500 }}>{h.company}</span></td>
                      <td><span className="mono">{h.isin}</span></td><td>{Number(h.quantity).toLocaleString("en-IN")}</td>
                      <td>{fmt(h.as_of)}</td><td><span className="chip s-neutral">Held</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ marginTop: 14 }}>
              <a className="btn btn-secondary btn-sm" href="/my/holdings" target="_blank" rel="noopener"><Icon name="arrow-right" size={16} />Manage in My holdings</a>
            </div>
          </Fragment>
        ) : renderQuestion(q, s))}
      </section>
    );
    return nFlagged > 0 ? <div id="q-flag-wrap" key={s.no}>{card}</div> : card;
  };

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[...(p.kind === "engagement" ? [{ label: "Home", href: "/home" }] : []), { label: "My declarations", href: "/my/declarations" }, { label: crumb }]} />
          <h1>{title}</h1>
          {p.engagement && <p className="pdesc">{p.engagement.title} · Engagement Partner: {p.engagement.ep}</p>}
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", marginTop: 12 }}>
            <span className="tag">{KIND_LABEL[p.kind]}</span>
            <span className="tag">{p.fy}</span>
            <span className="tag">Questionnaire v{p.versionNo}</span>
            {clarifying ? (
              <>
                {p.lastSubmittedAt && <span className="small muted">Submitted {fmt(p.lastSubmittedAt)}</span>}
                <span className="chip s-clarification"><Icon name="help" size={14} />Clarification requested</span>
              </>
            ) : p.status === "submitted" ? (
              <>
                {p.lastSubmittedAt && <span className="small muted">Submitted {fmt(p.lastSubmittedAt)}</span>}
                {p.recheckReason && <span className="chip s-recheck"><Icon name="refresh" size={14} />Re-check required</span>}
              </>
            ) : p.dueOn && (
              <>
                <span className="small muted">Due {fmt(p.dueOn)}</span>
                {days !== null && days < 0 && <span className="chip s-overdue"><Icon name="clock" size={14} />{dueText(p.dueOn)}</span>}
                {days !== null && days >= 0 && <span className="chip s-pending"><Icon name="clock" size={14} />{dueText(p.dueOn)}</span>}
              </>
            )}
          </div>
        </div>
        <div className="actions">
          {clarifying ? (
            <button className="btn btn-primary" type="button" disabled={!ready || pending} onClick={submit}><Icon name="send" size={16} />{submitLabel}</button>
          ) : (
            <>
              <button className="btn btn-secondary" type="button" disabled={pending} onClick={saveDraft}>Save draft</button>
              <a className="btn btn-link" href={p.kind === "engagement" ? "/home" : "/my/declarations"}>Exit</a>
            </>
          )}
        </div>
      </div>

      {(p.kind === "annual" || p.kind === "new_joiner") && p.status === "pending" && (
        <div className="banner slate" role="alert" style={{ padding: "12px 16px", alignItems: "center" }}>
          <span className="bi" style={{ width: 28, height: 28 }}><Icon name="lock" size={16} /></span>
          <span>You are blocked from all engagements until this declaration is submitted.</span>
        </div>
      )}
      {blockedByAnnual && (
        <div className="banner slate" role="alert" style={{ padding: "12px 16px", alignItems: "center" }}>
          <span className="bi" style={{ width: 28, height: 28 }}><Icon name="lock" size={16} /></span>
          <span className="grow">Submit your annual declaration for {p.fy} first. Engagement declarations open once it is submitted.</span>
          {p.annualRequestId && <a className="btn btn-secondary btn-sm" href={`/my/declarations/request/${p.annualRequestId}`}>Open annual declaration</a>}
        </div>
      )}
      {p.recheckReason && !clarifying && (
        <div className="banner info" role="note" style={{ padding: "12px 16px", alignItems: "center" }}>
          <span className="bi" style={{ width: 28, height: 28 }}><Icon name="refresh" size={16} /></span>
          <span>{p.recheckReason} since you last declared. Check your answers and resubmit to confirm your clearance for {p.engagement?.code}.</span>
        </div>
      )}
      {p.clarifications.map((c) => (
        <div className="banner purple" role="alert" key={c.conflict_id}>
          <span className="bi"><Icon name="message" size={18} /></span>
          <div className="grow">
            <div className="bt">Clarification requested by {c.by} · {fmt(c.at)}</div>
            <blockquote style={{ margin: "8px 0 0", padding: "10px 14px", background: "#fff", borderRadius: 6, border: "1px solid #D9CCF4", color: "#2A1A55" }}>“{c.text}”</blockquote>
            <p style={{ marginTop: 8, fontSize: 13 }}>
              Your previous answers are kept. {c.question_code ? `Update question ${c.question_code}, reply to the partner, then resubmit.` : "Reply to the reviewer below, update anything that changed, then resubmit."}
            </p>
          </div>
          {c.question_code && <a className="btn btn-secondary btn-sm" href="#q-flag">Go to question {c.question_code}</a>}
        </div>
      ))}
      {clarifying && !p.clarifications.some((c) => c.question_code) && (
        <section className="card" aria-labelledby="reply-h">
          <div className="card-h" style={{ marginBottom: 8 }}><h2 id="reply-h">Your reply</h2></div>
          <div className="field">
            <label htmlFor="reply">Your reply to the reviewer <span className="req">*</span></label>
            <textarea id="reply" className="textarea" style={{ height: 80 }} value={reply} onChange={(e) => setReply(e.target.value)} aria-required="true" />
          </div>
        </section>
      )}

      <div className="wizard">
        <nav className="card" aria-label="Sections" style={{ padding: "20px 12px", alignSelf: "start", position: "sticky", top: 16 }}>
          <div style={{ padding: "0 12px 14px" }}>
            <div className="lbl" style={{ display: "flex", justifyContent: "space-between" }}>
              <span>Progress</span><span>{prog.done} of {prog.total} sections</span>
            </div>
            <div className="bar green" style={{ marginTop: 8 }}><span style={{ width: `${Math.round((prog.done / Math.max(prog.total, 1)) * 100)}%` }} /></div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {all.map((s) => {
              const ic = STATE_ICON[flaggedSection(s) ? "flagged" : state(s)];
              const cur = active === s.no;
              return (
                <a key={s.no} href={`#sec-${s.no}`} className="cell" aria-current={cur ? "step" : undefined}
                  onClick={(e) => { e.preventDefault(); goTo(s.no); }}
                  style={{ padding: "9px 12px", borderRadius: 6, textDecoration: "none", color: cur ? "#1F3A5F" : "#0F1B2D", ...(cur ? { background: "#EAF0F7", fontWeight: 600 } : {}) }}>
                  <span style={{ color: ic.color, display: "inline-flex" }}><Icon name={ic.icon} size={16} /></span>
                  <span className="grow">{s.no}. {s.title}<span className="sr-only"> ({ic.label})</span></span>
                </a>
              );
            })}
          </div>
        </nav>

        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          {p.kind === "engagement" && p.group.length > 0 && !clarifying && (
            <section className="card" aria-labelledby="grp-h">
              <div className="card-h"><h2 id="grp-h">Client group covered by this declaration</h2><span className="small muted">Answer for every entity listed</span></div>
              <div style={{ marginTop: 16, display: "flex", flexDirection: "column" }}>
                {p.group.map((g, i) => {
                  const tags = <>{g.is_listed ? <span className="tag">Listed</span> : <span className="tag" style={{ background: "#F1F5F9", color: "#334155" }}>Unlisted</span>}{g.is_pie && <span className="tag">PIE</span>}</>;
                  const parent = p.group.find((x) => x.relation === "parent") ?? p.group[0];
                  const sub = g.relation === "subsidiary" ? `Subsidiary of ${parent.name}` : g.relation === "associate" ? `Associate of ${parent.name}` : g.relation === "parent" ? "Parent" : "Client";
                  const label = `${sub}${g.is_client ? " · audit client" : ""}`;
                  return i === 0 ? (
                    <div key={g.id} className="cell" style={{ padding: "12px 16px", border: "1px solid #E2E8F0", borderRadius: 8 }}>
                      <Icon name="clients" size={18} />
                      <div className="grow"><div style={{ fontWeight: 600 }}>{g.name}</div><div className="small muted">{label}</div></div>{tags}
                    </div>
                  ) : (
                    <div key={g.id} style={{ display: "flex", paddingLeft: 24 }}>
                      <div style={{ width: 20, borderLeft: "2px solid #CBD5E1", borderBottom: "2px solid #CBD5E1", height: 34, borderBottomLeftRadius: 6 }} />
                      <div className="cell" style={{ padding: "12px 16px", border: "1px solid #E2E8F0", borderRadius: 8, marginTop: 12, flex: 1 }}>
                        <Icon name="branch" size={18} />
                        <div className="grow"><div style={{ fontWeight: 600 }}>{g.name}</div><div className="small muted">{label}</div></div>{tags}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {blocks.map((b, bi) => b.type === "open" ? renderSection(b.s, all.indexOf(b.s)) : (
            <section className="card flush" aria-label="Remaining sections" key={`c${bi}`}>
              {b.list.map((s) => {
                const st = state(s);
                const ic = STATE_ICON[st];
                return (
                  <div className="list-row" key={s.no} id={`sec-${s.no}`}>
                    <span style={{ color: ic.color, display: "inline-flex" }}><Icon name={ic.icon} size={16} /></span>
                    <div className="grow" style={{ fontWeight: 500 }}>{s.no}. {s.title}</div>
                    <span className="small muted">{ic.label}</span>
                    <button className="btn btn-secondary btn-sm" type="button" onClick={() => goTo(s.no)}>Open</button>
                  </div>
                );
              })}
            </section>
          ))}

          {undertaking && (
            <section className="card" aria-labelledby="und-h" id={`sec-${undertaking.no}`} style={{ borderColor: "#C9D3E0", scrollMarginTop: 80 }}>
              <div className="card-h" style={{ marginBottom: 14 }}>
                <h2 id="und-h">{undertaking.no}. Undertaking</h2>
                <span className="tag"><Icon name="lock" size={12} />&#160;Locked text</span>
              </div>
              {undertaking.questions.filter((q) => q.type === "undertaking").map((q) => (
                <div key={q.code} style={{ padding: 16, borderRadius: 6, background: "#F8FAFC", border: "1px solid #E2E8F0", display: "flex", gap: 12, alignItems: "flex-start" }}>
                  <span style={{ color: "#5B6B7F" }}><Icon name="lock" size={18} /></span>
                  <p style={{ fontWeight: 500 }}>{q.text}</p>
                </div>
              ))}
              {undertaking.questions.filter((q) => q.type === "affirmation").map((q) => (
                <div className="check" style={{ marginTop: 16 }} key={q.code}>
                  <input type="checkbox" id="affirm" disabled={undertakingLocked} checked={answers[q.code] === true}
                    onChange={(e) => {
                      const v = e.target.checked;
                      setSaved(null);
                      // Ticking the affirmation accepts the locked undertaking above it (R32).
                      setAnswers((a) => ({ ...a, ...Object.fromEntries(undertaking.questions.map((x) => [x.code, v])) }));
                    }} />
                  <label htmlFor="affirm">{q.text}</label>
                </div>
              ))}
              {error && <div className="err" role="alert" style={{ marginTop: 16 }}><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 20, paddingTop: 16, borderTop: "1px solid #EEF1F5", gap: 12, flexWrap: "wrap" }}>
                <span className="small muted">
                  <Icon name="info" size={14} />{" "}
                  {blockedByAnnual ? "Submit your annual declaration first."
                    : undertakingLocked ? "Complete every section to unlock the undertaking."
                      : clarifying && reply.trim().length < 5 ? "Reply to the partner to enable Submit."
                        : saved ?? (ready ? "Ready to submit." : "Tick the affirmation to enable Submit.")}
                </span>
                <div className="actions">
                  <button className="btn btn-secondary" type="button" disabled={pending} onClick={saveDraft}>Save draft</button>
                  <button className="btn btn-primary" type="button" disabled={!ready || pending} onClick={submit}>
                    <Icon name="send" size={16} />{pending ? "Submitting…" : submitLabel}
                  </button>
                </div>
              </div>
            </section>
          )}
        </div>
      </div>
    </>
  );
}
