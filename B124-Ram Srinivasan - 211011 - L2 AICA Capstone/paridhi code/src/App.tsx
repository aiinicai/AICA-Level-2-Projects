import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Menu } from 'lucide-react';
import {
  INITIAL_ATTENDANCE,
  INITIAL_ENGAGEMENTS,
  INITIAL_STAFF,
  INITIAL_TIME_ENTRIES,
  SAMPLE_BATCHES,
  WEEK_DATES,
} from './data/sampleData';
import type {
  Attendance,
  Engagement,
  NavScreen,
  Outcome,
  SampleBatch,
  Staff,
  TimeEntry,
} from './types';
import {
  computeBlendedRate,
  computeEngagementMetrics,
  formatINRCompact,
} from './utils/format';
import { Sidebar } from './components/Sidebar';
import { PWAInstallButton } from './components/PWAInstallButton';
import { OfflineIndicator } from './components/OfflineIndicator';
import { Toast, type ToastMessage } from './components/Toast';
import { BrandMark } from './components/BrandMark';
import { WeekOverviewView } from './views/WeekOverviewView';
import { ImportView } from './views/ImportView';
import { ReviewQueueView } from './views/ReviewQueueView';
import { EngagementsView } from './views/EngagementsView';
import { PartnerReportView } from './views/PartnerReportView';
import { ComingSoonView } from './views/ComingSoonView';

const SCREEN_META: Record<NavScreen, { title: string; subtitle: string }> = {
  overview: {
    title: 'Week overview',
    subtitle: 'Scope drift, gross margin, and attendance reconciliation for 16–21 Mar 2026',
  },
  import: {
    title: 'Import',
    subtitle: 'Upload real CSV & engagement letter files, run Paridhi, or load sample batches',
  },
  review: {
    title: 'Review queue',
    subtitle: 'Inspect clause-backed scope flags, update notes, and approve or escalate entries',
  },
  engagements: {
    title: 'Engagements',
    subtitle: 'Statutory audit portfolio with formatted engagement letters and linked clauses',
  },
  report: {
    title: 'Partner report',
    subtitle: 'Executive gross margin, recoverable scope addenda, and Sec 144 exposure',
  },
  'coming-soon': {
    title: 'Coming soon',
    subtitle: 'Two upcoming capabilities shaping the next release of Paridhi',
  },
};

export interface UploadCommitPayload {
  staff: Staff[];
  engagements: Engagement[];
  letterUpdates: Record<string, string>;
  timeEntries: TimeEntry[];
  attendance: Attendance[];
}

export default function App() {
  const [activeScreen, setActiveScreen] = useState<NavScreen>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Central reactive client state (no sign-in, no database, no AI)
  const [staffList, setStaffList] = useState<Staff[]>(INITIAL_STAFF);
  const [engagements, setEngagements] =
    useState<Engagement[]>(INITIAL_ENGAGEMENTS);
  const [entries, setEntries] = useState<TimeEntry[]>(INITIAL_TIME_ENTRIES);
  const [attendance, setAttendance] =
    useState<Attendance[]>(INITIAL_ATTENDANCE);
  const [importedBatchIds, setImportedBatchIds] = useState<string[]>([]);

  // Cross-screen contextual links
  const [jumpOutcome, setJumpOutcome] = useState<Outcome | 'All'>('All');
  const [selectedEngagementId, setSelectedEngagementId] = useState<
    string | null
  >(null);
  const [highlightedClause, setHighlightedClause] = useState<string | null>(
    null
  );
  const [highlightedQuote, setHighlightedQuote] = useState<string | null>(null);

  // Toast notifications
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  const notify = useCallback(
    (message: string, tone: 'success' | 'info' = 'success') => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
      setToast({ id: Date.now(), message, tone });
      toastTimerRef.current = window.setTimeout(() => setToast(null), 3500);
    },
    []
  );

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  const staffMap = useMemo(
    () => new Map(staffList.map((s) => [s.employee_id, s])),
    [staffList]
  );
  const engagementMap = useMemo(
    () => new Map(engagements.map((e) => [e.engagement_id, e])),
    [engagements]
  );
  const blendedPriorRate = useMemo(
    () => computeBlendedRate(staffList),
    [staffList]
  );

  const metricsList = useMemo(
    () =>
      engagements.map((eng) =>
        computeEngagementMetrics(eng, entries, staffMap, blendedPriorRate)
      ),
    [engagements, entries, staffMap, blendedPriorRate]
  );

  const pendingCount = useMemo(
    () => entries.filter((e) => e.review_status === 'Pending').length,
    [entries]
  );

  const handleUpdateEntry = useCallback(
    (
      entryId: string,
      patch: Partial<
        Pick<TimeEntry, 'outcome' | 'review_status' | 'reviewer_note'>
      >
    ) => {
      setEntries((prev) =>
        prev.map((e) => (e.entry_id === entryId ? { ...e, ...patch } : e))
      );
      if (patch.review_status) {
        notify(`Entry ${entryId} marked as ${patch.review_status}.`);
      } else if (patch.outcome) {
        notify(`Entry ${entryId} reclassified to ${patch.outcome}.`);
      } else if (patch.reviewer_note !== undefined) {
        notify(`Reviewer note saved for ${entryId}.`);
      }
    },
    [notify]
  );

  const handleApproveEntries = useCallback(
    (entryIds: string[]) => {
      if (entryIds.length === 0) return;
      const idSet = new Set(entryIds);
      setEntries((prev) =>
        prev.map((e) =>
          idSet.has(e.entry_id) && e.review_status !== 'Approved'
            ? { ...e, review_status: 'Approved' }
            : e
        )
      );
      notify(
        `Approved ${entryIds.length} ${
          entryIds.length === 1 ? 'entry' : 'entries'
        }. All views updated.`
      );
    },
    [notify]
  );

  const handleCommitBatch = useCallback(
    (
      batch: SampleBatch,
      selectedEntries: TimeEntry[],
      attendanceUpdates: Attendance[]
    ) => {
      if (selectedEntries.length > 0) {
        const stamped = selectedEntries.map((e) => ({
          ...e,
          batch_id: batch.batch_id,
        }));
        setEntries((prev) => [...stamped, ...prev]);
      }

      if (attendanceUpdates.length > 0) {
        setAttendance((prev) => {
          const next = [...prev];
          for (const upd of attendanceUpdates) {
            const idx = next.findIndex(
              (a) => a.employee_id === upd.employee_id && a.date === upd.date
            );
            if (idx >= 0) next[idx] = upd;
            else next.push(upd);
          }
          return next;
        });
      }

      setImportedBatchIds((prev) =>
        prev.includes(batch.batch_id) ? prev : [...prev, batch.batch_id]
      );

      const addedValue = selectedEntries.reduce(
        (sum, e) =>
          sum + e.hours * (staffMap.get(e.employee_id)?.rate_inr_per_hour ?? 0),
        0
      );
      notify(
        `Imported "${batch.title}" (${selectedEntries.length} rows, ${formatINRCompact(
          addedValue
        )}). All views updated.`
      );
    },
    [staffMap, notify]
  );

  const handleCommitUpload = useCallback(
    (payload: UploadCommitPayload) => {
      // Build merged staff map immediately for accurate toast calculation
      const mergedStaffMap = new Map(staffList.map((s) => [s.employee_id, s]));
      for (const s of payload.staff) mergedStaffMap.set(s.employee_id, s);

      if (payload.staff.length > 0) {
        setStaffList((prev) => {
          const next = [...prev];
          for (const s of payload.staff) {
            const idx = next.findIndex((x) => x.employee_id === s.employee_id);
            if (idx >= 0) next[idx] = s;
            else next.push(s);
          }
          return next;
        });
      }

      if (
        payload.engagements.length > 0 ||
        Object.keys(payload.letterUpdates).length > 0
      ) {
        setEngagements((prev) => {
          const next = [...prev];
          for (const eng of payload.engagements) {
            const attached = payload.letterUpdates[eng.engagement_id];
            const finalEng: Engagement = attached
              ? { ...eng, letter_text: attached }
              : eng;
            const idx = next.findIndex(
              (x) => x.engagement_id === eng.engagement_id
            );
            if (idx >= 0) {
              next[idx] = {
                ...next[idx],
                ...finalEng,
                letter_text: finalEng.letter_text || next[idx].letter_text,
              };
            } else {
              next.push(finalEng);
            }
          }
          // Apply standalone letter updates to already-existing engagements
          for (const [engId, text] of Object.entries(payload.letterUpdates)) {
            const idx = next.findIndex((x) => x.engagement_id === engId);
            if (idx >= 0) next[idx] = { ...next[idx], letter_text: text };
          }
          return next;
        });
      }

      if (payload.timeEntries.length > 0) {
        setEntries((prev) => [...payload.timeEntries, ...prev]);
      }

      if (payload.attendance.length > 0) {
        setAttendance((prev) => {
          const next = [...prev];
          for (const upd of payload.attendance) {
            const idx = next.findIndex(
              (a) => a.employee_id === upd.employee_id && a.date === upd.date
            );
            if (idx >= 0) next[idx] = upd;
            else next.push(upd);
          }
          return next;
        });
      }

      const addedValue = payload.timeEntries.reduce(
        (sum, e) =>
          sum +
          e.hours * (mergedStaffMap.get(e.employee_id)?.rate_inr_per_hour ?? 0),
        0
      );

      notify(
        `Committed upload: ${payload.staff.length} staff, ${payload.engagements.length} engagement(s), ${payload.timeEntries.length} timesheet(s) (${formatINRCompact(
          addedValue
        )}), ${payload.attendance.length} attendance row(s).`
      );
    },
    [staffList, notify]
  );

  const handleResetDemo = useCallback(() => {
    setStaffList(INITIAL_STAFF);
    setEngagements(INITIAL_ENGAGEMENTS);
    setEntries(INITIAL_TIME_ENTRIES);
    setAttendance(INITIAL_ATTENDANCE);
    setImportedBatchIds([]);
    setSelectedEngagementId(null);
    setHighlightedClause(null);
    setHighlightedQuote(null);
    setJumpOutcome('All');
    notify('Demo dataset restored to initial state.', 'info');
  }, [notify]);

  const handleJumpToOutcome = useCallback((outcome: Outcome) => {
    setJumpOutcome(outcome);
    setActiveScreen('review');
  }, []);

  const handleOpenEngagement = useCallback((engagementId: string) => {
    setSelectedEngagementId(engagementId);
    setHighlightedClause(null);
    setHighlightedQuote(null);
    setActiveScreen('engagements');
  }, []);

  const handleOpenEngagementClause = useCallback(
    (engagementId: string, clause: string, quote: string) => {
      setSelectedEngagementId(engagementId);
      setHighlightedClause(clause);
      setHighlightedQuote(quote);
      setActiveScreen('engagements');
    },
    []
  );

  const screenMeta = SCREEN_META[activeScreen];

  return (
    <div className="min-h-screen bg-[#F4F7FB] text-[#0E1A3A] flex">
      {/* Persistent Deep Navy Sidebar */}
      <Sidebar
        activeScreen={activeScreen}
        onSelect={setActiveScreen}
        pendingCount={pendingCount}
        importedBatchCount={importedBatchIds.length}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        onResetDemo={handleResetDemo}
      />

      {/* Main Workspace */}
      <div className="flex-1 flex flex-col min-w-0 lg:pl-[248px]">
        {/* Compact Top Bar */}
        <header className="sticky top-0 z-20 bg-white/95 backdrop-blur-sm border-b border-slate-200 px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 -ml-1 rounded-lg text-[#0E1A3A] hover:bg-slate-100 cursor-pointer shrink-0"
              aria-label="Open navigation menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="lg:hidden shrink-0">
              <BrandMark className="w-7 h-7" />
            </div>
            <div className="min-w-0">
              <h1 className="font-display text-lg sm:text-xl font-bold tracking-tight text-[#0E1A3A] leading-none truncate">
                {screenMeta.title}
              </h1>
              <p className="hidden sm:block text-xs text-slate-500 mt-1 truncate">
                {screenMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 sm:gap-3 shrink-0">
            <div className="hidden xl:flex items-center gap-2 text-xs text-slate-500 tabular-nums whitespace-nowrap">
              <span className="font-semibold text-[#0E1A3A]">
                {engagements.length}
              </span>
              <span>engagements</span>
              <span aria-hidden="true">·</span>
              <span className="font-semibold text-[#0E1A3A]">
                {entries.length}
              </span>
              <span>entries</span>
              <span aria-hidden="true">·</span>
              <span className="font-semibold text-[#0E1A3A]">
                {pendingCount}
              </span>
              <span>pending</span>
            </div>

            <div className="lg:hidden">
              <PWAInstallButton variant="topbar" />
            </div>
          </div>
        </header>

        {/* Active Screen Viewport */}
        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-[1380px] w-full mx-auto">
          {activeScreen === 'overview' && (
            <WeekOverviewView
              metricsList={metricsList}
              staffList={staffList}
              entries={entries}
              attendance={attendance}
              weekDates={WEEK_DATES}
              onNavigate={setActiveScreen}
              onJumpToOutcome={handleJumpToOutcome}
              onOpenEngagement={handleOpenEngagement}
            />
          )}

          {activeScreen === 'import' && (
            <ImportView
              batches={SAMPLE_BATCHES}
              importedBatchIds={importedBatchIds}
              existingStaff={staffList}
              existingEngagements={engagements}
              existingEntries={entries}
              existingAttendance={attendance}
              staffMap={staffMap}
              engagementMap={engagementMap}
              onCommitBatch={handleCommitBatch}
              onCommitUpload={handleCommitUpload}
              onNavigate={setActiveScreen}
              onOpenEngagement={handleOpenEngagement}
              onNotify={notify}
            />
          )}

          {activeScreen === 'review' && (
            <ReviewQueueView
              entries={entries}
              engagements={engagements}
              staffMap={staffMap}
              engagementMap={engagementMap}
              initialOutcomeFilter={jumpOutcome}
              onClearInitialFilter={() => setJumpOutcome('All')}
              onUpdateEntry={handleUpdateEntry}
              onApproveAll={handleApproveEntries}
              onOpenEngagementClause={handleOpenEngagementClause}
              onNotify={notify}
            />
          )}

          {activeScreen === 'engagements' && (
            <EngagementsView
              metricsList={metricsList}
              staffMap={staffMap}
              selectedEngagementId={selectedEngagementId}
              highlightedClause={highlightedClause}
              highlightedQuote={highlightedQuote}
              onSelectEngagement={(id) => {
                setSelectedEngagementId(id);
                if (!id) {
                  setHighlightedClause(null);
                  setHighlightedQuote(null);
                }
              }}
              onSetHighlight={(clause, quote) => {
                setHighlightedClause(clause);
                setHighlightedQuote(quote);
              }}
            />
          )}

          {activeScreen === 'report' && (
            <PartnerReportView
              metricsList={metricsList}
              staffList={staffList}
              staffMap={staffMap}
              onOpenEngagement={handleOpenEngagement}
              onNotify={notify}
            />
          )}

          {activeScreen === 'coming-soon' && (
            <ComingSoonView
              onNavigate={setActiveScreen}
              onNotify={notify}
            />
          )}
        </main>

        {/* Quiet Footer */}
        <footer className="px-4 sm:px-6 lg:px-8 py-4 border-t border-slate-200/70 text-[11px] text-slate-500 flex flex-wrap items-center justify-between gap-2 no-print">
          <span>
            Paridhi — Scope and Fee Guard for Statutory Audit
          </span>
          <span>
            Offline-capable browser PWA · Sample Indian CA audit dataset
          </span>
        </footer>
      </div>

      <OfflineIndicator />
      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}
