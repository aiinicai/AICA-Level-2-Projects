/**
 * Firm roles and flags (DEVELOPMENT_PLAN.md §1, §5; DESIGN_BRIEF.md §2).
 * Every person has exactly one firm role and may carry flags.
 */
export type FirmRole = "admin" | "partner" | "manager" | "staff";

export interface Person {
  id: string;
  full_name: string;
  email: string;
  designation: string | null;
  office: string | null;
  firm_role: FirmRole;
  is_risk_partner: boolean;
  is_managing_partner: boolean;
  is_eqcr_eligible: boolean;
  status: "active" | "inactive";
}

export const FIRM_ROLE_LABEL: Record<FirmRole, string> = {
  admin: "Admin",
  partner: "Partner",
  manager: "Manager",
  staff: "Staff",
};

/** Flag labels shown as small tags next to the role badge. The Risk Partner label is renamable in Settings. */
export function flagLabels(p: Pick<Person, "is_risk_partner" | "is_managing_partner" | "is_eqcr_eligible">, riskPartnerLabel = "Risk Partner"): string[] {
  const flags: string[] = [];
  if (p.is_managing_partner) flags.push("Managing Partner");
  if (p.is_risk_partner) flags.push(riskPartnerLabel);
  if (p.is_eqcr_eligible) flags.push("EQCR-eligible");
  return flags;
}

/** Initials for avatars: "CA Vikram Deshpande" → "VD". The "CA" title is ignored. */
export function initials(fullName: string): string {
  const words = fullName.replace(/^CA\s+/i, "").trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  const first = words[0][0];
  const last = words.length > 1 ? words[words.length - 1][0] : "";
  return (first + last).toUpperCase();
}

/** First name for greetings: "CA Anjali Gokhale" → "Anjali". */
export function firstName(fullName: string): string {
  return fullName.replace(/^CA\s+/i, "").trim().split(/\s+/)[0] ?? fullName;
}
