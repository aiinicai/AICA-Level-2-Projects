import { useQueryClient } from "@tanstack/react-query"
import { ArrowRight, Building2, Check, KeyRound, Loader2, ScanLine, ShieldCheck, Sparkles, UserRound } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useState, type FormEvent, type ReactNode } from "react"
import { useNavigate } from "react-router-dom"
import { toast } from "sonner"

import { Logo, LogoMark } from "@/components/Logo"
import { Ribbon } from "@/components/status"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, errorText } from "@/lib/api"
import { money } from "@/lib/format"
import { useSession } from "@/lib/session"
import type { Stage } from "@/lib/types"
import { cn } from "@/lib/utils"

function Hero() {
  const cards: { t: string; a: string; s: Stage }[] = [
    { t: "Client visit", a: money(15890, undefined, 0), s: "approved" },
    { t: "Broadband, November", a: money(1400, undefined, 0), s: "in_process" },
    { t: "Team dinner", a: money(8600, undefined, 0), s: "rejected" },
  ]
  return (
    <div className="relative hidden overflow-hidden bg-[#071431] text-white lg:flex lg:flex-col lg:justify-between lg:p-12">
      <div className="ez-glow absolute inset-0 opacity-90" />
      <div className="ez-grid-bg absolute inset-0 opacity-40" />
      <div className="relative">
        <Logo size="md" className="[&_span]:text-white" />
      </div>
      <div className="relative space-y-8">
        <motion.h2 initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="max-w-md text-4xl leading-tight font-extrabold">
          Expense claims that read themselves.
        </motion.h2>
        <p className="max-w-md text-white/70">
          Drop a receipt and ExpenseZest fills in the amount, date, invoice number and expense type, checks the policy,
          and routes it for approval. All on this computer.
        </p>
        <div className="relative h-64 max-w-md">
          {cards.map((c, i) => (
            <motion.div
              key={c.t}
              initial={{ opacity: 0, y: 30, rotate: -2 }}
              animate={{ opacity: 1, y: 0, rotate: [-3, 2, -1][i] }}
              transition={{ delay: 0.25 + i * 0.18, type: "spring", stiffness: 120 }}
              className="ez-ribbon-wrap absolute w-80 rounded-2xl border border-white/15 bg-white/10 p-5 shadow-2xl backdrop-blur-md"
              style={{ top: i * 72, left: i * 34 }}
            >
              <Ribbon stage={c.s} />
              <div className="text-xs text-white/60">EXP-0{i + 41}</div>
              <div className="mt-1 font-semibold">{c.t}</div>
              <div className="mt-2 text-2xl font-bold">{c.a}</div>
            </motion.div>
          ))}
        </div>
      </div>
      <div className="relative flex gap-6 text-sm text-white/70">
        <span className="flex items-center gap-2"><ScanLine className="size-4" /> Reads receipts</span>
        <span className="flex items-center gap-2"><Sparkles className="size-4" /> Learns your types</span>
        <span className="flex items-center gap-2"><ShieldCheck className="size-4" /> Policy checked</span>
      </div>
    </div>
  )
}

function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <Hero />
      <div className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-sm">{children}</div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { session, refresh } = useSession()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const nav = useNavigate()

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      const r = await api.post<{ must_change_password: boolean }>("/api/login", { username, password })
      await refresh()
      nav(r.must_change_password ? "/change-password" : "/", { replace: true })
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-8 lg:hidden"><Logo /></div>
      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-bold">Welcome back</h1>
        <p className="mt-2 text-sm text-muted-foreground">Sign in to {session.org.name}.</p>
        <form onSubmit={submit} className="mt-8 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="u">Username</Label>
            <Input id="u" autoFocus autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required />
          </div>
          <div className="space-y-2">
            <Label htmlFor="p">Password</Label>
            <Input id="p" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required />
          </div>
          <AnimatePresence>
            {error && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
              </motion.div>
            )}
          </AnimatePresence>
          <Button type="submit" size="lg" className="w-full" disabled={busy}>
            {busy ? <Loader2 className="animate-spin" /> : <>Sign in <ArrowRight /></>}
          </Button>
        </form>
        <p className="mt-6 text-xs text-muted-foreground">Forgotten your password? Ask your administrator to reset it.</p>
      </motion.div>
    </AuthLayout>
  )
}

export function ChangePasswordPage() {
  const { session, refresh } = useSession()
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const [confirm, setConfirm] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const nav = useNavigate()
  const forced = session.user?.must_change_password

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (next !== confirm) return setError("The new passwords do not match.")
    setBusy(true)
    setError("")
    try {
      await api.post("/api/change-password", { current, new: next })
      toast.success("Password changed.")
      await refresh()
      nav("/", { replace: true })
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  const content = (
    <div className="mx-auto w-full max-w-sm">
      <div className="mb-6 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary"><KeyRound /></div>
      <h1 className="text-2xl font-bold">{forced ? "Set your own password" : "Change password"}</h1>
      <p className="mt-2 text-sm text-muted-foreground">At least 10 characters, with upper and lower case letters and a digit.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <div className="space-y-2"><Label>Current password</Label><Input type="password" value={current} onChange={e => setCurrent(e.target.value)} required autoComplete="current-password" /></div>
        <div className="space-y-2"><Label>New password</Label><Input type="password" value={next} onChange={e => setNext(e.target.value)} required autoComplete="new-password" /></div>
        <div className="space-y-2"><Label>Confirm new password</Label><Input type="password" value={confirm} onChange={e => setConfirm(e.target.value)} required autoComplete="new-password" /></div>
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        <Button type="submit" className="w-full" disabled={busy}>{busy ? <Loader2 className="animate-spin" /> : "Save password"}</Button>
      </form>
    </div>
  )
  return forced ? <AuthLayout>{content}</AuthLayout> : <div className="py-6">{content}</div>
}

const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "CAD", "JPY", "CHF", "ZAR"]
const LOCALES = [
  ["en-IN", "English (India)"], ["en-US", "English (United States)"], ["en-GB", "English (United Kingdom)"],
  ["en-AE", "English (UAE)"], ["en-SG", "English (Singapore)"], ["en-AU", "English (Australia)"],
]

export function SetupPage() {
  const { refresh } = useSession()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [f, setF] = useState({
    org_name: "", base_currency: "INR", currencies: "INR,USD", locale: "en-IN", branches: "Head Office",
    admin_full_name: "", admin_username: "", admin_email: "", admin_password: "", confirm: "", load_sample_policy: true,
  })
  const set = (k: keyof typeof f, v: string | boolean) => setF(p => ({ ...p, [k]: v }))
  const steps = [
    { title: "Organization", icon: Building2 },
    { title: "Administrator", icon: UserRound },
    { title: "Finish", icon: Check },
  ]

  const finish = async () => {
    if (f.admin_password !== f.confirm) return setError("The passwords do not match.")
    setBusy(true)
    setError("")
    try {
      await api.post("/api/setup", {
        ...f, branches: f.branches.split(",").map(s => s.trim()).filter(Boolean),
      })
      await qc.invalidateQueries()
      await refresh()
      toast.success("ExpenseZest is ready.")
      nav("/admin/organization", { replace: true })
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="ez-grid-bg relative flex min-h-screen items-center justify-center p-6">
      <div className="ez-glow pointer-events-none absolute inset-0 opacity-50" />
      <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} className="relative w-full max-w-2xl rounded-3xl border bg-card/95 p-8 shadow-2xl backdrop-blur">
        <div className="flex items-center gap-3">
          <LogoMark className="size-12" animated />
          <div>
            <h1 className="text-2xl font-bold">Set up ExpenseZest</h1>
            <p className="text-sm text-muted-foreground">One-time setup for your organization. Everything stays on this computer.</p>
          </div>
        </div>
        <div className="my-8 flex items-center gap-2">
          {steps.map((s, i) => (
            <div key={s.title} className="flex flex-1 items-center gap-2">
              <div className={cn("grid size-8 place-items-center rounded-full text-xs font-bold transition", i <= step ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground")}>
                {i < step ? <Check className="size-4" /> : i + 1}
              </div>
              <span className={cn("text-sm font-medium", i === step ? "text-foreground" : "text-muted-foreground")}>{s.title}</span>
              {i < steps.length - 1 && <div className={cn("h-px flex-1", i < step ? "bg-primary" : "bg-border")} />}
            </div>
          ))}
        </div>
        <AnimatePresence mode="wait">
          <motion.div key={step} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} className="space-y-4">
            {step === 0 && (
              <>
                <div className="space-y-2"><Label>Organization name</Label><Input autoFocus value={f.org_name} onChange={e => set("org_name", e.target.value)} placeholder="Acme Advisory Private Limited" /></div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label>Base currency</Label>
                    <select className="h-9 w-full rounded-md border bg-transparent px-3 text-sm" value={f.base_currency} onChange={e => set("base_currency", e.target.value)}>
                      {CURRENCIES.map(c => <option key={c}>{c}</option>)}
                    </select>
                  </div>
                  <div className="space-y-2">
                    <Label>Number and date format</Label>
                    <select className="h-9 w-full rounded-md border bg-transparent px-3 text-sm" value={f.locale} onChange={e => set("locale", e.target.value)}>
                      {LOCALES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </div>
                </div>
                <div className="space-y-2"><Label>Currencies employees may claim in</Label><Input value={f.currencies} onChange={e => set("currencies", e.target.value.toUpperCase())} /><p className="text-xs text-muted-foreground">Comma-separated codes. Foreign-currency lines ask for an exchange rate.</p></div>
                <div className="space-y-2"><Label>Branches or offices</Label><Input value={f.branches} onChange={e => set("branches", e.target.value)} /><p className="text-xs text-muted-foreground">Comma-separated. The first is the paying branch; Tally details can be added later.</p></div>
              </>
            )}
            {step === 1 && (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2"><Label>Your full name</Label><Input autoFocus value={f.admin_full_name} onChange={e => set("admin_full_name", e.target.value)} /></div>
                  <div className="space-y-2"><Label>Username</Label><Input value={f.admin_username} onChange={e => set("admin_username", e.target.value.toLowerCase())} placeholder="firstname.lastname" /></div>
                </div>
                <div className="space-y-2"><Label>Work email (for notifications)</Label><Input type="email" value={f.admin_email} onChange={e => set("admin_email", e.target.value)} /></div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2"><Label>Password</Label><Input type="password" autoComplete="new-password" value={f.admin_password} onChange={e => set("admin_password", e.target.value)} /></div>
                  <div className="space-y-2"><Label>Confirm password</Label><Input type="password" autoComplete="new-password" value={f.confirm} onChange={e => set("confirm", e.target.value)} /></div>
                </div>
                <p className="text-xs text-muted-foreground">At least 10 characters, with upper and lower case letters and a digit.</p>
              </>
            )}
            {step === 2 && (
              <>
                <div className="rounded-2xl border bg-muted/40 p-4 text-sm">
                  <div className="font-semibold">{f.org_name || "Your organization"}</div>
                  <div className="text-muted-foreground">{f.base_currency} · {f.branches}</div>
                  <div className="mt-2 text-muted-foreground">Administrator: {f.admin_full_name} ({f.admin_username})</div>
                </div>
                <label className="flex cursor-pointer items-start gap-3 rounded-2xl border p-4">
                  <Checkbox checked={f.load_sample_policy} onCheckedChange={v => set("load_sample_policy", !!v)} className="mt-0.5" />
                  <span>
                    <span className="block text-sm font-semibold">Start with the sample expense policy</span>
                    <span className="block text-xs text-muted-foreground">Monthly limits, once-in-24-months items and class-of-travel rules, in {f.base_currency}. You can edit or retire every rule later. Without it, only the expense types are created.</span>
                  </span>
                </label>
              </>
            )}
          </motion.div>
        </AnimatePresence>
        {error && <Alert variant="destructive" className="mt-4"><AlertDescription>{error}</AlertDescription></Alert>}
        <div className="mt-8 flex justify-between">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep(s => s - 1)}>Back</Button>
          {step < 2 ? (
            <Button onClick={() => { setError(""); setStep(s => s + 1) }} disabled={step === 0 ? !f.org_name.trim() : !(f.admin_full_name && f.admin_username && f.admin_password)}>
              Continue <ArrowRight />
            </Button>
          ) : (
            <Button onClick={finish} disabled={busy}>{busy ? <Loader2 className="animate-spin" /> : <>Create organization <Sparkles /></>}</Button>
          )}
        </div>
      </motion.div>
    </div>
  )
}
