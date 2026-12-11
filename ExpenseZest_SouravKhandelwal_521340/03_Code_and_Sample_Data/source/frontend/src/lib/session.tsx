import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createContext, useContext, useEffect, type ReactNode } from "react"

import { api, onAuthError, setCsrf } from "./api"
import { setFormat } from "./format"
import { applyOrgTheme } from "./theme"
import type { Session } from "./types"

const Ctx = createContext<{ session: Session; refresh: () => Promise<unknown> } | null>(null)

export function SessionProvider({ children, fallback }: { children: ReactNode; fallback: ReactNode }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ["session"],
    queryFn: async () => {
      const s = await api.get<Session>("/api/session")
      setCsrf(s.csrf)
      setFormat(s.org.locale, s.org.base_currency)
      applyOrgTheme(s.org.theme)
      document.title = s.org.name && s.org.name !== "My Organization" ? `ExpenseZest · ${s.org.short_name || s.org.name}` : "ExpenseZest"
      return s
    },
    staleTime: 60_000,
  })
  useEffect(() => {
    const off = onAuthError(() => qc.invalidateQueries({ queryKey: ["session"] }))
    return () => { off() }
  }, [qc])
  if (!q.data) return <>{fallback}</>
  return <Ctx.Provider value={{ session: q.data, refresh: () => q.refetch() }}>{children}</Ctx.Provider>
}

export function useSession() {
  const v = useContext(Ctx)
  if (!v) throw new Error("useSession outside SessionProvider")
  return v
}

export const hasRole = (s: Session, role: string) => !!s.user?.roles.includes(role)
