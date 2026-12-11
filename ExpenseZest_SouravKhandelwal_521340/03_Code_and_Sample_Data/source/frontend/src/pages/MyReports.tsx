import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, CircleDashed, Clock3, FilePlus2, Loader2, Plus, Receipt, ScanLine, XCircle } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useMemo, useState, type FormEvent } from "react"
import { Link, useNavigate } from "react-router-dom"
import { toast } from "sonner"

import { CountUp, EmptyState, PageHeader, Ribbon, StatCard, StatusPill } from "@/components/status"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { api, errorText } from "@/lib/api"
import { compact, date, money, relative } from "@/lib/format"
import { useSession } from "@/lib/session"
import type { ReportSummary, Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

const FILTERS: { key: "all" | Stage; label: string }[] = [
  { key: "all", label: "All" },
  { key: "draft", label: "Drafts" },
  { key: "in_process", label: "Under process" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
]

export function ReportCard({ r, index = 0, showEmployee = false, extra }: { r: ReportSummary; index?: number; showEmployee?: boolean; extra?: React.ReactNode }) {
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.96 }}
      transition={{ delay: Math.min(index * 0.04, 0.3) }}
      whileHover={{ y: -4 }}
    >
      <Link
        to={`/reports/${r.id}`}
        className="ez-ribbon-wrap group block h-full rounded-2xl border bg-card p-5 shadow-sm transition-shadow hover:shadow-xl hover:shadow-primary/5"
      >
        <Ribbon stage={r.stage} />
        <div className="pr-16 text-xs font-medium text-muted-foreground">{r.code}</div>
        <h3 className="mt-1 line-clamp-2 pr-14 text-base leading-snug font-semibold group-hover:text-primary">{r.title}</h3>
        {showEmployee && <div className="mt-1 text-sm text-muted-foreground">{r.employee.full_name}{r.branch ? ` · ${r.branch}` : ""}</div>}
        <div className="mt-4 text-2xl font-bold tracking-tight">{money(r.total)}</div>
        <div className="mt-1 text-xs text-muted-foreground">
          {r.line_count} line{r.line_count === 1 ? "" : "s"}
          {r.exceptions > 0 && <span className="ml-2 rounded bg-amber-400/20 px-1.5 py-0.5 font-semibold text-amber-800 dark:text-amber-200">{r.exceptions} exception{r.exceptions > 1 ? "s" : ""}</span>}
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t pt-3">
          <StatusPill stage={r.stage} status={r.status} />
          <span className="text-xs text-muted-foreground" title={date(r.submitted_at || r.created_at, true)}>
            {r.submitted_at ? `Submitted ${relative(r.submitted_at)}` : `Created ${relative(r.created_at)}`}
          </span>
        </div>
        {extra}
      </Link>
    </motion.div>
  )
}

export function NewReportDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const [title, setTitle] = useState("")
  const qc = useQueryClient()
  const nav = useNavigate()
  const m = useMutation({
    mutationFn: () => api.post<ReportSummary>("/api/reports", { title }),
    onSuccess: r => {
      qc.invalidateQueries({ queryKey: ["reports"] })
      onOpenChange(false)
      setTitle("")
      nav(`/reports/${r.id}?add=1`)
    },
    onError: e => toast.error(errorText(e)),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (title.trim()) m.mutate()
  }
  const ideas = ["Client visit", `Expenses ${new Date().toLocaleString("en", { month: "long", year: "numeric" })}`, "Conference travel"]
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={submit}>
          <DialogHeader>
            <DialogTitle>New expense claim</DialogTitle>
            <DialogDescription>Give the claim a short title. You add receipts next; ExpenseZest reads them for you.</DialogDescription>
          </DialogHeader>
          <div className="my-5 space-y-2">
            <Label htmlFor="title">Title</Label>
            <Input id="title" autoFocus value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Client visit, Mumbai" />
            <div className="flex flex-wrap gap-2 pt-1">
              {ideas.map(i => (
                <button type="button" key={i} onClick={() => setTitle(i)} className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground transition hover:border-primary hover:text-primary">
                  {i}
                </button>
              ))}
            </div>
          </div>
          <DialogFooter>
            <Button type="submit" disabled={!title.trim() || m.isPending}>
              {m.isPending ? <Loader2 className="animate-spin" /> : <><ScanLine /> Create and add receipts</>}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function MyReportsPage() {
  const { session } = useSession()
  const [filter, setFilter] = useState<"all" | Stage>("all")
  const [open, setOpen] = useState(false)
  const q = useQuery({ queryKey: ["reports"], queryFn: () => api.get<ReportSummary[]>("/api/reports") })
  const reports = q.data ?? []
  const stats = useMemo(() => {
    const by = (s: Stage) => reports.filter(r => r.stage === s)
    const sum = (rs: ReportSummary[]) => rs.reduce((a, r) => a + (r.total || 0), 0)
    return {
      draft: by("draft").length, inProcess: by("in_process"), approved: by("approved"), rejected: by("rejected").length,
      inProcessSum: sum(by("in_process")), approvedSum: sum(by("approved")),
    }
  }, [reports])
  const shown = filter === "all" ? reports : reports.filter(r => r.stage === filter)
  const first = session.user!.full_name.split(" ")[0]

  return (
    <>
      <PageHeader
        title={<>Hello, {first}</>}
        subtitle="Your expense claims, from receipt to reimbursement."
        actions={<Button size="lg" onClick={() => setOpen(true)} className="shadow-lg shadow-primary/20"><Plus /> New claim</Button>}
      />
      <div className="mb-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Drafts" value={<CountUp value={stats.draft} />} icon={CircleDashed} tone="muted" hint="Not yet submitted" />
        <StatCard label="Under process" value={<CountUp value={stats.inProcessSum} format={v => compact(v)} />} icon={Clock3} tone="warning" hint={`${stats.inProcess.length} claim(s) awaiting approval`} />
        <StatCard label="Approved" value={<CountUp value={stats.approvedSum} format={v => compact(v)} />} icon={CheckCircle2} tone="success" hint={`${stats.approved.length} claim(s)`} />
        <StatCard label="Rejected" value={<CountUp value={stats.rejected} />} icon={XCircle} tone="danger" hint="Edit and resubmit" />
      </div>
      <div className="mb-5 flex flex-wrap gap-1 rounded-xl border bg-muted/40 p-1">
        {FILTERS.map(f => {
          const count = f.key === "all" ? reports.length : reports.filter(r => r.stage === f.key).length
          return (
            <button
              key={f.key}
              onClick={() => setFilter(f.key)}
              className={cn("relative rounded-lg px-3.5 py-1.5 text-sm font-medium transition-colors", filter === f.key ? "text-foreground" : "text-muted-foreground hover:text-foreground")}
            >
              {filter === f.key && <motion.span layoutId="filter-pill" className="absolute inset-0 rounded-lg bg-background shadow-sm" transition={{ type: "spring", stiffness: 400, damping: 30 }} />}
              <span className="relative">{f.label} <span className="ml-1 text-xs text-muted-foreground">{count}</span></span>
            </button>
          )
        })}
      </div>
      {q.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map(i => <Skeleton key={i} className="h-52 rounded-2xl" />)}</div>
      ) : shown.length === 0 ? (
        <EmptyState
          icon={reports.length ? Receipt : FilePlus2}
          title={reports.length ? "Nothing here" : "No claims yet"}
          text={reports.length ? "No claims match this filter." : "Create a claim and drop in your receipts. ExpenseZest reads the amount, date and type for you."}
          action={!reports.length && <Button onClick={() => setOpen(true)}><Plus /> New claim</Button>}
        />
      ) : (
        <motion.div layout className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence mode="popLayout">
            {shown.map((r, i) => <ReportCard key={r.id} r={r} index={i} />)}
          </AnimatePresence>
        </motion.div>
      )}
      <NewReportDialog open={open} onOpenChange={setOpen} />
    </>
  )
}
