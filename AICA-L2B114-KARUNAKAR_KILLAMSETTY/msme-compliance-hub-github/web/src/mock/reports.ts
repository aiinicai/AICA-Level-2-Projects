// SAMPLE report generator for mock mode. Real figures come from DB function report_run.
import type { ReportResult } from '@/api/types';
import { REPORTS } from '@/lib/reports';
import { diffDays, todayISO } from '@/lib/dates';
import * as D from './data';

export function mockReport(code: string, params: Record<string, unknown>): ReportResult {
  const def = REPORTS.find((r) => r.code === code);
  const cc = String(params.company_code ?? '1000');
  const inv = D.invoices.filter((i) => i.company_code === cc && i.in_scope);
  const asOn = String(params.as_on ?? params.fy_end ?? params.to ?? params.quarter_end ?? todayISO());
  const base: ReportResult = {
    report_code: code,
    title: (def?.title ?? code) + ' [SAMPLE]',
    params,
    generated_at: new Date().toISOString(),
    columns: [],
    rows: [],
    summary: {},
    notes: ['SAMPLE DATA - generated in mock mode for demonstration only.'],
  };
  const open = inv.filter((i) => (i.outstanding ?? 0) > 0);
  switch (code) {
    case 'MSME1': {
      const rows = open
        .filter((i) => i.acceptance_date && diffDays(i.acceptance_date, asOn) > 45)
        .map((i) => ({ vendor_name: i.vendor_name, udyam_no: i.udyam_no, invoice_ref: i.invoice_ref, amount_due: i.outstanding, due_from: i.appointed_day, reason: i.hold_reason ?? (i.dispute_flag ? 'Dispute' : 'Payment run pending') }));
      return { ...base, columns: [
        { key: 'vendor_name', label: 'Supplier', type: 'text' }, { key: 'udyam_no', label: 'Udyam no.', type: 'text' }, { key: 'invoice_ref', label: 'Invoice', type: 'text' },
        { key: 'amount_due', label: 'Amount due', type: 'amount' }, { key: 'due_from', label: 'Date from which due', type: 'date' }, { key: 'reason', label: 'Reason for delay', type: 'text' },
      ], rows, summary: { suppliers: new Set(rows.map((r) => r.udyam_no)).size, total_amount: rows.reduce((s, r) => s + (r.amount_due ?? 0), 0) } };
    }
    case 'SEC22': {
      const principal = open.reduce((s, i) => s + (i.outstanding ?? 0), 0);
      const intDue = inv.reduce((s, i) => s + (i.interest_to_date ?? 0), 0);
      const paidLate = inv.filter((i) => i.status === 'PAID_LATE').reduce((s, i) => s + (i.paid_amount ?? 0), 0);
      const rows = [
        { line: '(i)', description: 'Principal unpaid at year end / interest due thereon', amount: principal, interest: Math.round(intDue * 0.6) },
        { line: '(ii)', description: 'Interest paid u/s 16 / amount paid beyond appointed day', amount: paidLate, interest: 0 },
        { line: '(iii)', description: 'Interest due and payable for delay', amount: null, interest: Math.round(intDue * 0.4) },
        { line: '(iv)', description: 'Interest accrued and remaining unpaid', amount: null, interest: intDue },
        { line: '(v)', description: 'Further interest remaining due in succeeding years', amount: null, interest: intDue },
      ];
      return { ...base, columns: [{ key: 'line', label: 'Line', type: 'text' }, { key: 'description', label: 'Particulars', type: 'text' }, { key: 'amount', label: 'Principal', type: 'amount' }, { key: 'interest', label: 'Interest', type: 'amount' }], rows, summary: { principal_unpaid: principal, interest_accrued_unpaid: intDue } };
    }
    case 'AGEING': {
      const buckets = ['Not due', '<1 yr', '1-2 yrs', '2-3 yrs', '>3 yrs'];
      const rows = buckets.map((b) => ({ bucket: b, mse_undisputed: 0, mse_disputed: 0 }));
      for (const i of open) {
        let k = 0;
        if (i.appointed_day && i.appointed_day < asOn) {
          const d = diffDays(i.appointed_day, asOn);
          k = d < 365 ? 1 : d < 730 ? 2 : d < 1095 ? 3 : 4;
        }
        rows[k][i.dispute_flag ? 'mse_disputed' : 'mse_undisputed'] += i.outstanding ?? 0;
      }
      return { ...base, columns: [{ key: 'bucket', label: 'Bucket (from due date)', type: 'text' }, { key: 'mse_undisputed', label: 'MSE - undisputed', type: 'amount' }, { key: 'mse_disputed', label: 'MSE - disputed', type: 'amount' }], rows, summary: { total: open.reduce((s, i) => s + (i.outstanding ?? 0), 0) } };
    }
    case '43BH': {
      const rows = open.filter((i) => i.gl_type === 'REVENUE' && i.appointed_day && i.appointed_day <= asOn).map((i) => ({ vendor_name: i.vendor_name, invoice_ref: i.invoice_ref, appointed_day: i.appointed_day, amount: i.outstanding }));
      const total = rows.reduce((s, r) => s + (r.amount ?? 0), 0);
      return { ...base, columns: [{ key: 'vendor_name', label: 'Vendor', type: 'text' }, { key: 'invoice_ref', label: 'Invoice', type: 'text' }, { key: 'appointed_day', label: 'Appointed day', type: 'date' }, { key: 'amount', label: 'Disallowable', type: 'amount' }], rows, summary: { disallowance: total, dta_at_25_17_pct: Math.round(total * 0.2517) } };
    }
    case 'BRSR': {
      const proc = Number(params.procurement_cost || 0) || inv.reduce((s, i) => s + (i.gross_amount ?? 0), 0) * 3.2;
      const ap = Number(params.accounts_payable || 0) || open.reduce((s, i) => s + (i.outstanding ?? 0), 0) * 2.1;
      const msme = inv.reduce((s, i) => s + (i.gross_amount ?? 0), 0);
      const rows = [
        { metric: 'Purchases from MSMEs / small producers', value: msme },
        { metric: 'Total procurement cost', value: Math.round(proc) },
        { metric: 'MSME sourcing %', value: Math.round((msme / proc) * 10000) / 100 },
        { metric: 'Payable days (AP x 365 / procurement)', value: Math.round((ap * 365) / proc) },
      ];
      return { ...base, columns: [{ key: 'metric', label: 'Metric', type: 'text' }, { key: 'value', label: 'Value', type: 'number' }], rows };
    }
    case 'INTEREST_REGISTER': {
      const rows = inv.filter((i) => (i.interest_to_date ?? 0) > 0).map((i) => ({ doc_no: i.doc_no, vendor_name: i.vendor_name, appointed_day: i.appointed_day, end_date: i.last_payment_date ?? asOn, principal: i.net_payable, interest: i.interest_to_date, paid: 0 }));
      return { ...base, columns: [{ key: 'doc_no', label: 'Doc', type: 'text' }, { key: 'vendor_name', label: 'Vendor', type: 'text' }, { key: 'appointed_day', label: 'Appointed', type: 'date' }, { key: 'end_date', label: 'Paid / as on', type: 'date' }, { key: 'principal', label: 'Principal', type: 'amount' }, { key: 'interest', label: 'Interest accrued', type: 'amount' }, { key: 'paid', label: 'Interest paid', type: 'amount' }], rows, summary: { interest_accrued: rows.reduce((s, r) => s + (r.interest ?? 0), 0), interest_paid: 0 } };
    }
    case 'AC_PACK': {
      const by = new Map<string, { plant: string; overdue_amount: number; items: number; max_days: number }>();
      for (const i of open.filter((x) => x.status === 'OVERDUE')) {
        const e = by.get(i.plant_name ?? '-') ?? { plant: i.plant_name ?? '-', overdue_amount: 0, items: 0, max_days: 0 };
        e.overdue_amount += i.outstanding ?? 0;
        e.items++;
        e.max_days = Math.max(e.max_days, i.days_overdue ?? 0);
        by.set(e.plant, e);
      }
      return { ...base, columns: [{ key: 'plant', label: 'Plant', type: 'text' }, { key: 'overdue_amount', label: 'Overdue', type: 'amount' }, { key: 'items', label: 'Items', type: 'int' }, { key: 'max_days', label: 'Max days', type: 'int' }], rows: [...by.values()] };
    }
  }
  return { ...base, notes: [...base.notes, `Unknown report code ${code}`] };
}
