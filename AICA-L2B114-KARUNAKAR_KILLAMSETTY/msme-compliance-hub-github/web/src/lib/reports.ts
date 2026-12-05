// Report codes and parameter forms, from API_CONTRACT.md "Report codes for report_run".
import { fyOf, todayISO } from './dates';

export type ParamType = 'company' | 'half' | 'date' | 'fy' | 'number';
export interface ParamDef {
  key: string;
  label: string;
  type: ParamType;
  optional?: boolean;
  help?: string;
}
export interface ReportDef {
  code: string;
  title: string;
  law: string;
  params: ParamDef[];
  helpKey: string;
}

const company: ParamDef = { key: 'company_code', label: 'Company code', type: 'company' };

export const REPORTS: ReportDef[] = [
  { code: 'MSME1', title: 'Form MSME-1 (half-yearly)', law: 'Specified Companies Order 2019', helpKey: 'reports.MSME1', params: [company, { key: 'half', label: 'Half', type: 'half', help: "H1 = Apr-Sep, H2 = Oct-Mar of FY starting in that year" }] },
  { code: 'SEC22', title: 'MSMED Sec 22 note (5 lines)', law: 'MSMED Act Sec 22', helpKey: 'reports.SEC22', params: [company, { key: 'fy_end', label: 'FY end', type: 'date' }] },
  { code: 'AGEING', title: 'Schedule III trade payables ageing', law: 'Schedule III Div II', helpKey: 'reports.AGEING', params: [company, { key: 'as_on', label: 'As on', type: 'date' }] },
  { code: '43BH', title: '43B(h) / Sec 37(2)(g) disallowance', law: 'Income-tax Act', helpKey: 'reports.43BH', params: [company, { key: 'fy_end', label: 'FY end', type: 'date' }] },
  { code: 'BRSR', title: 'BRSR - MSME sourcing %, payable days', law: 'SEBI LODR Reg 34(2)(f)', helpKey: 'reports.BRSR', params: [company, { key: 'fy', label: 'FY', type: 'fy' }, { key: 'accounts_payable', label: 'Accounts payable (Rs)', type: 'number', optional: true }, { key: 'procurement_cost', label: 'Procurement cost (Rs)', type: 'number', optional: true }] },
  { code: 'INTEREST_REGISTER', title: 'Interest register (invoice-level)', law: 'Internal / audit', helpKey: 'interest.run', params: [company, { key: 'from', label: 'From', type: 'date' }, { key: 'to', label: 'To', type: 'date' }] },
  { code: 'SAP_TAG', title: 'SAP BP MSME ID type – correction file', law: 'SAP BUT0ID (MSME01–07)', helpKey: 'vendor.sap_tag', params: [{ key: 'as_on', label: 'As on', type: 'date' }] },
  { code: 'AC_PACK', title: 'Audit Committee MSE overdue pack', law: 'Internal governance', helpKey: 'reports', params: [company, { key: 'quarter_end', label: 'Quarter end', type: 'date' }] },
];

export function defaultParams(def: ReportDef, companyCode: string): Record<string, string> {
  const t = todayISO();
  const fy = fyOf(t);
  const fyStartY = Number(fy.slice(0, 4));
  const m = Number(t.slice(5, 7));
  const qEndMonth = m <= 3 ? 3 : m <= 6 ? 6 : m <= 9 ? 9 : 12;
  const qEndYear = Number(t.slice(0, 4));
  const qEnd = new Date(Date.UTC(qEndYear, qEndMonth, 0)).toISOString().slice(0, 10);
  const out: Record<string, string> = {};
  for (const p of def.params) {
    switch (p.key) {
      case 'company_code': out[p.key] = companyCode; break;
      case 'half': out[p.key] = `${fyStartY}-${m >= 4 && m <= 9 ? 'H1' : 'H2'}`; break;
      case 'fy_end': out[p.key] = `${fyStartY + 1}-03-31`; break;
      case 'as_on': out[p.key] = t; break;
      case 'fy': out[p.key] = fy; break;
      case 'from': out[p.key] = `${fyStartY}-04-01`; break;
      case 'to': out[p.key] = t; break;
      case 'quarter_end': out[p.key] = qEnd; break;
      default: out[p.key] = '';
    }
  }
  return out;
}

export function halfOptions(): string[] {
  const y = Number(fyOf(todayISO()).slice(0, 4));
  return [y + 1, y, y - 1, y - 2].flatMap((yy) => [`${yy}-H2`, `${yy}-H1`]);
}
export function fyOptions(): string[] {
  const y = Number(fyOf(todayISO()).slice(0, 4));
  return [y + 1, y, y - 1, y - 2, y - 3].map((s) => `${s}-${String((s + 1) % 100).padStart(2, '0')}`);
}
