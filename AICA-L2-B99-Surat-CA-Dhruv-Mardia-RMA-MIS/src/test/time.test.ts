import { describe, expect, it } from "vitest";
import { hm, scaled, toHours } from "@/lib/time";
describe("task master times", () => {
  it("formats h:mm", () => { expect(hm(0.25)).toBe("0:15"); expect(hm(1.5)).toBe("1:30"); expect(hm(30)).toBe("30:00"); });
  it("small/big round to nearest 5 min", () => { expect(hm(scaled(1, 0.75))).toBe("0:45"); expect(hm(scaled(0.3333, 1.5))).toBe("0:30"); expect(hm(scaled(1.1, 0.75))).toBe("0:50"); });
  it("stores minutes precision", () => { expect(toHours(1, 20)).toBe(1.3333); expect(hm(toHours(1, 20))).toBe("1:20"); });
});
