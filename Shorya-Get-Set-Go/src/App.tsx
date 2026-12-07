import React, { useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookMarked,
  BookOpenCheck,
  CalendarDays,
  CheckSquare,
  ClipboardCheck,
  LayoutDashboard,
  Menu,
  Repeat,
  Settings,
  X,
} from 'lucide-react';
import {
  ActivityKey,
  ActivityRecord,
  ActivityStatus,
  ActivityWeights,
  AppWorkspaceState,
  Chapter,
  MockTestRecord,
  NavSection,
  RevisionEntry,
  RevisionIntervals,
  StudentProfile,
  StudentSubject,
  StudyTarget,
  ThemePreference,
} from './types/study';
import {
  clearWorkspaceToClean,
  fetchWorkspaceFromSupabase,
  handleAuthCallbackFromUrl,
  loadOptionalDemoWorkspace,
  loadWorkspaceState,
  saveWorkspaceState,
  syncWorkspaceToSupabase,
} from './services/studyRepository';
import { getSupabaseClient, isSupabaseConfigured } from './services/supabaseClient';
import {
  addDaysISO,
  formatDisplayDate,
  generateUUID,
  getDaysUntil,
  getTodayISO,
} from './utils/scoreEngine';
import { applyThemeToDocument, ResolvedTheme } from './utils/theme';
import {
  BrandWordmark,
  OfflineIndicator,
  PWAInstallButton,
  ThemeQuickToggle,
} from './components/BrandMark';
import { AuthAndSetupModal } from './components/AuthAndSetupModal';
import { DashboardView } from './components/DashboardView';
import { SubjectsView } from './components/SubjectsView';
import { ChaptersView } from './components/ChaptersView';
import { PlannerView } from './components/PlannerView';
import { RevisionsView } from './components/RevisionsView';
import { MockTestsView } from './components/MockTestsView';
import { AnalyticsView } from './components/AnalyticsView';
import { SettingsView } from './components/SettingsView';

const NAV_ITEMS: { id: NavSection; label: string; shortLabel: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: NavSection.DASHBOARD, label: 'Dashboard', shortLabel: 'Home', icon: LayoutDashboard },
  { id: NavSection.SUBJECTS, label: 'My Subjects', shortLabel: 'Subjects', icon: BookMarked },
  { id: NavSection.CHAPTERS, label: 'Chapter Tracker', shortLabel: 'Chapters', icon: BookOpenCheck },
  { id: NavSection.PLANNER, label: 'Daily Study Planner', shortLabel: 'Planner', icon: CalendarDays },
  { id: NavSection.REVISIONS, label: 'Revision Schedule', shortLabel: 'Revisions', icon: Repeat },
  { id: NavSection.MOCK_TESTS, label: 'Mock Tests', shortLabel: 'Tests', icon: ClipboardCheck },
  { id: NavSection.ANALYTICS, label: 'Performance Analytics', shortLabel: 'Analytics', icon: BarChart3 },
  { id: NavSection.SETTINGS, label: 'Settings', shortLabel: 'Settings', icon: Settings },
];

export default function App() {
  const [state, setState] = useState<AppWorkspaceState>(() => loadWorkspaceState());
  const [activeNav, setActiveNav] = useState<NavSection>(NavSection.DASHBOARD);
  const [selectedSubjectCode, setSelectedSubjectCode] = useState<string>('ALL');
  const [selectedChapterId, setSelectedChapterId] = useState<string | null>(null);
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<'login' | 'subject-setup' | null>(null);
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() =>
    applyThemeToDocument(state.profile.themePreference)
  );

  useEffect(() => {
    const pref = state.profile.themePreference;
    setResolvedTheme(applyThemeToDocument(pref));

    if (pref !== 'system' || typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => {
      setResolvedTheme(applyThemeToDocument('system'));
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, [state.profile.themePreference]);

  useEffect(() => {
    // Durable local storage persistence across all user edits
    saveWorkspaceState(state);
  }, [state]);

  useEffect(() => {
    const client = getSupabaseClient();
    if (!client) return;

    // Process incoming auth callbacks from URL hash (#access_token=...) or query (?code=...)
    if (
      typeof window !== 'undefined' &&
      (window.location.hash.includes('access_token') ||
        window.location.search.includes('code=') ||
        window.location.search.includes('token_hash='))
    ) {
      handleAuthCallbackFromUrl().then((res) => {
        if (res.ok && res.email) {
          setState((prev) => ({
            ...prev,
            isSignedIn: true,
            profile: {
              ...prev.profile,
              email: res.email || prev.profile.email,
            },
          }));
        }
      });
    }

    // Listen for auth state changes without automatic background data transfers
    const { data: sub } = client.auth.onAuthStateChange((_event, session) => {
      if (session?.user?.email) {
        setState((prev) => ({
          ...prev,
          isSignedIn: true,
          profile: {
            ...prev.profile,
            email: session.user.email || prev.profile.email,
          },
        }));
      }
    });

    return () => {
      sub.subscription.unsubscribe();
    };
  }, []);

  const today = getTodayISO();
  const overdueRevisionCount = useMemo(
    () => state.revisions.filter((r) => r.status === 'pending' && r.scheduledDate < today).length,
    [state.revisions, today]
  );

  const daysUntilExam = getDaysUntil(state.profile.primaryExamDate, today);

  // Handlers
  const handleNavigate = (section: NavSection) => {
    setActiveNav(section);
    if (section !== NavSection.CHAPTERS) {
      setSelectedChapterId(null);
    }
    setMobileMoreOpen(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleOpenSubjectChapters = (code: string) => {
    setSelectedSubjectCode(code);
    setSelectedChapterId(null);
    setActiveNav(NavSection.CHAPTERS);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleOpenChapterDetail = (chapterId: string) => {
    const ch = state.chapters.find((c) => c.id === chapterId);
    if (ch) {
      setSelectedSubjectCode(ch.subjectCode);
    }
    setSelectedChapterId(chapterId);
    setActiveNav(NavSection.CHAPTERS);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleUpdateActivity = (
    chapterId: string,
    activityKey: ActivityKey,
    patch: Partial<ActivityRecord>
  ) => {
    setState((prev) => ({
      ...prev,
      chapters: prev.chapters.map((ch) => {
        if (ch.id !== chapterId) return ch;
        const currentRec = ch.progress[activityKey];
        return {
          ...ch,
          progress: {
            ...ch.progress,
            [activityKey]: {
              ...currentRec,
              ...patch,
            },
          },
        };
      }),
    }));
  };

  const handleQuickUpdateActivityFromDashboard = (
    chapterId: string,
    activityKey: ActivityKey,
    status: ActivityStatus,
    minutesDelta = 0
  ) => {
    const ch = state.chapters.find((c) => c.id === chapterId);
    if (!ch) return;
    const rec = ch.progress[activityKey];
    handleUpdateActivity(chapterId, activityKey, {
      status,
      startDate: status !== ActivityStatus.NOT_STARTED ? rec.startDate || today : rec.startDate,
      completionDate: status === ActivityStatus.COMPLETED ? rec.completionDate || today : null,
      timeSpentMinutes: rec.timeSpentMinutes + minutesDelta,
      lastUpdated: today,
    });
  };

  const handleUpdateChapter = (chapterId: string, patch: Partial<Chapter>) => {
    setState((prev) => ({
      ...prev,
      chapters: prev.chapters.map((c) => (c.id === chapterId ? { ...c, ...patch } : c)),
    }));
  };

  const handleAddChapter = (chapter: Chapter) => {
    setState((prev) => ({
      ...prev,
      chapters: [...prev.chapters, chapter],
    }));
  };

  const handleImportChapters = (imported: Chapter[]) => {
    setState((prev) => {
      const existingCodes = new Set(prev.chapters.map((c) => c.chapterCode.trim().toUpperCase()));
      const uniqueNew = imported.filter(
        (c) => !existingCodes.has(c.chapterCode.trim().toUpperCase())
      );
      return {
        ...prev,
        chapters: [...prev.chapters, ...uniqueNew],
      };
    });
  };

  const handleScheduleRevisionsForChapter = (chapterId: string) => {
    const ch = state.chapters.find((c) => c.id === chapterId);
    if (!ch) return;
    const readingEnd = ch.progress[ActivityKey.READING]?.completionDate || today;
    const { revision1Days, revision2Days, revision3Days } = state.profile.revisionIntervals;

    const existingNums = new Set(
      state.revisions.filter((r) => r.chapterId === chapterId).map((r) => r.revisionNumber)
    );

    const newRevs: RevisionEntry[] = [];
    const specs: { num: 1 | 2 | 3; days: number }[] = [
      { num: 1, days: revision1Days },
      { num: 2, days: revision2Days },
      { num: 3, days: revision3Days },
    ];

    specs.forEach(({ num, days }) => {
      if (!existingNums.has(num)) {
        newRevs.push({
          id: generateUUID(),
          chapterId,
          subjectId: ch.subjectId,
          subjectCode: ch.subjectCode,
          revisionNumber: num,
          scheduledDate: addDaysISO(readingEnd, days),
          completedDate: null,
          status: 'pending',
          notes: `Scheduled ${days} days after reading completion.`,
        });
      }
    });

    if (newRevs.length > 0) {
      setState((prev) => ({
        ...prev,
        revisions: [...prev.revisions, ...newRevs],
      }));
    }
  };

  const handleCompleteRevision = (revisionId: string) => {
    const rev = state.revisions.find((r) => r.id === revisionId);
    if (!rev) return;
    const actKey =
      rev.revisionNumber === 1
        ? ActivityKey.REVISION_1
        : rev.revisionNumber === 2
        ? ActivityKey.REVISION_2
        : ActivityKey.REVISION_3;

    setState((prev) => ({
      ...prev,
      revisions: prev.revisions.map((r) =>
        r.id === revisionId ? { ...r, status: 'completed', completedDate: today } : r
      ),
      chapters: prev.chapters.map((ch) => {
        if (ch.id !== rev.chapterId) return ch;
        const curr = ch.progress[actKey];
        return {
          ...ch,
          progress: {
            ...ch.progress,
            [actKey]: {
              ...curr,
              status: ActivityStatus.COMPLETED,
              startDate: curr.startDate || today,
              completionDate: today,
              lastUpdated: today,
            },
          },
        };
      }),
    }));
  };

  const handleRescheduleRevision = (revisionId: string, newDate: string) => {
    if (!newDate) return;
    setState((prev) => ({
      ...prev,
      revisions: prev.revisions.map((r) =>
        r.id === revisionId ? { ...r, scheduledDate: newDate } : r
      ),
    }));
  };

  const handleToggleSubjectActive = (code: string) => {
    setState((prev) => ({
      ...prev,
      subjects: prev.subjects.map((s) =>
        s.code === code ? { ...s, isActive: !s.isActive } : s
      ),
    }));
  };

  const handleUpdateSubject = (code: string, updates: Partial<StudentSubject>) => {
    setState((prev) => ({
      ...prev,
      subjects: prev.subjects.map((s) => (s.code === code ? { ...s, ...updates } : s)),
    }));
  };

  const handleAddSubject = (subject: StudentSubject) => {
    setState((prev) => ({
      ...prev,
      subjects: [...prev.subjects, subject],
    }));
  };

  const handleImportSubjects = (imported: StudentSubject[]) => {
    setState((prev) => {
      const byCode = new Map(prev.subjects.map((s) => [s.code, s]));
      imported.forEach((imp) => {
        const existing = byCode.get(imp.code);
        if (existing) {
          byCode.set(imp.code, {
            ...existing,
            name: imp.name || existing.name,
            stream: imp.stream || existing.stream,
            textbookName: imp.textbookName || existing.textbookName,
            colorHex: imp.colorHex || existing.colorHex,
            isActive: imp.isActive,
            academicSession: imp.academicSession || prev.profile.academicSession,
          });
        } else {
          byCode.set(imp.code, imp);
        }
      });
      return {
        ...prev,
        subjects: Array.from(byCode.values()),
      };
    });
  };

  const handleSaveSubjectSelection = (
    selectedCodes: string[],
    session: string,
    examDate: string
  ) => {
    const selectedSet = new Set(selectedCodes);
    setState((prev) => ({
      ...prev,
      profile: {
        ...prev.profile,
        academicSession: session,
        primaryExamDate: examDate,
        hasCompletedSetup: true,
      },
      subjects: prev.subjects.map((s) => ({
        ...s,
        academicSession: session,
        isActive: selectedSet.has(s.code),
      })),
    }));
  };

  const handleAddTarget = (target: StudyTarget) => {
    setState((prev) => ({ ...prev, studyTargets: [...prev.studyTargets, target] }));
  };

  const handleUpdateTarget = (targetId: string, patch: Partial<StudyTarget>) => {
    setState((prev) => ({
      ...prev,
      studyTargets: prev.studyTargets.map((t) => (t.id === targetId ? { ...t, ...patch } : t)),
    }));
  };

  const handleDeleteTarget = (targetId: string) => {
    setState((prev) => ({
      ...prev,
      studyTargets: prev.studyTargets.filter((t) => t.id !== targetId),
    }));
  };

  const handleToggleTargetComplete = (targetId: string) => {
    const tgt = state.studyTargets.find((t) => t.id === targetId);
    if (!tgt) return;
    const nextDone = tgt.status !== 'completed';
    handleUpdateTarget(targetId, {
      status: nextDone ? 'completed' : 'pending',
      actualMinutes: nextDone && tgt.actualMinutes === 0 ? tgt.targetMinutes : tgt.actualMinutes,
    });
  };

  const handleLogTargetMinutes = (targetId: string, minutes: number) => {
    const tgt = state.studyTargets.find((t) => t.id === targetId);
    if (!tgt) return;
    handleUpdateTarget(targetId, { actualMinutes: tgt.actualMinutes + minutes });
  };

  const handleAddMockTest = (record: MockTestRecord) => {
    setState((prev) => ({ ...prev, mockTests: [...prev.mockTests, record] }));
  };

  const handleDeleteMockTest = (id: string) => {
    setState((prev) => ({ ...prev, mockTests: prev.mockTests.filter((m) => m.id !== id) }));
  };

  const handleUpdateProfile = (patch: Partial<StudentProfile>) => {
    setState((prev) => ({
      ...prev,
      profile: { ...prev.profile, ...patch },
    }));
  };

  const handleUpdateWeights = (weights: ActivityWeights) => {
    setState((prev) => ({
      ...prev,
      profile: { ...prev.profile, activityWeights: weights },
    }));
  };

  const handleUpdateRevisionIntervals = (revisionIntervals: RevisionIntervals) => {
    setState((prev) => ({
      ...prev,
      profile: { ...prev.profile, revisionIntervals },
    }));
  };

  const handleSetThemePreference = (themePreference: ThemePreference) => {
    setState((prev) => ({
      ...prev,
      profile: { ...prev.profile, themePreference },
    }));
  };

  const handleQuickToggleTheme = () => {
    const next: ThemePreference = resolvedTheme === 'dark' ? 'light' : 'dark';
    handleSetThemePreference(next);
  };

  const activeNavMeta = NAV_ITEMS.find((n) => n.id === activeNav) ?? NAV_ITEMS[0];

  return (
    <div className="min-h-screen bg-[#FAF9F6] dark:bg-[#202638] text-[#343746] dark:text-[#F1F3FA] flex flex-col lg:flex-row theme-surface">
      {/* Desktop Left Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 lg:fixed lg:inset-y-0 border-r border-[var(--border-subtle)] bg-[var(--bg-card)] z-30 theme-surface">
        <div className="p-4 border-b border-[var(--border-subtle)]">
          <BrandWordmark />
        </div>

        {/* Student Profile Summary Card */}
        <div className="p-3 border-b border-[var(--border-subtle)]">
          <button
            type="button"
            onClick={() => setAuthModalMode('login')}
            className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] p-2.5 flex items-center gap-3 text-left transition-colors cursor-pointer"
          >
            <div className="w-11 h-11 shrink-0 rounded-lg overflow-hidden border border-[var(--border-subtle)] bg-white dark:bg-[#29344B]">
              <img
                src={state.profile.avatarUrl}
                alt={state.profile.name}
                referrerPolicy="no-referrer"
                className="w-full h-full object-contain"
              />
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA] truncate">
                {state.profile.name}
              </div>
              <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] truncate">
                {state.profile.className} {state.profile.board} · {state.profile.academicSession}
              </div>
            </div>
          </button>
        </div>

        {/* Main Navigation */}
        <nav className="flex-1 overflow-y-auto p-3 space-y-1" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeNav === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavigate(item.id)}
                className={`w-full min-h-[42px] px-3 py-2 rounded-lg text-xs font-semibold flex items-center justify-between gap-2 transition-colors cursor-pointer ${
                  active
                    ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                    : 'text-[#62667A] dark:text-[#B7C0D3] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#303B52] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.id === NavSection.REVISIONS && overdueRevisionCount > 0 && (
                  <span
                    className={`font-mono text-[11px] font-bold tabular-nums px-1.5 py-0.5 rounded ${
                      active
                        ? 'bg-[#FFE7D9] text-[#9A4223] dark:bg-[#202638] dark:text-[#F6B99E]'
                        : 'bg-[#FFE7D9] text-[#9A4223] dark:bg-[#F6B99E]/20 dark:text-[#F6B99E]'
                    }`}
                  >
                    {overdueRevisionCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Bottom Exam Countdown + PWA Install */}
        <div className="p-3 border-t border-[var(--border-subtle)] space-y-2.5">
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[#FFF2C9]/70 dark:bg-[#303B52] px-3 py-2.5 theme-surface">
            <div className="text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3]">Exam Target</div>
            <div className="flex items-baseline justify-between mt-0.5">
              <span className="font-mono text-xs font-bold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                {formatDisplayDate(state.profile.primaryExamDate)}
              </span>
              <span className="font-mono text-xs font-semibold text-[#8A5A12] dark:text-[#F5D58B] tabular-nums">
                {daysUntilExam}d left
              </span>
            </div>
          </div>
          <PWAInstallButton variant="sidebar" />
        </div>
      </aside>

      {/* Mobile & Tablet Compact Top Bar */}
      <header className="lg:hidden sticky top-0 z-30 h-[56px] border-b border-[var(--border-subtle)] bg-[var(--bg-card)]/95 backdrop-blur-md px-3.5 flex items-center justify-between gap-2 theme-surface">
        <BrandWordmark compact />
        <div className="flex items-center gap-2 shrink-0">
          <ThemeQuickToggle
            preference={state.profile.themePreference}
            resolvedTheme={resolvedTheme}
            onToggle={handleQuickToggleTheme}
            compact
          />
          <PWAInstallButton variant="compact" />
          <button
            type="button"
            onClick={() => setAuthModalMode('login')}
            className="h-9 w-9 rounded-lg overflow-hidden border border-[var(--border-subtle)] bg-white dark:bg-[#29344B] shrink-0 cursor-pointer"
            aria-label="Open student profile"
          >
            <img
              src={state.profile.avatarUrl}
              alt={state.profile.name}
              referrerPolicy="no-referrer"
              className="w-full h-full object-contain"
            />
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 lg:pl-64 pb-24 lg:pb-10">
        {/* Desktop Application Top Header */}
        <header className="hidden lg:flex sticky top-0 z-20 h-14 border-b border-[var(--border-subtle)] bg-[var(--bg-card)]/90 backdrop-blur-md px-8 items-center justify-between gap-4 theme-surface">
          <div className="flex items-center gap-2.5 text-xs">
            <span className="font-display font-bold text-sm text-[#343746] dark:text-[#F1F3FA]">
              {activeNavMeta.label}
            </span>
            <span className="text-[#7B8094] dark:text-[#94A0B8]" aria-hidden="true">·</span>
            <span className="text-[#62667A] dark:text-[#B7C0D3]">
              {state.profile.className} {state.profile.board} ({state.profile.academicSession})
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <ThemeQuickToggle
              preference={state.profile.themePreference}
              resolvedTheme={resolvedTheme}
              onToggle={handleQuickToggleTheme}
            />
            <button
              type="button"
              onClick={() => setAuthModalMode('login')}
              className="min-h-[38px] px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] flex items-center gap-2 cursor-pointer transition-colors"
            >
              <span className="w-2 h-2 rounded-full bg-[#6278D8] dark:bg-[#9BB2FF]" aria-hidden="true" />
              <span>{state.profile.name}</span>
            </button>
          </div>
        </header>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 sm:py-7">
          {activeNav === NavSection.DASHBOARD && (
            <DashboardView
              state={state}
              resolvedTheme={resolvedTheme}
              onNavigate={handleNavigate}
              onSelectSubjectAndOpenChapters={handleOpenSubjectChapters}
              onOpenChapterDetail={handleOpenChapterDetail}
              onQuickUpdateActivity={handleQuickUpdateActivityFromDashboard}
              onToggleTargetComplete={handleToggleTargetComplete}
              onLogTargetMinutes={handleLogTargetMinutes}
            />
          )}

          {activeNav === NavSection.SUBJECTS && (
            <SubjectsView
              subjects={state.subjects}
              academicSession={state.profile.academicSession}
              onToggleSubjectActive={handleToggleSubjectActive}
              onUpdateSubject={handleUpdateSubject}
              onAddSubject={handleAddSubject}
              onImportSubjects={handleImportSubjects}
              onOpenSubjectWizard={() => setAuthModalMode('subject-setup')}
              onOpenSubjectChapters={handleOpenSubjectChapters}
            />
          )}

          {activeNav === NavSection.CHAPTERS && (
            <ChaptersView
              subjects={state.subjects}
              chapters={state.chapters}
              weights={state.profile.activityWeights}
              academicSession={state.profile.academicSession}
              revisionIntervals={state.profile.revisionIntervals}
              selectedSubjectCode={selectedSubjectCode}
              selectedChapterId={selectedChapterId}
              hasScheduledRevisions={(chId) => state.revisions.some((r) => r.chapterId === chId)}
              onSelectSubjectCode={setSelectedSubjectCode}
              onSelectChapterId={setSelectedChapterId}
              onUpdateActivity={handleUpdateActivity}
              onUpdateChapter={handleUpdateChapter}
              onAddChapter={handleAddChapter}
              onImportChapters={handleImportChapters}
              onScheduleRevisionsForChapter={handleScheduleRevisionsForChapter}
            />
          )}

          {activeNav === NavSection.PLANNER && (
            <PlannerView
              subjects={state.subjects}
              chapters={state.chapters}
              targets={state.studyTargets}
              onAddTarget={handleAddTarget}
              onUpdateTarget={handleUpdateTarget}
              onDeleteTarget={handleDeleteTarget}
            />
          )}

          {activeNav === NavSection.REVISIONS && (
            <RevisionsView
              subjects={state.subjects}
              chapters={state.chapters}
              revisions={state.revisions}
              intervals={state.profile.revisionIntervals}
              onScheduleRevisionsForChapter={handleScheduleRevisionsForChapter}
              onCompleteRevision={handleCompleteRevision}
              onRescheduleRevision={handleRescheduleRevision}
            />
          )}

          {activeNav === NavSection.MOCK_TESTS && (
            <MockTestsView
              subjects={state.subjects}
              chapters={state.chapters}
              mockTests={state.mockTests}
              resolvedTheme={resolvedTheme}
              onAddMockTest={handleAddMockTest}
              onDeleteMockTest={handleDeleteMockTest}
            />
          )}

          {activeNav === NavSection.ANALYTICS && (
            <AnalyticsView
              state={state}
              resolvedTheme={resolvedTheme}
              onOpenChapterDetail={handleOpenChapterDetail}
            />
          )}

          {activeNav === NavSection.SETTINGS && (
            <SettingsView
              state={state}
              resolvedTheme={resolvedTheme}
              onUpdateProfile={handleUpdateProfile}
              onUpdateTheme={handleSetThemePreference}
              onUpdateWeights={handleUpdateWeights}
              onUpdateRevisionIntervals={handleUpdateRevisionIntervals}
              onOpenSubjectWizard={() => setAuthModalMode('subject-setup')}
              onLoadDemoData={() => {
                setSelectedSubjectCode('ALL');
                setSelectedChapterId(null);
                setState(loadOptionalDemoWorkspace());
              }}
              onClearToClean={() => {
                setSelectedSubjectCode('ALL');
                setSelectedChapterId(null);
                setState(clearWorkspaceToClean());
              }}
              onSyncNow={() => syncWorkspaceToSupabase(state)}
            />
          )}
        </div>
      </main>

      {/* Mobile Fixed Bottom Navigation Bar (5 compact touch targets <= 15% sticky height) */}
      <nav
        className="lg:hidden fixed bottom-0 left-0 right-0 z-40 h-16 pb-safe border-t border-[var(--border-subtle)] bg-[var(--bg-card)]/95 backdrop-blur-md grid grid-cols-5 items-center theme-surface"
        aria-label="Mobile navigation"
      >
        {[
          { id: NavSection.DASHBOARD, label: 'Home', icon: LayoutDashboard },
          { id: NavSection.CHAPTERS, label: 'Chapters', icon: CheckSquare },
          { id: NavSection.PLANNER, label: 'Planner', icon: CalendarDays },
          { id: NavSection.REVISIONS, label: 'Revisions', icon: Repeat },
        ].map((item) => {
          const Icon = item.icon;
          const active = activeNav === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => handleNavigate(item.id)}
              className={`min-h-[48px] flex flex-col items-center justify-center gap-0.5 cursor-pointer transition-colors ${
                active
                  ? 'text-[#6278D8] dark:text-[#9BB2FF]'
                  : 'text-[#62667A] dark:text-[#B7C0D3]'
              }`}
            >
              <Icon className="w-5 h-5" />
              <span className="text-[10px] font-semibold tracking-tight">{item.label}</span>
            </button>
          );
        })}

        <button
          type="button"
          onClick={() => setMobileMoreOpen(true)}
          className={`min-h-[48px] flex flex-col items-center justify-center gap-0.5 cursor-pointer transition-colors ${
            [NavSection.SUBJECTS, NavSection.MOCK_TESTS, NavSection.ANALYTICS, NavSection.SETTINGS].includes(
              activeNav
            )
              ? 'text-[#6278D8] dark:text-[#9BB2FF]'
              : 'text-[#62667A] dark:text-[#B7C0D3]'
          }`}
        >
          <Menu className="w-5 h-5" />
          <span className="text-[10px] font-semibold tracking-tight">More</span>
        </button>
      </nav>

      {/* Mobile More Sections Sheet */}
      {mobileMoreOpen && (
        <div
          className="lg:hidden fixed inset-0 z-50 flex items-end bg-slate-950/60 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full rounded-t-3xl border-t border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 pb-8 space-y-4 shadow-2xl theme-surface">
            <div className="flex items-center justify-between">
              <div className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                All Sections
              </div>
              <button
                type="button"
                onClick={() => setMobileMoreOpen(false)}
                className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
                aria-label="Close menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeNav === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleNavigate(item.id)}
                    className={`min-h-[48px] px-3.5 py-2.5 rounded-xl border text-left flex items-center gap-2.5 text-xs font-semibold cursor-pointer transition-colors ${
                      active
                        ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[#343746] dark:text-[#F1F3FA]'
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Login & Initial Subject Selection Modal */}
      {authModalMode && (
        <AuthAndSetupModal
          mode={authModalMode}
          profile={state.profile}
          subjects={state.subjects}
          onClose={() => setAuthModalMode(null)}
          onCompleteLogin={handleUpdateProfile}
          onSaveSubjectSelection={handleSaveSubjectSelection}
        />
      )}

      <OfflineIndicator />
    </div>
  );
}
