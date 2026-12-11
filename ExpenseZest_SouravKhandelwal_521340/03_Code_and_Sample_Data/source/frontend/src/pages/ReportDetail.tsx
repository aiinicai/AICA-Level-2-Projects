import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  AlertTriangle, ArrowLeft, Check, CheckCircle2, ChevronDown, Copy, Download, FileText, Loader2, Mail, MessageSquare,
  Paperclip, Pencil, Plus, RotateCcw, Send, ShieldAlert, Sparkles, Trash2, Upload, XCircle,
} from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useEffect, useRef, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"
import { toast } from "sonner"

import { EmptyState, PolicyChip, Ribbon, RiskGauge, StatusPill } from "@/components/status"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { api, errorText } from "@/lib/api"
import { date, money, relative } from "@/lib/format"
import { useSession } from "@/lib/session"
import type { Line, ReportDetail } from "@/lib/types"
import { cn } from "@/lib/utils"

import { LineDialog } from "./LineDialog"

const STEPS = ["Draft", "Manager", "AP review", "Approved", "Exported"]

function stepIndex(r: ReportDetail) {
  switch (r.status) {
    case "Draft": return { at: 0, failed: false }
    case "Pending Manager": return { at: 1, failed: false }
    case "Declined by Manager": return { at: 1, failed: true }
    case "Pending AP": return { at: 2, failed: false }
    case "Declined by AP": return { at: 2, failed: true }
    case "Approved": return { at: 3, failed: false }
    default: return { at: 4, failed: false }
  }
}

function Stepper({ r }: { r: ReportDetail }) {
  const { at, failed } = stepIndex(r)
  return (
    <div className="flex items-center">
      {STEPS.map((s, i) => {
        const done = i < at || (i === at && (r.status === "Exported" || r.status === "Approved"))
        const current = i === at
        return (
          <div key={s} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1.5">
              <motion.div
                initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ delay: i * 0.08 }}
                className={cn(
                  "relative grid size-8 place-items-center rounded-full text-xs font-bold ring-4 ring-background",
                  failed && current ? "bg-red-500 text-white" : done ? "bg-emerald-500 text-white" : current ? "bg-amber-500 text-white" : "bg-muted text-muted-foreground",
                )}
              >
                {current && !failed && !done && <span className="absolute inset-0 animate-ping rounded-full bg-amber-500/50" />}
                {failed && current ? <XCircle className="size-4" /> : done ? <Check className="size-4" /> : i + 1}
              </motion.div>
              <span className={cn("hidden text-[11px] font-medium sm:block", current ? "text-foreground" : "text-muted-foreground")}>{s}</span>
            </div>
            {i < STEPS.length - 1 && (
              <div className="mx-1 h-1 flex-1 overflow-hidden rounded-full bg-muted sm:mb-5">
                <motion.div className={cn("h-full", failed && i === at - 1 ? "bg-red-400" : "bg-emerald-500")} initial={{ width: 0 }} animate={{ width: i < at ? "100%" : "0%" }} transition={{ duration: 0.6, delay: 0.2 + i * 0.1 }} />
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function LineCard({ l, idx, r, onEdit, onChanged }: { l: Line; idx: number; r: ReportDetail; onEdit: () => void; onChanged: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const stage = l.policy_status === "Compliant" ? "approved" : l.policy_status === "Exception" ? "in_process" : "draft"
  const remove = async () => {
    if (!confirm("Delete this line?")) return
    try { await api.del(`/api/reports/${r.id}/lines/${l.id}`); onChanged() } catch (e) { toast.error(errorText(e)) }
  }
  const attachApproval = async (file: File) => {
    setBusy(true)
    try { await api.upload(`/api/reports/${r.id}/lines/${l.id}/exception`, file); toast.success("Approval email attached."); onChanged() }
    catch (e) { toast.error(errorText(e)) } finally { setBusy(false) }
  }
  const receiptAmt = l.ai.receipt_amount ? Number(l.ai.receipt_amount) : null
  const mismatch = receiptAmt != null && l.amount != null && l.currency === (l.ai.receipt_currency ?? l.currency) && l.amount > receiptAmt * 1.01
  return (
    <motion.div layout initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.04 }}
      className="ez-edge rounded-xl border bg-card p-4 pl-5 shadow-xs" data-stage={stage}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-muted-foreground">#{idx + 1}</span>
            <span className="font-semibold">{l.expense_type ?? "No type"}</span>
            <PolicyChip status={l.policy_status} />
            {l.ai.predicted_type_id && l.ai.confidence != null && (
              <span className={cn("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium",
                l.ai.predicted_type_id === l.expense_type_id ? "bg-org-accent/10 text-org-accent" : "bg-muted text-muted-foreground")}
                title={l.ai.predicted_type_id === l.expense_type_id ? "Type matches what the AI read on the receipt" : "The employee chose a different type from the AI suggestion"}>
                <Sparkles className="size-3" />{l.ai.predicted_type_id === l.expense_type_id ? `AI ${Math.round(l.ai.confidence * 100)}%` : "Type changed from AI"}
              </span>
            )}
          </div>
          <div className="mt-1 text-sm text-muted-foreground">
            {date(l.expense_date)} · Invoice {l.invoice_number || "—"} {l.invoice_date && `(${date(l.invoice_date)})`}
          </div>
          {l.purpose && <div className="mt-1 text-sm">{l.purpose}</div>}
          {Object.entries(l.extra).filter(([, v]) => v).length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {Object.entries(l.extra).filter(([, v]) => v).map(([k, v]) => (
                <span key={k} className="rounded-md bg-muted px-2 py-0.5 text-xs"><span className="text-muted-foreground">{k.replace(/_/g, " ")}:</span> {v}</span>
              ))}
            </div>
          )}
        </div>
        <div className="text-right">
          <div className="text-lg font-bold">{money(l.amount_base)}</div>
          {l.amount != null && l.exchange_rate != null && (
            <div className="text-xs text-muted-foreground">{money(l.amount, l.currency)} × {l.exchange_rate}</div>
          )}
          {l.excess_base != null && <div className="text-xs font-semibold text-amber-600">Excess {money(l.excess_base)}</div>}
        </div>
      </div>
      {(l.policy.breaches?.length || l.policy.missing?.length || l.duplicates?.blocks.length || l.duplicates?.warnings.length || mismatch) ? (
        <div className="mt-3 space-y-1.5">
          {l.policy.missing && l.policy.missing.length > 0 && <div className="text-xs text-muted-foreground">Missing: {l.policy.missing.join(", ")}</div>}
          {l.policy.breaches?.map(b => <div key={b.message} className="flex gap-1.5 text-xs text-amber-700 dark:text-amber-300"><AlertTriangle className="mt-0.5 size-3.5 shrink-0" />{b.message}</div>)}
          {l.duplicates?.blocks.map(b => <div key={b} className="flex gap-1.5 text-xs font-medium text-red-600"><Copy className="mt-0.5 size-3.5 shrink-0" />{b}</div>)}
          {l.duplicates?.warnings.map(b => <div key={b} className="flex gap-1.5 text-xs text-amber-700 dark:text-amber-300"><Copy className="mt-0.5 size-3.5 shrink-0" />{b}</div>)}
          {mismatch && <div className="flex gap-1.5 text-xs font-medium text-red-600"><ShieldAlert className="mt-0.5 size-3.5 shrink-0" />Claimed {money(l.amount, l.currency)} but the receipt shows {money(receiptAmt, l.currency)}.</div>}
        </div>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t pt-3 text-sm">
        {l.attachment && r.can.view_files && (
          <a href={`/api/files/${l.attachment.id}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline"><Paperclip className="size-3.5" />Receipt</a>
        )}
        {l.exception_attachment && r.can.view_files && (
          <a href={`/api/files/${l.exception_attachment.id}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline"><Mail className="size-3.5" />Approval email</a>
        )}
        {!l.attachment && r.can.view_files && <span className="text-xs text-red-600">No receipt attached</span>}
        {r.editable && (
          <div className="ml-auto flex gap-1">
            {l.policy_status === "Exception" && (
              <>
                <input ref={fileRef} type="file" accept=".pdf,.jpg,.jpeg,.png,.msg,.eml" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) attachApproval(f); e.target.value = "" }} />
                <Button variant={l.exception_attachment ? "ghost" : "outline"} size="sm" onClick={() => fileRef.current?.click()} disabled={busy}>
                  {busy ? <Loader2 className="animate-spin" /> : <Upload />} {l.exception_attachment ? "Replace approval" : "Attach Manager approval"}
                </Button>
              </>
            )}
            <Button variant="ghost" size="sm" onClick={onEdit}><Pencil /> Edit</Button>
            <Button variant="ghost" size="sm" onClick={remove} className="text-red-600 hover:text-red-700"><Trash2 /></Button>
          </div>
        )}
      </div>
    </motion.div>
  )
}

function DecisionPanel({ r, kind, onDone }: { r: ReportDetail; kind: "manager" | "ap"; onDone: () => void }) {
  const [comment, setComment] = useState("")
  const [narration, setNarration] = useState(r.default_narration)
  const [busy, setBusy] = useState<"" | "approve" | "decline">("")
  const [errors, setErrors] = useState<string[]>([])
  const decide = async (decision: "approve" | "decline") => {
    setBusy(decision)
    setErrors([])
    try {
      const res = await api.post<{ status: string }>(`/api/reports/${r.id}/${kind}`, { decision, comment, narration })
      toast.success(`${r.code}: ${res.status}`)
      onDone()
    } catch (e) {
      setErrors((e as { problems?: string[] }).problems ?? [errorText(e)])
    } finally {
      setBusy("")
    }
  }
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-sm">
      <h3 className="mb-1 font-semibold">{kind === "manager" ? "Your decision as Manager" : "AP review"}</h3>
      <p className="mb-4 text-xs text-muted-foreground">{kind === "manager" ? "A comment is required to decline." : "Approval creates the accounting export. A comment is required to decline."}</p>
      {kind === "ap" && (
        <div className="mb-3 space-y-1.5"><Label className="text-xs">Voucher narration</Label><Textarea rows={3} value={narration} onChange={e => setNarration(e.target.value)} /></div>
      )}
      <div className="space-y-1.5"><Label className="text-xs">Comment</Label><Textarea rows={2} value={comment} onChange={e => setComment(e.target.value)} placeholder="Optional when approving" /></div>
      {errors.length > 0 && <Alert variant="destructive" className="mt-3"><AlertDescription><ul className="list-disc pl-4">{errors.map(e => <li key={e}>{e}</li>)}</ul></AlertDescription></Alert>}
      <div className="mt-4 grid grid-cols-2 gap-2">
        <Button variant="outline" className="border-red-300 text-red-600 hover:bg-red-50 hover:text-red-700 dark:hover:bg-red-950" onClick={() => decide("decline")} disabled={!!busy}>
          {busy === "decline" ? <Loader2 className="animate-spin" /> : <XCircle />} Decline
        </Button>
        <Button className="bg-emerald-600 text-white hover:bg-emerald-700" onClick={() => decide("approve")} disabled={!!busy}>
          {busy === "approve" ? <Loader2 className="animate-spin" /> : <CheckCircle2 />} Approve
        </Button>
      </div>
    </div>
  )
}

export function ReportDetailPage() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const { session } = useSession()
  const qc = useQueryClient()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ["report", id], queryFn: () => api.get<ReportDetail>(`/api/reports/${id}`) })
  const [dialog, setDialog] = useState<{ open: boolean; line: Line | null }>({ open: false, line: null })
  const [editingTitle, setEditingTitle] = useState(false)
  const [title, setTitle] = useState("")
  const [submitting, setSubmitting] = useState(false)
  const [submitErrors, setSubmitErrors] = useState<string[]>([])
  const [showTrail, setShowTrail] = useState(false)
  const [reason, setReason] = useState("")

  useEffect(() => {
    if (params.get("add") === "1" && q.data?.editable) {
      setDialog({ open: true, line: null })
      params.delete("add")
      setParams(params, { replace: true })
    }
  }, [params, q.data, setParams])

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["report", id] })
    qc.invalidateQueries({ queryKey: ["reports"] })
    qc.invalidateQueries({ queryKey: ["approvals"] })
    qc.invalidateQueries({ queryKey: ["ap-queue"] })
  }

  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-48 rounded-2xl" /><Skeleton className="h-32 rounded-2xl" /></div>
  if (q.isError || !q.data) return <EmptyState icon={FileText} title="Claim not found" text={errorText(q.error)} action={<Button asChild><Link to="/">Back to my claims</Link></Button>} />
  const r = q.data

  const saveTitle = async () => {
    try { await api.patch(`/api/reports/${r.id}`, { title }); setEditingTitle(false); refresh() } catch (e) { toast.error(errorText(e)) }
  }
  const submit = async () => {
    setSubmitting(true)
    setSubmitErrors([])
    try {
      const res = await api.post<{ status: string }>(`/api/reports/${r.id}/submit`)
      toast.success("Claim submitted", { description: `Status: ${res.status}` })
      refresh()
    } catch (e) {
      setSubmitErrors((e as { problems?: string[] }).problems ?? [errorText(e)])
      refresh()
    } finally {
      setSubmitting(false)
    }
  }
  const reexport = async () => {
    try { const res = await api.post<{ batch: string }>(`/api/ap/reports/${r.id}/reexport`, { reason }); toast.success(`Re-export created: ${res.batch}`); setReason(""); refresh() }
    catch (e) { toast.error(errorText(e)) }
  }
  const declined = r.comments.filter(c => c.decision === "Declined").at(-1)
  const showSide = r.risk || r.can.manager_review || r.can.ap_review

  return (
    <>
      <button onClick={() => nav(-1)} className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" /> Back</button>
      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="ez-ribbon-wrap mb-6 rounded-3xl border bg-card p-6 shadow-sm">
        <Ribbon stage={r.stage} />
        <div className="flex flex-wrap items-start justify-between gap-4 pr-16">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span className="font-semibold">{r.code}</span>·<span>{r.employee.full_name}</span>{r.branch && <>·<span>{r.branch}</span></>}
            </div>
            {editingTitle ? (
              <div className="mt-2 flex gap-2"><Input value={title} onChange={e => setTitle(e.target.value)} className="max-w-md" autoFocus /><Button size="sm" onClick={saveTitle}>Save</Button><Button size="sm" variant="ghost" onClick={() => setEditingTitle(false)}>Cancel</Button></div>
            ) : (
              <h1 className="mt-1 flex items-center gap-2 text-2xl font-bold sm:text-3xl">
                {r.title}
                {r.editable && <button onClick={() => { setTitle(r.title); setEditingTitle(true) }} className="text-muted-foreground hover:text-foreground" aria-label="Rename"><Pencil className="size-4" /></button>}
              </h1>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <StatusPill stage={r.stage} status={r.status} />
              {r.submitted_at && <span className="text-xs text-muted-foreground">Submitted {relative(r.submitted_at)}</span>}
              {r.employee.manager && <span className="text-xs text-muted-foreground">Manager: {r.employee.manager}</span>}
            </div>
          </div>
          <div className="text-right">
            <div className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Total</div>
            <div className="text-3xl font-extrabold tracking-tight">{money(r.total)}</div>
            <div className="text-xs text-muted-foreground">{r.line_count} line(s){r.exceptions ? ` · ${r.exceptions} exception(s)` : ""}</div>
          </div>
        </div>
        <div className="mt-6"><Stepper r={r} /></div>
        {declined && r.stage === "rejected" && (
          <Alert variant="destructive" className="mt-5"><MessageSquare /><AlertTitle>Declined by {declined.user} ({declined.stage})</AlertTitle><AlertDescription>{declined.text} Edit the claim and submit it again.</AlertDescription></Alert>
        )}
      </motion.div>

      <div className={cn("grid gap-6", showSide && "lg:grid-cols-[minmax(0,1fr)_340px]")}>
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Lines</h2>
            {r.editable && (
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => setDialog({ open: true, line: null })}><Plus /> Add receipt</Button>
                <Button onClick={submit} disabled={!r.can.submit || submitting} className="shadow-lg shadow-primary/20">
                  {submitting ? <Loader2 className="animate-spin" /> : r.submission_count ? <RotateCcw /> : <Send />} {r.submission_count ? "Resubmit" : "Submit for approval"}
                </Button>
              </div>
            )}
          </div>
          <AnimatePresence>
            {(submitErrors.length > 0 || (r.editable && r.problems.length > 0)) && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                <Alert className="border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
                  <AlertTriangle /><AlertTitle>Before you can submit</AlertTitle>
                  <AlertDescription className="text-amber-900/90 dark:text-amber-100/90"><ul className="list-disc pl-4">{(submitErrors.length ? submitErrors : r.problems).map(p => <li key={p}>{p}</li>)}</ul></AlertDescription>
                </Alert>
              </motion.div>
            )}
          </AnimatePresence>
          {r.lines.length === 0 ? (
            <EmptyState icon={Upload} title="No lines yet" text="Add a receipt and ExpenseZest reads it for you." action={r.editable && <Button onClick={() => setDialog({ open: true, line: null })}><Plus /> Add receipt</Button>} />
          ) : (
            <div className="space-y-3">{r.lines.map((l, i) => <LineCard key={l.id} l={l} idx={i} r={r} onEdit={() => setDialog({ open: true, line: l })} onChanged={refresh} />)}</div>
          )}

          {r.comments.length > 0 && (
            <div className="rounded-2xl border bg-card p-5">
              <h3 className="mb-4 font-semibold">Decisions</h3>
              <ol className="relative space-y-4 border-l pl-5">
                {r.comments.map((c, i) => (
                  <li key={i} className="relative">
                    <span className={cn("absolute top-1 -left-[27px] size-3 rounded-full ring-4 ring-card", c.decision === "Declined" ? "bg-red-500" : "bg-emerald-500")} />
                    <div className="text-sm"><span className="font-semibold">{c.user}</span> <span className="text-muted-foreground">({c.stage})</span> · <span className={c.decision === "Declined" ? "text-red-600" : "text-emerald-600"}>{c.decision}</span></div>
                    {c.text && <div className="mt-0.5 text-sm">{c.text}</div>}
                    <div className="text-xs text-muted-foreground">{date(c.at, true)}</div>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {session.user?.roles.includes("ap") && r.batches.length > 0 && (
            <div className="rounded-2xl border bg-card p-5" id="exports">
              <h3 className="mb-3 font-semibold">Accounting exports</h3>
              <div className="space-y-3">
                {r.batches.map(b => (
                  <div key={b.id} className="rounded-xl border p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <span className="font-mono text-xs">{b.code}{b.is_reexport && <span className="ml-2 rounded bg-amber-400/20 px-1.5 py-0.5 font-sans text-amber-800">Re-export</span>}</span>
                      <span className="text-xs text-muted-foreground">{date(b.created_at, true)}{b.downloaded_at && ` · downloaded ${relative(b.downloaded_at)}`}</span>
                    </div>
                    {b.reason && <div className="mt-1 text-xs text-muted-foreground">Reason: {b.reason}</div>}
                    <div className="mt-2 flex flex-wrap gap-2">
                      {b.files.map(f => (
                        <Button key={f.name} variant="outline" size="sm" asChild>
                          <a href={`/api/ap/exports/${b.id}/${encodeURIComponent(f.name)}`} onClick={() => setTimeout(refresh, 800)}><Download /> {f.kind === "xml" ? `Tally XML ${f.company ? `(${f.company})` : ""}` : "Excel backup"}</a>
                        </Button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              {r.can.reexport && (
                <div className="mt-4 flex gap-2"><Input placeholder="Reason for re-export" value={reason} onChange={e => setReason(e.target.value)} /><Button variant="outline" onClick={reexport} disabled={!reason.trim()}>Re-export</Button></div>
              )}
            </div>
          )}

          <div className="rounded-2xl border bg-card">
            <button onClick={() => setShowTrail(s => !s)} className="flex w-full items-center justify-between p-5 text-left font-semibold">
              Audit trail <span className="flex items-center gap-2 text-xs font-normal text-muted-foreground">{r.trail.length} events <ChevronDown className={cn("size-4 transition", showTrail && "rotate-180")} /></span>
            </button>
            <AnimatePresence>
              {showTrail && (
                <motion.div initial={{ height: 0 }} animate={{ height: "auto" }} exit={{ height: 0 }} className="overflow-hidden">
                  <div className="max-h-96 space-y-2 overflow-y-auto border-t p-5 text-xs">
                    {r.trail.map((t, i) => (
                      <div key={i} className="grid grid-cols-[130px_1fr] gap-2">
                        <span className="text-muted-foreground">{date(t.at, true)}</span>
                        <span><span className="font-semibold">{t.action.replace(/_/g, " ")}</span>{t.user && ` · ${t.user}`}<span className="block break-all text-muted-foreground">{t.detail}</span></span>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>

        {showSide && (
          <div className="space-y-4 lg:sticky lg:top-20 lg:self-start">
            {r.can.manager_review && <DecisionPanel r={r} kind="manager" onDone={() => { refresh(); nav("/approvals") }} />}
            {r.can.ap_review && <DecisionPanel r={r} kind="ap" onDone={refresh} />}
            {r.risk && r.employee_risk && (
              <div className="rounded-2xl border bg-card p-5 shadow-sm">
                <div className="mb-4 flex items-center gap-2 font-semibold"><ShieldAlert className="size-4 text-org-accent" /> Claim risk (advisory)</div>
                <RiskGauge risk={r.risk} label="This claim" />
                <ul className="mt-3 space-y-1 text-sm">{r.risk.reasons.map(x => <li key={x} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-muted-foreground" />{x}</li>)}</ul>
                <div className="my-4 border-t" />
                <RiskGauge risk={r.employee_risk} size={72} label={`${r.employee.full_name}, last 12 months`} />
                <ul className="mt-3 space-y-1 text-sm">{r.employee_risk.reasons.map(x => <li key={x} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-muted-foreground" />{x}</li>)}</ul>
                <p className="mt-4 text-[11px] text-muted-foreground">Scores help you decide where to look. They never approve or decline a claim, and the employee does not see them.</p>
              </div>
            )}
          </div>
        )}
      </div>
      <LineDialog open={dialog.open} onOpenChange={v => setDialog(d => ({ ...d, open: v }))} reportId={r.id} line={dialog.line} onSaved={refresh} />
    </>
  )
}
