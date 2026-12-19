"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LinkPending } from "@/components/ui/LinkPending";
import { GlobalSearch } from "@/components/shell/GlobalSearch";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/icons";
import { signOut } from "@/app/login/actions";
import { isActive, type Menu, type NavItem } from "@/lib/rules/navigation";

export const SIDEBAR_COOKIE = "nk_sidebar";

export interface ShellPerson {
  name: string;
  email: string;
  initials: string;
  roleLabel: string;
  flags: string[];
  designation: string | null;
}

interface Props {
  menu: Menu;
  person: ShellPerson;
  firmLine: string;
  footerRight: string;
  disclaimer: string;
  fyLabel: string;
  initialCollapsed: boolean;
  children: React.ReactNode;
}

/** Top bar + collapsible navy sidebar + footer, as in every signed-in design screen. */
export function AppShell({ menu, person, firmLine, footerRight, disclaimer, fyLabel, initialCollapsed, children }: Props) {
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const pathname = usePathname();

  function toggle() {
    const next = !collapsed;
    setCollapsed(next);
    document.cookie = `${SIDEBAR_COOKIE}=${next ? "collapsed" : "expanded"}; path=/; max-age=31536000; samesite=lax`;
  }

  const navLink = (item: NavItem) => {
    const active = isActive(menu, item, pathname);
    return (
      <Link key={item.href + item.label} className={`nav${active ? " active" : ""}`} href={item.href} prefetch
        aria-current={active ? "page" : undefined} aria-label={collapsed ? item.label : undefined}>
        <Icon name={item.icon} />
        <span>{item.label}</span>
        {collapsed && <span className="tip" aria-hidden="true">{item.label}</span>}
        <LinkPending />
      </Link>
    );
  };

  return (
    <div className="app">
      <header className="topbar">
        <button className="iconbtn" type="button" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed} aria-controls="sidenav" onClick={toggle}>
          <Icon name="menu" size={20} />
        </button>
        <div className="brand">
          <span className="logo"><Icon name="scale" size={20} /></span>
          <div><div className="brand-name">Nishpaksh</div><div className="brand-firm">{firmLine}</div></div>
        </div>
        <GlobalSearch />
        <div className="tb-right">
          <span className="fy"><Icon name="calendar" size={14} />{fyLabel}</span>
          <UserMenu person={person} />
        </div>
      </header>
      <div className="app-body">
        <nav id="sidenav" className={`side${collapsed ? " collapsed" : ""}`} aria-label="Main navigation">
          {menu.groups.map((g, i) => (
            <div key={g.label} style={{ display: "contents" }}>
              {collapsed ? (i > 0 && <div className="sep" role="separator" />) : <div className="grp">{g.label}</div>}
              {g.items.map(navLink)}
            </div>
          ))}
          <div className="myarea">
            {!collapsed && <div className="grp">My area</div>}
            {menu.myArea.map(navLink)}
          </div>
          {menu.bottom && menu.bottom.length > 0 && (
            <div className="side-bottom">{menu.bottom.map(navLink)}</div>
          )}
        </nav>
        <main className="main">
          <div className="content">{children}</div>
          <footer className="footer"><span>{disclaimer}</span><span>{footerRight}</span></footer>
        </main>
      </div>
    </div>
  );
}

function UserMenu({ person }: { person: ShellPerson }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);

  return (
    <div className="um-wrap" ref={ref}>
      <button className="usermenu" type="button" aria-label={`Account menu for ${person.name}`} aria-expanded={open}
        onClick={() => setOpen((o) => !o)}>
        <span className="avatar">{person.initials}</span>
        <span>
          <span className="um-name" style={{ display: "block" }}>{person.name}</span>
          <span className="um-tags">
            <span className="role">{person.roleLabel}</span>
            {person.flags.map((f) => <span key={f} className="flag">{f}</span>)}
          </span>
        </span>
        <Icon name="chevron-down" size={16} />
      </button>
      {open && (
        <div className="um-pop" role="dialog" aria-label="Account">
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <span className="avatar lg">{person.initials}</span>
            <div className="grow">
              <div style={{ fontWeight: 600 }}>{person.name}</div>
              <div className="small muted" style={{ wordBreak: "break-all" }}>{person.email}</div>
              {person.designation && <div className="small muted">{person.designation}</div>}
            </div>
          </div>
          <form action={signOut} className="signout-form">
            <button className="btn btn-secondary btn-sm" type="submit"><Icon name="log-out" size={16} />Sign out</button>
          </form>
        </div>
      )}
    </div>
  );
}
