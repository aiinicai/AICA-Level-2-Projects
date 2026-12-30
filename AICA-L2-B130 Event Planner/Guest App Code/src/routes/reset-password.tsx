import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Field, Logo } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/reset-password")({
  head: () => pageHead("New password", "Set a new organiser password."),
  component: ResetPassword,
});

function ResetPassword() {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const fromLink = window.location.hash.includes("type=recovery");
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY" || (fromLink && session)) setReady(true);
    });
    void supabase.auth.getSession().then((result) => {
      if (result.data.session) setReady(true);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    const { error } = await supabase.auth.updateUser({ password });
    setBusy(false);
    if (error) return void toast.error(error.message);
    toast.success("Password changed.");
    await navigate({ to: "/organiser", replace: true });
  };

  return (
    <main className="hero-wash grid min-h-dvh place-items-center bg-background px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <Logo kind="roundel" priority className="mx-auto h-24 w-24" />
          <h1 className="mt-4 text-3xl font-semibold">Set a new password</h1>
        </div>
        <form onSubmit={onSubmit} className="panel space-y-4 p-6">
          {!ready ? (
            <p className="text-muted-foreground">
              Open this page from the link in your password email to continue.
            </p>
          ) : null}
          <Field label="New password" hint="At least 8 characters.">
            <Input type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Button type="submit" size="lg" className="w-full" disabled={busy || !ready}>
            {busy ? "Saving" : "Save password"}
          </Button>
        </form>
      </div>
    </main>
  );
}
