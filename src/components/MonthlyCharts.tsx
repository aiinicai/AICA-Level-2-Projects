import React, {useState} from 'react';
import {CurrencyMode, MonthlyTrendPoint} from '../types/finance';
import {formatMoney} from '../utils/accountingEngine';

export type ChartMetric = 'revenue' | 'grossProfit' | 'ebitda' | 'pat';

interface MonthlyChartsProps {
  trends: MonthlyTrendPoint[];
  currency: CurrencyMode;
  metric: ChartMetric;
  onMetricChange: (m: ChartMetric) => void;
}

const METRIC_LABELS: Record<ChartMetric, string> = {
  revenue: 'Revenue',
  grossProfit: 'Gross Profit',
  ebitda: 'EBITDA',
  pat: 'Net Profit (PAT)',
};

export const MonthlyCharts: React.FC<MonthlyChartsProps> = ({
  trends,
  currency,
  metric,
  onMetricChange,
}) => {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  const getValues = (t: MonthlyTrendPoint) => {
    switch (metric) {
      case 'revenue':
        return {actual: t.revenueActual, budget: t.revenueBudget};
      case 'grossProfit':
        return {actual: t.grossProfitActual, budget: t.grossProfitBudget};
      case 'ebitda':
        return {actual: t.ebitdaActual, budget: t.ebitdaBudget};
      case 'pat':
        return {actual: t.patActual, budget: t.patBudget};
    }
  };

  const series = trends.map((t) => {
    const {actual, budget} = getValues(t);
    const variance = actual - budget;
    const variancePct =
      budget !== 0 ? (variance / Math.abs(budget)) * 100 : 0;
    return {
      month: t.month,
      actual,
      budget,
      variance,
      variancePct,
    };
  });

  const maxAbs = Math.max(
    1,
    ...series.map((s) => Math.max(Math.abs(s.actual), Math.abs(s.budget)))
  );
  const maxVarAbs = Math.max(1, ...series.map((s) => Math.abs(s.variance)));

  // SVG dimensions for main combo chart
  const svgW = 760;
  const svgH = 260;
  const padL = 68;
  const padR = 20;
  const padT = 20;
  const padB = 34;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;
  const slotW = plotW / series.length;

  const yScale = (val: number) => {
    const clamped = Math.max(0, val);
    return padT + plotH - (clamped / (maxAbs * 1.12)) * plotH;
  };

  const linePoints = series
    .map((s, i) => {
      const cx = padL + i * slotW + slotW * 0.36;
      const cy = yScale(s.actual);
      return `${cx},${cy}`;
    })
    .join(' ');

  const hoveredItem = hoveredIdx !== null ? series[hoveredIdx] : null;

  return (
    <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#e6f1ed]">
        <div>
          <h3 className="text-base font-semibold text-[#0f2926]">
            Monthly Performance & Budget Variance
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Apr–Mar Actual vs. Budgeted {METRIC_LABELS[metric]} · Hover any month for variance details
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 bg-[#eef7f3] rounded-lg border border-[#d5e7e1]">
          {(['revenue', 'grossProfit', 'ebitda', 'pat'] as ChartMetric[]).map(
            (m) => (
              <button
                key={m}
                type="button"
                onClick={() => onMetricChange(m)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  metric === m
                    ? 'bg-white text-[#0f766e] shadow-xs border border-[#cde3db]'
                    : 'text-slate-600 hover:text-[#0f2926]'
                }`}
              >
                {METRIC_LABELS[m]}
              </button>
            )
          )}
        </div>
      </div>

      {/* Legend & Hover Telemetry Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 py-3 text-xs">
        <div className="flex items-center gap-5 text-slate-600">
          <span className="inline-flex items-center gap-2">
            <span className="w-3 h-3 rounded-xs bg-[#0f766e]" />
            <span>Actual {METRIC_LABELS[metric]}</span>
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="w-3 h-3 rounded-xs bg-[#60a5fa]" />
            <span>Budgeted {METRIC_LABELS[metric]}</span>
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="w-3 h-0.5 bg-[#065f46]" />
            <span>Actual Trendline</span>
          </span>
        </div>

        <div className="font-numeric text-xs text-slate-700 min-h-[20px]">
          {hoveredItem ? (
            <span className="inline-flex items-center gap-3">
              <strong className="font-semibold text-[#0f2926]">
                {hoveredItem.month}:
              </strong>
              <span>Actual {formatMoney(hoveredItem.actual, currency)}</span>
              <span aria-hidden="true">·</span>
              <span>Budget {formatMoney(hoveredItem.budget, currency)}</span>
              <span aria-hidden="true">·</span>
              <span
                className={
                  hoveredItem.variance >= 0
                    ? 'text-emerald-700 font-semibold'
                    : 'text-red-600 font-semibold'
                }
              >
                {hoveredItem.variance >= 0 ? 'Favorable +' : 'Unfavorable '}
                {formatMoney(hoveredItem.variance, currency)} (
                {hoveredItem.variancePct >= 0 ? '+' : ''}
                {hoveredItem.variancePct.toFixed(1)}%)
              </span>
            </span>
          ) : (
            <span className="text-slate-400">
              Hover over a monthly bar to inspect exact figures
            </span>
          )}
        </div>
      </div>

      {/* Primary Actual vs Budget Chart */}
      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${svgW} ${svgH}`}
          className="w-full min-w-[600px] h-auto select-none"
          role="img"
          aria-label={`Monthly Actual vs Budget ${METRIC_LABELS[metric]} chart`}
        >
          {/* Horizontal gridlines */}
          {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
            const val = maxAbs * 1.12 * tick;
            const y = padT + plotH - tick * plotH;
            return (
              <g key={tick}>
                <line
                  x1={padL}
                  y1={y}
                  x2={svgW - padR}
                  y2={y}
                  stroke={tick === 0 ? '#94a3b8' : '#e6f1ed'}
                  strokeWidth={tick === 0 ? 1.2 : 1}
                />
                <text
                  x={padL - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-slate-500 text-[10px] font-numeric"
                >
                  {formatMoney(val, currency, true)}
                </text>
              </g>
            );
          })}

          {/* Grouped Bars */}
          {series.map((s, idx) => {
            const groupX = padL + idx * slotW;
            const barW = Math.min(18, (slotW - 14) / 2);
            const actualX = groupX + slotW * 0.5 - barW - 1.5;
            const budgetX = groupX + slotW * 0.5 + 1.5;
            const actualY = yScale(s.actual);
            const budgetY = yScale(s.budget);
            const baseY = padT + plotH;
            const isHovered = hoveredIdx === idx;

            return (
              <g
                key={s.month}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="cursor-pointer"
              >
                {isHovered && (
                  <rect
                    x={groupX + 2}
                    y={padT}
                    width={slotW - 4}
                    height={plotH}
                    fill="#ecfdf5"
                    rx={4}
                  />
                )}
                <rect
                  x={actualX}
                  y={actualY}
                  width={barW}
                  height={Math.max(2, baseY - actualY)}
                  fill="#0f766e"
                  rx={2}
                />
                <rect
                  x={budgetX}
                  y={budgetY}
                  width={barW}
                  height={Math.max(2, baseY - budgetY)}
                  fill="#60a5fa"
                  rx={2}
                />
                <text
                  x={groupX + slotW * 0.5}
                  y={svgH - 10}
                  textAnchor="middle"
                  className={`text-[11px] ${
                    isHovered
                      ? 'fill-[#0f2926] font-semibold'
                      : 'fill-slate-600'
                  }`}
                >
                  {s.month}
                </text>
              </g>
            );
          })}

          {/* Trendline Overlay */}
          <polyline
            fill="none"
            stroke="#065f46"
            strokeWidth={1.75}
            strokeDasharray="3 2"
            points={linePoints}
          />
          {series.map((s, i) => (
            <circle
              key={`pt-${s.month}`}
              cx={padL + i * slotW + slotW * 0.36}
              cy={yScale(s.actual)}
              r={hoveredIdx === i ? 4 : 2.5}
              fill="#ffffff"
              stroke="#065f46"
              strokeWidth={1.75}
            />
          ))}
        </svg>
      </div>

      {/* Variance Divergence Strip */}
      <div className="mt-4 pt-4 border-t border-[#e6f1ed]">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-medium text-slate-700">
            Monthly Variance Divergence (Actual minus Budget)
          </span>
          <span className="text-xs text-slate-500">
            Above baseline = Favorable · Below baseline = Unfavorable
          </span>
        </div>
        <div className="grid grid-cols-12 gap-1.5 items-center h-20 pt-2">
          {series.map((s, idx) => {
            const pctHeight = Math.max(
              8,
              Math.round((Math.abs(s.variance) / maxVarAbs) * 100)
            );
            const isFav = s.variance >= 0;
            return (
              <div
                key={`var-${s.month}`}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                className="flex flex-col items-center justify-center h-full cursor-pointer group"
                title={`${s.month}: ${isFav ? 'Favorable' : 'Unfavorable'} ${formatMoney(s.variance, currency)}`}
              >
                <div className="w-full h-1/2 flex items-end justify-center pb-0.5 border-b border-slate-300">
                  {isFav && (
                    <div
                      style={{height: `${pctHeight}%`}}
                      className="w-3/5 bg-emerald-600 group-hover:bg-emerald-700 rounded-t-xs transition-all"
                    />
                  )}
                </div>
                <div className="w-full h-1/2 flex items-start justify-center pt-0.5">
                  {!isFav && (
                    <div
                      style={{height: `${pctHeight}%`}}
                      className="w-3/5 bg-red-500 group-hover:bg-red-600 rounded-b-xs transition-all"
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
        <div className="grid grid-cols-12 gap-1.5 text-center mt-1">
          {series.map((s) => (
            <span
              key={`lbl-${s.month}`}
              className={`font-numeric text-[10px] ${
                s.variance >= 0 ? 'text-emerald-700' : 'text-red-600'
              }`}
            >
              {s.variancePct >= 0 ? '+' : ''}
              {s.variancePct.toFixed(0)}%
            </span>
          ))}
        </div>
      </div>
    </div>
  );
};
