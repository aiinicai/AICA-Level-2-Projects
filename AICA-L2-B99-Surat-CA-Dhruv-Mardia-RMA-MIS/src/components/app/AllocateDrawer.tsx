import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import type { TaskRow } from "@/lib/data";
import { fmtDate } from "@/lib/format";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { FreeChips } from "@/components/app/FreeChips";

export function AllocateDrawer({ task, onClose }: { task: TaskRow | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [other, setOther] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const { data: sugg = [], isLoading, error } = useQuery({
    queryKey: ["suggest", task?.id],
    enabled: !!task,
    queryFn: async () => {
      const { data, error } = await supabase.rpc("suggest_assignees", { _task: task!.id });
      if (error) throw error;
      return data ?? [];
    },
  });
  const top = sugg.slice(0, 3);

  async function allocate(staffId: string, overrideReason?: string) {
    if (!task) return;
    setBusy(true);
    if (overrideReason !== undefined) {
      const { error } = await supabase.from("allocation_overrides").insert({ task_id: task.id, suggested_id: top[0]?.staff_id ?? null, chosen_id: staffId, reason: overrideReason });
      if (error) { setBusy(false); toast.error(error.message); return; }
    }
    const { error } = await supabase.from("tasks").update({ assignee_id: staffId }).eq("id", task.id);
    setBusy(false);
    if (error) { toast.error(error.message); return; }
    toast.success("Task allocated");
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task", task.id] });
    setOther(""); setReason("");
    onClose();
  }

  return (
    <Sheet open={!!task} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-md">
        <SheetHeader>
          <SheetTitle className="text-brand">Allocate task</SheetTitle>
          <SheetDescription>{task?.title} · {task?.clients?.name ?? "Internal"} · due {fmtDate(task?.internal_deadline)}</SheetDescription>
        </SheetHeader>
        <div className="space-y-5 px-4 pb-6">
          <FreeChips team={task?.team_id} />
          <div>
            <p className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-ink"><Sparkles className="size-3.5 text-saffron" /> Suggested</p>
            {isLoading && <Loader2 className="size-5 animate-spin text-brand" />}
            {error && <p className="text-sm text-red-600">Suggestions are not available for this task.</p>}
            <div className="space-y-2">
              {top.map((s, i) => (
                <div key={s.staff_id} className="rounded-xl border p-3">
                  <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{i === 0 && <span className="mr-1.5 rounded bg-saffron px-1.5 py-0.5 text-[10px] font-bold text-saffron-foreground">BEST</span>}{s.full_name}</p>
                      <p className="truncate text-xs text-muted-foreground">{s.designation}</p>
                    </div>
                    <span className="text-lg font-extrabold text-brand">{Math.round(Number(s.score))}</span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-ink">{s.reason}</p>
                  <Button size="sm" className="mt-2 w-full" disabled={busy} onClick={() => allocate(s.staff_id)}>Allocate to {s.full_name.split(" ")[0]}</Button>
                </div>
              ))}
              {!isLoading && !error && top.length === 0 && <p className="text-sm text-muted-foreground">No one in this team is available.</p>}
            </div>
          </div>
          {sugg.length > 0 && (
            <div className="space-y-2 rounded-xl bg-muted/60 p-3">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-ink">Choose someone else</p>
              <Select value={other} onValueChange={setOther}>
                <SelectTrigger className="bg-card"><SelectValue placeholder="Select team member" /></SelectTrigger>
                <SelectContent>{sugg.map((s) => <SelectItem key={s.staff_id} value={s.staff_id}>{s.full_name} · {Math.round(Number(s.score))}</SelectItem>)}</SelectContent>
              </Select>
              <Label htmlFor="ovr" className="text-xs">Reason for override (required)</Label>
              <Textarea id="ovr" rows={2} className="bg-card" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Client relationship, knows the books" />
              <Button variant="outline" className="w-full" disabled={busy || !other || reason.trim().length < 3} onClick={() => allocate(other, reason.trim())}>Allocate with override</Button>
            </div>
          )}
          <p className="text-[11px] text-muted-foreground">Ranking: 40% spare capacity till deadline · 30% skill · 15% client familiarity · 15% availability. People on approved leave today are excluded.</p>
        </div>
      </SheetContent>
    </Sheet>
  );
}
