import { describe, expect, it, vi } from "vitest";
import { processMcqPurchase, type PendingMcqPurchase } from "@/lib/server/mcq-purchase.server";
const identity = { id: "00000000-0000-4000-8000-000000000001", name: "Student Name", email: "student@example.com" };
const input = { course: "CA Inter", paymentRef: "012345678901" };
function dependencies() { return { webhookKey: "test-key", referenceExists: vi.fn(async (_reference: string) => false), save: vi.fn(async (_purchase: PendingMcqPurchase) => "purchase-id"), request: vi.fn<typeof fetch>(async () => new Response(null, { status: 200 })) }; }
describe("MCQ purchase confirmation", () => {
  it("saves only pending access at Rs 499 before notifying n8n", async () => {
    const deps = dependencies(); await expect(processMcqPurchase(input, identity, deps)).resolves.toEqual({ success: true, purchaseId: "purchase-id" });
    expect(deps.save).toHaveBeenCalledWith({ user_id: identity.id, user_name: identity.name, user_email: identity.email, course: "CA Inter", amount: 499, payment_ref: "012345678901", upi_reference: "012345678901", status: "pending", access_until: null });
    const call = deps.request.mock.calls[0]; if (!call) throw new Error("Missing purchase notification");
    expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-mcq-purchase");
    expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-key");
    expect(JSON.parse(String(call[1]?.body))).toEqual({ purchase_id: "purchase-id", name: identity.name, email: identity.email, course: "CA Inter", amount: 499, payment_ref: "012345678901" });
    const saveOrder = deps.save.mock.invocationCallOrder[0]; const sendOrder = deps.request.mock.invocationCallOrder[0];
    if (saveOrder === undefined || sendOrder === undefined) throw new Error("Missing call order"); expect(saveOrder).toBeLessThan(sendOrder);
  });
  it("rejects a reference already used by any purchase", async () => { const deps = dependencies(); deps.referenceExists.mockResolvedValue(true); await expect(processMcqPurchase(input, identity, deps)).resolves.toEqual({ success: false, error: "This UPI reference has already been used" }); expect(deps.referenceExists).toHaveBeenCalledWith("012345678901"); expect(deps.save).not.toHaveBeenCalled(); expect(deps.request).not.toHaveBeenCalled(); });
  it("rejects concurrent reuse detected by the unique database index", async () => { const deps = dependencies(); deps.save.mockRejectedValue({ code: "23505" }); await expect(processMcqPurchase(input, identity, deps)).resolves.toEqual({ success: false, error: "This UPI reference has already been used" }); expect(deps.request).not.toHaveBeenCalled(); });
  it("keeps a saved pending purchase on n8n failure", async () => { const deps = dependencies(); const log = vi.spyOn(console, "error").mockImplementation(() => undefined); try { deps.request.mockResolvedValue(new Response("Unavailable", { status: 503 })); await expect(processMcqPurchase(input, identity, deps)).resolves.toEqual({ success: true, purchaseId: "purchase-id" }); expect(log).toHaveBeenCalledWith("MCQ n8n said 503: Unavailable"); } finally { log.mockRestore(); } });
});
