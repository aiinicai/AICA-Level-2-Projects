"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

type Result = {
  clients: { id: string; name: string; pan: string | null; gstin: string | null }[];
  tasks: { id: string; title: string; client: { name: string } | null }[];
};

export function GlobalSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Result | null>(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults(null);
      setOpen(false);
      return;
    }
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
        if (res.ok) {
          setResults(await res.json());
          setOpen(true);
        }
      } catch {
        // Search is a convenience feature — fail silently rather than
        // breaking the page if the request doesn't come back.
      } finally {
        setLoading(false);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const hasResults = results && (results.clients.length > 0 || results.tasks.length > 0);

  return (
    <div ref={containerRef} className="relative w-80">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => query.trim().length >= 2 && setOpen(true)}
        placeholder="Search client, PAN, GSTIN, task, notice or document…"
        className="w-full rounded-md border border-(--color-border) bg-(--color-surface-alt) px-3 py-1.5 text-sm placeholder:text-(--color-text-soft) focus:border-navy-600 focus:outline-none"
      />

      {open && (
        <div className="absolute left-0 right-0 top-full z-30 mt-1 max-h-96 overflow-y-auto rounded-md border border-(--color-border) bg-(--color-surface) shadow-lg">
          {loading && <p className="px-3 py-2 text-xs text-(--color-text-soft)">Searching…</p>}

          {!loading && !hasResults && (
            <p className="px-3 py-2 text-xs text-(--color-text-soft)">No matches for &ldquo;{query}&rdquo;.</p>
          )}

          {!loading && results && results.clients.length > 0 && (
            <div>
              <p className="px-3 pt-2 text-[10px] font-semibold uppercase tracking-wide text-(--color-text-soft)">
                Clients
              </p>
              {results.clients.map((c) => (
                <Link
                  key={c.id}
                  href={`/clients/${c.id}`}
                  onClick={() => setOpen(false)}
                  className="block px-3 py-2 text-sm hover:bg-(--color-surface-alt)"
                >
                  <span className="font-medium text-(--color-text)">{c.name}</span>
                  {(c.pan || c.gstin) && (
                    <span className="ml-2 text-xs text-(--color-text-soft)">{c.pan ?? c.gstin}</span>
                  )}
                </Link>
              ))}
            </div>
          )}

          {!loading && results && results.tasks.length > 0 && (
            <div>
              <p className="px-3 pt-2 text-[10px] font-semibold uppercase tracking-wide text-(--color-text-soft)">
                Tasks
              </p>
              {results.tasks.map((t) => (
                <Link
                  key={t.id}
                  href="/tasks"
                  onClick={() => setOpen(false)}
                  className="block px-3 py-2 text-sm hover:bg-(--color-surface-alt)"
                >
                  <span className="font-medium text-(--color-text)">{t.title}</span>
                  {t.client && <span className="ml-2 text-xs text-(--color-text-soft)">{t.client.name}</span>}
                </Link>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
