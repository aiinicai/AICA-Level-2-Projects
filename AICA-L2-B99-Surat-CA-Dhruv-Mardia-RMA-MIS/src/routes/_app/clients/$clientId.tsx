import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useNameOf } from "@/lib/data";
import { fmtDate, inr, num } from "@/lib/format";
import { useComplianceItems, usePnl } from "@/lib/masters";
import { margin } from "@/lib/rules";
import { clientSize, SIZE_LABEL, useSlabs } from "@/lib/size";
import type { TaskStatus } from "@/lib/tasks";
import { Card, CardTitle, Empty, Kpi, PageHeader, StatusChip } from "@/components/app/bits";
import { ClientDialog } from "@/components/app/ClientDialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/clients/$clientId")({
  head: () => ({ meta: [{ title: "Client – RMA MIS" }] }),
  component: ClientDetail,
});

const FREQ: Record<string, string> = { monthly: "Monthly", quarterly: "Quarterly (QRMP)", annual: "Annual", half_yearly: "Half-yearly" };

function ClientDetail() {
  const { clientId } = Route.useParams();
  const { isPartner, isManager } = useAuth();
  const { data: slabs } = useSlabs();
  const nameOf = useNameOf();
  const qc = useQueryClient();
  const [edit, setEdit] = useState(false);
  const [newSvc, setNewSvc] = useState({ item: "", fee: "" });
  const { data: items = [] } = useComplianceItems();
  const { data } = useQuery({
    queryKey: ["client", clientId],
    queryFn: async () => {
      const [c, s, t] = await Promise.all([
        supabase.from("clients").select("*").eq("id", clientId).maybeSingle(),
        supabase.from("client_services").select("*, compliance_items(name, frequency, code)").eq("client_id", clientId),
        supabase.from("tasks").select("id, title, status, internal_deadline, assignee_id, fee").eq("client_id", clientId).order("internal_deadline", { ascending: false }).limit(100),
      ]);
      return { client: c.data, services: s.data ?? [], tasks: t.data ?? [] };
    },
  });
  const { data: pnl = [] } = usePnl(null);
  const mine = isManager ? pnl.filter((p) => p.client_id === clientId) : [];
  const fee = mine.reduce((s, p) => s + Number(p.fee), 0);
  const cost = mine.reduce((s, p) => s + Number(p.cost), 0);
  const m = margin(fee, cost);
  const refresh = () => qc.invalidateQueries({ queryKey: ["client", clientId] });

  if (!data) return null;
  if (!data.client) return <Empty>Client not found.</Empty>;
  const c = data.client;

  async function updateSvc(id: string, patch: { fixed_fee?: number; active?: boolean; standard_hours_override?: number | null }) {
    const { error } = await supabase.from("client_services").update(patch).eq("id", id);
    if (error) toast.error(error.message); else { toast.success("Service updated"); refresh(); }
  }
  async function setTurnover(v: string, fy: string) {
    const t = v.trim() === "" ? null : Number(v.replace(/[,\s]/g, ""));
    if (t !== null && !Number.isFinite(t)) { toast.error("Enter turnover in ₹"); return; }
    const { error } = await supabase.from("clients").update({ prev_year_turnover: t, turnover_fy: fy.trim() || null }).eq("id", clientId);
    if (error) toast.error(error.message); else { toast.success("Turnover saved – size applies to new engine tasks"); refresh(); }
  }
  async function addSvc() {
    if (!newSvc.item) return;
    const { error } = await supabase.from("client_services").insert({ client_id: clientId, compliance_item_id: newSvc.item, fixed_fee: Number(newSvc.fee) || 0, active: true });
    if (error) toast.error(error.message); else { toast.success("Service added"); setNewSvc({ item: "", fee: "" }); refresh(); }
  }
  const info: [string, string | null][] = [["Constitution", c.constitution], ["PAN", c.pan], ["GSTIN", c.gstin], ["TAN", c.tan], ["CIN", c.cin],
    ["Contact", c.contact_person], ["Phone", c.phone], ["Email", c.email], ["City", c.city], ["Industry", c.industry]];

  return (
    <div>
      <Link to="/clients" className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-brand"><ArrowLeft className="size-4" /> Clients</Link>
      <PageHeader title={c.name} subtitle={c.is_demo ? "Placeholder demo client" : c.industry} actions={isPartner && <Button variant="outline" onClick={() => setEdit(true)}><Pencil className="mr-1 size-4" /> Edit</Button>} />
      {isManager && (
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi label="Fees (all periods)" value={inr(fee)} />
          <Kpi label="Cost (approved time)" value={inr(cost)} />
          <Kpi label="Margin" value={inr(m.margin)} tone={m.margin >= 0 ? "good" : "bad"} />
          <Kpi label="Margin %" value={`${num(m.pct, 0)}%`} tone="highlight" hint={m.revise ? "Below 20% – revise fee" : undefined} />
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardTitle>Details</CardTitle>
          <dl className="space-y-2 text-sm">
            <div className="grid grid-cols-[7rem_minmax(0,1fr)] items-center gap-2"><dt className="text-muted-foreground">Turnover</dt><dd>
              {isPartner ? (
                <div className="flex gap-1">
                  <Input key={`t${c.prev_year_turnover}`} className="h-8" aria-label="Prev-year turnover" placeholder="₹" defaultValue={c.prev_year_turnover ?? ""} onBlur={(e) => { if (e.target.value !== String(c.prev_year_turnover ?? "")) void setTurnover(e.target.value, c.turnover_fy ?? ""); }} />
                  <Input key={`f${c.turnover_fy}`} className="h-8 w-20" aria-label="Turnover FY" placeholder="FY" defaultValue={c.turnover_fy ?? ""} onBlur={(e) => { if (e.target.value !== (c.turnover_fy ?? "")) void setTurnover(String(c.prev_year_turnover ?? ""), e.target.value); }} />
                </div>
              ) : <span className="font-medium">{c.prev_year_turnover == null ? "—" : inr(c.prev_year_turnover)}{c.turnover_fy && ` (FY ${c.turnover_fy})`}</span>}
            </dd></div>
            <div className="grid grid-cols-[7rem_minmax(0,1fr)] items-center gap-2"><dt className="text-muted-foreground">Size</dt><dd>
              <span className="rounded-full bg-saffron px-2 py-0.5 text-xs font-bold text-slate-900">{SIZE_LABEL[clientSize(c.prev_year_turnover, slabs)]}</span>
            </dd></div>
            {info.map(([k, v]) => <div key={k} className="grid grid-cols-[7rem_minmax(0,1fr)] gap-2"><dt className="text-muted-foreground">{k}</dt><dd className="truncate font-medium">{v || "—"}</dd></div>)}
          </dl>
        </Card>
        <Card className="lg:col-span-2">
          <CardTitle>Services opted</CardTitle>
          {data.services.length === 0 ? <Empty>No services mapped.</Empty> : (
            <div className="divide-y">
              {data.services.map((s) => (
                <div key={s.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className={cn("truncate text-sm font-semibold", !s.active && "text-muted-foreground line-through")}>{s.compliance_items?.name}</p>
                    <p className="text-xs text-muted-foreground">{FREQ[s.compliance_items?.frequency ?? ""] ?? s.compliance_items?.frequency}</p>
                  </div>
                  {isPartner ? (
                    <div className="flex items-center gap-2">
                      <Input className="h-8 w-20 text-right" type="number" step={0.25} placeholder="Std h" title="Standard hours override (blank = item hours × client size)" aria-label="Standard hours override" defaultValue={s.standard_hours_override ?? ""}
                        onBlur={(e) => { const v = e.target.value === "" ? null : Number(e.target.value); if (v !== (s.standard_hours_override ?? null)) updateSvc(s.id, { standard_hours_override: v }); }} />
                      <Input className="h-8 w-28 text-right" type="number" defaultValue={Number(s.fixed_fee)} aria-label="Fixed fee"
                        onBlur={(e) => Number(e.target.value) !== Number(s.fixed_fee) && updateSvc(s.id, { fixed_fee: Number(e.target.value) || 0 })} />
                      <Switch checked={s.active} onCheckedChange={(v) => updateSvc(s.id, { active: v })} aria-label="Active" />
                    </div>
                  ) : <p className="text-sm font-bold">{inr(Number(s.fixed_fee))}</p>}
                </div>
              ))}
            </div>
          )}
          {isPartner && (
            <div className="mt-3 grid grid-cols-[minmax(0,1fr)_6rem_auto] gap-2 border-t pt-3">
              <Select value={newSvc.item} onValueChange={(v) => setNewSvc({ ...newSvc, item: v })}>
                <SelectTrigger><SelectValue placeholder="Add a service…" /></SelectTrigger>
                <SelectContent>{items.filter((i) => !data.services.some((s) => s.compliance_item_id === i.id)).map((i) => <SelectItem key={i.id} value={i.id}>{i.name}</SelectItem>)}</SelectContent>
              </Select>
              <Input type="number" placeholder="Fee ₹" value={newSvc.fee} onChange={(e) => setNewSvc({ ...newSvc, fee: e.target.value })} />
              <Button onClick={addSvc} disabled={!newSvc.item} aria-label="Add service"><Plus className="size-4" /></Button>
            </div>
          )}
        </Card>
      </div>
      <Card className="mt-4">
        <CardTitle right={<span className="text-xs text-muted-foreground">{data.tasks.length}</span>}>Task history</CardTitle>
        {data.tasks.length === 0 ? <Empty>No tasks you can see for this client.</Empty> : (
          <div className="divide-y">
            {data.tasks.map((t) => (
              <Link key={t.id} to="/tasks/$taskId" params={{ taskId: t.id }} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5 hover:bg-muted/40">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold">{t.title}</p>
                  <p className="text-xs text-muted-foreground">Due {fmtDate(t.internal_deadline)} · {nameOf(t.assignee_id)}</p>
                </div>
                <StatusChip status={t.status as TaskStatus} />
              </Link>
            ))}
          </div>
        )}
      </Card>
      <ClientDialog open={edit} onOpenChange={setEdit} client={c} />
    </div>
  );
}
