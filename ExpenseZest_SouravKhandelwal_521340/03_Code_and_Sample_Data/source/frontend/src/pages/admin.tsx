import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Brain, Building2, Copy, Cpu, Download, FileClock, History, ImagePlus, KeyRound, Loader2, Lock, Mail, Palette, Pencil,
  Plus, RefreshCw, ScrollText, Settings2, Sparkles, Tags, Trash2, Unlock, Upload, Users, X,
} from "lucide-react"
import { motion } from "motion/react"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { toast } from "sonner"

import { Logo } from "@/components/Logo"
import { EmptyState, PageHeader, Ribbon, StatusPill } from "@/components/status"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { api, errorText } from "@/lib/api"
import { date, money, relative } from "@/lib/format"
import { useSession } from "@/lib/session"
import { applyOrgTheme } from "@/lib/theme"
import type { FieldDef } from "@/lib/types"
import { cn } from "@/lib/utils"

const sel = "h-9 w-full rounded-md border bg-transparent px-2 text-sm"

function Problems({ items }: { items: string[] }) {
  if (!items.length) return null
  return <Alert variant="destructive"><AlertDescription><ul className="list-disc pl-4">{items.map(p => <li key={p}>{p}</li>)}</ul></AlertDescription></Alert>
}
const problemsOf = (e: unknown) => (e as { problems?: string[] }).problems ?? [errorText(e)]

function Field({ label, children, hint, className }: { label: string; children: ReactNode; hint?: string; className?: string }) {
  return <div className={cn("space-y-1.5", className)}><Label className="text-xs">{label}</Label>{children}{hint && <p className="text-[11px] text-muted-foreground">{hint}</p>}</div>
}

function Card({ title, icon, children, actions }: { title: string; icon?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-sm">
      <div className="mb-4 flex items-center justify-between gap-2"><h3 className="flex items-center gap-2 font-semibold">{icon}{title}</h3>{actions}</div>
      {children}
    </div>
  )
}

function Secret({ value, onClose }: { value: string | null; onClose: () => void }) {
  return (
    <Dialog open={!!value} onOpenChange={o => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>Temporary password</DialogTitle><DialogDescription>Shown once. Pass it to the person securely; they must change it at first sign-in.</DialogDescription></DialogHeader>
        <div className="flex items-center gap-2 rounded-xl border bg-muted/50 p-3 font-mono text-lg">
          <span className="flex-1 break-all">{value}</span>
          <Button size="icon" variant="ghost" onClick={() => { navigator.clipboard.writeText(value || ""); toast.success("Copied.") }}><Copy /></Button>
        </div>
        <DialogFooter><Button onClick={onClose}>Done</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/* ------------------------------------------------------------------ Organization */

type SettingItem = { key: string; label: string; value: string }
const GROUP_META: Record<string, { title: string; icon: ReactNode }> = {
  organization: { title: "Organization", icon: <Building2 className="size-4" /> },
  theme: { title: "Theme colours", icon: <Palette className="size-4" /> },
  export: { title: "Accounting export", icon: <Download className="size-4" /> },
  workflow: { title: "Workflow and retention", icon: <Settings2 className="size-4" /> },
  ai: { title: "AI assistance", icon: <Sparkles className="size-4" /> },
}

export function OrganizationPage() {
  const { refresh, session } = useSession()
  const q = useQuery({ queryKey: ["admin-settings"], queryFn: () => api.get<{ groups: Record<string, SettingItem[]>; graph_configured: boolean; graph_sender: string; base_url: string }>("/api/admin/settings") })
  const [values, setValues] = useState<Record<string, string>>({})
  const [errors, setErrors] = useState<string[]>([])
  const [saving, setSaving] = useState(false)
  const logoRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (q.data) setValues(Object.fromEntries(Object.values(q.data.groups).flat().map(s => [s.key, s.value])))
  }, [q.data])
  const set = (k: string, v: string) => {
    setValues(p => ({ ...p, [k]: v }))
    if (k.startsWith("theme.") && /^#[0-9a-f]{6}$/i.test(v)) applyOrgTheme({ [k.slice(6)]: v })
  }
  const save = async () => {
    setSaving(true)
    setErrors([])
    try { await api.put("/api/admin/settings", { values }); toast.success("Settings saved."); await refresh(); q.refetch() }
    catch (e) { setErrors(problemsOf(e)) } finally { setSaving(false) }
  }
  const uploadLogo = async (file: File) => {
    try { await api.upload("/api/admin/logo", file); toast.success("Logo uploaded."); refresh() } catch (e) { toast.error(errorText(e)) }
  }
  const removeLogo = async () => { await api.del("/api/admin/logo"); refresh() }
  if (!q.data) return <Skeleton className="h-96 rounded-2xl" />
  const bool = (k: string) => values[k] === "1"
  const renderItem = (s: SettingItem) => {
    if (s.key.startsWith("theme.")) {
      return (
        <Field key={s.key} label={s.label}>
          <div className="flex items-center gap-2">
            <input type="color" value={values[s.key] || "#000000"} onChange={e => set(s.key, e.target.value)} className="size-9 cursor-pointer rounded-md border bg-transparent p-0.5" />
            <Input value={values[s.key] ?? ""} onChange={e => set(s.key, e.target.value)} className="font-mono" />
          </div>
        </Field>
      )
    }
    if (["export.tally_enabled", "workflow.ap_self_approval", "ai.enabled"].includes(s.key)) {
      return (
        <label key={s.key} className="flex items-center justify-between gap-4 rounded-xl border p-3 text-sm sm:col-span-2">
          <span>{s.label.replace(/ \(1 = .*\)$/, "")}</span>
          <Switch checked={bool(s.key)} onCheckedChange={v => set(s.key, v ? "1" : "0")} />
        </label>
      )
    }
    const long = s.key.includes("narration")
    return (
      <Field key={s.key} label={s.label} className={long ? "sm:col-span-2" : undefined}>
        {long ? <Textarea rows={2} value={values[s.key] ?? ""} onChange={e => set(s.key, e.target.value)} /> : <Input value={values[s.key] ?? ""} onChange={e => set(s.key, e.target.value)} />}
      </Field>
    )
  }
  return (
    <>
      <PageHeader icon={<Settings2 />} title="Organization" subtitle="Name, currency, colours, logo, accounting export and AI settings for this installation."
        actions={<Button onClick={save} disabled={saving}>{saving ? <Loader2 className="animate-spin" /> : "Save changes"}</Button>} />
      <Problems items={errors} />
      <div className="mt-4 grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-6">
          {Object.entries(q.data.groups).map(([g, items]) => (
            <Card key={g} title={GROUP_META[g]?.title ?? g} icon={GROUP_META[g]?.icon}>
              <div className="grid gap-4 sm:grid-cols-2">{items.map(renderItem)}</div>
            </Card>
          ))}
        </div>
        <div className="space-y-6 xl:sticky xl:top-20 xl:self-start">
          <Card title="Logo" icon={<ImagePlus className="size-4" />}>
            <div className="grid h-28 place-items-center rounded-xl border bg-muted/40">
              {session.org.has_logo ? <img src={`/api/branding/logo?${Date.now()}`} alt="Organization logo" className="max-h-20 max-w-[80%] object-contain" /> : <span className="text-sm text-muted-foreground">No logo uploaded</span>}
            </div>
            <input ref={logoRef} type="file" accept=".png,.jpg,.jpeg" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) uploadLogo(f); e.target.value = "" }} />
            <div className="mt-3 flex gap-2"><Button variant="outline" size="sm" onClick={() => logoRef.current?.click()}><Upload /> Upload PNG or JPEG</Button>{session.org.has_logo && <Button variant="ghost" size="sm" onClick={removeLogo}><X /> Remove</Button>}</div>
          </Card>
          <Card title="Live preview" icon={<Palette className="size-4" />}>
            <Logo />
            <div className="mt-4 grid grid-cols-3 gap-2">
              {(["approved", "in_process", "rejected"] as const).map(s => (
                <div key={s} className="ez-ribbon-wrap h-20 rounded-xl border bg-background"><Ribbon stage={s} label={s === "in_process" ? "Process" : undefined} /></div>
              ))}
            </div>
            <div className="mt-3 flex flex-wrap gap-2"><Button size="sm">Primary</Button><Button size="sm" variant="outline">Outline</Button><StatusPill stage="approved" status="Approved" /></div>
          </Card>
          <Card title="Email notifications" icon={<Mail className="size-4" />}>
            <p className="text-sm text-muted-foreground">{q.data.graph_configured ? <>Sending through Microsoft 365 as <b>{q.data.graph_sender}</b>.</> : "Microsoft 365 is not configured; notifications are kept in the Email outbox. Add the EZ_GRAPH_* values to backend\\.env to send them."}</p>
            <p className="mt-2 text-xs text-muted-foreground">Links in emails point to {q.data.base_url}.</p>
          </Card>
        </div>
      </div>
    </>
  )
}

/* ------------------------------------------------------------------ People */

type UserRow = { id: number; username: string; full_name: string; email: string; roles: string[]; branch_id: number | null; branch: string | null; manager_id: number | null; manager: string | null; is_self_managed: boolean; is_director: boolean; is_short_term: boolean; is_active: boolean; locked: boolean; must_change_password: boolean; cost_centre: string; party_ledger: string; bill_ref_name: string; last_login: string | null }

export function UsersPage() {
  const q = useQuery({ queryKey: ["admin-users"], queryFn: () => api.get<{ users: UserRow[]; roles: string[]; branches: { id: number; name: string }[]; default_ledger: string }>("/api/admin/users") })
  const [edit, setEdit] = useState<Partial<UserRow> & { manager_self?: boolean; initial_password?: string } | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [secret, setSecret] = useState<string | null>(null)
  const [search, setSearch] = useState("")
  const save = async () => {
    setErrors([])
    try {
      const r = await api.post<{ temporary_password: string | null }>("/api/admin/users", { ...edit, manager_id: edit?.manager_self ? null : edit?.manager_id ?? null, roles: edit?.roles ?? ["employee"] })
      setEdit(null)
      q.refetch()
      if (r.temporary_password) setSecret(r.temporary_password)
      else toast.success("Saved.")
    } catch (e) { setErrors(problemsOf(e)) }
  }
  const reset = async (u: UserRow) => {
    if (!confirm(`Reset the password for ${u.full_name}?`)) return
    const r = await api.post<{ temporary_password: string }>(`/api/admin/users/${u.id}/reset-password`)
    setSecret(r.temporary_password)
  }
  const unlock = async (u: UserRow) => { await api.post(`/api/admin/users/${u.id}/unlock`); toast.success("Unlocked."); q.refetch() }
  if (!q.data) return <Skeleton className="h-96 rounded-2xl" />
  const people = q.data.users.filter(u => !search || `${u.full_name} ${u.username}`.toLowerCase().includes(search.toLowerCase()))
  return (
    <>
      <PageHeader icon={<Users />} title="People" subtitle="Employees, their Manager, branch, roles and accounting references."
        actions={<><Input placeholder="Search" value={search} onChange={e => setSearch(e.target.value)} className="w-48" /><Button onClick={() => { setErrors([]); setEdit({ roles: ["employee"], is_active: true, branch_id: q.data.branches[0]?.id }) }}><Plus /> Add person</Button></>} />
      <div className="overflow-hidden rounded-2xl border bg-card">
        <Table>
          <TableHeader><TableRow><TableHead>Name</TableHead><TableHead>Roles</TableHead><TableHead>Branch</TableHead><TableHead>Manager</TableHead><TableHead>Last sign-in</TableHead><TableHead /></TableRow></TableHeader>
          <TableBody>
            {people.map(u => (
              <TableRow key={u.id} className={cn(!u.is_active && "opacity-50")}>
                <TableCell><div className="font-medium">{u.full_name}{u.is_director && <span className="ml-2 rounded bg-primary/10 px-1.5 text-[10px] font-bold text-primary">DIRECTOR</span>}</div><div className="text-xs text-muted-foreground">{u.username}{u.email && ` · ${u.email}`}</div></TableCell>
                <TableCell><div className="flex flex-wrap gap-1">{u.roles.map(r => <span key={r} className="rounded-md bg-muted px-1.5 py-0.5 text-xs">{r}</span>)}</div></TableCell>
                <TableCell className="text-sm">{u.branch}</TableCell>
                <TableCell className="text-sm">{u.is_self_managed ? <span className="text-muted-foreground">Self (Director)</span> : u.manager ?? <span className="text-red-600">Not set</span>}</TableCell>
                <TableCell className="text-xs text-muted-foreground">{u.locked ? <span className="font-semibold text-red-600">Locked</span> : u.last_login ? relative(u.last_login) : "Never"}</TableCell>
                <TableCell className="text-right whitespace-nowrap">
                  {u.locked && <Button variant="ghost" size="icon-sm" onClick={() => unlock(u)} title="Unlock"><Unlock /></Button>}
                  <Button variant="ghost" size="icon-sm" onClick={() => reset(u)} title="Reset password"><KeyRound /></Button>
                  <Button variant="ghost" size="icon-sm" onClick={() => { setErrors([]); setEdit({ ...u, manager_self: u.is_self_managed }) }} title="Edit"><Pencil /></Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <Dialog open={!!edit} onOpenChange={o => !o && setEdit(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle>{edit?.id ? "Edit person" : "Add person"}</DialogTitle></DialogHeader>
          {edit && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Full name"><Input value={edit.full_name ?? ""} onChange={e => setEdit({ ...edit, full_name: e.target.value })} /></Field>
              <Field label="Username"><Input value={edit.username ?? ""} onChange={e => setEdit({ ...edit, username: e.target.value.toLowerCase() })} /></Field>
              <Field label="Email"><Input type="email" value={edit.email ?? ""} onChange={e => setEdit({ ...edit, email: e.target.value })} /></Field>
              <Field label="Branch"><select className={sel} value={edit.branch_id ?? ""} onChange={e => setEdit({ ...edit, branch_id: Number(e.target.value) })}>{q.data.branches.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
              <Field label="Manager">
                <select className={sel} value={edit.manager_self ? "self" : edit.manager_id ?? ""} onChange={e => setEdit({ ...edit, manager_self: e.target.value === "self", manager_id: e.target.value && e.target.value !== "self" ? Number(e.target.value) : null })}>
                  <option value="">Not set</option><option value="self">Self (Directors only)</option>
                  {q.data.users.filter(u => u.is_active && u.id !== edit.id).map(u => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                </select>
              </Field>
              <Field label="Roles">
                <div className="flex flex-wrap gap-3 pt-1.5">
                  {q.data.roles.map(r => (
                    <label key={r} className="flex items-center gap-1.5 text-sm"><Checkbox checked={edit.roles?.includes(r)} onCheckedChange={v => setEdit({ ...edit, roles: v ? [...(edit.roles ?? []), r] : (edit.roles ?? []).filter(x => x !== r) })} />{r === "ap" ? "AP" : r[0].toUpperCase() + r.slice(1)}</label>
                  ))}
                </div>
              </Field>
              <div className="flex flex-wrap gap-4 sm:col-span-2">
                <label className="flex items-center gap-2 text-sm"><Checkbox checked={!!edit.is_director} onCheckedChange={v => setEdit({ ...edit, is_director: !!v })} /> Director</label>
                <label className="flex items-center gap-2 text-sm"><Checkbox checked={!!edit.is_short_term} onCheckedChange={v => setEdit({ ...edit, is_short_term: !!v })} /> Short-term hire</label>
                {edit.id && <label className="flex items-center gap-2 text-sm"><Checkbox checked={!!edit.is_active} onCheckedChange={v => setEdit({ ...edit, is_active: !!v })} /> Active</label>}
              </div>
              <Field label="Cost centre (accounting)"><Input value={edit.cost_centre ?? ""} onChange={e => setEdit({ ...edit, cost_centre: e.target.value })} /></Field>
              <Field label="Payable ledger" hint={`Default: ${q.data.default_ledger}`}><Input value={edit.party_ledger ?? ""} onChange={e => setEdit({ ...edit, party_ledger: e.target.value })} /></Field>
              <Field label="Name on bill references" hint="Leave blank to use the full name."><Input value={edit.bill_ref_name ?? ""} onChange={e => setEdit({ ...edit, bill_ref_name: e.target.value })} /></Field>
              {!edit.id && <Field label="Initial password (optional)" hint="Leave blank to generate a temporary password."><Input type="password" autoComplete="new-password" value={edit.initial_password ?? ""} onChange={e => setEdit({ ...edit, initial_password: e.target.value })} /></Field>}
              <div className="sm:col-span-2"><Problems items={errors} /></div>
            </div>
          )}
          <DialogFooter><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save</Button></DialogFooter>
        </DialogContent>
      </Dialog>
      <Secret value={secret} onClose={() => setSecret(null)} />
    </>
  )
}

/* ------------------------------------------------------------------ Branches */

type BranchRow = { id?: number; name: string; tally_company: string; voucher_type: string; inter_branch_ledger: string; is_payment_branch: boolean; active: boolean }

export function BranchesPage() {
  const q = useQuery({ queryKey: ["admin-branches"], queryFn: () => api.get<BranchRow[]>("/api/admin/branches") })
  const [edit, setEdit] = useState<BranchRow | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const save = async () => {
    try { await api.post("/api/admin/branches", edit); setEdit(null); q.refetch(); toast.success("Saved.") } catch (e) { setErrors(problemsOf(e)) }
  }
  return (
    <>
      <PageHeader icon={<Building2 />} title="Branches" subtitle="Offices, their accounting company and inter-branch ledgers."
        actions={<Button onClick={() => { setErrors([]); setEdit({ name: "", tally_company: "", voucher_type: "Journal", inter_branch_ledger: "", is_payment_branch: false, active: true }) }}><Plus /> Add branch</Button>} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {q.data?.map(b => (
          <motion.div key={b.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={cn("rounded-2xl border bg-card p-5", !b.active && "opacity-50")}>
            <div className="flex items-start justify-between">
              <div><div className="font-semibold">{b.name}</div>{b.is_payment_branch && <span className="mt-1 inline-block rounded bg-emerald-500/15 px-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">Pays employees</span>}</div>
              <Button variant="ghost" size="icon-sm" onClick={() => { setErrors([]); setEdit(b) }}><Pencil /></Button>
            </div>
            <dl className="mt-3 space-y-1 text-xs text-muted-foreground">
              <div>Company: <span className="text-foreground">{b.tally_company || "—"}</span></div>
              <div>Voucher type: <span className="text-foreground">{b.voucher_type}</span></div>
              <div>Inter-branch ledger: <span className="text-foreground">{b.inter_branch_ledger || "—"}</span></div>
            </dl>
          </motion.div>
        ))}
      </div>
      <Dialog open={!!edit} onOpenChange={o => !o && setEdit(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>{edit?.id ? "Edit branch" : "Add branch"}</DialogTitle></DialogHeader>
          {edit && (
            <div className="space-y-3">
              <Field label="Name"><Input value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} /></Field>
              <Field label="Accounting company name (as in Tally)"><Input value={edit.tally_company} onChange={e => setEdit({ ...edit, tally_company: e.target.value })} /></Field>
              <Field label="Voucher type"><Input value={edit.voucher_type} onChange={e => setEdit({ ...edit, voucher_type: e.target.value })} /></Field>
              <Field label="Ledger that represents this branch in the paying branch's books"><Input value={edit.inter_branch_ledger} onChange={e => setEdit({ ...edit, inter_branch_ledger: e.target.value })} /></Field>
              <div className="flex gap-6">
                <label className="flex items-center gap-2 text-sm"><Checkbox checked={edit.is_payment_branch} onCheckedChange={v => setEdit({ ...edit, is_payment_branch: !!v })} /> Pays employees</label>
                <label className="flex items-center gap-2 text-sm"><Checkbox checked={edit.active} onCheckedChange={v => setEdit({ ...edit, active: !!v })} /> Active</label>
              </div>
              <Problems items={errors} />
            </div>
          )}
          <DialogFooter><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

/* ------------------------------------------------------------------ Expense types */

type TypeRow = { id?: number; name: string; ledger_name: string; bill_suffix: string; description: string; fields: FieldDef[]; keywords: string; sort_order: number; active: boolean }

export function TypesPage() {
  const q = useQuery({ queryKey: ["admin-types"], queryFn: () => api.get<{ types: TypeRow[]; field_types: string[] }>("/api/admin/types") })
  const [edit, setEdit] = useState<TypeRow | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const save = async () => {
    try { await api.post("/api/admin/types", edit); setEdit(null); q.refetch(); toast.success("Saved.") } catch (e) { setErrors(problemsOf(e)) }
  }
  const setField = (i: number, patch: Partial<FieldDef>) => edit && setEdit({ ...edit, fields: edit.fields.map((f, j) => (j === i ? { ...f, ...patch } : f)) })
  return (
    <>
      <PageHeader icon={<Tags />} title="Expense types" subtitle="Types employees can claim, their ledgers, extra fields, and the receipt words that help the AI recognise them."
        actions={<Button onClick={() => { setErrors([]); setEdit({ name: "", ledger_name: "", bill_suffix: "", description: "", fields: [], keywords: "", sort_order: 100, active: true }) }}><Plus /> Add type</Button>} />
      <div className="overflow-hidden rounded-2xl border bg-card">
        <Table>
          <TableHeader><TableRow><TableHead>Type</TableHead><TableHead>Ledger</TableHead><TableHead>Extra fields</TableHead><TableHead>Receipt keywords</TableHead><TableHead /></TableRow></TableHeader>
          <TableBody>
            {q.data?.types.map(t => (
              <TableRow key={t.id} className={cn(!t.active && "opacity-50")}>
                <TableCell><div className="font-medium">{t.name}</div><div className="max-w-xs truncate text-xs text-muted-foreground">{t.description}</div></TableCell>
                <TableCell className="text-sm">{t.ledger_name || <span className="text-red-600">Not mapped</span>}{t.bill_suffix && <div className="text-xs text-muted-foreground">Suffix: {t.bill_suffix}</div>}</TableCell>
                <TableCell className="text-xs">{t.fields.map(f => f.label).join(", ") || "—"}</TableCell>
                <TableCell className="max-w-xs truncate text-xs text-muted-foreground">{t.keywords || "—"}</TableCell>
                <TableCell className="text-right"><Button variant="ghost" size="icon-sm" onClick={() => { setErrors([]); setEdit(t) }}><Pencil /></Button></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <Dialog open={!!edit} onOpenChange={o => !o && setEdit(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader><DialogTitle>{edit?.id ? "Edit expense type" : "Add expense type"}</DialogTitle></DialogHeader>
          {edit && q.data && (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Name" className="sm:col-span-2"><Input value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} /></Field>
                <Field label="Sort order"><Input type="number" value={edit.sort_order} onChange={e => setEdit({ ...edit, sort_order: Number(e.target.value) })} /></Field>
                <Field label="Expense ledger" className="sm:col-span-2"><Input value={edit.ledger_name} onChange={e => setEdit({ ...edit, ledger_name: e.target.value })} /></Field>
                <Field label="Bill reference suffix" hint="Adds an Agst Ref like Name#suffix"><Input value={edit.bill_suffix} onChange={e => setEdit({ ...edit, bill_suffix: e.target.value })} /></Field>
              </div>
              <Field label="Guidance shown to employees"><Textarea rows={2} value={edit.description} onChange={e => setEdit({ ...edit, description: e.target.value })} /></Field>
              <Field label="Receipt keywords (comma-separated)" hint="Words or vendor names that indicate this type. The AI uses them until it has learned from enough confirmed claims."><Textarea rows={2} value={edit.keywords} onChange={e => setEdit({ ...edit, keywords: e.target.value })} /></Field>
              <div className="rounded-xl border p-3">
                <div className="mb-2 flex items-center justify-between"><span className="text-sm font-semibold">Extra fields</span><Button variant="outline" size="xs" onClick={() => setEdit({ ...edit, fields: [...edit.fields, { key: "", label: "", type: "text", required: false, options: [] }] })}><Plus /> Field</Button></div>
                {edit.fields.length === 0 && <p className="text-xs text-muted-foreground">No extra fields.</p>}
                <div className="space-y-2">
                  {edit.fields.map((f, i) => (
                    <div key={i} className="grid items-end gap-2 sm:grid-cols-[1fr_120px_1fr_auto_auto]">
                      <Field label="Label"><Input value={f.label} onChange={e => setField(i, { label: e.target.value })} /></Field>
                      <Field label="Type"><select className={sel} value={f.type} onChange={e => setField(i, { type: e.target.value as FieldDef["type"] })}>{q.data.field_types.map(t => <option key={t}>{t}</option>)}</select></Field>
                      <Field label="Options (for lists)"><Input disabled={f.type !== "select"} value={(f.options ?? []).join(", ")} onChange={e => setField(i, { options: e.target.value.split(",").map(s => s.trim()) })} /></Field>
                      <label className="flex h-9 items-center gap-1.5 text-xs"><Checkbox checked={!!f.required} onCheckedChange={v => setField(i, { required: !!v })} /> Required</label>
                      <Button variant="ghost" size="icon-sm" onClick={() => setEdit({ ...edit, fields: edit.fields.filter((_, j) => j !== i) })}><Trash2 /></Button>
                    </div>
                  ))}
                </div>
              </div>
              {edit.id && <label className="flex items-center gap-2 text-sm"><Checkbox checked={edit.active} onCheckedChange={v => setEdit({ ...edit, active: !!v })} /> Active</label>}
              <Problems items={errors} />
            </div>
          )}
          <DialogFooter><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

/* ------------------------------------------------------------------ Policy rules */

type Rule = { id: number; expense_type_id: number; expense_type: string; rule_type: string; params: Record<string, unknown>; description: string; effective_from: string; effective_to: string | null; active: boolean }
type Cond = { field: string; op: string; value: string }
const RULE_LABELS: Record<string, string> = { monthly_cap: "Monthly limit", per_claim_cap: "Per-claim limit", frequency: "Frequency", conditional_cap: "Conditional limit", allowed_value: "Allowed values", required_field: "Required value" }

function ruleSummary(r: Rule) {
  const p = r.params as Record<string, never>
  const cond = ((p.conditions as Cond[] | undefined) ?? []).map(c => `${c.field} ${c.op} ${Array.isArray(c.value) ? (c.value as string[]).join("/") : c.value}`).join(" and ")
  switch (r.rule_type) {
    case "monthly_cap": return `${money(p.limit)} per month`
    case "per_claim_cap": return `${money(p.limit)} per claim`
    case "conditional_cap": return `${money(p.limit)} per ${p.period} when ${cond}`
    case "frequency": return Number(p.months) === 0 ? "One time only" : `Once every ${p.months} months`
    case "allowed_value": return `${p.field} must be ${(p.allowed as string[]).join(" or ")}${cond ? ` when ${cond}` : ""}`
    case "required_field": return `${p.field} must be ${p.value}`
    default: return ""
  }
}

export function RulesPage() {
  const [all, setAll] = useState(false)
  const q = useQuery({ queryKey: ["admin-rules", all], queryFn: () => api.get<{ rules: Rule[]; rule_types: string[]; operators: string[] }>(`/api/admin/rules?all=${all ? 1 : 0}`) })
  const types = useQuery({ queryKey: ["admin-types"], queryFn: () => api.get<{ types: TypeRow[] }>("/api/admin/types") })
  const [edit, setEdit] = useState<Record<string, unknown> | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [retire, setRetire] = useState<{ rule: Rule; date: string } | null>(null)
  const open = (r?: Rule) => {
    setErrors([])
    const p = (r?.params ?? {}) as Record<string, unknown>
    setEdit(r ? {
      id: r.id, expense_type_id: r.expense_type_id, rule_type: r.rule_type, description: r.description, effective_from: "",
      limit: p.limit ?? "", period: p.period ?? "month", months: String(p.months ?? ""), field: p.field ?? "", allowed: ((p.allowed as string[]) ?? []).join(", "), value: p.value ?? "",
      conditions: ((p.conditions as Cond[]) ?? []).map(c => ({ ...c, value: Array.isArray(c.value) ? (c.value as string[]).join(", ") : c.value })),
    } : { expense_type_id: types.data?.types[0]?.id, rule_type: "monthly_cap", description: "", effective_from: new Date().toISOString().slice(0, 10), limit: "", period: "month", months: "", field: "", allowed: "", value: "", conditions: [] })
  }
  const save = async () => {
    try { await api.post("/api/admin/rules", edit); setEdit(null); q.refetch(); toast.success("Rule saved.") } catch (e) { setErrors(problemsOf(e)) }
  }
  const doRetire = async () => {
    if (!retire) return
    try { await api.post(`/api/admin/rules/${retire.rule.id}/retire`, { effective_to: retire.date }); setRetire(null); q.refetch() } catch (e) { toast.error(errorText(e)) }
  }
  const e = edit as Record<string, never> | null
  const rt = e?.rule_type as string | undefined
  const conds = (e?.conditions ?? []) as Cond[]
  const setE = (k: string, v: unknown) => setEdit(p => ({ ...p!, [k]: v }))
  const grouped = (q.data?.rules ?? []).reduce<Record<string, Rule[]>>((acc, r) => { (acc[r.expense_type] ||= []).push(r); return acc }, {})
  return (
    <>
      <PageHeader icon={<ScrollText />} title="Policy rules" subtitle="Effective-dated rules. A change takes effect from a future date; earlier expenses keep the old rule."
        actions={<><label className="flex items-center gap-2 text-sm"><Switch checked={all} onCheckedChange={setAll} /> Show history</label><Button onClick={() => open()}><Plus /> Add rule</Button></>} />
      {!q.data ? <Skeleton className="h-64 rounded-2xl" /> : Object.keys(grouped).length === 0 ? <EmptyState icon={ScrollText} title="No rules" text="Without rules every complete line is Compliant." /> : (
        <div className="grid gap-4 lg:grid-cols-2">
          {Object.entries(grouped).map(([t, rules]) => (
            <div key={t} className="rounded-2xl border bg-card p-5">
              <h3 className="mb-3 font-semibold">{t}</h3>
              <div className="space-y-2">
                {rules.map(r => (
                  <div key={r.id} className={cn("flex items-start justify-between gap-2 rounded-xl bg-muted/50 p-3", r.effective_to && new Date(r.effective_to) < new Date() && "opacity-50")}>
                    <div className="min-w-0 text-sm">
                      <div className="font-medium">{RULE_LABELS[r.rule_type]} · {ruleSummary(r)}</div>
                      {r.description && <div className="text-xs text-muted-foreground">{r.description}</div>}
                      <div className="text-[11px] text-muted-foreground">From {date(r.effective_from)}{r.effective_to && ` to ${date(r.effective_to)}`}</div>
                    </div>
                    <div className="flex shrink-0">
                      <Button variant="ghost" size="icon-sm" title="Change from a date" onClick={() => open(r)}><Pencil /></Button>
                      <Button variant="ghost" size="icon-sm" title="End this rule" onClick={() => setRetire({ rule: r, date: new Date().toISOString().slice(0, 10) })}><X /></Button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
      <Dialog open={!!edit} onOpenChange={o => !o && setEdit(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle>{e?.id ? "Change rule from a date" : "Add rule"}</DialogTitle><DialogDescription>{e?.id ? "The current version ends the day before the new effective date." : "Applies to expenses dated on or after the effective date."}</DialogDescription></DialogHeader>
          {e && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Expense type"><select className={sel} value={e.expense_type_id} disabled={!!e.id} onChange={ev => setE("expense_type_id", Number(ev.target.value))}>{types.data?.types.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
              <Field label="Rule type"><select className={sel} value={rt} disabled={!!e.id} onChange={ev => setE("rule_type", ev.target.value)}>{q.data?.rule_types.map(x => <option key={x} value={x}>{RULE_LABELS[x] ?? x}</option>)}</select></Field>
              <Field label="Effective from"><Input type="date" value={e.effective_from} onChange={ev => setE("effective_from", ev.target.value)} /></Field>
              {["monthly_cap", "per_claim_cap", "conditional_cap"].includes(rt!) && <Field label="Limit (base currency)"><Input type="number" value={e.limit} onChange={ev => setE("limit", ev.target.value)} /></Field>}
              {rt === "conditional_cap" && <Field label="Period"><select className={sel} value={e.period} onChange={ev => setE("period", ev.target.value)}><option value="month">Per month</option><option value="claim">Per claim</option></select></Field>}
              {rt === "frequency" && <Field label="Months between claims" hint="0 means one time only"><Input type="number" value={e.months} onChange={ev => setE("months", ev.target.value)} /></Field>}
              {(rt === "allowed_value" || rt === "required_field") && <Field label="Field key"><Input value={e.field} onChange={ev => setE("field", ev.target.value)} placeholder="e.g. travel_class" /></Field>}
              {rt === "allowed_value" && <Field label="Allowed values (comma-separated)"><Input value={e.allowed} onChange={ev => setE("allowed", ev.target.value)} /></Field>}
              {rt === "required_field" && <Field label="Required value"><Input value={e.value} onChange={ev => setE("value", ev.target.value)} /></Field>}
              <Field label="Description shown in policy messages" className="sm:col-span-2"><Input value={e.description} onChange={ev => setE("description", ev.target.value)} /></Field>
              {(rt === "conditional_cap" || rt === "allowed_value") && (
                <div className="space-y-2 rounded-xl border p-3 sm:col-span-2">
                  <div className="flex items-center justify-between text-sm font-semibold">Conditions (all must match)<Button size="xs" variant="outline" onClick={() => setE("conditions", [...conds, { field: "", op: "==", value: "" }])}><Plus /> Condition</Button></div>
                  <p className="text-[11px] text-muted-foreground">Field: a line field key, or employee.is_director, employee.is_short_term, branch.</p>
                  {conds.map((c, i) => (
                    <div key={i} className="grid grid-cols-[1fr_80px_1fr_auto] gap-2">
                      <Input value={c.field} placeholder="field" onChange={ev => setE("conditions", conds.map((x, j) => (j === i ? { ...x, field: ev.target.value } : x)))} />
                      <select className={sel} value={c.op} onChange={ev => setE("conditions", conds.map((x, j) => (j === i ? { ...x, op: ev.target.value } : x)))}>{q.data?.operators.map(o => <option key={o}>{o}</option>)}</select>
                      <Input value={c.value} placeholder="value" onChange={ev => setE("conditions", conds.map((x, j) => (j === i ? { ...x, value: ev.target.value } : x)))} />
                      <Button variant="ghost" size="icon-sm" onClick={() => setE("conditions", conds.filter((_, j) => j !== i))}><Trash2 /></Button>
                    </div>
                  ))}
                </div>
              )}
              <div className="sm:col-span-2"><Problems items={errors} /></div>
            </div>
          )}
          <DialogFooter><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save}>Save rule</Button></DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={!!retire} onOpenChange={o => !o && setRetire(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>End this rule</DialogTitle><DialogDescription>{retire && `${retire.rule.expense_type}: ${ruleSummary(retire.rule)}`}</DialogDescription></DialogHeader>
          <Field label="Last date the rule applies"><Input type="date" value={retire?.date ?? ""} onChange={ev => retire && setRetire({ ...retire, date: ev.target.value })} /></Field>
          <DialogFooter><Button variant="ghost" onClick={() => setRetire(null)}>Cancel</Button><Button onClick={doRetire}>End rule</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

/* ------------------------------------------------------------------ Prior claims */

export function HistoryPage() {
  const q = useQuery({ queryKey: ["admin-history"], queryFn: () => api.get<{ id: number; employee: string; username: string; expense_type: string; expense_date: string; amount: number; note: string }[]>("/api/admin/history") })
  const ref = useRef<HTMLInputElement>(null)
  const [errors, setErrors] = useState<string[]>([])
  const upload = async (f: File) => {
    setErrors([])
    try { const r = await api.upload<{ count: number }>("/api/admin/history", f); toast.success(`${r.count} row(s) uploaded.`); q.refetch() } catch (e) { setErrors(problemsOf(e)) }
  }
  const del = async (id: number) => { if (confirm("Remove this prior claim?")) { await api.del(`/api/admin/history/${id}`); q.refetch() } }
  return (
    <>
      <PageHeader icon={<History />} title="Prior claims" subtitle="Claims made before ExpenseZest, so that monthly limits and once-every-24-months rules count them."
        actions={<><Button variant="outline" asChild><a href="/api/admin/history/template.csv"><Download /> CSV template</a></Button><input ref={ref} type="file" accept=".csv" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = "" }} /><Button onClick={() => ref.current?.click()}><Upload /> Upload CSV</Button></>} />
      <Problems items={errors} />
      {q.data && q.data.length === 0 ? <EmptyState icon={History} title="No prior claims uploaded" /> : (
        <div className="mt-4 overflow-hidden rounded-2xl border bg-card">
          <Table>
            <TableHeader><TableRow><TableHead>Employee</TableHead><TableHead>Type</TableHead><TableHead>Date</TableHead><TableHead className="text-right">Amount</TableHead><TableHead>Note</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>{q.data?.map(r => (
              <TableRow key={r.id}><TableCell>{r.employee}</TableCell><TableCell>{r.expense_type}</TableCell><TableCell>{date(r.expense_date)}</TableCell><TableCell className="text-right">{money(r.amount)}</TableCell><TableCell className="text-xs text-muted-foreground">{r.note}</TableCell><TableCell><Button variant="ghost" size="icon-sm" onClick={() => del(r.id)}><Trash2 /></Button></TableCell></TableRow>
            ))}</TableBody>
          </Table>
        </div>
      )}
    </>
  )
}

/* ------------------------------------------------------------------ AI models */

type AiStatus = {
  ocr: { available: boolean; error: string | null }
  type_model: { samples?: number; accuracy?: number | null; trained_at?: string; classes?: number[] }
  risk_model_trained: boolean
  confirmed_lines: number
  live_accuracy: { predicted: number; correct: number; rate: number | null }
  lines_since_training: number
  min_samples: number
  min_decided: number
  runs: { kind: string; trained_at: string; samples: number; accuracy: number | null; status: string; notes: string }[]
}

export function AiPage() {
  const q = useQuery({ queryKey: ["admin-ai"], queryFn: () => api.get<AiStatus>("/api/admin/ai") })
  const [busy, setBusy] = useState(false)
  const train = async () => {
    setBusy(true)
    try {
      const r = await api.post<{ type_model: { status: string; samples: number; notes: string }; risk_model: { status: string; notes: string } }>("/api/admin/ai/train")
      toast.success("Training finished", { description: `Expense types: ${r.type_model.status} (${r.type_model.samples} lines). Risk: ${r.risk_model.status}.` })
      q.refetch()
    } catch (e) { toast.error(errorText(e)) } finally { setBusy(false) }
  }
  const d = q.data
  const pct = (v?: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`)
  return (
    <>
      <PageHeader icon={<Brain />} title="AI models" subtitle="Everything runs on this computer. The models learn from claims your employees confirm and from Manager and AP decisions."
        actions={<Button onClick={train} disabled={busy}>{busy ? <Loader2 className="animate-spin" /> : <RefreshCw />} Retrain now</Button>} />
      {!d ? <Skeleton className="h-64 rounded-2xl" /> : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Card title="Receipt reading" icon={<Cpu className="size-4" />}>
              <div className={cn("text-2xl font-bold", d.ocr.available ? "text-emerald-600" : "text-red-600")}>{d.ocr.available ? "Ready" : "Unavailable"}</div>
              <p className="mt-1 text-xs text-muted-foreground">{d.ocr.available ? "PDF text layer plus on-device OCR (RapidOCR, ONNX Runtime) for photos and scans." : d.ocr.error}</p>
            </Card>
            <Card title="Expense-type prediction" icon={<Sparkles className="size-4" />}>
              <div className="text-2xl font-bold">{d.type_model.samples ? `${d.type_model.samples} lines learned` : "Keywords only"}</div>
              <p className="mt-1 text-xs text-muted-foreground">
                Cross-validated accuracy {pct(d.type_model.accuracy)} · live accuracy {pct(d.live_accuracy.rate)} ({d.live_accuracy.correct}/{d.live_accuracy.predicted}).
                {d.type_model.trained_at && ` Trained ${relative(d.type_model.trained_at)}.`} {d.lines_since_training} new line(s) since. Learns once {d.min_samples} lines are confirmed and retrains automatically.
              </p>
            </Card>
            <Card title="Claim risk" icon={<Lock className="size-4" />}>
              <div className="text-2xl font-bold">{d.risk_model_trained ? "Learned model" : "Weighted signals"}</div>
              <p className="mt-1 text-xs text-muted-foreground">{d.risk_model_trained ? "Predicts the likelihood of a decline from past Manager and AP decisions." : `Switches to a learned model after ${d.min_decided} decided claims with at least 3 declines.`} Advisory only.</p>
            </Card>
          </div>
          <div className="mt-6 overflow-hidden rounded-2xl border bg-card">
            <Table>
              <TableHeader><TableRow><TableHead>When</TableHead><TableHead>Model</TableHead><TableHead>Samples</TableHead><TableHead>Accuracy</TableHead><TableHead>Result</TableHead></TableRow></TableHeader>
              <TableBody>{d.runs.map((r, i) => (
                <TableRow key={i}><TableCell className="text-xs">{date(r.trained_at, true)}</TableCell><TableCell>{r.kind === "type_classifier" ? "Expense type" : "Claim risk"}</TableCell><TableCell>{r.samples}</TableCell><TableCell>{pct(r.accuracy)}</TableCell><TableCell className="text-xs"><span className={cn("font-semibold", r.status === "ok" ? "text-emerald-600" : r.status === "failed" ? "text-red-600" : "text-amber-600")}>{r.status.replace("_", " ")}</span><div className="text-muted-foreground">{r.notes}</div></TableCell></TableRow>
              ))}</TableBody>
            </Table>
          </div>
        </>
      )}
    </>
  )
}

/* ------------------------------------------------------------------ Outbox, audit, retention */

export function OutboxPage() {
  const q = useQuery({ queryKey: ["admin-outbox"], queryFn: () => api.get<{ graph_configured: boolean; messages: { id: number; created_at: string; to: string; subject: string; status: string; error: string }[] }>("/api/admin/outbox") })
  const retry = async () => { const r = await api.post<{ count: number }>("/api/admin/outbox/retry"); toast.success(`${r.count} message(s) queued.`); setTimeout(() => q.refetch(), 1500) }
  return (
    <>
      <PageHeader icon={<Mail />} title="Email outbox" subtitle={q.data?.graph_configured ? "Notifications are sent through Microsoft 365." : "Microsoft 365 is not configured: notifications are recorded here instead of being sent."}
        actions={<Button variant="outline" onClick={retry}><RefreshCw /> Retry unsent</Button>} />
      <div className="overflow-hidden rounded-2xl border bg-card">
        <Table>
          <TableHeader><TableRow><TableHead>When</TableHead><TableHead>To</TableHead><TableHead>Subject</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
          <TableBody>{q.data?.messages.map(m => (
            <TableRow key={m.id}><TableCell className="text-xs whitespace-nowrap">{date(m.created_at, true)}</TableCell><TableCell className="text-xs">{m.to}</TableCell><TableCell className="text-sm">{m.subject}</TableCell><TableCell className="text-xs"><span className={cn("font-semibold", m.status === "sent" ? "text-emerald-600" : m.status === "failed" ? "text-red-600" : "text-muted-foreground")}>{m.status}</span>{m.error && <div className="text-red-600">{m.error}</div>}</TableCell></TableRow>
          ))}</TableBody>
        </Table>
      </div>
    </>
  )
}

export function AuditPage() {
  const [f, setF] = useState({ action: "", username: "", report: "" })
  const qs = new URLSearchParams(f).toString()
  const q = useQuery({ queryKey: ["admin-audit", qs], queryFn: () => api.get<{ rows: { id: number; at: string; user: string | null; report_id: number | null; action: string; detail: string; ip: string }[]; actions: string[] }>(`/api/admin/audit?${qs}`), placeholderData: p => p })
  return (
    <>
      <PageHeader icon={<FileClock />} title="Audit log" subtitle="Append-only record of every action. The database rejects edits and deletions." />
      <div className="mb-4 flex flex-wrap gap-2">
        <select className="h-9 rounded-md border bg-transparent px-2 text-sm" value={f.action} onChange={e => setF({ ...f, action: e.target.value })}><option value="">All actions</option>{q.data?.actions.map(a => <option key={a}>{a}</option>)}</select>
        <Input placeholder="Username" className="w-40" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} />
        <Input placeholder="Claim (EXP-00012)" className="w-44" value={f.report} onChange={e => setF({ ...f, report: e.target.value })} />
      </div>
      <div className="overflow-hidden rounded-2xl border bg-card">
        <Table>
          <TableHeader><TableRow><TableHead>When</TableHead><TableHead>User</TableHead><TableHead>Action</TableHead><TableHead>Claim</TableHead><TableHead>Detail</TableHead></TableRow></TableHeader>
          <TableBody>{q.data?.rows.map(r => (
            <TableRow key={r.id}><TableCell className="text-xs whitespace-nowrap">{date(r.at, true)}</TableCell><TableCell className="text-xs">{r.user ?? "—"}</TableCell><TableCell className="text-xs font-medium">{r.action}</TableCell><TableCell className="text-xs">{r.report_id ? `EXP-${String(r.report_id).padStart(5, "0")}` : ""}</TableCell><TableCell className="max-w-lg text-xs break-all text-muted-foreground">{r.detail}</TableCell></TableRow>
          ))}</TableBody>
        </Table>
      </div>
    </>
  )
}

export function RetentionPage() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["admin-retention"], queryFn: () => api.get<{ years: number; cutoff: string; files: { id: number; name: string; size: number }[] }>("/api/admin/retention") })
  const [confirmText, setConfirmText] = useState("")
  const purge = async () => {
    try { const r = await api.post<{ count: number }>("/api/admin/retention/purge", { confirm: confirmText }); toast.success(`${r.count} file(s) purged.`); setConfirmText(""); qc.invalidateQueries({ queryKey: ["admin-retention"] }) }
    catch (e) { toast.error(errorText(e)) }
  }
  return (
    <>
      <PageHeader icon={<Trash2 />} title="Retention" subtitle={q.data && `Attachment files of claims exported more than ${q.data.years} years ago (before ${date(q.data.cutoff)}) can be purged. Claim records and the audit trail are kept.`} />
      {q.data && (q.data.files.length === 0 ? <EmptyState icon={Trash2} title="Nothing to purge" text="No attachments are older than the retention period." /> : (
        <div className="space-y-4">
          <div className="rounded-2xl border bg-card p-4 text-sm">{q.data.files.length} file(s) eligible.</div>
          <Alert variant="destructive"><AlertDescription>Purging permanently deletes these files from this computer. This cannot be undone. Type PURGE to confirm.</AlertDescription></Alert>
          <div className="flex gap-2"><Input value={confirmText} onChange={e => setConfirmText(e.target.value)} className="w-40" placeholder="PURGE" /><Button variant="destructive" disabled={confirmText !== "PURGE"} onClick={purge}>Purge files</Button></div>
        </div>
      ))}
    </>
  )
}
