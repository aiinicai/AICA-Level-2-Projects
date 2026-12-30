import { describe, expect, it } from "vitest";

import { effectiveDue, invoiceStatus } from "@/lib/family";

describe("effectiveDue", () => {
  it("adds and subtracts adjustments", () => {
    expect(effectiveDue(100000, [{ amount: 5000, note: "a" }, { amount: -2000, note: "b" }])).toBe(103000);
  });
  it("never goes below zero", () => {
    expect(effectiveDue(1000, [{ amount: -5000, note: "waived" }])).toBe(0);
  });
  it("handles cents without drift", () => {
    expect(effectiveDue(0, [{ amount: 0.1, note: "" }, { amount: 0.2, note: "" }])).toBe(0.3);
  });
});

describe("invoiceStatus with adjustments", () => {
  it("shows an invoice waived to nothing as paid", () => {
    expect(invoiceStatus(0, 0, true, true)).toBe("paid");
  });
  it("is unchanged without adjustments", () => {
    expect(invoiceStatus(0, 0, false)).toBe("not-issued");
    expect(invoiceStatus(100, 40, true)).toBe("part");
  });
});