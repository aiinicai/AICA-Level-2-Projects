import { createContext, useContext, useEffect, useState, type ReactNode } from "react"

export type OrgTheme = Record<"primary" | "accent" | "soft" | "neutral" | "success" | "danger" | "warning", string>

/** Apply the organization's colours (Admin > Organization) to the whole interface. */
export function applyOrgTheme(theme?: Partial<OrgTheme>) {
  if (!theme) return
  const root = document.documentElement
  for (const [k, v] of Object.entries(theme)) {
    if (v && /^#[0-9a-f]{6}$/i.test(v)) root.style.setProperty(`--org-${k}`, v)
  }
}

type Mode = "light" | "dark"
const Ctx = createContext<{ mode: Mode; toggle: () => void }>({ mode: "light", toggle: () => {} })

export function ColorModeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>(() => {
    const saved = localStorage.getItem("ez-mode")
    if (saved === "light" || saved === "dark") return saved
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light"
  })
  useEffect(() => {
    document.documentElement.classList.toggle("dark", mode === "dark")
    localStorage.setItem("ez-mode", mode)
  }, [mode])
  return <Ctx.Provider value={{ mode, toggle: () => setMode(m => (m === "dark" ? "light" : "dark")) }}>{children}</Ctx.Provider>
}

export const useColorMode = () => useContext(Ctx)
