import { useEffect, useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { KanbanSquare, List, Loader2, Plus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useClients, useTasks, useTeams, type TaskRow } from "@/lib/data";
import { todayIST } from "@/lib/format";
import { bucketFor, canMoveTo, STATUSES, STATUS_LABEL, type Bucket, type TaskStatus } from "@/lib/tasks";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";
import { Card, Empty, PageHeader } from "@/components/app/bits";
import { TaskCardItem, TaskRowItem } from "@/components/app/TaskItems";
import { AllocateDrawer } from "@/components/app/AllocateDrawer";
import { FreeChips } from "@/components/app/FreeChips";
import { CreateTaskDialog } from "@/components/app/Dialogs";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

type Search = { scope?: string | undefined; team?: string | undefined; client?: string | undefined; status?: string | undefined };
export const Route = createFileRoute("/_app/tasks/")({
  validateSearch: (s: Record<string, unknown>): Search => ({
    scope: typeof s["scope"] === "string" ? s["scope"] : undefined,
    team: typeof s["team"] === "string" ? s["team"] : undefined,
    client: typeof s["client"] === "string" ? s["client"] : undefined,
    status: typeof s["status"] === "string" ? s["status"] : undefined,
  }),
  head: () => ({ meta: [{ title: "Tasks – RMA MIS" }] }),
  component: TasksPage,
});

const ALL = "all";
const VIEW_KEY = "rma.tasks.view";

function TasksPage() {
  const { session, isManager, isPartner, profile } = useAuth();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const isMobile = useIsMobile();
  const { data: tasks = [], isLoading } = useTasks();
  const { data: teams = [] } = useTeams();
  const { data: clients = [] } = useClients();
  const [view, setView] = useState<"list" | "kanban" | null>(null);
  const [allocating, setAllocating] = useState<TaskRow | null>(null);
  const [creating, setCreating] = useState(false);
  const qc = useQueryClient();
  const today = todayIST();
  const me = session?.user.id;

  useEffect(() => {
    const saved = localStorage.getItem(VIEW_KEY);
    setView(saved === "list" || saved === "kanban" ? saved : isMobile ? "list" : "kanban");
  }, [isMobile]);
  const chooseView = (v: "list" | "kanban") => { setView(v); localStorage.setItem(VIEW_KEY, v); };

  const scopes: [string, string][] = isManager ? [["mine", "My tasks"], ["queue", "Team queue"], ["all", isPartner ? "All tasks" : "My team"]] : [["mine", "My tasks"]];
  const scope = search.scope ?? (isManager ? "all" : "mine");
  const set = (k: keyof Search, v: string) => navigate({ to: ".", search: (p) => ({ ...p, [k]: v === ALL ? undefined : v }), replace: true });

  const filtered = useMemo(() => tasks.filter((t) => {
    if (scope === "mine" && t.assignee_id !== me) return false;
    if (scope === "queue" && t.assignee_id) return false;
    if (search.team && t.team_id !== search.team) return false;
    if (search.client && t.client_id !== search.client) return false;
    if (search.status && t.status !== search.status) return false;
    if (!search.status && view === "list" && t.status === "done" && (t.completed_at ?? "").slice(0, 10) < today) return false;
    return true;
  }), [tasks, scope, me, search, view, today]);

  async function move(task: TaskRow, to: TaskStatus) {
    if (!canMoveTo(isManager, task.status, to)) { toast.error(isManager ? "No change" : "You can only start a task or send it for review"); return; }
    if (!isManager && task.assignee_id !== me) { toast.error("Only the assignee can move this task"); return; }
    qc.setQueryData<TaskRow[]>(["tasks"], (old) => old?.map((t) => (t.id === task.id ? { ...t, status: to } : t)));
    const { error } = await supabase.from("tasks").update({ status: to }).eq("id", task.id);
    if (error) toast.error(error.message); else toast.success(`Moved to ${STATUS_LABEL[to]}`);
    qc.invalidateQueries({ queryKey: ["tasks"] });
  }

  const buckets: Bucket[] = ["Overdue", "Today", "This week", "Later"];
  const grouped = buckets.map((b) => ({ b, items: filtered.filter((t) => bucketFor(t.internal_deadline, t.status, today) === b) }));

  return (
    <div>
      <PageHeader title="Tasks" subtitle={`${filtered.length} tasks`} actions={
        <>
          <div className="flex rounded-lg border bg-card p-0.5">
            <button aria-label="List view" onClick={() => chooseView("list")} className={cn("rounded-md p-1.5", view === "list" && "bg-accent text-brand")}><List className="size-4" /></button>
            <button aria-label="Kanban view" onClick={() => chooseView("kanban")} className={cn("rounded-md p-1.5", view === "kanban" && "bg-accent text-brand")}><KanbanSquare className="size-4" /></button>
          </div>
          {isManager && <Button onClick={() => setCreating(true)}><Plus className="mr-1 size-4" /> New task</Button>}
        </>
      } />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg border bg-card p-0.5">
          {scopes.map(([k, l]) => (
            <button key={k} onClick={() => set("scope", k)} className={cn("rounded-md px-3 py-1.5 text-xs font-semibold text-slate-ink", scope === k && "bg-brand text-white")}>{l}</button>
          ))}
        </div>
        {isPartner && (
          <Select value={search.team ?? ALL} onValueChange={(v) => set("team", v)}>
            <SelectTrigger className="h-9 w-40 bg-card"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value={ALL}>All teams</SelectItem>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent>
          </Select>
        )}
        <Select value={search.client ?? ALL} onValueChange={(v) => set("client", v)}>
          <SelectTrigger className="h-9 w-44 bg-card"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All clients</SelectItem>{clients.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={search.status ?? ALL} onValueChange={(v) => set("status", v)}>
          <SelectTrigger className="h-9 w-36 bg-card"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>Open + today</SelectItem>{STATUSES.map((s) => <SelectItem key={s} value={s}>{STATUS_LABEL[s]}</SelectItem>)}</SelectContent>
        </Select>
      </div>

      {scope === "queue" && isManager && <FreeChips team={search.team ?? profile?.team_id} />}
      {isLoading || !view ? <Loader2 className="size-6 animate-spin text-brand" /> : view === "list" ? (
        <div className="space-y-5">
          {grouped.every((g) => g.items.length === 0) && <Empty>No tasks match these filters.</Empty>}
          {grouped.filter((g) => g.items.length > 0).map((g) => (
            <section key={g.b}>
              <h2 className={cn("mb-2 text-xs font-bold uppercase tracking-wide", g.b === "Overdue" ? "text-red-600" : "text-brand")}>{g.b} · {g.items.length}</h2>
              <Card className="overflow-hidden p-0">{g.items.slice(0, 150).map((t) => <TaskRowItem key={t.id} task={t} onAllocate={setAllocating} />)}</Card>
            </section>
          ))}
        </div>
      ) : (
        <Kanban tasks={filtered} canDrag={(t) => isManager || t.assignee_id === me} onMove={move} />
      )}

      <AllocateDrawer task={allocating} onClose={() => setAllocating(null)} />
      <CreateTaskDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function Kanban({ tasks, canDrag, onMove }: { tasks: TaskRow[]; canDrag: (t: TaskRow) => boolean; onMove: (t: TaskRow, s: TaskStatus) => void }) {
  const [over, setOver] = useState<TaskStatus | null>(null);
  const byId = new Map(tasks.map((t) => [t.id, t]));
  return (
    <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-4 md:mx-0 md:px-0">
      {STATUSES.map((s) => {
        const items = tasks.filter((t) => t.status === s);
        return (
          <div key={s}
            onDragOver={(e) => { e.preventDefault(); setOver(s); }} onDragLeave={() => setOver(null)}
            onDrop={(e) => { e.preventDefault(); setOver(null); const t = byId.get(e.dataTransfer.getData("text/task")); if (t) onMove(t, s); }}
            className={cn("flex w-64 shrink-0 flex-col rounded-xl border bg-muted/50 p-2", over === s && "border-saffron bg-saffron/10")}>
            <p className="mb-2 flex items-center justify-between px-1 text-xs font-bold uppercase tracking-wide text-brand">{STATUS_LABEL[s]}<span className="rounded-full bg-card px-2 py-0.5 text-[11px] text-slate-ink">{items.length}</span></p>
            <div className="max-h-[65vh] space-y-2 overflow-y-auto">
              {items.slice(0, 60).map((t) => (
                <TaskCardItem key={t.id} task={t} draggable={canDrag(t)} onDragStart={(e) => e.dataTransfer.setData("text/task", t.id)} />
              ))}
              {items.length > 60 && <p className="px-1 text-[11px] text-muted-foreground">+{items.length - 60} more – use filters</p>}
            </div>
          </div>
        );
      })}
    </div>
  );
}
