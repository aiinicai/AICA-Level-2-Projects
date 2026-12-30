import { supabaseAdmin } from "@/integrations/supabase/client.server";

import { MESSAGES_PER_HOUR, type ThreadMessage } from "./messages";

function fail(what: string, error: { message: string }): never {
  console.error(`[messages] ${what}: ${error.message}`);
  throw new Error("The wedding app could not reach its data. Please try again.");
}

/** This phone's conversation. Reading it marks the replies as read. */
export async function guestThread(sessionId: string): Promise<ThreadMessage[]> {
  const { data, error } = await supabaseAdmin
    .from("messages")
    .select("id, from_staff, sender_name, body, created_at")
    .eq("session_id", sessionId)
    .order("created_at", { ascending: true })
    .limit(300);
  if (error) fail("read thread", error);
  const unread = await supabaseAdmin
    .from("messages")
    .update({ read_by_guest: true })
    .eq("session_id", sessionId)
    .eq("from_staff", true)
    .eq("read_by_guest", false);
  if (unread.error) fail("mark read", unread.error);
  return data.map((m) => ({ id: m.id, fromStaff: m.from_staff, sender: m.sender_name, body: m.body, at: m.created_at }));
}

/** Adds a guest's message. Returns null when this phone has sent too many in the last hour, else the sender's name. */
export async function guestSend(sessionId: string, body: string): Promise<{ name: string } | null> {
  const since = new Date(Date.now() - 60 * 60_000).toISOString();
  const recent = await supabaseAdmin
    .from("messages")
    .select("id", { count: "exact", head: true })
    .eq("session_id", sessionId)
    .eq("from_staff", false)
    .gte("created_at", since);
  if (recent.error) fail("count recent", recent.error);
  if ((recent.count ?? 0) >= MESSAGES_PER_HOUR) return null;

  const session = await supabaseAdmin
    .from("guest_sessions")
    .select("picked_name, picked_family")
    .eq("id", sessionId)
    .maybeSingle();
  if (session.error) fail("read session", session.error);
  const { error } = await supabaseAdmin.from("messages").insert({
    session_id: sessionId,
    guest_name: session.data?.picked_name ?? "",
    family: session.data?.picked_family ?? "",
    from_staff: false,
    body,
  });
  if (error) fail("save message", error);
  return { name: session.data?.picked_name?.trim() || "A guest" };
}

/** Adds a reply from the organisers or host to a guest's conversation. */
export async function staffReply(sessionId: string, sender: string, body: string): Promise<void> {
  const last = await supabaseAdmin
    .from("messages")
    .select("guest_name, family")
    .eq("session_id", sessionId)
    .eq("from_staff", false)
    .order("created_at", { ascending: false })
    .limit(1)
    .maybeSingle();
  if (last.error) fail("read thread", last.error);
  if (!last.data) throw new Error("That conversation no longer exists.");
  const { error } = await supabaseAdmin.from("messages").insert({
    session_id: sessionId,
    guest_name: last.data.guest_name,
    family: last.data.family,
    from_staff: true,
    sender_name: sender,
    body,
  });
  if (error) fail("save reply", error);
}