import { useState, type CSSProperties, type ReactNode } from "react";
import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import { ChevronsLeft, ChevronsRight, Home, ListChecks, LogOut, Menu, Timer } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { visibleNav } from "./nav";
import { NotificationBell } from "./NotificationBell";
import { TimerBar } from "./TimerBar";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

function initials(name: string) {
  return name.replace(/^CA\s+/, "").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
}

export function AppShell({ children }: { children: ReactNode }) {
  const { profile, isManager, isPartner, roleLabel } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const path = useRouterState({ select: (s) => s.location.pathname });
  const navigate = useNavigate();
  const items = visibleNav(isManager, isPartner);
  const home = isManager ? "/cockpit" : "/my-day";
  const active = (to: string) => path === to || path.startsWith(to + "/");

  const signOut = async () => { await supabase.auth.signOut(); navigate({ to: "/login" }); };

  return (
    <div className="min-h-screen bg-background" style={{ "--rma-sidebar": collapsed ? "4.5rem" : "16rem" } as CSSProperties}>
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-(--rma-sidebar) flex-col bg-sidebar text-sidebar-foreground transition-[width] md:flex">
        <div className="flex h-16 items-center gap-2.5 px-4">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-saffron text-sm font-extrabold text-saffron-foreground">R</div>
          {!collapsed && <div className="min-w-0"><p className="truncate text-base font-extrabold leading-tight text-white">RMA MIS</p><p className="truncate text-[11px] text-white/65">Rajeev Mardia & Associates</p></div>}
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-3">
          {items.map((n, i) => (
            <div key={n.to}>
            {n.group && items[i - 1]?.group !== n.group && !collapsed && <p className="px-3 pb-1 pt-3 text-[10px] font-bold uppercase tracking-wider text-white/50">{n.group}</p>}
            <Link to={n.to} title={n.label}
              className={cn("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-white/80 hover:bg-sidebar-accent hover:text-white",
                active(n.to) && "bg-sidebar-accent text-white shadow-[inset_3px_0_0_var(--saffron)]")}>
              <n.icon className="size-[18px] shrink-0" />{!collapsed && <span className="truncate">{n.label}</span>}
            </Link>
            </div>
          ))}
        </nav>
        <button onClick={() => setCollapsed(!collapsed)} className="m-2 flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-white/70 hover:bg-sidebar-accent">
          {collapsed ? <ChevronsRight className="size-4" /> : <><ChevronsLeft className="size-4" /> Collapse</>}
        </button>
      </aside>

      <div className="md:pl-(--rma-sidebar)">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur md:h-16 md:px-8">
          <Link to={home} className="flex items-center gap-2 md:hidden">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand text-sm font-extrabold text-white">R</div>
            <span className="font-extrabold text-brand">RMA MIS</span>
          </Link>
          <div className="flex-1" />
          <NotificationBell />
          <DropdownMenu>
            <DropdownMenuTrigger className="flex items-center gap-2 rounded-lg p-1 pr-2 hover:bg-muted">
              <span className="flex size-8 items-center justify-center rounded-full bg-accent text-xs font-bold text-brand">{initials(profile?.full_name ?? "?")}</span>
              <span className="hidden text-left sm:block">
                <span className="block max-w-40 truncate text-sm font-semibold leading-tight">{profile?.full_name}</span>
                <span className="block text-[11px] text-muted-foreground">{profile?.designation}</span>
              </span>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuLabel>
                <p className="truncate">{profile?.full_name}</p>
                <p className="truncate text-xs font-normal text-muted-foreground">{profile?.email}</p>
                <span className="mt-2 inline-block rounded-full bg-saffron px-2 py-0.5 text-[11px] font-bold text-saffron-foreground">{roleLabel}</span>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={signOut}><LogOut className="mr-2 size-4" /> Sign out</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </header>
        <main className="mx-auto max-w-7xl px-4 pb-40 pt-6 md:px-8 md:pb-28">{children}</main>
      </div>

      <TimerBar />

      {/* Phone bottom bar */}
      <nav className="fixed inset-x-0 bottom-0 z-40 grid h-16 grid-cols-4 border-t bg-card md:hidden">
        {[
          { to: home, label: "Home", icon: Home },
          { to: "/tasks", label: "Tasks", icon: ListChecks },
          { to: "/timesheet", label: "Timer", icon: Timer },
        ].map((t) => (
          <Link key={t.label} to={t.to} className={cn("flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-slate-ink", active(t.to) && "text-brand")}>
            <t.icon className="size-5" />{t.label}
          </Link>
        ))}
        <button onClick={() => setMoreOpen(true)} className="flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-slate-ink">
          <Menu className="size-5" />More
        </button>
      </nav>
      <Sheet open={moreOpen} onOpenChange={setMoreOpen}>
        <SheetContent side="bottom" className="rounded-t-2xl pb-8">
          <SheetHeader><SheetTitle className="text-brand">All modules</SheetTitle></SheetHeader>
          <div className="grid grid-cols-3 gap-2 px-4">
            {items.map((n) => (
              <Link key={n.to} to={n.to} onClick={() => setMoreOpen(false)}
                className={cn("flex flex-col items-center gap-1.5 rounded-xl border p-3 text-center text-xs font-medium", active(n.to) && "border-brand bg-accent text-brand")}>
                <n.icon className="size-5 text-brand" />{n.label}
              </Link>
            ))}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
