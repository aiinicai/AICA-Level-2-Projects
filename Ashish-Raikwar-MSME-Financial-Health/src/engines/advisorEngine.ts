import {
  AdvisorNarrative,
  AgeingAnalysis,
  CashFlowSummary,
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../types/financial';
import { formatDays, formatINR, formatPercent, formatRatio } from '../utils/formatters';
import { ComputedRatioBundle } from './financialEngine';
import { summarizeWarningCounts } from './warningEngine';

export function generateRuleBasedNarrative(params: {
  profile: CompanyProfile;
  current: FinancialStatement;
  previous: FinancialStatement | null;
  bundle: ComputedRatioBundle;
  warnings: WarningSignal[];
  debtors: AgeingAnalysis;
  creditors: AgeingAnalysis;
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  unit: DisplayUnit;
}): AdvisorNarrative {
  const {
    profile,
    current,
    bundle,
    warnings,
    debtors,
    creditors,
    baseCashFlow,
    downsideCashFlow,
    unit,
  } = params;
  const c = bundle.rawCurrent;
  const counts = summarizeWarningCounts(warnings);

  const redWarnings = warnings.filter((w) => w.level === 'RED');
  const amberWarnings = warnings.filter((w) => w.level === 'AMBER');
  const greenWarnings = warnings.filter((w) => w.level === 'GREEN');

  const healthPosture =
    counts.red >= 3
      ? 'elevated financial stress requiring immediate management intervention'
      : counts.red > 0 || counts.amber >= 4
      ? 'moderate operational pressure with specific liquidity and repayment watchpoints'
      : 'broadly stable financial health with manageable monitoring items';

  const executiveSummary = `${profile.name} (${profile.industry}, ${profile.constitution}) recorded revenue of ${formatINR(current.pnl.revenueFromOperations, unit)} in ${current.financialYear}${c.revenueGrowth !== null ? ` (${c.revenueGrowth >= 0 ? '+' : ''}${formatPercent(c.revenueGrowth, 1)} YoY)` : ''}, generating EBITDA of ${formatINR(c.derivedPnL.ebitda, unit)} (${formatPercent(c.ebitdaMargin, 1)} margin) and PAT of ${formatINR(c.derivedPnL.pat, unit)} (${formatPercent(c.patMargin, 1)} margin). Rule-based screening flagged ${counts.red} High Concern (RED), ${counts.amber} Attention Required (AMBER), and ${counts.green} Healthy (GREEN) indicators, indicating ${healthPosture}.`;

  const keyStrengths: string[] = [];
  for (const w of greenWarnings.slice(0, 5)) {
    keyStrengths.push(`${w.ruleName}: ${w.reasonForWarning}`);
  }
  if (keyStrengths.length === 0) {
    keyStrengths.push('No warning indicators met healthy thresholds in the current period; stabilize baseline liquidity first.');
  }

  const financialWeaknesses: string[] = [];
  for (const w of [...redWarnings, ...amberWarnings].slice(0, 6)) {
    financialWeaknesses.push(`${w.ruleName} [${w.level}]: ${w.reasonForWarning}`);
  }
  if (financialWeaknesses.length === 0) {
    financialWeaknesses.push('No material threshold breaches detected across configured early warning rules.');
  }

  const liquidityConcerns: string[] = [
    `Current Ratio stands at ${formatRatio(c.currentRatio)} and Quick Ratio at ${formatRatio(c.quickRatio)} with Net Working Capital of ${formatINR(c.nwc, unit)}.`,
    `Closing Cash & Bank balance is ${formatINR(current.balanceSheet.cashAndBank, unit)}. Under the 13-week Base Case forecast, minimum cash balance reaches ${formatINR(baseCashFlow.minimumCashBalance, unit)}${baseCashFlow.firstDeficitWeek ? ` with first deficit in Week ${baseCashFlow.firstDeficitWeek} (max gap ${formatINR(baseCashFlow.maximumFundingGap, unit)})` : ' with no deficit projected'}.`,
    `Under the Downside Case assumption, minimum cash reaches ${formatINR(downsideCashFlow.minimumCashBalance, unit)}${downsideCashFlow.firstDeficitWeek ? ` (first deficit Week ${downsideCashFlow.firstDeficitWeek}, peak funding gap ${formatINR(downsideCashFlow.maximumFundingGap, unit)})` : ''}.`,
  ];

  const workingCapitalIssues: string[] = [
    `Cash Conversion Cycle is ${formatDays(c.ccc)} — Receivable Days: ${formatDays(c.receivableDays)}${c.recApprox ? ' (closing approx.)' : ''}, Inventory Days: ${formatDays(c.inventoryDays)}${c.invApprox ? ' (closing approx.)' : ''}, Payable Days: ${formatDays(c.payableDays)}${c.payApprox ? ' (closing approx.)' : ''}.`,
    `Debtors ageing totals ${formatINR(debtors.totalOutstanding, unit)} with ${formatINR(debtors.totalOverdue, unit)} (${formatPercent(debtors.overduePct, 1)}) past due date. Top 5 customers represent ${formatPercent(debtors.top5ConcentrationPct, 1)} of total receivables.`,
    `Creditors ageing totals ${formatINR(creditors.totalOutstanding, unit)} with ${formatINR(creditors.totalOverdue, unit)} (${formatPercent(creditors.overduePct, 1)}) overdue. Top 5 suppliers account for ${formatPercent(creditors.top5ConcentrationPct, 1)} of payables.`,
  ];

  const repaymentCapacity: string[] = [
    `Total interest-bearing debt stands at ${formatINR(c.derivedBS.totalDebt, unit)} against Net Worth of ${formatINR(c.derivedBS.netWorth, unit)} (Debt/Equity: ${formatRatio(c.debtToEquity)}, TOL/TNW: ${formatRatio(c.tolToTnw)}).`,
    `Interest Coverage (EBIT / Interest) is ${formatRatio(c.interestCoverage)} and cash-accrual DSCR is ${formatRatio(c.dscr)} based on accruals of ${formatINR(c.dscrNum, unit)} versus total debt service of ${formatINR(c.dscrDen, unit)}.`,
  ];

  const immediateActions: string[] = [];
  for (const w of redWarnings) {
    immediateActions.push(`[Priority] ${w.ruleName}: ${w.suggestedAction}`);
  }
  if (debtors.totalOverdue > 0) {
    immediateActions.push(
      `Initiate structured collection follow-up on ${formatINR(debtors.totalOverdue, unit)} of overdue customer invoices starting with the highest-ageing accounts.`
    );
  }
  if (baseCashFlow.firstDeficitWeek || downsideCashFlow.firstDeficitWeek) {
    immediateActions.push(
      `Pre-arrange contingency liquidity or align supplier payment milestones ahead of projected cash pressure week.`
    );
  }
  if (immediateActions.length === 0) {
    immediateActions.push('Maintain monthly working capital reviews and keep bank covenants documented.');
  }

  const mediumTermActions: string[] = [
    'Review pricing, product-mix margins, and annual vendor contracts to safeguard operating profitability.',
    'Align long-term capital expenditure with internal accruals or dedicated term debt rather than short-term working capital lines.',
    'Reduce single-customer and single-supplier concentration risk where top-5 share exceeds 60%.',
  ];

  const additionalInfoRequired: string[] = [];
  if (c.derivedPnL.missingFields.length > 0 || c.derivedBS.missingFields.length > 0) {
    additionalInfoRequired.push(
      `Complete missing statement fields: ${Array.from(new Set([...c.derivedPnL.missingFields, ...c.derivedBS.missingFields])).join(', ')}.`
    );
  }
  if (c.recApprox || c.invApprox || c.payApprox) {
    additionalInfoRequired.push(
      'Supply opening balances for receivables, inventory, and payables to replace closing-balance turnover approximations with average balances.'
    );
  }
  if (debtors.isReconciled === false) {
    additionalInfoRequired.push(
      `Reconcile debtor ageing variance of ${formatINR(debtors.reconciliationVariance, unit)} against Balance Sheet Trade Receivables.`
    );
  }
  if (creditors.isReconciled === false) {
    additionalInfoRequired.push(
      `Reconcile creditor ageing variance of ${formatINR(creditors.reconciliationVariance, unit)} against Balance Sheet Trade Payables.`
    );
  }
  additionalInfoRequired.push(
    'Sanctioned working capital drawing power statements, monthly GST turnover returns, and lender repayment schedules for deeper verification.'
  );

  return {
    generatedAt: new Date().toISOString(),
    source: 'rule-based',
    modelLabel: 'Deterministic Rule-Based Engine',
    financialYear: current.financialYear,
    executiveSummary,
    keyStrengths,
    financialWeaknesses,
    liquidityConcerns,
    workingCapitalIssues,
    repaymentCapacity,
    immediateActions,
    mediumTermActions,
    additionalInfoRequired,
  };
}
