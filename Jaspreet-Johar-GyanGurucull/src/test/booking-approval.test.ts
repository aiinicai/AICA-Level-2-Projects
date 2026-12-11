import { describe, expect, it, vi } from "vitest";
import { processBookingApproval, type ApprovalBooking } from "@/lib/server/booking-approval.server";

const booking: ApprovalBooking = {
  id: "00000000-0000-4000-8000-000000000001", name: "Test Student",
  email: "student@example.com", phone: "9876543210", date: "2026-12-10",
  start_time: "10:30:00", duration_minutes: 30, amount: 500,
  payment_ref: "TEST-UTR", state: "Delhi", status: "pending", approval_webhook_sent_at: null,
};

function dependencies(response = new Response(null, { status: 200 })) {
  return {
    webhookKey: "test-only-shared-key",
    saveApproved: vi.fn(async () => {}),
    markDelivered: vi.fn(async () => {}),
    request: vi.fn<typeof fetch>(async () => response),
  };
}

describe("Server-side n8n booking approvals", () => {
  it("saves approved status before posting the exact booking payload to n8n", async () => {
    const deps = dependencies();
    const order: string[] = [];
    deps.saveApproved.mockImplementation(async () => { order.push("approved"); });
    deps.request.mockImplementation(async () => { order.push("webhook"); return new Response(null, { status: 200 }); });
    const result = await processBookingApproval(booking, deps);
    expect(order).toEqual(["approved", "webhook"]);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected the n8n request");
    expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-approved");
    expect(call[1]?.method).toBe("POST");
    expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-only-shared-key");
    expect(JSON.parse(String(call[1]?.body))).toEqual({
      booking_id: booking.id, name: "Test Student", email: "student@example.com", phone: "9876543210",
      date: "2026-12-10", start_time: "10:30", duration_minutes: 30, amount: 500, payment_ref: "TEST-UTR", state: "Delhi",
    });
    expect(deps.markDelivered).toHaveBeenCalledOnce();
    expect(result.webhookSent).toBe(true);
    expect(deps.request).toHaveBeenCalledOnce();
  });

  it("does not approve or notify a rejected booking", async () => {
    const deps = dependencies();
    await expect(processBookingApproval({ ...booking, status: "rejected" }, deps)).rejects.toThrow("Rejected bookings");
    expect(deps.saveApproved).not.toHaveBeenCalled();
    expect(deps.request).not.toHaveBeenCalled();
  });

  it("requires the shared key before changing booking status", async () => {
    const deps = dependencies();
    await expect(processBookingApproval(booking, { ...deps, webhookKey: undefined })).rejects.toThrow("N8N_WEBHOOK_KEY");
    expect(deps.saveApproved).not.toHaveBeenCalled();
    expect(deps.request).not.toHaveBeenCalled();
  });

  it("keeps approval but leaves failed deliveries available for retry", async () => {
    const deps = dependencies(new Response(null, { status: 503 }));
    const result = await processBookingApproval(booking, deps);
    expect(deps.saveApproved).toHaveBeenCalledOnce();
    expect(deps.markDelivered).not.toHaveBeenCalled();
    expect(result.webhookSent).toBe(false);
  });

  it("retries an approved booking whose notification was not delivered", async () => {
    const deps = dependencies();
    expect((await processBookingApproval({ ...booking, status: "approved" }, deps)).webhookSent).toBe(true);
    expect(deps.request).toHaveBeenCalledOnce();
  });

  it("does not notify n8n again after confirmed delivery", async () => {
    const deps = dependencies();
    const result = await processBookingApproval({ ...booking, status: "approved", approval_webhook_sent_at: "2026-12-09T08:00:00Z" }, deps);
    expect(result.webhookSent).toBe(true);
    expect(deps.saveApproved).not.toHaveBeenCalled();
    expect(deps.request).not.toHaveBeenCalled();
  });
});