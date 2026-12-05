// deno-lint-ignore-file no-explicit-any
import assert from "node:assert/strict";
import { absoluteLink, emailContent, isAuthorizedCaller, type NotificationRow, resolveRecipients, teamsPayload, type UserRow } from "./lib.ts";

const n = (o: Partial<NotificationRow>): NotificationRow => ({
  id: 1, user_id: null, role: null, channel: "EMAIL", subject: "Overdue <MSE>", body: "Line 1\nLine 2", link: "/invoices/7", created_at: "", ...o,
});

Deno.test("caller auth: service role key or CRON_SECRET only", () => {
  const h = (v: Record<string, string>) => new Headers(v);
  assert.equal(isAuthorizedCaller(h({ authorization: "Bearer srk" }), "srk", "cron"), true);
  assert.equal(isAuthorizedCaller(h({ authorization: "Bearer cron" }), "srk", "cron"), true);
  assert.equal(isAuthorizedCaller(h({ "x-cron-secret": "cron" }), "srk", "cron"), true);
  assert.equal(isAuthorizedCaller(h({ authorization: "Bearer user-jwt" }), "srk", "cron"), false);
  assert.equal(isAuthorizedCaller(h({}), "srk", undefined), false);
  assert.equal(isAuthorizedCaller(h({ authorization: "Bearer " }), "", ""), false);
});

Deno.test("recipient resolution: user + role, active only, deduped", () => {
  const users: UserRow[] = [
    { id: "u1", email: "A@x.com", role: "AP", active: true },
    { id: "u2", email: "b@x.com", role: "AP", active: true },
    { id: "u3", email: "c@x.com", role: "AP", active: false },
  ];
  const byId = new Map(users.map((u) => [u.id, u]));
  const byRole = new Map([["AP", users.filter((u) => u.active)]]);
  assert.deepEqual(resolveRecipients(n({ user_id: "u1", role: "AP" }), byId, byRole), ["a@x.com", "b@x.com"]);
  assert.deepEqual(resolveRecipients(n({ user_id: "u3" }), byId, byRole), []);
  assert.deepEqual(resolveRecipients(n({ role: "APPROVER" }), byId, byRole), []);
});

Deno.test("email + teams payloads", () => {
  assert.equal(absoluteLink("/invoices/7", "https://hub.example.com/"), "https://hub.example.com/invoices/7");
  const e = emailContent(n({}), "https://hub.example.com");
  assert.equal(e.subject, "[MSME Hub] Overdue <MSE>");
  assert.match(e.html, /Overdue|Line 1<br>Line 2/);
  assert.match(e.html, /href="https:\/\/hub.example.com\/invoices\/7"/);
  const a: any = teamsPayload(n({ channel: "TEAMS", subject: "Overdue <MSE>" }), "https://hub.example.com");
  assert.equal(a.attachments[0].contentType, "application/vnd.microsoft.card.adaptive");
  assert.equal(a.attachments[0].content.actions[0].url, "https://hub.example.com/invoices/7");
  const m: any = teamsPayload(n({ channel: "TEAMS" }), undefined, "messagecard");
  assert.equal(m["@type"], "MessageCard");
});
