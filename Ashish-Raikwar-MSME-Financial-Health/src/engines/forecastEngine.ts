import {
  CalculatedCashFlowWeek,
  CashFlowSummary,
  CashFlowWeek,
  ScenarioAdjustments,
  ScenarioId,
} from '../types/financial';

export const SCENARIO_PRESETS: Record<
  ScenarioId,
  { label: string; description: string; adjustments: ScenarioAdjustments }
> = {
  base: {
    label: 'Base Case',
    description: 'Baseline management collections and committed payment schedule.',
    adjustments: {
      collectionDelayWeeks: 0,
      collectionShortfallPct: 0,
      expenseIncreasePct: 0,
      supplierPaymentTimingWeeks: 0,
    },
  },
  optimistic: {
    label: 'Optimistic Case',
    description: 'Faster collections (+8%), modest expense discipline (-4%).',
    adjustments: {
      collectionDelayWeeks: 0,
      collectionShortfallPct: -8,
      expenseIncreasePct: -4,
      supplierPaymentTimingWeeks: 0,
    },
  },
  downside: {
    label: 'Downside Case',
    description: '1-week collection delay, 15% shortfall, and +8% operating expense pressure.',
    adjustments: {
      collectionDelayWeeks: 1,
      collectionShortfallPct: 15,
      expenseIncreasePct: 8,
      supplierPaymentTimingWeeks: 0,
    },
  },
};

/**
 * Pure 13-week rolling cash flow calculation with strict closing -> next opening carry-forward.
 */
export function runCashFlowScenario(
  baseline: CashFlowWeek[],
  scenarioId: ScenarioId,
  adjustments: ScenarioAdjustments,
  customLabel?: string
): CashFlowSummary {
  const n = baseline.length;
  const sorted = [...baseline].sort((a, b) => a.weekNumber - b.weekNumber);

  // Build shifted collections array (collection delay pushes inflows to later weeks; tail retains uncollected gap)
  const delay = Math.max(0, Math.min(4, Math.round(adjustments.collectionDelayWeeks)));
  const collectionFactor = Math.max(0, 1 - adjustments.collectionShortfallPct / 100);
  const shiftedCollections = new Array<number>(n).fill(0);
  for (let i = 0; i < n; i++) {
    const targetIdx = i + delay;
    if (targetIdx < n) {
      shiftedCollections[targetIdx] += sorted[i].expectedCollections * collectionFactor;
    }
  }

  // Shift supplier payments (-2 = pay earlier, +2 = defer payments later)
  const payShift = Math.max(-2, Math.min(2, Math.round(adjustments.supplierPaymentTimingWeeks)));
  const shiftedSuppliers = new Array<number>(n).fill(0);
  for (let i = 0; i < n; i++) {
    const targetIdx = Math.max(0, Math.min(n - 1, i + payShift));
    shiftedSuppliers[targetIdx] += sorted[i].supplierPayments;
  }

  const expenseFactor = Math.max(0, 1 + adjustments.expenseIncreasePct / 100);

  const weeks: CalculatedCashFlowWeek[] = [];
  let runningOpening = sorted[0]?.openingCash ?? 0;

  let totalCollections = 0;
  let totalInflows = 0;
  let totalPayments = 0;
  let minBalance = Number.POSITIVE_INFINITY;
  let minBalanceWeek = 1;
  let firstDeficitWeek: number | null = null;
  let maxFundingGap = 0;

  for (let i = 0; i < n; i++) {
    const w = sorted[i];
    const openingCash = i === 0 ? w.openingCash : runningOpening;
    const expectedCollections = Math.round(shiftedCollections[i]);
    const otherInflows = Math.round(w.otherInflows);
    const supplierPayments = Math.round(shiftedSuppliers[i]);
    const salaries = Math.round(w.salaries * expenseFactor);
    const operatingExpenses = Math.round(w.operatingExpenses * expenseFactor);
    const taxes = Math.round(w.taxes);
    const interest = Math.round(w.interest);
    const principalRepayments = Math.round(w.principalRepayments);
    const capex = Math.round(w.capex);
    const otherOutflows = Math.round(w.otherOutflows);

    const weekInflows = expectedCollections + otherInflows;
    const weekOutflows =
      supplierPayments +
      salaries +
      operatingExpenses +
      taxes +
      interest +
      principalRepayments +
      capex +
      otherOutflows;

    const netCashFlow = weekInflows - weekOutflows;
    const closingCash = openingCash + weekInflows - weekOutflows;
    const isDeficit = closingCash < 0;

    if (closingCash < minBalance) {
      minBalance = closingCash;
      minBalanceWeek = w.weekNumber;
    }
    if (isDeficit && firstDeficitWeek === null) {
      firstDeficitWeek = w.weekNumber;
    }
    if (closingCash < 0 && Math.abs(closingCash) > maxFundingGap) {
      maxFundingGap = Math.abs(closingCash);
    }

    totalCollections += expectedCollections;
    totalInflows += weekInflows;
    totalPayments += weekOutflows;

    weeks.push({
      weekNumber: w.weekNumber,
      weekStartDate: w.weekStartDate,
      openingCash,
      expectedCollections,
      otherInflows,
      supplierPayments,
      salaries,
      operatingExpenses,
      taxes,
      interest,
      principalRepayments,
      capex,
      otherOutflows,
      totalInflows: weekInflows,
      totalOutflows: weekOutflows,
      netCashFlow,
      closingCash,
      isDeficit,
    });

    runningOpening = closingCash;
  }

  return {
    scenarioId,
    scenarioLabel: customLabel ?? SCENARIO_PRESETS[scenarioId].label,
    weeks,
    minimumCashBalance: n > 0 ? minBalance : 0,
    minimumCashWeek: n > 0 ? minBalanceWeek : 1,
    firstDeficitWeek,
    maximumFundingGap: maxFundingGap,
    totalCollections,
    totalInflows,
    totalPayments,
    endingCash: weeks[weeks.length - 1]?.closingCash ?? 0,
  };
}
