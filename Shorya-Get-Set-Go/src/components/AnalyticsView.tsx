import React, { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ActivityKey, ActivityStatus, AppWorkspaceState } from '../types/study';
import {
  ACTIVITY_DEFINITIONS,
  addDaysISO,
  calculateChapterScore,
  formatDisplayDate,
  formatMinutes,
  getChapterClassification,
  getChapterStageBadgeStyle,
  getIncludedChapters,
  getTodayISO,
} from '../utils/scoreEngine';
import { getThemeChartColors, ResolvedTheme } from '../utils/theme';

interface AnalyticsViewProps {
  state: AppWorkspaceState;
  resolvedTheme: ResolvedTheme;
  onOpenChapterDetail: (chapterId: string) => void;
}

export const AnalyticsView: React.FC<AnalyticsViewProps> = ({
  state,
  resolvedTheme,
  onOpenChapterDetail,
}) => {
  const today = getTodayISO();
  const chartColors = useMemo(() => getThemeChartColors(resolvedTheme), [resolvedTheme]);

  const activeSubjects = useMemo(
    () => state.subjects.filter((s) => s.isActive),
    [state.subjects]
  );
  const activeSet = useMemo(() => new Set(activeSubjects.map((s) => s.code)), [activeSubjects]);
  const allIncluded = useMemo(
    () => getIncludedChapters(state.chapters, activeSet),
    [state.chapters, activeSet]
  );

  const [subjectFilter, setSubjectFilter] = useState<string>('ALL');
  const [chapterFilter, setChapterFilter] = useState<string>('ALL');
  const [dateRange, setDateRange] = useState<'7d' | '30d' | 'all'>('30d');
  const [activityFilter, setActivityFilter] = useState<'ALL' | ActivityKey>('ALL');

  const filteredChapters = useMemo(() => {
    return allIncluded.filter((c) => {
      if (subjectFilter !== 'ALL' && c.subjectCode !== subjectFilter) return false;
      if (chapterFilter !== 'ALL' && c.id !== chapterFilter) return false;
      return true;
    });
  }, [allIncluded, subjectFilter, chapterFilter]);

  // 1. Overall Preparation %
  const overallPrepPct = useMemo(() => {
    if (filteredChapters.length === 0) return 0;
    const sum = filteredChapters.reduce((acc, ch) => {
      if (activityFilter === 'ALL') {
        return acc + calculateChapterScore(ch.progress, state.profile.activityWeights);
      }
      const st = ch.progress[activityFilter]?.status;
      return acc + (st === ActivityStatus.COMPLETED ? 100 : st === ActivityStatus.IN_PROGRESS ? 50 : 0);
    }, 0);
    return Math.round(sum / filteredChapters.length);
  }, [filteredChapters, activityFilter, state.profile.activityWeights]);

  // 2. Subject-wise completion
  const subjectComparisonData = useMemo(() => {
    return activeSubjects.map((sub) => {
      const chs = allIncluded.filter((c) => c.subjectCode === sub.code);
      const score =
        chs.length > 0
          ? Math.round(
              chs.reduce(
                (acc, c) => acc + calculateChapterScore(c.progress, state.profile.activityWeights),
                0
              ) / chs.length
            )
          : 0;
      const readingPct =
        chs.length > 0
          ? Math.round(
              (chs.filter((c) => c.progress[ActivityKey.READING].status === ActivityStatus.COMPLETED)
                .length /
                chs.length) *
                100
            )
          : 0;
      const revisionPct =
        chs.length > 0
          ? Math.round(
              (chs.filter(
                (c) => c.progress[ActivityKey.REVISION_1].status === ActivityStatus.COMPLETED
              ).length /
                chs.length) *
                100
            )
          : 0;
      return {
        subject: sub.code,
        name: sub.name,
        preparation: score,
        reading: readingPct,
        revision: revisionPct,
      };
    });
  }, [activeSubjects, allIncluded, state.profile.activityWeights]);

  // 5. Revision backlog
  const revisionBacklog = useMemo(() => {
    return state.revisions.filter((r) => {
      if (subjectFilter !== 'ALL' && r.subjectCode !== subjectFilter) return false;
      return r.status === 'pending' && r.scheduledDate <= today;
    }).length;
  }, [state.revisions, subjectFilter, today]);

  // 6, 7, 8. Daily, Weekly, Monthly Study Hours
  const studyHoursSummary = useMemo(() => {
    const startBound =
      dateRange === '7d'
        ? addDaysISO(today, -6)
        : dateRange === '30d'
        ? addDaysISO(today, -29)
        : '2000-01-01';

    const logs = state.studyTargets.filter((t) => {
      if (t.date < startBound) return false;
      if (subjectFilter !== 'ALL' && t.subjectCode !== subjectFilter) return false;
      if (chapterFilter !== 'ALL' && t.chapterId !== chapterFilter) return false;
      if (activityFilter !== 'ALL' && t.activityKey !== activityFilter) return false;
      return true;
    });

    const todayMins = logs.filter((l) => l.date === today).reduce((s, l) => s + l.actualMinutes, 0);
    const weekStart = addDaysISO(today, -6);
    const weekMins = logs.filter((l) => l.date >= weekStart).reduce((s, l) => s + l.actualMinutes, 0);
    const monthStart = addDaysISO(today, -29);
    const monthMins = logs.filter((l) => l.date >= monthStart).reduce((s, l) => s + l.actualMinutes, 0);

    // Group by date for daily chart
    const byDate = new Map<string, number>();
    logs.forEach((l) => {
      byDate.set(l.date, (byDate.get(l.date) ?? 0) + l.actualMinutes);
    });
    const series = Array.from(byDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([d, mins]) => ({
        date: formatDisplayDate(d),
        hours: Number((mins / 60).toFixed(2)),
      }));

    return { todayMins, weekMins, monthMins, series };
  }, [state.studyTargets, dateRange, subjectFilter, chapterFilter, activityFilter, today]);

  // 9. Mock Test Performance
  const mockTestSeries = useMemo(() => {
    return state.mockTests
      .filter((m) => subjectFilter === 'ALL' || m.subjectCode === subjectFilter)
      .sort((a, b) => a.testDate.localeCompare(b.testDate))
      .map((m) => ({
        date: formatDisplayDate(m.testDate),
        score: Math.round((m.marksObtained / m.maxMarks) * 100),
        title: m.testTitle,
      }));
  }, [state.mockTests, subjectFilter]);

  // 10, 11, 12. Strong, Weak, Immediate Attention Chapters
  const diagnosticChapters = useMemo(() => {
    const scored = filteredChapters.map((ch) => {
      const score = calculateChapterScore(ch.progress, state.profile.activityWeights);
      const cls = getChapterClassification(score, ch.progress);
      const hasOverdueRev = state.revisions.some(
        (r) => r.chapterId === ch.id && r.status === 'pending' && r.scheduledDate < today
      );
      const needsMockFollowUp = state.mockTests.some(
        (m) => m.chapterId === ch.id && m.followUpRevisionRequired
      );
      return { ch, score, cls, hasOverdueRev, needsMockFollowUp };
    });

    const strong = scored.filter((x) => x.score >= 75);
    const weak = scored.filter((x) => x.score < 45);
    const immediateAttention = scored.filter(
      (x) =>
        x.hasOverdueRev ||
        x.needsMockFollowUp ||
        (x.ch.progress[ActivityKey.READING].status === ActivityStatus.COMPLETED &&
          x.ch.progress[ActivityKey.REVISION_1].status === ActivityStatus.NOT_STARTED)
    );

    return { scored, strong, weak, immediateAttention };
  }, [filteredChapters, state.profile.activityWeights, state.revisions, state.mockTests, today]);

  const tooltipStyle = {
    borderRadius: '10px',
    border: `1px solid ${chartColors.tooltipBorder}`,
    backgroundColor: chartColors.tooltipBg,
    color: chartColors.tooltipText,
    fontSize: '12px',
  };

  const selectCls =
    'w-full min-h-[38px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1.5 text-xs text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
          Performance Analytics
        </h1>
        <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
          Compare reading vs revision depth, study hours, mock tests, and identify weak chapters
        </p>
      </div>

      {/* Filters */}
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 theme-surface">
        <div>
          <label className="block text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
            Subject
          </label>
          <select
            value={subjectFilter}
            onChange={(e) => {
              setSubjectFilter(e.target.value);
              setChapterFilter('ALL');
            }}
            className={selectCls}
          >
            <option value="ALL">All Active Subjects</option>
            {activeSubjects.map((s) => (
              <option key={s.code} value={s.code}>
                {s.name} ({s.code})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
            Chapter
          </label>
          <select
            value={chapterFilter}
            onChange={(e) => setChapterFilter(e.target.value)}
            className={selectCls}
          >
            <option value="ALL">All Chapters</option>
            {allIncluded
              .filter((c) => subjectFilter === 'ALL' || c.subjectCode === subjectFilter)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.chapterCode} — {c.chapterName}
                </option>
              ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
            Date Range
          </label>
          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value as '7d' | '30d' | 'all')}
            className={selectCls}
          >
            <option value="7d">Last 7 Days</option>
            <option value="30d">Last 30 Days</option>
            <option value="all">Full Session</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
            Activity
          </label>
          <select
            value={activityFilter}
            onChange={(e) => setActivityFilter(e.target.value as 'ALL' | ActivityKey)}
            className={selectCls}
          >
            <option value="ALL">All 9 Activities</option>
            {ACTIVITY_DEFINITIONS.map((def) => (
              <option key={def.key} value={def.key}>
                {def.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Top KPI Row */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[#E8EDFF]/60 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Overall Preparation</div>
          <div className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums mt-1">
            {overallPrepPct}%
          </div>
        </div>
        <div className="rounded-xl border border-[#F7C6AB] dark:border-[#F6B99E]/35 bg-[#FFE7D9]/70 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Revision Backlog</div>
          <div className="font-display text-2xl font-extrabold text-[#9A4223] dark:text-[#F6B99E] tabular-nums mt-1">
            {revisionBacklog}
          </div>
        </div>
        <div className="rounded-xl border border-[#C5DCFC] dark:border-[#9BB2FF]/35 bg-[#DCEBFF]/65 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Today’s Hours</div>
          <div className="font-display text-2xl font-extrabold text-[#6278D8] dark:text-[#9BB2FF] tabular-nums mt-1">
            {formatMinutes(studyHoursSummary.todayMins)}
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Weekly Hours (7d)</div>
          <div className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums mt-1">
            {formatMinutes(studyHoursSummary.weekMins)}
          </div>
        </div>
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Monthly Hours (30d)</div>
          <div className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums mt-1">
            {formatMinutes(studyHoursSummary.monthMins)}
          </div>
        </div>
      </div>

      {/* Charts Row 1: Subject Completion & Reading vs Revision Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Subject-Wise Completion (%)
          </h2>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mb-4">
            Weighted preparation score across all included chapters
          </p>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subjectComparisonData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                <XAxis dataKey="subject" tick={{ fontSize: 12, fill: chartColors.axis }} axisLine={false} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="preparation" name="Preparation (%)" fill={chartColors.primaryBar} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Reading vs Revision 1 Comparison
          </h2>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mb-4">
            Highlights chapters read but not yet revised
          </p>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subjectComparisonData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                <XAxis dataKey="subject" tick={{ fontSize: 12, fill: chartColors.axis }} axisLine={false} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="reading" name="Reading Done (%)" fill={chartColors.mutedBar} radius={[4, 4, 0, 0]} />
                <Bar dataKey="revision" name="Revision 1 Done (%)" fill={chartColors.primaryBar} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Charts Row 2: Daily Study Hours & Mock Test Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Daily Study Hours Trend
          </h2>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mb-4">
            Logged study hours across selected range
          </p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={studyHoursSummary.series} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <YAxis unit="h" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="hours" name="Hours" fill={chartColors.hoursBar} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Mock Test Performance Trend
          </h2>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mb-4">
            Percentage scored across assessments
          </p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={mockTestSeries} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line
                  type="monotone"
                  dataKey="score"
                  name="Score (%)"
                  stroke={chartColors.lineSuccess}
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: chartColors.lineSuccess }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Diagnostic Buckets: Strong, Weak, Immediate Attention */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <section className="rounded-2xl border border-[#A7DFC3] dark:border-[#A9E5C8]/35 bg-[var(--bg-card)] p-5 theme-surface">
          <h2 className="font-display text-sm font-bold text-[#166534] dark:text-[#A9E5C8] mb-3">
            Strong Chapters ({diagnosticChapters.strong.length})
          </h2>
          {diagnosticChapters.strong.length === 0 ? (
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              No chapters above 75% in this filter yet.
            </p>
          ) : (
            <div className="space-y-2">
              {diagnosticChapters.strong.map(({ ch, score }) => (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onOpenChapterDetail(ch.id)}
                  className="w-full text-left rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 flex items-center justify-between gap-2 hover:bg-[#DDF4E9]/50 dark:hover:bg-[#36435E] cursor-pointer transition-colors"
                >
                  <span className="text-xs font-medium text-[#343746] dark:text-[#F1F3FA] truncate">
                    {ch.chapterCode} · {ch.chapterName}
                  </span>
                  <span className="font-mono text-xs font-bold text-[#166534] dark:text-[#A9E5C8] tabular-nums">
                    {score}%
                  </span>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-[#F3DC96] dark:border-[#F5D58B]/35 bg-[var(--bg-card)] p-5 theme-surface">
          <h2 className="font-display text-sm font-bold text-[#8A5A12] dark:text-[#F5D58B] mb-3">
            Weak Chapters ({diagnosticChapters.weak.length})
          </h2>
          {diagnosticChapters.weak.length === 0 ? (
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              No chapters below 45% in this filter.
            </p>
          ) : (
            <div className="space-y-2">
              {diagnosticChapters.weak.map(({ ch, score }) => (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onOpenChapterDetail(ch.id)}
                  className="w-full text-left rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 flex items-center justify-between gap-2 hover:bg-[#FFF2C9]/60 dark:hover:bg-[#36435E] cursor-pointer transition-colors"
                >
                  <span className="text-xs font-medium text-[#343746] dark:text-[#F1F3FA] truncate">
                    {ch.chapterCode} · {ch.chapterName}
                  </span>
                  <span className="font-mono text-xs font-bold text-[#8A5A12] dark:text-[#F5D58B] tabular-nums">
                    {score}%
                  </span>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-[#F7C6AB] dark:border-[#F6B99E]/35 bg-[var(--bg-card)] p-5 theme-surface">
          <h2 className="font-display text-sm font-bold text-[#9A4223] dark:text-[#F6B99E] mb-3">
            Requires Immediate Attention ({diagnosticChapters.immediateAttention.length})
          </h2>
          {diagnosticChapters.immediateAttention.length === 0 ? (
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              No urgent revision or test gaps flagged.
            </p>
          ) : (
            <div className="space-y-2">
              {diagnosticChapters.immediateAttention.map(({ ch, hasOverdueRev, needsMockFollowUp }) => (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onOpenChapterDetail(ch.id)}
                  className="w-full text-left rounded-lg border border-[#F7C6AB] dark:border-[#F6B99E]/35 bg-[#FFE7D9]/60 dark:bg-[#F6B99E]/15 px-3 py-2 hover:opacity-90 cursor-pointer transition-opacity"
                >
                  <div className="text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] truncate">
                    {ch.chapterCode} · {ch.chapterName}
                  </div>
                  <div className="text-[11px] text-[#9A4223] dark:text-[#F6B99E]">
                    {hasOverdueRev
                      ? 'Overdue revision pending'
                      : needsMockFollowUp
                      ? 'Mock test follow-up flagged'
                      : 'Read but Revision 1 not started'}
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Chapter-wise Preparation Scores Table */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] overflow-hidden theme-surface">
        <div className="px-5 py-4 border-b border-[var(--border-subtle)]">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Chapter-Wise Preparation Scores
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                <th className="py-2.5 px-4">Code</th>
                <th className="py-2.5 px-4">Chapter</th>
                <th className="py-2.5 px-4">Stage</th>
                <th className="py-2.5 px-4 text-right">Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)] text-xs">
              {diagnosticChapters.scored.map(({ ch, score, cls }) => {
                const badge = getChapterStageBadgeStyle(cls.label);
                return (
                  <tr
                    key={ch.id}
                    onClick={() => onOpenChapterDetail(ch.id)}
                    className="hover:bg-[#E8EDFF]/40 dark:hover:bg-[#303B52] cursor-pointer transition-colors"
                  >
                    <td className="py-2.5 px-4 font-mono font-semibold text-[#343746] dark:text-[#F1F3FA]">
                      {ch.chapterCode}
                    </td>
                    <td className="py-2.5 px-4 font-medium text-[#343746] dark:text-[#F1F3FA]">
                      {ch.chapterName}
                    </td>
                    <td className="py-2.5 px-4">
                      <span
                        className={`px-2 py-0.5 rounded-md border text-[11px] font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                      >
                        {cls.label}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono font-bold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                      {score}%
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
