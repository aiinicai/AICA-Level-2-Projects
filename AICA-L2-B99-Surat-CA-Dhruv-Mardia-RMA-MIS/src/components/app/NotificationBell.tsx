import { Bell } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";

export function NotificationBell() {
  const { session } = useAuth();
  const qc = useQueryClient();
  const { data = [] } = useQuery({
    queryKey: ["notifications", session?.user.id],
    enabled: !!session,
    refetchInterval: 60_000,
    queryFn: async () => (await supabase.from("notifications").select("*").order("created_at", { ascending: false }).limit(30)).data ?? [],
  });
  const unread = data.filter((n) => !n.read).length;
  const markAll = async () => {
    await supabase.from("notifications").update({ read: true }).eq("read", false).eq("user_id", session!.user.id);
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button aria-label="Notifications" className="relative rounded-lg p-2 text-slate-ink hover:bg-muted">
          <Bell className="size-5" />
          {unread > 0 && <span className="absolute -right-0.5 -top-0.5 flex min-w-4 items-center justify-center rounded-full bg-saffron px-1 text-[10px] font-bold text-saffron-foreground">{unread}</span>}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between border-b px-4 py-3">
          <p className="text-sm font-bold">Notifications</p>
          <Link to="/notifications" className="text-xs text-muted-foreground hover:underline">View all</Link>
          {unread > 0 && <button onClick={markAll} className="text-xs font-semibold text-brand hover:underline">Mark all read</button>}
        </div>
        <div className="max-h-96 overflow-y-auto">
          {data.length === 0 && <p className="p-6 text-center text-sm text-muted-foreground">You're all caught up.</p>}
          {data.map((n) => {
            const taskId = n.link?.startsWith("/tasks/") ? n.link.split("/")[2] : undefined;
            const cls = `block border-b px-4 py-3 last:border-0 hover:bg-muted/60 ${n.read ? "" : "bg-accent/40"}`;
            const onClick = () => { if (!n.read) void supabase.from("notifications").update({ read: true }).eq("id", n.id).then(() => qc.invalidateQueries({ queryKey: ["notifications"] })); };
            const body = (
              <>
                <p className="text-sm font-semibold">{n.title}</p>
                {n.body && <p className="text-xs text-muted-foreground">{n.body}</p>}
                <p className="mt-1 text-[11px] text-muted-foreground">{fmtDateTime(n.created_at)}</p>
              </>
            );
            return taskId
              ? <Link key={n.id} to="/tasks/$taskId" params={{ taskId }} onClick={onClick} className={cls}>{body}</Link>
              : <Link key={n.id} to="/tasks" onClick={onClick} className={cls}>{body}</Link>;
          })}
        </div>
      </PopoverContent>
    </Popover>
  );
}
