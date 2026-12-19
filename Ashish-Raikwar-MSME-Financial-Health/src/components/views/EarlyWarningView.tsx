import React, { useState } from 'react';
import {
  WarningLevel,
  WarningSignal,
  WarningThresholdConfig,
} from '../../types/financial';
import {
  DEFAULT_WARNING_THRESHOLDS,
  summarizeWarningCounts,
} from '../../engines/warningEngine';
import { RiskBadge, SectionHeader } from '../shared/RiskBadge';

const THRESHOLD_FIELDS: Array<{
  key: keyof WarningThresholdConfig;
  label: string;
  suffix: string;
  step: number;
}> = [
  { key: 'revenueDeclineAmberPct', label: 'Revenue Decline (Amber <)', suffix: '%', step: 1 },
  { key: 'revenueDeclineRedPct', label: 'Revenue Decline (Red ≤)', suffix: '%', step: 1 },
  { key: 'ebitdaMarginDropAmberBps', label: 'EBITDA Margin Drop (Amber ≥)', suffix: 'bps', step: 25 },
  { key: 'ebitdaMarginDropRedBps', label: 'EBITDA Margin Drop (Red ≥)', suffix: 'bps', step: 25 },
  { key: 'currentRatioAmberMin', label: 'Current Ratio (Amber <)', suffix: 'x', step: 0.05 },
  { key: 'currentRatioRedMin', label: 'Current Ratio (Red <)', suffix: 'x', step: 0.05 },
  { key: 'debtIncreaseAmberPct', label: 'Borrowings Growth (Amber ≥)', suffix: '%', step: 1 },
  { key: 'debtIncreaseRedPct', label: 'Borrowings Growth (Red ≥)', suffix: '%', step: 1 },
  { key: 'receivableDaysAmberMax', label: 'Receivable Days (Amber >)', suffix: 'days', step: 5 },
  { key: 'receivableDaysRedMax', label: 'Receivable Days (Red >)', suffix: 'days', step: 5 },
  { key: 'inventoryDaysAmberMax', label: 'Inventory Days (Amber >)', suffix: 'days', step: 5 },
  { key: 'inventoryDaysRedMax', label: 'Inventory Days (Red >)', suffix: 'days', step: 5 },
  { key: 'payableDaysAmberMax', label: 'Payable Days (Amber >)', suffix: 'days', step: 5 },
  { key: 'payableDaysRedMax', label: 'Payable Days (Red >)', suffix: 'days', step: 5 },
  { key: 'interestCoverageAmberMin', label: 'Interest Coverage (Amber <)', suffix: 'x', step: 0.1 },
  { key: 'interestCoverageRedMin', label: 'Interest Coverage (Red <)', suffix: 'x', step: 0.1 },
  { key: 'dscrAmberMin', label: 'DSCR (Amber <)', suffix: 'x', step: 0.05 },
  { key: 'dscrRedMin', label: 'DSCR (Red <)', suffix: 'x', step: 0.05 },
  { key: 'cccSpikeAmberDays', label: 'CCC YoY Spike (Amber ≥)', suffix: 'days', step: 5 },
  { key: 'cccSpikeRedDays', label: 'CCC YoY Spike (Red ≥)', suffix: 'days', step: 5 },
];

export function EarlyWarningView({
  warnings,
  thresholds,
  onUpdateThresholds,
}: {
  warnings: WarningSignal[];
  thresholds: WarningThresholdConfig;
  onUpdateThresholds: (next: WarningThresholdConfig) => void;
}) {
  const [filter, setFilter] = useState<'ALL' | WarningLevel>('ALL');
  const [showThresholds, setShowThresholds] = useState(false);
  const [showSkipped, setShowSkipped] = useState(false);

  const counts = summarizeWarningCounts(warnings);
  const visible =
    filter === 'ALL'
      ? showSkipped
        ? warnings
        : warnings.filter((w) => w.level !== 'NA')
      : warnings.filter((w) => w.level === filter);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Early Warning Signals"
        subtitle="Configurable rule-based screening across 12 stress indicators. Thresholds are illustrative analytical assumptions — not default probabilities."
        action={
          <button
            type="button"
            onClick={() => setShowThresholds((v) => !v)}
            className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
          >
            {showThresholds ? 'Hide Thresholds' : 'Edit Thresholds'}
          </button>
        }
      />

      {/* Summary Strip */}
      <div className={`grid grid-cols-2 ${showSkipped || counts.na === 0 ? 'sm:grid-cols-4' : 'sm:grid-cols-3'} gap-3`}>
        {[
          { label: 'RED – High Concern', value: counts.red, cls: 'text-[#B91C1C]' },
          { label: 'AMBER – Attention Required', value: counts.amber, cls: 'text-[#B45309]' },
          { label: 'GREEN – Healthy', value: counts.green, cls: 'text-[#15803D]' },
          ...(showSkipped ? [{ label: 'Skipped (No Data)', value: counts.na, cls: 'text-slate-600' }] : []),
        ].map((item) => (
          <div key={item.label} className="bg-white border border-slate-200 rounded-lg p-4">
            <span className="text-xs font-medium text-slate-500">{item.label}</span>
            <div className={`mt-1 font-num text-2xl font-semibold ${item.cls}`}>{item.value}</div>
          </div>
        ))}
      </div>

      {/* Editable Thresholds */}
      {showThresholds && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
          <div className="flex items-center justify-between gap-2 flex-wrap border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Illustrative Analytical Thresholds
              </h2>
              <p className="text-xs text-slate-500">
                Changes immediately re-evaluate all 12 warning rules across the platform.
              </p>
            </div>
            <button
              type="button"
              onClick={() => onUpdateThresholds({ ...DEFAULT_WARNING_THRESHOLDS })}
              className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              Reset Defaults
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {THRESHOLD_FIELDS.map((tf) => (
              <div key={tf.key}>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  {tf.label}
                </label>
                <div className="flex items-center gap-1.5">
                  <input
                    type="number"
                    step={tf.step}
                    value={thresholds[tf.key]}
                    onChange={(e) =>
                      onUpdateThresholds({
                        ...thresholds,
                        [tf.key]: Number(e.target.value),
                      })
                    }
                    className="w-full font-num text-xs px-2.5 py-1.5 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                  />
                  <span className="text-[11px] text-slate-500 shrink-0">{tf.suffix}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg w-fit flex-wrap">
          {(['ALL', 'RED', 'AMBER', 'GREEN'] as const).map((lvl) => (
            <button
              key={lvl}
              type="button"
              onClick={() => setFilter(lvl)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                filter === lvl
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {lvl === 'ALL' ? 'Active Rules' : lvl}
            </button>
          ))}
        </div>
        {counts.na > 0 && (
          <button
            type="button"
            onClick={() => {
              const next = !showSkipped;
              setShowSkipped(next);
              if (!next && filter === 'NA') setFilter('ALL');
            }}
            className="text-xs font-medium text-slate-600 hover:text-slate-900 underline cursor-pointer"
          >
            {showSkipped
              ? `Hide ${counts.na} skipped rule(s)`
              : `Show ${counts.na} skipped rule(s) (missing data)`}
          </button>
        )}
      </div>

      {/* Warning Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {visible.map((w) => (
          <div key={w.id} className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-slate-900">{w.ruleName}</h3>
                <p className="text-xs text-slate-500">{w.category}</p>
              </div>
              <RiskBadge level={w.level} />
            </div>

            <p className="text-sm text-slate-700 leading-relaxed">{w.reasonForWarning}</p>

            <div className="pt-2 border-t border-slate-100 space-y-1.5 text-xs">
              <div>
                <span className="font-semibold text-slate-700">Supporting Figures: </span>
                <span className="font-num text-slate-600">{w.supportingFigures}</span>
              </div>
              <div>
                <span className="font-semibold text-slate-700">Prior Year Comparison: </span>
                <span className="font-num text-slate-600">{w.previousYearComparison}</span>
              </div>
              <div>
                <span className="font-semibold text-slate-700">Risk Description: </span>
                <span className="text-slate-600">{w.riskDescription}</span>
              </div>
              <div>
                <span className="font-semibold text-slate-700">Suggested Action: </span>
                <span className="text-slate-800">{w.suggestedAction}</span>
              </div>
              <div className="text-slate-500 pt-1">{w.thresholdUsed}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
