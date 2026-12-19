import React, { useState } from 'react';
import {
  AdvisorNarrative,
  AgeingAnalysis,
  CashFlowSummary,
  CompanyProfile,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../../types/financial';
import { ComputedRatioBundle } from '../../engines/financialEngine';
import { generateRuleBasedNarrative } from '../../engines/advisorEngine';
import { requestGeminiAdvisor, ServerHealthStatus } from '../../services/aiService';
import { formatDateIN } from '../../utils/formatters';
import { SectionHeader } from '../shared/RiskBadge';

export function AiAdvisorView({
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
  serverHealth,
  savedNarrative,
  onSaveNarrative,
}: {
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
  serverHealth: ServerHealthStatus;
  savedNarrative: AdvisorNarrative | undefined;
  onSaveNarrative: (narrative: AdvisorNarrative) => void;
}) {
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const deterministicFallback = generateRuleBasedNarrative({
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
  });

  const activeNarrative =
    savedNarrative && savedNarrative.financialYear === current.financialYear
      ? savedNarrative
      : deterministicFallback;

  const handleGenerateRuleBased = () => {
    setErrorMsg(null);
    onSaveNarrative(deterministicFallback);
  };

  const handleGenerateGemini = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const result = await requestGeminiAdvisor({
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
      });
      onSaveNarrative(result);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? `${err.message} Showing deterministic rule-based analysis below.`
          : 'Gemini request failed. Showing deterministic rule-based analysis.'
      );
    } finally {
      setLoading(false);
    }
  };

  const ListBlock = ({ title, items }: { title: string; items: string[] }) => (
    <div className="bg-white border border-slate-200 rounded-lg p-5">
      <h3 className="text-sm font-semibold text-slate-900 mb-3">{title}</h3>
      <ul className="space-y-2 text-sm text-slate-700 leading-relaxed list-disc pl-5">
        {items.map((item, idx) => (
          <li key={idx}>{item}</li>
        ))}
      </ul>
    </div>
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="AI Financial Advisor"
        subtitle={`Structured credit commentary generated strictly from calculated ${current.financialYear} figures — no invented metrics.`}
        action={
          <>
            <button
              type="button"
              onClick={handleGenerateRuleBased}
              className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            >
              Run Rule-Based Summary
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={handleGenerateGemini}
              className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-50 cursor-pointer whitespace-nowrap"
            >
              {loading ? 'Analyzing...' : 'Generate with Gemini AI'}
            </button>
          </>
        }
      />

      {/* Explicit Source Provenance Banner */}
      <div className="bg-white border border-slate-200 rounded-md px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="text-slate-700">
          <span className="font-semibold text-slate-900">Summary Source: </span>
          {activeNarrative.source === 'gemini'
            ? `AI-Generated (${activeNarrative.modelLabel})`
            : `Rule-Based Deterministic Summary (${activeNarrative.modelLabel})`}
          <span className="mx-2 text-slate-300">·</span>
          <span className="text-slate-500">Generated {formatDateIN(activeNarrative.generatedAt)}</span>
        </div>
        <div className="text-slate-500">
          Server Gemini endpoint: {serverHealth.geminiConfigured ? 'Configured' : 'Unavailable — rule-based active'}
        </div>
      </div>

      {errorMsg && (
        <div className="bg-[#FFFBEB] border border-[#FDE68A] text-[#B45309] rounded-md px-4 py-2.5 text-sm">
          {errorMsg}
        </div>
      )}

      {/* Executive Summary */}
      <div className="bg-white border border-slate-200 rounded-lg p-6">
        <h2 className="text-base font-semibold text-slate-900 mb-2">Executive Financial Summary</h2>
        <p className="text-sm text-slate-700 leading-relaxed">{activeNarrative.executiveSummary}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ListBlock title="Key Strengths" items={activeNarrative.keyStrengths} />
        <ListBlock title="Financial Weaknesses" items={activeNarrative.financialWeaknesses} />
        <ListBlock title="Liquidity Concerns" items={activeNarrative.liquidityConcerns} />
        <ListBlock title="Working Capital Issues" items={activeNarrative.workingCapitalIssues} />
        <ListBlock title="Repayment Capacity" items={activeNarrative.repaymentCapacity} />
        <ListBlock title="Immediate Management Actions" items={activeNarrative.immediateActions} />
        <ListBlock title="Medium-Term Actions" items={activeNarrative.mediumTermActions} />
        <ListBlock title="Additional Information Required" items={activeNarrative.additionalInfoRequired} />
      </div>
    </div>
  );
}
