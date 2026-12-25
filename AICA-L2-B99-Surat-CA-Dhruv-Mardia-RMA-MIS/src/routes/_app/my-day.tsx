import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LogIn, LogOut, MapPin } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTasks } from "@/lib/data";
import { addDays, fmtDate, fmtTime, greeting, hours, todayIST, istToInstant } from "@/lib/format";
import { Card, CardTitle, Empty, Kpi } from "@/components/app/bits";
import { TaskRowItem } from "@/components/app/TaskItems";
import { DayPlan } from "@/components/app/DayPlan";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";

export const Route = createFileRoute("/_app/my-day")({
  head: () => ({ meta: [{ title: "My Day – RMA MIS" }] }),
  component: MyDay,
});

function MyDay() {
  const { profile, session } = useAuth();
  const uid = session!.user.id;
  const today = todayIST();
  const qc = useQueryClient();
  const [field, setField] = useState(false);
  const { data: tasks = [] } = useTasks();
  const { data: att } = useQuery({
    queryKey: ["attendance", uid, today],
    queryFn: async () => (await supabase.from("attendance").select("*").eq("staff_id", uid).eq("date", today).maybeSingle()).data,
  });
  const { data: todayMin = 0 } = useQuery({
    queryKey: ["entries", uid, "today"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const { data } = await supabase.from("time_entries").select("minutes, started_at, ended_at").eq("staff_id", uid).gte("started_at", istToInstant(today, "00:00"));
      return (data ?? []).reduce((s, e) => s + (e.ended_at ? Number(e.minutes) : (Date.now() - new Date(e.started_at).getTime()) / 60000), 0);
    },
  });
  const mine = tasks.filter((t) => t.assignee_id === uid && t.status !== "done");
  const due = mine.filter((t) => t.internal_deadline && t.internal_deadline <= today);
  const soon = mine.filter((t) => t.internal_deadline && t.internal_deadline > today && t.internal_deadline <= addDays(today, 7));
  const overdue = due.filter((t) => t.internal_deadline! < today).length;

  const getPos = () => new Promise<GeolocationPosition | null>((res) => {
    if (!navigator.geolocation) return res(null);
    navigator.geolocation.getCurrentPosition(res, () => res(null), { timeout: 8000 });
  });
  async function checkIn() {
    const pos = field ? await getPos() : null;
    if (field && !pos) toast.message("Location not available – checked in without GPS");
    const { error } = await supabase.from("attendance").insert({ staff_id: uid, date: today, check_in: new Date().toISOString(), is_field: field, lat: pos?.coords.latitude ?? null, lng: pos?.coords.longitude ?? null });
    if (error) toast.error(error.message); else toast.success("Checked in");
    qc.invalidateQueries({ queryKey: ["attendance"] });
  }
  async function checkOut() {
    const { error } = await supabase.from("attendance").update({ check_out: new Date().toISOString() }).eq("id", att!.id);
    if (error) toast.error(error.message); else toast.success("Checked out");
    qc.invalidateQueries({ queryKey: ["attendance"] });
  }

  return (
    <div>
      <div className="mb-6">
        <p className="text-sm text-muted-foreground">{fmtDate(today)}</p>
        <h1 className="text-2xl font-bold text-brand md:text-3xl">{greeting()}, {profile?.full_name.replace(/^CA\s+/, "").split(" ")[0]}</h1>
      </div>
      <div className="mb-6 grid gap-3 sm:grid-cols-3">
        <Card className="p-4 sm:col-span-1">
          <p className="text-xs font-medium text-muted-foreground">Attendance</p>
          {!att ? (
            <div className="mt-2 space-y-3">
              <div className="flex items-center gap-2"><Switch id="field" checked={field} onCheckedChange={setField} /><Label htmlFor="field" className="flex items-center gap-1 text-sm"><MapPin className="size-3.5" /> Field visit (share location)</Label></div>
              <Button className="w-full" onClick={checkIn}><LogIn className="mr-1.5 size-4" /> Check in</Button>
            </div>
          ) : (
            <div className="mt-1">
              <p className="text-sm">In <b>{fmtTime(att.check_in)}</b>{att.check_out && <> · Out <b>{fmtTime(att.check_out)}</b></>}{att.is_field && " · field"}</p>
              {!att.check_out && <Button variant="outline" className="mt-3 w-full" onClick={checkOut}><LogOut className="mr-1.5 size-4" /> Check out</Button>}
            </div>
          )}
        </Card>
        <Kpi label="Hours logged today" value={hours(todayMin)} tone="highlight" hint="Target 8h" />
        <Kpi label="Due today + overdue" value={due.length} tone={overdue ? "bad" : "default"} hint={overdue ? `${overdue} overdue` : "Nothing overdue"} />
      </div>
      <DayPlan uid={uid} today={today} tasks={tasks} loggedTodayMin={todayMin} />
      <Card className="mb-4 overflow-hidden p-0">
        <div className="px-5 pt-5"><CardTitle>Today & overdue</CardTitle></div>
        {due.length === 0 ? <div className="p-5 pt-0"><Empty>Nothing due today. Pick something from this week.</Empty></div> : due.map((t) => <TaskRowItem key={t.id} task={t} />)}
      </Card>
      <Card className="overflow-hidden p-0">
        <div className="px-5 pt-5"><CardTitle>Coming up this week</CardTitle></div>
        {soon.length === 0 ? <div className="p-5 pt-0"><Empty>No other tasks this week.</Empty></div> : soon.map((t) => <TaskRowItem key={t.id} task={t} />)}
      </Card>
    </div>
  );
}
