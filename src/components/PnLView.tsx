import React, {useState} from 'react';
import {ChevronDown, ChevronRight, SlidersHorizontal} from 'lucide-react';
import {
  CapstoneProfile,
  CurrencyMode,
  NavTab,
  TrialBalanceRow,
} from '../types/finance';
import {
  ComputedPnL,
  PNL_GROUP_MAP,
  formatMoney,
} from '../utils/accountingEngine';

interface PnLViewProps {
  profile: CapstoneProfile;
  pnl: ComputedPnL;
  tbRows: TrialBalanceRow[];
  currency: CurrencyMode;
  onNavigate: (tab: NavTab) => void;
}

export const PnLView: React.FC<PnLViewProps> = ({
  profile,
  pnl,
  tbRows,
  currency,
  onNavigate,
}) => {
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  return (
    <div className="bg-white border border-[#d5e7e1] rounded-xl p-6">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#e6f1ed]">
        <div>
          <div className="text-xs text-slate-500">
            Schedule III Statement · {profile.companyName} ·{' '}
            {profile.financialYear}
          </div>
          <h2 className="text-lg font-bold text-[#0f2926] mt-0.5">
            Statement of Profit & Loss (Actual vs. Budgeted)
          </h2>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('budget-editor')}
          className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-medium text-[#0369a1] bg-[#eff7ff] hover:bg-[#e2f0ff] border border-[#c7def8] rounded-lg transition-colors whitespace-nowrap shrink-0"
        >
          <SlidersHorizontal className="w-3.5 h-3.5" />
          <span>Modify Budgeted P&L</span>
        </button>
      </div>

      <div className="overflow-x-auto mt-4">
        <table className="w-full text-xs">
          <thead>
            <tr className="bg-[#f4fbf8] text-slate-600 border-b border-[#d5e7e1]">
              <th className="text-left py-3 px-3 font-semibold">
                Particulars (Click head to inspect ledgers)
              </th>
              <th className="text-right py-3 px-3 font-semibold">Actual</th>
              <th className="text-right py-3 px-3 font-semibold">Budget</th>
              <th className="text-right py-3 px-3 font-semibold">
                Variance (₹/$)
              </th>
              <th className="text-right py-3 px-3 font-semibold">Var %</th>
              <th className="text-right py-3 px-3 font-semibold">% of Rev</th>
              <th className="text-right py-3 px-3 font-semibold">
                Variance Status
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#eff6f3]">
            {pnl.rows.map((row) => {
              const isDrillable = Boolean(row.editableKey);
              const isOpen = expandedKey === row.key;
              const groupName = row.editableKey
                ? PNL_GROUP_MAP[row.editableKey]
                : null;
              const childLedgers = groupName
                ? tbRows.filter((r) => r.group === groupName)
                : [];

              const rowClass =
                row.type === 'total'
                  ? 'bg-[#e8f7ef] font-bold text-[#0f2926]'
                  : row.type === 'subtotal'
                    ? 'bg-[#eff7ff] font-semibold text-[#0f2926]'
                    : 'hover:bg-[#f8fcfa] text-slate-800';

              return (
                <React.Fragment key={row.key}>
                  <tr
                    className={`${rowClass} ${
                      isDrillable ? 'cursor-pointer' : ''
                    }`}
                    onClick={() => {
                      if (isDrillable) {
                        setExpandedKey(isOpen ? null : row.key);
                      }
                    }}
                  >
                    <td className="py-3 px-3">
                      <div className="flex items-center gap-2">
                        {isDrillable ? (
                          isOpen ? (
                            <ChevronDown className="w-3.5 h-3.5 text-[#0f766e] shrink-0" />
                          ) : (
                            <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                          )
                        ) : (
                          <span className="w-3.5 inline-block shrink-0" />
                        )}
                        <span>{row.label}</span>
                        {isDrillable && (
                          <span className="text-[11px] text-slate-400 font-normal">
                            ({childLedgers.length} ledgers)
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right font-numeric">
                      {formatMoney(row.actual, currency)}
                    </td>
                    <td className="py-3 px-3 text-right font-numeric text-slate-600">
                      {formatMoney(row.budget, currency)}
                    </td>
                    <td
                      className={`py-3 px-3 text-right font-numeric font-medium ${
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
                      className={`py-3 px-3 text-right font-numeric ${
                        row.status === 'Favorable'
                          ? 'text-emerald-700'
                          : row.status === 'Unfavorable'
                            ? 'text-red-600'
                            : 'text-slate-600'
                      }`}
                    >
                      {row.variancePct >= 0 ? '+' : ''}
                      {row.variancePct.toFixed(1)}%
                    </td>
                    <td className="py-3 px-3 text-right font-numeric text-slate-500">
                      {row.pctOfRevenue.toFixed(1)}%
                    </td>
                    <td
                      className={`py-3 px-3 text-right font-semibold ${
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

                  {isOpen &&
                    childLedgers.map((l) => {
                      const amt =
                        row.type === 'income'
                          ? l.credit - l.debit
                          : l.debit - l.credit;
                      return (
                        <tr key={l.id} className="bg-[#f9fdfb] text-slate-600">
                          <td className="py-2 pl-11 pr-3">
                            <span className="font-numeric text-[11px] text-slate-400 mr-2">
                              {l.code}
                            </span>
                            <span>{l.ledgerName}</span>
                          </td>
                          <td className="py-2 px-3 text-right font-numeric">
                            {formatMoney(amt, currency)}
                          </td>
                          <td colSpan={5} className="py-2 px-3 text-right text-[11px] text-slate-400">
                            Mapped Trial Balance Ledger
                          </td>
                        </tr>
                      );
                    })}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-4 pt-3 border-t border-[#e6f1ed] text-xs text-slate-500 flex flex-wrap items-center justify-between gap-2">
        <span>
          Variance convention: Income & Profit heads show (Actual − Budget);
          Expense heads show (Budget − Actual) so positive figures always denote
          Favorable performance.
        </span>
      </div>
    </div>
  );
};
