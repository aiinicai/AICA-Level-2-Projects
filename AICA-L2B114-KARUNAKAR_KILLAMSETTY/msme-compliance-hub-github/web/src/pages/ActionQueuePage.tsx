import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Download, RefreshCw, MessageSquare, ExternalLink } from 'lucide-react';
import type { RowSelectionState } from '@tanstack/react-table';
import { invoiceTimeline, listComments, listTasks, updateTask } from '@/api/tasks';
import { refreshAll } from '@/api/dashboard';
import type { ActionTask } from '@/api/types';
import { Button, Card, Chip, DataTable, Drawer, Input, PageHeader, Pill, Select, Spinner, StatusPill, Textarea, ErrorBox, KV, type ColumnDef, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { useReasonCodes } from '@/lib/useRefData';
import { useUrlState } from '@/lib/useUrlState';
import { useDebounce } from '@/lib/useDebounce';
import { formatDate, formatDateTime, formatINR } from '@/lib/format';
import { exportToExcel } from '@/lib/excel';

export function RefreshButton() {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const m = useMutation({
    mutationFn: () => refreshAll(),
    onSuccess: (r) => {
      toast(`Refreshed: ${r?.vendors ?? 0} vendors, ${r?.invoices ?? 0} invoices, ${r?.tasks_opened ?? 0} tasks opened, ${r?.tasks_closed ?? 0} closed, ${r?.notifications ?? 0} notifications`);
      void qc.invalidateQueries();
    },
    onError: error,
  });
  return (
    <Button icon={<RefreshCw className="h-4 w-4" />} loading={m.isPending} onClick={() => m.mutate()} title="Recompute statuses, tasks and notifications (refresh_all)">
      Run refresh now
    </Button>
  );
}

const ESC_LABEL = ['—', 'AP', 'Plant head', 'CFO'];

export default function ActionQueuePage() {
  const [f, set] = useUrlState(['bucket', 'status', 'esc', 'q', 'mine'] as const);
  const status = f.status || 'ACTIVE';
  const search = useDebounce(f.q, 300);
  const { can, me } = useAuth();
  const myGroups = useMemo(() => (me?.purch_groups ?? []).map((g) => g.toUpperCase()), [me]);
  const reasons = useReasonCodes();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [selected, setSelected] = useState<RowSelectionState>({});
  const [openTask, setOpenTask] = useState<ActionTask | null>(null);
  const [bulkReason, setBulkReason] = useState('');

  const q = useQuery({ queryKey: ['tasks', status, search], queryFn: () => listTasks({ status: status === 'ALL' ? undefined : status, search }) });
  const all = q.data ?? [];
  const isMine = (t: ActionTask) => !!t.purch_group && myGroups.includes(t.purch_group.toUpperCase());
  const rows = useMemo(() => all.filter((t) => (!f.bucket || t.bucket === f.bucket) && (!f.esc || t.escalation_level >= 1) && (!f.mine || isMine(t))), [all, f.bucket, f.esc, f.mine, myGroups]);
  const counts = useMemo(
    () => ({
      all: all.length,
      OVERDUE: all.filter((t) => t.bucket === 'OVERDUE').length,
      DUE_SOON: all.filter((t) => t.bucket === 'DUE_SOON').length,
      DATA: all.filter((t) => t.bucket === 'DATA').length,
      esc: all.filter((t) => t.escalation_level >= 1).length,
      mine: all.filter((t) => isMine(t)).length,
    }),
    [all, myGroups],
  );
  const selIds = Object.keys(selected).filter((k) => selected[k]).map(Number);

  const bulk = useMutation({
    mutationFn: async (patch: { status?: string; reason_code?: string }) => {
      for (const id of selIds) await updateTask(id, patch);
    },
    onSuccess: () => {
      toast(`Updated ${selIds.length} item(s)`);
      setSelected({});
      void qc.invalidateQueries({ queryKey: ['tasks'] });
    },
    onError: error,
  });

  const columns: ColumnDef<ActionTask>[] = [
    {
      header: 'Vendor',
      accessorKey: 'vendor_name',
      cell: ({ row: { original: t } }) => (
        <div className="min-w-[12rem]">
          <div className="font-medium">{t.vendor_name ?? '—'}</div>
          <div className="text-2xs text-slate-500">{t.udyam_no}</div>
        </div>
      ),
    },
    { header: 'Item', accessorKey: 'title', cell: ({ getValue }) => <span className="line-clamp-2 min-w-[12rem]">{getValue<string>()}</span> },
    { header: 'Bucket', accessorKey: 'bucket', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'Due by', accessorKey: 'due_by', cell: ({ getValue }) => <span className="num whitespace-nowrap">{formatDate(getValue<string>())}</span> },
    { header: 'Amount ₹', accessorKey: 'amount', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Days', accessorKey: 'days_overdue', meta: { align: 'right' }, cell: ({ getValue }) => { const d = getValue<number | null>(); return d ? <span className="font-semibold text-red-600">{d}</span> : '—'; } },
    { header: 'Esc.', accessorKey: 'escalation_level', cell: ({ getValue }) => { const l = getValue<number>(); return l > 0 ? <Pill tone={l >= 2 ? 'red' : 'amber'}>L{l} {ESC_LABEL[l]}</Pill> : <span className="text-slate-400">—</span>; } },
    { header: 'Purch. grp', accessorKey: 'purch_group', cell: ({ row: { original: t } }) => <span className="whitespace-nowrap text-xs">{t.purch_group ? `${t.purch_org ?? ''}/${t.purch_group}` : '—'}</span> },
    { header: 'Owner', accessorKey: 'owner_group', cell: ({ getValue }) => <span className="whitespace-nowrap text-xs">{getValue<string>() ?? '—'}</span> },
    { header: 'Reason', accessorKey: 'reason_code', cell: ({ getValue }) => <span className="text-xs">{getValue<string>() ?? '—'}</span> },
    { header: 'Status', accessorKey: 'status', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { id: 'cc', header: '', cell: ({ row: { original: t } }) => (t.comment_count ? <span className="inline-flex items-center gap-0.5 text-2xs text-slate-500"><MessageSquare className="h-3 w-3" />{t.comment_count}</span> : null) },
  ];

  return (
    <div>
      <PageHeader
        title={<span className="inline-flex items-center gap-2">Action queue <HelpLink helpKey="action.queue" /></span>}
        sub="Items due soon, overdue and data issues within your scope."
        actions={
          <>
            <Input className="w-56" placeholder="Search vendor / item…" value={f.q} onChange={(e) => set({ q: e.target.value })} />
            <Button
              icon={<Download className="h-4 w-4" />}
              onClick={() =>
                exportToExcel(
                  'action_queue',
                  ['id', 'vendor_name', 'udyam_no', 'title', 'bucket', 'company_code', 'plant', 'due_by', 'amount', 'days_overdue', 'escalation_level', 'owner_group', 'reason_code', 'status'].map((k) => ({ key: k, label: k, type: k === 'amount' ? 'amount' : undefined })),
                  rows as unknown as Record<string, unknown>[],
                )
              }
            >
              Export
            </Button>
            {can('refresh') && <RefreshButton />}
          </>
        }
      />
      <div className="mb-2 flex flex-wrap items-center gap-1.5">
        <Chip active={!f.bucket && !f.esc} onClick={() => set({ bucket: null, esc: null })} count={counts.all}>All</Chip>
        <Chip active={f.bucket === 'OVERDUE'} onClick={() => set({ bucket: 'OVERDUE' })} count={counts.OVERDUE}>Overdue</Chip>
        <Chip active={f.bucket === 'DUE_SOON'} onClick={() => set({ bucket: 'DUE_SOON' })} count={counts.DUE_SOON}>Due soon</Chip>
        <Chip active={f.bucket === 'DATA'} onClick={() => set({ bucket: 'DATA' })} count={counts.DATA}>Data</Chip>
        <Chip active={!!f.esc} onClick={() => set({ esc: f.esc ? null : '1' })} count={counts.esc}>Escalated</Chip>
        {myGroups.length > 0 && (
          <Chip active={!!f.mine} onClick={() => set({ mine: f.mine ? null : '1' })} count={counts.mine}>
            My items ({myGroups.join(', ')})
          </Chip>
        )}
        <span className="mx-1 h-5 w-px bg-slate-300 dark:bg-slate-700" />
        {[
          ['ACTIVE', 'Open + in progress'],
          ['OPEN', 'Open'],
          ['IN_PROGRESS', 'In progress'],
          ['CLOSED', 'Closed'],
          ['ALL', 'All statuses'],
        ].map(([v, l]) => (
          <Chip key={v} active={status === v} onClick={() => set({ status: v === 'ACTIVE' ? null : v })}>
            {l}
          </Chip>
        ))}
      </div>
      {selIds.length > 0 && can('taskUpdate') && (
        <div className="mb-2 flex flex-wrap items-center gap-2 rounded-md border border-brand-100 bg-brand-50 px-3 py-1.5 text-sm dark:border-brand-600/30 dark:bg-brand-600/10">
          <b>{selIds.length}</b> selected
          <Button size="sm" loading={bulk.isPending} onClick={() => bulk.mutate({ status: 'IN_PROGRESS' })}>Mark in progress</Button>
          <Button size="sm" loading={bulk.isPending} onClick={() => bulk.mutate({ status: 'CLOSED' })}>Close</Button>
          <Select className="h-7 w-48 py-0 text-xs" value={bulkReason} onChange={(e) => setBulkReason(e.target.value)} placeholder="— reason code —" options={(reasons.data ?? []).map((r) => ({ value: r.code, label: `${r.code} · ${r.description}` }))} />
          <Button size="sm" disabled={!bulkReason} loading={bulk.isPending} onClick={() => bulk.mutate({ reason_code: bulkReason })}>Set reason</Button>
          <button className="ml-auto text-xs underline" onClick={() => setSelected({})}>Clear</button>
        </div>
      )}
      <Card bodyClass="p-0">
        <DataTable
          data={rows}
          columns={columns}
          loading={q.isLoading}
          error={q.error}
          onRetry={() => q.refetch()}
          selectable={can('taskUpdate')}
          getRowId={(t) => String(t.id)}
          rowSelection={selected}
          onRowSelectionChange={setSelected}
          onRowClick={setOpenTask}
          empty="No items in this view."
          rowClass={(t) => (t.escalation_level >= 2 ? 'border-l-2 border-l-red-500' : '')}
        />
      </Card>
      {openTask && <TaskDrawer task={openTask} onClose={() => setOpenTask(null)} />}
    </div>
  );
}

function TaskDrawer({ task, onClose }: { task: ActionTask; onClose: () => void }) {
  const { can } = useAuth();
  const reasons = useReasonCodes();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [comment, setComment] = useState('');
  const [reason, setReason] = useState(task.reason_code ?? '');
  const [owner, setOwner] = useState(task.owner_group ?? '');
  const [status, setStatus] = useState(task.status);
  const tl = useQuery({ queryKey: ['timeline', task.invoice_id], enabled: !!task.invoice_id, queryFn: () => invoiceTimeline(task.invoice_id!) });
  const cm = useQuery({ queryKey: ['comments', task.id], queryFn: () => listComments(task.id) });
  const upd = useMutation({
    mutationFn: (p: Parameters<typeof updateTask>[1]) => updateTask(task.id, p),
    onSuccess: () => {
      toast('Saved');
      setComment('');
      void qc.invalidateQueries({ queryKey: ['tasks'] });
      void qc.invalidateQueries({ queryKey: ['comments', task.id] });
    },
    onError: error,
  });
  const editable = can('taskUpdate');

  return (
    <Drawer
      open
      onClose={onClose}
      width="max-w-2xl"
      title={
        <div>
          <div className="flex items-center gap-2">
            <StatusPill value={task.bucket} /> <span className="truncate">{task.title}</span>
          </div>
          <div className="mt-0.5 text-xs font-normal text-slate-500">
            {task.udyam_no ? <Link className="hover:underline" to={`/vendors/${encodeURIComponent(task.udyam_no)}`}>{task.vendor_name}</Link> : task.vendor_name} · Task #{task.id}
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <KV
          items={[
            ['Amount', formatINR(task.amount)],
            ['Days overdue', task.days_overdue ?? '—'],
            ['Due by', formatDate(task.due_by)],
            ['Escalation', task.escalation_level ? `L${task.escalation_level} ${ESC_LABEL[task.escalation_level]}` : '—'],
            ['Plant', task.plant ?? '—'],
            ['Created', formatDateTime(task.created_at)],
          ]}
        />

        {editable && (
          <Card title="Update" bodyClass="p-3 space-y-2">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <label>
                <span className="label">Status</span>
                <Select value={status} onChange={(e) => setStatus(e.target.value as ActionTask['status'])} options={['OPEN', 'IN_PROGRESS', 'CLOSED']} />
              </label>
              <label>
                <span className="label">Reason code</span>
                <Select value={reason} onChange={(e) => setReason(e.target.value)} placeholder="— select —" options={(reasons.data ?? []).map((r) => ({ value: r.code, label: r.description }))} />
              </label>
              <label>
                <span className="label">Owner group</span>
                <Input value={owner} onChange={(e) => setOwner(e.target.value)} />
              </label>
            </div>
            <Textarea rows={2} placeholder="Add a comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
            <div className="flex justify-end">
              <Button
                variant="primary"
                loading={upd.isPending}
                onClick={() =>
                  upd.mutate({
                    status: status !== task.status ? status : null,
                    reason_code: reason !== (task.reason_code ?? '') ? reason : null,
                    owner_group: owner !== (task.owner_group ?? '') ? owner : null,
                    comment: comment.trim() || null,
                  })
                }
              >
                Save
              </Button>
            </div>
          </Card>
        )}

        {task.invoice_id && (
          <Card
            title={<span className="inline-flex items-center gap-1">Timeline <HelpLink helpKey="action.queue.interest" /></span>}
            actions={<Link to={`/invoices/${task.invoice_id}`} className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline">Invoice <ExternalLink className="h-3 w-3" /></Link>}
          >
            {tl.isLoading && <Spinner />}
            {tl.error && <ErrorBox error={tl.error} />}
            {tl.data && <Timeline events={tl.data.events} interest={tl.data.interest_to_date} />}
          </Card>
        )}

        <Card title={`Comments (${cm.data?.length ?? 0})`}>
          {cm.isLoading && <Spinner />}
          <ul className="space-y-2">
            {cm.data?.map((c) => (
              <li key={c.id} className="rounded-md bg-slate-50 p-2 text-sm dark:bg-slate-800/60">
                <div className="mb-0.5 text-2xs text-slate-500">
                  <b>{c.user_name ?? 'User'}</b> · {formatDateTime(c.created_at)}
                </div>
                <div className="whitespace-pre-wrap">{c.body}</div>
              </li>
            ))}
            {cm.data?.length === 0 && <li className="text-xs text-slate-500">No comments yet.</li>}
          </ul>
        </Card>
      </div>
    </Drawer>
  );
}

export function Timeline({ events, interest }: { events: { date: string | null; event: string; detail: string | null }[]; interest?: number | null }) {
  return (
    <div>
      <ol className="relative ml-2 border-l border-slate-200 dark:border-slate-700">
        {events.map((e, i) => (
          <li key={i} className="mb-2 ml-3">
            <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-brand-600 dark:border-slate-900" />
            <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
              <span className="num w-24 shrink-0 text-xs text-slate-500">{formatDate(e.date)}</span>
              <span className="font-medium">{e.event}</span>
              {e.detail && <span className="text-xs text-slate-500">{e.detail}</span>}
            </div>
          </li>
        ))}
      </ol>
      {interest != null && (
        <div className="mt-2 text-sm">
          Interest to date: <b className="num">{formatINR(interest)}</b>
        </div>
      )}
    </div>
  );
}
