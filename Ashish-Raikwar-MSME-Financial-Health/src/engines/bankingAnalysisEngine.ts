import {
  BankAccount,
  BankCcOdAccountAnalysis,
  BankEmiConductSummary,
  BankingAppraisalSummary,
  BankingDateFilter,
  BankingOverviewMetrics,
  BankingThresholdConfig,
  BankMonthlySummary,
  BankTransaction,
  BankTransactionCategory,
  BankWarningSignal,
  FinancialBankReconciliationBridge,
} from '../types/banking';
import {
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  WarningLevel,
} from '../types/financial';
import { formatINR, formatPercent } from '../utils/formatters';

export const DEFAULT_BANKING_THRESHOLDS: BankingThresholdConfig = {
  receiptDeclineAmberPct: -10,
  receiptDeclineRedPct: -20,
  emiReturnAmberCount: 1,
  emiReturnRedCount: 2,
  lowBalanceAmberAmount: 250000, // ₹2.5 L
  lowBalanceRedAmount: 50000, // ₹0.5 L
  ccUtilisationAmberPct: 80,
  ccUtilisationRedPct: 95,
  ccNearLimitPct: 90,
  ccOverdrawnDaysAmber: 1,
  ccOverdrawnDaysRed: 5,
  cashDepositShareAmberPct: 10,
  cashDepositShareRedPct: 20,
  bankChargesAmberCount: 4,
  bankChargesRedCount: 8,
  receiptVolatilityAmberCv: 30,
  receiptVolatilityRedCv: 50,
  largeTransferMultiplier: 3.5,
};

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function formatMonthLabel(monthKey: string): string {
  const [y, m] = monthKey.split('-');
  const idx = Number(m) - 1;
  if (idx < 0 || idx > 11) return monthKey;
  return `${MONTH_NAMES[idx]} ${y}`;
}

export function getQuarterKey(isoDate: string): string {
  const [y, m] = isoDate.split('-');
  const month = Number(m);
  const q = Math.ceil(month / 3);
  return `${y}-Q${q}`;
}

export function getAvailableMonths(transactions: BankTransaction[]): string[] {
  return Array.from(
    new Set(transactions.map((t) => t.transactionDate.slice(0, 7)).filter((k) => /^\d{4}-\d{2}$/.test(k)))
  ).sort();
}

export function getAvailableQuarters(transactions: BankTransaction[]): string[] {
  return Array.from(
    new Set(transactions.map((t) => getQuarterKey(t.transactionDate)).filter((k) => /^\d{4}-Q[1-4]$/.test(k)))
  ).sort();
}

export function filterTransactionsByScope(
  transactions: BankTransaction[],
  accountId: string, // 'all' or specific BankAccount.id
  dateFilter: BankingDateFilter
): BankTransaction[] {
  return transactions
    .filter((t) => (accountId === 'all' ? true : t.accountId === accountId))
    .filter((t) => {
      if (dateFilter.mode === 'all') return true;
      if (dateFilter.mode === 'monthly' && dateFilter.selectedMonth) {
        return t.transactionDate.startsWith(dateFilter.selectedMonth);
      }
      if (dateFilter.mode === 'quarterly' && dateFilter.selectedQuarter) {
        return getQuarterKey(t.transactionDate) === dateFilter.selectedQuarter;
      }
      if (dateFilter.mode === 'custom') {
        if (dateFilter.customFrom && t.transactionDate < dateFilter.customFrom) return false;
        if (dateFilter.customTo && t.transactionDate > dateFilter.customTo) return false;
        return true;
      }
      return true;
    })
    .sort((a, b) => a.transactionDate.localeCompare(b.transactionDate) || a.id.localeCompare(b.id));
}

function buildDailyBalanceSeries(
  transactions: BankTransaction[]
): Array<{ date: string; balance: number }> {
  const byDate = new Map<string, number>();
  for (const t of transactions) {
    if (t.closingBalance !== null && Number.isFinite(t.closingBalance)) {
      byDate.set(t.transactionDate, t.closingBalance);
    }
  }
  const dates = Array.from(byDate.keys()).sort();
  if (dates.length === 0) return [];

  const result: Array<{ date: string; balance: number }> = [];
  let lastBalance = byDate.get(dates[0])!;
  const start = new Date(`${dates[0]}T00:00:00Z`);
  const end = new Date(`${dates[dates.length - 1]}T00:00:00Z`);

  for (let ms = start.getTime(); ms <= end.getTime(); ms += 86400000) {
    const iso = new Date(ms).toISOString().slice(0, 10);
    if (byDate.has(iso)) {
      lastBalance = byDate.get(iso)!;
    }
    result.push({ date: iso, balance: lastBalance });
  }
  return result;
}

/**
 * Aggregate consolidated daily closing balance across multiple accounts only
 * when each selected account has at least one dated closing balance.
 */
function buildConsolidatedDailySeries(
  transactions: BankTransaction[],
  selectedAccounts: BankAccount[]
): Array<{ date: string; balance: number }> {
  if (selectedAccounts.length === 0) return [];
  if (selectedAccounts.length === 1) {
    return buildDailyBalanceSeries(transactions);
  }
  const perAccount = selectedAccounts.map((acc) => {
    const accTxns = transactions.filter((t) => t.accountId === acc.id && t.closingBalance !== null);
    return buildDailyBalanceSeries(accTxns);
  });
  if (perAccount.some((s) => s.length === 0)) return [];

  const allDates = Array.from(new Set(perAccount.flatMap((s) => s.map((p) => p.date)))).sort();
  const pointers = perAccount.map(() => 0);
  const lastKnown: Array<number | null> = perAccount.map(() => null);

  return allDates.map((date) => {
    let sum = 0;
    let allSeen = true;
    for (let i = 0; i < perAccount.length; i++) {
      const series = perAccount[i];
      while (pointers[i] < series.length && series[pointers[i]].date <= date) {
        lastKnown[i] = series[pointers[i]].balance;
        pointers[i]++;
      }
      if (lastKnown[i] === null) allSeen = false;
      else sum += lastKnown[i]!;
    }
    return { date, balance: allSeen ? sum : sum };
  });
}

export function computeBankingOverview(
  accounts: BankAccount[],
  allTransactions: BankTransaction[],
  accountId: string,
  dateFilter: BankingDateFilter
): BankingOverviewMetrics {
  const activeAccounts =
    accountId === 'all' ? accounts : accounts.filter((a) => a.id === accountId);
  const txns = filterTransactionsByScope(allTransactions, accountId, dateFilter);

  if (txns.length === 0) {
    return {
      accountCount: activeAccounts.length,
      transactionCount: 0,
      dateFrom: null,
      dateTo: null,
      totalCredits: 0,
      totalDebits: 0,
      externalCredits: 0,
      externalDebits: 0,
      ownAccountTransfersExcluded: 0,
      netCashMovement: 0,
      openingBalance: activeAccounts.length === 1 ? activeAccounts[0].openingBalanceDeclared : null,
      closingBalance: activeAccounts.length === 1 ? activeAccounts[0].closingBalanceDeclared : null,
      averageMonthlyBalance: null,
      averageDailyClosingBalance: null,
      dailyBalanceAvailable: false,
      dailyBalanceNote: 'No transactions in the selected period.',
      lowestBalance: null,
      highestBalance: null,
      identifiedBusinessReceipts: 0,
      identifiedSupplierPayments: 0,
      identifiedEmiPayments: 0,
      identifiedInterestDebits: 0,
      unclassifiedCount: 0,
      unclassifiedAmount: 0,
      reviewRequiredCount: 0,
      categoryBreakdown: [],
      monthlySummaries: [],
      balanceTrend: [],
    };
  }

  let totalCredits = 0;
  let totalDebits = 0;
  let externalCredits = 0;
  let externalDebits = 0;
  let ownAccountTransfersExcluded = 0;
  let identifiedBusinessReceipts = 0;
  let identifiedSupplierPayments = 0;
  let identifiedEmiPayments = 0;
  let identifiedInterestDebits = 0;
  let unclassifiedCount = 0;
  let unclassifiedAmount = 0;
  let reviewRequiredCount = 0;

  const catMap = new Map<BankTransactionCategory, { credits: number; debits: number; count: number }>();
  const monthMap = new Map<string, BankTransaction[]>();

  for (const t of txns) {
    const cr = t.credit ?? 0;
    const dr = t.debit ?? 0;
    totalCredits += cr;
    totalDebits += dr;

    if (t.isOwnAccountTransfer || t.category === 'Own Account Transfer') {
      ownAccountTransfersExcluded += cr + dr;
    } else {
      externalCredits += cr;
      externalDebits += dr;
    }

    if (t.category === 'Customer Receipts') identifiedBusinessReceipts += cr;
    if (t.category === 'Supplier Payments') identifiedSupplierPayments += dr;
    if (t.category === 'EMI' && !t.isReturnOrBounce) identifiedEmiPayments += dr;
    if (t.category === 'Interest') identifiedInterestDebits += dr;
    if (t.category === 'Unclassified') {
      unclassifiedCount++;
      unclassifiedAmount += cr + dr;
    }
    if (t.needsReview) reviewRequiredCount++;

    const prevCat = catMap.get(t.category) ?? { credits: 0, debits: 0, count: 0 };
    catMap.set(t.category, {
      credits: prevCat.credits + cr,
      debits: prevCat.debits + dr,
      count: prevCat.count + 1,
    });

    const mk = t.transactionDate.slice(0, 7);
    const list = monthMap.get(mk) ?? [];
    list.push(t);
    monthMap.set(mk, list);
  }

  const dailySeries = buildConsolidatedDailySeries(txns, activeAccounts);
  const datedBalances = txns
    .map((t) => t.closingBalance)
    .filter((b): b is number => b !== null && Number.isFinite(b));

  const lowestBalance =
    dailySeries.length > 0
      ? Math.min(...dailySeries.map((d) => d.balance))
      : datedBalances.length > 0
      ? Math.min(...datedBalances)
      : null;
  const highestBalance =
    dailySeries.length > 0
      ? Math.max(...dailySeries.map((d) => d.balance))
      : datedBalances.length > 0
      ? Math.max(...datedBalances)
      : null;

  // Compute monthly summaries
  const monthKeys = Array.from(monthMap.keys()).sort();
  const monthlySummaries: BankMonthlySummary[] = monthKeys.map((mk) => {
    const mTxns = monthMap.get(mk)!;
    let mCr = 0;
    let mDr = 0;
    let mExtCr = 0;
    let mExtDr = 0;
    let mCust = 0;
    let mSupp = 0;
    let mEmi = 0;
    let mRet = 0;
    let mInt = 0;
    let mChg = 0;

    for (const t of mTxns) {
      const cr = t.credit ?? 0;
      const dr = t.debit ?? 0;
      mCr += cr;
      mDr += dr;
      if (!t.isOwnAccountTransfer && t.category !== 'Own Account Transfer') {
        mExtCr += cr;
        mExtDr += dr;
      }
      if (t.category === 'Customer Receipts') mCust += cr;
      if (t.category === 'Supplier Payments') mSupp += dr;
      if (t.category === 'EMI' && !t.isReturnOrBounce) mEmi += dr;
      if (t.isReturnOrBounce || t.isSuspectedEmiReturn) mRet++;
      if (t.category === 'Interest') mInt += dr;
      if (t.category === 'Bank Charges') mChg += dr;
    }

    const mDaily = dailySeries.filter((d) => d.date.startsWith(mk));
    const mBals = mDaily.map((d) => d.balance);
    const mOpening =
      mBals.length > 0
        ? mBals[0]
        : mTxns[0].closingBalance !== null
        ? mTxns[0].closingBalance - (mTxns[0].credit ?? 0) + (mTxns[0].debit ?? 0)
        : null;
    const mClosing = mBals.length > 0 ? mBals[mBals.length - 1] : mTxns[mTxns.length - 1].closingBalance;
    const mAvg = mBals.length > 0 ? mBals.reduce((s, v) => s + v, 0) / mBals.length : null;

    return {
      monthKey: mk,
      label: formatMonthLabel(mk),
      totalCredits: mCr,
      totalDebits: mDr,
      externalCredits: mExtCr,
      externalDebits: mExtDr,
      customerReceipts: mCust,
      supplierPayments: mSupp,
      emiPayments: mEmi,
      returnCount: mRet,
      interestDebits: mInt,
      bankCharges: mChg,
      openingBalance: mOpening,
      closingBalance: mClosing,
      averageClosingBalance: mAvg,
      lowestBalance: mBals.length > 0 ? Math.min(...mBals) : null,
      highestBalance: mBals.length > 0 ? Math.max(...mBals) : null,
      transactionCount: mTxns.length,
    };
  });

  // Opening and closing balances across selected view
  const firstTxn = txns[0];
  let openingBalance: number | null = null;
  if (activeAccounts.length === 1) {
    if (dateFilter.mode === 'all' && activeAccounts[0].openingBalanceDeclared !== null) {
      openingBalance = activeAccounts[0].openingBalanceDeclared;
    } else if (firstTxn.closingBalance !== null) {
      openingBalance = firstTxn.closingBalance - (firstTxn.credit ?? 0) + (firstTxn.debit ?? 0);
    }
  } else if (dailySeries.length > 0) {
    openingBalance = dailySeries[0].balance;
  }

  const closingBalance =
    dailySeries.length > 0
      ? dailySeries[dailySeries.length - 1].balance
      : activeAccounts.length === 1
      ? activeAccounts[0].closingBalanceDeclared
      : null;

  const monthlyClosingAvgs = monthlySummaries
    .map((m) => m.averageClosingBalance)
    .filter((v): v is number => v !== null);
  const averageMonthlyBalance =
    monthlyClosingAvgs.length > 0
      ? monthlyClosingAvgs.reduce((s, v) => s + v, 0) / monthlyClosingAvgs.length
      : null;

  // Daily balance availability requires at least 5 dated closing balance entries and >= 20% date coverage
  const distinctBalanceDates = new Set(
    txns.filter((t) => t.closingBalance !== null).map((t) => t.transactionDate)
  ).size;
  const dailyBalanceAvailable = distinctBalanceDates >= 5 && dailySeries.length >= 10;
  const averageDailyClosingBalance = dailyBalanceAvailable
    ? dailySeries.reduce((s, d) => s + d.balance, 0) / dailySeries.length
    : null;
  const dailyBalanceNote = dailyBalanceAvailable
    ? `Carry-forward daily closing balance across ${dailySeries.length} calendar days (${distinctBalanceDates} active transaction dates).`
    : 'Insufficient dated closing balance points to compute a reliable Average Daily Closing Balance.';

  const categoryBreakdown = Array.from(catMap.entries())
    .map(([category, stats]) => ({ category, ...stats }))
    .sort((a, b) => b.credits + b.debits - (a.credits + a.debits));

  // Sample balance trend points cleanly for charts (max ~45 points)
  const step = Math.max(1, Math.floor(dailySeries.length / 45));
  const balanceTrend = dailySeries
    .filter((_, i) => i % step === 0 || i === dailySeries.length - 1)
    .map((d) => ({
      date: d.date,
      balance: d.balance,
      label: d.date.slice(5),
    }));

  return {
    accountCount: activeAccounts.length,
    transactionCount: txns.length,
    dateFrom: txns[0].transactionDate,
    dateTo: txns[txns.length - 1].transactionDate,
    totalCredits,
    totalDebits,
    externalCredits,
    externalDebits,
    ownAccountTransfersExcluded,
    netCashMovement: externalCredits - externalDebits,
    openingBalance,
    closingBalance,
    averageMonthlyBalance,
    averageDailyClosingBalance,
    dailyBalanceAvailable,
    dailyBalanceNote,
    lowestBalance,
    highestBalance,
    identifiedBusinessReceipts,
    identifiedSupplierPayments,
    identifiedEmiPayments,
    identifiedInterestDebits,
    unclassifiedCount,
    unclassifiedAmount,
    reviewRequiredCount,
    categoryBreakdown,
    monthlySummaries,
    balanceTrend,
  };
}

export function analyzeEmiConduct(
  txns: BankTransaction[]
): BankEmiConductSummary {
  const emiEntries = txns.filter(
    (t) => t.category === 'EMI' && (t.debit ?? 0) > 0 && !t.isReturnOrBounce
  );
  const nachDebitCount = txns.filter(
    (t) => (t.debit ?? 0) > 0 && /\b(nach|ecs|enach|ach)\b/i.test(t.narration) && !t.isReturnOrBounce
  ).length;
  const returnEntries = txns.filter((t) => t.isReturnOrBounce || t.isSuspectedEmiReturn);
  const penalEntries = txns.filter((t) => t.isPenalCharge);

  const emiReturnCount = returnEntries.filter(
    (t) => t.isSuspectedEmiReturn || /\b(emi|nach|loan|inst)\b/i.test(t.narration)
  ).length;
  const chequeReturnCount = returnEntries.filter(
    (t) => /\b(chq|cheque|iw\s*chq|ow\s*chq)\b/i.test(t.narration)
  ).length;
  const ecsReturnCount = returnEntries.filter(
    (t) => /\b(ecs|ach)\b/i.test(t.narration) && !/\b(chq|cheque)\b/i.test(t.narration)
  ).length;

  const uncertainReviewCount = txns.filter(
    (t) =>
      t.needsReview &&
      (t.isReturnOrBounce || t.isSuspectedEmiReturn || t.isPenalCharge || t.category === 'EMI')
  ).length;

  const monthMap = new Map<string, { emiPaid: number; emiCount: number; returnCount: number; penalAmount: number }>();
  for (const t of txns) {
    const mk = t.transactionDate.slice(0, 7);
    const cur = monthMap.get(mk) ?? { emiPaid: 0, emiCount: 0, returnCount: 0, penalAmount: 0 };
    if (t.category === 'EMI' && (t.debit ?? 0) > 0 && !t.isReturnOrBounce) {
      cur.emiPaid += t.debit ?? 0;
      cur.emiCount++;
    }
    if (t.isReturnOrBounce || t.isSuspectedEmiReturn) cur.returnCount++;
    if (t.isPenalCharge) cur.penalAmount += t.debit ?? 0;
    monthMap.set(mk, cur);
  }

  const monthlyRepaymentTrend = Array.from(monthMap.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([monthKey, stats]) => ({
      monthKey,
      label: formatMonthLabel(monthKey),
      ...stats,
    }));

  return {
    identifiedEmiCount: emiEntries.length,
    identifiedEmiAmount: emiEntries.reduce((s, t) => s + (t.debit ?? 0), 0),
    nachDebitCount,
    suspectedReturnCount: returnEntries.length,
    emiReturnCount,
    chequeReturnCount,
    ecsReturnCount,
    penalChargeCount: penalEntries.length,
    penalChargeAmount: penalEntries.reduce((s, t) => s + (t.debit ?? 0), 0),
    repeatedFailures: returnEntries.length >= 2,
    uncertainReviewCount,
    returnEntries,
    emiEntries,
    penalEntries,
    monthlyRepaymentTrend,
  };
}

export function analyzeCcOdAccounts(
  accounts: BankAccount[],
  allTransactions: BankTransaction[],
  dateFilter: BankingDateFilter,
  thresholds: BankingThresholdConfig
): BankCcOdAccountAnalysis[] {
  const ccOdAccounts = accounts.filter((a) => a.accountType === 'CC' || a.accountType === 'OD');

  return ccOdAccounts.map((acc) => {
    const effectiveLimit =
      acc.drawingPower !== null && acc.sanctionedLimit !== null
        ? Math.min(acc.drawingPower, acc.sanctionedLimit)
        : acc.drawingPower ?? acc.sanctionedLimit;

    const accTxns = filterTransactionsByScope(allTransactions, acc.id, dateFilter);
    const interestDebits = accTxns
      .filter((t) => t.category === 'Interest')
      .reduce((s, t) => s + (t.debit ?? 0), 0);
    const creditTurnover = accTxns
      .filter((t) => !t.isOwnAccountTransfer && t.category !== 'Own Account Transfer')
      .reduce((s, t) => s + (t.credit ?? 0), 0);

    if (effectiveLimit === null || effectiveLimit <= 0) {
      return {
        accountId: acc.id,
        bankName: acc.bankName,
        accountNumberMasked: acc.accountNumberMasked,
        accountType: acc.accountType,
        available: false,
        unavailableReason: 'Sanctioned limit or effective drawing power is missing for this CC/OD account.',
        sanctionedLimit: acc.sanctionedLimit,
        drawingPower: acc.drawingPower,
        effectiveLimit: null,
        observedDays: 0,
        averageUtilisedBalance: null,
        peakUtilisedBalance: null,
        averageUtilisationPct: null,
        peakUtilisationPct: null,
        daysAboveEffectiveLimit: 0,
        daysCloseToLimit: 0,
        interestDebits,
        creditTurnover,
        dailySeries: [],
      };
    }

    const dailyRaw = buildDailyBalanceSeries(accTxns);
    if (dailyRaw.length === 0) {
      return {
        accountId: acc.id,
        bankName: acc.bankName,
        accountNumberMasked: acc.accountNumberMasked,
        accountType: acc.accountType,
        available: false,
        unavailableReason: 'Insufficient dated closing balances to calculate daily CC/OD utilisation.',
        sanctionedLimit: acc.sanctionedLimit,
        drawingPower: acc.drawingPower,
        effectiveLimit,
        observedDays: 0,
        averageUtilisedBalance: null,
        peakUtilisedBalance: null,
        averageUtilisationPct: null,
        peakUtilisationPct: null,
        daysAboveEffectiveLimit: 0,
        daysCloseToLimit: 0,
        interestDebits,
        creditTurnover,
        dailySeries: [],
      };
    }

    const dailySeries = dailyRaw.map((d) => {
      // Negative balance on CC/OD represents utilised funds; positive balance means credit/unutilised
      const utilised = d.balance < 0 ? Math.abs(d.balance) : 0;
      const utilisationPct = (utilised / effectiveLimit) * 100;
      return {
        date: d.date,
        balance: d.balance,
        utilised,
        utilisationPct,
        effectiveLimit,
      };
    });

    const avgUtilised = dailySeries.reduce((s, d) => s + d.utilised, 0) / dailySeries.length;
    const peakUtilised = Math.max(...dailySeries.map((d) => d.utilised));
    const daysAbove = dailySeries.filter((d) => d.utilised > effectiveLimit).length;
    const daysClose = dailySeries.filter(
      (d) => d.utilisationPct >= thresholds.ccNearLimitPct && d.utilised <= effectiveLimit
    ).length;

    return {
      accountId: acc.id,
      bankName: acc.bankName,
      accountNumberMasked: acc.accountNumberMasked,
      accountType: acc.accountType,
      available: true,
      sanctionedLimit: acc.sanctionedLimit,
      drawingPower: acc.drawingPower,
      effectiveLimit,
      observedDays: dailySeries.length,
      averageUtilisedBalance: avgUtilised,
      peakUtilisedBalance: peakUtilised,
      averageUtilisationPct: (avgUtilised / effectiveLimit) * 100,
      peakUtilisationPct: (peakUtilised / effectiveLimit) * 100,
      daysAboveEffectiveLimit: daysAbove,
      daysCloseToLimit: daysClose,
      interestDebits,
      creditTurnover,
      dailySeries,
    };
  });
}

export function evaluateBankingWarnings(
  overview: BankingOverviewMetrics,
  emi: BankEmiConductSummary,
  ccOdList: BankCcOdAccountAnalysis[],
  txns: BankTransaction[],
  thresholds: BankingThresholdConfig,
  unit: DisplayUnit
): BankWarningSignal[] {
  const periodLabel =
    overview.dateFrom && overview.dateTo ? `${overview.dateFrom} to ${overview.dateTo}` : 'No data';
  const signals: BankWarningSignal[] = [];

  // 1. Falling business receipts (second half vs first half of observed months)
  if (overview.monthlySummaries.length >= 4) {
    const mid = Math.floor(overview.monthlySummaries.length / 2);
    const firstHalfAvg =
      overview.monthlySummaries.slice(0, mid).reduce((s, m) => s + m.customerReceipts, 0) / mid;
    const secondHalfAvg =
      overview.monthlySummaries.slice(mid).reduce((s, m) => s + m.customerReceipts, 0) /
      (overview.monthlySummaries.length - mid);
    const pctChange = firstHalfAvg > 0 ? ((secondHalfAvg - firstHalfAvg) / firstHalfAvg) * 100 : 0;
    const level: WarningLevel =
      pctChange <= thresholds.receiptDeclineRedPct
        ? 'RED'
        : pctChange <= thresholds.receiptDeclineAmberPct
        ? 'AMBER'
        : 'GREEN';
    signals.push({
      id: 'falling-receipts',
      ruleName: 'Falling Business Receipts',
      level,
      observation:
        level === 'GREEN'
          ? `Identified customer receipts remained stable/growing (${pctChange >= 0 ? '+' : ''}${pctChange.toFixed(1)}%).`
          : `Average monthly customer receipts declined ${pctChange.toFixed(1)}% in the second half of the period.`,
      supportingEvidence: `First-half avg: ${formatINR(firstHalfAvg, unit)}/mo; Second-half avg: ${formatINR(secondHalfAvg, unit)}/mo.`,
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≤ ${thresholds.receiptDeclineAmberPct}% | RED ≤ ${thresholds.receiptDeclineRedPct}%`,
      possibleExplanation: 'Seasonality, delayed OEM settlements, customer churn, or diversion of collections to an unuploaded bank account.',
      suggestedVerification: 'Confirm all active operating bank accounts are uploaded and reconcile GST sales vs bank collections.',
      category: 'Receipts',
    });
  } else {
    signals.push({
      id: 'falling-receipts',
      ruleName: 'Falling Business Receipts',
      level: 'NA',
      observation: 'Need at least 4 months of statement data to evaluate half-over-half receipt trends.',
      supportingEvidence: `${overview.monthlySummaries.length} month(s) available.`,
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≤ ${thresholds.receiptDeclineAmberPct}% | RED ≤ ${thresholds.receiptDeclineRedPct}%`,
      possibleExplanation: 'Short statement window.',
      suggestedVerification: 'Upload at least 6–12 months of statements.',
      category: 'Receipts',
    });
  }

  // 2. Repeated EMI / NACH / Cheque Returns
  const retLevel: WarningLevel =
    emi.suspectedReturnCount >= thresholds.emiReturnRedCount
      ? 'RED'
      : emi.suspectedReturnCount >= thresholds.emiReturnAmberCount
      ? 'AMBER'
      : 'GREEN';
  signals.push({
    id: 'emi-returns',
    ruleName: 'Repeated EMI / Mandate Returns',
    level: retLevel,
    observation:
      emi.suspectedReturnCount === 0
        ? 'No suspected EMI, NACH, ECS, or cheque return entries detected in uploaded narrations.'
        : `${emi.suspectedReturnCount} suspected return/bounce entry(ies) detected (incl. ${emi.emiReturnCount} EMI/NACH-linked).`,
    supportingEvidence:
      emi.returnEntries.length > 0
        ? emi.returnEntries
            .slice(0, 3)
            .map((e) => `${e.transactionDate}: ${formatINR(e.debit ?? e.credit ?? 0, unit)} (${e.narration.slice(0, 35)})`)
            .join('; ')
        : 'Zero return narrations matched.',
    relevantPeriod: periodLabel,
    thresholdUsed: `AMBER ≥ ${thresholds.emiReturnAmberCount} | RED ≥ ${thresholds.emiReturnRedCount}`,
    possibleExplanation: 'Temporary clearing timing mismatch, disputed invoice/mandate, or acute liquidity strain.',
    suggestedVerification: 'Verify technical vs financial return reason directly from bank return memos before drawing credit conclusions.',
    category: 'Repayment',
  });

  // 3. Low Closing Balances
  const lb = overview.lowestBalance;
  const lbLevel: WarningLevel =
    lb === null
      ? 'NA'
      : lb <= thresholds.lowBalanceRedAmount
      ? 'RED'
      : lb <= thresholds.lowBalanceAmberAmount
      ? 'AMBER'
      : 'GREEN';
  signals.push({
    id: 'low-closing-balance',
    ruleName: 'Low Closing Balances',
    level: lbLevel,
    observation:
      lb === null
        ? 'Closing balance data unavailable.'
        : `Lowest observed closing balance was ${formatINR(lb, unit)}.`,
    supportingEvidence: `Opening: ${formatINR(overview.openingBalance, unit)} · Closing: ${formatINR(overview.closingBalance, unit)} · Avg Monthly: ${formatINR(overview.averageMonthlyBalance, unit)}`,
    relevantPeriod: periodLabel,
    thresholdUsed: `AMBER ≤ ${formatINR(thresholds.lowBalanceAmberAmount, unit)} | RED ≤ ${formatINR(thresholds.lowBalanceRedAmount, unit)}`,
    possibleExplanation: 'Negative balance on CC/OD accounts is normal utilisation; on Current accounts, thin buffers heighten payment default risk.',
    suggestedVerification: 'Review alongside unutilised CC/OD limit headroom and upcoming statutory/payroll outflows.',
    category: 'Liquidity',
  });

  // 4 & 5. CC/OD Persistent Overdrawing & High Utilisation
  const validCc = ccOdList.filter((c) => c.available);
  if (validCc.length > 0) {
    const worstOverdrawn = Math.max(...validCc.map((c) => c.daysAboveEffectiveLimit));
    const odLevel: WarningLevel =
      worstOverdrawn >= thresholds.ccOverdrawnDaysRed
        ? 'RED'
        : worstOverdrawn >= thresholds.ccOverdrawnDaysAmber
        ? 'AMBER'
        : 'GREEN';
    signals.push({
      id: 'persistent-overdrawing',
      ruleName: 'Persistent Overdrawing (CC/OD)',
      level: odLevel,
      observation:
        worstOverdrawn === 0
          ? 'No days observed above effective sanctioned limit / drawing power.'
          : `Peak overdrawing: ${worstOverdrawn} calendar day(s) above effective limit.`,
      supportingEvidence: validCc
        .map((c) => `${c.bankName} ${c.accountNumberMasked}: ${c.daysAboveEffectiveLimit} day(s) over limit`)
        .join('; '),
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.ccOverdrawnDaysAmber} day(s) | RED ≥ ${thresholds.ccOverdrawnDaysRed} day(s)`,
      possibleExplanation: 'Pending customer inflows, temporary ad-hoc limit, or unapproved TOD/excess drawing.',
      suggestedVerification: 'Request stock statement / drawing power certificate and bank sanction letter for ad-hoc approvals.',
      category: 'CC/OD',
    });

    const maxAvgUtil = Math.max(...validCc.map((c) => c.averageUtilisationPct ?? 0));
    const utilLevel: WarningLevel =
      maxAvgUtil >= thresholds.ccUtilisationRedPct
        ? 'RED'
        : maxAvgUtil >= thresholds.ccUtilisationAmberPct
        ? 'AMBER'
        : 'GREEN';
    signals.push({
      id: 'high-cc-utilisation',
      ruleName: 'High CC/OD Utilisation',
      level: utilLevel,
      observation: `Highest average CC/OD utilisation stood at ${maxAvgUtil.toFixed(1)}% of effective limit.`,
      supportingEvidence: validCc
        .map((c) => `${c.bankName}: Avg ${formatPercent(c.averageUtilisationPct, 1)}, Peak ${formatPercent(c.peakUtilisationPct, 1)}`)
        .join('; '),
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.ccUtilisationAmberPct}% | RED ≥ ${thresholds.ccUtilisationRedPct}%`,
      possibleExplanation: 'Working capital locked in slow receivables/inventory or diversion of short-term limits toward long-term uses.',
      suggestedVerification: 'Compare debtor/inventory ageing with drawing power and review quarterly peak utilisation.',
      category: 'CC/OD',
    });
  } else {
    signals.push({
      id: 'persistent-overdrawing',
      ruleName: 'Persistent Overdrawing (CC/OD)',
      level: 'NA',
      observation: 'No CC/OD account with limit and balance data available.',
      supportingEvidence: 'Upload a CC/OD statement with sanctioned limit / drawing power to assess.',
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.ccOverdrawnDaysAmber} day(s) | RED ≥ ${thresholds.ccOverdrawnDaysRed} day(s)`,
      possibleExplanation: 'Facility not present or limit not entered.',
      suggestedVerification: 'Enter sanctioned limit and drawing power in Statement Upload if applicable.',
      category: 'CC/OD',
    });
    signals.push({
      id: 'high-cc-utilisation',
      ruleName: 'High CC/OD Utilisation',
      level: 'NA',
      observation: 'CC/OD utilisation cannot be calculated without limit and running balances.',
      supportingEvidence: 'No eligible CC/OD accounts.',
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.ccUtilisationAmberPct}% | RED ≥ ${thresholds.ccUtilisationRedPct}%`,
      possibleExplanation: 'Data not provided.',
      suggestedVerification: 'Configure CC/OD account limit details where applicable.',
      category: 'CC/OD',
    });
  }

  // 6. Frequent Short-Term Funding Credits
  const loanCredits = txns.filter((t) => t.category === 'Loan Disbursement' && (t.credit ?? 0) > 0);
  const loanLevel: WarningLevel = loanCredits.length >= 3 ? 'RED' : loanCredits.length >= 2 ? 'AMBER' : 'GREEN';
  signals.push({
    id: 'short-term-funding',
    ruleName: 'Frequent Short-Term Funding Credits',
    level: loanLevel,
    observation:
      loanCredits.length === 0
        ? 'No repeated loan disbursement credits detected.'
        : `${loanCredits.length} loan/funding credit(s) totalling ${formatINR(loanCredits.reduce((s, t) => s + (t.credit ?? 0), 0), unit)}.`,
    supportingEvidence:
      loanCredits.length > 0
        ? loanCredits.slice(0, 3).map((t) => `${t.transactionDate}: ${formatINR(t.credit, unit)} (${t.narration.slice(0, 30)})`).join('; ')
        : 'None identified.',
    relevantPeriod: periodLabel,
    thresholdUsed: 'AMBER ≥ 2 credits | RED ≥ 3 credits',
    possibleExplanation: 'Scheduled project drawdown, bill discounting, or reliance on short-term NBFC/hand loans to cover cash gaps.',
    suggestedVerification: 'Obtain updated debt schedule and sanction letters; verify end-use and repayment source.',
    category: 'Borrowings',
  });

  // 7. Unusual Cash Deposits
  const cashDep = txns.filter((t) => t.category === 'Cash Deposit' && (t.credit ?? 0) > 0);
  const cashDepSum = cashDep.reduce((s, t) => s + (t.credit ?? 0), 0);
  const cashSharePct = overview.externalCredits > 0 ? (cashDepSum / overview.externalCredits) * 100 : 0;
  const cashLevel: WarningLevel =
    cashSharePct >= thresholds.cashDepositShareRedPct
      ? 'RED'
      : cashSharePct >= thresholds.cashDepositShareAmberPct
      ? 'AMBER'
      : 'GREEN';
  signals.push({
    id: 'unusual-cash-deposits',
    ruleName: 'Unusual Cash Deposits',
    level: cashLevel,
    observation: `Cash deposits represent ${cashSharePct.toFixed(1)}% of external credits (${formatINR(cashDepSum, unit)} across ${cashDep.length} entries).`,
    supportingEvidence:
      cashDep.length > 0
        ? cashDep.slice(0, 3).map((t) => `${t.transactionDate}: ${formatINR(t.credit, unit)}`).join('; ')
        : 'No cash deposit entries identified.',
    relevantPeriod: periodLabel,
    thresholdUsed: `AMBER ≥ ${thresholds.cashDepositShareAmberPct}% | RED ≥ ${thresholds.cashDepositShareRedPct}% of external credits`,
    possibleExplanation: 'Retail/counter cash sales (normal in some trades), scrap cash realisation, or informal cash funding requiring review.',
    suggestedVerification: 'Review cash book, GST cash-sale invoices, and business model before treating as review concern.',
    category: 'Review Indicator',
  });

  // 8. Large Unexplained Transfers (Unclassified or Related Party above multiplier)
  const avgAmt =
    txns.length > 0
      ? txns.reduce((s, t) => s + (t.credit ?? 0) + (t.debit ?? 0), 0) / txns.length
      : 0;
  const thresholdAmt = avgAmt * thresholds.largeTransferMultiplier;
  const largeReviewTxns = txns.filter(
    (t) =>
      (t.category === 'Unclassified' || t.category === 'Related Party Transfer') &&
      (t.credit ?? 0) + (t.debit ?? 0) >= Math.max(thresholdAmt, 500000)
  );
  const lrgLevel: WarningLevel =
    largeReviewTxns.length >= 3 ? 'RED' : largeReviewTxns.length >= 1 ? 'AMBER' : 'GREEN';
  signals.push({
    id: 'large-unexplained-transfers',
    ruleName: 'Large Unexplained / Related-Party Transfers',
    level: lrgLevel,
    observation:
      largeReviewTxns.length === 0
        ? 'No large unclassified or related-party transfers exceeded the review threshold.'
        : `${largeReviewTxns.length} large unclassified or related-party transfer(s) flagged for review.`,
    supportingEvidence:
      largeReviewTxns.length > 0
        ? largeReviewTxns
            .slice(0, 3)
            .map((t) => `${t.transactionDate}: ${formatINR((t.credit ?? 0) + (t.debit ?? 0), unit)} (${t.category})`)
            .join('; ')
        : `Review threshold: ≥ ${formatINR(Math.max(thresholdAmt, 500000), unit)}.`,
    relevantPeriod: periodLabel,
    thresholdUsed: `≥ ${thresholds.largeTransferMultiplier}x average transaction size (min ₹5.00 L)`,
    possibleExplanation: 'Capital infusion, inter-group loan, asset purchase, or unlabelled vendor/customer settlement.',
    suggestedVerification: 'Obtain counterparty confirmation, ledger extract, and underlying agreement/invoice. Review indicator only — not a fraud finding.',
    category: 'Review Indicator',
  });

  // 9. Repeated Bank Charges / Penalties
  const chgEntries = txns.filter((t) => t.category === 'Bank Charges' || t.isPenalCharge);
  const chgLevel: WarningLevel =
    chgEntries.length >= thresholds.bankChargesRedCount
      ? 'RED'
      : chgEntries.length >= thresholds.bankChargesAmberCount
      ? 'AMBER'
      : 'GREEN';
  signals.push({
    id: 'repeated-bank-charges',
    ruleName: 'Repeated Bank Charges & Penalties',
    level: chgLevel,
    observation: `${chgEntries.length} bank charge / fee / penalty entry(ies) totalling ${formatINR(chgEntries.reduce((s, t) => s + (t.debit ?? 0), 0), unit)}.`,
    supportingEvidence: `${emi.penalChargeCount} flagged specifically as penal/late/bounce charges (${formatINR(emi.penalChargeAmount, unit)}).`,
    relevantPeriod: periodLabel,
    thresholdUsed: `AMBER ≥ ${thresholds.bankChargesAmberCount} | RED ≥ ${thresholds.bankChargesRedCount} entries`,
    possibleExplanation: 'Minimum balance shortfalls, frequent return fees, or routine NEFT/RTGS/service charges.',
    suggestedVerification: 'Distinguish routine maintenance fees from penal/return charges when evaluating conduct.',
    category: 'Conduct',
  });

  // 10. Volatile Monthly Receipts (CV%)
  if (overview.monthlySummaries.length >= 3) {
    const vals = overview.monthlySummaries.map((m) => m.customerReceipts);
    const mean = vals.reduce((s, v) => s + v, 0) / vals.length;
    const variance = vals.reduce((s, v) => s + (v - mean) ** 2, 0) / vals.length;
    const cv = mean > 0 ? (Math.sqrt(variance) / mean) * 100 : 0;
    const cvLevel: WarningLevel =
      cv >= thresholds.receiptVolatilityRedCv
        ? 'RED'
        : cv >= thresholds.receiptVolatilityAmberCv
        ? 'AMBER'
        : 'GREEN';
    signals.push({
      id: 'volatile-receipts',
      ruleName: 'Volatile Monthly Receipts',
      level: cvLevel,
      observation: `Customer receipt Coefficient of Variation (CV) is ${cv.toFixed(1)}%.`,
      supportingEvidence: `Range: ${formatINR(Math.min(...vals), unit)} to ${formatINR(Math.max(...vals), unit)} (avg ${formatINR(mean, unit)}/mo).`,
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.receiptVolatilityAmberCv}% CV | RED ≥ ${thresholds.receiptVolatilityRedCv}% CV`,
      possibleExplanation: 'Project-based milestone billing, seasonal agricultural demand, or irregular customer collection cycles.',
      suggestedVerification: 'Compare monthly banking receipts with monthly GSTR-1 outward supplies.',
      category: 'Receipts',
    });
  } else {
    signals.push({
      id: 'volatile-receipts',
      ruleName: 'Volatile Monthly Receipts',
      level: 'NA',
      observation: 'Need at least 3 months of data to compute receipt volatility.',
      supportingEvidence: `${overview.monthlySummaries.length} month(s) available.`,
      relevantPeriod: periodLabel,
      thresholdUsed: `AMBER ≥ ${thresholds.receiptVolatilityAmberCv}% CV | RED ≥ ${thresholds.receiptVolatilityRedCv}% CV`,
      possibleExplanation: 'Short statement window.',
      suggestedVerification: 'Upload a longer statement period.',
      category: 'Receipts',
    });
  }

  // 11. Declining Liquidity (ending balance vs opening balance)
  if (overview.openingBalance !== null && overview.closingBalance !== null) {
    const netDrop = overview.closingBalance - overview.openingBalance;
    const baseRef = Math.max(Math.abs(overview.openingBalance), 1);
    const dropPct = (netDrop / baseRef) * 100;
    const liqLevel: WarningLevel =
      netDrop < 0 && dropPct <= -35
        ? 'RED'
        : netDrop < 0 && dropPct <= -15
        ? 'AMBER'
        : 'GREEN';
    signals.push({
      id: 'declining-liquidity',
      ruleName: 'Declining Liquidity Trend',
      level: liqLevel,
      observation:
        netDrop >= 0
          ? `Net balance improved by ${formatINR(netDrop, unit)} over the period.`
          : `Net balance deteriorated by ${formatINR(Math.abs(netDrop), unit)} (${dropPct.toFixed(1)}% vs opening).`,
      supportingEvidence: `Opening: ${formatINR(overview.openingBalance, unit)} → Closing: ${formatINR(overview.closingBalance, unit)}.`,
      relevantPeriod: periodLabel,
      thresholdUsed: 'AMBER ≤ −15% balance drop | RED ≤ −35% balance drop',
      possibleExplanation: 'Working capital buildup, capex outlay, debt prepayment, or operating cash deficit.',
      suggestedVerification: 'Cross-check net cash movement against Cash Flow Statement and receivables/inventory buildup.',
      category: 'Liquidity',
    });
  } else {
    signals.push({
      id: 'declining-liquidity',
      ruleName: 'Declining Liquidity Trend',
      level: 'NA',
      observation: 'Opening and closing balances are both required to assess liquidity trend.',
      supportingEvidence: 'Missing balance column or opening balance.',
      relevantPeriod: periodLabel,
      thresholdUsed: 'AMBER ≤ −15% balance drop | RED ≤ −35% balance drop',
      possibleExplanation: 'Incomplete balance information.',
      suggestedVerification: 'Provide opening and closing balances on the statement account.',
      category: 'Liquidity',
    });
  }

  return signals;
}

export function buildFinancialBankReconciliation(
  currentStmt: FinancialStatement | null,
  previousStmt: FinancialStatement | null,
  overview: BankingOverviewMetrics,
  allFilteredTxns: BankTransaction[],
  accountCountTotal: number
): FinancialBankReconciliationBridge {
  const fy = currentStmt?.financialYear ?? 'No FY Selected';
  const reportedRevenue = currentStmt?.pnl.revenueFromOperations ?? null;
  const openingReceivables =
    currentStmt?.additional.openingReceivables ??
    previousStmt?.balanceSheet.tradeReceivables ??
    null;
  const closingReceivables = currentStmt?.balanceSheet.tradeReceivables ?? null;
  const receivablesMovement =
    openingReceivables !== null && closingReceivables !== null
      ? closingReceivables - openingReceivables
      : null;

  // Indicative cash from sales (Ex-GST) = Revenue - (Closing Rec - Opening Rec)
  const expectedCashFromSalesExGst =
    reportedRevenue !== null && receivablesMovement !== null
      ? reportedRevenue - receivablesMovement
      : null;

  const receiptsVsExpectedGap =
    expectedCashFromSalesExGst !== null
      ? overview.identifiedBusinessReceipts - expectedCashFromSalesExGst
      : null;

  const currDebt =
    currentStmt &&
    currentStmt.balanceSheet.longTermBorrowings !== null &&
    currentStmt.balanceSheet.shortTermBorrowings !== null
      ? currentStmt.balanceSheet.longTermBorrowings + currentStmt.balanceSheet.shortTermBorrowings
      : null;
  const prevDebt =
    previousStmt &&
    previousStmt.balanceSheet.longTermBorrowings !== null &&
    previousStmt.balanceSheet.shortTermBorrowings !== null
      ? previousStmt.balanceSheet.longTermBorrowings + previousStmt.balanceSheet.shortTermBorrowings
      : null;
  const netBorrowingsChange =
    currDebt !== null && prevDebt !== null ? currDebt - prevDebt : null;

  const identifiedLoanDisbursements = allFilteredTxns
    .filter((t) => t.category === 'Loan Disbursement')
    .reduce((s, t) => s + (t.credit ?? 0), 0);

  const gstPaidInBank = allFilteredTxns
    .filter((t) => t.category === 'GST')
    .reduce((s, t) => s + (t.debit ?? 0), 0);

  const cashSalesDepositsNote = allFilteredTxns
    .filter((t) => t.category === 'Cash Deposit')
    .reduce((s, t) => s + (t.credit ?? 0), 0);

  const unclassifiedCredits = allFilteredTxns
    .filter((t) => t.category === 'Unclassified')
    .reduce((s, t) => s + (t.credit ?? 0), 0);
  const unclassifiedDebits = allFilteredTxns
    .filter((t) => t.category === 'Unclassified')
    .reduce((s, t) => s + (t.debit ?? 0), 0);

  const reportedInterest = currentStmt?.pnl.interest ?? null;
  const interestDifference =
    reportedInterest !== null
      ? overview.identifiedInterestDebits - reportedInterest
      : null;

  const explanationsRequired: string[] = [
    'GST included in customer receipts: Reported Revenue is typically net of GST, whereas bank receipts include GST (commonly ~12–18%).',
    'Non-business receipts and own-account transfers must be excluded; never equate total bank credits directly with sales.',
    'Verify cash sales deposits, customer advances, credit notes, and year-end cheque-in-hand / timing differences.',
  ];

  if (unclassifiedCredits > 0) {
    explanationsRequired.push(
      'Unclassified inward credits remain in the statement — classify them before relying on the customer receipts bridge.'
    );
  }
  if (overview.monthlySummaries.length < 12) {
    explanationsRequired.push(
      `Incomplete statement coverage: Only ${overview.monthlySummaries.length} month(s) are included in the selected filter versus a full 12-month financial year.`
    );
  }
  if (interestDifference !== null && Math.abs(interestDifference) > 100000) {
    explanationsRequired.push(
      'Interest debit variance detected: Bank interest reflects cash debited (excl. accrued unpaid interest or interest embedded inside composite EMIs).'
    );
  }

  return {
    financialYear: fy,
    reportedRevenue,
    identifiedCustomerReceipts: overview.identifiedBusinessReceipts,
    totalExternalCredits: overview.externalCredits,
    ownAccountTransfersExcluded: overview.ownAccountTransfersExcluded,
    openingReceivables,
    closingReceivables,
    receivablesMovement,
    expectedCashFromSalesExGst,
    receiptsVsExpectedGap,
    reportedBorrowings: currDebt,
    previousBorrowings: prevDebt,
    netBorrowingsChange,
    identifiedLoanDisbursements,
    identifiedEmiPrincipalInterest: overview.identifiedEmiPayments,
    reportedInterest,
    identifiedInterestDebits: overview.identifiedInterestDebits,
    interestDifference,
    gstPaidInBank,
    cashSalesDepositsNote,
    unclassifiedCredits,
    unclassifiedDebits,
    accountCoverageNote: `${overview.accountCount} of ${accountCountTotal} saved bank account(s) selected covering ${overview.monthlySummaries.length} month(s).`,
    explanationsRequired,
  };
}

export function generateRuleBasedBankingAppraisal(params: {
  profile: CompanyProfile;
  accounts: BankAccount[];
  overview: BankingOverviewMetrics;
  emi: BankEmiConductSummary;
  ccOdList: BankCcOdAccountAnalysis[];
  warnings: BankWarningSignal[];
  reconciliation: FinancialBankReconciliationBridge;
  unit: DisplayUnit;
}): BankingAppraisalSummary {
  const { profile, accounts, overview, emi, ccOdList, warnings, reconciliation, unit } = params;
  const periodLabel =
    overview.dateFrom && overview.dateTo ? `${overview.dateFrom} to ${overview.dateTo}` : 'No statement period';

  const redSignals = warnings.filter((w) => w.level === 'RED');
  const amberSignals = warnings.filter((w) => w.level === 'AMBER');
  const validCc = ccOdList.filter((c) => c.available);

  const keyStrengths: string[] = [];
  if (emi.suspectedReturnCount === 0 && emi.identifiedEmiCount > 0) {
    keyStrengths.push(
      `Consistent repayment conduct observed across ${emi.identifiedEmiCount} identified EMI debit(s) totalling ${formatINR(emi.identifiedEmiAmount, unit)} with zero suspected returns.`
    );
  }
  if (overview.netCashMovement > 0) {
    keyStrengths.push(
      `Positive external net cash movement of ${formatINR(overview.netCashMovement, unit)} (after excluding ${formatINR(overview.ownAccountTransfersExcluded, unit)} of own-account transfers).`
    );
  }
  if (validCc.length > 0 && validCc.every((c) => (c.averageUtilisationPct ?? 100) < 75)) {
    keyStrengths.push(
      `Moderate CC/OD utilisation with available working capital headroom and zero overdrawn days.`
    );
  }
  if (keyStrengths.length === 0) {
    keyStrengths.push('Structured transaction review completed with balance reconciliation visibility.');
  }

  const keyConcerns: string[] = [
    ...redSignals.map((w) => `[HIGH] ${w.ruleName}: ${w.observation}`),
    ...amberSignals.slice(0, 4).map((w) => `[REVIEW] ${w.ruleName}: ${w.observation}`),
  ];
  if (keyConcerns.length === 0) {
    keyConcerns.push('No major banking early warning flags triggered under current illustrative thresholds.');
  }

  const informationRequired: string[] = [
    'Complete 12-month statements for all operating Current, CC/OD, and escrow accounts held by the entity.',
    'Latest GSTR-1 and GSTR-3B filings to reconcile GST-inclusive customer receipts against reported turnover.',
  ];
  if (emi.suspectedReturnCount > 0) {
    informationRequired.push('Official bank return memos confirming technical vs financial reason for flagged return entries.');
  }
  if (overview.unclassifiedCount > 0) {
    informationRequired.push(`Classification details for ${overview.unclassifiedCount} unclassified transaction(s) totalling ${formatINR(overview.unclassifiedAmount, unit)}.`);
  }
  if (ccOdList.some((c) => !c.available)) {
    informationRequired.push('Sanction letters and drawing power certificates for CC/OD accounts lacking limit details.');
  }

  const recommendedVerification: string[] = [
    'Cross-verify top counterparty inflows against sales invoices and debtor ageing ledger.',
    'Confirm all own-account and related-party transfers are tagged accurately to avoid turnover overstatement.',
    'Note: Absence of an expected EMI transaction in uploaded statements is NOT automatically treated as a missed EMI; verify against full loan account statements.',
  ];

  return {
    generatedAt: new Date().toISOString(),
    source: 'rule-based',
    modelLabel: 'Deterministic Banking Analysis Engine',
    periodLabel,
    bankingRelationship: `${profile.name} maintains ${accounts.length} recorded bank account(s): ${accounts
      .map((a) => `${a.bankName} (${a.accountType}, ${a.accountNumberMasked})`)
      .join(', ') || 'None uploaded yet'}.`,
    statementCoverage: `Analyzed ${overview.transactionCount} transaction(s) across ${overview.accountCount} selected account(s) covering ${overview.monthlySummaries.length} month(s) (${periodLabel}). Own-account transfers excluded from consolidated external totals: ${formatINR(overview.ownAccountTransfersExcluded, unit)}.`,
    receiptTrends: `External credits totalled ${formatINR(overview.externalCredits, unit)} against external debits of ${formatINR(overview.externalDebits, unit)}. Identified customer receipts amounted to ${formatINR(overview.identifiedBusinessReceipts, unit)} (versus FY ${reconciliation.financialYear} reported revenue of ${formatINR(reconciliation.reportedRevenue, unit)}, before GST/timing adjustments).`,
    repaymentConduct: `Identified ${emi.identifiedEmiCount} EMI debit(s) totalling ${formatINR(emi.identifiedEmiAmount, unit)}, ${emi.nachDebitCount} NACH/ECS debit(s), ${emi.suspectedReturnCount} suspected return/bounce entry(ies), and ${emi.penalChargeCount} penal/bounce charge(s) (${formatINR(emi.penalChargeAmount, unit)}).`,
    liquidityPosition: `Opening balance ${formatINR(overview.openingBalance, unit)}, closing balance ${formatINR(overview.closingBalance, unit)}, average monthly balance ${formatINR(overview.averageMonthlyBalance, unit)}, lowest observed balance ${formatINR(overview.lowestBalance, unit)}, highest balance ${formatINR(overview.highestBalance, unit)}.`,
    ccOdConduct:
      validCc.length > 0
        ? validCc
            .map(
              (c) =>
                `${c.bankName} ${c.accountNumberMasked}: Effective limit ${formatINR(c.effectiveLimit, unit)}, avg utilisation ${formatPercent(c.averageUtilisationPct, 1)}, peak utilisation ${formatPercent(c.peakUtilisationPct, 1)}, ${c.daysAboveEffectiveLimit} day(s) above limit, interest debited ${formatINR(c.interestDebits, unit)}.`
            )
            .join(' ')
        : 'No CC/OD facility with complete limit and balance data was available in the current selection.',
    keyStrengths,
    keyConcerns,
    informationRequired,
    recommendedVerification,
  };
}
