import { useEffect, useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { Download, Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTeams } from "@/lib/data";
import { fmtDate, inr } from "@/lib/format";
import { LEVELS, TASK_TYPES, useProfiles } from "@/lib/masters";
import { addEmployee } from "@/lib/staff.functions";
import { Card, PageHeader } from "@/components/app/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const Route = createFileRoute("/_app/employees")({
  head: () => ({ meta: [{ title: "Employee Master – RMA MIS" }, { name: "description", content: "All employees, roles, teams and cost." }] }),
  component: Employees,
});

type Role = "partner" | "team_head" | "staff";
type Form = { id?: string; emp_code: string; full_name: string; designation: string; level: string; team_id: string; role: Role; phone: string; email: string;
  date_of_joining: string; monthly_cost: string; status: string; date_of_leaving: string };
const ALL = "all";

function Employees() {
  const { isPartner, isManager, loading, profile } = useAuth();
  const navigate = useNavigate();
  useEffect(() => { if (!loading && !isManager) navigate({ to: "/my-day" }); }, [loading, isManager, navigate]);
  const { data: people = [] } = useProfiles();
  const { data: teams = [] } = useTeams();
  const { data: roles = [] } = useQuery({ queryKey: ["user-roles"], enabled: isPartner, queryFn: async () => (await supabase.from("user_roles").select("user_id, role")).data ?? [] });
  const qc = useQueryClient();
  const add = useServerFn(addEmployee);
  const [q, setQ] = useState(""); const [team, setTeam] = useState(ALL); const [status, setStatus] = useState("active");
  const [f, setF] = useState<Form | null>(null); const [busy, setBusy] = useState(false);
  const teamName = (id: string | null) => teams.find((t) => t.id === id)?.name ?? "—";
  const roleOf = (id: string): Role => { const r = roles.filter((x) => x.user_id === id).map((x) => x.role); return r.includes("partner") ? "partner" : r.includes("team_head") ? "team_head" : "staff"; };
  const visible = people.filter((p) => (isPartner || p.team_id === profile?.team_id));
  const shown = visible.filter((p) => (team === ALL || p.team_id === team) && (status === ALL || p.status === status)
    && (!q || `${p.emp_code ?? ""} ${p.full_name} ${p.email ?? ""} ${p.designation ?? ""}`.toLowerCase().includes(q.toLowerCase())));
  const skills = (s: unknown) => Object.entries((s ?? {}) as Record<string, number>).filter(([, v]) => v >= 4).map(([k]) => TASK_TYPES.find((t) => t.key === k)?.label ?? k).join(", ") || "—";

  function open(p?: (typeof people)[number]) {
    setF(p ? { id: p.id, emp_code: p.emp_code ?? "", full_name: p.full_name, designation: p.designation ?? "", level: p.level ?? "", team_id: p.team_id ?? "", role: roleOf(p.id),
      phone: p.phone ?? "", email: p.email ?? "", date_of_joining: p.date_of_joining ?? "", monthly_cost: String(p.monthly_cost), status: p.status, date_of_leaving: p.date_of_leaving ?? "" }
      : { emp_code: "", full_name: "", designation: "", level: "Executive", team_id: "", role: "staff", phone: "", email: "", date_of_joining: "", monthly_cost: "0", status: "active", date_of_leaving: "" });
  }
  async function save() {
    if (!f) return;
    if (f.status === "left" && !f.date_of_leaving) { toast.error("Enter the leaving date"); return; }
    setBusy(true);
    try {
      if (!f.id) {
        await add({ data: { email: f.email.trim(), full_name: f.full_name.trim(), designation: f.designation, level: f.level, team_id: f.team_id || null,
          monthly_cost: Number(f.monthly_cost) || 0, phone: f.phone || null, emp_code: f.emp_code || null, date_of_joining: f.date_of_joining || null, role: f.role } });
        toast.success(`Invitation sent to ${f.email.trim()}`);
      } else {
        const { error } = await supabase.from("profiles").update({ emp_code: f.emp_code || null, full_name: f.full_name, designation: f.designation, level: f.level, team_id: f.team_id || null,
          phone: f.phone || null, date_of_joining: f.date_of_joining || null, monthly_cost: Number(f.monthly_cost) || 0, is_team_head: f.role === "team_head",
          status: f.status, date_of_leaving: f.status === "left" ? f.date_of_leaving : null }).eq("id", f.id);
        if (error) throw error;
        if (f.role !== roleOf(f.id)) {
          const d = await supabase.from("user_roles").delete().eq("user_id", f.id);
          if (d.error) throw d.error;
          const i = await supabase.from("user_roles").insert({ user_id: f.id, role: f.role });
          if (i.error) throw i.error;
        }
        toast.success("Saved");
      }
      setF(null);
      ["profiles", "user-roles", "directory"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    } catch (e) { toast.error(e instanceof Error ? e.message : "Could not save"); }
    setBusy(false);
  }
  async function exportXlsx() {
    const XLSX = await import("xlsx");
    const ws = XLSX.utils.json_to_sheet(shown.map((p) => ({ "Emp code": p.emp_code, Name: p.full_name, Designation: p.designation, Level: p.level, Team: teamName(p.team_id),
      "Team head": p.is_team_head ? "Yes" : "No", Mobile: p.phone, Email: p.email, "Date of joining": fmtDate(p.date_of_joining), "Monthly cost": Number(p.monthly_cost),
      "Cost rate/hr": Number(p.cost_rate_per_hour), Status: p.status === "left" ? `Left ${fmtDate(p.date_of_leaving)}` : "Active" })));
    const wb = XLSX.utils.book_new(); XLSX.utils.book_append_sheet(wb, ws, "Employees"); XLSX.writeFile(wb, "RMA-employees.xlsx");
  }
  const txt = (k: keyof Form, label: string, type = "text") => (
    <div><Label htmlFor={k}>{label}</Label><Input id={k} type={type} value={String(f?.[k] ?? "")} disabled={k === "email" && !!f?.id} onChange={(e) => f && setF({ ...f, [k]: e.target.value })} /></div>);
  const sel = (k: keyof Form, label: string, opts: { v: string; l: string }[]) => (
    <div><Label>{label}</Label><Select value={String(f?.[k] ?? "")} onValueChange={(v) => f && setF({ ...f, [k]: v })}><SelectTrigger aria-label={label}><SelectValue placeholder="—" /></SelectTrigger>
      <SelectContent>{opts.map((o) => <SelectItem key={o.v} value={o.v}>{o.l}</SelectItem>)}</SelectContent></Select></div>);
  const cols = ["Emp code", "Name", "Designation", "Level", "Team", "Team head", "Mobile", "Email", "Date of joining", ...(isPartner ? ["Monthly cost (₹)", "Cost rate/hr"] : []), "Skills", "Status"];

  if (!isManager) return null;
  return (
    <div>
      <PageHeader title="Employee Master" subtitle={`${shown.length} of ${visible.length} employees`} actions={isPartner && <div className="flex gap-2">
        <Button variant="outline" onClick={exportXlsx}><Download className="mr-1 size-4" /> Export to Excel</Button>
        <Button onClick={() => open()}><Plus className="mr-1 size-4" /> Add employee</Button></div>} />
      <div className="mb-3 grid gap-2 sm:grid-cols-[minmax(0,1fr)_12rem_10rem]">
        <Input placeholder="Search code, name, email" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select value={team} onValueChange={setTeam}><SelectTrigger aria-label="Team filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All teams</SelectItem>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select>
        <Select value={status} onValueChange={setStatus}><SelectTrigger aria-label="Status filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value={ALL}>All</SelectItem><SelectItem value="active">Active</SelectItem><SelectItem value="left">Left</SelectItem></SelectContent></Select>
      </div>
      <Card className="p-0"><div className="max-h-[70vh] overflow-auto"><Table>
        <TableHeader className="sticky top-0 z-10 bg-muted"><TableRow>{cols.map((h) => <TableHead key={h} className="whitespace-nowrap text-xs uppercase text-slate-ink">{h}</TableHead>)}{isPartner && <TableHead />}</TableRow></TableHeader>
        <TableBody>{shown.map((p) => (
          <TableRow key={p.id} className={p.status === "left" ? "opacity-60" : ""}>
            <TableCell className="font-mono text-xs">{p.emp_code ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap font-medium">{p.full_name}</TableCell>
            <TableCell>{p.designation ?? "—"}</TableCell><TableCell>{p.level ?? "—"}</TableCell><TableCell>{teamName(p.team_id)}</TableCell>
            <TableCell>{p.is_team_head ? "Yes" : "No"}</TableCell><TableCell>{p.phone ?? "—"}</TableCell><TableCell>{p.email ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{fmtDate(p.date_of_joining)}</TableCell>
            {isPartner && <><TableCell>{inr(Number(p.monthly_cost))}</TableCell><TableCell>{inr(Number(p.cost_rate_per_hour))}</TableCell></>}
            <TableCell className="max-w-48 truncate text-xs">{skills(p.skills)}</TableCell>
            <TableCell className="whitespace-nowrap">{p.status === "left" ? <span className="text-red-700">Left {fmtDate(p.date_of_leaving)}</span> : <span className="text-emerald-700">Active</span>}</TableCell>
            {isPartner && <TableCell><Button size="icon" variant="ghost" className="size-8" onClick={() => open(p)} aria-label={`Edit ${p.full_name}`}><Pencil className="size-4" /></Button></TableCell>}
          </TableRow>))}
        </TableBody></Table></div></Card>

      <Sheet open={!!f} onOpenChange={(o) => !o && setF(null)}>
        <SheetContent className="overflow-y-auto">
          <SheetHeader><SheetTitle className="text-brand">{f?.id ? "Edit employee" : "Add employee"}</SheetTitle></SheetHeader>
          <div className="grid gap-3 p-4">
            {txt("emp_code", "Emp code")}{txt("full_name", "Name")}{txt("email", "Email", "email")}{txt("phone", "Mobile")}{txt("designation", "Designation")}
            {sel("level", "Level", LEVELS.map((l) => ({ v: l, l })))}
            {sel("team_id", "Team", teams.map((t) => ({ v: t.id, l: t.name })))}
            {sel("role", "Role", [{ v: "staff", l: "Staff" }, { v: "team_head", l: "Team head" }, { v: "partner", l: "Partner" }])}
            {txt("date_of_joining", "Date of joining", "date")}{txt("monthly_cost", "Monthly cost (₹)", "number")}
            {f?.id && sel("status", "Status", [{ v: "active", l: "Active" }, { v: "left", l: "Left" }])}
            {f?.status === "left" && txt("date_of_leaving", "Leaving date", "date")}
            <p className="text-xs text-muted-foreground">Cost rate/hr is worked out from monthly cost automatically.</p>
            <Button onClick={save} disabled={busy || !f?.full_name.trim() || !f?.email.trim()}>{f?.id ? "Save" : "Create employee & send invite"}</Button>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
