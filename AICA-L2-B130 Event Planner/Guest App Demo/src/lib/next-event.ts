import type { WeddingEvent } from "./wedding";

/** The first event after today, by date then start time. Null when nothing is coming up. */
export function nextEvent(events: ReadonlyArray<WeddingEvent>, today: string): WeddingEvent | null {
  const later = events
    .filter((e) => e.day > today)
    .toSorted((a, b) => a.day.localeCompare(b.day) || a.start_time.localeCompare(b.start_time));
  return later[0] ?? null;
}

/** True when there are events but none is today or later. */
export function allEventsOver(events: ReadonlyArray<WeddingEvent>, today: string): boolean {
  return events.length > 0 && events.every((e) => e.day < today);
}