import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ClientForm } from "@/components/clients/ClientForm";
import { FormAside } from "@/components/clients/FormAside";
import { Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { clientFormOptions } from "@/lib/data/form-options";

export const metadata: Metadata = { title: "Add client" };

export default async function NewClientPage({ searchParams }: { searchParams: Promise<{ type?: string }> }) {
  const { person } = await guardPage("/clients");
  // §5: the Admin and partners add clients; only partners add prospects.
  if (person.firm_role !== "admin" && person.firm_role !== "partner") notFound();
  const kinds: ("client" | "prospect")[] = person.firm_role === "partner" ? ["client", "prospect"] : ["client"];
  const { type } = await searchParams;
  const opts = await clientFormOptions();
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Clients & Engagements", href: "/clients" }, { label: "Add client" }]} />
          <h1>{kinds.length > 1 ? "Add client or prospect" : "Add client"}</h1>
          <p className="pdesc">Listing, PIE and group details drive conflict checks and Section 144 blocks, so fill them in carefully.</p>
        </div>
      </div>
      <div className="split-3-2">
        <ClientForm kinds={kinds} initialKind={type === "prospect" && kinds.includes("prospect") ? "prospect" : "client"}
          groups={opts.groups} partners={opts.partners} services={opts.services} cancelHref="/clients" meId={person.id} />
        <FormAside />
      </div>
    </>
  );
}
