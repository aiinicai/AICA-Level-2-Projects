import { guardPage } from "@/lib/guard";

/**
 * Clients & Engagements: one sidebar link, one page, two tabs (Arya, 13 Dec 2026).
 * Open to Admin, Partners and Managers (Managers view clients only). The list pages draw
 * the page header and tabs; detail pages have their own breadcrumbs (designs S12, S15).
 */
export default async function ClientsEngagementsLayout({ children }: { children: React.ReactNode }) {
  await guardPage("/clients");
  return <>{children}</>;
}
