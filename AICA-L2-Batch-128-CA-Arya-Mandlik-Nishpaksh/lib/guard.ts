import "server-only";
import { notFound } from "next/navigation";
import { canOpen, findItem, menuFor, type NavItem } from "@/lib/rules/navigation";
import type { Person } from "@/lib/rules/roles";
import { getSettings, requirePerson } from "@/lib/session";

/**
 * Server-side page guard: signed in, and the page is in this person's own menu.
 * Anything else is a 404, so a hidden link is never the only protection.
 */
export async function guardPage(path: string): Promise<{ person: Person; item: NavItem }> {
  const [person, { riskPartnerLabel }] = await Promise.all([requirePerson(), getSettings()]);
  const item = findItem(menuFor(person, riskPartnerLabel), path);
  if (!item || !canOpen(person, path)) notFound();
  return { person, item };
}
