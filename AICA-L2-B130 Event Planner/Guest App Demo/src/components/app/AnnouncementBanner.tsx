import { Link, useLocation } from "@tanstack/react-router";
import { ChevronRight, Megaphone, X } from "lucide-react";

import { useGuest } from "@/lib/guest-store";
import { KEYS, useLocal, writeLocal } from "@/lib/local-store";
import { stripMarkup } from "@/lib/richtext";

import { useNowMs } from "./Countdown";

/** A new announcement stays up as a banner for this long, unless the guest closes it. */
const FRESH_MS = 12 * 60 * 60 * 1000;

/**
 * Shows the newest organiser announcement across the top of every guest page, so a message like
 * "Dinner is ready" is seen straight away. Closing it remembers which message was closed, so the
 * next announcement shows again. The Updates page always keeps the full list.
 */
export function AnnouncementBanner() {
  const { data } = useGuest();
  const now = useNowMs(60_000);
  const pathname = useLocation({ select: (l) => l.pathname });
  const closedId = useLocal(KEYS.bannerClosed);
  const latest = data?.announcements[0];

  if (!latest || now === null || pathname === "/updates" || pathname === "/") return null;
  if (latest.id === closedId) return null;
  const age = now - new Date(latest.created_at).getTime();
  if (!(age >= -60_000 && age < FRESH_MS)) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="mb-5 flex items-center gap-2 rounded-2xl border border-gold/60 bg-soft p-2 pl-3 shadow-sm"
    >
      <Link to="/updates" className="press flex min-h-14 min-w-0 flex-1 items-center gap-3 rounded-xl">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-gold text-gold-foreground">
          <Megaphone className="h-5 w-5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold uppercase tracking-wider text-gold-ink">New message</span>
          <span className="line-clamp-2 block font-semibold text-foreground">{stripMarkup(latest.title || latest.body)}</span>
        </span>
        <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
      <button
        type="button"
        className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-card"
        aria-label="Close this message"
        onClick={() => writeLocal(KEYS.bannerClosed, latest.id)}
      >
        <X className="h-5 w-5" aria-hidden />
      </button>
    </div>
  );
}
