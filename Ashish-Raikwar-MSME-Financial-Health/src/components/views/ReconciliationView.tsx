import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  Plus,
  RotateCcw,
  Trash2,
  X,
} from 'lucide-react';
import {
  BankingDateFilter,
  BankingFilterMode,
  BankTransaction,
} from '../../types/banking';
import {
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
} from '../../types/financial';
import {
  EXPLANATION_CATEGORIES,
  ExplanationCategory,
  ReconciliationAdjustmentItem,
  ReconciliationLineRow,
  ReconciliationManualInputs,
  ReconciliationPeriodDraft,
  ReconciliationReviewItem,
  ReconciliationStatus,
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
  getDrilldownTransactions,
  makeReconciliationDraftKey,
} from '../../engines/reconciliationEngine';
import { buildReconciliationCsv } from '../../services/reconciliationReportService';
import { triggerTextDownload } from '../../services/storageService';
import { RiskBadge, SectionHeader } from '../shared/RiskBadge';
import {
  formatDateIN,
  formatINR,
  parseStrictNumber,
  sanitizeText,
  UNIT_LABEL,
} from '../../utils/formatters';

type ReconTab =
  | 'sales'
  | 'purchases'
  | 'borrowings'
  | 'interest'
  | 'conduct'
  | 'review';

const STATUS_STYLE: Record<ReconciliationStatus, string> = {
  Reconciled: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]',
  'Partially Reconciled': 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]',
  'Review Required': 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]',
  'Insufficient Data': 'bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]',
};

function StatusBadge({ status }: { status: ReconciliationStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-semibold border rounded whitespace-nowrap shrink-0 ${STATUS_STYLE[status]}`}
    >
      {status}
    </span>
  );
}

function buildPeriodKey(dateFilter: BankingDateFilter): { key: string; label: string } {
  if (dateFilter.mode === 'monthly' && dateFilter.selectedMonth) {
    return {
      key: `M:${dateFilter.selectedMonth}`,
      label: formatMonthLabel(dateFilter.selectedMonth),
    };
  }
  if (dateFilter.mode === 'quarterly' && dateFilter.selectedQuarter) {
    return {
      key: `Q:${dateFilter.selectedQuarter}`,
      label: dateFilter.selectedQuarter,
    };
  }
  if (dateFilter.mode === 'custom') {
    const f = dateFilter.customFrom || 'start';
    const t = dateFilter.customTo || 'end';
    return {
      key: `C:${f}_${t}`,
      label: `${f} to ${t}`,
    };
  }
  return { key: 'ALL', label: 'Full Statement Period' };
}

function NumberInput({
  id,
  label,
  value,
  onChange,
  placeholder = 'Not provided',
  step = 'any',
  hint,
}: {
  id: string;
  label: string;
  value: number | null;
  onChange: (next: number | null) => void;
  placeholder?: string;
  step?: string;
  hint?: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-xs font-medium text-slate-700 mb-1">
        {label}
      </label>
      <input
        id={id}
        type="number"
        step={step}
        defaultValue={value === null ? '' : String(value)}
        placeholder={placeholder}
        onBlur={(e) => onChange(parseStrictNumber(e.target.value))}
        className="w-full text-sm font-num text-slate-900 bg-white border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
      />
      {hint && <p className="mt-0.5 text-[11px] text-slate-500">{hint}</p>}
    </div>
  );
}

export function ReconciliationView({
  company,
  currentStmt,
  previousStmt,
  ratioBundle,
  unit,
  onSaveDraft,
}: {
  company: CompanyWorkspace;
  currentStmt: FinancialStatement | null;
  previousStmt: FinancialStatement | null;
  ratioBundle: ComputedRatioBundle | null;
  unit: DisplayUnit;
  onSaveDraft: (draft: ReconciliationPeriodDraft) => void;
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
  const [activeTab, setActiveTab] = useState<ReconTab>('sales');
  const [drilldownState, setDrilldownState] = useState<{
    title: string;
    txns: BankTransaction[];
  } | null>(null);

  // Add adjustment form state
  const [adjLabel, setAdjLabel] = useState('');
  const [adjAmount, setAdjAmount] = useState('');
  const [adjDirection, setAdjDirection] = useState<'add' | 'subtract'>('add');
  const [adjRemark, setAdjRemark] = useState('');
  const [adjEvidence, setAdjEvidence] = useState('');
  const [adjError, setAdjError] = useState<string | null>(null);

  // Verify account selection remains valid if company changes
  const effectiveAccountId =
    selectedAccountId === 'all' ||
    banking.accounts.some((a) => a.id === selectedAccountId)
      ? selectedAccountId
      : 'all';

  const periodInfo = useMemo(() => buildPeriodKey(dateFilter), [dateFilter]);
  const fy = currentStmt?.financialYear ?? company.profile.financialYear;
  const draftKey = makeReconciliationDraftKey(fy, effectiveAccountId, periodInfo.key);

  const draft: ReconciliationPeriodDraft = useMemo(() => {
    const existing = company.reconciliationDrafts?.[draftKey];
    if (existing) return existing;
    return createDefaultReconciliationDraft(fy, effectiveAccountId, periodInfo.key);
  }, [company.reconciliationDrafts, draftKey, fy, effectiveAccountId, periodInfo.key]);

  const filteredTxns = useMemo(
    () => filterTransactionsByScope(banking.transactions, effectiveAccountId, dateFilter),
    [banking.transactions, effectiveAccountId, dateFilter]
  );

  const overview = useMemo(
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

  const result = useMemo(
    () =>
      computeFinancialBankingReconciliation({
        currentStmt,
        previousStmt,
        ratioBundle,
        allAccounts: banking.accounts,
        selectedAccountId: effectiveAccountId,
        filteredTxns,
        overview,
        emi: emiSummary,
        ccOdList: ccOdAccounts,
        draft,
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
      overview,
      emiSummary,
      ccOdAccounts,
      draft,
      unit,
      periodInfo.label,
    ]
  );

  const updateInput = <K extends keyof ReconciliationManualInputs>(
    field: K,
    val: ReconciliationManualInputs[K]
  ) => {
    const next: ReconciliationPeriodDraft = {
      ...draft,
      inputs: {
        ...draft.inputs,
        [field]: val,
      },
      updatedAt: new Date().toISOString(),
    };
    onSaveDraft(next);
  };

  const handleAddAdjustment = (section: ReconciliationAdjustmentItem['section']) => {
    const label = sanitizeText(adjLabel, 120);
    const amt = parseStrictNumber(adjAmount);
    if (!label) {
      setAdjError('Enter a description for the reconciling adjustment.');
      return;
    }
    if (amt === null || amt <= 0) {
      setAdjError('Enter a positive adjustment amount in INR.');
      return;
    }
    setAdjError(null);
    const newItem: ReconciliationAdjustmentItem = {
      id: `adj-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      section,
      label,
      amount: amt,
      direction: adjDirection,
      remark: sanitizeText(adjRemark, 240),
      evidenceRef: sanitizeText(adjEvidence, 120),
      createdAt: new Date().toISOString(),
    };
    onSaveDraft({
      ...draft,
      adjustments: [...draft.adjustments, newItem],
      updatedAt: new Date().toISOString(),
    });
    setAdjLabel('');
    setAdjAmount('');
    setAdjRemark('');
    setAdjEvidence('');
  };

  const handleDeleteAdjustment = (id: string) => {
    onSaveDraft({
      ...draft,
      adjustments: draft.adjustments.filter((a) => a.id !== id),
      updatedAt: new Date().toISOString(),
    });
  };

  const handleSaveReview = (
    itemKey: string,
    patch: Partial<ReconciliationReviewItem>,
    meta: { section: ReconciliationReviewItem['section']; title: string; differenceAmount: number | null }
  ) => {
    const existing = draft.reviews[itemKey];
    const updated: ReconciliationReviewItem = {
      itemKey,
      section: meta.section,
      title: meta.title,
      differenceAmount: meta.differenceAmount,
      explanationCategory: existing?.explanationCategory ?? EXPLANATION_CATEGORIES[0],
      remarks: existing?.remarks ?? '',
      supportingReference: existing?.supportingReference ?? '',
      status: existing?.status ?? 'Pending',
      ...patch,
      updatedAt: new Date().toISOString(),
    };
    onSaveDraft({
      ...draft,
      reviews: {
        ...draft.reviews,
        [itemKey]: updated,
      },
      updatedAt: new Date().toISOString(),
    });
  };

  const handleResetInputs = () => {
    onSaveDraft(createDefaultReconciliationDraft(fy, effectiveAccountId, periodInfo.key));
  };

  const handleExportCsv = () => {
    const csv = buildReconciliationCsv(company.profile.name, result, draft);
    const slug = company.profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 32);
    triggerTextDownload(
      csv,
      `${slug}_Reconciliation_${fy.replace(/\s+/g, '_')}.csv`,
      'text/csv;charset=utf-8;'
    );
  };

  const openDrilldown = (row: ReconciliationLineRow) => {
    if (!row.drilldownCategory) return;
    const txns = getDrilldownTransactions(filteredTxns, row.drilldownCategory);
    setDrilldownState({ title: row.label, txns });
  };

  const renderBridgeTable = (rows: ReconciliationLineRow[]) => (
    <div className="overflow-x-auto border border-slate-200 rounded-lg bg-white">
      <table className="w-full text-sm border-collapse">
        <thead>
          <tr className="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-600 uppercase tracking-wider">
            <th className="py-2.5 px-3">Line Item</th>
            <th className="py-2.5 px-3 text-right whitespace-nowrap">Amount ({UNIT_LABEL[unit]})</th>
            <th className="py-2.5 px-3 whitespace-nowrap">Source</th>
            <th className="py-2.5 px-3">Analytical Note</th>
            <th className="py-2.5 px-3 text-right whitespace-nowrap">Drill-down</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, idx) => (
            <tr
              key={`${row.label}-${idx}`}
              className={row.highlight ? 'bg-slate-50/90 font-semibold text-slate-900' : 'text-slate-700'}
            >
              <td className="py-2.5 px-3 align-top">{row.label}</td>
              <td className="py-2.5 px-3 text-right font-num whitespace-nowrap align-top">
                {row.amount === null ? 'Not provided' : formatINR(row.amount, unit)}
              </td>
              <td className="py-2.5 px-3 text-xs text-slate-600 whitespace-nowrap align-top">
                {row.source}
              </td>
              <td className="py-2.5 px-3 text-xs text-slate-500 align-top">
                {row.note ?? '—'}
              </td>
              <td className="py-2.5 px-3 text-right align-top whitespace-nowrap">
                {row.drilldownCategory ? (
                  <button
                    type="button"
                    onClick={() => openDrilldown(row)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:text-[#115E59] cursor-pointer"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    Inspect
                  </button>
                ) : (
                  <span className="text-xs text-slate-300">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const renderAdjustmentsPanel = (section: ReconciliationAdjustmentItem['section']) => {
    const items = draft.adjustments.filter((a) => a.section === section);
    return (
      <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">
            Manual Reconciling Adjustments ({items.length})
          </h3>
          <span className="text-xs text-slate-500">
            Saved separately — original imported figures remain untouched
          </span>
        </div>

        {items.length > 0 && (
          <div className="overflow-x-auto border border-slate-200 rounded-md">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-left">
                <tr>
                  <th className="py-2 px-3">Description</th>
                  <th className="py-2 px-3">Effect</th>
                  <th className="py-2 px-3 text-right">Amount</th>
                  <th className="py-2 px-3">Evidence Ref</th>
                  <th className="py-2 px-3">Remark</th>
                  <th className="py-2 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((adj) => (
                  <tr key={adj.id}>
                    <td className="py-2 px-3 font-medium text-slate-800">{adj.label}</td>
                    <td className="py-2 px-3 text-slate-600">
                      {adj.direction === 'add' ? 'Add (+)' : 'Less (−)'}
                    </td>
                    <td className="py-2 px-3 text-right font-num text-slate-900">
                      {formatINR(adj.amount, unit)}
                    </td>
                    <td className="py-2 px-3 text-slate-600">{adj.evidenceRef || '—'}</td>
                    <td className="py-2 px-3 text-slate-500">{adj.remark || '—'}</td>
                    <td className="py-2 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleDeleteAdjustment(adj.id)}
                        className="text-slate-400 hover:text-[#B91C1C] cursor-pointer"
                        aria-label={`Delete adjustment ${adj.label}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end pt-2 border-t border-slate-100">
          <div className="lg:col-span-2">
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Adjustment Description
            </label>
            <input
              type="text"
              value={adjLabel}
              onChange={(e) => setAdjLabel(e.target.value)}
              placeholder="e.g., Year-end cheque in transit"
              className="w-full text-sm border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Direction</label>
            <select
              value={adjDirection}
              onChange={(e) => setAdjDirection(e.target.value as 'add' | 'subtract')}
              className="w-full text-sm border border-slate-300 rounded-md px-2.5 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            >
              <option value="add">Add (+)</option>
              <option value="subtract">Less (−)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Amount (INR)</label>
            <input
              type="number"
              min="0"
              step="any"
              value={adjAmount}
              onChange={(e) => setAdjAmount(e.target.value)}
              placeholder="e.g., 250000"
              className="w-full text-sm font-num border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
          </div>
          <div>
            <button
              type="button"
              onClick={() => handleAddAdjustment(section)}
              className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Add Entry
            </button>
          </div>
          <div className="lg:col-span-2">
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Supporting Reference
            </label>
            <input
              type="text"
              value={adjEvidence}
              onChange={(e) => setAdjEvidence(e.target.value)}
              placeholder="e.g., BRS ref / Invoice / Credit note #"
              className="w-full text-sm border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
          </div>
          <div className="lg:col-span-3">
            <label className="block text-xs font-medium text-slate-700 mb-1">Remark</label>
            <input
              type="text"
              value={adjRemark}
              onChange={(e) => setAdjRemark(e.target.value)}
              placeholder="Explain why this adjustment bridges financial vs bank figures"
              className="w-full text-sm border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
          </div>
        </div>
        {adjError && <p className="text-xs text-[#B91C1C]">{adjError}</p>}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Financial–Banking Reconciliation"
        subtitle={`${company.profile.name} · ${fy} · ${result.accountScopeLabel} · ${result.periodLabel}`}
        action={
          <>
            <button
              type="button"
              onClick={handleResetInputs}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Reset Scope Inputs
            </button>
            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-white bg-[#0F172A] rounded-md hover:bg-slate-800 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              Export Reconciliation CSV
            </button>
          </>
        }
      />

      {/* Data Scope Bar */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
        <div>
          <label htmlFor="recon-fy-display" className="block text-xs font-medium text-slate-600 mb-1">
            Financial Year (from Top Bar)
          </label>
          <input
            id="recon-fy-display"
            type="text"
            readOnly
            value={fy}
            className="w-full text-sm font-medium text-slate-800 bg-slate-50 border border-slate-200 rounded-md px-2.5 py-1.5"
          />
        </div>
        <div>
          <label htmlFor="recon-account" className="block text-xs font-medium text-slate-600 mb-1">
            Bank Account Scope
          </label>
          <select
            id="recon-account"
            value={effectiveAccountId}
            onChange={(e) => setSelectedAccountId(e.target.value)}
            className="w-full text-sm text-slate-800 bg-white border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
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
          <label htmlFor="recon-period-mode" className="block text-xs font-medium text-slate-600 mb-1">
            Banking Period Mode
          </label>
          <select
            id="recon-period-mode"
            value={dateFilter.mode}
            onChange={(e) => {
              const mode = e.target.value as BankingFilterMode;
              setDateFilter({
                mode,
                selectedMonth: mode === 'monthly' ? availableMonths[0] : undefined,
                selectedQuarter: mode === 'quarterly' ? availableQuarters[0] : undefined,
              });
            }}
            className="w-full text-sm text-slate-800 bg-white border border-slate-300 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
          >
            <option value="all">Full Statement Period</option>
            <option value="quarterly" disabled={availableQuarters.length === 0}>
              Quarterly
            </option>
            <option value="monthly" disabled={availableMonths.length === 0}>
              Monthly
            </option>
            <option value="custom">Custom Date Range</option>
          </select>
        </div>
        <div>
          {dateFilter.mode === 'monthly' && (
            <>
              <label htmlFor="recon-month" className="block text-xs font-medium text-slate-600 mb-1">
                Month
              </label>
              <select
                id="recon-month"
                value={dateFilter.selectedMonth ?? ''}
                onChange={(e) =>
                  setDateFilter({ ...dateFilter, selectedMonth: e.target.value })
                }
                className="w-full text-sm bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
              >
                {availableMonths.map((m) => (
                  <option key={m} value={m}>
                    {formatMonthLabel(m)}
                  </option>
                ))}
              </select>
            </>
          )}
          {dateFilter.mode === 'quarterly' && (
            <>
              <label htmlFor="recon-quarter" className="block text-xs font-medium text-slate-600 mb-1">
                Quarter
              </label>
              <select
                id="recon-quarter"
                value={dateFilter.selectedQuarter ?? ''}
                onChange={(e) =>
                  setDateFilter({ ...dateFilter, selectedQuarter: e.target.value })
                }
                className="w-full text-sm bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
              >
                {availableQuarters.map((q) => (
                  <option key={q} value={q}>
                    {q}
                  </option>
                ))}
              </select>
            </>
          )}
          {dateFilter.mode === 'custom' && (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">From</label>
                <input
                  type="date"
                  value={dateFilter.customFrom ?? ''}
                  onChange={(e) =>
                    setDateFilter({ ...dateFilter, customFrom: e.target.value })
                  }
                  className="w-full text-xs border border-slate-300 rounded-md px-2 py-1.5"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">To</label>
                <input
                  type="date"
                  value={dateFilter.customTo ?? ''}
                  onChange={(e) =>
                    setDateFilter({ ...dateFilter, customTo: e.target.value })
                  }
                  className="w-full text-xs border border-slate-300 rounded-md px-2 py-1.5"
                />
              </div>
            </div>
          )}
          {dateFilter.mode === 'all' && (
            <div className="text-xs text-slate-600 py-2">
              Coverage: <span className="font-num font-semibold text-slate-900">{result.coveredMonths}</span> month(s) ·{' '}
              <span className="font-num font-semibold text-slate-900">{filteredTxns.length}</span> txns
            </div>
          )}
        </div>
      </div>

      {/* Coverage Limitation Banner */}
      {result.coverageLimitations.length > 0 && (
        <div className="bg-[#FFFBEB] border border-[#FDE68A] rounded-lg p-4 flex items-start gap-3">
          <AlertTriangle className="w-4 h-4 text-[#B45309] shrink-0 mt-0.5" />
          <div className="text-xs text-[#92400E] space-y-1">
            <div className="font-semibold">Data Coverage & Equivalence Notes</div>
            <ul className="list-disc pl-4 space-y-0.5">
              {result.coverageLimitations.map((note, i) => (
                <li key={i}>{note}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* 6 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-2">
          <div className="text-xs font-medium text-slate-500">Sales Reconciliation</div>
          <StatusBadge status={result.kpis.salesStatus} />
          <div className="text-xs font-num text-slate-700">
            Var: {result.salesBridge.unexplainedDifference === null ? 'N/A' : formatINR(result.salesBridge.unexplainedDifference, unit)}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-2">
          <div className="text-xs font-medium text-slate-500">Collection Reconciliation</div>
          <StatusBadge status={result.kpis.collectionStatus} />
          <div className="text-xs font-num text-slate-700">
            Bank: {result.salesBridge.observedBankAmount === null ? 'N/A' : formatINR(result.salesBridge.observedBankAmount, unit)}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-2">
          <div className="text-xs font-medium text-slate-500">Borrowing Reconciliation</div>
          <StatusBadge status={result.kpis.borrowingStatus} />
          <div className="text-xs font-num text-slate-700">
            Var: {result.borrowingsBridge.unexplainedDifference === null ? 'N/A' : formatINR(result.borrowingsBridge.unexplainedDifference, unit)}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-2">
          <div className="text-xs font-medium text-slate-500">Interest Reconciliation</div>
          <StatusBadge status={result.kpis.interestStatus} />
          <div className="text-xs font-num text-slate-700">
            Var: {result.interestBridge.unexplainedDifference === null ? 'N/A' : formatINR(result.interestBridge.unexplainedDifference, unit)}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-1.5">
          <div className="text-xs font-medium text-slate-500">Unexplained Differences</div>
          <div className="text-lg font-semibold font-num text-slate-900">
            {result.kpis.totalUnexplainedAbs === null ? 'N/A' : formatINR(result.kpis.totalUnexplainedAbs, unit)}
          </div>
          <div className="text-[11px] text-slate-500">Sum of abs. gaps (S+B+I)</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5 space-y-1.5">
          <div className="text-xs font-medium text-slate-500">Outstanding Verification</div>
          <div className="text-lg font-semibold font-num text-slate-900">
            {result.kpis.outstandingVerificationCount}
          </div>
          <div className="text-[11px] text-slate-500">Pending review items</div>
        </div>
      </div>

      {/* Sub-navigation tabs */}
      <div className="border-b border-slate-200 flex items-center gap-1 overflow-x-auto">
        {(
          [
            { id: 'sales', label: 'Sales & Receipts' },
            { id: 'purchases', label: 'Purchases & Payables' },
            { id: 'borrowings', label: 'Borrowings' },
            { id: 'interest', label: 'Interest' },
            { id: 'conduct', label: `Conduct Cross-Check (${result.crossObservations.length})` },
            { id: 'review', label: `Review Workflow (${result.kpis.outstandingVerificationCount} open)` },
          ] as Array<{ id: ReconTab; label: string }>
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => {
              setActiveTab(tab.id);
              setAdjError(null);
            }}
            className={`px-3.5 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap cursor-pointer transition-colors ${
              activeTab === tab.id
                ? 'border-[#0F766E] text-[#0F766E]'
                : 'border-transparent text-slate-600 hover:text-slate-900'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab 1: Sales & Receipts */}
      {activeTab === 'sales' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Sales vs Bank Customer Receipts Bridge
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">{result.salesBridge.statusNote}</p>
              </div>
              <StatusBadge status={result.salesBridge.status} />
            </div>

            <div
              key={`sales-inputs-${draftKey}`}
              className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 pt-2 border-t border-slate-100"
            >
              <NumberInput
                id="inp-cash-sales"
                label="Cash Sales (INR)"
                value={draft.inputs.cashSales}
                onChange={(v) => updateInput('cashSales', v)}
                hint="Separated from credit sales"
              />
              <NumberInput
                id="inp-gst-rate"
                label="GST Rate (%)"
                value={draft.inputs.gstRatePct}
                onChange={(v) => updateInput('gstRatePct', v)}
                hint="Applied only if specified"
              />
              <NumberInput
                id="inp-gst-override"
                label="GST in Collections (INR)"
                value={draft.inputs.gstInCollectionsAmount}
                onChange={(v) => updateInput('gstInCollectionsAmount', v)}
                hint="Overrides % rate if entered"
              />
              <NumberInput
                id="inp-cust-adv"
                label="Customer Advances Δ (INR)"
                value={draft.inputs.customerAdvancesMovement}
                onChange={(v) => updateInput('customerAdvancesMovement', v)}
                hint="Closing − Opening advances"
              />
              <NumberInput
                id="inp-credit-notes"
                label="Credit Notes / Write-offs (INR)"
                value={draft.inputs.creditNotesAndWriteOffs}
                onChange={(v) => updateInput('creditNotesAndWriteOffs', v)}
                hint="Deducted from expected receipts"
              />
            </div>
          </div>

          {renderBridgeTable(result.salesBridge.rows)}

          {/* Non-business credits excluded breakdown */}
          <div className="bg-white border border-slate-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-900 mb-3">
              Excluded Non-Business Credits (Never Equated to Sales)
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
              <div>
                <div className="text-slate-500">Loan Disbursements</div>
                <div className="font-num font-semibold text-slate-900 mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.loanDisbursements, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Own Account Transfers</div>
                <div className="font-num font-semibold text-slate-900 mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.ownAccountTransfers, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Capital / Related Party</div>
                <div className="font-num font-semibold text-slate-900 mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.capitalIntroductions, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Investment Redemptions</div>
                <div className="font-num font-semibold text-slate-900 mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.investmentRedemptions, unit)}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Other Non-Business</div>
                <div className="font-num font-semibold text-slate-900 mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.otherNonBusinessCredits, unit)}
                </div>
              </div>
              <div className="border-l border-slate-200 pl-3">
                <div className="text-slate-500 font-medium">Total Excluded</div>
                <div className="font-num font-semibold text-[#0F172A] mt-0.5">
                  {formatINR(result.excludedCreditsBreakdown.totalExcluded, unit)}
                </div>
              </div>
            </div>
          </div>

          {renderAdjustmentsPanel('sales')}
        </div>
      )}

      {/* Tab 2: Purchases & Payables */}
      {activeTab === 'purchases' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Purchases vs Supplier Payments Bridge
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">{result.purchasesBridge.statusNote}</p>
              </div>
              <StatusBadge status={result.purchasesBridge.status} />
            </div>
            <div
              key={`purch-inputs-${draftKey}`}
              className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-2 border-t border-slate-100"
            >
              <NumberInput
                id="inp-declared-purchases"
                label="Declared Actual Purchases (INR)"
                value={draft.inputs.declaredPurchases}
                onChange={(v) => updateInput('declaredPurchases', v)}
                hint="Avoids equating COGS directly without inventory adjustment"
              />
              <NumberInput
                id="inp-purch-gst"
                label="GST / ITC Adjustment (INR)"
                value={draft.inputs.purchasesGstAdjustment}
                onChange={(v) => updateInput('purchasesGstAdjustment', v)}
                hint="Input GST included in supplier payments"
              />
            </div>
          </div>
          {renderBridgeTable(result.purchasesBridge.rows)}
          {renderAdjustmentsPanel('purchases')}
        </div>
      )}

      {/* Tab 3: Borrowings */}
      {activeTab === 'borrowings' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Borrowings Opening-to-Closing Reconciliation
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">{result.borrowingsBridge.statusNote}</p>
              </div>
              <StatusBadge status={result.borrowingsBridge.status} />
            </div>

            <div
              key={`borr-inputs-${draftKey}`}
              className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2 border-t border-slate-100"
            >
              <NumberInput
                id="inp-tl-open"
                label="Term Loan Opening (INR)"
                value={draft.inputs.termLoanOpening}
                onChange={(v) => updateInput('termLoanOpening', v)}
              />
              <NumberInput
                id="inp-tl-close"
                label="Term Loan Closing (INR)"
                value={draft.inputs.termLoanClosing}
                onChange={(v) => updateInput('termLoanClosing', v)}
              />
              <NumberInput
                id="inp-cc-open"
                label="CC/OD Opening (INR)"
                value={draft.inputs.ccOdOpening}
                onChange={(v) => updateInput('ccOdOpening', v)}
              />
              <NumberInput
                id="inp-cc-close"
                label="CC/OD Closing (INR)"
                value={draft.inputs.ccOdClosing}
                onChange={(v) => updateInput('ccOdClosing', v)}
              />
              <NumberInput
                id="inp-oth-open"
                label="Other Borrowings Opening (INR)"
                value={draft.inputs.otherBorrowingOpening}
                onChange={(v) => updateInput('otherBorrowingOpening', v)}
              />
              <NumberInput
                id="inp-oth-close"
                label="Other Borrowings Closing (INR)"
                value={draft.inputs.otherBorrowingClosing}
                onChange={(v) => updateInput('otherBorrowingClosing', v)}
              />
              <NumberInput
                id="inp-princ-repaid"
                label="Identified Principal Repaid (INR)"
                value={draft.inputs.identifiedPrincipalRepaymentsOverride}
                onChange={(v) => updateInput('identifiedPrincipalRepaymentsOverride', v)}
                hint="Overrides scheduled principal"
              />
            </div>
          </div>

          {/* Borrowing Split Breakdown */}
          <div className="overflow-x-auto border border-slate-200 rounded-lg bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="py-2.5 px-3">Facility Category</th>
                  <th className="py-2.5 px-3 text-right">Opening ({UNIT_LABEL[unit]})</th>
                  <th className="py-2.5 px-3 text-right">Closing ({UNIT_LABEL[unit]})</th>
                  <th className="py-2.5 px-3 text-right">Net Change</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.borrowingsBridge.splitBreakdown.map((s) => (
                  <tr key={s.label}>
                    <td className="py-2 px-3 font-medium text-slate-800">{s.label}</td>
                    <td className="py-2 px-3 text-right font-num">
                      {s.opening === null ? 'Not provided' : formatINR(s.opening, unit)}
                    </td>
                    <td className="py-2 px-3 text-right font-num">
                      {s.closing === null ? 'Not provided' : formatINR(s.closing, unit)}
                    </td>
                    <td className="py-2 px-3 text-right font-num">
                      {s.change === null ? '—' : formatINR(s.change, unit)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {renderBridgeTable(result.borrowingsBridge.rows)}
          {renderAdjustmentsPanel('borrowings')}
        </div>
      )}

      {/* Tab 4: Interest */}
      {activeTab === 'interest' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  P&L Interest vs Bank Interest Debits
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">{result.interestBridge.statusNote}</p>
              </div>
              <StatusBadge status={result.interestBridge.status} />
            </div>

            <div
              key={`int-inputs-${draftKey}`}
              className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2 border-t border-slate-100"
            >
              <NumberInput
                id="inp-int-open"
                label="Opening Interest Payable (INR)"
                value={draft.inputs.openingInterestPayable}
                onChange={(v) => updateInput('openingInterestPayable', v)}
              />
              <NumberInput
                id="inp-int-close"
                label="Closing Interest Payable (INR)"
                value={draft.inputs.closingInterestPayable}
                onChange={(v) => updateInput('closingInterestPayable', v)}
              />
              <NumberInput
                id="inp-int-cap"
                label="Capitalised / Non-Cash Interest (INR)"
                value={draft.inputs.capitalisedInterest}
                onChange={(v) => updateInput('capitalisedInterest', v)}
              />
              <NumberInput
                id="inp-int-nonbank"
                label="Non-Bank / NBFC Interest (INR)"
                value={draft.inputs.nonBankInterest}
                onChange={(v) => updateInput('nonBankInterest', v)}
              />
            </div>
          </div>
          {renderBridgeTable(result.interestBridge.rows)}
          {renderAdjustmentsPanel('interest')}
        </div>
      )}

      {/* Tab 5: Conduct Cross-Check */}
      {activeTab === 'conduct' && (
        <div className="space-y-3">
          {result.crossObservations.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-lg p-6 text-sm text-slate-600">
              No material cross-statement discrepancies triggered from the currently supplied financial and banking data.
            </div>
          ) : (
            result.crossObservations.map((obs) => (
              <div
                key={obs.id}
                className="bg-white border border-slate-200 rounded-lg p-4 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">{obs.title}</h3>
                  <RiskBadge level={obs.level} compact />
                </div>
                <p className="text-sm text-slate-700">{obs.observation}</p>
                <div className="text-xs font-num text-slate-600 bg-slate-50 border border-slate-100 rounded px-3 py-2">
                  {obs.supportingFigures}
                </div>
                <p className="text-xs text-slate-600">
                  <span className="font-semibold text-slate-800">Verification Required:</span>{' '}
                  {obs.verificationRequired}
                </p>
              </div>
            ))
          )}
        </div>
      )}

      {/* Tab 6: Review Workflow */}
      {activeTab === 'review' && (
        <div className="space-y-3">
          {result.defaultReviewItems.map((item) => {
            const rev = draft.reviews[item.itemKey];
            const isVerified = rev?.status === 'Verified';
            return (
              <div
                key={`${draftKey}-${item.itemKey}`}
                className="bg-white border border-slate-200 rounded-lg p-4 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold border rounded ${
                          isVerified
                            ? 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]'
                            : 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]'
                        }`}
                      >
                        {isVerified && <CheckCircle2 className="w-3 h-3" />}
                        {isVerified ? 'Verified' : 'Pending'}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 mt-1">{item.defaultReason}</p>
                  </div>
                  <div className="text-right">
                    <div className="text-[11px] text-slate-500 uppercase">Difference</div>
                    <div className="text-sm font-num font-semibold text-slate-900">
                      {item.differenceAmount === null
                        ? 'Insufficient Data'
                        : formatINR(item.differenceAmount, unit)}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2 border-t border-slate-100">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Explanation Category
                    </label>
                    <select
                      value={rev?.explanationCategory ?? EXPLANATION_CATEGORIES[0]}
                      onChange={(e) =>
                        handleSaveReview(
                          item.itemKey,
                          { explanationCategory: e.target.value as ExplanationCategory },
                          item
                        )
                      }
                      className="w-full text-xs bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
                    >
                      {EXPLANATION_CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Supporting Reference
                    </label>
                    <input
                      type="text"
                      defaultValue={rev?.supportingReference ?? ''}
                      onBlur={(e) =>
                        handleSaveReview(
                          item.itemKey,
                          { supportingReference: sanitizeText(e.target.value, 120) },
                          item
                        )
                      }
                      placeholder="Document / mail / ledger ref"
                      className="w-full text-xs border border-slate-300 rounded-md px-2.5 py-1.5"
                    />
                  </div>
                  <div className="flex items-end justify-end gap-2">
                    {isVerified ? (
                      <button
                        type="button"
                        onClick={() =>
                          handleSaveReview(item.itemKey, { status: 'Pending' }, item)
                        }
                        className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                      >
                        Reopen Item
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() =>
                          handleSaveReview(item.itemKey, { status: 'Verified' }, item)
                        }
                        className="px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
                      >
                        Mark as Verified
                      </button>
                    )}
                  </div>
                  <div className="md:col-span-3">
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      Analyst Remarks
                    </label>
                    <textarea
                      rows={2}
                      defaultValue={rev?.remarks ?? ''}
                      onBlur={(e) =>
                        handleSaveReview(
                          item.itemKey,
                          { remarks: sanitizeText(e.target.value, 500) },
                          item
                        )
                      }
                      placeholder="Record verification findings and follow-up actions"
                      className="w-full text-xs border border-slate-300 rounded-md px-2.5 py-1.5"
                    />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Drill-down modal */}
      {drilldownState && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-4xl max-h-[85vh] bg-white border border-slate-200 rounded-lg flex flex-col">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Transaction Drill-Down
                </h3>
                <p className="text-xs text-slate-600">
                  {drilldownState.title} · {drilldownState.txns.length} transaction(s)
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDrilldownState(null)}
                className="p-1.5 text-slate-500 hover:text-slate-900 cursor-pointer"
                aria-label="Close drill-down"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="overflow-auto p-4 flex-1">
              {drilldownState.txns.length === 0 ? (
                <p className="text-sm text-slate-600 py-8 text-center">
                  No matching bank transactions found in the selected period and account scope.
                </p>
              ) : (
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-left text-slate-600">
                    <tr>
                      <th className="py-2 px-2">Date</th>
                      <th className="py-2 px-2">Narration</th>
                      <th className="py-2 px-2">Category</th>
                      <th className="py-2 px-2 text-right">Debit</th>
                      <th className="py-2 px-2 text-right">Credit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {drilldownState.txns.slice(0, 200).map((t) => (
                      <tr key={t.id}>
                        <td className="py-2 px-2 whitespace-nowrap font-num">
                          {formatDateIN(t.transactionDate)}
                        </td>
                        <td className="py-2 px-2 text-slate-800">{t.narration}</td>
                        <td className="py-2 px-2 text-slate-600 whitespace-nowrap">
                          {t.category}
                        </td>
                        <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                          {t.debit ? formatINR(t.debit, unit) : '—'}
                        </td>
                        <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                          {t.credit ? formatINR(t.credit, unit) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {drilldownState.txns.length > 200 && (
                <p className="mt-3 text-xs text-slate-500">
                  Showing first 200 of {drilldownState.txns.length} matching entries. Export CSV from Banking Analysis for the full ledger.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
