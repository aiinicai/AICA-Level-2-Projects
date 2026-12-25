import { describe, expect, it } from "vitest";
import { availableToday, freeTone, planDay } from "@/lib/plan";

const t = (id: string, std: number, logged: number, dl: string | null) => ({ id, standard_hours: std, logged_hours: logged, internal_deadline: dl });

describe("day plan", () => {
  it("available = working hours − leave − logged", () => {
    expect(availableToday(8, 0, 1.5)).toBe(6.5);
    expect(availableToday(8, 8, 0)).toBe(0);
  });
  it("fills by deadline, overdue first, with remaining hours", () => {
    const r = planDay([t("later", 4, 0, "2026-12-20"), t("over", 3, 1, "2026-12-01"), t("soon", 5, 0, "2026-12-09")], 6);
    expect(r.planned.map((p) => [p.task.id, p.planned])).toEqual([["over", 2], ["soon", 4]]);
    expect(r.rest.map((p) => p.task.id)).toEqual(["later"]);
    expect(r.total).toBe(6);
  });
  it("skips tasks already fully logged", () => {
    expect(planDay([t("a", 2, 3, null)], 8).planned).toEqual([]);
  });
  it("free chip colours", () => {
    expect(freeTone(9)).toContain("emerald"); expect(freeTone(8)).toContain("amber"); expect(freeTone(-1)).toContain("red");
  });
});
