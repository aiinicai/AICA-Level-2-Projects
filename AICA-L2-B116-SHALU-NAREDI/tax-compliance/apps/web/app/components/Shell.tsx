"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { logout } from "@/lib/api";

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const navigation = [
    { href: "/", label: "Home" },
    { href: "/clients", label: "Clients" },
    { href: "/msme", label: "MSME 43B(h)" },
    { href: "/gst", label: "GST Matters" },
    { href: "/tds", label: "TDS / AIS Recon" },
    { href: "/settings", label: "Settings" },
  ];

  function handleSignOut() {
    logout();
    window.location.replace("/login");
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">TC</div>
          <div>
            <h2 className="brand-title">Tax Compliance</h2>
            <p className="brand-subtitle">India compliance workspace</p>
          </div>
        </div>
        <nav aria-label="Main navigation">
          {navigation.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              aria-current={pathname === href ? "page" : undefined}
            >
              {label}
            </Link>
          ))}
        </nav>
        <button className="sidebar-signout" type="button" onClick={handleSignOut}>
          Sign out
        </button>
        <p className="sidebar-footer">MSME · GST · TDS<br />Draft outputs need professional review.</p>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}