import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { addDays, dow, fmtDate, fmtShort, todayIST } from "@/lib/format";
import { useProfiles } from "@/lib/masters";
import { LEAVE_QUOTA, leaveBalances, type LeaveType } from "@/lib/rules";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/attendance")({
  head: () => ({ meta: [{ title: "Attendance & Leave – RMA MIS" }, { name: "description", content: "Attendance register, leave balances and leave calendar." }] }),
  component: Attendance,
});

type Cell = "P" | "F" | "L" | "H" | "A" | "S" | "";
const CELL: Record<Cell, string> = {
  P: "bg-emerald-100 text-emerald-800", F: "bg-sky-100 text-sky-800", L: "bg-amber-100 text-amber-800",
  H: "bg-saffron/40 text-saffron-foreground", A: "bg-red-100 text-red-700", S: "bg-muted text-muted-foreground/60", "": "",
};
const LEGEND: [Cell, string][] = [["P", "Present"], ["F", "Field"], ["L", "Leave"], ["H", "Holiday"], ["A", "Absent"], ["S", "Sunday"]];

function Attendance() {
  const { session, isManager } = useAuth();
  const uid = session!.user.id;
  const qc = useQueryClient();
  const today = todayIST();
  const [month, setMonth] = useState(today.slice(0, 7) + "-01");
  const [apply, setApply] = useState(false);
  const end = addDays(new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 1)).toISOString().slice(0, 10), 0);
  const days: string[] = [];
  for (let d = month; d < end; d = addDays(d, 1)) days.push(d);
  const { data: people = [] } = useProfiles();
  const { data } = useQuery({
    queryKey: ["attendance", month],
    queryFn: async () => {
      const [a, l, h] = await Promise.all([
        supabase.from("attendance").select("staff_id, date, check_in, is_field").gte("date", month).lt("date", end),
        supabase.from("leave_requests").select("*").lte("from_date", end).gte("to_date", month).order("from_date"),
        supabase.from("holidays").select("date, name").gte("date", month).lt("date", end),
      ]);
      return { att: a.data ?? [], leave: l.data ?? [], hol: h.data ?? [] };
    },
  });
  const { data: myLeave = [] } = useQuery({
    queryKey: ["my-leave", uid],
    queryFn: async () => (await supabase.from("leave_requests").select("*").eq("staff_id", uid).order("from_date", { ascending: false })).data ?? [],
  });
  const bal = leaveBalances(myLeave.map((r) => ({ ...r, days: Number(r.days) })), Number(today.slice(0, 4)));
  const hol = new Map((data?.hol ?? []).map((h) => [h.date, h.name]));
  const rows = (isManager ? people.filter((p) => p.designation !== "Partner" && p.level !== "Partner") : people.filter((p) => p.id === uid));
  function cell(staff: string, d: string): Cell {
    if (dow(d) === 0) return "S";
    if (hol.has(d)) return "H";
    if (data?.leave.some((l) => l.staff_id === staff && l.status === "approved" && l.from_date <= d && l.to_date >= d)) return "L";
    const a = data?.att.find((x) => x.staff_id === staff && x.date === d);
    if (a?.check_in) return a.is_field ? "F" : "P";
    return d < today ? "A" : "";
  }
  const monthLabel = new Date(month + "T00:00:00Z").toLocaleString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });
  const shift = (n: number) => setMonth(new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1 + n, 1)).toISOString().slice(0, 10));
  const monthLeaves = (data?.leave ?? []).filter((l) => l.status !== "rejected");

  return (
    <div>
      <PageHeader title="Attendance & Leave" subtitle={monthLabel}
        actions={<>{isManager && <Button variant="outline" asChild><Link to="/approvals">Leave approvals</Link></Button>}<Button onClick={() => setApply(true)}><Plus className="mr-1 size-4" /> Apply leave</Button></>} />
      <div className="mb-4 grid grid-cols-3 gap-3">
        {bal.map((b) => (
          <Card key={b.type} className="p-4">
            <p className="text-xs font-medium text-muted-foreground">{b.type} balance</p>
            <p className="mt-1 text-2xl font-extrabold"><span className="rounded-md bg-saffron px-1.5 text-saffron-foreground">{b.left}</span><span className="text-sm font-medium text-muted-foreground"> / {b.quota}</span></p>
          </Card>
        ))}
      </div>
      <Card>
        <CardTitle right={<div className="flex gap-1"><Button variant="outline" size="icon" aria-label="Previous month" onClick={() => shift(-1)}><ChevronLeft className="size-4" /></Button><Button variant="outline" size="icon" aria-label="Next month" onClick={() => shift(1)}><ChevronRight className="size-4" /></Button></div>}>Register</CardTitle>
        <div className="mb-3 flex flex-wrap gap-3 text-xs">
          {LEGEND.map(([c, l]) => <span key={c} className="flex items-center gap-1.5"><span className={cn("flex size-5 items-center justify-center rounded text-[10px] font-bold", CELL[c])}>{c === "S" ? "" : c}</span>{l}</span>)}
        </div>
        <div className="overflow-x-auto">
          <table className="border-separate border-spacing-0.5 text-[11px]">
            <thead><tr><th className="sticky left-0 z-10 min-w-36 bg-card pr-2 text-left font-semibold">Staff</th>
              {days.map((d) => <th key={d} className={cn("w-6 text-center font-medium", dow(d) === 0 ? "text-muted-foreground/50" : "text-muted-foreground")}>{Number(d.slice(8))}</th>)}
              <th className="pl-2 text-left font-semibold">P</th></tr></thead>
            <tbody>
              {rows.map((p) => {
                const cells = days.map((d) => cell(p.id, d));
                return (
                  <tr key={p.id}>
                    <td className="sticky left-0 z-10 max-w-40 truncate bg-card pr-2 font-medium">{p.full_name}</td>
                    {cells.map((c, i) => <td key={days[i]} title={hol.get(days[i] ?? "") ?? undefined} className={cn("h-6 w-6 rounded text-center font-bold", CELL[c])}>{c === "S" ? "" : c}</td>)}
                    <td className="pl-2 font-bold">{cells.filter((c) => c === "P" || c === "F").length}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Leave calendar · {monthLabel}</CardTitle>
          {monthLeaves.length === 0 ? <Empty>No leave this month.</Empty> : (
            <div className="divide-y">
              {monthLeaves.map((l) => (
                <div key={l.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5">
                  <div className="min-w-0"><p className="truncate text-sm font-semibold">{people.find((p) => p.id === l.staff_id)?.full_name ?? "—"}</p>
                    <p className="text-xs text-muted-foreground">{l.leave_type} · {fmtShort(l.from_date)} → {fmtShort(l.to_date)} · {Number(l.days)} day(s)</p></div>
                  <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", l.status === "approved" ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800")}>{l.status}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card>
          <CardTitle>My leave requests</CardTitle>
          {myLeave.length === 0 ? <Empty>No requests yet.</Empty> : (
            <div className="divide-y">
              {myLeave.slice(0, 10).map((l) => (
                <div key={l.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5">
                  <div className="min-w-0"><p className="text-sm font-semibold">{l.leave_type} · {Number(l.days)} day(s)</p>
                    <p className="truncate text-xs text-muted-foreground">{fmtDate(l.from_date)} → {fmtDate(l.to_date)}{l.reason ? ` · ${l.reason}` : ""}</p></div>
                  <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", l.status === "approved" ? "bg-emerald-50 text-emerald-800" : l.status === "rejected" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-800")}>{l.status}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
      <ApplyLeave open={apply} onOpenChange={setApply} balances={bal} onDone={() => { qc.invalidateQueries({ queryKey: ["my-leave"] }); qc.invalidateQueries({ queryKey: ["attendance"] }); }} />
    </div>
  );
}

function ApplyLeave({ open, onOpenChange, balances, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; balances: { type: LeaveType; left: number }[]; onDone: () => void }) {
  const { session } = useAuth();
  const t = todayIST();
  const [f, setF] = useState({ type: "CL" as LeaveType, from: t, to: t, reason: "" });
  let days = 0;
  for (let d = f.from; d <= f.to && days < 60; d = addDays(d, 1)) if (dow(d) !== 0) days++;
  const left = balances.find((b) => b.type === f.type)?.left ?? 0;
  async function save() {
    const { error } = await supabase.from("leave_requests").insert({ staff_id: session!.user.id, leave_type: f.type, from_date: f.from, to_date: f.to, days, reason: f.reason || null, status: "pending" });
    if (error) { toast.error(error.message); return; }
    toast.success("Leave request sent to your team head");
    onDone(); onOpenChange(false);
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader><DialogTitle className="text-brand">Apply for leave</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2"><Label>Type</Label>
            <Select value={f.type} onValueChange={(v) => setF({ ...f, type: v as LeaveType })}><SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>{(Object.keys(LEAVE_QUOTA) as LeaveType[]).map((k) => <SelectItem key={k} value={k}>{k === "CL" ? "Casual (CL)" : k === "SL" ? "Sick (SL)" : "Earned (EL)"} · {balances.find((b) => b.type === k)?.left} left</SelectItem>)}</SelectContent></Select></div>
          <div className="space-y-1.5"><Label>From</Label><Input type="date" value={f.from} onChange={(e) => setF({ ...f, from: e.target.value, to: e.target.value > f.to ? e.target.value : f.to })} /></div>
          <div className="space-y-1.5"><Label>To</Label><Input type="date" value={f.to} min={f.from} onChange={(e) => setF({ ...f, to: e.target.value })} /></div>
          <div className="space-y-1.5 sm:col-span-2"><Label>Reason</Label><Textarea value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></div>
        </div>
        <p className={cn("text-sm", days > left ? "text-red-600" : "text-muted-foreground")}>{days} working day(s){days > left && ` – exceeds your ${f.type} balance of ${left}`}</p>
        <DialogFooter><Button onClick={save} disabled={days === 0 || days > left}>Send request</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
