"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import { findDemoAccount } from "@/lib/demo-accounts";
import { landingPath } from "@/lib/rules/navigation";
import type { FirmRole } from "@/lib/rules/roles";

/**
 * "Sign in as" on the demo list. Only the listed demo accounts can be used, and the
 * shared demo password stays on the server (DEMO_USER_PASSWORD), never in the page.
 */
export async function signInAsDemo(formData: FormData) {
  const email = String(formData.get("email") ?? "");
  const account = findDemoAccount(email);
  const password = process.env.DEMO_USER_PASSWORD;
  if (!account) redirect("/login?error=unknown");
  if (!password) redirect("/login?error=config");

  const supabase = await createClient();
  const { data, error } = await supabase.auth.signInWithPassword({ email, password });
  if (error || !data.user) redirect("/login?error=signin");

  const { data: profile } = await supabase
    .from("profiles").select("firm_role, status").eq("id", data.user.id).maybeSingle();
  if (!profile || profile.status !== "active") {
    await supabase.auth.signOut();
    redirect("/login?error=inactive");
  }
  redirect(landingPath(profile.firm_role as FirmRole));
}

/**
 * Microsoft 365 sign-in (Supabase Auth, Azure provider, single tenant). Microsoft sends the
 * person back to /auth/callback, which links them to their profile.
 */
export async function signInWithMicrosoft() {
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host");
  const proto = h.get("x-forwarded-proto") ?? (host?.startsWith("localhost") ? "http" : "https");
  const supabase = await createClient();
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "azure",
    options: { scopes: "openid email profile", redirectTo: `${proto}://${host}/auth/callback` },
  });
  if (error || !data.url) redirect("/login?error=microsoft");
  redirect(data.url);
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/login");
}
