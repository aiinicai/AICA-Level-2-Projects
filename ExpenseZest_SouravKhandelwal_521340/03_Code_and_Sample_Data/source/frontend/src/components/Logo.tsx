import { useId } from "react"

import { cn } from "@/lib/utils"

/** ExpenseZest mark: a bold Z whose base is a torn receipt edge, with a spark for "zest" and AI. */
export function LogoMark({ className, animated = false }: { className?: string; animated?: boolean }) {
  const id = useId().replace(/:/g, "")
  return (
    <svg viewBox="0 0 64 64" className={cn("size-9 shrink-0", className)} aria-hidden="true">
      <defs>
        <linearGradient id={`bg${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--org-primary)" />
          <stop offset="1" stopColor="var(--org-accent)" />
        </linearGradient>
        <linearGradient id={`sp${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7DE3A0" />
          <stop offset="1" stopColor="var(--org-success)" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="17" fill={`url(#bg${id})`} />
      <path
        fill="#fff"
        d="M15 18H45V24L27 41.5H45V48L42 45.6L39 48L36 45.6L33 48L30 45.6L27 48L24 45.6L21 48L18 45.6L15 48V41.5L33 24H15Z"
      />
      <path
        fill={`url(#sp${id})`}
        className={animated ? "origin-[50px_13px] animate-[spin_6s_linear_infinite]" : undefined}
        d="M50 6.5C50.8 11 52 12.2 56.5 13C52 13.8 50.8 15 50 19.5C49.2 15 48 13.8 43.5 13C48 12.2 49.2 11 50 6.5Z"
      />
    </svg>
  )
}

export function Logo({ className, size = "md" }: { className?: string; size?: "sm" | "md" | "lg" }) {
  const text = { sm: "text-lg", md: "text-xl", lg: "text-4xl" }[size]
  const mark = { sm: "size-7", md: "size-9", lg: "size-14" }[size]
  return (
    <span className={cn("inline-flex items-center gap-2.5 select-none", className)}>
      <LogoMark className={mark} />
      <span className={cn("font-display font-extrabold tracking-tight", text)}>
        Expense
        <span className="bg-gradient-to-r from-org-accent to-org-success bg-clip-text text-transparent">Zest</span>
      </span>
    </span>
  )
}
