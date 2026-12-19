import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { EngagementWizard } from "@/components/clients/EngagementWizard";
import { Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { nextFy } from "@/lib/rules/engagements";
import { getSettings } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "New engagement" };

export default async function NewEngagementPage({ searchParams }: { searchParams: Promise<{ client?: string }> }) {
  const { person } = await guardPage("/engagements");
  if (!["admin", "partner", "manager"].includes(person.firm_role)) notFound();
  const { client } = await searchParams;
  const { fyStartMonth } = await getSettings();
  const fy = financialYearLabel(new Date(), fyStartMonth);
  const supabase = await createClient();
  const [c, t, p] = await Promise.all([
    supabase.from("clients").select("id, name, is_listed, is_pie").eq("status", "active").order("name"),
    supabase.from("engagement_types").select("id, name, is_prohibited_nas_for_audit_clients").order("sort_order"),
    supabase.from("profiles").select("id, full_name").eq("firm_role", "partner").eq("status", "active").order("full_name"),
  ]);
  const clients = c.data ?? [];
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Engagements", href: "/engagements" }, { label: "New engagement" }]} />
          <h1>Create engagement</h1>
          <p className="pdesc">Six steps. The engagement cannot start until every team member is cleared.</p>
        </div>
        <div className="actions"><Link className="btn btn-link" href="/engagements">Cancel</Link></div>
      </div>
      <EngagementWizard me={{ id: person.id, firm_role: person.firm_role, full_name: person.full_name, is_risk_partner: person.is_risk_partner }}
        clients={clients} types={t.data ?? []} partners={p.data ?? []} periods={[fy, nextFy(fy)]} fyStartMonth={fyStartMonth}
        initialClient={client && clients.some((x) => x.id === client) ? client : null} />
    </>
  );
}
