import { Link, type LinkProps } from "@tanstack/react-router";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { Logo } from "./ui";

export type NavItem = {
  to: NonNullable<LinkProps["to"]>;
  label: string;
  icon: LucideIcon;
  active: boolean;
  badge?: boolean;
};

function NavLink({ item, layout }: { item: NavItem; layout: "bar" | "rail" | "top" }) {
  const Icon = item.icon;
  const stacked = layout !== "top";
  return (
    <Link
      to={item.to}
      aria-current={item.active ? "page" : undefined}
      className={cn(
        "press group relative flex items-center justify-center font-semibold",
        stacked ? "min-h-14 flex-col gap-0.5 px-1 text-[13px]" : "min-h-11 gap-2 rounded-full px-4",
        layout === "rail" && "w-full py-1",
        item.active ? "text-primary" : "text-muted-foreground hover:text-foreground",
        !stacked && item.active && "bg-primary text-primary-foreground hover:text-primary-foreground",
      )}
    >
      <span
        className={cn(
          "relative grid place-items-center transition-colors duration-200",
          stacked && "h-8 w-16 rounded-full",
          stacked && item.active && "bg-primary text-primary-foreground shadow-sm",
        )}
      >
        <Icon className="h-5 w-5" aria-hidden />
        {item.badge ? (
          <span className="absolute -right-1 -top-1 rounded-full bg-gold px-1.5 text-[11px] font-bold leading-4 text-gold-foreground">
            new
          </span>
        ) : null}
      </span>
      <span>{item.label}</span>
    </Link>
  );
}

/** Phone: bottom tab bar. Tablet: left rail. Desktop: menu in the top header. */
export function AppNav({
  home,
  title,
  subtitle,
  items,
  right,
  pageKey,
  children,
}: {
  home: NonNullable<LinkProps["to"]>;
  title: string;
  subtitle?: string;
  items: NavItem[];
  right?: ReactNode;
  pageKey: string;
  children: ReactNode;
}) {
  return (
    <div className="min-h-dvh bg-background md:pl-24 lg:pl-0">
      <header className="glass sticky top-0 z-40 border-b border-border/70 pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 md:px-8">
          <Link to={home} className="flex min-w-0 items-center gap-3 rounded-full pr-2">
            <Logo kind="roundel" priority className="h-11 w-11 shrink-0" />
            <span className="min-w-0">
              <span className="block truncate font-display text-lg font-semibold leading-tight text-foreground">
                {title}
              </span>
              {subtitle ? (
                <span className="block truncate text-sm leading-tight text-muted-foreground">
                  {subtitle}
                </span>
              ) : null}
            </span>
          </Link>
          <nav aria-label="Main" className="ml-auto hidden items-center gap-1 lg:flex">
            {items.map((item) => (
              <NavLink key={item.label} item={item} layout="top" />
            ))}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-2 lg:ml-2">{right}</div>
        </div>
      </header>

      <nav
        aria-label="Main"
        className="glass fixed bottom-0 left-0 top-0 z-30 hidden w-24 flex-col items-center gap-2 border-r border-border/70 px-2 pt-6 md:flex lg:hidden"
      >
        {items.map((item) => (
          <NavLink key={item.label} item={item} layout="rail" />
        ))}
      </nav>

      <main className="mx-auto w-full max-w-6xl px-4 pb-32 pt-6 md:px-8 md:pb-14">
        <div key={pageKey} className="page-in">
          {children}
        </div>
      </main>

      <nav
        aria-label="Main"
        className="glass fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-40 rounded-[2rem] border border-border/60 shadow-[0_18px_40px_-12px_rgba(12,29,90,0.45)] md:hidden"
      >
        <div className="mx-auto grid max-w-lg px-1" style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}>
          {items.map((item) => (
            <NavLink key={item.label} item={item} layout="bar" />
          ))}
        </div>
      </nav>
    </div>
  );
}
