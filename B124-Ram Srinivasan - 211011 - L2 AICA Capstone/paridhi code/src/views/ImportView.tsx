import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Play,
  Trash2,
  Upload,
} from 'lucide-react';
import type {
  Attendance,
  Engagement,
  NavScreen,
  Outcome,
  SampleBatch,
  Staff,
  TimeEntry,
} from '../types';
import type { UploadCommitPayload } from '../App';
import {
  ALL_OUTCOMES,
  OUTCOME_STYLES,
  formatDateShort,
  formatHours,
  formatINR,
  formatINRCompact,
  isDuplicateEntry,
} from '../utils/format';
import {
  type RawTimesheetRow,
  classifyTimesheetRow,
  downloadTextFile,
  extractEngagementIdFromFilename,
  parseAttendanceCSV,
  parseEngagementsCSV,
  parseStaffCSV,
  parseTimesheetsCSV,
} from '../utils/csv';
import {
  DEMO_DATASET_ZIP_URL,
  DEMO_ENGAGEMENT_LETTER_IDS,
  DEMO_KIT_FILES,
  downloadPublicFile,
  exportPortfolioAttendanceCSV,
  exportPortfolioEngagementsCSV,
  exportPortfolioStaffCSV,
  exportPortfolioTimesheetsCSV,
} from '../data/demoFiles';
import { OutcomePill } from '../components/StatusPill';

interface ImportViewProps {
  batches: SampleBatch[];
  importedBatchIds: string[];
  existingStaff: Staff[];
  existingEngagements: Engagement[];
  existingEntries: TimeEntry[];
  existingAttendance: Attendance[];
  staffMap: Map<string, Staff>;
  engagementMap: Map<string, Engagement>;
  onCommitBatch: (
    batch: SampleBatch,
    selectedEntries: TimeEntry[],
    attendanceUpdates: Attendance[]
  ) => void;
  onCommitUpload: (payload: UploadCommitPayload) => void;
  onNavigate: (screen: NavScreen) => void;
  onOpenEngagement: (engagementId: string) => void;
  onNotify: (message: string, tone?: 'success' | 'info') => void;
}

interface UploadSlotInfo {
  filename: string;
  countLabel: string;
  errors: string[];
}

export const ImportView: React.FC<ImportViewProps> = ({
  batches,
  importedBatchIds,
  existingStaff,
  existingEngagements,
  existingEntries,
  existingAttendance,
  staffMap,
  engagementMap,
  onCommitBatch,
  onCommitUpload,
  onNavigate,
  onOpenEngagement,
  onNotify,
}) => {
  const [mode, setMode] = useState<'upload' | 'batches'>('upload');

  // --- REAL FILE UPLOAD STATE ---
  const [stagedStaff, setStagedStaff] = useState<Staff[]>([]);
  const [staffInfo, setStaffInfo] = useState<UploadSlotInfo | null>(null);

  const [stagedEngagements, setStagedEngagements] = useState<Engagement[]>([]);
  const [engInfo, setEngInfo] = useState<UploadSlotInfo | null>(null);

  const [stagedLetters, setStagedLetters] = useState<
    Array<{ filename: string; engagementId: string | null; text: string }>
  >([]);

  const [rawTimesheets, setRawTimesheets] = useState<RawTimesheetRow[]>([]);
  const [tsInfo, setTsInfo] = useState<UploadSlotInfo | null>(null);

  const [stagedAttendance, setStagedAttendance] = useState<Attendance[]>([]);
  const [attInfo, setAttInfo] = useState<UploadSlotInfo | null>(null);

  const [analyzedEntries, setAnalyzedEntries] = useState<TimeEntry[]>([]);
  const [analysisCompleted, setAnalysisCompleted] = useState(false);
  const [loadingDemoKit, setLoadingDemoKit] = useState(false);
  const [includedUploadIds, setIncludedUploadIds] = useState<Set<string>>(
    () => new Set()
  );
  const [commitSummary, setCommitSummary] = useState<{
    staffCount: number;
    engCount: number;
    entryCount: number;
    attCount: number;
    recoverableInr: number;
    barredInr: number;
    firstNewEngId: string | null;
  } | null>(null);

  const staffInputRef = useRef<HTMLInputElement>(null);
  const engInputRef = useRef<HTMLInputElement>(null);
  const letterInputRef = useRef<HTMLInputElement>(null);
  const tsInputRef = useRef<HTMLInputElement>(null);
  const attInputRef = useRef<HTMLInputElement>(null);

  // Merged lookup maps including staged files so previews & ₹ totals work live!
  const previewStaffMap = useMemo(() => {
    const map = new Map<string, Staff>(staffMap);
    for (const s of stagedStaff) map.set(s.employee_id, s);
    return map;
  }, [staffMap, stagedStaff]);

  const previewEngMap = useMemo(() => {
    const map = new Map<string, Engagement>(engagementMap);
    for (const e of stagedEngagements) map.set(e.engagement_id, e);
    for (const l of stagedLetters) {
      if (l.engagementId && map.has(l.engagementId)) {
        const current = map.get(l.engagementId)!;
        map.set(l.engagementId, { ...current, letter_text: l.text });
      }
    }
    return map;
  }, [engagementMap, stagedEngagements, stagedLetters]);

  const handleStaffFile = async (file: File) => {
    const text = await file.text();
    const res = parseStaffCSV(text);
    setStagedStaff(res.staff);
    setStaffInfo({
      filename: file.name,
      countLabel: `${res.staff.length} staff row${res.staff.length === 1 ? '' : 's'}`,
      errors: res.errors,
    });
    setCommitSummary(null);
    onNotify(`Loaded ${file.name} (${res.staff.length} staff rows).`, 'info');
  };

  const handleEngagementsFile = async (file: File) => {
    const text = await file.text();
    const res = parseEngagementsCSV(text);
    setStagedEngagements(res.engagements);
    setEngInfo({
      filename: file.name,
      countLabel: `${res.engagements.length} engagement${res.engagements.length === 1 ? '' : 's'}`,
      errors: res.errors,
    });
    setCommitSummary(null);
    onNotify(
      `Loaded ${file.name} (${res.engagements.length} engagement rows).`,
      'info'
    );
  };

  const handleLetterFiles = async (files: FileList) => {
    const knownIds = [
      ...existingEngagements.map((e) => e.engagement_id),
      ...stagedEngagements.map((e) => e.engagement_id),
    ];
    const additions: Array<{
      filename: string;
      engagementId: string | null;
      text: string;
    }> = [];
    for (const file of Array.from(files)) {
      const text = await file.text();
      const matchedId = extractEngagementIdFromFilename(file.name, knownIds);
      additions.push({ filename: file.name, engagementId: matchedId, text });
    }
    setStagedLetters((prev) => {
      const merged = [...prev];
      for (const add of additions) {
        const idx = merged.findIndex((x) => x.filename === add.filename);
        if (idx >= 0) merged[idx] = add;
        else merged.push(add);
      }
      return merged;
    });
    setAnalysisCompleted(false);
    setCommitSummary(null);
    onNotify(
      `Loaded ${additions.length} engagement letter file${additions.length === 1 ? '' : 's'}.`,
      'info'
    );
  };

  const handleTimesheetsFile = async (file: File) => {
    const text = await file.text();
    const res = parseTimesheetsCSV(text);
    setRawTimesheets(res.rows);
    setTsInfo({
      filename: file.name,
      countLabel: `${res.rows.length} timesheet row${res.rows.length === 1 ? '' : 's'}`,
      errors: res.errors,
    });
    setAnalyzedEntries([]);
    setAnalysisCompleted(false);
    setCommitSummary(null);
    onNotify(
      `Loaded ${file.name} (${res.rows.length} rows). Click "Run Paridhi" to classify.`,
      'info'
    );
  };

  const handleAttendanceFile = async (file: File) => {
    const text = await file.text();
    const res = parseAttendanceCSV(text);
    setStagedAttendance(res.attendance);
    setAttInfo({
      filename: file.name,
      countLabel: `${res.attendance.length} attendance row${res.attendance.length === 1 ? '' : 's'}`,
      errors: res.errors,
    });
    setCommitSummary(null);
    onNotify(
      `Loaded ${file.name} (${res.attendance.length} attendance rows).`,
      'info'
    );
  };

  const loadDemoKitDirectly = async () => {
    setLoadingDemoKit(true);
    try {
      const [staffText, engText, tsText, attText, ...letterTexts] =
        await Promise.all([
          fetch('/demo-kit/staff_rates.csv').then((r) => r.text()),
          fetch('/demo-kit/engagements.csv').then((r) => r.text()),
          fetch('/demo-kit/timesheets_week12.csv').then((r) => r.text()),
          fetch('/demo-kit/attendance_week12.csv').then((r) => r.text()),
          ...DEMO_ENGAGEMENT_LETTER_IDS.map((id) =>
            fetch(`/demo-kit/engagement_letters/${id}_letter.txt`).then((r) =>
              r.text()
            )
          ),
        ]);

      const st = parseStaffCSV(staffText);
      const eg = parseEngagementsCSV(engText);
      const ts = parseTimesheetsCSV(tsText);
      const at = parseAttendanceCSV(attText);

      setStagedStaff(st.staff);
      setStaffInfo({
        filename: 'staff_rates.csv',
        countLabel: `${st.staff.length} staff rows`,
        errors: st.errors,
      });

      setStagedEngagements(eg.engagements);
      setEngInfo({
        filename: 'engagements.csv',
        countLabel: `${eg.engagements.length} engagements`,
        errors: eg.errors,
      });

      setStagedLetters(
        DEMO_ENGAGEMENT_LETTER_IDS.map((id, i) => ({
          filename: `${id}_letter.txt`,
          engagementId: id,
          text: letterTexts[i] ?? '',
        }))
      );

      setRawTimesheets(ts.rows);
      setTsInfo({
        filename: 'timesheets_week12.csv',
        countLabel: `${ts.rows.length} timesheet rows`,
        errors: ts.errors,
      });

      setStagedAttendance(at.attendance);
      setAttInfo({
        filename: 'attendance_week12.csv',
        countLabel: `${at.attendance.length} attendance rows`,
        errors: at.errors,
      });

      setAnalyzedEntries([]);
      setAnalysisCompleted(false);
      setCommitSummary(null);
      onNotify(
        `Loaded all 25 demo files (${st.staff.length} staff, ${eg.engagements.length} engagements, 20 letters, ${ts.rows.length} timesheets, ${at.attendance.length} attendance rows). Click "Run Paridhi".`
      );
    } catch {
      onNotify('Could not load demo kit files. Please refresh and try again.', 'info');
    } finally {
      setLoadingDemoKit(false);
    }
  };

  const clearAllStaged = () => {
    setStagedStaff([]);
    setStaffInfo(null);
    setStagedEngagements([]);
    setEngInfo(null);
    setStagedLetters([]);
    setRawTimesheets([]);
    setTsInfo(null);
    setStagedAttendance([]);
    setAttInfo(null);
    setAnalyzedEntries([]);
    setAnalysisCompleted(false);
    setIncludedUploadIds(new Set());
  };

  const handleDownloadAllDemo = () => {
    downloadPublicFile(DEMO_DATASET_ZIP_URL, 'paridhi-demo-dataset.zip');
    onNotify(
      'Downloading paridhi-demo-dataset.zip (25 files ready to extract & push to GitHub).'
    );
  };

  const handleRunParidhi = () => {
    if (rawTimesheets.length === 0) {
      if (
        stagedStaff.length > 0 ||
        stagedEngagements.length > 0 ||
        stagedLetters.length > 0 ||
        stagedAttendance.length > 0
      ) {
        onNotify(
          'Master files ready! Upload a timesheets CSV to classify rows, or commit directly.',
          'info'
        );
      }
      return;
    }

    const batchId = `UPLOAD-${Date.now().toString().slice(-5)}`;
    const classified = rawTimesheets.map((row) =>
      classifyTimesheetRow(row, previewEngMap.get(row.engagement_id), batchId)
    );

    const nonDupIds = new Set<string>();
    for (const entry of classified) {
      if (!isDuplicateEntry(entry, existingEntries)) {
        nonDupIds.add(entry.entry_id);
      }
    }

    setAnalyzedEntries(classified);
    setIncludedUploadIds(nonDupIds);
    setAnalysisCompleted(true);
    setCommitSummary(null);

    const dupCount = classified.length - nonDupIds.size;
    onNotify(
      `Paridhi classified ${classified.length} row(s) against signed letters (${dupCount} duplicate${dupCount === 1 ? '' : 's'} auto-excluded).`
    );
  };

  const uploadDuplicateIds = useMemo(() => {
    const set = new Set<string>();
    for (const e of analyzedEntries) {
      if (isDuplicateEntry(e, existingEntries)) set.add(e.entry_id);
    }
    return set;
  }, [analyzedEntries, existingEntries]);

  const selectedUploadEntries = useMemo(
    () => analyzedEntries.filter((e) => includedUploadIds.has(e.entry_id)),
    [analyzedEntries, includedUploadIds]
  );

  const analysisStats = useMemo(() => {
    const outcomeCounts: Record<Outcome, number> = {
      'In scope': 0,
      'Assumption broken': 0,
      'Out of scope, permitted': 0,
      'Not permitted': 0,
      Unclear: 0,
    };
    let recoverableInr = 0;
    let barredInr = 0;
    let totalCostInr = 0;
    let totalHours = 0;

    for (const e of selectedUploadEntries) {
      const rate = previewStaffMap.get(e.employee_id)?.rate_inr_per_hour ?? 0;
      const cost = e.hours * rate;
      outcomeCounts[e.outcome] += 1;
      totalCostInr += cost;
      totalHours += e.hours;
      if (
        e.outcome === 'Assumption broken' ||
        e.outcome === 'Out of scope, permitted'
      ) {
        recoverableInr += cost;
      }
      if (e.outcome === 'Not permitted') barredInr += cost;
    }

    return {
      outcomeCounts,
      recoverableInr,
      barredInr,
      totalCostInr,
      totalHours,
    };
  }, [selectedUploadEntries, previewStaffMap]);

  const hasAnyStaged =
    stagedStaff.length > 0 ||
    stagedEngagements.length > 0 ||
    stagedLetters.length > 0 ||
    rawTimesheets.length > 0 ||
    stagedAttendance.length > 0;

  const handleCommitUploadedFiles = () => {
    const letterUpdates: Record<string, string> = {};
    for (const l of stagedLetters) {
      if (l.engagementId) {
        letterUpdates[l.engagementId] = l.text;
      }
    }

    const payload: UploadCommitPayload = {
      staff: stagedStaff,
      engagements: stagedEngagements,
      letterUpdates,
      timeEntries: selectedUploadEntries,
      attendance: stagedAttendance,
    };

    onCommitUpload(payload);

    setCommitSummary({
      staffCount: stagedStaff.length,
      engCount: stagedEngagements.length,
      entryCount: selectedUploadEntries.length,
      attCount: stagedAttendance.length,
      recoverableInr: analysisStats.recoverableInr,
      barredInr: analysisStats.barredInr,
      firstNewEngId: stagedEngagements[0]?.engagement_id ?? null,
    });

    clearAllStaged();
  };

  // --- EXISTING SAMPLE BATCHES STATE ---
  const [selectedBatchId, setSelectedBatchId] = useState<string>(
    batches[0]?.batch_id ?? ''
  );
  const activeBatch =
    batches.find((b) => b.batch_id === selectedBatchId) ?? batches[0];

  const batchDuplicateIds = useMemo(() => {
    const set = new Set<string>();
    if (!activeBatch) return set;
    for (const entry of activeBatch.time_entries) {
      if (isDuplicateEntry(entry, existingEntries)) set.add(entry.entry_id);
    }
    return set;
  }, [activeBatch, existingEntries]);

  const [includedBatchIds, setIncludedBatchIds] = useState<Set<string>>(
    () => new Set()
  );
  const [includeAttendance, setIncludeAttendance] = useState(true);

  useEffect(() => {
    if (!activeBatch) return;
    const next = new Set<string>();
    for (const entry of activeBatch.time_entries) {
      if (!isDuplicateEntry(entry, existingEntries)) next.add(entry.entry_id);
    }
    setIncludedBatchIds(next);
    setIncludeAttendance(true);
  }, [activeBatch, existingEntries]);

  const isAlreadyImported = activeBatch
    ? importedBatchIds.includes(activeBatch.batch_id)
    : false;

  const selectedBatchEntries = activeBatch
    ? activeBatch.time_entries.filter((e) => includedBatchIds.has(e.entry_id))
    : [];
  const totalBatchHours = selectedBatchEntries.reduce((s, e) => s + e.hours, 0);
  const totalBatchCost = selectedBatchEntries.reduce((s, e) => {
    const rate = staffMap.get(e.employee_id)?.rate_inr_per_hour ?? 0;
    return s + e.hours * rate;
  }, 0);
  const flaggedBatchCount = selectedBatchEntries.filter(
    (e) => e.outcome !== 'In scope'
  ).length;

  return (
    <div className="space-y-6">
      {/* Mode Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="inline-flex items-center gap-1 p-1 rounded-xl bg-white border border-slate-200 self-start">
          <button
            type="button"
            onClick={() => setMode('upload')}
            className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer ${
              mode === 'upload'
                ? 'bg-[#0E1A3A] text-white'
                : 'text-slate-600 hover:text-[#0E1A3A]'
            }`}
          >
            Upload real files (live demo)
          </button>
          <button
            type="button"
            onClick={() => setMode('batches')}
            className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer ${
              mode === 'batches'
                ? 'bg-[#0E1A3A] text-white'
                : 'text-slate-600 hover:text-[#0E1A3A]'
            }`}
          >
            Quick sample batches
          </button>
        </div>

        {mode === 'upload' && (
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium text-slate-600">
            <span className="text-slate-400">Export live portfolio:</span>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  'paridhi_staff_export.csv',
                  exportPortfolioStaffCSV(existingStaff)
                )
              }
              className="hover:text-[#0E1A3A] underline cursor-pointer"
            >
              Staff CSV
            </button>
            <span>·</span>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  'paridhi_engagements_export.csv',
                  exportPortfolioEngagementsCSV(existingEngagements)
                )
              }
              className="hover:text-[#0E1A3A] underline cursor-pointer"
            >
              Engagements CSV
            </button>
            <span>·</span>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  'paridhi_timesheets_export.csv',
                  exportPortfolioTimesheetsCSV(existingEntries)
                )
              }
              className="hover:text-[#0E1A3A] underline cursor-pointer"
            >
              Timesheets CSV
            </button>
            <span>·</span>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  'paridhi_attendance_export.csv',
                  exportPortfolioAttendanceCSV(existingAttendance)
                )
              }
              className="hover:text-[#0E1A3A] underline cursor-pointer"
            >
              Attendance CSV
            </button>
          </div>
        )}
      </div>

      {mode === 'upload' ? (
        <div className="space-y-6">
          {/* Post-Commit Live Output Banner */}
          {commitSummary && (
            <section className="rounded-2xl bg-[#0E1A3A] text-white p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
              <div>
                <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#14A39A]">
                  <CheckCircle2 className="w-4 h-4" />
                  Live analysis committed to dashboard
                </div>
                <h2 className="font-display text-2xl font-bold mt-1.5 leading-tight">
                  {commitSummary.entryCount} timesheet row
                  {commitSummary.entryCount === 1 ? '' : 's'} added ·{' '}
                  {formatINRCompact(commitSummary.recoverableInr)} recoverable ·{' '}
                  {formatINRCompact(commitSummary.barredInr)} barred
                </h2>
                <p className="text-xs text-slate-300 mt-1.5 tabular-nums">
                  {commitSummary.staffCount} staff · {commitSummary.engCount}{' '}
                  engagement(s) · {commitSummary.attCount} attendance update(s)
                  synced across every screen.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => onNavigate('overview')}
                  className="px-3.5 py-2 rounded-lg bg-[#14A39A] hover:bg-[#118C84] text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
                >
                  Week overview
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('review')}
                  className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-semibold cursor-pointer whitespace-nowrap"
                >
                  Review queue
                </button>
                {commitSummary.firstNewEngId && (
                  <button
                    type="button"
                    onClick={() =>
                      onOpenEngagement(commitSummary.firstNewEngId!)
                    }
                    className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-semibold cursor-pointer whitespace-nowrap"
                  >
                    Inspect new letter
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onNavigate('report')}
                  className="px-3.5 py-2 rounded-lg bg-[#F4A51C] hover:bg-[#e09513] text-[#0E1A3A] text-xs font-bold cursor-pointer whitespace-nowrap"
                >
                  Partner report
                </button>
              </div>
            </section>
          )}

          {/* Step 1: Downloadable Rich GitHub-Ready Synthetic Dataset */}
          <section className="rounded-2xl bg-white border border-slate-200 p-5">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <h2 className="font-display text-base font-bold text-[#0E1A3A]">
                  1. Rich synthetic demo dataset (GitHub-ready folder · 25 files)
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  24 staff (5 partners incl. CA Ramasubramaniam Srinivasan), 20 engagements across 5 FYs (FY 2022–23 to FY 2026–27), 20 signed letters, 63 raw timesheets, and 144 attendance rows.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleDownloadAllDemo}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0E1A3A] hover:bg-[#162650] text-white text-xs font-semibold cursor-pointer whitespace-nowrap"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download GitHub ZIP (25 files)
                </button>
                <button
                  type="button"
                  onClick={loadDemoKitDirectly}
                  disabled={loadingDemoKit}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#E3F7F5] hover:bg-[#14A39A] text-[#0B6E68] hover:text-white disabled:opacity-60 text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap"
                >
                  {loadingDemoKit
                    ? 'Loading 25 files...'
                    : 'Load all 25 files into uploader'}
                </button>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              {DEMO_KIT_FILES.map((file) => (
                <button
                  key={file.id}
                  type="button"
                  onClick={() => {
                    downloadPublicFile(
                      file.publicUrl,
                      file.id === 'letters'
                        ? 'paridhi-demo-dataset.zip'
                        : file.filename
                    );
                    onNotify(
                      file.id === 'letters'
                        ? 'Downloading ZIP containing all 20 signed engagement letters.'
                        : `Downloaded ${file.filename}.`,
                      'info'
                    );
                  }}
                  className="text-left rounded-xl border border-slate-200 hover:border-[#14A39A] bg-slate-50/70 hover:bg-white p-3 transition-colors cursor-pointer flex flex-col justify-between group"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      {file.id === 'letters' ? (
                        <FileText className="w-4 h-4 text-[#F4A51C] shrink-0" />
                      ) : (
                        <FileSpreadsheet className="w-4 h-4 text-[#14A39A] shrink-0" />
                      )}
                      <span className="text-[10px] font-bold text-[#0B6E68] bg-[#E3F7F5] px-1.5 py-0.5 rounded-full tabular-nums">
                        {file.countBadge}
                      </span>
                    </div>
                    <div className="text-xs font-bold text-[#0E1A3A] mt-2 break-all flex items-center justify-between gap-1">
                      <span>{file.filename}</span>
                      <Download className="w-3 h-3 text-slate-400 group-hover:text-[#0E1A3A] shrink-0" />
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1.5 leading-snug">
                    {file.description}
                  </p>
                </button>
              ))}
            </div>
          </section>

          {/* Step 2: Upload Cards */}
          <section className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-base font-bold text-[#0E1A3A]">
                  2. Upload CSV files &amp; signed engagement letters
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Click any card or drag-and-drop files from disk. Timesheets can be raw exports without pre-filled outcomes.
                </p>
              </div>
              {hasAnyStaged && (
                <button
                  type="button"
                  onClick={clearAllStaged}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-[#B91C1C] cursor-pointer whitespace-nowrap"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Clear all
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-3">
              <UploadCard
                title="Staff & rates"
                hint="staff.csv (employee_id, name, role, rate_inr_per_hour)"
                info={staffInfo}
                accept=".csv,text/csv"
                inputRef={staffInputRef}
                onFiles={(files) => files[0] && handleStaffFile(files[0])}
                onClear={() => {
                  setStagedStaff([]);
                  setStaffInfo(null);
                }}
              />
              <UploadCard
                title="Engagements"
                hint="engagements.csv (id, client, fee, budget)"
                info={engInfo}
                accept=".csv,text/csv"
                inputRef={engInputRef}
                onFiles={(files) =>
                  files[0] && handleEngagementsFile(files[0])
                }
                onClear={() => {
                  setStagedEngagements([]);
                  setEngInfo(null);
                }}
              />
              <UploadCard
                title="Engagement letters"
                hint="Multiple .txt / .md (e.g. ENG-2026-07_letter.txt)"
                info={
                  stagedLetters.length > 0
                    ? {
                        filename:
                          stagedLetters.length === 1
                            ? stagedLetters[0].filename
                            : `${stagedLetters.length} letter files`,
                        countLabel:
                          stagedLetters.length <= 3
                            ? stagedLetters
                                .map((l) => l.engagementId ?? 'Unmatched')
                                .join(', ')
                            : `${stagedLetters.filter((l) => l.engagementId).length} of ${stagedLetters.length} matched by ID`,
                        errors: stagedLetters
                          .filter((l) => !l.engagementId)
                          .map(
                            (l) =>
                              `${l.filename}: Include engagement ID (e.g. ENG-2026-07) in filename.`
                          ),
                      }
                    : null
                }
                accept=".txt,.md,text/plain"
                multiple
                inputRef={letterInputRef}
                onFiles={handleLetterFiles}
                onClear={() => setStagedLetters([])}
              />
              <UploadCard
                title="Raw timesheets"
                hint="timesheets.csv (date, employee, engagement, desc, hours)"
                info={tsInfo}
                accept=".csv,text/csv"
                inputRef={tsInputRef}
                onFiles={(files) => files[0] && handleTimesheetsFile(files[0])}
                onClear={() => {
                  setRawTimesheets([]);
                  setTsInfo(null);
                  setAnalyzedEntries([]);
                  setAnalysisCompleted(false);
                }}
              />
              <UploadCard
                title="Attendance log"
                hint="attendance.csv (date, employee_id, status, hours_present)"
                info={attInfo}
                accept=".csv,text/csv"
                inputRef={attInputRef}
                onFiles={(files) => files[0] && handleAttendanceFile(files[0])}
                onClear={() => {
                  setStagedAttendance([]);
                  setAttInfo(null);
                }}
              />
            </div>
          </section>

          {/* Step 3: Run Paridhi Bar */}
          <section className="rounded-2xl bg-white border border-slate-200 p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-base font-bold text-[#0E1A3A]">
                3. Run Paridhi clause analysis
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {rawTimesheets.length > 0
                  ? `${rawTimesheets.length} timesheet row(s) staged and ready to match against ${previewEngMap.size} engagement letter(s).`
                  : 'Upload a timesheets CSV (or click "Load demo kit into uploader" above) to run live scope classification.'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <button
                type="button"
                onClick={handleRunParidhi}
                disabled={rawTimesheets.length === 0}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#0E1A3A] hover:bg-[#162650] disabled:bg-slate-300 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                <span>
                  {analysisCompleted ? 'Re-run Paridhi' : 'Run Paridhi'}
                </span>
              </button>
              <button
                type="button"
                onClick={handleCommitUploadedFiles}
                disabled={
                  !hasAnyStaged ||
                  (rawTimesheets.length > 0 && !analysisCompleted)
                }
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#14A39A] hover:bg-[#118C84] disabled:bg-slate-300 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>
                  Commit to dashboard
                  {selectedUploadEntries.length > 0
                    ? ` (${selectedUploadEntries.length} rows)`
                    : ''}
                </span>
              </button>
            </div>
          </section>

          {/* Analysis Results Output Strip */}
          {analysisCompleted && (
            <>
              <section className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
                <div className="rounded-xl bg-[#0E1A3A] text-white p-3.5 col-span-2 sm:col-span-2 lg:col-span-2">
                  <div className="text-[11px] text-slate-300">
                    Selected value ({formatHours(analysisStats.totalHours)})
                  </div>
                  <div className="font-display text-2xl font-bold tabular-nums mt-1 leading-none">
                    {formatINRCompact(analysisStats.totalCostInr)}
                  </div>
                  <div className="text-[11px] text-[#F4A51C] font-semibold mt-1.5 tabular-nums">
                    {formatINRCompact(analysisStats.recoverableInr)} recoverable ·{' '}
                    {formatINRCompact(analysisStats.barredInr)} barred
                  </div>
                </div>
                {ALL_OUTCOMES.map((outcome) => (
                  <div
                    key={outcome}
                    className="rounded-xl bg-white border border-slate-200 p-3 flex flex-col justify-between"
                  >
                    <OutcomePill outcome={outcome} size="sm" />
                    <div className="font-display text-xl font-bold tabular-nums mt-2 leading-none" style={{ color: OUTCOME_STYLES[outcome].solid }}>
                      {analysisStats.outcomeCounts[outcome]}
                    </div>
                  </div>
                ))}
              </section>

              {/* Classified Preview Table */}
              <section className="rounded-2xl bg-white border border-slate-200 overflow-hidden">
                <div className="px-6 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <h3 className="font-display text-base font-bold text-[#0E1A3A]">
                      Paridhi live classification output
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Each uploaded row was matched against its signed engagement letter clause. Review, override any outcome, or toggle duplicates before committing.
                    </p>
                  </div>
                  {uploadDuplicateIds.size > 0 && (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF4DC] text-[#8F5700] border border-[#F4A51C]/40 px-2.5 py-1 text-[11px] font-semibold whitespace-nowrap">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      {uploadDuplicateIds.size} duplicate auto-excluded
                    </span>
                  )}
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse min-w-[960px]">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
                        <th className="py-2.5 pl-6 pr-2 w-10">Incl.</th>
                        <th className="py-2.5 px-3">Staff &amp; date</th>
                        <th className="py-2.5 px-3">Client, task &amp; verbatim quote</th>
                        <th className="py-2.5 px-3">Clause</th>
                        <th className="py-2.5 px-3">Classified outcome</th>
                        <th className="py-2.5 px-3 text-right">Hours</th>
                        <th className="py-2.5 pl-3 pr-6 text-right">Value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-xs">
                      {analyzedEntries.map((entry) => {
                        const isDup = uploadDuplicateIds.has(entry.entry_id);
                        const checked = includedUploadIds.has(entry.entry_id);
                        const st = previewStaffMap.get(entry.employee_id);
                        const eg = previewEngMap.get(entry.engagement_id);
                        const cost = entry.hours * (st?.rate_inr_per_hour ?? 0);

                        return (
                          <tr
                            key={`${entry.entry_id}-${entry.description}`}
                            className={
                              checked
                                ? 'bg-white hover:bg-slate-50/70'
                                : 'bg-slate-50/70 opacity-65'
                            }
                          >
                            <td className="py-3 pl-6 pr-2 align-top">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() =>
                                  setIncludedUploadIds((prev) => {
                                    const next = new Set(prev);
                                    if (next.has(entry.entry_id))
                                      next.delete(entry.entry_id);
                                    else next.add(entry.entry_id);
                                    return next;
                                  })
                                }
                                aria-label={`Include ${entry.entry_id}`}
                                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#14A39A] focus:ring-[#14A39A] cursor-pointer"
                              />
                            </td>
                            <td className="py-3 px-3 align-top whitespace-nowrap">
                              <div className="font-semibold text-[#0E1A3A]">
                                {st?.name ?? entry.employee_id}
                              </div>
                              <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                                {formatDateShort(entry.date)} · {entry.entry_id}
                              </div>
                            </td>
                            <td className="py-3 px-3 align-top max-w-md">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-[#0E1A3A]">
                                  {eg?.client_name ?? entry.engagement_id}
                                </span>
                                {isDup && (
                                  <span className="inline-flex items-center rounded-full bg-[#FEECEC] text-[#B91C1C] border border-[#DC2626]/30 px-2 py-0.5 text-[10px] font-bold">
                                    Duplicate
                                  </span>
                                )}
                              </div>
                              <p className="text-slate-700 mt-0.5 font-medium">
                                {entry.description}
                              </p>
                              <p className="text-[11px] text-slate-500 italic mt-1 leading-snug">
                                “{entry.quote}”
                              </p>
                            </td>
                            <td className="py-3 px-3 align-top whitespace-nowrap font-semibold text-[#0E1A3A] tabular-nums">
                              Cl. {entry.clause}
                            </td>
                            <td className="py-3 px-3 align-top">
                              <select
                                value={entry.outcome}
                                aria-label={`Outcome for ${entry.entry_id}`}
                                onChange={(e) =>
                                  setAnalyzedEntries((prev) =>
                                    prev.map((row) =>
                                      row.entry_id === entry.entry_id
                                        ? {
                                            ...row,
                                            outcome: e.target.value as Outcome,
                                          }
                                        : row
                                    )
                                  )
                                }
                                className="px-2 py-1 text-[11px] font-semibold rounded-lg border border-slate-200 bg-white text-[#0E1A3A] focus:border-[#0E1A3A] focus:outline-none"
                              >
                                {ALL_OUTCOMES.map((o) => (
                                  <option key={o} value={o}>
                                    {o}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td className="py-3 px-3 align-top text-right tabular-nums font-semibold text-[#0E1A3A] whitespace-nowrap">
                              {formatHours(entry.hours)}
                            </td>
                            <td className="py-3 pl-3 pr-6 align-top text-right tabular-nums font-semibold text-[#0E1A3A] whitespace-nowrap">
                              {formatINR(cost)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </div>
      ) : (
        /* --- EXISTING QUICK SAMPLE BATCHES MODE --- */
        activeBatch && (
          <div className="space-y-6">
            <section aria-label="Selectable sample batches">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {batches.map((batch) => {
                  const active = batch.batch_id === activeBatch.batch_id;
                  const imported = importedBatchIds.includes(batch.batch_id);
                  const dups = batch.time_entries.filter((e) =>
                    isDuplicateEntry(e, existingEntries)
                  ).length;

                  return (
                    <button
                      key={batch.batch_id}
                      type="button"
                      onClick={() => setSelectedBatchId(batch.batch_id)}
                      className={`text-left rounded-2xl p-5 border transition-all cursor-pointer flex flex-col justify-between ${
                        active
                          ? 'bg-[#0E1A3A] text-white border-[#0E1A3A]'
                          : 'bg-white text-[#0E1A3A] border-slate-200 hover:border-[#0E1A3A]/40'
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`inline-flex items-center gap-1.5 text-[11px] font-semibold ${
                              active ? 'text-[#14A39A]' : 'text-slate-500'
                            }`}
                          >
                            <FileSpreadsheet className="w-3.5 h-3.5" />
                            {batch.source_label}
                          </span>
                          {imported && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-[#14A39A] text-white px-2 py-0.5 text-[10px] font-bold whitespace-nowrap">
                              <CheckCircle2 className="w-3 h-3" />
                              Imported
                            </span>
                          )}
                        </div>
                        <h2 className="font-display text-lg font-bold mt-2 leading-snug">
                          {batch.title}
                        </h2>
                        <p
                          className={`text-xs mt-1.5 leading-relaxed ${
                            active ? 'text-slate-300' : 'text-slate-600'
                          }`}
                        >
                          {batch.description}
                        </p>
                      </div>

                      <div
                        className={`mt-4 pt-3 border-t flex items-center justify-between text-[11px] tabular-nums ${
                          active
                            ? 'border-white/15 text-slate-200'
                            : 'border-slate-100 text-slate-500'
                        }`}
                      >
                        <span>
                          {batch.time_entries.length} rows ·{' '}
                          {batch.attendance_updates.length} attendance
                        </span>
                        {dups > 0 && !imported && (
                          <span
                            className={`font-semibold ${
                              active ? 'text-[#F4A51C]' : 'text-[#8F5700]'
                            }`}
                          >
                            {dups} duplicate{dups > 1 ? 's' : ''}
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            </section>

            <section className="rounded-2xl bg-white border border-slate-200 p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-6">
                <div>
                  <div className="text-[11px] font-medium text-slate-500">
                    Selected rows
                  </div>
                  <div className="font-display text-2xl font-bold text-[#0E1A3A] tabular-nums leading-tight">
                    {selectedBatchEntries.length}{' '}
                    <span className="text-sm font-normal text-slate-400">
                      / {activeBatch.time_entries.length}
                    </span>
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-slate-500">
                    Staged hours
                  </div>
                  <div className="font-display text-2xl font-bold text-[#0E1A3A] tabular-nums leading-tight">
                    {formatHours(totalBatchHours)}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-slate-500">
                    Estimated cost
                  </div>
                  <div className="font-display text-2xl font-bold text-[#0E1A3A] tabular-nums leading-tight">
                    {formatINRCompact(totalBatchCost)}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] font-medium text-slate-500">
                    Scope flags
                  </div>
                  <div className="font-display text-2xl font-bold text-[#8F5700] tabular-nums leading-tight">
                    {flaggedBatchCount}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() =>
                    setIncludedBatchIds(
                      new Set(
                        activeBatch.time_entries
                          .filter((e) => !batchDuplicateIds.has(e.entry_id))
                          .map((e) => e.entry_id)
                      )
                    )
                  }
                  className="px-3 py-2 text-xs font-semibold text-[#0E1A3A] bg-slate-100 hover:bg-slate-200 rounded-lg transition-colors whitespace-nowrap cursor-pointer"
                >
                  Exclude duplicates
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setIncludedBatchIds(
                      new Set(activeBatch.time_entries.map((e) => e.entry_id))
                    )
                  }
                  className="px-3 py-2 text-xs font-semibold text-[#0E1A3A] bg-slate-100 hover:bg-slate-200 rounded-lg transition-colors whitespace-nowrap cursor-pointer"
                >
                  Select all
                </button>
                <button
                  type="button"
                  onClick={() =>
                    onCommitBatch(
                      activeBatch,
                      selectedBatchEntries,
                      includeAttendance ? activeBatch.attendance_updates : []
                    )
                  }
                  disabled={
                    isAlreadyImported ||
                    (selectedBatchEntries.length === 0 &&
                      (!includeAttendance ||
                        activeBatch.attendance_updates.length === 0))
                  }
                  className="inline-flex items-center gap-2 px-5 py-2 text-xs font-semibold text-white bg-[#14A39A] hover:bg-[#118C84] disabled:bg-slate-300 disabled:cursor-not-allowed rounded-lg transition-colors whitespace-nowrap cursor-pointer"
                >
                  <Upload className="w-3.5 h-3.5" />
                  <span>
                    {isAlreadyImported
                      ? 'Batch already imported'
                      : `Import batch (${selectedBatchEntries.length} rows)`}
                  </span>
                </button>
              </div>
            </section>

            <section className="rounded-2xl bg-white border border-slate-200 overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-2">
                <h3 className="font-display text-base font-bold text-[#0E1A3A]">
                  Timesheet preview — {activeBatch.title}
                </h3>
                {batchDuplicateIds.size > 0 && !isAlreadyImported && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF4DC] text-[#8F5700] border border-[#F4A51C]/40 px-2.5 py-1 text-[11px] font-semibold whitespace-nowrap">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    {batchDuplicateIds.size} duplicate
                    {batchDuplicateIds.size > 1 ? 's' : ''} detected
                  </span>
                )}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse min-w-[900px]">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-500">
                      <th className="py-2.5 pl-6 pr-2 w-10">Incl.</th>
                      <th className="py-2.5 px-3">Date &amp; staff</th>
                      <th className="py-2.5 px-3">Client &amp; description</th>
                      <th className="py-2.5 px-3">Clause</th>
                      <th className="py-2.5 px-3">Outcome</th>
                      <th className="py-2.5 px-3 text-right">Hours</th>
                      <th className="py-2.5 pl-3 pr-6 text-right">Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {activeBatch.time_entries.map((entry) => {
                      const isDup = batchDuplicateIds.has(entry.entry_id);
                      const checked = includedBatchIds.has(entry.entry_id);
                      const staff = staffMap.get(entry.employee_id);
                      const eng = engagementMap.get(entry.engagement_id);
                      const cost = entry.hours * (staff?.rate_inr_per_hour ?? 0);

                      return (
                        <tr
                          key={`${entry.entry_id}-${entry.description}`}
                          onClick={() =>
                            !isAlreadyImported &&
                            setIncludedBatchIds((prev) => {
                              const next = new Set(prev);
                              if (next.has(entry.entry_id))
                                next.delete(entry.entry_id);
                              else next.add(entry.entry_id);
                              return next;
                            })
                          }
                          className={`${
                            !isAlreadyImported ? 'cursor-pointer' : ''
                          } ${
                            checked
                              ? 'bg-white hover:bg-slate-50'
                              : 'bg-slate-50/70 opacity-65'
                          }`}
                        >
                          <td
                            className="py-3 pl-6 pr-2 align-top"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={isAlreadyImported}
                              onChange={() =>
                                setIncludedBatchIds((prev) => {
                                  const next = new Set(prev);
                                  if (next.has(entry.entry_id))
                                    next.delete(entry.entry_id);
                                  else next.add(entry.entry_id);
                                  return next;
                                })
                              }
                              aria-label={`Include ${entry.description}`}
                              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#14A39A] focus:ring-[#14A39A] cursor-pointer"
                            />
                          </td>
                          <td className="py-3 px-3 align-top whitespace-nowrap">
                            <div className="font-semibold text-[#0E1A3A]">
                              {staff?.name ?? entry.employee_id}
                            </div>
                            <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                              {formatDateShort(entry.date)} · {entry.entry_id}
                            </div>
                          </td>
                          <td className="py-3 px-3 align-top max-w-md">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-[#0E1A3A]">
                                {eng?.client_name ?? entry.engagement_id}
                              </span>
                              {isDup && (
                                <span className="inline-flex items-center rounded-full bg-[#FEECEC] text-[#B91C1C] border border-[#DC2626]/30 px-2 py-0.5 text-[10px] font-bold">
                                  Duplicate
                                </span>
                              )}
                            </div>
                            <p className="text-slate-600 mt-0.5 leading-snug">
                              {entry.description}
                            </p>
                          </td>
                          <td className="py-3 px-3 align-top whitespace-nowrap font-semibold text-[#0E1A3A] tabular-nums">
                            Cl. {entry.clause}
                          </td>
                          <td className="py-3 px-3 align-top">
                            <OutcomePill outcome={entry.outcome} />
                          </td>
                          <td className="py-3 px-3 align-top text-right tabular-nums font-semibold text-[#0E1A3A] whitespace-nowrap">
                            {formatHours(entry.hours)}
                          </td>
                          <td className="py-3 pl-3 pr-6 align-top text-right tabular-nums font-semibold text-[#0E1A3A] whitespace-nowrap">
                            {formatINR(cost)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )
      )}
    </div>
  );
};

interface UploadCardProps {
  title: string;
  hint: string;
  accept: string;
  multiple?: boolean;
  info: UploadSlotInfo | null;
  inputRef: React.RefObject<HTMLInputElement | null>;
  onFiles: (files: FileList) => void;
  onClear: () => void;
}

const UploadCard: React.FC<UploadCardProps> = ({
  title,
  hint,
  accept,
  multiple = false,
  info,
  inputRef,
  onFiles,
  onClear,
}) => {
  const [dragging, setDragging] = useState(false);

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
          onFiles(e.dataTransfer.files);
        }
      }}
      onClick={() => inputRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          inputRef.current?.click();
        }
      }}
      className={`rounded-2xl border p-4 transition-all cursor-pointer flex flex-col justify-between min-h-[136px] ${
        dragging
          ? 'border-[#14A39A] bg-[#E3F7F5]/60'
          : info
            ? 'border-[#14A39A]/60 bg-[#E3F7F5]/25'
            : 'border-dashed border-slate-300 bg-white hover:border-[#0E1A3A]'
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        multiple={multiple}
        className="hidden"
        onChange={(e) => {
          if (e.target.files && e.target.files.length > 0) {
            onFiles(e.target.files);
          }
          e.target.value = '';
        }}
      />

      <div className="flex items-start justify-between gap-2">
        <div className="font-display text-sm font-bold text-[#0E1A3A]">
          {title}
        </div>
        {info ? (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onClear();
            }}
            className="text-slate-400 hover:text-[#B91C1C] cursor-pointer p-0.5"
            aria-label={`Remove ${title}`}
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        ) : (
          <Upload className="w-4 h-4 text-slate-400 shrink-0" />
        )}
      </div>

      {info ? (
        <div className="mt-2.5">
          <div className="text-[11px] font-semibold text-[#0B6E68] break-all">
            {info.filename}
          </div>
          <div className="text-[11px] text-slate-600 mt-0.5">
            {info.countLabel}
          </div>
          {info.errors.length > 0 && (
            <div className="mt-1.5 text-[10px] font-medium text-[#B91C1C] leading-snug">
              {info.errors[0]}
            </div>
          )}
        </div>
      ) : (
        <div className="mt-2.5 text-[11px] text-slate-500 leading-snug">
          {hint}
        </div>
      )}
    </div>
  );
};
