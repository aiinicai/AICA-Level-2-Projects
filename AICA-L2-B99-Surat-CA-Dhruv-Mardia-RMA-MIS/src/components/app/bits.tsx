import type { ReactNode } from "react";
import { Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import { STATUS_CLASS, STATUS_LABEL, type TaskStatus } from "@/lib/tasks";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 grid grid-cols-[minmax(0,1fr)_auto] items-end gap-3">
      <div className="min-w-0">
        <h1 className="truncate text-2xl font-bold tracking-tight text-brand md:text-[28px]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap justify-end gap-2">{actions}</div>}
    </div>
  );
}
export function StatusChip({ status, className }: { status: TaskStatus; className?: string }) {
  return <span className={cn("inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-[11px] font-semibold", STATUS_CLASS[status], className)}>{STATUS_LABEL[status]}</span>;
}
export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-xl border bg-card p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]", className)}>{children}</div>;
}
export function CardTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-4 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
      <h2 className="truncate text-sm font-bold uppercase tracking-wide text-brand">{children}</h2>
      {right}
    </div>
  );
}
export function Kpi({ label, value, hint, tone = "default" }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "default" | "highlight" | "bad" | "good" }) {
  return (
    <Card className="p-4">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className={cn("mt-1 text-2xl font-extrabold tracking-tight",
        tone === "highlight" && "text-foreground", tone === "bad" && "text-red-600", tone === "good" && "text-emerald-700")}>
        {tone === "highlight" ? <span className="rounded-md bg-saffron px-1.5 text-saffron-foreground">{value}</span> : value}
      </p>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </Card>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">{children}</div>;
}
export function ComingNext({ title, points }: { title: string; points: string[] }) {
  return (
    <div>
      <PageHeader title={title} />
      <Card className="mx-auto max-w-xl py-10 text-center">
        <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-accent text-brand"><Sparkles className="size-6" /></div>
        <h2 className="text-lg font-bold">Coming next</h2>
        <p className="mt-1 text-sm text-muted-foreground">This module is planned for the next build pass. It will include:</p>
        <ul className="mx-auto mt-4 max-w-sm space-y-1.5 text-left text-sm">
          {points.map((p) => <li key={p} className="flex gap-2"><span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-saffron" />{p}</li>)}
        </ul>
      </Card>
    </div>
  );
}
