import { backend } from './client';
import type { ComplianceEvent, EventStatus } from './types';

export async function listEvents() {
  return (await backend.list<ComplianceEvent>('compliance_event', { order: [{ col: 'due_date' }] })).rows;
}
export const updateEvent = (id: number, status: EventStatus, notes?: string | null, evidencePath?: string | null) =>
  backend.rpc<void>('calendar_update', { p_id: id, p_status: status, p_notes: notes ?? null, p_evidence_path: evidencePath ?? null });
