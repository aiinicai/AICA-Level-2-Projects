import { Link } from "@tanstack/react-router";
import { Play, UserPlus } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useNameOf, useTimer, useTimerActions, type TaskRow } from "@/lib/data";
import { fmtDate, todayIST } from "@/lib/format";
import { isOverdue } from "@/lib/tasks";
import { cn } from "@/lib/utils";
import { StatusChip } from "./bits";

export function StartButton({ task, compact }: { task: TaskRow; compact?: boolean }) {
  const { session } = useAuth();
  const { data } = useTimer();
  const { start } = useTimerActions();
  if (task.assignee_id !== session?.user.id || task.status === "done") return null;
  const running = data?.state === "running" && data.entry?.task_id === task.id;
  if (running) return <span className="shrink-0 rounded-lg bg-primary/10 px-2.5 py-1.5 text-xs font-semibold text-primary">Running</span>;
  return (
    <button onClick={(e) => { e.preventDefault(); e.stopPropagation(); start.mutate(task.id); }}
      className={cn("flex shrink-0 items-center gap-1 rounded-lg bg-primary font-semibold text-primary-foreground hover:bg-primary/90", compact ? "p-1.5" : "px-3 py-1.5 text-xs")}
      aria-label="Start timer">
      <Play className="size-3.5" />{!compact && "Start"}
    </button>
  );
}

export function TaskRowItem({ task, onAllocate }: { task: TaskRow; onAllocate?: (t: TaskRow) => void }) {
  const nameOf = useNameOf();
  const { isManager } = useAuth();
  const today = todayIST();
  const overdue = isOverdue(task.internal_deadline, task.status, today);
  return (
    <Link to="/tasks/$taskId" params={{ taskId: task.id }}
      className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 border-b px-4 py-3 last:border-0 hover:bg-muted/50 sm:flex">
      <div className="min-w-0 sm:flex-1">
        <p className="truncate text-sm font-semibold">{task.title}</p>
        <p className="truncate text-xs text-muted-foreground">
          {task.clients?.name ?? "Internal"} · <span className={cn(overdue && "font-semibold text-red-600")}>Due {fmtDate(task.internal_deadline)}</span>
          {isManager && <> · {nameOf(task.assignee_id)}</>}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <StatusChip status={task.status} />
        {isManager && onAllocate && task.status !== "done" && (
          <button onClick={(e) => { e.preventDefault(); e.stopPropagation(); onAllocate(task); }}
            className="flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold text-brand hover:bg-accent" aria-label="Allocate">
            <UserPlus className="size-3.5" /><span className="hidden sm:inline">{task.assignee_id ? "Reassign" : "Allocate"}</span>
          </button>
        )}
        <StartButton task={task} />
      </div>
    </Link>
  );
}

export function TaskCardItem({ task, draggable, onDragStart }: { task: TaskRow; draggable: boolean; onDragStart: (e: React.DragEvent) => void }) {
  const nameOf = useNameOf();
  const today = todayIST();
  const overdue = isOverdue(task.internal_deadline, task.status, today);
  return (
    <Link to="/tasks/$taskId" params={{ taskId: task.id }} draggable={draggable} onDragStart={onDragStart}
      className={cn("block rounded-lg border bg-card p-3 shadow-[0_1px_2px_rgba(0,0,0,0.04)] hover:border-brand/40", draggable && "cursor-grab active:cursor-grabbing")}>
      <p className="line-clamp-2 text-sm font-semibold">{task.title}</p>
      <p className="mt-0.5 truncate text-xs text-muted-foreground">{task.clients?.name ?? "Internal"}</p>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className={cn("text-[11px] font-medium text-muted-foreground", overdue && "font-semibold text-red-600")}>{fmtDate(task.internal_deadline)}</span>
        <div className="flex items-center gap-1.5">
          <span className="max-w-24 truncate text-[11px] text-slate-ink">{nameOf(task.assignee_id).split(" ").slice(-2).join(" ")}</span>
          <StartButton task={task} compact />
        </div>
      </div>
    </Link>
  );
}
