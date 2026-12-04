import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { GoogleSheetPanel } from "@/components/GoogleSheetPanel";

type NavItem = { to: string; label: string; fkey: string; short: string };

function GearIcon({ className }: { className?: string }) {
  return (
    <svg className={className} width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path
        d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z"
        stroke="currentColor"
        strokeWidth="1.7"
      />
      <path
        d="M19.4 13.5c.04-.5.04-1 0-1.5l1.7-1.3a.6.6 0 0 0 .15-.76l-1.6-2.8a.6.6 0 0 0-.72-.27l-2 .8a5.7 5.7 0 0 0-1.3-.75l-.3-2.1a.6.6 0 0 0-.6-.5h-3.2a.6.6 0 0 0-.6.5l-.3 2.1c-.46.18-.9.43-1.3.75l-2-.8a.6.6 0 0 0-.72.27L3.75 9.94a.6.6 0 0 0 .15.76L5.6 12c-.04.5-.04 1 0 1.5l-1.7 1.3a.6.6 0 0 0-.15.76l1.6 2.8c.16.28.5.4.8.27l2-.8c.4.32.84.57 1.3.75l.3 2.1c.05.28.3.5.6.5h3.2c.3 0 .55-.22.6-.5l.3-2.1c.46-.18.9-.43 1.3-.75l2 .8c.3.13.64.01.8-.27l1.6-2.8a.6.6 0 0 0-.15-.76l-1.7-1.3Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Layout() {
  const { user, logout, canKot, canInvoice, canMenu, canGuests, canSheets, isAdmin } = useAuth();
  const navigate = useNavigate();
  const [sheetOpen, setSheetOpen] = useState(false);

  const nav = useMemo<NavItem[]>(() => {
    const items: NavItem[] = [];
    if (canKot) items.push({ to: "/kot", label: "KOT", fkey: "F4", short: "KOT" });
    if (canInvoice) {
      items.push({ to: "/invoice", label: "Invoice", fkey: "F5", short: "Invoice" });
      items.push({ to: "/advance", label: "Advance", fkey: "F6", short: "Adv" });
      items.push({ to: "/pending", label: "Pending", fkey: "F7", short: "Pend" });
    }
    if (canMenu) items.push({ to: "/menu", label: "Menu", fkey: "F8", short: "Menu" });
    if (canGuests) items.push({ to: "/guests", label: "Guests", fkey: "F9", short: "Guests" });
    return items;
  }, [canInvoice, canKot, canMenu, canGuests]);

  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
  });
  const station = (settingsQ.data?.["Station ID"] || "").trim();
  const biz =
    (settingsQ.data?.["Bill Title"] || settingsQ.data?.["Business Name"] || "").trim() ||
    "Food & Beverages";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "F4" && canKot) {
        e.preventDefault();
        navigate("/kot");
      } else if (e.key === "F5" && canInvoice) {
        e.preventDefault();
        navigate("/invoice");
      } else if (e.key === "F6" && canInvoice) {
        e.preventDefault();
        navigate("/advance");
      } else if (e.key === "F7" && canInvoice) {
        e.preventDefault();
        navigate("/pending");
      } else if (e.key === "F8" && canMenu) {
        e.preventDefault();
        navigate("/menu");
      } else if (e.key === "F9" && canGuests) {
        e.preventDefault();
        navigate("/guests");
      } else if (e.key === "F10" && isAdmin) {
        e.preventDefault();
        navigate("/settings");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate, canKot, canInvoice, canMenu, canGuests, isAdmin]);

  const statusBits = [
    canKot ? "F4 KOT" : null,
    canInvoice ? "F5 Invoice" : null,
    canInvoice ? "F6 Advance" : null,
    canInvoice ? "F7 Pending" : null,
    canMenu ? "F8 Menu" : null,
    canGuests ? "F9 Guests" : null,
    isAdmin ? "F10 Settings" : null,
  ].filter(Boolean);

  return (
    <div className="busy-app">
      <div className="busy-titlebar">
        <div className="flex items-baseline gap-3 min-w-0">
          <span className="brand-mark">Samlaun</span>
          <span className="brand-sub truncate">{biz}</span>
        </div>
        <span className="titlebar-meta shrink-0">
          {user?.username}
          {user?.role ? ` · ${user.role}` : ""}
          {station ? ` · Stn ${station}` : ""}
        </span>
      </div>

      <div className="busy-menubar">
        {nav.map((n) => (
          <NavLink key={n.to} to={n.to} className={({ isActive }) => cn(isActive && "active")}>
            <span className="fkey">{n.fkey}</span>
            {n.label}
          </NavLink>
        ))}

        <div className="menubar-end">
          {canSheets && (
            <button type="button" className="menu-item" onClick={() => setSheetOpen(true)}>
              Sheet
            </button>
          )}
          {isAdmin && (
            <NavLink
              to="/settings"
              className={({ isActive }) => cn("menu-item settings-link", isActive && "active")}
              title="Settings (F10)"
            >
              <GearIcon />
              <span>Settings</span>
            </NavLink>
          )}
          <button type="button" className="menu-item" onClick={logout}>
            Quit
          </button>
        </div>
      </div>

      <div className="busy-workspace">
        <main className="busy-main">
          <Outlet />
        </main>
      </div>

      <div className="busy-statusbar">{statusBits.join("  ·  ")}</div>

      <nav className="busy-mobile-nav">
        {nav.map((n) => (
          <NavLink key={n.to} to={n.to} className={({ isActive }) => cn(isActive && "active")}>
            {n.short}
          </NavLink>
        ))}
        {isAdmin && (
          <NavLink to="/settings" className={({ isActive }) => cn(isActive && "active")}>
            Set
          </NavLink>
        )}
        {canSheets && (
          <button type="button" className="mobile-quit" onClick={() => setSheetOpen(true)}>
            Sheet
          </button>
        )}
        <button type="button" className="mobile-quit" onClick={logout}>
          Quit
        </button>
      </nav>

      {canSheets && <GoogleSheetPanel open={sheetOpen} onClose={() => setSheetOpen(false)} />}
    </div>
  );
}
