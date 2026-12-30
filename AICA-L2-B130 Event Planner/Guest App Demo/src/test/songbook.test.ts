import { describe, expect, it } from "vitest";

import {
  groupByEvent,
  groupResources,
  resourceFilePath,
  resourceFileProblem,
  resourceInputSchema,
} from "@/lib/songbook";

describe("groupResources", () => {
  it("keeps the section order and drops empty sections", () => {
    const groups = groupResources([
      { section: "readings" as const, id: 1 },
      { section: "programme" as const, id: 2 },
      { section: "readings" as const, id: 3 },
    ]);
    expect(groups.map((g) => g.section)).toEqual(["programme", "readings"]);
    expect(groups[1]?.items.map((i) => i.id)).toEqual([1, 3]);
  });
});

describe("resourceInputSchema", () => {
  it("needs a title", () => {
    expect(resourceInputSchema.safeParse({ section: "songs", title: "  ", body: "", event_id: null }).success).toBe(false);
  });
  it("accepts long text", () => {
    expect(resourceInputSchema.safeParse({ section: "readings", title: "Psalm", body: "a".repeat(15000), event_id: null }).success).toBe(true);
  });
  it("refuses text over the limit and unknown sections", () => {
    expect(resourceInputSchema.safeParse({ section: "songs", title: "x", body: "a".repeat(20001), event_id: null }).success).toBe(false);
    expect(resourceInputSchema.safeParse({ section: "nope", title: "x", body: "", event_id: null }).success).toBe(false);
  });
});

describe("resource files", () => {
  it("accepts a PDF and refuses other types and big files", () => {
    expect(resourceFileProblem({ name: "a.pdf", type: "application/pdf", size: 1000 })).toBeNull();
    expect(resourceFileProblem({ name: "a.exe", type: "application/x-msdownload", size: 10 })).not.toBeNull();
    expect(resourceFileProblem({ name: "a.pdf", type: "application/pdf", size: 11 * 1024 * 1024 })).not.toBeNull();
  });
  it("builds a safe path under resources/", () => {
    const path = resourceFilePath("Song sheet (final).pdf");
    expect(path.startsWith("resources/")).toBe(true);
    expect(path).not.toMatch(/[ ()]/);
    expect(path.endsWith("Song-sheet-final-.pdf") || path.endsWith("Song-sheet-final.pdf")).toBe(true);
  });
});
describe("groupByEvent", () => {
  const events = [
    { id: "b", day: "2026-12-21", start_time: "18:30", end_time: "", title: "Get-together" },
    { id: "a", day: "2026-12-21", start_time: "10:30", end_time: "", title: "Wedding" },
    { id: "c", day: "2026-12-20", start_time: "", end_time: "", title: "Empty event" },
  ];
  it("orders events by time, leaves empty ones out and puts the rest under General", () => {
    const items = [
      { section: "songs" as const, event_id: "b" },
      { section: "programme" as const, event_id: "a" },
      { section: "readings" as const, event_id: null },
      { section: "songs" as const, event_id: "deleted-event" },
    ];
    const groups = groupByEvent(items, events);
    expect(groups.map((g) => g.event?.id ?? "general")).toEqual(["a", "b", "general"]);
    expect(groups[2]?.sections.map((s) => s.section)).toEqual(["songs", "readings"]);
  });
});