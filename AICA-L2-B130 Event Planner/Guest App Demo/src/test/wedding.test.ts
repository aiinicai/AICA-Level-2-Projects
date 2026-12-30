import { describe, expect, it } from "vitest";

import { buildIcs, toCsv } from "@/lib/calendar";
import { parseRoomFile, summariseRoomFile } from "@/lib/room-file";
import {
  formatStays,
  isValidWhatsapp,
  mapsLink,
  roommates,
  searchGuests,
  transportInputSchema,
  type Guest,
} from "@/lib/wedding";

function guest(known: string, official: string, room: string, stays: string[]): Guest {
  return {
    id: known,
    known_name: known,
    official_name: official,
    family: "Menon",
    room,
    room_type: "Pool Cottage",
    stays,
  };
}

const anu = guest("Anu", "Anu Menon", "214", ["214", "214", "214", "214"]);
const tina = guest("Tina", "Christina Thomas", "205", ["205", "205", "205", "211"]);
const jacob = guest("Jacob", "Jacob Varghese", "211", ["211", "211", "211", "211"]);
const leela = guest("Leela", "Leela Varghese", "211", ["", "211", "211", "211"]);

describe("nights shown for a guest", () => {
  it("shows one range when the guest keeps one room", () => {
    expect(formatStays(["214", "214", "214", "214"])).toBe("19-22");
  });
  it("names the room for each stretch when the guest moves", () => {
    expect(formatStays(["205", "205", "205", "211"])).toBe("19-21 in 205, 22 in 211");
  });
  it("leaves out nights with an empty entry", () => {
    expect(formatStays(["", "211", "211", "211"])).toBe("20-22");
    expect(formatStays(["101", "101", "", ""])).toBe("19-20");
  });
});

describe("Find search", () => {
  const all = [anu, tina, jacob, leela];
  it("matches the known name or the official name, partial and in any case", () => {
    expect(searchGuests(all, "TIN").map((g) => g.known_name)).toEqual(["Tina"]);
    expect(searchGuests(all, "christ").map((g) => g.known_name)).toEqual(["Tina"]);
    expect(searchGuests(all, "varghese").map((g) => g.known_name)).toEqual(["Jacob", "Leela"]);
  });
  it("lists who shares a room on the same night", () => {
    expect(roommates(tina, all).map((g) => g.known_name)).toEqual(["Jacob", "Leela"]);
    expect(roommates(anu, all)).toEqual([]);
  });
});

describe("room file", () => {
  const text = JSON.stringify({
    version: 1,
    exportedAt: "2026-12-01T10:00:00Z",
    guests: [
      { known: "Anu", official: "Anu Menon", family: "Menon", room: "214", roomType: "Pool Cottage", stays: ["214", "214", "214", "214"] },
      { known: "Tina", official: "Christina Thomas", family: "Thomas", room: "205", roomType: "Superior Room", stays: ["205", "205", "", ""] },
    ],
    roomPositions: [{ room: "214", x: 64.7, y: 25.6 }],
  });

  it("reads guests and the optional room positions", () => {
    const result = parseRoomFile(text);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.file.guests).toHaveLength(2);
    expect(result.file.positions).toEqual([{ room: "214", x: 64.7, y: 25.6 }]);
  });

  it("keeps saved pins when the file has no roomPositions", () => {
    const result = parseRoomFile(JSON.stringify({ version: 1, guests: JSON.parse(text).guests }));
    expect(result.ok && result.file.positions).toBe(null);
  });

  it("rejects a guest without exactly four stays", () => {
    const bad = JSON.stringify({ version: 1, guests: [{ known: "Anu", stays: ["214"] }] });
    expect(parseRoomFile(bad).ok).toBe(false);
    expect(parseRoomFile("not json").ok).toBe(false);
  });

  it("counts what the upload adds, removes and changes", () => {
    const result = parseRoomFile(text);
    if (!result.ok) throw new Error("expected a valid file");
    const existing = [
      { known_name: "Anu", official_name: "Anu Menon", family: "Menon", room: "214", room_type: "Pool Cottage", stays: ["214", "214", "214", "214"] },
      { known_name: "Jacob", official_name: "Jacob Varghese", family: "Varghese", room: "211", room_type: "Garden Cottage", stays: ["211", "211", "211", "211"] },
    ];
    const summary = summariseRoomFile(result.file, existing);
    expect(summary.guests).toBe(2);
    expect(summary.families).toBe(2);
    expect(summary.rooms).toBe(2);
    expect(summary.positions).toBe(1);
    expect(summary.unchanged).toBe(1);
    expect(summary.added).toEqual(["Tina (room 205)"]);
    expect(summary.removed).toEqual(["Jacob (room 211)"]);
  });
});

describe("links and exports", () => {
  it("uses the saved Google Maps link, or searches the address", () => {
    expect(mapsLink({ maps_url: "https://maps.app.goo.gl/x", address: "A" })).toBe("https://maps.app.goo.gl/x");
    expect(mapsLink({ maps_url: "", address: "Nihara Resort, Kadamakudy" })).toBe(
      "https://www.google.com/maps/search/?api=1&query=Nihara%20Resort%2C%20Kadamakudy",
    );
  });

  it("writes calendar times in India time", () => {
    const ics = buildIcs(
      [{ id: "e1", day: "2026-12-20", start_time: "10:00", end_time: "11:30", title: "Wedding ceremony", place: "Venue", notes: "Formal", map_url: "", map_place_id: null }],
      new Date("2026-12-01T00:00:00Z"),
    );
    expect(ics).toContain("DTSTART:20261220T043000Z");
    expect(ics).toContain("DTEND:20261220T060000Z");
    expect(ics).toContain("SUMMARY:Wedding ceremony");
  });

  it("accepts real WhatsApp numbers only", () => {
    expect(isValidWhatsapp("+91 98470 12345")).toBe(true);
    expect(isValidWhatsapp("12345")).toBe(false);
    expect(isValidWhatsapp("call me")).toBe(false);
  });

  it("quotes CSV cells", () => {
    expect(toCsv([["Name", "Number"], ['An "A" u', "+91 98470 12345"]])).toBe(
      '"Name","Number"\r\n"An ""A"" u","+91 98470 12345"\r\n',
    );
    expect(toCsv([["=SUM(A1)"]])).toBe('"\'=SUM(A1)"\r\n');
  });
});


describe("transport confirmation rules", () => {
  const valid = { guestId: null, partySize: 1, whatsapp: "+91 98470 12345", numberConfirmed: true };
  it("requires the checkbox confirming the WhatsApp number", () => {
    expect(transportInputSchema.safeParse({ ...valid, numberConfirmed: false }).success).toBe(false);
    expect(transportInputSchema.safeParse({ ...valid, numberConfirmed: undefined }).success).toBe(false);
    expect(transportInputSchema.safeParse(valid).success).toBe(true);
  });
  it("requires a valid WhatsApp number", () => {
    expect(transportInputSchema.safeParse({ ...valid, whatsapp: "12345" }).success).toBe(false);
    expect(transportInputSchema.safeParse({ ...valid, whatsapp: "" }).success).toBe(false);
  });
  it("requires a positive whole number of people", () => {
    expect(transportInputSchema.safeParse({ ...valid, partySize: 0 }).success).toBe(false);
    expect(transportInputSchema.safeParse({ ...valid, partySize: 1.5 }).success).toBe(false);
    expect(transportInputSchema.safeParse({ ...valid, partySize: 2 }).success).toBe(true);
  });
  it("allows the guest name to be left unpicked", () => {
    expect(transportInputSchema.safeParse(valid).success).toBe(true);
  });
});

describe("room file family amounts", () => {
  const guest = { known: "Ann", official: "Ann Lee", family: "Lee", room: "101", roomType: "Deluxe", stays: ["101", "101", "101", "101"] };

  it("reads family invoice amounts from a version 2 file", () => {
    const result = parseRoomFile(JSON.stringify({ version: 2, guests: [guest], families: [{ name: "Lee", head: "Ann Lee", due: 52000, received: 20000 }] }));
    expect(result.ok && result.file.families).toEqual([{ name: "Lee", head: "Ann Lee", due: 52000, received: 20000 }]);
  });

  it("still reads an older file with no family amounts", () => {
    const result = parseRoomFile(JSON.stringify({ version: 1, guests: [guest] }));
    expect(result.ok && result.file.families).toEqual([]);
  });

  it("refuses a negative amount", () => {
    const result = parseRoomFile(JSON.stringify({ version: 2, guests: [guest], families: [{ name: "Lee", due: -5, received: 0 }] }));
    expect(result.ok).toBe(false);
  });
});