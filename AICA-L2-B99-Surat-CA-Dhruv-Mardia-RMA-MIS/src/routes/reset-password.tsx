import { useEffect, useState } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const Route = createFileRoute("/reset-password")({
  head: () => ({ meta: [
    { title: "Set password – RMA MIS" },
    { name: "description", content: "Set a new password for your RMA MIS account." },
    { property: "og:title", content: "Set password – RMA MIS" },
    { property: "og:description", content: "Set a new password for your RMA MIS account." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: ResetPassword,
});

function ResetPassword() {
  const navigate = useNavigate();
  const [valid, setValid] = useState<boolean | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const type = hash.get("type");
    const hasCode = new URLSearchParams(window.location.search).has("code");
    if (!hasCode && type !== "recovery" && type !== "invite") { setValid(false); return; }
    void supabase.auth.getSession().then(({ data }) => setValid(!!data.session));
  }, []);

  async function save() {
    if (password.length < 8) { toast.error("Use at least 8 characters"); return; }
    if (password !== confirm) { toast.error("Passwords do not match"); return; }
    setBusy(true);
    const { error } = await supabase.auth.updateUser({ password });
    setBusy(false);
    if (error) { toast.error(error.message); return; }
    toast.success("Password updated");
    await navigate({ to: "/", replace: true });
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-sm rounded-xl border bg-card p-6">
        <p className="text-2xl font-extrabold text-brand">RMA MIS</p>
        <h1 className="mt-6 text-xl font-bold">Set a new password</h1>
        {valid === null && <Loader2 className="mt-6 size-5 animate-spin text-brand" />}
        {valid === false && <div className="mt-4 space-y-4">
          <p className="text-sm text-muted-foreground">This password link is invalid or has expired. Request a new one from the login page.</p>
          <Button asChild className="w-full"><Link to="/login">Back to sign in</Link></Button>
        </div>}
        {valid && <form className="mt-6 space-y-4" onSubmit={(e) => { e.preventDefault(); void save(); }}>
          <div className="space-y-1.5"><Label htmlFor="new-password">New password</Label><Input id="new-password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></div>
          <div className="space-y-1.5"><Label htmlFor="confirm-password">Confirm password</Label><Input id="confirm-password" type="password" autoComplete="new-password" required minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} /></div>
          <Button type="submit" className="w-full" disabled={busy}>{busy && <Loader2 className="mr-2 size-4 animate-spin" />}Save password</Button>
        </form>}
      </div>
    </div>
  );
}
