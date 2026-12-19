"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LinkPending } from "@/components/ui/LinkPending";
import type { AdminTab } from "@/lib/rules/navigation";

/** Tab bar for a page with sections (design system .tabs style). */
export function SectionTabs({ tabs, label }: { tabs: AdminTab[]; label: string }) {
  const pathname = usePathname();
  return (
    <nav className="tabs" aria-label={label}>
      {tabs.map((t) => {
        const current = pathname === t.href || pathname.startsWith(t.href + "/");
        return (
          <Link key={t.href} href={t.href} prefetch aria-current={current ? "page" : undefined}>{t.label}<LinkPending /></Link>
        );
      })}
    </nav>
  );
}
