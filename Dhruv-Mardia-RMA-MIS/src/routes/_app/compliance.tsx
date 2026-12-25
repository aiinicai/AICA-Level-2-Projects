import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Play } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import type { Tables } from "@/integrations/supabase/types";
import { useAuth } from "@/lib/auth";
import { useTeams } from "@/lib/data";
import { fmtDate, fmtDateTime, num, todayIST } from "@/lib/format";
import { Card, CardTitle, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const Route = createFileRoute("/_app/compliance")({
  head: () => ({ meta: [{ title: "Compliance calendar – RMA MIS" }] }),
  component: Compliance,
});

type Item = Tables<"compliance_items">;

function dueText(i: Item) {
  if (i.frequency === "fixed_dates") return (i.due_dates ?? []).map((d) => { const [m, dd] = d.split("-"); return fmtDate(`2026-${m}-${dd}`).slice(0, 6); }).join(", ");
  return `${i.due_day}th of ${i.frequency === "quarterly" ? "month after quarter" : "next month"}`;
}

function Compliance() {
  const { isPartner } = useAuth();
  const { data: teams = [] } = useTeams();
  const teamName = (id: string | null) => teams.find((t) => t.id === id)?.name ?? "—";
  const qc = useQueryClient();
  const [month, setMonth] = useState(todayIST().slice(0, 7));
  const [edit, setEdit] = useState<Item | null>(null);
  const [running, setRunning] = useState(false);
  const { data: items = [] } = useQuery({ queryKey: ["compliance"], queryFn: async () => (await supabase.from("compliance_items").select("*").order("code")).data ?? [] });
  const { data: runs = [] } = useQuery({ queryKey: ["engine-runs"], enabled: isPartner, queryFn: async () => (await supabase.from("engine_runs").select("*").order("run_at", { ascending: false }).limit(20)).data ?? [] });

  async function run() {
    setRunning(true);
    const { data, error } = await supabase.rpc("generate_monthly_tasks", { _month: `${month}-01` });
    setRunning(false);
    if (error) { toast.error(error.message); return; }
    toast.success(`${data} new task${data === 1 ? "" : "s"} created`);
    qc.invalidateQueries({ queryKey: ["engine-runs"] }); qc.invalidateQueries({ queryKey: ["tasks"] });
  }
  async function save() {
    if (!edit) return;
    const { error } = await supabase.from("compliance_items").update({
      name: edit.name, due_day: edit.due_day, lead_days: edit.lead_days, standard_hours: edit.standard_hours, active: edit.active,
    }).eq("id", edit.id);
    if (error) { toast.error(error.message); return; }
    toast.success("Saved"); setEdit(null); qc.invalidateQueries({ queryKey: ["compliance"] });
  }

  return (
    <div>
      <PageHeader title="Compliance calendar" subtitle="Recurring items the monthly engine turns into team tasks" />
      {isPartner && (
        <Card className="mb-4">
          <CardTitle>Monthly engine</CardTitle>
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-1.5"><Label htmlFor="m">Month</Label><Input id="m" type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="w-44" /></div>
            <Button onClick={run} disabled={running}><Play className="mr-1 size-4" /> Run engine for month</Button>
            <p className="text-xs text-muted-foreground">Runs automatically at 06:00 IST on the 1st. Safe to re-run – existing tasks are never duplicated.</p>
          </div>
          {runs.length > 0 && (
            <div className="mt-4 divide-y border-t text-sm">
              {runs.slice(0, 8).map((r) => (
                <div key={r.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-2 py-2">
                  <span className="truncate">{fmtDate(r.month).slice(3)} · {r.note}</span>
                  <span className="text-right text-xs text-muted-foreground"><b className="text-foreground">{r.created_count}</b> created · {fmtDateTime(r.run_at)}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[720px] text-sm">
          <thead className="bg-muted/60 text-left text-xs uppercase tracking-wide text-slate-ink">
            <tr>{["Item", "Team", "Frequency", "Due", "Lead days", "Std hours", "Active", ""].map((h) => <th key={h} className="px-4 py-2.5 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y">
            {items.map((i) => (
              <tr key={i.id} className={i.active ? "" : "opacity-50"}>
                <td className="px-4 py-2.5"><p className="font-semibold">{i.name}</p><p className="text-xs text-muted-foreground">{i.form}</p></td>
                <td className="px-4 py-2.5">{teamName(i.team_id)}</td>
                <td className="px-4 py-2.5 capitalize">{i.frequency.replace("_", " ")}</td>
                <td className="px-4 py-2.5">{dueText(i)}</td>
                <td className="px-4 py-2.5">{i.lead_days}</td>
                <td className="px-4 py-2.5">{num(Number(i.standard_hours), 1)}</td>
                <td className="px-4 py-2.5">{i.active ? "Yes" : "No"}</td>
                <td className="px-4 py-2.5">{isPartner && <button aria-label={`Edit ${i.name}`} onClick={() => setEdit(i)} className="rounded-md p-1.5 text-brand hover:bg-accent"><Pencil className="size-4" /></button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle className="text-brand">Edit compliance item</DialogTitle></DialogHeader>
          {edit && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2"><Label>Name</Label><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></div>
              {edit.frequency !== "fixed_dates" && <div className="space-y-1.5"><Label>Due day</Label><Input type="number" min={1} max={31} value={edit.due_day ?? ""} onChange={(e) => setEdit({ ...edit, due_day: Number(e.target.value) })} /></div>}
              <div className="space-y-1.5"><Label>Lead days</Label><Input type="number" min={0} value={edit.lead_days} onChange={(e) => setEdit({ ...edit, lead_days: Number(e.target.value) })} /></div>
              <div className="space-y-1.5"><Label>Standard hours</Label><Input type="number" min={0.5} step={0.5} value={edit.standard_hours} onChange={(e) => setEdit({ ...edit, standard_hours: Number(e.target.value) })} /></div>
              <div className="flex items-end gap-2 pb-2"><Switch id="act" checked={edit.active} onCheckedChange={(v) => setEdit({ ...edit, active: v })} /><Label htmlFor="act">Active</Label></div>
            </div>
          )}
          <DialogFooter><Button onClick={save}>Save</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
