"use client";

import { useLinkStatus } from "next/link";

/**
 * Put inside a <Link>: while the page it opens is loading, a thin bar runs along the top of the
 * window, so every click answers at once. (Phase 6 replaced the full-page loading skeleton,
 * which in Next.js 15 could leave a click or a decision stuck on the old page.)
 */
export function LinkPending() {
  const { pending } = useLinkStatus();
  return pending ? <span className="link-pending" role="progressbar" aria-label="Loading" /> : null;
}
