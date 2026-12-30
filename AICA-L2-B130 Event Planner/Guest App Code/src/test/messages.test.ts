import { describe, expect, it } from "vitest";

import { buildConversations, replySender } from "@/lib/messages";

const row = (over: Partial<Parameters<typeof buildConversations>[0][number]>) => ({
  id: "1",
  from_staff: false,
  sender_name: "",
  body: "hi",
  created_at: "2026-12-14T10:00:00Z",
  guest_name: "Asha",
  family: "Nair",
  session_id: "s1",
  read_by_staff: false,
  ...over,
});

describe("replySender", () => {
  it("uses the typed name, else the role", () => {
    expect(replySender("  Thomas ", "organiser")).toBe("Thomas");
    expect(replySender("", "host")).toBe("Host");
    expect(replySender("", "organiser")).toBe("Organiser");
  });
});

describe("buildConversations", () => {
  it("puts unread conversations first, then newest", () => {
    const list = buildConversations([
      row({ id: "a", session_id: "old", read_by_staff: true, created_at: "2026-12-14T08:00:00Z", guest_name: "Old" }),
      row({ id: "b", session_id: "new", read_by_staff: true, created_at: "2026-12-14T09:00:00Z", guest_name: "New" }),
      row({ id: "c", session_id: "unread", read_by_staff: false, created_at: "2026-12-14T07:00:00Z", guest_name: "Unread" }),
    ]);
    expect(list.map((c) => c.name)).toEqual(["Unread", "New", "Old"]);
    expect(list[0]?.unread).toBe(1);
  });
  it("keeps a thread in order and counts only unread guest messages", () => {
    const [c] = buildConversations([
      row({ id: "2", from_staff: true, sender_name: "Host", created_at: "2026-12-14T11:00:00Z", read_by_staff: false }),
      row({ id: "1", created_at: "2026-12-14T10:00:00Z", read_by_staff: false }),
    ]);
    expect(c?.messages.map((m) => m.id)).toEqual(["1", "2"]);
    expect(c?.unread).toBe(1);
    expect(c?.lastBody).toBe("hi");
  });
});