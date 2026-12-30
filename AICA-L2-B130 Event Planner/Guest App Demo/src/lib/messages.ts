import { z } from "zod";

export const MESSAGE_MAX = 1000;
/** A phone may send this many messages an hour. */
export const MESSAGES_PER_HOUR = 10;
export const SIGN_AS_MAX = 40;

/** One message in a thread, as the guest sees it. */
export const threadMessageSchema = z.object({
  id: z.string(),
  fromStaff: z.boolean(),
  sender: z.string(),
  body: z.string(),
  at: z.string(),
});
export type ThreadMessage = z.infer<typeof threadMessageSchema>;

/** The name shown beside a reply: what the replier typed, or their role. */
export function replySender(signAs: string, role: string): string {
  const typed = signAs.trim().slice(0, SIGN_AS_MAX);
  if (typed) return typed;
  return role === "host" ? "Host" : "Organiser";
}

export type Conversation = {
  sessionId: string;
  name: string;
  family: string;
  unread: number;
  lastAt: string;
  lastBody: string;
  messages: { id: string; from_staff: boolean; sender_name: string; body: string; created_at: string; guest_name: string; family: string; session_id: string; read_by_staff: boolean }[];
};

/** Groups every message into conversations: ones with unread guest messages first, then newest first. */
export function buildConversations(rows: Conversation["messages"]): Conversation[] {
  const bySession = new Map<string, Conversation["messages"]>();
  for (const row of rows) bySession.set(row.session_id, [...(bySession.get(row.session_id) ?? []), row]);
  const list = [...bySession.entries()].map(([sessionId, items]): Conversation => {
    const ordered = items.toSorted((a, b) => a.created_at.localeCompare(b.created_at));
    const guestRow = ordered.findLast((m) => !m.from_staff);
    const last = ordered[ordered.length - 1];
    return {
      sessionId,
      name: guestRow?.guest_name.trim() || "A guest",
      family: guestRow?.family ?? "",
      unread: ordered.filter((m) => !m.from_staff && !m.read_by_staff).length,
      lastAt: last?.created_at ?? "",
      lastBody: last?.body ?? "",
      messages: ordered,
    };
  });
  return list.toSorted((a, b) => Number(b.unread > 0) - Number(a.unread > 0) || b.lastAt.localeCompare(a.lastAt));
}