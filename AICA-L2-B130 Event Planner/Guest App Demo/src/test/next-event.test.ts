import { describe, expect, it } from "vitest";

import { allEventsOver, nextEvent } from "@/lib/next-event";
import type { WeddingEvent } from "@/lib/wedding";

const ev = (id: string, day: string, start: string): WeddingEvent => ({
  id,
  day,
  start_time: start,
  end_time: "",
  title: id,
  place: "",
  notes: "",
  map_url: "",
    map_place_id: null,
});

describe("nextEvent", () => {
  const list = [ev("dinner", "2026-12-21", "18:30"), ev("wedding", "2026-12-21", "10:30"), ev("early", "2026-12-19", "17:00")];
  it("picks the earliest later event", () => {
    expect(nextEvent(list, "2026-12-13")?.id).toBe("early");
    expect(nextEvent(list, "2026-12-19")?.id).toBe("wedding");
  });
  it("is null when nothing is later", () => {
    expect(nextEvent(list, "2026-12-21")).toBeNull();
    expect(nextEvent([], "2026-12-13")).toBeNull();
  });
  it("knows when every event is over", () => {
    expect(allEventsOver(list, "2026-12-22")).toBe(true);
    expect(allEventsOver(list, "2026-12-21")).toBe(false);
    expect(allEventsOver([], "2026-12-22")).toBe(false);
  });
});