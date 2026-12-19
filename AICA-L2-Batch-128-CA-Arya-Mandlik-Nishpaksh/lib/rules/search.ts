/**
 * Global search (top bar). Pure helpers: what a search term looks like once cleaned, and where
 * each kind of result opens for this person. The database decides what each person may see.
 */
export type SearchKind = "person" | "client" | "prospect" | "engagement";
export interface SearchHit { kind: SearchKind; label: string; sub: string; href: string }

/**
 * A safe ILIKE pattern: trimmed, at most 60 characters, without the characters that would break a
 * PostgREST filter list (commas, brackets, quotes), and with %, _ and \ escaped. Null if too short.
 */
export function searchPattern(raw: string): string | null {
  const t = raw.replace(/[,()"'*]/g, " ").trim().replace(/\s+/g, " ").slice(0, 60);
  if (t.length < 2) return null;
  return `%${t.replace(/[\\%_]/g, (c) => `\\${c}`)}%`;
}

/** Where an engagement opens: the engagement page if the person's menu has it, else their workspace. */
export function engagementHref(code: string, canOpenEngagements: boolean): string {
  return canOpenEngagements ? `/engagements/${code}` : `/audit-workspace/${code}`;
}
