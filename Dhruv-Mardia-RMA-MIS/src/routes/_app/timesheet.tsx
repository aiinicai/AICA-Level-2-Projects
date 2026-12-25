import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { addDays, fmtDate, fmtShort, fmtTime, hours, isoDateIST, istToInstant, todayIST, weekStart, weekdayName } from "@/lib/format";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { ManualEntryDialog } from "@/components/app/Dialogs";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { matchBadge } from "@/lib/rules";

export const Route = createFileRoute("/_app/timesheet")({
  head: () => ({ meta: [{ title: "Timesheet – RMA MIS" }] }),
  component: Timesheet,
});

function Timesheet() {
  const { session } = useAuth();
  const uid = session!.user.id;
  const [week, setWeek] = useState(weekStart(todayIST()));
  const [manual, setManual] = useState(false);
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i));
  const { data: entries = [] } = useQuery({
    queryKey: ["entries", uid, "week", week],
    queryFn: async () => (await supabase.from("time_entries").select("*, tasks(title, clients(name))").eq("staff_id", uid)
      .gte("started_at", istToInstant(week, "00:00")).lt("started_at", istToInstant(addDays(week, 7), "00:00")).order("started_at")).data ?? [],
  });
  const dayMin = (d: string) => entries.filter((e) => isoDateIST(e.started_at) === d).reduce((s, e) => s + Number(e.minutes ?? 0), 0);
  const total = entries.reduce((s, e) => s + Number(e.minutes ?? 0), 0);

  return (
    <div>
      <PageHeader title="Timesheet" subtitle={`Week of ${fmtDate(week)} · ${hours(total)} logged`} actions={<Button onClick={() => setManual(true)}><Plus className="mr-1 size-4" /> Manual entry</Button>} />
      <div className="mb-4 flex items-center gap-2">
        <Button variant="outline" size="icon" aria-label="Previous week" onClick={() => setWeek(addDays(week, -7))}><ChevronLeft className="size-4" /></Button>
        <Button variant="outline" onClick={() => setWeek(weekStart(todayIST()))}>This week</Button>
        <Button variant="outline" size="icon" aria-label="Next week" onClick={() => setWeek(addDays(week, 7))}><ChevronRight className="size-4" /></Button>
      </div>
      <div className="mb-6 grid grid-cols-7 gap-1.5 sm:gap-3">
        {days.map((d) => {
          const m = dayMin(d);
          return (
            <Card key={d} className={cn("p-2 text-center sm:p-4", d === todayIST() && "border-saffron")}>
              <p className="text-[11px] font-semibold text-muted-foreground">{weekdayName(d)}</p>
              <p className="hidden text-[11px] text-muted-foreground sm:block">{fmtShort(d)}</p>
              <p className="mt-1 text-sm font-bold sm:text-lg">{m ? hours(m) : "–"}</p>
              <div className="mx-auto mt-1 h-1 w-full rounded-full bg-muted"><div className="h-1 rounded-full bg-brand" style={{ width: `${Math.min(100, (m / 480) * 100)}%` }} /></div>
            </Card>
          );
        })}
      </div>
      <Card>
        <CardTitle>Entries</CardTitle>
        {entries.length === 0 ? <Empty>No time logged this week.</Empty> : (
          <div className="divide-y">
            {entries.map((e) => {
              const t = e.tasks as { title: string; clients: { name: string } | null } | null;
              return (
                <div key={e.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{t?.title ?? "—"}</p>
                    <p className="truncate text-xs text-muted-foreground">{t?.clients?.name ?? "Internal"} · {fmtDate(e.started_at)} {fmtTime(e.started_at)}{e.is_manual && " · manual"}{e.reason ? ` · ${e.reason}` : ""}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-bold">{e.ended_at ? hours(Number(e.minutes), 2) : "running"}</p>
                    <span className={cn("mr-1.5 rounded-full px-1.5 py-0.5 text-[10px] font-bold", matchBadge(e.activity_match == null ? null : Number(e.activity_match), e.is_field).cls)}>{matchBadge(e.activity_match == null ? null : Number(e.activity_match), e.is_field).label}</span>
                    <p className={cn("inline text-[11px] font-medium", e.status === "approved" ? "text-emerald-700" : e.status === "rejected" ? "text-red-600" : "text-amber-700")}>{e.status}</p>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>
      <ManualEntryDialog open={manual} onOpenChange={setManual} />
    </div>
  );
}
