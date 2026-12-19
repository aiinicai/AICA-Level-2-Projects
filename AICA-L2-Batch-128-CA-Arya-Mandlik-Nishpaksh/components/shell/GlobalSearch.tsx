"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon, type IconName } from "@/components/icons";
import { searchAction } from "@/app/(app)/search-action";
import type { SearchHit, SearchKind } from "@/lib/rules/search";

const ICON: Record<SearchKind, IconName> = { person: "users", client: "clients", prospect: "prospects", engagement: "engagements" };

/** Top-bar search: type two letters or more, pick a result with the mouse or the arrow keys and Enter. */
export function GlobalSearch() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  const box = useRef<HTMLDivElement>(null);
  const seq = useRef(0);

  useEffect(() => {
    if (q.trim().length < 2) { setHits(null); return; }
    const n = ++seq.current;
    const t = setTimeout(() => start(async () => {
      const r = await searchAction(q);
      if (n === seq.current) { setHits(r); setActive(0); }
    }), 200);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const go = (h: SearchHit) => { setOpen(false); setQ(""); setHits(null); router.push(h.href); };
  const show = open && q.trim().length >= 2;

  return (
    <div className="search" ref={box}>
      <label className="sr-only" htmlFor="gsearch">Global search</label>
      <Icon name="search" />
      <input id="gsearch" type="search" placeholder="Search people, clients, engagements…" autoComplete="off"
        role="combobox" aria-expanded={show} aria-controls="gsearch-list" aria-autocomplete="list"
        aria-activedescendant={show && hits?.length ? `gs-${active}` : undefined}
        value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "Escape") { setOpen(false); return; }
          if (!hits?.length) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => (a + 1) % hits.length); }
          if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => (a - 1 + hits.length) % hits.length); }
          if (e.key === "Enter") { e.preventDefault(); go(hits[active]); }
        }} />
      {show && (
        <ul id="gsearch-list" className="search-pop" role="listbox" aria-label="Search results">
          {hits === null || (pending && hits.length === 0) ? <li className="search-empty">Searching…</li>
            : hits.length === 0 ? <li className="search-empty">Nothing found for “{q.trim()}”.</li>
              : hits.map((h, i) => (
                <li key={h.href + i} id={`gs-${i}`} role="option" aria-selected={i === active}
                  className={i === active ? "on" : undefined} onMouseEnter={() => setActive(i)}
                  onMouseDown={(e) => { e.preventDefault(); go(h); }}>
                  <Icon name={ICON[h.kind]} size={16} />
                  <span className="grow"><span className="sl">{h.label}</span><span className="small muted">{h.sub}</span></span>
                </li>
              ))}
        </ul>
      )}
    </div>
  );
}
