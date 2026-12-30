import { z } from "zod";

export const SONG_SECTIONS = ["programme", "songs", "readings", "other"] as const;
export type SongSection = (typeof SONG_SECTIONS)[number];

export const SONG_SECTION_LABELS: Record<SongSection, string> = {
  programme: "Programme",
  songs: "Songs",
  readings: "Readings",
  other: "Other",
};

export const RESOURCE_TITLE_MAX = 120;
export const RESOURCE_BODY_MAX = 20000;
export const RESOURCE_FILE_MAX_BYTES = 10 * 1024 * 1024;
export const RESOURCE_FILE_TYPES = ["application/pdf", "image/png", "image/jpeg"] as const;

/** A programme, song sheet or reading, as a guest sees it. */
export const resourceSchema = z.object({
  id: z.string(),
  section: z.enum(SONG_SECTIONS),
  title: z.string(),
  body: z.string(),
  event_id: z.string().nullable().default(null),
  file_name: z.string().nullable(),
  file_url: z.string().nullable(),
});
export type Resource = z.infer<typeof resourceSchema>;

/** The words typed in the form, checked the same way on the phone and on the server. */
export const resourceInputSchema = z.object({
  section: z.enum(SONG_SECTIONS),
  title: z.string().trim().min(1, "Give it a title.").max(RESOURCE_TITLE_MAX),
  body: z.string().max(RESOURCE_BODY_MAX),
  event_id: z.uuid().nullable(),
});
export type ResourceInput = z.infer<typeof resourceInputSchema>;

/** Why a file cannot be used, or null when it is fine. */
export function resourceFileProblem(file: { name: string; type: string; size: number }): string | null {
  if (!RESOURCE_FILE_TYPES.some((t) => t === file.type)) return `${file.name}: use a PDF, PNG or JPG file.`;
  if (file.size > RESOURCE_FILE_MAX_BYTES) return `${file.name}: the file is over 10 MB.`;
  return null;
}

/** A safe storage path for a songbook file. */
export function resourceFilePath(fileName: string): string {
  const clean = fileName.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(-80) || "file";
  return `resources/${crypto.randomUUID()}-${clean}`;
}

/** Items grouped in the fixed order of the sections, empty sections left out. */
export function groupResources<T extends { section: SongSection }>(items: T[]) {
  return SONG_SECTIONS.map((section) => ({
    section,
    label: SONG_SECTION_LABELS[section],
    items: items.filter((i) => i.section === section),
  })).filter((g) => g.items.length > 0);
}

/** The few event fields the songbook needs to place an item under its event. */
export type EventRef = { id: string; day: string; start_time: string; end_time: string; title: string };

export type EventGroup<T> = {
  /** The event these items belong to, or null for items that are not tied to an event. */
  event: EventRef | null;
  sections: ReturnType<typeof groupResources<T & { section: SongSection }>>;
};

/** Items grouped by event in date order, then the general items. Events with no items are left out. */
export function groupByEvent<T extends { section: SongSection; event_id: string | null }>(
  items: T[],
  events: EventRef[],
): EventGroup<T>[] {
  const ordered = events.toSorted((a, b) => a.day.localeCompare(b.day) || a.start_time.localeCompare(b.start_time));
  const known = new Set(ordered.map((e) => e.id));
  const groups: EventGroup<T>[] = ordered.map((event) => ({
    event,
    sections: groupResources(items.filter((i) => i.event_id === event.id)),
  }));
  groups.push({ event: null, sections: groupResources(items.filter((i) => !i.event_id || !known.has(i.event_id))) });
  return groups.filter((g) => g.sections.length > 0);
}

/** Phones a contributor may use at once, and the code rules reuse the family ones. */
export const MAX_CONTRIBUTOR_DEVICES = 2;