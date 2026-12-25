import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Play } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { useTimerActions, type TaskRow } from "@/lib/data";
import { fmtDate, num } from "@/lib/format";
import { availableToday, planDay } from "@/lib/plan";
import { Card, CardTitle } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function DayPlan({ uid, today, tasks, loggedTodayMin }: { uid: string; today: string; tasks: TaskRow[]; loggedTodayMin: number }) {
  const { start } = useTimerActions();
  const open = tasks.filter((t) => t.assignee_id === uid && t.status !== "done" && t.status !== "review");
  const { data } = useQuery({
    queryKey: ["day-plan", uid, today, open.length],
    queryFn: async () => {
      const [wh, lv, te] = await Promise.all([
        supabase.from("settings").select("value").eq("key", "working_hours_per_day").maybeSingle(),
        supabase.from("leave_requests").select("id").eq("staff_id", uid).eq("status", "approved").lte("from_date", today).gte("to_date", today).limit(1),
        supabase.from("time_entries").select("task_id, minutes").eq("staff_id", uid).in("task_id", open.map((t) => t.id).slice(0, 300)),
      ]);
      const logged = new Map<string, number>();
      for (const e of te.data ?? []) if (e.task_id) logged.set(e.task_id, (logged.get(e.task_id) ?? 0) + Number(e.minutes ?? 0) / 60);
      return { wh: Number(wh.data?.value ?? 8), onLeave: (lv.data ?? []).length > 0, logged };
    },
  });
  if (!data) return null;
  const avail = availableToday(data.wh, data.onLeave ? data.wh : 0, loggedTodayMin / 60);
  const plan = planDay(open.map((t) => ({ ...t, standard_hours: Number(t.standard_hours), logged_hours: data.logged.get(t.id) ?? 0 })), avail);
  const pct = data.wh ? Math.min(100, (plan.total / data.wh) * 100) : 0;
  const row = (r: (typeof plan.planned)[number], muted: boolean) => (
    <div key={r.task.id} className={cn("grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2", muted && "opacity-60")}>
      <Link to="/tasks/$taskId" params={{ taskId: r.task.id }} className="min-w-0">
        <p className="truncate text-sm font-semibold">{r.task.title}</p>
        <p className="truncate text-xs text-muted-foreground">{r.task.clients?.name ?? "Internal"} · due {fmtDate(r.task.internal_deadline)} · {num(r.remaining, 2)}h left</p>
      </Link>
      {muted ? <span className="text-xs text-muted-foreground">{num(r.remaining, 2)}h</span> : (
        <div className="flex shrink-0 items-center gap-2">
          <span className="text-sm font-bold text-brand">{num(r.planned, 2)}h</span>
          <Button size="sm" onClick={() => start.mutate(r.task.id)} disabled={start.isPending}><Play className="mr-1 size-3.5" /> Start</Button>
        </div>
      )}
    </div>
  );
  return (
    <Card className="mb-4">
      <CardTitle>Today's plan</CardTitle>
      <p className="text-sm"><b className="text-brand">Planned {num(plan.total, 2)} of {num(data.wh, 1)} h</b>{data.onLeave && " · on leave today"}{loggedTodayMin > 0 && ` · ${num(loggedTodayMin / 60, 1)}h already logged`}</p>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-muted"><div className="h-full bg-saffron" style={{ width: `${pct}%` }} /></div>
      <div className="mt-3 divide-y">{plan.planned.length ? plan.planned.map((r) => row(r, false)) : <p className="py-2 text-sm text-muted-foreground">No time left to plan today.</p>}</div>
      {plan.rest.length > 0 && (
        <div className="mt-3 border-t pt-2">
          <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">Doesn't fit today · {plan.rest.length}</p>
          <div className="divide-y">{plan.rest.slice(0, 10).map((r) => row(r, true))}</div>
        </div>
      )}
    </Card>
  );
}
