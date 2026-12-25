import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useNameOf } from "@/lib/data";
import { fmtDate, hours, isoDateIST, weekStart } from "@/lib/format";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/_app/approvals")({
  head: () => ({ meta: [{ title: "Approvals – RMA MIS" }] }),
  component: Approvals,
});

function Approvals() {
  const { session } = useAuth();
  const uid = session!.user.id;
  const nameOf = useNameOf();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["approvals"],
    queryFn: async () => {
      const [te, lr] = await Promise.all([
        supabase.from("time_entries").select("id, staff_id, started_at, minutes, is_manual").eq("status", "pending").not("ended_at", "is", null).neq("staff_id", uid).order("started_at"),
        supabase.from("leave_requests").select("*").eq("status", "pending").neq("staff_id", uid).order("from_date"),
      ]);
      return { entries: te.data ?? [], leaves: lr.data ?? [] };
    },
  });
  const groups = new Map<string, { staff: string; week: string; ids: string[]; min: number; manual: number }>();
  for (const e of data?.entries ?? []) {
    const wk = weekStart(isoDateIST(e.started_at));
    const k = e.staff_id + wk;
    const g = groups.get(k) ?? { staff: e.staff_id, week: wk, ids: [], min: 0, manual: 0 };
    g.ids.push(e.id); g.min += Number(e.minutes ?? 0); if (e.is_manual) g.manual++;
    groups.set(k, g);
  }
  const refresh = () => { qc.invalidateQueries({ queryKey: ["approvals"] }); qc.invalidateQueries({ queryKey: ["entries"] }); };
  async function decideTime(ids: string[], status: "approved" | "rejected") {
    const { error } = await supabase.from("time_entries").update({ status }).in("id", ids);
    if (error) toast.error(error.message); else toast.success(`Timesheet ${status}`);
    refresh();
  }
  async function decideLeave(id: string, status: "approved" | "rejected") {
    const { error } = await supabase.from("leave_requests").update({ status }).eq("id", id);
    if (error) toast.error(error.message); else toast.success(`Leave ${status}`);
    refresh();
  }

  return (
    <div>
      <PageHeader title="Approvals" subtitle="Timesheets by staff-week and leave requests" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle right={<span className="text-xs text-muted-foreground">{groups.size}</span>}>Timesheets</CardTitle>
          {groups.size === 0 ? <Empty>No timesheets waiting.</Empty> : (
            <div className="divide-y">
              {[...groups.values()].map((g) => (
                <div key={g.staff + g.week} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{nameOf(g.staff)}</p>
                    <p className="text-xs text-muted-foreground">Week of {fmtDate(g.week)} · {g.ids.length} entries · <b>{hours(g.min)}</b>{g.manual > 0 && <span className="text-amber-700"> · {g.manual} manual</span>}</p>
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => decideTime(g.ids, "rejected")}>Reject</Button>
                    <Button size="sm" onClick={() => decideTime(g.ids, "approved")}>Approve</Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card>
          <CardTitle right={<span className="text-xs text-muted-foreground">{data?.leaves.length ?? 0}</span>}>Leave requests</CardTitle>
          {!data?.leaves.length ? <Empty>No leave requests waiting.</Empty> : (
            <div className="divide-y">
              {data.leaves.map((l) => (
                <div key={l.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{nameOf(l.staff_id)} · {l.leave_type} · {l.days} day{Number(l.days) > 1 ? "s" : ""}</p>
                    <p className="truncate text-xs text-muted-foreground">{fmtDate(l.from_date)} → {fmtDate(l.to_date)}{l.reason ? ` · ${l.reason}` : ""}</p>
                  </div>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => decideLeave(l.id, "rejected")}>Reject</Button>
                    <Button size="sm" onClick={() => decideLeave(l.id, "approved")}>Approve</Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
