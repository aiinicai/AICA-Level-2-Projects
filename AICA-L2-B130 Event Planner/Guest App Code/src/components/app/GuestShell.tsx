import { useLocation } from "@tanstack/react-router";
import { Bus, CalendarDays, Home, Menu, Search, WifiOff } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { GuestProvider, useGuest } from "@/lib/guest-store";

import { AnnouncementBanner } from "./AnnouncementBanner";
import { AppNav, type NavItem } from "./AppNav";
import { EmptyState } from "./ui";

function ShellInner({ children }: { children: ReactNode }) {
  const pathname = useLocation({ select: (l) => l.pathname });
  const { offline, failed, refresh, unreadTransport } = useGuest();
  const main = ["/", "/find", "/events", "/transport"];
  const items: NavItem[] = [
    { to: "/", label: "Home", icon: Home, active: pathname === "/" },
    { to: "/find", label: "Find", icon: Search, active: pathname === "/find" },
    { to: "/events", label: "Events", icon: CalendarDays, active: pathname === "/events" },
    {
      to: "/transport",
      label: "Transport",
      icon: Bus,
      active: pathname === "/transport",
      badge: unreadTransport > 0 && pathname !== "/transport",
    },
    { to: "/more", label: "More", icon: Menu, active: !main.includes(pathname) },
  ];
  return (
    <AppNav
      home="/"
      title="Sean & Karen"
      subtitle="21 December 2026"
      items={items}
      pageKey={pathname}
      right={
        offline ? (
          <span className="flex items-center gap-1.5 rounded-full bg-soft px-3 py-1.5 text-sm font-semibold text-foreground">
            <WifiOff className="h-4 w-4" aria-hidden />
            Saved copy
          </span>
        ) : null
      }
    >
      <AnnouncementBanner />
      {offline ? <p role="status" className="mb-5 rounded-xl border border-border bg-soft p-3 text-foreground">You are offline. Showing the last saved wedding details.</p> : null}
      {failed ? (
        <EmptyState icon={WifiOff} text="We could not load the wedding details. Check your signal and try again.">
          <Button onClick={refresh}>Try again</Button>
        </EmptyState>
      ) : (
        children
      )}
    </AppNav>
  );
}

/** Guest pages get the navigation chrome; the gate and organiser pages render bare. */
export function GuestShell({ bare, children }: { bare: boolean; children: ReactNode }) {
  return (
    <GuestProvider active={!bare}>
      {bare ? children : <ShellInner>{children}</ShellInner>}
    </GuestProvider>
  );
}
