import type { SupabaseClient } from "@supabase/supabase-js";
import { z } from "zod";
import type { Database, Json } from "@/integrations/supabase/types";
import type { AnswerOption, QuizAttempt } from "@/lib/quiz-types";
import { shuffle, shuffleQuestionOptions, scoreQuestions, resultPayload } from "./quiz-rules";
import { MCQ_RESULT_URL, sendMcqWebhook } from "./mcq-webhooks.server";

type Selection = { course: string; subject: string; chapter: string };
type Identity = { name: string; email: string };
const optionSchema = z.enum(["A", "B", "C", "D"]);
const snapshotSchema = z.array(z.object({ id: z.string().uuid(), question: z.string(), options: z.object({ A: z.string(), B: z.string(), C: z.string(), D: z.string() }), correct: optionSchema, explanation: z.string() }));

export async function startAttempt(supabase: SupabaseClient<Database>, selection: Selection, userId: string | null, paid: boolean, identity: Identity): Promise<QuizAttempt> {
  const library = [];
  for (let from = 0; ; from += 1000) {
    const { data, error } = await supabase.from("mcqs").select("id,question,option_a,option_b,option_c,option_d,correct_option,explanation").eq("course", selection.course).eq("subject", selection.subject).eq("chapter", selection.chapter).order("id").range(from, from + 999);
    if (error) throw error;
    library.push(...data);
    if (data.length < 1000) break;
  }
  if (!library.length) throw new Error("No questions are available in this chapter yet.");
  const selected = shuffle(library).slice(0, paid ? library.length : 5).map((question) => shuffleQuestionOptions({ id: question.id, question: question.question, options: { A: question.option_a, B: question.option_b, C: question.option_c, D: question.option_d }, correct: optionSchema.parse(question.correct_option), explanation: question.explanation }));
  const guestToken = userId ? null : crypto.randomUUID();
  const { data: attempt, error } = await supabase.from("quiz_attempts").insert({ ...selection, user_id: userId, is_paid: paid, question_ids: selected.map(({ id }) => id), question_snapshot: selected as unknown as Json, student_name: identity.name, student_email: identity.email, guest_token: guestToken }).select("id").single();
  if (error) throw error;
  return { attemptId: attempt.id, isPaid: paid, ...(guestToken ? { guestToken } : {}), questions: selected.map(({ id, question, options }) => ({ id, question, options })) };
}

async function ownedAttempt(supabase: SupabaseClient<Database>, attemptId: string, userId: string | null, paid: boolean, guestToken?: string) {
  const { data: attempt, error } = await supabase.from("quiz_attempts").select("*").eq("id", attemptId).eq("is_paid", paid).single();
  if (error) throw new Error("This quiz attempt could not be found.");
  if (userId ? attempt.user_id !== userId : attempt.user_id !== null || !guestToken || attempt.guest_token !== guestToken) throw new Error("This attempt belongs to another account.");
  return attempt;
}

export async function scoreAttempt(supabase: SupabaseClient<Database>, attemptId: string, answers: Record<string, AnswerOption>, userId: string | null, paid: boolean, guestToken?: string) {
  const attempt = await ownedAttempt(supabase, attemptId, userId, paid, guestToken);
  if (attempt.submitted_at) throw new Error("This quiz has already been submitted.");
  const questions = snapshotSchema.parse(attempt.question_snapshot);
  const result = scoreQuestions(questions, answers);
  const elapsed = Math.max(0, Math.floor((Date.now() - Date.parse(attempt.created_at)) / 1000));
  const payload = resultPayload(result, attempt, { name: attempt.student_name || "Student", email: attempt.student_email || "" });
  const { data: summary, error } = await supabase.rpc("record_mcq_submission", { p_attempt_id: attemptId, p_score: result.score, p_total: result.total, p_time: elapsed, p_result: result as unknown as Json, p_payload: payload as unknown as Json });
  if (error) throw new Error("This quiz could not be saved or has already been submitted.");
  return { ...result, attemptNo: summary.attempt_no, timeTakenSeconds: summary.time_taken_seconds, submittedAt: summary.submitted_at };
}

export async function notifyAttemptResult(supabase: SupabaseClient<Database>, attemptId: string, userId: string | null, paid: boolean, webhookKey: string | undefined, guestToken?: string) {
  const attempt = await ownedAttempt(supabase, attemptId, userId, paid, guestToken);
  if (!attempt.submitted_at || !attempt.result_payload || attempt.result_notified_at) return { sent: false };
  const claimedAt = new Date().toISOString();
  const { data: claimed, error } = await supabase.from("quiz_attempts").update({ result_notified_at: claimedAt }).eq("id", attemptId).is("result_notified_at", null).select("id").maybeSingle();
  if (error || !claimed) return { sent: false };
  const sent = await sendMcqWebhook(MCQ_RESULT_URL, attempt.result_payload, webhookKey);
  if (!sent) await supabase.from("quiz_attempts").update({ result_notified_at: null }).eq("id", attemptId).eq("result_notified_at", claimedAt);
  return { sent };
}
