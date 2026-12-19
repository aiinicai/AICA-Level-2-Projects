import React, { useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  CashFlowWeek,
  DisplayUnit,
  ScenarioAdjustments,
  ScenarioId,
} from '../../types/financial';
import { runCashFlowScenario, SCENARIO_PRESETS } from '../../engines/forecastEngine';
import {
  formatCompactAxisINR,
  formatDateIN,
  formatINR,
  parseStrictNumber,
} from '../../utils/formatters';
import { SectionHeader } from '../shared/RiskBadge';

export function CashFlowPlannerView({
  baseline,
  unit,
  onSaveBaseline,
}: {
  baseline: CashFlowWeek[];
  unit: DisplayUnit;
  onSaveBaseline: (next: CashFlowWeek[]) => void;
}) {
  const [selectedScenario, setSelectedScenario] = useState<ScenarioId>('base');
  const [customAdj, setCustomAdj] = useState<ScenarioAdjustments>({
    ...SCENARIO_PRESETS.base.adjustments,
  });
  const [editMode, setEditMode] = useState(false);

  const handleSelectScenario = (id: ScenarioId) => {
    setSelectedScenario(id);
    setCustomAdj({ ...SCENARIO_PRESETS[id].adjustments });
  };

  const baseResult = runCashFlowScenario(baseline, 'base', SCENARIO_PRESETS.base.adjustments);
  const optResult = runCashFlowScenario(
    baseline,
    'optimistic',
    SCENARIO_PRESETS.optimistic.adjustments
  );
  const downResult = runCashFlowScenario(
    baseline,
    'downside',
    SCENARIO_PRESETS.downside.adjustments
  );
  const activeResult = runCashFlowScenario(
    baseline,
    selectedScenario,
    customAdj,
    `${SCENARIO_PRESETS[selectedScenario].label} (Active)`
  );

  const comparisonChart = baseResult.weeks.map((bw, idx) => ({
    week: `W${bw.weekNumber}`,
    base: bw.closingCash,
    optimistic: optResult.weeks[idx]?.closingCash ?? 0,
    downside: downResult.weeks[idx]?.closingCash ?? 0,
    active: activeResult.weeks[idx]?.closingCash ?? 0,
  }));

  const updateWeekField = (
    weekNumber: number,
    field: keyof CashFlowWeek,
    raw: string
  ) => {
    const val = parseStrictNumber(raw) ?? 0;
    onSaveBaseline(
      baseline.map((w) => (w.weekNumber === weekNumber ? { ...w, [field]: val } : w))
    );
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="13-Week Cash Flow Planner"
        subtitle="Assumption-based rolling weekly forecast carrying closing cash into the next week's opening balance."
        action={
          <button
            type="button"
            onClick={() => setEditMode((v) => !v)}
            className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
          >
            {editMode ? 'Done Editing Baseline' : 'Edit Weekly Inputs'}
          </button>
        }
      />

      {/* Assumption disclaimer */}
      <div className="bg-slate-50 border border-slate-200 rounded-md px-4 py-2.5 text-xs text-slate-600">
        All cash flow projections are assumption-based operational forecasts derived from your weekly schedule and scenario sliders.
      </div>

      {/* Scenario Selector */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg">
          {(['base', 'optimistic', 'downside'] as ScenarioId[]).map((id) => (
            <button
              key={id}
              type="button"
              onClick={() => handleSelectScenario(id)}
              className={`px-3.5 py-2 text-xs sm:text-sm font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                selectedScenario === id
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {SCENARIO_PRESETS[id].label}
            </button>
          ))}
        </div>
        <span className="text-xs text-slate-500">
          {SCENARIO_PRESETS[selectedScenario].description}
        </span>
      </div>

      {/* 6 Summary KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">Min Cash Balance</span>
          <div className={`mt-1 font-num text-base font-semibold ${activeResult.minimumCashBalance < 0 ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
            {formatINR(activeResult.minimumCashBalance, unit)}
          </div>
          <span className="text-[11px] text-slate-500">Week {activeResult.minimumCashWeek}</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">First Deficit Week</span>
          <div className={`mt-1 font-num text-base font-semibold ${activeResult.firstDeficitWeek ? 'text-[#B91C1C]' : 'text-[#15803D]'}`}>
            {activeResult.firstDeficitWeek ? `Week ${activeResult.firstDeficitWeek}` : 'None'}
          </div>
          <span className="text-[11px] text-slate-500">Closing cash &lt; 0</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">Max Funding Gap</span>
          <div className={`mt-1 font-num text-base font-semibold ${activeResult.maximumFundingGap > 0 ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
            {formatINR(activeResult.maximumFundingGap, unit)}
          </div>
          <span className="text-[11px] text-slate-500">Peak overdraft need</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">Total Collections</span>
          <div className="mt-1 font-num text-base font-semibold text-slate-900">
            {formatINR(activeResult.totalCollections, unit)}
          </div>
          <span className="text-[11px] text-slate-500">13-week inflows</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">Total Payments</span>
          <div className="mt-1 font-num text-base font-semibold text-slate-900">
            {formatINR(activeResult.totalPayments, unit)}
          </div>
          <span className="text-[11px] text-slate-500">13-week outflows</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-3.5">
          <span className="text-[11px] font-medium text-slate-500">Ending Cash (W13)</span>
          <div className={`mt-1 font-num text-base font-semibold ${activeResult.endingCash < 0 ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
            {formatINR(activeResult.endingCash, unit)}
          </div>
          <span className="text-[11px] text-slate-500">Final closing cash</span>
        </div>
      </div>

      {/* Sliders + Comparison Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-5">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Stress Scenario Sliders</h2>
            <p className="text-xs text-slate-500">Fine-tune active scenario assumptions</p>
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span className="text-slate-700">Collection Delay</span>
              <span className="font-num text-slate-900">{customAdj.collectionDelayWeeks} week(s)</span>
            </div>
            <input
              type="range"
              min={0}
              max={4}
              step={1}
              value={customAdj.collectionDelayWeeks}
              onChange={(e) =>
                setCustomAdj((a) => ({ ...a, collectionDelayWeeks: Number(e.target.value) }))
              }
              className="w-full accent-[#0F766E]"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span className="text-slate-700">Collection Shortfall / Uplift</span>
              <span className="font-num text-slate-900">
                {customAdj.collectionShortfallPct > 0
                  ? `−${customAdj.collectionShortfallPct}% shortfall`
                  : customAdj.collectionShortfallPct < 0
                  ? `+${Math.abs(customAdj.collectionShortfallPct)}% uplift`
                  : '0%'}
              </span>
            </div>
            <input
              type="range"
              min={-20}
              max={40}
              step={1}
              value={customAdj.collectionShortfallPct}
              onChange={(e) =>
                setCustomAdj((a) => ({ ...a, collectionShortfallPct: Number(e.target.value) }))
              }
              className="w-full accent-[#0F766E]"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span className="text-slate-700">Expense Increase (Salaries + Opex)</span>
              <span className="font-num text-slate-900">
                {customAdj.expenseIncreasePct >= 0 ? '+' : ''}
                {customAdj.expenseIncreasePct}%
              </span>
            </div>
            <input
              type="range"
              min={-15}
              max={40}
              step={1}
              value={customAdj.expenseIncreasePct}
              onChange={(e) =>
                setCustomAdj((a) => ({ ...a, expenseIncreasePct: Number(e.target.value) }))
              }
              className="w-full accent-[#0F766E]"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span className="text-slate-700">Supplier Payment Timing</span>
              <span className="font-num text-slate-900">
                {customAdj.supplierPaymentTimingWeeks === 0
                  ? 'On schedule'
                  : customAdj.supplierPaymentTimingWeeks > 0
                  ? `Defer +${customAdj.supplierPaymentTimingWeeks} wk`
                  : `Advance ${customAdj.supplierPaymentTimingWeeks} wk`}
              </span>
            </div>
            <input
              type="range"
              min={-2}
              max={2}
              step={1}
              value={customAdj.supplierPaymentTimingWeeks}
              onChange={(e) =>
                setCustomAdj((a) => ({
                  ...a,
                  supplierPaymentTimingWeeks: Number(e.target.value),
                }))
              }
              className="w-full accent-[#0F766E]"
            />
          </div>
        </div>

        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-slate-900">Scenario Comparison — Closing Cash</h2>
          <p className="text-xs text-slate-500 mb-4">Base vs Optimistic vs Downside vs Active slider curve</p>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={comparisonChart} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="week" tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis
                  tickFormatter={(v) => formatCompactAxisINR(v, unit)}
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  width={56}
                />
                <Tooltip formatter={(val: unknown) => formatINR(Number(val), unit)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <ReferenceLine y={0} stroke="#B91C1C" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="optimistic" name="Optimistic" stroke="#15803D" strokeWidth={1.8} strokeDasharray="4 3" dot={false} />
                <Line type="monotone" dataKey="base" name="Base Case" stroke="#0F172A" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="downside" name="Downside" stroke="#B91C1C" strokeWidth={1.8} strokeDasharray="4 3" dot={false} />
                <Line type="monotone" dataKey="active" name="Active Sliders" stroke="#0F766E" strokeWidth={3} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Weekly Schedule Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            13-Week Cash Flow Schedule ({activeResult.scenarioLabel})
          </h3>
          {editMode && (
            <span className="text-xs text-[#0F766E] font-medium">
              Editing all 11 weekly baseline fields in raw ₹ INR (Week 1 opening cash carries forward)
            </span>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="py-2.5 px-3 text-left sticky left-0 bg-slate-50">Week</th>
                <th className="py-2.5 px-2 text-right">Opening</th>
                <th className="py-2.5 px-2 text-right">Collections</th>
                <th className="py-2.5 px-2 text-right">Other In</th>
                <th className="py-2.5 px-2 text-right">Suppliers</th>
                <th className="py-2.5 px-2 text-right">Salaries</th>
                <th className="py-2.5 px-2 text-right">Opex</th>
                {editMode ? (
                  <>
                    <th className="py-2.5 px-2 text-right">Taxes</th>
                    <th className="py-2.5 px-2 text-right">Interest</th>
                    <th className="py-2.5 px-2 text-right">Principal</th>
                    <th className="py-2.5 px-2 text-right">Capex</th>
                    <th className="py-2.5 px-2 text-right">Other Out</th>
                  </>
                ) : (
                  <>
                    <th className="py-2.5 px-2 text-right">Tax/Int/Prin</th>
                    <th className="py-2.5 px-2 text-right">Capex/Other</th>
                  </>
                )}
                <th className="py-2.5 px-3 text-right">Closing</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(editMode ? baseline : activeResult.weeks).map((w, idx) => {
                const calc = activeResult.weeks[idx];
                const debtTax = w.taxes + w.interest + w.principalRepayments;
                const capOther = w.capex + w.otherOutflows;
                const renderEditInput = (field: keyof CashFlowWeek, value: number, widthCls = 'w-20') => (
                  <input
                    key={`${w.weekStartDate}-${w.weekNumber}-${field}-${value}`}
                    type="number"
                    defaultValue={value}
                    onBlur={(e) => updateWeekField(w.weekNumber, field, e.target.value)}
                    className={`${widthCls} text-right font-num px-1.5 py-1 border border-slate-300 rounded bg-white`}
                  />
                );
                return (
                  <tr
                    key={`${w.weekStartDate}-${w.weekNumber}`}
                    className={!editMode && calc.isDeficit ? 'bg-[#FEF2F2]/70' : 'hover:bg-slate-50'}
                  >
                    <td className="py-2 px-3 whitespace-nowrap sticky left-0 bg-inherit font-medium text-slate-900">
                      W{w.weekNumber} <span className="text-slate-400 font-normal">· {formatDateIN(w.weekStartDate).slice(0, 6)}</span>
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode && w.weekNumber === 1
                        ? renderEditInput('openingCash', w.openingCash, 'w-24')
                        : formatINR(calc.openingCash, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode
                        ? renderEditInput('expectedCollections', w.expectedCollections, 'w-24')
                        : formatINR(w.expectedCollections, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode
                        ? renderEditInput('otherInflows', w.otherInflows)
                        : formatINR(w.otherInflows, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode
                        ? renderEditInput('supplierPayments', w.supplierPayments, 'w-24')
                        : formatINR(w.supplierPayments, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode
                        ? renderEditInput('salaries', w.salaries)
                        : formatINR(w.salaries, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                      {editMode
                        ? renderEditInput('operatingExpenses', w.operatingExpenses)
                        : formatINR(w.operatingExpenses, unit)}
                    </td>
                    {editMode ? (
                      <>
                        <td className="py-2 px-2 text-right whitespace-nowrap">
                          {renderEditInput('taxes', w.taxes)}
                        </td>
                        <td className="py-2 px-2 text-right whitespace-nowrap">
                          {renderEditInput('interest', w.interest)}
                        </td>
                        <td className="py-2 px-2 text-right whitespace-nowrap">
                          {renderEditInput('principalRepayments', w.principalRepayments)}
                        </td>
                        <td className="py-2 px-2 text-right whitespace-nowrap">
                          {renderEditInput('capex', w.capex)}
                        </td>
                        <td className="py-2 px-2 text-right whitespace-nowrap">
                          {renderEditInput('otherOutflows', w.otherOutflows)}
                        </td>
                      </>
                    ) : (
                      <>
                        <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                          {formatINR(debtTax, unit)}
                        </td>
                        <td className="py-2 px-2 text-right font-num whitespace-nowrap">
                          {formatINR(capOther, unit)}
                        </td>
                      </>
                    )}
                    <td className={`py-2 px-3 text-right font-num font-semibold whitespace-nowrap ${calc.isDeficit ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
                      {formatINR(calc.closingCash, unit)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
