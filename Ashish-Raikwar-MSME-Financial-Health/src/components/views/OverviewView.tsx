import React from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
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
  CashFlowSummary,
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  NavSection,
  WarningSignal,
} from '../../types/financial';
import { ComputedRatioBundle, deriveBalanceSheet, derivePnL } from '../../engines/financialEngine';
import { summarizeWarningCounts } from '../../engines/warningEngine';
import {
  formatCompactAxisINR,
  formatINR,
  formatPercent,
  formatRatio,
  UNIT_LABEL,
} from '../../utils/formatters';
import { SectionHeader } from '../shared/RiskBadge';

export function OverviewView({
  company,
  current,
  previous,
  bundle,
  warnings,
  baseCashFlow,
  downsideCashFlow,
  unit,
  onNavigate,
}: {
  company: CompanyWorkspace;
  current: FinancialStatement;
  previous: FinancialStatement | null;
  bundle: ComputedRatioBundle;
  warnings: WarningSignal[];
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  unit: DisplayUnit;
  onNavigate: (section: NavSection) => void;
}) {
  const c = bundle.rawCurrent;
  const counts = summarizeWarningCounts(warnings);

  const kpis = [
    { label: 'Revenue', value: formatINR(current.pnl.revenueFromOperations, unit), sub: previous ? `Prev: ${formatINR(previous.pnl.revenueFromOperations, unit)}` : 'Single year' },
    { label: 'Revenue Growth', value: formatPercent(c.revenueGrowth, 1), sub: 'YoY operational change' },
    { label: 'EBITDA', value: formatINR(c.derivedPnL.ebitda, unit), sub: 'Operating cash profit' },
    { label: 'EBITDA Margin', value: formatPercent(c.ebitdaMargin, 2), sub: 'EBITDA / Revenue' },
    { label: 'PAT', value: formatINR(c.derivedPnL.pat, unit), sub: 'Profit After Tax' },
    { label: 'PAT Margin', value: formatPercent(c.patMargin, 2), sub: 'PAT / Revenue' },
    { label: 'Total Debt', value: formatINR(c.derivedBS.totalDebt, unit), sub: 'Long + short borrowings' },
    { label: 'Cash Balance', value: formatINR(current.balanceSheet.cashAndBank, unit), sub: 'Cash & bank closing' },
    { label: 'Net Working Capital', value: formatINR(c.nwc, unit), sub: 'Current Assets − CL' },
    { label: 'Current Ratio', value: formatRatio(c.currentRatio), sub: 'CA / CL' },
    { label: 'DSCR', value: formatRatio(c.dscr), sub: 'Cash-accrual method' },
    { label: 'Interest Coverage', value: formatRatio(c.interestCoverage), sub: 'EBIT / Interest' },
  ].filter((k) => k.value !== 'Not Available' && k.value !== 'N/A');

  // Historical trend data sorted chronologically
  const sortedStmts = [...company.statements].sort((a, b) =>
    a.financialYear.localeCompare(b.financialYear)
  );

  const trendData = sortedStmts.map((s) => {
    const p = derivePnL(s.pnl);
    const bs = deriveBalanceSheet(s.balanceSheet);
    const rev = s.pnl.revenueFromOperations ?? 0;
    return {
      fy: s.financialYear,
      revenue: rev,
      ebitda: p.ebitda ?? 0,
      pat: p.pat ?? 0,
      ebitdaMargin: rev > 0 && p.ebitda !== null ? Number(((p.ebitda / rev) * 100).toFixed(2)) : 0,
      totalAssets: bs.totalAssets ?? 0,
      totalLiabilities: bs.totalOutsideLiabilities ?? 0,
      netWorth: bs.netWorth ?? 0,
      longTermDebt: s.balanceSheet.longTermBorrowings ?? 0,
      shortTermDebt: s.balanceSheet.shortTermBorrowings ?? 0,
      nwc:
        bs.totalCurrentAssets !== null && bs.totalCurrentLiabilities !== null
          ? bs.totalCurrentAssets - bs.totalCurrentLiabilities
          : 0,
      receivables: s.balanceSheet.tradeReceivables ?? 0,
      payables: s.balanceSheet.tradePayables ?? 0,
    };
  });

  const cashFlowChartData = baseCashFlow.weeks.map((bw, idx) => ({
    week: `W${bw.weekNumber}`,
    baseClosing: bw.closingCash,
    downsideClosing: downsideCashFlow.weeks[idx]?.closingCash ?? 0,
  }));

  const tooltipFmt = (val: unknown) =>
    typeof val === 'number' ? formatINR(val, unit) : String(val ?? '');

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Financial Health Overview"
        subtitle={`${company.profile.name} · ${company.profile.industry} · ${current.financialYear} · Figures in ${UNIT_LABEL[unit]}`}
        action={
          <>
            <button
              type="button"
              onClick={() => onNavigate('warnings')}
              className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition-colors whitespace-nowrap cursor-pointer"
            >
              Warnings: {counts.red} High · {counts.amber} Attention · {counts.green} Healthy
            </button>
            <button
              type="button"
              onClick={() => onNavigate('reports')}
              className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] transition-colors whitespace-nowrap cursor-pointer"
            >
              Generate Report
            </button>
          </>
        }
      />

      {company.profile.isDemo && (
        <div className="bg-white border border-slate-200 rounded-md px-4 py-2.5 text-xs text-slate-600 flex flex-wrap items-center justify-between gap-2">
          <span>
            Viewing fictional demonstration dataset ({company.profile.state}). Switch companies from the top bar to compare the healthy and cash-stressed MSME profiles.
          </span>
          <button
            type="button"
            onClick={() => onNavigate('financial-data')}
            className="text-[#0F766E] font-medium hover:underline whitespace-nowrap cursor-pointer"
          >
            Edit or Import Statements
          </button>
        </div>
      )}

      {/* Reconciliation alert if out of balance */}
      {c.derivedBS.isReconciled === false && (
        <div className="bg-[#FEF2F2] border border-[#FECACA] rounded-md px-4 py-3 text-sm text-[#B91C1C]">
          Balance Sheet Reconciliation Warning: Equity &amp; Liabilities minus Assets differs by{' '}
          <span className="font-num font-semibold">{formatINR(c.derivedBS.difference, unit)}</span> for{' '}
          {current.financialYear}. Review inputs in Financial Data.
        </div>
      )}

      {/* 12 KPI Cards Grid */}
      <section aria-label="Key Financial Indicators">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
          {kpis.map((k) => (
            <div
              key={k.label}
              className="bg-white border border-slate-200 rounded-lg p-4 flex flex-col justify-between min-w-0"
            >
              <span className="text-xs font-medium text-slate-500 truncate">{k.label}</span>
              <span className="mt-2 font-num text-base sm:text-lg font-semibold text-slate-900 truncate">
                {k.value}
              </span>
              <span className="mt-1 text-[11px] text-slate-500 truncate">{k.sub}</span>
            </div>
          ))}
        </div>
      </section>

      {/* Row 1: Revenue & Profit Trend + EBITDA Margin Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Revenue and Profit Trend</h2>
            <p className="text-xs text-slate-500">Comparative multi-year top-line, EBITDA, and PAT ({UNIT_LABEL[unit]})</p>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={trendData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis
                  tickFormatter={(v) => formatCompactAxisINR(v, unit)}
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  width={58}
                />
                <Tooltip formatter={tooltipFmt} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="revenue" name="Revenue" fill="#0F172A" radius={[3, 3, 0, 0]} maxBarSize={56} />
                <Bar dataKey="ebitda" name="EBITDA" fill="#0F766E" radius={[3, 3, 0, 0]} maxBarSize={56} />
                <Line type="monotone" dataKey="pat" name="PAT" stroke="#D97706" strokeWidth={2.5} dot={{ r: 4 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">EBITDA Margin Trend</h2>
            <p className="text-xs text-slate-500">Operating margin as % of revenue</p>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: '#64748B' }} width={44} />
                <Tooltip formatter={(val: unknown) => `${Number(val).toFixed(2)}%`} />
                <Line
                  type="monotone"
                  dataKey="ebitdaMargin"
                  name="EBITDA Margin %"
                  stroke="#0F766E"
                  strokeWidth={2.5}
                  dot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 2: Assets & Liabilities + Debt Trend + Working Capital Movement */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Assets and Liabilities</h2>
            <p className="text-xs text-slate-500">Balance sheet composition</p>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={54} />
                <Tooltip formatter={tooltipFmt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="totalAssets" name="Total Assets" fill="#0F172A" radius={[3, 3, 0, 0]} maxBarSize={40} />
                <Bar dataKey="totalLiabilities" name="Outside Liab." fill="#94A3B8" radius={[3, 3, 0, 0]} maxBarSize={40} />
                <Bar dataKey="netWorth" name="Net Worth" fill="#0F766E" radius={[3, 3, 0, 0]} maxBarSize={40} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Debt Trend</h2>
            <p className="text-xs text-slate-500">Long-term vs short-term borrowings</p>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={54} />
                <Tooltip formatter={tooltipFmt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="longTermDebt" stackId="a" name="Long-Term Debt" fill="#1E293B" maxBarSize={48} />
                <Bar dataKey="shortTermDebt" stackId="a" name="Short-Term Debt" fill="#D97706" radius={[3, 3, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Working Capital Movement</h2>
            <p className="text-xs text-slate-500">Net working capital (CA − CL)</p>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={54} />
                <Tooltip formatter={tooltipFmt} />
                <ReferenceLine y={0} stroke="#B91C1C" strokeDasharray="4 4" />
                <Area type="monotone" dataKey="nwc" name="Net Working Capital" stroke="#0F766E" fill="#CCFBF1" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 3: Receivables & Payables + 13-Week Cash Flow Forecast */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Receivables and Payables</h2>
            <p className="text-xs text-slate-500">Year-end debtor vs creditor balances</p>
          </div>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="fy" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={54} />
                <Tooltip formatter={tooltipFmt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="receivables" name="Trade Receivables" fill="#0F766E" radius={[3, 3, 0, 0]} maxBarSize={44} />
                <Bar dataKey="payables" name="Trade Payables" fill="#475569" radius={[3, 3, 0, 0]} maxBarSize={44} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-5">
          <div className="mb-4 flex items-center justify-between gap-2 flex-wrap">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                13-Week Cash Flow Forecast (Assumption-Based)
              </h2>
              <p className="text-xs text-slate-500">
                Closing cash trajectory · Base Case vs Downside Case
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('cashflow')}
              className="text-xs font-medium text-[#0F766E] hover:underline whitespace-nowrap cursor-pointer"
            >
              Adjust Scenario Sliders
            </button>
          </div>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={cashFlowChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="week" tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={56} />
                <Tooltip formatter={tooltipFmt} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <ReferenceLine y={0} stroke="#B91C1C" strokeDasharray="4 4" label={{ value: 'Zero', fill: '#B91C1C', fontSize: 10 }} />
                <Line type="monotone" dataKey="baseClosing" name="Base Case Closing" stroke="#0F766E" strokeWidth={2.5} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="downsideClosing" name="Downside Case Closing" stroke="#B91C1C" strokeWidth={2} strokeDasharray="5 4" dot={{ r: 2.5 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
