import { z } from "zod";

import { resourceSchema } from "./songbook";
import { EMPTY_SPA, spaSchema } from "./spa";

/** The four nights of the stay, as day-of-December numbers. */
export const NIGHTS = [19, 20, 21, 22];
export const DAYS = ["2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22"];
export const WEDDING_DAY = "2026-12-21";
/** The wedding starts at 10:30 am India time (UTC+5:30), which is 05:00 UTC. */
export const WEDDING_START_MS = Date.UTC(2026, 11, 21, 5, 0);

export const guestSchema = z.object({
  id: z.string(),
  known_name: z.string(),
  official_name: z.string(),
  family: z.string(),
  room: z.string(),
  room_type: z.string(),
  stays: z.array(z.string()),
});
export type Guest = z.infer<typeof guestSchema>;

export const eventSchema = z.object({
  id: z.string(),
  day: z.string(),
  start_time: z.string(),
  end_time: z.string(),
  title: z.string(),
  place: z.string(),
  notes: z.string(),
  map_url: z.string(),
  /** A named place on the resort map, when the event is held at Nihari. */
  map_place_id: z.string().nullable().default(null),
});
export type WeddingEvent = z.infer<typeof eventSchema>;

export const announcementSchema = z.object({
  id: z.string(),
  title: z.string(),
  body: z.string(),
  created_at: z.string(),
  image_url: z.string().nullable().default(null),
});
export type Announcement = z.infer<typeof announcementSchema>;

export const dishSchema = z.object({ name: z.string(), veg: z.boolean() });
export const courseSchema = z.object({ name: z.string(), dishes: z.array(dishSchema) });
export const coursesSchema = z.array(courseSchema);
export type Dish = z.infer<typeof dishSchema>;
export type Course = z.infer<typeof courseSchema>;

export const mealSchema = z.object({
  id: z.string(),
  tab: z.string(),
  title: z.string(),
  time_text: z.string(),
  place: z.string(),
  note: z.string(),
  courses: coursesSchema,
  file_url: z.string().nullable(),
  file_name: z.string().nullable(),
});
export type Meal = z.infer<typeof mealSchema>;

export const infoItemSchema = z.object({ label: z.string(), value: z.string() });
export const infoItemsSchema = z.array(infoItemSchema);
export type InfoItem = z.infer<typeof infoItemSchema>;
export const INFO_KINDS = ["text", "contacts", "list", "faq"];
export const infoSectionSchema = z.object({
  id: z.string(),
  title: z.string(),
  kind: z.string(),
  body: z.string(),
  items: infoItemsSchema,
});
export type InfoSection = z.infer<typeof infoSectionSchema>;

export const placeSchema = z.object({
  key: z.string(),
  name: z.string(),
  address: z.string(),
  maps_url: z.string(),
});
export type Place = z.infer<typeof placeSchema>;

export const mapPlaceSchema = z.object({ id: z.string(), label: z.string(), note: z.string(), x: z.number(), y: z.number(), rotation: z.number().default(0) });
export type MapPlace = z.infer<typeof mapPlaceSchema>;

export const positionSchema = z.object({ room: z.string(), x: z.number(), y: z.number(), rotation: z.number().default(0) });
export type RoomPosition = z.infer<typeof positionSchema>;

export const signupSchema = z.object({
  guest_id: z.string().nullable(),
  traveller_name: z.string(),
  party_size: z.number(),
  whatsapp: z.string(),
});
export type TransportSignup = z.infer<typeof signupSchema>;

export const bundleSchema = z.object({
  fetchedAt: z.string(),
  guests: z.array(guestSchema),
  events: z.array(eventSchema),
  announcements: z.array(announcementSchema),
  meals: z.array(mealSchema),
  resources: z.array(resourceSchema).default([]),
  info: z.array(infoSectionSchema),
  places: z.array(placeSchema),
  positions: z.array(positionSchema),
  mapPlaces: z.array(mapPlaceSchema).default([]),
  spa: spaSchema.default(EMPTY_SPA),
  settings: z.object({
    whatsapp_group_link: z.string(),
    parking_notes: z.string(),
    allergy_note: z.string(),
  }),
  transport: z.object({
    signup: signupSchema.nullable(),
    messages: z.array(announcementSchema),
  }),
});
export type GuestBundle = z.infer<typeof bundleSchema>;

/** A WhatsApp number: optional +, 8 to 15 digits, spaces and dashes allowed. */
export function isValidWhatsapp(value: string): boolean {
  const trimmed = value.trim();
  if (!/^\+?[0-9 ()-]+$/.test(trimmed)) return false;
  const digits = trimmed.replace(/\D/g, "");
  return digits.length >= 8 && digits.length <= 15;
}

/** Server-checked transport rules shared with tests. The traveller name is optional. */
export const transportInputSchema = z.object({
  guestId: z.uuid().nullable(),
  partySize: z.number().int().min(1).max(30),
  whatsapp: z.string().max(30).refine(isValidWhatsapp),
  numberConfirmed: z.literal(true),
});

type Segment = { from: number; to: number; room: string };

function staySegments(stays: ReadonlyArray<string>): Segment[] {
  const segments: Segment[] = [];
  NIGHTS.forEach((night, i) => {
    const room = (stays[i] ?? "").trim();
    if (!room) return;
    const last = segments.at(-1);
    if (last && last.room === room && last.to === night - 1) last.to = night;
    else segments.push({ from: night, to: night, room });
  });
  return segments;
}

function range(s: Segment): string {
  return s.from === s.to ? String(s.from) : `${s.from}-${s.to}`;
}

/**
 * Nights a guest stays, e.g. "19-22". When they change room it names the room for each
 * stretch: "19-21 in 205, 22 in 211".
 */
export function formatStays(stays: ReadonlyArray<string>): string {
  const segments = staySegments(stays);
  if (segments.length === 0) return "Not staying";
  const rooms = new Set(segments.map((s) => s.room));
  if (rooms.size === 1) return segments.map(range).join(", ");
  return segments.map((s) => `${range(s)} in ${s.room}`).join(", ");
}

/** True for a guest who has no room on any night: they come for the events but do not stay at the resort. */
export function notAtResort(guest: Pick<Guest, "room" | "stays">): boolean {
  return roomsOf(guest).length === 0;
}

export const NOT_AT_RESORT = "Not staying at the resort";

/** Every room a guest sleeps in, in night order, without repeats. */
export function roomsOf(guest: Pick<Guest, "room" | "stays">): string[] {
  const rooms = staySegments(guest.stays).map((s) => s.room);
  if (rooms.length === 0 && guest.room) rooms.push(guest.room);
  return [...new Set(rooms)];
}

/** Matches known name or official name, partial text, any letter case. Empty text returns all. */
export function searchGuests(guests: ReadonlyArray<Guest>, text: string): Guest[] {
  const q = text.trim().toLowerCase();
  const sorted = guests.toSorted((a, b) => a.known_name.localeCompare(b.known_name));
  if (!q) return sorted;
  return sorted.filter(
    (g) => g.known_name.toLowerCase().includes(q) || g.official_name.toLowerCase().includes(q),
  );
}

/** Other guests who share a room with this guest on at least one night. */
export function roommates(guest: Guest, guests: ReadonlyArray<Guest>): Guest[] {
  return guests.filter(
    (other) =>
      other.id !== guest.id &&
      NIGHTS.some((_, i) => {
        const mine = (guest.stays[i] ?? "").trim();
        return mine !== "" && mine === (other.stays[i] ?? "").trim();
      }),
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

function dayParts(day: string): { y: number; m: number; d: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) return null;
  return { y: Number(match[1]), m: Number(match[2]), d: Number(match[3]) };
}

/** "2026-12-19" becomes "19 Dec". */
export function dayLabel(day: string): string {
  const p = dayParts(day);
  if (!p) return day;
  return `${p.d} ${MONTHS[p.m - 1] ?? ""}`;
}

/** "2026-12-19" becomes "Saturday 19 Dec". */
export function dayLongLabel(day: string): string {
  const p = dayParts(day);
  if (!p) return day;
  const weekday = WEEKDAYS[new Date(Date.UTC(p.y, p.m - 1, p.d)).getUTCDay()] ?? "";
  return `${weekday} ${dayLabel(day)}`;
}

/** "14:00" becomes "2:00 pm". Anything else is returned unchanged. */
export function formatTime(time: string): string {
  const match = /^(\d{1,2}):(\d{2})/.exec(time);
  if (!match) return time;
  const h = Number(match[1]);
  const suffix = h >= 12 ? "pm" : "am";
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${match[2]} ${suffix}`;
}

export function timeRange(start: string, end: string): string {
  if (!start) return "All day";
  return end ? `${formatTime(start)} to ${formatTime(end)}` : formatTime(start);
}

/** Calendar date in India for a moment in time, as YYYY-MM-DD. */
export function indiaDate(ms: number): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(ms));
}

/** "Your room" line for the Home page, e.g. "214, Pool Cottage, 19-22 Dec". */
export function roomLine(guest: Guest): string {
  const rooms = roomsOf(guest);
  const stays = formatStays(guest.stays);
  const first = rooms.length > 1 ? stays : `${stays} Dec`;
  const room = rooms.length > 1 ? `${rooms.join(" then ")}` : (rooms[0] ?? guest.room);
  return [room, guest.room_type, first].filter(Boolean).join(", ");
}

/** The saved Google Maps link, or a search link built from the address. */
export function mapsLink(place: Pick<Place, "maps_url" | "address">): string {
  if (place.maps_url.trim()) return place.maps_url.trim();
  if (!place.address.trim()) return "";
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(place.address.trim())}`;
}

export function formatWhen(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    timeZone: "Asia/Kolkata",
  }).format(date);
}
