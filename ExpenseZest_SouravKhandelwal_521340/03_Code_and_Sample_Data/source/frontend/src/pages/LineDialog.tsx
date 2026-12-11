import { useQuery } from "@tanstack/react-query"
import { Check, FileText, Loader2, RefreshCw, ScanLine, Sparkles, UploadCloud, Wand2 } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useCallback, useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api, errorText } from "@/lib/api"
import { baseCurrency, money, today } from "@/lib/format"
import { useSession } from "@/lib/session"
import type { AttachmentInfo, ExpenseType, FieldDef, Line, ReceiptAnalysis } from "@/lib/types"
import { cn } from "@/lib/utils"

type Form = {
  expense_type_id: string
  expense_date: string
  invoice_number: string
  invoice_date: string
  currency: string
  amount: string
  exchange_rate: string
  purpose: string
  extra: Record<string, string>
}

const empty = (cur: string): Form => ({
  expense_type_id: "", expense_date: "", invoice_number: "", invoice_date: "", currency: cur, amount: "",
  exchange_rate: "", purpose: "", extra: {},
})

const fromLine = (l: Line): Form => ({
  expense_type_id: l.expense_type_id ? String(l.expense_type_id) : "",
  expense_date: l.expense_date ?? "", invoice_number: l.invoice_number, invoice_date: l.invoice_date ?? "",
  currency: l.currency, amount: l.amount != null ? String(l.amount) : "",
  exchange_rate: l.exchange_rate != null ? String(l.exchange_rate) : "", purpose: l.purpose, extra: { ...l.extra },
})

function AiTag({ show }: { show: boolean }) {
  return (
    <AnimatePresence>
      {show && (
        <motion.span initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
          className="ml-1.5 inline-flex items-center gap-0.5 rounded-full bg-gradient-to-r from-org-accent/15 to-org-success/15 px-1.5 py-0.5 text-[10px] font-bold text-org-accent">
          <Sparkles className="size-2.5" /> AI
        </motion.span>
      )}
    </AnimatePresence>
  )
}

function Scanning() {
  return (
    <div className="relative mx-auto h-40 w-32 overflow-hidden rounded-xl border-2 border-primary/30 bg-card">
      <div className="space-y-2 p-4">
        {[80, 60, 90, 50, 70, 40].map((w, i) => <div key={i} className="h-1.5 rounded bg-muted" style={{ width: `${w}%` }} />)}
        <div className="mt-4 h-2.5 w-1/2 rounded bg-primary/30" />
      </div>
      <motion.div
        className="absolute inset-x-0 h-10 bg-gradient-to-b from-transparent via-org-accent/40 to-transparent"
        animate={{ top: ["-20%", "100%"] }} transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
      />
    </div>
  )
}

function ExtraField({ f, value, onChange, ai }: { f: FieldDef; value: string; onChange: (v: string) => void; ai: boolean }) {
  const opts = f.type === "yesno" ? ["Yes", "No"] : f.options ?? []
  return (
    <div className="space-y-1.5">
      <Label className="text-xs">{f.label}{f.required && <span className="text-red-500">*</span>}<AiTag show={ai} /></Label>
      {f.type === "select" || f.type === "yesno" ? (
        <div className="flex flex-wrap gap-1.5">
          {opts.map(o => (
            <button type="button" key={o} onClick={() => onChange(o)}
              className={cn("rounded-lg border px-3 py-1.5 text-sm transition", value === o ? "border-primary bg-primary text-primary-foreground" : "hover:border-primary/60")}>
              {o}
            </button>
          ))}
        </div>
      ) : (
        <Input type={f.type === "number" ? "number" : f.type === "date" ? "date" : "text"} value={value} onChange={e => onChange(e.target.value)} />
      )}
    </div>
  )
}

export function LineDialog({ open, onOpenChange, reportId, line, onSaved }: {
  open: boolean; onOpenChange: (v: boolean) => void; reportId: number; line?: Line | null; onSaved: () => void
}) {
  const { session } = useSession()
  const base = baseCurrency()
  const types = useQuery({ queryKey: ["expense-types"], queryFn: () => api.get<ExpenseType[]>("/api/expense-types") })
  const [form, setForm] = useState<Form>(empty(base))
  const [attachment, setAttachment] = useState<AttachmentInfo | null>(null)
  const [analysis, setAnalysis] = useState<ReceiptAnalysis | null>(null)
  const [aiKeys, setAiKeys] = useState<Set<string>>(new Set())
  const [reading, setReading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [drag, setDrag] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    setForm(line ? fromLine(line) : empty(base))
    setAttachment(line?.attachment ?? null)
    setAnalysis(null)
    setAiKeys(new Set())
    setErrors([])
  }, [open, line, base])

  const type = types.data?.find(t => String(t.id) === form.expense_type_id)
  const set = (k: keyof Form, v: string) => {
    setForm(p => ({ ...p, [k]: v }))
    setAiKeys(s => { const n = new Set(s); n.delete(k); return n })
  }

  const applyTypeFields = useCallback(async (typeId: string, att: AttachmentInfo | null) => {
    if (!att || !typeId) return
    try {
      const sug = await api.get<Record<string, string>>(`/api/receipts/${att.id}/type-fields?expense_type_id=${typeId}`)
      if (Object.keys(sug).length) {
        setForm(p => ({ ...p, extra: { ...sug, ...Object.fromEntries(Object.entries(p.extra).filter(([, v]) => v)) } }))
        setAiKeys(s => new Set([...s, ...Object.keys(sug).map(k => `x_${k}`)]))
      }
    } catch { /* suggestions are optional */ }
  }, [])

  const chooseType = (id: string) => {
    set("expense_type_id", id)
    setForm(p => ({ ...p, expense_type_id: id, extra: {} }))
    applyTypeFields(id, attachment)
  }

  const upload = async (file: File) => {
    setReading(true)
    setErrors([])
    try {
      const a = await api.upload<ReceiptAnalysis>("/api/receipts/analyze", file)
      setAttachment(a.attachment)
      setAnalysis(a)
      const f = a.fields
      const filled = new Set<string>()
      setForm(p => {
        const n = { ...p }
        const put = (k: keyof Form, v: string | null | undefined) => {
          if (v && !p[k]) { (n as Record<string, unknown>)[k] = v; filled.add(k) }
        }
        put("amount", f.amount)
        put("expense_date", f.expense_date)
        put("invoice_date", f.invoice_date)
        put("invoice_number", f.invoice_number)
        if (f.currency && session.org.currencies.includes(f.currency) && f.currency !== p.currency && !p.amount) {
          n.currency = f.currency
          filled.add("currency")
        }
        if (a.suggested_type_id && !p.expense_type_id) {
          n.expense_type_id = String(a.suggested_type_id)
          n.extra = { ...a.type_fields }
          filled.add("expense_type_id")
          Object.keys(a.type_fields).forEach(k => filled.add(`x_${k}`))
        }
        return n
      })
      setAiKeys(filled)
      const count = [f.amount, f.invoice_date, f.invoice_number, a.suggested_type_id].filter(Boolean).length
      if (!a.text_preview) toast.warning("The receipt was saved, but no text could be read from it. Please fill in the details.")
      else toast.success(`Receipt read in ${a.seconds}s`, { description: `${count} detail(s) filled in. Please check them.` })
    } catch (e) {
      setErrors([errorText(e)])
    } finally {
      setReading(false)
    }
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDrag(false)
    const file = e.dataTransfer.files?.[0]
    if (file) upload(file)
  }

  const save = async () => {
    setSaving(true)
    setErrors([])
    const body = {
      expense_type_id: form.expense_type_id ? Number(form.expense_type_id) : null,
      expense_date: form.expense_date || null, invoice_number: form.invoice_number, invoice_date: form.invoice_date || null,
      currency: form.currency, amount: form.amount || null, exchange_rate: form.currency !== base ? form.exchange_rate || null : null,
      purpose: form.purpose, extra: form.extra, attachment_id: attachment?.id ?? null,
    }
    try {
      if (line) await api.put(`/api/reports/${reportId}/lines/${line.id}`, body)
      else await api.post(`/api/reports/${reportId}/lines`, body)
      toast.success(line ? "Line updated." : "Line added.")
      onSaved()
      onOpenChange(false)
    } catch (e) {
      setErrors(e instanceof Error && "problems" in e ? (e as { problems: string[] }).problems : [errorText(e)])
    } finally {
      setSaving(false)
    }
  }

  const foreign = form.currency !== base
  const converted = foreign && form.amount && form.exchange_rate ? Number(form.amount) * Number(form.exchange_rate) : null
  const fileUrl = attachment ? `/api/files/${attachment.id}` : null
  const isImage = attachment?.content_type.startsWith("image/")

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><Wand2 className="size-5 text-org-accent" /> {line ? "Edit line" : "Add a receipt"}</DialogTitle>
          <DialogDescription>Drop the receipt first: ExpenseZest reads it on this computer and fills in what it can. Check every field before saving.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-6 md:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          {/* Receipt */}
          <div className="space-y-3">
            <div
              onDragOver={e => { e.preventDefault(); setDrag(true) }}
              onDragLeave={() => setDrag(false)}
              onDrop={onDrop}
              onClick={() => !reading && fileRef.current?.click()}
              className={cn(
                "relative flex min-h-64 cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed p-4 text-center transition",
                drag ? "border-primary bg-primary/5" : "hover:border-primary/50 hover:bg-muted/40",
                attachment && !reading && "border-solid p-0",
              )}
            >
              <input ref={fileRef} type="file" accept=".pdf,.jpg,.jpeg,.png" className="hidden"
                onChange={e => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = "" }} />
              {reading ? (
                <div className="space-y-3">
                  <Scanning />
                  <div className="text-sm font-medium">Reading your receipt…</div>
                  <div className="text-xs text-muted-foreground">On-device text recognition, nothing leaves this computer</div>
                </div>
              ) : attachment && fileUrl ? (
                isImage ? <img src={fileUrl} alt="Receipt" className="max-h-96 w-full object-contain" />
                  : <iframe src={fileUrl} title="Receipt" className="h-96 w-full rounded-2xl bg-white" />
              ) : (
                <>
                  <motion.div animate={{ y: [0, -6, 0] }} transition={{ repeat: Infinity, duration: 2.4 }} className="mb-3 grid size-14 place-items-center rounded-2xl bg-primary/10 text-primary">
                    <UploadCloud className="size-7" />
                  </motion.div>
                  <div className="font-semibold">Drop a receipt here</div>
                  <div className="mt-1 text-sm text-muted-foreground">or click to choose · PDF, JPG or PNG · up to 10 MB</div>
                </>
              )}
            </div>
            {attachment && !reading && (
              <div className="flex items-center justify-between gap-2 text-sm">
                <span className="flex min-w-0 items-center gap-2 text-muted-foreground"><FileText className="size-4 shrink-0" /><span className="truncate">{attachment.name}</span></span>
                <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}><RefreshCw /> Replace</Button>
              </div>
            )}
            <AnimatePresence>
              {analysis && analysis.predictions.length > 0 && (
                <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="rounded-2xl border bg-gradient-to-br from-org-accent/8 to-org-success/5 p-4">
                  <div className="mb-3 flex items-center gap-2 text-sm font-semibold"><Sparkles className="size-4 text-org-accent" /> Looks like…</div>
                  <div className="space-y-2">
                    {analysis.predictions.map(p => {
                      const active = form.expense_type_id === String(p.type_id)
                      return (
                        <button key={p.type_id} type="button" onClick={() => chooseType(String(p.type_id))}
                          className={cn("w-full rounded-xl border bg-card p-2.5 text-left transition", active ? "border-primary ring-2 ring-primary/20" : "hover:border-primary/50")}>
                          <div className="flex items-center justify-between text-sm">
                            <span className="flex items-center gap-1.5 font-medium">{active && <Check className="size-4 text-primary" />}{p.name}</span>
                            <span className="text-xs text-muted-foreground">{Math.round(p.confidence * 100)}%</span>
                          </div>
                          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
                            <motion.div className="h-full rounded-full bg-gradient-to-r from-org-accent to-org-success" initial={{ width: 0 }} animate={{ width: `${p.confidence * 100}%` }} transition={{ duration: 0.8 }} />
                          </div>
                        </button>
                      )
                    })}
                  </div>
                  <p className="mt-3 text-[11px] text-muted-foreground">
                    {analysis.predictions[0].source === "model" ? "Learned from your organization's past claims." : "Based on receipt keywords; accuracy improves as claims are confirmed."}
                    {analysis.fields.vendor && <> Vendor: <span className="font-medium text-foreground">{analysis.fields.vendor}</span>.</>}
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* Details */}
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label className="text-xs">Expense type<span className="text-red-500">*</span><AiTag show={aiKeys.has("expense_type_id")} /></Label>
              <select className="h-10 w-full rounded-md border bg-transparent px-3 text-sm" value={form.expense_type_id} onChange={e => chooseType(e.target.value)}>
                <option value="">Choose…</option>
                {types.data?.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
              {type?.description && <p className="text-xs text-muted-foreground">{type.description}</p>}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5"><Label className="text-xs">Expense date<span className="text-red-500">*</span><AiTag show={aiKeys.has("expense_date")} /></Label><Input type="date" max={today()} value={form.expense_date} onChange={e => set("expense_date", e.target.value)} /></div>
              <div className="space-y-1.5"><Label className="text-xs">Invoice number<span className="text-red-500">*</span><AiTag show={aiKeys.has("invoice_number")} /></Label><Input value={form.invoice_number} onChange={e => set("invoice_number", e.target.value)} /></div>
              <div className="space-y-1.5"><Label className="text-xs">Invoice date<span className="text-red-500">*</span><AiTag show={aiKeys.has("invoice_date")} /></Label><Input type="date" max={today()} value={form.invoice_date} onChange={e => set("invoice_date", e.target.value)} /></div>
              <div className="space-y-1.5">
                <Label className="text-xs">Amount<span className="text-red-500">*</span><AiTag show={aiKeys.has("amount") || aiKeys.has("currency")} /></Label>
                <div className="flex gap-2">
                  <select className="h-9 w-24 rounded-md border bg-transparent px-2 text-sm" value={form.currency} onChange={e => set("currency", e.target.value)}>
                    {session.org.currencies.map(c => <option key={c}>{c}</option>)}
                  </select>
                  <Input type="number" step="0.01" min="0" value={form.amount} onChange={e => set("amount", e.target.value)} />
                </div>
              </div>
            </div>
            {foreign && (
              <div className="grid items-end gap-4 rounded-xl bg-muted/50 p-3 sm:grid-cols-2">
                <div className="space-y-1.5"><Label className="text-xs">Exchange rate ({form.currency} → {base})<span className="text-red-500">*</span></Label><Input type="number" step="0.0001" value={form.exchange_rate} onChange={e => set("exchange_rate", e.target.value)} /></div>
                <div className="pb-2 text-sm text-muted-foreground">= <span className="font-semibold text-foreground">{converted != null ? money(converted) : "—"}</span></div>
              </div>
            )}
            {type && type.fields.length > 0 && (
              <div className="grid gap-4 rounded-xl border p-3 sm:grid-cols-2">
                {type.fields.map(f => (
                  <ExtraField key={f.key} f={f} value={form.extra[f.key] ?? ""} ai={aiKeys.has(`x_${f.key}`)}
                    onChange={v => { setForm(p => ({ ...p, extra: { ...p.extra, [f.key]: v } })); setAiKeys(s => { const n = new Set(s); n.delete(`x_${f.key}`); return n }) }} />
                ))}
              </div>
            )}
            <div className="space-y-1.5"><Label className="text-xs">Business purpose<span className="text-red-500">*</span></Label><Textarea rows={2} value={form.purpose} onChange={e => set("purpose", e.target.value)} placeholder="Why was this expense incurred?" /></div>
            {errors.length > 0 && (
              <Alert variant="destructive"><AlertDescription><ul className="list-disc pl-4">{errors.map(e => <li key={e}>{e}</li>)}</ul></AlertDescription></Alert>
            )}
            {!session.org.ai_enabled && <p className="text-xs text-muted-foreground">Receipt reading is switched off by your administrator.</p>}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
              <Button onClick={save} disabled={saving || reading}>{saving ? <Loader2 className="animate-spin" /> : <><ScanLine /> {line ? "Save changes" : "Add line"}</>}</Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
