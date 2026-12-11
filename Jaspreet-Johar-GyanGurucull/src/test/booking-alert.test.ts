import { describe, expect, it, vi } from "vitest";
import { processBookingAlert, type BookingAlert } from "@/lib/server/booking-alert.server";

const booking: BookingAlert = {
  id: "00000000-0000-4000-8000-000000000001",
  name: "Test Student",
  email: "student@example.com",
  phone: "9876543210",
  date: "2026-12-10",
  start_time: "10:30:00",
  duration_minutes: 30,
  amount: 500,
  payment_ref: "TEST-UTR",
  state: "Delhi",
};

function dependencies() {
  return {
    webhookKey: "test-only-shared-key",
    request: vi.fn<typeof fetch>(async () => new Response(null, { status: 200 })),
  };
}

describe("Server-side n8n new-booking alerts", () => {
  it("posts the exact pending-booking payload with the shared-key header", async () => {
    const deps = dependencies();
    const result = await processBookingAlert(booking, deps);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected the n8n request");
    expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-booking-alert");
    expect(call[1]?.method).toBe("POST");
    expect(call[1]?.redirect).toBe("manual");
    expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-only-shared-key");
    expect(JSON.parse(String(call[1]?.body))).toEqual({
      booking_id: booking.id,
      name: "Test Student",
      email: "student@example.com",
      phone: "9876543210",
      date: "2026-12-10",
      start_time: "10:30",
      duration_minutes: 30,
      amount: 500,
      payment_ref: "TEST-UTR",
      state: "Delhi",
    });
    expect(result).toEqual({ sent: true });
  });

  it("returns silently when n8n rejects the alert", async () => {
    const deps = dependencies();
    deps.request.mockResolvedValue(new Response(null, { status: 503 }));
    await expect(processBookingAlert(booking, deps)).resolves.toEqual({ sent: false });
  });

  it("returns silently on network failure or timeout", async () => {
    const deps = dependencies();
    deps.request.mockRejectedValue(new Error("Network failure"));
    await expect(processBookingAlert(booking, deps)).resolves.toEqual({ sent: false });
  });

  it("does not attempt delivery when the shared key is missing", async () => {
    const deps = dependencies();
    await expect(processBookingAlert(booking, { ...deps, webhookKey: undefined })).resolves.toEqual({ sent: false });
    expect(deps.request).not.toHaveBeenCalled();
  });
});
