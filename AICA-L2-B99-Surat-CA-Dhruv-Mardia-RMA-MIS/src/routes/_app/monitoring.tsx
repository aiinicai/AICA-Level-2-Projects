import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Plus, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTeams } from "@/lib/data";
import { addDays, fmtDate, fmtDateTime, fmtTime, hours, istToInstant, todayIST } from "@/lib/format";
import { useProfiles } from "@/lib/masters";
import { liveStatus } from "@/lib/rules";
import { newDeviceKey, sha256Hex } from "@/lib/device-key";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/monitoring")({
  head: () => ({ meta: [{ title: "Monitoring – RMA MIS" }, { name: "description", content: "Activity metadata: live board, day timeline and flags." }] }),
  component: Monitoring,
});

const CAT_COLOR: Record<string, string> = { work: "bg-brand", neutral: "bg-slate-300", nonwork: "bg-red-400", personal_mail: "bg-red-400", idle: "bg-saffron/60" };
const CAT_LABEL: Record<string, string> = { work: "Work", neutral: "Neutral", nonwork: "Non-work", personal_mail: "Personal mail", idle: "Idle" };
const STATUS_CLS: Record<string, string> = { Active: "bg-emerald-50 text-emerald-800", Idle: "bg-amber-50 text-amber-800", Offline: "bg-slate-100 text-slate-600", "On leave": "bg-violet-50 text-violet-800", Field: "bg-sky-50 text-sky-800" };

function Monitoring() {
  const { isPartner, isManager } = useAuth();
  return (
    <div>
      <PageHeader title="Monitoring" subtitle={isManager ? undefined : "Your own activity summary"} />
      <div className="mb-4 flex items-start gap-2 rounded-xl border border-brand/30 bg-accent/50 p-3 text-sm text-brand">
        <ShieldCheck className="mt-0.5 size-4 shrink-0" />Monitoring metadata only: no screenshots, keystrokes or content. Per firm monitoring policy (DPDP).
      </div>
      <Tabs defaultValue="live">
        <TabsList className="mb-3 flex-wrap">
          <TabsTrigger value="live">Live board</TabsTrigger><TabsTrigger value="day">Day view</TabsTrigger><TabsTrigger value="flags">Flags</TabsTrigger>
          {isPartner && <><TabsTrigger value="rules">Category rules</TabsTrigger><TabsTrigger value="devices">Devices</TabsTrigger></>}
        </TabsList>
        <TabsContent value="live"><LiveBoard /></TabsContent>
        <TabsContent value="day"><DayView /></TabsContent>
        <TabsContent value="flags"><Flags /></TabsContent>
        {isPartner && <><TabsContent value="rules"><Rules /></TabsContent><TabsContent value="devices"><Devices /></TabsContent></>}
      </Tabs>
    </div>
  );
}

function usePeople() {
  const { data = [] } = useProfiles();
  return data.filter((p) => p.level !== "Partner");
}

function LiveBoard() {
  const { isPartner } = useAuth();
  const people = usePeople();
  const { data: teams = [] } = useTeams();
  const qc = useQueryClient();
  const today = todayIST();
  const { data } = useQuery({
    queryKey: ["live-board"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const since = new Date(Date.now() - 6 * 3600_000).toISOString();
      const [ev, att, lv] = await Promise.all([
        supabase.from("activity_events").select("staff_id, ts, active, category, app, domain").gte("ts", since).order("ts", { ascending: false }).limit(5000),
        supabase.from("attendance").select("staff_id, check_in, check_out, is_field").eq("date", today),
        supabase.from("leave_requests").select("staff_id").eq("status", "approved").lte("from_date", today).gte("to_date", today),
      ]);
      return { ev: ev.data ?? [], att: att.data ?? [], lv: lv.data ?? [] };
    },
  });
  async function refresh() {
    const { error } = await supabase.rpc("demo_refresh_live");
    if (error) toast.error(error.message); else { toast.success("Demo activity refreshed"); qc.invalidateQueries({ queryKey: ["live-board"] }); }
  }
  const now = Date.now();
  const tiles = people.map((p) => {
    const last = data?.ev.find((e) => e.staff_id === p.id) ?? null;
    const att = data?.att.find((a) => a.staff_id === p.id);
    const status = liveStatus({ onLeave: !!data?.lv.some((l) => l.staff_id === p.id), field: !!att?.is_field && !att.check_out, lastTs: last?.ts ?? null, lastActive: last?.active ?? false, now });
    return { p, last, status };
  });
  const counts = ["Active", "Idle", "Field", "On leave", "Offline"].map((s) => [s, tiles.filter((t) => t.status === s).length] as const);
  return (
    <div>
      <div className="mb-3 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
        <div className="flex flex-wrap gap-2">{counts.map(([s, n]) => <span key={s} className={cn("rounded-full px-2.5 py-1 text-xs font-semibold", STATUS_CLS[s])}>{s} {n}</span>)}</div>
        {isPartner && <Button variant="outline" size="sm" onClick={refresh}><RefreshCw className="mr-1 size-3.5" /> Simulate demo activity</Button>}
      </div>
      {tiles.length === 0 ? <Empty>No one to show.</Empty> : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {tiles.map(({ p, last, status }) => (
            <Card key={p.id} className="p-4">
              <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2">
                <p className="truncate text-sm font-bold">{p.full_name}</p>
                <span className={cn("size-2.5 rounded-full", status === "Active" ? "bg-emerald-500" : status === "Idle" ? "bg-saffron" : status === "Field" ? "bg-sky-500" : status === "On leave" ? "bg-violet-400" : "bg-slate-300")} />
              </div>
              <p className="truncate text-[11px] text-muted-foreground">{teams.find((t) => t.id === p.team_id)?.name}</p>
              <span className={cn("mt-2 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold", STATUS_CLS[status])}>{status}</span>
              {last && status !== "Offline" && status !== "On leave" && (
                <p className="mt-1.5 truncate text-[11px] text-slate-ink">{CAT_LABEL[last.active ? last.category : "idle"]} · {last.domain ?? last.app}</p>
              )}
              {last && <p className="text-[10px] text-muted-foreground">Last seen {fmtTime(last.ts)}</p>}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function DayView() {
  const { session } = useAuth();
  const people = usePeople();
  const [staff, setStaff] = useState<string>("");
  const [date, setDate] = useState(todayIST());
  const uid = session!.user.id;
  useEffect(() => { if (!staff && people.length) setStaff(people.some((p) => p.id === uid) ? uid : people[0]!.id); }, [people, staff, uid]);
  const { data } = useQuery({
    queryKey: ["day-view", staff, date],
    enabled: !!staff,
    queryFn: async () => {
      const [ev, d] = await Promise.all([
        supabase.from("activity_events").select("ts, active, category, seconds, app, domain").eq("staff_id", staff)
          .gte("ts", istToInstant(date, "00:00")).lt("ts", istToInstant(addDays(date, 1), "00:00")).order("ts").limit(5000),
        supabase.from("activity_daily").select("*").eq("staff_id", staff).eq("date", date).maybeSingle(),
      ]);
      return { ev: ev.data ?? [], day: d.data };
    },
  });
  const startMs = new Date(istToInstant(date, "08:00")).getTime(), span = 13 * 3600_000;
  const day = data?.day;
  const total = day ? day.work_minutes + day.neutral_minutes + day.nonwork_minutes + day.idle_minutes : 0;
  const top = (j: unknown) => (Array.isArray(j) ? j : []) as { name: string; minutes: number }[];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {people.length > 1 && (
          <Select value={staff} onValueChange={setStaff}><SelectTrigger className="w-56"><SelectValue placeholder="Staff" /></SelectTrigger>
            <SelectContent>{people.map((p) => <SelectItem key={p.id} value={p.id}>{p.full_name}</SelectItem>)}</SelectContent></Select>
        )}
        <Input type="date" className="w-44" value={date} onChange={(e) => setDate(e.target.value)} aria-label="Date" />
      </div>
      <Card>
        <CardTitle>Timeline · {fmtDate(date)}</CardTitle>
        {data?.ev.length ? (
          <>
            <div className="relative h-10 overflow-hidden rounded-lg bg-muted">
              {data.ev.map((e) => {
                const left = ((new Date(e.ts).getTime() - startMs) / span) * 100;
                const w = (e.seconds * 1000 / span) * 100;
                if (left + w < 0 || left > 100) return null;
                return <div key={e.ts} title={`${fmtTime(e.ts)} · ${e.domain ?? e.app ?? ""}`} className={cn("absolute inset-y-0", CAT_COLOR[e.active ? e.category : "idle"])} style={{ left: `${Math.max(0, left)}%`, width: `${Math.max(0.15, w)}%` }} />;
              })}
            </div>
            <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">{["8 AM", "11 AM", "2 PM", "5 PM", "9 PM"].map((t) => <span key={t}>{t}</span>)}</div>
          </>
        ) : day ? (
          <div className="flex h-10 overflow-hidden rounded-lg">
            {(["work", "neutral", "nonwork", "idle"] as const).map((k) => {
              const v = k === "work" ? day.work_minutes : k === "neutral" ? day.neutral_minutes : k === "nonwork" ? day.nonwork_minutes : day.idle_minutes;
              return <div key={k} className={CAT_COLOR[k]} style={{ width: `${total ? (v / total) * 100 : 0}%` }} title={`${CAT_LABEL[k]} ${hours(v)}`} />;
            })}
          </div>
        ) : <Empty>No activity recorded for this day.</Empty>}
        <div className="mt-3 flex flex-wrap gap-3 text-xs">{(["work", "neutral", "nonwork", "idle"] as const).map((k) => <span key={k} className="flex items-center gap-1.5"><span className={cn("size-3 rounded", CAT_COLOR[k])} />{CAT_LABEL[k]}</span>)}</div>
        {!data?.ev.length && day && <p className="mt-2 text-xs text-muted-foreground">Daily summary only (no detailed samples for this day).</p>}
      </Card>
      {day && (
        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <CardTitle>Totals</CardTitle>
            <dl className="space-y-1.5 text-sm">
              {[["Active", day.active_minutes], ["Work", day.work_minutes], ["Neutral", day.neutral_minutes], ["Non-work", day.nonwork_minutes], ["Idle", day.idle_minutes]].map(([k, v]) => (
                <div key={k} className="flex justify-between"><dt className="text-muted-foreground">{k}</dt><dd className="font-bold">{hours(Number(v))}</dd></div>
              ))}
              <div className="flex justify-between"><dt className="text-muted-foreground">Personal-mail flags</dt><dd className="font-bold">{day.personal_mail_flags}</dd></div>
            </dl>
          </Card>
          <Card><CardTitle>Top apps</CardTitle>{top(day.top_apps).map((a) => <div key={a.name} className="flex justify-between py-1 text-sm"><span className="truncate">{a.name}</span><b>{hours(a.minutes)}</b></div>)}</Card>
          <Card><CardTitle>Top websites</CardTitle>{top(day.top_domains).map((a) => <div key={a.name} className="flex justify-between py-1 text-sm"><span className="truncate">{a.name}</span><b>{hours(a.minutes)}</b></div>)}</Card>
        </div>
      )}
    </div>
  );
}

function Flags() {
  const people = useProfiles().data ?? [];
  const from = addDays(todayIST(), -30);
  const { data = [] } = useQuery({
    queryKey: ["flags", from],
    queryFn: async () => (await supabase.from("activity_daily").select("staff_id, date, nonwork_minutes, personal_mail_flags, active_minutes")
      .gte("date", from).or("nonwork_minutes.gte.45,personal_mail_flags.gt.0").order("date", { ascending: false }).limit(500)).data ?? [],
  });
  const name = (id: string) => people.find((p) => p.id === id)?.full_name ?? "—";
  return (
    <Card className="overflow-x-auto p-0">
      {data.length === 0 ? <div className="p-5"><Empty>No flags in the last 30 days.</Empty></div> : (
        <table className="w-full min-w-[560px] text-sm">
          <thead className="border-b text-left text-xs text-muted-foreground"><tr><th className="p-3">Person</th><th>Date</th><th className="text-right">Non-work</th><th className="text-right">% of active</th><th className="p-3 text-right">Personal mail</th></tr></thead>
          <tbody className="divide-y">
            {data.map((r) => (
              <tr key={r.staff_id + r.date}>
                <td className="p-3 font-semibold">{name(r.staff_id)}</td><td>{fmtDate(r.date)}</td>
                <td className={cn("text-right font-bold", r.nonwork_minutes >= 45 && "text-red-600")}>{hours(r.nonwork_minutes)}</td>
                <td className="text-right">{r.active_minutes ? Math.round((r.nonwork_minutes / r.active_minutes) * 100) : 0}%</td>
                <td className={cn("p-3 text-right font-bold", r.personal_mail_flags > 0 && "text-amber-700")}>{r.personal_mail_flags}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function Rules() {
  const qc = useQueryClient();
  const { data = [] } = useQuery({ queryKey: ["rules"], queryFn: async () => (await supabase.from("category_rules").select("*").order("category").order("pattern")).data ?? [] });
  const [f, setF] = useState({ pattern: "", match_type: "domain", category: "work" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["rules"] });
  async function add() {
    if (!f.pattern.trim()) return;
    const { error } = await supabase.from("category_rules").insert({ ...f, pattern: f.pattern.trim().toLowerCase() });
    if (error) toast.error(error.message); else { setF({ ...f, pattern: "" }); refresh(); }
  }
  async function update(id: string, category: string) { const { error } = await supabase.from("category_rules").update({ category }).eq("id", id); if (error) toast.error(error.message); refresh(); }
  async function del(id: string) { const { error } = await supabase.from("category_rules").delete().eq("id", id); if (error) toast.error(error.message); refresh(); }
  const catSel = (v: string, on: (v: string) => void) => (
    <Select value={v} onValueChange={on}><SelectTrigger className="h-8 w-36"><SelectValue /></SelectTrigger>
      <SelectContent>{["work", "neutral", "nonwork", "personal_mail"].map((c) => <SelectItem key={c} value={c}>{CAT_LABEL[c]}</SelectItem>)}</SelectContent></Select>
  );
  return (
    <Card>
      <CardTitle>Category rules</CardTitle>
      <p className="mb-3 text-xs text-muted-foreground">An app rule matches when its text is contained in the app name; a website rule when contained in the domain. Priority: personal mail, non-work, work, then neutral.</p>
      <div className="mb-3 grid grid-cols-[minmax(0,1fr)_auto] gap-2 sm:flex">
        <Input placeholder="e.g. tally or gst.gov.in" value={f.pattern} onChange={(e) => setF({ ...f, pattern: e.target.value })} />
        <div className="flex gap-2">
          <Select value={f.match_type} onValueChange={(v) => setF({ ...f, match_type: v })}><SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="app">App</SelectItem><SelectItem value="domain">Website</SelectItem></SelectContent></Select>
          {catSel(f.category, (v) => setF({ ...f, category: v }))}
          <Button onClick={add} aria-label="Add rule"><Plus className="size-4" /></Button>
        </div>
      </div>
      <div className="divide-y">
        {data.map((r) => (
          <div key={r.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 py-2">
            <p className="truncate text-sm"><span className="mr-2 rounded bg-muted px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-ink">{r.match_type === "app" ? "App" : "Web"}</span>{r.pattern}</p>
            <div className="flex items-center gap-1">{catSel(r.category, (v) => update(r.id, v))}<Button size="icon" variant="ghost" aria-label={`Delete ${r.pattern}`} onClick={() => del(r.id)}><Trash2 className="size-4" /></Button></div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function Devices() {
  const people = usePeople();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: "", staff: "" });
  const [shownKey, setShownKey] = useState<string | null>(null);
  const [origin, setOrigin] = useState("");
  useEffect(() => setOrigin(window.location.origin), []);
  const url = `${origin}/api/agent/ingest`;
  const { data = [] } = useQuery({ queryKey: ["devices"], queryFn: async () => (await supabase.from("devices").select("*").order("created_at", { ascending: false })).data ?? [] });
  async function register() {
    const key = newDeviceKey();
    const { error } = await supabase.from("devices").insert({ name: f.name.trim(), staff_id: f.staff, api_key_hash: await sha256Hex(key) });
    if (error) { toast.error(error.message); return; }
    setShownKey(key); setF({ name: "", staff: "" });
    qc.invalidateQueries({ queryKey: ["devices"] });
  }
  async function del(id: string) { const { error } = await supabase.from("devices").delete().eq("id", id); if (error) toast.error(error.message); qc.invalidateQueries({ queryKey: ["devices"] }); }
  const copy = (s: string) => { void navigator.clipboard.writeText(s); toast.success("Copied"); };
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>Agent ingest URL</CardTitle>
        <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2"><Input readOnly value={url} className="font-mono text-xs" aria-label="Ingest URL" /><Button variant="outline" onClick={() => copy(url)}><Copy className="mr-1 size-4" /> Copy</Button></div>
        <p className="mt-2 text-xs text-muted-foreground">POST JSON with header <code>x-device-key</code>. Paste this URL and the device key into the Windows agent config.</p>
      </Card>
      <Card>
        <CardTitle right={<Button size="sm" onClick={() => { setShownKey(null); setOpen(true); }}><Plus className="mr-1 size-4" /> Register device</Button>}>Devices</CardTitle>
        {data.length === 0 ? <Empty>No devices registered yet.</Empty> : (
          <div className="divide-y">
            {data.map((d) => (
              <div key={d.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 py-2.5">
                <div className="min-w-0"><p className="truncate text-sm font-semibold">{d.name}</p>
                  <p className="text-xs text-muted-foreground">{people.find((p) => p.id === d.staff_id)?.full_name ?? "Unassigned"} · last seen {d.last_seen_at ? fmtDateTime(d.last_seen_at) : "never"}</p></div>
                <Button size="icon" variant="ghost" aria-label={`Remove ${d.name}`} onClick={() => del(d.id)}><Trash2 className="size-4" /></Button>
              </div>
            ))}
          </div>
        )}
      </Card>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader><DialogTitle className="text-brand">{shownKey ? "Device key" : "Register device"}</DialogTitle></DialogHeader>
          {shownKey ? (
            <div className="space-y-3">
              <p className="text-sm">Copy this key now. It is shown <b>only once</b>; only its fingerprint is stored.</p>
              <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2"><Input readOnly value={shownKey} className="font-mono text-xs" aria-label="Device key" /><Button onClick={() => copy(shownKey)}><Copy className="mr-1 size-4" /> Copy</Button></div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="space-y-1.5"><Label>Device name</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. GST-PC-03" /></div>
              <div className="space-y-1.5"><Label>Staff member</Label>
                <Select value={f.staff} onValueChange={(v) => setF({ ...f, staff: v })}><SelectTrigger><SelectValue placeholder="Choose" /></SelectTrigger>
                  <SelectContent>{people.map((p) => <SelectItem key={p.id} value={p.id}>{p.full_name}</SelectItem>)}</SelectContent></Select></div>
            </div>
          )}
          <DialogFooter>{shownKey ? <Button onClick={() => setOpen(false)}>Done</Button> : <Button onClick={register} disabled={!f.name.trim() || !f.staff}>Generate key</Button>}</DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
