export type AnswerOption = "A" | "B" | "C" | "D";
export type QuizQuestion = { id: string; question: string; options: Record<AnswerOption, string> };
export type QuizAttempt = { attemptId: string; isPaid: boolean; questions: QuizQuestion[]; guestToken?: string };
export type QuizResult = {
  total: number; attempted: number; correct: number; wrong: number; unattempted: number; score: number;
  attemptNo?: number; timeTakenSeconds?: number; submittedAt?: string;
  details: (QuizQuestion & { selected: AnswerOption | null; correct: AnswerOption; explanation: string; isCorrect: boolean })[];
};
