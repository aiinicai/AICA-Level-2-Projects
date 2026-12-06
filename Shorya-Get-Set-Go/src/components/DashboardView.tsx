import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  SlidersHorizontal,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ActivityKey,
  ActivityStatus,
  AppWorkspaceState,
  Chapter,
  NavSection,
} from '../types/study';
import {
  ACTIVITY_DEFINITIONS,
  addDaysISO,
  calculateChapterScore,
  formatDisplayDate,
  formatMinutes,
  getChapterClassification,
  getChapterSummaryBucket,
  getDaysUntil,
  getIncludedChapters,
  getTodayISO,
} from '../utils/scoreEngine';
import { getThemeChartColors, ResolvedTheme } from '../utils/theme';
import { CircularProgressRing } from './BrandMark';

interface DashboardViewProps {
  state: AppWorkspaceState;
  resolvedTheme: ResolvedTheme;
  onNavigate: (section: NavSection) => void;
  onSelectSubjectAndOpenChapters: (subjectCode: string) => void;
  onOpenChapterDetail: (chapterId: string) => void;
  onQuickUpdateActivity: (
    chapterId: string,
    activityKey: ActivityKey,
    status: ActivityStatus,
    minutesDelta?: number
  ) => void;
  onToggleTargetComplete: (targetId: string) => void;
  onLogTargetMinutes: (targetId: string, minutes: number) => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  state,
  resolvedTheme,
  onNavigate,
  onSelectSubjectAndOpenChapters,
  onOpenChapterDetail,
  onQuickUpdateActivity,
  onToggleTargetComplete,
  onLogTargetMinutes,
}) => {
  const today = getTodayISO();
  const chartColors = useMemo(() => getThemeChartColors(resolvedTheme), [resolvedTheme]);

  const activeSubjects = useMemo(
    () => state.subjects.filter((s) => s.isActive),
    [state.subjects]
  );
  const activeSubjectCodes = useMemo(
    () => new Set(activeSubjects.map((s) => s.code)),
    [activeSubjects]
  );
  const includedChapters = useMemo(
    () => getIncludedChapters(state.chapters, activeSubjectCodes),
    [state.chapters, activeSubjectCodes]
  );

  // Quick update drawer state on Dashboard (so progress can be updated directly from Dashboard!)
  const [quickChapterId, setQuickChapterId] = useState<string>(
    includedChapters[1]?.id ?? includedChapters[0]?.id ?? ''
  );
  const quickChapter: Chapter | undefined =
    includedChapters.find((c) => c.id === quickChapterId) ?? includedChapters[0];

  // B. Summary Cards
  const summaryCounts = useMemo(() => {
    let notStarted = 0;
    let inProgress = 0;
    let readingCompleted = 0;
    let fullyPrepared = 0;
    let officialCbseCount = 0;
    let customCount = 0;
    let demoCount = 0;

    includedChapters.forEach((ch) => {
      if (ch.sourceType === 'demo') demoCount++;
      else if (ch.sourceType === 'custom') customCount++;
      else officialCbseCount++;

      const bucket = getChapterSummaryBucket(ch.progress);
      if (bucket === 'not_started') notStarted++;
      else if (bucket === 'fully_prepared') fullyPrepared++;
      else if (bucket === 'reading_completed') readingCompleted++;
      else inProgress++;
    });

    return {
      totalSubjects: activeSubjects.length,
      totalChapters: includedChapters.length,
      officialCbseCount,
      customCount,
      demoCount,
      notStarted,
      inProgress,
      readingCompleted,
      fullyPrepared,
    };
  }, [activeSubjects.length, includedChapters]);

  // C. Overall Preparation Percentage
  const overallPercentage = useMemo(() => {
    if (includedChapters.length === 0) return 0;
    const total = includedChapters.reduce(
      (sum, ch) => sum + calculateChapterScore(ch.progress, state.profile.activityWeights),
      0
    );
    return Math.round(total / includedChapters.length);
  }, [includedChapters, state.profile.activityWeights]);

  // D. Activity-wise Progress
  const activityProgress = useMemo(() => {
    const total = includedChapters.length || 1;
    return ACTIVITY_DEFINITIONS.map((def) => {
      const completed = includedChapters.filter(
        (ch) => ch.progress[def.key]?.status === ActivityStatus.COMPLETED
      ).length;
      const inProg = includedChapters.filter(
        (ch) => ch.progress[def.key]?.status === ActivityStatus.IN_PROGRESS
      ).length;
      const pct = Math.round(((completed + inProg * 0.5) / total) * 100);
      return {
        ...def,
        completed,
        inProg,
        total: includedChapters.length,
        pct,
      };
    });
  }, [includedChapters]);

  // E. Subject-wise Performance
  const subjectStats = useMemo(() => {
    return activeSubjects.map((sub) => {
      const chs = includedChapters.filter((c) => c.subjectCode === sub.code);
      const completedCount = chs.filter(
        (c) =>
          getChapterClassification(
            calculateChapterScore(c.progress, state.profile.activityWeights),
            c.progress
          ).label === 'Exam Ready'
      ).length;
      const inProgressCount = chs.filter((c) => {
        const b = getChapterSummaryBucket(c.progress);
        return b === 'in_progress' || b === 'reading_completed';
      }).length;
      const avgPct =
        chs.length > 0
          ? Math.round(
              chs.reduce(
                (acc, c) => acc + calculateChapterScore(c.progress, state.profile.activityWeights),
                0
              ) / chs.length
            )
          : 0;
      return {
        ...sub,
        totalChapters: chs.length,
        completedCount,
        inProgressCount,
        avgPct,
      };
    });
  }, [activeSubjects, includedChapters, state.profile.activityWeights]);

  // F. Today's Study Targets
  const todayTargets = useMemo(
    () => state.studyTargets.filter((t) => t.date === today),
    [state.studyTargets, today]
  );
  const todayStats = useMemo(() => {
    const plannedMins = todayTargets.reduce((s, t) => s + t.targetMinutes, 0);
    const actualMins = todayTargets.reduce((s, t) => s + t.actualMinutes, 0);
    const completed = todayTargets.filter((t) => t.status === 'completed').length;
    const pending = todayTargets.filter((t) => t.status !== 'completed').length;
    const subjects = Array.from(new Set(todayTargets.map((t) => t.subjectCode)));
    return { plannedMins, actualMins, completed, pending, subjects };
  }, [todayTargets]);

  // G. Upcoming Activities
  const upcomingData = useMemo(() => {
    const overdueRevisions = state.revisions.filter(
      (r) => r.status === 'pending' && r.scheduledDate < today
    );
    const pendingRevisions = state.revisions.filter(
      (r) => r.status === 'pending' && r.scheduledDate >= today
    );
    const upcomingExams = state.exams.filter((ex) => ex.examDate >= today);
    const incompleteTargets = state.studyTargets.filter(
      (t) => t.date <= today && (t.status === 'pending' || t.status === 'missed')
    );
    return { overdueRevisions, pendingRevisions, upcomingExams, incompleteTargets };
  }, [state.revisions, state.exams, state.studyTargets, today]);

  // H. Weekly Study Summary (Last 7 days)
  const weeklyChartData = useMemo(() => {
    const rows = [];
    for (let offset = -6; offset <= 0; offset++) {
      const dISO = addDaysISO(today, offset);
      const dayTargets = state.studyTargets.filter((t) => t.date === dISO);
      const actualHours = Number(
        (dayTargets.reduce((s, t) => s + t.actualMinutes, 0) / 60).toFixed(2)
      );
      const targetHours = Number(
        (dayTargets.reduce((s, t) => s + t.targetMinutes, 0) / 60).toFixed(2)
      );
      const dt = new Date(dISO + 'T00:00:00');
      const label = dt.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric' });
      rows.push({
        date: dISO,
        label,
        actualHours,
        targetHours,
      });
    }
    return rows;
  }, [state.studyTargets, today]);

  const daysUntilExam = getDaysUntil(state.profile.primaryExamDate, today);

  return (
    <div className="space-y-6">
      {/* Header Section */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 sm:gap-5 min-w-0">
            <div className="w-20 h-20 sm:w-24 sm:h-24 shrink-0 rounded-xl overflow-hidden border border-[var(--border-subtle)] bg-white dark:bg-[#303B52]">
              <img
                src={state.profile.avatarUrl}
                alt={`${state.profile.name} profile portrait`}
                referrerPolicy="no-referrer"
                className="w-full h-full object-contain"
              />
            </div>
            <div className="min-w-0">
              <div className="text-xs font-medium text-[#62667A] dark:text-[#B7C0D3]">
                {state.profile.className} {state.profile.board} · Session {state.profile.academicSession}
              </div>
              <h1 className="font-display text-2xl sm:text-3xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tracking-tight mt-1 text-balance">
                SHORYA – GET SET GO!
              </h1>
              <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-1">
                Plan Smart. Study Consistently. Score Better.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap sm:flex-nowrap items-stretch gap-3 shrink-0">
            <div className="flex-1 sm:flex-initial rounded-xl border border-[var(--border-subtle)] bg-[#FFF2C9]/70 dark:bg-[#303B52] px-4 py-3 min-w-[190px] theme-surface">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[#62667A] dark:text-[#B7C0D3]">
                <Calendar className="w-3.5 h-3.5 text-[#8A5A12] dark:text-[#F5D58B]" />
                <span>{state.profile.primaryExamName}</span>
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                  {daysUntilExam > 0 ? `${daysUntilExam} days` : daysUntilExam === 0 ? 'Today' : 'Completed'}
                </span>
                <span className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                  {formatDisplayDate(state.profile.primaryExamDate)}
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => onNavigate(NavSection.CHAPTERS)}
              className="min-h-[44px] px-4 py-3 rounded-xl bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 transition-opacity flex items-center justify-center gap-2 whitespace-nowrap cursor-pointer"
            >
              <span>Update Chapter Progress</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </section>

      {/* B. Summary Cards (6 metrics) */}
      <section aria-label="Preparation summary counts" className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          {
            label: 'Total Subjects',
            value: summaryCounts.totalSubjects,
            sub: 'Selected active',
            cardCls: 'bg-[#E8EDFF]/65 dark:bg-[#29344B] border-[#D5DDFB] dark:border-[var(--border-subtle)]',
            tone: 'text-[#343746] dark:text-[#F1F3FA]',
          },
          {
            label: 'Total Tracked Chapters',
            value: summaryCounts.totalChapters,
            sub: `${summaryCounts.officialCbseCount} Official · ${summaryCounts.customCount} Custom · ${summaryCounts.demoCount} Demo`,
            cardCls: 'bg-[var(--bg-card)] border-[var(--border-subtle)]',
            tone: 'text-[#343746] dark:text-[#F1F3FA]',
          },
          {
            label: 'Not Started',
            value: summaryCounts.notStarted,
            sub: '0 of 9 activities',
            cardCls: 'bg-[var(--bg-card)] border-[var(--border-subtle)]',
            tone: 'text-[#62667A] dark:text-[#B7C0D3]',
          },
          {
            label: 'In Progress',
            value: summaryCounts.inProgress,
            sub: 'Started prep',
            cardCls: 'bg-[#FFF2C9]/65 dark:bg-[#29344B] border-[#F3DC96] dark:border-[#F5D58B]/30',
            tone: 'text-[#8A5A12] dark:text-[#F5D58B]',
          },
          {
            label: 'Reading Completed',
            value: summaryCounts.readingCompleted,
            sub: 'Need rev & practice',
            cardCls: 'bg-[#DCEBFF]/70 dark:bg-[#29344B] border-[#C5DCFC] dark:border-[#B7C7FF]/30',
            tone: 'text-[#6278D8] dark:text-[#B7C7FF]',
          },
          {
            label: 'Fully Prepared',
            value: summaryCounts.fullyPrepared,
            sub: 'All 9 completed',
            cardCls: 'bg-[#DDF4E9]/70 dark:bg-[#29344B] border-[#A7DFC3] dark:border-[#A9E5C8]/30',
            tone: 'text-[#166534] dark:text-[#A9E5C8]',
          },
        ].map((card) => (
          <div
            key={card.label}
            className={`rounded-xl border p-4 flex flex-col justify-between theme-surface ${card.cardCls}`}
          >
            <div className="text-xs font-medium text-[#62667A] dark:text-[#B7C0D3]">{card.label}</div>
            <div className={`font-display text-2xl font-extrabold tabular-nums mt-2 ${card.tone}`}>
              {card.value}
            </div>
            <div className="text-[11px] text-[#7B8094] dark:text-[#94A0B8] mt-1">{card.sub}</div>
          </div>
        ))}
      </section>

      {/* C. Overall Progress + D. Activity-wise Progress */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div className="lg:col-span-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 flex flex-col items-center justify-between text-center theme-surface">
          <div className="w-full text-left">
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Overall Preparation Score
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
              Weighted across all 9 independent activities
            </p>
          </div>
          <div className="my-5">
            <CircularProgressRing
              percentage={overallPercentage}
              size={168}
              strokeWidth={14}
              label="Syllabus Ready"
              sublabel={`${summaryCounts.fullyPrepared}/${summaryCounts.totalChapters} Exam Ready`}
              resolvedTheme={resolvedTheme}
            />
          </div>
          <div className="w-full pt-3 border-t border-[var(--border-subtle)] flex items-center justify-between text-xs text-[#62667A] dark:text-[#B7C0D3]">
            <span>Reading completed ≠ Exam ready</span>
            <button
              type="button"
              onClick={() => onNavigate(NavSection.ANALYTICS)}
              className="font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline cursor-pointer"
            >
              Deep Analytics
            </button>
          </div>
        </div>

        <div className="lg:col-span-8 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Activity-Wise Preparation Progress
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                Each of the 9 study stages is tracked independently per chapter
              </p>
            </div>
            <span className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
              {includedChapters.length} chapters
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-5 gap-y-4">
            {activityProgress.map((act) => (
              <div key={act.key} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-[#343746] dark:text-[#F1F3FA] truncate">
                    {act.label}
                  </span>
                  <span className="font-mono font-semibold text-[#6278D8] dark:text-[#9BB2FF] tabular-nums ml-2">
                    {act.pct}%
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-[#E8EDFF] dark:bg-[#303B52] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#6278D8] dark:bg-[#9BB2FF] transition-all duration-300"
                    style={{ width: `${act.pct}%` }}
                  />
                </div>
                <div className="text-[11px] text-[#7B8094] dark:text-[#94A0B8] tabular-nums">
                  {act.completed} done · {act.inProg} active
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* E. Subject-wise Performance */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Subject-Wise Performance
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
              Select a subject card to view or update its chapters
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate(NavSection.SUBJECTS)}
            className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline cursor-pointer"
          >
            Manage Subjects
          </button>
        </div>

        {subjectStats.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-secondary)] p-6 text-center space-y-3 theme-surface">
            <div className="text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
              Your workspace is clean and ready
            </div>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] max-w-lg mx-auto">
              Select your applicable CBSE Class 11 subjects in My Subjects, then add or import your
              verified chapters via Excel or CSV to start tracking all 9 study activities.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => onNavigate(NavSection.SUBJECTS)}
                className="min-h-[38px] px-4 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer"
              >
                Select Applicable Subjects
              </button>
              <button
                type="button"
                onClick={() => onNavigate(NavSection.CHAPTERS)}
                className="min-h-[38px] px-4 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Import Chapters (Excel / CSV)
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
            {subjectStats.map((sub) => (
              <button
                key={sub.code}
                type="button"
                onClick={() => onSelectSubjectAndOpenChapters(sub.code)}
                className="text-left rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:bg-[#E8EDFF]/50 dark:hover:bg-[#36435E] hover:border-[var(--border-strong)] p-4 transition-colors flex flex-col justify-between cursor-pointer"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                      {sub.code}
                    </span>
                    <span className="font-display text-lg font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                      {sub.avgPct}%
                    </span>
                  </div>
                  <div className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA] mt-1 truncate">
                    {sub.name}
                  </div>
                </div>

                <div className="mt-3 space-y-2">
                  <div className="h-2 w-full rounded-full bg-[var(--bg-card)] dark:bg-[#202638] overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{ width: `${sub.avgPct}%`, backgroundColor: sub.colorHex }}
                    />
                  </div>
                  <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                    {sub.totalChapters} ch · {sub.completedCount} ready · {sub.inProgressCount} active
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Quick Chapter Activity Updater right on Dashboard */}
      {quickChapter && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[#6278D8] dark:text-[#9BB2FF]" />
              <div>
                <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                  Quick Activity Update (From Dashboard)
                </h2>
                <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                  Tap any activity state below to update a chapter in under 10 seconds
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <select
                value={quickChapter.id}
                onChange={(e) => setQuickChapterId(e.target.value)}
                aria-label="Select chapter for quick update"
                className="min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1.5 text-xs font-medium text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]"
              >
                {includedChapters.map((ch) => (
                  <option key={ch.id} value={ch.id}>
                    {ch.chapterCode} — {ch.chapterName}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => onOpenChapterDetail(quickChapter.id)}
                className="min-h-[40px] px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] whitespace-nowrap cursor-pointer transition-colors"
              >
                Full Details
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-3 gap-2.5">
            {ACTIVITY_DEFINITIONS.map((def) => {
              const rec = quickChapter.progress[def.key];
              return (
                <div
                  key={def.key}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 flex items-center justify-between gap-2 theme-surface"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] truncate">
                      {def.order}. {def.shortLabel}
                    </div>
                    <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                      {formatMinutes(rec.timeSpentMinutes)} logged
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    {[
                      { s: ActivityStatus.NOT_STARTED, label: '0%' },
                      { s: ActivityStatus.IN_PROGRESS, label: '50%' },
                      { s: ActivityStatus.COMPLETED, label: 'Done' },
                    ].map((opt) => (
                      <button
                        key={opt.s}
                        type="button"
                        onClick={() =>
                          onQuickUpdateActivity(
                            quickChapter.id,
                            def.key,
                            opt.s,
                            opt.s === ActivityStatus.COMPLETED ? 15 : 0
                          )
                        }
                        className={`min-h-[32px] px-2 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer ${
                          rec.status === opt.s
                            ? opt.s === ActivityStatus.COMPLETED
                              ? 'bg-[#DDF4E9] text-[#166534] border border-[#A7DFC3] dark:bg-[#A9E5C8] dark:text-[#202638] dark:border-transparent'
                              : opt.s === ActivityStatus.IN_PROGRESS
                              ? 'bg-[#FFF2C9] text-[#8A5A12] border border-[#F3DC96] dark:bg-[#F5D58B] dark:text-[#202638] dark:border-transparent'
                              : 'bg-[#6278D8] text-[#FAF9F6] dark:bg-[#9BB2FF] dark:text-[#202638]'
                            : 'bg-[var(--bg-card)] border border-[var(--border-subtle)] text-[#62667A] dark:text-[#B7C0D3] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#36435E]'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* F. Today's Targets + G. Upcoming Activities */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 flex flex-col justify-between theme-surface">
          <div>
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                  Today’s Study Targets
                </h2>
                <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5 tabular-nums">
                  {formatDisplayDate(today)} · {todayStats.subjects.join(', ') || 'No subjects scheduled'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate(NavSection.PLANNER)}
                className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline whitespace-nowrap cursor-pointer"
              >
                Open Planner
              </button>
            </div>

            <div className="grid grid-cols-4 gap-2 my-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 text-center theme-surface">
              <div>
                <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">Target</div>
                <div className="font-mono text-sm font-bold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                  {formatMinutes(todayStats.plannedMins)}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">Actual</div>
                <div className="font-mono text-sm font-bold text-[#6278D8] dark:text-[#9BB2FF] tabular-nums">
                  {formatMinutes(todayStats.actualMins)}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">Done</div>
                <div className="font-mono text-sm font-bold text-[#166534] dark:text-[#A9E5C8] tabular-nums">
                  {todayStats.completed}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">Pending</div>
                <div className="font-mono text-sm font-bold text-[#8A5A12] dark:text-[#F5D58B] tabular-nums">
                  {todayStats.pending}
                </div>
              </div>
            </div>

            {todayTargets.length === 0 ? (
              <div className="py-8 text-center text-xs text-[#62667A] dark:text-[#B7C0D3]">
                No targets planned for today yet. Add one in the Daily Study Planner.
              </div>
            ) : (
              <div className="divide-y divide-[var(--border-subtle)]">
                {todayTargets.map((tgt) => {
                  const ch = state.chapters.find((c) => c.id === tgt.chapterId);
                  const act = ACTIVITY_DEFINITIONS.find((a) => a.key === tgt.activityKey);
                  const done = tgt.status === 'completed';
                  return (
                    <div key={tgt.id} className="py-3 flex items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => onToggleTargetComplete(tgt.id)}
                        className="flex items-start gap-2.5 text-left min-w-0 flex-1 cursor-pointer"
                      >
                        <CheckCircle2
                          className={`w-5 h-5 shrink-0 mt-0.5 ${
                            done
                              ? 'text-[#166534] dark:text-[#A9E5C8]'
                              : 'text-[#7B8094] dark:text-[#94A0B8] hover:text-[#6278D8] dark:hover:text-[#9BB2FF]'
                          }`}
                        />
                        <div className="min-w-0">
                          <div
                            className={`text-sm font-semibold truncate ${
                              done
                                ? 'line-through text-[#7B8094] dark:text-[#94A0B8]'
                                : 'text-[#343746] dark:text-[#F1F3FA]'
                            }`}
                          >
                            {tgt.subjectCode} · {ch ? ch.chapterName : 'General Study'}
                          </div>
                          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                            {act?.label} · Target {formatMinutes(tgt.targetMinutes)} · Logged{' '}
                            {formatMinutes(tgt.actualMinutes)}
                          </div>
                        </div>
                      </button>

                      {!done && (
                        <button
                          type="button"
                          onClick={() => onLogTargetMinutes(tgt.id, 15)}
                          className="min-h-[34px] px-2.5 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] whitespace-nowrap shrink-0 cursor-pointer"
                        >
                          +15m
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        <div className="lg:col-span-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Upcoming & Overdue Activities
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                Revisions, upcoming exams, and incomplete study targets
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate(NavSection.REVISIONS)}
              className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline whitespace-nowrap cursor-pointer"
            >
              Revision Queue
            </button>
          </div>

          <div className="space-y-3">
            {upcomingData.overdueRevisions.map((rev) => {
              const ch = state.chapters.find((c) => c.id === rev.chapterId);
              return (
                <div
                  key={rev.id}
                  className="rounded-xl border border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9]/75 dark:bg-[#F6B99E]/15 px-3.5 py-2.5 flex items-center justify-between gap-3"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <AlertTriangle className="w-4 h-4 text-[#9A4223] dark:text-[#F6B99E] shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-[#9A4223] dark:text-[#F6B99E]">
                        Overdue Revision {rev.revisionNumber} · {rev.subjectCode}
                      </div>
                      <div className="text-xs text-[#343746] dark:text-[#F1F3FA] truncate">
                        {ch?.chapterCode} {ch?.chapterName} (Due {formatDisplayDate(rev.scheduledDate)})
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onNavigate(NavSection.REVISIONS)}
                    className="text-xs font-semibold text-[#9A4223] dark:text-[#F6B99E] hover:underline whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    Review
                  </button>
                </div>
              );
            })}

            {upcomingData.pendingRevisions.slice(0, 2).map((rev) => {
              const ch = state.chapters.find((c) => c.id === rev.chapterId);
              return (
                <div
                  key={rev.id}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[#DCEBFF]/50 dark:bg-[#303B52] px-3.5 py-2.5 flex items-center justify-between gap-3"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <Clock className="w-4 h-4 text-[#6278D8] dark:text-[#B7C7FF] shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] truncate">
                        Revision {rev.revisionNumber}: {ch?.chapterCode} {ch?.chapterName}
                      </div>
                      <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">
                        Scheduled {formatDisplayDate(rev.scheduledDate)}
                      </div>
                    </div>
                  </div>
                  <span className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] shrink-0">
                    {rev.subjectCode}
                  </span>
                </div>
              );
            })}

            {upcomingData.upcomingExams.map((ex) => (
              <div
                key={ex.id}
                className="rounded-xl border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9]/70 dark:bg-[#F5D58B]/15 px-3.5 py-2.5 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-[#8A5A12] dark:text-[#F5D58B] truncate">
                    Exam Target: {ex.examName}
                  </div>
                  <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">
                    {formatDisplayDate(ex.examDate)} · {getDaysUntil(ex.examDate, today)} days left
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate(NavSection.MOCK_TESTS)}
                  className="text-xs font-semibold text-[#8A5A12] dark:text-[#F5D58B] hover:underline whitespace-nowrap cursor-pointer"
                >
                  Mock Tests
                </button>
              </div>
            ))}

            {upcomingData.incompleteTargets.length > 0 && (
              <div className="pt-1 text-xs text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                {upcomingData.incompleteTargets.length} incomplete or missed planner targets need attention.
              </div>
            )}
          </div>
        </div>
      </section>

      {/* H. Weekly Study Summary (Recharts BarChart) */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Weekly Study Summary (Last 7 Days)
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
              Target vs actual daily study hours logged
            </p>
          </div>
          <div className="flex items-center gap-4 text-xs text-[#62667A] dark:text-[#B7C0D3]">
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm inline-block"
                style={{ backgroundColor: chartColors.mutedBar }}
              />{' '}
              Planned Hours
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm inline-block"
                style={{ backgroundColor: chartColors.primaryBar }}
              />{' '}
              Actual Hours
            </span>
          </div>
        </div>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={weeklyChartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 12, fill: chartColors.axis }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={{ fontSize: 12, fill: chartColors.axis }}
                axisLine={false}
                tickLine={false}
                unit="h"
              />
              <Tooltip
                contentStyle={{
                  borderRadius: '10px',
                  border: `1px solid ${chartColors.tooltipBorder}`,
                  backgroundColor: chartColors.tooltipBg,
                  color: chartColors.tooltipText,
                  fontSize: '12px',
                }}
              />
              <Bar dataKey="targetHours" name="Planned (hrs)" fill={chartColors.mutedBar} radius={[4, 4, 0, 0]} />
              <Bar dataKey="actualHours" name="Actual (hrs)" fill={chartColors.primaryBar} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
};
