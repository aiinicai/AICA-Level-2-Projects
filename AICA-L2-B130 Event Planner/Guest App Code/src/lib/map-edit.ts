export type Pct = { x: number; y: number };
export type Box = { left: number; top: number; width: number; height: number };

export type RoomPin = { room: string; x: number; y: number; rotation: number };
export type EditPlace = { id: string; label: string; note: string; x: number; y: number; rotation: number; isNew: boolean };
export type SavedPlace = { id: string; label: string; note: string; x: number; y: number; rotation: number };

/** Keeps a turn angle a whole number of degrees between -180 and 180. */
export function clampAngle(n: number): number {
  return Math.min(180, Math.max(-180, Math.round(n)));
}

const round1 = (n: number): number => Math.round(n * 10) / 10;
const clamp = (n: number): number => Math.min(100, Math.max(0, n));

/** Turns a screen point into percentages of the map picture, one decimal, kept on the map. */
export function toPercent(point: { x: number; y: number }, box: Box): Pct {
  if (box.width <= 0 || box.height <= 0) return { x: 50, y: 50 };
  return {
    x: clamp(round1(((point.x - box.left) / box.width) * 100)),
    y: clamp(round1(((point.y - box.top) / box.height) * 100)),
  };
}

export type SavePlan = {
  roomUpserts: RoomPin[];
  roomDeletes: string[];
  placeInserts: { label: string; note: string; x: number; y: number; rotation: number }[];
  placeUpdates: SavedPlace[];
  placeDeletes: string[];
};

export function emptyPlan(plan: SavePlan): boolean {
  return Object.values(plan).every((list) => list.length === 0);
}

/** What has to be written to the database so it matches what is on screen. */
export function planSave(input: {
  savedRooms: ReadonlyArray<RoomPin>;
  rooms: ReadonlyArray<RoomPin>;
  savedPlaces: ReadonlyArray<SavedPlace>;
  places: ReadonlyArray<EditPlace>;
}): SavePlan {
  const before = new Map(input.savedRooms.map((r) => [r.room, r]));
  const now = new Map(input.rooms.map((r) => [r.room, r]));
  const roomUpserts = input.rooms.filter((r) => {
    const old = before.get(r.room);
    return !old || old.x !== r.x || old.y !== r.y || old.rotation !== r.rotation;
  });
  const roomDeletes = input.savedRooms.filter((r) => !now.has(r.room)).map((r) => r.room);

  const savedById = new Map(input.savedPlaces.map((p) => [p.id, p]));
  const keptIds = new Set(input.places.filter((p) => !p.isNew).map((p) => p.id));
  const placeInserts = input.places
    .filter((p) => p.isNew && p.label.trim())
    .map((p) => ({ label: p.label.trim(), note: p.note.trim(), x: p.x, y: p.y, rotation: p.rotation }));
  const placeUpdates = input.places.flatMap((p) => {
    const old = savedById.get(p.id);
    if (p.isNew || !old) return [];
    const next = { id: p.id, label: p.label.trim(), note: p.note.trim(), x: p.x, y: p.y, rotation: p.rotation };
    const same = old.label === next.label && old.note === next.note && old.x === next.x && old.y === next.y && old.rotation === next.rotation;
    return same || !next.label ? [] : [next];
  });
  const placeDeletes = input.savedPlaces.filter((p) => !keptIds.has(p.id)).map((p) => p.id);
  return { roomUpserts, roomDeletes, placeInserts, placeUpdates, placeDeletes };
}