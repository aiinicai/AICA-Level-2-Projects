import React, { useMemo, useState } from 'react';
import { AlertTriangle, CalendarCheck2, CalendarPlus, CheckCircle2, Clock } from 'lucide-react';
import {
  ActivityKey,
  ActivityStatus,
  Chapter,
  RevisionEntry,
  RevisionIntervals,
  StudentSubject,
} from '../types/study';
import { formatDisplayDate, getTodayISO } from '../utils/scoreEngine';

interface RevisionsViewProps {
  subjects: StudentSubject[];
  chapters: Chapter[];
  revisions: RevisionEntry[];
  intervals: RevisionIntervals;
  onScheduleRevisionsForChapter: (chapterId: string) => void;
  onCompleteRevision: (revisionId: string) => void;
  onRescheduleRevision: (revisionId: string, newDate: string) => void;
}

export const RevisionsView: React.FC<RevisionsViewProps> = ({
  subjects,
  chapters,
  revisions,
  intervals,
  onScheduleRevisionsForChapter,
  onCompleteRevision,
  onRescheduleRevision,
}) => {
  const today = getTodayISO();
  const [filterTab, setFilterTab] = useState<'all' | 'overdue' | 'today' | 'upcoming' | 'completed'>('all');

  const activeSubjectCodes = useMemo(
    () => new Set(subjects.filter((s) => s.isActive).map((s) => s.code)),
    [subjects]
  );

  // Chapters with Reading Completed that do not yet have scheduled revisions
  const chaptersReadyForScheduling = useMemo(() => {
    const scheduledSet = new Set(revisions.map((r) => r.chapterId));
    return chapters.filter(
      (c) =>
        activeSubjectCodes.has(c.subjectCode) &&
        c.progress[ActivityKey.READING]?.status === ActivityStatus.COMPLETED &&
        !scheduledSet.has(c.id)
    );
  }, [chapters, revisions, activeSubjectCodes]);

  const categorized = useMemo(() => {
    const overdue = revisions.filter((r) => r.status === 'pending' && r.scheduledDate < today);
    const dueToday = revisions.filter((r) => r.status === 'pending' && r.scheduledDate === today);
    const upcoming = revisions.filter((r) => r.status === 'pending' && r.scheduledDate > today);
    const completed = revisions.filter((r) => r.status === 'completed');
    return { overdue, dueToday, upcoming, completed };
  }, [revisions, today]);

  const visibleList = useMemo(() => {
    if (filterTab === 'overdue') return categorized.overdue;
    if (filterTab === 'today') return categorized.dueToday;
    if (filterTab === 'upcoming') return categorized.upcoming;
    if (filterTab === 'completed') return categorized.completed;
    return [
      ...categorized.overdue,
      ...categorized.dueToday,
      ...categorized.upcoming,
      ...categorized.completed,
    ];
  }, [filterTab, categorized]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
            Revision Schedule
          </h1>
          <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
            Spaced intervals: Revision 1 (+{intervals.revision1Days}d) · Revision 2 (+
            {intervals.revision2Days}d) · Revision 3 (+{intervals.revision3Days}d) after reading
          </p>
        </div>
      </div>

      {/* Summary Counts */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl border border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9]/75 dark:bg-[#F6B99E]/15 p-4 theme-surface">
          <div className="text-xs font-medium text-[#9A4223] dark:text-[#F6B99E]">
            Overdue Revisions
          </div>
          <div className="font-display text-2xl font-extrabold text-[#9A4223] dark:text-[#F6B99E] tabular-nums mt-1">
            {categorized.overdue.length}
          </div>
        </div>
        <div className="rounded-xl border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9]/75 dark:bg-[#F5D58B]/15 p-4 theme-surface">
          <div className="text-xs font-medium text-[#8A5A12] dark:text-[#F5D58B]">
            Today’s Revisions
          </div>
          <div className="font-display text-2xl font-extrabold text-[#8A5A12] dark:text-[#F5D58B] tabular-nums mt-1">
            {categorized.dueToday.length}
          </div>
        </div>
        <div className="rounded-xl border border-[#C5DCFC] dark:border-[#B7C7FF]/40 bg-[#DCEBFF]/75 dark:bg-[#303B52] p-4 theme-surface">
          <div className="text-xs font-medium text-[#3656B3] dark:text-[#B7C7FF]">
            Upcoming Revisions
          </div>
          <div className="font-display text-2xl font-extrabold text-[#3656B3] dark:text-[#B7C7FF] tabular-nums mt-1">
            {categorized.upcoming.length}
          </div>
        </div>
        <div className="rounded-xl border border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9]/75 dark:bg-[#A9E5C8]/15 p-4 theme-surface">
          <div className="text-xs font-medium text-[#166534] dark:text-[#A9E5C8]">
            Completed Revisions
          </div>
          <div className="font-display text-2xl font-extrabold text-[#166534] dark:text-[#A9E5C8] tabular-nums mt-1">
            {categorized.completed.length}
          </div>
        </div>
      </div>

      {/* Chapters with Reading Completed ready to schedule */}
      {chaptersReadyForScheduling.length > 0 && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 theme-surface">
          <h2 className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA] mb-2">
            Reading Completed — Schedule 3-Stage Revisions
          </h2>
          <div className="flex flex-wrap gap-2.5">
            {chaptersReadyForScheduling.map((ch) => (
              <button
                key={ch.id}
                type="button"
                onClick={() => onScheduleRevisionsForChapter(ch.id)}
                className="min-h-[38px] px-3.5 py-2 rounded-xl border border-[#C5DCFC] dark:border-[#9BB2FF]/40 bg-[#DCEBFF]/70 dark:bg-[#303B52] text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:opacity-90 flex items-center gap-2 cursor-pointer"
              >
                <CalendarPlus className="w-3.5 h-3.5" />
                <span>
                  {ch.chapterCode}: {ch.chapterName}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-1 p-1 rounded-xl bg-[var(--bg-secondary)] border border-[var(--border-subtle)] w-fit theme-surface">
        {[
          { id: 'all', label: `All (${revisions.length})` },
          { id: 'overdue', label: `Overdue (${categorized.overdue.length})` },
          { id: 'today', label: `Today (${categorized.dueToday.length})` },
          { id: 'upcoming', label: `Upcoming (${categorized.upcoming.length})` },
          { id: 'completed', label: `Completed (${categorized.completed.length})` },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilterTab(tab.id as typeof filterTab)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-colors ${
              filterTab === tab.id
                ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                : 'text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Revisions List */}
      <div className="space-y-3">
        {visibleList.length === 0 ? (
          <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-10 text-center text-sm text-[#62667A] dark:text-[#B7C0D3] theme-surface">
            No revisions in this category.
          </div>
        ) : (
          visibleList.map((rev) => {
            const ch = chapters.find((c) => c.id === rev.chapterId);
            const isOverdue = rev.status === 'pending' && rev.scheduledDate < today;
            const isToday = rev.status === 'pending' && rev.scheduledDate === today;
            const isDone = rev.status === 'completed';

            const cardClass = isOverdue
              ? 'border-[#F7C6AB] dark:border-[#F6B99E]/45 bg-[#FFE7D9]/70 dark:bg-[#F6B99E]/15'
              : isToday
              ? 'border-[#F3DC96] dark:border-[#F5D58B]/45 bg-[#FFF2C9]/70 dark:bg-[#F5D58B]/15'
              : isDone
              ? 'border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9]/60 dark:bg-[#A9E5C8]/15'
              : 'border-[var(--border-subtle)] bg-[var(--bg-card)]';

            return (
              <div
                key={rev.id}
                className={`rounded-2xl border p-4 sm:px-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 theme-surface ${cardClass}`}
              >
                <div className="flex items-start gap-3 min-w-0">
                  {isOverdue ? (
                    <AlertTriangle className="w-5 h-5 text-[#9A4223] dark:text-[#F6B99E] shrink-0 mt-0.5" />
                  ) : isDone ? (
                    <CheckCircle2 className="w-5 h-5 text-[#166534] dark:text-[#A9E5C8] shrink-0 mt-0.5" />
                  ) : isToday ? (
                    <Clock className="w-5 h-5 text-[#8A5A12] dark:text-[#F5D58B] shrink-0 mt-0.5" />
                  ) : (
                    <CalendarCheck2 className="w-5 h-5 text-[#6278D8] dark:text-[#9BB2FF] shrink-0 mt-0.5" />
                  )}

                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-mono font-bold text-[#343746] dark:text-[#F1F3FA]">
                        {ch?.chapterCode ?? rev.subjectCode}
                      </span>
                      <span className="text-[#7B8094] dark:text-[#94A0B8]" aria-hidden="true">·</span>
                      <span className="font-semibold text-[#343746] dark:text-[#F1F3FA]">
                        Revision {rev.revisionNumber}
                      </span>
                      <span className="text-[#7B8094] dark:text-[#94A0B8]" aria-hidden="true">·</span>
                      {isOverdue ? (
                        <span className="font-bold text-[#9A4223] dark:text-[#F6B99E]">
                          Overdue (Due {formatDisplayDate(rev.scheduledDate)})
                        </span>
                      ) : isToday ? (
                        <span className="font-bold text-[#8A5A12] dark:text-[#F5D58B]">
                          Due Today
                        </span>
                      ) : isDone ? (
                        <span className="font-semibold text-[#166534] dark:text-[#A9E5C8]">
                          Completed {formatDisplayDate(rev.completedDate)}
                        </span>
                      ) : (
                        <span className="text-[#62667A] dark:text-[#B7C0D3]">
                          Due {formatDisplayDate(rev.scheduledDate)}
                        </span>
                      )}
                    </div>

                    <div className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA] mt-0.5">
                      {ch?.chapterName ?? 'Chapter'}
                    </div>
                    {rev.notes && (
                      <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">{rev.notes}</p>
                    )}
                  </div>
                </div>

                {!isDone && (
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <input
                      type="date"
                      value={rev.scheduledDate}
                      onChange={(e) => onRescheduleRevision(rev.id, e.target.value)}
                      aria-label="Reschedule revision date"
                      className="min-h-[36px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs font-mono text-[#343746] dark:text-[#F1F3FA]"
                    />
                    <button
                      type="button"
                      onClick={() => onCompleteRevision(rev.id)}
                      className="min-h-[36px] px-3.5 py-1.5 rounded-lg bg-[#DDF4E9] dark:bg-[#A9E5C8] border border-[#A7DFC3] dark:border-transparent text-[#166534] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer whitespace-nowrap"
                    >
                      Mark Completed
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
