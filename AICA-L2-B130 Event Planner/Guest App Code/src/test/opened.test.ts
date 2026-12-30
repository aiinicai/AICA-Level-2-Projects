import { describe, expect, it } from "vitest";

import { buildOpened } from "@/lib/opened";

const guests = [
  { id: "1", known_name: "Asha", family: "Elimullil" },
  { id: "2", known_name: "Ben", family: "Elimullil" },
  { id: "3", known_name: "Cy", family: "Other" },
];

describe("buildOpened", () => {
  it("counts phones per guest and keeps the latest time", () => {
    const seen = [
      { name: "Asha", family: "Elimullil", at: "2026-12-13T10:00:00Z" },
      { name: "asha ", family: "elimullil", at: "2026-12-14T09:00:00Z" },
    ];
    const { rows } = buildOpened(guests, seen);
    expect(rows[0]).toMatchObject({ name: "Asha", devices: 2, lastAt: "2026-12-14T09:00:00Z" });
    expect(rows[1]).toMatchObject({ name: "Ben", devices: 0, lastAt: null });
  });
  it("does not mix up the same name in another family", () => {
    const { rows } = buildOpened(guests, [{ name: "Cy", family: "Elimullil", at: "2026-12-13T10:00:00Z" }]);
    expect(rows[2]?.devices).toBe(0);
  });
  it("reports phones whose name is not on the guest list", () => {
    const seen = [
      { name: "Zed", family: "Nowhere", at: "2026-12-13T10:00:00Z" },
      { name: "Zed", family: "Nowhere", at: "2026-12-15T10:00:00Z" },
    ];
    const { unknown } = buildOpened(guests, seen);
    expect(unknown).toHaveLength(1);
    expect(unknown[0]).toMatchObject({ name: "Zed", devices: 2, lastAt: "2026-12-15T10:00:00Z" });
  });
});