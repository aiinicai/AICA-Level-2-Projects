import { z } from "zod";

import { formatStays } from "./wedding";

const fileGuestSchema = z.object({
  known: z.string().trim().min(1),
  official: z.string().trim().default(""),
  family: z.string().trim().default(""),
  room: z.string().trim().default(""),
  roomType: z.string().trim().default(""),
  stays: z.array(z.string()).length(4),
});
export type FileGuest = z.infer<typeof fileGuestSchema>;

const fileFamilySchema = z.object({
  name: z.string().trim().min(1),
  head: z.string().trim().default(""),
  due: z.number().min(0),
  received: z.number().min(0),
});
export type FileFamily = z.infer<typeof fileFamilySchema>;

const filePositionSchema = z.object({
  room: z.string().trim().min(1),
  x: z.number().min(0).max(100),
  y: z.number().min(0).max(100),
});
export type FilePosition = z.infer<typeof filePositionSchema>;

const roomFileSchema = z.object({
  version: z.number(),
  exportedAt: z.string().optional(),
  guests: z.array(fileGuestSchema).min(1),
  families: z.array(fileFamilySchema).default([]),
  roomPositions: z.array(filePositionSchema).optional(),
});

export type RoomFile = {
  exportedAt: string | null;
  guests: FileGuest[];
  /** Hotel invoice amounts per family. Empty for files made before the planner sent them. */
  families: FileFamily[];
  /** null when the file has no roomPositions, so the saved pins are kept. */
  positions: FilePosition[] | null;
};

export type ParseResult = { ok: true; file: RoomFile } | { ok: false; error: string };

/** Reads the planner's JSON export. Returns a plain-language error when it does not fit. */
export function parseRoomFile(text: string): ParseResult {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return { ok: false, error: "This file is not valid JSON. Export it again from the planner." };
  }
  const parsed = roomFileSchema.safeParse(raw);
  if (!parsed.success) {
    const issue = parsed.error.issues[0];
    const where = issue ? issue.path.join(" > ") : "";
    const hint =
      where.includes("stays") || issue?.message.includes("4")
        ? " Each guest needs exactly 4 stays, for the nights of 19, 20, 21 and 22 Dec."
        : "";
    return {
      ok: false,
      error: `The file does not match the room file format${where ? ` (problem at: ${where})` : ""}.${hint}`,
    };
  }
  return {
    ok: true,
    file: {
      exportedAt: parsed.data.exportedAt ?? null,
      guests: parsed.data.guests.map((g) => ({ ...g, stays: g.stays.map((s) => s.trim()) })),
      families: parsed.data.families,
      positions: parsed.data.roomPositions ?? null,
    },
  };
}

export type ExistingGuest = {
  known_name: string;
  official_name: string;
  family: string;
  room: string;
  room_type: string;
  stays: string[];
};

export type RoomFileSummary = {
  guests: number;
  families: number;
  rooms: number;
  positions: number | null;
  added: string[];
  removed: string[];
  changed: string[];
  unchanged: number;
};

function keyOf(known: string, official: string): string {
  return `${known.trim().toLowerCase()}|${official.trim().toLowerCase()}`;
}

/** Counts and a what-changed list, comparing the file with the guest list saved now. */
export function summariseRoomFile(
  file: RoomFile,
  existing: ReadonlyArray<ExistingGuest>,
): RoomFileSummary {
  const before = new Map(existing.map((g) => [keyOf(g.known_name, g.official_name), g]));
  const seen = new Set<string>();
  const added: string[] = [];
  const changed: string[] = [];
  let unchanged = 0;
  const rooms = new Set<string>();

  for (const g of file.guests) {
    g.stays.filter(Boolean).forEach((r) => rooms.add(r));
    if (g.room) rooms.add(g.room);
    const key = keyOf(g.known, g.official);
    seen.add(key);
    const old = before.get(key);
    if (!old) {
      added.push(`${g.known} (room ${g.room || "none"})`);
      continue;
    }
    const oldStays = formatStays(old.stays);
    const newStays = formatStays(g.stays);
    const same =
      old.room === g.room &&
      old.room_type === g.roomType &&
      old.family === g.family &&
      old.stays.join("|") === g.stays.join("|");
    if (same) unchanged += 1;
    else
      changed.push(
        `${g.known}: room ${old.room || "none"} (${oldStays}) to room ${g.room || "none"} (${newStays})`,
      );
  }

  const removed = existing
    .filter((g) => !seen.has(keyOf(g.known_name, g.official_name)))
    .map((g) => `${g.known_name} (room ${g.room || "none"})`);

  return {
    guests: file.guests.length,
    families: new Set(file.guests.map((g) => g.family).filter(Boolean)).size,
    rooms: rooms.size,
    positions: file.positions ? file.positions.length : null,
    added,
    removed,
    changed,
    unchanged,
  };
}
