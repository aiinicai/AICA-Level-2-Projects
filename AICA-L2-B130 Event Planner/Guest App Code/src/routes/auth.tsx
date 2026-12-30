import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { MailCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { ThemeButton } from "@/components/app/ThemePicker";
import { Chip, EmptyState, Field, Logo } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { useCompactOrganiser } from "@/lib/density";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/auth")({
  head: () => pageHead("Organiser sign-in", "Sign in to manage the wedding app."),
  component: AuthPage,
});

type Mode = "signin" | "signup" | "forgot";

function AuthPage() {
  const navigate = useNavigate();
  useCompactOrganiser();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [mailed, setMailed] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void supabase.auth.getSession().then(({ data }) => {
      if (active && data.session) void navigate({ to: "/organiser", replace: true });
    });
    return () => {
      active = false;
    };
  }, [navigate]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === "signin") {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) return void toast.error(error.message);
        await navigate({ to: "/organiser", replace: true });
      } else if (mode === "signup") {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
          options: { emailRedirectTo: `${window.location.origin}/auth` },
        });
        if (error) return void toast.error(error.message);
        if (data.session) await navigate({ to: "/organiser", replace: true });
        else setMailed("We sent a confirmation link to your email. Open it, then sign in here.");
      } else {
        const { error } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/reset-password`,
        });
        if (error) return void toast.error(error.message);
        setMailed("If that email has an account, a link to set a new password is on its way.");
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="hero-wash relative grid min-h-dvh place-items-center bg-background px-4 py-6">
      <div className="absolute right-4 top-[max(1rem,env(safe-area-inset-top))]">
        <ThemeButton />
      </div>
      <div className="page-in w-full max-w-md">
        <div className="mb-4 text-center">
          <Logo kind="roundel" priority className="mx-auto h-20 w-20" />
          <h1 className="mt-4 text-3xl font-semibold">Organiser sign-in</h1>
          <p className="text-muted-foreground">Sean &amp; Karen Wedding</p>
        </div>

        {mailed ? (
          <EmptyState icon={MailCheck} text={mailed}>
            <Button
              variant="outline"
              onClick={() => {
                setMailed(null);
                setMode("signin");
              }}
            >
              Back to sign in
            </Button>
          </EmptyState>
        ) : (
          <form onSubmit={onSubmit} className="panel space-y-4 p-6">
            {mode !== "forgot" ? (
              <div className="flex gap-2">
                <Chip active={mode === "signin"} onClick={() => setMode("signin")}>
                  Sign in
                </Chip>
                <Chip active={mode === "signup"} onClick={() => setMode("signup")}>
                  Create account
                </Chip>
              </div>
            ) : (
              <h2 className="text-xl font-semibold">Set a new password</h2>
            )}
            <Field label="Email">
              <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            {mode !== "forgot" ? (
              <Field label="Password" {...(mode === "signup" ? { hint: "At least 8 characters." } : {})}>
                <Input
                  type="password"
                  autoComplete={mode === "signup" ? "new-password" : "current-password"}
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
            ) : null}
            {mode === "signup" ? (
              <p className="text-sm text-muted-foreground">
                The first account becomes the admin. A helper can join once the admin has added
                their email in Settings.
              </p>
            ) : null}
            <Button type="submit" size="lg" className="w-full" disabled={busy}>
              {busy ? "Please wait" : mode === "signin" ? "Sign in" : mode === "signup" ? "Create account" : "Email me a link"}
            </Button>
            <button
              type="button"
              className="min-h-11 w-full text-center underline"
              onClick={() => setMode(mode === "forgot" ? "signin" : "forgot")}
            >
              {mode === "forgot" ? "Back to sign in" : "Forgot your password?"}
            </button>
          </form>
        )}
        <p className="mt-6 text-center">
          <Link to="/" className="inline-flex min-h-11 items-center underline">
            Back to the guest app
          </Link>
        </p>
      </div>
    </main>
  );
}
