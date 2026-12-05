import type { ReactNode } from 'react';

export type Tone = 'red' | 'amber' | 'green' | 'grey' | 'blue' | 'violet' | 'amber-outline';
const TONES: Record<Tone, string> = {
  red: 'bg-red-100 text-red-800 ring-red-200 dark:bg-red-500/15 dark:text-red-300 dark:ring-red-500/30',
  amber: 'bg-amber-100 text-amber-800 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:ring-amber-500/30',
  green: 'bg-emerald-100 text-emerald-800 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-500/30',
  grey: 'bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-700/40 dark:text-slate-300 dark:ring-slate-600',
  blue: 'bg-blue-100 text-blue-800 ring-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:ring-blue-500/30',
  violet: 'bg-violet-100 text-violet-800 ring-violet-200 dark:bg-violet-500/15 dark:text-violet-300 dark:ring-violet-500/30',
  'amber-outline': 'bg-transparent text-amber-700 ring-amber-400 dark:text-amber-300 dark:ring-amber-500/60',
};

export function Pill({ tone = 'grey', children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-2xs font-semibold ring-1 ring-inset ${TONES[tone]}`}>
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, Tone> = {
  // invoice
  OVERDUE: 'red', DUE_SOON: 'amber', NOT_DUE: 'blue', PAID_ON_TIME: 'green', PAID_LATE: 'violet', OUT_OF_SCOPE: 'grey', NO_ACCEPTANCE: 'amber-outline', CANCELLED: 'grey', RETENTION: 'grey', ADVANCE: 'green', DEBIT_NOTE: 'grey',
  // vendor
  MSE: 'green', 'MED-PROTECTED': 'amber', MEDIUM: 'grey', 'TRADER-PSL': 'grey', 'NON-MSME': 'grey', UNVERIFIED: 'amber-outline',
  // tasks / runs / rates / events / snapshots
  OPEN: 'red', IN_PROGRESS: 'amber', CLOSED: 'green', DATA: 'blue',
  DRAFT: 'grey', SUBMITTED: 'amber', FROZEN: 'green', REJECTED: 'red',
  PENDING: 'amber', APPROVED: 'green',
  PLANNED: 'blue', DONE: 'green',
  OK: 'green', PARTIAL: 'amber', FAILED: 'red', ERROR: 'red',
  PUBLISHED: 'green',
};
const LABEL: Record<string, string> = {
  DUE_SOON: 'Due soon', NOT_DUE: 'Not due', PAID_ON_TIME: 'Paid on time', PAID_LATE: 'Paid late', OUT_OF_SCOPE: 'Out of scope', NO_ACCEPTANCE: 'No acceptance', CANCELLED: 'Cancelled (reversed in SAP)', RETENTION: 'Retention held', ADVANCE: 'Advance (down payment)', DEBIT_NOTE: 'Credit memo',
  OVERDUE: 'Overdue', IN_PROGRESS: 'In progress', OPEN: 'Open', CLOSED: 'Closed',
};

export function StatusPill({ value, label }: { value: string | null | undefined; label?: string }) {
  if (!value) return <span className="text-slate-400">—</span>;
  return <Pill tone={STATUS_TONE[value] ?? 'grey'}>{label ?? LABEL[value] ?? value}</Pill>;
}

export function statusLabel(v: string): string {
  return LABEL[v] ?? v;
}
