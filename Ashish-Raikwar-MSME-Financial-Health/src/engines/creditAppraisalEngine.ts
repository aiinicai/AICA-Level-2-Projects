import {
  BankCcOdAccountAnalysis,
  BankEmiConductSummary,
  BankingOverviewMetrics,
} from '../types/banking';
import {
  AgeingAnalysis,
  CashFlowSummary,
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../types/financial';
import {
  CreditAppraisalReport,
  CreditAppraisalRiskItem,
  CreditAppraisalSectionKey,
  CreditRecommendationOutcome,
  ReconciliationDatasetResult,
} from '../types/reconciliation';
import { ComputedRatioBundle, deriveBalanceSheet } from './financialEngine';
import { formatDateIN, formatDays, formatINR, formatPercent, formatRatio } from '../utils/formatters';

function getRatio(bundle: ComputedRatioBundle | null, id: string): number | null {
  return bundle?.ratios.find((r) => r.id === id)?.currentValue ?? null;
}

export function determinePreliminaryOutcome(params: {
  hasFinancials: boolean;
  hasBanking: boolean;
  warningSignals: WarningSignal[];
  reconciliation: ReconciliationDatasetResult;
  emi: BankEmiConductSummary;
  downsideCashFlow: CashFlowSummary;
}): CreditRecommendationOutcome {
  const { hasFinancials, hasBanking, warningSignals, reconciliation, emi, downsideCashFlow } = params;
  if (!hasFinancials || !hasBanking || !reconciliation.isFullYearCoverage) {
    return 'Information Incomplete';
  }
  const redFin = warningSignals.filter((w) => w.level === 'RED').length;
  const redCross = reconciliation.crossObservations.filter((o) => o.level === 'RED').length;
  const hasSeriousBanking = emi.suspectedReturnCount >= 2 || redCross > 0;
  if (redFin >= 2 || hasSeriousBanking || (downsideCashFlow.firstDeficitWeek !== null && downsideCashFlow.firstDeficitWeek <= 6)) {
    return 'Concerns Identified';
  }
  if (
    redFin === 1 ||
    reconciliation.salesBridge.status === 'Review Required' ||
    reconciliation.borrowingsBridge.status === 'Review Required' ||
    reconciliation.kpis.outstandingVerificationCount > 0 ||
    warningSignals.some((w) => w.level === 'AMBER')
  ) {
    return 'Further Review Required';
  }
  return 'Financial Position Appears Stable';
}

export function generateRuleBasedCreditAppraisal(params: {
  profile: CompanyProfile;
  currentStmt: FinancialStatement | null;
  previousStmt: FinancialStatement | null;
  ratioBundle: ComputedRatioBundle | null;
  warningSignals: WarningSignal[];
  debtors: AgeingAnalysis;
  creditors: AgeingAnalysis;
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  bankingOverview: BankingOverviewMetrics;
  emi: BankEmiConductSummary;
  ccOdList: BankCcOdAccountAnalysis[];
  reconciliation: ReconciliationDatasetResult;
  unit: DisplayUnit;
  version: number;
  analystName?: string;
}): CreditAppraisalReport {
  const {
    profile,
    currentStmt,
    previousStmt,
    ratioBundle,
    warningSignals,
    debtors,
    creditors,
    baseCashFlow,
    downsideCashFlow,
    bankingOverview,
    emi,
    ccOdList,
    reconciliation,
    unit,
    version,
    analystName = '',
  } = params;

  const fy = currentStmt?.financialYear ?? profile.financialYear;
  const currBs = currentStmt ? deriveBalanceSheet(currentStmt.balanceSheet) : null;
  const prevBs = previousStmt ? deriveBalanceSheet(previousStmt.balanceSheet) : null;

  const rev = currentStmt?.pnl.revenueFromOperations ?? null;
  const prevRev = previousStmt?.pnl.revenueFromOperations ?? null;
  const ebitda = ratioBundle?.currentDerivedPnL.ebitda ?? null;
  const pat = ratioBundle?.currentDerivedPnL.pat ?? null;
  const prevPat = ratioBundle?.previousDerivedPnL?.pat ?? null;
  const netWorth = currBs?.netWorth ?? null;
  const totalDebt = currBs?.totalDebt ?? null;
  const currentRatio = getRatio(ratioBundle, 'current-ratio');
  const debtEquity = getRatio(ratioBundle, 'debt-equity');
  const dscr = getRatio(ratioBundle, 'dscr');
  const icr = getRatio(ratioBundle, 'interest-coverage');
  const ebitdaMargin = getRatio(ratioBundle, 'ebitda-margin');
  const patMargin = getRatio(ratioBundle, 'pat-margin');
  const recDays = getRatio(ratioBundle, 'receivable-days');
  const invDays = getRatio(ratioBundle, 'inventory-days');
  const payDays = getRatio(ratioBundle, 'payable-days');
  const cccDays = getRatio(ratioBundle, 'ccc');

  const validCc = ccOdList.filter((c) => c.available);
  const peakCc = validCc.length > 0 ? Math.max(...validCc.map((c) => c.peakUtilisationPct ?? 0)) : null;

  const outcome = determinePreliminaryOutcome({
    hasFinancials: Boolean(currentStmt),
    hasBanking: bankingOverview.transactionCount > 0,
    warningSignals,
    reconciliation,
    emi,
    downsideCashFlow,
  });

  // A. Executive Credit View
  const redFinCount = warningSignals.filter((w) => w.level === 'RED').length;
  const amberFinCount = warningSignals.filter((w) => w.level === 'AMBER').length;
  const executiveView = [
    `${profile.name} (${profile.constitution}, ${profile.industry}, ${profile.state}) has been evaluated for ${fy} alongside bank statement coverage of ${reconciliation.periodLabel} (${reconciliation.coveredMonths} month(s)).`,
    `Financial position shows Revenue of ${formatINR(rev, unit)}, EBITDA of ${formatINR(ebitda, unit)} (${formatPercent(ebitdaMargin)}), PAT of ${formatINR(pat, unit)}, Net Worth of ${formatINR(netWorth, unit)}, and Total Debt of ${formatINR(totalDebt, unit)}.`,
    `Repayment coverage stands at DSCR ${formatRatio(dscr)} and Interest Coverage ${formatRatio(icr)}, with Current Ratio ${formatRatio(currentRatio)} and Debt/Equity ${formatRatio(debtEquity)}.`,
    `Banking conduct reflects ${bankingOverview.transactionCount} transaction(s), external credits of ${formatINR(bankingOverview.externalCredits, unit)}, ${emi.suspectedReturnCount} suspected return entry(ies), and ${validCc.length > 0 ? `peak CC/OD utilisation of ${formatPercent(peakCc, 1)}` : 'no eligible CC/OD limit series'}.`,
    `Early warning summary: ${redFinCount} High Concern and ${amberFinCount} Attention Required financial flags; ${reconciliation.kpis.outstandingVerificationCount} outstanding reconciliation verification item(s). Preliminary assessment: ${outcome}.`,
  ].join(' ');

  // B. Business Profile
  const businessProfile = [
    `Company Name: ${profile.name}. Constitution: ${profile.constitution}. Industry: ${profile.industry}. State: ${profile.state}.`,
    `Analysis Date: ${formatDateIN(profile.analysisDate)}. Financial Years Available: ${previousStmt ? `${previousStmt.financialYear} & ${fy}` : fy}.`,
    profile.description ? `Business Description: ${profile.description}` : 'Business Description: Not provided in Company Workspace.',
  ].join(' ');

  // C. Financial Performance
  const financialPerformance = [
    `Revenue from Operations moved from ${formatINR(prevRev, unit)} (${previousStmt?.financialYear ?? 'Prior FY unavailable'}) to ${formatINR(rev, unit)} (${fy}).`,
    `EBITDA was ${formatINR(ebitda, unit)} (${formatPercent(ebitdaMargin)} margin) and PAT was ${formatINR(pat, unit)} (${formatPercent(patMargin)} margin) compared to prior PAT of ${formatINR(prevPat, unit)}.`,
    `Net Worth stood at ${formatINR(netWorth, unit)} (prior: ${formatINR(prevBs?.netWorth, unit)}), Total Debt at ${formatINR(totalDebt, unit)} (Debt/Equity: ${formatRatio(debtEquity)}), Current Ratio at ${formatRatio(currentRatio)}, DSCR at ${formatRatio(dscr)}, and Interest Coverage at ${formatRatio(icr)}.`,
  ].join(' ');

  // D. Banking Conduct
  const bankingConduct = [
    `Statement scope: ${reconciliation.accountScopeLabel} covering ${reconciliation.periodLabel} (${reconciliation.coveredMonths} month(s)).`,
    `External credits (excl. own-account transfers of ${formatINR(reconciliation.excludedCreditsBreakdown.ownAccountTransfers, unit)}) totalled ${formatINR(bankingOverview.externalCredits, unit)}, with identified customer receipts of ${formatINR(bankingOverview.identifiedBusinessReceipts, unit)}.`,
    `Average monthly balance was ${formatINR(bankingOverview.averageMonthlyBalance, unit)} (${bankingOverview.dailyBalanceAvailable ? `avg daily closing balance: ${formatINR(bankingOverview.averageDailyClosingBalance, unit)}` : 'average daily closing balance unavailable'}).`,
    `EMI/repayment conduct recorded ${emi.identifiedEmiCount} EMI debit(s) (${formatINR(emi.identifiedEmiAmount, unit)}), ${emi.suspectedReturnCount} suspected return/bounce entry(ies), and ${emi.penalChargeCount} penal charge(s).`,
    `Unclassified entries: ${bankingOverview.unclassifiedCount} (${formatINR(bankingOverview.unclassifiedAmount, unit)}).`,
  ].join(' ');

  // E. Financial–Banking Reconciliation
  const reconciliationSummary = [
    `Sales vs Bank Receipts (${reconciliation.salesBridge.status}): Expected collections ${formatINR(reconciliation.salesBridge.expectedAmount, unit)} vs identified bank receipts ${formatINR(reconciliation.salesBridge.observedBankAmount, unit)}; explained ${formatINR(reconciliation.salesBridge.explainedDifference, unit)}; unexplained ${formatINR(reconciliation.salesBridge.unexplainedDifference, unit)}.`,
    `Purchases vs Supplier Payments (${reconciliation.purchasesBridge.status}): Expected ${formatINR(reconciliation.purchasesBridge.expectedAmount, unit)} vs bank payments ${formatINR(reconciliation.purchasesBridge.observedBankAmount, unit)}.`,
    `Borrowings (${reconciliation.borrowingsBridge.status}): Expected closing ${formatINR(reconciliation.borrowingsBridge.expectedAmount, unit)} vs BS closing ${formatINR(reconciliation.borrowingsBridge.observedBankAmount, unit)}; unexplained ${formatINR(reconciliation.borrowingsBridge.unexplainedDifference, unit)}.`,
    `Interest (${reconciliation.interestBridge.status}): Expected cash interest ${formatINR(reconciliation.interestBridge.expectedAmount, unit)} vs bank interest debits ${formatINR(reconciliation.interestBridge.observedBankAmount, unit)}; unexplained ${formatINR(reconciliation.interestBridge.unexplainedDifference, unit)}.`,
    `Pending verification items: ${reconciliation.kpis.outstandingVerificationCount}.`,
  ].join(' ');

  // F. Key Strengths
  const keyStrengths: string[] = [];
  if (dscr !== null && dscr >= 1.5) keyStrengths.push(`Healthy cash-accrual DSCR of ${formatRatio(dscr)} comfortably exceeds illustrative 1.50x benchmark.`);
  if (icr !== null && icr >= 3) keyStrengths.push(`Strong Interest Coverage of ${formatRatio(icr)} provides cushion for debt servicing.`);
  if (currentRatio !== null && currentRatio >= 1.33) keyStrengths.push(`Adequate short-term liquidity with Current Ratio of ${formatRatio(currentRatio)}.`);
  if (emi.suspectedReturnCount === 0 && emi.identifiedEmiCount > 0) keyStrengths.push(`Clean EMI repayment conduct across ${emi.identifiedEmiCount} observed debit(s) with zero suspected returns.`);
  if (currBs?.isReconciled === true) keyStrengths.push(`Balance Sheet for ${fy} reconciles to exact zero difference.`);
  if (keyStrengths.length === 0) keyStrengths.push('Structured multi-source review completed across financial, banking, ageing, and reconciliation records.');

  // G. Key Risks / Red Flags
  const keyRisks: CreditAppraisalRiskItem[] = [];
  for (const w of warningSignals.filter((s) => s.level === 'RED' || s.level === 'AMBER').slice(0, 6)) {
    keyRisks.push({
      id: `fin-${w.id}`,
      observation: `${w.ruleName}: ${w.riskDescription}`,
      supportingFigures: w.supportingFigures,
      relevantPeriod: fy,
      riskImplication: w.reasonForWarning,
      verificationRequired: 'Verify underlying ledger schedules and management explanation.',
      suggestedMitigation: w.suggestedAction,
      level: w.level,
    });
  }
  for (const c of reconciliation.crossObservations.filter((o) => o.level === 'RED' || o.level === 'AMBER')) {
    keyRisks.push({
      id: `cross-${c.id}`,
      observation: c.title,
      supportingFigures: c.supportingFigures,
      relevantPeriod: `${fy} / ${reconciliation.periodLabel}`,
      riskImplication: c.observation,
      verificationRequired: c.verificationRequired,
      suggestedMitigation: 'Obtain supporting statements and track quarterly covenants prior to credit decision.',
      level: c.level,
    });
  }
  if (keyRisks.length === 0) {
    keyRisks.push({
      id: 'routine-review',
      observation: 'No major automated financial or banking red flags triggered under current illustrative thresholds.',
      supportingFigures: `DSCR ${formatRatio(dscr)} | CR ${formatRatio(currentRatio)} | EMI Returns ${emi.suspectedReturnCount}`,
      relevantPeriod: fy,
      riskImplication: 'Ongoing monitoring remains essential for working capital swings and cut-off timing.',
      verificationRequired: 'Reconcile latest GST filings and unuploaded bank accounts if any.',
      suggestedMitigation: 'Continue standard quarterly financial and stock-statement review.',
      level: 'GREEN',
    });
  }

  // H. Repayment Capacity
  const cashAccrual =
    pat !== null &&
    currentStmt !== null &&
    currentStmt.pnl.depreciation !== null &&
    currentStmt.pnl.interest !== null
      ? pat + currentStmt.pnl.depreciation + currentStmt.pnl.interest
      : null;
  const scheduledDebtService =
    currentStmt !== null &&
    currentStmt.pnl.interest !== null &&
    currentStmt.additional.scheduledPrincipalRepayment !== null
      ? currentStmt.pnl.interest + currentStmt.additional.scheduledPrincipalRepayment
      : null;
  const repaymentCapacity = [
    `Methodology: Cash-Accrual DSCR = (PAT + Depreciation + Interest) / (Interest + Scheduled Principal Repayment); Interest Coverage = EBIT / Interest.`,
    `Cash Accrual: ${formatINR(cashAccrual, unit)} vs Scheduled Debt Service: ${formatINR(scheduledDebtService, unit)}, yielding DSCR ${formatRatio(dscr)} and Interest Coverage ${formatRatio(icr)}.`,
    `13-Week Liquidity Forecast: Base Case ends at ${formatINR(baseCashFlow.endingCash, unit)}; Downside Case ${downsideCashFlow.firstDeficitWeek ? `indicates a cash deficit starting Week ${downsideCashFlow.firstDeficitWeek} (peak funding gap ${formatINR(downsideCashFlow.maximumFundingGap, unit)})` : `remains positive (ending ${formatINR(downsideCashFlow.endingCash, unit)})`}.`,
  ].join(' ');

  // I. Working Capital Assessment
  const workingCapitalAssessment = [
    `Operating Cycle: Receivable Days ${formatDays(recDays)}, Inventory Days ${formatDays(invDays)}, Payable Days ${formatDays(payDays)}, Cash Conversion Cycle ${formatDays(cccDays)}.`,
    `Ageing Schedules: Debtors total ${formatINR(debtors.totalOutstanding, unit)} (${formatPercent(debtors.overduePct, 1)} overdue; Top-5 share ${formatPercent(debtors.top5ConcentrationPct, 1)}); Creditors total ${formatINR(creditors.totalOutstanding, unit)} (${formatPercent(creditors.overduePct, 1)} overdue).`,
    `Working Capital Funding Pressure: ${validCc.length > 0 ? `Peak CC/OD utilisation reached ${formatPercent(peakCc, 1)}.` : 'No CC/OD utilisation data loaded.'}`,
  ].join(' ');

  // J. Information Required
  const infoSet = new Set<string>([
    ...reconciliation.coverageLimitations,
    ...reconciliation.salesBridge.missingInformation.map((m) => `Sales reconciliation missing: ${m}`),
    ...reconciliation.borrowingsBridge.missingInformation.map((m) => `Borrowings reconciliation missing: ${m}`),
    ...reconciliation.interestBridge.missingInformation.map((m) => `Interest reconciliation missing: ${m}`),
  ]);
  if (emi.suspectedReturnCount > 0) infoSet.add('Official bank return memos for flagged EMI/NACH/cheque return entries.');
  if (bankingOverview.unclassifiedCount > 0) infoSet.add('Counterparty confirmation/narration details for unclassified bank transactions.');
  infoSet.add('Latest GSTR-1 / GSTR-3B returns to validate GST-inclusive collections versus reported turnover.');
  const informationRequired = Array.from(infoSet).slice(0, 12);

  // K. Suggested Credit Conditions
  const suggestedCreditConditions: string[] = [
    'Obtain updated 12-month statements for all active Current, CC/OD, and term loan accounts.',
    'Collect confirmed debtor and creditor ageing statements reconciled to Balance Sheet control totals.',
    'Verify existing loan sanction letters and principal repayment schedules for all term/NBFC facilities.',
    'Require monthly stock statements and drawing power certificates where CC/OD limits apply.',
    'Submit rolling 13-week cash flow projections if downside sensitivity shows funding gaps.',
  ];

  // M. Assumptions and Limitations
  const assumptionsAndLimitations: string[] = [
    'Deterministic calculations rely solely on figures entered or imported by the user; missing values are never silently treated as zero.',
    'Total bank credits are never equated directly to sales; own-account transfers, loan disbursements, and non-business credits are excluded.',
    'Threshold classifications (GREEN / AMBER / RED) are illustrative analytical guidelines, not statistical default probabilities or credit ratings.',
    'Management-provided financial statements and uploaded bank extracts are assumed authentic and have not been independently audited by this platform.',
    ...reconciliation.coverageLimitations,
  ];

  return {
    id: `appraisal-${profile.id}-${fy.replace(/[^a-z0-9]/gi, '')}-v${version}`,
    version,
    companyId: profile.id,
    financialYear: fy,
    bankingPeriodLabel: reconciliation.periodLabel,
    accountScopeLabel: reconciliation.accountScopeLabel,
    generatedAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    source: 'rule-based',
    modelLabel: 'Deterministic Rule-Based Credit Appraisal Engine',
    reviewStatus: 'Draft',
    analystName,
    executiveView,
    businessProfile,
    financialPerformance,
    bankingConduct,
    reconciliationSummary,
    keyStrengths,
    keyRisks,
    repaymentCapacity,
    workingCapitalAssessment,
    informationRequired,
    suggestedCreditConditions,
    preliminaryOutcome: outcome,
    analystFinalRecommendation: `${outcome} — subject to manual analyst verification and review of listed pending items. This platform does not automatically sanction or reject credit facilities.`,
    assumptionsAndLimitations,
    analystRemarks: '',
    editedSections: [],
    snapshot: {
      revenue: rev,
      prevRevenue: prevRev,
      ebitda,
      pat,
      netWorth,
      totalDebt,
      currentRatio,
      debtEquity,
      dscr,
      interestCoverage: icr,
      cccDays,
      externalCredits: bankingOverview.externalCredits,
      customerReceipts: bankingOverview.identifiedBusinessReceipts,
      avgMonthlyBalance: bankingOverview.averageMonthlyBalance,
      emiReturnCount: emi.suspectedReturnCount,
      peakCcUtilPct: peakCc,
      salesUnexplained: reconciliation.salesBridge.unexplainedDifference,
      borrowingUnexplained: reconciliation.borrowingsBridge.unexplainedDifference,
      interestUnexplained: reconciliation.interestBridge.unexplainedDifference,
      reconciliationSalesStatus: reconciliation.salesBridge.status,
      reconciliationBorrowingStatus: reconciliation.borrowingsBridge.status,
      reconciliationInterestStatus: reconciliation.interestBridge.status,
      baseEndingCash: baseCashFlow.endingCash,
      downsideFirstDeficitWeek: downsideCashFlow.firstDeficitWeek,
    },
  };
}

/**
 * Regenerate only specified sections while preserving all other analyst edits intact.
 */
export function mergeRegeneratedSections(
  existing: CreditAppraisalReport,
  fresh: CreditAppraisalReport,
  sections: CreditAppraisalSectionKey[]
): CreditAppraisalReport {
  const next: CreditAppraisalReport = {
    ...existing,
    updatedAt: new Date().toISOString(),
    editedSections: existing.editedSections.filter((s) => !sections.includes(s)),
  };
  for (const key of sections) {
    if (key === 'recommendation') {
      next.preliminaryOutcome = fresh.preliminaryOutcome;
      next.analystFinalRecommendation = fresh.analystFinalRecommendation;
    } else {
      (next as unknown as Record<string, unknown>)[key] =
        (fresh as unknown as Record<string, unknown>)[key];
    }
  }
  return next;
}
