import { describe, expect, it } from "vitest";
import { bucketFor, canMoveTo } from "@/lib/tasks";
import { plannedLoad } from "@/lib/cockpit";

describe("task status rules", () => {
  it("staff may only start a task or submit it for review", () => {
    expect(canMoveTo(false, "allocated", "in_progress")).toBe(true);
    expect(canMoveTo(false, "in_progress", "review")).toBe(true);
    expect(canMoveTo(false, "review", "done")).toBe(false);
    expect(canMoveTo(false, "review", "rework")).toBe(false);
  });
  it("heads and partners may mark done or send to rework", () => {
    expect(canMoveTo(true, "review", "done")).toBe(true);
    expect(canMoveTo(true, "review", "rework")).toBe(true);
  });
});

describe("task list grouping", () => {
  const today = "2026-12-07"; // Monday
  it("groups by deadline", () => {
    expect(bucketFor("2026-12-04", "in_progress", today)).toBe("Overdue");
    expect(bucketFor("2026-12-07", "allocated", today)).toBe("Today");
    expect(bucketFor("2026-12-13", "allocated", today)).toBe("This week");
    expect(bucketFor("2026-12-14", "allocated", today)).toBe("Later");
  });
});

describe("team load", () => {
  it("spreads remaining hours over working days until the deadline", () => {
    const days = ["2026-12-07", "2026-12-08"];
    const load = plannedLoad([{ id: "t", title: "", team_id: null, assignee_id: "a", status: "allocated", internal_deadline: "2026-12-08", standard_hours: 10, fee: 0, completed_at: null }],
      new Map([["t", 120]]), "2026-12-07", days, new Set());
    expect(load.get("a|2026-12-07")).toBe(4);
    expect(load.get("a|2026-12-08")).toBe(4);
  });
});

import { band, leaveBalances, margin, matchBadge, weightsTotal } from "@/lib/rules";
describe("pass 3 rules", () => {
  it("activity match badge thresholds", () => {
    expect(matchBadge(80, false).cls).toContain("emerald");
    expect(matchBadge(79, false).cls).toContain("amber");
    expect(matchBadge(49, false).cls).toContain("red");
    expect(matchBadge(90, true).label).toBe("Field");
  });
  it("score bands", () => {
    expect(band(85)).toBe("Outstanding"); expect(band(70)).toBe("Good"); expect(band(55)).toBe("Needs support"); expect(band(54.9)).toBe("Review meeting");
  });
  it("leave balances CL 8, SL 6, EL 15", () => {
    const b = leaveBalances([{ leave_type: "CL", days: 2, status: "approved", from_date: "2026-03-02" }, { leave_type: "SL", days: 1, status: "rejected", from_date: "2026-03-02" }], 2026);
    expect(b.map((x) => x.left)).toEqual([6, 6, 15]);
  });
  it("revise fee under 20% margin", () => {
    expect(margin(10000, 8100).revise).toBe(true); expect(margin(10000, 8000).revise).toBe(false);
  });
  it("weights must total 100", () => { expect(weightsTotal({ on_time: 30, efficiency: 25, quality: 20, productive: 10, rating: 15 })).toBe(100); });
});
