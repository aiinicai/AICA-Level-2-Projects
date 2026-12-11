import { useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { KeyRound, LoaderCircle } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/reset-password")({
  head: () => ({ meta: [
    { title: "Reset Password | Gyan Gurucull" }, { name: "description", content: "Choose a new password for your Gyan Gurucull account." },
    { property: "og:title", content: "Reset your Gyan Gurucull password" }, { property: "og:description", content: "Securely choose a new account password." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" }, { name: "robots", content: "noindex" },
  ] }), component: ResetPasswordPage,
});

function ResetPasswordPage() {
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (password.length < 6) { toast.error("Use at least 6 characters"); return; }
    if (!window.location.hash.includes("type=recovery")) { toast.error("Open this page from your password-reset email."); return; }
    setLoading(true);
    const { error } = await supabase.auth.updateUser({ password });
    setLoading(false);
    if (error) { toast.error(error.message); return; }
    toast.success("Password updated. You are signed in.");
    await navigate({ to: "/", replace: true });
  }
  return <><PageHeader eyebrow="Account security" title="Choose a new password" description="Use at least six characters and keep your new password private." /><section className="section-shell py-10"><form onSubmit={submit} className="surface-card mx-auto max-w-lg p-7"><label><span className="field-label">New password</span><input className="form-field" type="password" minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required /></label><Button type="submit" size="lg" className="mt-6 w-full" disabled={loading}>{loading ? <LoaderCircle className="animate-spin" /> : <KeyRound />} Update password</Button></form></section></>;
}
