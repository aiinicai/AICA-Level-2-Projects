import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { sha256Hex } from "@/lib/device-key";

const Event = z.object({
  ts: z.string().datetime({ offset: true }),
  app: z.string().max(200).nullable().optional(),
  domain: z.string().max(253).nullable().optional(),
  active: z.boolean(),
  seconds: z.number().int().min(0).max(3600),
});
const Body = z.object({ device_key: z.string().max(200).optional(), events: z.array(Event).max(20000) });

export const Route = createFileRoute("/api/agent/ingest")({
  server: {
    handlers: {
      POST: async ({ request }) => {
        let json: unknown;
        try { json = await request.json(); } catch { return Response.json({ ok: false, error: "Invalid JSON" }, { status: 400 }); }
        const parsed = Body.safeParse(json);
        const key = request.headers.get("x-device-key") ?? (parsed.success ? parsed.data.device_key : undefined);
        if (!key) return Response.json({ ok: false, error: "Missing device key" }, { status: 401 });
        const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
        const { data: device } = await supabaseAdmin.from("devices").select("id, staff_id").eq("api_key_hash", await sha256Hex(key)).maybeSingle();
        if (!device) return Response.json({ ok: false, error: "Unknown device key" }, { status: 401 });
        if (!parsed.success) return Response.json({ ok: false, error: "Invalid body", issues: parsed.error.issues.slice(0, 5) }, { status: 400 });
        if (!device.staff_id) return Response.json({ ok: false, error: "Device is not linked to a staff member" }, { status: 409 });
        let inserted = 0;
        const events = parsed.data.events;
        for (let i = 0; i < events.length; i += 5000) {
          const { data, error } = await supabaseAdmin.rpc("ingest_activity", { _device: device.id, _events: events.slice(i, i + 5000) });
          if (error) { console.error("ingest_activity failed", error); return Response.json({ ok: false, error: "Could not store events" }, { status: 500 }); }
          inserted += Number(data ?? 0);
        }
        if (events.length === 0) await supabaseAdmin.from("devices").update({ last_seen_at: new Date().toISOString() }).eq("id", device.id);
        return Response.json({ ok: true, inserted });
      },
    },
  },
});
