import { backend } from './client';
import type { ReportResult, ReportSnapshot } from './types';

export const runReport = (code: string, params: Record<string, unknown>) => backend.rpc<ReportResult>('report_run', { p_report_code: code, p_params: params });
export const freezeReport = (code: string, params: Record<string, unknown>) => backend.rpc<number>('report_freeze', { p_report_code: code, p_params: params });
export async function listSnapshots(code?: string) {
  return (
    await backend.list<ReportSnapshot>('report_snapshot', {
      filters: code ? [{ col: 'report_code', op: 'eq', value: code }] : [],
      order: [{ col: 'created_at', asc: false }],
      range: [0, 199],
    })
  ).rows;
}
