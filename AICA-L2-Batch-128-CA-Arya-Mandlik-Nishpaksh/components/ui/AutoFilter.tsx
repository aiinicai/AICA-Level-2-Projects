"use client";

/** A GET filter form that applies itself when a select changes (search applies on Enter). */
export function AutoFilter({ children, className = "filters" }: { children: React.ReactNode; className?: string }) {
  return (
    <form method="get" className={className} role="search"
      onChange={(e) => { if ((e.target as HTMLElement).tagName === "SELECT") (e.currentTarget as HTMLFormElement).requestSubmit(); }}>
      {children}
    </form>
  );
}
