import React, {useState} from 'react';
import {CurrencyMode, MonthlyTrendPoint} from '../types/finance';
import {formatMoney} from '../utils/accountingEngine';
import {ChartMetric, MonthlyCharts} from './MonthlyCharts';

interface MonthlyTrendsViewProps {
  trends: MonthlyTrendPoint[];
  currency: CurrencyMode;
}

export const MonthlyTrendsView: React.FC<MonthlyTrendsViewProps> = ({
  trends,
  currency,
}) => {
  const [metric, setMetric] = useState<ChartMetric>('revenue');

  const totals = trends.reduce(
    (acc, t) => ({
      revA: acc.revA + t.revenueActual,
      revB: acc.revB + t.revenueBudget,
      gpA: acc.gpA + t.grossProfitActual,
      gpB: acc.gpB + t.grossProfitBudget,
      ebitdaA: acc.ebitdaA + t.ebitdaActual,
      ebitdaB: acc.ebitdaB + t.ebitdaBudget,
      patA: acc.patA + t.patActual,
      patB: acc.patB + t.patBudget,
    }),
    {
      revA: 0,
      revB: 0,
      gpA: 0,
      gpB: 0,
      ebitdaA: 0,
      ebitdaB: 0,
      patA: 0,
      patB: 0,
    }
  );

  return (
    <div className="space-y-6">
      <MonthlyCharts
        trends={trends}
        currency={currency}
        metric={metric}
        onMetricChange={setMetric}
      />

      {/* Full 12-Month Variance Table */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <div className="pb-4 border-b border-[#e6f1ed]">
          <h3 className="text-base font-semibold text-[#0f2926]">
            12-Month Actual vs. Budget Variance Matrix
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Monthly comparison across Revenue, Gross Profit, EBITDA, and Net
            Profit (PAT)
          </p>
        </div>

        <div className="overflow-x-auto mt-3">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#f4fbf8] text-slate-600 border-b border-[#d5e7e1]">
                <th className="text-left py-2.5 px-3 font-semibold">Month</th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  Rev Actual
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  Rev Budget
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  Rev Var (%)
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  EBITDA Actual
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  EBITDA Budget
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  PAT Actual
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  PAT Budget
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  PAT Variance
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#eff6f3]">
              {trends.map((t) => (
                <tr key={t.month} className="hover:bg-[#f8fcfa]">
                  <td className="py-2.5 px-3 font-semibold text-[#0f2926]">
                    {t.month}
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric">
                    {formatMoney(t.revenueActual, currency)}
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric text-slate-600">
                    {formatMoney(t.revenueBudget, currency)}
                  </td>
                  <td
                    className={`py-2.5 px-3 text-right font-numeric font-medium ${
                      t.revenueVariance >= 0
                        ? 'text-emerald-700'
                        : 'text-red-600'
                    }`}
                  >
                    {t.revenueVariancePct >= 0 ? '+' : ''}
                    {t.revenueVariancePct.toFixed(1)}%
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric">
                    {formatMoney(t.ebitdaActual, currency)}
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric text-slate-600">
                    {formatMoney(t.ebitdaBudget, currency)}
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric font-medium">
                    {formatMoney(t.patActual, currency)}
                  </td>
                  <td className="py-2.5 px-3 text-right font-numeric text-slate-600">
                    {formatMoney(t.patBudget, currency)}
                  </td>
                  <td
                    className={`py-2.5 px-3 text-right font-numeric font-medium ${
                      t.patVariance >= 0 ? 'text-emerald-700' : 'text-red-600'
                    }`}
                  >
                    {t.patVariance >= 0 ? 'Favorable +' : 'Unfavorable '}
                    {formatMoney(t.patVariance, currency)}
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-[#e8f7ef] font-bold text-[#0f2926] border-t border-[#b9d9ce]">
                <td className="py-3 px-3">FY Total</td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.revA, currency)}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.revB, currency)}
                </td>
                <td
                  className={`py-3 px-3 text-right font-numeric ${
                    totals.revA - totals.revB >= 0
                      ? 'text-emerald-700'
                      : 'text-red-600'
                  }`}
                >
                  {totals.revB !== 0
                    ? `${totals.revA - totals.revB >= 0 ? '+' : ''}${(
                        ((totals.revA - totals.revB) / totals.revB) *
                        100
                      ).toFixed(1)}%`
                    : '0.0%'}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.ebitdaA, currency)}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.ebitdaB, currency)}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.patA, currency)}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  {formatMoney(totals.patB, currency)}
                </td>
                <td
                  className={`py-3 px-3 text-right font-numeric ${
                    totals.patA - totals.patB >= 0
                      ? 'text-emerald-700'
                      : 'text-red-600'
                  }`}
                >
                  {formatMoney(totals.patA - totals.patB, currency)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </div>
  );
};
