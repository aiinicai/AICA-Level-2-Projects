import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTasks, useTeams } from "@/lib/data";
import { fmtDate, inr, num } from "@/lib/format";
import { LEVELS, TASK_TYPES, useProfiles } from "@/lib/masters";
import type { TaskStatus } from "@/lib/tasks";
import { Card, CardTitle, Empty, Kpi, PageHeader, StatusChip } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/staff/$staffId")({
  head: () => ({ meta: [{ title: "Staff member – RMA MIS" }] }),
  component: StaffDetail,
});

function StaffDetail() {
  const { staffId } = Route.useParams();
  const { isPartner, isManager, profile: me } = useAuth();
  const { data: people = [], isLoading } = useProfiles();
  const { data: teams = [] } = useTeams();
  const { data: tasks = [] } = useTasks();
  const qc = useQueryClient();
  const p = people.find((x) => x.id === staffId);
  const [skills, setSkills] = useState<Record<string, number>>({});
  const [f, setF] = useState({ designation: "", level: "", team_id: "", monthly_cost: "" });
  useEffect(() => {
    if (!p) return;
    setSkills((p.skills ?? {}) as Record<string, number>);
    setF({ designation: p.designation ?? "", level: p.level ?? "", team_id: p.team_id ?? "", monthly_cost: String(p.monthly_cost) });
  }, [p]);
  if (isLoading) return null;
  if (!p) return <Empty>This person is not visible to you.</Empty>;
  const canSkills = isPartner || (isManager && p.team_id === me?.team_id && p.id !== me?.id);
  const open = tasks.filter((t) => t.assignee_id === p.id && t.status !== "done");
  const load = open.reduce((s, t) => s + Number(t.standard_hours), 0);

  async function saveSkills() {
    const { error } = await supabase.rpc("set_staff_skills", { _staff: p!.id, _skills: skills });
    if (error) toast.error(error.message); else { toast.success("Skills saved"); qc.invalidateQueries({ queryKey: ["profiles"] }); }
  }
  async function saveProfile() {
    const { error } = await supabase.from("profiles").update({ designation: f.designation, level: f.level, team_id: f.team_id || null, monthly_cost: Number(f.monthly_cost) || 0 }).eq("id", p!.id);
    if (error) toast.error(error.message); else { toast.success("Profile saved"); qc.invalidateQueries({ queryKey: ["profiles"] }); qc.invalidateQueries({ queryKey: ["directory"] }); }
  }
  return (
    <div>
      <Link to="/staff" className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-brand"><ArrowLeft className="size-4" /> Staff</Link>
      <PageHeader title={p.full_name} subtitle={`${p.designation ?? ""} · ${teams.find((t) => t.id === p.team_id)?.name ?? "No team"}`} />
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Open tasks" value={open.length} />
        <Kpi label="Open load" value={`${num(load, 1)}h`} tone="highlight" />
        <Kpi label="Level" value={p.level ?? "—"} />
        {isPartner && <Kpi label="Cost rate" value={`${inr(Number(p.cost_rate_per_hour))}/hr`} hint={`${inr(Number(p.monthly_cost))} per month`} />}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle right={canSkills && <Button size="sm" onClick={saveSkills}>Save skills</Button>}>Skills (1–5)</CardTitle>
          <div className="space-y-2.5">
            {TASK_TYPES.map((t) => {
              const v = skills[t.key] ?? 0;
              return (
                <div key={t.key} className="grid grid-cols-[8rem_minmax(0,1fr)] items-center gap-3">
                  <span className="text-sm">{t.label}</span>
                  <div className="flex gap-1">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button key={n} disabled={!canSkills} aria-label={`${t.label} ${n}`} onClick={() => setSkills({ ...skills, [t.key]: n })}
                        className={cn("h-7 flex-1 rounded-md border text-xs font-bold", n <= v ? "border-brand bg-brand text-white" : "bg-card text-muted-foreground", canSkills && "hover:border-brand")}>{n}</button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
        {isPartner ? (
          <Card>
            <CardTitle right={<Button size="sm" onClick={saveProfile}>Save</Button>}>Profile</CardTitle>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5"><Label>Designation</Label><Input value={f.designation} onChange={(e) => setF({ ...f, designation: e.target.value })} /></div>
              <div className="space-y-1.5"><Label>Level</Label>
                <Select value={f.level} onValueChange={(v) => setF({ ...f, level: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{LEVELS.map((l) => <SelectItem key={l} value={l}>{l}</SelectItem>)}</SelectContent></Select></div>
              <div className="space-y-1.5"><Label>Team</Label>
                <Select value={f.team_id} onValueChange={(v) => setF({ ...f, team_id: v })}><SelectTrigger><SelectValue placeholder="No team" /></SelectTrigger>
                  <SelectContent>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select></div>
              <div className="space-y-1.5"><Label>Monthly cost ₹</Label><Input type="number" value={f.monthly_cost} onChange={(e) => setF({ ...f, monthly_cost: e.target.value })} /></div>
            </div>
          </Card>
        ) : (
          <Card><CardTitle>Contact</CardTitle><p className="text-sm">{p.email ?? "—"}</p><p className="text-sm text-muted-foreground">{p.phone ?? ""}</p></Card>
        )}
      </div>
      <Card className="mt-4">
        <CardTitle>Open tasks</CardTitle>
        {open.length === 0 ? <Empty>Nothing open.</Empty> : (
          <div className="divide-y">
            {open.map((t) => (
              <Link key={t.id} to="/tasks/$taskId" params={{ taskId: t.id }} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5 hover:bg-muted/40">
                <div className="min-w-0"><p className="truncate text-sm font-semibold">{t.title}</p><p className="text-xs text-muted-foreground">Due {fmtDate(t.internal_deadline)} · {num(Number(t.standard_hours), 1)}h</p></div>
                <StatusChip status={t.status as TaskStatus} />
              </Link>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
