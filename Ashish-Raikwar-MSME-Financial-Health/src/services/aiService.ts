import {
  AdvisorNarrative,
  AgeingAnalysis,
  CashFlowSummary,
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../types/financial';
import { ComputedRatioBundle } from '../engines/financialEngine';
import { formatDays, formatINR, formatPercent, formatRatio, UNIT_LABEL } from '../utils/formatters';

export interface ServerHealthStatus {
  status: string;
  geminiConfigured: boolean;
  model?: string;
}

export async function checkServerHealth(): Promise<ServerHealthStatus> {
  try {
    const res = await fetch('/api/health');
    if (!res.ok) return { status: 'unavailable', geminiConfigured: false };
    return (await res.json()) as ServerHealthStatus;
  } catch {
    return { status: 'unavailable', geminiConfigured: false };
  }
}

export async function requestGeminiAdvisor(params: {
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
}): Promise<AdvisorNarrative> {
  const {
    profile,
    current,
    previous,
    bundle,
    warnings,
    debtors,
    creditors,
    baseCashFlow,
    downsideCashFlow,
    unit,
  } = params;

  const factsPayload = {
    displayUnit: UNIT_LABEL[unit],
    currentYear: current.financialYear,
    previousYear: previous?.financialYear ?? null,
    highlights: {
      revenue: formatINR(current.pnl.revenueFromOperations, unit),
      revenueGrowth: formatPercent(bundle.rawCurrent.revenueGrowth, 2),
      ebitda: formatINR(bundle.currentDerivedPnL.ebitda, unit),
      ebitdaMargin: formatPercent(bundle.rawCurrent.ebitdaMargin, 2),
      pat: formatINR(bundle.currentDerivedPnL.pat, unit),
      patMargin: formatPercent(bundle.rawCurrent.patMargin, 2),
      totalDebt: formatINR(bundle.currentDerivedBS.totalDebt, unit),
      netWorth: formatINR(bundle.currentDerivedBS.netWorth, unit),
      cashAndBank: formatINR(current.balanceSheet.cashAndBank, unit),
      operatingCashFlow: formatINR(current.additional.operatingCashFlow, unit),
      nwc: formatINR(bundle.rawCurrent.nwc, unit),
      currentRatio: formatRatio(bundle.rawCurrent.currentRatio),
      quickRatio: formatRatio(bundle.rawCurrent.quickRatio),
      debtToEquity: formatRatio(bundle.rawCurrent.debtToEquity),
      tolToTnw: formatRatio(bundle.rawCurrent.tolToTnw),
      interestCoverage: formatRatio(bundle.rawCurrent.interestCoverage),
      dscr: formatRatio(bundle.rawCurrent.dscr),
      receivableDays: formatDays(bundle.rawCurrent.receivableDays),
      inventoryDays: formatDays(bundle.rawCurrent.inventoryDays),
      payableDays: formatDays(bundle.rawCurrent.payableDays),
      ccc: formatDays(bundle.rawCurrent.ccc),
      balanceSheetReconciled: bundle.currentDerivedBS.isReconciled,
    },
    warnings: warnings.map((w) => ({
      rule: w.ruleName,
      level: w.level,
      reason: w.reasonForWarning,
      threshold: w.thresholdUsed,
    })),
    debtors: {
      total: formatINR(debtors.totalOutstanding, unit),
      overdue: formatINR(debtors.totalOverdue, unit),
      overduePct: formatPercent(debtors.overduePct, 1),
      top5ConcentrationPct: formatPercent(debtors.top5ConcentrationPct, 1),
      varianceVsBS: formatINR(debtors.reconciliationVariance, unit),
    },
    creditors: {
      total: formatINR(creditors.totalOutstanding, unit),
      overdue: formatINR(creditors.totalOverdue, unit),
      overduePct: formatPercent(creditors.overduePct, 1),
      top5ConcentrationPct: formatPercent(creditors.top5ConcentrationPct, 1),
      varianceVsBS: formatINR(creditors.reconciliationVariance, unit),
    },
    cashFlow13Week: {
      baseMinCash: formatINR(baseCashFlow.minimumCashBalance, unit),
      baseFirstDeficitWeek: baseCashFlow.firstDeficitWeek,
      baseMaxGap: formatINR(baseCashFlow.maximumFundingGap, unit),
      downsideMinCash: formatINR(downsideCashFlow.minimumCashBalance, unit),
      downsideFirstDeficitWeek: downsideCashFlow.firstDeficitWeek,
      downsideMaxGap: formatINR(downsideCashFlow.maximumFundingGap, unit),
    },
    missingFields: Array.from(
      new Set([...bundle.currentDerivedPnL.missingFields, ...bundle.currentDerivedBS.missingFields])
    ),
  };

  const response = await fetch('/api/advisor', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      companyName: profile.name,
      industry: profile.industry,
      constitution: profile.constitution,
      financialYear: current.financialYear,
      unitLabel: UNIT_LABEL[unit],
      factsJson: JSON.stringify(factsPayload),
    }),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Server responded with HTTP ${response.status}`);
  }
  return data as AdvisorNarrative;
}

export interface ExtractedDocumentRow {
  fieldKey: string;
  label: string;
  extractedValue: number | null;
  confidence: 'high' | 'medium' | 'low';
  note: string;
}

export interface ExtractedDocumentResult {
  detectedFinancialYear: string;
  currencyUnitNote: string;
  rows: ExtractedDocumentRow[];
}

export async function requestDocumentExtraction(params: {
  file: File;
  userConsentConfirmed: boolean;
}): Promise<ExtractedDocumentResult> {
  if (!params.userConsentConfirmed) {
    throw new Error('Explicit user consent is required before uploading a document to Gemini.');
  }
  const allowed = ['application/pdf', 'image/jpeg', 'image/png'];
  if (!allowed.includes(params.file.type)) {
    throw new Error('Unsupported document type. Upload a PDF, JPG, or PNG file.');
  }
  if (params.file.size > 10 * 1024 * 1024) {
    throw new Error('Document exceeds the 10 MB size limit.');
  }

  const base64Data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const commaIdx = result.indexOf(',');
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
    };
    reader.onerror = () => reject(new Error('Failed to read uploaded file.'));
    reader.readAsDataURL(params.file);
  });

  const response = await fetch('/api/extract-document', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fileName: params.file.name,
      mimeType: params.file.type,
      base64Data,
      userConsentConfirmed: true,
    }),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Extraction failed (HTTP ${response.status})`);
  }
  return data as ExtractedDocumentResult;
}
