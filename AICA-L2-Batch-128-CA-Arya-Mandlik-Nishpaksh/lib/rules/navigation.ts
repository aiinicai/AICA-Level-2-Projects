/**
 * Role-based navigation (DESIGN_BRIEF.md §5, as drawn in the frozen designs).
 *
 * One source of truth for: the sidebar menu each person sees, the page they land on
 * after signing in, and whether they may open a page at all. The server uses
 * `canOpen` to refuse pages outside a person's menu, so hiding a link is never the
 * only protection.
 */
import type { FirmRole, Person } from "./roles";

export type IconName =
  | "dashboard" | "home" | "users" | "clients" | "engagements" | "prospects" | "campaign"
  | "conflicts" | "questionnaires" | "reports" | "email" | "audit-log" | "settings"
  | "integrations" | "overrides" | "rotation" | "workspace" | "declarations" | "holdings" | "certificates";

export interface NavItem {
  label: string;
  href: string;
  icon: IconName;
  /** Phase of DEVELOPMENT_PLAN.md §9 that builds the page behind this link. */
  phase: number;
  /** Other paths that belong to this link (its tabs), e.g. /engagements for Clients & Engagements. */
  also?: string[];
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export interface Menu {
  groups: NavGroup[];
  myArea: NavItem[];
  /** Links pinned to the very bottom of the sidebar (the Admin's Settings). */
  bottom?: NavItem[];
}

const I = {
  dashboard: { label: "Dashboard", href: "/dashboard", icon: "dashboard", phase: 5 },
  home: { label: "Home", href: "/home", icon: "home", phase: 3 },
  users: { label: "Users & Roles", href: "/users", icon: "users", phase: 4 },
  // Clients and Engagements share one link and one page with two tabs (Arya, 13 Dec 2026). See sectionTabs.
  clientsEngagements: { label: "Clients & Engagements", href: "/clients", icon: "clients", phase: 2, also: ["/engagements"] },
  prospects: { label: "Prospects", href: "/prospects", icon: "prospects", phase: 2 },
  conflictRegister: { label: "Conflict Register", href: "/conflicts", icon: "conflicts", phase: 3 },
  conflictsMine: { label: "Conflicts awaiting me", href: "/conflicts/awaiting-me", icon: "conflicts", phase: 3 },
  approvals: { label: "Questionnaire Approvals", href: "/questionnaire-approvals", icon: "questionnaires", phase: 5 },
  overrides: { label: "Overrides", href: "/overrides", icon: "overrides", phase: 3 },
  reports: { label: "Reports", href: "/reports", icon: "reports", phase: 5 },
  // Arya, 13 Dec 2026 (Admin sidebar too dense): the Admin's four compliance pages are tabs of
  // one Compliance page, and the four administration pages are tabs of one Settings page,
  // pinned to the bottom of the sidebar. See COMPLIANCE_TABS and SETTINGS_TABS.
  // Links open the first tab directly: /compliance and /settings only redirect, which cost a second round trip.
  compliance: { label: "Compliance", href: "/compliance/annual-campaign", icon: "campaign", phase: 3, also: ["/compliance"] },
  settings: { label: "Settings", href: "/settings/general", icon: "settings", phase: 4, also: ["/settings"] },
  workspace: { label: "Audit Workspace", href: "/audit-workspace", icon: "workspace", phase: 3 },
  myDeclarations: { label: "My declarations", href: "/my/declarations", icon: "declarations", phase: 3 },
  myHoldings: { label: "My holdings", href: "/my/holdings", icon: "holdings", phase: 3 },
} satisfies Record<string, NavItem>;

/** Tabs of the Clients & Engagements page. Managers can only view clients (they cannot add them). */
export function clientEngagementTabs(role: FirmRole): AdminTab[] {
  return [
    { label: role === "manager" ? "Clients (view)" : "Clients", href: "/clients", phase: 2 },
    { label: "Engagements", href: "/engagements", phase: 2 },
  ];
}

export interface AdminTab {
  label: string;
  href: string;
  phase: number;
}

/** Tabs of the Admin's Compliance page (designs S22, S18, S23, S25). */
export const COMPLIANCE_TABS: AdminTab[] = [
  { label: "Annual Campaign", href: "/compliance/annual-campaign", phase: 4 },
  { label: "Conflict Register", href: "/compliance/conflicts", phase: 3 },
  { label: "Questionnaires", href: "/compliance/questionnaires", phase: 5 },
  { label: "Reports", href: "/compliance/reports", phase: 5 },
];

/** Tabs of the Admin's Settings page (designs S28, S26, S27, S29). General opens first. */
export const SETTINGS_TABS: AdminTab[] = [
  { label: "General", href: "/settings/general", phase: 4 },
  { label: "Email Log", href: "/settings/email-log", phase: 4 },
  { label: "Audit Log", href: "/settings/audit-log", phase: 5 },
  { label: "Integrations", href: "/settings/integrations", phase: 3 },
];

// "My certificates" was removed (Arya, 18 Dec 2026): My declarations already lists every
// declaration with its certificate download, so the two tabs showed the same thing.
const MY_AREA: NavItem[] = [I.myDeclarations, I.myHoldings];

type MenuPerson = Pick<Person, "firm_role" | "is_risk_partner">;

/** The sidebar menu for a person. `riskPartnerLabel` comes from Settings (renamable). */
export function menuFor(p: MenuPerson, riskPartnerLabel = "Risk Partner"): Menu {
  switch (p.firm_role) {
    case "admin":
      return {
        groups: [{ label: "Workspace", items: [I.dashboard, I.users, I.clientsEngagements, I.compliance] }],
        myArea: MY_AREA,
        bottom: [I.settings],
      };
    case "partner":
      if (p.is_risk_partner) {
        return {
          groups: [
            { label: "Workspace", items: [I.dashboard, I.clientsEngagements, I.prospects] },
            { label: riskPartnerLabel, items: [I.conflictRegister, I.approvals, I.overrides, I.reports] },
          ],
          myArea: MY_AREA,
        };
      }
      return {
        groups: [
          { label: "Workspace", items: [I.dashboard, I.clientsEngagements, I.prospects] },
          { label: "Independence", items: [I.conflictsMine, I.reports] },
        ],
        myArea: MY_AREA,
      };
    case "manager":
      return {
        groups: [{ label: "Workspace", items: [I.dashboard, I.clientsEngagements] }],
        myArea: MY_AREA,
      };
    case "staff":
      return {
        groups: [{ label: "Workspace", items: [I.home, I.workspace] }],
        myArea: MY_AREA,
      };
  }
}

/** Where a person lands after signing in: Staff go to Home, everyone else to their Dashboard. */
export function landingPath(role: FirmRole): "/home" | "/dashboard" {
  return role === "staff" ? "/home" : "/dashboard";
}

/** Every item in a menu, my-area included. */
export function allItems(menu: Menu): NavItem[] {
  return [...menu.groups.flatMap((g) => g.items), ...menu.myArea, ...(menu.bottom ?? [])];
}

/** The menu item that a path belongs to (longest matching prefix), or undefined. */
export function findItem(menu: Menu, path: string): NavItem | undefined {
  const clean = path.split("?")[0].replace(/\/+$/, "") || "/";
  const under = (base: string) => clean === base || clean.startsWith(base + "/");
  const matchLength = (i: NavItem) => Math.max(-1, ...[i.href, ...(i.also ?? [])].filter(under).map((b) => b.length));
  return allItems(menu)
    .filter((i) => matchLength(i) >= 0)
    .sort((a, b) => matchLength(b) - matchLength(a))[0];
}

/**
 * May this person open this page? True only for pages in their own menu.
 * (Later phases add record-level pages, e.g. an engagement a staff member works on,
 * with their own checks.)
 */
export function canOpen(p: MenuPerson, path: string): boolean {
  return findItem(menuFor(p), path) !== undefined;
}

/** Is this nav item the current page? Exact match, or a sub-page of it, but not of a longer sibling. */
export function isActive(menu: Menu, item: NavItem, path: string): boolean {
  return findItem(menu, path)?.href === item.href;
}
