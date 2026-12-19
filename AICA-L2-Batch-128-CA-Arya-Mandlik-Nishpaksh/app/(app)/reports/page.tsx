import type { Metadata } from "next";
import { ReportsPage } from "@/components/reports/ReportsPage";
import { guardPage } from "@/lib/guard";

export const metadata: Metadata = { title: "Reports" };

export default async function PartnerReportsPage() {
  const { person } = await guardPage("/reports");
  return <ReportsPage person={person} firmWide={person.is_risk_partner} />;
}
