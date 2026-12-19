import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AdvisorNarrative,
  AgeingAnalysis,
  CashFlowSummary,
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  WarningSignal,
} from '../../types/financial';
import { ComputedRatioBundle } from '../../engines/financialEngine';
import {
  buildRatiosCsv,
  downloadFinancialReportPdf,
} from '../../services/reportService';
import { triggerTextDownload } from '../../services/storageService';
import {
  formatCompactAxisINR,
  formatDateIN,
  formatDays,
  formatINR,
  formatPercent,
  formatRatio,
  UNIT_LABEL,
} from '../../utils/formatters';
import { RiskBadge, SectionHeader } from '../shared/RiskBadge';

export function ReportsView({
  company,
  current,
  previous,
  bundle,
  warnings,
  debtors,
  creditors,
  baseCashFlow,
  downsideCashFlow,
  narrative,
  unit,
}: {
  company: CompanyWorkspace;
  current: FinancialStatement;
  previous: FinancialStatement | null;
  bundle: ComputedRatioBundle;
  warnings: WarningSignal[];
  debtors: AgeingAnalysis;
  creditors: AgeingAnalysis;
  baseCashFlow: CashFlowSummary;
  downsideCashFlow: CashFlowSummary;
  narrative: AdvisorNarrative;
  unit: DisplayUnit;
}) {
  const c = bundle.rawCurrent;
  const p = bundle.rawPrevious;

  const handleDownloadPdf = () => {
    downloadFinancialReportPdf({
      profile: company.profile,
      current,
      previous,
      bundle,
      warnings,
      debtors,
      creditors,
      baseCashFlow,
      downsideCashFlow,
      narrative,
      unit,
    });
  };

  const handleExportRatios = () => {
    const csv = buildRatiosCsv(
      company.profile.name,
      current.financialYear,
      previous?.financialYear ?? null,
      bundle.ratios,
      unit
    );
    triggerTextDownload(
      csv,
      `${company.profile.name.replace(/[^a-z0-9]+/gi, '_')}_${current.financialYear.replace(/\s+/g, '')}_Ratios.csv`,
      'text/csv;charset=utf-8'
    );
  };

  const ageingChartData = debtors.buckets.map((b, i) => ({
    label: b.label,
    debtors: b.amount,
    creditors: creditors.buckets[i]?.amount ?? 0,
  }));

  const cfData = baseCashFlow.weeks.map((bw, i) => ({
    week: `W${bw.weekNumber}`,
    base: bw.closingCash,
    downside: downsideCashFlow.weeks[i]?.closingCash ?? 0,
  }));

  return (
    <div className="space-y-6 print-full">
      <div className="no-print">
        <SectionHeader
          title="Financial Analysis Report"
          subtitle="Complete 15-section banking-format credit & financial health draft ready for PDF download or print-to-PDF."
          action={
            <>
              <button
                type="button"
                onClick={handleExportRatios}
                className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
              >
                Export Ratios CSV
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
              >
                Print / Save as PDF
              </button>
              <button
                type="button"
                onClick={handleDownloadPdf}
                className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
              >
                Download PDF Report
              </button>
            </>
          }
        />
      </div>

      {/* Report Sheet */}
      <article className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        {/* Banking Cover Header */}
        <div className="bg-[#0F172A] text-white px-6 sm:px-8 py-6">
          <div className="text-xs font-medium text-slate-300">
            MSME Financial Health &amp; Early Warning Platform
          </div>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight">{company.profile.name}</h2>
          <p className="mt-1 text-sm text-slate-300">
            {company.profile.industry} · {company.profile.constitution} · {company.profile.state}
          </p>
          <div className="mt-4 pt-3 border-t border-slate-700 flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-300">
            <span>Financial Year: {current.financialYear}</span>
            <span>Units: {UNIT_LABEL[unit]}</span>
            <span>Analysis Date: {formatDateIN(company.profile.analysisDate)}</span>
            <span>Report Generated: {formatDateIN(new Date().toISOString())}</span>
          </div>
        </div>

        <div className="p-6 sm:p-8 space-y-8 text-sm text-slate-700">
          {/* 1, 2, 3 */}
          <section className="print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              01. Company Overview, Financial Year &amp; Executive Summary
            </h3>
            <p className="leading-relaxed mb-3">{company.profile.description}</p>
            <p className="leading-relaxed text-slate-800">{narrative.executiveSummary}</p>
            <p className="mt-2 text-xs text-slate-500">
              Narrative Provenance: {narrative.source === 'gemini' ? 'AI-Generated' : 'Rule-Based Deterministic Summary'} ({narrative.modelLabel})
            </p>
          </section>

          {/* 4. Financial Highlights */}
          <section className="print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              02. Financial Highlights
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              {[
                ['Revenue', formatINR(current.pnl.revenueFromOperations, unit)],
                ['EBITDA Margin', formatPercent(c.ebitdaMargin, 2)],
                ['PAT', formatINR(c.derivedPnL.pat, unit)],
                ['Total Debt', formatINR(c.derivedBS.totalDebt, unit)],
                ['Current Ratio', formatRatio(c.currentRatio)],
                ['Debt / Equity', formatRatio(c.debtToEquity)],
                ['DSCR (Cash-Accrual)', formatRatio(c.dscr)],
                ['Interest Coverage', formatRatio(c.interestCoverage)],
              ].map(([k, v]) => (
                <div key={k} className="border border-slate-200 rounded p-3">
                  <div className="text-slate-500">{k}</div>
                  <div className="mt-1 font-num text-sm font-semibold text-slate-900">{v}</div>
                </div>
              ))}
            </div>
          </section>

          {/* 5. P&L Analysis */}
          <section className="print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              03. Profit and Loss Analysis
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3 text-left">Line Item</th>
                    <th className="py-2 px-3 text-right">{current.financialYear}</th>
                    <th className="py-2 px-3 text-right">{previous?.financialYear ?? 'Prior FY'}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {[
                    ['Revenue from Operations', current.pnl.revenueFromOperations, previous?.pnl.revenueFromOperations],
                    ['Other Income', current.pnl.otherIncome, previous?.pnl.otherIncome],
                    ['Cost of Goods Sold', current.pnl.costOfGoodsSold, previous?.pnl.costOfGoodsSold],
                    ['Employee Expenses', current.pnl.employeeExpenses, previous?.pnl.employeeExpenses],
                    ['Other Operating Expenses', current.pnl.otherOperatingExpenses, previous?.pnl.otherOperatingExpenses],
                    ['EBITDA', c.derivedPnL.ebitda, p?.derivedPnL.ebitda],
                    ['Depreciation', current.pnl.depreciation, previous?.pnl.depreciation],
                    ['Interest', current.pnl.interest, previous?.pnl.interest],
                    ['Profit Before Tax', c.derivedPnL.pbt, p?.derivedPnL.pbt],
                    ['Tax', current.pnl.tax, previous?.pnl.tax],
                    ['Profit After Tax', c.derivedPnL.pat, p?.derivedPnL.pat],
                  ].map(([label, cv, pv]) => (
                    <tr key={String(label)} className={label === 'EBITDA' || label === 'Profit After Tax' ? 'bg-slate-50 font-semibold' : ''}>
                      <td className="py-1.5 px-3">{label}</td>
                      <td className="py-1.5 px-3 text-right font-num">{formatINR(cv as number | null, unit)}</td>
                      <td className="py-1.5 px-3 text-right font-num">{formatINR(pv as number | null, unit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 6. Balance Sheet Analysis */}
          <section className="print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              04. Balance Sheet Analysis &amp; Reconciliation
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3 text-left">Line Item</th>
                    <th className="py-2 px-3 text-right">{current.financialYear}</th>
                    <th className="py-2 px-3 text-right">{previous?.financialYear ?? 'Prior FY'}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {[
                    ['Net Worth (Capital + Reserves)', c.derivedBS.netWorth, p?.derivedBS.netWorth],
                    ['Total Debt (LT + ST Borrowings)', c.derivedBS.totalDebt, p?.derivedBS.totalDebt],
                    ['Total Current Liabilities', c.derivedBS.totalCurrentLiabilities, p?.derivedBS.totalCurrentLiabilities],
                    ['Total Equity & Liabilities', c.derivedBS.totalEquityAndLiabilities, p?.derivedBS.totalEquityAndLiabilities],
                    ['Total Non-Current Assets', c.derivedBS.totalNonCurrentAssets, p?.derivedBS.totalNonCurrentAssets],
                    ['Total Current Assets', c.derivedBS.totalCurrentAssets, p?.derivedBS.totalCurrentAssets],
                    ['Total Assets', c.derivedBS.totalAssets, p?.derivedBS.totalAssets],
                    ['Reconciliation Difference', c.derivedBS.difference, p?.derivedBS.difference],
                  ].map(([label, cv, pv]) => (
                    <tr key={String(label)} className={String(label).startsWith('Total E') || String(label) === 'Total Assets' ? 'bg-slate-50 font-semibold' : ''}>
                      <td className="py-1.5 px-3">{label}</td>
                      <td className="py-1.5 px-3 text-right font-num">{formatINR(cv as number | null, unit)}</td>
                      <td className="py-1.5 px-3 text-right font-num">{formatINR(pv as number | null, unit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 7. Financial Ratio Analysis */}
          <section className="print-break-before print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              05. Financial Ratio Analysis
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-2 text-left">Ratio</th>
                    <th className="py-2 px-2 text-right">{current.financialYear}</th>
                    <th className="py-2 px-2 text-right">{previous?.financialYear ?? 'Prior'}</th>
                    <th className="py-2 px-2 text-left">Status</th>
                    <th className="py-2 px-2 text-left">Formula</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {bundle.ratios.map((r) => {
                    const fmt = (v: number | null) =>
                      v === null
                        ? 'N/A'
                        : r.unit === 'percent'
                        ? formatPercent(v, 1)
                        : r.unit === 'days'
                        ? formatDays(v)
                        : r.unit === 'currency'
                        ? formatINR(v, unit)
                        : formatRatio(v);
                    return (
                      <tr key={r.id}>
                        <td className="py-1.5 px-2 font-medium text-slate-800">{r.name}</td>
                        <td className="py-1.5 px-2 text-right font-num">{fmt(r.currentValue)}</td>
                        <td className="py-1.5 px-2 text-right font-num">{fmt(r.previousValue)}</td>
                        <td className="py-1.5 px-2"><RiskBadge level={r.status} compact /></td>
                        <td className="py-1.5 px-2 text-slate-500">{r.formula}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* 8 & 9. Working Capital, Debtor & Creditor Analysis */}
          <section className="print-avoid-break space-y-4">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2">
              06. Working Capital, Debtor &amp; Creditor Analysis
            </h3>
            <p className="text-xs leading-relaxed">
              Net Working Capital: <strong className="font-num">{formatINR(c.nwc, unit)}</strong> · Receivable Days: <strong className="font-num">{formatDays(c.receivableDays)}</strong> · Inventory Days: <strong className="font-num">{formatDays(c.inventoryDays)}</strong> · Payable Days: <strong className="font-num">{formatDays(c.payableDays)}</strong> · CCC: <strong className="font-num">{formatDays(c.ccc)}</strong>.
            </p>
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={ageingChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 10 }} width={54} />
                  <Tooltip formatter={(val: unknown) => formatINR(Number(val), unit)} />
                  <Bar dataKey="debtors" name="Debtors" fill="#0F766E" />
                  <Bar dataKey="creditors" name="Creditors" fill="#1E293B" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* 10. Cash Flow Forecast */}
          <section className="print-avoid-break space-y-3">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2">
              07. 13-Week Cash Flow Forecast (Assumption-Based)
            </h3>
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={cfData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 10 }} width={54} />
                  <Tooltip formatter={(val: unknown) => formatINR(Number(val), unit)} />
                  <ReferenceLine y={0} stroke="#B91C1C" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="base" name="Base Case" stroke="#0F766E" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="downside" name="Downside Case" stroke="#B91C1C" strokeWidth={2} strokeDasharray="4 3" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* 11. Early Warning Signals */}
          <section className="print-avoid-break">
            <h3 className="text-base font-semibold text-slate-900 border-b border-slate-200 pb-2 mb-3">
              08. Early Warning Signals Summary
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-2 text-left">Rule</th>
                    <th className="py-2 px-2 text-left">Level</th>
                    <th className="py-2 px-2 text-left">Key Observation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {warnings.map((w) => (
                    <tr key={w.id}>
                      <td className="py-1.5 px-2 font-medium text-slate-900 whitespace-nowrap">{w.ruleName}</td>
                      <td className="py-1.5 px-2"><RiskBadge level={w.level} compact /></td>
                      <td className="py-1.5 px-2 text-slate-600">{w.reasonForWarning}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 12, 13, 14 */}
          <section className="print-avoid-break grid grid-cols-1 md:grid-cols-3 gap-5">
            <div>
              <h4 className="text-sm font-semibold text-slate-900 mb-2">09. Key Strengths</h4>
              <ul className="list-disc pl-4 space-y-1 text-xs">
                {narrative.keyStrengths.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-900 mb-2">10. Key Risks</h4>
              <ul className="list-disc pl-4 space-y-1 text-xs">
                {narrative.financialWeaknesses.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-900 mb-2">11. Recommended Actions</h4>
              <ul className="list-disc pl-4 space-y-1 text-xs">
                {narrative.immediateActions.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          </section>

          {/* 15. Assumptions & Limitations */}
          <section className="print-avoid-break border-t border-slate-200 pt-4 text-xs text-slate-500 space-y-1.5">
            <h4 className="text-xs font-semibold text-slate-800">12. Assumptions and Limitations</h4>
            <p>
              All early warning thresholds are illustrative analytical assumptions and should be calibrated to industry norms and lender credit policies. This platform does not compute default probabilities or external credit ratings.
            </p>
            <p>
              DSCR uses the cash-accrual approximation: (PAT + Depreciation + Interest) ÷ (Interest + Scheduled Principal Repayment). Where opening working capital balances are absent, turnover ratios use closing-balance approximations. All 13-week cash flow projections are assumption-based.
            </p>
          </section>
        </div>
      </article>
    </div>
  );
}
