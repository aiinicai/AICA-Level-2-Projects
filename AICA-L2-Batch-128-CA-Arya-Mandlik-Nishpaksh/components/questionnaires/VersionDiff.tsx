import Link from "next/link";
import type { ReactNode } from "react";
import { ANSWER_LABEL, TYPE_LABEL, wordDiff, type DiffRow, type StoredQuestion } from "@/lib/rules/questionnaire-admin";

const cell = (bg: string, border: boolean): React.CSSProperties => ({ padding: "14px 16px", background: bg, borderRight: border ? "1px solid #EEF1F5" : undefined });
const grid: React.CSSProperties = { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", borderTop: "1px solid #EEF1F5" };
const Tag = ({ children }: { children: ReactNode }) => <span className="tag" style={{ marginBottom: 6, marginRight: 6 }}>{children}</span>;
const Empty = () => <div style={cell("#F8FAFC", false)}><span className="muted">—</span></div>;

/** "Show if 2.1 = Yes", for a follow-up question. */
function condition(q: StoredQuestion, all: StoredQuestion[]) {
  if (!q.parent_question_id) return null;
  const p = all.find((x) => x.id === q.parent_question_id);
  const ans = ANSWER_LABEL[q.show_if_answer ?? ""] ?? q.show_if_answer;
  return <span className="tag" style={{ background: "#F0EBFB", color: "#5B3BA8", marginLeft: 6 }}>Show if {p?.code ?? "?"} = {ans}</span>;
}

function details(q: StoredQuestion, changes: string[]) {
  const bits: string[] = [];
  if (changes.includes("type")) bits.push(`Type: ${TYPE_LABEL[q.type] ?? q.type}`);
  if (changes.includes("options") && q.options?.length) bits.push(`Options: ${q.options.join(", ")}`);
  if (changes.includes("conflict trigger")) bits.push(`Raises a conflict on: ${q.trigger_answer ? ANSWER_LABEL[q.trigger_answer] ?? q.trigger_answer : "no answer"}`);
  if (changes.includes("help text") && q.help_text) bits.push(`Help: ${q.help_text}`);
  if (changes.includes("Code of Ethics reference")) bits.push(`Reference: ${q.code_of_ethics_ref || "none"}`);
  if (changes.includes("required")) bits.push(q.is_required ? "Required" : "Optional");
  if (changes.includes("section")) bits.push(`Section: ${q.section_title}`);
  return bits.length ? <div className="small muted" style={{ marginTop: 4 }}>{bits.join(" · ")}</div> : null;
}

/**
 * S24: the published version beside the new one. Changed wording is shown word by word
 * (<del> on the left, <ins> on the right). Unchanged questions are collapsed unless `all`.
 */
export function VersionDiff({ rows, oldLabel, newLabel, oldAll, newAll, all, allHref, total }: {
  rows: DiffRow[]; oldLabel: string; newLabel: string; oldAll: StoredQuestion[]; newAll: StoredQuestion[];
  all: boolean; allHref: string; total: number;
}) {
  const shown = all ? rows : rows.filter((r) => r.kind !== "same" || r.renumbered);
  return (
    <section className="card flush" aria-label={`Differences between ${oldLabel} and ${newLabel}`}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", background: "#F8FAFC" }}>
        <div style={{ padding: "12px 16px", fontWeight: 600, borderRight: "1px solid #E2E8F0" }}>{oldLabel}</div>
        <div style={{ padding: "12px 16px", fontWeight: 600 }}>{newLabel}</div>
      </div>
      {shown.length === 0 && <div style={{ ...grid, gridTemplateColumns: "1fr" }}><div style={cell("#fff", false)}><span className="muted">No questions changed.</span></div></div>}
      {shown.map((r, i) => {
        const o = r.old, n = r.new;
        if (r.kind === "added" && n) return (
          <div key={i} style={grid}><Empty />
            <div style={cell("#E6F4EC", false)}><Tag>Added</Tag><b>{n.code}</b> {n.text}{condition(n, newAll)}{details(n, ["type", "options", "conflict trigger"])}</div>
          </div>
        );
        if (r.kind === "removed" && o) return (
          <div key={i} style={grid}>
            <div style={cell("#FDECEA", true)}><Tag>Removed</Tag><b>{o.code}</b> <del>{o.text}</del>{condition(o, oldAll)}</div><Empty />
          </div>
        );
        if (!o || !n) return null;
        const code = r.renumbered ? `${o.code} → ${n.code}` : n.code;
        if (r.kind === "same") return (
          <div key={i} style={grid}>
            <div style={cell("#fff", true)}><b>{code}</b> {o.text}</div>
            <div style={cell("#fff", false)}><b>{n.code}</b> {n.text}</div>
          </div>
        );
        const wd = r.changes.includes("wording") ? wordDiff(o.text, n.text) : null;
        const what = r.changes.filter((c) => c !== "wording");
        return (
          <div key={i} style={grid}>
            <div style={cell("#FDECEA", true)}>
              <Tag>Changed</Tag><b>{code}</b>{" "}
              {wd ? wd.old.map((p, k) => (p.t === "del" ? <del key={k}>{p.s}</del> : <span key={k}>{p.s}</span>)) : o.text}
              {condition(o, oldAll)}{details(o, what)}
            </div>
            <div style={cell("#E6F4EC", false)}>
              <Tag>Changed</Tag><b>{n.code}</b>{" "}
              {wd ? wd.new.map((p, k) => (p.t === "ins" ? <ins key={k}>{p.s}</ins> : <span key={k}>{p.s}</span>)) : n.text}
              {condition(n, newAll)}{details(n, what)}
              {what.length > 0 && <div className="small" style={{ marginTop: 6 }}>Changed: {what.join(", ")}</div>}
            </div>
          </div>
        );
      })}
      <div className="card-f">
        <span>{all ? "Showing every question." : "Unchanged questions are collapsed."}</span>
        <Link href={allHref} scroll={false}>{all ? "Show changes only" : `Show all ${total} questions`}</Link>
      </div>
    </section>
  );
}
