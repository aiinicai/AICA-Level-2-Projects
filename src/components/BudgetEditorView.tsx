import React from 'react';
import {RotateCcw, Download, TrendingUp} from 'lucide-react';
import {
  BudgetPnLMap,
  CurrencyMode,
  FISCAL_MONTHS,
  FiscalMonth,
  PnLCategoryKey,
} from '../types/finance';
import {
  ComputedPnL,
  convertInputToInr,
  formatMoney,
  formatPlainNumber,
  getCurrencyUnitLabel,
  sumMonthly,
} from '../utils/accountingEngine';
import {downloadBudgetExcel} from '../utils/excelParser';

interface BudgetEditorViewProps {
  budget: BudgetPnLMap;
  pnl: ComputedPnL;
  currency: CurrencyMode;
  onUpdateCell: (key: PnLCategoryKey, month: FiscalMonth, amountInInr: number) => void;
  onUpdateAnnualTotal: (key: PnLCategoryKey, newAnnualInInr: number) => void;
  onApplyScenario: (
    scenario: 'rev-plus-10' | 'opex-minus-5' | 'match-actuals' | 'reset'
  ) => void;
}

const ORDERED_KEYS: PnLCategoryKey[] = [
  'revenue',
  'otherIncome',
  'cogs',
  'employee',
  'opex',
  'finance',
  'depreciation',
  'tax',
];

export const BudgetEditorView: React.FC<BudgetEditorViewProps> = ({
  budget,
  pnl,
  currency,
  onUpdateCell,
  onUpdateAnnualTotal,
  onApplyScenario,
}) => {
  const unitLabel = getCurrencyUnitLabel(currency);

  const getMonthMetric = (month: FiscalMonth) => {
    const rev = budget.revenue.monthly[month] || 0;
    const otherInc = budget.otherIncome.monthly[month] || 0;
    const cogs = budget.cogs.monthly[month] || 0;
    const emp = budget.employee.monthly[month] || 0;
    const opex = budget.opex.monthly[month] || 0;
    const fin = budget.finance.monthly[month] || 0;
    const dep = budget.depreciation.monthly[month] || 0;
    const tax = budget.tax.monthly[month] || 0;

    const grossProfit = rev - cogs;
    const ebitda = rev + otherInc - cogs - emp - opex;
    const pat = ebitda - fin - dep - tax;
    return {grossProfit, ebitda, pat};
  };

  const renderCalculatedRow = (
    label: string,
    getter: (m: FiscalMonth) => number,
    annualVal: number,
    actualCompare: number,
    highlightClass: string
  ) => (
    <tr className={highlightClass}>
      <td className="py-2.5 px-3 sticky left-0 z-10 bg-inherit font-semibold text-[#0f2926] whitespace-nowrap">
        {label}
      </td>
      <td className="py-2.5 px-2 text-right font-numeric font-semibold whitespace-nowrap">
        {formatMoney(annualVal, currency, true)}
      </td>
      <td className="py-2.5 px-2 text-right font-numeric text-slate-600 whitespace-nowrap">
        {formatMoney(actualCompare, currency, true)}
      </td>
      {FISCAL_MONTHS.map((m) => (
        <td
          key={`${label}-${m}`}
          className="py-2.5 px-2 text-right font-numeric whitespace-nowrap"
        >
          {formatPlainNumber(getter(m), currency)}
        </td>
      ))}
    </tr>
  );

  return (
    <div className="space-y-5">
      {/* Control Header */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs text-slate-500">
            Interactive FP&A Workspace · Active Scale: {unitLabel}
          </div>
          <h2 className="text-lg font-bold text-[#0f2926] mt-0.5">
            Editable Monthly Budgeted P&L (Apr–Mar)
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Edit any monthly cell or Annual Budget column directly. All variance
            reports, charts, and PDF exports update instantaneously.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onApplyScenario('rev-plus-10')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[#0f766e] bg-[#eef7f3] hover:bg-[#e1f2ea] border border-[#cde3db] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <TrendingUp className="w-3.5 h-3.5" />
            <span>+10% Revenue Target</span>
          </button>
          <button
            type="button"
            onClick={() => onApplyScenario('opex-minus-5')}
            className="px-3 py-1.5 text-xs font-medium text-[#0369a1] bg-[#eff7ff] hover:bg-[#e2f0ff] border border-[#c7def8] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            -5% Cost Optimization
          </button>
          <button
            type="button"
            onClick={() => onApplyScenario('match-actuals')}
            className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white hover:bg-slate-50 border border-[#d5e7e1] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            Set Budget = Actuals
          </button>
          <button
            type="button"
            onClick={() => onApplyScenario('reset')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white hover:bg-slate-50 border border-[#d5e7e1] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Baseline</span>
          </button>
          <button
            type="button"
            onClick={() =>
              downloadBudgetExcel(budget, 'Budgeted_PnL_Schedule.xlsx')
            }
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export Budget .xlsx</span>
          </button>
        </div>
      </div>

      {/* Live Budget vs Actual Summary Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-[#f4fbf8] border border-[#d5e7e1] rounded-xl p-4">
          <div className="text-xs text-slate-500">Budgeted Revenue (FY)</div>
          <div className="font-numeric text-xl font-bold text-[#0f2926] mt-1">
            {formatMoney(pnl.totals.revenueBudget, currency)}
          </div>
          <div className="text-xs text-slate-600 mt-1 font-numeric">
            vs. Actual {formatMoney(pnl.totals.revenueActual, currency)}
          </div>
        </div>
        <div className="bg-[#f3f8ff] border border-[#d5e7e1] rounded-xl p-4">
          <div className="text-xs text-slate-500">Budgeted EBITDA (FY)</div>
          <div className="font-numeric text-xl font-bold text-[#0f2926] mt-1">
            {formatMoney(pnl.totals.ebitdaBudget, currency)}
          </div>
          <div className="text-xs text-slate-600 mt-1 font-numeric">
            Margin:{' '}
            {pnl.totals.revenueBudget !== 0
              ? (
                  (pnl.totals.ebitdaBudget / pnl.totals.revenueBudget) *
                  100
                ).toFixed(1)
              : '0.0'}
            %
          </div>
        </div>
        <div className="bg-[#f4fbf8] border border-[#d5e7e1] rounded-xl p-4">
          <div className="text-xs text-slate-500">Budgeted Net Profit (PAT)</div>
          <div className="font-numeric text-xl font-bold text-[#0f766e] mt-1">
            {formatMoney(pnl.totals.netProfitBudget, currency)}
          </div>
          <div className="text-xs text-slate-600 mt-1 font-numeric">
            vs. Actual {formatMoney(pnl.totals.netProfitActual, currency)}
          </div>
        </div>
      </div>

      {/* Editable Spreadsheet Matrix */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <div className="text-xs text-slate-500 pb-3">
          Enter values in <strong className="text-[#0f2926]">{unitLabel}</strong>
          . Editing the <strong className="text-[#0369a1]">Annual Budget</strong>{' '}
          column redistributes across all 12 months proportionally.
        </div>

        <div className="overflow-x-auto border border-[#e6f1ed] rounded-lg">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#f4fbf8] text-slate-600 border-b border-[#d5e7e1]">
                <th className="text-left py-2.5 px-3 font-semibold sticky left-0 z-10 bg-[#f4fbf8] min-w-[230px]">
                  P&L Budget Head
                </th>
                <th className="text-right py-2.5 px-2 font-semibold min-w-[110px] text-[#0369a1]">
                  Annual Budget
                </th>
                <th className="text-right py-2.5 px-2 font-semibold min-w-[100px]">
                  FY Actual
                </th>
                {FISCAL_MONTHS.map((m) => (
                  <th
                    key={m}
                    className="text-right py-2.5 px-2 font-semibold min-w-[78px]"
                  >
                    {m}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#eff6f3]">
              {ORDERED_KEYS.map((key) => {
                const line = budget[key];
                const annualBudget = sumMonthly(line.monthly);
                const actualRow = pnl.rows.find((r) => r.key === key);
                const annualActual = actualRow?.actual ?? 0;

                return (
                  <React.Fragment key={key}>
                    <tr className="hover:bg-[#f9fdfb]">
                      <td className="py-2 px-3 sticky left-0 z-10 bg-white font-medium text-[#0f2926]">
                        <div>{line.label}</div>
                        <div className="text-[10px] text-slate-400">
                          {line.type === 'income' ? 'Income' : 'Expense'}
                        </div>
                      </td>

                      {/* Editable Annual Total */}
                      <td className="py-1.5 px-1.5 text-right bg-[#f3f8ff]">
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          value={formatPlainNumber(annualBudget, currency)}
                          onChange={(e) => {
                            const num = Math.max(
                              0,
                              parseFloat(e.target.value) || 0
                            );
                            onUpdateAnnualTotal(
                              key,
                              convertInputToInr(num, currency)
                            );
                          }}
                          className="w-24 text-right px-2 py-1 text-xs font-numeric font-semibold text-[#0369a1] bg-white border border-[#c7def8] focus:border-[#0369a1] focus:outline-none rounded"
                        />
                      </td>

                      <td className="py-2 px-2 text-right font-numeric text-slate-500 whitespace-nowrap">
                        {formatMoney(annualActual, currency, true)}
                      </td>

                      {FISCAL_MONTHS.map((m) => (
                        <td key={`${key}-${m}`} className="py-1.5 px-1 text-right">
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            value={formatPlainNumber(line.monthly[m], currency)}
                            onChange={(e) => {
                              const num = Math.max(
                                0,
                                parseFloat(e.target.value) || 0
                              );
                              onUpdateCell(
                                key,
                                m,
                                convertInputToInr(num, currency)
                              );
                            }}
                            className="w-16 text-right px-1.5 py-1 text-xs font-numeric bg-[#f9fdfb] hover:bg-white focus:bg-white border border-[#e0ede8] focus:border-[#0f766e] focus:outline-none rounded"
                          />
                        </td>
                      ))}
                    </tr>

                    {key === 'cogs' &&
                      renderCalculatedRow(
                        'Gross Profit (Budgeted)',
                        (m) => getMonthMetric(m).grossProfit,
                        pnl.totals.grossProfitBudget,
                        pnl.totals.grossProfitActual,
                        'bg-[#eff7ff]'
                      )}

                    {key === 'opex' &&
                      renderCalculatedRow(
                        'Operating EBITDA (Budgeted)',
                        (m) => getMonthMetric(m).ebitda,
                        pnl.totals.ebitdaBudget,
                        pnl.totals.ebitdaActual,
                        'bg-[#eff7ff]'
                      )}
                  </React.Fragment>
                );
              })}

              {renderCalculatedRow(
                'Net Profit After Tax (PAT)',
                (m) => getMonthMetric(m).pat,
                pnl.totals.netProfitBudget,
                pnl.totals.netProfitActual,
                'bg-[#e8f7ef]'
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
