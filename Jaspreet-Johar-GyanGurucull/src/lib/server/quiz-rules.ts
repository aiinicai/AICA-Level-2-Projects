import type { AnswerOption, QuizQuestion, QuizResult } from "@/lib/quiz-types";
export const answerOptions: AnswerOption[] = ["A", "B", "C", "D"];
export type SnapshotQuestion = QuizQuestion & { correct: AnswerOption; explanation: string };
export function shuffle<T>(items: readonly T[], random: () => number = Math.random): T[] {
  const result = [...items];
  for (let index = result.length - 1; index > 0; index -= 1) {
    const target = Math.floor(random() * (index + 1));
    const a = result[index]; const b = result[target];
    if (a === undefined || b === undefined) continue;
    result[index] = b; result[target] = a;
  }
  return result;
}
export function shuffleQuestionOptions(question: SnapshotQuestion, random: () => number = Math.random): SnapshotQuestion {
  // Letter-dependent and positional choices must remain semantically intact.
  const content = [question.question, ...Object.values(question.options)].join(" ");
  if (/\b[B-D]\b|\([a-d]\)|\b(?:option|statement|choice|answer)s?\s*\(?[a-d]\b|\b[a-d]\s*(?:and|or|only)\b|\b(?:above|below|first|second|third|fourth|both|neither)\b/i.test(content)) return question;
  const order = shuffle(answerOptions, random);
  const nextOptions = { ...question.options }; let correct = question.correct;
  answerOptions.forEach((label, index) => { const original = order[index]; if (!original) return; nextOptions[label] = question.options[original]; if (original === question.correct) correct = label; });
  return { ...question, options: nextOptions, correct };
}
export function scoreQuestions(questions: SnapshotQuestion[], answers: Record<string, AnswerOption>): QuizResult {
  const details = questions.map((question) => { const selected = answers[question.id] || null; return { ...question, selected, isCorrect: selected !== null && selected === question.correct }; });
  const attempted = details.filter((question) => question.selected !== null).length;
  const correct = details.filter((question) => question.isCorrect).length;
  return { total: details.length, attempted, correct, wrong: attempted - correct, unattempted: details.length - attempted, score: details.length ? Math.round(correct / details.length * 100) : 0, details };
}
export function resultPayload(result: QuizResult, selection: { course: string; subject: string; chapter: string }, identity: { name: string; email: string }) {
  return { student_name: identity.name, student_email: identity.email, ...selection, questions: result.details.map((question, index) => ({ no: index + 1, question: question.question, options: question.options, subject: selection.subject, chapter: selection.chapter, student_answer: question.selected || "", correct_answer: question.correct, is_correct: question.isCorrect, reason: question.explanation })) };
}
