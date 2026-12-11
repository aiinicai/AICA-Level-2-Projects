import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/public/grant-mcq-access")({
  server: { handlers: { POST: async ({ request }) => {
    const { handleGrantMcqAccess } = await import("@/lib/server/grant-mcq-access.server");
    return handleGrantMcqAccess(request, { webhookKey: process.env["N8N_WEBHOOK_KEY"], grant: async (input) => {
      const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
      const { data: purchase, error } = await supabaseAdmin.from("mcq_purchases").select("id,user_email,course,status,access_until").eq("id", input.purchase_id).maybeSingle();
      if (error) throw error;
      if (!purchase) return "missing";
      if (purchase.user_email?.toLowerCase() !== input.email || purchase.course !== input.course) return "mismatch";
      const until = new Date(input.access_until).toISOString();
      if (purchase.status === "active" && purchase.access_until && Date.parse(purchase.access_until) === Date.parse(until)) return "ok";
      const { error: updateError } = await supabaseAdmin.from("mcq_purchases").update({ status: "active", access_until: until }).eq("id", input.purchase_id);
      if (updateError) throw updateError;
      return "ok";
    } });
  } } },
});
