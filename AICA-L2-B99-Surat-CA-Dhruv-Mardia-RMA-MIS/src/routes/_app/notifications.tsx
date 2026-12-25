import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { Card, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/notifications")({
  head: () => ({ meta: [{ title: "Notifications – RMA MIS" }] }),
  component: Notifications,
});

function Notifications() {
  const { session } = useAuth();
  const qc = useQueryClient();
  const { data = [] } = useQuery({
    queryKey: ["notifications", session?.user.id, "all"],
    queryFn: async () => (await supabase.from("notifications").select("*").order("created_at", { ascending: false }).limit(200)).data ?? [],
  });
  const markAll = async () => {
    await supabase.from("notifications").update({ read: true }).eq("read", false).eq("user_id", session!.user.id);
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };
  return (
    <div>
      <PageHeader title="Notifications" actions={<Button variant="outline" onClick={markAll}>Mark all read</Button>} />
      {data.length === 0 ? <Empty>You're all caught up.</Empty> : (
        <Card className="divide-y p-0">
          {data.map((n) => (
            <div key={n.id} className={cn("px-4 py-3", !n.read && "bg-accent/40")}>
              <p className="text-sm font-semibold">{n.title}</p>
              {n.body && <p className="text-xs text-muted-foreground">{n.body}</p>}
              <p className="mt-1 text-[11px] text-muted-foreground">{fmtDateTime(n.created_at)}</p>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
