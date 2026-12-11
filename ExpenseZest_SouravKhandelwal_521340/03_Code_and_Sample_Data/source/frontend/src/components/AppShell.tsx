import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  BadgeCheck, BarChart3, Brain, Building2, ClipboardCheck, FileClock, FileSpreadsheet, History, KeyRound, LogOut,
  Mail, Menu, Moon, Receipt, ScrollText, Settings2, ShieldAlert, Sun, Tags, Trash2, Users, Wallet,
} from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { useState, type ReactNode } from "react"
import { NavLink, useLocation, useNavigate } from "react-router-dom"

import { Logo } from "@/components/Logo"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { api } from "@/lib/api"
import { hasRole, useSession } from "@/lib/session"
import { useColorMode } from "@/lib/theme"
import { cn } from "@/lib/utils"

type Item = { to: string; label: string; icon: typeof Receipt; badge?: number }

function useNav() {
  const { session } = useSession()
  const isAp = hasRole(session, "ap")
  const isAdmin = hasRole(session, "admin")
  const isMgr = !!session.user?.is_manager
  const approvals = useQuery({
    queryKey: ["approvals"], enabled: isMgr, refetchInterval: 60_000,
    queryFn: () => api.get<{ pending: unknown[] }>("/api/approvals"),
  })
  const apq = useQuery({
    queryKey: ["ap-queue"], enabled: isAp, refetchInterval: 60_000,
    queryFn: () => api.get<{ pending: unknown[]; ready: unknown[] }>("/api/ap/queue"),
  })
  const groups: { title: string; items: Item[] }[] = [
    { title: "Workspace", items: [{ to: "/", label: "My claims", icon: Receipt }] },
  ]
  const review: Item[] = []
  if (isMgr) review.push({ to: "/approvals", label: "Team approvals", icon: ClipboardCheck, badge: approvals.data?.pending.length })
  if (isAp) {
    review.push({ to: "/ap", label: "AP review", icon: BadgeCheck, badge: apq.data?.pending.length })
    review.push({ to: "/ap/exports", label: "Exports", icon: FileSpreadsheet, badge: apq.data?.ready.length })
  }
  if (isAp || isAdmin) {
    review.push({ to: "/insights", label: "Risk insights", icon: ShieldAlert })
    review.push({ to: "/dashboard", label: "Dashboard", icon: BarChart3 })
  }
  if (review.length) groups.push({ title: "Review", items: review })
  if (isAdmin)
    groups.push({
      title: "Administration",
      items: [
        { to: "/admin/organization", label: "Organization", icon: Settings2 },
        { to: "/admin/users", label: "People", icon: Users },
        { to: "/admin/branches", label: "Branches", icon: Building2 },
        { to: "/admin/types", label: "Expense types", icon: Tags },
        { to: "/admin/rules", label: "Policy rules", icon: ScrollText },
        { to: "/admin/history", label: "Prior claims", icon: History },
        { to: "/admin/ai", label: "AI models", icon: Brain },
        { to: "/admin/outbox", label: "Email outbox", icon: Mail },
        { to: "/admin/audit", label: "Audit log", icon: FileClock },
        { to: "/admin/retention", label: "Retention", icon: Trash2 },
      ],
    })
  return groups
}

function SideNav({ onNavigate }: { onNavigate?: () => void }) {
  const groups = useNav()
  const { session } = useSession()
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5">
        <Logo size="sm" />
      </div>
      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {groups.map(g => (
          <div key={g.title}>
            <div className="mb-2 px-3 text-[11px] font-semibold tracking-wider text-muted-foreground/80 uppercase">{g.title}</div>
            <div className="space-y-0.5">
              {g.items.map(it => (
                <NavLink
                  key={it.to}
                  to={it.to}
                  end={it.to === "/" || it.to === "/ap"}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                      isActive ? "text-primary" : "text-muted-foreground hover:bg-accent hover:text-foreground",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <motion.span layoutId="nav-active" className="absolute inset-0 rounded-lg bg-primary/10 ring-1 ring-primary/15"
                          transition={{ type: "spring", stiffness: 400, damping: 32 }} />
                      )}
                      <it.icon className="relative size-4" />
                      <span className="relative flex-1">{it.label}</span>
                      {!!it.badge && (
                        <span className="relative min-w-5 rounded-full bg-primary px-1.5 text-center text-[11px] leading-5 font-bold text-primary-foreground">
                          {it.badge}
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>
      <div className="m-3 rounded-xl border bg-gradient-to-br from-primary/8 to-transparent p-3 text-xs text-muted-foreground">
        <div className="flex items-center gap-2 font-semibold text-foreground">
          {session.org.has_logo ? <img src="/api/branding/logo" alt="" className="h-6 max-w-24 object-contain" /> : <Wallet className="size-4" />}
          <span className="truncate">{session.org.name}</span>
        </div>
        <div className="mt-1">Runs on this computer · AI is local</div>
      </div>
    </div>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { session } = useSession()
  const { mode, toggle } = useColorMode()
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const qc = useQueryClient()
  const loc = useLocation()
  const user = session.user!
  const initials = user.full_name.split(" ").map(p => p[0]).slice(0, 2).join("").toUpperCase()

  const signOut = async () => {
    await api.post("/api/logout")
    qc.clear()
    nav("/login")
    window.location.reload()
  }

  return (
    <div className="min-h-screen bg-background">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r bg-sidebar lg:block">
        <SideNav />
      </aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="left" className="w-72 p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SideNav onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur-xl sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu />
          </Button>
          <div className="lg:hidden"><Logo size="sm" /></div>
          <div className="hidden min-w-0 flex-1 truncate text-sm text-muted-foreground lg:block">
            <span className="font-semibold text-foreground">{session.org.short_name || session.org.name}</span>
            <span className="mx-2">·</span>Expense reimbursement
          </div>
          <div className="ml-auto flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={toggle} aria-label="Toggle dark mode">
              {mode === "dark" ? <Sun /> : <Moon />}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className="flex items-center gap-2 rounded-full p-1 pr-3 transition hover:bg-accent">
                  <Avatar className="size-8">
                    <AvatarFallback className="bg-gradient-to-br from-org-primary to-org-accent text-xs font-bold text-white">{initials}</AvatarFallback>
                  </Avatar>
                  <span className="hidden text-sm font-medium sm:block">{user.full_name}</span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel>
                  <div className="font-semibold">{user.full_name}</div>
                  <div className="text-xs font-normal text-muted-foreground">
                    {user.username} · {user.roles.join(", ")}
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => nav("/change-password")}><KeyRound /> Change password</DropdownMenuItem>
                <DropdownMenuItem onClick={signOut}><LogOut /> Sign out</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>
        <AnimatePresence mode="wait">
          <motion.main
            key={loc.pathname}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:py-8"
          >
            {children}
          </motion.main>
        </AnimatePresence>
      </div>
    </div>
  )
}
