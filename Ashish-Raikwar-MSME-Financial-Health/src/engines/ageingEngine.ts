import {
  AgedInvoice,
  AgeingAnalysis,
  AgeingBucketKey,
  CounterpartySummary,
  InvoiceRecord,
} from '../types/financial';

const MS_PER_DAY = 1000 * 60 * 60 * 24;

function parseIsoDateUTC(isoDate: string): number | null {
  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!parts) {
    const parsed = Date.parse(isoDate);
    return Number.isNaN(parsed) ? null : parsed;
  }
  return Date.UTC(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]));
}

export function computeDaysBetween(fromIso: string, toIso: string): number {
  const fromMs = parseIsoDateUTC(fromIso);
  const toMs = parseIsoDateUTC(toIso);
  if (fromMs === null || toMs === null) return 0;
  return Math.floor((toMs - fromMs) / MS_PER_DAY);
}

export function getAgeingBucket(ageDays: number): AgeingBucketKey {
  if (ageDays <= 30) return '0-30';
  if (ageDays <= 60) return '31-60';
  if (ageDays <= 90) return '61-90';
  return '90+';
}

export function analyzeAgeing(
  records: InvoiceRecord[],
  type: 'debtor' | 'creditor',
  asOfDate: string,
  balanceSheetAmount: number | null
): AgeingAnalysis {
  const filtered = records.filter((r) => r.type === type && Number.isFinite(r.outstandingAmount));

  const invoices: AgedInvoice[] = filtered.map((inv) => {
    const rawAge = computeDaysBetween(inv.invoiceDate, asOfDate);
    const ageDays = Math.max(0, rawAge);
    const rawOverdue = computeDaysBetween(inv.dueDate, asOfDate);
    const daysOverdue = Math.max(0, rawOverdue);
    const isOverdue = rawOverdue > 0 && inv.outstandingAmount > 0;
    const bucket = getAgeingBucket(ageDays);

    return {
      ...inv,
      ageDays,
      daysOverdue,
      isOverdue,
      bucket,
    };
  });

  const totalOutstanding = invoices.reduce((sum, inv) => sum + inv.outstandingAmount, 0);
  const totalOverdue = invoices.reduce(
    (sum, inv) => (inv.isOverdue ? sum + inv.outstandingAmount : sum),
    0
  );
  const overduePct = totalOutstanding > 0 ? (totalOverdue / totalOutstanding) * 100 : 0;

  const bucketDefs: Array<{ key: AgeingBucketKey; label: string }> = [
    { key: '0-30', label: '0–30 Days' },
    { key: '31-60', label: '31–60 Days' },
    { key: '61-90', label: '61–90 Days' },
    { key: '90+', label: 'Above 90 Days' },
  ];

  const buckets = bucketDefs.map((b) => {
    const matched = invoices.filter((inv) => inv.bucket === b.key);
    const amount = matched.reduce((sum, inv) => sum + inv.outstandingAmount, 0);
    return {
      key: b.key,
      label: b.label,
      amount,
      sharePct: totalOutstanding > 0 ? (amount / totalOutstanding) * 100 : 0,
      count: matched.length,
    };
  });

  // Group by counterparty for concentration & priority views
  const byCounterparty = new Map<
    string,
    { name: string; totalOutstanding: number; overdueAmount: number; invoiceCount: number; maxAgeDays: number }
  >();

  for (const inv of invoices) {
    const key = inv.counterpartyName.trim() || 'Unnamed Party';
    const existing = byCounterparty.get(key) ?? {
      name: key,
      totalOutstanding: 0,
      overdueAmount: 0,
      invoiceCount: 0,
      maxAgeDays: 0,
    };
    existing.totalOutstanding += inv.outstandingAmount;
    if (inv.isOverdue) existing.overdueAmount += inv.outstandingAmount;
    existing.invoiceCount += 1;
    existing.maxAgeDays = Math.max(existing.maxAgeDays, inv.ageDays);
    byCounterparty.set(key, existing);
  }

  const topCounterparties: CounterpartySummary[] = Array.from(byCounterparty.values())
    .sort((a, b) => b.totalOutstanding - a.totalOutstanding)
    .map((cp) => {
      const sharePct = totalOutstanding > 0 ? (cp.totalOutstanding / totalOutstanding) * 100 : 0;
      const priority: CounterpartySummary['priority'] =
        cp.overdueAmount > 0 && (cp.maxAgeDays > 60 || sharePct >= 20)
          ? 'Immediate'
          : cp.overdueAmount > 0 || sharePct >= 15
          ? 'Monitor'
          : 'Normal';
      return {
        ...cp,
        sharePct,
        priority,
      };
    });

  const top5ConcentrationPct = topCounterparties
    .slice(0, 5)
    .reduce((sum, cp) => sum + cp.sharePct, 0);

  const reconciliationVariance =
    balanceSheetAmount !== null ? totalOutstanding - balanceSheetAmount : null;
  const isReconciled =
    reconciliationVariance === null ? null : Math.abs(reconciliationVariance) <= 1;

  return {
    type,
    asOfDate,
    invoices: invoices.sort((a, b) => b.ageDays - a.ageDays),
    totalOutstanding,
    totalOverdue,
    overduePct,
    buckets,
    topCounterparties,
    top5ConcentrationPct,
    balanceSheetAmount,
    reconciliationVariance,
    isReconciled,
  };
}
