import { useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { LoaderCircle, LogIn, MailCheck, UserPlus } from "lucide-react";
import { z } from "zod";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/login")({
  validateSearch: (search): { next?: string } => {
    const next = search["next"];
    return typeof next === "string" && next.startsWith("/") && !next.startsWith("//") ? { next } : {};
  },
  head: () => ({ meta: [
    { title: "Student Login or Sign Up | Gyan Gurucull" },
    { name: "description", content: "Sign in to unlock complete MCQ courses and manage your Gyan Gurucull learning access." },
    { property: "og:title", content: "Gyan Gurucull Student Login" },
    { property: "og:description", content: "Access your MCQ course and learning account." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" },
  ] }), component: LoginPage,
});

const credentials = z.object({ email: z.string().trim().email(), password: z.string().min(6, "Password must be at least 6 characters") });

function LoginPage() {
  const { next } = Route.useSearch();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "signup" | "forgot">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  async function goToDestination() { await navigate({ href: next || "/", replace: true }); }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mode === "forgot") {
      if (!credentials.shape.email.safeParse(email).success) { toast.error("Enter a valid email"); return; }
      setLoading(true);
      const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), { redirectTo: `${window.location.origin}/reset-password` });
      setLoading(false);
      if (error) { toast.error(error.message); return; }
      setMessage("Check your email for a secure password-reset link.");
      return;
    }
    const parsed = credentials.safeParse({ email, password });
    if (!parsed.success) { toast.error(parsed.error.issues[0]?.message || "Check your details"); return; }
    if (mode === "signup" && fullName.trim().length < 2) { toast.error("Enter your full name"); return; }
    setLoading(true);
    if (mode === "login") {
      const { error } = await supabase.auth.signInWithPassword({ email: parsed.data.email, password: parsed.data.password });
      setLoading(false);
      if (error) { toast.error(error.message); return; }
      toast.success("Welcome back!");
      await goToDestination();
    } else {
      const { data, error } = await supabase.auth.signUp({ email: parsed.data.email, password: parsed.data.password, options: { data: { full_name: fullName.trim() }, emailRedirectTo: window.location.origin } });
      setLoading(false);
      if (error) { toast.error(error.message); return; }
      if (!data.session) { setMessage("Check your email to confirm your account, then sign in."); return; }
      toast.success("Your account is ready!");
      await goToDestination();
    }
  }

  return <><PageHeader eyebrow="Your learning account" title={mode === "signup" ? "Join Gyan Gurucull" : mode === "forgot" ? "Reset your password" : "Welcome back"} description={mode === "signup" ? "Create an account to unlock complete MCQ courses and track your access." : "Sign in to continue your taxation practice."} /><section className="section-shell py-10"><div className="surface-card mx-auto max-w-lg p-6 md:p-8">{message ? <div className="py-8 text-center"><MailCheck className="mx-auto size-14 text-primary" /><p className="mt-4 font-display text-xl font-bold text-navy">{message}</p><Button variant="outline" className="mt-6" onClick={() => { setMessage(""); setMode("login"); }}>Back to login</Button></div> : <><div className="grid grid-cols-2 rounded-xl bg-muted p-1"><button type="button" onClick={() => setMode("login")} className={`min-h-11 rounded-lg font-semibold ${mode === "login" ? "bg-background text-primary shadow-sm" : "text-muted-foreground"}`}>Login</button><button type="button" onClick={() => setMode("signup")} className={`min-h-11 rounded-lg font-semibold ${mode === "signup" ? "bg-background text-primary shadow-sm" : "text-muted-foreground"}`}>Sign Up</button></div><form onSubmit={submit} className="mt-6 space-y-5">{mode === "signup" && <label className="block"><span className="field-label">Full name</span><input className="form-field" value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" required /></label>}<label className="block"><span className="field-label">Email</span><input className="form-field" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></label>{mode !== "forgot" && <label className="block"><span className="field-label">Password</span><input className="form-field" type="password" minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} required /></label>}<Button type="submit" size="lg" className="w-full" disabled={loading}>{loading ? <LoaderCircle className="animate-spin" /> : mode === "signup" ? <UserPlus /> : <LogIn />} {loading ? "Please wait…" : mode === "signup" ? "Create account" : mode === "forgot" ? "Send reset link" : "Login"}</Button>{mode === "login" && <button type="button" onClick={() => setMode("forgot")} className="mx-auto block min-h-11 text-sm font-semibold text-primary hover:underline">Forgot password?</button>}</form></>}</div></section></>;
}
