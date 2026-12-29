import React, { useMemo, useState } from 'react';
import { Check, Copy, ExternalLink, Printer } from 'lucide-react';
import type { EngagementMetrics, Staff } from '../types';
import {
  computeGrossMarginPercent,
  computePortfolioSummary,
  formatHours,
  formatINR,
  formatINRCompact,
} from '../utils/format';

interface PartnerReportViewProps {
  metricsList: EngagementMetrics[];
  staffList: Staff[];
  staffMap: Map<string, Staff>;
  onOpenEngagement: (engagementId: string) => void;
  onNotify: (message: string, tone?: 'success' | 'info') => void;
}

export const PartnerReportView: React.FC<PartnerReportViewProps> = ({
  metricsList,
  staffList,
  staffMap,
  onOpenEngagement,
  onNotify,
}) => {
  const [partnerFilter, setPartnerFilter] = useState<string>('All');
  const [fyFilter, setFyFilter] = useState<string>('All');
  const [copied, setCopied] = useState(false);

  const partners = useMemo(
    () => staffList.filter((s) => s.role === 'Partner'),
    [staffList]
  );

  const financialYears = useMemo(
    () =>
      Array.from(
        new Set(metricsList.map((m) => m.engagement.financial_year))
      ).sort((a, b) => b.localeCompare(a)),
    [metricsList]
  );

  const filteredMetrics = useMemo(
    () =>
      metricsList.filter((m) => {
        if (partnerFilter !== 'All' && m.engagement.partner_id !== partnerFilter)
          return false;
        if (fyFilter !== 'All' && m.engagement.financial_year !== fyFilter)
          return false;
        return true;
      }),
    [metricsList, partnerFilter, fyFilter]
  );

  const summary = useMemo(
    () => computePortfolioSummary(filteredMetrics),
    [filteredMetrics]
  );

  const maxFeeOrCost = useMemo(() => {
    let maxVal = 1;
    for (const m of filteredMetrics) {
      maxVal = Math.max(
        maxVal,
        m.engagement.agreed_fee_inr,
        m.projectedTotalCostInr
      );
    }
    return maxVal;
  }, [filteredMetrics]);

  const partnerBriefText = useMemo(() => {
    const scopeLabel =
      partnerFilter === 'All'
        ? 'All Partners'
        : (staffMap.get(partnerFilter)?.name ?? partnerFilter);
    const fyLabel = fyFilter === 'All' ? 'All FYs' : fyFilter;

    const recoverableRows = filteredMetrics
      .filter((m) => m.recoverableFeeInr > 0)
      .sort((a, b) => b.recoverableFeeInr - a.recoverableFeeInr)
      .map((m) => {
        const gm = computeGrossMarginPercent(
          m.engagement.agreed_fee_inr,
          m.projectedTotalCostInr
        );
        return `  - ${m.engagement.client_name}: ${formatINR(
          m.recoverableFeeInr
        )} recoverable (${gm.toFixed(1)}% gross margin)`;
      })
      .join('\n');

    const barredRows = filteredMetrics
      .filter((m) => m.nonPermittedExposureInr > 0)
      .sort((a, b) => b.nonPermittedExposureInr - a.nonPermittedExposureInr)
      .map(
        (m) =>
          `  - ${m.engagement.client_name}: ${formatINR(
            m.nonPermittedExposureInr
          )} flagged Not permitted (Sec 144 review required)`
      )
      .join('\n');

    const portfolioGm = computeGrossMarginPercent(
      summary.agreedFeeInr,
      summary.totalProjectedCostInr
    );

    return [
      `PARIDHI — WEEKLY PARTNER BRIEF (16–21 Mar 2026)`,
      `Scope: ${scopeLabel} | Financial Year: ${fyLabel} | Engagements: ${filteredMetrics.length}`,
      ``,
      `EXECUTIVE TOTALS`,
      `- Fees (Agreed): ${formatINR(summary.agreedFeeInr)}`,
      `- Cost Logged (incl. prior hours): ${formatINR(
        summary.totalProjectedCostInr
      )}`,
      `- Gross Margin ((Fees - Cost) / Fees): ${portfolioGm.toFixed(1)}%`,
      `- Recoverable Additional Fee (Assumption broken + Out of scope, permitted): ${formatINR(
        summary.recoverableFeeInr
      )}`,
      `- Non-Permitted Exposure (Sec 144): ${formatINR(
        summary.nonPermittedExposureInr
      )}`,
      `- Unclear / Pending Partner Interpretation: ${formatINR(
        summary.unclearCostInr
      )}`,
      `- Open Review Queue Items: ${summary.pendingCount}`,
      ``,
      `RECOVERY CANDIDATES (SEND SCOPE ADDENDA)`,
      recoverableRows || '  - None flagged under current filter.',
      ``,
      `SEC 144 INDEPENDENCE ESCALATIONS`,
      barredRows || '  - Zero prohibited non-audit exposures in current filter.',
      ``,
      `Generated from Paridhi (Kulkarni, Nair & Co. — Sample Portfolio)`,
    ].join('\n');
  }, [filteredMetrics, partnerFilter, fyFilter, staffMap, summary]);

  const handleCopyBrief = async () => {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(partnerBriefText);
      } else {
        const ta = document.createElement('textarea');
        ta.value = partnerBriefText;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      }
      setCopied(true);
      onNotify('Partner Brief copied to clipboard.', 'success');
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      onNotify('Could not copy automatically — select text manually.', 'info');
    }
  };

  return (
    <div className="space-y-6">
      {/* Filter Controls */}
      <section className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 no-print">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <label
              htmlFor="partner-filter"
              className="text-xs font-semibold text-slate-500 whitespace-nowrap"
            >
              Partner
            </label>
            <select
              id="partner-filter"
              value={partnerFilter}
              onChange={(e) => setPartnerFilter(e.target.value)}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 bg-slate-50 text-[#0E1A3A] focus:border-[#0E1A3A] focus:outline-none"
            >
              <option value="All">All partners</option>
              {partners.map((p) => (
                <option key={p.employee_id} value={p.employee_id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2">
            <label
              htmlFor="fy-filter"
              className="text-xs font-semibold text-slate-500 whitespace-nowrap"
            >
              Financial year
            </label>
            <select
              id="fy-filter"
              value={fyFilter}
              onChange={(e) => setFyFilter(e.target.value)}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 bg-slate-50 text-[#0E1A3A] focus:border-[#0E1A3A] focus:outline-none"
            >
              <option value="All">All years</option>
              {financialYears.map((fy) => (
                <option key={fy} value={fy}>
                  {fy}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-[#0E1A3A] cursor-pointer whitespace-nowrap"
          >
            <Printer className="w-3.5 h-3.5" />
            Print report
          </button>
          <button
            type="button"
            onClick={handleCopyBrief}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#0E1A3A] hover:bg-[#162650] text-white text-xs font-semibold cursor-pointer whitespace-nowrap"
          >
            {copied ? (
              <Check className="w-3.5 h-3.5 text-[#14A39A]" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
            <span>{copied ? 'Copied brief' : 'Copy partner brief'}</span>
          </button>
        </div>
      </section>

      {/* Executive Color-Blocked KPI Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-[#0E1A3A] text-white p-5">
          <div className="text-xs font-semibold text-slate-300">
            Total fees
          </div>
          <div className="font-display text-3xl font-bold tabular-nums mt-3 leading-none">
            {formatINRCompact(summary.agreedFeeInr)}
          </div>
          <div className="text-[11px] text-slate-300 mt-2 tabular-nums">
            {filteredMetrics.length} statutory audit engagement
            {filteredMetrics.length === 1 ? '' : 's'}
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="text-xs font-semibold text-slate-500">
            Cost logged
          </div>
          <div className="font-display text-3xl font-bold text-[#0E1A3A] tabular-nums mt-3 leading-none">
            {formatINRCompact(summary.totalProjectedCostInr)}
          </div>
          <div className="text-[11px] mt-2 tabular-nums">
            {(() => {
              const gm = computeGrossMarginPercent(
                summary.agreedFeeInr,
                summary.totalProjectedCostInr
              );
              return (
                <span className="text-slate-500">
                  Gross margin:{' '}
                  <strong
                    className={
                      gm < 0
                        ? 'text-[#B91C1C]'
                        : gm < 15
                          ? 'text-[#8F5700]'
                          : 'text-[#0B6E68]'
                    }
                  >
                    {gm.toFixed(1)}%
                  </strong>
                </span>
              );
            })()}
          </div>
        </div>

        <div className="rounded-2xl bg-[#14A39A] text-white p-5">
          <div className="text-xs font-semibold text-white/90">
            Recoverable scope fee
          </div>
          <div className="font-display text-3xl font-bold tabular-nums mt-3 leading-none">
            {formatINRCompact(summary.recoverableFeeInr)}
          </div>
          <div className="text-[11px] text-white/90 mt-2">
            Assumption broken + Out of scope, permitted
          </div>
        </div>

        <div className="rounded-2xl bg-[#DC2626] text-white p-5">
          <div className="text-xs font-semibold text-white/90">
            Not permitted exposure
          </div>
          <div className="font-display text-3xl font-bold tabular-nums mt-3 leading-none">
            {formatINRCompact(summary.nonPermittedExposureInr)}
          </div>
          <div className="text-[11px] text-white/90 mt-2">
            Sec 144 prohibited non-audit hours
          </div>
        </div>
      </section>

      {/* Client-by-Client Erosion Visual Comparison */}
      <section className="rounded-2xl bg-white border border-slate-200 p-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2 mb-5">
          <div>
            <h2 className="font-display text-lg font-bold text-[#0E1A3A]">
              Fees vs. cost &amp; gross margin
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Gross Margin = (Fees − Cost) ÷ Fees. Highlighted amber bars indicate cost exceeding contracted fees (negative gross margin).
            </p>
          </div>
          <div className="flex items-center gap-4 text-[11px] font-semibold text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-2.5 rounded-sm bg-[#0E1A3A]" />
              Fees
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-2.5 rounded-sm bg-[#14A39A]" />
              Cost
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-2.5 rounded-sm bg-[#F4A51C]" />
              Loss
            </span>
          </div>
        </div>

        {filteredMetrics.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500">
            No engagements match the selected Partner and Financial Year filters.
          </div>
        ) : (
          <div className="space-y-4">
            {filteredMetrics.map((m) => {
              const feePct = (m.engagement.agreed_fee_inr / maxFeeOrCost) * 100;
              const costPct = (m.projectedTotalCostInr / maxFeeOrCost) * 100;
              const gm = computeGrossMarginPercent(
                m.engagement.agreed_fee_inr,
                m.projectedTotalCostInr
              );
              const overBudget = gm < 0;

              return (
                <div
                  key={m.engagement.engagement_id}
                  className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
                >
                  <div className="md:col-span-4 min-w-0">
                    <div className="text-xs font-bold text-[#0E1A3A] truncate">
                      {m.engagement.client_name}
                    </div>
                    <div className="text-[11px] text-slate-500 tabular-nums">
                      {m.engagement.financial_year} ·{' '}
                      <span
                        className={
                          gm < 0
                            ? 'font-semibold text-[#B91C1C]'
                            : gm < 15
                              ? 'font-semibold text-[#8F5700]'
                              : 'font-semibold text-[#0B6E68]'
                        }
                      >
                        {gm.toFixed(1)}% gross margin
                      </span>
                    </div>
                  </div>
                  <div className="md:col-span-6 space-y-1.5">
                    <div className="flex items-center gap-2">
                      <div className="h-3 rounded bg-slate-100 flex-1 overflow-hidden">
                        <div
                          className="h-full rounded bg-[#0E1A3A]"
                          style={{ width: `${Math.max(2, feePct)}%` }}
                        />
                      </div>
                      <span className="w-16 text-right text-[11px] font-semibold text-[#0E1A3A] tabular-nums shrink-0">
                        {formatINRCompact(m.engagement.agreed_fee_inr)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="h-3 rounded bg-slate-100 flex-1 overflow-hidden">
                        <div
                          className="h-full rounded"
                          style={{
                            width: `${Math.max(2, costPct)}%`,
                            backgroundColor: overBudget ? '#F4A51C' : '#14A39A',
                          }}
                        />
                      </div>
                      <span className="w-16 text-right text-[11px] font-semibold text-slate-700 tabular-nums shrink-0">
                        {formatINRCompact(m.projectedTotalCostInr)}
                      </span>
                    </div>
                  </div>
                  <div className="md:col-span-2 text-left md:text-right text-[11px] tabular-nums">
                    <span className="font-bold text-[#8F5700]">
                      +{formatINRCompact(m.recoverableFeeInr)}
                    </span>
                    <div className="text-slate-500">recoverable</div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Client-by-Client Executive Table */}
      <section className="rounded-2xl bg-white border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h2 className="font-display text-lg font-bold text-[#0E1A3A]">
            Client-by-client fee erosion table
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[820px]">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
                <th className="py-2.5 pl-6 pr-3">Client &amp; partner</th>
                <th className="py-2.5 px-3 text-right">Fees</th>
                <th className="py-2.5 px-3 text-right">Hours</th>
                <th className="py-2.5 px-3 text-right">Cost</th>
                <th className="py-2.5 px-3 text-right">Recoverable</th>
                <th className="py-2.5 px-3 text-right">Not permitted</th>
                <th className="py-2.5 px-3 text-right">Gross margin</th>
                <th className="py-2.5 pl-3 pr-6 text-right no-print">Letter</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredMetrics.map((m) => {
                const partner = staffMap.get(m.engagement.partner_id);
                const gm = computeGrossMarginPercent(
                  m.engagement.agreed_fee_inr,
                  m.projectedTotalCostInr
                );
                return (
                  <tr
                    key={m.engagement.engagement_id}
                    className="hover:bg-slate-50/70 transition-colors"
                  >
                    <td className="py-3 pl-6 pr-3">
                      <div className="font-semibold text-[#0E1A3A]">
                        {m.engagement.client_name}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {partner?.name ?? m.engagement.partner_id} ·{' '}
                        {m.engagement.financial_year}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums font-medium text-[#0E1A3A]">
                      {formatINR(m.engagement.agreed_fee_inr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums text-slate-600">
                      {formatHours(m.totalHours)} / {formatHours(m.engagement.budget_hours)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums text-slate-700">
                      {formatINR(m.projectedTotalCostInr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums font-semibold text-[#8F5700]">
                      {formatINR(m.recoverableFeeInr)}
                    </td>
                    <td
                      className={`py-3 px-3 text-right tabular-nums font-semibold ${
                        m.nonPermittedExposureInr > 0
                          ? 'text-[#B91C1C]'
                          : 'text-slate-400'
                      }`}
                    >
                      {formatINR(m.nonPermittedExposureInr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold whitespace-nowrap ${
                          gm >= 15
                            ? 'bg-[#E3F7F5] text-[#0B6E68]'
                            : gm >= 0
                              ? 'bg-[#FFF4DC] text-[#8F5700]'
                              : 'bg-[#FEECEC] text-[#B91C1C]'
                        }`}
                      >
                        {gm.toFixed(1)}%
                      </span>
                    </td>
                    <td className="py-3 pl-3 pr-6 text-right no-print">
                      <button
                        type="button"
                        onClick={() => onOpenEngagement(m.engagement.engagement_id)}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0B6E68] hover:underline cursor-pointer whitespace-nowrap"
                      >
                        View
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              {(() => {
                const totalGm = computeGrossMarginPercent(
                  summary.agreedFeeInr,
                  summary.totalProjectedCostInr
                );
                return (
                  <tr className="border-t border-slate-200 bg-slate-50 text-xs font-bold text-[#0E1A3A]">
                    <td className="py-3 pl-6 pr-3">Portfolio total</td>
                    <td className="py-3 px-3 text-right tabular-nums">
                      {formatINR(summary.agreedFeeInr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums">
                      {formatHours(
                        filteredMetrics.reduce((s, m) => s + m.totalHours, 0)
                      )}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums">
                      {formatINR(summary.totalProjectedCostInr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums text-[#8F5700]">
                      {formatINR(summary.recoverableFeeInr)}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums text-[#B91C1C]">
                      {formatINR(summary.nonPermittedExposureInr)}
                    </td>
                    <td
                      className={`py-3 px-3 text-right tabular-nums whitespace-nowrap ${
                        totalGm >= 15
                          ? 'text-[#0B6E68]'
                          : totalGm >= 0
                            ? 'text-[#8F5700]'
                            : 'text-[#B91C1C]'
                      }`}
                    >
                      {totalGm.toFixed(1)}%
                    </td>
                    <td className="py-3 pl-3 pr-6 no-print" />
                  </tr>
                );
              })()}
            </tfoot>
          </table>
        </div>
      </section>

      {/* One-Click Copyable Partner Brief */}
      <section className="rounded-2xl bg-[#0E1A3A] text-white p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="font-display text-lg font-bold">
              Copyable partner brief
            </h2>
            <p className="text-xs text-slate-300 mt-0.5">
              Ready to paste into your weekly Partner WhatsApp group, email digest, or Audit Committee deck.
            </p>
          </div>
          <button
            type="button"
            onClick={handleCopyBrief}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#14A39A] hover:bg-[#118C84] text-white text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap self-start sm:self-auto no-print"
          >
            {copied ? (
              <Check className="w-3.5 h-3.5" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
            <span>{copied ? 'Copied to clipboard' : 'Copy partner brief'}</span>
          </button>
        </div>
        <pre className="rounded-xl bg-[#162650] border border-white/10 p-4 text-xs text-slate-100 font-sans whitespace-pre-wrap leading-relaxed overflow-x-auto tabular-nums">
          {partnerBriefText}
        </pre>
      </section>
    </div>
  );
};
