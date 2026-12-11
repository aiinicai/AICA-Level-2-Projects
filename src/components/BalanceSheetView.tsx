import React from 'react';
import {CheckCircle2, AlertTriangle} from 'lucide-react';
import {
  BalanceSheetResult,
  BalanceSheetSection,
  CapstoneProfile,
  CurrencyMode,
  FinancialRatios,
} from '../types/finance';
import {formatMoney} from '../utils/accountingEngine';

interface BalanceSheetViewProps {
  profile: CapstoneProfile;
  bs: BalanceSheetResult;
  ratios: FinancialRatios;
  currency: CurrencyMode;
}

export const BalanceSheetView: React.FC<BalanceSheetViewProps> = ({
  profile,
  bs,
  ratios,
  currency,
}) => {
  const renderSection = (section: BalanceSheetSection, tint: string) => (
    <div className="mb-4">
      <div
        className={`px-3 py-2 text-xs font-semibold text-[#0f2926] ${tint} border-y border-[#dcebe6] flex items-center justify-between`}
      >
        <span>{section.title}</span>
        <span className="font-numeric">{formatMoney(section.total, currency)}</span>
      </div>
      <div className="divide-y divide-[#eff6f3]">
        {section.items.map((item) => (
          <div
            key={item.label}
            className="px-3 py-2.5 text-xs flex items-center justify-between gap-4 hover:bg-[#f9fdfb]"
          >
            <span className="text-slate-700">{item.label}</span>
            <div className="flex items-center gap-5 shrink-0">
              <span className="font-numeric text-[11px] text-slate-400 w-12 text-right">
                {item.pctOfTotal.toFixed(1)}%
              </span>
              <span className="font-numeric font-medium text-[#0f2926] w-28 text-right">
                {formatMoney(item.amount, currency)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <div className="space-y-5">
      {/* Header & Equation Check */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs text-slate-500">
            Schedule III Balance Sheet · {profile.companyName} · As at end of{' '}
            {profile.financialYear}
          </div>
          <h2 className="text-lg font-bold text-[#0f2926] mt-0.5">
            Statement of Financial Position
          </h2>
        </div>

        <div
          className={`inline-flex items-center gap-2 text-xs font-semibold ${
            bs.isBalanced ? 'text-emerald-700' : 'text-red-600'
          }`}
        >
          {bs.isBalanced ? (
            <>
              <CheckCircle2 className="w-4 h-4" />
              <span>
                Reconciled · Total Assets equal Equity & Liabilities (Net Profit
                linked from P&L)
              </span>
            </>
          ) : (
            <>
              <AlertTriangle className="w-4 h-4" />
              <span>
                Imbalance Detected: {formatMoney(bs.difference, currency)} — Check
                Trial Balance
              </span>
            </>
          )}
        </div>
      </div>

      {/* Two-Column Schedule III Balance Sheet */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
        {/* Equity & Liabilities */}
        <div className="bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-bold text-[#0f766e] pb-3">
              A. EQUITY & LIABILITIES
            </h3>
            {renderSection(
              bs.equityAndLiabilities.shareholdersFunds,
              'bg-[#f4fbf8]'
            )}
            {renderSection(
              bs.equityAndLiabilities.nonCurrentLiabilities,
              'bg-[#f4fbf8]'
            )}
            {renderSection(
              bs.equityAndLiabilities.currentLiabilities,
              'bg-[#f4fbf8]'
            )}
          </div>

          <div className="mt-2 px-3 py-3 bg-[#e8f7ef] border border-[#b9d9ce] rounded-lg flex items-center justify-between text-sm font-bold text-[#0f2926]">
            <span>TOTAL EQUITY & LIABILITIES</span>
            <span className="font-numeric">
              {formatMoney(bs.equityAndLiabilities.total, currency)}
            </span>
          </div>
        </div>

        {/* Assets */}
        <div className="bg-white border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-bold text-[#0369a1] pb-3">B. ASSETS</h3>
            {renderSection(bs.assets.nonCurrentAssets, 'bg-[#eff7ff]')}
            {renderSection(bs.assets.currentAssets, 'bg-[#eff7ff]')}
          </div>

          <div className="mt-2 px-3 py-3 bg-[#e8f2fe] border border-[#bfd8f6] rounded-lg flex items-center justify-between text-sm font-bold text-[#0f2926]">
            <span>TOTAL ASSETS</span>
            <span className="font-numeric">
              {formatMoney(bs.assets.total, currency)}
            </span>
          </div>
        </div>
      </div>

      {/* Balance Sheet Solvency & Liquidity Ratios */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <h3 className="text-sm font-semibold text-[#0f2926] pb-3 border-b border-[#e6f1ed]">
          Liquidity, Leverage & Return Ratios
        </h3>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-4">
          {[
            {
              label: 'Current Ratio',
              value: `${ratios.currentRatio.toFixed(2)}x`,
              note: 'Current Assets / Current Liab.',
            },
            {
              label: 'Quick Ratio',
              value: `${ratios.quickRatio.toFixed(2)}x`,
              note: 'Excludes Inventory',
            },
            {
              label: 'Debt-to-Equity',
              value: `${ratios.debtToEquity.toFixed(2)}x`,
              note: 'Total Debt / Shareholders’ Funds',
            },
            {
              label: 'Return on Equity (ROE)',
              value: `${ratios.returnOnEquityPct.toFixed(2)}%`,
              note: 'PAT / Shareholders’ Funds',
            },
          ].map((r) => (
            <div
              key={r.label}
              className="p-3.5 bg-[#f7fbf9] border border-[#dcebe6] rounded-lg"
            >
              <div className="text-xs text-slate-500">{r.label}</div>
              <div className="font-numeric text-xl font-bold text-[#0f2926] mt-1">
                {r.value}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">{r.note}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
