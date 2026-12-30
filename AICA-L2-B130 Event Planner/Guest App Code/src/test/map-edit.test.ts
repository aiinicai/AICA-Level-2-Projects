import { describe, expect, it } from "vitest";

import { clampAngle, emptyPlan, planSave, toPercent, type EditPlace } from "@/lib/map-edit";

const box = { left: 100, top: 50, width: 800, height: 450 };

describe("toPercent", () => {
  it("converts a screen point into percentages of the picture", () => {
    expect(toPercent({ x: 500, y: 275 }, box)).toEqual({ x: 50, y: 50 });
    expect(toPercent({ x: 100, y: 50 }, box)).toEqual({ x: 0, y: 0 });
  });
  it("keeps the point on the map", () => {
    expect(toPercent({ x: 5000, y: -400 }, box)).toEqual({ x: 100, y: 0 });
  });
  it("does not break on an empty box", () => {
    expect(toPercent({ x: 10, y: 10 }, { left: 0, top: 0, width: 0, height: 0 })).toEqual({ x: 50, y: 50 });
  });
});

describe("clampAngle", () => {
  it("rounds and keeps the angle between -180 and 180", () => {
    expect(clampAngle(45.6)).toBe(46);
    expect(clampAngle(400)).toBe(180);
    expect(clampAngle(-400)).toBe(-180);
  });
});

describe("planSave", () => {
  it("saves a room whose angle changed", () => {
    const rooms = [{ room: "101", x: 10, y: 10, rotation: 0 }];
    const plan = planSave({ savedRooms: rooms, rooms: [{ room: "101", x: 10, y: 10, rotation: 30 }], savedPlaces: [], places: [] });
    expect(plan.roomUpserts).toEqual([{ room: "101", x: 10, y: 10, rotation: 30 }]);
  });
});

describe("planSave places", () => {
  const savedRooms = [{ room: "101", x: 10, y: 10, rotation: 0 }, { room: "102", x: 20, y: 20, rotation: 0 }];
  const savedPlaces = [{ id: "a", label: "Spa", note: "", x: 30, y: 30, rotation: 0 }, { id: "b", label: "Gate", note: "", x: 5, y: 5, rotation: 0 }];
  const same = (places: EditPlace[], rooms = savedRooms) => planSave({ savedRooms, rooms, savedPlaces, places });
  const keep: EditPlace[] = savedPlaces.map((p) => ({ ...p, isNew: false }));

  it("has nothing to save when nothing changed", () => {
    expect(emptyPlan(same(keep))).toBe(true);
  });
  it("saves only the rooms that moved, added or removed", () => {
    const plan = same(keep, [{ room: "101", x: 12, y: 10, rotation: 0 }, { room: "103", x: 40, y: 40, rotation: 0 }]);
    expect(plan.roomUpserts.map((r) => r.room)).toEqual(["101", "103"]);
    expect(plan.roomDeletes).toEqual(["102"]);
  });
  it("adds, moves, renames and deletes places", () => {
    const places: EditPlace[] = [
      { id: "a", label: "Spa Garden", note: "", x: 31, y: 30, rotation: 0, isNew: false },
      { id: "new-1", label: " Dinner ", note: "Sunset", x: 50, y: 50, rotation: 90, isNew: true },
    ];
    const plan = same(places);
    expect(plan.placeUpdates).toEqual([{ id: "a", label: "Spa Garden", note: "", x: 31, y: 30, rotation: 0 }]);
    expect(plan.placeInserts).toEqual([{ label: "Dinner", note: "Sunset", x: 50, y: 50, rotation: 90 }]);
    expect(plan.placeDeletes).toEqual(["b"]);
  });
  it("ignores a new place with no name", () => {
    const plan = same([...keep, { id: "new-2", label: "  ", note: "", x: 1, y: 1, rotation: 0, isNew: true }]);
    expect(plan.placeInserts).toEqual([]);
  });
});