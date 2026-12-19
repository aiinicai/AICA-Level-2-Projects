"use client";

import { useMemo, useState, useTransition } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog, SidePanel } from "@/components/ui/Dialog";
import { discardDraftAction, saveDraftAction, submitDraftAction } from "@/app/(app)/compliance/questionnaires/actions";
import {
  ANSWER_LABEL, BUILDER_TYPES, TYPE_LABEL, answerChoices, draftProblems,
  type BuilderType, type DraftQuestion, type DraftSection, type StoredQuestion,
} from "@/lib/rules/questionnaire-admin";

type Locked = { code: string; text: string; type: string }[];

const newKey = () => `n${Math.random().toString(36).slice(2, 10)}`;
const blank = (child: boolean, parent?: DraftQuestion): DraftQuestion => ({
  key: newKey(), copied_from: null, text: "", help_text: "", type: child ? "long_text" : "yes_no_na", options: [], is_required: true,
  trigger_answer: child ? "" : "yes", ref: "", show_if_answer: child ? answerChoices(parent ?? { type: "yes_no_na", options: [] })[0]?.value ?? "yes" : "",
  children: [],
});

/** Has this draft question changed from the question it was copied from? */
function changedFrom(q: DraftQuestion, o: StoredQuestion | undefined): boolean {
  if (!o) return false;
  return q.text.trim() !== o.text.trim() || q.type !== o.type || (q.trigger_answer || null) !== o.trigger_answer
    || (q.ref.trim() || null) !== o.code_of_ethics_ref || (q.help_text.trim() || null) !== (o.help_text ?? null)
    || q.is_required !== o.is_required || (q.show_if_answer || null) !== (o.show_if_answer ?? null)
    || JSON.stringify(q.type === "dropdown" ? q.options : []) !== JSON.stringify(o.type === "dropdown" ? o.options ?? [] : []);
}

/**
 * S23 Questionnaire builder: sections, questions, follow-ups ("show if"), conflict triggers and
 * Code of Ethics references. The locked undertaking is shown but never edited. Admin drafts;
 * the Risk Partner approves before anything is published (R31).
 */
export function Builder({ versionId, versionNo, title, start, initial, base, baseLabel, locked, requires: initialRequires, note: initialNote, reviewNote, riskLabel, readOnly }: {
  versionId: string; versionNo: number; title: string; start: number; initial: DraftSection[]; base: StoredQuestion[];
  baseLabel: string | null; locked: Locked; requires: boolean; note: string; reviewNote: string | null; riskLabel: string; readOnly: boolean;
}) {
  const router = useRouter();
  const [sections, setSections] = useState<DraftSection[]>(initial);
  const [requires, setRequires] = useState(initialRequires);
  const [note, setNote] = useState(initialNote);
  const [dirty, setDirty] = useState(false);
  const [editing, setEditing] = useState<{ s: number; q: number; c: number | null; value: DraftQuestion; isNew: boolean; sectionTitle: string } | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, start_] = useTransition();
  const baseById = useMemo(() => new Map(base.map((q) => [q.id, q])), [base]);
  const problems = draftProblems(sections, start);

  const update = (fn: (s: DraftSection[]) => DraftSection[]) => { setSections((s) => fn(structuredClone(s))); setDirty(true); };
  const code = (si: number, qi: number, ci: number | null) => {
    const sNo = start + sections.slice(0, si).filter((x) => x.questions.length).length;
    return `${sNo}.${qi + 1}${ci === null ? "" : `.${String.fromCharCode(97 + ci)}`}`;
  };
  const removed = base.filter((b) => !b.is_locked && !sections.some((s) => s.questions.some((q) => q.copied_from === b.id || q.children.some((c) => c.copied_from === b.id))));
  const counts = { added: 0, changed: 0 };
  sections.forEach((s) => s.questions.forEach((q) => [q, ...q.children].forEach((x) => {
    if (!x.copied_from || !baseById.has(x.copied_from)) counts.added++;
    else if (changedFrom(x, baseById.get(x.copied_from))) counts.changed++;
  })));

  const run = (fn: () => Promise<{ ok: true; data: string } | { ok: false; error: string }>, then: (msg: string) => void) => start_(async () => {
    setError(null);
    const r = await fn();
    if (r.ok) then(r.data); else setError(r.error);
  });
  const save = () => run(() => saveDraftAction(versionId, sections, requires, note), (m) => { setDirty(false); router.replace(`?msg=${encodeURIComponent(m)}`, { scroll: false }); });
  const submit = () => run(() => submitDraftAction(versionId, sections, requires, note), (m) => { setDirty(false); router.push(`/compliance/questionnaires?msg=${encodeURIComponent(m)}`); });
  const discard = () => run(() => discardDraftAction(versionId), (m) => router.push(`/compliance/questionnaires?msg=${encodeURIComponent(m)}`));

  const move = (si: number, qi: number, ci: number | null, d: -1 | 1) => update((s) => {
    const list = ci === null ? s[si].questions : s[si].questions[qi].children;
    const i = ci === null ? qi : ci;
    if (i + d < 0 || i + d >= list.length) {
      // A top-level question can move into the neighbouring section.
      if (ci === null && si + d >= 0 && si + d < s.length) {
        const [q] = s[si].questions.splice(qi, 1);
        if (d < 0) s[si + d].questions.push(q); else s[si + d].questions.unshift(q);
      }
      return s;
    }
    [list[i], list[i + d]] = [list[i + d], list[i]];
    return s;
  });
  const remove = (si: number, qi: number, ci: number | null) => update((s) => {
    if (ci === null) s[si].questions.splice(qi, 1); else s[si].questions[qi].children.splice(ci, 1);
    return s;
  });
  const saveEdit = () => {
    if (!editing) return;
    const e = editing;
    update((s) => {
      const target = s[e.s];
      target.title = e.sectionTitle;
      if (e.c === null) {
        const v = { ...e.value, children: e.isNew ? [] : target.questions[e.q]?.children ?? [] };
        // A changed answer list can invalidate the follow-ups' conditions; keep the first valid one.
        const valid = answerChoices(v).map((c) => c.value);
        v.children = v.children.map((c) => (valid.includes(c.show_if_answer) ? c : { ...c, show_if_answer: valid[0] ?? "" }));
        if (e.isNew) target.questions.splice(e.q, 0, v); else target.questions[e.q] = v;
      } else {
        const p = target.questions[e.q];
        if (e.isNew) p.children.splice(e.c, 0, e.value); else p.children[e.c] = e.value;
      }
      return s;
    });
    setEditing(null);
  };

  const rules = sections.flatMap((s, si) => s.questions.flatMap((q, qi) => q.children.map((c, ci) =>
    `${code(si, qi, ci)} appears only when ${code(si, qi, null)} is answered ${ANSWER_LABEL[c.show_if_answer] ?? c.show_if_answer}.`)));

  const row = (q: DraftQuestion, si: number, qi: number, ci: number | null) => {
    const o = q.copied_from ? baseById.get(q.copied_from) : undefined;
    const isNew = !o;
    const changed = changedFrom(q, o);
    const c = code(si, qi, ci);
    const renumbered = o && o.code !== c;
    return (
      <div className="list-row" key={q.key} style={{ padding: "14px 16px", alignItems: "flex-start", background: isNew && !readOnly ? "#FBFDFB" : undefined, paddingLeft: ci === null ? 16 : 56 }}>
        {!readOnly && (
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <button type="button" className="ib" style={{ border: 0, width: 24, height: 20 }} aria-label={`Move ${c} up`} title="Move up" onClick={() => move(si, qi, ci, -1)}>
              <span style={{ display: "inline-flex", transform: "rotate(180deg)" }}><Icon name="chevron-down" size={14} /></span>
            </button>
            <button type="button" className="ib" style={{ border: 0, width: 24, height: 20 }} aria-label={`Move ${c} down`} title="Move down" onClick={() => move(si, qi, ci, 1)}>
              <Icon name="chevron-down" size={14} />
            </button>
          </div>
        )}
        <div className="grow">
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <b>{c}</b>
            {renumbered && <span className="small muted">was {o!.code}</span>}
            {!readOnly && isNew && <span className="tag" style={{ background: "#E6F4EC", color: "#116A3A" }}>New in v{versionNo}</span>}
            {!readOnly && changed && <span className="tag" style={{ background: "#E7EEFB", color: "#1E4FA8" }}>Changed in v{versionNo}</span>}
            {ci !== null && <span className="tag" style={{ background: "#F0EBFB", color: "#5B3BA8" }}>Show if {code(si, qi, null)} = {ANSWER_LABEL[q.show_if_answer] ?? q.show_if_answer}</span>}
            {!q.is_required && <span className="tag" style={{ background: "#F1F5F9", color: "#334155" }}>Optional</span>}
          </div>
          <p style={{ marginTop: 4 }}>{q.text || <span className="muted">(no wording yet)</span>}</p>
          <div className="small muted" style={{ marginTop: 6, display: "flex", gap: 16, flexWrap: "wrap" }}>
            <span>Type: <b style={{ color: "#334155" }}>{TYPE_LABEL[q.type] ?? q.type}{q.type === "dropdown" && q.options.length ? ` (${q.options.join(", ")})` : ""}</b></span>
            {q.ref && <span>Code of Ethics: <b style={{ color: "#334155" }}>{q.ref}</b></span>}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4, minWidth: 120 }}>
          <span className="small muted">Triggers conflict on</span>
          {q.trigger_answer ? <span className="chip s-conflict" style={{ height: 22 }}>{ANSWER_LABEL[q.trigger_answer] ?? q.trigger_answer}</span> : <span className="muted">—</span>}
        </div>
        {!readOnly && (
          <div style={{ display: "flex", gap: 4 }}>
            {ci === null && answerChoices(q).length > 0 && (
              <button className="ib" type="button" aria-label={`Add a follow-up to ${c}`} title="Add follow-up question"
                onClick={() => setEditing({ s: si, q: qi, c: q.children.length, value: blank(true, q), isNew: true, sectionTitle: sections[si].title })}>
                <Icon name="branch" size={16} />
              </button>
            )}
            <button className="ib" type="button" aria-label={`Edit ${c}`} title={`Edit ${c}`}
              onClick={() => setEditing({ s: si, q: qi, c: ci, value: structuredClone(q), isNew: false, sectionTitle: sections[si].title })}>
              <Icon name="edit" size={16} />
            </button>
            <button className="ib danger" type="button" aria-label={`Delete ${c}`} title={`Delete ${c}`} onClick={() => remove(si, qi, ci)}>
              <Icon name="trash" size={16} />
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      <div className="phead">
        <div>
          <nav className="crumbs" aria-label="Breadcrumb"><Link href="/compliance/questionnaires">Questionnaires</Link><Icon name="chevron-right" size={14} />
            <span>{title}</span><Icon name="chevron-right" size={14} /><span aria-current="page">v{versionNo}{readOnly ? "" : " draft"}</span></nav>
          <h1>{title} — v{versionNo}{readOnly ? "" : " draft"}</h1>
          <p className="pdesc">{readOnly ? "This version is fixed. Every declaration made on it stays linked to exactly these questions."
            : `Edit questions, triggers and conditions. Publishing needs the ${riskLabel}'s approval.`}</p>
        </div>
        {!readOnly && (
          <div className="actions">
            <button className="btn btn-danger" type="button" disabled={pending} onClick={() => setConfirmDiscard(true)}><Icon name="trash" size={16} />Discard draft</button>
            <button className="btn btn-secondary" type="button" disabled={pending || problems.length > 0} onClick={save}>{pending ? "Saving…" : dirty ? "Save draft" : "Saved"}</button>
            <button className="btn btn-primary" type="button" disabled={pending || problems.length > 0} onClick={submit}>
              <Icon name="send" size={16} />Submit for {riskLabel} approval
            </button>
          </div>
        )}
      </div>
      {reviewNote && !readOnly && (
        <div className="banner purple" role="note"><span className="bi"><Icon name="message" size={18} /></span>
          <div><div className="bt">Sent back by the {riskLabel}</div><p>{reviewNote}</p></div></div>
      )}
      {error && <div className="err" role="alert"><Icon name="alert" size={18} /><span>{error}</span></div>}
      {!readOnly && problems.length > 0 && (
        <div className="banner info" role="status"><Icon name="info" size={18} />
          <div><div className="bt">Before saving</div><ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{problems.slice(0, 5).map((p) => <li key={p}>{p}</li>)}</ul></div></div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 320px", gap: 24, alignItems: "start" }}>
        <section className="card flush" aria-labelledby="ql-h">
          <div className="card-h">
            <h2 id="ql-h">Questions</h2>
            {!readOnly && (
              <div className="actions">
                <button className="btn btn-secondary btn-sm" type="button" onClick={() => update((s) => [...s, { key: newKey(), title: "New section", questions: [] }])}>
                  <Icon name="plus" size={14} />Add section
                </button>
              </div>
            )}
          </div>
          {sections.map((sec, si) => (
            <div key={sec.key} style={{ borderTop: "1px solid #E2E8F0" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", background: "#F8FAFC" }}>
                {readOnly ? <b>{sec.title}</b> : (
                  <input className="input" aria-label={`Section ${si + 1} title`} value={sec.title} style={{ height: 32, fontWeight: 600, maxWidth: 420 }}
                    onChange={(e) => { const t = e.target.value; update((s) => { s[si].title = t; return s; }); }} />
                )}
                <div className="grow" />
                {!readOnly && (
                  <>
                    <button className="btn btn-secondary btn-sm" type="button"
                      onClick={() => setEditing({ s: si, q: sec.questions.length, c: null, value: blank(false), isNew: true, sectionTitle: sec.title })}>
                      <Icon name="plus" size={14} />Add question
                    </button>
                    {sec.questions.length === 0 && (
                      <button className="ib danger" type="button" aria-label="Remove empty section" title="Remove empty section" onClick={() => update((s) => { s.splice(si, 1); return s; })}><Icon name="trash" size={16} /></button>
                    )}
                  </>
                )}
              </div>
              {sec.questions.length === 0 && <div className="list-row small muted" style={{ padding: "12px 16px" }}>No questions in this section yet{readOnly ? "." : " (an empty section is left out when you save)."}</div>}
              {sec.questions.map((q, qi) => [row(q, si, qi, null), ...q.children.map((c, ci) => row(c, si, qi, ci))])}
            </div>
          ))}
          <div style={{ padding: 16, borderTop: "1px solid #E2E8F0", background: "#F8FAFC", display: "flex", gap: 12, alignItems: "flex-start" }}>
            <span style={{ color: "#5B6B7F" }}><Icon name="lock" size={18} /></span>
            <div className="grow">
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}><b>Undertaking</b><span className="tag">Locked · not editable</span></div>
              {locked.filter((l) => l.type === "undertaking").map((l) => <p key={l.code} style={{ marginTop: 4 }}>{l.text}</p>)}
              <p className="small muted" style={{ marginTop: 4 }}>Shown with an unticked affirmation checkbox on every questionnaire.</p>
            </div>
          </div>
        </section>

        <aside style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <section className="card" aria-labelledby="vs-h">
            <h2 id="vs-h" style={{ marginBottom: 14 }}>Version</h2>
            <div className="dl" style={{ gridTemplateColumns: "1fr" }}>
              <div><div className="k">Status</div><div style={{ marginTop: 4 }}><span className="chip s-neutral">{readOnly ? "Fixed" : "Draft"}</span></div></div>
              <div><div className="k">{readOnly ? "Compared with" : "Replaces"}</div><div className="v">{baseLabel ?? "Nothing (first version)"}</div></div>
              <div><div className="k">Changes</div><div className="v">{counts.added} added · {counts.changed} changed · {removed.length} removed</div></div>
            </div>
            {removed.length > 0 && (
              <div className="small muted" style={{ marginTop: 12 }}>Removed: {removed.map((r) => r.code).join(", ")}</div>
            )}
          </section>
          <section className="card" aria-labelledby="rd-h">
            <div style={{ display: "flex", gap: 12, alignItems: "flex-start", justifyContent: "space-between" }}>
              <div>
                <h3 id="rd-h">Requires re-declaration now</h3>
                <p className="small muted" style={{ marginTop: 4 }}>When published, everyone affected answers the new questions again: everyone on an active engagement (engagement questionnaire) or everyone who has declared this year (annual).</p>
              </div>
              <button type="button" role="switch" aria-checked={requires} aria-labelledby="rd-h" disabled={readOnly}
                onClick={() => { setRequires(!requires); setDirty(true); }}
                style={{ position: "relative", width: 44, height: 24, borderRadius: 12, border: "1px solid", background: requires ? "#1E7B4A" : "#CBD5E1", borderColor: requires ? "#1E7B4A" : "#CBD5E1", cursor: readOnly ? "default" : "pointer", padding: 0, flex: "none" }}>
                <span style={{ position: "absolute", top: 2, left: requires ? 22 : 2, width: 18, height: 18, borderRadius: "50%", background: "#fff" }} />
              </button>
            </div>
          </section>
          <section className="card" aria-labelledby="cr-h">
            <h3 id="cr-h" style={{ marginBottom: 8 }}>Conditional rules</h3>
            {rules.length === 0 ? <p className="small muted">No follow-up questions.</p>
              : <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>{rules.map((r) => <li key={r}>{r}</li>)}</ul>}
          </section>
          <section className="card" aria-labelledby="cn-h">
            <h3 id="cn-h" style={{ marginBottom: 8 }}>Note for the {riskLabel}</h3>
            {readOnly ? <p className="small muted">{note || "No note."}</p> : (
              <textarea className="textarea" aria-labelledby="cn-h" value={note} placeholder="What changed and why (shown on the approval screen)."
                onChange={(e) => { setNote(e.target.value); setDirty(true); }} />
            )}
          </section>
        </aside>
      </div>

      {editing && (
        <QuestionPanel editing={editing} parent={editing.c !== null ? sections[editing.s].questions[editing.q] : null}
          sectionTitles={sections.map((s) => s.title)}
          onChange={(value, sectionTitle) => setEditing({ ...editing, value, sectionTitle })}
          onClose={() => setEditing(null)} onSave={saveEdit} />
      )}
      {confirmDiscard && (
        <Dialog title={`Discard the v${versionNo} draft?`} onClose={() => setConfirmDiscard(false)}
          footer={<>
            <button className="btn btn-secondary" type="button" onClick={() => setConfirmDiscard(false)}>Keep the draft</button>
            <button className="btn btn-danger-solid" type="button" disabled={pending} onClick={discard}>Discard draft</button>
          </>}>
          <p>All changes in this draft are deleted. The published version stays exactly as it is. The deletion is recorded in the Audit Log.</p>
        </Dialog>
      )}
    </>
  );
}

function QuestionPanel({ editing, parent, onChange, onClose, onSave }: {
  editing: { value: DraftQuestion; isNew: boolean; c: number | null; sectionTitle: string }; parent: DraftQuestion | null;
  sectionTitles: string[]; onChange: (q: DraftQuestion, sectionTitle: string) => void; onClose: () => void; onSave: () => void;
}) {
  const q = editing.value;
  const set = (patch: Partial<DraftQuestion>) => onChange({ ...q, ...patch }, editing.sectionTitle);
  const triggers = answerChoices(q);
  const showIf = parent ? answerChoices(parent) : [];
  const ok = q.text.trim().length >= 3 && (q.type !== "dropdown" || q.options.filter((o) => o.trim()).length >= 2)
    && (!parent || showIf.some((c) => c.value === q.show_if_answer));
  return (
    <SidePanel title={editing.isNew ? (parent ? "Add follow-up question" : "Add question") : "Edit question"}
      subtitle={parent ? `Follow-up to: ${parent.text.slice(0, 80)}${parent.text.length > 80 ? "…" : ""}` : `Section: ${editing.sectionTitle}`}
      onClose={onClose}
      footer={<>
        <button className="btn btn-secondary" type="button" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" type="button" disabled={!ok} onClick={onSave}>{editing.isNew ? "Add" : "Done"}</button>
      </>}>
      <div className="field">
        <label htmlFor="qp-t">Question <span className="req">*</span></label>
        <textarea id="qp-t" className="textarea" value={q.text} onChange={(e) => set({ text: e.target.value })} />
        <span className="small muted">Write &ldquo;any entity of this client group&rdquo; and the engagement questionnaire shows the group&apos;s names instead.</span>
      </div>
      <div className="field">
        <label htmlFor="qp-ty">Type</label>
        <select id="qp-ty" className="select" value={q.type} onChange={(e) => {
          const type = e.target.value as BuilderType;
          set({ type, trigger_answer: type === "yes_no_na" ? q.trigger_answer || "" : "", options: type === "dropdown" ? (q.options.length ? q.options : ["", ""]) : [] });
        }}>
          {BUILDER_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </div>
      {q.type === "dropdown" && (
        <div className="field">
          <label htmlFor="qp-o">Options (one per line)</label>
          <textarea id="qp-o" className="textarea" value={q.options.join("\n")} onChange={(e) => set({ options: e.target.value.split("\n") })} />
        </div>
      )}
      {parent && (
        <div className="field">
          <label htmlFor="qp-si">Show only when the question above is answered</label>
          <select id="qp-si" className="select" value={q.show_if_answer} onChange={(e) => set({ show_if_answer: e.target.value })}>
            {showIf.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
      )}
      {triggers.length > 0 && (
        <div className="field">
          <label htmlFor="qp-tr">Triggers a conflict on</label>
          <select id="qp-tr" className="select" value={q.trigger_answer} onChange={(e) => set({ trigger_answer: e.target.value })}>
            <option value="">No answer (never opens a conflict)</option>
            {triggers.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="qp-r">Code of Ethics reference</label>
        <input id="qp-r" className="input" value={q.ref} placeholder="e.g. ICAI Code of Ethics 2026, Section 510 – Financial Interests" onChange={(e) => set({ ref: e.target.value })} />
        <span className="small muted">A partner checks every reference before it is quoted (DEVELOPMENT_PLAN §11).</span>
      </div>
      <div className="field">
        <label htmlFor="qp-h">Help text</label>
        <input id="qp-h" className="input" value={q.help_text} onChange={(e) => set({ help_text: e.target.value })} />
      </div>
      <label className="check"><input type="checkbox" checked={q.is_required} onChange={(e) => set({ is_required: e.target.checked })} /><span>An answer is required</span></label>
    </SidePanel>
  );
}
