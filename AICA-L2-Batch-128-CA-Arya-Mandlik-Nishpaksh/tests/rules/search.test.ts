import { describe, expect, it } from "vitest";
import { engagementHref, searchPattern } from "@/lib/rules/search";

describe("global search (Phase 6)", () => {
  it("needs two characters and trims spaces", () => {
    expect(searchPattern(" a ")).toBeNull();
    expect(searchPattern("  ather   energy ")).toBe("%ather energy%");
  });
  it("escapes LIKE wildcards and drops characters that break the filter list", () => {
    expect(searchPattern("50%_off\\")).toBe("%50\\%\\_off\\\\%");
    expect(searchPattern("Bajaj (Auto), \"Ltd\"")).toBe("%Bajaj Auto Ltd%");
  });
  it("caps the length", () => {
    expect(searchPattern("x".repeat(200))!.length).toBe(62);
  });
  it("opens an engagement where the person may go", () => {
    expect(engagementHref("ENG-0142", true)).toBe("/engagements/ENG-0142");
    expect(engagementHref("ENG-0142", false)).toBe("/audit-workspace/ENG-0142");
  });
});
