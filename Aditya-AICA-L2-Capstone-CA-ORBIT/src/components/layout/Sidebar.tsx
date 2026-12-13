"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import clsx from "clsx";

type NavItem = { label: string; href?: string; icon: string; soon?: boolean };
type NavGroup = { section: string; items: NavItem[] };

const NAV: NavGroup[] = [
  { section: "", items: [{ label: "Dashboard", href: "/dashboard", icon: "🏠" }] },
  {
    section: "Clients",
    items: [{ label: "All Clients", href: "/clients", icon: "👥" }],
  },
  {
    section: "Compliance",
    items: [{ label: "Pipeline", href: "/compliance", icon: "📋" }],
  },
  {
    section: "AI Review",
    items: [
      { label: "Document Analyzer", icon: "🤖", soon: true },
      { label: "GST Filing Review", href: "/gst-review", icon: "🤖" },
      { label: "ITR Filing Review", href: "/itr-review", icon: "🤖" },
    ],
  },
  {
    section: "Work",
    items: [
      { label: "Tasks", href: "/tasks", icon: "✅" },
      { label: "Documents", href: "/documents", icon: "📁" },
      { label: "Calendar", href: "/calendar", icon: "📅" },
    ],
  },
  {
    section: "Firm",
    items: [
      { label: "Notices", icon: "⚠️", soon: true },
      { label: "Team", icon: "👨‍💼", soon: true },
      { label: "Billing", icon: "💰", soon: true },
      { label: "Knowledge Centre", icon: "📚", soon: true },
      { label: "Reports", icon: "📊", soon: true },
    ],
  },
  { section: "", items: [{ label: "Settings", href: "/settings", icon: "⚙️" }] },
];

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);

  return (
    <aside
      className={clsx(
        "flex h-screen shrink-0 flex-col border-r border-navy-800 bg-navy-950 text-slate-300 transition-all",
        collapsed ? "w-16" : "w-64"
      )}
    >
      <div className="flex items-center gap-2 border-b border-navy-800 px-4 py-4">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-gold-500 text-sm font-bold text-navy-950">
          CO
        </div>
        {!collapsed && <span className="text-sm font-semibold text-white">CA ORBIT</span>}
      </div>

      <nav className="flex-1 overflow-y-auto px-2 py-3">
        {NAV.map((group, gi) => (
          <div key={gi} className="mb-4">
            {group.section && !collapsed && (
              <p className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {group.section}
              </p>
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active = item.href && pathname.startsWith(item.href);
                const base = "flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition";
                if (item.soon || !item.href) {
                  return (
                    <div
                      key={item.label}
                      className={clsx(base, "cursor-not-allowed text-slate-600")}
                      title="Coming in Phase 2/3"
                    >
                      <span>{item.icon}</span>
                      {!collapsed && (
                        <span className="flex-1 truncate">
                          {item.label}
                          <span className="ml-1.5 text-[10px] text-slate-600">Soon</span>
                        </span>
                      )}
                    </div>
                  );
                }
                return (
                  <Link
                    key={item.label}
                    href={item.href}
                    className={clsx(
                      base,
                      active ? "bg-navy-800 text-white" : "text-slate-300 hover:bg-navy-900 hover:text-white"
                    )}
                  >
                    <span>{item.icon}</span>
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <button
        onClick={() => setCollapsed((c) => !c)}
        className="border-t border-navy-800 px-4 py-3 text-left text-xs text-slate-500 hover:text-slate-300"
      >
        {collapsed ? "»" : "« Collapse"}
      </button>
    </aside>
  );
}
