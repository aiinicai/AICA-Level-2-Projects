import type { Metadata } from "next";
import { ReportsPage } from "@/components/reports/ReportsPage";
import { guardPage } from "@/lib/guard";

export const metadata: Metadata = { title: "Reports" };

export default async function AdminReportsPage() {
  const { person } = await guardPage("/compliance/reports");
  return <ReportsPage person={person} firmWide />;
}
