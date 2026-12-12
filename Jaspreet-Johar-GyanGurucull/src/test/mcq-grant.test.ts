import { describe, expect, it, vi } from "vitest";
import { handleGrantMcqAccess } from "@/lib/server/grant-mcq-access.server";
const payload = { purchase_id: "00000000-0000-4000-8000-000000000001", email: "student@example.com", course: "CA Inter", access_until: "2026-12-25T07:38:00Z" };
function request(key: string | null, body: unknown = payload) { return new Request("https://testmcqs.gyangurucull.in/api/public/grant-mcq-access", { method: "POST", headers: { "Content-Type": "application/json", ...(key ? { "X-GG-Key": key } : {}) }, body: JSON.stringify(body) }); }
describe("MCQ access callback", () => {
  it.each([null, "wrong"])("rejects missing or incorrect shared key with 401", async (key) => { const grant = vi.fn(async () => "ok" as const); expect((await handleGrantMcqAccess(request(key), { webhookKey: "test-key", grant })).status).toBe(401); expect(grant).not.toHaveBeenCalled(); });
  it("passes the exact purchase email, course and ISO expiry and returns ok", async () => { const grant = vi.fn(async () => "ok" as const); const response = await handleGrantMcqAccess(request("test-key"), { webhookKey: "test-key", grant }); expect(response.status).toBe(200); expect(grant).toHaveBeenCalledWith(payload); await expect(response.json()).resolves.toEqual({ ok: true }); });
  it("returns 404 for an unknown purchase", async () => { expect((await handleGrantMcqAccess(request("test-key"), { webhookKey: "test-key", grant: async () => "missing" })).status).toBe(404); });
  it("rejects mismatched course or email", async () => { expect((await handleGrantMcqAccess(request("test-key"), { webhookKey: "test-key", grant: async () => "mismatch" })).status).toBe(409); });
  it("rejects invalid expiry and identifiers before writing", async () => { const grant = vi.fn(async () => "ok" as const); expect((await handleGrantMcqAccess(request("test-key", { ...payload, access_until: "tomorrow" }), { webhookKey: "test-key", grant })).status).toBe(400); expect(grant).not.toHaveBeenCalled(); });
  it("allows repeat valid callbacks", async () => { const grant = vi.fn(async () => "ok" as const); const deps = { webhookKey: "test-key", grant }; expect((await handleGrantMcqAccess(request("test-key"), deps)).status).toBe(200); expect((await handleGrantMcqAccess(request("test-key"), deps)).status).toBe(200); });
});
