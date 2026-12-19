/**
 * The fictional firm: Sahyadri Ledger & Co., Chartered Accountants, Pune.
 * The 12 named demo accounts shown on the sign-in screen. Arya's decision (15 Dec 2026):
 * the firm is only these 12 plus the 5 real Microsoft 365 users, who arrive through the
 * Microsoft 365 sync (Phase 4), not through this seed.
 */
export interface SeedPerson {
  name: string;
  firm_role: "admin" | "partner" | "manager" | "staff";
  designation: string;
  office: string;
  is_risk_partner?: boolean;
  is_managing_partner?: boolean;
  is_eqcr_eligible?: boolean;
  /** Shown on the sign-in screen as a one-click demo account. */
  demo_login?: boolean;
  /** Days ago the person joined (relative to the seed date). Default: years ago. */
  joined_days_ago?: number;
}

export const EMAIL_DOMAIN = "sahyadriledger.example";

export function emailFor(name: string): string {
  const clean = name.replace(/^CA\s+/i, "").toLowerCase().replace(/[^a-z\s]/g, "").trim().split(/\s+/);
  return `${clean.join(".")}@${EMAIL_DOMAIN}`;
}

export const PEOPLE: SeedPerson[] = [
  // --- Named demo accounts (sign-in screen, in the design's order) ---
  { name: "Neha Joshi", firm_role: "admin", designation: "HR Executive", office: "Pune", demo_login: true },
  { name: "CA Vikram Deshpande", firm_role: "partner", designation: "Partner", office: "Pune", is_managing_partner: true, demo_login: true },
  { name: "CA Meera Kulkarni", firm_role: "partner", designation: "Partner", office: "Pune", is_risk_partner: true, demo_login: true },
  { name: "CA Rohit Bapat", firm_role: "partner", designation: "Partner", office: "Pune", is_eqcr_eligible: true, demo_login: true },
  { name: "CA Anjali Gokhale", firm_role: "partner", designation: "Partner", office: "Pune", demo_login: true },
  { name: "Sameer Patwardhan", firm_role: "manager", designation: "Manager", office: "Pune", demo_login: true },
  { name: "Pooja Ranade", firm_role: "manager", designation: "Manager", office: "Pune", demo_login: true },
  { name: "Aditya Sathe", firm_role: "staff", designation: "Senior", office: "Pune", demo_login: true },
  { name: "Kavya Iyer", firm_role: "staff", designation: "Senior", office: "Pune", demo_login: true },
  { name: "Rahul Mehendale", firm_role: "staff", designation: "Article", office: "Pune", demo_login: true },
  { name: "Sneha Pawar", firm_role: "staff", designation: "Article", office: "Pune", demo_login: true, joined_days_ago: 2 },
  { name: "Omkar Dhole", firm_role: "staff", designation: "Executive", office: "Pune", demo_login: true },

];
