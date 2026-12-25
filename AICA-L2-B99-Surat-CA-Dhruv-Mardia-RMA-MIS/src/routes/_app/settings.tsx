import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtDateTime, todayIST } from "@/lib/format";
import { useProfiles } from "@/lib/masters";
import { weightsTotal, type Weights } from "@/lib/rules";
import { whatsapp } from "@/lib/notify";
import { digestText, firstName } from "@/lib/notify/digest";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const Route = createFileRoute("/_app/settings")({
  head: () => ({ meta: [{ title: "Settings – RMA MIS" }] }),
  component: Settings,
});

const W_LABEL: [keyof Weights, string][] = [["on_time", "On-time"], ["efficiency", "Efficiency"], ["quality", "Quality"], ["productive", "Productive time"], ["rating", "Head rating"]];

function Settings() {
  const { isPartner } = useAuth();
  const qc = useQueryClient();
  const { data: people = [] } = useProfiles();
  const { data: s } = useQuery({
    queryKey: ["settings-all"],
    queryFn: async () => {
      const [st, h, o] = await Promise.all([
        supabase.from("settings").select("*"),
        supabase.from("holidays").select("*").order("date"),
        supabase.from("message_outbox").select("*").order("created_at", { ascending: false }).limit(50),
      ]);
      return { settings: new Map((st.data ?? []).map((r) => [r.key, r.value])), hol: h.data ?? [], outbox: o.data ?? [] };
    },
  });
  const [w, setW] = useState<Weights>({ on_time: 30, efficiency: 25, quality: 20, productive: 10, rating: 15 });
  const [g, setG] = useState({ idle: "5", overhead: "30", hours: "1800", wh: "8", small: "0.75", medium: "1", large: "1.5", lo: "5", hi: "15" });
  const [hol, setHol] = useState({ date: "", name: "" });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!s) return;
    const sw = s.settings.get("scorecard_weights") as Weights | undefined;
    if (sw) setW(sw);
    const cf = (s.settings.get("complexity_factors") ?? {}) as { small?: number; medium?: number; large?: number };
    setG({ idle: String(s.settings.get("idle_threshold_min") ?? 5), overhead: String(s.settings.get("overhead_pct") ?? 30), hours: String(s.settings.get("productive_hours") ?? 1800),
      wh: String(s.settings.get("working_hours_per_day") ?? 8), small: String(cf.small ?? 0.75), medium: String(cf.medium ?? 1), large: String(cf.large ?? 1.5),
      lo: String(Number((s.settings.get("size_slabs") as { small_below?: number } | undefined)?.small_below ?? 5e7) / 1e7), hi: String(Number((s.settings.get("size_slabs") as { big_above?: number } | undefined)?.big_above ?? 15e7) / 1e7) });
  }, [s]);
  if (!isPartner) return <Empty>Settings are available to partners.</Empty>;
  const refresh = () => qc.invalidateQueries({ queryKey: ["settings-all"] });
  const total = weightsTotal(w);

  async function save(rows: { key: string; value: unknown }[]) {
    const { error } = await supabase.from("settings").upsert(rows.map((r) => ({ key: r.key, value: r.value as never })));
    if (error) toast.error(error.message); else { toast.success("Saved"); refresh(); qc.invalidateQueries({ queryKey: ["scorecard"] }); }
  }
  async function addHol() {
    const { error } = await supabase.from("holidays").insert(hol);
    if (error) toast.error(error.message); else { setHol({ date: "", name: "" }); refresh(); }
  }
  async function delHol(id: string) { await supabase.from("holidays").delete().eq("id", id); refresh(); }
  async function digest() {
    setBusy(true);
    try {
      const today = todayIST();
      const { data: tasks } = await supabase.from("tasks").select("title, internal_deadline, assignee_id").neq("status", "done").lte("internal_deadline", today).not("assignee_id", "is", null).order("internal_deadline");
      const staff = people.filter((p) => p.level !== "Partner");
      for (const p of staff) {
        const mine = (tasks ?? []).filter((t) => t.assignee_id === p.id).slice(0, 8);
        await whatsapp.send({ userId: p.id, recipient: p.phone, title: "Daily task digest", body: digestText(firstName(p.full_name), mine), template: "daily_task_digest", payload: { date: today, count: mine.length } });
      }
      toast.success(`Digest queued for ${staff.length} people`);
      refresh();
    } catch (e) { toast.error(e instanceof Error ? e.message : "Digest failed"); }
    setBusy(false);
  }
  async function reset() {
    if (!confirm("Delete all demo tasks, time, attendance and activity and seed them again?")) return;
    setBusy(true);
    const { error } = await supabase.rpc("reset_demo_data");
    setBusy(false);
    if (error) toast.error(error.message); else { toast.success("Demo data reset"); qc.invalidateQueries(); }
  }

  return (
    <div>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle right={<span className={total === 100 ? "text-xs font-bold text-emerald-700" : "text-xs font-bold text-red-600"}>Total {total}</span>}>Scorecard weights</CardTitle>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {W_LABEL.map(([k, l]) => <div key={k} className="space-y-1.5"><Label className="text-xs">{l}</Label><Input type="number" value={w[k]} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) || 0 })} /></div>)}
          </div>
          <Button className="mt-3" disabled={total !== 100} onClick={() => save([{ key: "scorecard_weights", value: w }])}>Save weights</Button>
          {total !== 100 && <p className="mt-2 text-xs text-red-600">Weights must total 100.</p>}
        </Card>
        <Card>
          <CardTitle>General</CardTitle>
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1.5"><Label className="text-xs">Idle threshold (min)</Label><Input type="number" value={g.idle} onChange={(e) => setG({ ...g, idle: e.target.value })} /></div>
            <div className="space-y-1.5"><Label className="text-xs">Overhead %</Label><Input type="number" value={g.overhead} onChange={(e) => setG({ ...g, overhead: e.target.value })} /></div>
            <div className="space-y-1.5"><Label className="text-xs">Productive hrs/yr</Label><Input type="number" value={g.hours} onChange={(e) => setG({ ...g, hours: e.target.value })} /></div>
          </div>
          <div className="mt-3 grid grid-cols-4 gap-3">
            <div className="space-y-1.5"><Label className="text-xs">Working hrs/day</Label><Input type="number" step={0.5} value={g.wh} onChange={(e) => setG({ ...g, wh: e.target.value })} /></div>
            {(["small", "medium", "large"] as const).map((k) => <div key={k} className="space-y-1.5"><Label className="text-xs">{({ small: "Small", medium: "Medium", large: "Big" })[k]} client ×</Label><Input type="number" step={0.05} value={g[k]} onChange={(e) => setG({ ...g, [k]: e.target.value })} /></div>)}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div className="space-y-1.5"><Label className="text-xs">Small below (₹ Cr)</Label><Input type="number" step={0.5} value={g.lo} onChange={(e) => setG({ ...g, lo: e.target.value })} /></div>
            <div className="space-y-1.5"><Label className="text-xs">Big above (₹ Cr)</Label><Input type="number" step={0.5} value={g.hi} onChange={(e) => setG({ ...g, hi: e.target.value })} /></div>
          </div>
          <Button className="mt-3" onClick={() => save([{ key: "size_slabs", value: { small_below: Number(g.lo) * 1e7, big_above: Number(g.hi) * 1e7 } }, { key: "working_hours_per_day", value: Number(g.wh) || 8 }, { key: "complexity_factors", value: { small: Number(g.small), medium: Number(g.medium), large: Number(g.large) } }, { key: "idle_threshold_min", value: Number(g.idle) }, { key: "overhead_pct", value: Number(g.overhead) }, { key: "productive_hours", value: Number(g.hours) }])}>Save</Button>
        </Card>
        <Card>
          <CardTitle>Holidays</CardTitle>
          <div className="mb-3 grid grid-cols-[9rem_minmax(0,1fr)_auto] gap-2">
            <Input type="date" value={hol.date} onChange={(e) => setHol({ ...hol, date: e.target.value })} aria-label="Holiday date" />
            <Input placeholder="Name" value={hol.name} onChange={(e) => setHol({ ...hol, name: e.target.value })} />
            <Button onClick={addHol} disabled={!hol.date || !hol.name} aria-label="Add holiday"><Plus className="size-4" /></Button>
          </div>
          <div className="max-h-72 divide-y overflow-y-auto">
            {s?.hol.map((h) => <div key={h.id} className="flex items-center justify-between py-1.5 text-sm"><span><b>{fmtDate(h.date)}</b> · {h.name}</span><Button size="icon" variant="ghost" aria-label={`Delete ${h.name}`} onClick={() => delHol(h.id)}><Trash2 className="size-4" /></Button></div>)}
          </div>
        </Card>
        <Card>
          <CardTitle>Messages & demo</CardTitle>
          <div className="flex flex-wrap gap-2">
            <Button onClick={digest} disabled={busy}><Send className="mr-1 size-4" /> Daily task digest</Button>
            <Button variant="outline" onClick={reset} disabled={busy}>Seed / reset demo data</Button>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">The digest writes one WhatsApp message per staff member to the outbox; a WhatsApp provider will send them in phase 2.</p>
        </Card>
      </div>
      <Card className="mt-4">
        <CardTitle>Outbox (latest 50)</CardTitle>
        {!s?.outbox.length ? <Empty>Outbox is empty.</Empty> : (
          <div className="divide-y">
            {s.outbox.map((m) => {
              const p = m.payload as { body?: string };
              return (
                <div key={m.id} className="py-2.5">
                  <p className="text-xs text-muted-foreground"><b className="uppercase">{m.channel}</b> · {people.find((x) => x.id === m.recipient_user)?.full_name ?? m.recipient ?? "—"} · {m.template} · {m.status} · {fmtDateTime(m.created_at)}</p>
                  <p className="mt-1 whitespace-pre-line text-sm">{p.body}</p>
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
