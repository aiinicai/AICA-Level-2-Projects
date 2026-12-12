import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { BellRing, CheckCircle2, LoaderCircle, MailCheck } from "lucide-react";
import { z } from "zod";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/subscribe")({
  head: () => ({ meta: [
    { title: "Free Taxation Updates | Gyan Gurucull" },
    { name: "description", content: "Subscribe for free taxation learning updates, resources and news from Gyan Gurucull." },
    { property: "og:title", content: "Subscribe to Gyan Gurucull" },
    { property: "og:description", content: "Get useful taxation updates and learning resources in your inbox." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" },
  ] }), component: SubscribePage,
});

const subscriberSchema = z.object({ name: z.string().trim().min(2), email: z.string().trim().email(), phone: z.string().trim().regex(/^\d{10}$/) });

function SubscribePage() {
  const [form, setForm] = useState({ name: "", email: "", phone: "" });
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const parsed = subscriberSchema.safeParse(form);
    if (!parsed.success) { toast.error("Enter your name, a valid email and a 10-digit phone number."); return; }
    setSubmitting(true);
    const { error } = await supabase.from("subscribers").insert({ name: parsed.data.name, email: parsed.data.email.toLowerCase(), phone: parsed.data.phone });
    setSubmitting(false);
    if (error?.code === "23505") { setSuccess("You're already subscribed with us. Thank you!"); return; }
    if (error) { toast.error(error.message); return; }
    setSuccess("You’re on the list! Watch your inbox for useful learning updates.");
    setForm({ name: "", email: "", phone: "" });
  }

  return <><PageHeader eyebrow="Free learning updates" title="Stay one chapter ahead." description="Subscribe for useful taxation resources, important updates and fresh practice material from Gyan Gurucull." /><section className="section-shell py-10"><div className="surface-card mx-auto grid max-w-4xl overflow-hidden md:grid-cols-[.8fr_1.2fr]"><div className="bg-hero-pattern flex flex-col justify-center p-8"><BellRing className="size-12 text-primary" /><h2 className="mt-5 font-display text-2xl font-bold text-navy">Useful updates. No noise.</h2><p className="mt-3 text-sm leading-relaxed text-muted-foreground">Your details are used only for Gyan Gurucull updates and are visible only to the admin.</p></div><div className="p-6 md:p-8">{success ? <div className="flex h-full min-h-72 flex-col items-center justify-center text-center"><CheckCircle2 className="size-14 text-primary" /><h2 className="mt-4 font-display text-2xl font-bold text-navy">{success}</h2><Button variant="outline" className="mt-6" onClick={() => setSuccess("")}>Subscribe someone else</Button></div> : <form onSubmit={submit} className="space-y-5"><label className="block"><span className="field-label">Name</span><input className="form-field" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoComplete="name" required /></label><label className="block"><span className="field-label">Email</span><input type="email" className="form-field" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="email" required /></label><label className="block"><span className="field-label">Phone</span><input type="tel" inputMode="numeric" maxLength={10} className="form-field" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value.replace(/\D/g, "") })} autoComplete="tel" required /></label><Button type="submit" size="lg" className="w-full" disabled={submitting}>{submitting ? <LoaderCircle className="animate-spin" /> : <MailCheck />} {submitting ? "Subscribing…" : "Subscribe for free"}</Button></form>}</div></div></section></>;
}
