import { buildPushHTTPRequest } from "@pushforge/builder";

import { supabaseAdmin } from "@/integrations/supabase/client.server";

import { isPushServiceUrl } from "./push-url";

/** How many phones one server call reaches; keeps each call small enough for the hosting limits. */
export const PUSH_BATCH_SIZE = 25;

const CONTACT = "https://wedding.elimullil.com";
const ALERT_LIFETIME_SECONDS = 4 * 60 * 60;

export type PushInput = { endpoint: string; p256dh: string; auth: string };
export type PushAudience = "everyone" | "transport";
export type BatchResult = { sent: number; failed: number; removed: number; total: number; done: boolean };

function fail(what: string, error: { message: string }): never {
  console.error(`[push] ${what}: ${error.message}`);
  throw new Error("Alerts could not be updated. Please try again.");
}

export async function savePush(sessionId: string, input: PushInput): Promise<boolean> {
  if (!isPushServiceUrl(input.endpoint)) return false;
  const { error } = await supabaseAdmin
    .from("push_subscriptions")
    .upsert(
      { session_id: sessionId, endpoint: input.endpoint, p256dh: input.p256dh, auth: input.auth },
      { onConflict: "endpoint" },
    );
  if (error) fail("save subscription", error);
  return true;
}

export async function dropPush(sessionId: string, endpoint: string): Promise<void> {
  const { error } = await supabaseAdmin
    .from("push_subscriptions")
    .delete()
    .eq("session_id", sessionId)
    .eq("endpoint", endpoint);
  if (error) fail("remove subscription", error);
}

/** Sends one alert to one phone. Returns "gone" when the phone's address is no longer valid. */
async function deliver(
  privateKey: string,
  sub: PushInput,
  payload: { title: string; body: string; url: string; tag: string },
): Promise<"ok" | "gone" | "failed"> {
  try {
    const { endpoint, headers, body } = await buildPushHTTPRequest({
      privateJWK: privateKey,
      subscription: { endpoint: sub.endpoint, keys: { p256dh: sub.p256dh, auth: sub.auth } },
      message: { payload, adminContact: CONTACT, options: { ttl: ALERT_LIFETIME_SECONDS, urgency: "high" } },
    });
    const response = await fetch(endpoint, { method: "POST", headers, body });
    if (response.ok) return "ok";
    return response.status === 404 || response.status === 410 ? "gone" : "failed";
  } catch (error) {
    console.error("[push] deliver", error instanceof Error ? error.message : "unknown");
    return "failed";
  }
}

/** Sends the alert to one batch of subscribed phones and tidies up addresses that no longer work. */
export async function sendBatch(
  audience: PushAudience,
  batch: number,
  payload: { title: string; body: string; url: string; tag: string },
): Promise<BatchResult> {
  const privateKey = process.env["VAPID_PRIVATE_KEY"];
  if (!privateKey) throw new Error("Alerts are not switched on yet: the notification key is missing in Secrets.");

  let sessionIds: string[] | null = null;
  if (audience === "transport") {
    const signups = await supabaseAdmin.from("transport_signups").select("session_id");
    if (signups.error) fail("read transport list", signups.error);
    sessionIds = signups.data.map((row) => row.session_id);
    if (sessionIds.length === 0) return { sent: 0, failed: 0, removed: 0, total: 0, done: true };
  }

  const from = batch * PUSH_BATCH_SIZE;
  let query = supabaseAdmin
    .from("push_subscriptions")
    .select("id, endpoint, p256dh, auth", { count: "exact" })
    .order("created_at", { ascending: true })
    .order("id", { ascending: true })
    .range(from, from + PUSH_BATCH_SIZE - 1);
  if (sessionIds) query = query.in("session_id", sessionIds);
  const { data, error, count } = await query;
  if (error) fail("read subscriptions", error);
  const total = count ?? data.length;

  const results = await Promise.all(data.map((sub) => deliver(privateKey, sub, payload)));
  const goneIds = data.filter((_, i) => results[i] === "gone").map((sub) => sub.id);
  if (goneIds.length > 0) {
    const cleanup = await supabaseAdmin.from("push_subscriptions").delete().in("id", goneIds);
    if (cleanup.error) console.error("[push] cleanup", cleanup.error.message);
  }
  return {
    sent: results.filter((r) => r === "ok").length,
    failed: results.filter((r) => r === "failed").length,
    removed: goneIds.length,
    total,
    done: from + data.length >= total,
  };
}

/** Sends one alert to every phone registered by one guest session. Returns how many were reached. */
export async function sendToSession(
  sessionId: string,
  payload: { title: string; body: string; url: string; tag: string },
): Promise<number> {
  const privateKey = process.env["VAPID_PRIVATE_KEY"];
  if (!privateKey) return 0;
  const { data, error } = await supabaseAdmin
    .from("push_subscriptions")
    .select("id, endpoint, p256dh, auth")
    .eq("session_id", sessionId);
  if (error) fail("read subscriptions", error);
  const results = await Promise.all(data.map((sub) => deliver(privateKey, sub, payload)));
  const goneIds = data.filter((_, i) => results[i] === "gone").map((sub) => sub.id);
  if (goneIds.length > 0) await supabaseAdmin.from("push_subscriptions").delete().in("id", goneIds);
  return results.filter((r) => r === "ok").length;
}

/** Sends one alert to every registered organiser and host phone. Returns how many were reached. */
export async function sendToStaff(payload: { title: string; body: string; url: string; tag: string }): Promise<number> {
  const privateKey = process.env["VAPID_PRIVATE_KEY"];
  if (!privateKey) return 0;
  const { data, error } = await supabaseAdmin
    .from("staff_push_subscriptions")
    .select("id, endpoint, p256dh, auth")
    .limit(200);
  if (error) fail("read staff subscriptions", error);
  const results = await Promise.all(data.map((sub) => deliver(privateKey, sub, payload)));
  const goneIds = data.filter((_, i) => results[i] === "gone").map((sub) => sub.id);
  if (goneIds.length > 0) await supabaseAdmin.from("staff_push_subscriptions").delete().in("id", goneIds);
  return results.filter((r) => r === "ok").length;
}