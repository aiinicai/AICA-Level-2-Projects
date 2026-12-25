import { useEffect, useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { ensureDemo } from "@/lib/demo.functions";
import { DEMO_LOGINS, DEMO_PASSWORD } from "@/lib/demo-people";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const Route = createFileRoute("/login")({
  head: () => ({ meta: [
    { title: "Sign in – RMA MIS" },
    { name: "description", content: "Sign in to RMA MIS or reset your password." },
    { property: "og:title", content: "Sign in – RMA MIS" },
    { property: "og:description", content: "Sign in to RMA MIS or reset your password." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Login,
});

function Login() {
  const { session, loading } = useAuth();
  const navigate = useNavigate();
  const seed = useServerFn(ensureDemo);
  const [demoReady, setDemoReady] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => { if (!loading && session) navigate({ to: "/" }); }, [loading, session, navigate]);
  useEffect(() => {
    seed().then(() => setDemoReady(true)).catch(() => { setDemoReady(true); toast.error("Demo data could not be prepared. Try again in a moment."); });
  }, [seed]);

  async function signIn(e: string, p: string, key: string) {
    setBusy(key);
    const { error } = await supabase.auth.signInWithPassword({ email: e, password: p });
    setBusy(null);
    if (error) toast.error(error.message === "Invalid login credentials" ? "Email or password is incorrect" : error.message);
  }

  async function forgotPassword() {
    if (!email.trim()) { toast.error("Enter your email first"); return; }
    setBusy("recovery");
    const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), {
      redirectTo: `${window.location.origin}/reset-password`,
    });
    setBusy(null);
    if (error) toast.error(error.message);
    else toast.success("If that account exists, a password reset email has been sent.");
  }

  return (
    <div className="grid min-h-screen bg-background md:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-brand p-12 text-white md:flex">
        <div className="flex items-center gap-3">
          <div className="flex size-11 items-center justify-center rounded-xl bg-saffron text-lg font-extrabold text-saffron-foreground">R</div>
          <div><p className="text-xl font-extrabold">RMA MIS</p><p className="text-sm text-white/70">Rajeev Mardia & Associates · Chartered Accountants, Surat</p></div>
        </div>
        <div className="max-w-md">
          <h1 className="text-4xl font-extrabold leading-tight">Every due date, every hour, every client — in one place.</h1>
          <p className="mt-4 text-white/75">Compliance engine, allocation, timesheets and the partner cockpit for the whole firm.</p>
        </div>
        <p className="text-xs text-white/50">Internal use only</p>
        <div className="pointer-events-none absolute -bottom-24 -right-24 size-80 rounded-full border-[40px] border-white/5" />
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 md:hidden">
            <p className="text-2xl font-extrabold text-brand">RMA MIS</p>
            <p className="text-sm text-muted-foreground">Rajeev Mardia & Associates</p>
          </div>
          <h2 className="text-2xl font-bold">Sign in</h2>
          <p className="mt-1 text-sm text-muted-foreground">Use your office email and password.</p>
          <form className="mt-6 space-y-4" onSubmit={(e) => { e.preventDefault(); void signIn(email, password, "form"); }}>
            <div className="space-y-1.5"><Label htmlFor="email">Email</Label><Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
            <div className="space-y-1.5"><Label htmlFor="pw">Password</Label><Input id="pw" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></div>
            <Button type="submit" className="w-full" disabled={!!busy}>{busy === "form" && <Loader2 className="mr-2 size-4 animate-spin" />}Sign in</Button>
            <Button type="button" variant="link" className="w-full" disabled={!!busy} onClick={() => void forgotPassword()}>
              {busy === "recovery" && <Loader2 className="mr-2 size-4 animate-spin" />}Forgot password?
            </Button>
          </form>

          <div className="mt-8 rounded-xl border bg-card p-4">
            <p className="text-sm font-bold text-brand">Demo login</p>
            <p className="mt-0.5 text-xs text-muted-foreground">Demo only · shared password <span className="rounded bg-saffron/30 px-1 font-mono font-semibold text-foreground">{DEMO_PASSWORD}</span></p>
            <div className="mt-3 space-y-2">
              {DEMO_LOGINS.map((d) => (
                <Button key={d.email} variant="outline" className="w-full justify-start" disabled={!demoReady || !!busy} onClick={() => signIn(d.email, DEMO_PASSWORD, d.email)}>
                  {busy === d.email || !demoReady ? <Loader2 className="mr-2 size-4 animate-spin" /> : null}{d.label}
                </Button>
              ))}
            </div>
            {!demoReady && <p className="mt-2 text-xs text-muted-foreground">Preparing demo data… (first time only)</p>}
          </div>
        </div>
      </div>
    </div>
  );
}
