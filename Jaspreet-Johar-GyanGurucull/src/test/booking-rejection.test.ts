import { describe, expect, it, vi } from "vitest";
import { processBookingRejection, type RejectionBooking } from "@/lib/server/booking-rejection.server";

const booking: RejectionBooking = {
  id: "00000000-0000-4000-8000-000000000001", name: "Test Student",
  email: "student@example.com", date: "2026-12-10", start_time: "10:30:00",
  duration_minutes: 30, amount: 500, payment_ref: "TEST-UTR",
};
function dependencies() {
  return {
    webhookKey: "test-only-shared-key",
    saveRejected: vi.fn(async () => booking),
    request: vi.fn<typeof fetch>(async () => new Response(null, { status: 200 })),
  };
}
describe("Server-side n8n booking rejections", () => {
  it("persists rejection before sending the exact payload with the shared-key header", async () => {
    const deps = dependencies();
    const order: string[] = [];
    deps.saveRejected.mockImplementation(async () => { order.push("rejected"); return booking; });
    deps.request.mockImplementation(async () => { order.push("webhook"); return new Response(null, { status: 200 }); });
    const result = await processBookingRejection("Unavailable", deps);
    expect(order).toEqual(["rejected", "webhook"]);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected n8n request");
    expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-rejected");
    expect(call[1]?.method).toBe("POST");
    expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-only-shared-key");
    expect(JSON.parse(String(call[1]?.body))).toEqual({ booking_id: booking.id, name: "Test Student", email: "student@example.com", date: "2026-12-10", start_time: "10:30", duration_minutes: 30, amount: 500, payment_ref: "TEST-UTR", reason: "Unavailable" });
    expect(result.webhookSent).toBe(true);
    expect(deps.request).toHaveBeenCalledOnce();
  });
  it("accepts an empty optional reason", async () => {
    const deps = dependencies();
    await processBookingRejection("", deps);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected n8n request");
    expect(JSON.parse(String(call[1]?.body)).reason).toBe("");
  });
  it("keeps rejection on an HTTP failure", async () => {
    const deps = dependencies();
    deps.request.mockResolvedValue(new Response(null, { status: 503 }));
    const result = await processBookingRejection("", deps);
    expect(deps.saveRejected).toHaveBeenCalledOnce();
    expect(result).toEqual({ success: true, webhookSent: false, warning: "Rejected, but the email could not be sent" });
  });
  it("keeps rejection on network or timeout failure", async () => {
    const deps = dependencies();
    deps.request.mockRejectedValue(new Error("Network failure"));
    expect((await processBookingRejection("", deps)).webhookSent).toBe(false);
    expect(deps.saveRejected).toHaveBeenCalledOnce();
  });
  it("still rejects if the shared key is missing", async () => {
    const deps = dependencies();
    expect((await processBookingRejection("", { ...deps, webhookKey: undefined })).webhookSent).toBe(false);
    expect(deps.saveRejected).toHaveBeenCalledOnce();
    expect(deps.request).not.toHaveBeenCalled();
  });
  it("never notifies n8n when saving rejection fails", async () => {
    const deps = dependencies();
    deps.saveRejected.mockRejectedValue(new Error("Booking is no longer pending"));
    await expect(processBookingRejection("", deps)).rejects.toThrow("no longer pending");
    expect(deps.request).not.toHaveBeenCalled();
  });
});