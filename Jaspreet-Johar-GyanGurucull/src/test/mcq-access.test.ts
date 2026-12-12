import { describe, expect, it } from "vitest";
import { MCQ_PRICE, accessExpiry, hasMcqAccess, mcqPaymentSchema, purchaseStatus, formatMcqExpiry } from "@/lib/mcq-access";
const now = Date.parse("2026-12-10T07:38:00Z");
const active = { course: "CA Inter", status: "active", access_until: "2026-12-25T07:38:00Z" };
describe("MCQ purchase and timed access rules", () => {
  it("charges exactly Rs 499", () => { expect(MCQ_PRICE).toBe(499); });
  it("grants exactly 15 days from confirmation", () => { expect(accessExpiry(now)).toBe("2026-12-25T07:38:00.000Z"); });
  it("requires exactly 12 numeric UPI reference digits", () => {
    expect(mcqPaymentSchema.safeParse({ course: "CA Inter", paymentRef: "012345678901" }).success).toBe(true);
    for (const paymentRef of ["", "12345678901", "1234567890123", "12345678901a"]) expect(mcqPaymentSchema.safeParse({ course: "CA Inter", paymentRef }).success).toBe(false);
  });
  it("does not unlock pending payment", () => { expect(hasMcqAccess({ ...active, status: "pending" }, "CA Inter", now)).toBe(false); });
  it("does not unlock active status without an expiry", () => { expect(hasMcqAccess({ ...active, access_until: null }, "CA Inter", now)).toBe(false); });
  it("unlocks only the purchased course", () => { expect(hasMcqAccess(active, "CA Inter", now)).toBe(true); expect(hasMcqAccess(active, "CS Executive", now)).toBe(false); });
  it("expires at the exact end of the access window", () => { expect(hasMcqAccess(active, "CA Inter", Date.parse(active.access_until))).toBe(false); expect(purchaseStatus(active, Date.parse(active.access_until))).toBe("expired"); });
  it("does not grant revoked access", () => { expect(hasMcqAccess({ ...active, status: "revoked" }, "CA Inter", now)).toBe(false); });
  it("formats expiry in IST", () => { expect(formatMcqExpiry("2026-12-25T07:38:00Z")).toContain("1:08 pm"); });
});
