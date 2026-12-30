import { describe, expect, it } from "vitest";

import { generateFamilyCode, invoiceStatus, normaliseFamilyCode } from "@/lib/family";

describe("family codes", () => {
  it("makes six safe characters", () => {
    for (let i = 0; i < 200; i += 1) expect(generateFamilyCode()).toMatch(/^[A-HJKMNP-Z2-9]{6}$/);
  });
  it("ignores case, spaces and dashes when comparing", () => {
    expect(normaliseFamilyCode(" ab3-k 9z ")).toBe("AB3K9Z");
  });
});

describe("invoiceStatus", () => {
  it("is not issued with no amount and no file", () => {
    expect(invoiceStatus(0, 0, false)).toBe("not-issued");
  });
  it("is pending when a file exists but nothing is paid", () => {
    expect(invoiceStatus(0, 0, true)).toBe("pending");
    expect(invoiceStatus(5000, 0, true)).toBe("pending");
  });
  it("tracks part, full and over payment", () => {
    expect(invoiceStatus(5000, 2000, true)).toBe("part");
    expect(invoiceStatus(5000, 5000, true)).toBe("paid");
    expect(invoiceStatus(5000, 6000, true)).toBe("overpaid");
  });
});