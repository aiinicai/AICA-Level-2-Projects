import { animate, motion, useMotionValue, useTransform } from "motion/react"
import { CheckCircle2, CircleDashed, Clock3, Sparkles, XCircle, type LucideIcon } from "lucide-react"
import { useEffect, type ReactNode } from "react"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { Risk, Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

export const STAGE_META: Record<Stage, { label: string; icon: LucideIcon; pill: string; dot: string }> = {
  approved: { label: "Approved", icon: CheckCircle2, pill: "bg-emerald-500/12 text-emerald-700 ring-emerald-500/25 dark:text-emerald-300", dot: "bg-emerald-500" },
  in_process: { label: "Under process", icon: Clock3, pill: "bg-amber-500/12 text-amber-700 ring-amber-500/25 dark:text-amber-300", dot: "bg-amber-500" },
  rejected: { label: "Rejected", icon: XCircle, pill: "bg-red-500/12 text-red-700 ring-red-500/25 dark:text-red-300", dot: "bg-red-500" },
  draft: { label: "Draft", icon: CircleDashed, pill: "bg-slate-500/12 text-slate-700 ring-slate-500/25 dark:text-slate-300", dot: "bg-slate-400" },
}

/** Diagonal corner ribbon: Approved, Under process, Rejected or Draft. Parent needs `ez-ribbon-wrap`. */
export function Ribbon({ stage, label }: { stage: Stage; label?: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, x: 30, y: -30 }}
      animate={{ opacity: 1, x: 0, y: 0 }}
      transition={{ type: "spring", stiffness: 260, damping: 22, delay: 0.1 }}
      className="ez-ribbon"
      data-stage={stage}
    >
      {label ?? STAGE_META[stage].label}
    </motion.div>
  )
}

/** Status pill with the exact workflow status; pulses while the claim is moving. */
export function StatusPill({ stage, status, className }: { stage: Stage; status: string; className?: string }) {
  const m = STAGE_META[stage]
  const Icon = m.icon
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", m.pill, className)}>
      <span className="relative flex size-2">
        {stage === "in_process" && <span className={cn("absolute inline-flex size-full animate-ping rounded-full opacity-60", m.dot)} />}
        <span className={cn("relative inline-flex size-2 rounded-full", m.dot)} />
      </span>
      <Icon className="size-3.5" />
      {status}
    </span>
  )
}

export function PolicyChip({ status }: { status: string }) {
  const cls =
    status === "Compliant"
      ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 ring-emerald-500/20"
      : status === "Exception"
        ? "bg-amber-400/15 text-amber-800 dark:text-amber-200 ring-amber-500/30"
        : "bg-slate-500/10 text-slate-600 dark:text-slate-300 ring-slate-500/20"
  return <span className={cn("inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset", cls)}>{status}</span>
}

const BAND = {
  Low: { ring: "stroke-emerald-500", text: "text-emerald-600 dark:text-emerald-400", bg: "bg-emerald-500/10" },
  Medium: { ring: "stroke-amber-500", text: "text-amber-600 dark:text-amber-400", bg: "bg-amber-500/10" },
  High: { ring: "stroke-red-500", text: "text-red-600 dark:text-red-400", bg: "bg-red-500/10" },
}

/** Compact advisory risk indicator with the reasons in a tooltip. */
export function RiskChip({ risk }: { risk?: Risk }) {
  if (!risk) return null
  const b = BAND[risk.band]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className={cn("inline-flex cursor-help items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold", b.bg, b.text)}>
          <Sparkles className="size-3" /> {risk.band} risk · {risk.score}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">
        <p className="mb-1 font-semibold">Advisory only ({risk.basis})</p>
        <ul className="list-disc pl-4">
          {risk.reasons.map(r => <li key={r}>{r}</li>)}
        </ul>
      </TooltipContent>
    </Tooltip>
  )
}

/** Animated circular gauge for a 0–100 risk score. */
export function RiskGauge({ risk, size = 96, label }: { risk: Risk; size?: number; label?: string }) {
  const r = 40
  const c = 2 * Math.PI * r
  const b = BAND[risk.band]
  return (
    <div className="flex items-center gap-4">
      <svg viewBox="0 0 100 100" style={{ width: size, height: size }} className="-rotate-90">
        <circle cx="50" cy="50" r={r} className="fill-none stroke-muted" strokeWidth="10" />
        <motion.circle
          cx="50" cy="50" r={r} className={cn("fill-none", b.ring)} strokeWidth="10" strokeLinecap="round"
          strokeDasharray={c} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - risk.score / 100) }}
          transition={{ duration: 1.1, ease: "easeOut" }}
        />
        <text x="50" y="50" className="rotate-90 fill-foreground text-[22px] font-bold" textAnchor="middle" dominantBaseline="central" transform="rotate(90 50 50)">
          {risk.score}
        </text>
      </svg>
      <div className="min-w-0">
        {label && <div className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{label}</div>}
        <div className={cn("text-lg font-bold", b.text)}>{risk.band} risk</div>
        <div className="text-xs text-muted-foreground">{risk.basis}</div>
      </div>
    </div>
  )
}

export function CountUp({ value, format }: { value: number; format?: (n: number) => string }) {
  const mv = useMotionValue(0)
  const text = useTransform(mv, v => (format ? format(v) : Math.round(v).toLocaleString()))
  useEffect(() => {
    const ctl = animate(mv, value, { duration: 0.9, ease: "easeOut" })
    return () => ctl.stop()
  }, [value, mv])
  return <motion.span>{text}</motion.span>
}

export function PageHeader({ title, subtitle, actions, icon }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-center gap-3">
        {icon && <div className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary">{icon}</div>}
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function EmptyState({ icon: Icon, title, text, action }: { icon: LucideIcon; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed px-6 py-14 text-center">
      <div className="mb-3 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
        <Icon className="size-6" />
      </div>
      <h3 className="text-base font-semibold">{title}</h3>
      {text && <p className="mt-1 max-w-md text-sm text-muted-foreground">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function StatCard({ label, value, icon: Icon, tone = "primary", hint }: { label: string; value: ReactNode; icon: LucideIcon; tone?: "primary" | "success" | "warning" | "danger" | "muted"; hint?: string }) {
  const tones = {
    primary: "from-org-primary/15 to-org-accent/5 text-org-primary dark:text-org-soft",
    success: "from-emerald-500/15 to-emerald-500/5 text-emerald-600 dark:text-emerald-400",
    warning: "from-amber-500/15 to-amber-500/5 text-amber-600 dark:text-amber-400",
    danger: "from-red-500/15 to-red-500/5 text-red-600 dark:text-red-400",
    muted: "from-slate-500/15 to-slate-500/5 text-slate-600 dark:text-slate-300",
  }
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -3 }}
      className="relative overflow-hidden rounded-2xl border bg-card p-5 shadow-sm"
    >
      <div className={cn("absolute -top-8 -right-8 size-28 rounded-full bg-gradient-to-br opacity-80 blur-xl", tones[tone])} />
      <div className="relative flex items-start justify-between gap-2">
        <div>
          <div className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{label}</div>
          <div className="mt-2 text-2xl font-bold tracking-tight">{value}</div>
          {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
        </div>
        <div className={cn("grid size-10 place-items-center rounded-xl bg-gradient-to-br", tones[tone])}>
          <Icon className="size-5" />
        </div>
      </div>
    </motion.div>
  )
}
