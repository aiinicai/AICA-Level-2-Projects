import { useMemo, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil, Plus, X } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useNameOf, useTeams } from "@/lib/data";
import { fmtDateTime } from "@/lib/format";
import { hm, scaled, split, toHours } from "@/lib/time";
import { Card, PageHeader } from "@/components/app/bits";
import { ImportExcel } from "@/components/app/ImportExcel";
import { planStandards, readSheet, type StdData } from "@/lib/excel-import";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const Route = createFileRoute("/_app/task-master")({
  head: () => ({ meta: [{ title: "Task Master – RMA MIS" }, { name: "description", content: "Standard time for every compliance and ad-hoc task." }] }),
  component: TaskMaster,
});

type Row = { kind: "compliance" | "adhoc"; id: string; code: string; name: string; form: string; team_id: string | null; frequency: string; hours: number; notes: string; active: boolean; updated_at: string | null; updated_by: string | null };
const ALL = "all";

function TaskMaster() {
  const { isPartner } = useAuth();
  const { data: teams = [] } = useTeams();
  const nameOf = useNameOf();
  const qc = useQueryClient();
  const { data: items = [] } = useQuery({ queryKey: ["compliance"], queryFn: async () => (await supabase.from("compliance_items").select("*").order("code")).data ?? [] });
  const { data: stds = [] } = useQuery({ queryKey: ["task-standards"], queryFn: async () => (await supabase.from("task_type_standards").select("*").order("name")).data ?? [] });
  const { data: factors } = useQuery({ queryKey: ["settings", "complexity_factors"], queryFn: async () =>
    ((await supabase.from("settings").select("value").eq("key", "complexity_factors").maybeSingle()).data?.value ?? {}) as { small?: number; large?: number } });
  const fs = factors?.small ?? 0.75, fb = factors?.large ?? 1.5;
  const [q, setQ] = useState(""); const [team, setTeam] = useState(ALL); const [type, setType] = useState(ALL);
  const [edit, setEdit] = useState<(Row & { h: number; m: number }) | null>(null);

  const rows: Row[] = useMemo(() => [
    ...items.map((i) => ({ kind: "compliance" as const, id: i.id, code: i.code, name: i.name, form: i.form ?? "", team_id: i.team_id, frequency: i.frequency, hours: Number(i.standard_hours), notes: i.notes ?? "", active: i.active, updated_at: i.updated_at, updated_by: i.updated_by })),
    ...stds.map((s) => ({ kind: "adhoc" as const, id: s.id, code: s.code ?? "", name: s.name, form: s.form ?? "", team_id: s.team_id, frequency: s.frequency ?? "As needed", hours: Number(s.standard_hours), notes: s.notes ?? "", active: s.active, updated_at: s.updated_at, updated_by: s.updated_by })),
  ], [items, stds]);
  const shown = rows.filter((r) => (team === ALL || r.team_id === team) && (type === ALL || r.kind === type)
    && (!q || `${r.code} ${r.name} ${r.form}`.toLowerCase().includes(q.toLowerCase())));
  const last = rows.reduce<Row | null>((a, r) => (r.updated_at && (!a?.updated_at || r.updated_at > a.updated_at) ? r : a), null);
  const teamName = (id: string | null) => teams.find((t) => t.id === id)?.name ?? "—";
  const refresh = () => { qc.invalidateQueries({ queryKey: ["compliance"] }); qc.invalidateQueries({ queryKey: ["task-standards"] }); };

  async function save() {
    if (!edit) return;
    const hours = toHours(edit.h, edit.m);
    if (hours <= 0 || edit.name.trim().length < 2) { toast.error("Enter a task name and a time"); return; }
    const common = { name: edit.name.trim(), form: edit.form || null, team_id: edit.team_id, frequency: edit.frequency, standard_hours: hours, notes: edit.notes || null, active: edit.active };
    const { error } = edit.kind === "compliance"
      ? await supabase.from("compliance_items").update({ ...common, frequency: edit.frequency || "monthly", code: edit.code }).eq("id", edit.id)
      : edit.id === "new" ? await supabase.from("task_type_standards").insert({ ...common, code: edit.code || null, task_type: "general" })
      : await supabase.from("task_type_standards").update({ ...common, code: edit.code || null }).eq("id", edit.id);
    if (error) toast.error(error.message); else { toast.success("Saved"); setEdit(null); refresh(); }
  }
  async function toggle(r: Row, v: boolean) {
    const { error } = r.kind === "compliance" ? await supabase.from("compliance_items").update({ active: v }).eq("id", r.id) : await supabase.from("task_type_standards").update({ active: v }).eq("id", r.id);
    if (error) toast.error(error.message); else refresh();
  }
  async function saveImport(list: StdData[]) {
    for (const r of list) {
      const { error } = r.table === "compliance" ? await supabase.from("compliance_items").update({ standard_hours: r.hours }).eq("id", r.id)
        : r.id ? await supabase.from("task_type_standards").update({ standard_hours: r.hours, team_id: r.team_id }).eq("id", r.id)
        : await supabase.from("task_type_standards").insert({ name: r.name, team_id: r.team_id, task_type: r.task_type, standard_hours: r.hours });
      if (error) return error.message;
    }
    refresh(); return null;
  }
  const blank = (): Row & { h: number; m: number } => ({ kind: "adhoc", id: "new", code: "", name: "", form: "", team_id: teams[0]?.id ?? null, frequency: "As needed", hours: 1, notes: "", active: true, updated_at: null, updated_by: null, h: 1, m: 0 });
  const ed = (r: Row) => edit && edit.id === r.id && edit.kind === r.kind;
  const set = (p: Partial<Row & { h: number; m: number }>) => edit && setEdit({ ...edit, ...p });

  const editCells = (r: Row & { h: number; m: number }) => (
    <>
      <TableCell><Input className="h-8 w-24" value={r.code} onChange={(e) => set({ code: e.target.value })} aria-label="Code" /></TableCell>
      <TableCell><Input className="h-8 min-w-40" value={r.name} onChange={(e) => set({ name: e.target.value })} aria-label="Task" /></TableCell>
      <TableCell><Input className="h-8 w-24" value={r.form} onChange={(e) => set({ form: e.target.value })} aria-label="Form" /></TableCell>
      <TableCell><Select value={r.team_id ?? ""} onValueChange={(v) => set({ team_id: v })}><SelectTrigger className="h-8 w-32"><SelectValue placeholder="Team" /></SelectTrigger>
        <SelectContent>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select></TableCell>
      <TableCell><Input className="h-8 w-24" value={r.frequency} onChange={(e) => set({ frequency: e.target.value })} aria-label="Frequency" /></TableCell>
      <TableCell>{r.kind === "compliance" ? "Compliance" : "Ad-hoc"}</TableCell>
      <TableCell><div className="flex items-center gap-1">
        <Input className="h-8 w-14" type="number" min={0} value={r.h} onChange={(e) => set({ h: Number(e.target.value) })} aria-label="Hours" />:
        <Input className="h-8 w-14" type="number" min={0} max={59} value={r.m} onChange={(e) => set({ m: Math.min(59, Number(e.target.value)) })} aria-label="Minutes" /></div></TableCell>
      <TableCell className="text-muted-foreground">{hm(scaled(toHours(r.h, r.m), fs))}</TableCell>
      <TableCell className="text-muted-foreground">{hm(scaled(toHours(r.h, r.m), fb))}</TableCell>
      <TableCell><Input className="h-8 min-w-32" value={r.notes} onChange={(e) => set({ notes: e.target.value })} aria-label="Notes" /></TableCell>
      <TableCell><div className="flex gap-1">
        <Button size="icon" className="size-8" onClick={save} aria-label="Save row"><Check className="size-4" /></Button>
        <Button size="icon" variant="ghost" className="size-8" onClick={() => setEdit(null)} aria-label="Cancel"><X className="size-4" /></Button></div></TableCell>
    </>
  );

  return (
    <div>
      <PageHeader title="Task Master" subtitle="Standard time for every task, used for day plans, free time and allocation"
        actions={isPartner && <div className="flex gap-2">
          {items.length > 0 && teams.length > 0 && <ImportExcel title="Import standard times" parse={(b) => planStandards(readSheet(b, "Task Standard Times", 7), items, stds, teams)} save={saveImport} />}
          <Button onClick={() => setEdit(blank())} disabled={!!edit}><Plus className="mr-1 size-4" /> Add task</Button></div>} />
      <div className="mb-3 grid gap-2 sm:grid-cols-[minmax(0,1fr)_12rem_12rem]">
        <Input placeholder="Search code, task or form" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select value={team} onValueChange={setTeam}><SelectTrigger aria-label="Team filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All teams</SelectItem>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select>
        <Select value={type} onValueChange={setType}><SelectTrigger aria-label="Type filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All types</SelectItem><SelectItem value="compliance">Compliance</SelectItem><SelectItem value="adhoc">Ad-hoc</SelectItem></SelectContent></Select>
      </div>
      <Card className="p-0">
        <div className="max-h-[70vh] overflow-auto">
          <Table>
            <TableHeader className="sticky top-0 z-10 bg-muted">
              <TableRow>{["Code", "Task", "Form", "Team", "Frequency", "Type", "Standard time (Medium)", "Small", "Big", "Notes", "Active"].map((h) => <TableHead key={h} className="whitespace-nowrap text-xs uppercase text-slate-ink">{h}</TableHead>)}{isPartner && <TableHead />}</TableRow>
            </TableHeader>
            <TableBody>
              {edit?.id === "new" && <TableRow>{editCells(edit)}</TableRow>}
              {shown.map((r) => (
                <TableRow key={r.kind + r.id} className={r.active ? "" : "opacity-50"}>
                  {ed(r) && edit ? editCells(edit) : <>
                    <TableCell className="font-mono text-xs">{r.code || "—"}</TableCell>
                    <TableCell className="font-medium">{r.name}</TableCell>
                    <TableCell>{r.form || "—"}</TableCell>
                    <TableCell>{teamName(r.team_id)}</TableCell>
                    <TableCell className="capitalize">{r.frequency.replace(/_/g, " ").toLowerCase()}</TableCell>
                    <TableCell><span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-semibold text-slate-ink">{r.kind === "compliance" ? "Compliance" : "Ad-hoc"}</span></TableCell>
                    <TableCell className="font-semibold">{hm(r.hours)}</TableCell>
                    <TableCell>{hm(scaled(r.hours, fs))}</TableCell>
                    <TableCell>{hm(scaled(r.hours, fb))}</TableCell>
                    <TableCell className="max-w-48 truncate text-muted-foreground">{r.notes || "—"}</TableCell>
                    <TableCell>{isPartner ? <Switch checked={r.active} onCheckedChange={(v) => toggle(r, v)} aria-label={r.active ? "Deactivate" : "Activate"} /> : r.active ? "Yes" : "No"}</TableCell>
                    {isPartner && <TableCell><Button size="icon" variant="ghost" className="size-8" disabled={!!edit} onClick={() => setEdit({ ...r, ...split(r.hours) })} aria-label={`Edit ${r.name}`}><Pencil className="size-4" /></Button></TableCell>}
                  </>}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Card>
      <p className="mt-2 text-xs text-muted-foreground">{shown.length} of {rows.length} tasks · Small/Big = standard × size factor (Settings), nearest 5 min
        {last?.updated_at && <> · Last updated by {nameOf(last.updated_by)} on {fmtDateTime(last.updated_at)}</>}</p>
    </div>
  );
}
