import type {
  Attendance,
  Engagement,
  EngagementMetrics,
  Outcome,
  ReviewStatus,
  Staff,
  TimeEntry,
} from '../types';

export const ALL_OUTCOMES: Outcome[] = [
  'In scope',
  'Assumption broken',
  'Out of scope, permitted',
  'Not permitted',
  'Unclear',
];

export const ALL_REVIEW_STATUSES: ReviewStatus[] = [
  'Pending',
  'Approved',
  'Needs info',
  'Escalated',
];

export const OUTCOME_STYLES: Record<
  Outcome,
  {
    bg: string;
    text: string;
    border: string;
    solid: string;
    label: string;
    shortDesc: string;
  }
> = {
  'In scope': {
    bg: 'bg-[#E3F7F5]',
    text: 'text-[#0B6E68]',
    border: 'border-[#14A39A]/30',
    solid: '#14A39A',
    label: 'In scope',
    shortDesc: 'Covered under agreed statutory audit fee',
  },
  'Assumption broken': {
    bg: 'bg-[#FFF4DC]',
    text: 'text-[#8F5700]',
    border: 'border-[#F4A51C]/40',
    solid: '#F4A51C',
    label: 'Assumption broken',
    shortDesc: 'Client readiness or PBC assumption failed — recoverable',
  },
  'Out of scope, permitted': {
    bg: 'bg-[#E8F0FE]',
    text: 'text-[#1D4ED8]',
    border: 'border-[#2563EB]/30',
    solid: '#2563EB',
    label: 'Out of scope, permitted',
    shortDesc: 'Permitted non-audit / addendum work — bill separately',
  },
  'Not permitted': {
    bg: 'bg-[#FEECEC]',
    text: 'text-[#B91C1C]',
    border: 'border-[#DC2626]/30',
    solid: '#DC2626',
    label: 'Not permitted',
    shortDesc: 'Prohibited under Sec 144, Companies Act 2013',
  },
  Unclear: {
    bg: 'bg-[#F3ECFF]',
    text: 'text-[#6D28D9]',
    border: 'border-[#7C3AED]/30',
    solid: '#7C3AED',
    label: 'Unclear',
    shortDesc: 'Requires partner interpretation of clause',
  },
};

export const REVIEW_STATUS_STYLES: Record<
  ReviewStatus,
  {
    bg: string;
    text: string;
    border: string;
  }
> = {
  Pending: {
    bg: 'bg-[#FFF4DC]',
    text: 'text-[#8F5700]',
    border: 'border-[#F4A51C]/40',
  },
  Approved: {
    bg: 'bg-[#E3F7F5]',
    text: 'text-[#0B6E68]',
    border: 'border-[#14A39A]/35',
  },
  'Needs info': {
    bg: 'bg-[#E8F0FE]',
    text: 'text-[#1D4ED8]',
    border: 'border-[#2563EB]/30',
  },
  Escalated: {
    bg: 'bg-[#FEECEC]',
    text: 'text-[#B91C1C]',
    border: 'border-[#DC2626]/30',
  },
};

export function formatINR(amount: number): string {
  const rounded = Math.round(amount);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(rounded);
}

export function formatINRCompact(amount: number): string {
  const abs = Math.abs(amount);
  const sign = amount < 0 ? '-' : '';
  if (abs >= 10000000) {
    return `${sign}₹${(abs / 10000000).toFixed(2)}Cr`;
  }
  if (abs >= 100000) {
    return `${sign}₹${(abs / 100000).toFixed(2)}L`;
  }
  if (abs >= 1000) {
    return `${sign}₹${(abs / 1000).toFixed(1)}k`;
  }
  return `${sign}₹${Math.round(abs)}`;
}

export function formatHours(hours: number): string {
  return Number.isInteger(hours) ? `${hours}h` : `${hours.toFixed(1)}h`;
}

export function formatDateShort(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00`);
  return d.toLocaleDateString('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  });
}

export function formatDayLabel(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00`);
  return d.toLocaleDateString('en-IN', {
    weekday: 'short',
    day: '2-digit',
  });
}

export function computeBlendedRate(staffList: Staff[]): number {
  if (staffList.length === 0) return 0;
  // Realistic engagement team weighted blend (Partner 10%, Manager 20%, Senior 35%, Article 35%)
  const roleWeight: Record<string, number> = {
    Partner: 0.1,
    Manager: 0.2,
    'Senior Associate': 0.35,
    'Article Assistant': 0.35,
  };
  let totalWeight = 0;
  let weightedSum = 0;
  const counts: Record<string, number> = {};
  for (const s of staffList) {
    counts[s.role] = (counts[s.role] ?? 0) + 1;
  }
  for (const s of staffList) {
    const w = (roleWeight[s.role] ?? 0.2) / counts[s.role];
    weightedSum += s.rate_inr_per_hour * w;
    totalWeight += w;
  }
  return totalWeight > 0 ? Math.round(weightedSum / totalWeight) : 2000;
}

export function computeGrossMarginPercent(fees: number, cost: number): number {
  if (fees <= 0) return 0;
  return ((fees - cost) / fees) * 100;
}

export function emptyOutcomeRecord(): Record<Outcome, number> {
  return {
    'In scope': 0,
    'Assumption broken': 0,
    'Out of scope, permitted': 0,
    'Not permitted': 0,
    Unclear: 0,
  };
}

export function computeEngagementMetrics(
  engagement: Engagement,
  allEntries: TimeEntry[],
  staffMap: Map<string, Staff>,
  blendedPriorRate: number
): EngagementMetrics {
  const entries = allEntries.filter(
    (e) => e.engagement_id === engagement.engagement_id
  );
  const outcomeHours = emptyOutcomeRecord();
  const outcomeCosts = emptyOutcomeRecord();
  let weekHours = 0;
  let weekCostInr = 0;
  let pendingCount = 0;

  for (const e of entries) {
    const rate = staffMap.get(e.employee_id)?.rate_inr_per_hour ?? blendedPriorRate;
    const cost = e.hours * rate;
    weekHours += e.hours;
    weekCostInr += cost;
    outcomeHours[e.outcome] += e.hours;
    outcomeCosts[e.outcome] += cost;
    if (e.review_status === 'Pending') pendingCount += 1;
  }

  const totalHours = engagement.hours_before_this_week + weekHours;
  const burnPercent =
    engagement.budget_hours > 0
      ? (totalHours / engagement.budget_hours) * 100
      : 0;

  const hoursBeforeCostInr = engagement.hours_before_this_week * blendedPriorRate;
  const projectedTotalCostInr = hoursBeforeCostInr + weekCostInr;
  const feeRealizationPercent =
    projectedTotalCostInr > 0
      ? (engagement.agreed_fee_inr / projectedTotalCostInr) * 100
      : 100;

  const recoverableFeeInr =
    outcomeCosts['Assumption broken'] + outcomeCosts['Out of scope, permitted'];
  const nonPermittedExposureInr = outcomeCosts['Not permitted'];
  const unclearCostInr = outcomeCosts.Unclear;
  const inScopeCostInr = outcomeCosts['In scope'];

  return {
    engagement,
    entries,
    weekHours,
    totalHours,
    burnPercent,
    hoursBeforeCostInr,
    weekCostInr,
    projectedTotalCostInr,
    feeRealizationPercent,
    recoverableFeeInr,
    nonPermittedExposureInr,
    unclearCostInr,
    inScopeCostInr,
    pendingCount,
    outcomeHours,
    outcomeCosts,
  };
}

export function isDuplicateEntry(
  candidate: TimeEntry,
  existing: TimeEntry[]
): boolean {
  return existing.some(
    (e) =>
      e.entry_id === candidate.entry_id ||
      (e.date === candidate.date &&
        e.employee_id === candidate.employee_id &&
        e.engagement_id === candidate.engagement_id &&
        Math.abs(e.hours - candidate.hours) < 0.01 &&
        e.description.trim().toLowerCase() ===
          candidate.description.trim().toLowerCase())
  );
}

export interface StaffAttendanceSummary {
  staff: Staff;
  days: Attendance[];
  presentHours: number;
  loggedHours: number;
  varianceHours: number;
}

export function computeAttendanceSummaries(
  staffList: Staff[],
  attendance: Attendance[],
  entries: TimeEntry[],
  dates: string[]
): StaffAttendanceSummary[] {
  return staffList.map((staff) => {
    const staffDays = dates.map(
      (date) =>
        attendance.find(
          (a) => a.employee_id === staff.employee_id && a.date === date
        ) ?? {
          date,
          employee_id: staff.employee_id,
          status: 'Weekly Off' as const,
          hours_present: 0,
        }
    );
    const presentHours = staffDays.reduce((s, d) => s + d.hours_present, 0);
    const loggedHours = entries
      .filter((e) => e.employee_id === staff.employee_id)
      .reduce((s, e) => s + e.hours, 0);
    return {
      staff,
      days: staffDays,
      presentHours,
      loggedHours,
      varianceHours: Number((loggedHours - presentHours).toFixed(1)),
    };
  });
}

export function parseLetterClauses(letterText: string): Array<{
  clauseNo: string;
  heading: string;
  body: string;
  raw: string;
}> {
  const blocks = letterText.split(/\n\n+/).map((b) => b.trim()).filter(Boolean);
  return blocks.map((raw) => {
    const match = raw.match(/^(\d+\.\d+)\s+([^\n:]+)[:\-—]?\s*([\s\S]*)$/);
    if (match) {
      return {
        clauseNo: match[1],
        heading: match[2].trim(),
        body: match[3].trim(),
        raw,
      };
    }
    return {
      clauseNo: '',
      heading: '',
      body: raw,
      raw,
    };
  });
}

export function computePortfolioSummary(metricsList: EngagementMetrics[]) {
  const agreedFeeInr = metricsList.reduce(
    (s, m) => s + m.engagement.agreed_fee_inr,
    0
  );
  const totalWeekHours = metricsList.reduce((s, m) => s + m.weekHours, 0);
  const totalWeekCostInr = metricsList.reduce((s, m) => s + m.weekCostInr, 0);
  const totalProjectedCostInr = metricsList.reduce(
    (s, m) => s + m.projectedTotalCostInr,
    0
  );
  const recoverableFeeInr = metricsList.reduce(
    (s, m) => s + m.recoverableFeeInr,
    0
  );
  const nonPermittedExposureInr = metricsList.reduce(
    (s, m) => s + m.nonPermittedExposureInr,
    0
  );
  const unclearCostInr = metricsList.reduce((s, m) => s + m.unclearCostInr, 0);
  const inScopeCostInr = metricsList.reduce((s, m) => s + m.inScopeCostInr, 0);
  const pendingCount = metricsList.reduce((s, m) => s + m.pendingCount, 0);
  const feeRealizationPercent =
    totalProjectedCostInr > 0
      ? (agreedFeeInr / totalProjectedCostInr) * 100
      : 100;
  const atRiskTotalInr = recoverableFeeInr + nonPermittedExposureInr + unclearCostInr;

  const outcomeHours = emptyOutcomeRecord();
  const outcomeCosts = emptyOutcomeRecord();
  for (const m of metricsList) {
    for (const o of ALL_OUTCOMES) {
      outcomeHours[o] += m.outcomeHours[o];
      outcomeCosts[o] += m.outcomeCosts[o];
    }
  }

  return {
    agreedFeeInr,
    totalWeekHours,
    totalWeekCostInr,
    totalProjectedCostInr,
    recoverableFeeInr,
    nonPermittedExposureInr,
    unclearCostInr,
    inScopeCostInr,
    pendingCount,
    feeRealizationPercent,
    atRiskTotalInr,
    outcomeHours,
    outcomeCosts,
  };
}
