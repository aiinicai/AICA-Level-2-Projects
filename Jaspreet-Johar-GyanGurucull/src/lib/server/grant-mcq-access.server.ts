import { timingSafeEqual } from "node:crypto";
import { z } from "zod";
import { courses } from "@/lib/course-data";

export const grantMcqSchema = z.object({ purchase_id: z.string().uuid(), email: z.string().trim().email().max(254).transform((value) => value.toLowerCase()), course: z.enum(courses), access_until: z.string().datetime({ offset: true }) });
export type McqGrant = z.infer<typeof grantMcqSchema>;
export async function handleGrantMcqAccess(request: Request, dependencies: { webhookKey: string | undefined; grant: (data: McqGrant) => Promise<"ok" | "missing" | "mismatch"> }) {
  const json = (status: number, body: unknown) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
  const key = request.headers.get("X-GG-Key");
  if (!key || !dependencies.webhookKey) return json(401, { error: "Unauthorized" });
  const actual = Buffer.from(key); const expected = Buffer.from(dependencies.webhookKey);
  if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) return json(401, { error: "Unauthorized" });
  let body: unknown;
  try { body = await request.json(); } catch { return json(400, { error: "Invalid JSON" }); }
  const parsed = grantMcqSchema.safeParse(body);
  if (!parsed.success) return json(400, { error: "Invalid MCQ access details" });
  try {
    const result = await dependencies.grant(parsed.data);
    if (result === "missing") return json(404, { error: "Purchase not found" });
    if (result === "mismatch") return json(409, { error: "Purchase email or course does not match" });
    return json(200, { ok: true });
  } catch { console.error("MCQ access grant could not be saved"); return json(500, { error: "Access could not be granted" }); }
}
