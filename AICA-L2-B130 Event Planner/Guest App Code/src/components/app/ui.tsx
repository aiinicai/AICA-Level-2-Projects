import type { LucideIcon } from "lucide-react";
import { cloneElement, isValidElement, useId, type ReactNode } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export function PageTitle({
  title,
  lead,
  action,
}: {
  title: string;
  lead?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-3xl font-semibold text-foreground md:text-4xl">{title}</h1>
        {lead ? <p className="mt-1 text-muted-foreground">{lead}</p> : null}
      </div>
      {action ? <div className="min-w-0 max-w-full">{action}</div> : null}
    </div>
  );
}

export function Panel({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={cn("panel p-5", className)}>{children}</section>;
}

export function EmptyState({
  icon: Icon,
  text,
  children,
}: {
  icon: LucideIcon;
  text: string;
  children?: ReactNode;
}) {
  return (
    <div className="panel flex flex-col items-center gap-3 px-6 py-10 text-center">
      <span className="grid h-14 w-14 place-items-center rounded-full bg-soft text-primary">
        <Icon className="h-7 w-7" aria-hidden />
      </span>
      <p className="text-muted-foreground">{text}</p>
      {children}
    </div>
  );
}

export function SkeletonCards({ count = 3 }: { count?: number }) {
  return (
    <div className="grid gap-4" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="panel space-y-3 p-5">
          <Skeleton className="h-6 w-2/5" />
          <Skeleton className="h-4 w-4/5" />
          <Skeleton className="h-4 w-3/5" />
        </div>
      ))}
    </div>
  );
}

export function Chip({
  active,
  children,
  onClick,
}: {
  active: boolean;
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "press min-h-11 shrink-0 rounded-full border px-5 font-semibold",
        active
          ? "border-primary bg-primary text-primary-foreground shadow-sm"
          : "border-border bg-card text-foreground hover:bg-accent",
      )}
    >
      {children}
    </button>
  );
}

export function ChipRow({ children }: { children: ReactNode }) {
  return <div className="-mx-4 mb-5 flex gap-2 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-wrap md:px-0">{children}</div>;
}

/** The roundel or script logo. Dark themes give it a soft ivory badge so it stays readable. */
export function Logo({
  kind,
  className,
  priority = false,
}: {
  kind: "roundel" | "script";
  className?: string;
  priority?: boolean;
}) {
  const roundel = kind === "roundel";
  return (
    <span
      className={cn(
        "inline-grid place-items-center bg-logo-badge",
        roundel ? "rounded-full p-1" : "rounded-3xl px-5 py-3",
        className,
      )}
    >
      <img
        src={roundel ? "/logo-roundel.png" : "/logo-script.png"}
        alt={roundel ? "Family roundel" : "Elimullil"}
        width={roundel ? 512 : 900}
        height={roundel ? 426 : 451}
        className="logo-ink h-full w-full object-contain"
        {...(priority ? { fetchPriority: "high" as const } : { loading: "lazy" as const })}
      />
    </span>
  );
}

export function VegMark({ veg }: { veg: boolean }) {
  return (
    <span
      role="img"
      aria-label={veg ? "Vegetarian" : "Non-vegetarian"}
      className={cn(
        "grid h-5 w-5 shrink-0 place-items-center rounded-sm border-2",
        veg ? "border-veg" : "border-nonveg",
      )}
    >
      <span className={cn("h-2.5 w-2.5 rounded-full", veg ? "bg-veg" : "bg-nonveg")} />
    </span>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="block space-y-1.5">
      <label htmlFor={id} className="block font-semibold text-foreground">{label}</label>
      {isValidElement<{ id?: string; "aria-describedby"?: string }>(children)
        ? cloneElement(children, { id, ...(hint ? { "aria-describedby": `${id}-hint` } : {}) })
        : children}
      {hint ? <span id={`${id}-hint`} className="block text-sm text-muted-foreground">{hint}</span> : null}
    </div>
  );
}

export const selectClass =
  "h-12 w-full rounded-xl border border-input bg-card px-3 text-base text-foreground shadow-xs";
