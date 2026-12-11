import { useQuery } from "@tanstack/react-query"
import { BadgeCheck, ClipboardCheck, Download, FileSpreadsheet, Inbox, ShieldAlert, Sparkles } from "lucide-react"
import { motion } from "motion/react"
import { useState } from "react"
import { Link } from "react-router-dom"

import { EmptyState, PageHeader, RiskChip, StatusPill } from "@/components/status"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api } from "@/lib/api"
import { date, money, relative } from "@/lib/format"
import type { ReportSummary, Risk } from "@/lib/types"
import { cn } from "@/lib/utils"

import { ReportCard } from "./MyReports"

function Section({ title, count, children }: { title: string; count?: number; children: React.ReactNode }) {
  return (
    <section className="mb-10">
      <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold">{title}{count != null && <span className="rounded-full bg-muted px-2 text-xs font-bold text-muted-foreground">{count}</span>}</h2>
      {children}
    </section>
  )
}

function QueueGrid({ items }: { items: ReportSummary[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {items.map((r, i) => (
        <ReportCard key={r.id} r={r} index={i} showEmployee extra={r.risk && <div className="mt-3 flex items-center justify-between"><RiskChip risk={r.risk} />{r.self && <span className="text-xs text-muted-foreground">Your own claim</span>}</div>} />
      ))}
    </div>
  )
}

function HistoryTable({ items }: { items: ReportSummary[] }) {
  return (
    <div className="overflow-hidden rounded-2xl border bg-card">
      <Table>
        <TableHeader><TableRow><TableHead>Claim</TableHead><TableHead>Employee</TableHead><TableHead>Status</TableHead><TableHead className="text-right">Total</TableHead><TableHead>Updated</TableHead></TableRow></TableHeader>
        <TableBody>
          {items.map(r => (
            <TableRow key={r.id} className="ez-edge" data-stage={r.stage}>
              <TableCell className="pl-5"><Link to={`/reports/${r.id}`} className="font-medium hover:text-primary">{r.title}</Link><div className="text-xs text-muted-foreground">{r.code}</div></TableCell>
              <TableCell>{r.employee.full_name}</TableCell>
              <TableCell><StatusPill stage={r.stage} status={r.status} /></TableCell>
              <TableCell className="text-right font-semibold">{money(r.total)}</TableCell>
              <TableCell className="text-xs text-muted-foreground">{relative(r.ap_approved_at || r.submitted_at)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

export function ApprovalsPage() {
  const q = useQuery({ queryKey: ["approvals"], queryFn: () => api.get<{ pending: ReportSummary[]; history: ReportSummary[] }>("/api/approvals") })
  return (
    <>
      <PageHeader icon={<ClipboardCheck />} title="Team approvals" subtitle="Claims from your direct reports waiting for your decision. Higher-risk claims are flagged to help you focus." />
      {q.isLoading ? <Skeleton className="h-48 rounded-2xl" /> : (
        <>
          <Section title="Waiting for you" count={q.data?.pending.length}>
            {q.data?.pending.length ? <QueueGrid items={[...q.data.pending].sort((a, b) => (b.risk?.score ?? 0) - (a.risk?.score ?? 0))} /> : <EmptyState icon={Inbox} title="All caught up" text="No claims are waiting for your approval." />}
          </Section>
          {!!q.data?.history.length && <Section title="Recently decided"><HistoryTable items={q.data.history} /></Section>}
        </>
      )}
    </>
  )
}

export function ApQueuePage() {
  const q = useQuery({ queryKey: ["ap-queue"], queryFn: () => api.get<{ pending: ReportSummary[]; ready: ReportSummary[] }>("/api/ap/queue") })
  return (
    <>
      <PageHeader icon={<BadgeCheck />} title="AP review" subtitle="Manager-approved claims for final review. Approval creates the accounting export." />
      {q.isLoading ? <Skeleton className="h-48 rounded-2xl" /> : (
        <>
          <Section title="Pending AP review" count={q.data?.pending.length}>
            {q.data?.pending.length ? <QueueGrid items={q.data.pending} /> : <EmptyState icon={Inbox} title="Nothing to review" text="Approved claims from Managers appear here." />}
          </Section>
          <Section title="Approved, export not yet downloaded" count={q.data?.ready.length}>
            {q.data?.ready.length ? <HistoryTable items={q.data.ready} /> : <EmptyState icon={FileSpreadsheet} title="No pending exports" />}
          </Section>
        </>
      )}
    </>
  )
}

type Batch = { id: number; code: string; report_id: number; report_code: string; report_title: string; employee: string; status: string; created_at: string; created_by: string | null; is_reexport: boolean; reason: string; files: { name: string; kind: string; company: string }[]; downloaded_at: string | null }

export function ExportsPage() {
  const q = useQuery({ queryKey: ["exports"], queryFn: () => api.get<Batch[]>("/api/ap/exports") })
  return (
    <>
      <PageHeader icon={<FileSpreadsheet />} title="Exports" subtitle="Accounting files created on AP approval. Downloading the Tally XML marks the claim as Exported." />
      {q.isLoading ? <Skeleton className="h-48 rounded-2xl" /> : !q.data?.length ? <EmptyState icon={FileSpreadsheet} title="No exports yet" /> : (
        <div className="overflow-hidden rounded-2xl border bg-card">
          <Table>
            <TableHeader><TableRow><TableHead>Batch</TableHead><TableHead>Claim</TableHead><TableHead>Created</TableHead><TableHead>Files</TableHead><TableHead>Downloaded</TableHead></TableRow></TableHeader>
            <TableBody>
              {q.data.map(b => (
                <TableRow key={b.id}>
                  <TableCell className="font-mono text-xs">{b.code}{b.is_reexport && <div className="font-sans text-amber-700">Re-export: {b.reason}</div>}</TableCell>
                  <TableCell><Link to={`/reports/${b.report_id}`} className="font-medium hover:text-primary">{b.report_title}</Link><div className="text-xs text-muted-foreground">{b.report_code} · {b.employee}</div></TableCell>
                  <TableCell className="text-xs">{date(b.created_at, true)}<div className="text-muted-foreground">{b.created_by}</div></TableCell>
                  <TableCell><div className="flex flex-wrap gap-1.5">{b.files.map(f => <Button key={f.name} size="xs" variant="outline" asChild><a href={`/api/ap/exports/${b.id}/${encodeURIComponent(f.name)}`} onClick={() => setTimeout(() => q.refetch(), 800)}><Download />{f.kind === "xml" ? "XML" : "Excel"}</a></Button>)}</div></TableCell>
                  <TableCell className="text-xs">{b.downloaded_at ? relative(b.downloaded_at) : <span className="font-semibold text-amber-600">Not yet</span>}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </>
  )
}

type InsightRow = Risk & { user: { id: number; full_name: string; username: string }; branch: string | null; reports: number }

export function InsightsPage() {
  const q = useQuery({ queryKey: ["insights"], queryFn: () => api.get<{ employees: InsightRow[]; note: string }>("/api/ap/insights") })
  const [open, setOpen] = useState<number | null>(null)
  const FEATURE_LABELS: Record<string, string> = {
    exception_rate: "Policy exceptions", amount_mismatch_rate: "Claimed above receipt", type_override_rate: "Type changed from receipt",
    duplicate_rate: "Possible duplicates", near_limit_rate: "Just under a limit", round_amount_rate: "Round amounts",
    late_rate: "Late claims", prior_decline_rate: "Previously declined",
  }
  return (
    <>
      <PageHeader icon={<ShieldAlert />} title="Risk insights" subtitle={q.data?.note} />
      {q.isLoading ? <Skeleton className="h-64 rounded-2xl" /> : (
        <div className="grid gap-3">
          {q.data?.employees.map((e, i) => (
            <motion.div key={e.user.id} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.03 }} className="rounded-2xl border bg-card">
              <button className="flex w-full flex-wrap items-center gap-4 p-4 text-left" onClick={() => setOpen(open === e.user.id ? null : e.user.id)}>
                <div className="w-48 min-w-0"><div className="truncate font-semibold">{e.user.full_name}</div><div className="text-xs text-muted-foreground">{e.branch} · {e.reports} claim(s)</div></div>
                <div className="flex min-w-48 flex-1 items-center gap-3">
                  <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-muted">
                    <motion.div className={cn("h-full rounded-full", e.band === "High" ? "bg-red-500" : e.band === "Medium" ? "bg-amber-500" : "bg-emerald-500")} initial={{ width: 0 }} animate={{ width: `${Math.max(e.score, 2)}%` }} transition={{ duration: 0.9, delay: i * 0.03 }} />
                  </div>
                  <span className="w-24 text-right text-sm font-bold">{e.score} <span className="font-medium text-muted-foreground">{e.band}</span></span>
                </div>
                <div className="hidden max-w-md flex-1 truncate text-xs text-muted-foreground xl:block">{e.reasons.join(" · ")}</div>
              </button>
              {open === e.user.id && (
                <div className="grid gap-3 border-t p-4 sm:grid-cols-2 lg:grid-cols-4">
                  {Object.entries(e.features).map(([k, v]) => (
                    <div key={k} className="rounded-xl bg-muted/50 p-3">
                      <div className="text-xs text-muted-foreground">{FEATURE_LABELS[k] ?? k}</div>
                      <div className="mt-1 text-lg font-bold">{Math.round(v * 100)}%</div>
                    </div>
                  ))}
                </div>
              )}
            </motion.div>
          ))}
          <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground"><Sparkles className="size-3.5" /> Signals are calculated from claim behaviour only: policy exceptions, amounts compared with the receipt, duplicates, timing and past decisions.</p>
        </div>
      )}
    </>
  )
}
