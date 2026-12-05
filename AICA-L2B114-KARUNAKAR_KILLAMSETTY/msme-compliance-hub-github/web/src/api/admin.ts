import { backend } from './client';
import type { AppUser, AuditLog, Paged, Role } from './types';

export async function listUsers() {
  return (await backend.list<AppUser>('app_user', { order: [{ col: 'email' }] })).rows;
}
export type UserInput = { email: string; full_name: string; role: Role; company_codes: string[] | null; plants: string[] | null; units: string[] | null; purch_groups: string[] | null; active: boolean };
export const upsertUser = (u: UserInput) =>
  backend.rpc<string>('user_upsert', {
    p_email: u.email,
    p_full_name: u.full_name,
    p_role: u.role,
    p_company_codes: u.company_codes,
    p_plants: u.plants,
    p_active: u.active,
    p_units: u.units,
    p_purch_groups: u.purch_groups,
  });
export interface TempPasswordResult { ok: boolean; email: string; temp_password: string }
/** Creates the sign-in account with a temporary password (Edge Function admin-users, ADMIN only). */
export const createLogin = (u: UserInput) =>
  backend.callFunction<TempPasswordResult>('admin-users', { action: 'create', ...u });
export const resetPassword = (email: string) => backend.callFunction<TempPasswordResult>('admin-users', { action: 'reset_password', email });

/** ADMIN: move plants into a unit (blank unit = unassigned). */
export const setPlantUnit = (plantCodes: string[], unit: string) => backend.rpc<number>('plant_set_unit', { p_plant_codes: plantCodes, p_unit: unit });

export async function listAudit(f: { table?: string; page: number; pageSize: number }): Promise<Paged<AuditLog>> {
  return backend.list<AuditLog>('audit_log', {
    filters: f.table ? [{ col: 'table_name', op: 'eq', value: f.table }] : [],
    order: [{ col: 'changed_at', asc: false }],
    range: [f.page * f.pageSize, f.page * f.pageSize + f.pageSize - 1],
    count: true,
  });
}
