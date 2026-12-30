import { supabaseAdmin } from "@/integrations/supabase/client.server";

import { EMPTY_SPA, facilitiesSchema } from "./spa";
import { demoBundle, DEMO_CODE, DEMO_TOKEN } from "./demo-bundle";
import { bundleSchema, coursesSchema, infoItemsSchema, type GuestBundle } from "./wedding";

const BUCKET = "wedding-files";
/** DEMO COPY: every function below answers from demo-bundle.ts and never touches a database. */
const DEMO_MODE = true;

export async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function sameText(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function normaliseCode(code: string): string {
  return code.trim().toUpperCase();
}

function fail(what: string, error: { message: string }): never {
  console.error(`[guest] ${what}: ${error.message}`);
  throw new Error("The wedding app could not reach its data. Please try again.");
}

/** Checks the shared wedding code. On a match, issues a device pass and returns it. */
export async function openSession(code: string): Promise<string | null> {
  // DEMO COPY: no database. The wedding code is DEMO.
  if (DEMO_MODE) return code.trim().toUpperCase() === DEMO_CODE ? DEMO_TOKEN : null;
  const { data, error } = await supabaseAdmin.from("settings").select("wedding_code").maybeSingle();
  if (error) fail("read code", error);
  const expected = data?.wedding_code ?? "";
  if (!expected.trim()) return null;
  const [given, wanted] = await Promise.all([
    sha256Hex(normaliseCode(code)),
    sha256Hex(normaliseCode(expected)),
  ]);
  if (!sameText(given, wanted)) return null;

  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const token = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  const insert = await supabaseAdmin
    .from("guest_sessions")
    .insert({ token_hash: await sha256Hex(token) });
  if (insert.error) fail("create session", insert.error);
  return token;
}

/** The device's session for a pass, or null when the pass is unknown. */
export async function sessionIdFor(token: string): Promise<string | null> {
  if (DEMO_MODE) return token === DEMO_TOKEN ? "demo-session" : null;
  const { data, error } = await supabaseAdmin
    .from("guest_sessions")
    .select("id")
    .eq("token_hash", await sha256Hex(token))
    .maybeSingle();
  if (error) fail("read session", error);
  return data?.id ?? null;
}

export async function signedUrls(
  paths: string[],
  bucket: string = BUCKET,
  seconds: number = 60 * 60 * 24 * 7,
): Promise<Map<string, string>> {
  const urls = new Map<string, string>();
  if (paths.length === 0) return urls;
  const { data, error } = await supabaseAdmin.storage
    .from(bucket)
    .createSignedUrls(paths, seconds);
  if (error) {
    console.error(`[guest] sign menu files: ${error.message}`);
    return urls;
  }
  const serverBase = (process.env["SUPABASE_URL"] ?? "").replace(/\/+$/, "");
  const publicBase = (process.env["VITE_SUPABASE_URL"] ?? "").replace(/\/+$/, "");
  for (const item of data) {
    if (!item.path || !item.signedUrl) continue;
    const url =
      publicBase && serverBase && item.signedUrl.startsWith(serverBase)
        ? publicBase + item.signedUrl.slice(serverBase.length)
        : item.signedUrl;
    urls.set(item.path, url);
  }
  return urls;
}

/**
 * Everything a guest may read. WhatsApp numbers of other guests never leave the server, and
 * transport messages are included only when this device has a transport sign-up.
 */
export async function loadBundle(sessionId: string): Promise<GuestBundle> {
  if (DEMO_MODE) return { ...demoBundle, fetchedAt: new Date().toISOString() } as GuestBundle;
  const db = supabaseAdmin;
  const [guests, events, announcements, meals, info, places, positions, settings, signup, resources] =
    await Promise.all([
      db
        .from("guests")
        .select("id, known_name, official_name, family, room, room_type, stays")
        .order("known_name"),
      db
        .from("events")
        .select("id, day, start_time, end_time, title, place, notes, map_url, map_place_id")
        .order("day")
        .order("start_time"),
      db
        .from("announcements")
        .select("id, title, body, created_at, image_path")
        .eq("audience", "everyone")
        .order("created_at", { ascending: false }),
      db
        .from("meals")
        .select("id, tab, title, time_text, place, note, courses, file_path, file_name")
        .order("sort")
        .order("created_at"),
      db.from("info_sections").select("id, title, kind, body, items").order("sort"),
      db.from("getting_there").select("key, name, address, maps_url"),
      db.from("room_positions").select("room, x, y, rotation"),
      db
        .from("settings")
        .select("whatsapp_group_link, parking_notes, allergy_note")
        .maybeSingle(),
      db
        .from("transport_signups")
        .select("guest_id, traveller_name, party_size, whatsapp")
        .eq("session_id", sessionId)
        .maybeSingle(),
      db.from("resources").select("id, section, title, body, event_id, file_path, file_name").order("sort").order("created_at"),
    ]);
  if (resources.error) fail("resources", resources.error);
  if (guests.error) fail("guests", guests.error);
  if (events.error) fail("events", events.error);
  if (announcements.error) fail("announcements", announcements.error);
  if (meals.error) fail("meals", meals.error);
  if (info.error) fail("info", info.error);
  if (places.error) fail("places", places.error);
  if (positions.error) fail("positions", positions.error);
  if (settings.error) fail("settings", settings.error);
  if (signup.error) fail("signup", signup.error);

  const mapPlaces = await db.from("map_places").select("id, label, note, x, y, rotation").order("created_at");
  if (mapPlaces.error) fail("map places", mapPlaces.error);

  // A missing or unreadable spa row must never stop guests from loading the rest of the app.
  const spaRow = await db
    .from("spa")
    .select("intro, location, hours, contact_name, contact_phone, contact_whatsapp, facilities, file_path, file_name")
    .maybeSingle();
  if (spaRow.error) console.error(`[guest] spa: ${spaRow.error.message}`);

  let messages: GuestBundle["transport"]["messages"] = [];
  if (signup.data) {
    const transport = await db
      .from("announcements")
      .select("id, title, body, created_at")
      .eq("audience", "transport")
      .order("created_at", { ascending: false });
    if (transport.error) fail("transport messages", transport.error);
    messages = transport.data.map((m) => ({ ...m, image_url: null }));
  }

  const filePaths = [
    ...[...meals.data, ...resources.data].flatMap((m) => (m.file_path ? [m.file_path] : [])),
    ...announcements.data.flatMap((a) => (a.image_path ? [a.image_path] : [])),
    ...(spaRow.data?.file_path ? [spaRow.data.file_path] : []),
  ];
  const urls = await signedUrls(filePaths);

  return bundleSchema.parse({
    fetchedAt: new Date().toISOString(),
    guests: guests.data,
    events: events.data,
    announcements: announcements.data.map((a) => ({
      id: a.id,
      title: a.title,
      body: a.body,
      created_at: a.created_at,
      image_url: a.image_path ? (urls.get(a.image_path) ?? null) : null,
    })),
    meals: meals.data.map((m) => ({
      id: m.id,
      tab: m.tab,
      title: m.title,
      time_text: m.time_text,
      place: m.place,
      note: m.note,
      courses: coursesSchema.safeParse(m.courses).data ?? [],
      file_url: m.file_path ? (urls.get(m.file_path) ?? null) : null,
      file_name: m.file_name,
    })),
    resources: resources.data.map((x) => ({
      id: x.id,
      section: x.section,
      title: x.title,
      body: x.body,
      event_id: x.event_id,
      file_name: x.file_name,
      file_url: x.file_path ? (urls.get(x.file_path) ?? null) : null,
    })),
    info: info.data.map((s) => ({ ...s, items: infoItemsSchema.safeParse(s.items).data ?? [] })),
    places: places.data,
    positions: positions.data.map((p) => ({ room: p.room, x: p.x, y: p.y, rotation: p.rotation })),
    mapPlaces: mapPlaces.data,
    spa: spaRow.data
      ? {
          intro: spaRow.data.intro,
          location: spaRow.data.location,
          hours: spaRow.data.hours,
          contact_name: spaRow.data.contact_name,
          contact_phone: spaRow.data.contact_phone,
          contact_whatsapp: spaRow.data.contact_whatsapp,
          facilities: facilitiesSchema.safeParse(spaRow.data.facilities).data ?? [],
          file_name: spaRow.data.file_name,
          file_url: spaRow.data.file_path ? (urls.get(spaRow.data.file_path) ?? null) : null,
        }
      : EMPTY_SPA,
    settings: settings.data ?? { whatsapp_group_link: "", parking_notes: "", allergy_note: "" },
    transport: { signup: signup.data, messages },
  });
}

export async function upsertTransport(
  sessionId: string,
  input: { guestId: string | null; partySize: number; whatsapp: string },
): Promise<void> {
  if (DEMO_MODE) return;
  let travellerName = "";
  let guestId: string | null = null;
  if (input.guestId) {
    const guest = await supabaseAdmin
      .from("guests")
      .select("id, known_name")
      .eq("id", input.guestId)
      .maybeSingle();
    if (guest.error) fail("transport guest", guest.error);
    if (guest.data) {
      guestId = guest.data.id;
      travellerName = guest.data.known_name;
    }
  }
  const { error } = await supabaseAdmin.from("transport_signups").upsert(
    {
      session_id: sessionId,
      guest_id: guestId,
      traveller_name: travellerName,
      party_size: input.partySize,
      whatsapp: input.whatsapp.trim(),
      updated_at: new Date().toISOString(),
    },
    { onConflict: "session_id" },
  );
  if (error) fail("save transport", error);
}

export async function removeTransport(sessionId: string): Promise<void> {
  if (DEMO_MODE) return;
  const { error } = await supabaseAdmin
    .from("transport_signups")
    .delete()
    .eq("session_id", sessionId);
  if (error) fail("remove transport", error);
}

export async function addFeedback(name: string, message: string): Promise<void> {
  if (DEMO_MODE) return;
  const { error } = await supabaseAdmin
    .from("feedback")
    .insert({ name: name.trim(), message: message.trim() });
  if (error) fail("save feedback", error);
}
