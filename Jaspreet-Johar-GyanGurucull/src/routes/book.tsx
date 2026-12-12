import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { DEFAULT_BOOKING_STATE, INDIAN_STATES_AND_UTS } from "@/lib/indian-states";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { CalendarCheck, CheckCircle2, Clock3, LoaderCircle } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { allSlots, bookingSchema, formatSlot, isSlotBooked, SESSION_FEE, upcomingBookingDates, type BookedSlot } from "@/lib/booking";
import { notifyAdminBooking } from "@/lib/bookings.functions";
import { PageHeader } from "@/components/page-header";
import { UpiPayment } from "@/components/upi-payment";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/book")({
  head: () => ({ meta: [
    { title: "Book a Doubt Session | Gyan Gurucull" },
    { name: "description", content: "Book a 30-minute or one-hour taxation doubt session with CA J S Johar and pay securely by UPI." },
    { property: "og:title", content: "Book a Doubt Session with CA J S Johar" },
    { property: "og:description", content: "Choose an available Tuesday, Wednesday or Thursday slot." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" },
  ] }),
  component: BookPage,
});

function BookPage() {
  const notifyBooking = useServerFn(notifyAdminBooking);
  const dates = useMemo(() => upcomingBookingDates(), []);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [state, setState] = useState<string>(DEFAULT_BOOKING_STATE);
  const [duration, setDuration] = useState<30 | 60>(30);
  const [date, setDate] = useState("");
  const [startTime, setStartTime] = useState("");
  const [paymentRef, setPaymentRef] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState<{ date: string; startTime: string; duration: 30 | 60 } | null>(null);
  const { data: booked = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["booked-slots"],
    staleTime: 0,
    refetchInterval: 5_000,
    refetchOnMount: "always",
    refetchOnWindowFocus: "always",
    refetchOnReconnect: "always",
    queryFn: async () => {
      const { data, error } = await supabase.rpc("get_booked_slots", { p_from: format(new Date(), "yyyy-MM-dd"), p_to: format(dates.at(-1) ?? new Date(), "yyyy-MM-dd") });
      if (error) throw error;
      return data as BookedSlot[];
    },
  });
  const slots = allSlots(duration);
  const selectedSlotBooked = Boolean(date && startTime && isSlotBooked(startTime, duration, date, booked));
  const availabilityUnavailable = isLoading || isError;

  function showFormError(message: string) {
    setFormError(message);
    toast.error(message);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!date) { showFormError("Please choose a preferred date first."); return; }
    if (!startTime) { showFormError("Please choose a preferred time first."); return; }
    if (selectedSlotBooked) { showFormError("That slot was just booked. Please choose another."); return; }
    const parsed = bookingSchema.safeParse({ name, email, phone, state, date, startTime, duration, paymentRef });
    if (!parsed.success) { showFormError(parsed.error.issues[0]?.message || "Please check your details."); return; }
    setSubmitting(true);
    try {
      const availability = await refetch();
      if (availability.isError || !availability.data) throw new Error("Availability could not be checked. Please try again.");
      if (isSlotBooked(parsed.data.startTime, parsed.data.duration, parsed.data.date, availability.data)) {
        setStartTime("");
        throw new Error("That slot was just booked. Please choose another.");
      }
      const { data: booking, error } = await supabase.rpc("create_booking_with_state", {
        p_state: parsed.data.state, p_name: parsed.data.name, p_email: parsed.data.email, p_phone: parsed.data.phone,
        p_date: parsed.data.date, p_start_time: parsed.data.startTime,
        p_duration_minutes: parsed.data.duration, p_payment_ref: parsed.data.paymentRef || "",
      });
      if (error) {
        if (error.message.includes("SLOT_UNAVAILABLE") || error.code === "23505") {
          setStartTime("");
          await refetch();
          throw new Error("That slot was just booked. Please choose another.");
        }
        if (error.message.includes("INVALID_BOOKING_DETAILS")) throw new Error("Please check your details and enter the 12-digit UPI Reference.");
        if (error.message.includes("INVALID_BOOKING")) throw new Error("Please choose a valid available slot.");
        throw error;
      }
      setConfirmed({ date, startTime, duration });
      await refetch();
      // The booking is already saved and confirmed; alert delivery stays silent.
      void notifyBooking({ data: { bookingId: booking.id } }).catch(() => undefined);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) {
      showFormError(error instanceof Error && error.message ? error.message : "Booking could not be saved. Please try again.");
    } finally { setSubmitting(false); }
  }

  if (confirmed) {
    const selectedDate = new Date(`${confirmed.date}T12:00:00`);
    return <section className="section-shell py-14"><div className="surface-card animate-enter-up mx-auto max-w-2xl p-8 text-center md:p-12"><CheckCircle2 className="mx-auto size-16 text-primary" /><p className="eyebrow mt-5">Request received</p><h1 className="mt-3 font-display text-3xl font-bold text-navy md:text-4xl">Thank you, {name}!</h1><p className="mt-4 leading-relaxed text-muted-foreground">Your doubt session request is pending approval. A confirmation will be sent to <strong className="text-foreground">{email}</strong>.</p><div className="mt-7 rounded-2xl bg-sky/50 p-6"><p className="font-display text-xl font-bold text-primary">{format(selectedDate, "EEEE, d MMMM yyyy")}</p><p className="mt-2 text-lg font-semibold">{formatSlot(confirmed.startTime, confirmed.duration)}</p><p className="mt-2 text-sm text-muted-foreground">{confirmed.duration} minutes · ₹{SESSION_FEE[confirmed.duration]}</p></div><div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row"><Button asChild><Link to="/mcqs">Practise MCQs</Link></Button><Button variant="outline" onClick={() => { setConfirmed(null); setDate(""); setStartTime(""); setPaymentRef(""); }}>Book another session</Button></div></div></section>;
  }

  return (
    <>
      <PageHeader eyebrow="One-to-one guidance" title="Book a Doubts Session" description="Choose a convenient slot, pay by UPI, and get personal taxation guidance from CA J S Johar." />
      <form onSubmit={submit} noValidate className="section-shell grid items-start gap-8 py-10 lg:grid-cols-[1.35fr_.65fr]">
        <div className="space-y-8">
          <section className="surface-card p-5 md:p-7"><h2 className="font-display text-xl font-bold text-navy">1. Your details</h2><div className="mt-5 grid gap-5 sm:grid-cols-2"><label><span className="field-label">Name</span><input className="form-field" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" placeholder="Your full name" required /></label><label><span className="field-label">Email</span><input className="form-field" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="you@example.com" required /></label><label className="sm:col-span-2"><span className="field-label">Phone</span><input className="form-field" type="tel" inputMode="numeric" pattern="[0-9]{10}" maxLength={10} value={phone} onChange={(e) => setPhone(e.target.value.replace(/\D/g, ""))} autoComplete="tel" placeholder="10-digit mobile number" required /></label><label className="sm:col-span-2"><span className="field-label">State</span><select className="form-field" value={state} onChange={(event) => setState(event.target.value)} required>{INDIAN_STATES_AND_UTS.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div></section>
          <section className="surface-card p-5 md:p-7"><h2 className="font-display text-xl font-bold text-navy">2. Choose your session</h2><div className="mt-5 grid grid-cols-2 gap-3">{([30, 60] as const).map((minutes) => <button type="button" key={minutes} onClick={() => { setDuration(minutes); setStartTime(""); }} className={`min-h-20 rounded-xl border p-3 text-left transition-colors ${duration === minutes ? "border-primary bg-sky/60 text-primary" : "border-input bg-background"}`}><span className="block font-display font-bold">{minutes === 30 ? "30 minutes" : "1 hour"}</span><span className="mt-1 block text-sm">₹{SESSION_FEE[minutes]}</span></button>)}</div><p className="field-label mt-6">Preferred date <span className="font-normal text-muted-foreground">(Tuesday–Thursday, next 4 weeks)</span></p>{isLoading ? <div className="flex items-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="animate-spin" /> Loading availability…</div> : <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{dates.map((item) => { const value = format(item, "yyyy-MM-dd"); return <button type="button" key={value} onClick={() => { setDate(value); setStartTime(""); }} className={`min-h-14 rounded-xl border px-2 text-sm font-semibold ${date === value ? "border-primary bg-primary text-primary-foreground" : "border-input hover:border-primary hover:bg-sky/40"}`}>{format(item, "EEE, d MMM yyyy")}</button>; })}</div>}
            {isError && <div role="alert" className="mt-4 text-sm text-destructive">Availability could not be loaded. <Button type="button" variant="link" onClick={() => void refetch()}>Retry</Button></div>}
            {date && <div className="mt-6"><p className="field-label">Preferred time</p><div className="grid grid-cols-1 gap-2 sm:grid-cols-2">{slots.map((slot) => { const unavailable = isSlotBooked(slot, duration, date, booked); return <Button variant="outline" type="button" key={slot} disabled={unavailable || availabilityUnavailable || submitting} onClick={() => setStartTime(slot)} className={`h-auto min-h-12 whitespace-normal rounded-xl border px-3 text-sm font-semibold ${unavailable ? "cursor-not-allowed bg-muted text-muted-foreground line-through" : startTime === slot ? "border-primary bg-primary text-primary-foreground" : "hover:border-primary hover:bg-sky/40"}`}>{formatSlot(slot, duration)}{unavailable ? " · Booked" : ""}</Button>; })}</div>{selectedSlotBooked && <p role="alert" className="mt-3 text-sm text-destructive">That slot was just booked. Please choose another.</p>}</div>}
          </section>
        </div>
        <aside className="space-y-5 lg:sticky lg:top-24">
          <div className="rounded-2xl border-2 border-gold bg-warning/55 p-5 text-center"><p className="font-display text-lg font-bold leading-relaxed text-warning-foreground">Fees is FULLY REFUNDABLE if the doubt session is attended and FULLY FORFEITED if not attended.</p></div>
          {date && startTime && !selectedSlotBooked && <div className="rounded-2xl bg-sky/50 p-5 text-sm"><p className="font-bold text-navy">Your session</p><p className="mt-2 flex items-center gap-2"><CalendarCheck className="size-4 text-primary" />{format(new Date(`${date}T12:00:00`), "EEEE, d MMMM yyyy")}</p><p className="mt-2 flex items-center gap-2"><Clock3 className="size-4 text-primary" />{formatSlot(startTime, duration)}</p></div>}
          <UpiPayment amount={SESSION_FEE[duration]} note="Doubt Session" />
          <label className="block"><span className="field-label">UPI Reference <span className="text-destructive">*</span></span><input className="form-field" inputMode="numeric" pattern="[0-9]{12}" minLength={12} maxLength={12} value={paymentRef} onChange={(e) => setPaymentRef(e.target.value.replace(/\D/g, "").slice(0, 12))} placeholder="Enter 12-digit UPI Ref No." required aria-describedby="payment-ref-help" /></label>
          <p id="payment-ref-help" className="-mt-3 text-sm text-muted-foreground">12-digit UPI Ref No. shown in your payment app</p>
          <Button type="submit" size="lg" className="w-full" disabled={submitting || !/^\d{12}$/.test(paymentRef)}>{submitting ? <LoaderCircle className="animate-spin" /> : <CheckCircle2 />} {submitting ? "Saving your request…" : `Done · ₹${SESSION_FEE[duration]}`}</Button>
          {formError && <p role="alert" className="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-sm font-semibold text-destructive">{formError}</p>}
        </aside>
      </form>
    </>
  );
}
