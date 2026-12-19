import { describe, expect, it } from "vitest";
import { greeting } from "@/lib/rules/greeting";

describe("greeting (India time)", () => {
  it("uses IST, not the server's clock", () => {
    expect(greeting(new Date("2026-12-13T03:00:00Z"))).toBe("Good morning"); // 08:30 IST
    expect(greeting(new Date("2026-12-13T08:00:00Z"))).toBe("Good afternoon"); // 13:30 IST
    expect(greeting(new Date("2026-12-13T13:00:00Z"))).toBe("Good evening"); // 18:30 IST
  });
});
