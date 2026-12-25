import { describe, expect, it } from "vitest";
import { clientSize } from "@/lib/size";
import { planClients } from "@/lib/excel-import";

describe("client size from turnover", () => {
  it("blank is small", () => expect(clientSize(null)).toBe("small"));
  it("below 5 Cr is small", () => expect(clientSize(49_999_999)).toBe("small"));
  it("5–15 Cr is medium", () => { expect(clientSize(50_000_000)).toBe("medium"); expect(clientSize(150_000_000)).toBe("medium"); });
  it("above 15 Cr is big", () => expect(clientSize(150_000_001)).toBe("large"));
});
describe("client import matching", () => {
  const ex = [{ id: "a", name: "Krishna Fabrics", pan: "ABCDE1234F" }];
  it("matches by PAN, else name, skips empty rows", () => {
    const p = planClients([
      { "Client name": "Krishna Fabrics Renamed", Constitution: "Proprietorship", PAN: "abcde1234f" },
      { "Client name": "Krishna Fabrics", Constitution: "Proprietorship" },
      { "Client name": null, Constitution: null },
      { "Client name": "New Co", Constitution: "LLP", "Prev-year turnover (₹)": "8,00,00,000" },
    ], ex, ["Proprietorship", "LLP"]);
    expect(p.map((r) => r.kind)).toEqual(["update", "update", "new"]);
    expect(p[2]?.data?.row.prev_year_turnover).toBe(80_000_000);
  });
});
