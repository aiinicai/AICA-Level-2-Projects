/**
 * Phase 1: each role lands on the right dashboard and sees only its menu
 * (DESIGN_BRIEF.md §5, matching the frozen screens S03, S04, S04-risk, S05, S17-manager).
 */
import { describe, expect, it } from "vitest";
import { COMPLIANCE_TABS, SETTINGS_TABS, allItems, canOpen, clientEngagementTabs, findItem, landingPath, menuFor, type Menu } from "@/lib/rules/navigation";
import { firstName, flagLabels, initials } from "@/lib/rules/roles";

const admin = { firm_role: "admin", is_risk_partner: false } as const;
const partner = { firm_role: "partner", is_risk_partner: false } as const;
const riskPartner = { firm_role: "partner", is_risk_partner: true } as const;
const manager = { firm_role: "manager", is_risk_partner: false } as const;
const staff = { firm_role: "staff", is_risk_partner: false } as const;

const shape = (m: Menu) => m.groups.map((g) => [g.label, g.items.map((i) => i.label)]);
const MY_AREA = ["My declarations", "My holdings"];

describe("landing page after sign-in", () => {
  it.each([
    ["admin", "/dashboard"],
    ["partner", "/dashboard"],
    ["manager", "/dashboard"],
    ["staff", "/home"],
  ] as const)("%s lands on %s", (role, path) => {
    expect(landingPath(role)).toBe(path);
  });
});

describe("menus match the designs", () => {
  it("Admin (S03)", () => {
    expect(shape(menuFor(admin))).toEqual([
      ["Workspace", ["Dashboard", "Users & Roles", "Clients & Engagements", "Compliance"]],
    ]);
    expect(menuFor(admin).bottom?.map((i) => i.label)).toEqual(["Settings"]);
  });

  it("Partner (S04)", () => {
    expect(shape(menuFor(partner))).toEqual([
      ["Workspace", ["Dashboard", "Clients & Engagements", "Prospects"]],
      ["Independence", ["Conflicts awaiting me", "Reports"]],
    ]);
  });

  it("Partner with the Risk Partner flag (S04 risk variant), using the label from Settings", () => {
    expect(shape(menuFor(riskPartner, "Head of Quality"))).toEqual([
      ["Workspace", ["Dashboard", "Clients & Engagements", "Prospects"]],
      ["Head of Quality", ["Conflict Register", "Questionnaire Approvals", "Overrides", "Reports"]],
    ]);
  });

  it("Manager (S17 manager view)", () => {
    expect(shape(menuFor(manager))).toEqual([["Workspace", ["Dashboard", "Clients & Engagements"]]]);
  });

  it("Staff (S05)", () => {
    expect(shape(menuFor(staff))).toEqual([["Workspace", ["Home", "Audit Workspace"]]]);
  });

  it.each([admin, partner, riskPartner, manager, staff])("every role has the My area group", (p) => {
    expect(menuFor(p).myArea.map((i) => i.label)).toEqual(MY_AREA);
  });

  it("no menu lists the same page twice", () => {
    for (const p of [admin, partner, riskPartner, manager, staff]) {
      const hrefs = allItems(menuFor(p)).map((i) => i.href);
      expect(new Set(hrefs).size).toBe(hrefs.length);
    }
  });
});

describe("only pages in your own menu can be opened", () => {
  it("staff cannot open admin, partner or manager pages", () => {
    for (const path of ["/dashboard", "/users", "/settings", "/settings/general", "/settings/audit-log", "/compliance/conflicts", "/clients", "/prospects", "/conflicts", "/overrides"]) {
      expect(canOpen(staff, path)).toBe(false);
    }
    expect(canOpen(staff, "/home")).toBe(true);
    expect(canOpen(staff, "/audit-workspace")).toBe(true);
    expect(canOpen(staff, "/my/holdings")).toBe(true);
  });

  it("a manager cannot open prospects, conflict register or admin pages", () => {
    for (const path of ["/prospects", "/conflicts", "/users", "/settings", "/compliance", "/overrides"]) {
      expect(canOpen(manager, path)).toBe(false);
    }
    expect(canOpen(manager, "/engagements")).toBe(true);
  });

  it("an ordinary partner cannot open Risk Partner pages or administration", () => {
    for (const path of ["/conflicts", "/overrides", "/questionnaire-approvals", "/users", "/settings/general"]) {
      expect(canOpen(partner, path)).toBe(false);
    }
    expect(canOpen(partner, "/conflicts/awaiting-me")).toBe(true);
  });

  it("the Admin cannot open Risk Partner-only pages (overrides, questionnaire approvals)", () => {
    expect(canOpen(admin, "/overrides")).toBe(false);
    expect(canOpen(admin, "/questionnaire-approvals")).toBe(false);
    expect(canOpen(admin, "/prospects")).toBe(false);
  });

  it("the Risk Partner can open overrides and approvals but not administration", () => {
    expect(canOpen(riskPartner, "/overrides")).toBe(true);
    expect(canOpen(riskPartner, "/questionnaire-approvals")).toBe(true);
    expect(canOpen(riskPartner, "/settings/general")).toBe(false);
    expect(canOpen(riskPartner, "/users")).toBe(false);
  });

  it("sub-pages belong to their menu item", () => {
    expect(findItem(menuFor(admin), "/clients/123")?.label).toBe("Clients & Engagements");
    expect(findItem(menuFor(admin), "/engagements/ENG-0142")?.label).toBe("Clients & Engagements");
    expect(findItem(menuFor(staff), "/my/holdings/")?.label).toBe("My holdings");
  });
});

describe("names, initials and flags", () => {
  it("drops the CA title for initials and greetings", () => {
    expect(initials("CA Vikram Deshpande")).toBe("VD");
    expect(initials("Neha Joshi")).toBe("NJ");
    expect(firstName("CA Anjali Gokhale")).toBe("Anjali");
  });

  it("lists flags in a stable order with the renamable Risk Partner label", () => {
    expect(flagLabels({ is_risk_partner: true, is_managing_partner: false, is_eqcr_eligible: true }, "Risk Partner")).toEqual([
      "Risk Partner",
      "EQCR-eligible",
    ]);
  });
});

describe("Compliance and Settings pages (Arya, 13 Dec 2026: simplify the Admin sidebar)", () => {
  const a = { firm_role: "admin", is_risk_partner: false } as const;
  it("Compliance has the four compliance pages as tabs", () => {
    expect(COMPLIANCE_TABS.map((t) => t.label)).toEqual(["Annual Campaign", "Conflict Register", "Questionnaires", "Reports"]);
    for (const t of COMPLIANCE_TABS) expect(canOpen(a, t.href)).toBe(true);
  });
  it("Settings has General, Email Log, Audit Log and Integrations as tabs", () => {
    expect(SETTINGS_TABS.map((t) => t.label)).toEqual(["General", "Email Log", "Audit Log", "Integrations"]);
    for (const t of SETTINGS_TABS) expect(canOpen(a, t.href)).toBe(true);
  });
  it("no one else can open the Admin's Compliance or Settings pages", () => {
    for (const p of [partner, manager, { firm_role: "staff", is_risk_partner: false } as const, { firm_role: "partner", is_risk_partner: true } as const]) {
      expect(canOpen(p, "/compliance/annual-campaign")).toBe(false);
      expect(canOpen(p, "/settings/general")).toBe(false);
    }
  });
  it("Compliance and Settings links open their first tab directly (no redirect) and stay highlighted on every tab", () => {
    const m = menuFor(a);
    const compliance = allItems(m).find((i) => i.label === "Compliance")!;
    const settings = allItems(m).find((i) => i.label === "Settings")!;
    expect(compliance.href).toBe(COMPLIANCE_TABS[0].href);
    expect(settings.href).toBe(SETTINGS_TABS[0].href);
    for (const t of [...COMPLIANCE_TABS, { href: "/compliance" }]) expect(findItem(m, t.href)).toBe(compliance);
    for (const t of [...SETTINGS_TABS, { href: "/settings" }]) expect(findItem(m, t.href)).toBe(settings);
  });
  it("the Admin sidebar has 7 links instead of 15 (My certificates removed 18 Dec 2026)", () => {
    expect(allItems(menuFor(a))).toHaveLength(7);
  });
});

describe("Clients & Engagements page (Arya, 13 Dec 2026: merge the two links)", () => {
  it("one link opens both tabs for Admin, Partners and Managers; Staff get neither", () => {
    for (const p of [admin, partner, manager]) {
      expect(canOpen(p, "/clients")).toBe(true);
      expect(canOpen(p, "/engagements")).toBe(true);
    }
    expect(canOpen({ firm_role: "staff", is_risk_partner: false }, "/clients")).toBe(false);
    expect(canOpen({ firm_role: "staff", is_risk_partner: false }, "/engagements")).toBe(false);
  });
  it("Managers see a view-only Clients tab", () => {
    expect(clientEngagementTabs("manager").map((t) => t.label)).toEqual(["Clients (view)", "Engagements"]);
    expect(clientEngagementTabs("partner").map((t) => t.label)).toEqual(["Clients", "Engagements"]);
  });
});
