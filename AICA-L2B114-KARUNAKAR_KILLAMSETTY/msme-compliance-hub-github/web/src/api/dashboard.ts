import { backend } from './client';
import type { DashboardSummary, RefreshResult } from './types';

export interface DashFilters {
  company_code?: string | null;
  plant?: string | null;
  as_on?: string | null;
}
export const dashboardSummary = (f: DashFilters) =>
  backend.rpc<DashboardSummary>('dashboard_summary', {
    p_company_code: f.company_code || null,
    p_plant: f.plant || null,
    ...(f.as_on ? { p_as_on: f.as_on } : {}),
  });
export const refreshAll = (asOf?: string) => backend.rpc<RefreshResult>('refresh_all', asOf ? { p_as_of: asOf } : {});
