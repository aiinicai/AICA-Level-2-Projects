import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Clock, Loader2, Plus, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { TASK_SELECT, useNameOf, type TaskRow } from "@/lib/data";
import { fmtDate, fmtDateTime, hours, inr, todayIST } from "@/lib/format";
import { canMoveTo, isOverdue, STATUS_LABEL, type TaskStatus } from "@/lib/tasks";
import { Card, CardTitle, StatusChip } from "@/components/app/bits";
import { StartButton } from "@/components/app/TaskItems";
import { AllocateDrawer } from "@/components/app/AllocateDrawer";
import { ManualEntryDialog } from "@/components/app/Dialogs";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";

export const Route = createFileRoute("/_app/tasks/$taskId")({
  head: () => ({ meta: [{ title: "Task – RMA MIS" }] }),
  component: TaskDetail,
});

function TaskDetail() {
  const { taskId } = Route.useParams();
  const { isManager, session } = useAuth();
  const nameOf = useNameOf();
  const qc = useQueryClient();
  const [allocating, setAllocating] = useState(false);
  const [manual, setManual] = useState(false);
  const [comment, setComment] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["task", taskId],
    queryFn: async () => {
      const [t, cl, cm, te, h] = await Promise.all([
        supabase.from("tasks").select(TASK_SELECT).eq("id", taskId).maybeSingle(),
        supabase.from("task_checklist").select("*").eq("task_id", taskId).order("position"),
        supabase.from("task_comments").select("*").eq("task_id", taskId).order("created_at"),
        supabase.from("time_entries").select("*").eq("task_id", taskId).order("started_at", { ascending: false }),
        supabase.from("task_status_history").select("*").eq("task_id", taskId).order("changed_at", { ascending: false }),
      ]);
      return { task: t.data as TaskRow | null, checklist: cl.data ?? [], comments: cm.data ?? [], entries: te.data ?? [], history: h.data ?? [] };
    },
  });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["task", taskId] }); qc.invalidateQueries({ queryKey: ["tasks"] }); };

  if (isLoading) return <Loader2 className="size-6 animate-spin text-brand" />;
  const task = data?.task;
  if (!task) return <Card>Task not found or you don't have access. <Link to="/tasks" className="font-semibold text-brand">Back to tasks</Link></Card>;
  const mine = task.assignee_id === session?.user.id;
  const loggedMin = data.entries.reduce((s, e) => s + Number(e.minutes ?? 0), 0);
  const overdue = isOverdue(task.internal_deadline, task.status, todayIST());

  async function setStatus(to: TaskStatus) {
    const { error } = await supabase.from("tasks").update({ status: to }).eq("id", taskId);
    if (error) toast.error(error.message); else toast.success(`Moved to ${STATUS_LABEL[to]}`);
    refresh();
  }
  const actions: { to: TaskStatus; label: string; primary?: boolean }[] = [];
  if (mine || isManager) {
    if (["allocated", "rework"].includes(task.status)) actions.push({ to: "in_progress", label: "Start work" });
    if (["in_progress", "rework"].includes(task.status)) actions.push({ to: "review", label: "Submit for review", primary: true });
  }
  if (isManager && task.status === "review") { actions.push({ to: "done", label: "Approve & mark done", primary: true }, { to: "rework", label: "Send back for rework" }); }
  if (isManager && task.status === "done") actions.push({ to: "review", label: "Reopen to review" });

  return (
    <div>
      <Link to="/tasks" className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-slate-ink hover:text-brand"><ArrowLeft className="size-4" /> Tasks</Link>
      <div className="mb-6 grid grid-cols-[minmax(0,1fr)_auto] gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2"><StatusChip status={task.status} />{task.rework_count > 0 && <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] font-semibold text-orange-800">Rework ×{task.rework_count}</span>}</div>
          <h1 className="mt-2 text-2xl font-bold text-brand">{task.title}</h1>
          <p className="text-sm text-muted-foreground">{task.clients?.name ?? "Internal"} · {nameOf(task.assignee_id)}</p>
        </div>
        <StartButton task={task} />
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
        {[
          ["Internal deadline", <span key="d" className={overdue ? "text-red-600" : ""}>{fmtDate(task.internal_deadline)}</span>],
          ["Statutory due", fmtDate(task.statutory_due_date)],
          ["Standard hours", hours(Number(task.standard_hours) * 60)],
          ["Logged", hours(loggedMin)],
          ["Fee", isManager ? inr(Number(task.fee)) : "—"],
        ].map(([l, v]) => <Card key={String(l)} className="p-3"><p className="text-xs text-muted-foreground">{l}</p><p className="mt-0.5 font-bold">{v}</p></Card>)}
      </div>

      <div className="mb-6 flex flex-wrap gap-2">
        {actions.filter((a) => canMoveTo(isManager, task.status, a.to)).map((a) => (
          <Button key={a.to + a.label} variant={a.primary ? "default" : "outline"} onClick={() => setStatus(a.to)}>{a.label}</Button>
        ))}
        {isManager && task.status !== "done" && <Button variant="outline" onClick={() => setAllocating(true)}><UserPlus className="mr-1 size-4" />{task.assignee_id ? "Reassign" : "Allocate"}</Button>}
        {mine && <Button variant="outline" onClick={() => setManual(true)}><Clock className="mr-1 size-4" /> Add time manually</Button>}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle right={<span className="text-xs text-muted-foreground">{data.checklist.filter((c) => c.done).length}/{data.checklist.length}</span>}>Checklist</CardTitle>
          {data.checklist.length === 0 && <p className="text-sm text-muted-foreground">No checklist for this task.</p>}
          <div className="space-y-2">
            {data.checklist.map((c) => (
              <label key={c.id} className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted/60">
                <Checkbox checked={c.done} onCheckedChange={async (v) => { await supabase.from("task_checklist").update({ done: !!v }).eq("id", c.id); refresh(); }} />
                <span className={c.done ? "text-sm text-muted-foreground line-through" : "text-sm"}>{c.label}</span>
              </label>
            ))}
          </div>
        </Card>

        <Card>
          <CardTitle>Comments</CardTitle>
          <div className="mb-3 max-h-72 space-y-3 overflow-y-auto">
            {data.comments.length === 0 && <p className="text-sm text-muted-foreground">No comments yet.</p>}
            {data.comments.map((c) => (
              <div key={c.id} className="rounded-lg bg-muted/60 p-3">
                <p className="text-xs font-semibold">{nameOf(c.author_id)} <span className="font-normal text-muted-foreground">· {fmtDateTime(c.created_at)}</span></p>
                <p className="mt-1 whitespace-pre-wrap text-sm">{c.body}</p>
              </div>
            ))}
          </div>
          <div className="flex gap-2">
            <Textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Write a comment" />
            <Button disabled={!comment.trim()} onClick={async () => {
              const { error } = await supabase.from("task_comments").insert({ task_id: taskId, body: comment.trim(), author_id: session!.user.id });
              if (error) toast.error(error.message); else { setComment(""); refresh(); }
            }}><Plus className="size-4" /></Button>
          </div>
        </Card>

        <Card>
          <CardTitle right={<span className="text-xs font-semibold">{hours(loggedMin)}</span>}>Time log</CardTitle>
          {data.entries.length === 0 && <p className="text-sm text-muted-foreground">No time logged yet.</p>}
          <div className="divide-y">
            {data.entries.map((e) => (
              <div key={e.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 py-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{nameOf(e.staff_id)}{e.is_manual && <span className="ml-1.5 text-[11px] text-amber-700">manual</span>}</p>
                  <p className="truncate text-xs text-muted-foreground">{fmtDateTime(e.started_at)}{e.reason ? ` · ${e.reason}` : ""}</p>
                </div>
                <div className="text-right">
                  <p className="text-sm font-semibold">{e.ended_at ? hours(Number(e.minutes), 2) : "running"}</p>
                  <p className={`text-[11px] ${e.status === "approved" ? "text-emerald-700" : e.status === "rejected" ? "text-red-600" : "text-amber-700"}`}>{e.status}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardTitle>Status history</CardTitle>
          <ol className="space-y-3 border-l-2 border-accent pl-4">
            {data.history.map((h) => (
              <li key={h.id} className="relative">
                <span className="absolute -left-[21px] top-1.5 size-2.5 rounded-full bg-brand" />
                <p className="text-sm">
                  {h.from_status ? <>{STATUS_LABEL[h.from_status]} → </> : null}<b>{h.to_status ? STATUS_LABEL[h.to_status] : ""}</b>
                  {h.to_assignee !== h.from_assignee && h.to_assignee && <> · assigned to {nameOf(h.to_assignee)}</>}
                </p>
                <p className="text-xs text-muted-foreground">{fmtDateTime(h.changed_at)}{h.changed_by ? ` · by ${nameOf(h.changed_by)}` : " · system"}</p>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      <AllocateDrawer task={allocating ? task : null} onClose={() => { setAllocating(false); refresh(); }} />
      <ManualEntryDialog open={manual} onOpenChange={(o) => { setManual(o); if (!o) refresh(); }} defaultTask={task.id} />
    </div>
  );
}
