import { useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, KeyRound, Plus, Pencil } from 'lucide-react';
import { z } from 'zod';
import { createLogin, listAudit, listUsers, resetPassword, setPlantUnit, upsertUser, type TempPasswordResult, type UserInput } from '@/api/admin';
import { listPlants } from '@/api/reference';
import type { Plant } from '@/api/types';
import { ROLES, type AppUser, type AuditLog, type Role } from '@/api/types';
import { Button, Card, Checkbox, DataTable, Field, Input, Modal, PageHeader, Pager, Pill, Select, StatusPill, Tabs, type ColumnDef, useToast } from '@/components/ui';
import { useUrlState } from '@/lib/useUrlState';
import { formatDateTime } from '@/lib/format';

export default function AdminPage() {
  const [f, set] = useUrlState(['tab'] as const);
  const tab = (f.tab || 'users') as 'users' | 'plants' | 'audit';
  return (
    <div>
      <PageHeader title="Administration" sub="Users, roles, scope and the audit trail." />
      <Tabs value={tab} onChange={(t) => set({ tab: t === 'users' ? null : t })} tabs={[{ value: 'users', label: 'Users' }, { value: 'plants', label: 'Plants & units' }, { value: 'audit', label: 'Audit log' }]} />
      <div className="mt-3">{tab === 'users' ? <Users /> : tab === 'plants' ? <PlantsUnits /> : <Audit />}</div>
    </div>
  );
}

function Users() {
  const q = useQuery({ queryKey: ['users'], queryFn: listUsers });
  const [edit, setEdit] = useState<Partial<AppUser> | null>(null);
  const [temp, setTemp] = useState<TempPasswordResult | null>(null);
  const { error } = useToast();
  const reset = useMutation({ mutationFn: resetPassword, onSuccess: setTemp, onError: error });
  const cols: ColumnDef<AppUser>[] = [
    { header: 'Email', accessorKey: 'email' },
    { header: 'Name', accessorKey: 'full_name' },
    { header: 'Role', accessorKey: 'role', cell: ({ getValue }) => <Pill tone="blue">{getValue<string>()}</Pill> },
    { header: 'Companies', accessorKey: 'company_codes', cell: ({ getValue }) => (getValue<string[] | null>() ?? []).join(', ') || <span className="text-slate-400">all</span> },
    { header: 'Purch. groups', accessorKey: 'purch_groups', cell: ({ getValue }) => (getValue<string[] | null>() ?? []).join(', ') || <span className="text-slate-400">—</span> },
    { header: 'Units', accessorKey: 'units', cell: ({ getValue }) => (getValue<string[] | null>() ?? []).join(', ') || <span className="text-slate-400">—</span> },
    { header: 'Plants', accessorKey: 'plants', cell: ({ row: { original: u } }) => (u.plants ?? []).join(', ') || <span className="text-slate-400">{u.units?.length ? '—' : 'all'}</span> },
    { header: 'Active', accessorKey: 'active', cell: ({ getValue }) => (getValue<boolean>() ? <Pill tone="green">Active</Pill> : <Pill tone="amber-outline">Awaiting activation</Pill>) },
    {
      id: 'e',
      header: '',
      cell: ({ row: { original: u } }) => (
        <div className="flex justify-end gap-1">
          <Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEdit(u)}>Edit</Button>
          <Button size="sm" variant="ghost" icon={<KeyRound className="h-3.5 w-3.5" />} loading={reset.isPending && reset.variables === u.email} onClick={() => reset.mutate(u.email)}>Reset password</Button>
        </div>
      ),
    },
  ];
  return (
    <Card title="Users" actions={<Button size="sm" variant="primary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setEdit({ role: 'VIEWER', active: true })}>Add user</Button>} bodyClass="p-0">
      <DataTable data={q.data} columns={cols} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} rowClass={(u) => (u.active ? '' : 'bg-amber-50/50 dark:bg-amber-500/5')} />
      {edit && <UserModal user={edit} onClose={() => setEdit(null)} onTemp={setTemp} />}
      {temp && <TempPasswordModal r={temp} onClose={() => setTemp(null)} />}
    </Card>
  );
}

const userSchema = z.object({
  email: z.string().email('Valid email required'),
  full_name: z.string().min(1, 'Required'),
  role: z.enum(['ADMIN', 'APPROVER', 'AP', 'MDM', 'PLANT', 'VIEWER']),
  company_codes: z.array(z.string()).nullable(),
  plants: z.array(z.string()).nullable(),
  units: z.array(z.string()).nullable(),
  purch_groups: z.array(z.string()).nullable(),
  active: z.boolean(),
});
const toList = (s: string) => {
  const l = s.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);
  return l.length ? l : null;
};

function TempPasswordModal({ r, onClose }: { r: TempPasswordResult; onClose: () => void }) {
  const { toast } = useToast();
  return (
    <Modal open onClose={onClose} title="Temporary password" footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
      <p className="text-sm">Give this to <b>{r.email}</b> in person or by phone. They must choose their own password at first sign-in. It is shown only once.</p>
      <div className="mt-3 flex items-center gap-2">
        <code className="flex-1 select-all rounded bg-slate-100 px-3 py-2 text-base tracking-wider dark:bg-slate-800">{r.temp_password}</code>
        <Button
          size="sm"
          icon={<Copy className="h-3.5 w-3.5" />}
          onClick={() => {
            navigator.clipboard.writeText(r.temp_password).then(() => toast('Copied'), () => toast('Select the text and copy it'));
          }}
        >
          Copy
        </Button>
      </div>
    </Modal>
  );
}

function UserModal({ user, onClose, onTemp }: { user: Partial<AppUser>; onClose: () => void; onTemp: (r: TempPasswordResult) => void }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [v, setV] = useState({
    email: user.email ?? '',
    full_name: user.full_name ?? '',
    role: (user.role ?? 'VIEWER') as Role,
    companies: (user.company_codes ?? []).join(', '),
    plants: (user.plants ?? []).join(', '),
    units: (user.units ?? []).join(', '),
    pgroups: (user.purch_groups ?? []).join(', '),
    active: user.active ?? true,
  });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const isNew = !user.id;
  const m = useMutation({
    // new users get a sign-in account with a temporary password; existing users just get their profile updated
    mutationFn: async (d: UserInput) => (isNew ? createLogin(d) : (await upsertUser(d), null)),
    onSuccess: (r) => {
      toast(isNew ? 'User created' : 'User saved');
      void qc.invalidateQueries({ queryKey: ['users'] });
      onClose();
      if (r) onTemp(r);
    },
    onError: error,
  });
  const submit = () => {
    const r = userSchema.safeParse({ email: v.email.trim(), full_name: v.full_name.trim(), role: v.role, company_codes: toList(v.companies), plants: toList(v.plants), units: toList(v.units.toUpperCase()), purch_groups: toList(v.pgroups.toUpperCase()), active: v.active });
    if (!r.success) {
      setErrs(Object.fromEntries(r.error.issues.map((i) => [String(i.path[0]), i.message])));
      return;
    }
    m.mutate(r.data);
  };
  return (
    <Modal open onClose={onClose} title={user.id ? 'Edit user' : 'Add user'} footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={submit}>Save</Button></>}>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Email" error={errs.email} className="col-span-2"><Input type="email" value={v.email} disabled={!!user.id} onChange={(e) => setV({ ...v, email: e.target.value })} /></Field>
        <Field label="Full name" error={errs.full_name}><Input value={v.full_name} onChange={(e) => setV({ ...v, full_name: e.target.value })} /></Field>
        <Field label="Role"><Select value={v.role} onChange={(e) => setV({ ...v, role: e.target.value as Role })} options={ROLES} /></Field>
        <Field label="Company codes" hint="comma separated; blank = all"><Input value={v.companies} onChange={(e) => setV({ ...v, companies: e.target.value })} /></Field>
        <Field label="Units" hint="e.g. SCL-GGU, SCL-SGU (see Plants & units)"><Input value={v.units} onChange={(e) => setV({ ...v, units: e.target.value })} list="unit-options" /></Field>
        <Field label="Extra plants" hint="comma separated; blank units and plants = all"><Input value={v.plants} onChange={(e) => setV({ ...v, plants: e.target.value })} /></Field>
        <Field label="Purchasing groups (buyer)" hint="SAP EKGRP, comma separated - this user owns overdue items of these groups" className="col-span-2"><Input value={v.pgroups} onChange={(e) => setV({ ...v, pgroups: e.target.value })} /></Field>
        <UnitOptions />
        <div className="col-span-2"><Checkbox label="Active" checked={v.active} onChange={(a) => setV({ ...v, active: a })} /></div>
      </div>
    </Modal>
  );
}

function UnitOptions() {
  const q = useQuery({ queryKey: ['plants'], queryFn: listPlants, staleTime: 60_000 });
  const units = [...new Set((q.data ?? []).map((p) => p.unit).filter(Boolean) as string[])].sort();
  return <datalist id="unit-options">{units.map((u) => <option key={u} value={u} />)}</datalist>;
}

function PlantsUnits() {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const q = useQuery({ queryKey: ['plants'], queryFn: listPlants });
  const [company, setCompany] = useState('');
  const [unitFilter, setUnitFilter] = useState('');
  const [text, setText] = useState('');
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState('');
  const all = q.data ?? [];
  const units = [...new Set(all.map((p) => p.unit).filter(Boolean) as string[])].sort();
  const companies = [...new Set(all.map((p) => p.company_code))].sort();
  const rows = all.filter((p) =>
    (!company || p.company_code === company) &&
    (!unitFilter || (unitFilter === '__none' ? !p.unit : p.unit === unitFilter)) &&
    (!text || `${p.plant_code} ${p.name}`.toLowerCase().includes(text.toLowerCase())));
  const summary = units.map((u) => ({ u, n: all.filter((p) => p.unit === u).length }));
  const unassigned = all.filter((p) => !p.unit).length;
  const m = useMutation({
    mutationFn: () => setPlantUnit([...sel], target),
    onSuccess: (n) => {
      toast(`${n} plant(s) moved to ${target.toUpperCase() || 'unassigned'}`);
      setSel(new Set());
      void qc.invalidateQueries({ queryKey: ['plants'] });
    },
    onError: error,
  });
  const toggle = (code: string) => setSel((s) => { const n = new Set(s); if (n.has(code)) n.delete(code); else n.add(code); return n; });
  const cols: ColumnDef<Plant>[] = [
    { id: 'sel', header: () => <input type="checkbox" aria-label="Select all shown" checked={rows.length > 0 && rows.every((r) => sel.has(r.plant_code))} onChange={(e) => setSel(e.target.checked ? new Set(rows.map((r) => r.plant_code)) : new Set())} />,
      cell: ({ row: { original: p } }) => <input type="checkbox" aria-label={`Select ${p.plant_code}`} checked={sel.has(p.plant_code)} onChange={() => toggle(p.plant_code)} /> },
    { header: 'Plant', accessorKey: 'plant_code', cell: ({ getValue }) => <code className="text-xs">{getValue<string>()}</code> },
    { header: 'Name', accessorKey: 'name' },
    { header: 'Company', accessorKey: 'company_code' },
    { header: 'Unit', accessorKey: 'unit', cell: ({ getValue }) => (getValue<string | null>() ? <Pill tone="blue">{getValue<string>()}</Pill> : <Pill tone="amber-outline">Unassigned</Pill>) },
  ];
  return (
    <div className="space-y-3">
      <Card title="Units">
        <p className="mb-2 text-xs text-slate-500">Give a user one or more units instead of listing every plant. Units were first assigned from the SAP plant names; check the unassigned ones.</p>
        <div className="flex flex-wrap gap-2 text-xs">
          {summary.map(({ u, n }) => (
            <button key={u} className="rounded-full border border-slate-200 px-2.5 py-1 hover:border-brand-500 dark:border-slate-700" onClick={() => setUnitFilter(u)}>
              <b>{u}</b> <span className="text-slate-500">{n}</span>
            </button>
          ))}
          <button className="rounded-full border border-amber-300 px-2.5 py-1 text-amber-700 dark:text-amber-300" onClick={() => setUnitFilter('__none')}>
            <b>Unassigned</b> {unassigned}
          </button>
        </div>
      </Card>
      <Card
        title="Plants"
        bodyClass="p-0"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Input className="h-8 w-40" placeholder="Search code or name" value={text} onChange={(e) => setText(e.target.value)} />
            <Select className="h-8 w-32 py-0" value={company} onChange={(e) => setCompany(e.target.value)} placeholder="All companies" options={companies} />
            <Select className="h-8 w-40 py-0" value={unitFilter} onChange={(e) => setUnitFilter(e.target.value)} placeholder="All units" options={[{ value: '__none', label: 'Unassigned' }, ...units.map((u) => ({ value: u, label: u }))]} />
          </div>
        }
      >
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
          <span>{sel.size} selected · move to unit</span>
          <Input className="h-8 w-44" list="unit-options" placeholder="e.g. SCNEL-GHY" value={target} onChange={(e) => setTarget(e.target.value)} />
          <UnitOptions />
          <Button size="sm" variant="primary" disabled={!sel.size} loading={m.isPending} onClick={() => m.mutate()}>Apply</Button>
          <span className="text-slate-500">Leave blank to unassign. New unit names are created as you type them.</span>
        </div>
        <DataTable data={rows} columns={cols} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} />
      </Card>
    </div>
  );
}

const AUDIT_TABLES = ['app_user', 'app_setting', 'rate_master', 'vendor', 'vendor_bp', 'invoice', 'interest_run', 'action_task', 'compliance_event', 'report_snapshot', 'help_article'];
const PAGE = 50;

function Audit() {
  const [table, setTable] = useState('');
  const [page, setPage] = useState(0);
  const [show, setShow] = useState<AuditLog | null>(null);
  const q = useQuery({ queryKey: ['audit', table, page], queryFn: () => listAudit({ table, page, pageSize: PAGE }), placeholderData: keepPreviousData });
  const cols: ColumnDef<AuditLog>[] = [
    { header: 'When', accessorKey: 'changed_at', cell: ({ getValue }) => <span className="whitespace-nowrap text-xs">{formatDateTime(getValue<string>())}</span> },
    { header: 'Table', accessorKey: 'table_name', cell: ({ getValue }) => <code className="text-xs">{getValue<string>()}</code> },
    { header: 'Record', accessorKey: 'record_pk', cell: ({ getValue }) => <span className="text-xs">{getValue<string>()}</span> },
    { header: 'Action', accessorKey: 'action', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'By', accessorKey: 'changed_by', cell: ({ getValue }) => <span className="text-xs">{getValue<string>()}</span> },
    { id: 'diff', header: 'Change', cell: ({ row: { original: a } }) => <button className="max-w-xs truncate text-left text-xs text-brand-600 hover:underline" onClick={() => setShow(a)}>{summarize(a)}</button> },
  ];
  return (
    <Card title="Audit log" actions={<Select className="h-8 w-48 py-0" value={table} onChange={(e) => { setTable(e.target.value); setPage(0); }} placeholder="All tables" options={AUDIT_TABLES} />} bodyClass="p-0">
      <DataTable data={q.data?.rows} columns={cols} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} />
      <Pager page={page} pageSize={PAGE} count={q.data?.count} onPage={setPage} />
      <Modal open={!!show} onClose={() => setShow(null)} width="max-w-3xl" title={show ? `${show.table_name} · ${show.record_pk ?? ''} · ${show.action}` : ''}>
        {show && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div><div className="label">Old</div><pre className="max-h-[50vh] overflow-auto rounded bg-slate-50 p-2 text-xs dark:bg-slate-800">{JSON.stringify(show.old_data, null, 2)}</pre></div>
            <div><div className="label">New</div><pre className="max-h-[50vh] overflow-auto rounded bg-slate-50 p-2 text-xs dark:bg-slate-800">{JSON.stringify(show.new_data, null, 2)}</pre></div>
          </div>
        )}
      </Modal>
    </Card>
  );
}

function summarize(a: AuditLog): string {
  const o = (a.old_data ?? {}) as Record<string, unknown>;
  const n = (a.new_data ?? {}) as Record<string, unknown>;
  if (typeof o !== 'object' || typeof n !== 'object') return 'view';
  const keys = [...new Set([...Object.keys(o), ...Object.keys(n)])].filter((k) => JSON.stringify(o[k]) !== JSON.stringify(n[k]) && !['updated_at'].includes(k));
  return keys.slice(0, 3).map((k) => `${k}: ${JSON.stringify(o[k]) ?? '∅'} → ${JSON.stringify(n[k]) ?? '∅'}`).join('; ') || 'view';
}
