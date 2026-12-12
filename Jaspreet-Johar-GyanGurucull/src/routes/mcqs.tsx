import { useEffect, useState } from "react";
import { useServerFn } from "@tanstack/react-start";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookOpenCheck, Check, ChevronRight, LoaderCircle, LockKeyhole, Play, RefreshCw, Unlock } from "lucide-react";
import { toast } from "sonner";
import { chapters, courses, subjects, type Course, type Subject } from "@/lib/course-data";
import { getMyPurchases, startFreeQuiz, startMemberQuiz, unlockMcqCourse } from "@/lib/mcqs.functions";
import { formatMcqExpiry, hasMcqAccess, mcqPaymentSchema } from "@/lib/mcq-access";
import type { QuizAttempt } from "@/lib/quiz-types";
import { useCurrentUser } from "@/lib/use-current-user";
import { PageHeader } from "@/components/page-header";
import { QuizEngine } from "@/components/quiz-engine";
import { UpiPayment } from "@/components/upi-payment";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const Route = createFileRoute("/mcqs")({
  head: () => ({ meta: [
    { title: "Taxation MCQs & 15-Day Course Access | Gyan Gurucull" },
    { name: "description", content: "Practise five free MCQs per chapter or unlock unlimited course attempts for 15 days after payment confirmation, with explained results." },
    { property: "og:title", content: "Taxation MCQs — Gyan Gurucull" },
    { property: "og:description", content: "Free Income Tax and GST chapter practice, explained results and confirmed 15-day course access." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" },
  ] }), component: McqsPage,
});
const paymentNotice = "You will get 15 days from the moment your payment is confirmed to complete all tests of this course. You can attempt each test as many times as you like in this period. After 15 days you must pay again to continue.";
const pendingNotice = "Thank you. We are confirming your payment with the bank. This usually takes a few minutes. Your MCQs will unlock automatically and you will get a confirmation email.";

function McqsPage() {
  const { data: user, isLoading: userLoading } = useCurrentUser();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const getPurchases = useServerFn(getMyPurchases);
  const startFree = useServerFn(startFreeQuiz);
  const startMember = useServerFn(startMemberQuiz);
  const submitPurchase = useServerFn(unlockMcqCourse);
  const [course, setCourse] = useState<Course | null>(null);
  const [subject, setSubject] = useState<Subject | null>(null);
  const [chapter, setChapter] = useState("");
  const [attempt, setAttempt] = useState<QuizAttempt | null>(null);
  const [loadingChapter, setLoadingChapter] = useState("");
  const [unlockOpen, setUnlockOpen] = useState(false);
  const [paymentRef, setPaymentRef] = useState("");
  const [unlocking, setUnlocking] = useState(false);
  const [paymentError, setPaymentError] = useState("");
  const [savedPurchase, setSavedPurchase] = useState<string | null>(null);
  const [guestChapter, setGuestChapter] = useState("");
  const [guest, setGuest] = useState({ name: "", email: "" });
  const [guestError, setGuestError] = useState("");
  const [now, setNow] = useState(0);
  useEffect(() => {
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    const saved = sessionStorage.getItem("mcq-selected-course");
    const chosen = courses.find((item) => item === saved);
    if (chosen) setCourse(chosen);
    sessionStorage.removeItem("mcq-selected-course");
    return () => window.clearInterval(timer);
  }, []);
  const { data: purchases = [], isFetching, error: purchaseError, refetch } = useQuery({ queryKey: ["my-purchases", user?.id], queryFn: () => getPurchases(), enabled: Boolean(user), staleTime: 0, refetchInterval: 5_000, refetchOnWindowFocus: "always" });
  const active = course ? purchases.filter((purchase) => hasMcqAccess(purchase, course, now || Date.now())).sort((a, b) => Date.parse(b.access_until || "") - Date.parse(a.access_until || ""))[0] : undefined;
  const unlocked = Boolean(active);
  const pending = purchases.find((purchase) => purchase.course === course && purchase.status === "pending");
  const expired = !unlocked && purchases.some((purchase) => purchase.course === course && (purchase.status === "expired" || (purchase.status === "active" && !hasMcqAccess(purchase, course || "", now || Date.now()))));
  const paymentPending = !unlocked && Boolean(pending || savedPurchase);
  const paymentValid = course && mcqPaymentSchema.safeParse({ course, paymentRef }).success;

  async function beginQuiz(selectedChapter: string, guestReady = false) {
    if (!course || !subject) return;
    if (!user && !guestReady) { setGuestChapter(selectedChapter); setGuestError(""); return; }
    setChapter(selectedChapter); setLoadingChapter(selectedChapter);
    try {
      const selection = { course, subject, chapter: selectedChapter };
      const data = user ? await startMember({ data: { selection, paid: unlocked } }) : await startFree({ data: { selection, identity: guest } });
      setGuestChapter(""); setAttempt(data);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) { const message = error instanceof Error ? error.message : "Could not start the quiz"; if (!user) setGuestError(message); else toast.error(message); }
    finally { setLoadingChapter(""); }
  }
  async function unlock() {
    if (!course || !paymentValid || unlocking) return;
    setUnlocking(true); setPaymentError("");
    try {
      const result = await submitPurchase({ data: { course, paymentRef } });
      if (!result.success) { setPaymentError(result.error); return; }
      setSavedPurchase(result.purchaseId); setPaymentRef("");
      await queryClient.invalidateQueries({ queryKey: ["my-purchases", user?.id] });
    } catch (error) { setPaymentError(error instanceof Error ? error.message : "Could not save the payment details"); }
    finally { setUnlocking(false); }
  }
  async function checkStatus() { const result = await refetch(); if (result.error) setPaymentError("Could not check payment status. Please try again."); }
  function showUnlock() {
    if (!user) { if (course) sessionStorage.setItem("mcq-selected-course", course); void navigate({ to: "/login", search: { next: "/mcqs" } }); return; }
    setSavedPurchase(null); setPaymentError(""); setPaymentRef(""); setUnlockOpen(true);
  }
  function back() { if (attempt) { setAttempt(null); return; } if (subject) { setSubject(null); return; } setCourse(null); }
  const unlockAction = course && !unlocked ? <div className="mt-7 border-t pt-6 text-center"><h2 className="font-display text-xl font-bold text-navy">{expired ? `Your 15 days for ${course} have ended. Pay Rs 499 again to continue.` : `Unlock all ${course} MCQs for Rs 499. You get 15 days to complete the tests.`}</h2><Button variant="gold" className="mt-4" onClick={showUnlock} disabled={userLoading}><LockKeyhole /> {paymentPending ? "Check payment status" : "Unlock all MCQs"}</Button></div> : null;

  return <>
    <PageHeader eyebrow="Practice with purpose" title="Chapter-wise MCQs" description="Income Tax & GST · CA Inter, CS Executive and CMA Inter" />
    <div className="section-shell pt-6"><div className="flex flex-wrap items-center gap-2 text-sm"><Button variant="ghost" className="px-0" onClick={() => { setCourse(null); setSubject(null); setAttempt(null); }}>Course</Button>{course && <><ChevronRight className="size-4 text-muted-foreground" /><span className="font-semibold">{course}</span></>}{subject && <><ChevronRight className="size-4 text-muted-foreground" /><span className="font-semibold">{subject}</span></>}{chapter && attempt && <><ChevronRight className="size-4 text-muted-foreground" /><span className="break-words font-semibold">{chapter}</span></>}</div>{(course || attempt) && <Button variant="ghost" size="sm" className="mt-2 px-0" onClick={back}><ArrowLeft /> Back</Button>}
    {active?.access_until && <p role="status" className="mt-4 border-l-4 border-success bg-success/10 p-4 text-sm font-semibold text-success-foreground">Access valid until {formatMcqExpiry(active.access_until)} ({Math.max(0, Math.ceil((Date.parse(active.access_until) - now) / 86_400_000))} days left)</p>}
    {course && expired && !attempt && <p className="mt-4 border-l-4 border-warning bg-warning/10 p-4 text-sm font-semibold">Your 15 days for {course} have ended. Pay Rs 499 again to continue.</p>}
    {purchaseError && <p role="alert" className="mt-4 text-sm text-destructive">Could not check paid access. Free MCQs remain available. <Button variant="outline" size="sm" onClick={() => void refetch()}><RefreshCw /> Retry</Button></p>}
    </div>
    {attempt ? <QuizEngine key={attempt.attemptId} attempt={attempt} onComplete={() => undefined} onRetry={() => beginQuiz(chapter, Boolean(attempt.guestToken))} onChooseAnother={() => setAttempt(null)} resultAction={!attempt.isPaid ? unlockAction : undefined} /> : !course ? <section className="section-shell py-8"><h2 className="font-display text-xl font-bold text-navy">1. Choose your course</h2><div className="mt-5 grid gap-5 md:grid-cols-3">{courses.map((item, index) => <Button variant="outline" key={item} onClick={() => { setCourse(item); setSavedPurchase(null); }} className="surface-card card-lift flex h-auto min-h-52 flex-col items-start justify-start whitespace-normal p-6 text-left"><span className="flex size-12 items-center justify-center rounded-lg bg-sky font-display text-xl font-bold text-primary">0{index + 1}</span><h3 className="mt-5 font-display text-2xl font-bold text-navy">{item}</h3><p className="mt-2 text-sm font-normal text-muted-foreground">Income Tax & GST · Free practice available</p><span className="mt-5 flex items-center gap-1 text-sm font-bold text-primary">Choose course <ChevronRight className="size-4" /></span></Button>)}</div></section> : !subject ? <section className="section-shell py-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center"><h2 className="font-display text-xl font-bold text-navy">2. Choose a subject</h2>{unlocked ? <span className="status-badge bg-success text-success-foreground"><Unlock className="mr-1 size-3" /> All MCQs unlocked</span> : <Button variant="gold" onClick={showUnlock} disabled={userLoading}><LockKeyhole /> {paymentPending ? "Check payment status" : `Unlock all ${course} MCQs · ₹499`}</Button>}</div><div className="mt-5 grid gap-5 md:grid-cols-2">{subjects.map((item) => <Button variant="outline" key={item} onClick={() => setSubject(item)} className="surface-card card-lift flex h-auto min-h-44 flex-col items-start justify-start whitespace-normal p-6 text-left"><BookOpenCheck className="size-9 text-primary" /><h3 className="mt-4 font-display text-2xl font-bold text-navy">{item}</h3><p className="mt-2 text-sm font-normal text-muted-foreground">{chapters[item].length} chapters · {unlocked ? "All questions" : "5 free random questions per chapter"}</p></Button>)}</div></section> : <section className="section-shell py-8"><div className="flex flex-col justify-between gap-4 md:flex-row md:items-center"><div><h2 className="font-display text-xl font-bold text-navy">3. Choose a chapter</h2><p className="mt-1 text-sm text-muted-foreground">{unlocked ? "All questions · Unlimited attempts" : "5 free random questions per chapter"}</p></div>{!unlocked && <Button variant="gold" onClick={showUnlock} disabled={userLoading}><LockKeyhole /> {paymentPending ? "Check payment status" : "Unlock all MCQs · ₹499"}</Button>}</div><div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{chapters[subject].map((item, index) => <Button variant="outline" key={item} disabled={Boolean(loadingChapter) || userLoading} onClick={() => beginQuiz(item)} className="surface-card card-lift flex h-auto min-h-40 flex-col items-start justify-start whitespace-normal p-5 text-left"><span className="text-xs font-bold uppercase tracking-widest text-primary">Chapter {index + 1}</span><h3 className="mt-2 font-display text-lg font-bold leading-snug text-navy">{item}</h3><span className="mt-4 flex items-center gap-2 text-sm font-semibold text-primary">{loadingChapter === item ? <LoaderCircle className="size-4 animate-spin" /> : unlocked ? <Unlock className="size-4" /> : <Play className="size-4" />}{loadingChapter === item ? "Preparing…" : unlocked ? "Start full quiz" : "Start 5 free MCQs"}</span></Button>)}</div>{unlockAction}</section>}
    <Dialog open={unlockOpen} onOpenChange={(open) => { if (!unlocking) setUnlockOpen(open); }}><DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-lg"><DialogHeader><DialogTitle className="font-display text-2xl text-navy">Unlock all {course} MCQs</DialogTitle><DialogDescription>₹499 · 15 days from payment confirmation · Unlimited attempts</DialogDescription></DialogHeader>{unlocked && active?.access_until ? <div className="text-center"><Unlock className="mx-auto size-12 text-success" /><p className="mt-3 font-semibold">Your course is unlocked.</p><p className="mt-2 text-sm">Access valid until {formatMcqExpiry(active.access_until)}</p><Button className="mt-5" onClick={() => setUnlockOpen(false)}><Play /> Continue to MCQs</Button></div> : paymentPending ? <div><p className="leading-relaxed">{pendingNotice}</p><Button variant="outline" className="mt-5 w-full" disabled={isFetching} onClick={checkStatus}>{isFetching ? <LoaderCircle className="animate-spin" /> : <RefreshCw />} Check status</Button></div> : <><UpiPayment amount={499} note="MCQ Course Unlock" /><label className="mt-4 block"><span className="field-label">UPI reference number <span className="text-destructive">*</span></span><input className="form-field" required inputMode="numeric" pattern="[0-9]{12}" minLength={12} maxLength={12} value={paymentRef} onChange={(event) => setPaymentRef(event.target.value.replace(/\D/g, "").slice(0, 12))} /><span className="mt-2 block text-xs text-muted-foreground">12-digit UPI Ref No. shown in your payment app</span></label><p className="mt-4 text-sm leading-relaxed text-muted-foreground">{paymentNotice}</p><Button size="lg" className="mt-5 w-full" onClick={unlock} disabled={unlocking || !paymentValid}>{unlocking ? <LoaderCircle className="animate-spin" /> : <Check />} {unlocking ? "Saving payment…" : "Done"}</Button></>}{paymentError && <p role="alert" className="mt-3 text-sm font-semibold text-destructive">{paymentError}</p>}</DialogContent></Dialog>
    <Dialog open={Boolean(guestChapter)} onOpenChange={(open) => { if (!open && !loadingChapter) setGuestChapter(""); }}><DialogContent><DialogHeader><DialogTitle>Your free MCQ result</DialogTitle><DialogDescription>Result email</DialogDescription></DialogHeader><form onSubmit={(event) => { event.preventDefault(); void beginQuiz(guestChapter, true); }}><label className="block"><span className="field-label">Name</span><input className="form-field" required maxLength={120} value={guest.name} onChange={(event) => setGuest({ ...guest, name: event.target.value })} /></label><label className="mt-4 block"><span className="field-label">Email</span><input className="form-field" type="email" required maxLength={254} value={guest.email} onChange={(event) => setGuest({ ...guest, email: event.target.value })} /></label>{guestError && <p role="alert" className="mt-3 text-sm text-destructive">{guestError}</p>}<Button className="mt-5 w-full" disabled={Boolean(loadingChapter)} type="submit">{loadingChapter ? <LoaderCircle className="animate-spin" /> : <Play />} Start 5 free MCQs</Button></form></DialogContent></Dialog>
  </>;
}
