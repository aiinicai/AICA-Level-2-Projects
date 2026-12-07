import React, { useEffect, useMemo, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Chapter, MockTestRecord, StudentSubject } from '../types/study';
import { formatDisplayDate, formatMinutes, generateUUID, getTodayISO } from '../utils/scoreEngine';
import { getThemeChartColors, ResolvedTheme } from '../utils/theme';

interface MockTestsViewProps {
  subjects: StudentSubject[];
  chapters: Chapter[];
  mockTests: MockTestRecord[];
  resolvedTheme: ResolvedTheme;
  onAddMockTest: (record: MockTestRecord) => void;
  onDeleteMockTest: (id: string) => void;
}

export const MockTestsView: React.FC<MockTestsViewProps> = ({
  subjects,
  chapters,
  mockTests,
  resolvedTheme,
  onAddMockTest,
  onDeleteMockTest,
}) => {
  const chartColors = useMemo(() => getThemeChartColors(resolvedTheme), [resolvedTheme]);
  const activeSubjects = useMemo(() => subjects.filter((s) => s.isActive), [subjects]);
  const [subjectFilter, setSubjectFilter] = useState<string>('ALL');
  const [showAddModal, setShowAddModal] = useState(false);

  // Form states
  const [formSubject, setFormSubject] = useState(activeSubjects[0]?.code ?? '');
  const [formChapterId, setFormChapterId] = useState('');
  const [formTitle, setFormTitle] = useState('');
  const [formDate, setFormDate] = useState(getTodayISO());
  const [formMaxMarks, setFormMaxMarks] = useState(30);
  const [formObtained, setFormObtained] = useState(24);
  const [formTimeMins, setFormTimeMins] = useState(45);
  const [formMistakes, setFormMistakes] = useState('');
  const [formWeakTopics, setFormWeakTopics] = useState('');
  const [formFollowUp, setFormFollowUp] = useState(false);

  useEffect(() => {
    if (activeSubjects.length > 0 && !activeSubjects.some((s) => s.code === formSubject)) {
      setFormSubject(activeSubjects[0].code);
      setFormChapterId('');
    } else if (activeSubjects.length === 0 && formSubject !== '') {
      setFormSubject('');
      setFormChapterId('');
    }
  }, [activeSubjects, formSubject]);

  const filteredTests = useMemo(() => {
    return mockTests
      .filter((m) => subjectFilter === 'ALL' || m.subjectCode === subjectFilter)
      .sort((a, b) => a.testDate.localeCompare(b.testDate));
  }, [mockTests, subjectFilter]);

  const trendData = useMemo(() => {
    return filteredTests.map((m) => ({
      date: formatDisplayDate(m.testDate),
      title: m.testTitle,
      percentage: Math.round((m.marksObtained / m.maxMarks) * 100),
      subject: m.subjectCode,
    }));
  }, [filteredTests]);

  const subjectAverages = useMemo(() => {
    return activeSubjects.map((sub) => {
      const tests = mockTests.filter((m) => m.subjectCode === sub.code);
      const avg =
        tests.length > 0
          ? Math.round(
              tests.reduce((acc, t) => acc + (t.marksObtained / t.maxMarks) * 100, 0) / tests.length
            )
          : null;
      return { ...sub, count: tests.length, avg };
    });
  }, [activeSubjects, mockTests]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formTitle.trim() || formMaxMarks <= 0 || !formSubject) return;
    const subObj = subjects.find((s) => s.code === formSubject);
    onAddMockTest({
      id: generateUUID(),
      subjectId: subObj?.id ?? generateUUID(),
      subjectCode: formSubject,
      chapterId: formChapterId || null,
      testTitle: formTitle.trim(),
      testDate: formDate,
      maxMarks: formMaxMarks,
      marksObtained: Math.min(formMaxMarks, Math.max(0, formObtained)),
      timeTakenMinutes: Math.max(1, formTimeMins),
      mistakes: formMistakes.trim(),
      weakTopics: formWeakTopics
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
      followUpRevisionRequired: formFollowUp,
    });
    setFormTitle('');
    setFormMistakes('');
    setFormWeakTopics('');
    setFormFollowUp(false);
    setShowAddModal(false);
  };

  const inputCls =
    'w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-xs text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
            Mock Test Tracker
          </h1>
          <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
            Capture marks, mistakes, weak topics, and monitor score improvement over time
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowAddModal(true)}
          className="min-h-[42px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 flex items-center gap-1.5 cursor-pointer self-start sm:self-auto"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Log Mock Test</span>
        </button>
      </div>

      {/* Subject-wise Performance Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {subjectAverages.map((sub) => (
          <button
            key={sub.code}
            type="button"
            onClick={() => setSubjectFilter(subjectFilter === sub.code ? 'ALL' : sub.code)}
            className={`text-left rounded-xl border p-4 transition-colors cursor-pointer theme-surface ${
              subjectFilter === sub.code
                ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#E8EDFF]/75 dark:bg-[#303B52]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-card)] hover:bg-[#E8EDFF]/40 dark:hover:bg-[#303B52]/70'
            }`}
          >
            <div className="text-xs font-mono font-semibold text-[#62667A] dark:text-[#B7C0D3]">
              {sub.code}
            </div>
            <div className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA] truncate mt-0.5">
              {sub.name}
            </div>
            <div className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums mt-2">
              {sub.avg !== null ? `${sub.avg}%` : '—'}
            </div>
            <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
              {sub.count} test{sub.count === 1 ? '' : 's'}
            </div>
          </button>
        ))}
      </div>

      {/* Marks Improvement Chart */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Marks Improvement Over Time
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              {subjectFilter === 'ALL' ? 'All subjects' : `Filtered by ${subjectFilter}`}
            </p>
          </div>
          {subjectFilter !== 'ALL' && (
            <button
              type="button"
              onClick={() => setSubjectFilter('ALL')}
              className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline cursor-pointer"
            >
              Show All Subjects
            </button>
          )}
        </div>

        {trendData.length === 0 ? (
          <div className="h-48 flex items-center justify-center text-xs text-[#62667A] dark:text-[#B7C0D3]">
            No mock test records for this filter yet.
          </div>
        ) : (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={chartColors.areaFill} stopOpacity={0.26} />
                    <stop offset="95%" stopColor={chartColors.areaFill} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: chartColors.axis }} axisLine={false} />
                <Tooltip
                  contentStyle={{
                    borderRadius: '10px',
                    border: `1px solid ${chartColors.tooltipBorder}`,
                    backgroundColor: chartColors.tooltipBg,
                    color: chartColors.tooltipText,
                    fontSize: '12px',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="percentage"
                  name="Score (%)"
                  stroke={chartColors.areaStroke}
                  strokeWidth={2.5}
                  fill="url(#scoreGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Mock Test Records List */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] overflow-hidden theme-surface">
        <div className="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
            Test History ({filteredTests.length})
          </h2>
        </div>

        {filteredTests.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#62667A] dark:text-[#B7C0D3]">
            No tests logged yet.
          </div>
        ) : (
          <div className="divide-y divide-[var(--border-subtle)]">
            {[...filteredTests].reverse().map((mt) => {
              const ch = chapters.find((c) => c.id === mt.chapterId);
              const pct = Math.round((mt.marksObtained / mt.maxMarks) * 100);
              return (
                <div
                  key={mt.id}
                  className="p-4 sm:px-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                      <span className="font-mono font-bold text-[#343746] dark:text-[#F1F3FA]">
                        {mt.subjectCode}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="tabular-nums">{formatDisplayDate(mt.testDate)}</span>
                      <span aria-hidden="true">·</span>
                      <span className="tabular-nums">{formatMinutes(mt.timeTakenMinutes)}</span>
                      {ch && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span>
                            {ch.chapterCode} {ch.chapterName}
                          </span>
                        </>
                      )}
                    </div>
                    <div className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA]">
                      {mt.testTitle}
                    </div>
                    {mt.mistakes && (
                      <div className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                        <strong>Mistakes:</strong> {mt.mistakes}
                      </div>
                    )}
                    {mt.weakTopics.length > 0 && (
                      <div className="text-xs text-[#8A5A12] dark:text-[#F5D58B]">
                        <strong>Weak Topics:</strong> {mt.weakTopics.join(' · ')}
                        {mt.followUpRevisionRequired ? ' · Follow-up revision required' : ''}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-4 shrink-0">
                    <div className="text-right">
                      <div className="font-display text-xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                        {pct}%
                      </div>
                      <div className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                        {mt.marksObtained} / {mt.maxMarks}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onDeleteMockTest(mt.id)}
                      className="p-2 rounded-lg text-[#7B8094] dark:text-[#94A0B8] hover:text-[#9A4223] dark:hover:text-[#F6B99E] hover:bg-[#FFE7D9] dark:hover:bg-[#F6B99E]/15 cursor-pointer"
                      aria-label="Delete mock test"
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

      {/* Log Mock Test Modal */}
      {showAddModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4 overflow-y-auto"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleSubmit}
            className="w-full max-w-lg rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl my-auto theme-surface"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Log Mock Test
              </h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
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
                    <option value="">Select subjects first</option>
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
                  Test Date
                </label>
                <input
                  type="date"
                  required
                  value={formDate}
                  onChange={(e) => setFormDate(e.target.value)}
                  className={`${inputCls} font-mono`}
                />
              </div>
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
                <option value="">Full Subject / Multi-Chapter</option>
                {chapters
                  .filter((c) => c.subjectCode === formSubject)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.chapterCode} — {c.chapterName}
                    </option>
                  ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Test Title
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Laws of Motion Timed Quiz"
                value={formTitle}
                onChange={(e) => setFormTitle(e.target.value)}
                className={`${inputCls} text-sm`}
              />
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Marks Obtained
                </label>
                <input
                  type="number"
                  min={0}
                  step="0.5"
                  value={formObtained}
                  onChange={(e) => setFormObtained(Number(e.target.value) || 0)}
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Max Marks
                </label>
                <input
                  type="number"
                  min={1}
                  value={formMaxMarks}
                  onChange={(e) => setFormMaxMarks(Number(e.target.value) || 1)}
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Time (min)
                </label>
                <input
                  type="number"
                  min={1}
                  value={formTimeMins}
                  onChange={(e) => setFormTimeMins(Number(e.target.value) || 1)}
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Mistakes Observed
              </label>
              <input
                type="text"
                placeholder="Calculation errors, skipped units, conceptual gaps..."
                value={formMistakes}
                onChange={(e) => setFormMistakes(e.target.value)}
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Weak Topics (comma separated)
              </label>
              <input
                type="text"
                placeholder="e.g. Friction on incline, Impulse graphs"
                value={formWeakTopics}
                onChange={(e) => setFormWeakTopics(e.target.value)}
                className={inputCls}
              />
            </div>

            <label className="flex items-center gap-2 text-xs font-medium text-[#62667A] dark:text-[#B7C0D3] cursor-pointer">
              <input
                type="checkbox"
                checked={formFollowUp}
                onChange={(e) => setFormFollowUp(e.target.checked)}
                className="h-4 w-4 rounded border-[var(--border-strong)] accent-[#6278D8] dark:accent-[#9BB2FF]"
              />
              <span>Flag chapter for follow-up revision</span>
            </label>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!formSubject}
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold disabled:opacity-40 cursor-pointer"
              >
                Save Test Record
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
