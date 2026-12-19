/**
 * Questionnaire logic used by the screens (S06): which questions show, which sections are
 * complete, and the client group wording. The database (submit_declaration) checks the
 * same rules again on submit, so the screen can never let an incomplete declaration through.
 */

export type QuestionType =
  | "yes_no_na" | "short_text" | "long_text" | "date" | "dropdown" | "holdings_table" | "file_upload"
  | "undertaking" | "affirmation";

export interface Question {
  id: string;
  section_no: number;
  section_title: string;
  order_no: number;
  code: string;
  text: string;
  help_text: string | null;
  type: QuestionType;
  options: string[] | null;
  is_required: boolean;
  trigger_answer: string | null;
  parent_code: string | null;
  show_if_answer: string | null;
  code_of_ethics_ref: string | null;
  is_locked: boolean;
}

export type Answers = Record<string, unknown>;

export interface Section {
  no: number;
  title: string;
  questions: Question[];
  /** Section 1 of the annual questionnaire (personal details) has no questions: it is pre-filled. */
  synthetic?: boolean;
}

/** A follow-up question shows only when its parent has the trigger answer. */
export function isVisible(q: Question, a: Answers): boolean {
  return !q.parent_code || a[q.parent_code] === q.show_if_answer;
}

/** The client a trigger answer concerns is asked on the annual questionnaire (key "<code>.client"). */
export const clientKey = (code: string) => `${code}.client`;

export function isTriggered(q: Question, a: Answers): boolean {
  return q.trigger_answer !== null && a[q.code] === q.trigger_answer;
}

/** Is one visible question answered well enough to submit? */
export function isAnswered(q: Question, a: Answers, needsClient: boolean): boolean {
  const v = a[q.code];
  switch (q.type) {
    case "yes_no_na":
      if (!["yes", "no", "na"].includes(String(v ?? ""))) return !q.is_required;
      return !(needsClient && isTriggered(q, a) && !a[clientKey(q.code)]);
    case "short_text":
    case "long_text":
      return !q.is_required || String(v ?? "").trim().length > 0;
    case "date":
      return !q.is_required || /^\d{4}-\d{2}-\d{2}$/.test(String(v ?? ""));
    case "dropdown":
      return !q.is_required || (q.options ?? []).includes(String(v ?? ""));
    case "undertaking":
    case "affirmation":
      return v === true;
    default:
      return true; // holdings_table is shown, file uploads are optional
  }
}

/** Questions grouped by section, in order. The annual questionnaire gets section 1, personal details. */
export function sections(questions: Question[], withPersonal: boolean): Section[] {
  const by = new Map<number, Section>();
  for (const q of [...questions].sort((x, y) => x.section_no - y.section_no || x.order_no - y.order_no)) {
    if (!by.has(q.section_no)) by.set(q.section_no, { no: q.section_no, title: q.section_title, questions: [] });
    by.get(q.section_no)!.questions.push(q);
  }
  const list = [...by.values()];
  if (withPersonal && !by.has(1)) list.unshift({ no: 1, title: "Personal details", questions: [], synthetic: true });
  return list;
}

export type SectionState = "complete" | "in_progress" | "not_started" | "locked";

const isUndertaking = (s: Section) => s.questions.length > 0 && s.questions.every((q) => q.type === "undertaking" || q.type === "affirmation");

export function sectionState(s: Section, a: Answers, needsClient: boolean, all: Section[]): SectionState {
  if (s.synthetic) return "complete";
  const visible = s.questions.filter((q) => isVisible(q, a));
  if (isUndertaking(s)) {
    const othersDone = all.filter((x) => x !== s && !isUndertaking(x)).every((x) => sectionState(x, a, needsClient, all) === "complete");
    if (!othersDone) return "locked";
    return visible.every((q) => isAnswered(q, a, needsClient)) ? "complete" : "in_progress";
  }
  const answerable = visible.filter((q) => q.type !== "holdings_table" && q.type !== "file_upload");
  if (answerable.length === 0) return "complete";
  if (answerable.every((q) => isAnswered(q, a, needsClient))) return "complete";
  const touched = answerable.some((q) => a[q.code] !== undefined && a[q.code] !== null && a[q.code] !== "");
  return touched ? "in_progress" : "not_started";
}

export function progress(all: Section[], a: Answers, needsClient: boolean): { done: number; total: number } {
  return { done: all.filter((s) => sectionState(s, a, needsClient, all) === "complete").length, total: all.length };
}

/** Everything answered, undertaking and affirmation ticked (R32). */
export function canSubmit(all: Section[], a: Answers, needsClient: boolean): boolean {
  return all.every((s) => sectionState(s, a, needsClient, all) === "complete");
}

/** Number of top-level questions and how many are answered, for "4 questions · 2 answered". */
export function questionCount(s: Section, a: Answers, needsClient: boolean): { total: number; answered: number } {
  const top = s.questions.filter((q) => !q.parent_code && q.type !== "holdings_table");
  return { total: top.length, answered: top.filter((q) => a[q.code] !== undefined && a[q.code] !== null && a[q.code] !== "" && isAnswered(q, a, needsClient)).length };
}

/** "any entity of this client group" → "Indrayani Motors Ltd or Indrayani Components Pvt Ltd". */
export function groupWording(text: string, entities: string[]): string {
  if (entities.length === 0) return text;
  const names = entities.length === 1 ? entities[0] : `${entities.slice(0, -1).join(", ")} or ${entities.at(-1)}`;
  return text.replace(/any entity of this client group/g, names);
}

/** Keep only answers to questions that are still visible (a No hides the details again). */
export function cleanAnswers(questions: Question[], a: Answers): Answers {
  const out: Answers = {};
  for (const q of questions) {
    if (!isVisible(q, a)) continue;
    if (a[q.code] !== undefined && a[q.code] !== "") out[q.code] = a[q.code];
    if (isTriggered(q, a) && a[clientKey(q.code)]) out[clientKey(q.code)] = a[clientKey(q.code)];
  }
  return out;
}
