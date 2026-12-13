"use client";

import { useActionState } from "react";
import { login, type LoginState } from "@/app/actions/auth";

export default function LoginPage() {
  const [state, formAction, pending] = useActionState<LoginState, FormData>(login, undefined);

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-lg bg-gold-500 text-navy-950 font-bold text-xl">
            CO
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">CA ORBIT</h1>
          <p className="mt-1 text-sm text-slate-400">
            AI-Powered CA Practice &amp; Compliance Platform
          </p>
        </div>

        <form action={formAction} className="rounded-xl border border-navy-700 bg-navy-900 p-6 shadow-xl">
          <div className="space-y-4">
            <div>
              <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-slate-300">
                Email
              </label>
              <input
                id="email"
                name="email"
                type="email"
                required
                autoComplete="email"
                className="w-full rounded-md border border-navy-600 bg-navy-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-gold-400 focus:outline-none focus:ring-1 focus:ring-gold-400"
                placeholder="you@firm.com"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-slate-300">
                Password
              </label>
              <input
                id="password"
                name="password"
                type="password"
                required
                autoComplete="current-password"
                className="w-full rounded-md border border-navy-600 bg-navy-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-gold-400 focus:outline-none focus:ring-1 focus:ring-gold-400"
                placeholder="••••••••"
              />
            </div>

            <div className="flex items-center justify-between text-sm">
              <label className="flex items-center gap-2 text-slate-400">
                <input type="checkbox" name="remember" className="rounded border-navy-600 bg-navy-800" />
                Remember me
              </label>
              <a href="#" className="text-gold-400 hover:text-gold-500">
                Forgot password?
              </a>
            </div>

            {state?.error && (
              <p className="rounded-md bg-red-950/50 px-3 py-2 text-sm text-red-300">{state.error}</p>
            )}

            <button
              type="submit"
              disabled={pending}
              className="w-full rounded-md bg-gold-500 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-gold-400 disabled:opacity-60"
            >
              {pending ? "Signing in…" : "Sign In"}
            </button>
          </div>
        </form>

        <p className="mt-6 text-center text-xs text-slate-500">
          Demo environment — fictional firm and client data only.
        </p>
      </div>
    </div>
  );
}
