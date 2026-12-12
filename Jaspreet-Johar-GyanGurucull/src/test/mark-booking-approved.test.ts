import { describe, expect, it, vi } from "vitest";
import { handleMarkBookingApproved } from "@/lib/server/mark-booking-approved.server";

const bookingId = "00000000-0000-4000-8000-000000000001";

function callbackRequest(key: string | null, body: unknown = { booking_id: bookingId }) {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (key !== null) headers.set("X-GG-Key", key);
  return new Request("https://testmcqs.gyangurucull.in/api/public/mark-booking-approved", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}

function dependencies() {
  return { webhookKey: "test-only-shared-key", approve: vi.fn(async () => true) };
}

describe("mark-booking-approved n8n callback", () => {
  it.each([null, "wrong-key"])("returns 401 for a missing or incorrect X-GG-Key", async (key) => {
    const deps = dependencies();
    const response = await handleMarkBookingApproved(callbackRequest(key), deps);
    expect(response.status).toBe(401);
    expect(deps.approve).not.toHaveBeenCalled();
  });

  it("approves the requested booking for the authenticated n8n caller", async () => {
    const deps = dependencies();
    const response = await handleMarkBookingApproved(callbackRequest("test-only-shared-key"), deps);
    expect(response.status).toBe(200);
    expect(deps.approve).toHaveBeenCalledWith(bookingId);
    await expect(response.json()).resolves.toEqual({ success: true, booking_id: bookingId, status: "approved" });
  });

  it("rejects an invalid booking_id without updating anything", async () => {
    const deps = dependencies();
    const response = await handleMarkBookingApproved(callbackRequest("test-only-shared-key", { booking_id: "not-a-uuid" }), deps);
    expect(response.status).toBe(400);
    expect(deps.approve).not.toHaveBeenCalled();
  });

  it("returns 404 when the booking does not exist", async () => {
    const deps = dependencies();
    deps.approve.mockResolvedValue(false);
    const response = await handleMarkBookingApproved(callbackRequest("test-only-shared-key"), deps);
    expect(response.status).toBe(404);
  });

  it("returns 500 without exposing database details when the update fails", async () => {
    const deps = dependencies();
    deps.approve.mockRejectedValue(new Error("private database detail"));
    const response = await handleMarkBookingApproved(callbackRequest("test-only-shared-key"), deps);
    expect(response.status).toBe(500);
    await expect(response.json()).resolves.toEqual({ error: "Booking could not be approved" });
  });
});
