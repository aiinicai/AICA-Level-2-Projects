import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useClients, useTasks, useTeams } from "@/lib/data";
import { istToInstant, todayIST } from "@/lib/format";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";

const NONE = "__none";

export function CreateTaskDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { isPartner, profile } = useAuth();
  const { data: teams = [] } = useTeams();
  const { data: clients = [] } = useClients();
  const qc = useQueryClient();
  const [f, setF] = useState({ title: "", client: NONE, team: "", deadline: todayIST(), hours: "2", fee: "0", type: "general" });
  const [busy, setBusy] = useState(false);
  const team = isPartner ? f.team || profile?.team_id || "" : profile?.team_id ?? "";
  const { data: stds = [] } = useQuery({ queryKey: ["task-standards"], queryFn: async () => (await supabase.from("task_type_standards").select("*").order("name")).data ?? [] });
  const teamStds = stds.filter((s) => s.active && (!team || s.team_id === team));

  async function save() {
    setBusy(true);
    const { error } = await supabase.from("tasks").insert({
      title: f.title.trim(), client_id: f.client === NONE ? null : f.client, team_id: team, internal_deadline: f.deadline,
      standard_hours: Number(f.hours) || 1, fee: Number(f.fee) || 0, task_type: f.type, source: "adhoc", status: "in_queue",
      created_by: profile?.id ?? null,
    });
    setBusy(false);
    if (error) { toast.error(error.message); return; }
    toast.success("Task created in the team queue");
    qc.invalidateQueries({ queryKey: ["tasks"] });
    setF({ ...f, title: "" });
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader><DialogTitle className="text-brand">New ad-hoc task</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2"><Label>Title</Label><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="e.g. Reply to GST notice" /></div>
          <div className="space-y-1.5"><Label>Client</Label>
            <Select value={f.client} onValueChange={(v) => setF({ ...f, client: v })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value={NONE}>Internal (no client)</SelectItem>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5"><Label>Team</Label>
            <Select value={team} onValueChange={(v) => setF({ ...f, team: v })} disabled={!isPartner}>
              <SelectTrigger><SelectValue placeholder="Team" /></SelectTrigger>
              <SelectContent>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5"><Label>Internal deadline</Label><Input type="date" value={f.deadline} onChange={(e) => setF({ ...f, deadline: e.target.value })} /></div>
          <div className="space-y-1.5"><Label>Task type</Label>
            <Select value="" onValueChange={(v) => { const s = stds.find((x) => x.id === v); if (s) setF({ ...f, type: s.task_type, hours: String(s.standard_hours), title: f.title || s.name }); }}>
              <SelectTrigger><SelectValue placeholder={stds.find((x) => x.task_type === f.type && String(x.standard_hours) === f.hours)?.name ?? "Choose standard"} /></SelectTrigger>
              <SelectContent>{teamStds.map((s) => <SelectItem key={s.id} value={s.id}>{s.name} · {s.standard_hours}h</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5"><Label>Standard hours</Label><Input type="number" min="0.5" step="0.5" value={f.hours} onChange={(e) => setF({ ...f, hours: e.target.value })} /></div>
          <div className="space-y-1.5"><Label>Fee (₹)</Label><Input type="number" min="0" value={f.fee} onChange={(e) => setF({ ...f, fee: e.target.value })} /></div>
        </div>
        <DialogFooter><Button onClick={save} disabled={busy || f.title.trim().length < 3 || !team}>Save task</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ManualEntryDialog({ open, onOpenChange, defaultTask }: { open: boolean; onOpenChange: (o: boolean) => void; defaultTask?: string }) {
  const { session } = useAuth();
  const { data: tasks = [] } = useTasks();
  const qc = useQueryClient();
  const mine = tasks.filter((t) => t.assignee_id === session?.user.id && t.status !== "done");
  const [f, setF] = useState({ task: defaultTask ?? "", date: todayIST(), start: "10:00", minutes: "60", reason: "", field: false });
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    const started = istToInstant(f.date, f.start);
    const ended = new Date(new Date(started).getTime() + Number(f.minutes) * 60000).toISOString();
    const { error } = await supabase.from("time_entries").insert({
      staff_id: session!.user.id, task_id: f.task || defaultTask || null, started_at: started, ended_at: ended,
      is_manual: true, reason: f.reason.trim(), is_field: f.field,
    });
    setBusy(false);
    if (error) { toast.error(error.message); return; }
    toast.success("Manual entry added – pending approval");
    qc.invalidateQueries({ queryKey: ["entries"] });
    setF({ ...f, reason: "" });
    onOpenChange(false);
  }
  const taskVal = f.task || defaultTask || "";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader><DialogTitle className="text-brand">Add time manually</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2"><Label>Task</Label>
            <Select value={taskVal} onValueChange={(v) => setF({ ...f, task: v })}>
              <SelectTrigger><SelectValue placeholder="Choose task" /></SelectTrigger>
              <SelectContent>{mine.map((t) => <SelectItem key={t.id} value={t.id}>{t.title} · {t.clients?.name ?? "Internal"}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5"><Label>Date</Label><Input type="date" max={todayIST()} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></div>
          <div className="space-y-1.5"><Label>Start time</Label><Input type="time" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></div>
          <div className="space-y-1.5"><Label>Minutes</Label><Input type="number" min="5" step="5" value={f.minutes} onChange={(e) => setF({ ...f, minutes: e.target.value })} /></div>
          <div className="flex items-end gap-2 pb-2"><Switch checked={f.field} onCheckedChange={(v) => setF({ ...f, field: v })} id="fld" /><Label htmlFor="fld">Field work</Label></div>
          <div className="space-y-1.5 sm:col-span-2"><Label>Reason (required)</Label><Textarea rows={2} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="Why the timer wasn't used" /></div>
        </div>
        <DialogFooter><Button onClick={save} disabled={busy || !taskVal || f.reason.trim().length < 3 || Number(f.minutes) < 5}>Add entry</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
