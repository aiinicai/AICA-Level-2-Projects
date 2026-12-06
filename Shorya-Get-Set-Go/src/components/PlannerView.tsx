import React, { useEffect, useMemo, useState } from 'react';
import { Calendar, CheckCircle2, Clock, Plus, RefreshCw, Trash2, X } from 'lucide-react';
import { ActivityKey, Chapter, StudentSubject, StudyTarget } from '../types/study';
import {
  ACTIVITY_DEFINITIONS,
  addDaysISO,
  formatDisplayDate,
  formatMinutes,
  generateUUID,
  getTodayISO,
} from '../utils/scoreEngine';

interface PlannerViewProps {
  subjects: StudentSubject[];
  chapters: Chapter[];
  targets: StudyTarget[];
  onAddTarget: (target: StudyTarget) => void;
  onUpdateTarget: (targetId: string, patch: Partial<StudyTarget>) => void;
  onDeleteTarget: (targetId: string) => void;
}

export const PlannerView: React.FC<PlannerViewProps> = ({
  subjects,
  chapters,
  targets,
  onAddTarget,
  onUpdateTarget,
  onDeleteTarget,
}) => {
  const today = getTodayISO();
  const activeSubjects = useMemo(() => subjects.filter((s) => s.isActive), [subjects]);

  const [viewMode, setViewMode] = useState<'daily' | 'weekly' | 'monthly'>('daily');
  const [selectedDate, setSelectedDate] = useState<string>(today);
  const [showAddForm, setShowAddForm] = useState(false);

  // Add Target Form
  const [formDate, setFormDate] = useState(today);
  const [formSubject, setFormSubject] = useState(activeSubjects[0]?.code ?? '');
  const [formChapterId, setFormChapterId] = useState('');
  const [formActivity, setFormActivity] = useState<ActivityKey>(ActivityKey.READING);
  const [formMinutes, setFormMinutes] = useState(60);
  const [formNotes, setFormNotes] = useState('');

  useEffect(() => {
    if (activeSubjects.length > 0 && !activeSubjects.some((s) => s.code === formSubject)) {
      setFormSubject(activeSubjects[0].code);
      setFormChapterId('');
    } else if (activeSubjects.length === 0 && formSubject !== '') {
      setFormSubject('');
      setFormChapterId('');
    }
  }, [activeSubjects, formSubject]);

  // Reschedule modal
  const [rescheduleTarget, setRescheduleTarget] = useState<StudyTarget | null>(null);
  const [rescheduleDate, setRescheduleDate] = useState(addDaysISO(today, 1));

  const subjectChapters = useMemo(
    () => chapters.filter((c) => c.subjectCode === formSubject),
    [chapters, formSubject]
  );

  // Summary for selected date (default Today)
  const daySummary = useMemo(() => {
    const dayItems = targets.filter((t) => t.date === selectedDate);
    const completed = dayItems.filter((t) => t.status === 'completed').length;
    const pending = dayItems.filter((t) => t.status === 'pending' || t.status === 'rescheduled').length;
    const missed = targets.filter((t) => t.status === 'missed' || (t.date < today && t.status === 'pending')).length;
    const actualMins = dayItems.reduce((s, t) => s + t.actualMinutes, 0);
    return { dayItems, completed, pending, missed, actualMins };
  }, [targets, selectedDate, today]);

  // Weekly dates (7 days centered on selectedDate's week)
  const weekDays = useMemo(() => {
    const base = new Date(selectedDate + 'T00:00:00');
    const dayOfWeek = base.getDay(); // 0=Sun
    const mondayOffset = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
    const mondayISO = addDaysISO(selectedDate, mondayOffset);
    return Array.from({ length: 7 }, (_, i) => addDaysISO(mondayISO, i));
  }, [selectedDate]);

  // Monthly calendar days
  const monthDays = useMemo(() => {
    const [y, m] = selectedDate.split('-').map(Number);
    const first = new Date(y, m - 1, 1);
    const daysInMonth = new Date(y, m, 0).getDate();
    const startPad = (first.getDay() + 6) % 7; // Mon=0
    const cells: (string | null)[] = Array(startPad).fill(null);
    for (let d = 1; d <= daysInMonth; d++) {
      cells.push(`${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`);
    }
    return {
      monthLabel: first.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }),
      cells,
    };
  }, [selectedDate]);

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formSubject) return;
    const subObj = subjects.find((s) => s.code === formSubject);
    onAddTarget({
      id: generateUUID(),
      date: formDate,
      subjectId: subObj?.id ?? generateUUID(),
      subjectCode: formSubject,
      chapterId: formChapterId || null,
      activityKey: formActivity,
      targetMinutes: Math.max(10, formMinutes),
      actualMinutes: 0,
      status: 'pending',
      notes: formNotes.trim(),
    });
    setFormNotes('');
    setSelectedDate(formDate);
    setShowAddForm(false);
  };

  const confirmReschedule = () => {
    if (!rescheduleTarget) return;
    onUpdateTarget(rescheduleTarget.id, {
      date: rescheduleDate,
      status: 'pending',
    });
    setRescheduleTarget(null);
  };

  const missedOrOverdue = useMemo(
    () =>
      targets.filter(
        (t) => t.status === 'missed' || (t.date < today && t.status === 'pending')
      ),
    [targets, today]
  );

  const inputCls =
    'w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-xs text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
            Daily Study Planner
          </h1>
          <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
            Plan daily targets, log actual study hours, and reschedule missed sessions
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 p-1 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)]">
            {(['daily', 'weekly', 'monthly'] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setViewMode(mode)}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold capitalize cursor-pointer transition-colors ${
                  viewMode === mode
                    ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                    : 'text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
                }`}
              >
                {mode}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => {
              setFormDate(selectedDate);
              setShowAddForm(true);
            }}
            className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 flex items-center gap-1.5 cursor-pointer transition-opacity"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Study Target</span>
          </button>
        </div>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[#E8EDFF]/60 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
            Targets ({formatDisplayDate(selectedDate)})
          </div>
          <div className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums mt-1">
            {daySummary.dayItems.length}
          </div>
        </div>
        <div className="rounded-xl border border-[#A7DFC3] dark:border-[#A9E5C8]/35 bg-[#DDF4E9]/65 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Completed Tasks</div>
          <div className="font-display text-2xl font-extrabold text-[#166534] dark:text-[#A9E5C8] tabular-nums mt-1">
            {daySummary.completed}
          </div>
        </div>
        <div className="rounded-xl border border-[#F3DC96] dark:border-[#F5D58B]/35 bg-[#FFF2C9]/65 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Pending / Missed</div>
          <div className="font-display text-2xl font-extrabold text-[#8A5A12] dark:text-[#F5D58B] tabular-nums mt-1">
            {daySummary.pending} /{' '}
            <span className="text-[#9A4223] dark:text-[#F6B99E]">{daySummary.missed}</span>
          </div>
        </div>
        <div className="rounded-xl border border-[#C5DCFC] dark:border-[#9BB2FF]/35 bg-[#DCEBFF]/65 dark:bg-[var(--bg-card)] p-4 theme-surface">
          <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Actual Study Hours</div>
          <div className="font-display text-2xl font-extrabold text-[#6278D8] dark:text-[#9BB2FF] tabular-nums mt-1">
            {formatMinutes(daySummary.actualMins)}
          </div>
        </div>
      </div>

      {/* Date Control */}
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 flex flex-wrap items-center justify-between gap-3 theme-surface">
        <div className="flex items-center gap-2">
          <Calendar className="w-4 h-4 text-[#62667A] dark:text-[#B7C0D3]" />
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="min-h-[38px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1 text-xs font-mono text-[#343746] dark:text-[#F1F3FA]"
            aria-label="Select planner date"
          />
          <button
            type="button"
            onClick={() => setSelectedDate(today)}
            className="min-h-[38px] px-3 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer transition-colors"
          >
            Today
          </button>
        </div>

        <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
          Showing <strong className="text-[#343746] dark:text-[#F1F3FA] capitalize">{viewMode}</strong> schedule
        </div>
      </div>

      {/* DAILY VIEW */}
      {viewMode === 'daily' && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mb-4">
            Schedule for {formatDisplayDate(selectedDate)}
          </h2>

          {daySummary.dayItems.length === 0 ? (
            <div className="py-10 text-center space-y-2">
              <div className="text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
                No study targets on this date
              </div>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                Click "Add Study Target" to plan a subject, chapter, and activity.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {daySummary.dayItems.map((tgt) => {
                const ch = chapters.find((c) => c.id === tgt.chapterId);
                const act = ACTIVITY_DEFINITIONS.find((a) => a.key === tgt.activityKey);
                const isDone = tgt.status === 'completed';

                return (
                  <div
                    key={tgt.id}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4 theme-surface"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <button
                        type="button"
                        onClick={() =>
                          onUpdateTarget(tgt.id, {
                            status: isDone ? 'pending' : 'completed',
                            actualMinutes:
                              !isDone && tgt.actualMinutes === 0
                                ? tgt.targetMinutes
                                : tgt.actualMinutes,
                          })
                        }
                        className="mt-0.5 cursor-pointer"
                        aria-label="Toggle completed"
                      >
                        <CheckCircle2
                          className={`w-5 h-5 ${
                            isDone
                              ? 'text-[#166534] dark:text-[#A9E5C8]'
                              : 'text-[#7B8094] dark:text-[#94A0B8] hover:text-[#6278D8] dark:hover:text-[#9BB2FF]'
                          }`}
                        />
                      </button>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                          <span className="font-mono font-semibold text-[#343746] dark:text-[#F1F3FA]">
                            {tgt.subjectCode}
                          </span>
                          <span aria-hidden="true">·</span>
                          <span>{act?.label}</span>
                          <span aria-hidden="true">·</span>
                          <span className="tabular-nums">
                            Target: {formatMinutes(tgt.targetMinutes)}
                          </span>
                        </div>
                        <div
                          className={`font-display text-sm font-bold mt-0.5 ${
                            isDone
                              ? 'line-through text-[#7B8094] dark:text-[#94A0B8]'
                              : 'text-[#343746] dark:text-[#F1F3FA]'
                          }`}
                        >
                          {ch ? `${ch.chapterCode}: ${ch.chapterName}` : 'General Subject Practice'}
                        </div>
                        {tgt.notes && (
                          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                            {tgt.notes}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      <div className="flex items-center gap-1.5 bg-[var(--bg-card)] border border-[var(--border-subtle)] rounded-lg px-2.5 py-1">
                        <Clock className="w-3.5 h-3.5 text-[#7B8094] dark:text-[#94A0B8]" />
                        <span className="text-[11px] text-[#62667A] dark:text-[#B7C0D3]">
                          Actual min:
                        </span>
                        <input
                          type="number"
                          min={0}
                          value={tgt.actualMinutes}
                          onChange={(e) =>
                            onUpdateTarget(tgt.id, {
                              actualMinutes: Math.max(0, Number(e.target.value) || 0),
                            })
                          }
                          className="w-14 bg-transparent text-xs font-mono font-semibold text-[#343746] dark:text-[#F1F3FA] focus:outline-none tabular-nums"
                        />
                      </div>

                      {!isDone && (
                        <button
                          type="button"
                          onClick={() => {
                            setRescheduleTarget(tgt);
                            setRescheduleDate(addDaysISO(tgt.date, 1));
                          }}
                          className="min-h-[36px] px-3 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center gap-1 cursor-pointer"
                        >
                          <RefreshCw className="w-3 h-3" />
                          <span>Reschedule</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => onDeleteTarget(tgt.id)}
                        className="min-h-[36px] min-w-[36px] flex items-center justify-center rounded-lg text-[#7B8094] dark:text-[#94A0B8] hover:text-[#9A4223] dark:hover:text-[#F6B99E] hover:bg-[#FFE7D9] dark:hover:bg-[#F6B99E]/15 cursor-pointer"
                        aria-label="Delete target"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* WEEKLY VIEW */}
      {viewMode === 'weekly' && (
        <section className="grid grid-cols-1 md:grid-cols-7 gap-3">
          {weekDays.map((dISO) => {
            const dt = new Date(dISO + 'T00:00:00');
            const dayItems = targets.filter((t) => t.date === dISO);
            const isSel = dISO === selectedDate;
            return (
              <div
                key={dISO}
                className={`rounded-xl border p-3 flex flex-col justify-between min-h-[160px] theme-surface ${
                  isSel
                    ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#E8EDFF]/70 dark:bg-[#303B52]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-card)]'
                }`}
              >
                <div>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedDate(dISO);
                      setViewMode('daily');
                    }}
                    className="w-full text-left flex items-center justify-between pb-2 border-b border-[var(--border-subtle)] cursor-pointer"
                  >
                    <span className="text-xs font-bold text-[#343746] dark:text-[#F1F3FA]">
                      {dt.toLocaleDateString('en-IN', { weekday: 'short' })}
                    </span>
                    <span className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                      {dt.getDate()}
                    </span>
                  </button>
                  <div className="mt-2 space-y-1.5">
                    {dayItems.length === 0 ? (
                      <div className="text-[11px] text-[#7B8094] dark:text-[#94A0B8]">Free</div>
                    ) : (
                      dayItems.map((it) => (
                        <div
                          key={it.id}
                          className={`rounded-md px-2 py-1 text-[11px] border ${
                            it.status === 'completed'
                              ? 'bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 border-[#A7DFC3] dark:border-[#A9E5C8]/40 text-[#166534] dark:text-[#A9E5C8]'
                              : it.status === 'missed'
                              ? 'bg-[#FFE7D9] dark:bg-[#F6B99E]/15 border-[#F7C6AB] dark:border-[#F6B99E]/40 text-[#9A4223] dark:text-[#F6B99E]'
                              : 'bg-[var(--bg-secondary)] border-[var(--border-subtle)] text-[#343746] dark:text-[#F1F3FA]'
                          }`}
                        >
                          <div className="font-mono font-bold">{it.subjectCode}</div>
                          <div className="truncate">{formatMinutes(it.targetMinutes)}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* MONTHLY VIEW */}
      {viewMode === 'monthly' && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mb-4">
            {monthDays.monthLabel}
          </div>
          <div className="grid grid-cols-7 gap-1.5 text-center text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-2">
            {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
              <div key={d}>{d}</div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1.5">
            {monthDays.cells.map((cellDate, idx) => {
              if (!cellDate) return <div key={`pad-${idx}`} className="h-16 sm:h-20" />;
              const dayNum = Number(cellDate.split('-')[2]);
              const items = targets.filter((t) => t.date === cellDate);
              const isToday = cellDate === today;
              return (
                <button
                  key={cellDate}
                  type="button"
                  onClick={() => {
                    setSelectedDate(cellDate);
                    setViewMode('daily');
                  }}
                  className={`h-16 sm:h-20 rounded-xl border p-1.5 text-left flex flex-col justify-between transition-colors cursor-pointer ${
                    isToday
                      ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#E8EDFF]/80 dark:bg-[#303B52]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)]/50 hover:bg-[#E8EDFF]/50 dark:hover:bg-[#303B52]'
                  }`}
                >
                  <span className="text-xs font-mono font-semibold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                    {dayNum}
                  </span>
                  {items.length > 0 && (
                    <span className="text-[10px] font-medium text-[#6278D8] dark:text-[#9BB2FF] tabular-nums">
                      {items.length} task{items.length > 1 ? 's' : ''}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Missed / Incomplete Targets Queue */}
      {missedOrOverdue.length > 0 && (
        <section className="rounded-2xl border border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9]/65 dark:bg-[#F6B99E]/15 p-5 theme-surface">
          <h2 className="font-display text-sm font-bold text-[#9A4223] dark:text-[#F6B99E] mb-3">
            Missed / Past Incomplete Targets ({missedOrOverdue.length})
          </h2>
          <div className="space-y-2">
            {missedOrOverdue.map((tgt) => {
              const ch = chapters.find((c) => c.id === tgt.chapterId);
              return (
                <div
                  key={tgt.id}
                  className="rounded-xl border border-[#F7C6AB] dark:border-[#F6B99E]/35 bg-[var(--bg-card)] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="text-xs">
                    <strong className="text-[#343746] dark:text-[#F1F3FA]">
                      {tgt.subjectCode} · {ch?.chapterName ?? 'Study Target'}
                    </strong>{' '}
                    <span className="text-[#62667A] dark:text-[#B7C0D3]">
                      (Planned {formatDisplayDate(tgt.date)})
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setRescheduleTarget(tgt);
                      setRescheduleDate(today);
                    }}
                    className="min-h-[34px] px-3 py-1 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
                  >
                    Reschedule to Today / Another Day
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Add Target Modal */}
      {showAddForm && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleAddSubmit}
            className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Add Study Target
              </h3>
              <button
                type="button"
                onClick={() => setShowAddForm(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Date
                </label>
                <input
                  type="date"
                  required
                  value={formDate}
                  onChange={(e) => setFormDate(e.target.value)}
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Target Duration (min)
                </label>
                <input
                  type="number"
                  min={10}
                  step={5}
                  value={formMinutes}
                  onChange={(e) => setFormMinutes(Number(e.target.value) || 45)}
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Subject
              </label>
              <select
                value={formSubject}
                onChange={(e) => {
                  setFormSubject(e.target.value);
                  setFormChapterId('');
                }}
                className={inputCls}
              >
                {activeSubjects.length === 0 ? (
                  <option value="">Select active subjects first in My Subjects</option>
                ) : (
                  activeSubjects.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.name} ({s.code})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Chapter
              </label>
              <select
                value={formChapterId}
                onChange={(e) => setFormChapterId(e.target.value)}
                className={inputCls}
              >
                <option value="">General / Multi-chapter</option>
                {subjectChapters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.chapterCode} — {c.chapterName}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Preparation Activity
              </label>
              <select
                value={formActivity}
                onChange={(e) => setFormActivity(e.target.value as ActivityKey)}
                className={inputCls}
              >
                {ACTIVITY_DEFINITIONS.map((def) => (
                  <option key={def.key} value={def.key}>
                    {def.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Notes
              </label>
              <input
                type="text"
                placeholder="Specific exercise or topic goal..."
                value={formNotes}
                onChange={(e) => setFormNotes(e.target.value)}
                className={inputCls}
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAddForm(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!formSubject}
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold disabled:opacity-40 cursor-pointer"
              >
                Save Target
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-sm rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface">
            <h3 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Reschedule Study Target
            </h3>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              Choose a new date for {rescheduleTarget.subjectCode} (
              {formatMinutes(rescheduleTarget.targetMinutes)}).
            </p>
            <input
              type="date"
              value={rescheduleDate}
              onChange={(e) => setRescheduleDate(e.target.value)}
              className={`${inputCls} font-mono`}
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="min-h-[38px] px-4 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmReschedule}
                className="min-h-[38px] px-4 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
              >
                Confirm Date
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
