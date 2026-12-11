import { timingSafeEqual } from "node:crypto";
import { z } from "zod";

const approvalCallbackSchema = z.object({ booking_id: z.string().uuid() });

type ApprovalCallbackDependencies = {
  webhookKey: string | undefined;
  approve: (bookingId: string) => Promise<boolean>;
};

function json(status: number, body: Record<string, unknown>) {
  return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

function keysMatch(received: string | null, expected: string | undefined) {
  if (!received || !expected) return false;
  const receivedBytes = Buffer.from(received);
  const expectedBytes = Buffer.from(expected);
  return receivedBytes.length === expectedBytes.length && timingSafeEqual(receivedBytes, expectedBytes);
}

export async function handleMarkBookingApproved(request: Request, dependencies: ApprovalCallbackDependencies) {
  // Verify the external caller before reading the body or making a privileged write.
  if (!keysMatch(request.headers.get("X-GG-Key"), dependencies.webhookKey)) {
    return json(401, { error: "Unauthorized" });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return json(400, { error: "Invalid JSON body" });
  }
  const parsed = approvalCallbackSchema.safeParse(body);
  if (!parsed.success) return json(400, { error: "A valid booking_id is required" });

  try {
    const updated = await dependencies.approve(parsed.data.booking_id);
    if (!updated) return json(404, { error: "Booking not found" });
    return json(200, { success: true, booking_id: parsed.data.booking_id, status: "approved" });
  } catch {
    return json(500, { error: "Booking could not be approved" });
  }
}
