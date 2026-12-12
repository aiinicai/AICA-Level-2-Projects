import { describe, expect, it, vi } from "vitest";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { Database } from "@/integrations/supabase/types";
import { notifyAttemptResult, scoreAttempt, startAttempt } from "@/lib/server/quiz.server";
const identity = { name: "Student", email: "student@example.com" };
const selection = { course: "CA Inter", subject: "Income Tax", chapter: "Definitions" };
const id = "00000000-0000-4000-8000-000000000001";
const guestToken = "00000000-0000-4000-8000-000000000002";
const question = { id, question: "Which amount is taxable?", options: { A: "100", B: "200", C: "300", D: "400" }, correct: "C", explanation: "The amount is 300." };
function client(results: { data: unknown; error: unknown }[]) {
  let current = { data: null as unknown, error: null as unknown };
  const chain = { select: vi.fn(), eq: vi.fn(), is: vi.fn(), update: vi.fn(), insert: vi.fn(), order: vi.fn(), range: vi.fn(), single: vi.fn(), maybeSingle: vi.fn(), then: vi.fn() };
  for (const key of ["select", "eq", "is", "update", "insert", "order"] as const) chain[key].mockImplementation(() => chain);
  for (const key of ["range", "single", "maybeSingle"] as const) chain[key].mockImplementation(async () => current);
  chain.then.mockImplementation((resolve: (value: unknown) => unknown) => Promise.resolve(current).then(resolve));
  const from = vi.fn(() => { current = results.shift() || { data: null, error: null }; return chain; });
  const rpc = vi.fn(async (_name: string, _args: unknown) => ({ data: { attempt_no: 2, time_taken_seconds: 412, submitted_at: "2026-12-10T07:38:00Z" }, error: null }));
  return { db: { from, rpc } as unknown as SupabaseClient<Database>, chain, from, rpc };
}
describe("Private MCQ attempts and saved result emails", () => {
  it("returns only five free questions with no correct answers or explanations", async () => {
    const library = Array.from({ length: 6 }, (_, index) => ({ id: `00000000-0000-4000-8000-${String(index + 1).padStart(12,"0")}`, question: question.question, option_a: "100", option_b: "200", option_c: "300", option_d: "400", correct_option: "C", explanation: question.explanation }));
    const mock = client([{ data: library, error: null }, { data: { id }, error: null }]);
    const result = await startAttempt(mock.db, selection, null, false, identity);
    expect(result.questions).toHaveLength(5); expect(result.guestToken).toMatch(/^[0-9a-f-]{36}$/);
    for (const item of result.questions) { expect(item).not.toHaveProperty("correct"); expect(item).not.toHaveProperty("explanation"); }
    const snapshot = mock.chain.insert.mock.calls[0]?.[0];
    expect(snapshot).toMatchObject({ user_id: null, student_email: identity.email, is_paid: false });
    expect(snapshot.question_snapshot).toHaveLength(5);
  });
  it("allows all chapter questions on each paid start with no attempt cap", async () => {
    const library = Array.from({ length: 7 }, (_, index) => ({ id: `00000000-0000-4000-8000-${String(index + 1).padStart(12,"0")}`, question: question.question, option_a: "100", option_b: "200", option_c: "300", option_d: "400", correct_option: "C", explanation: question.explanation }));
    const mock = client([{ data: library, error: null }, { data: { id }, error: null }, { data: library, error: null }, { data: { id: guestToken }, error: null }]);
    expect((await startAttempt(mock.db, selection, "student-id", true, identity)).questions).toHaveLength(7);
    expect((await startAttempt(mock.db, selection, "student-id", true, identity)).questions).toHaveLength(7);
  });
  it("rejects another student's attempt before scoring or saving", async () => { const mock = client([{ data: { user_id: "other-student" }, error: null }]); await expect(scoreAttempt(mock.db, id, {}, "student-id", true)).rejects.toThrow("belongs to another account"); expect(mock.rpc).not.toHaveBeenCalled(); });
  it("requires the guest token for anonymous results", async () => { const mock = client([{ data: { user_id: null, guest_token: guestToken }, error: null }]); await expect(scoreAttempt(mock.db, id, {}, null, false, "wrong-token")).rejects.toThrow("belongs to another account"); expect(mock.rpc).not.toHaveBeenCalled(); });
  it("saves the score and returns the next sequential attempt number from the atomic recorder", async () => {
    const created = new Date(Date.now() - 412_000).toISOString();
    const mock = client([{ data: { ...selection, id, user_id: "student-id", created_at: created, submitted_at: null, question_snapshot: [question], student_name: identity.name, student_email: identity.email }, error: null }]);
    const result = await scoreAttempt(mock.db, id, { [id]: "C" }, "student-id", true);
    expect(result).toMatchObject({ score: 100, correct: 1, attemptNo: 2, timeTakenSeconds: 412, submittedAt: "2026-12-10T07:38:00Z" });
    expect(mock.rpc).toHaveBeenCalledWith("record_mcq_submission", expect.objectContaining({ p_attempt_id: id, p_score: 100, p_total: 1, p_time: 412, p_payload: expect.objectContaining({ student_email: identity.email }) }));
  });
  it.each([true, false])("sends the stored exact result payload for a paid=%s submission", async (paid) => {
    const payload = { student_name: identity.name, student_email: identity.email, ...selection, attempt_no: 2, time_taken_seconds: 412, submitted_at: "2026-12-10T07:38:00Z", questions: [{ no: 1, question: question.question, options: question.options, subject: selection.subject, chapter: selection.chapter, student_answer: "C", correct_answer: "C", is_correct: true, reason: question.explanation }] };
    const mock = client([{ data: { id, user_id: "student-id", submitted_at: payload.submitted_at, result_payload: payload, result_notified_at: null }, error: null }, { data: { id }, error: null }]);
    const request = vi.fn<typeof fetch>(async () => new Response(null, { status: 200 })); vi.stubGlobal("fetch", request);
    try { await expect(notifyAttemptResult(mock.db, id, "student-id", paid, "test-key")).resolves.toEqual({ sent: true }); const call = request.mock.calls[0]; if (!call) throw new Error("Missing result webhook"); expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-mcq-result"); expect(JSON.parse(String(call[1]?.body))).toEqual(payload); expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-key"); } finally { vi.unstubAllGlobals(); }
  });
  it("does not resend an already notified result", async () => { const mock = client([{ data: { id, user_id: "student-id", submitted_at: "2026-12-10T07:38:00Z", result_payload: {}, result_notified_at: "2026-12-10T07:38:00Z" }, error: null }]); const request = vi.fn<typeof fetch>(); vi.stubGlobal("fetch", request); try { await expect(notifyAttemptResult(mock.db, id, "student-id", true, "test-key")).resolves.toEqual({ sent: false }); expect(request).not.toHaveBeenCalled(); } finally { vi.unstubAllGlobals(); } });
});
