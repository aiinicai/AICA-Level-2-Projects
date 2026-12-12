import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, LoaderCircle, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { useServerFn } from "@tanstack/react-start";
import { submitFreeQuiz, submitMemberQuiz, notifyFreeQuizResult, notifyMemberQuizResult } from "@/lib/mcqs.functions";
import type { ReactNode } from "react";
import type { AnswerOption, QuizAttempt, QuizResult } from "@/lib/quiz-types";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";

const options: AnswerOption[] = ["A", "B", "C", "D"];

export function QuizEngine({ attempt, onComplete, onRetry, onChooseAnother, resultAction }: { resultAction?: ReactNode; attempt: QuizAttempt; onComplete: (result: QuizResult) => void; onRetry: () => void; onChooseAnother: () => void }) {
  const submitFree = useServerFn(submitFreeQuiz);
  const submitMember = useServerFn(submitMemberQuiz);
  const notifyFree = useServerFn(notifyFreeQuizResult);
  const notifyMember = useServerFn(notifyMemberQuizResult);
  const submittingRef = useRef(false);
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, AnswerOption>>({});
  const [pending, setPending] = useState<Set<string>>(new Set());
  const [seconds, setSeconds] = useState(120);
  const [timerKey, setTimerKey] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<QuizResult | null>(null);
  const current = attempt.questions[index];
  const answeredCount = Object.keys(answers).length;
  const radius = 26;
  const circumference = 2 * Math.PI * radius;

  const submit = useCallback(async (automatic = false) => {
    if (submittingRef.current || result) return;
    const unanswered = attempt.questions.length - Object.keys(answers).length;
    if (!automatic && unanswered > 0 && !window.confirm(`You have ${unanswered} pending or unattempted question${unanswered === 1 ? "" : "s"}. They count as unattempted. Submit anyway?`)) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const scored = attempt.guestToken
        ? await submitFree({ data: { attemptId: attempt.attemptId, guestToken: attempt.guestToken, answers } })
        : await submitMember({ data: { attemptId: attempt.attemptId, isPaid: attempt.isPaid, answers } });
      setResult(scored);
      onComplete(scored);
      // Show the saved result immediately; notification failure is logged only on the server.
      if (attempt.guestToken) void notifyFree({ data: { attemptId: attempt.attemptId, guestToken: attempt.guestToken } }).catch(() => undefined);
      else void notifyMember({ data: { attemptId: attempt.attemptId, isPaid: attempt.isPaid } }).catch(() => undefined);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) { toast.error(error instanceof Error ? error.message : "Could not submit quiz"); }
    finally { submittingRef.current = false; setSubmitting(false); }
  }, [answers, attempt, onComplete, result, submitFree, submitMember, notifyFree, notifyMember]);

  const move = useCallback((nextIndex: number) => {
    if (!current) return;
    if (!answers[current.id]) setPending((previous) => new Set(previous).add(current.id));
    if (nextIndex >= attempt.questions.length) { void submit(); return; }
    setIndex(nextIndex);
    setTimerKey((key) => key + 1);
    setSeconds(120);
  }, [answers, attempt.questions.length, current, submit]);

  useEffect(() => {
    if (result || submitting || !current) return;
    const timer = window.setInterval(() => setSeconds((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [current, index, result, submitting, timerKey]);

  useEffect(() => {
    if (seconds === 0 && current && !result && !submitting) {
      if (!answers[current.id]) setPending((previous) => new Set(previous).add(current.id));
      if (index === attempt.questions.length - 1) void submit(true);
      else { setIndex(index + 1); setTimerKey((key) => key + 1); setSeconds(120); }
    }
  }, [answers, attempt.questions.length, current, index, result, seconds, submit, submitting]);

  const scoreCards = useMemo(() => result ? [
    ["Total", result.total], ["Attempted", result.attempted], ["Correct", result.correct], ["Wrong", result.wrong], ["Unattempted", result.unattempted],
  ] : [], [result]);

  if (result) {
    return <section className="section-shell max-w-4xl py-10"><div className="surface-card animate-enter-up p-6 text-center md:p-10"><CheckCircle2 className="mx-auto size-16 text-primary" /><p className="eyebrow mt-4">Quiz complete</p><h1 className="mt-2 font-display text-4xl font-bold text-navy">{result.score}%</h1><p className="mt-2 text-muted-foreground">You answered {result.correct} of {result.total} questions correctly.</p><div className="mt-7 grid grid-cols-2 gap-3 sm:grid-cols-5">{scoreCards.map(([label, value]) => <div key={label} className="rounded-xl bg-sky/40 p-4"><p className="font-display text-2xl font-bold text-primary">{value}</p><p className="mt-1 text-xs font-semibold text-muted-foreground">{label}</p></div>)}</div><div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row"><Button onClick={onRetry}><RotateCcw /> Retry chapter</Button><Button variant="outline" onClick={onChooseAnother}>Choose another chapter</Button></div>{result.attemptNo && <p className="mt-4 text-sm text-muted-foreground">Attempt {result.attemptNo} · {Math.floor((result.timeTakenSeconds || 0) / 60)}m {(result.timeTakenSeconds || 0) % 60}s</p>}{resultAction}</div>{result.details.some((item) => item.selected && !item.isCorrect) && <section className="mt-10"><h2 className="font-display text-2xl font-bold text-navy">Review your wrong answers</h2><div className="mt-5 space-y-5">{result.details.filter((item) => item.selected && !item.isCorrect).map((item, itemIndex) => <article key={item.id} className="surface-card p-5 md:p-6"><h3 className="font-semibold leading-relaxed text-navy">{itemIndex + 1}. {item.question}</h3><div className="mt-4 grid gap-3 text-sm md:grid-cols-2"><div className="rounded-xl bg-destructive/10 p-4"><p className="font-bold text-destructive">Your answer: {item.selected}</p><p className="mt-1">{item.selected ? item.options[item.selected] : ""}</p></div><div className="rounded-xl bg-success/60 p-4"><p className="font-bold text-success-foreground">Correct answer: {item.correct}</p><p className="mt-1">{item.options[item.correct]}</p></div></div><div className="mt-4 rounded-xl bg-sky/40 p-4 text-sm leading-relaxed"><strong>Why:</strong> {item.explanation}</div></article>)}</div></section>}</section>;
  }

  if (!current) return null;
  const selected = answers[current.id];
  return <section className="section-shell max-w-5xl py-8 md:py-10"><div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-center"><div><p className="font-display text-xl font-bold text-navy">Question {index + 1} of {attempt.questions.length}</p><p className="mt-1 text-sm text-muted-foreground">Remaining: {attempt.questions.length - answeredCount}</p></div><div className="flex items-center gap-3"><div className="relative size-16"><svg viewBox="0 0 64 64" className="size-16 -rotate-90" aria-hidden="true"><circle cx="32" cy="32" r={radius} fill="none" strokeWidth="5" className="stroke-secondary" /><circle cx="32" cy="32" r={radius} fill="none" strokeWidth="5" strokeLinecap="round" className="stroke-primary transition-all" strokeDasharray={circumference} strokeDashoffset={circumference * (1 - seconds / 120)} /></svg><span className="absolute inset-0 flex items-center justify-center text-xs font-bold text-primary" aria-label={`${seconds} seconds left`}>{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span></div><span className="text-sm font-semibold text-muted-foreground">2 minutes<br />per question</span></div></div><Progress value={((index + 1) / attempt.questions.length) * 100} className="h-2" />
    <div className="surface-card mt-6 p-5 md:p-8"><h1 className="whitespace-pre-line text-lg font-semibold leading-relaxed text-navy md:text-xl">{current.question}</h1><div className="mt-6 space-y-3">{options.map((option) => <Button variant="outline" type="button" key={option} onClick={() => setAnswers((previous) => { const next = { ...previous }; if (next[current.id] === option) delete next[current.id]; else next[current.id] = option; return next; })} className={`h-auto min-h-14 w-full items-start justify-start whitespace-normal gap-3 rounded-xl border p-4 text-left transition-colors ${selected === option ? "border-primary bg-sky/60 text-primary" : "border-input hover:border-primary/50 hover:bg-sky/25"}`} aria-pressed={selected === option}><span className={`flex size-7 shrink-0 items-center justify-center rounded-lg text-sm font-bold ${selected === option ? "bg-primary text-primary-foreground" : "bg-muted"}`}>{option}</span><span className="whitespace-pre-line leading-relaxed">{current.options[option]}</span></Button>)}</div><div className="mt-7 flex flex-wrap justify-between gap-3"><Button variant="outline" disabled={index === 0} onClick={() => { setIndex(index - 1); setTimerKey((key) => key + 1); setSeconds(120); }}><ArrowLeft /> Back</Button><div className="flex gap-2"><Button variant="secondary" onClick={() => move(index + 1)}>Skip</Button><Button onClick={() => move(index + 1)}>{index === attempt.questions.length - 1 ? "Finish" : "Next"} <ArrowRight /></Button></div></div></div>
    <div className="surface-card mt-6 p-5"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-display font-bold text-navy">Question palette</h2><div className="flex flex-wrap gap-3 text-xs"><span className="flex items-center gap-1"><i className="size-3 rounded-full bg-success" /> Answered</span><span className="flex items-center gap-1"><i className="size-3 rounded-full bg-warning" /> Pending</span><span className="flex items-center gap-1"><i className="size-3 rounded-full bg-primary" /> Current</span></div></div><div className="mt-4 flex flex-wrap gap-2">{attempt.questions.map((question, questionIndex) => { const status = questionIndex === index ? "bg-primary text-primary-foreground" : answers[question.id] ? "bg-success text-success-foreground" : pending.has(question.id) ? "bg-warning text-warning-foreground" : "bg-muted text-muted-foreground"; return <Button variant="secondary" size="icon" type="button" key={question.id} onClick={() => { setIndex(questionIndex); setTimerKey((key) => key + 1); setSeconds(120); }} className={`size-10 rounded-xl text-sm font-bold ${status}`} aria-label={`Go to question ${questionIndex + 1}`}>{questionIndex + 1}</Button>; })}</div><Button variant="gold" className="mt-5 w-full" disabled={submitting} onClick={() => void submit()}>{submitting ? <LoaderCircle className="animate-spin" /> : <CheckCircle2 />} {submitting ? "Calculating result…" : "Submit quiz"}</Button></div>
  </section>;
}
