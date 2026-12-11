import React, {useState} from 'react';
import {
  ArrowUpRight,
  ArrowDownRight,
  FileSpreadsheet,
  SlidersHorizontal,
  FileDown,
} from 'lucide-react';
import {
  BalanceSheetResult,
  CapstoneProfile,
  CurrencyMode,
  FinancialRatios,
  MonthlyTrendPoint,
  NavTab,
} from '../types/finance';
import {ComputedPnL, formatMoney} from '../utils/accountingEngine';
import {ChartMetric, MonthlyCharts} from './MonthlyCharts';

interface OverviewViewProps {
  profile: CapstoneProfile;
  pnl: ComputedPnL;
  bs: BalanceSheetResult;
  trends: MonthlyTrendPoint[];
  ratios: FinancialRatios;
  currency: CurrencyMode;
  onNavigate: (tab: NavTab) => void;
  onExportPresentation: () => void;
}

export const OverviewView: React.FC<OverviewViewProps> = ({
  profile,
  pnl,
  bs,
  trends,
  ratios,
  currency,
  onNavigate,
  onExportPresentation,
}) => {
  const [chartMetric, setChartMetric] = useState<ChartMetric>('revenue');

  const revVar = pnl.totals.revenueActual - pnl.totals.revenueBudget;
  const revVarPct =
    pnl.totals.revenueBudget !== 0
      ? (revVar / Math.abs(pnl.totals.revenueBudget)) * 100
      : 0;

  const ebitdaVar = pnl.totals.ebitdaActual - pnl.totals.ebitdaBudget;
  const ebitdaVarPct =
    pnl.totals.ebitdaBudget !== 0
      ? (ebitdaVar / Math.abs(pnl.totals.ebitdaBudget)) * 100
      : 0;

  const patVar = pnl.totals.netProfitActual - pnl.totals.netProfitBudget;
  const patVarPct =
    pnl.totals.netProfitBudget !== 0
      ? (patVar / Math.abs(pnl.totals.netProfitBudget)) * 100
      : 0;

  const kpis = [
    {
      label: 'Revenue from Operations',
      actual: formatMoney(pnl.totals.revenueActual, currency),
      budget: formatMoney(pnl.totals.revenueBudget, currency),
      varianceText: `${revVar >= 0 ? 'Favorable' : 'Unfavorable'} ${revVar >= 0 ? '+' : ''}${revVarPct.toFixed(1)}% vs budget`,
      isFavorable: revVar >= 0,
      surface: 'bg-[#f4fbf8]',
    },
    {
      label: 'Operating EBITDA',
      actual: formatMoney(pnl.totals.ebitdaActual, currency),
      budget: formatMoney(pnl.totals.ebitdaBudget, currency),
      varianceText: `${ebitdaVar >= 0 ? 'Favorable' : 'Unfavorable'} ${ebitdaVar >= 0 ? '+' : ''}${ebitdaVarPct.toFixed(1)}% · ${ratios.ebitdaMarginPct.toFixed(1)}% margin`,
      isFavorable: ebitdaVar >= 0,
      surface: 'bg-[#f3f8ff]',
    },
    {
      label: 'Net Profit After Tax (PAT)',
      actual: formatMoney(pnl.totals.netProfitActual, currency),
      budget: formatMoney(pnl.totals.netProfitBudget, currency),
      varianceText: `${patVar >= 0 ? 'Favorable' : 'Unfavorable'} ${patVar >= 0 ? '+' : ''}${patVarPct.toFixed(1)}% · ${ratios.netProfitMarginPct.toFixed(1)}% margin`,
      isFavorable: patVar >= 0,
      surface: 'bg-[#f4fbf8]',
    },
    {
      label: 'Balance Sheet Footing',
      actual: formatMoney(bs.assets.total, currency),
      budget: `ROE ${ratios.returnOnEquityPct.toFixed(1)}%`,
      varianceText: bs.isBalanced
        ? 'Reconciled · Assets equal Equity & Liabilities'
        : `Variance of ${formatMoney(bs.difference, currency)}`,
      isFavorable: bs.isBalanced,
      surface: 'bg-[#f3f8ff]',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Executive Context Banner */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>ICAI AICA Level-2 Capstone</span>
            <span aria-hidden="true">·</span>
            <span>{profile.financialYear}</span>
            <span aria-hidden="true">·</span>
            <span>Candidate: {profile.studentName}</span>
          </div>
          <h2 className="text-xl font-bold text-[#0f2926] mt-1">
            {profile.companyName}
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => onNavigate('trial-balance')}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-medium text-[#0f2926] bg-[#eef7f3] hover:bg-[#e1f2ea] border border-[#cde3db] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-[#0f766e]" />
            <span>Upload Trial Balance</span>
          </button>
          <button
            type="button"
            onClick={() => onNavigate('budget-editor')}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-medium text-[#0369a1] bg-[#eff7ff] hover:bg-[#e2f0ff] border border-[#c7def8] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            <span>Edit Budgeted P&L</span>
          </button>
          <button
            type="button"
            onClick={onExportPresentation}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <FileDown className="w-3.5 h-3.5" />
            <span>Export Presentation PDF</span>
          </button>
        </div>
      </div>

      {/* 4-Column KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpis.map((kpi) => (
          <div
            key={kpi.label}
            className={`${kpi.surface} border border-[#d5e7e1] rounded-xl p-4 flex flex-col justify-between`}
          >
            <div className="text-xs font-medium text-slate-600">
              {kpi.label}
            </div>
            <div className="font-numeric text-2xl font-semibold text-[#0f2926] mt-2 tracking-tight">
              {kpi.actual}
            </div>
            <div className="mt-3 pt-2.5 border-t border-[#dcebe6] flex flex-col gap-1 text-xs">
              <div className="flex items-center justify-between text-slate-500">
                <span>Target / Benchmark</span>
                <span className="font-numeric font-medium text-slate-700">
                  {kpi.budget}
                </span>
              </div>
              <div
                className={`inline-flex items-center gap-1 font-medium ${
                  kpi.isFavorable ? 'text-emerald-700' : 'text-red-600'
                }`}
              >
                {kpi.isFavorable ? (
                  <ArrowUpRight className="w-3.5 h-3.5 shrink-0" />
                ) : (
                  <ArrowDownRight className="w-3.5 h-3.5 shrink-0" />
                )}
                <span>{kpi.varianceText}</span>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Monthly Actual vs Budget Chart */}
      <MonthlyCharts
        trends={trends}
        currency={currency}
        metric={chartMetric}
        onMetricChange={setChartMetric}
      />

      {/* Bottom 2-Column Split: P&L Highlights + Ratio Health */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <div className="lg:col-span-7 bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-[#e6f1ed]">
              <div>
                <h3 className="text-base font-semibold text-[#0f2926]">
                  Profit & Loss Snapshot (Actual vs. Budget)
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Core Schedule III headings · Click full statement for ledger drilldown
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('pnl')}
                className="text-xs font-medium text-[#0f766e] hover:underline whitespace-nowrap shrink-0"
              >
                Open Full P&L
              </button>
            </div>

            <div className="overflow-x-auto mt-3">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-[#e6f1ed]">
                    <th className="text-left py-2 font-medium">Particulars</th>
                    <th className="text-right py-2 font-medium">Actual</th>
                    <th className="text-right py-2 font-medium">Budget</th>
                    <th className="text-right py-2 font-medium">Variance</th>
                    <th className="text-right py-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#eff6f3]">
                  {pnl.rows
                    .filter((r) =>
                      [
                        'revenue',
                        'cogs',
                        'grossProfit',
                        'employee',
                        'opex',
                        'ebitda',
                        'netProfit',
                      ].includes(r.key)
                    )
                    .map((row) => (
                      <tr
                        key={row.key}
                        className={
                          row.type === 'total'
                            ? 'bg-[#e8f7ef] font-semibold text-[#0f2926]'
                            : row.type === 'subtotal'
                              ? 'bg-[#f4fbf8] font-semibold text-[#0f2926]'
                              : 'hover:bg-[#f8fcfa]'
                        }
                      >
                        <td className="py-2.5 pr-3">{row.label}</td>
                        <td className="py-2.5 text-right font-numeric">
                          {formatMoney(row.actual, currency)}
                        </td>
                        <td className="py-2.5 text-right font-numeric text-slate-600">
                          {formatMoney(row.budget, currency)}
                        </td>
                        <td
                          className={`py-2.5 text-right font-numeric font-medium ${
                            row.status === 'Favorable'
                              ? 'text-emerald-700'
                              : row.status === 'Unfavorable'
                                ? 'text-red-600'
                                : 'text-slate-600'
                          }`}
                        >
                          {formatMoney(row.variance, currency)}
                        </td>
                        <td
                          className={`py-2.5 text-right font-medium ${
                            row.status === 'Favorable'
                              ? 'text-emerald-700'
                              : row.status === 'Unfavorable'
                                ? 'text-red-600'
                                : 'text-slate-500'
                          }`}
                        >
                          {row.status}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="lg:col-span-5 bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-[#e6f1ed]">
              <div>
                <h3 className="text-base font-semibold text-[#0f2926]">
                  Key Financial Ratios
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Computed automatically from P&L & Balance Sheet
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('balance-sheet')}
                className="text-xs font-medium text-[#0369a1] hover:underline whitespace-nowrap shrink-0"
              >
                Open Balance Sheet
              </button>
            </div>

            <div className="divide-y divide-[#eff6f3] mt-2">
              {[
                {
                  name: 'Gross Profit Margin',
                  val: `${ratios.grossMarginPct.toFixed(2)}%`,
                  note: 'Direct production & cost efficiency',
                },
                {
                  name: 'EBITDA Margin',
                  val: `${ratios.ebitdaMarginPct.toFixed(2)}%`,
                  note: 'Core operating profitability',
                },
                {
                  name: 'Net Profit Margin (PAT)',
                  val: `${ratios.netProfitMarginPct.toFixed(2)}%`,
                  note: 'Bottom-line earnings on revenue',
                },
                {
                  name: 'Current Ratio',
                  val: `${ratios.currentRatio.toFixed(2)}x`,
                  note:
                    ratios.currentRatio >= 1.33
                      ? 'Healthy liquidity (>= 1.33x)'
                      : 'Tight short-term liquidity',
                },
                {
                  name: 'Debt-to-Equity Ratio',
                  val: `${ratios.debtToEquity.toFixed(2)}x`,
                  note:
                    ratios.debtToEquity <= 1
                      ? 'Conservative leverage'
                      : 'Moderate-high leverage',
                },
                {
                  name: 'Return on Equity (ROE)',
                  val: `${ratios.returnOnEquityPct.toFixed(2)}%`,
                  note: 'Return on shareholders’ capital',
                },
                {
                  name: 'Net Working Capital',
                  val: formatMoney(ratios.workingCapital, currency),
                  note: 'Current Assets minus Current Liabilities',
                },
              ].map((item) => (
                <div
                  key={item.name}
                  className="py-2.5 flex items-center justify-between gap-4"
                >
                  <div>
                    <div className="text-xs font-medium text-[#0f2926]">
                      {item.name}
                    </div>
                    <div className="text-[11px] text-slate-500">{item.note}</div>
                  </div>
                  <div className="font-numeric text-sm font-semibold text-[#0f766e] whitespace-nowrap">
                    {item.val}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
