/**
 * The demo accounts listed on the sign-in screen (Main.dc.html), in the design's order.
 * They are ordinary Supabase email + password users created by the seed. The
 * "Sign in as" button signs in on the server with the shared demo password
 * (DEMO_USER_PASSWORD), so evaluators never need to type it.
 */
import type { FirmRole } from "@/lib/rules/roles";

export interface DemoAccount {
  name: string;
  email: string;
  firm_role: FirmRole;
  /** Small tags after the role badge: flags (outlined) or a grey note such as "Senior". */
  flags?: string[];
  note?: string;
}

const d = (name: string, firm_role: FirmRole, extra: Partial<DemoAccount> = {}): DemoAccount => ({
  name,
  email: `${name.replace(/^CA\s+/i, "").toLowerCase().replace(/[^a-z\s]/g, "").trim().split(/\s+/).join(".")}@sahyadriledger.example`,
  firm_role,
  ...extra,
});

export const DEMO_ACCOUNTS: DemoAccount[] = [
  d("Neha Joshi", "admin"),
  d("CA Vikram Deshpande", "partner", { flags: ["Managing Partner"] }),
  d("CA Meera Kulkarni", "partner", { flags: ["Risk Partner"] }),
  d("CA Rohit Bapat", "partner", { flags: ["EQCR-eligible"] }),
  d("CA Anjali Gokhale", "partner"),
  d("Sameer Patwardhan", "manager"),
  d("Pooja Ranade", "manager"),
  d("Aditya Sathe", "staff", { note: "Senior" }),
  d("Kavya Iyer", "staff", { note: "Senior" }),
  d("Rahul Mehendale", "staff", { note: "Article" }),
  d("Sneha Pawar", "staff", { note: "Article · New joiner" }),
  d("Omkar Dhole", "staff", { note: "Executive" }),
];

export function findDemoAccount(email: string): DemoAccount | undefined {
  return DEMO_ACCOUNTS.find((a) => a.email === email);
}
