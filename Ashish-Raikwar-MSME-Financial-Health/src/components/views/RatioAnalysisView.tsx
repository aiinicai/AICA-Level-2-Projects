import React, { useState } from 'react';
import {
  DisplayUnit,
  FinancialStatement,
  RatioCategory,
  RatioResult,
} from '../../types/financial';
import { ComputedRatioBundle } from '../../engines/financialEngine';
import { buildRatiosCsv } from '../../services/reportService';
import { triggerTextDownload } from '../../services/storageService';
import { formatDays, formatINR, formatPercent, formatRatio } from '../../utils/formatters';
import { RiskBadge, SectionHeader } from '../shared/RiskBadge';

const CATEGORIES: Array<'All' | RatioCategory> = [
  'All',
  'Profitability',
  'Liquidity',
  'Leverage',
  'Repayment Capacity',
  'Operating Efficiency',
];

function formatRatioValue(r: RatioResult, val: number | null, unit: DisplayUnit): string {
  if (val === null) return 'Not Available';
  if (r.unit === 'percent') return formatPercent(val, 2);
  if (r.unit === 'days') return formatDays(val, 1);
  if (r.unit === 'currency') return formatINR(val, unit);
  return formatRatio(val, 'x', 2);
}

function formatChange(r: RatioResult, unit: DisplayUnit): string {
  if (r.change === null) return '—';
  const sign = r.change > 0 ? '+' : '';
  if (r.unit === 'percent') return `${sign}${r.change.toFixed(2)} pp`;
  if (r.unit === 'days') return `${sign}${r.change.toFixed(1)} d`;
  if (r.unit === 'currency') return `${sign}${formatINR(r.change, unit)}`;
  return `${sign}${r.change.toFixed(2)}x`;
}

export function RatioAnalysisView({
  companyName,
  current,
  previous,
  bundle,
  unit,
}: {
  companyName: string;
  current: FinancialStatement;
  previous: FinancialStatement | null;
  bundle: ComputedRatioBundle;
  unit: DisplayUnit;
}) {
  const [selectedCategory, setSelectedCategory] = useState<'All' | RatioCategory>('All');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [showUnavailable, setShowUnavailable] = useState(false);

  const categoryRatios =
    selectedCategory === 'All'
      ? bundle.ratios
      : bundle.ratios.filter((r) => r.category === selectedCategory);
  const unavailableCount = categoryRatios.filter((r) => r.currentValue === null).length;
  const visibleRatios = showUnavailable
    ? categoryRatios
    : categoryRatios.filter((r) => r.currentValue !== null);

  const handleExportCsv = () => {
    const csv = buildRatiosCsv(
      companyName,
      current.financialYear,
      previous?.financialYear ?? null,
      bundle.ratios,
      unit
    );
    triggerTextDownload(
      csv,
      `${companyName.replace(/[^a-z0-9]+/gi, '_')}_${current.financialYear.replace(/\s+/g, '')}_Ratios.csv`,
      'text/csv;charset=utf-8'
    );
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Financial Ratio Analysis"
        subtitle={`Deterministic calculations for ${current.financialYear}${previous ? ` vs ${previous.financialYear}` : ''}. Click any row to inspect formula and inputs.`}
        action={
          <button
            type="button"
            onClick={handleExportCsv}
            className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
          >
            Export Ratios CSV
          </button>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-200/70 rounded-lg w-fit">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                selectedCategory === cat
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
        {unavailableCount > 0 && (
          <button
            type="button"
            onClick={() => setShowUnavailable((v) => !v)}
            className="text-xs font-medium text-slate-600 hover:text-slate-900 underline cursor-pointer"
          >
            {showUnavailable
              ? `Hide ${unavailableCount} unavailable ratio(s)`
              : `Show ${unavailableCount} unavailable ratio(s)`}
          </button>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs font-medium text-slate-600">
                <th className="py-3 px-4 text-left">Ratio &amp; Category</th>
                <th className="py-3 px-4 text-right">{current.financialYear}</th>
                <th className="py-3 px-4 text-right">{previous?.financialYear ?? 'Prior FY'}</th>
                <th className="py-3 px-4 text-right">YoY Change</th>
                <th className="py-3 px-4 text-left">Status</th>
                <th className="py-3 px-4 text-left hidden lg:table-cell">Formula</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visibleRatios.map((r) => {
                const isOpen = expandedId === r.id;
                return (
                  <React.Fragment key={r.id}>
                    <tr
                      onClick={() => setExpandedId(isOpen ? null : r.id)}
                      className="hover:bg-slate-50 cursor-pointer transition-colors"
                    >
                      <td className="py-3 px-4">
                        <div className="font-medium text-slate-900">{r.name}</div>
                        <div className="text-xs text-slate-500">
                          {r.category}
                          {r.usesClosingApprox && ' · Closing-balance approx.'}
                          {r.unavailableReason && ` · ${r.unavailableReason}`}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-right font-num font-semibold text-slate-900 whitespace-nowrap">
                        {formatRatioValue(r, r.currentValue, unit)}
                      </td>
                      <td className="py-3 px-4 text-right font-num text-slate-600 whitespace-nowrap">
                        {formatRatioValue(r, r.previousValue, unit)}
                      </td>
                      <td className="py-3 px-4 text-right font-num text-slate-700 whitespace-nowrap">
                        {formatChange(r, unit)}
                      </td>
                      <td className="py-3 px-4">
                        <RiskBadge level={r.status} compact />
                      </td>
                      <td className="py-3 px-4 text-xs text-slate-500 hidden lg:table-cell max-w-xs">
                        {r.formula}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-slate-50/80">
                        <td colSpan={6} className="px-4 py-4">
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                            <div>
                              <span className="font-semibold text-slate-700 block mb-1">
                                Formula
                              </span>
                              <span className="text-slate-600 font-mono">{r.formula}</span>
                            </div>
                            <div>
                              <span className="font-semibold text-slate-700 block mb-1">
                                Inputs Used (Raw ₹ INR)
                              </span>
                              <span className="text-slate-600 font-num">{r.inputsUsed}</span>
                            </div>
                            <div>
                              <span className="font-semibold text-slate-700 block mb-1">
                                Analytical Interpretation
                              </span>
                              <span className="text-slate-600">{r.interpretation}</span>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg p-4 text-xs text-slate-600 leading-relaxed space-y-1">
        <p>
          <span className="font-semibold text-slate-800">DSCR Cash-Accrual Method:</span>{' '}
          (PAT + Depreciation + Interest) ÷ (Interest + Scheduled Principal Repayment).
        </p>
        <p>
          <span className="font-semibold text-slate-800">Turnover Balance Convention:</span>{' '}
          Average balances ((Opening + Closing) ÷ 2) are used whenever opening balances exist explicitly or from the prior financial year. Ratios marked <em>Closing-balance approx.</em> fall back to closing balances.
        </p>
      </div>
    </div>
  );
}
