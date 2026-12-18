import { useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ErrorNote } from '../components/Feedback.jsx';
import {
  AssetsIcon, BrandMark, CheckCircleIcon, ClockIcon, EyeIcon,
  EyeOffIcon, ImportIcon, LockIcon, RepairsIcon, ShieldIcon, UserIcon,
} from '../components/Icons.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { ROLES } from '../lib/format.js';

const LIFECYCLE_STEPS = [
  { step: '01', title: 'Procure & Auto-Tag', desc: 'Immutable IDs like LAP-0001 with purchase & warranty records.' },
  { step: '02', title: 'Issue & Transfer', desc: 'DB-enforced single custodian at any point in time.' },
  { step: '03', title: 'Service & Move', desc: 'Log repairs, vendor costs, and physical site movements.' },
  { step: '04', title: 'Audit & Retire', desc: 'Tamper-proof change trail and end-of-life archival.' },
];

const HIGHLIGHTS = [
  { Icon: AssetsIcon, title: 'Custom Type Schemas', desc: 'Define RAM, CPU, OS, or custom attributes per hardware category.' },
  { Icon: ClockIcon, title: 'Warranty & Repair Radar', desc: 'Spot 30/60/90-day warranty expiries and open repairs live.' },
  { Icon: ImportIcon, title: 'Atomic CSV Import & Export', desc: 'Preview bulk uploads against DB constraints before committing.' },
  { Icon: RepairsIcon, title: 'Total Cost of Ownership', desc: 'Roll up purchase price, tax, and maintenance spend per asset.' },
  { Icon: ShieldIcon, title: 'Immutable Audit Trail', desc: 'Every INSERT, UPDATE, and DELETE is trigger-logged with actor ID.' },
  { Icon: LockIcon, title: 'Supabase Zero-Trust Vault', desc: 'Strict RLS isolation, RBAC checks, and 60s signed file URLs.' },
];

const ROLE_NOTES = {
  admin: 'Full access to assets, users, settings & audit log',
  it_staff: 'Manage assets, custody, repairs, people & vendors',
  viewer: 'Read-only visibility and CSV exports',
};

export default function Login() {
  const session = useAuth();
  const { state } = useLocation();
  const [values, setValues] = useState({ email: '', password: '' });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (session.user || session.error) return <Navigate to={state?.from ?? '/'} replace />;

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await session.auth.signIn(values.email.trim(), values.password);
    } catch (problem) {
      setError(problem);
      setBusy(false);
    }
  }

  return (
    <main className="min-h-dvh text-zinc-900">
      <div className="border-b border-zinc-800 bg-zinc-950 text-zinc-100">
        <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <BrandMark className="size-8 shadow-sm" />
            <div>
              <span className="block text-sm font-semibold tracking-tight text-white">IT Asset Inventory</span>
              <span className="block text-[10px] font-medium tracking-wider text-orange-400 uppercase">Enterprise Hardware Lifecycle &amp; Audit</span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-300">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900 px-2.5 py-0.5">
              <ShieldIcon className="size-3.5 text-emerald-400" />
              Supabase Auth &amp; RLS Protected
            </span>
            <span className="hidden items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900 px-2.5 py-0.5 sm:inline-flex">
              <UserIcon className="size-3.5 text-orange-400" />
              Role-Based Access Control
            </span>
          </div>
        </div>
      </div>

      <div className="mx-auto grid max-w-[1360px] grid-cols-1 items-start gap-6 px-4 py-5 sm:px-6 lg:grid-cols-[1.35fr_0.9fr] lg:py-8">
        <section className="animate-page grid gap-4" aria-label="About the platform">
          <div className="panel overflow-hidden border-zinc-800 bg-gradient-to-br from-zinc-950 via-neutral-900 to-zinc-900 p-5 text-zinc-100 sm:p-6">
            <p className="inline-flex items-center gap-1.5 rounded-full border border-orange-500/35 bg-orange-950/50 px-2.5 py-0.5 text-[11px] font-medium text-orange-300">
              Single Source of Truth for IT Operations
            </p>
            <h1 className="mt-3 text-xl font-bold tracking-tight text-white sm:text-2xl">
              Track every IT asset from purchase to retirement—with complete accountability.
            </h1>
            <p className="mt-2 max-w-2xl text-[13px] leading-relaxed text-zinc-300">
              Centralize hardware inventory, employee custody, repair spend, warranty renewals, and compliance documentation in one auditable workspace.
            </p>

            <div className="mt-4 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
              {LIFECYCLE_STEPS.map((item) => (
                <div key={item.step}
                  className="group rounded-lg border border-zinc-800 bg-zinc-900/75 p-3 transition-all duration-200 hover:-translate-y-0.5 hover:border-orange-600/60 hover:bg-zinc-900">
                  <span className="font-mono text-[11px] font-semibold text-orange-400">{item.step}</span>
                  <h2 className="mt-0.5 text-[13px] font-semibold text-white">{item.title}</h2>
                  <p className="mt-1 text-[11px] leading-snug text-zinc-400">{item.desc}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="panel overflow-hidden">
            <div className="section-head">
              <h2 className="text-sm font-semibold text-zinc-950">Platform Capabilities</h2>
              <span className="text-[11px] text-zinc-500">PostgreSQL + Express + React</span>
            </div>
            <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
              {HIGHLIGHTS.map(({ Icon, title, desc }) => (
                <div key={title} className="group rounded-md border border-zinc-300/90 bg-white p-3 transition-all duration-150 hover:-translate-y-0.5 hover:border-zinc-400 hover:shadow-xs">
                  <div className="flex items-center gap-2">
                    <div className="grid size-7 shrink-0 place-items-center rounded-md bg-orange-50 text-orange-800 transition-colors group-hover:bg-zinc-900 group-hover:text-white">
                      <Icon className="size-3.5" />
                    </div>
                    <h3 className="text-[13px] font-semibold text-zinc-950">{title}</h3>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-600">{desc}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="panel flex flex-wrap items-center justify-between gap-3 bg-zinc-50/80 px-4 py-2.5">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-700">
              <CheckCircleIcon className="size-4 text-emerald-700" />
              <span>3-Tier Governance: <strong className="text-zinc-950">Admin</strong> · <strong className="text-zinc-950">IT Staff</strong> · <strong className="text-zinc-950">Viewer</strong></span>
            </div>
            <span className="font-mono text-[11px] text-zinc-500">Asset Tag Format: LAP-0001 · MON-0012</span>
          </div>
        </section>

        <section className="animate-page lg:sticky lg:top-6" aria-label="Sign in">
          <div className="panel border-t-4 border-t-zinc-900 p-5 shadow-md sm:p-6">
            {session.auth.demo ? (
              <>
                <span className="inline-flex items-center rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-[11px] font-medium text-orange-900">
                  Local Demo Mode
                </span>
                <h2 className="mt-2.5 text-lg font-bold text-zinc-950">Choose a role to explore</h2>
                <p className="mt-1 text-xs text-zinc-600">
                  Explore the live application with fictional in-memory data. Changes reset when the server stops.
                </p>
                <div className="mt-4 grid gap-2">
                  {Object.entries(ROLES).map(([role, label]) => (
                    <button key={role} onClick={() => session.auth.signIn(role)}
                      className="group flex flex-col items-start rounded-lg border border-zinc-300 bg-white px-3.5 py-2.5 text-left transition-all duration-150 hover:-translate-y-0.5 hover:border-zinc-900 hover:bg-zinc-50 hover:shadow-xs">
                      <span className="flex w-full items-center justify-between text-[13px] font-semibold text-zinc-950">
                        <span>Enter as {label}</span>
                        <span className="text-xs font-medium text-orange-800 opacity-0 transition-opacity group-hover:opacity-100">Launch →</span>
                      </span>
                      <span className="mt-0.5 text-[11px] text-zinc-500">{ROLE_NOTES[role]}</span>
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <>
                <span className="inline-flex items-center rounded-full border border-zinc-300 bg-zinc-100 px-2.5 py-0.5 text-[11px] font-medium text-zinc-700">
                  Authorized Access Only
                </span>
                <h2 className="mt-2.5 text-lg font-bold text-zinc-950">Sign in to your workspace</h2>
                <p className="mt-1 text-xs text-zinc-600">Enter the credentials issued by your IT Administrator.</p>

                <form onSubmit={submit} className="mt-5 grid gap-3.5">
                  <div>
                    <label htmlFor="login-email" className="mb-1 block text-xs font-medium text-zinc-800">
                      Work Email <span className="text-rose-600" aria-hidden="true">*</span>
                    </label>
                    <input id="login-email" type="email" required autoComplete="username" placeholder="name@company.com"
                      className="input" value={values.email} onChange={(e) => setValues((old) => ({ ...old, email: e.target.value }))} />
                  </div>

                  <div>
                    <label htmlFor="login-password" className="mb-1 block text-xs font-medium text-zinc-800">
                      Password <span className="text-rose-600" aria-hidden="true">*</span>
                    </label>
                    <div className="relative">
                      <input id="login-password" type={showPassword ? 'text' : 'password'} required autoComplete="current-password"
                        className="input pr-9" value={values.password} onChange={(e) => setValues((old) => ({ ...old, password: e.target.value }))} />
                      <button type="button" onClick={() => setShowPassword((s) => !s)}
                        aria-label={showPassword ? 'Hide password' : 'Show password'}
                        className="absolute inset-y-0 right-0 flex items-center px-2.5 text-zinc-400 transition-colors hover:text-zinc-800">
                        {showPassword ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
                      </button>
                    </div>
                  </div>

                  <ErrorNote error={error} />

                  <button className="btn btn-primary mt-0.5 w-full py-2" disabled={busy}>
                    {busy ? 'Signing in…' : 'Sign in'}
                  </button>

                  <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-[11px] leading-relaxed text-zinc-600">
                    <strong className="font-semibold text-zinc-800">Need an account or password reset?</strong> Public sign-up is disabled for security. Ask an Admin to send you a one-time invite or reset link from <em>Settings &gt; Users</em>.
                  </div>
                </form>
              </>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
