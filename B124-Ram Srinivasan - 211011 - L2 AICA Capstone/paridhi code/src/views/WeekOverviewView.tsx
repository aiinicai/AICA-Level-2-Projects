import React from 'react';
import { ArrowRight, CalendarCheck2, Clock } from 'lucide-react';
import type {
  Attendance,
  EngagementMetrics,
  NavScreen,
  Outcome,
  Staff,
  TimeEntry,
} from '../types';
import {
  ALL_OUTCOMES,
  OUTCOME_STYLES,
  computeAttendanceSummaries,
  computeGrossMarginPercent,
  computePortfolioSummary,
  formatDayLabel,
  formatHours,
  formatINR,
  formatINRCompact,
} from '../utils/format';
import { OutcomePill } from '../components/StatusPill';

interface WeekOverviewViewProps {
  metricsList: EngagementMetrics[];
  staffList: Staff[];
  entries: TimeEntry[];
  attendance: Attendance[];
  weekDates: string[];
  onNavigate: (screen: NavScreen) => void;
  onJumpToOutcome: (outcome: Outcome) => void;
  onOpenEngagement: (engagementId: string) => void;
}

const ATTENDANCE_ABBR: Record<string, { label: string; cls: string }> = {
  Present: { label: 'P', cls: 'bg-[#E3F7F5] text-[#0B6E68]' },
  'Client Site': { label: 'CS', cls: 'bg-[#E8F0FE] text-[#1D4ED8]' },
  Remote: { label: 'R', cls: 'bg-[#F3ECFF] text-[#6D28D9]' },
  'Half Day': { label: 'HD', cls: 'bg-[#FFF4DC] text-[#8F5700]' },
  Leave: { label: 'L', cls: 'bg-[#FEECEC] text-[#B91C1C]' },
  'Weekly Off': { label: '—', cls: 'bg-slate-100 text-slate-400' },
};

export const WeekOverviewView: React.FC<WeekOverviewViewProps> = ({
  metricsList,
  staffList,
  entries,
  attendance,
  weekDates,
  onNavigate,
  onJumpToOutcome,
  onOpenEngagement,
}) => {
  const summary = computePortfolioSummary(metricsList);
  const attendanceSummaries = computeAttendanceSummaries(
    staffList,
    attendance,
    entries,
    weekDates
  );

  const totalPresent = attendanceSummaries.reduce(
    (s, r) => s + r.presentHours,
    0
  );
  const totalGapStaff = attendanceSummaries.filter(
    (r) => Math.abs(r.varianceHours) >= 1.5
  ).length;

  const grossMarginPct = computeGrossMarginPercent(
    summary.agreedFeeInr,
    summary.totalProjectedCostInr
  );
  const grossMarginBadge =
    grossMarginPct < 0
      ? { label: 'Loss', cls: 'text-[#B91C1C] bg-[#FEECEC]' }
      : grossMarginPct < 15
        ? { label: 'Thin margin', cls: 'text-[#8F5700] bg-[#FFF4DC]' }
        : { label: 'Healthy', cls: 'text-[#0B6E68] bg-[#E3F7F5]' };

  return (
    <div className="space-y-8">
      {/* Vibrant color-blocked KPI hero strip */}
      <section aria-label="Weekly key metrics">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {/* Deep Navy KPI Card */}
          <div className="rounded-2xl bg-[#0E1A3A] text-white p-6 flex flex-col justify-between min-h-[156px]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-300 tracking-wide">
                Total logged hours
              </span>
              <Clock className="w-4 h-4 text-[#14A39A] shrink-0" />
            </div>
            <div className="mt-4">
              <div className="font-display text-4xl font-bold tracking-tight tabular-nums leading-none">
                {formatHours(summary.totalWeekHours)}
              </div>
              <p className="mt-2.5 text-xs text-slate-300 tabular-nums">
                {entries.length} entries · {formatINRCompact(summary.totalWeekCostInr)} cost this week
              </p>
            </div>
          </div>

          {/* Marigold KPI Card */}
          <div className="rounded-2xl bg-[#F4A51C] text-[#0E1A3A] p-6 flex flex-col justify-between min-h-[156px]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-[#0E1A3A]/80 tracking-wide">
                At-risk / unbilled value
              </span>
            </div>
            <div className="mt-4">
              <div className="font-display text-4xl font-bold tracking-tight tabular-nums leading-none">
                {formatINRCompact(summary.atRiskTotalInr)}
              </div>
              <p className="mt-2.5 text-xs font-medium text-[#0E1A3A]/85 tabular-nums">
                {formatINRCompact(summary.recoverableFeeInr)} recoverable ·{' '}
                {formatINRCompact(summary.nonPermittedExposureInr)} barred
              </p>
            </div>
          </div>

          {/* Teal KPI Card */}
          <button
            type="button"
            onClick={() => onNavigate('review')}
            className="text-left rounded-2xl bg-[#14A39A] hover:bg-[#118C84] text-white p-6 flex flex-col justify-between min-h-[156px] transition-colors cursor-pointer group"
          >
            <div className="flex items-center justify-between gap-2 w-full">
              <span className="text-xs font-semibold text-white/90 tracking-wide">
                Pending review
              </span>
              <ArrowRight className="w-4 h-4 text-white/80 transition-transform group-hover:translate-x-0.5 shrink-0" />
            </div>
            <div className="mt-4">
              <div className="font-display text-4xl font-bold tracking-tight tabular-nums leading-none">
                {summary.pendingCount}
              </div>
              <p className="mt-2.5 text-xs text-white/90">
                {summary.pendingCount > 0
                  ? 'Open Review queue to approve or escalate'
                  : 'All current week entries reviewed'}
              </p>
            </div>
          </button>

          {/* Crisp White KPI Card: Gross Margin */}
          <div className="rounded-2xl bg-white border border-slate-200 text-[#0E1A3A] p-6 flex flex-col justify-between min-h-[156px]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-500 tracking-wide">
                Gross margin
              </span>
              <span
                className={`text-xs font-semibold px-2 py-0.5 rounded-full whitespace-nowrap ${grossMarginBadge.cls}`}
              >
                {grossMarginBadge.label}
              </span>
            </div>
            <div className="mt-4">
              <div
                className={`font-display text-4xl font-bold tracking-tight tabular-nums leading-none ${
                  grossMarginPct < 0 ? 'text-[#B91C1C]' : 'text-[#0E1A3A]'
                }`}
              >
                {grossMarginPct.toFixed(1)}%
              </div>
              <p className="mt-2.5 text-xs text-slate-500 tabular-nums">
                ({formatINRCompact(summary.agreedFeeInr)} −{' '}
                {formatINRCompact(summary.totalProjectedCostInr)}) ÷{' '}
                {formatINRCompact(summary.agreedFeeInr)}
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Stacked Outcome Breakdown Bar */}
      <section className="rounded-2xl bg-white border border-slate-200 p-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h2 className="font-display text-lg font-bold text-[#0E1A3A]">
              Weekly outcome breakdown
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Every logged hour classified against its signed engagement letter clause. Click any outcome to inspect in Review queue.
            </p>
          </div>
          <div className="text-xs font-medium text-slate-500 tabular-nums whitespace-nowrap">
            {formatHours(summary.totalWeekHours)} · {formatINR(summary.totalWeekCostInr)}
          </div>
        </div>

        {/* Stacked proportional bar */}
        <div
          className="mt-5 h-5 w-full rounded-full overflow-hidden flex bg-slate-100"
          role="img"
          aria-label="Stacked breakdown of weekly hours by scope outcome"
        >
          {ALL_OUTCOMES.map((outcome) => {
            const hrs = summary.outcomeHours[outcome];
            const pct =
              summary.totalWeekHours > 0
                ? (hrs / summary.totalWeekHours) * 100
                : 0;
            if (pct <= 0) return null;
            return (
              <button
                key={outcome}
                type="button"
                onClick={() => onJumpToOutcome(outcome)}
                title={`${outcome}: ${formatHours(hrs)} (${pct.toFixed(0)}%)`}
                className="h-full transition-opacity hover:opacity-85 cursor-pointer"
                style={{
                  width: `${pct}%`,
                  backgroundColor: OUTCOME_STYLES[outcome].solid,
                }}
              />
            );
          })}
        </div>

        {/* Outcome Legend Cards */}
        <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {ALL_OUTCOMES.map((outcome) => {
            const hrs = summary.outcomeHours[outcome];
            const cost = summary.outcomeCosts[outcome];
            const pct =
              summary.totalWeekHours > 0
                ? (hrs / summary.totalWeekHours) * 100
                : 0;
            return (
              <button
                key={outcome}
                type="button"
                onClick={() => onJumpToOutcome(outcome)}
                className="text-left rounded-xl border border-slate-200 hover:border-[#0E1A3A]/35 p-3.5 transition-colors cursor-pointer bg-slate-50/50 hover:bg-white flex flex-col justify-between"
              >
                <div className="flex items-start justify-between gap-2">
                  <OutcomePill outcome={outcome} size="sm" />
                </div>
                <div className="mt-3">
                  <div className="font-display text-xl font-bold text-[#0E1A3A] tabular-nums leading-none">
                    {formatINRCompact(cost)}
                  </div>
                  <div className="mt-1.5 text-xs text-slate-500 tabular-nums">
                    {formatHours(hrs)} · {pct.toFixed(0)}% of week
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Engagement Burn Progress Cards */}
      <section>
        <div className="flex items-end justify-between gap-4 mb-4">
          <div>
            <h2 className="font-display text-lg font-bold text-[#0E1A3A]">
              Engagement budget burn
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Prior hours plus this week’s entries compared against agreed statutory audit budgets
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('engagements')}
            className="text-xs font-semibold text-[#0E1A3A] hover:text-[#14A39A] inline-flex items-center gap-1 whitespace-nowrap shrink-0 cursor-pointer"
          >
            View all letters
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {metricsList.map((m) => {
            const clampedBurn = Math.min(100, m.burnPercent);
            const barColor =
              m.burnPercent >= 92
                ? '#DC2626'
                : m.burnPercent >= 80
                  ? '#F4A51C'
                  : '#14A39A';
            const statusText =
              m.burnPercent >= 92
                ? 'Over-burn risk'
                : m.burnPercent >= 80
                  ? 'Watch closely'
                  : 'On track';

            return (
              <button
                key={m.engagement.engagement_id}
                type="button"
                onClick={() => onOpenEngagement(m.engagement.engagement_id)}
                className="text-left rounded-2xl bg-white border border-slate-200 hover:border-[#0E1A3A]/40 p-5 transition-all cursor-pointer flex flex-col justify-between group"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                    <span className="truncate">
                      {m.engagement.engagement_type} · {m.engagement.financial_year}
                    </span>
                    <span className="tabular-nums font-medium shrink-0">
                      {m.engagement.city}
                    </span>
                  </div>
                  <h3 className="font-display text-base font-bold text-[#0E1A3A] mt-1.5 leading-snug group-hover:text-[#14A39A] transition-colors">
                    {m.engagement.client_name}
                  </h3>
                </div>

                <div className="mt-4">
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <span className="font-semibold text-[#0E1A3A] tabular-nums">
                      {formatHours(m.totalHours)} / {formatHours(m.engagement.budget_hours)}
                    </span>
                    <span className="text-slate-500 tabular-nums">
                      {m.burnPercent.toFixed(0)}% · {statusText}
                    </span>
                  </div>
                  <div className="mt-2 h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${clampedBurn}%`,
                        backgroundColor: barColor,
                      }}
                    />
                  </div>
                </div>

                <div className="mt-4 pt-3.5 border-t border-slate-100 flex items-center justify-between gap-2 text-xs">
                  <span className="text-slate-600 tabular-nums">
                    Fee{' '}
                    <strong className="text-[#0E1A3A]">
                      {formatINRCompact(m.engagement.agreed_fee_inr)}
                    </strong>
                  </span>
                  <span className="text-slate-600 tabular-nums">
                    Recoverable{' '}
                    <strong
                      className={
                        m.recoverableFeeInr > 0
                          ? 'text-[#8F5700]'
                          : 'text-slate-500'
                      }
                    >
                      {formatINRCompact(m.recoverableFeeInr)}
                    </strong>
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Attendance Reconciliation Snapshot */}
      <section className="rounded-2xl bg-white border border-slate-200 overflow-hidden">
        <div className="p-6 pb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <CalendarCheck2 className="w-4 h-4 text-[#14A39A]" />
              <h2 className="font-display text-lg font-bold text-[#0E1A3A]">
                Attendance reconciliation (Mon – Sat)
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Variance = logged timesheet hours minus recorded attendance hours.{' '}
              <span className="tabular-nums font-medium text-[#0E1A3A]">
                {totalGapStaff} staff
              </span>{' '}
              show a variance of 1.5h or more.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium text-slate-600">
            <span>P Present</span>
            <span>·</span>
            <span>CS Client Site</span>
            <span>·</span>
            <span>R Remote</span>
            <span>·</span>
            <span>HD Half Day</span>
            <span>·</span>
            <span>L Leave</span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[780px]">
            <thead>
              <tr className="border-y border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
                <th className="py-2.5 pl-6 pr-3">Staff member</th>
                {weekDates.map((d) => (
                  <th key={d} className="py-2.5 px-2 text-center whitespace-nowrap">
                    {formatDayLabel(d)}
                  </th>
                ))}
                <th className="py-2.5 px-3 text-right whitespace-nowrap">
                  Present
                </th>
                <th className="py-2.5 px-3 text-right whitespace-nowrap">
                  Logged
                </th>
                <th className="py-2.5 pl-3 pr-6 text-right whitespace-nowrap">
                  Variance
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {attendanceSummaries.map((row) => {
                const isGap = Math.abs(row.varianceHours) >= 1.5;
                const varianceTone =
                  row.varianceHours < -1.0
                    ? 'text-[#B91C1C] bg-[#FEECEC]'
                    : row.varianceHours > 1.0
                      ? 'text-[#8F5700] bg-[#FFF4DC]'
                      : 'text-[#0B6E68] bg-[#E3F7F5]';
                return (
                  <tr
                    key={row.staff.employee_id}
                    className="hover:bg-slate-50/70 transition-colors"
                  >
                    <td className="py-2.5 pl-6 pr-3">
                      <div className="font-semibold text-[#0E1A3A]">
                        {row.staff.name}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {row.staff.role} · {formatINR(row.staff.rate_inr_per_hour)}/hr
                      </div>
                    </td>
                    {row.days.map((day) => {
                      const abbr = ATTENDANCE_ABBR[day.status] ?? {
                        label: '—',
                        cls: 'bg-slate-100 text-slate-500',
                      };
                      return (
                        <td key={day.date} className="py-2.5 px-2 text-center">
                          <div
                            title={`${day.status} (${day.hours_present}h)`}
                            className={`inline-flex flex-col items-center justify-center w-10 h-9 rounded-lg ${abbr.cls}`}
                          >
                            <span className="text-[11px] font-bold leading-none">
                              {abbr.label}
                            </span>
                            {day.hours_present > 0 && (
                              <span className="text-[9px] tabular-nums mt-0.5 opacity-85">
                                {day.hours_present}h
                              </span>
                            )}
                          </div>
                        </td>
                      );
                    })}
                    <td className="py-2.5 px-3 text-right tabular-nums text-slate-700 font-medium">
                      {formatHours(row.presentHours)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-[#0E1A3A] font-semibold">
                      {formatHours(row.loggedHours)}
                    </td>
                    <td className="py-2.5 pl-3 pr-6 text-right tabular-nums">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap ${
                          isGap ? varianceTone : 'text-[#0B6E68] bg-[#E3F7F5]'
                        }`}
                      >
                        {row.varianceHours > 0 ? '+' : ''}
                        {row.varianceHours.toFixed(1)}h
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-200 bg-slate-50 text-xs font-semibold text-[#0E1A3A]">
                <td className="py-3 pl-6 pr-3" colSpan={7}>
                  Team total ({staffList.length} staff)
                </td>
                <td className="py-3 px-3 text-right tabular-nums">
                  {formatHours(totalPresent)}
                </td>
                <td className="py-3 px-3 text-right tabular-nums">
                  {formatHours(summary.totalWeekHours)}
                </td>
                <td className="py-3 pl-3 pr-6 text-right tabular-nums">
                  {summary.totalWeekHours - totalPresent > 0 ? '+' : ''}
                  {(summary.totalWeekHours - totalPresent).toFixed(1)}h
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>
    </div>
  );
};
