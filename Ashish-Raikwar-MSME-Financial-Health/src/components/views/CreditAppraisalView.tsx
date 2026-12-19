import React, { useMemo, useState } from 'react';
import {
  CheckCircle2,
  Download,
  Edit3,
  FilePlus2,
  Plus,
  Printer,
  RefreshCw,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  AgeingAnalysis,
  CashFlowSummary,
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../../types/financial';
import { BankingDateFilter, BankingFilterMode } from '../../types/banking';
import {
  CreditAppraisalReport,
  CreditAppraisalRiskItem,
  CreditAppraisalSectionKey,
  CreditRecommendationOutcome,
} from '../../types/reconciliation';
import {
  analyzeCcOdAccounts,
  analyzeEmiConduct,
  computeBankingOverview,
  DEFAULT_BANKING_THRESHOLDS,
  filterTransactionsByScope,
  formatMonthLabel,
  getAvailableMonths,
  getAvailableQuarters,
} from '../../engines/bankingAnalysisEngine';
import { ComputedRatioBundle } from '../../engines/financialEngine';
import {
  computeFinancialBankingReconciliation,
  createDefaultReconciliationDraft,
  makeReconciliationDraftKey,
} from '../../engines/reconciliationEngine';
import {
  generateRuleBasedCreditAppraisal,
  mergeRegeneratedSections,
} from '../../engines/creditAppraisalEngine';
import { requestAiCreditAppraisalNarrative } from '../../services/appraisalAiService';
import {
  buildReconciliationCsv,
  downloadCreditAppraisalPdf,
} from '../../services/reconciliationReportService';
import { ServerHealthStatus } from '../../services/aiService';
import { triggerTextDownload } from '../../services/storageService';
import { RiskBadge, SectionHeader } from '../shared/RiskBadge';
import {
  formatDateIN,
  formatINR,
  formatPercent,
  formatRatio,
  sanitizeText,
  UNIT_LABEL,
} from '../../utils/formatters';

function buildPeriodKey(dateFilter: BankingDateFilter): { key: string; label: string } {
  if (dateFilter.mode === 'monthly' && dateFilter.selectedMonth) {
    return {
      key: `M:${dateFilter.selectedMonth}`,
      label: formatMonthLabel(dateFilter.selectedMonth),
    };
  }
  if (dateFilter.mode === 'quarterly' && dateFilter.selectedQuarter) {
    return { key: `Q:${dateFilter.selectedQuarter}`, label: dateFilter.selectedQuarter };
  }
  if (dateFilter.mode === 'custom') {
    const f = dateFilter.customFrom || 'start';
    const t = dateFilter.customTo || 'end';
    return { key: `C:${f}_${t}`, label: `${f} to ${t}` };
  }
  return { key: 'ALL', label: 'Full Statement Period' };
}

const OUTCOME_OPTIONS: CreditRecommendationOutcome[] = [
  'Further Review Required',
  'Information Incomplete',
  'Concerns Identified',
  'Financial Position Appears Stable',
];

export function CreditAppraisalView({
  company,
  currentStmt,
  previousStmt,
  ratioBundle,
  warningSignals,
  debtors,
  creditors,
  baseCashFlow,
  downsideCashFlow,
  unit,
  serverHealth,
  onSaveAppraisals,
}: {
  company: CompanyWorkspace;
  currentStmt: FinancialStatement | null;
  previousStmt: FinancialStatement | null;
  ratioBundle: ComputedRatioBundle | null;
  warningSignals: WarningSignal[];
  debtors: AgeingAnalysis;
  creditors: AgeingAnalysis;
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  unit: DisplayUnit;
  serverHealth: ServerHealthStatus;
  onSaveAppraisals: (list: CreditAppraisalReport[]) => void;
}) {
  const banking = company.banking ?? {
    accounts: [],
    transactions: [],
    thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
  };
  const availableMonths = useMemo(
    () => getAvailableMonths(banking.transactions),
    [banking.transactions]
  );
  const availableQuarters = useMemo(
    () => getAvailableQuarters(banking.transactions),
    [banking.transactions]
  );

  const [selectedAccountId, setSelectedAccountId] = useState<string>('all');
  const [dateFilter, setDateFilter] = useState<BankingDateFilter>({ mode: 'all' });
  const [selectedReportId, setSelectedReportId] = useState<string>('');
  const [editingSection, setEditingSection] = useState<CreditAppraisalSectionKey | null>(null);
  const [consentAi, setConsentAi] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [newBulletText, setNewBulletText] = useState<Record<string, string>>({});

  const effectiveAccountId =
    selectedAccountId === 'all' ||
    banking.accounts.some((a) => a.id === selectedAccountId)
      ? selectedAccountId
      : 'all';

  const periodInfo = useMemo(() => buildPeriodKey(dateFilter), [dateFilter]);
  const fy = currentStmt?.financialYear ?? company.profile.financialYear;
  const draftKey = makeReconciliationDraftKey(fy, effectiveAccountId, periodInfo.key);
  const reconDraft =
    company.reconciliationDrafts?.[draftKey] ??
    createDefaultReconciliationDraft(fy, effectiveAccountId, periodInfo.key);

  const filteredTxns = useMemo(
    () => filterTransactionsByScope(banking.transactions, effectiveAccountId, dateFilter),
    [banking.transactions, effectiveAccountId, dateFilter]
  );
  const bankingOverview = useMemo(
    () =>
      computeBankingOverview(
        banking.accounts,
        banking.transactions,
        effectiveAccountId,
        dateFilter
      ),
    [banking.accounts, banking.transactions, effectiveAccountId, dateFilter]
  );
  const emiSummary = useMemo(() => analyzeEmiConduct(filteredTxns), [filteredTxns]);
  const ccOdAccounts = useMemo(
    () =>
      analyzeCcOdAccounts(
        effectiveAccountId === 'all'
          ? banking.accounts
          : banking.accounts.filter((a) => a.id === effectiveAccountId),
        banking.transactions,
        dateFilter,
        banking.thresholds
      ),
    [banking.accounts, banking.transactions, effectiveAccountId, dateFilter, banking.thresholds]
  );

  const reconciliation = useMemo(
    () =>
      computeFinancialBankingReconciliation({
        currentStmt,
        previousStmt,
        ratioBundle,
        allAccounts: banking.accounts,
        selectedAccountId: effectiveAccountId,
        filteredTxns,
        overview: bankingOverview,
        emi: emiSummary,
        ccOdList: ccOdAccounts,
        draft: reconDraft,
        unit,
        periodLabel: periodInfo.label,
      }),
    [
      currentStmt,
      previousStmt,
      ratioBundle,
      banking.accounts,
      effectiveAccountId,
      filteredTxns,
      bankingOverview,
      emiSummary,
      ccOdAccounts,
      reconDraft,
      unit,
      periodInfo.label,
    ]
  );

  const savedReports = company.creditAppraisals ?? [];
  const activeReport = useMemo(() => {
    if (selectedReportId) {
      const found = savedReports.find((r) => r.id === selectedReportId);
      if (found) return found;
    }
    return savedReports[savedReports.length - 1] ?? null;
  }, [savedReports, selectedReportId]);

  const updateActiveReport = (next: CreditAppraisalReport) => {
    const updated = savedReports.some((r) => r.id === next.id)
      ? savedReports.map((r) => (r.id === next.id ? next : r))
      : [...savedReports, next];
    onSaveAppraisals(updated);
    setSelectedReportId(next.id);
  };

  const buildFreshReport = (version: number, analystName = '') =>
    generateRuleBasedCreditAppraisal({
      profile: company.profile,
      currentStmt,
      previousStmt,
      ratioBundle,
      warningSignals,
      debtors,
      creditors,
      baseCashFlow,
      downsideCashFlow,
      bankingOverview,
      emi: emiSummary,
      ccOdList: ccOdAccounts,
      reconciliation,
      unit,
      version,
      analystName,
    });

  const handleGenerate = () => {
    const nextVersion =
      savedReports.length > 0 ? Math.max(...savedReports.map((r) => r.version)) + 1 : 1;
    const fresh = buildFreshReport(nextVersion, activeReport?.analystName ?? '');
    const updated = [...savedReports, fresh];
    onSaveAppraisals(updated);
    setSelectedReportId(fresh.id);
    setEditingSection(null);
    setAiError(null);
    setStatusMessage(`Generated Credit Appraisal v${fresh.version} from current deterministic data.`);
  };

  const handleRegenerateSection = (key: CreditAppraisalSectionKey) => {
    if (!activeReport) return;
    const fresh = buildFreshReport(activeReport.version, activeReport.analystName);
    const merged = mergeRegeneratedSections(activeReport, fresh, [key]);
    updateActiveReport(merged);
    setEditingSection(null);
    setStatusMessage('Regenerated selected section while preserving all other analyst edits.');
  };

  const markSectionEdited = (report: CreditAppraisalReport, key: CreditAppraisalSectionKey): CreditAppraisalReport => ({
    ...report,
    updatedAt: new Date().toISOString(),
    editedSections: report.editedSections.includes(key)
      ? report.editedSections
      : [...report.editedSections, key],
  });

  const handleAiDraft = async () => {
    if (!activeReport) return;
    setAiError(null);
    if (!consentAi) {
      setAiError('Confirm consent before sending appraisal summary metrics to Gemini AI.');
      return;
    }
    setAiLoading(true);
    try {
      const facts = {
        companyName: company.profile.name,
        industry: company.profile.industry,
        constitution: company.profile.constitution,
        financialYear: activeReport.financialYear,
        bankingPeriod: activeReport.bankingPeriodLabel,
        unitLabel: UNIT_LABEL[unit],
        snapshot: activeReport.snapshot,
        reconciliationStatus: {
          sales: reconciliation.salesBridge.status,
          purchases: reconciliation.purchasesBridge.status,
          borrowings: reconciliation.borrowingsBridge.status,
          interest: reconciliation.interestBridge.status,
          coverageLimitations: reconciliation.coverageLimitations,
          outstandingVerificationCount: reconciliation.kpis.outstandingVerificationCount,
        },
        warningCount: {
          red: warningSignals.filter((w) => w.level === 'RED').length,
          amber: warningSignals.filter((w) => w.level === 'AMBER').length,
        },
        crossObservations: reconciliation.crossObservations.map((o) => ({
          title: o.title,
          level: o.level,
          figures: o.supportingFigures,
        })),
      };

      const aiRes = await requestAiCreditAppraisalNarrative({
        companyName: company.profile.name,
        financialYear: activeReport.financialYear,
        bankingPeriodLabel: activeReport.bankingPeriodLabel,
        unitLabel: UNIT_LABEL[unit],
        facts,
        userConsentConfirmed: true,
      });

      // Preserve any sections explicitly edited by the analyst
      const edited = new Set(activeReport.editedSections);
      const next: CreditAppraisalReport = {
        ...activeReport,
        source: 'gemini',
        modelLabel: aiRes.modelLabel,
        updatedAt: new Date().toISOString(),
        executiveView: edited.has('executiveView') ? activeReport.executiveView : aiRes.executiveView,
        financialPerformance: edited.has('financialPerformance')
          ? activeReport.financialPerformance
          : aiRes.financialPerformance,
        bankingConduct: edited.has('bankingConduct') ? activeReport.bankingConduct : aiRes.bankingConduct,
        reconciliationSummary: edited.has('reconciliationSummary')
          ? activeReport.reconciliationSummary
          : aiRes.reconciliationSummary,
        repaymentCapacity: edited.has('repaymentCapacity')
          ? activeReport.repaymentCapacity
          : aiRes.repaymentCapacity,
        workingCapitalAssessment: edited.has('workingCapitalAssessment')
          ? activeReport.workingCapitalAssessment
          : aiRes.workingCapitalAssessment,
        keyStrengths: edited.has('keyStrengths') ? activeReport.keyStrengths : aiRes.keyStrengths,
        informationRequired: edited.has('informationRequired')
          ? activeReport.informationRequired
          : aiRes.informationRequired,
        suggestedCreditConditions: edited.has('suggestedCreditConditions')
          ? activeReport.suggestedCreditConditions
          : aiRes.suggestedCreditConditions,
        assumptionsAndLimitations: edited.has('assumptionsAndLimitations')
          ? activeReport.assumptionsAndLimitations
          : aiRes.assumptionsAndLimitations,
      };
      updateActiveReport(next);
      setStatusMessage('AI narrative drafted. Analyst-edited sections and all ratio math were preserved unchanged.');
    } catch (err) {
      setAiError(err instanceof Error ? err.message : 'Unable to generate AI narrative.');
    } finally {
      setAiLoading(false);
    }
  };

  const handleDownloadPdf = () => {
    if (!activeReport) return;
    downloadCreditAppraisalPdf({
      profile: company.profile,
      report: activeReport,
      reconciliation,
      unit,
    });
  };

  const handleExportCsv = () => {
    const csv = buildReconciliationCsv(company.profile.name, reconciliation, reconDraft);
    const slug = company.profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 32);
    triggerTextDownload(
      csv,
      `${slug}_Reconciliation_${fy.replace(/\s+/g, '_')}.csv`,
      'text/csv;charset=utf-8;'
    );
  };

  const handleAddBullet = (
    key: 'keyStrengths' | 'informationRequired' | 'suggestedCreditConditions' | 'assumptionsAndLimitations'
  ) => {
    if (!activeReport) return;
    const text = sanitizeText(newBulletText[key] ?? '', 300);
    if (!text) return;
    const next = markSectionEdited(
      { ...activeReport, [key]: [...activeReport[key], text] },
      key
    );
    updateActiveReport(next);
    setNewBulletText((prev) => ({ ...prev, [key]: '' }));
  };

  const handleRemoveBullet = (
    key: 'keyStrengths' | 'informationRequired' | 'suggestedCreditConditions' | 'assumptionsAndLimitations',
    idx: number
  ) => {
    if (!activeReport) return;
    const next = markSectionEdited(
      { ...activeReport, [key]: activeReport[key].filter((_, i) => i !== idx) },
      key
    );
    updateActiveReport(next);
  };

  const handleAddRisk = () => {
    if (!activeReport) return;
    const newItem: CreditAppraisalRiskItem = {
      id: `manual-risk-${Date.now()}`,
      observation: 'New analyst-identified risk item',
      supportingFigures: 'Enter supporting figures',
      relevantPeriod: activeReport.financialYear,
      riskImplication: 'Describe credit risk implication',
      verificationRequired: 'Specify verification document required',
      suggestedMitigation: 'Specify proposed covenant / mitigant',
      level: 'AMBER',
    };
    const next = markSectionEdited(
      { ...activeReport, keyRisks: [...activeReport.keyRisks, newItem] },
      'keyRisks'
    );
    updateActiveReport(next);
    setEditingSection('keyRisks');
  };

  const renderNarrativeCard = (
    sectionKey:
      | 'executiveView'
      | 'businessProfile'
      | 'financialPerformance'
      | 'bankingConduct'
      | 'reconciliationSummary'
      | 'repaymentCapacity'
      | 'workingCapitalAssessment',
    title: string,
    extra?: React.ReactNode
  ) => {
    if (!activeReport) return null;
    const isEditing = editingSection === sectionKey;
    const isEdited = activeReport.editedSections.includes(sectionKey);
    return (
      <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
            {isEdited && (
              <span className="text-[11px] font-medium text-[#0F766E]">· Analyst Edited</span>
            )}
          </div>
          <div className="flex items-center gap-2 no-print">
            <button
              type="button"
              onClick={() => handleRegenerateSection(sectionKey)}
              className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-slate-900 cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Regenerate
            </button>
            <button
              type="button"
              onClick={() => setEditingSection(isEditing ? null : sectionKey)}
              className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:text-[#115E59] cursor-pointer"
            >
              <Edit3 className="w-3.5 h-3.5" />
              {isEditing ? 'Done' : 'Edit'}
            </button>
          </div>
        </div>
        {isEditing ? (
          <textarea
            rows={5}
            value={activeReport[sectionKey]}
            onChange={(e) =>
              updateActiveReport(
                markSectionEdited(
                  { ...activeReport, [sectionKey]: e.target.value },
                  sectionKey
                )
              )
            }
            className="w-full text-sm text-slate-800 border border-slate-300 rounded-md p-3 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
          />
        ) : (
          <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">
            {activeReport[sectionKey]}
          </p>
        )}
        {extra}
      </section>
    );
  };

  const renderBulletSection = (
    key: 'keyStrengths' | 'informationRequired' | 'suggestedCreditConditions' | 'assumptionsAndLimitations',
    title: string,
    placeholder: string
  ) => {
    if (!activeReport) return null;
    const isEdited = activeReport.editedSections.includes(key);
    return (
      <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
            {isEdited && (
              <span className="text-[11px] font-medium text-[#0F766E]">· Analyst Edited</span>
            )}
          </div>
          <button
            type="button"
            onClick={() => handleRegenerateSection(key)}
            className="no-print inline-flex items-center gap-1 text-xs text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Regenerate
          </button>
        </div>
        <ul className="space-y-2">
          {activeReport[key].map((item, idx) => (
            <li
              key={`${key}-${idx}`}
              className="flex items-start justify-between gap-3 text-sm text-slate-700"
            >
              <span className="leading-relaxed">• {item}</span>
              <button
                type="button"
                onClick={() => handleRemoveBullet(key, idx)}
                className="no-print text-slate-400 hover:text-[#B91C1C] shrink-0 mt-0.5 cursor-pointer"
                aria-label="Remove item"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </li>
          ))}
        </ul>
        <div className="no-print flex items-center gap-2 pt-2 border-t border-slate-100">
          <input
            type="text"
            value={newBulletText[key] ?? ''}
            onChange={(e) =>
              setNewBulletText((prev) => ({ ...prev, [key]: e.target.value }))
            }
            placeholder={placeholder}
            className="flex-1 text-xs border border-slate-300 rounded-md px-2.5 py-1.5"
          />
          <button
            type="button"
            onClick={() => handleAddBullet(key)}
            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Add
          </button>
        </div>
      </section>
    );
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Credit Appraisal"
        subtitle={`${company.profile.name} · ${fy} · ${reconciliation.accountScopeLabel} · ${reconciliation.periodLabel}`}
        action={
          <>
            <button
              type="button"
              onClick={handleGenerate}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
            >
              <FilePlus2 className="w-3.5 h-3.5" />
              Generate Credit Appraisal
            </button>
            {activeReport && (
              <>
                <button
                  type="button"
                  onClick={handleDownloadPdf}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#0F172A] rounded-md hover:bg-slate-800 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download PDF
                </button>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="no-print inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  <Printer className="w-3.5 h-3.5" />
                  Print
                </button>
                <button
                  type="button"
                  onClick={handleExportCsv}
                  className="no-print inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export Recon CSV
                </button>
              </>
            )}
          </>
        }
      />

      {/* Controls Bar */}
      <div className="no-print bg-white border border-slate-200 rounded-lg p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">
            Bank Account Scope
          </label>
          <select
            value={effectiveAccountId}
            onChange={(e) => setSelectedAccountId(e.target.value)}
            className="w-full text-sm bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
          >
            <option value="all">All Accounts ({banking.accounts.length})</option>
            {banking.accounts.map((acc) => (
              <option key={acc.id} value={acc.id}>
                {acc.bankName} {acc.accountType} ({acc.accountNumberMasked})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">
            Banking Period
          </label>
          <select
            value={dateFilter.mode}
            onChange={(e) => {
              const mode = e.target.value as BankingFilterMode;
              setDateFilter({
                mode,
                selectedMonth: mode === 'monthly' ? availableMonths[0] : undefined,
                selectedQuarter: mode === 'quarterly' ? availableQuarters[0] : undefined,
              });
            }}
            className="w-full text-sm bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
          >
            <option value="all">Full Statement Period</option>
            <option value="quarterly" disabled={availableQuarters.length === 0}>
              Quarterly
            </option>
            <option value="monthly" disabled={availableMonths.length === 0}>
              Monthly
            </option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">
            Saved Appraisal Versions
          </label>
          <select
            value={activeReport?.id ?? ''}
            onChange={(e) => setSelectedReportId(e.target.value)}
            className="w-full text-sm bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
          >
            {savedReports.length === 0 && <option value="">No reports generated yet</option>}
            {savedReports.map((r) => (
              <option key={r.id} value={r.id}>
                v{r.version} · {r.financialYear} · {r.reviewStatus} ({formatDateIN(r.generatedAt)})
              </option>
            ))}
          </select>
        </div>
        <div className="text-xs text-slate-600 py-2">
          Reconciliation Status: <span className="font-semibold text-slate-900">{reconciliation.salesBridge.status}</span> ·{' '}
          <span className="font-num font-semibold text-slate-900">{reconciliation.kpis.outstandingVerificationCount}</span> open
        </div>
      </div>

      {statusMessage && (
        <div className="no-print bg-[#F0FDF4] border border-[#BBF7D0] text-[#15803D] rounded-lg px-4 py-2.5 text-xs flex items-center justify-between">
          <span>{statusMessage}</span>
          <button
            type="button"
            onClick={() => setStatusMessage(null)}
            className="underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {!activeReport ? (
        <div className="bg-white border border-slate-200 rounded-lg p-10 text-center space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            No Credit Appraisal Generated Yet
          </h2>
          <p className="text-sm text-slate-600 max-w-xl mx-auto">
            Click <strong>Generate Credit Appraisal</strong> to compile a structured 13-section MSME Credit Appraisal Memorandum (A–M) combining Financial Analysis, Banking Conduct, Ageing Schedules, 13-Week Cash Flow Forecasts, and Financial–Banking Reconciliation.
          </p>
          <button
            type="button"
            onClick={handleGenerate}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
          >
            <FilePlus2 className="w-4 h-4" />
            Generate Credit Appraisal
          </button>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Report Metadata & Optional AI Narrative Bar */}
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900">
                  <span>Credit Appraisal Memorandum v{activeReport.version}</span>
                  <span className="text-slate-400">·</span>
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold border rounded ${
                      activeReport.reviewStatus === 'Reviewed'
                        ? 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]'
                        : 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]'
                    }`}
                  >
                    {activeReport.reviewStatus === 'Reviewed' && (
                      <CheckCircle2 className="w-3 h-3" />
                    )}
                    {activeReport.reviewStatus}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  Generated {formatDateIN(activeReport.generatedAt)} · Updated {formatDateIN(activeReport.updatedAt)} · Source: {activeReport.modelLabel}
                </p>
              </div>
              <div className="no-print flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    updateActiveReport({
                      ...activeReport,
                      updatedAt: new Date().toISOString(),
                    });
                    setStatusMessage(`Draft v${activeReport.version} saved locally.`);
                  }}
                  className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  <Save className="w-3.5 h-3.5" />
                  Save Draft
                </button>
                <button
                  type="button"
                  onClick={() =>
                    updateActiveReport({
                      ...activeReport,
                      reviewStatus:
                        activeReport.reviewStatus === 'Reviewed' ? 'Draft' : 'Reviewed',
                      updatedAt: new Date().toISOString(),
                    })
                  }
                  className="px-3 py-1.5 text-xs font-medium text-white bg-[#0F172A] rounded-md hover:bg-slate-800 cursor-pointer"
                >
                  {activeReport.reviewStatus === 'Reviewed'
                    ? 'Reopen as Draft'
                    : 'Mark as Reviewed'}
                </button>
              </div>
            </div>

            {serverHealth.geminiConfigured && (
              <div className="no-print pt-3 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <label className="flex items-start gap-2 text-xs text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentAi}
                    onChange={(e) => setConsentAi(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    I consent to sending aggregated financial & banking summary metrics to Gemini AI to polish narrative sections only (all ratios remain deterministically computed).
                  </span>
                </label>
                <button
                  type="button"
                  disabled={aiLoading}
                  onClick={handleAiDraft}
                  className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-60 whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {aiLoading ? 'Drafting Narrative...' : 'Draft AI Narrative (Gemini)'}
                </button>
              </div>
            )}
            {aiError && <p className="text-xs text-[#B91C1C]">{aiError}</p>}
          </div>

          {/* A. Executive Credit View */}
          {renderNarrativeCard('executiveView', 'A. Executive Credit View')}

          {/* B. Business Profile */}
          {renderNarrativeCard('businessProfile', 'B. Business Profile')}

          {/* C. Financial Performance */}
          {renderNarrativeCard(
            'financialPerformance',
            'C. Financial Performance',
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-2 border-t border-slate-100 text-xs">
              <div>
                <div className="text-slate-500">Revenue</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.revenue, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">EBITDA</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.ebitda, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">PAT</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.pat, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Net Worth</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.netWorth, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">DSCR</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatRatio(activeReport.snapshot.dscr)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Current Ratio</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatRatio(activeReport.snapshot.currentRatio)}
                </div>
              </div>
            </div>
          )}

          {/* D. Banking Conduct */}
          {renderNarrativeCard(
            'bankingConduct',
            'D. Banking Conduct',
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100 text-xs">
              <div>
                <div className="text-slate-500">External Credits</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.externalCredits, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Avg Monthly Balance</div>
                <div className="font-num font-semibold text-slate-900">
                  {formatINR(activeReport.snapshot.avgMonthlyBalance, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Suspected Returns</div>
                <div className="font-num font-semibold text-slate-900">
                  {activeReport.snapshot.emiReturnCount}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Peak CC/OD Utilisation</div>
                <div className="font-num font-semibold text-slate-900">
                  {activeReport.snapshot.peakCcUtilPct !== null
                    ? formatPercent(activeReport.snapshot.peakCcUtilPct, 1)
                    : 'N/A'}
                </div>
              </div>
            </div>
          )}

          {/* E. Financial–Banking Reconciliation */}
          {renderNarrativeCard('reconciliationSummary', 'E. Financial–Banking Reconciliation')}

          {/* F. Key Strengths */}
          {renderBulletSection(
            'keyStrengths',
            'F. Key Strengths',
            'Add an evidence-based credit strength...'
          )}

          {/* G. Key Risks / Red Flags */}
          <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <h2 className="text-sm font-semibold text-slate-900">G. Key Risks / Red Flags</h2>
              <div className="no-print flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleAddRisk}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:text-[#115E59] cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add Risk
                </button>
                <button
                  type="button"
                  onClick={() => handleRegenerateSection('keyRisks')}
                  className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-slate-900 cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Regenerate
                </button>
              </div>
            </div>

            <div className="space-y-3">
              {activeReport.keyRisks.map((risk, idx) => (
                <div
                  key={risk.id}
                  className="border border-slate-200 rounded-md p-3.5 space-y-2 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-semibold text-slate-900 text-sm">{risk.observation}</div>
                    <div className="flex items-center gap-2 shrink-0">
                      <RiskBadge level={risk.level} compact />
                      <button
                        type="button"
                        onClick={() => {
                          const next = markSectionEdited(
                            {
                              ...activeReport,
                              keyRisks: activeReport.keyRisks.filter((_, i) => i !== idx),
                            },
                            'keyRisks'
                          );
                          updateActiveReport(next);
                        }}
                        className="no-print text-slate-400 hover:text-[#B91C1C] cursor-pointer"
                        aria-label="Remove risk"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-slate-600">
                    <div>
                      <span className="font-semibold text-slate-800">Supporting Figures:</span>{' '}
                      <span className="font-num">{risk.supportingFigures}</span>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">Relevant Period:</span>{' '}
                      {risk.relevantPeriod}
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">Risk Implication:</span>{' '}
                      {risk.riskImplication}
                    </div>
                    <div>
                      <span className="font-semibold text-slate-800">Verification Required:</span>{' '}
                      {risk.verificationRequired}
                    </div>
                    <div className="sm:col-span-2">
                      <span className="font-semibold text-slate-800">Suggested Mitigation:</span>{' '}
                      {risk.suggestedMitigation}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* H. Repayment Capacity */}
          {renderNarrativeCard('repaymentCapacity', 'H. Repayment Capacity')}

          {/* I. Working Capital Assessment */}
          {renderNarrativeCard('workingCapitalAssessment', 'I. Working Capital Assessment')}

          {/* J. Information Required */}
          {renderBulletSection(
            'informationRequired',
            'J. Information Required',
            'Add a required document or clarification...'
          )}

          {/* K. Suggested Credit Conditions */}
          {renderBulletSection(
            'suggestedCreditConditions',
            'K. Suggested Credit Conditions',
            'Add a suggested covenant or condition precedent...'
          )}

          {/* L. Credit Recommendation */}
          <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <h2 className="text-sm font-semibold text-slate-900">L. Credit Recommendation</h2>
              <span className="text-xs text-slate-500">
                Manual analyst decision only — platform never auto-sanctions or auto-rejects
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Preliminary Analytical Outcome (Manual Override Allowed)
                </label>
                <select
                  value={activeReport.preliminaryOutcome}
                  onChange={(e) =>
                    updateActiveReport(
                      markSectionEdited(
                        {
                          ...activeReport,
                          preliminaryOutcome: e.target.value as CreditRecommendationOutcome,
                        },
                        'recommendation'
                      )
                    )
                  }
                  className="w-full text-sm bg-white border border-slate-300 rounded-md px-3 py-2"
                >
                  {OUTCOME_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Prepared / Reviewed By (CA / Credit Analyst)
                </label>
                <input
                  type="text"
                  value={activeReport.analystName}
                  onChange={(e) =>
                    updateActiveReport({
                      ...activeReport,
                      analystName: e.target.value,
                      updatedAt: new Date().toISOString(),
                    })
                  }
                  placeholder="Enter analyst name"
                  className="w-full text-sm border border-slate-300 rounded-md px-3 py-2"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Final Analyst Recommendation
                </label>
                <textarea
                  rows={3}
                  value={activeReport.analystFinalRecommendation}
                  onChange={(e) =>
                    updateActiveReport(
                      markSectionEdited(
                        { ...activeReport, analystFinalRecommendation: e.target.value },
                        'recommendation'
                      )
                    )
                  }
                  className="w-full text-sm border border-slate-300 rounded-md px-3 py-2"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Internal Analyst Remarks / Committee Notes
                </label>
                <textarea
                  rows={2}
                  value={activeReport.analystRemarks}
                  onChange={(e) =>
                    updateActiveReport({
                      ...activeReport,
                      analystRemarks: e.target.value,
                      updatedAt: new Date().toISOString(),
                    })
                  }
                  placeholder="Optional internal remarks for credit committee review"
                  className="w-full text-sm border border-slate-300 rounded-md px-3 py-2"
                />
              </div>
            </div>
          </section>

          {/* M. Assumptions and Limitations */}
          {renderBulletSection(
            'assumptionsAndLimitations',
            'M. Assumptions and Limitations',
            'Add an analytical assumption or limitation...'
          )}
        </div>
      )}
    </div>
  );
}
