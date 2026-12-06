import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CloudUpload,
  Database,
  FileSpreadsheet,
  FileText,
  Monitor,
  Moon,
  Palette,
  RotateCcw,
  Sliders,
  Sparkles,
  Sun,
} from 'lucide-react';
import {
  ActivityKey,
  ActivityWeights,
  AppWorkspaceState,
  RevisionIntervals,
  ThemePreference,
} from '../types/study';
import { ACTIVITY_DEFINITIONS, DEFAULT_ACTIVITY_WEIGHTS } from '../utils/scoreEngine';
import { exportProgressToExcel, exportProgressToPDF } from '../utils/exportReports';
import { getPersistenceStatus } from '../services/studyRepository';
import { ResolvedTheme } from '../utils/theme';

interface SettingsViewProps {
  state: AppWorkspaceState;
  resolvedTheme: ResolvedTheme;
  onUpdateProfile: (patch: Partial<AppWorkspaceState['profile']>) => void;
  onUpdateTheme: (theme: ThemePreference) => void;
  onUpdateWeights: (weights: ActivityWeights) => void;
  onUpdateRevisionIntervals: (intervals: RevisionIntervals) => void;
  onOpenSubjectWizard: () => void;
  onLoadDemoData: () => void;
  onClearToClean: () => void;
  onSyncNow: () => Promise<{ ok: boolean; message: string }>;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  state,
  resolvedTheme,
  onUpdateProfile,
  onUpdateTheme,
  onUpdateWeights,
  onUpdateRevisionIntervals,
  onOpenSubjectWizard,
  onLoadDemoData,
  onClearToClean,
  onSyncNow,
}) => {
  const { profile } = state;
  const persistence = getPersistenceStatus();

  const [name, setName] = useState(profile.name);
  const [className, setClassName] = useState(profile.className);
  const [board, setBoard] = useState(profile.board);
  const [session, setSession] = useState(profile.academicSession);
  const [school, setSchool] = useState(profile.schoolName);
  const [examName, setExamName] = useState(profile.primaryExamName);
  const [examDate, setExamDate] = useState(profile.primaryExamDate);
  const [dailyHours, setDailyHours] = useState(profile.dailyTargetHours);
  const [notifications, setNotifications] = useState(profile.notificationsEnabled);

  const [weights, setWeights] = useState<ActivityWeights>({ ...profile.activityWeights });
  const [revIntervals, setRevIntervals] = useState<RevisionIntervals>({ ...profile.revisionIntervals });
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<'demo' | 'clean' | null>(null);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    setName(profile.name);
    setClassName(profile.className);
    setBoard(profile.board);
    setSession(profile.academicSession);
    setSchool(profile.schoolName);
    setExamName(profile.primaryExamName);
    setExamDate(profile.primaryExamDate);
    setDailyHours(profile.dailyTargetHours);
    setNotifications(profile.notificationsEnabled);
    setWeights({ ...profile.activityWeights });
    setRevIntervals({ ...profile.revisionIntervals });
  }, [profile]);

  const hasExistingStudentData =
    state.chapters.length > 0 ||
    state.subjects.some((s) => s.isActive) ||
    state.studyTargets.length > 0 ||
    state.mockTests.length > 0;

  const totalWeight = ACTIVITY_DEFINITIONS.reduce(
    (sum, def) => sum + (Number(weights[def.key]) || 0),
    0
  );

  const showToast = (msg: string) => {
    setSavedNotice(msg);
    setTimeout(() => setSavedNotice(null), 4000);
  };

  const handleSaveProfile = (e: React.FormEvent) => {
    e.preventDefault();
    onUpdateProfile({
      name: name.trim() || 'Shorya',
      className: className.trim() || 'Class 11',
      board: board.trim() || 'CBSE',
      academicSession: session.trim() || '2026-27',
      schoolName: school.trim(),
      primaryExamName: examName.trim() || 'CBSE Class 11 Annual Examination',
      primaryExamDate: examDate,
      dailyTargetHours: Math.max(1, Number(dailyHours) || 5),
      notificationsEnabled: notifications,
    });
    showToast('Profile, session, and study targets saved.');
  };

  const handleSaveWeights = () => {
    if (totalWeight !== 100) return;
    onUpdateWeights(weights);
    showToast('Activity weightages updated.');
  };

  const handleSaveIntervals = () => {
    onUpdateRevisionIntervals({
      revision1Days: Math.max(1, revIntervals.revision1Days),
      revision2Days: Math.max(2, revIntervals.revision2Days),
      revision3Days: Math.max(3, revIntervals.revision3Days),
    });
    showToast('Spaced revision intervals updated.');
  };

  const handleManualSync = async () => {
    setSyncing(true);
    const res = await onSyncNow();
    setSyncing(false);
    showToast(res.message);
  };

  const themeOptions: {
    id: ThemePreference;
    title: string;
    subtitle: string;
    icon: React.ComponentType<{ className?: string }>;
    swatches: string[];
  }[] = [
    {
      id: 'light',
      title: 'Light Mode',
      subtitle: 'Pastel Matte daytime palette (#FAF9F6)',
      icon: Sun,
      swatches: ['#FAF9F6', '#E8EDFF', '#DCEBFF', '#FFE7D9', '#DDF4E9', '#FFF2C9'],
    },
    {
      id: 'dark',
      title: 'Dark Mode (Night Mode)',
      subtitle: 'Low-glare night study theme (#202638)',
      icon: Moon,
      swatches: ['#202638', '#29344B', '#303B52', '#9BB2FF', '#F6B99E', '#A9E5C8'],
    },
    {
      id: 'system',
      title: 'System Default',
      subtitle: `Follows device setting (Currently ${resolvedTheme === 'dark' ? 'Dark' : 'Light'})`,
      icon: Monitor,
      swatches: ['#FAF9F6', '#6278D8', '#202638', '#9BB2FF'],
    },
  ];

  const inputCls =
    'w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-sm text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF] theme-surface';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
          Profile, Settings & Reports
        </h1>
        <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
          Configure appearance theme, student profile, exam schedule, scoring weights, revision intervals, and export reports
        </p>
      </div>

      {savedNotice && (
        <div className="rounded-xl border border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 px-4 py-3 text-xs font-semibold text-[#166534] dark:text-[#A9E5C8] flex items-center gap-2 theme-surface">
          <Check className="w-4 h-4 shrink-0" />
          <span>{savedNotice}</span>
        </div>
      )}

      {/* Theme & Appearance Section */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 space-y-4 theme-surface">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-start gap-3">
            <div className="h-9 w-9 rounded-lg bg-[#E8EDFF] dark:bg-[#303B52] text-[#6278D8] dark:text-[#9BB2FF] flex items-center justify-center shrink-0">
              <Palette className="w-4 h-4" />
            </div>
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Theme & Study Appearance
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                Saved automatically across refreshes and synced across devices when signed in
              </p>
            </div>
          </div>
          <span className="text-xs font-mono font-semibold text-[#6278D8] dark:text-[#9BB2FF] self-start sm:self-center">
            Active: {resolvedTheme === 'dark' ? 'Night Mode' : 'Pastel Light'}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {themeOptions.map((opt) => {
            const Icon = opt.icon;
            const selected = profile.themePreference === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  onUpdateTheme(opt.id);
                  showToast(`Theme set to ${opt.title}.`);
                }}
                aria-pressed={selected}
                className={`text-left rounded-xl border p-4 transition-all cursor-pointer flex flex-col justify-between gap-3 ${
                  selected
                    ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#E8EDFF]/70 dark:bg-[#303B52] ring-1 ring-[#6278D8] dark:ring-[#9BB2FF]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:border-[var(--border-strong)]'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Icon
                      className={`w-4 h-4 shrink-0 ${
                        selected
                          ? 'text-[#6278D8] dark:text-[#9BB2FF]'
                          : 'text-[#62667A] dark:text-[#B7C0D3]'
                      }`}
                    />
                    <span className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA]">
                      {opt.title}
                    </span>
                  </div>
                  {selected && (
                    <span className="h-5 w-5 rounded-full bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] flex items-center justify-center shrink-0">
                      <Check className="w-3 h-3" />
                    </span>
                  )}
                </div>

                <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">{opt.subtitle}</p>

                <div className="flex items-center gap-1.5 pt-1">
                  {opt.swatches.map((hex) => (
                    <span
                      key={hex}
                      className="h-4 w-4 rounded-full border border-[var(--border-strong)]"
                      style={{ backgroundColor: hex }}
                      title={hex}
                      aria-hidden="true"
                    />
                  ))}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Reporting Section */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
          Download Progress Reports
        </h2>
        <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5 mb-4">
          Includes overall progress, subject-wise, chapter-wise, activity-wise completion, revision pending list, mock test performance, and study hours.
        </p>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => exportProgressToExcel(state)}
            className="min-h-[42px] px-4 py-2 rounded-xl bg-[#DDF4E9] dark:bg-[#A9E5C8] text-[#166534] dark:text-[#202638] border border-[#A7DFC3] dark:border-transparent text-xs font-semibold hover:opacity-90 flex items-center gap-2 cursor-pointer transition-opacity"
          >
            <FileSpreadsheet className="w-4 h-4" />
            <span>Download Excel Workbook (.xlsx)</span>
          </button>
          <button
            type="button"
            onClick={() => exportProgressToPDF(state)}
            className="min-h-[42px] px-4 py-2 rounded-xl bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 flex items-center gap-2 cursor-pointer transition-opacity"
          >
            <FileText className="w-4 h-4" />
            <span>Download PDF Report (.pdf)</span>
          </button>
        </div>
      </section>

      {/* Student Profile & Examination Schedule */}
      <form
        onSubmit={handleSaveProfile}
        className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 space-y-5 theme-surface"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 shrink-0 rounded-xl overflow-hidden border border-[var(--border-subtle)] bg-white dark:bg-[#303B52]">
              <img
                src={profile.avatarUrl}
                alt={profile.name}
                referrerPolicy="no-referrer"
                className="w-full h-full object-contain"
              />
            </div>
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Student Profile & Examination Target
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                Selected active subjects:{' '}
                {state.subjects
                  .filter((s) => s.isActive)
                  .map((s) => s.code)
                  .join(', ') || 'None selected yet'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenSubjectWizard}
            className="min-h-[38px] px-3.5 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF] dark:hover:bg-[#36435E] flex items-center gap-1.5 self-start cursor-pointer transition-colors"
          >
            <Sliders className="w-3.5 h-3.5" />
            <span>Manage Subjects</span>
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Student Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Class
            </label>
            <input
              type="text"
              value={className}
              onChange={(e) => setClassName(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Board
            </label>
            <input
              type="text"
              value={board}
              onChange={(e) => setBoard(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Academic Session
            </label>
            <input
              type="text"
              value={session}
              onChange={(e) => setSession(e.target.value)}
              className={`${inputCls} font-mono`}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              School Name (Optional)
            </label>
            <input
              type="text"
              value={school}
              onChange={(e) => setSchool(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Daily Study Target (Hours)
            </label>
            <input
              type="number"
              min={1}
              max={16}
              step={0.5}
              value={dailyHours}
              onChange={(e) => setDailyHours(Number(e.target.value) || 5)}
              className={`${inputCls} font-mono`}
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Primary Examination Name
            </label>
            <input
              type="text"
              value={examName}
              onChange={(e) => setExamName(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
              Primary Examination Date
            </label>
            <input
              type="date"
              value={examDate}
              onChange={(e) => setExamDate(e.target.value)}
              className={`${inputCls} font-mono`}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <label className="flex items-center gap-2 text-xs font-medium text-[#62667A] dark:text-[#B7C0D3] cursor-pointer">
            <input
              type="checkbox"
              checked={notifications}
              onChange={(e) => setNotifications(e.target.checked)}
              className="h-4 w-4 rounded border-[var(--border-strong)] accent-[#6278D8] dark:accent-[#9BB2FF]"
            />
            <span>Enable in-app revision & overdue study reminders</span>
          </label>
          <button
            type="submit"
            className="min-h-[40px] px-5 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer transition-opacity"
          >
            Save Profile & Exam Settings
          </button>
        </div>
      </form>

      {/* Activity Weightage & Revision Intervals */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 space-y-4 theme-surface">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Preparation Score Weightage
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
                Must sum to 100% across all 9 activities
              </p>
            </div>
            <button
              type="button"
              onClick={() => setWeights({ ...DEFAULT_ACTIVITY_WEIGHTS })}
              className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline cursor-pointer"
            >
              Reset Default
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {ACTIVITY_DEFINITIONS.map((def) => (
              <div
                key={def.key}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5 theme-surface"
              >
                <label className="block text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] truncate mb-1">
                  {def.shortLabel}
                </label>
                <div className="flex items-center gap-1">
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={weights[def.key]}
                    onChange={(e) =>
                      setWeights((prev) => ({
                        ...prev,
                        [def.key as ActivityKey]: Math.max(0, Number(e.target.value) || 0),
                      }))
                    }
                    className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2 py-1 text-xs font-mono tabular-nums"
                  />
                  <span className="text-xs text-[#62667A] dark:text-[#B7C0D3]">%</span>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2">
            <span
              className={`text-xs font-mono font-bold tabular-nums ${
                totalWeight === 100
                  ? 'text-[#166534] dark:text-[#A9E5C8]'
                  : 'text-[#9A4223] dark:text-[#F6B99E]'
              }`}
            >
              Total: {totalWeight}% {totalWeight !== 100 && '(Must equal 100%)'}
            </span>
            <button
              type="button"
              disabled={totalWeight !== 100}
              onClick={handleSaveWeights}
              className="min-h-[38px] px-4 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold disabled:opacity-40 cursor-pointer"
            >
              Update Weightage
            </button>
          </div>
        </section>

        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 space-y-4 theme-surface">
          <div>
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              Spaced Revision Intervals
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              Days after Reading completion to schedule Revisions 1, 2, and 3
            </p>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Revision 1 (days)
              </label>
              <input
                type="number"
                min={1}
                value={revIntervals.revision1Days}
                onChange={(e) =>
                  setRevIntervals((p) => ({ ...p, revision1Days: Number(e.target.value) || 1 }))
                }
                className={`${inputCls} font-mono tabular-nums`}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Revision 2 (days)
              </label>
              <input
                type="number"
                min={2}
                value={revIntervals.revision2Days}
                onChange={(e) =>
                  setRevIntervals((p) => ({ ...p, revision2Days: Number(e.target.value) || 7 }))
                }
                className={`${inputCls} font-mono tabular-nums`}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Revision 3 (days)
              </label>
              <input
                type="number"
                min={3}
                value={revIntervals.revision3Days}
                onChange={(e) =>
                  setRevIntervals((p) => ({ ...p, revision3Days: Number(e.target.value) || 21 }))
                }
                className={`${inputCls} font-mono tabular-nums`}
              />
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="button"
              onClick={handleSaveIntervals}
              className="min-h-[38px] px-4 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
            >
              Save Revision Intervals
            </button>
          </div>
        </section>
      </div>

      {/* Database, Cloud Sync & Optional Demo Workspace */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 space-y-4 theme-surface">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <Database className="w-5 h-5 text-[#6278D8] dark:text-[#9BB2FF] shrink-0 mt-0.5" />
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Database, Cloud Sync & Workspace Data
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                <strong>Current State:</strong> {persistence.label} — {persistence.details}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleManualSync}
              disabled={syncing}
              className="min-h-[38px] px-3.5 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
            >
              <CloudUpload className="w-3.5 h-3.5" />
              <span>{syncing ? 'Syncing...' : 'Sync Now with Supabase'}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                if (hasExistingStudentData) {
                  setConfirmAction('demo');
                } else {
                  onLoadDemoData();
                  showToast('Optional CBSE Class 11 demo dataset loaded.');
                }
              }}
              className="min-h-[38px] px-3.5 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#FFF2C9] dark:hover:bg-[#36435E] flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#8A5A12] dark:text-[#F5D58B]" />
              <span>Load Optional Demo Data</span>
            </button>

            <button
              type="button"
              onClick={() => {
                if (hasExistingStudentData) {
                  setConfirmAction('clean');
                } else {
                  onClearToClean();
                  showToast('Workspace reset to clean empty state.');
                }
              }}
              className="min-h-[38px] px-3.5 py-1.5 rounded-lg border border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9] dark:bg-[#F6B99E]/15 text-xs font-semibold text-[#9A4223] dark:text-[#F6B99E] hover:opacity-90 flex items-center gap-1.5 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Start Clean</span>
            </button>
          </div>
        </div>

        {/* Non-destructive confirmation banner before replacing existing student data */}
        {confirmAction && (
          <div className="rounded-xl border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9] dark:bg-[#F5D58B]/15 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5 text-xs text-[#8A5A12] dark:text-[#F5D58B]">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <div>
                <strong>Preserve Existing Data Check:</strong>{' '}
                {confirmAction === 'demo'
                  ? 'Loading optional demo records will replace your current active workspace in browser storage. Export an Excel backup first if needed.'
                  : 'Starting clean will clear all chapters, study targets, revisions, and mock tests while keeping the standard CBSE Class 11 subject catalog.'}
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setConfirmAction(null)}
                className="min-h-[34px] px-3 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  if (confirmAction === 'demo') {
                    onLoadDemoData();
                    showToast('Optional CBSE Class 11 demo dataset loaded.');
                  } else {
                    onClearToClean();
                    showToast('Workspace reset to clean empty state.');
                  }
                  setConfirmAction(null);
                }}
                className="min-h-[34px] px-3 py-1 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
              >
                {confirmAction === 'demo' ? 'Confirm Load Demo' : 'Confirm Start Clean'}
              </button>
            </div>
          </div>
        )}

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 text-xs text-[#62667A] dark:text-[#B7C0D3] space-y-1.5 theme-surface">
          <div>
            <strong>PostgreSQL Schema Ready:</strong> 12 relational tables with foreign keys,
            automatic 9-activity triggers, and Row-Level Security (RLS) policies are defined in{' '}
            <code className="font-mono text-[#343746] dark:text-[#F1F3FA]">/supabase/schema.sql</code>.
          </div>
          <div>
            Tables: Students · Academic Sessions · Subjects · Student Subjects · Chapters · Topics ·
            Study Activities · Chapter Progress · Daily Study Logs · Revision Schedule · Mock Test
            Records · Examination Schedule.
          </div>
          <div className="pt-1">
            To connect live Supabase storage & auth, set{' '}
            <code className="font-mono text-[#343746] dark:text-[#F1F3FA]">VITE_SUPABASE_URL</code> and{' '}
            <code className="font-mono text-[#343746] dark:text-[#F1F3FA]">VITE_SUPABASE_ANON_KEY</code> in your environment, run{' '}
            <code className="font-mono text-[#343746] dark:text-[#F1F3FA]">supabase/schema.sql</code> in Supabase SQL Editor, and sign in via Student Account.
          </div>
        </div>
      </section>
    </div>
  );
};
