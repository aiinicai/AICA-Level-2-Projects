import { NextResponse, type NextRequest } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { landingPath } from "@/lib/rules/navigation";
import type { FirmRole } from "@/lib/rules/roles";

/**
 * Microsoft 365 sign-in lands here (Supabase Auth, Azure provider). We finish the sign-in,
 * then link the person to their profile: someone the sync already added is simply signed in;
 * someone new becomes a new joiner (R28). Anyone inactive is signed out again.
 */
export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const url = req.nextUrl;
  const back = (error: string) => NextResponse.redirect(new URL(`/login?error=${error}`, url.origin));
  if (url.searchParams.get("error")) return back("microsoft");
  const code = url.searchParams.get("code");
  if (!code) return back("microsoft");

  const supabase = await createClient();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) return back("microsoft");

  const { data: status, error: linkErr } = await supabase.rpc("entra_sign_in");
  if (linkErr || !["ok", "new"].includes(status as string)) {
    await supabase.auth.signOut();
    const reason = linkErr ? "microsoft" : ({ inactive: "inactive", email_taken: "email_taken", disabled: "ms_disabled" } as Record<string, string>)[status as string] ?? "microsoft";
    return back(reason);
  }
  const { data: claims } = await supabase.auth.getClaims();
  const { data: profile } = await supabase.from("profiles").select("firm_role").eq("id", claims?.claims?.sub ?? "").maybeSingle();
  return NextResponse.redirect(new URL(landingPath((profile?.firm_role ?? "staff") as FirmRole), url.origin));
}
