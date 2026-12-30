import { Link, useNavigate } from "@tanstack/react-router";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode, type TouchEvent } from "react";

import type { NavItem } from "@/components/app/AppNav";
import { Logo } from "@/components/app/ui";
import { cn } from "@/lib/utils";

export type NavGroup = { heading?: string; items: NavItem[] };

const COLLAPSE_KEY = "sk_side_collapsed";
const SWIPE_MIN = 70;

function readCollapsed(): boolean {
  return typeof localStorage !== "undefined" && localStorage.getItem(COLLAPSE_KEY) === "1";
}

/** True when the touch started inside something that scrolls sideways or takes input, where a swipe means something else. */
function swipeBlocked(target: EventTarget | null): boolean {
  let el = target instanceof HTMLElement ? target : null;
  while (el) {
    if (el.matches("input, textarea, select, [data-no-swipe], [role='dialog']")) return true;
    if (el.scrollWidth > el.clientWidth + 4 && ["auto", "scroll"].includes(getComputedStyle(el).overflowX)) return true;
    el = el.parentElement;
  }
  return false;
}

function SideLink({ item, wide }: { item: NavItem; wide: boolean }) {
  const Icon = item.icon;
  return (
    <Link
      to={item.to}
      aria-current={item.active ? "page" : undefined}
      className={cn(
        "press relative flex min-h-14 w-full flex-col items-center justify-center gap-0.5 rounded-xl px-1 text-[11px] font-semibold",
        wide && "lg:min-h-11 lg:flex-row lg:justify-start lg:gap-3 lg:px-3 lg:text-base",
        item.active ? "bg-[#C9A227] text-[#0E1F5C] shadow-md" : "text-[#DCE4FA] hover:bg-white/10 hover:text-white",
      )}
    >
      <Icon className="h-5 w-5 shrink-0" aria-hidden />
      <span className="max-w-full truncate">{item.label}</span>
      {item.badge ? (
        <span className={cn("absolute right-1 top-1 rounded-full bg-gold px-1.5 text-[10px] font-bold leading-4 text-gold-foreground", wide && "lg:static lg:ml-auto lg:text-xs")}>new</span>
      ) : null}
    </Link>
  );
}

function StripLink({ item }: { item: NavItem }) {
  const Icon = item.icon;
  return (
    <Link
      to={item.to}
      aria-current={item.active ? "page" : undefined}
      className={cn(
        "press relative flex min-h-14 min-w-[4.75rem] shrink-0 snap-center flex-col items-center justify-center gap-0.5 px-2 text-[12px] font-semibold",
        item.active ? "text-white" : "text-[#DCE4FA]/80",
      )}
    >
      <span className={cn("relative grid h-8 w-14 place-items-center rounded-full", item.active && "bg-[#C9A227] text-[#0E1F5C] shadow-sm")}>
        <Icon className="h-5 w-5" aria-hidden />
        {item.badge ? <span className="absolute -right-1 -top-1 rounded-full bg-gold px-1.5 text-[10px] font-bold leading-4 text-gold-foreground">new</span> : null}
      </span>
      <span className="whitespace-nowrap">{item.label}</span>
    </Link>
  );
}

/**
 * Organiser and host layout. From tablet width up, a left sidebar lists every section. On phones, a strip
 * of all sections slides sideways along the bottom, and the main pages can be swiped between.
 */
export function OrganiserShell({
  home,
  title,
  subtitle,
  groups,
  swipePaths,
  currentPath,
  right,
  pageKey,
  children,
}: {
  home: NavItem["to"];
  title: string;
  subtitle?: string;
  groups: NavGroup[];
  /** Pages that can be swiped between on a phone, in order. */
  swipePaths: NavItem["to"][];
  currentPath: string;
  right?: ReactNode;
  pageKey: string;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const strip = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; y: number; ok: boolean } | null>(null);
  const wide = !collapsed;

  useEffect(() => {
    strip.current?.querySelector("[aria-current='page']")?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [pageKey]);

  const toggle = () => {
    const next = !collapsed;
    setCollapsed(next);
    localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
  };

  const swipeIndex = swipePaths.findIndex((to) => to === currentPath);
  const onTouchStart = (e: TouchEvent) => {
    const t = e.touches[0];
    start.current = t && swipeIndex >= 0 ? { x: t.clientX, y: t.clientY, ok: !swipeBlocked(e.target) } : null;
  };
  const onTouchEnd = (e: TouchEvent) => {
    const from = start.current;
    const t = e.changedTouches[0];
    start.current = null;
    if (!from?.ok || !t || window.getSelection()?.toString()) return;
    const dx = t.clientX - from.x;
    const dy = t.clientY - from.y;
    if (Math.abs(dx) < SWIPE_MIN || Math.abs(dx) < Math.abs(dy) * 2) return;
    const target = swipePaths[swipeIndex + (dx < 0 ? 1 : -1)];
    if (target) void navigate({ to: target });
  };

  const items = groups.flatMap((g) => g.items);
  return (
    <div className="min-h-dvh bg-background">
      <header className="sticky top-0 z-40 border-b-2 border-[#C9A227] bg-gradient-to-r from-[#0E1F5C] to-[#1A3A8F] pt-[env(safe-area-inset-top)] text-white">
        <div className="flex h-16 items-center gap-3 px-4 md:px-6">
          <Link to={home} className="flex min-w-0 items-center gap-3 rounded-full pr-2">
            <Logo kind="roundel" priority className="h-11 w-11 shrink-0" />
            <span className="min-w-0">
              <span className="block truncate font-display text-lg font-semibold leading-tight text-white">{title}</span>
              {subtitle ? <span className="block truncate text-sm leading-tight text-[#DCE4FA]">{subtitle}</span> : null}
            </span>
          </Link>
          <div className="ml-auto flex shrink-0 items-center gap-2">{right}</div>
        </div>
      </header>

      <nav
        aria-label="Main"
        className={cn(
          "fixed bottom-0 left-0 top-16 z-30 hidden w-24 flex-col gap-1 overflow-y-auto border-r border-[#C9A227]/40 bg-gradient-to-b from-[#1A3A8F] to-[#0E1F5C] px-2 py-4 md:flex",
          wide && "lg:w-64",
        )}
      >
        {groups.map((g) => (
          <div key={g.heading ?? "main"} className="space-y-1">
            {g.heading ? (
              <p className={cn("hidden px-3 pb-1 pt-3 text-xs font-bold uppercase tracking-wide text-[#C9A227]", wide && "lg:block")}>{g.heading}</p>
            ) : null}
            {g.items.map((item) => (
              <SideLink key={item.label} item={item} wide={wide} />
            ))}
          </div>
        ))}
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? "Expand the menu" : "Shrink the menu"}
          className="press mt-auto hidden min-h-11 items-center justify-center gap-2 rounded-xl text-sm font-semibold text-[#DCE4FA] hover:bg-white/10 lg:flex"
        >
          {collapsed ? <PanelLeftOpen className="h-5 w-5" aria-hidden /> : <PanelLeftClose className="h-5 w-5" aria-hidden />}
          {collapsed ? null : "Shrink menu"}
        </button>
      </nav>

      <main className={cn("w-full max-w-[1500px] px-4 pb-28 pt-6 md:pb-14 md:pl-28 md:pr-8", wide ? "lg:pl-72" : "lg:pl-28")} onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
        <div key={pageKey} className="page-in">
          {children}
        </div>
      </main>

      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 border-t border-[#C9A227]/50 bg-gradient-to-b from-[#1A3A8F] to-[#0E1F5C] pb-[env(safe-area-inset-bottom)] md:hidden">
        <div ref={strip} data-no-swipe className="flex snap-x overflow-x-auto px-1 [scrollbar-width:none]">
          {items.map((item) => (
            <StripLink key={item.label} item={item} />
          ))}
        </div>
      </nav>
    </div>
  );
}