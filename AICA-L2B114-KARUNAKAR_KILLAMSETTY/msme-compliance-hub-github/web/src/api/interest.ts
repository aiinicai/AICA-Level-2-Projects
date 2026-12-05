import { backend } from './client';
import type { InterestCalc, InterestRun, InterestRunItem, RunType } from './types';

export async function listRuns() {
  return (await backend.list<InterestRun>('interest_run', { order: [{ col: 'created_at', asc: false }], range: [0, 199] })).rows;
}
export async function getRun(id: number) {
  const { rows } = await backend.list<InterestRun>('interest_run', { filters: [{ col: 'id', op: 'eq', value: id }] });
  return rows[0] ?? null;
}
export async function listRunItems(id: number) {
  return (await backend.list<InterestRunItem>('interest_run_item_v', { filters: [{ col: 'run_id', op: 'eq', value: id }], order: [{ col: 'interest_cumulative', asc: false }], range: [0, 9999] })).rows;
}
export const createRun = (a: { run_type: RunType; company_code: string; period_from: string; period_to: string }) =>
  backend.rpc<number>('create_interest_run', { p_run_type: a.run_type, p_company_code: a.company_code, p_period_from: a.period_from, p_period_to: a.period_to });
export const submitRun = (id: number) => backend.rpc<void>('submit_interest_run', { p_run_id: id });
export const decideRun = (id: number, approve: boolean, note?: string) =>
  backend.rpc<void>('decide_interest_run', { p_run_id: id, p_approve: approve, p_note: note || null });
export const calcWhatIf = (a: { principal: number; appointed_day: string; end_date: string; payments: { date: string; amount: number }[] }) =>
  backend.rpc<InterestCalc>('calc_interest_whatif', { p_principal: a.principal, p_appointed_day: a.appointed_day, p_end_date: a.end_date, p_payments: a.payments });
