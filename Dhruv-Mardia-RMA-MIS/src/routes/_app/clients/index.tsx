import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { Card, Empty, PageHeader } from "@/components/app/bits";
import { ClientDialog } from "@/components/app/ClientDialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ImportExcel } from "@/components/app/ImportExcel";
import { planClients, readSheet, type ClientData } from "@/lib/excel-import";
import { CONSTITUTIONS } from "@/lib/masters";
import { useQueryClient } from "@tanstack/react-query";

export const Route = createFileRoute("/_app/clients/")({
  head: () => ({ meta: [{ title: "Clients – RMA MIS" }, { name: "description", content: "Client master with registrations and services." }] }),
  component: Clients,
});

function Clients() {
  const { isPartner } = useAuth();
  const [q, setQ] = useState("");
  const [add, setAdd] = useState(false);
  const qc = useQueryClient();
  async function saveImport(rows: ClientData[]) {
    for (const r of rows) {
      const { error } = r.id ? await supabase.from("clients").update(r.row).eq("id", r.id) : await supabase.from("clients").insert(r.row);
      if (error) return `${r.row.name}: ${error.message}`;
    }
    qc.invalidateQueries({ queryKey: ["clients"] });
    return null;
  }
  const { data = [], isSuccess } = useQuery({
    queryKey: ["clients", "list"],
    queryFn: async () => (await supabase.from("clients").select("*, client_services(id, fixed_fee, active)").order("name")).data ?? [],
  });
  const rows = data.filter((c) => `${c.name} ${c.pan ?? ""} ${c.gstin ?? ""} ${c.industry ?? ""}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <PageHeader title="Clients" subtitle={`${data.length} clients`} actions={isPartner && isSuccess && <div className="flex gap-2">
        <ImportExcel title="Import clients" parse={(b) => planClients(readSheet(b, "Client Master", 2), data, CONSTITUTIONS)} save={saveImport} />
        <Button onClick={() => setAdd(true)}><Plus className="mr-1 size-4" /> Add client</Button></div>} />
      <div className="relative mb-4 max-w-sm">
        <Search className="absolute left-3 top-2.5 size-4 text-muted-foreground" />
        <Input className="pl-9" placeholder="Search name, PAN, GSTIN" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {rows.length === 0 ? <Empty>No clients found.</Empty> : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((c) => {
            const svcs = c.client_services.filter((s) => s.active);
            return (
              <Link key={c.id} to="/clients/$clientId" params={{ clientId: c.id }}>
                <Card className="h-full transition hover:border-brand">
                  <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2">
                    <p className="truncate font-bold text-brand">{c.name}</p>
                    <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-slate-ink">{c.constitution}</span>
                  </div>
                  <p className="mt-0.5 truncate text-xs text-muted-foreground">{c.industry ?? "—"}</p>
                  <p className="mt-3 font-mono text-xs text-slate-ink">PAN {c.pan ?? "—"}{c.gstin && <> · GSTIN {c.gstin}</>}</p>
                  <p className="mt-2 text-xs"><b>{svcs.length}</b> services{c.is_demo && <span className="ml-2 text-muted-foreground">· demo</span>}</p>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
      <ClientDialog open={add} onOpenChange={setAdd} />
    </div>
  );
}
