import { backend } from './client';
import type { Filter } from './backend';
import type { ActionTask, InvoiceTimeline, TaskComment } from './types';

export interface TaskFilters {
  bucket?: string;
  status?: string;
  escalated?: boolean;
  plant?: string;
  search?: string;
  purchGroups?: string[];
}
export async function listTasks(f: TaskFilters) {
  const filters: Filter[] = [];
  if (f.bucket) filters.push({ col: 'bucket', op: 'eq', value: f.bucket });
  if (f.status === 'ACTIVE') filters.push({ col: 'status', op: 'in', value: ['OPEN', 'IN_PROGRESS'] });
  else if (f.status) filters.push({ col: 'status', op: 'eq', value: f.status });
  if (f.escalated) filters.push({ col: 'escalation_level', op: 'gte', value: 1 });
  if (f.plant) filters.push({ col: 'plant', op: 'eq', value: f.plant });
  if (f.purchGroups) filters.push({ col: 'purch_group', op: 'in', value: f.purchGroups.length ? f.purchGroups : ['-none-'] });
  return (
    await backend.list<ActionTask>('action_task_v', {
      filters,
      search: f.search ? { cols: ['vendor_name', 'title', 'udyam_no'], text: f.search } : undefined,
      order: [{ col: 'escalation_level', asc: false }, { col: 'days_overdue', asc: false }, { col: 'due_by', asc: true }],
      range: [0, 999],
    })
  ).rows;
}
export async function listComments(taskId: number) {
  return (await backend.list<TaskComment>('task_comment', { filters: [{ col: 'task_id', op: 'eq', value: taskId }], order: [{ col: 'created_at' }] })).rows;
}
export interface TaskPatch {
  status?: string | null;
  reason_code?: string | null;
  owner_group?: string | null;
  comment?: string | null;
}
export const updateTask = (id: number, p: TaskPatch) =>
  backend.rpc<void>('task_update', {
    p_task_id: id,
    p_status: p.status ?? null,
    p_reason_code: p.reason_code ?? null,
    p_owner_group: p.owner_group ?? null,
    p_comment: p.comment ?? null,
  });
export const invoiceTimeline = (invoiceId: number) => backend.rpc<InvoiceTimeline>('invoice_timeline', { p_invoice_id: invoiceId });
