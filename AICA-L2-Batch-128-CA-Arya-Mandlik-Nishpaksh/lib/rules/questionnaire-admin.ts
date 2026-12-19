/**
 * Questionnaire builder and approval (S23, S24, R31): the editable shape of a draft, the
 * checks the screen makes before saving (the database checks them again), and the
 * comparison of a draft with the published version.
 */

export const BUILDER_TYPES = [
  ["yes_no_na", "Yes / No / NA"],
  ["short_text", "Short text"],
  ["long_text", "Long text"],
  ["date", "Date"],
  ["dropdown", "Dropdown"],
  ["holdings_table", "Holdings table (system check)"],
  ["file_upload", "File upload"],
] as const;

export type BuilderType = (typeof BUILDER_TYPES)[number][0];

export const TYPE_LABEL: Record<string, string> = {
  ...Object.fromEntries(BUILDER_TYPES),
  holdings_table: "Holdings table",
  undertaking: "Undertaking",
  affirmation: "Affirmation",
};

export const ANSWER_LABEL: Record<string, string> = { yes: "Yes", no: "No", na: "NA" };

export interface DraftQuestion {
  /** Stable key on the screen (the question id, or a new random key). */
  key: string;
  /** The question of the previous version this one was copied from; null if new. */
  copied_from: string | null;
  text: string;
  help_text: string;
  type: BuilderType;
  options: string[];
  is_required: boolean;
  trigger_answer: string;
  ref: string;
  /** Follow-ups only: the parent's answer that shows it. */
  show_if_answer: string;
  children: DraftQuestion[];
}

export interface DraftSection { key: string; title: string; questions: DraftQuestion[] }

/** A stored question row (questions table, plus the parent's code). */
export interface StoredQuestion {
  id: string; section_no: number; section_title: string; order_no: number; code: string; text: string; help_text: string | null;
  type: string; options: string[] | null; is_required: boolean; trigger_answer: string | null; parent_question_id: string | null;
  show_if_answer: string | null; code_of_ethics_ref: string | null; is_locked: boolean; copied_from: string | null;
}

/** Stored rows → the builder's sections (locked undertaking left out: it is never edited). */
export function toDraft(rows: StoredQuestion[]): DraftSection[] {
  const sorted = [...rows].filter((q) => !q.is_locked).sort((a, b) => a.section_no - b.section_no || a.order_no - b.order_no);
  const bySection = new Map<number, DraftSection>();
  const byId = new Map<string, DraftQuestion>();
  const make = (q: StoredQuestion): DraftQuestion => ({
    key: q.id, copied_from: q.copied_from, text: q.text, help_text: q.help_text ?? "", type: q.type as BuilderType,
    options: q.options ?? [], is_required: q.is_required, trigger_answer: q.trigger_answer ?? "", ref: q.code_of_ethics_ref ?? "",
    show_if_answer: q.show_if_answer ?? "", children: [],
  });
  for (const q of sorted) {
    if (!bySection.has(q.section_no)) bySection.set(q.section_no, { key: `s${q.section_no}`, title: q.section_title, questions: [] });
    if (q.parent_question_id) continue;
    const d = make(q);
    byId.set(q.id, d);
    bySection.get(q.section_no)!.questions.push(d);
  }
  for (const q of sorted) {
    if (!q.parent_question_id) continue;
    byId.get(q.parent_question_id)?.children.push(make(q));
  }
  return [...bySection.values()];
}

/** The payload save_questionnaire_draft expects. */
export function toPayload(sections: DraftSection[]) {
  const one = (q: DraftQuestion, child: boolean): Record<string, unknown> => ({
    copied_from: q.copied_from, text: q.text.trim(), help_text: q.help_text.trim() || null, type: q.type,
    options: q.type === "dropdown" ? q.options.map((o) => o.trim()).filter(Boolean) : null, is_required: q.is_required,
    trigger_answer: q.trigger_answer || null, ref: q.ref.trim() || null,
    ...(child ? { show_if_answer: q.show_if_answer } : { children: q.children.map((c): Record<string, unknown> => one(c, true)) }),
  });
  return sections.filter((s) => s.questions.length).map((s) => ({ title: s.title.trim(), questions: s.questions.map((q) => one(q, false)) }));
}

/** Answers a question can trigger a conflict on, or show a follow-up for. */
export function answerChoices(q: Pick<DraftQuestion, "type" | "options">): { value: string; label: string }[] {
  if (q.type === "yes_no_na") return [{ value: "yes", label: "Yes" }, { value: "no", label: "No" }, { value: "na", label: "NA" }];
  if (q.type === "dropdown") return q.options.filter((o) => o.trim()).map((o) => ({ value: o.trim(), label: o.trim() }));
  return [];
}

/** Problems that stop a draft being saved, in plain words, with the question's number. */
export function draftProblems(sections: DraftSection[], start = 1): string[] {
  const out: string[] = [];
  let s = start - 1;
  const nonEmpty = sections.filter((x) => x.questions.length);
  if (nonEmpty.length === 0) out.push("Add at least one question.");
  for (const sec of nonEmpty) {
    s++;
    if (!sec.title.trim()) out.push(`Section ${s} needs a title.`);
    sec.questions.forEach((q, i) => {
      const code = `${s}.${i + 1}`;
      out.push(...questionProblems(q, code, null));
      q.children.forEach((c, j) => out.push(...questionProblems(c, `${code}.${String.fromCharCode(97 + j)}`, q)));
    });
  }
  return out;
}

function questionProblems(q: DraftQuestion, code: string, parent: DraftQuestion | null): string[] {
  const p: string[] = [];
  if (q.text.trim().length < 3) p.push(`Question ${code}: write the question.`);
  if (q.type === "dropdown" && q.options.filter((o) => o.trim()).length < 2) p.push(`Question ${code}: a dropdown needs at least two options.`);
  if (q.trigger_answer && !answerChoices(q).some((c) => c.value === q.trigger_answer)) p.push(`Question ${code}: the conflict trigger is not one of its answers.`);
  if (parent) {
    if (!answerChoices(parent).some((c) => c.value === q.show_if_answer)) p.push(`Question ${code}: choose the answer of ${code.split(".").slice(0, 2).join(".")} that shows it.`);
    if (q.children.length) p.push(`Question ${code}: a follow-up cannot have follow-ups.`);
  }
  return p;
}

// ---------------------------------------------------------------------------
// Comparison (S24)
// ---------------------------------------------------------------------------

export type DiffKind = "same" | "changed" | "added" | "removed";

export interface DiffRow {
  kind: DiffKind;
  old: StoredQuestion | null;
  new: StoredQuestion | null;
  /** What changed, in words: "wording", "conflict trigger", … */
  changes: string[];
  /** The code moved, e.g. 3.2 → 3.3. */
  renumbered: boolean;
}

const sameList = (a: string[] | null, b: string[] | null) => JSON.stringify(a ?? []) === JSON.stringify(b ?? []);

/** What differs between a question and the one it was copied from. */
export function questionChanges(o: StoredQuestion, n: StoredQuestion, codeOf: (id: string | null) => string | null): string[] {
  const c: string[] = [];
  if (o.text.trim() !== n.text.trim()) c.push("wording");
  if ((o.help_text ?? "") !== (n.help_text ?? "")) c.push("help text");
  if (o.type !== n.type) c.push("type");
  if (!sameList(o.options, n.options)) c.push("options");
  if ((o.trigger_answer ?? "") !== (n.trigger_answer ?? "")) c.push("conflict trigger");
  if ((o.show_if_answer ?? "") !== (n.show_if_answer ?? "") || codeOf(o.parent_question_id) !== codeOf(n.parent_question_id)) c.push("condition");
  if ((o.code_of_ethics_ref ?? "") !== (n.code_of_ethics_ref ?? "")) c.push("Code of Ethics reference");
  if (o.is_required !== n.is_required) c.push("required");
  if (o.section_title !== n.section_title) c.push("section");
  return c;
}

/**
 * Compare a draft (or pending version) with the published one. Questions are matched by
 * `copied_from`, so a question keeps its identity when it is reworded or renumbered.
 * Removed questions are placed where they used to be.
 */
export function diffVersions(oldQs: StoredQuestion[], newQs: StoredQuestion[]): DiffRow[] {
  const order = (a: StoredQuestion, b: StoredQuestion) => a.section_no - b.section_no || a.order_no - b.order_no;
  const olds = [...oldQs].sort(order);
  const news = [...newQs].sort(order);
  const oldById = new Map(olds.map((q) => [q.id, q]));
  const oldCode = (id: string | null) => (id ? oldById.get(id)?.code ?? null : null);
  const newById = new Map(news.map((q) => [q.id, q]));
  const newCodeAsOld = (id: string | null) => {
    if (!id) return null;
    const q = newById.get(id);
    return q?.copied_from ? oldCode(q.copied_from) : q?.code ?? null;
  };
  const used = new Set<string>();
  const rows: DiffRow[] = news.map((n) => {
    const o = n.copied_from ? oldById.get(n.copied_from) ?? null : null;
    if (!o) return { kind: "added", old: null, new: n, changes: [], renumbered: false };
    used.add(o.id);
    const changes = questionChanges(o, { ...n, parent_question_id: n.parent_question_id }, () => null)
      .filter((x) => x !== "condition");
    if ((o.show_if_answer ?? "") !== (n.show_if_answer ?? "") || oldCode(o.parent_question_id) !== newCodeAsOld(n.parent_question_id)) changes.push("condition");
    return { kind: changes.length ? "changed" : "same", old: o, new: n, changes, renumbered: o.code !== n.code };
  });
  // Insert removed questions after the row holding the old question just before them.
  olds.forEach((o, i) => {
    if (used.has(o.id)) return;
    let at = 0;
    for (let j = i - 1; j >= 0; j--) {
      const idx = rows.findIndex((r) => r.old?.id === olds[j].id);
      if (idx >= 0) { at = idx + 1; break; }
    }
    rows.splice(at, 0, { kind: "removed", old: o, new: null, changes: [], renumbered: false });
  });
  return rows;
}

export function diffCounts(rows: DiffRow[]) {
  return {
    added: rows.filter((r) => r.kind === "added").length,
    changed: rows.filter((r) => r.kind === "changed").length,
    removed: rows.filter((r) => r.kind === "removed").length,
    same: rows.filter((r) => r.kind === "same").length,
  };
}

export type WordPart = { t: "same" | "del" | "ins"; s: string };

/** Word-level difference of two texts (longest common subsequence), for the <del>/<ins> view. */
export function wordDiff(a: string, b: string): { old: WordPart[]; new: WordPart[] } {
  const x = a.split(/(\s+)/).filter((w) => w !== "");
  const y = b.split(/(\s+)/).filter((w) => w !== "");
  const n = x.length, m = y.length;
  const L: number[][] = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const oldP: WordPart[] = [], newP: WordPart[] = [];
  const push = (arr: WordPart[], t: WordPart["t"], s: string) => {
    const last = arr[arr.length - 1];
    if (last && last.t === t) last.s += s; else arr.push({ t, s });
  };
  // A space inside a run of changed words belongs to the run, so "or close" shows as one insertion.
  const kind = (arr: WordPart[], w: string, t: "del" | "ins"): WordPart["t"] => (/^\s+$/.test(w) ? (arr[arr.length - 1]?.t === t ? t : "same") : t);
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { push(oldP, "same", x[i]); push(newP, "same", y[j]); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) { push(oldP, kind(oldP, x[i], "del"), x[i]); i++; }
    else { push(newP, kind(newP, y[j], "ins"), y[j]); j++; }
  }
  while (i < n) { push(oldP, kind(oldP, x[i], "del"), x[i]); i++; }
  while (j < m) { push(newP, kind(newP, y[j], "ins"), y[j]); j++; }
  return { old: oldP, new: newP };
}

/** Version chip (S23 list): "v3 published", "v4 pending approval", … */
export const VERSION_CHIP: Record<string, { cls: string; label: string; icon: "edit" | "clock" | "check-circle" | null }> = {
  draft: { cls: "s-neutral", label: "draft", icon: "edit" },
  pending_approval: { cls: "s-pending", label: "pending approval", icon: "clock" },
  published: { cls: "s-cleared", label: "published", icon: "check-circle" },
  retired: { cls: "s-neutral", label: "retired", icon: null },
};
