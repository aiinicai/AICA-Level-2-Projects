import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth";
import { useTasks, useTeams } from "@/lib/data";
import { inr, num } from "@/lib/format";
import { LEVELS, useProfiles } from "@/lib/masters";
import { addStaff } from "@/lib/staff.functions";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/staff/")({
  head: () => ({ meta: [{ title: "Staff – RMA MIS" }, { name: "description", content: "Staff directory, cost and current load." }] }),
  component: Staff,
});

function loadOf(tasks: { assignee_id: string | null; status: string; standard_hours: number }[], id: string) {
  return tasks.filter((t) => t.assignee_id === id && t.status !== "done").reduce((s, t) => s + Number(t.standard_hours), 0);
}

function Staff() {
  const { isPartner } = useAuth();
  const { data: all = [] } = useProfiles();
  const people = all.filter((p) => p.status === "active");
  const { data: teams = [] } = useTeams();
  const { data: tasks = [] } = useTasks();
  const [add, setAdd] = useState(false);
  const groups = [...teams.map((t) => ({ id: t.id as string | null, name: t.name })), { id: null, name: "Partners / no team" }]
    .map((g) => ({ ...g, people: people.filter((p) => p.team_id === g.id) })).filter((g) => g.people.length);
  return (
    <div>
      <PageHeader title="Staff" subtitle={`${people.length} people`} actions={isPartner && <Button onClick={() => setAdd(true)}><Plus className="mr-1 size-4" /> Add staff</Button>} />
      {groups.length === 0 && <Empty>No staff visible.</Empty>}
      <div className="grid gap-4 lg:grid-cols-2">
        {groups.map((g) => (
          <Card key={g.name}>
            <CardTitle right={<span className="text-xs text-muted-foreground">{g.people.length}</span>}>{g.name}</CardTitle>
            <div className="divide-y">
              {g.people.map((p) => {
                const load = loadOf(tasks, p.id);
                return (
                  <Link key={p.id} to="/staff/$staffId" params={{ staffId: p.id }} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5 hover:bg-muted/40">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{p.full_name}{p.is_team_head && <span className="ml-2 rounded-full bg-saffron px-1.5 py-0.5 text-[10px] font-bold text-saffron-foreground">Head</span>}</p>
                      <p className="truncate text-xs text-muted-foreground">{p.designation} · {p.level}{isPartner && <> · {inr(Number(p.cost_rate_per_hour))}/hr</>}</p>
                    </div>
                    <div className="w-24 text-right">
                      <p className={cn("text-sm font-bold", load > 60 && "text-red-600")}>{num(load, 1)}h</p>
                      <p className="text-[11px] text-muted-foreground">open load</p>
                    </div>
                  </Link>
                );
              })}
            </div>
          </Card>
        ))}
      </div>
      {isPartner && <AddStaffDialog open={add} onOpenChange={setAdd} />}
    </div>
  );
}

function AddStaffDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { data: teams = [] } = useTeams();
  const qc = useQueryClient();
  const run = useServerFn(addStaff);
  const [f, setF] = useState({ full_name: "", email: "", designation: "Article Assistant", level: "Article", team_id: "", monthly_cost: "10000", role: "staff" as "staff" | "team_head", password: "" });
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      await run({ data: { ...f, team_id: f.team_id || null, monthly_cost: Number(f.monthly_cost) || 0 } });
      toast.success("Staff login created");
      qc.invalidateQueries({ queryKey: ["profiles"] }); qc.invalidateQueries({ queryKey: ["directory"] });
      onOpenChange(false);
    } catch (e) { toast.error(e instanceof Error ? e.message : "Could not add staff"); }
    setBusy(false);
  }
  const inp = (k: "full_name" | "email" | "designation" | "monthly_cost" | "password", label: string, type = "text") => (
    <div className="space-y-1.5"><Label>{label}</Label><Input type={type} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>
  );
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader><DialogTitle className="text-brand">Add staff</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          {inp("full_name", "Full name")}{inp("email", "Email", "email")}{inp("designation", "Designation")}
          <div className="space-y-1.5"><Label>Level</Label>
            <Select value={f.level} onValueChange={(v) => setF({ ...f, level: v })}><SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>{LEVELS.map((l) => <SelectItem key={l} value={l}>{l}</SelectItem>)}</SelectContent></Select>
          </div>
          <div className="space-y-1.5"><Label>Team</Label>
            <Select value={f.team_id} onValueChange={(v) => setF({ ...f, team_id: v })}><SelectTrigger><SelectValue placeholder="Team" /></SelectTrigger>
              <SelectContent>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select>
          </div>
          <div className="space-y-1.5"><Label>Role</Label>
            <Select value={f.role} onValueChange={(v) => setF({ ...f, role: v as "staff" | "team_head" })}><SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="staff">Staff</SelectItem><SelectItem value="team_head">Team head</SelectItem></SelectContent></Select>
          </div>
          {inp("monthly_cost", "Monthly cost ₹", "number")}{inp("password", "First password (min 8)", "password")}
        </div>
        <DialogFooter><Button onClick={save} disabled={busy || !f.full_name || !f.email || f.password.length < 8}>Create login</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
