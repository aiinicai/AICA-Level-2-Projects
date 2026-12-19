import { describe, expect, it } from "vitest";
import { financialYearLabel } from "@/lib/rules/financial-year";

describe("financial year label", () => {
  it("April to March", () => {
    expect(financialYearLabel(new Date(2026, 11, 13))).toBe("FY 2026-27");
    expect(financialYearLabel(new Date(2027, 1, 15))).toBe("FY 2026-27");
    expect(financialYearLabel(new Date(2027, 3, 1))).toBe("FY 2027-28");
    expect(financialYearLabel(new Date(2027, 2, 31))).toBe("FY 2026-27");
  });
  it("crosses a century cleanly", () => {
    expect(financialYearLabel(new Date(2099, 5, 1))).toBe("FY 2099-00");
  });
  it("calendar-year firms", () => {
    expect(financialYearLabel(new Date(2026, 11, 13), 1)).toBe("FY 2026");
  });
});
