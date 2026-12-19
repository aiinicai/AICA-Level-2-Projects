import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ClientForm } from "@/components/clients/ClientForm";
import { FormAside } from "@/components/clients/FormAside";
import { Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { clientFormOptions } from "@/lib/data/form-options";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Edit client" };

export default async function EditClientPage({ params }: { params: Promise<{ id: string }> }) {
  const { person } = await guardPage("/clients");
  if (person.firm_role !== "admin" && person.firm_role !== "partner") notFound();
  const { id } = await params;
  const supabase = await createClient();
  const { data: c } = await supabase.from("clients").select("*").eq("id", id).maybeSingle();
  if (!c) notFound();
  const { data: isins } = await supabase.from("client_isins").select("isin, isin_master(company_name)").eq("client_id", id);
  const opts = await clientFormOptions();
  const isinNames = Object.fromEntries((isins ?? []).map((r) => [r.isin, (r.isin_master as unknown as { company_name: string } | null)?.company_name ?? ""]));
  const isProspect = c.status === "prospect";
  // Only the partners who brought a prospect may edit it (the database refuses anyone else too).
  if (isProspect && c.created_by !== person.id && !(c.prospect_partners ?? []).includes(person.id)) notFound();
  const back = `${isProspect ? "/prospects" : "/clients"}/${id}`;
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[isProspect ? { label: "Prospects", href: "/prospects" } : { label: "Clients & Engagements", href: "/clients" },
            { label: c.name, href: back }, { label: "Edit" }]} />
          <h1>Edit {c.name}</h1>
          <p className="pdesc">Changes are checked for duplicates again and recorded in the audit log.</p>
        </div>
      </div>
      <div className="split-3-2">
        <ClientForm kinds={[isProspect ? "prospect" : "client"]} initialKind={isProspect ? "prospect" : "client"}
          initial={{ id, kind: isProspect ? "prospect" : "client", name: c.name, cin: c.cin ?? "", pan: c.pan ?? "", is_listed: c.is_listed,
            is_pie: c.is_pie, status: c.status === "inactive" ? "inactive" : "active", group_id: c.group_id, group_relation: c.group_relation,
            client_partner_id: c.client_partner_id, isins: Object.keys(isinNames), isinNames, proposed_services: c.proposed_services ?? [], prospect_partners: c.prospect_partners ?? [] }}
          groups={opts.groups} partners={opts.partners} services={opts.services} cancelHref={back} meId={person.id} creatorId={c.created_by} />
        <FormAside />
      </div>
    </>
  );
}
