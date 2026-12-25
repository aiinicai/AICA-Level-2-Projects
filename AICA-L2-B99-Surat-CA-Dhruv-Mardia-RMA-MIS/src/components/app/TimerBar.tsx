import { useEffect, useState } from "react";
import { Pause, Play, Square } from "lucide-react";
import { useTimer, useTimerActions } from "@/lib/data";
import { hms } from "@/lib/format";

export function TimerBar() {
  const { data } = useTimer();
  const { stop, pause, start } = useTimerActions();
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (data?.state !== "running") return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [data?.state]);
  if (!data || data.state === "idle" || !data.entry) return null;
  const e = data.entry;
  const task = e.tasks as { title: string; clients: { name: string } | null } | null;
  const secs = data.state === "running" ? (now - new Date(e.started_at).getTime()) / 1000 : 0;

  return (
    <div className="fixed inset-x-0 bottom-16 z-40 px-3 pb-2 md:bottom-0 md:left-(--rma-sidebar) md:px-6 md:pb-4">
      <div className="mx-auto flex max-w-3xl items-center gap-3 rounded-xl bg-primary px-4 py-2.5 text-primary-foreground shadow-lg">
        <span className={`size-2.5 shrink-0 rounded-full ${data.state === "running" ? "animate-pulse bg-saffron" : "bg-white/40"}`} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold">{task?.title ?? "Task"}</p>
          <p className="truncate text-xs text-white/70">{task?.clients?.name ?? "Internal"}{data.state === "paused" && " · paused"}</p>
        </div>
        {data.state === "running" && <span className="shrink-0 font-mono text-base font-bold tabular-nums">{hms(secs)}</span>}
        {data.state === "running" ? (
          <button aria-label="Pause timer" onClick={() => pause.mutate()} className="shrink-0 rounded-lg p-2 hover:bg-white/10"><Pause className="size-4" /></button>
        ) : (
          <button aria-label="Resume timer" onClick={() => e.task_id && start.mutate(e.task_id)} className="shrink-0 rounded-lg p-2 hover:bg-white/10"><Play className="size-4" /></button>
        )}
        <button aria-label="Stop timer" onClick={() => stop.mutate()} className="flex shrink-0 items-center gap-1 rounded-lg bg-white/15 px-3 py-1.5 text-xs font-semibold hover:bg-white/25">
          <Square className="size-3.5" /> Stop
        </button>
      </div>
    </div>
  );
}
