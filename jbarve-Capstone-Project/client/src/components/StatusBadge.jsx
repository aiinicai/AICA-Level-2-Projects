import { CONDITIONS, ROLES, STATUS } from '../lib/format.js';

const STATUS_STYLES = {
  in_stock: { badge: 'bg-zinc-100 text-zinc-700 border-zinc-300/80', dot: 'bg-zinc-500' },
  assigned: { badge: 'bg-emerald-50 text-emerald-900 border-emerald-200', dot: 'bg-emerald-600' },
  under_repair: { badge: 'bg-amber-50 text-amber-900 border-amber-300', dot: 'bg-amber-500' },
  retired: { badge: 'bg-zinc-50 text-zinc-500 border-zinc-200', dot: 'bg-zinc-400' },
  lost: { badge: 'bg-rose-50 text-rose-900 border-rose-200', dot: 'bg-rose-600' },
};

const CONDITION_STYLES = {
  new: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  good: 'bg-zinc-100 text-zinc-800 border-zinc-300',
  fair: 'bg-amber-50 text-amber-800 border-amber-200',
  poor: 'bg-rose-50 text-rose-800 border-rose-200',
};

const ROLE_STYLES = {
  admin: 'bg-zinc-900 text-white border-zinc-900',
  it_staff: 'bg-orange-50 text-orange-900 border-orange-200',
  viewer: 'bg-zinc-100 text-zinc-700 border-zinc-300',
};

export default function StatusBadge({ status }) {
  const style = STATUS_STYLES[status] ?? STATUS_STYLES.in_stock;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${style.badge}`}>
      <span className={`size-1.5 rounded-full ${style.dot}`} aria-hidden="true" />
      {STATUS[status] ?? status}
    </span>
  );
}

export function ConditionBadge({ condition }) {
  if (!condition) return '–';
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${CONDITION_STYLES[condition] ?? 'bg-zinc-100 text-zinc-700 border-zinc-200'}`}>
      {CONDITIONS[condition] ?? condition}
    </span>
  );
}

export function RoleBadge({ role }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${ROLE_STYLES[role] ?? ROLE_STYLES.viewer}`}>
      {ROLES[role] ?? role}
    </span>
  );
}
