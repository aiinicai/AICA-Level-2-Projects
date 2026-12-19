import "server-only";
import { cache } from "react";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import type { Person } from "@/lib/rules/roles";

export interface FirmSettings {
  firmName: string;
  firmDescription: string;
  firmCity: string;
  riskPartnerLabel: string;
  fyStartMonth: number;
  disclaimer: string;
}

const DEFAULT_DISCLAIMER =
  "Fictional firm and illustrative data for an academic project. No audit or professional relationship with any named company is implied.";

/** Firm settings every page needs (top bar, footer, Risk Partner label). */
export const getSettings = cache(async (): Promise<FirmSettings> => {
  const supabase = await createClient();
  const { data } = await supabase
    .from("settings")
    .select("key, value")
    .in("key", ["firm", "risk_partner_label", "financial_year", "disclaimer"]);
  const s = Object.fromEntries((data ?? []).map((r) => [r.key, r.value])) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  return {
    firmName: s.firm?.name ?? "Sahyadri Ledger & Co.",
    firmDescription: s.firm?.description ?? "Chartered Accountants",
    firmCity: s.firm?.city ?? "Pune",
    riskPartnerLabel: typeof s.risk_partner_label === "string" ? s.risk_partner_label : "Risk Partner",
    fyStartMonth: Number(s.financial_year?.start_month ?? 4),
    disclaimer: typeof s.disclaimer === "string" ? s.disclaimer : DEFAULT_DISCLAIMER,
  };
});

/** The signed-in person's profile, or null. */
export const getCurrentPerson = cache(async (): Promise<Person | null> => {
  const supabase = await createClient();
  // Verified locally from the signed session token (no extra call to the Auth server).
  const { data: auth } = await supabase.auth.getClaims();
  const userId = auth?.claims?.sub;
  if (!userId) return null;
  const { data } = await supabase
    .from("profiles")
    .select("id, full_name, email, designation, office, firm_role, is_risk_partner, is_managing_partner, is_eqcr_eligible, status")
    .eq("id", userId)
    .maybeSingle();
  if (!data || data.status !== "active") return null;
  return data as Person;
});

/** For pages behind sign-in: the person, or a redirect to /login. */
export async function requirePerson(): Promise<Person> {
  const p = await getCurrentPerson();
  if (!p) redirect("/login");
  return p;
}
