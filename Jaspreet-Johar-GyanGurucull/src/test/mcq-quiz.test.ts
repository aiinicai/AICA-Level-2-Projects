import { describe, expect, it } from "vitest";
import { shuffle, shuffleQuestionOptions, scoreQuestions, resultPayload, type SnapshotQuestion } from "@/lib/server/quiz-rules";
const first: SnapshotQuestion = { id: "00000000-0000-4000-8000-000000000001", question: "Which amount applies?", options: { A: "100", B: "200", C: "300", D: "400" }, correct: "C", explanation: "The amount is 300." };
const second = { ...first, id: "00000000-0000-4000-8000-000000000002" };
describe("MCQ repeat attempts and result payload", () => {
  it("shuffles question order freshly with no question lost", () => { const a = shuffle([1,2,3,4], () => 0); const b = shuffle([1,2,3,4], () => 0.99); expect(a).not.toEqual(b); expect([...a].sort()).toEqual([1,2,3,4]); });
  it("shuffles eligible options while keeping the correct answer mapped", () => { const next = shuffleQuestionOptions(first, () => 0); expect(next.options).not.toEqual(first.options); expect(next.options[next.correct]).toBe("300"); });
  it("does not mistake the article A for an option reference", () => { const next = shuffleQuestionOptions({ ...first, question: "A trader earns which amount?" }, () => 0); expect(next.options).not.toEqual(first.options); });
  it("leaves letter-dependent options in place", () => { const dependent = { ...first, question: "Which statement is correct, A or B?" }; expect(shuffleQuestionOptions(dependent, () => 0)).toEqual(dependent); });
  it("leaves positional choices in place", () => { const dependent = { ...first, options: { ...first.options, D: "All of the above" } }; expect(shuffleQuestionOptions(dependent, () => 0)).toEqual(dependent); });
  it("scores unanswered questions as unattempted rather than correct", () => { expect(scoreQuestions([first,second], { [first.id]: "C" })).toMatchObject({ total: 2, attempted: 1, correct: 1, wrong: 0, unattempted: 1, score: 50 }); });
  it("emails every question in the displayed order including empty skipped answers", () => {
    const result = scoreQuestions([second, first], { [first.id]: "B" });
    const payload = resultPayload(result, { course: "CA Inter", subject: "Income Tax", chapter: "Definitions" }, { name: "Student", email: "student@example.com" });
    expect(payload).toMatchObject({ student_name: "Student", student_email: "student@example.com", course: "CA Inter", subject: "Income Tax", chapter: "Definitions" });
    expect(payload.questions).toEqual([
      { no: 1, question: second.question, options: second.options, subject: "Income Tax", chapter: "Definitions", student_answer: "", correct_answer: "C", is_correct: false, reason: second.explanation },
      { no: 2, question: first.question, options: first.options, subject: "Income Tax", chapter: "Definitions", student_answer: "B", correct_answer: "C", is_correct: false, reason: first.explanation },
    ]);
  });
});
