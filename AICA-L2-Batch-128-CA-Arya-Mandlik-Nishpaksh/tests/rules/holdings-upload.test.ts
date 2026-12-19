import { describe, expect, it } from "vitest";
import { checkRows, toIsoDate } from "@/lib/rules/holdings-upload";

const byIsin = new Map([["INE009A01021", "Infosys Limited"], ["INE040A01034", "HDFC Bank Limited"]]);
const byName = new Map([["infosys limited", "INE009A01021"], ["hdfc bank limited", "INE040A01034"]]);

describe("Holdings upload checks (S07)", () => {
  it("accepts good rows and looks up the ISIN from the company name", () => {
    const r = checkRows([
      { row: 2, holder: "Self", company: "Infosys Limited", isin: "INE009A01021", quantity: 25, as_of: "2026-03-31" },
      { row: 3, holder: "Spouse", company: "HDFC Bank Limited", isin: "", quantity: "1,200", as_of: "31/03/2026" },
    ], byIsin, byName, "2026-12-14");
    expect(r.read).toBe(2);
    expect(r.bad).toEqual([]);
    expect(r.good[1]).toMatchObject({ holder: "spouse", isin: "INE040A01034", quantity: 1200, as_of: "2026-03-31" });
  });

  it("rejects unknown ISINs, missing holders, bad quantities and future dates, and skips blank rows", () => {
    const r = checkRows([
      { row: 2, holder: "Self", company: "", isin: "INE0XY909090", quantity: 10, as_of: "" },
      { row: 3, holder: "", company: "Infosys Limited", isin: "", quantity: 10, as_of: "" },
      { row: 4, holder: "Self", company: "Infosys Limited", isin: "", quantity: 0, as_of: "" },
      { row: 5, holder: "Self", company: "Infosys Limited", isin: "", quantity: 5, as_of: "2027-01-01" },
      { row: 6, holder: "", company: "", isin: "", quantity: "", as_of: "" },
    ], byIsin, byName, "2026-12-14");
    expect(r.read).toBe(4);
    expect(r.good).toEqual([]);
    expect(r.bad.map((b) => b.reason)).toEqual(["Unknown ISIN", "Holder missing", "Quantity missing", "Date in the future"]);
  });

  it("reads Excel dates", () => {
    expect(toIsoDate(46112)).toBe("2026-03-31");
    expect(toIsoDate(new Date(Date.UTC(2026, 2, 31)))).toBe("2026-03-31");
    expect(toIsoDate("nonsense")).toBeNull();
  });
});
