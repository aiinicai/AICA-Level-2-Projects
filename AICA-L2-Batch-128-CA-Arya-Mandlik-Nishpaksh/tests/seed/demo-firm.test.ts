import { readFileSync } from "node:fs";
import { join } from "node:path";
/**
 * The demo firm tells one consistent story (DESIGN_BRIEF.md §6) and obeys the
 * engagement rules that later phases enforce (R18, R19).
 */
import { describe, expect, it } from "vitest";
import { PEOPLE, emailFor } from "@/scripts/seed/people";
import { CLIENTS, ENGAGEMENTS, ENGAGEMENT_TYPES } from "@/scripts/seed/firm";
import { QUESTIONNAIRES } from "@/scripts/seed/questionnaires";
import { DEMO_ACCOUNTS } from "@/lib/demo-accounts";

const byName = new Map(PEOPLE.map((p) => [p.name, p]));

describe("people", () => {
  it("has only the 12 sign-in screen accounts (Arya's decision, 15 Dec 2026)", () => {
    expect(PEOPLE).toHaveLength(12);
    expect(PEOPLE.every((p) => p.demo_login)).toBe(true);
  });

  it("has unique names and email addresses", () => {
    expect(new Set(PEOPLE.map((p) => p.name)).size).toBe(12);
    expect(new Set(PEOPLE.map((p) => emailFor(p.name))).size).toBe(12);
  });

  it("uses the design's email format", () => {
    expect(emailFor("CA Vikram Deshpande")).toBe("vikram.deshpande@sahyadriledger.example");
  });

  it("has exactly one Risk Partner and one Managing Partner, both partners", () => {
    const risk = PEOPLE.filter((p) => p.is_risk_partner);
    const mp = PEOPLE.filter((p) => p.is_managing_partner);
    expect(risk.map((p) => p.name)).toEqual(["CA Meera Kulkarni"]);
    expect(mp.map((p) => p.name)).toEqual(["CA Vikram Deshpande"]);
    expect([...risk, ...mp].every((p) => p.firm_role === "partner")).toBe(true);
  });

  it("has 4 partners, all on the sign-in screen (3 cleared + 1 conflict on the prospect tracker)", () => {
    expect(PEOPLE.filter((p) => p.firm_role === "partner")).toHaveLength(4);
  });

  it("shows the 12 named demo accounts on the sign-in screen, in the design's order", () => {
    const seeded = PEOPLE.filter((p) => p.demo_login).map((p) => p.name);
    expect(DEMO_ACCOUNTS.map((a) => a.name)).toEqual(seeded);
    expect(seeded).toHaveLength(12);
    for (const a of DEMO_ACCOUNTS) {
      expect(a.email).toBe(emailFor(a.name));
      expect(byName.get(a.name)?.firm_role).toBe(a.firm_role);
    }
  });
});

describe("clients and engagements", () => {
  it("has 9 clients and 1 prospect (plan §9: 8–10 clients)", () => {
    expect(CLIENTS.filter((c) => c.status !== "prospect")).toHaveLength(9);
    expect(CLIENTS.filter((c) => c.status === "prospect").map((c) => c.name)).toEqual(["Mula Mutha Renewables Ltd"]);
  });

  it("has one group with a parent and a subsidiary", () => {
    const grouped = CLIENTS.filter((c) => c.group);
    expect(grouped.map((c) => c.group!.relation).sort()).toEqual(["parent", "subsidiary"]);
  });

  it("has 4 real listed clients whose ISINs are in the NSE list", () => {
    const nse = readFileSync(join(__dirname, "..", "..", "data", "EQUITY_L.csv"), "utf8");
    const real = CLIENTS.filter((c) => c.is_listed && c.isins.some((i) => nse.includes(i)));
    expect(real.map((c) => c.name)).toEqual(["Ather Energy Ltd", "Bajaj Auto Ltd", "Persistent Systems Ltd", "KPIT Technologies Ltd"]);
    expect(CLIENTS.filter((c) => c.is_pie && c.status === "active").length).toBeGreaterThanOrEqual(2);
  });

  it("every engagement refers to real people, clients and types", () => {
    for (const e of ENGAGEMENTS) {
      expect(CLIENTS.some((c) => c.name === e.client)).toBe(true);
      expect(ENGAGEMENT_TYPES.some((t) => t.name === e.type)).toBe(true);
      for (const n of [e.engagement_partner, ...e.managers, ...e.seniors, ...e.articles, ...(e.eqcr ? [e.eqcr] : [])]) {
        expect(byName.has(n), n).toBe(true);
      }
      expect(byName.get(e.engagement_partner)?.firm_role).toBe("partner");
    }
  });

  it("R18: an EQCR is never also on the same engagement team", () => {
    for (const e of ENGAGEMENTS) {
      if (!e.eqcr) continue;
      expect([e.engagement_partner, ...e.managers, ...e.seniors, ...e.articles]).not.toContain(e.eqcr);
      expect(byName.get(e.eqcr)?.is_eqcr_eligible).toBe(true);
    }
  });

  it("R19: every active engagement of a PIE client has an EQCR", () => {
    for (const e of ENGAGEMENTS) {
      const client = CLIENTS.find((c) => c.name === e.client)!;
      if (client.is_pie) expect(e.eqcr, e.code).toBeTruthy();
    }
  });

  it("teams use only the demo accounts (3, 2, 3, 3, 3, 1 without the EQCR)", () => {
    const size = (code: string) => {
      const e = ENGAGEMENTS.find((x) => x.code === code)!;
      return 1 + e.managers.length + e.seniors.length + e.articles.length;
    };
    expect(ENGAGEMENTS.map((e) => size(e.code))).toEqual([3, 2, 3, 3, 3, 1]);
    const team = ENGAGEMENTS.flatMap((e) => [e.engagement_partner, ...e.managers, ...e.seniors, ...e.articles]);
    expect(team.every((n) => byName.get(n)?.demo_login)).toBe(true);
  });
});

describe("questionnaires v1", () => {
  it.each(QUESTIONNAIRES.map((q) => [q.kind, q] as const))("%s ends with the locked undertaking and unticked affirmation (R32)", (_k, qn) => {
    const last = qn.questions.slice(-2);
    expect(last.map((x) => x.type)).toEqual(["undertaking", "affirmation"]);
    expect(last.every((x) => x.is_locked)).toBe(true);
  });

  it.each(QUESTIONNAIRES.map((q) => [q.kind, q] as const))("%s has unique codes and valid follow-ups", (_k, qn) => {
    const codes = qn.questions.map((x) => x.code);
    expect(new Set(codes).size).toBe(codes.length);
    for (const x of qn.questions.filter((y) => y.parent)) expect(codes).toContain(x.parent);
  });
});
