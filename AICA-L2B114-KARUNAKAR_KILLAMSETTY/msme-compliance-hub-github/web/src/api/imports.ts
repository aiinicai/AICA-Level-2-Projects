import { backend } from './client';
import type { ImportBatch, ImportError, ImportResult } from './types';

export const importFeed = (feed: string, rows: Record<string, unknown>[], fileName: string) =>
  backend.rpc<ImportResult>('import_feed', { p_feed: feed, p_rows: rows, p_file_name: fileName });
export async function listBatches() {
  return (await backend.list<ImportBatch>('import_batch', { order: [{ col: 'created_at', asc: false }], range: [0, 199] })).rows;
}
export const retryImportErrors = (batchId: number) =>
  backend.rpc<{ batch_id: number; fixed: number; still_failing: number }>('retry_import_errors', { p_batch_id: batchId });
export async function listImportErrors(batchId: number) {
  return (await backend.list<ImportError>('import_error', { filters: [{ col: 'batch_id', op: 'eq', value: batchId }], order: [{ col: 'row_no' }], range: [0, 1999] })).rows;
}
