import { backend } from './client';
import type { AppSetting, RateMaster } from './types';

export async function listRates() {
  return (await backend.list<RateMaster>('rate_master_v', { order: [{ col: 'effective_from', asc: false }] })).rows;
}
export const saveRate = (a: { effective_from: string; repo_rate: number; msf_spread: number; bank_rate: number | null; multiplier: number; reference: string | null }) =>
  backend.rpc<number>('save_rate', {
    p_effective_from: a.effective_from,
    p_repo_rate: a.repo_rate,
    p_msf_spread: a.msf_spread,
    p_bank_rate: a.bank_rate,
    p_multiplier: a.multiplier,
    p_reference: a.reference,
  });
export const approveRate = (id: number, approve: boolean, note?: string) => backend.rpc<void>('approve_rate', { p_id: id, p_approve: approve, p_note: note || null });
export async function listSettings() {
  return (await backend.list<AppSetting>('app_setting', { order: [{ col: 'key' }] })).rows;
}
export const updateSetting = (key: string, value: unknown) => backend.rpc<void>('update_setting', { p_key: key, p_value: value });
