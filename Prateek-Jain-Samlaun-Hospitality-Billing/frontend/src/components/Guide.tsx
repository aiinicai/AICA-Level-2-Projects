import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Short “what to do next” tip for non-technical staff */
export function Tip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[var(--line)] bg-[var(--color-accent-soft)] px-3 py-2.5 text-sm text-[var(--ink)] leading-snug shadow-sm",
        className
      )}
    >
      {children}
    </div>
  );
}

export function StepLabel({
  n,
  title,
  done,
}: {
  n: number;
  title: string;
  done?: boolean;
}) {
  return (
    <div className="flex items-center gap-2 mb-2">
      <span
        className={cn(
          "inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold",
          done ? "bg-ok text-white" : "bg-brand-900 text-white"
        )}
      >
        {n}
      </span>
      <h2 className="font-semibold text-base text-ink">{title}</h2>
    </div>
  );
}

export function PageTitle({
  title,
  help,
  action,
}: {
  title: string;
  help: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-1">
      <div className="min-w-0">
        <h1 className="font-display text-2xl sm:text-3xl text-brand-900">{title}</h1>
        <p className="text-sm text-muted mt-1 max-w-xl">{help}</p>
      </div>
      {action}
    </div>
  );
}
