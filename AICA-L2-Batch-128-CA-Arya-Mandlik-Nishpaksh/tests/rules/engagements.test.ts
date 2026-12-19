import { describe, expect, it } from "vitest";
import { blockedText, defaultEngagementRole, nextFy, partnerTenure, periodDates, readiness, readinessFromCounts } from "@/lib/rules/engagements";

describe("engagement readiness (S12, S15)", () => {
  it("one open conflict blocks the engagement", () => {
    const r = readiness({ status: "active", team: ["cleared", "cleared", "conflict", "cleared", "cleared", "cleared"] });
    expect(r).toMatchObject({ label: "Blocked — 1 conflict", cls: "s-blocked", cleared: 5, total: 6, tone: "red" });
  });
  it("a re-check (R8) blocks but is not called a conflict", () => {
    expect(readiness({ status: "active", team: ["cleared", "cleared", "conflict", "recheck"] }).label).toBe("Blocked — 1 conflict, 1 re-check");
    expect(readiness({ status: "active", team: ["cleared", "recheck"] })).toMatchObject({ label: "Blocked — 1 re-check", tone: "red" });
    expect(blockedText(2, 0)).toBe("2 conflicts");
    expect(blockedText(0, 2)).toBe("2 re-checks");
  });
  it("the overview counts tell re-checks apart once migration 13 is live, and still work before it", () => {
    const c = { status: "active", team_size: 4, cleared: 2, safeguards: 0, conflicts: 2, clarifications: 0, declared: 4 };
    expect(readinessFromCounts({ ...c, rechecks: 1 }).label).toBe("Blocked — 1 conflict, 1 re-check");
    expect(readinessFromCounts(c).label).toBe("Blocked — 2 conflicts");
  });
  it("a clarification shows as pending clarification", () => {
    expect(readiness({ status: "active", team: ["cleared", "clarification"] }).label).toBe("Clarification pending");
  });
  it("everyone cleared is Cleared; with a safeguard it says so", () => {
    expect(readiness({ status: "active", team: ["cleared", "cleared"] }).label).toBe("Cleared");
    expect(readiness({ status: "active", team: ["cleared", "safeguards"] }).label).toBe("Cleared with safeguards");
  });
  it("otherwise counts who has declared", () => {
    expect(readiness({ status: "draft", team: ["cleared", "cleared", "pending", "pending", "overdue", "not_requested"] }).label)
      .toBe("Pending — 2 of 6 declared");
  });
  it("works from the overview counts", () => {
    expect(readinessFromCounts({ status: "active", team_size: 6, cleared: 2, safeguards: 0, conflicts: 0, clarifications: 0, declared: 2 }).label)
      .toBe("Pending — 2 of 6 declared");
    expect(readinessFromCounts({ status: "rejected", team_size: 2, cleared: 0, safeguards: 0, conflicts: 0, clarifications: 0, declared: 0 }).label)
      .toBe("Rejected by partner");
  });
});

describe("periods", () => {
  it("FY 2026-27 runs 1 Apr 2026 to 31 Mar 2027", () => {
    expect(periodDates("FY 2026-27")).toEqual({ from: "1 Apr 2026", to: "31 Mar 2027" });
  });
  it("rolls forward one year", () => {
    expect(nextFy("FY 2026-27")).toBe("FY 2027-28");
    expect(nextFy("FY 2099-00")).toBe("FY 2100-01");
  });
  it("shows the partner's year on the engagement", () => {
    expect(partnerTenure(2025, "FY 2026-27")).toBe("FY 2025-26 · year 2");
    expect(partnerTenure(null, "FY 2026-27")).toBe("—");
  });
  it("suggests a team role from the designation", () => {
    expect(defaultEngagementRole("staff", "Article")).toBe("article");
    expect(defaultEngagementRole("staff", "Senior")).toBe("senior");
    expect(defaultEngagementRole("manager", "Manager")).toBe("manager");
  });
});
